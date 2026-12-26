"""af key / fix / module: make clips.

    af key specs/Example/SwordSlash.json        key poses -> curves -> both rigs -> auto-fix -> new Library version -> gates -> sheet
    af fix Example/SwordSlash [--gate jitter]   the common-sense fixes for what fails (max 3 rounds); a new version, KEEP never touched
    af module keypose                      what a stage does: inputs, outputs, settings, checks
"""
import json
import os
import time

from ..core import clip as C, paths
from ..core.errors import AFError
from ..gates import auto
from ..library import store
from . import check


def _spec_path(p):
    for cand in (p, os.path.join(paths.AF, p), os.path.join(paths.AF, "specs", p), os.path.join(paths.AF, "specs", p + ".json")):
        if os.path.isfile(cand):
            return os.path.abspath(cand)
    raise AFError("E_BAD_INPUT", "no spec file '%s'" % p, fix="ls specs   (a spec is the key poses of one clip, see docs/SPEC.md)")


def _locked(cid):
    m = C.manifest(cid) if C.exists(cid) else None
    if m and m.get("grade") == "KEEP":
        raise AFError("E_KEEP_LOCKED", "%s is graded KEEP and is never changed" % cid, clip=cid, cause="KEEP clips stay exactly as they are",
                      fix="af show %s   (the owner can change the grade: af grade %s FIX \"why\" --owner)" % (cid, cid))
    return m


def _finish(clip, by, note, extra, rig_list, t0, text, pictures=None):
    """save the version, run and record the gates, draw the sheet"""
    cid = clip["id"]
    if not C.exists(cid):
        pack = cid.split("/")[0]
        store.create(cid, pack, clip.get("name", cid.split("/")[-1]), kind=clip.get("type", "combat"), rigs=sorted(clip["rigs"]),
                     prop=clip.get("prop"), tags=clip.get("tags", []), source=clip.get("source"), grade="NEW", note="made by AnimForge")
    v = store.add_version(clip, by, note, extra=extra)
    res = check.run_gates(cid, rig_list=rig_list)
    if pictures:                                    # finished pictures of the same poses (library\\ready.py)
        pictures(paths.clip_dir(cid))
    sheet = os.path.join(paths.clip_dir(cid), "sheet.png") if pictures else check.make_sheet(cid)
    text += auto.lines(res)
    text.append("sheet: %s   (look at it before calling the clip good)" % sheet)
    nxt = ["af review %s" % cid] if res["ok"] else [res["fails"][0]["fix"], "af review %s   (judge the look too)" % cid]
    return {"clip": cid, "version": v, "gates_ok": res["ok"], "fails": res["fails"], "sheet": paths.rel(sheet),
            "seconds_build": round(time.time() - t0, 1), "text": text, "next": nxt}


def cmd_key(a):
    from ..keypose import animate
    from ..fix import loop
    t0 = time.time()
    sp = _spec_path(a.spec)
    spec = json.load(open(sp, encoding="utf8"))
    if a.style:
        spec["style"] = a.style
    if a.rig and a.rig != "both":
        spec["rigs"] = [a.rig]
    _locked(spec["id"])
    from ..stages.beats import key_check
    lines = key_check(sp, spec)                  # E_BEATS_PENDING while the clip's beat sheet waits for the owner's beats ok
    from ..match.store import key_check as match_check
    lines += match_check(spec)                   # E_MATCH_PENDING while its video's key frames wait for the owner's match ok
    if spec.get("gold"):                         # a Gold template: the owner's poses, retimed to this clip's beats
        from ..library import gold as GL
        clip = GL.from_spec(spec, log=lines.append)
    else:
        clip = animate.build(spec, log=lines.append)
    clip["source"] = dict(clip.get("source") or {}, kind=(clip.get("engine") or {}).get("name", "keypose"), spec=paths.rel(sp),
                          reference=spec.get("reference"))
    clip["type"], clip["tags"] = spec.get("type", "combat"), spec.get("tags", [])
    if C.exists(spec["id"]):
        old = C.load(spec["id"])
        clip["_version"] = old["_version"]
        for r in old["rigs"]:                    # a rig the spec does not make stays as it was
            clip["rigs"].setdefault(r, old["rigs"][r])
    text = ["%s: %s" % (spec["id"], "; ".join(lines) or "built"),
            "keys %s" % ", ".join("%s %d (+%d solved)" % (r, v["keys"], v["ik_frames"]) for r, v in clip["build"].items())]
    rep = {}
    if not a.no_fix:
        clip, rep = loop.fix(clip, rigs=sorted(clip["build"]), rounds=a.rounds, log=text.append)
    hand = {r: v["keys"] for r, v in clip["build"].items()}
    extra = {"engine": (clip.get("engine") or {}).get("name", "keypose"), "style": spec.get("style"), "spec": paths.rel(sp), "keys": hand,
             "fix": {r: {"ok": v["ok"], "rounds": v["rounds"], "still": v["still_failing"], "conflict": v.get("conflict")}
                     for r, v in rep.items()}}
    by = extra["engine"]                         # "gold" when built from the owner's Gold clip, else "keypose"
    note = a.note or ("Gold %s retimed, from %s" % (spec["gold"]["clip"], os.path.basename(sp)) if spec.get("gold")
                      else "key poses from %s" % os.path.basename(sp))
    r = _finish(clip, by, note, extra, None, t0, text)
    store.update(clip["id"], source=clip["source"])          # the spec to build from next time (af show)
    return r


