"""af check commands: gates, sheet, review, approve, reject, triage, rules."""
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor

from ..core import catalog, clip as C, paths
from ..core.errors import AFError
from ..gates import auto
from ..library import store
from . import table

RULE_PROPOSALS = os.path.join(paths.AF, "RULE_PROPOSALS.md")


def _rigs(a, clip):
    if not getattr(a, "rig", None) or a.rig == "both":
        return sorted(clip["rigs"])
    if a.rig not in clip["rigs"]:
        raise AFError("E_BAD_INPUT", "%s has no %s keys" % (clip["id"], a.rig), clip=clip["id"], fix="af show %s" % clip["id"])
    return [a.rig]


def run_gates(cid, version=None, rig_list=None, record=True):
    clip = C.load(cid, version)
    res = auto.run(clip, rig_list)
    if record and (version is None or int(version) == int(C.manifest(cid)["current"])):
        store.record_gates(cid, res)
    return res


def cmd_gates(a):
    cid = store.resolve(a.clip)
    clip = C.load(cid, a.version)
    res = auto.run(clip, _rigs(a, clip))
    if a.version is None or int(a.version) == int(C.manifest(cid)["current"]):
        store.record_gates(cid, res)
    nxt = [] if res["ok"] else [res["fails"][0]["fix"], "af sheet %s   (look at it before deciding)" % cid]
    out = {k: v for k, v in res.items() if k != "rigs"}
    out["rigs"] = {r: {"ok": v["ok"], "gates": v["gates"], "frames": v["frames"]} for r, v in res["rigs"].items()}
    out.update({"ok": res["ok"], "file": paths.rel(os.path.join(paths.clip_dir(cid), "gates.json")), "text": auto.lines(res), "next": nxt})
    return out


def make_sheet(cid, version=None, rig_list=None, columns=12):
    from ..render import sheets
    clip = C.load(cid, version)
    d = paths.clip_dir(cid)
    out = os.path.join(d, "sheet.png" if version is None else "sheet_v%03d.png" % int(version))
    sheets.contact_sheet(clip, out, rig_list, columns=columns)
    fs = os.path.join(d, "filmstrip.png")
    if version is None:
        sheets.filmstrip(clip, fs)
    return out


def cmd_sheet(a):
    cid = store.resolve(a.clip)
    clip = C.load(cid, a.version)
    out = make_sheet(cid, a.version, _rigs(a, clip), a.columns)
    return {"clip": cid, "sheet": paths.rel(out), "text": ["sheet: %s" % out, "Look at it: every red label is a failing rule at that frame."],
            "next": ["af review %s" % cid]}


REVIEW_PROMPT = """You are the AnimForge AI reviewer. Judge ONE clip as rendered motion, not numbers. Two questions decide it.

Clip: {cid} (v{v}) at {fps} fps, prop {prop}. {timing}.
Beat sheet: {beats}
Look at: {sheet} (4 angles: front, side, 3/4, back; the top row is the reference video at the same frames),
the comparison still {still} (reference | old | new at one moment) and the comparison videos (reference | old | new, 4 angles):
{video}
To watch a video as frames: "{ffmpeg}" -i <video.mp4> -vf fps=8 <a scratch folder>/f_%03d.png (then open the PNGs).
Gold examples of the same type (clips the owner approved; what good looks like here): {gold}
Rules: docs/RULES.md (the rules, "Life" and "Order of work"). The automatic gates said: {gates}.

Answer BEAT BY BEAT (the beat sheet's beats; without one, the clip's own phases), on both rigs:
  Q1 SAME MOVE as the reference? The same thing in every beat: each hand, the feet and legs, which way the body faces, the weapon;
     the same arc size and direction, the same steps, spins, jumps and hand releases. A different move that passes every rule is a NO.
  Q2 ALIVE? Weight (the body rises and drops), coil (hips and shoulders wind against each other), arc size, follow-through
     (things keep moving after the hit and settle), the legs take part. Clean but stiff, small or floaty is a NO.
The clip passes review only if BOTH answers are yes for every beat. Then record exactly one command:
  af review {cid} --by ai --same yes|no --alive yes|no --beats "<one line per beat: beat: same yes|no, alive yes|no, why>" --note "<the 1-3 things that matter most, with frames and rig>"
"""


