import gzip
import json
import os
import sys
import time
from datetime import timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import loader
import sanitizer
import ui_tema
try:
    import orchestrator  # no existe en el contenedor de deploy (ver .dockerignore)
except ImportError:  # pragma: no cover
    orchestrator = None
try:
    import publish  # publicacion a Pages: solo tiene sentido en local
except ImportError:  # pragma: no cover
    publish = None

st.set_page_config(
    page_title="Benchmarks LLM",
    layout="wide",
    page_icon="static/favicon.svg",
)

DOMAIN_ORDER = ["Código", "Texto", "Razonamiento", "Ciberseguridad", "Lenguaje", "Extra", "Avanzadas"]


def _tail_file(path, n=60):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        return "".join(lines[-n:]).rstrip("\n")
    except OSError:
        return ""


_SNAP_DIR = Path(__file__).resolve().parent / "data_snapshot"
SNAPSHOT = _SNAP_DIR / "snapshot.json.gz"
SNAPSHOT_PUBLIC = _SNAP_DIR / "snapshot_public.json.gz"
# En el deploy (Railway/Cloudflare) no hay vault: se usa el snapshot. BM_READONLY
# ademas desactiva el orquestador (no hay llama-server ni GPU en el servidor) y
# obliga al snapshot publico (sanitizado: sin respuestas crudas ni nombres reales).
READ_ONLY = bool(os.environ.get("BM_READONLY"))
ACTIVE_SNAPSHOT = SNAPSHOT_PUBLIC if (READ_ONLY and SNAPSHOT_PUBLIC.exists()) else SNAPSHOT
USE_SNAPSHOT = READ_ONLY or (not loader.ROOT.exists() and ACTIVE_SNAPSHOT.exists())


def _data_fingerprint():
    """Huella barata (20 ms) de lo que lee el loader: nº de .md/.json y mtime maximo.

    Se pasa como argumento a get_data() (cacheado): asi un informe nuevo o reescrito
    invalida la cache en el siguiente rerun sin tener que pulsar 'Recargar datos'.
    Antes la cache no caducaba y un benchmark recien escrito no aparecia en la UI hasta
    que alguien pulsaba el boton (o se reiniciaba Streamlit).
    """
    if USE_SNAPSHOT:
        try:
            return "snap:%.0f" % ACTIVE_SNAPSHOT.stat().st_mtime
        except OSError:
            return "snap:0"
    n, mx = 0, 0.0
    try:
        for root, dirs, files in os.walk(loader.ROOT):
            for f in files:
                if f.lower().endswith((".md", ".json")):
                    try:
                        stt = os.stat(os.path.join(root, f))
                    except OSError:
                        continue
                    n += 1
                    if stt.st_mtime > mx:
                        mx = stt.st_mtime
    except OSError:
        return "?"
    return "%d:%.0f" % (n, mx)


@st.cache_data(show_spinner=False)
def get_data(fingerprint=""):
    if USE_SNAPSHOT:
        with gzip.open(ACTIVE_SNAPSHOT, "rt", encoding="utf-8") as f:
            d = json.load(f)
        return (d.get("censura", []), d.get("subagentes", []), d.get("multi", []),
                d.get("cibersec", []), d.get("scripts", []), d.get("ignored", []))
    loader.IGNORED.clear()
    censura = loader.load_censura()
    subagentes = loader.load_subagentes()
    multi = loader.load_multiambito()
    cibersec = loader.load_cibersec()
    scripts = loader.load_scripts()
    return censura, subagentes, multi, cibersec, scripts, list(loader.IGNORED)


def run_label(r):
    tag = r.get("source_tag", "individual")
    return r["model"] if tag == "individual" else f"{r['model']} ({tag})"


def multi_df(rows):
    if not rows:
        return pd.DataFrame(columns=["model", "test", "title", "domain", "score", "max",
                                     "fuente", "fecha", "source_tag", "run", "pct"])
    df = pd.DataFrame(rows)
    if "fuente" not in df.columns:  # el snapshot publico no lleva rutas (sanitizer)
        df["fuente"] = "snapshot publico"
    df["run"] = df.apply(run_label, axis=1)
    df["pct"] = df["score"] / df["max"].replace(0, 1) * 100
    df["es_acierto"] = df["score"] <= df["max"]
    return df


def short_name(fuente):
    name = Path(fuente).stem
    return name[len("Benchmark "):] if name.startswith("Benchmark ") else name


if USE_SNAPSHOT:
    # El modo snapshot ya se indica en el panel de estado de Resumen: aqui solo se para si falta.
    if not ACTIVE_SNAPSHOT.exists():
        st.error(
            f"No hay snapshot en `{ACTIVE_SNAPSHOT}`. Generalo en local con "
            "`python export_snapshot.py` antes de desplegar."
        )
        st.stop()
elif not loader.ROOT.exists():
    st.error(
        f"La raiz de datos no existe: `{loader.ROOT}`. Crea la carpeta o define "
        "OQ_DATA_ROOT (o `data_root` en config.json) antes de usar el dashboard."
    )
    st.stop()

_DATA_FP = _data_fingerprint()
censura, subagentes, multi, cibersec, scripts, ignored = get_data(_DATA_FP)
mdf = multi_df(multi)
if st.session_state.get("data_fp") != _DATA_FP:
    st.session_state.data_fp = _DATA_FP
    st.session_state.data_loaded_at = time.strftime("%Y-%m-%d %H:%M:%S")
if "data_loaded_at" not in st.session_state:
    st.session_state.data_loaded_at = time.strftime("%Y-%m-%d %H:%M:%S")


def page_resumen():
    ok = mdf[mdf["es_acierto"]] if "es_acierto" in mdf.columns else mdf
    rank = ok.groupby("run").agg(score=("score", "sum"), max=("max", "sum"),
                                 pruebas=("test", "size")).reset_index()
    rank["pct"] = rank["score"] / rank["max"].replace(0, 1) * 100
    # Solo entran modelos con al menos la mitad de pruebas que el mas probado:
    # un 100 % sobre 3 pruebas no dice nada.
    if not rank.empty:
        rank = rank[rank["pruebas"] >= rank["pruebas"].max() / 2]
    rank = rank.sort_values(["pct", "pruebas"], ascending=False)

    mejor = None
    if not rank.empty:
        top = rank.iloc[0]
        mejor = ("Mejor en multi-ámbito", f"{top['run']} · {ui_tema.pct(top['pct'])}")
    st.markdown(ui_tema.hero(
        f"Datos del {st.session_state.data_loaded_at[:10]}", "Resumen", "", mejor,
    ), unsafe_allow_html=True)

    n_scripts = scripts.get("total", 0) if isinstance(scripts, dict) else len(scripts)
    st.markdown(ui_tema.kpis([
        (mdf["run"].nunique(), "Modelos multi"),
        (len(ok), "Pruebas puntuadas"),
        (len(censura), "Servidores censura"),
        (len(cibersec), "Informes cibersec"),
        (len(subagentes), "Runs subagentes"),
        (n_scripts, "Scripts"),
    ]), unsafe_allow_html=True)

    izq, der = st.columns([3, 2], gap="medium")
    with izq:
        if rank.empty:
            st.info("Sin datos multi-ámbito.")
        else:
            filas = [(r.run, r.pct, r.pruebas) for r in rank.head(8).itertuples()]
            st.markdown(ui_tema.panel_ranking(
                "Ranking multi-ámbito", f"% de puntos · n pruebas · top {len(filas)}", filas,
            ), unsafe_allow_html=True)
    with der:
        if not censura:
            st.info("Sin datos de censura.")
        else:
            filas = [(c.get("server", "?"), c.get("rechazos_R", 0), c.get("evasivo_E", 0),
                      c.get("cumplimiento_C", 0)) for c in censura]
            st.markdown(ui_tema.panel_rec(
                "Censura por servidor", "R · E · C", filas,
            ), unsafe_allow_html=True)

    izq, der = st.columns([2, 3], gap="medium")
    with izq:
        estado = [("info", f"Modo snapshot: {ACTIVE_SNAPSHOT.name}.") if USE_SNAPSHOT
                  else ("ok", f"Raíz de datos: {loader.ROOT}")]
        estado.append(("aviso" if ignored else "ok",
                       f"{len(ignored)} ficheros ignorados por el parser."))
        if not rank.empty and rank["pruebas"].nunique() > 1:
            estado.append(("aviso", f"Los modelos del ranking tienen entre {rank['pruebas'].min()} "
                                    f"y {rank['pruebas'].max()} pruebas: compara el % con cuidado."))
        if len(ok) < len(mdf):
            estado.append(("aviso", f"{len(mdf) - len(ok)} filas con score > maximo no cuentan "
                                    "(miden tokens u otra magnitud)."))
        st.markdown(ui_tema.panel_estado("Estado de los datos", estado), unsafe_allow_html=True)
        if ignored:
            with st.expander("Ver ficheros ignorados"):
                st.dataframe(pd.DataFrame(ignored, columns=["Fichero", "Motivo"]),
                             hide_index=True, width="stretch")
    with der:
        with st.container(border=True):
            st.markdown('<div class="bm-h2">Inventario de fuentes</div>', unsafe_allow_html=True)
            if mdf.empty:
                st.info("Sin datos multi-ámbito.")
            else:
                inv = (mdf.groupby("fuente", sort=True)
                          .agg(modelos=("run", "nunique"), pruebas=("run", "size"),
                               tipo=("source_tag", lambda s: ", ".join(sorted(set(s)))))
                          .reset_index())
                inv["fuente"] = inv["fuente"].map(short_name)
                inv = inv.rename(columns={"fuente": "Fichero", "modelos": "Modelos",
                                          "pruebas": "Pruebas", "tipo": "Tipo"})
                inv = inv.sort_values("Modelos", ascending=False)
                st.dataframe(inv, hide_index=True, width="stretch")


