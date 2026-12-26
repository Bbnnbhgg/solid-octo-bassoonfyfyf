"""Rules check: the rules of docs/RULES.md that a script can measure, on every frame of every clip of a pack (or a bake).

    python rules_check.py PACK.rbxmx [--prop PROP.json] [--rig R6] [--anim Mine1] [--json OUT.json] [--csv DIR]

The pack is read as Studio plays it (joint_check.load: Linear poses between keyframes). A held tool needs its prop file (the Handle
joint's C0 / C1 per rig and its parts, as Work/mining/props/Pickaxe.json) and, for the tool rules, a "tool" entry in it (below).
Numbers are those in docs/RULES.md ("Limits used by the checks"); the ones that file leaves open are set here and printed.

 clip    no part (or tool part) more than 0.1 studs inside another part. Points of two parts that share a joint are ignored within
         NEAR studs of that joint (the overlap a rig has by its build, such as an R6 leg's top inside the torso when it swings).
         A fist closes round its tool: the tool part jointed to a hand is not inside that hand, nor (with "grip_parts" in the
         prop's "tool" entry) are the points of those parts within FIST studs of the hand's grip point. Two fists on one handle
         are not clipping (Weapons, 2026-12-21): with "two_handed" in the "tool" entry, on the frames where the other hand's grip
         point is within TWO_GRIP studs of that stretch of the handle (a two-handed hold) the same goes for the other hand, and
         the two fists may press together near their grip points. During such a hold, and only then, the off arm (R6: the arm,
         R15: the forearm) may sink up to ALLOW (0.2) studs into the torso (R6 Torso, R15 UpperTorso) where the seam (the line
         where its surface meets the torso's, taken just outside both) can't be seen from the front, the side, 3/4 or the back
         (the owner, 2026-12-21); every frame that uses this is listed.
 limits  neck, shoulders, hips; R15 elbows, knees, wrists, ankles, waist; the whole-body lean (degrees, measured on the part against
         its parent from the rest pose: a limb's direction and its twist about its own length separately).
 tool    the grip point within 0.05 studs of the hand; the head out of the thumb side, the shaft through the fist (GRIP limits); while
         the tool moves fast, the pommel does not lead and the edge (a pick's point) leads the strike, not the flat side.
 head    the head against the facing direction (the root's front, or toward the hit point on an attack): 45 degrees.
 phases  strike = the frames where the striking tip moves faster than half its top speed: 2 to 4 frames, a longer wind-up before it,
         the Hit at the end of it (within a frame); a loop's last frame turns into its first with no jump. The contact the strike
         leads into is the HitFrame attribute, else the first Hit marker, else the first Release marker (a gun's or a bow's shot).
 smooth  a joint reverses when its turning direction changes by more than 120 degrees within 2 frames while it turns faster than
         2 degrees a frame (a tool tip: moves faster than 0.07 studs a frame); allowed within 2 frames of a contact: the Hit (the
         HitFrame attribute, or the Hit markers of a clip without one), a Release marker (a shot), and frame 0 of a reaction clip
         (React in its name: it starts at the blow it reacts to).
         A fast cycle (a loop of 16 frames or less; since the speed bands of 2026-12-21 also a walk, jog, run or sprint loop, by
         name, of 24 frames or less: a 20-frame walk's 40-degree arm swing turns at up to 3.9 degrees a frame either side of each
         turning point) turns round at the end of every swing within 2 frames however smooth it is; it passes on no snaps and no
         wobbles instead (the Movement pack's measure): a snap = a
         reversal with both turns faster than half the joint's top speed in the clip and, over 2 frames, the turn between them
         too (it never slowed down to turn round: a sine swing always does), a wobble = the change of turn flips back
         within one frame, both changes over 2 degrees a frame per frame and over 40% of the joint's biggest change. Both are
         counted for every clip and printed; the raw reversals are listed too.
 seam    a loop's last frame turns into its first within 2 degrees, and the turning speed changes there by 4 degrees a frame or
         less; in a fast cycle by no more than that joint's own biggest change between two frames elsewhere in the loop (no hitch).
 feet    a sole corner within 0.03 studs of the floor on two samples in a row (60 a second) does not move (more than 0.01 studs a
         sample, after the clip's GroundSpeed); nothing more than 0.1 studs under the floor. A heel roll is not a slide (Weapons,
         2026-12-21): a foot up on an edge or a corner (not all four sole corners on the floor) that rolls or turns about a sole
         corner that holds still (a heel roll, a pivot on the ball of the foot) does not slide; a flat foot is judged corner by corner.
 floor   a held tool or weapon stays out of the floor (the owner, 2026-12-21): no corner of its parts more than GROUND (0.05) studs under it,
         60 a second (the parts the clip rule uses; a clip graded without a prop has no such line). A blow into the ground is marked
         with a GroundHit KeyframeMarker on the frame the tool enters it (a frame early or late is fine): from there until the tool
         comes out again it may be in the floor; those frames are listed. Before a Land marker the character is in the air, where the
         floor is not where the root puts it, so only the frames from the first Land on are judged; a clip with Air, Jump or Fall as a
         word of its name and no Land marker is not judged ("--", and no "ok" in the summary, as the hold line).
 joints  limbs and the head within 0.1 studs of their joints (joint_check.py).
 look    two WARNINGS, never a FAIL (the owner, 2026-12-22): a person has to look at each one, because a real jump, dash, knockback, fall or dive
         can be fine. (1) The head tipped more than WARN_TILT (20) degrees sideways against the horizon (a nod up or down does not
         count). (2) The body jumps: the root part (R6 Torso, R15 LowerTorso) moves more than WARN_STEP (0.35) studs in 1/60 s.
         Both are measured 60 times a second. In a summary: s["look"], whose "ok" is always True and whose "list" holds the warnings.

Prop "tool" entry (in the tool part's axes, the part named by "part", default Handle):
    "tool": {"part": "Handle", "head": [0, 0, -2.45], "tips": {"U": [0, 1.3, -2.25], "D": [0, -1.3, -2.25]}, "butt": [0, 0, 1.29],
             "shaft": [0, 0, -1], "plane_normal": [1, 0, 0]}
"shaft" points from the grip toward the head; at the rest grip it points out of the thumb side, which is the hand's -Z (forward when
the arm hangs). "plane_normal" is the flat side's normal (a pick swings in the plane of its shaft and tips).
Optional (Weapons, 2026-12-21; a prop without them is judged as before): "worn" (2026-12-22): the parts of a gauntlet, which go round the arm
that wears them and are not checked against it; "beside" (2026-12-22): a bow's string, which lies along the arm that holds the bow; "grip_parts": the tool parts a fist closes round;
"two_handed": {"from": [x, y, z], "to": [x, y, z]}, the stretch of the tool part's axes a second hand may hold; "cuts": false for a
tool with no edge (a gun), which skips the edge line.

As a module: rigs = setup(pack, prop); m = measure(rig, anim, prop); print("\\n".join(summary_lines(m)))
"""
import argparse
import csv
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import joint_check as JC  # noqa: E402

CLIP = 0.1
NEAR = {"R6": {"Neck": 1.2, "Left Shoulder": .75, "Right Shoulder": .75, "Left Hip": 1.15, "Right Hip": 1.15},
        "R15": {"Neck": .9, "LeftShoulder": .6, "RightShoulder": .6, "LeftHip": .8, "RightHip": .8}}
VISIBLE = {"R6": {"Head": (1.25, 1.25, 1.25)}}      # the classic head mesh, not its 2 x 1 x 1 part
HOLDING = {"R6": "Right Arm", "R15": "RightHand"}
LIMITS = {"neck": {"turn": 70, "up": 50, "down": 50, "tilt": 35},
          "shoulder": {"back": 60, "across": 45, "twist": 90},
          "hip": {"forward": 125, "back": 35, "out": 50, "across": 25, "twist": 45},
          "elbow": {"bend": 150, "backwards": 5, "sideways": 10, "twist": 90},
          "knee": {"bend": 150, "backwards": 5, "sideways": 10, "twist": 20},
          "wrist": {"updown": 70, "sideways": 30, "twist": 90},
          "ankle": {"updown": 45, "sideways": 25},
          "waist": {"twist": 45, "forward": 60, "back": 30, "sideways": 30},
          "lean": 45, "facing": 45}
# The grip as the hand's own motions, in the hand's axes (the shaft along -Z, out of the thumb side, at rest):
#   turn  about the arm's length (Y): the forearm turning (pronation); R6 has no forearm, so it shows in the grip
#   tilt  about the palm's normal (X): the head up toward the forearm or down (the wrist bending sideways, 30)
#   roll  about the shaft (Z): the wrist bending toward the palm or the back of the hand (70)
# R15 turns and bends at RightWrist (and its forearm at RightElbow), so there the tool only sits still in the fist.
GRIP = {"R6": {"turn": 90, "tilt": 30, "roll": 70},
        "R15": {"turn": 20, "tilt": 20, "roll": 20}}
