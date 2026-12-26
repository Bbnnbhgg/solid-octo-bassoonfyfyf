"""Props that leave the hand: a toss (spun in the air, caught again) or a throw (gone for good). The spec's "air" list:

    "air": [{"part": "Handle", "from": 7, "to": 27, "settle": 31, "apex": 4.5, "turns": -2.5, "axis": [1, 0, 0], "late": 130}]
    "air": [{"part": "Handle", "from": 30, "velocity": [0, 8, -95], "gravity": 35, "spin": 360, "axis": [0, 1, 0]}]

  part      the prop part whose joint flies (default Handle)
  from      the last frame it sits in the grip: it is free right after
 a toss
  to        the frame it is back in the hand (its grip point in the fist)
  settle    until here it keeps turning in the fist, its grip point locked in the hand, then it sits in the grip again (default: to)
  apex      studs its balance point rises over where it was let go; the time in the air then gives the gravity, so the path is a
            true parabola however long the toss is
  turns     turns about the prop's OWN `axis` between `from` and `to` (+ = right-handed). It has to land in the grip, so the
            nearest count that does is used and reported (build.<rig>.air.turns)
  late      degrees of that turn still to go at the catch (the turn left for `settle`)
  swing     [first, last] frame between which the turning axis itself swings round, eased in and out, from where the release holds it
            to where the catch needs it (a gun tossed sideways and caught pointing forward). Default: evenly, all the way
 a throw
  velocity  studs/s in root axes (x right, y up, z back) at `from`; gravity studs/s^2 (default Roblox's 196.2); spin degrees/s

What is left once the turn about `axis` is taken out (the turning axis itself swings round between the release and the catch) is
spread evenly over the time in the air, or over `swing`. Everything is computed in the world from the finished body poses and written back as the
prop joint's own Transform on every half frame, so a bake, an export and Studio play the same path. An edit or a fix that moves the
arm moves the release or the catch: reapply() flies the prop again from where the hands are now.
"""
import math

import numpy as np

from ..core import clip as C, rigs as RG
from ..core.errors import AFError
import joint_check as JC  # noqa: E402

GRAVITY = 196.2          # studs/s^2, Roblox's default workspace gravity (a throw without its own)
STEP = 0.5               # a pose every half frame in the air, as the solved legs have
EDGE = 0.25              # and a quarter frame either side of a release and a catch, where the speed changes at once


# ------------------------------------------------------------------------------------------------ the spec's entries
def spans(clip):
    return list(clip.get("air") or [])


def end(a, frames):
    """the last frame this entry writes: where the prop sits in the grip again, or the clip's end for a throw"""
    return float(frames) if a.get("to") is None else float(a.get("settle", a["to"]))


def check(air, frames, prop=None, clip_id=None):
    """teaching errors for a bad "air" list; returns it with its defaults filled in"""
    out = []
    names = {j["part1"] for j in ((RG.load_prop(prop) or {}).get("joints") or [])}
    for i, a in enumerate(air or []):
        a = dict(a, part=a.get("part", "Handle"))
        bad = None
        if names and a["part"] not in names:
            bad = "part '%s' has no joint in the prop (it has %s)" % (a["part"], ", ".join(sorted(names)))
        elif not names:
            bad = "the clip holds no prop"
        elif "from" not in a or not 0 <= float(a["from"]) < frames:
            bad = "'from' must be a frame of the clip (0 to %g)" % frames
        elif a.get("to") is None and "velocity" not in a:
            bad = "a toss needs 'to' (the catch) and a throw needs 'velocity'"
        elif a.get("to") is not None:
            a.setdefault("settle", a["to"])
            if not float(a["from"]) + 1 <= float(a["to"]) <= float(a["settle"]) <= frames:
                bad = "a toss needs from + 1 <= to <= settle <= %g (it has %s, %s, %s)" % (frames, a["from"], a["to"], a["settle"])
            elif float(a.get("apex", 0)) <= 0:
                bad = "'apex' (studs over the release) must be over 0"
            elif a.get("swing") is not None and not (isinstance(a["swing"], (list, tuple)) and len(a["swing"]) == 2 and
                                                     float(a["from"]) <= float(a["swing"][0]) < float(a["swing"][1]) <= float(a["to"])):
                bad = "'swing' is [first, last] frame inside the time in the air (%g to %g; it has %s)" % (float(a["from"]), float(a["to"]), a["swing"])
        if bad:
            raise AFError("E_BAD_INPUT", "air[%d]: %s" % (i, bad), clip=clip_id, fix="see docs/SPEC.md (a toss: from, to, settle, "
                          "apex, turns, axis, late, swing; a throw: from, velocity, gravity, spin)")
        out.append(a)
    return out


