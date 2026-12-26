# Asset Quality Assurance

## Design review

- Does the silhouette match the brief/reference?
- Are the proportions intentional and readable?
- Do mechanical parts appear connected and functional?
- Are details appropriate for the camera distance?
- Does the material language remain coherent?

## Geometry review

- Check object and mesh counts.
- Inspect evaluated triangle count per mesh.
- Inspect normals and shading.
- Check for accidental holes, backfaces, non-manifold edges, zero-thickness regions, and degenerate faces.
- Inspect duplicate/loose geometry and internal surfaces.
- Verify object scale and dimensions.

## UV and material review

- Confirm required UV set count and UV coordinate bounds.
- Inspect checker distortion and seam placement.
- Check texture map dimensions and file formats.
- Confirm normal-map convention.
- Verify material names and intended assignments.
- Ensure no dependency on unsupported Blender shader nodes.

## Structure and rigging review

- Confirm names and collection hierarchy.
- Verify pivots/origins for every moving component.
- Confirm component separation matches planned articulation.
- Check that attachment points are present and documented.
- Ensure hidden helpers are excluded from export.

## Export review

- Verify exported files exist and are non-empty.
- Reimport into a clean Blender scene if appropriate to check the export.
- Confirm chosen format preserves required hierarchy and data.
- Keep versioned source and export files together.

## Roblox Studio review

When Studio is available, import and inspect:

- Importer warnings.
- MeshPart dimensions and hierarchy.
- Material and texture assignment.
- Orientation and pivots.
- RenderFidelity and CollisionFidelity.
- Collision behavior in a test place.
- Appearance under more than one lighting condition.

## Completion report template

**Asset:** name and intended use.

**Files:** source `.blend`, export file(s), maps.

**Dimensions:** Blender units and intended Roblox scale.

**Geometry:** object count and triangle count per mesh.

**Materials:** material count and PBR maps supplied.

**Structure:** moving components and pivot/attachment notes.

**Roblox validation:** imported / not imported; tests performed; issues.

**Limitations:** known assumptions or unfinished items.

Clearly label estimates and tests that could not be performed.
