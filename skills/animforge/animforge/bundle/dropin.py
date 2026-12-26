"""One file to drag into Roblox Studio that has everything: the moves, their streaks, hits, dust, shake and sounds, the tools they hold, the code that plays them, and a small panel to
try them.

    write(out, [manifest, ...], demo=True) -> path      <out>.rbxm (or .rbxmx where Rojo is not installed: Studio takes both)

    AnimForge (Folder)            drop it anywhere in the Explorer; its Server script moves it to ReplicatedStorage and joins it with an AnimForge that is already there
      Runtime                     luau\\AnimForge: Play, Impact, Equip, Burst ... (luau\\AnimForge\\README.md)
      Bundles.<Move>              KeyframeSequences R6 and R15 + the move's events
      Props.<Tool>                the tools the moves hold
      VFX                         empty: your own effects (VFX Studio containers) go in here and win over the built-in ones of the same name
      Pictures                    only when the project has AnimForge\\pictures.json: your own uploaded pictures
      Server, Client              start the runtime for everybody
      Demo                        in Studio only: the panel "Try a move"

pictures.json (the owner writes it, nothing here ever uploads or guesses an id): {"impact": {"id": 123456, "grid": "Grid4x4"}}. The names layers ask for: impact.
"""
import os
import re

from ..core import clip as C, paths, rigs
from ..core.errors import AFError
from . import bake, bundle as B

RX = bake.RX
RUNTIME = os.path.join(paths.LUAU, "AnimForge")
BOOT = os.path.join(paths.LUAU, "boot")
CONTEXT = {"server": 1, "client": 2}


def _read(p):
    with open(p, encoding="utf8") as f:
        return f.read()


def _module(name, source, kids=()):
    return RX.inst("ModuleScript", name, {"Source": ("ProtectedString", source)}, list(kids))


def runtime():
    fs = sorted(f for f in os.listdir(RUNTIME) if f.endswith(".luau") and f != "init.luau")
    return _module("Runtime", _read(os.path.join(RUNTIME, "init.luau")), [_module(f[:-5], _read(os.path.join(RUNTIME, f))) for f in fs])


def _script(file):
    name, side = file.split(".")[:2]
    return RX.inst("Script", name, {"Source": ("ProtectedString", _read(os.path.join(BOOT, file))), "RunContext": ("token", CONTEXT[side])})


def pictures():
    """the project's own pictures as a ModuleScript, or None"""
    p = os.path.join(paths.AF, "pictures.json")
    d = C.read_json(p) if os.path.exists(p) else None
    out = {}
    for k, v in (d or {}).items():
        v = v if isinstance(v, dict) else {"id": v}
        i = str(v.get("id") or "").replace("rbxassetid://", "")
        if not i.isdigit():
            raise AFError("E_BAD_INPUT", "pictures.json: '%s' has no picture id" % k, fix='{"%s": {"id": 123456, "grid": "Grid4x4"}}' % k)
        out[k] = {"id": "rbxassetid://" + i, "grid": v.get("grid")}
    return _module("Pictures", "-- your own pictures (AnimForge\\pictures.json)\nreturn " + B.luau(out) + "\n") if out else None


def _fill(file, bundles):
    """the written file with every built bundle in the place of its empty Folder "__bundle<i>", as it is on disk, its ids made unlike any other's"""
    def put(k):
        t = _read(os.path.join(paths.AF, bundles[int(k.group(2))]["files"]["rbxmx"]))
        t = t[t.index("<Item"):t.rindex("</Item>") + 7]
        return re.sub(r'(referent="|<Ref name="[^"]*">)(?!null)', lambda r: "%sF%s_" % (r.group(1), k.group(1)), t)
    t, n = re.subn(r'<Item class="Folder" referent="R(\d+)"><Properties>\s*<string name="Name">__bundle(\d+)</string>\s*</Properties>\s*</Item>', put, _read(file))
    assert n == len(bundles), "%d of %d bundles are in the file" % (n, len(bundles))
    with open(file, "w", encoding="utf8", newline="\n") as f:
        f.write(t)


def path(name):
    return os.path.join(bake.OUT, name + ".rbxm")


def write(out, bundles, demo=True):
    props = {}
    for m in bundles:
        if m.get("prop") and m.get("prop_file"):
            props.setdefault(m["prop"], RX.prop_model(rigs.load_prop(m["prop_file"])))
    kids = [runtime(), RX.folder("Bundles", [RX.folder("__bundle%d" % i) for i in range(len(bundles))]), RX.folder("Props", list(props.values())), RX.folder("VFX"), _script("Server.server.luau"), _script("Client.client.luau")]
    if demo:
        kids.append(_script("Demo.client.luau"))
    pics = pictures()
    if pics:
        kids.append(pics)
    base = os.path.splitext(out)[0]
    x = base + ".rbxmx"
    RX.write(x, RX.folder("AnimForge", kids))
    _fill(x, bundles)
    try:
        bake.to_rbxm(x, base + ".rbxm")
    except AFError:
        return x
    os.remove(x)
    return base + ".rbxm"
