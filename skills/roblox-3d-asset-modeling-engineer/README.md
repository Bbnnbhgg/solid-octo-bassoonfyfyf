# Roblox 3D Asset & Modeling Engineer

A portable Agent Skill for creating and preparing high-quality 3D assets for Roblox with Blender and the Roblox Studio asset pipeline.

## Install

Copy the entire `roblox-3d-asset-modeling-engineer/` directory into the skills directory supported by your AI agent. Keep `SKILL.md`, `references/`, and `examples/` together so relative links resolve.

The skill uses the standard Agent Skills layout: required YAML frontmatter (`name` and `description`) in `SKILL.md`, with supporting reference material loaded on demand.

## Package layout

- `SKILL.md` — activation description, workflow, quality gates, tool behavior, and links to resources.
- `references/` — focused guides for modeling, topology, UVs, materials, Roblox import, optimization, and QA.
- `examples/` — practical workflow examples for common game assets.
- `assets/README.md` — notes for adding project-specific reference assets.

## Tool requirements

Actual modeling requires a supported 3D workflow. Blender is the primary modeling application. Blender Python automation, a Blender bridge/MCP, and Roblox Studio integration are optional and must be detected at runtime. This package does not assume that any specific connector is installed.

## Important compatibility note

Roblox specifications and importer behavior can change. The skill therefore instructs the agent to check current Creator Hub documentation before each production export rather than treating numeric limits or file-format behavior as permanently fixed. In particular, check mesh geometry budgets, UV requirements, texture specifications, importer support, rigging requirements, and collision options.

## Validation

The package's `manifest.json` inventories the generated files. Basic structural validation checks that the skill name matches the directory, YAML frontmatter includes `name` and `description`, referenced local Markdown files exist, and the ZIP archive can be opened. This is not a substitute for Blender scene validation or Roblox Studio import testing.
