"""Draws the example's video (sword_slash.mp4) and writes down the corners of its figure (marks.json).

    ..\\.venv\\Scripts\\python.exe make_video.py          only needed if you want to change the example

There is no filmed character here: a small blocky figure does a sword slash that was posed below by hand, in front of a locked camera. So
the example belongs to nobody else, and because this script knows where every corner is, it can write the corners into marks.json. For your
own video, a person or an AI reads those corners off the zoomed pictures (README.md, "Your own video")."""
import json, math, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import numpy as np
from PIL import Image
from animforge.core import clip as C, paths
from animforge.keypose import animate
from animforge.match import cam as CAM, draw as DR, solve as S

PROP, SIZE, LENS = "props/Sword.json", (1280, 720), 900.0
SHIRT, SKIN, JEANS = (58, 104, 168), (238, 200, 158), (62, 66, 84)
LOOK = {"T": SHIRT, "RA": SKIN, "LA": SKIN, "RL": JEANS, "LL": JEANS, "H": SKIN}


def slash(deg, tilt=24.0, out=14.0):
    """the right arm and the blade in one swing plane: deg = 90 straight up, 0 straight ahead, -90 down. The blade stays a quarter turn
    behind the arm, so its edge always leads. tilt leans the plane to the right, out turns it away from the body"""
    t, k, o = math.radians(deg), math.radians(tilt), math.radians(out)
    fwd, up = np.array([math.sin(o), 0, math.cos(o)]), np.array([math.sin(k), math.cos(k), 0])
    ang = lambda v: [round(math.degrees(math.atan2(v[0], v[2])), 1), round(math.degrees(math.asin(v[1] / np.linalg.norm(v))), 1)]
    up = up - fwd * (up @ fwd); up /= np.linalg.norm(up)
    return {"dir": ang(math.cos(t) * fwd + math.sin(t) * up), "front": ang(-math.sin(t) * fwd + math.cos(t) * up), "space": "chest"}


def pose(hips, body, chest, head, sword, left, first=False, heel=0):
    feet = {"L": {"at": [-0.85, -0.2], "yaw": -2}, "R": {"at": [0.87, 0.2], "yaw": 0}} if first else {"L": {"lock": True}, "R": {"lock": True, "on": "toe", "pitch": -heel} if heel else {"lock": True}}
    return {"hips": hips, "body": body, "chest": chest, "head": head, "arms": {"R": sword, "L": dict(left, space="chest")}, "feet": feet, "free_root": "y"}


READY = pose([0, -0.1, 0], [6, 3, 0], [6, 2, 0], [-10, 0, 0], slash(-50, 8, 32), {"dir": [22, -58]}, True)
MOVE = {"id": "Example/Video", "name": "Video", "type": "combat", "fps": 30, "frames": 40, "loop": False, "priority": "Action", "rigs": ["R6"],
        "prop": PROP, "style": "realistic", "keys": [
            {"f": 0, "tags": ["key"], "pose": READY}, {"f": 5, "tags": ["key", "hold"], "like": "f:0"},
            {"f": 10, "tags": ["key"], "pose": pose([0, -0.11, 0.06], [8, -1, 0], [9, -2, 0], [-16, 2, 0], slash(40, 13, 29), {"dir": [14, -44]})},
            {"f": 14, "tags": ["key", "hold"], "pose": pose([0, -0.12, 0.12], [10, -5, 0], [11, -5, 0], [-19, 3, 0], slash(126, 16, 26), {"dir": [6, -26]})},
            {"f": 17, "tags": ["windup", "hold"], "like": "f:14"},
            {"f": 19, "tags": ["key"], "pose": pose([0, -0.22, 0], [0, 4, 0], [-2, 3, 0], [2, -3, 0], slash(80, 24, 34), {"dir": [60, -80]})},
            {"f": 21, "tags": ["hit"], "pose": pose([0, -0.24, -0.5], [-9, 10, 0], [-10, 6, 0], [17, -8, 0], slash(-34, 16, 36), {"dir": [165, -58]}, heel=4)},
            {"f": 24, "tags": ["key"], "pose": pose([0, -0.26, -0.58], [-11, 12, 0], [-12, 7, 0], [21, -8, 0], slash(-58, 2, 38), {"dir": [168, -48]}, heel=5)},
            {"f": 29, "tags": ["key"], "pose": pose([0, -0.24, -0.52], [-10, 10, 0], [-11, 6, 0], [19, -7, 0], slash(-60, 2, 40), {"dir": [165, -58]}, heel=5)},
            {"f": 40, "tags": ["key"], "like": "f:0", "pose": {"feet": {"L": {"lock": True}, "R": {"lock": True}}}}]}
BEATS = [(0, 5), (5, 17), (17, 21), (21, 29), (29, 40)]                        # as in beats.json
TILES = np.random.default_rng(5)


