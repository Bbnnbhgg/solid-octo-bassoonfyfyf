# Animation, VFX and Camera (Engines 26-30)

## Engine 26 - Rigging (R6, R15, Motor6D)
- R6: 6 parts (`Torso`, `Head`, `Left Arm`, `Right Arm`, `Left Leg`, `Right Leg`), no elbows or knees. R15: 15 parts, elbows, knees, wrists, ankles. If a motion needs bending limbs, say so and use R15.
- Animation writes `Motor6D.Transform`, never `C0`/`C1`. `Pose.Name` is the **part** name, not the motor name.
- For a custom or Blender-built rig, bone/part names must match Roblox names exactly (`Left Arm`, not `LeftArm`), and the hierarchy must match the Motor6D tree.
- Calibrate axes once per rig: rotate one joint +30 degrees on each axis and note the direction before authoring a long clip.
- Rest pose = identity transform; arms hang at the sides.

## Engine 27 - Animation Authoring
- Plan beats with frame numbers at 30 fps before posing. Use irregular spacing (for example 4, 3, 1, 2, 6, 10).
- Principles that matter most: anticipation, overlap (secondaries lag 2-4 frames), overshoot (5-12%), contact holds (1-3 frames), arcs, asymmetry, silhouette.
- Weight: hip drop and a short hold on impact; slow recovery.
- Blender workflow: pose in the armature, set the FPS to 30, bake and export FBX with the rig's bone names intact, then import in Studio's Animation Editor (look under the options menu for the FBX import; the exact menu depends on your Studio version).
- R6 shoulder trap: the arm's pivot sits 0.5 below the top of the arm block, so raising an arm **sideways** swings its upper corner into the torso. Prefer raising arms forward/overhead (rotation about the X axis), reduce sideways angle, or add a small outward shoulder offset.
- Replacing a default animation: name the final keyframe `End`; set priority deliberately (Action or higher).
- Never claim a clip is polished if you could not watch it. Say what is unverified.

## Engine 28 - Animation Runtime
- Players' own animations are played from a `LocalScript` through `Animator:LoadAnimation`; NPCs from the server. Never play the same clip from both.
- Load a track once, cache it, reuse it. Preload with `ContentProvider:PreloadAsync`.
- `Play(fadeTime, weight, speed)` explicitly. Higher priority wins per joint; equal priority blends by weight.
- Use animation markers (`GetMarkerReachedSignal`) for hits, footsteps, VFX and sound instead of polling time.
- Match first and last frames to adjacent states, or use a fade long enough to hide the pop.

## Engine 29 - VFX and Particles
- `ParticleEmitter` (use `:Emit(n)` for bursts), `Beam`, `Trail`, `Attachment` for anchoring. Keep lifetime short and rate budgeted.
- Cosmetic VFX run on the client; the server only sends "this happened" through a remote.
- Pool emitters and reuse instead of creating/destroying every hit.
- Layer: flash, core, sparks, smoke; tune color over lifetime and size over lifetime.
- Remove with `task.delay(lifetime, instance.Destroy, instance)`; never leave looping emitters behind.
- Check on low graphics settings and mobile.

## Engine 30 - Camera and Cinematics
- `Camera.CameraType = Enum.CameraType.Scriptable` for custom cameras; always restore it afterward.
- Update with `RunService:BindToRenderStep` at a priority after the default camera.
- Smoothing: spring or exponential damping. FOV kicks for speed, camera trauma for shake (decays quickly).
- Cutscenes: a skip button, a letterbox, a timeout, and cleanup that restores control even if an error occurs.
- Fighting/swing games: keep the camera readable; avoid clipping through walls with a `Raycast` pull-in.
