"""Speak the Model Context Protocol to a server: a program on this computer, or an address.

This part only moves messages, within limits on time and size. What may be called at all is decided in connect.py.
Nothing is offered to a server: a request for a model's answer, a person's input or a list of folders is turned down.
Written for revision 2025-11-25. Servers that only know an older revision with the same messages also work.
"""
import datetime as dt
import email.utils
import http.client
import json
import os
import queue
import re
import shutil
import signal
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit

from . import __version__
from .values import require

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MAX_BYTES = 4_000_000  # In one answer, with everything the server sends along with it.
MAX_TOOLS, MAX_PAGES = 2_000, 50
RETRIES, LONGEST_WAIT = 2, 30
LOCAL = ("localhost", "127.0.0.1", "::1")
# All that a started program gets to see, apart from what its connection names.
BASE_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR", "SystemRoot", "SYSTEMROOT", "ComSpec", "PATHEXT", "APPDATA", "LOCALAPPDATA", "USERPROFILE", "TEMP", "TMP")


class Failed(ValueError):
    """A connection that gave no usable answer. `kind` is missing, crash, timeout, stopped, limit, refused, network, protocol or answer.

    `sent` says that the request may have reached the server, so a change it asked for may have happened.
    """

    def __init__(self, kind, message, sent=False, code=None, data=None):
        super().__init__(message)
        self.kind, self.sent, self.code, self.data = kind, sent, code, data


def program(name, folder=None):
    """The full path of a program, or None."""
    found = shutil.which(name)
    if not found and folder and os.sep in name:
        found = shutil.which(os.path.join(folder, name))
    return os.path.abspath(found) if found else None


def address(url):
    """Check an address and split it."""
    where = urlsplit(url)
    require(where.scheme in ("http", "https") and where.hostname, f"{url} is not a web address")
    require(where.scheme == "https" or where.hostname in LOCAL, "Only https addresses are used, except on this computer")
    require(not where.username and not where.password, "Leave the name and password out of the address")
    require(re.fullmatch(r"[!-~]+", url), "The address holds a space or an unusual character")
    return where


