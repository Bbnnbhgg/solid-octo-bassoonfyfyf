---
id: game-recreation-1to1
name: "1:1 Game Recreation Architecture"
category: "Game Cloning"
tagline: "Decompose core loop, camera/feel, UI grammar, VFX, and map proportions faithfully without stubs or Terrain/Material slop."
mode: auto
builtin: true
enabled: true
---

# 1:1 Game Recreation Architecture

## Execution Pipeline
1. **Spec First:** Map target mechanics cleanly: core win/loss loop, movement/camera tuning, UI hierarchy, ability mechanics/VFX, and spatial proportions.
2. **Environment Discipline:** Obey NO `Terrain` and NO unrequested `Enum.Material` rules�craft crisp `SmoothPlastic` geometry & custom palettes unless the user explicitly asks for Terrain/Materials.
3. **Authored Polish:** Build real ViewModels, multi-part props, `KeyframeSequence` attacks/dashes, and responsive `ScreenGui` screens (zero primitive placeholder blocks).
4. **Verification Gate:** Run `analyze_luau` on scripts + `start_stop_play` + `screen_capture` to prove end-to-end playability.

## Anti-Slop Rejection Gates
- Never ship TODO print stubs, fake loading spinners, or mismatched aspect UIs.
