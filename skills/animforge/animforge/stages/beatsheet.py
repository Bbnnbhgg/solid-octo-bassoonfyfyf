"""Beat sheets (docs/RULES.md, order of work): before posing ANY clip, what each beat of the reference video does,
written from the video at full size, frame by frame. Posing waits until the owner approves it ("beats ok"); where the owner has described the
move, their description wins. The stage that drafts one for a job: stages\\beats.py; the command: `af beats` (cli\\beats.py).

beats.json (schema animforge.beats/1); next to it BEATS.md (the same as a table) and beats.png (each beat's frames, full size):
    {"schema", "clip", "job", "type", "prop", "reference": {"video", "start", "end", "fps", "crop", "frames_dir"},
     "status": "draft" | "described" | "approved", "approved_by", "approved", "owner_description",
     "beats": [{"n", "name", "frames": [a, b] (clip frames), "video_frames": [a, b], "right_hand", "left_hand", "legs", "body",
                "weapon", "notes", "unclear"}], "drafted_from", "rule", "history": [{"when", "by", "what"}]}
A beat runs from the pose on its first frame to the pose on its last; the next beat starts on that frame. A description field says
"TO DESCRIBE" until someone writes it (status "draft"); with every field written the sheet is "described"; only the owner's approval
(`af beats <id> --approve`) makes it "approved" and only `--reopen` takes that back. An approved sheet is never changed or redrafted.
"""
import contextlib
import os
import re

from PIL import Image, ImageDraw

from ..core import clip as C, paths
from ..core.errors import AFError
from .plot import _font

SCHEMA = "animforge.beats/1"
TODO = "TO DESCRIBE"
FIELDS = ("right_hand", "left_hand", "legs", "body", "weapon")            # what every beat must say
TEXT = FIELDS + ("notes", "unclear", "name")
LABELS = {"right_hand": "right hand", "left_hand": "left hand", "legs": "feet / legs", "body": "body (facing)", "weapon": "weapon"}
ALIASES = {"feet": "legs", "facing": "body", "right": "right_hand", "left": "left_hand", "description": "owner_description"}
RULE = "docs/RULES.md, order of work"
GAP = 4


# ------------------------------------------------------------------------------------------------ drafts from the timing moments
def _clamp(x, lo, hi):
    return int(max(lo, min(hi, int(round(float(x))))))


def _beat(name, a, b, notes=""):
    return {"name": name, "frames": [int(a), int(b)], "notes": notes}


def draft(kind, m, n, energy=None, fps=30.0):
    """timing moments (clip frames: stages\\moments.py) -> beats [{name, frames [a, b], notes}] over the trim 0..n"""
    if kind in ("combat", "tool"):
        return _strike(kind, m, n, energy, fps / 30.0)
    if kind == "locomotion":
        return _steps(m, n)
    return _emote(m, n)


def _strike(kind, m, n, E, g):
    """ready (when the wind-up starts later), wind-up, strike, hit / contact, follow-through, recovery, after (when the trim goes on)"""
    conf = lambda k: (m.get(k) or {}).get("confidence")
    hit = _clamp(m["hit"]["frame"], 0, n)
    s0 = _clamp(m["strike"]["frames"][0], 0, hit)
    ws = _clamp(m["windup_start"]["frame"], 0, s0)
    rec = _clamp(m["recovery_end"]["frame"], hit, n)
    rest, fe = (m.get("levels") or {}).get("rest"), None
    if E is not None and rest is not None and rec > hit:         # the follow-through: the motion right after the hit, until it dies
        q = hit + 1
        while q <= rec and q < len(E) and E[q] >= rest:
            q += 1
        fe = q - 1 if q <= rec else None
    if fe is None:
        fe = hit + round(2 * (rec - hit) / 3.0)                     # (where the template's follow key goes)
    ce = min(hit + max(1, int(round(g))), rec)                      # the contact: the hit frame and the one after
    fe = _clamp(fe, min(ce + 1, rec), rec)                          # the follow-through: at least a frame when there is room
    hn = "contact" if kind == "tool" else "hit"
    out = [_beat("ready", 0, ws, "before the wind-up")] if ws > 0 else []
    out += [_beat("wind-up", ws, s0, "drafted: from the detected wind-up start (confidence %s) to the strike" % conf("windup_start")),
            _beat("strike", s0, hit, "drafted: the fastest 2-4 frames (confidence %s)" % conf("strike")),
            _beat(hn, hit, ce, "drafted: the %s frame (confidence %s) and the frame after" % (hn, conf("hit"))),
            _beat("follow-through", ce, fe, "drafted: the motion after the %s, until it dies down" % hn),
            _beat("recovery", fe, rec, "drafted: back to a ready pose (recovery end confidence %s)" % conf("recovery_end"))]
    if rec < n:
        out.append(_beat("after", rec, n, "after the move: the next move, or still"))
    return out


