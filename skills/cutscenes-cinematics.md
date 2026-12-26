---
id: cutscenes-cinematics
name: "Cinematics & Spline Cameras"
category: "Cutscenes"
tagline: "Catmull-Rom camera paths, DepthOfField focus pulls, 2.35:1 letterbox bars, typewriter beats & guaranteed Skip teardown."
mode: auto
builtin: true
enabled: true
---

# Cinematics & Spline Cameras

## Core Rules
- Interpolate camera rigs along Catmull-Rom / Bezier splines in `RenderStepped` paired with `DepthOfFieldEffect` + subtle `ColorCorrectionEffect` pulls.
- Sink player movement cleanly via `ContextActionService`, mount clean `2.35:1` black letterbox bars, crisp subtitle typewriter beats, and a top-right **Skip** button.
- Wrap the entire sequence in one idempotent `cleanup()` function restoring `Camera.CameraType = Custom`, FOV, Lighting, HUD, and controls on end, Skip, OR character death.

## Anti-Slop Rejection Gates
- Never softlock player input on rapid Skip spam or respawn; destroy temporary Lighting effects in `cleanup()`.
