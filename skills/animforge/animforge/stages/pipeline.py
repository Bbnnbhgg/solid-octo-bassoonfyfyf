"""Jobs: Jobs\\<id>\\job.json (the fields the web UI writes: web\\jobs.py create_job), one JSONL log per job (Jobs\\<id>\\log.jsonl,
what the web's job view tails), the stages run in order with their state in job.json, and report.json at the end.

job.json written here (on top of the web's fields):
    status / state   queued | running | done | failed | waiting_beats, waiting_match (paused: a stage answered "wait")   stage   the stage running now
    waiting          while paused: {"status", "code": "E_BEATS_PENDING" | "E_MATCH_PENDING", "message", "file", "next"}; the later stages are "waiting"
    stages           {name: {"state", "status", "seconds", "cached", "log", "error", "summary"}}
    clip, version    the Library clip the build made          report  "report.json"       next   the commands to run next
    target           {"clip": "<pack>/<name>"} asked for by `af run --pack/--name` or `--clip` (web jobs: Jobs/<name>)
"""
import ctypes
import glob
import hashlib
import os
import re
import sys
import time
import traceback

from ..core import clip as C, jlog, paths
from ..core.errors import AFError
from . import PLANS, load_all, run as run_stage

ID = re.compile(r"^\w[\w.-]{0,79}$")


def alive(pid):
    """is process `pid` running? (never os.kill: on Windows that terminates the process)"""
    if not pid or pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, int(pid))            # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    code = ctypes.c_ulong()
    ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
    k32.CloseHandle(h)
    return bool(ok) and code.value == 259                    # STILL_ACTIVE


class FileLock:
    """a lock file holding the owner's pid; a dead owner's (or a too old) lock is taken over"""
    def __init__(self, path, what, wait=0.0, stale=3600.0, log=None):
        self.path, self.what, self.wait, self.stale, self.log = path, what, wait, stale, log

    def __enter__(self):
        t0, said = time.time(), False
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    pid = int(open(self.path).read().strip() or 0)
                    age = time.time() - os.path.getmtime(self.path)
                except (OSError, ValueError):
                    pid, age = 0, 0.0
                if pid == os.getpid() or not alive(pid) or age > self.stale:
                    try:
                        os.remove(self.path)
                    except OSError:
                        time.sleep(0.2)
                    continue
                if time.time() - t0 >= self.wait:
                    raise AFError("E_JOB", "%s is busy (pid %d holds %s)" % (self.what, pid, paths.rel(self.path)),
                                  cause="another af run is using it", fix="wait for it, or af jobs   (to see what runs)")
                if self.log and not said:
                    self.log("waiting for %s (pid %d)" % (self.what, pid))
                    said = True
                time.sleep(1.0)

    def __exit__(self, *exc):
        try:
            os.remove(self.path)
        except OSError:
            pass


class Job:
    def __init__(self, jid, echo=True):
        if not ID.match(jid or "") or jid.startswith("_"):
            raise AFError("E_BAD_INPUT", "bad job id '%s'" % jid, fix="af jobs   (lists every job id)")
        self.id, self.dir = jid, os.path.join(paths.JOBS, jid)
        self.path = os.path.join(self.dir, "job.json")
        self.data = C.read_json(self.path)
        if self.data is None:
            raise AFError("E_NO_SOURCE", "no job '%s' (no %s)" % (jid, paths.rel(self.path)), fix="af jobs")
        self.log_path = os.path.join(self.dir, "log.jsonl")
        self._log = jlog.Log("log", echo=False, folder=self.dir)
        self.echo, self.results = echo, {}

    def log(self, msg, stage="", level="info", **data):
        self._log(msg, stage, level, **data)
        if self.echo:
            print(("[%s] " % stage if stage else "") + msg, file=sys.stderr, flush=True)

    def save(self):
        C.write_json(self.path, self.data)

    @property
    def inp(self):
        return self.data.get("input") or {}

    def kind(self):
        return "video" if self.inp.get("video") else "text" if self.inp.get("text") else None

    def video(self):
        v = self.inp.get("video")
        if not v:
            return None
        for cand in (v, os.path.join(paths.KIT, v), os.path.join(paths.AF, v)):
            if os.path.isfile(cand):
                return os.path.abspath(cand)
        raise AFError("E_NO_SOURCE", "the job's video is missing: %s" % v, fix="af run <video> ...   (a new job with the video)")

    def target(self):
        t = (self.data.get("target") or {}).get("clip")
        if t:
            return t
        base = self.data.get("name") or os.path.splitext(os.path.basename(self.inp.get("video") or ""))[0] or self.inp.get("text") or self.id
        name = re.sub(r"\W+", "_", str(base)).strip("_")[:40] or "Job"
        return "Jobs/%s%s" % (name[0].upper() + name[1:], "" if self.data.get("name") else "_" + str(self.data.get("type") or "combat"))

    def value(self, name):
        """what the stage cache keys are made of"""
        if name == "video":
            v = self.video()
            st = os.stat(v)
            h = hashlib.sha1(str(st.st_size).encode())
            with open(v, "rb") as f:
                h.update(f.read(1 << 20))
                f.seek(max(0, st.st_size - (1 << 20)))
                h.update(f.read(1 << 20))
            return {"name": os.path.basename(v), "size": st.st_size, "sha": h.hexdigest()[:16]}
        if name == "trim":
            return self.inp.get("trim")
        if name == "click":
            i = self.inp
            return [i.get("track_point"), i.get("track_frame"), i.get("track_time")] if i.get("track_point") else None
        if name == "text":
            return self.inp.get("text")
        if name == "target":
            return self.target()
        if name in self.results:
            return self.results[name].get("hash")
        return self.data.get(name)

    def plan(self):
        k = self.kind()
        if k is None:
            raise AFError("E_BAD_INPUT", "job %s has no video and no text" % self.id, fix='af run <video>   or   af run --text "a quick slash"')
        return list(PLANS[k])

    def set_stage(self, name, state, **kw):
        s = self.data.setdefault("stages", {}).setdefault(name, {})
        s.update(state=state, status=state, log=paths.rel(self.log_path), **kw)
        if state == "running":
            self.data["stage"] = name
        self.save()


