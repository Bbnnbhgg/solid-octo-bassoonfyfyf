"""What the review screen draws: per-frame part matrices for the box renderer (cached per clip, version, rig, step), the gate rows
with their failing frames as numbers, and reference video frames as PNG (cropped like the contact sheets)."""
import collections
import io
import json
import math
import os
import re
import threading

import numpy as np

from ..core import clip as C, paths, rigs as RG
from ..core.errors import AFError
from ..editors import edit_math as EM
from ..render import reference
from .base import LIBRARY
import joint_check as JC  # noqa: E402
import rules_check as RC  # noqa: E402

_LOCK = threading.Lock()
_REF_LOCK = threading.Lock()          # one reference read / ffmpeg extraction at a time
_FRAMES = collections.OrderedDict()   # (clip, version, rig, step, stamp) -> JSON bytes
_PNG = collections.OrderedDict()      # (clip, version, rig, frame, height, stamp) -> PNG bytes
_REF = {}                             # (clip, version, rig, stamp) -> reference dict or None
CAP = {"frames": 24, "png": 800}


def _get(cache, key):
    with _LOCK:
        v = cache.get(key)
        if v is not None:
            cache.move_to_end(key)
        return v


def _put(cache, key, value, cap):
    with _LOCK:
        cache[key] = value
        cache.move_to_end(key)
        while len(cache) > cap:
            cache.popitem(last=False)


def invalidate(cid):
    with _LOCK:
        for cache in (_FRAMES, _PNG, _REF):
            for k in [k for k in cache if k[0] == cid]:
                del cache[k]


def _stamp(cid):
    """changes whenever the manifest or the gates change (a new version, a re-run of the gates)"""
    d = paths.clip_dir(cid)
    return tuple(int(os.path.getmtime(p) * 1000) if os.path.exists(p) else 0
                 for p in (os.path.join(d, "manifest.json"), os.path.join(d, "gates.json")))


def pick_rig(clip, rig=None):
    if rig:
        if rig not in clip["rigs"]:
            raise AFError("E_BAD_INPUT", "%s has no %s keys" % (clip["id"], rig), clip=clip["id"], fix="rigs: " + ", ".join(sorted(clip["rigs"])))
        return rig
    return "R15" if "R15" in clip["rigs"] else sorted(clip["rigs"])[0]


def parse_frames(text):
    """a gate's frames text ('1-2, 16, 18-19' or 'LeftShoulder twist 0-1, 7-16') -> sorted whole frames"""
    out = set()
    for a, b in re.findall(r"(\d+(?:\.\d+)?)(?:\s*-\s*(\d+(?:\.\d+)?))?", text or ""):
        lo, hi = float(a), float(b) if b else float(a)
        out.update(range(int(math.floor(lo)), int(math.ceil(hi)) + 1))
    return sorted(out)


def gates_view(g, rig=None):
    """gates.json -> rows for the screen (no bulky summaries), each failing gate's frames as numbers ("bad")"""
    if not g:
        return None
    rigs = {}
    for r, rr in g.get("rigs", {}).items():
        if rig and r != rig:
            continue
        rows = {}
        for name, row in rr.get("gates", {}).items():
            rows[name] = {k: row.get(k) for k in ("ok", "value", "limit", "frames", "why", "fix", "info", "allowed", "sink", "note", "warn", "kept", "accepted")
                          if k in row}
            rows[name]["bad"] = [] if row.get("ok") else parse_frames(row.get("frames"))
        rigs[r] = {"ok": rr.get("ok"), "gates": rows, "frames": rr.get("frames")}
    return {"ok": g.get("ok"), "version": g.get("version"), "when": g.get("when"), "fails": g.get("fails", []), "rigs": rigs,
            "accepted": g.get("accepted", []), "warnings": g.get("warnings", [])}


def _round(M, nd=4):
    return [round(float(x), nd) for x in np.asarray(M).reshape(-1)]


