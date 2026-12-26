---
id: creatures-facial-state-machines
name: "Creatures, Gaits & Facial Rigs"
category: "Animations"
tagline: "Multi-limb diagonal gait phase offsets, IK foot lift, FaceControls expressions & explicit AnimationStateMachine priority."
mode: auto
builtin: true
enabled: true
---

# Creatures, Gaits & Facial Rigs

## Core Rules
- Offset quadruped/multi-leg stride phases (`0`, `math.pi` alternating pairs) with smooth swing lift arcs and torso counter-bob.
- Maintain strict mutually-exclusive animation states (`Idle`, `Move`, `Windup`, `Attack`, `Stagger`, `Death`) with clean fade weights (`AdjustWeight(w, 0.15)`) and proper `Enum.AnimationPriority`.
- Drive natural eye blinking (`2.4s..5.2s` randomized intervals) and combat/aggro expressions via `FaceControls` when present.

## Anti-Slop Rejection Gates
- Reject stiff mirrored puppet legs or limbs sinking underground; verify `RigMap` hierarchy before binding procedural kinematics.
