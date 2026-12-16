r"""Guarda (commit) una tanda del sitio que `verificar_sitio.py` dio por ACEPTABLE.

Uso (desde la raiz de benchmarks-llm-mejora):
    python _claude/aceptar_sitio.py <ID> "<mensaje corto>"

Es aceptar.py apuntando a la copia del sitio (benchmarks-site-mejora, rama `mejora`): mismo
autor, mismas comprobaciones de huella y nunca hace push. Imprime `COMMIT OK ...` o
`NO ACEPTADA: <motivo>`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aceptar  # noqa: E402

aceptar.RAIZ = aceptar.RAIZ.parent / "benchmarks-site-mejora"

if __name__ == "__main__":
    sys.exit(aceptar.main())
