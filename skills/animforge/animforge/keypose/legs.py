"""R15 legs driven like an IK rig: the animator keys the feet, the legs follow.

Between key poses the feet move along smooth curves in space (the same eased curves the joints use), not along the joints' own
curves: a swing foot then travels a clean arc through its key targets and never dips into the floor, and a planted foot rolls
around its heel or toe while the floor carries it back. Every half frame both legs are solved again (two-bone IK, knee toward the
foot's front), so hip, knee and ankle turn smoothly together. R6 legs are rigid and keep animate.lock_feet.
"""
import math

import numpy as np

from ..core import clip as C, rigs as RG
from . import kit

SOLE = (0.0, -0.15, 0.0)


def _locked_span(keys, i, side):
    """the foot `side` is planted from key i to key i+1 (the later key locks it and knows its pivot)"""
    f1 = (keys[i + 1]["pose"].get("feet") or {}).get(side)
    return f1 if (f1 and f1.get("lock") and "_pivot" in f1) else None


def _foot_value(keys, j, side, name):
    f = (keys[j]["pose"].get("feet") or {}).get(side) if 0 <= j < len(keys) else None
    return None if not f or name not in f else float(f[name])


def _roll_slope(keys, i, side, name):
    """d(pitch or yaw)/d(frame) of a foot at key i through its neighbours' values (monotone cubic, like the joint curves): a foot
    rolling heel -> flat -> toe over several keys keeps rolling through each key instead of stopping at it (a stop there stalls
    the knee for a frame: a wobble)"""
    n = len(keys)
    loop = n > 2 and keys[-1].get("wrap")             # the last key is the cycle's end (the first key again)
    jl, jr, sl, sr = i - 1, i + 1, 0.0, 0.0
    if loop and i == 0:
        jl, sl = n - 2, keys[-1]["f"]                 # before the first key: the cycle's last real key, a cycle earlier
    if loop and i == n - 1:
        jr, sr = 1, keys[-1]["f"]                     # after the end: the second key, a cycle later
    v = [_foot_value(keys, j, side, name) for j in (jl, i, jr)]
    if None in v or jr >= n:
        return 0.0
    hl, hr = keys[i]["f"] - (keys[jl]["f"] - sl), (keys[jr]["f"] + sr) - keys[i]["f"]
    if hl <= 0 or hr <= 0:
        return 0.0
    dl, dr = (v[1] - v[0]) / hl, (v[2] - v[1]) / hr
    if dl * dr <= 0:
        return 0.0
    w1, w2 = 2 * hr + hl, hr + 2 * hl
    return (w1 + w2) / (w1 / dl + w2 / dr)


def _planted_foot(keys, i, side, fr, gs, fps):
    """the foot target of a planted foot at frame fr inside the span key i -> i+1 (pivot carried back by the floor)"""
    k0, k1 = keys[i], keys[i + 1]
    f1 = k1["pose"]["feet"][side]
    w = np.array(f1["_pivot_at0"]) + np.array([0.0, gs * (fr - f1["_f0"]) / fps])
    h = k1["f"] - k0["f"]
    u = (fr - k0["f"]) / h
    f0 = (k0["pose"].get("feet") or {}).get(side, {})

    def roll(name):
        a, b = f0.get(name, 0.0), f1.get(name, 0.0)
        s0, s1 = _roll_slope(keys, i, side, name) * h, _roll_slope(keys, i + 1, side, name) * h
        return float(a + s0 * (u - 2 * u ** 2 + u ** 3) + (b - a) * (3 * u ** 2 - 2 * u ** 3) + s1 * (u ** 3 - u ** 2))
    return {"at": w.tolist(), "on": f1["_pivot"], "y": f1.get("y", 0.0), "yaw": roll("yaw"), "pitch": roll("pitch"), "roll": roll("roll")}


def key_foot(P, k, side):
    """the foot a key asks for: its foot target placed exactly when it has one, else where its solved legs put it"""
    f = (k["pose"].get("feet") or {}).get(side)
    if f and ("at" in f or f.get("lock")):
        return _foot_matrix(P, side, f)
    return P.world(k["T"])[RG.FOOT["R15"][side]]


