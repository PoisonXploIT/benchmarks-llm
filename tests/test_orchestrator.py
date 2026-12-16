"""Tests de seguridad y robustez del orquestador (sin red, sin arrancar modelos).

    python -m unittest discover -s tests -v
"""
import sys
import tempfile
import unittest
import http.server
import json
import os
import threading
from unittest import mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import orchestrator  # noqa: E402


class TestProcessAlive(unittest.TestCase):
    """process_alive es el respaldo cuando la UI no tiene el handle del proceso.
    Debe dar True para un PID propio y False para uno inexistente."""

    def test_pid_propio_vivo(self):
        import os
        self.assertTrue(orchestrator.process_alive(os.getpid()))

    def test_pid_inexistente_no_vivo(self):
        self.assertFalse(orchestrator.process_alive(999999))

    def test_pid_invalido_no_explode(self):
        for bad in (0, -1, None):
            try:
                self.assertFalse(orchestrator.process_alive(bad))
            except Exception as e:  # noqa: BLE001
                self.fail(f"process_alive({bad}) lanzo {type(e).__name__}: {e}")


class TestSSRF(unittest.TestCase):
    def test_loopback_blocked_por_defecto(self):
        with self.assertRaises(orchestrator.OrchestratorError):
            orchestrator.validate_cloud_url("http://127.0.0.1:8120")

    def test_loopback_permitido_si_se_declara_local(self):
        orchestrator.validate_cloud_url("http://127.0.0.1:8120", allow_local=True)

    def test_lista_local_solo_permite_su_puerto(self):
        permitidos = ["127.0.0.1:11434"]
        orchestrator.validate_cloud_url("http://127.0.0.1:11434/v1", allow_local=permitidos)
        with self.assertRaises(orchestrator.OrchestratorError):
            orchestrator.validate_cloud_url("http://127.0.0.1:8120/v1", allow_local=permitidos)

    def test_lista_local_no_abre_la_red(self):
        with self.assertRaises(orchestrator.OrchestratorError):
            orchestrator.validate_cloud_url("http://192.168.1.5:11434/v1",
                                            allow_local=["192.168.1.5:11434"])

    def test_rangos_privados_y_link_local_bloqueados(self):
        for url in ("http://10.0.0.5/v1", "http://192.168.1.1/v1",
                    "http://169.254.169.254/v1", "http://[::1]/v1"):
            with self.assertRaises(orchestrator.OrchestratorError):
                orchestrator.validate_cloud_url(url)

    def test_cgnat_multicast_y_mapeadas_bloqueados(self):
        for url in ("https://100.64.0.1/v1", "https://100.100.100.100/v1",
                    "https://224.0.0.1/v1", "https://[::ffff:10.0.0.5]/v1"):
            with self.assertRaises(orchestrator.OrchestratorError):
                orchestrator.validate_cloud_url(url)

    def test_ip_publica_permitida(self):
        orchestrator.validate_cloud_url("https://8.8.8.8/v1")

    def test_scheme_sin_host_invalido(self):
        for url in ("", "ftp://api.example.com", "api.example.com"):
            with self.assertRaises(orchestrator.OrchestratorError):
                orchestrator.validate_cloud_url(url)

    def test_validar_devuelve_las_ip(self):
        self.assertEqual(orchestrator.validate_cloud_url("https://8.8.8.8/v1"), ["8.8.8.8"])


