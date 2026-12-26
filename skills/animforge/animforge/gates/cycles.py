"""Smoothness and seam of loops (cycles), measured the way the movement pack's triage settled on (Review/movement/triage.md):

- A fast smooth cycle trips the raw reversal rule at every end of a swing (a 14.5-frame run with an 11 degree arm swing already
  does: the arm turns > 2 deg/frame one frame before and after the turnaround). So in a loop a reversal only counts as a SNAP:
  both turns faster than half the joint's top speed in the clip, and never slower than that on the frame between them (the shared
  checker's "ease", 2026-12-21: a smooth swing always slows below half its top speed at its turning point, wherever the turn falls
  between two frames; without it the ankles and hips of the owner's approved Walk, Jog and Run read as snaps).
- WOBBLES catch the noise the raw rule was meant for: the change of turn flips back within one frame, both changes over 2 deg/frame
  per frame and over 40% of the joint's biggest change in the clip. Smooth motion never shows it.
- The SEAM: the jump from the last frame into the first (<= 2 deg), and the change of turning speed across it, which a smooth loop
  shares with its neighbours (a fast cycle changes speed by 8 deg/frame per frame at the end of a swing). It hitches when the
  change across the seam is over 4, over 1.5x the change one frame before or after, and over what the same joint of the other side
  does half a cycle away: a gait's seam often falls on a foot strike, and then both sides show the same change (approved Jog: the
  right hip 13.9 deg/frame at the seam, the left hip 13.9 half a cycle later). A hitch is on one side only.
- A TOOL in the hand of a fast cycle (a pick carried at a jog) is judged the same way, on its head and tips.
- Fractional loops (14.5 frames) are resampled evenly round the cycle, so no step is longer than the others.

Legs may turn hard at a foot strike (an impact, like a Hit): legs near a FootL / FootR / Land marker are excused, everything near a
Hit is excused.
"""
import numpy as np

import joint_check as JC  # noqa: E402
import rules_check as RC  # noqa: E402

REV_DEG, TURNING, WOB, SNAP_SHARE, WOB_SHARE = 120.0, 2.0, 2.0, 0.5, 0.4
SEAM_JUMP, SEAM_SPEED, SEAM_SHARE = 2.0, 4.0, 1.5
SEAM_TYPICAL = 2.0     # a seam's speed change may also reach twice the joint's typical (median) change per frame in the cycle
SEAM_MIRROR = 1.05     # or this many times what the other side's joint does half a cycle away


def _angle(a, b):
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    return float(np.degrees(np.arccos(np.clip(np.dot(a, b) / (na * nb), -1, 1)))) if na > 0 and nb > 0 else 0.0


def turns(rg, anim):
    """per joint (not the root): its turn per frame (deg/frame vectors, in the joint's C0 frame like rules_check.smooth) at m evenly
    spaced samples round the cycle; returns ({joint: m x 3}, frame of each sample, frames per sample)"""
    n = anim["length"] * anim["fps"]
    m = max(4, int(round(n)))
    step = n / m
    ts = [i * anim["length"] / m for i in range(m)]
    out = {}
    for j in rg["joints"]:
        if JC.kind(j) == "root":
            continue
        C0 = JC.cf(j["c0"])[:3, :3] if j.get("c0") is not None else np.eye(3)
        Rs = [C0 @ JC.at(anim, j["part1"], t)[:3, :3] @ C0.T for t in ts]
        out[j["name"]] = np.array([RC.ang_vel(Rs[i], Rs[(i + 1) % m]) for i in range(m)]) / step
    return out, [i * step for i in range(m)], step


def tool_moves(rg, anim):
    """like turns(), for the held tool's head and tips: studs per frame at evenly spaced samples round the cycle"""
    tool = (rg.get("prop") or {}).get("tool")
    if not tool:
        return {}
    tool = dict(RC.TOOL_DEFAULT, **tool)
    n = anim["length"] * anim["fps"]
    m = max(4, int(round(n)))
    Ms = [JC.pose(rg, anim, i * anim["length"] / m).get(tool["part"]) for i in range(m)]
    if Ms[0] is None:
        return {}
    out = {}
    for name, p in [("tool head", tool["head"])] + [("tool tip " + k, v) for k, v in tool["tips"].items()]:
        P = np.array([(M @ np.r_[np.asarray(p, float), 1.0])[:3] for M in Ms])
        out[name] = (np.roll(P, -1, axis=0) - P) * m / n
    return out


def _excused(name, f, hits, contacts, n, legs):
    d = lambda a, b: min(abs(a - b) % n, n - abs(a - b) % n)
    if any(d(f, h) <= 2 for h in hits):
        return True
    return bool(legs.search(name)) and any(d(f, c) <= 2 for c in contacts)


def reversals(w, frames, share=0.0, floor=TURNING):
    """sample indices where the turn reverses within 2 samples while both are fast (share > 0: faster than share * top speed, and no
    slower on the sample between them)"""
    m = len(w)
    top = float(np.linalg.norm(w, axis=1).max()) if m else 0.0
    thr = max(floor, share * top)
    out = []
    for k in range(m):
        for d in (1, 2):
            a, b = w[k], w[(k + d) % m]
            if np.linalg.norm(a) > thr and np.linalg.norm(b) > thr and _angle(a, b) > REV_DEG:
                if share and d == 2 and np.linalg.norm(w[(k + 1) % m]) <= thr:
                    continue                                              # it eased round the turn
                out.append(((k + d) % m, round(float(min(np.linalg.norm(a), np.linalg.norm(b))), 2)))
                break
    return out


