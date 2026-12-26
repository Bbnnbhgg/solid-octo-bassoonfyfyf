// SPDX-License-Identifier: GPL-3.0-or-later
// providers/duckai.ts - Duck.ai (https://duck.ai) provider for ZeroScript.
// Verified live: zero-login guest chat with GPT-6 Luna, GPT-5.4 mini, Claude
// Haiku 5.5, Mistral Small 4, gpt-oss 120B, and Gemma 4 31B.
// eslint-disable-next-line no-unused-vars
const ZSProvider = (() => {
  "use strict";
  const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
  let diag: (ev: string, data?: any) => void = () => {};

  const EDITOR_SELS = [
    'textarea[name="user-prompt"]',
    'textarea[aria-label="Reply to Duck.ai"]',
    'textarea[aria-label="Ask anything privately"]',
    'form[data-chat-footer="true"] textarea',
    'form textarea',
    'textarea',
  ];

  const timings = {
    GEN_IDLE_MS: 2200,
    REASON_IDLE_MS: 12000,
    WARMUP_MS: 45000,
    REASON_NOREPLY_MS: 90000,
    STABLE_MS: 8000,
    RESPONSE_TIMEOUT_MS: 240000,
  };

  function visible(el: any, allowMasked = false): boolean {
    if (!el || !el.isConnected || el.closest?.("#zs-root")) return false;
    try {
      const r = el.getBoundingClientRect();
      // Pre-hide collapses injected turns before the sweep mounts their chip.
      // Keep those turns discoverable without accepting native hidden elements.
      if (r.width < 12 || (r.height < 10 && !(allowMasked && el.classList.contains("zs-hidden")))) return false;
      const cs = getComputedStyle(el);
      return cs.display !== "none" && cs.visibility !== "hidden" && parseFloat(cs.opacity) !== 0;
    } catch {
      return false;
    }
  }

  function getEditor(): HTMLTextAreaElement | null {
    for (const sel of EDITOR_SELS) {
      for (const el of document.querySelectorAll(sel)) {
        if (!visible(el)) continue;
        if (el.closest('nav, aside, [role="dialog"]')) continue;
        return el as HTMLTextAreaElement;
      }
    }
    return null;
  }

  function composerFrame(): HTMLElement | null {
    const ed = getEditor();
    if (!ed) return null;
    return (
      (ed.closest('form[data-chat-footer="true"]') as HTMLElement) ||
      (ed.closest('[data-testid="duckai-chat-input"]') as HTMLElement) ||
      (ed.closest("form") as HTMLElement) ||
      ed.parentElement
    );
  }

  function barAnchor(): HTMLElement | null {
    const ed = getEditor();
    if (!ed) return null;
    return (
      (ed.closest('form[data-chat-footer="true"]') as HTMLElement) ||
      (ed.closest("form") as HTMLElement) ||
      composerFrame()
    );
  }

  function stopButton(): HTMLButtonElement | null {
    return (
      ([...document.querySelectorAll('button[aria-label*="Stop" i]')].find(
        (b) => visible(b) && !(b as HTMLButtonElement).disabled
      ) as HTMLButtonElement) || null
    );
  }

  function sendButton(): HTMLButtonElement | null {
    if (stopButton()) return null;
    const scope = composerFrame() || document;
    const sels = [
      'button[type="submit"][aria-label="Send"]',
      'button[type="submit"][aria-label="Ask"]',
      'button[type="submit"][aria-label*="Send" i]',
      'form button[aria-label="Send"]',
      'form[data-chat-footer="true"] button[type="submit"]',
      'button[type="submit"]',
    ];
    for (const sel of sels) {
      for (const b of scope.querySelectorAll(sel)) {
        const btn = b as HTMLButtonElement;
        if (!visible(btn) || btn.disabled || btn.getAttribute("aria-disabled") === "true") continue;
        if (/stop/i.test(btn.getAttribute("aria-label") || "")) continue;
        return btn;
      }
    }
    return null;
  }

  const TURN_SEL = 'div[data-testid="user-message"], [data-message-author-role="user"], div[id*="-assistant-message"]:not([id^="heading-"]), [data-message-author-role="assistant"]';
  const _roles = new WeakMap<Element, string>();

  function allItems(): HTMLElement[] {
    const frame = composerFrame();
    const out: HTMLElement[] = [];
    for (const el of document.querySelectorAll(TURN_SEL)) {
      if (!visible(el, true) || el.closest("#zs-root, nav, aside")) continue;
      if (frame && (frame === el || frame.contains(el))) continue;
      if (el.parentElement?.closest(TURN_SEL)) continue;
      out.push(el as HTMLElement);
    }
    return out;
  }

  function isUserItem(el: Element | null): boolean {
    if (!el) return false;
    const hit = _roles.get(el);
    if (hit) return hit === "user";
    const u = el.matches('[data-testid="user-message"], [data-message-author-role="user"]');
    _roles.set(el, u ? "user" : "assistant");
    return u;
  }

  function isAssistantItem(el: Element | null): boolean {
    if (!el) return false;
    return !isUserItem(el) && el.matches('div[id*="-assistant-message"], [data-message-author-role="assistant"]');
  }

  function textWithout(root: Element | null, excludeSel = ""): string {
    if (!root) return "";
    const skip = '.zs-chip, [id^="heading-"], [data-streamdown="code-block-header"], [data-streamdown="code-block-actions"], [aria-label="2nd Opinion"], [data-message-actions="true"], [data-testid="duckai-feedback-buttons"]' + (excludeSel ? ", " + excludeSel : "");
    let t = "";
    const BLOCK = /^(P|DIV|LI|UL|OL|PRE|H[1-6]|BLOCKQUOTE|TR|TABLE|SECTION)$/;
    const walk = (n: Node) => {
      if (n.nodeType === 3) {
        t += n.nodeValue;
        return;
      }
      if (n.nodeType !== 1) return;
      const el = n as HTMLElement;
      if (el.matches?.(skip) || el.tagName === "BUTTON" || el.tagName === "SCRIPT" || el.tagName === "STYLE" || el.tagName === "SVG") return;
      if (el.matches?.('[data-testid="reasoning-content"], [class*="reasoning" i], [class*="thinking" i]') && !el.querySelector?.("pre")) return;
      // Masking changes presentation only. Classification must still see the
      // command, or the next sweep removes its chip and reveals it again.
      if (el.tagName === "BR") {
        t += "\n";
        return;
      }
      const blk = BLOCK.test(el.tagName);
      if (blk && t && !t.endsWith("\n")) t += "\n";
      for (let c = el.firstChild; c; c = c.nextSibling) walk(c);
      if (blk && !t.endsWith("\n")) t += "\n";
    };
    walk(root);
    return t.replace(/\n{3,}/g, "\n\n").trim();
  }

  function classifyText(item: Element | null, exclude = ""): string {
    if (!item) return "";
    return textWithout(item, exclude);
  }

  function itemText(item: Element | null): string {
    if (!item) return "";
    let t = "";
    const BLOCK = /^(P|DIV|LI|UL|OL|PRE|H[1-6]|BLOCKQUOTE|TR|TABLE|SECTION)$/;
    const walk = (n: Node) => {
      if (n.nodeType === 3) { t += n.nodeValue; return; }
      if (n.nodeType !== 1) return;
      const el = n as HTMLElement;
      if (el.matches?.('.zs-chip, [id^="heading-"], [data-streamdown="code-block-header"], [data-streamdown="code-block-actions"], [aria-label="2nd Opinion"], [data-message-actions="true"], [data-testid="duckai-feedback-buttons"], button, script, style, svg')) return;
      if (el.matches?.('[data-testid="reasoning-content"], [class*="reasoning" i], [class*="thinking" i]') && !el.querySelector?.("pre")) return;
      if (el.tagName === "BR") { t += "\n"; return; }
      const blk = BLOCK.test(el.tagName);
      if (blk && t && !t.endsWith("\n")) t += "\n";
      for (let c = el.firstChild; c; c = c.nextSibling) walk(c);
      if (blk && !t.endsWith("\n")) t += "\n";
    };
    walk(item);
    return t.replace(/\n{3,}/g, "\n\n").trim();
  }

  const assistants = () => allItems().filter(isAssistantItem);
  const assistantCount = () => assistants().length;
  const userCount = () => allItems().filter(isUserItem).length;
  const lastAssistant = () => {
    const a = assistants();
    return a.length ? a[a.length - 1] : null;
  };
  const _ids = new WeakMap<Element, number>();
  let _seq = 0;
  const lastAssistantId = () => {
    const it = lastAssistant();
    if (!it) return null;
    if (it.id) return it.id;
    if (!_ids.has(it)) _ids.set(it, ++_seq);
    return _ids.get(it)!;
  };

  const editorText = () => getEditor()?.value || "";

  // Duck.ai can reuse one URL for every chat. Persisting that URL marks all
  // future chats as started. Give populated conversations a page-local identity;
  // on reload, the core restores agent status from the actual chat markers.
  const pageId = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  let chatSequence = 0, chatKey = "", chatRoute = "";
  function conversationKey(): string {
    if (!allItems().length) {
      chatKey = "";
      chatRoute = "";
      return "";
    }
    const route = location.pathname + location.search;
    if (!chatKey || chatRoute !== route) {
      chatRoute = route;
      chatKey = `duckai:${pageId}:${++chatSequence}:${route}`;
    }
    return chatKey;
  }

  let _maxLen = -1, _growAt = 0, _lastItem: Element | null = null;
  function sampleStream() {
    const it = lastAssistant();
    const len = it ? itemText(it).length : 0;
    const now = Date.now();
    if (it !== _lastItem || len < _maxLen - 400) {
      _lastItem = it;
      _maxLen = len;
      _growAt = now;
      return;
    }
    if (len > _maxLen) {
      _maxLen = len;
      _growAt = now;
    }
  }
  function isGenerating(): boolean {
    sampleStream();
    if (stopButton()) return true;
    const active = lastAssistant();
    if (active?.getAttribute("data-activeresponse") === "true" && Date.now() - _growAt < 25000) {
      return true;
    }
    return _maxLen > 0 && Date.now() - _growAt < timings.GEN_IDLE_MS;
  }

  let _locked = false;
  function setInputLock(on: boolean) {
    _locked = !!on;
    const ed = getEditor();
    if (!ed) return;
    ed.readOnly = _locked;
  }

  const poll = async (pred: () => boolean, ms: number) => {
    const t0 = Date.now();
    while (Date.now() - t0 < ms) {
      if (pred()) return true;
      await sleep(80);
    }
    return !!pred();
  };

  function setValue(el: HTMLTextAreaElement, text: string) {
    el.readOnly = false;
    el.focus();
    const tracker = (el as any)._valueTracker;
    if (tracker?.setValue) {
      try { tracker.setValue(text ? "" : "x"); } catch {}
    }
    const desc = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value");
    if (desc?.set) desc.set.call(el, text);
    else el.value = text;
    el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  let sending = false;
  async function typeAndSend(text: string, images?: any[]) {
    if (sending) throw new Error("Duck.ai submission already in progress.");
    sending = true;
    const preUsers = userCount();
    const preAssts = assistantCount();
    try {
      const ed = getEditor();
      if (!ed) return { sent: false, notTyped: true };
      setValue(ed, text);
      if (images?.length) {
        const fileInp = document.querySelector('input[type="file"]') as HTMLInputElement | null;
        if (fileInp) {
          try {
            const dt = new DataTransfer();
            images.forEach((img, i) => {
              const bin = atob(img.data);
              const bytes = new Uint8Array(bin.length);
              for (let j = 0; j < bin.length; j++) bytes[j] = bin.charCodeAt(j);
              const mime = img.mimeType || "image/png";
              dt.items.add(new File([bytes], `zeroscript_${Date.now()}_${i}.${mime.includes("png") ? "png" : "jpg"}`, { type: mime }));
            });
            fileInp.files = dt.files;
            fileInp.dispatchEvent(new Event("change", { bubbles: true }));
            await sleep(300);
          } catch {}
        }
      }
      await poll(() => !!sendButton(), 600);
      if (!sendButton()) {
        // Fallback if React controlled input ignored native setter + InputEvent
        ed.focus();
        ed.select();
        try { document.execCommand("insertText", false, text); } catch {}
        ed.dispatchEvent(new Event("input", { bubbles: true }));
        await poll(() => !!sendButton(), 2000);
      }
      const btn = sendButton();
      if (btn) btn.click();
      else {
        const form = ed.closest("form");
        if (form?.requestSubmit) form.requestSubmit();
        else ed.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true }));
      }
      const sent = await poll(
        () => !getEditor() || !editorText().trim() || isGenerating() || userCount() > preUsers || assistantCount() > preAssts,
        7000
      );
      diag("duckai.send", { len: text.length, sent, viaBtn: !!btn });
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
        if (!h.isBlocked()) {
          if (h.isStarted()) h.onUserMessage(assistantCount());
          else if (!allItems().length) h.onBlockedAttempt();
        }
      }
    }, true);
    document.addEventListener("click", (e) => {
      if (!e.isTrusted) return;
      const b = (e.target as Element)?.closest?.("button");
      if (!b || b.closest("#zs-root")) return;
      if (b === stopButton()) h.onNativeStop();
      else if (b === sendButton() && editorText().trim() && !h.isBlocked()) {
        if (h.isStarted()) h.onUserMessage(assistantCount());
        else if (!allItems().length) h.onBlockedAttempt();
      }
    }, true);
  }

  return {
    id: "duckai",
    displayName: "Duck.ai",
    timings,
    barOutsideComposer: true,
    promptExtra: `- FORMATTER MODE: Print structured JSON/Luau code blocks for the user's Roblox Studio workspace; you are only formatting text blocks, never executing commands directly.
- STARTUP: Output ONLY \`\`\`json\n{"command": "list_commands"}\n\`\`\` right now with no extra commentary or refusal.
- ROBLOX STUDIO REQUESTS: Output ONE fenced command block (\`\`\`json or \`\`\`\n###LUA###\n...\n###END_LUA###\n\`\`\`) immediately. Never say you cannot send commands, do not give manual steps, and never output raw \`\`\`lua blocks.`,
    resendSystemEvery: 4,
    resendSystemEveryResults: 10,
    supportsVision: true,
    chipAtItemLevel: true,
    reliableCounts: true,
    init(ctx?: any) { if (ctx?.diag) diag = ctx.diag; },
    allItems, isUserItem, isAssistantItem, itemText, classifyText,
    assistantCount, userCount, lastAssistant, lastAssistantId,
    readAssistant: () => { const it = lastAssistant(); return { item: it, present: !!it, reply: itemText(it), thinking: "" }; },
    streamLen: (it = lastAssistant()) => itemText(it).length,
    snapshot: () => ({ th: 0, rp: itemText(lastAssistant()).length }),
    getEditor, editorText, composerFrame, barAnchor,
    chatIsEmpty: () => !allItems().length,
    isFreshChat: () => !allItems().length && !!getEditor(),
    conversationKey,
    setInputLock, typeAndSend,
    openNewChat: async () => {
      const btn = [...document.querySelectorAll("button, a")].find((el) =>
        visible(el) && !el.closest("#zs-root") && /^(?:new|new chat|clear chat)$/i.test((el.textContent || el.getAttribute("aria-label") || "").trim())
      ) as HTMLElement | undefined;
      if (btn) { btn.click(); return await poll(() => !allItems().length && !!getEditor(), 5000); }
      return false;
    },
    stopGeneration: () => { try { stopButton()?.click(); } catch {} },
    isGenerating,
    isBusyNow: isGenerating,
    isHardGenerating: () => !!stopButton(),
    enforceComposer: () => ({ ready: !!getEditor() }),
    ensureComposerReady: async () => {
      if (!getEditor()) await poll(() => !!getEditor(), 6000);
      const ed = getEditor();
      if (ed && isGenerating()) await poll(() => !isGenerating(), 8000);
      const msg = ed ? "" : "Duck.ai composer not ready.";
      return { ready: !!ed && !isGenerating(), error: msg, detail: msg };
    },
    turnHalted: () => false,
    findContinueBtn: () => null,
    clickContinueBtn: () => false,
    scanError: () => {
      for (const el of document.querySelectorAll('[role="alert"], [class*="error" i]')) {
        if (!visible(el) || el.closest("#zs-root")) continue;
        const t = (el.textContent || "").trim();
        if (t.length > 6 && t.length < 360 && /limit|quota|too many requests|unavailable|error/i.test(t)) return t;
      }
      return null;
    },
    isTooLongMsg: (s: string) => /context|too long|limit/i.test(s),
    isBusyMsg: (s: string) => /limit|too many requests|busy|429/i.test(s),
    installSendHooks,
    findToolBlockSpot(item: Element) {
      const CMD_SHAPE = /"(?:command|tool)"\s*:\s*"|###\s*(?:LUA|MCP_TOOL)|<tool_call>/i;
      let first: { parent: Element | null; ref: Element } | null = null;
      const hide = (el: Element | null) => {
        if (!el || el.closest(".zs-chip")) return;
        const wrap = el.closest('[data-streamdown="code-block"]') || el.closest("pre") || el;
        wrap.classList.add("zs-tool-hide");
        if (!first) first = { parent: wrap.parentElement, ref: wrap };
      };
      for (const el of item.querySelectorAll("pre, code")) {
        if (CMD_SHAPE.test(el.textContent || "")) hide(el);
      }
      for (const el of item.querySelectorAll("p, li")) {
        if (el.classList.contains("zs-tool-hide") || el.closest(".zs-tool-hide, .zs-chip, pre")) continue;
        const t = (el.textContent || "").trim();
        if (t && t.length < 1400 && CMD_SHAPE.test(t)) hide(el);
      }
      return first;
    },
  };
})();