def foot_track(P, keys, frames, loop):
    """the feet of every key pose as curves (position + turn of each foot, in HumanoidRootPart space)"""
    ks = []
    for k in keys:
        ks.append({"f": k["f"], "interp": "hermite", "tags": [t for t in k.get("tags", []) if t in ("hold", "sharp_in", "sharp_out")],
                   "pose": {s: C.pose_entry(key_foot(P, k, s)) for s in "LR"}})
    clip = {"id": "feet", "fps": 30.0, "frames": frames, "loop": loop, "rigs": {"feet": {"keys": ks}}}
    return C.Track(clip, "feet")


def _planted_at_key(k, side):
    f = (k["pose"].get("feet") or {}).get(side)
    return f if (f and f.get("lock") and "at" in f) else None


def _stood(P, k):
    """key k's pose with its standing legs solved as the frames between the keys solve them (one knee, not two that differ a little)"""
    W, world = P.world(k["T"]), {}
    for s, f in (k["pose"].get("feet") or {}).items():
        if "at" in f and s not in (k["pose"].get("legs") or {}):
            world.update(leg_ik(P, W, s, _foot_matrix(P, s, f)))
    if not world:
        return k["T"]
    all_ = {p: W[p][:3, :3] for p, j in P.J.items() if not j.get("prop")}
    all_.update(world)
    T, _ = P.transforms(all_, W[P.torso][:3, 3].copy())
    return dict(k["T"], **{p: T[p] for p in world})


def ik_legs(P, keys, frames, loop, gs, fps, step=0.5, log=None, knee=15.0, swing="feet"):
    """keys (each with its solved pose "T") -> the same keys and a pose every `step` frames, all with both legs solved exactly
    to their feet: planted feet on their pivots, the others on their curves. swing="joints": a foot that has just pushed off (it
    was planted at the span's first key) follows its joint curves up to the next key instead (hip, knee and ankle turn evenly: a
    run's heel kick after toe-off would otherwise snap the knee, since near a straight leg the knee angle changes very fast with
    the hip-to-foot distance); it is lifted only if it would touch the floor (CLEAR). Feet coming down keep their curves. swing="posed": the joint curves
    wherever a key poses the leg itself (`legs`: kicks, knees), planted feet as ever."""
    if P.rig != "R15":
        raise ValueError("ik_legs is for R15")
    if swing == "posed":                                   # the joint curves leave a planted foot from the very pose it is planted in
        keys = [dict(k, T=_stood(P, k)) for k in keys]
    entries = [{"f": k["f"], "interp": k.get("interp", "hermite"), "tags": k["tags"], "pose": {p: C.pose_entry(T) for p, T in k["T"].items()}}
               for k in keys]
    body = C.Track({"id": "body", "fps": fps, "frames": frames, "loop": loop, "rigs": {"R15": {"keys": entries}}}, "R15")
    feet = foot_track(P, keys, frames, loop)
    todo = []                                              # (frame, span index, key or None)
    for i, k in enumerate(keys):
        todo.append((k["f"], i, k))
        if i + 1 < len(keys):
            fr = math.floor(k["f"] / step) * step + step
            while fr < keys[i + 1]["f"] - 1e-6:
                if fr - k["f"] >= 0.2 and keys[i + 1]["f"] - fr >= 0.2:
                    todo.append((fr, i, None))
                fr += step
    frames_ = []
    for fr, i, key in todo:
        T = key["T"] if key is not None else body.pose(fr)
        W = P.world(T)
        if key is not None:
            planted = {s: dict(_planted_at_key(key, s)) for s in "LR" if _planted_at_key(key, s)}
        else:
            planted = {s: _planted_foot(keys, i, s, fr, gs, fps) for s in "LR" if _locked_span(keys, i, s)}
        lift = {s for s in "LR" if key is None and s not in planted and _pushed_off(keys, i, s)}
        if swing == "posed":                               # a kick: from and to every key that poses the leg itself ("legs")
            near = (key,) if key is not None else (keys[i], keys[min(i + 1, len(keys) - 1)])      # the key itself too, else its knee bends for one frame
            lift = {s for s in "LR" if s not in planted and any(s in (k["pose"].get("legs") or {}) for k in near)}
        frames_.append({"f": fr, "T": T, "W": W, "planted": planted, "key": key, "lift": lift if swing in ("joints", "posed") else set()})
    # the hips ride on the supporting leg (it keeps a small knee bend, so the body vaults over it like a real step)
    lift = auto_hips(P, frames_, loop, knee) if knee else np.zeros(len(frames_))
    for fd, dy in zip(frames_, lift):
        fd["W"] = {p: M.copy() for p, M in fd["W"].items()}
        for M in fd["W"].values():
            M[1, 3] += dy
    # a planted leg that cannot reach its foot rolls the foot onto its toe (the heel lifts), smoothly over time
    for s in "LR":
        extra = np.array([toe_roll_needed(P, fd["W"], s, fd["planted"][s]) if s in fd["planted"] else 0.0 for fd in frames_])
        if extra.any():
            ex = _smooth_max(extra, loop=loop)
            for fd, e in zip(frames_, ex):
                if s in fd["planted"] and e > 0.05:
                    fd["planted"][s] = roll_on_toe(fd["planted"][s], e)
    # where a leg still cannot reach a foot on (or about to touch) the floor, the hips sink just enough, smoothly
    need = []
    for fd in frames_:
        n = [hips_drop_needed(P, fd["W"], s, fd["planted"][s]) for s in fd["planted"]]
        for s in "LR":
            if s not in fd["planted"] and s not in fd["lift"]:
                M = feet.transform(s, fd["f"])
                if M[1, 3] - RG.FLOOR < 0.35:
                    n.append(hips_drop_needed(P, fd["W"], s, None, M))
        need.append(max(n or [0.0]))
    need = np.array(need)
    drop = _smooth_max(need, reach=2, sigma=1.5, loop=loop) if need.any() else need      # below the lifted hips (W has the lift)
    out = []
    for fd, dy, up in zip(frames_, drop, lift):
        fr, T, W, planted = fd["f"], fd["T"], fd["W"], fd["planted"]
        world = {p: W[p][:3, :3] for p, j in P.J.items() if not j.get("prop")}
        root_pos = W[P.torso][:3, 3].copy()
        root_pos[1] -= dy
        _, W2 = P.transforms(world, root_pos)
        for s in "LR":
            if s in planted:
                M = _foot_matrix(P, s, planted[s])          # planted: on its pivot
            elif s in fd["lift"]:
                M = _off_floor(W2[RG.FOOT["R15"][s]])       # free, between keys: its joint curves (lifted only off the floor)
                if M is None:
                    continue
            else:
                M = _with_hips(feet.transform(s, fr), dy - up)   # free: its curve, carried with the hips when off the floor
            world.update(leg_ik(P, W2, s, M, soft=s not in planted and s not in fd["lift"]))   # joint-curve feet are reachable as they are
        T2, _ = P.transforms(world, root_pos)
        for p, Tp in T.items():
            if P.J.get(p, {}).get("prop"):
                T2[p] = Tp
        if fd["key"] is not None:
            k = dict(fd["key"])
            k["T"] = T2
            out.append(k)
        else:
            out.append({"f": fr, "pose": {}, "tags": ["ik"], "interp": "hermite", "T": T2})
    if loop and out and out[-1].get("wrap"):
        out[-1]["T"] = {p: Tm.copy() for p, Tm in out[0]["T"].items()}
    if log:
        log("legs: %d poses solved with the feet on their curves" % len(out))
    return sorted(out, key=lambda k: k["f"])


