"""af run / jobs / job: a video or a text prompt in -> timing, a key-pose spec and a first build (animforge\\stages).

    af run <video> [--text "..."] [--rig R6|R15|both] [--type combat|tool|locomotion|emote] [--prop Sword]
           [--style roblox-combat] [--pack P --name N | --clip <id>] [--start s --end s] [--click x,y@frame]
    af run --text "a quick sword slash" [--type ...]    text to motion: template poses at the template's timing (no video stages)
    af run --job <id>                                   run (or re-run) a job the web UI or an earlier af run wrote
    af run <video> --description "..."                  the owner's own words for the move: the beat sheet keeps them and they win
    af jobs                                             the latest jobs
    af job <id>                                         a job's stages, report and log tail

af run never fits poses to the video (noisy nonsense on blocky characters): the video gives WHEN (timing.json), the key poses are
templates (stages\\templates.py) that a person or AI then poses. Every stage is cached by its inputs, so a re-run is quick.
A video job pauses after timing (status waiting_beats) until the owner approves its beat sheet: af beats <id>, then af run --job <id>; and
again (waiting_match) until the owner approves the match of its key frames: af match <id>, then af run --job <id>.
"""
import os
import re
import time

from ..core import clip as C, jlog, paths
from ..core.errors import AFError
from ..stages import WAITING
from . import table

TYPES = ("combat", "tool", "locomotion", "emote")
SEG = re.compile(r"^[A-Za-z0-9][\w-]{0,59}$")


def _video(p):
    for cand in (p, os.path.join(paths.AF, p), os.path.join(paths.KIT, p)):
        if os.path.isfile(cand):
            a = os.path.abspath(cand)
            r = os.path.relpath(a, paths.KIT) if os.path.splitdrive(a)[0].lower() == os.path.splitdrive(paths.KIT)[0].lower() else ".."
            return a, (a if r.startswith("..") else r.replace("\\", "/"))
    raise AFError("E_NO_SOURCE", "no video '%s'" % p, fix="af run <video>.mp4 --start <s> --end <s>   (from the folder you are in, or a full path)")


def _click(s):
    m = re.match(r"^\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*(?:@\s*([\d.]+)\s*(s?)\s*)?$", s or "")
    if not m:
        raise AFError("E_BAD_INPUT", "--click takes x,y@frame (video pixels, source frame number) or x,y@12.5s",
                      fix="af run <video> --click 276,200@5181")
    out = {"track_point": [float(m.group(1)), float(m.group(2))]}
    if m.group(3):
        if m.group(4):
            out["track_time"] = float(m.group(3))
        else:
            out["track_frame"] = int(float(m.group(3)))
    return out


def _prop(name):
    if not name:
        return None
    n = os.path.splitext(os.path.basename(name))[0]
    have = {os.path.splitext(f)[0].lower(): os.path.splitext(f)[0] for f in os.listdir(paths.PROPS) if f.endswith(".json")}
    if n.lower() not in have:
        raise AFError("E_BAD_INPUT", "no prop '%s' in AnimForge\\props" % n, fix="af run ... --prop %s   (props: %s)" % (
            sorted(have.values())[0] if have else "Sword", ", ".join(sorted(have.values()))))
    return "props/%s.json" % have[n.lower()]


def _target(a, stem):
    from ..library import store
    from .make import _locked
    if a.clip:
        if a.pack or a.name:
            raise AFError("E_BAD_INPUT", "--clip adds a version to an existing clip; --pack/--name make a new one: not both",
                          fix="af run <video> --clip %s   or   --pack <P> --name <N>" % a.clip)
        cid = store.resolve(a.clip)
        _locked(cid)
        return cid
    pack = (a.pack or "Jobs").strip("/\\").replace("\\", "/")
    name = a.name or re.sub(r"\W+", "_", stem).strip("_")[:40] or "Job"
    for seg in pack.split("/") + [name]:
        if not SEG.match(seg):
            raise AFError("E_BAD_INPUT", "'%s' is not a clip name (letters, digits, _ and -)" % seg, fix="af run ... --pack Test --name JobBlade")
    cid = "%s/%s" % (pack, name)
    if C.exists(cid):
        _locked(cid)
        m = C.manifest(cid) or {}
        if not any("af run job" in (v.get("note") or "") for v in m.get("versions", [])):
            raise AFError("E_BAD_INPUT", "%s already exists and was not made by af run" % cid, clip=cid,
                          cause="--pack/--name make a new clip", fix="af run ... --clip %s   (adds a version to it)" % cid)
    return cid


