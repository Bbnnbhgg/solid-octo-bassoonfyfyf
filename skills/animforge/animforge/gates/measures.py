"""What the gates measure beyond the shared vendor\\baker checkers: overlaps with AnimForge's allowances, foot slide per contact, pops,
the two-handed hold, the cutting edge's side and the bake. auto.py turns the numbers into rows; the limits are in limits.py.
"""
import numpy as np

from ..core import clip as C, rigs
from ..keypose import air as AIR
from .limits import (CREASE, FADE_IN, LEG_JOINT, LIMITS, POP_BODY, POP_LEGS, POP_MAX, POP_RATIO, SPIN_AWAY, SPIN_TURN)
import joint_check as JC  # noqa: E402
import rules_check as RC  # noqa: E402


# ------------------------------------------------------------------------------------------------ reading a clip
def _worst(r):
    w = max(r["all"].items(), key=lambda kv: kv[1]) if r["all"] else ("", 0.0)
    r["depth"], r["pair"] = w[1], w[0]


def overlaps(rg, anim):
    """rules_check's clipping rows alone: per frame, how deep every pair of parts is in each other"""
    k, t = RC.times_of(anim)
    rows, pairs = [], None
    for i, x in enumerate(t):
        W = JC.pose(rg, anim, x)
        boxes = RC.part_boxes(rg, W)
        pairs = pairs or RC.pairs_for(rg, list(boxes))
        rows.append({"frame": int(k[i]), "all": RC.clipping(rg, boxes, pairs, W, RC.hold_state(rg, W))})
        _worst(rows[-1])
    return rows


def torso_yaw(rg, anim, t):
    """degrees the torso faces left (+) of the front, from its right side (steady however far it bends forward)"""
    r = JC.pose(rg, anim, t)[rigs.TORSO[rg["rig"]]][:3, 0]
    return float(np.degrees(np.arctan2(-r[2], r[0])))


def spin_head(rg, anim, m):
    """allow "spin": in a clip whose torso turns a whole turn, the frames where it faces away from the front judge the head against
    the torso when that is nearer (a head that already looks down the lane passes as it is). Changes m["head"]; returns the frames"""
    k, t = RC.times_of(anim)
    yaw = [torso_yaw(rg, anim, x) for x in t]
    un = np.degrees(np.unwrap(np.radians(yaw)))
    if not len(un) or float(un.max() - un.min()) < SPIN_TURN:
        return []
    out = []
    for i, r in enumerate(m["head"]):
        if abs(RC.wrap(yaw[i])) > SPIN_AWAY:
            own = abs(RC.wrap(r["yaw"] - yaw[i]))
            if own < r["against"]:
                if r["against"] > RC.LIMITS["facing"] >= own:
                    out.append(int(k[i]))
                r["against"] = own
    return out


def measured(clip, rg, anim, allow=()):
    """rules_check.measure as AnimForge reads a clip -> (m, held). A prop that leaves the hand (clip "air") is judged where it really is
    for the overlaps and the floor; the grip, the strike, the edge and the tool's smoothness come from `held`, the clip with the prop
    kept in its grip (the "air" gate judges the flight itself). m["spin"]: the frames the "spin" allowance judged against the torso."""
    held = AIR.in_hand(clip, anim)
    m = RC.measure(rg, held)
    if held is not anim:
        m["clip"] = overlaps(rg, anim)
        m["floor"] = RC.tool_floor(rg, anim)
    m["spin"] = spin_head(rg, anim, m) if "spin" in allow else []
    return m, held


# ------------------------------------------------------------------------------------------------ overlaps
def turning_in_fist(clip, rg, rows):
    """a caught prop still turning in the fist (clip "air", between "to" and "settle") sweeps through the hand that holds it: those
    overlaps with that hand (R15: and its forearm) leave the rows, anything else it touches stays. Returns the frames"""
    hand = RC.HOLDING.get(rg.get("rig"))
    mine = {hand, "RightLowerArm"} if rg.get("rig") == "R15" else {hand}
    out = []
    for r in rows:
        if "turning" not in AIR.state(clip, r["frame"]).values():
            continue
        drop = [p for p in r["all"] if "pick " in p and mine & set(p.replace("pick ", "").split(" / "))]
        if any(r["all"][p] > LIMITS["penetration"] for p in drop):
            out.append(r["frame"])
        for p in drop:
            del r["all"][p]
        _worst(r)
    return out


