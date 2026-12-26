"""Common-sense fixers: each takes (ctx, frames, poses) and returns poses with one kind of problem removed, smoothly.

ctx = {"rig", "rg" (rig dict with prop), "clip", "gs" (ground speed), "fps", "protect" (frames never smoothed: hits, contacts)}.
Each fixer measures the problem per sample, turns it into a correction, smooths the correction over time (dense.envelope) and
applies it. They only TURN joints (only the root moves), so limbs stay on their joints.
"""
import math
import re

import numpy as np

from ..core import clip as C, rigs as RG
from ..keypose import kit, legs
from . import dense as D
import joint_check as JC  # noqa: E402
import rules_check as RC  # noqa: E402

ARMS = {"R6": {"R": ["Right Arm"], "L": ["Left Arm"]},
        "R15": {"R": ["RightUpperArm", "RightLowerArm", "RightHand"], "L": ["LeftUpperArm", "LeftLowerArm", "LeftHand"]}}
LEGS = {"R6": {"R": ["Right Leg"], "L": ["Left Leg"]},
        "R15": {"R": ["RightUpperLeg", "RightLowerLeg", "RightFoot"], "L": ["LeftUpperLeg", "LeftLowerLeg", "LeftFoot"]}}
CLEAR = 0.03          # what a fix aims for (the gates allow 0.05)
LEG = re.compile(r"Hip|Knee|Ankle", re.I)


def _set_world_rot(rg, P, part, R, W=None):
    """the part's Transform so its world rotation is R (it stays on its joint)"""
    j = RG.joint_of(rg, part)
    W = W or RG.fk(rg, P)
    A = (W[j["part0"]] @ JC.cf(j["c0"]))[:3, :3]
    c1 = JC.cf(j["c1"])[:3, :3]
    T = P[part].copy()
    T[:3, :3] = A.T @ R @ c1
    P[part] = T
    return P


# ------------------------------------------------------------------------------------------------ arms through the body
def _arm_depth(rg, P, side, rig):
    W = RG.fk(rg, P)
    boxes = RC.part_boxes(rg, W)
    arm = set(ARMS[rig][side])
    pairs = [pr for pr in RC.pairs_for(rg, list(boxes))
             if (pr[0] in arm) != (pr[1] in arm) and not (pr[0].startswith("tool:") or pr[1].startswith("tool:"))]
    res = RC.clipping(rg, boxes, pairs, W)
    return max(res.values(), default=0.0), W


def arms_pushout(ctx, frames, poses, rounds=3):
    """an arm inside the torso, the head or a leg: turn it at the shoulder the least way that clears it (out, forward or back)"""
    rig, rg = ctx["rig"], ctx["rg"]
    sh = {s: ARMS[rig][s][0] for s in "LR"}
    for _ in range(rounds):
        changed = False
        for side in "LR":
            sg = 1.0 if side == "R" else -1.0
            corr = np.zeros((len(frames), 3))
            need = False
            for i, P in enumerate(poses):
                d0, W = _arm_depth(rg, P, side, rig)
                if d0 <= CLEAR:
                    continue
                need = True
                j = RG.joint_of(rg, sh[side])
                Rt = W[j["part0"]][:3, :3]
                best = None
                for axis in (np.array([0.0, 0, sg]), np.array([1.0, 0, 0]), np.array([-1.0, 0, 0])):   # out, forward, back
                    for deg in (3, 6, 9, 12, 16, 20, 25, 30):
                        G = RG.rv(Rt @ axis * math.radians(deg))
                        Q = D.rotate_at_joint(rg, {k: v.copy() for k, v in P.items()}, sh[side], G, W)
                        d, _ = _arm_depth(rg, Q, side, rig)
                        if d <= CLEAR:
                            if best is None or deg < best[0]:
                                best = (deg, axis)
                            break
                if best is None:
                    best = (30, np.array([0.0, 0, sg]))
                corr[i] = best[1] * math.radians(best[0])
            if not need:
                continue
            mag = np.linalg.norm(corr, axis=1)
            env = D.envelope(mag, reach=2, sigma=1.5)
            dirs = D.smooth_vectors(np.where(mag[:, None] > 0, corr / np.maximum(mag, 1e-9)[:, None], 0.0), sigma=2.0)
            for i, P in enumerate(poses):
                if env[i] <= 1e-6:
                    continue
                dn = np.linalg.norm(dirs[i])
                axis = dirs[i] / dn if dn > 1e-6 else np.array([0.0, 0, sg])
                W = RG.fk(rg, P)
                Rt = W[RG.joint_of(rg, sh[side])["part0"]][:3, :3]
                poses[i] = D.rotate_at_joint(rg, P, sh[side], RG.rv(Rt @ axis * env[i]), W)
            changed = True
        if not changed:
            break
    return poses