def gold_examples(cid, m, most=5):
    """the Gold clips nearest to this one, with what to look at: the reviewer compares against what the owner approved. The same type first
    (another type is said), then the same prop, then the most shared tags; a pack's Game twin with the very same keys is left out"""
    from ..library import gold as GL
    tags, rows = set(m.get("tags") or []) - {"gold"}, []
    for gid in GL.gold_ids():
        g = C.manifest(gid)
        if gid == cid or (g.get("gold_info") or {}).get("twin_of"):
            continue
        same = g.get("type") == m.get("type")
        rows.append((-4 * same - 2 * (bool(m.get("prop")) and g.get("prop") == m.get("prop")) - len(tags & set(g.get("tags") or [])), gid, same))
    out = []
    for _, gid, same in sorted(rows)[:most]:
        d = paths.clip_dir(gid)
        out.append("%s%s: sheet %s%s" % (gid, "" if same else " (another type of move)", paths.rel(os.path.join(d, "sheet.png")),
                                         ", beats %s" % paths.rel(os.path.join(d, "beats_gold.md")) if os.path.exists(os.path.join(d, "beats_gold.md")) else ""))
    return out


def gates_said(g):
    """the gates' verdict in one line for the reviewer: what fails, what the owner accepted by name, what a person has to look at"""
    t = ["PASS" if g["ok"] else "FAIL " + ", ".join("%s %s" % (f["rig"], f["gate"]) for f in g["fails"])]
    t += ["accepted by the owner on this clip: %s %s" % (x["rig"], x["accepted"]) for x in g.get("accepted") or []]
    t += ["LOOK AT THIS YOURSELF: %s %s" % (w["rig"], w["text"]) for w in g.get("warnings") or []]
    return "; ".join(t)


