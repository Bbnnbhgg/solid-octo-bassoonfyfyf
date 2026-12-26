"""Comparison videos: reference | old | new, 4 angles each, at 1x and 0.25x (the owner's brief).

    res = make("Example/SwordSlash")   # old = v1 (the import) when the clip has more versions, new = current; R6 + R15; 1x + 0.25x
      -> Renders\\compare\\Example\\SwordSlash\\SwordSlash_R15_1x.mp4, SwordSlash_R15_0.25x.mp4, SwordSlash_R6_... and SwordSlash_still.png (for agents)

A video frame: a header (clip, rig, speed), then up to three panels side by side: the reference video crop, the old version, the
new one; a version is 2 x 2 views (front, side / 3/4, back) drawn with Tools/baker/view4.py as the sheets are. Over each panel its
own frame number, red when a rule fails on that frame (marked as sheets.rig_block marks them: view4.frame_flags on
rules_check.measure, AnimForge's R15 hip-crease allowance, the gates' own jitter and foot-slide frames; parts inside another get a
red outline) and the markers as they pass (Hit, FootL...); under it a timeline (red = failing frames, amber = markers, white = now).

Timing: 30 video frames a second of wall time; video frame j shows clip frame j * speed * fps / 30, so 0.25x samples the curves at
quarter frames (smooth, not repeated frames) and holds each reference frame for 4 video frames. Loops play 2 cycles of the longest
version; a shorter loop wraps at its own length, a shorter one-shot holds its last pose. Every pose is drawn once (the 1x frames
are among the 0.25x ones) by a pool of processes. H.264 yuv420p through imageio-ffmpeg. Nothing is cached on disk.
"""
import contextlib
import math
import os
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..core import clip as C, mode, paths
from ..core.errors import AFError
from ..gates import auto
from ..keypose import air as AIR
from . import reference, sheets
import joint_check as JC  # noqa: E402  (vendor\baker, on sys.path through core.paths)
import rules_check as RC  # noqa: E402
import view4 as V4  # noqa: E402

OUT = os.path.join(paths.RENDERS, "compare")
VIDEO_FPS = 30.0
HOLD = 10                                    # video frames a marker's name stays up after it passes
GAP = 2                                      # pixels between the 4 views of a panel
BG, BAR, TXT, DIM = (28, 30, 36), (14, 15, 19), (232, 234, 240), (140, 145, 158)
RED, AMBER, GREEN, TRACK = (255, 84, 84), (255, 196, 40), (120, 225, 150), (64, 67, 78)
ROLE = {"reference": ("REFERENCE", TXT), "old": ("OLD", (175, 185, 210)), "new": ("NEW", GREEN)}
SIGNS = np.array([[x, y, z] for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)])   # a box's corners / size
_FONTS, _CACHE, _BG = {}, {}, {}


def out_dir(cid):
    return os.path.join(OUT, *cid.replace("\\", "/").split("/"))


def videos(cid):
    """the comparison videos already rendered for a clip (absolute paths)"""
    d = out_dir(cid)
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".mp4") and ".part" not in f) if os.path.isdir(d) else []


def fmt(v):
    return ("%.2f" % v).rstrip("0").rstrip(".")


def font(size, kind=""):
    """Arial, Arial Bold ("b") or Consolas ("m": digits keep their width), else Pillow's own font"""
    key = (max(6, int(round(size))), kind)
    if key not in _FONTS:
        try:
            _FONTS[key] = ImageFont.truetype({"b": "arialbd.ttf", "m": "consola.ttf"}.get(kind, "arial.ttf"), key[0])
        except OSError:
            _FONTS[key] = ImageFont.load_default(key[0])
    return _FONTS[key]


# ------------------------------------------------------------------------------------------------ timing
class Side:
    """one version in a panel: its own length, loop and markers, and the rules failing on each of its frames"""

    def __init__(self, clip, rig, role, fps, note=""):
        mt = C.meta(clip, rig)
        self.cid, self.v, self.rig, self.role, self.note = clip["id"], clip.get("_version"), rig, role, note
        self.k = float(clip["fps"]) / fps                  # its frames per master frame (1 unless the fps differ)
        self.n, self.loop, self.markers = float(mt["frames"]), bool(mt["loop"]), list(mt["markers"])
        self.flags, self.red = [set()], [set()]

    def at(self, x):
        """this version's own frame at master frame x: a loop wraps at its own length, a one-shot holds its last pose"""
        x *= self.k
        return (x % self.n if self.n > 0 else 0.0) if self.loop else min(x, self.n)

    def idx(self, own):
        """the measured frame whose flags a (fractional) frame shows: the last whole frame, as the reference is held"""
        return max(0, min(int(math.floor(own + 1e-6)), len(self.flags) - 1))


