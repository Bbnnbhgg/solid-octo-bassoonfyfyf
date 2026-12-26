"""af match: the key frames of a reference video matched limb by limb, before anything is posed (docs/MATCH.md: how to mark).

    af match <clip>                               what is matched, what is missing, the next step
    af match <clip> --new [--frames 0,5,12]       start: the key frames come from the beat sheet (each beat's ends, the middle of long ones)
              [--rig R6|R15] [--prop P] [--front DEG] [--lens PX]    the character in the VIDEO; where its root faces; a known lens
    af match <clip> --add 14,16                   more key frames
    af match <clip> --crop 12,22 [--box x0,y0,x1,y1]    zoomed pieces with pixel rulers, to read the corners from
    af match <clip> --marks marks.json [--by claude]    the corners read (af match --help-marks: the file's format)
    af match <clip> --solve [--frames 12,22] [--again]  camera, body, head, limbs, prop; what is a guess, what fits two ways
    af match <clip> --faces                       every face straightened out of the video: a print on the wrong face = a mis-named corner
    af match <clip> --sheet                       video | overlay | figure for every key frame: LOOK at it limb by limb, then show the owner
    af match <clip> --keys                        the matched poses as key-pose fields for the spec
    af match <clip> --approve                     the owner's "match ok": posing (af key, af run --job) may start
    af match <clip> --skip "why"                  (the owner) no blocky character in this video: pose from the beat sheet
    af match <clip> --reopen                      (the owner) take the approval back
"""
import contextlib
import json
import os

from ..core import paths
from ..core.errors import AFError
from ..match import store as ST

HELP = """The marks file (--marks): what the eye reads from the crops, in the video frame's own pixels.
{"f": 900,                                           the camera's lens in pixels, only when you know it (else it is worked out)
 "points": {"T:eye": [null, null, -0.5]},            landmarks: a print, a button, an ear tip. [x, y, z] studs from the box's middle; null = solve it
 "near": {"T:eye": [0.6, 0.5, -0.5]},                roughly where such a landmark sits
 "front": 180,                                       leave it out: --solve finds where the character faces (the body looks ahead on the first key).
                                                     Only when that is wrong: degrees right of the map's -z
 "frames": {"12": {                                  by clip frame; null takes a frame out
    "marks": {"T:RDF": [868, 680],                   a corner of a box. Boxes: T torso, H head, RA LA RL LL limbs, P the prop
              "RL:RDF-RUF": [[866, 900], [870, 700]],  points anywhere on the edge between two corners
              "P:(0,0.5,-1.3)": [850, 480],          any point of a box, studs from its middle
              "T:eye": [895, 513]},                  a landmark; null takes a mark away
    "seen": {"RL": "partly", "LL": "guess"},         a hidden limb is a "guess" (drawn dashed)
    "toward": {"RL": "down"},                        which way a limb's far end points (body axes), when two readings fit
    "loose": ["RL"], "prop": "gone", "air": 0.4,     a limb slid off its joint; no prop in the picture; studs off the floor
    "camera": [yaw, pitch, roll], "hide": [[x0, y0, x1, y1]], "turn": 90, "view": [x0, y0, x1, y1], "beat": "", "note": ""}}}
Corners: three letters in the box's OWN axes: R/L = the CHARACTER's right / left, U/D = up / down (D = the hand end, the sole),
F/B = front / back. Only mark corners you can see. A rounded corner is the box's own, a sharp one is where another part covers it."""


def _nums(s, n=None, what="frames"):
    try:
        v = [int(float(x)) for x in str(s).replace(" ", "").strip(",").split(",")]
    except ValueError:
        v = []
    if not v or n and len(v) != n:
        raise AFError("E_BAD_INPUT", "%s: %r" % (what, s), fix="af match <clip> --crop 12,22 --box 700,300,1200,900")
    return v


def find(x):
    """a clip id, or a job id: the clip it makes"""
    from ..stages import beats as B
    return B.locate(x, draft=True)["clip"]


def _sheet(cid, job=None):
    """the beat sheet that leads the match: the clip's own, or its job's"""
    from ..stages import beats as B, beatsheet as BS
    return BS.load(B.locate(job or cid)["dir"])


def summary(cid, m):
    out = {"clip": cid, "file": paths.rel(os.path.join(ST.folder(cid), ST.NAME)), "status": m["status"] if m else None, "next": ST.next_steps(cid, m)}
    if m:
        miss = ST.missing(m)
        out.update(rig=m["rig"], prop=m.get("prop"), sheet=m.get("sheet"), approved_by=m.get("approved_by"), approved=m.get("approved"),
                   skipped=m.get("skipped"), frames=[{"frame": k, "beat": m["frames"][str(k)].get("beat"), "marks": len(m["frames"][str(k)].get("marks") or {}),
                                                      "to_mark": miss.get(k, []), "camera": m["frames"][str(k)].get("camera"), "solved": str(k) in m["solved"],
                                                      "guess": (m["solved"].get(str(k)) or {}).get("guess", [])} for k in ST.keys(m)])
    return out


