"""The matched poses as key-pose fields (keypose\\kit.py), in the root's own axes: what a spec's keys take."""
import numpy as np

from ..core import rigs as RG
from ..core.errors import AFError
from . import solve as S, store as ST
from .poses import LOOSE


def _tls(R):
    """a rotation as [turn, lean, side] (keypose\\kit.py): Ry(-turn) Rx(-lean) Rz(side)"""
    f = -R[:, 2]
    t = np.degrees(np.arctan2(f[0], -f[2]))
    Q = RG.Ry(-t).T @ R
    lean = np.degrees(np.arcsin(np.clip(Q[1, 2], -1, 1)))
    q = RG.Rx(-lean).T @ Q
    return [round(float(v), 1) for v in (t, lean, np.degrees(np.arctan2(q[1, 0], q[0, 0])))]


def _azel(d, sg):
    d = d / np.linalg.norm(d)
    return [round(float(np.degrees(np.arctan2(sg * d[0], -d[2]))), 1), round(float(np.degrees(np.arcsin(np.clip(d[1], -1, 1)))), 1)]


def fields(R, front=0.0):
    """an R6 figure's rotations (map axes) -> the pose fields a spec key takes, for a root that faces `front`. Arms: where the hand points
    and where the arm's front faces; legs by angles. An R15 body takes the same fields with straight limbs"""
    Q = RG.Ry(float(front))
    R = {q: Q @ np.asarray(x) for q, x in R.items()}
    T = R["T"]
    out = {"body": _tls(T), "head": _tls(T.T @ R["H"]), "arms": {}, "legs": {}}
    for s, sg in (("R", 1.0), ("L", -1.0)):
        A, L = R[s + "A"], T.T @ R[s + "L"]
        out["arms"][s] = {"dir": _azel(-A[:, 1], sg), "front": _azel(-A[:, 2], sg)}
        o = np.arcsin(np.clip(-sg * L[0, 1], -1, 1))                                 # L = Rx(swing) Rz(sg out) Ry(-sg twist)
        out["legs"][s] = {"swing": round(float(np.degrees(np.arctan2(L[2, 1], L[1, 1]))), 1), "out": round(float(np.degrees(o)), 1),
                          "twist": round(float(np.degrees(np.arctan2(-sg * L[0, 2], L[0, 0]))), 1)}
    return out


def face(m):
    """after a solve: is the character's front the way its body looks on the first key? One camera can't tell where the map's -z is, so without a
    given "front" a perfect fit can come out as a character that walks backwards. Not given: it is set here (to a quarter turn) -> text lines"""
    k = next((k for k in ST.keys(m) if str(k) in m["solved"]), None)
    if k is None or "T" not in m["solved"][str(k)]["R"]:
        return []
    yaw = _tls(RG.Ry(float(m["front"])) @ ST.arr(m["solved"][str(k)]["R"]["T"]))[0]
    if abs(yaw) <= 60:
        return []
    want = (round((m["front"] + yaw) / 90.0) * 90.0 + 180.0) % 360.0 - 180.0
    want = 180.0 if want == -180.0 else want
    other = "af match %s --front <degrees>" % m["clip"]
    if m.get("front_by") == "given":
        return ["LOOK: on f%d the body is turned %.0f degrees from its own front (front %g was given). Should it look ahead there? af match %s --front %g" % (
            k, yaw, m["front"], m["clip"], want)]
    m.update(front=want, front_by="auto")
    return ["facing: on f%d the body looks ahead (front set to %g). Does the move start turned away? %s" % (k, want, other)]


def pose_keys(m, rigs=("R6", "R15")):
    """[{"f", "beat", "pose", "guess", "weak", "rig"}]: every matched key frame as key-pose fields (keypose\\kit.py). `rig`: another rig's body
    height, whose legs are longer or shorter"""
    from ..keypose import kit
    if m["rig"] != "R6":
        raise AFError("E_BAD_INPUT", "the poses of an R15 video are matched and drawn, but not turned into key-pose fields yet", clip=m["clip"],
                      fix="read them from the match sheet and write the spec by hand")
    out = []
    for k in ST.keys(m):
        if str(k) not in m["solved"]:
            continue
        s = m["solved"][str(k)]
        p = fields({q: ST.arr(v) for q, v in s["R"].items() if q != "P"}, m["front"])
        Q = RG.Ry(m["front"])                                                   # a spec's `hips` is the middle of the hips, not the body's
        at = Q @ (np.asarray(s["at"], float) + [0.0, ST.lift(m, k), 0.0]) + Q @ ST.arr(s["R"]["T"]) @ [0.0, -1.0, 0.0] + [0.0, 1.0, 0.0]
        e = {"f": k, "beat": m["frames"][str(k)].get("beat"), "pose": dict(hips=[round(float(v), 2) for v in at], **p), "guess": s.get("guess") or [], "rig": {},
             "weak": {q: v for q, v in (s.get("sure") or {}).items() if v > LOOSE and q not in (s.get("guess") or [])}}
        if "R15" in rigs:                                                          # its feet as far over the floor as the R6 figure's
            low = []
            for r in ("R6", "R15"):
                P = kit.poser(r)
                W = P.world(P.solve(e["pose"]))
                h = {"R6": ("Right Leg", "Left Leg"), "R15": ("RightFoot", "LeftFoot")}[r]
                sz = np.asarray(P.rg["parts"][h[0]]["size"], float) / 2
                low.append(min(float((W[n][:3, 3] + (S.CORNERS * sz) @ W[n][:3, :3].T)[:, 1].min()) for n in h))
            e["rig"]["R15"] = {"hips": [e["pose"]["hips"][0], round(e["pose"]["hips"][1] + low[0] - low[1], 2), e["pose"]["hips"][2]]}
        out.append(e)
    return out
