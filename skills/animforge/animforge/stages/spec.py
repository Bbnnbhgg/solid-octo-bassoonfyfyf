"""spec: Jobs\\<id>\\spec.json for the key-pose animator (animforge\\keypose): template key poses AT the detected moments.

The video gives the timing (timing.json); without a match the poses come from stages\\templates.py. The spec's "note" says so and names
what to pose. A video job's spec waits for the owner's approved beat sheet (stages\\beats.py): its beat boundaries (wind-up
start and end, hit, recovery end; emote onset, peak, settle) replace the raw moments, and its beats go into spec.json "beats". With
The owner's match ok (stages\\match.py) a one-shot's key poses are the video's own, matched limb by limb, instead of the template's. A text
job uses the template's own timing, stretched by words like quick / slow.
A spec.json someone edited by hand is kept: a re-run writes spec.auto.json next to it and builds the edited one
(delete spec.json to get a fresh template spec).
"""
import hashlib
import os

from ..core import clip as C, paths
from ..core.errors import AFError
from . import beats as B, match as MT, stage, templates as T

DEFAULT_STYLE = {"combat": "roblox-combat", "tool": "roblox-combat"}


def kit_rel(p):
    """a path relative to the the AnimForge folder folder (what spec references use), else absolute; forward slashes"""
    p = os.path.abspath(p)
    try:
        r = os.path.relpath(p, paths.KIT)
    except ValueError:
        r = p
    return (p if r.startswith("..") else r).replace("\\", "/")


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()[:8]


def choose(job):
    """(template name, kind, why)"""
    kind = job.data.get("type") or "combat"
    text = job.inp.get("text") or ""
    name, why = T.pick(kind, text)
    if name is None:
        raise AFError("E_BAD_INPUT", "type pet: " + why, cause="the timing (timing.json, timing.png) is done; there is no pet animator yet",
                      fix="af job %s   (the timing)   or   af run <video> --type emote   (to pose a person instead)" % job.id)
    if kind == "combat" and name == "slash" and not job.data.get("prop") and not set(T.words(text)) & {"slash", "sword", "blade", "katana", "cut"}:
        name, why = "punch", "combat without a prop: fists"
    elif kind == "combat" and name == "slash":
        why = "combat with a prop" if job.data.get("prop") else why
    return name, kind, why


def _style(job, kind, matched):
    """the style the job names. Else matched poses keep the video's own timing, and a template gets its kind's (heavy when the words say so)"""
    if job.data.get("style") or matched:
        return job.data.get("style") or "realistic"
    if kind in DEFAULT_STYLE and set(T.words(job.inp.get("text") or "")) & set(T.HEAVY):
        return "heavy"
    return DEFAULT_STYLE.get(kind, "realistic")


def moments_from_timing(kind, tm, frames, fps, strike=3):
    """timing.json moments -> the template's anchors (clip frames), kept in order with room between them; the strike keeps the
    template's length (3 frames at 30 fps, ending at the detected hit): the video's fast stretch also holds the weapon trail"""
    m, g = tm["moments"], fps / 30.0
    if kind in ("combat", "tool"):
        hit = float(min(max(m["hit"]["frame"], 3 * g), frames))
        ss = float(min(max(m["strike"]["frames"][0], hit - strike * g), hit - 2 * g))
        ws = float(min(m["windup_start"]["frame"], ss - 5 * g))      # room for the template's raise and cock (7 frames in SwordSlash)
        rec = float(min(max(m["recovery_end"]["frame"], hit + 4 * g), frames))
        return {"start": 0.0, "windup_start": max(0.0, ws), "strike_start": max(1.0, ss), "hit": hit, "recovery_end": rec, "end": frames}
    on = float(m["start"]["frame"])
    pk = float(max(m["peak"]["frame"], on + 3 * g))
    st = float(min(max(m["end"]["frame"], pk + 6 * g), frames))
    return {"start": 0.0, "onset": on, "peak": min(pk, frames - 1), "settle": st, "end": frames}


def _note(tpl_name, tpl, job, M, fps, tm=None, extra=""):
    if tm is not None:
        prep = job.results["prep"]
        main = {"combat": "hit", "tool": "hit", "emote": "peak"}.get(tpl["type"])
        when = ("timing from %s frames %d-%d: %s (confidence %.2f, see timing.png)" % (
            prep["video"], prep["start"], prep["end"], job.results["timing"].get("summary", ""), tm.get("confidence") or 0))
        if main and main in M:
            when += "; the %s key sits at clip frame %g = video frame %d" % (main, M[main], prep["start"] + int(round(M[main])))
    else:
        when = "timing: the template's own (text prompt, %s), not from a video" % extra
    src = "NOT taken from the video" if tm is not None else "text to motion is template-based for now"
    return ("TEMPLATE POSES, made by af run (job %s). The '%s' key poses are a neutral template (animforge/stages/templates.py), %s: "
            "a person or AI must pose them. %s. To pose: %s. Compare with the %s on the sheet (af sheet), then af key on this file." % (
                job.id, tpl_name, src, when, tpl["edit"], "reference row" if tm is not None else "move you want"))


