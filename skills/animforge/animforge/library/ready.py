"""The finished pictures and check results of a finished move: ready\\<Starter>.zip holds sheet.png and preview.mp4 with the move's effects (another speed has the same poses:
the same pictures, the video played at another rate) and, for each ready speed ("1", "0.8", "1.3"), gates.json and info.json. `af quick` copies them and only builds the Roblox
files: seconds, on any PC. A zip that belongs to another version of its starter is not used (`stamp`)."""
import hashlib
import json
import os
import subprocess
import zipfile

from ..core import paths

DIR = os.path.join(paths.ROOT, "ready")
SPEEDS = (1.0, 0.8, 1.3)                       # as made, "quick", "slow" (cli\quick.py)
PICTURES = ("sheet.png", "preview.mp4")
FILES = ("gates.json", "info.json")


def stamp(starter):
    """what the finished files were made from"""
    return hashlib.sha1(json.dumps(starter["clip"], sort_keys=True).encode()).hexdigest()[:16]


def get(starter, length):
    """{file: bytes} for this starter: its pictures, and at a ready speed the other files too; or None"""
    p = os.path.join(DIR, starter["name"] + ".zip")
    if not os.path.isfile(p):
        return None
    k = "%g/" % round(length, 3)
    try:
        with zipfile.ZipFile(p) as z:
            if z.comment.decode() != stamp(starter):
                return None
            out = {f: z.read(f) for f in PICTURES}
            if k + "info.json" in z.namelist():
                out.update({f: z.read(k + f) for f in FILES})
            return out
    except (OSError, zipfile.BadZipFile, KeyError):
        return None


def put(starter, pictures, sets):
    """the pictures and {length: {file: bytes}} -> the starter's zip"""
    os.makedirs(DIR, exist_ok=True)
    p = os.path.join(DIR, starter["name"] + ".zip")
    with zipfile.ZipFile(p + ".part", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in PICTURES:
            z.writestr(f, pictures[f])
        for k, files in sets.items():
            for f in FILES:
                z.writestr("%g/%s" % (k, f), files[f])
        z.comment = stamp(starter).encode()
    os.replace(p + ".part", p)
    return p


def pictures(files, folder, length):
    """sheet.png and preview.mp4 into a clip's folder, the video `length` times as long (only its clock changes)"""
    os.makedirs(folder, exist_ok=True)
    for f in PICTURES:
        with open(os.path.join(folder, f), "wb") as h:
            h.write(files[f])
    if abs(length - 1) > 0.001:
        v = os.path.join(folder, "preview.mp4")
        subprocess.run([paths.ffmpeg(), "-v", "error", "-y", "-itsscale", "%.5f" % length, "-i", v, "-c", "copy", "-movflags", "+faststart", v + ".part.mp4"], check=True, timeout=60)
        os.replace(v + ".part.mp4", v)
