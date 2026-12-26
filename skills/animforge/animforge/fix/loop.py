"""The common-sense engine's loop (Phase 4 "on failure"): gates -> the fixers for what failed -> gates again, at most 3 rounds,
then whatever still fails is flagged with its reason. Only frames that fail change; a clip graded KEEP is never fixed.

NEVER CHANGE THE MOVE TO PASS A GATE (the owner, 2026-12-21): a fix may not move a hand, the head or the tool more than MOVE_CAP studs
off the clip's own path (measured after the limbs are put back on their joints, which only re-attaches them). A rig whose fix
would, keeps its keys as they were and reports the conflict with the counter-moves to try by hand: turn the chest more and the
arm less, step the feet, release the off hand where the video does.

    clip, report = fix(clip, rigs=["R15"], gates=None, rounds=3)
"""
import numpy as np

from ..core import clip as C
from ..gates import auto as G
from ..keypose import air as AIR
from . import dense as D, fixers as F
import joint_check as JC  # noqa: E402
import rules_check as RC  # noqa: E402

MOVE_CAP = {"hand": 0.4, "head": 0.3, "tool": 0.5}     # studs a fix may move each off the clip's own path, at any frame
COUNTER = ["turn the chest more and the arm less", "step the feet (a planted foot may move between contacts)",
           "release the off hand where the video does"]
HANDS = {"R6": {"hand R": ("Right Arm", (0.0, -1.0, 0.0)), "hand L": ("Left Arm", (0.0, -1.0, 0.0))},
         "R15": {"hand R": ("RightHand", (0.0, 0.0, 0.0)), "hand L": ("LeftHand", (0.0, 0.0, 0.0))}}

# the order fixes run in: each later one keeps what the earlier ones did (the feet always last, so a planted foot stays put)
ORDER = [
    ("joints", F.joints_zero),
    ("grip", F.grip_lock),
    ("limits", F.limits),
    ("penetration", F.arms_pushout),
    ("head", F.head_aim),
    ("jitter", F.dejitter),
    ("seam", F.seam_blend),
    ("feet", F.feet_clearance),
    ("feet", F.sink),
]
MOVES_LEGS = {"limits", "jitter", "seam", "penetration", "feet"}
CAN_FIX = {g for g, _ in ORDER} | {"air"}       # "air": the flight is flown again from the hands after every round
CONTACTS = ("FootL", "FootR", "Land")


def score(gates, failing):
    """how bad a round is: failing gates first, then how far over (jitter counts reversals)"""
    over = 0.0
    for k in failing:
        v, lim = gates[k].get("value"), gates[k].get("limit")
        try:
            over += float(v) / max(float(lim), 1e-3) if lim not in (None, 0, "2-4") else float(v or 1)
        except (TypeError, ValueError):
            over += 1.0
    return (len(failing), over)


def context(clip, rig):
    mt = C.meta(clip, rig)
    marks = mt["markers"]
    return {"rig": rig, "rg": C.checked_rig(clip, rig), "clip": clip, "fps": float(clip["fps"]),
            "gs": float((mt["attributes"] or {}).get("GroundSpeed") or 0.0),
            "hits": [float(m["frame"]) for m in marks if m["name"] == "Hit"],
            "contacts": [float(m["frame"]) for m in marks if m["name"] in CONTACTS]}


def path(clip, rig):
    """(sample frames, [{point: world xyz}]) of the hands, the head and the tool through the clip (the tool only while it is held: in
    the air, or still turning in the fist after a catch, its flight follows the hands and is not a move of its own)"""
    rg = C.checked_rig(clip, rig)
    anim = C.sample(clip, rig)
    k, t = RC.times_of(anim)
    tool = (rg.get("prop") or {}).get("tool")
    part = (tool or {}).get("part", "Handle")
    out = []
    for f, x in zip(k, t):
        W = JC.pose(rg, anim, x)
        pts = {name: (W[part] @ np.r_[off, 1.0])[:3] for name, (part, off) in HANDS[rig].items() if part in W}
        if "Head" in W:
            pts["head"] = W["Head"][:3, 3]
        if tool and part in W and part not in AIR.state(clip, float(f)):
            pts["tool"] = (W[part] @ np.r_[np.asarray(tool.get("head", (0, 0, -2.45)), float), 1.0])[:3]
        out.append(pts)
    return k, out


