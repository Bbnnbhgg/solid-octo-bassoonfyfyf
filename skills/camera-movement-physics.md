---
id: camera-movement-physics
name: "Camera, Dash Physics & Feel"
category: "Gameplay"
tagline: "Critically damped camera springs, LinearVelocity dashes with i-frames, dynamic FOV curves & input buffering."
mode: auto
builtin: true
enabled: true
---

# Camera, Dash Physics & Feel

## Core Rules
- Drive dashes/knocks with `LinearVelocity` + `AlignOrientation` scoped to an `Attachment` (NEVER deprecated `BodyVelocity`/`BodyGyro`) and destroy cleanly via `CleanupScope`.
- Add `~150ms` input buffering + `~110ms` coyote grace window so combat/parkour inputs feel hyper-responsive; authorize i-frames/stamina on the server (`AttackWindow`).
- Step camera kick, landing punch, and sprint/dash FOV transitions (`70 -> 82`) via `CriticalSpring.step` inside `BindToRenderStep` (`Camera + 1`), clamping pitch safely.

## Anti-Slop Rejection Gates
- Zero stuck `CameraType.Scriptable` after death/respawn; zero unbounded `dt` multipliers; never trust client `WalkSpeed` authority.
