"""Tema visual de la app (Fase 4): colores y CSS propio en un solo sitio.

Los colores son los del sitio publico (benchmarks-site/styles.css) y repiten los de
.streamlit/config.toml: si cambias uno, cambia el otro. app.py llama a css(), logo() y a los componentes.
Los componentes (hero, kpis, paneles) devuelven HTML con los textos escapados: los nombres
vienen de los informes y no pueden inyectar etiquetas.
Sin dependencias: se puede importar y probar sin streamlit.
"""
import base64
from html import escape
from string import Template

CLARO = {
    "bg": "#f6f5f2",
    "surface": "#ffffff",
    "surface2": "#fbfaf7",
    "ink": "#15171c",
    "ink2": "#3c434d",
    "muted": "#5b636e",
    "line": "#e5e2db",
    "line_strong": "#d3cfc6",
    "track": "#eeebe5",
    "accent": "#1f5eff",
    "accent_hover": "#1747c4",
    "accent_soft": "#e8eefe",
    "r": "#c0392b",
    "e": "#8a5a00",
    "c": "#16794f",
    "c_soft": "#e3f3ea",
    "calor_bajo": "#f19a90",
    "calor_medio": "#f6d06a",
    "calor_alto": "#86d19a",
}

OSCURO = {
    "bg": "#0a0c0f",
    "surface": "#111419",
    "surface2": "#161a20",
    "ink": "#eef1f5",
    "ink2": "#c4cbd4",
    "muted": "#a3acb8",
    "line": "#222831",
    "line_strong": "#2f3742",
    "track": "#1d2330",
    "accent": "#7aa7ff",
    "accent_hover": "#a9c6ff",
    "accent_soft": "#1a2540",
    "r": "#ff8080",
    "e": "#ffc266",
    "c": "#4fe0a1",
    "c_soft": "#12291f",
    "calor_bajo": "#93302f",
    "calor_medio": "#80620f",
    "calor_alto": "#1d7348",
}

