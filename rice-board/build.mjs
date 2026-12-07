#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const USERSCRIPT_PATH = path.join(__dirname, 'chesscom-rice-board.user.js');
const BM_SRC_PATH = path.join(__dirname, 'bookmarklet-src.js');
const BM_OUT_PATH = path.join(__dirname, 'bookmarklet.txt');
const BM_PROMPT_OUT_PATH = path.join(__dirname, 'bookmarklet-prompt.txt');

const PROMPT_REPLACEMENT =
  "var RICE_BOARD_URL=prompt('Rice Board image URL (blank = built-in):','')||'';";

/**
 * Safe lightweight JS minifier (strips comments & unnecessary whitespace while
 * preserving strings, regex literals, and required identifier/operator separation).
 */
function minifyJs(code) {
  const isIdent = (ch) => /[A-Za-z0-9_$]/.test(ch);
  const tokens = [];
  let i = 0;
  const n = code.length;

  const prevNonSpaceType = () => (tokens.length ? tokens[tokens.length - 1] : null);
  const canStartRegex = () => {
    const prev = prevNonSpaceType();
    if (!prev) return true;
    if (prev.type === 'punct') {
      return !/^[)\]}]$/.test(prev.value) && prev.value !== '++' && prev.value !== '--';
    }
    if (prev.type === 'word') {
      return /^(return|case|throw|typeof|void|delete|in|instanceof|new|do|else)$/.test(prev.value);
    }
    return false;
  };

  while (i < n) {
    const ch = code[i];

    // Whitespace
    if (/\s/.test(ch)) {
      i++;
      continue;
    }

    // Single-line comment
    if (ch === '/' && code[i + 1] === '/') {
      i += 2;
      while (i < n && code[i] !== '\n' && code[i] !== '\r') i++;
      continue;
    }

    // Multi-line comment
    if (ch === '/' && code[i + 1] === '*') {
      i += 2;
      while (i < n && !(code[i] === '*' && code[i + 1] === '/')) i++;
      i += 2;
      continue;
    }

    // String literals
    if (ch === "'" || ch === '"') {
      const quote = ch;
      let val = ch;
      i++;
      while (i < n) {
        const c = code[i];
        val += c;
        i++;
        if (c === '\\' && i < n) {
          val += code[i];
          i++;
        } else if (c === quote) {
          break;
        }
      }
      tokens.push({ type: 'str', value: val });
      continue;
    }

    // Regex literal
    if (ch === '/' && canStartRegex()) {
      let val = '/';
      i++;
      let inClass = false;
      while (i < n) {
        const c = code[i];
        val += c;
        i++;
        if (c === '\\' && i < n) {
          val += code[i];
          i++;
        } else if (c === '[') {
          inClass = true;
        } else if (c === ']') {
          inClass = false;
        } else if (c === '/' && !inClass) {
          break;
        }
      }
      while (i < n && /[a-z]/i.test(code[i])) {
        val += code[i++];
      }
      tokens.push({ type: 'regex', value: val });
      continue;
    }

    // Identifiers / numbers
    if (isIdent(ch)) {
      let val = ch;
      i++;
      while (i < n && isIdent(code[i])) val += code[i++];
      tokens.push({ type: 'word', value: val });
      continue;
    }

    // Multi-char operators
    const three = code.slice(i, i + 3);
    const two = code.slice(i, i + 2);
    if (['===', '!==', '>>>', '<<=', '>>='].includes(three)) {
      tokens.push({ type: 'punct', value: three });
      i += 3;
      continue;
    }
    if (['==', '!=', '<=', '>=', '&&', '||', '++', '--', '+=', '-=', '*=', '/=', '%=', '^=', '|=', '&=', '<<', '>>', '=>'].includes(two)) {
      tokens.push({ type: 'punct', value: two });
      i += 2;
      continue;
    }

    tokens.push({ type: 'punct', value: ch });
    i++;
  }

  let out = '';
  for (let k = 0; k < tokens.length; k++) {
    const cur = tokens[k];
    const prev = k > 0 ? tokens[k - 1] : null;
    if (prev) {
      const a = prev.value[prev.value.length - 1];
      const b = cur.value[0];
      const needSpace =
        (isIdent(a) && isIdent(b)) ||
        (a === '+' && b === '+') ||
        (a === '-' && b === '-') ||
        (prev.type === 'word' && cur.type === 'regex') ||
        (a === '/' && b === '/');
      if (needSpace) out += ' ';
    }
    out += cur.value;
  }
  return out;
}

