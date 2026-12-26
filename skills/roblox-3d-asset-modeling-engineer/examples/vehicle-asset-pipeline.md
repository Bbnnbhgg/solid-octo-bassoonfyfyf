# Example: Vehicle Asset Pipeline

## Request

Create a low-to-mid complexity armored vehicle for Roblox, with separate wheels/treads and a movable turret.

## Plan

- Main chassis and hull.
- Track or wheel system.
- Turret ring and rotating turret body.
- Barrel assembly.
- Hatches, optics, lights, exhausts, and accessories.
- Collision simplification strategy.

## Build

1. Confirm target scale and camera distance.
2. Block out chassis, turret, and running gear.
3. Verify side profile, front profile, and ground clearance.
4. Separate components according to runtime movement needs.
5. Model high-visibility parts with appropriate bevels and panel detail.
6. Use repeated modular elements for wheels or track sections; avoid excessive duplicate geometry.
7. Use simplified collision geometry for small surface details.
8. UV and texture major visible surfaces.
9. Export and test the hierarchy in Studio.

## Handoff

Document chassis dimensions, wheel spacing, turret pivot, barrel pitch axis, attachment points, and collision recommendations. Runtime steering, suspension, turret control, and network ownership belong to the Gameplay & Systems Engineer.
