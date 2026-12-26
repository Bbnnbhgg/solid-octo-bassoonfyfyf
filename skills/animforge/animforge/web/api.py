"""The web API for the Library and the review screen. Each route is (method, regex, function(req) -> dict | Reply); a dict is sent as
JSON with "ok": true added; an AFError becomes a JSON error. Writes go through the same functions as the CLI (store, check, edit)."""
import argparse
import glob
import os

from ..core import catalog, clip as C, paths
from ..core.errors import AFError
from ..editors import edit as E
from ..library import store
from .base import LIBRARY, Reply, file_reply
from . import frames as FR, sounds

TIPS = os.path.join(paths.ROOT, "docs", "FILMING_TIPS" + ".md")


def _cid(req):
    return store.resolve(req.groups["id"])


def _img_url(cid, name):
    p = os.path.join(paths.clip_dir(cid), name + ".png")
    if not os.path.exists(p):
        return None
    return "/api/clip/%s/image/%s?t=%d" % (cid, name, int(os.path.getmtime(p)))


# ------------------------------------------------------------------------------------------------ library
def ping(req):
    return {"app": "animforge", "time": C.now()}


def status(req):
    from . import jobs
    return {"library": catalog.stats(), "jobs": jobs.recent(8), "run_available": jobs.run_available(), "tips": os.path.exists(TIPS)}


def facets(req):
    s = catalog.stats()
    db = catalog.connect()
    try:
        tags = [r[0] for r in db.execute("SELECT tag, count(*) AS c FROM tags GROUP BY tag ORDER BY c DESC, tag LIMIT 120")]
    finally:
        db.close()
    return {"packs": s["by_pack"], "grades": s["by_grade"], "tags": tags, "types": list(store.TYPES), "stats": s}


def clips(req):
    rows = catalog.find(req.arg("q", ""), limit=100000)
    pack, grade, tag = req.arg("pack"), req.arg("grade"), req.arg("tag")
    if pack:
        rows = [r for r in rows if r["id"].startswith(pack.rstrip("/") + "/")]
    if grade:
        rows = [r for r in rows if (r.get("grade") or "") == grade.upper()]
    if req.flag("gold"):
        rows = [r for r in rows if r.get("gold")]
    if req.flag("fav"):
        rows = [r for r in rows if r.get("favourite")]
    if tag:
        rows = [r for r in rows if tag.lower() in [t.strip().lower() for t in (r.get("tags") or "").split(",")]]
    out = []
    for r in rows:
        out.append({"id": r["id"], "pack": r.get("pack"), "type": r.get("type"), "grade": r.get("grade"), "gold": bool(r.get("gold")),
                    "favourite": bool(r.get("favourite")), "status": r.get("status"), "gates_ok": r.get("gates_ok"),
                    "fails": [x for x in (r.get("gates_fails") or "").split(",") if x], "rigs": r.get("rigs"), "frames": r.get("frames"),
                    "loop": bool(r.get("loop")), "current": r.get("current"), "versions": r.get("versions"),
                    "tags": [t for t in (r.get("tags") or "").split(",") if t], "markers": r.get("markers"),
                    "sounds": r.get("sounds"), "vfx": r.get("vfx"), "thumb": _img_url(r["id"], "filmstrip")})
    return {"count": len(out), "clips": out}


def props(req):
    out = [{"name": os.path.splitext(os.path.basename(p))[0], "path": "props/" + os.path.basename(p)}
           for p in sorted(glob.glob(os.path.join(paths.PROPS, "*.json")))]
    return {"props": out}


def styles(req):
    try:
        from ..keypose import styles as S
        names = list(S.STYLES)
    except ImportError:
        names = ["realistic", "roblox-combat", "anime", "heavy", "cartoon", "zombie"]
    return {"styles": names, "sliders": ["exaggeration", "snappiness", "weight"], "types": list(store.TYPES)}


def tips(req):
    if not os.path.exists(TIPS):
        return {"text": None, "file": paths.rel(TIPS)}
    with open(TIPS, encoding="utf8", errors="replace") as f:
        return {"text": f.read(), "file": paths.rel(TIPS)}


# ------------------------------------------------------------------------------------------------ one clip
def clip_detail(req):
    with LIBRARY.read():
        return _clip_detail(req)


def _clip_detail(req):
    cid = _cid(req)
    m = C.manifest(cid)
    clip = C.load(cid)
    g = C.read_json(os.path.join(paths.clip_dir(cid), "gates.json"))
    return {"clip": m, "review": store.review(cid), "gates": FR.gates_view(g), "files": {k: _img_url(cid, k) for k in ("sheet", "filmstrip")},
            "reference": {r: bool(C.meta(clip, r)["reference"]) for r in clip["rigs"]}, "keep": m.get("grade") == "KEEP",
            "locked_rigs": sorted(r for r, x in (m.get("grade_rigs") or {}).items() if x == "KEEP"),
            "joints": {r: [j["name"] for j in C.checked_rig(clip, r)["joints"] if j.get("c0") is not None] for r in clip["rigs"]},
            "effectors": {r: list(E.LIMBS[r]) for r in clip["rigs"]}, "markers": E.MARKERS, "eases": list(E.EASES) + ["bezier"]}


