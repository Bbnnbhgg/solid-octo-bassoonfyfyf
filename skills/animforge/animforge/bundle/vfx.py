"""Suggest VFX events for a clip (af quick does it for every move, af bundle <clip> --suggest-vfx [--fx blue] for any other): what the move IS decides (moments.kind), the
effects themselves are layered recipes (recipes.py). Every event is a plain dict {"id", "kind", "marker", ...}:

    trail          {"until", "part", "base", "tip", "style": "slash" | "tool" | "limb" | "draw", "theme", "lifetime": 1, "tail": 0.05}   the streak a swing leaves: a stack of bands
                   along a smooth curve (swing.py) between two points of a part (its axes), from the marker to `until` + tail. Without a style: one plain Trail ("color", "transparency", "width", "lifetime" in seconds)
    aura           {"until", "part", "base", "tip", "effect", "theme"}                       a stream along the part (flames on a burning blade)
    effect         {"effect", "part", "point", "dir", "theme", "strength", "delay"}          a layered burst at a point of a part; dir = where it goes, as the character sees it (x right, y up, z back)
    impact         the same with effect "SlashHit" when none is named (older bundles)
    ground         {"effect", "part", ...}                                                   a burst on the ground under the part, in the ground's own colour; nothing in the air
    impact_frame   {"duration", "strength", "who", "near"}      1-3 frames of white flash + a dark silhouette
    shake          {"strength", "duration", "decay", "frequency", "who", "near"}             camera shake, strong on the marker then decaying (strength ~ degrees)
    hitstop        {"duration", "speed"}                        the animation holds for a moment on the hit
    fov            {"degrees", "duration", "who", "near"}       the camera opens for a moment
    flash          {"duration", "strength", "theme"}            the whole body white for a moment (someone who is hit)
    ghosts         {"count", "every", "life", "theme"}          afterimages of the pose
    tracer         {"part", "point", "dir", "length"}           a line of light that flies off (a shot)

"hit": true marks what belongs to a hit that LANDS: a game that decides itself whether it did turns those off and calls AnimForge.Impact (luau\\AnimForge\\README.md).
who: "owner" (only the player who plays it) or "near" (also players within `near` studs, weaker with distance). "R6" / "R15": values of that rig over the event's own.
element: true = only in a theme that is an element: "Hit" plays Hit_fire in fire, Hit_ice in ice, nothing in blue. So one bundle can be played in every theme.
delay: seconds after the marker, for every kind but trail. Nothing shows before a move has been going for WARM seconds: what comes earlier gets the delay it needs.
prio: 1 always, 2 medium and high quality, 3 high only. "auto": true = made here; suggesting again replaces those and keeps hand-made ones.

theme: a colour set of recipes.THEMES; the elements (fire, ice, lightning, dark) also leave something on the blade and on the hit. level: "clean" (only the streak and a small hit),
"full", "max" (bigger, with more on the screen).
"""
import re

import numpy as np

from . import analyze, moments, recipes, swing

LEVELS = ("clean", "full", "max")
KINDS = recipes.KINDS
FIST = {"R6": {"RightHand": ("Right Arm", (0, -1, 0), .55), "LeftHand": ("Left Arm", (0, -1, 0), .55), "RightFoot": ("Right Leg", (0, -.95, 0), .6), "LeftFoot": ("Left Leg", (0, -.95, 0), .6)},
        "R15": {"RightHand": ("RightHand", (0, -.1, 0), .5), "LeftHand": ("LeftHand", (0, -.1, 0), .5), "RightFoot": ("RightFoot", (0, 0, 0), .6), "LeftFoot": ("LeftFoot", (0, 0, 0), .6)}}


def _r(v):
    return [round(float(x), 4) for x in v] if v is not None else None


