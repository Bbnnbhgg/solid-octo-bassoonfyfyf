"""New jobs from the web: video uploads, preview frames, Jobs\\<id>\\job.json, starting `af run --job <id>` in a detached process
(only when that command exists; otherwise the job waits, queued), and the job view (stages, log tail)."""
import glob
import os
import re
import shutil
import subprocess
import sys
import time
import uuid

from ..core import clip as C, jlog, paths
from ..core.errors import AFError
from ..library import store
from .base import Reply

UPLOADS = os.path.join(paths.JOBS, "_uploads")
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wmv", ".mpg", ".mpeg")
MAX_UPLOAD = 8 * 1024 ** 3
STYLES = ("realistic", "roblox-combat", "anime", "heavy", "cartoon", "zombie")
SLIDERS = ("exaggeration", "snappiness", "weight")
_RUN = {"t": 0.0, "ok": False}
ID = re.compile(r"^\w[\w.-]{0,79}$")


def run_available(max_age=60.0):
    """does `af run --job <id>` exist yet? (asked in a separate process, cached for a minute)"""
    if time.time() - _RUN["t"] < max_age:
        return _RUN["ok"]
    ok = False
    try:
        r = subprocess.run([paths.PY if os.path.exists(paths.PY) else sys.executable, os.path.join(paths.ROOT, "af.py"), "run", "-h"],
                           cwd=paths.AF, capture_output=True, text=True, timeout=60, errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        ok = r.returncode == 0 and "--job" in r.stdout
    except (OSError, subprocess.SubprocessError):
        ok = False
    _RUN.update(t=time.time(), ok=ok)
    return ok


def _job_dir(jid):
    if not ID.match(jid or "") or jid.startswith("_"):
        raise AFError("E_BAD_INPUT", "bad job id '%s'" % jid)
    d = os.path.join(paths.JOBS, jid)
    if not os.path.isfile(os.path.join(d, "job.json")):
        raise AFError("E_NOT_FOUND", "no job '%s'" % jid, fix="open the jobs list: #/jobs")
    return d


def _safe_name(name):
    stem, ext = os.path.splitext(os.path.basename(str(name).replace("\\", "/")))
    return (re.sub(r"[^\w.-]+", "_", stem).strip("._")[:80] or "video") + ext.lower()


def video_info(path):
    """duration (s), width, height, fps from ffmpeg's header dump"""
    try:
        r = subprocess.run([paths.ffmpeg(), "-hide_banner", "-i", path], capture_output=True, text=True, timeout=60, errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as e:
        return {"error": str(e)}
    s, out = r.stderr, {}
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", s)
    if m:
        out["duration"] = round(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), 3)
    m = re.search(r"Video:.*?\b(\d{2,5})x(\d{2,5})\b", s)
    if m:
        out["width"], out["height"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d+(?:\.\d+)?)\s*fps", s)
    if m:
        out["fps"] = float(m.group(1))
    return out


# ------------------------------------------------------------------------------------------------ uploads
def upload(req):
    """the raw body is the video (?name=clip.mp4) -> {"upload": token, "info": {duration, width, height, fps}}"""
    name = _safe_name(req.arg("name", "video.mp4"))
    if not name.lower().endswith(VIDEO_EXT):
        raise AFError("E_BAD_INPUT", "not a video file: %s" % name, fix="drop an .mp4, .mov, .mkv, .webm or .avi")
    token = time.strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:8]
    d = os.path.join(UPLOADS, token)
    os.makedirs(d)
    path = os.path.join(d, name)
    try:
        got = req.save_body(path, MAX_UPLOAD)
    except AFError:
        shutil.rmtree(d, ignore_errors=True)
        raise
    return {"upload": token, "name": name, "bytes": got, "info": video_info(path)}


def _upload_file(token):
    if not re.fullmatch(r"[\w-]{6,64}", str(token or "")):
        raise AFError("E_BAD_INPUT", "bad upload id '%s'" % token)
    d = os.path.join(UPLOADS, token)
    files = sorted(os.listdir(d)) if os.path.isdir(d) else []
    if not files:
        raise AFError("E_NO_SOURCE", "upload %s is gone" % token, fix="drop the video again")
    return os.path.join(d, files[0])