function verifyBookmarkletUrl(bm, label) {
  assert.ok(bm.startsWith('javascript:'), `${label} must start with javascript:`);
  assert.ok(!/[\r\n\t]/.test(bm), `${label} must be single-line with no raw newlines/tabs`);
  assert.ok(!bm.includes('#'), `${label} must NOT contain raw '#' (WHATWG URL strips fragment!)`);

  const badPct = bm.match(/%[0-9a-fA-F]{2}/g);
  assert.equal(badPct, null, `${label} has accidental percent-escape sequence(s): ${badPct}`);

  // Simulate exact WHATWG URL string percent-decode (only %XX where XX are hex digits)
  const parsed = new URL(bm);
  assert.equal(parsed.protocol, 'javascript:', `${label} protocol check`);
  assert.equal(parsed.hash, '', `${label} must have empty URL hash`);
  const serialized = parsed.pathname + parsed.search;
  const scriptSource = serialized.replace(/%[0-9a-fA-F]{2}/g, (m) =>
    String.fromCharCode(parseInt(m.slice(1), 16))
  );
  assert.doesNotThrow(() => new vm.Script(scriptSource, { filename: label }), `${label} decoded syntax`);
  assert.equal(scriptSource, bm.slice('javascript:'.length), `${label} round-trip decode exact match`);
}

