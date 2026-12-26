"""A match's video: which frames are matched, their pictures, and the camera of each (cam.py finds one; here they are carried from frame
to frame by the scenery). Heavy parts run side by side, one process a frame (_each)."""
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

import numpy as np
from PIL import Image

from ..core import mode, paths, rigs as RG
from ..core.errors import AFError
from . import cam as CAM, store as ST

WORKERS = mode.workers()

_POOL = None


def _each(fn, jobs, here=True):
    """[fn(*job)] side by side (the processes stay for the next call). here: one job alone runs in this process (else it gets a process
    with one thread: small matrices are twice as fast there)"""
    global _POOL
    jobs = list(jobs)
    if len(jobs) < 1 + here or WORKERS < 2:
        return [fn(*j) for j in jobs]
    old = {k: os.environ.get(k) for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")}
    os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")            # each process its own core
    try:
        _POOL = _POOL or ProcessPoolExecutor(WORKERS)
        return [t.result() for t in [_POOL.submit(fn, *j) for j in jobs]]
    except BrokenProcessPool:
        _POOL = None
        raise
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


# ------------------------------------------------------------------------------------------------ the key frames
def key_frames(sheet):
    """the clip frames to match, from a beat sheet -> {frame: beat name}: the first and last frame of every beat, and between them one at
    least every 6 frames (a beat longer than 2 seconds is a hold: its first frame and its middle)"""
    out, fps = {}, float((sheet.get("reference") or {}).get("fps") or 30)
    for b in sheet.get("beats") or []:
        a, z = (int(v) for v in b["frames"])
        n = 1 if z - a > 2 * fps else max(1, int(np.ceil((z - a) / 6.0))) if z - a > 1 else 0
        out.update({int(round(a + (z - a) * i / (n + 1 if n == 1 and z - a > 6 else max(n, 1)))): b["name"] for i in range(max(n, 1) + 1)})
    return out


def _beat(sheet, k):
    return next((b["name"] for b in reversed((sheet or {}).get("beats") or []) if b["frames"][0] <= k <= b["frames"][1]), "")


def begin(cid, sheet, rig="R6", prop=None, frames=None, front=0.0, f=None, by="af"):
    """a new match from a beat sheet (its video stretch and beats). frames: the key frames, when the beats' own don't fit"""
    r = sheet["reference"]
    ref = {"video": r["video"], "start": int(r["start"]), "end": int(r["end"]), "fps": r["fps"], "size": r.get("size")}
    n = ref["end"] - ref["start"]
    bad = [k for k in frames or [] if not 0 <= k <= n]
    if bad:
        raise AFError("E_BAD_INPUT", "frames %s are not in the clip (0 to %d)" % (", ".join(map(str, bad)), n), clip=cid)
    m = ST.new(cid, rig, prop, ref, {k: _beat(sheet, k) for k in frames} if frames else key_frames(sheet), front, f, by)
    if not ref["size"]:
        ref["size"] = [picture(m, 0).shape[i] for i in (1, 0)]
    return m


def more(m, frames, by="af"):
    """more key frames"""
    from ..stages import beatsheet as BS
    s = BS.load(ST.folder(m["clip"]))
    return ST.merge(m, {"frames": {str(k): {"beat": _beat(s, k)} for k in frames if str(k) not in m["frames"]}}, by)


# ------------------------------------------------------------------------------------------------ pictures
def _path(m, k):
    return os.path.join(ST.cache(m["clip"]), "f_%05d.png" % (int(m["reference"]["start"]) + int(k)))


def frames(m, log=lambda *a: None):
    from ..stages.beatsheet import _abs
    r = m["reference"]
    a, b = int(r["start"]), int(r["end"])
    d = ST.cache(m["clip"])
    if all(os.path.exists(os.path.join(d, "f_%05d.png" % v)) for v in range(a, b + 1)):
        return d
    os.makedirs(d, exist_ok=True)
    v = _abs(r["video"])
    if not v or not os.path.isfile(v):
        raise AFError("E_NO_SOURCE", "no video '%s'" % r["video"], clip=m["clip"])
    fps = float(r["fps"])
    c = subprocess.run([paths.ffmpeg(), "-v", "error", "-y", "-ss", "%.6f" % max(0.0, (a - .5) / fps), "-i", v, "-frames:v", str(b - a + 1),
                        "-fps_mode", "passthrough", "-start_number", str(a), os.path.join(d, "f_%05d.png")], capture_output=True, text=True, timeout=600)
    if not os.path.exists(os.path.join(d, "f_%05d.png" % a)):
        raise AFError("E_NO_SOURCE", "ffmpeg took no frames from %s: %s" % (r["video"], c.stderr[-300:]), clip=m["clip"])
    log("frames %d-%d of %s -> %s" % (a, b, os.path.basename(v), paths.rel(d)))
    return d


def picture(m, k):
    p = _path(m, k)
    if not os.path.exists(p):
        frames(m)
    with Image.open(p) as im:
        return np.asarray(im.convert("RGB"))


# ------------------------------------------------------------------------------------------------ the camera of every key frame
def _lines(path, hide, near, f):
    with Image.open(path) as im:
        r = CAM.from_lines(np.asarray(im.convert("RGB")), hide, near=near, f=f, **({"spread": (9.0, 9.0, 9.0)} if near else {}))
    return None if r is None else {k: r[k] for k in ("yaw", "pitch", "roll", "f", "share", "lines")}


def _links(ps, hs, f, size):
    """the camera's turn between each two neighbours of a run of frames (their files ps, what to leave out hs) -> [(turn, error in degrees)
    or None]"""
    def see(i, far):
        if (i, far) not in seen:
            with Image.open(ps[i]) as im:
                seen[i, far] = CAM.features(np.asarray(im.convert("RGB")), hs[i], far)
        return seen[i, far]
    seen, out = {}, []
    for i in range(len(ps) - 1):
        got = CAM.between(see(i, False), see(i + 1, False), f, size)
        turn = 0.0 if got is None else RG.angle_deg(got["R"], np.eye(3))
        if got is None or turn > 2.5 or got["agree"] < 25:                     # a fast camera also travels: trust the sky
            far = CAM.between(see(i, True), see(i + 1, True), f, size, tol=0.35)
            if far and far["agree"] >= (12 if got else 8):
                out.append((far["R"], .3 if far["agree"] >= 40 else 1.0))
                continue
        out.append(None if got is None else (got["R"], .12 if got["agree"] >= 60 else .3 if got["agree"] >= 25 else 2.0))
    return out


def _hide(F):
    """what is not scenery in a frame: the boxes given, or the character: the box round its marks, grown a little"""
    P = [p[:2] for v in (F.get("marks") or {}).values() for p in ([v] if np.isscalar(v[0]) else v)]
    if F.get("hide") or not P:
        return F.get("hide") or []
    lo, hi = np.min(P, 0), np.max(P, 0)
    g = .15 * float(max(hi - lo)) + 10
    return [[float(lo[0] - g), float(lo[1] - g), float(hi[0] + g), float(hi[1] + g)]]


def cameras(m, log=lambda *a: None, again=False):
    """every key frame's camera direction (map axes) and the lens, into m. A camera given by hand is kept and leads the others"""
    size, ks = m["reference"]["size"], ST.keys(m)
    F = {k: m["frames"][str(k)] for k in ks}
    hand = {k: F[k]["camera"] for k in ks if F[k].get("camera") and (F[k].get("camera_from") == "hand" or not again)}
    todo = [k for k in ks if k not in hand]
    if not todo and m.get("f"):
        return {k: F[k]["camera"] for k in ks}
    frames(m, log)
    hide = {k: _hide(F[k]) for k in ks}
    if not m.get("f"):
        r = [x for x in _each(_lines, [(_path(m, k), hide[k], None, None) for k in ks[:: max(1, len(ks) // 6)]]) if x]
        r.sort(key=lambda x: -x["share"])
        if not r or r[0]["share"] < .2:
            raise AFError("E_BAD_INPUT", "the video shows too few straight lines to find its lens", clip=m["clip"],
                          fix='give it in a marks file: {"f": 790} (pixels; a 70 degree view is height / 1.4) and "camera": [yaw, pitch, roll] per frame')
        m["f"] = round(float(np.median([x["f"] for x in r[:3]])), 1)
        log("lens: %.0f px (vertical view %.0f deg), lines used in %.0f%% of the edges" % (m["f"], 2 * np.degrees(np.arctan(size[1] / 2 / m["f"])), 100 * r[0]["share"]))
    f = m["f"]
    first = dict(zip(todo, _each(_lines, [(_path(m, k), hide[k], None, f) for k in todo])))
    allk = list(range(ks[0], ks[-1] + 1))
    near = lambda k: hide.get(k) or hide[min(ks, key=lambda q: abs(q - k))]
    pairs = list(zip(allk, allk[1:]))
    runs = [allk[i:i + 4] for i in range(0, len(allk) - 1, 3)]
    L = [x for r in _each(_links, [([_path(m, a) for a in r], [near(a) for a in r], f, size) for r in runs]) for x in r]
    links = {p: x for p, x in zip(pairs, L) if x}
    for p in pairs:
        if p not in links:
            log("frames %d-%d: too little scenery to follow the camera" % p)
    known = {k: (*c[:3], .1) for k, c in hand.items()}
    known.update({k: (r["yaw"], r["pitch"], r["roll"], .25 if r["share"] > .4 else .6 if r["share"] > .25 else 4.0) for k, r in first.items() if r})
    if not known:
        raise AFError("E_BAD_INPUT", "no key frame shows enough straight lines for its camera angle", clip=m["clip"], fix='give one: a marks file with "camera": [yaw, pitch, roll]')
    got = CAM.chain(links, known, allk)
    fine = dict(zip(todo, _each(_lines, [(_path(m, k), hide[k], (*got[k], f) if k in got else None, f) for k in todo])))
    for k in todo:
        c, r = got.get(k), fine[k]
        if r and r["share"] > .22 and (c is None or CAM.apart(CAM.matrix(*c), CAM.matrix(r["yaw"], r["pitch"], r["roll"])) < 6):
            c, how = (r["yaw"], r["pitch"], r["roll"]), "lines"
        elif c is not None:
            how = "chain"
        else:
            raise AFError("E_BAD_INPUT", "frame %d: no camera angle found" % k, clip=m["clip"], fix='a marks file with "frames": {"%d": {"camera": [yaw, pitch, roll]}}' % k)
        F[k]["camera"], F[k]["camera_from"] = [round(float(a), 2) for a in c], how
        log("camera f%d: yaw %.1f pitch %.1f roll %.1f (%s)" % (k, *c, how))
    return {k: F[k]["camera"] for k in ks}


def _camera(m, cam):
    return CAM.Cam(*cam, cx=m["reference"]["size"][0] / 2, cy=m["reference"]["size"][1] / 2)
