"""Named exceptions: what the owner accepted on ONE clip and rig, in their own words (docs/RULES.md "Accepted exceptions (named clips only)":
"They hold for the clip and rig in the row and for nothing else; every limit stays as it is, and the checkers keep printing them as FAIL").

A clip carries them as clip["accepted"], a list of
    {"rig": "R15", "gate": "penetration", "item": "UpperTorso/UpperLeg", "limit": 0.15, "why": "the thigh into the chest at the hip crease",
     "when": "2026-12-21"}
written only by the Gold import (`af gold add ... --accept`, library/gold.py) onto the very keys they approved; any later version drops them
(library/store.py). The row still says FAIL, with the exception beside it, and no longer fails the clip. An exception covers its row only when
everything that fails there is covered: a deeper overlap, another pair, another appeal item still fails the clip.

    item    penetration: the two parts, "UpperTorso/UpperLeg" (either side, either order; spaces left out: "LeftLeg/RightLeg");
            appeal: the item, "contrast"; else left out (the whole gate)
    limit   penetration: how deep it may go, in studs
"""
import re

ROUND = 0.0051        # the table's numbers are rounded to a hundredth of a stud
FORM = re.compile(r"^\s*(R6|R15)\s+([a-z_]+)(?:\.([\w/]+))?(?:\s+([\d.]+))?\s*:\s*(\S.*)$", re.S)


def parse(text, when=""):
    """'R15 penetration.UpperTorso/UpperLeg 0.15: why the owner accepts it' -> an entry, or None when the text has another shape"""
    m = FORM.match(text or "")
    if not m:
        return None
    rig, gate, item, limit, why = m.groups()
    out = {"rig": rig, "gate": gate, "why": " ".join(why.split()), "when": when}
    if item:
        out["item"] = item
    if limit:
        out["limit"] = float(limit)
    return out


def say(e):
    return "%s%s%s: %s%s" % (e["gate"], " " + e["item"] if e.get("item") else "", " up to %g" % e["limit"] if e.get("limit") else "",
                             e["why"], " (the owner, %s)" % e["when"] if e.get("when") else "")


def _covers_pair(e, pair, depth):
    """pair: "LowerTorso / LeftLowerLeg". Each half of the item has to name its own side of the pair"""
    a, b = (x.replace(" ", "") for x in pair.split(" / "))
    p = (e.get("item") or "").split("/") + [""]
    return ((p[0] in a and p[1] in b) or (p[0] in b and p[1] in a)) and depth <= float(e.get("limit") or 0.0) + ROUND


def apply(clip, rig, gates, over=(), appeal_failed=()):
    """mark the failing rows the owner's exceptions cover ("accepted" in the row). over: the (pair, depth) over the overlap limit;
    appeal_failed: the names of the appeal items that fail. Returns the names of the rows covered"""
    mine = [e for e in clip.get("accepted") or [] if e.get("rig") == rig]
    done = []
    for name, row in gates.items():
        es = [e for e in mine if e["gate"] == name]
        if row["ok"] or not es:
            continue
        if name == "penetration":
            used = [next((e for e in es if _covers_pair(e, p, d)), None) for p, d in over]
        elif name == "appeal":
            used = [next((e for e in es if e.get("item") in (None, i)), None) for i in appeal_failed]
        else:
            used = [es[0]]
        if used and all(used):
            row["accepted"] = "; ".join(dict.fromkeys(say(e) for e in used))
            done.append(name)
    return done
