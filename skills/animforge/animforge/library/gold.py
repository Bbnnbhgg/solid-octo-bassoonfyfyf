"""Gold clips (af approve) as examples for the reviewer and as templates for new clips of the same type, prop and move."""
from ..core import clip as C
from ..core.errors import AFError
from . import store

TAGS = {"M1": ["attack", "m1", "combo"], "LightAttack": ["attack", "light", "combo"], "Critical": ["attack", "heavy"], "Skill": ["attack", "skill"],
        "Air": ["attack", "air"], "Slam": ["attack", "slam"], "Uppercut": ["attack"], "Dash": ["dash"], "Block": ["block", "guard"],
        "Parry": ["parry"], "Idle": ["idle"], "Walk": ["walk", "cycle"], "Jog": ["jog", "cycle"], "Run": ["run", "cycle"],
        "Sprint": ["run", "cycle"],
        "Jump": ["jump"], "Fall": ["fall"], "Land": ["land"], "Crouch": ["crouch"], "Climb": ["climb"], "Equip": ["equip"],
        "Mine": ["attack", "mine", "swing"], "Grip": ["grab", "pair"], "Hit": ["hit-react"], "Throw": ["throw"], "Shoot": ["shoot"]}
MOVES = {w for ws in TAGS.values() for w in ws} - {"cycle"}       # tags that name a move (the rest name a pack or a tool)


SPECIAL = {"heavy", "air", "slam", "skill"}                               # a plain strike is not built from one of these


def template_for(kind, prop=None, tags=(), name=None, loop=None):
    """the Gold clip that best fits a new clip, or None: the same type, the same prop (a tool's grip and edge belong to its prop) and
    the same kind of move. A swing is never built from an idle, a run never from a walk, a loop never from a one-shot. Then the same
    name, then the most shared move words"""
    want, best = set(tags) & MOVES, None
    for cid in gold_ids():
        m = C.manifest(cid)
        if m.get("type") != kind or (m.get("prop") or None) != (prop or None) or (m.get("gold_info") or {}).get("twin_of"):
            continue
        same, has = name is not None and m.get("name") == name, set(m.get("tags") or []) & MOVES
        if loop is not None and bool(m.get("loop")) != bool(loop) or (want and not same and not want & has):
            continue
        score = 9 * same + 2 * len(want & has) - len((has - want) & SPECIAL)
        if best is None or score > best[0]:
            best = (score, cid)
    return best[1] if best else None


def marks(clip, rig=None):
    """a clip's own beat frames, in order: its start, its markers (Hit, FootL, FootR, Release, Catch...) and its end"""
    mt = C.meta(clip, rig)
    out = {"start": 0.0, "end": float(mt["frames"])}
    for mk in mt["markers"]:
        out.setdefault(mk["name"], float(mk["frame"]))
    return out


def retime(clip, to, rig_list=None):
    """a copy of a Gold clip with its keys and markers moved so its beats land on `to` ({mark name: frame}, e.g. the video's
    {"start": 0, "Hit": 14, "end": 31}): piecewise-linear between the beats both share. The poses stay exactly the owner's; only the
    timing follows the new video. Marks the Gold clip lacks are ignored."""
    import copy
    src = marks(clip)
    pairs = sorted((src[k], float(v)) for k, v in to.items() if k in src)
    if len(pairs) < 2:
        raise AFError("E_BAD_INPUT", "retiming needs two shared beats (start and end at least)", fix="give the video's start and end")
    xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
    if any(b <= a for a, b in zip(ys, ys[1:])):
        raise AFError("E_BAD_INPUT", "the new beats are out of order: %s" % dict(zip(to, ys)), fix="check the beat frames")

    def warp(f):
        f = float(f)
        for (x0, y0), (x1, y1) in zip(pairs, pairs[1:]):
            if f <= x1 or (x1, y1) == pairs[-1]:
                return round(y0 + (f - x0) * (y1 - y0) / (x1 - x0), 4)
        return f
    out = copy.deepcopy(clip)
    for rig, r in out["rigs"].items():
        if rig_list and rig not in rig_list:
            continue
        for k in r["keys"]:
            k["f"] = warp(k["f"])
        for mk in r.get("markers", []):
            mk["frame"] = warp(mk["frame"])
        if "frames" in r:
            r["frames"] = warp(r["frames"])
    for mk in out.get("markers", []):
        mk["frame"] = warp(mk["frame"])
    out["frames"] = warp(out["frames"])
    out.setdefault("history", []).append({"step": "gold-template", "from": clip["id"], "version": clip.get("_version"),
                                          "beats": {k: [src[k], float(v)] for k, v in to.items() if k in src}})
    return out


def plan_for(spec, kind, moments):
    """the spec's "gold" entry when a Gold clip fits this new clip, else None. A strike or a tool move is retimed so its Hit lands on
    the video's hit; a loop keeps Gold's own timing (it is already made for its speed band)."""
    words = set(spec.get("tags") or ())
    if spec.get("appeal_kind"):                   # the gait itself (walk, jog, run): the walk template serves all three
        words = words - {"walk", "jog", "run"} | {spec["appeal_kind"]}
    gid = template_for(kind, spec.get("prop"), words, spec.get("name"), spec.get("loop"))
    if not gid:
        return None
    m = C.manifest(gid)
    src = C.load(gid, m.get("gold_version"))
    gm = marks(src)
    if src.get("loop"):
        mp = {"start": 0.0, "end": gm["end"]}
    else:
        mp = {"start": 0.0, "end": float(spec["frames"])}
        if "Hit" in gm and moments.get("hit") is not None and 0 < float(moments["hit"]) < float(spec["frames"]):
            mp["Hit"] = float(moments["hit"])
    return {"clip": gid, "version": m.get("gold_version"), "map": mp}


def from_spec(spec, log=print):
    """a new clip from the Gold clip a spec names (spec["gold"]): the owner's poses exactly, retimed to the new beats, under the spec's
    id. The fixer and every gate run on it as on any build."""
    g = spec["gold"]
    src = C.load(g["clip"], g.get("version"))
    clip = retime(src, g["map"])
    n0, n1 = float(src["frames"]), float(clip["frames"])
    gs = (clip.get("attributes") or {}).get("GroundSpeed")
    if gs and clip.get("loop") and abs(n0 - n1) > 1e-6:          # same stride in a shorter cycle: faster
        clip["attributes"]["GroundSpeed"] = round(float(gs) * n0 / n1, 3)
    if spec.get("rigs"):
        clip["rigs"] = {r: v for r, v in clip["rigs"].items() if r in spec["rigs"]}
    clip.update(id=spec["id"], name=spec.get("name", spec["id"].split("/")[-1]), reference=spec.get("reference"),
                engine={"name": "gold", "from": g["clip"], "version": src["_version"], "map": g["map"]})
    clip["attributes"] = dict(clip.get("attributes") or {}, **(spec.get("attributes") or {}))
    clip.pop("_version", None)
    clip.pop("accepted", None)                    # what the owner accepted holds for their keys at their timing, not for a new clip
    clip["build"] = {r: {"keys": len(v["keys"]), "ik_frames": 0} for r, v in clip["rigs"].items()}
    log("the owner's Gold %s v%s retimed to the new beats %s" % (g["clip"], src["_version"], g["map"]))
    return clip


def gold_ids():
    return [cid for cid in store.ids() if (C.manifest(cid) or {}).get("gold")]
