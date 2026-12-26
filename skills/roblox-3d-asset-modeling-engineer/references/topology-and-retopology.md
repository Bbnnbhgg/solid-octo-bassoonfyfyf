# Topology and Retopology

## Select topology for purpose

- **Static hard-surface:** prioritize clean shading, stable bevels, reasonable triangle count, watertight/closed geometry where required, and manageable UVs.
- **Deforming organic mesh:** prioritize edge flow, joint loops, consistent deformation, and a clean subdivision or bake workflow.
- **Mechanical articulated assembly:** use separate rigid objects for rigid pieces where that improves articulation and control.

Quads are useful for editing and deformation, but triangles are not inherently invalid in a final real-time mesh. N-gons can cause triangulation or shading surprises; use them cautiously and inspect the triangulated export result.

## Geometry checks

Inspect:

- Non-manifold edges and open boundaries.
- Face orientation and normals.
- Internal or duplicate faces.
- Loose vertices/edges.
- Zero-area faces and degenerate geometry.
- Thin or zero-volume surfaces where the target requires volume.
- Self-intersections and overlapping shells.
- Triangle count after triangulation/evaluation of export modifiers.

Roblox's general mesh specifications currently state: maximum 20,000 triangles per individual mesh; watertight geometry without exposed holes or backfaces; non-zero volume; and quads where possible. Check the latest official specifications and special asset-category rules before delivery.

## Triangle counting

Count the evaluated mesh after relevant modifiers and triangulation, not just the base edit mesh. Treat the per-mesh limit as a hard compatibility ceiling, not a target. Leave budget headroom for export differences and later edits.

If an assembly exceeds the per-mesh budget, consider separating it into meaningful components, reducing hidden geometry, adjusting bevel segments, replacing tiny modeled details with textures, or creating appropriate levels of detail. Do not split a continuous object in a way that creates visible seams or import issues.

## Retopology principles

- Preserve silhouette and major form transitions.
- Add density where curvature or deformation requires it.
- Remove density from flat areas.
- Use supporting loops where bevels or deformations require them.
- Inspect shading after triangulation.
- Keep topology accessible for future editing.