def trail_points(w, tip):
    """(base, tip) of a weapon's streak in its part's axes: the blade from its middle (head) out, or the outer 65 % of a short blade; a thrust gets a ribbon across its tip
    (two points along the shaft would draw nothing when it moves along the shaft)"""
    if w["kind"] == "thrust":
        return [tip[0], tip[1] + 0.25, tip[2]], [tip[0], tip[1] - 0.25, tip[2]]
    head = w.get("head")
    if head and sum((a - b) ** 2 for a, b in zip(head, tip)) >= 1.0:
        return head, tip
    return [0.35 * x for x in tip], tip


def said(text):
    """(theme, level or None) from what people write: "a blue sword slash", "fire punch", "clean slash", "a jump without effects" """
    t = (text or "").lower()
    if re.search(r"\b(no|without( any)?)\s+(vfx|effects?|fx)\b", t) or t.strip() in ("none", "no", "off"):
        return None, "none"
    ws = re.findall(r"[a-z]+", t)
    theme = next((recipes.WORDS[w] for w in ws if recipes.WORDS.get(w)), None)
    if theme == "fire" and re.search(r"\bfir(e|ing)\s+(a\s+|the\s+|two\s+|my\s+)?(gun|pistol|shot|rifle|bow)", t):
        theme = None                                                             # to fire a gun is no colour
    level = "max" if re.search(r"\b(epic|insane|insanely|ultimate|crazy|huge|massive|overpowered)\b", t) else "clean" if re.search(r"\b(clean|simple|subtle|minimal)\b", t) else None
    return theme, level


_ABOUT = r"\b(with|and|in|a|an|the|of|some|any|no|without)\b|\b(vfx|fx|effects?|sparks?|trails?|streaks?|glow(ing)?|aura|particles?|shockwaves?|colou?r(ed|s)?|epic|insane(ly)?|ultimate|crazy|huge|massive|overpowered|clean|simple|subtle|minimal|max|full)\b"


def plain(text, colours=False):
    """the words without the ones about effects: what the move itself is ("a blue sword slash with sparks" -> "sword slash"; colours: "blue sword slash")"""
    t = re.sub(_ABOUT, " ", (text or "").lower())
    keep = colours or said(text)[0] is None                                                 # (to fire a gun)
    return " ".join(w for w in re.findall(r"[a-z0-9]+", t) if keep or not recipes.WORDS.get(w))


def _strike(clip, rig, info, k):
    """how the striking point moves at the Hit, as the character sees it: its direction, and for a hand or a foot the ribbon across its path"""
    ri, w = info["rigs"][rig], info.get("weapon")
    s = ri["strikes"][0]
    part, tip = s.get("part") or "RightHand", s.get("tip")
    limb = tip is None
    real, mid, half = FIST[rig].get(part, FIST[rig]["RightHand"]) if limb else (part, tip, 0)
    pts = {"at": (real, mid)}
    for i, a in enumerate("xyz"):
        pts[a] = (real, tuple(mid[j] + (1 if i == j else 0) for j in range(3)))
    X = analyze.paths_of(clip, rig, pts)
    h = int(round(s["hit"]))
    a = max(0, h - 2)
    v = X["at"][h] - X["at"][a]
    n = np.linalg.norm(v)
    out = {"dir": _r(v / n) if n > 1e-3 else [0, 0, -1], "part": part}
    if limb:
        lo = max(0, min(int(s["start"]), h - 1))
        best = None
        for i, ax in enumerate("xyz"):
            D = X[ax][lo:h + 1] - X["at"][lo:h + 1]
            V = np.diff(X["at"][lo:h + 1], axis=0)
            along = float(np.abs((D[:-1] * V).sum(1)).sum() / max(1e-6, np.linalg.norm(V, axis=1).sum()))
            score = along - .25 * float(np.abs(D[:, 1]).mean())
            if best is None or score < best[0]:
                best = (score, i)
        e = np.eye(3)[best[1]] * half
        out.update(base=_r(np.array(mid) - e), tip=_r(np.array(mid) + e), point=_r(mid))
    return out


