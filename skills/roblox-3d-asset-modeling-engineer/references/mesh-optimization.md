# Mesh Optimization

## Optimize for the actual game context

Set budgets based on camera distance, screen coverage, asset count, device target, and whether the object is a hero asset or background prop. Do not apply a single triangle target to every asset.

## Geometry budget

Current general Roblox mesh specifications state that an individual mesh cannot exceed 20,000 triangles. This is a ceiling, not a quality target. Avatar assets can have their own lower or category-specific budgets. Confirm current specifications before export.

Keep margin below the limit because evaluated modifiers, triangulation, and later edits can change the final count.

## Reduction options

Prefer design-aware reductions:

- Reduce bevel segment count where the profile remains clean.
- Remove unseen internal faces.
- Replace tiny geometry with texture detail.
- Reduce density on flat surfaces.
- Reuse repeated components.
- Separate major modules where it supports LOD, rigging, or per-mesh limits.
- Create simpler distant representations when the game's system supports them.

Use Decimate only after duplicating the source and visually checking silhouette, UVs, normals, and shading. Decimation is not a universal cleanup tool.

## Material and object count

Multiple meshes and material slots can increase rendering and management costs. Combine static objects when it reduces overhead without harming culling, streaming, modular reuse, collision, or separate articulation. Keep separate objects when they must move, be hidden, stream independently, or use distinct collision behavior.

Do not combine an entire articulated ship or mech into one static mesh merely to reduce object count.

## Texture memory

Choose texture resolution based on the screen-space size and importance of the asset. Avoid 4K/8K textures for Roblox assets when current platform requirements do not support them. Reuse material atlases or tiling materials carefully, and verify current map dimensions and UV rules.

## Measure and report

Report final per-mesh triangle counts, mesh/object count, material count, texture dimensions, and any known collision/rendering trade-offs. Do not label an asset optimized without measured evidence.
