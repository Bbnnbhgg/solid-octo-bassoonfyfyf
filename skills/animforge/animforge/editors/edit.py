"""The clip editor engine: exact, small edits to a clip as JSON ops. Shared by the web review screen (POST /api/clip/<id>/edit),
`af edit`.

    clip2 = apply(clip, ops)                                in memory; nothing is saved
    res = edit_clip("Example/SwordSlash", ops, note, by="owner")  the current version + ops -> a NEW version (KEEP refuses), gates re-run
        -> {"clip", "version", "parent", "changed_frames": {rig: [frames], "markers": [frames]}, "gates", "gates_changed", "warnings"}

Ops (frames are clip frames and may be fractional; leave "rig" out to edit every rig of the clip that is not graded KEEP):
    {"op": "rotate", "rig": "R15", "frame": 12, "joint": "RightShoulder", "rotate": [x, y, z], "ease": "out-cubic", "falloff": 4}
        degrees in the joint's parent part's axes (CFrame.Angles order), added on top of the pose. "rotvec": [x, y, z] instead =
        axis * angle in degrees; "space": "world" = HumanoidRootPart axes (taken at that frame)
    {"op": "move_root", "rig", "frame", "offset": [x, y, z], "falloff", "ease"}        studs, HumanoidRootPart axes
    {"op": "ik", "rig", "frame", "effector": "RightHand", "target": [x, y, z], "falloff", "ease"}
        RightHand / LeftHand / RightFoot / LeftFoot. The effector point is the bottom centre of the hand / foot part (the grip
        point, the sole); target in HumanoidRootPart space. R15: two-bone IK (the elbow / knee keeps its bend plane, the hand /
        foot keeps its turn). R6: the one-piece limb swings to point at the target.
    {"op": "marker", "action": "add" | "move" | "delete", "name": "Hit", "frame": 10, "to": 11}
    {"op": "event", "kind": "sound" | "vfx", "action": "add" | "update" | "delete", "index": 0, "marker": "Hit",
        "sound": "rbxasset://sounds/x.ogg", "volume": 0.5, "pitch": 1.0 | "effect": "Slash"}    (the manifest's "events")
    {"op": "set_key_interp", "rig", "frame" | "frames": [...], "interp": "linear" | "constant" | "hermite"}

How an edit lands: an additive offset layer. Every key within +-falloff frames of `frame` gets the offset times a weight that is 1
at the frame and 0 at the window's edges. Where the rig has no key there (sparse key poses), keys are first added every half frame,
sampled from the clip's own curves. The ease shapes how the weight grows from the window's edge to the frame (mirrored after it):
in-out-* is smooth at both ends, out-* is smooth at the frame (a soft extreme), in-* at the edges. Loops wrap around the seam.
"""
import copy
import json
import math
import os
import re

import numpy as np

from ..core import clip as C, paths, rigs as RG
from ..core.errors import AFError
from .edit_math import (EASES, HINGE, LIMBS, STEP, bezier, ease_fn, effector_point, effectors_at, euler_xyz, find_effector,  # noqa: F401
                        find_joint, local_turn, solve_limb, spans, swing, weight)

OPS = ("rotate", "move_root", "ik", "marker", "event", "set_key_interp")
RIG_OPS = ("rotate", "move_root", "ik", "set_key_interp")
INTERPS = ("linear", "constant", "hermite")
MARKERS = ("Hit", "FootL", "FootR", "Land", "Release", "GroundHit", "Sound", "VFX")
EXAMPLE = '[{"op": "rotate", "rig": "R15", "frame": 12, "joint": "RightShoulder", "rotate": [0, 15, 0], "ease": "out-cubic", "falloff": 4}]'


# ------------------------------------------------------------------------------------------------ keys and the window
def _meta(clip, rig):
    mt = C.meta(clip, rig)
    return float(mt["frames"]), bool(mt["loop"])