def _ev(id_, kind_, marker, **k):
    return dict({"id": "vfx_" + id_, "kind": kind_, "marker": marker}, **{a: b for a, b in k.items() if b is not None}, auto=True)


DASH = {"left": [1, 0, 0], "right": [-1, 0, 0], "back": [0, 0, -1], "backward": [0, 0, -1], "backwards": [0, 0, -1]}          # the air goes the other way


def suggest(clip, info, theme=None, level=None):
    level = level or "full"
    if level == "none":
        return []
    theme = theme or "white"
    k = moments.kind(clip, info)
    ri, w = info["rigs"][info["primary"]], info["weapon"]
    names = {m["name"] for m in ri["markers"]} | {m["name"] for m in ri["extra"]}
    clean, big = level == "clean", 1.35 if level == "max" else 1.0
    heavy, T, out = info["heavy"], {"theme": theme}, []
    add = lambda *a, **b: out.append(_ev(*a, **b))
    screen = {"who": "near", "near": 20, "hit": True}

    def hurt(marker, frame, shake, stop, fov, hit=True):
        s = dict(screen, hit=hit or None)
        if clean:
            frame, fov, shake, stop = 0, 0, shake * .5, 0
        if frame:
            add("impact_frame", "impact_frame", marker, duration=round(.03 + .05 * frame, 3), strength=round(min(1, frame * big), 2), **s)
        if shake:
            add("shake", "shake", marker, strength=round(shake * big, 2), duration=.4 if shake > 1 else .32, decay=.11 if shake > 1 else .085, frequency=18, **s)
        if stop:
            add("hitstop", "hitstop", marker, duration=stop, speed=.04, hit=hit or None)
        if fov:
            add("fov", "fov", marker, degrees=round(fov * big, 1), duration=.28, **s)

    if k in moments.STRIKES and ri["strikes"]:
        per = {rig: _strike(clip, rig, info, k) for rig in info["rigs"]}
        me = per[info["primary"]]
        other = lambda *keys: {rig: {x: p[x] for x in keys if x in p} for rig, p in per.items() if rig != info["primary"] and any(p.get(x) != me.get(x) for x in keys)}
        part, weapon = me["part"], bool(w and me["part"] in w["parts"])
        small = k in ("kick", "punch") and re.search(r"\blight\b|\bjab\b", " ".join(moments.words(clip)[:2]), re.I)
        go, end = "Streak" if "Streak" in names else "Swing", "StreakEnd" if "StreakEnd" in names else "Hit"
        if go in names and end in names:
            if weapon:
                for p in analyze.moving_parts(ri["strikes"], w):
                    tip = next((s["tip"] for s in ri["strikes"] if s.get("part") == p and s.get("tip")), None) or list(w["tips"].values())[0]
                    base, end_ = trail_points(w, tip)
                    add("trail_%s" % p, "trail", go, until=end, part=p, base=_r(base), tip=_r(end_), style="tool" if k == "tool" else "slash", lifetime=round((1.2 if heavy and k != "slam" else 1) * big, 2),
                        tail=.05, **T)
                    add("aura_%s" % p, "aura", go, until=end, part=p, base=_r(base), tip=_r(tip), effect="Aura", element=True, tail=.2, **T)
                    if "Ready" in names and not clean:
                        add("glint_%s" % p, "effect", "Ready", effect="Glint", part=p, point=_r(tip), follow=True, strength=.75, prio=2, **T)
            else:
                add("trail", "trail", go, until=end, part=part, base=me["base"], tip=me["tip"], style="limb", lifetime=round((1.3 if heavy else 1) * big, 2), tail=.04, **T, **other("base", "tip"))
                add("aura", "aura", go, until=end, part=part, base=me["base"], tip=me["tip"], effect="Aura", element=True, tail=.15, **T, **other("base", "tip"))
                if not clean:
                    add("wind", "effect", go, effect="StrikeWind", part=part, point=me["point"], dir=me["dir"], delay=.045, strength=round((1.3 if heavy or k == "kick" else 1) * big, 2), prio=2, **T,
                        **other("point", "dir"))
        if weapon:
            tip = next((s["tip"] for s in ri["strikes"] if s.get("tip")), None) or list(w["tips"].values())[0]
            base, tip = trail_points(w, tip)
            at = [a + (b - a) * (1 if k in ("tool", "slam", "thrust") else .72) for a, b in zip(base, tip)]
        else:
            at = me["point"]
        where = dict(part=part, point=_r(at), dir=me["dir"], hit=True, **T)
        rigged = other("dir") if weapon else other("dir", "point")
        if k == "tool":
            hit = "Hit"
            add("hit", "effect", hit, effect="RockHit", strength=round((1.55 if heavy else 1.1) * big, 2), needs_ground=True, **dict(where, dir=[-.25 * me["dir"][0], .8, .55]))
            hurt(hit, 0, .9 if heavy else .6, .06 if heavy else .045, 0)
        elif k == "slam":
            g = "GroundHit" if "GroundHit" in names else "Hit"
            add("slam", "ground", g, effect="SlamGround", part=part, point=_r(at), strength=round(.9 * big, 2), **T)
            hurt(g, .6, 1.9, .09, 5, hit=False)
        else:
            name = "SlashHit" if weapon else "PunchHit"
            name = "HeavyHit" if heavy and not clean else name
            size = (.8 if small else 1.15 if k in ("punch", "kick") and not heavy else 1.1 if k == "uppercut" else 1) * (.8 if clean else 1)
            add("hit", "effect", "Hit", effect=name, strength=round(size * big, 2), **where, **rigged)
            if weapon and name == "HeavyHit":
                add("cut", "effect", "Hit", effect="SlashHit", strength=round(big, 2), prio=2, **where, **rigged)
            f = .55 if heavy else .25
            hurt("Hit", f, 1.5 if heavy else .8, .09 if heavy else .055, 4 if heavy else 0)
        if k != "tool":
            add("hit_element", "effect", "Hit", effect="Hit", element=True, strength=round((1.25 if heavy else 1) * big, 2), **dict(where, hit=None if k == "slam" else True), **rigged)
        if k == "uppercut" and not clean:
            add("launch", "ground", "Hit", effect="LaunchDust", part="Root", **T)
        elif heavy and k in ("punch", "kick") and not clean:
            add("step", "ground", "Hit", effect="LandDust", part="Root", strength=.9, prio=2, **T)
    elif k == "shoot":
        for i, p in enumerate(w["parts"] if w else ["RightHand"]):
            tip = list(w["tips"].values())[0] if w and w["tips"] else None
            v = _aim(clip, info, p)
            add("muzzle_%s" % p, "effect", "Release" if "Release" in names else "Peak", effect="Muzzle", part=p, point=_r(tip), dir=v, strength=round(big, 2), theme=theme)
            add("tracer_%s" % p, "tracer", "Release" if "Release" in names else "Peak", part=p, point=_r(tip), dir=v, length=70, theme=theme)
        hurt("Release" if "Release" in names else "Peak", 0, .7, 0, 2.5, hit=False)
    elif k == "dash":
        ws = " ".join(moments.words(clip)).lower()
        d = next((v for a, v in DASH.items() if re.search(r"\b%s\b" % a, ws)), [0, 0, 1])
        add("wind", "effect", "Dash", effect="DashWind", part="Torso", dir=d, strength=round(big, 2), **T)
        add("dust", "ground", "Dash", effect="DashDust", part="Root", strength=round(big, 2), **T)
        if not clean:
            add("ghosts", "ghosts", "Dash", count=4 if level == "max" else 3, every=.05, life=.3, prio=2, **T)
            add("fov", "fov", "Dash", degrees=round(4 * big, 1), duration=.35, who="owner")
        add("dash_element", "effect", "Dash", effect="Hit", element=True, part="Torso", strength=.7, prio=2, **T)
    elif k == "jump":
        add("dust", "ground", "Takeoff", effect="JumpDust", part="Root", strength=round(big, 2), **T)
    elif k == "land":
        m = "Land" if "Land" in names else "Peak"
        add("dust", "ground", m, effect="SlamGround" if heavy else "LandDust", part="Root", strength=round((.7 if heavy else 1.15) * big, 2), **T)
        add("shake", "shake", m, strength=1.4 if heavy else .45, duration=.3, decay=.08, frequency=16, who="near", near=20)
    elif k == "fall":
        add("wind", "aura", "Falling", part="Root", base=[-1.4, -2.6, 0], tip=[1.4, -2.6, 0], effect="FallWind", **T)
    elif k in ("run", "walk"):
        fast = k == "run"
        for m, p in (("FootL", "LeftFoot"), ("FootR", "RightFoot")):
            if m in names:
                add(m.lower(), "ground", m, effect="RunDust" if fast else "StepDust", part=p, strength=round((1.0 if fast else .95) * big, 2), prio=2, **T)
        if w:
            _hold(add, w, T)
    elif k == "parry":
        m = next((x for x in ("ParryWindowStart", "Guard") if x in names), None)
        if m:
            add("guard", "effect", m, effect="GuardUp", part="Torso", point=[0, .5, -1.6], strength=round(1.1 * big, 2), **T)
    elif k == "parry_success":
        add("clash", "effect", "Clash", effect="Clash", part="Torso", point=[0, .5, -2], dir=[0, .5, -1], strength=round((.8 if clean else 1) * big, 2), **T)
        hurt("Clash", .4, 1.1, .08, 3, hit=False)
        add("clash_element", "effect", "Clash", effect="Hit", element=True, part="Torso", point=[0, .5, -2], strength=round(big, 2), **T)
    elif k == "guard_broken":
        add("shatter", "effect", "Struck", effect="Shatter", part="Torso", point=[0, .4, -1.4], dir=[0, .3, 1], strength=round(big, 2), **T)
        hurt("Struck", .4, 1.2, 0, 0, hit=False)
        add("flash", "flash", "Struck", duration=.14, strength=.55, **T)
    elif k == "hurt":
        ws = " ".join(moments.words(clip)).lower()
        side = [1.1, .3, 0] if "right" in ws else [-1.1, .3, 0] if "left" in ws else [0, -.2 if "stomach" in ws else .4, -.7]
        d = [-side[0], .35, .9 if not side[0] else 0]
        add("hurt", "effect", "Struck", effect="Hurt", part="Torso", point=side, dir=d, strength=round(1.25 * big, 2), **T)
        add("flash", "flash", "Struck", duration=.13, strength=.55, **T)
        add("hurt_element", "effect", "Struck", effect="Hit", element=True, part="Torso", point=side, strength=.7, **T)
    elif k == "draw" and w and w["tips"]:
        for p in w["parts"][:2]:
            base, tip = trail_points(w, list(w["tips"].values())[0])
            add("trail_%s" % p, "trail", "Pull", until="Drawn", part=p, base=_r(base), tip=_r(tip), style="draw", lifetime=1, tail=.02, **T)
            add("glint_%s" % p, "effect", "Drawn", effect="Glint", part=p, point=_r(tip), follow=True, strength=1.1, **T)
        _hold(add, w, T, "Pull")
    elif k in EXTRA:
        m = next((x for x in ("Release", "Hit", "Peak", "Start") if x in names), None)
        name, part, point, d, strength, shake = EXTRA[k]
        if m:
            own = {"heal": "green", "level_up": "gold", "explode": "fire", "eat": "gold", "cast": "blue", "charge": "blue", "teleport": "purple"}.get(k) if theme == "white" else theme
            add(name.lower(), "effect" if name not in ("LevelUp",) else "ground", m, effect=name, part=part, point=point, dir=d, strength=round(strength * big, 2), theme=own or theme, needs_ground=name == "Explosion" or None)
            if shake and not clean:
                hurt(m, .6 if shake > 1.5 else 0, shake, 0, 5 if shake > 1.5 else 0, hit=False)
            if k in ("cast", "throw"):
                add("cast_element", "effect", m, effect="Hit", element=True, part=part, point=point, dir=d, strength=.8, **T)
    elif k == "idle" and w:
        _hold(add, w, T)
    return _warm(out, clip, info)


