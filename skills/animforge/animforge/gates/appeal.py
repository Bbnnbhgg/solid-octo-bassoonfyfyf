"""The appeal gate: the shared vendor\\baker\\appeal_check.py (docs/RULES.md "Appeal": rules are limits, staying clean by barely moving is
a FAIL), read the way a clip is meant. The shared items were written for hard landings and whole-body clips, so two readings are added
here (both from clips the owner approved on 2026-12-22 that the plain items fail):

- An ORDINARY LANDING (Land, Land_Game: not named hard / heavy / slam / crash) is not a hard landing. It still has to drop: LIGHT_LAND
  studs, held LIGHT_HOLD frames. A spec that sets "appeal_kind": "land" asks for the hard one.
- A clip for PART OF THE BODY (attribute UpperBody: LandMove's arms and head play on top of the running gait) is judged on what it moves:
  its legs, body drop and outline are the gait's. The part it does animate has to move PART_MOVES degrees somewhere.
"""
import os

import numpy as np

from .limits import HARD_LANDING, LEG_JOINT, LIGHT_HOLD, LIGHT_LAND, PART_MOVES
import joint_check as JC  # noqa: E402
import rules_check as RC  # noqa: E402

FILE = os.path.join(os.path.dirname(os.path.abspath(RC.__file__)), "appeal_check.py")
NOT_ITS_OWN = ("weight", "impact", "contrast", "overlap")      # items about the whole body


def _land(AC, rg, anim, a):
    """the ordinary landing's impact item: how far the body drops under standing and how long it stays there"""
    body = AC.N[rg["rig"]]["body"]
    n = int(round(anim["length"] * anim["fps"]))
    y = np.array([JC.pose(rg, anim, i / AC.PER_FRAME / anim["fps"])[body][1, 3] for i in range(n * AC.PER_FRAME + 1)])
    drop = float(JC.pose(rg, AC.rest_anim(), 0.0)[body][1, 3] - y.min())
    run = best = 0
    for v in y <= y.min() + 0.1 * max(drop, 1e-6):
        run = run + 1 if v else 0
        best = max(best, run)
    need, hold = LIGHT_LAND[rg["rig"]], best / AC.PER_FRAME
    a["items"]["impact"] = {"ok": bool(drop >= need and hold >= LIGHT_HOLD), "text": "an ordinary landing: the %s %.2f studs under standing "
                            "and stay down %.1f frames (want %g+ and %g+; a hard landing %g+ and %d+)" % (
                                "hips drop" if rg["rig"] == "R15" else "chest drops", drop, hold, need, LIGHT_HOLD,
                                AC.LAND_DROP[rg["rig"]], AC.LAND_HOLD)}


def _part(AC, rg, anim, a):
    """a part-body clip: frozen counts the joints it is for, and one of them has to move"""
    n = int(round(anim["length"] * anim["fps"]))
    t = np.arange(n * 2 + 1) / 2 / anim["fps"]
    rng = {}
    for j in rg["joints"]:
        if JC.kind(j) == "body" and not LEG_JOINT.search(j["name"]):
            R0 = AC.local_turn(rg, anim, j, t[0])
            rng[j["name"]] = max(float(AC.angle_between(R0, AC.local_turn(rg, anim, j, x))) for x in t)
    for k in NOT_ITS_OWN:
        if k in a["items"]:
            a["items"][k] = {"ok": None, "text": "not judged: the clip plays on top of another one, which moves the body (UpperBody)"}
    still = ["%s %.1f" % kv for kv in rng.items() if kv[1] < AC.FROZEN]
    name, most = max(rng.items(), key=lambda kv: kv[1])
    a["items"]["frozen"] = {"ok": not still and most >= PART_MOVES, "text": "%s; the most is %s, %.0f degrees (want %g+)" % (
        "no joint of its part frozen" if not still else "frozen: " + ", ".join(still), name, most, PART_MOVES)}


def appeal(clip, rg, anim):
    """the shared items for one rig as one gate: {"ok", "kind", "failed": [...], "lines": [...], "items": {...}}"""
    import appeal_check as AC                                            # (only here: its scipy takes a second to load)
    kind = clip.get("appeal_kind") or None
    name = clip.get("move") or clip.get("name") or anim.get("name") or ""      # "move": a starter's own name (library/starters.py), whatever the clip is called
    try:
        a = AC.measure(rg, dict(anim, name=name), kind)
        if a["kind"] == "land" and not kind and not HARD_LANDING.search(name):
            _land(AC, rg, anim, a)
        if (anim.get("attributes") or {}).get("UpperBody"):
            _part(AC, rg, anim, a)
    except Exception as e:  # noqa: BLE001  (a measure that crashes must show, not pass)
        return {"ok": False, "kind": kind, "failed": ["appeal_check failed: %s: %s" % (type(e).__name__, e)], "lines": [], "items": {}}
    failed = ["%s: %s" % (k, it["text"]) for k, it in a["items"].items() if it["ok"] is False]
    return {"ok": not failed, "kind": a["kind"], "failed": failed, "lines": AC.lines(a), "items": a["items"]}
