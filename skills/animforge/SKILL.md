---
name: animforge
description: Makes Roblox character animations (R6 and R15) WITH their effects (sword streak, hit sparks, shockwave, ground cracks, dust, muzzle flash, camera shake, in any colour) and sounds, from words or from a video, on this Windows PC, a common move in seconds, a copy of a video's move in about 20 minutes. Use it when someone says "make a sword slash with a white streak", "a fire punch", "make an animation from this video", "animate a slash, punch, walk or emote for Roblox", when they want effects on such an animation, or want it checked, fixed, compared with its video or exported for Studio, or when they name AnimForge. Not for uploading or publishing, pets, other rigs, or editing videos.
allowed-tools: Bash("${CLAUDE_SKILL_DIR}/af" *)
---

# AnimForge

A sentence ("a blue sword slash") goes in; out comes **one file for Studio** with the R6 and R15 animation, effects that fit the move, sounds, the tool and the code that
plays it all. It can also copy a move from a video.
You do the work with the command line tool in this folder. "The owner" is the person you work for.

## 0. The command
`af` in all these texts, and in every `next:` line it prints, stands for:

- Bash: `"${CLAUDE_SKILL_DIR}/af" <command>`
- PowerShell: `& "${CLAUDE_SKILL_DIR}\af.cmd" <command>`

Run it **from the owner's project folder**, not from this one. Everything it makes goes into a folder `AnimForge` there. Paths it prints
(`Library/...`, `Jobs/...`, `specs/...`) are inside that folder; `af status` says where it is.

