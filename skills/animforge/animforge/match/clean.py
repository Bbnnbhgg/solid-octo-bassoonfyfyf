"""The matched poses made clean, by the recipe that people followed by hand (docs/CLEANUP.md): feet planted, the turn shared by body and chest, a still hold at the
top of the wind-up, a key where the chest leads, the weight forward at the hit, the end like the start, bent elbows and knees for R15. What the video shows stays:
which way every arm, the head and a leg in the air point, and when.

    clean(spec, feet)      spec: Jobs\\<id>\\spec.json (raw matched keys) -> the same spec with clean keys
                           feet: {"21": {"R": "up"}} what the readers saw: floor (default), up, moved (stands somewhere new from here on)
"""
import copy

import numpy as np

from ..keypose import kit

ON = .12                # how far the arm is on its way down when the chest leads
HIPS = True             # a kick: the hips' way as the video has it, not by rule
KNEE = 65                # R15: a kicking leg on its way up and down
HIGH = (.965, .998)      # R15: how straight an arm is that points forward or up, before and after the hit (the video's arms have no elbow)
ELBOW = 1.               # R15: how much of the chest's turn the elbow of an empty hand follows
CROUCH = -.14           # R15: ... and while it is in the air
LAND = -.12              # R15: how low the hips are when a kicking leg stands again
LEAN = .2               # how much of the bend is done by then: the rest lands with the hit
SAME = 5.0               # degrees: two key poses closer than this are the same pose
SOLE = {"R6": ("Right Leg", "Left Leg")}


def vec(az, el):
    a, e = np.radians([az, el])
    return np.array([np.sin(a) * np.cos(e), np.sin(e), -np.cos(a) * np.cos(e)])


def azel(v):
    v = v / max(np.linalg.norm(v), 1e-9)
    return [round(float(np.degrees(np.arctan2(v[0], -v[2]))), 1), round(float(np.degrees(np.arcsin(np.clip(v[1], -1, 1)))), 1)]


def between(a, b, t):
    """the direction (az, el) t of the way from a to b"""
    p, q = vec(*a), vec(*b)
    w = np.arccos(np.clip(p @ q, -1, 1))
    if w < 1e-3 or w > np.radians(175):
        return list(a)
    return azel((np.sin((1 - t) * w) * p + np.sin(t * w) * q) / np.sin(w))


def way(a, b, seen, t):
    """an arm t of the way from the top of the wind-up (a) to the hit (b): back the way it came (`seen`: the pose before the top) when that is high and
    outside, because the short way often goes through the chest"""
    if seen is not None and seen["dir"][1] > 10 and vec(*seen["dir"])[0] > .1:
        return {n: between(seen[n], b[n], ON) for n in ("dir", "front")}
    return {n: between(a[n], b[n], t) for n in ("dir", "front")}


def outside(d, turned, least=.14):
    """an arm that hangs or swings back stays a little outside the body. turned: how far the chest is turned away from this arm's side (degrees)"""
    v = vec(d[0] + turned, d[1])                                                        # as the chest sees it
    if v[1] >= .2 or v[0] >= least:
        return [round(float(x), 1) for x in d]
    a, e = azel(np.array([least, v[1], v[2]]))
    return [round((a - turned + 180) % 360 - 180, 1), e]


def apart(p, q):
    """degrees: the largest difference between two raw poses, legs aside"""
    ang = lambda a, b: float(np.degrees(np.arccos(np.clip(vec(*a) @ vec(*b), -1, 1))))
    d = [abs(x - y) for n in ("body", "head") for x, y in zip(p[n], q[n])]
    return max(d + [ang(p["arms"][s]["dir"], q["arms"][s]["dir"]) for s in "RL"])


def soles(pose):
    """{side: (x, z, height over the lower one, yaw)} of an R6 figure's soles in this raw pose"""
    P = kit.poser("R6")
    W, out = P.world(P.solve(pose)), {}
    for s, n in zip("RL", SOLE["R6"]):
        M = W[n]
        c = M[:3, 3] - M[:3, 1] * (float(P.rg["parts"][n]["size"][1]) / 2)
        f = -M[:3, 2]
        out[s] = [float(c[0]), float(c[2]), float(c[1]), float(np.degrees(np.arctan2(f[0], -f[2])))]
    low = min(v[2] for v in out.values())
    return {s: (v[0], v[1], v[2] - low, v[3]) for s, v in out.items()}


