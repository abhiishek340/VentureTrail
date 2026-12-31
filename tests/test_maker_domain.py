import datetime as dt
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import support  # noqa: F401  pylint: disable=unused-import
from vtlib.maker import domain

DAY = dt.date(2026, 3, 1)


def taken(name, status=(), expires="2027-01-01T00:00:00Z"):
    return 200, dict(objectClassName="domain", ldhName=name.upper(), status=list(status), events=[dict(eventAction="expiration", eventDate=expires)],
                     entities=[dict(roles=["registrar"], vcardArray=["vcard", [["fn", {}, "text", "Some Registrar"]]])])


class LookTests(unittest.TestCase):
    def look(self, answer, dns=False, name="a.com"):
        self.asked = []

        def get(url):
            self.asked.append(url)
            return answer
        return domain.look(name, {"com": "https://r.test/v1/"}, get, lambda n: dns, DAY)

    def test_taken(self):
        found = self.look(taken("a.com"))
        self.assertEqual((found["state"], found["expires"], found["registrar"]), ("registered", "2027-01-01", "Some Registrar"))
        self.assertEqual(self.asked, ["https://r.test/v1/domain/a.com"])

    def test_free_is_never_called_certain(self):
        found = self.look((404, None))
        self.assertEqual(found["state"], "appears free")
        self.assertIn("only a registrar's checkout is certain", found["why"])
        self.assertEqual(self.look((404, None), dns=True)["state"], "registered")

    def test_a_refusal_or_silence_is_unknown_not_free(self):
        for answer in ((403, None), (429, None), (500, None), (None, "timed out"), (200, ["odd"]), taken("other.com")):
            self.assertEqual(self.look(answer)["state"], "unknown", answer)
        self.assertEqual(self.look((429, None), dns=True)["state"], "registered")
        self.assertIn("no RDAP", self.look((404, None), name="a.zz")["why"])
        self.assertEqual(self.asked, [])

    def test_a_lapsing_name(self):
        found = self.look(taken("a.com", ["redemption period"], "2026-02-01T00:00:00Z"))
        self.assertEqual((found["state"], found["may_drop"]), ("registered", "2026-04-22"))
        self.assertIn("still renew", self.look(taken("a.com", expires="2026-02-01"))["why"])


class NameTests(unittest.TestCase):
    def test_cleaning(self):
        self.assertEqual(domain.clean("https://www.Example.com/a"), "example.com")
        self.assertEqual(domain.clean("b\u00fccher.de"), "xn--bcher-kva.de")
        for wrong in ("name", "-a.com", "a b.com", "a..com", "a.com?x=1"):
            with self.assertRaises(ValueError, msg=wrong):
                domain.clean(wrong)

    def test_variants(self):
        names = domain.variants(["Snap", "pay"], ["com", ".dev"], ["ledger"])
        for want in ("snappay.com", "paysnap.com", "getsnappay.dev", "snappayapp.com", "snapay.com", "snappayledger.com"):
            self.assertIn(want, names)
        self.assertNotIn("snappayly.com", names)
        self.assertEqual(len(names), len(set(names)))


class ServerTests(unittest.TestCase):
    def test_a_real_exchange_over_http(self):
        class Registry(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                body = json.dumps(taken("a.com")[1]).encode() if self.path.endswith("a.com") else b"{}"
                self.send_response(200 if self.path.endswith("a.com") else 404)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass
        server = HTTPServer(("127.0.0.1", 0), Registry)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        home = f"http://127.0.0.1:{server.server_port}"

        def get(url):
            return (200, dict(services=[[["com"], ["https://r.test"]]])) if url == domain.IANA else domain.fetch(url.replace("https://r.test", home))
        self.assertEqual([r["state"] for r in domain.check(["a.com", "b.com", "a.com"], get, lambda n: False, DAY)], ["registered", "appears free"])


if __name__ == "__main__":
    unittest.main()
