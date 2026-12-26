"""beats: the beat sheet stage, between timing and spec (docs/RULES.md "Beat sheet first": before posing ANY clip,
for each beat the video frame range and what the right hand, the left hand, the feet and legs, the body (which way it faces) and
the weapon do; the owner's description of the move wins; posing waits for the owner's "beats ok").

    beats   timing.json -> Jobs\\<id>\\beats.json + BEATS.md + beats.png (the model and the files: stages\\beatsheet.py)
            combat / tool: [ready,] wind-up, strike, hit (contact), follow-through, recovery[, after]; locomotion: per step contact,
            down, passing, up; emote / pet: start, onset, peak, settle, end. Every description field starts "TO DESCRIBE".
            Unless the sheet is approved the stage PAUSES the job (result "wait": job status waiting_beats, this stage "waiting", the
            later stages "waiting"; report.json and job.json "next" say what to do). `af beats <job> --approve` (the owner), then
            `af run --job <id>` continues: prep, track and timing come from the cache.
A re-run never redrafts a sheet that exists (descriptions and approval are kept): only a changed video stretch redrafts a sheet
that is not approved (the old beats go into its history); an approved sheet for another stretch pauses the job instead.
A job without a sheet takes its target clip's approved sheet (Library\\<pack>\\<clip>\\beats.json) when it is for the same stretch.

Also here: locate() (a job id or a clip id -> where its beats.json lives), key_check() (af key refuses while a sheet waits:
E_BEATS_PENDING), moments() (the spec stage puts the approved beat boundaries in place of the raw moments) and draft_for_clip()
(`af beats <clip> --video ...`: prep, track and timing for a clip with no job, in Cache\\beats\\<clip>\\).
"""
import contextlib
import copy
import glob
import os
import re

from ..core import clip as C, jlog, paths
from ..core.errors import AFError
from . import beatsheet as S, stage
from .pipeline import ID, Job

NAME = "beats.json"
SEG = re.compile(r"^[A-Za-z0-9][\w-]{0,59}$")
# the spec's anchors (stages\\spec.py moments_from_timing) that a beat boundary replaces: (anchor, the beat's name starts with,
# 0 = the beat's first frame / 1 = its last), and the order they must keep
MAP = {"combat": (("windup_start", ("wind",), 0), ("strike_start", ("strike",), 0), ("hit", ("hit", "contact"), 0), ("recovery_end", ("recover",), 1)),
       "emote": (("onset", ("onset",), 0), ("peak", ("peak",), 0), ("settle", ("settle",), 1))}
ORDER = {"combat": ("start", "windup_start", "strike_start", "hit", "recovery_end", "end"), "emote": ("start", "onset", "peak", "settle", "end")}


def job_next(jid):
    return ["af beats %s   (see it: BEATS.md and beats.png in Jobs\\%s)" % (jid, jid),
            'af beats %s --set N.field "text"   (describe it from the video at full size: right_hand, left_hand, legs, body, weapon, '
            'notes, unclear; or --file a filled sheet)' % jid,
            "(the owner) af beats %s --approve   (their \"beats ok\")" % jid,
            "af run --job %s   (continues: spec, build, report)" % jid]


def _kit_rel(p):
    from .spec import kit_rel
    return kit_rel(p)


def reference(folder, video):
    """the video stretch a job's (or a work folder's) frames came from: timing.json + track.json in `folder`"""
    tm = C.read_json(os.path.join(folder, "timing.json"))
    if tm is None:
        raise AFError("E_NO_SOURCE", "no timing.json in %s: the beat sheet is drafted from it" % paths.rel(folder),
                      fix="af run --job <id>   (prep, track and timing first)")
    tr = C.read_json(os.path.join(folder, "track.json"), {}) or {}
    return tm, {"video": _kit_rel(video), "start": int(tm["start"]), "end": int(tm["end"]), "fps": tm["fps"], "crop": tr.get("crop"),
                "size": tr.get("size"), "frames_dir": _kit_rel(os.path.join(folder, "frames"))}


def draft_from(folder, video, kind, clip, job=None, prop=None, owner=None, by="af"):
    tm, ref = reference(folder, video)
    kind = kind or tm.get("type") or "combat"
    beats = S.draft(kind, tm["moments"], int(tm["end"]) - int(tm["start"]), tm.get("energy"), float(tm["fps"]))
    src = {"timing": paths.rel(os.path.join(folder, "timing.json")), "confidence": tm.get("confidence"), "tracker": tm.get("tracker")}
    return S.new_sheet(beats, ref, clip=clip, job=job, kind=kind, prop=prop, owner=owner, drafted_from=src, by=by)


