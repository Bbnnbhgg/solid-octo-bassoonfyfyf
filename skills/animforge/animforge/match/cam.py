"""The video's camera, in the character's own root axes (x right, y up, z back; the root faces -z and stands on y = -3 for R6).

    Cam: x, y, z (studs from the root's centre), yaw (+ = looks to the right of -z), pitch (+ = looks down), roll (+ = the picture's
    content turns left), f (focal length in pixels; a vertical field of view of 70 degrees is f = height / 1.4), cx, cy (picture centre)

`from_lines` finds yaw, pitch, roll and f of one frame by itself: a Roblox map is full of straight lines along three directions at right
angles (walls, floors, tiles, blocks). It returns the yaw against the map's grid, so it is known up to quarter turns: `grid_yaw` is the
root's own direction in that grid. The camera's place comes from the character (solve.py) or the floor."""
import numpy as np


class Cam:
    KEYS = ("x", "y", "z", "yaw", "pitch", "roll", "f")

    def __init__(self, x=0.0, y=0.0, z=8.0, yaw=0.0, pitch=0.0, roll=0.0, f=800.0, cx=960.0, cy=540.0):
        self.p, self.yaw, self.pitch, self.roll, self.f, self.cx, self.cy = np.array([x, y, z], float), float(yaw), float(pitch), float(roll), float(f), float(cx), float(cy)
        self._axes = None

    @classmethod
    def of(cls, v, size):
        """from the 7 numbers a match.json keeps, for a video of this (width, height)"""
        return cls(*v[:7], cx=size[0] / 2.0, cy=size[1] / 2.0)

    def list(self):
        return [round(float(a), 4) for a in (*self.p, self.yaw, self.pitch, self.roll, self.f)]

    def basis(self):
        if self._axes is None:                                                   # a camera never turns after it is made
            self._axes = basis(self.yaw, self.pitch, self.roll)
        return self._axes

    def proj(self, P):
        """world points -> picture pixels (points behind the camera come out far off the picture)"""
        f, r, u = self.basis()
        d = np.asarray(P, float) - self.p
        z = np.maximum(d @ f, 1e-3)
        return np.stack([self.cx + self.f * (d @ r) / z, self.cy - self.f * (d @ u) / z], -1)

    def depth(self, P):
        return (np.asarray(P, float) - self.p) @ self.basis()[0]

    def rays(self, X, Y):
        """directions through picture points (not normalised: their share along the view axis is 1)"""
        f, r, u = self.basis()
        return f + ((np.asarray(X, float) - self.cx)[..., None] * r + (self.cy - np.asarray(Y, float))[..., None] * u) / self.f


def basis(yaw, pitch, roll=0.0):
    """view axis, picture right, picture up"""
    y, p, q = np.radians(yaw), np.radians(pitch), np.radians(roll)
    f = np.array([np.sin(y) * np.cos(p), -np.sin(p), -np.cos(y) * np.cos(p)])
    r = np.array([np.cos(y), 0.0, np.sin(y)])
    u = np.cross(r, f)
    return f, np.cos(q) * r + np.sin(q) * u, np.cos(q) * u - np.sin(q) * r


# ------------------------------------------------------------------------------------------------ the angle and the zoom from straight lines
def segments(img, hide=(), least=28.0):
    """straight edges of a frame: [n, 4] x0 y0 x1 y1. hide: boxes (x0, y0, x1, y1) to leave out (the character, the interface)"""
    import cv2
    g = cv2.cvtColor(np.ascontiguousarray(img), cv2.COLOR_RGB2GRAY)
    s = cv2.createLineSegmentDetector().detect(g)[0]
    if s is None:
        return np.zeros((0, 4))
    s = np.asarray(s, float).reshape(-1, 4)
    s = s[np.hypot(s[:, 2] - s[:, 0], s[:, 3] - s[:, 1]) >= least]
    m = (s[:, :2] + s[:, 2:]) / 2
    keep = np.ones(len(s), bool)
    for x0, y0, x1, y1 in hide:
        keep &= ~((m[:, 0] > x0) & (m[:, 0] < x1) & (m[:, 1] > y0) & (m[:, 1] < y1))
    return s[keep]