def _warm(events, clip, info):
    """the body moves first: what would come in the first WARM seconds of a move waits until then (a loop does it by itself when it begins: Plays.luau; a streak too: swing.py)"""
    def wait(e, ri):
        at = [m["frame"] / float(clip["fps"]) for m in ri["markers"] + ri["extra"] if m["name"] == e["marker"]]
        return max(e.get("delay") or 0, 0 if ri["loop"] or not at else round(swing.WARM - min(at), 3))

    for e in events:
        if e["kind"] == "trail":
            continue
        per = {rig: wait(e, ri) for rig, ri in info["rigs"].items()}                         # (a marker can come earlier on one body than on the other)
        me = per[info["primary"]]
        for rig, d in per.items():
            if abs(d - me) > .001:
                e[rig] = dict(e.get(rig) or {}, delay=d)
        if me:
            e["delay"] = me
    return events


EXTRA = {"cast": ("Cast", "RightHand", [0, -.4, 0], [0, 0, -1], 1, .5), "throw": ("Whoosh", "RightHand", None, [0, .2, -1], 1, 0), "heal": ("Heal", "Root", None, None, 1, 0),
         "level_up": ("LevelUp", "Root", None, None, 1, .7), "charge": ("Charge", "Torso", None, None, 1, 0), "explode": ("Explosion", "Root", None, None, 1, 2.2),
         "teleport": ("Poof", "Torso", None, None, 1, 0), "eat": ("Crumbs", "Head", [0, -.3, -.65], [0, .3, -1], 1, 0), "cheer": ("Confetti", "Head", [0, 1.4, 0], None, 1, 0)}


