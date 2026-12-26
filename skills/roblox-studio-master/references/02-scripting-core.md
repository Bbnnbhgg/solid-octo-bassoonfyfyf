# Scripting Core (Engines 6-10)

## Engine 6 - Luau Fundamentals and Style
- Start files with `--!strict`. Annotate function parameters and returns; type your data tables with `type` aliases.
- Use `task.wait`, `task.spawn`, `task.delay`, `task.defer`. Do not use the old `wait`, `spawn`, `delay`.
- `local` everything. No `_G`, no `shared`. Share code through ModuleScripts.
- Narrow `Instance?` results with `if not x then return end` before using them. Use `:FindFirstChild` for optional objects and `:WaitForChild(name, timeout)` for required ones, always with a timeout on the server too.
- Generalized iteration: `for key, value in tbl do`. Use `ipairs` only when order matters.
- Wrap anything that can fail or yield unexpectedly (DataStore, HTTP, Marketplace) in `pcall`.
- Names: PascalCase for modules/classes, camelCase for locals/functions, UPPER_SNAKE for constants.

## Engine 7 - Module Architecture
- One responsibility per ModuleScript. Return a table. Keep side effects out of `require`.
- Pattern: `Service.Init()` (wire up, no cross-service calls) then `Service.Start()` (begin running). A bootstrap script calls them in order.
- Avoid circular requires by passing dependencies in or using a small signal/event module.
- Tag objects with CollectionService and attach behaviour with one manager per tag instead of one script per object.
- Rojo/Wally/Selene/StyLua are optional but recommended for projects with more than a few systems.

## Engine 8 - Remotes and Networking
- RemoteEvent for one-way messages, RemoteFunction only for client->server requests. Never `InvokeClient`: a client can hang the server thread.
- UnreliableRemoteEvent for high-frequency cosmetic data (aim direction, effects). Never for anything that must arrive.
- Keep payloads small: ids and numbers, not whole tables of instances. Send one message per action, not per frame.
- Put all remotes in one folder and wrap them in a module so names are not scattered strings.
- Every server handler starts with validation (Engine 9).

## Engine 9 - Server Authority and Security
- Treat every remote argument as hostile. Check: type, range, finiteness (`x == x` and not `math.huge`), table shape, string length.
- Check state: is the player alive, in the right mode, owns the item, off cooldown, close enough?
- The client **requests**; the server **decides** damage, currency, drops, inventory, purchases and teleports.
- Rate-limit per player per remote (token bucket). Drop and log, do not error.
- No `loadstring`. No secrets in client-visible places. Never use a `Player` object or name sent by the client as proof of identity; use the `player` argument the server receives.
- Compare positions and timing on the server before trusting a hit.

## Engine 10 - Data Persistence
- Use `DataStore:UpdateAsync` for read-modify-write. Wrap every call in `pcall` with retry and exponential backoff.
- Load once on join, keep the profile in server memory, save on leave, on an autosave interval and in `game:BindToClose`.
- Session locking so two servers cannot write the same player at once (a library like ProfileStore handles this, or implement a lock field).
- Version your schema (`dataVersion`) and migrate old data on load. Provide defaults for every field.
- Save plain data only (numbers, strings, booleans, simple tables), never Instances. Mind request budgets and the 4 MB value limit.
- Do not save on every change. Never wipe a profile on a failed load: kick or retry instead.
- Test with a separate DataStore name in Studio and make sure Studio API access is enabled in Game Settings.
