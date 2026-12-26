"""track: where the character is on every frame, and a smooth crop box around it.

    click given (job input.track_point at input.track_frame / track_time)   SAM 2.1 from that point (engines_env\\sam2\\run_sam2.py)
    no click                                                                  the largest moving region (camera motion removed by a
                                                                              homography, centre weighted) -> SAM 2.1 box + point
    SAM 2.1 missing or failing (or AF_TRACKER=motion)                         the moving region alone: boxes, no silhouette
Outputs: track.json (per frame: box, mask area, centroid, smooth crop; one union crop for sheets), masks.npz (SAM's bool masks),
track.png (frames with the mask outline, box and crop drawn: check it before trusting the timing).
"""
import json
import os
import subprocess

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d

from ..core import paths
from ..core.errors import AFError
from . import CACHE, stage
from .pipeline import FileLock

SAM_DIR = os.path.join(paths.ROOT, "engines_env", "sam2")
SAM_PY = os.path.join(SAM_DIR, ".venv", "Scripts", "python.exe")
SAM_RUN = os.path.join(SAM_DIR, "run_sam2.py")
SAM_WEIGHTS = os.path.join(SAM_DIR, "weights", "sam2.1-hiera-large")
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def sam_ready():
    return all(os.path.exists(p) for p in (SAM_PY, SAM_RUN, SAM_WEIGHTS))


def frame_path(fdir, n):
    return os.path.join(fdir, "f_%05d.png" % n)


def gray_small(fdir, nums, width=320):
    out = []
    for n in nums:
        g = cv2.imdecode(np.fromfile(frame_path(fdir, n), np.uint8), cv2.IMREAD_GRAYSCALE)
        s = width / g.shape[1]
        out.append(cv2.resize(g, (width, max(1, int(round(g.shape[0] * s)))), interpolation=cv2.INTER_AREA))
    return out, s


# ------------------------------------------------------------------------------------------------ motion (camera removed)
def static_pixels(gray):
    """pixels that never change (HUD, menus, letterbox); a mostly static frame means a locked camera"""
    static = np.asarray(gray, np.float32).std(0) < 3.0
    return static, bool(static.mean() > 0.5)


def camera_warp(prev, cur, orb, bf, feat=None):
    """homography taking prev onto cur (the background's motion), or None; feat masks where features may come from"""
    k1, d1 = orb.detectAndCompute(prev, feat)
    k2, d2 = orb.detectAndCompute(cur, feat)
    if d1 is None or d2 is None or len(k1) < 12 or len(k2) < 12:
        return None
    m = bf.match(d1, d2)
    if len(m) < 12:
        return None
    p1 = np.float32([k1[x.queryIdx].pt for x in m])
    p2 = np.float32([k2[x.trainIdx].pt for x in m])
    H, inl = cv2.findHomography(p1, p2, cv2.RANSAC, 3.0)
    return H if H is not None and inl is not None and inl.sum() >= 10 else None


