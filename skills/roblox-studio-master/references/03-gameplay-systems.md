# Gameplay Systems (Engines 11-15)

## Engine 11 - Combat
- Server-authoritative hits: detect with `workspace:GetPartBoundsInBox`, `GetPartBoundsInRadius` or `Raycast` using `OverlapParams`/`RaycastParams` (exclude the attacker).
- Client plays animation and VFX immediately (prediction); server validates timing, distance, cooldown and state, then applies damage.
- Model each attack as data: startup, active, recovery frames, hitbox size/offset, damage, knockback, hitstop, cancel window.
- Combo = small state machine (idle -> M1_1 -> M1_2 -> M1_3 -> recovery). Reset on timeout or hit.
- Add i-frames for dodges, one hit per target per swing, and a hit registry so one swing cannot hit twice.
- Knockback with `LinearVelocity` or `ApplyImpulse`, cleaned up with `Debris`-style `task.delay` + `Destroy`.
- Per-character movesets live in a registry table so adding a character does not touch combat code.

## Engine 12 - Character Controller and Movement
- Start from Humanoid (`WalkSpeed`, `JumpHeight`, `HipHeight`) before writing a custom controller.
- Custom movement: `LinearVelocity`, `VectorForce` or `AlignOrientation` on the HumanoidRootPart. Set `Humanoid.PlatformStand` or states deliberately.
- Add feel: coyote time, jump buffering, acceleration/deceleration, air control.
- Dash/slide/wall-run: raycast checks, a cooldown, a stamina cost, and server validation of speed.
- Keep a movement state machine (Grounded, Air, Dash, Stunned). Only one state writes velocity at a time.
- Players own their character's physics (network ownership); the server only sanity-checks results.

## Engine 13 - Abilities, Cooldowns and Status Effects
- Define abilities in data: id, cost, cooldown, cast time, range, effects.
- Cooldowns tracked on the server (`os.clock()` timestamps); client mirrors them for UI only.
- Status effects: id, duration, stacking rule (refresh, stack, ignore), tick interval, on-apply/on-remove hooks.
- Replicate small state with Attributes (`Stunned`, `Shield`); drive UI and VFX from them.
- Resources (mana/energy) are server numbers; regeneration runs in one central loop.

## Engine 14 - Inventory and Items
- A server-authored ItemRegistry: id -> definition (name, type, stats, stackable, icon). The client never defines item stats.
- Inventory = table of `{id, count}` or unique ids. All adds/removes go through server functions that validate capacity and ownership.
- Equip with `Tool` instances or a custom equip system; either way the server decides what is equipped.
- Save as ids and counts only. Rebuild instances on load.
- UI reads state from the server through a remote or Attributes and sends requests (equip, drop, use) back.

## Engine 15 - Quests and Dialogue
- Quests as data: id, objectives, requirements, rewards, next. Progress per player on the server.
- Objectives listen to game events (kill, collect, reach) through a single event bus.
- Dialogue as a graph: node id, text, speaker, choices with conditions and effects.
- `ProximityPrompt` for talking and interacting; server confirms distance before starting.
- Grant rewards server-side once, and mark the quest completed in the same save transaction.
