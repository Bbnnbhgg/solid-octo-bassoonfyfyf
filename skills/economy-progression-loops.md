---
id: economy-progression-loops
name: "Economy Curves & Leaderboards"
category: "Gameplay"
tagline: "Balanced source/sink pacing curves, UpdateAsync wallets, OrderedDataStore top boards & unified number formatting."
mode: auto
builtin: true
enabled: true
---

# Economy Curves & Leaderboards

## Core Rules
- Balance currency inflow/outflow cleanly (`baseCost * growth ^ level`); prevent sudden soft-locks or runaway integer overflow.
- Store balances strictly server-side (`UpdateAsync`), mirror read-only `leaderstats`/`Attributes` cleanly to HUDs, and throttle `OrderedDataStore` writes (`>= 60s`).
- Share one clean number formatter (`1.25K`, `4.2M`) across all Shop/HUD labels.

## Anti-Slop Rejection Gates
- Validate every currency mutation with `Finite.integer`; never trust client-provided prices or reward amounts.