def _steps(m, n):
    """one cycle (two steps) from the first contact: contact, down, passing, up per step"""
    per = m.get("period") or {}
    step = per.get("step")
    cs = [c for c in (m.get("contacts") or []) if 0 <= int(c["frame"]) < n]
    if not step or not cs:
        return [_beat("cycle", 0, n, "no clear cycle in the video (period %s): split it into steps (contact, down, passing, up) "
                                     "by hand" % per.get("frames"))]
    out, a = [], int(cs[0]["frame"])
    for i in range(2):
        b = min(n, int(round(cs[i + 1]["frame"] if i + 1 < len(cs) else a + float(step))))
        if b <= a:
            break
        side = cs[i]["side"] if i < len(cs) else "LR"[i % 2]
        q = [a + int(round(k * (b - a) / 4.0)) for k in range(5)]
        for k, name in enumerate(("contact", "down", "passing", "up")):
            note = ("drafted: an energy minimum one step apart (confidence %s); L / R is a convention (a silhouette cannot tell left "
                    "from right): say which foot leads" % cs[i].get("confidence") if k == 0 and i < len(cs)
                    else "drafted: a quarter of the step")
            out.append(_beat("%s %s" % (name, side), q[k], q[k + 1], note))
        a = b
    return out


def _emote(m, n):
    """start, onset (into the main pose), peak (and its hold), settle (back), end"""
    on = _clamp(m["start"]["frame"], 0, n)
    pk = _clamp(m["peak"]["frame"], on, n)
    st = _clamp(m["end"]["frame"], pk, n)
    pe = next((int(b) for a, b in (m.get("holds") or []) if abs(int(a) - pk) <= 1 and int(b) > pk), None)
    pe = _clamp(pk + round(0.55 * (st - pk)) if pe is None else pe, pk, st)
    return [_beat("start", 0, on, "still before the move"), _beat("onset", on, pk, "drafted: the motion into the main pose"),
            _beat("peak", pk, pe, "drafted: the main pose (and its hold)"), _beat("settle", pe, st, "drafted: back toward rest"),
            _beat("end", st, n, "still after the move")]


def new_sheet(beats, reference, clip=None, job=None, kind=None, prop=None, owner=None, drafted_from=None, by="af"):
    start, out = int(reference["start"]), []
    for i, b in enumerate(beats, 1):
        a, z = b["frames"]
        e = {"n": i, "name": b["name"], "frames": [a, z], "video_frames": [start + a, start + z]}
        e.update({f: TODO for f in FIELDS})
        if not prop and kind not in ("combat", "tool"):
            e["weapon"] = "none (no prop)"
        e.update(notes=b.get("notes") or "", unclear="")
        out.append(e)
    s = {"schema": SCHEMA, "clip": clip, "job": job, "type": kind, "prop": prop, "reference": reference, "status": "draft",
         "approved_by": None, "approved": None, "owner_description": owner or None, "beats": out, "drafted_from": drafted_from,
         "rule": RULE, "history": []}
    log(s, by, "drafted %d beats from the timing" % len(out))
    s["status"] = recount(s)
    return s


# ------------------------------------------------------------------------------------------------ state
def _todo(v):
    v = str(v or "").strip()
    return not v or v.upper() == TODO


def pending(s):
    """the fields still TO DESCRIBE, as N.field"""
    return ["%d.%s" % (b["n"], f) for b in s.get("beats") or [] for f in FIELDS if _todo(b.get(f))]


def recount(s):
    """draft / described from the fields (an approved sheet stays approved)"""
    if s.get("status") == "approved":
        return "approved"
    return "draft" if not s.get("beats") or pending(s) else "described"


def log(s, by, what, **more):
    s.setdefault("history", []).append(dict({"when": C.now(), "by": by, "what": what}, **more))


def lock(folder):
    """one writer at a time (a folder not made yet has no sheet to fight over: no lock, no empty folder left behind)"""
    from .pipeline import FileLock
    if not os.path.isdir(folder):
        return contextlib.nullcontext()
    return FileLock(os.path.join(folder, "beats.lock"), "the beat sheet in %s" % paths.rel(folder), wait=20.0, stale=120.0)