function checkNoForbiddenPatterns(code, label, allowToastStyle) {
  const stripped = minifyJs(code);
  assert.ok(!/drop-shadow\s*\(/i.test(stripped), `${label}: forbidden drop-shadow() found`);
  assert.ok(!/\bblur\s*\(/i.test(stripped), `${label}: forbidden blur() found`);
  assert.ok(!/board\.style\b/.test(stripped), `${label}: direct board.style mutation found`);
  if (!allowToastStyle) {
    assert.ok(!/\.style\./.test(stripped), `${label}: unexpected inline .style. write found`);
  }
  assert.ok(/paint-order\s*:\s*stroke fill/.test(stripped), `${label}: missing paint-order: stroke fill`);
  assert.ok(/sessionStorage/.test(stripped), `${label}: missing sessionStorage caching`);
  assert.ok(/768/.test(stripped), `${label}: missing 768x768 resolution`);
  assert.ok(/MutationObserver/.test(stripped), `${label}: missing MutationObserver`);
  assert.ok(/pushState/.test(stripped) && /replaceState/.test(stripped), `${label}: missing SPA history hooks`);
  assert.ok(/\.piece\.dragging/.test(stripped), `${label}: missing .piece.dragging deferral`);
  assert.ok(/shadowRoot/.test(stripped), `${label}: missing Shadow DOM handling`);
  assert.ok(/250/.test(stripped), `${label}: missing 250ms throttle`);

  // Verify generated piece filter CSS never touches transform/transition/pointer-events
  const pieceLines = code.split('\n').filter((l) => /piece\.w|piece\.b/.test(l));
  for (const line of pieceLines) {
    assert.ok(!/\b(transform|transition|pointer-events)\s*:/.test(line), `${label}: piece rule overrides forbidden property: ${line}`);
  }
}

// =========================================================================
// BUILD
// =========================================================================
const userscript = fs.readFileSync(USERSCRIPT_PATH, 'utf8');
const bmSrc = fs.readFileSync(BM_SRC_PATH, 'utf8');

// Syntax check sources
new vm.Script(userscript, { filename: 'chesscom-rice-board.user.js' });
new vm.Script(bmSrc, { filename: 'bookmarklet-src.js' });

// Header check on userscript
assert.ok(userscript.includes('@match        https://www.chess.com/*'), 'Missing exact @match');
assert.ok(userscript.includes('@run-at       document-start'), 'Missing @run-at document-start');
assert.ok(userscript.includes('@grant        GM_addStyle'), 'Missing @grant GM_addStyle');

// Build bookmarklet.txt
const minified = minifyJs(bmSrc);
const bookmarklet = 'javascript:' + minified;

const marker = "var RICE_BOARD_URL='';";
assert.ok(bookmarklet.includes(marker), `bookmarklet must contain exact verbatim marker: ${marker}`);
assert.ok(bookmarklet.indexOf(marker) < 120, `marker should appear near the start (found at index ${bookmarklet.indexOf(marker)})`);

// Build bookmarklet-prompt.txt via exact user tip #3 replacement
const bookmarkletPrompt = bookmarklet.replace(marker, PROMPT_REPLACEMENT);
assert.ok(bookmarkletPrompt.includes(PROMPT_REPLACEMENT), 'bookmarklet-prompt missing prompt() snippet');

verifyBookmarkletUrl(bookmarklet, 'bookmarklet.txt');
verifyBookmarkletUrl(bookmarkletPrompt, 'bookmarklet-prompt.txt');

checkNoForbiddenPatterns(userscript, 'chesscom-rice-board.user.js', false);
checkNoForbiddenPatterns(bmSrc, 'bookmarklet-src.js', true);
checkNoForbiddenPatterns(bookmarklet, 'bookmarklet.txt', true);

fs.writeFileSync(BM_OUT_PATH, bookmarklet + '\n', 'utf8');
fs.writeFileSync(BM_PROMPT_OUT_PATH, bookmarkletPrompt + '\n', 'utf8');

// =========================================================================
// RUNTIME MOCK-DOM VERIFICATION (Userscript + Bookmarklet ON/OFF + Drag Deferral)
// =========================================================================
function createMockEnv() {
  const storage = new Map();
  const listeners = new Map();
  const timers = [];
  let nextTimerId = 1;
  let now = 1000;
  let canvasBakes = 0;

  class MockElement {
    constructor(tag) {
      this.nodeType = 1;
      this.tagName = tag.toUpperCase();
      this.id = '';
      this.textContent = '';
      this.attrs = new Map();
      this.children = [];
      this.parentNode = null;
      this.shadowRoot = null;
      this.classes = new Set();
      this.style = { cssText: '', opacity: '1' };
      this._styleWriteCount = 0;
    }
    get isConnected() {
      let cur = this;
      while (cur) {
        if (cur === doc.documentElement || cur === doc) return true;
        if (cur.host) cur = cur.host;
        else cur = cur.parentNode;
      }
      return false;
    }
    get childElementCount() { return this.children.length; }
    get classList() {
      return {
        contains: (c) => this.classes.has(c),
        add: (c) => this.classes.add(c),
        remove: (c) => this.classes.delete(c)
      };
    }
    setAttribute(k, v) { this.attrs.set(k, String(v)); }
    getAttribute(k) { return this.attrs.has(k) ? this.attrs.get(k) : null; }
    appendChild(child) {
      child.parentNode = this;
      this.children.push(child);
      return child;
    }
    removeChild(child) {
      const idx = this.children.indexOf(child);
      if (idx !== -1) this.children.splice(idx, 1);
      child.parentNode = null;
      return child;
    }
    querySelectorAll(sel) {
      const out = [];
      const walk = (node) => {
        for (const ch of node.children) {
          if (matchesSimple(ch, sel)) out.push(ch);
          walk(ch);
        }
      };
      walk(this);
      return out;
    }
    querySelector(sel) {
      return this.querySelectorAll(sel)[0] || null;
    }
  }

  function matchesSimple(el, selectorList) {
    const parts = selectorList.split(',').map((s) => s.trim());
    for (const p of parts) {
      if (p === '.piece.dragging' && el.classes.has('piece') && el.classes.has('dragging')) return true;
      if (p === 'wc-chess-board' && el.tagName === 'WC-CHESS-BOARD') return true;
      if (p === 'chess-board' && el.tagName === 'CHESS-BOARD') return true;
      if (p === '.board' && el.classes.has('board')) return true;
      if (p === '[class*="board"]' && [...el.classes].some((c) => c.includes('board'))) return true;
      if (p === 'style[data-cc-rice-board="1"]' && el.tagName === 'STYLE' && el.getAttribute('data-cc-rice-board') === '1') return true;
    }
    return false;
  }

  function createMockCtx() {
    const noop = () => {};
    return {
      fillStyle: '',
      strokeStyle: '',
      lineWidth: 1,
      imageSmoothingEnabled: true,
      imageSmoothingQuality: 'high',
      fillRect: noop,
      save: noop,
      restore: noop,
      translate: noop,
      rotate: noop,
      scale: noop,
      beginPath: noop,
      closePath: noop,
      moveTo: noop,
      bezierCurveTo: noop,
      quadraticCurveTo: noop,
      ellipse: noop,
      rect: noop,
      clip: noop,
      fill: noop,
      stroke: noop,
      drawImage: noop,
      createLinearGradient: () => ({ addColorStop: noop })
    };
  }

  const html = new MockElement('html');
  const head = new MockElement('head');
  const body = new MockElement('body');
  html.appendChild(head);
  html.appendChild(body);

  // Board with an open ShadowRoot + proxy trap to ensure zero board.style writes
  const wcBoard = new MockElement('wc-chess-board');
  wcBoard.classes.add('board');
  wcBoard.id = 'board-single';
  wcBoard.style = new Proxy({}, {
    set(_, prop) {
      throw new Error(`Forbidden direct inline board.style.${String(prop)} write!`);
    }
  });
  const sr = new MockElement('#shadow-root');
  sr.host = wcBoard;
  wcBoard.shadowRoot = sr;
  body.appendChild(wcBoard);

  // Piece element for drag-deferral testing
  const piece = new MockElement('div');
  piece.classes.add('piece');
  piece.classes.add('wp');
  wcBoard.appendChild(piece);

  const doc = {
    readyState: 'complete',
    documentElement: html,
    head,
    body,
    createElement(tag) {
      const el = new MockElement(tag);
      if (tag.toLowerCase() === 'canvas') {
        el.width = 0;
        el.height = 0;
        el.getContext = () => createMockCtx();
        el.toDataURL = (mime) => {
          canvasBakes++;
          assert.equal(mime, 'image/jpeg');
          assert.equal(el.width, 768);
          assert.equal(el.height, 768);
          return 'data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAA==';
        };
      }
      return el;
    },
    getElementById(id) {
      const walk = (n) => {
        if (n.id === id) return n;
        for (const c of n.children) {
          const hit = walk(c);
          if (hit) return hit;
        }
        return null;
      };
      return walk(html);
    },
    querySelector: (s) => html.querySelector(s),
    querySelectorAll: (s) => html.querySelectorAll(s),
    addEventListener: () => {}
  };

  const observers = [];
  class MockMutationObserver {
    constructor(cb) {
      this.cb = cb;
      this.observed = [];
      this.disconnected = false;
      observers.push(this);
    }
    observe(target, opts) {
      assert.equal(opts.childList, true, 'Observer must use childList: true');
      assert.equal(opts.subtree, true, 'Observer must use subtree: true');
      assert.ok(!opts.attributes, 'Observer must NOT watch attributes (avoids drag lag)');
      this.observed.push({ target, opts });
    }
    disconnect() {
      this.disconnected = true;
      this.observed = [];
    }
    trigger(addedNodes) {
      if (!this.disconnected) this.cb([{ addedNodes }]);
    }
  }

  const origPush = function pushState() { return 'pushed'; };
  const origReplace = function replaceState() { return 'replaced'; };
  const history = { pushState: origPush, replaceState: origReplace };
  const gmStyles = [];

  const win = {
    location: { href: 'https://www.chess.com/play/online' },
    document: doc,
    history,
    URL,
    console,
    Math,
    Date: { now: () => now },
    WeakSet,
    Promise,
    MutationObserver: MockMutationObserver,
    sessionStorage: {
      get length() { return storage.size; },
      key: (i) => [...storage.keys()][i] ?? null,
      getItem: (k) => (storage.has(k) ? storage.get(k) : null),
      setItem: (k, v) => storage.set(k, String(v)),
      removeItem: (k) => storage.delete(k)
    },
    GM_addStyle(css) {
      const st = new MockElement('style');
      st.textContent = css;
      head.appendChild(st);
      gmStyles.push(st);
      return st;
    },
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, new Set());
      listeners.get(type).add(fn);
    },
    removeEventListener(type, fn) {
      if (listeners.has(type)) listeners.get(type).delete(fn);
    },
    dispatch(type) {
      if (listeners.has(type)) {
        for (const fn of [...listeners.get(type)]) fn({});
      }
    },
    setTimeout(fn, ms) {
      const id = nextTimerId++;
      timers.push({ id, fn, runAt: now + (ms || 0), cleared: false });
      return id;
    },
    clearTimeout(id) {
      const t = timers.find((x) => x.id === id);
      if (t) t.cleared = true;
    },
    advance(ms) {
      now += ms;
      while (true) {
        const due = timers.filter((t) => !t.cleared && t.runAt <= now).sort((a, b) => a.runAt - b.runAt);
        if (!due.length) break;
        const job = due[0];
        job.cleared = true;
        job.fn();
      }
    }
  };
  win.window = win;
  win.globalThis = win;

  return {
    win, doc, head, body, wcBoard, sr, piece, observers, history, origPush, origReplace,
    gmStyles, storage, listeners, MockElement,
    getCanvasBakes: () => canvasBakes
  };
}

