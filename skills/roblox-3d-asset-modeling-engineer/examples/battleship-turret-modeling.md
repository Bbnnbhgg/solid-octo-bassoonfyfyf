# Example: Battleship Main Turret

## Request

Create a detailed, articulated battleship main turret for a Roblox naval combat game.

## Plan

1. Gather front, side, top, and three-quarter references if available.
2. Establish turret scale relative to deck width and ship size.
3. Identify static base, rotating ring, turret housing, mantlet, barrels, and any recoil sleeves.
4. Create separate objects for parts expected to rotate or animate.
5. Set the turret yaw pivot at the ring center and barrel pitch pivots at the trunnion axis (or document the chosen rig arrangement).
6. Build a blockout and inspect silhouette before detail.

## Modeling passes

- Primary: base ring, housing mass, mantlet, barrels.
- Secondary: roof geometry, access hatches, plate transitions, supports, sighting equipment.
- Tertiary: fasteners, vents, seams, markings, muzzle details.

## Technical preparation

- Keep component names stable: `TurretBase`, `RotationRing`, `TurretHousing`, `Barrel_Left`, `Barrel_Right`, `Mantlet`, `Attachments`.
- Document local forward and pitch axes.
- Check each separate mesh against current Roblox triangle limits.
- Plan UVs and metal/paint materials; use maps only where they improve the in-game asset.
- Provide simple collision intent notes.

## Handoff

Deliver `.blend`, FBX or glTF export as selected after testing, texture maps if needed, dimensions, object hierarchy, pivot positions, and a clear note that the model is asset-prepared—not runtime-controlled. The Gameplay & Systems Engineer owns the actual turret aiming controller and physics setup.
