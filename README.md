# ZeroScript - Free AI Agent for Roblox Studio

![GitHub stars](https://img.shields.io/github/stars/sebattfg/ZeroScript-Free?style=social)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS-lightgrey)
![License](https://img.shields.io/badge/license-GPL--3.0-blue)

**ZeroScript** is a free browser extension and native desktop bridge that turns Claude, ChatGPT, DeepSeek, Gemini, Google AI Studio, Grok, Mistral Le Chat, Kimi, GLM, Qwen, Arena, Meta AI, Tencent Hunyuan, Duck.ai, Freebuff, or Xiaomi MiMo into a Roblox Studio AI agent.
Control Roblox Studio with AI directly from your browser - read/edit scripts, run Luau, generate assets, all from a normal AI chat. No API key, no terminal, no coding needed.

> 🌐 **Website: [zerodev.tools/zeroscript](https://zerodev.tools/zeroscript)** the free Lemonade.gg / Luamotion alternative for building Roblox games with AI.

Sixteen AI providers are supported: **Claude** (claude.ai), **DeepSeek** (chat.deepseek.com, recommended), **ChatGPT** (chatgpt.com), **Google Gemini** (gemini.google.com), **Google AI Studio** (aistudio.google.com), **Grok** (grok.com), **Mistral Le Chat** (chat.mistral.ai), **Kimi** (kimi.ai), **GLM** (chat.z.ai), **Qwen** (chat.qwen.ai), **Arena** (arena.ai / lmarena.ai), **Meta AI** (meta.ai), **Tencent Hunyuan** (aistudio.tencent.ai / yuanbao.tencent.com), **Duck.ai** (duck.ai), **Freebuff** (freebuff.com), and **Xiaomi MiMo** (aistudio.xiaomimimo.com). On ChatGPT, screenshots and image input are turned off on purpose because the free tier limits files separately from messages. On Arena, use **Direct** mode (ZeroScript blocks Start in Battle / Side-by-Side / Agent modes).

> 💬 **Stuck? Join the [Discord community](https://discord.gg/9aNyZsMWcb)** get help, share feedback, and follow updates.

> *Also known as: ZeroScript Roblox, ZeroScript free download, Roblox Claude agent, Roblox ChatGPT agent, Roblox DeepSeek agent, Roblox Gemini agent, Roblox Google AI Studio agent, Roblox Grok agent, Roblox Mistral agent, Roblox Kimi agent, Roblox GLM agent, Roblox Qwen agent, Roblox Arena agent, Roblox Meta AI agent, Roblox Hunyuan agent, Roblox Duck.ai agent, Roblox Freebuff agent, Roblox Xiaomi MiMo agent, Roblox Studio AI automation, Luau AI, MCP Roblox*

## ⚠️ ZeroScript is Free Beware of Paid Copycats

ZeroScript is 100% free and open-source. It always has been, and it always will be. There is no official paid version, no subscription, and no sign-in required to use the extension.

If you come across a site or extension using the ZeroScript name that asks for payment or account creation, it is **not** this project. The only official links are the ones listed at the top of this README.

## How it works

```
AI chat (16 supported providers) -> ZeroScript Extension -> Bridge (ZeroScript.exe / app.py) -> Roblox Studio
```

The extension runs inside the chat page. When you type a request, it sends commands to the Bridge running on your PC, which drives Roblox Studio through the built-in MCP server.

## Setup

> 📺 **Lost? Watch the [setup tutorial on YouTube](https://youtu.be/kPKiZLZ9_Ps) it covers every step below.**

### 1. Download and install the extension

Download the latest release zip from the **Releases** page (or clone this repo) and extract it. It contains both the **Desktop App / Bridge** and the **extension folder**.

To load the extension:

- Go to `edge://extensions` (Edge) or `chrome://extensions` (Chrome)
- Enable **Developer mode** (top right toggle)
- Click **Load unpacked**
- Select the `zeroscript-extension` folder

### 2. Start Roblox Studio and enable MCP

Open Studio and load a Place, then enable MCP (first time only):

- Click **Assistant AI** in the top bar
- Click **...** (top right of the Assistant panel)
- Click **Manage MCP Servers**
- Click **Enable Studio as MCP Server**

> Not sure where to find these options? The [video tutorial](https://youtu.be/kPKiZLZ9_Ps) shows exactly where to click.

### 3. Run ZeroScript (Desktop App & Bridge)

- **Windows (Native Edition — recommended, zero Python/Node needed):** run `ZeroScript.exe`. It embeds the Rust/Tokio bridge and React/TypeScript UI in a Tauri v2 window with system tray support — closing the window leaves the bridge running silently in the background, and double-clicking the EXE again activates the existing window. *(Legacy Python launchers `ZeroScript.vbs`, `start_app.bat`, and `start.bat` also remain available in the repo.)*
- **macOS:** open `ZeroScript.app` (or double-click `MacOS_Start.command` for the Python launcher). The first time, macOS may show a security warning ("could not verify... free of malware") - click **Done**, then go to **System Settings > Privacy & Security**, scroll to the bottom, and click **Open Anyway**. You only need to do this once.

Once the app or window says **Bridge online**, you're ready to connect.

> **Native Migration Status:** `ZeroScript.exe` and `native/` are a native Tauri v2 + Rust/Tokio migration candidate. Core bridge, MCP tool calls, all 16 provider adapters, skill reads, module/style libraries, AudioLab, Studio Chat, settings, and project memory are implemented. See [native/README.md](native/README.md) and [native/RELEASE-NOTES.md](native/RELEASE-NOTES.md) for current parity notes (the full legacy structural/project Luau audit still lives in `zeroscript_kit/` / `app.py`).

### 4. Start a session

Go to https://claude.ai, https://chat.deepseek.com, https://chatgpt.com, https://gemini.google.com, https://aistudio.google.com, https://grok.com, https://chat.mistral.ai, https://www.kimi.ai, https://chat.z.ai, https://chat.qwen.ai, https://arena.ai, https://www.meta.ai, https://aistudio.tencent.ai, https://duck.ai, https://freebuff.com, or https://aistudio.xiaomimimo.com and open a new chat. The ZeroScript bar appears above the input box. Click **▶︎ Start Roblox agent**. Type what you want to build.

> On Arena, keep the mode dropdown on **Direct** - ZeroScript blocks Start in Battle / Side-by-Side / Agent modes.
> If Gemini or any AI ever claims the bridge is offline mid-chat while Studio is connected, ZeroScript now automatically reminds it and refreshes instructions behind the scenes.

### 5. Watch the setup tutorial

[Watch the setup tutorial on YouTube](https://youtu.be/kPKiZLZ9_Ps)

## What the AI can do

- Read and edit scripts
- Run Luau code directly in Studio
- Inspect the game tree and instances
- Generate meshes, materials, and models
- Browse and insert from the Creator Store
- Control play-testing
- **Apply 24 specialized AAA Agent Skills** — built-in playbooks for **1:1 Game Recreation**, **AAA Animations & Motor6D Procedural Motion**, **Creature Gaits, Facial Rigs & State Machines**, **Movement/Parkour & Camera Feel**, **1:1 Map Design & Biomes**, **Zero-Trust Security, DataStores & Trading**, **Pets, Quests & Lobbies**, **1:1 Reference UI, Mobile & Gamepad UX**, **Interaction Prompts**, **Inventory & Shop UI**, **Melee Hitboxes**, **Physics & Vehicles**, **Ranged Projectiles**, **Rojo Projects**, **Roblox Testing**, UI & HUD Craftsmanship, 3D Building & Architecture, Cutscenes & Camera Choreography, Combat & VFX, Luau Architecture & Networking, NPC AI/Bosses, Lighting & Spatial Audio, Economy & Shops, and Performance Optimization (plus 1-click preset packs and custom `.md` skills)
- **Built-in 60-Gate Luau Auditor, 19 Starter Modules, 12-Genre Style Guide & Local Project Memory** — AIs can automatically route playbooks (`route_skills`), scan scripts (`audit_luau`), pull reusable security/UI/animation modules (`get_luau_module`), inspect 12 genre design tokens (`get_style_guide`), diagnose Roblox bugs (`diagnose_bug`), and persist architecture facts (`memory_read` / `memory_write`), all also available interactively in the Desktop App's **Toolkit** tab
- **Studio Chat, AudioLab & Discord Rich Presence** — Custom OpenAI-compatible API workspace inside the app, ElevenLabs SFX/Audio generation & direct import to Studio `SoundService`, and live Discord Rich Presence status

## New in 1.9.2 (Native + 16-AI Update)

- **Native Desktop App (`ZeroScript.exe` & `ZeroScript.app` via Tauri v2 + Rust/Tokio).** Zero-dependency Windows executable (~3.7 MB) using shared WebView2, embedded Tokio MCP/WebSocket bridge, tray menu, single-instance focus, and automatic `StudioMCP.exe` discovery, alongside universal macOS GitHub Actions build support (`.github/workflows/build-macos.yml`).
- **4 New AI Providers (16 Total).** Added **Tencent Hunyuan** (`aistudio.tencent.ai` / `yuanbao.tencent.com`), **Duck.ai** (`duck.ai`), **Freebuff** (`freebuff.com`), and **Xiaomi MiMo** (`aistudio.xiaomimimo.com`), plus TypeScript-authored extension composer UI (`zeroscript-extension/ui/` & `native/extension-src/`).
- **7 New Roblox Skills (24 Total), Studio Chat, AudioLab & Clean Gamepasses.** Added specialized skills for Interaction Prompts, Inventory/Shop UI, Melee Hitboxes, Physics/Vehicles, Ranged Projectiles, Rojo Projects, and Testing, plus Studio Chat, AudioLab, and updated Roblox tip game passes.
- **Gemini Error Auto-Recovery & Cooldown (`v1.9.2`).** Automatically detects `"I encountered an error doing what you asked. Could you try again?"` on Gemini and transient server errors across providers, automatically clicks Redo/Retry (`↻`) or sends a recovery prompt instead of halting mid-build, adds an injection cooldown (`sendDelayMs`), and blocks internal Gemini sandbox/tool calls that trigger server errors.

## New in 1.9.1

- **All-AI Start Button & Session Startup Fixes.** Fixed Start/Stop/menu buttons hijacking host `<form>`/`<fieldset>` submissions (`type="button"` + event isolation), fixed `startSession()` falsely reporting `Agent active` when startup sending/generation fails or returns an internal error, and added native `openNewChat()` support across all 12 AI providers.
- **Gemini, Google AI Studio, Claude, Grok, Mistral & Kimi Fixes.** Replaced Gemini's fragile Angular `<fieldset>` mount with safe `barAnchor()`, broadened Gemini/Claude/Grok send-button & editor selectors, fixed Grok plain-text assistant turn classification, added auto-clearing of interfering Google AI Studio `Grounding with Google Search` / `URL context` chips at startup, and unified normalized multi-line editor injection across contenteditable providers.

## New in 1.9.0

- **60-Gate Pure-Python Luau Static Auditor (`audit_luau`).** Scans individual Luau scripts or full local folders for Remote security gaps, `UpdateAsync` yield bugs, `RBXScriptConnection` leaks, division by zero, nil receivers, and circular `require()` dependencies — directly from the Desktop App **Toolkit** tab or automatically via any connected AI.
- **19 Battle-Tested Luau Starter Modules (`luau_modules/`).** Ready-to-use `TokenBucket`, `AttackWindow`, `RevisionTrade`, `RevisionGate`, `Finite`, `CriticalSpring`, `ModalTransition`, `HealthBinding`, `ViewportFit`, `StudioProbe`, and more via `list_luau_modules` / `get_luau_module` and in-app preview.
- **4 New AAA Playbooks + Presets.** Added **Zero-Trust Security, DataStores & Trading**, **Pets, Quests, Dialogue & Matchmaking Lobbies**, **1:1 Reference UI, Mobile & Gamepad UX**, and **Creature Gaits, Facial Rigs & Anim State Machines**, plus **Security, Data & LiveOps** and **1:1 UI, Mobile & Polish** preset packs.
- **Smart Skill Router, 12-Genre Style Vocab, Bug Recovery & Local Project Memory.** Interactive task router, 12-genre anti-slop style guide, 12 *Symptom → Probe → Repair → Retest* bug guides, 53 API gotchas, and local secret-filtered architecture memory ledger.

See [CHANGELOG.md](CHANGELOG.md) for older releases.

## Panel status

| Dot | Meaning |
|-----|---------|
| Green | Bridge + Studio ready (a place is open) |
| Yellow | Bridge OK, but Studio isn't usable yet - open Roblox Studio, load a place, or enable its MCP server (hover the dot for the exact reason) |
| Grey | Bridge offline - open `ZeroScript.exe` / `ZeroScript.vbs` (Windows) or `ZeroScript.app` / `MacOS_Start.command` (macOS) |

## Requirements

- **Windows (Native `ZeroScript.exe`):** Windows 10/11 with WebView2 (built into Windows 11 / Edge), Roblox Studio (MCP support built-in), Microsoft Edge or Chrome
- **Windows (Legacy Python) / macOS:** Python 3.9+ (installed automatically on Windows with legacy launchers, or install from [python.org/downloads](https://www.python.org/downloads/) on macOS), Roblox Studio, Edge or Chrome

## Building from source

See [native/README.md](native/README.md) for building the Tauri v2 desktop app (`ZeroScript.exe` / `ZeroScript.app`) and compiling the TypeScript extension sources in `native/extension-src/`.

## Support

ZeroScript is free. If it saves you time: [Ko-fi](https://ko-fi.com/sebattfg) - Robux tip passes available in the extension panel

---

Credit: the idea for connecting other MCP servers (Blender, Sketchfab, etc.) alongside Roblox Studio came from [javnpa](https://github.com/javnpa).

Credit: macOS/Linux support contributed by [archivealf](https://github.com/archivealf).
