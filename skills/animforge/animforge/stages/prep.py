"""prep: the trimmed source frames and a preview strip.

Frames are named by their SOURCE frame number (f_05181.png = the 5182nd decoded frame, the numbering moves.md and Work\\*\\frames
use), extracted at the source fps with no frame dropped or doubled (ffmpeg -fps_mode passthrough, seeking half a frame early).
The trim [start, end] (seconds, end inclusive) becomes frames round(start*fps) .. round(end*fps); the clip is end - start frames long.
"""
import os
import math
import re
import subprocess

from PIL import Image, ImageDraw, ImageFont

from ..core import paths
from ..core.errors import AFError
from . import stage

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def probe(video):
    """duration (s), width, height, fps from ffmpeg's header"""
    r = subprocess.run([paths.ffmpeg(), "-hide_banner", "-i", video], capture_output=True, text=True, errors="replace", timeout=60,
                       creationflags=NOWIN)
    s, out = r.stderr, {}
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", s)
    if m:
        out["duration"] = round(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), 3)
    m = re.search(r"Video:.*?\b(\d{2,5})x(\d{2,5})\b", s)
    if m:
        out["width"], out["height"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d+(?:\.\d+)?)\s*fps", s) or re.search(r"(\d+(?:\.\d+)?)\s*tbr", s)
    if m:
        out["fps"] = float(m.group(1))
    if "fps" not in out or "width" not in out:
        raise AFError("E_NO_SOURCE", "ffmpeg cannot read a video stream in %s" % video, cause=s.strip().splitlines()[-1:] or None,
                      fix="convert it to .mp4 (H.264), then af run <video.mp4>")
    return out


def frame_range(trim, info):
    """trim seconds -> (first, last) source frame numbers, both inclusive"""
    fps, dur = info["fps"], info.get("duration") or 1e9
    last_frame = max(0, math.ceil((dur + 0.005) * fps) - 1)      # (ffmpeg rounds the length to 0.01 s: never lose the last frame; run() reads the true end)
    t0 = float(trim[0]) if trim and trim[0] is not None else 0.0
    t1 = float(trim[1]) if trim and len(trim) > 1 and trim[1] is not None else dur
    a = max(0, int(round(t0 * fps)))
    b = min(last_frame, int(round(t1 * fps)))
    if b <= a:
        raise AFError("E_BAD_INPUT", "the trim %.2f-%.2f s is empty (the video is %.2f s long)" % (t0, t1, dur),
                      fix="af run <video> --start <s> --end <s>   (end after start, inside the video)")
    return a, b


def strip(frames_dir, nums, out, height=120, count=16, boxes=None):
    """up to `count` evenly spaced frames in a row, labelled with their source frame numbers"""
    pick = nums if len(nums) <= count else [nums[round(i * (len(nums) - 1) / (count - 1))] for i in range(count)]
    tiles = []
    for n in pick:
        im = Image.open(os.path.join(frames_dir, "f_%05d.png" % n)).convert("RGB")
        s = height / im.size[1]
        if boxes and boxes.get(n):
            ImageDraw.Draw(im).rectangle([int(v) for v in boxes[n]], outline=(255, 220, 0), width=max(2, int(2 / s)))
        im = im.resize((max(1, int(im.size[0] * s)), height), Image.LANCZOS)
        ImageDraw.Draw(im).text((3, 2), str(n), fill=(255, 255, 0), font=ImageFont.load_default(11))
        tiles.append(im)
    img = Image.new("RGB", (sum(t.size[0] for t in tiles) + 2 * (len(tiles) - 1), height), (20, 20, 24))
    x = 0
    for t in tiles:
        img.paste(t, (x, 0))
        x += t.size[0] + 2
    img.save(out)
    return out


def check(job, res, out):
    d = os.path.join(out, "frames")
    have = len([n for n in os.listdir(d) if n.endswith(".png")]) if os.path.isdir(d) else 0
    return [] if have == res.get("count") and have > 1 else ["%d frames on disk, %s expected" % (have, res.get("count"))]


@stage("prep", inputs=("video", "trim"), outputs=("frames", "preview.png"), check=check, version=2,
       settings={"max_seconds": 20.0, "strip_frames": 16, "strip_height": 120},
       what="trim the video, extract its frames (source numbers, source fps) and a preview strip")
def run(job, out, s):
    video = job.video()
    info = probe(video)
    fps = info["fps"]
    a, b = frame_range(job.inp.get("trim"), info)
    if (b - a) / fps > float(s["max_seconds"]):
        raise AFError("E_BAD_INPUT", "the trim is %.1f s long; a job takes at most %.0f s" % ((b - a) / fps, float(s["max_seconds"])),
                      cause="one move is 0.5-3 s; a walk cycle 1-2 s (more frames only slow the tracker down)",
                      fix="af run %s --start <s> --end <s>" % paths.rel(video))
    fdir = os.path.join(out, "frames")
    os.makedirs(fdir, exist_ok=True)
    cmd = [paths.ffmpeg(), "-v", "error", "-y", "-ss", "%.6f" % max(0.0, (a - 0.5) / fps), "-i", video, "-frames:v", str(b - a + 1),
           "-fps_mode", "passthrough", "-start_number", str(a), os.path.join(fdir, "f_%05d.png")]
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=600, creationflags=NOWIN)
    nums = sorted(int(n[2:-4]) for n in os.listdir(fdir) if re.fullmatch(r"f_\d+\.png", n))
    if r.returncode != 0 or len(nums) < 2:
        raise AFError("E_NO_SOURCE", "ffmpeg extracted %d frames from %s" % (len(nums), os.path.basename(video)),
                      cause=(r.stderr or "").strip()[-300:] or None, fix="check the trim: af run <video> --start <s> --end <s>")
    b = nums[-1]                     # a video can end a frame early
    strip(fdir, nums, os.path.join(out, "preview.png"), int(s["strip_height"]), int(s["strip_frames"]))
    job.log("frames %d-%d (%d at %g fps, %dx%d) from %s" % (a, b, len(nums), fps, info["width"], info["height"], os.path.basename(video)), "prep")
    return {"video": os.path.basename(video), "fps": fps, "start": a, "end": b, "frames": b - a, "count": len(nums),
            "size": [info["width"], info["height"]], "duration": info.get("duration"), "trim_s": [round(a / fps, 3), round(b / fps, 3)],
            "summary": "frames %d-%d (%d) at %g fps" % (a, b, len(nums), fps)}