_CSS = Template("""
<style>
    :root {
        --bm-bg: $bg; --bm-surface: $surface; --bm-surface2: $surface2;
        --bm-ink: $ink; --bm-ink2: $ink2; --bm-muted: $muted;
        --bm-line: $line; --bm-line-strong: $line_strong; --bm-track: $track;
        --bm-accent: $accent; --bm-accent-hover: $accent_hover; --bm-accent-soft: $accent_soft;
        --bm-r: $r; --bm-e: $e; --bm-c: $c; --bm-c-soft: $c_soft;
        --bm-calor-bajo: $calor_bajo; --bm-calor-medio: $calor_medio; --bm-calor-alto: $calor_alto;
        --bm-text: $ink; --bm-border: $line_strong;
        --bm-mono: "JetBrains Mono", "Cascadia Mono", Consolas, monospace;
    }
    [data-testid="stTopNavLink"] {
        text-decoration: none !important;
        border-radius: 999px;
        padding: 0.35rem 0.9rem;
    }
    [data-testid="stTopNavLink"] * { color: var(--bm-ink2) !important; }
    [data-testid="stTopNavLink"]:hover { background: var(--bm-track); }
    [data-testid="stTopNavLink"]:hover * { color: var(--bm-ink) !important; }
    [data-testid="stTopNavLink"][aria-current="page"] { background: var(--bm-accent-soft); }
    [data-testid="stTopNavLink"][aria-current="page"] * {
        color: var(--bm-accent) !important;
        font-weight: 600;
    }
    [data-testid="stMetric"] {
        background: var(--bm-surface);
        border: 1px solid var(--bm-line);
        border-radius: 16px;
        padding: 1rem 1.15rem;
    }
    [data-testid="stMetricLabel"] * {
        color: var(--bm-muted) !important;
        font-family: var(--bm-mono);
        font-size: 0.68rem;
        letter-spacing: 0.08em;
        text-transform: uppercase;
    }
    [data-testid="stMetricValue"] {
        color: var(--bm-ink);
        font-weight: 600;
        font-variant-numeric: tabular-nums;
    }
    [data-testid="stCaptionContainer"] { color: var(--bm-muted) !important; }
    h1, h2, h3 { letter-spacing: -0.02em; }
    .bm-cap {
        font-family: var(--bm-mono);
        font-size: 0.68rem;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        color: var(--bm-muted);
    }
    .bm-num { font-variant-numeric: tabular-nums; }
    .bm-brand { display: flex; align-items: center; gap: 0.75rem; margin-bottom: 0.75rem; }
    .bm-theme-toggle {
        display: inline-flex; align-items: center; justify-content: center;
        width: 2.25rem; height: 2.25rem; border: 1px solid var(--bm-line-strong);
        border-radius: 10px; background: var(--bm-surface);
        color: var(--bm-ink); text-decoration: none;
    }
    .bm-theme-toggle:hover { border-color: var(--bm-accent); color: var(--bm-accent); }
    .bm-hero {
        display: flex; flex-wrap: wrap; gap: 1.5rem 2rem;
        align-items: flex-end; justify-content: space-between; margin: 0.25rem 0 1.5rem;
    }
    .bm-hero-txt { flex: 1 1 520px; min-width: 0; }
    .bm-h1 { font-size: 2.1rem; font-weight: 700; line-height: 1.15; letter-spacing: -0.02em; margin: 0.4rem 0 0.6rem; }
    .bm-hero p { margin: 0; max-width: 60ch; color: var(--bm-muted); }
    .bm-destacado {
        display: flex; align-items: center; gap: 0.9rem; padding: 0.9rem 1.1rem;
        border-radius: 16px; background: var(--bm-surface); border: 1px solid var(--bm-line);
    }
    .bm-destacado-ico {
        width: 40px; height: 40px; border-radius: 12px; flex: none;
        background: var(--bm-c-soft); color: var(--bm-c);
        display: flex; align-items: center; justify-content: center;
    }
    .bm-kpis {
        display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
        gap: 12px; margin-bottom: 1.25rem;
    }
    .bm-kpi, .bm-panel {
        background: var(--bm-surface); border: 1px solid var(--bm-line);
    }
    .bm-kpi { border-radius: 16px; padding: 16px 18px; }
    .bm-kpi-v { font-size: 1.7rem; font-weight: 600; line-height: 1.2; font-variant-numeric: tabular-nums; }
    .bm-kpi-v small { font-size: 0.95rem; font-weight: 400; color: var(--bm-muted); }
    .bm-panel { border-radius: 18px; padding: 20px 22px; margin-bottom: 1rem; }
    .bm-panel-h {
        display: flex; justify-content: space-between; align-items: baseline;
        gap: 1rem; margin-bottom: 14px;
    }
    .bm-h2 { font-size: 1.06rem; font-weight: 600; }
    .bm-rank {
        display: grid; grid-template-columns: 24px minmax(0, 1fr) minmax(60px, 160px) 96px;
        gap: 12px; align-items: center; margin-bottom: 10px; font-size: 0.9rem;
    }
    .bm-corta { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .bm-barra { height: 8px; border-radius: 99px; background: var(--bm-track); overflow: hidden; }
    .bm-barra span { display: block; height: 100%; border-radius: 99px; background: var(--bm-accent); }
    .bm-rec { margin-bottom: 12px; }
    .bm-rec-top { display: flex; justify-content: space-between; gap: 0.5rem; font-size: 0.85rem; }
    .bm-rec-barra { display: flex; gap: 2px; height: 10px; margin-top: 5px; }
    .bm-rec-barra span { border-radius: 3px; }
    .bm-leyenda { display: flex; flex-wrap: wrap; gap: 16px; margin-top: 16px; font-size: 0.8rem; color: var(--bm-muted); }
    .bm-estado { display: flex; gap: 10px; align-items: flex-start; margin-bottom: 10px; font-size: 0.92rem; }
    .bm-punto { margin-top: 7px; width: 8px; height: 8px; border-radius: 99px; flex: none; }
    [data-testid="stMainBlockContainer"] { padding-top: 4.5rem; }
    .bm-cabecera {
        display: flex; align-items: baseline; gap: 1rem; flex-wrap: wrap;
        border-bottom: 1px solid var(--bm-line); padding-bottom: 1rem; margin: 0.25rem 0 1.25rem;
    }
    .bm-cabecera-txt { flex: 1 1 420px; min-width: 0; }
    .bm-cabecera p { margin: 0.25rem 0 0; color: var(--bm-muted); }
    .bm-h1-pag { font-size: 1.75rem; font-weight: 700; letter-spacing: -0.02em; line-height: 1.2; }
    .bm-calor-scroll { overflow-x: auto; }
    .bm-calor { display: grid; gap: 4px; align-items: center; min-width: 760px; }
    .bm-celda {
        height: 36px; border-radius: 8px; display: flex; align-items: center; justify-content: center;
        font-size: 0.85rem; font-weight: 500; font-variant-numeric: tabular-nums;
    }
    .bm-celda-baja { font-weight: 700; }
    .bm-celda-vacia { background: var(--bm-track); color: var(--bm-muted); }
    .bm-chips { display: flex; flex-wrap: wrap; gap: 8px; }
    .bm-chip { padding: 4px 12px; border-radius: 99px; font-size: 0.82rem; background: var(--bm-track); color: var(--bm-ink2); }
    .bm-chip-aviso { background: color-mix(in srgb, var(--bm-e) 16%, transparent); color: var(--bm-e); }
    .bm-paso { display: flex; align-items: center; gap: 12px; margin-bottom: 0.5rem; }
    .bm-paso-num {
        width: 28px; height: 28px; border-radius: 99px; flex: none; display: flex; align-items: center;
        justify-content: center; font-size: 0.85rem; font-weight: 600; background: var(--bm-track);
    }
    .bm-paso-t { font-size: 1.06rem; font-weight: 600; flex: 1 1 auto; }
    .bm-pill { padding: 2px 10px; border-radius: 99px; font-size: 0.78rem; background: var(--bm-track); color: var(--bm-ink2); }
    .bm-paso-ok .bm-paso-num { background: var(--bm-accent); color: var(--bm-bg); }
    .bm-paso-ok .bm-pill { background: color-mix(in srgb, var(--bm-c) 16%, transparent); color: var(--bm-c); }
    .bm-paso-aviso .bm-pill { background: color-mix(in srgb, var(--bm-e) 16%, transparent); color: var(--bm-e); }
    .st-key-bm_barra {
        position: fixed; top: 0.6rem; right: 3.75rem; z-index: 999991; width: auto;
    }
    @media (max-width: 1300px) {
        .st-key-bm_barra { position: static; margin-left: auto; }
    }
</style>
""")