// 1) Test Tampermonkey Userscript
{
  const env = createMockEnv();
  const ctx = vm.createContext(env.win);
  new vm.Script(userscript).runInContext(ctx);

  assert.equal(env.gmStyles.length, 1, 'Userscript should inject 1 stylesheet via GM_addStyle');
  assert.equal(env.getCanvasBakes(), 1, 'Should bake 768x768 JPEG once');
  assert.ok(env.storage.has('cc_rice_board_jpg_v1|builtin'), 'Should cache JPEG in sessionStorage');
  assert.ok(env.sr.querySelector('style[data-cc-rice-board="1"]'), 'Should inject style into open shadowRoot');
  assert.notEqual(env.history.pushState, env.origPush, 'Should hook history.pushState');
  assert.notEqual(env.history.replaceState, env.origReplace, 'Should hook history.replaceState');

  // Verify drag deferral when a second Shadow DOM board is mounted during drag
  env.piece.classes.add('dragging');
  const board2 = new env.MockElement('chess-board');
  const sr2 = new env.MockElement('#shadow-root');
  sr2.host = board2;
  board2.shadowRoot = sr2;
  env.body.appendChild(board2);
  env.observers[0].trigger([board2]);
  env.win.advance(300);
  assert.equal(sr2.querySelector('style[data-cc-rice-board="1"]'), null, 'Must DEFER sync while .piece.dragging is active');

  // End drag -> flush
  env.piece.classList.remove('dragging');
  env.win.dispatch('pointerup');
  env.win.advance(300);
  assert.ok(sr2.querySelector('style[data-cc-rice-board="1"]'), 'Must apply style after drag finishes');

  // Verify piece CSS contains GPU color-matrix filters and NO drop-shadow/transform/transition/pointer-events
  const css = env.gmStyles[0].textContent;
  assert.ok(css.includes('sepia(0.18)'), 'White piece GPU color-matrix filter present');
  assert.ok(css.includes('sepia(0.22)'), 'Black piece GPU color-matrix filter present');
  assert.ok(!css.includes('drop-shadow'), 'No drop-shadow blur in generated CSS');
  assert.ok(!css.includes('transform:'), 'No transform in generated CSS');
  assert.ok(!css.includes('transition:'), 'No transition in generated CSS');
  assert.ok(!css.includes('pointer-events:'), 'No pointer-events in generated CSS');
  assert.equal((css.match(/data:image\/jpeg;base64,/g) || []).length, 1, 'Baked JPEG data URI should appear once per stylesheet');
}