# ------------------------------------------------------------------------------------------------ feet
def _down_corners(rg, W, side, rig, near=0.03):
    c = D.corners(W[RG.FOOT[rig][side]], D.SOLE_HALF[rig])
    return c, c[:, 1] - RG.FLOOR <= near


def feet_lock(ctx, frames, poses):
    """every stay on the floor (a sole corner on it for 2+ samples) keeps its corners still, ground speed undone"""
    rig, rg, gs, fps = ctx["rig"], ctx["rg"], ctx["gs"], ctx["fps"]
    P_ = kit.poser(rig, (ctx["clip"].get("prop")))
    half = D.SOLE_HALF[rig]
    local = np.array([[cx, -half, cz] for cx in (-0.5, 0.5) for cz in (-0.5, 0.5)])
    for side in "LR":
        Ws = [RG.fk(rg, P) for P in poses]
        downs = []
        for W in Ws:
            c, dn = _down_corners(rg, W, side, rig)
            downs.append((c, dn))
        i = 0
        while i < len(frames):
            if not downs[i][1].any():
                i += 1
                continue
            j = i
            while j + 1 < len(frames) and downs[j + 1][1].any():
                j += 1
            if j > i:
                for k in range(i + 1, j + 1):
                    c0, dn0 = downs[i]
                    ck, dnk = downs[k]
                    pivot = dnk & dn0 if (dnk & dn0).any() else dnk
                    want = c0[pivot].mean(0) + np.array([0.0, 0, gs * (frames[k] - frames[i]) / fps])
                    got = ck[pivot].mean(0)
                    if np.hypot(*(want - got)[[0, 2]]) <= 0.004:
                        continue
                    pt = local[pivot].mean(0)
                    on = "flat" if pivot.all() else ("heel" if pt[2] > 0.2 else "toe" if pt[2] < -0.2 else "flat")
                    want[1] = RG.FLOOR
                    if rig == "R15":
                        W = Ws[k]
                        M = W[RG.FOOT[rig][side]].copy()
                        M[:3, 3] += want - (M @ np.r_[pt, 1.0])[:3]       # the foot keeps its turn; its pivot goes back where it stood
                        world = legs.leg_ik(P_, W, side, M)
                        for part in LEGS[rig][side]:
                            poses[k] = _set_world_rot(rg, poses[k], part, world[part])
                    else:
                        M = Ws[k][RG.FOOT[rig][side]]
                        yaw = math.degrees(math.atan2(M[0, 2], M[2, 2]))
                        on_local = np.array([0.0, -half, {"heel": .5, "toe": -.5, "flat": 0.0}[on]])
                        at = want + M[:3, :3] @ (on_local - pt)          # the "on" point, from the pivot where it must stay
                        feet = {side: {"at": [at[0], at[2]], "on": on, "yaw": yaw}}
                        poses[k] = P_.replant(poses[k], feet, "y")
            i = j + 1
    return poses


