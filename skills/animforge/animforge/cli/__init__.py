"""af: one command line for everything. Every command takes --json (one JSON object on stdout), is safe to re-run, and on failure
prints a teaching error ending with the exact next command.

Commands live in small modules (lib, check, make, ship); each has register(sub) adding its parsers with a `run(args) -> dict`.
A command returns {"ok": bool, ..., "text": [lines for people], "next": [commands]}; "text" is dropped from --json output.
"""
import argparse
import json
import re
import sys
import time
import traceback

from ..core import jlog, mode as MODE
from ..core.errors import AFError

MODULES = ("lib", "quick", "copy", "mode", "check", "make", "jobs", "ship", "edit", "web", "studio", "media", "beats", "match")


def _parser():
    p = argparse.ArgumentParser(prog="af", description="AnimForge: video or text in -> clean, game-ready R6/R15 animation out. "
                                "Every command takes --json. Start with: af status")
    sub = p.add_subparsers(dest="cmd", metavar="<command>")
    for name in MODULES:
        try:
            mod = __import__("animforge.cli." + name, fromlist=["register"])
        except ImportError as e:              # a module not written yet must not break the others
            if "animforge.cli." + name not in str(e):
                raise
            continue
        mod.register(sub)
    for sp in sub.choices.values():
        sp.add_argument("--json", action="store_true", help="print one JSON object (for agents)")
    return p


def typed(t):
    """paths with /, so that a command can be pasted into Bash and PowerShell"""
    return re.sub(r"(?<=[\w>.:])\\(?=[\w<*.])", "/", t)


def emit(res, as_json):
    if as_json:
        out = {k: v for k, v in res.items() if k != "text"}
        print(json.dumps(out, indent=1, default=str))
        return
    for line in res.get("text", []):
        print(typed(line))
    nxt = res.get("next")
    if nxt:
        print(typed("next: " + ("\n      ".join(nxt) if isinstance(nxt, list) else nxt)))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    p = _parser()
    if not argv:
        p.print_help()
        return 0
    args = p.parse_args(argv)
    MODE.start()
    as_json = getattr(args, "json", False)
    log = jlog.quiet("cli")
    t0 = time.time()
    try:
        res = args.run(args)
        res.setdefault("ok", True)
        res["seconds"] = round(time.time() - t0, 2)
        log("af " + " ".join(argv), stage="cli", ok=res["ok"], seconds=res["seconds"])
        emit(res, as_json)
        return 0 if res["ok"] else 2
    except AFError as e:
        log("af " + " ".join(argv), stage="cli", level="error", code=e.code, msg2=e.message)
        if as_json:
            print(json.dumps(e.to_dict(), indent=1, default=str))
        else:
            print(typed(e.text()), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    except Exception as e:  # noqa: BLE001  (an unexpected bug: say where, never a silent failure)
        tb = traceback.format_exc()
        log("af " + " ".join(argv), stage="cli", level="error", code="E_BUG", trace=tb)
        err = AFError("E_BUG", "%s: %s" % (type(e).__name__, e), cause="a bug in AnimForge (trace in Logs\\cli.jsonl)",
                      fix="af logs cli   (then fix the file named in the last trace line)")
        if as_json:
            print(json.dumps(dict(err.to_dict(), trace=tb.splitlines()[-6:]), indent=1))
        else:
            print(tb, file=sys.stderr)
            print(err.text(), file=sys.stderr)
        return 1


def table(rows, cols, widths=None):
    """rows of dicts -> aligned text lines"""
    widths = widths or [max(len(str(c)), *(len(str(r.get(c, ""))) for r in rows)) if rows else len(c) for c in cols]
    head = "  ".join(str(c).ljust(w) for c, w in zip(cols, widths))
    out = [head, "  ".join("-" * w for w in widths)]
    for r in rows:
        out.append("  ".join(str(r.get(c, "")).ljust(w)[:max(w, 1) + 40] for c, w in zip(cols, widths)))
    return out
