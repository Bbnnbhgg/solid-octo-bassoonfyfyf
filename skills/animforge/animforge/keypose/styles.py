"""Style presets and sliders: how the same key poses are timed and pushed.

    Realistic      true timing, soft eases
    Roblox Combat  snappy 2-4 frame strikes, 2-4 frame impact holds, a little overshoot
    Anime          stronger poses, 2-3 frame strikes, longer impact holds
    Heavy          long anticipation, 3-4 frame strikes, weighty holds, slower overall
    Cartoon        big poses, big anticipation and overshoot
    Zombie         slow, hunched, head tilted, small poses

Sliders (1.0 = the preset as is): exaggeration (pose size), snappiness (shorter strikes), weight (longer anticipation and holds).
Key tags the presets read: "windup" (the last anticipation pose: the strike starts here), "hit" (contact). Strikes stay within the
2-4 frames docs/RULES.md asks for.
"""
import copy

STYLES = {
    "realistic": dict(exaggeration=1.0, strike=None, impact_hold=(0, 0), overshoot=0.0, anticipation=1.0, time=1.0, overlay=None),
    "roblox-combat": dict(exaggeration=1.1, strike=(2, 4), impact_hold=(2, 4), overshoot=0.1, anticipation=1.0, time=1.0, overlay=None),
    "anime": dict(exaggeration=1.25, strike=(2, 3), impact_hold=(3, 5), overshoot=0.2, anticipation=1.2, time=1.0, overlay=None),
    "heavy": dict(exaggeration=1.1, strike=(3, 4), impact_hold=(3, 4), overshoot=0.05, anticipation=1.5, time=1.15, overlay=None),
    "cartoon": dict(exaggeration=1.4, strike=(2, 3), impact_hold=(2, 3), overshoot=0.3, anticipation=1.3, time=1.0, overlay=None),
    "zombie": dict(exaggeration=0.85, strike=(3, 4), impact_hold=(1, 2), overshoot=0.0, anticipation=1.0, time=1.35,
                   overlay={"body": [0, 10, 0], "chest": [0, 6, 4], "head": [0, 8, 12]}),
}
ALIASES = {"roblox": "roblox-combat", "combat": "roblox-combat", "real": "realistic", "default": "realistic"}
CORE = ("body", "chest", "head", "hips")


def get(name):
    n = (name or "realistic").lower().replace("_", "-").replace(" ", "-")
    return STYLES.get(ALIASES.get(n, n), STYLES["realistic"])


def _scale(v, e):
    if isinstance(v, list):
        return [x * e if isinstance(x, (int, float)) else x for x in v]
    return v


def _timemap(points):
    """piecewise linear old frame -> new frame"""
    pts = sorted(points)

    def f(x):
        if x <= pts[0][0]:
            return pts[0][1] + (x - pts[0][0])
        for (a, A), (b, B) in zip(pts, pts[1:]):
            if x <= b:
                return A + (B - A) * (x - a) / (b - a) if b > a else A
        return pts[-1][1] + (x - pts[-1][0])
    return f


def _air_times(s, tm):
    """a prop's flights (spec "air") keep their place among the retimed keys"""
    for a in s.get("air", []):
        for k in ("from", "to", "settle"):
            if a.get(k) is not None:
                a[k] = round(tm(a[k]), 2)