def upload_frame(req):
    """one frame of an uploaded video at ?t=seconds as PNG (when the browser cannot play the file itself)"""
    path = _upload_file(req.groups["token"])
    t = max(0.0, req.arg("t", 0.0, float))
    r = subprocess.run([paths.ffmpeg(), "-v", "error", "-ss", "%.3f" % t, "-i", path, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
                       capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not r.stdout:
        raise AFError("E_RENDER", "ffmpeg could not read a frame at %.2f s" % t, cause=r.stderr.decode("utf8", "replace")[-300:])
    return Reply(r.stdout, "image/png")


def folder(req):
    """the videos in a local folder (a batch job's input)"""
    p = req.arg("path", "")
    if not p or not os.path.isdir(p):
        raise AFError("E_NO_SOURCE", "no folder '%s'" % p, fix="paste a folder path, e.g. %s" % paths.REFERENCES)
    vids = sorted(n for n in os.listdir(p) if n.lower().endswith(VIDEO_EXT))
    return {"path": os.path.abspath(p), "videos": vids, "count": len(vids)}


# ------------------------------------------------------------------------------------------------ jobs
def _new_id(hint):
    slug = re.sub(r"[^a-z0-9]+", "-", str(hint or "job").lower()).strip("-")[:24] or "job"
    base = time.strftime("%Y%m%d-%H%M%S") + "-" + slug
    jid, i = base, 1
    while os.path.exists(os.path.join(paths.JOBS, jid)):
        i += 1
        jid = "%s-%d" % (base, i)
    return jid


def _numbers(v, n, what):
    try:
        out = [None if x is None else float(x) for x in v]
    except (TypeError, ValueError):
        out = []
    if len(out) != n:
        raise AFError("E_BAD_INPUT", "%s must be %d numbers" % (what, n))
    return out


def create_job(req):
    """the New Job form -> Jobs\\<id>\\job.json (uploads moved into Jobs\\<id>\\input\\), then af run --job <id> when it exists"""
    b = req.json()
    text = str(b.get("text") or "").strip() or None
    tokens = [t for t in [b.get("upload")] + list(b.get("uploads") or []) if t]
    src_folder = str(b.get("folder") or "").strip() or None
    if not (text or tokens or src_folder):
        raise AFError("E_BAD_INPUT", "a job needs a video, a folder of videos or a text prompt", fix="drop a video or type what the animation does")
    if src_folder and not os.path.isdir(src_folder):
        raise AFError("E_NO_SOURCE", "no folder '%s'" % src_folder)
    rigs = [r for r in (b.get("rigs") or ["R6", "R15"]) if r in ("R6", "R15")]
    if not rigs:
        raise AFError("E_BAD_INPUT", "pick R6, R15 or both")
    kind = str(b.get("type") or "combat")
    if kind not in store.TYPES:
        raise AFError("E_BAD_INPUT", "type must be one of %s" % ", ".join(store.TYPES))
    style = str(b.get("style") or "realistic")
    if style not in STYLES:
        raise AFError("E_BAD_INPUT", "style must be one of %s" % ", ".join(STYLES))
    prop = None
    if b.get("prop"):
        name = os.path.splitext(os.path.basename(str(b["prop"])))[0]
        if not os.path.isfile(os.path.join(paths.PROPS, name + ".json")):
            raise AFError("E_BAD_INPUT", "no prop '%s' in AnimForge\\props" % name)
        prop = "props/%s.json" % name
    sliders = {}
    for k in SLIDERS:
        v = float((b.get("sliders") or {}).get(k, 1.0))
        if not 0.0 <= v <= 3.0:
            raise AFError("E_BAD_INPUT", "%s must be within 0..3" % k)
        sliders[k] = round(v, 3)
    trim = _numbers(b["trim"], 2, "trim [start, end] seconds") if b.get("trim") else None
    if trim and (trim[0] is None or trim[0] < 0 or (trim[1] is not None and trim[1] <= trim[0])):
        raise AFError("E_BAD_INPUT", "trim end must be after its start (seconds)")
    tp = _numbers(b["track_point"], 2, "track_point [x, y]") if b.get("track_point") else None
    files = [_upload_file(t) for t in tokens]
    jid = _new_id(b.get("name") or (os.path.splitext(os.path.basename(files[0]))[0] if files else (text or os.path.basename(src_folder or ""))))
    jd = os.path.join(paths.JOBS, jid)
    os.makedirs(os.path.join(jd, "input"))
    videos = []
    for src in files:
        dst = os.path.join(jd, "input", os.path.basename(src))
        shutil.move(src, dst)
        shutil.rmtree(os.path.dirname(src), ignore_errors=True)
        videos.append(dst)
    job = {"id": jid, "created": C.now(), "input": {"video": videos[0] if videos else None, "text": text, "trim": trim, "track_point": tp},
           "rigs": rigs, "type": kind, "prop": prop, "style": style, "sliders": sliders, "status": "queued", "stages": {}}
    if b.get("batch") or len(videos) > 1 or src_folder:
        job["batch"] = True
        job["input"]["videos"] = videos
        job["input"]["folder"] = os.path.abspath(src_folder) if src_folder else None
    if tp and b.get("track_time") is not None:
        job["input"]["track_time"] = round(float(b["track_time"]), 3)     # the video time the character was clicked at
    if b.get("name"):
        job["name"] = str(b["name"])[:80]
    if str(b.get("description") or "").strip():
        job["description"] = str(b["description"]).strip()[:4000]      # the owner's own words for the move: the beat sheet keeps them, they win
    job["by"] = "web"
    C.write_json(os.path.join(jd, "job.json"), job)
    started = start(jid) if b.get("start", True) else {"started": False, "why": "saved without starting"}
    return {"job": job, "start": started}


def start(jid, again=False):
    """af run --job <id> in a detached process (its output in Jobs\\<id>\\run.out); a job is started once (again=True: once more,
    for a job that paused for the owner's beats ok and is not running now)"""
    jd = _job_dir(jid)
    launch = os.path.join(jd, "launch.json")
    if os.path.exists(launch) and not again:
        return {"started": False, "why": "already started", "launch": C.read_json(launch)}
    if again:
        from ..stages.pipeline import alive
        lock = os.path.join(jd, "run.lock")
        try:
            pid = int(open(lock).read().strip() or 0) if os.path.exists(lock) else 0
        except (OSError, ValueError):
            pid = 0
        if pid and alive(pid):
            return {"started": False, "why": "it is running now (pid %d)" % pid, "launch": C.read_json(launch)}
    if not run_available(max_age=5.0):
        return {"started": False, "why": "af run is not built yet: the job stays queued (start it here once it exists)"}
    py = paths.PY if os.path.exists(paths.PY) else sys.executable
    cmd = [py, os.path.join(paths.ROOT, "af.py"), "run", "--job", jid]
    flags = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0
    with open(os.path.join(jd, "run.out"), "ab") as out:
        p = subprocess.Popen(cmd, cwd=paths.AF, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags,
                             close_fds=True, start_new_session=os.name != "nt")
    info = {"pid": p.pid, "when": C.now(), "command": "af run --job %s" % jid}
    C.write_json(launch, info)
    return dict(started=True, **info)


def _summary(j):
    inp = j.get("input") or {}
    return {"id": j.get("id"), "created": j.get("created"), "status": j.get("status") or j.get("state"), "stage": j.get("stage"),
            "type": j.get("type"), "rigs": j.get("rigs"), "batch": bool(j.get("batch")), "clip": j.get("clip") or j.get("clips"),
            "input": os.path.basename(inp.get("video") or "") or (inp.get("text") or "")[:60] or os.path.basename(inp.get("folder") or "")}


def recent(n=50):
    out = []
    for p in sorted(glob.glob(os.path.join(paths.JOBS, "*", "job.json")), key=os.path.getmtime, reverse=True)[:n]:
        try:
            out.append(_summary(C.read_json(p, {})))
        except ValueError:
            continue
    return out


def _tail(path, n):
    if not os.path.exists(path):
        return []
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 64 * 1024))
        lines = f.read().decode("utf8", "replace").splitlines()
    return lines[-n:]


