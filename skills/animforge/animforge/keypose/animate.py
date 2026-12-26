"""Key-pose animator: a spec of key poses (what an animator blocks) -> a clip with eased curves, planted feet and markers, R6 + R15.

Spec (JSON, AnimForge\\specs\\<pack>\\<clip>.json; full reference in keypose\\README.md):

    {"id": "Example/SwordSlash", "name": "Walk", "fps": 30, "frames": 38, "loop": true, "priority": "Movement",
     "rigs": ["R6", "R15"], "prop": null, "type": "locomotion", "style": "realistic",
     "sliders": {"exaggeration": 1.0, "snappiness": 1.0, "weight": 1.0},
     "ground_speed": 7.0,                       # studs/s the floor slides back under a planted foot (in-place cycles)
     "swing_legs": "feet",                      # R15 free legs between keys: "feet" = the foot travels a curve (walks),
                                                #   "joints" = the joints' own curves (runs: a fast heel kick, no knee snap)
     "markers": [{"frame": 0, "name": "FootL"}],  # more come from key tags (hit, contact_L, contact_R, land, release, ground_hit)
     "keys": [{"f": 0, "tags": ["contact_L"], "pose": {<keypose.kit description>}},
              {"f": 19, "like": 0, "mirror": true},                       # copy key 0 (by index), swap left and right
              {"f": 9, "like": 0, "pose": {"arms": {"R": {"dir": [10, -60]}}}}],   # copy and override
     "rig": {"R6": {"keys": {"9": {"free_root": "yz"}}}},                  # per-rig overrides by key frame
     "reference": {"video": "example/sword_slash.mp4", "start": 292}}

A foot with "lock": true stays where the previous key put it (moved back by ground_speed): breakdown keys are added wherever the
curves would let it slide (like an animator fixing foot slides), solving only the legs and the root there. A spin's planted foot is
locked "on": "ball": it turns about that corner. A prop that leaves the hand (a toss, a throw) is the spec's "air" list (keypose\\air.py).
"""
import copy
import math

import numpy as np

from ..core import clip as C, rigs as RG
from ..core.errors import AFError
from . import air as AIR, kit, legs, styles

TAG_MARKERS = {"hit": "Hit", "contact_L": "FootL", "contact_R": "FootR", "land": "Land", "release": "Release", "ground_hit": "GroundHit"}


# ------------------------------------------------------------------------------------------------ descriptions
def merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def mirror(d):
    """swap left and right in a pose description"""
    d = copy.deepcopy(d)
    if "hips" in d:
        d["hips"] = [-d["hips"][0], d["hips"][1], d["hips"][2]]
    for k in ("body", "chest", "head"):
        if k in d:
            v = list(d[k]) + [0] * (3 - len(d[k]))
            d[k] = [-v[0], v[1], -v[2]]
    for k in ("arms", "feet", "legs"):
        if k in d:
            d[k] = {{"L": "R", "R": "L"}[s]: v for s, v in d[k].items()}
            for v in d[k].values():
                if "at" in v:
                    v["at"] = [-v["at"][0], v["at"][1]]
                for f in ("yaw", "roll", "twist"):
                    if f in v:
                        v[f] = -v[f]
    return d


def lerp_desc(a, b, u):
    """numbers blended, everything else taken from a"""
    if isinstance(a, dict) and isinstance(b, dict):
        return {k: (lerp_desc(a[k], b[k], u) if k in b else copy.deepcopy(a[k])) for k in a}
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
        return [lerp_desc(x, y, u) for x, y in zip(a, b)]
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return a + (b - a) * u
    return copy.deepcopy(a)