def move_change(before, after):
    """{hand / head / tool: {studs, frame, point, cap}}: how far the fix moved each off the clip's own path (the worst frame)"""
    (k, A), (_, B) = before, after
    worst = {}
    for i, (a, b) in enumerate(zip(A, B)):
        for name, pa in a.items():
            if name in b:
                d = float(np.linalg.norm(pa - b[name]))
                kind = name.split()[0]
                if d > worst.get(kind, (0.0, 0, ""))[0]:
                    worst[kind] = (d, int(k[i]), name)
    return {kind: {"studs": round(d, 3), "frame": f, "point": n, "cap": MOVE_CAP[kind]} for kind, (d, f, n) in worst.items()}


def baseline(clip, rig, step):
    """the clip's own move with its limbs back on their joints (re-attaching is a rule fix, not a change of the move)"""
    base = dict(clip, rigs=dict(clip["rigs"]))
    base["rigs"][rig] = dict(clip["rigs"][rig], keys=[dict(k) for k in clip["rigs"][rig]["keys"]])
    if not G.rig_gates(base, rig)["gates"]["joints"]["ok"]:
        frames, poses, _ = D.sample(base, rig, step=step)
        base["rigs"][rig]["keys"] = D.to_keys(base, rig, frames, F.joints_zero(context(base, rig), frames, poses))
    return path(base, rig)


def fix(clip, rigs=None, gates=None, rounds=3, log=None, step=0.5, allow_move_change=False):
    """fix what fails, round by round; returns (clip, report). The clip's keys of a fixed rig become dense (one every `step`).
    A rig whose fix changes the move (MOVE_CAP) keeps its keys unless allow_move_change (the owner's call)."""
    log = log or (lambda *a: None)
    report = {}
    allow = set(clip.get("allow", []))
    for rig in rigs or sorted(clip["rigs"]):
        before_keys = [dict(k) for k in clip["rigs"][rig]["keys"]]
        before = baseline(clip, rig, step)
        hist, failing, best = [], [], None
        for rnd in range(rounds + 1):
            res = G.rig_gates(clip, rig, allow)
            failing = [k for k, v in res["gates"].items() if not v["ok"] and not v.get("accepted") and (gates is None or k in gates)]
            hist.append({"round": rnd, "failing": {k: res["gates"][k]["value"] for k in failing}})
            sc = score(res["gates"], failing)
            if best is None or sc < best[0]:
                best = (sc, rnd, [dict(k) for k in clip["rigs"][rig]["keys"]], failing)
            fixable = [k for k in failing if k in CAN_FIX]
            if not fixable or rnd == rounds:
                break
            log("%s round %d: fixing %s" % (rig, rnd + 1, ", ".join(fixable)))
            ctx = context(clip, rig)
            frames, poses, _ = D.sample(clip, rig, step=step)
            for gate, fn in ORDER:
                if gate in fixable:
                    poses = fn(ctx, frames, poses)
            if set(fixable) & MOVES_LEGS and ctx["gs"] >= 0:
                poses = F.feet_lock(ctx, frames, poses)
            if clip.get("loop"):
                poses[-1] = {p: T.copy() for p, T in poses[0].items()}      # a cycle ends exactly where it starts
            clip["rigs"][rig]["keys"] = D.to_keys(clip, rig, frames, poses)
            AIR.reapply(clip, [rig])
        if best is not None and best[1] != len(hist) - 1:          # a later round made it worse: keep the best one
            clip["rigs"][rig]["keys"] = best[2]
            failing = best[3]
            log("%s: kept round %d (the best)" % (rig, best[1]))
        moved = move_change(before, path(clip, rig)) if len(hist) > 1 else {}
        over = {kd: v for kd, v in moved.items() if v["studs"] > v["cap"]}
        conflict = None
        if over and not allow_move_change:
            clip["rigs"][rig]["keys"] = before_keys
            failing = hist[0]["failing"] and list(hist[0]["failing"]) or failing
            conflict = {"moved": over, "gates": failing, "try": COUNTER,
                        "text": "%s: fixing %s would change the move (%s), so the keys stay as they were. The move wins: keep it and "
                                "try the counter-moves by hand: %s. (the owner can allow it: af fix --allow-move-change)" % (
                                    rig, ", ".join(failing) or "the gates", "; ".join("%s %.2f studs at frame %d (cap %.2f)" % (
                                        v["point"], v["studs"], v["frame"], v["cap"]) for v in over.values()), "; ".join(COUNTER))}
            log(conflict["text"])
        report[rig] = {"ok": not failing, "rounds": len(hist) - 1, "kept_round": best[1] if best else 0, "history": hist,
                       "still_failing": failing, "cannot_fix": [k for k in failing if k not in CAN_FIX], "move_change": moved,
                       "conflict": conflict}
    clip.setdefault("history", []).append({"step": "fix", "report": {r: {"ok": v["ok"], "rounds": v["rounds"], "still": v["still_failing"]}
                                                                    for r, v in report.items()}})
    return clip, report
