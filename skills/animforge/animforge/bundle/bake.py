"""Bake a clip into Roblox KeyframeSequences, R6 and R15, so that Studio plays exactly what the gates measured.

    res = bake(cid)                      -> Out\\<pack>\\<clip>\\R6.rbxmx + R6.rbxm (and R15), bake.json; the bake check per rig
    record(cid, clip, {rig: anim})       -> gates.json gets a "bake" row per rig (the full gates run again, 2-5 s)

How: the clip's curves are sampled at 60 a second (C.sample: the very samples every gate measures), every marker frame becomes a
keyframe, and every Pose gets Linear easing, which is how the gates read a sampled clip (rotation slerped, position lerped between
samples). Studio goes straight from one keyframe to the next, so where a fast curve bends more than 60 samples a second can follow,
in-between keyframes are added from the same curves until every part stays within half the bake limits (checked in the world, part
by part, through every joint's C0 / C1, at quarter steps). Then the file as written is read back (joint_check.load_pack) and
gates.auto.bake_check compares it against the curves at every quarter frame: the "bake" gate (0.02 studs / 0.5 degrees).
"""
import os
import re

import numpy as np

from ..core import clip as C, paths, rigs
from ..core.errors import AFError
from ..gates import auto
import joint_check as JC  # noqa: E402  (vendor\baker, put on sys.path by core.paths)
import rbxmx as RX  # noqa: E402

RATE = 60.0                     # samples a second: the gates' own sampling
TOL = 0.5                       # refine until within this share of the bake limits
FINEST = 1.0 / 64               # never split a span below 1/64 of a frame
MAX_PASSES = 8
OUT = os.path.join(paths.AF, "Out")
ATTR_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,99}$")


def out_dir(cid):
    return os.path.join(OUT, *cid.replace("\\", "/").split("/"))


def rig_list(clip, rig=None):
    if rig in (None, "", "both"):
        return sorted(clip["rigs"])
    if rig not in clip["rigs"]:
        raise AFError("E_BAD_INPUT", "%s has no %s keys" % (clip["id"], rig), clip=clip["id"], fix="af show %s" % clip["id"])
    return [rig]


# ------------------------------------------------------------------------------------------------ sampling
class Poser:
    """the clip's curves (cached by frame) and Studio's straight lines between two keyframes, both as part CFrames in the world"""

    def __init__(self, clip, rig):
        self.tr = C.Track(clip, rig)
        self.rg = C.checked_rig(clip, rig)
        self.cache = {}

    def pose(self, fr):
        fr = round(float(fr), 6)
        P = self.cache.get(fr)
        if P is None:
            P = self.cache[fr] = self.tr.pose(fr)
        return P

    def between(self, a, b, u):
        """what Studio shows at a + u (b - a) with Linear keyframes at a and b"""
        A, B = self.pose(a), self.pose(b)
        out = {}
        for part, Ta in A.items():
            Tb = B[part]
            T = np.eye(4)
            T[:3, :3] = rigs.rot(JC.slerp(rigs.quat(Ta[:3, :3]), rigs.quat(Tb[:3, :3]), u))
            T[:3, 3] = Ta[:3, 3] + u * (Tb[:3, 3] - Ta[:3, 3])
            out[part] = T
        return out

    def error(self, a, b, u):
        """(studs, degrees): the worst part between the curve and the straight line at a + u (b - a)"""
        W = rigs.fk(self.rg, self.pose(a + u * (b - a)))
        L = rigs.fk(self.rg, self.between(a, b, u))
        dp = dr = 0.0
        for part, M in W.items():
            if part == rigs.ROOT_PART or part not in L:
                continue
            dp = max(dp, float(np.linalg.norm(M[:3, 3] - L[part][:3, 3])))
            dr = max(dr, rigs.angle_deg(M[:3, :3], L[part][:3, :3]))
        return dp, dr


def refine(poser, frs, tol_pos, tol_rot):
    """add in-between keyframes (midpoints) wherever the straight line between two keyframes leaves the curve by more than tol"""
    frs = sorted(set(round(float(f), 6) for f in frs))
    for _ in range(MAX_PASSES):
        add = []
        for a, b in zip(frs, frs[1:]):
            if b - a <= FINEST * 1.5:
                continue
            worst = max(max(dp / tol_pos, dr / tol_rot) for dp, dr in (poser.error(a, b, u) for u in (0.25, 0.5, 0.75)))
            if worst > 1:
                add.append(round((a + b) / 2, 6))
        if not add:
            break
        frs = sorted(set(frs) | set(add))
    return frs


def joints_at(poser, frs):
    """{part: {"pos": [...], "quat": [...]}} at these frames, quaternions kept on one side (Studio slerps the short way anyway)"""
    out = {}
    for part in poser.tr.parts:
        P, Q, prev = [], [], None
        for fr in frs:
            T = poser.pose(fr)[part]
            q = rigs.quat(T[:3, :3])
            if prev is not None and float(q @ prev) < 0:
                q = -q
            prev = q
            P.append([round(float(x), 6) for x in T[:3, 3]])
            Q.append([round(float(x), 7) for x in q])
        out[part] = {"pos": P, "quat": Q}
    return out


def attributes(base, clip, extra=None):
    """the KeyframeSequence's attributes: the clip's own (FPS, HitFrame, GroundSpeed ...) and where it came from"""
    out = {}
    for k, v in dict(base.get("attributes") or {}, **(extra or {})).items():
        if v is None or not ATTR_NAME.match(str(k)) or str(k).upper().startswith("RBX"):
            continue
        out[k] = v
    out.update({"AnimForgeClip": clip["id"], "AnimForgeVersion": int(clip.get("_version") or 0)})
    return out


