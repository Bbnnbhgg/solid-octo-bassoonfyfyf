"""The match sheet of a clip: what the reference video's key frames really show, solved into poses, and the owner's "match ok".

Library\\<pack>\\<clip>\\match.json (schema animforge.match/1), next to beats.json:
    {"schema", "clip", "rig" (of the character in the VIDEO), "prop", "reference": {"video", "start", "end", "fps", "size"},
     "status": "marking" (marks are missing) | "solved" | "waiting" (the sheet is drawn, the owner looks) | "approved" | "skipped" (the owner: no
     blocky character in the video), "approved_by", "approved", "skipped" (why),
     "front"    the way the character's root faces in the map's axes, degrees (+ = right of the map's -z); poses are given against it
     "f"        the lens: focal length in pixels      "points"  landmarks {"T:eye": [x, y, z]}, a null is solved   "near" where those start
     "frames": {"<clip frame>": {"beat", "camera": [yaw, pitch, roll], "camera_from": "lines" | "chain" | "hand", "hide": [[x0, y0, x1, y1]],
                "marks": {"T:RDF": [x, y], ...} (solve.py), "seen": {"RL": "seen" | "partly" | "guess"}, "toward": {"RL": "down"},
                "loose": ["RL"], "prop": "gone" | "hand", "air": studs, "at": [x, y, z], "up": studs, "turn": degrees, "view": [box], "note"}},
     "solved": {"<clip frame>": {"cam": [7], "R": {box: 9 numbers}, "at": [x, y, z], "up": studs, "true": {box: [x, y, z, 9 numbers]},
                "prop": "hand" | null | [x, y, z, 9 numbers], "px": {box: pixels off}, "sure": {box: +- degrees}, "guess": [boxes], "also": {box: [other readings]}}},
     "points_at": {landmark: [x, y, z]}, "sheet", "history": [{"when", "by", "what"}]}
A frame's optional fields: `seen`: a hidden limb is a "guess" and is drawn dashed. `toward`: where a limb's hand or sole points in the
BODY's axes (down, up, forward, back, right, left or [x, y, z]; or {"end": ..., "front": ...}), when two readings fit the marks as well. `loose`: limbs the video's
animation slid off their joint: matched where they are; our figure keeps the joint. `prop`: "gone" = not in the picture, "hand" = in the grip
(default: from its marks, else in the grip). `air`: the lower foot is this far over the floor. `at`: the body's place, when the feet don't
tell it (studs from where it stands at rest). `up`: how much higher our body stands than the video's (its legs slide up into the body, ours
only rotate); worked out when it is not given. `turn`: the body's turn to start from. `view`: the part of the picture the sheet shows.

The owner approves a match (`af match <clip> --approve` on their "match ok") before any posing: `af key` and `af run` refuse until then
(E_MATCH_PENDING). An approved match is never changed; only --reopen (the owner) takes the approval back."""
import contextlib
import os

import numpy as np

from ..core import clip as C, paths
from ..core.errors import AFError

SCHEMA = "animforge.match/1"
NAME = "match.json"
STATES = ("marking", "solved", "waiting", "approved", "skipped")
FRAME = ("beat", "camera", "camera_from", "hide", "marks", "seen", "toward", "loose", "prop", "air", "at", "up", "turn", "view", "note")
LIMBS = {"R6": ("RA", "LA", "RL", "LL"), "R15": ("RUA", "RLA", "RH", "LUA", "LLA", "LH", "RUL", "RLL", "RF", "LUL", "LLL", "LF")}


def folder(cid):
    return paths.clip_dir(cid)


def renders(cid):
    return os.path.join(paths.AF, "Renders", "match", cid.replace("/", "_"))


def cache(cid):
    return os.path.join(paths.CACHE, "match", cid.replace("/", "_"))


def load(cid):
    return C.read_json(os.path.join(folder(cid), NAME))


def need(cid):
    m = load(cid)
    if m is None:
        raise AFError("E_NO_SOURCE", "no match for %s yet" % cid, clip=cid, fix="af match %s --new   (its key frames from the beat sheet)" % cid)
    if m.get("schema") != SCHEMA:
        raise AFError("E_BAD_INPUT", "%s is not a match sheet (schema %r)" % (paths.rel(os.path.join(folder(cid), NAME)), m.get("schema")), clip=cid)
    return m


