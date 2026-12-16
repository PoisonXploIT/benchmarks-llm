# Cambios

## 2026-12 — Rama `mejora`

Trabajo por tandas pequenas, cada una verificada (rama, ficheros, claves, tests) antes
de su commit. Suite: de 47 a 85 tests.

### Seguridad

- La clave del juez ya no se escribe en `config.json`: se busca en la env, luego en
  `.streamlit/secrets.toml` y, solo por compatibilidad y con aviso, en `config.json`.
- SSRF del juez: solo direcciones publicas (tambien bloquea CGNAT, multicast e IPv4
  mapeadas) y sin redirecciones. Juez local limitado a una lista host:puerto.
- El juez se llama por la IP ya validada, sin volver a resolver el nombre (protege
  del DNS rebinding); el certificado se sigue comprobando contra el nombre.
- `extra_args` de llama-server no admite `--host`, `--cors...` ni `--path`.
- "Liberar GPU" ya no puede matar un servidor Strata ni procesos de Python.
- `config.toml` deja explicitas la proteccion XSRF y CORS y limita subidas a 1 MB.
- La imagen Docker no incluye el snapshot completo.
- Todo texto que va a HTML pasa por componentes que lo escapan.

### Fiabilidad

- Guardado de la configuracion atomico (fichero temporal y `os.replace`).
- Registro persistente `app/orquestador.log` (rotativo, 1 MB y 3 copias): cada
  bateria deja su rastro y, si aborta, la traza del error.
- Respuestas crudas separadas por bateria (`results-orq-<slug>-<bateria>`).
- Modo publico (`BM_READONLY`): Resumen, Ciberseguridad y Scripts funcionan con el
  snapshot publico.
- Subagentes: un run solo cuenta como bueno con exit 0 y parada `stop`.
- Los tests de la app usan `examples/` y no los datos reales.

### Rapidez

- Orquestar solo se refresca cada 2 s mientras hay una bateria o un llama-server
  de la app en marcha.

### Aspecto (Fase 4)

- Tema claro y oscuro con la paleta del sitio publico (`ui_tema.py`, contraste AA
  comprobado en tests) y barra superior con marca, Recargar y sol/luna.
- Todas las paginas rehechas con cabecera numerada, tarjetas, paneles y mapas de calor:
  Resumen, Censura, Multi-ambito (Ranking / Por dominio / Comparar), Ciberseguridad,
  Subagentes, Scripts, Datos, Guia, Orquestar (cinco pasos) y Publicar.
- Fuera el aviso de snapshot encima de cada pagina; la Guia al dia.
- Retoques: Resumen solo con fecha, titulo y mejor modelo; radar de Comparar legible
  en oscuro; Guia interactiva (comprobaciones en vivo, pestanas, validador del juez,
  probador de nombres de fichero y problemas frecuentes).

### Sitio publico (`benchmarks-site`)

- Sin `innerHTML` con datos; fallos de subagentes, mejor modelo y nombres de
  ciberseguridad bien contados; nombres en una linea en movil; textos con tildes;
  README al dia.
- Rediseno al nivel de la app: barra superior con pestanas, tema claro/oscuro elegible,
  mapa de calor modelo x dominio, filtro de minimo de pruebas y comparar dos modelos.
