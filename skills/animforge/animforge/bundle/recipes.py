"""The effects library: every layered effect as data, one source for the game (luau\\AnimForge\\Recipes.luau, written from here) and for the preview
video (render\\effects.py), so the video shows what Roblox plays.

    python -m animforge.bundle.recipes          write luau\\AnimForge\\Recipes.luau again after a change here (a check compares the two)

An effect is a stack of layers that start one after the other, live differently long and never use more than the theme's three colours (only "core" is
nearly white): a short bright flash, the main shape, thin details, then slow dust and embers. Sizes are studs at strength 1.

particle layer   tex (glow, star, ring, wave, smoke, fire, square), n (how many), life [min, max], size [[time 0..1, studs], ...], fade [[time, transparency], ...],
                 col [role, ...] over its life (core, hot = between core and main, main, mid = between main and deep, deep, smoke, ground or [r, g, b]), speed [min, max], spread degrees round the effect's up axis,
                 drag, acc [x, y, z], rot [min, max], spin [min, max], face (camera | along: its long side follows its flight | flat: lies across its flight),
                 squash (long and thin above 0), add (1 = light, 0 = solid), lit (1 = the game's lights fall on it), bright, z (studs toward the camera),
                 prio (1 always, 2 medium and high quality, 3 high only), per (what flies off a streak: how many for a stud), delay s, dur s (a stream this long instead of one burst), ring studs (starts on a
                 circle this wide and flies outward), needs / unless "<picture>" (only with / without the owner's own picture of that name)
light layer      {"light": brightness, "range": studs, "dur": s}
chunks layer     {"chunks": n, "size": [min, max], "speed": [min, max], "up": 0..1, "life": s}: small solid blocks in the ground's colour that fly and fall
crater layer     {"crater": n, "radius": studs, "size": [min, max], "hold": s}: blocks of the ground that pop up in a circle and sink again
"""
import os

THEMES = {                                       # core (hot middle), main (the colour you see), deep (its dark end); mid: the body of a streak, else between main and deep
    "white": {"core": [255, 255, 255], "main": [222, 240, 255], "mid": [104, 142, 200], "deep": [150, 190, 235], "smoke": [236, 240, 246]},
    "blue": {"core": [235, 250, 255], "main": [70, 170, 255], "deep": [25, 70, 235], "smoke": [175, 205, 240]},
    "red": {"core": [255, 240, 235], "main": [255, 62, 62], "deep": [170, 10, 35], "smoke": [235, 190, 190]},
    "fire": {"core": [255, 236, 170], "main": [255, 112, 18], "deep": [235, 40, 5], "smoke": [120, 100, 95]},
    "gold": {"core": [255, 252, 225], "main": [255, 205, 60], "deep": [240, 130, 15], "smoke": [245, 230, 195]},
    "green": {"core": [240, 255, 235], "main": [90, 240, 95], "deep": [15, 155, 75], "smoke": [200, 235, 200]},
    "purple": {"core": [250, 238, 255], "main": [178, 85, 255], "deep": [92, 25, 215], "smoke": [205, 185, 235]},
    "pink": {"core": [255, 242, 250], "main": [255, 110, 200], "deep": [225, 35, 140], "smoke": [250, 210, 232]},
    "ice": {"core": [250, 255, 255], "main": [150, 232, 255], "mid": [66, 168, 236], "deep": [60, 150, 235], "smoke": [225, 245, 252]},
    "lightning": {"core": [255, 255, 235], "main": [255, 236, 90], "deep": [90, 130, 255], "smoke": [225, 228, 245]},
    "dark": {"core": [225, 185, 255], "main": [120, 35, 200], "deep": [28, 6, 48], "smoke": [52, 34, 70]},
}
ELEMENTS = ("fire", "ice", "lightning", "dark")                    # these also leave something of their own on the weapon and on the hit
WORDS = {                                                          # what people write -> the theme
    "white": "white", "silver": "white", "blue": "blue", "water": "blue", "red": "red", "blood": "red", "crimson": "red", "fire": "fire", "flame": "fire", "flaming": "fire",
    "burning": "fire", "orange": "fire", "lava": "fire", "gold": "gold", "golden": "gold", "yellow": "gold", "holy": "gold", "light": None, "green": "green", "poison": "green",
    "toxic": "green", "nature": "green", "purple": "purple", "violet": "purple", "magic": "purple", "pink": "pink", "sakura": "pink", "ice": "ice", "icy": "ice", "frost": "ice",
    "frozen": "ice", "cyan": "ice", "lightning": "lightning", "electric": "lightning", "thunder": "lightning", "dark": "dark", "shadow": "dark", "black": "dark", "void": "dark",
}

OUT = [[0, 0], [0.55, 0.15], [1, 1]]                               # stays, then goes
FADE = [[0, 0], [1, 1]]


def _p(name, tex, n, life, size, **k):
    return dict({"name": name, "tex": tex, "n": n, "life": life, "size": size, "fade": OUT, "col": ["core", "main"]}, **k)


def _sparks(n, speed, life=(.16, .38), size=.5, spread=180, prio=2, **k):
    return _p("Sparks", "glow", n, list(life), [[0, size], [.6, size * .7], [1, 0]], speed=list(speed), spread=spread, drag=5, acc=[0, -26, 0], face="along", squash=2.4,
              col=["core", "core", "main"], fade=[[0, 0], [.7, 0], [1, 1]], add=.8, bright=2, z=.6, prio=prio, **k)


def _embers(n, prio=3, **k):
    return _p("Embers", "glow", n, [.45, .95], [[0, .26], [.5, .18], [1, 0]], speed=[4, 13], spread=180, drag=2.5, acc=[0, 3, 0], fade=[[0, 0], [.75, .1], [1, 1]], add=1, bright=2.5,
              z=.4, prio=prio, **dict({"delay": .03}, **k))


def _light(b, r, d=.12):
    return {"name": "Light", "light": round(b * .55, 2), "range": r, "dur": d, "prio": 1}


def _dust(n, ring, speed, size, life=(.45, .85), prio=1, **k):
    return _p("Dust", "smoke", n, list(life), [[0, size * .45], [.35, size], [1, size * 1.35]], speed=list(speed), ring=ring, drag=4.5, acc=[0, 1.6, 0], rot=[0, 360], spin=[-50, 50],
              fade=[[0, .2], [.35, .35], [1, 1]], col=["ground"], add=0, lit=1, bright=1, prio=prio, **k)