def residual(gray, t, orb, bf, static=None, locked=False):
    """|frame t - frame t-1 warped by the camera|, 0 where the warp leaves the image and on static pixels (the HUD)"""
    h, w = gray[t].shape
    prev, valid = gray[t - 1].astype(np.float32), np.ones((h, w), np.float32)
    feat = None if static is None else (~static).astype(np.uint8) * 255
    H = None if locked else camera_warp(gray[t - 1], gray[t], orb, bf, feat)
    if H is not None:
        prev = cv2.warpPerspective(prev, H, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
        valid = cv2.warpPerspective(valid, H, (w, h), borderValue=0)
    r = cv2.GaussianBlur(np.abs(gray[t].astype(np.float32) - prev), (5, 5), 0) * (valid > 0.99)
    if static is not None:
        r[static] = 0
    return r


def motion_maps(gray):
    """per-frame camera-compensated residuals (frame 0 copies frame 1's)"""
    orb, bf = cv2.ORB_create(1000), cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    static, locked = static_pixels(gray)
    R = [residual(gray, t, orb, bf, static, locked) for t in range(1, len(gray))]
    return np.array([R[0]] + R), locked


def motion_region(R):
    """the character as the centre-weighted peak of the accumulated motion (its moving outline filled in) -> per-frame boxes in
    small-frame pixels, a prompt frame for SAM and a confidence"""
    T, h, w = R.shape
    acc = cv2.GaussianBlur(R.mean(0).astype(np.float32), (0, 0), max(2.0, w / 100))
    yy, xx = np.mgrid[0:h, 0:w]
    prior = np.exp(-0.5 * (((xx - 0.5 * w) / (0.3 * w)) ** 2 + ((yy - 0.55 * h) / (0.35 * h)) ** 2))
    py, px = np.unravel_index(np.argmax(acc * prior), acc.shape)
    if acc[py, px] <= 1.0:
        return None
    _, lab = cv2.connectedComponents((acc >= 0.4 * acc[py, px]).astype(np.uint8))
    comp = (lab == lab[py, px]).astype(np.uint8)
    flood = comp.copy()
    cv2.floodFill(flood, np.zeros((h + 2, w + 2), np.uint8), (0, 0), 1)        # holes = what the border flood cannot reach
    region = comp | (flood == 0)
    ys, xs = np.nonzero(region)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    mh, mw = int(0.6 * h), int(0.45 * h)                                       # a character is not the whole frame
    if y1 - y0 > mh:
        y0 = int(min(max(0, py - mh / 2), h - mh)); y1 = y0 + mh
    if x1 - x0 > mw:
        x0 = int(min(max(0, px - mw / 2), w - mw)); x1 = x0 + mw
    gx, gy = int(0.1 * (x1 - x0)), int(0.1 * (y1 - y0))
    X0, Y0, X1, Y1 = max(0, x0 - gx), max(0, y0 - gy), min(w, x1 + gx), min(h, y1 + gy)
    boxes, mass = [], []
    for t in range(T):
        sub = R[t, Y0:Y1, X0:X1]
        m = sub > max(25.0, float(np.percentile(sub, 95)))
        ys, xs = np.nonzero(m)
        boxes.append([X0 + xs.min(), Y0 + ys.min(), X0 + xs.max() + 1, Y0 + ys.max() + 1] if len(xs) >= 20 else None)
        mass.append(float(sub.sum()))
    share = float(acc[Y0:Y1, X0:X1].sum() / max(1e-6, acc.sum()))
    seen = sum(b is not None for b in boxes) / T
    return {"boxes": boxes, "mass": mass, "peak": [int(px), int(py)], "box": [int(x0), int(y0), int(x1), int(y1)],
            "share": round(share, 3), "seen": round(seen, 3), "confidence": round(min(0.8, 2.0 * share * seen), 2)}


# ------------------------------------------------------------------------------------------------ SAM 2.1
def run_sam(job, fdir, a, b, out, points=(), box=None, prompt_frame=None, timeout=1200):
    cmd = [SAM_PY, SAM_RUN, "--frames", fdir, "--start", str(a), "--end", str(b), "--out", os.path.join(out, "masks.npz")]
    if points:
        cmd += ["--points", ";".join("%d,%d" % (round(x), round(y)) for x, y in points)]
    if box is not None:
        cmd += ["--box", ",".join("%d" % round(v) for v in box)]
    if prompt_frame is not None:
        cmd += ["--prompt-frame", str(int(prompt_frame))]
    with FileLock(os.path.join(CACHE, "gpu.lock"), "the GPU", wait=1800, stale=1800, log=lambda m: job.log(m, "track")):
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout, cwd=SAM_DIR, creationflags=NOWIN)
    lines = [ln for ln in (r.stdout or "").splitlines() if ln.strip().startswith("{")]
    try:
        summ = json.loads(lines[-1]) if lines else {}
    except ValueError:
        summ = {}
    if r.returncode != 0 or not summ.get("ok") or not os.path.exists(os.path.join(out, "masks.npz")):
        raise AFError("E_ENGINE_FAILED", "SAM 2.1 failed: %s" % (summ.get("error") or "exit %d" % r.returncode),
                      cause=(r.stderr or "").strip()[-400:] or None, fix="af run ... --click x,y@frame   (or AF_TRACKER=motion)")
    return summ


