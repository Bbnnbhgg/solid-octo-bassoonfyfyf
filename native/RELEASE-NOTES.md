# ZeroScript native edition

Start `ZeroScript.exe`. The app runs its Tokio bridge in the same process. Python, Node.js, batch files, and VBScript are not runtime dependencies. Windows WebView2 must be installed; its shared runtime is intentionally not bundled.

Close the previous ZeroScript/Python bridge before usimemoryng the native bridge on port 17613. If that port is occupied, the app waits and retries without terminating other processes. Close the window to keep the bridge in the tray. Use the tray menu to reopen or quit the app.

Load the included `zeroscript-extension` folder through Chrome/Edge's **Load unpacked**, then refresh AI chat tabs. The extension retains all twelve provider adapters. React controls are authored in TypeScript; browser scripts are compiled from the TypeScript compatibility sources.

The native backend supports MCP stdio initialization, tool discovery/calls, per-server serialization, responsive WebSocket heartbeats, managed subprocesses, reconnects, server additions/removal, protected primary Roblox configuration, skill reads/toggles, modules, style data, project , activity and settings. Roblox Studio's installed `StudioMCP.exe` is discovered directly without a Python launcher. Existing project configuration, skill files, preferences and memory formats are reused.

## Migration limits

This build is a native migration candidate, not full legacy feature parity. The native Luau candidate reviewer explicitly reports incomplete coverage and unexecuted gates; the legacy structural/dataflow/project analyzer has not been reproduced. The original desktop UI, skill/prompt editors and preset controls are restored. Directory audit and complete legacy structural-analysis parity remain incomplete. The release does not silently run Python to provide those features. Unsupported toolkit requests return a structured error.

Keep the source project's legacy version available until the workflows you need have been validated. Do not interpret an absent native audit finding as proof of safety.

## Size and verification

See `size-report.json` for executable and complete release sizes. Compiler output, npm packages, Cargo caches, source trees, and WebView2 are excluded from the distributable. Protocol tests use a real native EXE and mock MCP process; UI tests use the actual Tauri WebView2 window and native IPC. A live Roblox session has not yet been exercised with this release.