def balance(prop, part):
    """the point a flying prop turns about, in the part's own axes: the tool's "balance", else the middle of its parts by volume"""
    prop = RG.load_prop(prop) or {}
    tool = prop.get("tool") or {}
    if tool.get("balance") and tool.get("part", "Handle") == part:
        return np.asarray(tool["balance"], float)
    s, v = np.zeros(3), 0.0
    for q in prop.get("parts", []):
        if q["name"] != part and q.get("with", "Handle") != part:
            continue
        vol = float(np.prod(np.asarray(q["size"], float)))
        s += vol * (np.zeros(3) if q["name"] == part else JC.cf(q.get("cf", [0, 0, 0]))[:3, 3])
        v += vol
    return s / v if v > 0 else s


def about(axis, deg):
    a = np.asarray(axis, float)
    return RG.rv(a / np.linalg.norm(a) * math.radians(deg))


def twist_of(R, axis):
    """the turn (degrees, -180 to 180) about `axis` inside the rotation R: R = swing @ about(axis, it)"""
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    q = RG.quat(R)
    return math.degrees(2 * math.atan2(float(q[1:] @ a), float(q[0]))) if abs(q[0]) + abs(q[1:] @ a) > 1e-9 else 0.0


# ------------------------------------------------------------------------------------------------ one flight
class Flight:
    """where one prop is in the world, from the frame it is let go on. tr: the rig's curves (their body poses, and the prop's own
    grip at `from` and at `settle`)"""

    def __init__(self, rg, tr, a, fps):
        self.rg, self.tr, self.a, self.fps = rg, tr, a, float(fps)
        self.part = a.get("part", "Handle")
        j = RG.joint_of(rg, self.part)
        self.hold, self.c0, self.c1 = j["part0"], JC.cf(j["c0"]), JC.cf(j["c1"])
        self.f0 = float(a["from"])
        self.f1 = None if a.get("to") is None else float(a["to"])
        self.fs = None if self.f1 is None else float(a.get("settle", a["to"]))
        self.bal = np.r_[balance(rg.get("prop"), self.part), 1.0]
        self.axis = np.asarray(a.get("axis", [1.0, 0.0, 0.0]), float)
        self._hand = {}
        W0 = self.hand(self.f0) @ tr.transform(self.part, self.f0) @ np.linalg.inv(self.c1)
        self.R0, self.p0 = W0[:3, :3], (W0 @ self.bal)[:3]
        if self.f1 is None:
            self.v = np.asarray(a["velocity"], float)
            self.g = float(a.get("gravity", GRAVITY))
            self.rate = float(a.get("spin", 0.0)) / self.fps                       # degrees a frame
            self.info = {"throw": True, "from": self.f0, "speed": round(float(np.linalg.norm(self.v)), 1)}
            return
        # the turn: the one about the prop's own axis (whole turns as asked), and what is left over
        turns, late = float(a.get("turns", 0.0)), abs(float(a.get("late", 0.0))) if self.fs > self.f1 else 0.0
        sg = -1.0 if turns < 0 else 1.0
        We = self.hand(self.fs) @ tr.transform(self.part, self.fs) @ np.linalg.inv(self.c1)      # in the grip again
        D = self.R0.T @ We[:3, :3]
        th = twist_of(D, self.axis)
        want = 360.0 * turns + sg * late
        self.total = th + 360.0 * round((want - th) / 360.0)
        self.swing = RG.rotvec(D @ about(self.axis, -th))                          # the turning axis itself swings round by this
        self.window = [float(q) for q in (a.get("swing") or (self.f0, self.f1))]
        self.eased = a.get("swing") is not None
        self.late = sg * late
        self.rate = (self.total - self.late) / (self.f1 - self.f0)                 # degrees a frame, constant in the air
        # the path: a parabola through the release and the catch, topping out `apex` over the release
        self.p1 = (self.caught(self.f1) @ self.bal)[:3]
        n = self.f1 - self.f0
        top = max(float(a["apex"]), self.p1[1] - self.p0[1] + 0.05)                 # it has to come down into the hand
        up, down = math.sqrt(2 * top), math.sqrt(2 * (top - (self.p1[1] - self.p0[1])))
        self.g = ((up + down) / n) ** 2                                            # studs a frame^2
        self.vy = math.sqrt(2 * self.g * top)
        self.info = {"from": self.f0, "to": self.f1, "settle": self.fs, "turns": round((self.total - self.late) / 360.0, 2),
                     "turn_a_frame": round(self.rate, 1), "axis_swing": round(math.degrees(float(np.linalg.norm(self.swing))), 1),
                     "apex": round(top, 2), "apex_frame": round(self.f0 + self.vy / self.g, 1),
                     "gravity": round(self.g * self.fps ** 2, 1)}

    def hand(self, f):
        """the grip frame of the hand that holds it (the joint's Part0 * C0) in the world"""
        f = round(float(f), 6)
        if f not in self._hand:
            self._hand[f] = RG.fk(self.rg, self.tr.pose(f))[self.hold] @ self.c0
        return self._hand[f]

    def turn(self, f):
        """degrees turned about its own axis since the release"""
        if self.f1 is None or f <= self.f1:
            return self.rate * (f - self.f0)
        n = self.fs - self.f1
        u = min((f - self.f1) / n, 1.0)
        m = min(max(self.rate * n / self.late, 0.0), 3.0) if abs(self.late) > 1e-9 else 0.0   # it arrives still spinning, then stops
        return self.total - self.late * (1.0 - (m * (u - 2 * u ** 2 + u ** 3) + 3 * u ** 2 - 2 * u ** 3))

    def swung(self, f):
        """how far (0 to 1) the turning axis has swung round to where the catch needs it"""
        s = min(max((f - self.window[0]) / (self.window[1] - self.window[0]), 0.0), 1.0)
        return 0.5 - 0.5 * math.cos(math.pi * s) if self.eased else s

    def rotation(self, f):
        if self.f1 is None:
            return self.R0 @ about(self.axis, self.turn(f))
        s = self.swung(f)
        return self.R0 @ RG.rv(self.swing * s) @ about(self.axis, self.turn(f))

    def caught(self, f):
        """in the fist: its grip point where the hand's is, still turning until `settle`"""
        W = np.eye(4)
        W[:3, :3] = self.rotation(f)
        W[:3, 3] = self.hand(f)[:3, 3] - W[:3, :3] @ self.c1[:3, 3]
        return W

    def world(self, f):
        """the prop part in the world at frame f (from `from` on)"""
        if self.f1 is not None and f >= self.f1:
            return self.caught(f)
        W = np.eye(4)
        W[:3, :3] = self.rotation(f)
        n = f - self.f0
        if self.f1 is None:
            t = n / self.fps
            p = self.p0 + self.v * t + np.array([0.0, -0.5 * self.g * t * t, 0.0])
        else:
            p = self.p0 + (self.p1 - self.p0) * n / (self.f1 - self.f0)
            p[1] = self.p0[1] + self.vy * n - 0.5 * self.g * n * n
        W[:3, 3] = p - W[:3, :3] @ self.bal[:3]
        return W

    def transform(self, f):
        """the prop joint's Transform (Pose.CFrame) that puts it there"""
        return np.linalg.inv(self.hand(f)) @ self.world(f) @ self.c1


