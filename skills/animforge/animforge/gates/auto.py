"""Automatic quality gates (Phase 4): every rule of docs/RULES.md a script can measure, with AnimForge's pass limits.

The measuring is Tools/baker/rules_check.py and appeal_check.py (vendor\baker)
plus AnimForge's own measures (measures.py, cycles.py); this module turns it all into gate rows that say what failed, where, why, and the
command that fixes or shows it. Limits: limits.py. What the owner accepted on one clip by name: accept.py.

    rows = run(clip)            -> {"ok", "rigs": {"R6": {"ok", "gates": {name: row}, "summary": {...}}}, "limits": LIMITS}

A row: {"ok", "value", "limit", "frames", "why", "fix", "info"} and, when there is something to say, "allowed" (what the row let pass and
why), "note" (fine for the gate, worth knowing), "warn" (a person has to look), "kept" (it fails and the move wins: the spec's reason) or
"accepted" (it fails and the owner accepted it on this clip). A rig passes when every row is ok, info or accepted.
"""
import os
import time

import numpy as np

from ..core import clip as C
from ..keypose import air as AIR
from . import accept, appeal as AP, cycles, limits, measures
from .appeal import appeal
from .limits import AIM, CONTACT_MARKERS, LEG_JOINT, LIMITS, STRIKE_MARKERS
from .measures import (allowances, bake_check, edge_side, feet_contacts, grip_through, hip_crease, hold_check, measured, pops,
                       turning_in_fist)
import joint_check as JC  # noqa: E402
import rules_check as RC  # noqa: E402


def _row(ok, value=None, limit=None, frames="", why="", fix="", info=False):
    return {"ok": bool(ok), "value": value, "limit": limit, "frames": frames, "why": why, "fix": fix, "info": info}


def frame_marks(clip, rig):
    """(per frame the rules failing there, per frame the parts to outline red), for the sheets and the comparison videos: the shared
    view4.frame_flags with AnimForge's own reading (near-joint creases, props in the air, jitter and foot slide as the gates judge
    them, and what the clip's "allow" list lets it do)"""
    import view4 as V4
    allow = set(clip.get("allow", []))
    rg, anim = C.checked_rig(clip, rig), C.sample(clip, rig)
    m, _ = measured(clip, rg, anim, allow)
    hip_crease(rg, anim, m["clip"])
    turning_in_fist(clip, rg, m["clip"])
    flags, red = V4.frame_flags(m, RC.summarize(m))
    marks = rig_gates(clip, rig, allow)["marks"]
    for i, fl in enumerate(flags):
        fl -= {"jitter", "feet"} | ({"lean"} if allow & {"lean", "limits"} else set()) | ({"limits"} if "limits" in allow else set())
        fl |= {k for k in ("jitter", "feet") if i in marks.get(k, ())}
    return flags, red


def look_marks(clip, rig):
    """the shared checker's two warnings for the sheet: (their texts, the whole frames they are on)"""
    q = RC.look(C.checked_rig(clip, rig), C.sample(clip, rig))
    fr = {int(f) for f, a, b in zip(q["frames"], q["tilt"], q["step"]) if a > RC.WARN_TILT or b > RC.WARN_STEP}
    return RC.looks(q)["list"], fr


def shared_lines(clip, rig):
    """the shared checkers' one-line grades for one rig (rules_check + appeal_check): no AnimForge
    allowance. They know no prop in the air, so they read it where measured() does (overlaps where it flies, the rest in the grip)"""
    import appeal_check as AC
    rg = C.checked_rig(clip, rig)
    anim = C.sample(clip, rig)
    m, held = measured(clip, rg, anim)
    note = ["(the prop leaves the hand: overlaps judged in the air, grip and strike as if it stayed in the fist)"] if held is not anim else []
    try:
        ap = AC.lines(AC.measure(rg, dict(held, name=clip.get("move") or clip.get("name") or held.get("name")), clip.get("appeal_kind") or None))
    except Exception as e:  # noqa: BLE001
        ap = ["appeal_check failed: %s: %s" % (type(e).__name__, e)]
    return RC.summary_lines(m) + ap + note