**On Linux (Claude's cloud workspace):** `af`, `af.cmd` and `setup.cmd` are Windows only. Run this instead, with `$P` = the project folder. It works on a copy, because the skill folder may be read-only
(tested with `af quick`; video copy, web page and Rojo test place not tested; needs numpy, scipy, opencv, pillow and imageio-ffmpeg, and zstandard may be needed to read some Roblox files):

```bash
E="$HOME/animforge-engine"
[ -d "$E/starters" ] || { mkdir -p "$E" && cp -r "${CLAUDE_SKILL_DIR}/." "$E/" && chmod -R u+w "$E" && python3 "$E/unpack.py"; }
[ -f "$P/AnimForge/.animforge" ] || { mkdir -p "$P/AnimForge" && cp -r "$E/props" "$P/AnimForge/" && touch "$P/AnimForge/.animforge"; }
cd "$P" && ANIMFORGE_HOME="$P/AnimForge" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$E" python3 -c "import sys; from animforge.cli import main; sys.exit(main())" <command>
```

**Not set up yet?** (`af` says E_NOT_SET_UP, or there is no `.venv` in this folder.) Tell the owner it takes about 5 minutes and 400 MB, then run
once in Bash `AF_NOPAUSE=1 cmd //c "${CLAUDE_SKILL_DIR}/setup.cmd"`, or in PowerShell `$env:AF_NOPAUSE=1; & "${CLAUDE_SKILL_DIR}\setup.cmd"`. It needs Python 3.12 or newer.

**"Show me the example"**: `af example`. It takes 5 to 20 minutes, so run it in the background and read its output. Then open the pictures it names at the end.

## Rules
1. **Be quick.** Start with route 1, always. Don't ask questions first, don't plan, don't read the docs folder for it. Say what you took for granted at the end.
2. **Never publish or upload anything.** AnimForge works offline. Uploading is the owner's own step.
3. **Never call a clip good from numbers.** Open its sheet (4 sides) before you show it.
4. **Never change the move to pass a check**, and never hide a failed one: name it.
5. Every change is a new version: `af versions <clip>`, `af restore <clip> <v>`. `af approve`, `--force` and `--owner` belong to the owner.

| Route | When | Your time budget |
|---|---|---|
| 1. A finished move | a slash, punch, slam, dash, parry, hit reaction, kick, walk, run, jump, pickaxe ... | under a minute |
| 2. New key poses | nothing in `af quick --list` fits (a wave, a throw, a spin kick) | 10 to 15 minutes |
| 3. Copy a video exactly | only when they ask for *the same move as in the video* | 20 minutes: say so first |

When the budget is used up, stop, show the best version and say in a line what is still wrong. The owner decides whether to go on.

## 1. A finished move (the normal way)
`af quick "a sword slash" --name <N>` does everything in one command: it picks the move and gives you its sheet, its video and its Roblox files. It is built, checked and filmed on the spot (10 to 40 seconds).

- **Every move gets the effects that fit it, without being asked**: a blade leaves a streak, a punch or kick bursts, a slam breaks the ground, a dash has wind and afterimages, a pickaxe
  throws chips, a gun flashes, feet raise dust. They are layered, balanced between small and big moves, and start about 0.1 seconds after the move does: do not add to them unasked. The owner's words choose the look: a colour (white, blue, red, fire, gold, green, purple, pink, ice, lightning, dark), "epic" (bigger),
  "clean" (only the streak and a small hit), "without effects". So pass their words on as they are; `--fx "ice"` when you want another look than the words say.
- The words do the work: "quick" / "slow", "heavy", "left", "horizontal". `--seconds 0.8` sets the length. `--like <name>` takes another one (`af quick --list`).
- **They gave a video, but only want such a move:** `--video <file>` (with `--start` / `--end` in seconds) takes the timing from it.
- A combo: one call per hit (SwordSlash, then SwordSwingAcross), each with its own `--name`.
- `NOT in this move: ...` in the output: tell the owner what is missing, or go to route 2.

Then open `sheet.png` once, show the owner `preview.mp4` (it shows the effects too, roughly as they look in the game), and give them the file behind `ROBLOX:`, `Out/<N>.rbxm`. Say: drag it anywhere into
Studio, press Play, pick the move in the panel. Done. No review, no approval round. Several moves in one file: `af dropin --clips <A>,<B> --name <N>`.
"A bit higher", "turn more": `af edit <clip> --info --frame 5`, then `af edit <clip> --frame 5 --joint RightShoulder --rotate 0,15,0 --ease out-cubic`, and `af bundle <clip>`.
"Another colour", "less smoke", "a bigger hit": [docs/EFFECTS.md](docs/EFFECTS.md).
These moves are the same ones as in the AnimationKit. It has 212, also for katana, spear, dagger, scythe, rapier and bow: point to it when they want one of those.

## 2. New key poses
1. Copy an example spec of this skill to `specs/<P>/<N>.json` in the AnimForge folder: `specs/Example/FrontKick.json` for a move without a weapon, `specs/Example/SwordSlash.json` with one. Change `id`,
   `name` and `prop` (`null` without a weapon), delete `reference`, `attributes` and `note` when they are there. Pose 5 to 9 keys: ready, wind-up, its hold (`"like"`), hit, follow-through,
   end. Under `rig` only keep what still fits your poses. Fields: [docs/SPEC.md](docs/SPEC.md).
2. **Drafts:** `af key specs/<P>/<N>.json --no-fix` takes about 15 seconds. LOOK at the sheet, fix the worst thing in the spec, again. Go for the look first, checks second.
3. **The final build:** `af key specs/<P>/<N>.json` (no `--no-fix`), 30 seconds to 2 minutes: use a 5-minute timeout. It mends wrists and small trembles itself. Three of these at most.
   All pairs that touch are in `Library/<P>/<N>/gates.json`. The warning about a beat sheet and the `next: af review` line are not for this route.
4. `af bundle <P>/<N> --suggest-sounds --fx "<their words>" --video` (`--fx white` when they said nothing about it). Show the owner `preview.mp4` and say which checks still fail. The effects are
   chosen by what the clip is called and tagged: name it after what it does (`SpinKick`, `FireballCast`, `Heal`).

Numbers that save builds:
- `legs.swing` is measured from the pelvis: lean the body back and the leg rises too. For kicks and knees set `"swing_legs": "posed"`, else R15's leg is pulled onto a foot path.
- A kick: thigh `swing` at most 60 with the knee bent, 85 to 90 when it is straight, `out` 4 to 8, body leaning back (`-10`, `-22`) at the hit, 5 or more frames to pull the leg back.
- R6 has no knees: tilt the body sideways (`side` about 9) in a key where the leg passes under it, else it scrapes over the floor.
- R15 fists up: `dir` [26, -12], `ext` 0.84, `elbow` [110, -35]. A smaller `ext` goes into the chest.
- The "weight" check wants the lowest hips at the hit, not in the wind-up.

## 3. Copy a video exactly
Say first: about 20 minutes, and `af quick --video` gives a *similar* move with its timing in seconds. The copy needs **one blocky R6 character**, whole, and a camera that
stands still ([docs/FILMING_TIPS.md](docs/FILMING_TIPS.md)). Of a real person or an R15 character only the timing can be used: route 1 with `--video`.
The oks in between are yours; the owner sees the result once, at the end. Every command prints the next one.

1. `af copy <video> --name <N> --type combat|tool|locomotion|emote [--prop Sword] [--start s --end s]` (1 to 2 minutes): frames, timing, camera, up to 10 key frames, zoomed
   pictures, and the list of who reads which. Open two of the pictures.
2. **Start all the readers it lists in one message**, as subagents, so that they work at the same time (2 minutes together). Each one gets: "Read <READER.md> and do exactly that for frames
   a and b", and your line about the figure: clothes and prints, which way it faces, on which side of the picture its RIGHT arm and leg are, which limb strikes. No subagents: read the frames yourself.
3. `af copy <job> --solve` (10 seconds). LOOK at the sheet, limb by limb. One that points another way than in the video: mend that frame's `marks_<f>.json`
   ([docs/MATCH.md](docs/MATCH.md)) and solve again. Everything under 3 px and pointing right: go on. Did a reader call a standing foot "up"? Mend `feet` there.
4. `af copy <job> --pose` (20 seconds): the clean key poses, a draft, and stills of the video beside R6 and R15. LOOK at the stills.
5. Mend `specs/Copy/<N>.json` where a limb looks different from the video or cuts into the body, then `af copy <job> --draft`. Four drafts at most, the worst thing first.
   [docs/CLEANUP.md](docs/CLEANUP.md) has the numbers. The video's move stays: a check that fails because the video does it is reported, not mended.
6. `af copy <job> --finish` (1 to 3 minutes, use a 5-minute timeout): the final build, the video beside the copy, the Roblox files. Show the owner that video, name the checks that still fail.

## Light mode, for a slow PC or a small Claude plan
`af mode light` (kept for this project; `af mode auto` goes back): one process at a time with low priority, smaller previews, at most 7 key frames and **one** reader, so less Claude usage too.
A PC with 4 threads or under 8 GB gets it by itself. In light mode do the reading yourself instead of starting a reader, and make two drafts at most. Finished moves stay as quick; a copy is a bit less exact.
Offer it when the owner says that the PC lags or that they run out of usage.

## Traps of blocky bodies
- An R6 arm is one stiff box. Rolled about its length, or swung across the chest, it cuts into the body: turn the chest more and the arm less.
- Toes turned out make the thighs meet. R6 legs have no knees: lower the hips only a little. The height is worked out for you
  (`"free_root": "y"`), forward and back is yours: a lunge of 0.5 studs also makes the body sink. `"yz"` can make the body jump.
- A wind-up needs an exact hold at its top: a second key with `"like": "f:<frame>"` and the tag `hold`.
- R15: give hanging arms a small bend and an `elbow` direction, or they look like sticks.

## More
| | |
|---|---|
| Poses, props, every field | [docs/SPEC.md](docs/SPEC.md) |
| Effects: colours, changing them, own ones, VFX Studio | [docs/EFFECTS.md](docs/EFFECTS.md) |
| Own sounds, playing clips in a game | [docs/SOUNDS.md](docs/SOUNDS.md), [luau/AnimForge/README.md](luau/AnimForge/README.md) |
| All commands, all errors | `af -h`, `af <command> -h`, `af errors` |
| In the browser, on this PC only | `af web --detach` |
| A test place for Studio (needs Rojo) | `af tester` |
