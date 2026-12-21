"""Arma index.html a partir de plantilla.html y data/historial.json."""
import json, pathlib
raiz = pathlib.Path(__file__).parent
plantilla = (raiz / "plantilla.html").read_text(encoding="utf-8")
assert plantilla.count("__BASES__") == 1, "La plantilla debe tener __BASES__ exactamente una vez"
historial = json.loads((raiz / "data" / "historial.json").read_text(encoding="utf-8"))
historial.sort(key=lambda c: c["d"])
html = plantilla.replace("__BASES__", json.dumps(historial, ensure_ascii=False, separators=(",", ":")))
salida = raiz / "_site"
salida.mkdir(exist_ok=True)
(salida / "index.html").write_text(html, encoding="utf-8")
print(f"index.html armado con {len(historial)} cortes ({historial[0]['d']} a {historial[-1]['d']})")
