"""Four views of a clip (front, right side, 3/4 front-right from above, back), drawn from the pack as Studio plays it.

    python view4.py PACK.rbxmx --rig R6 --anim Mine1 --prop PROP.json --sheet OUT.png [--every 3] [--checks]

Every part is a solid box, lit from the camera's upper left, outlined; a held tool is drawn from its prop file. Orthographic cameras,
the same scale for every view, in HumanoidRootPart space (the root motion shows). The floor is the grey line (or grid, 3/4 view).
With --checks (rules_check.py) a frame number turns red where a rule fails and parts more than 0.1 studs inside another are outlined red.

As a module: img = views(rig, W, ...) -> PIL image of the four views of one pose W (joint_check.pose).
travel=studs (opt-in, 2026-12-21): how far the character has come. The floor then moves under it (the 3/4 view's grid, and one-stud
stripes under the side view's floor line), so a planted foot stays on its stripe and a sliding one leaves it. Without it nothing changes.
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import joint_check as JC  # noqa: E402
import rules_check as RC  # noqa: E402

VIEWS = {"front": (0.0, 0.0), "side": (90.0, 0.0), "3/4": (45.0, 22.0), "back": (180.0, 0.0)}   # yaw from the front, elevation
ORDER = ["front", "side", "3/4", "back"]
WINDOW = {"R6": (-4.2, 4.2, -3.4, 5.2), "R15": (-4.2, 4.2, -3.4, 5.2)}                       # x0, x1, y0, y1 studs
BG = np.array([236, 238, 242], float)
BOX = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)       # a box's corners, in half sizes


def camera(view):
    """forward (into the screen), right, up, for a camera looking at the character from yaw degrees round from its front"""
    yaw, el = VIEWS[view]
    yr, er = np.radians(yaw), np.radians(el)
    pos = np.array([np.sin(yr) * np.cos(er), np.sin(er), -np.cos(yr) * np.cos(er)])  # the camera's direction from the character
    f = -pos
    r = np.cross(f, [0.0, 1.0, 0.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return f, r, u


def draw_list(rig, W):
    """(name, 4x4, size, colour) of every body part and tool part"""
    out = []
    for n, (M, size) in RC.part_boxes(rig, W).items():
        if n.startswith("tool:"):
            q = next(q for q in rig["prop"]["parts"] if "tool:" + q["name"] == n)
            col = tuple(q.get("color", (150, 150, 150)))
        else:
            col = JC.colour(n)
        out.append((n, M, size, np.asarray(col, float)))
    return out


def render(rig, W, view, px=21.0, window=None, red=(), travel=None):
    """one view: an RGB array"""
    x0, x1, y0, y1 = window or WINDOW[rig["rig"]]
    w, h = int(round((x1 - x0) * px)), int(round((y1 - y0) * px))
    f, r, u = camera(view)
    centre = np.array([0.0, (y0 + y1) / 2, 0.0])
    cx = (x0 + x1) / 2
    xs = (np.arange(w) + 0.5) / px + x0 - cx
    ys = y1 - (np.arange(h) + 0.5) / px - centre[1]
    X, Y = np.meshgrid(xs, ys)
    O = centre + X[..., None] * r + Y[..., None] * u - 30.0 * f            # ray origins, behind the camera plane
    O = O.reshape(-1, 3)
    best = np.full(len(O), np.inf)
    ids = np.full(len(O), -1)
    nrm = np.zeros((len(O), 3))
    items = draw_list(rig, W)
    index = np.arange(len(O)).reshape(h, w)
    for i, (n, M, size, col) in enumerate(items):
        R, c, hh = M[:3, :3], M[:3, 3], size / 2
        # only the pixels under the box's own outline (and two round it) can hit it: the same picture, several times faster
        k = c + (BOX * hh) @ R.T - centre
        a, b = (k @ r - xs[0]) * px, (ys[0] - k @ u) * px
        sub = index[max(0, int(np.floor(b.min())) - 2):max(0, int(np.ceil(b.max())) + 3),
                    max(0, int(np.floor(a.min())) - 2):max(0, int(np.ceil(a.max())) + 3)].ravel()
        if not len(sub):
            continue
        o = (O[sub] - c) @ R
        d = f @ R
        d = np.where(np.abs(d) < 1e-9, 1e-9, d)
        t1, t2 = (-hh - o) / d, (hh - o) / d
        tmin, tmax = np.minimum(t1, t2), np.maximum(t1, t2)
        tn, tf = tmin.max(1), tmax.min(1)
        hit = (tn <= tf) & (tf > 0) & (tn < best[sub])
        if not hit.any():
            continue
        ax = tmin.argmax(1)
        sgn = -np.sign(d[ax])
        nw = (R[:, ax].T * sgn[:, None])
        on = sub[hit]
        best[on], ids[on], nrm[on] = tn[hit], i, nw[hit]
    L = -f + 0.75 * u - 0.45 * r
    L /= np.linalg.norm(L)
    img = np.tile(BG, (len(O), 1))
    # floor
    floor = -rig["rootHeight"]
    if abs(f[1]) > 1e-3:
        tfl = (floor - O[:, 1]) / f[1]
        P = O + tfl[:, None] * f
        on = (tfl > 0) & (tfl < best) & (np.abs(P[:, 0]) < 6) & (np.abs(P[:, 2]) < 6)
        chk = ((np.floor(P[:, 0]) + np.floor(P[:, 2] - (travel or 0.0))) % 2 == 0)     # forward is -Z
        img[on] = np.where(chk[on, None], [214, 216, 222], [200, 203, 210])
    hitm = ids >= 0
    cols = np.array([it[3] for it in items]) if items else np.zeros((1, 3))
    shade = 0.42 + 0.58 * np.clip(nrm @ L, 0, 1)
    img[hitm] = cols[ids[hitm]] * shade[hitm, None]
    img = img.reshape(h, w, 3)
    idm = ids.reshape(h, w)
    dep = best.reshape(h, w)
    edge = np.zeros((h, w), bool)
    edge[1:] |= idm[1:] != idm[:-1]
    edge[:, 1:] |= idm[:, 1:] != idm[:, :-1]
    dd = np.where(np.isinf(dep), 1e3, dep)
    edge[1:] |= np.abs(dd[1:] - dd[:-1]) > 0.25
    edge[:, 1:] |= np.abs(dd[:, 1:] - dd[:, :-1]) > 0.25
    img[edge] = img[edge] * 0.35
    redset = {i for i, it in enumerate(items) if it[0] in red}
    if redset:
        bad = np.isin(idm, list(redset))
        e2 = edge & (bad | np.roll(bad, 1, 0) | np.roll(bad, 1, 1))
        img[e2] = [230, 30, 30]
    if abs(f[1]) <= 1e-3:
        yl = int(round((y1 - floor) * px))
        if 0 <= yl < h:
            img[yl, :] = np.minimum(img[yl, :], [150, 150, 158])
        if travel is not None and abs(r[2]) > 0.5:                                   # the side view: one-stud floor stripes
            band = slice(yl + 1, min(h, yl + 1 + max(3, int(0.3 * px))))
            dark = np.floor((X[0] * r[2]) - travel) % 2 == 0
            stripes = np.where(dark[:, None], [150, 152, 162], [222, 224, 230])
            img[band] = np.where((idm[band] < 0)[..., None], stripes, img[band])
    return np.clip(img, 0, 255).astype(np.uint8)


def views(rig, W, label="", px=21.0, red=(), bad="", order=ORDER, cols=4, font=None, travel=None):
    """the four views of one pose side by side (cols=4) or 2 x 2 (cols=2), with a label"""
    font = font or ImageFont.load_default(12)
    tiles = [Image.fromarray(render(rig, W, v, px, red=red, travel=travel)) for v in order]
    tw, th = tiles[0].size
    rows = (len(tiles) + cols - 1) // cols
    out = Image.new("RGB", (tw * cols, th * rows), (255, 255, 255))
    d = ImageDraw.Draw(out)
    for i, (v, t) in enumerate(zip(order, tiles)):
        x, y = (i % cols) * tw, (i // cols) * th
        out.paste(t, (x, y))
        d.rectangle([x, y, x + tw - 1, y + th - 1], outline=(255, 255, 255))
        d.text((x + 4, y + 3), v, fill=(90, 90, 100), font=font)
    if label:
        d.text((4, th * rows - 16), label, fill=(200, 20, 20) if bad else (20, 20, 20), font=font)
        if bad:
            d.text((4, th * rows - 30), bad, fill=(200, 20, 20), font=font)
    return out


def frame_flags(m, s):
    """per frame: the rules failing there, and the parts inside another one"""
    n = m["frames"]
    flags = [set() for _ in range(n)]
    red = [set() for _ in range(n)]
    for r in m["clip"]:
        for p, dpt in r["all"].items():
            if dpt > RC.CLIP:
                flags[r["frame"]].add("clip")
                for part in p.split(" / "):
                    red[r["frame"]].add(part.replace("pick ", "tool:"))
    for r in m["limits"]:
        if r["over"]:
            flags[r["frame"]].add("limits")
    for i, v in enumerate(m["lean"]):
        if v > RC.LIMITS["lean"]:
            flags[i].add("lean")
    for i, r in enumerate(m["head"]):
        if r["against"] > RC.LIMITS["facing"]:
            flags[i].add("head")
    G = RC.GRIP[m["rig"]]
    for i, g in enumerate(m["grip"]):
        if g["gap"] > RC.GRIP_GAP or not g["thumb"] or abs(g["turn"]) > G["turn"] or abs(g["tilt"]) > G["tilt"] or abs(g["roll"]) > G["roll"]:
            flags[i].add("grip")
    if m["edge"]:
        for r in m["edge"]["rows"]:
            if r["strike"] and (r["flat"] > 45 or r["pommel"] > 0.7):
                flags[min(r["step"] + 1, n - 1)].add("edge")
    sm = (s or {}).get("smooth", {})
    # a fast cycle (rules_check: a loop of 16 frames or less) is judged on its snaps and wobbles, not on every turning point
    for r in (m.get("snaps", []) + m.get("wobbles", [])) if sm.get("fast_cycle") else m["smooth"]:
        flags[r["frame"] % n].add("jitter")
    for r in m["feet"]["slide"]:
        flags[min(int(r["frame"]), n - 1)].add("feet")
    for r in (m.get("floor") or {}).get("in", []):          # the held tool in the floor (not on a marked ground hit)
        flags[min(int(r["frame"]), n - 1)].add("floor")
        red[min(int(r["frame"]), n - 1)].add("tool:" + r["part"])
    return flags, red


def sheet(rig, anim, out, every=3, px=17.0, checks=True, at=None, title=None, video=None):
    """a contact sheet: the four views (rows) of every few frames (columns); video(frame, (w, h)) -> a PIL image or None adds a row"""
    k, t = RC.times_of(anim)
    pick = list(at) if at is not None else list(range(0, len(k), every))
    if anim.get("attributes", {}).get("HitFrame") is not None and at is None:
        hf = int(round(float(anim["attributes"]["HitFrame"])))
        if hf not in pick and hf < len(k):
            pick = sorted(set(pick + [hf]))
    flags = red = None
    if checks:
        m = RC.measure(rig, anim)
        s = RC.summarize(m)
        flags, red = frame_flags(m, s)
    font = ImageFont.load_default(12)
    cols = []
    for f in pick:
        W = JC.pose(rig, anim, t[f])
        bad = ", ".join(sorted(flags[f])) if flags else ""
        tiles = [Image.fromarray(render(rig, W, v, px, red=red[f] if red else ())) for v in ORDER]
        cols.append((f, tiles, bad))
    tw, th = cols[0][1][0].size
    head = 40
    vids = [video(f, (tw, th)) if video else None for f, _, _ in cols]
    vh = th if any(v is not None for v in vids) else 0
    img = Image.new("RGB", (60 + tw * len(cols), head + vh + th * 4 + 34), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.text((6, 6), title or "%s %s: front, right side, 3/4, back (every %d frames%s)" % (
        rig["rig"], anim["name"], every, "; red = a rule fails on that frame, red outline = more than 0.1 studs inside another part" if checks else ""),
        fill=(20, 20, 20), font=ImageFont.load_default(15))
    if vh:
        d.text((6, head + th // 2 - 6), "video", fill=(60, 60, 70), font=font)
        for c, v in enumerate(vids):
            if v is not None:
                img.paste(v, (60 + c * tw, head))
        head += vh
    for r, v in enumerate(ORDER):
        d.text((6, head + r * th + th // 2 - 6), v, fill=(60, 60, 70), font=font)
    hf = anim.get("attributes", {}).get("HitFrame")
    for c, (f, tiles, bad) in enumerate(cols):
        x = 60 + c * tw
        for r, tl in enumerate(tiles):
            img.paste(tl, (x, head + r * th))
        lab = "%d%s" % (f, " HIT" if hf is not None and f == int(round(float(hf))) else "")
        d.text((x + 4, head + 4 * th + 3), lab, fill=(200, 20, 20) if bad else (20, 20, 20), font=font)
        if bad:
            d.text((x + 4, head + 4 * th + 17), bad[:int(tw / 6)], fill=(200, 20, 20), font=ImageFont.load_default(10))
        d.line([x, head, x, head + 4 * th], fill=(255, 255, 255), width=2)
    img.save(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--rig", required=True)
    ap.add_argument("--anim", required=True)
    ap.add_argument("--prop")
    ap.add_argument("--sheet", required=True)
    ap.add_argument("--every", type=int, default=3)
    ap.add_argument("--px", type=float, default=17.0)
    ap.add_argument("--nochecks", action="store_true")
    a = ap.parse_args()
    rig = next(r for r in RC.setup(a.file, a.prop) if r["rig"] == a.rig)
    anim = next(x for x in rig["animations"] if x["name"] == a.anim)
    print(sheet(rig, anim, a.sheet, a.every, a.px, not a.nochecks))


if __name__ == "__main__":
    main()