def window(at, falloff, n, loop):
    """the frames that must hold a key for an edit at `at`: itself, every half frame inside the window, and its two edges"""
    lo, hi = at - falloff, at + falloff
    fs = {at, lo, hi}
    k = math.ceil(lo / STEP - 1e-9)
    while k * STEP <= hi + 1e-9:
        fs.add(k * STEP)
        k += 1
    out = set()
    for f in fs:
        if loop and n > 0:
            g = f % n
            if g < 1e-6 or n - g < 1e-6:
                out.update((0.0, n))
            else:
                out.add(g)
        elif -1e-6 <= f <= n + 1e-6:
            out.add(min(max(f, 0.0), n))
    return sorted({round(f, 4) for f in out})


def key_index(keys, f, tol=1e-3):
    for i, k in enumerate(keys):
        if abs(float(k["f"]) - f) < tol:
            return i
    return None


def ensure_keys(clip, rig, frames):
    """a key at each of `frames` (sampled from the rig's own curves where it has none); returns the rig's keys, sorted"""
    keys = clip["rigs"][rig]["keys"]
    need = [f for f in frames if key_index(keys, f) is None]
    if need:
        tr = C.Track(clip, rig)
        add = []
        for f in need:
            i = max([j for j, k in enumerate(keys) if float(k["f"]) <= f] or [0])
            add.append({"f": f, "interp": keys[i].get("interp", "hermite"), "tags": ["edit"],
                        "pose": {p: C.pose_entry(tr.transform(p, f)) for p in tr.parts}})
        keys = sorted(keys + add, key=lambda k: float(k["f"]))
        clip["rigs"][rig]["keys"] = keys
    return keys


def pose_T(key):
    return {p: C.entry_T(e) for p, e in key["pose"].items()}


def _entry(key, part):
    return C.entry_T(key["pose"].get(part) or {"q": [1, 0, 0, 0]})


def _vec3(v, what):
    if isinstance(v, str):
        v = [x for x in re.split(r"[,\s]+", v.strip()) if x]
    try:
        out = np.array([float(x) for x in v], float)
    except (TypeError, ValueError):
        out = None
    if out is None or out.shape != (3,) or not np.all(np.isfinite(out)):
        raise AFError("E_BAD_INPUT", "%s must be 3 numbers x,y,z (got %r)" % (what, v), fix=EXAMPLE)
    return out


def _frame(clip, rig, op):
    if op.get("frame") is None:
        raise AFError("E_BAD_INPUT", "%s needs a frame" % op["op"], clip=clip.get("id"), fix=EXAMPLE)
    f = round(float(op["frame"]), 4)
    n, loop = _meta(clip, rig)
    if not -1e-6 <= f <= n + 1e-6:
        raise AFError("E_BAD_INPUT", "frame %g is outside %s (0-%g)" % (f, clip.get("id"), n), clip=clip.get("id"), frames=str(f))
    return f, n, loop


def layer(clip, rig, op):
    """the keys an offset op lands on, with their weights: (frame, [(key, weight)])"""
    at, n, loop = _frame(clip, rig, op)
    fall = float(op.get("falloff", 4) if op.get("falloff") is not None else 4)
    if fall < 0:
        raise AFError("E_BAD_INPUT", "falloff must be 0 or more frames", fix="--falloff 4")
    ease = ease_fn(op.get("ease"), op.get("bezier"))
    keys = ensure_keys(clip, rig, window(at, fall, n, loop))
    out = [(k, weight(k["f"], at, fall, ease, n if loop else None)) for k in keys]
    return at, [(k, w) for k, w in out if w > 1e-6]