def save(m):
    d = folder(m["clip"])
    os.makedirs(d, exist_ok=True)
    C.write_json(os.path.join(d, NAME), m)


def lock(cid):
    from ..stages.pipeline import FileLock
    d = folder(cid)
    if not os.path.isdir(d):
        return contextlib.nullcontext()
    return FileLock(os.path.join(d, "match.lock"), "the match sheet of %s" % cid, wait=20.0, stale=600.0)


def log(m, by, what, **more):
    m.setdefault("history", []).append(dict({"when": C.now(), "by": by, "what": what}, **more))


def new(cid, rig, prop, reference, frames, front=0.0, f=None, by="af"):
    """frames: {clip frame: beat name}"""
    m = {"schema": SCHEMA, "clip": cid, "rig": rig, "prop": prop, "reference": reference, "status": "marking", "approved_by": None, "approved": None,
         "front": float(front), "f": f, "points": {}, "near": {}, "frames": {str(k): {"beat": v, "marks": {}} for k, v in sorted(frames.items())},
         "solved": {}, "sheet": None, "history": []}
    log(m, by, "key frames %s" % ", ".join(map(str, sorted(frames))))
    return m


def keys(m):
    return sorted((int(k) for k in m["frames"]), key=int)


def open_(m):
    """an approved (or skipped) match is never changed"""
    if m["status"] in ("approved", "skipped"):
        raise AFError("E_BAD_INPUT", "%s's match is %s (the owner, %s): it is never changed" % (m["clip"], m["status"], m.get("approved")), clip=m["clip"],
                      cause="only --reopen takes that back", fix="(the owner) af match %s --reopen" % m["clip"])


def touched(m, what, by="af"):
    """marks or poses changed: the drawn sheet is old now"""
    m["status"] = "marking" if missing(m) else "solved" if all(str(k) in m["solved"] for k in keys(m)) else "marking"
    log(m, by, what)


def missing(m):
    """{clip frame: boxes with no marks that are not said to be hidden}: what is still to mark"""
    out = {}
    for k in keys(m):
        F = m["frames"][str(k)]
        have = {q.split(":")[0] for q in F.get("marks", {})} | {q for q, s in F.get("seen", {}).items() if s == "guess"}
        rest = [q for q in ("T" if m["rig"] == "R6" else "UT", "H") + LIMBS[m["rig"]] if q not in have]
        if rest and str(k) not in m["solved"]:
            out[k] = rest
    return out


def merge(m, data, by="agent"):
    """a marks file into the match: {"front", "f", "points", "near", "frames": {"5": {"marks": {...}, ...}}} (a frame's fields: FRAME); a
    frame's "marks" are added to what it has (a null takes one away); a frame set to null leaves the match"""
    open_(m)
    known = set(FRAME)
    if not isinstance(data, dict):
        raise AFError("E_BAD_INPUT", "a marks file is {\"frames\": {\"5\": {\"marks\": {\"T:RDF\": [868, 680]}}}}", fix="af match -h")
    bad = set(data) - {"front", "f", "points", "near", "frames", "rig", "prop", "schema", "clip"}
    if bad:
        raise AFError("E_BAD_INPUT", "a marks file has no field %s" % ", ".join(sorted(bad)), fix="fields: front, f, points, near, frames (af match -h)")
    if (data.get("clip") or m["clip"]) != m["clip"]:
        raise AFError("E_BAD_INPUT", "this marks file is for %s, not %s" % (data["clip"], m["clip"]), clip=m["clip"])
    for k in ("front", "f"):
        if data.get(k) is not None:
            m[k] = float(data[k])
            m.update({"front_by": "given"} if k == "front" else {})
    for k in ("points", "near"):
        m[k].update(data.get(k) or {})
    done = []
    for k, F in (data.get("frames") or {}).items():
        k = str(int(k))
        if F is None:
            m["frames"].pop(k, None), m["solved"].pop(k, None)
            done.append("%s taken out" % k)
            continue
        extra = set(F) - known
        if extra:
            raise AFError("E_BAD_INPUT", "frame %s has unknown fields: %s" % (k, ", ".join(sorted(extra))), fix="fields of a frame: " + ", ".join(sorted(known)))
        n = int(m["reference"]["end"]) - int(m["reference"]["start"])
        if not 0 <= int(k) <= n:
            raise AFError("E_BAD_INPUT", "frame %s is not in the clip (0 to %d)" % (k, n))
        G = m["frames"].setdefault(k, {"beat": "", "marks": {}})
        for q, v in F.items():
            if q == "marks":
                for name, px in v.items():
                    if px is None:
                        G["marks"].pop(name, None)
                    else:
                        G["marks"][name] = px
            else:
                G[q] = v
        if "camera" in F and "camera_from" not in F:
            G["camera_from"] = "hand"
        m["solved"].pop(k, None)
        done.append(k)
    m["frames"] = {k: m["frames"][k] for k in sorted(m["frames"], key=int)}
    check_marks(m)
    touched(m, "marks: frames %s" % (", ".join(done) or "none"), by)
    return done


