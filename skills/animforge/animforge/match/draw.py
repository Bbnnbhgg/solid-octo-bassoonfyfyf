"""The pictures of the match step: zoomed crops with pixel rulers (to read the marks from), the three-panel rows the owner judges
(video | boxes laid over it | our figure), the sheet of all key frames, and the map from above.

One colour per limb everywhere: right arm red, left arm blue, right leg orange, left leg cyan, body white, head green, prop pink. A
limb the video hides is a guess: its outline is dashed and its letters carry a "?". The figure wears a badge on its LEFT chest, eyes on
the front of its head and a light bar on the front of every hand and foot end, so a limb turned the wrong way round shows."""
import itertools

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import solve as S

GROUP = {"T": "T", "LT": "T", "UT": "T", "H": "H", "P": "P"}
GROUP.update({q: "RA" for q in ("RA", "RUA", "RLA", "RH")}, **{q: "LA" for q in ("LA", "LUA", "LLA", "LH")})
GROUP.update({q: "RL" for q in ("RL", "RUL", "RLL", "RF")}, **{q: "LL" for q in ("LL", "LUL", "LLL", "LF")})
COL = {"T": (60, 64, 78), "RA": (196, 84, 74), "LA": (72, 116, 196), "RL": (232, 160, 66), "LL": (86, 186, 196), "H": (222, 190, 168)}
LINE = {"T": (255, 255, 255), "RA": (255, 70, 60), "LA": (70, 150, 255), "RL": (255, 165, 30), "LL": (40, 235, 235), "H": (120, 255, 90), "P": (255, 60, 230)}
INK = {"RA": (196, 52, 40), "LA": (28, 86, 190), "RL": (196, 104, 0), "LL": (0, 128, 146), "H": (40, 130, 20), "T": (90, 90, 90), "P": (190, 20, 160)}
FULL = {"RA": "RIGHT ARM", "LA": "LEFT ARM", "RL": "RIGHT LEG", "LL": "LEFT LEG", "H": "HEAD", "T": "BODY", "P": "PROP"}
LIMBS = ("RA", "LA", "RL", "LL")
ENDS = {"R6": {"RA", "LA", "RL", "LL"}, "R15": {"RH", "LH", "RF", "LF"}}
SS = 2                                                                   # drawn at twice the size, then made smaller


def font(n):
    return ImageFont.load_default(n)


def text(d, at, s, n=13, fill=(0, 0, 0), halo=None):
    d.text(at, s, fill=fill, font=font(n), **({"stroke_width": 2, "stroke_fill": halo} if halo else {}))


def lift(a, gamma=0.62):
    """shadows up: dark clothes show their edges and prints"""
    return ((np.clip(np.asarray(a, float) / 255.0, 0, 1) ** gamma) * 255).astype(np.uint8)


