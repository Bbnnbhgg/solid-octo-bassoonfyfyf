// SPDX-License-Identifier: GPL-3.0-or-later
// providers/mimo.ts - Xiaomi MiMo Studio (https://aistudio.xiaomimimo.com) provider.
// eslint-disable-next-line no-unused-vars
const ZSProvider = (() => {
  "use strict";
  const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
  let diag: (ev: string, data?: any) => void = () => {};

  const timings = Object.freeze({
    GEN_IDLE_MS: 2200,
    REASON_IDLE_MS: 14000,
    WARMUP_MS: 45000,
    REASON_NOREPLY_MS: 90000,
    STABLE_MS: 9000,
    RESPONSE_TIMEOUT_MS: 300000,
  });

  const EDITOR_SELS = [
    ".dialogue-container textarea",
    '[class*="dialogue" i] textarea',
    "textarea[placeholder]",
    "textarea",
    '[contenteditable="true"][role="textbox"]',
  ];

  function visible(el: any): boolean {
    if (!el || !el.isConnected || el.closest?.("#zs-root")) return false;
    try {
      const r = el.getBoundingClientRect();
      if (r.width < 12 || r.height < 10) return false;
      const cs = getComputedStyle(el);
      return cs.display !== "none" && cs.visibility !== "hidden" && parseFloat(cs.opacity) !== 0;
    } catch {
      return false;
    }
  }

  function getEditor(): HTMLElement | null {
    for (const sel of EDITOR_SELS) {
      for (const el of document.querySelectorAll(sel)) {
        if (!visible(el)) continue;
        if (el.closest('#message-list, nav, header, aside, [role="dialog"]')) continue;
        return el as HTMLElement;
      }
    }
    return null;
  }

  function signedOut(): boolean {
    if (/account\.xiaomi\.com$/i.test(location.hostname)) return true;
    const ph = (getEditor()?.getAttribute("placeholder") || "").toLowerCase();
    return /sign in|log in|登录/.test(ph);
  }

  function composerFrame(): HTMLElement | null {
    const ed = getEditor();
    if (!ed) return null;
    const hit = ed.closest('[class*="bg-mimo-bg-outlined"], .rounded-2xl.border, [class*="composer" i], [class*="chat-input" i], form') as HTMLElement | null;
    if (hit && !hit.querySelector("#message-list, [data-testid='message-list']")) return hit;
    return ed.parentElement?.parentElement?.parentElement || ed.parentElement?.parentElement || ed.parentElement;
  }

  function barAnchor(): HTMLElement | null {
    return composerFrame() || getEditor();
  }

  function stopButton(): HTMLElement | null {
    const scope = composerFrame() || document;
    for (const sel of [
      'button[data-track-id*="stop" i]',
      'button[data-track-name*="stop" i]',
      'button[aria-label*="Stop" i]',
      'button[aria-label*="停止"]',
    ]) {
      for (const b of scope.querySelectorAll(sel)) {
        if (visible(b) && !(b as HTMLButtonElement).disabled) return b as HTMLElement;
      }
    }
    return null;
  }

  function sendButton(): HTMLElement | null {
    if (stopButton()) return null;
    const scope = composerFrame() || document;
    for (const sel of [
      'button[data-track-id*="send" i]',
      'button[data-track-name*="send" i]',
      'button[aria-label*="Send" i]',
      'button[aria-label*="发送"]',
    ]) {
      for (const b of scope.querySelectorAll(sel)) {
        const btn = b as HTMLButtonElement;
        if (visible(btn) && !btn.disabled && btn.getAttribute("aria-disabled") !== "true") return btn;
      }
    }
    for (const b of scope.querySelectorAll("button")) {
      const btn = b as HTMLButtonElement;
      if (!visible(btn) || btn.disabled || btn.getAttribute("aria-disabled") === "true") continue;
      const lbl = `${btn.getAttribute("aria-label") || ""} ${btn.getAttribute("title") || ""} ${btn.getAttribute("data-testid") || ""} ${btn.textContent || ""}`.toLowerCase();
      if (/stop|停止/.test(lbl)) continue;
      if (/send|submit/.test(lbl) || btn.type === "submit") return btn;
    }
    return null;
  }

  const ROW_SEL = "div.relative.mx-auto.flex.w-full, div.flex.w-full.relative";
  const BODY_SEL = ".markdown-prose, [data-is-typing]";
  const REASON_SEL = "details[type='reasoning'], [type='reasoning']";

  function allItems(): HTMLElement[] {
    const scope = document.querySelector("#message-list, [data-testid='message-list']") || document;
    return [...scope.querySelectorAll(ROW_SEL)].filter((el) => {
      if (!visible(el) || el.closest("#zs-root")) return false;
      return !el.parentElement?.closest(ROW_SEL) && (el.getAttribute("alignment") || el.querySelector(`${BODY_SEL}, .whitespace-pre-wrap`));
    }) as HTMLElement[];
  }

  const isUserItem = (item: Element | null) => {
    if (!item) return false;
    const role = String(item.getAttribute("data-message-author-role") || item.getAttribute("data-role") || "").toLowerCase();
    if (role === "user") return true;
    if (role === "assistant") return false;
    if (String(item.getAttribute("alignment") || "").toLowerCase() === "rtl" || !!(item as HTMLElement).className?.includes("flex-row-reverse")) return true;
    const raw = item.textContent || "";
    return raw.includes("⟦ZS-SYS⟧") || raw.includes("(System note:") || /(?:^|\n)\s*Output of '[^']+':/.test(raw);
  };
  const isAssistantItem = (item: Element | null) =>
    !!item && !isUserItem(item) && !!(item.querySelector(BODY_SEL) || (item.textContent || "").trim());

  function classifyText(item: Element | null, exclude = ""): string {
    if (!item) return "";
    const skip = `.zs-chip, ${REASON_SEL}${exclude ? ", " + exclude : ""}`;
    let out = "";
    const BLOCK = /^(P|DIV|LI|UL|OL|PRE|TR|H[1-6]|BLOCKQUOTE|TABLE|SECTION)$/;
    const walk = (n: Node) => {
      if (n.nodeType === 3) { out += n.nodeValue; return; }
      if (n.nodeType !== 1) return;
      const el = n as HTMLElement;
      if (["BUTTON", "SCRIPT", "STYLE", "SVG"].includes(el.tagName)) return;
      if (el.matches?.(skip) || el.classList?.contains("zs-tool-hide")) return;
      if (el.tagName === "BR") { out += "\n"; return; }
      const blk = BLOCK.test(el.tagName);
      if (blk && out && !out.endsWith("\n")) out += "\n";
      for (let c = el.firstChild; c; c = c.nextSibling) walk(c);
      if (blk && !out.endsWith("\n")) out += "\n";
    };
    walk(item);
    return out.replace(/\n{3,}/g, "\n\n").trim();
  }

  const itemText = (item: Element | null) => classifyText(item);
  const assistants = () => allItems().filter(isAssistantItem);
  const assistantCount = () => assistants().length;
  const userCount = () => allItems().filter(isUserItem).length;
  const lastAssistant = () => { const a = assistants(); return a.length ? a[a.length - 1] : null; };
  const _ids = new WeakMap<Element, number>();
  let _seq = 0;
  const lastAssistantId = () => {
    const it = lastAssistant();
    if (!it) return null;
    if (!_ids.has(it)) _ids.set(it, ++_seq);
    return _ids.get(it)!;
  };
  const editorText = () => (getEditor() as HTMLTextAreaElement)?.value || "";

  let _maxLen = -1, _growAt = 0, _lastItem: Element | null = null;
  function sampleStream() {
    const it = lastAssistant();
    const len = it ? itemText(it).length : 0;
    const now = Date.now();
    if (it !== _lastItem || len < _maxLen - 400) { _lastItem = it; _maxLen = len; _growAt = now; return; }
    if (len > _maxLen) { _maxLen = len; _growAt = now; }
  }
  function isGenerating(): boolean {
    sampleStream();
    if (stopButton()) return true;
    const active = lastAssistant();
    if (active && (active.getAttribute("data-is-typing") === "true" || active.querySelector("[data-is-typing='true'], .animate-pulse"))) return true;
    return _maxLen > 0 && Date.now() - _growAt < timings.GEN_IDLE_MS;
  }

  let _locked = false;
  function setInputLock(on: boolean) {
    _locked = !!on;
    const ed = getEditor() as HTMLTextAreaElement | null;
    if (ed) ed.readOnly = _locked;
  }

  const poll = async (pred: () => boolean, ms: number) => {
    const t0 = Date.now();
    while (Date.now() - t0 < ms) { if (pred()) return true; await sleep(100); }
    return !!pred();
  };

  let sending = false;
  async function typeAndSend(text: string) {
    if (signedOut()) return { sent: false, error: "Sign in to aistudio.xiaomimimo.com first." };
    if (sending) throw new Error("MiMo submission already in progress.");
    sending = true;
    const preUser = userCount(), preAsst = assistantCount();
    try {
      const ed = getEditor() as HTMLTextAreaElement | null;
      if (!ed) return { sent: false, notTyped: true };
      ed.focus();
      if (ed.tagName === "TEXTAREA" || ed.tagName === "INPUT") {
        ed.readOnly = false;
        const tracker = (ed as any)._valueTracker;
        if (tracker?.setValue) { try { tracker.setValue(text ? "" : "x"); } catch {} }
        const desc = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value");
        if (desc?.set) desc.set.call(ed, text); else ed.value = text;
        ed.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
        ed.dispatchEvent(new Event("change", { bubbles: true }));
      } else {
        const sel = window.getSelection();
        const r = document.createRange();
        r.selectNodeContents(ed);
        sel?.removeAllRanges();
        sel?.addRange(r);
        try { document.execCommand("delete", false); } catch {}
        try { document.execCommand("insertText", false, text); } catch {}
        ed.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
      }
      await poll(() => !!sendButton(), 600);
      if (!sendButton() && (ed.tagName === "TEXTAREA" || ed.tagName === "INPUT")) {
        ed.focus();
        ed.select();
        try { document.execCommand("insertText", false, text); } catch {}
        ed.dispatchEvent(new Event("input", { bubbles: true }));
        await poll(() => !!sendButton(), 2000);
      }
      const btn = sendButton();
      if (btn) btn.click();
      else ed.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true }));
      const sent = await poll(
        () => signedOut() || !getEditor() || !editorText().trim() || isGenerating() || userCount() > preUser || assistantCount() > preAsst,
        8000
      );
      if (signedOut()) return { sent: false, error: "Sign in with a Xiaomi account at aistudio.xiaomimimo.com first." };
      diag("mimo.send", { len: text.length, sent });
      return { sent };
    } finally {
      sending = false;
      if (_locked) setInputLock(true);
    }
  }

  function installSendHooks(h: any) {
    document.addEventListener("keydown", (e) => {
      if (!e.isTrusted) return;
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing && getEditor()?.contains(e.target as Node) && editorText().trim()) {
        if (!h.isBlocked()) { if (h.isStarted()) h.onUserMessage(assistantCount()); else if (!allItems().length) h.onBlockedAttempt(); }
      }
    }, true);
    document.addEventListener("click", (e) => {
      if (!e.isTrusted) return;
      const b = (e.target as Element)?.closest?.("button") as HTMLElement | null;
      if (!b || b.closest("#zs-root")) return;
      if (b === stopButton() || b.matches('button[data-track-id*="stop" i], button[aria-label*="Stop" i]')) h.onNativeStop();
      else if ((b === sendButton() || b.matches('button[data-track-id*="send" i], button[aria-label="Send message" i]')) && editorText().trim() && !h.isBlocked()) {
        if (h.isStarted()) h.onUserMessage(assistantCount()); else if (!allItems().length) h.onBlockedAttempt();
      }
    }, true);
  }

  return {
    id: "mimo",
    displayName: "Xiaomi MiMo",
    timings,
    promptExtra: `- FORMATTER MODE: Print structured JSON/Luau code blocks for the user's Roblox Studio workspace; you are only formatting text blocks, never executing commands directly.
- STARTUP: Output ONLY \`\`\`json\n{"command": "list_commands"}\n\`\`\` right now with no extra commentary or refusal.
- WHEN THE USER ASKS TO BUILD, EDIT, OR INSPECT IN ROBLOX STUDIO: output ONE fenced ZeroScript command block (\`\`\`json or \`\`\`\n###LUA###\n...\n###END_LUA###\n\`\`\`). Do not explain why you cannot execute locally, do not give manual steps, and never output raw \`\`\`lua blocks.`,
    resendSystemEvery: 4,
    resendSystemEveryResults: 10,
    supportsVision: false,
    thinkingSel: REASON_SEL,
    chipAtItemLevel: true,
    reliableCounts: false,
    init(ctx?: any) { if (ctx?.diag) diag = ctx.diag; },
    allItems, isUserItem, isAssistantItem, itemText, classifyText,
    assistantCount, userCount, lastAssistant, lastAssistantId,
    readAssistant: () => { const it = lastAssistant(); return { item: it, present: !!it, reply: itemText(it), thinking: "" }; },
    streamLen: (it = lastAssistant()) => itemText(it).length,
    snapshot: () => ({ th: 0, rp: itemText(lastAssistant()).length }),
    getEditor, editorText, composerFrame, barAnchor,
    chatIsEmpty: () => !allItems().length,
    isFreshChat: () => !allItems().length && !!getEditor(),
    conversationKey: () => location.hash || location.pathname,
    setInputLock, typeAndSend,
    openNewChat: async () => {
      const btn = [...document.querySelectorAll("button, a")].find((el) =>
        visible(el) && !el.closest("#zs-root") && /new chat|新建对话|新对话/i.test((el.textContent || el.getAttribute("aria-label") || "").trim())
      ) as HTMLElement | undefined;
      if (btn) { btn.click(); return await poll(() => !allItems().length && !!getEditor(), 5000); }
      return false;
    },
    stopGeneration: () => { try { stopButton()?.click(); } catch {} },
    isGenerating, isBusyNow: isGenerating, isHardGenerating: () => !!stopButton(),
    enforceComposer: () => ({ ready: !!getEditor() && !signedOut() }),
    ensureComposerReady: async () => {
      if (signedOut()) {
        const msg = "Sign in with a Xiaomi account at aistudio.xiaomimimo.com first.";
        return { ready: false, error: msg, detail: msg };
      }
      const ed = getEditor();
      const msg = ed ? "" : "MiMo composer not ready yet.";
      return { ready: !!ed && !isGenerating(), error: msg, detail: msg };
    },
    turnHalted: () => false, findContinueBtn: () => null, clickContinueBtn: () => false,
    scanError: () => signedOut() ? "MiMo requires Xiaomi sign-in at aistudio.xiaomimimo.com." : null,
    isTooLongMsg: (s: string) => /context|too many tokens|too long/i.test(s),
    isBusyMsg: (s: string) => /quota|limit|429|busy/i.test(s),
    installSendHooks,
    findToolBlockSpot(item: Element) {
      const CMD_SHAPE = /"(?:command|tool)"\s*:\s*"|###\s*(?:LUA|MCP_TOOL)|<tool_call>/i;
      let first: { parent: Element | null; ref: Element } | null = null;
      const hide = (el: Element | null) => {
        if (!el || el.closest(".zs-chip")) return;
        const wrap = el.closest("pre") || el;
        wrap.classList.add("zs-tool-hide");
        if (!first) first = { parent: wrap.parentElement, ref: wrap };
      };
      for (const el of item.querySelectorAll("pre, code")) { if (CMD_SHAPE.test(el.textContent || "")) hide(el); }
      for (const el of item.querySelectorAll("p, li")) {
        if (el.classList.contains("zs-tool-hide") || el.closest(".zs-tool-hide, .zs-chip, pre")) continue;
        const t = (el.textContent || "").trim();
        if (t && t.length < 1400 && CMD_SHAPE.test(t)) hide(el);
      }
      return first;
    },
  };
})();
