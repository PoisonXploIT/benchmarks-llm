"""Tema visual de la app (Fase 4): colores y CSS propio en un solo sitio.

Los colores son los del sitio publico (benchmarks-site/styles.css) y repiten los de
.streamlit/config.toml: si cambias uno, cambia el otro. app.py solo llama a css().
Sin dependencias: se puede importar y probar sin streamlit.
"""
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
}

_CSS = Template("""
<style>
    :root {
        --bm-bg: $bg; --bm-surface: $surface; --bm-surface2: $surface2;
        --bm-ink: $ink; --bm-ink2: $ink2; --bm-muted: $muted;
        --bm-line: $line; --bm-line-strong: $line_strong; --bm-track: $track;
        --bm-accent: $accent; --bm-accent-hover: $accent_hover; --bm-accent-soft: $accent_soft;
        --bm-r: $r; --bm-e: $e; --bm-c: $c;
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
</style>
""")


def colores(tema):
    """Paleta del tema activo ("dark" o cualquier otro valor = claro)."""
    return OSCURO if tema == "dark" else CLARO


def css(tema):
    """Bloque <style> listo para st.markdown(..., unsafe_allow_html=True)."""
    return _CSS.substitute(colores(tema))