def resolve_keys(spec):
    """'like' and 'mirror' expanded: every key gets a full description"""
    out = []
    for i, k in enumerate(spec["keys"]):
        base = {}
        if "like" in k:
            ref = k["like"]
            if isinstance(ref, str) and ref.startswith("f:"):
                fr = float(ref[2:])        # the authored frame first (styles retime keys), then the current one
                src = next((o for o in out if o["_f"] == fr), None) or next((o for o in out if o["f"] == fr), None)
            else:
                src = out[int(ref)] if int(ref) < len(out) else None
            if src is None:
                raise AFError("E_BAD_INPUT", "key %d copies '%s', which is not an earlier key" % (i, ref), fix="'like' takes the index of an earlier key or 'f:<frame>'")
            base = copy.deepcopy(src["pose"])
            if k.get("mirror"):
                base = mirror(base)
        elif k.get("mirror") and out:
            base = mirror(out[-1]["pose"])
        pose = merge(base, k.get("pose", {}))
        if k.get("overshoot"):
            hit = next((o for o in reversed(out) if "hit" in o["tags"]), None)
            if hit is not None:
                o = float(k["overshoot"])
                for part in ("body", "chest", "head", "arms"):
                    if part in pose and part in hit["pose"]:
                        pose[part] = lerp_desc(hit["pose"][part], pose[part], 1.0 + o)
        out.append({"f": float(k["f"]), "_f": float(k.get("_f", k["f"])), "pose": pose, "tags": list(k.get("tags", [])),
                    "interp": k.get("interp", "hermite")})
    out.sort(key=lambda o: o["f"])
    return out


# ------------------------------------------------------------------------------------------------ planted feet
HALF = 0.5                 # heel and toe sit half a foot (R15) / half a leg box (R6) behind and ahead of the sole centre


def offset(on, yaw, side):
    """the contact point's offset (x, z) from the sole centre on the floor"""
    x, z = kit.contact(on, side)
    a = math.radians(yaw)
    return np.array([math.cos(a) * x - math.sin(a) * z, math.sin(a) * x + math.cos(a) * z])


def pivot(on0, on1):
    """the point that stays put while a planted foot rolls from on0 to on1"""
    if on0 == on1:
        return on0
    if "flat" in (on0, on1):
        return on1 if on0 == "flat" else on0
    return on1


def planted_targets(keys, gs, fps):
    """per key, where each locked foot goes: its pivot (heel, centre or toe) stays where the previous key put it, carried back by
    the floor (ground speed); the foot may roll around it (heel -> flat -> toe)"""
    for i, k in enumerate(keys):
        for s, f in (k["pose"].get("feet") or {}).items():
            if not f.get("lock") or i == 0:
                continue
            prev = keys[i - 1]["pose"].get("feet", {}).get(s)
            if prev is None:
                continue
            on0, on1 = prev.get("on", "flat"), f.get("on", prev.get("on", "flat"))
            y0, y1 = prev.get("yaw", 0.0), f.get("yaw", prev.get("yaw", 0.0))
            p = pivot(on0, on1)
            at0 = np.array(prev.get("at", [-0.5 if s == "L" else 0.5, 0.0]), float)
            piv0 = at0 - offset(on0, y0, s) + offset(p, y0, s)
            piv1 = piv0 + np.array([0.0, gs * (k["f"] - keys[i - 1]["f"]) / fps])
            f["at"] = (piv1 - offset(p, y1, s) + offset(on1, y1, s)).tolist()
            f["on"], f["yaw"] = on1, y1
            f.setdefault("y", 0.0)
            f["_pivot"], f["_pivot_at0"], f["_f0"] = p, piv0.tolist(), keys[i - 1]["f"]
    return keys


def sole_point(P, T, side, on):
    rig = P.rig
    part = RG.FOOT[rig][side]
    W = P.world(T)
    h = kit.SOLE[rig]
    x, z = kit.contact(on, side)
    return (W[part] @ np.array([x, -h, z, 1.0]))[:3]