EFFECTS = {
    # ---- hits. The up axis is the way the strike goes
    "SlashHit": [
        _p("Flash", "glow", 1, [.09, .09], [[0, .9], [.35, 1.9], [1, 1]], col=["core"], fade=[[0, .1], [1, 1]], bright=1.3, z=1.4, prio=1),
        _p("Cut", "glow", 1, [.17, .17], [[0, .7], [.25, 2.1], [1, 1.5]], squash=2.9, face="along", speed=[.1, .1], spread=0, fade=[[0, 0], [.4, 0], [1, 1]], bright=2, z=1.7, prio=1),
        _p("Star", "star", 1, [.2, .2], [[0, .6], [.25, 2.8], [1, .9]], rot=[0, 45], col=["core", "main"], bright=1.5, z=1.6, prio=1, delay=.012, unless="impact"),
        _p("Burst", "impact", 1, [.45, .45], [[0, 7], [1, 7]], col=["main"], fade=[[0, 0], [1, 0]], bright=2.5, z=1.6, prio=1, needs="impact"),
        _p("Ring", "ring", 1, [.26, .26], [[0, .6], [.4, 3], [1, 4]], col=["core", "main", "deep"], fade=[[0, 0], [.4, .25], [1, 1]], bright=1.8, z=1, prio=2, delay=.025, unless="impact"),
        _sparks(12, (26, 58), spread=70), _sparks(8, (16, 40), size=.36, prio=3, delay=.03), _embers(8, delay=.06),
        _p("Puff", "smoke", 4, [.3, .55], [[0, 1], [1, 3]], speed=[3, 8], spread=180, drag=3, rot=[0, 360], spin=[-60, 60], col=["smoke"], fade=[[0, .7], [1, 1]], add=.15, lit=.6, prio=3,
           delay=.05), _light(2, 13)],
    "PunchHit": [
        _p("Flash", "glow", 1, [.09, .09], [[0, 1], [.35, 2.2], [1, 1.1]], col=["core"], fade=[[0, .05], [1, 1]], bright=1.3, z=1.4, prio=1),
        _p("Star", "star", 1, [.18, .18], [[0, .8], [.3, 3.6], [1, 1.1]], rot=[0, 45], col=["core", "main"], bright=1.5, z=1.6, prio=1, delay=.012, unless="impact"),
        _p("Burst", "impact", 1, [.45, .45], [[0, 6], [1, 6]], col=["main"], fade=[[0, 0], [1, 0]], bright=2.5, z=1.6, prio=1, needs="impact"),
        _p("Ring", "ring", 1, [.26, .26], [[0, .8], [.4, 3.9], [1, 5.2]], face="flat", speed=[.2, .2], spread=0, col=["core", "main"], fade=[[0, 0], [.4, .15], [1, 1]], bright=2, z=.5, prio=1, delay=.015),
        _p("Ring2", "ring", 1, [.24, .24], [[0, .5], [1, 3]], face="flat", speed=[13, 13], spread=0, drag=4, col=["main", "deep"], fade=[[0, .1], [1, 1]], bright=1.8, z=.5, prio=2, delay=.05),
        _p("Wave", "wave", 1, [.32, .32], [[0, 1.4], [1, 6.8]], col=["main", "deep"], fade=[[0, .35], [1, 1]], bright=1.5, z=.4, prio=2, delay=.035),
        _p("Lines", "glow", 12, [.11, .22], [[0, .95], [1, .15]], speed=[38, 70], spread=180, drag=6, face="along", squash=2.6, col=["core", "main"], fade=[[0, 0], [.6, .1], [1, 1]], add=.8,
           bright=2, z=.7, prio=1),
        _sparks(9, (18, 40), size=.36, delay=.03), _embers(6, delay=.06),
        _p("Puff", "smoke", 5, [.28, .55], [[0, .6], [.4, 1.5], [1, 2.1]], speed=[9, 17], spread=180, drag=5, rot=[0, 360], spin=[-60, 60], col=["smoke"], fade=[[0, .6], [1, 1]], add=.1, lit=.6,
           prio=2, delay=.045), _light(1.8, 11)],
    "HeavyHit": [
        _p("Flash", "glow", 1, [.11, .11], [[0, 1.1], [.35, 2.3], [1, 1.1]], col=["core"], fade=[[0, 0], [1, 1]], bright=1.4, z=1.4, prio=1),
        _p("Star", "star", 1, [.24, .24], [[0, 1.1], [.25, 4.4], [1, 1.2]], rot=[0, 45], col=["core", "main"], bright=1.7, z=1.7, prio=1, delay=.012, unless="impact"),
        _p("Burst", "impact", 1, [.5, .5], [[0, 10], [1, 10]], col=["main"], fade=[[0, 0], [1, 0]], bright=3, z=1.6, prio=1, needs="impact"),
        _p("Star2", "star", 1, [.16, .16], [[0, .6], [.4, 3], [1, 0]], rot=[20, 65], col=["main"], bright=1.8, z=1.5, prio=2, delay=.07),
        _p("Ring", "ring", 1, [.3, .3], [[0, 1], [.35, 4.7], [1, 6.4]], face="flat", speed=[.2, .2], spread=0, col=["core", "main", "deep"], fade=[[0, 0], [.45, .25], [1, 1]], bright=2.1, z=.6, prio=1,
           delay=.02),
        _p("Ring2", "ring", 1, [.3, .3], [[0, .8], [1, 4.4]], face="flat", speed=[12, 12], spread=0, drag=3, col=["main", "deep"], fade=[[0, .1], [1, 1]], bright=1.8, z=.6, prio=2, delay=.07),
        _p("Wave", "wave", 1, [.36, .36], [[0, 2.2], [1, 9]], col=["main", "deep"], fade=[[0, .4], [1, 1]], bright=1.5, z=.4, prio=2, delay=.04),
        _p("Lines", "glow", 15, [.12, .25], [[0, 1.2], [1, .2]], speed=[46, 88], spread=180, drag=6, face="along", squash=2.7, col=["core", "main"], fade=[[0, 0], [.6, .1], [1, 1]], add=.8,
           bright=2, z=.7, prio=1),
        _sparks(14, (28, 66), life=(.25, .55), size=.5, spread=60, delay=.02), _embers(11, delay=.07),
        _p("Puff", "smoke", 7, [.35, .7], [[0, .8], [.35, 1.9], [1, 2.6]], speed=[14, 26], spread=180, drag=5, rot=[0, 360], spin=[-60, 60], col=["smoke"], fade=[[0, .66], [1, 1]], add=.1, lit=.6,
           prio=2, delay=.055), _light(3, 18, .16)],
    "RockHit": [
        _p("Flash", "glow", 1, [.08, .08], [[0, .8], [.4, 1.8], [1, .9]], col=["core"], fade=[[0, .05], [1, 1]], bright=2, z=1.2, prio=1),
        _p("Star", "star", 1, [.17, .17], [[0, .7], [.3, 3], [1, .7]], rot=[0, 45], col=["core", "main"], bright=2, z=1.4, prio=1, delay=.01),
        _p("Ring", "ring", 1, [.24, .24], [[0, .5], [.4, 2.8], [1, 3.9]], face="flat", speed=[.2, .2], spread=0, col=["core", "main"], fade=[[0, .1], [.4, .3], [1, 1]], bright=1.6, z=.4, prio=2, delay=.025),
        dict(_sparks(16, (18, 42), life=(.2, .5), size=.36, spread=75, prio=1), col=[[255, 250, 220], [255, 205, 90], [255, 120, 30]], acc=[0, -60, 0], drag=2),
        dict(_sparks(9, (8, 22), life=(.35, .8), size=.24, spread=80, prio=3, delay=.03), col=[[255, 240, 190], [255, 180, 70], [255, 100, 25]], acc=[0, -60, 0], drag=1.5),
        {"name": "Chips", "chunks": 10, "size": [.14, .42], "speed": [10, 22], "up": .75, "life": .9, "prio": 1},
        _p("Dust", "smoke", 7, [.4, .85], [[0, .8], [.4, 2.3], [1, 3.2]], speed=[3, 9], spread=70, drag=4, rot=[0, 360], spin=[-50, 50], col=["ground"], fade=[[0, .35], [1, 1]], add=0, lit=1, prio=1,
           delay=.03),
        _p("Haze", "smoke", 4, [.7, 1.2], [[0, 1], [1, 3.6]], speed=[1, 4], spread=60, drag=3, acc=[0, 1.5, 0], rot=[0, 360], spin=[-30, 30], col=["ground"], fade=[[0, .75], [1, 1]], add=0, lit=1, prio=3,
           delay=.08), _light(1.4, 10, .1)],
    "Clash": [
        _p("Flash", "glow", 1, [.1, .1], [[0, 1], [.35, 2.1], [1, 1.1]], col=["core"], fade=[[0, 0], [1, 1]], bright=1.4, z=1.4, prio=1),
        _p("Star", "star", 1, [.26, .26], [[0, .9], [.2, 4.2], [1, 1.1]], rot=[0, 20], col=["core", "main"], bright=1.7, z=1.7, prio=1, delay=.012),
        _p("CrossA", "glow", 1, [.22, .22], [[0, .8], [.25, 2.1], [1, 1.5]], squash=3.1, rot=[45, 45], fade=[[0, 0], [.4, 0], [1, 1]], bright=2.4, z=1.8, prio=1),
        _p("CrossB", "glow", 1, [.22, .22], [[0, .8], [.25, 2.1], [1, 1.5]], squash=3.1, rot=[-45, -45], fade=[[0, 0], [.4, 0], [1, 1]], bright=2.4, z=1.8, prio=1, delay=.035),
        _p("Ring", "ring", 1, [.3, .3], [[0, .8], [.4, 3.8], [1, 5.2]], col=["core", "main"], fade=[[0, 0], [.4, .25], [1, 1]], bright=2, z=1, prio=1, delay=.025),
        _p("Wave", "wave", 1, [.34, .34], [[0, 2], [1, 8.5]], col=["main", "deep"], fade=[[0, .3], [1, 1]], bright=1.7, z=.4, prio=2, delay=.05),
        _sparks(18, (28, 68), life=(.25, .6), size=.46, prio=1), _embers(12, prio=2, delay=.06),
        _p("Puff", "smoke", 4, [.3, .6], [[0, .8], [1, 2.6]], speed=[4, 10], spread=180, drag=4, rot=[0, 360], spin=[-60, 60], col=["smoke"], fade=[[0, .72], [1, 1]], add=.1, lit=.6, prio=3, delay=.05),
        _light(2.8, 16, .16)],
    "Shatter": [
        _p("Flash", "glow", 1, [.09, .09], [[0, 1.2], [.4, 2.6], [1, 1.4]], col=["core"], fade=[[0, .05], [1, 1]], bright=1.7, z=1.4, prio=1),
        _p("Star", "star", 1, [.18, .18], [[0, .8], [.3, 3.2], [1, .8]], rot=[0, 45], col=["core", "main"], bright=1.5, z=1.5, prio=2, delay=.012),
        _p("Ring", "ring", 1, [.28, .28], [[0, 1.5], [.4, 5.2], [1, 7.4]], col=["core", "main", "deep"], fade=[[0, 0], [.4, .2], [1, 1]], bright=2, z=1, prio=1, delay=.02),
        _p("Ring2", "ring", 1, [.3, .3], [[0, 1], [1, 5]], col=["main", "deep"], fade=[[0, .25], [1, 1]], bright=1.7, z=.9, prio=2, delay=.08),
        _p("Shards", "square", 26, [.35, .75], [[0, .34], [.6, .27], [1, 0]], speed=[14, 30], spread=180, drag=2.2, acc=[0, -42, 0], rot=[0, 360], spin=[-420, 420], squash=.45,
           col=["hot", "main", "deep"], fade=[[0, .2], [.6, .3], [1, 1]], add=.6, bright=1.4, z=.6, prio=1),
        _sparks(12, (20, 46), size=.4, prio=2, delay=.02), _embers(8, delay=.07),
        _p("Puff", "smoke", 6, [.35, .65], [[0, 1.2], [1, 3.4]], speed=[5, 11], spread=180, drag=4, rot=[0, 360], col=["smoke"], fade=[[0, .6], [1, 1]], add=.1, lit=.6, prio=2, delay=.05), _light(2.2, 14)],
    "Hurt": [
        _p("Flash", "glow", 1, [.09, .09], [[0, .9], [.35, 2], [1, 1]], col=["core"], fade=[[0, .1], [1, 1]], bright=1.3, z=1.4, prio=1),
        _p("Star", "star", 1, [.18, .18], [[0, 1], [.3, 4], [1, 1]], rot=[0, 45], col=["core", "main"], bright=1.6, z=1.6, prio=1, delay=.012),
        _p("Ring", "ring", 1, [.24, .24], [[0, .6], [.4, 3], [1, 4]], face="flat", speed=[.2, .2], spread=0, col=["core", "main"], fade=[[0, .05], [.4, .25], [1, 1]], bright=1.8, z=.8, prio=1, delay=.02),
        _p("Lines", "glow", 11, [.11, .22], [[0, .75], [1, .12]], speed=[24, 48], spread=80, drag=6, face="along", squash=2.6, fade=[[0, 0], [.6, .1], [1, 1]], add=.8, bright=2, z=.8, prio=1),
        _sparks(8, (16, 36), size=.34, spread=80, delay=.03), _embers(6, delay=.06),
        _p("Puff", "smoke", 5, [.3, .6], [[0, .8], [1, 2.6]], speed=[5, 11], spread=80, drag=5, rot=[0, 360], col=["smoke"], fade=[[0, .5], [1, 1]], add=.1, lit=.6, prio=1, delay=.04), _light(1.4, 10)],
    # ---- on the ground. The up axis is the ground's
    "SlamGround": [
        _p("Flash", "glow", 1, [.12, .12], [[0, 1.8], [.35, 3.6], [1, 2.2]], col=["core"], fade=[[0, .05], [1, 1]], bright=1.8, z=2, prio=1),
        _p("Star", "star", 1, [.22, .22], [[0, 1.2], [.25, 4.6], [1, 1]], rot=[0, 45], col=["core", "main"], bright=1.7, z=1.9, prio=2, delay=.012),
        _p("Pillar", "glow", 1, [.24, .24], [[0, 1.4], [.25, 2.7], [1, 1.9]], squash=1.8, face="along", speed=[6, 6], spread=0, col=["core", "main"], fade=[[0, .2], [.4, .4], [1, 1]], bright=1.6, z=1, prio=2,
           delay=.02),
        _p("GroundRing", "ring", 1, [.38, .38], [[0, 2], [.35, 9.5], [1, 14]], face="flat", speed=[.4, .4], spread=0, col=["core", "main", "deep"], fade=[[0, 0], [.4, .25], [1, 1]], bright=2, prio=1,
           delay=.015),
        _p("GroundRing2", "ring", 1, [.42, .42], [[0, 1.5], [1, 9.5]], face="flat", speed=[.6, .6], spread=0, col=["main", "deep"], fade=[[0, .1], [1, 1]], bright=1.8, prio=2, delay=.09),
        _p("GroundWave", "wave", 1, [.42, .42], [[0, 4], [1, 18]], face="flat", speed=[.5, .5], spread=0, col=["main", "deep"], fade=[[0, .3], [1, 1]], bright=1.8, prio=2, delay=.04),
        _dust(15, 2, (14, 23), 2.8, life=(.5, 1), delay=.03), _dust(6, .8, (3, 8), 3.2, life=(.6, 1.1), prio=2, delay=.08),
        _sparks(16, (30, 68), life=(.3, .65), size=.5, spread=50, delay=.01), _embers(13, delay=.08),
        {"name": "Rocks", "chunks": 12, "size": [.22, .65], "speed": [16, 32], "up": .8, "life": 1.1, "prio": 1},
        {"name": "Crater", "crater": 11, "radius": 3.2, "size": [.8, 1.4], "hold": .9, "prio": 1}, _light(3.4, 22, .18)],
    "LandDust": [
        _p("Ring", "ring", 1, [.28, .28], [[0, 1.2], [.4, 5.2], [1, 7.6]], face="flat", speed=[.3, .3], spread=0, col=["core"], fade=[[0, .2], [.4, .4], [1, 1]], add=.5, bright=1.4, prio=1),
        _p("Ring2", "ring", 1, [.32, .32], [[0, .8], [1, 5]], face="flat", speed=[.4, .4], spread=0, col=["core"], fade=[[0, .5], [1, 1]], add=.5, bright=1.2, prio=2, delay=.07),
        _p("Skid", "glow", 9, [.14, .26], [[0, .5], [1, .08]], speed=[16, 30], ring=1.3, drag=5, face="along", squash=2.6, col=["core"], fade=[[0, .25], [1, 1]], add=.6, bright=1.4, prio=2, delay=.01),
        _dust(13, 1.2, (9, 15), 2.1, delay=.015), _dust(5, .5, (2, 5), 2.4, life=(.55, 1), prio=2, delay=.06),
        {"name": "Grit", "chunks": 6, "size": [.08, .2], "speed": [6, 13], "up": .7, "life": .55, "prio": 2}],
    "JumpDust": [
        _p("Ring", "ring", 1, [.3, .3], [[0, .9], [.4, 5.4], [1, 8]], face="flat", speed=[.3, .3], spread=0, col=["core"], fade=[[0, .15], [.4, .35], [1, 1]], add=.5, bright=1.4, prio=1),
        _p("Ring2", "ring", 1, [.3, .3], [[0, .8], [1, 4]], face="flat", speed=[9, 9], spread=0, drag=2, col=["core"], fade=[[0, .45], [1, 1]], add=.5, bright=1.2, prio=2, delay=.05),
        _dust(13, 1, (8, 14), 2, delay=.01), _dust(5, .5, (2, 5), 2.3, life=(.5, .9), prio=2, delay=.05),
        _p("Lift", "glow", 10, [.18, .34], [[0, .5], [1, .1]], speed=[20, 36], spread=16, ring=1.2, inward=1, drag=3, face="along", squash=2.7, col=["core"], fade=[[0, .2], [1, 1]], add=.7, bright=1.5, prio=1,
           delay=.02),
        {"name": "Grit", "chunks": 5, "size": [.08, .2], "speed": [7, 14], "up": .85, "life": .6, "prio": 2}],
    "LaunchDust": [_dust(10, 1, (9, 15), 2, delay=.02),
                   _p("Lift", "glow", 9, [.18, .34], [[0, .55], [1, .1]], speed=[30, 55], spread=14, ring=1.1, inward=1, drag=3, face="along", squash=2.8, fade=[[0, .15], [1, 1]], add=.8, bright=1.7, prio=2,
                      delay=.03)],
    "StepDust": [
        _dust(5, .3, (1.8, 4.2), 1.35, life=(.35, .7), prio=1), _dust(2, .1, (.6, 1.6), 1.5, life=(.5, .9), prio=3, delay=.05),
        _p("Ring", "ring", 1, [.24, .24], [[0, .4], [1, 2]], face="flat", speed=[.2, .2], spread=0, col=["core"], fade=[[0, .6], [1, 1]], add=.4, prio=2, delay=.01)],
    "RunDust": [
        _dust(6, .35, (3, 6), 1.55, life=(.35, .7), prio=1), _dust(3, .15, (1, 2.5), 1.7, life=(.5, .95), prio=3, delay=.05),
        _p("Ring", "ring", 1, [.24, .24], [[0, .5], [1, 3]], face="flat", speed=[.2, .2], spread=0, col=["core"], fade=[[0, .45], [1, 1]], add=.5, bright=1.2, prio=2, delay=.01),
        _p("Skid", "glow", 4, [.12, .22], [[0, .36], [1, .06]], speed=[10, 20], ring=.4, drag=5, face="along", squash=2.5, col=["core"], fade=[[0, .35], [1, 1]], add=.6, bright=1.3, prio=2),
        {"name": "Grit", "chunks": 2, "size": [.07, .15], "speed": [6, 12], "up": .8, "life": .45, "prio": 3}],
    # ---- what flies off the head of a streak (`per` = how many for every stud it goes)
    "SlashBits": [
        _p("Shards", "glow", 0, [.14, .32], [[0, .36], [.5, .28], [1, 0]], per=.8, speed=[14, 34], spread=16, drag=5, face="along", squash=2.7, col=["core", "core", "main"],
           fade=[[0, 0], [.6, .1], [1, 1]], add=.8, bright=2, z=.3, prio=1),
        _p("Motes", "glow", 0, [.35, .7], [[0, .2], [.6, .14], [1, 0]], per=.5, speed=[3, 11], spread=60, drag=3, acc=[0, 2, 0], fade=[[0, 0], [.7, .1], [1, 1]], bright=2.4, z=.2, prio=2)],
    "ToolBits": [
        _p("Shards", "glow", 0, [.12, .26], [[0, .4], [1, 0]], per=.6, speed=[12, 28], spread=14, drag=5, face="along", squash=2.7, col=["core", "main"], fade=[[0, .1], [1, 1]], add=.8, bright=1.8, z=.3,
           prio=2)],
    "StrikeWind": [                                             # the air a fist or a foot pushes ahead of it, just before it lands
        _p("Lines", "glow", 7, [.12, .22], [[0, .55], [.5, .45], [1, .05]], speed=[26, 46], spread=9, box=[1.8, .3, 1.8], drag=5, face="along", squash=2.8, col=["core", "main"],
           fade=[[0, .1], [.6, .2], [1, 1]], add=.8, bright=1.7, z=.4, prio=1),
        _p("Cone", "ring", 1, [.2, .2], [[0, .8], [1, 3.4]], face="flat", speed=[12, 12], spread=0, drag=4, col=["core", "main"], fade=[[0, .25], [1, 1]], bright=1.6, z=.3, prio=2),
        _p("Air", "smoke", 3, [.2, .36], [[0, .5], [1, 1.7]], speed=[10, 18], spread=14, drag=5, rot=[0, 360], col=["smoke"], fade=[[0, .7], [1, 1]], add=.2, lit=.5, prio=2)],
    "LimbBits": [
        _p("Shards", "glow", 0, [.12, .28], [[0, .5], [.5, .38], [1, 0]], per=1.6, speed=[16, 38], spread=20, drag=5, face="along", squash=2.7, col=["core", "core", "main"],
           fade=[[0, 0], [.6, .1], [1, 1]], add=.8, bright=2, z=.3, prio=1)],
    # ---- dashes. The up axis is the way the air rushes past (against the dash)
    "DashWind": [
        _p("Pop", "ring", 1, [.26, .26], [[0, 1.2], [.4, 5], [1, 7]], face="flat", speed=[3, 3], spread=0, col=["core", "main"], fade=[[0, .1], [.4, .2], [1, 1]], bright=1.9, prio=1),
        _p("Pop2", "ring", 1, [.26, .26], [[0, .8], [1, 4.4]], face="flat", speed=[15, 15], spread=0, drag=3, col=["main", "deep"], fade=[[0, .15], [1, 1]], bright=1.7, prio=2, delay=.05),
        _p("Wind", "glow", 0, [.16, .3], [[0, .56], [.4, .48], [1, .05]], speed=[34, 60], spread=5, box=[2.6, .4, 4.6], drag=2, face="along", squash=3, col=["core", "main"], rate=92,
           fade=[[0, .15], [.6, .3], [1, 1]], add=.7, bright=1.7, dur=.18, prio=1, delay=.01),
        _p("Air", "smoke", 6, [.3, .6], [[0, .8], [.4, 1.8], [1, 2.4]], speed=[9, 20], spread=22, drag=4, rot=[0, 360], spin=[-60, 60], col=["smoke"], fade=[[0, .55], [1, 1]], add=.15, lit=.6, prio=2, delay=.02),
        _p("Motes", "glow", 9, [.35, .7], [[0, .22], [.6, .16], [1, 0]], speed=[8, 24], spread=24, box=[2, .4, 4], drag=3, fade=[[0, 0], [.7, .1], [1, 1]], bright=2, prio=3, delay=.06)],
    "DashDust": [
        _dust(11, .7, (7, 15), 2.1, life=(.4, .8)), _dust(4, .4, (2, 5), 2.4, life=(.55, 1), prio=2, delay=.06),
        _p("Ring", "ring", 1, [.28, .28], [[0, 1], [1, 6]], face="flat", speed=[.3, .3], spread=0, col=["core"], fade=[[0, .35], [1, 1]], add=.5, bright=1.3, prio=2, delay=.01),
        {"name": "Grit", "chunks": 4, "size": [.08, .18], "speed": [7, 14], "up": .7, "life": .5, "prio": 3}],
    # ---- small ones
    "Glint": [
        _p("Glint", "star", 1, [.2, .2], [[0, 0], [.4, 2.2], [1, 0]], rot=[0, 20], spin=[120, 120], fade=[[0, 0], [1, 0]], bright=3, z=1.5, lock=1, prio=1),
        _p("Glow", "glow", 1, [.2, .2], [[0, 0], [.4, 1.6], [1, 0]], col=["main"], fade=[[0, .3], [1, .5]], bright=1.5, z=1.3, lock=1, prio=2)],
    "GuardUp": [
        _p("Ring", "ring", 1, [.22, .22], [[0, 4.8], [1, 1.6]], col=["core", "main"], fade=[[0, .7], [.7, .05], [1, 1]], bright=2, z=1, prio=1),
        _p("Pull", "glow", 9, [.14, .22], [[0, .15], [1, .6]], speed=[-22, -14], spread=180, ring=2.6, sphere=1, face="along", squash=2.6, col=["main", "core"], fade=[[0, .9], [1, .1]], add=.8, bright=1.8, z=1,
           prio=2),
        _p("Glint", "star", 1, [.24, .24], [[0, 0], [.4, 3.6], [1, 0]], rot=[0, 20], spin=[90, 90], fade=[[0, 0], [1, 0]], bright=2.6, z=1.6, prio=1, delay=.12),
        _p("Glow", "glow", 1, [.24, .24], [[0, .4], [.4, 2.4], [1, .8]], col=["main"], fade=[[0, .4], [1, 1]], bright=1.4, z=1.2, prio=2, delay=.12),
        _p("Out", "ring", 1, [.28, .28], [[0, 1], [1, 4.8]], col=["core", "main", "deep"], fade=[[0, .1], [1, 1]], bright=1.8, z=.9, prio=2, delay=.15),
        _sparks(7, (12, 26), size=.32, prio=3, delay=.14)],
    "Muzzle": [
        _p("Flash", "glow", 1, [.06, .06], [[0, 1.4], [.4, 2.3], [1, 1.2]], col=[[255, 250, 225]], fade=[[0, 0], [1, 1]], bright=2.4, z=.8, prio=1),
        _p("Star", "star", 1, [.09, .09], [[0, 1.4], [.4, 3.6], [1, 1.4]], rot=[0, 45], col=[[255, 245, 200], [255, 170, 60]], fade=[[0, 0], [1, .8]], bright=2.6, z=1, prio=1),
        _p("Jet", "glow", 1, [.1, .1], [[0, 1], [.4, 2.8], [1, 2.2]], squash=1.9, face="along", speed=[16, 16], spread=0, col=[[255, 235, 170], [255, 140, 40]], fade=[[0, 0], [1, 1]], bright=2.6, z=.9,
           prio=1),
        _p("Gas", "ring", 1, [.18, .18], [[0, .4], [1, 2.6]], face="flat", speed=[9, 9], spread=0, drag=3, col=[[255, 225, 170], [255, 150, 60]], fade=[[0, .15], [1, 1]], bright=1.6, z=.4, prio=2, delay=.015),
        dict(_sparks(10, (26, 60), life=(.12, .32), size=.3, spread=18), col=[[255, 250, 220], [255, 190, 80], [255, 110, 30]]),
        _p("Smoke", "smoke", 6, [.45, .9], [[0, .4], [.4, 1.4], [1, 2.2]], speed=[3, 11], spread=18, drag=5, acc=[0, 2.5, 0], rot=[0, 360], spin=[-60, 60], col=[[215, 215, 220]], fade=[[0, .4], [1, 1]], add=0,
           lit=.8, prio=1, delay=.03),
        _p("Wisp", "smoke", 3, [.8, 1.3], [[0, .3], [1, 1.7]], speed=[.5, 2], spread=20, drag=2, acc=[0, 4, 0], rot=[0, 360], spin=[-40, 40], col=[[215, 215, 220]], fade=[[0, .6], [1, 1]], add=0, lit=.8, prio=3,
           delay=.1), _light(2.2, 12, .08)],
    # ---- for everything that is no fight
    "Whoosh": [
        _p("Lines", "glow", 9, [.12, .24], [[0, .7], [1, .1]], speed=[24, 46], spread=22, drag=4, face="along", squash=2.6, fade=[[0, .1], [1, 1]], add=.8, bright=1.8, z=.5, prio=1),
        _p("Ring", "ring", 1, [.2, .2], [[0, .6], [1, 3.6]], face="flat", speed=[2, 2], spread=0, fade=[[0, .1], [1, 1]], bright=1.8, prio=2)],
    "Cast": [
        _p("Flash", "glow", 1, [.12, .12], [[0, 1.2], [.35, 3.2], [1, 1.6]], col=["core", "main"], fade=[[0, 0], [1, 1]], bright=2.4, z=1.2, prio=1),
        _p("Star", "star", 1, [.26, .26], [[0, .7], [.3, 4], [1, 0]], rot=[0, 45], spin=[90, 90], bright=2.4, z=1.4, prio=1),
        _p("Ring", "ring", 1, [.34, .34], [[0, .8], [.4, 5.5], [1, 7.5]], face="flat", speed=[1, 1], spread=0, col=["core", "main", "deep"], fade=[[0, 0], [.4, .15], [1, 1]], bright=2.4, z=.6, prio=1),
        _p("Ring2", "ring", 1, [.34, .34], [[0, .5], [1, 4]], face="flat", speed=[14, 14], spread=0, drag=4, col=["main", "deep"], fade=[[0, .05], [1, 1]], bright=2, z=.6, prio=2, delay=.05),
        _p("Stream", "glow", 18, [.2, .45], [[0, .8], [1, .1]], speed=[24, 58], spread=26, drag=4, face="along", squash=2.3, col=["core", "main", "deep"], fade=[[0, 0], [.6, .1], [1, 1]], bright=2.4, z=.5, prio=1),
        _p("Motes", "star", 14, [.5, 1.1], [[0, 0], [.3, .7], [1, 0]], speed=[4, 14], spread=180, drag=3, acc=[0, 4, 0], rot=[0, 90], col=["core", "main"], fade=[[0, 0], [1, .2]], bright=2, z=.4, prio=2),
        _light(2.7, 16, .25)],
    "Charge": [
        _p("Pull", "glow", 0, [.3, .45], [[0, .15], [1, .9]], speed=[-13, -9], spread=180, ring=4.2, sphere=1, face="along", squash=2.4, col=["main", "core"], fade=[[0, 1], [.4, .3], [1, 0]], bright=2.2, rate=60, dur=.8, prio=1),
        _p("Core", "glow", 0, [.18, .26], [[0, .8], [.5, 3.6], [1, 1]], col=["core", "main"], fade=[[0, .5], [1, 1]], bright=2, z=1, rate=14, dur=.9, prio=1),
        _p("Motes", "star", 0, [.4, .8], [[0, 0], [.4, .8], [1, 0]], speed=[1, 4], spread=180, acc=[0, 6, 0], rot=[0, 90], fade=[[0, 0], [1, 0]], bright=2, rate=16, dur=.8, prio=2), _light(1.8, 14, .9)],
    "Heal": [
        _p("Ring", "ring", 1, [.6, .6], [[0, 1], [.4, 6.5], [1, 8]], face="flat", speed=[.6, .6], spread=0, col=["core", "main"], fade=[[0, .1], [.5, .3], [1, 1]], bright=2, prio=1),
        _p("Rise", "star", 26, [.7, 1.5], [[0, 0], [.25, 1], [1, 0]], speed=[3, 8], spread=8, ring=2, inward=1, drag=.6, rot=[0, 45], fade=[[0, .1], [1, .3]], bright=2, prio=1),
        _p("Glow", "glow", 9, [.6, 1.1], [[0, .6], [.4, 2.4], [1, .4]], speed=[2, 5], spread=8, ring=1.6, inward=1, col=["main"], fade=[[0, 1], [.3, .55], [1, 1]], bright=1.6, prio=2),
        _p("Column", "glow", 1, [.7, .7], [[0, 3], [.3, 8], [1, 9]], squash=1.4, face="along", speed=[3, 3], spread=0, col=["main"], fade=[[0, .75], [.3, .6], [1, 1]], bright=1.4, prio=2), _light(1.8, 14, .6)],
    "LevelUp": [
        _p("Flash", "glow", 1, [.2, .2], [[0, 2.4], [.35, 6], [1, 3]], col=["core"], fade=[[0, 0], [1, 1]], bright=2.4, z=1.4, prio=1),
        _p("Column", "glow", 2, [.6, .8], [[0, 5], [.25, 12], [1, 14]], squash=1.7, face="along", speed=[5, 9], spread=0, col=["core", "main"], fade=[[0, .3], [.4, .4], [1, 1]], bright=2, prio=1),
        _p("Ring", "ring", 1, [.55, .55], [[0, 2], [.35, 12], [1, 16]], face="flat", speed=[.6, .6], spread=0, col=["core", "main", "deep"], fade=[[0, 0], [.4, .2], [1, 1]], bright=2.4, prio=1),
        _p("Ring2", "ring", 1, [.6, .6], [[0, 2], [1, 8]], face="flat", speed=[12, 12], spread=0, drag=1.5, col=["core", "main"], fade=[[0, .05], [1, 1]], bright=2, prio=2, delay=.08),
        _p("Stars", "star", 34, [.7, 1.5], [[0, 0], [.2, 1.3], [1, 0]], speed=[9, 24], spread=30, ring=1.6, inward=1, drag=1.8, acc=[0, -5, 0], rot=[0, 90], spin=[-90, 90], fade=[[0, 0], [1, .2]], bright=2.2, prio=1),
        _p("Lift", "glow", 18, [.25, .5], [[0, .8], [1, .1]], speed=[28, 56], spread=8, ring=2, inward=1, drag=2, face="along", squash=2.8, fade=[[0, 0], [1, 1]], bright=2, prio=2), _light(3.6, 24, .5)],
    "Explosion": [
        _p("Flash", "glow", 1, [.12, .12], [[0, 5], [.35, 10], [1, 6]], col=["core"], fade=[[0, 0], [1, 1]], bright=3, z=2.5, prio=1),
        _p("Blast", "fire", 10, [.3, .65], [[0, 3], [.4, 8], [1, 10]], speed=[8, 24], spread=180, drag=4, acc=[0, 8, 0], rot=[0, 360], spin=[-70, 70], col=[[255, 255, 255]], fade=[[0, 0], [.5, .3], [1, 1]], add=1,
           bright=2.4, z=1, prio=1),
        _p("Fireball", "glow", 12, [.25, .5], [[0, 3], [.4, 6], [1, 2]], speed=[8, 26], spread=180, drag=5, col=["core", "main", "deep"], fade=[[0, .1], [1, 1]], bright=2.4, z=.8, prio=2),
        _p("Ring", "ring", 1, [.4, .4], [[0, 2], [.35, 18], [1, 27]], face="flat", speed=[.5, .5], spread=0, col=["core", "main", "deep"], fade=[[0, 0], [.4, .2], [1, 1]], bright=2.5, prio=1),
        _p("Wave", "wave", 1, [.4, .4], [[0, 6], [1, 34]], col=["main", "deep"], fade=[[0, 0], [1, 1]], bright=3, z=.4, prio=2),
        _p("Smoke", "smoke", 16, [.9, 1.9], [[0, 3], [.4, 8], [1, 11]], speed=[8, 20], spread=180, drag=3.5, acc=[0, 5, 0], rot=[0, 360], spin=[-40, 40], col=[[92, 86, 84], [140, 134, 130]], fade=[[0, .3], [.4, .4], [1, 1]],
           add=0, lit=.7, prio=1, delay=.06),
        _sparks(34, (40, 105), life=(.35, 1), size=.7), _embers(26),
        {"name": "Rocks", "chunks": 16, "size": [.3, .9], "speed": [26, 52], "up": .8, "life": 1.6, "prio": 1}, _light(6.3, 40, .35)],
    "Poof": [
        _p("Flash", "glow", 1, [.1, .1], [[0, 2], [.35, 4.5], [1, 2.5]], col=["core", "main"], fade=[[0, 0], [1, 1]], bright=2.2, z=1.4, prio=1),
        _p("Puff", "smoke", 16, [.4, .9], [[0, 1.6], [.35, 4], [1, 5]], speed=[8, 19], spread=180, drag=5, rot=[0, 360], spin=[-60, 60], col=["smoke"], fade=[[0, .1], [.4, .3], [1, 1]], add=.1, lit=.6, prio=1),
        _p("Stars", "star", 14, [.4, .8], [[0, 0], [.3, 1.2], [1, 0]], speed=[10, 24], spread=180, drag=4, rot=[0, 90], fade=[[0, 0], [1, .2]], bright=2, z=.6, prio=2),
        _p("Ring", "ring", 1, [.32, .32], [[0, 1], [1, 10]], col=["core", "main"], fade=[[0, .1], [1, 1]], bright=2, z=.6, prio=2)],
    "Crumbs": [
        _p("Crumbs", "square", 9, [.35, .6], [[0, .16], [.8, .13], [1, 0]], speed=[4, 9], spread=45, acc=[0, -32, 0], rot=[0, 360], spin=[-360, 360], col=[[232, 190, 130], [200, 140, 80]], fade=[[0, 0], [1, .1]], add=0,
           lit=1, prio=1),
        _p("Twinkle", "star", 4, [.3, .5], [[0, 0], [.4, .8], [1, 0]], speed=[2, 5], spread=90, rot=[0, 90], fade=[[0, 0], [1, 0]], bright=1.8, z=.5, prio=2)],
    "Confetti": [dict(_p(n, "square", 9, [1, 1.9], [[0, .3], [.9, .26], [1, 0]], speed=[14, 28], spread=42, drag=2.4, acc=[0, -15, 0], rot=[0, 360], spin=[-500, 500], squash=q, fade=[[0, 0], [.85, 0], [1, 1]], add=.15,
                      lit=.4, bright=1.2, prio=1), col=[c]) for n, c, q in (("Red", [255, 80, 95], .6), ("Blue", [70, 165, 255], -.5), ("Yellow", [255, 212, 70], .3), ("Green", [90, 225, 120], -.3),
                                                                           ("Purple", [185, 105, 255], .8))] + [
        _p("Twinkle", "star", 10, [.4, .9], [[0, 0], [.3, 1], [1, 0]], speed=[8, 20], spread=70, drag=3, rot=[0, 90], fade=[[0, 0], [1, .2]], bright=2, z=.5, prio=2)],
    "FallWind": [
        _p("Wind", "glow", 0, [.25, .42], [[0, 1], [.4, .95], [1, .15]], speed=[26, 44], spread=6, box=[1.6, .4, 1.6], face="along", squash=3, col=["core"], fade=[[0, .8], [.25, .25], [.6, .35], [1, 1]], add=.7,
           bright=1.7, rate=44, blade=1, prio=1),
        _p("Air", "smoke", 0, [.3, .5], [[0, .4], [1, 1.5]], speed=[14, 24], spread=10, rot=[0, 360], col=["smoke"], fade=[[0, .95], [.3, .7], [1, 1]], add=.2, lit=.5, rate=10, blade=1, prio=2),
        _p("Motes", "glow", 0, [.3, .6], [[0, .16], [1, .04]], speed=[18, 34], spread=12, col=["core"], fade=[[0, .4], [1, 1]], bright=1.6, rate=12, blade=1, prio=3)],
    # ---- what an element adds to a hit
    "Hit_fire": [
        _p("Blast", "fire", 5, [.25, .5], [[0, 1.6], [.4, 4], [1, 5]], speed=[4, 11], spread=180, drag=4, acc=[0, 9, 0], rot=[0, 360], spin=[-90, 90], col=[[255, 255, 255]], fade=[[0, .1], [.5, .35], [1, 1]], add=1,
           bright=2.2, z=.8, prio=1),
        _p("Flames", "glow", 14, [.3, .7], [[0, .9], [.5, .6], [1, 0]], speed=[6, 18], spread=180, drag=4, acc=[0, 16, 0], col=["core", "main", "deep"], fade=[[0, .2], [1, 1]], bright=2.4, z=.5, prio=2)],
    "Hit_ice": [
        _p("Shards", "square", 16, [.35, .75], [[0, .3], [.7, .22], [1, 0]], speed=[12, 28], spread=180, drag=2.5, acc=[0, -38, 0], face="along", squash=1.5, col=["core", "main", "deep"],
           fade=[[0, .1], [.7, .25], [1, 1]], add=.35, bright=1.2, z=.6, prio=1, delay=.01),
        _p("Mist", "smoke", 6, [.5, 1], [[0, 1.2], [1, 3.8]], speed=[2, 6], spread=180, drag=3, rot=[0, 360], col=["smoke"], fade=[[0, .6], [1, 1]], add=.3, lit=.4, prio=2),
        _p("Twinkle", "star", 6, [.35, .75], [[0, 0], [.4, .6], [1, 0]], speed=[4, 11], spread=180, drag=3, rot=[0, 90], fade=[[0, 0], [1, 0]], bright=1.6, z=.8, prio=3, delay=.05)],
    "Hit_lightning": [
        _p("Bolts", "star", 9, [.06, .16], [[0, 2.2], [.5, 1.4], [1, .3]], speed=[24, 60], spread=180, drag=7, face="along", squash=1.7, col=["core", "main", "deep"], fade=[[0, 0], [.8, 0], [1, 1]], bright=3, z=.9,
           prio=1),
        _p("Pops", "star", 8, [.05, .1], [[0, 1.8], [1, 0]], speed=[10, 26], spread=180, rot=[0, 90], col=["core", "deep"], fade=[[0, 0], [1, 0]], bright=3, z=1, prio=2, dur=.22, rate=45)],
    "Hit_dark": [
        _p("Shade", "smoke", 7, [.35, .75], [[0, 1.2], [.4, 2.6], [1, 3.3]], speed=[5, 14], spread=180, drag=4, rot=[0, 360], spin=[-120, 120], col=["deep"], fade=[[0, .1], [.5, .35], [1, 1]], add=0, lit=0, z=.3, prio=1),
        _p("Pull", "glow", 12, [.2, .35], [[0, .2], [1, .8]], speed=[-30, -18], spread=180, ring=3.4, drag=0, face="along", squash=2.4, col=["deep", "main"], fade=[[0, .8], [1, 0]], add=.7, bright=2, z=.6, prio=2)],
    # ---- what an element leaves along the weapon while it swings (a stream on the blade: `aura` events)
    "Aura_fire": [
        _p("Flames", "glow", 0, [.2, .42], [[0, .75], [.4, .6], [1, 0]], speed=[1, 4], spread=30, drag=1, acc=[0, 11, 0], rate=70, blade=1, col=["core", "main", "deep"], fade=[[0, .25], [1, 1]], bright=2.4, prio=1),
        _p("Embers", "glow", 0, [.4, .9], [[0, .18], [1, 0]], speed=[2, 7], spread=180, drag=1, acc=[0, 6, 0], rate=26, blade=1, fade=[[0, 0], [.8, .1], [1, 1]], bright=3, prio=2)],
    "Aura_ice": [
        _p("Mist", "smoke", 0, [.4, .8], [[0, .5], [1, 1.7]], speed=[.4, 1.6], spread=180, acc=[0, -3, 0], rate=20, blade=1, rot=[0, 360], col=["smoke"], fade=[[0, .65], [1, 1]], add=.3, lit=.4, prio=1),
        _p("Twinkle", "star", 0, [.25, .5], [[0, 0], [.4, .7], [1, 0]], speed=[.5, 2], spread=180, rate=22, blade=1, rot=[0, 90], fade=[[0, 0], [1, 0]], bright=2.4, z=.3, prio=2)],
    "Aura_lightning": [
        _p("Pops", "star", 0, [.05, .1], [[0, 1.5], [1, .2]], speed=[2, 9], spread=180, rate=42, blade=1, rot=[0, 90], col=["core", "main", "deep"], fade=[[0, 0], [1, 0]], bright=3, z=.4, prio=1)],
    "Aura_dark": [
        _p("Shade", "smoke", 0, [.3, .6], [[0, .7], [1, 1.5]], speed=[.5, 2.5], spread=180, acc=[0, 3, 0], rate=34, blade=1, rot=[0, 360], spin=[-90, 90], col=["deep"], fade=[[0, .25], [1, 1]], add=0, lit=0, prio=1),
        _p("Glow", "glow", 0, [.2, .35], [[0, .6], [1, 0]], speed=[.5, 2], spread=180, rate=26, blade=1, col=["main"], fade=[[0, .3], [1, 1]], bright=2, prio=2)],
}

