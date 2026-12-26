"""A move's effects in its preview video: the same recipes the game plays (bundle\\recipes.py), drawn with simple pictures made here instead of Roblox's own.

    fx = Effects(clip, rig, events, info)      events = a bundle's "vfx" list (vfx.suggest)
    fx.draw(image, view, window, px, t, W)     the picture of the pose W at t seconds after the move started, with everything that is in the air by then

It is close, not equal: no light on the body and no afterimages, and each spark flies its own way. What it is for: seeing that the right thing happens at the right moment,
in the right colour, without opening Studio.
"""
import math
import zlib

import cv2
import numpy as np

from ..bundle import recipes, swing
from ..core import clip as C
from ..keypose import air as AIR
import joint_check as JC  # noqa: E402
import view4 as V4  # noqa: E402

BG, TILES = (52, 57, 72), {(214, 216, 222): (74, 80, 97), (200, 203, 210): (66, 72, 88)}       # a dark stage: a white streak cannot be seen on a white one
GROUND = np.array([84, 92, 110], float)
PARTS = {"R6": {"Root": "HumanoidRootPart", "LeftHand": "Left Arm", "RightHand": "Right Arm", "LeftFoot": "Left Leg", "RightFoot": "Right Leg"},
         "R15": {"Root": "HumanoidRootPart", "Torso": "UpperTorso"}}                         # luau\AnimForge\Parts.luau
RAMP = .05                                                                                    # seconds a streak needs to come up from faint to full (Ribbons.luau)
LN2 = math.log(2)


# ------------------------------------------------------------------------------------------------ pictures
def _pictures(n=128):
    y, x = np.mgrid[-1:1:n * 1j, -1:1:n * 1j]
    r, a = np.hypot(x, y), np.arctan2(y, x)
    edge = np.clip((1 - r) * 5, 0, 1)
    rng = np.random.default_rng(4)
    noise = sum(cv2.resize(rng.random((k, k)), (n, n), interpolation=cv2.INTER_CUBIC) / 2 ** i for i, k in enumerate((4, 8, 16))) / 1.75
    rays = np.clip(.022 / (np.abs(x) + .004) * (1 - np.abs(y)) ** 2, 0, 1) + np.clip(.022 / (np.abs(y) + .004) * (1 - np.abs(x)) ** 2, 0, 1)
    fine = np.abs(np.cos(a * 6)) ** 40 * np.clip(1 - r * 1.45, 0, 1)
    out = {
        "glow": np.exp(-(r / .42) ** 2) * edge, "star": np.clip(rays * .9 + fine * .7 + np.exp(-(r / .16) ** 2), 0, 1) * edge,
        "ring": np.exp(-((r - .88) / .045) ** 2) + .25 * np.exp(-((r - .8) / .1) ** 2), "wave": np.clip(r / .92, 0, 1) ** 3 * np.clip((1 - r) * 12, 0, 1) * .55,
        "smoke": np.clip(np.exp(-(r / .62) ** 2.6) * (.35 + .95 * noise) - .06, 0, 1) * edge, "fire": np.clip(np.exp(-(r / .55) ** 2.2) * (.1 + 1.5 * noise) - .1, 0, 1) * edge,
        "square": ((np.abs(x) < .8) & (np.abs(y) < .8)).astype(float)}
    small = {}
    for k, im in out.items():
        im = np.clip(im, 0, 1).astype(np.float32)
        small[k] = [im] + [cv2.resize(im, (n >> i, n >> i), interpolation=cv2.INTER_AREA) for i in (1, 2, 3)]
    return small


PICTURES = _pictures()


def _looks(along=96, across=48):
    """what a band of a streak looks like (along x across): stand-ins for the Roblox pictures Ribbons.luau lays along it"""
    q = (np.arange(across) + .5) / across
    rng = np.random.default_rng(11)
    lines = sum(cv2.resize(rng.random((a, c)).astype(np.float32), (across, along), interpolation=cv2.INTER_CUBIC) * w for a, c, w in ((7, 34, .5), (4, 15, .3), (12, 48, .2)))
    lines = np.clip((lines - .5) * 3.4, 0, 1) ** 1.5 * np.clip(np.sin(np.pi * np.clip((q - .06) / .88, 0, 1)) * 2.2, 0, 1)
    cloud = cv2.resize(rng.random((4, 7)).astype(np.float32), (across, along), interpolation=cv2.INTER_CUBIC) * .5 + .75
    one = np.ones((along, 1))
    return {"soft": one * np.sin(np.pi * q) ** 1.5, "inner": one * (np.clip(q, 0, 1) ** 1.3 * np.clip((1 - q) * 9, 0, 1)), "solid": one * np.clip(np.minimum(q, 1 - q) * 16, 0, 1), "body": cloud * np.clip(np.sin(np.pi * q) * 1.5, 0, 1), "strands": lines}