def _new_id(hint):
    slug = re.sub(r"[^a-z0-9]+", "-", str(hint or "job").lower()).strip("-")[:24] or "job"
    base = time.strftime("%Y%m%d-%H%M%S") + "-" + slug
    jid, i = base, 1
    while os.path.exists(os.path.join(paths.JOBS, jid)):
        i += 1
        jid = "%s-%d" % (base, i)
    return jid


def create(a):
    """the command line -> Jobs\\<id>\\job.json (the same fields the web UI writes, plus "target" and "by": "cli")"""
    from ..keypose.styles import STYLES
    from ..stages import templates as T
    text = (a.text or "").strip() or None
    if not (a.video or text):
        raise AFError("E_BAD_INPUT", "af run needs a video, a text prompt or a job id",
                      fix='af run example\\sword_slash.mp4 --start 172.4 --end 173.4   or   af run --text "a quick sword slash"')
    notes = []
    inp = {"video": None, "text": text, "trim": None, "track_point": None}
    if a.video:
        absv, inp["video"] = _video(a.video)
        if a.start is not None or a.end is not None:
            t0, t1 = float(a.start or 0.0), (float(a.end) if a.end is not None else None)
            if t0 < 0 or (t1 is not None and t1 <= t0):
                raise AFError("E_BAD_INPUT", "--end must be after --start (seconds)", fix="af run <video> --start 172.4 --end 173.4")
            if t1 is not None and t1 - t0 > 20:
                raise AFError("E_BAD_INPUT", "the trim is %.1f s; a job takes at most 20 s (one move or one cycle)" % (t1 - t0),
                              fix="af run <video> --start %.1f --end %.1f" % (t0, t0 + 2))
            inp["trim"] = [t0, t1]
        if a.click:
            inp.update(_click(a.click))
        stem = a.name or os.path.splitext(os.path.basename(absv))[0]
    else:
        if a.start is not None or a.end is not None or a.click:
            raise AFError("E_BAD_INPUT", "--start, --end and --click need a video", fix='af run <video> ...   or   af run --text "..."')
        stem = a.name or "_".join(T.words(text)[:4]) or "text"
    kind = a.type
    if not kind:
        if text and not a.video:
            kind, why = T.guess_type(text)
            notes.append("type %s (%s)" % (kind, why))
        else:
            kind = "combat"
            notes.append("type combat (the default: give --type for a walk, an emote or a tool)")
    if kind == "pet" and not a.video:
        raise AFError("E_BAD_INPUT", "text to motion has no pet templates (the key-pose animator has R6 and R15 only)",
                      fix='af run --text "%s" --type emote' % text)
    prop = _prop(a.prop)
    if prop is None and text:
        have = [os.path.splitext(f)[0] for f in os.listdir(paths.PROPS) if f.endswith(".json")]
        guess = T.prop_from_words(text, have)
        if guess and kind in ("combat", "tool"):
            prop = "props/%s.json" % guess
            notes.append("prop %s (from the words; --prop to change)" % guess)
    style = a.style
    if not style and not a.video:                                # (a video's: the spec stage, once its poses are matched or not)
        style = "roblox-combat" if kind in ("combat", "tool") else "realistic"
        if kind in ("combat", "tool") and set(T.words(text)) & set(T.HEAVY):
            style = "heavy"
            notes.append("style heavy (from the words; --style to change)")
    if style and style not in STYLES:
        raise AFError("E_BAD_INPUT", "no style '%s'" % style, fix="af run ... --style roblox-combat   (styles: %s)" % ", ".join(STYLES))
    cid = _target(a, stem)
    rigs = ["R6", "R15"] if a.rig in (None, "both") else [a.rig]
    jid = _new_id(a.name or stem)
    job = {"id": jid, "created": C.now(), "input": inp, "rigs": rigs, "type": kind, "prop": prop, "style": style,
           "sliders": {}, "status": "queued", "stages": {}, "target": {"clip": cid}, "by": "cli"}
    if a.name:
        job["name"] = a.name
    if (a.description or "").strip():
        job["description"] = a.description.strip()
    os.makedirs(os.path.join(paths.JOBS, jid))
    C.write_json(os.path.join(paths.JOBS, jid, "job.json"), job)
    return jid, notes


