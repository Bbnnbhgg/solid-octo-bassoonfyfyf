---
id: animations-rigging-procedural
name: "KeyframeSequence, Rigging & Motion"
category: "Animations"
tagline: "Code-authored KeyframeSequence arcs, Pose curves, Motor6D C0/C1 preservation, keyframe markers & Studio playback."
mode: auto
builtin: true
enabled: true
---

# KeyframeSequence, Rigging & Motion

## Core Rules
- Author multi-beat `KeyframeSequence` + `Keyframe` + `Pose` animations with anticipation, fast active strike (`Cubic`/`Quad`), follow-through, and settle�never flat 2-keyframe snaps.
- Place `KeyframeMarker` events (`HitStart`, `HitEnd`, `Footstep`, `VFX`) and listen via `Track:GetMarkerReachedSignal(name)` instead of guessed `task.wait()` delays.
- Inspect R6/R15 joints with `RigMap` first; preserve rest `Motor6D.C0`/`C1` offsets and drive spring sway/bob/tilt via `CriticalSpring` smoothly.

## Anti-Slop Rejection Gates
- Zero robotic constant-speed swings, zero foot sliding (tie walk cycle cadence to horizontal speed), and full track teardown on unequip/death.
