"""af quick: words in -> a finished R6 + R15 clip with its effects and sounds out, in one file for Studio, in seconds (library\\starters.py).

    af quick "a sword slash" [--name Slash1] [--pack Game]         picks the finished move that fits, checks it, makes the video and the Roblox files
    af quick "sword slash" --seconds 0.8                           the whole length; quick / slow / heavy in the words work too
    af quick "sword slash" --video my.mp4 [--start s --end s]      as long from the wind-up to the hit as in the video
    af quick "a blue sword slash" / "an epic fire punch" / "a clean kick" / "a jump without effects"      the words also say what the effects look like; or --fx "ice"
    af quick --list                                                every finished move; --like <name> takes that one
"""
import argparse
import contextlib
import json
import os
import re
import sys
import time

from ..core import clip as C, mode, paths
from ..core.errors import AFError
from ..library import starters as ST, store
from ..library import ready as RD
from . import table


def _video_beats(a, kind):
    """{"start", "hit", "end"} in seconds from the video's motion (stages prep, track, timing), and how sure"""
    from . import jobs
    from ..stages import pipeline
    ns = argparse.Namespace(video=a.video, text=None, start=a.start, end=a.end, click=None, name="quick", type=kind, prop=None, style=None, rig="both",
                            pack="Quick", clip=None, description=None)
    jid, _ = jobs.create(ns)
    with contextlib.redirect_stdout(sys.stderr):
        pipeline.run_job(jid, echo=False)
    tm = C.read_json(os.path.join(paths.JOBS, jid, "timing.json"))
    m, fps = tm["moments"], float(tm["fps"])
    return {"start": m["windup_start"]["frame"] / fps, "hit": m["hit"]["frame"] / fps, "end": m["recovery_end"]["frame"] / fps}, float(tm["confidence"]), jid


def _length(a, s, notes):
    """how many times as long as the starter, from the video, --seconds or the words"""
    b = ST.beats(s["clip"])
    if a.video:
        if b["hit"] is None:
            raise AFError("E_BAD_INPUT", "%s has no hit to line up with a video" % s["name"], fix="af quick \"%s\" --seconds <length>" % (a.words or s["title"]))
        v, sure, jid = _video_beats(a, s["kind"] if s["kind"] in ("combat", "tool") else "combat")
        want = max(0.05, v["hit"] - v["start"]) / b["hit"]
        notes.append("timing from the video: %.2f s from the start of the wind-up to the hit (sure: %.0f%%; look at Jobs/%s/timing.png)" % (v["hit"] - v["start"], 100 * sure, jid))
    elif a.seconds:
        want = a.seconds / b["length"]
    else:
        w = set(re.findall(r"[a-z]+", (a.words or "").lower()))
        want = 0.8 if w & {"quick", "fast", "snappy", "rapid"} else 1.3 if w & {"slow", "lazy", "relaxed"} else 1.0
    got = ST.clamp(want)
    if abs(got - want) > 0.01:
        notes.append("%.2f s was asked for; this move stays good from %.2f to %.2f s, so it is %.2f s" % (want * b["length"], *(x * b["length"] for x in ST.SPEED), got * b["length"]))
    return got


def _bundle(cid, look):
    """the clip's Roblox files, with its sounds and effects"""
    from ..bundle import bundle as B
    return B.build(cid, suggest_sounds=True, suggest_vfx=True, look=look, log=lambda *_: None)


def _film(clip, look, out):
    """the preview video, with the effects in their colours"""
    from ..bundle import analyze, vfx
    from ..render import preview
    preview.make(clip, out, times=2, light=True, fx=vfx.suggest(clip, analyze.analyze(clip), *look) or None)


def _beside(todo, film):
    """todo() while the video is drawn in another process, when the PC has room for two"""
    from concurrent.futures import ProcessPoolExecutor
    if mode.workers() < 2:
        r = todo()
        _film(*film)
        return r
    with ProcessPoolExecutor(1) as ex:
        job = ex.submit(_film, *film)
        r = todo()
        job.result()
    return r