def _off(S, yaw, pitch, roll, f, cx, cy):
    """[3, n] how far (pixels) each segment's end sits off the line from its middle toward the vanishing point of up / x / z"""
    b = np.stack(basis(yaw, pitch, roll))                                      # rows: view, right, up
    m = (S[:, :2] + S[:, 2:]) / 2
    h = (S[:, 2:] - S[:, :2]) / 2
    out = np.empty((3, len(S)))
    for i, d in enumerate(((0, 1.0, 0), (1.0, 0, 0), (0, 0, 1.0))):
        z, x, y = b @ np.array(d)                                              # the direction seen from the camera
        vx, vy = f * x - z * (m[:, 0] - cx), -f * y - z * (m[:, 1] - cy)       # middle -> vanishing point (works at infinity too)
        n = np.maximum(np.hypot(vx, vy), 1e-9)
        out[i] = np.abs(h[:, 0] * vy - h[:, 1] * vx) / n
    return out


def _scores(P, S, w, t, cx, cy):
    """how well each guess in P [n, 4] (yaw, pitch, roll, f) explains the segments: the three _off's of many guesses at once, best first"""
    y, p, q = np.radians(P[:, :3].astype(np.float32)).T
    f = P[:, 3].astype(np.float32)[:, None]
    O = np.zeros_like(y)
    F = np.stack([np.sin(y) * np.cos(p), -np.sin(p), -np.cos(y) * np.cos(p)], 1)
    R0, U0 = np.stack([np.cos(y), O, np.sin(y)], 1), np.stack([np.sin(y) * np.sin(p), np.cos(p), -np.cos(y) * np.sin(p)], 1)
    R, U = np.cos(q)[:, None] * R0 + np.sin(q)[:, None] * U0, np.cos(q)[:, None] * U0 - np.sin(q)[:, None] * R0
    m, h = ((S[:, :2] + S[:, 2:]) / 2 - (cx, cy)).astype(np.float32), ((S[:, 2:] - S[:, :2]) / 2).astype(np.float32)
    off = None
    for i in range(3):
        z, x, u = F[:, i:i + 1], R[:, i:i + 1], U[:, i:i + 1]
        vx, vy = f * x - z * m[:, 0], -f * u - z * m[:, 1]
        o = np.abs(h[:, 0] * vy - h[:, 1] * vx) / np.maximum(np.hypot(vx, vy), 1e-6)
        off = o if off is None else np.minimum(off, o)
    return np.clip(1 - off / t, 0, 1) @ w.astype(np.float32)


def from_lines(img, hide=(), near=None, f=None, spread=(45.0, 40.0, 15.0), tol=1.6, S=None):
    """yaw (against the map's grid, -45..45, or the quarter turn nearest `near`'s), pitch, roll, f and how sure -> dict
    near: (yaw, pitch, roll, f) of a neighbour frame (the search stays round it). f: a known focal length (kept)."""
    from scipy.optimize import least_squares
    H, W = img.shape[:2]
    cx, cy = W / 2.0, H / 2.0
    S = segments(img, hide) if S is None else S
    if len(S) < 12:
        return None
    L = np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1])
    big = S[np.argsort(-L)[:420]]
    wb = np.minimum(np.hypot(big[:, 2] - big[:, 0], big[:, 3] - big[:, 1]), 220.0)

    def score(p, A, w, t):
        return float((w * np.clip(1 - _off(A, *p, cx, cy).min(0) / t, 0, 1)).sum())
    c = near or (0.0, 0.0, 0.0, H / 1.4)
    sy, sp, sr = (45.0, 40.0, 15.0) if near is None else spread
    F = [f] if f else [c[3] * k for k in ((.75, .87, 1.0, 1.15, 1.32) if near is None else (.94, 1.0, 1.06))]
    grid = np.array([(y, p, r, q) for q in F for y in np.arange(c[0] - sy, c[0] + sy + .1, 3.0) for p in np.arange(c[1] - sp, c[1] + sp + .1, 3.0)
                     for r in np.arange(c[2] - sr, c[2] + sr + .1, 3.0)])
    A, w = big[:160], wb[:160]
    sc = np.concatenate([_scores(grid[i:i + 1000], A, w, 4.0, cx, cy) for i in range(0, len(grid), 1000)])
    best = None
    for i in np.argsort(-sc)[:8]:
        p = np.array(grid[i], float)
        for t in (5.0, 3.0, tol):
            o = _off(big, *p, cx, cy)
            k = o.argmin(0)
            on = o.min(0) < 2 * t

            def res(q):
                a = np.r_[q, f] if f else q
                e = _off(big[on], *a, cx, cy)[k[on], np.arange(on.sum())]
                return np.r_[e / t * np.sqrt(wb[on] / wb.max()), (q[2] - c[2]) / 40.0]
            if on.sum() < 6:
                break
            q = least_squares(res, p[:3] if f else p, loss="soft_l1", max_nfev=40).x
            p = np.r_[q, f] if f else q
        s = score(p, S, np.minimum(L, 220.0), tol)
        if best is None or s > best[0]:
            best = (s, p)
    s, p = best
    o = _off(S, *p, cx, cy)
    k, on = o.argmin(0), o.min(0) < tol
    return {"yaw": float(p[0]), "pitch": float(p[1]), "roll": float(p[2]), "f": float(p[3]), "share": round(s / np.minimum(L, 220.0).sum(), 3),
            "lines": [int((on & (k == i)).sum()) for i in range(3)], "S": S, "kind": np.where(on, k, -1)}


