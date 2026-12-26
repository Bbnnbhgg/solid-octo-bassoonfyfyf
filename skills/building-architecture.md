---
id: building-architecture
name: "3D Architecture, Proportions & Trim"
category: "Building"
tagline: "Architectural silhouette, clean Part/Wedge/MeshPart trims, flush grounding, NO Terrain & NO unrequested Roblox Materials."
mode: auto
builtin: true
enabled: true
---

# 3D Architecture, Proportions & Trim

## HARD ENVIRONMENT RESTRICTIONS (NON-NEGOTIABLE)
1. **NO ROBLOX TERRAIN:** NEVER generate or edit `workspace.Terrain` (`FillBlock`, `FillBall`, `FillRegion`, `WriteVoxels`, Terrain water) unless the user EXPLICITLY asks for Terrain. Sculpt ground, plateaus, steps, water planes, and hills using crisp anchored `Part` / `WedgePart` / `MeshPart` geometry.
2. **NO ROBLOX MATERIALS:** NEVER apply noisy built-in Roblox `Enum.Material` overrides (`Cobblestone`, `Slate`, `Wood`, `WoodPlanks`, `Brick`, `Granite`, `Pebble`, `Grass`, `Concrete`, `Foil`, `CorrodedMetal`, etc.) unless the user EXPLICITLY asks to use Roblox Materials. Default strictly to `Enum.Material.SmoothPlastic` with deliberate `Color3` contrast, layered moldings, bevels, and calibrated lighting.

## Structural Craft Rules
- **Silhouette First:** Frame plinths, columns, cornices, window frames, eaves, and door trims at human/Roblox scale (doorways `7w x 10h` studs, floor height `14..18` studs, stairs rise `<= 1.0` / tread `>= 1.5`).
- **Clean Joinery:** `Anchored = true` on all static parts, snapped cleanly to `0.25`/`0.5` stud grid with zero Z-fighting (`>= 0.02` stud trim offset) and `Model.PrimaryPart` flush at base.

## Anti-Slop Rejection Gates
- Zero hollow single-cube rooms, floating props, misaligned stairs, or noisy default Roblox Material spam.