# ------------------------------------------------------------------------------------------------ the rows, a family at a time
def _overlap_row(clip, rig, rg, anim, m, fixcmd):
    """penetration: (row, the allowances used, [(pair, depth)] over the limit)"""
    hip_crease(rg, anim, m["clip"])
    turning = turning_in_fist(clip, rg, m["clip"])
    alw = allowances(rg, anim, m["clip"], m)
    lim = LIMITS["penetration"]
    depth = [(r["depth"], r["frame"], r["pair"]) for r in m["clip"]]
    over = [f for d, f, _ in depth if d > lim]
    wd = max(depth) if depth else (0.0, 0, "")
    row = _row(not over, round(wd[0], 3), lim, JC.spans(over),
               "" if not over else "%s inside each other (%.2f studs at frame %d)" % (wd[2].replace("/", "and"), wd[0], wd[1]),
               fixcmd("penetration") if over else "")
    frames = lambda rows: JC.spans(sorted({r["frame"] for r in rows}))
    said = ["the caught prop turning in its own fist: frames %s" % JC.spans(turning) if turning else "",
            "two-handed hold, hidden from all 4 views: frames %s" % frames(alw["hold"]) if alw["hold"] else "",
            "crease, hidden from all 4 views: frames %s" % frames(alw["crease"]) if alw["crease"] else ""]
    if any(said):
        row["allowed"] = "; ".join(filter(None, said))
    if alw["seen"] and over:
        row["why"] += " (allowance refused where a view sees the seam: frames %s)" % frames(alw["seen"])
    aim = [f for d, f, _ in depth if AIM["penetration"] < d <= lim]
    if aim:
        d, f, p = max(x for x in depth if x[0] <= lim)
        row["note"] = "deeper than AnimForge's own aim of %g: %s %.2f studs at frame %d (over it on %d frames); the shared limit is %g" % (
            AIM["penetration"], p.replace(" / ", " and "), d, f, len(aim), lim)
    pairs = {}
    for r in m["clip"]:
        for p, d in r["all"].items():
            if d > lim:
                pairs[p] = max(pairs.get(p, 0.0), d)
    return row, alw, sorted(pairs.items(), key=lambda kv: -kv[1])


