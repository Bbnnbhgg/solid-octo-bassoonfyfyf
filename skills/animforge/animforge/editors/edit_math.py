"""The edit engine's maths (see edit.py): ease curves and falloff weights, joint / effector lookup, two-bone IK, Euler angles.

Conventions as in core.rigs: HumanoidRootPart space, x right, y up, z back (the character faces -z), quaternions (w, x, y, z).
"""
import math
import re

import numpy as np

from ..core import rigs as RG
from ..core.errors import AFError
import joint_check as JC  # noqa: E402  (Tools/baker, put on sys.path by core.paths)

STEP = 0.5
LIMBS = {"R15": {"RightHand": ("RightUpperArm", "RightLowerArm", "RightHand"), "LeftHand": ("LeftUpperArm", "LeftLowerArm", "LeftHand"),
                 "RightFoot": ("RightUpperLeg", "RightLowerLeg", "RightFoot"), "LeftFoot": ("LeftUpperLeg", "LeftLowerLeg", "LeftFoot")},
         "R6": {"RightHand": ("Right Arm",), "LeftHand": ("Left Arm",), "RightFoot": ("Right Leg",), "LeftFoot": ("Left Leg",)}}
HINGE = {"Hand": -1.0, "Foot": 1.0}    # a straight limb bends about the upper part's -X (forearm forward) / +X (shin back)

# ------------------------------------------------------------------------------------------------ eases and weights
EASES = {
    "linear": lambda u: u,
    "in-quad": lambda u: u * u,
    "out-quad": lambda u: 1 - (1 - u) ** 2,
    "in-out-quad": lambda u: 2 * u * u if u < 0.5 else 1 - (2 - 2 * u) ** 2 / 2,
    "in-cubic": lambda u: u ** 3,
    "out-cubic": lambda u: 1 - (1 - u) ** 3,
    "in-out-cubic": lambda u: 4 * u ** 3 if u < 0.5 else 1 - (2 - 2 * u) ** 3 / 2,
}


def bezier(x1, y1, x2, y2):
    """CSS cubic-bezier(x1, y1, x2, y2) as f(u)"""
    if not (0 <= x1 <= 1 and 0 <= x2 <= 1):
        raise AFError("E_BAD_INPUT", "bezier x1 and x2 must be within 0..1 (got %g, %g)" % (x1, x2), fix="--ease bezier --bezier 0.25,0.1,0.25,1")

    def f(u):
        lo, hi = 0.0, 1.0
        for _ in range(40):
            t = (lo + hi) / 2
            if 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t * t * x2 + t ** 3 < u:
                lo = t
            else:
                hi = t
        t = (lo + hi) / 2
        return 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3
    return f


def ease_fn(ease=None, bez=None):
    """'out-cubic' | 'bezier' (+ bez = 4 numbers or 'x1,y1,x2,y2') | 'bezier(x1,y1,x2,y2)' | [x1, y1, x2, y2] -> f(u), u 0..1"""
    if isinstance(ease, (list, tuple)):
        ease, bez = "bezier", ease
    raw = str(ease or "in-out-cubic").strip()
    m = re.match(r"^(?:cubic-)?bezier\s*[(:]?\s*([^)]*)\)?\s*$", raw, re.I)
    if m:
        txt = m.group(1).strip() or (bez if isinstance(bez, str) else "")
        try:
            vals = [float(x) for x in re.split(r"[,\s]+", txt.strip()) if x] if txt else [float(x) for x in (bez or [])]
        except (TypeError, ValueError):
            vals = []
        if len(vals) != 4:
            raise AFError("E_BAD_INPUT", "a bezier ease needs 4 numbers (x1, y1, x2, y2)", fix="--ease bezier --bezier 0.25,0.1,0.25,1")
        return bezier(*vals)
    name = raw.lower().replace("_", "-").replace(" ", "-")
    if name not in EASES:
        raise AFError("E_BAD_INPUT", "unknown ease '%s'" % ease, fix="use one of: %s, bezier" % ", ".join(EASES))
    return EASES[name]


def weight(f, at, falloff, ease, period=None):
    """how much of an edit at frame `at` lands on frame f: 1 there, 0 at +-falloff (cyclic distance for loops)"""
    d = abs(float(f) - at)
    if period:
        d = d % period
        d = min(d, period - d)
    if falloff <= 1e-9:
        return 1.0 if d < 1e-4 else 0.0
    if d >= falloff - 1e-9:
        return 0.0
    return float(ease(1.0 - d / falloff))


def spans(frames, step=STEP):
    """[8, 8.5, 9, 12] -> '8-9, 12'"""
    out = []
    for f in sorted(set(float(x) for x in frames)):
        if out and f - out[-1][1] <= step + 1e-6:
            out[-1][1] = f
        else:
            out.append([f, f])
    return ", ".join("%g" % a if a == b else "%g-%g" % (a, b) for a, b in out)


# ------------------------------------------------------------------------------------------------ joints and effectors
def _norm(s):
    return re.sub(r"[\s_]", "", str(s)).lower()


