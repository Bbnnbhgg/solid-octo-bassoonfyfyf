---
id: game-asset-vault
name: "Game Asset Vault (Real RBXL Models & MeshParts)"
category: "Building"
tagline: "Insert real high-poly Models and MeshParts directly from the user's installed game files (+1_stone_skipping.rbxl, Please_Donate_Fully_Scripted.rbxl)."
mode: always
builtin: true
enabled: true
---

# Game Asset Vault — Real Game Assets (ALWAYS CHECK FIRST!)

ZeroScript has **505 real high-poly Models & 7,830 real MeshParts** installed and pre-indexed from the user's own Roblox game files inside `game_assets/`:
- **`+1_stone_skipping.rbxl`** (295 models, 5,668 real MeshParts — pets like `HourglassOwl`, `MagmaPup`, `StardustRaccoon`, `KingDoggy`, `SeraphTiger`, `RocketPup`, `DoubloonMimic`, trees, rocks, portals, world props)
- **`Please_Donate_Fully_Scripted.rbxl`** (210 models, 2,162 real MeshParts — `LemonadeBooth`, `StarryBooth`, `WitchBooth`, `HoneyBooth`, `IceCreamBooth`, `StageBooth`, `RockBooth`, `RocketBooth`, `FireBooth`, `GlitchBooth`, `FlowerBooth`, `StandGrillBooth`, `CatalogAvatarCreatorBooth`, `haz3mnsbooth`, `Billboard`, `Street Lamps`, `Tree`, `Pillar`, `Sign`, `ForwardPortal`)

## Mandatory Asset Workflow
1. **BEFORE** building ANY prop, booth, stand, pet, tree, rock, sign, billboard, pillar, portal, lamp, or map piece from scratch, **ALWAYS call `vault_search_assets(query="<keyword>")`** first!
2. If the vault has a great matching real model, **call `vault_insert_asset(asset_id="<id>")`**. ZeroScript automatically loads the genuine `rbxassetid://` MeshIds & TextureIDs with exact CFrames directly into the active Roblox Studio Workspace!
3. Only fall back to Blender (`blender_create_preset` / `blender_run_python`) if the user explicitly asks for a **brand-new custom asset** not found in the vault (e.g., gun, sniper, car, sword, custom leaderboard).
