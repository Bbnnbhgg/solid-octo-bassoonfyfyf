# Organic Modeling

## When to use an organic workflow

Use sculpting and retopology for characters, creatures, animals, vegetation, soft forms, and biological shapes. Do not force hard-surface Boolean and bevel workflows onto deforming anatomy.

## Sculpt-to-retopo approach

1. Establish proportions and silhouette with a low-resolution blockout.
2. Sculpt the main masses and anatomical transitions.
3. Keep reference views visible during proportion checks.
4. Retopologize for the intended deformation, with edge loops around joints and facial features where relevant.
5. Check deformation at representative poses.
6. UV unwrap and bake detail maps when supported by the intended pipeline.
7. Export only after testing the required rigging/skinning format.

## Deformation topology

Use edge flow that supports expected bending and twisting. Avoid poles in high-deformation areas where possible. Maintain enough loops around shoulders, elbows, knees, wrists, neck, and facial features for the animation range. Static areas can use lower density.

## Roblox handoff

Roblox has specific rigging, skinning, animation, and avatar requirements that vary by asset category. Confirm the current requirements for the exact target (game prop, skinned character, avatar body, accessory, or layered clothing). Do not assume that a generic FBX export is compliant with avatar-specific specifications.