class Stdio:
    """A server started as a program. It gets its own process group, so nothing is left running."""

    def __init__(self, command, env=None, folder=None):
        path = program(command[0], folder)
        if not path:
            raise Failed("missing", f"{command[0]} is not installed or not on the PATH")
        self.home = None if folder else tempfile.TemporaryDirectory(prefix="venturetrail-mcp-")  # Empty, so no project file is in reach by default.
        clean = {k: os.environ[k] for k in BASE_ENV if k in os.environ}
        clean.update(env or {})
        try:
            self.child = subprocess.Popen([path, *command[1:]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
                                          cwd=folder or self.home.name, env=clean, start_new_session=os.name == "posix")
        except OSError as error:
            self._tidy()
            raise Failed("missing", f"{command[0]} could not be started: {error}") from None
        self.found, self.out, self.told, self.closing = queue.Queue(200), queue.Queue(), b"", threading.Event()
        self.threads = [threading.Thread(target=t, daemon=True) for t in (self._read, self._listen, self._write)]
        for thread in self.threads:
            thread.start()

    def _read(self):
        held, size = [], 0
        while True:
            try:
                part = os.read(self.child.stdout.fileno(), 65536)
            except (OSError, ValueError):
                part = b""
            if not part:
                self._put(("end", None, 0))
                return
            *lines, rest = part.split(b"\n")
            for line in lines:
                line = b"".join(held)+line
                held, size = [], 0
                if line.strip():
                    self._put(("line", line, len(line)))
            held.append(rest)
            size += len(rest)
            if size > MAX_BYTES:
                self._put(("large", None, size))
                return

    def _put(self, item):
        while not self.closing.is_set():
            try:
                self.found.put(item, timeout=.2)
                return
            except queue.Full:
                continue

    def _listen(self):
        while True:
            try:
                part = os.read(self.child.stderr.fileno(), 8192)
            except (OSError, ValueError):
                return
            if not part:
                return
            self.told = (self.told+part)[-4000:]

    def _write(self):
        while True:
            line = self.out.get()
            try:
                if line is None:
                    self.child.stdin.close()
                    return
                while line:
                    line = line[self.child.stdin.write(line):]
            except (OSError, ValueError):  # The program is gone. The reader notices that too.
                return

    def exchange(self, message, end, stop):
        """Send one message, and for a request yield what comes back until the caller has its answer."""
        self.out.put(json.dumps(message, ensure_ascii=False).encode()+b"\n")
        if "id" not in message or "method" not in message:
            return
        size = 0
        while True:
            if stop.is_set():
                raise Failed("stopped", "The call was stopped", True)
            if time.monotonic() > end:
                raise Failed("timeout", "The server did not answer in time", True)
            try:
                kind, line, length = self.found.get(timeout=.05)
            except queue.Empty:
                continue
            size += length
            if kind == "large" or size > MAX_BYTES:
                raise Failed("limit", f"The server sent more than {MAX_BYTES//1_000_000} MB", True)
            if kind == "end":
                raise Failed("crash", self._ended(), True)
            try:
                yield json.loads(line)
            except (ValueError, RecursionError):
                continue  # Some programs print notices among the messages.

    def _ended(self):
        try:
            code = self.child.wait(2)
        except subprocess.TimeoutExpired:
            code = None
        self.threads[1].join(1)
        said = " ".join(self.told.decode("utf-8", "replace").split())[-400:]
        return "The program closed its output" if code is None else f"The program ended with code {code}"+(f": {said}" if said else "")

    def close(self, grace=4):
        """Close its input, then ask it to end, then end it."""
        self.closing.set()
        self.out.put(None)
        for sign, wait in ((None, grace), ("SIGTERM", 2), ("SIGKILL", 2)):
            if sign:
                self._signal(sign)
            try:
                self.child.wait(wait)
                break
            except subprocess.TimeoutExpired:
                continue
        self._signal("SIGKILL")  # Whatever the program itself started and left behind.
        for thread in self.threads:
            thread.join(1)
        for pipe in (self.child.stdin, self.child.stdout, self.child.stderr):
            try:
                pipe.close()
            except OSError:
                pass
        self._tidy()

    def _signal(self, name):
        try:
            if os.name == "posix":
                os.killpg(self.child.pid, getattr(signal, name))
            elif self.child.poll() is None:
                self.child.kill()
        except (ProcessLookupError, PermissionError):  # macOS says "not permitted" when all that is left has already ended.
            pass

    def _tidy(self):
        if self.home:
            try:
                self.home.cleanup()
            except OSError:
                pass


class Http:
    """A server at an address. Redirects are never followed, so a key cannot travel to another place."""

    def __init__(self, url, headers=None):
        self.where, self.headers, self.session, self.version = address(url), dict(headers or {}), None, None
        for name, value in self.headers.items():
            require(re.fullmatch(r"[A-Za-z0-9-]+", name) and re.fullmatch(r"[\x20-\x7e]*", value), f"The value for the header {name} holds a line break or an unusual character")

    def _ask(self, method, body, end, stop, extra=None):
        """One request. Returns (response, watch); the caller calls watch.set() when done with it."""
        w, left = self.where, end-time.monotonic()
        if left <= 0:
            raise Failed("timeout", f"{w.hostname} did not answer in time")
        if w.scheme == "https":
            line = http.client.HTTPSConnection(w.hostname, w.port, timeout=min(left, 20), context=ssl.create_default_context())
        else:
            line = http.client.HTTPConnection(w.hostname, w.port, timeout=min(left, 20))
        headers = dict(self.headers, **{"Accept": "application/json, text/event-stream", "Accept-Encoding": "identity", "User-Agent": "venturetrail", "Connection": "close"}, **(extra or {}))
        if body is not None:
            headers["Content-Type"] = "application/json"
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        if self.version:
            headers["MCP-Protocol-Version"] = self.version
        done = threading.Event()
        try:
            line.connect()
        except (OSError, http.client.HTTPException) as error:
            line.close()
            raise Failed("timeout" if isinstance(error, (TimeoutError, socket.timeout)) else "network", f"{w.hostname} could not be reached: {error}") from None
        sock = line.sock
        sock.settimeout(None)

        def watch():  # A server that trickles out bytes would get past a timeout on each read.
            while not done.wait(.05):
                if stop.is_set() or time.monotonic() > end:
                    try:
                        socket.socket.shutdown(sock, socket.SHUT_RDWR)
                    except OSError:
                        pass
                    return
        threading.Thread(target=watch, daemon=True).start()
        try:
            line.request(method, (w.path or "/")+(f"?{w.query}" if w.query else ""), body, headers)
            return line.getresponse(), done
        except (OSError, http.client.HTTPException) as error:
            done.set()
            line.close()
            raise self._cut(error, end, stop) from None

    def _cut(self, error, end, stop):
        if stop.is_set():
            return Failed("stopped", "The call was stopped", True)
        if time.monotonic() > end:
            return Failed("timeout", f"{self.where.hostname} did not answer in time", True)
        return Failed("network", f"The connection to {self.where.hostname} broke off: {error or type(error).__name__}", True)

    def exchange(self, message, end, stop):
        request = "id" in message and "method" in message
        body, extra, method, size, resumed = json.dumps(message, ensure_ascii=False).encode(), None, "POST", 0, 0
        while True:
            answer, done = self._patient(method, body, end, stop, extra)
            try:
                kind = (answer.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                self._judge(answer, message, end, stop)
                if not request:
                    return
                if message["method"] == "initialize":
                    given = answer.headers.get("Mcp-Session-Id")
                    require(given is None or re.fullmatch(r"[!-~]{1,1000}", given), "The server sent an unusable session id")
                    self.session = given
                if kind == "application/json":
                    raw = self._all(answer, end, stop)
                    try:
                        found = json.loads(raw)
                    except (ValueError, RecursionError):
                        raise Failed("protocol", f"{self.where.hostname} sent something that is not valid JSON", True) from None
                    yield from found if isinstance(found, list) else [found]
                    raise Failed("protocol", f"{self.where.hostname} answered without a result", True)
                if kind != "text/event-stream":
                    raise Failed("protocol", f"{self.where.hostname} answered with {kind or 'an unnamed type'}. Is this the address of an MCP server?", True)
                last, pause = (extra or {}).get("Last-Event-ID"), 1
                for event in self._events(answer, end, stop, size):
                    size, last, pause = event["size"], event.get("id") or last, event.get("retry", pause)
                    if event.get("data"):
                        try:
                            yield json.loads(event["data"])
                        except (ValueError, RecursionError):
                            raise Failed("protocol", f"{self.where.hostname} sent an event that is not valid JSON", True) from None
            finally:
                done.set()
                answer.close()
            # The stream ended early. A server that numbers its events lets us pick up where it stopped.
            resumed += 1
            if not last or resumed > 5:
                raise Failed("network", f"{self.where.hostname} ended the answer before it was complete", True)
            self._rest(min(pause, LONGEST_WAIT), end, stop)
            method, body, extra = "GET", None, {"Last-Event-ID": last}

    def _patient(self, method, body, end, stop, extra):
        """Wait and try again when the server says it is too much. It did nothing with such a request."""
        for attempt in range(RETRIES+1):
            answer, done = self._ask(method, body, end, stop, extra)
            if answer.status != 429:
                return answer, done
            wait = retry_after(answer.headers.get("Retry-After"), 2**attempt)
            done.set()
            answer.close()
            if attempt == RETRIES or wait > LONGEST_WAIT or time.monotonic()+wait > end:
                raise Failed("limit", f"{self.where.hostname} says it was asked too often. Try again in {max(1, round(wait))} seconds")
            self._rest(wait, end, stop)
        raise AssertionError

    @staticmethod
    def _rest(wait, end, stop):
        if stop.wait(max(0, min(wait, end-time.monotonic()))):
            raise Failed("stopped", "The call was stopped", True)

    def _judge(self, answer, message, end, stop):
        host, status = self.where.hostname, answer.status
        if 200 <= status < 300:
            return
        if 300 <= status < 400:
            to = urlsplit(answer.headers.get("Location") or "").hostname or "another address"
            raise Failed("refused", f"{host} points to {to}. VentureTrail does not follow it, so that no key goes there. If you trust it, add that address itself")
        if status in (401, 403):
            raise Failed("refused", f"{host} did not accept the key" if any(h.lower() == "authorization" for h in self.headers) else f"{host} wants a key", code=status)
        if status == 404 and self.session and message.get("method") != "initialize":
            self.session = None
            raise Failed("session", f"{host} has ended the session")
        code, data, text = None, None, ""
        try:
            error = json.loads(self._all(answer, end, stop, 100_000)).get("error")
            code, data, text = error.get("code"), error.get("data"), str(error.get("message") or "")[:300]
        except (ValueError, AttributeError, RecursionError):
            pass
        raise Failed("network" if status >= 500 else "answer", f"{host} answered {status}"+(f": {text}" if text else ""), status >= 500, code if code is not None else status, data)

    def _all(self, answer, end, stop, limit=MAX_BYTES):
        parts, size = [], 0
        while True:
            part = self._part(answer, end, stop)
            if not part:
                return b"".join(parts)
            size += len(part)
            if size > limit:
                raise Failed("limit", f"{self.where.hostname} sent more than {limit/1_000_000:g} MB", True)
            parts.append(part)

    def _part(self, answer, end, stop):
        try:
            part = answer.read1(65536)
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise self._cut(error, end, stop) from None
        if not part and (stop.is_set() or time.monotonic() > end):
            raise self._cut(None, end, stop)
        return part

    def _events(self, answer, end, stop, size):
        """Server-sent events, as dicts with data, id and retry."""
        held, event, data = b"", {}, []
        while True:
            part = self._part(answer, end, stop)
            if not part:
                return
            size += len(part)
            if size > MAX_BYTES:
                raise Failed("limit", f"{self.where.hostname} sent more than {MAX_BYTES//1_000_000} MB", True)
            held += part
            if b"\n" not in part and b"\r" not in part:
                continue
            *lines, held = re.split(rb"\r\n|\n|\r(?!\Z)", held)
            for line in lines:
                name, _, value = line.decode("utf-8", "replace").partition(":")
                value = value[1:] if value.startswith(" ") else value
                if not line:
                    if event or data:
                        yield dict(event, data="\n".join(data), size=size)
                    event, data = {}, []
                elif name == "data":
                    data.append(value)
                elif name == "id" and re.fullmatch(r"[\x20-\x7e]{0,1000}", value):
                    event["id"] = value
                elif name == "retry" and re.fullmatch(r"\d{1,9}", value):
                    event["retry"] = int(value)/1000

    def close(self, grace=3):
        """Tell the server that the session is over. It is free to ignore that."""
        if self.session:
            try:
                _, done = self._ask("DELETE", None, time.monotonic()+grace, threading.Event())
                done.set()
            except Failed:
                pass


def retry_after(text, otherwise):
    """Seconds to wait, from a number or a date."""
    if text and re.fullmatch(r"\s*\d{1,9}\s*", text):
        return int(text)
    try:
        return max(0, (email.utils.parsedate_to_datetime(text)-dt.datetime.now(dt.timezone.utc)).total_seconds())
    except (TypeError, ValueError, IndexError):
        return otherwise


class Session:
    """An open connection. Use it in a `with` block, so that it is always closed."""

    def __init__(self, transport, timeout=60, stop=None):
        self.line, self.timeout, self.stop, self.last = transport, timeout, stop or threading.Event(), 0
        self.server, self.version, self.capabilities, self.turned_down = {}, None, {}, []

    def __enter__(self):
        try:
            self._begin()
        except BaseException:
            self.line.close()
            raise
        return self

    def __exit__(self, *_):
        self.line.close()

    def _begin(self):
        """Agree on a revision. A server that turns one down is offered the next older one."""
        offers, end = list(VERSIONS), time.monotonic()+self.timeout
        while True:
            version = offers.pop(0)
            try:
                found = self._request("initialize", dict(protocolVersion=version, capabilities={}, clientInfo=dict(name="venturetrail", version=__version__)), max(.1, end-time.monotonic()))
                break
            except Failed as error:
                if error.kind != "answer" or not offers or error.code not in (-32602, -32600, -32022, -32004, 400) and "version" not in str(error).lower():
                    raise
                known = error.data.get("supported") if isinstance(error.data, dict) else None
                offers = [v for v in offers if v in known] if isinstance(known, list) else offers
                if not offers:
                    raise Failed("protocol", "The server knows none of the protocol revisions that VentureTrail speaks") from None
        chosen = found.get("protocolVersion")
        if chosen not in VERSIONS:
            raise Failed("protocol", f"The server wants protocol revision {str(chosen)[:40]}. VentureTrail speaks {', '.join(VERSIONS)}")
        about = found.get("serverInfo") if isinstance(found.get("serverInfo"), dict) else {}
        self.version, self.capabilities = chosen, found.get("capabilities") if isinstance(found.get("capabilities"), dict) else {}
        self.server = {k: str(about.get(k) or "")[:100] for k in ("name", "version")}
        self.line.version = chosen
        self._tell("notifications/initialized")

    def _send(self, message, seconds=10):
        for _ in self.line.exchange(message, time.monotonic()+seconds, threading.Event()):
            pass

    def _tell(self, method, params=None):
        self._send(dict(dict(jsonrpc="2.0", method=method), **({"params": params} if params else {})))

    def _request(self, method, params=None, timeout=None):
        self.last += 1
        number, end = self.last, time.monotonic()+(timeout or self.timeout)
        answers = self.line.exchange(dict(jsonrpc="2.0", id=number, method=method, params=params or {}), end, self.stop)
        try:
            for message in answers:
                for one in message if isinstance(message, list) else [message]:
                    if not isinstance(one, dict):
                        continue
                    if "method" in one:
                        if "id" in one:
                            self._answer(one)
                    elif one.get("id") == number and type(one.get("id")) is int:
                        return self._result(one)
        except (Failed, KeyboardInterrupt) as error:
            if method != "initialize" and (not isinstance(error, Failed) or error.kind in ("timeout", "stopped")):
                try:
                    self._send(dict(jsonrpc="2.0", method="notifications/cancelled", params=dict(requestId=number, reason="No longer needed")), 2)
                except (Failed, ValueError):
                    pass
            raise
        finally:
            answers.close()
        raise Failed("protocol", "The server ended without an answer", True)

    @staticmethod
    def _result(message):
        error = message.get("error")
        if error is not None:
            error = error if isinstance(error, dict) else {}
            raise Failed("answer", f"The server says: {str(error.get('message') or 'an error without a reason')[:500]}", code=error.get("code"), data=error.get("data"))
        if not isinstance(message.get("result"), dict):
            raise Failed("protocol", "The server sent an answer without a result", True)
        return message["result"]

    def _answer(self, asked):
        """Reply to a request from the server. Only a ping gets what it wants."""
        reply = dict(jsonrpc="2.0", id=asked["id"])
        if asked["method"] == "ping":
            reply["result"] = {}
        else:
            name = str(asked["method"])[:60]
            if len(self.turned_down) < 20:
                self.turned_down.append(name)
            reply["error"] = dict(code=-32601, message=f"VentureTrail does not offer {name}")
        self._send(reply)

    def request(self, method, params=None, timeout=None):
        """Ask, and begin once more when an address has forgotten the session. It did nothing with such a request."""
        try:
            return self._request(method, params, timeout)
        except Failed as error:
            if error.kind != "session":
                raise
        self.line.version = None
        self._begin()
        return self._request(method, params, timeout)

    def tools(self):
        """Every tool that the server lists."""
        found, seen, mark = {}, set(), None
        for _ in range(MAX_PAGES):
            page = self.request("tools/list", dict(cursor=mark) if mark else None)
            if not isinstance(page.get("tools"), list):
                raise Failed("protocol", "The server sent no list of tools")
            for tool in page["tools"]:
                if not isinstance(tool, dict) or not isinstance(tool.get("name"), str) or not re.fullmatch(r"[\w./:-]{1,128}", tool["name"], re.A):
                    raise Failed("protocol", "The server lists a tool without a usable name")
                if tool["name"] in found:
                    raise Failed("protocol", f"The server lists {tool['name']} twice")
                found[tool["name"]] = tool
            mark = page.get("nextCursor")
            if not mark:
                return list(found.values())
            if not isinstance(mark, str) or mark in seen or len(found) > MAX_TOOLS:
                break
            seen.add(mark)
        raise Failed("limit", "The server's list of tools does not end")

    def call(self, name, given, timeout=None):
        return self.request("tools/call", dict(name=name, arguments=given), timeout)
