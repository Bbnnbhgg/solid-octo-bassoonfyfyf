# ZeroScript Free - AI Roblox Studio Agent (17 AI providers)

Control Roblox Studio with AI, for free. ZeroScript supports Claude, ChatGPT, DeepSeek, Google Gemini, Google AI Studio, Grok, Mistral Le Chat, Kimi, GLM, Qwen, Arena, Meta AI, Tencent Hunyuan, Duck.ai, DeepAI Chat, Freebuff, and Xiaomi MiMo. It reads and edits scripts, runs Luau, inspects the game tree, and generates assets directly in Roblox Studio.

It's a Chrome/Edge browser extension plus a small local bridge that connects the chat to Roblox Studio through the official MCP server. On ChatGPT, screenshots and image input are disabled on purpose because its free tier limits files separately from messages. On Arena, keep the mode dropdown on **Direct** (ZeroScript only supports Direct mode).

**DeepAI Chat**: Reload the unpacked extension and open [DeepSeek V4.1 Flash](https://deepai.org/chat/deepseek-v4.1-flash) in a fresh tab. Check the model name, leave the composer empty, then click **Start Roblox agent**. Text only. DeepAI may require sign-in or apply limits; no fallback model is selected automatically. Start a new chat after a blocked startup. Keep this tab visible while working. The extension will send the startup prompt and tool results to DeepAI when the agent is active.

## Setup

**Load the extension manually (Edge or Chrome):**
1. Go to `edge://extensions` (Edge) or `chrome://extensions` (Chrome)
2. Enable **Developer mode** (top right toggle)
3. Click **Load unpacked**
4. Select the `zeroscript-extension` folder
5. The extension is now active

**Then set up the Bridge:**
1. **Download the Bridge** from the [GitHub releases page](https://github.com/sebattfg/ZeroScript-Free)
2. **Open Roblox Studio** and load a Place
3. **Enable the MCP server in Roblox Studio** (first time only): click **Assistant AI** in the top bar, then **...** > **Manage MCP Servers** > **Enable Studio as MCP Server**
4. **Run the Bridge** - open `ZeroScript.exe` (Windows) or `MacOS_Start.command` (macOS). The Windows desktop app starts the bridge in the background without a terminal. On macOS, the first launch shows a Gatekeeper warning (normal for any downloaded script): click **Done**, then **System Settings > Privacy & Security**, scroll down, and click **Open Anyway**.
5. Open a supported provider: https://claude.ai, https://chatgpt.com, https://chat.deepseek.com, https://gemini.google.com, https://aistudio.google.com, https://grok.com, https://chat.mistral.ai, https://kimi.ai, https://chat.z.ai, https://chat.qwen.ai, https://arena.ai, https://meta.ai, https://aistudio.tencent.ai, https://yuanbao.tencent.com, https://duck.ai, https://deepai.org/chat/deepseek-v4.1-flash, https://freebuff.com, or https://aistudio.xiaomimimo.com. On Arena use Direct mode.
6. Click **Start session** in the ZeroScript panel
7. Type what you want to build

📺 [Watch the setup tutorial](https://youtu.be/kPKiZLZ9_Ps)

## Architecture (for contributors)

The extension is split between a provider-agnostic core and per-AI-site providers:

```
core/config.js        system prompt, feedback strings, tool categories (global ZS)
core/parser.js        ZeroScript command parsing - pure string logic   (global ZSParse)
core/main.js          agentic loop, UI, camouflage, session state      (uses ZSProvider)
providers/deepseek.js everything DeepSeek-specific: DOM selectors, generation
                      detection, send mechanics, composer modes…       (global ZSProvider)
providers/gemini.js   same interface for Google Gemini (Angular DOM, Quill
                      composer, code-block masking)                    (global ZSProvider)
providers/kimi.js     same interface for Kimi / Moonshot AI (Vue DOM, Lexical
                      composer, segment-code masking)                  (global ZSProvider)
providers/glm.js      same interface for GLM / Z.ai (Svelte DOM, code-block
                      wrapper masking)                                 (global ZSProvider)
providers/qwen.js     same interface for Qwen / chat.qwen.ai (Vue DOM, network-tap
                      SSE stream, Monaco disposal guard)               (global ZSProvider)
providers/qwen-net.js MAIN-world fetch tap for Qwen SSE stream        (injected by manifest)
providers/chatgpt.js  same interface for ChatGPT / chatgpt.com (React DOM,
                      ProseMirror composer, CodeMirror reply reading) (global ZSProvider)
providers/chatgpt-cm.js MAIN-world CodeMirror tap: republishes each code block's
                      TRUE document (the rendered DOM truncates long
                      lines)                                          (injected by manifest)
providers/arena.js    same interface for Arena / arena.ai (React DOM, multi-model
                      playground, A/B-comparison auto-commit, Direct-mode gate) (global ZSProvider)
providers/meta.js     same interface for Meta AI / meta.ai (React DOM, textarea
                      composer, JSON-viewer + code-collapse masking)   (global ZSProvider)
background.js         WebSocket to the local bridge (provider-agnostic)
```

`core/main.js` never touches the host site's DOM directly - it only calls the
`ZSProvider` interface. To integrate another AI site: write a new
`providers/<site>.js` exporting the same interface, then add its URL pattern to
`manifest.json` (`content_scripts` + `host_permissions`) and to
`PROVIDER_URLS` in `background.js`. No core change required.

Smoke tests (plain Node, no dependencies - run them from this directory):

- `node test-parser.js` - the command parser (`core/parser.js`).
- `node test-chatgpt.js` - ChatGPT reply reading (`providers/chatgpt.js`),
  driven against a stub DOM: CodeMirror line joining, the `data-zs-cm`
  MAIN-world tap that long code blocks depend on, and subtree exclusion.

Both print `PASS`/`FAIL` per case and exit non-zero on failure.

## Support

☕ [Ko-fi](https://ko-fi.com/sebattfg) - Robux tip passes available in the extension panel
