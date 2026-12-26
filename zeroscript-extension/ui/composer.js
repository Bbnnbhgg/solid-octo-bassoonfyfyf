/* SPDX-License-Identifier: GPL-3.0-or-later */
(() => {
  'use strict';
  const __zsSetHTML = globalThis.__zsSetHTML || (function () {
    let policy = null;
    const SVG_NS = 'http://www.w3.org/2000/svg';
    const VOID_TAGS = new Set(['area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr']);
    const NAMED = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: '\u00a0', rarr: '\u2192', larr: '\u2190', hellip: '\u2026', middot: '\u00b7', copy: '\u00a9', times: '\u00d7' };
    function decodeEntities(s) {
      return String(s).replace(/&(#x[0-9a-fA-F]+|#[0-9]+|[a-zA-Z]+);/g, (m, code) => {
        if (code[0] === '#') {
          const n = code[1] === 'x' || code[1] === 'X' ? parseInt(code.slice(2), 16) : parseInt(code.slice(1), 10);
          return Number.isFinite(n) ? String.fromCodePoint(n) : m;
        }
        return Object.prototype.hasOwnProperty.call(NAMED, code) ? NAMED[code] : m;
      });
    }
    function setSafeDOM(el, html) {
      if (!el) return;
      el.textContent = '';
      const str = String(html == null ? '' : html);
      const stack = [{ node: el, svg: el.namespaceURI === SVG_NS }];
      const tagRe = /<!--[\s\S]*?-->|<\/?([a-zA-Z][a-zA-Z0-9:-]*)((?:\s+[^\s=/>]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?)*)\s*(\/?)>/g;
      let last = 0, match;
      while ((match = tagRe.exec(str))) {
        if (match.index > last) {
          stack[stack.length - 1].node.appendChild(document.createTextNode(decodeEntities(str.slice(last, match.index))));
        }
        last = tagRe.lastIndex;
        const full = match[0];
        if (full.startsWith('<!--')) continue;
        const isClose = full[1] === '/';
        const rawTag = match[1];
        const tag = rawTag.toLowerCase();
        if (isClose) {
          for (let i = stack.length - 1; i > 0; i--) {
            if (stack[i].node.localName === tag) { stack.length = i; break; }
          }
          continue;
        }
        const parent = stack[stack.length - 1];
        const inSvg = parent.svg || tag === 'svg';
        const node = inSvg ? document.createElementNS(SVG_NS, tag === 'svg' ? 'svg' : rawTag) : document.createElement(tag);
        const attrStr = match[2] || '';
        const attrRe = /([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/g;
        let am;
        while ((am = attrRe.exec(attrStr))) {
          const k = am[1];
          const v = am[2] !== undefined ? am[2] : am[3] !== undefined ? am[3] : am[4] !== undefined ? am[4] : '';
          try { node.setAttribute(k, decodeEntities(v)); } catch {}
        }
        parent.node.appendChild(node);
        const selfClose = !!match[3] || (!inSvg && VOID_TAGS.has(tag));
        if (!selfClose) stack.push({ node, svg: inSvg });
      }
      if (last < str.length) {
        stack[stack.length - 1].node.appendChild(document.createTextNode(decodeEntities(str.slice(last))));
      }
    }
    const fn = function (el, html) {
      if (!el) return;
      const str = String(html == null ? '' : html);
      if (globalThis.trustedTypes && typeof globalThis.trustedTypes.createPolicy === 'function') {
        try {
          if (!policy) policy = globalThis.trustedTypes.createPolicy('zeroscript', { createHTML: s => s });
          if (policy) { el.innerHTML = policy.createHTML(str); return; }
        } catch {}
        setSafeDOM(el, str);
        return;
      }
      try { el.innerHTML = str; return; } catch {}
      setSafeDOM(el, str);
    };
    globalThis.__zsSetHTML = fn;
    return fn;
  })();
  const SOUND_KEY = 'zs-ext-sound-off';
  const MIN_KEY = 'zs-ext-bar-min';
  let _ctx = null;

  function playBarTick(kind = 'tap', force = false) {
    try {
      if (!force && localStorage.getItem(SOUND_KEY) === '1') return;
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      if (!_ctx) _ctx = new AC();
      if (_ctx.state === 'suspended') _ctx.resume().catch(() => {});
      const now = _ctx.currentTime;
      const osc = _ctx.createOscillator();
      const g = _ctx.createGain();
      osc.type = kind === 'toggle' ? 'triangle' : 'sine';
      osc.frequency.setValueAtTime(kind === 'toggle' ? 540 : 660, now);
      osc.frequency.exponentialRampToValueAtTime(kind === 'toggle' ? 780 : 840, now + 0.022);
      g.gain.setValueAtTime(0.0001, now);
      g.gain.exponentialRampToValueAtTime(0.014, now + 0.003);
      g.gain.exponentialRampToValueAtTime(0.0001, now + 0.024);
      osc.connect(g);
      g.connect(_ctx.destination);
      osc.start(now);
      osc.stop(now + 0.028);
    } catch {}
  }

  function soundSvg(muted) {
    return muted
      ? '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="22" y1="9" x2="16" y2="15"/><line x1="16" y1="9" x2="22" y2="15"/></svg>'
      : '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>';
  }

  const esc = (s) =>
    String(s || '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] || c));


  // Search mounted conversation turns on demand. Persistent history is
  // separate: only confirmed agent sends are eligible, after opt-in. Never use
  // the provider's localStorage or put private history in the page's DOM.
  const HISTORY_KEY = 'zsAgentPromptsV1';
  const LIMIT = 50;
  const storage = () => globalThis.chrome?.extension?.inIncognitoContext ? null : globalThis.chrome?.storage?.local;
  const normalize = text => text.replace(/\s+/g, ' ').trim();
  function ordinaryPrompt(text) {
    return typeof text === 'string' && text.trim() &&
      !text.includes(ZS.SYS_MARKER) && !text.includes(ZS.RESEND_MARKER) &&
      !ZSParse.isInjectedFeedback(text) && !ZSParse.hasCommandShape(text) &&
      !/^(?:\(System note\b|You replied with plain text instead of printing the startup block|The previous response failed with a temporary site error|CONTEXT: ZeroScript Roblox|I am working on a Roblox Studio project with a local companion app|Understood that you do not have direct local access)/i.test(text.trim());
  }
  function userTurn(item) {
    if (!ZSProvider.isUserItem(item) || item.matches('.zs-hidden,[data-zsig],[data-zphase],[data-zs]') ||
        item.querySelector('.zs-chip')) return '';
    const text = ZSProvider.classifyText(item, '.zs-chip').trim();
    return ordinaryPrompt(text) ? text : '';
  }
  function chatPrompts() {
    const list = [];
    try {
      const turns = ZSProvider.allItems();
      for (let i = turns.length - 1; i >= 0 && list.length < 200; i--) {
        const text = userTurn(turns[i]);
        if (text) list.push(text);
      }
    } catch {} // A provider can replace its conversation while switching chats.
    return list;
  }
  function cleanHistory(data) {
    const saved = Array.isArray(data?.saved) ? data.saved.slice(0, LIMIT).filter(t => ordinaryPrompt(t) && t.length <= 8000) : [];
    return { enabled: data?.enabled === true, saved, revision: data?.revision || 0 };
  }
  async function historyData() {
    const data = await storage().get(HISTORY_KEY);
    return cleanHistory(data[HISTORY_KEY]);
  }
  async function rememberPrompt(text) {
    try {
      if (!storage() || !ordinaryPrompt(text) || text.length > 8000 ||
          /(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|\bBearer\s+\S{12,}|\b(?:password|api[_-]?key|access[_-]?token)\s*[:=]\s*\S+)/i.test(text)) return;
      const previous = ZSProvider.allItems().findLast(row => ZSProvider.isUserItem(row));
      const initial = await historyData();
      if (!initial.enabled) return;
      // Send hooks run before the site accepts a turn. Do not archive a
      // failed submission, pending draft, or a model-generated follow-up.
      for (const wait of [350, 900, 2300]) {
        await new Promise(resolve => setTimeout(resolve, wait));
        const recent = ZSProvider.allItems().slice(-8);
        if (!recent.some(row => row !== previous && normalize(userTurn(row)) === normalize(text))) continue;
        const current = await historyData();
        if (!current.enabled || current.revision !== initial.revision) return;
        current.saved = [text, ...current.saved.filter(value => value !== text)].slice(0, LIMIT);
        await storage().set({ [HISTORY_KEY]: current });
        return;
      }
    } catch {} // History is optional; it must never affect a send.
  }

  function promptFinder(bar, button) {
    let dismiss = null;
    button.addEventListener('click', (event) => {
      event.preventDefault();
      event.stopPropagation();
      if (!event.isTrusted) return;
      if (dismiss) { dismiss(true); return; }
      const host = document.createElement('div');
      host.id = 'zs-find-panel';
      host.setAttribute('role', 'dialog');
      host.setAttribute('aria-label', 'Find a prompt');
      const shadow = host.attachShadow({mode: 'closed'});
      const style = new CSSStyleSheet();
      style.replaceSync(`
        * { box-sizing:border-box; }
        [hidden] { display:none !important; }
        button, input { font:inherit; color:inherit; margin:0; }
        button { padding:5px 7px; background:none; border:0; border-radius:6px; cursor:pointer; }
        button:hover { background:var(--zs-pill-hover); }
        :focus-visible { outline:2px solid var(--zs-accent); outline-offset:-2px; }
        header, footer, label, #summary { display:flex; align-items:center; gap:8px; }
        header, footer { justify-content:space-between; }
        header { font-size:14px; font-weight:700; margin-bottom:8px; }
        #close { font-size:18px; line-height:1; }
        #filter { padding:10px; width:100%; min-width:0; color:var(--zs-text); background:var(--zs-surface);
          border:1px solid var(--zs-line); border-radius:9px; user-select:text; }
        #summary, footer, p { color:var(--zs-muted); font-size:11px; }
        #summary { padding:10px 3px 6px; }
        #list { max-height:min(32vh, 260px); overflow:auto; overscroll-behavior:contain; }
        #list button { width:100%; display:flex; align-items:center; padding:9px 8px; gap:10px;
          font-size:12px; text-align:start; border-bottom:1px solid var(--zs-line); }
        #list span { flex:1; overflow-wrap:anywhere; overflow:hidden; display:-webkit-box;
          -webkit-line-clamp:2; -webkit-box-orient:vertical; }
        #list b { color:var(--zs-accent); font-size:11px; font-weight:600; }
        footer { margin-top:9px; padding-top:9px; border-top:1px solid var(--zs-line); flex-wrap:wrap; }
        input[type=checkbox] { accent-color:var(--zs-glow); }
        label { cursor:pointer; }
        #clear { color:var(--zs-red); }
        p { margin:4px 0 0; }
        textarea { width:100%; min-height:72px; font:inherit; color:inherit; background:var(--zs-surface); }
      `);
      shadow.adoptedStyleSheets = [style];
      __zsSetHTML(shadow, `
        <header>Find a prompt<button type="button" id="close" aria-label="Close">×</button></header>
        <input type="search" id="filter" placeholder="Search your prompts" aria-label="Search your prompts" spellcheck="false" autocomplete="off" />
        <div id="summary" role="status" aria-live="polite"></div>
        <textarea hidden readonly aria-label="Copy this prompt"></textarea>
        <div id="list"></div>
        <footer hidden>
          <label><input id="save" type="checkbox" /> Remember agent prompts</label>
          <button type="button" id="clear" hidden>Clear saved</button>
        </footer>
        <p></p>`);
      const find = selector => shadow.querySelector(selector);
      const search = find('#filter'), list = find('#list'), summary = find('#summary');
      const save = find('#save'), clear = find('#clear'), note = find('p'), manual = find('textarea');
      let history = cleanHistory(), confirming = false;
      const chat = chatPrompts();
      function render() {
        const term = normalize(search.value).toLocaleLowerCase();
        const combined = [...new Set([...chat, ...history.saved])];
        const matches = combined.filter(text => normalize(text).toLocaleLowerCase().includes(term));
        summary.textContent = !matches.length ? (term ? 'No matching prompts.' : 'No prompts yet. Send a message to get started.')
          : matches.length + (matches.length === 1 ? ' prompt' : ' prompts') + (history.saved.length ? ' · This chat and saved' : ' · This chat');
        save.checked = history.enabled;
        clear.hidden = !history.saved.length;
        clear.textContent = confirming ? 'Clear all saved?' : 'Clear saved';
        manual.hidden = true;
        manual.value = '';
        list.replaceChildren();
        for (const text of matches) {
          const row = document.createElement('button');
          row.type = 'button';
          const caption = document.createElement('span'), copy = document.createElement('b');
          caption.dir = 'auto';
          caption.textContent = text;
          copy.textContent = 'Copy';
          row.append(caption, copy);
          row.addEventListener('click', async (e) => {
            if (!e.isTrusted) return;
            try {
              await navigator.clipboard.writeText(text);
              summary.textContent = 'Prompt copied. Paste it where you want.';
            } catch {
              manual.hidden = false;
              manual.value = text;
              manual.select();
              summary.textContent = 'Select Copy or press Ctrl+C.';
            }
          });
          list.append(row);
        }
        list.scrollTop = 0;
      }
      const lifetime = new AbortController();
      const opts = { capture: true, signal: lifetime.signal };
      const popup = !!host.showPopover;
      if (popup) host.setAttribute('popover', 'manual');
      bar.appendChild(host);
      if (popup) host.showPopover();
      button.setAttribute('aria-expanded', 'true');
      function position() {
        const rect = button.getBoundingClientRect();
        if (!button.getClientRects().length) { dismiss?.(); return; }
        const h = window.innerHeight, w = window.innerWidth;
        const above = rect.top > h - rect.bottom;
        host.style.maxHeight = Math.max(0, (above ? rect.top : h - rect.bottom) - 16) + 'px';
        host.style.left = Math.max(8, Math.min(rect.right - host.offsetWidth, w - host.offsetWidth - 8)) + 'px';
        host.style.top = above ? 'auto' : (rect.bottom + 8) + 'px';
        host.style.bottom = above ? (h - rect.top + 8) + 'px' : 'auto';
      }
      const resize = new ResizeObserver(position);
      function changed(data, area) {
        if (area !== 'local' || !data[HISTORY_KEY]) return;
        history = cleanHistory(data[HISTORY_KEY].newValue);
        confirming = false;
        render();
      }
      dismiss = (restore = false) => {
        lifetime.abort();
        resize.disconnect();
        try { globalThis.chrome?.storage?.onChanged?.removeListener(changed); } catch {}
        host.remove();
        button.setAttribute('aria-expanded', 'false');
        dismiss = null;
        if (restore) button.focus({preventScroll:true});
      };
      const outside = (e) => { if (e.target !== host && !button.contains(e.target)) dismiss?.(); };
      document.addEventListener('pointerdown', outside, opts);
      document.addEventListener('focusin', outside, opts);
      document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); dismiss?.(true); }
      }, opts);
      document.addEventListener('visibilitychange', () => { if (document.hidden) dismiss?.(); }, opts);
      window.addEventListener('resize', position, opts);
      resize.observe(bar);
      find('#close').addEventListener('click', () => dismiss?.(true));
      shadow.addEventListener('click', e => e.stopPropagation());
      shadow.addEventListener('keydown', e => {
        e.stopPropagation();
        if (e.target === search && (e.key === 'Enter' || e.key === 'ArrowDown')) {
          e.preventDefault();
          list.firstElementChild?.focus();
        }
      });
      search.addEventListener('input', () => { confirming = false; render(); });
      async function update(clearSaved) {
        save.disabled = clear.disabled = true;
        try {
          const current = await historyData();
          const next = { enabled: clearSaved ? current.enabled : save.checked,
            saved: clearSaved ? [] : current.saved, revision: Date.now() };
          await storage().set({[HISTORY_KEY]:next});
          history = next;
          confirming = false;
          render();
          if (clearSaved) summary.textContent = 'Saved prompts cleared. Chat messages are unchanged.';
        } catch {
          save.checked = history.enabled;
          summary.textContent = 'Could not update prompt history. Try reloading this tab.';
        } finally { save.disabled = clear.disabled = false; }
      }
      save.addEventListener('change', () => update(false));
      clear.addEventListener('click', () => {
        if (confirming) update(true);
        else { confirming = true; clear.textContent = 'Clear all saved?'; }
      });
      clear.addEventListener('blur', () => { confirming = false; clear.textContent = 'Clear saved'; });
      render();
      position();
      search.focus({preventScroll:true});
      if (!storage()) { note.textContent = 'Only prompts loaded in this tab are searched.'; return; }
      historyData().then(data => {
        if (lifetime.signal.aborted) return;
        globalThis.chrome.storage.onChanged?.addListener(changed);
        history = data;
        find('footer').hidden = false;
        note.textContent = 'On this device only. Saves the latest 50 new agent prompts across AI sites, up to 8,000 characters each.';
        render();
      }).catch(() => { note.textContent = 'Local storage unavailable. Searching this chat only.'; });
    });
  }

  // Driven by the controller's existing busy check. No observer over the chat,
  // no additional polling interval and no timer at all while idle.
  let updateWork = null;
  function watchWork(bar, stop, quiet) {
    let since = 0, nextSample = 0, phase = '', length = 0, activeLabel = null, original = '';
    function clearLabel() {
      if (activeLabel) {
        activeLabel.textContent = original;
        activeLabel = null;
      }
      if (!quiet.hidden) quiet.hidden = true;
    }
    function reset() {
      if (since) clearLabel();
      since = nextSample = 0;
    }
    updateWork = (busy, tool) => {
      if (!busy || document.hidden || stop.hidden || stop.disabled || !bar.classList.contains('tone-active')) {
        reset();
        return;
      }
      const now = Date.now();
      if (now < nextSample && phase === tool) return;
      nextSample = now + 1000;
      let size = 0;
      try { if (!tool) size = ZSProvider.streamLen?.() || 0; } catch {}
      if (!since || tool !== phase || size !== length) {
        clearLabel();
        since = now;
        phase = tool;
        length = size;
        return;
      }
      const seconds = Math.floor((now - since) / 1000);
      if (seconds < 8) return;
      const cover = document.getElementById('zs-input-cover');
      const label = cover?.dataset.on === '1' && cover.style.display !== 'none' ? cover.querySelector('span') : null;
      if (label !== activeLabel) {
        clearLabel();
        if (label) { activeLabel = label; original = label.textContent; }
      }
      if (label) label.textContent = 'Still working… ' + seconds + 's';
      else quiet.hidden = false;
    };
    stop.addEventListener('click', reset);
    document.addEventListener('visibilitychange', reset);
    new MutationObserver(() => {
      if (stop.hidden || stop.disabled || !bar.classList.contains('tone-active')) reset();
    }).observe(stop, {attributes:true, attributeFilter:['hidden','disabled']});
  }

  globalThis.ZSComposer = Object.freeze({
    rememberPrompt,
    working(busy, tool) { updateWork?.(busy, tool); },
    mount(container, options = {}) {
      const bar = document.createElement('div');
      bar.id = 'zs-bar';
      bar.className = 'zs-refined';
      bar.setAttribute('role', 'region');
      bar.setAttribute('aria-label', 'ZeroScript agent controls');

      let soundOff = false, minimized = false;
      try {
        soundOff = localStorage.getItem(SOUND_KEY) === '1';
        minimized = localStorage.getItem(MIN_KEY) === '1';
      } catch {}

      // Keep the IDs consumed by core/main.js. A provider can move this bar
      // outside #zs-root, so controls and listeners must travel with it.
      __zsSetHTML(bar, `
        <div class="zs-shell">
          <div class="zs-row">
            <div class="zs-identity" title="ZeroScript ${esc(options.version)}">
              <span class="zs-logo-badge"><svg class="zs-logo" viewBox="170 270 930 730" width="22" height="18" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" d="M256 298L701 298L682 329L1065 582L946 761L709 600L663 666L746 722L783 679L932 782L798 974L586 832L217 832L474 408L199 408ZM665 358L528 577L637 649L701 556L937 717L1021 590ZM511 602L425 739L509 739L790 930L888 789L788 720L751 764Z"/></svg></span>
              <span id="zs-brand">ZeroScript</span>
            </div>
            <div class="zs-status" role="button" tabindex="0">
              <span id="zs-dot" class="off" aria-hidden="true"></span>
              <span class="zs-live-indicator" aria-hidden="true">LIVE</span>
              <span id="zs-state" role="status" aria-live="polite" aria-atomic="true"></span>
              <span id="zs-quiet" role="status" hidden>Still working…</span>
              <span id="zs-game-name" hidden dir="auto"></span>
            </div>
            <span class="zs-doom-vista" aria-hidden="true">
              <svg class="zs-storm-trace" viewBox="0 0 420 42" preserveAspectRatio="none" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" focusable="false">
                <path vector-effect="non-scaling-stroke" stroke-width=".85" d="M83 -4 97 8 92 9 109 14 115 21 129 24 126 26 147 31 150 36 167 45M296 -4 284 7 289 8 278 12 275 17 253 24 258 25 238 31 234 38 220 44"/>
                <path vector-effect="non-scaling-stroke" stroke-width=".5" d="M109 14 92 22 96 23 80 26 65 36M115 21 138 17 154 20 162 18M238 31 221 30 197 21 195 23 177 15M275 17 281 23 278 26 293 36"/>
              </svg>
            </span>
            <div class="zs-controls">
              <button id="zs-action" type="button" aria-keyshortcuts="Alt+Z"></button>
              <button id="zs-stop" type="button" hidden>&#9632; Stop</button>
              <button id="zs-newchat" type="button" hidden aria-label="Start new agent chat" title="New agent chat"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg><span>New chat</span></button>
              <button id="zs-switch" type="button" aria-controls="zs-menu" aria-expanded="false" aria-label="Switch AI, current provider: ${esc(options.provider)}" title="Switch AI or configure settings">
                <span id="zs-switch-name">${esc(options.provider)}</span><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>
              </button>
              <button type="button" id="zs-find" title="Find a prompt" aria-label="Find a prompt" aria-haspopup="dialog" aria-expanded="false"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" aria-hidden="true"><circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6"/></svg></button>
              <button id="zs-more" type="button" aria-controls="zs-more-panel" aria-expanded="false" aria-label="More ZeroScript options" title="More options"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><g fill="currentColor" stroke="none"><circle cx="5" cy="12" r="1.9"/><circle cx="12" cy="12" r="1.9"/><circle cx="19" cy="12" r="1.9"/></g></svg></button>
            </div>
          </div>
        </div>
        <div id="zs-more-panel" role="group" aria-label="ZeroScript options" hidden>
          <button id="zs-settings" type="button"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 3-.6 2.2-2 .9-2-.7-2 3.4 1.5 1.6v2.3L2.4 14l2 3.5 2-.6 2 1 .6 2.1h4l.6-2.2 2-.9 2 .7 2-3.5-1.5-1.5v-2.3l1.5-1.6-2-3.4-2 .6-2-1L13 3Z"/><circle cx="11" cy="12" r="3"/></svg>Settings</button>
          <button id="zs-sound" type="button" aria-label="Click sounds"><span class="zs-audio-icon"></span>Click sounds<span class="zs-audio-state" aria-hidden="true"></span></button>
          <button id="zs-minimize" type="button"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 12h16"/></svg>Minimize bar</button>
          <div class="zs-rule" aria-hidden="true"></div>
          <a id="zs-discord" href="https://discord.gg/D5G2HAzX8z" target="_blank" rel="noopener noreferrer" aria-label="Join ZeroScript Discord (opens in new tab)"><svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M20.317 4.37a19.791 19.791 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.21.375-.444.864-.608 1.25a18.27 18.27 0 0 0-5.487 0 12.64 12.64 0 0 0-.617-1.25.077.077 0 0 0-.079-.037A19.736 19.736 0 0 0 3.677 4.37a.07.07 0 0 0-.032.027C.533 9.046-.32 13.58.099 18.057a.082.082 0 0 0 .031.057 19.9 19.9 0 0 0 5.993 3.03.078.078 0 0 0 .084-.028c.462-.63.874-1.295 1.226-1.994a.076.076 0 0 0-.041-.106 13.107 13.107 0 0 1-1.872-.892.077.077 0 0 1-.008-.128 10.2 10.2 0 0 0 .372-.292.074.074 0 0 1 .077-.01c3.928 1.793 8.18 1.793 12.062 0a.074.074 0 0 1 .078.01c.12.098.246.198.373.292a.077.077 0 0 1-.006.127 12.299 12.299 0 0 1-1.873.892.077.077 0 0 0-.041.107c.36.698.772 1.362 1.225 1.993a.076.076 0 0 0 .084.028 19.839 19.839 0 0 0 6.002-3.03.077.077 0 0 0 .032-.054c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 0 0-.031-.03zM8.02 15.33c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.956-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.956 2.418-2.157 2.418zm7.975 0c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.955-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.946 2.418-2.157 2.418z"/></svg>Discord<span class="zs-external"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 18 18 6M6 6h12v12"/></svg></span></a>
          <button id="zs-support" type="button"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8Z"/></svg>Support ZeroScript</button>
          <span class="zs-version">ZeroScript v${esc(options.version)}</span>
        </div>`);

      // The bar travels with its provider. Scope the asset URL and visibility
      // flag to this element so the host receives neither styles nor timers.
      const art = globalThis.chrome?.runtime?.getURL?.('ui/doomsday-mini.webp');
      if (art) bar.style.setProperty('--zs-doom-art', 'url("' + art + '")');
      const syncVisibility = () => bar.classList.toggle('zs-ambient-paused', document.hidden);
      document.addEventListener('visibilitychange', syncVisibility);
      syncVisibility();

      const find = (selector) => bar.querySelector(selector);
      const more = find('#zs-more');
      const panel = find('#zs-more-panel');
      const collapse = find('#zs-minimize');
      const sound = find('#zs-sound');
      const provider = find('#zs-switch');
      const status = find('.zs-status');
      const state = find('#zs-state');
      const menu = document.createElement('div');
      menu.id = 'zs-menu';
      menu.hidden = true;
      container.append(bar, menu);
      const game = find('#zs-game-name');
      promptFinder(bar, find('#zs-find'));
      watchWork(bar, find('#zs-stop'), find('#zs-quiet'));

      function syncStatus() {
        // Preserve all warnings and tool names, even as state changes.
        const label = state.querySelector('.zs-state-txt > b');
        label?.classList.toggle('zs-agent-label', label.textContent.trim() === 'Agent active');
        status.title = [state.textContent, game.hidden ? '' : game.textContent, 'Refresh bridge and Studio status'].filter(Boolean).join('\n');
      }
      new MutationObserver(syncStatus).observe(state, { childList: true, subtree: true, characterData: true });
      new MutationObserver(syncStatus).observe(game, { attributes: true, attributeFilter: ['hidden'], childList: true });
      syncStatus();

      function syncSound() {
        sound.setAttribute('aria-pressed', String(!soundOff));
        __zsSetHTML(sound.querySelector('.zs-audio-icon'), soundSvg(soundOff));
        sound.querySelector('.zs-audio-state').textContent = soundOff ? 'Off' : 'On';
      }
      syncSound();
      sound.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        soundOff = !soundOff;
        try { localStorage.setItem(SOUND_KEY, soundOff ? '1' : '0'); } catch {}
        syncSound();
        if (!soundOff) playBarTick('toggle', true);
      });

      // Use the browser top layer where available so provider overflow rules
      // cannot crop the menu. Keep a fixed-position fallback for older hosts.
      const topLayer = typeof panel.showPopover === 'function';
      if (topLayer) panel.setAttribute('popover', 'manual');
      let open = null;
      function closeMore(restore = false) {
        if (!open) return;
        open.abort();
        open = null;
        if (topLayer && panel.matches(':popover-open')) panel.hidePopover();
        panel.hidden = true;
        more.setAttribute('aria-expanded', 'false');
        if (restore) more.focus({ preventScroll: true });
      }
      const items = () => Array.from(panel.querySelectorAll('button, a')).filter(el => el.getClientRects().length);
      function positionMore() {
        const anchor = more.getBoundingClientRect();
        const gap = 8;
        const above = anchor.top - 2 * gap;
        const below = window.innerHeight - anchor.bottom - 2 * gap;
        panel.style.maxHeight = Math.max(0, above, below) + 'px';
        const w = panel.offsetWidth;
        const h = panel.offsetHeight;
        panel.style.left = Math.max(gap, Math.min(anchor.right - w, window.innerWidth - w - gap)) + 'px';
        panel.style.top = (above >= h ? anchor.top - h - gap : anchor.bottom + gap) + 'px';
      }
      function showMore(last = false) {
        if (minimized || open) return;
        menu.hidden = true;
        panel.hidden = false;
        if (topLayer) panel.showPopover();
        more.setAttribute('aria-expanded', 'true');
        positionMore();

        // Only listen outside the bar while the menu is open.
        open = new AbortController();
        const opts = { capture: true, signal: open.signal };
        const dismiss = (e) => {
          if (!panel.contains(e.target) && !more.contains(e.target)) closeMore();
        };
        document.addEventListener('pointerdown', dismiss, opts);
        document.addEventListener('focusin', dismiss, opts);
        document.addEventListener('scroll', (e) => { if (!panel.contains(e.target)) closeMore(); }, opts);
        window.addEventListener('resize', positionMore, opts);
        document.addEventListener('keydown', (e) => {
          if (e.key === 'Escape') {
            e.preventDefault();
            e.stopPropagation();
            closeMore(true);
          }
        }, opts);
        const size = new ResizeObserver(() => {
          if (!more.getClientRects().length) closeMore();
          else positionMore();
        });
        size.observe(bar);
        open.signal.addEventListener('abort', () => size.disconnect());
        items().at(last ? -1 : 0)?.focus({ preventScroll: true });
      }
      more.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (open) closeMore(true);
        else showMore();
        playBarTick();
      });
      more.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          e.preventDefault();
          showMore(e.key === 'ArrowUp');
        }
      });
      panel.addEventListener('keydown', (e) => {
        if (!['Home', 'End', 'ArrowUp', 'ArrowDown'].includes(e.key)) return;
        e.stopPropagation();
        e.preventDefault();
        const list = items();
        const index = list.indexOf(document.activeElement) + (e.key === 'ArrowUp' ? -1 : 1);
        const next = e.key === 'Home' ? 0 : e.key === 'End' ? -1 : (index + list.length) % list.length;
        list.at(next)?.focus();
      });

      const minimizeLabel = collapse.innerHTML;
      function syncSize() {
        bar.classList.toggle('zs-minimized', minimized);
        collapse.setAttribute('aria-expanded', String(!minimized));
        collapse.title = minimized ? 'Restore ZeroScript bar' : 'Minimize ZeroScript bar';
        collapse.setAttribute('aria-label', collapse.title);
        __zsSetHTML(collapse, minimized ? '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="3"/></svg>' : minimizeLabel);
        if (minimized) find('.zs-controls').append(collapse);
        else sound.after(collapse);
      }
      syncSize();
      collapse.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        closeMore();
        menu.hidden = true;
        minimized = !minimized;
        try { localStorage.setItem(MIN_KEY, minimized ? '1' : '0'); } catch {}
        syncSize();
        (minimized ? collapse : more).focus({ preventScroll: true });
        playBarTick('toggle');
      });

      // main.js builds the provider/settings menu on demand. Keep its actions
      // intact and jump directly to the requested section after it opens.
      let pendingSection = '';
      new MutationObserver(() => {
        provider.setAttribute('aria-expanded', String(!menu.hidden));
        if (!menu.hidden) {
          closeMore();
          if (pendingSection) reveal(pendingSection);
        }
        pendingSection = '';
      }).observe(menu, { attributes: true, attributeFilter: ['hidden'] });
      function reveal(selector) {
        requestAnimationFrame(() => {
          if (menu.hidden) return;
          const target = menu.querySelector(selector);
          if (!target) return;
          menu.scrollTop = (target.closest('.zs-menu-sec') || target).offsetTop - 8;
          target.focus({ preventScroll: true });
        });
      }
      find('#zs-settings').addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        closeMore(true);
        pendingSection = '#zs-set-text';
        provider.click();
      });
      find('#zs-support').addEventListener('click', () => {
        closeMore(true);
        // The controller opens #zs-menu after this handler returns.
        pendingSection = '.zs-tip-opt';
      });
      find('#zs-discord').addEventListener('click', () => closeMore(true));
      menu.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && !provider.getClientRects().length) more.focus({ preventScroll: true });
      });
      bar.addEventListener('click', (e) => {
        if (e.target.closest('button, a')) playBarTick();
      });

      if (options.unstableWarning) {
        const warning = document.createElement('button');
        warning.id = 'zs-unstable';
        warning.type = 'button';
        warning.hidden = true;
        warning.setAttribute('aria-label', 'Provider may be unstable');
        warning.textContent = '⚠ unstable';
        container.appendChild(warning);
      }
    },
  });
})();
