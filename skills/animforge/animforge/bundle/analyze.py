"""What the sound and VFX suggesters need from a clip, per rig: its markers, the weapon it holds (the prop's tool points) and its
strikes (for every Hit: what swings, a weapon tip, a hand or a foot, and the frame the strike starts).

    info = analyze(clip)   -> {"primary": "R15", "rigs": {"R6": rig_info, "R15": rig_info}, "weapon": {...} | None, "heavy": bool}
    rig_info = {"rig", "fps", "frames", "loop", "markers", "strikes": [{"hit", "start", "point", "part", "tip", "peak"}], "extra"}

A strike starts where the swinging point first moves faster than half its top speed before the Hit (the rule rules_check uses for
its phases gate), or where the clip's own "active" combat window starts. "extra" are the markers the bundle adds to the baked
KeyframeSequence for events that need them (one "Swing" per strike, and what moments.py finds: Dash, Takeoff, Struck, Clash ...),
unless the clip already has them. info["kind"] is what the move is (moments.kind).
"""
import re

import numpy as np

from ..core import clip as C, rigs

# logical part -> (rig part, point in that part's axes): where a punch or a kick lands
ENDS = {"R6": {"RightHand": ("Right Arm", (0, -1, 0)), "LeftHand": ("Left Arm", (0, -1, 0)),
               "RightFoot": ("Right Leg", (0, -1, 0)), "LeftFoot": ("Left Leg", (0, -1, 0))},
        "R15": {"RightHand": ("RightHand", (0, -0.15, 0)), "LeftHand": ("LeftHand", (0, -0.15, 0)),
                "RightFoot": ("RightFoot", (0, -0.1, 0)), "LeftFoot": ("LeftFoot", (0, -0.1, 0))}}
TRAIL_KINDS = ("slash", "thrust", "blunt")          # tools whose swing leaves a trail (not fists, bows or guns)
HEAVY = re.compile(r"heavy|critical|slam|finisher|ultimate|uppercut|skill|charged|smash|big(?![a-z])", re.I)


def primary_rig(clip):
    return "R15" if "R15" in clip["rigs"] else sorted(clip["rigs"])[0]


def weapon(clip):
    """the clip's prop as the events see it: its jointed parts and the tool points (part axes), or None"""
    prop = rigs.load_prop(clip.get("prop"))
    if not prop:
        return None
    tool = prop.get("tool") or {}
    parts = [j["part1"] for j in prop.get("joints", [])]
    tips = {k: [float(x) for x in v] for k, v in (tool.get("tips") or {}).items()}
    head = [float(x) for x in tool["head"]] if tool.get("head") else None
    if not tips and head:
        tips = {"T": head}
    return {"name": prop.get("name"), "kind": tool.get("kind", "slash"), "parts": parts, "head": head, "tips": tips,
            "two_handed": bool(tool.get("two_handed")), "shaft": tool.get("shaft"), "main": tool.get("part", parts[0] if parts else "Handle")}


def heavy(clip):
    """by its name, or by the name of the finished move it was made from"""
    return bool(HEAVY.search("%s %s" % (clip.get("name", ""), (clip.get("source") or {}).get("from") or "")))


def strike_points(rig, w):
    """name -> (part, point): every point that can strike. A weapon's tips when it has a weapon, else hands and feet."""
    if w and w["tips"]:
        return {"%s:%s" % (part, t): (part, tuple(p)) for part in w["parts"] for t, p in w["tips"].items()}
    return dict(ENDS[rig])


def paths_of(clip, rig, pts):
    """per point: its position at every frame 0..n, HumanoidRootPart space"""
    tr = C.Track(clip, rig)
    rg = C.checked_rig(clip, rig)
    n = int(round(C.meta(clip, rig)["frames"]))
    out = {k: np.full((n + 1, 3), np.nan) for k in pts}
    for f in range(n + 1):
        W = rigs.fk(rg, tr.pose(float(f)))
        for k, (part, p) in pts.items():
            M = W.get(part)
            if M is not None:
                out[k][f] = (M @ np.array([p[0], p[1], p[2], 1.0]))[:3]
    return out


def find_strikes(markers, P, windows=None):
    """one strike per Hit: the fastest point between the previous Hit and this one, and where it passes half its top speed"""
    hits = sorted(float(m["frame"]) for m in markers if m["name"] == "Hit")
    out, prev = [], 0
    speeds = {k: np.linalg.norm(np.diff(X, axis=0), axis=1) for k, X in P.items()}   # studs per frame, frame i -> i + 1
    for i, h in enumerate(hits):
        hi = int(round(h))
        lo = min(int(prev), max(hi - 1, 0))
        best = None
        for k, sp in speeds.items():
            seg = sp[lo:hi]
            if not len(seg) or np.all(np.isnan(seg)):
                continue
            top = lo + int(np.nanargmax(seg))
            if best is None or sp[top] > best[1]:
                best = (k, float(sp[top]), top, sp)
        if best is None or best[1] <= 1e-4:
            start, k, peak = max(0.0, h - 3), None, 0.0
        else:
            k, peak, top, sp = best
            a = top
            while a > lo and sp[a - 1] > peak / 2:
                a -= 1
            start = float(a)
        if i == 0 and windows and windows.get("active"):      # a keypose clip says where its strike starts
            start = float(windows["active"][0])
        out.append({"hit": h, "start": min(start, h), "point": k, "peak": round(peak, 4)})
        prev = h
    return out


def rig_info(clip, rig, w=None):
    mt = C.meta(clip, rig)
    markers = [{"name": m["name"], "frame": float(m["frame"]), "value": m.get("value") or ""} for m in mt["markers"]]
    strikes = []
    if any(m["name"] == "Hit" for m in markers):
        pts = strike_points(rig, w)
        strikes = find_strikes(markers, paths_of(clip, rig, pts), clip.get("windows"))
        for s in strikes:
            part, tip = (pts[s["point"]][0], list(pts[s["point"]][1])) if s["point"] else ("RightHand", None)
            s["part"] = part if part in (w or {}).get("parts", []) else (s["point"] or "RightHand")
            s["tip"] = tip if w and part in w["parts"] else None
    have_swing = any(m["name"] == "Swing" for m in markers)
    extra = [] if have_swing else [{"name": "Swing", "frame": s["start"], "value": ""} for s in strikes]
    return {"rig": rig, "fps": float(clip["fps"]), "frames": float(mt["frames"]), "loop": bool(mt["loop"]), "markers": markers,
            "strikes": strikes, "extra": extra}


def analyze(clip):
    w = weapon(clip)
    info = {"primary": primary_rig(clip), "rigs": {rig: rig_info(clip, rig, w) for rig in sorted(clip["rigs"])}, "weapon": w,
            "heavy": heavy(clip), "type": clip.get("type")}
    from . import moments
    info["kind"] = moments.kind(clip, info)                  # what the move is, and the moments only its effects and sounds wait for
    for rig, more in moments.moments(clip, info, info["kind"]).items():
        info["rigs"][rig]["extra"] += more
    return info


def main_part(strikes, default="RightHand"):
    """the part most strikes swing with (one event part for the whole clip)"""
    parts = [s["part"] for s in strikes if s.get("part")]
    return max(set(parts), key=parts.count) if parts else default


def moving_parts(strikes, w):
    """weapon parts that swing in some strike (both blades of a dual pair, when both do)"""
    if not w:
        return []
    got = [p for p in w["parts"] if any(s.get("part") == p for s in strikes)]
    return got or w["parts"][:1]
