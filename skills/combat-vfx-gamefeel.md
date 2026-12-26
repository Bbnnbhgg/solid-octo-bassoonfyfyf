---
id: combat-vfx-gamefeel
name: "Combat Juice, VFX & Game Feel"
category: "Combat & VFX"
tagline: "Telegraph -> Strike -> Hitstop impact cadence, BoundedPool VFX recycling, trails, shockwaves & layered SFX."
mode: auto
builtin: true
enabled: true
---

# Combat Juice, VFX & Game Feel

## Core Rules
- Break every attack into 3 clear beats: **Windup Telegraph** (tint flash + whoosh SFX) -> **Active Swing** (`Trail` + slash arc) -> **Hit Impact** (`25..55ms` local hitstop/camera kick + `ParticleEmitter:Emit(n)` burst + expanding shockwave ring + layered hit SFX).
- Pool all transient impact meshes/parts locally via `BoundedPool` (`Anchored = true`, `CanCollide = false`, `CanQuery = false`). Keep VFX strictly client-rendered from server hit replication!
- Keep center crosshair/target silhouette legible: never fill screen with giant opaque smoke spheres or unrequested Roblox Materials.

## Anti-Slop Rejection Gates
- Zero `Instance.new` debris storms without pooling; zero server-created particle tweens.