# ------------------------------------------------------------------------------------------------ boxes and crops
def fill(boxes):
    """(T, 4) with NaN rows -> every row filled by linear interpolation between seen frames"""
    B = np.array(boxes, float)
    ok = np.isfinite(B).all(1)
    if not ok.any():
        return B, ok
    idx = np.arange(len(B))
    for c in range(4):
        B[:, c] = np.interp(idx, idx[ok], B[ok, c])
    return B, ok


def smooth_crops(B, W, H, pad, sigma):
    cx, cy = (B[:, 0] + B[:, 2]) / 2, (B[:, 1] + B[:, 3]) / 2
    size = np.maximum(B[:, 2] - B[:, 0], B[:, 3] - B[:, 1]) * (1 + 2 * pad)
    if len(B) > 2 and sigma > 0:
        cx, cy, size = (gaussian_filter1d(v, sigma, mode="nearest") for v in (cx, cy, size))
    size = np.clip(size, 16, min(W, H))
    x0 = np.clip(cx - size / 2, 0, W - size)
    y0 = np.clip(cy - size / 2, 0, H - size)
    return np.stack([x0, y0, x0 + size, y0 + size], 1).round(1)


def union_crop(B, ok, W, H, pad=0.1):
    """one box around the character on every frame (the sheets' reference row), about square"""
    b = B[ok] if ok.any() else B
    if len(b) >= 5:       # robust edges: a few frames with a long weapon trail or effect do not blow the box up
        x0, y0 = np.percentile(b[:, 0], 15), np.percentile(b[:, 1], 15)
        x1, y1 = np.percentile(b[:, 2], 85), np.percentile(b[:, 3], 85)
    else:
        x0, y0, x1, y1 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
    p = pad * max(x1 - x0, y1 - y0)
    x0, y0, x1, y1 = x0 - p, y0 - p, x1 + p, y1 + p
    w, h = x1 - x0, y1 - y0
    if w < h:
        x0, x1 = x0 - (h - w) / 2, x1 + (h - w) / 2
    else:
        y0, y1 = y0 - (w - h) / 2, y1 + (w - h) / 2
    w, h = min(W, x1 - x0), min(H, y1 - y0)
    x0, y0 = min(max(0, x0), W - w), min(max(0, y0), H - h)
    return [int(round(x0)), int(round(y0)), int(round(x0 + w)), int(round(y0 + h))]


