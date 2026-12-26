"""Neutral template pose sets: what `af run` poses before a person or an AI does (the spec's note says what to edit).

Every key is anchored to a timing moment: "at": [moment] or [moment_a, moment_b, u] = a + u * (b - a), in clip frames. The moments
come from the video (timing.json) or, for text prompts, from the template's own default timing ("moments", 30 fps;
"strike" = the template's strike length in frames, kept for videos too):
    combat / tool   start, windup_start, strike_start, hit, recovery_end, end
    emote           start, onset, peak, settle, end
    locomotion      one cycle, scaled from the template's own frames to the detected period (keys and ground speed together)
"like": "<key name>" copies an earlier key's pose (and its per-rig overrides); "optional" keys are dropped when they would land on
top of the key before them. Per-rig overrides ("rig") are given by key name and written into the spec by frame.

Pose sets: slash (one-handed overhead diagonal chop), punch (right
cross from a guard, with a held load like the slash's cocked pose), walk (read from specs\\Example\\SwordSlash.json at run time, so it
follows that spec as it is improved; the snapshot below is the fallback), cheer (both arms up), wave (right arm), tool (the slash
chop as ready / raise / peak / recovery). Poses use the keypose kit's description (animforge\\keypose\\kit.py).
"""
import copy
import os
import re

from ..core import clip as C, paths

L, R = "L", "R"
LOCK = {"L": {"lock": True}, "R": {"lock": True}}
NEUTRAL = {"hips": [0, -0.05, 0], "body": [0, 2, 0], "chest": [0, 1, 0], "head": [0, 0, 0],
           "arms": {"R": {"dir": [8, -80], "ext": 0.95}, "L": {"dir": [8, -80], "ext": 0.95}},
           "feet": {"L": {"at": [-0.6, 0.0]}, "R": {"at": [0.6, 0.0]}}}

