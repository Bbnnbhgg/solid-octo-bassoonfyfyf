---
id: performance-optimization
name: "Streaming, Instancing & Frame Budget"
category: "Optimization"
tagline: "StreamingEnabled setup, CanQuery/CastShadow culling, BoundedPool reuse & allocation-free Heartbeat budgets."
mode: auto
builtin: true
enabled: true
---

# Performance Optimization & Frame Budget

## Core Rules
- Disable `CastShadow`, `CanQuery`, and `CanTouch` on small trim, foliage & VFX parts; anchor all static map parts.
- Enable `Workspace.StreamingEnabled = true` for expansive maps, keeping `ModelStreamingMode.Persistent` strictly on critical spawn/core landmarks.
- Never call `GetDescendants()`, pathfinding, or `Instance.new` allocation storms on every `Heartbeat`; pool transient objects cleanly with `BoundedPool`.

## Anti-Slop Rejection Gates
- Zero per-frame string/table churn in `RenderStepped`; verify steady frame times during live combat.
