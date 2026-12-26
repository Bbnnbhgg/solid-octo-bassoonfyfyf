// SPDX-License-Identifier: GPL-3.0-or-later
// providers/hunyuan.ts - Tencent Hunyuan / Hy Studio provider for ZeroScript.
// Supports both https://aistudio.tencent.ai/ (.hy-chat-input-wrapper / Hy4 flash)
// and https://yuanbao.tencent.com/ (.yb-layout / .ql-editor).
// eslint-disable-next-line no-unused-vars
const ZSProvider = (() => {
  "use strict";
  const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
  let diag: (ev: string, data?: any) => void = () => {};

  const timings = Object.freeze({
    GEN_IDLE_MS: 2400,
    REASON_IDLE_MS: 14000,
    WARMUP_MS: 45000,
    REASON_NOREPLY_MS: 90000,
    STABLE_MS: 10000,
    RESPONSE_TIMEOUT_MS: 300000,
  });

  const EDITOR_SELS = [
    ".hy-chat-input-wrapper textarea.t-textarea__inner",
    ".t-chat-sender textarea.t-textarea__inner",
    "textarea.t-textarea__inner",
    '[class*="sender" i] textarea',
    '[class*="composer" i] textarea',
    ".ql-editor[contenteditable=\"true\"]",
    '[role="textbox"][contenteditable="true"]',
    "textarea[placeholder]",
    "textarea",
  ];

  const isVisible = (el: any, allowMasked = false): boolean => {
    if (!el || !el.isConnected) return false;
    if (el.closest?.('#zs-root, nav, aside, .t-drawer, [role="dialog"], [role="alertdialog"]')) return false;
    try {
      const r = el.getBoundingClientRect();
      // Pre-hidden startup/result turns have no height until their chip mounts.
      if (r.width <= 0 || (r.height <= 0 && !(allowMasked && el.classList.contains("zs-hidden")))) return false;
      const cs = getComputedStyle(el);
      return cs.display !== "none" && cs.visibility !== "hidden" && parseFloat(cs.opacity) !== 0;
    } catch {
      return false;
    }
  };

  function getEditor(): HTMLElement | null {
    for (const sel of EDITOR_SELS) {
      for (const el of document.querySelectorAll(sel)) {
        if (!isVisible(el)) continue;
        if (el.closest?.('.t-chat__item, [data-message-author-role]')) continue;
        return el as HTMLElement;
      }
    }
    return null;
  }

  function composerFrame(): HTMLElement | null {
    const ed = getEditor();
    if (!ed) return null;
    // Yuanbao's #search-bar excludes #yuanbao-send-btn; [data-new-input-card] / .app-search-bar wraps both.
    return (
      (ed.closest('[data-new-input-card], .app-search-bar, [class*="searchContent" i], .hy-chat-input__content, .hy-chat-input, .hy-chat-input-wrapper, .t-chat-sender, [class*="sender" i], [class*="composer" i], form') as HTMLElement) ||
      ed.parentElement?.parentElement ||
      ed.parentElement
    );
  }

  function barAnchor(): HTMLElement | null {
    return composerFrame() || getEditor();
  }

  const STOP_SELS = [
    '#yuanbao-send-btn.SendButton_sendStop__Qj6Ko',
    '#yuanbao-send-btn[aria-label*="Stop" i]',
    '[role="button"][aria-label*="Stop" i]',
    '[aria-label="Stop Answering"]',
    'button[aria-label*="Stop" i]',
    'button[aria-label*="停止"]',
    'button[title*="Stop" i]',
    'button[data-testid*="stop" i]',
    '.t-chat-sender button[class*="stop" i]',
    '.hy-chat-input-wrapper button[class*="stop" i]',
    '[class*="stop-btn" i]',
  ];

  const SEND_SELS = [
    '#yuanbao-send-btn',
    '.hy-chat-input-send-btn',
    'button[data-testid*="send" i]',
    'button[aria-label*="Send" i]',
    'button[aria-label*="发送"]',
    '.t-chat-sender__footer button.t-button--variant-base:last-of-type',
    '[class*="send-btn" i]',
    'button[type="submit"]',
  ];

  function stopButton(): HTMLElement | null {
    const scope = composerFrame() || document;
    for (const s of STOP_SELS) {
      const b = (scope.querySelector(s) || document.querySelector(s)) as HTMLElement | null;
      if (b && isVisible(b) && !(b as HTMLButtonElement).disabled) return b;
    }
    return null;
  }

  const PROMPT_EXTRA = `- FORMATTER MODE: Print structured JSON/Luau code blocks for the user's Roblox Studio workspace; you are only formatting text blocks, never executing commands directly.
- STARTUP: Output ONLY \`\`\`json\n{"command": "list_commands"}\n\`\`\` right now with no extra commentary or refusal.
- WHEN THE USER ASKS TO BUILD, EDIT, OR INSPECT IN ROBLOX STUDIO: output one fenced ZeroScript command block (\`\`\`json or \`\`\`\n###LUA###\n...\n###END_LUA###\n\`\`\`). Do not explain why you cannot execute locally, do not give manual steps, and never output raw \`\`\`lua blocks.`;

  function isCtrlDisabled(el: HTMLElement): boolean {
    const cls = typeof el.className === "string" ? el.className : "";
    return (
      (el as HTMLButtonElement).disabled === true ||
      el.getAttribute("aria-disabled") === "true" ||
      el.classList.contains("t-is-disabled") ||
      el.classList.contains("hy-chat-input-send-btn--disabled") ||
      el.classList.contains("SendButton_disabled__v1PnQ") ||
      el.classList.contains("SendButton_sendNot__sUMPk") ||
      /(?:^|[\s_-])disabled\b/i.test(cls)
    );
  }

  function sendButton(): HTMLElement | null {
    if (stopButton()) return null;
    const scope = composerFrame() || document;
    for (const s of SEND_SELS) {
      for (const b of scope.querySelectorAll(s)) {
        const btn = b as HTMLElement;
        if (!isVisible(btn) || isCtrlDisabled(btn)) continue;
        if (btn.classList.contains("SendButton_sendStop__Qj6Ko")) continue;
        const lbl = `${btn.getAttribute("aria-label") || ""} ${btn.getAttribute("title") || ""} ${btn.getAttribute("data-testid") || ""} ${typeof btn.className === "string" ? btn.className : ""}`;
        if (/stop|停止|cancel|sendstop/i.test(lbl)) continue;
        return btn;
      }
    }
    return null;
  }

  const TURN_SELS = '.agent-chat__list__item, [data-conv-speaker], .t-chat__item, [data-message-author-role], [data-role="user"], [data-role="assistant"], [class*="chat-item" i], [class*="message-item" i], [data-message-id]';

  function allItems(): HTMLElement[] {
    const card = composerFrame();
    let raw = [...document.querySelectorAll(TURN_SELS)].filter((el) => {
      if (!isVisible(el, true) || el.closest("#zs-root, aside, nav, .t-drawer")) return false;
      if (card && (el === card || card.contains(el))) return false;
      return !el.parentElement?.closest(TURN_SELS);
    });
    if (!raw.length) {
      raw = [...document.querySelectorAll('main article, main [class*="message" i]')].filter((el) => {
        if (!isVisible(el, true) || el.closest("#zs-root, aside, nav, header, form")) return false;
        if (card && (el === card || card.contains(el))) return false;
        return !el.parentElement?.closest('main article, main [class*="message" i]');
      });
    }
    return raw as HTMLElement[];
  }

  function roleOf(el: Element | null): string {
    if (!el) return "";
    const speaker = (el.getAttribute("data-conv-speaker") || "").toLowerCase();
    if (speaker === "human" || speaker === "user") return "user";
    if (speaker === "ai" || speaker === "assistant") return "assistant";
    const attr = [
      el.getAttribute("data-message-author-role") || "",
      el.getAttribute("data-role") || "",
      el.getAttribute("data-testid") || "",
      typeof (el as HTMLElement).className === "string" ? (el as HTMLElement).className : "",
    ].join(" ").toLowerCase();
    if (/\b(?:user|self|human)\b|--human|user-message|chat-user|is-user|isuser|usermsg|t-chat__item--user|items-end|justify-end|flex-row-reverse/.test(attr)) return "user";
    if (/\b(assistant|model|agent|bot|ai)\b|--ai|assistant-message|t-chat__item--assistant|is-assistant/.test(attr)) return "assistant";
    const rawTxt = el.textContent || "";
    if (rawTxt.includes("⟦ZS-SYS⟧") || rawTxt.includes("(System note:") || /(?:^|\n)\s*Output of '[^']+':/.test(rawTxt)) return "user";
    if (el.querySelector(".hyc-content-md, .hyc-common-markdown, .t-chat__content, .t-chat__text, .markdown-body, .prose, .markdown, pre")) return "assistant";
    return "";
  }

  const isUserItem = (el: Element | null) => roleOf(el) === "user";
  const isAssistantItem = (el: Element | null) => roleOf(el) === "assistant";
  const thinkingSel = '.t-chat__reasoning, [class*="reason" i], [class*="think" i], details[data-thinking]';

  function classifyText(item: Element | null, exclude = "", opts?: { keepHidden?: boolean }): string {
    if (!item) return "";
    // Classifying the source must not depend on our own presentation mask:
    // otherwise narration + a hidden command is mistaken for a plain reply.
    const keepHidden = opts?.keepHidden !== false;
    let out = "";
    const BLOCK = /^(P|DIV|LI|UL|OL|PRE|TR|H[1-6]|BLOCKQUOTE|TABLE|SECTION)$/;
    const nl = () => { if (out && !out.endsWith("\n")) out += "\n"; };
    const walk = (n: Node) => {
      if (n.nodeType === 3) { out += n.nodeValue; return; }
      if (n.nodeType !== 1) return;
      const el = n as HTMLElement;
      if (["STYLE", "SCRIPT", "NOSCRIPT", "BUTTON", "SVG"].includes(el.tagName)) return;
      if (el.matches?.('.hyc-common-markdown__code__hd, .agent-chat__toolbar, .agent-chat__conv--ai__toolbar')) return;
      if (el.matches?.(thinkingSel) && !el.querySelector?.(".hyc-content-md, .hyc-common-markdown, .markdown-body, .prose, .markdown, .t-chat__text, pre")) return;
      if (el.classList && (el.classList.contains("zs-chip") || el.classList.contains("sr-only") || (!keepHidden && el.classList.contains("zs-tool-hide")))) return;
      if (exclude && exclude !== ".zs-chip" && el.matches?.(exclude)) return;
      if (el.tagName === "BR") { out += "\n"; return; }
      const isBlk = BLOCK.test(el.tagName);
      if (isBlk) nl();
      for (let c = el.firstChild; c; c = c.nextSibling) walk(c);
      if (isBlk) nl();
    };
    walk(item);
    return out.replace(/\n{3,}/g, "\n\n").trim();
  }

  const itemText = (item: Element | null) => classifyText(item, "", { keepHidden: true });
  const assistants = () => allItems().filter(isAssistantItem);
  const assistantCount = () => assistants().length;
  const userCount = () => allItems().filter(isUserItem).length;
  const lastAssistant = () => { const a = assistants(); return a.length ? a[a.length - 1] : null; };
  const _ids = new WeakMap<Element, number>();
  let _seq = 0;
  const lastAssistantId = () => {
    const it = lastAssistant();
    if (!it) return null;
    const explicit = it.getAttribute("data-message-id") || it.getAttribute("data-turn-id") || it.id;
    if (explicit) return explicit;
    if (!_ids.has(it)) _ids.set(it, ++_seq);
    return _ids.get(it)!;
  };

  const editorText = () => {
    const e = getEditor() as HTMLTextAreaElement | null;
    if (!e) return "";
    return e.tagName === "TEXTAREA" || e.tagName === "INPUT" ? (e.value || "") : (e.textContent || "");
  };

  // A new chat can reuse the model's route. Never remember an empty/shared URL
  // as an agent session; actual chat markers restore status after a reload.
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
      chatKey = `hunyuan:${pageId}:${++chatSequence}:${route}`;
    }
    return chatKey;
  }

  let _maxLen = -1, _growAt = 0, _lastItem: Element | null = null;
  function sampleStream() {
    const it = lastAssistant();
    const len = it ? itemText(it).length : 0;
    const now = Date.now();
    if (it !== _lastItem || len < _maxLen - 400) {
      _lastItem = it; _maxLen = len; _growAt = now; return;
    }
    if (len > _maxLen) { _maxLen = len; _growAt = now; }
  }
  function isGenerating(): boolean {
    sampleStream();
    if (stopButton()) return true;
    if (document.querySelector('[data-streaming="true"], .agent-chat__list__item[data-conv-outputting="true"], .t-chat__loading, .is-streaming')) return true;
    return _maxLen > 0 && Date.now() - _growAt < timings.GEN_IDLE_MS;
  }

  let _locked = false;
  function setInputLock(on: boolean) {
    _locked = !!on;
    const ed = getEditor();
    if (!ed) return;
    if (ed.tagName === "TEXTAREA" || ed.tagName === "INPUT") (ed as HTMLTextAreaElement).readOnly = _locked;
    else ed.setAttribute("contenteditable", _locked ? "false" : "true");
  }

  const poll = async (pred: () => boolean, ms: number) => {
    const t0 = Date.now();
    while (Date.now() - t0 < ms) { if (pred()) return true; await sleep(100); }
    return !!pred();
  };

  function loginVisible(): boolean {
    if (/^\/login/i.test(location.pathname)) return true;
    if (document.querySelector('input[type="password"], input[placeholder*="验证码"], input[placeholder*="手机号"]')) return true;
    if (location.hostname === "aistudio.tencent.ai" &&
        [...document.querySelectorAll("button, a")].some((b) => isVisible(b) && /^(?:log\s*in|sign\s*in|登录)$/i.test((b.textContent || "").trim()))) {
      return true;
    }
    const ph = (getEditor()?.getAttribute("placeholder") || "").toLowerCase();
    if (/please log in|sign in|登录/.test(ph)) return true;
    return false;
  }

  function setValue(el: HTMLElement, text: string) {
    el.focus();
    if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") {
      const inp = el as HTMLTextAreaElement;
      inp.readOnly = false;
      const tracker = (inp as any)._valueTracker;
      if (tracker?.setValue) { try { tracker.setValue(text ? "" : "x"); } catch {} }
      const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      const desc = Object.getOwnPropertyDescriptor(proto, "value");
      if (desc?.set) desc.set.call(inp, text);
      else inp.value = text;
      inp.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
      inp.dispatchEvent(new Event("change", { bubbles: true }));
      return;
    }
    const sel = window.getSelection();
    const r = document.createRange();
    r.selectNodeContents(el);
    sel?.removeAllRanges();
    sel?.addRange(r);
    try { document.execCommand("selectAll", false); } catch {}
    try { document.execCommand("delete", false); } catch {}
    const lines = String(text).split("\n");
    if (lines.length <= 1) {
      try { document.execCommand("insertText", false, text); } catch {}
    } else {
      for (let i = 0; i < lines.length; i += 6) {
        const chunk = lines.slice(i, i + 6).join("\n");
        if (chunk) try { document.execCommand("insertText", false, chunk); } catch {}
        if (i + 6 < lines.length) try { document.execCommand("insertLineBreak"); } catch {}
      }
    }
    el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
  }

  let sending = false;
  async function typeAndSend(text: string, images?: any[]) {
    if (sending) throw new Error("Tencent Hunyuan submission already in progress.");
    if (loginVisible()) return { sent: false, error: "Sign in to Tencent Hunyuan first." };
    sending = true;
    const preUser = userCount(), preAsst = assistantCount();
    try {
      const ed = getEditor();
      if (!ed) return { sent: false, notTyped: true };
      setValue(ed, text);
      if (images?.length) {
        const inp = document.querySelector('input[type="file"]') as HTMLInputElement | null;
        if (inp) {
          try {
            const dt = new DataTransfer();
            images.forEach((img, i) => {
              const bin = atob(img.data);
              const bytes = new Uint8Array(bin.length);
              for (let j = 0; j < bin.length; j++) bytes[j] = bin.charCodeAt(j);
              const mime = img.mimeType || "image/png";
              dt.items.add(new File([bytes], `zeroscript_${Date.now()}_${i}.${mime.includes("png") ? "png" : "jpg"}`, { type: mime }));
            });
            inp.files = dt.files;
            inp.dispatchEvent(new Event("change", { bubbles: true }));
            await sleep(400);
          } catch {}
        }
      }
      await poll(() => !!sendButton(), 600);
      if (!sendButton()) {
        // Fallback if Quill/React missed execCommand or synthetic InputEvent
        ed.focus();
        if (ed.tagName === "TEXTAREA" || ed.tagName === "INPUT") {
          (ed as HTMLTextAreaElement).select();
          try { document.execCommand("insertText", false, text); } catch {}
        } else {
          try {
            const dt = new DataTransfer();
            dt.setData("text/plain", text);
            ed.dispatchEvent(new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt }));
          } catch {}
          if (!editorText().trim()) {
            ed.textContent = text;
          }
        }
        ed.dispatchEvent(new Event("input", { bubbles: true }));
        await poll(() => !!sendButton(), 2000);
      }
      const btn = sendButton();
      if (btn) btn.click();
      else ed.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true }));
      const sent = await poll(
        () => !getEditor() || loginVisible() || !editorText().trim() || isGenerating() || userCount() > preUser || assistantCount() > preAsst,
        8000
      );
      if (loginVisible()) return { sent: false, error: "Sign in to Hy AI Studio first." };
      diag("hunyuan.send", { len: text.length, sent, viaBtn: !!btn });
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
      const b = (e.target as Element)?.closest?.('button, #yuanbao-send-btn, .hy-chat-input-send-btn, [role="button"]') as HTMLElement | null;
      if (!b || b.closest("#zs-root")) return;
      const isStop = b === stopButton() || b.classList.contains("SendButton_sendStop__Qj6Ko") || /stop|停止/i.test(b.getAttribute("aria-label") || "");
      if (isStop) h.onNativeStop();
      else if ((b === sendButton() || b.id === "yuanbao-send-btn" || b.classList.contains("hy-chat-input-send-btn")) && editorText().trim() && !h.isBlocked()) {
        if (h.isStarted()) h.onUserMessage(assistantCount()); else if (!allItems().length) h.onBlockedAttempt();
      }
    }, true);
  }

  return {
    id: "hunyuan",
    displayName: "Tencent Hunyuan",
    timings,
    promptExtra: PROMPT_EXTRA,
    resendSystemEvery: 4,
    resendSystemEveryResults: 10,
    supportsVision: true,
    thinkingSel,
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
    conversationKey,
    setInputLock, typeAndSend,
    openNewChat: async () => {
      const btn = [...document.querySelectorAll('button, a, [role="button"], .yb-new-chat-entry__item')].find((el) =>
        isVisible(el) && !el.closest("#zs-root") && /new chat|新建对话|新对话/i.test((el.textContent || el.getAttribute("aria-label") || "").trim())
      ) as HTMLElement | undefined;
      if (btn) { btn.click(); return await poll(() => !allItems().length && !!getEditor(), 5000); }
      return false;
    },
    stopGeneration: () => { try { stopButton()?.click(); } catch {} },
    isGenerating, isBusyNow: isGenerating, isHardGenerating: isGenerating,
    enforceComposer: () => ({ ready: !!getEditor() && !loginVisible() }),
    ensureComposerReady: async () => {
      if (!getEditor() && !loginVisible()) await poll(() => !!getEditor() || loginVisible(), 6000);
      if (loginVisible()) {
        const msg = "Sign in to Tencent Hunyuan first, then click Start.";
        return { ready: false, error: msg, detail: msg };
      }
      const ready = !!getEditor() && !isGenerating();
      const msg = ready ? "" : "Tencent Hunyuan composer not ready yet.";
      return { ready, error: msg, detail: msg };
    },
    turnHalted: () => false, findContinueBtn: () => null, clickContinueBtn: () => false,
    scanError: () => {
      if (loginVisible()) return "Tencent Hunyuan requires signing in first.";
      for (const el of document.querySelectorAll('[role="alert"], .t-message--error, .t-alert--error')) {
        if (!isVisible(el) || el.closest("#zs-root")) continue;
        const t = (el.textContent || "").trim();
        if (t.length > 6 && t.length < 360 && /limit|quota|429|expired|unauthorized|failed|unavailable|异常|频繁/i.test(t)) return t;
      }
      return null;
    },
    isTooLongMsg: (s: string) => /context|too many tokens|too long|超限/i.test(s),
    isBusyMsg: (s: string) => /limit|quota|too many requests|429|繁忙|频繁/i.test(s),
    installSendHooks,
    findToolBlockSpot(item: Element) {
      const CMD_SHAPE = /"(?:command|tool)"\s*:\s*"|###\s*(?:LUA|MCP_TOOL)|<tool_call>/i;
      let first: { parent: Element | null; ref: Element } | null = null;
      const hide = (el: Element | null) => {
        if (!el || el.closest(".zs-chip")) return;
        // Yuanbao nests 3 <pre> tags; target outermost code-card wrapper so headers/scrollbars hide too.
        const wrap = el.closest("pre.ybc-pre-component") || el.closest(".hyc-common-markdown__code") || el.closest("pre") || el;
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
