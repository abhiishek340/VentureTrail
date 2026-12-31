"""Local browser interface. Loopback only, one secret key per session, fixed list of files."""
import hmac
import json
import secrets
import sqlite3
import sys
import traceback
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qs, urlsplit

from . import api, engine
from .store import Ledger
from .values import require

WEB = Path(__file__).resolve().parents[2]/"web"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/work.js": ("work.js", "text/javascript"),
         "/tools.js": ("tools.js", "text/javascript"), "/live.js": ("live.js", "text/javascript"), "/trail.js": ("trail.js", "text/javascript"), "/style.css": ("style.css", "text/css"), "/icon.svg": ("icon.svg", "image/svg+xml"),
         "/theme.js": ("theme.js", "text/javascript")}
MAX_BODY = 3_000_000
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
                               "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
    "Cross-Origin-Resource-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin"}


def program():
    """How this copy is called in the terminal."""
    name = Path(sys.argv[0])
    return "vt" if name.suffix != ".py" else f"python3 {name.name}"


class Refused(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "VentureTrail", ""

    def do_GET(self):
        self.respond("GET")

    def do_POST(self):
        self.respond("POST")

    def respond(self, method):
        try:
            self.check_caller()
            url = urlsplit(self.path)
            if method == "GET" and url.path in FILES:
                name, kind = FILES[url.path]
                self.send(200, (WEB/name).read_bytes(), kind)
                return
            if not url.path.startswith("/api/"):
                raise Refused(404, "Not found")
            self.check_key()
            query = {k: v[-1] for k, v in parse_qs(url.query).items()}
            name = url.path[5:]
            if name not in (api.READS if method == "GET" else api.WRITES):
                raise Refused(404, "Not found")
            body = self.read_body() if method == "POST" else {}
            missing = method == "GET" and not Path(self.server.database).exists()  # Looking around creates no file.
            with closing(Ledger(":memory:" if missing else self.server.database, query.get("project"))) as ledger:
                project = engine.Project(ledger, base=self.server.base)
                call = api.READS[name](project, query) if method == "GET" else api.WRITES[name](project, body)
            if name == "state":
                call.update(demo=self.server.demo, program=program())
            self.send(200, json.dumps(call, ensure_ascii=False, allow_nan=False).encode(), "application/json")
        except Refused as error:
            self.fail(error.status, str(error))
        except (ValueError, KeyError, TypeError) as error:
            self.fail(400, f"Missing or unusable input: {error}" if not isinstance(error, ValueError) else str(error))
        except (OSError, sqlite3.Error) as error:
            self.fail(500, f"The project could not be read or saved: {error}")
        except Exception:  # pylint: disable=broad-exception-caught
            traceback.print_exc()  # A mistake in this program. Say so instead of dropping the connection.
            self.fail(500, "VentureTrail ran into a mistake of its own. Nothing was saved. The terminal shows the details.")

    def check_caller(self):
        """Stop other sites, and names that merely resolve to this computer."""
        allowed = {f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")}
        if self.headers.get("Host") not in allowed:
            raise Refused(403, "Open the address printed in the terminal")
        origin = self.headers.get("Origin")
        if origin is not None and origin not in {"http://"+host for host in allowed}:
            raise Refused(403, "Requests from other sites are refused")
        if self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin"):
            raise Refused(403, "Requests from other sites are refused")

    def check_key(self):
        given = self.headers.get("X-VentureTrail-Key", "")
        if not hmac.compare_digest(given.encode(), self.server.key.encode()):
            raise Refused(401, "This page has lost its key. Open the full address printed in the terminal again.")

    def read_body(self):
        if self.headers.get_content_type() != "application/json":
            raise Refused(415, "Send JSON")
        length = self.headers.get("Content-Length", "")
        if not length.isdigit():
            raise Refused(411, "The request has no length")
        if int(length) > MAX_BODY:
            self.close_connection = True
            raise Refused(413, "That is too large")
        body = json.loads(self.rfile.read(int(length)))
        require(isinstance(body, dict), "Send a JSON object")
        return body

    def fail(self, status, message):
        self.send(status, json.dumps(dict(error=message), ensure_ascii=False).encode(), "application/json")

    def send(self, status, content, kind):
        self.send_response(status)
        self.send_header("Content-Type", kind+"; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *args):  # Paths can hold search words, so nothing is logged.
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64  # Several windows can load all their files at the same moment.
    demo = False

    def __init__(self, database, base, port=0):
        super().__init__(("127.0.0.1", port), Handler)
        self.database, self.base = str(database), base
        self.key = secrets.token_urlsafe(24)

    def server_bind(self):
        """Skip the name lookup that HTTPServer does here. It can ask a DNS server, and wait for it."""
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    @property
    def address(self):
        return f"http://127.0.0.1:{self.server_port}/#key={self.key}"