# ------------------------------------------------------------------------------------------------ the animator's pass
def flights(rg, tr, air, fps):
    return [Flight(rg, tr, a, fps) for a in air]


def _samples(a, frames, step=STEP):
    """the frames a flight is written on: every `step`, and just beside the release and the catch"""
    f0, fe = float(a["from"]), end(a, frames)
    out = set(np.round(np.arange(math.floor(f0 / step) * step + step, fe - 1e-6, step), 4).tolist())
    if a.get("to") is None:                  # a throw: the arm whips on through the first frames while the prop, still its child, flies straight
        out |= set(np.round(np.arange(f0 + EDGE, min(f0 + 7, fe) - 1e-6, EDGE), 4).tolist())
    for e in [f0] + ([float(a["to"])] if a.get("to") is not None else []):
        out |= {round(e - EDGE, 4), round(e, 4), round(e + EDGE, 4)}
    return sorted(f for f in out if f0 < f < fe or abs(f - fe) < 1e-6)


def fly(P, keys, frames, loop, fps, air, log=None):
    """solved keys (each with its pose "T") -> the same keys with the prop on its flight, and a pose on every half frame of it"""
    info = []
    for a in air:
        entries = [{"f": k["f"], "interp": k.get("interp", "hermite"), "tags": k["tags"], "pose": {p: C.pose_entry(T) for p, T in k["T"].items()}}
                   for k in keys]
        tr = C.Track({"id": "air", "fps": fps, "frames": frames, "loop": loop, "rigs": {P.rig: {"keys": entries}}}, P.rig)
        fl = Flight(P.rg, tr, a, fps)
        fe = end(a, frames)
        have = [k["f"] for k in keys]
        for k in keys:
            if fl.f0 < k["f"] < fe or (fl.f1 is None and k["f"] > fl.f0):
                k["T"][fl.part] = fl.transform(k["f"])
        for f in _samples(a, frames):
            if min(abs(f - h) for h in have) >= 0.12:
                T = tr.pose(f)
                T[fl.part] = fl.transform(f)
                keys.append({"f": f, "pose": {}, "tags": ["ik", "air"], "interp": "hermite", "T": T})
                have.append(f)
        keys.sort(key=lambda k: k["f"])
        info.append(fl.info)
        if log:
            i = fl.info
            log("air: thrown at frame %g, %g studs/s" % (i["from"], i["speed"]) if i.get("throw") else
                "air: let go at %g, %.2f turns (%.0f deg a frame), %.1f studs up at %.1f, caught at %g, in the grip at %g" % (
                    i["from"], i["turns"], i["turn_a_frame"], i["apex"], i["apex_frame"], i["to"], i["settle"]))
    return keys, info


