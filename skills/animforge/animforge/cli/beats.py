"""af beats: the beat sheet of a job or a clip (docs/RULES.md "Beat sheet first"; the model: stages\\beatsheet.py).

    af beats <job|clip>                                  the sheet: every beat's frames (clip and video) and what each part does
    af beats <clip> --video V --start S --end S --type T [--prop P] [--click x,y@f]
                                                         a draft for a clip without a job (prep, track, timing cached) ->
                                                         Library\\<pack>\\<clip>\\beats.json, BEATS.md, beats.png
    af beats <id> --draft                                draft again from the timing (a sheet that is not approved)
    af beats <id> --set N.field "text" [--set ...]       describe: right_hand, left_hand, legs, body, weapon, notes, unclear,
                                                         name, frames "a,b" (clip), video_frames "a,b"; or owner_description "..."
    af beats <id> --file beats.json                      a whole filled sheet, checked (frames in the trim, in order)
    af beats <id> --approve                              the owner's "beats ok": posing (af key, af run --job) may start
    af beats <id> --reopen                               an approved sheet back to draft (the owner)
A job paused at beats (status waiting_beats) continues with `af run --job <id>` after the approval.
"""
import contextlib
import json
import os

from ..core import clip as C, paths
from ..core.errors import AFError
from ..stages import beats as B, beatsheet as S


def _trim(a, sheet):
    if a.start is not None or a.end is not None:
        if a.start is None or a.end is None or a.end <= a.start:
            raise AFError("E_BAD_INPUT", "--start and --end (seconds) go together, the end after the start",
                          fix="af beats <clip> --video <video>.mp4 --start 172.4 --end 173.4 --type combat")
        if a.end - a.start > 20:
            raise AFError("E_BAD_INPUT", "the trim is %.1f s: a beat sheet is one move or one cycle (at most 20 s)" % (a.end - a.start))
        return [a.start, a.end]
    r = (sheet or {}).get("reference") or {}
    if r.get("fps") and r.get("start") is not None and r.get("end") is not None:
        f = float(r["fps"])
        return [int(r["start"]) / f, int(r["end"]) / f]
    raise AFError("E_BAD_INPUT", "a draft for a clip needs the video stretch: --start and --end (seconds)",
                  fix="af beats <clip> --video <video> --start <s> --end <s> --type <type>")


def _draft_clip(a, loc, old):
    from .jobs import _click, _prop, _video
    r = (old or {}).get("reference") or {}
    if not (a.video or r.get("video")):
        raise AFError("E_BAD_INPUT", "no sheet for %s yet: a draft needs the reference video" % loc["id"],
                      fix="af beats %s --video <video>.mp4 --start <s> --end <s> --type combat" % loc["id"])
    absv, rel = _video(a.video or r["video"])
    kind = a.type or (old or {}).get("type") or "combat"
    prop = _prop(a.prop) if a.prop else (old or {}).get("prop")
    sheet, wdir = B.draft_for_clip(loc["id"], rel, _trim(a, old), kind, prop, _click(a.click) if a.click else None,
                                   (old or {}).get("owner_description"), by=a.by)
    return sheet, wdir


def _draft(a, loc, old):
    """a fresh draft (job: from its timing; clip: from --video or the sheet's reference) -> (sheet or None when kept, notes)"""
    approved = bool(old) and old.get("status") == "approved"
    refuse = AFError("E_BAD_INPUT", "%s's beat sheet is approved (the owner's beats ok, %s): it is never redrafted" % (loc["id"], (old or {}).get("approved")),
                     cause="only --reopen sets an approved sheet back to draft", fix="(the owner) af beats %s --reopen" % loc["id"])
    if approved and (a.draft or loc["kind"] == "job"):
        raise refuse
    if loc["kind"] == "job":
        if a.video or a.start is not None or a.end is not None:
            raise AFError("E_BAD_INPUT", "a job's beat sheet comes from the job's own video and trim",
                          fix="af beats %s --draft   (from its timing)   or   af run <video> --start <s> --end <s>   (a new job)" % loc["id"])
        from ..stages.pipeline import Job
        j = Job(loc["job"], echo=False)
        sheet = B.draft_from(j.dir, j.video(), j.data.get("type"), j.target(), j.id, j.data.get("prop"),
                             (old or {}).get("owner_description") or j.data.get("description"), by=a.by)
        notes = []
    else:
        sheet, wdir = _draft_clip(a, loc, old)
        notes = ["prep, track and timing: %s (cached)" % paths.rel(wdir)]
        if old and S.ref_key(old["reference"]) == S.ref_key(sheet["reference"]) and not a.draft:
            return None, notes + ["kept the sheet: it is for the same video stretch (%d beats, %s)%s" % (
                len(old["beats"]), old["status"], "" if approved else "; --draft starts over")]
        if approved:
            raise refuse
    if old:
        sheet["history"] = old.get("history", []) + sheet["history"]
        S.log(sheet, a.by, "redrafted", replaced=old["beats"])
        notes.append("the old beats are in the sheet's history")
    return sheet, notes


