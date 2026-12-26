"""All key frames of a video solved together: they share the lens and the landmarks (a skull printed on the chest, the drawn mouth).

A landmark is a named point of a box, `"T:eye"`: a precise spot the eye finds in many frames (a print, a button, an ear tip). Its place on
the box, [x, y, z] in studs from the box's middle, is found from the frames that also show the box's corners, and then it helps the frames
that don't; a coordinate given as null (None) is solved, `near` says roughly where it is.

    S = Scene(body, size, f, points, near)
    S.add(v, angles, marks, ...)          a key frame: the camera's (yaw, pitch, roll) in map axes and its marks (solve.py)
    S.start(v) ; S.readings(v)            the camera's place and the body's turn from the body's own marks; then every way each limb fits
    S.choose()                            one reading per limb and frame: close to its marks, no limb turning over between two key frames
    S.refine()                            every frame and the landmarks at once; S.frames[v] -> {"cam", "R": {box: world rotation}}

The root box sits at (0, 0, 0) in every frame: one camera can't tell a body that moves from a camera that moves. poses.py then puts the
body at the height where its lower foot stands on the floor. Limbs and the head only rotate about their joints."""
import numpy as np

from ..core import rigs as RG
from . import cam as CAM
from . import solve as S

READ = S.READ          # pixels: how well the eye reads a mark
LEGS = ("RL", "LL", "RUL", "LUL")                                                 # a thigh that points up is the last thing to believe
SNAP = 12.0            # degrees a frame a limb may turn against the body for free between key frames (a faster turn is a snap, or a wrong reading)