def _stage_rows(data):
    rows = []
    for n, s in (data.get("stages") or {}).items():
        rows.append({"stage": n, "state": s.get("state") or s.get("status") or "", "seconds": "%.1f" % s["seconds"] if s.get("seconds") is not None else "",
                     "": ("(cached) " if s.get("cached") else "") + (s.get("summary") or s.get("error") or s.get("clip") or "")})
    return rows


def _result(jid, notes=()):
    d = C.read_json(os.path.join(paths.JOBS, jid, "job.json"), {}) or {}
    rep = C.read_json(os.path.join(paths.JOBS, jid, "report.json"), {}) or {}
    secs = sum(float(s.get("seconds") or 0) for s in (d.get("stages") or {}).values())
    text = ["job %s: %s in %.1f s   (%s)" % (jid, d.get("status"), secs, paths.rel(os.path.join(paths.JOBS, jid, "report.json")))]
    text += ["  " + ln for ln in table(_stage_rows(d), ["stage", "state", "seconds", ""])]
    text += ["note: " + n for n in notes]
    if (rep.get("clip") or {}).get("clip"):
        c = rep["clip"]
        text.append("clip: %s v%s   gates %s   sheet: %s" % (c["clip"], c["version"], "ok" if c.get("gates_ok") else "FAIL", c.get("sheet")))
    if rep.get("timing"):
        text.append("timing: %s   (look at %s)" % (rep["timing"].get("summary"), paths.rel(os.path.join(paths.JOBS, jid, "timing.png"))))
    if rep.get("beats"):
        b = rep["beats"]
        text.append("beats: %s, %s beats%s   (%s, %s)" % (b.get("status"), b.get("beats"), ", %d fields TO DESCRIBE" % b["pending"] if b.get("pending") else "",
                                                    b.get("md"), b.get("image")))
    if rep.get("match"):
        k = rep["match"]
        text.append("match: %s, %s key frames   (%s)" % (k.get("status"), k.get("frames"), k.get("sheet") or k.get("file")))
    if d.get("status") in WAITING:
        text.append("WAITING: %s" % ((d.get("waiting") or {}).get("message") or "posing waits for the owner's " + WAITING[d["status"]]))
    if rep.get("kind") == "text":
        text.append("text to motion is template-based for now: the template's own timing and poses, nothing is generated")
    for t in rep.get("to_pose") or []:
        text.append("to pose: " + t)
    out = {"ok": d.get("status") == "done" or d.get("status") in WAITING, "job": jid, "status": d.get("status"), "clip": d.get("clip"), "version": d.get("version"),
           "beats": rep.get("beats"), "match": rep.get("match"), "waiting": d.get("waiting"),
           "report": paths.rel(os.path.join(paths.JOBS, jid, "report.json")), "stages": d.get("stages"), "timing": rep.get("timing"),
           "spec": rep.get("spec"), "build": rep.get("clip"), "to_pose": rep.get("to_pose"), "children": d.get("children"),
           "text": text, "next": rep.get("next") or d.get("next") or ["af job %s" % jid]}
    return out


def cmd_run(a):
    from ..stages import pipeline
    notes = []
    if a.job:
        if a.video or a.text:
            raise AFError("E_BAD_INPUT", "--job runs an existing job: no video or text with it", fix="af run --job %s" % a.job)
        jid = a.job
        pipeline.Job(jid, echo=False)                    # a teaching error for an unknown id
        if a.description:
            raise AFError("E_BAD_INPUT", "--description goes with a new job; a job's beat sheet takes the owner's words directly",
                          fix='af beats %s --set owner_description "..."' % jid)
    else:
        jid, notes = create(a)
    job = pipeline.Job(jid, echo=False)
    if bool(job.data.get("spec_only")) != a.spec_only:
        job.data["spec_only"] = a.spec_only
        job.save()
    pipeline.run_job(jid, echo=True)
    return _result(jid, notes)