def cmd_review(a):
    cid = store.resolve(a.clip)
    m = C.manifest(cid)
    r = store.review(cid)
    if a.by in ("ai", "agent") and (a.verdict or a.same or a.alive) and not (a.same and a.alive):
        raise AFError("E_BAD_INPUT", "the AI reviewer answers two questions: --same yes|no (same move as the reference?) and "
                      "--alive yes|no (weight, coil, arc size, follow-through, legs)", clip=cid,
                      fix='af review %s --by ai --same yes --alive no --beats "..." --note "..."' % cid)
    if a.same and a.alive:
        a.verdict = "pass" if (a.same == "yes" and a.alive == "yes") else "fail"
    if a.verdict:
        entry = {"by": a.by, "verdict": a.verdict, "note": a.note or "", "version": m.get("current"), "when": C.now()}
        if a.same:
            entry.update(same_move=a.same, alive=a.alive, beats=a.beats or "")
        r.setdefault("ai" if a.by == "ai" else "notes", []).append(entry)
        r.setdefault("history", []).append(entry)
        if a.by == "ai":
            r["ai_verdict"] = a.verdict
            r["status"] = "in_review" if a.verdict == "pass" else "ai_rejected"
        store.save_review(cid, r)
        return {"clip": cid, "review": r, "text": ["%s: %s review recorded (%s)" % (cid, a.by, a.verdict)],
                "next": ["af web   (the owner approves or rejects in the review screen)"] if a.verdict == "pass" else ["af fix %s" % cid]}
    # prepare the review packet: gates, sheet, prompt for the AI reviewer
    clip = C.load(cid)
    g = C.read_json(os.path.join(paths.clip_dir(cid), "gates.json"))
    if auto.stale(g, clip["_version"]):
        g = run_gates(cid)                   # made by other gate code (or another version): judge it again
    sheet = os.path.join(paths.clip_dir(cid), "sheet.png")
    if a.render or not os.path.exists(sheet) or os.path.getmtime(sheet) < os.path.getmtime(C.manifest_path(cid)) - 1:
        make_sheet(cid)
    from ..render import compare, sheets    # (lazy: the review packet is the only user here)
    vids = compare.videos(cid)
    side = os.path.join(paths.RENDERS, "beside", *cid.split("/"), cid.split("/")[-1] + "_beside.mp4")      # a matched clip: the reference through its own camera
    vids = ([side] if os.path.exists(side) else []) + list(vids)
    still = os.path.join(compare.out_dir(cid), cid.split("/")[-1] + "_still.png")
    gold = gold_examples(cid, m)
    from ..stages.beats import job_sheet
    own = os.path.join(paths.clip_dir(cid), "beats.json")
    bp = own if os.path.exists(own) else job_sheet(cid) or own          # a clip made from a video: its job's approved sheet
    bj = C.read_json(bp)
    bg = os.path.join(paths.clip_dir(cid), "beats_gold.md")
    beats = ("%s (%s)" % (paths.rel(bp), bj.get("status")) if bj and not m.get("gold") else
             paths.rel(bg) if os.path.exists(bg) else "none yet: af beats %s (then judge against the reference video itself)" % cid)
    prompt = REVIEW_PROMPT.format(cid=cid, v=clip["_version"], fps=clip["fps"], prop=clip.get("prop") or "none",
                                  timing="Rigs %s: %s" % (", ".join(sorted(clip["rigs"])), sheets.timing(clip)),
                                  sheet=sheet, video="\n".join("  " + v for v in vids) or "  (none yet: af compare %s)" % cid,
                                  still=still if os.path.exists(still) else "(none yet: af compare %s)" % cid, ffmpeg=paths.ffmpeg(),
                                  gold="\n  " + "\n  ".join(gold) if gold else "none yet", beats=beats, gates=gates_said(g))
    pp = os.path.join(paths.clip_dir(cid), "review_request.md")
    with open(pp, "w", encoding="utf8") as f:
        f.write(prompt)
    r.setdefault("status", "pending")
    if r["status"] in ("pending", None):
        r["status"] = "in_review"
    store.save_review(cid, r)
    url = "http://localhost:8765/#/review/" + cid
    t = ["review packet for %s v%s" % (cid, clip["_version"]), "  gates   %s" % ("PASS" if g["ok"] else "FAIL"),
         "  sheet   %s" % sheet, "  prompt  %s  (give it to the AI reviewer)" % pp, "  screen  %s  (af web)" % url]
    return {"clip": cid, "sheet": paths.rel(sheet), "prompt": paths.rel(pp), "gates_ok": g["ok"], "url": url, "text": t,
            "next": ["af review %s --by ai --same yes|no --alive yes|no --beats \"...\" --note \"...\"   (the second AI's answer)" % cid,
                     "(the owner) af approve %s \"why it is good\"" % cid]}


def cmd_approve(a):
    cid = store.resolve(a.clip)
    m = C.manifest(cid)
    g = m.get("gates", {})
    if auto.stale(g, m.get("current")):          # judged by older gate code: judge it again before the owner's approval counts
        run_gates(cid)
        m = C.manifest(cid)
        g = m.get("gates", {})
    if not g.get("ok") and not a.force:
        raise AFError("E_GATE_FAIL", "%s fails its gates: approve only clips that pass" % cid, clip=cid,
                      cause=", ".join(g.get("fails", [])[:6]) or "gates not run", fix="af gates %s   (or --force: the owner's call)" % cid)
    r = store.review(cid)
    entry = {"by": a.by, "verdict": "approved", "note": a.note, "version": m.get("current"), "when": C.now(), "tags": a.tags}
    r.setdefault("notes", []).append(entry)
    r.setdefault("history", []).append(entry)
    r["status"] = "approved"
    store.save_review(cid, r)
    tags = sorted(set(m.get("tags", [])) | set(t.strip() for t in (a.tags or "").split(",") if t.strip()))
    store.update(cid, gold=True, gold_reason=a.note, gold_version=m.get("current"), tags=tags, status="approved")
    return {"clip": cid, "gold": True, "text": ["%s v%s approved into the Gold Library: %s" % (cid, m.get("current"), a.note)],
            "next": ["af bundle %s" % cid]}