# ------------------------------------------------------------------------------------------------ combat: slash (SwordSlash)
SLASH_POSES = {
    "ready": {"hips": [0, -0.15, 0], "body": [5, 4, 0], "chest": [3, 3, 0], "head": [-8, 0, 0],
              "arms": {"R": {"dir": [45, -52], "front": [45, 30], "elbow": [140, -20], "wrist": [-12, 0]},
                       "L": {"dir": [25, -68], "ext": 0.9, "space": "world", "elbow": [150, -30]}},
              "feet": {"L": {"at": [-0.64, -0.35], "yaw": 0}, "R": {"at": [0.64, 0.3], "yaw": 5}}},
    "windup_a": {"hips": [0, -0.12, 0.04], "body": [5, 0, 0], "chest": [14, -4, 0], "head": [-16, 0, 0],
                 "arms": {"R": {"dir": [-3.0, 44.9], "front": [-177.0, 44.9], "space": "chest"},
                          "L": {"dir": [12, -35], "ext": 0.95, "space": "chest"}}, "feet": LOCK},
    "cocked": {"hips": [0, -0.1, 0.08], "body": [6, -3, 0], "chest": [20, -8, 0], "head": [-22, 4, 0],
               "arms": {"R": {"dir": [-171.8, 69.8], "front": [178.9, -20.0], "space": "chest"},
                        "L": {"dir": [15, -20], "ext": 0.95, "space": "chest"}}, "feet": LOCK},
    "swing": {"hips": [0, -0.18, 0], "body": [0, 5, 0], "chest": [-6, 6, 0], "head": [5, 2, 0],
              "arms": {"R": {"dir": [-0.5, 10.0], "front": [-163.5, 79.6], "space": "chest"},
                       "L": {"dir": [50, -35], "ext": 0.9, "space": "chest"}}, "feet": LOCK},
    "hit": {"hips": [0, -0.22, -0.08], "body": [-8, 12, 0], "chest": [-20, 4, 0], "head": [22, 0, 0],
            "arms": {"R": {"dir": [5.2, -59.9], "front": [-1.7, 30.0], "space": "chest"},
                     "L": {"dir": [62, -55], "ext": 0.9, "space": "chest"}}, "feet": LOCK},
    "follow": {"hips": [0, -0.22, -0.08], "body": [-8, 12, 0], "chest": [-20, 4, 0], "head": [22, -1, 0],
               "arms": {"R": {"dir": [35.4, -65.2], "front": [-5.4, 19.3], "space": "chest", "wrist": [-18, 0]},
                        "L": {"dir": [55, -58], "ext": 0.9, "space": "chest"}}, "feet": LOCK},
    "recover": {"hips": [0, -0.19, -0.06], "body": [-8, 9, 0], "chest": [-18, 3, 0], "head": [20, -1, 0],
                "arms": {"R": {"dir": [35.4, -65.2], "front": [-5.4, 19.3], "space": "chest", "wrist": [-38, 0]},
                         "L": {"dir": [45, -62], "ext": 0.9, "space": "chest"}}, "feet": LOCK},
}
SLASH_R6 = {
    "ready": {"body": [4, 4, 0], "chest": [0, 3, 0], "free_root": "yz",
              "feet": {"L": {"at": [-0.65, -0.15], "yaw": 0}, "R": {"at": [0.65, 0.15], "yaw": 0}}},
    "windup_a": {"body": [4, 0, 0], "chest": [6, -4, 0], "free_root": "yz"},
    "cocked": {"body": [4, -3, 0], "chest": [8, -8, 0], "free_root": "yz"},
    "swing": {"body": [0, 5, 0], "chest": [-2, 6, 0], "hips": [0, -0.12, 0], "free_root": "yz"},
    "hit": {"body": [-4, 6, 0], "chest": [-8, 8, 0], "hips": [0, -0.14, -0.06], "free_root": "yz"},
    "follow": {"body": [-4, 6, 0], "chest": [-8, 8, 0], "hips": [0, -0.14, -0.06], "free_root": "yz"},
    "recover": {"body": [-4, 4, 0], "chest": [-8, 5, 0], "hips": [0, -0.11, -0.05], "free_root": "yz",
                "arms": {"R": {"dir": [74.9, -74.5], "front": [-1.0, 3.9], "space": "chest"}}},
}


def _strike_keys(names):
    """the slash / tool key list; names maps the slash's key names to this template's"""
    n = lambda k: names.get(k, k)
    return [
        {"name": n("ready"), "at": ["start"], "tags": ["key"], "pose": SLASH_POSES["ready"], "src": "ready"},
        {"name": n("ready") + "_hold", "at": ["windup_start"], "tags": ["key", "hold"], "like": n("ready"), "optional": True},
        {"name": n("windup_a"), "at": ["windup_start", "strike_start", 3 / 7], "tags": ["key"], "pose": SLASH_POSES["windup_a"], "src": "windup_a"},
        {"name": n("cocked"), "at": ["windup_start", "strike_start", 5 / 7], "tags": ["key"], "pose": SLASH_POSES["cocked"], "src": "cocked"},
        {"name": n("cocked") + "_hold", "at": ["strike_start"], "tags": ["windup", "hold"], "like": n("cocked")},
        {"name": n("swing"), "at": ["strike_start", "hit", 0.5], "tags": ["key"], "pose": SLASH_POSES["swing"], "src": "swing"},
        {"name": n("hit"), "at": ["hit"], "tags": ["hit"], "pose": SLASH_POSES["hit"], "src": "hit"},
        {"name": n("follow"), "at": ["hit", "recovery_end", 2 / 3], "tags": ["key"], "pose": SLASH_POSES["follow"], "src": "follow"},
        {"name": n("recover"), "at": ["recovery_end"], "tags": ["key"], "pose": SLASH_POSES["recover"], "src": "recover"},
    ]


def _r6(names):
    return {names.get(k, k): v for k, v in SLASH_R6.items()}


