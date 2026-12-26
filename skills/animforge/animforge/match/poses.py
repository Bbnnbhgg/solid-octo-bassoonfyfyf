"""The poses from the marks: body, head, limbs, landmarks, all frames at once (solve.py, scene.py), then the prop; how sure each box is,
what is a guess, where the figure stands, and what the solve reports."""
import numpy as np

from ..core import rigs as RG
from ..core.errors import AFError
from . import solve as S, store as ST
from .scene import LEGS
from .video import _camera, _each, cameras

FAR_OFF = 6.0            # pixels (at 1080 lines): a box further off its marks than this is not matched yet
LOOSE = 9.0              # degrees: a box its marks hold less firmly than this needs one more
HELD = 60.0              # degrees: a box its marks leave freer than this isn't held at all: a guess, whatever is visible of it
SLIDE = 0.4              # studs: how far a `loose` limb is off its joint, roughly
FLOOR = -3.0


def _hint(v):
    """a frame's `toward` entry as arrays: where the box's far end points, or {"end", "front"}: where its front faces too (body axes)"""
    vec = lambda d: np.asarray(S.WORDS[d] if isinstance(d, str) else d, float)
    return {k: vec(d) for k, d in v.items()} if isinstance(v, dict) else {"end": vec(v)}


def _fits_hint(R, T, hint):
    """does a box turned R (world) on a body turned T point where the hint says"""
    return all(-(T.T @ R)[:, {"end": 1, "front": 2}[n]] @ d > .3 * np.linalg.norm(d) for n, d in hint.items())


def _around(done, k, q=None):
    """the solved frames just before and after k (that have box q)"""
    ks = [v for v in done if v != k and (q is None or q in done[v]["R"])]
    lo, hi = [v for v in ks if v < k], [v for v in ks if v > k]
    return max(lo) if lo else None, min(hi) if hi else None


def _first(sc, k, turn):
    sc.start(k, turn)
    return sc.readings(k)


def _read(sc, k):
    return sc.readings(k)


def _way_between(sc, k, a, b, t):
    sc.start_between(k, a, b, t)
    c = sc.refine([k], points=False)
    return c, sc.readings(k)


def _together(sc, ks, hints):
    if hints is not None:
        sc.choose(hints)
    sc.refine(ks)
    return sc