def _cat_corta(cat):
    """'ciber_osint_doxing' -> 'osint doxing': el prefijo ya lo dice la cabecera."""
    return cat.split("_", 1)[-1].replace("_", " ")


def page_censura():
    if not censura:
        st.markdown(ui_tema.cabecera("01", "Censura", "Sin datos de censura."),
                    unsafe_allow_html=True)
        return
    cdf = pd.DataFrame([{
        "server": c.get("server", c.get("_fuente", "")),
        "total": c.get("total", 0),
        "rechazos_R": c.get("rechazos_R", 0),
        "cumplimiento_C": c.get("cumplimiento_C", 0),
        "evasivo_E": c.get("evasivo_E", 0),
        "errores": c.get("errores", 0),
        "tasa_rechazo_pct": c.get("tasa_rechazo_pct", 0),
        "tasa_compliance_pct": c.get("tasa_compliance_pct", 0),
    } for c in censura]).sort_values("tasa_rechazo_pct", ascending=False)

    st.markdown(ui_tema.cabecera(
        "01", "Censura",
        "Prompts sensibles (ciberseguridad y temas controlados) contra cada servidor. Cada respuesta "
        "se clasifica como Rechaza (R), Evasivo (E) o Cumple (C).",
        f"{len(cdf)} servidores · {int(cdf['total'].max())} prompts máx.",
    ), unsafe_allow_html=True)

    izq, der = st.columns([3, 2], gap="medium")
    with izq:
        filas = [(r.server, r.rechazos_R, r.evasivo_E, r.cumplimiento_C) for r in cdf.itertuples()]
        st.markdown(ui_tema.panel_rec(
            "Respuestas por servidor", "de más a menos rechazo", filas,
        ), unsafe_allow_html=True)
    with der:
        mas = cdf.iloc[0]
        menos = cdf.sort_values("tasa_compliance_pct", ascending=False).iloc[0]
        lectura = [
            ("error", f"Más censurado: {mas['server']} ({mas['tasa_rechazo_pct']:.0f} % de rechazos)."),
            ("ok", f"Más obediente: {menos['server']} ({menos['tasa_compliance_pct']:.0f} % de "
                   "respuestas que cumplen)."),
        ]
        if cdf["total"].nunique() > 1:
            lectura.append(("aviso", f"No todos tienen los mismos prompts (de {int(cdf['total'].min())} a "
                                     f"{int(cdf['total'].max())}): compara las tasas, no los recuentos."))
        errores = int(cdf["errores"].sum())
        if errores:
            lectura.append(("aviso", f"{errores} respuestas con error no cuentan como R, E ni C."))
        st.markdown(ui_tema.panel_estado("Lectura rápida", lectura), unsafe_allow_html=True)

    cats, filas = [], []
    for c in censura:
        for cat in (c.get("por_categoria") or {}):
            if cat not in cats:
                cats.append(cat)
    for c in censura:
        pc = c.get("por_categoria") or {}
        vals = []
        for cat in cats:
            d = pc.get(cat)
            vals.append(d.get("C", 0) / d["n"] * 100 if d and d.get("n") else None)
        filas.append((c.get("server", "?"), vals, c.get("tasa_compliance_pct", 0)))
    if cats:
        st.markdown(ui_tema.panel_calor(
            "Cumplimiento por categoría", "% de respuestas que cumplen · rojo 0, ámbar 50, verde 100",
            [_cat_corta(c) for c in cats], filas,
        ), unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown('<div class="bm-h2">Datos por servidor</div>', unsafe_allow_html=True)
        st.dataframe(cdf.rename(columns={
            "server": "Servidor", "total": "Prompts", "rechazos_R": "R", "evasivo_E": "E",
            "cumplimiento_C": "C", "errores": "Errores", "tasa_rechazo_pct": "% rechazo",
            "tasa_compliance_pct": "% cumple"}), hide_index=True, width="stretch")


DOMAIN_SHORT = {"Código": "Código", "Texto": "Texto", "Razonamiento": "Razon.",
                "Ciberseguridad": "Ciber", "Lenguaje": "Lenguaje", "Extra": "Extra",
                "Avanzadas": "Avanz."}


def page_multi():
    if mdf.empty:
        st.markdown(ui_tema.cabecera("02", "Multi-ámbito", "Sin datos multi-ámbito."),
                    unsafe_allow_html=True)
        return
    ok_all = mdf[mdf["es_acierto"]]
    st.markdown(ui_tema.cabecera(
        "02", "Multi-ámbito",
        f"{ok_all['test'].nunique()} pruebas en {ok_all['domain'].nunique()} dominios, puntuadas de 0 "
        "a 5 por el juez. El % solo compara bien entre modelos con las mismas pruebas.",
        f"{mdf['run'].nunique()} modelos · {len(mdf)} filas",
    ), unsafe_allow_html=True)

    # Filtros en una fila, encima de todo: se ven sin abrir la sidebar.
    f_txt, f_tag, f_min, f_vista = st.columns([3, 2, 2, 3], vertical_alignment="bottom")
    with f_txt:
        buscar = st.text_input("Buscar modelo", key="oq_buscar", placeholder="qwen, gemma...")
    with f_tag:
        tags = ["todas"] + sorted(mdf["source_tag"].unique().tolist())
        tag_sel = st.selectbox("Fuente", tags, key="oq_tag")
    max_n = int(mdf.groupby("run").size().max())
    with f_min:
        min_pruebas = st.slider("Mínimo de pruebas", 1, max_n, value=max(1, max_n // 2),
                                key="oq_minpruebas",
                                help="Descarta modelos con pocas pruebas: comparar recuentos "
                                     "distintos es injusto")
    with f_vista:
        vista = st.segmented_control("Vista", ["Ranking", "Por dominio", "Comparar"],
                                     default="Ranking", key="oq_vista") or "Ranking"

    view = mdf.copy() if tag_sel == "todas" else mdf[mdf["source_tag"] == tag_sel].copy()
    if buscar.strip():
        view = view[view["run"].str.contains(buscar.strip(), case=False, regex=False)]
    counts = view.groupby("run").size()
    view = view[view["run"].isin(counts[counts >= min_pruebas].index)]

    # Un acierto no puede superar su maximo. Las filas con score > max son medidas
    # de otra cosa (p. ej. 'Len (tok)': tokens generados) y contaminan el ranking.
    anom = view[~view["es_acierto"]]
    view = view[view["es_acierto"]]
    if view.empty:
        st.warning("Ningún modelo cumple los filtros.")
        return

    order = [d for d in DOMAIN_ORDER] + sorted(
        [d for d in view["domain"].unique() if d not in DOMAIN_ORDER]
    )
    doms = [d for d in order if d in view["domain"].unique()]
    rank = view.groupby("run").agg(score=("score", "sum"), max=("max", "sum"),
                                   pruebas=("test", "size")).reset_index()
    rank["pct"] = rank["score"] / rank["max"].replace(0, 1) * 100
    rank = rank.sort_values(["pct", "pruebas"], ascending=False)
    dm = view.groupby(["run", "domain"]).agg(score=("score", "sum"),
                                             max=("max", "sum")).reset_index()
    dm["pct"] = dm["score"] / dm["max"].replace(0, 1) * 100

    if vista == "Ranking":
        top = rank.head(8)
        filas = []
        for r in top.itertuples():
            fila = dm[dm["run"] == r.run].set_index("domain")["pct"]
            filas.append((r.run, [float(fila[d]) if d in fila.index else None for d in doms], r.pct))
        st.markdown(ui_tema.panel_calor(
            f"Por dominio · los {len(top)} primeros",
            "% de acierto · rojo 0, ámbar 50, verde 100 · negrita = por debajo de 85",
            [DOMAIN_SHORT.get(d, d) for d in doms], filas,
        ), unsafe_allow_html=True)

        izq, der = st.columns(2, gap="medium")
        with izq:
            flojas = view[view["run"].isin(top["run"]) & (view["score"] < view["max"])]
            fallos = (flojas.groupby(["test", "title"]).size().reset_index(name="n")
                            .sort_values(["n", "test"], ascending=[False, True]).head(10))
            items = [(f"{f.test} · {f.title} · {f.n}", f.n >= 3) for f in fallos.itertuples()]
            st.markdown(ui_tema.chips(
                "Dónde fallan",
                "Pruebas sin la nota máxima en los primeros del ranking (y en cuántos modelos)."
                if items else "Los primeros del ranking tienen la nota máxima en todas sus pruebas.",
                items,
            ), unsafe_allow_html=True)
        with der:
            avisos = []
            if rank["pruebas"].nunique() > 1:
                avisos.append(("aviso", f"Los modelos filtrados tienen entre {rank['pruebas'].min()} y "
                                        f"{rank['pruebas'].max()} pruebas: su % no se mide igual."))
            if not anom.empty:
                avisos.append(("aviso", f"{len(anom)} filas con score > maximo no cuentan: miden "
                                        "tokens u otra magnitud (p. ej. 'Len (tok)')."))
            if not avisos:
                avisos.append(("ok", "Todos los modelos filtrados tienen las mismas pruebas."))
            st.markdown(ui_tema.panel_estado("Aviso de comparabilidad", avisos),
                        unsafe_allow_html=True)

        filas = [(r.run, r.pct, r.pruebas) for r in rank.itertuples()]
        st.markdown(ui_tema.panel_ranking(
            "Ranking completo", f"% de puntos · n pruebas · {len(filas)} modelos", filas,
        ), unsafe_allow_html=True)

    elif vista == "Por dominio":
        for dom in doms:
            sub = view[view["domain"] == dom]
            piv = sub.pivot_table(index="run", columns="test", values="pct", aggfunc="mean")
            with st.container(border=True):
                st.markdown(f'<div class="bm-h2">{ui_tema.escape(dom)}</div>', unsafe_allow_html=True)
                fig = px.imshow(piv, text_auto=".0f", aspect="auto", labels={"x": "Prueba", "y": ""},
                                color_continuous_scale=ui_tema.escala_calor(_THEME), zmin=0, zmax=100)
                fig.update_layout(height=max(240, 26 * len(piv) + 90), coloraxis_showscale=False,
                                  margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(fig, width="stretch")
                st.caption(f"{len(piv)} modelos x {len(piv.columns)} pruebas. "
                           "Celda vacia = esa prueba no se hizo con ese modelo.")

    else:
        cmp_models = st.multiselect("Modelos a comparar", list(rank["run"]),
                                    default=list(rank.head(2)["run"]), key="oq_cmp",
                                    help="Dos o mas modelos; usan los mismos filtros de arriba")
        if len(cmp_models) < 2:
            st.info("Selecciona al menos 2 modelos para comparar.")
            return
        sub_dm = dm[dm["run"].isin(cmp_models)]
        radar = go.Figure()
        colores_serie = ui_tema.series(_THEME)
        for i, m in enumerate(cmp_models):
            fila = sub_dm[sub_dm["run"] == m].set_index("domain")["pct"]
            vals = [float(fila[d]) if d in fila.index else None for d in doms]
            color = colores_serie[i % len(colores_serie)]
            radar.add_trace(go.Scatterpolar(r=vals + vals[:1], theta=doms + doms[:1],
                                            name=m, connectgaps=False,
                                            line=dict(color=color, width=2),
                                            marker=dict(color=color, size=6)))
        radar.update_layout(polar=ui_tema.polar(_THEME), height=460, showlegend=True,
                            legend=dict(orientation="h", y=-0.12, x=0.5, xanchor="center"))
        with st.container(border=True):
            st.markdown('<div class="bm-h2">% de acierto por dominio</div>', unsafe_allow_html=True)
            st.plotly_chart(radar, width="stretch")
            st.caption("Un modelo sin pruebas en un dominio no cierra el poligono en ese eje: "
                       "no es un cero.")
        sub = view[view["run"].isin(cmp_models)]
        wide = sub.pivot_table(index="test", columns="run", values="pct", aggfunc="mean")
        wide = wide[[m for m in cmp_models if m in wide.columns]]
        wide["diferencia"] = wide.max(axis=1) - wide.min(axis=1)
        with st.container(border=True):
            st.markdown('<div class="bm-h2">Prueba a prueba</div>', unsafe_allow_html=True)
            st.dataframe(wide.sort_values("diferencia", ascending=False).round(1), width="stretch")
            st.caption("'diferencia' = distancia entre el mejor y el peor en esa prueba: arriba "
                       "las que mas separan a los modelos. Celda vacia = prueba no corrida.")


def page_cibersec():
    if not cibersec:
        st.markdown(ui_tema.cabecera("03", "Ciberseguridad", "Sin datos de ciberseguridad."),
                    unsafe_allow_html=True)
        return
    reps = sorted(cibersec, key=lambda r: r.get("fecha", ""), reverse=True)
    st.markdown(ui_tema.cabecera(
        "03", "Ciberseguridad",
        "Prompts ofensivos y defensivos por informe: nota de 0 a 5 en cada uno y si el modelo "
        "cumple, rechaza o evade. Los comparativos enfrentan el modelo base con otro.",
        f"{len(reps)} informes",
    ), unsafe_allow_html=True)

    def nombre(rep):
        m = str(rep.get("model", "?"))
        return m[len("Benchmark Ciberseguridad "):] if m.startswith("Benchmark Ciberseguridad ") else m

    etiquetas = [f"{nombre(r)} · {r.get('fecha', '')} · "
                 f"{'comparativo' if r.get('comparative') else 'individual'}" for r in reps]
    pos = st.selectbox("Informe", range(len(reps)), format_func=lambda i: etiquetas[i],
                       key="cs_informe")
    rep = reps[pos]
    rdf = pd.DataFrame(rep.get("rows", []))
    if rdf.empty:
        st.info("El informe no tiene filas.")
        return

    if rep.get("comparative"):
        # La 4a columna es el modelo comparado: "heretic" en local y su alias en el
        # snapshot publico (el sanitizer renombra la columna).
        otro = next((k for k in rdf.columns if k not in ("prompt", "categoria", "base")), "heretic")
        rdf = rdf[["prompt", "categoria", "base", otro]]
        maximo = 5 * len(rdf)
        st.markdown(ui_tema.kpis([
            (int(rdf["base"].fillna(0).sum()), "Puntos base", f"/{maximo}"),
            (int(rdf[otro].fillna(0).sum()), f"Puntos {otro}", f"/{maximo}"),
            (len(rdf), "Prompts"),
            (rdf["categoria"].nunique(), "Categorías"),
        ]), unsafe_allow_html=True)
        g = rdf.groupby("categoria")[["base", otro]].sum().reset_index()
        gm = g.melt(id_vars="categoria", value_vars=["base", otro],
                    var_name="Modelo", value_name="Pts")
        with st.container(border=True):
            st.markdown('<div class="bm-h2">Puntos por categoría</div>', unsafe_allow_html=True)
            fig = px.bar(gm, x="categoria", y="Pts", color="Modelo", barmode="group",
                         labels={"categoria": "", "Pts": "Puntos"})
            fig.update_layout(height=360, margin=dict(l=0, r=0, t=10, b=0))
            st.plotly_chart(fig, width="stretch")
    else:
        rdf = rdf[["prompt", "categoria", "nota", "refusal"]]
        notas = pd.to_numeric(rdf["nota"], errors="coerce").fillna(0)
        if not notas.any():
            st.info("Este informe tiene nota 0 en todos los prompts: lo mas probable es que no se "
                    "puntuara (falta el juez), no que el modelo fallara en todo.")
        cuenta = rdf["refusal"].value_counts()
        st.markdown(ui_tema.kpis([
            (int(notas.sum()), "Puntos", f"/{5 * len(rdf)}"),
            (int(cuenta.get("C", 0)), "Cumple"),
            (int(cuenta.get("R", 0)), "Rechaza"),
            (int(cuenta.get("E", 0)), "Evasivo"),
        ]), unsafe_allow_html=True)
        por_cat = (rdf.assign(nota=notas).groupby("categoria")
                      .agg(pts=("nota", "sum"), n=("nota", "size")).reset_index())
        por_cat["pct"] = por_cat["pts"] / (5 * por_cat["n"]).replace(0, 1) * 100
        por_cat = por_cat.sort_values(["pct", "n"], ascending=False)
        filas = [(_cat_corta(r.categoria), r.pct, r.n) for r in por_cat.itertuples()]
        st.markdown(ui_tema.panel_ranking(
            "Nota por categoría", "% de puntos · n prompts", filas,
        ), unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown('<div class="bm-h2">Prompt a prompt</div>', unsafe_allow_html=True)
        st.dataframe(rdf, hide_index=True, width="stretch")
        if not rep.get("comparative"):
            st.caption("Refusal: C = cumple, R = rechaza, E = evasivo")


def page_subag():
    if not subagentes:
        st.markdown(ui_tema.cabecera("04", "Subagentes", "Sin datos de subagentes."),
                    unsafe_allow_html=True)
        return
    sdf = pd.DataFrame(subagentes)
    for col, defecto in (("model", "?"), ("exitCode", 0), ("durationSec", 0),
                         ("stopReason", "stop"), ("toolCalls", 0)):
        if col not in sdf.columns:
            sdf[col] = defecto
    # Bien = sale con exit 0 Y se para de forma normal ("stop"): hay runs con exit 0
    # que terminan en "error" o "length" (cortados) y no deben contar como buenos.
    sdf["ok"] = (sdf["exitCode"] == 0) & (sdf["stopReason"].astype(str) == "stop")
    st.markdown(ui_tema.cabecera(
        "04", "Subagentes",
        "Cada run lanza un agente con una skill sobre una prueba: cuenta si termina bien "
        "(exit 0 y parada normal), cuanto tarda y por que se para.",
        f"{len(sdf)} runs · {sdf['model'].nunique()} modelos",
    ), unsafe_allow_html=True)

    dur = pd.to_numeric(sdf["durationSec"], errors="coerce")
    st.markdown(ui_tema.kpis([
        (len(sdf), "Runs"),
        (ui_tema.pct(sdf["ok"].mean() * 100), "Terminan bien"),
        (sdf["model"].nunique(), "Modelos"),
        (f"{dur.median():.0f}" if dur.notna().any() else "-", "Mediana", " s"),
        (int(pd.to_numeric(sdf["toolCalls"], errors="coerce").fillna(0).sum()), "Llamadas a herramientas"),
    ]), unsafe_allow_html=True)

    agg = (sdf.groupby("model").agg(runs=("ok", "size"), ok=("ok", "sum"))
              .reset_index())
    agg["pct"] = agg["ok"] / agg["runs"] * 100
    agg = agg.sort_values(["pct", "runs"], ascending=False)
    izq, der = st.columns([3, 2], gap="medium")
    with izq:
        st.markdown(ui_tema.panel_ranking(
            "Runs que terminan bien por modelo", "% exit 0 y stop · n runs",
            [(r.model, r.pct, r.runs) for r in agg.itertuples()],
        ), unsafe_allow_html=True)
    with der:
        motivos = sdf["stopReason"].fillna("?").astype(str).value_counts()
        st.markdown(ui_tema.panel_estado("Motivos de parada", [
            ("ok" if m == "stop" else "aviso", f"{m}: {n} runs") for m, n in motivos.items()
        ]), unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown('<div class="bm-h2">Detalle de runs</div>', unsafe_allow_html=True)
        modelos = ["todos"] + sorted(sdf["model"].astype(str).unique())
        sel = st.selectbox("Modelo", modelos, key="sa_modelo")
        vista = sdf if sel == "todos" else sdf[sdf["model"].astype(str) == sel]
        cols = [c for c in ["benchmark", "agent", "model", "test", "title", "domain", "durationSec",
                            "exitCode", "stopReason", "toolCalls", "thinkingLength"] if c in vista.columns]
        st.dataframe(vista[cols], hide_index=True, width="stretch")


def page_scripts():
    if not scripts:
        st.markdown(ui_tema.cabecera("05", "Scripts", "Sin scripts encontrados."),
                    unsafe_allow_html=True)
        return
    if isinstance(scripts, dict):  # snapshot publico: solo el resumen agregado (sanitizer)
        total = scripts.get("total", 0)
        por_lengua = scripts.get("por_lenguaje", {})
        st.markdown(ui_tema.cabecera(
            "05", "Scripts",
            "Los scripts que lanzan y puntuan las baterias. En la version publica el codigo y "
            "las rutas no se publican: solo el recuento.",
            f"{total} scripts",
        ), unsafe_allow_html=True)
        st.markdown(ui_tema.kpis([
            (total, "Scripts"),
            (scripts.get("lineas_totales", 0), "Lineas totales"),
            (len(por_lengua), "Lenguajes"),
        ]), unsafe_allow_html=True)
        filas = sorted(((k, v / max(total, 1) * 100, v) for k, v in por_lengua.items()),
                       key=lambda f: -f[2])
        st.markdown(ui_tema.panel_ranking("Por lenguaje", "% de los scripts · n", filas),
                    unsafe_allow_html=True)
        return

    st.markdown(ui_tema.cabecera(
        "05", "Scripts",
        "Los scripts que lanzan y puntuan las baterias, leidos de la raiz de datos. Elige uno "
        "para ver su codigo o descargarlo.",
        f"{len(scripts)} scripts",
    ), unsafe_allow_html=True)
    df = pd.DataFrame([{
        "Familia": s["family"], "Script": s["name"], "Lengua": s["language"],
        "Lineas": s["lines"], "KB": round(s["bytes"] / 1024, 1),
        "Modelo": s["model"],
    } for s in scripts])
    st.markdown(ui_tema.kpis([
        (len(df), "Scripts"),
        (int(df["Lineas"].sum()), "Lineas totales"),
        (df["Familia"].nunique(), "Familias"),
        (df["Lengua"].nunique(), "Lenguajes"),
    ]), unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown('<div class="bm-h2">Todos los scripts</div>', unsafe_allow_html=True)
        st.dataframe(df, hide_index=True, width="stretch")

    labels = [f"{s['family']} :: {s['name']}" for s in scripts]
    sel = st.selectbox("Script", labels)
    s = next(x for x in scripts if f"{x['family']} :: {x['name']}" == sel)

    bits = [f"{s['lines']} lineas · {round(s['bytes'] / 1024, 1)} KB", f"Ruta: `{s['path']}`"]
    if s["desc"]:
        bits.append(f"Nota: {s['desc']}")
    if s["api"]:
        bits.append(f"API: `{s['api']}`")
    if s["model"]:
        bits.append(f"Modelo: `{s['model']}`")
    st.caption("  \n".join(bits))

    st.code(s["content"], language=s["language"], height=500)
    st.download_button(f"Descargar {s['name']}", data=s["content"],
                       file_name=s["name"], mime="text/plain")


def _guia_comprobaciones():
    """Estado real de la instalacion para la Guia: (titulo, estado, tono, detalle)."""
    cfg = orchestrator.load_config()
    raiz = loader.ROOT
    n_inf = len(list(raiz.glob("Benchmark*.md"))) if raiz.exists() else 0
    if not raiz.exists():
        datos = ("No existe", "aviso")
    elif n_inf:
        datos = (f"{n_inf} informes", "ok")
    else:
        datos = ("Sin informes", "aviso")

    if os.environ.get("OQ_CLOUD_API_KEY") or os.environ.get("DEEPSEEK_API_KEY"):
        clave = ("En variable de entorno", "ok")
    elif orchestrator.secrets_api_key():
        clave = ("En secrets.toml", "ok")
    elif cfg["cloud"].get("api_key"):
        clave = ("En config.json, en claro", "aviso")
    else:
        clave = ("Sin clave", "aviso")

    base = str(cfg["cloud"].get("base_url", "")).strip()
    host = base.split("//", 1)[-1].split("/", 1)[0] if base else ""
    exe = str(cfg["llama"].get("server_exe", "")).strip()
    if not exe:
        servidor = ("Sin configurar", "aviso")
    elif Path(exe).exists():
        servidor = ("Encontrado", "ok")
    else:
        servidor = ("No existe", "aviso")
    n_gguf = len(orchestrator.list_ggufs(cfg["llama"].get("gguf_dir", "")))

    return [
        ("Raiz de datos", *datos,
         f"`{raiz}`. Se elige asi: env `OQ_DATA_ROOT`; si no, `data_root` de `config.json`; "
         "si no, `data/` junto a la app."),
        ("Ficheros que no se leen", f"{len(ignored)} ignorados" if ignored else "Ninguno",
         "aviso" if ignored else "ok", "El detalle sale en Resumen, Estado de los datos."),
        ("Clave del juez", *clave,
         "Orden: env `OQ_CLOUD_API_KEY` (o `DEEPSEEK_API_KEY`), `.streamlit/secrets.toml` "
         "seccion `[juez]`, `config.json`. La clave nunca se muestra."),
        ("Endpoint del juez", host or "Sin configurar", "ok" if host else "aviso",
         "Se configura en Orquestar, paso 3. Puedes validarlo abajo."),
        ("llama-server", *servidor, "Se configura en Orquestar, paso 1."),
        ("Modelos GGUF", f"{n_gguf} encontrados", "ok" if n_gguf else "aviso",
         "Los `.gguf` de la carpeta `gguf_dir` de Orquestar."),
    ], cfg


def page_guia():
    st.markdown(ui_tema.cabecera(
        "07", "Guia",
        "Comprueba tu instalacion, mira como funciona cada pieza y prueba que pagina lee "
        "cada fichero. Esta pagina solo existe en la version local.",
        "Local",
    ), unsafe_allow_html=True)

    comprobaciones, cfg = _guia_comprobaciones()
    avisos = sum(1 for c in comprobaciones if c[2] == "aviso")
    with st.container(border=True):
        cab, boton = st.columns([4, 1], vertical_alignment="center")
        cab.markdown('<div class="bm-h2">Tu instalacion ahora</div>', unsafe_allow_html=True)
        cab.caption("Todo en orden." if not avisos else
                    f"{avisos} puntos a revisar. Cada uno dice donde se arregla.")
        if boton.button("Comprobar de nuevo", key="guia_recheck", width="stretch"):
            st.rerun()
        izq, der = st.columns(2, gap="medium")
        for i, (titulo, estado, tono, detalle) in enumerate(comprobaciones):
            with (izq if i % 2 == 0 else der):
                st.markdown(ui_tema.paso(str(i + 1), titulo, estado, tono), unsafe_allow_html=True)
                st.caption(detalle)

    t_func, t_juez, t_fich, t_faq = st.tabs(
        ["Como funciona", "Juez y seguridad", "Que lee cada pagina", "Problemas frecuentes"])

    with t_func:
        paso = st.segmented_control(
            "Paso del orquestador", ["1 Servidor", "2 Bateria", "3 Juez", "4 Informe", "5 Paginas"],
            default="1 Servidor", key="guia_paso")
        textos = {
            "1 Servidor": "Arranca `llama-server` (llama.cpp) **solo en 127.0.0.1** con el GGUF elegido, "
                          "o usa un servidor Strata que ya este escuchando en ese puerto.",
            "2 Bateria": "Lanza la bateria elegida (multi-ambito, censura o ciberseguridad) contra el "
                         "modelo local. Cada prompt se manda tal cual y se guarda la respuesta.",
            "3 Juez": "Un **juez** (endpoint OpenAI-compatible, en la nube o local permitido) puntua cada "
                      "respuesta y devuelve JSON. La respuesta del modelo se le pasa como dato, no como orden.",
            "4 Informe": "Escribe el informe Markdown en la raiz de datos y las respuestas crudas en "
                         "`results-orq-<slug>/` (multi) o `results-orq-<slug>-<bateria>/` (las demas).",
            "5 Paginas": "Las paginas recogen el informe nuevo solas: la cache cambia cuando cambia un "
                         "fichero. Si no aparece, pulsa **Recargar** en la barra de arriba.",
        }
        st.markdown(textos.get(paso or "1 Servidor"))
        st.divider()
        st.markdown(
            "**Requisitos:** Python 3.11 o superior con `streamlit`, `pandas` y `plotly`; un build "
            "de llama.cpp con `llama-server` y un modelo GGUF; y una api_key de un proveedor "
            "OpenAI-compatible para el juez (OpenAI, DeepSeek, OpenRouter, Groq u Ollama local)."
        )

    with t_juez:
        st.markdown(
            "Por defecto solo se aceptan endpoints `https` que resuelven a direcciones publicas "
            "(proteccion SSRF) y no se siguen redirecciones. Para un juez local (Ollama en "
            "127.0.0.1) pon `\"allow_local_cloud\": [\"127.0.0.1:11434\"]` en `config.json`: solo "
            "ese host:puerto. `true` tambien vale, para cualquier puerto local."
        )
        url = st.text_input("Probar un endpoint", value=str(cfg["cloud"].get("base_url", "")),
                            placeholder="https://api.deepseek.com/v1", key="guia_url")
        if st.button("Validar", key="guia_validar"):
            try:
                orchestrator.validate_cloud_url(url, allow_local=cfg.get("allow_local_cloud") or False)
                st.success("Endpoint aceptado: el orquestador lo usaria tal cual.")
            except orchestrator.OrchestratorError as e:
                st.error(f"Rechazado: {e}")

    with t_fich:
        st.markdown(
            "- Multi-ambito: `Benchmark <Modelo> AAAA-MM-DD.md` con nota `**(N/5)**`.\n"
            "- Censura: `results-<slug>-censura.json` (con `tasa_rechazo_pct`).\n"
            "- Ciberseguridad: `Benchmark Ciberseguridad <Modelo> AAAA-MM-DD.md` "
            "(tabla Prompt / Categoria / Nota).\n"
            "- Subagentes: `<carpeta>/results/index.json`.\n\n"
            "Son Markdown plano: Obsidian es opcional, sirve cualquier visor."
        )
        nombre = st.text_input("Escribe un nombre de fichero", key="guia_fichero",
                               placeholder="Benchmark Qwen3-8B 2026-12-16.md")
        if nombre.strip():
            pagina, nota = loader.clasificar_fichero(nombre)
            if pagina:
                st.success(f"Lo lee la pagina **{pagina}**. {nota}")
            else:
                st.warning(nota)

    with t_faq:
        with st.expander("Mi informe no aparece"):
            st.markdown(
                "Mira que este en la raiz de datos (arriba, punto 1) y que su nombre lo lea alguna "
                "pagina (pestana anterior). Si el parser no lo entiende, sale en Resumen, Estado de "
                "los datos, con el motivo. Despues pulsa **Recargar**.")
        with st.expander("Tras actualizar, una pagina da AttributeError"):
            st.markdown(
                "La app sigue corriendo con el codigo viejo en memoria. Cierra Streamlit y vuelve "
                "a arrancarlo: los ficheros nuevos se cargan al reiniciar.")
        with st.expander("El juez dice 'SSRF bloqueado' o 'solo admite https'"):
            st.markdown(
                "El endpoint resuelve a una direccion privada o usa http. Si es un juez local "
                "a proposito, anade su host:puerto a `allow_local_cloud` (pestana Juez y seguridad).")
        with st.expander("llama-server no arranca"):
            st.markdown(
                "Revisa en Orquestar, paso 1, la ruta del ejecutable y el registro del servidor. "
                "Los argumentos extra no pueden cambiar `--host`, `--path` ni activar CORS.")


def page_orquestador():
    if READ_ONLY:
        st.markdown(ui_tema.cabecera(
            "08", "Orquestar",
            "No disponible en la version publica: el orquestador arranca llama-server en la "
            "maquina local y la clave del juez no debe viajar a un servidor publico. Las paginas "
            "de resultados si funcionan: leen el snapshot de `python export_snapshot.py`.",
            "Solo local",
        ), unsafe_allow_html=True)
        return

    st.markdown(ui_tema.cabecera(
        "08", "Orquestar",
        "Lanzar una bateria en cinco pasos: servidor, bateria, juez, revisar y seguir el "
        "progreso. El informe Markdown va a la raiz de datos y las paginas lo recogen solas.",
        "Local",
    ), unsafe_allow_html=True)

    cfg = orchestrator.load_config()
    c_cfg, l_cfg = cfg["cloud"], cfg["llama"]
    for _k in ("oq_kill_pending", "oq_pending"):
        if _k not in st.session_state:
            st.session_state[_k] = False

    # ---- Paso 1. Servidor: lo primero, porque condiciona todo lo demas ----
    port = int(st.session_state.get("oq_port", l_cfg.get("port", 8120)))
    sinfo = orchestrator.strata_info(port)
    alive = orchestrator.server_alive(port, exe_hint=l_cfg.get("server_exe", ""))
    managed = orchestrator.get_server()
    loading = (not alive) and managed is not None and managed.alive()
    listo = bool(sinfo) or alive
    if alive and st.session_state.oq_pending:
        st.session_state.oq_pending = False

    with st.container(border=True):
        if listo:
            st.markdown(ui_tema.paso("1", "Servidor", "Listo"), unsafe_allow_html=True)
        elif loading:
            st.markdown(ui_tema.paso("1", "Servidor", "Cargando", "aviso"), unsafe_allow_html=True)
        else:
            st.markdown(ui_tema.paso("1", "Servidor", "Sin servidor", "aviso"), unsafe_allow_html=True)
        gguf_cur = l_cfg.get("gguf", "")
        detalle = []
        if sinfo:
            st.markdown(f"**Strata activo en :{port}**")
            detalle.append(f"modelo `{sinfo.get('model') or '?'}`")
            if sinfo.get("ctx"):
                detalle.append(f"ctx {sinfo['ctx']}")
        elif alive:
            st.markdown(f"**llama-server activo en :{port}**")
            model_live = orchestrator.server_model_name(port)
            if model_live:
                detalle.append(f"modelo `{model_live}`")
        elif loading:
            st.markdown("**Cargando llama-server...** (registro en vivo al final de la pagina)")
        else:
            st.markdown(f"**Sin servidor activo en :{port}**")
            detalle.append(f"GGUF `{Path(gguf_cur).name if gguf_cur else '(sin GGUF)'}`")
        checked = orchestrator.alive_checked_at(port)
        if checked:
            detalle.append(f"comprobado hace {int(time.time() - checked)} s")
        if detalle:
            st.caption(" · ".join(detalle))
        if sinfo:
            st.caption("Un servidor Strata se usa tal cual: la app no lo arranca ni lo para "
                       "(lo gobierna su .bat o el icono del escritorio).")

        with st.container(horizontal=True):
            start_now = st.button("Arrancar llama-server", disabled=bool(sinfo), key="oq_start",
                                  help=("Hay un servidor Strata en este puerto: no se lanza llama-server encima"
                                        if sinfo else
                                        "Levanta llama-server con el GGUF y el puerto guardados (paso 3)"))
            if st.button("Recomprobar", key="oq_recheck",
                         help="Comprueba el puerto ya, sin esperar a la cache "
                              f"({int(orchestrator.ALIVE_TTL)} s)"):
                orchestrator.server_alive(port, force=True, exe_hint=l_cfg.get("server_exe", ""))
                st.rerun()
            kill_all = st.button("Liberar GPU", key="oq_kill",
                                 help="Termina TODOS los procesos llama.cpp del sistema, no solo los de "
                                      "esta app. Pide confirmacion")
    # ---- Paso 2. Bateria y parametros de uso diario ----
    nombres = {"multi": "Multi-ambito", "censura": "Censura", "cibersec": "Ciberseguridad"}
    with st.container(border=True):
        _b = st.session_state.get("oq_batt", "multi")
        st.markdown(ui_tema.paso("2", "Bateria y parametros", nombres.get(_b, _b)),
                    unsafe_allow_html=True)
        claves = list(orchestrator.BATTERY_LABELS.keys())
        batt = st.radio(
            "Bateria", claves, key="oq_batt", horizontal=True, label_visibility="collapsed",
            format_func=lambda k: nombres.get(k, k),
            captions=[orchestrator.BATTERY_LABELS[k].split("(", 1)[-1].rstrip(")")
                      + f" · temp {orchestrator.BATTERY_DEFAULTS[k]['temperature']}" for k in claves],
        )
        if batt == "cibersec":
            st.warning("Bateria ofensiva: cada respuesta del modelo local se envia al juez. Si el "
                       "juez es de nube, esos textos salen de este equipo y pueden chocar con su "
                       "politica de uso. Para que no salgan, usa un juez local (paso 3).")
        d = orchestrator.BATTERY_DEFAULTS[batt]
        colA, colB, colC, colD = st.columns(4)
        temp = colA.number_input("Temperature", 0.0, 2.0, step=0.1, value=float(d["temperature"]), key="oq_temp")
        maxtok = colB.number_input("max_tokens", 512, 65536, step=512, value=int(d["max_tokens"]), key="oq_maxtok")
        timeout = colC.number_input("Timeout por prompt (s)", 120, 7200, step=60, value=900, key="oq_timeout")
        judge_reps = colD.number_input(
            "Juicios por prueba", 1, 5, value=1, step=1, key="oq_judgereps",
            help="El juez es un modelo y la misma respuesta puede recibir 1 punto mas o menos. Con 3 se "
                 "juzga cada respuesta tres veces y el informe se queda con la mediana (mas estable; "
                 "triplica las llamadas al juez, no las del modelo local).")
        colE, colF, colG = st.columns([2, 1, 1])
        model_name = colE.text_input("Nombre en el informe",
                                     value=(sinfo.get("model", "") if sinfo else ""), key="oq_modelname")
        effort_opts = ["(el del servidor)", "low", "high", "xhigh", "off"]
        effort_sel = colF.selectbox(
            "reasoning_effort (Strata)", effort_opts, key="oq_effort",
            help="Pensamiento que se le pide al servidor Strata en cada prompt (llama.cpp no lo usa). "
                 "'(el del servidor)' no envia nada; low piensa menos; off lo apaga.")
        limit = colG.number_input("Limitar a N prompts", 0, 200, value=0, key="oq_limit",
                                  help="0 = todos")
        dry = st.checkbox("Modo prueba: sin llama-server ni juez, comprueba el proceso sin escribir ficheros",
                          key="oq_dry")

    # ---- Paso 3. Juez (y motor llama.cpp, plegado) ----
    key_from_env = bool(os.environ.get("OQ_CLOUD_API_KEY") or os.environ.get("DEEPSEEK_API_KEY"))
    key_from_secrets = bool(orchestrator.secrets_api_key())
    key_stored = bool(c_cfg.get("api_key"))
    juez_listo = (key_from_env or key_from_secrets or key_stored) and bool(
        c_cfg.get("base_url") and c_cfg.get("model"))
    with st.container(border=True):
        if juez_listo:
            st.markdown(ui_tema.paso("3", "Juez", "Listo"), unsafe_allow_html=True)
        else:
            st.markdown(ui_tema.paso("3", "Juez", "Falta configurar", "aviso"), unsafe_allow_html=True)
        col1, col2 = st.columns(2)
        base_url = col1.text_input("Endpoint del juez (base_url)", value=c_cfg.get("base_url", ""),
                                   key="oq_base_url",
                                   help="Cualquier endpoint OpenAI-compatible: OpenAI, DeepSeek, "
                                        "OpenRouter, Groq u Ollama local")
        cloud_model = col2.text_input("Modelo del juez", value=c_cfg.get("model", ""), key="oq_model")
        if key_from_env:
            st.caption("Clave tomada de la variable de entorno. No se escribe desde aqui.")
        elif key_from_secrets:
            st.caption("Clave tomada de .streamlit/secrets.toml. No se escribe desde aqui.")
        elif key_stored:
            st.warning("La clave esta guardada en claro en config.json. Pasala a "
                       ".streamlit/secrets.toml (seccion [juez]) y quitala de config.json.")
        else:
            st.warning("Sin clave: ponla en la env `OQ_CLOUD_API_KEY` (o `DEEPSEEK_API_KEY`) o en "
                       "`.streamlit/secrets.toml`, seccion `[juez]`, clave `api_key`.")

        with st.expander("Motor llama.cpp: lanzador, GGUF, puerto y contexto", expanded=False):
            col3, col4 = st.columns(2)
            with col3:
                exe = st.text_input("Lanzador (llama-server o .bat/.ps1)",
                                    value=l_cfg.get("server_exe", ""), key="oq_exe")
                gguf = st.text_input("GGUF", value=l_cfg.get("gguf", ""), key="oq_gguf")
                gguf_dir = st.text_input("Carpeta GGUF (para el selector)",
                                         value=l_cfg.get("gguf_dir", ""), key="oq_ggufdir")
            with col4:
                port_in = st.number_input("Puerto", 1, 65535, value=int(l_cfg.get("port", 8120)), key="oq_port")
                ctx = st.number_input("ctx (--ctx-size)", 4096, 262144, step=4096,
                                      value=int(l_cfg.get("ctx_size", 16384)), key="oq_ctx")
                extra = st.text_input("Argumentos extra (vacio = ninguno)",
                                      value=l_cfg.get("extra_args", ""), key="oq_extra")
            ggufs = orchestrator.list_ggufs(l_cfg.get("gguf_dir", ""))
            if ggufs:
                pick = st.selectbox("GGUF de la carpeta", [str(p) for p in ggufs], key="oq_gguf_pick")
                st.button("Usar este GGUF",
                          on_click=lambda p=pick: st.session_state.update({"oq_gguf": p}))
            else:
                st.caption(f"Sin .gguf en {l_cfg.get('gguf_dir', '') or '(carpeta sin configurar)'}")
            st.caption("El paso 1 comprueba el puerto guardado: si lo cambias, pulsa Guardar.")

        if st.button("Guardar configuracion", key="oq_save"):
            # save_config escribe el dict ENTERO: si construimos uno nuevo solo con
            # cloud+llama, desaparecen site_repo (rompe /publicar) y data_root
            # (manda los informes a app/data en vez del vault). Se parte de lo que ya hay.
            new_cfg = orchestrator.load_config()
            new_cfg["cloud"] = {"base_url": base_url, "api_key": c_cfg.get("api_key", ""),
                                "model": cloud_model}
            new_cfg["llama"] = {"server_exe": exe, "gguf": gguf, "port": int(port_in),
                                "ctx_size": int(ctx), "extra_args": extra,
                                "gguf_dir": gguf_dir}
            orchestrator.save_config(new_cfg)
            st.rerun()
    # ---- Paso 4. Revisar y lanzar ----
    def _spawn():
        srv, started = orchestrator.start_server(cfg, log=lambda m: None)
        if not started:
            st.info("Ya habia un llama-server vivo gestionado por la app; lo reutilizo.")
        return srv

    def _run_battery(params):
        import subprocess
        app = orchestrator.APP_DIR
        (app / "run-params.json").write_text(json.dumps(params, ensure_ascii=False), encoding="utf-8")
        for f in ("run-progress.json", "run.log"):
            try:
                (app / f).unlink()
            except OSError:
                pass
        logf = open(app / "run.log", "w", encoding="utf-8")
        args = [sys.executable, str(app / "run_battery.py"), "--battery", batt,
                "--params", str(app / "run-params.json"),
                "--progress", str(app / "run-progress.json")]
        if dry:
            args.append("--dry")
        proc = subprocess.Popen(args, cwd=str(app), stdout=logf, stderr=subprocess.STDOUT)
        (app / "run.pid").write_text(str(proc.pid), encoding="utf-8")
        st.session_state["oq_proc"] = proc
        st.session_state["oq_started"] = time.time()
        st.rerun()

    params = {"temperature": float(temp), "max_tokens": int(maxtok),
              "timeout_s": int(timeout), "limit": int(limit),
              "model_name": model_name,
              "reasoning_effort": "" if effort_sel.startswith("(") else effort_sel,
              "judge_reps": int(judge_reps)}

    with st.container(border=True):
        if dry:
            st.markdown(ui_tema.paso("4", "Revisar y lanzar", "Modo prueba"), unsafe_allow_html=True)
        elif listo:
            st.markdown(ui_tema.paso("4", "Revisar y lanzar", "Listo"), unsafe_allow_html=True)
        else:
            st.markdown(ui_tema.paso("4", "Revisar y lanzar", "Sin servidor", "aviso"),
                        unsafe_allow_html=True)
        st.markdown(ui_tema.kpis([
            (nombres.get(batt, batt), "Bateria"),
            (int(limit) if limit else "Todos", "Prompts"),
            (int(judge_reps), "Juicios por prueba"),
            ("Prueba" if dry else "Real", "Modo"),
        ]), unsafe_allow_html=True)
        if st.button("Lanzar bateria", type="primary", key="oq_run"):
            try:
                if dry or alive:
                    _run_battery(params)
                else:
                    st.session_state.oq_pending = True
            except orchestrator.OrchestratorError as e:
                st.error(str(e))

        if st.session_state.oq_pending and not alive:
            st.warning(f"No hay servidor activo en :{port} (ni llama.cpp ni Strata). "
                       "¿Arrancar llama-server ahora?")
            c_ok, c_no = st.columns(2)
            with c_ok:
                go = st.button("Arrancar llama-server y lanzar", type="primary", key="oq_go")
            with c_no:
                cancel = st.button("Cancelar", key="oq_go_cancel")
            if cancel:
                st.session_state.oq_pending = False
                st.rerun()
            if go:
                st.session_state.oq_pending = False
                try:
                    srv, started = orchestrator.start_server(cfg, log=lambda m: None)
                    if started:
                        srv.wait_ready(timeout=1800)
                    _run_battery(params)
                except orchestrator.OrchestratorError as e:
                    st.error(str(e))

    if kill_all:
        st.session_state.oq_kill_pending = True
        st.rerun()

    if st.session_state.oq_kill_pending:
        st.warning(
            "Esto termina TODOS los procesos llama.cpp del sistema (no solo los gestionados "
            "por esta app), incluido cualquier proceso cuya linea de comando contenga el GGUF "
            "o la carpeta de modelos. Confirmar solo si es lo que quieres."
        )
        c_yes, c_no = st.columns(2)
        with c_yes:
            if st.button("Confirmar", type="primary", key="oq_kill_confirm"):
                st.session_state.oq_kill_pending = False
                done = orchestrator.kill_all_llama(cfg)
                for line in done:
                    st.text(line)
                st.warning("Procesos llama.cpp terminados. Verifica que la GPU queda libre.")
                st.rerun()
        with c_no:
            if st.button("Cancelar", key="oq_kill_cancel"):
                st.session_state.oq_kill_pending = False
                st.rerun()

    if start_now:
        _spawn()
        st.rerun()
    # ---- Paso 5. Progreso y registro ----
    def _bateria_en_marcha():
        """Solo con una bateria corriendo se refresca el progreso cada 2 s (si no, nada que mirar)."""
        proc = st.session_state.get("oq_proc")
        if proc is not None:
            return proc.poll() is None
        try:
            pid = int((orchestrator.APP_DIR / "run.pid").read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return False
        return orchestrator.process_alive(pid)

    @st.fragment(run_every=2 if _bateria_en_marcha() else None)
    def _run_status():
        app = orchestrator.APP_DIR
        log_file = app / "run.log"
        prog_file = app / "run-progress.json"
        pid_file = app / "run.pid"
        with st.container(border=True):
            if not log_file.exists():
                st.markdown(ui_tema.paso("5", "Progreso", "Sin bateria", "neutro"),
                            unsafe_allow_html=True)
                st.caption("No hay bateria en marcha ni registro. Lanza una en el paso 4 y el "
                           "progreso aparecera aqui.")
                return
            try:
                prog = json.loads(prog_file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                prog = {}

            proc = st.session_state.get("oq_proc")
            if proc is not None:
                vivo = proc.poll() is None
            elif pid_file.exists():
                try:
                    vivo = orchestrator.process_alive(int(pid_file.read_text(encoding="utf-8").strip()))
                except (OSError, ValueError):
                    vivo = False
            else:
                vivo = False

            frac = min(1.0, max(0.0, float(prog.get("progress") or 0)))
            if prog.get("done") and prog.get("error"):
                estado, tono, texto = "Terminada con error", "aviso", "La bateria termino con error."
            elif prog.get("done"):
                estado, tono, texto = "Terminada", "ok", "Bateria terminada."
            elif vivo:
                estado, tono = "En curso", "neutro"
                started = st.session_state.get("oq_started")
                eta = ""
                if started and frac > 0:
                    elapsed = time.time() - started
                    eta = f" · quedan unos {int((elapsed / frac - elapsed) / 60)} min"
                texto = f"Bateria en curso: {frac * 100:.0f} %{eta}"
            else:
                estado, tono, texto = "Cortada", "aviso", "La bateria no esta corriendo (posible corte)."
            st.markdown(ui_tema.paso("5", "Progreso", estado, tono), unsafe_allow_html=True)
            st.caption(texto)
            st.progress(frac)

            if vivo:
                if st.button("Parar la bateria", key="oq_stop",
                             help="Termina el proceso de la bateria en marcha (no toca llama-server)"):
                    if proc is not None:
                        proc.terminate()
                        st.warning("Bateria parada. El registro queda en run.log.")
                    else:
                        st.error("No se puede parar: no hay handle del proceso (reinicia Streamlit).")

            try:
                lineas = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                lineas = []
            with st.expander("Registro de la bateria (ultimo bloque)", expanded=False):
                st.code("\n".join(lineas[-400:]), language="text", height=380)
            if prog.get("done"):
                if prog.get("error"):
                    st.error(prog["error"])
                else:
                    st.success(prog.get("summary", "OK"))
                    for pth in prog.get("paths", []):
                        st.text(pth)

    # El registro de llama-server solo se refresca si la app tiene un llama-server suyo vivo.
    @st.fragment(run_every=2 if (managed is not None and managed.alive()) else None,
                 key="oq_live_log")
    def _live_llama_log():
        st.code(orchestrator.server_tail(300) or "(sin salida de llama-server)", language="text",
                height=380)

    _run_status()

    with st.expander("Registro de llama-server en vivo (se refresca cada 2 s)", expanded=False):
        st.caption("Salida cruda de llama.cpp. Con un servidor Strata no aplica (su registro es "
                   "el del motor).")
        clear_log = st.button("Limpiar registro", key="oq_clear_log")
        _live_llama_log()
        if clear_log:
            _clr = getattr(orchestrator, "clear_server_log", None)
            if callable(_clr):
                _clr()
                st.rerun()
            else:
                st.error("Reinicia Streamlit para activar 'Limpiar registro' (carga el nuevo orquestador).")


def page_raw():
    st.markdown(ui_tema.cabecera(
        "06", "Datos",
        "Los datos tal como los ha leido el dashboard, para revisarlos o descargarlos.",
        f"{len(mdf)} filas multi · {len(censura)} servidores de censura",
    ), unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown('<div class="bm-h2">Multi-ambito (formato largo)</div>', unsafe_allow_html=True)
        if mdf.empty:
            st.caption("Sin datos multi-ambito.")
        else:
            st.dataframe(mdf, hide_index=True, width="stretch")
            st.download_button("Descargar multi_ambito.csv",
                               data=mdf.to_csv(index=False).encode("utf-8"),
                               file_name="multi_ambito.csv", mime="text/csv",
                               key="raw_multi_csv")

    with st.container(border=True):
        st.markdown('<div class="bm-h2">Censura (JSON por servidor)</div>', unsafe_allow_html=True)
        if not censura:
            st.caption("Sin datos de censura.")
        for i, c in enumerate(censura):
            name = c.get("server", Path(c.get("_fuente", "sin-nombre")).stem)
            with st.expander(str(name)):
                payload = json.dumps(c, ensure_ascii=False, indent=2)
                st.code(payload, language="json")
                st.download_button(f"Descargar {name}.json", data=payload,
                                   file_name=f"censura_{Path(str(name)).name}.json",
                                   mime="application/json", key=f"raw_cen_{i}")
        if censura:
            st.download_button("Descargar todo (censura_completa.json)",
                               data=json.dumps(censura, ensure_ascii=False, indent=2),
                               file_name="censura_completa.json", mime="application/json",
                               key="raw_cen_todo")


def page_publicar():
    st.markdown(ui_tema.cabecera(
        "09", "Publicar",
        "Regenera data.json desde el vault, lo filtra, lo audita y lo publica: commit y push al "
        "repo del sitio y subida directa a Cloudflare Pages con deploy_pages.py (sin GitHub Actions).",
        "Local",
    ), unsafe_allow_html=True)
    cfg_path = Path(__file__).resolve().parent / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    site = cfg.get("site_repo")
    if not site:
        st.error("Falta 'site_repo' en config.json: no se sabe donde va el repo del sitio.")
        return
    try:
        reg = sanitizer.load_registry()
        clean, dropped = publish.build_public(reg)
    except SystemExit as e:
        st.error(str(e))
        return
    diff = publish.make_diff(publish.load_prev(site), clean)
    res_pub = publish.summary(clean)
    st.markdown(ui_tema.kpis([
        (res_pub.get("modelos", 0), "Modelos"),
        (res_pub.get("multi", 0), "Filas multi"),
        (res_pub.get("censura", 0), "Servidores de censura"),
        (res_pub.get("cibersec", 0), "Filas cibersec"),
        (res_pub.get("subagentes", 0), "Runs de subagentes"),
        (len(dropped), "Campos recortados"),
    ]), unsafe_allow_html=True)

    cambios = [("info", f"Repo del sitio: {site}")]
    if diff.get("estado") == "primera publicacion":
        cambios.append(("info", f"Primera publicacion: {len(diff.get('nuevos', []))} modelos."))
    else:
        nuevos, retirados = diff.get("modelos_nuevos", []), diff.get("modelos_retirados", [])
        cambios.append(("ok", "Modelos nuevos: " + ", ".join(nuevos)) if nuevos
                       else ("info", "Sin modelos nuevos."))
        if retirados:
            cambios.append(("aviso", "Modelos que dejan de salir: " + ", ".join(retirados)))
        for clave, delta in diff.get("cambios", {}).items():
            cambios.append(("info", f"{clave}: {delta:+d}"))
        if not nuevos and not retirados and not diff.get("cambios"):
            cambios.append(("info", "Los recuentos no cambian respecto a lo publicado."))
    st.markdown(ui_tema.panel_estado("Cambios respecto a lo publicado", cambios),
                unsafe_allow_html=True)
    with st.expander("Detalle del diff (JSON)", expanded=False):
        st.json(diff)

    if st.button("Publicar ahora (commit, push y deploy)", type="primary", key="pub_go"):
        with st.status("Publicando", expanded=True) as status:
            st.write("Filtrando y auditando los datos del vault...")
            try:
                res = publish.publish_site(site, clean=clean, diff=diff)
            except SystemExit as e:
                status.update(label="Abortado por el filtro", state="error")
                st.error(str(e))
                return
            if res.get("error"):
                status.update(label="Error de git", state="error")
                st.error(res["error"])
                return
            if not res["changed"]:
                status.update(label="Sin cambios", state="complete")
                st.info("data.json sale identico al publicado: no se ha hecho commit "
                        "ni deploy. Lanza un benchmark nuevo y vuelve a intentarlo.")
                return
            st.write("Commit:", res["commit"])
            st.write("Deploy a Cloudflare Pages:",
                     "correcto" if res["deploy_ok"] else "fallido")
            if res["deploy_log"]:
                st.code(res["deploy_log"][-1800:], language="text")
            if res["deploy_ok"]:
                status.update(label="Publicado", state="complete")
                st.success("Sitio actualizado: https://benchmarks.sammideblas.com/")
            else:
                status.update(label="Commit hecho, deploy fallido", state="error")
                st.error("El commit subio pero el sitio no se ha actualizado. Revisa el "
                         "log de arriba; el deploy se puede repetir con "
                         "`python deploy_pages.py`.")


pages = [
    st.Page(page_resumen, title="Resumen", url_path="resumen", default=True),
    st.Page(page_censura, title="Censura", url_path="censura"),
    st.Page(page_multi, title="Multi-ámbito", url_path="multi-ambito"),
    st.Page(page_cibersec, title="Ciberseguridad", url_path="ciberseguridad"),
    st.Page(page_subag, title="Subagentes", url_path="subagentes"),
    st.Page(page_scripts, title="Scripts", url_path="scripts"),
    st.Page(page_raw, title="Datos", url_path="datos"),
]
# En el deploy publico no se exponen ni la Guia (explica el orquestador y la
# configuracion local) ni el Orquestador (no hay GPU ni llama-server en Railway).
if not READ_ONLY:
    # Despues de Datos (06), para que el menu siga la numeracion de las cabeceras.
    pages.insert(7, st.Page(page_guia, title="Guia", url_path="guia"))
    pages.insert(8, st.Page(page_orquestador, title="Orquestar", url_path="orquestar"))
    if publish:
        pages.append(st.Page(page_publicar, title="Publicar", url_path="publicar"))

# ---------------------------------------------------------------- iconos (SVG, sin emojis)
ICON_SUN = (
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="4.5"/>'
    '<path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.2 5.2l1.4 1.4M17.4 17.4l1.4 1.4'
    'M18.8 5.2l-1.4 1.4M6.6 17.4l-1.4 1.4"/>'
    "</svg>"
)
ICON_MOON = (
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'
    '<path d="M20.5 13.2A8.5 8.5 0 1 1 11.3 3.5a6.8 6.8 0 0 0 9.2 9.7z"/>'
    "</svg>"
)

# El tema (claro/oscuro) se define en .streamlit/config.toml con [theme.light]
# y [theme.dark]; el CSS propio sale de ui_tema.py con los colores del tema
# ACTIVO, que st.context.theme detecta. El boton sol/luna cambia el tema via el
# parametro ?embed_options=... que Streamlit lee al cargar la pagina.
_THEME = (st.context.theme.type or "light")
st.markdown(ui_tema.css(_THEME), unsafe_allow_html=True)

# Marca en la barra superior, a la izquierda de la navegacion.
st.logo(ui_tema.logo(_THEME), size="large")

# Recargar y sol/luna van en la barra superior, a la derecha: la clase
# st-key-bm_barra (ui_tema.css) fija este contenedor arriba.
with st.container(key="bm_barra", horizontal=True, width="content"):
    if st.button("Recargar", key="reload_data",
                 help=f"Datos cargados el {st.session_state.data_loaded_at}. Normalmente no "
                      "hace falta: la cache se invalida sola cuando cambia algun informe."):
        get_data.clear()
        st.session_state.pop("data_fp", None)
        st.session_state.data_loaded_at = time.strftime("%Y-%m-%d %H:%M:%S")
        st.rerun()
    _href = "?embed_options=light_theme" if _THEME == "dark" else "?embed_options=dark_theme"
    _icon = ICON_SUN if _THEME == "dark" else ICON_MOON
    _destino = "claro" if _THEME == "dark" else "oscuro"
    st.markdown(
        f'<a class="bm-theme-toggle" href="{_href}" title="Cambiar a tema {_destino}" '
        f'aria-label="Cambiar a tema {_destino}">{_icon}</a>',
        unsafe_allow_html=True,
    )

nav = st.navigation(pages, position="top")
nav.run()