TOOL_NAMES = {"windup_a": "raise_a", "cocked": "raise", "hit": "peak", "recover": "recovery"}

# ------------------------------------------------------------------------------------------------ combat: punch (right cross)
GUARD = {"hips": [0, -0.1, 0], "body": [-6, 4, 0], "chest": [-4, 2, 0], "head": [10, 2, 0],
         "arms": {"R": {"dir": [28, -32], "ext": 0.62}, "L": {"dir": [18, -26], "ext": 0.66}},
         "feet": {"L": {"at": [-0.62, -0.2], "yaw": 0}, "R": {"at": [0.62, 0.2], "yaw": 0}}}
PUNCH_POSES = {
    "guard": GUARD,
    "load": {"hips": [0, -0.13, 0.03], "body": [6, 4, 0], "chest": [10, 3, 0], "head": [-14, 3, 0],
             "arms": {"R": {"dir": [40, -40], "ext": 0.55}, "L": {"dir": [14, -20], "ext": 0.68}}, "feet": LOCK},
    "hit": {"hips": [0, -0.15, -0.06], "body": [-10, 9, 0], "chest": [-14, 5, 0], "head": [22, 2, 0],
            "arms": {"R": {"dir": [4, -6], "ext": 1.0}, "L": {"dir": [26, -40], "ext": 0.6}}, "feet": LOCK},
    "follow": {"hips": [0, -0.15, -0.06], "body": [-10, 9, 0], "chest": [-13, 5, 0], "head": [21, 2, 0],
               "arms": {"R": {"dir": [8, -12], "ext": 0.92}, "L": {"dir": [26, -40], "ext": 0.6}}, "feet": LOCK},
}
PUNCH_R6 = {"guard": {"body": [0, 3, 0], "chest": [-3, 2, 0], "arms": {"R": {"dir": [20, -48]}, "L": {"dir": [14, -44]}}, "free_root": "yz"},
            "load": {"body": [0, 3, 0], "chest": [6, 3, 0], "arms": {"R": {"dir": [32, -58]}, "L": {"dir": [10, -40]}}, "free_root": "yz"},
            "hit": {"body": [-4, 6, 0], "chest": [-8, 4, 0], "arms": {"L": {"dir": [24, -58]}}, "free_root": "yz"},
            "follow": {"body": [-4, 6, 0], "chest": [-8, 4, 0], "arms": {"L": {"dir": [24, -58]}}, "free_root": "yz"}}

