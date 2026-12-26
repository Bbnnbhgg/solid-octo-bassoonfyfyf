"""Sounds for the review screen. A clip's sound events name either a logical sound (footstep, whoosh, impact, thud: the files
BuiltinSounds.luau plays from the Roblox install, read from that file) or a local file. Only local audio files inside this folder
or the Roblox install's content\\sounds are ever served; online ids (rbxassetid://, http) are not played here."""
import glob
import os
import re

from ..core import paths
from ..core.errors import AFError

AUDIO = (".wav", ".ogg", ".mp3", ".flac", ".m4a", ".aac", ".opus")
BUILTIN = os.path.join(paths.LUAU, "AnimForge", "BuiltinSounds.luau")
FALLBACK = {"footstep": {"id": "rbxasset://sounds/action_footsteps_plastic.mp3"}, "whoosh": {"id": "rbxasset://sounds/action_jump.mp3"},
            "impact": {"id": "rbxasset://sounds/impact_explosion_03.mp3"}, "thud": {"id": "rbxasset://sounds/action_jump_land.mp3"}}
_CACHE = {"stamp": None, "value": None}


def sound_dirs():
    """the Roblox install's content\\sounds folders, newest first"""
    dirs = []
    for base in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Roblox", "Versions"),
                 os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Roblox", "Versions"),
                 os.path.join(os.environ.get("ProgramFiles", ""), "Roblox", "Versions")):
        dirs += glob.glob(os.path.join(base, "*", "content", "sounds"))
    return sorted(set(dirs), key=os.path.getmtime, reverse=True)


def _inside(p, root):
    try:
        return os.path.commonpath([os.path.normcase(p), os.path.normcase(root)]) == os.path.normcase(root)
    except ValueError:
        return False


def resolve(p):
    """an event's sound -> a local audio file inside this folder or Roblox's content\\sounds (anything else is refused)"""
    p = str(p or "").strip().strip('"')
    if not p:
        raise AFError("E_BAD_INPUT", "no path", fix="/api/file?path=rbxasset://sounds/swordslash.wav")
    low = p.lower()
    if low in logical():
        p, low = logical()[low]["id"], logical()[low]["id"].lower()
    if low.startswith("rbxassetid://") or low.startswith("http") or p.isdigit():
        raise AFError("E_NO_SOURCE", "%s is an online sound: only local files play here" % p)
    if low.startswith("rbxasset://"):
        rel = p[len("rbxasset://"):].lstrip("/").replace("\\", "/")
        if rel.lower().startswith("sounds/"):
            for d in sound_dirs():
                cand = os.path.realpath(os.path.join(d, *rel.split("/")[1:]))
                if _inside(cand, os.path.realpath(d)) and os.path.isfile(cand):
                    return cand
        raise AFError("E_NO_SOURCE", "%s is not in the Roblox install's content\\sounds" % p)
    full = os.path.realpath(p if os.path.isabs(p) else os.path.join(paths.KIT, p))
    roots = [os.path.realpath(paths.KIT)] + [os.path.realpath(d) for d in sound_dirs()]
    if not any(_inside(full, r) for r in roots):
        raise AFError("E_FORBIDDEN", "only files inside this folder or Roblox's content\\sounds are served")
    if not full.lower().endswith(AUDIO):
        raise AFError("E_FORBIDDEN", "only audio files are served (%s)" % ", ".join(AUDIO))
    if not os.path.isfile(full):
        raise AFError("E_NO_SOURCE", "no file %s" % p)
    return full


def _nums(text):
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text)]


def logical():
    """{name: {"id", "volume", "pitch", "regions": [[start, end] s] | None, "fade"}} from BuiltinSounds.luau's Library table"""
    stamp = os.path.getmtime(BUILTIN) if os.path.exists(BUILTIN) else None
    if _CACHE["stamp"] == stamp and _CACHE["value"] is not None:
        return _CACHE["value"]
    out = {}
    try:
        with open(BUILTIN, encoding="utf8") as f:
            src = f.read()
        lib = src[src.index("BuiltinSounds.Library = {"):]
        lib = lib[:lib.index("\n}")]
        heads = list(re.finditer(r"\n\t(\w+)\s*=\s*\{", lib))
        for i, m in enumerate(heads):
            body = lib[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(lib)]
            sid = re.search(r'\bid\s*=\s*"([^"]+)"', body)
            if not sid:
                continue
            e = {"id": sid.group(1), "volume": 1.0, "pitch": 1.0, "regions": None, "fade": None}
            for k in ("volume", "pitch", "fade"):
                v = re.search(r"\b%s\s*=\s*(-?\d+(?:\.\d+)?)" % k, body)
                if v:
                    e[k] = float(v.group(1))
            rs = re.search(r"\bregions\s*=\s*\{(.*)\}\s*,?\s*$", body, re.S)
            r1 = re.search(r"\bregion\s*=\s*\{([^}]*)\}", body)
            if rs:
                n = _nums(rs.group(1))
                e["regions"] = [n[k:k + 2] for k in range(0, len(n) - 1, 2)]
            elif r1:
                e["regions"] = [_nums(r1.group(1))[:2]]
            out[m.group(1).lower()] = e
    except (OSError, ValueError):
        out = {}
    out = out or {k: dict(v, volume=1.0, pitch=1.0, regions=None, fade=None) for k, v in FALLBACK.items()}
    _CACHE.update(stamp=stamp, value=out)
    return out