LOOKS = _looks()
# how strong a look is next to its number for `bright` in the game (the pictures there are darker)
WEIGHT = {"strands": .16, "body": .45}


def _curve(keys, x):
    return np.interp(x, [k[0] for k in keys], [k[1] for k in keys])


def colour(role, theme):
    if not isinstance(role, str):
        return np.array(role, float)
    if role == "ground":
        return GROUND * .4 + np.array([236, 228, 214]) * .6
    if role == "hot":
        return np.array(theme["core"], float) * .45 + np.array(theme["main"], float) * .55
    if role == "mid" and "mid" not in theme:
        return np.array(theme["main"], float) * .55 + np.array(theme["deep"], float) * .45
    return np.array(theme.get(role) or theme["main"], float)


def _smooth(K, Y, at):
    """the line through the places Y at the knots K, as Ribbons.luau bends it"""
    i = np.clip(np.floor(at).astype(int), 0, len(K) - 2)
    f = (at - i)[:, None]
    Z = np.vstack([2 * Y[0] - Y[1], Y, 2 * Y[-1] - Y[-2]])
    a, b, c, d = (Z[i + k] for k in range(4))
    m, k = (c - a) / 2, (d - b) / 2
    return b * (2 * f ** 3 - 3 * f ** 2 + 1) + m * (f ** 3 - 2 * f ** 2 + f) + c * (3 * f ** 2 - 2 * f ** 3) + k * (f ** 3 - f ** 2)


def _rng(*key):
    return np.random.default_rng(zlib.crc32("|".join(map(str, key)).encode()))


def _basis(up):
    up = np.asarray(up, float) / max(1e-9, np.linalg.norm(up))
    side = np.cross(up, [0, 0, 1.0])
    if np.linalg.norm(side) < .05:
        side = np.cross(up, [1.0, 0, 0])
    side = side / np.linalg.norm(side)
    return side, up, np.cross(side, up)


# ------------------------------------------------------------------------------------------------ one layer of particles in the air
FIRE = np.array([1, .5, .22])                                                                   # Roblox's own fire picture is orange already, and see-through


