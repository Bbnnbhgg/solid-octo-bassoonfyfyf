# World Rice Championship 2026 — Chess.com Rice Pieces Pack (Worker Host)

Cloudflare Worker & Static Assets integration hosting the **World Rice Championship 2026 (v2.1.1 Mobile-Calibrated)** exact-match Chess.com rice pieces pack: interactive 60fps animated demo & installer page, Tampermonkey userscript, 1-click HD & Lite bookmarklets, warm wood 8×8 boards, sprite sheet, and individual CORS-enabled piece PNGs.

## Hosted Routes

| Route | Description |
| --- | --- |
| `/` or `/rice-pieces-installer.html` | Interactive 60fps animated board demo, 1-click Tampermonkey/bookmarklet installer, and hosted URLs config generator |
| `/chess-com-rice-pieces.user.js` | Tampermonkey userscript v2.1.1 (`text/javascript; charset=utf-8` for 1-click extension install) |
| `/bookmarklet-rice-pieces.txt` | 1-click HD WebP + 60fps animation bookmarklet (~60.6 KB) |
| `/bookmarklet-rice-pieces-lite.txt` | 1-click Lite procedural + scatter + 60fps animation bookmarklet (~21.2 KB) |
| `/wood-board-8x8.jpg` / `/wood-board-8x8.png` | Soft birch & cedar 8×8 board textures |
| `/rice-pieces-sheet.png` | Full 12-piece canonical sprite sheet |
| `/sprites/{wp,wn,wb,wr,wq,wk,bp,bn,bb,br,bq,bk}.png` | 12 canonical RGBA rice piece PNG sprites (`Access-Control-Allow-Origin: *`) |
| `/api/pack` | JSON manifest of all hosted URLs for the current Worker origin |
| `POST /whitelist` & `GET /checkWhitelist` | Existing GitHub-backed whitelist endpoints (preserved) |

## Local Development

```bash
npx wrangler dev --ip 0.0.0.0 --port 8787 --local
```

## Deploy to Cloudflare Workers

```bash
npx wrangler deploy
```

All static files in `./public` are uploaded automatically via Cloudflare Workers Static Assets (`[assets]` binding `ASSETS` in `wrangler.toml`) and served through `worker.ts` with `Access-Control-Allow-Origin: *` and `Cross-Origin-Resource-Policy: cross-origin` so Chess.com can load custom board and sprite URLs directly.