def _lines(s, m):
    if m is None:
        return ["match %s: not started" % s["clip"]]
    how = {"waiting": "the sheet is drawn, the owner has not said match ok", "approved": "match ok by %s, %s" % (m.get("approved_by"), m.get("approved")),
           "skipped": "skipped by the owner: %s" % m.get("skipped")}.get(m["status"], "")
    out = ["match %s: %s%s, %d key frames, %s%s   (%s)" % (s["clip"], m["status"], " (%s)" % how if how else "", len(m["frames"]), m["rig"],
                                                         ", " + os.path.basename(m["prop"]) if m.get("prop") else "", s["file"])]
    for f in s["frames"]:
        out.append("  f%-4d %-26s %3d marks  %s%s" % (f["frame"], (f["beat"] or "")[:26], f["marks"], "solved" if f["solved"] else
                                                  "to mark: " + ", ".join(f["to_mark"]) if f["to_mark"] else "to solve",
                                                  "   guess: " + ", ".join(f["guess"]) if f["guess"] else ""))
    if m.get("sheet"):
        out.append("sheet: %s" % m["sheet"])
    return out


def _new(a, cid, m):
    from ..match import run as R
    if m is not None:
        ST.open_(m)
        if any(F.get("marks") for F in m["frames"].values()):
            raise AFError("E_BAD_INPUT", "%s has a match already (%s, %d key frames)" % (cid, m["status"], len(m["frames"])), clip=cid,
                          fix="af match %s   (--add 14,16 for more key frames)" % cid)
    s = _sheet(cid, a.id if a.id != cid else None)
    if s is None or not (s.get("reference") or {}).get("video"):
        raise AFError("E_NO_SOURCE", "no beat sheet with a reference video for %s: the match follows the beats" % cid, clip=cid,
                      fix="af beats %s --video <video> --start <s> --end <s>" % cid)
    from .jobs import _prop
    from .make import _locked
    _locked(cid)                                                               # E_KEEP_LOCKED: nothing is written beside a KEEP clip
    prop = _prop(a.prop) if a.prop else s.get("prop")
    m = R.begin(cid, s, rig=a.rig or "R6", prop=prop, frames=_nums(a.frames) if a.frames else None, front=a.front or 0.0, f=a.lens, by=a.by)
    return dict(m, front_by="given") if a.front is not None else m