def reapply(clip, rig_list=None):
    """a clip whose body poses changed (af fix, af edit): the prop flies again from where the hands are now. Changes the keys in
    place; returns the rigs it touched"""
    air, out = spans(clip), []
    for rig in (rig_list or sorted(clip["rigs"])) if air else []:
        rg, tr = C.checked_rig(clip, rig), C.Track(clip, rig)
        frames = C.meta(clip, rig)["frames"]
        for a in air:
            fl = Flight(rg, tr, a, clip["fps"])
            fe = end(a, frames)
            for k in clip["rigs"][rig]["keys"]:
                if fl.f0 < float(k["f"]) < fe or (fl.f1 is None and float(k["f"]) > fl.f0):
                    k["pose"][fl.part] = C.pose_entry(fl.transform(float(k["f"])))
        out.append(rig)
    return out


# ------------------------------------------------------------------------------------------------ for the gates and the renders
def in_hand(clip, anim):
    """the sampled clip with every flying prop put back in its last grip: what the hands and the body do, judged without the prop
    flying off (grip, strike phases, edge, swing and jitter of the tool). A prop turning in the fist after a catch keeps its place
    (the gap is still judged) and loses only its turn."""
    air = spans(clip)
    if not air:
        return anim
    out = dict(anim, joints=dict(anim["joints"]))
    fps = float(anim["fps"])
    for a in air:
        J = out["joints"].get(a["part"])
        if J is None:
            continue
        t = np.asarray(J["t"], float) * fps
        pos, quat = [list(p) for p in J["pos"]], [list(q) for q in J["quat"]]
        f0, f1, fe = float(a["from"]), a.get("to"), end(a, anim["source_frames"])
        i0 = int(np.argmin(np.abs(t - f0)))
        ie = int(np.argmin(np.abs(t - fe))) if f1 is not None else i0
        for i, f in enumerate(t):
            if f1 is not None and float(f1) - 1e-6 <= f < fe - 1e-6:
                quat[i] = list(quat[ie])                                          # caught: still turning in the fist
            elif f0 + 1e-6 < f and (f1 is None or f < float(f1) - 1e-6):
                pos[i], quat[i] = list(pos[i0]), list(quat[i0])                   # in the air
        out["joints"][a["part"]] = dict(J, pos=pos, quat=quat)
    return out