def wait_info(jid, s, why=None):
    p = S.pending(s)
    return {"status": "waiting_beats", "code": "E_BEATS_PENDING",
            "message": why or "posing waits for the owner's beats ok: the beat sheet is %s%s" % (
                s.get("status"), " (%d fields TO DESCRIBE)" % len(p) if p else ""), "file": "beats.json", "next": job_next(jid)}


def check(job, res, out):
    return [] if os.path.exists(os.path.join(job.dir, NAME)) else ["no beats.json"]


@stage("beats", inputs=("timing", "type", "description"), outputs=(), cache=False, check=check, version=1,
       what="the beat sheet (beats.json, BEATS.md, beats.png) drafted from the timing; posing waits for the owner's \"beats ok\"")
def run(job, out, s):
    with S.lock(job.dir):
        old = S.load(job.dir)
        tm, ref = reference(job.dir, job.video())
        why = None
        if old is None:
            lib = S.load(paths.clip_dir(job.target()))
            if lib and lib.get("status") == "approved" and S.ref_key(lib["reference"]) == S.ref_key(ref):
                sheet = dict(copy.deepcopy(lib), job=job.id, reference=dict(lib["reference"], frames_dir=ref["frames_dir"], crop=ref["crop"]))
                S.log(sheet, "af run", "copied from %s (approved, the same video stretch)" % paths.rel(paths.clip_dir(job.target())))
                job.log("the target clip's approved beat sheet is for this video stretch: used", "beats")
            else:
                sheet = draft_from(job.dir, job.video(), job.data.get("type"), job.target(), job.id, job.data.get("prop"),
                                   job.data.get("description"), by="af run")
                job.log("beat sheet drafted: %d beats from the timing" % len(sheet["beats"]), "beats")
            S.save(job.dir, sheet)
        elif S.ref_key(old["reference"]) == S.ref_key(ref):
            sheet = old
            desc = job.data.get("description")
            if desc and desc != sheet.get("owner_description") and sheet["status"] != "approved":
                sheet["owner_description"] = desc
                S.log(sheet, "af run", "the owner's description from the job")
                S.save(job.dir, sheet)
            elif not os.path.exists(os.path.join(job.dir, "beats.png")):
                S.save(job.dir, sheet)
            job.log("beat sheet kept (%s)" % sheet["status"], "beats")
        elif old.get("status") == "approved":
            sheet = old
            why = ("the approved beat sheet is for %s frames %s-%s, the job now uses %s-%s: the owner reopens it (af beats %s --reopen), then "
                   "af beats %s --draft" % (old["reference"].get("video"), old["reference"]["start"], old["reference"]["end"],
                                            ref["start"], ref["end"], job.id, job.id))
        else:
            sheet = draft_from(job.dir, job.video(), job.data.get("type"), job.target(), job.id, job.data.get("prop"),
                               job.data.get("description"), by="af run")
            sheet["history"] = old.get("history", []) + sheet["history"]
            S.log(sheet, "af run", "redrafted: the video stretch changed", replaced=old["beats"])
            S.save(job.dir, sheet)
            job.log("the video stretch changed: beat sheet redrafted (the old beats are in its history)", "beats", "warn")
    png = os.path.join(job.dir, "beats.png")
    res = {"file": paths.rel(os.path.join(job.dir, NAME)), "md": paths.rel(os.path.join(job.dir, "BEATS.md")),
           "image": paths.rel(png) if os.path.exists(png) else None, "status": sheet["status"], "beats": len(sheet["beats"]),
           "pending": len(S.pending(sheet)), "approved_by": sheet.get("approved_by"), "approved": sheet.get("approved")}
    if sheet["status"] != "approved" or why:
        res["wait"] = wait_info(job.id, sheet, why)
        res["summary"] = "%d beats, %s%s: waiting for the owner's beats ok" % (len(sheet["beats"]), sheet["status"],
                                                                         " (%d fields TO DESCRIBE)" % res["pending"] if res["pending"] else "")
    else:
        res["summary"] = "%d beats, approved by %s %s" % (len(sheet["beats"]), sheet.get("approved_by"), sheet.get("approved"))
    return res


# ------------------------------------------------------------------------------------------------ the spec stage
def approved(folder):
    s = S.load(folder)
    return s if s and s.get("status") == "approved" else None


def _ordered(kind, M):
    v = [M[k] for k in ORDER[kind] if k in M]
    return v[0] <= v[1] and v[-2] <= v[-1] and all(a < b for a, b in zip(v[1:-1], v[2:-1]))