# ------------------------------------------------------------------------------------------------ the ops
def op_rotate(clip, rig, op, ctx):
    rg = ctx.rig(rig)
    j = find_joint(rg, op.get("joint") or "")
    part = j["part1"]
    if op.get("rotvec") is not None:
        D = RG.rv(np.radians(_vec3(op["rotvec"], "rotvec")))
    else:
        x, y, z = _vec3(op.get("rotate"), "rotate")
        D = RG.Rx(x) @ RG.Ry(y) @ RG.Rz(z)
    at, lay = layer(clip, rig, op)
    if op.get("space", "parent") == "world":
        keys = clip["rigs"][rig]["keys"]
        Rp = RG.fk(rg, pose_T(keys[key_index(keys, at)]))[j["part0"]][:3, :3]
        D = Rp.T @ D @ Rp
    Q = RG.Q_of(j)
    v = RG.rotvec(Q.T @ D @ Q)
    for k, w in lay:
        T = _entry(k, part)
        T[:3, :3] = RG.rv(w * v) @ T[:3, :3]
        k["pose"][part] = C.pose_entry(T)
    ctx.touched(rig, at, op)


def op_move_root(clip, rig, op, ctx):
    rg = ctx.rig(rig)
    part = RG.ROOT_BONE[rig]
    off = RG.Q_of(RG.joint_of(rg, part)).T @ _vec3(op.get("offset"), "offset")
    at, lay = layer(clip, rig, op)
    for k, w in lay:
        T = _entry(k, part)
        T[:3, 3] += w * off
        k["pose"][part] = C.pose_entry(T)
    ctx.touched(rig, at, op)


def op_ik(clip, rig, op, ctx):
    rg = ctx.rig(rig)
    eff, chain = find_effector(rig, op.get("effector") or "")
    target = _vec3(op.get("target"), "target")
    pt = effector_point(rg, chain[-1])
    hinge = HINGE["Hand" if eff.endswith("Hand") else "Foot"]
    at, lay = layer(clip, rig, op)
    keys = clip["rigs"][rig]["keys"]
    kF = keys[key_index(keys, at)]
    delta = target - (RG.fk(rg, pose_T(kF))[chain[-1]] @ np.r_[pt, 1.0])[:3]
    for k, w in lay:
        T = pose_T(k)
        W = RG.fk(rg, T)
        P = (W[chain[-1]] @ np.r_[pt, 1.0])[:3]
        for p, Rt in solve_limb(rg, W, chain, pt, P + w * delta, hinge).items():
            Tp = T.get(p, np.eye(4)).copy()
            Tp[:3, :3] = Rt
            k["pose"][p] = C.pose_entry(Tp)
    miss = float(np.linalg.norm((RG.fk(rg, pose_T(kF))[chain[-1]] @ np.r_[pt, 1.0])[:3] - target))
    if miss > 0.02:
        ctx.warn("%s %s cannot reach the target at frame %g: it stops %.2f studs short (it points at it)" % (rig, eff, at, miss))
    ctx.touched(rig, at, op)


def op_interp(clip, rig, op, ctx):
    interp = str(op.get("interp") or "").lower()
    if interp not in INTERPS:
        raise AFError("E_BAD_INPUT", "interp must be one of %s" % ", ".join(INTERPS), fix='{"op": "set_key_interp", "frame": 10, "interp": "linear"}')
    keys = clip["rigs"][rig]["keys"]
    frames = op.get("frames") if op.get("frames") is not None else [op.get("frame")]
    for f in frames:
        if f is None:
            raise AFError("E_BAD_INPUT", "set_key_interp needs a frame", fix='{"op": "set_key_interp", "frame": 10, "interp": "linear"}')
        i = key_index(keys, float(f))
        if i is None:
            near = sorted(keys, key=lambda k: abs(float(k["f"]) - float(f)))[:4]
            raise AFError("E_BAD_INPUT", "%s %s has no key at frame %g" % (clip["id"], rig, float(f)), clip=clip["id"],
                          fix="keys near it: " + ", ".join("%g" % float(k["f"]) for k in sorted(near, key=lambda k: float(k["f"]))))
        keys[i]["interp"] = interp


