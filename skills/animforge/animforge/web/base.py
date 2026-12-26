"""Small HTTP helpers for the web server: the request wrapper the endpoints get (query, JSON body, streamed uploads) and replies
that are not JSON (images, files)."""
import contextlib
import json
import os
import re
import threading

from ..core.errors import AFError

MAX_JSON = 8 * 1024 * 1024
CHUNK = 1024 * 1024
CTYPES = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
          ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml", ".ico": "image/x-icon",
          ".json": "application/json", ".txt": "text/plain; charset=utf-8", ".md": "text/plain; charset=utf-8",
          ".wav": "audio/wav", ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".flac": "audio/flac", ".m4a": "audio/mp4",
          ".aac": "audio/aac", ".opus": "audio/ogg"}


class RWLock:
    """many readers or one writer (writers first). On Windows a file another thread has open cannot be replaced, so the
    server reads clip files under .read() and writes them under .write()"""

    def __init__(self):
        self._c = threading.Condition()
        self._readers, self._writer, self._waiting = 0, False, 0

    @contextlib.contextmanager
    def read(self):
        with self._c:
            while self._writer or self._waiting:
                self._c.wait()
            self._readers += 1
        try:
            yield
        finally:
            with self._c:
                self._readers -= 1
                if not self._readers:
                    self._c.notify_all()

    @contextlib.contextmanager
    def write(self):
        with self._c:
            self._waiting += 1
            while self._writer or self._readers:
                self._c.wait()
            self._waiting -= 1
            self._writer = True
        try:
            yield
        finally:
            with self._c:
                self._writer = False
                self._c.notify_all()


LIBRARY = RWLock()       # the web server's Library reads and writes


class Reply:
    """a non-JSON answer; ranges=True answers Range requests (audio seeking)"""

    def __init__(self, body, ctype="application/octet-stream", status=200, headers=None, ranges=False):
        self.body, self.ctype, self.status, self.headers, self.ranges = body, ctype, status, dict(headers or {}), ranges

    def ranged(self, header):
        """apply a 'Range: bytes=a-b' header: the 206 slice, or the whole body when the header is missing or odd"""
        n = len(self.body)
        if self.ranges:
            self.headers["Accept-Ranges"] = "bytes"
        m = re.fullmatch(r"\s*bytes=(\d*)-(\d*)\s*", header or "")
        if not (self.ranges and m and (m.group(1) or m.group(2)) and n):
            return self
        a, b = m.group(1), m.group(2)
        start, end = (int(a), min(int(b) if b else n - 1, n - 1)) if a else (max(0, n - int(b)), n - 1)
        if start > end or start >= n:
            return Reply(b"", self.ctype, 416, {"Content-Range": "bytes */%d" % n})
        return Reply(self.body[start:end + 1], self.ctype, 206, dict(self.headers, **{"Content-Range": "bytes %d-%d/%d" % (start, end, n)}))


def file_reply(path, max_age=0, ranges=False):
    if not os.path.isfile(path):
        raise AFError("E_NOT_FOUND", "no file %s" % os.path.basename(path))
    with open(path, "rb") as f:
        body = f.read()
    ext = os.path.splitext(path)[1].lower()
    return Reply(body, CTYPES.get(ext, "application/octet-stream"), headers={"Cache-Control": "max-age=%d" % max_age if max_age else "no-cache"},
                 ranges=ranges)


class Req:
    """what an endpoint gets: .groups (from the URL), .query (last value per name), .json(), .save_body()"""

    def __init__(self, handler, method, path, query, groups):
        self.handler, self.method, self.path, self.query, self.groups = handler, method, path, query, groups
        self._json = None

    def arg(self, name, default=None, kind=str):
        v = self.query.get(name)
        if v is None or v == "":
            return default
        try:
            return kind(v)
        except (TypeError, ValueError):
            raise AFError("E_BAD_INPUT", "%s=%r is not a %s" % (name, v, getattr(kind, "__name__", "value")))

    def flag(self, name):
        return str(self.query.get(name, "")).lower() in ("1", "true", "yes", "on")

    def length(self):
        try:
            return int(self.handler.headers.get("Content-Length") or 0)
        except ValueError:
            raise AFError("E_BAD_INPUT", "bad Content-Length")

    def json(self):
        """the body as JSON ({} when empty)"""
        if self._json is None:
            n = self.length()
            if n > MAX_JSON:
                raise AFError("E_BAD_INPUT", "the request body is too big (%d bytes)" % n)
            raw = self.handler.rfile.read(n) if n else b""
            try:
                self._json = json.loads(raw.decode("utf-8")) if raw.strip() else {}
            except (UnicodeDecodeError, ValueError) as e:
                raise AFError("E_BAD_INPUT", "the body is not JSON: %s" % e)
            if not isinstance(self._json, dict):
                raise AFError("E_BAD_INPUT", "the body must be a JSON object")
        return self._json

    def save_body(self, path, limit):
        """stream the raw body into a file (an upload); returns the bytes written"""
        n = self.length()
        if n <= 0:
            raise AFError("E_BAD_INPUT", "the upload is empty")
        if n > limit:
            raise AFError("E_BAD_INPUT", "the upload is too big (%d bytes, limit %d)" % (n, limit))
        got = 0
        with open(path, "wb") as f:
            while got < n:
                buf = self.handler.rfile.read(min(CHUNK, n - got))
                if not buf:
                    break
                f.write(buf)
                got += len(buf)
        if got != n:
            os.remove(path)
            raise AFError("E_BAD_INPUT", "the upload stopped after %d of %d bytes" % (got, n), fix="drop the video again")
        return got