def _tool_rows(clip, rig, rg, anim, held, s, kind, fixcmd):
    """the held tool: floor, edge side, grip, flight, two-handed hold, edge, strike phases"""
    g = {}
    fl = s.get("floor")
    if fl and fl["from"] is None:
        g["tool_floor"] = _row(True, None, None, info=True)
        g["tool_floor"]["allowed"] = "not judged: %s" % fl["why"]
    elif fl:
        g["tool_floor"] = _row(fl["ok"], fl["depth"] if not fl["ok"] else max(0.0, round(-fl["low"], 3)), LIMITS["tool_floor"], fl["frames"],
                               "" if fl["ok"] else "the %s goes %.2f studs into the floor at frame %g (%s)" % (
                                   (rg.get("prop") or {}).get("name", "tool"), fl["depth"], fl["worst_frame"], fl["worst_part"]),
                               "" if fl["ok"] else "lift the tool: the move stays, the body or arm carries it higher (af edit); a blow meant "
                               "for the ground gets a GroundHit marker (the spec tag ground_hit)")
        if fl["ground"]:
            g["tool_floor"]["allowed"] = "; ".join("GroundHit at %g: in the ground on %g-%g, up to %.2f studs" % (
                x["hit"], x["from"], x["to"], x["depth"]) for x in fl["ground"])
    es = edge_side(rg, held)
    if es:
        bad = es["median"] > LIMITS["edge_side"]
        g["edge_side"] = _row(not bad, es["median"], LIMITS["edge_side"], JC.spans(es["back"]),
                              "" if not bad else "the back of the blade leads the sweep (the edge faces %.0f deg away from the "
                              "motion; want under %.0f)" % (es["median"], LIMITS["edge_side"]),
                              "" if not bad else "roll the tool in the fist so the edge faces the sweep (the grip turn, not the swing)")
    if "grip" in s:
        gp = s["grip"]
        g["grip"] = _row(gp["ok"] and gp["gap_max"] <= LIMITS["grip"], gp["gap_max"], LIMITS["grip"], gp["frames"],
                         "" if gp["ok"] else "; ".join("frame %d: %s" % (i, ", ".join(w)) for i, w in gp["examples"]), fixcmd("grip"))
    if held is not anim:
        pe = AIR.path_error(clip, rig)
        ok = pe["pos"] <= LIMITS["air_pos"] and pe["rot"] <= LIMITS["air_rot"] and pe["gap"] <= LIMITS["grip"]
        g["air"] = _row(ok, round(pe["pos"], 3), LIMITS["air_pos"], str(pe["at"]), "" if ok else
                        "the prop leaves its true flight (%.2f studs, %.0f deg at frame %s)%s" % (pe["pos"], pe["rot"], pe["at"],
                            "" if pe["gap"] <= LIMITS["grip"] else "; caught %.2f studs off the fist at %s" % (pe["gap"], pe["gap_at"])),
                        "" if ok else "af fix %s --gate air   (flies it again from where the hands are)" % clip["id"])
        g["air"]["flights"] = pe["flights"]
        g["grip"]["allowed"] = "judged only while it is held (in the air %s)" % ", ".join(
            "%g-%s" % (a["from"], "%g" % a["to"] if a.get("to") is not None else "the end") for a in clip["air"])
    hs = (clip.get("holds") or {}).get(rig)
    if hs:
        h = hold_check(clip, rig, hs)
        ok = h["gap"] <= LIMITS["grip"]
        g["hold"] = _row(ok, h["gap"], LIMITS["grip"], JC.spans(h["over"]), "" if ok else
                         "the %s hand leaves the shaft (%.3f studs at frame %s)" % ({"L": "left", "R": "right"}[h["side"]], h["gap"], h["at"]),
                         fixcmd("hold"))
    if "edge" in s:
        e = s["edge"]
        g["edge"] = _row(e["ok"], round(e["flat_max_strike"], 1), 45, e["flat_strike"] or e["pommel_fast"],
                         "" if e["ok"] else "the flat side or the pommel leads the strike", fixcmd("edge"))
    if "phases" in s and kind == "other":             # a Release that is no strike (a toss): there is no strike to time
        g["phases"] = _row(True, None, None, info=True)
        g["phases"]["allowed"] = "not a strike"
    elif "phases" in s:
        p = s["phases"]
        g["phases"] = _row(p["ok"], p["strike_frames"], "2-4", p["strike"],
                           "" if p["ok"] else "strike %d frames (2-4), wind-up %d, Hit %+d after the strike" % (
                               p["strike_frames"], p["windup_frames"], p["hit_after_strike"]), fixcmd("phases"))
    return g


def _limit_rows(rg, m, s, allow, fixcmd):
    """joint limits and the head's aim"""
    lim_ok = s["limits"]["ok"] or "limits" in allow
    if not s["limits"]["ok"] and "lean" in allow and set(s["limits"]["over"]) <= {"lean"}:
        lim_ok = True
    worst = sorted(s["limits"]["over"].items(), key=lambda kv: -(kv[1]["worst"] - kv[1]["limit"]))
    g = {"limits": _row(lim_ok, s["limits"]["lean_max"], None, ", ".join("%s %s" % (k, v["frames"]) for k, v in worst[:3]),
                        "; ".join("%s %s (limit %s)" % (k, v["worst"], v["limit"]) for k, v in worst[:3]),
                        fixcmd("limits") if not lim_ok else "")}
    if lim_ok and not s["limits"]["ok"]:
        g["limits"]["allowed"] = "the move calls for it (%s): %s" % (", ".join(sorted(allow & {"lean", "limits"})), "; ".join(
            "%s %s (limit %s) frames %s" % (k, v["worst"], v["limit"], v["frames"]) for k, v in worst))
    g["head"] = _row(s["head"]["ok"], s["head"]["worst"], RC.LIMITS["facing"], s["head"]["frames"],
                     "" if s["head"]["ok"] else "the head turns away from where the character goes or attacks", fixcmd("head"))
    if m["spin"]:
        g["head"]["allowed"] = "a spin: frames %s judged against the torso, which faces away" % JC.spans(m["spin"])
    return g