def _find_marker(L, name, frame=None, required=True):
    c = [m for m in L if str(m.get("name", "")).lower() == name.lower()]
    if frame is not None:
        c = sorted((m for m in c if abs(float(m["frame"]) - float(frame)) <= 0.51), key=lambda m: abs(float(m["frame"]) - float(frame)))[:1]
    if len(c) == 1:
        return c[0]
    if not required:
        return None
    have = ", ".join("%s@%g" % (m["name"], float(m["frame"])) for m in L) or "none"
    if not c:
        raise AFError("E_BAD_INPUT", "no marker %s%s" % (name, "" if frame is None else " at frame %g" % float(frame)), fix="markers: " + have)
    raise AFError("E_BAD_INPUT", "%d markers named %s: say which with its frame" % (len(c), name), fix="markers: " + have)


def op_marker(clip, op, ctx):
    action = str(op.get("action") or ("move" if op.get("to") is not None else "add")).lower()
    name = str(op.get("name") or "").strip()
    if not name:
        raise AFError("E_BAD_INPUT", "a marker op needs a name", fix='{"op": "marker", "action": "add", "name": "Hit", "frame": 10}')
    n = float(clip["frames"])

    def fr(v, what):
        if v is None:
            raise AFError("E_BAD_INPUT", "marker %s needs '%s'" % (action, what), fix='{"op": "marker", "action": "move", "name": "%s", "to": 11}' % name)
        f = round(float(v), 3)
        if not -1e-6 <= f <= n + 1e-6:
            raise AFError("E_BAD_INPUT", "%s %g is outside %s (0-%g)" % (what, f, clip["id"], n), clip=clip["id"])
        return f
    lists = [clip.setdefault("markers", [])] + [r["markers"] for rn, r in sorted(clip["rigs"].items())
                                                if isinstance(r.get("markers"), list) and rn not in ctx.locked]
    if action == "add":
        f = fr(op.get("frame"), "frame")
        for L in lists:
            L.append({"frame": f, "name": name, "value": str(op.get("value", ""))})
            L.sort(key=lambda m: (float(m["frame"]), m["name"]))
        ctx.marker_frames += [f]
    elif action in ("move", "delete"):
        old = float(_find_marker(lists[0], name, op.get("frame"))["frame"])
        to = fr(op.get("to"), "to") if action == "move" else None
        for L in lists:
            mk = _find_marker(L, name, old, required=False)
            if mk is None:
                continue
            if action == "move":
                mk["frame"] = to
                L.sort(key=lambda m: (float(m["frame"]), m["name"]))
            else:
                L.remove(mk)
        ctx.marker_frames += [old] + ([to] if to is not None else [])
    else:
        raise AFError("E_BAD_INPUT", "marker action must be add, move or delete", fix='{"op": "marker", "action": "move", "name": "Hit", "to": 11}')


def op_event(clip, op, ctx):
    kind = op.get("kind")
    if kind not in ("sound", "vfx"):
        raise AFError("E_BAD_INPUT", "an event op needs kind sound or vfx", fix='{"op": "event", "kind": "sound", "marker": "Hit", "sound": "rbxasset://sounds/swordslash.wav"}')
    L = clip.setdefault("_events", {"sound": [], "vfx": []}).setdefault(kind, [])
    action = str(op.get("action") or "add").lower()
    fields = {k: v for k, v in op.items() if k not in ("op", "kind", "action", "index", "rig")}
    for k in ("volume", "pitch"):
        if k in fields:
            fields[k] = float(fields[k])
            if not 0 <= fields[k] <= 10:
                raise AFError("E_BAD_INPUT", "%s must be within 0..10" % k)
    if action == "add":
        what = "sound" if kind == "sound" else "effect"
        if not fields.get("marker") or not (fields.get(what) or fields.get("name")):
            raise AFError("E_BAD_INPUT", "a %s event needs a marker and a %s" % (kind, what), fix='{"op": "event", "kind": "%s", "marker": "Hit", "%s": "..."}' % (kind, what))
        if kind == "sound":
            fields.setdefault("volume", 0.5)
            fields.setdefault("pitch", 1.0)
        if fields["marker"] not in {m["name"] for m in clip.get("markers", [])}:
            ctx.warn("no marker '%s' in %s yet: the %s event fires once you add it" % (fields["marker"], clip["id"], kind))
        L.append(fields)
        return
    i = op.get("index")
    if i is None:
        c = [x for x, e in enumerate(L) if all(e.get(k) == v for k, v in fields.items())]
        i = c[0] if len(c) == 1 else None
    if i is None or not 0 <= int(i) < len(L):
        raise AFError("E_BAD_INPUT", "which %s event? give its index (0-%d)" % (kind, len(L) - 1), fix="af show %s   (events)" % clip["id"])
    if action == "update":
        L[int(i)].update(fields)
    elif action == "delete":
        L.pop(int(i))
    else:
        raise AFError("E_BAD_INPUT", "event action must be add, update or delete")