// 2) Test Bookmarklet ON -> OFF -> ON (verifying sessionStorage cache reuse & full cleanup)
{
  const env = createMockEnv();
  const ctx = vm.createContext(env.win);
  const bmCode = bookmarklet.slice('javascript:'.length);

  // Toggle ON #1
  new vm.Script(bmCode).runInContext(ctx);
  assert.ok(env.doc.getElementById('cc-rice-board-style'), 'Bookmarklet ON adds style');
  assert.ok(env.sr.querySelector('style[data-cc-rice-board="1"]'), 'Bookmarklet ON adds shadow style');
  assert.equal(typeof env.win.__ccRiceBoardOff, 'function', 'Bookmarklet registers toggle-off hook');
  assert.equal(env.getCanvasBakes(), 1, 'First ON bakes once');

  // Toggle OFF
  new vm.Script(bmCode).runInContext(ctx);
  assert.equal(env.doc.getElementById('cc-rice-board-style'), null, 'Bookmarklet OFF removes doc style');
  assert.equal(env.sr.querySelector('style[data-cc-rice-board="1"]'), null, 'Bookmarklet OFF removes shadow style');
  assert.equal(env.observers[0].disconnected, true, 'Bookmarklet OFF disconnects MutationObserver');
  assert.equal(env.history.pushState, env.origPush, 'Bookmarklet OFF restores history.pushState');
  assert.equal(env.history.replaceState, env.origReplace, 'Bookmarklet OFF restores history.replaceState');
  assert.equal(env.win.__ccRiceBoardOff, undefined, 'Bookmarklet OFF cleans global hook');

  // Toggle ON #2 (must hit sessionStorage cache — zero re-bake!)
  new vm.Script(bmCode).runInContext(ctx);
  assert.equal(env.getCanvasBakes(), 1, 'Second ON reuses sessionStorage cached JPEG without re-baking');
  assert.ok(env.doc.getElementById('cc-rice-board-style'), 'Second ON restores style');
}

