// SPDX-License-Identifier: GPL-3.0-or-later
// providers/chatgpt.js - the OpenAI ChatGPT (chatgpt.com) provider.
// Exports the same ZSProvider interface as providers/deepseek.js and
// providers/gemini.js; the core (core/main.js) is provider-agnostic. To DISABLE
// ChatGPT support, remove this file from manifest.json (and its URL from
// background.js PROVIDER_URLS + manifest host_permissions + popup.js
// SUPPORTED_HOSTS + main.js AI_SITES).
//
// ChatGPT DOM notes (re-validated live, 2026-08 - chatgpt.com, logged in, fr-FR):
//  - React app. One message = a <div data-message-author-role="user|assistant">
//    carrying a stable data-message-id (a UUID). There is NO <article> wrapper
//    anymore, so these elements alternate in DOM order and map 1:1 onto the
//    core's turn expectations. We treat each data-message-author-role div as one
//    "turn item". Long chats DO get virtualized, so every "is this a new reply"
//    test goes through the id (itemKey / lastAssistantId), never through counts.
//  - The reply markdown lives in <div class="markdown">. ChatGPT does NOT prefix
//    text with a screen-reader label (unlike Gemini), but textContent is still
//    NOT usable: code blocks are CodeMirror (.cm-line per line, zero "\n" text
//    nodes), so textContent returns the whole script on one line. Always read a
//    reply through textWithout() - see the note there; this was the single
//    biggest cause of failed tool calls (2026-08).
//    Reasoning (thinking models) renders OUTSIDE .markdown, so reading only the
//    .markdown naturally excludes drafts the model writes while reasoning.
//  - The composer is a ProseMirror contenteditable: <div id="prompt-textarea"
//    class="ProseMirror" contenteditable="true">. innerHTML assignment is unsafe;
//    inject text via select-all + document.execCommand("insertText") (validated
//    to update ProseMirror/React state and enable the send button).
//  - The send button is #composer-submit-button (data-testid="send-button"); it
//    appears only once the composer has text. While generating, a stop button
//    data-testid="stop-button" is present for the ENTIRE generation (including
//    any reasoning phase) - a reliable single signal, like Gemini's stop icon.
//  - Fenced code blocks render as ONE outer <pre> inside .markdown (holding the
//    language label + copy bar + the code). A FENCED ###LUA###…###END_LUA### /
//    JSON command block is therefore one atomic <pre>, and hiding it is simple.
//    But the model does not always fence it: seen live 2026-08, a 208-line
//    ###LUA### block written as plain prose was rendered as 68 SIBLING nodes
//    (<p> for the flush lines, <pre> for the indented ones), and only the first
//    carried the marker - so a per-element match hid the opener and left the
//    whole script on screen. findToolBlockSpot hides the marker-to-marker RANGE
//    for that shape; see there.
//  - Image upload: <input type="file" data-testid="upload-photos-input">.
//  - "Analyser" (Think) is a per-message toggle pill in the composer - a <button>
//    with aria-pressed, class __composer-pill. We deliberately do NOT drive it:
//    like the model picker, the reasoning mode is the user's choice. On the free
//    tier it is quota-capped ("l'analyse sont indisponibles jusqu'à la
//    réinitialisation de votre quota"), and when the quota is out the pill stays
//    pressed but the reply comes back non-reasoning - which is harmless here.
//  - NOT YET ESTABLISHED: whether a reasoning-mode reply renders its thinking in
//    a container outside .markdown, and what selects it. Every reply observed so
//    far (2026-08, free tier) had no such element, so `thinkingSel` is not
//    exported. If reasoning ever quotes a command block, the core's
//    "raw command still visible" probe could flap - that is the symptom to watch
//    for, and the fix is to export thinkingSel here (see deepseek.js).
//  - New chat: <a data-testid="create-new-chat-button" href="/">. A blank new
//    chat is exactly "/"; a conversation is /c/<id>.
//  - ChatGPT's free tier caps messages, and caps image/file input SEPARATELY, so
//    vision is disabled here (supportsVision: false) rather than working only
//    part of the day. ChatGPT announces the quota walls itself, in the thread.
// eslint-disable-next-line no-unused-vars
const ZSProvider = (() => {
  "use strict";
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let diag = () => {}; // injected by core via init()
  let _locked = false, _lockedEl = null;

  const S = {
    msg: '[data-message-author-role], [data-message-role="user"], [data-message-role="assistant"], [data-conversation-role], [data-role], [data-message-author], [data-turn]',
    turn: "[data-testid^='conversation-turn-'], article[data-turn], section[data-turn], [data-turn-key], [data-content-search-turn-key], [data-turn-id]",
    userRole: "user",
    assistantRole: "assistant",
    reply: ".markdown, .prose, .markdown-new-styling, [data-message-content], [data-markdown-text-style='assistant-message'], [data-response-body], [data-assistant-markdown-root], [data-assistant-markdown], [class*='MarkdownRoot'], .whitespace-pre-wrap",
    userBubble: "[data-testid='user-message'], .user-message-bubble-color, [data-user-message-bubble], [data-user-message-copy]",
    thinking: "[data-markdown-text-style='thinking'], [data-testid='thinking-status'], [data-testid*='reasoning' i], [class*='thought']",
    editor: "#prompt-textarea, form[data-chatgpt-composer] [data-composer-markdown][contenteditable='true'][role='textbox'], #mobile-composer-prompt",
    // The ONE submit control; its data-testid/data-test-id says whether it is currently a
    // send or a stop button (see isStopBtn). Id first - it survives testid churn.
    submitBtn: "#composer-submit-button, button[data-composer-submit], button[data-testid='send-button'], button[data-testid='stop-button'], button[data-testid*='stop' i], button[data-test-id='send-button'], button[data-test-id='stop-button'], button[data-test-id*='stop' i], button[aria-label*='Stop' i], form button[type='submit'], button[aria-label*='Send' i], button[aria-label*='Envoyer' i]",
    // Kept for installSendHooks, which needs to recognise a click on the native
    // stop control wherever it lives.
    stopBtn: "button[data-testid='stop-button'], button[data-testid*='stop' i], button[data-test-id='stop-button'], button[data-test-id*='stop' i], button[data-stop-streaming], button[data-stop-generating], button[aria-label*='Stop' i]",
    codeWrap: "pre",
    // composer frame: the <form> that wraps the ProseMirror / textarea editor.
    errorSurfaces: '[role="alert"],[data-testid*="error"],[data-test-id*="error"],[class*="error-message"]',
  };

  const RE = {
    contextLimit: new RegExp(
      [
        "conversation.{0,20}(too long|trop long)",
        "context.{0,20}(limit|exceeded|d\\u00e9pass\\u00e9)",
        "maximum.{0,20}(context|length)",
        "(token|context).{0,10}limit",
        "the message you submitted was too long",
        "le message.{0,30}trop long",
      ].join("|"),
      "i"
    ),
    tooLong: /conversation .{0,20}(too long|getting too long|trop longue)|message you submitted was too long/i,
    // ChatGPT errors / rate limits ("something went wrong", "you've reached our
    // limit of messages", quota walls). Kept SHORT-message-gated by the core.
    busy: /something went wrong|une erreur s.est produite|try again later|réessayer plus tard|reached.{0,20}limit of messages|limite de messages|usage cap|temporarily unavailable/i,
    // The native "Continue generating" affordance after a length truncation.
    continueBtn: /^(continue generating|continuer (?:à|a) générer|continue)$/i,
    // Quota wall / paused conversation. Seen live (fr): "Chat en pause jusqu'à la
    // réinitialisation du quota à 23:03 - Vous avez épuisé le quota de chats avec
    // fichiers ou images."
    paused: /chat en pause|conversation.{0,15}(en pause|paused)|quota de chats|r[ée]initialisation du quota|you.{0,3}ve (?:hit|reached).{0,20}limit|quota (?:reset|exceeded)|out of (?:messages|credits)/i,
  };

  // ChatGPT streams continuously with a hard stop-button signal for the WHOLE
  // generation (including reasoning), so windows can be tight like Gemini.
  const timings = {
    GEN_IDLE_MS: 2500,
    REASON_IDLE_MS: 12000,
    WARMUP_MS: 45000,
    REASON_NOREPLY_MS: 90000,
    STABLE_MS: 9000,
    RESPONSE_TIMEOUT_MS: 300000,
  };

  // ── Turn classification ───────────────────────────────────────────────────
  const _idMap = new WeakMap();
  let _idSeq = 0;
  function stableWeakId(item) {
    if (!item || typeof item !== "object") return null;
    let id = _idMap.get(item);
    if (!id) { id = `zs-turn-${++_idSeq}`; _idMap.set(item, id); }
    return id;
  }

  const USER_TEXT_RE = /^\s*(?:⟦ZS-SYS⟧|Output of '|ERROR\b|\(System note:)/;
  const CMD_TEXT_RE = /"(?:command|tool)"\s*:\s*"|###\s*lua|###mcp_tool###/i;
  const ROLE_ATTRS = [
    "data-message-author-role", "data-message-role", "data-conversation-role",
    "data-role", "data-message-author", "data-turn", "data-author-role",
  ];
  const roleOfNode = (node) => {
    if (!node || !node.getAttribute) return null;
    for (const a of ROLE_ATTRS) {
      const v = node.getAttribute(a);
      if (v === S.userRole || v === S.assistantRole) return v;
    }
    return null;
  };
  const roleFromSearchKey = (node) => {
    const k = (node && node.getAttribute && (
      node.getAttribute("data-content-search-unit-key") ||
      node.getAttribute("data-chatgpt-search-unit-key")
    )) || "";
    if (!k) return null;
    const tail = k.slice(k.lastIndexOf(":") + 1).trim().toLowerCase();
    if (tail === S.userRole || tail === "u") return S.userRole;
    if (tail === S.assistantRole || tail === "a") return S.assistantRole;
    return null;
  };
  const MARK_SEL = "[data-conversation-role], [data-message-author-role], [data-message-role], [data-role], [data-message-author]";
  const DOC_FOLLOWING = 4;
  const turnMarks = (item) => {
    if (!item || !item.querySelectorAll) return [];
    return [...item.querySelectorAll(MARK_SEL)].filter((m) => m !== item && roleOfNode(m));
  };
  const markOwner = (node, marks) => {
    let cur = null;
    for (const m of marks) {
      if (m === node || (m.contains && m.contains(node)) || (node.contains && node.contains(m))) return roleOfNode(m);
      let after = false;
      try { after = !!(m.compareDocumentPosition(node) & DOC_FOLLOWING); } catch {}
      if (after) cur = roleOfNode(m);
      else break;
    }
    return cur;
  };
  const hasVisibleText = (n) => {
    let found = false;
    const visit = (x) => {
      if (found || !x) return;
      if (x.nodeType === 3) {
        if (String(x.nodeValue || "").trim()) found = true;
        return;
      }
      if (x.nodeType !== 1) return;
      if (x.classList && (x.classList.contains("zs-chip") || x.classList.contains("zs-hidden"))) return;
      if (x.matches && x.matches("[data-conversation-role], .sr-only")) return;
      for (const c of x.childNodes || []) visit(c);
    };
    visit(n);
    return found;
  };
  function role(item) {
    if (!item) return null;
    const own = roleOfNode(item) || roleFromSearchKey(item);
    if (own) return own;
    // When a shared turn container holds multiple inner role markers, classify by
    // whichever sub-block actually carries reply text (assistant wins when present).
    const marks = turnMarks(item);
    if (marks.length) {
      let isA = false, isU = false;
      for (const m of item.querySelectorAll(S.reply)) {
        if (m.querySelector && m.querySelector(S.reply)) continue;
        const r = markOwner(m, marks);
        if (r === S.assistantRole && hasVisibleText(m)) isA = true;
        else if (r === S.userRole && hasVisibleText(m)) isU = true;
      }
      if (isA) return S.assistantRole;
      if (isU) return S.userRole;
      return roleOfNode(marks[marks.length - 1]);
    }
    for (const attr of ROLE_ATTRS) {
      const nested = item.querySelectorAll ? [...item.querySelectorAll(`[${attr}]`)] : [];
      const last = nested.length ? nested[nested.length - 1] : null;
      const nv = last && last.getAttribute && last.getAttribute(attr);
      if (nv === S.userRole || nv === S.assistantRole) return nv;
    }
    const tid = (item.getAttribute && (item.getAttribute("data-testid") || item.getAttribute("data-test-id"))) || "";
    if (tid === "user-message" || (item.matches && item.matches(S.userBubble)) || (item.querySelector && item.querySelector(S.userBubble))) {
      return S.userRole;
    }
    if (tid === "assistant-message" || (item.querySelector && item.querySelector("[data-testid='assistant-message'], [data-markdown-text-style='assistant-message'], [data-response-body], [data-assistant-markdown-root], [data-assistant-markdown], [data-assistant-message-actions]"))) {
      return S.assistantRole;
    }
    if (item.querySelectorAll) {
      for (const sr of item.querySelectorAll("h5, h6, .sr-only")) {
        const srTxt = (sr.textContent || "").trim();
        if (/^(?:you said|vous avez dit)\b/i.test(srTxt)) return S.userRole;
        if (/^(?:chatgpt said|chatgpt a dit)\b/i.test(srTxt)) return S.assistantRole;
      }
    }
    const cl = (item.className || "").toString();
    const rawTxt = item.textContent || "";
    const isZsUserSignal = rawTxt.includes("⟦ZS-SYS⟧") || rawTxt.includes("(System note:") ||
      /(?:^|\n)\s*Output of '[^']+':/.test(rawTxt) || USER_TEXT_RE.test(rawTxt);
    if (/\b(?:justify-end|items-end|self-end)\b/.test(cl) ||
        (item.querySelector && item.querySelector("[class*='justify-end'], [class*='self-end']") && !item.querySelector("[data-response-body], [data-markdown-text-style='assistant-message'], [data-assistant-markdown], [data-testid='good-response-turn-action-button']"))) {
      return S.userRole;
    }
    if (item.querySelector && item.querySelector("[data-response-body], [data-markdown-text-style='assistant-message'], [data-assistant-markdown], [data-testid='good-response-turn-action-button']")) {
      return S.assistantRole;
    }
    const tm = tid.match(/^conversation-turn-(\d+)$/);
    if (tm) return Number(tm[1]) % 2 === 1 ? S.userRole : S.assistantRole;
    if (isZsUserSignal) return S.userRole;
    if (item.querySelector && item.querySelector(".markdown, .prose, .cm-editor, pre, [data-testid='copy-turn-action-button']")) {
      return S.assistantRole;
    }
    return null;
  }
  const isUserItem = (item) => role(item) === S.userRole;
  const isAssistantItem = (item) => role(item) === S.assistantRole;

  // Text extraction that can skip our own chip (and any excluded subtree).
  //
  // CRITICAL: this must NOT be `textContent`. ChatGPT renders fenced code blocks
  // with CodeMirror - <div class="cm-content"> holding ONE <div class="cm-line">
  // per line - and there is not a single "\n" text node in the whole block.
  // textContent therefore returns the entire script glued onto ONE line:
  //   "###LUA###local total = 0local count = 1000for i = 1, count do…"
  // Measured live 2026-08 on a 479-line block: textContent 8917 chars with 0
  // newlines; joining the .cm-line children gave 9395 chars, both markers intact
  // (CodeMirror renders every line here - no viewport virtualization observed,
  // checked up to 479 lines). That collapse is what broke MOST tool calls in a
  // real session: the core's parser saw the opening marker fused to the first
  // statement and reported "Failed to parse command code / your code block was
  // empty", and on the runs that did execute, Roblox reported every error at
  // "AssistantCommand:1" because the whole script really was one line.
  // So: emit a newline for every cm-line (even an empty one - blank lines must
  // survive or reported line numbers shift), for <br>, and at block boundaries
  // (which also gives the unfenced-prose shape a usable line structure).
  //
  // Joining the .cm-line nodes is still not enough on its own: CodeMirror renders
  // LONG LINES only partially, so a big block's DOM text stops early (measured:
  // 2339 of 10040 chars, and a sibling block cut off mid-JSON). The real document
  // lives in CodeMirror's state, behind a page-world expando a content script
  // cannot see - providers/chatgpt-cm.js runs in the MAIN world and republishes it
  // into data-zs-cm. syncCM() asks for a refresh; the listener is synchronous, so
  // the attribute is current the moment dispatchEvent returns. If that script is
  // absent the attribute is too, and we fall back to the .cm-line join (which is
  // correct for anything under ~4000 chars).
  const BLOCK_TAGS = /^(?:P|DIV|PRE|LI|UL|OL|BLOCKQUOTE|H[1-6]|TABLE|TR|SECTION|ARTICLE|HR)$/;
  const A11Y_SKIP = "[data-conversation-role], .sr-only";
  let _cmWarned = false;
  function syncCM(root) {
    if (!root) return;
    const isSelf = !!(root.classList && root.classList.contains("cm-content"));
    const hasChild = !!(root.querySelector && root.querySelector(".cm-content"));
    if (!isSelf && !hasChild) return;
    try { document.dispatchEvent(new CustomEvent("zs-cm-sync")); } catch {}
    try { root.dispatchEvent(new CustomEvent("zs-cm-sync", { bubbles: true })); } catch {}
  }
  function textWithout(root, excludeSel) {
    if (!root) return "";
    syncCM(root);
    let t = "";
    const breakLine = () => { if (t && !t.endsWith("\n")) t += "\n"; };
    const walk = (n) => {
      if (n.nodeType === 3) { t += n.nodeValue; return; }
      if (n.nodeType !== 1) return;
      if (excludeSel && n.matches && n.matches(excludeSel)) return;
      if (n.matches && n.matches(A11Y_SKIP)) return;
      if (n.tagName === "BR") { t += "\n"; return; }
      // The editor's TRUE document, published by the MAIN-world tap. This is the
      // only complete source for a long block - take it and skip the subtree.
      if (n.classList && n.classList.contains("cm-content")) {
        const full = n.getAttribute("data-zs-cm");
        if (full !== null) {
          if (!full.length) return;
          breakLine();
          t += full;
          breakLine();
          return;
        }
        if (!_cmWarned) {
          _cmWarned = true;
          diag("cm.noTap", { note: "chatgpt-cm.js not loaded; long code blocks may be truncated" });
        }
        // fall through to the .cm-line walk below
      }
      // One CodeMirror line = one source line, ALWAYS terminated - an empty
      // .cm-line is a blank line in the source and must not be swallowed.
      if (n.classList && n.classList.contains("cm-line")) {
        for (const c of n.childNodes) walk(c);
        t += "\n";
        return;
      }
      const isBlock = BLOCK_TAGS.test(n.tagName);
      if (isBlock) breakLine();
      for (const c of n.childNodes) walk(c);
      if (isBlock) breakLine();
    };
    walk(root);
    return t;
  }

  function roleText(turn, want) {
    if (!turn) return "";
    syncCM(turn);
    let t = "";
    let cur = null;
    const keep = () => cur === want;
    const breakLine = () => { if (keep() && t && !t.endsWith("\n")) t += "\n"; };
    const visit = (n) => {
      if (n.nodeType === 3) { if (keep()) t += n.nodeValue; return; }
      if (n.nodeType !== 1) return;
      if (n.classList && (n.classList.contains("zs-chip") || n.classList.contains("zs-hidden"))) return;
      if (n.tagName === "BUTTON" || n.tagName === "SCRIPT" || n.tagName === "STYLE") return;
      if (n.matches && n.matches(S.thinking)) return;
      const own = roleOfNode(n);
      if (own) { cur = own; return; }
      if (n.tagName === "BR") { if (keep()) t += "\n"; return; }
      if (n.classList && n.classList.contains("cm-content")) {
        const full = n.getAttribute("data-zs-cm");
        if (full !== null) {
          if (!full.length) return;
          if (keep()) { breakLine(); t += full; breakLine(); }
          return;
        }
      }
      if (n.classList && n.classList.contains("cm-line")) {
        if (keep()) { for (const c of n.childNodes) visit(c); t += "\n"; }
        return;
      }
      const isBlock = BLOCK_TAGS.test(n.tagName);
      if (isBlock) breakLine();
      for (const c of n.childNodes) visit(c);
      if (isBlock) breakLine();
    };
    visit(turn);
    return t;
  }

  // Non-reasoning reply text only: join the .markdown container(s). Reasoning
  // renders outside .markdown, so this never sees tool blocks the model merely
  // drafts while thinking.
  const CHROME_EXCL = '[data-message-content-controls], [data-assistant-message-actions], [data-testid="copy-turn-action-button"]';
  const THOUGHT_EXCL = S.thinking;
  function outermost(els) {
    return els.filter((el) => !els.some((other) => other !== el && other.contains(el)));
  }
  function replyContainers(item) {
    if (!item || !item.querySelectorAll) return { nodes: [], fallback: false, byRole: false };
    const nonEmpty = (nodes) => nodes.filter((el) => textWithout(el, CHROME_EXCL).trim().length > 0);
    const hasHiddenCmdOutside = (nodes) => {
      const joined = nodes.map((el) => textWithout(el, CHROME_EXCL)).join("\n");
      if (CMD_TEXT_RE.test(joined)) return false;
      return CMD_TEXT_RE.test(textWithout(item, `${CHROME_EXCL}, ${THOUGHT_EXCL}, .zs-chip`));
    };
    const exactMatches = [...(item.matches && item.matches(S.reply) ? [item] : []), ...item.querySelectorAll(S.reply)];
    const strongMatches = exactMatches.filter((el) => !(el.matches && el.matches(".whitespace-pre-wrap")));
    const cand = strongMatches.length ? strongMatches : exactMatches;
    const responseBodies = cand.filter((el) => el.matches && el.matches("[data-response-body]"));
    const appMdBodies = cand.filter((el) => el.matches && el.matches('[data-markdown-text-style="assistant-message"]'));
    const preferred = responseBodies.length ? responseBodies : (appMdBodies.length ? appMdBodies : cand);
    const marks = turnMarks(item);
    const hasUserMark = marks.some((m) => roleOfNode(m) === S.userRole);
    const ownFilter = (nodes) => hasUserMark
      ? nodes.filter((m) => markOwner(m, marks) === S.assistantRole)
      : nodes;
    const exact = nonEmpty(ownFilter(outermost(preferred)));
    if (exact.length && !hasHiddenCmdOutside(exact)) return { nodes: exact, fallback: false, byRole: false };
    try {
      const alt = nonEmpty(ownFilter(outermost([...item.querySelectorAll('[class*="markdown"], .prose, [data-testid*="assistant-message"], [data-test-id*="assistant-message"]')].filter(
        (el) => !(el.closest && (el.closest(".zs-chip") || el.closest(THOUGHT_EXCL)))
      ))));
      if (alt.length && !hasHiddenCmdOutside(alt)) return { nodes: alt, fallback: false, byRole: false };
    } catch {}
    return { nodes: [item], fallback: true, byRole: hasUserMark };
  }

  function itemText(item) {
    if (!item) return "";
    if (isAssistantItem(item)) {
      // textWithout, never textContent - see the CodeMirror note there.
      const { nodes, fallback, byRole } = replyContainers(item);
      if (byRole) {
        const rt = roleText(item, S.assistantRole);
        if (rt.trim()) return rt;
      }
      const excl = fallback ? `${CHROME_EXCL}, ${THOUGHT_EXCL}, button, [role="toolbar"], .sr-only` : CHROME_EXCL;
      return nodes.map((m) => textWithout(m, excl)).join("\n");
    }
    return textWithout(item, `${CHROME_EXCL}, [data-user-message-actions], button, [role="toolbar"], .sr-only`);
  }

  function classifyText(item, excludeSel) {
    if (isAssistantItem(item)) {
      const { nodes, fallback, byRole } = replyContainers(item);
      if (byRole) {
        const rt = roleText(item, S.assistantRole);
        if (rt.trim()) return rt;
      }
      const baseExcl = excludeSel ? `${excludeSel}, ${CHROME_EXCL}` : CHROME_EXCL;
      const excl = fallback ? `${baseExcl}, ${THOUGHT_EXCL}, button, [role="toolbar"], .sr-only` : baseExcl;
      return nodes
        .filter((m) => !(excludeSel && m.closest && m.closest(excludeSel)))
        .map((m) => textWithout(m, excl)).join("\n");
    }
    const userExcl = `${CHROME_EXCL}, [data-user-message-actions], button, [role="toolbar"], .sr-only`;
    return textWithout(item, excludeSel ? `${excludeSel}, ${userExcl}` : userExcl);
  }

  // ── DOM primitives ────────────────────────────────────────────────────────
  const ITEM_TIERS = [
    () => [...document.querySelectorAll("[data-message-author-role]")],
    // ChatGPT app-shell layout (Oct-Nov 2026+): column-reverse timeline inside
    // [data-app-action-timeline-scroll][role="region"]; sort top->bottom so
    // DOM reversal doesn't flip oldest/newest.
    () => {
      const timeline = document.querySelector('[data-app-action-timeline-scroll][role="region"]');
      const root = timeline || document;
      return [...root.querySelectorAll(
        '[data-content-search-unit-key$=":user"], [data-content-search-unit-key$=":assistant"], ' +
        '[data-chatgpt-search-unit-key$=":user"], [data-chatgpt-search-unit-key$=":assistant"], ' +
        '[data-content-search-unit-key$=":u"], [data-content-search-unit-key$=":a"], ' +
        '[data-chatgpt-search-unit-key$=":u"], [data-chatgpt-search-unit-key$=":a"]'
      )].sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
    },
    () => [...document.querySelectorAll('[data-message-role="user"], [data-message-role="assistant"]')],
    () => [...document.querySelectorAll('[data-turn="user"], [data-turn="assistant"]')],
    () => [...document.querySelectorAll('[data-author-role="user"], [data-author-role="assistant"]')],
    () => outermost([...document.querySelectorAll("[data-chatgpt-search-unit-key], [data-content-search-unit-key], [data-testid^='conversation-turn-'], article[data-turn], section[data-turn], [data-turn-key], [data-content-search-turn-key], [data-turn-id]")]),
    () => outermost([...document.querySelectorAll("[data-message-id]")]),
    () => [...document.querySelectorAll('[data-testid="user-message"], [data-testid="assistant-message"]')],
    () => [...document.querySelectorAll("ol[data-conversation-transcript] > li, main article")].filter((el) =>
      ((el.textContent || "").trim().length > 0) || !!(el.querySelector && el.querySelector("pre, .cm-editor, .markdown, .prose, [data-response-body], [data-markdown-text-style='assistant-message'], [data-assistant-markdown]"))
    ),
  ];
  function structuralTurns() {
    const main = document.querySelector("main") || document.body;
    if (!main || !main.querySelectorAll) return [];
    const seeds = [...main.querySelectorAll(
      "[data-message-author-role], [data-message-role], [data-conversation-role], [data-content-search-unit-key], [data-chatgpt-search-unit-key], [data-turn], [data-author-role], [data-message-id], [data-turn-id], .user-message-bubble-color, [data-user-message-bubble], .markdown, [data-response-body], [data-markdown-text-style='assistant-message'], [data-assistant-markdown-root], [data-assistant-markdown], .prose, .cm-editor, pre, [data-testid='copy-turn-action-button'], [data-assistant-message-actions]"
    )].filter((el) => !(el.closest && (el.closest("#zs-root") || el.closest("form, nav, header, aside"))));
    const turns = [];
    for (const s of seeds) {
      let cur = s;
      while (cur && cur.parentElement && cur.parentElement !== main && cur.parentElement !== document.body) {
        if (cur.matches && cur.matches("article, section, li, [data-testid^='conversation-turn-'], [data-turn-id]")) break;
        const p = cur.parentElement;
        if (p.children && p.children.length >= 2 && p.tagName !== "MAIN") {
          const siblingMsgs = [...p.children].filter((ch) =>
            ch !== cur && !(ch.closest && ch.closest("form, #zs-root")) && ((ch.textContent || "").trim().length > 0)
          );
          if (siblingMsgs.length >= 1 && siblingMsgs.some((ch) =>
            ch.querySelector && ch.querySelector(".markdown, [data-response-body], [data-markdown-text-style='assistant-message'], [data-assistant-markdown], .cm-editor, pre, .user-message-bubble-color, [data-message-role], [data-message-author-role], [data-content-search-unit-key]") ||
            USER_TEXT_RE.test(ch.textContent || "") || (ch.textContent || "").includes("⟦ZS-SYS⟧")
          )) {
            break;
          }
        }
        cur = p;
      }
      if (cur && cur !== main && !turns.includes(cur)) turns.push(cur);
    }
    return outermost(turns);
  }
  function allItems() {
    let best = [];
    for (const getTier of ITEM_TIERS) {
      try {
        const els = getTier().filter((el) => !(el.closest && el.closest("#zs-root")));
        if (!els.length) continue;
        const roles = new Set(els.map(role).filter(Boolean));
        if (roles.size >= 2) return els;
        if (!best.length) best = els;
      } catch {}
    }
    try {
      const mixed = [...document.querySelectorAll(
        "[data-message-author-role], [data-content-search-unit-key], [data-chatgpt-search-unit-key], " +
        "[data-message-role='user'], [data-message-role='assistant'], [data-turn='user'], [data-turn='assistant'], " +
        "[data-user-message-bubble], [data-testid='user-message'], [data-testid='assistant-message']"
      )].filter((el) => !(el.closest && el.closest("#zs-root")));
      const outer = outermost(mixed);
      if (new Set(outer.map(role).filter(Boolean)).size >= 2) return outer;
    } catch {}
    if (best.length) return best;
    try { return structuralTurns(); } catch { return []; }
  }
  const assistantItems = () => allItems().filter(isAssistantItem);
  const assistantCount = () => assistantItems().length;
  const userCount = () => allItems().filter(isUserItem).length;
  function isVisibleBox(el, minW = 0, minH = 0) {
    if (!el || (el.closest && el.closest("#zs-root"))) return false;
    if (el.getAttribute && el.getAttribute("aria-hidden") === "true") return false;
    if (!el.getBoundingClientRect) return true; // test stub compatibility
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) return false;
    if (minW && r.width < minW) return false;
    if (minH && r.height < minH) return false;
    try {
      const st = getComputedStyle(el);
      if (st.display === "none" || st.visibility === "hidden") return false;
    } catch {}
    return true;
  }
  const EDITOR_SELS = [
    'form[data-chatgpt-composer] [data-composer-markdown][contenteditable="true"][role="textbox"]',
    '[data-composer-input] [contenteditable="true"][role="textbox"]',
    "#prompt-textarea",
    "#mobile-composer-prompt",
    "[data-mobile-composer-prompt]",
    'div.ProseMirror[contenteditable]:not([contenteditable="false"])',
    'form[data-chatgpt-composer] [data-composer-markdown][contenteditable]:not([contenteditable="false"])',
    'form [contenteditable][role="textbox"]:not([contenteditable="false"])',
    'form textarea[name="prompt"]:not([aria-hidden="true"])',
    'form textarea:not([aria-hidden="true"])',
    '[data-testid="prompt-textarea"]',
  ];
  const EDITOR_FALLBACK_SELS = [
    'form [contenteditable]:not([contenteditable="false"])',
    'main [contenteditable]:not([contenteditable="false"])',
  ];
  const getEditor = () => {
    if (_locked && _lockedEl && _lockedEl.isConnected && isVisibleBox(_lockedEl)) return _lockedEl;
    const locked = document.querySelector('[data-zs-locked="1"]');
    if (locked && isVisibleBox(locked)) return locked;
    for (const sel of EDITOR_SELS) {
      for (const el of document.querySelectorAll(sel)) {
        if (isVisibleBox(el)) return el;
      }
    }
    for (const sel of EDITOR_FALLBACK_SELS) {
      for (const el of document.querySelectorAll(sel)) {
        if (isVisibleBox(el, 100, 16)) return el;
      }
    }
    return document.querySelector(S.editor);
  };
  const editorText = () => {
    const e = getEditor();
    if (!e) return "";
    return e.tagName === "TEXTAREA" ? (e.value || "") : (e.textContent || "");
  };

  const lastAssistant = () => {
    const it = assistantItems();
    if (it.length) return it[it.length - 1];
    const byId = [...document.querySelectorAll("[data-message-id], .markdown, [data-markdown-text-style='assistant-message'], [data-assistant-markdown], [data-response-body]")].filter(
      (e) => !(e.closest && (e.closest("#zs-root") || e.closest("form, nav, aside, header")))
    );
    const last = byId.length ? byId[byId.length - 1] : null;
    if (!last) return null;
    const turn = (last.closest && (last.closest(S.turn) || last.closest("[data-message-author-role], [data-message-role]"))) || last;
    return role(turn) === S.userRole ? null : turn;
  };
  // Stable per-turn identity (a UUID assigned at message creation, present while
  // streaming). ChatGPT VIRTUALIZES long conversations - older turns are detached
  // from the DOM as you scroll - so assistantCount() goes flat/drops and a
  // count-based "new reply" test stalls until the user scrolls. Identity of the
  // LAST node is virtualization-proof: we never count detached siblings.
  // The core also uses itemKey to dedupe turns (turnKey) so a scrolled-back old
  // command can't collide with a current one on its list index. It is a UUID, not
  // a monotonic number, so the core's numeric "old id" shortcut simply doesn't
  // apply here (Number(uuid) is NaN and that guard is skipped) - the
  // settled-history guard covers the same case provider-agnostically.
  const itemKey = (item) => {
    if (!item || !item.getAttribute) return null;
    const searchIds = item.getAttribute("data-chatgpt-search-message-ids");
    if (searchIds) return searchIds.trim();
    const directUnitKey = item.getAttribute("data-content-search-unit-key") ||
      item.getAttribute("data-chatgpt-search-unit-key");
    if (directUnitKey) return directUnitKey;
    const direct = item.getAttribute("data-message-id");
    if (direct) return direct;
    const nestedSearch = item.querySelector && item.querySelector("[data-chatgpt-search-message-ids]");
    if (nestedSearch) {
      const ids = nestedSearch.getAttribute("data-chatgpt-search-message-ids");
      if (ids) return ids.trim();
    }
    const nested = item.querySelector && item.querySelector("[data-message-id]");
    if (nested) {
      const mid = nested.getAttribute("data-message-id");
      if (mid) return mid;
    }
    const domId = item.id && !String(item.id).startsWith("zs-") ? item.id : null;
    return item.getAttribute("data-turn-id") || item.getAttribute("data-turn-key") ||
      domId || item.getAttribute("data-testid") || item.getAttribute("data-test-id") || stableWeakId(item);
  };
  const lastAssistantId = () => itemKey(lastAssistant());

  const chatIsEmpty = () => allItems().length === 0;
  // Treat any empty chat outside an existing /c/<id> or /uc/<id> conversation as fresh
  // and startable (covers "/", Projects /g/<id>, and temporary chats).
  const isFreshChat = () =>
    chatIsEmpty() && !/\/(?:u?c)\/[^/]+/.test(location.pathname) && !!getEditor();

  // The composer box the Start gate hides as one unit (the form around the editor).
  const composerFrame = () => {
    const ed = getEditor();
    return ed ? (ed.closest("form") || ed.parentElement) : null;
  };

  // The scrollable band that actually shows the typed text. The editor node
  // itself GROWS with its content (this box scrolls it, max ~245px), so sizing
  // the "Agent is working…" cover to the editor and clamping it left a strip of
  // raw result peeking above and below the cover on a big send. Covering this box
  // instead matches exactly what is visible. It is its own grid cell, so the "+"
  // button and the right-hand icons stay outside the cover and remain usable.
  const coverTarget = () => {
    const ed = getEditor();
    if (!ed) return null;
    return ed.closest("[class*='prosemirror-parent'], [data-composer-primary], [data-mobile-composer-primary]") || ed;
  };

  // Where the ZeroScript bar lives: INSIDE the rounded composer surface (the
  // element carrying --composer-surface-primary), like DeepSeek - not floating
  // above it, which is narrower than the composer and covers the page's greeting.
  //
  // That surface lays its children out in a CSS grid. A child with no grid-area
  // gets auto-placed into a cell and steals the editor's column - validated live:
  // the input collapsed to zero width. So does a child naming an area the
  // template does NOT define, which is what ChatGPT's 2026-09 redesign caused:
  // the template went from
  //   "header header header" / "leading primary trailing" / ". footer ."
  // to the single-column
  //   "eyebrow" / "controls" / "body"
  // and our `grid-area: header` (overlay.css) suddenly named nothing, so the bar
  // was auto-placed into implicit tracks - a stray row at the bottom right of the
  // composer, editor back to zero width.
  // overlay.css now says `eyebrow`; topArea() re-derives the name from the LIVE
  // template so the next rename costs an inline style, not a broken composer.
  // Both templates put the full-width, empty-by-default row FIRST, which is the
  // slot we want.
  // Anchor #zs-bar outside React's composer DOM (inside #zs-root via core
  // anchored mode) so React re-renders or grid CSS changes on ChatGPT never
  // detach, hide, or clip the Start bar, while reserving clean padding above
  // the composer surface. Falls back to null (floating bar) if no card is wide enough.
  function isAnchorCandidate(el) {
    if (!el || (el.closest && el.closest("#zs-root"))) return false;
    if (!el.getBoundingClientRect) return true; // test stub compatibility
    const r = el.getBoundingClientRect();
    const maxW = Math.min(window.innerWidth - 16, 1100);
    return (
      r.width >= 260 && r.width <= maxW &&
      r.height >= 36 && r.height <= 320 &&
      r.top >= 4 && r.bottom <= window.innerHeight + 20
    );
  }

  function barAnchor() {
    const ed = getEditor();
    if (!ed) return null;
    const surface = ed.closest("[class*='composer-surface']");
    if (surface && isVisibleBox(surface) && isAnchorCandidate(surface)) return surface;
    const f = composerFrame();
    let n = ed.parentElement;
    for (let i = 0; i < 8 && n && n !== document.body && n.tagName !== "MAIN"; i++) {
      if (n.closest && n.closest("#zs-root")) break;
      const cl = [...(n.classList || [])];
      if (cl.some((c) => c.startsWith("rounded")) && isAnchorCandidate(n)) return n;
      n = n.parentElement;
    }
    if (f && isAnchorCandidate(f)) return f;
    return null;
  }

  // ── Input lock ────────────────────────────────────────────────────────────
  // ProseMirror is a contenteditable: flipping contenteditable=false blocks the
  // user, but typeAndSend temporarily re-enables it so our own injection works.
  function setInputLock(on) {
    _locked = on;
    const ed = getEditor();
    if (on) {
      if (!ed) return;
      _lockedEl = ed;
      if (ed.tagName === "TEXTAREA") {
        ed.setAttribute("readonly", "");
      } else {
        if (!ed.dataset.zsPrevCe) ed.dataset.zsPrevCe = ed.getAttribute("contenteditable") || "true";
        ed.setAttribute("contenteditable", "false");
      }
      ed.setAttribute("data-zs-locked", "1");
      return;
    }
    const targets = [];
    if (ed) targets.push(ed);
    if (_lockedEl && _lockedEl !== ed && _lockedEl.isConnected) targets.push(_lockedEl);
    _lockedEl = null;
    for (const t of targets) {
      if (t.getAttribute("data-zs-locked") !== "1") continue;
      if (t.tagName === "TEXTAREA") {
        t.removeAttribute("readonly");
      } else {
        t.setAttribute("contenteditable", t.dataset.zsPrevCe || "true");
        delete t.dataset.zsPrevCe;
      }
      t.removeAttribute("data-zs-locked");
    }
  }

  // ── Action buttons (send / stop) ──────────────────────────────────────────
  // ChatGPT's composer has ONE submit control, #composer-submit-button, that
  // FLIPS ROLE in place: data-testid="send-button" when idle,
  // data-testid="stop-button" (aria-label "Interrompre la réponse") while
  // generating. Validated live: the two selectors matched the SAME node. So the
  // send button must be tested by ROLE, never by presence - otherwise
  // sendButton() cheerfully returns the stop square and every guarded click is
  // refused. That is exactly what stranded a tool result in the composer and
  // raised "ChatGPT did not accept the injected message after 4 attempts".
  const isBtnDisabled = (b) => !b || !!b.disabled || (b.getAttribute && b.getAttribute("aria-disabled") === "true");
  const isExplicitSend = (btn) => !!btn?.matches?.(
    'button[data-testid="send-button"], button[data-test-id="send-button"], button[data-composer-action="send"], button[data-composer-submit="send"], button[aria-label^="Send" i], button[aria-label^="Envoyer" i]'
  );
  const hasStopSquareSvg = (b) => {
    // Do not treat a toolbar icon, composer microphone, or Send itself as Stop.
    if (!b?.matches?.('#composer-submit-button, button[data-composer-submit]') || isExplicitSend(b) ||
        b.matches('[aria-haspopup], [data-start-voice], [data-start-dictation]')) return false;
    const label = [b.getAttribute("aria-label"), b.getAttribute("data-testid")].join(" ");
    if (/voice|dictat|speech|attach|add files|menu|model|reason|think/i.test(label)) return false;
    const rect = b.querySelector("svg rect");
    return !!rect && !b.querySelector("svg path, svg line, svg polyline, svg circle");
  };
  const isStopBtn = (b) => {
    if (!b) return false;
    if (b.hasAttribute && (b.hasAttribute("data-stop-streaming") || b.hasAttribute("data-stop-generating") || b.getAttribute("data-is-streaming") === "true")) return true;
    if (b.querySelector && b.querySelector("[data-composer-stop-icon]")) return true;
    const tid = (b.getAttribute && (b.getAttribute("data-testid") || b.getAttribute("data-test-id"))) || "";
    if (tid === "stop-button" || /\bstop\b/i.test(tid)) return true;
    const aria = ((b.getAttribute && (b.getAttribute("aria-label") || b.getAttribute("title"))) || "").trim();
    if (/^(?:stop|interrompre|cancel|abort|detener|abbrechen|ferma|parar)\b/i.test(aria) || /\bstop\s+(?:generat|stream|respons)/i.test(aria)) return true;
    return hasStopSquareSvg(b);
  };
  const isIgnoredSubmit = (b) => {
    if (!b || (b.closest && b.closest("#zs-root"))) return true;
    if (b.closest && b.closest("nav, aside, header, [data-message-author-role], [data-message-role]")) return true;
    if (isStopBtn(b) || isExplicitSend(b)) return false;
    if (b.hasAttribute && (b.hasAttribute("data-start-dictation") || b.hasAttribute("data-start-voice") || b.hasAttribute("data-composer-action") || b.hasAttribute("aria-haspopup") || b.hasAttribute("aria-expanded"))) return true;
    if (b.getAttribute && b.getAttribute("role") === "combobox") return true;
    const tid = (b.getAttribute && (b.getAttribute("data-testid") || "")) || "";
    const aria = (b.getAttribute && (b.getAttribute("aria-label") || "")) || "";
    return /voice|dictat|speech|attach|add files|expand|close|dismiss|menu/i.test(`${tid} ${aria}`);
  };
  const composerRoots = () => {
    const ed = getEditor();
    const f = composerFrame();
    const surface = ed && ed.closest ? ed.closest("[class*='composer-surface'], [data-chatgpt-composer], [data-composer-primary], [data-testid*='composer']") : null;
    const out = [];
    if (f) out.push(f);
    if (surface && surface !== f) out.push(surface);
    return out;
  };
  const submitButton = () => {
    return stopButton() || sendButton();
  };
  const stopButton = () => {
    const sel = `${S.stopBtn}, #composer-submit-button, button[data-composer-submit], button`;
    for (const root of composerRoots()) {
      for (const b of root.querySelectorAll(sel)) {
        if (!isIgnoredSubmit(b) && isVisibleBox(b) && isStopBtn(b)) return b;
      }
    }
    for (const b of document.querySelectorAll('#composer-submit-button, button[data-composer-submit], button[data-testid="stop-button"], button[data-stop-streaming], button[data-stop-generating]')) {
      if (!isIgnoredSubmit(b) && isVisibleBox(b) && isStopBtn(b)) return b;
    }
    return null;
  };
  const sendButton = () => {
    if (stopButton()) return null;
    let disabled = null;
    const explicit = '#composer-submit-button, button[data-composer-submit], button[data-testid="send-button"], button[data-test-id="send-button"], button[data-composer-action="send"]';
    const roots = composerRoots();
    const candidates = [...roots.map(root => [root, explicit]), ...roots.map(root => [root, S.submitBtn]), [document, explicit]];
    for (const [root, selector] of candidates) {
      for (const b of root.querySelectorAll(selector)) {
        if (isIgnoredSubmit(b) || !isVisibleBox(b) || isStopBtn(b)) continue;
        if (isBtnDisabled(b)) { disabled ||= b; continue; }
        return b;
      }
    }
    return disabled;
  };

  // ── Generation detection ──────────────────────────────────────────────────
  // The stop button is present for the ENTIRE generation, so detection is simple.
  // Growth tracking covers the instants around start/end AND the wedged-stop case
  // - which DOES happen on ChatGPT (seen live: the reply had finished, yet the
  // submit control stayed in its "Interrompre la réponse" role, so every send was
  // refused and the tool result was stranded in the composer).
  function streamText(item) {
    return item ? textWithout(item, ".zs-chip") : "";
  }
  const streamLen = (item) => streamText(item === undefined ? lastAssistant() : item).length;

  let _streamMax = -1, _streamAt = 0, _streamItem = null;
  function sampleStream() {
    const item = lastAssistant();
    const len = streamText(item).length;
    const now = Date.now();
    if (item !== _streamItem || len < _streamMax - 400) {
      _streamItem = item; _streamMax = len; _streamAt = now; return;
    }
    if (len > _streamMax) { _streamMax = len; _streamAt = now; }
  }
  const grewWithin = (ms) => _streamMax > 1 && Date.now() - _streamAt < ms;

  const WEDGE_MS = 25000;
  let _stopSince = 0, _sawIdle = false, _stopFresh = false;
  let _sawStop = false, _sawStopItem = null, _sawStopMax = -1;
  const replyComplete = (item) => {
    if (!item) return false;
    if (item.querySelector && item.querySelector('.result-streaming, [aria-busy="true"], [data-is-streaming="true"]')) return false;
    if (item.getAttribute && item.getAttribute("data-message-complete") === "true") return true;
    return !!(item.querySelector && item.querySelector('[data-assistant-message-actions]'));
  };
  function genActive() {
    sampleStream();
    if (_sawStopItem !== _streamItem || _streamMax < _sawStopMax - 400) {
      _sawStop = false;
      _sawStopItem = _streamItem;
    }
    const stopEl = stopButton();
    const now = Date.now();
    if (stopEl) {
      if (!_stopSince) { _stopSince = now; _stopFresh = _sawIdle; }
      _sawStop = true;
      _sawStopMax = _streamMax;
      const it = lastAssistant();
      const silentMs = now - _streamAt;
      if (it && replyComplete(it) && _streamMax > 0 && (isBtnDisabled(stopEl) ? silentMs > 2000 : silentMs > 15000)) {
        try {
          const r = readAssistant().reply;
          if (typeof ZSParse === "undefined" || !ZSParse.hasOpenToolBlock(r)) return false;
        } catch {
          return false;
        }
      }
      // Freshly appeared, enabled stop button waiting on the first reply token
      // (warmup / reasoning phase): honor WARMUP_MS instead of treating it as wedged.
      if (_stopFresh && !isBtnDisabled(stopEl)) {
        const items = allItems();
        const awaitingFirst =
          (items.length > 0 && isUserItem(items[items.length - 1])) ||
          (it && (!it.querySelector(S.reply) || streamText(it).trim() === ""));
        if (awaitingFirst && now - _stopSince < timings.WARMUP_MS) return true;
      }
      // Trust the stop button while the stream advances, or just after it
      // appeared (generation spinning up). Frozen past WEDGE_MS ⇒ treat as done.
      const grace = _stopFresh ? WEDGE_MS : 2000;
      return (now - _streamAt < WEDGE_MS) || (now - _stopSince < grace);
    }
    _stopSince = 0;
    _stopFresh = false;
    _sawIdle = true;
    const itNow = lastAssistant();
    if (itNow && itNow.querySelector && itNow.querySelector('.result-streaming, [aria-busy="true"], [data-is-streaming="true"]')) {
      if (now - _streamAt < WEDGE_MS) return true;
    }
    // Settle once the stop button disappears (avoid reacting to brief DOM swaps).
    if (_sawStop) return (now - _streamAt) < (replyComplete(itNow) ? 350 : 900);
    return grewWithin(timings.GEN_IDLE_MS);
  }
  const isGenerating = genActive;
  const isBusyNow = genActive;
  const isHardGenerating = genActive;

  // ChatGPT exposes no reliable per-turn "stopped" marker → never halted.
  const turnHalted = () => false;

  // ── Truncation "Continue generating" button ───────────────────────────────
  function findContinueBtn() {
    for (const b of document.querySelectorAll("button")) {
      if (b.offsetParent === null) continue;
      if (RE.continueBtn.test((b.innerText || "").trim())) return b;
    }
    return null;
  }
  function clickContinueBtn() {
    const b = findContinueBtn();
    if (!b) return false;
    try { b.click(); return true; } catch { return false; }
  }

  function snapshot() {
    try {
      const it = lastAssistant();
      if (!it) return { th: 0, rp: 0 };
      return { th: 0, rp: itemText(it).length };
    } catch { return {}; }
  }

  function readAssistant() {
    const item = lastAssistant();
    if (!item) return { present: false, reply: "", thinking: "", item: null };
    const { nodes, fallback } = replyContainers(item);
    const excl = fallback
      ? `.zs-chip, ${CHROME_EXCL}, button, [role="toolbar"], .sr-only`
      : `.zs-chip, ${CHROME_EXCL}`;
    return {
      present: true,
      reply: nodes.map((m) => textWithout(m, excl)).join("\n").trim(),
      thinking: "", // reasoning is gated by the stop button, not parsed as text
      item,
    };
  }

  async function waitFor(pred, timeout) {
    if (timeout <= 0) return false;
    if (pred()) return true;
    const deadline = Date.now() + timeout;
    return new Promise((resolve, reject) => {
      let observer = null, poll = null, wake = null, done = false;
      const root = composerFrame();
      function finish(value, error) {
        if (done) return;
        done = true;
        clearTimeout(poll);
        clearTimeout(wake);
        if (observer) observer.disconnect();
        if (root && root.removeEventListener) root.removeEventListener("input", schedule);
        if (error) reject(error);
        else resolve(value);
      }
      function check() {
        if (done) return;
        try {
          if (Date.now() >= deadline) return finish(false);
          if (pred()) finish(true);
        } catch (error) {
          finish(false, error);
        }
      }
      function schedule() {
        if (done || wake !== null || document.hidden) return;
        wake = setTimeout(() => { wake = null; check(); }, 25);
      }
      function tick() {
        poll = null;
        check();
        if (!done) poll = setTimeout(tick, Math.min(120, Math.max(1, deadline - Date.now())));
      }
      if (root && !document.hidden && typeof MutationObserver === "function") {
        try {
          observer = new MutationObserver(schedule);
          observer.observe(root, {
            childList: true, subtree: true, characterData: true, attributes: true,
            attributeFilter: ["disabled", "aria-disabled", "data-testid", "data-test-id", "aria-label", "aria-busy"],
          });
          if (root.addEventListener) root.addEventListener("input", schedule);
        } catch {
          if (observer) observer.disconnect();
          observer = null;
        }
      }
      poll = setTimeout(tick, Math.min(120, Math.max(1, deadline - Date.now())));
    });
  }

  // ── Sending ───────────────────────────────────────────────────────────────
  // ProseMirror listens to the browser's native editing pipeline, so
  // document.execCommand("insertText") over a select-all reliably replaces the
  // content and fires the input events that enable the send button. Validated
  // live on chatgpt.com.
  // ChatGPT's ProseMirror has the same failure mode as Gemini's Quill: inserting
  // a large result is one uninterruptible synchronous burst on the main thread.
  // Measured live on chatgpt.com, 2026-08:
  //   - one insertText of a 1500-line / 60k-char string: tab frozen >45s, nothing
  //     clickable, no repaint, Stop button dead.
  //   - LINE COUNT is the entire cost, not size: a single 120 000-char line
  //     inserts in 13ms, because each line becomes its own ProseMirror block and
  //     every insert re-renders the document. So the char cap can stay generous
  //     and the line cap is the real lever.
  //   - line-by-line with a yield every N lines, 1200 lines: N=120 -> 11.9s total
  //     with a 4.4s worst freeze; N=25 -> 7.9s total with a 1.0s worst freeze.
  //   - a synthetic PASTE of the same 1200 lines is far faster (18ms), but it is
  //     UNUSABLE here: ChatGPT turns a pasted message into a file attachment on
  //     send. See pasteEditorText for the full story. Typing it is.
  // ChatGPT's own hard input cap, MEASURED live 2026-08-14 (not a guess, and not
  // the perf limit below): the composer's submit button silently goes `disabled`
  // once the editor holds more than ~139 300 characters - 139 300 sends, 139 500
  // does not, reproducible across repeats. It is a CLIENT-side gate, so an
  // oversized message is not rejected with a visible "too long" error, it simply
  // cannot be sent at all; nothing in the bundles exposes the constant, so the
  // boundary was bracketed by filling the editor and reading button.disabled.
  // 120 000 is kept as our cap: it is chosen for the freeze cost documented
  // above, and it happens to sit comfortably under the real ceiling, so a result
  // we are willing to send is always a result ChatGPT will accept.
  const SEND_HARD_CAP = 139300;  // measured; for reference and headroom checks
  const SEND_MAX_CHARS = 120000; // characters are essentially free (see above)
  const SEND_MAX_LINES = 600;    // the line count is what costs, and we type it
  const INSERT_CHUNK_LINES = 25; // measured sweet spot: 3.0s total, 0.4s worst freeze

  function truncateForSend(text) {
    if (!text) return text;
    const lines = String(text).split("\n");
    if (text.length <= SEND_MAX_CHARS && lines.length <= SEND_MAX_LINES) return text;
    const marker = (what) =>
      `\n\n[…ZeroScript: result truncated (${what}) so it can be pasted into ` +
      `ChatGPT's composer without freezing the page. Do NOT re-run the command; ` +
      `work with the head and tail shown here…]\n\n`;
    let out, note;
    if (lines.length > SEND_MAX_LINES) {
      const head = Math.floor(SEND_MAX_LINES * 0.85);
      const tail = SEND_MAX_LINES - head;
      note = `${lines.length - SEND_MAX_LINES} of ${lines.length} lines omitted`;
      out = lines.slice(0, head).join("\n") + marker(note) + lines.slice(lines.length - tail).join("\n");
    } else {
      out = text;
    }
    if (out.length > SEND_MAX_CHARS) {
      const budget = SEND_MAX_CHARS - 300;
      const head = Math.floor(budget * 0.85);
      note = `${out.length - budget} of ${out.length} characters omitted`;
      out = out.slice(0, head) + marker(note) + out.slice(out.length - (budget - head));
    }
    diag("send.truncated", { from: text.length, to: out.length, lines: lines.length });
    return out;
  }

  // Select the whole composer, so whatever we insert REPLACES its contents.
  function selectAll(ed) {
    ed.focus();
    const sel = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(ed);
    sel.removeAllRanges();
    sel.addRange(range);
  }

  // DO NOT USE for injected sends - kept only for reference/fallback.
  //
  // A synthetic paste is by far the fastest way to fill this composer (18ms for
  // 1200 lines vs 7.9s of typing) - but ChatGPT REMEMBERS that the content was
  // pasted and, on submit, materialises it as a "Texte collé.txt" / "Pasted
  // text.txt" DOCUMENT ATTACHMENT instead of an inline message. Seen live: the
  // system prompt went out as a file, which burns the free tier's SEPARATE
  // "chats with files or images" quota and then paused the whole conversation
  // ("Chat en pause jusqu'à la réinitialisation du quota").
  //
  // The conversion is not visible at paste time - the text really is in the
  // composer, and pasting up to 400 lines / 20k chars showed no attachment chip.
  // It happens at SEND. So there is nothing to detect and fall back from: the
  // only safe path is to never paste an injected message in the first place.
  async function pasteEditorText(ed, text) {
    selectAll(ed);
    const dt = new DataTransfer();
    dt.setData("text/plain", text);
    ed.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
    // ProseMirror applies the paste asynchronously; confirm it actually landed
    // before reporting success, so the caller can fall back if it did not.
    const want = text.trim();
    if (!want) return true;
    return await waitFor(() => (ed.textContent || "").trim().length > 0, 3000);
  }

  function yieldTick() {
    if (typeof MessageChannel === "undefined") return sleep(0);
    return new Promise((r) => {
      const mc = new MessageChannel();
      mc.port1.onmessage = () => r();
      mc.port2.postMessage(null);
    });
  }

  // Fallback: type it. Yielding does not make this faster - it keeps the page
  // alive while it happens, so the user can still click (and Stop still works).
  async function typeEditorText(ed, text, guard = () => {}) {
    guard();
    if (ed.tagName === "TEXTAREA") {
      ed.focus();
      const proto = window.HTMLTextAreaElement && window.HTMLTextAreaElement.prototype;
      const setter = proto && Object.getOwnPropertyDescriptor(proto, "value");
      if (ed._valueTracker && typeof ed._valueTracker.setValue === "function") {
        ed._valueTracker.setValue(text ? "" : "x");
      }
      if (setter && setter.set) setter.set.call(ed, text);
      else ed.value = text;
      try {
        ed.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
      } catch {
        ed.dispatchEvent(new Event("input", { bubbles: true }));
      }
      ed.dispatchEvent(new Event("change", { bubbles: true }));
      return;
    }
    selectAll(ed);
    const lines = String(text).split("\n");
    const t0 = Date.now();
    for (let i = 0; i < lines.length; i++) {
      guard();
      if (!ed.isConnected) throw new Error("ChatGPT replaced its editor during insertion.");
      if (lines[i]) document.execCommand("insertText", false, lines[i]);
      // insertLineBreak, never a synthetic Enter: Enter is what SENDS on ChatGPT.
      if (i < lines.length - 1) document.execCommand("insertLineBreak");
      if (i && i % INSERT_CHUNK_LINES === 0) {
        await (typeof document !== "undefined" && document.hidden ? yieldTick() : sleep(0));
        if (document.activeElement !== ed) {
          ed.focus();
          const sel = window.getSelection();
          const range = document.createRange();
          range.selectNodeContents(ed);
          range.collapse(false);
          sel.removeAllRanges();
          sel.addRange(range);
        }
      }
    }
    if (lines.length > INSERT_CHUNK_LINES) diag("send.insertDone", { lines: lines.length, ms: Date.now() - t0 });
  }

  // Typing is the ONLY path for injected sends: it is slower, but it produces a
  // real inline message instead of a file attachment (see pasteEditorText).
  let zsFastInsertFailed = false;
  async function setEditorTextV22(ed, text, guard = () => {}, frame = null) {
    guard();
    const lines = String(text).split("\n");
    if (ed.tagName === "TEXTAREA" || lines.length < 8 || lines.length > 650 || lines.some((l) => l.length > 4000)) {
      return typeEditorText(ed, text, guard);
    }
    const check = () => {
      guard();
      if (document.hidden || !ed.isConnected) {
        throw new Error("Composer detached or hidden. Submission paused; check the draft.");
      }
      if (document.activeElement !== ed) {
        ed.focus();
        const sel = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(ed);
        range.collapse(false);
        sel.removeAllRanges();
        sel.addRange(range);
      }
    };
    selectAll(ed);
    let lastYield = performance.now();
    let ok = true;
    for (let i = 0; i < lines.length;) {
      check();
      let j = i + 1;
      let block = lines[i];
      while (j < lines.length && j - i < 6 && block.length + 1 + lines[j].length <= 4000) {
        block += "\n" + lines[j++];
      }
      if (block && !document.execCommand("insertText", false, block)) { ok = false; break; }
      if (j < lines.length && !document.execCommand("insertLineBreak")) { ok = false; break; }
      i = j;
      if (i < lines.length && performance.now() - lastYield >= 12) {
        await sleep(0);
        lastYield = performance.now();
      }
    }
    check();
    const actual = (ed.innerText || "").replace(/\s+/g, " ").trim();
    if (ok && (actual === String(text).replace(/\s+/g, " ").trim() || (frame && setupDraftMatches(ed, deliveryText(text), frame)))) return;
    zsFastInsertFailed = true;
    return typeEditorText(ed, text, guard);
  }
  async function setEditorText(ed, text, guard = () => {}, frame = null) {
    guard();
    if (zsFastInsertFailed) return await typeEditorText(ed, text, guard);
    return await setEditorTextV22(ed, text, guard, frame);
  }

  // A cleared editor, a toolbar icon or a detached React subtree is NOT a
  // delivery receipt. Only continue the agent from the matching new user turn.
  const deliveryText = (s) => String(s || "").replace(/[\u200b\ufeff]/g, "").replace(/\s+/g, " ").trim();
  function deliveryEditor() {
    const node = getEditor();
    if (!node || !node.isConnected || !isVisibleBox(node) ||
        node.closest('#pending-home-input, [data-testid="pending-home-input"], [aria-hidden="true"], [inert], [aria-disabled="true"], #zs-root, [data-message-author-role], [data-message-role], .cm-editor')) return null;
    const ours = node.getAttribute("data-zs-locked") === "1";
    if (node.tagName === "TEXTAREA") return !node.disabled && (ours || !node.readOnly) ? node : null;
    return ours || node.isContentEditable ? node : null;
  }
  function deliveryDraft(node) {
    return deliveryText(node.tagName === "TEXTAREA" ? node.value : (node.innerText || node.textContent));
  }
  // ProseMirror rewrites URLs into link chips and may insert extra line
  // boundaries, directional marks and globe icons. Preserve every substantive
  // character: compare the entire framed body, never just length or tags.
  function setupDraftMatches(ed, expected, frame) {
    if (!frame || ed.tagName === "TEXTAREA") return deliveryDraft(ed) === expected;
    const compact = value => String(value || "").normalize("NFC")
      .replace(/[\s\u00ad\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]/g, "");
    const want = compact(expected);
    if (!want.includes(frame.begin) || !want.endsWith(frame.end)) return false;
    const richLink = 'a[href], [data-href], [data-url], [data-link-url]';
    if (!ed.querySelector(richLink) && (compact(ed.textContent) === want || compact(ed.innerText) === want)) return true;
    const parts = [];
    const walk = node => {
      if (node.nodeType === 3) { parts.push(node.nodeValue); return; }
      if (node.nodeType !== 1 || node.matches("br, svg, .ProseMirror-separator, .ProseMirror-trailingBreak")) return;
      if (node.matches(richLink)) {
        const href = ["href", "data-href", "data-url", "data-link-url"].map(attr => node.getAttribute(attr)).find(v => /^https?:\/\//i.test(v || ""));
        if (href) {
          if (expected.includes(href)) { parts.push(href); return; }
          // A browser-resolved href may add only the slash on a bare host.
          if (/^https?:\/\/[^/?#]+\/$/i.test(href) && expected.includes(href.slice(0, -1))) {
            parts.push(href.slice(0, -1)); return;
          }
        }
      }
      for (const child of node.childNodes) walk(child);
    };
    walk(ed);
    const got = compact(parts.join(""));
    return got === want || got.replace(/(?:🌐|🔗|↗|\ufffc)\ufe0f?(?=https?:\/\/)/gi, "") === want;
  }
  function existingDraft(node) {
    const form = node.closest("form") || node.parentElement;
    return deliveryDraft(node) || (form && [...form.querySelectorAll(
      'input[type=file], [data-testid="attachment-preview"], [data-testid="file-preview"], [data-testid^="attachment-item"], [data-composer-attachment]'
    )].some(el => el.tagName === "INPUT" ? el.files?.length : isVisibleBox(el)));
  }
  const deliveryRoleSelector = (role, short) => [
    ...["data-message-author-role", "data-message-role", "data-conversation-role", "data-turn", "data-author-role", "data-message-author", "data-role"].map(a => '[' + a + '="' + role + '"]'),
    ...["data-content-search-unit-key", "data-chatgpt-search-unit-key"].flatMap(a => [role, short].map(v => '[' + a + '$=":' + v + '"]')),
    '[data-testid="' + role + '-message"]'
  ].join(",");
  const deliveryUserSelector = deliveryRoleSelector("user", "u") + ", " + S.userBubble;
  const deliveryAssistantSelector = deliveryRoleSelector("assistant", "a") + ", [data-response-body], [data-assistant-markdown-root], [data-assistant-markdown], [data-markdown-text-style='assistant-message']";
  const deliveryExcluded = '#zs-root, .zs-chip, form, nav, aside, script, style, button, [role="toolbar"], [data-user-message-actions], [data-message-content-controls]';
  function deliveryUsers() {
    // Search all role tiers: during hydration a new user turn may use a
    // different wrapper from the older turns chosen by allItems().
    const nodes = new Set(allItems().filter(isUserItem));
    for (const el of document.querySelectorAll(deliveryUserSelector)) nodes.add(el);
    return [...nodes].filter(el => !el.closest(deliveryExcluded + ", " + deliveryAssistantSelector));
  }
  function framedSetup(text) {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    const key = Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
    const begin = "ZSBEGIN" + key, end = "ZSEND" + key;
    // Leave ZeroScript's own SYS marker and result header at offset zero.
    const header = /^(?:\u27e6ZS-SYS\u27e7|Output of 'list_(?:commands|tools)':)[ \t]*\r?\n/.exec(text)?.[0] || "";
    const body = text.slice(header.length);
    const note = "ZSBEGIN and ZSEND are delivery markers only. Do not repeat them.";
    return {begin, end, text: header + begin + "\n" + note + "\n" + body + "\n" + end};
  }
  function hasSetupReceipt(el, frame) {
    // Both tags must be in the SAME new user bubble. Don't concatenate
    // separate turns or let an assistant echo or our own result card count.
    if (el.querySelector(deliveryAssistantSelector)) return false;
    for (const child of el.querySelectorAll(deliveryUserSelector)) {
      if (child.closest(deliveryExcluded)) continue;
      const nested = (child.textContent || "").replace(/[\s\u200b-\u200f\ufeff]/g, "");
      if (nested.includes(frame.begin) || nested.includes(frame.end)) return false;
    }
    const check = value => {
      const compact = value.replace(/[\s\u200b-\u200f\ufeff]/g, "");
      const start = compact.indexOf(frame.begin);
      return start >= 0 && compact.indexOf(frame.end, start + frame.begin.length) > start + frame.begin.length;
    };
    return check(deliveryPayload(el));
  }
  function deliveryPayload(el) {
    if (!el.querySelector(deliveryExcluded)) return el.textContent || "";
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let node, value = "";
    while ((node = walker.nextNode())) {
      if (!node.parentElement?.closest(deliveryExcluded)) value += node.nodeValue;
    }
    return value;
  }
  // Bind an optional canonical ID only to a user bubble that contained
  // BOTH fresh markers. No weak IDs, shell IDs or inferred assistant roles.
  function stableDeliveryId(el) {
    if (!el || !el.closest(deliveryUserSelector) || el.closest(deliveryAssistantSelector)) return "";
    const node = el.closest("[data-message-id]");
    if (!node || node.closest(deliveryAssistantSelector) || node.querySelector(deliveryAssistantSelector)) return "";
    const id = node.getAttribute("data-message-id") || "";
    return /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id) && /[1-9a-f]/i.test(id) ? id : "";
  }
  // Only in memory, only during this startup. Never infer a new successful
  // delivery from an ID or a prefix alone. A known ID can re-identify an
  // already verified setup after ChatGPT folds or re-parents its body.
  function setupReceiptCheck({begin, end}, accepted) {
    const frame = {begin, end}, until = Date.now() + 120000;
    let pairedId = stableDeliveryId(accepted);
    const receiptStatus = () => {
      if (Date.now() >= until) return "expired";
      const users = deliveryUsers().filter(el => {
        const text = (el.textContent || "").trim();
        if (!el.isConnected || !text) return false;
        // The accessible "You said:" heading may be a sibling of the
        // real user payload in ChatGPT's canonical conversation layout.
        if (el.matches('.sr-only, h5, h6, [data-conversation-role="user"]') &&
            !el.hasAttribute("data-message-id") && !el.querySelector(deliveryUserSelector) &&
            (/^(?:you said|vous avez dit|you|user)\s*[:：]?$/i.test(text) ||
             (el.matches(".sr-only") && text.length <= 40))) return false;
        return true;
      });
      if (!users.length) return "missing";
      if (users.length > 40 || !users.some(el => users.every(other => other === el || el.contains(other)))) return "ambiguous";
      const matching = users.filter(el => hasSetupReceipt(el, frame));
      if (matching.length > 1) return "ambiguous";
      if (matching.length === 1) {
        const liveId = stableDeliveryId(matching[0]);
        if (!pairedId && liveId) pairedId = liveId;
        return "valid";
      }
      if (!pairedId) return "wrong";
      // Some remounts show only the beginning of a long message. Require
      // the same explicit UUID and the original leading random marker,
      // and reject any contradictory complete endpoint on that same turn.
      for (const el of users) {
        if (stableDeliveryId(el) !== pairedId || el.querySelector(deliveryAssistantSelector)) continue;
        const text = deliveryPayload(el).replace(/[\s\u200b-\u200f\ufeff]/g, "");
        const tags = text.match(/ZS(?:BEGIN|END)[a-f0-9]{32}/gi) || [];
        if (tags.some(tag => tag !== begin && tag !== end)) return "wrong";
        if (text.includes(begin) && !text.includes(end)) return "valid";
      }
      return "wrong";
    };
    return {matchesDelivery: () => receiptStatus() === "valid", receiptStatus};
  }
  // A folded or unmounted user bubble is not proof either way. Only the
  // core can complete a pending send, using the exact unique challenge in
  // the new assistant reply. This guard rejects contrary evidence; it never
  // infers delivery from "Ready", a clear composer, or visual DOM ordering.
  function catalogReceipt(frame, challenge, previous) {
    if (!frame || !/^Ready [0-9a-f]{24}$/.test(challenge || "") ||
        !frame.text.slice(-400).includes(challenge)) return null;
    const header = /^(Output of 'list_(?:commands|tools)':)\s*/.exec(frame.text);
    const key = conversationKey();
    if (!header || !key) return null;
    const compact = s => String(s || "").replace(/[\s\u200b-\u200f\ufeff]/g, "").replace(/[‘’]/g, "'");
    const head = compact(header[1]), start = head + frame.begin;
    const until = Date.now() + 90000;
    const oldIds = new Set([...previous].map(stableDeliveryId).filter(Boolean));
    const oldTags = new Set([...previous].map(el => compact(deliveryPayload(el)).match(/ZSBEGIN[a-f0-9]{32}/)?.[0]).filter(Boolean));
    let seenId = "", conflict = false;
    const block = () => { conflict = true; return 0; };
    return () => {
      if (conflict || Date.now() >= until || conversationKey() !== key) return 0;
      // A ChatGPT turn can have a role on both its container and a child,
      // a separate accessibility label, or even a second rendering of one
      // message UUID. Only count distinct explicit user turns, not aliases.
      const users = deliveryUsers().filter(el => el.isConnected && el.matches(deliveryUserSelector) &&
        !el.matches(".sr-only, h5, h6") && !el.querySelector(deliveryAssistantSelector));
      if (users.length > 120) return block();
      const roots = users.filter(el => !users.some(p => p !== el && p.contains(el)));
      const fresh = new Set();
      let full = false;
      for (const root of roots) {
        const own = users.filter(el => root.contains(el));
        const id = own.map(stableDeliveryId).find(Boolean) || "";
        const raw = compact(deliveryPayload(root));
        if (!raw || /^(?:Yousaid|Vousavezdit|You|User)[:：]?$/i.test(raw)) continue;
        const tags = raw.match(/ZS(?:BEGIN|END)[a-f0-9]{32}/g) || [];
        if (oldIds.has(id) || tags.some(tag => oldTags.has(tag)) ||
            (own.some(el => previous.has(el)) && !raw.includes(frame.begin))) continue;
        if (tags.some(tag => tag !== frame.begin && tag !== frame.end)) return block();
        const started = raw.includes(start);
        if (!started && !(id && id === seenId) && !raw.includes(head)) return block();
        // The nonce and role were first seen on this freshly submitted
        // user turn. Its body may be replaced or folded before the reply.
        if (started && id) seenId = id;
        fresh.add(id || root);
        if (fresh.size > 1) return block();
        if (!started) continue;
        for (const el of own) {
          for (const attr of ["data-user-message-copy", "data-message-content", "aria-label"]) {
            const value = compact(el.getAttribute(attr));
            const i = value.indexOf(start);
            if (i >= 0 && value.indexOf(frame.end, i + start.length) > i + start.length) full = true;
          }
        }
      }
      // 1 = pending the independent exact response check, NOT acknowledged.
      return full ? 2 : 1;
    };
  }
  function matchesDelivery(el, expected) {
    const skip = '.zs-chip, .sr-only, button, [role="toolbar"], [data-user-message-actions], [data-message-content-controls]';
    const body = el.querySelector(S.userBubble + ", .whitespace-pre-wrap");
    const matches = (node) => {
      if (deliveryText(textWithout(node, skip)) === expected) return true;
      // The general response reader skips data-conversation-role as an
      // accessibility marker. Some user turns put their whole payload there.
      // Preserve every non-UI text node, including CSS-folded text, and
      // reconstruct layouts that render each line as a sibling inline span.
      const lines = [];
      const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
      let part;
      while ((part = walker.nextNode())) {
        if (part.parentElement?.closest(skip + ', script, style, [data-conversation-role="assistant"]')) continue;
        lines.push(part.nodeValue);
      }
      if (deliveryText(lines.join("")) === expected || deliveryText(lines.join("\n")) === expected) return true;
      // In a labeled bubble the actual payload can be one text node
      // between the sender label and timestamp. Never accept just a prefix,
      // a cleared input, or text from the assistant as a receipt.
      return expected.length >= 96 && lines.some(s => deliveryText(s) === expected);
    };
    return (body && matches(body)) || matches(el);
  }
  async function typeAndSend(text, images, options = {}) {
    // Only the startup handshake supplies a cancellation hook. Manual sends
    // and ordinary tool results keep their original payload unchanged.
    const frame = typeof options?.isCancelled === "function" ? framedSetup(text) : null;
    if (frame) text = frame.text;
    const original = text;
    text = truncateForSend(text);
    if (options?.isCancelled && text !== original)
      throw new Error("ChatGPT setup is too large. Shorten the custom prompt or reduce enabled tools and skills, then try again.");
    const expected = deliveryText(text);
    if (!expected) throw new Error("No message to send to ChatGPT.");
    const path = location.pathname;
    const wasLocked = _locked;
    const cancelled = () => !!options?.isCancelled?.();
    const check = (submitted = false) => {
      if (cancelled()) throw new Error("ChatGPT send cancelled.");
      if (!submitted && (document.hidden || location.pathname !== path))
        throw new Error("ChatGPT changed tabs or chats before sending. Check the draft and try again.");
    };
    const guardDraft = () => { throw new Error("ChatGPT has an unsent draft or attachment. Save it or clear the composer, then try again."); };
    const canWrite = () => {
      check();
      return !!deliveryEditor() && !stopButton() && !genActive();
    };
    if (!await waitFor(canWrite, 5000))
      throw new Error("ChatGPT is still loading or generating. Wait for it to finish, then try again.");
    const previous = new Set(deliveryUsers());
    let ed;
    try {
      // One retry for hydration replacing an editor BEFORE any submit. Never
      // replay a click after a timeout: the first click may still be in flight.
      for (let pass = 0; pass < 2; pass++) {
        check();
        ed = deliveryEditor();
        if (!ed || stopButton()) throw new Error("ChatGPT's composer is not ready. Try again in a moment.");
        if (wasLocked && ed.getAttribute("data-zs-locked") === "1") {
          if (ed.tagName === "TEXTAREA") ed.removeAttribute("readonly");
          else ed.setAttribute("contenteditable", ed.dataset.zsPrevCe || "true");
        }
        if (existingDraft(ed)) guardDraft();
        let submitted = false, manualEdit = false;
        const protect = ev => { if (ev.isTrusted) manualEdit = true; };
        const actions = frame ? ["keydown", "paste", "cut", "drop", "compositionstart"] : [];
        for (const name of actions) ed.addEventListener(name, protect, true);
        const intact = () => !manualEdit && setupDraftMatches(ed, expected, frame);
        try {
          await setEditorText(ed, text, check, frame);
          await sleep(50); // React may replace the editor after the input event.
          check();
          if (ed !== deliveryEditor() || !ed.isConnected) throw new Error("ChatGPT replaced the editor.");
          if (!intact()) throw new Error("ChatGPT did not keep the full message. Check the draft before retrying.");
          if (images?.length && !await attachImages(images))
            throw new Error("ChatGPT did not finish attaching the images.");
          let send;
          const ready = await waitFor(() => {
            check();
            if (ed !== deliveryEditor() || !ed.isConnected) throw new Error("ChatGPT replaced the editor.");
            if (!intact()) throw new Error("The ChatGPT draft changed. Check it before retrying.");
            send = sendButton();
            return !!send && !isBtnDisabled(send);
          }, images?.length ? 25000 : 5500);
          if (!ready) throw new Error("ChatGPT's Send button is unavailable. Check the draft and any limits shown in ChatGPT.");
          check();
          if (stopButton() || genActive() || deliveryUsers().some(el => !previous.has(el)))
            throw new Error("The ChatGPT conversation changed before sending. Check the draft and try again.");
          if (!send?.isConnected || isBtnDisabled(send) || isStopBtn(send) || !intact())
            throw new Error("ChatGPT's composer changed before sending. Check the draft and try again.");
          const catalog = catalogReceipt(frame, options?.catalogChallenge, previous);
          const clicked = Date.now();
          submitted = true;
          send.click();
          let accepted, pendingCatalog = false;
          const ack = await waitFor(() => {
            check(true);
            accepted = deliveryUsers().find(el => !previous.has(el) && (frame ? hasSetupReceipt(el, frame) : matchesDelivery(el, expected)));
            if (accepted || !catalog) return !!accepted;
            const proof = catalog();
            if (proof === 2) return true;
            pendingCatalog = proof === 1 && Date.now() - clicked >= 1000;
            return pendingCatalog;
          }, 12000);
          if (pendingCatalog) {
            return {acknowledged: false, pendingCatalog: true, matchesCatalog: () => !!catalog()};
          }
          if (!ack) throw new Error("Could not confirm this message in ChatGPT. Check the chat before retrying to avoid sending it twice.");
          diag("send.confirmed", {chars: text.length});
          if (catalog) return {acknowledged: true, matchesCatalog: () => !!catalog()};
          return frame && accepted ? {acknowledged: true, ...setupReceiptCheck(frame, accepted)} : {acknowledged: true};
        } catch (error) {
          if (submitted || manualEdit || pass || images?.length || (ed.isConnected && ed === getEditor())) throw error;
          if (!await waitFor(canWrite, 2500) || existingDraft(deliveryEditor())) throw error;
          diag("send.editorReplaced", {});
        } finally {
          for (const name of actions) ed.removeEventListener(name, protect, true);
        }
      }
    } finally {
      if (wasLocked && _locked && !cancelled()) setInputLock(true);
    }
  }

  function stopGeneration() {
    const b = stopButton();
    if (b) try { b.click(); } catch {}
  }

  // No site modes to enforce on ChatGPT (model picker is left to the user).
  function enforceComposer() { return { ready: true }; }
  async function ensureComposerReady(reason) {
    if (!await waitFor(() => !!deliveryEditor(), 6000))
      return {ready:false, detail:"ChatGPT's composer is still loading. Reload this tab, then try again."};
    if (stopButton() || genActive())
      return {ready:false, detail:"ChatGPT is generating a reply. Wait until it finishes, then try again."};
    if (existingDraft(deliveryEditor()))
      return {ready:false, detail:"Save or clear your unsent ChatGPT draft and attachments before starting."};
    diag("mode_ready", {reason, provider:"chatgpt", hasEditor:true});
    return {ready:true};
  }

  // ── Error / limit detection (site chrome only) ────────────────────────────
  // A quota wall does NOT surface as an error banner: ChatGPT simply DISABLES the
  // send button (disabled=true, opacity .35, still in its send role) and prints a
  // "Chat en pause jusqu'à la réinitialisation du quota" notice. Nothing throws,
  // so without this the loop keeps re-typing into a composer that can never be
  // submitted and the bar sits on "running" forever - which is exactly what has
  // to be avoided. Reported as a normal site error so the core can end the turn
  // and tell the user.
  const sendIsDisabled = () => {
    const b = submitButton();
    return !!b && !isStopBtn(b) && isBtnDisabled(b);
  };
  const composerWedged = () => {
    const b = submitButton();
    return !!b && isStopBtn(b) && isBtnDisabled(b) && !genActive();
  };
  function pausedNotice() {
    // Only walk the DOM once the cheap signal (a disabled send) already says
    // something is wrong.
    for (const el of document.querySelectorAll("div,p,section")) {
      if (el.offsetParent === null || el.children.length > 6) continue;
      const t = (el.innerText || "").trim();
      if (t.length > 12 && t.length < 400 && RE.paused.test(t)) return t.slice(0, 240);
    }
    return null;
  }
  function scanError() {
    try {
      for (const el of document.querySelectorAll(S.errorSurfaces)) {
        if (el.offsetParent === null) continue;
        if (el.closest(S.msg)) continue; // model content, not UI chrome
        const t = (el.innerText || "").trim();
        if (t.length > 8 && t.length < 600 && RE.contextLimit.test(t)) return t.slice(0, 240);
      }
      // Composer has our text but ChatGPT refuses to accept it.
      if (editorText().trim() !== "") {
        if (composerWedged()) {
          return "ChatGPT's composer is stuck on \"stop\" and won't send - reload the page to recover this conversation.";
        }
        if (sendIsDisabled()) {
          return pausedNotice() ||
            "ChatGPT will not accept the message - its send button is disabled (quota reached, or the chat is paused).";
        }
      }
    } catch {}
    if (!getEditor()) return "The input box disappeared (session ended?).";
    return null;
  }
  const isTooLongMsg = (text) => RE.tooLong.test(text);
  const isBusyMsg = (text) => RE.busy.test(text);

  // ── Image attachment (best effort: paste + hidden file input) ─────────────
  function fileFromImage(img, i) {
    const mime = img.mimeType || "image/jpeg";
    const bin = atob(img.data);
    const arr = new Uint8Array(bin.length);
    for (let j = 0; j < bin.length; j++) arr[j] = bin.charCodeAt(j);
    const ext = mime.includes("png") ? "png" : "jpg";
    return new File([arr], `zeroscript_${Date.now()}_${i}.${ext}`, { type: mime });
  }
  async function attachImages(images) {
    const ed = getEditor();
    if (!ed || !images || !images.length) return false;
    const dt = new DataTransfer();
    images.forEach((img, i) => { try { dt.items.add(fileFromImage(img, i)); } catch {} });
    if (!dt.items.length) return false;
    ed.focus();
    ed.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
    // The real upload input (validated live 2026-08); the generic selector is a
    // fallback in case the testid is renamed.
    const fileInput = document.querySelector('input[data-testid="upload-photos-input"]') ||
      document.querySelector('input[type="file"]');
    if (fileInput) {
      try { fileInput.files = dt.files; fileInput.dispatchEvent(new Event("change", { bubbles: true })); } catch {}
    }
    // An upload preview appearing near the composer is the success signal.
    return await waitFor(() => {
      const box = composerFrame();
      return !!(box && box.querySelector("img, [class*='preview'], [class*='thumbnail']"));
    }, 15000);
  }
  function clearAttachments() {
    try {
      const box = composerFrame();
      if (!box) return;
      box.querySelectorAll("[aria-label*='upprimer'], [aria-label*='emove'], [aria-label*='Remove'], [class*='delete'], [class*='remove']")
        .forEach((d) => { try { d.click(); } catch {} });
    } catch {}
  }

  // ── New chat navigation ───────────────────────────────────────────────────
  function findNewChatButton() {
    return document.querySelector('a[data-testid="create-new-chat-button"]') ||
      [...document.querySelectorAll('a[href="/"], button')].find(
        (a) => a.offsetParent !== null && /new chat|nouvelle discussion|nouveau chat/i.test(a.getAttribute("aria-label") || a.textContent || "")
      ) || null;
  }
  async function openNewChat() {
    const btn = findNewChatButton();
    if (!btn) return false;
    const prevPath = location.pathname;
    try { btn.click(); } catch {}
    await waitFor(() => location.pathname !== prevPath && chatIsEmpty() && !!getEditor(), 6000);
    await waitFor(() => chatIsEmpty() && !!getEditor(), 2000);
    return true;
  }

  // "/" = a fresh chat whose conversation id is not assigned yet → "" (transient)
  // so the core never persists it as "started"; /c/<id> (and /g/<id>/c/<id>
  // for Projects/Custom GPTs) = a real conversation.
  const conversationKey = () => (/\/(?:u?c)\/[^/]+/.test(location.pathname) ? location.pathname : "");

  // ── ChatGPT-only system-prompt rules ──────────────────────────────────────
  // Appended to the shared system prompt via core/config.js's `providerNotes`
  // hook, so no other provider sees a word of this.
  //
  // Why ChatGPT needs the image rule and the others don't: ChatGPT reaches for
  // its own image GENERATION on any turn that carries an image, and answers by
  // producing a new picture instead of doing the Roblox work the image was
  // meant to illustrate. Its native image tool also runs in the sandbox that
  // cannot touch the user's project, so a generated image is a dead end here.
  const PROMPT_EXTRA = `- WHEN THE USER ASKS TO BUILD, EDIT, OR INSPECT IN ROBLOX STUDIO: output one fenced ZeroScript command block (\`\`\`json or \`\`\`\n###LUA###\n...\n###END_LUA###\n\`\`\`) so the extension runs it. Do not explain why you cannot execute locally, do not give manual steps, and never output raw \`\`\`lua blocks.
- WHEN THE USER SENDS AN IMAGE: treat it as reference material for their Studio project (do NOT generate or edit images unless explicitly asked).`;

  // ── User-send interception ────────────────────────────────────────────────
  function installSendHooks(handlers) {
    document.addEventListener(
      "keydown",
      (e) => {
        if (!e.isTrusted) return;
        if (e.key !== "Enter" || e.shiftKey || e.isComposing) return;
        const ed = getEditor();
        if (!ed || !ed.contains(e.target)) return;
        if (editorText().trim() === "") return;
        if (handlers.isBlocked()) return;
        // No session yet → nudge toward Start, but NEVER block the send. The
        // user is entitled to just chat with ChatGPT; the extension is opt-in.
        // This used to preventDefault + stopImmediatePropagation (ported from an
        // older, stricter pattern), which made a blank ChatGPT tab impossible to
        // type in until an agent was started - a regression against every other
        // provider. Matches deepseek.js: "nudge only; never block plain chat".
        if (!handlers.isStarted()) {
          if (!chatIsEmpty()) return; // existing conversation → not ours to gate
          handlers.onBlockedAttempt();
          return;
        }
        handlers.onUserMessage(assistantCount());
      },
      true
    );

    document.addEventListener(
      "click",
      (e) => {
        if (!e.isTrusted) return;
        if (!getEditor()) return;
        const t = e.target;
        // Native "Continue generating" = a clear intent to RESUME after truncation.
        const cont = t && t.closest && t.closest("button");
        if (cont && RE.continueBtn.test((cont.innerText || "").trim())) {
          handlers.onNativeContinue();
          return;
        }
        // Stop is tested FIRST: it is the same node as send, just in its other
        // role, so a stop click would otherwise read as a user send.
        const stop = t && t.closest && t.closest(S.stopBtn);
        if (stop && isStopBtn(stop)) { handlers.onNativeStop(); return; }
        const btn = t && t.closest && t.closest(S.submitBtn);
        if (btn && isStopBtn(btn)) { handlers.onNativeStop(); return; }
        if (!btn) return;
        if (handlers.isBlocked()) return;
        // Same as the keydown path: nudge, never block (see the comment there).
        if (!handlers.isStarted()) {
          if (!chatIsEmpty()) return;
          handlers.onBlockedAttempt();
          return;
        }
        handlers.onUserMessage(assistantCount());
      },
      true
    );
  }

  // ── Tool-block location for camouflage ────────────────────────────────────
  // ChatGPT wraps each fenced code block in ONE <pre> inside .markdown (markers
  // and JSON survive intact in textContent), so a whole ###LUA###…###END_LUA###
  // or JSON command block is one atomic <pre>. Hide every <pre> in the reply
  // whose text carries a command shape, plus any bare top-level paragraph that
  // holds an inline command (the model is told to use code blocks, but this
  // catches a stray inline one). React re-creates these nodes on every token, so
  // - like Gemini - we also mark the .markdown container with .zs-cmd-mask; the
  // overlay.css rule keeps every recreated <pre> hidden with no flash.
  const CMD_SHAPE = /"(?:command|tool)"\s*:\s*"|###\s*lua|###mcp_tool###/i;
  // Marker pair, for the UNFENCED case below. Kept separate from CMD_SHAPE so the
  // opener test can't also match the closer.
  const CMD_OPEN = /###\s*(?:lua(?:\s*[:\-_ ]\s*(?:edit|client|server))?\s*(?:###|---)|mcp_tool\s*###)/i;
  const CMD_CLOSE = /###\s*end[_\- ]?(?:lua|mcp_tool)\s*###/i;

  function codeCardRoot(el, boundary) {
    let cur = el;
    for (let i = 0; i < 8 && cur && cur.parentElement && cur.parentElement !== boundary; i++) {
      const p = cur.parentElement;
      if (p.matches && p.matches("section[aria-label='DIL content'], [data-assistant-markdown], [data-assistant-markdown-root], .markdown, [data-response-body]")) break;
      if (p.querySelector && (p.querySelector("p") || p.querySelector(".zs-chip"))) break;
      const cl = (p.className || "").toString();
      const looksLikeCard = p.tagName === "PRE" ||
        (p.querySelector && p.querySelector("[data-message-content-controls], button, svg")) ||
        /rounded|code|contain-inline|border|bg-token/i.test(cl);
      if (!looksLikeCard) break;
      cur = p;
    }
    return cur;
  }

  function findToolBlockSpot(item /*, chip */) {
    const { nodes: replies } = replyContainers(item);
    let hidAny = null;
    const hide = (el, mc) => {
      el.classList.add("zs-tool-hide");
      if (mc) mc.classList.add("zs-cmd-mask");
      hidAny = hidAny || { parent: el.parentElement, ref: el };
    };
    for (const mc of replies) {
      // 1. Fenced code blocks & CodeMirror cards carrying a command (hide outer card).
      mc.querySelectorAll('pre, .cm-editor, [class*="code-block"]').forEach((cb) => {
        if (cb.closest && (cb.closest(".zs-chip") || cb.closest(".zs-tool-hide"))) return;
        const tapped = cb.querySelectorAll
          ? [...cb.querySelectorAll(".cm-content[data-zs-cm]")].some((cm) => CMD_SHAPE.test(cm.getAttribute("data-zs-cm") || ""))
          : false;
        if (tapped || CMD_SHAPE.test(cb.textContent || "")) {
          hide(codeCardRoot(cb, mc), mc);
        }
      });
      // 2. Bare top-level blocks with an inline command (no <pre> inside).
      const kids = [...mc.children];
      kids.forEach((el) => {
        if (el.classList.contains("zs-chip") || el.querySelector(S.codeWrap)) return;
        const t = el.textContent || "";
        const t0 = t.trim().replace(/^json\s*/i, "");
        const startsAsCmd = /^\{\s*"(?:command|tool)"\s*:/.test(t0) || CMD_OPEN.test(t0);
        if ((startsAsCmd || t.length < 600) && CMD_SHAPE.test(t)) hide(el, null);
      });
      // 3. UNFENCED command block spanning MANY siblings. Seen live 2026-08: the
      // model wrote ###LUA###…###END_LUA### as plain prose instead of a fenced
      // block, so ChatGPT's markdown renderer split a 208-line payload into 68
      // sibling <p>/<pre> nodes. Only the first one carries the marker, so the
      // per-element tests above hid the opener and left the whole script on
      // screen. Hide the RANGE: from the opener to the sibling holding the
      // closer (inclusive). Un-closed (still streaming) ⇒ hide to the end, so
      // there is no flash of raw code while it types.
      let ranged = 0;
      for (let i = 0; i < kids.length; i++) {
        const el = kids[i];
        if (el.classList.contains("zs-chip")) continue;
        const t = el.textContent || "";
        if (!CMD_OPEN.test(t)) continue;
        if (CMD_CLOSE.test(t)) { hide(el, mc); ranged++; continue; } // all in one node
        for (let j = i; j < kids.length; j++) {
          const k = kids[j];
          if (k.classList.contains("zs-chip")) continue;
          hide(k, mc); ranged++;
          if (CMD_CLOSE.test(k.textContent || "")) { i = j; break; }
        }
      }
      // Anti-reflash for the ranged case. .zs-cmd-mask only re-hides recreated
      // <pre>; the <p> siblings of an unfenced block carry nothing but their
      // per-element class, which React wipes on every token. When the range
      // covers the WHOLE reply (the observed shape - the message IS the command),
      // mark the container so every child stays hidden through re-renders. If any
      // real prose sits outside the range, we do NOT: hiding it would eat the
      // model's actual answer, and a per-token flash is the lesser evil.
      if (ranged) {
        const body = kids.filter((k) => !k.classList.contains("zs-chip"));
        if (body.length && body.every((k) => k.classList.contains("zs-tool-hide"))) {
          mc.classList.add("zs-cmd-mask-all");
        }
      }
    }
    return hidAny;
  }

  return {
    id: "chatgpt",
    displayName: "ChatGPT",
    maxSendAttempts: 1,
    sendAckMs: 30000,
    minAutoSendGapMs: 1500,
    maxBusyRetries: 0,
    timings,
    thinkingSel: S.thinking,
    waitForDom: waitFor,
    // Exported for test-chatgpt.js (the Node smoke test drives it against a stub
    // DOM). The core reads replies through itemText/classifyText, not this.
    textWithout,
    // Vision OFF, like DeepSeek's text-only Expert tab. ChatGPT's free tier caps
    // image/file input separately from messages ("les fichiers, les images et
    // l'analyse sont indisponibles jusqu'à la réinitialisation de votre quota"),
    // so screen_capture would work sometimes and fail the rest of the time - the
    // worst kind of behaviour to hand a model. The core blocks the vision tools
    // outright instead (see main.js VISION_TOOLS).
    supportsVision: false,
    // No coverOffsetY: the cover is centred on coverTarget(), the scrolling text
    // band, whose rect centre already lines up with the composer's icons. (Sizing
    // it to the EDITOR needed a -paddingBottom/2 nudge, because that node carries
    // bottom padding as growth headroom - covering the band removes the need.)
    // React re-renders a turn's content subtree on every token, wiping any chip
    // placed inside it. Anchor chips at the turn-element level (the stable
    // data-message-author-role div), where they survive those re-renders.
    chipAtItemLevel: true,
    // ChatGPT's turn elements are semantic (data-message-author-role) and carry
    // a stable id, so the core's "has THIS send produced its reply turn yet?"
    // gate is trustworthy here - it keys off lastAssistantId, which survives the
    // list virtualization that would break a count-based test.
    reliableCounts: true,
    // No unstableWarning: the free-tier caps are real, but the pill it renders is
    // a permanently-visible floating element and it sat ON TOP of ChatGPT's own
    // Settings dialog (seen live). ChatGPT already says so itself, in the thread,
    // when a quota runs out - that is a better place for the message than a badge
    // that outranks the site's modals.
    init({ diag: d } = {}) {
      if (d) diag = d;
      // Version beacon: stamp the loaded build onto <html> so a reload can be
      // confirmed from the page (read document.documentElement.dataset.zsGptVer).
      try { document.documentElement.setAttribute("data-zs-gpt-ver", "2026-12-12_v1.9.5-gpt-send9"); } catch {}
    },
    // turns
    allItems, isUserItem, isAssistantItem, itemText, classifyText,
    assistantCount, userCount, lastAssistant, lastAssistantId, itemKey, readAssistant,
    streamLen, snapshot,
    // composer / state
    getEditor, editorText, chatIsEmpty, isFreshChat, composerFrame, barAnchor,
    get barOutsideComposer() {
      const ed = getEditor();
      return !!(ed && !(ed.closest && ed.closest("[class*='composer-surface']")));
    },
    // Cover the scrolling text band, and lift the core's 200px clamp past that
    // band's own ~245px ceiling so a full composer is covered edge to edge.
    coverTarget,
    coverMaxH: 280,
    setInputLock, typeAndSend, stopGeneration,
    isGenerating, isBusyNow, isHardGenerating,
    enforceComposer, ensureComposerReady,
    turnHalted, findContinueBtn, clickContinueBtn,
    scanError, isTooLongMsg, isBusyMsg,
    // actions
    attachImages, clearAttachments, openNewChat, conversationKey,
    installSendHooks, findToolBlockSpot,
    promptExtra: PROMPT_EXTRA,
    // ChatGPT summarises its own context aggressively and loses the "an
    // extension executes this" part, then refuses to call commands at all. No
    // other provider has shown this, so no other provider sets these - they
    // stay on the single bootstrap prompt.
    resendSystemEvery: 4,   // user turns between re-statements
    // Ceiling for "result + system-prompt rider". Measured against the real cap
    // (SEND_HARD_CAP) rather than our 120k perf cap: the rider is added AFTER
    // truncateForSend, so budgeting at 120k would needlessly defer the rider for
    // every result over ~109k even though ChatGPT would accept the pair fine.
    // The margin absorbs the rider growing with a long user custom prompt.
    sendCharBudget: SEND_HARD_CAP - 4000,
  };
})();
