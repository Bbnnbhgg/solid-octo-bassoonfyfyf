# Anti-Slop Production Rubric (ZeroScript)

1. **No Roblox Terrain By Default:** Never use `workspace.Terrain` (`FillBlock`, `FillBall`, `WriteVoxels`, Terrain water) unless the user EXPLICITLY asks for Roblox Terrain. Build all ground, plateaus, hills, water planes, and props cleanly out of anchored `Part` / `WedgePart` / `MeshPart` geometry.
2. **No Roblox Materials By Default:** Never assign noisy built-in Roblox `Enum.Material` overrides (`Wood`, `Cobblestone`, `Slate`, `Granite`, `Brick`, `Concrete`, `Pebble`, `Grass`, `Foil`, etc.) unless the user EXPLICITLY asks to use Roblox Materials. Default cleanly to `Enum.Material.SmoothPlastic` with deliberate `Color3` value contrast, bevels, and lighting.
3. **3D Silhouettes & Grounding:** No flat cube buildings or floating props; anchor static parts cleanly and align bottom pivots flush with floors.
4. **UI & Typography:** No clipped text (`StudioProbe` `TextFits == true`), no sub-44px mobile touch targets, no overlapping controls.
5. **Animations & VFX:** Never flat linear 2-frame robot snaps; pair anticipation/active/impact beats with pooled local VFX (`BoundedPool`).
6. **Zero-Trust Code:** Every server Remote validates `player:IsA("Player")`, `typeof`/`Finite` bounds, and `TokenBucket` rate limits; verify every script with `analyze_luau`.
