r"""Guarda (commit) una tanda que `verificar.py` dio por ACEPTABLE.

Uso (desde la raiz del repo):
    python _claude/aceptar.py <ID> "<mensaje corto>"

Solo hace commit de los ficheros que se verificaron, y solo si no han cambiado desde
la verificacion. Nunca hace push. Imprime `COMMIT OK <hash> <ID>: <mensaje>` o
`NO ACEPTADA: <motivo>`.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RAMA = "mejora"
ESTADO = Path(tempfile.gettempdir()) / "benchmarks-puerta"
AUTOR = ["-c", "user.name=Piloop q2", "-c", "user.email=piloop@local"]


def git(*args):
    r = subprocess.run(["git", *AUTOR, *args], cwd=RAIZ, capture_output=True)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").strip()


def huella(ruta):
    p = RAIZ / ruta
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "borrado"


def no(motivo):
    print("NO ACEPTADA: " + motivo)
    return 1


def main():
    if len(sys.argv) != 3 or not sys.argv[2].strip():
        print('uso: python _claude/aceptar.py <ID> "<mensaje corto>"')
        return 2
    tid, mensaje = sys.argv[1], sys.argv[2].strip()
    fichero = ESTADO / ("%s.json" % tid)
    if not fichero.exists():
        return no("no hay veredicto de %s: ejecuta antes verificar.py" % tid)
    v = json.loads(fichero.read_text(encoding="utf-8"))
    if not v.get("ok"):
        return no("el veredicto de %s es RECHAZADA" % tid)
    if git("branch", "--show-current")[1] != RAMA:
        return no("no estas en la rama %s" % RAMA)
    for ruta, h in v["huellas"].items():
        if huella(ruta) != h:
            return no("%s ha cambiado despues de verificar: verifica otra vez" % ruta)

    code, out = git("add", "--", *v["ficheros"])
    if code != 0:
        return no("git add fallo: " + out)
    code, out = git("commit", "-m", "%s: %s" % (tid, mensaje), "--", *v["ficheros"])
    if code != 0:
        return no("git commit fallo: " + out)
    _, h = git("rev-parse", "--short", "HEAD")
    fichero.rename(fichero.with_suffix(".aceptado.json"))
    print("COMMIT OK %s %s: %s" % (h, tid, mensaje))
    return 0


if __name__ == "__main__":
    sys.exit(main())
