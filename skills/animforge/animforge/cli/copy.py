"""af copy: the move of a video, as close as the eye can read it, in about 20 minutes. Each step is one command and prints the next one.

    af copy my.mp4 --name Kick --type combat [--prop Sword] [--start s --end s]    frames, timing, key frames, zoomed pictures, and who reads which
    af copy <job> --check marks_21.json --frame 21                                 a reader's own test: this frame alone, solved and drawn over the picture
    af copy <job> --solve                                                          all marks together -> the sheet to look at
    af copy <job> --pose                                                           clean key poses (match\\\\clean.py), a draft, stills next to the video
    af copy <job> --finish                                                         the full build, the side-by-side video, the Roblox files
"""
import argparse
import contextlib
import glob
import json
import os
import sys
import time

from ..core import clip as C, mode, paths
from ..core.errors import AFError

SAYS_YES = "ai"             # who may say "beats ok" and "match ok" here: nobody but the owner (the skill's own AI may: release\\make_skill.py)
READER = """You read box corners off pictures of a blocky Roblox character. Exact pixels decide how good the animation gets. Work fast: about 2 minutes for your frames.
Run the commands from %(cwd)s   (in PowerShell: & "...af.cmd" in place of "...af")

For each of your frames <f>:
1. Open crop_f<f>.jpg (paths below). The numbers along its edges are the video frame's own pixels: read positions from them, not from the image's size.
   Too small to read? Zoom: %(af)s match %(clip)s --crop <f> --box x0,y0,x1,y1
2. Write marks_<f>.json into %(folder)s, 3 to 6 corners a box, only corners you can see:
%(help)s
   Also say for each foot what it does: "feet": {"R": "floor", "L": "up"} beside "marks" (floor | up | moved = it stands in a new place).
   Where a leg or an arm covers the torso's corner, that spot is not the corner: mark a free point on the torso's edge instead ("T:RDF-LDF": [[x, y]]).
   A hidden limb: "seen": {"LL": "guess"}, no invented corners.
3. Test it: %(af)s copy %(job)s --check marks_<f>.json --frame <f>
   It prints how many pixels each box is off, and draws your boxes over the picture: LOOK at that picture. OFF or a limb that points another way = a mis-named
   corner (left/right, front/back). Fix it and test again, three times at most.
Report only: the frames, what is still OFF or a guess. Do not touch any other file."""


def _dir(jid):
    return os.path.join(paths.JOBS, jid, "copy")


def _af():
    """the command line in full: a reader may stand in any folder. (The skill has a starter of its own, which the owner has allowed already.)"""
    skill = os.path.join(paths.ROOT, "af")
    if os.path.isfile(skill):
        return '"%s"' % skill.replace("\\", "/")
    home = "" if os.path.normcase(paths.AF) == os.path.normcase(paths.ROOT) else 'ANIMFORGE_HOME="%s" ' % paths.AF.replace("\\", "/")
    return '%s"%s" "%s"' % (home, sys.executable.replace("\\", "/"), os.path.join(paths.ROOT, "af.py").replace("\\", "/"))


def _job(jid):
    from ..stages import pipeline
    return pipeline.Job(jid, echo=False)


def _run(jid, spec_only=True):
    from ..stages import pipeline
    j = _job(jid)
    j.data["spec_only"] = spec_only
    j.save()
    with contextlib.redirect_stdout(sys.stderr):
        pipeline.run_job(jid, echo=False)
    return _job(jid)


def _yes(what, how):
    if SAYS_YES is None:
        raise AFError("E_BEATS_PENDING" if "beats" in what else "E_MATCH_PENDING", "%s waits for the owner" % what, fix=how)
    return SAYS_YES


