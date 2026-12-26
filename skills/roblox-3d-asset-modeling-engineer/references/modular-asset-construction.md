# Modular Asset Construction

## Why modularize

Modular construction supports reuse, controlled variation, repair, rigging, and easier iteration. A module should represent a meaningful design or functional component, not an arbitrary mesh split.

## Module design

For each module, define:

- Purpose and intended reuse.
- Dimensions and connection interface.
- Origin and local axes.
- Attachment/pivot locations.
- Material and UV policy.
- Collision intent.
- Naming convention.
- Allowed variations.

## Assembly consistency

Use shared dimensions, grid increments, mounting patterns, and naming patterns across modules. Check seams and alignment at final assembly scale. Avoid gaps caused by inconsistent transforms or duplicated bevel widths.

## Reusable kits

Good candidates include weapon mounts, turret rings, hatches, vents, support brackets, wheels, track links, antenna bases, radar modules, deck fittings, and industrial props. Make parameters explicit when generating variants (for example barrel length, plate thickness, vent count, or mounting width).

## Roblox handoff

Deliver module dimensions, connection points, pivot positions, and names. If another system will weld or articulate the assembly, do not preemptively create gameplay joints without knowing the required rig architecture. Coordinate final assembly with the Gameplay & Systems Engineer.
