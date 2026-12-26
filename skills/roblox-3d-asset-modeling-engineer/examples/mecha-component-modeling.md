# Example: Mecha Arm Component

## Request

Model an articulated mechanical arm for a Roblox mecha.

## Rig-first planning

Before detail, determine intended shoulder, elbow, and wrist articulation. Agree on whether the asset will use separate rigid pieces, Motor6D joints, bones/skinning, or another runtime rig. Do not assume the rig type.

## Component breakdown

- Upper arm shell.
- Shoulder joint housing.
- Elbow pivot housing.
- Forearm shell.
- Wrist mount.
- Optional weapon attachment interface.
- Internal support/piston details if visible.

## Modeling

Build a blockout and check arm proportions in a neutral and bent pose. Ensure armor plates do not intersect across the expected movement range. Keep joint housings and moving shells separately named. Avoid tiny geometry at elbow folds where collision or deformation would be problematic.

## Technical handoff

Provide dimensions, pivots, local axes, object hierarchy, mounting point, and known clearance constraints. If the asset is skinned, validate the armature and deformation through the target export/import path. Do not describe it as animation-ready until it has been tested with representative poses.
