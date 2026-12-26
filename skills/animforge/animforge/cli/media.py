"""af media commands: compare (the comparison video of a clip: reference | old | new, 4 angles, 1x and 0.25x)."""
from ..core.errors import AFError
from ..library import store


def _speeds(text):
    try:
        out = [float(x) for x in str(text).split(",") if x.strip()]
    except ValueError:
        out = []
    if not out or any(not 0 < v <= 8 for v in out):
        raise AFError("E_BAD_INPUT", "--speeds takes speeds between 0 and 8 separated by commas, not '%s'" % text,
                      fix="af compare <clip> --speeds 1,0.25")
    return out


def cmd_compare(a):
    from ..render import compare
    cid = store.resolve(a.clip)
    if a.beside or a.frames:
        return _beside(cid, a)
    rigs = None if a.rig in (None, "both") else [a.rig]
    speeds = _speeds(a.speeds)
    try:
        res = compare.make(cid, old=a.old, new=a.new, rigs=rigs, speeds=speeds, px=a.px)
    except (OSError, RuntimeError) as e:                 # ffmpeg died, the disk is full, a video is locked by a player...
        raise AFError("E_RENDER", "the comparison video failed: %s" % e, clip=cid,
                      cause="ffmpeg or the file system (is one of the videos open in a player?)",
                      fix="close any player showing Renders\\compare\\%s, then: af compare %s" % (cid.replace("/", "\\"), cid))
    cols = ["reference"] * res["reference"] + (["old v%d" % res["old"]] if res["old"] else []) + ["new v%d" % res["new"]]
    t = ["comparison videos for %s: %s, %s, %s (%.0f s, %d poses drawn by %d processes)" % (
        cid, " | ".join(cols), " + ".join(res["rigs"]), " + ".join("%gx" % s for s in res["speeds"]), res["render_seconds"],
        res["poses"], res["workers"])]
    if not res["reference"]:
        t.append("  no reference video is known for this clip: no reference panel")
    if not res["old"]:
        t.append("  one version only (or --old 0): no old panel")
    for v in res["videos"]:
        t.append("  %-4s %5sx  %4d frames  %dx%d  %s" % (v["rig"], "%g" % v["speed"], v["frames"], v["size"][0], v["size"][1], v["path"]))
    t.append("  still  %s   (one frame per rig: look at it first)" % res["still_path"])
    return dict(res, text=t, next=['start "" "%s"   (plays it; the other rig and speed are next to it)' % res["videos"][0]["path"],
                                   "af review %s" % cid])


def _beside(cid, a):
    """the reference video next to R6 and R15 through its own camera, one video per clip"""
    from ..render import beside
    try:
        fr = [float(x) for x in a.frames.split(",") if x.strip()] if a.frames else None
        res = beside.make(cid, rigs=None if a.rig in (None, "both") else [a.rig], version=a.new, frames=fr, workers=a.workers)
    except ValueError:
        raise AFError("E_BAD_INPUT", "--frames takes clip frames separated by commas, not '%s'" % a.frames, fix="af compare %s --beside --frames 0,5,12" % cid)
    except (OSError, RuntimeError) as e:
        raise AFError("E_RENDER", "the side-by-side video failed: %s" % e, clip=cid, fix="close any player showing it, then: af compare %s --beside" % cid)
    out = res.get("video") or res["picture"]
    t = ["%s next to its reference video: %s" % (cid, "%.1f s, normal speed first, then 0.25x" % res["seconds"] if "video" in res else "frames " + a.frames), "  " + out]
    return dict(res, text=t, next=["af review %s" % cid] if "video" in res else ["af compare %s --beside" % cid])


def register(sub):
    s = sub.add_parser("compare", help="comparison video: reference | old | new, 4 angles, 1x and 0.25x (one MP4 per rig and speed)")
    s.add_argument("clip")
    s.add_argument("--old", type=int, help="old version (default: v1, the imported original, when the clip has more versions; 0 = none)")
    s.add_argument("--new", type=int, help="new version (default: the current one)")
    s.add_argument("--rig", choices=["R6", "R15", "both"], default="both")
    s.add_argument("--speeds", default="1,0.25", help="comma separated (default 1,0.25; 0.25 shows every clip frame 4 times as long)")
    s.add_argument("--px", type=float, default=26.0, help="pixels per stud of the views (default 26: about 1360 px wide)")
    s.add_argument("--beside", action="store_true", help="one video: the reference | R6 | R15 through the reference's own camera (needs a match), then 0.25x")
    s.add_argument("--frames", help="with --beside: a picture of these clip frames instead of the video (0,5,12)")
    s.add_argument("--workers", type=int, default=2, help="processes that draw (--beside; default 2)")
    s.set_defaults(run=cmd_compare)