def run_job(jid, echo=True):
    """run every stage of a job in order; job.json shows the progress; raises the first stage error after report.json is written.
    A stage whose result has "wait" (the beats stage until the owner's beats ok) pauses the job: it is not an error, the later stages
    wait, report.json is written and `af run --job <id>` continues later (the cached stages are quick)"""
    reg = load_all()
    job = Job(jid, echo)
    if job.data.get("batch"):
        from . import batch
        return batch.run(job, echo)
    plan = job.plan()
    with FileLock(os.path.join(job.dir, "run.lock"), "job %s" % jid):
        job.data.update(status="running", state="running", stage=None, started=C.now(), finished=None, error=None)
        job.data.pop("waiting", None)
        job.data["stages"] = {n: {"state": "queued", "status": "queued"} for n in plan}
        job.save()
        job.log("af run --job %s: %s (%s)" % (jid, " -> ".join(plan), job.kind()), "job")
        err = wait = None
        for name in plan:
            if name == "report":
                continue
            if err is not None:
                job.set_stage(name, "skipped", error="an earlier stage failed")
                continue
            if wait is not None:
                job.set_stage(name, "waiting", summary="waits: %s" % wait["message"])
                continue
            if name == "build" and job.data.get("spec_only"):
                job.set_stage(name, "skipped", summary="only the spec was asked for (--spec-only)")
                continue
            job.set_stage(name, "running")
            job.log("running", name)
            t0 = time.time()
            try:
                res = run_stage(reg[name], job)
            except AFError as e:
                err = e
            except Exception as e:  # noqa: BLE001  (a bug: logged with its trace, the job fails cleanly)
                job.log("bug: %s" % e, name, "error", trace=traceback.format_exc())
                err = AFError("E_BUG", "%s stage: %s: %s" % (name, type(e).__name__, e), cause="a bug in AnimForge (trace in the job log)",
                              fix="af job %s   (then fix the file in the trace)" % jid)
            secs = round(time.time() - t0, 2)
            if err is not None:
                job.log("failed: %s %s" % (err.code, err.message), name, "error", fix=err.fix)
                job.set_stage(name, "failed", seconds=secs, error="%s: %s" % (err.code, err.message), fix=err.fix)
                continue
            job.results[name] = res
            if res.get("wait"):
                wait = res["wait"]
                job.log("waiting: %s" % wait["message"], name, "warn", next=wait.get("next"))
                job.set_stage(name, "waiting", seconds=secs, summary=res.get("summary"))
                continue
            job.log("done in %.1f s%s%s" % (secs, " (cached)" if res.get("cached") else "",
                                           (": " + res["summary"]) if res.get("summary") else ""), name, seconds=secs)
            job.set_stage(name, "done", seconds=secs, cached=bool(res.get("cached")), summary=res.get("summary"))
        status = "failed" if err else wait["status"] if wait else "done"
        job.data.update(status=status, state=status)
        if err:
            job.data["error"] = err.to_dict()
        elif wait:
            job.data["waiting"] = wait
        job.set_stage("report", "running")
        t0 = time.time()
        try:
            res = run_stage(reg["report"], job)
            job.results["report"] = res
            job.set_stage("report", "done", seconds=round(time.time() - t0, 2))
        except Exception as e:  # noqa: BLE001
            job.log("report failed: %s" % e, "report", "error", trace=traceback.format_exc())
            job.set_stage("report", "failed", seconds=round(time.time() - t0, 2), error=str(e))
        job.data.update(stage=None, finished=C.now())
        job.save()
        job.log("job %s: %s" % (jid, job.data["status"]), "job")
    if err:
        err.data = dict(err.data or {}, job=jid)
        if not err.fix or err.code == "E_JOB":
            err.fix = "af job %s   (stage states + log tail)" % jid
        raise err
    return job


def recent(n=50):
    out = []
    for p in sorted(glob.glob(os.path.join(paths.JOBS, "*", "job.json")), key=os.path.getmtime, reverse=True)[:n]:
        d = C.read_json(p, {}) or {}
        inp = d.get("input") or {}
        out.append({"id": d.get("id") or os.path.basename(os.path.dirname(p)), "created": d.get("created"),
                    "status": d.get("status") or d.get("state") or "-", "stage": d.get("stage") or "", "type": d.get("type"),
                    "rigs": d.get("rigs"), "clip": d.get("clip") or d.get("clips") or "",
                    "input": os.path.basename(inp.get("video") or "") or (inp.get("text") or "")[:40] or os.path.basename(inp.get("folder") or "")})
    return out