def draw_lines(img, r):
    """the frame with the lines it used: up green, x red, z blue, unused grey"""
    from PIL import Image, ImageDraw
    im = Image.fromarray(np.asarray(img))
    d = ImageDraw.Draw(im)
    for s, k in zip(r["S"], r["kind"]):
        d.line([tuple(s[:2]), tuple(s[2:])], fill=[(0, 200, 0), (255, 0, 0), (0, 60, 255), (150, 150, 150)][int(k)], width=3 if k >= 0 else 1)
    return im


# ------------------------------------------------------------------------------------------------ the camera's turning from frame to frame
def matrix(yaw, pitch, roll):
    """columns: picture right, picture up, toward the viewer"""
    f, r, u = basis(yaw, pitch, roll)
    return np.stack([r, u, -f], 1)


def angles(M):
    f = -M[:, 2]
    p = -np.degrees(np.arcsin(np.clip(f[1], -1, 1)))
    y = np.degrees(np.arctan2(f[0], -f[2]))
    _, r0, u0 = basis(y, p, 0.0)
    return float(y), float(p), float(np.degrees(np.arctan2(M[:, 0] @ u0, M[:, 0] @ r0)))


def apart(A, B):
    """degrees between two camera directions"""
    return float(np.degrees(np.arccos(np.clip((np.trace(A.T @ B) - 1) / 2, -1, 1))))


def features(img, hide=(), far=False):
    """points to follow from frame to frame. hide: boxes that are not scenery (the character, the interface). far: only bright, even areas
    (the sky and its clouds): near scenery shifts when the camera also MOVES fast, and a pure turn would then come out wrong"""
    import cv2
    im = np.ascontiguousarray(img)
    g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY)
    m = np.full(g.shape, 255, np.uint8)
    if far:
        a = im.astype(int)
        R, G, B = a[..., 0], a[..., 1], a[..., 2]
        sky = ((B > 190) & (B > R + 30)) | ((a.min(2) > 185) & (a.max(2) - a.min(2) < 45))
        k = np.ones((5, 5), np.uint8)
        sky = cv2.erode(cv2.morphologyEx(sky.astype(np.uint8), cv2.MORPH_OPEN, k), np.ones((13, 13), np.uint8))
        m[sky == 0] = 0
        g = cv2.createCLAHE(4.0, (8, 8)).apply(g)
    for x0, y0, x1, y1 in hide:
        m[max(0, int(y0)):max(0, int(y1)), max(0, int(x0)):max(0, int(x1))] = 0
    sift = cv2.SIFT_create(8000, contrastThreshold=.004, edgeThreshold=30) if far else cv2.SIFT_create(6000, contrastThreshold=.012, edgeThreshold=20)
    kp, d = sift.detectAndCompute(g, m)
    return np.array([k.pt for k in kp], float).reshape(-1, 2), d


def _fit(A, B):
    U, _, Vt = np.linalg.svd(np.swapaxes(B, -1, -2) @ A)
    D = np.zeros(U.shape)
    D[..., 0, 0] = D[..., 1, 1] = 1.0
    D[..., 2, 2] = np.linalg.det(U @ Vt)
    return U @ D @ Vt


