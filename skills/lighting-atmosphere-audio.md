---
id: lighting-atmosphere-audio
name: "Future Lighting & Spatial Audio"
category: "Polish"
tagline: "Value contrast, calibrated Atmosphere haze/glare, SoundGroup sliders & pitch-jittered spatial audio without bloom blur."
mode: auto
builtin: true
enabled: true
---

# Future Lighting & Spatial Audio

## Core Rules
- Use `Lighting.Technology = Enum.Technology.Future`, balanced `EnvironmentDiffuseScale` (`0.65`) / `SpecularScale` (`0.75`), and `Atmosphere` (`Density = 0.18..0.38`).
- Keep `BloomEffect` selective (`Threshold >= 1.15`, `Intensity <= 0.35`) so highlights pop cleanly without blinding mist.
- Organize audio under dedicated `SoundGroup`s (`Music`, `SFX`, `UI`) in `SoundService`, applying subtle pitch randomization (`0.94..1.06`) on repeated impacts/steps.

## Anti-Slop Rejection Gates
- Zero pitch-black rooms obscuring navigation (`Ambient >= RGB(22,25,34)`); zero unrequested Roblox Terrain/Materials.
