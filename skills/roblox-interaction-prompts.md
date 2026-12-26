---
id: roblox-interaction-prompts
name: "ProximityPrompts, Doors & World UI"
category: "Gameplay"
tagline: "Line-of-sight ProximityPrompts, smooth Tweened Motor6D doors/chests & server interaction distance validation."
mode: auto
builtin: true
enabled: false
---

# ProximityPrompts, Doors & World UI

## Core Rules
- Configure `ProximityPrompt` intentionally (`MaxActivationDistance = 8..11`, crisp `ObjectText` + `ActionText`, `RequiresLineOfSight = true`).
- Verify every `Triggered(player)` on the **server**: living character, distance `<= MaxActivationDistance + 4`, per-player `TokenBucket` cooldown, and valid world state.
- Swing doors/chests cleanly with tweened `Motor6D` / anchored `CFrame` interpolation instead of jittery constraint hinges.

## Anti-Slop Rejection Gates
- Never trigger pickups or rewards without server distance/state validation.
