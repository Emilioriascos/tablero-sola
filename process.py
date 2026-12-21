"""Recibe un corte (JSON del Office Script) desde un Issue, lo valida y lo agrega al historial.
No inventa datos: si algo no cuadra, NO publica y explica el motivo."""
import json, os, re, sys, pathlib, datetime

raiz = pathlib.Path(__file__).parent
ruta_hist = raiz / "data" / "historial.json"
ACT = {
    "oc": ["Excavación", "Solado", "Parrilla", "Acero de refuerzo", "SPT base", "Concreto", "Relleno compactado", "SPT módulos"],
    "mo": ["Transporte", "Prearmado", "Montaje", "Revisión", "Entrega"],
    "te": ["Riega / Manila", "Tendido / Guaya", "Conductores", "Regulación / Grapado", "Accesorios", "Entrega"],
}
NOMBRE = {"oc": "Obra civil", "mo": "Montaje", "te": "Tendido"}
ESPERADAS = {"oc": 139, "mo": 139, "te": 142}


def salida(clave, valor):
    ruta = os.environ.get("GITHUB_OUTPUT")
    if ruta:
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(f"{clave}={valor}\n")


def terminar(ok, lineas, fecha=""):
    pathlib.Path("resumen.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    salida("ok", "true" if ok else "false")
    salida("fecha", fecha)
    print("\n".join(lineas))
    sys.exit(0)


def hechas(corte, k, i):
    ok = ap = 0
    for v in corte[k].values():
        x = v[i]
        if x is None:
            continue
        ap += 1
        ok += x >= 100
    return ok, ap


def titulo_del_issue():
    ruta = os.environ.get("GITHUB_EVENT_PATH")
    if ruta and os.path.exists(ruta):
        try:
            return json.loads(open(ruta, encoding="utf-8").read()).get("issue", {}).get("title", "") or ""
        except Exception:
            return ""
    return os.environ.get("TITULO", "")


def fecha_del_nombre(titulo):
    """Busca un grupo de EXACTAMENTE 8 dígitos (DDMMAAAA) en el título. Si no hay, devuelve None."""
    m = re.search(r"(?<!\d)(\d{2})(\d{2})(\d{4})(?!\d)", titulo)
    if not m:
        return None
    try:
        return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


cuerpo = os.environ.get("CUERPO", "")
a, b = cuerpo.find("{"), cuerpo.rfind("}")
if a < 0 or b < 0:
    terminar(False, ["❌ **No se publicó.** El mensaje no trae datos del corte (no encontré el JSON)."])
try:
    paquete = json.loads(cuerpo[a:b + 1])
except Exception as e:
    terminar(False, [f"❌ **No se publicó.** No pude leer el JSON del corte: {e}"])

errores = list(paquete.get("errores") or [])
corte = paquete.get("corte") if "corte" in paquete else paquete
if not isinstance(corte, dict):
    terminar(False, ["❌ **No se publicó.** El mensaje no trae el bloque «corte»."] + [f"- {e}" for e in errores])
if paquete.get("ok") is False or errores:
    terminar(False, ["❌ **No se publicó.** El Excel no pasó las verificaciones del lector:"] + [f"- {e}" for e in errores])

try:
    fecha = corte["d"]
    f = datetime.date.fromisoformat(fecha)
    for k in ("oc", "mo", "te", "h"):
        assert k in corte, f"falta «{k}»"
    assert "oc" in corte["h"] and "mo" in corte["h"], "falta el bloque del Histograma"
except Exception as e:
    terminar(False, [f"❌ **No se publicó.** Formato del corte no válido: {e}"])

if f > datetime.date.today() + datetime.timedelta(days=1):
    terminar(False, [f"❌ **No se publicó.** La fecha de corte {fecha} está en el futuro."])

# La fecha escrita en el nombre del archivo debe coincidir con la fecha que trae el Excel por dentro.
titulo = titulo_del_issue()
f_nombre = fecha_del_nombre(titulo)
aviso_nombre = None
if f_nombre is not None and f_nombre != f:
    terminar(False, [
        "❌ **No se publicó.** La fecha del nombre del archivo no coincide con la fecha que trae el Excel por dentro:",
        f"- Nombre del archivo: **{f_nombre.strftime('%d/%m/%Y')}**",
        f"- Dentro del Excel: **{f.strftime('%d/%m/%Y')}**",
        "- Probablemente es una copia que todavía no se actualizó con los datos del día. Revisa el archivo y vuelve a cargarlo.",
    ], fecha)
if f_nombre is None and titulo.strip().upper() != "CORTE":
    aviso_nombre = "No pude verificar la fecha del nombre del archivo (no trae 8 dígitos DDMMAAAA); se usó la fecha que trae el Excel por dentro."

for k, n in ESPERADAS.items():
    if len(corte[k]) != n:
        errores.append(f"{NOMBRE[k]} tiene {len(corte[k])} torres (se esperaban {n}).")
    largo = len(ACT[k])
    if any(len(v) != largo for v in corte[k].values()):
        errores.append(f"{NOMBRE[k]}: alguna torre no trae las {largo} actividades esperadas.")
for k in ("oc", "mo"):
    if len(corte["h"][k]) != 139:
        errores.append(f"Histograma ({NOMBRE[k]}) tiene {len(corte['h'][k])} torres (se esperaban 139).")
if errores:
    terminar(False, ["❌ **No se publicó.** Cambió algo en el Excel:"] + [f"- {e}" for e in errores], fecha)

historial = json.loads(ruta_hist.read_text(encoding="utf-8")) if ruta_hist.exists() else []
previos = [c for c in historial if c["d"] < fecha]
anterior = previos[-1] if previos else None
ya_estaba = any(c["d"] == fecha for c in historial)
historial = [c for c in historial if c["d"] != fecha] + [corte]
historial.sort(key=lambda c: c["d"])
ruta_hist.parent.mkdir(exist_ok=True)
ruta_hist.write_text(json.dumps(historial, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

h = lambda k: sum(corte["h"][k].values())
L = [f"✅ **Corte {f.strftime('%d/%m/%Y')} {'actualizado' if ya_estaba else 'agregado'}** al tablero."]
if anterior:
    L[0] += f" Comparado con {datetime.date.fromisoformat(anterior['d']).strftime('%d/%m/%Y')}."
L += [
    f"- Obra civil: **{h('oc')}/139** (Histograma)",
    f"- Montaje: **{h('mo')}/139** (Histograma)",
    f"- Tendido de conductores: **{hechas(corte, 'te', 2)[0]}/142**",
]
avisos = []
if aviso_nombre:
    avisos.append(aviso_nombre)
if anterior:
    cambios = []
    for k in ("oc", "mo", "te"):
        for i, nom in enumerate(ACT[k]):
            x0, _ = hechas(anterior, k, i)
            x1, ap = hechas(corte, k, i)
            if x1 != x0:
                cambios.append((abs(x1 - x0), f"{NOMBRE[k]} · {nom}: {x0} → {x1} de {ap} ({x1 - x0:+d})"))
    if cambios:
        L.append("\n**Cambios en torres terminadas:**")
        L += [f"- {t}" for _, t in sorted(cambios, reverse=True)[:6]]
    retro = []
    for k in ("oc", "mo", "te"):
        for t, v in corte[k].items():
            p = anterior[k].get(t)
            if not p:
                continue
            for i, x in enumerate(v):
                if x is not None and p[i] is not None and x < p[i]:
                    retro.append(f"T{t} {ACT[k][i]} {p[i]}% → {x}%")
    if retro:
        avisos.append(f"Retrocesos ({len(retro)}): " + "; ".join(retro[:8]) + (" …" if len(retro) > 8 else ""))
    for k in ("oc", "mo", "te"):
        nuevas = sorted(set(corte[k]) - set(anterior[k]))
        faltan = sorted(set(anterior[k]) - set(corte[k]))
        if nuevas:
            avisos.append(f"{NOMBRE[k]}: torres nuevas {', '.join(nuevas)}")
        if faltan:
            avisos.append(f"{NOMBRE[k]}: torres que ya no aparecen {', '.join(faltan)}")
    if (datetime.date.fromisoformat(fecha) - datetime.date.fromisoformat(anterior['d'])).days > 1:
        avisos.append("Hay días sin cargar entre este corte y el anterior.")
aj = paquete.get("ajustes") or []
if aj:
    avisos.append(f"Ajustes por regla del 90 %: {len(aj)} ({'; '.join(aj[:6])}{' …' if len(aj) > 6 else ''})")
L.append("\n**Avisos:** " + ("" if avisos else "Sin avisos"))
L += [f"- {a}" for a in avisos]
terminar(True, L, fecha)