def _locked(s, fix):
    if s.get("status") == "approved":
        raise AFError("E_BAD_INPUT", "this beat sheet is approved (the owner's beats ok, %s): an approved sheet is never changed" % s.get("approved"),
                      cause="only --reopen sets it back to draft", fix=fix)


def _abs(p):
    if not p:
        return None
    if os.path.isabs(p):
        return p
    for base in (paths.KIT, paths.AF):
        if os.path.exists(os.path.join(base, p)):
            return os.path.normpath(os.path.join(base, p))
    return os.path.normpath(os.path.join(paths.KIT, p))


def ref_key(r):
    """what makes two references the same video stretch: the file, the first and the last video frame"""
    v = _abs((r or {}).get("video"))
    return (os.path.normcase(os.path.abspath(v)) if v else "", int((r or {}).get("start", -1)), int((r or {}).get("end", -1)))


def pair(v, what="frames"):
    vals = v if isinstance(v, (list, tuple)) else re.findall(r"\d+", str(v))
    try:
        a, b = (int(x) for x in vals)
    except (TypeError, ValueError):
        raise AFError("E_BAD_INPUT", "%s must be two frame numbers, got %r" % (what, v), fix='--set 2.%s "9,17"   (first, last)' % what)
    return [a, b]


def check_frames(s):
    """every beat inside the trim and in order (a beat may start on the frame the last one ended on, never before)"""
    r = s["reference"]
    n, out, last = int(r["end"]) - int(r["start"]), [], None
    for b in s["beats"]:
        a, z = b["frames"]
        if not 0 <= a <= z <= n:
            out.append("beat %d (%s): frames %d-%d are not inside the trim 0-%d (video %d-%d)" % (b["n"], b["name"], a, z, n, r["start"], r["end"]))
        if last is not None and a < last[1]:
            out.append("beat %d (%s) starts at %d, before beat %d ends (%d)" % (b["n"], b["name"], a, last[0], last[1]))
        last = (b["n"], z)
    return out


# ------------------------------------------------------------------------------------------------ changes
def set_fields(s, pairs, by="agent", fix="af beats <id> --reopen"):
    """--set N.field "text" (or owner_description "text") -> the names changed; frames are re-checked"""
    _locked(s, fix)
    start, changed = int(s["reference"]["start"]), []
    for key, text in pairs:
        m = re.fullmatch(r"\s*(\d+)\.(\w+)\s*", str(key))
        if not m:
            if ALIASES.get(key.strip(), key.strip()) != "owner_description":
                raise AFError("E_BAD_INPUT", "--set takes N.field (the beat's number, a dot, a field) or owner_description, got '%s'" % key,
                              fix='af beats <id> --set 2.right_hand "raises the blade over the right shoulder"')
            s["owner_description"] = str(text).strip() or None
            changed.append("owner_description")
            continue
        i, f = int(m.group(1)), ALIASES.get(m.group(2), m.group(2))
        b = next((x for x in s["beats"] if x["n"] == i), None)
        if b is None:
            raise AFError("E_BAD_INPUT", "no beat %d: the sheet has beats 1-%d" % (i, len(s["beats"])), fix="af beats <id>   (the beats)")
        if f in ("frames", "video_frames"):
            a, z = pair(text, f)
            if f == "video_frames":
                a, z = a - start, z - start
            b["frames"], b["video_frames"] = [a, z], [start + a, start + z]
        elif f in TEXT:
            b[f] = str(text).strip() or (TODO if f in FIELDS else "")
        else:
            raise AFError("E_BAD_INPUT", "no field '%s' in a beat" % m.group(2),
                          fix="fields: %s, frames, video_frames (or owner_description)" % ", ".join(TEXT))
        changed.append("%d.%s" % (i, f))
    probs = check_frames(s)
    if probs:
        raise AFError("E_BAD_INPUT", "; ".join(probs), fix='af beats <id> --set N.frames "a,b"   (clip frames; or N.video_frames)')
    s["status"] = recount(dict(s, status=None))
    log(s, by, "set " + ", ".join(changed))
    return changed


