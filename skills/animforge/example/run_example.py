"""The example, from the video to the finished clip: every command you would type yourself, one after the other (5 to 20 minutes; the first build takes longest).

    af example

Where it says "YOUR OK", this script says yes for you, because the example is known to be right. In your own work you look first."""
import json, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
AF = os.environ.get("ANIMFORGE_HOME") or sys.exit("run it as: af example")
CLIP = "Example/SwordSlash"


def af(why, *args, ok=(0,)):
    print("\n" + "=" * 100 + "\n" + why + "\n> af " + " ".join('"%s"' % a if " " in a else a for a in args) + "\n", flush=True)
    t = time.time()
    r = subprocess.run([sys.executable, os.path.join(ROOT, "af.py"), *args], cwd=AF)
    if r.returncode not in ok:
        sys.exit("\nstopped: that command failed (its last lines say why and what to do)")
    print("(%.0f s)" % (time.time() - t), flush=True)


def job():
    """the newest job of this clip"""
    for d in sorted(os.listdir(os.path.join(AF, "Jobs")), reverse=True):
        p = os.path.join(AF, "Jobs", d, "job.json")
        if os.path.exists(p) and (json.load(open(p, encoding="utf8")).get("target") or {}).get("clip") == CLIP:
            return d
    sys.exit("no job found")


def main():
    for f in ("example/sword_slash.mp4", "example/beats.json", "example/marks.json", "specs/Example/SwordSlash.json", "specs/Example/FrontKick.json"):
        p = os.path.join(AF, *f.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True)
        if not os.path.exists(p):
            shutil.copyfile(os.path.join(ROOT, *f.split("/")), p)
    if os.path.exists(os.path.join(AF, "Library", *CLIP.split("/"), "match.json")):
        sys.exit("The example has run already: look at Library\\Example\\SwordSlash. To run it again, delete that folder first.")
    af("1. The video goes in. AnimForge cuts it into frames, follows the figure and finds the wind-up and the hit.",
       "run", "example/sword_slash.mp4", "--type", "combat", "--prop", "Sword", "--pack", "Example", "--name", "SwordSlash")
    j = job()
    af("2. The beats: what each part of the move does, written by the person or the AI who watched the video.", "beats", j, "--file", "example/beats.json", "--by", "example")
    af("   YOUR OK: the beats describe the video.", "beats", j, "--approve", "--by", "example")
    af("3. The key frames of these beats are picked.", "run", "--job", j)
    af("4. The corners of the figure's boxes, read off the zoomed pictures (af match %s --crop 21).\n   Here the script that drew the video wrote them down." % CLIP,
       "match", CLIP, "--marks", "example/marks.json", "--by", "example")
    af("   Camera, body, head, arms and legs are worked out from the corners.", "match", CLIP, "--solve")
    af("   The sheet: video | overlay | figure for every key frame.", "match", CLIP, "--sheet")
    af("   YOUR OK: every arm and leg points the way it does in the video.", "match", CLIP, "--approve", "--by", "example")
    af("5. The first build: a clip for R6 and R15 with exactly the matched poses (the longest step). Some checks still say FAIL here.\n   That is normal: this is the raw version, and step 6 cleans it up.", "run", "--job", j)
    af("6. The clean-up. The matched poses were copied into specs\\Example\\SwordSlash.json, the feet planted, R15 given elbows and knees.",
       "key", "specs/Example/SwordSlash.json")
    af("7. The checks of the finished clip.", "gates", CLIP)
    af("   The video next to the finished clip.", "compare", CLIP, "--beside")
    af("8. The files for Roblox.", "bundle", CLIP, "--suggest-sounds", "--suggest-vfx")
    print("""
======== done ========
LOOK at these, numbers are never enough (in %s):
  Renders\\match\\Example_SwordSlash\\match_sheet.jpg     video | overlay | figure
  Library\\Example\\SwordSlash\\sheet.png                 the clip from 4 sides
  Renders\\beside\\Example\\SwordSlash\\                   the video next to R6 and R15, full speed and slow
  Out\\SwordSlash.rbxm                                  one file for Roblox Studio, with effects and sounds (README.md, "Into Roblox")""" % AF)


if __name__ == "__main__":
    main()