// 3) Test URL validation & CSS escaping security cases
{
  const badUrls = [
    'javascript:alert(1)',
    'data:image/svg+xml;base64,PHN2Zz4=',
    'data:text/html;base64,PGgxPg==',
    'https://evil.test/x.png\n}body{display:none',
    'vbscript:msgbox(1)'
  ];
  for (const bad of badUrls) {
    const env = createMockEnv();
    const origWarn = console.warn;
    console.warn = () => {};
    try {
      const patched = userscript.replace("var RICE_BOARD_URL = '';", `var RICE_BOARD_URL = ${JSON.stringify(bad)};`);
      new vm.Script(patched).runInContext(vm.createContext(env.win));
      const css = env.gmStyles[0].textContent;
      assert.ok(!css.includes('javascript:'), `Rejected ${bad}`);
      assert.ok(!css.includes('svg+xml'), `Rejected ${bad}`);
      assert.ok(!css.includes('text/html'), `Rejected ${bad}`);
      assert.ok(!css.includes('evil.test'), `Rejected ${bad}`);
      assert.ok(css.includes('data:image/jpeg;base64,'), `Fell back to built-in JPEG for ${bad}`);
    } finally {
      console.warn = origWarn;
    }
  }

  // Valid URL containing CSS-special chars like quotes/parens gets escaped cleanly
  const env = createMockEnv();
  const tricky = 'https://cdn.example.com/rice(1)\'s"board.jpg?v=2';
  const patched = userscript.replace("var RICE_BOARD_URL = '';", `var RICE_BOARD_URL = ${JSON.stringify(tricky)};`);
  new vm.Script(patched).runInContext(vm.createContext(env.win));
  const css = env.gmStyles[0].textContent;
  assert.equal(env.getCanvasBakes(), 0, 'Direct RICE_BOARD_URL skips canvas bake');
  assert.ok(css.includes('rice\\(1\\)'), 'Parentheses escaped in CSS url()');
  assert.ok(css.includes("\\'s"), 'Single quote escaped in CSS url()');
  // Verify single-copy URL via --cc-rice-board-img custom property
  assert.equal((css.match(/cdn\.example\.com/g) || []).length, 1, 'Custom URL should appear once per stylesheet');
}

