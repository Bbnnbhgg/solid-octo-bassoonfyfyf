"""af web: the local web UI (library browser, review screen with the clip editor, new job, job view), 127.0.0.1 only, offline.

    af web                          start it here (Ctrl+C stops it) and open the browser
    af web --no-browser             the same, no browser
    af web --detach [--json]        start it in the background, print {"url"} and return (a server already there is reused)
    af web --stop [--port N]        stop the server (the background one, or the one on --port)
"""
import os
import signal
import subprocess
import sys
import time
import urllib.request
import webbrowser

from ..core import clip as C, paths
from ..core.errors import AFError

STATE = os.path.join(paths.LOGS, "web_server.json")


def server_url(port):
    return "http://127.0.0.1:%d/" % int(port)


def _tail(p, n=8):
    if not os.path.exists(p):
        return ""
    with open(p, "rb") as f:
        return " | ".join(f.read().decode("utf8", "replace").splitlines()[-n:])


def _detach(a, server, url):
    out = os.path.join(paths.LOGS, "web_server.out")
    py = paths.PY if os.path.exists(paths.PY) else sys.executable
    flags = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0
    with open(out, "ab") as log:
        p = subprocess.Popen([py, "-m", "animforge.web.server", "--port", str(a.port)], cwd=paths.ROOT, stdout=log, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, creationflags=flags, close_fds=True, start_new_session=os.name != "nt")
    t0 = time.time()
    while time.time() - t0 < 30:
        if server.ping(a.port, 0.5):
            break
        if p.poll() is not None:
            raise AFError("E_BAD_INPUT", "the web server stopped at once (exit %s)" % p.returncode, cause=_tail(out),
                          fix="af web --port %d --detach" % (a.port + 1))
        time.sleep(0.2)
    else:
        raise AFError("E_BAD_INPUT", "the web server did not answer within 30 s", cause=_tail(out), fix="af logs web")
    C.write_json(STATE, {"pid": p.pid, "port": a.port, "url": url, "started": C.now()})
    if not a.no_browser and not a.json:
        webbrowser.open(url)
    return {"url": url, "pid": p.pid, "started": True,
            "text": ["AnimForge web UI: %s   (in the background, pid %d)" % (url, p.pid), "stop it: af web --stop"]}


def _post_stop(port):
    req = urllib.request.Request(server_url(port) + "api/shutdown", data=b"{}", method="POST",
                                 headers={"X-AnimForge": "1", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def _stop(a, server):
    """ask the AnimForge server on the port (or the recorded background one) to stop itself; the recorded pid is the fallback"""
    st = C.read_json(STATE, {}) or {}
    port = int(st.get("port") or a.port) if not a.port_given else a.port
    if not server.ping(port):
        if os.path.exists(STATE) and int(st.get("port") or 0) == port:
            os.remove(STATE)
        return {"stopped": False, "port": port, "text": ["no AnimForge web server answers on port %d" % port]}
    _post_stop(port)
    for _ in range(40):
        if not server.ping(port, 0.3):
            break
        time.sleep(0.2)
    stopped = not server.ping(port, 0.5)
    if not stopped and st.get("pid") and int(st.get("port") or 0) == port:
        try:
            os.kill(int(st["pid"]), signal.SIGTERM)
        except OSError:
            pass
        time.sleep(1.0)
        stopped = not server.ping(port, 0.5)
    if stopped and os.path.exists(STATE) and int(st.get("port") or 0) == port:
        os.remove(STATE)
    if not stopped:
        raise AFError("E_BAD_INPUT", "the web server on port %d did not stop" % port, fix="close the window it runs in (Ctrl+C)")
    return {"stopped": True, "port": port, "text": ["web server on port %d stopped" % port]}


def cmd_web(a):
    from ..web import server
    a.port_given = a.port is not None
    a.port = server.PORT if a.port is None else a.port
    url = server.url_of(a.port)
    if a.stop:
        return _stop(a, server)
    if server.ping(a.port):
        if not a.no_browser and not a.json:
            webbrowser.open(url)
        return {"url": url, "started": False, "running": True, "text": ["AnimForge web UI already runs at %s" % url]}
    if a.detach:
        return _detach(a, server, url)
    say = (lambda s: print(s, file=sys.stderr, flush=True)) if a.json else (lambda s: print(s, flush=True))
    server.serve(a.port, open_browser=not a.no_browser, announce=say)
    return {"url": url, "started": True, "text": ["web UI stopped"]}


def register(sub):
    s = sub.add_parser("web", help="the local web UI: library, review + editor, new job, job view (http://127.0.0.1:8765)")
    s.add_argument("--port", type=int, default=None, help="default 8765")
    s.add_argument("--no-browser", action="store_true", help="do not open the browser")
    s.add_argument("--detach", action="store_true", help="run in the background and return at once (with --json: {\"url\"})")
    s.add_argument("--stop", action="store_true", help="stop the background server")
    s.set_defaults(run=cmd_web)
