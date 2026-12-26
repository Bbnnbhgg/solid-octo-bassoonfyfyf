"""JSONL logs, one file per job or command run (Logs\\<name>.jsonl). Each line: {"t", "stage", "level", "msg", ...data}."""
import json
import os
import time

from . import paths


class Log:
    def __init__(self, name, echo=True, folder=None):
        self.path = os.path.join(folder or paths.LOGS, name + ".jsonl")
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.echo = echo
        self.t0 = time.time()

    def __call__(self, msg, stage="", level="info", **data):
        rec = {"t": round(time.time(), 3), "dt": round(time.time() - self.t0, 2), "stage": stage, "level": level, "msg": msg}
        rec.update(data)
        with open(self.path, "a", encoding="utf8") as f:
            f.write(json.dumps(rec, default=str) + "\n")
        if self.echo:
            print(("[%s] " % stage if stage else "") + msg, flush=True)

    def warn(self, msg, stage="", **data):
        self(msg, stage, "warn", **data)

    def error(self, msg, stage="", **data):
        self(msg, stage, "error", **data)


def quiet(name):
    return Log(name, echo=False)


def read(path, tail=200):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf8") as f:
        lines = f.readlines()[-tail:]
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out