def cmd_reject(a):
    cid = store.resolve(a.clip)
    m = C.manifest(cid)
    r = store.review(cid)
    entry = {"by": a.by, "verdict": "rejected", "note": a.note, "version": m.get("current"), "when": C.now(), "frames": a.frames}
    r.setdefault("notes", []).append(entry)
    r.setdefault("history", []).append(entry)
    r["status"] = "rejected"
    store.save_review(cid, r)
    store.update(cid, status="rejected", gold=False)
    out = ["%s rejected: %s" % (cid, a.note)]
    if a.general:
        with open(RULE_PROPOSALS, "a", encoding="utf8") as f:
            if os.path.getsize(RULE_PROPOSALS) == 0 if os.path.exists(RULE_PROPOSALS) else True:
                f.write("# Proposed new rules for docs/RULES.md (the owner confirms each; nothing here is a rule until the owner does)\n\n")
            f.write("- [ ] %s  (from %s v%s, %s)\n" % (a.note, cid, m.get("current"), C.now()))
        out.append("general note added to RULE_PROPOSALS.md for the owner to confirm")
    return {"clip": cid, "text": out, "next": ["af fix %s   (the fix pass reads the note)" % cid]}


# ------------------------------------------------------------------------------------------------ triage
AUTO_FIX = {"jitter", "seam", "feet", "head", "grip", "joints", "bake"}       # local fixes; anything else means the motion is wrong


def suggest(res):
    """gate results -> KEEP candidate / FIX / REDO (a suggestion: the eyes decide, KEEP never comes from numbers alone)"""
    if res["ok"]:
        return "KEEP?", "all gates pass: watch it before calling it KEEP"
    bad = {f["gate"] for f in res["fails"]}
    big = bad - AUTO_FIX
    if not big:
        return "FIX", "local problems only: " + ", ".join(sorted(bad))
    return "REDO", "motion problems: " + ", ".join(sorted(big))


def _triage_one(cid, sheets):
    t0 = time.time()
    try:
        res = run_gates(cid)
        if sheets:
            make_sheet(cid)
        m = C.manifest(cid)
        g, why = suggest(res)
        return {"id": cid, "grade": m.get("grade"), "by": m.get("grade_by"), "rigs": m.get("grade_rigs"), "auto": g, "auto_why": why,
                "reason": (m.get("grade_reason") or "")[:160], "fails": sorted({"%s:%s" % (f["rig"], f["gate"]) for f in res["fails"]}),
                "ok": res["ok"], "seconds": round(time.time() - t0, 1)}
    except AFError as e:
        return {"id": cid, "error": e.code, "message": e.message}