def list_jobs(req):
    return {"jobs": recent(req.arg("n", 50, int)), "run_available": run_available()}


def job_view(req):
    jid = req.groups["id"]
    jd = _job_dir(jid)
    job = C.read_json(os.path.join(jd, "job.json"), {})
    return {"job": job, "log": jlog.read(os.path.join(jd, "log.jsonl"), req.arg("tail", 120, int)), "out": _tail(os.path.join(jd, "run.out"), 60),
            "launch": C.read_json(os.path.join(jd, "launch.json")), "run_available": run_available(),
            "outputs": sorted(os.path.basename(p) for p in glob.glob(os.path.join(jd, "*")) if os.path.isdir(p) and os.path.basename(p) != "input")}


def job_start(req):
    jid = req.groups["id"]
    _job_dir(jid)
    _RUN["t"] = 0.0                    # ask again: af run may have been added since
    return start(jid)


ROUTES = [
    ("POST", r"^/api/upload$", upload),
    ("GET", r"^/api/upload/(?P<token>[\w-]+)/frame$", upload_frame),
    ("GET", r"^/api/folder$", folder),
    ("GET", r"^/api/jobs$", list_jobs),
    ("POST", r"^/api/jobs$", create_job),
    ("GET", r"^/api/jobs/(?P<id>[\w.-]+)$", job_view),
    ("POST", r"^/api/jobs/(?P<id>[\w.-]+)/start$", job_start),
]
