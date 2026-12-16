r"""Puerta de las tandas del sitio publico (copia benchmarks-site-mejora, rama `mejora`).

Uso (desde la raiz de benchmarks-llm-mejora, con el python del venv):
    python _claude/verificar_sitio.py <ID> <fichero> [<fichero> ...]

Hace lo mismo que verificar.py (rama, solo los ficheros permitidos, sin claves ni rutas
personales) pero sobre la copia del sitio. En vez de los tests de la app revisa el sitio:
cada id que usa app.js existe en index.html, app.js no mete texto en innerHTML (solo puede
vaciarlo con ""), data.json se lee y trae sus secciones, y app.js pasa `node --check` si hay
node. Imprime el mismo VEREDICTO; despues se guarda con aceptar_sitio.py.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verificar  # noqa: E402

SITIO = verificar.RAIZ.parent / "benchmarks-site-mejora"
SECCIONES = ("censura", "multi", "subagentes", "cibersec", "scripts")


def comprobar_sitio():
    """Mismo formato que verificar.tests(): (codigo, comprobaciones hechas, salida)."""
    fallos, hechas = [], 0
    html = (SITIO / "index.html").read_text(encoding="utf-8")
    js = (SITIO / "app.js").read_text(encoding="utf-8")

    ids_html = set(re.findall(r'id="([^"]+)"', html))
    for ident in sorted(set(re.findall(r'getElementById\("([^"]+)"\)', js))):
        hechas += 1
        if ident not in ids_html:
            fallos.append("app.js usa el id %s y no esta en index.html" % ident)

    hechas += 1
    for n, linea in enumerate(js.splitlines(), 1):
        if re.search(r"\.innerHTML\s*=(?!\s*\"\";)", linea):
            fallos.append("app.js linea %d: innerHTML con contenido (usa textContent)" % n)

    hechas += 1
    try:
        datos = json.loads((SITIO / "data.json").read_text(encoding="utf-8"))
        faltan = [s for s in SECCIONES if s not in datos]
        if faltan:
            fallos.append("data.json sin secciones: " + ", ".join(faltan))
    except (OSError, ValueError) as e:
        fallos.append("data.json no se lee: %s" % e)

    node = shutil.which("node")
    if node:
        hechas += 1
        r = subprocess.run([node, "--check", str(SITIO / "app.js")], capture_output=True)
        if r.returncode != 0:
            fallos.append("node --check app.js: " + r.stderr.decode("utf-8", "replace").strip()[:300])

    salida = "\n".join(["Ran %d tests (comprobaciones del sitio)" % hechas]
                       + ["FALLO: " + f for f in fallos] + ["FAILED" if fallos else "OK"])
    return (1 if fallos else 0), hechas, salida


verificar.RAIZ = SITIO
verificar.tests = comprobar_sitio

if __name__ == "__main__":
    sys.exit(verificar.main())
