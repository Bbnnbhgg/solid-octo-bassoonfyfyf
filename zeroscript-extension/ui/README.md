# Composer UI

The composer bar uses React and Motion. The production bundle, font, and original logo are local. Loading the unpacked extension requires no Node.js, install command, network CDN, or build step.

`composer.jsx` defines the stable control shell. The existing controller in `core/main.js` owns status text, enabled states, visibility, and agent actions. React mounts once inside `#zs-bar`; do not re-render the shell over controller-owned children. The bar can move between provider mounts without moving React's event boundary away from its controls.

The supplied logo PNG is embedded unchanged. Its 60 × 32 screenshot contains a centered square mark. CSS crops the surrounding margin without altering the mark. A larger original is required to add real image detail.

The Inter variable font is bundled with its OFL license. Motion hover and press effects respect reduced motion. The CSS also disables transforms and animations when the user requests reduced motion. Bar styles and container queries support fixed, anchored, and inline mounts, light and dark themes, and narrow composers.

## Optional maintainer rebuild

From this directory, run `npm ci` and `npm run build` after editing `composer.jsx`. Commit `composer.js` and `composer.js.LEGAL.txt` with source changes. The same build command packages the desktop React shell from `../../app_ui/workspace.jsx` and controller from `../../app_ui/app-controller.js` into `../../app_ui/app.js`, and combines the app styles into `../../app_ui/styles.css`. Base styling remains in `../overlay.css`; the refined bar uses `composer-refined.css`, and the app uses `../../app_ui/workspace.css`. Dependencies are development-only and pinned in the lockfile.

Reload the unpacked extension, then refresh existing AI chat tabs after changing the bundle or manifest.

## Verification

The composer was exercised in headless Microsoft Edge using the actual UI controller with mocked provider and bridge state: Start/Stop delegation, stopping state, menu opening, Escape focus, offline gating, anchored and inline placement, reduced motion, and 280/320/420/640/900 px layouts. Light and dark previews were visually inspected. The restored logo alpha channel was inspected: transparent pixels are present and there are no opaque black pixels. App navigation, live offline/reconnect changes, motion settings, and reduced motion were exercised against mocked local API data. All 12 provider entries load the bundle before `core/main.js`.

This verifies the UI integration in a local harness. Live AI-provider DOM behavior and an actual Roblox session were not exercised. `test-parser.js` and `test-chatgpt.js` are absent from this checkout. Parser and provider source files were not changed.