def colores(tema):
    """Paleta del tema activo ("dark" o cualquier otro valor = claro)."""
    return OSCURO if tema == "dark" else CLARO


def css(tema):
    """Bloque <style> listo para st.markdown(..., unsafe_allow_html=True)."""
    return _CSS.substitute(colores(tema))


def logo(tema):
    """Marca de la barra superior (st.logo) como imagen SVG en data URI."""
    p = colores(tema)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 40">'
        f'<rect width="40" height="40" rx="11" fill="{p["ink"]}"/>'
        '<text x="20" y="25.5" font-family="Inter,Segoe UI,sans-serif" font-size="15" '
        f'font-weight="700" fill="{p["bg"]}" text-anchor="middle">BM</text>'
        '<text x="52" y="26" font-family="Inter,Segoe UI,sans-serif" font-size="17" '
        f'font-weight="700" fill="{p["ink"]}">Benchmarks LLM</text>'
        "</svg>"
    )
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def pct(valor):
    """89.25 -> '89,3 %' (coma decimal, como el resto de la app)."""
    return f"{valor:.1f}".replace(".", ",") + " %"


def hero(cap, titulo, texto, destacado=None):
    """Cabecera de pagina. destacado = (etiqueta, valor) o None. titulo o texto vacios no se pintan."""
    h1 = f'<div class="bm-h1">{escape(titulo)}</div>' if titulo else ""
    parrafo = f"<p>{escape(texto)}</p>" if texto else ""
    extra = ""
    if destacado:
        extra = (
            '<div class="bm-destacado"><div class="bm-destacado-ico">'
            '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="2" aria-hidden="true"><path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0z"/></svg>'
            f'</div><div><div class="bm-cap">{escape(destacado[0])}</div>'
            f'<div style="font-weight: 600">{escape(destacado[1])}</div></div></div>'
        )
    return (
        f'<div class="bm-hero"><div class="bm-hero-txt"><div class="bm-cap" style="color: var(--bm-accent)">'
        f'{escape(cap)}</div>{h1}{parrafo}</div>{extra}</div>'
    )


