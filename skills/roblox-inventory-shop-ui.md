---
id: roblox-inventory-shop-ui
name: "Inventory Grid, Tooltips & Shop Cards"
category: "UI"
tagline: "Searchable rarity-sorted ScrollingFrame grids, ViewportFrame thumbs (ViewportFit), and purchase confirmation modals."
mode: auto
builtin: true
enabled: false
---

# Inventory Grid, Tooltips & Shop Cards

## Core Rules
- Use `ScrollingFrame` (`AutomaticCanvasSize = Enum.AutomaticSize.Y`) + `UIGridLayout` + `UIPadding` + `StableSelection` so filter/sort refreshes never drop selected focus.
- Frame 3D item icons with `ViewportFit` (stripping all scripts & sounds from preview clones) alongside clear title (`MaxTextSize` capped) and shape+text rarity badges (never color-only).
- **Server-Verified Shop:** Client displays catalog UI and fires item ID only; **server** verifies ownership, stock, and currency via `Finite` bounds before charging or granting. Show confirmation modal on high-cost buys.

## Anti-Slop Rejection Gates
- Never trust client item price/currency args; always disconnect `ViewportFit` cleanup handlers when slots recycle.
