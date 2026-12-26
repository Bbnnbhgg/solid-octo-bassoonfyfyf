---
id: roblox-ui-icon-library
name: "Roblox UI Icon Library & Style Remixer (983 Icons)"
category: "UI"
tagline: "Use ZeroScript's 983 built-in PNG icons (Cartoon, Seasonal, V14, Basic 2.0) and restyle/tint them into any Roblox game art style."
mode: auto
builtin: true
enabled: true
---

# Roblox UI Icon Library & Style Remixer

ZeroScript includes **983 built-in Roblox-ready UI PNG icons** indexed in `ui_icons/catalog.json` across 4 packs:
- **`cartoon` (21 icons):** Vibrant Roblox simulator icons (`coin`, `blue gem`, `purple gem`, `pets`, `gift`, `codes`, `rebirth`, `clover`, `plus`, `minus`, `cursor`, `correct`, `redo`, `revise`).
- **`seasonal` (40 icons):** Holiday/Halloween/Event icons in clean & outline styles (`Bat`, `Bone`, `Candycorn`, `Cauldron`, `Coffin`, `Ghost`, `Pumpkin`, `Tombstone`, etc.).
- **`v14` (93 icons):** Multi-style icons (`Regular`, `Outline`, `Outline2`, and **`White` tintable**) for coins, keys, earth, badges, and HUD elements.
- **`basic` (829 icons, 256×256):** Comprehensive gameplay/UI icons in Colored, Outline, Black, and **`White` tintable** variants.

## How to Use & Restyle Icons Into Any Game Style
1. **Pick White Tintable Icons for Custom Styles:** Whenever the user wants a custom aesthetic (**Sci-Fi Neon**, **Fantasy RPG**, **Anime**, **Minimalist Dark**, **Cyberpunk**), prefer the `White` tintable variant (`tintable: true`) and apply:
   - `ImageLabel.ImageColor3` + child `UIGradient` for vibrant dual-tone coloring.
   - `ImageLabel.ScaleType = Enum.ScaleType.Fit` inside a framed `ImageButton`/`Frame` with `UICorner`, `UIStroke`, and `UIPadding`.
2. **Use Colored/Outline Cartoon Icons for Simulator & Casual Games:** Use the `cartoon`, `seasonal`, or `Outline` variants directly with `ImageColor3 = Color3.new(1, 1, 1)` on glossy rounded cards (`UICorner`, thick dark `UIStroke`, subtle top highlight `UIGradient`).
3. **Roblox Studio Asset Import Handoff:**
   - Local PNGs in `ui_icons/<pack>/<file>.png` must be imported via **Roblox Studio → Asset Manager → Bulk Import** to receive permanent `rbxassetid://` IDs.
   - Always centralize icon IDs in a single `ReplicatedStorage/Shared/IconRegistry.luau` module mapping semantic keys (e.g. `Icons.Coin`, `Icons.Pets`, `Icons.Shop`) to `rbxassetid://...` placeholders with the exact local `ui_icons/...` filename in a comment so the developer can paste IDs once and update every screen automatically.
