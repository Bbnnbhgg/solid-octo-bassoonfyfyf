# Hard-Surface Modeling

## Design priorities

Hard-surface assets should read as designed mechanical objects, not piles of primitives. Establish silhouette, mass distribution, primary structure, and mechanical logic before panel detail.

## Form hierarchy

Use three levels of detail:

1. **Primary forms:** hull, chassis, turret housing, engine casing, torso, major armor masses.
2. **Secondary forms:** mantlets, hatches, access panels, braces, guards, support frames, vents, recessed sections.
3. **Tertiary details:** fasteners, labels, grooves, warning markings, small seams, surface wear.

Do not let tertiary details compete with the asset's silhouette or important functional parts.

## Bevels and edge treatment

- Choose bevel widths based on real scale and viewing distance.
- Use supporting loops or bevel modifiers where they produce controlled edges.
- Use weighted normals or other shading methods only after checking mesh structure and face orientation.
- Avoid bevel modifier settings that produce pinching, overlapping corners, or unexpected topology.
- Do not bevel every edge equally. Different edge treatments communicate different material thicknesses and manufacturing processes.

## Boolean workflows

Boolean operations are useful for ports, recesses, holes, hatches, and mechanical cutouts. Keep cutters organized and named. Inspect the resulting topology and shading; a visually acceptable Boolean result may still need cleanup for UVs, export, or deformation.

Use live Boolean modifiers while iterating. Apply them only when the source is saved and the evaluated geometry has been checked.

## Mechanical plausibility

- Show how plates attach and how housings support moving parts.
- Avoid floating panels unless they are intentionally suspended or separated by a visible mount.
- Leave clearance around moving parts.
- Use consistent fastener scales and spacing.
- Ensure barrels, pistons, joints, and supports have plausible thickness and attachment points.

## In-game readability

Model details that survive expected camera distances. Use normal maps or color maps for small surface features that do not affect silhouette or collision. Test at the actual in-game scale; details that look impressive in a close Blender viewport can become noisy or invisible in Roblox.

## Common failure modes

- Overbeveled edges make the object look soft or toy-like.
- Too many tiny panels make a surface visually noisy.
- Primitive intersections create shading seams and illogical construction.
- Excessive Boolean cuts leave fragile or dense topology.
- Decorative detail added before proportion checks wastes time and often must be rebuilt.