def aim15(p6, p15, s, knee):
    """{swing, out} for R15's leg s, so that hip to sole points where R6's leg points: R15's pelvis carries only half of the turn (the chest has the rest), and the
    two angles are measured from the pelvis. p6, p15: whole poses with a free leg s"""
    A, B, n = kit.poser("R6"), kit.poser("R15"), "Right" if s == "R" else "Left"
    want = -A.world(A.solve(p6))["%s Leg" % n][:3, 1]

    def at(x):
        q = dict(p15, legs=dict(p15.get("legs") or {}, **{s: {"swing": x[0], "out": x[1], "knee": knee, "ankle": 10}}))
        W = B.world(B.solve(q))
        up, foot = W[n + "UpperLeg"], W[n + "Foot"]
        v = foot[:3, 3] - up[:3, 3] - up[:3, 1] * (float(B.rg["parts"][n + "UpperLeg"]["size"][1]) / 2)
        return v / np.linalg.norm(v)
    x = np.array([p6["legs"][s]["swing"], p6["legs"][s]["out"]], float)
    for _ in range(6):
        e = want - at(x)
        G = np.stack([(at(x + d) - at(x)) / 2 for d in np.eye(2) * 2], 1)
        x = x + np.clip(np.linalg.lstsq(G, e, rcond=None)[0], -25, 25)
    return {"swing": round(float(np.clip(x[0], -60, 100)), 1), "out": round(float(np.clip(x[1], -30, 60)), 1)}


def stance(at, side):
    """where a foot stands: as in the video, but never legs crossed or wider than a stiff leg reaches"""
    sg = 1 if side == "R" else -1
    return [round(sg * float(np.clip(sg * at[0], .55, .9)), 2), round(float(np.clip(at[1], -.6, .6)), 2)]


def _half(v, share):
    r = lambda x: round(float(x) * 2) / 2
    return [r(v[0] * share), r(v[1] * share), r(v[2] * share)]


def _pose(raw, y, z, kind):
    """one raw pose -> clean: the torso's turn shared, hips by rule, arms as in the video (their directions are the map's, so they stay)"""
    b = raw["body"]
    one = _half(b, .5)
    return {"hips": [0, y, z], "body": one, "chest": [round(2 * (x - o)) / 2 for x, o in zip(b, one)], "head": [round(2 * float(np.clip(v, -35, 35))) / 2 for v in raw["head"]],
            "arms": {s: {"dir": outside(raw["arms"][s]["dir"], -b[0] if s == "R" else b[0]), "front": [round(float(x), 1) for x in raw["arms"][s]["front"]]} for s in "RL"}, "feet": {}, "free_root": "y"}


def _r15(p, phase, side, prop, back, y, z):
    """what R15 does better with its elbows, wrists, knees and toes (docs/CLEANUP.md, "R15 on top of that")"""
    out = {"hips": [0, y, z], "arms": {}}
    for s in "RL":
        el, main = p["arms"][s]["dir"][1], prop and s == side
        a = {"ext": .95 if main else {"mid": .88, "hit": .94, "after": .915}.get(phase, .94 if el > -40 else .92) if el < -25 else HIGH[phase in ("hit", "after")]}
        if main and phase in ("hit", "after"):
            a.update(ext=.99, elbow=[165, -45], wrist=[-2 if phase == "after" else 0, 0])
        elif main:
            a.update(wrist=[{"windup": 12, "mid": 0}.get(phase, -3), 0])
            if el < -20:
                a["elbow"] = [140, -20]
        else:
            a["elbow"] = [150, -30] if el < -40 or abs(p["arms"][s]["dir"][0]) > 90 else [120, -50]
            if phase in ("hit", "after"):
                a["wrist"] = [10, 0]
            turn = -(p["body"][0] + p["chest"][0]) if s == "R" else p["body"][0] + p["chest"][0]
            if el >= -25 and abs(turn) > 20:
                a["elbow"] = [round(a["elbow"][0] + ELBOW * abs(turn)), a["elbow"][1]]
            d = p["arms"][s]["dir"]
            if abs((d[0] + turn + 180) % 360 - 180) > 100 and -62 < d[1] < -25:           # thrown back: R15's bent arm hangs lower, else it cuts into the back
                a["dir"] = [outside([d[0], -68.0], turn, .2)[0], -68.0]
        out["arms"][s] = a
    if back and phase in ("mid", "hit", "after"):
        out["feet"] = {back: {"lock": True, "on": "toe", "pitch": {"mid": -8, "hit": -17}.get(phase, -18)}}
    return out


