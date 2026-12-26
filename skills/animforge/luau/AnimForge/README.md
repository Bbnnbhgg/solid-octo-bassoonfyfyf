# AnimForge runtime (Luau)

Plays AnimBundles (made by `af bundle <clip>`) in a Roblox game: the animation through the character's Animator, its
markers, and its sound and VFX events, on R6 and R15, server and client.

## Install in a game

**The easy way:** drag `Out\<Name>.rbxm` (made by `af quick`, `af bundle` or `af dropin`) anywhere into Studio and press Play. It holds everything below and moves itself to
`ReplicatedStorage.AnimForge` when the game starts; a second file joins the first. The panel for trying the moves (`Demo`) only shows in Studio; delete it when you like.

By hand (Rojo and so on):

1. This folder as a ModuleScript named `Runtime` (init.luau = the module, the other files its children) in a Folder `ReplicatedStorage.AnimForge`.
   Rojo: `"Runtime": { "$path": ".../luau/AnimForge" }`.
2. Each `Out\Bundles\<Name>.rbxm` into `ReplicatedStorage.AnimForge.Bundles` (a Folder); the tools into `ReplicatedStorage.AnimForge.Props`.
3. Optional: `AnimForge.VFX` (own effects, they win over the built-in ones) and `AnimForge.Pictures` (own pictures): [docs/EFFECTS.md](../../docs/EFFECTS.md).
4. Call `require(ReplicatedStorage.AnimForge.Runtime).Start()` once on the server and once on every client (`luau/boot/Server.server.luau` and
   `Client.client.luau` do that). `Play` also starts it.

**Animation ids.** AnimForge never uploads. In Studio a bundle plays from a temporary id
(`KeyframeSequenceProvider:RegisterKeyframeSequence`, Studio only). For a live game the owner uploads the KeyframeSequence
personally and sets the attribute `AnimationId_R6` / `AnimationId_R15` (or `AnimationId`) on the bundle's Folder; that id then
always wins. Without one a live game cannot play the bundle (`Play` warns once and returns nil).

## API

```lua
local AnimForge = require(ReplicatedStorage.AnimForge.Runtime)
local handle = AnimForge.Play(character, "SwordSlash", { Speed = 1.2 })
```

