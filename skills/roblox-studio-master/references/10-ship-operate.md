# Ship and Operate (Engines 46-50)

## Engine 46 - Publishing
- Game Settings: name, description, genre, devices, max players, avatar type (R6 or R15), Studio API access, security (HTTP requests only if needed).
- Complete the experience questionnaire/age guidelines honestly; make a real icon and thumbnails.
- Publish to a private/test place first, run the checklist, then publish to the live experience.
- Keep versions: use version history, name releases, and write a changelog entry for each.
- Pre-launch checklist: no debug remotes, no test data, data save works, mobile UI OK, Output has no errors on a fresh join.

## Engine 47 - Analytics
- Decide the questions first: Do players finish the tutorial? Do they come back on day 1 and day 7? Where do they quit? What do they buy?
- Use Creator Hub analytics for the standard dashboards. For custom events and funnels, use `AnalyticsService` (economy, funnel and custom events; confirm the current API in the docs).
- Log events with small, stable names and few properties; never log personal information.
- Review after every update; compare before/after, not just totals.

## Engine 48 - Monetization Implementation
- **Game passes:** check ownership with `MarketplaceService:UserOwnsGamePassAsync` inside `pcall`, cache the result per player, prompt with `PromptGamePassPurchase`, and listen to `PromptGamePassPurchaseFinished` to grant immediately.
- **Developer products:** set `MarketplaceService.ProcessReceipt` once. Grant the item, **save it**, then return `Enum.ProductPurchaseDecision.PurchaseGranted`. Make it idempotent with `receiptInfo.PurchaseId` so a retry never grants twice. Return `NotProcessedYet` if anything fails.
- Subscriptions and Premium benefits have their own APIs; check the docs for the current methods.
- Never grant paid items from a client request. Test in Studio with the test purchase flow, and keep a log of every grant.

## Engine 49 - Anti-Exploit and Moderation
- Server-side checks over client detection: validate remotes (Engine 9), sanity-check speed/teleports from server position changes, check cooldowns and ranges.
- Avoid single-trigger punishments; lag causes false positives. Log first, act on repeated evidence.
- Use `Players:BanAsync` and your own ban/flag records for confirmed abuse. Provide a way for players to report.
- Do not trust client-reported time, position or hit results.
- Keep an audit log for economy changes so abuse can be traced and rolled back.

## Engine 50 - Documentation and Handoff
- README: what the game is, how to run it, folder structure, tools (Rojo, Wally, Blender, MCP).
- One doc per system: purpose, public API, data it owns, remotes it exposes, known limits.
- A decisions log (what was chosen and why) and a changelog.
- Asset manifest: animation IDs, sounds, meshes, with the source file and version.
- A short "next steps / known bugs" list so anyone can continue the work.
- When the project has a memory note (for example a Memory ModuleScript in the place), keep it accurate and short: only verified, durable facts.
