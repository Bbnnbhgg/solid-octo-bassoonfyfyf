---
id: luau-architecture-networking
name: "--!strict Luau Architecture"
category: "Scripting"
tagline: "Clean Service/Controller split, typed Remote wrappers, CleanupScope lifecycles & modern task scheduler APIs."
mode: auto
builtin: true
enabled: true
---

# --!strict Luau Architecture & Networking

## Core Rules
- Open every script/module with `--!strict` and export explicit `export type ...` schemas.
- Isolate layers cleanly: `ServerScriptService.Services` (authoritative game state), `ReplicatedStorage.Shared` (shared types, constants, `Remotes`), `ReplicatedStorage.Modules` (libraries), `StarterPlayerScripts.Controllers` (UI/camera/input).
- Use modern Luau (`task.spawn`, `task.defer`, `task.wait`, `task.delay`, `table.clear`, `table.clone`)�NEVER legacy `wait()`, `spawn()`, `delay()`.
- Always pass timeouts on `:WaitForChild("Name", 5)` and track every `.Connect()` inside `CleanupScope`.

## Anti-Slop Rejection Gates
- Zero giant mixed files combining UI + DB + combat; zero client modules requiring `ServerStorage`; verify every script with `analyze_luau`.