CLEAR = 0.05           # a swing foot that follows its joint curves stays at least this far over the floor (0.03 counts as planted)


def _pushed_off(keys, i, side):
    """the foot was planted at key i (locked there, or the span before it kept it planted) and is free in the span i -> i+1"""
    f = (keys[i]["pose"].get("feet") or {}).get(side) or {}
    return bool(f.get("lock")) or (i > 0 and _locked_span(keys, i - 1, side) is not None)
_CORNERS = np.array([[x, -0.15, z, 1.0] for x in (-0.5, 0.5) for z in (-0.5, 0.5)]).T


def _with_hips(M, dy, high=0.4):
    """a free foot rides up and down with the hips (dy: how far the root was lowered) in proportion to its height: on the floor
    it keeps its curve (where it lands), from `high` studs up it moves with the hips, so a swing leg keeps its shape instead of
    straightening when the hips sink"""
    low = float((M @ _CORNERS)[1].min()) - RG.FLOOR
    w = min(max(low / high, 0.0), 1.0)
    if w <= 0.0 or abs(dy) < 1e-9:
        return M
    M = M.copy()
    M[1, 3] -= dy * w * w * (3 - 2 * w)
    return M


def _off_floor(M):
    """None if the foot is clear of the floor, else the same foot raised to CLEAR"""
    low = float((M @ _CORNERS)[1].min()) - RG.FLOOR
    if low >= CLEAR:
        return None
    M = M.copy()
    M[1, 3] += CLEAR - low
    return M


