# AnimForge, a skill for Claude Code

Ask Claude for a move and it makes a Roblox animation, for R6 and R15, **with the effects that belong to it**: the streak behind a sword, the burst of a punch, the ground that breaks
under a slam, dust, sparks, camera shake and sounds. It works on your own PC and never uploads anything.

## Install (once, about 5 minutes)
You need Windows 10 or 11, [Claude Code](https://code.claude.com) and Python 3.12 or newer from python.org (tick "Add python.exe to PATH").

1. Copy the folder `animforge` into a skills folder:
   - for all your projects: `%USERPROFILE%\.claude\skills\` (paste that into the Explorer's address bar; make the folder `skills` if it is not there)
   - for one project: `<your project>\.claude\skills\`
2. Double-click `setup.cmd` in the copied folder. It makes a folder `.venv` in there (about 400 MB). Nothing else on the PC changes.
   Do this after copying: a `.venv` that was moved does not work.
3. Open Claude Code in your project (in a session that was already open: type `/reload-skills`).

## Use
Say **"make me a sword slash"**. A minute or two later you have a video of it and one file for Roblox. More like that: "a quick punch", "a kick", "a heavy sword slam",
"a dash to the left", "a hit reaction", "a run". Claude starts from 37 finished moves and changes the speed; then say what should be different.

**Effects** come with every move. Say a colour or a kind: "a **blue** sword slash", "a **fire** punch", "an **ice** slam", "a **lightning** dash" (also red, gold, green, purple, pink, dark).
"**Epic**" makes them bigger, "**clean**" keeps only the streak and a small hit, "**without effects**" leaves them out.

| You ask for | It takes about |
|---|---|
| a move that is in the list | 1 to 3 minutes |
| a move that is not in the list (a wave, a spin kick) | 10 to 15 minutes, and it is rougher |
| exactly the move of your video | 30 to 60 minutes |

Want to see how a video is copied? Say **"show me the AnimForge example"** (5 to 20 minutes).

Everything lands in a folder `AnimForge` in your project. The file for Roblox is `AnimForge\Out\<name>.rbxm`.

## Film it right (only to copy a video)
A camera that stands still, the whole body in the picture, one move, a **blocky R6 character**. More: `docs\FILMING_TIPS.md`. Only use videos you
may use.

## Into Roblox
1. Drag `AnimForge\Out\<name>.rbxm` anywhere into Studio and press **Play**. A small panel lets you try the move, its colours and slow motion. (The panel only shows in Studio.)
   A second move: drag its file in too, they join by themselves.
2. In your own script, on the client or the server:
   ```lua
   local AnimForge = require(game.ReplicatedStorage:WaitForChild("AnimForge"):WaitForChild("Runtime"))
   AnimForge.Equip(character, "SwordSlash")                       -- the tool of that move into the hand (on the server)
   AnimForge.Play(character, "SwordSlash", { Theme = "blue" })
   ```
3. **Before you publish:** a live game only plays animations that are uploaded. In the Explorer open `AnimForge > Bundles > <name>`, right-click `R6` and `R15`, *Save to Roblox*, and put the
   two ids on the folder `<name>` as attributes `AnimationId_R6` and `AnimationId_R15`. (We did not test the upload.) The effects need no upload.

More, such as effects only when your game says that the hit counted: `luau\AnimForge\README.md`. Your own tool in the hand must hang on a `Motor6D` named like the prop's part (`Handle`), or it stays still.
Only the movement, without anything else: `AnimForge\Out\Bundles\<name>\R6.rbxmx` and `R15.rbxmx`.

## What it can't do
- **The fast way does not invent moves.** It takes one of the finished moves (they are also in the AnimationKit) at the speed you want. Two people who ask for
  "a sword slash" get the same slash. For your own version, say what to change.
- **Copying a video is slow.** Claude reads the corners of the figure off 5 to 10 pictures and then cleans up the poses. It costs a good part of your Claude usage.
- **Real people and R15 characters in the video:** only their timing is used. Claude makes up the poses.
- **A move that is not in the list** gets new key poses from Claude: rougher, look at it well.
- **Several moving figures or a moving camera** can confuse it. Cut or crop the video first.
- Pets and other bodies: no.
- **The video shows the effects roughly.** In Studio they are smoother and lit. How they look on a phone was not checked.
- **"All checks passed" does not mean "looks good".** Watch the clip before you use it.
- It was tested on one Windows 11 PC. macOS and Linux: it does not work there.
- No upload, no Eclipse or Moon Animator files, no updates, no support.

To remove it: delete the folder `animforge` from your skills folder. Your clips stay in your project.