def import_sheet(old, data, by="agent", src="a file", fix="af beats <id> --reopen"):
    """a whole filled sheet (af beats <id> --file): checked against the current one -> (new sheet, notes). An approval in the file
    is never imported (the owner approves with --approve), nor an owner_description (that comes from the job or from the owner)"""
    if old:
        _locked(old, fix)
    if not isinstance(data, dict) or not isinstance(data.get("beats"), list) or not data["beats"]:
        raise AFError("E_BAD_INPUT", "%s is not a beat sheet: it needs \"beats\": [{\"name\", \"frames\", \"right_hand\", ...}]" % src,
                      fix="af beats <id> --json   (the current sheet: fill it in and import that)")
    if data.get("schema") not in (None, SCHEMA):
        raise AFError("E_BAD_INPUT", "%s has schema %r, not %s" % (src, data.get("schema"), SCHEMA))
    ref = (old or {}).get("reference") or data.get("reference")
    if not isinstance(ref, dict) or any(ref.get(k) is None for k in ("video", "start", "end", "fps")):
        raise AFError("E_BAD_INPUT", "%s has no reference {video, start, end, fps} and there is no sheet to take it from" % src,
                      fix="af beats <clip> --video <video> --start <s> --end <s> --type <type>   (drafts one), then --file")
    if old and data.get("reference") and ref_key(data["reference"]) != ref_key(old["reference"]):
        raise AFError("E_BAD_INPUT", "%s describes %s frames %s-%s, this sheet %s frames %s-%s" % (
            src, data["reference"].get("video"), data["reference"].get("start"), data["reference"].get("end"),
            ref["video"], ref["start"], ref["end"]), fix="describe this sheet's frames (af beats <id>), or draft a new one")
    start, beats = int(ref["start"]), []
    for i, b in enumerate(data["beats"], 1):
        if not isinstance(b, dict):
            raise AFError("E_BAD_INPUT", "beat %d in %s is not an object" % (i, src))
        extra = set(b) - set(TEXT) - {"n", "frames", "video_frames"}
        if extra:
            raise AFError("E_BAD_INPUT", "beat %d has unknown fields: %s" % (i, ", ".join(sorted(extra))),
                          fix="fields: n, name, frames, video_frames, %s" % ", ".join(TEXT[:-1]))
        if b.get("frames") is not None:
            a, z = pair(b["frames"])
            if b.get("video_frames") is not None and pair(b["video_frames"], "video_frames") != [start + a, start + z]:
                raise AFError("E_BAD_INPUT", "beat %d: frames %s and video_frames %s disagree (clip frame 0 = video frame %d)" % (
                    i, b["frames"], b["video_frames"], start))
        elif b.get("video_frames") is not None:
            a, z = (x - start for x in pair(b["video_frames"], "video_frames"))
        else:
            raise AFError("E_BAD_INPUT", "beat %d has no frames (clip) or video_frames" % i)
        e = {"n": i, "name": str(b.get("name") or "beat %d" % i).strip(), "frames": [a, z], "video_frames": [start + a, start + z]}
        e.update({f: str(b.get(f) or TODO).strip() or TODO for f in FIELDS})
        e.update(notes=str(b.get("notes") or "").strip(), unclear=str(b.get("unclear") or "").strip())
        beats.append(e)
    new = dict(old) if old else {"schema": SCHEMA, "clip": data.get("clip"), "job": None, "type": data.get("type"), "prop": data.get("prop"),
                                 "reference": ref, "owner_description": None, "drafted_from": "imported", "rule": RULE, "history": []}
    new.update(beats=beats, status=None, approved_by=None, approved=None)
    probs = check_frames(new)
    if probs:
        raise AFError("E_BAD_INPUT", "; ".join(probs), fix="clip frames run 0-%d (video %d-%d)" % (int(ref["end"]) - start, start, ref["end"]))
    new["status"] = recount(new)
    notes = []
    if data.get("status") == "approved" or data.get("approved_by"):
        notes.append("the file says approved: an approval is never imported (the owner: af beats <id> --approve)")
    if data.get("owner_description") and data["owner_description"] != new.get("owner_description"):
        notes.append("the file's owner_description was not used: the owner's description comes from the job or from the owner (--set owner_description)")
    log(new, by, "imported %d beats from %s" % (len(beats), src), **({"replaced": old["beats"]} if old else {}))
    return new, notes