def apply(spec):
    """a new spec with the style's timing, holds, exaggeration and overlay applied (the input is not changed)"""
    s = copy.deepcopy(spec)
    for k in s.get("keys", []):     # the authored frame: rig overrides and 'like': 'f:<frame>' refer to it after retiming
        k.setdefault("_f", k["f"])
    st = dict(get(s.get("style")))
    sl = s.get("sliders", {})
    e = st["exaggeration"] * float(sl.get("exaggeration", 1.0))
    snap = float(sl.get("snappiness", 1.0))
    wgt = float(sl.get("weight", 1.0))
    keys = s["keys"]
    # exaggeration of the core (offsets from neutral) and of the arm swings (from the clip's mean direction)
    if abs(e - 1.0) > 1e-6:
        for k in keys:
            p = k.get("pose", {})
            for c in CORE:
                if c in p:
                    p[c] = _scale(p[c], e)
    if st.get("overlay"):
        for k in keys:
            p = k.setdefault("pose", {})
            for c, add in st["overlay"].items():
                if "like" in k and c not in p:
                    continue                     # inherited from the key it copies, which already has the overlay
                base = list(p.get(c, [0, 0, 0])) + [0] * 3
                p[c] = [base[i] + add[i] for i in range(3)]
    if s.get("loop"):
        if st["time"] != 1.0:
            tm = st["time"]
            for k in keys:
                k["f"] = round(k["f"] * tm, 2)
            s["frames"] = round(s["frames"] * tm, 2)
            for m in s.get("markers", []):
                m["frame"] = round(m["frame"] * tm, 2)
            _air_times(s, lambda x: x * tm)
        return s
    # timing: anticipation, strike, impact hold, recovery
    order = sorted(range(len(keys)), key=lambda i: keys[i]["f"])
    fr = [keys[i]["f"] for i in order]
    tags = [keys[i].get("tags", []) for i in order]
    wi = next((j for j, t in enumerate(tags) if "windup" in t), None)
    hi = next((j for j, t in enumerate(tags) if "hit" in t), None)
    pts = [(fr[0], fr[0])]
    new = fr[0]
    hold = 0
    for j in range(1, len(fr)):
        d = fr[j] - fr[j - 1]
        if hi is not None and wi is not None and wi < j <= hi and st["strike"]:
            lo, hi_ = st["strike"]
            strike_total = fr[hi] - fr[wi]
            want = min(hi_, max(lo, round(strike_total / snap)))
            d = d * want / strike_total if strike_total > 0 else d
        elif wi is not None and j <= wi:
            d = d * st["anticipation"] * wgt * st["time"]
        else:
            d = d * st["time"] * (wgt ** 0.5)
        new += d
        if hi is not None and j == hi + 1 and st["impact_hold"][1] > 0:
            lo, hi_ = st["impact_hold"]
            hold = min(hi_, max(lo, round(lo * wgt)))
            new += hold
        pts.append((fr[j], round(new, 2)))
    end_old = s["frames"]
    if hold and hi is not None and s.get("keep_length", True) and hi + 1 < len(pts):
        # the clip keeps its length (a combo's timing depends on it): the impact hold comes out of the recovery
        h = pts[hi][1] + hold
        last = pts[-1][1] + (end_old - fr[-1]) * st["time"]
        want = end_old * st["time"]
        if last > want > h + 1:
            k = (want - h) / (last - h)
            pts = pts[:hi + 1] + [(a, round(h + (A - h) * k, 2)) for a, A in pts[hi + 1:]]
            end_old = fr[-1] + (want - pts[-1][1]) / max(st["time"], 1e-6)
    tm = _timemap(pts)
    tail = end_old - fr[-1]
    for k in keys:
        k["f"] = round(tm(k["f"]), 2)
    s["frames"] = round(pts[-1][1] + tail * st["time"], 2)
    for m in s.get("markers", []):
        m["frame"] = round(tm(m["frame"]), 2)
    _air_times(s, tm)
    if hi is not None and hold > 0:
        hk = keys[order[hi]]
        hk.setdefault("tags", []).append("sharp_in")
        keys.append({"f": round(hk["f"] + hold, 2), "like": "f:%g" % hk.get("_f", hk["f"]), "tags": ["hold", "impact"], "pose": {}})
        if st["overshoot"] and hi + 1 < len(order):
            ft = keys[order[hi + 1]]
            ft.setdefault("overshoot", st["overshoot"])
    s["style_applied"] = {"style": s.get("style"), "exaggeration": e, "snappiness": snap, "weight": wgt, "hold": hold}
    return s
