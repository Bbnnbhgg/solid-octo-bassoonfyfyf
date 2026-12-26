r"""af: the AnimForge command line, as a skill. It re-runs itself in this folder's .venv and keeps everything it makes in the project's folder AnimForge\.

    af status            where the folder is, what is in it
    af <command> -h      every command takes --json
    af example           the example, from the video to the finished clip (5 to 20 minutes)
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(HERE, ".venv", "Scripts", "python.exe")
MARK = ".animforge"


def stop(code, message, fix):
    sys.exit("ERROR %s: %s\n  next:         %s" % (code, message, fix))


def home():
    """the folder AnimForge\\ of the project we stand in: the nearest one above, else a new one right here"""
    if os.environ.get("ANIMFORGE_HOME"):
        return os.path.abspath(os.environ["ANIMFORGE_HOME"])
    cwd = os.getcwd()
    low = lambda p: os.path.normcase(os.path.realpath(p))
    if (low(cwd) + os.sep).startswith(low(HERE) + os.sep):
        stop("E_WRONG_FOLDER", "this is the skill's own folder", "cd to the owner's project folder and run the command there")
    d, user = cwd, low(os.path.expanduser("~"))
    while True:
        for c in (d, os.path.join(d, "AnimForge")):
            if os.path.exists(os.path.join(c, MARK)):
                return c
        up = os.path.dirname(d)
        if up == d or low(up) == user:                    # never one that lies loose in the user's own folder
            return os.path.join(cwd, "AnimForge")
        d = up


def new(h):
    """a new AnimForge\\ folder: its mark and the tools that a hand can hold"""
    if os.path.exists(os.path.join(h, MARK)):
        return
    import shutil
    os.makedirs(os.path.join(h, "props"), exist_ok=True)
    for f in os.listdir(os.path.join(HERE, "props")):
        if not os.path.exists(os.path.join(h, "props", f)):
            shutil.copyfile(os.path.join(HERE, "props", f), os.path.join(h, "props", f))
    with open(os.path.join(h, MARK), "w", encoding="utf8") as f:
        f.write("AnimForge keeps this project's clips, jobs and pictures here.\n")


if __name__ == "__main__":
    if not os.path.exists(VENV):
        stop("E_NOT_SET_UP", "AnimForge is not set up yet", "run setup.cmd in %s once" % HERE)
    if os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(VENV):
        sys.exit(subprocess.call([VENV, os.path.abspath(__file__)] + sys.argv[1:]))
    sys.path.insert(0, HERE)
    import unpack
    unpack.run()
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if len(sys.argv) > 1 and sys.argv[1] not in ("-h", "--help"):
        os.environ["ANIMFORGE_HOME"] = home()
        new(os.environ["ANIMFORGE_HOME"])
    else:                                                 # only the help: make no folder for it
        import tempfile
        os.environ["ANIMFORGE_HOME"] = os.path.join(tempfile.gettempdir(), "animforge_help")
    if sys.argv[1:2] == ["example"]:
        sys.exit(subprocess.call([VENV, os.path.join(HERE, "example", "run_example.py")]))
    from animforge.cli import main
    sys.exit(main())