def wobbles(w, step, floor=WOB):
    """sample indices where the change of turn flips back within one sample, both changes over `floor` (deg/frame per frame) and over
    WOB_SHARE of the joint's biggest change"""
    a = np.diff(np.vstack([w, w[:1]]), axis=0) / step        # per frame per frame
    m = len(a)
    top = float(np.linalg.norm(a, axis=1).max()) if m else 0.0
    t = max(floor, WOB_SHARE * top)
    out = []
    for k in range(m):
        p, q = a[k], a[(k + 1) % m]
        if np.linalg.norm(p) > t and np.linalg.norm(q) > t and _angle(p, q) > REV_DEG:
            out.append(((k + 1) % m, round(float(min(np.linalg.norm(p), np.linalg.norm(q))), 2)))
    return out


def smooth(rg, anim, hits, contacts, legs):
    """{"snaps": [...], "wobbles": [...], "raw": n} for a loop; rows {"part", "frame", "speed"}"""
    W, frames, step = turns(rg, anim)
    n = anim["length"] * anim["fps"]
    res = {"snaps": [], "wobbles": [], "raw": 0}
    tool = tool_moves(rg, anim)
    for name, w in list(W.items()) + list(tool.items()):
        lo, wlo = (RC.TIP_MOVING, RC.TIP_MOVING) if name in tool else (TURNING, WOB)
        for kind, rows in (("raw", reversals(w, frames, floor=lo)), ("snaps", reversals(w, frames, SNAP_SHARE, lo)),
                           ("wobbles", wobbles(w, step, wlo))):
            rows = [(k, s) for k, s in rows if not _excused(name, frames[k], hits, contacts, n, legs)]
            if kind == "raw":
                res["raw"] += len(rows)
            else:
                res[kind] += [{"part": name, "frame": round(frames[k], 2), "speed": s} for k, s in rows]
    return res


def seam(rg, anim):
    """the jump end -> start and the change of turning speed across the seam against its neighbours; the worst joint.
    A hitch is a seam that stands out from the motion around it: the speed change across it may reach SEAM_SPEED (rules_check's
    limit), SEAM_SHARE times the change one frame either side, SEAM_TYPICAL times the joint's typical change per frame round
    the cycle (a sprinting thigh changes speed by 20 deg/frame at push-off; 4 at the seam is ordinary for it, not a hitch), or what
    the other side's joint does half a cycle away (the foot strike both sides share)."""
    fps, L = anim["fps"], anim["length"]
    R = lambda part, f: JC.at(anim, part, (f % (L * fps)) / fps)[:3, :3]
    tw, _, step = turns(rg, anim)
    typical = {name: float(np.median(np.linalg.norm(np.roll(w, -1, axis=0) - w, axis=1))) / step for name, w in tw.items()}
    parts = {j["name"]: j["part1"] for j in rg["joints"]}
    other = lambda name: name.replace("Left", "@").replace("Right", "Left").replace("@", "Right")
    worst = None
    for j in rg["joints"]:
        if JC.kind(j) == "root":
            continue
        p = j["part1"]
        end, start = JC.at(anim, p, L)[:3, :3], JC.at(anim, p, 0.0)[:3, :3]
        jump = float(np.linalg.norm(RC.ang_vel(end, start)))
        n = L * fps
        w = lambda a, b: RC.ang_vel(R(p, a), R(p, b))
        w_end = RC.ang_vel(JC.at(anim, p, L - 1.0 / fps)[:3, :3], end)
        w_start = RC.ang_vel(start, R(p, 1))
        w_pre, w_post = w(n - 2, n - 1), w(1, 2)
        dv = float(np.linalg.norm(w_start - w_end))
        nb = max(float(np.linalg.norm(w_end - w_pre)), float(np.linalg.norm(w_post - w_start)))
        q = parts.get(other(j["name"])) if other(j["name"]) != j["name"] else None
        turn = lambda f: RC.ang_vel(R(q, f), R(q, f + 1))
        mirror = max(float(np.linalg.norm(turn(n / 2 + e) - turn(n / 2 + e - 1))) for e in (-0.5, 0.0, 0.5)) if q else 0.0
        allowed = max(SEAM_SPEED, SEAM_SHARE * nb, SEAM_TYPICAL * typical.get(j["name"], 0.0), SEAM_MIRROR * mirror)
        bad = max(0.0, jump - SEAM_JUMP) + max(0.0, dv - allowed) / 4
        row = {"joint": j["name"], "jump": round(jump, 2), "speed_change": round(dv, 2), "neighbours": round(nb, 2),
               "typical": round(typical.get(j["name"], 0.0), 2), "other_side": round(mirror, 2),
               "allowed": round(allowed, 2), "ok": jump <= SEAM_JUMP and dv <= allowed, "_bad": bad, "_size": jump + dv / 4}
        if worst is None or (bad, row["_size"]) > (worst["_bad"], worst["_size"]):
            worst = row
    worst = worst or {"joint": "", "jump": 0.0, "speed_change": 0.0, "neighbours": 0.0, "allowed": SEAM_SPEED, "ok": True}
    return {k: v for k, v in worst.items() if not k.startswith("_")}