def cmd_match(a):
    from ..match import run as R
    if a.help_marks:
        return {"text": HELP.splitlines(), "format": HELP}
    if not a.id:
        raise AFError("E_BAD_INPUT", "which clip?", fix="af match <pack>/<clip>")
    if sum(map(bool, (a.approve, a.reopen, a.skip))) > 1:
        raise AFError("E_BAD_INPUT", "--approve, --reopen and --skip: one at a time")
    cid = find(a.id)
    changing = a.front is not None or a.new or a.add or a.marks or a.solve or a.sheet or a.approve or a.reopen or a.skip
    text, more = [], {}
    say = lambda t: text.append("  " + t)
    os.makedirs(ST.folder(cid), exist_ok=True) if a.new or a.skip else None
    with ST.lock(cid) if changing else contextlib.nullcontext():
        m = ST.load(cid)
        if a.new:
            m = _new(a, cid, m)
            ST.save(m)
        if a.skip and m is None:                                                       # nothing to match: only the owner's word is kept
            s = _sheet(cid, a.id if a.id != cid else None) or {}
            m = ST.new(cid, a.rig or "R6", s.get("prop"), s.get("reference"), {})
        if m is None and (changing or a.crop or a.faces or a.keys):
            ST.need(cid)
        if a.add:
            R.more(m, _nums(a.add), by=a.by)
            ST.save(m)
        if a.marks:
            p = next((c for c in (a.marks, os.path.join(paths.AF, a.marks)) if os.path.isfile(c)), a.marks)
            try:
                with open(p, encoding="utf8") as f:
                    data = json.load(f)
            except (OSError, ValueError) as e:
                raise AFError("E_BAD_INPUT", "cannot read %s: %s" % (a.marks, e), fix="af match --help-marks   (the format)")
            text.append("  marks taken: frames %s" % (", ".join(ST.merge(m, data, a.by)) or "none"))
            ST.save(m)
        if a.front is not None and not a.new:
            ST.open_(m)
            m.update(front=a.front, front_by="given")
            ST.log(m, a.by, "front %g" % a.front)
            text.append("  front %g: the poses (--keys) are given against it now" % a.front)
            ST.save(m)
        only = _nums(a.frames) if a.frames and (a.solve or a.sheet) and not a.new else None
        bad = [k for k in only or [] if str(k) not in m["frames"]]
        if a.solve or a.sheet:
            if bad:
                raise AFError("E_BAD_INPUT", "no key frame %s in this match" % ", ".join(map(str, bad)), clip=cid, fix="af match %s --add %d" % (cid, bad[0]))
        if a.solve:
            text += ["  " + t for t in R.solve(m, only=only, again=a.again, log=say)]
            text += ["  " + t for t in R.face(m)]
            ST.save(m)
        if a.sheet and only:                                                       # a first look at some frames: the match stays as it is
            text.append("  %s   (only these frames: the match ok needs the whole sheet)" % paths.rel(R.sheet(m, ks=only, log=say)))
        elif a.sheet:
            ST.open_(m)
            m["sheet"] = paths.rel(R.sheet(m, log=say))
            m["status"] = "waiting"
            ST.log(m, a.by, "sheet drawn: %s" % m["sheet"])
            ST.save(m)
        if a.approve:
            who = a.by if a.by in ("example", "ai") else "owner"       # the release's example says yes to itself; every other ok is the owner's
            text.append("  approved by %s (match ok): posing may start" % who if ST.approve(m, who) else "  already approved (%s): nothing changed" % m.get("approved"))
            ST.save(m)
        if a.reopen:
            ST.reopen(m)
            text.append("  reopened: posing waits for a new match ok")
            ST.save(m)
        if a.skip:
            ST.skip(m, a.skip)
            text.append("  skipped (the owner): posing follows the beat sheet")
            ST.save(m)
    if a.crop:
        more["crops"] = [paths.rel(p) for p in R.crops(m, _nums(a.crop), _nums(a.box, 4, "--box is x0,y0,x1,y1") if a.box else None, log=say)]
        text += ["  " + p for p in more["crops"]]
    if a.faces:
        more["faces"] = paths.rel(R.faces(m, _nums(a.frames) if a.frames else None, log=say))
        text.append("  %s   (the same print must sit on the same face in every column)" % more["faces"])
    if a.keys:
        more["keys"] = R.pose_keys(m)
        text += ["  " + json.dumps(k) for k in more["keys"]]
    s = summary(cid, m)
    from ..stages.match import paused
    jobs = paused(cid) if m and m["status"] in ("approved", "skipped") else []
    text += ["job %s is paused at the match: af run --job %s continues it" % (j, j) for j in jobs]
    return dict(s, ok=True, text=_lines(s, m) + text, jobs=jobs, next=["af run --job %s" % j for j in jobs] or s["next"], **more)


def register(sub):
    s = sub.add_parser("match", help="the reference video's key frames matched limb by limb, then the owner's match ok (--approve)",
                       description="Before posing a clip made from a video: the camera, the body, the head, each limb and the prop of every key frame, "
                                   "solved from the corners you read off the picture, and drawn as video | overlay | figure. Posing waits for "
                                   "the owner's match ok (--approve). The marks file: af match --help-marks")
    s.add_argument("id", nargs="?", help="a clip id (<pack>/<clip>) or a job id")
    s.add_argument("--new", action="store_true", help="start a match from the clip's beat sheet")
    s.add_argument("--frames", help="clip frames, e.g. 0,5,12 (with --new: these key frames; --solve, --faces: only these)")
    s.add_argument("--add", help="more key frames, e.g. 14,16")
    s.add_argument("--rig", choices=("R6", "R15"), help="the character in the video (default R6)")
    s.add_argument("--prop", help="what it holds: a prop in AnimForge\\props (default: the beat sheet's)")
    s.add_argument("--front", type=float, help="where its root faces, degrees right of the map's -z (left out: --solve sets it so that the body looks ahead on the first key)")
    s.add_argument("--lens", type=float, help="the focal length in pixels, when you know it (default: found from the map's straight lines)")
    s.add_argument("--crop", help="zoomed pieces of these frames with pixel rulers")
    s.add_argument("--box", help="the piece of the picture for --crop: x0,y0,x1,y1")
    s.add_argument("--marks", help="a marks file (af match --help-marks)")
    s.add_argument("--help-marks", action="store_true", help="the marks file's format")
    s.add_argument("--solve", action="store_true", help="solve the frames that are not solved yet")
    s.add_argument("--again", action="store_true", help="with --solve: every frame from the start")
    s.add_argument("--faces", action="store_true", help="every face straightened out of the video")
    s.add_argument("--sheet", action="store_true", help="draw the sheet the owner judges")
    s.add_argument("--keys", action="store_true", help="the matched poses as key-pose fields")
    s.add_argument("--approve", action="store_true", help="the owner's match ok")
    s.add_argument("--reopen", action="store_true", help="(the owner) take the approval back")
    s.add_argument("--skip", metavar="WHY", help="(the owner) this video has no blocky character to match")
    s.add_argument("--by", default="af match", help="who made the change, for the history (e.g. claude, owner)")
    s.set_defaults(run=cmd_match)
