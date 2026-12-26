"""The last step of setup.cmd: do the packages load, and is Rojo there."""
import importlib, shutil, sys

bad = []
for m in ("numpy", "scipy", "cv2", "PIL", "imageio_ffmpeg", "zstandard"):
    try:
        importlib.import_module(m)
    except Exception as e:  # noqa: BLE001
        bad.append("%s: %s" % (m, e))
if bad:
    print("These packages do not load:\n  " + "\n  ".join(bad))
    sys.exit(1)
print("\nAnimForge is ready.")
print("Rojo: found" if shutil.which("rojo") else "Rojo: not found. That is fine: the animations come out as .rbxmx files, which Studio opens. Only the test place needs it:\n      winget install Rojo.Rojo")
print("next: open Claude Code in your project and say: make an animation from this video   (or: show me the AnimForge example)")