GRIP_GAP = 0.05
REVERSE, TURNING, TIP_MOVING = 120.0, 2.0, 0.07
SNAP_SHARE, WOBBLE_SHARE, WOBBLE_MIN, FAST_CYCLE = 0.5, 0.4, 2.0, 16
GAIT_CYCLE, GAITS = 24, ("walk", "jog", "run", "sprint")     # a gait loop (by name) up to 24 frames is a fast cycle too (2026-12-21)
FEET_NEAR, FEET_SLIDE, FEET_SINK = 0.03, 0.01, 0.1
GROUND = 0.05                       # a corner of a held tool more than this under the floor is in it (studs)
GROUND_HIT, GROUND_LEAD = "GroundHit", 1.0      # the marker of a blow into the ground, and how many frames early or late it may sit
IN_AIR = ("air", "airborne", "aerial", "midair", "jump", "jumping", "fall", "falling")      # words of a clip that plays in the air
FAST = 0.25         # a tool counts as moving fast above this share of its top speed (edge / pommel checks)
CONTACTS = ("Hit", "Release")       # contact markers: a blow's Hit, a gun's or a bow's shot (Release)
FIST = {"R6": 0.75, "R15": 0.45}    # a fist's reach round its grip point (studs)
TWO_GRIP = 0.25                     # a two-handed hold: the other hand's grip point within this of the "two_handed" stretch
ALLOW = 0.2                         # during a two-handed hold the off arm may sink this deep into the torso where no view sees it
SEAM_VIEWS = {"front": (0.0, 0.0), "side": (90.0, 0.0), "3/4": (45.0, 22.0), "back": (180.0, 0.0)}   # as view4.py
JOINT_KIND = {"Neck": "neck", "Left Shoulder": "shoulder", "Right Shoulder": "shoulder", "Left Hip": "hip", "Right Hip": "hip",
              "LeftShoulder": "shoulder", "RightShoulder": "shoulder", "LeftHip": "hip", "RightHip": "hip", "LeftElbow": "elbow",
              "RightElbow": "elbow", "LeftKnee": "knee", "RightKnee": "knee", "LeftWrist": "wrist", "RightWrist": "wrist",
              "LeftAnkle": "ankle", "RightAnkle": "ankle", "Waist": "waist"}
TOOL_DEFAULT = {"part": "Handle", "head": [0, 0, -2.45], "tips": {"U": [0, 1.3, -2.25], "D": [0, -1.3, -2.25]}, "butt": [0, 0, 1.29],
                "shaft": [0, 0, -1], "plane_normal": [1, 0, 0]}


# ---------------------------------------------------------------------------------------------- setup
def setup(path, prop=None):
    """rigs of a pack or a bake, with the prop's joint C0 / C1 filled in so pose() places it, and every clip's KeyframeMarkers in
    "markers" (a bake keeps its own; a pack's are read here)"""
    if isinstance(prop, str):
        prop = json.load(open(prop))
    rigs = JC.load(path)
    marks = read_markers(path) if path.lower().endswith(".rbxmx") else {}
    for r in rigs:
        for pj in (prop or {}).get("joints", []):
            for j in r["joints"]:
                if j["part1"] == pj["part1"]:
                    c0 = pj["c0"][r["rig"]] if isinstance(pj["c0"], dict) else pj["c0"]
                    j["c0"], j["c1"] = c0, pj["c1"]
        r["prop"] = prop
        for a in r["animations"]:
            if a.get("markers") is None:
                a["markers"] = marks.get((r["label"], a["name"]), [])
    return rigs


def read_markers(path):
    """{(group label, clip name): [{"name", "time"}]}: the KeyframeMarkers of a pack (.rbxmx), its groups labelled as
    joint_check.load_pack labels them"""
    import xml.etree.ElementTree as ET

    def value(it, tag, name):
        p = it.find("Properties")
        return next((e for e in p if e.tag == tag and e.get("name") == name), None) if p is not None else None

    out = {}

    def walk(item, where):
        nm = value(item, "string", "Name")
        nm = nm.text if nm is not None and nm.text is not None else ""
        if item.get("class") == "KeyframeSequence":
            label = "/".join([w for w in where if w and w not in ("AnimKit", "Packs")]) or os.path.basename(path)
            ms = []
            for kf in item.findall("Item"):
                if kf.get("class") != "Keyframe":
                    continue
                t = float(value(kf, "float", "Time").text)
                for mk in kf.findall("Item"):
                    if mk.get("class") == "KeyframeMarker":
                        n = value(mk, "string", "Name")
                        ms.append({"name": n.text if n is not None and n.text is not None else "", "time": t})
            out[(label, nm)] = ms
            return
        for ch in item.findall("Item"):
            walk(ch, where + [nm])

    for top in ET.parse(path).getroot().findall("Item"):
        walk(top, [])
    return out


def marker_frame(m, fps):
    """the frame a marker sits on. Its time is stored rounded (0.333333 s would read as frame 9.99999), so less than a hundredth of a
    frame off a whole frame is that frame, as an int; a marker really between two frames stays a float"""
    f = float(m["time"]) * fps
    return int(round(f)) if abs(f - round(f)) < 0.01 else f


def contacts(anim):
    """the clip's contact frames (sorted): its HitFrame attribute or, without one, its Hit markers; its Release markers (a gun's or
    a bow's shot); frame 0 of a reaction clip (React in its name: it starts at the blow it reacts to)"""
    fps = anim["fps"]
    hf = anim.get("attributes", {}).get("HitFrame")
    ms = anim.get("markers") or []
    out = [float(hf)] if hf is not None else [float(marker_frame(m, fps)) for m in ms if m.get("name") == "Hit"]
    out += [float(marker_frame(m, fps)) for m in ms if m.get("name") == "Release"]
    if "React" in anim.get("name", ""):
        out.append(0.0)
    return sorted(set(out))


def main_contact(anim):
    """(frame, kind) of the contact a strike leads into: the HitFrame attribute, else the first Hit marker, else the first Release
    marker; (None, None) if the clip has none. A whole frame stays an int (as the HitFrame attribute always was)"""
    hf = anim.get("attributes", {}).get("HitFrame")
    if hf is not None:
        return int(round(float(hf))), "Hit"
    ms = sorted(anim.get("markers") or [], key=lambda m: float(m["time"]))
    for kind in CONTACTS:
        for m in ms:
            if m.get("name") == kind:
                return marker_frame(m, anim["fps"]), kind
    return None, None


def near_contact(f, hits):
    """frame f is within 2 frames of a contact (hits: a list of frames, one frame, or None)"""
    if hits is None:
        return False
    if not isinstance(hits, (list, tuple)):
        hits = [hits]
    return any(abs(f - h) <= 2 for h in hits)


def hold_state(rig, W):
    """how the hands hold the tool in pose W, for the prop's "grip_parts" / "two_handed" (None for a prop without them): the grip
    points, the tool parts each hand closes round, and whether the other hand holds the "two_handed" stretch (a two-handed hold)"""
    prop = rig.get("prop") or {}
    tool = prop.get("tool") or {}
    if "grip_parts" not in tool and "two_handed" not in tool:
        return None
    r6 = rig["rig"] == "R6"

    def fist(h):
        return {h} if r6 else {h, h.replace("Hand", "LowerArm")}
    holders, grip, c0 = {}, {}, {}
    for j in rig["joints"]:
        if JC.kind(j) == "prop" and j["part0"] in W and j["part1"] in W and j.get("c0") is not None:
            holders[j["part1"]] = j["part0"]
            c0[j["part0"]] = JC.cf(j["c0"])[:3, 3]
            grip[j["part0"]] = (W[j["part0"]] @ JC.cf(j["c0"]))[:3, 3]
    tp = tool.get("part", "Handle")
    main = holders.get(tp)
    st = {"grip": grip, "fist": FIST[rig["rig"]], "two": False, "gap": None, "main": main, "off": None, "parts": {},
          "fist_of": {}, "allow": None}
    for h in list(grip):
        for p in fist(h):
            st["fist_of"][p] = h
    th = tool.get("two_handed")
    if th and main is not None:
        side = "Left" if "Right" in main else "Right"
        off = ("%s Arm" % side) if r6 else ("%sHand" % side)
        if off in W:
            g = c0[main] * np.array([-1.0, 1.0, 1.0])               # the main grip mirrored onto the other hand
            go = (W[off] @ np.r_[g, 1.0])[:3]
            M = W[tp]
            a = (M @ np.r_[np.asarray(th["from"], float), 1.0])[:3]
            b = (M @ np.r_[np.asarray(th["to"], float), 1.0])[:3]
            u = np.clip(np.dot(go - a, b - a) / max(float(np.dot(b - a, b - a)), 1e-9), 0.0, 1.0)
            gap = float(np.linalg.norm(go - (a + u * (b - a))))
            st.update(gap=gap, off=off, two=gap <= TWO_GRIP)
            if st["two"]:
                grip[off] = go
                for p in fist(off):
                    st["fist_of"][p] = off
                st["allow"] = (("%s Arm" % side) if r6 else ("%sLowerArm" % side), "Torso" if r6 else "UpperTorso")
    two_parts = set()
    for q in prop.get("parts", []):
        w = q["name"] if q["name"] in holders else q.get("with", "Handle")
        if w == tp:
            two_parts.add("tool:" + q["name"])
    for q in prop.get("parts", []):
        if q["name"] not in tool.get("grip_parts", []):
            continue
        w = q["name"] if q["name"] in holders else q.get("with", "Handle")
        hs = [holders[w]] if w in holders else []
        if st["two"] and "tool:" + q["name"] in two_parts:
            hs.append(st["off"])
        st["parts"]["tool:" + q["name"]] = hs
    return st