class Scene:
    def __init__(self, body, size, f, points=None, near=None):
        self.body, self.size, self.f = body, size, float(f)
        self.points, self.open, self.guess, self.known = {}, {}, {}, set()
        for name, at in (points or {}).items():
            h = body.half[name.split(":")[0]]
            g = (near or {}).get(name) or [0.0, 0.0, -float(h[2])]
            self.open[name] = [i for i in range(3) if at[i] is None]
            self.points[name] = np.array([g[i] if at[i] is None else at[i] for i in range(3)], float)
            self.guess[name] = self.points[name].copy()
            if not self.open[name] or name in (near or {}):
                self.known.add(name)                                          # good enough to start from
        self.frames = {}

    def add(self, v, angles, marks, slack=0.4, like=None, keep=None, cam=None, R=None):
        """angles: the camera's (yaw, pitch, roll); slack: how far (degrees) they may move. like: {box: world rotation} it is pulled to,
        keep: {box: pixels a degree}. cam and R of a frame solved before: it stays as it is and only helps the others"""
        self.frames[v] = {"angles": np.array(angles[:3], float), "M": S.read(marks, self.body, self.points), "slack": float(slack), "like": dict(like or {}),
                          "keep": dict(keep or {}), "cam": cam, "R": dict(R or {}), "C": {}, "fixed": cam is not None}
        return self.frames[v]

    def uses(self, v, name):
        m = self.frames[v]["M"].get(name.split(":")[0])
        return bool(m) and name in m["pn"].values()

    def _marks(self, v, q):
        """a box's marks with the landmarks at their newest places, those nobody has placed yet left out"""
        r = self.frames[v]["M"].get(q)
        if r is None:
            return None
        for i, key in r["pn"].items():
            r["X"][i] = self.points[key]
        out = [i for i, key in r["pn"].items() if key not in self.known]
        if out:
            k = np.setdiff1d(np.arange(len(r["X"])), out)
            r = dict(r, X=r["X"][k], px=r["px"][k], w=r["w"][k], pn={int(np.where(k == i)[0][0]): n for i, n in r["pn"].items() if i not in out})
        return r if len(r["X"]) + len(r["A"]) else None

    def strength(self, v):
        """how much of the body the frame's marks hold: its corners and known landmarks, an edge point counts half; 3 are enough to place it"""
        n = 0.0
        for q in ("T", "LT", "UT"):
            r = self._marks(v, q) if q in self.body.half else None
            n += 0 if r is None else len(r["X"]) + .5 * len(r["A"])
        return n

    # ------------------------------------------------------------------ a first pose, frame by frame
    def camera(self, v, p):
        a = self.frames[v]["angles"]
        return CAM.Cam(*p, *a, self.f, self.size[0] / 2, self.size[1] / 2)

    def start(self, v, turn=None):
        """the camera's place and the body's turn. turn: roughly where the body faces (degrees right of the map's -z), when two fit"""
        F, B = self.frames[v], self.body
        r = self._marks(v, B.root)
        if B.rig == "R15":                                                        # chest and hips read as one box to start with
            u = self._marks(v, "UT")
            if u is not None:
                _, a, b, rest = B.joint["UT"]
                put = lambda X: a + (X - b) @ rest.T
                u = dict(u, X=put(u["X"]), A=put(u["A"]), B=put(u["B"]))
                r = u if r is None else {k: np.concatenate([r[k], u[k]]) for k in ("X", "px", "w", "A", "B", "ep", "ew")}
        a = S.rigid(self.camera(v, (0, 0, 0)), r)

        def odd(t):                                                               # of two that fit as well, the one that stands more upright
            return t[0] + .012 * np.degrees(np.arccos(np.clip(t[2][1, 1], -1, 1))) + (0 if turn is None else .05 * RG.angle_deg(t[2], RG.Ry(-turn)))
        a = sorted(a, key=odd)
        F["cam"], F["R"], F["C"] = self.camera(v, -a[0][1]), {B.root: a[0][2]}, {}
        F["bodies"] = [(t[0], t[2]) for t in a[1:4] if t[0] < 1.6 * a[0][0] + 1.5]
        return F

    def start_between(self, v, a, b, t):
        """a frame that shows too little of the body starts on the way from frame a to frame b, and stays near it where it shows nothing"""
        F, A, Z = self.frames[v], self.frames[a], self.frames[b]
        F["cam"] = self.camera(v, (1 - t) * A["cam"].p + t * Z["cam"].p)
        need = {self.body.root} | set(F["M"]) | {p for q in F["M"] if q in self.body.chain for p, _ in self.body.chain[q]}
        F["R"] = {q: R for q, R in way(self.body, A["R"], Z["R"], t).items() if q in need}
        F["like"] = dict(F["R"])
        F["keep"] = {q: .02 if q in F["M"] and q != self.body.root else .25 for q in F["R"]}
        F["C"] = {}
        return F

    def readings(self, v, boxes=None):
        """every way each marked limb fits, parents first: F["C"][box] = [(rms pixels, world rotation)]"""
        F, B = self.frames[v], self.body
        for q in boxes or B.kids:
            r = self._marks(v, q)
            if r is None or q == "P":
                continue
            par, a, b, rest = B.joint[q]
            W = B.world((0, 0, 0), F["R"])
            got = S.rigid(F["cam"], r, W[par][0] + W[par][1] @ a, b, starts=np.concatenate([S.STARTS, (W[par][1] @ rest)[None]]))
            F["C"][q] = [(t[0], t[2]) for t in got if t[0] < 2 * got[0][0] + 2.5]
            F["R"][q] = F["C"][q][0][1]
        return F

    def choose(self, hints=None):
        """one reading per limb and frame. A limb seen only by its edges fits front and back, or upside down, nearly as well: over all key
        frames, the row of readings wins that is close to the marks, near rest, and does not turn over between two of them. hints: {frame:
        {box: {"end": where its far end points, "front": where its front faces}}} in the body's axes"""
        T, turned = self.body.root, set()
        for q in self.body.kids:
            for v in [v for v, p in turned if p == self.body.joint[q][0] and self.frames[v]["C"].get(q)]:
                self.readings(v, [q])                                             # its parent moved: its joint is somewhere else now
            V = [v for v in sorted(self.frames) if q in self.frames[v]["R"] and (self.frames[v]["C"].get(q) or self.frames[v]["fixed"])]
            if not V or all(len(self.frames[v]["C"].get(q, ())) < 2 for v in V):
                continue
            rest = self.body.joint[q][3]
            C, U = {}, {}
            for v in V:
                F = self.frames[v]
                c = F["C"].get(q) or [(0.0, F["R"][q])]
                C[v] = [F["R"][T].T @ R for _, R in c]
                U[v] = np.array([e + .01 * RG.angle_deg(rest, R) + (6.0 * max(0.0, -R[1, 1] - .2) if q in LEGS else 0.0) for (e, _), R in zip(c, C[v])])
                for n, d in (((hints or {}).get(v) or {}).get(q) or {}).items():
                    U[v] += [0.0 if -R[:, {"end": 1, "front": 2}[n]] @ d > .3 * np.linalg.norm(d) else 100.0 for R in C[v]]
            best, back = U[V[0]], []
            for a, b in zip(V, V[1:]):
                t = np.array([[.04 * max(0.0, RG.angle_deg(A, Z) - SNAP * (b - a)) for A in C[a]] for Z in C[b]]) + best[None]
                back.append(t.argmin(1))
                best = U[b] + t.min(1)
            i = int(best.argmin())
            for v, k in zip(reversed(V), [*reversed(back), None]):
                F = self.frames[v]
                if not F["fixed"]:
                    F["R"][q] = F["C"][q][i][1]
                    if i:
                        turned.add((v, q))
                i = i if k is None else int(k[i])

    def place(self):
        """landmarks nobody has placed yet, from the frames that already have their box"""
        for name in self.points:
            q = name.split(":")[0]
            use = [v for v in self.frames if name not in self.known and self.uses(v, name) and q in self.frames[v]["R"]]
            if not use:
                continue
            H, g = 1e-3 * np.eye(3), 1e-3 * self.guess[name]
            for v in use:                                                         # the point nearest to all the rays, on the box
                F = self.frames[v]
                r = F["M"][q]
                px = r["px"][next(i for i, n in r["pn"].items() if n == name)]
                o, R = self.body.world((0, 0, 0), F["R"])[q]
                d = F["cam"].rays(px[0], px[1]).reshape(3)
                d = R.T @ (d / np.linalg.norm(d))
                E = np.eye(3) - np.outer(d, d)
                H += E
                g = g + E @ (R.T @ (F["cam"].p - o))
            i = self.open[name]
            k = [j for j in range(3) if j not in i]
            x = self.points[name].copy()
            x[i] = np.linalg.solve(H[np.ix_(i, i)], g[i] - H[np.ix_(i, k)] @ x[k])
            h = self.body.half[q]
            self.points[name] = np.clip(x, -1.3 * h - .3, 1.3 * h + .3)
            self.guess[name] = self.points[name].copy()
            self.known.add(name)

    # ------------------------------------------------------------------ everything together
    def _look(self, v, free, slope=True):
        """a frame's errors and their slopes: columns are the camera (its place, then degrees), 3 a box, then the open landmarks `free`"""
        F, B = self.frames[v], self.body
        c, R = F["cam"], F["R"]
        col = {q: 6 + 3 * i for i, q in enumerate(R)}
        n0 = 6 + 3 * len(R)
        n = n0 + sum(len(self.open[k]) for k in free)
        W = B.world((0, 0, 0), R)
        E, J = [], []
        if slope:
            base = c.basis()
            step = [[(x - y) / 1e-3 for x, y in zip(CAM.basis(*(np.array([c.yaw, c.pitch, c.roll]) + 1e-3 * np.eye(3)[i])), base)] for i in range(3)]
        for q in F["M"]:
            r = self._marks(v, q)
            if r is None or q not in col:
                continue
            X, (o, Rq) = S.spots(r), W[q]
            D = o + X @ Rq.T - c.p
            px, G = S.seen_from(c, D, slope)
            if not slope:
                E.append(S.gather(r, px))
                continue
            j = np.zeros((len(X), 2, n))
            j[:, :, :3] = -G
            z = np.maximum(D @ base[0], .05)
            x, y = D @ base[1], D @ base[2]
            for i, (df, dr, du) in enumerate(step):
                j[:, 0, 3 + i] = c.f * ((D @ dr) / z - x * (D @ df) / z ** 2)
                j[:, 1, 3 + i] = -c.f * ((D @ du) / z - y * (D @ df) / z ** 2)
            j[:, :, col[q]:col[q] + 3] += np.cross((X - B.pin[q])[:, None], G @ Rq)
            for a, vec in B.chain[q]:
                if a in col:
                    j[:, :, col[a]:col[a] + 3] += np.cross(vec, G @ R[a])
            at = n0
            for name in free:
                k = len(self.open[name])
                for i, key in r["pn"].items():
                    if key == name:
                        j[i, :, at:at + k] = (G[i] @ Rq)[:, self.open[name]]
                at += k
            e, j = S.gather(r, px, j)
            E.append(e), J.append(j)
        E = np.concatenate(E) if E else np.zeros(0)
        # the pulls that are no marks: the camera's angles, and rotations a frame has to stay near
        s = 4.0 / F["slack"]
        P = [s * (np.array([c.yaw, c.pitch, c.roll]) - F["angles"])]
        for q, L in F["like"].items():
            if q in col:
                P.append(F["keep"].get(q, .05) * np.degrees(RG.rotvec(np.asarray(L).T @ R[q])))
        if not slope:
            return E, np.concatenate(P)
        K = [np.concatenate([np.zeros((3, 3)), s * np.eye(3), np.zeros((3, n - 6))], 1)]
        for q in F["like"]:
            if q in col:
                k = np.zeros((3, n))
                k[:, col[q]:col[q] + 3] = F["keep"].get(q, .05) * np.degrees(1.0) * np.eye(3)
                K.append(k)
        return E, np.concatenate(P), np.concatenate(J) if J else np.zeros((0, n)), np.concatenate(K)

    def refine(self, only=None, points=True, rounds=40, pull=2.0):
        """every frame (or `only` these) and the open landmarks at once. pull: pixels half a stud, how strongly a landmark stays where it was
        first seen -> the cost"""
        V = [v for v in (only or sorted(self.frames)) if self.frames[v]["cam"] is not None and not self.frames[v]["fixed"]]
        free = [n for n in self.points if points and self.open[n] and n in self.known and any(self.uses(v, n) for v in V)]
        at, N = {}, 0
        for v in V:
            at[v] = (N, 6 + 3 * len(self.frames[v]["R"]))
            N += at[v][1]
        nf = sum(len(self.open[n]) for n in free)
        hold = pull / .5

        def cost():
            t = 0.0
            for v in V:
                e, p = self._look(v, free, False)
                t += float(S.soft(e)[0]) + .5 * float(p @ p)
            return t + sum(.5 * hold ** 2 * float(((self.points[n] - self.guess[n])[self.open[n]] ** 2).sum()) for n in free)
        now, lam, small = cost(), 1e-3, 0
        for _ in range(rounds):
            H, g = np.zeros((N + nf, N + nf)), np.zeros(N + nf)
            for v in V:
                e, p, J, K = self._look(v, free)
                w = S.soft(e)[1]
                i, n = at[v]
                ix = np.r_[np.arange(i, i + n), np.arange(N, N + nf)]
                H[np.ix_(ix, ix)] += (J * w[:, None]).T @ J + K.T @ K
                g[ix] += J.T @ (w * e) + K.T @ p
            k = N
            for name in free:
                for a in self.open[name]:
                    H[k, k] += hold ** 2
                    g[k] += hold ** 2 * (self.points[name][a] - self.guess[name][a])
                    k += 1
            old = {v: (self.frames[v]["cam"], dict(self.frames[v]["R"])) for v in V}, {n: self.points[n].copy() for n in free}
            for _ in range(8):
                x = -np.linalg.solve(H + np.diag(lam * np.diag(H) + 1e-7), g)
                for v in V:
                    i, n = at[v]
                    c = old[0][v][0]
                    self.frames[v]["cam"] = CAM.Cam(*(c.p + x[i:i + 3]), c.yaw + x[i + 3], c.pitch + x[i + 4], c.roll + x[i + 5], c.f, c.cx, c.cy)
                    T = S.turns(x[i + 6:i + n])
                    self.frames[v]["R"] = {q: R @ T[j] for j, (q, R) in enumerate(old[0][v][1].items())}
                k = N
                for name in free:
                    m = len(self.open[name])
                    p = old[1][name].copy()
                    p[self.open[name]] += x[k:k + m]
                    self.points[name] = p
                    k += m
                new = cost()
                if new < now:
                    lam = max(lam * .3, 1e-9)
                    break
                lam *= 8
            else:                                                                 # no step helps any more
                for v in V:
                    self.frames[v]["cam"], self.frames[v]["R"] = old[0][v]
                self.points.update(old[1])
                break
            small = small + 1 if now - new < 1e-4 * now + 1e-4 else 0
            now = new
            if small > 1:
                break
        C = np.linalg.pinv(H + 1e-7 * np.eye(len(H)), hermitian=True) if V else None
        for v in V:                                                               # how far each box could still turn for marks READ px off
            i = at[v][0] + 6
            self.frames[v]["sure"] = {q: float(np.degrees(READ * np.sqrt(max(0.0, np.linalg.eigvalsh(C[i + 3 * j:i + 3 * j + 3, i + 3 * j:i + 3 * j + 3])[-1]))))
                                      for j, q in enumerate(self.frames[v]["R"])}
        return now

    # ------------------------------------------------------------------ reading the result
    def off(self, v):
        """{box: root mean square pixels off its marks} of one frame"""
        F = self.frames[v]
        W = self.body.world((0, 0, 0), F["R"])
        M = {q: self._marks(v, q) for q in F["M"] if q in F["R"]}
        return {q: S.off(F["cam"], r, *W[q]) for q, r in M.items() if r is not None}


def way(body, A, Z, t):
    """a pose on the way from A to Z ({box: world rotation}): the body's turn, and every box's turn against its body"""
    mix = lambda a, b: a @ RG.rv(RG.rotvec(a.T @ b) * t)
    T = mix(A[body.root], Z[body.root])
    return {body.root: T, **{q: T @ mix(A[body.root].T @ A[q], Z[body.root].T @ Z[q]) for q in body.kids if q in A and q in Z}}
