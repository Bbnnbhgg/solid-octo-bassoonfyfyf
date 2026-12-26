"""af mode [normal | light | auto]: how hard AnimForge may work this PC (core\\mode.py)"""
from ..core import mode as M


def cmd_mode(a):
    if a.set:
        M.save(a.set)
    n, gb = M.pc()
    on = "light" if M.light() else "normal"
    return {"mode": on, "chosen": M.chosen(), "threads": n, "gb": round(gb, 1), "next": ["af mode light   (or normal, auto)"],
            "text": ["mode: %s%s   (this PC: %d threads, %.0f GB)" % (on, " (picked by itself)" if M.chosen() == "auto" else "", n, gb),
                     "light: one process at a time, low priority, small previews, one reader and at most 7 key frames of a video"]}


def register(sub):
    s = sub.add_parser("mode", help="how hard it may work the PC: af mode light (weak PC, or to play while it runs) | normal | auto")
    s.add_argument("set", nargs="?", choices=M.MODES)
    s.set_defaults(run=cmd_mode)