def hold_filter(hold, a, b, pa, pb):
    """the points of (a, b) left once a fist round its grip parts, and two fists on one handle pressed together, are taken out"""
    hands = []
    for t, o in ((a, b), (b, a)):
        for h in hold["parts"].get(t, []):
            if hold["fist_of"].get(o) == h:
                hands.append(h)
    fa, fb = hold["fist_of"].get(a), hold["fist_of"].get(b)
    if hold["two"] and fa is not None and fb is not None and fa != fb:
        hands += [fa, fb]
    if not hands:
        return pa, pb

    def keep(P):
        if not len(P):
            return P
        m = np.zeros(len(P), bool)
        for h in set(hands):
            m |= np.linalg.norm(P - hold["grip"][h], axis=1) <= hold["fist"]
        return P[~m]
    return keep(pa), keep(pb)


def seam_seen(boxes, a, b, step=0.05, eps=0.02):
    """the views (front, side, 3/4, back) that see the seam where part a sinks into part b: the line where their surfaces cross,
    taken just outside both, is seen from a view if no part's box lies between it and the camera"""
    seam = []
    for p, q in ((a, b), (b, a)):
        (Mp, sp), (Mq, sq) = boxes[p], boxes[q]
        L = grid(sp, step)
        hp = sp / 2
        on = np.any(np.abs(np.abs(L) - hp) < 1e-6, axis=1)          # the surface points of p
        L = L[on]
        P = L @ Mp[:3, :3].T + Mp[:3, 3]
        d = depth_in(P, Mq, sq)
        k = (d > 0) & (d <= 2 * step)                               # inside q, next to q's surface: at the crossing
        if not k.any():
            continue
        L, P, d = L[k], P[k], d[k]
        idx = np.arange(len(L))
        ax = np.argmax(np.abs(L) / hp, axis=1)                      # p's face there: its outward normal
        na = np.zeros_like(L)
        na[idx, ax] = np.sign(L[idx, ax])
        na = na @ Mp[:3, :3].T
        Q = (P - Mq[:3, 3]) @ Mq[:3, :3]                            # q's nearest face: its outward normal
        bx = np.argmin(sq / 2 - np.abs(Q), axis=1)
        nb = np.zeros_like(Q)
        nb[idx, bx] = np.sign(Q[idx, bx])
        nb = nb @ Mq[:3, :3].T
        seam.append(P + na * eps + nb * (d[:, None] + eps))
    if not seam:
        return []
    S = np.concatenate(seam)
    seen = []
    for view, (yaw, el) in SEAM_VIEWS.items():
        yr, er = np.radians(yaw), np.radians(el)
        v = np.array([np.sin(yr) * np.cos(er), np.sin(er), -np.cos(yr) * np.cos(er)])   # toward the camera
        free = np.ones(len(S), bool)
        for n, (M, size) in boxes.items():
            h = np.asarray(size, float) / 2
            o = (S - M[:3, 3]) @ M[:3, :3]
            dv = v @ M[:3, :3]
            inside = np.all(np.abs(o) < h, axis=1)
            par = np.abs(dv) < 1e-9
            with np.errstate(divide="ignore", invalid="ignore"):
                t1 = (-h - o) / np.where(par, 1.0, dv)
                t2 = (h - o) / np.where(par, 1.0, dv)
            lo = np.where(par, np.where(np.abs(o) <= h, -np.inf, np.inf), np.minimum(t1, t2))
            hi = np.where(par, np.where(np.abs(o) <= h, np.inf, -np.inf), np.maximum(t1, t2))
            tn, tf = lo.max(axis=1), hi.min(axis=1)
            free &= ~(inside | ((tn <= tf) & (tf > 1e-6)))
        if free.any():
            seen.append(view)
    return seen


def rotvec(R):
    """3x3 -> rotation vector (radians)"""
    c = np.clip((np.trace(R) - 1) / 2, -1, 1)
    a = np.arccos(c)
    if a < 1e-9:
        return np.zeros(3)
    v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    s = np.linalg.norm(v)
    if s < 1e-9:                      # 180 degrees: the axis from the symmetric part
        w, V = np.linalg.eigh((R + R.T) / 2)
        return V[:, int(np.argmax(w))] * a
    return v / s * a


def twist(R, axis):
    """signed twist (degrees) of rotation R about a unit axis (swing-twist split)"""
    q = JC.quat(R)
    if q[0] < 0:
        q = -q
    return float(np.degrees(2 * np.arctan2(float(np.dot(q[1:], axis)), q[0])))


