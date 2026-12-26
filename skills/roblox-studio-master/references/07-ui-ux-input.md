# UI, UX and Input (Engines 31-35)

## Engine 31 - UI Layout
- Use **Scale** for sizes and positions, **Offset** only for fixed things like borders and padding. Add `UIAspectRatioConstraint` and `UIScale` for consistency across devices.
- Layout helpers: `UIListLayout`, `UIGridLayout`, `UIPadding`, `UISizeConstraint`, `AutomaticSize`.
- `ScreenGui.ResetOnSpawn = false` for persistent UI. Set `DisplayOrder` and `ZIndexBehavior` deliberately.
- Respect safe areas on phones (`ScreenGui.ScreenInsets = DeviceSafeInsets`).
- Test with the Studio device emulator: phone portrait/landscape, tablet, desktop, console.
- Build the instances in Studio, and let scripts bind behaviour to them with `WaitForChild(name, timeout)`.

## Engine 32 - UI Animation
- `TweenService` for most transitions: 0.15-0.25 s, Quad/Quint Out for entrances.
- `CanvasGroup` to fade or clip a whole panel with one property.
- Cancel an existing tween before starting a new one on the same property.
- Avoid animating many elements every frame; animate containers, not every child.
- Provide a "reduce motion" setting for heavy effects.

## Engine 33 - HUD, Menus and Shops
- The client UI **reads** server-owned state and **requests** actions; it never edits values.
- HUD: health, resource, cooldowns, objective. Keep it minimal and anchored to screen edges.
- Menus: clear back/close behaviour, one primary action per screen, controller focus works.
- Shops: request purchase -> server validates and grants -> UI updates from the server's reply. Use `MarketplaceService` prompts for Robux items.
- Character select/lobby: show a preview with a ViewportFrame; confirm selection on the server.
- Loading screen: `ReplicatedFirst`, `ContentProvider:PreloadAsync`, and a real progress indicator.

## Engine 34 - Input and Cross-Platform
- `ContextActionService:BindAction` for actions that need mobile buttons and gamepad mapping; `UserInputService` for raw input. Always check `gameProcessedEvent`.
- Support keyboard+mouse, gamepad and touch from the beginning. Mobile needs on-screen buttons sized for thumbs.
- Detect the active input with `UserInputService:GetLastInputType()` and swap button prompts.
- No hover-only interactions. Provide gamepad selection (`GuiService.SelectedObject`).
- Rebind-friendly: keep actions in a table, not hard-coded keys.

## Engine 35 - Accessibility and Localization
- Readable text sizes, strong contrast, never convey meaning by color alone (add icons/shapes).
- Options: reduce screen shake/flash, subtitles, UI scale, colorblind-safe palettes.
- Localize with `LocalizationService`/`LocalizationTable` and avoid text baked into images.
- Leave room for longer translated text; use `TextScaled` carefully with `UITextSizeConstraint`.
- Use `TextService:GetTextBoundsAsync` when sizing to text.