def hip_crease(rg, anim, rows):
    """R15: the thigh's top meets the UpperTorso at the hip crease (the LowerTorso between them is only 0.4 studs tall), so the
    hip's near-the-joint zone (rules_check NEAR) applies to UpperTorso / UpperLeg as it does to LowerTorso / UpperLeg"""
    if rg["rig"] != "R15":
        return rows
    k, t = RC.times_of(anim)
    for i, r in enumerate(rows):
        bad = [p for p in r["all"] if "UpperTorso" in p and "UpperLeg" in p]
        if not bad or i >= len(t):
            continue
        W = JC.pose(rg, anim, t[i])
        boxes = RC.part_boxes(rg, W)
        for p in bad:
            leg = "LeftUpperLeg" if "LeftUpperLeg" in p else "RightUpperLeg"
            j = rigs.joint_of(rg, leg)
            res = RC.clipping(rg, boxes, [("UpperTorso", leg, j, RC.NEAR["R15"][j["name"]])], W)
            r["all"][p] = max(res.values(), default=0.0)
        _worst(r)
    return rows


def grip_through(rg):
    """pair labels ("pick Shaft / RightHand") of the prop parts that pass through the grip point (the Handle's origin, inside
    the fist) against the hand holding it"""
    prop = rg.get("prop") or {}
    hand = RC.HOLDING.get(rg.get("rig"))
    out = set()
    for q in prop.get("parts", []):
        if q.get("name") == "Handle" or not hand:
            continue
        M = JC.cf(q.get("cf", [0, 0, 0]))
        p = M[:3, :3].T @ (np.zeros(3) - M[:3, 3])            # the grip point in the part's own axes
        if np.all(np.abs(p) <= np.asarray(q["size"], float) / 2 + 1e-6):
            out.add("pick %s / %s" % (q["name"], hand))
    return out


def allowances(rg, anim, rows, m):
    """The owner's two overlap allowances (2026-12-21), each only where no view (front, side, 3/4, back) sees the seam:
    a two-handed hold's off arm in the torso up to 0.2 studs (rules_check takes those out of its own rows already; a prop in the air
    has its rows measured here), and R15 knee / hip creases up to 0.15. Returns {"hold": [...], "crease": [...], "seen": [...]}
    (frames, pair, depth, views); the allowed overlaps leave the rows."""
    out = {"hold": [{"frame": r["frame"], "pair": r["pair"], "depth": round(r["depth"], 3)} for r in m.get("allow", [])],
           "crease": [], "seen": [{"frame": r["frame"], "pair": r["pair"], "depth": round(r["depth"], 3), "views": r["views"]}
                                  for r in m.get("allow_seen", [])]}
    two = {int(r["frame"]) for r in m.get("hold", []) if r.get("two")}
    k, t = RC.times_of(anim)
    is_crease = lambda lab, d: rg["rig"] == "R15" and CREASE.match(lab) and d <= LIMITS["crease_allow"]
    for i, r in enumerate(rows):
        if i >= len(t):
            break
        cand = [(lab, d) for lab, d in r.get("all", {}).items() if d > LIMITS["penetration"] and (
            is_crease(lab, d) or (int(k[i]) in two and d <= LIMITS["hold_allow"]))]
        if not cand:
            continue
        W = JC.pose(rg, anim, t[i])
        boxes = RC.part_boxes(rg, W)
        hs = RC.hold_state(rg, W) if int(k[i]) in two else None
        for lab, d in cand:
            a, b = lab.split(" / ")
            is_hold = hs is not None and hs.get("allow") and {a, b} == set(hs["allow"])
            if not is_hold and not is_crease(lab, d):
                continue
            seen = RC.seam_seen(boxes, a, b) if a in boxes and b in boxes else ["?"]
            row = {"frame": int(k[i]), "pair": lab, "depth": round(d, 3)}
            if seen:
                out["seen"].append(dict(row, views=seen))
                continue
            out["hold" if is_hold else "crease"].append(row)
            del r["all"][lab]
        _worst(r)
    return out