def approve(s, by="owner"):
    """The owner's "beats ok"; refused while a field is still TO DESCRIBE"""
    if s.get("status") == "approved":
        return False
    p = pending(s)
    if p:
        raise AFError("E_BAD_INPUT", "%d fields are still TO DESCRIBE (%s%s): describe every beat before the beats ok" % (
            len(p), ", ".join(p[:6]), "..." if len(p) > 6 else ""), cause="a beat sheet that says nothing cannot be checked",
            fix='af beats <id> --set %s "..."   (or --file a filled sheet)' % p[0])
    s.update(status="approved", approved_by=by, approved=C.now())
    log(s, by, "approved (beats ok)")
    return True


def reopen(s, by="owner"):
    was = s.get("status")
    s.update(status="draft", approved_by=None, approved=None)
    log(s, by, "reopened (was %s)" % was)


# ------------------------------------------------------------------------------------------------ files: beats.json, BEATS.md, beats.png
def load(folder):
    return C.read_json(os.path.join(folder, "beats.json"))


def save(folder, s):
    """beats.json, BEATS.md and (when the frames are there) beats.png -> the beats.png path or None"""
    os.makedirs(folder, exist_ok=True)
    C.write_json(os.path.join(folder, "beats.json"), s)
    tmp = os.path.join(folder, "BEATS.md.%d.tmp" % os.getpid())
    with open(tmp, "w", encoding="utf8") as f:
        f.write(markdown(s))
    os.replace(tmp, os.path.join(folder, "BEATS.md"))
    return draw(s, os.path.join(folder, "beats.png"))


def _cell(v):
    return str(v if v is not None else "").replace("|", "\\|").replace("\n", " ").strip()


def markdown(s):
    r = s["reference"]
    out = ["# Beat sheet: %s%s" % (s.get("clip") or "-", " (job %s)" % s["job"] if s.get("job") else ""), "",
           "- reference: %s, video frames %s-%s at %s fps (clip frame 0 = video frame %s)" % (r.get("video"), r["start"], r["end"], r["fps"], r["start"]),
           "- status: **%s**%s" % (s["status"], " (approved by %s, %s)" % (s.get("approved_by"), s.get("approved")) if s["status"] == "approved"
                                   else " (posing waits for the owner's \"beats ok\")"),
           "- type: %s; prop: %s; %d fields TO DESCRIBE" % (s.get("type"), s.get("prop") or "none", len(pending(s))), ""]
    if s.get("owner_description"):
        out += ["**the owner's description (it wins over the beats below):** %s" % _cell(s["owner_description"]), ""]
    cols = ["#", "beat", "clip frames", "video frames"] + [LABELS[f] for f in FIELDS] + ["notes", "unclear"]
    out += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for b in s["beats"]:
        cells = [b["n"], b["name"], "%d-%d" % tuple(b["frames"]), "%d-%d" % tuple(b["video_frames"])] + [b.get(f) for f in FIELDS] + \
                [b.get("notes"), b.get("unclear")]
        out.append("| " + " | ".join(_cell(c) for c in cells) + " |")
    out += ["", "Frames: beats.png (each beat's frames from the full-size video, labelled with video frame numbers). A beat runs from "
                "the pose on its first frame to the pose on its last. Write what the video shows; if it is unclear, say so in "
                "\"unclear\" instead of guessing. Rule: %s." % RULE]
    return "\n".join(out) + "\n"


def frame_file(fdir, n):
    return os.path.join(fdir, "f_%05d.png" % int(n))


