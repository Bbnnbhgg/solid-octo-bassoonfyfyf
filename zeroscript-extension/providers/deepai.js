// SPDX-License-Identifier: GPL-3.0-or-later
// DeepAI Chat / DeepSeek V4.1 Flash. Only the chat UI is used; no network hooks.
const ZSProvider = (() => {
  "use strict";
  const $ = (selector, root = document) => root?.querySelector(selector) || null;
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  const timings = {
    GEN_IDLE_MS: 1100, REASON_IDLE_MS: 12000, WARMUP_MS: 45000,
    REASON_NOREPLY_MS: 120000, STABLE_MS: 30000, RESPONSE_TIMEOUT_MS: 240000
  };
  const promptExtra = [
    'This is DeepAI Chat connected to the ZeroScript extension. Use the command format above.',
    'At startup, return exactly one fenced JSON block containing {"command":"list_commands"}.',
    "After receiving Output of 'list_commands', acknowledge readiness in one short sentence and wait.",
    "For a requested Studio action, emit one JSON command at a time, then wait for its matching output.",
    "Never infer success or invent output. A question or final summary needs no command."
  ].join("\n");

  function visible(el) {
    if (!el?.isConnected || el.closest('#zs-root, [hidden], [inert], [aria-hidden="true"]')) return false;
    const box = el.getBoundingClientRect();
    if (!box.width || !box.height) return false;
    if (el.checkVisibility && !el.checkVisibility({checkOpacity:true, checkVisibilityCSS:true})) return false;
    const style = getComputedStyle(el);
    return style.display !== "none" && style.visibility !== "hidden" && Number(style.opacity) !== 0;
  }
  const getEditor = () => {
    const el = $("#persistentChatbox");
    return el?.tagName === "TEXTAREA" && el.closest(".persistent-compose-area") && visible(el) ? el : null;
  };
  const composerFrame = () => getEditor()?.closest(".persistent-compose-area") || null;
  const editorText = () => getEditor()?.value || "";
  function button(selector) {
    const el = $(selector, composerFrame());
    return visible(el) && !el.disabled && el.getAttribute("aria-disabled") !== "true" ? el : null;
  }
  const stopButton = () => button("#chatStopButton");
  const sendButton = () => !stopButton() && button("#chatSubmitButton");
  const normalize = text => String(text || "").replace(/\r\n?/g, "\n").trim();
  const onModel = () => location.origin === "https://deepai.org" &&
    /^\/chat\/deepseek-v4\.1-flash\/?$/.test(location.pathname) &&
    /^deepseek\s+v4\.1\s+flash$/i.test(normalize($("#currentChatModeLabel")?.textContent));
  function gate() {
    if (visible($("#login-modal[open]"))) return "Sign in to DeepAI before starting.";
    if (visible($("#modelPageProNotice")) || visible($("#subscription-modal[open]"))) return "DeepAI requires a subscription for this model.";
    if (visible($("#out-of-credits-modal[open]"))) return "DeepAI is out of credits. Check your account.";
    if (!onModel()) return "Select DeepSeek V4.1 Flash on DeepAI.";
    if (visible($("#errorpopup"))) return "DeepAI reported an error. Check the chat before retrying.";
    return "";
  }

  // Only direct chat rows count. History search, editable fields, sidebars,
  // dialogs, internal thinking sections, feedback controls and ads are not replies.
  const isUserItem = el => !!el?.classList.contains("chatbox-wrapper");
  const isAssistantItem = el => !!el?.classList.contains("outputBox");
  const allItems = () => [...document.querySelectorAll("#convo > .chatbox-wrapper, #convo > .outputBox")]
    .filter(el => !el.classList.contains("empty-box") && !el.hidden);
  const userCount = () => allItems().filter(isUserItem).length;
  const assistantCount = () => allItems().filter(isAssistantItem).length;
  const lastAssistant = () => allItems().filter(isAssistantItem).at(-1) || null;
  const itemKey = el => el?.id || null;
  const lastAssistantId = () => itemKey(lastAssistant());
  const userText = el => normalize($("textarea.chatbox", el)?.value);
  function itemText(el) {
    if (!el) return "";
    if (isUserItem(el)) return userText(el);
    if (!isAssistantItem(el) || el.dataset.failedResponse === "true") return "";
    const md = $(".markdownContainer", el);
    if (!md) return "";
    let text = "";
    function walk(node) {
      if (node.nodeType === 3) { text += node.nodeValue; return; }
      if (node.nodeType !== 1 || node.matches(
        'button, svg, script, style, .zs-chip, .thinking-section, .optionsBox, .hiddenTextContainer, [hidden], [aria-hidden="true"]'
      )) return;
      if (node.tagName === "BR") { text += "\n"; return; }
      if (node.tagName === "PRE") {
        const code = $("code", node);
        text += "\n" + (code || node).textContent + "\n";
        return;
      }
      const block = /^(P|DIV|LI|H[1-6]|TR|SECTION|BLOCKQUOTE)$/.test(node.tagName);
      if (block && text && !text.endsWith("\n")) text += "\n";
      for (const child of node.childNodes) walk(child);
      if (block && !text.endsWith("\n")) text += "\n";
    }
    walk(md);
    return text.trim();
  }

  // A new chat can keep the same model URL. DeepAI assigns its #id only
  // after a successful save. Pin a live row across that first change, not
  // across a history swap; a later hash change must cancel pending work.
  let anchor = null, hash = "", key = "", seq = 0;
  const page = Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
  function conversationKey() {
    const items = allItems();
    if (!items.length || !onModel()) { anchor = null; hash = key = ""; return ""; }
    const route = location.hash || "";
    if (!items.includes(anchor) || (hash && route !== hash)) {
      anchor = items[0];
      key = "deepai:" + (route || page + ":" + (++seq));
    }
    hash = route;
    return key;
  }
  const chatIsEmpty = () => !location.hash && !allItems().length;
  const isFreshChat = () => chatIsEmpty() && !!getEditor() && !gate();
  let activeKey = "", locked = null, sending = false, canceled = false;
  function setInputLock(on) {
    const ed = getEditor();
    if (locked && (!on || locked !== ed)) { locked.readOnly = false; locked = null; }
    if (on && ed && !ed.readOnly) { locked = ed; ed.readOnly = true; }
    if (!on) { activeKey = ""; canceled = false; }
    else if (!activeKey) activeKey = conversationKey();
  }
  function checkChat() {
    const error = gate();
    if (error) throw new Error(error);
    if (activeKey && activeKey !== conversationKey()) throw new Error("DeepAI chat changed. Agent stopped.");
  }
  const isHardGenerating = () => {
    const el = lastAssistant();
    return !!stopButton() || !!el?.classList.contains("is-streaming") || el?.getAttribute("aria-busy") === "true";
  };
  let liveItem = null, liveSize = -1, changed = 0;
  function isGenerating() {
    const el = lastAssistant();
    const size = $(".markdownContainer", el)?.textContent?.length || 0;
    if (el !== liveItem || liveSize !== size) {
      liveItem = el; liveSize = size; changed = Date.now();
    }
    return isHardGenerating() || (size > 0 && Date.now() - changed < timings.GEN_IDLE_MS);
  }
  function readAssistant() {
    checkChat();
    const item = lastAssistant();
    if (item?.dataset.failedResponse === "true") throw new Error("DeepAI failed to generate the reply.");
    const active = isHardGenerating();
    if (active && changed && Date.now() - changed > timings.RESPONSE_TIMEOUT_MS)
      throw new Error("DeepAI has stopped streaming. Check the chat before retrying.");
    // Don't expose a syntactically complete prefix while a longer turn streams.
    return {item, present:!!item, reply:active ? "" : itemText(item), thinking:""};
  }

  async function poll(test, timeout) {
    const end = Date.now() + timeout;
    while (Date.now() < end) {
      if (test()) return true;
      await sleep(80);
    }
    return !!test();
  }
  function unavailable(ed) {
    return gate() || (!ed || ed.disabled || (ed.readOnly && ed !== locked) ? "DeepAI composer unavailable." :
      ed.value.length ? "Send or clear your draft first." :
      $("#chatAttachmentsContainer")?.childElementCount ? "Remove pending attachments before starting." : "");
  }
  async function ensureComposerReady() {
    await poll(() => !!getEditor() && onModel() && !isGenerating(), 3500);
    const error = unavailable(getEditor()) || (isGenerating() ? "Wait for DeepAI to finish the current reply." : "");
    return {ready:!error, error, detail:error};
  }
  function fill(ed, text) {
    ed.value = text;
    ed.dispatchEvent(new InputEvent("input", { bubbles:true, inputType:"insertText", data:text }));
  }
  async function typeAndSend(text, images) {
    if (sending) throw new Error("A DeepAI submission is already pending.");
    checkChat();
    const ed = getEditor(), error = unavailable(ed);
    if (error) throw new Error(error);
    if (images?.length) throw new Error("This DeepAI model accepts text only.");
    if (isHardGenerating()) throw new Error("DeepAI is still generating.");
    if (!normalize(text) || text.length > Math.min(100000, ed.maxLength > 0 ? ed.maxLength : 100000))
      throw new Error("The message is empty or exceeds the DeepAI input limit.");
    sending = true;
    const before = allItems().filter(isUserItem).at(-1);
    const want = normalize(text);
    let clicked = false;
    try {
      fill(ed, text);
      const canSend = await poll(() => {
        checkChat();
        if (canceled || getEditor() !== ed || normalize(ed.value) !== want || document.hidden)
          throw new Error("DeepAI input changed or the send was stopped.");
        return !!sendButton();
      }, 2500);
      if (!canSend) throw new Error("DeepAI did not enable Send. Check this model's availability.");
      clicked = true;
      sendButton().click();
      // Emptying the editor is not an ACK. Require the exact new user turn,
      // and never retry an ambiguous send that might incur a second charge.
      const sent = await poll(() => {
        checkChat();
        const row = allItems().filter(isUserItem).at(-1);
        return !!row && row !== before && userText(row) === want;
      }, 8500);
      if (!sent) throw new Error("DeepAI did not confirm the message. Check the chat before retrying.");
      activeKey = conversationKey();
      return {sent:true};
    } finally {
      sending = false;
      if (!clicked && ed.isConnected && normalize(ed.value) === want) fill(ed, "");
    }
  }

  function installSendHooks(h) {
    function observe() {
      if (h.isBlocked() || !editorText().trim() || !sendButton() || gate()) return;
      if (h.isStarted()) { activeKey = conversationKey(); h.onUserMessage(assistantCount()); }
      else if (chatIsEmpty()) h.onBlockedAttempt();
    }
    document.addEventListener("keydown", e => {
      if (e.isTrusted && !e.isComposing && !e.shiftKey && e.key === "Enter" && e.target === getEditor()) observe();
    }, true);
    document.addEventListener("click", e => {
      if (!e.isTrusted) return;
      const btn = e.target?.closest?.("button");
      if (!btn) return;
      if (btn === stopButton()) { canceled = true; h.onNativeStop(); }
      else if (btn === sendButton()) observe();
    }, true);
  }

  return {
    id:"deepai", displayName:"DeepAI Chat", timings, promptExtra, init() {},
    validateCatalog(text) {
      if (!/^Output of '(?:list_commands|list_tools)':\s*roblox commands \([1-9]\d*\):/i.test(text))
        throw new Error("Roblox commands unavailable. Check Studio and the bridge before starting.");
    },
    strictSession:true, barOutsideComposer:true, chipAtItemLevel:true, reliableCounts:true,
    supportsVision:false, maxSendAttempts:1, maxBusyRetries:0, sendCharBudget:99000,
    resendSystemEvery:6, resendSystemEveryResults:12, hasRegenerate:false,
    allItems, isUserItem, isAssistantItem, itemText, classifyText:itemText, itemKey,
    assistantCount, userCount, lastAssistant, lastAssistantId, readAssistant,
    streamLen:(el = lastAssistant()) => itemText(el).length,
    snapshot:() => ({th:0, rp:itemText(lastAssistant()).length}),
    getEditor, editorText, composerFrame, barAnchor:composerFrame, chatIsEmpty, isFreshChat,
    conversationKey, setInputLock, typeAndSend, installSendHooks, isGenerating,
    isBusyNow:isGenerating, isHardGenerating, ensureComposerReady,
    overlayBlocking:() => !!gate(), modeWarning:gate, enforceComposer:() => ({ready:!gate() && !!getEditor()}),
    stopGeneration() { canceled = true; stopButton()?.click(); },
    openNewChat:async () => {
      const btn = $("a.new-chat-button");
      if (!visible(btn)) return false;
      btn.click();
      return poll(isFreshChat, 4500);
    },
    turnHalted:el => el?.dataset.failedResponse === "true" || el?.dataset.zStopped === "1",
    findContinueBtn:() => null, clickContinueBtn:() => false,
    scanError:() => null, isTooLongMsg:s => /context (?:limit|length)|message (?:is )?too long/i.test(s),
    isBusyMsg:s => /too many requests|rate limit|out of credits|daily limit|try again later|model unavailable/i.test(s),
    findToolBlockSpot(el) {
      const md = $(".markdownContainer", el);
      if (!md) return null;
      for (const block of md.querySelectorAll("pre, p")) {
        if (/"command"\s*:|###\s*LUA\s*###/.test(block.textContent)) block.classList.add("zs-tool-hide");
      }
      return null;
    }
  };
})();