# ------------------------------------------------------------------------------------------------ feet
def feet_contacts(rg, anim, near=0.03, start=0.0):
    """per foot: contact spans at 60 a second and how far the planted sole corners move within each one. A foot up on an edge or a
    corner that rolls or turns about a corner that holds still does not slide (rules_check, 2026-12-21: heel rolls, spins on the ball
    of the foot): on those steps only the corner it turns about counts. A flat foot is judged corner by corner. start: the frame the
    clip plays on the floor from (rules_check.on_floor_from); before it the feet are in the air, whatever height the clip shows."""
    fps = anim["fps"]
    k, t = RC.times_of(anim, 2)
    keep = k >= start - 1e-6
    k, t = k[keep], t[keep]
    gs = float(anim.get("attributes", {}).get("GroundSpeed") or 0.0) / (2 * fps)
    floor = -rg["rootHeight"]
    soles = [("Left Leg", 1.0), ("Right Leg", 1.0)] if rg["rig"] == "R6" else [("LeftFoot", 0.15), ("RightFoot", 0.15)]
    corners = [(cx, cz) for cx in (-0.5, 0.5) for cz in (-0.5, 0.5)]
    P = {s: [] for s, _ in soles}
    sink, sink_frame = 0.0, None
    for i, x in enumerate(t):
        W = JC.pose(rg, anim, x)
        for part, half in soles:
            M = W[part]
            pts = np.array([(M @ np.array([cx, -half, cz, 1.0]))[:3] for cx, cz in corners])
            pts[:, 2] -= gs * i                       # undo the floor moving back (GroundSpeed, +z): planted = still in the world
            P[part].append(pts)
            lo = floor - pts[:, 1].min()
            if lo > sink:
                sink, sink_frame = float(lo), float(k[i])
    worst = {"slide": 0.0, "part": "", "frames": ""}
    spans = []
    for part, _ in soles if len(t) > 1 else []:
        A = np.array(P[part])                         # [samples, 4, 3]
        down = A[:, :, 1] - floor <= near             # [samples, 4]
        step = np.diff(A[:, :, [0, 2]], axis=0)       # [samples - 1, 4, 2]: how each corner moves over the floor
        both = down[1:] & down[:-1]
        mv = np.where(both, np.linalg.norm(step, axis=2), np.inf)
        still = mv.argmin(axis=1)                     # the corner that moves least: what the foot turns about
        rolls = (both.sum(axis=1) > 0) & (both.sum(axis=1) < 4) & (mv.min(axis=1) <= RC.FEET_SLIDE)
        step[rolls[:, None] & (np.arange(4)[None] != still[:, None])] = 0.0
        path = np.concatenate([np.zeros((1, 4, 2)), np.cumsum(step, axis=0)])
        for c in range(4):
            i = 0
            while i < len(A):
                if not down[i, c]:
                    i += 1
                    continue
                j = i
                while j + 1 < len(A) and down[j + 1, c]:
                    j += 1
                if j > i:
                    d = path[i:j + 1, c, :] - path[i, c, :]
                    s = float(np.max(np.hypot(d[:, 0], d[:, 1])))
                    spans.append((part, float(k[i]), float(k[j]), s))
                    if s > worst["slide"]:
                        worst = {"slide": s, "part": part, "frames": "%g-%g" % (k[i], k[j])}
                i = j + 1
    return {"worst": worst, "spans": spans, "sink": sink, "sink_frame": sink_frame}


# ------------------------------------------------------------------------------------------------ pops
def _limb(joint):
    """which limb a joint belongs to: "Left leg", "Right arm", "" for the neck, the waist and the root"""
    side = "Left" if joint.startswith("Left") else "Right" if joint.startswith("Right") else ""
    return side and "%s %s" % (side, "leg" if LEG_JOINT.search(joint) else "arm")


