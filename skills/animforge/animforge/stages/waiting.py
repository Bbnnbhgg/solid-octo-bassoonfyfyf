"""What only waits for the owner's word: beat sheets that are fully described ("beats ok") and match sheets that are drawn ("match ok"), of
clips (made or not) and of paused jobs. Shown by `af status` and on the web's first page (/api/waiting)."""
import os

from ..core import clip as C, paths
from ..match import store as ST
from . import beatsheet as S


def _beats(d):
    s = S.load(d)
    return bool(s) and s.get("status") != "approved" and not S.pending(s)


def listing():
    """[{"id", "clip", "kind": clip | job, "what": "beats ok" | "match ok"}]"""
    out = []
    for d, sub, files in os.walk(paths.LIBRARY):
        if not {"manifest.json", "beats.json", "match.json"} & set(files):
            continue
        sub[:] = []                                                             # a clip's folder: nothing more below it
        cid = os.path.relpath(d, paths.LIBRARY).replace("\\", "/")
        if "beats.json" in files and _beats(d):
            out.append({"id": cid, "clip": cid, "kind": "clip", "what": "beats ok"})
        if "match.json" in files and (ST.load(cid) or {}).get("status") == "waiting":
            out.append({"id": cid, "clip": cid, "kind": "clip", "what": "match ok"})
    for j in sorted(os.listdir(paths.JOBS)) if os.path.isdir(paths.JOBS) else []:
        d = os.path.join(paths.JOBS, j)
        job = C.read_json(os.path.join(d, "job.json")) or {}
        if job.get("status") == "waiting_beats" and _beats(d):
            out.append({"id": j, "clip": (job.get("target") or {}).get("clip"), "kind": "job", "what": "beats ok"})
    return sorted(out, key=lambda w: (w["what"], w["id"]))