def _matched_note(job, m):
    return ("MATCHED POSES, made by af run (job %s): the key poses are the reference video's own, solved limb by limb from its key frames and "
            "approved by the owner (match ok %s, sheet %s). Clean them up (feet, elbows, knees, the body's travel); never change a pose to pass a gate. "
            "Then af key on this file." % (job.id, m.get("approved"), m.get("sheet")))


def build_spec(job):
    name, kind, why = choose(job)
    tpl = T.live(T.TEMPLATES[name])
    cid = job.target()
    text = job.inp.get("text") or ""
    video = job.kind() == "video"
    fps = float(job.results["prep"]["fps"]) if video else 30.0
    fps = int(round(fps)) if abs(fps - round(fps)) < 0.01 else round(fps, 3)
    tm, extra, factor, bs, mt = None, "", 1.0, None, None
    if video:
        tm = C.read_json(os.path.join(job.dir, "timing.json"))
        if tm is None:
            raise AFError("E_JOB", "no timing.json in %s" % paths.rel(job.dir), fix="af run --job %s" % job.id)
        bs = B.approved(job.dir)                                     # the owner's approved beat sheet: its frames win over the raw moments
        mt = MT.approved(job)                                        # and their approved match: the video's own poses win over a template's
    else:
        factor = T.speed(text)
        extra = "length x%.2f from the words" % factor
    matched = mt is not None and kind != "locomotion" and mt["rig"] == "R6"     # the key poses are the video's own: so is their timing
    spec = {"id": cid, "name": cid.split("/")[-1], "type": kind, "fps": fps, "frames": None, "loop": False,
            "priority": tpl["priority"], "rigs": list(job.data.get("rigs") or ["R6", "R15"]), "prop": job.data.get("prop"),
            "style": _style(job, kind, matched),
            "sliders": dict(job.data.get("sliders") or {}), "tags": sorted(set(tpl["tags"] + ["af-run"]))}
    todo = []
    if kind == "locomotion":
        per = None
        if tm is not None:
            per = (tm["moments"].get("period") or {}).get("frames")
            if not per or not 12 * fps / 30 <= per <= 60 * fps / 30:
                todo.append("no clear cycle in the video (period %s): the template's own %d frames are used" % (per, tpl["frames"]))
                per = None
        g, gwhy = T.gait(text, per, fps)
        keys, rig, gs, P, f = T.banded(tpl, g, per, fps)
        spec.update(frames=P, loop=True, ground_speed=gs, keys=keys, rig=rig, appeal_kind=g)
        spec.update(tpl.get("spec") or {})
        M = {"period": P, "gait": g}
        todo.append("a %s (%s), made for its speed band: %g studs/s at %d frames a cycle (%.1f steps a second%s); the template's "
                    "stride is scaled x%.2f so the planted foot moves at that speed (docs/RULES.md item 8)" % (
                        g, gwhy, gs, P, 2.0 * fps / P, ", the video's period" if per and abs(per - P) < 0.5 else
                        (", not the video's %g frames: outside the %s cadence" % (per, g) if per else ""), f))
        band = T.GAITS[g]["speed"]
        if gs < band - 0.01:
            todo.append("the walk template's stride stretches only x%.2f with clean legs, so this %s is made for %.1f studs/s, not the "
                        "band's %g: a %s needs its own longer, airborne stride (there is no %s template yet); the appeal gate's speed "
                        "row shows the gap" % (T.MAX_STRIDE, g, gs, band, g, g))
        if g == "walk" and "R6" in spec["rigs"]:
            todo.append("R6 has no knees: at the walk band's stride a planted R6 leg swings past the 35 deg hip limit or its foot "
                        "slides (the limits and feet gates show it). Keep the speed and report the conflict to the owner")
        if g in ("jog", "run"):
            todo.append("a %s needs a flight on every step (both soles 0.15+ studs up%s): the walk template has none, so pose the "
                        "passing keys airborne (hips up, both feet up) and check the appeal gate's flight row" % (
                            g, ", 1 frame or more" if g == "jog" else ", 2 frames or more"))
    else:
        if tm is not None:
            frames = int(job.results["prep"]["frames"])
            M = moments_from_timing(kind, tm, float(frames), float(fps), tpl.get("strike", 3))
            if bs:
                M, used, kept = B.anchors(kind, M, bs)
                todo.append("the key frames follow the owner's approved beats: %s%s" % (", ".join("%s %g" % kv for kv in used.items()) or "none mapped",
                            "; kept the timing's %s (the beat's frame would put the keys out of order)" % ", ".join(kept) if kept else ""))
        else:
            M, frames = T.default_moments(tpl, factor)
            frames = int(round(frames))
            M["end"] = float(frames)
            if "strike_start" in M:                                   # slower or faster, the strike stays 2-3 frames
                M["strike_start"] = M["hit"] - max(2.0, min(float(tpl.get("strike", 3)), M["hit"] - M["strike_start"]))
        if matched:
            keys, rig, left = MT.keys(mt, kind, M, frames)
            todo += left
            if spec["style"] != "realistic":
                todo.append("the style %s pushes the poses and retimes the strike; \"realistic\" keeps the video's" % spec["style"])
        else:
            keys, rig = T.place(tpl, M, frames)
        spec.update(frames=frames, keys=keys, rig=rig)
    if mt is not None:
        spec["match"] = {"file": kit_rel(os.path.join(paths.clip_dir(cid), "match.json")), "approved_by": mt.get("approved_by"), "approved": mt.get("approved")}
    spec["note"] = _matched_note(job, mt) if matched else _note(name, tpl, job, M, fps, tm, extra)
    if video:
        prep, tr = job.results["prep"], C.read_json(os.path.join(job.dir, "track.json"), {}) or {}
        spec["reference"] = {"video": kit_rel(job.video()), "frames_dir": kit_rel(os.path.join(job.dir, "frames")),
                             "start": prep["start"], "fps": fps, "crop": tr.get("crop")}
        spec["attributes"] = {"RefStart": prep["start"], "RefEnd": prep["end"]}
    if bs:
        spec["beats"] = bs["beats"]
        spec["beat_sheet"] = {"file": kit_rel(os.path.join(job.dir, "beats.json")), "approved_by": bs.get("approved_by"),
                              "approved": bs.get("approved"), "owner_description": bs.get("owner_description")}
        spec["note"] += " The key frames follow the owner's approved beat sheet (beat_sheet): pose every beat as \"beats\" describes it%s." % (
            "; the owner's own description wins: " + bs["owner_description"] if bs.get("owner_description") else "")
    if matched:                                                  # the video's own move: no template, and no Gold clip in its place
        return spec, {"template": "match", "why": "the owner's match ok", "moments": M, "todo": todo, "gold": None, "matched": True}
    if mt is not None:
        todo.append("the video's poses are matched (%s): pose from them, af match %s --keys" % (mt.get("sheet"), cid))
    todo.insert(0, "every key pose is the '%s' template: %s" % (name, tpl["edit"]))
    from ..library import gold as GL
    gp = GL.plan_for(spec, kind, M)
    if gp:                                                       # a Gold clip of this type and prop: the owner's poses beat a template
        spec["gold"] = gp
        todo.insert(0, "built from the owner's Gold clip %s v%s (their poses exactly), retimed to this video's beats %s; delete \"gold\" "
                       "from spec.json to pose from the '%s' template instead" % (gp["clip"], gp["version"], gp["map"], name))
    return spec, {"template": name, "why": why, "moments": M, "todo": todo, "gold": gp}


