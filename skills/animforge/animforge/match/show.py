"""What the owner and the matcher look at: the sheet (video | boxes over the video | our figure), zoomed pieces to read the marks from, and every
box's faces straightened out of the video. draw.py does the drawing."""
import os

import numpy as np

from ..core.errors import AFError
from . import solve as S, store as ST
from .poses import LOOSE, _far
from .video import _camera, _each, frames, picture


def view(m, k, V, B, c, pad=40):
    """the part of the picture around the character (and a prop near it)"""
    w0, h0 = m["reference"]["size"]
    P = []
    for q, (p, R) in V.items():
        X = p + (S.CORNERS * B.half[q]) @ R.T
        if q != "P" and (c.depth(X) > .4).all():
            P.append(c.proj(X))
    if not P:
        return [0, 0, w0, h0]
    P = np.concatenate(P)
    lo, hi = P.min(0) - pad, P.max(0) + pad
    lo[1] -= pad
    if "P" in V and np.linalg.norm(V["P"][0] - V[B.root][0]) < 7:
        g = c.proj(V["P"][0][None])[0]
        lo, hi = np.minimum(lo, g - 2.5 * pad), np.maximum(hi, g + 2.5 * pad)
    lo, hi = np.maximum(lo, 0), np.minimum(hi, [w0, h0])
    if hi[0] - lo[0] < 40 or hi[1] - lo[1] < 40:
        return [0, 0, w0, h0]
    w = max(hi[0] - lo[0], (hi[1] - lo[1]) * .95)
    x0 = max(0, min((lo[0] + hi[0]) / 2 - w / 2, w0 - w))
    return [int(x0), int(lo[1]), int(min(w0, x0 + w)), int(hi[1])]


def _row(m, k, w):
    from . import draw as DR
    F, V, B = ST.poses(m, k)
    G, up = m["frames"][str(k)], ST.lift(m, k)
    c = _camera(m, m["solved"][str(k)]["cam"])
    seen = dict(G.get("seen") or {}, **{q: "guess" for q in m["solved"][str(k)].get("guess") or []})
    sub = ["video frame %d" % (int(m["reference"]["start"]) + k), G.get("beat")]
    sub += ["%s %s" % (n, "guessed" if seen[q] == "guess" else "partly hidden") for q, n in (("H", "head"), (B.root, "body")) if seen.get(q, "seen") != "seen"]
    sure = {q: v for q, v in (m["solved"][str(k)].get("sure") or {}).items() if v > LOOSE and seen.get(q) != "guess"}
    sub += ["%s only sure to about %.0f\u00b0" % (n, sure[q]) for q, n in (("H", "head"), (B.root, "body")) if q in sure]
    far = ["%s %.0f px" % ({"H": "head", B.root: "body", "P": "prop"}.get(q, q), v) for q, v in (m["solved"][str(k)].get("px") or {}).items() if v > _far(m)]
    sub += ["DOES NOT FIT: " + ", ".join(far)] if far else []
    return DR.row(picture(m, k), c, B, V, F, G.get("view") or view(m, k, V, B, c), w=w, label="f%d" % k, sub="  \u00b7  ".join(filter(None, sub)), seen=seen, sure=sure,
                  notes=G.get("note"), right="our body %.2f studs higher than in the video" % up if up > .02 else "")


def sheet(m, w=440, out=None, ks=None, log=lambda *a: None):
    """every key frame (or only `ks`: a first look, match_part.jpg): the video, the boxes laid over it, our figure"""
    from . import draw as DR
    out = out or (os.path.join(ST.renders(m["clip"]), "match_part.jpg") if ks else None)
    ks = ks or ST.keys(m)
    todo = [k for k in ks if str(k) not in m["solved"]]
    if todo:
        raise AFError("E_BAD_INPUT", "frames %s are not solved yet" % ", ".join(map(str, todo)), clip=m["clip"], fix="af match %s --solve%s" % (
            m["clip"], "   (only the solved ones: --sheet --frames %s)" % ",".join(str(k) for k in ks if k not in todo) if len(todo) < len(ks) else ""))
    frames(m, log)
    out = out or os.path.join(ST.renders(m["clip"]), "match_sheet.jpg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    DR.sheet(_each(_row, [(m, k, w) for k in ks]), "%s: match check, %d key frames" % (m["clip"], len(ks)), out)
    return out


def crops(m, ks, box=None, w=1500, log=lambda *a: None):
    """zoomed pieces of key frames with the frame's own pixel numbers along the edges: the marks are read from these"""
    from . import draw as DR
    frames(m, log)
    d, out = ST.renders(m["clip"]), []
    os.makedirs(d, exist_ok=True)
    for k in ks:
        im = picture(m, k)
        F = m["frames"].get(str(k)) or {}
        b = box or F.get("view") or ([min(h[0] for h in F["hide"]) - 30, min(h[1] for h in F["hide"]) - 30, max(h[2] for h in F["hide"]) + 30,
                                      max(h[3] for h in F["hide"]) + 30] if F.get("hide") else [0, 0, im.shape[1], im.shape[0]])
        p = os.path.join(d, "crop_f%03d%s.jpg" % (k, "_%d_%d_%d_%d" % tuple(int(v) for v in box) if box else ""))
        DR.crop(im, b, w, label="f%d" % k).save(p, quality=93)
        out.append(p)
    return out


def _flat(m, k, w):
    from . import draw as DR
    _, V, B = ST.poses(m, k)
    c, im = _camera(m, m["solved"][str(k)]["cam"]), picture(m, k)
    return {q: {n: t for n in S.FACES for t in [DR.flat(im, c, p, R, B.half[q], n, w)] if t is not None} for q, (p, R) in V.items()}


def faces(m, ks=None, w=96, log=lambda *a: None):
    """Renders\\match\\<clip>\\faces.jpg: a row per face, a column per frame. The same print must sit on the same face in every column"""
    from . import draw as DR
    ks = [k for k in (ks or ST.keys(m)) if str(k) in m["solved"]]
    frames(m, log)
    out = os.path.join(ST.renders(m["clip"]), "faces.jpg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    DR.faces(dict(zip(ks, _each(_flat, [(m, k, w) for k in ks]))), w).save(out, quality=92)
    return out