class Puff:
    """a recipe layer that went off at t0, from a point along `up` (or along a weapon: `line`, a function time -> two points)"""

    def __init__(self, layer, theme, t0, at, up, s, key, line=None, seconds=None):
        g = _rng(*key)
        dur, rate = seconds or layer.get("dur") or 0, layer.get("rate") or 0
        n = int(round(rate * dur)) if rate and dur else layer.get("n") or 0
        self.layer, self.n = layer, n
        if not n:
            return
        e1, up, e2 = _basis(up)
        two = lambda k, d=(0, 0): g.uniform(*(sorted(layer.get(k) or d)), size=n)
        self.t0 = t0 + (layer.get("delay") or 0) + (np.sort(g.uniform(0, dur, n)) if rate and dur else np.zeros(n))
        self.life, self.speed = two("life"), two("speed") * s
        self.rot, self.spin = np.radians(two("rot")), np.radians(two("spin"))
        turn = g.uniform(0, 2 * np.pi, n)
        around = np.cos(turn)[:, None] * e1 + np.sin(turn)[:, None] * e2
        spread = layer.get("spread") or 0
        if spread >= 180:
            d = g.normal(size=(n, 3))
            d /= np.linalg.norm(d, axis=1, keepdims=True)
        else:
            tilt = np.radians(spread) * np.sqrt(g.uniform(0, 1, n))
            d = np.cos(tilt)[:, None] * up + np.sin(tilt)[:, None] * around
        self.at = np.tile(np.asarray(at, float), (n, 1))
        if line:
            for i, t in enumerate(self.t0):
                a, b = line(t)
                self.at[i] = a + (b - a) * g.uniform()
        elif layer.get("sphere"):
            d = g.normal(size=(n, 3))
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            self.at += d * layer["ring"]
        elif layer.get("ring"):
            self.at += around * layer["ring"] * np.sqrt(g.uniform(0, 1, n))[:, None]
            if layer.get("inward") != 1 and spread < 180:
                d = around
        elif layer.get("box"):
            b = np.array(layer["box"]) / 2
            self.at += (g.uniform(-1, 1, (n, 3)) * b) @ np.stack([e1, up, e2])
        self.dir, self.up, self.e = d, up, (e1, e2)
        self.s, self.theme = s, theme
        self.cols = np.stack([colour(c, theme) for c in layer["col"]])

    def sprites(self, t):
        """every particle alive at t: (place, half vector across, half vector along | None = in the picture's plane, colour, how solid)"""
        if not self.n:
            return
        L = self.layer
        age = t - self.t0
        x = age / self.life
        k = (L.get("drag") or 0) * LN2
        acc = np.array(L.get("acc") or (0, 0, 0), float)
        for i in np.nonzero((x >= 0) & (x < 1))[0]:
            a = age[i]
            g = (1 - math.exp(-k * a)) / k if k else a
            h = (a - g) / k if k else a * a / 2
            size = _curve(L["size"], x[i]) * self.s
            solid = 1 - _curve(L["fade"], x[i])
            if size < .02 or solid < .02:
                continue
            j = x[i] * (len(self.cols) - 1)
            c = self.cols[int(j)] + (self.cols[min(int(j) + 1, len(self.cols) - 1)] - self.cols[int(j)]) * (j % 1)
            v = self.dir[i] * self.speed[i] * math.exp(-k * a) + acc * g
            yield self.at[i] + self.dir[i] * self.speed[i] * g + acc * h, v, size, self.rot[i] + self.spin[i] * a, c, solid


# ------------------------------------------------------------------------------------------------ rocks
class Rocks:
    def __init__(self, layer, t0, at, up, s, key, floor):
        g = _rng(*key)
        self.layer, self.t0, self.floor, self.crater = layer, t0, floor, bool(layer.get("crater"))
        n = layer.get("chunks") or layer.get("crater")
        e1, up, e2 = _basis(up)
        turn = np.arange(n) * 2 * np.pi / n + g.uniform(-.25, .25, n)
        self.out = np.cos(turn)[:, None] * e1 + np.sin(turn)[:, None] * e2
        self.size = g.uniform(*layer["size"], n) * s
        self.axis = [np.linalg.qr(g.normal(size=(3, 3)))[0] for _ in range(n)]
        self.shade, self.late = g.uniform(.75, 1.15, n), g.uniform(0, .05, n)
        if self.crater:
            self.at = np.array([at[0], floor, at[2]]) + self.out * layer["radius"] * s * g.uniform(.9, 1.15, n)[:, None]
        else:
            u = layer["up"] * g.uniform(.7, 1.1, n)
            self.v = (self.out * (1 - u)[:, None] + (up * .5 + np.array([0, .5, 0])) * (u * 1.3)[:, None]) * (g.uniform(*layer["speed"], n) * math.sqrt(s))[:, None]
            self.at = np.asarray(at, float) + self.out * .3 * s
            self.axes, self.rate = g.normal(size=(n, 3)), g.uniform(-12, 12, n)

    def boxes(self, t):
        a = t - self.t0
        for i, size in enumerate(self.size):
            R = self.axis[i]
            if self.crater:
                b, total = a - self.late[i], .12 + self.layer["hold"] + .45
                if not 0 < b < total:
                    continue
                up, sink = min(1, b / .12), max(0, (b - .12 - self.layer["hold"]) / .45)
                yield self.at[i] + np.array([0, size * (.9 * (up - 1 - sink * sink) + .1), 0]), R, size, self.shade[i]
            elif 0 < a < self.layer["life"]:
                p = self.at[i] + self.v[i] * a - np.array([0, 98.1 * a * a, 0])
                if p[1] < self.floor + size / 2:
                    p[1] = self.floor + size / 2
                else:
                    R = cv2.Rodrigues(self.axes[i] / np.linalg.norm(self.axes[i]) * self.rate[i] * a)[0] @ R
                yield p, R, size * min(1, max(.05, (self.layer["life"] - a) / .25)), self.shade[i]


