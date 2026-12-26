"""Appeal check: the APPEAL items of docs/RULES.md that a script can measure. The rules are limits; these ask for life.

    python appeal_check.py PACK.rbxmx [--prop PROP.json] [--rig R6] [--anim Walk] [--kind KIND] [--run-speed 28] [--json OUT.json]

Speed bands (the owner, 2026-12-21, agreed by Movement and Mining; docs/RULES.md appeal item 8): Walk is made for about 8 studs/s,
Jog for 16 (Roblox's default WalkSpeed) with a short flight, Run for 28 (the tester's run speed). Was: Walk for 16.

The pack is read as Studio plays it (joint_check: Linear poses between keyframes), sampled 4 times a frame.
KIND is guessed from the clip when not given:
    walk    *Walk*            jog     *Jog*                    run     *Run*, *Sprint*          land    *Land*          idle    *Idle*
    strike  a Hit marker or HitFrame attribute, or Mine*, M1*, *Attack*, *Slash*, *Critical*, *Swing*; a Release marker (a gun's or
            a bow's shot) is a contact as a Hit is (Weapons, 2026-12-21): the strike leads into the HitFrame, else the first Hit
            marker, else the first Release marker (rules_check.main_contact)
    other   anything else: only weight, frozen parts and contrast
A held tool (the prop, in rules_check.HOLDING's hand) makes the other arm the free arm, and a walk or idle with a tool a carry.
A two-handed tool (its prop's "tool" entry has "two_handed"): the other arm is free only on the frames its hand is off the handle
(rules_check.hold_state); freearm is judged on those frames. A hand jointed to a tool of its own (dual weapons) is not free either.

Items, one line each in the report (the numbers are the ones written in docs/RULES.md, "Appeal"; the rest are set here):
 swing     walk/jog/run: each free arm reaches 25-40 degrees forward and 25-40 back of hanging straight down (jog: 35-55 forward,
           35-50 back; run: 45-70 forward, 45-60 back), at the shoulder (the arm against the torso), opposite its own leg
           (correlation below -0.5). +-3 counts as "about".
 elbows    R15 walk: the elbow of a swinging arm bends 15-30 degrees at its back swing; jog: 45-90 throughout; run: 70-110 throughout
 twist     walk/jog/run: the chest turns 5-10 degrees each way (R15: UpperTorso on LowerTorso; R6: the torso against the direction of
           travel), with the arms: the shoulder of the forward arm ahead (correlation above 0.5)
 lean      walk 2-8 degrees forward on average, jog 5-12, run 10-20 (the torso's up against straight up)
 head      walk/jog/run: steady, the head turns at most 5 degrees over the cycle in any direction (world)
 weight    the body (R6 Torso, R15 LowerTorso) goes up and down: walk/jog/run 0.1 studs or more on each step (two dips a cycle),
           strike 0.1 (lowest at the Hit or after it), idle 0.02
 overlap   walk/jog/run: each free arm's swing trails its opposite leg (the body) by 1-3 frames. strike: the body turns fastest first,
           then the striking arm, then the tool tip (proximal to distal; two parts count as peaking together, not out of order,
           when one is still within 95% of its top speed as the other peaks: an arm and the tool rigid in its hand peak together,
           and a sub-frame wobble between them is not an order),
           and something still moves after the Hit (follow-through: the torso or the free arm turns 3 degrees or more in the 3
           frames after it)
 frozen    every body joint turns at least 2 degrees over the clip; a carried tool turns at least 3 degrees against the torso
           and its far end moves at least 0.05 studs up and down against the torso; in a walk, jog or run it also bobs on every step:
           the step rate's share of that up-and-down motion (twice a cycle) is at least 0.02 studs each way
 freearm   one-handed clips: the free arm never goes more than 20 degrees out to the side at the shoulder, and its hand (R6: the
           arm's lower end) stays within 1 stud of the torso's side
 impact    strike: from the top of the wind-up to the Hit the torso leans at least 15 degrees further into it and the body drops or
           moves toward the hit by 0.1 studs or more. land: the body drops (R15 hips 0.8 studs = 40% of the standing hip height, R6
           chest 0.5) and holds within 10% of that drop of its lowest point for 3 frames or more
 contrast  the body's outline (its convex hull, the tool left out) at the clip's biggest, against the neutral pose's (standing,
           arms down), in area, from the front or from the side: walk 2.0 times or more, jog 2.2, run 2.4, strike 2.0, anything else 1.2
           (a body seen from the side is 1 stud deep, so a stride or a lunge grows it fast; a lifeless walk stays under 1.9).
           How much wider and taller it is there is printed too
 speed     walk: made for about 8 studs/s (GroundSpeed within 20%, so it plays at about 1x there); jog: 16 (Roblox's default
           WalkSpeed); run: --run-speed (default 28)
 flight    jog/run: both soles 0.15 studs or more above the floor on every step, jog for 1 frame or more, run for 2 or more
 knees     R15 jog/run: the swinging thigh comes up in front (against the hips), jog 45 degrees or more, run 60 or more

As a module: rigs = rules_check.setup(pack, prop); a = measure(rig, anim); print("\\n".join(lines(a)))
"""
import argparse
import json
import os
import sys