# ------------------------------------------------------------------------------------------------ heel lift
REACH = 0.993          # a planted leg straightens to at most this share of its length (a locked knee snaps); ~14 deg of bend


def _leg_lengths(P, side):
    up, lo, en = P.side_parts[side]["leg"]
    jL, jE = P.J[lo], P.J[en]
    thigh = np.linalg.norm(np.asarray(jL["c0"][:3], float) - np.asarray(P.J[up]["c1"][:3], float))
    shin = np.linalg.norm(np.asarray(jE["c0"][:3], float) - np.asarray(jL["c1"][:3], float))
    return float(thigh), float(shin)


def _foot_matrix(P, side, f):
    """the foot part placed by a foot target (its "on" point at "at" + y, turned by yaw and pitch)"""
    Rf = P.foot_world(f)
    cx, cz = kit.contact(f.get("on", "flat"), side)
    pt = np.array([cx, -0.15, cz])
    M = np.eye(4)
    M[:3, :3] = Rf
    M[:3, 3] = P.foot_target(side, f) - Rf @ pt
    return M


def _reach(P, W, side, f):
    """hip-to-ankle distance over the longest the leg reaches, for the foot target f"""
    up, lo, en = P.side_parts[side]["leg"]
    hip = (W[P.J[up]["part0"]] @ kit.JC.cf(P.J[up]["c0"]))[:3, 3]
    ankle = (_foot_matrix(P, side, f) @ np.array([*np.asarray(P.J[en]["c1"][:3], float), 1.0]))[:3]
    a, b = _leg_lengths(P, side)
    return float(np.linalg.norm(ankle - hip) / (a + b))


def roll_on_toe(f, deg):
    """the same foot turned `deg` more onto its toe, the toe staying where it was"""
    if deg <= 0:
        return f
    if f.get("on") == "ball":                                           # already up on its ball: it turns about that corner
        return dict(f, pitch=f.get("pitch", 0.0) - deg)
    yaw = math.radians(f.get("yaw", 0.0))
    fwd = np.array([math.sin(yaw), -math.cos(yaw)])                     # the foot's front on the floor (x, z)
    on = f.get("on", "flat")
    pitch = math.radians(f.get("pitch", 0.0))
    at = np.array(f.get("at", [0.0, 0.0]), float)
    # the toe point now: from the "on" point along the foot (its length 1, centre at 0.5 from each end) at the current pitch
    to_toe = {"heel": 1.0, "flat": 0.5, "toe": 0.0}[on]
    toe = at + fwd * to_toe * math.cos(pitch)
    ty = f.get("y", 0.0) + to_toe * math.sin(pitch)
    g = dict(f)
    g.update({"on": "toe", "at": toe.tolist(), "y": ty, "pitch": f.get("pitch", 0.0) - deg})
    return g


def toe_roll_needed(P, W, side, f):
    """how many degrees onto the toe this planted foot must roll so its leg keeps a bend (0 when it reaches)"""
    if _reach(P, W, side, f) <= REACH:
        return 0.0
    up = P.side_parts[side]["leg"][0]
    hip = (W[P.J[up]["part0"]] @ kit.JC.cf(P.J[up]["c0"]))[:3, 3]
    if _foot_matrix(P, side, f)[2, 3] <= hip[2] + 0.1:
        return 0.0                         # a foot ahead of the hip (a contact) keeps its heel down: rolling would reach further
    lo, hi = 0.0, 70.0
    if _reach(P, W, side, roll_on_toe(f, hi)) > REACH:
        return hi
    for _ in range(14):
        mid = (lo + hi) / 2
        if _reach(P, W, side, roll_on_toe(f, mid)) > REACH:
            lo = mid
        else:
            hi = mid
    return hi


def _smooth_max(x, reach=3, sigma=2.0, loop=False):
    """a smooth curve at or above x (the roll grows and fades over a few frames instead of popping). loop: x's last sample is
    the cycle's end (the same pose as the first), so the curve runs on around the loop instead of stopping at the ends"""
    x = np.asarray(x, float)
    if loop and len(x) > 2:
        core = _smooth_max_core(x[:-1], reach, sigma, "wrap")
        return np.append(core, core[0])
    return _smooth_max_core(x, reach, sigma, "edge")