def swing_to(a, b):
    """the smallest rotation taking unit vector a to unit vector b"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    v, c = np.cross(a, b), float(np.clip(np.dot(a, b), -1, 1))
    s = np.linalg.norm(v)
    if s < 1e-9:
        return np.eye(3) if c > 0 else -np.eye(3) + 2 * np.outer(np.array([1.0, 0, 0]), [1.0, 0, 0])
    k = v / s
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + s * K + (1 - c) * K @ K


def arm_twist(M, side):
    """the upper arm's twist about its own length (degrees), measured against the arm swung there without twisting from a
    reference forward-down-out. The usual split (swing from straight down) is undefined for an arm straight up and reads a
    natural overhead arm (raised forward, thumb behind) as twisted 90-180; from this reference the only undefined direction is
    up, back and across behind the head, which no arm reaches. For a hanging arm both give the same number. Measured on plain
    raises: forward 90 -> 15, forward 180 -> 41, out to the side 90 -> 48; joint_angles keeps the smaller of the two splits."""
    down = np.array([0.0, -1.0, 0.0])
    d0 = np.array([0.3 * side, -0.5, -0.8])
    d0 /= np.linalg.norm(d0)
    f0 = swing_to(down, d0) @ np.array([0.0, 0.0, -1.0])
    d = M @ down
    fe = swing_to(d0, d) @ f0
    f = M @ np.array([0.0, 0.0, -1.0])
    return float(np.degrees(np.arctan2(np.dot(np.cross(fe, f), d), np.dot(fe, f))))


def wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def euler_yxz(M):
    """M = Ry(yaw) Rx(pitch) Rz(roll) -> degrees (yaw toward +Y turns -Z to -X: the character's left; pitch up; roll to the left)"""
    pitch = np.degrees(np.arcsin(np.clip(-M[1, 2], -1, 1)))
    yaw = np.degrees(np.arctan2(M[0, 2], M[2, 2]))
    roll = np.degrees(np.arctan2(M[1, 0], M[1, 1]))
    return yaw, pitch, roll


def euler_xyz(M):
    """M = Rx(a) Ry(b) Rz(c) -> degrees"""
    b = np.degrees(np.arcsin(np.clip(M[0, 2], -1, 1)))
    a = np.degrees(np.arctan2(-M[1, 2], M[2, 2]))
    c = np.degrees(np.arctan2(-M[0, 1], M[0, 0]))
    return a, b, c


def deg(x):
    return float(np.degrees(x))


# ---------------------------------------------------------------------------------------------- geometry
def part_boxes(rig, W):
    """name -> (4x4, size) of every body part and tool part placed in W"""
    out = {}
    vis = VISIBLE.get(rig["rig"], {})
    for n, p in rig["parts"].items():
        if n != JC.ROOT_PART and n in W:
            out[n] = (W[n], np.asarray(vis.get(n, p["size"]), float))
    for q in (rig.get("prop") or {}).get("parts", []):
        on = q["name"] if q["name"] in W else q.get("with", "Handle")
        if on in W:
            out["tool:" + q["name"]] = (W[on] if q["name"] in W else W[on] @ JC.cf(q.get("cf", [0, 0, 0])), np.asarray(q["size"], float))
    return out


_GRIDS = {}


def grid(size, step=0.15):
    key = tuple(np.round(size, 4))
    if key not in _GRIDS:
        axes = [np.linspace(-s / 2, s / 2, max(2, int(np.ceil(s / step)) + 1)) for s in size]
        _GRIDS[key] = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
    return _GRIDS[key]


def depth_in(points, M, size):
    """how far each point (N,3) is inside the box (M, size); 0 outside"""
    q = (points - M[:3, 3]) @ M[:3, :3]
    h = size / 2
    inside = np.all(np.abs(q) < h, axis=1)
    d = np.min(h - np.abs(q), axis=1)
    return np.where(inside, d, 0.0)


def pairs_for(rig, names):
    """(a, b, joint point name or None, near radius) for every pair the clipping rule checks"""
    jointed = {}
    for j in rig["joints"]:
        if JC.kind(j) == "body":
            jointed[frozenset((j["part0"], j["part1"]))] = j
    body = [n for n in names if not n.startswith("tool:")]
    tool = [n for n in names if n.startswith("tool:")]
    hold = HOLDING.get(rig["rig"])
    out = []
    for i, a in enumerate(body):
        for b in body[i + 1:]:
            j = jointed.get(frozenset((a, b)))
            if j is not None and j["name"] not in NEAR[rig["rig"]]:
                continue          # a hinge (elbow, knee, wrist, ankle, waist): its overlap is the bend, which the limits check
            out.append((a, b, j, NEAR[rig["rig"]][j["name"]] if j else 0.0))
    held = {"tool:" + j["part1"]: j["part0"] for j in rig["joints"] if JC.kind(j) == "prop"}   # a tool part jointed to a hand
    prop = rig.get("prop") or {}
    wear = {}                                                       # "worn": a gauntlet goes round the arm that wears it (like the forearm, it meets its own upper arm at a bent elbow)
    for q in prop.get("parts", []):
        if q["name"] in ((prop.get("tool") or {}).get("worn") or []):
            h = held.get("tool:" + q["name"]) or held.get("tool:" + q.get("with", "Handle"))
            if h:
                wear["tool:" + q["name"]] = {h, h.replace("Hand", "LowerArm"), h.replace("Hand", "UpperArm")}
        if q["name"] in ((prop.get("tool") or {}).get("beside") or []):     # "beside": a bow's string lies along the arm that holds the bow
            h = held.get("tool:" + q.get("with", "Handle"))
            if h:
                wear["tool:" + q["name"]] = {h, h.replace("Hand", "LowerArm")}
    for t in tool:
        for b in body:
            if (b == hold and t == "tool:Handle") or held.get(t) == b or b in wear.get(t, ()):
                continue
            out.append((t, b, None, 0.0))
    return out


def clipping(rig, boxes, pairs, W, hold=None):
    """{pair label: depth} for one pose; hold (hold_state): a fist round its grip parts, two fists on one handle, are not clipping"""
    res = {}
    pts = {n: (grid(s) @ M[:3, :3].T) + M[:3, 3] for n, (M, s) in boxes.items()}
    for a, b, j, near in pairs:
        if a not in boxes or b not in boxes:
            continue
        pa, pb = pts[a], pts[b]
        if j is not None:
            P = W[j["part0"]] @ JC.cf(j["c0"])
            jp = P[:3, 3]
            pa = pa[np.linalg.norm(pa - jp, axis=1) > near]
            pb = pb[np.linalg.norm(pb - jp, axis=1) > near]
        if hold is not None:
            pa, pb = hold_filter(hold, a, b, pa, pb)
        d = 0.0
        if len(pa):
            d = max(d, float(depth_in(pa, *boxes[b]).max()))
        if len(pb):
            d = max(d, float(depth_in(pb, *boxes[a]).max()))
        if d > 0:
            res["%s / %s" % (a.replace("tool:", "pick "), b.replace("tool:", "pick "))] = d
    return res


# ---------------------------------------------------------------------------------------------- per joint angles
def joint_angles(rig, anim, t):
    """{joint: {measure: degrees}} for one time"""
    out = {}
    for j in rig["joints"]:
        if JC.kind(j) != "body" or j["name"] not in JOINT_KIND:
            continue
        C0 = JC.cf(j["c0"])[:3, :3]
        T = JC.at(anim, j["part1"], t)[:3, :3]
        M = C0 @ T @ C0.T                       # the turn from rest, in the parent part's axes
        k = JOINT_KIND[j["name"]]
        side = -1.0 if j["name"].startswith("Left") else 1.0
        d = M @ np.array([0.0, -1.0, 0.0])      # where the child part's length points (down at rest)
        if k == "neck":
            yaw, pitch, roll = euler_yxz(M)
            out[j["name"]] = {"turn": abs(yaw), "up": max(0.0, pitch), "down": max(0.0, -pitch), "tilt": abs(roll)}
        elif k == "shoulder":
            out[j["name"]] = {"back": deg(np.arcsin(np.clip(max(0.0, d[2]), 0, 1))),
                              "across": deg(np.arcsin(np.clip(max(0.0, -side * d[0]), 0, 1))),
                              # the smaller of the two splits: a twist counts only if no plain way of raising the arm gets there
                              "twist": min(abs(twist(M, np.array([0.0, -1.0, 0.0]))), abs(arm_twist(M, side)))}
        elif k == "hip":
            out[j["name"]] = {"forward": deg(np.arctan2(-d[2], -d[1])) if d[2] < 0 else 0.0,
                              "back": deg(np.arctan2(d[2], -d[1])) if d[2] > 0 else 0.0,
                              "out": deg(np.arcsin(np.clip(max(0.0, side * d[0]), 0, 1))),
                              "across": deg(np.arcsin(np.clip(max(0.0, -side * d[0]), 0, 1))),
                              "twist": abs(twist(M, np.array([0.0, -1.0, 0.0])))}
        elif k == "elbow":
            out[j["name"]] = {"bend": deg(np.arccos(np.clip(-d[1], -1, 1))),
                              "backwards": deg(np.arctan2(d[2], -d[1])) if d[2] > 0 else 0.0,
                              "sideways": deg(np.arcsin(np.clip(abs(d[0]), 0, 1))),
                              "twist": abs(twist(M, np.array([0.0, -1.0, 0.0])))}
        elif k == "knee":
            out[j["name"]] = {"bend": deg(np.arccos(np.clip(-d[1], -1, 1))),
                              "backwards": deg(np.arctan2(-d[2], -d[1])) if d[2] < 0 else 0.0,
                              "sideways": deg(np.arcsin(np.clip(abs(d[0]), 0, 1))),
                              "twist": abs(twist(M, np.array([0.0, -1.0, 0.0])))}
        elif k == "wrist":
            out[j["name"]] = {"updown": deg(np.arcsin(np.clip(abs(d[0]), 0, 1))), "sideways": deg(np.arcsin(np.clip(abs(d[2]), 0, 1))),
                              "twist": abs(twist(M, np.array([0.0, -1.0, 0.0])))}
        elif k == "ankle":
            a, b, c = euler_xyz(M)
            out[j["name"]] = {"updown": abs(a), "sideways": max(abs(b), abs(c))}
        elif k == "waist":
            yaw, pitch, roll = euler_yxz(M)
            out[j["name"]] = {"twist": abs(yaw), "forward": max(0.0, -pitch), "back": max(0.0, pitch), "sideways": abs(roll)}
    return out


def over_limits(angles):
    """[(joint, measure, value, limit)] past their limits"""
    bad = []
    for jn, ms in angles.items():
        lim = LIMITS[JOINT_KIND[jn]]
        for m, v in ms.items():
            if m in lim and v > lim[m] + 1e-6:
                bad.append((jn, m, v, lim[m]))
    return bad


# ---------------------------------------------------------------------------------------------- the measure
def times_of(anim, per_frame=1):
    n = int(round(anim["length"] * anim["fps"]))
    k = np.arange((n if anim.get("loop") else n + 1) * per_frame) / per_frame
    return k, k / anim["fps"]


def measure(rig, anim, prop=None, attack=None):
    prop = prop if prop is not None else rig.get("prop")
    tool = dict(TOOL_DEFAULT, **((prop or {}).get("tool") or {})) if prop else None
    fps = anim["fps"]
    k, t = times_of(anim)
    n = len(k)
    loop = bool(anim.get("loop"))
    attrs = anim.get("attributes", {})
    hit, hit_kind = main_contact(anim)
    hits = contacts(anim)
    hitp = attrs.get("HitPoint") if attack is None else attack
    rec = {"rig": rig["rig"], "anim": anim["name"], "frames": n, "loop": loop, "hit": hit, "hit_kind": hit_kind, "contacts": hits}
    W = [JC.pose(rig, anim, x) for x in t]
    names = None
    clip_rows, lim_rows, grip_rows, head_rows, lean_rows = [], [], [], [], []
    hold_rows, allow_rows, seen_rows = [], [], []
    torso = "Torso" if rig["rig"] == "R6" else "UpperTorso"
    hold = HOLDING[rig["rig"]]
    tool_pts = {"head": [], "butt": [], "tips": {}, "n": [], "shaft": []}
    for i, w in enumerate(W):
        boxes = part_boxes(rig, w)
        if names is None:
            names = list(boxes)
            pairs = pairs_for(rig, names)
        hs = hold_state(rig, w)
        c = clipping(rig, boxes, pairs, w, hs)
        if hs is not None:
            hold_rows.append({"frame": int(k[i]), "two": hs["two"], "gap": hs["gap"]})
            if hs["allow"]:
                for lab in ("%s / %s" % hs["allow"], "%s / %s" % hs["allow"][::-1]):
                    d = c.get(lab)
                    if d is not None and CLIP < d <= ALLOW:
                        seen = seam_seen(boxes, *hs["allow"])
                        if seen:
                            seen_rows.append({"frame": int(k[i]), "depth": d, "pair": lab, "views": seen})
                        else:
                            allow_rows.append({"frame": int(k[i]), "depth": d, "pair": lab})
                            del c[lab]
        worst = max(c.items(), key=lambda kv: kv[1]) if c else ("", 0.0)
        clip_rows.append({"frame": int(k[i]), "depth": worst[1], "pair": worst[0], "all": c})
        ang = joint_angles(rig, anim, t[i])
        lim_rows.append({"frame": int(k[i]), "angles": ang, "over": over_limits(ang)})
        up = w[torso][:3, :3] @ np.array([0.0, 1, 0])
        lean_rows.append(deg(np.arccos(np.clip(up[1], -1, 1))))
        f = w["Head"][:3, :3] @ np.array([0.0, 0, -1])
        yaw_head = deg(np.arctan2(-f[0], -f[2]))       # + = toward the character's left
        face = [abs(wrap(yaw_head))]
        if hitp is not None:
            hp = np.asarray(hitp, float)
            face.append(abs(wrap(yaw_head - deg(np.arctan2(-hp[0], -hp[2])))))
        head_rows.append({"yaw": yaw_head, "against": min(face), "front": face[0]})
        if tool and tool["part"] in w:
            M = w[tool["part"]]
            P = lambda v: (M @ np.r_[np.asarray(v, float), 1.0])[:3]
            tool_pts["head"].append(P(tool["head"]))
            tool_pts["butt"].append(P(tool["butt"]))
            for nm, v in tool["tips"].items():
                tool_pts["tips"].setdefault(nm, []).append(P(v))
            tool_pts["n"].append(M[:3, :3] @ np.asarray(tool["plane_normal"], float))
            tool_pts["shaft"].append(M[:3, :3] @ np.asarray(tool["shaft"], float))
            G = JC.at(anim, tool["part"], t[i])
            R = G[:3, :3]
            s = R @ np.asarray(tool["shaft"], float)
            a0 = np.asarray(tool["shaft"], float)
            turn, tilt, roll = euler_yxz(R)      # R = Ry(turn) Rx(tilt) Rz(roll), in the hand's axes
            grip_rows.append({"gap": float(np.linalg.norm(G[:3, 3])), "thumb": bool(np.dot(s, a0) > 0), "turn": turn, "tilt": tilt,
                              "roll": roll})
    rec["clip"] = clip_rows
    rec["hold"] = hold_rows
    rec["allow"] = allow_rows
    rec["allow_seen"] = seen_rows
    rec["limits"] = lim_rows
    rec["lean"] = lean_rows
    rec["head"] = head_rows
    rec["grip"] = grip_rows
    rec["smooth"] = smooth(rig, anim, k, t, hits, loop, tool_pts)
    rec["snaps"], rec["wobbles"] = relative(rig, anim, t, hits, loop, tool_pts)
    rec["phases"] = phases(anim, k, tool_pts, hit, loop, hitp) if tool_pts["head"] else None
    rec["edge"] = edge(tool_pts, rec["phases"], hit) if tool_pts["head"] and tool.get("cuts", True) else None
    rec["feet"] = feet(rig, anim)
    rec["floor"] = tool_floor(rig, anim, W)
    rec["seam"] = seam(rig, anim) if loop else None
    rec["look"] = look(rig, anim)
    gap = 0.0
    for j in rig["joints"]:
        if JC.kind(j) == "body":
            g, top = JC.gaps(anim, j["part1"], t)
            gap = max(gap, float(top), float(np.max(g)))
    rec["joint_gap"] = gap
    return rec


def ang_vel(Ra, Rb):
    return np.degrees(rotvec(Rb @ Ra.T))


def smooth(rig, anim, k, t, hit, loop, tool_pts):
    """reversals: per joint the frames where its turning direction flips by more than REVERSE within 2 frames"""
    n = len(t)
    idx = list(range(n)) + ([0, 1, 2] if loop else [])
    rows = []
    for j in rig["joints"]:
        if JC.kind(j) == "root":
            continue
        C0 = JC.cf(j["c0"])[:3, :3] if j.get("c0") is not None else np.eye(3)
        Rs = [C0 @ JC.at(anim, j["part1"], t[i] if i < n else t[i % n])[:3, :3] @ C0.T for i in range(n)]
        R = [Rs[i] for i in idx]
        w = [ang_vel(R[i], R[i + 1]) for i in range(len(R) - 1)]
        rows += reversals(j["name"], w, TURNING, hit, n, loop)
    if tool_pts["head"]:
        for nm, pts in [("tool head", tool_pts["head"])] + [("tool tip " + a, p) for a, p in tool_pts["tips"].items()]:
            P = [pts[i % n] for i in idx]
            v = [np.asarray(P[i + 1]) - np.asarray(P[i]) for i in range(len(P) - 1)]
            rows += reversals(nm, v, TIP_MOVING, hit, n, loop)
    return rows


def relative(rig, anim, t, hit, loop, tool_pts):
    """snaps and wobbles per joint (and tool point), measured against the joint's own top speed / biggest change in the clip"""
    n = len(t)
    idx = list(range(n)) + ([0, 1, 2] if loop else [])
    snaps, wobs = [], []

    def one(name, w, floor, wfloor):
        w = [np.asarray(x, float) for x in w]
        top = max((float(np.linalg.norm(x)) for x in w), default=0.0)
        fast = max(floor, SNAP_SHARE * top)
        snaps.extend(reversals(name, w, fast, hit, n, loop, ease=fast))
        m = n if loop else n - 1                      # the frame steps of the clip itself (a loop's wrap included)
        a = [w[i + 1] - w[i] for i in range(min(m, len(w) - 1))]
        ta = max((float(np.linalg.norm(x)) for x in a), default=0.0)
        thr = max(wfloor, WOBBLE_SHARE * ta)
        for i in range(len(a) - (0 if loop else 1)):
            p, q = a[i], a[(i + 1) % len(a)]
            if np.linalg.norm(p) > thr and np.linalg.norm(q) > thr:
                c = np.dot(p, q) / (np.linalg.norm(p) * np.linalg.norm(q))
                if deg(np.arccos(np.clip(c, -1, 1))) > REVERSE:
                    f = (i + 2) % n
                    if near_contact(f, hit):
                        continue
                    wobs.append({"part": name, "frame": int(f), "change": round(float(min(np.linalg.norm(p), np.linalg.norm(q))), 3)})

    for j in rig["joints"]:
        if JC.kind(j) == "root":
            continue
        C0 = JC.cf(j["c0"])[:3, :3] if j.get("c0") is not None else np.eye(3)
        Rs = [C0 @ JC.at(anim, j["part1"], t[i] if i < n else t[i % n])[:3, :3] @ C0.T for i in range(n)]
        R = [Rs[i] for i in idx]
        one(j["name"], [ang_vel(R[i], R[i + 1]) for i in range(len(R) - 1)], TURNING, WOBBLE_MIN)
    if tool_pts["head"]:
        for nm, pts in [("tool head", tool_pts["head"])] + [("tool tip " + a, p) for a, p in tool_pts["tips"].items()]:
            P = [pts[i % n] for i in idx]
            one(nm, [np.asarray(P[i + 1]) - np.asarray(P[i]) for i in range(len(P) - 1)], TIP_MOVING, TIP_MOVING)
    return snaps, wobs


def reversals(name, w, fast, hit, n, loop, ease=None):
    """direction flips of more than REVERSE within 2 frames, both steps faster than `fast`. With `ease` (snaps): a flip over 2
    frames counts only if the step between is faster than `ease` too, i.e. the part never slowed down to turn round. A sine swing
    sampled 30 times a second always slows below half its top speed on the step at or next to its turning point (for any cycle
    of 7 frames or more), so a smooth turnaround never counts, wherever it falls between two frames."""
    out = []
    for i in range(len(w)):
        if i >= n - (0 if loop else 1):
            break
        a = w[i]
        if np.linalg.norm(a) <= fast:
            continue
        for d in (1, 2):
            if i + d >= len(w):
                break
            b = w[i + d]
            if np.linalg.norm(b) <= fast:
                continue
            if d == 2 and ease is not None and np.linalg.norm(w[i + 1]) <= ease:
                continue
            c = np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))
            if deg(np.arccos(np.clip(c, -1, 1))) > REVERSE:
                f = (i + d) % n          # the frame the direction flips at
                if near_contact(f, hit):
                    continue
                out.append({"part": name, "frame": int(f), "turn": round(deg(np.arccos(np.clip(c, -1, 1))), 1),
                            "speed": round(float(min(np.linalg.norm(a), np.linalg.norm(b))), 3)})
                break
    return out