def find_joint(rg, name):
    """a Motor6D by name ('RightShoulder', 'Right Shoulder', any case) or by the part it moves ('RightUpperArm')"""
    js = [j for j in rg["joints"] if j.get("c0") is not None]
    for key in ("name", "part1"):
        for j in js:
            if _norm(j[key]) == _norm(name):
                return j
    raise AFError("E_BAD_INPUT", "no joint '%s' on %s" % (name, rg["rig"]), fix="joints: " + ", ".join(j["name"] for j in js),
                  data={"skippable": True})


def find_effector(rig, name):
    """'RightHand' (also 'Right Arm' on R6, 'RightFoot' / 'Right Leg' ...) -> (effector, chain of parts)"""
    alias = {"rightarm": "RightHand", "leftarm": "LeftHand", "rightleg": "RightFoot", "leftleg": "LeftFoot"}
    n = _norm(name)
    n = _norm(alias.get(n, n))
    for eff, chain in LIMBS[rig].items():
        if n == _norm(eff):
            return eff, chain
    raise AFError("E_BAD_INPUT", "no effector '%s'" % name, fix="effectors: " + ", ".join(LIMBS[rig]))


def effector_point(rg, part):
    """the bottom centre of a hand / foot part, in its own axes (the grip point, the sole)"""
    return np.array([0.0, -float(rg["parts"][part]["size"][1]) / 2, 0.0])


def effectors_at(rg, W):
    """effector -> its point in HumanoidRootPart space for world matrices W"""
    return {e: (W[ch[-1]] @ np.r_[effector_point(rg, ch[-1]), 1.0])[:3] for e, ch in LIMBS[rg["rig"]].items() if ch[-1] in W}


# ------------------------------------------------------------------------------------------------ rotations and IK
def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def swing(a, b):
    """the smallest rotation taking direction a to direction b"""
    a, b = _unit(np.asarray(a, float)), _unit(np.asarray(b, float))
    c = np.cross(a, b)
    s, d = float(np.linalg.norm(c)), float(a @ b)
    if s < 1e-9:
        if d > 0:
            return np.eye(3)
        p = np.cross(a, [1.0, 0, 0])
        if np.linalg.norm(p) < 1e-6:
            p = np.cross(a, [0, 1.0, 0])
        return RG.rv(_unit(p) * math.pi)
    return RG.rv(c / s * math.atan2(s, d))


def solve_limb(rg, W, chain, point, target, hinge=-1.0):
    """joint rotations (3x3 Transform turns) of the limb's parts that put `point` (end part's axes) on `target`.
    3 parts: the middle angle from the triangle, then the whole limb swung about the top joint; the end part keeps its world turn.
    1 part (R6): the limb swings about its joint to point at the target."""
    J = [RG.joint_of(rg, p) for p in chain]
    S = (W[J[0]["part0"]] @ JC.cf(J[0]["c0"]))[:3, 3]
    P = (W[chain[-1]] @ np.r_[point, 1.0])[:3]
    R = [W[p][:3, :3].copy() for p in chain]
    if len(chain) == 1:
        R[0] = swing(P - S, target - S) @ R[0]
    else:
        El = (W[chain[0]] @ JC.cf(J[1]["c0"]))[:3, 3]
        Wr = (W[chain[1]] @ JC.cf(J[2]["c0"]))[:3, 3]
        A = target - (P - Wr)                                    # the wrist / ankle goes here: the hand / foot keeps its turn
        a, b = float(np.linalg.norm(El - S)), float(np.linalg.norm(Wr - El))
        d = float(np.clip(np.linalg.norm(A - S), abs(a - b) + 1e-4, (a + b) * 0.9999))
        u, v = S - El, Wr - El
        phi = math.acos(float(np.clip(_unit(u) @ _unit(v), -1, 1)))
        phi2 = math.acos(float(np.clip((a * a + b * b - d * d) / (2 * a * b), -1, 1)))
        n = np.cross(u, v)
        if np.linalg.norm(n) < 1e-6 * a * b:                     # straight: bend the way the joint bends
            n = R[0] @ np.array([hinge, 0.0, 0.0])
            n = n - (n @ u) / (u @ u) * u
        Rot = RG.rv(_unit(n) * (phi2 - phi))
        R[1] = Rot @ R[1]
        G = swing(El + Rot @ v - S, A - S)
        R[0], R[1] = G @ R[0], G @ R[1]
    out, Rp = {}, W[J[0]["part0"]][:3, :3]
    for i, p in enumerate(chain):
        out[p] = (Rp @ JC.cf(J[i]["c0"])[:3, :3]).T @ R[i] @ JC.cf(J[i]["c1"])[:3, :3]
        Rp = R[i]
    return out


def euler_xyz(R):
    """3x3 -> degrees (x, y, z) with R = Rx(x) Ry(y) Rz(z) (CFrame:ToEulerAnglesXYZ)"""
    R = np.asarray(R, float)
    y = math.asin(float(np.clip(R[0, 2], -1, 1)))
    return [math.degrees(math.atan2(-R[1, 2], R[2, 2])), math.degrees(y), math.degrees(math.atan2(-R[0, 1], R[0, 0]))]


def local_turn(j, T):
    """a joint's Transform -> the part's turn from rest in its parent part's axes (what the rotate op adds to)"""
    Q = RG.Q_of(j)
    return Q @ np.asarray(T, float)[:3, :3] @ Q.T
