# AI, World and Physics (Engines 16-20)

## Engine 16 - NPC AI and Pathfinding
- Finite state machine: Idle, Patrol, Chase, Attack, Recover, Dead. One state active; transitions are explicit.
- `PathfindingService:CreatePath({AgentRadius, AgentHeight, AgentCanJump})`, `ComputeAsync` in a `pcall`, follow waypoints with `Humanoid:MoveTo`, and recompute when the target moves far or `path.Blocked` fires.
- Server-owned NPCs: `rootPart:SetNetworkOwner(nil)` so physics does not jitter or get exploited.
- Perception by distance + line-of-sight raycast, not by omniscience.
- Boss attacks need a readable telegraph (wind-up animation, ground marker) before damage.
- Performance: stagger AI ticks across NPCs, lower the tick rate when no player is near, cap total active NPCs.

## Engine 17 - Spawning and Waves
- One spawner service per area: caps, cooldowns, spawn points, a pool of instances to reuse.
- Waves as data: composition, count, delay, scaling by player count.
- Despawn far-away or finished enemies and disconnect their connections.
- Never spawn on a player; check a minimum distance and a clear space.
- Scale difficulty with a formula you can write down, and log it so balance can be tuned.

## Engine 18 - Procedural Generation
- Use `Random.new(seed)` and `math.noise` so results are reproducible from a seed.
- Generate in chunks and `task.wait()` between them so the server never freezes.
- Parts or `Terrain:FillBlock`/`WriteVoxels` depending on need; terrain is cheaper for large natural areas.
- Keep generation deterministic on the server; replicate only the seed or results clients need.
- Provide a cleanup path (destroy chunks) and a cap on active chunks.

## Engine 19 - Physics and Constraints
- Anchor everything that does not need physics. Thousands of unanchored parts will cost you frames.
- Constraints: `HingeConstraint`, `PrismaticConstraint`, `SpringConstraint`, `RopeConstraint`, `AlignPosition`, `AlignOrientation`, `LinearVelocity`, `VectorForce`.
- `CollisionGroups` through `PhysicsService` for "players don't collide with each other" and similar rules.
- Network ownership matters: let the interacting player own small moving objects; keep important gameplay objects server-owned.
- Set `Massless` on accessories/cosmetic welded parts and sensible `CustomPhysicalProperties` for friction and bounce.
- Test physics at low and high frame rates.

## Engine 20 - Vehicles
- Choose `VehicleSeat` for simple cars, or a custom chassis with `HingeConstraint` motors and `SpringConstraint` suspension.
- Give network ownership to the driver; the server validates speed and position changes, and handles damage and seats.
- Keep the center of mass low (invisible heavy part) so vehicles do not flip.
- Tune with small numbers first and test turning, braking, slopes and jumps.
- Clean up abandoned vehicles after a timeout.