def cmd_triage(a):
    pack = None if a.pack in ("all", "*") else a.pack
    ids = store.ids(pack)
    if not ids:
        raise AFError("E_BAD_INPUT", "no clips under '%s'" % a.pack, fix="af status   (it lists the packs)")
    rows = []
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        for r in ex.map(_triage_one, ids, [a.sheets] * len(ids)):
            rows.append(r)
    name = (pack or "all").replace("/", "_")
    out_md = os.path.join(paths.AF, "triage", "TRIAGE_%s.md" % name)
    os.makedirs(os.path.dirname(out_md), exist_ok=True)
    counts = {}
    for r in rows:
        counts[r.get("grade")] = counts.get(r.get("grade"), 0) + 1
    with open(out_md, "w", encoding="utf8") as f:
        f.write("# Triage: %s (%d clips, %s)\n\n" % (pack or "every pack", len(rows), C.now()))
        f.write("Grade = the pack's own triage (watched by eye) or the owner's override; auto = what the gates alone suggest.\n")
        f.write("KEEP is never changed. FIX = local fixes only. REDO = full engine.\n\n")
        f.write("Totals: %s\n\n" % ", ".join("%s %d" % (k, v) for k, v in sorted(counts.items(), key=lambda kv: str(kv[0]))))
        f.write("| Clip | Grade | Per rig | Auto | Failing gates | Reason |\n|---|---|---|---|---|---|\n")
        for r in rows:
            if "error" in r:
                f.write("| %s | ? | | | %s | %s |\n" % (r["id"], r["error"], r["message"]))
                continue
            f.write("| %s | **%s** | %s | %s | %s | %s |\n" % (r["id"], r["grade"], ", ".join("%s %s" % kv for kv in sorted((r["rigs"] or {}).items())),
                                                            r["auto"], " ".join(r["fails"][:8]), r["reason"].replace("|", "/")))
    with open(out_md[:-3] + ".json", "w", encoding="utf8") as f:
        json.dump(rows, f, indent=1)
    t = table([{"id": r["id"], "grade": r.get("grade", "?"), "auto": r.get("auto", r.get("error")), "fails": " ".join(r.get("fails", [])[:5])} for r in rows],
              ["id", "grade", "auto", "fails"])
    t.append("written %s   totals %s" % (out_md, counts))
    return {"pack": pack or "all", "count": len(rows), "totals": counts, "file": paths.rel(out_md), "clips": rows, "text": t,
            "next": ["af sheet <clip>   (look before trusting any grade)"]}


def register(sub):
    s = sub.add_parser("gates", help="every automatic gate on a clip (under a minute)")
    s.add_argument("clip")
    s.add_argument("--rig", choices=["R6", "R15", "both"])
    s.add_argument("--version", type=int)
    s.set_defaults(run=cmd_gates)
    s = sub.add_parser("sheet", help="4-angle contact sheet + filmstrip PNG")
    s.add_argument("clip")
    s.add_argument("--rig", choices=["R6", "R15", "both"])
    s.add_argument("--version", type=int)
    s.add_argument("--columns", type=int, default=12)
    s.set_defaults(run=cmd_sheet)
    s = sub.add_parser("review", help="prepare the review packet, or record a reviewer's verdict")
    s.add_argument("clip")
    s.add_argument("--verdict", choices=["pass", "fail"])
    s.add_argument("--note")
    s.add_argument("--by", default="ai", choices=["ai", "agent", "owner"])
    s.add_argument("--same", choices=["yes", "no"], help="AI reviewer Q1: the same move as the reference, beat by beat?")
    s.add_argument("--alive", choices=["yes", "no"], help="AI reviewer Q2: does it feel alive (weight, coil, arc, follow-through, legs)?")
    s.add_argument("--beats", help="the per-beat answers, one line per beat")
    s.add_argument("--render", action="store_true", help="re-render the sheet")
    s.add_argument("--rig")
    s.add_argument("--frame")
    s.set_defaults(run=cmd_review)
    s = sub.add_parser("approve", help='the owner approves: clip -> Gold Library. af approve <clip> "why it is good"')
    s.add_argument("clip")
    s.add_argument("note")
    s.add_argument("--tags", default="")
    s.add_argument("--by", default="owner")
    s.add_argument("--force", action="store_true")
    s.set_defaults(run=cmd_approve)
    s = sub.add_parser("reject", help='reject with a note; --general also proposes a new rule. af reject <clip> "arm clips the head at 12"')
    s.add_argument("clip")
    s.add_argument("note")
    s.add_argument("--frames", default="")
    s.add_argument("--general", action="store_true")
    s.add_argument("--by", default="owner")
    s.set_defaults(run=cmd_reject)
    s = sub.add_parser("triage", help="gates (+ sheets) for a pack or all; writes triage\\TRIAGE_<pack>.md")
    s.add_argument("pack")
    s.add_argument("--sheets", action="store_true")
    s.add_argument("--workers", type=int, default=8)
    s.set_defaults(run=cmd_triage)
