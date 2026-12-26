"""build: Jobs\\<id>\\spec.json -> a Library clip version through `af key` (animforge\\cli\\make.py cmd_key, run in-process):
animate both rigs from the key poses, auto-fix, save a new version (a new clip when the id is new), gates, sheet.

A clip graded KEEP is refused with the library's own error (E_KEEP_LOCKED). Re-running a job whose spec did not change adds no
version: the clip's current version already says "(spec <sha>)" in its note.
"""
import argparse
import contextlib
import os
import sys

from ..core import clip as C, paths
from . import stage
from .spec import sha


def _current(cid):
    m = C.manifest(cid) if C.exists(cid) else None
    if not m or not m.get("current"):
        return m, None
    return m, next((v for v in m.get("versions", []) if v["v"] == m["current"]), None)


def check(job, res, out):
    cid = res.get("clip")
    return [] if cid and C.exists(cid) else ["the build made no clip (%s)" % cid]


@stage("build", inputs=("spec",), outputs=(), cache=False, check=check, settings={"rounds": 3, "fix": True},
       what="spec.json -> af key: both rigs animated, auto-fixed, a new Library version, gates, sheet")
def run(job, out, s):
    from ..cli import make
    sp = os.path.join(job.dir, "spec.json")
    spec = C.read_json(sp)
    cid, h = spec["id"], sha(sp)
    make._locked(cid)                                            # E_KEEP_LOCKED for a KEEP clip, before any work
    m, cur = _current(cid)
    sheet = os.path.join(paths.clip_dir(cid), "sheet.png")
    if cur and "(spec %s)" % h in (cur.get("note") or "") and os.path.exists(sheet):
        g = m.get("gates") or {}
        job.log("%s v%s was built from this same spec: no new version" % (cid, cur["v"]), "build")
        res = {"clip": cid, "version": cur["v"], "gates_ok": g.get("ok"), "fails": g.get("fails") or [], "sheet": paths.rel(sheet),
               "reused": True, "next": ["af review %s" % cid]}
    else:
        a = argparse.Namespace(spec=sp, rig=None, style=None, no_fix=not s.get("fix", True), rounds=int(s.get("rounds", 3)),
                               note="af run job %s (spec %s)" % (job.id, h))
        with contextlib.redirect_stdout(sys.stderr):           # stdout stays clean for af run --json
            res = make.cmd_key(a)
        for line in res.get("text") or []:
            job.log(line, "build")
        res = {k: v for k, v in res.items() if k != "text"}
        res["reused"] = False
    job.data.update(clip=res["clip"], version=res["version"])
    job.save()
    fails = res.get("fails") or []
    names = sorted({"%s:%s" % (f.get("rig"), f.get("gate")) if isinstance(f, dict) else str(f) for f in fails})
    res["summary"] = "%s v%s, gates %s%s" % (res["clip"], res["version"], "ok" if res.get("gates_ok") else "FAIL",
                                            (" (%s)" % ", ".join(names[:6])) if names else "")
    return res
