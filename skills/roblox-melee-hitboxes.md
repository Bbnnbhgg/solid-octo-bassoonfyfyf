---
id: roblox-melee-hitboxes
name: "Server Melee Hitboxes & Parry"
category: "Combat & VFX"
tagline: "Zero-trust GetPartBoundsInBox spatial queries, AttackWindow timing, frontal parry dot checks & knockback."
mode: auto
builtin: true
enabled: false
---

# Server Melee Hitboxes & Parry

## Core Rules
- Client plays immediate animation + sends swing trigger; **Server** validates cooldown (`TokenBucket`), swing window (`AttackWindow`), max reach distance, and runs `workspace:GetPartBoundsInBox(cf, size, params)` deduplicating hit Humanoids.
- Evaluate frontal block/parry server-side via timestamp (`0.18s..0.28s` parry window) + facing vector dot check (`look:Dot(toAttacker) > 0.25`) so backstabs bypass frontal guard.
- Compute all damage, poise break, and knockback strictly on the server from weapon config tables.

## Anti-Slop Rejection Gates
- Never grant client `Touched` damage authority; verify every handler with `analyze_luau`.
