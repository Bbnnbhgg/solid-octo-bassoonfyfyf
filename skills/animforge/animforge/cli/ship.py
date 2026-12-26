"""af bake / bundle / bundles / tester: from a clip to something a game plays (AnimForge never uploads or publishes anything).

    af bake <clip> [--rig R6|R15|both]       KeyframeSequences in Out\\<pack>\\<clip>\\ + the "bake" gate in gates.json
    af bundle <clip> [--suggest-sounds] [--suggest-vfx] [--fx "blue"] [--name N]
                                             Out\\<Name>.rbxm: one file for Studio with the animation, its effects, sounds, tool and the code that plays them
                                             (+ Out\\Bundles\\<Name>\\: the same in parts)
    af dropin [--clips a,b,c] [--name N]     several moves (or all bundles) in one such file
    af bundles                               every bundle, and which are older than their clip
    af tester [--clips a,b,c]                AnimForge_Test.rbxl: tester + runtime + bundles, offline
"""
import os
import re

from ..core import paths
from ..library import store
from . import table


def _say(lines):
    return lines.append


def cmd_bake(a):
    from ..bundle import bake
    cid = store.resolve(a.clip)
    text = []
    res = bake.bake(cid, a.rig, a.version, log=_say(text))
    lim = res["limits"]
    text.append("limits: %.2f studs / %.1f deg (every quarter frame, read back from the written file)" % (lim["bake_pos"], lim["bake_rot"]))
    text.append("files:  %s" % ", ".join(v.get("rbxm") or v["file"] for v in res["rigs"].values()))
    if res["gates_recorded"]:
        text.append("gates.json: bake rows recorded (%s)" % ("all gates pass" if res["gates_ok"] else "other gates still fail: af gates %s" % cid))
    else:
        text.append("gates.json untouched: v%s is not the current version" % res["version"])
    nxt = ["af bundle %s --suggest-sounds --suggest-vfx" % cid] if res["ok"] else ["af gates %s" % cid]
    return dict(res, text=text, next=nxt)


def cmd_bundle(a):
    from ..bundle import bundle as B, dropin, vfx
    cid = store.resolve(a.clip)
    text = []
    m = B.build(cid, name=a.name, suggest_sounds=a.suggest_sounds, suggest_vfx=a.suggest_vfx or a.fx is not None, log=_say(text), library=not a.no_library, look=vfx.said(a.fx))
    drop = dropin.write(dropin.path(m["name"]), [m])
    text.append("bundle %s: %s v%d, %s, %g frames @ %g fps%s, priority %s%s" % (
        m["name"], m["clip"], m["clip_version"], "+".join(m["rigs"]), m["frames"], m["fps"], ", loop" if m["loop"] else "",
        m["priority"], ", holds %s" % m["prop"] if m["prop"] else ""))
    text.append("markers: " + (", ".join("%s@%g%s" % (k["name"], k["frame"], "" if k["source"] == "clip" else " (added)")
                                         for k in m["markers"]) or "none"))
    for e in m["sound"]:
        text.append("  sound  %-8s -> %-9s on %-9s vol %.2f pitch %.2f%s" % (e["marker"], e["sound"], e.get("part", "Root"),
                                                                       e.get("volume", 0.5), e.get("pitch", 1), "" if e.get("auto") else "  (hand-made)"))
    for e in m["vfx"]:
        text.append("  vfx    %-8s -> %s%s%s%s" % (e["marker"], e["kind"], " " + e["effect"] if e.get("effect") else "", " until %s" % e["until"] if e.get("until") else "",
                                                 " on %s" % e["part"] if e.get("part") else ""))
    if not m["sound"] and not m["vfx"]:
        text.append("  no events yet: af bundle %s --suggest-sounds --suggest-vfx" % cid)
    g = m["gates"]
    text.append("gates: %s" % ({True: "pass", False: "FAIL " + ", ".join(g["fails"]), None: "not run"}[g.get("ok")]))
    for w in m["warnings"]:
        text.append("warning: " + w)
    text.append("Roblox: %s   (one file: drag it into Studio, press Play)" % os.path.abspath(drop))
    text.append("parts:  %s  (+ %s)" % (m["files"]["rbxm"] or m["files"]["rbxmx"], paths.rel(B.manifest_path(m["name"]))))
    if a.video:
        from ..core import clip as C
        from ..render import preview
        v = os.path.join(paths.clip_dir(cid), "preview.mp4")
        preview.make(C.load(cid), v, fx=m["vfx"])
        text.append("video: %s   (show this to the owner)" % os.path.abspath(v))
    ok = all(b["ok"] for b in m["bake"].values())
    nxt = ["af tester", "af bundles"] if ok else ["af bake %s" % cid]
    if g.get("ok") is False:
        nxt += g.get("fixes") or ["af gates %s" % cid]
    out = {k: v for k, v in m.items()}
    out.update({"ok": ok, "dropin": paths.rel(drop), "manifest": paths.rel(B.manifest_path(m["name"])), "text": text, "next": nxt})
    return out