# ------------------------------------------------------------------------------------------------ locomotion: walk (Walk.json v3)
WALK_KEYS = [
    {"f": 5, "tags": ["contact_L", "key"], "pose": {"hips": [0, -0.08, 0], "body": [5, 3, 0], "chest": [-9, 1, 0], "head": [4, -2, 0],
     "feet": {"L": {"at": [-0.5, -0.392], "on": "heel", "pitch": 15}, "R": {"lock": True, "on": "toe", "pitch": -35}},
     "arms": {"R": {"dir": [12, -66], "ext": 0.93}, "L": {"dir": [160, -70], "ext": 0.99}}}},
    {"f": 8, "tags": ["key"], "pose": {"hips": [0, -0.1, 0], "body": [4, 3, 3], "chest": [-7, 1, 0], "head": [3, -2, -1],
     "feet": {"L": {"lock": True, "on": "heel", "pitch": 6}}, "legs": {"R": {"swing": -18, "knee": 60, "ankle": -10}},
     "arms": {"R": {"dir": [14, -70], "ext": 0.93}, "L": {"dir": [158, -74], "ext": 0.99}}}},
    {"f": 14.5, "tags": ["key", "passing"], "pose": {"hips": [0, -0.02, 0], "body": [0, 3, 5], "chest": [0, 1, -1], "head": [0, -2, -2],
     "feet": {"L": {"lock": True, "on": "flat", "pitch": 0}}, "legs": {"R": {"swing": 4, "knee": 70, "ankle": 0}},
     "arms": {"R": {"dir": [60, -84], "ext": 0.95}, "L": {"dir": [120, -84], "ext": 0.97}}}},
    {"f": 19, "tags": ["key"], "pose": {"hips": [0, -0.05, 0], "body": [-3, 3, 3.5], "chest": [6, 1, 0], "head": [-3, -2, -1],
     "feet": {"L": {"lock": True, "on": "toe", "pitch": -18}}, "legs": {"R": {"swing": 23, "knee": 45, "ankle": 10}},
     "arms": {"R": {"dir": [150, -76], "ext": 0.99}, "L": {"dir": [14, -78], "ext": 0.93}}}},
    {"f": 0, "like": 3, "mirror": True, "tags": ["key"]},
    {"f": 24, "like": 0, "mirror": True, "tags": ["contact_R", "key"]},
    {"f": 27, "like": 1, "mirror": True, "tags": ["key"]},
    {"f": 33.5, "like": 2, "mirror": True, "tags": ["key", "passing"]},
    {"f": 21.5, "like": 3, "tags": ["key"], "pose": {"legs": {"R": {"swing": 26, "knee": 25, "ankle": 15}},
     "arms": {"R": {"dir": [152, -73], "ext": 0.99}, "L": {"dir": [13, -71], "ext": 0.94}}, "body": [-1, 3, 1.5], "chest": [3, 1, 0], "head": [-2, -2, 0]}},
    {"f": 2.5, "like": 8, "mirror": True, "tags": ["key"]},
]
WALK_R15 = {
    "8": {"feet": {"L": {"on": "flat", "pitch": 0}, "R": {"at": [0.5, 0.66], "y": 0.1, "on": "toe", "pitch": -50}}, "hips": [0, -0.12, 0],
          "arms": {"R": {"ext": 0.975}, "L": {"ext": 0.995}}},
    "14.5": {"feet": {"R": {"at": [0.5, 0.0], "y": 0.19, "on": "flat", "pitch": -5}}, "hips": [0, 0.0, 0], "arms": {"R": {"ext": 0.985}, "L": {"ext": 0.985}}},
    "19": {"feet": {"R": {"at": [0.5, -0.3], "y": 0.1, "on": "heel", "pitch": 8}, "L": {"on": "toe", "pitch": -10}}, "hips": [0, -0.03, 0],
           "arms": {"R": {"ext": 0.995}, "L": {"ext": 0.975}}},
    "21.5": {"feet": {"R": {"at": [0.5, -0.44], "y": 0.05, "on": "heel", "pitch": 14}, "L": {"on": "toe", "pitch": -22}}, "hips": [0, -0.07, 0],
             "arms": {"R": {"ext": 0.995}, "L": {"ext": 0.975}}},
    "5": {"hips": [0, -0.1, 0], "feet": {"R": {"on": "toe", "pitch": -40}}, "arms": {"R": {"ext": 0.975}, "L": {"ext": 0.995}}},
}

# ------------------------------------------------------------------------------------------------ emotes
def _both(d, **kw):
    return {"R": dict(d, **kw), "L": dict(d, **kw)}


CHEER = {"dip": {"body": [0, 5, 0], "chest": [0, 6, 0], "head": [0, 8, 0], "arms": _both({"dir": [35, -50], "ext": 0.9})},
         # arms up and a little forward, elbows pointing forward: raised out to the side past level, an arm box (pivoting on its
         # inner edge, both rigs) swings into the head; on R15 the default elbow (down and back) also rolls the upper arm in
         "peak": {"body": [0, 0, 0], "chest": [0, -2, 0], "head": [0, -5, 0], "arms": _both({"dir": [20, 70], "ext": 0.95, "elbow": [0, -30]})}}
