# Naval, Vehicle, and Mecha Modeling

## Naval assets

Build ship assets from large recognizable masses:

- Hull profile and bow/stern shape.
- Main deck and deck levels.
- Superstructure and bridge.
- Funnels, masts, radar, and sensor arrays.
- Main battery and secondary mounts.
- Launchers, lifeboats, cranes, anchors, and deck fittings.

Use references appropriate to the requested class and era. Do not mix unrelated historical design cues unless the user requests an alternate-history or fictional design. For a named real vessel, separate well-supported reference features from inferred details.

### Turrets and artillery

Separate the base/ring, rotating housing, mantlet, barrels, recoil sleeves, and secondary detail according to the required articulation. Provide origin placement and axis notes for the Gameplay Engineer. Barrels should have sensible wall thickness and muzzle geometry; do not model tiny internal details that will never be visible or used.

### Hull strategy

Use a continuous hull mesh where silhouette and waterline form matter, but split components when asset budgets, UV/material separation, collision, rigging, or LOD needs justify it. Do not split a single continuous surface arbitrarily if it creates visible seams.

## Ground vehicles and aircraft

Prioritize silhouette, wheel/track spacing, suspension geometry, cockpit/canopy proportions, wing/control-surface separation, and attachment points. Keep functional articulated components distinct. Use simplified hidden geometry for collision where appropriate.

## Mecha and robotic assets

Design a coherent visual language across torso, limbs, joints, armor, feet, head, and weapon mounts. Consider joint clearance and deformation range before adding armor shells. Avoid making every limb a rigid disconnected plate without believable underlying support.

For animation-ready assets, organize objects around the intended rig hierarchy and document pivots. Coordinate whether the final output needs separate parts or a skinned mesh/armature.

## Scale and gameplay camera

Confirm the Roblox scale target and camera distance. A vehicle intended for a third-person camera needs readable major features; a cockpit prop may need detailed close-up modeling. Avoid spending equal geometry on hidden undersides and hero-facing surfaces unless the asset will be inspected from all sides.
