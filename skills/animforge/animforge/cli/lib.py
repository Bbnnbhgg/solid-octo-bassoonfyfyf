"""af library commands: status, list, find, show, versions, restore, grade, import, reindex, errors, logs."""
import glob
import json
import os

from ..core import catalog, clip as C, jlog, paths
from ..core.errors import CODES, AFError
from ..library import store
from . import table


def _engines():
    try:
        from ..engines import registry
        return registry.status()
    except ImportError:
        return {}


def cmd_status(a):
    s = catalog.stats()
    jobs = sorted(glob.glob(os.path.join(paths.JOBS, "*", "job.json")), key=os.path.getmtime)[-5:]
    jl = []
    for j in jobs:
        d = C.read_json(j, {})
        jl.append({"id": d.get("id"), "state": d.get("state") or d.get("status"), "stage": d.get("stage"), "clip": d.get("clip") or (d.get("target") or {}).get("clip")})
    eng = _engines()
    res = {"library": s, "jobs": jl, "engines": eng, "folder": paths.AF, "test_place": paths.TEST_PLACE,
           "web": "http://localhost:8765 (af web)"}
    t = ["AnimForge  %s" % paths.AF,
         "Library    %d clips  grades %s  gates passed %d  gold %d  in review %d" % (
             s["clips"], ", ".join("%s %d" % kv for kv in sorted(s["by_grade"].items())), s["gates_ok"], s["gold"], s["in_review"]),
         "Packs      " + (", ".join("%s %d" % kv for kv in s["by_pack"].items()) or "none yet")]
    from ..stages import waiting
    res["waiting"] = waiting.listing()                                          # sheets that only need the owner's word
    if res["waiting"]:
        t.append("For the owner   " + ", ".join("%s: %s" % (w["id"], w["what"]) for w in res["waiting"]) + "   (af match / af beats <id>, or af web)")
    if eng:
        t.append("Engines    " + ", ".join("%s: %s" % (k, v.get("state")) for k, v in eng.items()))
    for j in jl:
        t.append("Job        %(id)s  %(state)s  %(stage)s  %(clip)s" % j)
    t.append("Docs       SKILL.md, docs/")
    res["text"] = t
    res["next"] = ["af %s %s   (look at the sheet; the ok is the owner's)" % (w["what"].split()[0], w["id"]) for w in res["waiting"][:2]] + [
        "af run <video> --type combat --prop Sword --pack <P> --name <N>   (or af example: a first clip)", "af list", "af web"]
    return res


def _rows(rows):
    return [{"id": r["id"], "grade": r.get("grade") or "", "status": r.get("status") or "", "gates": {1: "pass", 0: "FAIL"}.get(r.get("gates_ok"), "-"),
             "rigs": r.get("rigs") or "", "type": r.get("type") or "", "v": r.get("current") or ""} for r in rows]


def cmd_list(a):
    rows = catalog.find(a.pack or "", limit=100000) if a.pack else catalog.find("", limit=100000)
    if a.pack:
        rows = [r for r in rows if r["id"].startswith(a.pack.rstrip("/") + "/")]
    out = _rows(rows)
    return {"count": len(out), "clips": out, "text": table(out, ["id", "grade", "status", "gates", "rigs", "v"]) + ["%d clips" % len(out)]}


def cmd_find(a):
    rows = catalog.find(a.query, limit=a.limit)
    out = _rows(rows)
    t = table(out, ["id", "grade", "status", "gates", "type"]) + ['%d clips match "%s"' % (len(out), a.query)]
    nxt = ["af show %s" % out[0]["id"]] if out else ['af find "%s"   (fewer words)' % a.query.split()[0] if a.query.split() else "af list"]
    return {"count": len(out), "clips": out, "text": t, "next": nxt}


def cmd_show(a):
    cid = store.resolve(a.clip)
    m = C.manifest(cid)
    d = paths.clip_dir(cid)
    files = {k: paths.rel(os.path.join(d, v)) for k, v in m.get("files", {}).items() if os.path.exists(os.path.join(d, v))}
    m["files_present"] = files
    t = ["%s   (%s, %s)" % (cid, m.get("type"), ", ".join(m.get("rigs", []))),
         "grade      %s by %s: %s" % (m.get("grade"), m.get("grade_by"), m.get("grade_reason") or "-")]
    if m.get("grade_rigs"):
        t.append("per rig    " + ", ".join("%s %s" % kv for kv in sorted(m["grade_rigs"].items())))
    t += ["status     %s   current v%s of %d   frames %s @ %s fps  loop %s" % (
              m.get("status"), m.get("current"), len(m.get("versions", [])), m.get("frames"), m.get("fps"), m.get("loop")),
          "markers    " + (", ".join("%s@%s" % (k["name"], k["frame"]) for k in m.get("markers", [])) or "-"),
          "events     sound %d, vfx %d" % (len(m.get("events", {}).get("sound", [])), len(m.get("events", {}).get("vfx", []))),
          "gates      %s %s" % ({True: "PASS", False: "FAIL", None: "not run"}[m.get("gates", {}).get("ok")],
                                ", ".join(m.get("gates", {}).get("fails", [])[:12])),
          "review     %s" % m.get("review", {}).get("status")]
    if m.get("source"):
        t.append("source     " + json.dumps(m["source"], default=str)[:300])
    for k, v in files.items():
        t.append("file       %-9s %s" % (k, v))
    nxt = ["af gates %s" % cid, "af sheet %s" % cid, "af review %s" % cid]
    return {"clip": m, "text": t, "next": nxt}