def anchors(kind, M, sheet):
    """the spec's anchors (clip frames) with the approved beats' boundaries in their place: wind-up start, strike start (= the
    wind-up's end), hit, recovery end; emote onset, peak, settle. The owner approved those frames. -> (anchors, {anchor: beat frame} used,
    [anchors kept because the beat's frame would put them out of order]); an anchor without its beat keeps the timing's frame"""
    k = "combat" if kind in ("combat", "tool") else "emote" if kind in ("emote", "pet") else None
    if k is None:
        return dict(M), {}, []
    want = {}
    for key, names, i in MAP[k]:
        found = [b for b in sheet.get("beats") or [] if str(b.get("name", "")).lower().startswith(names)]
        if found and key in M:
            want[key] = float((found[-1] if i else found[0])["frames"][i])
    out = dict(M, **want)
    if _ordered(k, out):
        return out, want, []
    out, used = dict(M), {}                           # one at a time: each beat frame that keeps the order
    for key, f in want.items():
        if _ordered(k, dict(out, **{key: f})):
            out[key], used[key] = f, f
    return out, used, sorted(set(want) - set(used))


# ------------------------------------------------------------------------------------------------ af key
def sheet_for_spec(spec_path, spec):
    """the beats.json that governs `af key <spec>`: a job's spec.json -> the job's; else the Library clip's; None without one"""
    d = os.path.dirname(os.path.abspath(spec_path))
    if os.path.isfile(os.path.join(d, "job.json")) and os.path.exists(os.path.join(d, NAME)):
        return os.path.join(d, NAME)
    p = os.path.join(paths.clip_dir(spec["id"]), NAME)
    return p if os.path.exists(p) else job_sheet(spec["id"])


def job_sheet(cid):
    """the approved beats.json of the newest job that makes this clip (a clean-up spec kept in specs\\ belongs to it too); None without one"""
    for j in sorted(glob.glob(os.path.join(paths.JOBS, "*", "job.json")), reverse=True):
        p = os.path.join(os.path.dirname(j), NAME)
        if os.path.exists(p) and ((C.read_json(j) or {}).get("target") or {}).get("clip") == cid and (C.read_json(p) or {}).get("status") == "approved":
            return p
    return None


def draft_cmd(cid, ref, frames, kind):
    """the af beats command that drafts a sheet for a clip from its reference {video, start (video frame), fps}"""
    r = ref or {}
    if r.get("video") and r.get("start") is not None and r.get("fps") and frames:
        f = float(r["fps"])
        return "af beats %s --video %s --start %.3f --end %.3f --type %s" % (cid, r["video"], int(r["start"]) / f, (int(r["start"]) + float(frames)) / f,
                                                                           kind or "combat")
    return "af beats %s --video <reference video> --start <s> --end <s> --type %s" % (cid, kind or "combat")


def key_check(spec_path, spec):
    """af key: E_BEATS_PENDING while the clip's beat sheet waits for the owner's beats ok; without a sheet, one warning line"""
    p = sheet_for_spec(spec_path, spec)
    if p is None:
        return ["WARNING beats: no beat sheet for %s (docs/RULES.md: write one before posing, the owner approves it): %s" % (
            spec["id"], draft_cmd(spec["id"], spec.get("reference"), spec.get("frames"), spec.get("type")))]
    s = C.read_json(p) or {}
    if s.get("status") != "approved":
        d = os.path.dirname(p)
        who = os.path.basename(d) if os.path.isfile(os.path.join(d, "job.json")) else spec["id"]
        raise AFError("E_BEATS_PENDING", "posing waits for the owner's beats ok: %s is %s" % (paths.rel(p), s.get("status")), clip=spec["id"],
                      cause="the beat sheet is not approved yet (%d fields TO DESCRIBE)" % len(S.pending(s)) if S.pending(s) else
                      "every beat is described: the owner has not said beats ok", fix="af beats %s   (then the owner: af beats %s --approve)" % (who, who))
    return []


# ------------------------------------------------------------------------------------------------ af beats / the web: where a sheet lives
@contextlib.contextmanager
def named(i):
    """the sheet's errors name this job or clip in their fix command (beatsheet.py writes <id>)"""
    try:
        yield
    except AFError as e:
        if e.fix:
            e.fix = e.fix.replace("<id>", i)
        raise


def _job_of_clip(cid):
    try:
        sp = ((C.load(cid).get("source") or {}).get("spec")) or ""
    except AFError:
        return None
    d = os.path.dirname(paths.absp(sp)) if sp else ""
    return os.path.basename(d) if d and os.path.isfile(os.path.join(d, "job.json")) and os.path.exists(os.path.join(d, NAME)) else None