def cmd_beats(a):
    if a.approve and a.reopen:
        raise AFError("E_BAD_INPUT", "--approve and --reopen undo each other: one at a time")
    loc = B.locate(a.id, draft=bool(a.video or a.draft))
    acts, notes = [], []
    changing = a.video or a.draft or a.file or a.set or a.approve or a.reopen
    with B.named(loc["id"]), S.lock(loc["dir"]) if changing else contextlib.nullcontext():
        s = S.load(loc["dir"])
        if s is not None and s.get("schema") != S.SCHEMA:
            raise AFError("E_BAD_INPUT", "%s is not a beat sheet (schema %r)" % (paths.rel(os.path.join(loc["dir"], B.NAME)), s.get("schema")))
        fix = "(the owner) af beats %s --reopen" % loc["id"]
        if a.reopen:
            if s is None:
                raise AFError("E_NO_SOURCE", "no beat sheet for %s to reopen" % loc["id"], fix="af beats %s" % loc["id"])
            S.reopen(s, "owner")
            acts.append("reopened: draft again (posing waits for a new beats ok)")
        if a.video or a.draft:
            new, n = _draft(a, loc, s)
            notes += n
            if new is not None:
                s = new
                acts.append("drafted %d beats from the timing" % len(s["beats"]))
        if a.file:
            p = next((c for c in (a.file, os.path.join(paths.AF, a.file), os.path.join(paths.KIT, a.file)) if os.path.isfile(c)), a.file)
            try:
                with open(p, encoding="utf8") as f:
                    data = json.load(f)
            except (OSError, ValueError) as e:
                raise AFError("E_BAD_INPUT", "cannot read %s: %s" % (a.file, e), fix="af beats %s --json > beats.json   (fill it in, then --file it)" % loc["id"])
            s, n = S.import_sheet(s, data, by=a.by, src=os.path.basename(p), fix=fix)
            s.update(clip=loc["clip"], job=loc["job"])
            notes += [x.replace("<id>", loc["id"]) for x in n]
            acts.append("imported %d beats from %s" % (len(s["beats"]), a.file))
        if a.set:
            if s is None:
                raise AFError("E_NO_SOURCE", "no beat sheet for %s yet" % loc["id"], fix=B.summary(loc, None)["next"][0])
            acts.append("set " + ", ".join(S.set_fields(s, a.set, by=a.by, fix=fix)))
        if a.approve:
            if s is None:
                raise AFError("E_NO_SOURCE", "no beat sheet for %s to approve" % loc["id"], fix=B.summary(loc, None)["next"][0])
            who = a.by if a.by in ("example", "ai") else "owner"           # the release's example says yes to itself; every other ok is the owner's
            if S.approve(s, who):
                acts.append("approved by %s (beats ok): posing may start" % who)
            else:
                notes.append("already approved (%s): nothing changed" % s.get("approved"))
        if acts:
            S.save(loc["dir"], s)
    out = B.summary(loc, s)
    out.update(ok=True, done=acts, notes=notes)
    if s is None:
        out["text"] = ["beats %s: no beat sheet yet (%s)" % (loc["id"], out["file"])]
        return out
    head = "beats %s: %s, %d beats%s   (%s)" % (loc["id"], s["status"], len(s["beats"]),
                                             ", %d fields TO DESCRIBE" % len(out["pending"]) if out["pending"] else "", out["file"])
    if s["status"] == "approved":
        head += "   approved by %s %s" % (s.get("approved_by"), s.get("approved"))
    text = [head] + ["  " + x for x in acts] + ["  note: " + x for x in notes] + S.text_lines(s)
    text.append("frames: %s   table: %s" % (out["image"] or "(no frames to draw)", out.get("md")))
    if loc["kind"] == "job":
        jd = C.read_json(os.path.join(paths.JOBS, loc["job"], "job.json"), {}) or {}
        if jd.get("status") == "waiting_beats" and s["status"] == "approved":
            text.append("job %s is paused at beats: af run --job %s continues it" % (loc["job"], loc["job"]))
        out["job_status"] = jd.get("status")
    out["text"] = text
    return out


def register(sub):
    s = sub.add_parser("beats", help="the beat sheet of a job or clip: draft, describe (--set / --file), the owner's beats ok (--approve)",
                       description="Before posing ANY clip: for each beat of the reference video, its frames and what the right hand, "
                                   "the left hand, the feet and legs, the body (facing) and the weapon do. Posing waits for the owner's "
                                   "beats ok (--approve).")
    s.add_argument("id", help="a job id (Jobs\\<id>) or a clip id (<pack>/<clip>; a clip not made yet is fine)")
    s.add_argument("--video", help="draft for a clip: the reference video (relative to this folder, or absolute)")
    s.add_argument("--start", type=float, help="the move's first frame, seconds")
    s.add_argument("--end", type=float, help="the move's last frame, seconds")
    s.add_argument("--type", choices=("combat", "tool", "locomotion", "emote"), help="what the beats are drafted from (default combat)")
    s.add_argument("--prop", help="the weapon / tool in AnimForge\\props (without one a non-combat sheet's weapon says none)")
    s.add_argument("--click", help="the character, x,y@frame (default: the largest moving region)")
    s.add_argument("--draft", action="store_true", help="draft again from the timing (not an approved sheet)")
    s.add_argument("--set", nargs=2, action="append", metavar=("N.FIELD", "TEXT"), help='describe a beat, e.g. --set 2.right_hand "..."')
    s.add_argument("--file", help="import a whole filled sheet (beats.json format), checked")
    s.add_argument("--approve", action="store_true", help="the owner's beats ok (records approved_by owner and the time)")
    s.add_argument("--reopen", action="store_true", help="an approved sheet back to draft")
    s.add_argument("--by", default="af beats", help="who wrote the change, for the sheet's history (e.g. claude, owner)")
    s.set_defaults(run=cmd_beats)
