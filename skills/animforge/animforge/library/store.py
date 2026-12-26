"""The Library: one folder per clip with a versioned manifest (schema in docs/SPEC.md). Every change goes through here, so the catalog
and the manifest never disagree.

    Library\\<pack>\\<clip>\\manifest.json      who the clip is, its grade, status, versions, events, latest gates and review
                           versions\\vNNN\\clip.json   every version ever made (any can be restored)
                           gates.json             the latest automatic gate results
                           review.json            review state, AI review, the owner's notes
                           sheet.png              4-angle contact sheet (judge the clip from this one image)
                           filmstrip.png          key frames in a row, front view
                           bundle\\                AnimBundle: manifest.json + .rbxm
"""
import os
import shutil

from ..core import catalog, clip as C, paths
from ..core.errors import AFError

MSCHEMA = "animforge.manifest/1"
GRADES = ("KEEP", "FIX", "REDO", "NEW")
TYPES = ("locomotion", "combat", "tool", "emote", "pet")


def create(cid, pack, name, kind="combat", rigs=("R6", "R15"), prop=None, tags=(), source=None, grade="NEW", note=""):
    if C.exists(cid):
        raise AFError("E_BAD_INPUT", "%s already exists" % cid, clip=cid, fix="af show %s" % cid)
    m = {"schema": MSCHEMA, "id": cid, "pack": pack, "name": name, "type": kind, "rigs": list(rigs), "prop": prop,
         "tags": sorted(set(tags)), "grade": grade, "grade_by": "new", "grade_reason": "", "gold": False, "favourite": False,
         "status": "draft", "current": None, "versions": [], "source": source or {}, "markers": [], "events": {"sound": [], "vfx": []},
         "engine": {}, "gates": {}, "review": {"status": "pending", "notes": []}, "note": note, "created": C.now(), "updated": C.now(),
         "files": {"sheet": "sheet.png", "filmstrip": "filmstrip.png", "gates": "gates.json", "review": "review.json"}}
    C.write_json(C.manifest_path(cid), m)
    return m


def update(cid, **fields):
    m = C.manifest(cid)
    m.update(fields)
    m["updated"] = C.now()
    C.write_json(C.manifest_path(cid), m)
    catalog.upsert(m, C.read_json(os.path.join(paths.clip_dir(cid), "gates.json")))
    return m


def add_version(clip, by, note="", make_current=True, extra=None, force=False):
    """save a version, refresh the manifest's summary fields and the index. What the owner accepted by name on a Gold clip ("accepted",
    gates/accept.py) holds for the keys they approved: only the Gold import writes it, a restore of those keys keeps it, every other
    version drops it (a starter at its own speed is such a clip, key for key: library/starters.py)"""
    if by not in ("gold-sync", "restore", "starter"):
        clip.pop("accepted", None)
    v = C.save_version(clip, by, note, make_current, extra, force)
    m = C.manifest(clip["id"])
    if make_current:
        m.update({"markers": clip.get("markers", []), "loop": bool(clip.get("loop")), "frames": clip["frames"], "fps": clip["fps"],
                  "priority": clip.get("priority"), "rigs": sorted(clip["rigs"]), "prop": clip.get("prop")})
        m["gates"] = {"ok": None, "version": v, "fails": []}
    m["updated"] = C.now()
    C.write_json(C.manifest_path(clip["id"]), m)
    catalog.upsert(m)
    return v


def record_gates(cid, res):
    """store a gate run (gates.json) and its summary in the manifest and the index. A run over some rigs only (af gates --rig R15)
    keeps the stored result of the other rigs for the same version, and the clip passes only if every rig does."""
    gdir = paths.clip_dir(cid)
    gp = os.path.join(gdir, "gates.json")
    old = C.read_json(gp)
    if old and old.get("version") == res.get("version") and old.get("code") == res.get("code") and old.get("rigs"):
        keep = {r: v for r, v in old["rigs"].items() if r not in (res.get("rigs") or {})}
        if keep:
            res = dict(res, rigs=dict(keep, **res["rigs"]))
            for k in ("fails", "accepted", "warnings"):
                res[k] = [f for f in old.get(k, []) if f.get("rig") in keep] + list(res.get(k, []))
            res["ok"] = all(v.get("ok") for v in res["rigs"].values())
    C.write_json(gp, res)
    m = C.manifest(cid)
    m["gates"] = {"ok": res["ok"], "version": res.get("version"), "when": res.get("when"), "code": res.get("code"),
                  "fails": sorted({"%s:%s" % (f["rig"], f["gate"]) for f in res.get("fails", [])})}
    for v in m.get("versions", []):
        if v["v"] == res.get("version"):
            v["gates_ok"] = res["ok"]
    m["updated"] = C.now()
    C.write_json(C.manifest_path(cid), m)
    catalog.upsert(m, res)
    return m


def set_grade(cid, grade, reason, by="triage"):
    grade = grade.upper()
    if grade not in GRADES:
        raise AFError("E_BAD_INPUT", "grade must be one of %s" % ", ".join(GRADES), clip=cid)
    m = C.manifest(cid)
    if m.get("grade_by") == "owner" and by != "owner":
        return m                      # the owner's override always wins over the script
    return update(cid, grade=grade, grade_reason=reason, grade_by=by)


def review_path(cid):
    return os.path.join(paths.clip_dir(cid), "review.json")


def review(cid):
    return C.read_json(review_path(cid), {"status": "pending", "notes": [], "ai": [], "history": []})


def save_review(cid, r):
    C.write_json(review_path(cid), r)
    m = C.manifest(cid)
    m["review"] = {"status": r.get("status", "pending"), "notes": r.get("notes", [])[-5:]}
    status = {"approved": "approved", "rejected": "rejected"}.get(r.get("status"), m.get("status"))
    if status in ("draft", "in_review"):
        status = "in_review" if r.get("status") == "in_review" else "draft"
    update(cid, review=m["review"], status=status)


def ids(pack=None):
    out = []
    for root, dirs, files in os.walk(paths.LIBRARY):
        if "manifest.json" in files and "versions" in dirs:
            cid = paths.rel(root).split("Library/", 1)[1]
            if pack is None or cid.startswith(pack.rstrip("/") + "/"):
                out.append(cid)
    return sorted(out)


def delete(cid):
    """remove a clip folder entirely (only used for clips AnimForge itself created by mistake; imports are never deleted)"""
    d = paths.clip_dir(cid)
    if os.path.isdir(d):
        shutil.rmtree(d)
    catalog.remove(cid)


def resolve(name):
    """an id from any unique tail of it; raises a teaching error when unknown or ambiguous"""
    r = catalog.resolve(name)
    if isinstance(r, str):
        return r
    if C.exists(name):
        return name
    if isinstance(r, list):
        raise AFError("E_BAD_INPUT", "'%s' matches %d clips: %s" % (name, len(r), ", ".join(r[:8])), fix="use the full id, e.g. af show %s" % r[0])
    raise AFError("E_NO_CLIP", "no clip '%s'" % name, fix='af list   (every clip id), or: af find "%s"' % name.split("/")[-1])