def _feet_row(rg, anim, fixcmd):
    """(row, the contact spans): planted feet neither slide nor sink, from the frame the clip plays on the floor"""
    start, why = RC.on_floor_from(anim)
    if start is None:
        row = _row(True, None, None, info=True)
        row["allowed"] = "not judged: %s" % why
        return row, []
    fc = feet_contacts(rg, anim, start=start)
    w = fc["worst"]
    slide_ok, sink_ok = w["slide"] <= LIMITS["foot_slide"], fc["sink"] <= LIMITS["foot_sink"]
    row = _row(slide_ok and sink_ok, round(w["slide"], 3), LIMITS["foot_slide"], w["frames"],
               ("" if slide_ok else "%s slides %.2f studs while planted" % (w["part"], w["slide"])) +
               ("" if sink_ok else " sinks %.2f under the floor at %s" % (fc["sink"], fc["sink_frame"])),
               fixcmd("feet") if not (slide_ok and sink_ok) else "")
    row["sink"] = round(fc["sink"], 3)
    if start:
        row["allowed"] = "judged from frame %g (%s)" % (start, why)
    return row, fc["spans"]


def _jitter_row(clip, rig, rg, anim, held, m, fixcmd):
    """(row, the frames to mark): direction reversals (a loop: snaps and wobbles) and pops"""
    marks = C.meta(clip, rig)["markers"]
    hits = [float(mk["frame"]) for mk in marks if mk["name"] in STRIKE_MARKERS]
    # a foot strike is an impact like a hit: the legs may reverse (or pop) there (Rule 6 "except at hit"); arms, torso and head may not
    contacts = [float(mk["frame"]) for mk in marks if mk["name"] in CONTACT_MARKERS]
    loop = bool(anim.get("loop"))
    n = int(round(anim["length"] * anim["fps"]))
    pp, spared = pops(rg, held, hits, contacts, loop)
    said = []
    if loop:                  # a cycle: snaps and wobbles, resampled evenly round the loop (gates/cycles.py says why)
        cy = cycles.smooth(rg, held, hits, contacts, LEG_JOINT)
        rev = cy["snaps"] + cy["wobbles"]
        if not RC.fast_cycle(clip.get("move") or clip.get("name") or anim.get("name"), n, True):      # a slow loop's tool has no excuse to turn back sharply
            rev = [r for r in rev if not r["part"].startswith("tool")] + [r for r in m["smooth"] if r["part"].startswith("tool")]
        eased = cy["raw"] - len(cy["snaps"])
        what = "%d snaps, %d wobbles" % (len(cy["snaps"]), len(cy["wobbles"]))
        if eased > 0:
            said.append("%d smooth turnarounds of a fast cycle (under half the joint's top speed) or leg turns at foot strikes" % eased)
    else:
        rev = [r for r in m["smooth"] if not (LEG_JOINT.search(r["part"]) and any(abs(r["frame"] - c) <= 2 for c in contacts))]
        what = "%d direction reversals" % len(rev)
        if len(m["smooth"]) > len(rev):
            said.append("%d leg reversals at foot contacts (impacts, like a hit)" % (len(m["smooth"]) - len(rev)))
    for why in dict.fromkeys(p["why"] for p in spared):
        said.append("fast turns, %s: %s" % (why, ", ".join(sorted({"%s %d" % (p["joint"], p["frame"]) for p in spared if p["why"] == why}))))
    ok = not rev and not pp
    bad = filter(None, [JC.spans(sorted({int(r["frame"]) for r in rev})), JC.spans(sorted({p["frame"] for p in pp}))])
    row = _row(ok, len(rev) + len(pp), 0, ", ".join(bad), "" if ok else "%s (%s)%s" % (
        what, ", ".join(sorted({r["part"] for r in rev}))[:80],
        ", %d pops (%s)" % (len(pp), ", ".join("%s %.0f deg at %d" % (p["joint"], p["deg"], p["frame"]) for p in pp[:3])) if pp else ""),
        fixcmd("jitter") if not ok else "")
    if said:
        row["allowed"] = "; ".join(said)
    nf = max(1, int(m["frames"]))
    return row, sorted({int(r["frame"]) % nf for r in rev} | {int(p["frame"]) % nf for p in pp})