def check(job, res, out):
    d = C.read_json(os.path.join(job.dir, "spec.json"))
    return [] if d and d.get("keys") and d.get("frames") else ["spec.json missing or without keys / frames"]


@stage("spec", inputs=("timing", "beats", "match", "type", "text", "prop", "style", "rigs", "sliders", "target"), outputs=("spec.json",), cache=False, check=check,
       what="key poses at the beats -> Jobs\\<id>\\spec.json (the matched ones, else templates: the note says what to pose)")
def run(job, out, s):
    spec, info = build_spec(job)
    path, auto = os.path.join(job.dir, "spec.json"), os.path.join(job.dir, "spec.auto.json")
    edited = os.path.exists(path) and job.data.get("spec_sha") and sha(path) != job.data["spec_sha"]
    if edited:
        C.write_json(auto, spec)
        job.log("spec.json was edited by hand: kept (the new template spec is spec.auto.json; delete spec.json to use it)", "spec", "warn")
        spec = C.read_json(path)
    else:
        C.write_json(path, spec)
        job.data["spec_sha"] = sha(path)
        job.save()
    n = len(spec.get("keys") or [])
    summ = "%s, %d keys, %s frames at %s fps%s%s" % ("the video's matched poses" if info.get("matched") else info["template"] + " template", n, spec.get("frames"), spec.get("fps"),
                                                               " (loop)" if spec.get("loop") else "", ", hand-edited spec kept" if edited else "")
    return {"spec": paths.rel(path), "id": spec["id"], "template": info["template"], "why": info["why"], "moments": info["moments"],
            "frames": spec.get("frames"), "fps": spec.get("fps"), "keys": n, "edited": bool(edited), "matched": bool(info.get("matched")),
            "todo": info["todo"], "summary": summ}

