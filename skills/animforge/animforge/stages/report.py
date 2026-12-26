"""report: Jobs\\<id>\\report.json -- every stage's state, seconds and log, what the video gave (timing), the beat sheet, what the
build made (clip, version, gates, sheet), what a person or AI must still pose, and the next commands. Runs last, also after a failure
and when the job waits (for the owner's beats ok or match ok: then "next" are that check's commands).
"""
import os

from ..core import clip as C, paths
from . import stage

POSE_TODO = ("af run does not pose: every key pose is a template. Look at the sheet (reference row vs the rigs), then edit the key "
             "poses in spec.json (the note in it says which) and rebuild with af key; %s")


def next_commands(job, clip):
    spec = paths.rel(os.path.join(job.dir, "spec.json"))
    out = []
    if clip:
        out.append("af sheet %s" % clip)
    if os.path.exists(os.path.join(job.dir, "spec.json")):
        out.append("edit %s, then: af key %s" % (spec, spec))
    if clip:
        out.append("af review %s" % clip)
    out.append("af job %s" % job.id)
    return out


@stage("report", inputs=(), outputs=("report.json",), cache=False,
       what="report.json: stage states, seconds, log, timing, clip, gates, what to pose, next commands")
def run(job, out, s):
    st = job.data.get("stages") or {}
    R = job.results
    clip = job.data.get("clip")
    rep = {"schema": "animforge.job-report/1", "id": job.id, "status": job.data.get("status"), "kind": job.kind(),
           "created": job.data.get("created"), "finished": C.now(), "log": paths.rel(job.log_path),
           "input": {"video": job.inp.get("video"), "text": job.inp.get("text"), "trim": job.inp.get("trim"),
                     "click": job.value("click")},
           "settings": {k: job.data.get(k) for k in ("type", "rigs", "prop", "style", "sliders")}, "target": job.target(),
           "stages": {n: {k: v.get(k) for k in ("state", "seconds", "cached", "summary", "error", "fix") if v.get(k) is not None}
                      for n, v in st.items()},
           "seconds": round(sum(float(v.get("seconds") or 0) for v in st.values()), 2)}
    if "prep" in R:
        p = R["prep"]
        rep["video"] = {"frames": [p["start"], p["end"]], "fps": p["fps"], "size": p.get("size"), "preview": "preview.png"}
    if "track" in R:
        t = R["track"]
        rep["track"] = {"tracker": t.get("tracker"), "confidence": t.get("confidence"), "crop": t.get("crop"),
                        "sam_seconds": t.get("sam_seconds"), "notes": t.get("notes"), "image": "track.png"}
    if "timing" in R:
        t = R["timing"]
        rep["timing"] = {"summary": t.get("summary"), "confidence": t.get("confidence"), "method": t.get("method"),
                         "moments": t.get("moments"), "plot": "timing.png", "file": "timing.json"}
    if "beats" in R:
        b = R["beats"]
        rep["beats"] = {k: b.get(k) for k in ("file", "md", "image", "status", "beats", "pending", "approved_by", "approved")}
    if "match" in R:
        rep["match"] = {k: R["match"].get(k) for k in ("file", "status", "frames", "sheet", "approved_by", "approved", "skipped")}
    if job.data.get("waiting"):
        rep["waiting"] = job.data["waiting"]
    if "spec" in R:
        sp = R["spec"]
        rep["spec"] = {k: sp.get(k) for k in ("spec", "template", "why", "frames", "fps", "keys", "edited", "moments")}
        rep["to_pose"] = list(sp.get("todo") or []) if sp.get("matched") else [POSE_TODO % ("the timing came from the video, the poses did not" if job.kind() == "video" else
                                       "text to motion is template-based for now: the timing is the template's too")] + list(sp.get("todo") or [])
    if "build" in R:
        b = R["build"]
        rep["clip"] = {k: b.get(k) for k in ("clip", "version", "gates_ok", "fails", "sheet", "reused", "seconds_build")}
    if job.data.get("error"):
        rep["error"] = job.data["error"]
    rep["next"] = list(job.data["waiting"].get("next") or []) if job.data.get("waiting") else next_commands(job, clip)
    C.write_json(os.path.join(job.dir, "report.json"), rep)
    job.data.update(report="report.json", next=rep["next"])
    job.save()
    return {"summary": "report.json (%s)" % rep["status"], "next": rep["next"]}