def rig_gates(clip, rig, allow=(), baked=None):
    cid = clip["id"]
    rg = C.checked_rig(clip, rig)
    anim = C.sample(clip, rig)
    t0 = time.time()
    allow = set(allow)
    m, held = measured(clip, rg, anim, allow)
    through = grip_through(rg)
    for r in m["clip"] if through else []:   # a shaft that runs through the fist overlaps the hand holding it by design
        r["all"] = {p: d for p, d in r.get("all", {}).items() if p not in through}
        measures._worst(r)
    s = RC.summarize(m)
    from ..fix.loop import CAN_FIX
    fixcmd = lambda gate: ("af fix %s --rig %s --gate %s" % (cid, rig, gate) if gate in CAN_FIX else
                           "change the key poses in its spec by hand, then: af key <spec>   (af fix can't do %s)" % gate)
    show = lambda fr: "af review %s --rig %s --frame %s" % (cid, rig, str(fr).split("-")[0].split(",")[0] or 0)

    g = {}
    joints_ok = m["joint_gap"] <= LIMITS["joints"]
    g["joints"] = _row(joints_ok, round(m["joint_gap"], 3), LIMITS["joints"],
                       why="" if joints_ok else "a limb or the head moves off its joint (only the root may move)", fix=fixcmd("joints"))
    g["penetration"], alw, over = _overlap_row(clip, rig, rg, anim, m, fixcmd)
    ap = appeal(clip, rg, held)
    tool = _tool_rows(clip, rig, rg, anim, held, s, ap["kind"], fixcmd)
    g.update({k: tool.pop(k) for k in ("tool_floor", "edge_side") if k in tool})
    g["appeal"] = _row(ap["ok"], len(ap["failed"]), 0, "", "" if ap["ok"] else ("%s: " % ap["kind"]) + "; ".join(ap["failed"])[:400],
                       "" if ap["ok"] else "make the move bigger, not cleaner: af review %s (and the spec / beats)" % cid)
    g.update(_limit_rows(rg, m, s, allow, fixcmd))
    g["feet"], spans = _feet_row(rg, anim, fixcmd)
    g["jitter"], jit = _jitter_row(clip, rig, rg, anim, held, m, fixcmd)
    if anim.get("loop"):
        se = s["seam"] = cycles.seam(rg, anim)
        g["seam"] = _row(se["ok"], se["jump"], LIMITS["seam_jump"], "0", "" if se["ok"] else
                         "the loop hitches at %s (jump %s deg, speed change %s deg/frame where the frames next to the seam change by %s, "
                         "the other side half a cycle on by %s and the joint typically by %s; allowed %s)" % (
                             se["joint"], se["jump"], se["speed_change"], se["neighbours"], se.get("other_side", 0), se.get("typical", 0),
                             se["allowed"]), fixcmd("seam") if not se["ok"] else "")
    g.update(tool)
    if baked is not None:
        b = bake_check(clip, rig, baked)
        g["bake"] = _row(b["ok"], b["pos"], LIMITS["bake_pos"], "%s" % (b["at"][0] if b["at"] else ""),
                         "" if b["ok"] else "the baked KeyframeSequence is %.3f studs / %.2f deg off the curves" % (b["pos"], b["rot"]),
                         "af bake %s" % cid)
    lk = s.get("look")
    if lk:                    # the shared checker's two warnings (2026-12-22): never a FAIL, and no clip is changed because of one
        g["look"] = _row(True, "head %.0f deg, body %.2f" % (lk["tilt"], lk["step"]), None, info=True)
        if lk["list"]:
            g["look"]["warn"] = "; ".join(lk["list"])
    for k, why in (clip.get("conflicts") or {}).items():       # the move wins over the gate: it still fails, with the reason beside it
        if k in g and not g[k]["ok"]:
            g[k]["kept"] = why if isinstance(why, str) else (why.get(rig) or why.get("why", ""))
    accept.apply(clip, rig, g, over, [k for k, it in ap["items"].items() if it["ok"] is False])
    passes = lambda r: r["ok"] or r.get("info") or r.get("accepted")
    # per frame, what the gates call jitter and foot slide (the sheet marks these, not rules_check's raw per-sample rows)
    nf = max(1, int(m["frames"]))
    marks = {"jitter": jit, "feet": sorted({int(f) % nf for _, a, b, sl in spans if sl > LIMITS["foot_slide"] for f in np.arange(a, b + 0.5, 0.5)})}
    return {"ok": all(passes(r) for r in g.values()), "gates": g, "summary": s, "time": round(time.time() - t0, 2), "frames": m["frames"],
            "marks": marks, "appeal": ap["lines"], "allowances": alw,
            "first_fail": next(({"gate": k, **v} for k, v in g.items() if not passes(v)), None), "show": show(0)}


