"""Key-pose kit: pose a Roblox character the way an animator thinks, then solve it for R6 AND R15.

A pose description (all optional; degrees, studs, HumanoidRootPart axes: x right, y up, z back, the character faces -z):

    {"hips":  [x, y, z],            hip-centre offset from rest (y < 0 crouches)
     "body":  [turn, lean, side],   pelvis: turn + = to the right, lean + = forward, side + = toward the left shoulder
     "chest": [turn, lean, side],   on top of the body (R15 waist; R6 adds it to its one-piece torso)
     "head":  [turn, nod, tilt],    on top of the chest; nod + = down, tilt + = toward the left shoulder
     "arms":  {"R": {"dir": [az, el], "front": [az, el], "ext": 0.95, "roll": 0, "space": "world", "elbow": [az, el],
                     "wrist": [up, side]}, "L": {...}},
     "feet":  {"L": {"at": [x, z], "y": 0, "yaw": 0, "pitch": 0, "on": "flat"}, "R": {...}},
     "free_root": "y" | "yz" | ""}  (R6: let the hips rise / move so rigid legs reach the feet)

Arms: "dir" is where the arm points from the shoulder (az = degrees round from straight ahead toward the arm's own side, el =
degrees above level); "front" is where the knuckles / the blade point (the shaft leaves the fist on the thumb side). With "space":
"chest" dir, front and elbow are taken in the chest's axes. R6 arms are rigid: the arm box points along dir. R15 arms reach the hand to
shoulder + dir * reach * ext with two-bone IK (elbow toward "elbow", default down and back) and turn the wrist to "front".
"straight_wrist": true keeps the shaft along "front" but turns the fist along the forearm (the least wrist bend; the blade
follows the forearm). "hold": true puts the other hand on the held prop's shaft (a two-handed grip, at the prop's tool.second_hand point, or "hold": d
studs from the grip toward the butt); its dir and front are ignored, and the animator keeps it on the shaft on every frame.
Feet: "at" is the sole centre on the floor ([x, z] in root axes, rest = [-0.5, 0] / [0.5, 0]); "y" lifts it; "on": flat, heel,
toe, ball (then "at" is where that point goes); "yaw" + = turned right, "pitch" + = toe up, "roll" + = the right edge up. A spin turns on
the ball: "on": "ball" with a few degrees of pitch (heel up) and roll, so only that corner touches. R15 legs use two-bone IK (knee toward the toes); R6 legs are rigid, so the root height (and with "yz" its depth) is
solved so both feet reach.

solve(desc, rig, prop) -> {part: 4x4 Transform}: what a KeyframeSequence pose holds (only the root moves).
"""
import math

import numpy as np
from scipy.optimize import least_squares

from ..core import rigs as RG
import joint_check as JC  # noqa: E402

ROOT = RG.ROOT_PART
HIP_CENTRE = np.array([0.0, -1.0, 0.0])            # in root axes, both rigs at rest
SOLE = {"R6": 1.0, "R15": 0.15}                      # half height of the part whose bottom is the sole


def contact(on, side):
    """the point of the sole a foot's "on" names, (x, z) in the foot's own axes from the sole's centre: flat (the centre), heel, toe
    (the middle of the back and front edges), ball (the inner front corner: the pivot of a spin), corner (the outer back one: what a straight
    leg reached far out in front stands on) or inner (the inner back one: a straight leg set wide, that turns under the body)"""
    o = -0.5 if side == "L" else 0.5
    return {"corner": (o, 0.5), "inner": (-o, 0.5), "flat": (0.0, 0.0), "heel": (0.0, 0.5), "toe": (0.0, -0.5), "ball": (0.5 if side == "L" else -0.5, -0.5)}[on]


# ------------------------------------------------------------------------------------------------ directions and rotations
def softmin(v, k=0.008):
    """a smooth minimum (within k*log(n) of the true one): the lowest sole corner without a kink when another takes over"""
    v = np.asarray(v, float)
    m = v.min()
    return m - k * math.log(np.exp(-(v - m) / k).sum())


SOLE_CORNERS = np.array([[x, -1.0, z, 1.0] for x in (-0.5, 0.5) for z in (-0.5, 0.5)]).T   # R6 leg sole, leg space

def unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def dirv(az, el, side=1.0):
    """az degrees round from forward toward `side` (+1 right, -1 left), el degrees above level -> a unit vector"""
    a, e = math.radians(az), math.radians(el)
    return np.array([side * math.sin(a) * math.cos(e), math.sin(e), -math.cos(a) * math.cos(e)])


def frame(y, z):
    """rotation with columns x, y, z: y exactly, z made square to it"""
    y = unit(y)
    z = np.asarray(z, float)
    z = z - y * (z @ y)
    if np.linalg.norm(z) < 1e-6:
        z = np.array([0.0, 0, -1]) if abs(y[2]) < 0.9 else np.array([0.0, 1, 0])
        z = z - y * (z @ y)
    z = unit(z)
    return np.stack([np.cross(y, z), y, z], 1)


def aim(down, front):
    """a limb's world rotation with its -Y along `down` and its -Z toward `front`"""
    return frame(-np.asarray(down, float), -np.asarray(front, float))


def turn_lean_side(turn=0.0, lean=0.0, side=0.0):
    return RG.Ry(-turn) @ RG.Rx(-lean) @ RG.Rz(side)


def natural_front(d, side, roll=0.0):
    """the knuckle direction an arm has when raised along d with no twist (as a straight raise forward turns it)"""
    up = np.array([0.0, 1, 0])
    fwd = np.array([0.0, 0, -1])
    # rotate the rest front (forward) by the swing that takes straight down to d
    down = np.array([0.0, -1, 0])
    axis = np.cross(down, d)
    s = np.linalg.norm(axis)
    if s < 1e-8:
        f = fwd if d @ down > 0 else -fwd
    else:
        ang = math.atan2(s, float(down @ d))
        f = RG.rv(axis / s * ang) @ fwd
    if roll:
        f = RG.rv(unit(d) * math.radians(roll)) @ f
    return f - unit(d) * (f @ unit(d))