def cmd_versions(a):
    cid = store.resolve(a.clip)
    m = C.manifest(cid)
    vs = m.get("versions", [])
    rows = [{"v": v["v"], "current": "*" if v["v"] == m.get("current") else "", "by": v.get("by"), "gates": {True: "pass", False: "FAIL"}.get(v.get("gates_ok"), "-"),
             "created": v.get("created"), "note": (v.get("note") or "")[:70]} for v in vs]
    return {"clip": cid, "versions": vs, "current": m.get("current"), "text": table(rows, ["v", "current", "by", "gates", "created", "note"]),
            "next": ["af restore %s <v>" % cid]}


def cmd_restore(a):
    cid = store.resolve(a.clip)
    v = C.restore(cid, a.version, force=a.force)
    store.update(cid, status="restored")
    return {"clip": cid, "version": v, "text": ["%s: v%03d restored as v%03d (history kept)" % (cid, a.version, v)], "next": ["af gates %s" % cid]}


def cmd_grade(a):
    cid = store.resolve(a.clip)
    by = "owner" if a.owner else "agent"
    m = store.set_grade(cid, a.grade, a.reason, by=by)
    return {"clip": cid, "grade": m["grade"], "by": m.get("grade_by"), "text": ["%s graded %s by %s" % (cid, m["grade"], m.get("grade_by"))]}


def cmd_reindex(a):
    n = catalog.reindex()
    return {"indexed": n, "text": ["catalog rebuilt from Library\\: %d clips" % n]}


def cmd_errors(a):
    return {"codes": CODES, "text": ["%-18s %s" % kv for kv in CODES.items()]}


def cmd_logs(a):
    name = a.name
    p = name if os.path.exists(name) else os.path.join(paths.LOGS, name + ("" if name.endswith(".jsonl") else ".jsonl"))
    if not os.path.exists(p):
        have = sorted(os.path.basename(x) for x in glob.glob(os.path.join(paths.LOGS, "*.jsonl")))[-20:]
        raise AFError("E_BAD_INPUT", "no log '%s'" % name, fix="af logs <one of: %s>" % ", ".join(h[:-6] for h in have))
    rows = jlog.read(p, a.tail)
    return {"log": paths.rel(p), "entries": rows, "text": [json.dumps(r, default=str)[:300] for r in rows]}


def register(sub):
    s = sub.add_parser("status", help="what is in the Library, running jobs, engines")
    s.set_defaults(run=cmd_status)
    s = sub.add_parser("list", help="every clip (optionally one pack)")
    s.add_argument("pack", nargs="?")
    s.set_defaults(run=cmd_list)
    s = sub.add_parser("find", help='search: af find "sword attacks that fail gates"')
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=200)
    s.set_defaults(run=cmd_find)
    s = sub.add_parser("show", help="one clip: grade, versions, gates, files")
    s.add_argument("clip")
    s.set_defaults(run=cmd_show)
    s = sub.add_parser("versions", help="every version of a clip")
    s.add_argument("clip")
    s.set_defaults(run=cmd_versions)
    s = sub.add_parser("restore", help="make an older version current (as a new version)")
    s.add_argument("clip")
    s.add_argument("version", type=int)
    s.add_argument("--force", action="store_true", help="the owner's override for KEEP clips")
    s.set_defaults(run=cmd_restore)
    s = sub.add_parser("grade", help="set KEEP / FIX / REDO (the owner's grade wins: --owner)")
    s.add_argument("clip")
    s.add_argument("grade")
    s.add_argument("reason")
    s.add_argument("--owner", action="store_true")
    s.set_defaults(run=cmd_grade)
    s = sub.add_parser("reindex", help="rebuild catalog.sqlite from Library\\")
    s.set_defaults(run=cmd_reindex)
    s = sub.add_parser("errors", help="every error code")
    s.set_defaults(run=cmd_errors)
    s = sub.add_parser("logs", help="read a JSONL log (cli, a job id, ...)")
    s.add_argument("name", nargs="?", default="cli")
    s.add_argument("--tail", type=int, default=40)
    s.set_defaults(run=cmd_logs)