def lock_feet(P, keys, frames, loop, gs, fps, step=1.0, log=None):
    """planted feet, baked like an IK rig: on every frame where a foot is locked, the pose the key curves give with only the legs
    (and on R6 the root) solved again so the foot's pivot stays on its spot (carried back by the ground speed). Other parts keep
    their curves exactly, so nothing else changes."""
    def entries(ks):
        return [{"f": k["f"], "interp": k.get("interp", "hermite"), "tags": k["tags"], "pose": {p: C.pose_entry(T) for p, T in k["T"].items()}} for k in ks]

    clip = {"fps": fps, "frames": frames, "loop": loop, "rigs": {P.rig: {"keys": entries(keys)}}}
    tr = C.Track(clip, P.rig)
    have = {round(k["f"], 3) for k in keys}
    add = []
    for i in range(len(keys) - 1):
        k0, k1 = keys[i], keys[i + 1]
        locked = {s: f1 for s, f1 in (k1["pose"].get("feet") or {}).items() if f1.get("lock") and "_pivot" in f1}
        if not locked:
            continue
        fr = math.floor(k0["f"] / step) * step + step
        while fr < k1["f"] - 1e-6:
            if round(fr, 3) not in have and fr - k0["f"] >= 0.25 and k1["f"] - fr >= 0.25:
                feet = {}
                for s, f1 in locked.items():
                    if f1["_pivot"] == "ball":            # a spin keeps turning through its keys instead of easing to a stop at each
                        feet[s] = legs._planted_foot(keys, i, s, fr, gs, fps)
                        continue
                    w = np.array(f1["_pivot_at0"]) + np.array([0.0, gs * (fr - f1["_f0"]) / fps])
                    u = (fr - k0["f"]) / (k1["f"] - k0["f"])
                    u = u * u * (3 - 2 * u)               # the roll eases between keys like the curves do
                    f0 = k0["pose"].get("feet", {}).get(s, {})
                    feet[s] = {"at": w.tolist(), "on": f1["_pivot"], "y": f1.get("y", 0.0),
                               "yaw": f0.get("yaw", 0.0) + u * (f1.get("yaw", 0.0) - f0.get("yaw", 0.0)),
                               "pitch": f0.get("pitch", 0.0) + u * (f1.get("pitch", 0.0) - f0.get("pitch", 0.0)),
                               "roll": f0.get("roll", 0.0) + u * (f1.get("roll", 0.0) - f0.get("roll", 0.0))}
                free = (k1["pose"].get("free_root") or k0["pose"].get("free_root") or "y")
                add.append({"f": fr, "pose": {"feet": feet}, "tags": ["ik"], "interp": "hermite", "T": P.replant(tr.pose(fr), feet, free)})
            fr += step
    out = sorted(keys + add, key=lambda k: k["f"])
    if log and add:
        log("feet: %d frames baked with planted feet" % len(add))
    return out


# ------------------------------------------------------------------------------------------------ two-handed grips
def _holds(k):
    return {s: a for s, a in ((k.get("pose") or {}).get("arms") or {}).items() if a.get("hold")}


def hold_spans(keys):
    """[(side, from, to, arm description)] where both the authored keys round a stretch hold the prop's shaft with that hand"""
    authored = [k for k in keys if "ik" not in k.get("tags", [])]
    out = []
    for k0, k1 in zip(authored, authored[1:]):
        h0, h1 = _holds(k0), _holds(k1)
        out += [(s, float(k0["f"]), float(k1["f"]), h0[s]) for s in h0 if s in h1]
    return out


def hold_pass(P, keys, frames, loop, fps=30.0, step=0.5, log=None):
    """a hand with "hold" stays on the shaft on every `step` frame between two keys that both hold with it (the joint curves
    alone let it drift off between keys): in-between keys there are solved again, missing samples added"""
    spans = hold_spans(keys)
    if not spans:
        return keys

    def held(fr):
        return {s: a for s, f0, f1, a in spans if f0 - 1e-6 <= fr <= f1 + 1e-6}
    for k in keys:
        if "ik" in k.get("tags", []) and held(k["f"]):
            k["T"] = P.rehold(k["T"], held(k["f"]))
    entries = [{"f": k["f"], "interp": k.get("interp", "hermite"), "tags": k["tags"], "pose": {p: C.pose_entry(T) for p, T in k["T"].items()}}
               for k in keys]
    tr = C.Track({"id": "hold", "fps": fps, "frames": frames, "loop": loop, "rigs": {P.rig: {"keys": entries}}}, P.rig)
    have = [k["f"] for k in keys]
    add = []
    for s, f0, f1, a in spans:
        fr = math.floor(f0 / step) * step + step
        while fr < f1 - 1e-6:
            if min(abs(fr - h) for h in have) >= 0.2:
                add.append({"f": fr, "tags": ["ik"], "interp": "hermite", "T": P.rehold(tr.pose(fr), held(fr))})
                have.append(fr)
            fr += step
    if log and add:
        log("hold: %d frames solved with the second hand on the shaft" % len(add))
    return sorted(keys + add, key=lambda k: k["f"])


