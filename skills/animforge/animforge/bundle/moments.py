"""What a move is, and the moments its effects wait for, from its words, its markers, its tool and how it moves.

    k = kind(clip, info)       -> "slash", "thrust", "blunt", "tool", "slam", "punch", "kick", "uppercut", "shoot", "throw", "cast", "dash", "jump", "land", "fall", "parry",
                                  "parry_success", "guard_broken", "hurt", "draw", "eat", "heal", "charge", "explode", "level_up", "cheer", "teleport", "run", "walk", "idle", "other"
    ms = moments(clip, info, k)  -> {rig: [{"name", "frame", "value"}]}: markers the clip does not have itself (the bundle adds them to its KeyframeSequences)

A move nobody foresaw still gets one: its words decide first, then what strikes at the Hit (a tool, a hand, a foot), then its loop.
"""
import re

import numpy as np

from . import analyze

SAY = [                                                            # the first line whose words fit wins; words come from the name, the tags, the title and the starter
    ("parry_success", r"parry\s*success|perfect\s*(parry|block)|counter"), ("guard_broken", r"guard\s*(is\s*)?(broken|break|smash)|block\s*break"),
    ("parry", r"\bparry|deflect|\bblock(ing)?\b|\bshield\b"), ("hurt", r"hurt|hit\s*react|stagger|flinch|damaged|knock(ed)?\s*(back|down|up)?|\bstun"),
    ("slam", r"\bslam|ground\s*(pound|smash|slam)|stomp"), ("dash", r"\bdash|dodge|\broll\b|sidestep|\bslide\b|evade"), ("draw", r"\bdraw|unsheath|equip"),
    ("shoot", r"\bshoot|\bshot\b|\bfire\s*(a\s*)?(gun|pistol|rifle|bow)|pistol|\bgun"), ("throw", r"\bthrow|\btoss|\bhurl"),
    ("heal", r"\bheal|potion|bandage|revive"), ("level_up", r"level\s*up|power\s*up|transform|evolve|rank\s*up"), ("charge", r"\bcharg(e|ing)\s*(up)?$|charging|gather(ing)?\s*(power|energy)|power\s*stance"),
    ("explode", r"explo(de|sion)|detonat|\bbomb"), ("teleport", r"teleport|\bblink\b|vanish|\bwarp"), ("cast", r"\bcast|spell|magic|summon|fire\s*ball|\bbeam\b|hadouken|kamehameha|wand|staff"),
    ("eat", r"\beat|\bdrink|\bbite|snack|burger"), ("cheer", r"cheer|celebrat|victory|\bdance|\bwin\b|emote|\bclap|confetti"), ("uppercut", r"uppercut|launcher"), ("kick", r"\bkick|\bknee"),
    ("land", r"\bland(ing)?\b"), ("jump", r"\bjump|\bleap|\bhop\b|double\s*jump"), ("fall", r"\bfall(ing)?\b|free\s*fall"),
    ("run", r"\brun|sprint|\bjog"), ("walk", r"\bwalk|stroll|sneak|crouch"), ("idle", r"\bidle|stance|\bstand|\bbreath|\bsit"),
]
SAY = [(k, re.compile(r, re.I)) for k, r in SAY]
STRIKES = ("slash", "thrust", "blunt", "tool", "punch", "kick", "uppercut", "slam")


def words(clip):
    """the clip's own words: its name (split at capitals), then the finished move it came from, its tags and title"""
    name = re.sub(r"[_\W]+", " ", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(clip.get("name") or ""))).strip()
    src = str((clip.get("source") or {}).get("from") or "")
    src = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", src) if re.match(r"^[A-Za-z]+$", src) else ""
    from .recipes import WORDS
    name = " ".join(w for w in name.split() if not WORDS.get(w.lower())) or name            # "MagicPunch" is a punch, not a spell
    if (clip.get("source") or {}).get("kind") == "starter" and src:                          # a finished move stays what it is, whatever it is called now
        name, src = src, ""
    return name, src, " ".join(str(t) for t in clip.get("tags") or []) + " " + str(clip.get("title") or "")


def kind(clip, info):
    ri = info["rigs"][info["primary"]]
    names = {m["name"] for m in ri["markers"]}
    w = info.get("weapon")
    name, src, tags = words(clip)
    said = lambda t: next((k for k, r in SAY if r.search(t)), None)
    # the finished move it came from says what it is; then its name; the tags hold many other words, so they come last
    say = said(src) or said(name)
    if "Hit" in names:
        if "GroundHit" in names or say == "slam":
            return "slam"
        if say == "uppercut":
            return "uppercut"
        s = next((x for x in ri["strikes"] if x.get("part")), None)
        part = s["part"] if s else "RightHand"
        if w and part in w["parts"]:
            if clip.get("type") == "tool" or re.search(r"pick|axe|shovel|hoe|hammer", str(w["name"]), re.I) and clip.get("type") != "combat":
                return "tool"
            return w["kind"] if w["kind"] in analyze.TRAIL_KINDS else "blunt"
        if say in ("cast", "throw", "shoot", "explode"):
            return say
        return "kick" if "Foot" in part or say == "kick" else "punch"
    if "Release" in names and say not in ("shoot", "throw", "cast"):
        return "shoot" if w and w["kind"] in ("gun", "bow") else "throw"
    say = say or said(tags)
    if say in ("run", "walk", "idle", "fall") or say is None:
        if say is None and ri["loop"]:
            return "walk" if {"FootL", "FootR"} & names else "idle"
        if say is None and "Land" in names:
            return "land"
        return say or "other"
    if say == "slam" or say in STRIKES:                               # no Hit marker: nothing to time a hit with
        return "other"
    return say


