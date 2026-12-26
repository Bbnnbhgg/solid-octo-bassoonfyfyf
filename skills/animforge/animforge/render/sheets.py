"""Pictures of a clip: the 4-angle contact sheet (sheet.png), the filmstrip, and single 4-view frames for videos.

Drawn with Tools/baker/view4.py (solid boxes, orthographic front / right side / 3/4 / back, HumanoidRootPart space, the floor grid),
from the clip's curves as Studio would play them. A red frame number = a rule fails there; a red outline = a part more than 0.1 studs
inside another. Orange "look" = one of the shared checker's warnings (a tipped head, a body jump): nothing failed, a person has to look.
The reference video's frame is the top row when the clip knows its source frames.
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..core import clip as C
from ..keypose import air as AIR
from . import reference
import joint_check as JC  # noqa: E402
import view4 as V4  # noqa: E402


ORANGE = (205, 105, 0)


def window(clip, rig):
    """what the views show (x0, x1, y0, y1 in studs): view4's own window, taller for a prop tossed over its top edge"""
    x0, x1, y0, y1 = V4.WINDOW[rig]
    top = AIR.tops(clip, rig)
    return (x0, x1, y0, y1 if top is None else max(y1, round(top + 0.3, 1)))


def pick_frames(clip, columns=12, rig=None):
    """the frames of the columns: evenly spread, the end pose, and every Hit / Land / Release; a rig's own length and markers"""
    mt = C.meta(clip, rig)
    n = int(mt["frames"])
    last = n - 1 if mt["loop"] else n
    step = max(1, int(round(last / max(columns - 1, 1))))
    fr = list(range(0, last + 1, step))
    if fr[-1] != last:
        fr.append(last)
    for mk in mt["markers"]:
        f = int(round(mk["frame"]))
        if mk["name"] in ("Hit", "Land", "Release") and 0 <= f <= last and f not in fr:
            fr.append(f)
    return sorted(set(fr))


