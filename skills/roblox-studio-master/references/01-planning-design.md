# Planning and Design (Engines 1-5)

## Engine 1 - Game Design Document
- One page first: fantasy (one sentence), target player, session length, 3 design pillars, core loop, win/lose, monetization stance.
- Scope tiers: **Slice** (one playable loop) -> **Alpha** (all systems, rough) -> **Live** (content + polish).
- Systems list: name, purpose, owner (client/server), dependencies, risk.
- Cut list written up front: what is explicitly NOT in v1.
- Output: GDD.md with the sections above. No lore dumps.

## Engine 2 - Core Loop and Progression
- Loop = action -> reward -> upgrade -> harder action. Draw it in one line before building anything.
- Time to first reward under 60 seconds; time to first "I want to play again" under 5 minutes.
- Progression curves: pick linear, polynomial or exponential on purpose and write the formula. Add a soft cap or prestige before the curve breaks.
- Retention hooks: daily reward, streak, unlock schedule, social goal. One or two, not eight.
- Fighting/arena games: character select -> match -> result -> reward -> unlock. Per-character moves live in data, not in code branches.

## Engine 3 - Systems Architecture
- List systems, then draw boundaries: each system owns its state; others read through a public API.
- Server owns truth (health, currency, inventory, match state). Client owns presentation (UI, VFX, camera, input).
- Layout: `ServerScriptService/Server`, `ReplicatedStorage/Shared`, `StarterPlayerScripts/Client`. Data-driven configs in Shared.
- Communication: Remotes for client<->server, BindableEvents or signal modules inside one side.
- Write the dependency order before coding so there are no circular requires.

## Engine 4 - Economy and Monetization Design
- Map **sources** (where currency enters) and **sinks** (where it leaves). If sources beat sinks, inflation follows.
- Soft currency earned by play; premium currency bought with Robux. Keep conversion rules simple.
- Price ladder with an obvious best value; avoid pay-to-win in competitive modes (cosmetics, convenience, boosts with caps).
- Model it in a spreadsheet: hours to unlock each tier for free vs paid.
- Real-money items must be granted server-side only (see Engine 48).

## Engine 5 - Scope and Roadmap
- Build a **vertical slice** first: one character, one map, one loop, end to end.
- Milestones sized in days, each ending with something playable and testable.
- Definition of done per feature: works in 2-player test, no errors in Output, no client trust, documented.
- Work in small steps. Finish and verify one system before opening the next.
- Keep a visible TODO and a "parked ideas" list so scope creep has somewhere to go.
