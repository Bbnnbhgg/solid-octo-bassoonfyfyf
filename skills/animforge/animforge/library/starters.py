"""Starters: finished moves (R6 and R15, every gate passes) that `af quick` turns into a new clip in about a minute.

    starters\\<Name>.json   {"title", "words": [...], "kind", "clip": {a whole clip, SPEC of core\\clip.py}}

The words pick the starter; the speed is what is asked, or what brings the hit to a video's. The poses stay as they are.
"""
import copy
import glob
import os
import re
import shutil

from ..core import clip as C, paths
from ..core.errors import AFError

DIR = os.path.join(paths.ROOT, "starters")
FILL = {"a", "an", "the", "for", "with", "and", "of", "my", "me", "make", "please", "roblox", "animation", "anim", "attack", "move", "very", "in", "on",
        "to", "r6", "r15", "quick", "fast", "slow", "snappy", "rapid", "short", "long", "simple", "basic", "cool", "good", "some", "one"}
SPEED = (0.65, 1.6)                # how much shorter / longer than the starter a clip may become


def words(t):
    out = []
    for w in re.findall(r"[a-z0-9]+", (t or "").lower()):
        for a, b in (("slashes", "slash"), ("punches", "punch"), ("ing", ""), ("s", "")):
            if w.endswith(a) and len(w) - len(a) >= 3 and not w.endswith("ss"):
                w = w[:-len(a)] + b
                break
        out.append(w)
    return out


SKIP = FILL | {words(f)[0] for f in FILL}


def all():
    out = []
    for p in sorted(glob.glob(os.path.join(DIR, "*.json"))):
        d = C.read_json(p)
        out.append(dict(d, name=os.path.splitext(os.path.basename(p))[0]))
    return out


TOOLS = {"sword", "blade", "katana", "rapier", "scythe", "spear", "dagger", "knife", "gun", "pistol", "pickaxe", "pick", "bow", "axe", "hammer", "staff"}
SAME = {"katana": "sword", "saber": "sword", "sabre": "sword"}          # swung with the same hand and grip as the sword


def rank(text, have=None):
    """[(score, the words it does not answer, starter)] best first. A move that needs a tool nobody asked for comes after one that does not, and a
    move that only shares the tool ("block with a sword": drawing it) is no answer"""
    ask = list(dict.fromkeys(SAME.get(w, w) for w in words(text) if w not in SKIP))
    out = []
    for s in have if have is not None else all():
        main, more = set(words(" ".join(s["words"]))), set(words(s["title"]))
        got, missing = [w for w in ask if w in main], [w for w in ask if w not in main and w not in more]
        if missing and not set(got) - TOOLS:
            continue
        score = 3 * len(got) + sum(w in more for w in ask if w not in main) - 2 * len(missing)
        out.append((score - 2 * bool(s["clip"].get("prop") and not set(ask) & TOOLS), missing, s))
    out.sort(key=lambda x: (-x[0], x[2].get("order", 50), x[2]["name"]))
    return out


def pick(text, like=None):
    have = all()
    if not have:
        raise AFError("E_NO_SOURCE", "there are no starters (%s)" % DIR, fix="af run --text \"%s\"" % (text or "a quick slash"))
    if like:
        s = next((x for x in have if x["name"].lower() == like.lower()), None)
        if s is None:
            raise AFError("E_BAD_INPUT", "no starter '%s'" % like, fix="af quick --list")
        return s, [], []
    r = rank(text, have)
    if not r or r[0][0] < 1:
        raise AFError("E_BAD_INPUT", "no finished move fits \"%s\"" % text, cause="the starters are: " + ", ".join(x["name"] for x in have),
                      fix="af quick --list   (then --like <name>), or build it from key poses: SKILL.md, route 2, \"New key poses\"")
    score, missing, s = r[0]
    return s, missing, [x[2]["name"] for x in r[1:6] if x[0] >= max(1, score - 1)]


def beats(clip):
    """the starter's own beats in seconds: wind-up (0 to the strike), strike, recovery; hit None for a move without a Hit"""
    from ..bundle import analyze
    fps, info = float(clip["fps"]), analyze.analyze(clip)
    r = info["rigs"][info["primary"]]
    if clip.get("loop") or not r["strikes"]:
        return {"length": r["frames"] / fps, "hit": None}
    s = r["strikes"][0]
    return {"length": r["frames"] / fps, "start": s["start"] / fps, "hit": s["hit"] / fps}


def retime(clip, length):
    """the same clip `length` times as long: the same frames at another rate, so every pose and every contact stays exactly as it was made. (Moving the
    keys instead, or stretching only the wind-up, was tried on 2026-12-23: these clips are keyed every half frame, and all 18 other lengths of the sword
    slash trembled or slid.)"""
    out = copy.deepcopy(clip)
    if abs(length - 1) > 1e-6:
        out.pop("accepted", None)                                         # an exception holds for that clip at its own speed, for nothing else
    out["fps"] = round(float(clip["fps"]) / length, 4)
    for a in [out.get("attributes")] + [r.get("attributes") for r in out["rigs"].values()]:
        if a and a.get("GroundSpeed"):                                 # the same stride in another time: another speed
            a["GroundSpeed"] = round(float(a["GroundSpeed"]) / length, 3)
    return out


def prop_file(rel):
    """the starter's tool in this project's props folder (copied from the program's own, once)"""
    if not rel:
        return None
    q = os.path.join(paths.AF, *rel.split("/"))
    if not os.path.exists(q):
        src = os.path.join(paths.ROOT, *rel.split("/"))
        if not os.path.exists(src):
            raise AFError("E_NO_SOURCE", "no prop file %s" % rel, fix="ls props   (or --prop <Name>)")
        os.makedirs(os.path.dirname(q), exist_ok=True)
        shutil.copyfile(src, q)
    return rel


def clamp(x):
    return min(SPEED[1], max(SPEED[0], x))
