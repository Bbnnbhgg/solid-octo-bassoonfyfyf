"""timing: WHEN things happen, from the video. Never the poses: fitting a pose to every frame of a small single-camera video makes
noisy nonsense, and the pose engines do not see blocky Roblox characters.

Motion energy per frame transition (E[i] = frames i-1 -> i), inside the tracked character only:
    diff    mean |grey change| over the character's pixels, the earlier frame shifted by the centroid's move (the pose changing)
    shape   1 - IoU of the two silhouettes with their centroids aligned (limbs leaving the body's outline)
    speed   centroid speed in body heights per frame (the whole body travelling: steps, dashes, lunges)
Without silhouettes (the motion tracker) only the camera-compensated difference inside the smooth crop box counts.
Each channel is scaled by its 90th percentile (with a floor, so a still clip stays flat), mixed (WEIGHTS) and lightly smoothed;
stages\\moments.py turns the curve into key moments. Outputs: timing.json, timing.png (curve + crops: check it by eye).
"""
import json
import os

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d

from . import moments, plot, stage
from .track import frame_path, residual, static_pixels

FLOORS = {"diff": 3.0, "shape": 0.04, "speed": 0.02}
WEIGHTS = {"diff": 1.0, "shape": 0.5, "speed": 0.0}      # tuned on 11 known moves; speed is plotted, not mixed
MAIN = {"combat": "hit", "tool": "hit", "locomotion": "period", "emote": "peak", "pet": "peak"}


def _gray(fdir, n, size=None):
    g = cv2.imdecode(np.fromfile(frame_path(fdir, n), np.uint8), cv2.IMREAD_GRAYSCALE).astype(np.float32)
    return cv2.resize(g, size, interpolation=cv2.INTER_AREA) if size and (g.shape[1], g.shape[0]) != size else g


