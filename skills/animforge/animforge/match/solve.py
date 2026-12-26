"""From a few marked corners to the pose: where the body, the head and every limb are, each one free only to ROTATE about its joint.

A mark says "this corner of this box is at this pixel". Boxes by short names (R6: T torso, H head, RA LA RL LL limbs, P the prop's
Handle; R15: LT UT H, RUA RLA RH, LUA LLA LH, RUL RLL RF, LUL LLL LF, P). Corners by three letters in the box's OWN axes: R/L (the
CHARACTER's right / left), U/D (up / down, D = the hand end or the sole), F/B (front / back):

    "T:RDF": [868, 680]                      the torso's right-down-front corner; a third number is its weight (default 1)
    "RL:RDF-RUF": [[866, 900], [870, 700]]   points anywhere on the edge between two corners (for an edge whose ends are hidden)
    "P:(0,0.5,-1.3)": [850, 480]             any point of a box, in studs from its middle
    "T:(0,-1,-.5)-(0,1,-.5)": [[1174, 1075]] points on the line between any two such points (a zip, a seam)
    "T:eye": [895.2, 513.2]                  a named landmark (small letters), its place on the box in `points` (scene.py finds it)

This file: the rig as boxes on joints, the marks as numbers, one box alone from every direction at once (`rigid`: hung on its joint, or
free like a prop in the air), and what a picture shows of the boxes (`shown`). A second way a box fits as well is always found and said
("also fits"). The whole frame, and all frames together: scene.py."""
import itertools
import re

import numpy as np

from ..core import rigs as RG
import joint_check as JC  # noqa: E402

SHORT = {"R6": {"T": "Torso", "H": "Head", "RA": "Right Arm", "LA": "Left Arm", "RL": "Right Leg", "LL": "Left Leg", "P": "Handle"},
         "R15": {"LT": "LowerTorso", "UT": "UpperTorso", "H": "Head", "RUA": "RightUpperArm", "RLA": "RightLowerArm", "RH": "RightHand",
                 "LUA": "LeftUpperArm", "LLA": "LeftLowerArm", "LH": "LeftHand", "RUL": "RightUpperLeg", "RLL": "RightLowerLeg", "RF": "RightFoot",
                 "LUL": "LeftUpperLeg", "LLL": "LeftLowerLeg", "LF": "LeftFoot", "P": "Handle"}}
LETTER = {"R": (0, 1), "L": (0, -1), "U": (1, 1), "D": (1, -1), "F": (2, -1), "B": (2, 1)}
CORNERS = np.array(list(itertools.product((-1, 1), (-1, 1), (-1, 1))), float)
WORDS = {"down": (0, -1, 0), "up": (0, 1, 0), "forward": (0, 0, -1), "back": (0, 0, 1), "right": (1, 0, 0), "left": (-1, 0, 0)}
EDGES = [(i, j) for i in range(8) for j in range(i + 1, 8) if (CORNERS[i] != CORNERS[j]).sum() == 1]
FACES = {"right": (0, 1), "left": (0, -1), "top": (1, 1), "bottom": (1, -1), "front": (2, -1), "back": (2, 1)}


class Body:
    """the rig as the solver sees it: boxes hung on joints, parents first"""

    def __init__(self, rig="R6", prop=None):
        self.rig, self.rg = rig, RG.rig_dict(rig, prop)
        self.short = {k: v for k, v in SHORT[rig].items() if v in {j["part1"] for j in self.rg["joints"]}}
        self.name = {v: k for k, v in self.short.items()}
        self.half, self.joint, self.order = {}, {}, []
        size = {p["name"]: p["size"] for p in ((self.rg.get("prop") or {}).get("parts") or [])}
        for j in self.rg["joints"]:
            q = self.name.get(j["part1"])
            if q is None:
                continue
            s = (self.rg["parts"].get(j["part1"]) or {}).get("size") or size.get(j["part1"], [.4, .4, .4])
            if q == "H" and rig == "R6":
                s = [1.2, 1.2, 1.2]                                # the part is a 2x1x1 box, the head drawn on it a 1.2 cube
            self.half[q] = np.asarray(s, float) / 2
            c0, c1 = JC.cf(j["c0"]), JC.cf(j["c1"])
            self.joint[q] = (self.name.get(j["part0"]), c0[:3, 3], c1[:3, 3], c0[:3, :3] @ c1[:3, :3].T)
            self.order.append(q)
        self.root = self.order[0]
        self.kids = [q for q in self.order[1:]]
        # a box's joint, in its own axes (the root box turns about its middle), and the way from the root to it: [(box, a step in its axes)]
        self.pin = {q: np.zeros(3) if q == self.root else self.joint[q][2] for q in self.order}
        self.chain = {self.root: []}
        for q in self.kids:
            par, a, _, _ = self.joint[q]
            self.chain[q] = self.chain[par] + [(par, a - self.pin[par])]

    def world(self, p, R, free=None):
        """{short name: (centre, rotation)} from the root box's centre, every box's WORLD rotation, and `free` boxes at their own place"""
        out = {self.root: (np.asarray(p, float), R[self.root])}
        for q in self.kids:
            par, a, b, rest = self.joint[q]
            if free and q in free:
                out[q] = (np.asarray(free[q][0], float), np.asarray(free[q][1], float))
                continue
            c, Rp = out[par]
            Rq = R[q] if q in R else Rp @ rest
            out[q] = (c + Rp @ a - Rq @ b, Rq)
        return out

    def matrices(self, W):
        out = {}
        for q, (c, R) in W.items():
            M = np.eye(4)
            M[:3, :3], M[:3, 3] = R, c
            out[self.short[q]] = M
        return out