import numpy as np
from scipy.spatial import ConvexHull

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import joint_check as JC   # noqa: E402
import rules_check as RC   # noqa: E402

PER_FRAME = 4
WALK_SPEED, JOG_SPEED, RUN_SPEED = 8.0, 16.0, 28.0         # speed bands, 2026-12-21 (Walk was made for 16 before)
ABOUT = 3.0
SWING = {"walk": ((25.0, 40.0), (25.0, 40.0)), "jog": ((35.0, 55.0), (35.0, 50.0)),
         "run": ((45.0, 70.0), (45.0, 60.0))}     # (forward, back)
ELBOW_WALK, ELBOW_JOG, ELBOW_RUN = (15.0, 30.0), (45.0, 90.0), (70.0, 110.0)
TWIST = (5.0, 10.0)
LEAN = {"walk": (2.0, 8.0), "jog": (5.0, 12.0), "run": (10.0, 20.0)}
HEAD_STEADY = 5.0
BOB = {"walk": 0.1, "jog": 0.1, "run": 0.1, "strike": 0.1, "idle": 0.02, "other": 0.02}
LAND_DROP = {"R6": 0.5, "R15": 0.8}
LAG = (1.0, 3.0)                    # frames
FROZEN, TOOL_TURN, TOOL_BOB, STEP_BOB = 2.0, 3.0, 0.05, 0.02
PEAK_SHARE = 0.95       # two parts peak together if one is within 95% of its top speed when the other peaks
FREE_OUT, FREE_SIDE = 20.0, 1.0
IMPACT_LEAN, IMPACT_MOVE = 15.0, 0.1
LAND_HOLD = 3
CONTRAST = {"walk": 2.0, "jog": 2.2, "run": 2.4, "strike": 2.0}      # area against the neutral pose; any other kind 1.2
SPEED_TOL = 0.2
FLIGHT_UP, FLIGHT_FRAMES, KNEE_LIFT = 0.15, 2, 60.0          # a run's
FLIGHT_FRAMES_JOG, KNEE_LIFT_JOG = 1, 45.0                     # a jog's
FOLLOW = 3.0

N = {"R6": {"torso": "Torso", "body": "Torso", "head": "Head",
            "arm": {"L": "Left Arm", "R": "Right Arm"}, "hand": {"L": "Left Arm", "R": "Right Arm"},
            "shoulder": {"L": "Left Shoulder", "R": "Right Shoulder"}, "hip": {"L": "Left Hip", "R": "Right Hip"},
            "feet": {"L": ("Left Leg", 1.0), "R": ("Right Leg", 1.0)}},
     "R15": {"torso": "UpperTorso", "body": "LowerTorso", "head": "Head",
             "arm": {"L": "LeftUpperArm", "R": "RightUpperArm"}, "hand": {"L": "LeftHand", "R": "RightHand"},
             "shoulder": {"L": "LeftShoulder", "R": "RightShoulder"}, "elbow": {"L": "LeftElbow", "R": "RightElbow"},
             "hip": {"L": "LeftHip", "R": "RightHip"}, "waist": "Waist",
             "feet": {"L": ("LeftFoot", 0.15), "R": ("RightFoot", 0.15)}}}