def cmd_fix(a):
    from ..fix import loop
    t0 = time.time()
    cid = store.resolve(a.clip)
    _locked(cid)
    clip = C.load(cid)
    rigs = check._rigs(a, clip)
    gates = [g.strip() for g in a.gate.split(",")] if a.gate else None
    text = []
    keys = lambda c: json.dumps(c["rigs"], sort_keys=True, default=str)
    was, old = keys(clip), clip["_version"]
    clip, rep = loop.fix(clip, rigs=rigs, gates=gates, rounds=a.rounds, log=text.append, allow_move_change=a.allow_move_change)
    conflicts = {r: v["conflict"] for r, v in rep.items() if v.get("conflict")}
    if conflicts and all(v.get("conflict") for v in rep.values()):
        raise AFError("E_MOVE_CHANGE", "every fix here would change the move, so nothing was saved", clip=cid,
                      cause=" | ".join(c["text"] for c in conflicts.values())[:900],
                      fix="change the spec with the counter-moves (turn the chest more and the arm less, step the feet, release the "
                          "off hand where the video does): af edit %s ...; or the owner: af fix %s --allow-move-change" % (cid, cid))
    for r, v in rep.items():
        text.append("%s: %s after %d round(s)%s" % (r, "fixed" if v["ok"] else "still failing " + ", ".join(v["still_failing"]), v["rounds"],
                                                     ("; cannot auto-fix " + ", ".join(v["cannot_fix"])) if v["cannot_fix"] else ""))
    extra = {"engine": "fix", "fix": {r: {"ok": v["ok"], "rounds": v["rounds"], "still": v["still_failing"], "conflict": v.get("conflict")}
                                      for r, v in rep.items()}}
    if keys(clip) == was:                          # nothing it can do here: no new version that only looks like one
        ok = all(v["ok"] for v in rep.values())
        return {"clip": cid, "version": old, "changed": False, "gates_ok": ok, "fix": extra["fix"], "text": text + ["nothing was changed: %s stays v%s" % (cid, old)],
                "next": ["af review %s" % cid] if ok else ["change the key poses in its spec by hand, then: af key <spec>", "af gates %s   (what fails, and why)" % cid]}
    out = _finish(clip, "fix", a.note or "auto-fix: %s" % (", ".join(gates) if gates else "every failing gate"), extra, None, t0, text)
    flagged = {r: v["still_failing"] for r, v in rep.items() if not v["ok"]}
    if flagged:
        store.update(cid, flags=flagged)
        out["flagged"] = flagged
    return out