def positions(sides, speed, fps):
    """master clip frame of every video frame: a loop plays 2 cycles of the longest version (end excluded: the video loops),
    a one-shot plays once with its end pose included"""
    L, step = max(s.n / s.k for s in sides), speed * fps / VIDEO_FPS
    if sides[-1].loop:
        return [j * step for j in range(max(1, int(round(2 * L / step))))]
    return [min(j * step, L) for j in range(int(math.ceil(L / step - 1e-6)) + 1)]


def badges(side, owns):
    """per video frame: [(marker, its frame, fresh)] for the markers this version passed in the last HOLD video frames"""
    out = [[] for _ in owns]
    for j, b in enumerate(owns):
        a = owns[j - 1] if j else (owns[-1] if side.loop and len(owns) > 1 else None)
        for mk in side.markers:
            f = float(mk["frame"])
            if a is None:
                hit = abs(f - b) < 1e-6
            else:                                         # forward, or wrapped round the loop
                hit = a < f <= b + 1e-6 if b >= a else (f > a or f <= b + 1e-6)
            for t in range(j, min(len(owns), j + HOLD)) if hit else ():
                out[t].append((mk["name"], f, t == j))
    return out


# ------------------------------------------------------------------------------------------------ worker processes
def _anim(cid, v, rig):
    """(rig dict, sampled anim, fps, clip) of one version and rig, kept per worker process"""
    key = (cid, v, rig)
    if key not in _CACHE:
        if len(_CACHE) > 6:
            _CACHE.clear()
        clip = C.load(cid, v)
        _CACHE[key] = (C.checked_rig(clip, rig), C.sample(clip, rig), float(clip["fps"]), clip)
    return _CACHE[key]


def _measure(job):
    """per frame: the rules failing there and the parts inside another one, marked as sheets.rig_block marks them"""
    return auto.frame_marks(C.load(job[0], job[1]), job[2])