def _hold(add, w, T, marker="Start"):
    """an element (fire, ice ...) burns on the weapon the whole time; the plain colours show nothing"""
    for p in w["parts"]:
        if w["tips"]:
            base, tip = trail_points(w, list(w["tips"].values())[0])
            add("hold_%s" % p, "aura", marker, part=p, base=_r(base), tip=_r(tip), effect="Aura", element=True, **T)


def _aim(clip, info, part):
    """where a gun points at the shot, as the character sees it (along its barrel: from the grip to the muzzle)"""
    ri = info["rigs"][info["primary"]]
    f = next((m["frame"] for m in ri["markers"] if m["name"] == "Release"), ri["frames"] / 2)
    a = (info.get("weapon") or {}).get("shaft")
    if not a:
        return [0, 0, -1]
    X = analyze.paths_of(clip, info["primary"], {"a": (part, (0, 0, 0)), "b": (part, tuple(a))})
    v = X["b"][int(round(f))] - X["a"][int(round(f))]
    return _r(v / max(1e-6, np.linalg.norm(v)))


def markers(events):
    """the markers these events need that a bundle has to add"""
    return {e["marker"] for e in events} | {e["until"] for e in events if e.get("until")}


def check(events):
    bad = []
    for e in events:
        who = "vfx event %s" % e.get("id", "?")
        if e.get("kind") not in KINDS:
            bad.append("%s: kind must be one of %s" % (who, ", ".join(KINDS)))
        if not e.get("marker"):
            bad.append("%s has no marker" % who)
        if e.get("kind") in ("effect", "ground", "aura") and not e.get("effect"):
            bad.append("%s (%s) names no effect" % (who, e["kind"]))
        if e.get("theme") and e["theme"] not in recipes.THEMES:
            bad.append("%s: theme must be one of %s" % (who, ", ".join(recipes.THEMES)))
    return bad