def phases(anim, k, tool_pts, hit, loop, hitp):
    """the strike of the tip that lands nearest the hit point (else the faster tip)"""
    tips = {nm: np.asarray(p) for nm, p in tool_pts["tips"].items()}
    if hit is not None and hitp is not None:
        nm = min(tips, key=lambda a: np.linalg.norm(tips[a][min(int(round(hit)), len(tips[a]) - 1)] - np.asarray(hitp, float)))
    else:
        nm = max(tips, key=lambda a: np.max(np.linalg.norm(np.diff(tips[a], axis=0), axis=1)))
    P = tips[nm]
    sp = np.linalg.norm(np.diff(P, axis=0), axis=1)          # studs per frame, between frame i and i+1
    out = {"tip": nm, "speed": [round(float(x), 4) for x in sp], "top": float(sp.max()) if len(sp) else 0.0}
    if hit is None or not len(sp):
        return out
    hk = int(np.floor(hit + 1e-9))                          # a marker's contact may fall between two frames
    top = int(np.argmax(sp[:hk + 1])) if hk + 1 <= len(sp) else int(np.argmax(sp))
    a = b = top
    half = sp[top] / 2
    while a > 0 and sp[a - 1] > half:
        a -= 1
    while b + 1 < len(sp) and sp[b + 1] > half:
        b += 1
    strike = b - a + 1                                      # steps faster than half the top speed
    calm = min(0.15 * sp[top], TIP_MOVING)                 # moving: past 15% of the top speed, or past 2 studs a second
    moving = [i for i in range(a) if sp[i] > calm]
    windup = a - (moving[0] if moving else a)            # from where the tip starts moving to the strike (a hold at the top counts)
    out.update({"strike_from": a, "strike_to": b + 1, "strike_frames": strike, "windup_frames": windup, "hit_after_strike": hit - (b + 1),
                "ok_strike": 2 <= strike <= 4, "ok_windup": windup > strike, "ok_hit": abs(hit - (b + 1)) <= 1})
    return out


