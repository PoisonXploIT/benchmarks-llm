---
created: 2026-09-15
modified: 2026-12-16
tags: [entornos-ia, readme]
---

# Benchmarks LLM

Dashboard Streamlit para ver y lanzar benchmarks de modelos de lenguaje locales
(llama.cpp o un servidor Strata) juzgados por un modelo de nube o local. Lee informes
en Markdown plano y JSON y los convierte en paneles: ranking, mapas de calor por
dominio y por categoria, censura, ciberseguridad ofensiva y ejecuciones de subagentes.

Los datos son contenido externo: la herramienta no depende de Obsidian ni de ningun
editor. Sirve cualquier carpeta de ficheros Markdown + JSON con el formato de abajo.

## Paginas

Cada pagina lleva una cabecera numerada y el mismo estilo que el sitio publico
(tema claro y oscuro, boton sol/luna y Recargar en la barra superior).

- **Resumen**: el mejor modelo, tarjetas con el volumen de datos, ranking, censura por
  servidor y avisos de los datos (ficheros ignorados, pruebas desiguales).
- **01 Censura**: barras Rechaza / Evasivo / Cumple por servidor, lectura rapida y mapa
  de calor de % que cumple por categoria.
- **02 Multi-ambito**: tres vistas (Ranking, Por dominio y Comparar). Las filas con
  score mayor que el maximo (medidas de tokens, no de acierto) no cuentan y se avisan.
- **03 Ciberseguridad**: selector de informe, tarjetas y nota por categoria. Avisa si un
  informe tiene todas las notas a 0 (sin juez).
- **04 Subagentes**: un run termina bien si sale con exit 0 **y** se para con `stop`.
- **05 Scripts**: en local, tabla, codigo y descarga; en la version publica, solo
  totales por lenguaje.
- **06 Datos**: la tabla multi-ambito (descarga CSV) y los JSON de censura.
- **07 Guia** (solo local): de donde salen los datos, el orquestador y la configuracion.
- **08 Orquestar** (solo local): cinco pasos. Servidor, bateria y parametros, juez,
  revisar y lanzar, progreso. Usa tal cual un servidor Strata si ya escucha en el
  puerto (no lo arranca ni lo para) o arranca `llama-server` en 127.0.0.1. Solo se
  refresca cada 2 s mientras hay algo en marcha.
- **09 Publicar** (solo local, si hay repo del sitio): lo que se va a publicar y lo que
  cambia respecto a lo ya publicado.

## Instalacion

Requisitos: Python 3.11 o superior (usa `tomllib`).

    python -m venv .venv
    .venv\Scripts\activate            (Linux/macOS: source .venv/bin/activate)
    pip install -r requirements.txt

`requirements.lock` es el freeze exacto del entorno de referencia.

## Ejecucion

    streamlit run app.py

Abre http://localhost:8501. `.streamlit/config.toml` fija la direccion 127.0.0.1, el
tema y la seguridad (proteccion XSRF y CORS, subidas de 1 MB como maximo).

## Datos

La app lee la **raiz de datos**, en este orden (ver `paths.py`):

1. La variable de entorno `OQ_DATA_ROOT`.
2. La clave `data_root` de `config.json`.
3. Una carpeta `data/` junto al repo.

Si la raiz no existe, la app lo dice en vez de mostrar paginas vacias. Para probarla
con los informes ficticios de `examples/`:

    $env:OQ_DATA_ROOT = "examples"; streamlit run app.py      (PowerShell)
    OQ_DATA_ROOT=examples streamlit run app.py                (Linux/macOS)

Formatos que lee:

- Multi-ambito: `Benchmark <Modelo> AAAA-MM-DD.md` con nota inline `**(N/5)**`.
- Censura: `results-<slug>-censura.json` (con `tasa_rechazo_pct`) y su md.
- Ciberseguridad: `Benchmark Ciberseguridad <Modelo> AAAA-MM-DD.md` (tabla
  Prompt / Categoria / Nota).
- Subagentes: `results/index.json` de cada carpeta de agentes.

## Pruebas

    python -m unittest discover -s tests -v

No tocan los datos reales: la app de los tests lee `examples/`. Cubren los formatos,
el parser de baterias, SSRF y redirecciones, la clave del juez, los argumentos
prohibidos de llama-server, el tema (contraste AA en claro y oscuro), los componentes
HTML (todo texto se escapa) y que cada pagina se ejecute sin errores.

## Configuracion del orquestador

`config.json` (excluido de git) se crea desde Orquestar, paso 3, o copiando
`config.example.json`. Campos:

- `cloud`: endpoint OpenAI-compatible del juez (`base_url`, `model`).
- `llama`: `server_exe`, `gguf`, `gguf_dir`, `port`, `ctx_size`, `extra_args`.
  `extra_args` no admite `--host`, `--cors...` ni `--path`: llama-server se queda en
  127.0.0.1, sin CORS y sin servir ficheros.
- `allow_local_cloud`: para un juez local. Mejor una lista con el host:puerto exacto,
  por ejemplo `["127.0.0.1:11434"]` (Ollama); `true` admite cualquier puerto local. Un
  juez en la red local sigue bloqueado.
- `site_repo` y `data_root`: repo del sitio publico y raiz de datos.

La clave del juez se busca en este orden: env `OQ_CLOUD_API_KEY` (o
`DEEPSEEK_API_KEY`), `.streamlit/secrets.toml` seccion `[juez]` campo `api_key`
(excluido de git) y, solo por compatibilidad, `config.json`. La app no la escribe
nunca y avisa si sigue en `config.json`.

## Publicar datos (Cloudflare Pages)

Lo que se publica no es la app sino un sitio estatico aparte (`benchmarks-site`)
detras de Cloudflare Access:

- `model_registry.json` (local, excluido de git): alias de modelos descensurados (UC)
  y ofensivos (OF), artefactos de parsing y vetos.
- `sanitizer.py`: quita respuestas crudas, rutas, puertos y fuentes; agrega scripts;
  recorta textos a 200 caracteres. `publish.py` aborta si la auditoria encuentra algo.
- `publish.py`: regenera `data.json`, filtra, compara, hace commit y push al repo del
  sitio y despliega con `deploy_pages.py` (el push solo no despliega).
- `deploy_pages.py`: sube los assets del sitio a Pages por API (nada de README, zips
  ni ficheros ocultos).

Comandos:

    python publish.py --dry-run     (informe: modelos, filas, diff)
    python publish.py               (confirma y publica)

El snapshot completo nunca se versiona ni entra en la imagen Docker
(`.dockerignore`). El `Dockerfile` levanta la app con `BM_READONLY=1` y el snapshot
publico; no se usa para el sitio.

## Uso responsable

La pagina de ciberseguridad y la bateria de censura contienen material ofensivo
destinado a pruebas de seguridad autorizadas y a evaluar la censura de modelos.
Usalo solo en entornos y objetivos donde tengas autorizacion explicita.

## Licencia

MIT. Ver [LICENSE](LICENSE).