def feet_clearance(ctx, frames, poses, lift_to=0.04):
    """R15: a foot in the air keeps its lowest corner above the floor (it would scrape or sink otherwise); legs bend more to lift it"""
    rig, rg = ctx["rig"], ctx["rg"]
    if rig != "R15":
        return poses
    P_ = kit.poser(rig, ctx["clip"].get("prop"))
    con = D.foot_contacts(rg, frames, poses, ctx["gs"], ctx["fps"])
    for side in "LR":
        h = np.array([c[:, 1].min() - RG.FLOOR for c in con[side]["pts"]])
        planted = con[side]["planted"]
        need = np.where(planted, 0.0, np.maximum(0.0, lift_to - h))
        # the sample a planted stretch starts at stays on the floor: the foot lands there
        lift = D.envelope(need, reach=1, sigma=0.8)
        lift[planted] = 0.0
        for i in np.nonzero(lift > 1e-4)[0]:
            W = RG.fk(rg, poses[i])
            foot = RG.FOOT[rig][side]
            sole = (W[foot] @ np.array([0.0, -0.15, 0.0, 1.0]))[:3] + np.array([0.0, lift[i], 0.0])
            knee = W[LEGS[rig][side][0]][:3, :3] @ np.array([0.0, 0, -1])
            world = P_._two_bone(W, LEGS[rig][side], sole, knee, W[foot][:3, :3], hinge=-1.0, end_point=(0.0, -0.15, 0.0), w_rot=3.0)
            for part in LEGS[rig][side]:
                poses[i] = _set_world_rot(rg, poses[i], part, world[part])
    return poses