def _from_ready(cid, clip, name, files, words, look):
    """a finished move into the project: the clip in the Library (af edit works on it), its pictures and check results; the Roblox files are built"""
    if not C.exists(cid):
        store.create(cid, cid.split("/")[0], name, kind=clip["type"], rigs=sorted(clip["rigs"]), prop=clip.get("prop"), tags=clip["tags"], source=clip["source"], grade="NEW",
                     note="made by AnimForge")
    v = store.add_version(clip, "starter", "quick: %s%s, ready-made" % (clip["source"]["from"], ' for "%s"' % words if words else ""), extra={"engine": "starter"})
    d = paths.clip_dir(cid)
    video = os.path.join(d, "preview.mp4")
    RD.pictures(files, d, clip["engine"]["length"])
    store.record_gates(cid, dict(json.loads(files["gates.json"]), clip=cid, version=v))
    own = look[0] not in (None, "white") or look[1]                                              # the finished video has the white effects
    m = _beside(lambda: _bundle(cid, look), (dict(clip), look, video)) if own else _bundle(cid, look)
    return {"version": v, "gates_ok": True, "fails": [], "sheet": paths.rel(os.path.join(d, "sheet.png")), "bundle": m, "video": video}


def _made(cid, clip, a, s, t0, files, look):
    """another speed or tool than the ready ones: checks and Roblox files are made now; the pictures too when the tool is another one (the video beside the rest, when
    the PC has room)"""
    from . import make
    video = os.path.join(paths.clip_dir(cid), "preview.mp4")
    note = "quick: %s%s" % (s["name"], ' for "%s"' % a.words if a.words else "")
    with contextlib.redirect_stdout(sys.stderr):
        shown = (lambda d: RD.pictures(files, d, clip["engine"]["length"])) if files else None
        todo = lambda: (make._finish(clip, "starter", note, {"engine": "starter"}, None, t0, [], pictures=shown), _bundle(cid, look))
        if files and look[0] in (None, "white") and not look[1]:
            r, m = todo()
        else:
            tmp = os.path.join(paths.CACHE, "preview_%d.mp4" % os.getpid())
            r, m = _beside(todo, (dict(clip), look, tmp))
            os.replace(tmp, video)
    return dict(r, bundle=m, video=video)


SHOWN = {"trail": "streak", "impact_frame": "impact flash", "shake": "camera shake", "hitstop": "hit-stop", "fov": "zoom", "flash": "body flash", "ghosts": "afterimages", "tracer": "shot line"}