# ------------------------------------------------------------------------------------------------ build
def markers_from(spec, keys):
    out = [dict(m) for m in spec.get("markers", [])]
    have = {(m["name"], float(m["frame"])) for m in out}
    for k in keys:
        if k.get("wrap"):
            continue
        for t in k["tags"]:
            name = TAG_MARKERS.get(t)
            if name and (name, k["f"]) not in have:
                out.append({"frame": k["f"], "name": name, "value": ""})
                have.add((name, k["f"]))
    return sorted(out, key=lambda m: (m["frame"], m["name"]))


def windows(keys, frames):
    """combat windows from the key tags: startup until the strike starts, active through Hit + 1, then recovery"""
    wind = [k["f"] for k in keys if "windup" in k["tags"]]
    hit = [k["f"] for k in keys if "hit" in k["tags"]]
    if not hit:
        return {}
    a = wind[0] if wind else max(0.0, hit[0] - 3)
    act = [a, min(frames, hit[-1] + 1)]
    rec = [act[1], frames]
    return {"startup": [0, a], "active": act, "recovery": rec, "parry": [max(0, hit[0] - 3), hit[0]],
            "cancel": [round(rec[0] + 0.6 * (rec[1] - rec[0])), frames]}


def build(spec, log=None):
    """spec -> canonical clip (not saved). Every rig solved from the same key poses."""
    spec = styles.apply(spec)
    fps = float(spec.get("fps", 30))
    frames = float(spec["frames"])
    loop = bool(spec.get("loop"))
    gs = float(spec.get("ground_speed", 0.0))
    def keys_for(rig):
        """the spec's keys with this rig's overrides merged in by frame BEFORE copies and mirrors are resolved"""
        sp = copy.deepcopy(spec)
        over = (spec.get("rig", {}).get(rig, {}) or {}).get("keys", {})
        for k in sp["keys"]:
            o = over.get("%g" % float(k.get("_f", k["f"])))      # by the authored frame (the style may have moved the key)
            if o:
                k["pose"] = merge(k.get("pose", {}), o)
        ks = resolve_keys(sp)
        if loop:
            if ks[0]["f"] != 0:
                raise AFError("E_BAD_INPUT", "%s loops: its first key must be at frame 0" % spec["id"], fix="add a key at f 0 (copy the pose the cycle has there)")
            if ks[-1]["f"] < frames:
                ks.append(dict(copy.deepcopy(ks[0]), f=frames, tags=list(ks[0]["tags"]), wrap=True))
        return ks

    base = keys_for(None)
    prop = spec.get("prop")
    clip = {"schema": C.SCHEMA, "id": spec["id"], "name": spec.get("name", spec["id"].split("/")[-1]), "fps": fps, "frames": frames,
            "loop": loop, "priority": spec.get("priority", "Action"), "prop": prop, "rigs": {},
            "attributes": dict(spec.get("attributes", {})), "engine": {"name": "keypose", "style": spec.get("style")},
            "reference": spec.get("reference")}
    if gs:
        clip["attributes"]["GroundSpeed"] = gs
    if spec.get("appeal_kind"):                  # walk / jog / run (the speed band): what the appeal gate judges it as
        clip["appeal_kind"] = spec["appeal_kind"]
    if spec.get("allow"):                        # what the move needs past the rules (gates\auto.py ALLOW_TAGS), said openly in the rows
        clip["allow"] = list(spec["allow"])
    if spec.get("conflicts"):                    # {gate: why the move is kept although it fails}: the row still fails and says it
        clip["conflicts"] = dict(spec["conflicts"])
    air = AIR.check(spec.get("air"), frames, prop, spec["id"])
    if air:
        clip["air"] = air
    report = {}
    for rig in spec.get("rigs", ["R6", "R15"]):
        P = kit.poser(rig, prop)
        keys = keys_for(rig)
        keys = planted_targets(keys, gs, fps)
        if loop and keys[-1].get("wrap"):
            for side, f in (keys[-1]["pose"].get("feet") or {}).items():     # the cycle closes: key 0 stands where the wrap key does
                if f.get("lock"):
                    keys[0]["pose"].setdefault("feet", {})[side] = {k: v for k, v in f.items() if not k.startswith("_")}
            keys = planted_targets(keys, gs, fps)
        for k in keys:
            k["T"] = P.solve(k["pose"])
        if loop and keys[-1].get("wrap"):
            keys[-1]["T"] = {p: T.copy() for p, T in keys[0]["T"].items()}
        n0 = len(keys)
        if rig == "R15" and spec.get("leg_ik", "feet") == "feet":
            keys = legs.ik_legs(P, keys, frames, loop, gs, fps, step=float(spec.get("ik_step", 0.5)), log=log,
                                knee=float(spec.get("auto_hips_knee", 20.0 if gs else 0.0)),   # walk cycles: hips ride the stance leg (well clear of legs.REACH ~14 deg, or the two passes fight)
                                swing=spec.get("swing_legs", "feet"))
        else:
            keys = lock_feet(P, keys, frames, loop, gs, fps, step=float(spec.get("ik_step", 0.5)), log=log)
        keys = hold_pass(P, keys, frames, loop, fps, step=float(spec.get("ik_step", 0.5)), log=log)
        flights = []
        if air:
            keys, flights = AIR.fly(P, keys, frames, loop, fps, air, log=(lambda s, r=rig: log("%s %s" % (r, s))) if log else None)
        hs = hold_spans(keys)
        if hs:
            clip.setdefault("holds", {})[rig] = [[s, f0, f1] for s, f0, f1, _ in hs]
        clip["rigs"][rig] = {"keys": [{"f": k["f"], "interp": k.get("interp", "hermite"), "tags": k["tags"],
                                       "pose": {p: C.pose_entry(T) for p, T in k["T"].items()}} for k in keys]}
        hp = hit_point(P, keys)
        if hp is not None:
            clip["rigs"][rig]["attributes"] = {"HitPoint": hp}
        report[rig] = {"keys": n0 - (1 if loop else 0), "ik_frames": len(keys) - n0}
        if flights:
            report[rig]["air"] = flights
    clip["markers"] = markers_from(spec, base)
    w = windows(base, frames)
    if w:
        clip["windows"] = w
        clip["attributes"].update({"AF_" + k.capitalize(): "%g-%g" % tuple(v) for k, v in w.items()})
    hits = [m["frame"] for m in clip["markers"] if m["name"] == "Hit"]
    if hits:
        clip["attributes"]["HitFrame"] = float(hits[0])
    clip["build"] = report
    return clip


def hit_point(P, keys):
    """where the held tool's striking tip is at the "hit" key, in root space (x right, y up, z back): the HitPoint attribute
    (the tester puts the target there). The striking tip is the one that travelled furthest from the key before."""
    tool = (P.rg.get("prop") or {}).get("tool") or {}
    tips = tool.get("tips") or ({"head": tool["head"]} if tool.get("head") else {})
    i = next((i for i, k in enumerate(keys) if "hit" in k["tags"]), None)
    if not tips or i is None or i == 0:
        return None
    part = tool.get("part", "Handle")
    W1, W0 = P.world(keys[i]["T"]), P.world(keys[i - 1]["T"])
    if part not in W1 or part not in W0:
        return None
    at = lambda W, v: (W[part] @ np.r_[np.asarray(v, float), 1.0])[:3]
    nm = max(tips, key=lambda n: float(np.linalg.norm(at(W1, tips[n]) - at(W0, tips[n]))))
    return [round(float(x), 3) for x in at(W1, tips[nm])]


def key_count(spec):
    return len(spec.get("keys", []))
