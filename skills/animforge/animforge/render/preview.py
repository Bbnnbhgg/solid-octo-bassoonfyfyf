"""preview.mp4: a clip as a small video, R6 and R15 next to each other from two sides, normal speed three times and then slow. With its effects (effects.py) it plays on a dark stage."""
import os
from collections import Counter

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

from ..core import clip as C, mode
from ..keypose import air as AIR
from ..bundle.recipes import ELEMENTS
from .sheets import window
from . import effects as FXS
import joint_check as JC  # noqa: E402
import view4 as V4  # noqa: E402

VIEWS = ("3/4", "side")


def wide(w):
    """a little more room than the sheet has: a raised blade stays in the picture"""
    return (w[0] - .9, w[1] + .9, w[2] - .5, w[3] + 1.3)


def roomy(w, plays):
    """and more still for a streak, a shockwave and flying rocks"""
    side, top = (max(v) for v in zip(*(p.reach() for p in plays)))
    side = max(6.6, min(side + .5, 9.5))
    return (min(w[0], -side), max(w[1], side), w[2] + .1, max(w[3] + .5, min(top + .4, 9)))


def make(clip, out, times=None, light=None, small=False, fx=None):
    """light (af mode light): smaller, 30 pictures a second, once at normal speed. fx: the move's effects (a bundle's "vfx" events), drawn too"""
    light = mode.light() if light is None else light
    FPS, PX, times = (30, 22.0, times or 2) if light else (60, 30.0, times or 3)
    rig_list = sorted(clip["rigs"], key=lambda r: r != "R6")
    fps, side, play = float(clip["fps"]), {}, {}
    fx = [e for e in fx or [] if not e.get("element") or e.get("theme") in ELEMENTS]                    # the others show nothing in this colour
    if fx:
        from ..bundle import analyze
        info = analyze.analyze(clip)
        play = {r: FXS.Effects(clip, r, fx, info) for r in rig_list}
    for r in rig_list:
        side[r] = (C.checked_rig(clip, r), C.sample(clip, r), roomy(wide(window(clip, r)), play.values()) if fx else wide(window(clip, r)), float(C.meta(clip, r)["frames"]))
    if fx:
        PX = min(PX, (PX / 30) * 460 / max(s[2][1] - s[2][0] for s in side.values()))
    N, done, bodies, w = max(s[3] for s in side.values()), {}, {}, None
    if fx and N / fps > 2.5:                                                                            # a long loop: every round would be drawn anew
        times = 1
    step, loop = fps / FPS, bool(clip.get("loop"))
    # (frame, speed, frames since the start): the last pose is held for a moment, and what flies goes on flying
    late = min(.7, max(.35, max(p.over() for p in play.values()) - N / fps)) if fx else 0
    plan, rest = [], 24 if not fx else int(FPS * late)
    for k in range(times):
        plan += [(min(i * step, N), 1, i * step + (k * N if loop else 0)) for i in range(int(round(N / step)) + 1)] + ([] if loop else [(N, 1, N + i * step) for i in range(1, rest + 1)])
    slow = int(round(N / step)) * 4
    plan += [(min((i // 2) * step / 2, N), .25, (i // 2) * step / 2) for i in range(slow + 1)] + [(N, .25, N + (i // 2) * step) for i in range(24 if not fx else int(FPS * late))]

    key = lambda t, clock: (round(t, 3), round(clock, 3) if fx else 0)
    keys = [key(t, clock) for t, _, clock in plan]
    want, body = Counter(keys), Counter(t for t, _ in set(keys))                                        # how often each one is still needed: then it goes (a 4 s loop took 4 GB)

    def picture(t, speed, clock):
        t, clock = key(t, clock)
        if (t, clock, speed) in done:
            return done[t, clock, speed]
        if (t, clock) not in done:
            ims = []
            for v in VIEWS:
                for r in rig_list:
                    rg, anim, win, n = side[r]
                    f = min(t, n)
                    if (f, v, r) not in bodies:
                        W = AIR.in_view(clip, JC.pose(rg, anim, f / fps), f)
                        bodies[f, v, r] = V4.render(rg, W, v, PX, window=win), W
                    im, W = bodies[f, v, r]
                    ims.append(Image.fromarray(play[r].draw(im, v, win, PX, clock / fps, W) if fx else im))
            cw, ch = max(i.size[0] for i in ims), max(i.size[1] for i in ims)
            im = Image.new("RGB", (cw * len(rig_list), ch * 2 + 34), tuple(int(c * .6) for c in FXS.BG) if fx else (255, 255, 255))
            for n, i in enumerate(ims):
                im.paste(i, ((n % len(rig_list)) * cw, 34 + (n // len(rig_list)) * ch))
            body[t] -= 1
            if not body[t]:
                for k in [k for k in bodies if k[0] == t]:
                    del bodies[k]
            done[t, clock] = im.crop((0, 0, im.size[0] - im.size[0] % 2, im.size[1] - im.size[1] % 2))
        im = done[t, clock].copy()
        said = [m["name"] for m in clip.get("markers") or [] if abs(m["frame"] - t) < 1]
        ImageDraw.Draw(im).text((10, 7), "%s   %s   %s   frame %d of %d%s" % (" | ".join(rig_list), clip["name"], "normal speed" if speed == 1 else "slow, %gx" % speed,
                                                                      t, N, "   " + " ".join(said) if said else ""), fill=(235, 235, 240) if fx else (20, 20, 20), font=ImageFont.load_default(17))
        done[t, clock, speed] = im.tobytes(), im.size
        return done[t, clock, speed]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    try:
        for t, sp, clock in plan:
            data, size = picture(t, sp, clock)
            k = key(t, clock)
            want[k] -= 1
            if not want[k]:
                for old in (k, k + (1,), k + (.25,)):
                    done.pop(old, None)
            if w is None:
                w = imageio_ffmpeg.write_frames(out + ".part.mp4", size, fps=FPS, codec="libx264", pix_fmt_out="yuv420p", quality=None, macro_block_size=2,
                                                ffmpeg_log_level="error", output_params=["-crf", "30" if small else "20", "-preset", "slow" if small else "veryfast", "-tune", "animation", "-movflags", "+faststart"])
                w.send(None)
            w.send(data)
    finally:
        if w is not None:
            w.close()
    os.replace(out + ".part.mp4", out)
    return out
