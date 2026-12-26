"""Joint check: how far each limb, the head and a held prop sit from their Motor6D joints, on every frame of a pack.

    python joint_check.py FILE [FILE ...] [--limit 0.1] [--fps 30] [--csv OUT.csv] [--grip JOINT=0.05] [--held JOINT=x,y,z,x,y,z]
    python joint_check.py FILE --sheet OUT.png --anim NAME [--rig R6] [--prop PROP.json] [--frames DIR] [--at 0,4,8] [--held ...]

FILE is a pack as it ships (Packs/<Pack>.rbxmx: every KeyframeSequence in it, R6 and R15) or what bake.py writes
(Work/<pack>/baked/<Pack>_<Rig>.json). Both hold every keyframe's Pose (a joint's Transform) of every joint; make_pack.py writes the
bake's numbers into the pack as they are, with Linear easing.

Why the pose's position is all there is to it: Roblox places Part1 = Part0 * C0 * Transform * C1:Inverse(), so the joint point of Part1
(Part1 * C1) lands |Transform.Position| studs from the joint point of Part0 (Part0 * C0). A limb that only turns about its joint has a
Pose CFrame with no position.

- Body joints (limbs, head, the R15 waist: the pose of every R6 / R15 body part that does not hang from the HumanoidRootPart): the gap at
  every frame of the clip (its FPS attribute, else --fps) and at every keyframe. Studio moves a pose's position in a straight line from
  one keyframe to the next, so the most at the keyframes is the most anywhere. Any gap over --limit (default 0.1 studs): exit code 1.
- The root joint (the pose under HumanoidRootPart) carries the root motion and is not checked.
- Props (poses of parts that are not body parts, such as a tool's Handle) are listed apart and do not fail the check unless --grip names
  them. --grip JOINT=LIMIT (default limit 0.05 studs) locks that prop to the hand: its grip point (the joint's C1 on the prop) must stay
  within LIMIT of the hand's grip point (C0 on Part0) on every frame and at every keyframe, else exit code 1. The gap is again
  |Transform.Position|, so it works on a pack too. The grip may still turn: the check reports how far it turns from its rest grip (the
  turn most frames of the clip share) and on which frames, so a turn can be checked against the video.
- With a bake, --held JOINT=x,y,z,x,y,z names the stretch of the prop that should stay in
  the hand (two points in the prop part's axes) and the check reports how far that stretch passes from the part holding it (0 = through it).
  More parts after the points (JOINT=x,y,z,x,y,z,Left Arm) may hold it too (a second hand): then it also counts the frames where no
  holding part is within --limit of the stretch, the prop floating free.
- --sheet draws one animation from the front and from its right side, in rig space, next to the video frame when --frames is given and
  the animation has a RefFrame attribute (clip frame k = video frame RefFrame + k). Every joint is a black dot on the parent part; where
  the child's own joint point is apart from it, a red ring and a red line show the gap. With --held the hand's grip point is yellow.
  Props are drawn from a bake only (a pack file does not hold their joint).

As a module: for rig in load(path): rows, per_frame = check(rig); print("\\n".join(report(rows)))
"""
import argparse
import base64
import csv
import json
import os
import struct
import sys
import xml.etree.ElementTree as ET

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_PART = "HumanoidRootPart"
BODY = {"R6": {"Torso", "Head", "Left Arm", "Right Arm", "Left Leg", "Right Leg"},
        "R15": {"LowerTorso", "UpperTorso", "Head", "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm", "RightLowerArm",
                "RightHand", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg", "RightLowerLeg", "RightFoot"}}


# ---------------------------------------------------------------------------------------------- CFrame helpers
def cf(v):
    """3 numbers (a position) or 12 (CFrame:GetComponents()) -> 4x4"""
    v = [float(x) for x in v]
    m = np.eye(4)
    m[:3, 3] = v[:3]
    if len(v) == 12:
        m[:3, :3] = np.reshape(v[3:], (3, 3))
    return m


def rot(q):
    w, x, y, z = np.asarray(q, float) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def quat(R):
    """3x3 -> (w, x, y, z)"""
    R = np.asarray(R, float)
    t = np.trace(R)
    if t > 0:
        s = 2 * np.sqrt(1 + t)
        q = [s / 4, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s]
    else:
        i = int(np.argmax(np.diag(R)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = 2 * np.sqrt(max(1 + R[i, i] - R[j, j] - R[k, k], 1e-12))
        q = [0.0] * 4
        q[0], q[i + 1], q[j + 1], q[k + 1] = (R[k, j] - R[j, k]) / s, s / 4, (R[j, i] + R[i, j]) / s, (R[k, i] + R[i, k]) / s
    q = np.array(q)
    return q / np.linalg.norm(q)


def transform(p, q):
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = rot(q), p
    return m


def slerp(a, b, u):
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = float(a @ b)
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        q = a + u * (b - a)
    else:
        th = np.arccos(d)
        q = (np.sin((1 - u) * th) * a + np.sin(u * th) * b) / np.sin(th)
    return q / np.linalg.norm(q)


# ---------------------------------------------------------------------------------------------- reading
def rig_file(rig):
    return json.load(open(os.path.join(HERE, "rig_%s.json" % rig)))


def load(path, fps=30.0):
    """a pack (.rbxmx) or a bake (.json) -> a list of rigs: {label, rig, joints, parts, rootHeight, animations}"""
    return load_pack(path, fps) if path.lower().endswith(".rbxmx") else [load_bake(path)]


def finish(r):
    f = rig_file(r["rig"])
    r["parts"] = {p["name"]: p for p in f["parts"]}
    r["rootHeight"] = float(f.get("rootHeight", 3.0))
    return r


def load_bake(path):
    b = json.load(open(path))
    for a in b["animations"]:
        a["fps"] = float(a.get("attributes", {}).get("FPS") or a["source_frames"] / max(a["length"], 1e-9))
    return finish({"label": "%s %s" % (b.get("pack", os.path.basename(path)), b["rig"]), "rig": b["rig"], "joints": b["joints"],
                   "animations": b["animations"], "path": path})


def read_attributes(text):
    """AttributesSerialize as rbxmx.py writes it (strings, bools, numbers, Vector3, CFrame); stops at a type it does not know"""
    b, out = base64.b64decode(text or ""), {}
    if len(b) < 4:
        return out
    i = 4
    for _ in range(struct.unpack_from("<I", b, 0)[0]):
        n = struct.unpack_from("<I", b, i)[0]
        key, i = b[i + 4:i + 4 + n].decode("utf-8", "replace"), i + 4 + n
        t, i = b[i], i + 1
        if t == 0x02:
            n = struct.unpack_from("<I", b, i)[0]
            out[key], i = b[i + 4:i + 4 + n].decode("utf-8", "replace"), i + 4 + n
        elif t == 0x03:
            out[key], i = bool(b[i]), i + 1
        elif t == 0x06:
            out[key], i = struct.unpack_from("<d", b, i)[0], i + 8
        elif t == 0x11:
            out[key], i = struct.unpack_from("<3f", b, i), i + 12
        elif t == 0x14:
            i += 13 + (36 if b[i + 12] == 0 else 0)
        else:
            break
    return out


def load_pack(path, fps=30.0):
    props = lambda it: it.find("Properties")
    value = lambda it, tag, name: next((e for e in props(it) if e.tag == tag and e.get("name") == name), None)

    def sequences(item, path):
        name = value(item, "string", "Name")
        name = name.text if name is not None else ""
        if item.get("class") == "KeyframeSequence":
            yield path, name, item
            return
        for ch in item.findall("Item"):
            yield from sequences(ch, path + [name])

    def poses(item, parent, t, out):
        for ch in item.findall("Item"):
            if ch.get("class") != "Pose":
                continue
            name = value(ch, "string", "Name").text
            c = value(ch, "CoordinateFrame", "CFrame")
            v = [float(c.find(k).text) for k in ("X", "Y", "Z", "R00", "R01", "R02", "R10", "R11", "R12", "R20", "R21", "R22")]
            w = value(ch, "float", "Weight")
            rec = out.setdefault(name, {"parent": parent, "t": [], "pos": [], "quat": []})
            if w is None or float(w.text) > 0:
                rec["t"].append(t)
                rec["pos"].append(v[:3])
                rec["quat"].append(quat(np.reshape(v[3:], (3, 3))))
            poses(ch, name, t, out)

    groups = {}
    for top in ET.parse(path).getroot().findall("Item"):
        for where, name, seq in sequences(top, []):
            tracks, times = {}, []
            for kf in seq.findall("Item"):
                if kf.get("class") == "Keyframe":
                    t = float(value(kf, "float", "Time").text)
                    times.append(t)
                    poses(kf, None, t, tracks)
            loop = value(seq, "bool", "Loop")
            at_ = value(seq, "BinaryString", "AttributesSerialize")
            attrs = read_attributes(at_.text if at_ is not None else "")
            rig = "R15" if {"LowerTorso", "UpperTorso"} & set(tracks) else "R6"
            length = max(times) if times else 0.0
            f = float(attrs.get("FPS") or fps)
            anim = {"name": name, "loop": loop is not None and loop.text == "true", "length": length, "fps": f,
                    "source_frames": length * f, "attributes": attrs, "times": sorted(set(times)),
                    "joints": {p: {"t": r["t"], "pos": r["pos"], "quat": r["quat"]} for p, r in tracks.items() if p != ROOT_PART}}
            label = "/".join([w for w in where if w and w not in ("AnimKit", "Packs")]) or os.path.basename(path)
            g = groups.setdefault(label, {"label": label, "rig": rig, "animations": [], "poses": {}, "path": path})
            g["animations"].append(anim)
            for p, r in tracks.items():
                g["poses"].setdefault(p, r["parent"])
    out = []
    for g in groups.values():
        named = {j["part1"]: j for j in rig_file(g["rig"])["joints"]}
        joints = []
        for p, parent in g.pop("poses").items():
            if p == ROOT_PART:
                continue
            j = named.get(p)
            body = p in BODY[g["rig"]]
            joints.append({"name": j["name"] if j and body else p, "part0": parent or "?", "part1": p, "prop": None if body else p,
                           "c0": j["c0"] if j and body else None, "c1": j["c1"] if j and body else None})
        g["joints"] = joints
        out.append(finish(g))
    return out


# ---------------------------------------------------------------------------------------------- sampling
def kind(j):
    return "root" if j["part0"] == ROOT_PART else "prop" if j.get("prop") else "body"


def frames(anim):
    """clip frame numbers and their times: every frame of a one-shot, a loop without its last frame (it is the first again)"""
    n = int(round(anim["length"] * anim["fps"]))
    k = np.arange(n if anim.get("loop") else n + 1)
    return k, k / anim["fps"]


def track(anim, part):
    J = anim["joints"].get(part)
    if J is None or not len(J["pos"]):
        T = np.asarray(anim["times"][:1] or [0.0], float)
        return T, np.zeros((len(T), 3)), np.tile([1.0, 0, 0, 0], (len(T), 1))
    T = np.asarray(J.get("t", anim["times"]), float)
    return T, np.asarray(J["pos"], float), np.asarray(J["quat"], float)


def at(anim, part, t):
    """a joint's Transform (4x4) at time t as Studio plays Linear poses (position lerped, rotation slerped); past the end it holds"""
    T, P, Q = track(anim, part)
    if len(T) == 1 or t <= T[0]:
        return transform(P[0], Q[0])
    if t >= T[-1]:
        return transform(P[-1], Q[-1])
    k = int(np.searchsorted(T, t, "right") - 1)
    u = (t - T[k]) / (T[k + 1] - T[k])
    return transform(P[k] + u * (P[k + 1] - P[k]), slerp(Q[k], Q[k + 1], u))


def gaps(anim, part, t):
    """(frames,) gap of one joint at the frame times, and the most it reaches at any keyframe"""
    T, P, _ = track(anim, part)
    g = np.linalg.norm(np.stack([np.interp(t, T, P[:, i]) for i in range(3)], -1), axis=-1)
    return g, float(np.linalg.norm(P, axis=-1).max())


def parse_grip(items, default=0.05):
    """JOINT[=LIMIT] -> {joint: limit in studs}"""
    out = {}
    for s in items or []:
        name, _, v = s.partition("=")
        out[name.strip()] = float(v) if v.strip() else default
    return out


def parse_held(items):
    """JOINT=x,y,z,x,y,z[,PART,...] -> {joint: (point, point, [other parts that may hold it])}"""
    out = {}
    for s in items or []:
        name, v = s.split("=", 1)
        v = [x.strip() for x in v.split(",")]
        out[name] = (np.array([float(x) for x in v[:3]]), np.array([float(x) for x in v[3:6]]), [x for x in v[6:] if x])
    return out


def stretch_off(M, seg, size):
    """how far a stretch (two points in the prop part's axes) passes from a box of this size, M = the prop part in the box's axes"""
    u = np.linspace(0, 1, 101)[:, None]
    pts = (M[:3, :3] @ (seg[0] + u * (seg[1] - seg[0])).T).T + M[:3, 3]
    return float(np.linalg.norm(np.maximum(np.abs(pts) - np.asarray(size, float) / 2, 0), axis=-1).min())


def held_off(rig, j, anim, t, seg):
    """how far the held stretch of a prop passes from the part holding it (the joint's Part0), at time t (0 = through it)"""
    M = cf(j["c0"]) @ at(anim, j["part1"], t) @ np.linalg.inv(cf(j["c1"]))
    return stretch_off(M, seg, rig["parts"][j["part0"]]["size"])


def held_by(rig, W, j, seg, part):
    """the same from another part that may hold it (a second hand), from the posed rig W"""
    return stretch_off(np.linalg.inv(W[part]) @ W[j["part1"]], seg, rig["parts"][part]["size"])


def others(rig, seg):
    return [q for q in (seg[2] if len(seg) > 2 else []) if q in rig["parts"]]


# ---------------------------------------------------------------------------------------------- the check
def angle(a, b):
    """degrees between two quaternions (w, x, y, z)"""
    return float(np.degrees(2 * np.arccos(np.clip(abs(float(np.dot(a, b))), 0, 1))))


def turns(anim, part, t, still=2.0):
    """how far a joint turns from its rest turn (the one most frames are within `still` degrees of), in degrees, at the frame times"""
    q = np.array([quat(at(anim, part, tt)[:3, :3]) for tt in t])
    d = np.array([[angle(a, b) for b in q] for a in q])
    rest = q[int(np.argmax((d <= still).sum(1)))]
    return np.array([angle(a, rest) for a in q])


def spans(frames):
    """[1, 2, 3, 7] -> '1-3, 7'"""
    out, f = [], sorted(int(x) for x in frames)
    for x in f:
        if out and x == out[-1][1] + 1:
            out[-1][1] = x
        else:
            out.append([x, x])
    return ", ".join("%d" % a if a == b else "%d-%d" % (a, b) for a, b in out)


def check(rig, limit=0.1, held=None, grip=None, still=2.0):
    """one row per animation (frames, the body joints' worst gap, frames over the limit and over 1 stud, root and prop moves) and the
    per-frame rows for a CSV. grip: {prop joint: limit in studs}, props locked to the hand (see the module text)"""
    held, grip = held or {}, grip or {}
    rows, per = [], []
    for anim in rig["animations"]:
        k, t = frames(anim)
        body_g, body_max, worst, root, props = np.zeros(len(t)), 0.0, "-", 0.0, []
        for j in rig["joints"]:
            g, top = gaps(anim, j["part1"], t)
            kd = kind(j)
            per += [(rig["label"], anim["name"], int(f), round(float(tt), 4), j["name"], kd, round(float(v), 4)) for f, tt, v in zip(k, t, g)]
            if kd == "body":
                body_g = np.maximum(body_g, g)
                if top > body_max:
                    body_max, worst = top, j["name"]
            elif kd == "root":
                root = max(root, top)
            else:
                p = {"joint": j["name"], "slide": top}
                if j["name"] in grip:
                    lim = grip[j["name"]]
                    tn = turns(anim, j["part1"], t, still)
                    p.update(grip=lim, grip_max=max(top, float(g.max())), grip_over=int((g > lim).sum()), grip_frame=int(k[int(g.argmax())]),
                             grip_ok=bool(top <= lim and g.max() <= lim), turn_max=float(tn.max()), turned=[int(f) for f in k[tn > still]],
                             still=still)
                    per += [(rig["label"], anim["name"], int(f), round(float(tt), 4), j["name"] + " turn", "grip_turn_deg", round(float(v), 3))
                            for f, tt, v in zip(k, t, tn)]
                if j["name"] in held and j.get("c0") is not None:
                    h = np.array([held_off(rig, j, anim, tt, held[j["name"]]) for tt in t])
                    p.update(held=float(h.max()), held_over=int((h > limit).sum()), held_frame=int(k[int(h.argmax())]))
                    if others(rig, held[j["name"]]):
                        near = h.copy()
                        for i, tt in enumerate(t):
                            W = pose(rig, anim, tt)
                            near[i] = min([near[i]] + [held_by(rig, W, j, held[j["name"]], q) for q in others(rig, held[j["name"]])])
                        p.update(free=int((near > limit).sum()), free_max=float(near.max()), free_frames=[int(f) for f in k[near > limit]])
                    per += [(rig["label"], anim["name"], int(f), round(float(tt), 4), j["name"] + " held", "held", round(float(v), 4))
                            for f, tt, v in zip(k, t, h)]
                props.append(p)
        rows.append({"label": rig["label"], "rig": rig["rig"], "anim": anim["name"], "frames": len(t), "body_max": body_max, "worst": worst,
                     "over": int((body_g > limit).sum()), "over1": int((body_g > 1.0).sum()), "worst_frame": int(k[int(body_g.argmax())]),
                     "root": root, "props": props})
    return rows, per


def report(rows, limit=0.1):
    out = []
    for r in rows:
        n = r["frames"]
        s = "%-12s %-16s %4d frames | limbs+head: worst %.3f studs (%s), frames over %.2g: %d (%.0f%%), over 1: %d (%.0f%%) | root moves up to %.2f" % (
            r["label"], r["anim"], n, r["body_max"], r["worst"], limit, r["over"], 100 * r["over"] / n, r["over1"], 100 * r["over1"] / n, r["root"])
        for p in r["props"]:
            if "grip" in p:
                s += " | %s grip: up to %.3f studs off the hand (frames over %.2g: %d, %.0f%%), turns up to %.0f deg from its rest grip%s" % (
                    p["joint"], p["grip_max"], p["grip"], p["grip_over"], 100 * p["grip_over"] / n, p["turn_max"],
                    " on frames %s" % spans(p["turned"]) if p["turned"] else "")
            else:
                s += " | %s slides up to %.2f" % (p["joint"], p["slide"])
            if "held" in p:
                s += ", held stretch up to %.2f off the hand (frames over %.2g: %d, %.0f%%; worst frame %d)" % (
                    p["held"], limit, p["held_over"], 100 * p["held_over"] / n, p["held_frame"])
            if "free" in p:
                s += ", no hand within %.2g on %d frames (%.0f%%; the nearer hand up to %.2f off)" % (limit, p["free"], 100 * p["free"] / n, p["free_max"])
        out.append(s)
    return out


def verdict(rows, limit=0.1):
    """(passed, one line)"""
    bad = [r for r in rows if r["body_max"] > limit]
    gp = [(r, p) for r in rows for p in r["props"] if "grip" in p]
    loose = [(r, p) for r, p in gp if not p["grip_ok"]]
    total = sum(r["frames"] for r in rows)
    fails = []
    if bad:
        w = max(bad, key=lambda r: r["body_max"])
        fails.append("limbs or the head more than %.2g studs off their joints in %d of %d animations (worst %.3f studs, %s %s, %s)" % (
            limit, len(bad), len(rows), w["body_max"], w["label"], w["anim"], w["worst"]))
    if loose:
        r, p = max(loose, key=lambda x: x[1]["grip_max"])
        fails.append("the %s grip more than %.2g studs off the hand in %d of %d animations (worst %.3f studs, %s %s, frame %d)" % (
            p["joint"], p["grip"], len(loose), len(gp), p["grip_max"], r["label"], r["anim"], p["grip_frame"]))
    if fails:
        return False, "FAIL: " + "; ".join(fails)
    line = "PASS: every limb and the head within %.2g studs of its joint on all %d frames of %d animations, and at every keyframe" % (
        limit, total, len(rows))
    for name in sorted({p["joint"] for _, p in gp}):
        lim = max(p["grip"] for _, p in gp if p["joint"] == name)
        line += "; the %s grip within %.2g studs of the hand on every frame and keyframe of the %d animations that hold it" % (
            name, lim, sum(1 for _, p in gp if p["joint"] == name))
    return True, line


# ---------------------------------------------------------------------------------------------- the sheet
COLOURS = [("Torso", (130, 130, 130)), ("Head", (235, 235, 235)), ("LeftHand", (250, 225, 90)), ("LeftLowerArm", (240, 212, 60)),
           ("Left Arm", (230, 200, 40)), ("LeftUpperArm", (230, 200, 40)), ("RightHand", (90, 210, 110)), ("RightLowerArm", (60, 190, 90)),
           ("Right Arm", (40, 170, 70)), ("RightUpperArm", (40, 170, 70)), ("LeftFoot", (245, 140, 205)), ("LeftLowerLeg", (238, 115, 195)),
           ("Left", (230, 90, 180)), ("RightFoot", (110, 150, 240)), ("RightLowerLeg", (85, 130, 232)), ("Right", (60, 110, 220))]


def colour(name):
    if name == "UpperTorso":
        return (150, 150, 150)
    for key, c in COLOURS:
        if key in name:
            return c
    return (170, 170, 170)


def pose(rig, anim, t):
    """part name -> 4x4 in HumanoidRootPart space (joints without C0 / C1 are left out)"""
    W, todo = {ROOT_PART: np.eye(4)}, [j for j in rig["joints"] if j.get("c0") is not None]
    while todo:
        rest = [j for j in todo if j["part0"] not in W]
        for j in todo:
            if j["part0"] in W:
                W[j["part1"]] = W[j["part0"]] @ cf(j["c0"]) @ at(anim, j["part1"], t) @ np.linalg.inv(cf(j["c1"]))
        if len(rest) == len(todo):
            break
        todo = rest
    return W


def boxes(rig, W, prop):
    """(name, 4x4, size, colour) of every part to draw"""
    out = [(n, W[n], np.asarray(p["size"], float), colour(n)) for n, p in rig["parts"].items() if n != ROOT_PART and n in W]
    for q in (prop or {}).get("parts", []):
        on = q["name"] if q["name"] in W else q.get("with", "Handle")
        if on not in W:
            continue
        M = W[on] if q["name"] in W else W[on] @ cf(q.get("cf", [0, 0, 0]))
        out.append((q["name"], M, np.asarray(q["size"], float), tuple(q.get("color", (160, 160, 160)))))
    return out


def tile(rig, anim, t, view, prop, held, label, size=(360, 400), scale=36.0, grip=None):
    from PIL import Image, ImageDraw, ImageFont
    from scipy.spatial import ConvexHull
    font = ImageFont.load_default(13)
    w, h = size
    im = Image.new("RGB", size, (28, 28, 34))
    d = ImageDraw.Draw(im)
    W = pose(rig, anim, t)
    # front: the camera in front of the character (it faces -Z), screen right = -X. side: the camera on its right (+X), screen right = -Z
    ax, dep, far_first = (0, 2, True) if view == "front" else (2, 0, False)
    o = np.array([w / 2, h * 0.56])
    to2d = lambda p: (o[0] - scale * p[ax], o[1] - scale * p[1])
    floor = o[1] + rig["rootHeight"] * scale  # where the feet stand with the root at its rest height
    d.line([(0, floor), (w, floor)], fill=(70, 70, 80))
    corners = np.array([[x, y, z] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)])
    items = sorted(boxes(rig, W, prop), key=lambda b: b[1][dep, 3] * (-1 if far_first else 1))
    for name, M, s, c in items:
        xy = np.array([to2d(p) for p in (M[:3, :3] @ (corners * s).T).T + M[:3, 3]])
        try:
            poly = [tuple(xy[i]) for i in ConvexHull(xy).vertices]
        except Exception:
            continue
        d.polygon(poly, fill=tuple(int(v) for v in c), outline=(0, 0, 0))
    worst = 0.0
    for j in rig["joints"]:
        if kind(j) == "root" or j["part0"] not in W or j["part1"] not in W:
            continue
        a, b = (W[j["part0"]] @ cf(j["c0"]))[:3, 3], (W[j["part1"]] @ cf(j["c1"]))[:3, 3]
        (x, y), (x2, y2) = to2d(a), to2d(b)
        if kind(j) == "prop":
            if j["name"] in held:
                d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(255, 220, 0), outline=(0, 0, 0))
            continue
        gap = float(np.linalg.norm(a - b))
        worst = max(worst, gap)
        if gap > 0.02:
            d.line([(x, y), (x2, y2)], fill=(255, 40, 40), width=2)
            d.ellipse([x2 - 5, y2 - 5, x2 + 5, y2 + 5], outline=(255, 40, 40), width=2)
        d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(0, 0, 0), outline=(255, 255, 255))
    d.text((5, 4), "%s  %s" % (label, view), fill=(255, 235, 90), font=font)
    d.text((5, 20), "limbs + head off their joints: %.3f studs" % worst, fill=(255, 255, 255) if worst <= 0.1 else (255, 90, 90), font=font)
    for n, (name, lim) in enumerate((grip or {}).items()):
        j = next((q for q in rig["joints"] if q["name"] == name), {"part1": name})
        g = float(np.linalg.norm(at(anim, j["part1"], t)[:3, 3]))
        d.text((5, 36 + 16 * n), "%s grip off the hand: %.3f studs" % (name, g), fill=(255, 255, 255) if g <= lim else (255, 150, 60), font=font)
    for n, (name, seg) in enumerate(held.items(), len(grip or {})):
        j = next((q for q in rig["joints"] if q["name"] == name and q.get("c0") is not None), None)
        if j:
            v = [(j["part0"], held_off(rig, j, anim, t, seg))] + [(q, held_by(rig, W, j, seg, q)) for q in others(rig, seg) if q in W]
            free = min(x for _, x in v) > 0.1
            d.text((5, 36 + 16 * n), "%s off: %s%s" % (name, ", ".join("%s %.2f" % (q, x) for q, x in v), "  NO HAND" if free and len(v) > 1 else ""),
                   fill=(255, 255, 255) if not free else (255, 150, 60), font=font)
    return im


def sheet(rig, anim_name, out, prop=None, frames_dir=None, at_frames=None, held=None, limit=0.1, tile_size=(360, 400), scale=36.0, grip=None,
          title=None):
    from PIL import Image, ImageDraw, ImageFont
    held = held or {}
    anim = next(a for a in rig["animations"] if a["name"] == anim_name)
    k, _ = frames(anim)
    r = check({**rig, "animations": [anim]}, limit, held, grip)[0][0]
    if at_frames is None:
        pick = set(np.linspace(0, len(k) - 1, 8).round().astype(int).tolist()) | {r["worst_frame"]}
        pick |= {p["held_frame"] for p in r["props"] if "held_frame" in p}
        pick |= {p["grip_frame"] for p in r["props"] if "grip_frame" in p}
        at_frames = sorted(pick)
    ref = anim.get("attributes", {}).get("RefFrame")
    font, tw, th = ImageFont.load_default(13), tile_size[0], tile_size[1]
    rows_im = []
    for f in at_frames:
        label = "%s %s frame %d" % (rig["rig"], anim_name, f)
        parts = []
        if frames_dir and ref is not None:
            v = Image.new("RGB", tile_size, (28, 28, 34))
            path = os.path.join(frames_dir, "f_%05d.png" % (int(ref) + f))
            if os.path.exists(path):
                src = Image.open(path).convert("RGB")
                src.thumbnail((tw, th - 40))
                v.paste(src, (0, (th - src.size[1]) // 2))
            ImageDraw.Draw(v).text((5, 4), "video frame %d" % (int(ref) + f), fill=(255, 235, 90), font=font)
            parts.append(v)
        parts += [tile(rig, anim, f / anim["fps"], view, prop, held, label, tile_size, scale, grip) for view in ("front", "side")]
        row = Image.new("RGB", (tw * len(parts), th))
        for i, p in enumerate(parts):
            row.paste(p, (tw * i, 0))
        rows_im.append(row)
    cols = 2 if len(rows_im) > 4 else 1
    n = (len(rows_im) + cols - 1) // cols
    rw = rows_im[0].size[0]
    big = ImageFont.load_default(16)
    line = (title + ": " if title else "") + "%s %s, every frame: limbs + head at most %.3f studs off their joints (frames over %.2g: %d of %d, over 1: %d)" % (
        rig["label"], anim_name, r["body_max"], limit, r["over"], r["frames"], r["over1"])
    for p in r["props"]:
        if "grip" in p:
            line += ";  %s grip at most %.3f studs off the hand (frames over %.2g: %d), turned up to %.0f deg on %d frames" % (
                p["joint"], p["grip_max"], p["grip"], p["grip_over"], p["turn_max"], len(p["turned"]))
        elif "free" in p:
            line += ";  %s: no hand within %.2g studs on %d frames (nearer hand up to %.2f off)" % (p["joint"], limit, p["free"], p["free_max"])
        elif "held" in p:
            line += ";  %s (shaft) up to %.2f studs off the hand (frames over %.2g: %d)" % (p["joint"], p["held"], limit, p["held_over"])
    width = rw * cols + 10 * (cols - 1)
    lines, cut = [], line
    while cut:   # wrap the header at "; " to the sheet's width
        part = cut
        while big.getlength(part) > width - 16 and "; " in part:
            part = part[:part.rindex("; ")]
        lines.append(part)
        cut = cut[len(part):].lstrip("; ").strip()
    head = 34 + 24 * len(lines)
    im = Image.new("RGB", (width, head + th * n), (15, 15, 18))
    d = ImageDraw.Draw(im)
    for i, x in enumerate(lines):
        d.text((8, 8 + 24 * i), x, fill=(255, 255, 255), font=big)
    d.text((8, 8 + 24 * len(lines)), "Front and right side, rig space. Black dot = joint on the parent part (a red ring and line would show a "
           "part off its joint). Yellow = the grip point of the hand the prop is jointed to. Distances in studs.", fill=(200, 200, 205), font=font)
    for i, row in enumerate(rows_im):
        im.paste(row, ((i // n) * (rw + 10), head + th * (i % n)))
    im.save(out)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="+", help="packs (.rbxmx) or bake.py's <Pack>_<Rig>.json files")
    ap.add_argument("--limit", type=float, default=0.1, help="studs a limb or the head may sit off its joint (default 0.1)")
    ap.add_argument("--fps", type=float, default=30.0, help="frame rate of a sequence without an FPS attribute (default 30)")
    ap.add_argument("--csv", help="every frame's gap per joint (long table)")
    ap.add_argument("--held", action="append", default=[], help="JOINT=x,y,z,x,y,z: the stretch of a prop that should stay in the hand")
    ap.add_argument("--grip", action="append", default=[], help="JOINT[=LIMIT]: lock a prop's grip to the hand (default 0.05 studs); over it fails")
    ap.add_argument("--sheet", help="png: one animation from the front and the side")
    ap.add_argument("--anim", help="the animation for --sheet")
    ap.add_argument("--rig", help="R6 or R15: which rig of a pack for --sheet")
    ap.add_argument("--prop", help="the prop file, to draw the prop on the sheet")
    ap.add_argument("--frames", help="folder of the video frames f_NNNNN.png, for the sheet")
    ap.add_argument("--at", help="clip frames for the sheet, e.g. 0,4,8 (default: 8 spread out + the worst)")
    a = ap.parse_args()
    held = parse_held(a.held)
    grip = parse_grip(a.grip)
    rigs = [r for p in a.files for r in load(p, a.fps)]
    if a.sheet:
        rig = next(r for r in rigs if (not a.rig or r["rig"] == a.rig) and any(x["name"] == a.anim for x in r["animations"]))
        prop = json.load(open(a.prop)) if a.prop else None
        print(sheet(rig, a.anim, a.sheet, prop, a.frames, [int(x) for x in a.at.split(",")] if a.at else None, held, a.limit, grip=grip))
        return 0
    rows, per = [], []
    for r in rigs:
        x, y = check(r, a.limit, held, grip)
        rows, per = rows + x, per + y
    print("\n".join(report(rows, a.limit)))
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["rig", "animation", "frame", "time", "joint", "kind", "gap_studs"])
            w.writerows(per)
    ok, line = verdict(rows, a.limit)
    print(line)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
