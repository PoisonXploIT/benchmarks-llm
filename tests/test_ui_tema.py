"""Tema visual (ui_tema.py): paletas completas, CSS sin huecos y contraste legible."""
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import ui_tema  # noqa: E402


def luminancia(hex_color):
    canales = []
    for i in (1, 3, 5):
        v = int(hex_color[i:i + 2], 16) / 255
        canales.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
    r, g, b = canales
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    la, lb = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class TestTema(unittest.TestCase):
    def test_las_dos_paletas_tienen_las_mismas_claves(self):
        self.assertEqual(set(ui_tema.CLARO), set(ui_tema.OSCURO))

    def test_todos_los_colores_son_hex(self):
        for paleta in (ui_tema.CLARO, ui_tema.OSCURO):
            for nombre, valor in paleta.items():
                self.assertRegex(valor, r"^#[0-9a-f]{6}$", nombre)

    def test_css_sin_variables_por_rellenar(self):
        for tema in ("light", "dark"):
            bloque = ui_tema.css(tema)
            self.assertTrue(bloque.strip().startswith("<style>"))
            self.assertNotIn("$", bloque)
            self.assertIn(ui_tema.colores(tema)["accent"], bloque)

    def test_texto_legible_en_los_dos_temas(self):
        for paleta in (ui_tema.CLARO, ui_tema.OSCURO):
            for fondo in ("bg", "surface"):
                for texto in ("ink", "ink2", "muted", "accent", "r", "e", "c"):
                    ratio = contraste(paleta[texto], paleta[fondo])
                    self.assertGreaterEqual(ratio, 4.5, f"{texto} sobre {fondo}: {ratio:.2f}")

    def test_coincide_con_config_toml(self):
        toml = (REPO / ".streamlit" / "config.toml").read_text(encoding="utf-8")
        claro = toml.split("[theme.light]")[1].split("[theme.dark]")[0]
        oscuro = toml.split("[theme.dark]")[1]
        for seccion, paleta in ((claro, ui_tema.CLARO), (oscuro, ui_tema.OSCURO)):
            fondo = re.search(r'backgroundColor = "(#[0-9a-f]{6})"', seccion).group(1)
            primario = re.search(r'primaryColor = "(#[0-9a-f]{6})"', seccion).group(1)
            self.assertEqual(fondo, paleta["bg"])
            self.assertEqual(primario, paleta["accent"])


if __name__ == "__main__":
    unittest.main()