def corner(name, half):
    if name.startswith("("):
        return np.array([float(t) for t in name.strip("()").split(",")])
    s = np.zeros(3)
    for ch in name:
        ax, g = LETTER[ch]
        s[ax] = g
    return s * half


END = r"([RLUDFB]{3}|\([^)]*\))"


def read(marks, body, points=None):
    """the marks as arrays per box -> {box: (corner points, their pixels, weights, edge ends a, b, edge pixels, edge weights, names)}"""
    out = {}
    for key, v in marks.items():
        m = re.match(r"^(\w+):(.+)$", key)
        if not m or m.group(1) not in body.half:
            raise ValueError("mark '%s': no box '%s' (this rig has %s)" % (key, key.split(":")[0], ", ".join(body.half)))
        q, what = m.groups()
        h = body.half[q]
        r = out.setdefault(q, {"X": [], "px": [], "w": [], "A": [], "B": [], "ep": [], "ew": [], "cn": [], "en": [], "pn": {}})
        e = re.match("^" + END + "-" + END + "$", what)
        if e:
            for p in ([v] if np.isscalar(v[0]) else v):
                r["A"].append(corner(e.group(1), h)), r["B"].append(corner(e.group(2), h)), r["ep"].append(p[:2])
                r["ew"].append(p[2] if len(p) > 2 else 1.0), r["en"].append(key)
        elif re.match(r"^[a-z][a-z0-9_]*$", what):
            if key not in (points or {}):
                raise ValueError("mark '%s': no such landmark (add it to points: %s)" % (key, ", ".join(points or {}) or "none yet"))
            r["pn"][len(r["X"])] = key
            r["X"].append(np.asarray(points[key], float)), r["px"].append(v[:2]), r["w"].append(v[2] if len(v) > 2 else 1.0), r["cn"].append(key)
        else:
            r["X"].append(corner(what, h)), r["px"].append(v[:2]), r["w"].append(v[2] if len(v) > 2 else 1.0), r["cn"].append(key)
    n3 = lambda a, n: np.asarray(a, float).reshape(-1, n)
    return {q: {"X": n3(r["X"], 3), "px": n3(r["px"], 2), "w": np.asarray(r["w"], float), "A": n3(r["A"], 3), "B": n3(r["B"], 3),
                "ep": n3(r["ep"], 2), "ew": np.asarray(r["ew"], float), "cn": r["cn"], "en": r["en"], "pn": r["pn"]} for q, r in out.items()}


def aim(d, f):
    """a limb's world rotation: its -y along d, its -z as near f as it can be"""
    y = -np.asarray(d, float) / np.linalg.norm(d)
    z = -np.asarray(f, float)
    z = z - y * (z @ y)
    n = np.linalg.norm(z)
    z = z / n if n > 1e-6 else np.linalg.svd(y[None])[2][1]
    return np.stack([np.cross(y, z), y, z], 1)


STARTS = np.array([aim(d, f) for d in [(np.sin(a) * np.cos(e), np.sin(e), -np.cos(a) * np.cos(e)) for e in np.radians((-85, -55, -20, 15, 50, 85))
                                       for a in np.radians(np.arange(0, 360, 45))]
                   for f in ((0, 0, -1), (0, 0, 1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))])
SOFT = 4.0                                                                  # pixels: a mark further off than this pulls less and less
READ = 1.5                                                                  # pixels: how well a corner is read off the picture


def turns(w):
    """[n, 3] turn vectors (radians) -> [n, 3, 3]"""
    w = np.asarray(w, float).reshape(-1, 3)
    t = np.linalg.norm(w, axis=1)
    k = w / np.maximum(t, 1e-12)[:, None]
    K = np.zeros((len(w), 3, 3))
    K[:, 0, 1], K[:, 0, 2], K[:, 1, 2] = -k[:, 2], k[:, 1], -k[:, 0]
    K = K - np.swapaxes(K, 1, 2)
    return np.eye(3) + np.sin(t)[:, None, None] * K + (1 - np.cos(t))[:, None, None] * (K @ K)