def sample(clip, rig, extra_markers=()):
    """the clip as a joint_check animation ready for rbxmx.keyframe_sequence (times, joints, markers with times) + bake info"""
    base = C.sample(clip, rig, RATE)
    fps, n = float(base["fps"]), float(base["source_frames"])
    markers = [dict(m) for m in base["markers"]] + [dict(m) for m in extra_markers]
    frs = [round(t * fps, 6) for t in base["times"]] + [float(m["frame"]) for m in markers if 0 <= float(m["frame"]) <= n]
    poser = Poser(clip, rig)
    n60 = len(set(round(f, 6) for f in frs))
    lim = auto.LIMITS
    frs = refine(poser, frs, TOL * lim["bake_pos"], TOL * lim["bake_rot"])
    prio = base["priority"] if base["priority"] in RX.PRIORITY else "Action"
    anim = {"name": clip["name"], "loop": bool(base["loop"]), "length": n / fps, "priority": prio, "fps": fps,
            "times": [round(f / fps, 6) for f in frs], "joints": joints_at(poser, frs), "source_frames": n,
            "attributes": attributes(base, clip),
            "markers": [{"name": m["name"], "time": round(float(m["frame"]) / fps, 6), "frame": float(m["frame"]),
                         "value": str(m.get("value") or "")} for m in sorted(markers, key=lambda m: float(m["frame"]))]}
    info = {"keys": len(frs), "rate": RATE, "extra_keys": len(frs) - n60, "frames": n, "fps": fps}
    return anim, info, poser


def kfs(anim, rig, name=None):
    """the rbxmx instance of one KeyframeSequence (Pose tree from the rig's joints, props included)"""
    rg = rigs.rig_dict(rig, anim.get("_prop"))
    inst = RX.keyframe_sequence(anim, rg["joints"], float(rigs.rig_file(rig).get("hipHeight", 0)))
    inst["name"] = name or anim["name"]
    return inst


def read_back(path):
    """a written .rbxmx KeyframeSequence, read the way the gates read packs (joint_check form)"""
    groups = JC.load_pack(path)
    if not groups or not groups[0]["animations"]:
        raise AFError("E_ROJO", "no KeyframeSequence in %s" % path, fix="af bake <clip>   (writes it again)")
    return groups[0]["animations"][0]


def to_rbxm(src, dst):
    """.rbxmx -> .rbxm with Rojo (the shared baker's helper); a missing Rojo is a teaching error, not a crash"""
    try:
        return RX.to_rbxm(src, dst)
    except SystemExit as e:
        raise AFError("E_ROJO", str(e)[:300], cause="Rojo is needed for .rbxm files (the .rbxmx next to it works in Studio too)",
                      fix="winget install Rojo.Rojo   (then run the same command again)")


def write_rig(clip, rig, folder, name=None, extra_markers=(), rbxm=True):
    """sample + write one rig's KeyframeSequence (<folder>\\<rig>.rbxmx and .rbxm), read it back, bake-check it"""
    anim, info, poser = sample(clip, rig, extra_markers)
    anim["_prop"] = clip.get("prop")
    os.makedirs(folder, exist_ok=True)
    x = os.path.join(folder, "%s.rbxmx" % rig)
    RX.write(x, kfs(anim, rig, name or clip["name"]))
    back = read_back(x)
    chk = auto.bake_check(clip, rig, back)
    res = dict(info, file=paths.rel(x), check={"pos": chk["pos"], "rot": chk["rot"], "ok": chk["ok"],
                                                "at": [chk["at"][0], chk["at"][1]] if chk["at"] else None})
    if rbxm:
        b = os.path.join(folder, "%s.rbxm" % rig)
        res["rbxm"], res["kb"] = paths.rel(b), round(to_rbxm(x, b) / 1024, 1)
    return res, anim, back


def record(cid, clip, fresh):
    """gates.json gets a "bake" row for every rig with a bake of this version (fresh ones, or files still on disk)"""
    m = C.manifest(cid)
    if int(clip["_version"]) != int(m["current"]):
        return None                                   # gates.json is about the current version only
    baked = dict(fresh)
    for rig in clip["rigs"]:
        p = os.path.join(out_dir(cid), "%s.rbxmx" % rig)
        if rig not in baked and os.path.exists(p):
            a = read_back(p)
            if int(a["attributes"].get("AnimForgeVersion", -1)) == int(clip["_version"]):
                baked[rig] = a
    from ..library import store
    res = auto.run(clip, None, baked=baked)
    store.record_gates(cid, res)
    return res


def bake(cid, rig=None, version=None, log=None):
    clip = C.load(cid, version)
    folder = out_dir(cid)
    rows, fresh = {}, {}
    for r in rig_list(clip, rig):
        rows[r], _, fresh[r] = write_rig(clip, r, folder)
        if log:
            c = rows[r]["check"]
            log("%s %s: %d keyframes (60/s%s), bake check %.4f studs / %.3f deg %s" % (
                cid, r, rows[r]["keys"], " + %d in-between" % rows[r]["extra_keys"] if rows[r]["extra_keys"] else "",
                c["pos"], c["rot"], "ok" if c["ok"] else "FAIL"))
    gates = record(cid, clip, fresh)
    out = {"clip": cid, "version": clip["_version"], "rigs": rows, "ok": all(v["check"]["ok"] for v in rows.values()),
           "limits": {"bake_pos": auto.LIMITS["bake_pos"], "bake_rot": auto.LIMITS["bake_rot"]}, "when": C.now(),
           "gates_recorded": gates is not None, "gates_ok": gates["ok"] if gates else None}
    C.write_json(os.path.join(folder, "bake.json"), out)
    return out