def pick(a, z):
    """a beat's frames for the picture: all of a short beat, every 2nd of a long one (about 12 at most), both ends always"""
    n = z - a + 1
    step = 1 if n <= 7 else max(2, -(-n // 12))
    fs = list(range(a, z + 1, step))
    return fs + [z] if fs[-1] != z else fs


def _box(crop, W, H, grow=0.15):
    """the tracker's union crop grown by 15% each side (a weapon reaches out of it); the whole frame without one"""
    if not crop:
        return [0, 0, W, H]
    x0, y0, x1, y1 = (float(v) for v in crop)
    p = grow * max(x1 - x0, y1 - y0)
    return [int(max(0, x0 - p)), int(max(0, y0 - p)), int(min(W, x1 + p)), int(min(H, y1 + p))]


def _tile(path, box, tw, th):
    if not os.path.exists(path):
        t = Image.new("RGB", (tw, th), (60, 60, 66))
        ImageDraw.Draw(t).text((8, th // 2), "frame missing", fill=(220, 220, 220), font=_font(14))
        return t
    with Image.open(path) as im:
        return im.convert("RGB").crop(tuple(box)).resize((tw, th), Image.LANCZOS)


def draw(s, out, tile_h=260, max_w=1900, max_h=480):
    """beats.png: one band per beat (its number, name, clip and video frames, how many fields are still TO DESCRIBE), then its
    frames at full resolution around the character (never shrunk below the video's own size up to 480 px high, never smaller
    than 260), each labelled with its video frame (yellow) and clip frame"""
    r = s.get("reference") or {}
    fdir = _abs(r.get("frames_dir"))
    if not fdir or not os.path.isdir(fdir) or not s.get("beats"):
        return None
    start = int(r["start"])
    first = next((frame_file(fdir, start + f) for b in s["beats"] for f in b["frames"] if os.path.exists(frame_file(fdir, start + f))), None)
    if first is None:
        return None
    with Image.open(first) as im:
        W, H = im.size
    box = _box(r.get("crop"), W, H)
    tile_h = int(min(max_h, max(tile_h, box[3] - box[1])))
    tw = max(40, int(round(tile_h * (box[2] - box[0]) / float(max(1, box[3] - box[1])))))
    per = max(2, min(8, (max_w + GAP) // (tw + GAP)))
    M, TITLE, HEAD = 10, 52, 30
    rows = [(b, pick(*b["frames"])) for b in s["beats"]]
    lines = lambda fs: -(-len(fs) // per)
    width = 2 * M + per * (tw + GAP) - GAP
    img = Image.new("RGB", (width, M + TITLE + sum(HEAD + lines(fs) * (tile_h + GAP) for _, fs in rows) + M), (24, 26, 32))
    d = ImageDraw.Draw(img)
    f12, f16, f20 = _font(12), _font(16), _font(20)
    d.text((M, M), "Beat sheet %s: %s" % (s.get("clip") or "", s.get("status")), fill=(240, 240, 240), font=f20)
    d.text((M, M + 28), "%s, video frames %d-%d at %s fps. For each beat: right hand, left hand, feet / legs, body (which way it faces), "
                        "weapon. Unclear? say so." % (r.get("video"), start, int(r["end"]), r.get("fps")), fill=(170, 175, 190), font=f12)
    y = M + TITLE
    for b, fs in rows:
        p = sum(_todo(b.get(f)) for f in FIELDS)
        d.rectangle([M, y, width - M, y + HEAD - 5], fill=(44, 48, 60))
        d.text((M + 6, y + 4), "%d  %s    clip %d-%d    video %d-%d%s" % (b["n"], b["name"], b["frames"][0], b["frames"][1], b["video_frames"][0],
                                                                         b["video_frames"][1], "    (%d fields TO DESCRIBE)" % p if p else ""),
               fill=(255, 200, 90) if p else (150, 220, 160), font=f16)
        y += HEAD
        for i, f in enumerate(fs):
            x, yy = M + (i % per) * (tw + GAP), y + (i // per) * (tile_h + GAP)
            img.paste(_tile(frame_file(fdir, start + f), box, tw, tile_h), (x, yy))
            lab, sub = "v%d" % (start + f), "f%d" % f
            d.rectangle([x, yy, x + 8 + max(d.textlength(lab, font=f16), d.textlength(sub, font=f12)), yy + 36], fill=(0, 0, 0))
            d.text((x + 4, yy + 2), lab, fill=(255, 230, 0), font=f16)
            d.text((x + 4, yy + 21), sub, fill=(200, 200, 200), font=f12)
        y += lines(fs) * (tile_h + GAP)
    tmp = out + ".%d.tmp.png" % os.getpid()
    img.save(tmp)
    os.replace(tmp, out)
    return out


def text_lines(s):
    """the sheet for people: one block per beat"""
    r = s["reference"]
    out = ["reference: %s video frames %s-%s at %s fps (clip frame 0 = video frame %s)" % (r.get("video"), r["start"], r["end"], r["fps"], r["start"])]
    if s.get("owner_description"):
        out.append("the owner's description (wins): %s" % s["owner_description"])
    for b in s["beats"]:
        out.append("%2d %-16s clip %d-%d = video %d-%d" % (b["n"], b["name"], b["frames"][0], b["frames"][1], b["video_frames"][0], b["video_frames"][1]))
        out += ["     %-14s %s" % (LABELS[f] + ":", b.get(f) or "") for f in FIELDS]
        out += ["     %-14s %s" % (k + ":", b[k]) for k in ("notes", "unclear") if b.get(k)]
    return out