def between(a, b, f, size, tol=0.25, tries=2500):
    """the camera's turn between two frames' features -> {"R" (a ray of frame a, turned, is the same ray in b), "agree", "matches", "error"}
    or None when too little of the scenery is in both"""
    import cv2
    (pa, da), (pb, db) = a, b
    if da is None or db is None or len(da) < 20 or len(db) < 20:
        return None
    m = cv2.BFMatcher().knnMatch(da, db, k=2)
    g = [t[0] for t in m if len(t) == 2 and t[0].distance < .75 * t[1].distance]
    if len(g) < 12:
        return None

    def rays(P):
        d = np.c_[(P[:, 0] - size[0] / 2) / f, -(P[:, 1] - size[1] / 2) / f, -np.ones(len(P))]
        return d / np.linalg.norm(d, axis=1)[:, None]
    A, B = rays(pa[[x.queryIdx for x in g]]), rays(pb[[x.trainIdx for x in g]])
    i = np.random.default_rng(0).integers(0, len(g), (tries, 2))
    wide = np.einsum("ij,ij->i", A[i[:, 0]], A[i[:, 1]]) < np.cos(np.radians(4))
    i = i[wide]
    if not len(i):
        return None
    lim = 2 * np.sin(np.radians(tol) / 2)
    best = None
    for s in range(0, len(i), 500):
        R = _fit(A[i[s:s + 500]], B[i[s:s + 500]])
        e = np.linalg.norm(B[None] - np.einsum("nij,kj->nki", R, A), axis=2)
        n = (e < lim).sum(1)
        j = int(n.argmax())
        if best is None or n[j] > best[0]:
            best = (int(n[j]), R[j], e[j] < lim)
    n, R, k = best
    for _ in range(5):
        R = _fit(A[k], B[k])
        e = np.linalg.norm(B - A @ R.T, axis=1)
        k = e < lim
        if k.sum() < 6:
            return None
    return {"R": R, "agree": int(k.sum()), "matches": len(g), "error": round(float(np.degrees(np.median(e[k]))), 3)}


def chain(links, known, frames):
    """every frame's camera direction from the turns between neighbours and the frames whose lines gave it. links: {(a, b): (R, sure)} (sure:
    its error in degrees), known: {frame: (yaw, pitch, roll, sure)} -> {frame: (yaw, pitch, roll)}. A yaw from lines is only known up
    to quarter turns: the way from the last sure frame picks it (a sure of .1 or less is a camera given by hand: taken as it is). A
    camera that also MOVES makes every followed turn a little wrong; so each sure frame is a new start, and what the turns between two
    of them get wrong is shared out over them"""
    from scipy.optimize import least_squares
    from ..core import rigs as RG
    frames = sorted(frames)
    k0 = min(known, key=lambda v: known[v][3])
    C = {k0: matrix(*known[k0][:3])}
    todo = True
    while todo:
        todo = False
        for (a, b), (R, _) in links.items():
            if a in C and b not in C:
                C[b], todo = C[a] @ R.T, True
            elif b in C and a not in C:
                C[a], todo = C[b] @ R, True
    K, at = {k0: (C[k0], known[k0][3])}, {k0: C[k0]}
    for way in ([v for v in frames if v > k0], [v for v in frames if v < k0][::-1]):
        last = k0
        for v in way:
            if v not in C:
                continue
            at[v] = K[last][0] @ C[last].T @ C[v]
            if v in known:
                y, p, r, s = known[v]
                q = min((matrix(y + 90 * n, p, r) for n in range(4 if s > .1 else 1)), key=lambda M: apart(M, at[v]))
                if s <= .1 or apart(q, at[v]) < 9 + (2.5 * abs(v - last) if s < .5 else 0):
                    K[v], last, at[v] = (q, s), v, q
    ks, links = sorted(K), dict(links)
    for a, b in zip(ks, ks[1:]):
        on = [e for e in links if a <= min(e) and max(e) <= b]
        gap = apart(K[a][0].T @ K[b][0], C[a].T @ C[b])
        for e in on if gap > 1 else []:
            links[e] = (links[e][0], max(links[e][1], gap / len(on)))
    vs = [v for v in frames if v in at]

    def unpack(x):
        return {v: at[v] @ RG.rv(x[3 * i:3 * i + 3]) for i, v in enumerate(vs)}

    def res(x):
        o = unpack(x)
        e = [np.degrees(RG.rotvec(o[b].T @ o[a] @ R.T)) / s for (a, b), (R, s) in links.items() if a in o and b in o]
        e += [np.degrees(RG.rotvec(o[v].T @ M)) / s for v, (M, s) in K.items()]
        return np.concatenate(e)
    s = least_squares(res, np.zeros(3 * len(vs)), loss="soft_l1")
    return {v: angles(M) for v, M in unpack(s.x).items()}
