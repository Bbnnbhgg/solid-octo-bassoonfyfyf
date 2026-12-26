"""The fast index: one SQLite file (catalog.sqlite) of every clip, version, rig, tag, marker, sound/VFX event, gate result, engine,
grade and Gold status. It is rebuilt from the Library's manifests at any time (af reindex), and updated after every change.

find("every R6 sword attack that passed all gates") understands: rig names, grades (keep/fix/redo), gold, favourite, approved /
rejected / in review, passed / failed, pack names, types (combat, locomotion, tool, emote, pet), loops, has hit / sound / vfx,
and any other word as a match on the id, name, tags, prop or notes.
"""
import json
import os
import re
import sqlite3

from . import paths

DDL = """
CREATE TABLE IF NOT EXISTS clips(id TEXT PRIMARY KEY, pack TEXT, name TEXT, type TEXT, rigs TEXT, prop TEXT, tags TEXT, grade TEXT,
    grade_reason TEXT, gold INTEGER, favourite INTEGER, status TEXT, current INTEGER, versions INTEGER, engine TEXT, gates_ok INTEGER,
    gates_fails TEXT, loop INTEGER, frames INTEGER, fps REAL, priority TEXT, markers TEXT, sounds INTEGER, vfx INTEGER, note TEXT,
    path TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS versions(clip TEXT, v INTEGER, created TEXT, by TEXT, note TEXT, gates_ok INTEGER, PRIMARY KEY(clip, v));
CREATE TABLE IF NOT EXISTS markers(clip TEXT, frame REAL, name TEXT, value TEXT);
CREATE TABLE IF NOT EXISTS events(clip TEXT, kind TEXT, marker TEXT, name TEXT);
CREATE TABLE IF NOT EXISTS gates(clip TEXT, v INTEGER, rig TEXT, gate TEXT, ok INTEGER, value TEXT, frames TEXT);
CREATE TABLE IF NOT EXISTS tags(clip TEXT, tag TEXT);
CREATE INDEX IF NOT EXISTS i_tags ON tags(tag);
CREATE INDEX IF NOT EXISTS i_mark ON markers(name);
"""


def connect():
    db = sqlite3.connect(paths.CATALOG, timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript(DDL)
    return db


def upsert(m, gates=None):
    """write one manifest (and its latest gates) into the index"""
    db = connect()
    cid = m["id"]
    with db:
        for t in ("versions", "markers", "events", "tags", "gates"):
            db.execute("DELETE FROM %s WHERE clip=?" % t, (cid,))
        g = m.get("gates") or {}
        ev = m.get("events") or {}
        db.execute("INSERT OR REPLACE INTO clips VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            cid, m.get("pack"), m.get("name"), m.get("type"), ",".join(m.get("rigs", [])), m.get("prop") or "",
            ",".join(m.get("tags", [])), m.get("grade"), m.get("grade_reason", ""), int(bool(m.get("gold"))),
            int(bool(m.get("favourite"))), m.get("status"), m.get("current"), len(m.get("versions", [])),
            (m.get("engine") or {}).get("summary", ""), None if g.get("ok") is None else int(bool(g.get("ok"))),
            ",".join(g.get("fails", [])), int(bool(m.get("loop"))), m.get("frames"), m.get("fps"), m.get("priority"),
            ",".join(sorted({mk["name"] for mk in m.get("markers", [])})), len(ev.get("sound", [])), len(ev.get("vfx", [])),
            m.get("note", ""), paths.rel(paths.clip_dir(cid)), m.get("updated", "")))
        for v in m.get("versions", []):
            db.execute("INSERT OR REPLACE INTO versions VALUES(?,?,?,?,?,?)", (cid, v["v"], v.get("created"), v.get("by"), v.get("note", ""),
                                                                             None if v.get("gates_ok") is None else int(v["gates_ok"])))
        for mk in m.get("markers", []):
            db.execute("INSERT INTO markers VALUES(?,?,?,?)", (cid, mk["frame"], mk["name"], mk.get("value", "")))
        for kind in ("sound", "vfx"):
            for e in ev.get(kind, []):
                db.execute("INSERT INTO events VALUES(?,?,?,?)", (cid, kind, e.get("marker"), e.get("name") or e.get("effect") or e.get("id")))
        for t in m.get("tags", []):
            db.execute("INSERT INTO tags VALUES(?,?)", (cid, t.lower()))
        if gates:
            for rig, r in gates.get("rigs", {}).items():
                for name, row in r["gates"].items():
                    db.execute("INSERT INTO gates VALUES(?,?,?,?,?,?,?)", (cid, gates.get("version"), rig, name, int(row["ok"]),
                                                                          json.dumps(row.get("value")), row.get("frames", "")))
    db.close()


def remove(cid):
    db = connect()
    with db:
        for t in ("clips",):
            db.execute("DELETE FROM %s WHERE id=?" % t, (cid,))
        for t in ("versions", "markers", "events", "tags", "gates"):
            db.execute("DELETE FROM %s WHERE clip=?" % t, (cid,))
    db.close()