def cmd_jobs(a):
    from ..stages import pipeline
    rows = pipeline.recent(a.n)
    for r in rows:
        r["clip"] = ", ".join(r["clip"]) if isinstance(r["clip"], list) else r["clip"]
    text = table(rows, ["id", "status", "stage", "type", "input", "clip"]) if rows else ["no jobs yet"]
    return {"jobs": rows, "text": text, "next": ["af job %s" % rows[0]["id"]] if rows else ['af run --text "a quick sword slash"']}


def cmd_job(a):
    from ..stages import pipeline
    job = pipeline.Job(a.id, echo=False)
    d, logs = job.data, jlog.read(job.log_path, a.tail)
    out = _result(a.id)
    out["ok"] = True
    out["log"] = [{k: e.get(k) for k in ("t", "stage", "level", "msg")} for e in logs]
    out["text"][0] = "job %s: %s%s   (%s, %s)" % (a.id, d.get("status"), (" at " + d["stage"]) if d.get("stage") else "",
                                                 "batch" if d.get("batch") else job.kind(), d.get("type"))
    out["text"].append("log (%s):" % paths.rel(job.log_path))
    out["text"] += ["  %s %-7s %s%s" % (time.strftime("%H:%M:%S", time.localtime(float(e.get("t") or 0))), e.get("stage", ""),
                                        "" if e.get("level") in (None, "info") else e["level"].upper() + " ", e.get("msg", "")) for e in logs]
    return out


def register(sub):
    s = sub.add_parser("run", help="video or text -> timing, a key-pose spec and a first build (af run --job <id> runs a saved job)",
                       description="The video gives the timing; the key poses are templates a person or AI then poses.")
    s.add_argument("video", nargs="?", help="a video file (relative to this folder, or absolute)")
    s.add_argument("--job", help="run (or re-run) the job Jobs\\<id>\\job.json, e.g. one the web UI wrote")
    s.add_argument("--text", help='what the animation does, e.g. "a quick sword slash" (alone: text to motion, template-based)')
    s.add_argument("--rig", choices=["R6", "R15", "both"], default="both")
    s.add_argument("--type", choices=TYPES, help="default: combat for a video, guessed from the words for text")
    s.add_argument("--prop", help="a prop in AnimForge\\props, e.g. Sword")
    s.add_argument("--style", help="realistic, roblox-combat, anime, heavy, cartoon, zombie (default: a matched video keeps its own timing and "
                                   "poses; template poses of combat and tools: roblox-combat)")
    s.add_argument("--pack", help="the new clip's pack (default Jobs)")
    s.add_argument("--name", help="the new clip's name")
    s.add_argument("--clip", help="add a version to this existing clip instead (never a KEEP clip)")
    s.add_argument("--start", type=float, help="trim start, seconds")
    s.add_argument("--end", type=float, help="trim end, seconds (a job takes at most 20 s)")
    s.add_argument("--click", help="the character: x,y@frame in video pixels and source frame (or x,y@12.5s); default: the "
                                   "largest moving region")
    s.add_argument("--description", help="the owner's own description of the move: kept in the beat sheet, it wins over the drafted beats")
    s.add_argument("--spec-only", action="store_true", help="stop when spec.json is written: no first build (you clean the spec up anyway)")
    s.set_defaults(run=cmd_run)
    s = sub.add_parser("jobs", help="the latest jobs (af run and the web UI)")
    s.add_argument("-n", type=int, default=20)
    s.set_defaults(run=cmd_jobs)
    s = sub.add_parser("job", help="one job: stage states, report, log tail")
    s.add_argument("id")
    s.add_argument("--tail", type=int, default=15)
    s.set_defaults(run=cmd_job)