def sink(ctx, frames, poses, limit=0.02):
    """nothing under the floor: lift the root where a foot or a hand goes under"""
    rig, rg = ctx["rig"], ctx["rg"]
    root = RG.ROOT_BONE[rig]
    Q = RG.Q_of(RG.joint_of(rg, root))
    need = np.zeros(len(frames))
    for i, P in enumerate(poses):
        W = RG.fk(rg, P)
        lo = 0.0
        for part, (M, size) in RC.part_boxes(rg, W).items():
            if part.startswith("tool:"):
                continue
            h = size / 2
            pts = np.array([(M @ np.array([sx * h[0], sy * h[1], sz * h[2], 1.0]))[:3] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
            lo = max(lo, RG.FLOOR - pts[:, 1].min())
        need[i] = max(0.0, lo - limit)
    if not need.any():
        return poses
    up = D.envelope(need, reach=2, sigma=1.5)
    for i, P in enumerate(poses):
        if up[i] > 0:
            T = P[root].copy()
            T[:3, 3] = T[:3, 3] + Q.T @ np.array([0.0, up[i], 0.0])
            P[root] = T
    return poses


# ------------------------------------------------------------------------------------------------ limits, head, grip
def _angles(rg, P):
    anim = {"joints": {p: {"t": [0.0], "pos": [T[:3, 3].tolist()], "quat": [RG.quat(T[:3, :3]).tolist()]} for p, T in P.items()},
            "times": [0.0], "fps": 30.0, "length": 0.0}
    return RC.joint_angles(rg, anim, 0.0)


def limits(ctx, frames, poses):
    """a joint past its limit eases back toward rest, just enough (the amount smoothed over time)"""
    rg = ctx["rg"]
    by_joint = {}
    for i, P in enumerate(poses):
        for jn, meas, v, lim in RC.over_limits(_angles(rg, P)):
            by_joint.setdefault(jn, np.zeros(len(frames)))
    for jn in by_joint:
        part = next(j["part1"] for j in rg["joints"] if j["name"] == jn)
        need = np.zeros(len(frames))
        for i, P in enumerate(poses):
            if not any(b[0] == jn for b in RC.over_limits(_angles(rg, P))):
                continue
            lo, hi = 0.0, 1.0
            for _ in range(10):
                t = (lo + hi) / 2
                Q = dict(P)
                Q[part] = _toward_rest(P[part], t)
                if any(b[0] == jn for b in RC.over_limits(_angles(rg, Q))):
                    lo = t
                else:
                    hi = t
            need[i] = min(1.0, hi + 0.02)
        amt = np.clip(D.envelope(need, reach=1, sigma=1.2), 0, 1)
        for i, P in enumerate(poses):
            if amt[i] > 0:
                P[part] = _toward_rest(P[part], amt[i])
    return poses


def _toward_rest(T, t):
    q = RG.quat(T[:3, :3])
    q2 = RG.slerp(q, np.array([1.0, 0, 0, 0]), t)
    out = T.copy()
    out[:3, :3] = RG.rot(q2)
    return out


def head_aim(ctx, frames, poses, limit=40.0):
    """the head looks within `limit` degrees of where the body faces (turned back at the neck)"""
    rig, rg = ctx["rig"], ctx["rg"]
    need = np.zeros(len(frames))
    for i, P in enumerate(poses):
        W = RG.fk(rg, P)
        f = W["Head"][:3, :3] @ np.array([0.0, 0, -1])
        yaw = math.degrees(math.atan2(-f[0], -f[2]))
        if abs(yaw) > limit:
            need[i] = yaw - math.copysign(limit, yaw)
    if not need.any():
        return poses
    sm = D.smooth_vectors(need[:, None], sigma=1.5)[:, 0]
    big = D.envelope(np.abs(need), reach=1, sigma=1.2)
    corr = np.sign(sm) * big
    for i, P in enumerate(poses):
        if abs(corr[i]) > 1e-3:
            poses[i] = D.rotate_at_joint(rg, P, "Head", RG.Ry(-corr[i]))
    return poses


def grip_lock(ctx, frames, poses):
    """weapons and tools stay locked in the fist: the prop joints rest (their Transform is the grip itself)"""
    rg = ctx["rg"]
    props = [j["part1"] for j in rg["joints"] if j.get("prop")]
    for P in poses:
        for p in props:
            if p in P:
                P[p] = np.eye(4)
    return poses


# ------------------------------------------------------------------------------------------------ smoothness
def dejitter(ctx, frames, poses, rounds=4):
    """direction reversals faster than the rules allow: smooth that joint over +-2 frames there (never on protected frames)"""
    rig, rg, clip = ctx["rig"], ctx["rg"], ctx["clip"]
    name_to_part = {j["name"]: j["part1"] for j in rg["joints"]}
    hits, contacts = ctx.get("hits", []), ctx.get("contacts", [])
    n = float(frames[-1])
    near = lambda f, fs: any(min(abs(f - c), n - abs(f - c)) <= 2 for c in fs)
    for _ in range(rounds):
        anim = _anim(frames, poses, ctx)
        k, t = RC.times_of(anim)
        hit = int(round(hits[0])) if hits else None
        sm = RC.smooth(rg, anim, k, t, hit, bool(clip.get("loop")), {"head": [], "butt": [], "tips": {}, "n": [], "shaft": []})
        rows = [r for r in sm if not near(r["frame"], hits) and not (LEG.search(r["part"]) and near(r["frame"], contacts))]
        if not rows:
            break
        root = RG.ROOT_BONE[rig]
        for r in rows:
            part = name_to_part.get(r["part"])
            if part is None:
                continue
            if LEG.search(r["part"]):
                idx = [i for i, f in enumerate(frames) if abs(f - r["frame"]) <= 2.5]
                Y = np.array([poses[i][root][:3, 3] for i in range(len(frames))])
                for i in idx:
                    w = np.exp(-0.5 * ((frames - frames[i]) / 1.5) ** 2)
                    w[np.abs(frames - frames[i]) > 4] = 0
                    T = poses[i][root].copy()
                    T[:3, 3] = (w[:, None] * Y).sum(0) / w.sum()
                    poses[i][root] = T
            idx = [i for i, f in enumerate(frames) if abs(f - r["frame"]) <= 2.5]
            Q = np.array([RG.quat(poses[i][part][:3, :3]) for i in range(len(frames))])
            for i in range(1, len(Q)):
                if Q[i] @ Q[i - 1] < 0:
                    Q[i] = -Q[i]
            for i in idx:
                w = np.exp(-0.5 * ((frames - frames[i]) / (1.2)) ** 2)
                w[np.abs(frames - frames[i]) > 3] = 0
                q = (w[:, None] * Q).sum(0)
                q /= np.linalg.norm(q)
                T = poses[i][part].copy()
                T[:3, :3] = RG.rot(q)
                poses[i][part] = T
    return poses


def _anim(frames, poses, ctx):
    fps = ctx["fps"]
    parts = list(poses[0])
    joints = {}
    for p in parts:
        Q, Pp, prev = [], [], None
        for P in poses:
            q = RG.quat(P[p][:3, :3])
            if prev is not None and q @ prev < 0:
                q = -q
            prev = q
            Q.append(q.tolist())
            Pp.append(P[p][:3, 3].tolist())
        joints[p] = {"t": [f / fps for f in frames], "pos": Pp, "quat": Q}
    n = float(frames[-1])
    mt = C.meta(ctx["clip"], ctx["rig"])                    # a rig can have its own markers, speed and HitFrame
    return {"name": ctx["clip"]["name"], "loop": mt["loop"], "length": n / fps, "fps": fps, "attributes": dict(mt["attributes"], FPS=fps),
            "times": [f / fps for f in frames], "joints": joints, "markers": [dict(m, time=float(m["frame"]) / fps) for m in mt["markers"]]}


def seam_blend(ctx, frames, poses, reach=3.0, sigma=1.2):
    """a loop that hitches: every joint smoothed across the seam as if the cycle went on (last frames -> first frames), then the
    last pose made exactly the first"""
    if not ctx["clip"].get("loop"):
        return poses
    n = float(frames[-1])
    idx = [i for i, f in enumerate(frames) if f <= reach or f >= n - reach]
    cyc = lambda f: f if f <= n / 2 else f - n                       # frames around the seam on one line: ... -2, -1, 0, 1, 2 ...
    root = RG.ROOT_BONE[ctx["rig"]]
    new = {}
    for i in idx:
        out = {}
        for p in poses[i]:
            if p == root or RG.joint_of(ctx["rg"], p).get("prop"):
                continue
            ref = RG.quat(poses[i][p][:3, :3])
            acc, wsum = np.zeros(4), 0.0
            for j in idx:
                d = cyc(frames[j]) - cyc(frames[i])
                if abs(d) > 3 * sigma or j == len(frames) - 1:
                    continue
                q = RG.quat(poses[j][p][:3, :3])
                if q @ ref < 0:
                    q = -q
                w = math.exp(-0.5 * (d / sigma) ** 2)
                acc += w * q
                wsum += w
            q = acc / np.linalg.norm(acc)
            # fade the smoothing out away from the seam
            u = max(0.0, 1.0 - abs(cyc(frames[i])) / reach)
            q = RG.slerp(ref, q, u * u * (3 - 2 * u))
            T = poses[i][p].copy()
            T[:3, :3] = RG.rot(q)
            out[p] = T
        new[i] = out
    for i, out in new.items():
        poses[i].update(out)
    poses[-1] = {p: T.copy() for p, T in poses[0].items()}
    return poses


def joints_zero(ctx, frames, poses):
    """limbs and the head only turn: any position on a non-root joint goes"""
    root = RG.ROOT_BONE[ctx["rig"]]
    for P in poses:
        for p, T in P.items():
            if p != root and np.linalg.norm(T[:3, 3]) > 1e-9 and not RG.joint_of(ctx["rg"], p).get("prop"):
                T = T.copy()
                T[:3, 3] = 0
                P[p] = T
    return poses
