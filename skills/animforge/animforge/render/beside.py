"""One video per clip for the owner: their reference video next to our R6 and R15, both seen through the video's own camera (from the match),
and under them the same poses whole, from fixed sides, so the feet show. First at normal speed, then at 0.25x.

    af compare <clip> --beside [--rigs R6,R15] [--frames 0,5,12]   -> Renders\\beside\\<clip>\\<name>_beside.mp4 (or a picture of those frames)

Needs a match (af match): its solved cameras are joined up over time (`Cams`) and ride with our torso over the floor, because the match
measures the camera from the torso. Library\\<clip>\\beside.json (optional) says what the match does not:
    {"crop": [x0, y0, x1, y1],            the part of the video to show (its own pixels)
     "cams": {"8": [x, y, z, yaw, pitch, roll, f]},     cameras for frames the match has none for
     "still": [[10, 21]],                 spans the camera stands still in (their mean is used)
     "views": ["3/4", "side"], "times": 2, "title": "..."}

60 pictures a second: our poses are drawn at every half frame at 1x and every quarter frame at 0.25x; the video's own 30 a second are held."""
import os
from concurrent.futures import ProcessPoolExecutor

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..core import clip as C, paths, rigs as RG
from ..core.errors import AFError
from ..keypose import air as AIR
from ..match import cam as CAM, draw as DR, solve as S, store as ST
from . import reference as REF
import view4 as V4  # noqa: E402  (vendor\baker, on sys.path through core.paths)

FPS, TOP, LOW, GAP, HEAD = 60, (640, 470), (318, 372), 4, 40
BG, INK, DIM = (22, 24, 30), (240, 242, 246), (150, 156, 168)
_J = {}


def font(n, bold=False):
    try:
        return ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf", n)
    except OSError:
        return ImageFont.load_default(n)


class Cams:
    """the video's camera at any clip frame: the solved ones, joined by straight lines"""

    def __init__(self, m, opts):
        c = {int(k): list(v["cam"]) for k, v in m["solved"].items()}
        c.update({int(k): list(v) for k, v in (opts.get("cams") or {}).items()})
        for a, b in opts.get("still") or []:
            mean = np.mean([v for k, v in c.items() if a <= k <= b], 0)
            c.update({k: mean.tolist() for k in range(int(a), int(b) + 1)})
        self.ks, self.size = sorted(c), m["reference"]["size"]
        self.A = np.array([c[k] for k in self.ks], float)
        self.A[:, 3] = np.degrees(np.unwrap(np.radians(self.A[:, 3])))

    def at(self, t, torso):
        v = [float(np.interp(t, self.ks, self.A[:, i])) for i in range(7)]
        v[0] += torso[0]
        v[2] += torso[2]
        return CAM.Cam.of(v, self.size)


def options(cid):
    p = os.path.join(ST.folder(cid), "beside.json")
    return C.read_json(p) if os.path.exists(p) else {}


def _setup(cid, rigs, version):
    if (cid, version) in _J:
        return _J[(cid, version)]
    clip, m, o = C.load(cid, version), ST.need(cid), options(cid)
    j = {"clip": clip, "m": m, "o": o, "cams": Cams(m, o), "crop": o.get("crop") or [0, 0, *m["reference"]["size"]]}
    j["rigs"] = {r: {"tr": C.Track(clip, r), "rg": C.checked_rig(clip, r), "body": S.Body(r, clip.get("prop"))} for r in rigs}
    _J[(cid, version)] = j
    return j


def torso_of(rig, W):
    """the middle of the 2 x 2 x 1 torso the match solves"""
    return W["Torso"][:3, 3] if rig == "R6" else .8 * W["UpperTorso"][:3, 3] + .2 * W["LowerTorso"][:3, 3]


def pose_tiles(job):
    """every picture of our rigs at one clip frame: {(rig, view): RGB array}"""
    cid, rigs, version, t = job
    j, out = _setup(cid, rigs, version), {}
    x0, y0, x1, y1 = j["crop"]
    for r, d in j["rigs"].items():
        W = RG.fk(d["rg"], d["tr"].pose(t))
        Q = RG.Ry(-float(j["m"].get("front") or 0.0))                      # the match's camera is in the map's axes, where the root faces `front`
        V = {q: (Q @ W[n][:3, 3], Q @ W[n][:3, :3]) for q, n in d["body"].short.items() if n in W}
        im, _ = DR.figure(j["cams"].at(t, Q @ torso_of(r, W)), d["body"], V, j["crop"], int(round(min(TOP[0], TOP[1] * (x1 - x0) / (y1 - y0)))))
        out[r, "cam"] = np.asarray(im)
        W = AIR.in_view(j["clip"], W, t)
        for v in j["o"].get("views") or ["3/4", "side"]:
            g = V4.render(d["rg"], W, v, 46.0, window=tuple(j["o"].get("window") or (-3.5, 3.4, -3.35, 4.7)))
            out[r, v] = np.asarray(g)
    return t, out


