"""Suggest sound events for a clip (af bundle <clip> --suggest-sounds). Every event is a plain dict:

    {"id": "snd_footL", "marker": "FootL", "sound": "footstep", "part": "LeftFoot", "volume": 0.5, "pitch": 1.0,
     "pitch_random": 0.08, "volume_random": 0.12, "spatial": "3D", "auto": true}

marker      the KeyframeMarker that fires it (every time it is reached)
sound       a logical name the SoundProvider turns into a sound: footstep, whoosh, impact, thud (BuiltinSounds plays the
            Roblox install's own files for these; an SFX system adapter maps them to its sounds). A content id
            (rbxasset://, rbxassetid://) is played as it is: only ids that are already in the owner's files, never guessed ones.
part        where a 3D sound sits: Root, Torso, Head, LeftHand, RightHand, LeftFoot, RightFoot, or a part of the held
            prop by name (Handle). The runtime maps the logical names onto R6 or R15 parts.
volume, pitch            base values; pitch_random / volume_random: +- that much, picked each time it plays
spatial     "3D" (heard from the part) or "2D" (flat, for the player's own UI-like cues)
auto        true = made by this file; `af bundle --suggest-sounds` replaces these and keeps hand-made ones (auto false)

Suggested: a footstep on every FootL / FootR, a whoosh at the start of every strike (the Swing marker the bundle adds, or the
clip's own), an impact on every Hit, a thud on every Land, and a whoosh on a bow's Release.
"""
from . import analyze

NAMES = ("footstep", "whoosh", "impact", "thud")


def _ev(id_, marker, sound, part, volume, pitch=1.0, pitch_random=0.06, volume_random=0.1, spatial="3D"):
    return {"id": id_, "marker": marker, "sound": sound, "part": part, "volume": round(volume, 3), "pitch": round(pitch, 3),
            "pitch_random": pitch_random, "volume_random": volume_random, "spatial": spatial, "auto": True}


def suggest(clip, info):
    """events for the markers the clip has (and the Swing markers the bundle adds); info = analyze.analyze(clip)"""
    ri = info["rigs"][info["primary"]]
    names = {m["name"] for m in ri["markers"]} | {m["name"] for m in ri["extra"]}
    heavy = info["heavy"]
    w = info["weapon"] or {}
    light = w.get("name") in ("Dagger", "DualLacy") or w.get("kind") == "thrust"
    part = analyze.main_part(ri["strikes"])
    out = []
    if "FootL" in names:
        out.append(_ev("snd_footL", "FootL", "footstep", "LeftFoot", 0.5, 1.0, 0.08, 0.12))
    if "FootR" in names:
        out.append(_ev("snd_footR", "FootR", "footstep", "RightFoot", 0.5, 1.0, 0.08, 0.12))
    if "Swing" in names:
        out.append(_ev("snd_swing", "Swing", "whoosh", part, 0.9 if heavy else 0.7, 0.85 if heavy else (1.15 if light else 1.0)))
    if "Hit" in names:
        out.append(_ev("snd_hit", "Hit", "impact", part, 0.8 if heavy else 0.6, 0.9 if heavy else 1.0, 0.05, 0.08))
    if "Land" in names:
        out.append(_ev("snd_land", "Land", "thud", "Root", 0.9 if heavy else 0.8, 1.0, 0.05, 0.08))
    if "Release" in names:
        out.append(_ev("snd_release", "Release", "whoosh", "RightHand", 0.5, 1.25))
    for marker, sound, vol, pitch in (("Dash", "whoosh", 0.8, 0.95), ("Takeoff", "whoosh", 0.5, 1.1), ("Clash", "impact", 0.7, 1.35), ("Pull", "whoosh", 0.45, 1.35), ("Struck", "impact", 0.45, 1.1)):
        if marker in names and not (marker == "Struck" and info.get("kind") != "guard_broken"):    # (someone who is hit: the hit itself makes the sound)
            out.append(_ev("snd_" + marker.lower(), marker, sound, "Root", vol, pitch))
    return out


def check(events):
    """problems with hand-made events (missing keys, unknown spatial): one line each"""
    bad = []
    for e in events:
        for k in ("marker", "sound"):
            if not e.get(k):
                bad.append("sound event %s has no %s" % (e.get("id", "?"), k))
        if e.get("spatial", "3D") not in ("3D", "2D"):
            bad.append("sound event %s: spatial must be 3D or 2D" % e.get("id", "?"))
    return bad
