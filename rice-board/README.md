# Chess.com Rice Board (Zero-Lag)

Custom **Jasmine & Wild Rice** board replacement for Chess.com (**Live, Daily, Puzzles, and Analysis**) shipped as both a Tampermonkey userscript and matching self-contained ON/OFF toggle bookmarklets, plus generated AI macro rice textures and a pixel-exact 8×8 composite board.

## Files in `rice-board/`

| File | Description |
| --- | --- |
| `chesscom-rice-board.user.js` | Tampermonkey userscript (`@match https://www.chess.com/*`, `@run-at document-start`, `@grant GM_addStyle`) |
| `bookmarklet.txt` | Ready-to-copy single-line ON/OFF toggle bookmarklet (with verbatim `var RICE_BOARD_URL='';` near the start) |
| `bookmarklet-prompt.txt` | Same ON/OFF toggle bookmarklet with the `prompt()` URL popup when turning ON (turning OFF skips the prompt) |
| `bookmarklet-src.js` | Readable source for both bookmarklets |
| `build.mjs` | Zero-dependency minifier & test runner (syntax, WHATWG `javascript:` URL check, Shadow DOM, drag deferral, toggle cleanup, URL validation/escaping) |
| `preview.html` + `server.mjs` | Interactive preview & installer studio (run `node rice-board/server.mjs`) |
| `rice-board-exact-8x8.jpg` | **Recommended (`1536×1536`, 1.1 MB)** — exact 8×8 composite assembled from the two seamless macro textures (`a8` light, `a1` dark, 64 unique rotated/flipped crops, zero border) |
| `rice-board-exact-8x8-768.jpg` | **Fast-load (`768×768`, 259 KB)** — compact exact 8×8 composite |
| `white-rice-texture.png` | Seamless `1024×1024` white jasmine rice macro tile (`WHITE_RICE_TEXTURE_URL`) |
| `black-rice-texture.png` | Seamless `1254×1254` black wild rice macro tile (`BLACK_RICE_TEXTURE_URL`) |
| `rice-board-8x8.png` | Raw `1536×1536` AI generation from Prompt #1 (rendered a **4×4** grid — use `rice-board-exact-8x8.jpg` for Chess.com alignment) |

## Quick Install

### Option A — Tampermonkey Userscript
1. Open Tampermonkey → **Create a new script**.
2. Paste `rice-board/chesscom-rice-board.user.js` and save (`Ctrl+S` / `Cmd+S`).
3. Leave `RICE_BOARD_URL = ''` to use the built-in procedural `768×768` baked JPEG (cached once per session in `sessionStorage`), **or** paste an `https://` URL to a hosted copy of `rice-board-exact-8x8.jpg` (no CORS required).
4. Alternatively set `WHITE_RICE_TEXTURE_URL` and/or `BLACK_RICE_TEXTURE_URL` (requires a CORS-enabled host such as GitHub raw, jsDelivr, Cloudflare R2, or Imgur) to bake a custom `768×768` board with 64 unique rotated/offset square crops.

### Option B — Self-Contained ON/OFF Bookmarklet
1. Create a new browser bookmark (or drag the pill from `preview.html` directly to your bookmarks bar).
2. Paste the entire single line from `rice-board/bookmarklet.txt` into the bookmark **URL** field.
   - Want a popup asking for `RICE_BOARD_URL` when enabling? Use `rice-board/bookmarklet-prompt.txt` (replaces `var RICE_BOARD_URL='';` with `var RICE_BOARD_URL=prompt('Rice Board image URL (blank = built-in):','')||'';`).
3. Click once on `chess.com` to turn **ON**, click again to turn **OFF** (removes document & Shadow DOM `<style>` tags, disconnects `MutationObserver`, restores `history.pushState` / `history.replaceState`).

## Key Performance & Reliability Safeguards
- **Stylesheet-only (`GM_addStyle`):** Never writes inline `board.style.*` so Live `/play` never turns invisible.
- **Raster JPEG baking + `sessionStorage` cache:** Bakes a `768×768` JPEG once via offscreen `<canvas>` instead of live SVG patterns.
- **Throttled (250 ms) `MutationObserver` + SPA hooks:** Watches `childList` only (never `attributes`), injects into open Shadow DOM roots, and hooks `history.pushState` / `replaceState` + `popstate` / `hashchange`.
- **Drag deferral:** Defers all DOM / Shadow DOM syncs while `.piece.dragging` is active and flushes after release.
- **Zero-blur rendering:** Single-pass GPU color-matrix filters on white/black pieces (no `drop-shadow()` Gaussian blurs), zero-blur `paint-order: stroke fill` (`0.28em`) on coordinates, and zero overrides of `transform`, `transition`, or `pointer-events` on `.piece`.
- **WHATWG `javascript:` bookmarklet safety:** Zero raw `#` characters (avoids URL fragment truncation) and zero accidental `%XX` escape pairs.

## Rebuild & Verify

```bash
node rice-board/build.mjs
```