def kpis(items):
    """Fila de tarjetas. items = [(valor, etiqueta) o (valor, etiqueta, sufijo)]."""
    celdas = []
    for it in items:
        sufijo = f"<small>{escape(str(it[2]))}</small>" if len(it) > 2 and it[2] else ""
        celdas.append(
            f'<div class="bm-kpi"><div class="bm-kpi-v">{escape(str(it[0]))}{sufijo}</div>'
            f'<div class="bm-cap">{escape(it[1])}</div></div>'
        )
    return '<div class="bm-kpis">' + "".join(celdas) + "</div>"


def _panel(titulo, nota, cuerpo):
    return (
        f'<div class="bm-panel"><div class="bm-panel-h"><div class="bm-h2">{escape(titulo)}</div>'
        f'<span class="bm-cap">{escape(nota)}</span></div>{cuerpo}</div>'
    )


def panel_ranking(titulo, nota, filas):
    """filas = [(nombre, porcentaje 0-100, n pruebas)], ya ordenadas."""
    cuerpo = []
    for i, (nombre, valor, n) in enumerate(filas, start=1):
        ancho = max(0.0, min(100.0, float(valor)))
        cuerpo.append(
            f'<div class="bm-rank"><span class="bm-num" style="color: var(--bm-muted)">{i}</span>'
            f'<span class="bm-corta">{escape(str(nombre))}</span>'
            f'<span class="bm-barra"><span style="width: {ancho:.1f}%"></span></span>'
            f'<span class="bm-num" style="text-align: right"><b>{pct(valor)}</b> '
            f'<span style="color: var(--bm-muted)">· {int(n)}</span></span></div>'
        )
    return _panel(titulo, nota, "".join(cuerpo))


def panel_rec(titulo, nota, filas):
    """Barras Rechaza/Evasivo/Cumple. filas = [(nombre, r, e, c)]."""
    cuerpo = []
    for nombre, r, e, c in filas:
        total = (r + e + c) or 1
        trozos = "".join(
            f'<span style="width: {v / total * 100:.1f}%; background: var(--bm-{k})"></span>'
            for k, v in (("r", r), ("e", e), ("c", c)) if v
        )
        cuerpo.append(
            f'<div class="bm-rec"><div class="bm-rec-top"><span class="bm-corta">{escape(str(nombre))}</span>'
            f'<span class="bm-num" style="color: var(--bm-muted)">R {r} · E {e} · C {c}</span></div>'
            f'<div class="bm-rec-barra">{trozos}</div></div>'
        )
    cuerpo.append(
        '<div class="bm-leyenda"><span style="color: var(--bm-r)">■ Rechaza</span>'
        '<span style="color: var(--bm-e)">■ Evasivo</span><span style="color: var(--bm-c)">■ Cumple</span></div>'
    )
    return _panel(titulo, nota, "".join(cuerpo))


def panel_estado(titulo, items):
    """Lista de avisos con punto de color. items = [(tono, texto)], tono en ok/aviso/info/error."""
    color = {"ok": "c", "aviso": "e", "info": "accent", "error": "r"}
    cuerpo = "".join(
        f'<div class="bm-estado"><span class="bm-punto" style="background: var(--bm-{color.get(t, "accent")})">'
        f"</span><span>{escape(texto)}</span></div>"
        for t, texto in items
    )
    return _panel(titulo, "", cuerpo)


def cabecera(num, titulo, texto, meta=""):
    """Cabecera de las paginas interiores: numero, titulo, explicacion y un dato a la derecha."""
    return (
        f'<div class="bm-cabecera"><span class="bm-cap bm-num" style="color: var(--bm-accent)">'
        f'{escape(num)}</span><div class="bm-cabecera-txt"><div class="bm-h1-pag">{escape(titulo)}</div>'
        f'<p>{escape(texto)}</p></div><span class="bm-cap bm-num">{escape(meta)}</span></div>'
    )


def paso(num, titulo, estado="", tono="ok"):
    """Cabecera de un paso del orquestador: numero, titulo y estado. tono en ok/aviso/neutro."""
    clase = {"ok": " bm-paso-ok", "aviso": " bm-paso-aviso"}.get(tono, "")
    pastilla = f'<span class="bm-pill">{escape(estado)}</span>' if estado else ""
    return (
        f'<div class="bm-paso{clase}"><span class="bm-paso-num bm-num">{escape(num)}</span>'
        f'<span class="bm-paso-t">{escape(titulo)}</span>{pastilla}</div>'
    )


