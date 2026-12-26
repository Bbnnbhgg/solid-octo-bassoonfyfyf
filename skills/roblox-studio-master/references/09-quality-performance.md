# Quality and Performance (Engines 41-45)

## Engine 41 - Debugging
Procedure, in order:
1. Reproduce reliably. Write the exact steps.
2. Read the Output: the **first** error matters, later ones are often consequences.
3. Isolate the layer: asset -> load -> data -> logic -> replication -> UI.
4. Add targeted `print`/`warn` with the values (not "here"). Use breakpoints in Studio for logic.
5. Change one thing, retest.

Common causes:
| Symptom | Likely cause |
|---|---|
| `attempt to index nil` | Instance not loaded yet (use `WaitForChild` with timeout) or wrong path |
| Works in Studio, not in game | Client/server mismatch, StreamingEnabled, or a property only replicated later |
| Event fires twice | Connection created more than once (re-run of setup, respawn) |
| Code stops silently | Error inside a spawned thread or a yield in an event |
| Values differ between players | Client-side state that the server does not know about |
Do not "fix" by deleting and rebuilding something you have not inspected.

## Engine 42 - Testing and QA
- Test modes: Play (client+server), Run (server only), Team Test and local server with multiple clients for multiplayer bugs.
- Gate cheat/debug remotes behind a Studio check or an allowlist; never leave them on in production.
- Put logic in pure ModuleScripts (no Instances) so it can be unit-tested (TestEZ or Jest-Lua).
- Regression checklist per release: join/leave, death/respawn, data save/load, purchase flow, mobile UI, two players interacting.
- Test failure paths: DataStore down, remote spam, player leaves mid-action.

## Engine 43 - Performance
- Measure first: MicroProfiler (Ctrl+F6), Script Performance, the Developer Console (F9), and Stats.
- Avoid per-frame allocation (new tables, strings, Vector3 churn) in hot loops. One central `Heartbeat` loop beats hundreds of separate ones.
- Always disconnect connections and destroy instances you no longer need; check for leaks by watching Memory over time.
- Don't call `GetChildren`/`GetDescendants` or `FindFirstChild` repeatedly in loops; cache.
- Reduce part count, set `CastShadow=false` on tiny details, use `RenderFidelity` and `CollisionFidelity`, and anchor what you can.
- Pool frequently created objects (projectiles, VFX).
- Test on a low-end phone profile, not only your PC.

## Engine 44 - Streaming and Network Bandwidth
- `Workspace.StreamingEnabled` loads parts near the player. Design with it on: don't assume distant instances exist; use `WaitForChild` or `ModelStreamingMode` (Persistent/Atomic) for important models.
- Reduce remote traffic: batch, send deltas, avoid per-frame remotes, use `UnreliableRemoteEvent` for cosmetic streams.
- Attributes replicate small state cheaply; avoid many `ValueObject`s.
- Keep server physics ownership sensible so large unanchored assemblies do not flood the network.
- Watch the Network section of the MicroProfiler/Stats for send/receive spikes.

## Engine 45 - Code Review and Refactor
Review checklist:
- Security: any remote without validation? Any client-trusted number?
- Leaks: connections, tweens, instances, threads not cleaned up?
- Types: `--!strict` clean? Unsafe `Instance?` use?
- Errors: `pcall` around DataStore/HTTP/Marketplace? Retry?
- Structure: duplicated logic, magic numbers (move to config), long functions.
- Readability: names, comments for the why, small modules.
Rules: refactor and add features in separate changes; keep diffs small; run the same test before and after.
