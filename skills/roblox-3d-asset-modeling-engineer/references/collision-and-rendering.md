# Collision and Rendering

## Separate visual and collision intent

The visual mesh is designed for appearance. Collision geometry is designed for reliable gameplay contact at acceptable cost. They do not need to be identical.

Use simple collision shapes or simplified meshes for large props and vehicles when precise surface contact is not important. Use more detailed collision only when the gameplay requires it and the cost is acceptable.

## MeshPart collision options

Roblox exposes collision behavior through MeshPart properties, including `CollisionFidelity`. Available enum options and behavior can evolve; consult the current MeshPart API and Studio property panel rather than hardcoding assumptions from old tutorials. Evaluate box/hull/default/precise decomposition options in context.

Test:

- Player walking and standing.
- Vehicle/character interactions.
- Rotating or moving components.
- Narrow gaps and openings.
- Collision snagging on small details.
- Physics stability with multiple assemblies.

## Render fidelity

Use MeshPart rendering settings such as `RenderFidelity` according to asset importance and view distance. Do not force maximum detail for every prop. Validate the actual in-game appearance at expected distances and graphics quality levels.

## Mesh separation

Separate visual parts when needed for animation, visibility, material control, modularity, collision, or streaming. Combine static objects when the resulting asset remains manageable and does not reduce culling or reuse.

## Verification

Collision and rendering settings must be checked inside Studio. A Blender viewport cannot prove Roblox's runtime collision or level-of-detail behavior.