def camera():
    yaw, pitch = 200.0, 10.0
    return CAM.Cam(*(np.array([0.15, 0.35, 0.0]) - CAM.basis(yaw, pitch, 0.0)[0] * 11.0), yaw, pitch, 0.0, LENS, SIZE[0] / 2, SIZE[1] / 2)


def world(clip, tr, body, f):
    W = C.world(clip, "R6", f, tr)
    return {q: (np.asarray(W[n])[:3, 3], np.asarray(W[n])[:3, :3]) for q, n in body.short.items() if n in W}


def studio(c):
    """the empty room: a tiled floor and coloured walls (their straight lines and corners are what the camera solve needs)"""
    X, Y = np.meshgrid(np.arange(SIZE[0]) + .5, np.arange(SIZE[1]) + .5)
    D = c.rays(X, Y).reshape(-1, 3); D = np.where(np.abs(D) < 1e-9, 1e-9, D)
    best, col = np.full(len(D), np.inf), np.zeros((len(D), 3))
    base = {1: (126, 140, 128), 0: (150, 164, 184), 2: (172, 178, 190)}
    for i, (ax, at) in enumerate(((1, -3.0), (1, 15.0), (0, -16.0), (0, 16.0), (2, -16.0), (2, 16.0))):
        t = (at - c.p[ax]) / D[:, ax]; P = c.p + t[:, None] * D
        u, v = (P[:, a] for a in range(3) if a != ax)
        tone = TILES.integers(-26, 27, (16, 16, 1)) + TILES.integers(-8, 9, (16, 16, 3)) + np.array(base[ax])
        cell = tone[np.floor(u / 2).astype(int) % 16, np.floor(v / 2).astype(int) % 16]
        near = (t > 0) & (t < best)
        best, col = np.where(near, t, best), np.where(near[:, None], cell, col)
    return col.reshape(SIZE[1], SIZE[0], 3)


def corners(c, body, W, seed):
    """the corners a person could read off this frame: visible ones, to whole pixels, each a little off like a real reading"""
    rng, out = np.random.default_rng(seed), {}
    for q, (p, r) in W.items():
        if q == "P":
            continue
        for s in S.CORNERS:
            X = p + r @ (s * body.half[q]); px, d = c.proj(X[None])[0], X - c.p
            free = all(not S.hit(c.p, d[None], o, t, body.half[z])[0][0] < 1 - 3e-3 for z, (o, t) in W.items())
            if free and 5 < px[0] < SIZE[0] - 5 and 5 < px[1] < SIZE[1] - 5:
                name = "".join(l for l, (ax, g) in zip("RLUDFB", ((0, 1), (0, -1), (1, 1), (1, -1), (2, -1), (2, 1))) if s[ax] == g)
                out["%s:%s" % (q, name)] = [int(round(v + e)) for v, e in zip(px, rng.normal(0, .35, 2))]
    return out


def main():
    clip = animate.build(MOVE, log=lambda *a: None); clip = clip[0] if isinstance(clip, tuple) else clip
    tr, body, c = C.Track(clip, "R6"), S.Body("R6", PROP), camera()
    DR.COL.update(LOOK)
    room, d = studio(c), os.path.join(paths.CACHE, "example_frames")
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    for k in range(int(MOVE["frames"]) + 1):
        im = room.copy(); r = DR.render(c, body, world(clip, tr, body, k), (0, 0, *SIZE), 1); m = r["own"] >= 0
        im[m] = r["img"][m]; im[DR.edges(r["ids"]) & m] = 24
        Image.fromarray(im.clip(0, 255).astype(np.uint8)).save(os.path.join(d, "%02d.png" % k))
    subprocess.run([paths.ffmpeg(), "-v", "error", "-y", "-framerate", "30", "-i", os.path.join(d, "%02d.png"), "-c:v", "libx264", "-crf", "14",
                    "-pix_fmt", "yuv420p", os.path.join(HERE, "sword_slash.mp4")], check=True, timeout=300)
    from animforge.match import run as R
    ks = R.key_frames({"reference": {"fps": 30}, "beats": [{"name": str(i), "frames": list(b)} for i, b in enumerate(BEATS)]})
    fr = {str(k): {"marks": corners(c, body, world(clip, tr, body, k), 100 + k)} for k in ks}
    fr["0"]["camera"] = [c.yaw, c.pitch, c.roll]
    json.dump({"front": 0, "f": LENS, "frames": fr}, open(os.path.join(HERE, "marks.json"), "w"), indent=1)
    print("sword_slash.mp4: %d frames; marks.json: key frames %s, %s corners" % (MOVE["frames"] + 1, list(ks), [len(v["marks"]) for v in fr.values()]))
    return clip


if __name__ == "__main__":
    main()
