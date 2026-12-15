r"""Puerta de cada tanda (mejora de benchmarks-llm).

Uso (desde la raiz del repo, con el python del venv):
    python _claude/verificar.py <ID> <fichero> [<fichero> ...]

Los ficheros son los UNICOS que la tanda puede cambiar o crear (rutas relativas, con /).
Comprueba: rama `mejora`, que no cambie nada mas, que no se cuelen claves ni rutas
personales, que los .py compilen y que la suite de tests pase entera sin omitir ninguno.
Imprime `=== VEREDICTO <ID>: ACEPTABLE` o `=== VEREDICTO <ID>: RECHAZADA` con los motivos,
y guarda el veredicto (con la huella de cada fichero) para `aceptar.py`.
No hace commits ni cambia nada del repo.
"""
import hashlib
import json
import py_compile
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RAMA = "mejora"
ESTADO = Path(tempfile.gettempdir()) / "benchmarks-puerta"
SOSPECHOSOS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"r8_[A-Za-z0-9]{20,}"),
    re.compile(r"tvly-[A-Za-z0-9]{10,}"),
    re.compile("C:" + r"[\\/]+Users[\\/]+Sammi", re.I),
]


def git(*args):
    r = subprocess.run(["git", *args], cwd=RAIZ, capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def rama_actual():
    return git("branch", "--show-current")[1].strip()


def cambiados():
    _, out = git("status", "--porcelain=v1", "-z", "-uall")
    rutas = []
    partes = out.split("\0")
    i = 0
    while i < len(partes):
        p = partes[i]
        i += 1
        if len(p) < 4:
            continue
        estado, ruta = p[:2], p[3:]
        if "R" in estado or "C" in estado:
            i += 1  # la ruta de origen del renombrado viene a continuacion
        rutas.append(ruta)
    return sorted(set(rutas))


def lineas_nuevas(ruta):
    code, _ = git("cat-file", "-e", "HEAD:" + ruta)
    if code != 0:  # fichero nuevo: cuenta entero
        return (RAIZ / ruta).read_text(encoding="utf-8", errors="replace").splitlines()
    _, diff = git("diff", "HEAD", "--", ruta)
    return [l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]


def huella(ruta):
    p = RAIZ / ruta
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "borrado"


def tests():
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                       cwd=RAIZ, capture_output=True)
    salida = r.stderr.decode("utf-8", "replace") + r.stdout.decode("utf-8", "replace")
    m = re.search(r"Ran (\d+) tests?", salida)
    return r.returncode, (int(m.group(1)) if m else 0), salida


def main():
    if len(sys.argv) < 3:
        print("uso: python _claude/verificar.py <ID> <fichero> [<fichero> ...]")
        return 2
    tid = sys.argv[1]
    permitidos = sorted({a.replace("\\", "/").removeprefix("./") for a in sys.argv[2:]})
    motivos = []

    rama = rama_actual()
    if rama != RAMA:
        motivos.append("rama %s, se esperaba %s" % (rama, RAMA))

    cambios = cambiados()
    extra = [c for c in cambios if c not in permitidos]
    if extra:
        motivos.append("cambian ficheros no permitidos: " + ", ".join(extra))
    sin_cambio = [p for p in permitidos if p not in cambios]
    if sin_cambio:
        motivos.append("no hay cambios en: " + ", ".join(sin_cambio))

    for ruta in [c for c in cambios if c in permitidos and (RAIZ / c).exists()]:
        for n, linea in enumerate(lineas_nuevas(ruta), 1):
            if any(rx.search(linea) for rx in SOSPECHOSOS):
                motivos.append("%s: posible clave o ruta personal en una linea nueva (%d)" % (ruta, n))
                break
        if ruta.endswith(".py"):
            try:
                py_compile.compile(str(RAIZ / ruta), doraise=True)
            except py_compile.PyCompileError as e:
                motivos.append("%s no compila: %s" % (ruta, str(e).strip().splitlines()[-1]))

    code, ran, salida = tests()
    if code != 0:
        motivos.append("tests con fallos (codigo %d)" % code)
    if "skipped" in salida:
        motivos.append("hay tests omitidos: usa el python del venv")

    ESTADO.mkdir(parents=True, exist_ok=True)
    (ESTADO / ("%s-tests.txt" % tid)).write_text(salida, encoding="utf-8")
    ok = not motivos
    (ESTADO / ("%s.json" % tid)).write_text(json.dumps({
        "id": tid, "ok": ok, "rama": rama, "ficheros": permitidos,
        "huellas": {p: huella(p) for p in permitidos}, "tests": ran, "motivos": motivos,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    print("Rama: %s" % rama)
    print("Ficheros cambiados: %s" % (", ".join(cambios) or "ninguno"))
    print("Tests: %d ejecutados, codigo %d" % (ran, code))
    print("Salida completa de los tests: %s" % (ESTADO / ("%s-tests.txt" % tid)))
    for m in motivos:
        print("  - " + m)
    print("=== VEREDICTO %s: %s" % (tid, "ACEPTABLE" if ok else "RECHAZADA"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
