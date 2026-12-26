# Mechanical Asset Design

## Plan articulation before modeling

For every mechanical asset, identify which pieces are static, which rotate, which translate, and which deform. Decide early whether each moving piece will become a separate mesh/object, a skinned section, or a Roblox joint component.

## Component breakdown

A useful assembly breakdown may include:

- Main body or support structure.
- Rotating ring or pivot housing.
- Moving outer shell.
- Tool, barrel, arm, or actuator.
- Protective covers and armor.
- Mounting brackets.
- Attachment points and alignment references.

Names should be stable and descriptive because gameplay scripts may reference them later.

## Pivots and axes

- Place origins at the mechanical center of rotation when practical.
- Establish local-axis conventions and document them.
- Model barrels and linear actuators along clear local axes.
- Check that moving meshes do not collide visually with static housings across the intended travel range.
- For two-axis assemblies, separate yaw and pitch into a hierarchy that reflects the intended degrees of freedom.

## Mechanical detail

Use cylinders, rods, plates, housings, and brackets with believable thickness. Pistons should have distinct body and sliding rod components when they are expected to articulate. Hinges should have an axle or pin and visible attachment plates. Do not imply mechanical function with disconnected decorative shapes.

## Handoff to gameplay engineering

Provide:

- Object hierarchy and exact object names.
- Origin and pivot location.
- Local rotation/translation axis.
- Intended movement limits if known.
- Attachment names and positions.
- Which components should be anchored, welded, or jointed later (do not impose physics settings without coordination).
- Collision intent and visual-only parts.

The 3D modeling skill prepares the structure; the Gameplay & Systems Engineer owns runtime physics, constraints, control logic, and network behavior.