def silhouette_channels(fdir, nums, masks, cents):
    T, H, W = masks.shape
    gray = [_gray(fdir, n, (W, H)) for n in nums]
    hts = [np.ptp(np.nonzero(m)[0]) + 1 if m.any() else 0 for m in masks]
    body = max(1.0, float(np.median([h for h in hts if h] or [H / 3])))
    ch = {k: np.zeros(T) for k in ("diff", "shape", "speed")}
    k5 = np.ones((5, 5), np.uint8)
    for t in range(1, T):
        dx, dy = cents[t] - cents[t - 1]
        M = np.float32([[1, 0, dx], [0, 1, dy]])
        pm = cv2.warpAffine(masks[t - 1].astype(np.uint8), M, (W, H), flags=cv2.INTER_NEAREST)
        pg = cv2.warpAffine(gray[t - 1], M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        cm = masks[t].astype(np.uint8)
        union = pm | cm
        ch["shape"][t] = 1.0 - float((pm & cm).sum()) / max(1.0, float(union.sum()))
        region = cv2.dilate(union, k5) > 0
        ch["diff"][t] = float(np.abs(gray[t] - pg)[region].mean()) if region.any() else 0.0
        ch["speed"][t] = float(np.hypot(dx, dy)) / body
    return ch


def silhouette_repeat(masks, max_lag):
    """how alike the silhouette (cut to its box, 24x32) is to itself `lag` frames later, for lag 0..max_lag"""
    D = []
    for m in masks:
        ys, xs = np.nonzero(m)
        if not len(xs):
            D.append(np.zeros((32, 24), bool))
            continue
        D.append(cv2.resize(m[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.uint8), (24, 32), interpolation=cv2.INTER_AREA) > 0)
    D = np.array(D)
    out = [1.0]
    for lag in range(1, max_lag + 1):
        a, b = D[:-lag], D[lag:]
        out.append(float(((a & b).sum((1, 2)) / np.maximum(1, (a | b).sum((1, 2)))).mean()) if len(a) else 0.0)
    return np.array(out)


def motion_channels(fdir, nums, crops, width=320):
    g0 = _gray(fdir, nums[0])
    s = width / g0.shape[1]
    size = (width, max(1, int(round(g0.shape[0] * s))))
    gray = [_gray(fdir, n, size).astype(np.uint8) for n in nums]
    orb, bf = cv2.ORB_create(1000), cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    static, locked = static_pixels(gray)
    T = len(nums)
    ch = {"diff": np.zeros(T), "speed": np.zeros(T)}
    cb = np.asarray(crops, float) * s
    for t in range(1, T):
        r = residual(gray, t, orb, bf, static, locked)
        x0, y0 = (int(max(0, min(cb[t - 1][i], cb[t][i]))) for i in (0, 1))
        x1, y1 = (int(max(cb[t - 1][i], cb[t][i])) for i in (2, 3))
        box = r[y0:y1, x0:x1]
        ch["diff"][t] = float(box.mean()) if box.size else 0.0
        c0, c1 = (cb[t - 1][:2] + cb[t - 1][2:]) / 2, (cb[t][:2] + cb[t][2:]) / 2
        ch["speed"][t] = float(np.hypot(*(c1 - c0))) / max(1.0, float(cb[t][3] - cb[t][1]))
    return ch


def mix(ch, fps):
    T = len(next(iter(ch.values())))
    E, wsum = np.zeros(T), 0.0
    for k, v in ch.items():
        sc = max(float(np.percentile(v[1:], 90)) if T > 1 else 0.0, FLOORS[k])
        E += WEIGHTS[k] * v / sc
        wsum += WEIGHTS[k]
    E /= wsum
    if T > 3:
        E[1:] = gaussian_filter1d(E[1:], 0.6 * fps / 30.0, mode="nearest")
    E[0] = 0.0
    return E


def check(job, res, out):
    p = os.path.join(out, "timing.json")
    return [] if os.path.exists(p) and os.path.exists(os.path.join(out, "timing.png")) else ["timing.json or timing.png missing"]


@stage("timing", inputs=("track", "type"), outputs=("timing.json", "timing.png"), check=check, version=5, settings={},
       what="motion energy inside the tracked character -> key moments (strike, hit, contacts, holds) with confidence + a plot")
def run(job, out, s):
    prep, kind = job.results["prep"], job.data.get("type") or "combat"
    fdir = os.path.join(job.dir, "frames")
    with open(os.path.join(job.dir, "track.json"), encoding="utf8") as f:
        tr = json.load(f)
    a, b, fps = prep["start"], prep["end"], float(prep["fps"])
    nums = list(range(a, b + 1))
    crops = [fr["crop"] for fr in tr["frames"]]
    mp = os.path.join(job.dir, "masks.npz")
    repeat = None
    if tr.get("kind") == "silhouette" and os.path.exists(mp):
        masks = np.load(mp)["masks"]
        sx, sy = masks.shape[2] / tr["size"][0], masks.shape[1] / tr["size"][1]
        cents = np.array([[fr["centroid"][0] * sx, fr["centroid"][1] * sy] for fr in tr["frames"]], float)
        ch = silhouette_channels(fdir, nums, masks, cents)
        method = "silhouette (%s masks): pixel change + 0.5 x outline change (centroid speed plotted only)" % tr.get("tracker")
        if kind == "locomotion":
            repeat = silhouette_repeat(masks, min(len(nums) - 1, int(round(64 * fps / 30))))
    else:
        ch = motion_channels(fdir, nums, crops)
        method = "camera-compensated frame difference in the crop box (no silhouette: lower confidence)"
    E = mix(ch, fps)
    m = moments.find(kind, E, fps, repeat)
    for v in m.values():                                    # source frame numbers next to clip frames
        if isinstance(v, dict) and "frame" in v and v["frame"] is not None:
            v["video_frame"] = a + int(v["frame"])
        if isinstance(v, dict) and isinstance(v.get("frames"), list):     # (a locomotion period's "frames" is a length, not a range)
            v["video_frames"] = [a + int(x) for x in v["frames"]]
    for c in m.get("contacts") or []:
        c["video_frame"] = a + c["frame"]
    main = m.get(MAIN.get(kind, "peak")) or {}
    tconf = float(tr.get("confidence") or 0.5)
    conf = round(min(1.0, (main.get("confidence") or 0.0) * (0.6 + 0.4 * tconf)), 2)
    data = {"schema": "animforge.timing/1", "type": kind, "fps": fps, "start": a, "end": b, "frames": b - a,
            "energy": [round(float(x), 4) for x in E], "channels": {k: [round(float(x), 4) for x in v] for k, v in ch.items()},
            "moments": m, "confidence": conf, "method": method, "tracker": tr.get("tracker"), "plot": "timing.png",
            "notes": ["frames are clip frames (0 = video frame %d); video_frame = the source frame number" % a,
                      "timing only: the poses come from templates (stages\\templates.py), never from the video"]}
    if repeat is not None:
        data["silhouette_repeat"] = [round(float(x), 3) for x in repeat]
    with open(os.path.join(out, "timing.json"), "w", encoding="utf8") as f:
        json.dump(data, f, indent=1)
    title = "%s  %s  frames %d-%d (%d at %g fps)  type %s  tracker %s" % (job.id, prep["video"], a, b, len(nums), fps, kind, tr.get("tracker"))
    plot.draw(data, fdir, crops, os.path.join(out, "timing.png"), title)
    if kind in ("combat", "tool"):
        summ = "windup %d, strike %d-%d, hit %d, recovery end %d (video %d / %d)" % (
            m["windup_start"]["frame"], *m["strike"]["frames"], m["hit"]["frame"], m["recovery_end"]["frame"],
            m["hit"]["video_frame"], m["recovery_end"]["video_frame"])
    elif kind == "locomotion":
        summ = "period %s frames, %d contacts" % (m["period"].get("frames"), len(m.get("contacts") or []))
    else:
        summ = "start %d, peak %d, end %d, %d holds" % (m["start"]["frame"], m["peak"]["frame"], m["end"]["frame"], len(m["holds"]))
    return {"type": kind, "moments": m, "confidence": conf, "method": method, "summary": summ + ", confidence %.2f" % conf}
