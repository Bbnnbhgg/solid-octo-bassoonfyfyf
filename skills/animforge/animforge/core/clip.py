"""The canonical clip: what every stage reads and writes (schema documented in docs/SPEC.md).

A clip version is one JSON file, Library\\<pack>\\<clip>\\versions\\vNNN\\clip.json:

    {"schema": "animforge.clip/1", "id": "Example/SwordSlash", "name": "SwordSlash", "fps": 30, "frames": 25, "loop": false,
     "priority": "Action", "markers": [{"frame": 12, "name": "Hit", "value": ""}], "attributes": {...}, "prop": "props/blade.json",
     "rigs": {"R6": {"keys": [{"f": 0, "interp": "hermite", "tags": ["key"], "pose": {"Torso": {"q": [w, x, y, z], "p": [x, y, z]},
                                                                                       "Head": {"q": [...]}, ...}}, ...]},
              "R15": {...}}}

Poses are joint Transforms (Pose.CFrame), keyed full-body ("pose to pose"). Each key says how to get to the next one:
  linear    Studio's own Linear easing (rotation slerped, position lerped): imported KeyframeSequences are exact this way
  constant  hold until the next key
  hermite   smooth curves through the keys (PCHIP slopes: no overshoot, eases in and out of every extreme)
Tags shape the hermite curve at a key: "hold" (arrive and leave with no speed), "sharp_in" (arrive at full speed: a strike that
lands without slowing), "sharp_out" (leave at full speed). Other tags only describe the key: "key", "breakdown", "contact", "hit".
"""
import copy
import datetime
import json
import os
import time
import shutil

import numpy as np

from . import paths, rigs
from .errors import AFError

SCHEMA = "animforge.clip/1"


# ------------------------------------------------------------------------------------------------ files
def version_dir(clip_id, v):
    return os.path.join(paths.clip_dir(clip_id), "versions", "v%03d" % int(v))


def manifest_path(clip_id):
    return os.path.join(paths.clip_dir(clip_id), "manifest.json")


def read_json(p, default=None):
    if not os.path.exists(p):
        return default
    with open(p, encoding="utf8") as f:
        return json.load(f)


