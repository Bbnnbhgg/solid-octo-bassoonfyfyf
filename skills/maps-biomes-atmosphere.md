---
id: maps-biomes-atmosphere
name: "Map Layout, Landmarks & Sightlines"
category: "Building"
tagline: "Landmark-first arenas, 3-lane flow, sculpted Part/Wedge ground (NO Terrain / NO Materials unless user asks)."
mode: auto
builtin: true
enabled: true
---

# Map Layout, Landmarks & Sightlines

## HARD ENVIRONMENT RESTRICTIONS (NON-NEGOTIABLE)
1. **NO ROBLOX TERRAIN:** Do NOT use `workspace.Terrain` (`FillBlock`, `FillBall`, `WriteVoxels`, Terrain water) unless the user EXPLICITLY says "use Terrain". Build all slopes, cliffs, rivers, boulders, and ground levels cleanly out of anchored `Part` / `WedgePart` geometry.
2. **NO ROBLOX MATERIALS:** Do NOT assign built-in Roblox `Enum.Material` textures (`Grass`, `Slate`, `Wood`, `Cobblestone`, `Sand`, `Granite`, etc.) unless the user EXPLICITLY requests Roblox Materials. Keep surfaces clean `Enum.Material.SmoothPlastic` separated by purposeful `Color3` palettes and elevation steps.

## Level Design Rules
- **Hero Landmark First:** Place an unmistakable vertical centerpiece visible right from `SpawnLocation`.
- **Combat & Traversal Scale:** Avatar `~5.5h x 2w` studs; walkways `10..14` studs wide; chest-high cover `3.6..4.2` studs; full cover `6.5..8` studs; arena court `160..280` studs.
- **3-Lane & Elevation Flow:** Build distinct height tiers (ramps, bridges, sunken courts) and grounded prop clusters (`GetBoundingBox()` bottom flush on ground).

## Anti-Slop Rejection Gates
- Inspect with `screen_capture` from overview & spawn eye-height; eliminate floating props, spawn obstructions, and empty flat squares.
