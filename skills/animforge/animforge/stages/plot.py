"""timing.png: the motion-energy curve with the key moments marked, over a row of the tracked crops (one per frame), so a person or
an AI can check in one look whether the strike / hit / contacts sit on the right frames."""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

COLORS = {"windup_start": (80, 160, 255), "strike": (255, 150, 40), "hit": (230, 40, 40), "recovery_end": (60, 170, 90),
          "start": (80, 160, 255), "peak": (230, 40, 40), "end": (60, 170, 90), "contact": (150, 80, 220)}
CHANNEL_COLORS = {"diff": (170, 170, 200), "shape": (200, 170, 170), "speed": (170, 200, 170)}


def _font(n):
    try:
        return ImageFont.load_default(n)
    except TypeError:
        return ImageFont.load_default()


def draw(timing, frames_dir, crops, out, title=""):
    E = np.asarray(timing["energy"], float)
    T = len(E)
    col = int(max(14, min(56, 1500 // max(1, T))))
    left, top, ph = 46, 34, 230
    W = left + col * T + 16
    th = int(col * 1.25)
    every = max(1, int(np.ceil(36 / col)))
    H = top + ph + 40 + th + 50
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    f10, f12 = _font(10), _font(13)
    d.text((6, 6), title, fill=(0, 0, 0), font=f12)
    x = lambda i: left + col * i + col / 2                                       # frame i's column centre
    top_v = max(1e-6, float(np.nanmax(E)) * 1.08)
    y = lambda v: top + ph - ph * float(v) / top_v
    d.rectangle([left, top, left + col * T, top + ph], outline=(160, 160, 160))
    m = timing.get("moments") or {}
    if "strike" in m:                                                            # shaded strike window
        a, b = m["strike"]["frames"]
        d.rectangle([x(a), top + 1, x(b), top + ph - 1], fill=(255, 236, 214))
    for a, b in m.get("holds") or []:
        d.rectangle([x(a), top + ph - 8, x(b), top + ph - 1], fill=(200, 220, 255))
    lv = m.get("levels") or {}
    if lv.get("rest") is not None:
        yy = y(lv["rest"])
        for xx in range(left, left + col * T, 8):
            d.line([xx, yy, xx + 4, yy], fill=(150, 150, 150))
        d.text((left + 3, yy - 12), "rest", fill=(120, 120, 120), font=f10)
    for name, ch in (timing.get("channels") or {}).items():                      # faint channel curves, scaled to E
        c = np.asarray(ch, float)
        if np.nanmax(c) > 0:
            c = c / np.nanmax(c) * float(np.nanmax(E))
            d.line([(x(i), y(c[i])) for i in range(1, T)], fill=CHANNEL_COLORS.get(name, (190, 190, 190)), width=1)
    d.line([(x(i), y(E[i])) for i in range(1, T)], fill=(20, 20, 20), width=2)
    for i in range(1, T):
        d.ellipse([x(i) - 2, y(E[i]) - 2, x(i) + 2, y(E[i]) + 2], fill=(20, 20, 20))
    marks = []
    for name in ("windup_start", "hit", "recovery_end", "start", "peak", "end"):
        if name in m and m[name].get("frame") is not None:
            marks.append((m[name]["frame"], name, m[name].get("confidence")))
    for c in m.get("contacts") or []:
        marks.append((c["frame"], "contact " + c.get("side", ""), c.get("confidence")))
    for k, (f, name, conf) in enumerate(sorted(marks)):
        colr = COLORS.get(name.split()[0], (90, 90, 90))
        d.line([x(f), top, x(f), top + ph + 40 + th], fill=colr, width=2)
        label = "%s %d%s" % (name, f, " (%.2f)" % conf if conf is not None else "")
        lw = d.textlength(label, font=f10)
        lx = x(f) + 3 if x(f) + 3 + lw < W - 4 else x(f) - 3 - lw          # near the right edge: the label goes left of its line
        ly = top + 4 + 13 * (k % 4)
        d.rectangle([lx - 1, ly, lx + lw + 1, ly + 12], fill=(255, 255, 255))
        d.text((lx, ly), label, fill=colr, font=f10)
    start = timing.get("start", 0)
    for i in range(T):                                                           # x axis: clip frame and video frame
        if i % max(1, every) == 0 or i == T - 1:
            d.text((x(i) - 8, top + ph + 3), str(i), fill=(0, 0, 0), font=f10)
            d.text((x(i) - 14, top + ph + 16), "v%d" % (start + i), fill=(110, 110, 110), font=f10)
    ty = top + ph + 40
    for i in range(0, T, every):
        p = os.path.join(frames_dir, "f_%05d.png" % (start + i))
        if not os.path.exists(p):
            continue
        im = Image.open(p).convert("RGB")
        if crops is not None:
            im = im.crop(tuple(int(v) for v in crops[i]))
        tw = col * every - 2
        s = min(tw / im.size[0], th / im.size[1])
        im = im.resize((max(1, int(im.size[0] * s)), max(1, int(im.size[1] * s))), Image.LANCZOS)
        img.paste(im, (int(left + col * i + (tw - im.size[0]) / 2), ty))
    note = "black: motion energy (the weighted channels, smoothed); thin: the channels (diff purple, shape red, speed green: plotted, " \
           "not mixed); dashed: rest level; orange band: strike; blue bars: holds"
    d.text((6, H - 30), note, fill=(90, 90, 90), font=f10)
    d.text((6, H - 16), "confidence: %s   method: %s" % (timing.get("confidence"), timing.get("method", "")), fill=(90, 90, 90), font=f10)
    img.save(out)
    return out
