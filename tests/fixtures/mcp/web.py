"""A small MCP server at an address on this computer, for tests. `mode` picks how it misbehaves, `seen` lists the requests."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time


class Web(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, mode="json"):
        super().__init__(("127.0.0.1", 0), Handler)
        self.mode, self.seen, self.refusals, self.elsewhere, self.sessions = mode, [], 0, None, 0
        self.url = f"http://127.0.0.1:{self.server_address[1]}/mcp"
        threading.Thread(target=self.serve_forever, kwargs=dict(poll_interval=.02), daemon=True).start()

    def stop(self):
        self.shutdown()
        self.server_close()

    def calls(self, method):
        return [s for s in self.seen if s["method"] == method]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, body=b"", kind="application/json", **headers):
        self.send_response(status)
        for name, value in dict({"Content-Type": kind, "Content-Length": str(len(body))}, **{k.replace("_", "-"): v for k, v in headers.items()}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def note(self, method, message=None):
        self.server.seen.append(dict(method=method, headers={k.lower(): v for k, v in self.headers.items()}, message=message))

    def do_DELETE(self):
        self.note("DELETE")
        self.reply(200)

    def do_GET(self):
        self.note("GET")
        number = self.server.calls("tools/call")[-1]["message"]["id"]
        self.reply(200, self.event(dict(jsonrpc="2.0", id=number, result=dict(content=[dict(type="text", text="picked up again")]))), "text/event-stream")

    @staticmethod
    def event(message, **more):
        return "".join(f"{k}: {v}\r\n" for k, v in more.items()).encode()+b"data: "+json.dumps(message).encode()+b"\r\n\r\n"

    def do_POST(self):
        web, mode = self.server, self.server.mode
        message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        method, number = message.get("method"), message.get("id")
        self.note(method or "reply", message)
        if mode == "redirect":
            return self.reply(307, Location=web.elsewhere)
        if mode == "locked":
            return self.reply(401, b'{"error": "who are you"}')
        if number is None or method is None:
            return self.reply(202)
        if method == "initialize":
            if mode == "old" and message["params"]["protocolVersion"] != "2024-11-05":
                return self.reply(400, b"what version is that")
            web.sessions += 1
            result = dict(protocolVersion=message["params"]["protocolVersion"], capabilities={}, serverInfo=dict(name="web", version="1"))
            return self.reply(200, json.dumps(dict(jsonrpc="2.0", id=number, result=result)).encode(), Mcp_Session_Id=f"session-{web.sessions}")
        if mode == "forgets" and self.headers["Mcp-Session-Id"] == "session-1":
            return self.reply(404)
        if method == "tools/list":
            result = dict(tools=[dict(name="read_note", description="Reads", inputSchema=dict(type="object"), annotations=dict(readOnlyHint=True))])
        else:
            result = dict(content=[dict(type="text", text="the key was "+self.headers.get("Authorization", "none"))])
            if mode in ("busy", "busy for long") and web.refusals < (1 if mode == "busy" else 9):
                web.refusals += 1
                return self.reply(429, Retry_After="0" if mode == "busy" else "3600")
        body = dict(jsonrpc="2.0", id=number, result=result)
        if mode == "json" or method != "tools/call":
            return self.reply(200, json.dumps(body).encode())
        if mode == "resume":
            return self.reply(200, b"id: 7\nretry: 10\ndata:\n\n", "text/event-stream")
        if mode == "cut":
            return self.reply(200, b": nothing more\n\n", "text/event-stream")
        if mode == "trickle":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            try:
                for _ in range(600):
                    self.wfile.write(b": wait\n\n")
                    self.wfile.flush()
                    time.sleep(.05)
            except OSError:
                pass
            return None
        ping = dict(jsonrpc="2.0", id="p", method="ping")
        return self.reply(200, self.event(ping)+self.event(body), "text/event-stream")