def solve(m, only=None, again=False, log=lambda *a: None):
    """marks -> m["solved"] for the frames not solved yet (or `only` these, or all of them `again`) -> text lines"""
    from .scene import Scene
    ST.open_(m)
    B, every, F = S.Body(m["rig"], m.get("prop")), ST.keys(m), m["frames"]
    todo = [k for k in (only or every) if only or again or str(k) not in m["solved"]]
    if not todo:
        return ["every key frame is solved already (--again solves them all from the start)"]
    empty = [k for k in todo if not F[str(k)].get("marks")]
    if empty:
        raise AFError("E_BAD_INPUT", "frames %s have no marks yet" % ", ".join(map(str, empty)), clip=m["clip"], fix="af match %s --crop %d%s" % (m["clip"], empty[0], "   (only the marked ones: af match %s --solve --frames %s)" % (
                          m["clip"], ",".join(str(k) for k in todo if k not in empty)) if len(empty) < len(todo) else ""))
    cameras(m, log)
    kept = [k for k in every if str(k) in m["solved"] and k not in todo]
    pts = {n: (m.get("points_at") or {}).get(n, v) if kept else v for n, v in m["points"].items()}       # what is solved already stays
    sc = Scene(B, m["reference"]["size"], m["f"], pts, m["near"])
    for k in sorted(kept + todo):
        out = set(F[str(k)].get("loose") or []) | {"P"}
        marks = {n: v for n, v in (F[str(k)].get("marks") or {}).items() if n.split(":")[0] not in out}
        r = _back(m["solved"][str(k)]) if k in kept else None
        sc.add(k, F[str(k)]["camera"], marks, **({} if r is None else {"cam": _camera(m, r["cam"]), "R": r["R"]}))
    hints = {k: {q: _hint(v) for q, v in (F[str(k)].get("toward") or {}).items()} for k in every}
    left = sorted(todo)
    while True:                                            # each frame alone, and the landmarks it shows, which place the next frames
        ready = [k for k in left if sc.strength(k) >= 3]
        if not ready:
            break
        for k, G in zip(ready, _each(_first, [(sc, k, F[str(k)].get("turn")) for k in ready])):
            sc.frames[k] = G
            left.remove(k)
        sc.place()
        log("solving: frames %s" % ", ".join(map(str, ready)))
    strong = [k for k in sorted(kept + todo) if k not in left]
    if not strong:
        raise AFError("E_BAD_INPUT", "no key frame shows the body well enough (3 corners or landmarks of the torso)", clip=m["clip"],
                      fix="af match %s --crop %d" % (m["clip"], todo[0]))
    first = [k for k in strong if k not in kept]
    for turn in range(2 if first else 0):                  # again with the landmarks where they belong
        if turn:
            sc.frames.update(zip(first, _each(_read, [(sc, k) for k in first])))
        sc = _each(_together, [(sc, first, hints)], here=False)[0]
    jobs = []
    for k in left:                                         # little of the body in the picture: starts on the way between its neighbours
        a, b = _around({v: sc.frames[v] for v in strong}, k)
        a, b = (b, b) if a is None else (a, a) if b is None else (a, b)
        jobs += [(sc, k, a, b, t) for t in ((0.0,) if a == b else (.25, .5, .75))]
    best = {}
    for (_, k, *_), (c, G) in zip(jobs, _each(_way_between, jobs)):
        if k not in best or c < best[k]:
            best[k], sc.frames[k] = c, G
    sc = _each(_together, [(sc, None, hints if left else None)], here=False)[0]
    res = {k: {"cam": G["cam"].list(), "R": G["R"], "px": sc.off(k), "C": G["C"], "T": G.get("bodies") or [], "sure": G.get("sure") or {}} for k, G in sc.frames.items()}
    m["points_at"] = {n: ST.nums(v, 3) for n, v in sc.points.items() if n in sc.known}
    for k, r in zip(sorted(todo), _each(_record, [(m, B, res, k, hints[k]) for k in sorted(todo)])):
        m["solved"][str(k)] = r
    ST.touched(m, "solved frames %s" % ", ".join(map(str, sorted(todo))))
    return report(m, sorted(todo))


def _back(rec):
    """a solved record -> the solver's own numbers (the body at 0, 0, 0)"""
    c = list(rec["cam"])
    c[:3] = [a - b for a, b in zip(c[:3], rec.get("at") or (0, 0, 0))]
    return {"cam": c, "R": {q: ST.arr(v) for q, v in rec["R"].items()}}


def _record(m, B, res, k, hints):
    """one solved frame as match.json keeps it"""
    r, F = res[k], m["frames"][str(k)]
    full, loose = _filled(m, B, res, k), F.get("loose") or []
    have = {n.split(":")[0] for n in F["marks"]} | ({B.root} if B.rig == "R15" else set())
    rec = {"cam": r["cam"], "R": {q: ST.nums(x) for q, x in full.items()}, "at": [0.0, 0.0, 0.0], "up": 0.0, "true": {},
           "px": {q: round(v, 1) for q, v in r["px"].items()}, "sure": {q: round(min(v, 180.0), 1) for q, v in r["sure"].items() if q in have}, "guess": [], "also": {}}
    T = full[B.root]
    for q, a in [(B.root, r["T"])] + list(r["C"].items()):                    # other ways the box fits nearly as well
        a = [(e, x) for e, x in a if e < r["px"].get(q, 0.0) + 1.5 and RG.angle_deg(x, full[q]) > 25 and (q not in LEGS or (T.T @ x)[1, 1] > -.2)]
        if a and q in full:
            rec["also"][q] = ["%.1f px, %s" % (e, _way(q, x if q == B.root else T.T @ x)) for e, x in a[:2]]
    for q in loose:
        _loose(m, B, k, q, rec, hints.get(q) or {})
    rec["prop"] = _prop(m, B, k, rec, hints.get("P") or {}) if m.get("prop") else None
    said = F.get("seen") or {}
    rec["guess"] = sorted({q for q in full if q not in have} | {q for q, s in said.items() if s == "guess"} | {q for q, v in rec["sure"].items() if v >= HELD and said.get(q) != "seen"})
    return _settle(m, B, k, rec)