def edge(tool_pts, ph, hit):
    """while the tool moves fast: the flat-side angle (0 = moving edge or point first) and the pommel leading"""
    H = np.asarray(tool_pts["head"])
    B = np.asarray(tool_pts["butt"])
    N = np.asarray(tool_pts["n"])
    S = np.asarray(tool_pts["shaft"])
    v = np.diff(H, axis=0)
    sp = np.linalg.norm(v, axis=1)
    if not len(sp):
        return {"rows": []}
    top = sp.max()
    rows = []
    strike = set(range(ph["strike_from"], ph["strike_to"])) if ph and "strike_from" in ph else set()
    for i in range(len(v)):
        if sp[i] < FAST * top or sp[i] < 1e-6:
            continue
        u = v[i] / sp[i]
        nn = (N[i] + N[i + 1]) / 2
        nn /= np.linalg.norm(nn)
        ss = (S[i] + S[i + 1]) / 2
        ss /= np.linalg.norm(ss)
        flat = deg(np.arcsin(np.clip(abs(float(u @ nn)), 0, 1)))
        pommel = float(u @ -ss)                       # moving along the shaft toward the butt: the pommel leads
        rows.append({"step": i, "strike": i in strike, "flat": round(flat, 1), "pommel": round(pommel, 2), "speed": round(float(sp[i]), 3)})
    return {"rows": rows}


def feet(rig, anim):
    """60 a second: sole corners on the floor must not move; nothing under the floor"""
    fps = anim["fps"]
    k, t = times_of(anim, 2)
    gs = float(anim.get("attributes", {}).get("GroundSpeed") or 0.0) / (2 * fps)   # studs per sample the floor moves back
    floor = -rig["rootHeight"]
    soles = [("Left Leg", 1.0), ("Right Leg", 1.0)] if rig["rig"] == "R6" else [("LeftFoot", 0.15), ("RightFoot", 0.15)]
    out = {"slide": [], "sink": 0.0, "sink_frame": None}
    prev = None
    for i, x in enumerate(t):
        W = JC.pose(rig, anim, x)
        now = {}
        for part, half in soles:
            M = W[part]
            for cx in (-0.5, 0.5):
                for cz in (-0.5, 0.5):
                    p = (M @ np.array([cx, -half, cz, 1.0]))[:3]
                    now[(part, cx, cz)] = p
                    if floor - p[1] > out["sink"]:
                        out["sink"], out["sink_frame"] = floor - p[1], float(k[i])
        if prev is not None:
            for part, half in soles:
                keys = [(part, cx, cz) for cx in (-0.5, 0.5) for cz in (-0.5, 0.5)]
                on = [key for key in keys if now[key][1] - floor <= FEET_NEAR and prev[key][1] - floor <= FEET_NEAR]
                moved = {}
                for key in on:
                    d = now[key] - prev[key]
                    d[2] -= gs
                    moved[key] = float(np.hypot(d[0], d[2]))
                # a heel roll is not a slide: a foot up on an edge or a corner that rolls or turns about a corner that holds still
                if on and len(on) < 4 and min(moved.values()) <= FEET_SLIDE:
                    out["rolls"] = out.get("rolls", 0) + sum(1 for key in on if moved[key] > FEET_SLIDE)
                    continue
                for key in on:
                    if moved[key] > FEET_SLIDE:
                        out["slide"].append({"frame": float(k[i]), "part": key[0], "slide": round(moved[key], 4)})
        prev = now
    return out


