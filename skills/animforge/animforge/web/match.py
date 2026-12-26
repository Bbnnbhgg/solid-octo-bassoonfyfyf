"""The Match panel's endpoints (job view and review screen; the match itself: animforge\\match\\store.py, the command: af match).

    GET  /api/match/<id>            a job's or a clip's match: status, key frames (marks, solved, guesses), image_url, next
    GET  /api/match/<id>/image      the sheet the owner judges: video | overlay | figure for every key frame
    POST /api/match/<id>/approve    the owner's "Match OK" ({"continue": false} keeps a paused job paused; by default it is started again)
    POST /api/match/<id>/skip       {"why": "..."}: the video has no blocky character to match; a paused job is started again too
    POST /api/match/<id>/reopen     takes the approval (or the skip) back
    GET  /api/waiting               everything that waits for the owner: beat sheets fully described and match sheets drawn, of clips and of paused jobs
<id> is a job id or a clip id <pack>/<clip>. Marking and solving the key frames is `af match <id>` (an AI or a person, from the video).
"""
import os
import urllib.parse

from ..cli.match import find, summary
from ..core import paths
from ..match import store as ST
from ..stages import waiting as W
from ..stages.match import paused
from .base import file_reply


def _view(i, cid, m, **extra):
    out = summary(cid, m)
    p = os.path.join(paths.AF, m["sheet"]) if m and m.get("sheet") else None
    out["image_url"] = "/api/match/%s/image?t=%d" % (urllib.parse.quote(i, safe="/"), int(os.path.getmtime(p))) if p and os.path.exists(p) else None
    return dict(out, id=i, reference=(m or {}).get("reference"), jobs=paused(cid), **extra)


def view(req):
    i = req.groups["id"]
    cid = find(i)
    return _view(i, cid, ST.load(cid))


def image(req):
    m = ST.need(find(req.groups["id"]))
    return file_reply(os.path.join(paths.AF, m.get("sheet") or "no sheet"), max_age=3600)


def _change(req, fn, go):
    from . import jobs
    i, body = req.groups["id"], req.json()
    cid = find(i)
    with ST.lock(cid):
        m = ST.need(cid)
        fn(m, body)
        ST.save(m)
    started = [dict(jobs.start(j, again=True), job=j) for j in paused(cid)] if go and body.get("continue", True) is not False else []
    return _view(i, cid, m, start=started)


def waiting(req):
    """what only needs the owner's word (stages\\waiting.py)"""
    return {"waiting": W.listing()}


ROUTES = [
    ("GET", r"^/api/waiting$", waiting),
    ("GET", r"^/api/match/(?P<id>.+?)/image$", image),
    ("POST", r"^/api/match/(?P<id>.+?)/approve$", lambda req: _change(req, lambda m, b: ST.approve(m), True)),
    ("POST", r"^/api/match/(?P<id>.+?)/skip$", lambda req: _change(req, lambda m, b: ST.skip(m, b.get("why")), True)),
    ("POST", r"^/api/match/(?P<id>.+?)/reopen$", lambda req: _change(req, lambda m, b: ST.reopen(m), False)),
    ("GET", r"^/api/match/(?P<id>.+)$", view),
]