// 4) Test async dual-texture baking & mid-flight OFF toggle cancellation
{
  const env = createMockEnv();
  const pendingImgs = [];
  env.win.Image = class MockImage {
    constructor() {
      this.crossOrigin = '';
      this.naturalWidth = 1024;
      this.naturalHeight = 1024;
      this.width = 1024;
      this.height = 1024;
      pendingImgs.push(this);
    }
    set src(val) { this._src = val; }
    get src() { return this._src; }
  };
  const ctx = vm.createContext(env.win);
  const dualBm = bookmarklet
    .slice('javascript:'.length)
    .replace("var WHITE_RICE_TEXTURE_URL='';", "var WHITE_RICE_TEXTURE_URL='https://cdn.example.com/w.png';")
    .replace("var BLACK_RICE_TEXTURE_URL='';", "var BLACK_RICE_TEXTURE_URL='https://cdn.example.com/b.png';");

  // Turn ON -> immediate procedural fallback + 2 CORS image loads queued
  new vm.Script(dualBm).runInContext(ctx);
  assert.equal(pendingImgs.length, 2, 'Should queue both custom texture loads');
  assert.equal(pendingImgs[0].crossOrigin, 'anonymous', 'Must request CORS anonymous');
  assert.equal(env.getCanvasBakes(), 1, 'Immediate fallback baked once');

  // Toggle OFF before images finish -> late onload must NOT re-inject styles!
  new vm.Script(dualBm).runInContext(ctx);
  assert.equal(env.doc.getElementById('cc-rice-board-style'), null, 'Style removed on OFF');
  pendingImgs.forEach((im) => im.onload());
  await new Promise((r) => setImmediate(r));
  assert.equal(env.doc.getElementById('cc-rice-board-style'), null, 'Late texture resolve must NOT re-enable after OFF');
  assert.equal(env.getCanvasBakes(), 1, 'Late texture resolve must NOT bake after OFF');

  // Turn ON again and let both images resolve while active -> bakes & caches pair!
  pendingImgs.length = 0;
  new vm.Script(dualBm).runInContext(ctx);
  pendingImgs.forEach((im) => im.onload());
  await new Promise((r) => setImmediate(r));
  env.win.advance(300);
  assert.equal(env.getCanvasBakes(), 2, 'Active dual-texture resolve should bake custom 768x768 JPEG');
  assert.ok([...env.storage.keys()].some((k) => k.startsWith('cc_rice_board_jpg_v1|tex_')), 'Should cache baked texture pair');
}

console.log('✓ Userscript verified:', path.basename(USERSCRIPT_PATH), `(${userscript.length} bytes)`);
console.log('✓ Bookmarklet built & verified:', path.basename(BM_OUT_PATH), `(${bookmarklet.length} bytes)`);
console.log('✓ Prompt bookmarklet built & verified:', path.basename(BM_PROMPT_OUT_PATH), `(${bookmarkletPrompt.length} bytes)`);
console.log('✓ All static, WHATWG URL, Shadow DOM, drag-deferral, toggle ON/OFF, cache & security tests passed!');
