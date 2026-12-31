import http.client
import json
import socket
import threading

from story import build
from support import TempCase
from vtlib.server import Server


class ServerCase(TempCase):
    def setUp(self):
        super().setUp()
        build(self.dir/"p.db").ledger.close()
        self.server = Server(self.dir/"p.db", self.dir)
        thread = threading.Thread(target=self.server.serve_forever, kwargs=dict(poll_interval=0.01))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, path, body=None, key=True, method=None, raw=None, **headers):
        link = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=60)  # Only ends a hang. A busy computer may need long to read every skill.
        self.addCleanup(link.close)
        headers = {k.replace("_", "-"): v for k, v in headers.items()}
        if key:
            headers["X-VentureTrail-Key"] = self.server.key if key is True else key
        if body is not None:
            raw = json.dumps(body)
            headers.setdefault("Content-Type", "application/json")
        link.request(method or ("GET" if raw is None else "POST"), path, raw, headers)
        reply = link.getresponse()
        self.headers = dict(reply.getheaders())
        content = reply.read()
        return reply.status, json.loads(content) if "json" in self.headers["Content-Type"] else content.decode()


class BoundaryTests(ServerCase):
    def test_only_this_computer(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertTrue(self.server.address.startswith("http://127.0.0.1:"))

    def test_starting_asks_no_name_server(self):
        from unittest import mock
        with mock.patch("socket.getfqdn", side_effect=AssertionError("name lookup")), \
                mock.patch("socket.gethostbyaddr", side_effect=AssertionError("name lookup")):
            Server(self.dir/"p.db", self.dir).server_close()

    def test_data_needs_the_key(self):
        self.assertEqual(self.ask("/api/state")[0], 200)
        for key in (False, "", "guess", self.server.key[:-1], "é"):
            headers = dict(key=key) if key != "é" else dict(key=False)
            status, body = self.ask("/api/state", **headers)
            self.assertEqual(status, 401)
            self.assertNotIn("project", body)
        self.assertEqual(self.ask("/api/state?key="+self.server.key, key=False)[0], 401)

    def test_page_does_not_contain_the_key(self):
        status, page = self.ask("/", key=False)
        self.assertEqual(status, 200)
        self.assertNotIn(self.server.key, page)
        self.assertIn("script-src 'self'", self.headers["Content-Security-Policy"])
        self.assertEqual(self.headers["Cache-Control"], "no-store")

    def test_other_sites_are_refused(self):
        self.assertEqual(self.ask("/api/state", Origin="http://evil.example")[0], 403)
        self.assertEqual(self.ask("/api/state", Origin="null")[0], 403)
        self.assertEqual(self.ask("/api/state", Sec_Fetch_Site="cross-site")[0], 403)
        self.assertEqual(self.ask("/api/state", Host="evil.example")[0], 403)
        self.assertEqual(self.ask("/api/state", Origin=f"http://127.0.0.1:{self.server.server_port}")[0], 200)

    def test_no_file_outside_the_list(self):
        for path in ("/../scripts/vt.py", "/p.db", "/%2e%2e/SKILL.md", "/web/index.html", "//etc/passwd", "/api/../p.db"):
            self.assertEqual(self.ask(path)[0], 404, path)

    def test_unknown_methods_and_calls(self):
        self.assertEqual(self.ask("/api/nothing")[0], 404)
        self.assertEqual(self.ask("/api/state", body={})[0], 404)
        self.assertEqual(self.ask("/api/state", method="DELETE")[0], 501)

    def test_errors_are_readable(self):
        status, body = self.ask("/api/state?project=nowhere")
        self.assertEqual((status, body["error"][:20]), (400, "No project 'nowhere'"))

    def test_a_stuck_visitor_does_not_block_others(self):
        idle = socket.create_connection(("127.0.0.1", self.server.server_port))
        self.addCleanup(idle.close)
        self.assertEqual(self.ask("/api/state")[0], 200)


class MistakeTests(ServerCase):
    def test_an_unexpected_error_still_gets_an_answer(self):
        from unittest import mock
        from vtlib import api
        with mock.patch.dict(api.READS, state=lambda *a: 1/0), mock.patch("traceback.print_exc"):
            status, data = self.ask("/api/state")
        self.assertEqual(status, 500)
        self.assertIn("mistake of its own", data["error"])
        self.assertEqual(self.ask("/api/state")[0], 200)