def _peak(sp, upto=1.0):
    n = max(1, int(round(len(sp) * upto)))
    return int(np.nanargmax(sp[:n]))


def _speeds(X):
    return np.linalg.norm(np.diff(X, axis=0), axis=1)


def _turn(X, f, least=90):
    """does the point turn around at frame f? (an arm that pulls back and then punches does)"""
    if not 0 < f < len(X) - 1:
        return False
    a, b = X[f] - X[f - 1], X[f + 1] - X[f]
    return bool(a @ b < np.cos(np.radians(least)) * np.linalg.norm(a) * np.linalg.norm(b))


def _plants(y, n):
    """frames where a foot comes down in a loop: the first frame of every stretch near its lowest height"""
    y = np.asarray(y[:n])
    low = y < y.min() + .12
    return [f for f in range(n) if low[f] and not low[f - 1]]


def moments(clip, info, k):
    out = {}
    for rig, ri in info["rigs"].items():
        names = {m["name"] for m in ri["markers"]}
        w, add, n = info.get("weapon"), [], int(round(ri["frames"]))
        mark = lambda name, f: add.append({"name": name, "frame": float(max(0, min(n, f))), "value": ""}) if name not in names else None
        P = lambda pts: analyze.paths_of(clip, rig, pts)
        E = analyze.ENDS[rig]
        if k in STRIKES and ri["strikes"]:                            # the streak: from where the strike gets fast (3 frames at least) until it is slow again after the hit
            pts = analyze.strike_points(rig, w)
            X = P(pts)
            for s in ri["strikes"]:
                h, sp = int(round(s["hit"])), _speeds(X[s["point"]]) if s["point"] else np.zeros(n)
                top = float(np.nanmax(sp[max(0, h - 4):h + 1])) if len(sp) else 0
                e = next((i for i in range(h, min(n, h + 7)) if i < len(sp) and sp[i] < .4 * top), min(n, h + 6))
                go = max(0, min(s["start"], h - 3))
                if s["point"] and not s["tip"]:                       # a hand or foot: only from where it turns around, pulling back is no strike (a weapon can go all the way round)
                    go = next((f for f in range(h - 1, int(go), -1) if _turn(X[s["point"]], f)), go)
                add.append({"name": "Streak", "frame": float(go), "value": ""})
                add.append({"name": "StreakEnd", "frame": float(max(e, h + 1 if h < n else n)), "value": ""})
        if k in ("slash", "blunt", "thrust", "slam") and ri["strikes"]:
            s = ri["strikes"][0]
            if s["start"] >= 4 and k != "slam":
                mark("Ready", s["start"] - 4)                          # the glint just before the blade goes
        elif k == "dash":
            mark("Dash", 1)
        elif k in ("hurt", "guard_broken"):
            mark("Struck", 0)
        elif k == "jump":
            X = P({f: E[f] for f in ("LeftFoot", "RightFoot")})
            up = np.minimum(X["LeftFoot"][:, 1], X["RightFoot"][:, 1])
            f = next((i for i in range(1, n + 1) if up[i] > up[0] + .15), 2)
            mark("Takeoff", f)
        elif k == "parry":
            if "ParryWindowStart" not in names:
                X = P({f: E[f] for f in ("LeftHand", "RightHand")})
                mark("Guard", _peak(sum(_speeds(x) for x in X.values())) + 1)
        elif k == "parry_success":
            X = P({f: E[f] for f in ("LeftHand", "RightHand")})
            mark("Clash", _peak(sum(_speeds(x) for x in X.values()), .6))
        elif k == "draw" and w and w["tips"]:
            pts = analyze.strike_points(rig, w)
            sp = np.max([_speeds(x) for x in P(pts).values()], axis=0)
            top = _peak(sp)
            f = next((i for i in range(top, len(sp)) if sp[i] < .35 * sp[top]), len(sp) - 1)
            mark("Pull", max(0, top - 2)), mark("Drawn", f)
        elif k in ("run", "walk"):
            if not {"FootL", "FootR"} & names and ri["loop"]:
                X = P({f: E[f] for f in ("LeftFoot", "RightFoot")})
                for name, f in (("FootL", "LeftFoot"), ("FootR", "RightFoot")):
                    got = _plants(X[f][:, 1], n)
                    if len(got) == 1:
                        mark(name, got[0])
        elif k in ("cast", "throw", "shoot", "explode", "teleport", "level_up", "heal", "eat", "cheer", "charge"):
            if not {"Release", "Hit"} & names:
                X = P({f: E[f] for f in ("LeftHand", "RightHand")})
                mark("Peak", 0 if k in ("charge", "level_up") and ri["loop"] else _peak(np.max([_speeds(x) for x in X.values()], axis=0)) + 1)
        elif k == "fall":
            mark("Falling", 0)
        if k == "charge" or ri["loop"]:
            mark("Start", 0)
        out[rig] = add
    return out