def soft(e):
    """the robust cost of pixel errors along the last axis, and how much each one still counts"""
    z = 1.0 + (e / SOFT) ** 2
    return (SOFT ** 2 * (np.sqrt(z) - 1)).sum(-1), 1.0 / np.sqrt(z)


def seen_from(c, D, slope=True):
    """points given from the camera's place [..., 3] -> pixels [..., 2] and, with slope, how a pixel moves with its point [..., 2, 3]"""
    f, r, u = c.basis()
    z, x, y = np.maximum(D @ f, .05), D @ r, D @ u
    q = np.stack([c.cx + c.f * x / z, c.cy - c.f * y / z], -1)
    if not slope:
        return q, None
    k = (c.f / z)[..., None]
    return q, np.stack([k * (r - (x / z)[..., None] * f), -k * (u - (y / z)[..., None] * f)], -2)


def off_line(a, b, p):
    """points p against the lines a-b (pixels) -> (how far off, the line's normal, how far along the line: 0 at a, 1 at b)"""
    d, e = b - a, p - a
    n2 = np.maximum((d ** 2).sum(-1), 1e-9)
    n = np.stack([-d[..., 1], d[..., 0]], -1) / np.sqrt(n2)[..., None]
    return (e * n).sum(-1), n, (e * d).sum(-1) / n2


def gather(r, q, J=None):
    """a box's points as pixels q [..., points, 2] (its corners, then the first and the second ends of its edges) against its marks ->
    errors [..., rows], and the rows' slopes from the points' slopes J [..., points, 2, k]"""
    m, k = len(r["X"]), len(r["A"])
    d, n, t = off_line(q[..., m:m + k, :], q[..., m + k:, :], r["ep"])
    e = np.concatenate([((q[..., :m, :] - r["px"]) * r["w"][:, None]).reshape(q.shape[:-2] + (2 * m,)), d * r["ew"]], -1)
    if J is None:
        return e
    g = (1 - t)[..., None, None] * J[..., m:m + k, :, :] + t[..., None, None] * J[..., m + k:, :, :]
    return e, np.concatenate([(J[..., :m, :, :] * r["w"][:, None, None]).reshape(J.shape[:-3] + (2 * m, J.shape[-1])),
                              -np.einsum("...ka,...kaj->...kj", n, g) * r["ew"][:, None]], -2)


def spots(r):
    return np.concatenate([r["X"], r["A"], r["B"]])


def off(c, r, o, R):
    """root mean square pixels between a box (its middle o, its turn R) and its marks"""
    return float(np.sqrt(np.mean(gather(r, seen_from(c, o + spots(r) @ R.T - c.p, False)[0]) ** 2)))