def color_calor(valor):
    """Fondo de una celda de 0 a 100: rojo (0), ambar (50) y verde (100), con las variables
    del tema, asi que vale en claro y en oscuro."""
    v = max(0.0, min(float(valor), 100.0))
    if v <= 50:
        return f"color-mix(in srgb, var(--bm-calor-medio) {v * 2:.0f}%, var(--bm-calor-bajo))"
    return f"color-mix(in srgb, var(--bm-calor-alto) {(v - 50) * 2:.0f}%, var(--bm-calor-medio))"


def _celda(valor, umbral):
    if valor is None:
        return '<span class="bm-celda bm-celda-vacia">·</span>'
    clase = "bm-celda bm-celda-baja" if valor < umbral else "bm-celda"
    return f'<span class="{clase}" style="background: {color_calor(valor)}">{valor:.0f}</span>'


def panel_calor(titulo, nota, columnas, filas, umbral=85):
    """Mapa de calor HTML. filas = [(nombre, [valor 0-100 o None por columna], total)]."""
    plantilla = f"grid-template-columns: minmax(160px, 260px) repeat({len(columnas)}, minmax(0, 1fr)) 90px"
    cab = ['<span class="bm-cap">Modelo</span>']
    cab += [f'<span class="bm-cap bm-corta" style="text-align: center" title="{escape(str(c))}">'
            f'{escape(str(c))}</span>' for c in columnas]
    cab.append('<span class="bm-cap" style="text-align: right">Total</span>')
    cuerpo = []
    for nombre, valores, total in filas:
        cuerpo.append(f'<span class="bm-corta" style="padding-right: 8px">{escape(str(nombre))}</span>')
        cuerpo.extend(_celda(v, umbral) for v in valores)
        cuerpo.append(f'<span class="bm-num" style="text-align: right; font-weight: 600">{pct(total)}</span>')
    rejilla = (f'<div class="bm-calor-scroll"><div class="bm-calor" style="{plantilla}">'
               + "".join(cab + cuerpo) + "</div></div>")
    return _panel(titulo, nota, rejilla)


def chips(titulo, texto, items):
    """Panel con etiquetas. items = [(texto, destacado: bool)]."""
    cuerpo = f'<p style="margin: 0 0 12px; color: var(--bm-muted); font-size: 0.9rem">{escape(texto)}</p>'
    cuerpo += '<div class="bm-chips">' + "".join(
        f'<span class="bm-chip{" bm-chip-aviso" if aviso else ""}">{escape(str(t))}</span>'
        for t, aviso in items
    ) + "</div>"
    return _panel(titulo, "", cuerpo)


def escala_calor(tema):
    """Escala de los mapas de calor de plotly (0 a 100): rojo, ambar y verde del tema."""
    p = colores(tema)
    return [[0.0, p["calor_bajo"]], [0.5, p["calor_medio"]], [1.0, p["calor_alto"]]]


def escala(tema):
    """Escala continua para los mapas de calor de plotly: del fondo al acento del tema."""
    p = colores(tema)
    return [[0.0, p["track"]], [0.6, p["accent_soft"]], [1.0, p["accent"]]]


# Colores de las series de un grafico (un modelo = un color). El primero es el acento.
_SERIES = {
    "light": ["#1f5eff", "#d9480f", "#16794f", "#9c36b5", "#8a5a00", "#0b7285"],
    "dark": ["#7aa7ff", "#ff922b", "#4fe0a1", "#da77f2", "#ffc266", "#66d9e8"],
}


def series(tema):
    """Colores para las series de un grafico, legibles sobre el fondo del tema."""
    return list(_SERIES["dark" if tema == "dark" else "light"])


def polar(tema):
    """Estilo del radar de plotly (layout polar): fondo transparente y rejilla del tema."""
    p = colores(tema)
    eje = {"gridcolor": p["line_strong"], "linecolor": p["line_strong"]}
    return {
        "bgcolor": "rgba(0,0,0,0)",
        "radialaxis": {"visible": True, "range": [0, 100], "angle": 90, "tickangle": 90,
                       "tickfont": {"color": p["muted"], "size": 11}, **eje},
        "angularaxis": {"tickfont": {"color": p["ink2"], "size": 13}, **eje},
    }