WAVE = {"raise": {"chest": [0, 1, -3], "head": [0, 0, -4], "arms": {"R": {"dir": [85, 35], "ext": 0.9}}},
        "a": {"chest": [0, 0, -4], "head": [0, -3, -5], "arms": {"R": {"dir": [78, 60], "ext": 0.95}}},
        "b": {"chest": [0, 0, -4], "head": [0, -3, -5], "arms": {"R": {"dir": [100, 48], "ext": 0.95}}}}


def _pose(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if k == "arms":
            for s, a in v.items():
                out["arms"][s] = dict(out["arms"].get(s, {}), **a)
        else:
            out[k] = copy.deepcopy(v)
    return out


TEMPLATES = {
    "slash": {"type": "combat", "frames": 16, "priority": "Action", "strike": 3,
              "moments": {"windup_start": 0, "strike_start": 7, "hit": 10, "recovery_end": 16},
              "keys": _strike_keys({}), "rig": {"R6": _r6({})}, "tags": ["slash", "attack", "template"],
              "edit": "the blade's arc: 'cocked' (blade behind the right shoulder), 'swing' (mid-arc) and 'hit' (tip in front at chest "
                      "height) set the chop plane; turn 'body'/'chest' to match the reference's twist; R6 values live in rig.R6"},
    "punch": {"type": "combat", "frames": 14, "priority": "Action", "strike": 3,
              "moments": {"windup_start": 1, "strike_start": 4, "hit": 7, "recovery_end": 14},
              "keys": [{"name": "guard", "at": ["start"], "tags": ["key"], "pose": PUNCH_POSES["guard"]},
                       {"name": "guard_hold", "at": ["windup_start"], "tags": ["key", "hold"], "like": "guard", "optional": True},
                       {"name": "load", "at": ["windup_start", "strike_start", 0.6], "tags": ["key"], "pose": PUNCH_POSES["load"]},
                       {"name": "load_hold", "at": ["strike_start"], "tags": ["windup", "hold"], "like": "load"},
                       {"name": "hit", "at": ["hit"], "tags": ["hit"], "pose": PUNCH_POSES["hit"]},
                       {"name": "follow", "at": ["hit", "recovery_end", 0.4], "tags": ["key"], "pose": PUNCH_POSES["follow"]},
                       {"name": "recover", "at": ["recovery_end"], "tags": ["key"], "like": "guard"}],
              "rig": {"R6": PUNCH_R6}, "tags": ["punch", "attack", "fists", "template"],
              "edit": "'load' (fist pulled back, shoulders turned right) and 'hit' (arm straight at the target, shoulders turned left); "
                      "the guard height of both fists; R6 arms are rigid, so their guard is set in rig.R6"},
    "tool": {"type": "tool", "frames": 18, "priority": "Action", "strike": 3,
             "moments": {"windup_start": 0, "strike_start": 8, "hit": 11, "recovery_end": 18},
             "keys": _strike_keys(TOOL_NAMES), "rig": {"R6": _r6(TOOL_NAMES)}, "tags": ["tool", "swing", "template"],
             "edit": "an overhead one-handed chop: 'raise' (tool up behind the shoulder), 'peak' (the contact: tool head where the work is) "
                     "and 'recovery'; a two-handed tool also needs the left hand on the handle (arms.L)"},
    "walk": {"type": "locomotion", "frames": 38, "priority": "Movement", "loop": True, "ground_speed": 2.82, "contacts": {"L": 5, "R": 24},
             "cycle_keys": WALK_KEYS, "cycle_rig": {"R15": WALK_R15}, "tags": ["walk", "template"], "spec": {"swing_legs": "joints"},
             "edit": "stride: the feet 'at' positions and ground_speed (studs/s) together; arm swing 'dir'; the body lean"},
    "cheer": {"type": "emote", "frames": 45, "priority": "Action",
              "moments": {"onset": 4, "peak": 16, "settle": 40},
              "keys": [{"name": "ready", "at": ["start"], "tags": ["key"], "pose": NEUTRAL},
                       {"name": "ready_hold", "at": ["onset"], "tags": ["key", "hold"], "like": "ready", "optional": True},
                       {"name": "peak", "at": ["peak"], "tags": ["key", "hold"], "pose": _pose(NEUTRAL, CHEER["peak"])},
                       {"name": "peak_hold", "at": ["peak", "settle", 0.55], "tags": ["hold"], "like": "peak"},
                       {"name": "recover", "at": ["settle"], "tags": ["key"], "like": "ready"}],
              "rig": {"R6": {"peak": {"arms": _both({"dir": [25, 65], "ext": 0.98})}}}, "tags": ["cheer", "emote", "template"],
              "edit": "'peak' (both arms up and a little forward, elbows forward, chest open, head up: arms raised out to the "
                      "side past level meet the head on both rigs) and how long it holds (peak_hold)"},
    "wave": {"type": "emote", "frames": 50, "priority": "Action",
             "moments": {"onset": 3, "peak": 14, "settle": 44},
             "keys": [{"name": "ready", "at": ["start"], "tags": ["key"], "pose": NEUTRAL},
                      {"name": "ready_hold", "at": ["onset"], "tags": ["key", "hold"], "like": "ready", "optional": True},
                      {"name": "raise", "at": ["onset", "peak", 0.55], "tags": ["key"], "pose": _pose(NEUTRAL, WAVE["raise"])},
                      {"name": "peak", "at": ["peak"], "tags": ["key", "hold"], "pose": _pose(NEUTRAL, WAVE["a"])},
                      {"name": "wave_b", "at": ["peak", "settle", 0.18], "tags": ["key", "hold"], "pose": _pose(NEUTRAL, WAVE["b"])},
                      {"name": "wave_a", "at": ["peak", "settle", 0.36], "tags": ["key", "hold"], "like": "peak"},
                      {"name": "wave_b2", "at": ["peak", "settle", 0.54], "tags": ["key", "hold"], "like": "wave_b"},
                      {"name": "wave_a2", "at": ["peak", "settle", 0.72], "tags": ["key", "hold"], "like": "peak"},
                      {"name": "recover", "at": ["settle"], "tags": ["key"], "like": "ready"}],
             "rig": {}, "tags": ["wave", "emote", "template"],
             "edit": "the waving arm (arms.R 'dir' on peak / wave_b) and how many waves (add or drop wave_* keys)"},
}

WORDS = {
    "locomotion": ("walk", "walking", "stroll", "run", "running", "jog", "sprint", "step", "steps", "march"),
    "emote": ("wave", "waves", "waving", "hello", "hi", "bye", "cheer", "cheers", "celebrate", "victory", "win", "hooray", "yay",
              "dance", "emote", "taunt", "clap", "bow", "salute"),
    "tool": ("mine", "mining", "pickaxe", "axe", "chop", "hammer", "dig", "shovel", "tool", "pick", "harvest", "smash"),
    "combat": ("slash", "sword", "blade", "katana", "cut", "attack", "strike", "hit", "swing", "m1", "combo", "punch", "jab", "fist",
               "fists", "hook", "uppercut", "kick", "stab", "thrust", "fight"),
}
VARIANTS = {"combat": [("punch", ("punch", "jab", "fist", "fists", "hook", "uppercut", "boxing", "cross")), ("slash", ())],
            "tool": [("tool", ())], "locomotion": [("walk", ())],
            "emote": [("wave", ("wave", "waves", "waving", "hello", "hi", "bye", "greet")), ("cheer", ())]}
PROP_WORDS = {"Sword": ("sword", "blade", "slash")}            # {a file in props: the words that mean it}: add your own
QUICK = ("quick", "fast", "snappy", "rapid", "light", "short", "jab")
SLOW = ("slow", "long", "lazy", "relaxed")
HEAVY = ("heavy", "big", "powerful", "strong", "huge", "massive")         # combat / tool: the "heavy" style (af run picks it)


def words(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def guess_type(text):
    w = set(words(text))
    for kind in ("locomotion", "emote", "tool", "combat"):
        if w & set(WORDS[kind]):
            return kind, "the words %s" % ", ".join(sorted(w & set(WORDS[kind])))
    return "combat", "no type words found: combat (give --type)"


def pick(kind, text=""):
    """(template name, why)"""
    if kind == "pet":
        return None, "pets need a pet rig: the key-pose animator only knows R6 and R15"
    w = set(words(text))
    for name, ws in VARIANTS.get(kind, VARIANTS["combat"]):
        if not ws or w & set(ws):
            return name, ("the words %s" % ", ".join(sorted(w & set(ws))) if ws else "the %s default" % kind)
    return VARIANTS["combat"][-1][0], "default"


def speed(text):
    """length factor from words like quick / slow (1.0 = the template's own timing)"""
    w = set(words(text))
    f = 1.0
    if w & set(QUICK):
        f *= 0.75
    if w & set(SLOW):
        f *= 1.3
    if w & set(HEAVY):
        f *= 1.15
    if "very" in w and f != 1.0:
        f = f * f
    return f


def prop_from_words(text, have):
    w = set(words(text))
    for name, ws in PROP_WORDS.items():
        if w & set(ws) and name in have:
            return name
    return None


def place(tpl, M, frames):
    """the template's keys at the moments M (clip frames) -> (spec keys, per-rig overrides by frame)"""
    keys, at, last = [], {}, -1.0
    for k in tpl["keys"]:
        a = k["at"]
        f = float(M[a[0]]) if len(a) == 1 else float(M[a[0]]) + a[2] * (float(M[a[1]]) - float(M[a[0]]))
        if k.get("optional") and f - last < 1.0:
            continue
        f = round(max(f, last + 0.5 if last >= 0 else 0.0) * 4) / 4
        if f > frames:
            f = float(frames)
            if f <= last:
                continue
        e = {"f": f, "name": k["name"], "tags": list(k["tags"])}
        if "like" in k:
            e["like"] = "f:%g" % at.get(k["like"], last)            # (a copied key that did not fit: the last placed one)
        else:
            e["pose"] = copy.deepcopy(k["pose"])
        keys.append(e)
        at[k["name"]], last = f, f
    if frames - last >= 1.0:
        keys.append({"f": float(frames), "name": "end_hold", "tags": ["key"], "like": "f:%g" % last})
    rig = {r: {"keys": {"%g" % at[n]: copy.deepcopy(o) for n, o in over.items() if n in at}}   # a "like" copy inherits them
           for r, over in (tpl.get("rig") or {}).items()}
    return keys, rig


CYCLE_FIELDS = ("swing_legs", "leg_ik", "ik_step", "auto_hips_knee")


def live(tpl):
    """a cycle template from its source spec when that is there and loops (read only: it follows the walk as it is improved),
    else the snapshot in this file"""
    d = C.read_json(os.path.join(paths.AF, tpl["source"])) if tpl.get("source") else None
    if not d or not d.get("loop") or not d.get("keys") or not d.get("frames"):
        return tpl
    t = dict(tpl, frames=float(d["frames"]), cycle_keys=d["keys"], ground_speed=float(d.get("ground_speed") or tpl["ground_speed"]),
             cycle_rig={r: (v or {}).get("keys", {}) for r, v in (d.get("rig") or {}).items()})
    t["spec"] = dict(tpl.get("spec") or {}, **{k: d[k] for k in CYCLE_FIELDS if k in d})
    return t


def cycle(tpl, period):
    """a cycle template scaled to `period` frames -> (keys, rig, ground speed); the stride stays, so the speed scales"""
    s = float(period) / tpl["frames"]
    keys = copy.deepcopy(tpl["cycle_keys"])
    for k in keys:
        k["f"] = round(k["f"] * s, 2)
    rig = {r: {"keys": {"%g" % round(float(f) * s, 2): copy.deepcopy(o) for f, o in v.items()}} for r, v in tpl.get("cycle_rig", {}).items()}
    return keys, rig, round(tpl["ground_speed"] / s, 3)


# speed bands (docs/RULES.md item 8, the owner 2026-12-21; the numbers are the shared appeal_check's): each gait is made for its own
# speed at a natural cadence with planted feet. Walk 8 studs/s, 2-3 steps a second (20-24 frames a cycle at 30 fps); Jog 16
# (Roblox's default WalkSpeed), 3.5-4 steps a second (15-17 frames), a short flight on every step; Run 28, about 4.3 steps a
# second (about 14 frames), a clear flight.
import appeal_check as AC  # noqa: E402  (Tools/baker is on sys.path through core.paths)

GAITS = {"walk": {"speed": AC.WALK_SPEED, "frames": (20.0, 24.0), "words": ("walk", "walking", "stroll", "march", "step", "steps")},
         "jog": {"speed": AC.JOG_SPEED, "frames": (15.0, 17.0), "words": ("jog", "jogging", "trot")},
         "run": {"speed": AC.RUN_SPEED, "frames": (13.0, 15.0), "words": ("run", "running", "sprint", "sprinting", "dash")}}


def gait(text="", period=None, fps=30.0):
    """(walk | jog | run, why): the words first, else the video's cadence (steps a second = 2 x fps / period), else walk"""
    w = set(words(text))
    for name in ("jog", "run", "walk"):
        if w & set(GAITS[name]["words"]):
            return name, "the word%s %s" % ("s" if len(w & set(GAITS[name]["words"])) > 1 else "", ", ".join(sorted(w & set(GAITS[name]["words"]))))
    if period:
        steps = 2.0 * float(fps) / float(period)
        name = "walk" if steps <= 3.2 else "jog" if steps <= 4.1 else "run"
        return name, "the video's cadence: %.1f steps a second" % steps
    return "walk", "the default"


MAX_STRIDE = 1.65      # the walk template's stride stretches this far with clean R15 legs (measured 2026-12-21 at the walk band:
                       # x1.64 passes feet and limits on R15; x2.4 for a jog slides the feet 1.9 studs and swings the hips 64 deg)


def banded(tpl, name, period=None, fps=30.0):
    """a cycle template made for its gait's speed band: the cycle length is the video's period when that is a natural cadence for
    the gait, else the middle of the gait's band; the stride (every foot's forward "at") is scaled so the planted foot moves at the
    band's speed, up to MAX_STRIDE: past that the clip is made for the speed its feet support (a jog or a run from the walk template
    is slower than its band, and the appeal gate's speed and flight rows say so). -> (keys, rig, ground speed, frames, stride factor)"""
    g = GAITS[name]
    lo, hi = (x * float(fps) / 30.0 for x in g["frames"])
    P = float(period) if period and lo <= float(period) <= hi else round((lo + hi) / 2.0)
    keys, rig, gs = cycle(tpl, P)
    f = min(g["speed"] / gs, MAX_STRIDE) if gs else 1.0

    def scale(pose):
        for foot in (pose.get("feet") or {}).values():
            if isinstance(foot, dict) and "at" in foot:
                foot["at"] = [foot["at"][0], round(foot["at"][1] * f, 4)]
    for k in keys:
        scale(k.get("pose") or {})
    for r in rig.values():
        for o in (r.get("keys") or {}).values():
            scale(o.get("pose") or o)
    return keys, rig, round(gs * f, 3), int(round(P)), round(f, 3)


def default_moments(tpl, factor=1.0):
    """a template's own timing (text prompts), stretched by `factor`"""
    M = {k: round(v * factor, 2) for k, v in tpl["moments"].items()}
    frames = round(tpl["frames"] * factor, 2)
    M.update(start=0.0, end=frames)
    return M, frames
