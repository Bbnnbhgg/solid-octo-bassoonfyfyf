"""AnimForge's local web UI: the library browser, the review screen with the clip editor, new job and job view.
stdlib http.server (ThreadingHTTPServer), bound to 127.0.0.1 only, fully offline. Endpoints: README.md in this folder.

    python -m animforge.web.server [--port 8765] [--open]      (usually: af web)

Robust by design: a bad request gets a JSON error ({"ok": false, "error", "message", "fix"}), never a crash; an unexpected bug
gets E_BUG with the last trace lines (also in Logs\\web.jsonl). Requests must come from this machine's own page: the Host header
must be 127.0.0.1 / localhost, and every POST needs the header X-AnimForge: 1 (so another web site cannot post to it).
"""
import argparse
import json
import os
import re
import socket
import threading
import time
import traceback
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..core import jlog
from ..core.errors import AFError
from . import api, beats, jobs, match
from .base import CTYPES, Reply, Req

HOST = "127.0.0.1"
PORT = 8765
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


def shutdown(req):
    """POST /api/shutdown: stop this server (af web --stop); answers first, then stops"""
    threading.Timer(0.2, req.handler.server.shutdown).start()
    return {"stopping": True, "pid": os.getpid()}


ROUTES = [(m, re.compile(rx), fn) for m, rx, fn in api.ROUTES + jobs.ROUTES + beats.ROUTES + match.ROUTES + [("POST", r"^/api/shutdown$", shutdown)]]
STATUS = {"E_NO_CLIP": 404, "E_NO_VERSION": 404, "E_NO_SOURCE": 404, "E_NOT_FOUND": 404, "E_FORBIDDEN": 403,
          "E_KEEP_LOCKED": 409, "E_GATE_FAIL": 409, "E_BEATS_PENDING": 409, "E_MATCH_PENDING": 409}
LOG = jlog.quiet("web")
GONE = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)


