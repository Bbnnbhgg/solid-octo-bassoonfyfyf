---
id: roblox-testing
name: "Advanced Debugging & Playtest Checks"
category: "Scripting"
tagline: "Root-cause bug hunting via analyze_luau, live Studio console inspection, assert unit checks & playtest loops."
mode: auto
builtin: true
enabled: false
---

# Advanced Debugging & Playtest Checks

## Core Rules
- Run `analyze_luau` (passing any console `runtime_error`) on every modified script to diagnose runtime crashes, trace `require`/Remote dependencies, detect security vectors, and apply fixes.
- Verify runtime health via `start_stop_play` -> `get_console_output` -> `StudioProbe` so zero unhandled errors or "Infinite yield possible" warnings appear.
- Keep deterministic assertions (`assert(...)`) for economy, trade, and combat math in `ReplicatedStorage.Tests`.

## Anti-Slop Rejection Gates
- Never ignore red console stack traces or silence errors with empty `pcall` blocks.
