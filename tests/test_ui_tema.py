"""Tema visual (ui_tema.py): paletas completas, CSS sin huecos y contraste legible."""
import base64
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



class TestComponentes(unittest.TestCase):
    def test_los_textos_se_escapan(self):
        malo = '<script>alert(1)</script>'
        trozos = [
            ui_tema.hero(malo, malo, malo, (malo, malo)),
            ui_tema.kpis([(malo, malo, malo)]),
            ui_tema.panel_ranking(malo, malo, [(malo, 50, 3)]),
            ui_tema.panel_rec(malo, malo, [(malo, 1, 1, 1)]),
            ui_tema.panel_estado(malo, [("ok", malo)]),
            ui_tema.cabecera(malo, malo, malo, malo),
            ui_tema.panel_calor(malo, malo, [malo], [(malo, [50], 50)]),
            ui_tema.chips(malo, malo, [(malo, True)]),
        ]
        for html in trozos:
            self.assertNotIn("<script>", html)
            self.assertIn("&lt;script&gt;", html)

    def test_paso_marca_el_tono_y_escapa(self):
        html = ui_tema.paso("1", "<b>Servidor</b>", "Listo")
        self.assertIn("bm-paso-ok", html)
        self.assertNotIn("<b>", html)
        self.assertIn("bm-paso-aviso", ui_tema.paso("3", "Juez", "Falta configurar", "aviso"))
        neutro = ui_tema.paso("5", "Progreso", "Sin bateria", "neutro")
        self.assertNotIn("bm-paso-ok", neutro)
        self.assertNotIn("bm-paso-aviso", neutro)
        self.assertNotIn("bm-pill", ui_tema.paso("2", "Bateria"))

    def test_porcentaje_con_coma(self):
        self.assertEqual(ui_tema.pct(97.56), "97,6 %")
        self.assertEqual(ui_tema.pct(100), "100,0 %")

    def test_barra_del_ranking_acotada(self):
        html = ui_tema.panel_ranking("R", "n", [("a", 150, 3), ("b", -5, 3)])
        self.assertIn("width: 100.0%", html)
        self.assertIn("width: 0.0%", html)

    def test_barra_rec_sin_trozos_vacios(self):
        html = ui_tema.panel_rec("C", "n", [("srv", 0, 1, 3)])
        self.assertEqual(html.count("width: "), 2)
        self.assertIn("width: 75.0%", html)

    def test_kpis_una_tarjeta_por_dato(self):
        html = ui_tema.kpis([(1, "a"), (2, "b"), (3, "c", "/5")])
        self.assertEqual(html.count('class="bm-kpi"'), 3)
        self.assertIn("<small>/5</small>", html)

    def test_logo_es_svg_del_tema(self):
        for tema in ("light", "dark"):
            uri = ui_tema.logo(tema)
            self.assertTrue(uri.startswith("data:image/svg+xml;base64,"))
            svg = base64.b64decode(uri.split(",", 1)[1]).decode("utf-8")
            self.assertIn("Benchmarks LLM", svg)
            self.assertIn(ui_tema.colores(tema)["ink"], svg)


    def test_calor_marca_bajas_y_vacias(self):
        html = ui_tema.panel_calor("T", "n", ["A", "B", "C"], [("m", [100, 70, None], 85)])
        self.assertEqual(html.count('class="bm-celda'), 3)
        self.assertEqual(html.count("bm-celda-baja"), 1)
        self.assertEqual(html.count("bm-celda-vacia"), 1)
        self.assertIn("85,0 %", html)

    def test_escala_calor_de_rojo_a_verde(self):
        for tema in ("light", "dark"):
            p = ui_tema.colores(tema)
            self.assertEqual(ui_tema.escala_calor(tema), [
                [0.0, p["calor_bajo"]], [0.5, p["calor_medio"]], [1.0, p["calor_alto"]]])

    def test_calor_legible_en_los_dos_temas(self):
        for tema in ("light", "dark"):
            p = ui_tema.colores(tema)
            for clave in ("calor_bajo", "calor_medio", "calor_alto"):
                self.assertGreaterEqual(contraste(p["ink"], p[clave]), 4.5, (tema, clave))

    def test_color_calor_por_tramos(self):
        self.assertIn("medio) 0%, var(--bm-calor-bajo)", ui_tema.color_calor(0))
        self.assertIn("medio) 100%, var(--bm-calor-bajo)", ui_tema.color_calor(50))
        self.assertIn("alto) 60%, var(--bm-calor-medio)", ui_tema.color_calor(80))
        self.assertEqual(ui_tema.color_calor(150), ui_tema.color_calor(100))
        self.assertEqual(ui_tema.color_calor(-5), ui_tema.color_calor(0))

    def test_hero_sin_titulo_ni_texto_no_pinta_huecos(self):
        html = ui_tema.hero("Datos del 2026-12-16", "", "")
        self.assertNotIn("<p>", html)
        self.assertNotIn("bm-h1", html)
        self.assertIn("<p>Texto</p>", ui_tema.hero("c", "T", "Texto"))

    def test_series_distintas_y_legibles(self):
        for tema in ("light", "dark"):
            colores = ui_tema.series(tema)
            self.assertEqual(colores[0], ui_tema.colores(tema)["accent"])
            self.assertEqual(len(set(colores)), len(colores))
            for c in colores:
                self.assertGreaterEqual(contraste(c, ui_tema.colores(tema)["bg"]), 3.0, (tema, c))

    def test_radar_con_fondo_transparente_y_rejilla_del_tema(self):
        for tema in ("light", "dark"):
            polar = ui_tema.polar(tema)
            self.assertEqual(polar["bgcolor"], "rgba(0,0,0,0)")
            self.assertEqual(polar["radialaxis"]["gridcolor"], ui_tema.colores(tema)["line_strong"])
            self.assertEqual(polar["radialaxis"]["range"], [0, 100])

if __name__ == "__main__":
    unittest.main()