def clean(spec, feet=None, side="R"):
    spec, feet = copy.deepcopy(spec), feet or {}
    raw = [k for k in spec["keys"] if "pose" in k and "arms" in k["pose"]]
    if not raw:
        return spec
    kind = spec.get("type")
    fight = kind in ("combat", "tool")
    tag = lambda t: next((k["f"] for k in raw if t in (k.get("tags") or [])), None)
    w, h, end = tag("windup") if fight else None, tag("hit") if fight else None, float(spec["frames"])
    S = {k["f"]: soles(k["pose"]) for k in raw}

    def state(f, s):
        said = (feet.get("%g" % f) or {}).get(s)
        if said:
            return said
        leg = next(k for k in raw if k["f"] == f)["pose"]["legs"][s]
        return "up" if S[f][s][2] > .45 or abs(leg["swing"]) > 38 or leg["out"] > 30 else "floor"
    air, fs = {f: [s for s in "RL" if state(f, s) == "up"] for f in S}, sorted(S)
    for a, f, b in zip(fs, fs[1:], fs[2:]):                                              # "up" on one frame alone, the sole close to the floor: it stands
        air[f] = [s for s in air[f] if s in air[a] or s in air[b] or S[f][s][2] > .3]
    first, kick = raw[0], h is not None and bool(air[h])
    at = {s: stance(S[first["f"]][s], s) for s in "RL"}
    back = None if kick or not fight else ("R" if at["R"][1] >= at["L"][1] else "L")
    if back and at[back][1] - at["L" if back == "R" else "R"][1] < .3:                  # side by side: a small step, so that the weight can go forward
        for s in "RL":
            at[s][1] = .2 if s == back else -.2
    out, r15, last = [], {}, {"R": at["R"], "L": at["L"]}

    def phase(f):
        return "still" if not fight or h is None else "hit" if f == h else "after" if f > h and f < end - 1 else "windup" if w is not None and w - 4 <= f <= w else "mid" if w is not None and w < f < h else "still"
    where = {"still": (-.1, 0, -.1, 0), "windup": (-.12, .12, -.1, .12), "mid": (-.22, 0, -.17, -.1), "hit": (-.24, -.5, -.2, -.55), "after": (-.25, -.54, -.21, -.57)}

    def add(f, p, name, tags, raw_pose=None, like=None):
        ph = phase(f)
        lift = air.get(f) or []
        y, z, y15, z15 = where[ph]
        if kick and ph in ("mid", "hit", "after"):
            y, z, y15, z15 = -.06, -.25, CROUCH if lift else LAND, -.25
        if HIPS and kick and raw_pose is not None and "hips" in raw_pose:             # where the video's weight is
            x, z = (float(np.clip(raw_pose["hips"][i], -m, m)) for i, m in ((0, .3), (2, .8)))
            z15, z = round(z + (z15 - z if back and ph in ("hit", "after") else 0), 2), round(z, 2)
        else:
            x = None
        if len(lift) == 2:                                                             # a jump: as high as in the video
            y = y15 = round(float(raw_pose["hips"][1]), 2)
        q = _pose(p, y, z, kind)
        for s in "RL":
            if not (spec.get("prop") and s == side):                                    # an empty hand: how it is rolled only twists the shoulder
                q["arms"][s].pop("front")
        if len(lift) == 1:
            q["hips"][0] = -.2 if lift[0] == "R" else .2
        if x is not None:
            q["hips"][0] = round(x, 2)
        extra = _r15(q, ph, side, spec.get("prop"), back, y15, z15)
        extra["hips"][0] = q["hips"][0]
        for s in "RL":
            if s in lift:
                g = (raw_pose or p)["legs"][s]
                q.setdefault("legs", {})[s] = {"swing": round(float(np.clip(g["swing"], -60, 95))), "out": round(float(np.clip(g["out"], 3, 45))), "knee": 8, "ankle": 10}
                last[s] = None
                extra.get("feet", {}).pop(s, None)
                continue
            if last[s] is None or f in S and state(f, s) == "moved":
                last[s] = stance(S[f][s], s) if f in S and state(f, s) == "moved" else at[s]
                q["feet"][s] = {"at": list(last[s]), "yaw": 0}
            elif out:
                q["feet"][s] = {"lock": True}
            else:
                q["feet"][s] = {"at": list(last[s]), "yaw": 0}
        if back in q["feet"] and ph in ("hit", "after") and q["feet"][back].get("lock"):
            q["feet"][back].update(on="toe", pitch=-4)
        for s in lift:
            free = lambda c: {k: v for k, v in c.items() if k not in ("feet", "free_root")}
            legs = {z: q.get("legs", {}).get(z) or {"swing": 0, "out": 4, "knee": 8, "ankle": 0} for z in "RL"}
            knee = KNEE if kick and ph in ("mid", "after") and legs[s]["swing"] < 66 else 8        # on its way up and down, near the floor, a knee bends
            extra.setdefault("legs", {})[s] = dict(aim15(dict(free(q), legs=legs), dict(free(q), legs=legs), s, knee), knee=knee)
        k = {"f": f, "name": name, "tags": tags, "pose": q}
        out.append(k)
        r15["%g" % f] = {k: v for k, v in extra.items() if v}
        return k

    keep, prev = [], None
    for k in raw:                                                                       # a pose that did not change is one pose
        keep.append((k, prev if prev is not None and k["f"] not in (w, h) and prev["f"] not in (h,) and apart(k["pose"], prev["pose"]) < SAME else None))
        prev = k if keep[-1][1] is None else prev
    before = None
    for k, same in keep:
        f, p, name = k["f"], k["pose"], k.get("name") or "key"
        locks = lambda: {"feet": {s: {"lock": True} for s in "RL" if s not in (air.get(f) or [])}}
        if h is not None and f == h and w is not None and not any(w < q["f"] < h for q in raw) and h - w >= 3:     # the chest goes first, the arms follow
            a = next(q for q in raw if q["f"] == w)["pose"]
            m = copy.deepcopy(a)
            for n in ("body", "head"):
                m[n] = [x + t * (y - x) for x, y, t in zip(a[n], p[n], (.6, LEAN, .6))]
            seen = next((q["pose"] for q in reversed(raw) if q["f"] < w and q["f"] > first["f"]), None)
            for s in "RL":
                m["arms"][s] = way(a["arms"][s], p["arms"][s], seen["arms"][s] if seen else None, .4)
            if kick:
                air[round((w + h) / 2)] = list(air[h])
                for s in air[h]:
                    m["legs"][s] = dict(p["legs"][s], swing=p["legs"][s]["swing"] * .6)
            add(round((w + h) / 2), m, "the chest leads", ["key"], m)
        if same is not None and not (air.get(f) or air.get(same["f"])):
            out.append({"f": f, "name": name + ", held", "tags": ["key", "hold"], "like": "f:%g" % same["f"], "pose": locks()})
        elif f == end and before is not None and apart(p, first["pose"]) < 14 and not air.get(f):
            q = {s: {"lock": True} if last[s] == at[s] else {"at": list(at[s]), "yaw": 0} for s in "RL"}
            out.append({"f": f, "name": "ready again", "tags": ["key"], "like": "f:%g" % first["f"], "pose": {"feet": q}})
        elif f == w and before is not None and w - before >= 5:                         # the top: three frames exactly still
            add(w - 3, p, "top of the wind-up", ["key", "hold"], p)
            out.append({"f": w, "name": "top held", "tags": ["windup", "hold"], "like": "f:%g" % (w - 3), "pose": locks()})
        else:
            add(f, p, name, list(k.get("tags") or ["key"]) + (["hold"] if f == w else []), p)
        before = f
    rest = [k for k in out if h is not None and k["f"] > h]                              # the way back is one ease: a pose it passes by itself is no key
    if fight and len(rest) > 2 and out[-1].get("like") == "f:%g" % first["f"]:
        a, m, z = (next((q["pose"] for q in raw if q["f"] == k["f"]), None) for k in (rest[-3], rest[-2], rest[-1]))
        t = (rest[-2]["f"] - rest[-3]["f"]) / (rest[-1]["f"] - rest[-3]["f"])
        if a and m and z and not air.get(rest[-2]["f"]) and not air.get(rest[-3]["f"]):
            mid = {n: [x + t * (y - x) for x, y in zip(a[n], z[n])] for n in ("body", "head")}
            mid["arms"] = {s: {"dir": between(a["arms"][s]["dir"], z["arms"][s]["dir"], t)} for s in "RL"}
            if apart(mid, m) < 35:
                out.remove(rest[-2])
                r15.pop("%g" % rest[-2]["f"], None)
    if end - out[-1]["f"] >= 1:
        out.append({"f": end, "name": "end", "tags": ["key"], "like": "f:%g" % out[-1]["f"], "pose": {"feet": {s: {"lock": True} for s in "RL"}}})
    spec.update(keys=out, rig={"R15": {"keys": r15}}, style="realistic")
    if any(air.values()):
        spec["swing_legs"] = "posed"
    return spec
