# UV Mapping and Texturing

## UV strategy

Plan UVs based on asset role and texture workflow. Decide whether a mesh needs unique texture detail, shared tiling materials, trim sheets, mirrored UVs, or a compact atlas. Roblox SurfaceAppearance has platform-specific restrictions; verify them before final packing.

## Practical steps

1. Apply/confirm the intended final geometry state before final UV work.
2. Identify seams on hidden edges, hard corners, or material transitions where possible.
3. Unwrap with a method suited to the shape: seams/angle-based or conformal for many organic forms; Smart UV Project or manual seams can be useful for mechanical objects.
4. Inspect distortion with a checker texture.
5. Pack islands with appropriate padding for the target texture resolution and mip behavior.
6. Ensure UVs satisfy Roblox's current range and UV-set requirements.
7. Test texture seams and normal-map continuity under lighting.

## Roblox UV constraints

Current Roblox texture specifications state that SurfaceAppearance uses a single UV set per component and UV coordinates within the 0–1 space. Overlaps are allowed, but they may be unsuitable when unique baked details are needed. Current texture guidance lists a maximum 1024×1024 resolution per supported texture map. Verify the live specifications before committing a production asset.

## Texture maps

Use only maps that contribute to the asset:

- Color/albedo: surface color and any supported alpha information.
- Normal: small surface depth and detail; Roblox uses OpenGL tangent-space normal maps.
- Roughness: grayscale response for surface roughness.
- Metalness: grayscale metallic response.
- Emissive mask: grayscale mask for emissive regions.

Do not bake lighting or reflections into base color unless intentionally using a stylized workflow. Avoid excessive noise and micro-details that alias or disappear at normal gameplay distance.

## Texel density

Use consistent texel density for adjacent components where practical. Hero assets can receive more texture area than hidden or distant components. Do not force all objects into identical texture allocation when their visual importance differs.

## Common problems

- UV stretching: add seams or change unwrap method.
- Visible seams: move seams to less visible areas, improve padding, or fix normal bake settings.
- Blurry details: increase texel density/resolution within Roblox limits or move detail to geometry.
- Mirrored text/decals: do not mirror UV islands for directional labels.
- Tangent normal artifacts: confirm OpenGL convention and bake settings.