OPP = {"L": "R", "R": "L"}


def guess_kind(anim):
    n = anim["name"].lower()
    attrs = anim.get("attributes", {})
    if "walk" in n:
        return "walk"
    if "jog" in n:
        return "jog"
    if "run" in n or "sprint" in n:
        return "run"
    if "land" in n:
        return "land"
    if "idle" in n:
        return "idle"
    if (attrs.get("HitFrame") is not None or any(m.get("name") in RC.CONTACTS for m in anim.get("markers") or [])
            or any(w in n for w in ("mine", "m1", "attack", "slash", "critical", "swing"))):
        return "strike"
    return "other"


def hit_frame(anim):
    """the contact the strike leads into: the HitFrame attribute, else the first Hit marker, else the first Release marker"""
    attrs = anim.get("attributes", {})
    if attrs.get("HitFrame") is not None:
        return float(attrs["HitFrame"])
    f, _ = RC.main_contact(anim)
    return float(f) if f is not None else None


def rest_anim():
    return {"name": "rest", "joints": {}, "times": [0.0], "length": 0.0, "fps": 30.0}


def local_turn(rig, anim, joint, t):
    """the joint's turn from rest in its parent part's axes"""
    C0 = JC.cf(joint["c0"])[:3, :3]
    return C0 @ JC.at(anim, joint["part1"], t)[:3, :3] @ C0.T


def fwd_angle(M):
    """where a limb hanging straight down at rest now points, as degrees forward (+) or back (-) in its parent's side plane"""
    d = M @ np.array([0.0, -1.0, 0.0])
    return float(np.degrees(np.arctan2(-d[2], -d[1])))


def out_angle(M, side):
    d = M @ np.array([0.0, -1.0, 0.0])
    return float(np.degrees(np.arcsin(np.clip(max(0.0, side * d[0]), 0.0, 1.0))))


def bend(M):
    d = M @ np.array([0.0, -1.0, 0.0])
    return float(np.degrees(np.arccos(np.clip(-d[1], -1.0, 1.0))))


def yaw_of(R):
    f = R @ np.array([0.0, 0.0, -1.0])
    return float(np.degrees(np.arctan2(-f[0], -f[2])))


def lean_of(R):
    u = R @ np.array([0.0, 1.0, 0.0])
    return float(np.degrees(np.arcsin(np.clip(-u[2], -1.0, 1.0))))


def angle_between(A, B):
    return float(np.linalg.norm(np.degrees(RC.rotvec(B @ A.T))))


