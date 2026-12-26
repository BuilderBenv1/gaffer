import http.client, importlib.util, os, threading, unittest
from http.server import HTTPServer
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("run", Path(__file__).resolve().parent.parent / "api" / "run.py")
run = importlib.util.module_from_spec(spec); spec.loader.exec_module(run)


class PasswordTest(unittest.TestCase):
    def post(self, saved, sent):
        srv = HTTPServer(("127.0.0.1", 0), run.handler); threading.Thread(target=srv.handle_request, daemon=True).start()
        with mock.patch.dict(os.environ, RUN_PASSWORD=saved), mock.patch.object(run.handler, "log_message", lambda *a: None), mock.patch.object(run, "act", lambda b: {"ok": 1}):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_port); c.request("POST", "/api/run", "{}", {"X-Run-Password": sent})
            code = c.getresponse().status
        srv.server_close(); return code
    def test_a_short_password_switches_runs_off(self):
        self.assertEqual(self.post("short", "short"), 503); self.assertEqual(self.post("", ""), 503)
    def test_a_long_password_must_match(self):
        self.assertEqual(self.post("a" * 16, "b" * 16), 401); self.assertEqual(self.post("a" * 16, "a" * 16), 200)
