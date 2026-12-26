"""The Beats panel's endpoints (job view and review screen; the sheet itself: animforge\\stages\\beatsheet.py, the command: af beats).

    GET  /api/beats/<id>            a job's or a clip's beat sheet: status, beats, the fields still TO DESCRIBE, image_url, next
    GET  /api/beats/<id>/image      beats.png (each beat's frames, full size, labelled with video frame numbers)
    POST /api/beats/<id>/approve    the owner's "Beats OK" ({"continue": false} keeps a paused job paused; by default it is started again)
    POST /api/beats/<id>/reopen     an approved sheet back to draft
<id> is a job id or a clip id <pack>/<clip>. Describing the beats is `af beats <id> --set / --file` (an AI or a person, from the video).
"""
import os
import urllib.parse

from ..core import clip as C, paths
from ..core.errors import AFError
from ..stages import beats as B, beatsheet as S
from .base import file_reply


def _view(loc, s, **extra):
    out = B.summary(loc, s)
    png = os.path.join(loc["dir"], "beats.png")
    out["image_url"] = "/api/beats/%s/image?t=%d" % (urllib.parse.quote(loc["id"], safe="/"), int(os.path.getmtime(png))) if os.path.exists(png) else None
    out["fields"] = list(S.FIELDS)
    out["labels"] = S.LABELS
    if loc["kind"] == "job":
        out["job_status"] = (C.read_json(os.path.join(paths.JOBS, loc["job"], "job.json"), {}) or {}).get("status")
    out.update(extra)
    return out


def view(req):
    loc = B.locate(req.groups["id"])
    return _view(loc, S.load(loc["dir"]))


def image(req):
    loc = B.locate(req.groups["id"])
    return file_reply(os.path.join(loc["dir"], "beats.png"), max_age=3600)


def _change(req, fn):
    loc = B.locate(req.groups["id"])
    with B.named(loc["id"]), S.lock(loc["dir"]):
        s = S.load(loc["dir"])
        if s is None:
            raise AFError("E_NO_SOURCE", "no beat sheet for %s yet" % loc["id"], fix=B.summary(loc, None)["next"][0])
        changed = fn(s)
        if changed:
            S.save(loc["dir"], s)
    return loc, s, changed


def approve(req):
    """The owner's beats ok; a job paused at beats starts again (af run --job <id>: prep, track, timing from the cache)"""
    from . import jobs
    body = req.json()
    loc, s, changed = _change(req, lambda s: S.approve(s, "owner"))
    started = None
    if loc["kind"] == "job" and body.get("continue", True) is not False:
        if (C.read_json(os.path.join(paths.JOBS, loc["job"], "job.json"), {}) or {}).get("status") == "waiting_beats":
            started = jobs.start(loc["job"], again=True)
    return _view(loc, s, approved_now=bool(changed), start=started)


def reopen(req):
    def go(s):
        S.reopen(s, "owner")
        return True
    loc, s, _ = _change(req, go)
    return _view(loc, s, reopened=True)


ROUTES = [
    ("GET", r"^/api/beats/(?P<id>.+?)/image$", image),
    ("POST", r"^/api/beats/(?P<id>.+?)/approve$", approve),
    ("POST", r"^/api/beats/(?P<id>.+?)/reopen$", reopen),
    ("GET", r"^/api/beats/(?P<id>.+)$", view),
]