def pops(rg, anim, hits=(), contacts=(), loop=False):
    """(pops, spared): the frames where one limb jumps by itself, a flipped elbow or a bad fit: a joint turns over LIMITS["pop"]
    degrees in one frame and POP_RATIO times its neighbours' turn. Spared, with the reason:
      - within 2 frames of a Hit / Release; a leg within 2 frames of a foot contact or a landing (impacts)
      - a one-shot's first 0.1 s (Roblox fades the clip in over it)
      - the whole body goes: the torso travels POP_BODY[0] studs or turns POP_BODY[1] degrees in that frame (a strike's first frame)
      - both legs at once (a push-off, a touchdown)
    Over POP_MAX in one frame only a Hit excuses. Measured on the clips the owner had approved by 2026-12-22 (every jump in them is one of
    these) against the packs' old per-frame fits (one limb 60-170 degrees while the torso stands still)."""
    fps = anim["fps"]
    n = int(round(anim["length"] * fps))
    turn = {}
    for j in rg["joints"]:
        if JC.kind(j) != "root":
            Rs = [JC.at(anim, j["part1"], f / fps)[:3, :3] for f in range(n + 1)]
            turn[j["name"]] = np.array([rigs.angle_deg(Rs[i], Rs[i + 1]) for i in range(n)])
    gap = lambda i, c: min(abs(i - c), n - abs(i - c)) if loop else abs(i - c)
    torso = rigs.TORSO[rg["rig"]]
    bad, spared = [], []
    for name, sp in turn.items():
        limb = _limb(name)
        for i in range(1, n - 1):
            nb = (sp[i - 1] + sp[i + 1]) / 2
            if sp[i] <= LIMITS["pop"] or sp[i] <= POP_RATIO * max(nb, 1.0) or any(gap(i, h) <= 2 for h in hits):
                continue
            row = {"frame": i, "joint": name, "deg": round(float(sp[i]), 1)}
            why = ""
            if sp[i] <= POP_MAX:
                if limb.endswith("leg") and any(gap(i, c) <= 2 for c in contacts):
                    why = "a foot contact"
                elif not loop and i < FADE_IN * fps:
                    why = "the fade-in"
                else:
                    A, B = JC.pose(rg, anim, i / fps)[torso], JC.pose(rg, anim, (i + 1) / fps)[torso]
                    other = [float(s[i]) for k, s in turn.items() if limb.endswith("leg") and _limb(k).endswith("leg") and _limb(k) != limb]
                    if float(np.linalg.norm(B[:3, 3] - A[:3, 3])) >= POP_BODY[0] or rigs.angle_deg(A[:3, :3], B[:3, :3]) >= POP_BODY[1]:
                        why = "the whole body goes with it"
                    elif max(other, default=0.0) >= POP_LEGS:
                        why = "both legs at once"
            (spared if why else bad).append(dict(row, why=why) if why else row)
    return bad, spared


# ------------------------------------------------------------------------------------------------ tools
def hold_check(clip, rig, spans, step=0.25):
    """a two-handed grip: the holding hand's grip point against the shaft segment (butt to head) every `step` frames of each held
    stretch [side, from, to] -> worst gap, its frame and side, the frames over the grip limit"""
    rg = C.checked_rig(clip, rig)
    tool = (rg.get("prop") or {}).get("tool") or {}
    part = tool.get("part", "Handle")
    hand = {"R6": {"L": "Left Arm", "R": "Right Arm"}, "R15": {"L": "LeftHand", "R": "RightHand"}}[rig]
    gpt = np.array([0.0, -1.0, 0.0, 1.0]) if rig == "R6" else np.array([0.0, -0.15, 0.0, 1.0])
    s_loc = np.asarray(tool.get("line") or tool.get("shaft", [0.0, 0.0, -1.0]), float)
    butt = float(np.dot(np.asarray(tool.get("butt", -s_loc), float), -s_loc))      # studs behind the grip
    head = float(np.dot(np.asarray(tool.get("head", s_loc), float), s_loc))        # studs ahead of it
    tr = C.Track(clip, rig)
    worst = {"gap": 0.0, "at": 0, "side": spans[0][0], "over": []}
    for side, f0, f1 in spans:
        for f in np.arange(f0, f1 + 1e-6, step):
            W = rigs.fk(rg, {p: tr.transform(p, f) for p in tr.parts})
            H = W[part]
            s = H[:3, :3] @ s_loc
            v = (W[hand[side]] @ gpt)[:3] - H[:3, 3]
            t = float(np.clip(v @ s, -butt, head))
            gap = float(np.linalg.norm(v - t * s))
            if gap > LIMITS["grip"]:
                worst["over"].append(int(round(f)))
            if gap > worst["gap"]:
                worst.update(gap=round(gap, 3), at=round(float(f), 2), side=side)
    worst["over"] = sorted(set(worst["over"]))
    return worst