_CODE = {}


def code_version():
    """a fingerprint of the code that judges (this folder and the shared rules_check / appeal_check / joint_check): a stored gate
    result made by other code is stale and must be run again (a gate change never edits a stored gates.json)"""
    import hashlib
    files = (__file__, limits.__file__, measures.__file__, AP.__file__, accept.__file__, cycles.__file__, AIR.__file__, RC.__file__,
             AP.FILE, JC.__file__)
    key = tuple((f, os.path.getmtime(f)) for f in files)
    if _CODE.get("key") != key:
        h = hashlib.sha1()
        for f in files:
            with open(f, "rb") as fh:
                h.update(fh.read())
        _CODE.update(key=key, v=h.hexdigest()[:12])
    return _CODE["v"]


def stale(res, version=None):
    """True when a stored gate result (gates.json or the manifest summary) is not this code's verdict on that version"""
    return not res or (version is not None and res.get("version") != version) or res.get("code") != code_version()


def run(clip, rig_list=None, allow=None, baked=None):
    """every gate on every rig of the clip"""
    allow = set(allow or clip.get("allow", []))
    out = {"clip": clip["id"], "version": clip.get("_version"), "limits": LIMITS, "rigs": {}, "when": C.now(), "code": code_version()}
    for rig in rig_list or sorted(clip["rigs"]):
        out["rigs"][rig] = rig_gates(clip, rig, allow, (baked or {}).get(rig))
    out["ok"] = all(r["ok"] for r in out["rigs"].values())
    rows = [(rig, k, v) for rig, r in out["rigs"].items() for k, v in r["gates"].items()]
    out["fails"] = [dict({"rig": rig, "gate": k, "frames": v["frames"], "why": v["why"], "fix": v["fix"]}, **({"kept": v["kept"]} if v.get("kept") else {}))
                    for rig, k, v in rows if not v["ok"] and not v.get("accepted")]
    out["accepted"] = [{"rig": rig, "gate": k, "frames": v["frames"], "why": v["why"], "accepted": v["accepted"]}
                       for rig, k, v in rows if v.get("accepted")]
    out["warnings"] = [{"rig": rig, "gate": k, "text": v["warn"]} for rig, k, v in rows if v.get("warn")]
    return out


def lines(res):
    """one line per gate per rig, for the terminal"""
    acc, warn = res.get("accepted") or [], res.get("warnings") or []
    extra = [t for t in ("%d accepted by the owner by name" % len(acc) if acc else "", "%d to look at" % len(warn) if warn else "") if t]
    out = ["%s v%s  %s%s" % (res["clip"], res.get("version"), "PASS" if res["ok"] else "FAIL", "  (%s)" % ", ".join(extra) if extra else "")]
    for rig, r in res["rigs"].items():
        out.append("  %s  (%d frames, %.1f s)" % (rig, r["frames"], r["time"]))
        for k, v in r["gates"].items():
            val = v["value"] if v["value"] is not None else ""
            lim = (" (limit %s)" % v["limit"]) if v["limit"] not in (None, "") else ""
            bad = not v["ok"]
            out.append("    %-12s %-4s %s%s%s%s" % (k, "FAIL" if bad else "WARN" if v.get("warn") else "ok", val, lim,
                                                   ("  frames " + v["frames"]) if v["frames"] and bad else "",
                                                   ("  " + v["why"]) if v["why"] and bad else ""))
            pad = " " * 17
            if bad and v.get("accepted"):
                out.append(pad + "accepted on this clip: %s" % v["accepted"])
            elif bad and v.get("kept"):
                out.append(pad + "kept on purpose, the move wins: %s" % v["kept"])
            elif v.get("allowed") and k in ("limits", "head", "penetration", "tool_floor", "feet", "jitter"):
                out.append(pad + "allowed: %s" % v["allowed"])
            if v.get("note"):
                out.append(pad + "note: %s" % v["note"])
            if v.get("warn"):
                out.append(pad + "%s; a person has to look at it" % v["warn"])
    if not res["ok"]:
        f = next((f for f in res["fails"] if not f.get("kept")), res["fails"][0])
        out.append("  next: %s" % f["fix"])
    return out
