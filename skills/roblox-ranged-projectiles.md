---
id: roblox-ranged-projectiles
name: "Raycast Projectiles & Prediction"
category: "Combat & VFX"
tagline: "ScopedRay stepped trajectory simulation, barrel origin sanity validation, recoil/spread & pooled tracers."
mode: auto
builtin: true
enabled: false
---

# Raycast Projectiles & Prediction

## Core Rules
- Step shots mathematically per frame (`pos += vel * dt`, `vel += gravity * dt`) casting segment rays via `ScopedRay.segment(prev, next, ignore)` rather than unstable rigidbody spheres.
- Client spawns instant cosmetic tracer on click; **Server** enforces fire rate (`TokenBucket`), ammo count, muzzle distance sanity check (`(origin - head.Position).Magnitude <= 8`), and authoritative raycast damage.
- Recycle tracer meshes cleanly using `BoundedPool` with strict max distance/lifetime cleanup.

## Anti-Slop Rejection Gates
- Never blindly apply client-sent `hitTarget` / `damage`; always bound ray lengths and exclude dead/own character rigs.