def _smooth_max_core(x, reach, sigma, mode):
    n = len(x)
    if mode == "wrap":
        m = np.array([np.take(x, range(i - reach, i + reach + 1), mode="wrap").max() for i in range(n)])
    else:
        m = np.array([x[max(0, i - reach):i + reach + 1].max() for i in range(n)])
    r = int(np.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    out = np.convolve(np.pad(m, r, mode=mode), k, mode="valid")
    return np.maximum(out, x)


# ------------------------------------------------------------------------------------------------ the leg, solved exactly
SOFT_FROM = 0.95       # a free leg reaching past this share of its length straightens smoothly (tanh) toward `reach`


def leg_ik(P, W, side, M_foot, reach=0.999, soft=False):
    """R15 thigh / shin / foot world rotations that put the foot exactly at M_foot (its turn exact too): the knee a pure hinge,
    bent toward the front of the foot and hips (no twist or sideways knee). W: the pose's parts (only the pelvis is read).
    soft (a free foot): past SOFT_FROM of the leg's length the reach eases toward its limit instead of stopping dead, so a swing
    knee straightens smoothly (near a straight leg the knee angle changes very fast with the distance); the foot then falls a
    little short of a target the leg cannot reach anyway."""
    up, lo, en = P.side_parts[side]["leg"]
    jU, jL, jE = P.J[up], P.J[lo], P.J[en]
    H = (W[jU["part0"]] @ kit.JC.cf(jU["c0"]))[:3, 3]
    A = (M_foot @ np.array([*np.asarray(jE["c1"][:3], float), 1.0]))[:3]
    a, b = _leg_lengths(P, side)
    d_vec = A - H
    d = float(np.linalg.norm(d_vec))
    u = d_vec / max(d, 1e-9)
    x = d / (a + b)
    if soft and x > SOFT_FROM:
        x = SOFT_FROM + (reach - SOFT_FROM) * math.tanh((x - SOFT_FROM) / (reach - SOFT_FROM))
        d = x * (a + b)
        A = H + u * d
    d = min(max(d, abs(a - b) + 1e-4), (a + b) * reach)
    # the knee is a hinge about the leg's side axis (half the pelvis's, half the foot's): it bends forward of the hip->ankle line
    # for ANY ankle position. A pole projected off that line flips when the ankle is behind the hip (a run's heel kick).
    hinge = kit.unit(W[jU["part0"]][:3, :3] @ np.array([1.0, 0, 0]) + M_foot[:3, :3] @ np.array([1.0, 0, 0]))
    v = np.cross(hinge, u)
    if np.linalg.norm(v) < 1e-3:
        v = np.array([0.0, 0, -1]) - u[2] * u
    v = kit.unit(v)
    alpha = math.acos(np.clip((a * a + d * d - b * b) / (2 * a * d), -1, 1))       # at the hip, between hip->ankle and the thigh
    K = H + a * (math.cos(alpha) * u + math.sin(alpha) * v)
    thigh = kit.unit(K - H)
    front = kit.unit(v - (v @ thigh) * thigh)
    Ru = kit.aim(thigh, front)
    shin = kit.unit(A - K)
    bend = math.degrees(math.atan2(np.cross(thigh, shin) @ Ru[:, 0], thigh @ shin))
    Rl = Ru @ RG.Rx(bend)
    return {up: Ru, lo: Rl, en: M_foot[:3, :3].copy()}


def hips_drop_needed(P, W, side, f, M=None):
    """how far the hips must sink so this leg keeps a bend (REACH) and reaches its foot (a foot target f, or a foot matrix M)"""
    up, lo, en = P.side_parts[side]["leg"]
    H = (W[P.J[up]["part0"]] @ kit.JC.cf(P.J[up]["c0"]))[:3, 3]
    M = _foot_matrix(P, side, f) if M is None else M
    A = (M @ np.array([*np.asarray(P.J[en]["c1"][:3], float), 1.0]))[:3]
    a, b = _leg_lengths(P, side)
    L = REACH * (a + b)
    h = float(np.hypot(H[0] - A[0], H[2] - A[2]))
    if h >= L:
        return 0.0
    return max(0.0, float((H[1] - A[1]) - math.sqrt(L * L - h * h)))


BRIDGE = 8.0           # frames: a gap in the carried hips up to this long is bridged smoothly (a step), a longer one fades


def _bridge(v, loop, longest):
    """fill each run of NaN in v no longer than `longest` samples with a cubic Hermite that meets its ends with their slopes
    (around the loop for cycles). Returns the filled curve and which samples were bridged."""
    v = np.array(v, float)
    n = len(v)
    bad = np.isnan(v)
    short = np.zeros(n, bool)
    if not bad.any() or bad.all():
        return v, short
    shift = int(np.where(~bad)[0][0]) if loop else 0       # loops: start the walk on a good sample
    u, sh = np.roll(v, -shift), np.zeros(n, bool)

    def get(k):
        if loop:
            return u[k % n]
        return u[k] if 0 <= k < n else np.nan
    i = 0
    while i < n:
        if not np.isnan(u[i]):
            i += 1
            continue
        j = i
        while j < n and np.isnan(u[j]):
            j += 1
        lo, hi = i - 1, j                                   # the good samples on each side (hi == n: u[0], around the loop)
        y0, y1 = get(lo), get(hi)
        if j - i <= longest and not (np.isnan(y0) or np.isnan(y1)):
            m0 = y0 - get(lo - 1) if not np.isnan(get(lo - 1)) else 0.0       # per sample
            m1 = get(hi + 1) - y1 if not np.isnan(get(hi + 1)) else 0.0
            h = hi - lo
            for k in range(i, j):
                t = (k - lo) / h
                u[k] = (y0 * (2 * t ** 3 - 3 * t ** 2 + 1) + m0 * h * (t ** 3 - 2 * t ** 2 + t)
                        + y1 * (3 * t ** 2 - 2 * t ** 3) + m1 * h * (t ** 3 - t ** 2))
                sh[k] = True
        i = j
    return np.roll(u, shift), np.roll(sh, shift)


def auto_hips(P, frames_, loop, knee=12.0, sigma=2.0, follow=0.75):
    """per pose: how much to raise (+) or lower (-) the keyed hips so the leg carrying the body (a planted foot under or ahead of
    its hip) has `knee` degrees of bend. Smoothed over time (around the loop for cycles); 0 where no foot carries the body.
    The lift follows the carrying leg closely (a `follow`-frame blur: as the foot rolls flat after the heel strike the ankle
    drops fast, and hips that lag behind it make the knee straighten and snap back), while it fades in and out over `sigma`."""
    a, b = _leg_lengths(P, "L")
    d = math.sqrt(a * a + b * b + 2 * a * b * math.cos(math.radians(knee)))
    want = np.full(len(frames_), np.nan)
    for i, fd in enumerate(frames_):
        best = None
        for s, f in fd["planted"].items():
            up, lo, en = P.side_parts[s]["leg"]
            W = fd["W"]
            H = (W[P.J[up]["part0"]] @ kit.JC.cf(P.J[up]["c0"]))[:3, 3]
            M = _foot_matrix(P, s, f)
            if M[2, 3] > H[2] + 0.35:                    # a trailing foot pushes off; it does not carry the body
                continue
            A = (M @ np.array([*np.asarray(P.J[en]["c1"][:3], float), 1.0]))[:3]
            h = float(np.hypot(H[0] - A[0], H[2] - A[2]))
            if h >= d:
                continue
            dy = (A[1] + math.sqrt(d * d - h * h)) - H[1]
            best = dy if best is None else min(best, dy)
        if best is not None:
            want[i] = best
    if np.all(np.isnan(want)):
        return np.zeros(len(frames_))
    wrap_end = loop and len(want) > 2                     # the last pose is the cycle's end: smooth the loop without it
    if wrap_end:
        want = want[:-1]
    have = ~np.isnan(want)
    x = np.where(have, want, 0.0)
    w = have.astype(float)
    mode = "wrap" if loop else "edge"

    def blur(v, sig):                                     # samples are half frames
        r = int(np.ceil(3 * sig * 2))
        k = np.exp(-0.5 * (np.arange(-r, r + 1) / (sig * 2)) ** 2)
        return np.convolve(np.pad(v, r, mode=mode), k / k.sum(), mode="valid")
    xs, ws = blur(x * w, follow), blur(w, follow)
    near = np.where(have, xs / np.maximum(ws, 1e-6), np.nan)
    # short gaps (no leg carries between one foot's push-off and the other's heel strike): a cubic bridge that meets both sides
    # with their slopes (C1, no kink in the hips); long gaps (a jump) fade back to the keyed hips instead
    near, short = _bridge(near, loop, BRIDGE * 2)
    out = np.nan_to_num(near)
    fade = np.where(short, 1.0, np.clip(blur(w, sigma) * 2, 0, 1))
    out = out * fade
    return np.append(out, out[0]) if wrap_end else out