def rigid(c, r, at=None, pin=(0, 0, 0), slack=0.0, starts=None, near=None, rounds=(10, 25), apart=15.0, most=6):
    """one box against its marks, from many starts at once -> [(rms pixels, its middle, its turn, cost)], best first, each at least
    `apart` degrees from the better ones. at: its joint's place, `pin` the joint on the box (it only turns); with `slack` it may slide off that
    joint, `slack` studs costing as much as READ pixels; without `at` it is free, and `near` (its middle) says roughly how far away it is"""
    R = np.asarray(STARTS if starts is None else starts, float).reshape(-1, 3, 3)
    X, free, n = spots(r) - np.asarray(pin, float), at is None or slack > 0, len(R)
    m, k = len(r["X"]), len(r["A"])
    if at is None:                                                       # as far away as its size says, for every start
        Y = r["X"] if m >= 2 else np.concatenate([r["X"], (r["A"] + r["B"]) / 2])
        px = r["px"] if m >= 2 else np.concatenate([r["px"], r["ep"]])
        f, ri, u = c.basis()
        y0, p0 = Y.mean(0), px.mean(0)
        Z = np.einsum("nij,mj->nmi", R, Y - y0)
        a = np.stack([Z @ ri, -(Z @ u)], -1)
        big = max(float(np.linalg.norm(px - p0)), 4.0) / max(float(np.linalg.norm(Y - y0)), .05)
        s = np.clip((a * (px - p0)).sum((1, 2)) / np.maximum((a ** 2).sum((1, 2)), 1e-9), big * .7, big * 4)
        d = c.f / s if near is None else np.full(n, max(1.0, float((np.asarray(near) - c.p) @ f)))
        T = c.p + d[:, None] * (f + (p0[0] - c.cx) / c.f * ri - (p0[1] - c.cy) / c.f * u) - R @ y0
    else:
        T = np.tile(np.asarray(at, float), (n, 1))

    pull = READ / slack if slack else 0.0

    def look(R, T, slope):
        q, G = seen_from(c, T[:, None] + np.einsum("nij,mj->nmi", R, X) - c.p, slope)
        if not slope:
            e = gather(r, q)
            return np.concatenate([e, pull * (T - at)], 1) if pull else e
        J = np.cross(X[None, :, None], np.einsum("nij,nmai->nmaj", R, G))
        e, J = gather(r, q, np.concatenate([J, G], -1) if free else J)
        if pull:
            e, J = np.concatenate([e, pull * (T - at)], 1), np.concatenate([J, np.tile(np.eye(3, 6, 3) * pull, (len(R), 1, 1))], 1)
        return e, J
    cost = soft(look(R, T, False))[0]
    for part, times in enumerate(rounds):
        if part:                                                         # the best ones go on, one of a kind
            i = []
            for a in np.argsort(cost):
                same = np.einsum("ij,nij->n", R[a], R[i]) > 1 + 2 * np.cos(np.radians(6)) if i else np.zeros(1, bool)
                if len(i) < 32 and not (same & (np.linalg.norm(T[i] - T[a], axis=1) < .3) if free and i else same).any():
                    i.append(a)
            R, T, cost = R[i], T[i], cost[i]
        lam = np.full(len(R), 1e-2)
        for _ in range(times):
            e, J = look(R, T, True)
            w = soft(e)[1]
            H = np.einsum("nij,ni,nik->njk", J, w, J)
            g = np.einsum("nij,ni,ni->nj", J, w, e)
            D = np.einsum("njj->nj", H)
            H = H + np.einsum("n,nj,jk->njk", lam, D, np.eye(D.shape[1])) + 1e-6 * np.eye(D.shape[1])
            x = -np.linalg.solve(H, g[..., None])[..., 0]
            x[:, :3] *= np.minimum(1.0, .7 / np.maximum(np.linalg.norm(x[:, :3], axis=1), 1e-9))[:, None]
            R2, T2 = R @ turns(x[:, :3]), T + x[:, 3:] if free else T
            new = soft(look(R2, T2, False))[0]
            ok = new < cost
            R, T, cost = np.where(ok[:, None, None], R2, R), np.where(ok[:, None], T2, T), np.where(ok, new, cost)
            lam = np.clip(np.where(ok, lam * .25, lam * 6), 1e-7, 1e7)
    out = []
    e, T = look(R, T, False), T - np.einsum("nij,j->ni", R, np.asarray(pin, float))
    e = e[:, :-3] if pull else e
    for i in np.argsort(cost):
        if free and c.depth(T[i]) < .5:
            continue
        if len(out) < most and all(RG.angle_deg(R[i], o[2]) > apart or free and np.linalg.norm(T[i] - o[1]) > .7 for o in out):
            out.append((float(np.sqrt(np.mean(e[i] ** 2))) if e.shape[1] else 0.0, T[i], R[i], float(cost[i])))
    return out


# ------------------------------------------------------------------------------------------------ what the picture can see of it
def shown(c, body, W, box, step=4, look=None):
    """{box: {"faces": {face: share of what shows}, "share": seen part of its outline, "depth": studs along the view}} by ray casting"""
    x0, y0, x1, y1 = box
    X, Y = np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(y0 + step / 2, y1, step))
    D = c.rays(X, Y).reshape(-1, 3)
    best, own, face, alone = np.full(len(D), np.inf), np.full(len(D), -1), np.zeros(len(D), int), {}
    qs = list(W)
    for i, q in enumerate(qs):
        p, R = W[q]
        t, fc = hit(c.p, D, p, R, body.half[q])
        alone[q] = int(np.isfinite(t).sum())
        k = t < best
        best[k], own[k], face[k] = t[k], i, fc[k]
    out = {}
    names = ["left", "right", "bottom", "top", "front", "back"]
    for i, q in enumerate(qs):
        k = own == i
        n = int(k.sum())
        out[q] = {"share": round(n / max(alone[q], 1), 2), "faces": {names[z]: round(float((face[k] == z).mean()), 2) for z in range(6) if n and (face[k] == z).mean() > .05},
                  "depth": float(c.depth(W[q][0]))}
    return out


def hit(O, D, p, R, half):
    """rays into one box -> (distance along each, inf = misses; the face: 0 left 1 right 2 bottom 3 top 4 front 5 back)"""
    o, d = (O - p) @ R, D @ R
    d = np.where(np.abs(d) < 1e-9, 1e-9, d)
    a, b = (-half - o) / d, (half - o) / d
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    ax = lo.argmax(1)
    tn, tf = lo[np.arange(len(d)), ax], hi.min(1)
    t = np.where((tn <= tf) & (tn > 0.05), tn, np.inf)
    return t, ax * 2 + (d[np.arange(len(d)), ax] < 0)
