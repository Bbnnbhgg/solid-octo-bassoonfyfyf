"""af tester: the private test place AnimForge_Test.rbxl (never published; built offline with Rojo).

    Workspace            the Animation Tester's baseplate and spawn (vendor\anim_tester\\boot.project.json, read only)
    ReplicatedStorage
      AnimTester         the tester itself (vendor\anim_tester\\src, read only) + only AnimForge's extension (luau\\tester)
      AnimKit            Packs.AnimForge.<Pack>.R6 / .R15.<Name>: every bundle's KeyframeSequences, for the tester's library
                         Props.AnimForge.<Prop>: the props the bundles hold
      AnimForge          Runtime (luau\\AnimForge), Bundles.<Name> (Out\\Bundles\\<Name>.rbxm), Props, VFX (empty: put VFX Studio
                         effects here), Server / Client (luau\\boot: AnimForge.Start())

The Rojo project is written to Out\\TestPlace\\place.project.json with absolute paths, so nothing is written next to the tester.
"""
import json
import os
import subprocess

from ..core import paths, rigs
from ..core.errors import AFError
from . import bake, bundle as B, luau_check

WORK = os.path.join(bake.OUT, "TestPlace")
BOOT = os.path.join(paths.TESTER, "boot.project.json")
RUNTIME = os.path.join(paths.LUAU, "AnimForge")
EXTENSION = os.path.join(paths.LUAU, "tester", "AnimForge.luau")
BOOT_SCRIPTS = os.path.join(paths.LUAU, "boot")


def _abs(p):
    return os.path.abspath(p).replace("\\", "/")


def _folder(children):
    return dict({"$className": "Folder"}, **children)


def choose(clips=None, log=None):
    """the bundles to put in the place: every bundle in Out\\Bundles, or the bundles of these clips (made or remade when missing
    or older than the clip's current version)"""
    have = B.all_bundles()
    if not clips:
        if not have:
            raise AFError("E_BAD_INPUT", "there are no bundles in Out\\Bundles yet", fix="af bundle Example/SwordSlash --suggest-sounds --suggest-vfx")
        return have
    from ..library import store
    out = []
    for c in clips:
        cid = store.resolve(c)
        m = next((b for b in have if b["clip"] == cid), None)
        if m is None or m.get("stale"):
            if log:
                log("bundling %s (%s)" % (cid, "stale" if m else "no bundle yet"))
            B.build(cid, name=m["name"] if m else None, log=log)
            m = B.find(cid)
        out.append(m)
    return out


def tree(bundles):
    """the place's Rojo tree"""
    with open(BOOT, encoding="utf8") as f:
        boot = json.load(f)
    rs = {"$className": "ReplicatedStorage"}
    src = os.path.join(paths.TESTER, "src")
    rs["AnimTester"] = _folder({"Client": {"$path": _abs(os.path.join(src, "Client.client.luau"))},
                                "Server": {"$path": _abs(os.path.join(src, "Server.server.luau"))},
                                "Core": {"$path": _abs(os.path.join(src, "Core"))},
                                "Extensions": _folder({"AnimForge": {"$path": _abs(EXTENSION)}})})
    packs, props, runtime_bundles = {}, {}, {}
    for m in bundles:
        group = m["clip"].split("/")[0]
        g = packs.setdefault(group, _folder({}))
        for rig in m["rigs"]:
            g.setdefault(rig, _folder({}))[m["name"]] = {"$path": _abs(os.path.join(paths.AF, m["files"][rig]))}
        if m.get("prop") and m.get("prop_file") and m["prop"] not in props:
            x = os.path.join(WORK, "Props", m["prop"] + ".rbxmx")
            bake.RX.write(x, bake.RX.prop_model(rigs.load_prop(m["prop_file"])))
            props[m["prop"]] = {"$path": _abs(x)}
        bundle_file = m["files"].get("rbxm") or m["files"]["rbxmx"]
        runtime_bundles[m["name"]] = {"$path": _abs(os.path.join(paths.AF, bundle_file))}
    rs["AnimKit"] = _folder({"Packs": _folder({"AnimForge": _folder(packs)}), "Props": _folder({"AnimForge": _folder(props)})})
    rs["AnimForge"] = _folder({"Runtime": {"$path": _abs(RUNTIME)}, "Bundles": _folder(runtime_bundles), "VFX": _folder({}), "Props": _folder(dict(props)),
                               "Server": {"$path": _abs(os.path.join(BOOT_SCRIPTS, "Server.server.luau"))},
                               "Client": {"$path": _abs(os.path.join(BOOT_SCRIPTS, "Client.client.luau"))}})
    boot["tree"]["ReplicatedStorage"] = rs
    boot["name"] = "AnimForge_Test"
    boot["emitLegacyScripts"] = False
    return boot


def build(clips=None, out=None, log=None):
    say = log or (lambda s: None)
    out = out or paths.TEST_PLACE
    if os.path.exists(out + ".lock"):
        raise AFError("E_STUDIO", "%s is open in Studio (%s.lock exists)" % (os.path.basename(out), os.path.basename(out)),
                      cause="Rojo cannot replace a place Studio has open", fix="close AnimForge_Test.rbxl in Studio, then: af tester")
    problems = luau_check.check_tree(paths.LUAU)
    if problems:
        raise AFError("E_BAD_INPUT", "the AnimForge Luau has %d problem(s): %s" % (len(problems), "; ".join(problems[:5])),
                      fix="fix luau\\ (python -m animforge.bundle.luau_check), then: af tester")
    bundles = choose(clips, say)
    for m in bundles:
        for rig in m["rigs"]:
            if not m["files"].get(rig) or not os.path.exists(os.path.join(paths.AF, m["files"][rig])):
                raise AFError("E_BAD_INPUT", "bundle %s is missing its %s file" % (m["name"], rig), clip=m["clip"],
                              fix="af bundle %s" % m["clip"])
    work = WORK if os.path.abspath(out) == os.path.abspath(paths.TEST_PLACE) else os.path.dirname(os.path.abspath(out))
    os.makedirs(work, exist_ok=True)
    project = os.path.join(work, "place.project.json")      # another output (a test) keeps af tester's project as it is
    with open(project, "w", encoding="utf8") as f:
        json.dump(tree(bundles), f, indent=1)
    try:
        rojo = bake.RX.rojo()
    except SystemExit as e:
        raise AFError("E_ROJO", "Rojo is not installed: %s" % e, cause="the test place is built with Rojo (bundles and bakes "
                      "work without it: their .rbxmx files open in Studio)", fix="winget install Rojo.Rojo   (then: af tester)")
    r = subprocess.run([rojo, "build", project, "-o", os.path.abspath(out)], capture_output=True, text=True)
    if r.returncode:
        raise AFError("E_ROJO", "rojo build failed: %s" % (r.stdout + r.stderr).strip()[:600], fix="af tester   (after fixing the cause above)")
    say("wrote %s (%d bundles, %.0f kB)" % (out, len(bundles), os.path.getsize(out) / 1024))
    return {"place": out, "project": project, "bundles": [m["name"] for m in bundles], "kb": round(os.path.getsize(out) / 1024, 1)}


if __name__ == "__main__":
    print(json.dumps(tree(B.all_bundles()), indent=1))