def draw(fdir, nums, B, crops, masks, union, out, count=12, height=200):
    pick = list(range(len(nums))) if len(nums) <= count else [round(i * (len(nums) - 1) / (count - 1)) for i in range(count)]
    tiles = []
    for t in pick:
        img = cv2.imdecode(np.fromfile(frame_path(fdir, nums[t]), np.uint8), cv2.IMREAD_COLOR)
        if masks is not None:
            m = cv2.resize(masks[t].astype(np.uint8), (img.shape[1], img.shape[0]), interpolation=cv2.INTER_NEAREST)
            cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(img, cs, -1, (60, 255, 60), 1)
        cv2.rectangle(img, tuple(int(v) for v in B[t][:2]), tuple(int(v) for v in B[t][2:]), (0, 220, 255), 1)
        cv2.rectangle(img, tuple(int(v) for v in crops[t][:2]), tuple(int(v) for v in crops[t][2:]), (255, 220, 0), 1)
        x0, y0, x1, y1 = union
        tile = img[y0:y1, x0:x1]
        s = height / max(1, tile.shape[0])
        tile = cv2.resize(tile, (max(1, int(tile.shape[1] * s)), height), interpolation=cv2.INTER_AREA)
        cv2.putText(tile, str(nums[t]), (3, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
        tiles.append(cv2.cvtColor(tile, cv2.COLOR_BGR2RGB))
    gap = np.full((height, 2, 3), 24, np.uint8)
    row = np.concatenate(sum(([t, gap] for t in tiles), [])[:-1], 1)
    Image.fromarray(row).save(out)


def click_prompt(job, prep):
    """(x, y, frame) of the job's click in source pixels / frame numbers, clamped into the trim; None without a click"""
    i = job.inp
    if not i.get("track_point"):
        return None, None
    f = i.get("track_frame")
    if f is None:
        f = round(float(i.get("track_time") or prep["start"] / prep["fps"]) * prep["fps"])
    g = min(max(int(f), prep["start"]), prep["end"])
    note = None if g == f else "the click was on frame %d, outside the trim %d-%d: used on frame %d (check track.png)" % (f, prep["start"], prep["end"], g)
    return (float(i["track_point"][0]), float(i["track_point"][1]), g), note


def check(job, res, out):
    p = os.path.join(out, "track.json")
    if not os.path.exists(p):
        return ["no track.json"]
    if res.get("tracker") == "sam2.1" and not os.path.exists(os.path.join(out, "masks.npz")):
        return ["SAM 2.1 masks missing"]
    return []


@stage("track", inputs=("prep", "click"), outputs=("track.json", "masks.npz", "track.png"), check=check, version=5,
       settings={"tracker": "auto", "pad": 0.15, "smooth": 2.0}, env={"tracker": "AF_TRACKER"},
       what="find the character on every frame (SAM 2.1 from the click, else the largest moving region) and a smooth crop")
def run(job, out, s):
    prep = job.results["prep"]
    fdir = os.path.join(job.dir, "frames")
    a, b = prep["start"], prep["end"]
    nums = list(range(a, b + 1))
    W, H = prep["size"]
    click, note = click_prompt(job, prep)
    notes = [note] if note else []
    want = s["tracker"]
    use_sam = want in ("auto", "sam2", "sam2.1") and sam_ready()
    if want in ("sam2", "sam2.1") and not sam_ready():
        notes.append("SAM 2.1 is not installed (%s): used the motion tracker" % paths.rel(SAM_DIR))
    region, sam, prompt, locked = None, None, None, False
    gray, sc = gray_small(fdir, nums)

    def find_region():
        nonlocal locked
        R, locked = motion_maps(gray)
        return motion_region(R)

    if click is None or not use_sam:
        region = find_region()
        if region is None and not use_sam:
            raise AFError("E_ENGINE_FAILED", "nothing moves in frames %d-%d" % (a, b), fix="af run <video> --click x,y@frame   (or widen the trim)")
    if use_sam and (click is not None or region is not None):
        if click is not None:
            prompt = {"points": [[click[0], click[1]]], "frame": click[2], "from": "click"}
        else:                                              # the region's box + its motion peak, on the calmest frame (least VFX)
            ms = np.array(region["mass"], float)
            t = int(np.argmin(np.where(ms > 0.2 * np.median(ms), ms, np.inf))) if (ms > 0).any() else len(nums) // 2
            box = [round(v / sc) for v in region["box"]]
            prompt = {"box": box, "points": [[round(v / sc) for v in region["peak"]]], "frame": nums[t], "from": "largest moving region"}
            notes.append("no click: SAM 2.1 was given the largest moving region at frame %d; if track.png shows the wrong figure, "
                         "re-run with --click x,y@frame" % nums[t])
        try:
            sam = run_sam(job, fdir, a, b, out, points=prompt.get("points", ()), box=prompt.get("box"), prompt_frame=prompt["frame"])
        except AFError as e:
            notes.append("SAM 2.1 failed (%s): used the motion tracker" % e.message)
            job.log(notes[-1], "track", "warn", cause=e.cause)
            if region is None:
                region = find_region()
            if region is None:
                raise
    masks = None
    if sam is not None:
        masks = np.load(os.path.join(out, "masks.npz"))["masks"]
        area = masks.reshape(len(masks), -1).sum(1)
        big = float(np.median(area)) / float(masks.shape[1] * masks.shape[2])
        if big > 0.25:                                     # the floor or the whole scene, not a character
            notes.append("SAM 2.1's mask covers %d%% of the frame (not a character): used the motion tracker; "
                         "re-run with --click x,y@frame" % round(100 * big))
            sam, masks = None, None
            os.remove(os.path.join(out, "masks.npz"))
            if region is None:
                region = find_region()
            if region is None:
                raise AFError("E_ENGINE_FAILED", "no character found", fix="af run <video> --click x,y@frame")
    if sam is not None:
        raw = []
        cents = []
        for t in range(len(masks)):
            ys, xs = np.nonzero(masks[t])
            raw.append([xs.min(), ys.min(), xs.max() + 1, ys.max() + 1] if len(xs) else [np.nan] * 4)
            cents.append([float(xs.mean()), float(ys.mean())] if len(xs) else [np.nan, np.nan])
        tracker, conf = "sam2.1", 0.9 if not (area == 0).any() else 0.6
    else:
        raw = [[v / sc for v in bx] if bx is not None else [np.nan] * 4 for bx in region["boxes"]]
        area = np.array([(r[2] - r[0]) * (r[3] - r[1]) if np.isfinite(r).all() else 0 for r in np.array(raw, float)])
        cents = [[(r[0] + r[2]) / 2, (r[1] + r[3]) / 2] for r in raw]
        tracker, conf = "motion", region["confidence"]
        notes.append("motion tracker: boxes cover the MOVING parts only (no silhouette); the timing uses frame differences only")
    B, ok = fill(raw)
    if not ok.any():
        raise AFError("E_ENGINE_FAILED", "the tracker found the character on no frame", fix="af run <video> --click x,y@frame")
    C_ = np.array(cents, float)
    for c in range(2):
        good = np.isfinite(C_[:, c])
        C_[:, c] = np.interp(np.arange(len(C_)), np.flatnonzero(good), C_[good, c]) if good.any() else (B[:, c] + B[:, c + 2]) / 2
    pad = float(s["pad"]) if tracker == "sam2.1" else max(0.35, float(s["pad"]))
    crops = smooth_crops(B, W, H, pad, float(s["smooth"]))
    union = union_crop(B, ok, W, H)
    draw(fdir, nums, B, crops, masks, union, os.path.join(out, "track.png"))
    per = [{"f": n, "box": [round(float(v), 1) for v in B[t]], "seen": bool(ok[t]), "area": int(area[t]),
            "centroid": [round(float(v), 1) for v in C_[t]], "crop": crops[t].tolist()} for t, n in enumerate(nums)]
    data = {"schema": "animforge.track/1", "tracker": tracker, "kind": "silhouette" if masks is not None else "motion", "confidence": conf,
            "prompt": prompt, "start": a, "end": b, "size": [W, H], "crop": union, "frames": per,
            "missing": [n for n, o in zip(nums, ok) if not o], "sam": sam, "locked_camera": locked, "region": None if region is None else
            dict({k: region[k] for k in ("share", "seen", "confidence")}, peak=[round(v / sc) for v in region["peak"]],
                                                box=[round(v / sc) for v in region["box"]]), "notes": notes}
    with open(os.path.join(out, "track.json"), "w", encoding="utf8") as f:
        json.dump(data, f, indent=1)
    for n in notes:
        job.log(n, "track", "warn")
    secs = (sam or {}).get("timing_s", {}).get("total")
    return {"tracker": tracker, "confidence": conf, "crop": union, "missing": data["missing"], "sam_seconds": secs, "notes": notes,
            "summary": "%s, %d/%d frames seen%s" % (tracker, int(ok.sum()), len(nums), ", SAM %.1f s" % secs if secs else "")}
