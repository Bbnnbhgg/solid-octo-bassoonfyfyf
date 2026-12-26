---
id: ui-reference-accessibility
name: "1:1 UI Fidelity, Mobile & Gamepad UX"
category: "UI"
tagline: "44px touch targets, ScreenInsets mobile safe zones, SelectionOrder gamepad navigation, and StudioProbe verification."
mode: auto
builtin: true
enabled: true
---

# 1:1 UI Fidelity, Mobile & Gamepad UX

## Core Rules
- **Reference Parity:** Match panel silhouette, font hierarchy (`GothamBold`/`Montserrat` headers, clean sans body), spacing rhythm, and badge proportions 1:1 to user target.
- **Touch & Mobile:** Keep interactive touch targets >= `44x44` px (`Active = true`) and keep the bottom-right jump/action corner clear.
- **Gamepad & Keyboard:** Configure `NextSelectionUp/Down/Left/Right`, crisp `SelectionImageObject` ring, and `GuiService.SelectedObject` restore on modal close.
- **Reduced Motion:** Offer a reduced-motion bypass skipping camera zooms/shakes while keeping UI responsiveness crisp.

## Anti-Slop Rejection Gates
- Never mark UI done uninspected: run `StudioProbe` (`get_luau_module`) + Play verification ensuring `TextFits == true` and zero zero-sized frames.