def reindex():
    """rebuild the whole index from Library\\**\\manifest.json"""
    if os.path.exists(paths.CATALOG):
        os.remove(paths.CATALOG)
    n = 0
    for root, _dirs, files in os.walk(paths.LIBRARY):
        if "manifest.json" in files and "versions" in _dirs:
            with open(os.path.join(root, "manifest.json"), encoding="utf8") as f:
                m = json.load(f)
            gp = os.path.join(root, "gates.json")
            gates = json.load(open(gp, encoding="utf8")) if os.path.exists(gp) else None
            upsert(m, gates)
            n += 1
    return n


WORDS = {
    "keep": ("grade = 'KEEP'", ()), "fix": ("grade = 'FIX'", ()), "redo": ("grade = 'REDO'", ()), "new": ("grade = 'NEW'", ()),
    "gold": ("gold = 1", ()), "favourite": ("favourite = 1", ()), "favorite": ("favourite = 1", ()), "favourites": ("favourite = 1", ()),
    "approved": ("status = 'approved'", ()), "rejected": ("status = 'rejected'", ()), "review": ("status = 'in_review'", ()),
    "passed": ("gates_ok = 1", ()), "passing": ("gates_ok = 1", ()), "pass": ("gates_ok = 1", ()), "failed": ("gates_ok = 0", ()),
    "failing": ("gates_ok = 0", ()), "loop": ("loop = 1", ()), "loops": ("loop = 1", ()), "looping": ("loop = 1", ()),
    "cycle": ("loop = 1", ()), "oneshot": ("loop = 0", ()),
    "hit": ("markers LIKE '%Hit%'", ()), "sound": ("sounds > 0", ()), "sounds": ("sounds > 0", ()), "vfx": ("vfx > 0", ()),
    "r6": ("rigs LIKE '%R6%'", ()), "r15": ("rigs LIKE '%R15%'", ()),
}
TYPES = {"combat": "combat", "attack": "combat", "attacks": "combat", "locomotion": "locomotion", "movement": "locomotion",
         "tool": "tool", "emote": "emote", "emotes": "emote", "pet": "pet", "pets": "pet"}
STOP = {"every", "all", "the", "a", "an", "that", "which", "with", "and", "of", "in", "clip", "clips", "animation", "animations",
        "gates", "gate", "show", "me", "list", "find", "is", "are", "have", "has", "for", "on", "rig", "graded", "grade"}
SYNONYMS = {"sword": ["blade", "katana", "rapier", "sword", "dagger", "scythe"], "gun": ["gun", "pistol", "rifle", "dualguns"],
            "fist": ["fists", "gauntlet"], "fists": ["fists", "gauntlet"], "walk": ["walk"], "run": ["run", "sprint"]}


def find(query, limit=200):
    """free text -> matching clips (dicts), best first"""
    words = [w for w in re.findall(r"[A-Za-z0-9_/]+", query.lower()) if w not in STOP]
    where, args = [], []
    for w in words:
        if w in WORDS:
            where.append(WORDS[w][0])
        elif w in TYPES:
            where.append("(type = ? OR tags LIKE ?)")
            args += [TYPES[w], "%" + w + "%"]
        else:
            alts = SYNONYMS.get(w, [w.rstrip("s") if len(w) > 3 else w])
            ors = []
            for a in alts:
                ors.append("(lower(id) LIKE ? OR lower(tags) LIKE ? OR lower(prop) LIKE ? OR lower(note) LIKE ?)")
                args += ["%" + a + "%"] * 4
            where.append("(" + " OR ".join(ors) + ")")
    sql = "SELECT * FROM clips" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY gold DESC, favourite DESC, id LIMIT ?"
    db = connect()
    rows = [dict(r) for r in db.execute(sql, args + [limit])]
    db.close()
    return rows


def get(cid):
    db = connect()
    r = db.execute("SELECT * FROM clips WHERE id=?", (cid,)).fetchone()
    db.close()
    return dict(r) if r else None


def resolve(name):
    """a clip id from a full id, a tail ('Example/SwordSlash', 'SwordSlash') or a name; None when unknown, list when ambiguous"""
    db = connect()
    n = name.replace("\\", "/").strip("/")
    r = db.execute("SELECT id FROM clips WHERE id=?", (n,)).fetchone()
    if r:
        db.close()
        return r[0]
    rows = [x[0] for x in db.execute("SELECT id FROM clips WHERE id LIKE ? OR lower(id) LIKE ?", ("%/" + n, "%/" + n.lower()))]
    db.close()
    if len(rows) == 1:
        return rows[0]
    return rows or None


def stats():
    db = connect()
    out = {"clips": db.execute("SELECT count(*) FROM clips").fetchone()[0]}
    out["by_grade"] = {r[0] or "-": r[1] for r in db.execute("SELECT grade, count(*) FROM clips GROUP BY grade")}
    out["by_pack"] = {r[0]: r[1] for r in db.execute("SELECT pack, count(*) FROM clips GROUP BY pack ORDER BY pack")}
    out["gates_ok"] = db.execute("SELECT count(*) FROM clips WHERE gates_ok = 1").fetchone()[0]
    out["gold"] = db.execute("SELECT count(*) FROM clips WHERE gold = 1").fetchone()[0]
    out["in_review"] = db.execute("SELECT count(*) FROM clips WHERE status = 'in_review'").fetchone()[0]
    db.close()
    return out