def fit(im, size, bg=BG):
    im = im if isinstance(im, Image.Image) else Image.fromarray(im)
    s = min(size[0] / im.size[0], size[1] / im.size[1])
    q = im.resize((max(1, int(im.size[0] * s)), max(1, int(im.size[1] * s))), Image.LANCZOS)
    out = Image.new("RGB", size, bg)
    out.paste(q, ((size[0] - q.size[0]) // 2, (size[1] - q.size[1]) // 2))
    return out


def reference(j, t):
    """the video's picture at a clip frame and whether the video has ended"""
    a, b = int(j["m"]["reference"]["start"]), int(j["m"]["reference"]["end"])
    v = a + int(np.floor(t + 1e-6))
    img = REF.frame(j["m"]["reference"], min(v, b))
    if img is None:
        raise AFError("E_BAD_INPUT", "video frame %d of %s cannot be read" % (v, j["m"]["reference"]["video"]))
    return fit(img.crop(tuple(int(q) for q in j["crop"])), TOP), v > b


def compose(j, cid, t, tiles, speed, refs):
    """one picture of the video"""
    rigs, views = list(j["rigs"]), j["o"].get("views") or ["3/4", "side"]
    w = TOP[0] * (1 + len(rigs)) + GAP * len(rigs)
    im = Image.new("RGB", (w - w % 2, HEAD + TOP[1] + GAP + LOW[1]), BG)
    d = ImageDraw.Draw(im)
    k = int(np.floor(t + 1e-6))
    if k not in refs:
        refs[k] = reference(j, t)
    ref, over = refs[k]
    im.paste(Image.blend(ref, Image.new("RGB", TOP, BG), .55) if over else ref, (0, HEAD))
    if over:
        d.text((TOP[0] // 2, HEAD + TOP[1] // 2), "the video ends here", font=font(24, True), fill=INK, anchor="mm")
    d.text((12, HEAD // 2), "Your video", font=font(20, True), fill=INK, anchor="lm")
    for i, r in enumerate(rigs):
        x = (i + 1) * (TOP[0] + GAP)
        im.paste(fit(tiles[r, "cam"], TOP), (x, HEAD))
        d.text((x + 12, HEAD // 2), "%s, through your video's camera" % r, font=font(20, True), fill=INK, anchor="lm")
        for n, v in enumerate(views):
            im.paste(fit(tiles[r, v], LOW), (x + n * (LOW[0] + GAP), HEAD + TOP[1] + GAP))
    y, N = HEAD + TOP[1] + GAP, float(j["clip"]["frames"])
    d.text((20, y + 26), j["o"].get("title") or cid, font=font(26, True), fill=INK)
    d.text((20, y + 66), "normal speed" if speed == 1 else "%gx slow motion" % speed, font=font(30, True), fill=(255, 208, 90))
    d.text((20, y + 112), "frame %d of %d   (%.2f s)" % (k, N, t / j["clip"]["fps"]), font=font(20), fill=DIM)
    past = [m for m in j["clip"].get("markers") or [] if m["frame"] <= t + 1e-6]
    X = lambda f: 24 + (TOP[0] - 48) * f / N
    d.rounded_rectangle([24, y + 190, TOP[0] - 24, y + 202], 6, fill=(60, 64, 76))
    d.rounded_rectangle([24, y + 190, max(X(t), 36), y + 202], 6, fill=(120, 170, 255))
    for n, m in enumerate(j["clip"].get("markers") or []):
        d.line([X(m["frame"]), y + 182, X(m["frame"]), y + 210], fill=(255, 208, 90), width=3)
        d.text((X(m["frame"]), y + 176 if n % 2 == 0 else y + 216), m["name"], font=font(15), fill=INK if m in past else DIM, anchor="ms" if n % 2 == 0 else "mt")
    return im


def times(j):
    """[(clip frame, speed)] of the whole video: normal speed a few times, then 0.25x"""
    N, out = float(j["clip"]["frames"]), []
    for _ in range(int(j["o"].get("times", 2))):
        out += [(min(i * .5, N), 1) for i in range(int(N * 2) + 1)] + [(N, 1)] * 20
    out += [(min((i // 2) * .25, N), .25) for i in range(int(N * 8) + 1)] + [(N, .25)] * 24
    return out


def make(cid, rigs=None, version=None, frames=None, workers=2):
    if not ST.need(cid).get("solved"):
        raise AFError("E_BAD_INPUT", "%s has no solved match: its camera is needed" % cid, fix="af match %s" % cid)
    clip = C.load(cid, version)
    rigs = tuple(rigs or sorted(clip["rigs"], key=lambda r: (r != "R6", r)))
    j = _setup(cid, rigs, version)
    plan = [(float(t), .25) for t in frames] if frames else times(j)
    need = sorted({t for t, _ in plan})
    folder = os.path.join(paths.RENDERS, "beside", *cid.split("/"))
    os.makedirs(folder, exist_ok=True)
    name, refs = cid.split("/")[-1], {}
    with ProcessPoolExecutor(max(1, int(workers))) as ex:
        tiles = dict(ex.map(pose_tiles, [(cid, rigs, version, t) for t in need], chunksize=4))
    if frames:
        ims = [compose(j, cid, t, tiles[t], sp, refs) for t, sp in plan]
        out = Image.new("RGB", (ims[0].size[0], sum(i.size[1] + 6 for i in ims)))
        for n, i in enumerate(ims):
            out.paste(i, (0, n * (i.size[1] + 6)))
        p = os.path.join(folder, "%s_frames.jpg" % name)
        out.save(p, quality=88)
        return {"picture": p, "frames": need}
    p = os.path.join(folder, "%s_beside.mp4" % name)
    done, w = {}, None
    try:
        for t, sp in plan:
            if (t, sp) not in done:
                done = {(t, sp): compose(j, cid, t, tiles[t], sp, refs)}
            im = done[t, sp]
            if w is None:
                w = imageio_ffmpeg.write_frames(p + ".part.mp4", im.size, fps=FPS, codec="libx264", pix_fmt_out="yuv420p", quality=None, macro_block_size=2,
                                                ffmpeg_log_level="error", output_params=["-crf", "19", "-preset", "fast", "-movflags", "+faststart"])
                w.send(None)
            w.send(im.tobytes())
    finally:
        if w is not None:
            w.close()
    os.replace(p + ".part.mp4", p)
    return {"video": p, "seconds": round(len(plan) / FPS, 1), "poses": len(need)}
