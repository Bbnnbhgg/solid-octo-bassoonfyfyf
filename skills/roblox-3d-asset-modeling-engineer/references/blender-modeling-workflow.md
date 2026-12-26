# Blender Modeling Workflow

## Purpose

Use Blender as the main DCC application for mesh creation, editing, UV preparation, materials, scene organization, and export preparation. This guide describes a repeatable production workflow rather than prescribing one modeling method for every asset.

## Scene and source management

1. Check Blender version and current scene before using version-sensitive operators or exporters.
2. Save a new project or versioned copy before destructive work.
3. Organize collections by asset and functional group (for example `Hull`, `Superstructure`, `Turret_01`, `Deck_Props`).
4. Name objects by role, not by creation order. Avoid names such as `Cube.047` in deliverables.
5. Keep a clean source collection and, when useful, a separate export collection containing only Roblox-bound objects.
6. Record scene units and the intended Roblox scale. Do not rely on viewport appearance alone.

## Blockout-to-detail workflow

### Blockout

- Start from primary volumes and large contours.
- Establish the main silhouette, dimensions, and proportion relationships.
- Inspect front, side, top, and perspective views.
- Use simple temporary materials to distinguish major component groups.
- Do not add bolts, vents, or small bevels until the overall shape reads correctly.

### Primary forms

- Build major bodies and structural transitions.
- Decide whether a form should be a separate object, connected geometry, or a reusable module.
- Use Mirror, Array, Bevel, Solidify, Boolean, and other modifiers when they preserve editability and make the workflow clearer.
- Apply modifiers only when needed for export compatibility, downstream editing, or a validated mesh state. Preserve the source if applying them is destructive.

### Secondary details

- Add geometry only where silhouette, shadow, close-up visibility, articulation, or gameplay readability benefits.
- Prefer texture detail for small labels, shallow panel markings, and surface wear that does not need a physical profile.
- Inspect bevel widths relative to the asset's scale; overly narrow bevels may disappear after import or at gameplay distance.

## Transforms, origins, and pivots

- Set object origins intentionally, especially for rotatable barrels, doors, wheels, tracks, hatches, and turret housings.
- Keep the origin aligned to the intended articulation axis where the gameplay rig expects it.
- Check object rotation, scale, and local axes before export.
- Apply transforms only when the chosen pipeline requires it; understand the effect on object origins and animation data first.
- For multi-part articulated assets, document each pivot's location and local axis convention.

## Blender Python and automation

Use `bpy` for deterministic repetitive work: batch naming, collection creation, object inspection, UV checks, material assignment, export preparation, and reports. Avoid a one-shot procedural script for every artistic asset. Procedural generation should expose parameters and create clean, inspectable objects.

For scripts:

- Check Blender version and operator availability.
- Use the data API where possible; operator calls may depend on context and active selection.
- Validate inputs and report skipped objects.
- Avoid deleting objects by broad name patterns.
- Save outputs to explicit paths and confirm files exist.
- Log mesh names, dimensions, triangle counts, UV layers, and material slots.

## Final scene checklist

- No unrelated startup objects in the export collection.
- No hidden helper meshes exported unintentionally.
- Object and collection names communicate function.
- Origins and axes match future rigging needs.
- Modifiers are intentional and understood.
- Scale and orientation are documented.
- Source `.blend` is saved separately from final exports.