class Handler(BaseHTTPRequestHandler):
    server_version = "AnimForge/1"
    timeout = 120                                # a stalled client cannot hold a thread forever

    def log_message(self, fmt, *args):          # quiet console; POSTs and errors go to Logs\web.jsonl
        pass

    def send_error(self, code, message=None, explain=None):
        """malformed requests (bad request line, headers too long, unknown method) get JSON too, not an HTML page"""
        body = json.dumps({"ok": False, "error": "E_HTTP", "message": "%d %s" % (code, message or "")}).encode("utf-8")
        try:
            self.send_response(code, message)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            if getattr(self, "command", None) != "HEAD" and code >= 200 and code not in (204, 304):
                self.wfile.write(body)
        except (OSError, ValueError):
            pass

    def do_HEAD(self):
        self.send_response(405)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_OPTIONS(self):                        # no CORS: other sites may not call this server
        self._json({"ok": False, "error": "E_FORBIDDEN", "message": "cross-site requests are not allowed"}, 403)

    def do_PUT(self):
        self._json({"ok": False, "error": "E_NOT_FOUND", "message": "use GET or POST"}, 405)

    do_DELETE = do_PATCH = do_PUT

    # ------------------------------------------------------------------------------------------------
    def _refuse(self, method):
        port = self.server.server_address[1]
        ok_hosts = ("127.0.0.1:%d" % port, "localhost:%d" % port, "[::1]:%d" % port)
        host = (self.headers.get("Host") or "").strip().lower()
        if host and host not in ok_hosts:
            return "unknown Host '%s': open http://127.0.0.1:%d/" % (host, port)
        if method == "POST":
            origin = (self.headers.get("Origin") or "").strip().lower()
            if origin and origin not in ["http://" + h for h in ok_hosts]:
                return "cross-site request from %s" % origin
            if self.headers.get("X-AnimForge") != "1":
                return "POST needs the header X-AnimForge: 1"
        return None

    def _handle(self, method):
        t0, status = time.time(), 200
        try:
            u = urllib.parse.urlsplit(self.path)
            why = self._refuse(method)
            if why:
                raise AFError("E_FORBIDDEN", why)
            if method == "GET" and not u.path.startswith("/api/"):
                status = self._static(u.path)
                return
            for m, rx, fn in ROUTES:
                mt = rx.match(u.path) if m == method else None
                if not mt:
                    continue
                query = {k: v[-1] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}
                groups = {k: urllib.parse.unquote(v) for k, v in mt.groupdict().items()}
                out = fn(Req(self, method, u.path, query, groups))
                if isinstance(out, Reply):
                    out = out.ranged(self.headers.get("Range")) if method == "GET" else out
                    status = out.status
                    self._send(out.status, out.body, out.ctype, out.headers)
                else:
                    self._json(dict({"ok": True}, **out) if isinstance(out, dict) else {"ok": True, "data": out})
                return
            raise AFError("E_NOT_FOUND", "no endpoint %s %s" % (method, u.path), fix="GET /api/ping (endpoints: animforge/web/README.md)")
        except AFError as e:
            status = STATUS.get(e.code, 400)
            self._json(e.to_dict(), status)
        except GONE:
            status = 499
        except Exception as e:  # noqa: BLE001  (a bug: say where, keep serving)
            status = 500
            tb = traceback.format_exc()
            LOG("%s %s" % (method, self.path[:300]), stage="web", level="error", code="E_BUG", trace=tb)
            self._json({"ok": False, "error": "E_BUG", "message": "%s: %s" % (type(e).__name__, e), "trace": tb.splitlines()[-6:],
                        "fix": "af logs web   (the trace names the file)"}, 500)
        finally:
            if method == "POST" or status >= 400:
                LOG("%s %s" % (method, self.path[:300]), stage="web", status=status, seconds=round(time.time() - t0, 3))

    def _static(self, path):
        if path in ("", "/", "/index.html"):
            rel = "index.html"
        elif path.startswith("/static/"):
            rel = urllib.parse.unquote(path[len("/static/"):])
        elif path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return 204
        else:
            raise AFError("E_NOT_FOUND", "no page %s" % path, fix="open http://127.0.0.1:%d/" % self.server.server_address[1])
        full = os.path.realpath(os.path.join(STATIC, rel))
        if not full.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(full):
            raise AFError("E_NOT_FOUND", "no file %s" % rel)
        with open(full, "rb") as f:
            body = f.read()
        self._send(200, body, CTYPES.get(os.path.splitext(full)[1].lower(), "application/octet-stream"), {"Cache-Control": "no-cache"})
        return 200

    def _json(self, obj, status=200):
        self._send(status, json.dumps(obj, default=str).encode("utf-8"), "application/json")

    def _send(self, status, body, ctype, headers=None):
        headers = dict(headers or {})
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", headers.pop("Cache-Control", "no-store"))
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        except GONE:
            pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"       # on Windows SO_REUSEADDR would let two servers share a port

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def url_of(port):
    return "http://%s:%d/" % (HOST, port)


def make_server(port=PORT):
    try:
        return Server((HOST, int(port)), Handler)
    except OSError as e:
        raise AFError("E_BAD_INPUT", "port %d is busy (%s)" % (port, e.strerror or e), cause="another AnimForge server or another program uses it",
                      fix="af web --port %d   (or open %s if AnimForge already runs there)" % (int(port) + 1, url_of(port)))


def start(port=PORT):
    """the server in a background thread of this process (tests, notebooks): -> (server, url); stop with server.shutdown()"""
    httpd = make_server(port)
    threading.Thread(target=httpd.serve_forever, name="animforge-web", daemon=True).start()
    return httpd, url_of(httpd.server_address[1])


def ping(port=PORT, timeout=1.0):
    """{"app": "animforge", ...} when an AnimForge server answers on this port, else None"""
    try:
        with urllib.request.urlopen(url_of(port) + "api/ping", timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8"))
            return d if d.get("app") == "animforge" else None
    except (OSError, ValueError):
        return None


def serve(port=PORT, open_browser=False, announce=print):
    """run in the foreground until Ctrl+C"""
    httpd = make_server(port)
    url = url_of(httpd.server_address[1])
    LOG("web server up at %s (pid %d)" % (url, os.getpid()), stage="web")
    announce("AnimForge web UI: %s   (Ctrl+C stops it)" % url)
    if open_browser:
        threading.Timer(0.6, webbrowser.open, (url,)).start()
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return url


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m animforge.web.server", description="AnimForge web UI (127.0.0.1 only)")
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--open", action="store_true", help="open the browser")
    a = p.parse_args(argv)
    try:
        serve(a.port, a.open)
    except AFError as e:
        print(e.text())
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
