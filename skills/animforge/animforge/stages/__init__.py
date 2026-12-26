"""Job stages for `af run`: small pluggable steps, each cached by the hash of its inputs.

    prep    video + trim -> frames\\f_NNNNN.png (source frame numbers, source fps), preview.png, prep.json
    track   frames + click -> track.json (per frame: box, mask area, centroid, smooth crop), masks.npz, track.png
            (SAM 2.1 from the click; no click: the largest moving region; SAM missing or failing: that region alone)
    timing  frames + track -> timing.json (motion energy, key moments with confidence), timing.png (curve + crops, check by eye)
    beats   timing -> beats.json, BEATS.md, beats.png: the beat sheet (docs/RULES.md "Beat sheet first"); the job PAUSES
            here (status waiting_beats) until the owner approves it: af beats <job> --approve, then af run --job <id> continues
    match   the approved beats -> the clip's match.json: the video's key frames matched limb by limb (af match); the job PAUSES
            here (status waiting_match) until the owner's match ok: af match <clip> --approve (or --skip: no blocky character in the video)
    spec    timing + the approved beats and match + job settings -> spec.json: key poses AT the beat frames, the matched ones, else
            from stages\\templates.py
    build   spec.json -> a new Library clip version through `af key` (animate, auto-fix, gates, sheet)
    report  report.json: every stage's state, seconds and log, the clip, what a person or AI must still pose, next commands

A stage is Stage(name, run, inputs, outputs, settings, check, cache, version):
    inputs    what the cache key is made of: job values (video, trim, click, type, text, prop, style, rigs, sliders, target)
              and earlier stages (their result hash, so a changed upstream result invalidates everything after it)
    outputs   files / folders it writes. A cached stage writes them into Cache\\stages\\<stage>\\<hash>\\ and they are copied
              into Jobs\\<id>\\ (folders are hard-linked); an uncached stage writes straight into Jobs\\<id>\\
    settings  defaults; a job overrides them in job.json "settings": {"<stage>": {...}}; env names in `env` override both
    run(job, out_dir, settings) -> result dict (saved as result.json next to the outputs)
    check(job, result, out_dir) -> list of problems; a cached result is reused only when its check finds none
Add a stage: a module with @stage(...), imported in load_all(), named in PLANS.
"""
import hashlib
import json
import os
import shutil

from ..core import clip as C, paths
from ..core.errors import AFError

CACHE = os.path.join(paths.CACHE, "stages")
REGISTRY = {}
PLANS = {"video": ("prep", "track", "timing", "beats", "match", "spec", "build", "report"), "text": ("spec", "build", "report")}
WAITING = {"waiting_beats": "beats ok", "waiting_match": "match ok"}             # a paused job's status -> the owner's word it waits for


class Stage:
    def __init__(self, name, run, inputs=(), outputs=(), settings=None, check=None, cache=True, version=1, what="", env=None):
        self.name, self.fn, self.inputs, self.outputs = name, run, tuple(inputs), tuple(outputs)
        self.settings, self.check_fn, self.cache, self.version = dict(settings or {}), check, cache, version
        self.what, self.env = what, dict(env or {})

    def info(self):
        return {"name": self.name, "what": self.what, "inputs": list(self.inputs), "outputs": list(self.outputs),
                "settings": self.settings, "cache": self.cache, "version": self.version, "env": self.env}


def stage(name, **kw):
    """decorator: register fn(job, out_dir, settings) -> result as a stage"""
    def deco(fn):
        REGISTRY[name] = Stage(name, fn, **kw)
        return fn
    return deco


def load_all():
    from . import prep, track, timing, beats, match, spec, build, report  # noqa: F401  (each module registers its stage)
    return REGISTRY


def digest(obj, n=16):
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:n]


def settings_for(st, job):
    s = dict(st.settings)
    s.update(((job.data.get("settings") or {}).get(st.name)) or {})
    for key, var in st.env.items():
        if os.environ.get(var):
            s[key] = os.environ[var]
    return s


def cache_key(st, job, settings):
    return digest({"stage": st.name, "v": st.version, "in": {n: job.value(n) for n in st.inputs}, "settings": settings})


def _link(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def materialize(st, src, dst):
    """the stage's outputs from its cache folder into the job folder (folders mirrored with hard links)"""
    for name in st.outputs:
        s, d = os.path.join(src, name), os.path.join(dst, name)
        if os.path.isdir(s):
            os.makedirs(d, exist_ok=True)
            want = set(os.listdir(s))
            for n in os.listdir(d):
                if n not in want:
                    os.remove(os.path.join(d, n))
            for n in want:
                p = os.path.join(d, n)
                if os.path.exists(p) and os.path.getsize(p) == os.path.getsize(os.path.join(s, n)):
                    continue
                if os.path.exists(p):
                    os.remove(p)
                _link(os.path.join(s, n), p)
        elif os.path.isfile(s):
            shutil.copy2(s, d)


def run(st, job):
    """one stage for one job, or its cached result when the inputs are unchanged; returns the result dict"""
    settings = settings_for(st, job)
    h = cache_key(st, job, settings)
    if not st.cache:
        res = st.fn(job, job.dir, settings) or {}
        problems = st.check_fn(job, res, job.dir) if st.check_fn else []
        if problems:
            raise AFError("E_JOB", "%s stage: %s" % (st.name, "; ".join(problems)), fix="af job %s" % job.id)
        res.update(hash=h, cached=False)
        return res
    cdir = os.path.join(CACHE, st.name, h)
    res = C.read_json(os.path.join(cdir, "result.json"))
    if res is not None and not (st.check_fn and st.check_fn(job, res, cdir)):
        res["cached"] = True
        job.log("cached result reused (%s)" % paths.rel(cdir), st.name)
    else:
        tmp = "%s.tmp%d" % (cdir, os.getpid())
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        try:
            res = st.fn(job, tmp, settings) or {}
            problems = st.check_fn(job, res, tmp) if st.check_fn else []
            if problems:
                raise AFError("E_JOB", "%s stage: %s" % (st.name, "; ".join(problems)),
                              cause="the stage ran but its output failed its check", fix="af job %s   (log tail)" % job.id)
            res["hash"] = h
            C.write_json(os.path.join(tmp, "result.json"), res)
            shutil.rmtree(cdir, ignore_errors=True)
            os.replace(tmp, cdir)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        res["cached"] = False
    res["hash"] = h
    materialize(st, cdir, job.dir)
    return res