def locate(x, draft=False):
    """a job id or a clip id -> {"kind": "job" | "clip", "id", "dir" (where beats.json lives), "job", "clip"}. A clip made by a job
    shows the job's sheet when it has none of its own; a clip id that is not made yet is fine (its beat sheet comes first)."""
    from ..library import store
    x = str(x or "").strip().replace("\\", "/").strip("/")
    if x and "/" not in x and ID.match(x) and os.path.isfile(os.path.join(paths.JOBS, x, "job.json")):
        j = Job(x, echo=False)
        return {"kind": "job", "id": x, "dir": j.dir, "job": x, "clip": j.target()}
    if C.exists(x):
        cid = x
    else:
        try:
            cid = store.resolve(x)
        except AFError as e:
            if e.code != "E_NO_CLIP" or "/" not in x or not all(SEG.match(p) for p in x.split("/")):
                raise AFError("E_NO_SOURCE", "no job or clip '%s'" % x, fix="af jobs   (job ids)   or   af find \"%s\"   (clip ids: <pack>/<clip>)" % x.split("/")[-1])
            cid = x
    d = paths.clip_dir(cid)
    if not draft and not os.path.exists(os.path.join(d, NAME)) and C.exists(cid):
        j = _job_of_clip(cid)
        if j:
            return dict(locate(j), clip=cid)
    return {"kind": "clip", "id": cid, "dir": d, "job": None, "clip": cid}


def summary(loc, s):
    """what `af beats` and the web panel answer for one sheet (no "text")"""
    out = {"kind": loc["kind"], "id": loc["id"], "clip": loc["clip"], "job": loc["job"], "found": s is not None,
           "file": paths.rel(os.path.join(loc["dir"], NAME))}
    if s is None:
        if loc["kind"] == "job":
            nxt = "af run --job %s   (the beats stage drafts it after the timing)" % loc["job"]
        else:
            try:
                c = C.load(loc["clip"]) if C.exists(loc["clip"]) else {}
            except (AFError, OSError, ValueError):
                c = {}
            nxt = draft_cmd(loc["id"], c.get("reference"), c.get("frames"), c.get("type")) + (
                "   (drafts one from the clip's reference)" if c.get("reference") else "   (drafts one)")
        out.update(status=None, beats=None, pending=[], next=[nxt])
        return out
    png = os.path.join(loc["dir"], "beats.png")
    out.update(status=s["status"], beats=s, pending=S.pending(s), md=paths.rel(os.path.join(loc["dir"], "BEATS.md")),
               image=paths.rel(png) if os.path.exists(png) else None)
    i = loc["id"]
    if s["status"] == "approved":
        out["next"] = (["af run --job %s   (continues: spec, build, report)" % loc["job"]] if loc["kind"] == "job" else
                       ["pose it from the beats: af key specs/%s.json" % loc["clip"], "af review %s   (the clip checked beat by beat)" % loc["clip"]])
    elif out["pending"]:
        out["next"] = (job_next(i) if loc["kind"] == "job" else
                       ['af beats %s --set %s "..."   (every field of every beat, from the video at full size; beats.png)' % (i, out["pending"][0]),
                        "af beats %s --file <filled beats.json>   (all at once)" % i, "(the owner) af beats %s --approve" % i])
    else:
        out["next"] = ["(the owner) af beats %s --approve   (their \"beats ok\": posing waits for it)" % i, "af web   (the Beats panel: Beats OK)"]
    return out


# ------------------------------------------------------------------------------------------------ af beats <clip> --video: no job
class Work(Job):
    """a job-like folder (Cache\\beats\\<clip>\\) so prep, track and timing run for a clip through the stage cache, without a job"""

    def __init__(self, cid, video, trim, kind, click=None):         # (no Jobs\<id>\job.json: af jobs never lists it)
        slug = re.sub(r"[^\w-]+", "_", cid).strip("_")
        self.id, self.dir, self.cid = "beats-" + slug, os.path.join(paths.CACHE, "beats", slug), cid
        os.makedirs(self.dir, exist_ok=True)
        self.path, self.log_path = os.path.join(self.dir, "work.json"), os.path.join(self.dir, "log.jsonl")
        self.data = {"id": self.id, "input": dict({"video": video, "text": None, "trim": trim, "track_point": None}, **(click or {})),
                     "type": kind, "settings": {}}
        self._log, self.echo, self.results = jlog.Log("log", echo=False, folder=self.dir), False, {}

    def target(self):
        return self.cid


def draft_for_clip(cid, video, trim, kind, prop=None, click=None, owner=None, by="af beats"):
    """prep, track and timing of the video stretch (cached), then a drafted sheet -> (sheet, work folder)"""
    from . import load_all, run as run_stage
    reg = load_all()
    w = Work(cid, video, trim, kind, click)
    for name in ("prep", "track", "timing"):
        w.results[name] = run_stage(reg[name], w)
    w.save()
    return draft_from(w.dir, w.video(), kind, cid, None, prop, owner, by), w.dir