# ------------------------------------------------------------------------------------------------ the solver
class Poser:
    def __init__(self, rig, prop=None):
        self.rig = rig
        self.rg = RG.rig_dict(rig, prop)
        self.J = {j["part1"]: j for j in self.rg["joints"] if j.get("c0") is not None}
        self.order = self._order()
        f = RG.rig_file(rig)
        self.sizes = {p["name"]: np.asarray(p["size"], float) for p in f["parts"]}
        self.side_parts = {"R6": {"R": {"arm": ["Right Arm"], "leg": ["Right Leg"]}, "L": {"arm": ["Left Arm"], "leg": ["Left Leg"]}},
                           "R15": {"R": {"arm": ["RightUpperArm", "RightLowerArm", "RightHand"], "leg": ["RightUpperLeg", "RightLowerLeg", "RightFoot"]},
                                   "L": {"arm": ["LeftUpperArm", "LeftLowerArm", "LeftHand"], "leg": ["LeftUpperLeg", "LeftLowerLeg", "LeftFoot"]}}}[rig]
        self.torso = RG.ROOT_BONE[rig]
        self.chest_part = RG.TORSO[rig]

    def _order(self):
        done, out = {ROOT}, []
        todo = list(self.J.values())
        while todo:
            rest = []
            for j in todo:
                if j["part0"] in done:
                    out.append(j)
                    done.add(j["part1"])
                else:
                    rest.append(j)
            if len(rest) == len(todo):
                break
            todo = rest
        return out

    # world <-> joint transforms ------------------------------------------------------------------
    def transforms(self, world_R, root_pos):
        """desired world rotations per part (+ the root part's position) -> joint Transforms and the world matrices"""
        W = {ROOT: np.eye(4)}
        T = {}
        for j in self.order:
            c0, c1 = JC.cf(j["c0"]), JC.cf(j["c1"])
            P = W[j["part0"]] @ c0
            R = world_R.get(j["part1"])
            if R is None:
                R = P[:3, :3] @ c1[:3, :3].T            # rest: the joint's own rest turn
            Tj = np.eye(4)
            Tj[:3, :3] = P[:3, :3].T @ R @ c1[:3, :3]
            if j["part1"] == self.torso:
                # the root part's centre where root_pos puts it: Part1 = P * T * C1^-1
                want = np.eye(4)
                want[:3, :3] = R
                want[:3, 3] = root_pos
                Tfull = np.linalg.inv(P) @ want @ c1
                Tj[:3, 3] = Tfull[:3, 3]
            T[j["part1"]] = Tj
            W[j["part1"]] = P @ Tj @ np.linalg.inv(c1)
        return T, W

    def joint_point(self, W, part):
        """where the joint that moves `part` sits (world)"""
        j = self.J[part]
        return (W[j["part0"]] @ JC.cf(j["c0"]))[:3, 3]

    # body ----------------------------------------------------------------------------------------
    def body(self, d):
        hips = np.asarray(d.get("hips", [0, 0, 0]), float)
        Rb = turn_lean_side(*d.get("body", [0, 0, 0]))
        Rc = turn_lean_side(*d.get("chest", [0, 0, 0]))
        Rh = turn_lean_side(*d.get("head", [0, 0, 0]))
        hip_c = HIP_CENTRE + hips
        if self.rig == "R6":
            Rt = Rb @ Rc
            root_pos = hip_c - Rt @ np.array([0.0, -1.0, 0.0])
            world = {"Torso": Rt, "Head": Rt @ Rh}
            chest = Rt
        else:
            root_pos = hip_c - Rb @ np.array([0.0, -0.2, 0.0])
            world = {"LowerTorso": Rb, "UpperTorso": Rb @ Rc, "Head": Rb @ Rc @ Rh}
            chest = Rb @ Rc
        return world, root_pos, chest

    # arms ----------------------------------------------------------------------------------------
    def arm_world(self, side, a, chest, W):
        """world rotations of one arm's parts"""
        sg = 1.0 if side == "R" else -1.0
        space = chest if a.get("space") == "chest" else np.eye(3)
        d = space @ dirv(*a.get("dir", [0, -90]), side=sg)
        # an arm's untwisted facing is taken in the same axes as dir: with "space": "chest" it turns with the chest (the world's
        # forward would twist the arm box against a turned chest and push its inner corner into the torso)
        if "front" in a:
            f = space @ dirv(*a["front"], side=sg)
            f = f - unit(d) * (f @ unit(d))
            if np.linalg.norm(f) < 1e-3:
                f = space @ natural_front(space.T @ d, sg, a.get("roll", 0.0))
        else:
            f = space @ natural_front(space.T @ d, sg, a.get("roll", 0.0))
        if a.get("roll") and "front" in a:
            f = RG.rv(unit(d) * math.radians(a["roll"])) @ f
        parts = self.side_parts[side]["arm"]
        if self.rig == "R6":
            return {parts[0]: aim(d, f)}
        up_, lo_, hand_ = parts
        S = self.joint_point(W, up_)
        reach = self._reach(up_, lo_, hand_)
        # the arm hangs half a stud outside its shoulder joint: aim that centre line, not the joint, along dir
        # with straight_wrist the hand's roll (the shaft's direction) is the wrist's job: the half-stud offset stays on the arm's
        # own outer side, else a shaft pointing sideways rolls the target (and the upper arm) into the torso
        fo = space @ natural_front(space.T @ d, sg, 0.0) if a.get("straight_wrist") else f
        target = S + aim(d, fo) @ np.array([sg * 0.5, -reach * float(a.get("ext", 0.97)), 0.0])
        if "elbow" in a:
            pole = space @ dirv(*a["elbow"], side=sg)       # in the same axes as dir (the chest's with "space": "chest")
        elif "front" in a:        # a held blade or tool: the forearm bends toward where it points, so the wrist stays straight
            pole = unit(-f) if np.linalg.norm(f) > 1e-6 else unit(np.array([sg * 0.05, -0.5, 0.86]))
        else:
            pole = unit(np.array([sg * 0.05, -0.5, 0.86]))
        Rhand = aim(d, f)
        if "wrist" in a:
            Rhand = RG.rv(unit(np.cross(d, f)) * math.radians(a["wrist"][0])) @ Rhand
        elif "front" not in a:      # a free hand follows its forearm (a straight wrist), however much the elbow bends
            Rhand = None
        out = self._two_bone(W, parts, target, pole, Rhand, hinge=+1.0)
        if a.get("straight_wrist") and "front" in a and Rhand is not None:     # the shaft exactly along front, the fist along the forearm
            out = self._straighten(W, parts, target, pole, out, -unit(f))
        return out

    def hold_point(self, W, a=None):
        """the held prop's shaft in world: (preferred second-hand point, unit shaft direction toward the head) or None"""
        tool = (self.rg.get("prop") or {}).get("tool") or {}
        part = tool.get("part", "Handle")
        if part not in W:
            return None
        H = W[part]
        s = unit(H[:3, :3] @ np.asarray(tool.get("line") or tool.get("shaft", [0.0, 0.0, -1.0]), float))
        pref = np.asarray(tool.get("second_hand", [0.0, 0.0, 1.0]), float)
        if a is not None and not isinstance(a.get("hold"), bool) and a.get("hold") is not None:
            pref = np.array([0.0, 0.0, float(a["hold"])])        # studs from the grip toward the butt
        return (H @ np.r_[pref, 1.0])[:3], s

    def hold_arm(self, side, a, chest, W):
        """a two-handed grip: this hand's grip point on the held prop's shaft line, as near the prop's second-hand point as the
        arm reaches, the fist round the shaft (its -Z along the shaft toward the head). R6 arms are rigid: the hand slides along
        the shaft to the point one arm's length from the shoulder. Solve the hand holding the prop first."""
        hp = self.hold_point(W, a)
        if hp is None:
            return self.arm_world(side, a, chest, W)
        P0, s = hp
        sg = 1.0 if side == "R" else -1.0
        parts = self.side_parts[side]["arm"]
        J = self.joint_point(W, parts[0])
        if self.rig == "R6":
            g = np.array([0.0, -1.0, 0.0]) - JC.cf(self.J[parts[0]]["c1"])[:3, 3]     # shoulder joint -> grip, arm axes
            up = unit(np.cross(s, np.cross(J - P0, s))) if np.linalg.norm(np.cross(J - P0, s)) > 1e-6 else np.array([0.0, 1, 0])

            def res(x):
                R = RG.rv(x[:3])
                e = J + R @ g - (P0 + x[3] * s)
                return np.concatenate([10.0 * e, 2.0 * (R @ np.array([0.0, 0, -1]) - s), [0.3 * x[3]]])
            x0 = np.r_[RG.rotvec(aim(unit(P0 - J), s)), 0.0]
            sol = least_squares(res, x0, xtol=1e-10, ftol=1e-10, max_nfev=2000)
            R = RG.rv(sol.x[:3])
            self.last_hold = float(np.linalg.norm(J + R @ g - (P0 + sol.x[3] * s)))
            return {parts[0]: R}
        up_, lo_, hand_ = parts
        reach = self._reach(up_, lo_, hand_)
        t = 0.0
        if np.linalg.norm(P0 - J) > reach:          # out of reach: slide along the shaft toward the shoulder
            v = P0 - J
            b, c = v @ s, v @ v - reach * reach
            disc = b * b - c
            t = -b + math.copysign(math.sqrt(disc), b) if disc >= 0 else -b      # the reachable point nearest P0, else the closest
        target = P0 + t * s
        z = -s
        y = unit(J - target)
        y = unit(y - z * (y @ z))
        R_end = np.stack([np.cross(y, z), y, z], 1)
        space = chest if a.get("space") == "chest" else np.eye(3)
        pole = space @ dirv(*a["elbow"], side=sg) if "elbow" in a else unit(np.array([sg * 0.3, -0.6, 0.74]))
        out = self._two_bone(W, parts, target, pole, R_end, hinge=+1.0, w_rot=1.0)
        out = self._straighten(W, parts, target, pole, out, z, flip=True)
        self.last_hold = self.last_err
        return out

    def _straighten(self, W, parts, target, pole, out, z, flip=False):
        """solve again with the fist's Y along the forearm (made square to the shaft axis z): the least wrist bend that keeps the
        shaft through the fist, so the bend left is the hand tilting along the shaft (updown, 70 allowed), not sideways (30).
        flip: a second hand may hold the shaft either way round (thumb toward the head or the butt): the one less twisted."""
        Rl = out[parts[1]]
        yf = Rl @ np.array([0.0, 1.0, 0.0])
        y2 = yf - z * (yf @ z)
        if np.linalg.norm(y2) < 1e-6:
            return out
        y2 = unit(y2)
        cands = [z, -z] if flip else [z]
        R_end = max((np.stack([np.cross(y2, zz), y2, zz], 1) for zz in cands), key=lambda R: float(np.trace(Rl.T @ R)))
        return self._two_bone(W, parts, target, pole, R_end, hinge=+1.0, w_rot=1.0)

    def _reach(self, up_, lo_, end_):
        """straight-limb length from the top joint to the end part's grip / sole point"""
        e = JC.cf(self.J[lo_]["c0"])[:3, 3] - JC.cf(self.J[up_]["c1"])[:3, 3]
        e = e * [0.0, 1.0, 1.0]           # an arm hangs half a stud beside its joint: that is in the target already, not in its length
        w = JC.cf(self.J[end_]["c0"])[:3, 3] - JC.cf(self.J[lo_]["c1"])[:3, 3]
        g = np.array([0.0, -0.15, 0.0]) - JC.cf(self.J[end_]["c1"])[:3, 3]
        return float(np.linalg.norm(e) + np.linalg.norm(w) + np.linalg.norm(g))

    def _two_bone(self, W, parts, target, pole, R_end, hinge=+1.0, end_point=(0.0, -0.15, 0.0), w_rot=0.6):
        """R15 upper / lower / end: the end point to target, the middle joint a hinge about X (hinge +1: the lower part swings to -Z,
        an elbow; -1: to +Z, a knee), the hinge facing pole, the end part turned toward R_end. Returns world rotations."""
        up_, lo_, en_ = parts
        jU, jL, jE = self.J[up_], self.J[lo_], self.J[en_]
        Pw = W[jU["part0"]] @ JC.cf(jU["c0"])
        c1U, c0L, c1L, c0E, c1E = (JC.cf(jU["c1"]), JC.cf(jL["c0"]), JC.cf(jL["c1"]), JC.cf(jE["c0"]), JC.cf(jE["c1"]))
        ep = np.array([*end_point, 1.0])

        def chain(x):
            Ru = RG.rv(x[0:3])
            TU = np.eye(4)
            TU[:3, :3] = Pw[:3, :3].T @ Ru @ c1U[:3, :3]
            WU = Pw @ TU @ np.linalg.inv(c1U)
            TL = np.eye(4)
            TL[:3, :3] = RG.Rx(hinge * math.degrees(x[3]))
            WL = WU @ c0L @ TL @ np.linalg.inv(c1L)
            Re = RG.rv(x[4:7])
            TE = np.eye(4)
            TE[:3, :3] = Re
            WE = WL @ c0E @ TE @ np.linalg.inv(c1E)
            return WU, WL, WE

        def res(x):
            WU, WL, WE = chain(x)
            e = (WE @ ep)[:3]
            r = [12.0 * (e - target)]
            hz = WU[:3, :3] @ np.array([0.0, 0, hinge])      # where the elbow tip / knee cap points
            r.append(0.4 * (hz - unit(pole)))
            if R_end is not None:     # the whole matrix: an axis-angle residual is zero for a hand turned 180 degrees round
                r.append(w_rot * 1.41 * (WE[:3, :3] - R_end).ravel())
            r.append((3.0 if R_end is None else 0.15) * x[4:7])     # no hand target: the wrist stays straight
            return np.concatenate(r)

        # start: the upper part aimed at the target, a small bend
        d0 = unit(target - Pw[:3, 3])
        R0 = aim(d0, pole if hinge < 0 else -pole)
        x0 = np.r_[RG.rotvec(R0), 0.3, 0, 0, 0]
        lo_b = [-np.inf] * 3 + [0.0] + [-np.inf] * 3
        hi_b = [np.inf] * 3 + [math.radians(150)] + [np.inf] * 3
        s = least_squares(res, x0, bounds=(lo_b, hi_b), xtol=1e-9, ftol=1e-9, max_nfev=3000)
        WU, WL, WE = chain(s.x)
        self.last_err = float(np.linalg.norm((WE @ ep)[:3] - target))
        return {up_: WU[:3, :3], lo_: WL[:3, :3], en_: WE[:3, :3]}

    # legs ----------------------------------------------------------------------------------------
    def foot_target(self, side, f):
        rest_x = -0.5 if side == "L" else 0.5
        at = f.get("at", [rest_x, 0.0])
        return np.array([at[0], RG.FLOOR + float(f.get("y", 0.0)), at[1]])

    def foot_world(self, f):
        return RG.Ry(-float(f.get("yaw", 0.0))) @ RG.Rx(float(f.get("pitch", 0.0))) @ RG.Rz(float(f.get("roll", 0.0)))

    def legs_r15(self, feet, world, W):
        out = {}
        for side, f in feet.items():
            parts = self.side_parts[side]["leg"]
            Rf = self.foot_world(f)
            on = f.get("on", "flat")
            cx, cz = contact(on, side)
            pt = (cx, -0.15, cz)
            target = self.foot_target(side, f)
            knee_pole = Rf @ np.array([0.0, 0.2, -1.0])
            out.update(self._two_bone(W, parts, target, knee_pole, Rf, hinge=-1.0, end_point=pt, w_rot=2.0))
        return out

    def legs_r6(self, d, world, root_pos):
        """rigid legs: each sole point to its target, the sole level; the root may move (free_root) so both reach"""
        feet = {s: f for s, f in (d.get("feet") or {}).items() if not f.get("free")}
        free = d.get("free_root", "y")
        names = {"L": "Left Leg", "R": "Right Leg"}
        sides = list(feet)
        nfree = len(free)

        def build(x):
            rp = root_pos.copy()
            for i, ax in enumerate(free):
                rp["xyz".index(ax)] += x[i]
            wr = dict(world)
            for k, s in enumerate(sides):
                wr[names[s]] = RG.rv(x[nfree + 3 * k: nfree + 3 * k + 3])
            return wr, rp

        def res(x):
            wr, rp = build(x)
            _, W = self.transforms(wr, rp)
            r = []
            for k, s in enumerate(sides):
                f = feet[s]
                on = f.get("on", "flat")
                cx, cz = contact(on, s)
                e = (W[names[s]] @ np.array([cx, -1.0, cz, 1.0]))[:3]
                tg = self.foot_target(s, f)
                ys = (W[names[s]] @ SOLE_CORNERS)[1]
                if on == "flat":     # a rigid leg that leans tilts its sole: the lowest corner touches, none sinks
                    r.append(10.0 * np.array([e[0] - tg[0], softmin(ys) - tg[1], e[2] - tg[2]]))
                else:
                    r.append(10.0 * (e - tg))
                    r.append(10.0 * np.minimum(ys - tg[1], 0.0))
                X = W[names[s]][:3, :3] @ np.array([1.0, 0, 0])
                Rf = self.foot_world(f)
                fx = Rf @ np.array([1.0, 0, 0])
                r.append(3.0 * (X - fx))
                if on == "flat":
                    Y = W[names[s]][:3, :3] @ np.array([0.0, 1, 0])
                    r.append(0.5 * (Y - np.array([0.0, 1, 0])))
            r.append(0.3 * x[:nfree])
            return np.concatenate(r) if r else np.zeros(1)

        x0 = np.zeros(nfree + 3 * len(sides))
        for k, s in enumerate(sides):
            x0[nfree + 3 * k: nfree + 3 * k + 3] = 0.0
        sol = least_squares(res, x0, xtol=1e-10, ftol=1e-10, max_nfev=4000)
        wr, rp = build(sol.x)
        _, W = self.transforms(wr, rp)
        err = 0.0
        for s in sides:
            f = feet[s]
            on = f.get("on", "flat")
            cx, cz = contact(on, s)
            d3 = (W[names[s]] @ np.array([cx, -1.0, cz, 1.0]))[:3] - self.foot_target(s, f)
            if on == "flat":
                d3[1] = softmin((W[names[s]] @ SOLE_CORNERS)[1]) - self.foot_target(s, f)[1]
            err = max(err, float(np.linalg.norm(d3)))
        self.last_feet_err = err
        return wr, rp

    def legs_fk(self, legs, world):
        """legs posed by angles: swing (+ foot forward), out (+ away from the body), twist, knee (R15 bend), ankle (R15, + toe up)"""
        pelvis = world[self.torso]
        for side, g in legs.items():
            sg = 1.0 if side == "R" else -1.0
            parts = self.side_parts[side]["leg"]
            R = pelvis @ RG.Rx(float(g.get("swing", 0.0))) @ RG.Rz(sg * float(g.get("out", 0.0))) @ RG.Ry(-sg * float(g.get("twist", 0.0)))
            world[parts[0]] = R
            if self.rig == "R15":
                Rl = R @ RG.Rx(-float(g.get("knee", 0.0)))
                world[parts[1]] = Rl
                if "ankle" in g:                     # relative to the shin
                    world[parts[2]] = Rl @ RG.Rx(float(g["ankle"]))
                else:                                # "foot": pitch against the floor (default level), facing where the thigh faces
                    fwd = R @ np.array([0.0, 0, -1])
                    fwd[1] = 0.0
                    if np.linalg.norm(fwd) < 1e-3:
                        fwd = pelvis @ np.array([0.0, 0, -1])
                        fwd[1] = 0.0
                    world[parts[2]] = frame(np.array([0.0, 1, 0]), -unit(fwd)) @ RG.Rx(float(g.get("foot", 0.0)))
        return world

    # everything ----------------------------------------------------------------------------------
    def solve(self, d):
        world, root_pos, chest = self.body(d)
        if d.get("legs"):
            world = self.legs_fk({s: g for s, g in d["legs"].items() if s not in (d.get("feet") or {})}, world)
        if self.rig == "R6" and d.get("feet"):
            world, root_pos = self.legs_r6(d, world, root_pos)
        _, W = self.transforms(world, root_pos)
        if self.rig == "R15" and d.get("feet"):
            world.update(self.legs_r15(d["feet"], world, W))
            _, W = self.transforms(world, root_pos)
        for side, a in sorted((d.get("arms") or {}).items(), key=lambda kv: bool(kv[1].get("hold"))):   # a holding hand last
            world.update(self.hold_arm(side, a, chest, W) if a.get("hold") else self.arm_world(side, a, chest, W))
            _, W = self.transforms(world, root_pos)
        T, W = self.transforms(world, root_pos)
        for name, Tp in (d.get("props") or {}).items():
            T[name] = np.asarray(Tp, float)
        for part, j in self.J.items():
            if j.get("prop") and part not in T:
                T[part] = np.eye(4)
        return T

    def world(self, T):
        return RG.fk(self.rg, T)

    def rehold(self, T, holds):
        """a finished pose with only the holding arms ({side: arm description with "hold"}) solved again onto the shaft"""
        W = self.world(T)
        world = {p: W[p][:3, :3] for p, j in self.J.items() if not j.get("prop")}
        root_pos = W[self.torso][:3, 3].copy()
        chest = W[self.chest_part][:3, :3]
        for side, a in holds.items():
            world.update(self.hold_arm(side, a, chest, W))
            _, W = self.transforms(world, root_pos)
        T2, _ = self.transforms(world, root_pos)
        for p, Tp in T.items():
            if self.J.get(p, {}).get("prop"):
                T2[p] = Tp
        return T2

    def replant(self, T, feet, free_root="y"):
        """a finished pose with only the legs (and, on R6, the root) solved again so `feet` land on their targets"""
        if not feet:
            return T
        W = self.world(T)
        world = {p: W[p][:3, :3] for p, j in self.J.items() if not j.get("prop")}
        root_pos = W[self.torso][:3, 3].copy()
        if self.rig == "R6":
            world, root_pos = self.legs_r6({"feet": feet, "free_root": free_root}, world, root_pos)
        else:
            _, W2 = self.transforms(world, root_pos)
            world.update(self.legs_r15(feet, world, W2))
        T2, _ = self.transforms(world, root_pos)
        for p, Tp in T.items():
            if self.J.get(p, {}).get("prop"):
                T2[p] = Tp
        return T2


_POSERS = {}


def poser(rig, prop=None):
    key = (rig, str(prop))
    if key not in _POSERS:
        _POSERS[key] = Poser(rig, prop)
    return _POSERS[key]


def solve(desc, rig, prop=None):
    return poser(rig, prop).solve(desc)
