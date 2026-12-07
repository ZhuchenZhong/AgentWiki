"""Loopback-only UI; not a public web deployment or a multi-user service."""

import errno
import json
import mimetypes
import os
import secrets as random_secrets
import socket
import threading
import time
import webbrowser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qs, unquote, urlsplit

from . import __version__, register, secrets
from .core import Conflict, Missing, WikiError, dumps, write_json, read_json

DEFAULT_PORT = 47831


class WorkspaceServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # HTTPServer resolves a hostname here, which can stall for 30s on macOS.
        # This service binds a literal loopback address and never needs reverse DNS.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def __init__(self, store, port=None):
        try:
            super().__init__(("127.0.0.1", DEFAULT_PORT if port is None else port), Handler)
        except OSError as exc:
            if port is not None or exc.errno not in (errno.EADDRINUSE, errno.EACCES, 10048, 10013):
                raise
            super().__init__(("127.0.0.1", 0), Handler)
        self.store = store
        self.token = random_secrets.token_urlsafe(32)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        self.static = Path(__file__).parent / "static"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # Never log record content, tokens, query strings or private paths.

    def respond(self, status, body, content_type="application/json; charset=utf-8", cookie=False):
        raw = body if isinstance(body, bytes) else dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        if cookie:
            self.send_header(
                "Set-Cookie",
                f"agentwiki_session={self.server.token}; HttpOnly; SameSite=Strict; Path=/",
            )
        self.end_headers()
        self.wfile.write(raw)

    def trusted_request(self):
        if self.headers.get("Host") != urlsplit(self.server.origin).netloc:
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin != self.server.origin:
            return False
        return self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin")

    def authenticated(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            value = cookie.get("agentwiki_session")
            return bool(value and random_secrets.compare_digest(value.value, self.server.token))
        except Exception:
            return False

    def do_GET(self):
        if not self.trusted_request():
            return self.respond(403, {"error": "Origin or Host rejected."})
        path = unquote(urlsplit(self.path).path)
        if path.startswith("/api/"):
            if not self.authenticated():
                return self.respond(
                    401, {"error": "Open the workspace root to start a local session."}
                )
            return self.api("GET", path)
        if path == "/":
            target = self.server.static / "index.html"
        elif path.startswith("/assets/"):
            target = self.server.static / path.lstrip("/")
        else:
            return self.respond(404, {"error": "Not found."})
        if (
            not target.resolve().is_relative_to(self.server.static.resolve())
            or not target.is_file()
        ):
            return self.respond(404, {"error": "UI assets missing. Build web/ before packaging."})
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix == ".js":
            content_type = "text/javascript"
        self.respond(200, target.read_bytes(), content_type, cookie=path == "/")

    def do_POST(self):
        if (
            not self.trusted_request()
            or not self.authenticated()
            or self.headers.get("Origin") != self.server.origin
        ):
            return self.respond(403, {"error": "Authenticated same-origin request required."})
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.respond(415, {"error": "JSON required."})
        self.api("POST", urlsplit(self.path).path)

    def api(self, method, path):
        try:
            store = self.server.store
            query = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
            data = None
            if method == "POST":
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1_000_000:
                    return self.respond(413, {"error": "Request too large or empty."})
                data = json.loads(self.rfile.read(length))
            if path == "/api/status" and method == "GET":
                result = store.status()
            elif path == "/api/runtime" and method == "GET":
                result = {"instance_id": store.config["id"], "version": __version__}
            elif path == "/api/shutdown" and method == "POST":
                self.respond(200, {"ok": True, "data": {"stopping": True}})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            elif path == "/api/backup" and method == "GET":
                result = store.snapshot()
            elif path == "/api/entries" and method == "GET":
                result = store.search(
                    query.get("q", ""),
                    kind=query.get("kind") or None,
                    status=query.get("status", "all"),
                    scope=query.get("scope"),
                    limit=None,
                )
            elif path == "/api/entries" and method == "POST":
                result = store.create(data, "workspace")
            elif path.startswith("/api/entries/"):
                parts = path.split("/")
                if len(parts) == 5 and parts[4] == "history" and method == "GET":
                    result = store.history(parts[3])
                elif len(parts) == 4 and method == "GET":
                    result = store.get(parts[3])
                elif len(parts) == 4 and method == "POST":
                    result = store.update(
                        parts[3], data["changes"], data["expected_revision"], "workspace"
                    )
                else:
                    raise Missing("Endpoint not found.")
            elif path == "/api/credentials" and method == "GET":
                result = secrets.references(store)
            elif path == "/api/connections" and method == "GET":
                result = [
                    register.inspect(client, expected_instance=store.root)
                    for client in register.CLIENTS
                ]
            else:
                raise Missing("Endpoint not found.")
            self.respond(200, {"ok": True, "data": result})
        except WikiError as exc:
            code = 409 if isinstance(exc, Conflict) else 404 if isinstance(exc, Missing) else 400
            self.respond(code, {"ok": False, "error": str(exc), "code": exc.code})
        except (ValueError, KeyError, TypeError):
            self.respond(400, {"ok": False, "error": "Invalid request data."})
        except Exception:
            self.respond(500, {"ok": False, "error": "Operation failed. Private details omitted."})


def serve(store, port, open_browser=True, *, managed=False):
    if port is not None and not 0 <= port <= 65535:
        raise WikiError("Invalid port.")
    server = WorkspaceServer(store, port)
    session_path = store.root / ".workspace-session.json"
    if managed:
        write_json(
            session_path,
            {
                "origin": server.origin,
                "token": server.token,
                "instance_id": store.config["id"],
                "pid": os.getpid(),
            },
            overwrite=True,
        )
    print(f"AgentWiki workspace: {server.origin} (local only)", flush=True)
    if open_browser:
        threading.Timer(0.3, lambda: webbrowser.open(server.origin)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if managed and session_path.is_file():
            if read_json(session_path).get("token") == server.token:
                for attempt in range(10):
                    try:
                        session_path.unlink(missing_ok=True)
                        break
                    except PermissionError:
                        # Windows may briefly hold a reader's handle during status polling.
                        time.sleep(0.05)