def path_error(clip, rig, step=0.25):
    """how true the clip's flying props are, every `step` frames: their distance (studs, of the balance point) and turn (degrees) from
    the flight the hands give now, and once caught the grip point's gap from the fist -> {"pos", "rot", "at", "gap", "gap_at",
    "flights"}. The joint carries the prop from the hand, so the hand's smallest turn moves a far prop a lot: past GONE studs from the
    hand (a throw on its way down the lane) the distance counts in proportion, as an angle would"""
    rg, tr = C.checked_rig(clip, rig), C.Track(clip, rig)
    frames = C.meta(clip, rig)["frames"]
    out = {"pos": 0.0, "rot": 0.0, "at": None, "gap": 0.0, "gap_at": None, "flights": []}
    for a in spans(clip):
        fl = Flight(rg, tr, a, clip["fps"])
        out["flights"].append(fl.info)
        for f in np.arange(fl.f0, end(a, frames) + 1e-6, step):
            W, T = fl.world(f), tr.transform(fl.part, f)
            V = fl.hand(f) @ T @ np.linalg.inv(fl.c1)
            dp, dr = float(np.linalg.norm(((V - W) @ fl.bal)[:3])), RG.angle_deg(V[:3, :3], W[:3, :3])
            dp /= max(1.0, float(np.linalg.norm(W[:3, 3] - fl.hand(f)[:3, 3])) / GONE)
            if dp > out["pos"] or out["at"] is None:
                out["pos"], out["at"] = dp, round(float(f), 2)
            out["rot"] = max(out["rot"], dr)
            if fl.f1 is not None and f >= fl.f1 - 1e-6 and float(np.linalg.norm(T[:3, 3])) > out["gap"]:
                out["gap"], out["gap_at"] = float(np.linalg.norm(T[:3, 3])), round(float(f), 2)
    return out


def state(clip, f):
    """{part: "air" | "turning"} at frame f: flying, or caught and still turning in the fist"""
    out = {}
    for a in spans(clip):
        f0, f1 = float(a["from"]), a.get("to")
        if f > f0 + 1e-6 and (f1 is None or f < float(f1) - 1e-6):
            out[a["part"]] = "air"
        elif f1 is not None and float(f1) - 1e-6 <= f < float(a.get("settle", f1)) - 1e-6:
            out[a["part"]] = "turning"
    return out


GONE = 6.0              # studs: a thrown prop this far from where it was let go is out of the picture (the game flies its own from there)


def in_view(clip, W, f):
    """the pose W without a thrown prop that has left: an orthographic camera would show it as large as in the hand, in front of the
    character, all the way down the lane"""
    for a in spans(clip):
        if a.get("to") is None and f > float(a["from"]) + 1e-6 and a["part"] in W:
            if float(np.linalg.norm(np.asarray(a["velocity"], float))) * (f - float(a["from"])) / float(clip["fps"]) > GONE:
                W = {p: M for p, M in W.items() if p != a["part"]}
    return W


def tops(clip, rig):
    """the highest point (root space) a tossed prop's parts reach: the pictures make room for it. None without a toss"""
    air = [a for a in spans(clip) if a.get("to") is not None]
    if not air or rig not in clip["rigs"]:
        return None
    rg, tr = C.checked_rig(clip, rig), C.Track(clip, rig)
    parts = (rg.get("prop") or {}).get("parts", [])
    hi = -math.inf
    for a in air:
        fl = Flight(rg, tr, a, clip["fps"])
        r = max([float(np.linalg.norm(np.asarray(q["size"], float) / 2)) + (0.0 if q["name"] == fl.part else
                 float(np.linalg.norm(JC.cf(q.get("cf", [0, 0, 0]))[:3, 3] - fl.bal[:3]))) for q in parts
                 if q["name"] == fl.part or q.get("with", "Handle") == fl.part] or [0.5])
        hi = max(hi, float(fl.p0[1] + fl.info["apex"] + r))
    return hi