def cmd_quick(a):
    if a.list or not (a.words or a.like):
        rows = [{"name": s["name"], "move": s["title"], "holds": os.path.splitext(os.path.basename(s["clip"].get("prop") or "-"))[0],
                 "seconds": "%.2f%s" % (float(s["clip"]["frames"]) / s["clip"]["fps"], " loop" if s["clip"].get("loop") else "")} for s in ST.all()]
        return {"starters": rows, "text": table(rows, ["name", "move", "holds", "seconds"]), "next": ['af quick "<words>"   or   af quick --like <name> --name <N>']}
    t0, notes, text = time.time(), [], []
    from ..bundle import bundle as B, dropin, vfx
    look = vfx.said(a.fx if a.fx is not None else a.words)
    s, missing, others = ST.pick(vfx.plain(a.words) or a.words, a.like)
    base = re.sub(r"\W+", "", "".join(w[:1].upper() + w[1:] for w in (vfx.plain(a.words, colours=True) or s["name"]).split())) or s["name"]
    name = a.name or (base if base[0].isalpha() else "Q" + base)[:40]
    cid = "%s/%s" % (a.pack, name)
    if not all(re.match(r"^[A-Za-z0-9][\w-]{0,59}$", p) for p in cid.split("/")):
        raise AFError("E_BAD_INPUT", "bad clip name '%s'" % cid, fix="letters, digits, _ and -")
    if C.exists(cid) and C.manifest(cid).get("grade") == "KEEP":
        from . import make
        make._locked(cid)
    if missing:
        notes.append("NOT in this move: %s. Tell the owner, or change the clip with af edit" % ", ".join(missing))
    ST.prop_file(s["clip"].get("prop"))
    if not a.prop and "katana" in ST.words(a.words) and (s["clip"].get("prop") or "").endswith("Blade.json"):
        a.prop = "Katana"
    prop = ST.prop_file("props/%s.json" % a.prop if a.prop else s["clip"].get("prop"))
    f = _length(a, s, notes)
    clip = ST.retime(s["clip"], f)
    clip.update(id=cid, name=name, prop=prop, type=s["kind"], tags=s["words"], source={"kind": "starter", "from": s["name"]},
                engine={"name": "starter", "from": s["name"], "length": round(f, 3)})
    if C.exists(cid):
        clip["_version"] = C.manifest(cid)["current"]
    files = None if a.prop else RD.get(s, f)
    r = _from_ready(cid, clip, name, files, a.words, look) if files and "info.json" in files else _made(cid, clip, a, s, t0, files, look)
    m = r["bundle"]
    drop = dropin.write(dropin.path(m["name"]), [m])
    folder, sheet, video = B.bundle_dir(m["name"]), os.path.join(paths.clip_dir(cid), "sheet.png"), r["video"]
    fx = list(dict.fromkeys(SHOWN.get(e["kind"], e.get("effect") or e["kind"]) for e in m["vfx"] if not e.get("element")))
    full = lambda *p: os.path.abspath(os.path.join(*p))
    b = ST.beats(clip)
    text = ["%s: from the finished move %s (%s)" % (cid, s["name"], s["title"])] + ["note: " + n for n in notes]
    text += ["length %.2f s%s%s" % (b["length"], ", hit at %.2f s" % b["hit"] if b["hit"] is not None else "", ", loops" if clip.get("loop") else
                                    "; it ends in its last pose, the game fades back to standing"),
             "checks: %s" % ("all passed on R6 and R15" if r["gates_ok"] else "FAILED: " + "; ".join("%s %s: %s" % (f["rig"], f["gate"], f.get("why")) for f in r["fails"])),
             "effects: %s" % ("%s   (colour: %s)" % (", ".join(fx), look[0] or "white") if fx else "none"),
             "sounds: %s" % (", ".join("%s at %s" % (e["sound"], e["marker"]) for e in m["sound"]) or "none"),
             "sheet:  " + full(sheet), "video:  " + full(video), "ROBLOX: " + full(drop),
             "into Roblox: drag that ONE file anywhere into Studio and press Play: a panel lets you try the move. It holds the animation, effects, sounds, tool and code",
             "only the movement, without effects: " + full(folder, "R6.rbxmx") + "  and  R15.rbxmx"]
    if others:
        text.append("others that fit: " + ", ".join(others) + "   (--like <name>)")
    text.append("done in %.0f s%s" % (time.time() - t0, " (ready-made)" if files and "info.json" in files else ""))
    return {"clip": cid, "version": r["version"], "starter": s["name"], "ready": bool(files), "gates_ok": r["gates_ok"], "fails": r["fails"], "sheet": r["sheet"], "video": paths.rel(video),
            "files": [full(drop), full(folder, "R6.rbxmx"), full(folder, "R15.rbxmx")], "effects": fx, "theme": look[0] or "white", "notes": notes, "others": others, "missing": missing, "text": text,
            "next": ["(look at the sheet, then give the owner the video and the ROBLOX file)", "af edit %s --info --frame <f>   (to change a pose)" % cid]}


def register(sub):
    s = sub.add_parser("quick", help='words -> a finished clip in about a minute: af quick "a sword slash"')
    s.add_argument("words", nargs="?")
    s.add_argument("--name", help="the clip's name (default: from the words)")
    s.add_argument("--pack", default="Quick")
    s.add_argument("--like", help="take this finished move (af quick --list)")
    s.add_argument("--seconds", type=float, help="the whole length")
    s.add_argument("--fx", help='the effects, when the words do not say it: blue, red, fire, gold, green, purple, pink, ice, lightning, dark; "clean", "epic"; or none')
    s.add_argument("--prop", help="another tool from props, e.g. Sword")
    s.add_argument("--video", help="take the timing from this video")
    s.add_argument("--start", type=float, help="seconds into the video")
    s.add_argument("--end", type=float)
    s.add_argument("--list", action="store_true", help="every finished move")
    s.set_defaults(run=cmd_quick)