# Ribbons: the streak of a swing. {"bits": the recipe of what flies off its head (`per` = how many for a stud) or None, "bands": [...]}. A band runs along the curve of
# bundle\\swing.py, thick in the middle and pointed at both ends:
#   from, to       where it lies between base (0) and tip (1) of the blade          or  mid, off, wide: a line `wide` studs thick that faces the camera, `off` studs beside the hand
#   under          the name of a band before it in the list: it ends where that one begins, so the two never lie on each other (Ribbons.luau says why)
#   on, more       the name of a band before it: it lies right on that one, with the same middle, and reaches `more` of the blade over both sides of it
#   a, b           the part of the way it covers (0..1)         tail, nose  how much of the way it needs to get from its point to full width, at its end and at its head
#   lag, life      seconds it is behind the blade, seconds a place of it lives      curve  how fast it fades (above 1: quickly at first)
#   thin           how much of its width it loses with age (from the inside; about .5: from both sides)        grow   how far it drifts outward
#   look           across it: solid (clean edges), soft, inner (sharp outside), body (a little cloudy), strands (many fine lines); v, drift: where in the picture it starts, how far it slides
#   fade           how clear it is when new (0 solid); col, add, bright, z, prio as above
RIBBONS = {
    "slash": {"bits": "SlashBits", "bands": [
        {"name": "Hot", "from": .76, "to": 1.11, "life": .3, "tail": .5, "nose": .25, "col": "core", "look": "solid", "fade": .05, "thin": 1, "add": .25, "bright": 1.3, "z": 0, "prio": 1},
        {"name": "Halo", "from": .5, "to": 1.4, "on": "Hot", "more": .42, "life": .34, "tail": .5, "col": "deep", "look": "soft", "fade": .45, "thin": .5, "add": 1, "z": -.02, "prio": 2},
        {"name": "Body", "from": -.05, "to": 1.11, "under": "Hot", "life": .26, "tail": .55, "nose": .34, "col": "mid", "look": "solid", "fade": .25, "thin": .85, "add": .2, "z": 0, "prio": 1},
        {"name": "Glow", "from": -.3, "to": 1, "on": "Body", "more": .25, "life": .3, "tail": .5, "col": "mid", "look": "soft", "fade": .5, "thin": .7, "add": 1, "z": .02, "prio": 2},
        {"name": "Strands", "from": -.3, "to": 1, "on": "Body", "more": .2, "life": .36, "tail": .5, "col": "core", "look": "strands", "drift": .12, "fade": 0, "thin": .6, "add": 1, "bright": 7, "z": .04,
         "prio": 1},
        {"name": "Gust", "from": .74, "to": 1.5, "lag": .045, "life": .46, "a": .24, "tail": .5, "grow": .3, "col": "hot", "look": "strands", "v": .13, "drift": .2, "fade": .15, "thin": .2, "add": 1,
         "bright": 6, "z": .04, "prio": 2},
        {"name": "Edge", "wide": .24, "mid": 1.06, "lag": .004, "life": .4, "a": .03, "tail": .4, "col": "core", "look": "solid", "fade": 0, "thin": .7, "add": .4, "bright": 1.8, "z": .02, "prio": 1},
        {"name": "Rim", "wide": .1, "mid": 1.24, "lag": .05, "life": .4, "a": .15, "b": .93, "tail": .4, "nose": .3, "grow": .22, "col": "core", "look": "solid", "fade": .15, "thin": .5, "add": .5,
         "bright": 1.4, "z": .3, "prio": 2},
        {"name": "Line", "wide": .1, "mid": .3, "lag": .025, "life": .3, "a": .2, "b": .84, "tail": .5, "nose": .4, "col": "core", "look": "solid", "fade": .1, "thin": .5, "add": .5, "bright": 1.4,
         "z": .5, "prio": 2},
        {"name": "Line2", "wide": .07, "mid": -.02, "lag": .045, "life": .34, "a": .36, "b": .97, "tail": .5, "nose": .4, "col": "hot", "look": "solid", "fade": .2, "thin": .5, "add": .5, "bright": 1.3,
         "z": .5, "prio": 3}]},
    "tool": {"bits": "ToolBits", "bands": [
        {"name": "Hot", "from": .7, "to": 1.13, "life": .24, "tail": .55, "nose": .25, "col": "core", "look": "solid", "fade": .15, "thin": 1, "add": .25, "bright": 1.2, "z": 0, "prio": 1},
        {"name": "Halo", "from": .3, "to": 1.4, "on": "Hot", "more": .45, "life": .27, "tail": .55, "col": "deep", "look": "soft", "fade": .45, "thin": .5, "add": 1, "z": -.02, "prio": 2},
        {"name": "Body", "from": -.25, "to": 1.13, "under": "Hot", "life": .2, "tail": .6, "nose": .32, "col": "mid", "look": "solid", "fade": .32, "thin": .85, "add": .2, "z": 0, "prio": 1},
        {"name": "Strands", "from": -.45, "to": 1, "on": "Body", "more": .22, "life": .28, "tail": .55, "col": "core", "look": "strands", "drift": .1, "fade": .05, "thin": .5, "add": 1, "bright": 6, "z": .04,
         "prio": 1},
        {"name": "Edge", "wide": .16, "mid": 1.09, "lag": .004, "life": .3, "a": .08, "tail": .5, "col": "core", "look": "solid", "fade": .05, "thin": .7, "add": .4, "bright": 1.6, "z": .02, "prio": 1},
        {"name": "Gust", "from": .6, "to": 1.7, "lag": .04, "life": .36, "a": .1, "tail": .5, "grow": .3, "col": "main", "look": "strands", "v": .13, "drift": .15, "fade": .35, "thin": .2, "add": 1,
         "bright": 5, "z": .04, "prio": 2},
        {"name": "Line", "wide": .07, "mid": -.1, "lag": .03, "life": .28, "a": .25, "b": .9, "tail": .5, "nose": .4, "col": "core", "look": "solid", "fade": .2, "thin": .5, "add": .5, "bright": 1.3,
         "z": .4, "prio": 3}]},
    "limb": {"bits": "LimbBits", "bands": [
        {"name": "Shade", "from": -.9, "to": 1.9, "about": .5, "life": .26, "tail": .65, "nose": .16, "col": "deep", "look": "soft", "fade": .2, "thin": .6, "add": .15, "z": -.02,
         "prio": 1},
        {"name": "Body", "from": -.45, "to": 1.45, "about": .5, "life": .2, "tail": .75, "nose": .14, "col": "mid", "look": "solid", "fade": .35, "thin": .9, "add": .2, "z": 0, "prio": 1},
        {"name": "Hot", "from": .12, "to": .88, "about": .5, "life": .24, "tail": .7, "nose": .12, "col": "core", "look": "solid", "fade": .1, "thin": .8, "add": .25, "bright": 1.2,
         "z": .02, "prio": 1},
        {"name": "Strands", "from": -.75, "to": 1.75, "about": .5, "life": .3, "tail": .6, "nose": .16, "col": "core", "look": "strands", "drift": .12, "fade": 0, "thin": .4, "add": 1,
         "bright": 7, "z": .03, "prio": 1},
        {"name": "Gust", "from": -1.2, "to": 2.2, "about": .5, "lag": .04, "life": .38, "a": .15, "tail": .6, "nose": .3, "col": "hot", "look": "strands", "v": .13, "drift": .2, "fade": .25, "thin": 0,
         "add": .9, "bright": 5, "z": .01, "prio": 2},
        {"name": "LineA", "wide": .11, "mid": 1.7, "lag": .02, "life": .3, "a": .2, "b": .94, "tail": .6, "nose": .3, "col": "core", "look": "solid", "fade": .1, "thin": .5, "add": .5, "bright": 1.4,
         "z": .05, "prio": 1},
        {"name": "LineB", "wide": .09, "mid": -.75, "lag": .035, "life": .32, "a": .34, "tail": .6, "nose": .3, "col": "core", "look": "solid", "fade": .15, "thin": .5, "add": .5, "bright": 1.4,
         "z": .05, "prio": 2},
        {"name": "LineC", "wide": .07, "mid": 2.25, "lag": .05, "life": .34, "a": .08, "b": .8, "tail": .6, "nose": .4, "col": "hot", "look": "solid", "fade": .2, "thin": .5, "add": .5, "bright": 1.3,
         "z": .05, "prio": 2}]},
}
RIBBONS["draw"] = {"bits": "ToolBits", "bands": [dict(b, life=round(b["life"] * k, 2), fade=round(min(.9, b["fade"] + f), 2)) for b, k, f in
                                                [(next(x for x in RIBBONS["slash"]["bands"] if x["name"] == n), k, f) for n, k, f in
                                                 (("Hot", .65, .5), ("Halo", .8, .2), ("Body", .75, .45), ("Glow", .8, .25), ("Strands", .85, .35), ("Edge", .8, .15), ("Rim", .8, .3), ("Line", .9, .25))]]}
KINDS = ("trail", "impact", "effect", "ground", "impact_frame", "shake", "hitstop", "fov", "flash", "ghosts", "tracer", "aura")


def data():
    return {"Themes": THEMES, "Effects": EFFECTS, "Ribbons": RIBBONS}


def source():
    from . import bundle
    return ("-- The effects library as data: WRITTEN BY animforge/bundle/recipes.py (python -m animforge.bundle.recipes), change it there.\n"
            "-- What every field means is written at the top of that file. Your own effects go into ReplicatedStorage.AnimForge.VFX instead (README.md).\nreturn " + bundle.luau(data()) + "\n")


def path():
    from ..core import paths
    return os.path.join(paths.LUAU, "AnimForge", "Recipes.luau")


def write():
    with open(path(), "w", encoding="utf8", newline="\n") as f:
        f.write(source())
    return path()


if __name__ == "__main__":
    print(write())