# ------------------------------------------------------------------------------------------------ crops to read marks from
def crop(img, box, w, gamma=0.62, step=None, label="", rulers=True):
    """a zoomed piece of a frame; the numbers along its edges are the frame's own pixels"""
    H, W = img.shape[:2]
    x0, y0, x1, y1 = [int(round(q)) for q in box]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    s = w / (x1 - x0)
    im = Image.fromarray(lift(img[y0:y1, x0:x1], gamma)).resize((w, int(round((y1 - y0) * s))), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    if rulers:
        step = step or next(k for k in (5, 10, 20, 50, 100, 200, 500) if k * s >= 34)
        for x in range((x0 // step + 1) * step, x1, step):
            d.line([((x - x0) * s, 0), ((x - x0) * s, 12)], fill=(255, 0, 0))
            text(d, ((x - x0) * s + 2, 8), str(x), 11, (255, 255, 0), (0, 0, 0))
        for y in range((y0 // step + 1) * step, y1, step):
            d.line([(0, (y - y0) * s), (12, (y - y0) * s)], fill=(255, 0, 0))
            text(d, (10, (y - y0) * s - 7), str(y), 11, (255, 255, 0), (0, 0, 0))
    if label:
        text(d, (w // 2 - 20, 24 if rulers else 4), label, 15, (255, 60, 60), (255, 255, 255))
    return im


def grid(ims, cols, gap=4, bg=(0, 0, 0)):
    rows = [ims[i:i + cols] for i in range(0, len(ims), cols)]
    ws = [max(r[c].size[0] for r in rows if c < len(r)) for c in range(min(cols, len(ims)))]
    hs = [max(im.size[1] for im in r) for r in rows]
    out = Image.new("RGB", (sum(ws) + gap * (len(ws) - 1), sum(hs) + gap * (len(hs) - 1)), bg)
    y = 0
    for r, h in zip(rows, hs):
        x = 0
        for c, im in enumerate(r):
            out.paste(im, (x, y))
            x += ws[c] + gap
        y += h + gap
    return out


# ------------------------------------------------------------------------------------------------ faces straightened out of the video
def flat(img, cam, p, R, half, face, w=96):
    """one face of a box as if looked at squarely from outside, up = the box's up (the front for a top or a bottom); None when it is turned
    away or behind the camera"""
    import cv2
    ax, sg = S.FACES[face]
    n = np.zeros(3)
    n[ax] = sg
    mid = p + R @ (n * half)
    v = cam.p - mid
    if (R @ n) @ v < .12 * np.linalg.norm(v):
        return None
    up = np.array([0, 0, -1.0]) if ax == 1 else np.array([0, 1.0, 0])
    rt = np.cross(-n, up)
    a, b = abs(rt) @ half, abs(up) @ half
    h = max(8, int(round(w * b / a)))
    X, Y = np.meshgrid((np.arange(w) + .5) / w * 2 - 1, 1 - (np.arange(h) + .5) / h * 2)
    P = mid + ((X[..., None] * a) * rt + (Y[..., None] * b) * up) @ R.T
    if (cam.depth(P) < .1).any():
        return None
    q = cam.proj(P).astype(np.float32)
    t = cv2.remap(np.ascontiguousarray(img), q[..., 0] - .5, q[..., 1] - .5, cv2.INTER_LINEAR, borderValue=(200, 200, 200)).astype(float)
    g = t.mean(-1)
    lo, hi = np.percentile(g, 3), np.percentile(g, 97)
    return (np.clip((t - lo) / max(hi - lo, 12.0), 0, 1) ** .8 * 255).astype(np.uint8)


def faces(cols, w=96):
    """{frame: {box: {face: picture}}} -> one picture, a row per face and a column per frame"""
    ks = list(cols)
    rows = [(q, n) for q in next(iter(cols.values())) for n in S.FACES if any(n in cols[k].get(q, {}) for k in ks)]
    hs = [max(cols[k][q][n].shape[0] for k in ks if n in cols[k].get(q, {})) + 6 for q, n in rows]
    im = Image.new("RGB", (92 + (w + 6) * len(ks), 24 + sum(hs)), (255, 255, 255))
    d = ImageDraw.Draw(im)
    for i, k in enumerate(ks):
        text(d, (92 + i * (w + 6) + w / 2 - 12, 4), "f%s" % k, 14)
    y = 24
    for (q, n), h in zip(rows, hs):
        text(d, (4, y + 4), q, 15, INK.get(GROUP[q], (0, 0, 0)))
        text(d, (34, y + 5), n, 13, (60, 60, 60))
        for i, k in enumerate(ks):
            t = cols[k].get(q, {}).get(n)
            if t is not None:
                im.paste(Image.fromarray(t), (92 + i * (w + 6), y))
        y += h
    return im


# ------------------------------------------------------------------------------------------------ the figure
def shapes(body, W):
    """[(box name, centre, rotation, half size, colour, on its own)] everything the figure is made of"""
    out = []
    for q, (p, R) in W.items():
        h, g = body.half[q], GROUP[q]
        if g == "P":
            for b in (body.rg.get("prop") or {}).get("parts") or []:
                M = np.eye(4) if not b.get("cf") else S.JC.cf(b["cf"])
                out.append((q, p + R @ M[:3, 3], R @ M[:3, :3], np.asarray(b["size"], float) / 2, tuple(b.get("color", (150, 150, 150)))))
            continue
        out.append((q, p, R, h, COL[g]))
        add = lambda at, half, rgb: out.append((q, p + R @ np.array(at, float), R, np.array(half, float), rgb))
        if g == "H":
            for sx in (-1, 1):
                add((sx * .42 * h[0], .12 * h[1], -h[2]), (.13 * h[0], .17 * h[1], .012), (24, 24, 30))
            add((0, -.42 * h[1], -h[2]), (.36 * h[0], .06 * h[1], .012), (110, 50, 46))
            add((0, .72 * h[1], .04), (h[0] * 1.03, .32 * h[1], h[2] * 1.0), (70, 52, 44))
        elif q in ("T", "UT"):
            add((-.5 * h[0], .4 * h[1], -h[2]), (.2 * h[0], .2 * h[1], .012), (236, 208, 70))
            add((0, 0, -h[2]), (.02, h[1], .008), (150, 154, 166))
        elif q in ENDS[body.rig]:
            add((0, -h[1] + min(.16, .5 * h[1]), -h[2]), (.72 * h[0], min(.07, .25 * h[1]), .012), (250, 250, 250))
    return out


def render(cam, body, W, box, s, hide=()):
    """our figure through the video's camera: {"img" (nan = nothing), "own" (index in names, -1), "ids" (one number per visible face), "floor", "names"}"""
    x0, y0, x1, y1 = box
    w, h = int(round((x1 - x0) * s)), int(round((y1 - y0) * s))
    X, Y = np.meshgrid(x0 + (np.arange(w) + .5) / s, y0 + (np.arange(h) + .5) / s)
    D = cam.rays(X, Y).reshape(-1, 3)
    n = len(D)
    best, own, face, nrm, col = np.full(n, np.inf), np.full(n, -1), np.zeros(n, int), np.zeros((n, 3)), np.full((n, 3), np.nan)
    names = list(W)
    for i, (q, p, R, half, rgb) in enumerate(shapes(body, W)):
        if q in hide:
            continue
        C = p + (S.CORNERS * half) @ R.T
        z = cam.depth(C)
        if z.max() < .05:
            continue
        a = (0, 0, w, h)
        if z.min() > .3:
            Q = (cam.proj(C) - [x0, y0]) * s
            lo, hi = np.floor(Q.min(0)).astype(int) - 2, np.ceil(Q.max(0)).astype(int) + 3
            a = (max(0, lo[0]), max(0, lo[1]), min(w, hi[0]), min(h, hi[1]))
        if a[2] <= a[0] or a[3] <= a[1]:
            continue
        ix = (np.arange(a[1], a[3])[:, None] * w + np.arange(a[0], a[2])[None]).ravel()
        t, fc = S.hit(cam.p, D[ix], p, R, half)
        k = t < best[ix]
        j = ix[k]
        best[j], own[j], face[j], col[j] = t[k], names.index(q) * 64 + i, fc[k], rgb
        nrm[j] = R[:, fc[k] // 2].T * np.where(fc[k] % 2 == 1, 1.0, -1.0)[:, None]
    f, r, u = cam.basis()
    L = -f + .8 * u - .5 * r
    L /= np.linalg.norm(L)
    m = own >= 0
    col[m] *= (.5 + .55 * np.clip(nrm[m] @ L, 0, 1))[:, None]
    t = (-3.0 - cam.p[1]) / np.where(np.abs(D[:, 1]) < 1e-9, 1e-9, D[:, 1])
    P = cam.p + t[:, None] * D
    ok = (t > 0) & (t < 45)
    g = np.where(ok, np.floor(np.where(ok, P[:, 0], 0)).astype(int) + 1000 * np.floor(np.where(ok, P[:, 2], 0)).astype(int), -10 ** 6).reshape(h, w)
    ids = np.where(m, own * 8 + face, -1).reshape(h, w)
    own = np.where(m, own // 64, -1).reshape(h, w)
    return {"img": col.reshape(h, w, 3), "own": own, "ids": ids, "floor": edges(g) & (own < 0), "names": names}


def edges(ids):
    e = np.zeros(ids.shape, bool)
    e[1:] |= ids[1:] != ids[:-1]
    e[:, 1:] |= ids[:, 1:] != ids[:, :-1]
    return e


def grow(m):
    o = m.copy()
    o[1:] |= m[:-1]
    o[:, 1:] |= m[:, :-1]
    return o


def figure(cam, body, W, box, w, seen=None, hide=()):
    s = w / (box[2] - box[0])
    r = render(cam, body, W, box, s * SS, hide)
    a = np.full(r["img"].shape, 236.0)
    a[r["floor"]] = (200, 204, 212)
    m = r["own"] >= 0
    a[m] = r["img"][m]
    a[grow(edges(r["ids"]))] = (18, 18, 20)
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8)).resize((w, a.shape[0] // SS), Image.LANCZOS)
    letters(im, r, w, seen)
    return im, r


def overlay(img, cam, body, W, box, w, seen=None, hide=(), gamma=0.62):
    """the boxes' outlines over the video, in the limbs' colours"""
    x0, y0, x1, y1 = box
    s = w / (x1 - x0)
    r = render(cam, body, W, box, s * SS, hide)
    H, V = r["own"].shape
    pad = np.zeros((y1 - y0, x1 - x0, 3), np.uint8) + 200                # a box may reach past the frame's edge
    a, b = max(0, y0), min(img.shape[0], y1)
    c, e = max(0, x0), min(img.shape[1], x1)
    pad[a - y0:b - y0, c - x0:e - x0] = lift(img[a:b, c:e], gamma)
    vid = Image.fromarray(pad)
    big = np.asarray(vid.resize((V, H), Image.BICUBIC)).astype(float)
    mix, lab, k = big.copy(), np.zeros(big.shape), np.zeros((H, V), bool)
    yy, xx = np.mgrid[0:H, 0:V]
    dash = ((xx + yy) // 14) % 2 == 0
    shape = r["ids"] // 8 % 64
    first = {}                                                              # a box's marks (eyes, badge, hand bar) are not outlined on the video
    for i, q in enumerate(r["names"]):
        v = shape[r["own"] == i]
        first[i] = v.min() if len(v) else -1
    flat = r["ids"].copy()
    for i, q in enumerate(r["names"]):
        on = r["own"] == i
        flat[on & (shape != first[i])] = -10 - i
        if GROUP[q] == "P":
            flat[on] = -10 - i
    ol = edges(flat)
    for i, q in enumerate(r["names"]):
        a = r["own"] == i
        z = ol & (grow(a) | a)
        if (seen or {}).get(q) == "guess":
            z &= dash
        else:
            mix[a] = big[a] * .84 + np.array(LINE[GROUP[q]]) * .16
        lab[z] = LINE[GROUP[q]]
        k |= z
    k2, lab2 = k.copy(), lab.copy()
    for dy, dx in ((1, 0), (0, 1), (1, 1)):
        n = np.roll(k, (dy, dx), (0, 1)) & ~k2
        lab2[n] = np.roll(lab, (dy, dx), (0, 1))[n]
        k2 |= n
    mix[k2] = lab2[k2]
    im = Image.fromarray(mix.clip(0, 255).astype(np.uint8)).resize((w, H // SS), Image.LANCZOS)
    letters(im, r, w, seen)
    return vid.resize(im.size, Image.LANCZOS), im, r


def letters(im, r, w, seen=None):
    d, f = ImageDraw.Draw(im), font(max(13, w // 28))
    grp = {}
    for i, q in enumerate(r["names"]):
        if GROUP[q] in LIMBS:
            grp.setdefault(GROUP[q], []).append((i, q))
    for g, qs in grp.items():
        a = np.argwhere(np.isin(r["own"], [i for i, _ in qs]))
        if len(a) < 130 * SS * SS:
            continue
        y, x = a[np.argmin(((a - a.mean(0)) ** 2).sum(1))] / SS
        t = g + ("?" if any((seen or {}).get(q) == "guess" for _, q in qs) else "")
        b = d.textbbox((0, 0), t, font=f)
        d.text((x - b[2] / 2, y - b[3] / 2), t, fill=(255, 255, 255), font=f, stroke_width=2, stroke_fill=(0, 0, 0))


def flight(body, W, props, yaw=0.0, top=None, w=460, title="", per=46.0, wide=None):
    """a prop's flight in one picture: the figure W, and the prop where every frame has it. props: [(label, (centre, rotation))]. yaw: the
    side it is looked at from, in degrees as a camera's (0 looks along -z). per: pixels a stud, with a stud ruler from the hand up"""
    lo = min(float((c + (S.CORNERS * body.half[q]) @ R.T)[:, 1].min()) for q, (c, R) in W.items()) - .3
    hi = top or max(float(c[1]) for _, (c, _) in props) + 1.6
    h = int(round((hi - lo) * per))
    far = 400.0
    y = np.radians(yaw)
    mid = (lo + hi) / 2
    from .cam import Cam
    c = Cam(-np.sin(y) * far, mid, np.cos(y) * far, yaw, 0.0, 0.0, per * far, w / 2, h / 2)
    im, _ = figure(c, body, W, (0, 0, w, h), w)
    tags = []
    for lab, M in props:
        r = render(c, body, {"P": M}, (0, 0, w, h), SS)
        m = r["own"] >= 0
        a = np.repeat(np.repeat(np.asarray(im), SS, 0), SS, 1).astype(float)
        a[m] = r["img"][m]
        a[grow(edges(r["ids"])) & (m | grow(m))] = (18, 18, 20)
        im = Image.fromarray(a.clip(0, 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)
        x, y = np.argwhere(m.any(0)).max() / SS if m.any() else w / 2, c.proj(M[0][None])[0][1]
        tags.append([y, x, lab])
    d = ImageDraw.Draw(im)
    x = min(max(t[1] for t in tags) + 14, w - 40)                            # the labels in one column, never on top of each other
    tags.sort()
    at = -100.0
    for y, _, lab in tags:
        at = max(y - 9, at + 17)
        text(d, (x, at), lab, 15, (190, 20, 160), (255, 255, 255))
    base = float(props[0][1][0][1]) if wide is None else wide
    for k in range(0, int(hi - base) + 1, 2):
        t = c.proj(np.array([[0.0, base + k, 0.0]]))[0][1]
        d.line([(0, t), (16, t)], fill=(120, 120, 120), width=2)
        text(d, (20, t - 8), "%d" % k if k else "0  hand", 13, (90, 90, 90))
    if title:
        text(d, (w / 2 - d.textlength(title, font=font(15)) / 2, 6), title, 15, (30, 30, 30), (255, 255, 255))
    return im


# ------------------------------------------------------------------------------------------------ what each limb shows, in words
SIDE = {"R": {"right": "outer side", "left": "inner side"}, "L": {"left": "outer side", "right": "inner side"}}


def where(cam, W, root, q):
    """is this box in front of, behind, beside, over or under the body, as the camera sees it with the view kept level (a camera looking up
    must not make a hanging arm read "behind")"""
    f = cam.basis()[0].copy()
    f[1] = 0.0
    if np.linalg.norm(f) < .15:                                              # straight up or down: the picture's own depth
        f = cam.basis()[0]
    f /= np.linalg.norm(f)
    o = W[q][0] - W[root][0]
    d = float(o @ f)
    if abs(d) > .5:
        return "behind the body" if d > 0 else "in front of the body"
    side = abs(float(np.cross(o, f)[1]))
    return "beside the body" if side > .8 or abs(o[1]) < .6 else "over the body" if o[1] > 0 else "under the body"


def words(q, info, pos, how="seen", sure=None):
    """one line per limb: which faces the video shows, where it is against the body and, when its marks leave it some room, how sure it is"""
    g = GROUP[q]
    end = ("hand end", "shoulder end") if g[1:] == "A" else ("sole", "hip end")
    name = dict(SIDE.get(g[0], {}), front="front", back="back", bottom=end[0], top=end[1])
    fc = [name[k] for k, v in sorted(info["faces"].items(), key=lambda t: -t[1]) if v > .07]
    if how == "guess":
        return "GUESS (%s): %s" % ("only a little of it visible" if fc else "hidden", pos)
    return ("partly hidden: " if how == "partly" else "") + ("%s visible, %s" % (" + ".join(fc), pos) if fc else "not visible, " + pos) + (
        ", only sure to about %.0f\u00b0" % sure if sure else "")


def row(img, cam, body, V, F, box, w=440, label="", sub="", right="", seen=None, notes=None, hide=(), sure=None):
    """one key frame: video | the boxes where the video has them (V) | our figure (F), and a line per limb"""
    seen = seen or {}
    vid, over, rv = overlay(img, cam, body, V, box, w, seen, hide)
    solo, _ = figure(cam, body, F, box, w, seen, hide)
    info = S.shown(cam, body, {q: b for q, b in V.items() if q not in hide}, box)
    qs = sorted([q for q in V if GROUP[q] in LIMBS and q not in hide], key=lambda q: LIMBS.index(GROUP[q]))
    n = (len(qs) + 1) // 2 + (1 if notes else 0)
    h = vid.size[1]
    im = Image.new("RGB", (w * 3 + 8, 26 + h + 8 + 20 * n), (255, 255, 255))
    d = ImageDraw.Draw(im)
    text(d, (2, 3), label, 17)
    text(d, (d.textlength(label, font=font(17)) + 16, 6), sub, 13, (90, 90, 90))
    if right:
        text(d, (w * 3 + 6 - d.textlength(right, font=font(13)), 6), right, 13, (150, 60, 60))
    for i, q in enumerate((vid, over, solo)):
        im.paste(q, (i * (w + 4), 26))
    for i, q in enumerate(qs):
        x, y = 2 + (i % 2) * (w * 3 // 2 + 4), 26 + h + 4 + (i // 2) * 20
        t = FULL[GROUP[q]] if body.rig == "R6" else body.short[q]
        text(d, (x, y), t, 14, INK[GROUP[q]])
        text(d, (x + d.textlength(t, font=font(14)) + 10, y + 1), words(q, info[q], where(cam, V, body.root, q), seen.get(q, "seen"), (sure or {}).get(q)), 13, (40, 40, 40))
    if notes:
        text(d, (2, 26 + h + 4 + 20 * (n - 1)), notes, 13, (90, 90, 90))
    return im


def sheet(rows, title, path, sub=(), cols=2):
    """all key frames on one page"""
    w = max(r.size[0] for r in rows)
    hs = [r.size[1] + 14 for r in rows]
    cols = min(cols, len(rows))
    cut, tall = [], None                                                      # where each column starts, so that they end level
    for c in itertools.combinations(range(1, len(rows)), cols - 1):
        a = [0, *c, len(rows)]
        t = max(sum(hs[i:j]) for i, j in zip(a, a[1:]))
        if tall is None or t < tall:
            cut, tall = a, t
    top, g = 92, 34
    im = Image.new("RGB", (w * cols + g * (cols - 1) + 24, top + tall), (255, 255, 255))
    d = ImageDraw.Draw(im)
    text(d, (12, 8), title, 26)
    x = 12.0
    grey = (60, 60, 60)
    for t, c in (("Left: video", grey), ("Middle: boxes laid over the video, where the video has them", grey), ("Right: our figure (limbs only rotate)", grey)):
        text(d, (x, 44), t, 15, c)
        x += d.textlength(t, font=font(15)) + 26
    x = 12.0
    for q in ("RA", "LA", "RL", "LL"):
        t = "%s %s" % (q, FULL[q].lower())
        text(d, (x, 66), t, 15, INK[q])
        x += d.textlength(t, font=font(15)) + 22
    for t in ("white: body", "green: head", "pink: prop", "dashed, ?: hidden in the video, a guess", *sub):
        text(d, (x, 66), t, 15, (110, 110, 110))
        x += d.textlength(t, font=font(15)) + 22
    for c, (i0, i1) in enumerate(zip(cut, cut[1:])):
        X, Y = 12 + c * (w + g), top
        for i in range(i0, i1):
            im.paste(rows[i], (X, Y))
            Y += hs[i]
            d.line([(X, Y - 8), (X + w, Y - 8)], fill=(205, 205, 205))
    im.save(path, quality=90)
    return im.size


def topmap(cams, spots, path, title="From above: the camera and the body", size=760, names=None):
    """from above, the character's own axes (it faces up): the camera at every key frame (blue) and where the middle of the body is (black),
    and a red ring where the body would be if it turned with the camera"""
    P = {k: c.p[[0, 2]] for k, c in cams.items()}
    r = max(4.0, max(float(np.abs(p).max()) for p in P.values()) + 1.0)
    s = size / (2 * r)
    at = lambda p: (size / 2 + p[0] * s, size / 2 + 40 + p[1] * s)
    im = Image.new("RGB", (size, size + 74), (255, 255, 255))
    d = ImageDraw.Draw(im)
    for k in range(-int(r), int(r) + 1):
        d.line([at((k, -r)), at((k, r))], fill=(236, 238, 242))
        d.line([at((-r, k)), at((r, k))], fill=(236, 238, 242))
    text(d, (12, 8), title, 20)
    ks = sorted(cams)
    d.line([at(P[k]) for k in ks], fill=(150, 190, 235), width=2)
    for k in ks:
        y = np.radians(cams[k].yaw)
        fw, sd = np.array([np.sin(y), -np.cos(y)]), np.array([np.cos(y), np.sin(y)])
        d.polygon([at(P[k]), at(P[k] + fw * .7 + sd * .3), at(P[k] + fw * .7 - sd * .3)], fill=(40, 110, 200))
        q = at(P[k])
        text(d, (q[0] + 8, q[1] + 4), (names or {}).get(k, "f%s" % k), 13, (40, 110, 200))
    k0 = ks[0]
    for k in ks:
        if k in spots and k0 in spots:
            a = np.radians(cams[k].yaw - cams[k0].yaw)
            b = np.asarray(spots[k0], float)
            q = at((b[0] * np.cos(a) - b[1] * np.sin(a), b[0] * np.sin(a) + b[1] * np.cos(a)))
            d.ellipse([q[0] - 6, q[1] - 6, q[0] + 6, q[1] + 6], outline=(205, 60, 50), width=2)
    for k in ks:
        if k in spots:
            q = at(spots[k])
            d.ellipse([q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4], fill=(40, 40, 46))
    text(d, (12, size + 50), "blue: the camera  ·  black: the middle of the body  ·  red ring: where it would be if it turned with the camera", 13, (60, 60, 60))
    im.save(path)
    return im.size