def cmd_dropin(a):
    from ..bundle import dropin, place
    text = []
    ms = place.choose([c.strip() for c in a.clips.split(",") if c.strip()] if a.clips else None, _say(text))
    f = dropin.write(dropin.path(re.sub(r"\W+", "", a.name) or "Moves"), ms, demo=not a.no_panel)
    text += ["%d moves in one file: %s" % (len(ms), ", ".join(m["name"] for m in ms)), "Roblox: %s   (%d kB: drag it into Studio, press Play)" % (os.path.abspath(f), os.path.getsize(f) // 1024)]
    return {"ok": True, "file": paths.rel(f), "bundles": [m["name"] for m in ms], "text": text, "next": ["(give the owner this file)"]}


def cmd_bundles(a):
    from ..bundle import bundle as B
    rows = [B.summary(m) for m in B.all_bundles()]
    text = table(rows, ["name", "clip", "v", "now", "stale", "rigs", "sound", "vfx", "bake", "gates"]) if rows else ["no bundles yet"]
    stale = [r["clip"] for r in rows if r["stale"]]
    nxt = ["af bundle %s" % c for c in stale] or (["af tester"] if rows else ["af bundle Example/SwordSlash --suggest-sounds --suggest-vfx"])
    return {"ok": True, "bundles": rows, "folder": paths.rel(B.BUNDLES), "text": text, "next": nxt}


def cmd_tester(a):
    from ..bundle import place
    clips = [c.strip() for c in a.clips.split(",") if c.strip()] if a.clips else None
    text = []
    res = place.build(clips, log=_say(text))
    text.append("open it in Studio and press Play: the Animation Tester's AnimForge pack has 'Play bundle with sounds + VFX'")
    return dict(res, ok=True, place=paths.rel(res["place"]), project=paths.rel(res["project"]), text=text,
                next=["(Studio) open %s, Play, AnimForge pack -> Play bundle with sounds + VFX" % os.path.basename(res["place"])])


def register(sub):
    s = sub.add_parser("bake", help="clip -> R6/R15 KeyframeSequences (.rbxm + .rbxmx) and the bake gate")
    s.add_argument("clip")
    s.add_argument("--rig", choices=["R6", "R15", "both"])
    s.add_argument("--version", type=int)
    s.set_defaults(run=cmd_bake)
    s = sub.add_parser("bundle", help="clip -> AnimBundle: animation + markers + sound and VFX events (Out\\Bundles)")
    s.add_argument("clip")
    s.add_argument("--suggest-sounds", action="store_true", help="(re)suggest sound events; hand-made ones are kept")
    s.add_argument("--suggest-vfx", action="store_true", help="(re)suggest VFX events; hand-made ones are kept")
    s.add_argument("--fx", help='colour and size of the effects: blue, red, fire, gold, green, purple, pink, ice, lightning, dark; "clean", "epic"; or none')
    s.add_argument("--video", action="store_true", help="also draw preview.mp4 with the effects: both rigs, two sides, 1x and 0.25x")
    s.add_argument("--name", help="bundle name (default: the clip's name)")
    s.add_argument("--no-library", action="store_true", help="preview: write nothing into the Library (events stay in the bundle)")
    s.set_defaults(run=cmd_bundle)
    s = sub.add_parser("dropin", help="several bundles in one file for Studio, with effects, sounds, tools and code")
    s.add_argument("--clips", help="only these clips (comma separated); without it: every bundle")
    s.add_argument("--name", default="Moves", help="the file's name")
    s.add_argument("--no-panel", action="store_true", help="without the panel that lets you try the moves in Studio")
    s.set_defaults(run=cmd_dropin)
    s = sub.add_parser("bundles", help="list the bundles in Out\\Bundles")
    s.set_defaults(run=cmd_bundles)
    s = sub.add_parser("tester", help="build AnimForge_Test.rbxl: Animation Tester + AnimForge runtime + bundles")
    s.add_argument("--clips", help="only these clips' bundles (comma separated; made when missing or stale)")
    s.set_defaults(run=cmd_tester)