HANDLERS = {"rotate": op_rotate, "move_root": op_move_root, "ik": op_ik, "set_key_interp": op_interp, "marker": op_marker, "event": op_event}


class _Ctx:
    def __init__(self, clip, locked):
        self.clip, self.locked, self.warnings, self.marker_frames, self.windows = clip, set(locked or ()), [], [], {}
        self._rigs = {}

    def rig(self, r):
        if r not in self._rigs:
            self._rigs[r] = C.checked_rig(self.clip, r)
        return self._rigs[r]

    def warn(self, msg):
        self.warnings.append(msg)

    def touched(self, rig, at, op):
        self.windows.setdefault(rig, []).append([at, float(op.get("falloff", 4) if op.get("falloff") is not None else 4)])


def check_ops(ops):
    """ops (a list, one op, {"ops": [...]}, or JSON text) -> a list of op dicts, or a teaching error"""
    if isinstance(ops, (str, bytes)):
        try:
            ops = json.loads(ops)
        except ValueError as e:
            raise AFError("E_BAD_INPUT", "the ops are not valid JSON: %s" % e, fix="af edit <clip> --ops '%s'" % EXAMPLE)
    if isinstance(ops, dict):
        ops = [ops] if "op" in ops else ops.get("ops")
    if not isinstance(ops, list) or not ops:
        raise AFError("E_BAD_INPUT", "no ops given", fix="af edit <clip> --ops '%s'" % EXAMPLE)
    for i, op in enumerate(ops):
        if not isinstance(op, dict) or op.get("op") not in OPS:
            raise AFError("E_BAD_INPUT", "op %d: unknown op %r" % (i, op.get("op") if isinstance(op, dict) else op), fix="ops: " + ", ".join(OPS))
    return ops


def _rigs_of(clip, op, ctx):
    r = op.get("rig")
    if r in (None, "", "both", "all"):
        rigs = [x for x in sorted(clip["rigs"]) if x not in ctx.locked]
        if not rigs:
            raise AFError("E_KEEP_LOCKED", "every rig of %s is graded KEEP" % clip["id"], clip=clip["id"], cause="KEEP clips stay exactly as they are")
        return rigs, True
    if r not in clip["rigs"]:
        raise AFError("E_BAD_INPUT", "%s has no %s keys" % (clip["id"], r), clip=clip["id"], fix="rigs: " + ", ".join(sorted(clip["rigs"])))
    if r in ctx.locked:
        raise AFError("E_KEEP_LOCKED", "%s %s is graded KEEP and is never changed" % (clip["id"], r), clip=clip["id"],
                      cause="KEEP clips stay exactly as they are", fix="edit the other rig (--rig %s)" % ("R6" if r == "R15" else "R15"))
    return [r], False


