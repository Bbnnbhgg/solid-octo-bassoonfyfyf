"""The curve a streak is drawn along: where the blade, hand or foot goes during a swing, made smooth.

    swings(clip, rig, event, ri)  -> [{"from": s, "t": [s, ...], "base": [[x, y, z], ...], "tip": [...]}], one per time the event's marker comes

A swing lasts four or five poses, and between two poses the tip goes straight: a streak laid through those places has corners and moves in jerks. So the curve is worked out
here once: a smooth line through all poses of the swing (a low polynomial, so no pose pulls a corner into it), a little flattened into the plane the swing cuts through, cut into
KNOTS places that are equally far apart. Space: the HumanoidRootPart's, in studs of a normal body. t = when the head of the streak is there, in seconds after the marker: it
follows the blade with a small delay (LAG), and never starts before the move has been going for WARM seconds, it then catches up.
"""
import numpy as np

from ..core import clip as C, rigs
from . import analyze

KNOTS, LAG, WARM, LEAST = 20, (.028, .008), .1, .085           # places; seconds behind the blade at the start and at the end; no effect earlier than this after the move starts; the shortest sweep
FLAT = .6                                                    # how far it is pressed into the plane of the swing (0 not at all, 1 fully)
TILT = .32                                                   # a blade's streak leans like the side of a bowl: seen from behind it is never just a line
ACROSS = {"slash": 2.7, "draw": 2.4, "tool": 1.9}            # studs a streak is wide at least, across its way: the blade of a scythe or a pickaxe points along the swing, its streak would be a line
REAL = {"R6": {k: v[0] for k, v in analyze.ENDS["R6"].items()}, "R15": {k: v[0] for k, v in analyze.ENDS["R15"].items()}}


def _places(clip, rig, part, points, frames):
    tr, rg = C.Track(clip, rig), C.checked_rig(clip, rig)
    out = np.zeros((len(points), len(frames), 3))
    for i, f in enumerate(frames):
        M = rigs.fk(rg, tr.pose(float(f))).get(part)
        for k, p in enumerate(points):
            out[k, i] = (M @ np.array([*p, 1.0]))[:3]
    return out


def _fit(x, Y, at, w):
    """a smooth line through Y(x): Chebyshev polynomial of a low degree, weighted least squares"""
    deg = int(min(6, max(1, len(x) - 3)))
    span = max(1e-9, x[-1] - x[0])
    q = lambda v: 2 * (v - x[0]) / span - 1
    A = np.polynomial.chebyshev.chebvander(q(x), deg)
    K = np.linalg.lstsq(A * w[:, None], Y * w[:, None], rcond=None)[0]
    return np.polynomial.chebyshev.chebvander(q(at), deg) @ K


