# PBR Materials and Roblox SurfaceAppearance

## Supported Roblox workflow

Roblox `SurfaceAppearance` provides PBR appearance for a `MeshPart`. Current Creator Hub guidance documents color, normal, roughness, metalness, and emissive maps. Texture maps affect visual appearance, not mesh geometry. Most `SurfaceAppearance` properties are intended to be configured as asset content rather than changed dynamically during gameplay; check current API documentation for exact runtime mutability.

## Material authoring

Start from the physical surface, not a desired lighting screenshot:

- Painted steel: metal substrate with coating behavior; avoid treating every painted surface as bare metal.
- Brushed metal: controlled directional roughness and subtle surface variation.
- Rubber: high roughness, low/appropriate metalness.
- Glass: use a Roblox-supported transparency/material workflow and verify render behavior; do not assume a Blender shader node graph transfers exactly.
- Concrete: rough, low-metalness surface with broad variation rather than excessive tiny noise.
- Fabric: nonmetallic, rough surface with woven detail only where resolution permits.

## Map preparation

- Color map: RGB image; keep color data in the correct color space for the authoring pipeline.
- Normal map: Roblox specifies OpenGL tangent-space format. Validate green-channel convention; do not assume DirectX normal maps are correct without conversion.
- Roughness and metalness: grayscale maps.
- Emissive: grayscale mask; tune emissive use conservatively.

The precise accepted image dimensions, formats, compression, and import behavior can change. Consult current texture specifications before delivery. Current Creator Hub guidance lists up to 1024×1024 pixel texture maps and the supported map types above.

## Blender material graph handoff

Blender node graphs are not guaranteed to transfer exactly through every export/import path. Bake or export the required image maps, name them clearly, and configure `SurfaceAppearance` in Studio. Keep source `.blend` materials for editability.

Suggested naming:

- `asset_part_Albedo.png`
- `asset_part_Normal_OpenGL.png`
- `asset_part_Roughness.png`
- `asset_part_Metalness.png`
- `asset_part_Emissive.png`

## Lighting validation

Test the same asset under more than one lighting setup. A physically plausible material should not depend on one extreme environment to look correct. Inspect on low and high graphics quality where possible because device and graphics settings can affect appearance.