def clip_frames(req):
    cid = _cid(req)
    body = FR.frames(cid, req.arg("rig"), req.arg("step", 0.5, float), req.arg("version", None, int))
    return Reply(body, "application/json", headers={"Cache-Control": "no-cache"})


def clip_ref(req):
    cid = _cid(req)
    png = FR.ref_png(cid, req.arg("frame", 0, float), req.arg("rig"), req.arg("version", None, int), req.arg("h", 0, int))
    return Reply(png, "image/png", headers={"Cache-Control": "max-age=3600"})


def clip_image(req):
    cid = _cid(req)
    with LIBRARY.read():
        return file_reply(os.path.join(paths.clip_dir(cid), req.groups["name"] + ".png"), max_age=3600)


def clip_gates(req):
    cid = _cid(req)
    with LIBRARY.read():
        return {"gates": FR.gates_view(C.read_json(os.path.join(paths.clip_dir(cid), "gates.json")))}


def clip_regate(req):
    from ..gates import auto
    cid = _cid(req)
    with LIBRARY.write():
        g = auto.run(C.load(cid))
        store.record_gates(cid, g)
    FR.invalidate(cid)
    return {"gates": FR.gates_view(g)}


def clip_edit(req):
    cid = _cid(req)
    b = req.json()
    with LIBRARY.write():
        res = E.edit_clip(cid, b.get("ops"), note=str(b.get("note") or ""), by=str(b.get("by") or "owner"), dry_run=bool(b.get("dry_run")))
    FR.invalidate(cid)
    return res


def _note(b, what):
    note = str(b.get("note") or "").strip()
    if not note:
        raise AFError("E_BAD_INPUT", "%s needs a note (why)" % what, fix="type a short note, e.g. \"clean contacts, reads well at 0.25x\"")
    return note


def clip_approve(req):
    from ..cli import check
    cid = _cid(req)
    b = req.json()
    with LIBRARY.write():
        res = check.cmd_approve(argparse.Namespace(clip=cid, note=_note(b, "approve"), tags=str(b.get("tags") or ""), by="owner",
                                                   force=bool(b.get("force"))))
    FR.invalidate(cid)
    return res


def clip_reject(req):
    from ..cli import check
    cid = _cid(req)
    b = req.json()
    with LIBRARY.write():
        res = check.cmd_reject(argparse.Namespace(clip=cid, note=_note(b, "reject"), frames=str(b.get("frames") or ""),
                                                  general=bool(b.get("general")), by="owner"))
    FR.invalidate(cid)
    return res


def clip_favourite(req):
    cid = _cid(req)
    fav = bool(req.json().get("favourite"))
    with LIBRARY.write():
        m = store.update(cid, favourite=fav)
    return {"clip": cid, "favourite": bool(m.get("favourite"))}


def clip_restore(req):
    """make an older version current again (as a new version; KEEP refuses), then gates (the screen's undo)"""
    from ..gates import auto
    cid = _cid(req)
    v = req.json().get("version")
    if v is None:
        raise AFError("E_BAD_INPUT", "restore needs a version", fix='{"version": 3}')
    with LIBRARY.write():
        nv = store.add_version(C.load(cid, int(v)), "restore", "restored v%03d (review screen undo)" % int(v), extra={"engine": "restore"})
        store.update(cid, status="restored")
        g = auto.run(C.load(cid, nv))
        store.record_gates(cid, g)
    FR.invalidate(cid)
    return {"clip": cid, "version": nv, "restored": int(v), "gates": E.gate_summary(g)}


def file_(req):
    return file_reply(sounds.resolve(req.arg("path", "")), max_age=600, ranges=True)


def sound_names(req):
    return {"sounds": sounds.logical()}


ROUTES = [
    ("GET", r"^/api/ping$", ping),
    ("GET", r"^/api/status$", status),
    ("GET", r"^/api/facets$", facets),
    ("GET", r"^/api/clips$", clips),
    ("GET", r"^/api/props$", props),
    ("GET", r"^/api/styles$", styles),
    ("GET", r"^/api/tips$", tips),
    ("GET", r"^/api/file$", file_),
    ("GET", r"^/api/sounds$", sound_names),
    ("GET", r"^/api/clip/(?P<id>.+?)/frames$", clip_frames),
    ("GET", r"^/api/clip/(?P<id>.+?)/ref$", clip_ref),
    ("GET", r"^/api/clip/(?P<id>.+?)/image/(?P<name>sheet|filmstrip)$", clip_image),
    ("GET", r"^/api/clip/(?P<id>.+?)/gates$", clip_gates),
    ("POST", r"^/api/clip/(?P<id>.+?)/gates$", clip_regate),
    ("POST", r"^/api/clip/(?P<id>.+?)/edit$", clip_edit),
    ("POST", r"^/api/clip/(?P<id>.+?)/approve$", clip_approve),
    ("POST", r"^/api/clip/(?P<id>.+?)/reject$", clip_reject),
    ("POST", r"^/api/clip/(?P<id>.+?)/favourite$", clip_favourite),
    ("POST", r"^/api/clip/(?P<id>.+?)/restore$", clip_restore),
    ("GET", r"^/api/clip/(?P<id>.+)$", clip_detail),
]