def _view(rg, W, view, px, red=(), crop=True, win=None):
    """view4.render of one view (win: the window it shows, view4's own by default). crop: view4 draws only the window round the character (the same rays: a level camera's rows
    are heights, every camera's columns are centred) over the empty view, 2-3x faster; only z-fighting pixels can differ"""
    boxes, win = RC.part_boxes(rg, W), tuple(win or V4.WINDOW[rg["rig"]])
    if not crop or not boxes:
        return V4.render(rg, W, view, px, window=win, red=red)
    key = (rg["rig"], rg["rootHeight"], view, px, win)
    if key not in _BG:
        _BG[key] = V4.render(rg, {}, view, px, window=win)
    bg, (x0, x1, y0, y1) = _BG[key], win
    hw, m = (x1 - x0) / 2, 3.0 / px                       # 3 pixels round the character keep its outline inside the window
    f, r, _ = V4.camera(view)
    P = np.concatenate([(SIGNS * size) @ M[:3, :3].T + M[:3, 3] for M, size in boxes.values()])
    i0 = min(max(0, int(math.floor((hw - np.abs(P @ r).max() - m) * px))), bg.shape[1] // 2 - 1)
    win, j0 = [i0 / px - hw, hw - i0 / px, y0, y1], 0
    if abs(f[1]) < 1e-9:
        j0 = min(max(0, int(math.floor((y1 - P[:, 1].max() - m) * px))), bg.shape[0] - 1)
        j1 = min(bg.shape[0], max(j0 + 1, int(math.ceil((y1 - P[:, 1].min() + m) * px))))
        win[2:] = [y1 - j1 / px, y1 - j0 / px]
    sub = V4.render(rg, W, view, px, window=tuple(win), red=red)
    out = bg.copy()
    out[j0:j0 + sub.shape[0], i0:i0 + sub.shape[1]] = sub[:bg.shape[0] - j0, :bg.shape[1] - i0]
    return out


def _check(job):
    """the cropped views against whole view4 renders on one pose: {view: True when they agree (z-fighting pixels aside)}"""
    cid, v, rig, px, own, win = job
    rg, anim, fps, clip = _anim(cid, v, rig)
    W = AIR.in_view(clip, JC.pose(rg, anim, own / fps), own)
    return {view: bool((_view(rg, W, view, px, win=win) != V4.render(rg, W, view, px, window=win)).any(-1).mean() < 0.005) for view in V4.ORDER}


def _draw(job):
    """[(key, own frame, red parts)] of one version and rig -> [(key, zlib'd 2 x 2 views with their names)]"""
    cid, v, rig, px, crop, win, items = job
    rg, anim, fps, clip = _anim(cid, v, rig)
    out = []
    for key, own, red in items:
        W = AIR.in_view(clip, JC.pose(rg, anim, own / fps), own)
        tiles = [_view(rg, W, view, px, red, crop.get(view, False), win) for view in V4.ORDER]
        th, tw = tiles[0].shape[:2]
        img = Image.new("RGB", (2 * tw + GAP, 2 * th + GAP), BG)
        d = ImageDraw.Draw(img)
        for i, (t, view) in enumerate(zip(tiles, V4.ORDER)):
            img.paste(Image.fromarray(t), ((i % 2) * (tw + GAP), (i // 2) * (th + GAP)))
            d.text(((i % 2) * (tw + GAP) + 4, (i // 2) * (th + GAP) + 2), view, fill=(100, 104, 116), font=font(max(9, th / 15)))
        out.append((key, zlib.compress(img.tobytes(), 1)))
    return out


# ------------------------------------------------------------------------------------------------ the picture
class Layout:
    """where everything goes in a video frame; base() draws what never changes (header, titles, timelines)"""

    def __init__(self, roles, rig, px, win=None):
        x0, x1, y0, y1 = win or V4.WINDOW[rig]
        tw, th = int(round((x1 - x0) * px)), int(round((y1 - y0) * px))   # view4.render's own tile size
        self.pw, self.ph = 2 * tw + GAP, 2 * th + GAP
        s = self.s = min(1.5, max(0.55, px / 26.0))
        self.m, self.g, self.hb, self.tt, self.ft = int(10 * s), int(12 * s), int(34 * s), int(52 * s), int(44 * s)
        w = 2 * self.m + len(roles) * self.pw + (len(roles) - 1) * self.g
        h = self.hb + self.tt + self.ph + self.ft + self.m
        self.size = (w + w % 2, h + h % 2)                 # H.264 yuv420p needs even sides
        self.x = {r: self.m + i * (self.pw + self.g) for i, r in enumerate(roles)}
        self.y = self.hb + self.tt                         # top of the panels

    def track(self, role):
        return self.x[role], self.y + self.ph + int(8 * self.s), self.pw, max(4, int(9 * self.s))

    def base(self, head, right, sides, ref_note):
        s, img = self.s, Image.new("RGB", self.size, BG)
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, self.size[0], self.hb - 1], fill=BAR)
        d.text((self.m, self.hb // 2), head, fill=TXT, font=font(18 * s, "b"), anchor="lm")
        d.text((self.size[0] - self.m, self.hb // 2), right, fill=DIM, font=font(13 * s), anchor="rm")
        notes = dict({sd.role: sd.note for sd in sides}, reference=ref_note[0])
        for role, x in self.x.items():
            name, col = ROLE[role]
            d.text((x, self.hb + int(6 * s)), name, fill=col, font=font(17 * s, "b"))
            d.text((x + d.textlength(name, font=font(17 * s, "b")) + 8 * s, self.hb + int(8 * s)), notes[role], fill=DIM, font=font(13 * s))
        if "reference" in self.x:
            d.text((self.x["reference"], self.y + self.ph + int(6 * s)), ref_note[1], fill=DIM, font=font(13 * s, "m"))
        for sd in sides:
            x, y, w, h = self.track(sd.role)
            total = max(len(sd.flags), sd.n, 1e-6)          # cells of one frame (a one-shot also has its end frame)
            d.rectangle([x, y, x + w - 1, y + h - 1], fill=TRACK)
            for i, fl in enumerate(sd.flags):
                a = x + int(i / total * w)
                if fl:
                    d.rectangle([a, y, max(a, x + int((i + 1) / total * w) - 1), y + h - 1], fill=(210, 52, 52))
            for mk in sd.markers:
                mx = x + int(min(float(mk["frame"]), total) / total * (w - 1))
                d.rectangle([mx - 1, y - int(3 * s), mx + 1, y + h - 1 + int(3 * s)], fill=AMBER)
        return img

    def frame(self, base, panels, totals):
        """panels: [{"role", "img": array, "line", "bad", "tags": [(marker, frame, fresh)], "foot", "pos"}]"""
        s, img = self.s, base.copy()
        d = ImageDraw.Draw(img)
        fm, fb, y2 = font(15 * s, "m"), font(14 * s, "b"), self.hb + int(29 * s)
        for p in panels:
            x = self.x[p["role"]]
            if p["img"] is not None:
                img.paste(Image.fromarray(p["img"]), (x, self.y))
            else:
                d.text((x + self.pw // 2, self.y + self.ph // 2), "no video frame", fill=DIM, font=font(15 * s), anchor="mm")
            d.text((x, y2), p["line"], fill=RED if p["bad"] else TXT, font=fm)
            bx = x + d.textlength(p["line"], font=fm) + 10 * s
            for name, fr, fresh in p["tags"]:
                lab = "%s %s" % (name, fmt(fr))
                tw = d.textlength(lab, font=fb)
                d.rounded_rectangle([bx, y2 - 3 * s, bx + tw + 10 * s, y2 + 17 * s], radius=int(4 * s), fill=AMBER if fresh else (125, 98, 30))
                d.text((bx + 5 * s, y2), lab, fill=(18, 18, 18) if fresh else TXT, font=fb)
                bx += tw + 16 * s
            if p.get("pos") is not None:
                tx, ty, w, h = self.track(p["role"])
                hx = tx + int(min(p["pos"] / totals[p["role"]], 1.0) * (w - 2))
                d.rectangle([hx, ty - int(4 * s), hx + 1, ty + h - 1 + int(4 * s)], fill=(255, 255, 255))
                d.text((tx, ty + h + int(6 * s)), p["foot"], fill=RED if p["bad"] else DIM, font=font(13 * s, "m"))
        return img


# ------------------------------------------------------------------------------------------------ reference frames
def _ref_images(ref, vfs):
    """video frame -> PIL image: the pack's extracted frames (frames_dir) first, the rest decoded from the video in memory"""
    out, need = {}, []
    fd = ref.get("frames_dir")
    fd = fd and (fd if os.path.isabs(fd) else os.path.join(paths.KIT, fd))
    for vf in sorted(vfs):
        p = os.path.join(fd, "f_%05d.png" % vf) if fd else None
        if p and os.path.exists(p):
            with Image.open(p) as im:
                out[vf] = im.convert("RGB")
        elif vf >= 0:
            need.append(vf)
    video = reference.video_path(ref) if need else None
    if video:
        fps, want = float(ref.get("fps") or 30), set(need)
        gen = imageio_ffmpeg.read_frames(video, input_params=["-ss", "%.6f" % max(0.0, (need[0] - 0.5) / fps)],   # half a frame early: see reference.extract
                                         output_params=["-frames:v", str(need[-1] - need[0] + 1), "-fps_mode", "passthrough"])   # else the first frame repeats and the rest come one late
        try:
            size = next(gen)["size"]
            for i, buf in enumerate(gen):
                if need[0] + i in want:
                    out[need[0] + i] = Image.frombytes("RGB", size, bytes(buf))
        finally:
            gen.close()
    return out


def _reference(clips, sides, rig):
    """(reference dict, the side whose frames it follows): the new version's first, else the old one's"""
    for sd in reversed(sides):
        c = clips[sd.role]
        ref = C.meta(c, rig)["reference"] or c.get("reference")
        if ref and "start" in ref:
            return ref, sd
    return None, None


def _ref_frame(ref, own):
    """(the video frame beside a clip frame, is the video's move over): its last frame is held once the move is over there"""
    vf = reference.at(ref, math.floor(own + 1e-6))
    return (vf, False) if vf is not None else (int(ref["end"]), True)


# ------------------------------------------------------------------------------------------------ make
def make(cid, old=None, new=None, rigs=None, speeds=(1.0, 0.25), px=26.0, out=None, workers=None):
    """render one clip's comparison videos (one MP4 per rig and speed) and the still; returns what was written"""
    t0 = time.time()
    man = C.manifest(cid)
    vers = {int(e["v"]): e for e in man.get("versions", [])}
    new = int(new or man["current"])
    if old is None:                                       # v1 = the imported original, when there is something newer
        old = min(vers) if len(vers) > 1 and min(vers) != new else 0
    clips = {"new": C.load(cid, new)}
    if old and int(old) != new:
        clips["old"] = C.load(cid, int(old))
    have, rigs = sorted(clips["new"]["rigs"]), [rigs] if isinstance(rigs, str) else rigs
    rig_list = have if not rigs or list(rigs) == ["both"] else list(rigs)
    for r in rig_list:
        if r not in have:
            raise AFError("E_BAD_INPUT", "%s v%d has no %s keys" % (cid, new, r), clip=cid, fix="af compare %s --rig %s" % (cid, have[0]))
    speeds = list(dict.fromkeys(float(v) for v in speeds))
    if not speeds or any(not 0 < v <= 8 for v in speeds):
        raise AFError("E_BAD_INPUT", "speeds must be between 0 and 8, got %s" % speeds, clip=cid, fix="af compare %s --speeds 1,0.25" % cid)
    fps, folder, name = float(clips["new"]["fps"]), out or out_dir(cid), clips["new"].get("name") or cid.split("/")[-1]
    os.makedirs(folder, exist_ok=True)

    notes = {r: "v%d  %s%s" % (c["_version"], (vers.get(c["_version"]) or {}).get("by", ""), "  (current)" if c["_version"] == int(man["current"])
                                else "") for r, c in clips.items()}
    plans = []
    for rig in rig_list:
        sides = [Side(clips[r], rig, r, fps, notes[r]) for r in ("old", "new") if r in clips and rig in clips[r]["rigs"]]
        ref, rside = _reference(clips, sides, rig)
        wins = [sheets.window(clips[sd.role], rig) for sd in sides]     # one window for every version: tall enough for a tossed prop
        plans.append({"rig": rig, "sides": sides, "ref": ref, "rside": rside, "xs": {sp: positions(sides, sp, fps) for sp in speeds},
                      "win": (min(w[0] for w in wins), max(w[1] for w in wins), min(w[2] for w in wins), max(w[3] for w in wins))})
    nw = workers if workers is not None else mode.workers()
    main = getattr(sys.modules.get("__main__"), "__file__", None)
    nw = 1 if main and not os.path.isfile(main) else nw   # a script read from stdin: worker processes cannot start
    ex = ProcessPoolExecutor(nw) if nw > 1 else ThreadPoolExecutor(1)
    written, stills, poses = [], [], 0
    try:
        mfut = [(sd, ex.submit(_measure, (sd.cid, sd.v, sd.rig))) for p in plans for sd in p["sides"]]
        for p in plans:                                   # the reference frames load while the rules are measured
            if p["ref"]:
                vfs = {_ref_frame(p["ref"], p["rside"].at(x))[0] for xs in p["xs"].values() for x in xs}
                raw = _ref_images(p["ref"], vfs)
                p["ref"] = p["ref"] if raw else None
            roles = (["reference"] if p["ref"] else []) + [sd.role for sd in p["sides"]]
            p["px"] = px * {1: 1.5, 2: 1.25}.get(len(roles), 1.0)     # fewer panels: bigger views
            lay = p["lay"] = Layout(roles, p["rig"], p["px"], p["win"])
            if p["ref"]:
                p["refimg"] = {vf: np.asarray(reference.fit(im, (lay.pw, lay.ph), p["ref"].get("crop"))) for vf, im in raw.items()}
            sd = p["sides"][-1]
            p["check"] = ex.submit(_check, (sd.cid, sd.v, sd.rig, p["px"], sd.n / 2, p["win"]))
        for sd, f in mfut:
            sd.flags, sd.red = f.result()
        for p in plans:                                   # every pose once, all rigs queued: the pool never waits
            p["futs"], p["crop"] = [], p["check"].result()
            for sd in p["sides"]:
                owns = {round(sd.at(x) * 1000): sd.at(x) for xs in p["xs"].values() for x in xs}
                items = [(k, o, sorted(sd.red[sd.idx(o)])) for k, o in sorted(owns.items())]
                poses += len(items)
                size = max(1, min(8, math.ceil(len(items) / (nw * 3))))
                for i in range(0, len(items), size):
                    p["futs"].append((sd.role, ex.submit(_draw, (sd.cid, sd.v, sd.rig, p["px"], p["crop"], p["win"], items[i:i + size]))))
        for p in plans:
            cache = {(role, k): data for role, f in p["futs"] for k, data in f.result()}
            written += _write(cid, name, p, speeds, cache, folder, stills)
    finally:
        ex.shutdown(wait=True, cancel_futures=True)
    still = os.path.join(folder, "%s_still.png" % name)
    sheet = Image.new("RGB", (max(im.size[0] for im in stills), sum(im.size[1] + 6 for im in stills) - 6), (0, 0, 0))
    for i, im in enumerate(stills):
        sheet.paste(im, (0, sum(s.size[1] + 6 for s in stills[:i])))
    sheet.save(still)
    return {"clip": cid, "old": clips["old"]["_version"] if "old" in clips else None, "new": clips["new"]["_version"],
            "rigs": rig_list, "speeds": speeds, "reference": any(p["ref"] for p in plans), "videos": written,
            "still": paths.rel(still), "still_path": still, "poses": poses, "workers": nw, "render_seconds": round(time.time() - t0, 1),
            "cropped_views": {p["rig"]: sorted(v for v, ok in p["crop"].items() if ok) for p in plans}}


def _write(cid, name, p, speeds, cache, folder, stills):
    """the MP4 of every speed of one rig; the first speed's marker (or middle) frame goes to the still"""
    lay, sides, ref = p["lay"], p["sides"], p["ref"]
    totals = {sd.role: max(len(sd.flags), sd.n, 1e-6) for sd in sides}
    out = []
    for si, sp in enumerate(speeds):
        t0, xs = time.time(), p["xs"][sp]
        own = {sd.role: [sd.at(x) for x in xs] for sd in sides}
        tags = {sd.role: badges(sd, own[sd.role]) for sd in sides}
        slow = "" if sp >= 1 else "   (a pose every %s frame%s)" % (fmt(sp), ", reference frames held %dx" % round(1 / sp) if ref else "")
        head = "%s   ·   %s   ·   %sx%s" % (cid, p["rig"], fmt(sp), slow)
        right = "%s  ·  %d video frames at 30 fps = %.2f s" % ("loop, 2 cycles" if sides[-1].loop else "one-shot", len(xs), len(xs) / VIDEO_FPS)
        ref_note = ("", "")
        if ref:
            crop = ref.get("crop")
            ref_note = (os.path.basename(str(ref.get("video") or ref.get("frames_dir") or "")),
                        "video frame = %d + clip frame%s" % (int(ref["start"]), "   crop %s" % ",".join(str(int(c)) for c in crop) if crop else ""))
        base = lay.base(head, right, sides, ref_note)
        path = os.path.join(folder, "%s_%s_%sx.mp4" % (name, p["rig"], fmt(sp)))
        tmp = path[:-4] + ".part.mp4"
        w = imageio_ffmpeg.write_frames(tmp, lay.size, fps=VIDEO_FPS, codec="libx264", pix_fmt_out="yuv420p", quality=None,
                                        macro_block_size=2, ffmpeg_log_level="error",
                                        output_params=["-crf", "20", "-preset", "fast", "-movflags", "+faststart"])
        w.send(None)
        fresh = [j for j, t in enumerate(tags[sides[-1].role]) if any(f for _, _, f in t)]
        still_j = fresh[0] if fresh else len(xs) // 2
        try:
            for j in range(len(xs)):
                panels = []
                if ref:
                    vf, over = _ref_frame(ref, own[p["rside"].role][j])
                    panels.append({"role": "reference", "img": p["refimg"].get(vf), "line": "video frame %d%s" % (vf, " (its move ends here)" if over else ""),
                                   "bad": False, "tags": []})
                for sd in sides:
                    o = own[sd.role][j]
                    i = sd.idx(o)
                    bad = sorted(sd.flags[i])
                    arr = np.frombuffer(zlib.decompress(cache[(sd.role, round(o * 1000))]), np.uint8).reshape(lay.ph, lay.pw, 3)
                    panels.append({"role": sd.role, "img": arr, "line": ("frame %s / %s" % (fmt(o), fmt(sd.n))).ljust(18), "bad": bool(bad),
                                   "tags": tags[sd.role][j], "pos": o,
                                   "foot": ("frame %d fails: %s" % (i, ", ".join(bad))) if bad else "frame %d: every rule passes" % i})
                img = lay.frame(base, panels, totals)
                w.send(img.tobytes())
                if si == 0 and j == still_j:
                    stills.append(img)
            w.close()
            os.replace(tmp, path)                         # a half-written video never takes the real name
        except BaseException:
            with contextlib.suppress(Exception):          # keep the first error; ffmpeg may complain on close too
                w.close()
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
        out.append({"rig": p["rig"], "speed": sp, "file": paths.rel(path), "path": path, "frames": len(xs), "size": list(lay.size),
                    "seconds": round(time.time() - t0, 1)})
    return out