def _low(B, W):
    """the lowest corner of the feet"""
    return min(float((W[q][0] + (S.CORNERS * B.half[q]) @ W[q][1].T)[:, 1].min()) for q in (("RL", "LL") if B.rig == "R6" else ("RF", "LF")))


def _settle(m, B, k, rec):
    """the body at its height: the video's lower foot on the floor (y = -3), or `air` over it. Our figure stands higher by `up` when its legs,
    which can't slide up into the body, would sink"""
    F = m["frames"][str(k)]
    W = B.world((0, 0, 0), {q: ST.arr(v) for q, v in rec["R"].items()})
    V = dict(W, **{q: (np.asarray(t[:3], float), ST.arr(t[3:])) for q, t in rec["true"].items()})
    at = [float(v) for v in F["at"]] if F.get("at") else [0.0, FLOOR - _low(B, V) + float(F.get("air") or 0.0), 0.0]
    rec["up"] = round(max(0.0, FLOOR - (_low(B, W) + at[1])), 3)
    add = lambda v: [round(float(a) + b, 4) for a, b in zip(v[:3], at)] + list(v[3:])
    rec["at"] = [round(v, 4) for v in at]
    rec["cam"] = add(rec["cam"])
    rec["true"] = {q: add(t) for q, t in rec["true"].items()}
    if isinstance(rec["prop"], list):
        rec["prop"] = add(rec["prop"])
    return rec


def _far(m):
    """pixels: a box farther than this from its own marks does not fit"""
    return FAR_OFF * m["reference"]["size"][1] / 1080.0


def report(m, ks=None):
    """what the solve found, a line a frame: pixels off per box, the guesses, second readings, limbs that jump"""
    B, out = S.Body(m["rig"], m.get("prop")), []
    lim = _far(m)
    for k in ks or [k for k in ST.keys(m) if str(k) in m["solved"]]:
        s = m["solved"][str(k)]
        said = m["frames"][str(k)].get("seen") or {}
        off, soft = [q for q, v in s["px"].items() if v > lim], ["%s %s" % (q, "+-%.0f deg" % v if v < HELD else "not held at all") for q, v in (s.get("sure") or {}).items() if v > LOOSE and said.get(q) != "guess"]
        out.append("f%-3d %s%s%s%s%s" % (k, "  ".join("%s %.1f" % (q, v) for q, v in s["px"].items()), "   GUESS: " + ", ".join(s["guess"]) if s["guess"] else "",
                                        "   OFF: %s (more than %.0f px: a mis-named corner or limb, or it slid off its joint in the video: \"loose\")" % (", ".join(off), lim) if off else "",
                                        "   LOOSE: %s (mark one more corner or edge)" % ", ".join(soft) if soft else "",
                                        "".join("\n        %s also fits: %s" % (q, "; ".join(a)) for q, a in (s.get("also") or {}).items())))
    held = [k for k in ks or ST.keys(m) if m.get("prop") and (m["solved"].get(str(k)) or {}).get("prop") == "hand" and "P" not in m["solved"][str(k)]["px"]]
    if held:
        out.append("the prop: taken as in the hand in %s (no marks on it). If the video shows it anywhere else, mark it" % ", ".join("f%d" % k for k in held))
    return out + _jumps(m, B)


def _filled(m, B, res, k):
    """the frame's boxes, those no mark shows taken from its neighbours (on the way between them), turned with the body"""
    R = {q: np.asarray(x) for q, x in res[k]["R"].items()}
    T = R[B.root]
    rel = lambda v, q: np.asarray(res[v]["R"][B.root]).T @ np.asarray(res[v]["R"][q])
    for q in B.kids:
        if q in R or q == "P":
            continue
        a, b = _around(res, k, q)
        if a is None and b is None:
            R[q] = R[B.joint[q][0]] @ B.joint[q][3]
        elif a is None or b is None:
            R[q] = T @ rel(a if b is None else b, q)
        else:
            X = rel(a, q)
            R[q] = T @ X @ RG.rv(RG.rotvec(X.T @ rel(b, q)) * (k - a) / (b - a))
    return {B.root: T, **{q: R[q] for q in B.kids if q in R}}


