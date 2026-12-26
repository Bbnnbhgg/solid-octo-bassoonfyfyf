# Roblox Asset Import Pipeline

## Supported mesh formats

Current Roblox Studio Importer documentation lists `.fbx`, `.gltf`, and `.obj` for meshes. It describes FBX and glTF as supporting multiple mesh objects and hierarchies, basic and PBR textures, rigs, avatar components, and animation data. OBJ is more limited. Validate the exact data required by the project before choosing a format.

## Format selection

- **FBX:** often suitable for multi-object hierarchies and rig/animation-oriented pipelines; check exporter and importer settings carefully.
- **glTF/GLB:** useful for hierarchy and PBR data. Note that glTF import hierarchy can differ from FBX; inspect the generated Explorer structure.
- **OBJ:** useful for simpler static geometry, but do not expect it to carry all advanced material, hierarchy, or animation information.

The best format depends on the asset, Blender version, Studio importer, and data that must survive. Run a small import test when uncertain.

## Pre-export checklist

- Clean export collection with only intended objects.
- Meaningful names and hierarchy.
- Correct scale and orientation.
- Intended origins and pivots.
- Transforms checked and applied only when appropriate.
- Normals and triangulated result inspected.
- UVs within target requirements.
- External texture files available if needed.
- Rig/skin/animation setup verified when included.
- Unused cameras, lights, and helper objects excluded unless intentionally required.

## Studio import validation

1. Use File > Import or the current supported importer workflow.
2. Select the prepared asset file.
3. Review import settings and every warning/error.
4. Import to a test location or isolated test place when possible.
5. Inspect resulting Model/MeshPart hierarchy.
6. Check dimensions, orientation, pivots, mesh count, texture assignments, and material appearance.
7. Inspect `CollisionFidelity` and `RenderFidelity` properties where relevant.
8. Verify rigging/animation separately if present.
9. Save a known-good imported version and note the source file/version.

## Asset ID and upload

Importing and uploading are not the same as publishing an asset for every intended use. If an upload or permission step is needed, follow the user's account workflow and current Roblox requirements. Do not invent asset IDs or claim the user has published something without confirmation.

## Common problems

- Missing texture: paths or image files may not be included/recognized; import images and assign supported texture IDs as required.
- Wrong orientation: inspect Blender forward/up axes and importer settings.
- Wrong scale: verify Blender unit intent and export scale factor.
- Unexpected hierarchy: compare FBX and glTF import structures.
- Shading artifacts: inspect triangulation, normals, smoothing, and weighted-normal usage.
- Rig not preserved: confirm selected format/import flow supports the required rig data and inspect the resulting hierarchy.
