# Original desktop UI in Tauri

The desktop UI is the existing `app_ui/index.html`, `app_ui/styles.css`, and `app_ui/app.js` React/Motion application. Its design, sidebar, screens and controls must remain unchanged during the runtime migration. `build-original-ui.mjs` copies these assets verbatim and adds the TypeScript native IPC adapter before the app bundle. Do not replace this UI with a new component layout.

# Native ZeroScript migration

Windows desktop: Tauri v2, Rust and Tokio. Frontend: React, TypeScript and Motion. Browser provider/controller sources are in `extension-src`; its React composer is strictly type-checked. The compatibility controller/provider sources retain the existing DOM behavior and compile with esbuild. They are not yet fully type-annotated.

## Build

Install Rust MSVC and Windows C++ build tools, then run `npm ci` in `frontend`. Run `node build-release.mjs <output-directory>` from this directory. This checks TypeScript, builds frontend assets, compiles the release EXE, builds the extension from TypeScript, and packages runtime files. `Cargo.lock` and the frontend package lock pin dependencies. The complete release has a 10 MB budget enforced by the packager.

The release EXE uses the shared WebView2 installation and a size profile (`opt-level=z`, LTO, one codegen unit, stripped symbols). It embeds the UI and catalog. It discovers StudioMCP directly, retains the existing stdio/loopback WebSocket protocol, runs owned MCP processes without console windows, drains stderr, correlates JSON-RPC IDs, serializes per server, bounds calls, and answers pings while tools run. A tray menu reopens/quits the app; a second GUI launch activates the existing window. Startup waits for a previous bridge port to become free instead of killing processes.

## Data and migration status

Runtime data remains next to the EXE: `config.json`, `app_settings.json`, `project_memory.json`, and `skills/`. The primary Roblox server is protected. `roblox-studio` is the native discovery command; legacy `launch_studio_mcp.py` entries are recognized without executing Python.

See `RELEASE-NOTES.md` for feature coverage and remaining parity gaps. In particular the native Luau reviewer is not equivalent to the legacy structural/project engine. This is a migration candidate. Legacy Python source remains in the project; the old Windows launchers are archived in the Codex work folder for rollback. The packaged runtime contains no Python code, VBS, batch launcher, Node modules, or compiler output.

## Verification

`cargo test --release` checks review tokenization and honest coverage. The native EXE was exercised over a real WebSocket against a mock MCP subprocess: initialize, list, call, concurrent heartbeat, structured errors, skills, module library, memory persistence and protected server removal. The actual Tauri WebView2 window was exercised through native IPC for rendering, tool/skill/module loading and preference persistence. A live Studio session has not yet been exercised.