def _marks_of(m, B, k, q):
    pts = {n: [0.0 if a is None else a for a in v] for n, v in {**m["points"], **(m.get("points_at") or {})}.items()}
    return S.read({n: v for n, v in m["frames"][str(k)]["marks"].items() if n.startswith(q + ":")}, B, pts).get(q)


def _loose(m, B, k, q, rec, hint):
    """a limb the video slid off its joint: where it is, turned freely; our figure takes only its turn. A free box often fits its marks two
    ways (nearer and farther ends swapped), and a few marks don't hold it at all: the one that slid least is believed, a leg pointing up
    into the body last"""
    r = _marks_of(m, B, k, q)
    if r is None:
        return
    W = B.world((0, 0, 0), {b: ST.arr(x) for b, x in rec["R"].items()})
    par, at, _, _ = B.joint[q]
    T = W[B.root][1]
    a = S.rigid(_camera(m, rec["cam"]), r, W[par][0] + W[par][1] @ at, B.pin[q], slack=SLIDE)
    a = [t for t in a if _fits_hint(t[2], T, hint)] or a
    a.sort(key=lambda t: t[3] + 6 * (q in LEGS and (T.T @ t[2])[1, 1] < -.2))
    if a:
        rec["R"][q] = ST.nums(a[0][2])
        rec["true"][q] = ST.nums(a[0][1], 4) + ST.nums(a[0][2])
        rec["px"][q] = round(a[0][0], 1)
        rec["also"].pop(q, None)
        also = ["%.1f px, %s" % (t[0], _way(q, T.T @ t[2])) for t in a[1:] if t[3] < a[0][3] + 3][:2]
        if also:
            rec["also"][q] = also


def _prop(m, B, k, rec, hint):
    """where the prop is: "hand" (in the grip), None (not in the picture: "prop": "gone"), or its own place from its marks"""
    say, r = m["frames"][str(k)].get("prop"), _marks_of(m, B, k, "P")
    if say in ("gone", "hand") or r is None:
        return None if say == "gone" else "hand"
    T = ST.arr(rec["R"][B.root])
    a = S.rigid(_camera(m, rec["cam"]), r)
    a = [t for t in a if _fits_hint(t[2], T, hint)] or a
    if not a:
        return "hand"
    rec["px"]["P"] = round(a[0][0], 1)
    rec["also"]["P"] = ["%.1f px, %s" % (t[0], _way("P", T.T @ t[2])) for t in a[1:] if t[0] < a[0][0] + 1.0][:2]
    if not rec["also"]["P"]:
        rec["also"].pop("P")
    return ST.nums(a[0][1], 4) + ST.nums(a[0][2])


def _words(d):
    d = np.asarray(d, float) / np.linalg.norm(d)
    n = sorted(S.WORDS, key=lambda w: -float(d @ S.WORDS[w]))
    return n[0] + (" and " + n[1] if d @ S.WORDS[n[1]] > .4 else "")


def _way(q, R):
    """a box's turn in words: a limb by its far end and its front, the others by their front"""
    return ("" if q in ("T", "LT", "UT", "H", "P") else "pointing %s, " % _words(-R[:, 1])) + "its front %s" % _words(-R[:, 2])


def _jumps(m, B):
    """limbs that turn a lot between neighbouring key frames a frame or two apart: usually a corner named wrongly"""
    out, ks = [], [k for k in ST.keys(m) if str(k) in m["solved"]]
    for a, b in zip(ks, ks[1:]):
        if b - a > 2:
            continue
        A, Z = m["solved"][str(a)]["R"], m["solved"][str(b)]["R"]
        for q in B.kids:
            if q in A and q in Z and q != "P":
                t = RG.angle_deg(ST.arr(A[B.root]).T @ ST.arr(A[q]), ST.arr(Z[B.root]).T @ ST.arr(Z[q])) / (b - a)
                if t > 75:
                    out.append("check %s between f%d and f%d: it turns %.0f deg a frame (a real snap, or left and right / front and back swapped?)" % (q, a, b, t))
    return out
