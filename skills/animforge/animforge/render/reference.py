"""Reference video frames for sheets and comparison videos.

A clip knows its source in clip["source"]["reference"] = {"video": "example/sword_slash.mp4" (relative to the AnimForge folder),
"start": first video frame of the clip, "end": optional last one that still shows the move, "fps": 30, "frames_dir": optional folder of
f_NNNNN.png already extracted by a pack session, "crop": optional [x0, y0, x1, y1] in video pixels}. A rig can have its own (clip.meta).
Clip frame k is video frame start + k; past the end there is nothing to compare with (at). Missing frames are extracted once with
ffmpeg into Cache\\ref\\<video hash>\\ and reused.
"""
import hashlib
import os
import subprocess

from PIL import Image, ImageDraw, ImageFont

from ..core import clip as C, paths

_HASH = {}
LATE = 2             # packs write the end with or without the last pose: this many frames past it still count


def info(clip, rig=None):
    return C.meta(clip, rig)["reference"] or None


def at(ref, k):
    """the video frame of clip frame k, or None once the video no longer shows the move"""
    vf = int(ref["start"]) + int(k)
    return None if ref.get("end") is not None and vf > int(ref["end"]) + LATE else vf


def _vhash(video):
    if video not in _HASH:
        st = os.stat(video)
        _HASH[video] = hashlib.sha1(("%s|%d|%d" % (os.path.basename(video), st.st_size, int(st.st_mtime))).encode()).hexdigest()[:12]
    return _HASH[video]


def video_path(ref):
    v = ref.get("video")
    if not v:
        return None
    p = v if os.path.isabs(v) else os.path.join(paths.KIT, v)
    return p if os.path.exists(p) else None


def extract(video, start, count, fps=30.0):
    """video frames start .. start+count-1 as PNGs in the cache; returns the folder"""
    out = os.path.join(paths.CACHE, "ref3", _vhash(video))       # ref3: Cache\\ref and ref2 held frames one late (see below)
    os.makedirs(out, exist_ok=True)
    need = [f for f in range(start, start + count) if not os.path.exists(os.path.join(out, "f_%05d.png" % f))]
    if not need:
        return out
    a, b = min(need), max(need)
    # seek HALF a frame early: ffmpeg drops frames stamped before -ss, and "%.4f" % (a / fps) rounds up whenever a % 3 == 2
    # at 30 fps (566 -> 18.8667 > 18.86667), which returned frame a + 1 for the whole batch (checked against select=eq(n,a)).
    # -fps_mode passthrough: without it ffmpeg's constant-rate output repeats the first frame to fill the half frame, so every
    # later frame of the batch came out one late (Cache\ref2; checked frame by frame against the combat pack's PNGs, 2026-12-21)
    cmd = [paths.ffmpeg(), "-v", "error", "-y", "-ss", "%.6f" % max(0.0, (a - 0.5) / fps), "-i", video, "-frames:v", str(b - a + 1),
           "-fps_mode", "passthrough", "-start_number", str(a), os.path.join(out, "f_%05d.png")]
    subprocess.run(cmd, check=False, capture_output=True)
    return out


def frame(ref, video_frame):
    """a PIL image of one video frame, or None"""
    vf = int(round(video_frame))
    fd = ref.get("frames_dir")
    if fd:
        p = os.path.join(fd if os.path.isabs(fd) else os.path.join(paths.KIT, fd), "f_%05d.png" % vf)
        if os.path.exists(p):
            return Image.open(p).convert("RGB")
    video = video_path(ref)
    if not video:
        return None
    d = extract(video, max(0, vf - 2), 48, float(ref.get("fps", 30)))
    p = os.path.join(d, "f_%05d.png" % vf)
    return Image.open(p).convert("RGB") if os.path.exists(p) else None


def fit(img, size, crop=None):
    if crop:
        img = img.crop(tuple(int(v) for v in crop))
    w, h = size
    s = min(w / img.size[0], h / img.size[1])
    im = img.resize((max(1, int(img.size[0] * s)), max(1, int(img.size[1] * s))), Image.LANCZOS)
    out = Image.new("RGB", size, (20, 20, 24))
    out.paste(im, ((w - im.size[0]) // 2, (h - im.size[1]) // 2))
    return out


def row(clip, frames, tile, rig=None):
    """the reference frames of a contact sheet's columns, or None when the clip (this rig of it) has no reference"""
    ref = info(clip, rig)
    if not ref:
        return None
    vfs = [at(ref, f) for f in frames]
    imgs = [frame(ref, vf) if vf is not None else None for vf in vfs]
    tiles = [fit(im, tile, ref.get("crop")) if im is not None else None for im in imgs]
    if all(t is None for t in tiles):
        return None
    img = Image.new("RGB", (tile[0] * len(frames), tile[1]), (255, 255, 255))
    d = ImageDraw.Draw(img)
    for i, t in enumerate(tiles):
        if t is not None:
            img.paste(t, (i * tile[0], 0))
        if vfs[i] is not None:
            d.text((i * tile[0] + 3, 2), "v%d" % vfs[i], fill=(255, 255, 0), font=ImageFont.load_default(10))
        elif i and vfs[i - 1] is not None:
            d.text((i * tile[0] + 6, tile[1] // 2 - 6), "the video's move ends at v%d" % ref["end"], fill=(90, 90, 100), font=ImageFont.load_default(11))
    return img
