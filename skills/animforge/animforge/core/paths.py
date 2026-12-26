"""Where everything lives. Every other module takes its paths from here, so a new chat never has to guess."""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))     # ...\AnimForge\AnimForge: the program
AF = os.path.abspath(os.environ.get("ANIMFORGE_HOME") or ROOT)                     # where clips, jobs, specs and renders are kept (the same folder, unless told)
KIT = AF                                                        # ...\the AnimForge folder
GAMES = os.path.dirname(KIT)                                                       # the folder above the kit

LIBRARY = os.path.join(AF, "Library")          # Library\<pack>\<clip>\ : manifest.json, versions\vNNN\, gates.json, review.json, sheets
JOBS = os.path.join(AF, "Jobs")                # Jobs\<job id>\ : job.json and every stage's output
CACHE = os.path.join(AF, "Cache")              # heavy stage outputs keyed by input hash
LOGS = os.path.join(AF, "Logs")                # one JSONL file per job / command run
RENDERS = os.path.join(AF, "Renders")          # comparison videos and proof renders
CATALOG = os.path.join(AF, "catalog.sqlite")   # the fast index (rebuilt from Library\ at any time: af reindex)
LUAU = os.path.join(ROOT, "luau")
PROPS = os.path.join(AF, "props")              # prop (weapon / tool) files used by the library, copied from the packs' Work folders

TOOLS = os.path.join(ROOT, "vendor")
BAKER = os.path.join(TOOLS, "baker")           # the shared checks: joint_check, rules_check, view4, bake, make_pack
TESTER = os.path.join(TOOLS, "anim_tester")
PACKS = os.path.join(KIT, "Packs")
WORK = os.path.join(KIT, "Work")
REVIEW = os.path.join(KIT, "Review")
REFERENCES = os.path.join(KIT, "References")
RULES_MD = os.path.join(ROOT, "docs", "RULES" + ".md")

BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
TEST_PLACE = os.path.join(KIT, "AnimForge_Test.rbxl")   # AnimForge's own Studio place (never AnimKit_Test.rbxl)

for d in (LIBRARY, JOBS, CACHE, LOGS, RENDERS, PROPS):
    os.makedirs(d, exist_ok=True)

if BAKER not in sys.path:
    sys.path.insert(0, BAKER)


def rel(path):
    """a path relative to AnimForge\\ (what manifests store), forward slashes"""
    p = os.path.relpath(os.path.abspath(path), AF)
    return p.replace("\\", "/")


def absp(path):
    """a manifest path (relative to AnimForge\\) back to an absolute one"""
    if os.path.isabs(path):
        return path
    return os.path.normpath(os.path.join(AF, path))


def clip_dir(clip_id):
    """'Example/SwordSlash' -> Library\\Example\\SwordSlash (a pack may be nested: 'Example/SwordSlash')"""
    return os.path.join(LIBRARY, *clip_id.replace("\\", "/").split("/"))


def ffmpeg():
    """the ffmpeg binary that imageio-ffmpeg ships (no system ffmpeg on this PC)"""
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()