def _pick(beats, most):
    """the key frames of a quick copy: the start, where the wind-up begins and tops out, one inside the strike, the hit, the end; then the middle of the widest gap,
    again and again (the way back counts three quarters)"""
    at = lambda name: next((b["frames"] for b in beats if b["name"].lower().startswith(name)), None)
    first, last, st = int(beats[0]["frames"][0]), int(beats[-1]["frames"][1]), at("strike")
    ks, hit = {first, last}, st[1] if st else last
    if st:
        ks |= {int(st[0]), int(st[1])} | ({round(sum(st) / 2)} if st[1] - st[0] >= 3 else set())
        w = at("wind-up") or at("windup")
        ks |= {int(w[0])} if w and w[0] - first >= 4 and st[0] - w[0] >= 3 else set()
    while len(ks) < most:
        s = sorted(ks)
        a, b = max(zip(s, s[1:]), key=lambda g: (g[1] - g[0]) * (1 if g[0] < hit else .75))
        if b - a < 4:
            break
        ks.add(round((a + b) / 2) if a != hit else a + min(4, (b - a) // 2))              # right after the hit the move still swings through
    return sorted(ks)


def _camera(m, crop):
    """the lens and every key frame's camera, now, from the scenery round the character: so that every reader tests against the same one"""
    from ..match import run as R
    for F in m["frames"].values():
        F["hide"] = [crop] if crop else []
    try:
        R.cameras(m)
        said = "camera: found from the scenery's straight lines"
    except AFError as e:
        m["f"] = m.get("f") or round(m["reference"]["size"][1] / 1.4, 1)
        for F in m["frames"].values():
            F["camera"], F["camera_from"] = F.get("camera") or [0.0, 8.0, 0.0], F.get("camera_from") or "guess"
        said = "camera: GUESSED (a usual lens, level, looking 8 degrees down): %s. Every lean can be a few degrees off" % e.message
    if not crop:
        for F in m["frames"].values():
            F.pop("hide", None)
    return said


def _start(a):
    from . import jobs
    from ..match import run as R, store as ST
    from ..stages import beatsheet as BS
    t0 = time.time()
    ns = argparse.Namespace(video=a.id, text=None, start=a.start, end=a.end, click=a.click, name=a.name or "Copy", type=a.type, prop=a.prop, style=None, rig="both", pack=a.pack,
                            clip=None, description=None)
    jid, _ = jobs.create(ns)
    j = _run(jid)
    who = _yes("the beats", "af beats %s   (describe every beat, then the owner's --approve), then the slow route: af run --job %s" % (jid, jid))
    s = BS.load(j.dir)
    for b in s["beats"]:
        b.update({f: "as in the video, frames %s to %s" % tuple(b["video_frames"]) for f in BS.FIELDS if BS._todo(b.get(f))})
    s["status"] = BS.recount(s)
    BS.approve(s, who)
    BS.save(j.dir, s)
    j = _run(jid)
    cid = j.target()
    m = ST.load(cid)
    keep = _pick(s["beats"], a.frames or (7 if mode.light() else 10))
    new = [k for k in keep if str(k) not in m["frames"]]
    if new:
        R.more(m, new, by="af copy")
    m["frames"] = {str(k): m["frames"][str(k)] for k in keep}
    crop = (C.read_json(os.path.join(j.dir, "track.json"), {}) or {}).get("crop")
    size = m["reference"]["size"]
    if crop:
        g = .25 * max(crop[2] - crop[0], crop[3] - crop[1])
        crop = [int(max(0, crop[0] - g)), int(max(0, crop[1] - g)), int(min(size[0], crop[2] + g)), int(min(size[1], crop[3] + g))]
    text = [_camera(m, crop)]
    ST.save(m)
    pics = [os.path.abspath(os.path.join(paths.AF, paths.rel(p))) for p in R.crops(m, keep, crop)]
    d = _dir(jid)
    os.makedirs(d, exist_ok=True)
    from .match import HELP
    with open(os.path.join(d, "READER.md"), "w", encoding="utf8") as f:
        f.write(READER % {"af": _af(), "cwd": os.getcwd(), "clip": cid, "folder": d, "job": jid, "help": "\n".join("     " + x for x in HELP.splitlines())} + "\n\nPictures:\n" + "\n".join(pics) + "\n")
    n = 1 if mode.light() else min(5, (len(keep) + 1) // 2)
    share = [keep[i::n] for i in range(n)]
    text += ["%s: %d key frames of %s: %s   (%s)" % (cid, len(keep), os.path.basename(a.id), ", ".join(map(str, keep)), ", ".join("%s %d-%d" % (b["name"], *b["frames"]) for b in s["beats"])),
            "timing: %s" % paths.rel(os.path.join(j.dir, "timing.png")), "pictures: %s" % os.path.dirname(pics[0]),
            "%d reader%s, all at the same time. Each one gets: %s, its frames, and one line from you: which colours are the character's RIGHT arm and leg, what it wears, which way it faces" % (
                n, "" if n == 1 else "s", os.path.join(d, "READER.md"))]
    text += ["  reader %d: frames %s" % (i + 1, ", ".join(map(str, x))) for i, x in enumerate(share)] + ["done in %.0f s" % (time.time() - t0)]
    return {"job": jid, "clip": cid, "frames": keep, "readers": share, "reader_file": os.path.join(d, "READER.md"), "pictures": pics, "text": text,
            "next": ["(open two of the pictures, start the readers)", "af copy %s --solve" % jid]}


def _marks(jid, only=None):
    """({"frames": ...} for the match, {frame: feet}) out of the readers' files"""
    out, feet = {"frames": {}}, {}
    for p in sorted(glob.glob(os.path.join(_dir(jid), "marks_*.json"))) if only is None else [only]:
        try:
            with open(p, encoding="utf8") as f:
                d = json.load(f)
        except (OSError, ValueError) as e:
            raise AFError("E_BAD_INPUT", "cannot read %s: %s" % (p, e), fix="write it again as JSON (READER.md)")
        fr = d.get("frames") or {os.path.splitext(os.path.basename(p))[0].split("_")[-1]: d}
        for k, F in fr.items():
            F = dict(F)
            if F.get("feet"):
                feet[str(k)] = F.pop("feet")
            out["frames"][str(k)] = F
        for k in ("points", "near", "f"):
            if d.get(k) and d is not F:
                out[k] = dict(out.get(k) or {}, **d[k]) if isinstance(d[k], dict) else d[k]
    return out, feet


def _check(a, jid, cid):
    """one frame alone, in memory: several readers can test at the same time"""
    from ..match import run as R, store as ST
    p = next((x for x in (a.check, os.path.join(_dir(jid), a.check)) if os.path.isfile(x)), a.check)
    data, _ = _marks(jid, p)
    k = a.frame if a.frame is not None else int(next(iter(data["frames"])))
    m = ST.load(cid)
    m.update(frames={str(k): m["frames"].get(str(k)) or {"beat": "", "marks": {}}}, solved={}, status="marking")
    data["frames"] = {str(k): data["frames"].get(str(k)) or next(iter(data["frames"].values()))}
    ST.merge(m, data, "reader")
    text = R.solve(m, only=[k])
    out = os.path.join(_dir(jid), "check_%d.jpg" % k)
    R.sheet(m, ks=[k], out=out)
    return {"frame": k, "picture": out, "text": text + ["LOOK (your boxes over the video, our figure beside it): " + out]}


def _solve(jid, cid):
    from ..match import run as R, store as ST
    data, feet = _marks(jid)
    with ST.lock(cid):
        m = ST.load(cid)
        lost = [k for k in m["frames"] if not (data["frames"].get(k) or {}).get("marks") and not m["frames"][k].get("marks")]
        for k in lost:                                                      # nobody read it: the copy goes on without it
            m["frames"].pop(k)
        ST.merge(m, data, "af copy")
        text = R.solve(m, again=True) + R.face(m)
        C.write_json(os.path.join(_dir(jid), "feet.json"), feet)
        m["sheet"] = paths.rel(R.sheet(m))
        m["status"] = "waiting"
        ST.log(m, "af copy", "sheet drawn: %s" % m["sheet"])
        ST.save(m)
    text += ["left out, no marks: frames %s" % ", ".join(lost)] if lost else []
    text.append("LOOK, limb by limb: " + os.path.join(paths.AF, m["sheet"]))
    return {"sheet": m["sheet"], "text": text, "next": ["(a limb that points another way than in the video: fix its marks_<f>.json, then --solve again)", "af copy %s --pose" % jid]}


def _pose(a, jid, cid):
    from ..match import clean, store as ST
    from ..render import beside
    from . import make
    t0 = time.time()
    with ST.lock(cid):
        m = ST.load(cid)
        if m["status"] != "approved":
            ST.approve(m, _yes("the match", "af match %s --approve   (the owner)" % cid))
            ST.save(m)
    j = _run(jid)
    spec = clean.clean(C.read_json(os.path.join(j.dir, "spec.json")), C.read_json(os.path.join(_dir(jid), "feet.json"), {}))
    p = os.path.join(paths.AF, "specs", *cid.split("/")) + ".json"
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.exists(p) and not a.again:
        raise AFError("E_BAD_INPUT", "%s is there already: change it and build it (af key), or --again starts over from the video's poses" % paths.rel(p), fix="af copy %s --pose --again" % jid)
    C.write_json(p, spec)
    return _draft(jid, cid, p, sorted(int(k) for k in m["frames"]), t0)


def _draft(jid, cid, p, ks, t0):
    from ..render import beside
    from . import make
    with contextlib.redirect_stdout(sys.stderr):
        r = make.cmd_key(argparse.Namespace(spec=p, rig=None, style=None, no_fix=True, note=None, rounds=3))
        s = beside.make(cid, frames=ks, workers=mode.workers(6))
    text = r["text"] + ["LOOK, the video beside R6 and R15: %s" % s["picture"], "the key poses: %s" % p, "done in %.0f s" % (time.time() - t0)]
    return {"clip": cid, "spec": p, "stills": s["picture"], "gates_ok": r.get("gates_ok"), "text": text,
            "next": ["(change what looks different from the video in the spec)", "af copy %s --draft   (15 to 30 seconds; at most four times)" % jid, "af copy %s --finish" % jid]}


def _finish(jid, cid):
    from ..bundle import bundle as B, dropin
    from ..render import beside
    from . import make
    t0, p = time.time(), os.path.join(paths.AF, "specs", *cid.split("/")) + ".json"
    with contextlib.redirect_stdout(sys.stderr):
        r = make.cmd_key(argparse.Namespace(spec=p, rig=None, style=None, no_fix=False, note=None, rounds=3))
        v = beside.make(cid, workers=mode.workers(6))
        m = B.build(cid, suggest_sounds=True, suggest_vfx=True, log=lambda *_: None)
        drop = dropin.write(dropin.path(m["name"]), [m])
    d = os.path.dirname(B.manifest_path(m["name"]))
    return {"clip": cid, "gates_ok": r.get("gates_ok"), "video": v["video"], "files": [drop, os.path.join(d, "R6.rbxmx"), os.path.join(d, "R15.rbxmx")],
            "text": r["text"] + ["video:  %s   (the original beside the copy: show this to the owner)" % v["video"], "ROBLOX: %s   (one file with the effects, sounds and code: drag it into Studio, press Play)" % drop,
                                 "only the movement: " + os.path.join(d, "R6.rbxmx") + "  and  R15.rbxmx",
                                 "done in %.0f s" % (time.time() - t0)], "next": ["(show the owner the video, say which checks fail and which limbs were guesses)"]}


def cmd_copy(a):
    if not os.path.isdir(os.path.join(paths.JOBS, a.id)):
        return _start(a)
    jid, cid = a.id, _job(a.id).target()
    if a.check:
        return _check(a, jid, cid)
    if a.solve:
        return _solve(jid, cid)
    if a.pose:
        return _pose(a, jid, cid)
    if a.draft:
        from ..match import store as ST
        return _draft(jid, cid, os.path.join(paths.AF, "specs", *cid.split("/")) + ".json", ST.keys(ST.load(cid)), time.time())
    if a.finish:
        return _finish(jid, cid)
    raise AFError("E_BAD_INPUT", "%s is a copy already: which step?" % jid, fix="af copy %s --solve | --pose | --draft | --finish" % jid)


def register(sub):
    s = sub.add_parser("copy", help="the move of a video as close as the eye reads it, in about 20 minutes: af copy my.mp4 --name Kick")
    s.add_argument("id", help="a video, then its job id")
    s.add_argument("--name")
    s.add_argument("--pack", default="Copy")
    s.add_argument("--type", choices=("combat", "tool", "locomotion", "emote"), default="combat")
    s.add_argument("--prop", help="what it holds, e.g. Sword")
    s.add_argument("--start", type=float)
    s.add_argument("--end", type=float)
    s.add_argument("--click", help="the character: x,y@frame")
    s.add_argument("--frames", type=int, help="how many key frames at most (10; 7 in light mode)")
    s.add_argument("--check", metavar="MARKS", help="test one frame's marks")
    s.add_argument("--frame", type=int)
    s.add_argument("--solve", action="store_true")
    s.add_argument("--pose", action="store_true")
    s.add_argument("--again", action="store_true", help="with --pose: start over from the video's poses")
    s.add_argument("--draft", action="store_true", help="build the changed spec, quick, with stills beside the video")
    s.add_argument("--finish", action="store_true")
    s.set_defaults(run=cmd_copy)