def write_json(p, data, indent=1):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = "%s.%d.tmp" % (p, os.getpid())
    with open(tmp, "w", encoding="utf8") as f:
        json.dump(data, f, indent=indent, default=_jsonable)
    for i in range(40):           # Windows refuses to replace a file another process is reading at that moment: wait and retry
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            if i == 39:
                raise
            time.sleep(0.05 * (1 + i // 10))


def _jsonable(o):
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    raise TypeError(type(o))


def manifest(clip_id):
    m = read_json(manifest_path(clip_id))
    if m is None:
        raise AFError("E_NO_CLIP", "no clip '%s' in the Library" % clip_id, clip=clip_id,
                      fix='af find "%s"   (or af list to see every clip id)' % clip_id.split("/")[-1])
    return m


def exists(clip_id):
    return os.path.exists(manifest_path(clip_id))


def load(clip_id, version=None):
    m = manifest(clip_id)
    v = int(version or m["current"])
    c = read_json(os.path.join(version_dir(clip_id, v), "clip.json"))
    if c is None:
        raise AFError("E_NO_VERSION", "%s has no version %s" % (clip_id, v), clip=clip_id, fix="af versions %s" % clip_id)
    c["_version"] = v
    return c


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def save_version(clip, by, note="", make_current=True, extra=None, force=False):
    """write clip as a new version; returns its number. KEEP clips are never changed unless force (the owner's override)."""
    cid = clip["id"]
    m = read_json(manifest_path(cid))
    if m is None:
        raise AFError("E_NO_CLIP", "create the clip first (library.create)", clip=cid)
    if make_current and m.get("grade") == "KEEP" and not force and m.get("versions"):
        raise AFError("E_KEEP_LOCKED", "%s is graded KEEP and is never changed" % cid, clip=cid,
                      cause="KEEP clips stay exactly as they are", fix='af grade %s FIX "reason"   (only if the owner says so)' % cid)
    keep_rigs = [r for r, g in (m.get("grade_rigs") or {}).items() if g == "KEEP"]
    if make_current and keep_rigs and not force and m.get("versions"):
        old = load(cid)
        for r in keep_rigs:
            if json.dumps(old["rigs"].get(r), sort_keys=True) != json.dumps(clip["rigs"].get(r), sort_keys=True, default=_jsonable):
                raise AFError("E_KEEP_LOCKED", "%s %s is graded KEEP and is never changed" % (cid, r), clip=cid,
                              cause="the new version changes the KEEP rig's keys", fix="copy the %s keys from v%s unchanged" % (r, old["_version"]))
    v = 1 + max([x["v"] for x in m.get("versions", [])] or [0])
    c = {k: val for k, val in clip.items() if not k.startswith("_")}
    c["schema"] = SCHEMA
    write_json(os.path.join(version_dir(cid, v), "clip.json"), c, indent=None)
    entry = {"v": v, "created": now(), "by": by, "note": note, "parent": clip.get("_version")}
    entry.update(extra or {})
    m.setdefault("versions", []).append(entry)
    if make_current:
        m["current"] = v
    write_json(manifest_path(cid), m)
    return v


def restore(clip_id, v, force=False):
    """make an older version current again (kept as a new version, so history is never lost)"""
    c = load(clip_id, v)
    return save_version(c, "restore", "restored v%03d" % int(v), force=force)


def copy_files(src_dir, dst_dir):
    os.makedirs(dst_dir, exist_ok=True)
    for n in os.listdir(src_dir):
        s = os.path.join(src_dir, n)
        if os.path.isfile(s):
            shutil.copy2(s, os.path.join(dst_dir, n))


# ------------------------------------------------------------------------------------------------ building clips
def pose_entry(T):
    """4x4 Transform -> {"q": [...], "p": [...]} (p only when it is not zero)"""
    T = np.asarray(T, float)
    e = {"q": [round(float(x), 7) for x in rigs.quat(T[:3, :3])]}
    if np.linalg.norm(T[:3, 3]) > 1e-7:
        e["p"] = [round(float(x), 6) for x in T[:3, 3]]
    return e


def entry_T(e):
    T = np.eye(4)
    T[:3, :3] = rigs.rot(e["q"])
    if "p" in e:
        T[:3, 3] = e["p"]
    return T


def keys_from_anim(anim):
    """a joint_check animation (KeyframeSequence poses, Linear between keyframes) -> linear full-body keys, exact"""
    fps = float(anim["fps"])
    times = sorted(set(round(float(t), 6) for J in anim["joints"].values() for t in J.get("t", anim["times"])) | set(anim["times"]))
    keys = []
    for t in times:
        pose = {}
        for part in anim["joints"]:
            pose[part] = pose_entry(rigs.JC.at(anim, part, t))
        keys.append({"f": round(t * fps, 4), "interp": "linear", "pose": pose})
    return keys


def frames_of(clip, rig=None):
    return int(meta(clip, rig)["frames"])


def meta(clip, rig=None):
    """length, loop, markers, attributes and reference of one rig: the clip's own, unless the rig overrides them
    (an imported pack can have R6 and R15 of different lengths)"""
    r = clip["rigs"].get(rig, {}) if rig else {}
    src = (clip.get("source") or {})
    return {"frames": float(r.get("frames", clip["frames"])), "loop": bool(r.get("loop", clip.get("loop"))),
            "markers": r.get("markers", clip.get("markers", [])), "attributes": dict(clip.get("attributes") or {}, **(r.get("attributes") or {})),
            "reference": r.get("reference", src.get("reference")), "priority": r.get("priority", clip.get("priority", "Action"))}


# ------------------------------------------------------------------------------------------------ curves
def _pchip(f, v, loop, period):
    n = len(f)
    s = np.zeros(n)
    for k in range(n):
        if loop and (k == 0 or k == n - 1):
            if n < 3:
                continue
            fl, vl, fk, vk, fr, vr = f[n - 2] - period, v[n - 2], f[0], v[0], f[1], v[1]
        elif k == 0 or k == n - 1:
            continue
        else:
            fl, vl, fk, vk, fr, vr = f[k - 1], v[k - 1], f[k], v[k], f[k + 1], v[k + 1]
        hl, hr = fk - fl, fr - fk
        if hl <= 0 or hr <= 0:
            continue
        dl, dr = (vk - vl) / hl, (vr - vk) / hr
        if dl * dr <= 0:
            continue
        w1, w2 = 2 * hr + hl, hr + 2 * hl
        s[k] = (w1 + w2) / (w1 / dl + w2 / dr)
    if loop:
        s[-1] = s[0]
    return s


def ease(v0, v1, b, s1, u):
    """one curve segment per channel, u in 0..1; b, s1 = start and end slopes times the segment length.
    A channel that stops at a key (slope 0: an extreme or a hold) also has no acceleration there, so it eases in and out
    ("slow in, slow out") and a joint never snaps around at its extreme (Rule 6). Otherwise a cubic Hermite."""
    v0, v1, b, s1 = (np.asarray(x, float) for x in (v0, v1, b, s1))
    D = v1 - v0
    z0, z1 = np.abs(b) < 1e-9, np.abs(s1) < 1e-9
    cubic = v0 + b * (u - 2 * u ** 2 + u ** 3) + D * (3 * u ** 2 - 2 * u ** 3) + s1 * (u ** 3 - u ** 2)
    Dp, Sp = D - b, s1 - b                                       # flat start: a + b u + d u^3 + e u^4
    e = Sp - 3 * Dp
    start = v0 + b * u + (Dp - e) * u ** 3 + e * u ** 4
    w = 1 - u                                                    # flat end: the same, run backwards from the end
    Dq, Sq = -D + s1, -b + s1
    e2 = Sq - 3 * Dq
    end = v1 - s1 * w + (Dq - e2) * w ** 3 + e2 * w ** 4
    both = v0 + b * (u - 6 * u ** 3 + 8 * u ** 4 - 3 * u ** 5) + D * (10 * u ** 3 - 15 * u ** 4 + 6 * u ** 5) + s1 * (-4 * u ** 3 + 7 * u ** 4 - 3 * u ** 5)
    return np.where(z0 & z1, both, np.where(z0, start, np.where(z1, end, cubic)))


class Track:
    """one rig's keys, ready to evaluate at any frame"""

    def __init__(self, clip, rig):
        self.clip, self.rig = clip, rig
        keys = clip["rigs"][rig]["keys"]
        if not keys:
            raise AFError("E_BAD_INPUT", "%s %s has no keys" % (clip["id"], rig), clip=clip["id"])
        self.keys = keys
        self.f = np.array([float(k["f"]) for k in keys])
        self.parts = sorted({p for k in keys for p in k["pose"]})
        mt = meta(clip, rig)
        self.loop = mt["loop"]
        self.period = mt["frames"]
        self.Q, self.P = {}, {}
        for part in self.parts:
            qs, ps, prev = [], [], None
            for k in keys:
                e = k["pose"].get(part) or {"q": [1, 0, 0, 0]}
                q = np.asarray(e["q"], float)
                if prev is not None and q @ prev < 0:
                    q = -q
                qs.append(q)
                prev = q
                ps.append(np.asarray(e.get("p", [0, 0, 0]), float))
            self.Q[part], self.P[part] = np.array(qs), np.array(ps)
        self._slopes()

    def _slopes(self):
        self.S = {}
        loop = self.loop and len(self.f) > 2 and abs(self.f[0]) < 1e-6 and abs(self.f[-1] - self.period) < 1e-6
        for part in self.parts:
            out = {}
            for ch, V in (("q", self.Q[part]), ("p", self.P[part])):
                si = np.stack([_pchip(self.f, V[:, i], loop, self.period) for i in range(V.shape[1])], 1)
                so = si.copy()
                for i, k in enumerate(self.keys):
                    tags = k.get("tags", ())
                    if "hold" in tags:
                        si[i] = so[i] = 0
                    if "sharp_in" in tags and i > 0:
                        si[i] = (V[i] - V[i - 1]) / max(self.f[i] - self.f[i - 1], 1e-6)
                        so[i] = 0
                    if "sharp_out" in tags and i + 1 < len(self.keys):
                        so[i] = (V[i + 1] - V[i]) / max(self.f[i + 1] - self.f[i], 1e-6)
                out[ch] = (si, so)
            self.S[part] = out

    def segment(self, fr):
        if fr <= self.f[0]:
            return 0, 0.0
        if fr >= self.f[-1]:
            return len(self.f) - 1, 0.0
        k = int(np.searchsorted(self.f, fr, "right") - 1)
        h = self.f[k + 1] - self.f[k]
        return k, (fr - self.f[k]) / h if h > 0 else 0.0

    def transform(self, part, fr):
        k, u = self.segment(fr)
        Q, P = self.Q[part], self.P[part]
        if u == 0.0 or k + 1 >= len(self.f):
            q, p = Q[k], P[k]
        else:
            mode = self.keys[k].get("interp", "hermite")
            if mode == "constant":
                q, p = Q[k], P[k]
            elif mode == "linear":
                q, p = rigs.slerp(Q[k], Q[k + 1], u), P[k] + u * (P[k + 1] - P[k])
            else:
                h = self.f[k + 1] - self.f[k]
                (qi, qo), (pi, po) = self.S[part]["q"], self.S[part]["p"]
                q = ease(Q[k], Q[k + 1], h * qo[k], h * qi[k + 1], u)
                p = ease(P[k], P[k + 1], h * po[k], h * pi[k + 1], u)
        T = np.eye(4)
        T[:3, :3] = rigs.rot(q)
        T[:3, 3] = p
        return T

    def pose(self, fr):
        return {part: self.transform(part, fr) for part in self.parts}

    def all_linear(self):
        return all(k.get("interp") == "linear" for k in self.keys[:-1])


def sample(clip, rig, rate=60.0):
    """the clip as joint_check / rules_check read a KeyframeSequence: {name, loop, length, fps, times, joints{part: t,pos,quat}}"""
    tr = Track(clip, rig)
    fps = float(clip["fps"])
    mt = meta(clip, rig)
    n = mt["frames"]
    if tr.all_linear():
        frs = list(tr.f)                                    # exact: these are the keyframes
    else:
        m = int(round(n / fps * rate))
        frs = sorted(set([round(i * n / m, 6) for i in range(m + 1)] + [float(x) for x in tr.f if 0 <= x <= n]))
    times = [fr / fps for fr in frs]
    joints = {}
    for part in tr.parts:
        P, Q = [], []
        prev = None
        for fr in frs:
            T = tr.transform(part, fr)
            q = rigs.quat(T[:3, :3])
            if prev is not None and q @ prev < 0:
                q = -q
            prev = q
            P.append(T[:3, 3].tolist())
            Q.append(q.tolist())
        joints[part] = {"t": times, "pos": P, "quat": Q}
    attrs = mt["attributes"]
    attrs["FPS"] = fps
    hits = [mk["frame"] for mk in mt["markers"] if mk["name"] == "Hit"]
    if hits and "HitFrame" not in attrs:
        attrs["HitFrame"] = float(hits[0])
    # markers carry their time too, as in the joint_check form (rules_check.main_contact sorts them by "time")
    markers = [dict(mk, time=float(mk["frame"]) / fps) for mk in mt["markers"]]
    return {"name": clip["name"], "loop": mt["loop"], "length": n / fps, "fps": fps, "source_frames": n,
            "attributes": attrs, "times": times, "joints": joints, "markers": markers, "priority": mt["priority"]}


def checked_rig(clip, rig):
    """the rig dict (with the clip's prop) the checks and renders need"""
    return rigs.rig_dict(rig, clip.get("prop"))


def world(clip, rig, fr, track=None):
    """part -> 4x4 in HumanoidRootPart space at frame fr"""
    tr = track or Track(clip, rig)
    return rigs.fk(checked_rig(clip, rig), tr.pose(fr))


def clone(clip):
    return copy.deepcopy({k: v for k, v in clip.items()})