def apply(clip, ops, locked=()):
    """the clip with the ops applied (a copy; nothing saved). locked: rigs that must not change (graded KEEP).
    Warnings land in out["_warnings"], the edited windows in out["_windows"], events (when given) in out["_events"]."""
    ops = check_ops(ops)
    out = C.clone(clip)
    ctx = _Ctx(out, locked)
    for op in ops:
        kind = op["op"]
        if kind not in RIG_OPS:
            HANDLERS[kind](out, op, ctx)
            continue
        rigs, implicit = _rigs_of(out, op, ctx)
        done, first = 0, None
        for rig in rigs:
            try:
                HANDLERS[kind](out, rig, op, ctx)
                done += 1
            except AFError as e:
                if not (implicit and (e.data or {}).get("skippable")):
                    raise
                first = first or e
                ctx.warn("%s: skipped on %s (%s)" % (kind, rig, e.message))
        if not done and first:
            raise first
    out["_warnings"], out["_windows"] = ctx.warnings, ctx.windows
    if ctx.marker_frames:
        out["_marker_frames"] = sorted(set(ctx.marker_frames))
    return out


# ------------------------------------------------------------------------------------------------ what changed
def changed_frames(old, new, step=0.25, tol_deg=0.01, tol_pos=1e-4):
    """{rig: [frames whose pose changed]} (sampled every quarter frame), plus "markers": [frames] when markers moved"""
    out = {}
    for rig in sorted(new["rigs"]):
        if rig in old["rigs"] and json.dumps(old["rigs"][rig], sort_keys=True, default=str) == json.dumps(new["rigs"][rig], sort_keys=True, default=str):
            continue
        ta, tb = C.Track(old, rig), C.Track(new, rig)
        n = C.meta(new, rig)["frames"]
        parts = sorted(set(ta.parts) | set(tb.parts))
        frs = []
        for i in range(int(round(n / step)) + 1):
            f = i * step
            for p in parts:
                A = ta.transform(p, f) if p in ta.parts else np.eye(4)
                B = tb.transform(p, f) if p in tb.parts else np.eye(4)
                if RG.angle_deg(A[:3, :3], B[:3, :3]) > tol_deg or np.linalg.norm(A[:3, 3] - B[:3, 3]) > tol_pos:
                    frs.append(f)
                    break
        if frs:
            out[rig] = frs
    if new.get("_marker_frames"):
        out["markers"] = new["_marker_frames"]
    return out


def gate_summary(g):
    if not g:
        return None
    return {"ok": g["ok"], "version": g.get("version"), "fails": ["%s:%s" % (f["rig"], f["gate"]) for f in g.get("fails", [])],
            "rigs": {r: {k: {"ok": v["ok"], "value": v.get("value"), "frames": v.get("frames", ""), "why": v.get("why", "")}
                         for k, v in rr["gates"].items()} for r, rr in g.get("rigs", {}).items()}}


def gate_diff(a, b):
    """lines like 'R15 jitter: FAIL 13 -> FAIL 11' for every gate whose result changed"""
    out = []
    fmt = lambda row: "%s %s" % ("ok" if row["ok"] else "FAIL", row.get("value"))
    for rig, rb in (b or {}).get("rigs", {}).items():
        ga = ((a or {}).get("rigs", {}).get(rig) or {}).get("gates", {})
        for name, row in rb["gates"].items():
            old = ga.get(name)
            if old is None:
                out.append("%s %s: new, %s" % (rig, name, fmt(row)))
            elif old["ok"] != row["ok"] or old.get("value") != row.get("value"):
                out.append("%s %s: %s -> %s" % (rig, name, fmt(old), fmt(row)))
    return out


def describe(ops):
    def one(op):
        k = op["op"]
        rig = (" " + op["rig"]) if op.get("rig") else ""
        if k == "rotate":
            return "rotate %s %s @%s%s" % (op.get("joint"), op.get("rotate") or ("rotvec %s" % (op.get("rotvec"),)), op.get("frame"), rig)
        if k == "move_root":
            return "move_root %s @%s%s" % (op.get("offset"), op.get("frame"), rig)
        if k == "ik":
            return "ik %s -> %s @%s%s" % (op.get("effector"), op.get("target"), op.get("frame"), rig)
        if k == "marker":
            return "marker %s %s%s%s" % (op.get("action") or ("move" if op.get("to") is not None else "add"), op.get("name"),
                                         (" @%s" % op["frame"]) if op.get("frame") is not None else "",
                                         (" -> %s" % op["to"]) if op.get("to") is not None else "")
        if k == "event":
            return "event %s %s" % (op.get("kind"), op.get("action") or "add")
        return "interp %s @%s%s" % (op.get("interp"), op.get("frame", op.get("frames")), rig)
    return "edit: " + "; ".join(one(o) for o in ops)[:300]