def on_floor_from(anim):
    """(frame, why): the frame from which the clip plays on the floor. 0 for most clips; the first Land marker of a clip that has
    one; None for a clip named for the air (IN_AIR) without one"""
    lands = [float(m["time"]) * anim["fps"] for m in anim.get("markers") or [] if m.get("name") == "Land"]
    if lands:
        return min(lands), "in the air until its Land marker"
    words = [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", anim.get("name") or "")]
    if any(w in IN_AIR for w in words):
        return None, "its name says it plays in the air"
    return 0.0, ""


def tool_floor(rig, anim, whole=None):
    """60 a second: how far the held tool's lowest corner is over the floor; the frames it is in it (more than GROUND under), and the
    ones of those a GroundHit marker allows. None without a tool. whole: the poses at the whole frames, if they are at hand"""
    fps, loop = anim["fps"], bool(anim.get("loop"))
    start, why = on_floor_from(anim)
    out = {"from": start, "why": why, "low": None, "low_at": None, "low_part": "", "in": [], "ground": [], "unused": []}
    if start is None:
        return out if (rig.get("prop") or {}).get("parts") else None
    k, t = times_of(anim, 2)
    corners = np.array([[x, y, z] for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)])
    rows = []                                               # (frame, height over the floor, part)
    for i, x in enumerate(t):
        if k[i] < start - 1e-6 or x > anim["length"] + 1e-9:
            continue
        w = whole[i // 2] if whole is not None and i % 2 == 0 else JC.pose(rig, anim, x)
        ys = [(float(((corners * size) @ M[1, :3]).min() + M[1, 3]) + rig["rootHeight"], nm[5:])
              for nm, (M, size) in part_boxes(rig, w).items() if nm.startswith("tool:")]
        if ys:
            y, part = min(ys)
            rows.append((float(k[i]), y, part))
    if not rows:
        return None
    f, y, part = min(rows, key=lambda r: r[1])
    out.update(low=y, low_at=f, low_part=part)
    # the stretches the tool is in the floor without a break (a loop's may run over its seam)
    runs, last = [], None
    for j, r in enumerate(rows):
        if r[1] < -GROUND:
            if last is None or j != last + 1:
                runs.append([])
            runs[-1].append(r)
            last = j
    if loop and len(runs) > 1 and runs[0][0] is rows[0] and runs[-1][-1] is rows[-1]:
        runs[0] = runs.pop() + runs[0]
    n = anim["length"] * fps
    hits = sorted(float(m["time"]) * fps for m in anim.get("markers") or [] if m.get("name") == GROUND_HIT)
    used = set()
    for run in runs:                                        # its samples follow each other, half a frame apart
        f0, end = run[0][0], (len(run) - 1) / 2.0
        after = lambda h: (h - f0 + GROUND_LEAD) % n - GROUND_LEAD if loop else h - f0       # frames after the stretch began
        mine = [h for h in hits if -GROUND_LEAD - 1e-6 <= after(h) <= end + GROUND_LEAD + 1e-6]
        used.update(mine)
        since = min(after(h) for h in mine) - GROUND_LEAD - 1e-6 if mine else end + 1.0
        out["in"] += [{"frame": r[0], "depth": -r[1], "part": r[2]} for j, r in enumerate(run) if j / 2.0 < since]
        ok = [r for j, r in enumerate(run) if j / 2.0 >= since]
        if ok:
            deep = min(ok, key=lambda r: r[1])
            out["ground"].append({"hit": min(mine, key=after), "from": ok[0][0], "to": ok[-1][0], "depth": -deep[1], "part": deep[2]})
    out["unused"] = [h for h in hits if h not in used]
    return out


def seam(rig, anim):
    """a loop: how far each joint jumps from the last frame into the first, and the change of turning speed there"""
    n = int(round(anim["length"] * anim["fps"]))
    t = lambda f: f / anim["fps"]
    worst = (0.0, "", 0.0, 0.0)
    for j in rig["joints"]:
        if JC.kind(j) == "root":
            continue
        A = JC.at(anim, j["part1"], t(n))[:3, :3]
        B = JC.at(anim, j["part1"], t(0))[:3, :3]
        jump = np.linalg.norm(ang_vel(A, B))
        w_end = ang_vel(JC.at(anim, j["part1"], t(n - 1))[:3, :3], A)
        w_start = ang_vel(B, JC.at(anim, j["part1"], t(1))[:3, :3])
        dv = float(np.linalg.norm(w_end - w_start))
        if jump + dv / 4 > worst[0] + worst[2] / 4:
            R = [JC.at(anim, j["part1"], t(i))[:3, :3] for i in range(n)]
            w = [ang_vel(R[i], R[i + 1]) for i in range(n - 1)]
            inner = max([float(np.linalg.norm(w[i + 1] - w[i])) for i in range(len(w) - 1)] or [0.0])
            worst = (float(jump), j["name"], dv, inner)
    return {"jump": round(worst[0], 2), "joint": worst[1], "speed_change": round(worst[2], 2), "inner_change": round(worst[3], 2)}


# ---------------------------------------------------------------------------------------------- summary
WARN_TILT = 20.0   # degrees the head may be tipped sideways before a person has to look at it
WARN_STEP = 0.35   # studs the body may move in 1/60 s before a person has to look at it


def look(rig, anim):
    """the two warnings: the head's sideways tilt against the horizon and the body's step, 60 times a second"""
    body = "Torso" if rig["rig"] == "R6" else "LowerTorso"
    n = max(1, int(round(anim["length"] * 60)))
    ts = [min(i / 60.0, anim["length"]) for i in range(n + 1)]
    W = [JC.pose(rig, anim, x) for x in ts]
    tilt = [deg(np.arcsin(np.clip(abs(w["Head"][1, 0]), 0, 1))) for w in W]
    step = [0.0] + [float(np.linalg.norm(b[body][:3, 3] - a[body][:3, 3])) for a, b in zip(W, W[1:])]
    return {"frames": [x * 60 / 2 for x in ts], "tilt": tilt, "step": step}


def looks(q):
    """-> the summary of look(): what has to be looked at"""
    f, a, b = q["frames"], q["tilt"], q["step"]
    i, j = int(np.argmax(a)), int(np.argmax(b))
    out = {"ok": True, "tilt": round(a[i], 1), "tilt_frame": round(f[i], 1), "step": round(b[j], 3), "step_frame": round(f[j], 1), "list": []}
    t = sorted(set(int(x) for x, v in zip(f, a) if v > WARN_TILT))
    d = sorted(set(int(x) for x, v in zip(f, b) if v > WARN_STEP))
    if t:
        out["list"].append("the head is tipped up to %.0f degrees sideways (at %g; over %d on %s)" % (a[i], round(f[i], 1), WARN_TILT, JC.spans(t)))
    if d:
        out["list"].append("the body jumps up to %.2f studs in 1/60 s (at %g; over %.2f on %s)" % (b[j], round(f[j], 1), WARN_STEP, JC.spans(d)))
    return out


def summarize(m):
    n = m["frames"]
    s = {}
    over = [r for r in m["clip"] if r["depth"] > CLIP]
    worst = max(m["clip"], key=lambda r: r["depth"])
    pairs = {}
    for r in m["clip"]:
        for p, d in r["all"].items():
            if d > CLIP:
                pairs.setdefault(p, []).append(r["frame"])
    s["clip"] = {"ok": not over, "frames_over": len(over), "pct": round(100.0 * len(over) / n, 1), "worst": round(worst["depth"], 3),
                 "worst_frame": worst["frame"], "worst_pair": worst["pair"],
                 "pairs": {p: JC.spans(f) for p, f in sorted(pairs.items(), key=lambda kv: -len(kv[1]))}}
    if m.get("allow"):
        fr = sorted(set(r["frame"] for r in m["allow"]))
        s["clip"]["allowance"] = {"frames": JC.spans(fr), "count": len(fr), "deepest": round(max(r["depth"] for r in m["allow"]), 3),
                                  "list": [(r["frame"], round(r["depth"], 3)) for r in m["allow"]]}
    if m.get("allow_seen"):
        s["clip"]["allowance_seen"] = {"frames": JC.spans(sorted(set(r["frame"] for r in m["allow_seen"]))),
                                       "list": [(r["frame"], round(r["depth"], 3), r["views"]) for r in m["allow_seen"]]}
    if m.get("hold"):
        two = [r["frame"] for r in m["hold"] if r["two"]]
        gaps = [r["gap"] for r in m["hold"] if r["gap"] is not None]
        s["hold"] = {"two_frames": JC.spans(two), "two_count": len(two), "frames": len(m["hold"]),
                     "gap_on": round(max([r["gap"] for r in m["hold"] if r["two"]] or [0.0]), 3),
                     "gap_min": round(min(gaps), 3) if gaps else None}
    lim = {}
    for r in m["limits"]:
        for jn, mname, v, L in r["over"]:
            e = lim.setdefault("%s %s" % (jn, mname), {"limit": L, "worst": 0.0, "frames": []})
            e["frames"].append(r["frame"])
            if v > e["worst"]:
                e["worst"], e["worst_frame"] = round(v, 1), r["frame"]
    lean_over = [i for i, v in enumerate(m["lean"]) if v > LIMITS["lean"]]
    if lean_over:
        lim["lean"] = {"limit": LIMITS["lean"], "worst": round(max(m["lean"]), 1), "frames": lean_over,
                       "worst_frame": int(np.argmax(m["lean"]))}
    s["limits"] = {"ok": not lim, "over": {k2: dict(v, frames=JC.spans(v["frames"])) for k2, v in lim.items()},
                   "frames_over": len(set(f for v in lim.values() for f in v["frames"])), "lean_max": round(max(m["lean"]), 1)}
    s["limits"]["pct"] = round(100.0 * s["limits"]["frames_over"] / n, 1)
    hd = [r["against"] for r in m["head"]]
    ho = [i for i, v in enumerate(hd) if v > LIMITS["facing"]]
    s["head"] = {"ok": not ho, "worst": round(max(hd), 1), "worst_frame": int(np.argmax(hd)), "frames": JC.spans(ho),
                 "pct": round(100.0 * len(ho) / n, 1)}
    if m["grip"]:
        G = GRIP[m["rig"]]
        bad = []
        for i, g in enumerate(m["grip"]):
            why = []
            if g["gap"] > GRIP_GAP:
                why.append("gap %.2f" % g["gap"])
            if not g["thumb"]:
                why.append("head out of the pinky side")
            if abs(g["turn"]) > G["turn"]:
                why.append("turn %.0f" % g["turn"])
            if abs(g["tilt"]) > G["tilt"]:
                why.append("tilt %.0f" % g["tilt"])
            if abs(g["roll"]) > G["roll"]:
                why.append("roll %.0f" % g["roll"])
            if why:
                bad.append((i, why))
        s["grip"] = {"ok": not bad, "frames": JC.spans([i for i, _ in bad]), "pct": round(100.0 * len(bad) / n, 1),
                     "gap_max": round(max(g["gap"] for g in m["grip"]), 3),
                     "tilt": [round(float(min(g["tilt"] for g in m["grip"])), 1), round(float(max(g["tilt"] for g in m["grip"])), 1)],
                     "turn": [round(float(min(g["turn"] for g in m["grip"])), 1), round(float(max(g["turn"] for g in m["grip"])), 1)],
                     "roll": [round(float(min(g["roll"] for g in m["grip"])), 1), round(float(max(g["roll"] for g in m["grip"])), 1)],
                     "pinky_frames": JC.spans([i for i, g in enumerate(m["grip"]) if not g["thumb"]]),
                     "examples": [(i, w) for i, w in bad[:3]]}
    if m["edge"]:
        rows = m["edge"]["rows"]
        flat = [r for r in rows if r["flat"] > 45]
        pom = [r for r in rows if r["pommel"] > 0.7]
        s["edge"] = {"ok": not [r for r in flat if r["strike"]] and not [r for r in pom if r["strike"]],
                     "flat_strike": JC.spans([r["step"] for r in flat if r["strike"]]),
                     "flat_fast": JC.spans([r["step"] for r in flat]), "pommel_fast": JC.spans([r["step"] for r in pom]),
                     "flat_max_strike": max([r["flat"] for r in rows if r["strike"]] or [0.0])}
    if m["phases"] and "strike_frames" in m["phases"]:
        p = m["phases"]
        s["phases"] = {"ok": p["ok_strike"] and p["ok_windup"] and p["ok_hit"], "strike_frames": p["strike_frames"],
                       "strike": "%d-%d" % (p["strike_from"], p["strike_to"]), "windup_frames": p["windup_frames"],
                       "hit_after_strike": p["hit_after_strike"], "tip": p["tip"]}
    if m["seam"] is not None:
        sm = m["seam"]
        fast_loop = fast_cycle(m["anim"], n, m["loop"])
        s["seam"] = {"ok": sm["jump"] <= 2.0 and (sm["speed_change"] <= 4.0 or
                                                 (fast_loop and sm["speed_change"] <= max(4.0, 1.05 * sm.get("inner_change", 0.0)))),
                     "fast_cycle": fast_loop, **sm}
    rv = m["smooth"]
    by = {}
    for r in rv:
        by.setdefault(r["part"], []).append(r["frame"])
    frames = sorted(set(r["frame"] for r in rv))
    sn, wb = m.get("snaps", []), m.get("wobbles", [])
    fast = fast_cycle(m["anim"], n, m["loop"])
    s["smooth"] = {"ok": (not rv) or (fast and not sn and not wb), "count": len(rv), "frames": JC.spans(frames),
                   "pct": round(100.0 * len(frames) / n, 1),
                   "parts": {p: JC.spans(sorted(set(f))) for p, f in sorted(by.items(), key=lambda kv: -len(kv[1]))},
                   "snaps": len(sn), "wobbles": len(wb), "fast_cycle": fast,
                   "snap_at": JC.spans(sorted(set(r["frame"] for r in sn))), "wobble_at": JC.spans(sorted(set(r["frame"] for r in wb)))}
    ft = m["feet"]
    sl = ft["slide"]
    s["feet"] = {"ok": not sl and ft["sink"] <= FEET_SINK, "slide_max": round(max([r["slide"] for r in sl] or [0.0]), 3),
                 "slide_frames": JC.spans(sorted(set(int(r["frame"]) for r in sl))), "sink": round(ft["sink"], 3),
                 "rolls": ft.get("rolls", 0)}
    fl = m.get("floor")
    if fl:
        s["floor"] = {"from": fl["from"], "why": fl["why"], "low": None if fl["low"] is None else round(fl["low"], 3),
                      "low_at": fl["low_at"], "low_part": fl["low_part"], "ground": fl["ground"], "unused": fl["unused"]}
        if fl["from"] is not None:
            bad = fl["in"]
            s["floor"].update({"ok": not bad, "depth": round(max([r["depth"] for r in bad] or [0.0]), 3),
                               "frames": JC.spans(sorted(set(int(r["frame"]) for r in bad)))})
            if bad:
                w = max(bad, key=lambda r: r["depth"])
                s["floor"].update({"worst_frame": w["frame"], "worst_part": w["part"]})
    s["joints"] = {"ok": m["joint_gap"] <= 0.1, "gap": round(m["joint_gap"], 3)}
    if m.get("look"):
        s["look"] = looks(m["look"])
    return s


def fast_cycle(name, n, loop):
    """a loop of FAST_CYCLE frames or less, or a walk / jog / run / sprint loop of GAIT_CYCLE frames or less: its joints turn
    round at the end of every swing within 2 frames however smooth it is, so it is judged on snaps and wobbles"""
    return bool(loop) and (n <= FAST_CYCLE or (n <= GAIT_CYCLE and any(g in (name or "").lower() for g in GAITS)))


def summary_lines(m, s=None):
    s = s or summarize(m)
    hk = m.get("hit_kind") or "Hit"
    at = str(m["hit"]) if not isinstance(m["hit"], float) else "%.1f" % m["hit"]
    if m["hit"] is None and 0.0 in (m.get("contacts") or []):
        hk, at = "contact", "0 (React)"
    L = ["%s %s (%d frames%s)" % (m["rig"], m["anim"], m["frames"], ", loop" if m["loop"] else ", %s at %s" % (hk, at))]
    c = s["clip"]
    L.append("  clip    %s  %d frames over 0.1 (%.0f%%), worst %.2f studs at %d (%s)%s" % (
        "ok  " if c["ok"] else "FAIL", c["frames_over"], c["pct"], c["worst"], c["worst_frame"], c["worst_pair"] or "-",
        "".join("\n            %s: %s" % kv for kv in list(c["pairs"].items())[:6])))
    if "allowance" in c:
        a = c["allowance"]
        L.append("            two-handed allowance (off arm in the torso 0.1-%.1f, seam unseen from all 4 views) on %d frames: %s"
                 " (deepest %.2f)" % (ALLOW, a["count"], ", ".join("%d: %.2f" % fd for fd in a["list"]), a["deepest"]))
    if "allowance_seen" in c:
        L.append("            off arm in the torso 0.1-%.1f during the hold but SEEN (not allowed): %s" % (
            ALLOW, ", ".join("%d: %.2f from %s" % (f_, d_, "/".join(v_)) for f_, d_, v_ in c["allowance_seen"]["list"])))
    if "hold" in s:
        h_ = s["hold"]
        L.append("  hold    --    both hands on the handle (off grip within %.2f studs of it) on %d of %d frames%s" % (
            TWO_GRIP, h_["two_count"], h_["frames"], (": %s" % h_["two_frames"]) if h_["two_count"] else ""))
    li = s["limits"]
    L.append("  limits  %s  %d frames (%.0f%%), lean up to %.0f%s" % (
        "ok  " if li["ok"] else "FAIL", li["frames_over"], li["pct"], li["lean_max"],
        "".join("\n            %s: up to %.0f (limit %d) at %s, frames %s" % (k2, v["worst"], v["limit"], v["worst_frame"], v["frames"])
                for k2, v in sorted(li["over"].items(), key=lambda kv: -kv[1]["worst"] + kv[1]["limit"])[:8])))
    h = s["head"]
    L.append("  head    %s  against the facing direction up to %.0f deg at %d%s" % (
        "ok  " if h["ok"] else "FAIL", h["worst"], h["worst_frame"], (", over 45 on %s" % h["frames"]) if h["frames"] else ""))
    if "grip" in s:
        g = s["grip"]
        L.append("  grip    %s  gap up to %.3f; turn %s, tilt %s, roll %s%s%s" % (
            "ok  " if g["ok"] else "FAIL", g["gap_max"], g["turn"], g["tilt"], g["roll"],
            (", head out of the pinky side on %s" % g["pinky_frames"]) if g["pinky_frames"] else "",
            (", outside the fist on %s" % g["frames"]) if g["frames"] else ""))
    if "edge" in s:
        e = s["edge"]
        L.append("  edge    %s  flat side first in the strike: %s (worst %.0f deg); flat side while fast: %s; pommel leading while fast: %s" % (
            "ok  " if e["ok"] else "FAIL", e["flat_strike"] or "none", e["flat_max_strike"], e["flat_fast"] or "none",
            e["pommel_fast"] or "none"))
    if "phases" in s:
        p = s["phases"]
        ha = p["hit_after_strike"]
        L.append("  phases  %s  strike %d frames (%s), wind-up %d frames, %s %s frames after the strike (tip %s)" % (
            "ok  " if p["ok"] else "FAIL", p["strike_frames"], p["strike"], p["windup_frames"], m.get("hit_kind") or "Hit",
            ("%+d" if float(ha).is_integer() else "%+.1f") % ha, p["tip"]))
    if "seam" in s:
        q = s["seam"]
        L.append("  seam    %s  loop jump %.1f deg (%s), turning speed changes by %.1f deg/frame%s" % (
            "ok  " if q["ok"] else "FAIL", q["jump"], q["joint"], q["speed_change"],
            (" (a fast cycle: %.1f between two frames elsewhere)" % q.get("inner_change", 0.0)) if q.get("fast_cycle") else ""))
    sm = s["smooth"]
    rel = "; %d snaps%s, %d wobbles%s" % (sm.get("snaps", 0), (" (%s)" % sm["snap_at"]) if sm.get("snaps") else "",
                                          sm.get("wobbles", 0), (" (%s)" % sm["wobble_at"]) if sm.get("wobbles") else "")
    if sm.get("fast_cycle") and sm["count"]:
        rel += " (a %d-frame cycle: judged on snaps and wobbles)" % m["frames"]
    L.append("  smooth  %s  %d reversals on %d frames (%.0f%%): %s%s%s" % (
        "ok  " if sm["ok"] else "FAIL", sm["count"], len(set(r["frame"] for r in m["smooth"])), sm["pct"], sm["frames"] or "none", rel,
        "".join("\n            %s: %s" % kv for kv in list(sm["parts"].items())[:6])))
    f = s["feet"]
    L.append("  feet    %s  planted corner slides up to %.3f studs a sample%s; lowest %.3f under the floor%s" % (
        "ok  " if f["ok"] else "FAIL", f["slide_max"], (" (frames %s)" % f["slide_frames"]) if f["slide_frames"] else "", f["sink"],
        ("; %d corner moves on a foot rolling or turning on a held corner (not a slide)" % f["rolls"]) if f.get("rolls") else ""))
    if "floor" in s:
        q = s["floor"]
        if q["from"] is None:
            L.append("  floor   --    the tool against the floor is not judged: %s" % q["why"])
        else:
            L.append("  floor   %s  %s%s%s%s" % (
                "ok  " if q["ok"] else "FAIL",
                ("the tool stays out of the floor (lowest %.3f studs %s it at %g, %s)" % (
                    abs(q["low"]), "under" if q["low"] < 0 else "over", q["low_at"], q["low_part"])) if q["ok"] and not q["ground"] else
                "the tool is in the floor only on its marked ground hit" if q["ok"] else
                "the tool goes %.3f studs into the floor at %g (%s), in it on frames %s" % (
                    q["depth"], q["worst_frame"], q["worst_part"], q["frames"]),
                "".join("; GroundHit at %g: in the ground on %g-%g, up to %.3f studs (%s), allowed" % (
                    g["hit"], g["from"], g["to"], g["depth"], g["part"]) for g in q["ground"]),
                "".join("; GroundHit at %g, but the tool is not in the floor there" % h for h in q["unused"]),
                ("; judged from frame %g (%s)" % (q["from"], q["why"])) if q["from"] else ""))
    j = s["joints"]
    L.append("  joints  %s  limbs and head up to %.3f studs off their joints" % ("ok  " if j["ok"] else "FAIL", j["gap"]))
    if "look" in s:
        q = s["look"]
        L.append("  look    %s  %s" % ("WARN" if q["list"] else "ok  ", ("; ".join(q["list"]) + "; a person has to look at it") if q["list"] else
                                       "head at most %.0f degrees sideways, body at most %.2f studs in 1/60 s" % (q["tilt"], q["step"])))
    return L


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--prop")
    ap.add_argument("--rig")
    ap.add_argument("--anim", nargs="*")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = {}
    for r in setup(a.file, a.prop):
        if a.rig and r["rig"] != a.rig:
            continue
        for anim in r["animations"]:
            if a.anim and anim["name"] not in a.anim:
                continue
            m = measure(r, anim)
            s = summarize(m)
            print("\n".join(summary_lines(m, s)))
            out["%s/%s" % (r["rig"], anim["name"])] = {"summary": s}
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