def corr(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if a.std() < 1e-9 or b.std() < 1e-9:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def dips(y, loop, share=0.25, least=0.005):
    """how many separate dips (local lows deeper than share of the range) the series has; none if it moves less than least"""
    y = np.asarray(y, float)
    rng = y.max() - y.min()
    if rng < least:
        return 0
    n = len(y)
    idx = range(n) if loop else range(1, n - 1)
    lows = [i for i in idx if y[i] <= y[(i - 1) % n] and y[i] < y[(i + 1) % n]]
    kept = []
    for i in lows:
        # a low counts if the series rises by share of the range on both sides before the next lower point
        ok = True
        for step in (-1, 1):
            j, top = i, y[i]
            for _ in range(n // 2 if loop else n):
                j = j + step
                if not loop and (j < 0 or j >= n):
                    break
                j %= n
                if y[j] < y[i]:
                    break
                top = max(top, y[j])
            if top - y[i] < share * rng:
                ok = False
        if ok:
            kept.append(i)
    return len(kept)


def hull_area(pts):
    try:
        return float(ConvexHull(pts).volume)
    except Exception:
        return 0.0


def silhouette(rig, W):
    """the body's outline (no tool) from the front (x-y) and the side (z-y): (area, width, height) of its convex hull each"""
    pts = []
    for name, (M, size) in RC.part_boxes(rig, W).items():
        if name.startswith("tool:"):
            continue
        h = size / 2
        for cx in (-1, 1):
            for cy in (-1, 1):
                for cz in (-1, 1):
                    pts.append((M @ np.array([cx * h[0], cy * h[1], cz * h[2], 1.0]))[:3])
    P = np.array(pts)
    return [(hull_area(P[:, [a, 1]]), float(np.ptp(P[:, a])), float(np.ptp(P[:, 1]))) for a in (0, 2)]


def sole_low(rig, W, part, half):
    M = W[part]
    return min((M @ np.array([cx, -half, cz, 1.0]))[1] for cx in (-0.5, 0.5) for cz in (-0.5, 0.5))


# ---------------------------------------------------------------------------------------------- the measure
def measure(rig, anim, kind=None, run_speed=RUN_SPEED):
    kind = kind or guess_kind(anim)
    names = N[rig["rig"]]
    fps = anim["fps"]
    n = int(round(anim["length"] * fps))
    loop = bool(anim.get("loop"))
    count = (n if loop else n + 1) * PER_FRAME - (0 if loop else PER_FRAME - 1)
    f = np.arange(count) / PER_FRAME                    # clip frames
    t = f / fps
    joints = {j["name"]: j for j in rig["joints"]}
    prop = rig.get("prop")
    tool = dict(RC.TOOL_DEFAULT, **((prop or {}).get("tool") or {})) if prop else None
    hold_part = RC.HOLDING[rig["rig"]]
    holding = None
    if tool and any(j["part1"] == tool["part"] for j in rig["joints"]):
        holding = "R" if "Right" in hold_part else "L"
    free = [s for s in ("L", "R") if s != holding]
    if holding:                    # a hand jointed to a tool of its own (dual weapons: a blade or a gun in each hand) is not free
        busy = {("L" if j["part0"] == names["hand"]["L"] else "R") for j in rig["joints"]
                if JC.kind(j) == "prop" and j["part0"] in (names["hand"]["L"], names["hand"]["R"])}
        free = [s for s in free if s not in busy]
    carry = holding is not None and kind in ("walk", "idle", "jog", "run")
    W = [JC.pose(rig, anim, x) for x in t]
    torso, body = names["torso"], names["body"]
    a = {"rig": rig["rig"], "anim": anim["name"], "kind": kind, "frames": n, "loop": loop, "free": free, "holding": holding,
         "two_handed": bool(tool and tool.get("two_handed")), "items": {}}
    items = a["items"]

    def put(key, ok, text, **extra):
        # a plain bool (None = not measured): numpy's bools fail "is False" tests and go to JSON as 0.0 / 1.0
        items[key] = dict({"ok": None if ok is None else bool(ok), "text": text}, **extra)

    # per-sample series
    arm_fwd = {s: np.array([fwd_angle(local_turn(rig, anim, joints[names["shoulder"][s]], x)) for x in t]) for s in "LR"}
    arm_out = {s: np.array([out_angle(local_turn(rig, anim, joints[names["shoulder"][s]], x), 1.0 if s == "R" else -1.0)
                            for x in t]) for s in "LR"}
    leg_fwd = {s: np.array([fwd_angle(local_turn(rig, anim, joints[names["hip"][s]], x)) for x in t]) for s in "LR"}
    body_y = np.array([w[body][1, 3] for w in W])
    body_z = np.array([w[body][2, 3] for w in W])
    lean = np.array([lean_of(w[torso][:3, :3]) for w in W])
    if rig["rig"] == "R15":
        twist = np.array([RC.euler_yxz(local_turn(rig, anim, joints[names["waist"]], x))[0] for x in t])
    else:
        twist = np.array([yaw_of(w[torso][:3, :3]) for w in W])
    head_R = [w[names["head"]][:3, :3] for w in W]
    cyc = kind in ("walk", "jog", "run")

    # swing
    if cyc:
        (lo, hi), (blo, bhi) = SWING[kind]
        parts, good = [], True
        for s in free:
            fw, bk = float(arm_fwd[s].max()), float(-arm_fwd[s].min())
            c = corr(arm_fwd[s], leg_fwd[s])
            ok = lo - ABOUT <= fw <= hi + ABOUT and blo - ABOUT <= bk <= bhi + ABOUT and c < -0.5
            good &= ok
            parts.append("%s arm %.0f forward / %.0f back, against its leg %.2f" % ("left" if s == "L" else "right", fw, bk, c))
        if holding:
            parts.append("%s arm carries the tool" % ("right" if holding == "R" else "left"))
        put("swing", good if free else None, "; ".join(parts) + " (want %g-%g forward, %g-%g back, opposite the leg)"
            % (lo, hi, blo, bhi))

    # elbows
    if cyc and rig["rig"] == "R15":
        parts, good = [], True
        for s in free:
            el = np.array([bend(local_turn(rig, anim, joints[names["elbow"][s]], x)) for x in t])
            if kind == "walk":
                back = arm_fwd[s] <= arm_fwd[s].min() + 0.25 * (arm_fwd[s].max() - arm_fwd[s].min())
                v = float(el[back].mean())
                ok = ELBOW_WALK[0] - ABOUT <= v <= ELBOW_WALK[1] + ABOUT
                parts.append("%s %.0f at the back swing" % ("left" if s == "L" else "right", v))
            else:
                lo_, hi_ = ELBOW_JOG if kind == "jog" else ELBOW_RUN
                ok = lo_ - ABOUT <= el.min() and el.max() <= hi_ + ABOUT
                parts.append("%s %.0f to %.0f" % ("left" if s == "L" else "right", el.min(), el.max()))
            good &= ok
        want = "15-30 at the back swing" if kind == "walk" else "%g-%g throughout" % (ELBOW_JOG if kind == "jog" else ELBOW_RUN)
        put("elbows", good if free else None, "; ".join(parts) + " (want %s)" % want)

    # twist
    if cyc:
        amp = float(twist.max() - twist.min()) / 2
        sig = (arm_fwd["R"] if "R" in free else 0.0) - (arm_fwd["L"] if "L" in free else 0.0)
        c = corr(twist, sig) if free else 0.0
        ok = TWIST[0] - ABOUT / 3 <= amp <= TWIST[1] + ABOUT / 3 and c > 0.5
        put("twist", ok, "%s turns %.1f each way, with the arms %.2f (want 5-10, with the arms)"
            % ("chest on hips" if rig["rig"] == "R15" else "torso", amp, c))

    # lean
    if cyc:
        lo, hi = LEAN[kind]
        m = float(lean.mean())
        put("lean", lo <= m <= hi, "%.1f forward on average (%.1f to %.1f; want %g-%g)" % (m, lean.min(), lean.max(), lo, hi))

    # head
    if cyc:
        e = np.array([RC.euler_yxz(R) for R in head_R])
        rng = e.max(axis=0) - e.min(axis=0)
        put("head", float(rng.max()) <= HEAD_STEADY,
            "turns %.1f / %.1f / %.1f (yaw / pitch / roll) over the cycle (want %g or less)" % (rng[0], rng[1], rng[2], HEAD_STEADY))

    # weight
    bob = float(body_y.max() - body_y.min())
    need = BOB.get(kind, 0.02)
    extra = ""
    ok = bob >= need
    if cyc:
        d = dips(body_y[::PER_FRAME], loop)
        extra = ", %d dips a cycle" % d
        ok = ok and d == 2
    elif kind == "strike":
        h = hit_frame(anim)
        if h is not None:
            low = float(f[int(np.argmin(body_y))])
            extra = ", lowest at frame %.1f (Hit %.0f)" % (low, h)
            ok = ok and low >= h - 1
    put("weight", ok, "body goes up and down %.2f studs%s (want %g+)" % (bob, extra, need))

    # overlap
    if cyc and free:
        parts, good = [], True
        step = 1.0 / PER_FRAME
        L = len(t)
        for s in free:
            x = arm_fwd[s] - arm_fwd[s].mean()
            y = leg_fwd[OPP[s]] - leg_fwd[OPP[s]].mean()
            best, lag = -2.0, 0
            for k in range(-L // 2, L // 2):
                c = corr(x, np.roll(y, k))
                if c > best:
                    best, lag = c, k
            fr = lag * step
            ok = LAG[0] - 0.25 <= fr <= LAG[1] + 0.25
            good &= ok
            parts.append("%s arm trails the %s leg by %.2f frames (%.0f%% of the cycle)"
                         % ("left" if s == "L" else "right", "right" if s == "L" else "left", fr, 100 * fr / n))
        put("overlap", good, "; ".join(parts) + " (want %g-%g frames)" % LAG)
    elif kind == "strike" and tool:
        T = [w[tool["part"]] for w in W]
        tip = np.array([(M @ np.r_[np.asarray(tool["head"], float), 1.0])[:3] for M in T])
        sp_tip = np.r_[0.0, np.linalg.norm(np.diff(tip, axis=0), axis=1)]
        sp_body = np.r_[0.0, [angle_between(W[i - 1][torso][:3, :3], W[i][torso][:3, :3]) for i in range(1, len(W))]]
        arm = names["arm"][holding or "R"]
        sp_arm = np.r_[0.0, [angle_between(W[i - 1][arm][:3, :3], W[i][arm][:3, :3]) for i in range(1, len(W))]]
        h = hit_frame(anim)
        hi = int(round(h * PER_FRAME)) if h is not None else int(np.argmax(sp_tip))
        lo = max(0, hi - 8 * PER_FRAME)
        win = slice(lo, hi + 1)
        tb, ta, tt = (lo + int(np.argmax(s[win])) for s in (sp_body, sp_arm, sp_tip))

        def near(s, i):
            return s[i] >= PEAK_SHARE * s[win].max()
        after = slice(hi + 1, min(len(t), hi + 1 + 3 * PER_FRAME))
        follow_torso = float(sp_body[after].sum())
        fa = names["arm"][free[0]] if free else None
        follow_free = float(np.sum([angle_between(W[i - 1][fa][:3, :3], W[i][fa][:3, :3])
                                    for i in range(after.start, after.stop)])) if fa and after.stop > after.start else 0.0
        order = (tb <= ta or near(sp_body, ta)) and (ta <= tt or near(sp_tip, ta)) and tb < tt
        follow = max(follow_torso, follow_free) >= FOLLOW
        tie = []
        if tb > ta and near(sp_body, ta):
            tie.append("the body still at %.0f%% of its top speed as the arm peaks" % (100 * sp_body[ta] / sp_body[win].max()))
        if ta > tt and near(sp_tip, ta):
            tie.append("the tip still at %.0f%% of its top speed as the arm peaks" % (100 * sp_tip[ta] / sp_tip[win].max()))
        put("overlap", order and follow,
            "fastest: body %.2f, arm %.2f, tool tip %.2f (frames; want in that order%s); after the Hit the torso turns %.1f, the "
            "free arm %.1f degrees in 3 frames (want %g+)" % (f[tb], f[ta], f[tt], ": together, " + " and ".join(tie) if tie else "",
                                                             follow_torso, follow_free, FOLLOW))

    # frozen
    still = []
    for j in rig["joints"]:
        if JC.kind(j) != "body":
            continue
        R0 = local_turn(rig, anim, j, t[0])
        rng = max(angle_between(R0, local_turn(rig, anim, j, x)) for x in t)
        if rng < FROZEN:
            still.append("%s %.1f" % (j["name"], rng))
    tool_txt, tool_ok = "", True
    if carry and tool and tool["part"] in W[0]:
        rel = [W[i][torso][:3, :3].T @ W[i][tool["part"]][:3, :3] for i in range(len(W))]
        trn = max(angle_between(rel[0], r) for r in rel)
        far = np.array([(np.linalg.inv(W[i][torso]) @ W[i][tool["part"]] @ np.r_[np.asarray(tool["head"], float), 1.0])[:3]
                        for i in range(len(W))])
        fb = float(np.ptp(far[:, 1]))
        step = None
        if cyc and loop:
            y = far[:, 1] - far[:, 1].mean()
            step = float(2.0 * abs(np.fft.rfft(y)[2]) / len(y))       # the part of the bob that repeats on every step
        tool_ok = trn >= TOOL_TURN and fb >= TOOL_BOB and (step is None or step >= STEP_BOB)
        tool_txt = "; the tool turns %.1f against the torso, its far end moves %.2f studs up and down against it%s (want %g+ and %g+%s)" % (
            trn, fb, ", %.3f each way on every step" % step if step is not None else "", TOOL_TURN, TOOL_BOB,
            ", %g+ on every step" % STEP_BOB if step is not None else "")
    put("frozen", not still and tool_ok, ("no joint frozen" if not still else "frozen: " + ", ".join(still)) + tool_txt)

    # free arm
    two_handed = bool(tool and tool.get("two_handed"))
    if holding and not free:
        put("freearm", None, "a tool in each hand: no free arm")
    elif holding:
        s = free[0]
        hand = names["hand"][s]
        end = np.array([0.0, -1.0, 0.0, 1.0]) if rig["rig"] == "R6" else np.array([0.0, 0.0, 0.0, 1.0])
        side = np.array([abs((np.linalg.inv(w[torso]) @ w[hand] @ end)[0]) - rig["parts"][torso]["size"][0] / 2 for w in W])
        on = np.ones(len(W), bool)
        if two_handed:                       # a two-handed tool: the arm is free only while its hand is off the handle
            on = np.array([not (RC.hold_state(rig, w) or {}).get("two") for w in W])
        if on.any():
            out_s = np.where(on, arm_out[s], -np.inf)
            mx = float(out_s.max())
            at = float(f[int(np.argmax(out_s))])
            sd = float(np.where(on, side, -np.inf).max())
            put("freearm", mx <= FREE_OUT and sd <= FREE_SIDE,
                "%s arm out to the side up to %.0f degrees (frame %.1f), its hand up to %.2f studs off the torso's side (want %g / %g "
                "or less)%s" % ("left" if s == "L" else "right", mx, at, sd, FREE_OUT, FREE_SIDE,
                                (" on the %.0f of %d frames its hand is off the handle" % (on.sum() / PER_FRAME, n))
                                if two_handed else ""))
        else:
            put("freearm", None, "%s hand on the handle all the way: no free arm" % ("left" if s == "L" else "right"))

    # impact
    if kind == "strike" and tool:
        h = hit_frame(anim)
        if h is not None:
            hi = int(round(h * PER_FRAME))
            T = [w[tool["part"]] for w in W]
            tip_y = np.array([(M @ np.r_[np.asarray(tool["head"], float), 1.0])[1] for M in T])
            top = int(np.argmax(tip_y[:hi + 1]))
            dl = float(lean[hi] - lean[top])
            drop = float(body_y[top] - body_y[hi])
            fwd = float(body_z[top] - body_z[hi])
            put("impact", dl >= IMPACT_LEAN and max(drop, fwd) >= IMPACT_MOVE,
                "from the wind-up top (frame %.1f) to the Hit (%.0f): the torso leans %.0f degrees further, the body drops %.2f and "
                "moves %.2f toward it (want %g+ and %g+)" % (f[top], h, dl, drop, fwd, IMPACT_LEAN, IMPACT_MOVE))
    elif kind == "land":
        stand = float(JC.pose(rig, rest_anim(), 0.0)[body][1, 3])
        bottom = float(body_y.min())
        drop = stand - bottom
        near = body_y <= bottom + 0.1 * max(drop, 1e-6)
        run_, best_run = 0, 0
        for v in near:
            run_ = run_ + 1 if v else 0
            best_run = max(best_run, run_)
        hold = best_run / PER_FRAME
        need = LAND_DROP[rig["rig"]]
        put("impact", drop >= need and hold >= LAND_HOLD,
            "the %s %.2f studs under standing (frame %.1f) and holds within 10%% of that for %.1f frames (want %g+ and %d+)"
            % ("hips drop" if rig["rig"] == "R15" else "chest drops", drop, f[int(np.argmin(body_y))], hold, need, LAND_HOLD))

    # contrast
    if kind != "idle":
        rest = silhouette(rig, JC.pose(rig, rest_anim(), 0.0))
        sil = [silhouette(rig, w) for w in W[::PER_FRAME]]
        parts, best = [], 0.0
        for v, view in enumerate(("front", "side")):
            ra, rw, rh = rest[v]
            area = np.array([x[v][0] for x in sil]) / max(ra, 1e-9)
            wide = np.array([x[v][1] for x in sil]) / max(rw, 1e-9)
            tall = np.array([x[v][2] for x in sil]) / max(rh, 1e-9)
            best = max(best, float(area.max()))
            k = int(np.argmax(area))
            parts.append("%s %.2fx at frame %d (%.2fx as wide, %.2fx as tall there)" % (view, area[k], k, wide[k], tall[k]))
        need = CONTRAST.get(kind, 1.2)
        put("contrast", best >= need, "the body's outline at its biggest, against the neutral pose: " + "; ".join(parts)
            + " (want %g+ in one view)" % need)

    # speed
    if cyc:
        g = anim.get("attributes", {}).get("GroundSpeed")
        want = {"walk": WALK_SPEED, "jog": JOG_SPEED}.get(kind, run_speed)
        if g:
            rate = want / float(g)
            put("speed", 1 - SPEED_TOL <= rate <= 1 / (1 - SPEED_TOL),
                "GroundSpeed %.2f: plays at %.2fx at %g studs/s with the feet planted (want about 1x)" % (float(g), rate, want))
        else:
            put("speed", False, "no GroundSpeed attribute")

    # jog and run
    if kind in ("jog", "run"):
        need_air = FLIGHT_FRAMES_JOG if kind == "jog" else FLIGHT_FRAMES
        up = np.array([min(sole_low(rig, w, *names["feet"][s]) for s in "LR") + rig["rootHeight"] for w in W])
        air = up >= FLIGHT_UP
        runs, cur = [], 0
        order = list(range(len(air)))
        if loop and air.all():
            runs = [len(air)]
        else:
            if loop:                                   # start the count at a grounded sample so a run over the seam stays whole
                s0 = int(np.argmin(air))
                order = order[s0:] + order[:s0]
            for i in order:
                if air[i]:
                    cur += 1
                elif cur:
                    runs.append(cur)
                    cur = 0
            if cur:
                runs.append(cur)
        long_ = [r / PER_FRAME for r in runs if r / PER_FRAME >= need_air - 1e-9]
        put("flight", len(long_) >= 2, "%d flights of %d+ frames a cycle (%s; both soles %.2f+ studs up) (want one each step, 2)"
            % (len(long_), need_air, ", ".join("%.2f" % (r / PER_FRAME) for r in runs) or "none", FLIGHT_UP))
        if rig["rig"] == "R15":
            need_lift = KNEE_LIFT_JOG if kind == "jog" else KNEE_LIFT
            lift = float(max(leg_fwd["L"].max(), leg_fwd["R"].max()))
            put("knees", lift >= need_lift, "thigh up to %.0f degrees in front (want %g+)" % (lift, need_lift))
    return a


ORDER = ["swing", "elbows", "twist", "lean", "head", "weight", "overlap", "frozen", "freearm", "impact", "contrast", "speed",
         "flight", "knees"]


def lines(a):
    out = ["%s %s (%s%s)" % (a["rig"], a["anim"], a["kind"], ", carries the tool" if a["holding"] and a["kind"] in ("walk", "jog", "run", "idle")
                              else (", two-handed" if a.get("two_handed") else ", a tool in each hand" if not a["free"] else ", one-handed")
                              if a["holding"] else "")]
    for k in ORDER:
        if k in a["items"]:
            it = a["items"][k]
            mark = "ok  " if it["ok"] else "--  " if it["ok"] is None else "FAIL"
            out.append("  %-8s %s  %s" % (k, mark, it["text"]))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pack")
    ap.add_argument("--prop")
    ap.add_argument("--rig", nargs="*")
    ap.add_argument("--anim", nargs="*")
    ap.add_argument("--kind")
    ap.add_argument("--run-speed", type=float, default=RUN_SPEED)
    ap.add_argument("--json")
    a = ap.parse_args()
    rows = []
    for rig in RC.setup(a.pack, a.prop):
        if a.rig and rig["rig"] not in a.rig:
            continue
        for anim in rig["animations"]:
            if a.anim and anim["name"] not in a.anim:
                continue
            m = measure(rig, anim, a.kind, a.run_speed)
            rows.append(m)
            print("\n".join(lines(m)))
    if a.json:
        json.dump(rows, open(a.json, "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