# ------------------------------------------------------------------------------------------------ a move's effects
class Effects:
    def __init__(self, clip, rig, events, info):
        self.clip, self.fps = clip, float(clip["fps"])
        self.rg, self.anim = C.checked_rig(clip, rig), C.sample(clip, rig)
        ri = info["rigs"][rig]
        self.rig, self.frames, self.loop = rig, float(ri["frames"]), bool(ri["loop"])
        self.length, self.floor, self.poses = self.frames / self.fps, -self.rg["rootHeight"], {}
        marks = {}
        for m in ri["markers"] + ri["extra"]:
            marks.setdefault(m["name"], []).append(m["frame"] / self.fps)
        self.puffs, self.rocks, self.trails, self.screen, self.shots, self.curves, self.info = [], [], [], [], [], {}, ri
        for e in events or []:
            e = dict(e, **(e.get(rig) or {}))
            name = e.get("effect")
            if e.get("element"):
                name = "%s_%s" % (name, e.get("theme"))
                if name not in recipes.EFFECTS:
                    continue
            for t0 in marks.get(e["marker"], []):
                until = min([x for x in marks.get(e.get("until"), []) if x >= t0] or [self.length if e.get("until") else t0 + float(e.get("duration") or .25)]) + float(e.get("tail") or 0)
                for turn in range(4) if self.loop else (0,):
                    a = t0 + turn * self.length
                    if self.loop and a < swing.WARM and not e.get("until"):
                        if e["kind"] != "aura":
                            continue                                                             # a loop that has just begun (Plays.luau)
                        a = swing.WARM
                    self._add(e, name, a, until + turn * self.length)

    # ---- where things are
    def pose(self, t):
        """part -> 4x4 at t seconds (a loop goes round, anything else stays in its last pose)"""
        f = t * self.fps
        f = f % self.frames if self.loop else min(max(f, 0), self.frames)
        k = round(f, 2)
        if k not in self.poses:
            W = AIR.in_view(self.clip, JC.pose(self.rg, self.anim, f / self.fps), f)
            for q in (self.rg.get("prop") or {}).get("parts", []):
                on = q.get("with", "Handle")
                if q["name"] not in W and on in W:
                    W[q["name"]] = W[on] @ JC.cf(q.get("cf", [0, 0, 0]))
            self.poses[k] = W
        return self.poses[k]

    def point(self, part, p, t):
        W = self.pose(t)
        M = W.get(PARTS[self.rig].get(part, part))
        M = np.eye(4) if M is None else M
        return M[:3, :3] @ np.asarray(p or (0, 0, 0), float) + M[:3, 3]

    def _add(self, e, name, t0, until):
        kind, theme = e["kind"], recipes.THEMES.get(e.get("theme") or "white", recipes.THEMES["white"])
        part, key = e.get("part") or "Root", (e["id"], e.get("theme"))
        up = np.asarray(e["dir"], float) if e.get("dir") else np.array([0, 1.0, 0])
        late = 0 if kind == "trail" else float(e.get("delay") or 0)
        t0, until = t0 + late, max(until, t0 + late + .02)
        if kind == "trail":
            sw = next((s for s in self._swings(e) if abs(s["from"] - t0 % self.length) < .02 or abs(s["from"] - t0) < .02), None)
            if not sw:
                return
            style = recipes.RIBBONS.get(e.get("style"), recipes.RIBBONS["tool"])
            K, B, T = np.arange(len(sw["t"]), dtype=float), np.array(sw["base"]), np.array(sw["tip"])
            line = lambda Y: lambda at: _smooth(K, Y, at)
            tr = dict(e, on=t0, bands=style["bands"], colours=theme, swing=sw, base=line(B), tip=line(T), px=1.0)
            self.trails.append(tr)
            self._bits(tr, style, theme, key)
        elif kind == "aura":
            line = lambda t: (self.point(part, e["base"], t), self.point(part, e["tip"], t))
            for i, L in enumerate(recipes.EFFECTS.get(name) or []):
                if L.get("tex"):
                    self.puffs.append(Puff(L, theme, t0, (0, 0, 0), up, 1, key + (i,), line, max(.05, until - t0)))
        elif kind in ("effect", "impact", "ground"):
            s = float(e.get("strength") or 1)
            at = self.point(part, e.get("point"), t0)
            if kind == "ground":
                at, up = np.array([at[0], self.floor + .08, at[2]]), np.array([0, 1.0, 0])
            for i, L in enumerate(recipes.EFFECTS.get(name or "SlashHit") or []):
                if L.get("tex") and not L.get("needs"):
                    self.puffs.append(Puff(L, theme, t0, at, up, s, key + (i,)))
                elif L.get("chunks") or L.get("crater"):
                    self.rocks.append(Rocks(L, t0, at, up, s, key + (i,), self.floor))
        elif kind in ("impact_frame", "flash", "shake"):
            self.screen.append(dict(e, at=t0))
        elif kind == "tracer":
            self.shots.append((t0, self.point(part, e.get("point"), t0), up / np.linalg.norm(up), float(e.get("length") or 60)))

    def _swings(self, e):
        if e["id"] not in self.curves:
            plain = {k: v for k, v in e.items() if k not in ("R6", "R15")}
            self.curves[e["id"]] = swing.swings(self.clip, self.rig, plain, self.info)
        return self.curves[e["id"]]

    def _bits(self, tr, style, theme, key):
        """what flies off the head of the streak"""
        sw = tr["swing"]
        T, P = np.array(sw["t"]), np.array(sw["tip"])
        way = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        rng = _rng("bits", *key)
        for i, L in enumerate(recipes.EFFECTS.get(style.get("bits") or "") or []):
            for j in range(int(way[-1] * L.get("per", 1) * .15), int(way[-1] * L.get("per", 1))):
                k = float(np.interp((j + rng.random()) / L.get("per", 1), way, np.arange(len(T))))
                b, p, q = tr["base"](np.array([k]))[0], tr["tip"](np.array([k]))[0], tr["tip"](np.array([k + .05]))[0]
                d, y = (q - p) / max(1e-9, np.linalg.norm(q - p)), (p - b) / max(1e-9, np.linalg.norm(p - b))
                self.puffs.append(Puff(dict(L, n=1), theme, tr["on"] + float(np.interp(k, np.arange(len(T)), T)), b + (p - b) * (.55 + .5 * rng.random()), d + y * .45, 1, key + ("bit", i, j)))

    # ---- drawing
    def draw(self, image, view, window, px, t, W):
        x0, x1, y0, y1 = window
        f, r, u = V4.camera(view)
        mid, cx = np.array([0, (y0 + y1) / 2, 0]), (x0 + x1) / 2
        im, body = image.astype(np.float32), np.ones(image.shape[:2], bool)
        code = image.astype(np.int32) @ np.array([65536, 256, 1])
        for a, b in [(V4.BG.astype(int), BG)] + list(TILES.items()):
            on = code == int(a[0]) * 65536 + int(a[1]) * 256 + int(a[2])
            im[on], body[on] = b, False
        boxes = [(M[:3, :3], M[:3, 3], np.asarray(size) / 2) for _, M, size, _ in V4.draw_list(self.rg, W)]
        turns, mids, halves = (np.array([b[i] for b in boxes]) for i in range(3))
        ways = np.einsum("i,bij->bj", -f, turns)
        ways = np.where(np.abs(ways) < 1e-9, 1e-9, ways)
        flat = lambda v: np.array([(v @ r) * px, -(v @ u) * px])

        def to(p):
            q = np.atleast_2d(p) - mid
            return np.stack([(q @ r - x0 + cx) * px, (y1 - mid[1] - q @ u) * px], -1)

        def seen(p, z=0.0):
            """not behind the body or the tool (z: studs toward the camera it is drawn, like Roblox's ZOffset)"""
            p = np.atleast_2d(p)
            ok = np.ones(len(p), bool)
            for s in range(0, len(p), 4000):                                                     # points x boxes x axes at once
                o = np.einsum("pbi,bij->pbj", p[s:s + 4000, None] - mids, turns)
                a, b = (-halves - o) / ways, (halves - o) / ways
                near, far = np.minimum(a, b).max(2), np.maximum(a, b).min(2)
                zz = z if np.ndim(z) == 0 else z[s:s + 4000, None]
                ok[s:s + 4000] = ~((near <= far) & (far > zz + .05)).any(1)
            return ok

        rocks = [b for rk in self.rocks for b in rk.boxes(t)]
        for (p, R, size, shade), ok in zip(rocks, seen(np.array([b[0] for b in rocks])) if rocks else ()):
            if ok:
                _cube(im, to, p, R, size, GROUND * 1.25 * shade, f)
        for tr in self.trails:
            tr["px"] = px
            self._streak(im, tr, t, to, seen)
        flying = [(puff, list(puff.sprites(t))) for puff in sorted(self.puffs, key=lambda q: q.layer.get("z") or 0)]
        flying = [(puff, got) for puff, got in flying if got]
        clear = iter(seen(np.array([g[0] for _, got in flying for g in got]), np.array([puff.layer.get("z") or 0 for puff, got in flying for _ in got])) if flying else ())
        for puff, got in flying:
            L = puff.layer
            tex, face, q = PICTURES.get(L["tex"], PICTURES["glow"]), L.get("face"), L.get("squash") or 0
            for p, v, size, rot, c, solid in got:
                if not next(clear) and face != "flat":
                    continue
                w, h = size / 2 / (1 + abs(q)), size / 2 * (1 + .6 * abs(q))
                if q < 0:
                    w, h = h, w
                if face == "flat":
                    a, b = flat(puff.e[0] * size / 2), flat(puff.e[1] * size / 2)
                elif face == "along":
                    d = flat(v)
                    n = np.linalg.norm(d)
                    d = d / n if n > 1e-6 else np.array([0, -1.0])
                    a, b = np.array([-d[1], d[0]]) * w * px, d * max(w, h * min(1, n / max(1e-6, np.linalg.norm(v) * px) + .1)) * px
                else:
                    a, b = np.array([math.cos(rot), math.sin(rot)]) * w * px, np.array([-math.sin(rot), math.cos(rot)]) * h * px
                _stamp(im, tex, to(p)[0], a, b, c * (FIRE if L["tex"] == "fire" else .72 if L.get("lit") else 1), solid * (.42 if L["tex"] == "fire" else 1), L.get("add", 1), L.get("bright") or 1)
        for t0, p, d, far in self.shots:                                                         # Screen.tracer: core, glow, and the smoke that stays
            way = far * (t - t0 + .008) / .1
            head, back = min(way, far), min(max(way - 16, 0), far)
            for i, (a, wide, c, k) in enumerate(((0, .4, (225, 225, 230), .3 * max(0, 1 - max(0, t - t0 - .1) / .45)), (back, .7, (255, 170, 60), .8), (back, .12, (255, 250, 215), 1.0))):
                if t < t0 or k <= 0 or head - a < .1:
                    continue
                line = np.zeros(im.shape[:2], np.float32)
                q = [tuple(int(v) for v in np.clip(to(p + d * x)[0], -9999, 9999)) for x in (a, head)]
                cv2.line(line, q[0], q[1], k, max(1, int(round(wide * px * .6))), cv2.LINE_AA)
                if i < 2:
                    line = cv2.GaussianBlur(line, (0, 0), max(.6, wide * px * .22))
                _blend(im, line, np.array(c, float), 1 if i else .3, 1.6 if i else 1)
        return self._screen(im, body, t, px)

    def _screen(self, im, body, t, px):
        """what the whole screen does: a white moment with a dark silhouette, the body that flashes, the shake"""
        for e in self.screen:
            a, s = t - e["at"], float(e.get("strength") or 1)
            if a < 0 or a > float(e.get("duration") or .1):
                continue
            if e["kind"] == "impact_frame":
                k = .62 * min(1, s)
                im = im * (1 - k) + 225 * k
                im[body] = im[body] * .25 + 14
            elif e["kind"] == "flash":
                im[body] = im[body] * (1 - .8 * s) + 255 * .8 * s
            else:
                k = s * math.exp(-a / float(e.get("decay") or .09)) * .07 * px
                M = np.float32([[1, 0, k * math.sin(a * 113)], [0, 1, k * math.cos(a * 97)]])
                im = cv2.warpAffine(im, M, (im.shape[1], im.shape[0]), borderMode=cv2.BORDER_REPLICATE)
        return np.clip(im, 0, 255).astype(np.uint8)

    def over(self):
        """seconds after the start when the last of it is gone (rocks that lie there do not count)"""
        ends = [float(q.t0.max() + q.life.max()) for q in self.puffs if q.n] + [x[0] + .55 for x in self.shots] + [tr["on"] + tr["swing"]["t"][-1] + .5 * float(tr.get("lifetime") or 1) for tr in self.trails]
        return max(ends or [0])

    def reach(self):
        """how far the streaks go from the middle, as the pictures see it: (sideways, up) in studs"""
        P = np.array([np.add(b, np.multiply(np.subtract(p, b), 1.3)) for tr in self.trails for b, p in zip(tr["swing"]["base"], tr["swing"]["tip"])] or [(0, 0, 0)])
        return max(float(np.abs(P @ V4.camera(v)[1]).max()) for v in ("3/4", "side")), float(P[:, 1].max())

    def _streak(self, im, tr, t, to, seen, n=56, cells=26, big=2):
        """the streak as Ribbons.luau draws it: every band between its tail and its head, along the smooth curve of the swing"""
        sw, life, K = tr["swing"], float(tr.get("lifetime") or 1), len(tr["swing"]["t"])
        T, knots = np.asarray(sw["t"]), np.arange(K, dtype=float)
        now = t - tr["on"]
        if now < T[0] or now > T[-1] + 1.2 * life:
            return
        show, inner = min(1, .2 + .8 * (now - T[0]) / RAMP), {}
        for band in tr["bands"]:
            clock = now - band.get("lag", 0)
            first, last = band.get("a", 0) * (K - 1), band.get("b", 1) * (K - 1)
            head, far = min(float(np.interp(clock, T, knots)), last), last - first
            if head - first < .12 or clock < T[0]:
                continue
            at = np.linspace(first, head, n)
            age = np.clip((clock - np.interp(at, knots, T)) / (band["life"] * life), 0, 1)
            rise = lambda x: np.sin(np.clip(x, 0, 1) * np.pi / 2)
            taper = rise((at - first) / far / band.get("tail", .45)) * rise((head - at) / far / band.get("nose", .2))
            full = taper * (1 - band.get("thin", 1) * age ** 1.3)
            solid = (1 - band["fade"]) * (1 - age) ** band.get("curve", 1.2) * show * np.minimum(1, taper * 1.6)
            B, E = tr["base"](at), tr["tip"](at)
            q = np.linspace(0, 1, cells + 1)
            if band.get("wide"):
                C_ = B + (E - B) * (band.get("mid", .5) + band.get("grow", 0) * (1 - (1 - age) ** 2))[:, None]
                D = np.gradient(C_, axis=0)
                side = np.cross(D, E - B)
                C_ = C_ + side / np.maximum(1e-6, np.linalg.norm(side, axis=1))[:, None] * band.get("off", 0)
                xy = to(C_)
                d = np.gradient(xy, axis=0)
                d = np.stack([-d[:, 1], d[:, 0]], 1) / np.maximum(1e-6, np.linalg.norm(d, axis=1))[:, None]
                xy = xy[:, None] + d[:, None] * ((q - .5)[None, :, None] * (band["wide"] * full * tr["px"])[:, None, None])
                P = np.repeat(C_[:, None], cells + 1, 1)
            else:
                out = band.get("grow", 0) * (1 - (1 - age) ** 2)
                gone, about = (band["to"] - band["from"]) * (1 - full), band.get("about", 1)
                hi = band["to"] + out - gone * (1 - about)
                lo = band["from"] + out + gone * about
                if band.get("on") in inner:  # right on that band, a little over both sides
                    lo, hi = (np.interp(at, inner[band["on"]][0], x) + k * band["more"] * taper for x, k in zip(inner[band["on"]][1:], (-1, 1)))
                if band.get("under") in inner:  # it ends where that band begins
                    hi = np.maximum(np.minimum(hi, np.interp(at, *inner[band["under"]][:2])), lo)
                inner[band["name"]] = at, lo, hi
                P = B[:, None] + (E - B)[:, None] * (lo[:, None] + (hi - lo)[:, None] * q)[..., None]
                xy = to(P.reshape(-1, 3)).reshape(n, cells + 1, 2)
            if age.min() >= 1:
                continue
            c0, c1 = np.floor(xy.reshape(-1, 2).min(0)) - 2, np.ceil(xy.reshape(-1, 2).max(0)) + 3
            c0, c1 = np.maximum(c0, 0).astype(int), np.minimum(c1, [im.shape[1], im.shape[0]]).astype(int)
            if (c1 <= c0).any():
                continue
            look = LOOKS[band.get("look", "soft")]
            m = (q[1:] + q[:-1]) / 2
            row = ((at[1:] + at[:-1]) / 2 / (K - 1) * .8 + band.get("v", 0) + band.get("drift", 0) * age[1:]) % 1 * (look.shape[0] - 1)
            tex = look[row.astype(int)][:, (m * look.shape[1]).astype(int)]
            ok = seen(((P[1:, 1:] + P[:-1, :-1]) / 2)[:, ::3].reshape(-1, 3), .15).reshape(n - 1, -1).repeat(3, 1)[:, :cells]
            a = np.minimum((solid[1:] + solid[:-1]) / 2, 1)[:, None] * tex * ok
            mask = np.zeros(((c1[1] - c0[1]) * big, (c1[0] - c0[0]) * big), np.float32)
            Q = np.round((xy - c0) * big).astype(np.int32)
            for i, j in zip(*np.nonzero(a > .015)):
                cv2.fillConvexPoly(mask, np.array([Q[i, j], Q[i, j + 1], Q[i + 1, j + 1], Q[i + 1, j]]), float(a[i, j]))
            mask = cv2.GaussianBlur(cv2.resize(mask, (c1[0] - c0[0], c1[1] - c0[1]), interpolation=cv2.INTER_AREA), (3, 3), 0)
            _blend(im[c0[1]:c1[1], c0[0]:c1[0]], mask, colour(band["col"], tr["colours"]), band.get("add", 1), (band.get("bright") or 1) * WEIGHT.get(band.get("look"), 1))


