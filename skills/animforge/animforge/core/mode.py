"""How hard AnimForge may work a PC: af mode normal | light | auto (kept in mode.json, beside the Library; the environment's ANIMFORGE_MODE wins).

    normal   up to 8 processes side by side, sharp previews
    light    one process at a time, below everything else in priority, small previews, fewer key frames of a video: for a weak PC, or to work on while it runs
    auto     light on 4 threads or fewer or under 8 GB of memory, else normal (the default)
"""
import ctypes
import json
import os

from . import paths

FILE = os.path.join(paths.AF, "mode.json")
MODES = ("normal", "light", "auto")


def pc():
    """(threads, GB of memory)"""
    gb = 16.0
    try:
        class M(ctypes.Structure):
            _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in ("total", "free", "pt", "pf", "vt", "vf", "x")]
        m = M(n=ctypes.sizeof(M))
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            gb = m.total / 2 ** 30
    except (AttributeError, OSError):
        pass
    return os.cpu_count() or 4, gb


def chosen():
    v = os.environ.get("ANIMFORGE_MODE")
    if v not in MODES:
        try:
            with open(FILE, encoding="utf8") as f:
                v = json.load(f).get("mode")
        except (OSError, ValueError):
            v = None
    return v if v in MODES else "auto"


def light():
    v = chosen()
    if v != "auto":
        return v == "light"
    n, gb = pc()
    return n <= 4 or gb < 7.5


def save(v):
    with open(FILE, "w", encoding="utf8") as f:
        json.dump({"mode": v}, f)


def workers(most=8):
    """how many processes may work side by side"""
    return 1 if light() else max(1, min(most, (os.cpu_count() or 4) - 2))


def start():
    """light: this process and all it starts step back for everything else on the PC, one thread each"""
    if not light():
        return
    for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[k] = "1"
    try:
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)          # below normal; child processes inherit it
    except (AttributeError, OSError):
        pass