def rig_block(clip, rig, frames, px=13.0, checks=True, title=None):
    """one rig: 4 rows (views) x len(frames) columns, red where a rule fails"""
    rg = C.checked_rig(clip, rig)
    anim = C.sample(clip, rig)
    flags = red = None
    warn, warned = [], set()
    if checks:
        from ..gates import auto
        flags, red = auto.frame_marks(clip, rig)       # what fails on each frame, as the gates judge it
        warn, warned = auto.look_marks(clip, rig)
    font = ImageFont.load_default(11)
    fps = float(clip["fps"])
    tiles, win = [], window(clip, rig)
    for f in frames:
        W = AIR.in_view(clip, JC.pose(rg, anim, f / fps), f)
        fi = min(f, len(flags) - 1) if flags else 0
        tiles.append([Image.fromarray(V4.render(rg, W, v, px, window=win, red=red[fi] if red else ())) for v in V4.ORDER])
    tw, th = tiles[0][0].size
    img = Image.new("RGB", (46 + tw * len(frames), 18 + th * 4 + 26), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.text((4, 2), title or rig, fill=(20, 20, 20), font=ImageFont.load_default(13))
    from ..gates import accept
    said = ["LOOK: " + "; ".join(warn)] if warn else []
    said += ["accepted by the owner on this clip: " + accept.say(e) for e in clip.get("accepted") or [] if e.get("rig") == rig and any(flags or ())]
    if said:
        d.text((4 + d.textlength(title or rig, font=ImageFont.load_default(13)) + 16, 3), "   |   ".join(said), fill=ORANGE, font=font)
    for r, v in enumerate(V4.ORDER):
        d.text((3, 18 + r * th + th // 2 - 6), v, fill=(70, 70, 80), font=font)
    hits = {int(round(mk["frame"])): mk["name"] for mk in C.meta(clip, rig)["markers"]}
    for c, f in enumerate(frames):
        x = 46 + c * tw
        for r, t in enumerate(tiles[c]):
            img.paste(t, (x, 18 + r * th))
        bad = ", ".join(sorted(flags[min(f, len(flags) - 1)])) if flags else ""
        lab = "%d%s" % (f, (" " + hits[f]) if f in hits else "")
        d.text((x + 3, 18 + 4 * th + 1), lab, fill=(200, 20, 20) if bad else (20, 20, 20), font=font)
        if bad:
            d.text((x + 3, 18 + 4 * th + 13), bad[:int(tw / 5.5)], fill=(200, 20, 20), font=ImageFont.load_default(9))
        elif f in warned:
            d.text((x + 3, 18 + 4 * th + 13), "look", fill=ORANGE, font=ImageFont.load_default(9))
        d.line([x, 18, x, 18 + 4 * th], fill=(255, 255, 255), width=2)
    return img


def timing(clip, rig_list=None):
    """length and markers in words; per rig when they differ (a pack's Mine1: R6 33 frames, Hit@15; R15 37 frames, Hit@18)"""
    said = {}
    for rig in rig_list or sorted(clip["rigs"]):
        mt = C.meta(clip, rig)
        said[rig] = "%g frames%s  markers: %s" % (mt["frames"], " loop" if mt["loop"] else "",
                                                  ", ".join("%s@%g" % (m["name"], m["frame"]) for m in mt["markers"]) or "none")
    return next(iter(said.values())) if len(set(said.values())) == 1 else "   |   ".join("%s %s" % kv for kv in said.items())


def contact_sheet(clip, out, rig_list=None, columns=12, px=13.0, checks=True, header=None):
    """sheet.png: the reference row (when known), then every rig's 4-view block at the same frames; a rig with its own length or its own
    place in the video gets its own reference row"""
    blocks, last, tile = [], None, (int(px * 8.4), int(px * 8.6))
    rig_list = rig_list or sorted(clip["rigs"])
    for rig in rig_list:
        frames = pick_frames(clip, columns, rig)
        ref = reference.info(clip, rig) or {}
        key = (frames, ref.get("start"), ref.get("end"), ref.get("video"))
        row = reference.row(clip, frames, tile, rig) if key != last else None
        last = key
        if row is not None:
            strip = Image.new("RGB", (46 + row.size[0], row.size[1] + 4), (255, 255, 255))
            strip.paste(row, (46, 0))
            ImageDraw.Draw(strip).text((3, row.size[1] // 2 - 6), "video", fill=(70, 70, 80), font=ImageFont.load_default(11))
            blocks.append(strip)
        blocks.append(rig_block(clip, rig, frames, px, checks, "%s %s v%s" % (rig, clip["id"], clip.get("_version", "?"))))
    img = Image.new("RGB", (max(b.size[0] for b in blocks), sum(b.size[1] for b in blocks) + 30), (255, 255, 255))
    ImageDraw.Draw(img).text((4, 6), header or "%s  %s" % (clip["id"], timing(clip, rig_list)), fill=(10, 10, 10), font=ImageFont.load_default(14))
    y = 30
    for b in blocks:
        img.paste(b, (0, y))
        y += b.size[1]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out)
    return out


def filmstrip(clip, out, rig=None, columns=10, px=15.0):
    """one row per rig of front and 3/4 views at the picked frames (quick look at the arcs)"""
    rows = []
    for rg_name in [rig] if rig else sorted(clip["rigs"]):
        frames = pick_frames(clip, columns, rg_name)
        rg = C.checked_rig(clip, rg_name)
        anim = C.sample(clip, rg_name)
        fps = float(clip["fps"])
        tiles, win = [], window(clip, rg_name)
        for f in frames:
            W = AIR.in_view(clip, JC.pose(rg, anim, f / fps), f)
            a = Image.fromarray(V4.render(rg, W, "front", px, window=win))
            b = Image.fromarray(V4.render(rg, W, "3/4", px, window=win))
            t = Image.new("RGB", (a.size[0], a.size[1] * 2), (255, 255, 255))
            t.paste(a, (0, 0))
            t.paste(b, (0, a.size[1]))
            ImageDraw.Draw(t).text((3, 2), "%s %d" % (rg_name, f), fill=(30, 30, 30), font=ImageFont.load_default(11))
            tiles.append(t)
        tw, th = tiles[0].size
        row = Image.new("RGB", (tw * len(tiles), th), (255, 255, 255))
        for i, t in enumerate(tiles):
            row.paste(t, (i * tw, 0))
        rows.append(row)
    img = Image.new("RGB", (max(r.size[0] for r in rows), sum(r.size[1] for r in rows)), (255, 255, 255))
    y = 0
    for r in rows:
        img.paste(r, (0, y))
        y += r.size[1]
    img.save(out)
    return out


def four_views(clip, rig, fr, px=17.0, track=None, rg=None, anim=None, label=None):
    """one frame (any fraction) as a 4-view strip: a PIL image"""
    rg = rg or C.checked_rig(clip, rig)
    if anim is not None:
        W = JC.pose(rg, anim, fr / float(clip["fps"]))
    else:
        W = C.world(clip, rig, fr, track)
    img = V4.views(rg, W, label or "", px)
    return img


def as_array(img):
    return np.asarray(img.convert("RGB"))