def _blend(part, mask, c, add, bright):
    m = mask[..., None]
    part[:] = part * (1 - np.minimum(m, 1) * (1 - add)) + m * np.asarray(c, np.float32) * min(bright, 1.7) * (.35 + .65 * add if bright > 1 else 1)
    np.minimum(part, 400, out=part)                                                             # light on light stays white, and does not eat what comes after


def _stamp(im, pics, at, a, b, c, solid, add, bright):
    """a picture onto the image: its middle at `at`, a and b = its half width and half height as vectors of pixels"""
    for v in (a, b):
        n = np.linalg.norm(v)
        if n < .7:
            v *= .7 / max(n, 1e-6)
    ext = np.abs(a) + np.abs(b)
    lo, hi = np.maximum(np.floor(at - ext), 0).astype(int), np.minimum(np.ceil(at + ext) + 1, [im.shape[1], im.shape[0]]).astype(int)
    if (hi <= lo).any() or ext.max() > 4000 or abs(a[0] * b[1] - a[1] * b[0]) < 1e-3:
        return
    size = max(np.linalg.norm(a), np.linalg.norm(b))
    tex = pics[0 if size > 40 else 1 if size > 20 else 2 if size > 9 else 3]
    k = tex.shape[0] / 2
    M = np.float32([[a[0] / k, b[0] / k, at[0] - lo[0] - a[0] - b[0]], [a[1] / k, b[1] / k, at[1] - lo[1] - a[1] - b[1]]])
    mask = cv2.warpAffine(tex, M, (int(hi[0] - lo[0]), int(hi[1] - lo[1])), flags=cv2.INTER_LINEAR)
    _blend(im[lo[1]:hi[1], lo[0]:hi[0]], mask * float(solid), c, add, bright)


CORNERS = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
SIDES = [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)]
LIGHT = np.array([-.35, .85, -.4])


def _cube(im, to, p, R, size, c, f):
    P = CORNERS * size / 2 * np.array([1, .75, .9]) @ R.T
    xy = to(P + p)
    for s in SIDES:
        n = P[list(s)].mean(0)
        n = n / max(1e-9, np.linalg.norm(n))
        if n @ f < 0:
            cv2.fillConvexPoly(im, np.round(xy[list(s)] * 8).astype(np.int32), [float(v) for v in c * (.45 + .6 * max(0, n @ LIGHT))], cv2.LINE_AA, 3)
