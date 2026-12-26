# Building, Art and Lighting (Engines 21-25)

## Engine 21 - Level and Map Building
- Scale from the character: an R15 character is about 5 studs tall. Doors ~7 studs, corridors 8-12 wide, jumps under ~7 studs high.
- Use grid snapping (1, 2 or 4 studs) and modular kits so pieces fit together.
- Landmarks first: place big readable shapes so players can orient from far away.
- Silhouette, color and lighting guide the eye; avoid dead ends without a reward.
- Arena/fighting maps: clear boundaries, fair spawn points, no camera-blocking geometry, readable ground.
- Group and name everything (Models, Folders); set `Anchored`, correct `CanCollide`, `CanTouch`, `CanQuery` on decoration.

## Engine 22 - Terrain
- Terrain Editor for generation, sculpting and painting; `Terrain:FillBlock/FillBall` for scripted edits.
- Terrain is efficient for big landscapes; mix with parts for buildings and details.
- Blend edges with a few rocks and foliage; vary materials by slope and height.
- Water: set `Terrain.WaterWaveSize/Speed` and keep swim areas intentional.

## Engine 23 - Modeling and Meshes
- Pipeline: Blender -> FBX (or OBJ) -> Studio import (Asset Manager / Avatar Importer). Check the import scale on first import and keep a test cube for reference.
- Apply scale and rotation in Blender before export. Set the origin/pivot where the object should rotate.
- Budget triangles: small props a few hundred, hero props a few thousand. Roblox mesh uploads have a triangle limit per mesh (currently around 20,000; verify in the docs).
- Set `CollisionFidelity` (Box/Hull for most things) and `RenderFidelity`. Use a simple collision shape for complex visuals.
- Clean normals, no n-gons, proper UVs, textures at 512-1024 unless truly needed.
- Split big meshes so streaming and culling can work.

## Engine 24 - Materials and Textures
- `SurfaceAppearance` with ColorMap, NormalMap, MetalnessMap, RoughnessMap for PBR; `MaterialVariant` to override built-in materials per tile.
- Keep a palette (5-7 colors) per area and apply it consistently.
- Tileable textures for large surfaces; unique textures only for hero assets.
- Watch texture memory on mobile. Reuse the same texture across many parts.

## Engine 25 - Lighting and Atmosphere
- `Lighting.Technology = Future` gives the best shadows and lights but costs performance; consider `ShadowMap` for mobile-heavy games.
- Set `ClockTime`, `Brightness`, `ColorShift_*`, `EnvironmentDiffuseScale`, `EnvironmentSpecularScale`.
- Add `Atmosphere`, `Sky`, `Bloom`, `ColorCorrection`, `SunRays` and `DepthOfField` carefully; keep the effects subtle.
- Zone-based changes: tween lighting properties when entering an area.
- Use `PointLight`/`SpotLight`/`SurfaceLight` sparingly; Future lighting has a cost per light.
- Test in dark and bright settings, and on a low-end device setting.