def edge_side(rg, anim):
    """for a tool with an "edge" (the cutting edge's outward normal in the tool part's space): which side of the blade leads while it
    sweeps, the edge or its back. An AI review found the back of the blade leading while every gate
    passed. A frame where the tool moves mostly along its shaft (a thrust, point first) is not a sweep and is not judged."""
    prop = rg.get("prop") or {}
    tool = dict(RC.TOOL_DEFAULT, **(prop.get("tool") or {}))
    if not tool.get("edge") or not tool.get("cuts", True):
        return None
    k, t = RC.times_of(anim)
    H, B, T, E = [], [], [], []
    for x in t:
        W = JC.pose(rg, anim, x)
        if tool["part"] not in W:
            return None
        M = W[tool["part"]]
        at = lambda v: (M @ np.r_[np.asarray(v, float), 1.0])[:3]
        H.append(at(tool["head"]))
        B.append(at(tool["butt"]))
        T.append(np.mean([at(v) for v in tool["tips"].values()], axis=0) if tool["tips"] else H[-1])
        E.append(M[:3, :3] @ np.asarray(tool["edge"], float))
    H, B = np.asarray(H), np.asarray(B)
    v = np.diff((np.asarray(T) + H) / 2, axis=0)                              # the blade: between its head and its tips
    sp = np.linalg.norm(v, axis=1)
    top = float(sp.max()) if len(sp) else 0.0
    tip = max(tool["tips"].values(), key=lambda q: np.linalg.norm(np.asarray(q, float) - np.asarray(tool["butt"], float))) \
        if tool["tips"] else tool["head"]
    p_loc = np.asarray(tip, float) - np.asarray(tool["butt"], float)
    p_loc /= np.linalg.norm(p_loc)
    stabs = abs(float(p_loc @ np.asarray(tool["edge"], float))) < 0.5         # a sword's edge is across its point: it can thrust
    rows = []
    for i in range(len(v)):
        if top < 1e-6 or sp[i] < 0.5 * top:                                   # the strike: over half the top speed
            continue
        u = v[i] / sp[i]
        if stabs:
            R = H[i + 1] - B[i + 1]
            if float(u @ (R / np.linalg.norm(R))) > 0.8:                      # point first: a thrust, not a sweep
                continue
        e = (E[i] + E[i + 1]) / 2
        rows.append((int(k[i]), float(np.degrees(np.arccos(np.clip(u @ (e / np.linalg.norm(e)), -1, 1))))))
    if not rows:
        return None
    angs = sorted(a for _, a in rows)
    return {"median": round(angs[len(angs) // 2], 1), "worst": round(angs[-1], 1), "n": len(rows),
            "back": [f for f, a in rows if a > LIMITS["edge_side"]]}


# ------------------------------------------------------------------------------------------------ the bake
def bake_check(clip, rig, baked_anim):
    """a baked KeyframeSequence (joint_check form) against the clip's curves: worst part position / rotation error"""
    rg = C.checked_rig(clip, rig)
    tr = C.Track(clip, rig)
    fps = float(clip["fps"])
    n = C.meta(clip, rig)["frames"]
    worst_p, worst_r, at = 0.0, 0.0, None
    for i in range(int(n * 4) + 1):               # every quarter frame: Studio goes straight between keyframes
        fr = i / 4.0
        A = rigs.fk(rg, tr.pose(fr))
        B = JC.pose(rg, baked_anim, fr / fps)
        for part in A:
            if part not in B or part == rigs.ROOT_PART:
                continue
            dp = float(np.linalg.norm(A[part][:3, 3] - B[part][:3, 3]))
            dr = rigs.angle_deg(A[part][:3, :3], B[part][:3, :3])
            if dp > worst_p:
                worst_p, at = dp, (fr, part)
            worst_r = max(worst_r, dr)
    return {"pos": round(worst_p, 4), "rot": round(worst_r, 3), "at": at,
            "ok": worst_p <= LIMITS["bake_pos"] and worst_r <= LIMITS["bake_rot"]}