MODULES_INFO = {
    "keypose": {"what": "key poses -> eased curves -> both rigs (the animator; always available)",
                "in": "specs/<pack>/<clip>.json (docs/SPEC.md)", "out": "clip versions in Library", "code": "animforge/keypose",
                "settings": "style, fps, frames, loop, ground_speed, ik_step, leg_ik", "checks": "af gates <clip>"},
    "fix": {"what": "common-sense fixes: arms out of the body, joint limits, head aim, grip lock, de-jitter, loop seam, feet lock, ground",
            "in": "a clip", "out": "a new version", "code": "animforge/fix", "settings": "--gate, --rounds (3)", "checks": "af gates <clip>"},
    "gates": {"what": "every measurable rule with AnimForge limits", "in": "a clip", "out": "gates.json", "code": "animforge/gates",
              "settings": "limits in gates/auto.py LIMITS"},
    "stages": {"what": "video pipeline: prep, track, timing, beats (beats ok), match (match ok) -> spec -> build -> report",
               "in": "a video (or text) + type, rigs, style, prop", "out": "Jobs\\<id>\\ + a clip version", "code": "animforge/stages",
               "settings": "af run -h", "checks": "af job <id>; look at Jobs\\<id>\\timing.png"},
    "match": {"what": "a reference video's key frames matched limb by limb (camera, body, head, limbs, prop); posing waits for the owner's match ok",
              "in": "the approved beat sheet + the corners read off the pictures", "out": "Library\\<pack>\\<clip>\\match.json, Renders\\match\\<clip>\\match_sheet.jpg",
              "code": "animforge/match", "settings": "af match -h, --help-marks"},
    "render": {"what": "4-angle contact sheets, filmstrips, comparison videos (reference | old | new, 1x + 0.25x)",
               "in": "a clip", "out": "sheet.png, filmstrip.png, Renders\\compare\\<clip>\\*.mp4", "code": "animforge/render",
               "settings": "af sheet / af compare -h", "checks": "look at them"},
    "library": {"what": "versions, grades (KEEP/FIX/REDO), the SQLite catalog", "in": "a clip",
                "out": "Library\\<pack>\\<clip>\\", "code": "animforge/library", "settings": "af grade -h", "checks": "af status"},
    "bundle": {"what": "bake KeyframeSequences, AnimBundles (markers, sound + VFX events), the AnimForge_Test.rbxl place",
               "in": "a clip", "out": "Out\\Bundles\\, Out\\<pack>\\<clip>\\, AnimForge_Test.rbxl", "code": "animforge/bundle",
               "settings": "af bundle / af tester -h"},
    "editors": {"what": "exact edits (af edit)",
                "in": "a clip", "out": "a new clip version", "code": "animforge/editors",
                "settings": "af edit -h"},
    "web": {"what": "local web UI: library, review screen + editor, new job, job view, filming tips", "in": "a browser",
            "out": "the same files af writes", "code": "animforge/web", "settings": "af web -h"},
    "io": {"what": "Roblox file readers: XML via Rojo (rbx_read) and binary .rbxl/.rbxm (rbx_binary, zstd + LZ4)",
           "in": ".rbxm, .rbxmx, .rbxl, .rbxlx", "out": "instances / KeyframeSequences", "code": "animforge/io",
           "settings": "-", "checks": "af bake"},
}
# modules for after the owner approves the core: named here so `af module <name>` explains them
PLANNED = {"pets": "quadrupeds and other non-humanoid rigs", "sfx-vfx": "sound and VFX polish",
           "text": "text-to-animation", "split": "auto-split of long videos", "remix": "new clips from Library clips",
           "scene": "cutscene camera, combat hooks, movement controller"}


def cmd_module(a):
    info = MODULES_INFO.get(a.name)
    if info is None and a.name in PLANNED:
        return {"module": a.name, "planned": True, "what": PLANNED[a.name],
                "text": ["%s: %s. Planned, not started: only after the owner approves the core's look" % (a.name, PLANNED[a.name])]}
    if info is None:
        return {"ok": False, "modules": sorted(MODULES_INFO), "planned": sorted(PLANNED),
                "text": ["modules: " + ", ".join(sorted(MODULES_INFO)), "planned: " + ", ".join(sorted(PLANNED))]}
    readme = os.path.join(paths.ROOT, info["code"], "README.md")
    t = ["%s: %s" % (a.name, info["what"])] + ["  %-8s %s" % (k, v) for k, v in info.items() if k != "what"]
    if os.path.exists(readme):
        t.append("  readme   %s" % paths.rel(readme))
    return {"module": a.name, **info, "text": t}


def register(sub):
    s = sub.add_parser("key", help="build a clip from a key-pose spec, auto-fix it, save a version, gates + sheet")
    s.add_argument("spec")
    s.add_argument("--rig", choices=["R6", "R15", "both"], default="both")
    s.add_argument("--style", help="realistic, roblox-combat, anime, heavy, cartoon, zombie")
    s.add_argument("--no-fix", action="store_true", help="skip the common-sense fixes")
    s.add_argument("--rounds", type=int, default=3)
    s.add_argument("--note")
    s.set_defaults(run=cmd_key)
    s = sub.add_parser("fix", help="auto-fix what fails (max 3 rounds), then flag the rest with the reason")
    s.add_argument("clip")
    s.add_argument("--rig", choices=["R6", "R15", "both"])
    s.add_argument("--gate", help="only these gates, e.g. jitter,feet")
    s.add_argument("--rounds", type=int, default=3)
    s.add_argument("--note")
    s.add_argument("--allow-move-change", action="store_true",
                   help="the owner only: keep a fix even where it moves a hand, the head or the tool off the clip's own path")
    s.set_defaults(run=cmd_fix)
    s = sub.add_parser("module", help="what a stage does: inputs, outputs, settings, checks")
    s.add_argument("name", nargs="?", default="")
    s.set_defaults(run=cmd_module)
