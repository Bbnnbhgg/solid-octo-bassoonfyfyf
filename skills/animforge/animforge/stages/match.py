"""match: the stage between the beats and the spec of a video job (the model: animforge\\match\\, the command: af match).

    match   the approved beats -> Library\\<pack>\\<clip>\\match.json with the key frames to match. Its marks, its solving and its sheet are
            `af match` (an AI reads the corners off the picture). The stage PAUSES the job (status waiting_match) until the owner approves the
            sheet ("match ok": af match <clip> --approve) or says the video shows no blocky character (--skip "why"); then
            `af run --job <id>` continues.
A match that is for another stretch of video pauses the job too: it is never thrown away. Also here: keys(), the matched poses as the
spec's key poses (one-shot clips of an R6 video; a cycle keeps its speed-band template and is posed by hand from the match).
"""
import os

from ..core import clip as C, paths
from ..match import run as R, store as ST
from . import beats as B, beatsheet as BS, stage
from .pipeline import Job


def _same(m, ref):
    return not m.get("reference") or BS.ref_key(m["reference"]) == BS.ref_key(ref)


def wait_info(jid, cid, m, why=None):
    return {"status": "waiting_match", "code": "E_MATCH_PENDING", "message": why or ST.wait_message(cid, m), "file": paths.rel(os.path.join(ST.folder(cid), ST.NAME)),
            "next": ST.next_steps(cid, m) + ["(the owner) af match %s --approve   (their \"match ok\")   or   --skip \"why\"   (no blocky character in the video)" % cid,
                                             "af run --job %s   (continues: spec, build, report)" % jid]}


def paused(cid):
    """the jobs of this clip that wait for its match"""
    out = []
    for d in sorted(os.listdir(paths.JOBS)) if os.path.isdir(paths.JOBS) else []:
        j = C.read_json(os.path.join(paths.JOBS, d, "job.json")) or {}
        if j.get("status") == "waiting_match" and Job(d, echo=False).target() == cid:
            out.append(d)
    return out


def approved(job):
    """the job's match with the owner's match ok, else None (skipped, or a text job)"""
    m = ST.load(job.target())
    return m if m and m["status"] == "approved" else None


def check(job, res, out):
    return [] if ST.load(job.target()) else ["no match.json"]


@stage("match", inputs=("beats", "target"), outputs=(), cache=False, check=check, version=1,
       what="the video's key frames to match limb by limb (af match); posing waits for the owner's \"match ok\"")
def run(job, out, s):
    from ..cli import make
    cid, bs, why = job.target(), B.approved(job.dir), None
    make._locked(cid)                                                          # E_KEEP_LOCKED for a KEEP clip, before any work
    os.makedirs(ST.folder(cid), exist_ok=True)
    with ST.lock(cid):
        m = ST.load(cid)
        if m is not None and not _same(m, bs["reference"]):
            if m["status"] in ("approved", "skipped") or any(F.get("marks") for F in m["frames"].values()):
                r = m["reference"]
                why = "the match of %s is for %s frames %s-%s, this job uses %s-%s: give the job another clip name, or (the owner) af match %s --reopen and delete %s" % (
                    cid, os.path.basename(r["video"]), r["start"], r["end"], bs["reference"]["start"], bs["reference"]["end"], cid,
                    paths.rel(os.path.join(ST.folder(cid), ST.NAME)))
            else:
                m = None
        if m is None:
            m = R.begin(cid, bs, prop=job.data.get("prop"), by="af run")
            ST.save(m)
            job.log("match started: %d key frames from the beats" % len(m["frames"]), "match")
    res = {"file": paths.rel(os.path.join(ST.folder(cid), ST.NAME)), "status": m["status"], "frames": len(m["frames"]), "sheet": m.get("sheet"),
           "approved_by": m.get("approved_by"), "approved": m.get("approved"), "skipped": m.get("skipped")}
    if why or m["status"] not in ("approved", "skipped"):
        res["wait"] = wait_info(job.id, cid, m, why)
        res["summary"] = "%d key frames, %s: waiting for the owner's match ok" % (len(m["frames"]), m["status"])
    elif m["status"] == "skipped":
        res["summary"] = "skipped by the owner: %s" % m["skipped"]
    else:
        res["summary"] = "%d key frames, match ok by %s %s" % (len(m["frames"]), m.get("approved_by"), m.get("approved"))
    return res


# ------------------------------------------------------------------------------------------------ the spec's key poses
def keys(m, kind, moments, frames):
    """the matched poses -> (spec keys, per-rig overrides, what is left to do by hand)"""
    P = [p for p in R.pose_keys(m) if p["f"] <= frames]
    tags = {}
    if kind in ("combat", "tool"):                                             # the coil's top and the hit, on their matched frames
        near = lambda f, a: min((p["f"] for p in P if abs(p["f"] - f) <= 1.5 and a <= p["f"]), key=lambda k: abs(k - f), default=None)
        w = near(moments["strike_start"], 0)
        h = near(moments["hit"], 0 if w is None else w + 1)
        tags = {f: t for f, t in ((w, "windup"), (h, "hit")) if f is not None}
    out, rig = [], {}
    if P and P[0]["f"] > 0:
        out.append({"f": 0, "name": "start", "tags": ["key"], "pose": P[0]["pose"]})
        rig.update({r: {"keys": {"0": o}} for r, o in P[0]["rig"].items()})
    for p in P:
        out.append({"f": p["f"], "name": p["beat"] or "key", "tags": [tags.get(p["f"], "key")], "pose": p["pose"]})
        for r, o in p["rig"].items():
            rig.setdefault(r, {"keys": {}})["keys"]["%g" % p["f"]] = o
    if P and frames - P[-1]["f"] >= 1:
        out.append({"f": float(frames), "name": "end_hold", "tags": ["key"], "like": "f:%g" % P[-1]["f"]})
    hidden = ["%d (%s)" % (p["f"], ", ".join(p["guess"])) for p in P if p["guess"]]
    todo = ["the key poses are the video's own (the owner's match ok %s): clean them up, never change a pose to pass a gate. The body stands still in them, "
            "because one camera can't tell a step from a camera move: plant the feet where the video's feet stay (feet at / lock) and let the body "
            "travel over them" % m.get("approved")]
    if hidden:
        todo.append("hidden or barely visible limbs are guesses in frames %s" % "; ".join(hidden))
    weak = ["%d (%s)" % (p["f"], ", ".join("%s +-%.0f deg" % t for t in sorted(p["weak"].items()))) for p in P if p.get("weak")]
    if weak:
        todo.append("only roughly known: %s" % "; ".join(weak))
    out_of = [k for k in ST.keys(m) if k <= frames and isinstance((m["solved"].get(str(k)) or {}).get("prop"), list)]
    if out_of:
        todo.append("the prop is out of the hand in frames %s (af match %s --sheet shows where): write its flight (docs/SPEC.md)" % (
            ", ".join(map(str, out_of)), m["clip"]))
    if "R15" in rig:
        todo.append("R15 takes the poses with straight arms and legs: bend its elbows and knees where the move does")
    miss = [n for n, t in (("wind-up's top", "windup"), ("hit", "hit")) if kind in ("combat", "tool") and t not in tags.values()]
    if miss:
        todo.append("no matched frame sits on the %s: tag it yourself" % " and the ".join(miss))
    return out, rig, todo
