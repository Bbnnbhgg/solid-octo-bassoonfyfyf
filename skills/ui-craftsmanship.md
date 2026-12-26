---
id: ui-craftsmanship
name: "UI Hierarchy, Framing & Polish"
category: "UI"
tagline: "Clean HUD/menu hierarchy, UIStroke borders, UIGradient glass surfaces, 9-slice framing, and crisp anti-slop typography."
mode: auto
builtin: true
enabled: true
---

# UI Hierarchy, Framing & Polish

## Core Rules
- Build responsive GUIs using **Scale** (`UDim2.fromScale`) paired with `UIAspectRatioConstraint`, `UISizeConstraint`, and `UIPadding` so desktop (`1920x1080`) and phone (`390x844`) match proportions.
- Separate primary focal controls from secondary HUD pills using clear size contrast (hero CTA >= 2x badge scale), aligned spacing grids (`8`/`12`/`16`px), and `UIListLayout` / `UIGridLayout`.
- Style panels cleanly with `UICorner`, subtle `UIStroke` (`Thickness = 1..1.5`, muted contrast alpha `0.35..0.65`), and directional `UIGradient` layers rather than flat boxy rects or harsh rainbow neon.
- Keep `ScreenGui.IgnoreGuiInset = false` for HUD containers respecting the topbar; reserve `ScreenInsets.DeviceSafeInsets` for corner buttons.
- Animate modals via `CanvasGroup.GroupTransparency` + `TweenService` (`0.14s..0.22s` `Quad`/`Quint.Out`), cancelling prior tweens cleanly on toggle.

## Anti-Slop Rejection Gates
- Zero clipped text: inspect live with `StudioProbe` (`TextFits == true`), enable `TextWrapped = true` on body copy, and avoid cramped `TextScaled` pills.
- Zero overlapping stacked buttons, orphaned center boxes, or low-contrast pale-on-pale text (keep >= 4.5:1 contrast).
- Zero unrequested Roblox `Terrain` or noisy built-in `Enum.Material` overrides inside 3D UI scenes.