| | |
|---|---|
| `AnimForge.Play(character, name, opts?) -> handle?` | opts: `Speed` (1, 0..10), `Fade` (0.1), `Weight` (1), `Loop` (the bundle's), `Priority` (Enum or name), `Sounds` (true), `VFX` (true), `Theme` (the effects' colour: white, blue, red, fire, gold, green, purple, pink, ice, lightning, dark), `Replicate` (true). nil + one warning when it cannot play (no bundle, no rig, no id, no Animator) |
| `handle:Stop(fade?)`, `handle:Destroy()` | stops; ends the play's trails; tells the other clients |
| `handle:Adjust(speed)` / `handle:Adjust({ Speed, Weight, Fade })` | also re-times the other clients' events |
| `handle.Ended:Connect(fn(reason))` | `finished`, `stopped`, `replaced` (same bundle again on that character), `removed` (character left the game), `interrupted` (a looped track stopped by something else), `failed` |
| `handle.Marker:Connect(fn(name, value))` | every marker, on the server too (hit detection on `Hit`) |
| `handle:GetTimePosition()`, `handle:IsPlaying()`, `handle.Track`, `.Name`, `.Character`, `.Rig`, `.Speed`, `.Key` | |
| `AnimForge.Stop(character, name?, fade?) -> n` / `AnimForge.Playing(character)` | |
| `AnimForge.Preload(character, names?, timeout?, theme?)` | loads the tracks (waits for `Length > 0`, max 3 s) and pools the sounds and VFX |
| `AnimForge.Get(name)` / `AnimForge.List()` | a bundle's data (`Name, Data, Sound, VFX, Prop, Rigs[rig] = {Sequence, Length, Loop, Markers}`) / every bundle name |
| `AnimForge.SetSoundProvider(p)` / `SetVFXProvider(p)` | nil = back to the built-in one; a table that is not a provider is refused with a warning |
| `AnimForge.Equip(character, name)` / `Unequip(character, name?)` | the tool (`"Blade"`), or the tool of a move (`"SwordSlash"`), into the hand on Motor6Ds; call it on the server |
| `AnimForge.Impact(character, name, position?)` | the hit effects of a move, when your game says that the hit counts (on the server: every client sees it). Turn the automatic ones off with `SetEnabled("Hits", false)` on every client |
| `AnimForge.Burst(effect, cframe, { Theme, Strength })` | one effect by itself, anywhere (clients): `Burst("Explosion", CFrame.new(0, 5, 0), { Theme = "blue" })` |
| `AnimForge.ExportVFX(theme?, names?)` | the built-in effects as normal instances in `AnimForge.VFX`, to change them with VFX Studio or by hand (Studio's command bar) |
| `AnimForge.SetEnabled("Sounds"\|"VFX"\|"Hits", on)`, `IsEnabled` | this machine only (a settings menu) |
| `AnimForge.SetTimeScale(scale)` | effects in slow motion, on this machine; play the animation with the same `Speed` |
| `AnimForge.SetQuality(1\|2\|3)` | quality tiers: shake x0.5/0.8/1, particle counts x0.35/0.65/1, emitter Priority up to 1/2/3 |
| `AnimForge.Fired:Connect(fn(info))` | every event this client plays: `{Character, Bundle, Marker, Kind = "sound"\|"vfx", Event}` |
| `AnimForge.Played:Connect(fn(handle))` | every play that starts here (own or followed) |

## How a play works

- R6 or R15 from `Humanoid.RigType`; one AnimationTrack per Animator and bundle, cached (no 256-track build-up).
  Replaying a bundle restarts its track (`replaced`). Markers come from `GetMarkerReachedSignal` (connected once per
  track); a marker at frame 0 is fired at start.
- Sounds and VFX play on clients only. A client playing its own character tells the server (`Net.luau`: only its own
  character, bundles that exist, finite speed 0..10, 15 messages/s, server clock), which tells the other clients; a server
  play tells every client. Followers fire the same events on the bundle's marker times by the server clock
  (`Timeline.luau`) while the animation itself replicates through the Animator; late joins skip events older than 0.25 s.
- Studio without uploaded ids: temporary ids do not replicate, so a follower plays the animation itself on that character
  (and the server, for its own plays, keeps only the clock: `handle.Marker` still fires there).
- Everything ends when the character leaves the game; trails end on their `until` marker or with the play.

## Providers

`SoundProvider.luau` and `VFXProvider.luau` hold the contracts (`Play`, optional `Preload` and `Stop`; called on clients
only, through pcall). Connecting a real SFX library: `docs/SOUNDS.md` in the AnimForge folder.

- `BuiltinSounds.luau`: the Roblox install's own files (`rbxasset://sounds/...`): footstep = action_footsteps_plastic
  (4 steps, one region at a time, L/R alternate), whoosh = action_jump (pitched down), impact = impact_explosion_03 (first
  0.6 s, quiet, pitched up, faded), thud = action_jump_land. Pooled per part, 3D on the event's part or 2D.
- `VFXProvider.Builtin`, client only. What each event becomes: `effect` / `ground` = a stack of particle layers, a light, rock chips and cracks (`Effects.luau`, `Chunks.luau`) from the recipe
  of that name, or your own effect of that name in `AnimForge.VFX` (played like VFX Studio's own script: EmitDelay, EmitDuration or Emit(EmitCount), Priority); `trail` = a streak
  of 7 to 10 bands of Beams along the smooth curve that comes with the bundle (`path` in its data; without one it is laid through the places the blade, hand or foot passes), and with more than 3 or 6
  streaks at once each has fewer bands (`Ribbons.luau`); any event except `trail` can have a `delay`; `impact_frame`, `flash`, `fov`, `ghosts`, `tracer` = `Screen.luau`; `shake` = `Shake.luau`,
  summed sines that decay, undone before the camera scripts run each frame; `hitstop` slows that one track for a moment.
  Everything is pooled at Preload. Screen effects reach the player who plays the move and players within `near` studs only.

## Files

`init.luau` API, `Plays.luau` plays and handles, `Bundles.luau` registry and ids, `Parts.luau` logical parts, `Equip.luau` tools in the hand, `Net.luau` remote, `Timeline.luau`
clock-driven markers, `Signal.luau`, `SoundProvider.luau`, `BuiltinSounds.luau`, `VFXProvider.luau`, `Effects.luau`, `Ribbons.luau`, `Chunks.luau`, `Screen.luau`, `Shake.luau`,
`Recipes.luau` (written by `python -m animforge.bundle.recipes`). Checked offline with `python -m animforge.bundle.luau_check`.

## What was tested, and what was not

In Studio on one PC (23 Dec 2026): all 37 moves with their effects on an R15 avatar, ten of them on an R6 body, all colours on the slash, plays from the server, `Impact`, `Burst`, `ExportVFX`,
`SetEnabled`, `Stop`, two drop-in files that join, 12 characters fighting at once (82 frames a second there, 131 when they stand still).
Not tested: a published game with uploaded ids, two real players, phones, avatars of unusual sizes.