def build(clip, rig, step=0.5):
    """the frames payload of one rig (see README.md: GET /api/clip/<id>/frames)"""
    mt = C.meta(clip, rig)
    n = float(mt["frames"])
    rg = C.checked_rig(clip, rig)
    tr = C.Track(clip, rig)
    frs = [round(i * step, 4) for i in range(int(math.floor(n / step + 1e-6)) + 1)]
    if frs[-1] < n - 1e-6:
        frs.append(n)
    joints = [j for j in rg["joints"] if j.get("c0") is not None]
    prop_parts = (rg.get("prop") or {}).get("parts", [])
    tool_col = {"tool:" + q["name"]: list(q.get("color", (150, 150, 150))) for q in prop_parts}
    sizes, colors, attach, samples = {}, {}, {}, []
    local = {j["name"]: [] for j in joints}
    for f in frs:
        T = tr.pose(f)
        W = RG.fk(rg, T)
        parts = {}
        for name, (M, size) in RC.part_boxes(rg, W).items():
            parts[name] = _round(M)
            if name not in sizes:
                sizes[name] = _round(size)
                colors[name] = tool_col.get(name) or list(JC.colour(name))
        samples.append({"f": f, "parts": parts})
        for j in joints:
            local[j["name"]].append(EM.euler_xyz(EM.local_turn(j, T.get(j["part1"], np.eye(4)))))
    jparts = {j["part0"] for j in joints} | {j["part1"] for j in joints}
    for q in prop_parts:                       # tool parts ride on the part they are welded to (the Handle)
        attach["tool:" + q["name"]] = q["name"] if q["name"] in jparts else q.get("with", "Handle")
    for name, L in local.items():
        local[name] = np.round(np.degrees(np.unwrap(np.radians(np.array(L)), axis=0)), 2).tolist()
    ref = mt["reference"] or None
    return {"clip": clip["id"], "version": clip["_version"], "rig": rig, "rigs": sorted(clip["rigs"]), "fps": float(clip["fps"]),
            "frames": n, "loop": mt["loop"], "step": step, "floor": -float(rg["rootHeight"]), "parts": sizes, "colors": colors,
            "attach": attach, "samples": samples, "markers": mt["markers"],
            "keys": [{"f": float(k["f"]), "interp": k.get("interp", "hermite"), "tags": k.get("tags", [])} for k in clip["rigs"][rig]["keys"]],
            "joints": [{"name": j["name"], "part0": j["part0"], "part1": j["part1"], "c0": _round(JC.cf(j["c0"]), 6),
                        "c1": _round(JC.cf(j["c1"]), 6), "prop": bool(j.get("prop"))} for j in joints],
            "local": local, "effectors": {e: {"part": ch[-1], "point": EM.effector_point(rg, ch[-1]).tolist()} for e, ch in EM.LIMBS[rig].items()},
            "prop": clip.get("prop"), "reference": {"has": bool(ref), "start": (ref or {}).get("start"), "crop": (ref or {}).get("crop")}}


def frames(cid, rig=None, step=0.5, version=None):
    """the frames payload as JSON bytes, cached; with the clip's gate rows, events and version list"""
    with LIBRARY.read():
        return _frames(cid, rig, step, version)


def _frames(cid, rig, step, version):
    m = C.manifest(cid)
    v = int(version or m["current"])
    step = float(min(max(float(step), 0.25), 2.0))
    key = (cid, v, rig, step, _stamp(cid))
    hit = _get(_FRAMES, key)
    if hit is not None:
        return hit
    clip = C.load(cid, v)
    rig = pick_rig(clip, rig)
    data = build(clip, rig, step)
    g = C.read_json(os.path.join(paths.clip_dir(cid), "gates.json"))
    data["gates"] = gates_view(g) if g and g.get("version") == v else None
    data["gates_stale"] = bool(g) and g.get("version") != v
    data.update(current=m.get("current"), grade=m.get("grade"), grade_rigs=m.get("grade_rigs") or {},
                events=m.get("events") or {"sound": [], "vfx": []}, versions=[x["v"] for x in m.get("versions", [])])
    body = json.dumps(data, separators=(",", ":"), default=str).encode("utf-8")
    _put(_FRAMES, key, body, CAP["frames"])
    return body


def _reference(cid, v, rig):
    key = (cid, v, rig, _stamp(cid))
    if key not in _REF:
        clip = C.load(cid, v)
        _REF[key] = C.meta(clip, pick_rig(clip, rig))["reference"] or None
    return _REF[key]


def ref_png(cid, frame, rig=None, version=None, height=0):
    """one reference video frame for clip frame `frame` (video frame = start + frame), cropped, as PNG bytes"""
    with LIBRARY.read():
        m = C.manifest(cid)
        v = int(version or m["current"])
        k = int(round(float(frame)))
        key = (cid, v, rig, k, int(height or 0), _stamp(cid))
        hit = _get(_PNG, key)
        if hit is not None:
            return hit
        ref = _reference(cid, v, rig)
    if not ref:
        raise AFError("E_NO_SOURCE", "%s has no reference video" % cid, clip=cid, fix="af show %s   (source.reference)" % cid)
    with _REF_LOCK:
        vf = reference.at(dict(ref, start=ref.get("start") or 0), k)
        img = reference.frame(ref, vf if vf is not None else int(ref["end"]))       # the video's move is over: its last frame stays
    if img is None:
        raise AFError("E_NO_SOURCE", "reference frame %d of %s is not available" % (k, cid), clip=cid, frames=str(k))
    if ref.get("crop"):
        img = img.crop(tuple(int(x) for x in ref["crop"]))
    if height and img.size[1] != int(height):
        s = int(height) / img.size[1]
        img = img.resize((max(1, int(img.size[0] * s)), int(height)))
    buf = io.BytesIO()
    img.save(buf, "PNG", compress_level=1)
    data = buf.getvalue()
    _put(_PNG, key, data, CAP["png"])
    return data
