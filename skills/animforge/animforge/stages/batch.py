"""batch jobs (the web's "batch" / folder input): one child job per video (Jobs\\<id>-<n>), each run like any other job.

The parent's job.json lists the children ("children") and their clips ("clips"); its "stages" show one entry per child, so the
web's job view shows each video's state. A failed child does not stop the others.
"""
import glob
import os
import time

from ..core import clip as C
from ..core.errors import AFError

VIDEO = (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v")
COPY = ("rigs", "type", "prop", "style", "sliders", "settings")


def videos(job):
    inp = job.inp
    out = [v for v in (inp.get("videos") or []) if v]
    if inp.get("folder"):
        out += sorted(p for p in glob.glob(os.path.join(inp["folder"], "*")) if p.lower().endswith(VIDEO))
    seen, uniq = set(), []
    for v in out:
        if os.path.normcase(os.path.abspath(v)) not in seen:
            seen.add(os.path.normcase(os.path.abspath(v)))
            uniq.append(v)
    return uniq


def run(job, echo=True):
    from . import WAITING
    from .pipeline import FileLock, run_job
    vids = videos(job)
    if not vids:
        raise AFError("E_NO_SOURCE", "batch job %s has no videos" % job.id, fix="af run <video>   (one job per video)")
    with FileLock(os.path.join(job.dir, "run.lock"), "job %s" % job.id):
        job.data.update(status="running", state="running", started=C.now(), finished=None, error=None, children=[], clips=[])
        job.data["stages"] = {}
        job.save()
        job.log("batch: %d videos" % len(vids), "job")
        failed = 0
        for n, v in enumerate(vids, 1):
            cid = "%s-%d" % (job.id, n)
            stem = os.path.splitext(os.path.basename(v))[0]
            cd = os.path.join(os.path.dirname(job.dir), cid)
            os.makedirs(cd, exist_ok=True)
            child = C.read_json(os.path.join(cd, "job.json"))
            if child is None:
                child = {"id": cid, "created": C.now(), "input": {"video": v, "text": job.inp.get("text"), "trim": None, "track_point": None},
                         "name": stem, "parent": job.id, "status": "queued", "stages": {}, "by": job.data.get("by", "web")}
                child.update({k: job.data[k] for k in COPY if k in job.data})
                C.write_json(os.path.join(cd, "job.json"), child)
            job.data["children"].append(cid)
            job.data["stages"][cid] = {"state": "running", "status": "running", "video": os.path.basename(v)}
            job.data["stage"] = cid
            job.save()
            t0 = time.time()
            try:
                cj = run_job(cid, echo)
                clip = cj.data.get("clip")
                if clip:
                    job.data["clips"].append(clip)
                st = "waiting" if cj.data.get("status") in WAITING else "done"           # (for the owner's beats ok or match ok)
                if st == "waiting":
                    job.data["stages"][cid]["waits"] = cj.data["status"]
                job.data["stages"][cid].update(state=st, status=st, clip=clip, seconds=round(time.time() - t0, 2))
            except AFError as e:
                failed += 1
                job.data["stages"][cid].update(state="failed", status="failed", error="%s: %s" % (e.code, e.message),
                                               seconds=round(time.time() - t0, 2))
            job.log("%s (%s): %s" % (cid, os.path.basename(v), job.data["stages"][cid]["state"]), "batch")
            job.save()
        waiting = [c for c, s in job.data["stages"].items() if s.get("state") == "waiting"]
        first = next((s["waits"] for s in job.data["stages"].values() if s.get("waits")), "waiting_beats")
        st = "failed" if failed == len(vids) else first if waiting else "done"
        job.data.update(status=st, state=st, stage=None, finished=C.now(), clip=job.data["clips"][0] if job.data["clips"] else None)
        if waiting:
            how = lambda c: "match" if job.data["stages"][c].get("waits") == "waiting_match" else "beats"
            job.data["waiting"] = {"status": first, "code": "E_MATCH_PENDING" if first == "waiting_match" else "E_BEATS_PENDING",
                                   "message": "%d videos wait for the owner's beats ok or match ok" % len(waiting),
                                   "next": ["af %s %s   (then the owner: af %s %s --approve; af run --job %s)" % (how(c), c, how(c), c, c) for c in waiting]}
        else:
            job.data.pop("waiting", None)
        if failed:
            job.data["error"] = {"code": "E_JOB", "message": "%d of %d videos failed" % (failed, len(vids)),
                                 "fix": "af job <child id>   (each child's log)"}
        job.save()
    return job
