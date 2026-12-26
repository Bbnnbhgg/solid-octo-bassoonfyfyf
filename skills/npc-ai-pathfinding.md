---
id: npc-ai-pathfinding
name: "NPC Boss AI & Pathfinding"
category: "Gameplay"
tagline: "Throttled PathfindingService repathing, telegraphed boss attacks, LOS aggro & strict server network ownership."
mode: auto
builtin: true
enabled: true
---

# NPC Boss AI & Pathfinding

## Core Rules
- Drive enemies via clean per-rig state machines (`Idle` -> `Chase` -> `Telegraph` -> `Attack` -> `Recover` -> `Dead`) managed inside `CleanupScope`.
- Throttle `PathfindingService:CreatePath()` recomputes (`0.35s..0.6s` cooldown or target delta `> 5` studs), handle `Path.Blocked`, and NEVER recalculate paths per `Heartbeat`.
- Keep NPC/Boss `HumanoidRootPart:SetNetworkOwner(nil)` server-owned so exploiters cannot freeze or fling enemies.

## Anti-Slop Rejection Gates
- Zero client-owned enemy physics; clean up NPC connections and ragdoll debris cleanly on death.
