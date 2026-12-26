"""Roblox R6 / R15 rigs, props and the maths that turns poses into parts.

Conventions (the same as Tools/baker and Roblox): axes x right, y up, z back. A joint's pose is its Transform (Pose.CFrame in a
KeyframeSequence): Part1 = Part0 * C0 * Transform * C1^-1. Quaternions are (w, x, y, z). A "part rotation" M is the part's turn from
rest in its parent part's axes (what an animator thinks in); Transform = Q^T M Q with Q the rotation inside C0 (identity on R15, the
classic 90 degree turns on R6). Limbs and the head only turn: their Transform has no position. Only the root moves.
"""
import json
import os

import numpy as np

from . import paths  # noqa: F401  (puts Tools/baker on sys.path)
import joint_check as JC  # noqa: E402

ROOT_PART = JC.ROOT_PART
ROOT_BONE = {"R6": "Torso", "R15": "LowerTorso"}
TORSO = {"R6": "Torso", "R15": "UpperTorso"}
HAND = {"R6": {"R": "Right Arm", "L": "Left Arm"}, "R15": {"R": "RightHand", "L": "LeftHand"}}
FOOT = {"R6": {"L": "Left Leg", "R": "Right Leg"}, "R15": {"L": "LeftFoot", "R": "RightFoot"}}
FLOOR = -3.0          # the floor in HumanoidRootPart space for both default dummies (root height 3)

# R6 part -> the R15 part that drives the same motion (retargeting and side-by-side views)
R6_TO_R15 = {"Torso": "UpperTorso", "Head": "Head", "Left Arm": "LeftUpperArm", "Right Arm": "RightUpperArm",
             "Left Leg": "LeftUpperLeg", "Right Leg": "RightUpperLeg"}
JOINT_NAME = {}       # part1 -> joint name, per rig (filled below)
_RIG_CACHE = {}


def rig_file(rig):
    return JC.rig_file(rig)


def body_parts(rig):
    return [j["part1"] for j in rig_file(rig)["joints"]]


def joint_names(rig):
    return {j["part1"]: j["name"] for j in rig_file(rig)["joints"]}


def load_prop(prop):
    """a prop: dict, or a path (absolute or relative to AnimForge\\), or None"""
    if prop is None or isinstance(prop, dict):
        return prop
    with open(paths.absp(prop), encoding="utf8") as f:
        return json.load(f)


def _pick(v, rig):
    return v[rig] if isinstance(v, dict) else v


def rig_dict(rig, prop=None):
    """a rig in joint_check / rules_check form (what their measure(), pose() and view4.render() take)"""
    prop = load_prop(prop)
    key = (rig, json.dumps(prop, sort_keys=True) if prop else "")
    if key in _RIG_CACHE:
        r = _RIG_CACHE[key]
        return dict(r, animations=[])
    f = rig_file(rig)
    joints = [{"name": j["name"], "part0": j["part0"], "part1": j["part1"], "prop": None, "c0": j["c0"], "c1": j["c1"]}
              for j in f["joints"]]
    for pj in (prop or {}).get("joints", []):
        joints.append({"name": pj["name"], "part0": _pick(pj["part0"], rig), "part1": pj["part1"], "prop": pj["part1"],
                       "c0": _pick(pj["c0"], rig), "c1": _pick(pj.get("c1", [0, 0, 0]), rig)})
    r = JC.finish({"label": rig, "rig": rig, "joints": joints, "animations": [], "path": None})
    r["prop"] = prop
    _RIG_CACHE[key] = r
    return dict(r, animations=[])


def joint_of(rg, part):
    return next(j for j in rg["joints"] if j["part1"] == part)


def Q_of(j):
    return JC.cf(j["c0"])[:3, :3]


def part_to_transform(j, M, loc=None):
    """part rotation M (and the root's offset in its parent's axes) -> the joint's Transform 4x4"""
    Q = Q_of(j)
    T = np.eye(4)
    T[:3, :3] = Q.T @ np.asarray(M, float) @ Q
    if loc is not None:
        T[:3, 3] = Q.T @ np.asarray(loc, float)
    return T


def transform_to_part(j, T):
    """the joint's Transform -> (part rotation M, offset in the parent's axes)"""
    Q = Q_of(j)
    T = np.asarray(T, float)
    return Q @ T[:3, :3] @ Q.T, Q @ T[:3, 3]


def fk(rg, transforms):
    """{part: 4x4 Transform} -> {part: 4x4 in HumanoidRootPart space}; missing joints rest"""
    W = {ROOT_PART: np.eye(4)}
    todo = [j for j in rg["joints"] if j.get("c0") is not None]
    while todo:
        rest = []
        for j in todo:
            if j["part0"] in W:
                T = transforms.get(j["part1"])
                T = np.eye(4) if T is None else T
                W[j["part1"]] = W[j["part0"]] @ JC.cf(j["c0"]) @ T @ np.linalg.inv(JC.cf(j["c1"]))
            else:
                rest.append(j)
        if len(rest) == len(todo):
            break
        todo = rest
    return W


def quat(R):
    return JC.quat(R)


def rot(q):
    return JC.rot(q)


def slerp(a, b, u):
    return JC.slerp(a, b, u)


def rotvec(R):
    """3x3 -> rotation vector (radians)"""
    q = JC.quat(R)
    if q[0] < 0:
        q = -q
    s = np.linalg.norm(q[1:])
    if s < 1e-12:
        return np.zeros(3)
    return q[1:] / s * 2 * np.arctan2(s, q[0])


def rv(v):
    """rotation vector (radians) -> 3x3"""
    v = np.asarray(v, float)
    a = np.linalg.norm(v)
    if a < 1e-12:
        return np.eye(3)
    k = v / a
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def Rx(a):
    a = np.radians(a)
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def Ry(a):
    a = np.radians(a)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def Rz(a):
    a = np.radians(a)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def angle_deg(Ra, Rb):
    """the angle between two rotations, degrees"""
    D = np.asarray(Ra, float).T @ np.asarray(Rb, float)
    return float(np.degrees(np.arccos(np.clip((np.trace(D) - 1) / 2, -1, 1))))


def find_prop_file(name):
    """a prop by name ('Katana', 'Pickaxe', 'blade') from AnimForge\\props, then the packs' Work folders"""
    cands = [os.path.join(paths.PROPS, name + ".json")]
    for sub in ("weapons", "mining", "combat"):
        cands.append(os.path.join(paths.WORK, sub, "props", name + ".json"))
    for c in cands:
        if os.path.exists(c):
            return c
    return None
