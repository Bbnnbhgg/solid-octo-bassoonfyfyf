---
id: roblox-rojo-projects
name: "Rojo & Project Tree Hygiene"
category: "Scripting"
tagline: "Clean default.project.json hierarchy, .server.luau/.client.luau/.luau naming & acyclic module dependencies."
mode: auto
builtin: true
enabled: false
---

# Rojo & Project Tree Hygiene

## Core Rules
- Follow strict script suffixes: `*.server.luau` (Server), `*.client.luau` (Client), `*.luau` (ModuleScript), `init.luau` (Folder module).
- Keep `default.project.json` clean across `ServerScriptService`, `ReplicatedStorage`, `StarterPlayer`, and `StarterGui`. Prevent circular `require` graphs using `analyze_luau` dependency tracing.

## Anti-Slop Rejection Gates
- Zero duplicate stale scripts left in `Workspace` or `Lighting`.
