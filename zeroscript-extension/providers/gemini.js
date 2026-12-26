const ZSProvider = (() => {
  "use strict";
  const E = t => new Promise(e => setTimeout(e, t));
  let a = () => {}, _ = !1, f = null;

  const c = {
    userItem: "user-query",
    userItemAlt: "user-query-content, [data-test-id='user-query']",
    assistantItem: "model-response",
    assistantItemAlt: "model-response-content, response-container, [data-test-id='model-response']",
    anyItem: "user-query, model-response",
    anyItemAlt: "user-query, model-response, user-query-content, model-response-content, response-container, [data-test-id='user-query'], [data-test-id='model-response']",
    reply: "message-content",
    replyFallback: "structured-content-container, model-response-content, code-block",
    thinking: "model-thoughts, thinking-overlay",
    editor: ".ql-editor[contenteditable='true']",
    editorSels: [
      ".ql-editor[contenteditable='true']",
      "rich-textarea [contenteditable='true']",
      "input-area-v2 [contenteditable='true']",
      "[role='textbox'][contenteditable='true']",
      "[contenteditable='true'][aria-label*='Gemini' i]",
      "[contenteditable='true'][aria-label*='prompt' i]",
      "[contenteditable='true'][data-placeholder]",
      "textarea[placeholder*='Gemini' i]",
      "textarea[aria-label*='Gemini' i]",
      "input-area-v2 textarea:not([aria-hidden='true'])",
      "main [contenteditable='true']",
      "main textarea:not([aria-hidden='true'])",
      ".ql-editor"
    ],
    inputArea: "input-area-v2",
    codeWrap: "code-block",
    errorSurfaces: 'mat-snack-bar-container,[role="alert"],[class*="error-message"]'
  };

  const q = {
    contextLimit: new RegExp([
      "conversation.{0,20}(too long|trop long)",
      "context.{0,20}(limit|exceeded|d\\u00e9pass\\u00e9)",
      "limite.{0,20}(de contexte|atteinte)",
      "please.{0,30}start.{0,20}new.{0,20}(chat|conversation)",
      "(token|context).{0,10}limit",
      "maximum.{0,20}context"
    ].join("|"), "i"),
    tooLong: /conversation .{0,20}(too long|getting too long|trop longue)/i,
    busy: /encountered an error|could you try again|something went wrong|an error occurred|error generating|une erreur s.est produite|j.ai rencontr[ée] une erreur|try again later|r[ée]essayer plus tard|temporarily unavailable|unable to process/i
  };

  const z = {
    GEN_IDLE_MS: 550,
    REASON_IDLE_MS: 12e3,
    WARMUP_MS: 9e4,
    REASON_NOREPLY_MS: 9e4,
    STABLE_MS: 4e3,
    RESPONSE_TIMEOUT_MS: 3e5
  };

  const J = t => {
    if (!t || !t.tagName) return !1;
    const tag = t.tagName;
    if (tag === "USER-QUERY" || tag === "USER-QUERY-CONTENT") return !0;
    return !!(t.getAttribute && t.getAttribute("data-test-id") === "user-query");
  };

  const D = t => {
    if (!t || !t.tagName) return !1;
    const tag = t.tagName;
    if (tag === "MODEL-RESPONSE" || tag === "MODEL-RESPONSE-CONTENT" || tag === "RESPONSE-CONTAINER") return !0;
    return !!(t.getAttribute && t.getAttribute("data-test-id") === "model-response");
  };

  const tt = ".cdk-visually-hidden, [class*='screen-reader']";

  function g(t, e) {
    if (!t) return "";
    const n = tt + (e ? ", " + e : "");
    let r = "";
    const o = s => {
      if (s.nodeType === 3) {
        r += s.nodeValue;
        return;
      }
      if (s.nodeType === 1 && !(s.matches && s.matches(n))) {
        if (s.shadowRoot) {
          for (const i of s.shadowRoot.childNodes) o(i);
        }
        for (const i of s.childNodes) o(i);
      }
    };
    o(t);
    return r;
  }

  function readAssistantNodes(t, extraExclude) {
    if (!t) return "";
    const exclude = extraExclude ? `${c.thinking}, ${extraExclude}` : c.thinking;
    const contents = [...t.querySelectorAll(c.reply)].filter(el => !el.closest(exclude));
    if (contents.length) {
      const joined = contents.map(el => g(el, extraExclude)).filter(Boolean).join("\n").trim();
      if (joined) return joined;
    }
    const fbExclude = exclude + ", .zs-chip, message-actions";
    const fallbacks = [...t.querySelectorAll(c.replyFallback)].filter(el => !el.closest(fbExclude));
    if (fallbacks.length) {
      const top = fallbacks.filter(el => !fallbacks.some(other => other !== el && other.contains(el)));
      const joined = top.map(el => g(el, fbExclude)).filter(Boolean).join("\n").trim();
      if (joined) return joined;
    }
    return "";
  }

  function et(t) {
    if (!t) return "";
    if (D(t)) return readAssistantNodes(t, "");
    return g(t);
  }

  function nt(t, e) {
    if (!t) return "";
    if (D(t)) return readAssistantNodes(t, e);
    return g(t, e);
  }

  function filterTopLevel(list) {
    if (list.length <= 1) return list;
    return list.filter(el => !list.some(other => other !== el && other.contains(el)));
  }

  let _shadowKnown = null, _shadowCheckedAt = 0;
  function hasOpenShadowRoots() {
    const now = Date.now();
    if (_shadowKnown !== null && now - _shadowCheckedAt < 3e3) return _shadowKnown;
    _shadowCheckedAt = now;
    try {
      const all = document.querySelectorAll("*");
      let found = !1;
      for (let i = 0; i < all.length; i++) {
        if (all[i].shadowRoot) {
          found = !0;
          break;
        }
      }
      _shadowKnown = found;
    } catch {
      _shadowKnown = !1;
    }
    return _shadowKnown;
  }

  function qa(t) {
    try {
      const direct = document.querySelectorAll(t);
      if (direct.length) return [...direct];
    } catch {}
    if (!hasOpenShadowRoots()) return [];
    const e = [];
    const n = r => {
      if (!r || !r.querySelectorAll) return;
      if (r !== document) {
        try {
          for (const o of r.querySelectorAll(t)) e.push(o);
        } catch {}
      }
      try {
        for (const o of r.querySelectorAll("*")) {
          if (o.shadowRoot) n(o.shadowRoot);
        }
      } catch {}
    };
    n(document);
    return e;
  }

  function isReadyAltAssistant(el) {
    if (!el || el.closest && el.closest("model-response")) return !1;
    if (readAssistantNodes(el, ".zs-chip").length > 0) return !0;
    return hasVisibleMessageActions(el);
  }

  const P = () => {
    const direct = document.querySelectorAll(c.anyItem);
    if (direct.length) return [...direct];
    const shadow = qa(c.anyItem);
    if (shadow.length) return filterTopLevel(shadow);
    const alt = document.querySelectorAll(c.anyItemAlt);
    if (alt.length) return filterTopLevel([...alt].filter(el => J(el) || isReadyAltAssistant(el)));
    return filterTopLevel(qa(c.anyItemAlt).filter(el => J(el) || isReadyAltAssistant(el)));
  };

  const $ = () => {
    const direct = document.querySelectorAll(c.assistantItem);
    if (direct.length) return [...direct];
    const shadow = qa(c.assistantItem);
    if (shadow.length) return filterTopLevel(shadow);
    const alt = document.querySelectorAll(c.assistantItemAlt);
    if (alt.length) return filterTopLevel([...alt].filter(isReadyAltAssistant));
    return filterTopLevel(qa(c.assistantItemAlt).filter(isReadyAltAssistant));
  };

  const L = () => $().length;

  const rt = () => {
    const direct = document.querySelectorAll(c.userItem);
    if (direct.length) return direct.length;
    const shadow = qa(c.userItem);
    if (shadow.length) return filterTopLevel(shadow).length;
    const alt = document.querySelectorAll(c.userItemAlt);
    if (alt.length) return filterTopLevel([...alt]).length;
    return filterTopLevel(qa(c.userItemAlt)).length;
  };

  function m(t, e = 0, n = 0) {
    if (!t || t.closest && t.closest("#zs-root") || t.getAttribute && t.getAttribute("aria-hidden") === "true") return !1;
    if (!t.getBoundingClientRect) return !0;
    const r = t.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0 || e && r.width < e || n && r.height < n) return !1;
    try {
      const o = getComputedStyle(t);
      if (o.display === "none" || o.visibility === "hidden") return !1;
    } catch {}
    return !0;
  }

  let _edCache = null, _edCacheAt = 0;
  let _frameCache = null, _frameCacheAt = 0;
  let _anchorCache = null, _anchorCacheAt = 0;

  const u = () => {
    if (_ && f && f.isConnected && m(f)) return f;
    const now = Date.now();
    if (_edCache && _edCache.isConnected && now - _edCacheAt < 250 && m(_edCache)) return _edCache;
    const t = document.querySelector('[data-zs-locked="1"]');
    if (t) {
      const selStr = c.editorSels.join(",");
      const e = t.matches && t.matches(selStr) ? t : t.querySelector && t.querySelector(selStr);
      if (e && m(e)) {
        _edCache = e;
        _edCacheAt = now;
        return e;
      }
    }
    for (const e of c.editorSels) {
      for (const n of qa(e)) {
        if (m(n)) {
          _edCache = n;
          _edCacheAt = now;
          return n;
        }
      }
    }
    _edCache = null;
    return null;
  };

  const w = () => {
    const t = u();
    return t ? t.tagName === "TEXTAREA" ? t.value || "" : t.textContent || "" : "";
  };

  const y = () => {
    const t = $();
    return t.length ? t[t.length - 1] : null;
  };

  const b = () => P().length === 0;
  const ot = () => b() && !!u();

  const S = () => {
    const now = Date.now();
    if (_frameCache && _frameCache.isConnected && now - _frameCacheAt < 250 && m(_frameCache)) return _frameCache;
    const t = qa(c.inputArea).find(r => m(r)) || qa(".input-area-container, .input-area, .text-input-field, rich-textarea, [class*='input-area']").find(r => m(r));
    if (t) {
      _frameCache = t;
      _frameCacheAt = now;
      return t;
    }
    const e = u();
    const res = e
      ? e.closest(c.inputArea) || e.closest(".input-area-container") || e.closest(".input-area") || e.closest(".text-input-field") || e.closest("rich-textarea") || e.closest("[class*='input-area']") || e.closest("form, [class*='composer'], [class*='prompt'], [class*='input']") || e.parentElement
      : null;
    _frameCache = res || null;
    _frameCacheAt = now;
    return res;
  };

  function O(t) {
    if (!t || t.closest && t.closest("#zs-root")) return !1;
    if (!t.getBoundingClientRect) return !0;
    const e = t.getBoundingClientRect();
    const n = Math.min((window.innerWidth || 1280) - 16, 1100);
    return e.width >= 200 && e.width <= n && e.height >= 36 && e.height <= 440 && e.top >= 4 && e.bottom <= (window.innerHeight || 900) + 80;
  }

  function B() {
    const now = Date.now();
    if (_anchorCache && _anchorCache.isConnected && now - _anchorCacheAt < 250 && m(_anchorCache) && O(_anchorCache)) return _anchorCache;
    const t = u();
    if (!t) {
      _anchorCache = null;
      return null;
    }
    const lazySels = [".input-area-container", c.inputArea, ".input-area", ".text-input-field", "rich-textarea", "[class*='input-area']"];
    for (const sel of lazySels) {
      const o = t.closest && t.closest(sel);
      if (o && m(o) && O(o)) {
        _anchorCache = o;
        _anchorCacheAt = now;
        return o;
      }
    }
    const frame = S();
    if (frame && m(frame) && O(frame)) {
      _anchorCache = frame;
      _anchorCacheAt = now;
      return frame;
    }
    let n = t.parentElement;
    for (let o = 0; o < 8 && n && n !== document.body && n.tagName !== "MAIN" && !(n.closest && n.closest("#zs-root")); o++) {
      if (([...n.classList || []].some(i => i.startsWith("rounded") || i.includes("input-area") || i.includes("composer") || i.includes("prompt") || i.includes("pill")) || n.tagName === "FORM") && O(n)) {
        _anchorCache = n;
        _anchorCacheAt = now;
        return n;
      }
      n = n.parentElement;
    }
    const r = t.closest && t.closest("form, [class*='input'], [class*='composer'], [class*='prompt']") || frame;
    const res = r && O(r) ? r : null;
    _anchorCache = res;
    _anchorCacheAt = now;
    return res;
  }

  function G(t) {
    _ = t;
    const e = u();
    if (t) {
      if (!e) return;
      f = e;
      if (e.tagName === "TEXTAREA") {
        e.setAttribute("readonly", "");
      } else {
        e.dataset.zsPrevCe || (e.dataset.zsPrevCe = e.getAttribute("contenteditable") || "true");
        e.setAttribute("contenteditable", "false");
      }
      (e.closest("rich-textarea") || e).setAttribute("data-zs-locked", "1");
      return;
    }
    const n = [];
    e && n.push(e);
    f && f !== e && f.isConnected && n.push(f);
    f = null;
    for (const r of n) {
      if (r.tagName === "TEXTAREA") {
        r.removeAttribute("readonly");
      } else {
        r.setAttribute("contenteditable", r.dataset.zsPrevCe || "true");
        delete r.dataset.zsPrevCe;
      }
      (r.closest("rich-textarea") || r).removeAttribute("data-zs-locked");
      r.removeAttribute("data-zs-locked");
    }
  }

  const k = t => {
    const e = t && t.querySelector && t.querySelector("mat-icon");
    return e ? (e.getAttribute("fonticon") || e.getAttribute("data-mat-icon-name") || (e.textContent || "").trim()).toLowerCase() : "";
  };

  const M = t => !t || !!t.disabled || t.getAttribute("aria-disabled") === "true";
  const it = new Set(["stop", "stop_circle", "square"]);
  const U = new Set(["arrow_upward", "send", "send_spark", "north"]);
  const H = /\b(?:add|plus|mic|microphone|voice|audio|record|dictat|upload|attach|file|image|photo|menu|model|mode|tool|tools|canvas|deep\s*research|close|dismiss|expand|collapse|more)\b/i;

  function C(t) {
    if (!t || M(t)) return !1;
    const e = k(t);
    if (it.has(e)) return !0;
    const n = t.getAttribute && t.getAttribute("aria-label") || "";
    const r = (t.className || "").toString();
    return /^(?:stop|arr[êe]t|interrompre|cancel)\b/i.test(n.trim()) ? !0 : /\bstop\b/i.test(r) && !U.has(e);
  }

  function W(t) {
    if (!t || C(t) || M(t)) return !1;
    const e = k(t);
    if (U.has(e)) return !0;
    const n = (t.className || "").toString();
    if (/\bsend-button\b|\bsubmit\b/i.test(n)) return !0;
    const r = t.getAttribute && t.getAttribute("aria-label") || "";
    return /\b(?:send|submit|envoyer|enviar|senden|发送|送信)\b/i.test(r) && !H.test(r);
  }

  function j() {
    const t = S() || B() || qa(c.inputArea)[0];
    if (!t) return [];
    const direct = [...t.querySelectorAll("button")].filter(e => m(e));
    if (direct.length) return direct;
    return qa("button").filter(e => t.contains(e) && m(e));
  }

  function p() {
    const t = j();
    const e = t.find(o => W(o));
    if (e) return e;
    let n = null, r = -1 / 0;
    for (const o of t) {
      if (C(o) || M(o)) continue;
      const s = `${o.getAttribute("aria-label") || ""} ${o.textContent || ""} ${k(o)}`.trim();
      if (H.test(s) || !o.querySelector("mat-icon, svg")) continue;
      const i = o.getBoundingClientRect ? o.getBoundingClientRect() : null;
      const l = i ? i.right : 0;
      l >= r && (r = l, n = o);
    }
    return n;
  }

  const T = () => j().find(t => C(t)) || null;

  function X(t) {
    if (!t) return "";
    const e = t.querySelector(c.thinking);
    const th = e && e.textContent || "";
    const rp = readAssistantNodes(t, ".zs-chip");
    return th && rp ? th + "\n" + rp : th || rp;
  }

  const st = t => X(t === void 0 ? y() : t).length;
  let A = -1, N = 0, V = null;

  function ct() {
    const t = y();
    const e = X(t).length;
    const n = Date.now();
    if (t !== V || e < A - 400) {
      V = t;
      A = e;
      N = n;
      return;
    }
    if (e > A) {
      A = e;
      N = n;
    }
  }

  const at = t => A > 1 && Date.now() - N < t;
  const ut = 4500;
  let x = 0;

  function hasVisibleMessageActions(item) {
    if (!item || !item.querySelectorAll) return !1;
    const btns = item.querySelectorAll("message-actions button");
    for (let i = 0; i < btns.length; i++) {
      if (m(btns[i])) return !0;
    }
    return !1;
  }

  function R() {
    ct();
    const t = !!T();
    const e = Date.now();
    const latest = y();
    if (t) {
      x || (x = e);
      const hasReply = !!(latest && readAssistantNodes(latest, ".zs-chip").trim().length);
      if (!hasReply) return e - x < 12e4;
      if (hasVisibleMessageActions(latest) && e - N >= 1500) return !1;
      return e - N < 15000 || e - x < 2000;
    }
    x = 0;
    if (latest && hasVisibleMessageActions(latest) && e - N >= 350) return !1;
    return at(z.GEN_IDLE_MS);
  }

  const lt = R, dt = R, ft = R;

  function pt() {
    const t = T();
    if (t && !R()) {
      a("send.unwedge", {});
      try { t.click(); } catch {}
      return !0;
    }
    return !1;
  }

  async function mt(t = 4e3) {
    const e = Date.now();
    for (; Date.now() - e < t;) {
      if (p() || pt() && await h(() => !!p(), 1500)) return !0;
      await E(200);
    }
    return !!p();
  }

  const ht = () => !1, gt = () => null, yt = () => !1;
  const bt = new Set(["refresh", "redo", "replay", "autorenew"]);
  const St = /\b(?:redo|try again|regenerate|retry|r[ée]essayer|r[ée]g[ée]n[ée]rer)\b/i;

  function Et(t) {
    const e = t || y();
    if (!e) return null;
    const n = [e, e.closest && e.closest(".conversation-container")].filter(Boolean);
    for (const r of n) {
      if (r.querySelectorAll) {
        for (const o of r.querySelectorAll("button")) {
          if (!m(o) || o.closest("#zs-root") || M(o)) continue;
          const s = k(o);
          const i = `${o.getAttribute("aria-label") || ""} ${o.getAttribute("mattooltip") || ""} ${o.textContent || ""}`.trim();
          if (bt.has(s) || St.test(i)) return o;
        }
      }
    }
    return null;
  }

  async function wt(t) {
    const e = Et(t);
    if (!e) return !1;
    try { e.click(); } catch { return !1; }
    await E(160);
    for (const n of document.querySelectorAll('.cdk-overlay-container [role="menuitem"], .cdk-overlay-container button')) {
      if (!m(n) || n.closest("#zs-root")) continue;
      const r = `${n.getAttribute("aria-label") || ""} ${n.textContent || ""}`.trim();
      if (/try again|redo|r[ée]essayer/i.test(r)) {
        try { n.click(); } catch {}
        break;
      }
    }
    a("gemini.retryClicked", {});
    return !0;
  }

  function At(t) {
    return /encountered an error|try again|something went wrong|unavailable/i.test(t || "")
      ? "Gemini's server hiccuped mid-request. ZeroScript can auto-retry, or click the Redo (\u21BB) icon under Gemini's reply / switch model (e.g. Flash vs Pro)."
      : "";
  }

  function vt() {
    try {
      const t = y();
      if (!t) return { th: 0, rp: 0 };
      const e = t.querySelector(c.thinking);
      const rp = readAssistantNodes(t, ".zs-chip");
      return { th: e ? (e.textContent || "").trim().length : 0, rp: rp.length };
    } catch {
      return {};
    }
  }

  function kt() {
    const t = y();
    if (!t) return { present: !1, reply: "", thinking: "", item: null };
    const e = t.querySelector(c.thinking);
    return {
      present: !0,
      reply: readAssistantNodes(t, ".zs-chip").trim(),
      thinking: e ? (e.textContent || "").trim() : "",
      item: t
    };
  }

  async function h(t, e) {
    const n = Date.now();
    for (; Date.now() - n < e;) {
      if (t()) return !0;
      await E(100);
    }
    return !1;
  }

  const I = 12e4, v = 1200;

  function Ct(t) {
    if (!t) return t;
    const e = String(t).split("\n");
    if (t.length <= I && e.length <= v) return t;
    const n = s => `\n\n[\u2026ZeroScript: result truncated (${s}) so it can be pasted into Gemini's composer without freezing the page. Do NOT re-run the command; work with the head and tail shown here\u2026]\n\n`;
    let r, o;
    if (e.length > v) {
      const s = Math.floor(v * .85), i = v - s;
      o = `${e.length - v} of ${e.length} lines omitted`;
      r = e.slice(0, s).join("\n") + n(o) + e.slice(e.length - i).join("\n");
    } else {
      r = t;
    }
    if (r.length > I) {
      const s = I - 300, i = Math.floor(s * .85);
      o = `${r.length - s} of ${r.length} characters omitted`;
      r = r.slice(0, i) + n(o) + r.slice(r.length - (s - i));
    }
    a("send.truncated", { from: t.length, to: r.length, lines: e.length });
    return r;
  }

  const Z = (t, e) => String(t || "").replace(/\s+/g, "") === String(e || "").replace(/\s+/g, "");

  function Tt(t, e) {
    const n = window.HTMLTextAreaElement && window.HTMLTextAreaElement.prototype;
    const r = n && Object.getOwnPropertyDescriptor(n, "value");
    r && r.set ? r.set.call(t, e) : t.value = e;
    try { t.dispatchEvent(new InputEvent("input", { bubbles: !0, inputType: "insertText" })); }
    catch { t.dispatchEvent(new Event("input", { bubbles: !0 })); }
    t.dispatchEvent(new Event("change", { bubbles: !0 }));
  }

  const F = 30;

  async function K(t, e) {
    const str = String(e);
    t.focus();
    if (document.activeElement !== t) {
      await E(20);
      t.focus();
    }
    if (t.tagName === "TEXTAREA") {
      Tt(t, str);
      return;
    }
    const sel = window.getSelection();
    const rng = document.createRange();
    rng.selectNodeContents(t);
    sel.removeAllRanges();
    sel.addRange(rng);
    if ((t.textContent || "").length > 0) {
      try { document.execCommand("delete"); } catch {}
    }
    const targetMin = Math.min(20, str.trim().length);
    const s = Date.now();
    // Fast single-shot paste (avoids hundreds of synchronous Quill/Angular layout cycles).
    if (str.trim() !== "") {
      try {
        const dt = new DataTransfer();
        dt.setData("text/plain", str);
        t.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: !0, cancelable: !0 }));
        await E(60);
      } catch {}
    }
    if ((t.textContent || "").trim().length >= targetMin) {
      try { t.dispatchEvent(new InputEvent("input", { bubbles: !0, inputType: "insertFromPaste" })); }
      catch { t.dispatchEvent(new Event("input", { bubbles: !0 })); }
      a("send.insertDone", { via: "paste", chars: str.length, ms: Date.now() - s });
      return;
    }
    // Fallback: chunked execCommand insertText yielding every 30 lines.
    rng.selectNodeContents(t);
    sel.removeAllRanges();
    sel.addRange(rng);
    if ((t.textContent || "").length > 0) {
      try { document.execCommand("delete"); } catch {}
    }
    const o = str.split("\n");
    for (let i = 0; i < o.length; i++) {
      o[i] && document.execCommand("insertText", !1, o[i]);
      i < o.length - 1 && document.execCommand("insertLineBreak");
      i && i % F === 0 && await E(0);
    }
    try { t.dispatchEvent(new InputEvent("input", { bubbles: !0, inputType: "insertText" })); }
    catch { t.dispatchEvent(new Event("input", { bubbles: !0 })); }
    if ((t.textContent || "").trim() === "" && str.trim() !== "") {
      t.textContent = str;
      try { t.dispatchEvent(new InputEvent("input", { bubbles: !0, inputType: "insertText" })); }
      catch { t.dispatchEvent(new Event("input", { bubbles: !0 })); }
    }
    o.length > F && a("send.insertDone", { via: "execCommand", lines: o.length, ms: Date.now() - s });
  }

  async function Nt(t, e) {
    const n = u();
    if (!n) throw new Error("Gemini input box not found");
    t = Ct(t);
    const r = _;
    if (r) {
      n.tagName === "TEXTAREA" ? n.removeAttribute("readonly") : n.setAttribute("contenteditable", n.dataset.zsPrevCe || "true");
    }
    const o = () => w().trim() === "" || !!T();
    try {
      Z(w(), t) || await K(n, t);
      const s = () => {
        const d = S() || document.querySelector(c.inputArea);
        return !!(d && d.querySelector("[class*='preview'], [class*='thumbnail']"));
      };
      if (e && e.length && !s()) {
        a("attach.beforeCall", { count: e.length });
        try {
          const d = await Y(e);
          a("attach.afterCall", { ok: d });
        } catch (d) {
          a("attach.threw", { msg: String(d && d.message || d) });
        }
      }
      p() || await mt();
      await h(() => !!p(), 3e3);
      if (!p() && !Z(w(), t)) {
        a("send.retype", {});
        await K(n, t);
        await h(() => !!p(), 2e3);
      }
      const i = p();
      a("send.click", { found: !!i, pending: s() });
      if (i) {
        try { i.focus(); } catch {}
        i.click();
        if (await h(o, 450)) return;
        const d = p();
        if (d) {
          for (const Gt of ["pointerdown", "mousedown", "mouseup", "click"]) {
            d.dispatchEvent(new MouseEvent(Gt, { bubbles: !0, cancelable: !0, view: window }));
          }
          if (await h(o, 300)) return;
        }
      }
      n.focus();
      const l = { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: !0, cancelable: !0 };
      n.dispatchEvent(new KeyboardEvent("keydown", l));
      n.dispatchEvent(new KeyboardEvent("keyup", l));
    } finally {
      r && G(!0);
    }
  }

  function xt() {
    const t = T();
    if (t) try { t.click(); } catch {}
  }

  function Rt() { return { ready: !0 }; }
  async function It(t) {
    a("mode_ready", { reason: t, provider: "gemini" });
    return { ready: !!u() };
  }

  function _t() {
    try {
      for (const t of document.querySelectorAll(c.errorSurfaces)) {
        if (!m(t) || t.closest(c.anyItem)) continue;
        const e = (t.innerText || "").trim();
        if (e.length > 8 && e.length < 600 && q.contextLimit.test(e)) return e.slice(0, 240);
      }
    } catch {}
    return u() ? null : "The input box disappeared (session ended?).";
  }

  const qt = t => q.tooLong.test(t);
  const Dt = t => q.busy.test(t);

  function Lt(t, e) {
    const n = t.mimeType || "image/jpeg";
    const r = atob(t.data);
    const o = new Uint8Array(r.length);
    for (let i = 0; i < r.length; i++) o[i] = r.charCodeAt(i);
    const s = n.includes("png") ? "png" : "jpg";
    return new File([o], `zeroscript_${Date.now()}_${e}.${s}`, { type: n });
  }

  async function Y(t) {
    const e = u();
    if (!e) return a("attach.noEditor"), !1;
    if (!t || !t.length) return !1;
    const n = new DataTransfer();
    t.forEach((l, d) => {
      try { n.items.add(Lt(l, d)); } catch {}
    });
    if (!n.items.length) return a("attach.noDtItems"), !1;
    a("attach.dispatchPaste", { items: n.items.length });
    e.focus();
    e.dispatchEvent(new ClipboardEvent("paste", { clipboardData: n, bubbles: !0, cancelable: !0 }));
    const r = await h(() => {
      const l = document.querySelector(c.inputArea);
      return !!(l && l.querySelector("img, [class*='preview'], [class*='thumbnail']"));
    }, 15e3);
    a("attach.previewOk", { previewOk: r });
    if (!r) return !1;
    const o = 'mat-spinner, mat-progress-spinner, progress, [role="progressbar"]';
    const s = () => {
      const l = document.querySelector(c.inputArea);
      return !!(l && l.querySelector(o));
    };
    await h(s, 1500);
    const i = await h(() => !s(), 2e4);
    a("attach.spinnerCleared", { spinnerCleared: i });
    return !0;
  }

  function Ot() {
    try {
      const t = document.querySelector(c.inputArea);
      if (!t) return;
      t.querySelectorAll("[aria-label*='upprimer'], [aria-label*='emove'], [class*='delete'], [class*='remove']").forEach(e => {
        try { e.click(); } catch {}
      });
    } catch {}
  }

  async function Bt() {
    for (const t of ['a[href="/app"]', 'button[aria-label*="New chat" i]', 'a[aria-label*="New chat" i]', 'button[aria-label*="Nouvelle discussion" i]']) {
      for (const e of document.querySelectorAll(t)) {
        if (m(e)) {
          try { e.click(); } catch {}
          await h(() => b() && !!u(), 5e3);
          return !0;
        }
      }
    }
    location.assign("https://gemini.google.com/app");
    return !0;
  }

  const Mt = () => b() || /^\/(?:u\/\d+\/)?app\/?$/.test(location.pathname) ? "" : location.pathname;
  const zt = `- Please output plain formatted text blocks only (no built-in code execution or Canvas).
- You do not execute anything locally or access local files \u2014 just format the JSON or ###LUA### block as plain text so my local companion app can parse it and paste the output back in the next message.`;

  function Pt(t) {
    document.addEventListener("keydown", e => {
      if (!e.isTrusted || e.key !== "Enter" || e.shiftKey || e.isComposing) return;
      const n = u();
      if (!(!n || !n.contains(e.target)) && w().trim() !== "" && !t.isBlocked()) {
        if (!t.isStarted()) {
          if (!b()) return;
          t.onBlockedAttempt();
          return;
        }
        t.onUserMessage(L());
      }
    }, !0);
    document.addEventListener("click", e => {
      if (!e.isTrusted || !u()) return;
      const n = e.target && e.target.closest && e.target.closest(`${c.inputArea} button, button`);
      if (!n) return;
      const r = S() || B();
      if (!(r && !r.contains(n))) {
        if (C(n)) {
          t.onNativeStop();
          return;
        }
        if (!(!W(n) && n !== p()) && !t.isBlocked()) {
          if (!t.isStarted()) {
            if (!b()) return;
            t.onBlockedAttempt();
            return;
          }
          t.onUserMessage(L());
        }
      }
    }, !0);
  }

  const Q = /"(?:command|tool)"\s*:\s*"|###\s*lua|###mcp_tool###/i;

  function $t(t) {
    const e = [...t.querySelectorAll(c.reply)].filter(r => !r.closest(c.thinking));
    let n = null;
    for (const r of e) {
      r.querySelectorAll(c.codeWrap).forEach(o => {
        if (o.closest(".zs-chip")) return;
        if (Q.test(o.textContent || "")) {
          o.classList.add("zs-tool-hide");
          r.classList.add("zs-cmd-mask");
          t.classList.add("zs-cmd-mask");
          n = n || { parent: o.parentElement, ref: o };
        }
      });
      [...r.children].forEach(o => {
        if (o.classList.contains("zs-chip") || o.querySelector(c.codeWrap)) return;
        const s = o.textContent || "";
        if (s.length < 600 && Q.test(s)) {
          o.classList.add("zs-tool-hide");
          n = n || { parent: o.parentElement, ref: o };
        }
      });
    }
    if (!n) {
      t.querySelectorAll("code-block, pre").forEach(o => {
        if (o.closest(".zs-chip") || o.closest(c.thinking)) return;
        if (Q.test(o.textContent || "")) {
          o.classList.add("zs-tool-hide");
          t.classList.add("zs-cmd-mask");
          n = n || { parent: o.parentElement, ref: o };
        }
      });
    }
    return n;
  }

  return {
    id: "gemini",
    displayName: "Gemini",
    supportsVision: !0,
    timings: z,
    thinkingSel: c.thinking,
    barOutsideComposer: !0,
    chipAtItemLevel: !0,
    coverPad: 8,
    coverOffsetY: -6,
    reliableCounts: !0,
    unstableWarning: "Gemini can drift back into plain-text replies in very long sessions. ZeroScript auto-refreshes its instructions and auto-recovers if it forgets, or you can start a new session anytime.",
    init({ diag: t } = {}) {
      t && (a = t);
      try { document.documentElement.setAttribute("data-zs-gem-ver", "2026-12-26_v2.3.1"); } catch {}
    },
    allItems: P,
    isUserItem: J,
    isAssistantItem: D,
    itemText: et,
    classifyText: nt,
    assistantCount: L,
    userCount: rt,
    lastAssistant: y,
    readAssistant: kt,
    streamLen: st,
    snapshot: vt,
    getEditor: u,
    editorText: w,
    chatIsEmpty: b,
    isFreshChat: ot,
    composerFrame: S,
    barAnchor: B,
    setInputLock: G,
    typeAndSend: Nt,
    stopGeneration: xt,
    isGenerating: lt,
    isBusyNow: dt,
    isHardGenerating: ft,
    enforceComposer: Rt,
    ensureComposerReady: It,
    turnHalted: ht,
    findContinueBtn: gt,
    clickContinueBtn: yt,
    clickRetryBtn: wt,
    bootErrorHint: At,
    scanError: _t,
    isTooLongMsg: qt,
    isBusyMsg: Dt,
    attachImages: Y,
    clearAttachments: Ot,
    openNewChat: Bt,
    conversationKey: Mt,
    installSendHooks: Pt,
    findToolBlockSpot: $t,
    promptExtra: zt,
    resendSystemEvery: 8,
    resendSystemEveryResults: 14,
    sendDelayMs: 250,
    sendCharBudget: I - 4e3
  };
})();