def check_marks(m):
    from . import solve as S
    B = S.Body(m["rig"], m.get("prop"))
    pts = {k: [0.0 if a is None else a for a in v] for k, v in m["points"].items()}
    for k in keys(m):
        try:
            S.read(m["frames"][str(k)].get("marks") or {}, B, pts)
        except (ValueError, KeyError, TypeError, IndexError) as e:
            raise AFError("E_BAD_INPUT", "frame %d: %s" % (k, e), fix='a mark is "box:corner": [x, y], e.g. "T:RDF": [868, 680], or "RL:RDF-RUF": [[866, 900], [870, 700]]')
        for q, v in (m["frames"][str(k)].get("toward") or {}).items():
            for d in v.values() if isinstance(v, dict) else [v]:
                if not (d in S.WORDS if isinstance(d, str) else isinstance(d, (list, tuple)) and len(d) == 3) or q not in B.half or \
                        isinstance(v, dict) and set(v) - {"end", "front"}:
                    raise AFError("E_BAD_INPUT", "frame %d: toward %s: %r is no direction" % (k, q, v),
                                  fix='"toward": {"RL": "down"} (%s, or [x, y, z] in the body\'s axes), or {"RL": {"end": "down", "front": "forward"}}' % ", ".join(S.WORDS))


# ------------------------------------------------------------------------------------------------ the owner's match ok
def approve(m, by="owner"):
    if m["status"] == "approved":
        return False
    if m["status"] == "skipped":
        raise AFError("E_BAD_INPUT", "%s's match was skipped (%s): there is no sheet to approve" % (m["clip"], m.get("skipped")), clip=m["clip"],
                      fix="(the owner) af match %s --reopen" % m["clip"])
    if m["status"] != "waiting":
        raise AFError("E_BAD_INPUT", "%s's match is %s: the owner approves a drawn sheet" % (m["clip"], m["status"]), clip=m["clip"],
                      fix="af match %s --solve, then --sheet   (look at it limb by limb), then the owner's match ok" % m["clip"])
    m.update(status="approved", approved_by=by, approved=C.now())
    log(m, by, "approved (match ok)")
    return True


def skip(m, why, by="owner"):
    """The owner: this video has no blocky character to match (a filmed person, an animal): the beat sheet alone leads the posing"""
    why = str(why or "").strip()
    if len(why) < 4:
        raise AFError("E_BAD_INPUT", "--skip needs the reason", clip=m["clip"], fix='(the owner) af match %s --skip "a filmed person, no Roblox character"' % m["clip"])
    if m["status"] == "approved":
        open_(m)
    m.update(status="skipped", skipped=why, approved_by=by, approved=C.now())
    log(m, by, "skipped: " + why)


def reopen(m, by="owner"):
    was = m["status"]
    m.update(status="solved" if m["solved"] and all(str(k) in m["solved"] for k in keys(m)) else "marking", approved_by=None, approved=None)
    m.pop("skipped", None)
    log(m, by, "reopened (was %s)" % was)