# ------------------------------------------------------------------------------------------------ the Library side
def edit_clip(cid, ops, note="", by="agent", dry_run=False):
    """the clip's current version + ops -> a new version (KEEP refuses), gates re-run and recorded. Event-only ops change the
    manifest's events and make no version. dry_run: say what would change, save nothing."""
    from ..gates import auto
    from ..library import store
    cid = store.resolve(cid)
    ops = check_ops(ops)
    m = C.manifest(cid)
    if m.get("grade") == "KEEP":
        raise AFError("E_KEEP_LOCKED", "%s is graded KEEP and is never changed" % cid, clip=cid,
                      cause="KEEP clips stay exactly as they are", fix='af grade %s FIX "reason"   (only if the owner says so)' % cid)
    locked = sorted(r for r, g in (m.get("grade_rigs") or {}).items() if g == "KEEP")
    old = C.load(cid)
    old["_events"] = copy.deepcopy(m.get("events") or {"sound": [], "vfx": []})
    new = apply(old, ops, locked)
    motion = any(op["op"] != "event" for op in ops)
    if motion and new.get("air"):            # a moved arm moves the release or the catch: the prop's flight follows it
        from ..keypose import air as AIR
        if AIR.reapply(new, [r for r in sorted(new["rigs"]) if r not in locked]):
            new.setdefault("_warnings", []).append("the prop's flight was computed again from the hands")
    res = {"clip": cid, "parent": old["_version"], "version": old["_version"], "ops": ops, "warnings": new.pop("_warnings", []),
           "windows": new.pop("_windows", {}), "changed_frames": changed_frames(old, new) if motion else {}, "gates": None,
           "gates_changed": [], "locked_rigs": locked}
    new.pop("_marker_frames", None)
    events = new.pop("_events", None)
    if dry_run:
        res["dry_run"] = True
        return res
    if motion:
        before = C.read_json(os.path.join(paths.clip_dir(cid), "gates.json"))
        if not before or before.get("version") != old["_version"]:
            before = auto.run(old)
        new["history"] = (list(new.get("history") or []) + [{"step": "edit", "by": by, "when": C.now(), "ops": ops}])[-50:]
        v = store.add_version(new, by, note or describe(ops), extra={"engine": "edit", "ops": ops})
        g = auto.run(C.load(cid, v))
        store.record_gates(cid, g)
        res.update(version=v, gates=gate_summary(g), gates_changed=gate_diff(before, g))
    if events is not None and events != old["_events"]:
        store.update(cid, events=events)
        res["events"] = events
    return res


def pose_info(clip, rig, frame):
    """what an editor (or an AI) needs to plan an edit at one frame: joints with their local angles, where the hands and feet are"""
    rg = C.checked_rig(clip, rig)
    tr = C.Track(clip, rig)
    T = tr.pose(float(frame))
    W = RG.fk(rg, T)
    joints = [{"joint": j["name"], "part": j["part1"], "parent": j["part0"],
               "angles": [round(x, 2) for x in euler_xyz(local_turn(j, T.get(j["part1"], np.eye(4))))]}
              for j in rg["joints"] if j.get("c0") is not None]
    keys = [float(k["f"]) for k in clip["rigs"][rig]["keys"]]
    return {"rig": rig, "frame": float(frame), "joints": joints,
            "effectors": {e: [round(float(x), 3) for x in p] for e, p in effectors_at(rg, W).items()},
            "root": [round(float(x), 3) for x in W[RG.ROOT_BONE[rig]][:3, 3]],
            "keys_near": [f for f in keys if abs(f - float(frame)) <= 2.0], "markers": C.meta(clip, rig)["markers"]}
