---
id: security-datastore-trading
name: "Security, DataStore & Dupe-Proof Trade"
category: "Scripting"
tagline: "Remote typeof/Finite validation, TokenBucket rate limits, atomic UpdateAsync, ProcessReceipt idempotency & RevisionTrade."
mode: auto
builtin: true
enabled: true
---

# Zero-Trust Security, DataStore & Trading

## Core Security Rules
- **Remote Handlers:** Check `typeof(player) == "Instance" and player:IsA("Player")`, validate every argument with `Finite.number/integer/vector/id`, verify server ownership/range, and throttle via `TokenBucket`. NEVER trust client currency, damage, price, or inventory grants; NEVER call `InvokeClient()`.
- **Persistence:** Use atomic `UpdateAsync` with schema versioning, `BindToClose` save flush, and `pcall` exponential backoff. Avoid `SetAsync` over active player sessions.
- **Trading & Receipts:** Lock trades via `RevisionTrade` (resetting both confirmations on any mutation) before single atomic server ledger swap. Confirm `ProcessReceipt` durable grant BEFORE returning `PurchaseGranted`.

## Anti-Slop Rejection Gates
- Zero `loadstring`, zero numeric `require(id)`, zero unvalidated remotes; audit all server scripts with `analyze_luau`.