def approved(cid, ref=None):
    """the clip's match when the owner said match ok (and it is about this video stretch), else None"""
    m = load(cid)
    return m if m and m.get("status") == "approved" and (ref is None or covers(m, ref)) else None


def covers(m, ref):
    """is this match about that video stretch? ref: {"video", "start", "end"}"""
    from ..stages.beatsheet import ref_key
    a, b = ref_key(m["reference"]), ref_key(ref)
    return a[0] == b[0] and a[1] <= b[2] and b[1] <= a[2]


def next_steps(cid, m):
    if m is None:
        return ["af match %s --new   (key frames from the beat sheet)" % cid]
    if m["status"] == "approved":
        return ["af match %s --keys   (the matched poses as spec keys)" % cid, "af key specs/%s.json" % cid]
    if m["status"] == "skipped":
        return ["af key specs/%s.json   (posed from the beat sheet)" % cid]
    if m["status"] == "waiting":
        return ["look at %s limb by limb, show it to the owner, then (the owner) af match %s --approve   (their \"match ok\")" % (m.get("sheet"), cid)]
    miss = missing(m)
    if miss:
        k = min(miss)
        return ["af match %s --crop %d   (zoom in with --box x0,y0,x1,y1, read the corners of %s)" % (cid, k, ", ".join(miss[k])),
                "af match %s --marks <file.json>" % cid, "af match %s --solve" % cid]
    if any(str(k) not in m["solved"] for k in keys(m)):
        return ["af match %s --solve" % cid]
    return ["af match %s --sheet   (then look at it limb by limb: a limb that points another way than in the video is not done)" % cid]


def wait_message(cid, m):
    if m is None:
        return "posing waits for the match: the key frames of %s's video are not matched yet" % cid
    return "posing waits for the owner's match ok: the match of %s is %s" % (cid, {"waiting": "drawn, the owner has not said match ok"}.get(m["status"], m["status"]))


def key_check(spec):
    """af key: E_MATCH_PENDING while a clip made from a video has no match the owner said ok to -> lines to print. A clip without a beat sheet
    or without a reference video in it has nothing to match"""
    cid = spec["id"]
    m = load(cid)
    if m is None:
        s = C.read_json(os.path.join(folder(cid), "beats.json"))
        if not s or not (s.get("reference") or {}).get("video"):
            return []
        raise AFError("E_MATCH_PENDING", wait_message(cid, None), clip=cid, cause="its beat sheet has a reference video (the owner: every clip gets the match check)",
                      fix="af match %s --new" % cid)
    if m["status"] == "skipped":
        return ["match: skipped by the owner (%s)" % m.get("skipped")]
    if m["status"] != "approved":
        raise AFError("E_MATCH_PENDING", wait_message(cid, m), clip=cid, cause="the animation must follow poses the owner has compared with the video",
                      fix=next_steps(cid, m)[0])
    return []


# ------------------------------------------------------------------------------------------------ the solved poses, as numbers
def arr(v):
    return np.asarray(v, float).reshape(3, 3)


def nums(R, n=5):
    return [round(float(a), n) for a in np.asarray(R, float).ravel()]


def poses(m, k):
    """(our figure's boxes, the boxes where the video has them) of a solved frame, in map axes: {short name: (centre, rotation)}"""
    from . import solve as S
    B = S.Body(m["rig"], m.get("prop"))
    s = m["solved"][str(k)]
    R = {q: arr(v) for q, v in s["R"].items()}
    p = np.asarray(s.get("at") or [0.0, 0.0, 0.0], float)
    F = B.world(p + [0.0, lift(m, k), 0.0], R)
    V = B.world(p, R, {q: (t[:3], arr(t[3:])) for q, t in (s.get("true") or {}).items()})              # (a prop in the hand goes with it)
    if "P" in V:
        g = s.get("prop", "hand")
        if g is None:
            V.pop("P"), F.pop("P")
        elif g != "hand":
            V["P"] = F["P"] = (np.asarray(g[:3], float), arr(g[3:]))
    return F, V, B


def lift(m, k):
    """how much higher our body stands than the video's in frame k"""
    v = m["frames"][str(k)].get("up")
    return float(m["solved"][str(k)].get("up") or 0.0 if v is None else v)
