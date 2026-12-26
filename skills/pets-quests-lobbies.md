---
id: pets-quests-lobbies
name: "Pets, Quests & Party Lobbies"
category: "Gameplay"
tagline: "WeightedChoice egg RNG, local Formation followers, server quest ledgers & TeleportAsync reserved lobbies."
mode: auto
builtin: true
enabled: true
---

# Pets, Quests & Party Lobbies

## Core Rules
- **Pets:** Server rolls hatches (`WeightedChoice` + `Random.new()`) and replicates equipped IDs cleanly; clients render smooth non-colliding followers with `Formation.offset` + `CriticalSpring`.
- **Quests:** Server tracks objective progress/completions and validates rewards atomically; NPC triggers use distance-verified `ProximityPrompt`.
- **Lobbies:** Countdown matchmaking pads cancel smoothly if players exit, wrap `ReserveServer` + `TeleportAsync` in `pcall` retries, and display queue status cleanly.

## Anti-Slop Rejection Gates
- Never weld heavy physical pet parts to characters on the server; never grant quest rewards from client signals.