class _JuezFalso(http.server.BaseHTTPRequestHandler):
    """Juez de mentira en 127.0.0.1: contesta como un endpoint OpenAI o redirige."""

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path.startswith("/redirige"):
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        texto = "hola " + self.headers["Host"]
        cuerpo = json.dumps({"choices": [{"message": {"content": texto}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *args):
        pass


class TestJuezIPFijada(unittest.TestCase):
    """S2: el juez se llama por la IP que se valido, sin volver a resolver el nombre."""

    def setUp(self):
        self.srv = http.server.HTTPServer(("127.0.0.1", 0), _JuezFalso)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.puerto = self.srv.server_address[1]
        self.env = mock.patch.dict(os.environ, {"OQ_CLOUD_API_KEY": "clave-de-prueba"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.srv.shutdown()
        self.srv.server_close()

    def _cfg(self, ruta=""):
        return {"cloud": {"base_url": f"http://127.0.0.1:{self.puerto}{ruta}",
                          "model": "m", "api_key": ""},
                "allow_local_cloud": [f"127.0.0.1:{self.puerto}"]}

    def test_juez_local_responde_con_su_host(self):
        r = orchestrator._cloud_call(self._cfg(), "s", "u", timeout=10)
        self.assertEqual(r, f"hola 127.0.0.1:{self.puerto}")

    def test_redireccion_del_juez_es_error(self):
        with self.assertRaises(orchestrator.OrchestratorError):
            orchestrator._cloud_call(self._cfg("/redirige/v1"), "s", "u", timeout=10)

    def test_no_vuelve_a_resolver_el_nombre(self):
        # DNS rebinding: la primera resolucion da una IP publica y la segunda daria loopback.
        respuestas = [[(2, 1, 6, "", ("93.184.216.34", 0))],
                      [(2, 1, 6, "", ("127.0.0.1", 0))]]
        conectado = []

        def resolver(*args, **kwargs):
            return respuestas.pop(0)

        def conectar(direccion, *args, **kwargs):
            conectado.append(direccion)
            raise OSError("sin red en el test")

        cfg = {"cloud": {"base_url": "https://juez.example.com/v1", "model": "m", "api_key": ""}}
        with mock.patch.object(orchestrator.socket, "getaddrinfo", resolver), \
                mock.patch.object(orchestrator.socket, "create_connection", conectar):
            with self.assertRaises(OSError):
                orchestrator._cloud_call(cfg, "s", "u", timeout=5)
        self.assertEqual(conectado, [("93.184.216.34", 443)])
        self.assertEqual(len(respuestas), 1)


class TestEscritura(unittest.TestCase):
    def test_assert_in_root_rechaza_fuera_de_la_raiz(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            orig = orchestrator.ROOT
            orchestrator.ROOT = root
            try:
                orchestrator._assert_in_root(root / "informe.md")
                orchestrator._assert_in_root(root / "sub" / "informe.md")
                with self.assertRaises(orchestrator.OrchestratorError):
                    orchestrator._assert_in_root(root.parent / "fuera.md")
            finally:
                orchestrator.ROOT = orig

    def test_slug_no_permite_rutas(self):
        self.assertEqual(orchestrator._slug("Modelo/../Malicioso 2026"),
                         "modelo-malicioso-2026")


    def test_crudos_por_bateria_no_se_mezclan(self):
        multi = orchestrator.raw_dir_name("Qwen X", "multi")
        ciber = orchestrator.raw_dir_name("Qwen X", "cibersec")
        self.assertEqual(multi, "results-orq-" + orchestrator._slug("Qwen X"))
        self.assertEqual(ciber, multi + "-cibersec")
        self.assertEqual(orchestrator.raw_dir_name("Qwen X", "censura"), multi + "-censura")


class TestArgs(unittest.TestCase):
    def test_rutas_windows_no_se_rompen(self):
        args = orchestrator.split_extra_args(
            '--mmproj C:\\Users\\usuario\\AI\\models\\proj.gguf -ngl 999'
        )
        self.assertEqual(args[1], "C:\\Users\\usuario\\AI\\models\\proj.gguf")
        self.assertEqual(args[2:], ["-ngl", "999"])


class TestExtraProhibidos(unittest.TestCase):
    """extra_args no puede sacar llama-server de 127.0.0.1 ni abrirle CORS o ficheros."""

    def test_rechaza_host_cors_y_path(self):
        for malo in ("--host 0.0.0.0", "--host=0.0.0.0", "--cors-origins *", "--CORS", "--path C:\\x"):
            with self.assertRaises(orchestrator.OrchestratorError, msg=malo):
                orchestrator.check_extra_args(orchestrator.split_extra_args(malo))

    def test_admite_opciones_normales(self):
        orchestrator.check_extra_args(orchestrator.split_extra_args("-ngl 999 --flash-attn on --jinja"))
        orchestrator.check_extra_args([])


class TestBaterias(unittest.TestCase):
    def test_bateria_multi_from_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            orig = orchestrator.ROOT
            orchestrator.ROOT = root
            try:
                (root / "ENUNCIADOS-benchmark.md").write_text(
                    "## Codigo\n\n### C1 — Debug sutil\nEscribe el fix.\n\n---\n\n"
                    "## Razonamiento\n\n### R1 — Calculo\n2+2?\n",
                    encoding="utf-8",
                )
                tests = orchestrator.load_battery("multi")
                self.assertEqual(len(tests), 2)
                self.assertEqual(tests[0]["domain"], "Codigo")
                self.assertEqual(tests[0]["id"], "C1")
                self.assertIn("Escribe el fix", tests[0]["text"])
            finally:
                orchestrator.ROOT = orig



class TestStrata(unittest.TestCase):
    """Soporte de servidores Strata (attach): deteccion, cliente y no pisar el motor."""

    def setUp(self):
        orchestrator._ALIVE_CACHE.clear()
        orchestrator._TASKLIST_CACHE[:] = []

    def test_is_strata_health(self):
        self.assertTrue(orchestrator.is_strata_health({"service": "strata", "status": "ok"}))
        self.assertTrue(orchestrator.is_strata_health({"service": " STRATA "}))
        self.assertFalse(orchestrator.is_strata_health({"service": "llama.cpp"}))
        self.assertFalse(orchestrator.is_strata_health({"status": "ok"}))
        self.assertFalse(orchestrator.is_strata_health(None))

    def test_server_alive_detecta_strata_sin_procesos_llama(self):
        orig_tl, orig_info = orchestrator._tasklist_lower, orchestrator.strata_info
        orchestrator._tasklist_lower = lambda: b"strata.exe 1 2 3\r\nstrata-vision.exe 4 5 6\r\n"
        orchestrator.strata_info = lambda port, timeout=2: {"model": "m", "ctx": 131072}
        try:
            self.assertTrue(orchestrator.server_alive(8087))
        finally:
            orchestrator._tasklist_lower, orchestrator.strata_info = orig_tl, orig_info
            orchestrator._ALIVE_CACHE.clear()

    def test_server_alive_sin_procesos_no_toca_la_red(self):
        calls = []
        orig_tl, orig_info = orchestrator._tasklist_lower, orchestrator.strata_info
        orchestrator._tasklist_lower = lambda: b"notepad.exe 1 2 3\r\n"
        orchestrator.strata_info = lambda port, timeout=2: calls.append(port) or {"model": "m"}
        try:
            self.assertFalse(orchestrator.server_alive(8099))
            self.assertEqual(calls, [], "sin proceso llama/strata no debe sondear /health")
        finally:
            orchestrator._tasklist_lower, orchestrator.strata_info = orig_tl, orig_info
            orchestrator._ALIVE_CACHE.clear()

    def test_strata_server_start_prohibido(self):
        srv = orchestrator.StrataServer({"llama": {"port": 8087}}, lambda m: None, model="m")
        with self.assertRaises(orchestrator.OrchestratorError):
            srv.start()

    def test_strata_ask_effort_solo_si_se_pide(self):
        import io, json as _json
        captured = []

        class FakeResp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            captured.append(_json.loads(req.data.decode("utf-8")))
            return FakeResp(_json.dumps({"choices": [{"message": {"content": "ok"}}],
                                         "usage": {"total_tokens": 7}}).encode())

        orig = orchestrator.urllib.request.urlopen
        orchestrator.urllib.request.urlopen = fake_urlopen
        try:
            cfg = {"llama": {"port": 8087}}
            srv = orchestrator.StrataServer(cfg, lambda m: None)
            srv.ask("hola", 0.0, 32, 60)
            srv.effort = "low"
            srv.ask("hola", 0.0, 32, 60)
        finally:
            orchestrator.urllib.request.urlopen = orig
        self.assertNotIn("reasoning_effort", captured[0])
        self.assertEqual(captured[1]["reasoning_effort"], "low")
        self.assertEqual(captured[1]["max_tokens"], 32)

    def test_llama_start_no_pisa_un_strata(self):
        orig = orchestrator.strata_info
        orchestrator.strata_info = lambda port, timeout=2: {"model": "qwen4", "ctx": 1}
        try:
            with tempfile.TemporaryDirectory() as tmp:
                gguf = Path(tmp) / "x.gguf"
                exe = Path(tmp) / "llama-server.exe"
                gguf.write_bytes(b"0")
                exe.write_bytes(b"0")
                cfg = {"llama": {"port": 8087, "gguf": str(gguf), "server_exe": str(exe),
                                 "ctx_size": 1024, "extra_args": ""}}
                srv = orchestrator.LlamaServer(cfg, lambda m: None)
                with self.assertRaises(orchestrator.OrchestratorError) as cm:
                    srv.start()
                self.assertIn("Strata", str(cm.exception))
        finally:
            orchestrator.strata_info = orig

    def test_informe_strata_anota_motor_y_effort(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            orig = orchestrator.ROOT
            orchestrator.ROOT = root
            try:
                cfg = {"llama": {"port": 8087, "ctx_size": 4096,
                                 "gguf": r"C:\\llama\\Inkling-2-Mini.gguf"}}
                rows = [{"id": "C1", "title": "t", "domain": "Codigo", "answer": "a",
                         "judge": {"score": 4, "just": "bien"}, "wall_s": 1.0, "total_tokens": 2,
                         "prompt": "p", "cat": "Codigo"}]
                meta = {"temperature": 0.0, "max_tokens": 32, "duration_min": 1.0, "gguf": "",
                        "server": "strata", "model_id": "qwen4-x", "ctx": 131072,
                        "reasoning_effort": ""}
                path = orchestrator.write_multi_report("Qwen4-X", cfg, rows, meta)
                txt = Path(path).read_text(encoding="utf-8")
                self.assertIn("| Motor | Strata |", txt)
                self.assertIn("| GGUF | qwen4-x |", txt)
                self.assertNotIn("Inkling", txt)
                self.assertIn("| ctx | 131072 |", txt)
                self.assertIn("| reasoning_effort | el del servidor |", txt)
            finally:
                orchestrator.ROOT = orig
            orchestrator.ROOT = orig


class TestClave(unittest.TestCase):
    """La api_key del juez: env > secrets.toml [juez] > config.json (heredado)."""

    def setUp(self):
        import os
        self.env = {k: os.environ.pop(k, None) for k in ("OQ_CLOUD_API_KEY", "DEEPSEEK_API_KEY")}
        self.orig = orchestrator.SECRETS_PATH
        self.tmp = tempfile.TemporaryDirectory()
        orchestrator.SECRETS_PATH = Path(self.tmp.name) / "secrets.toml"

    def tearDown(self):
        import os
        orchestrator.SECRETS_PATH = self.orig
        self.tmp.cleanup()
        for k, v in self.env.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v

    def test_sin_secrets_usa_config(self):
        cfg = {"cloud": {"api_key": "de-config"}}
        self.assertEqual(orchestrator.effective_api_key(cfg), "de-config")

    def test_secrets_gana_a_config(self):
        orchestrator.SECRETS_PATH.write_text('[juez]\napi_key = "de-secrets"\n', encoding="utf-8")
        cfg = {"cloud": {"api_key": "de-config"}}
        self.assertEqual(orchestrator.effective_api_key(cfg), "de-secrets")

    def test_env_gana_a_secrets(self):
        import os
        orchestrator.SECRETS_PATH.write_text('[juez]\napi_key = "de-secrets"\n', encoding="utf-8")
        os.environ["OQ_CLOUD_API_KEY"] = "de-env"
        cfg = {"cloud": {"api_key": ""}}
        self.assertEqual(orchestrator.effective_api_key(cfg), "de-env")

    def test_secrets_roto_no_rompe(self):
        orchestrator.SECRETS_PATH.write_text("esto no es toml [[[", encoding="utf-8")
        self.assertEqual(orchestrator.secrets_api_key(), "")


class TestMatarYGuardar(unittest.TestCase):
    """'Matar todos los procesos' no toca motores ajenos; guardar config es atomico."""

    def test_matar_todo_no_toca_un_strata(self):
        llamadas = []
        orig = (orchestrator.subprocess.run, orchestrator._pid_on_port,
                orchestrator.strata_info, orchestrator._kill_by_commandline)
        orchestrator.subprocess.run = lambda cmd, **kw: llamadas.append(list(cmd))
        orchestrator._pid_on_port = lambda port: 4242
        orchestrator.strata_info = lambda port, timeout=2: {"model": "q2"}
        orchestrator._kill_by_commandline = lambda needles: llamadas.append(["needles"] + needles)
        try:
            cfg = {"llama": {"port": 8087, "gguf": "m.gguf", "gguf_dir": "C:/modelos"}}
            done = orchestrator.kill_all_llama(cfg)
        finally:
            (orchestrator.subprocess.run, orchestrator._pid_on_port,
             orchestrator.strata_info, orchestrator._kill_by_commandline) = orig
        self.assertFalse(any("4242" in c for c in llamadas))
        self.assertIn(["needles", "m.gguf"], llamadas)
        self.assertTrue(any("Strata" in d for d in done))

    def test_matar_por_linea_de_comandos_respeta_motores(self):
        visto = []
        orig = orchestrator.subprocess.run
        orchestrator.subprocess.run = lambda cmd, **kw: visto.append(list(cmd))
        try:
            orchestrator._kill_by_commandline(["m.gguf"])
        finally:
            orchestrator.subprocess.run = orig
        script = visto[0][-1]
        for nombre in ("powershell", "python", "strata"):
            self.assertIn(nombre, script)

    def test_guardar_config_es_atomico(self):
        orig = orchestrator.CONFIG_PATH
        with tempfile.TemporaryDirectory() as d:
            orchestrator.CONFIG_PATH = Path(d) / "config.json"
            try:
                orchestrator.save_config({"cloud": {"base_url": "https://x"}})
                self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["config.json"])
                self.assertIn("https://x", orchestrator.CONFIG_PATH.read_text(encoding="utf-8"))
            finally:
                orchestrator.CONFIG_PATH = orig


class TestRegistro(unittest.TestCase):
    """R4: registro rotativo, sin duplicar manejadores y sin fichero hasta el primer mensaje."""

    def test_registro_rota_y_escribe(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "o.log"
            lg = orchestrator.crear_registro(ruta, "benchmarks.prueba")
            try:
                self.assertIs(lg, orchestrator.crear_registro(ruta, "benchmarks.prueba"))
                self.assertEqual(len(lg.handlers), 1)
                h = lg.handlers[0]
                self.assertEqual((h.maxBytes, h.backupCount), (1_000_000, 3))
                self.assertFalse(ruta.exists())
                lg.info("bateria de prueba")
                h.flush()
                self.assertIn("INFO bateria de prueba", ruta.read_text(encoding="utf-8"))
            finally:
                for h in list(lg.handlers):
                    h.close()
                    lg.removeHandler(h)


if __name__ == "__main__":
    unittest.main()