def curve(clip, rig, part, base, tip, f0, f1, lean=0.0, least=0.0, knots=KNOTS):
    """(share of the time 0..1, base places, tip places), equally far apart along the tip's way"""
    n = float(C.meta(clip, rig)["frames"])
    f0, f1 = max(0.0, f0), min(n, max(f1, f0 + 2))
    F = np.arange(f0, f1 + 1e-6, .5)
    B, T = _places(clip, rig, REAL[rig].get(part, part), (base, tip), F)
    way = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff((T * 3 + B) / 4, axis=0), axis=1))])
    if way[-1] < .3:
        return None
    keep = np.concatenate([[True], np.diff(way) > 1e-3 * way[-1]])
    x, F, B, T = way[keep], F[keep], B[keep], T[keep]
    w = np.full(len(x), 1.0)
    w[[0, -1]] = 1.6                                                                     # it begins and ends where the swing does
    speed = np.linalg.norm(np.gradient(T, axis=0), axis=1)
    mid = np.average(T, axis=0, weights=speed + 1e-6)
    _, s, V = np.linalg.svd((np.vstack([T, B * .5 + T * .5]) - mid) * np.sqrt(np.concatenate([speed, speed * .5]) + 1e-6)[:, None], full_matrices=False)
    if len(s) == 3 and s[1] > .12 * s[0]:                                                # a real plane, not a straight stab
        normal = V[2]
        B = B - FLAT * ((B - mid) @ normal)[:, None] * normal
        T = T - FLAT * ((T - mid) @ normal)[:, None] * normal
        flat = abs(normal[1]) > .5                                                       # a swing across: its inside hangs lower; one from above: its inside stands further out
        lean = lean * (1 + .5 * np.clip((abs(normal[1]) - .8) / .15, 0, 1))              # (most of all a level one: people look at it from its side)
        lean = lean * normal * (1 if (-normal[1] if flat else normal[0] * (mid[0] + .01)) > 0 else -1)
    else:
        lean, least = np.zeros(3), 0.0
    at = np.linspace(x[0], x[-1], 240)
    B, T = _fit(x, B, at, w), _fit(x, T, at, w)
    when = np.interp(at, x, (F - F[0]) / (F[-1] - F[0]))
    way = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(T, axis=0), axis=1))])
    even = np.linspace(0, way[-1], knots)
    pick = lambda Y: np.stack([np.interp(even, way, Y[:, i]) for i in range(3)], 1)
    when = np.interp(even, way, when)
    k = np.array([1, 2, 3, 2, 1.0]) / 9                                                  # the speed changes softly too
    when = np.convolve(np.pad(when, 2, mode="reflect", reflect_type="odd"), k, "valid")
    when = np.maximum.accumulate((when - when[0]) / max(1e-6, when[-1] - when[0]))
    B, T = pick(B), pick(T)
    if least:
        on = np.gradient(T, axis=0)
        on /= np.maximum(1e-6, np.linalg.norm(on, axis=1))[:, None]
        cross = lambda v: v - (v * on).sum(1)[:, None] * on
        have, out = cross(T - B), cross(T - np.array([0, mid[1], 0]))                    # across the way: the blade itself, and straight away from the body
        have = have * np.where((have * out).sum(1) < 0, -1.0, 1.0)[:, None]
        out /= np.maximum(1e-6, np.linalg.norm(out, axis=1))[:, None]
        k = np.clip(1.6 - 1.2 * np.linalg.norm(have, axis=1) / least, 0, 1)
        k = np.convolve(np.pad(k, 3, mode="edge"), np.ones(7) / 7, "valid")[:, None]     # (softly from place to place)
        B = B * (1 - k) + (T - out * least) * k
    return when, B + np.linalg.norm(T - B, axis=1)[:, None] * lean, T


def swings(clip, rig, event, ri):
    fps, e = float(clip["fps"]), dict(event, **(event.get(rig) or {}))
    marks = {}
    for m in ri["markers"] + ri["extra"]:
        marks.setdefault(m["name"], set()).add(float(m["frame"]))
    out = []
    for f0 in sorted(marks.get(e["marker"], ())):
        f1 = min([f for f in marks.get(e.get("until"), ()) if f > f0] or [f0 + float(e.get("duration") or .2) * fps])
        got = curve(clip, rig, e.get("part") or "RightHand", e["base"], e["tip"], f0, f1, 0.0 if e.get("style") == "limb" else TILT, ACROSS.get(e.get("style"), 0.0))
        if got is None:
            continue
        when, B, T = got
        a = max(f0 / fps + LAG[0], 0 if ri["loop"] else WARM)
        z = max(f1 / fps + LAG[1], a + LEAST)
        out.append({"from": round(f0 / fps, 4), "t": [round(float(a + (z - a) * w - f0 / fps), 4) for w in when],
                    "base": [[round(float(v), 3) for v in p] for p in B], "tip": [[round(float(v), 3) for v in p] for p in T]})
    return out


def with_paths(clip, info, events):
    """the events as the game gets them: every streak with its curves, per rig (they are not kept in the clip's manifest: they follow from its poses)"""
    out = []
    for e in events:
        if e.get("kind") == "trail" and e.get("style"):
            got = {rig: swings(clip, rig, e, ri) for rig, ri in info["rigs"].items()}
            e = dict(e, path=got[info["primary"]], **{rig: dict(e.get(rig) or {}, path=p) for rig, p in got.items() if rig != info["primary"]})
        out.append(e)
    return out
