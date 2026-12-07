// ==UserScript==
// @name         Chess.com Rice Board (Zero-Lag)
// @namespace    https://www.chess.com/
// @version      1.0.0
// @description  Replaces the Chess.com board on Live, Daily, Puzzles, and Analysis with a custom white jasmine & black wild rice board. Zero-lag stylesheet-only injection, cached raster JPEG baking, open Shadow DOM support, drag-safe observer, GPU color-matrix piece filters, and zero-blur coordinates.
// @match        https://www.chess.com/*
// @run-at       document-start
// @grant        GM_addStyle
// ==/UserScript==

(function () {
  'use strict';

  /* =========================================================================
   * USER CONFIGURATION
   * ========================================================================= */

  // Optional full 1:1 8x8 board image URL (overrides separate textures & built-in).
  // Example: 'https://your-host.example/rice-board-8x8.jpg'
  const RICE_BOARD_URL = '';

  // Optional separate seamless square textures (require CORS headers for canvas baking).
  const WHITE_RICE_TEXTURE_URL = '';
  const BLACK_RICE_TEXTURE_URL = '';

  // Use the compact 384x384 photorealistic macro rice textures embedded at the bottom
  // of this script (zero external hosting, zero CORS issues).
  // Set to false to use the zero-asset procedural 768x768 <canvas> rice generator.
  const USE_EMBEDDED_TEXTURES = true;

  // Lightweight GPU color-matrix piece filters (no drop-shadow / Gaussian blurs).
  // Never overrides transform, transition, or pointer-events on .piece.
  const ENABLE_PIECE_FILTERS = true;

  // Offscreen <canvas> raster bake resolution (must be divisible by 8).
  // 768 = 96px per square (default, fast sessionStorage cache); 1024 = 128px per square.
  const BAKE_SIZE = 768;
  const BAKE_JPEG_QUALITY = 0.88;

  /* =========================================================================
   * INTERNALS
   * ========================================================================= */

  const STYLE_ATTR = 'data-rice-board-style';
  const CACHE_PREFIX = 'chess_rice_board_v1_';
  const THROTTLE_MS = 250;
  const BOARD_TAGS = new Set(['WC-CHESS-BOARD', 'CHESS-BOARD']);

  let currentCss = '';
  let mainStyleEl = null;
  let observer = null;
  let throttleTimer = null;
  let pendingRoots = new Set();
  const shadowStyleEls = new Set();

  /* --- Strict URL validation & CSS escaping -------------------------------- */

  function sanitizeImageUrl(raw) {
    if (typeof raw !== 'string') return '';
    const trimmed = raw.trim();
    if (!trimmed || /[\x00-\x1f\x7f]/.test(trimmed)) return '';

    // Allow strictly safe raster base64 data URIs (block SVG data URIs)
    if (/^data:/i.test(trimmed)) {
      return /^data:image\/(?:png|jpe?g|webp|avif|gif);base64,[A-Za-z0-9+/=]+$/i.test(trimmed)
        ? trimmed
        : '';
    }

    try {
      const parsed = new URL(trimmed);
      if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') return '';
      return parsed.href;
    } catch (_) {
      return '';
    }
  }

  function escapeCssUrl(validUrl) {
    return validUrl
      .replace(/\\/g, '\\\\')
      .replace(/"/g, '\\"')
      .replace(/'/g, "\\'")
      .replace(/\(/g, '\\(')
      .replace(/\)/g, '\\)')
      .replace(/\s/g, '%20');
  }

  function hashString(str) {
    let h = 0x811c9dc5;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 0x01000193);
    }
    return (h >>> 0).toString(36);
  }

  function safeSessionGet(key) {
    try {
      return window.sessionStorage ? window.sessionStorage.getItem(key) : null;
    } catch (_) {
      return null;
    }
  }

  function safeSessionSet(key, value) {
    try {
      if (window.sessionStorage) window.sessionStorage.setItem(key, value);
    } catch (_) {
      // Ignore quota or private-mode restrictions
    }
  }

  /* --- Stylesheet builder (zero inline board.style writes) ----------------- */

  function buildStylesheet(boardUrl) {
    const cssUrl = 'url("' + escapeCssUrl(boardUrl) + '")';

    const pieceCss = ENABLE_PIECE_FILTERS
      ? `
/* Lightweight GPU color-matrix piece filters (zero Gaussian blurs / drop-shadows).
 * Deliberately never touches transform, transition, or pointer-events on .piece. */
wc-chess-board .piece.wp,
wc-chess-board .piece.wn,
wc-chess-board .piece.wb,
wc-chess-board .piece.wr,
wc-chess-board .piece.wq,
wc-chess-board .piece.wk,
chess-board .piece.wp,
chess-board .piece.wn,
chess-board .piece.wb,
chess-board .piece.wr,
chess-board .piece.wq,
chess-board .piece.wk,
.board .piece.wp,
.board .piece.wn,
.board .piece.wb,
.board .piece.wr,
.board .piece.wq,
.board .piece.wk {
  filter: sepia(0.14) saturate(0.82) brightness(1.03) contrast(1.07) !important;
}

wc-chess-board .piece.bp,
wc-chess-board .piece.bn,
wc-chess-board .piece.bb,
wc-chess-board .piece.br,
wc-chess-board .piece.bq,
wc-chess-board .piece.bk,
chess-board .piece.bp,
chess-board .piece.bn,
chess-board .piece.bb,
chess-board .piece.br,
chess-board .piece.bq,
chess-board .piece.bk,
.board .piece.bp,
.board .piece.bn,
.board .piece.bb,
.board .piece.br,
.board .piece.bq,
.board .piece.bk {
  filter: brightness(1.12) contrast(1.08) sepia(0.22) hue-rotate(-8deg) saturate(0.85) !important;
}
`
      : '';

    return `
:root {
  --rice-board-img: ${cssUrl};
}

:host(wc-chess-board),
:host(chess-board),
wc-chess-board,
chess-board,
.board:not(.leaderboard):not(.scoreboard) {
  --theme-board-style-image: ${cssUrl} !important;
  --board-background-image: ${cssUrl} !important;
  background-image: ${cssUrl} !important;
  background-size: 100% 100% !important;
  background-position: 0 0 !important;
  background-repeat: no-repeat !important;
  background-color: #7c6b57 !important;
}
${pieceCss}
/* Zero-blur crisp coordinates via paint-order: stroke fill (scales with SVG viewBox via em) */
wc-chess-board svg.coordinates text,
chess-board svg.coordinates text,
.board svg.coordinates text {
  paint-order: stroke fill !important;
  stroke-linejoin: round !important;
  stroke-linecap: round !important;
  stroke-width: 0.24em !important;
  font-weight: 700 !important;
  filter: none !important;
  text-shadow: none !important;
}

wc-chess-board svg.coordinates text.coordinate-light,
chess-board svg.coordinates text.coordinate-light,
.board svg.coordinates text.coordinate-light {
  fill: #fbf6eb !important;
  stroke: #1c1410 !important;
}

wc-chess-board svg.coordinates text.coordinate-dark,
chess-board svg.coordinates text.coordinate-dark,
.board svg.coordinates text.coordinate-dark {
  fill: #241913 !important;
  stroke: #f8f0e2 !important;
}

wc-chess-board .coordinate-light:not(text),
chess-board .coordinate-light:not(text),
.board .coordinate-light:not(text) {
  color: #fbf6eb !important;
  -webkit-text-stroke: 0.16em #1c1410 !important;
  paint-order: stroke fill !important;
  filter: none !important;
  text-shadow: none !important;
}

wc-chess-board .coordinate-dark:not(text),
chess-board .coordinate-dark:not(text),
.board .coordinate-dark:not(text) {
  color: #241913 !important;
  -webkit-text-stroke: 0.16em #f8f0e2 !important;
  paint-order: stroke fill !important;
  filter: none !important;
  text-shadow: none !important;
}
`;
  }

  /* --- Deterministic PRNG & Halton sequence -------------------------------- */

  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6d2b79f5) >>> 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function halton(index, base) {
    let f = 1;
    let r = 0;
    let i = index;
    while (i > 0) {
      f /= base;
      r += f * (i % base);
      i = Math.floor(i / base);
    }
    return r;
  }

  /* --- Procedural seamless rice swatch generator (fallback / zero-asset) --- */

  function drawTaperedGrain(ctx, halfLen, halfWid) {
    ctx.beginPath();
    ctx.moveTo(-halfLen, 0);
    ctx.quadraticCurveTo(0, -halfWid * 1.42, halfLen, 0);
    ctx.quadraticCurveTo(0, halfWid * 1.42, -halfLen, 0);
    ctx.closePath();
  }

  function createProceduralSwatch(isLight) {
    const S = 256;
    const canvas = document.createElement('canvas');
    canvas.width = S;
    canvas.height = S;
    const ctx = canvas.getContext('2d', { alpha: false });
    const rand = mulberry32(isLight ? 0x52494345 : 0x57494c44);

    // Base crevice bed
    ctx.fillStyle = isLight ? '#c4b18f' : '#261e1a';
    ctx.fillRect(0, 0, S, S);

    // Subtle crevice speckle pass
    const speckleCount = isLight ? 360 : 420;
    for (let i = 0; i < speckleCount; i++) {
      const sx = rand() * S;
      const sy = rand() * S;
      const sr = 1 + rand() * 2.4;
      ctx.fillStyle = isLight
        ? rand() < 0.5 ? 'rgba(162,140,104,0.35)' : 'rgba(220,206,180,0.3)'
        : rand() < 0.5 ? 'rgba(20,14,12,0.5)' : 'rgba(92,66,50,0.28)';
      ctx.fillRect(sx, sy, sr, sr);
    }

    const passes = isLight
      ? [
          { count: 220, colors: ['#cbba9a', '#d2c2a3', '#d8c8aa', '#d5c6a8'] },
          { count: 250, colors: ['#ded1b6', '#e4d8bf', '#e9dec7', '#e2d5bc'] },
          { count: 230, colors: ['#ebe2cd', '#f0e8d6', '#f5efe0', '#ede4d1'] }
        ]
      : [
          { count: 260, colors: ['#2b221f', '#322824', '#392d29', '#4a352a'] },
          { count: 290, colors: ['#372c28', '#41342f', '#4b3c36', '#5e4334', '#6c4d3b'] },
          { count: 290, colors: ['#3f332e', '#4c3d37', '#57453e', '#6f4f3c', '#8e6749', '#ad805b'] }
        ];

    const margin = isLight ? 24 : 32;

    for (let p = 0; p < passes.length; p++) {
      const pass = passes[p];
      for (let i = 0; i < pass.count; i++) {
        const gx = rand() * S;
        const gy = rand() * S;
        const angle = rand() * Math.PI * 2;
        const halfLen = isLight ? 6.8 + rand() * 3.4 : 9.2 + rand() * 5.2;
        const halfWid = isLight ? 2.35 + rand() * 0.9 : 1.3 + rand() * 0.65;

        let color;
        if (!isLight && p === 2) {
          const roll = rand();
          if (roll < 0.68) color = pass.colors[Math.floor(rand() * 3)];
          else if (roll < 0.89) color = pass.colors[3];
          else color = pass.colors[4 + Math.floor(rand() * 2)];
        } else {
          color = pass.colors[Math.floor(rand() * pass.colors.length)];
        }
        const hasSplitHusk = !isLight && rand() < 0.24;

        // Wrap grain cleanly across tile boundaries for seamless sub-crops
        const dxs = [0];
        const dys = [0];
        if (gx < margin) dxs.push(S);
        else if (gx > S - margin) dxs.push(-S);
        if (gy < margin) dys.push(S);
        else if (gy > S - margin) dys.push(-S);

        for (let xi = 0; xi < dxs.length; xi++) {
          for (let yi = 0; yi < dys.length; yi++) {
            const x = gx + dxs[xi];
            const y = gy + dys[yi];

            // Fast offset contact shadow (zero shadowBlur)
            ctx.save();
            ctx.translate(x + (isLight ? 0.75 : 0.65), y + (isLight ? 1.05 : 0.95));
            ctx.rotate(angle);
            drawTaperedGrain(ctx, halfLen, halfWid);
            ctx.fillStyle = isLight ? 'rgba(112,93,65,0.28)' : 'rgba(12,8,6,0.52)';
            ctx.fill();
            ctx.restore();

            // Grain body
            ctx.save();
            ctx.translate(x, y);
            ctx.rotate(angle);
            drawTaperedGrain(ctx, halfLen, halfWid);
            ctx.fillStyle = color;
            ctx.fill();
            ctx.lineWidth = isLight ? 0.45 : 0.35;
            ctx.strokeStyle = isLight ? 'rgba(150,128,96,0.32)' : 'rgba(18,13,11,0.45)';
            ctx.stroke();

            // Pearly inner sheen (jasmine) or longitudinal ridge / split-husk sliver (wild rice)
            if (isLight) {
              ctx.beginPath();
              ctx.ellipse(-halfLen * 0.08, -halfWid * 0.22, halfLen * 0.56, halfWid * 0.34, 0, 0, Math.PI * 2);
              ctx.fillStyle = p === 2 ? 'rgba(255,253,246,0.46)' : 'rgba(255,251,240,0.28)';
              ctx.fill();
            } else {
              ctx.beginPath();
              ctx.moveTo(-halfLen * 0.66, -halfWid * 0.16);
              ctx.lineTo(halfLen * 0.66, -halfWid * 0.16);
              ctx.lineWidth = hasSplitHusk ? 0.72 : 0.48;
              ctx.strokeStyle = hasSplitHusk
                ? 'rgba(194,148,104,0.42)'
                : 'rgba(196,174,154,0.20)';
              ctx.stroke();
            }
            ctx.restore();
          }
        }
      }
    }

    return canvas;
  }

  /* --- Offscreen 8x8 raster JPEG baker ------------------------------------- */

  function bakeBoardFromSources(whiteSrc, blackSrc, isWhitePhoto, isBlackPhoto) {
    const size = Math.max(256, Math.round(BAKE_SIZE / 8) * 8);
    const sq = size / 8;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d', { alpha: false });
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';

    let wIdx = 1;
    let bIdx = 1;

    for (let r = 0; r < 8; r++) {
      for (let c = 0; c < 8; c++) {
        // Standard chess parity: a8 (r=0,c=0) = light, a1 (r=7,c=0) = dark
        const isLight = ((r + c) & 1) === 0;
        const src = isLight ? whiteSrc : blackSrc;
        const isPhoto = isLight ? isWhitePhoto : isBlackPhoto;
        const sw = src.naturalWidth || src.width;
        const sh = src.naturalHeight || src.height;
        const baseMin = Math.min(sw, sh);
        const cropFrac = isPhoto ? (isLight ? 0.66 : 0.56) : 0.62;
        const cw = Math.max(16, Math.round(baseMin * cropFrac));
        const maxX = Math.max(0, sw - cw);
        const maxY = Math.max(0, sh - cw);

        let u, v, sym;
        if (isLight) {
          u = halton(wIdx + 3, 2);
          v = halton(wIdx + 3, 3);
          sym = (r * 3 + c * 5 + wIdx) & 7;
          wIdx++;
        } else {
          u = halton(bIdx + 7, 2);
          v = halton(bIdx + 7, 3);
          sym = (r * 5 + c * 3 + bIdx + 2) & 7;
          bIdx++;
        }

        const ox = Math.round(u * maxX);
        const oy = Math.round(v * maxY);
        const dx = c * sq;
        const dy = r * sq;

        // Unique 90-degree rotation + optional mirror per square (8 dihedral symmetries)
        ctx.save();
        ctx.beginPath();
        ctx.rect(dx, dy, sq, sq);
        ctx.clip();
        ctx.translate(dx + sq * 0.5, dy + sq * 0.5);
        if (sym >= 4) ctx.scale(-1, 1);
        ctx.rotate((sym & 3) * (Math.PI * 0.5));
        ctx.drawImage(src, ox, oy, cw, cw, -sq * 0.5, -sq * 0.5, sq, sq);
        ctx.restore();

        // Crisp flush 1px inner micro-seam for razor-straight 90-degree grid separation
        ctx.strokeStyle = isLight ? 'rgba(42,30,18,0.11)' : 'rgba(12,8,6,0.20)';
        ctx.lineWidth = 1;
        ctx.strokeRect(dx + 0.5, dy + 0.5, sq - 1, sq - 1);
      }
    }

    return canvas.toDataURL('image/jpeg', BAKE_JPEG_QUALITY);
  }

  function loadImage(url, useCors) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      if (useCors && !/^data:/i.test(url)) img.crossOrigin = 'anonymous';
      img.decoding = 'async';
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error('Failed to load image'));
      img.src = url;
    });
  }

  /* --- Stylesheet injection (GM_addStyle + open Shadow DOM) ---------------- */

  function applyMainStyle(css) {
    if (mainStyleEl && mainStyleEl.isConnected) {
      if (mainStyleEl.textContent !== css) mainStyleEl.textContent = css;
      return;
    }

    if (typeof GM_addStyle === 'function') {
      try {
        const el = GM_addStyle(css);
        if (el && el.nodeType === 1) {
          el.setAttribute(STYLE_ATTR, '1');
          mainStyleEl = el;
          return;
        }
      } catch (_) {
        // Fall through to standard <style> injection
      }
    }

    const parent = document.head || document.documentElement;
    if (!parent) return;
    const style = document.createElement('style');
    style.setAttribute(STYLE_ATTR, '1');
    style.textContent = css;
    parent.appendChild(style);
    mainStyleEl = style;
  }

  function injectShadowRoot(host) {
    if (!host || !host.shadowRoot || !currentCss) return;
    const sr = host.shadowRoot;
    const isBoardHost = BOARD_TAGS.has(host.tagName);
    const hasBoardInside = isBoardHost || !!sr.querySelector('wc-chess-board, chess-board, .board');
    if (hasBoardInside) {
      let st = sr.querySelector('style[' + STYLE_ATTR + ']');
      if (!st) {
        st = document.createElement('style');
        st.setAttribute(STYLE_ATTR, '1');
        sr.appendChild(st);
      }
      if (st.textContent !== currentCss) st.textContent = currentCss;
      shadowStyleEls.add(st);
    }

    // Recurse into nested custom elements inside open shadow root
    const nested = sr.querySelectorAll('wc-chess-board, chess-board');
    for (let i = 0; i < nested.length; i++) {
      if (nested[i].shadowRoot) injectShadowRoot(nested[i]);
    }
  }

  function scanTreeForShadows(root) {
    if (!root || !currentCss) return;
    if (root.nodeType === 1) {
      if (root.shadowRoot) injectShadowRoot(root);
      if (typeof root.querySelectorAll !== 'function') return;
    }
    const directBoards = root.querySelectorAll
      ? root.querySelectorAll('wc-chess-board, chess-board')
      : [];
    for (let i = 0; i < directBoards.length; i++) {
      if (directBoards[i].shadowRoot) injectShadowRoot(directBoards[i]);
    }
  }

  function fullShadowSweep() {
    if (!document.documentElement || !currentCss) return;
    // Prune disconnected shadow styles
    for (const st of shadowStyleEls) {
      if (!st.isConnected) shadowStyleEls.delete(st);
      else if (st.textContent !== currentCss) st.textContent = currentCss;
    }
    // Check known board web components first
    scanTreeForShadows(document);
    // Check any custom-element hosts (tag containing '-') that expose open Shadow DOM
    const walker = document.createTreeWalker(document.documentElement, NodeFilter.SHOW_ELEMENT);
    let node = walker.nextNode();
    while (node) {
      if (node.shadowRoot && node.tagName.indexOf('-') !== -1) {
        injectShadowRoot(node);
      }
      node = walker.nextNode();
    }
  }

  function isPieceDragging() {
    if (document.querySelector('.piece.dragging')) return true;
    for (const st of shadowStyleEls) {
      const root = st.getRootNode && st.getRootNode();
      if (root && root.querySelector && root.querySelector('.piece.dragging')) return true;
    }
    return false;
  }

  function flushPendingScan() {
    throttleTimer = null;
    if (!currentCss) return;

    // Defer DOM/Shadow DOM updates while user is actively dragging a piece
    if (isPieceDragging()) {
      scheduleScan(null);
      return;
    }

    applyMainStyle(currentCss);

    if (pendingRoots.has(document)) {
      pendingRoots.clear();
      fullShadowSweep();
      return;
    }

    const batch = Array.from(pendingRoots);
    pendingRoots.clear();
    for (let i = 0; i < batch.length; i++) {
      const node = batch[i];
      if (!node || !node.isConnected) continue;
      scanTreeForShadows(node);
      if (node.tagName && node.tagName.indexOf('-') !== -1 && node.shadowRoot) {
        injectShadowRoot(node);
      }
    }
  }

  function scheduleScan(root) {
    if (root) pendingRoots.add(root);
    if (throttleTimer !== null) return;
    throttleTimer = window.setTimeout(flushPendingScan, THROTTLE_MS);
  }

  function commitBoardUrl(boardUrl) {
    currentCss = buildStylesheet(boardUrl);
    if (isPieceDragging()) {
      scheduleScan(document);
      return;
    }
    applyMainStyle(currentCss);
    for (const st of shadowStyleEls) {
      if (st.isConnected) st.textContent = currentCss;
      else shadowStyleEls.delete(st);
    }
    scheduleScan(document);
  }

  /* --- Board resolution pipeline ------------------------------------------ */

  async function resolveBoardImage() {
    const customFull = sanitizeImageUrl(RICE_BOARD_URL);
    const customWhite = sanitizeImageUrl(WHITE_RICE_TEXTURE_URL);
    const customBlack = sanitizeImageUrl(BLACK_RICE_TEXTURE_URL);

    // 1. Direct full 8x8 board URL
    if (customFull) {
      commitBoardUrl(customFull);
      try {
        await loadImage(customFull, false);
        return;
      } catch (_) {
        console.warn('[Rice Board] RICE_BOARD_URL failed to load; falling back to built-in rice board.');
      }
    }

    // 2. Check sessionStorage cache for pre-baked raster JPEG
    const embedded = USE_EMBEDDED_TEXTURES ? getEmbeddedTextures() : { white: '', black: '' };
    const effectiveWhite = customWhite || embedded.white;
    const effectiveBlack = customBlack || embedded.black;

    const cacheSig = hashString(
      [
        BAKE_SIZE,
        BAKE_JPEG_QUALITY,
        customWhite ? 'cw:' + customWhite : (USE_EMBEDDED_TEXTURES ? 'ew1' : 'pw1'),
        customBlack ? 'cb:' + customBlack : (USE_EMBEDDED_TEXTURES ? 'eb1' : 'pb1')
      ].join('|')
    );
    const cacheKey = CACHE_PREFIX + cacheSig;

    const cached = safeSessionGet(cacheKey);
    if (cached && sanitizeImageUrl(cached)) {
      commitBoardUrl(cached);
      return;
    }

    // 3. Load photo tiles (custom URLs or embedded macro textures), falling back to procedural swatches
    let whiteSrc = null;
    let blackSrc = null;
    let isWhitePhoto = false;
    let isBlackPhoto = false;

    const tasks = [];
    if (effectiveWhite) {
      tasks.push(
        loadImage(effectiveWhite, true)
          .then((img) => { whiteSrc = img; isWhitePhoto = true; })
          .catch(() => {
            if (customWhite && embedded.white) {
              console.warn('[Rice Board] WHITE_RICE_TEXTURE_URL blocked/failed (check CORS); using embedded texture.');
              return loadImage(embedded.white, false).then((img) => { whiteSrc = img; isWhitePhoto = true; }).catch(() => {});
            }
          })
      );
    }
    if (effectiveBlack) {
      tasks.push(
        loadImage(effectiveBlack, true)
          .then((img) => { blackSrc = img; isBlackPhoto = true; })
          .catch(() => {
            if (customBlack && embedded.black) {
              console.warn('[Rice Board] BLACK_RICE_TEXTURE_URL blocked/failed (check CORS); using embedded texture.');
              return loadImage(embedded.black, false).then((img) => { blackSrc = img; isBlackPhoto = true; }).catch(() => {});
            }
          })
      );
    }

    if (tasks.length) await Promise.all(tasks);

    // Ensure document exists to create offscreen <canvas>
    if (!document.createElement) return;

    if (!whiteSrc) { whiteSrc = createProceduralSwatch(true); isWhitePhoto = false; }
    if (!blackSrc) { blackSrc = createProceduralSwatch(false); isBlackPhoto = false; }

    let bakedDataUrl = '';
    try {
      bakedDataUrl = bakeBoardFromSources(whiteSrc, blackSrc, isWhitePhoto, isBlackPhoto);
    } catch (_) {
      // Canvas tainted by non-CORS external texture -> clean fallback to procedural
      console.warn('[Rice Board] External texture lacked CORS permission; baking procedural rice fallback.');
      bakedDataUrl = bakeBoardFromSources(
        createProceduralSwatch(true),
        createProceduralSwatch(false),
        false,
        false
      );
    }

    safeSessionSet(cacheKey, bakedDataUrl);
    commitBoardUrl(bakedDataUrl);
  }

  /* --- Lightweight MutationObserver & SPA history hooks -------------------- */

  function startObserver() {
    if (observer || !document.documentElement) return;
    // Observe childList ONLY (never attributes!) so 120fps piece transform dragging fires 0 callbacks
    observer = new MutationObserver((mutations) => {
      for (let i = 0; i < mutations.length; i++) {
        const added = mutations[i].addedNodes;
        for (let j = 0; j < added.length; j++) {
          const n = added[j];
          if (n.nodeType !== 1) continue;
          const tag = n.tagName;
          if (
            BOARD_TAGS.has(tag) ||
            tag.indexOf('-') !== -1 ||
            (n.classList && n.classList.contains('board')) ||
            (n.childElementCount > 0 && n.querySelector && n.querySelector('wc-chess-board, chess-board'))
          ) {
            scheduleScan(n);
          }
        }
      }
    });
    observer.observe(document.documentElement, { childList: true, subtree: true });
  }

  function hookSpaNavigation() {
    const origPush = history.pushState;
    const origReplace = history.replaceState;
    if (typeof origPush === 'function') {
      history.pushState = function () {
        const res = origPush.apply(this, arguments);
        scheduleScan(document);
        return res;
      };
    }
    if (typeof origReplace === 'function') {
      history.replaceState = function () {
        const res = origReplace.apply(this, arguments);
        scheduleScan(document);
        return res;
      };
    }
    window.addEventListener('popstate', () => scheduleScan(document), { passive: true });
    window.addEventListener('hashchange', () => scheduleScan(document), { passive: true });
  }

  function init() {
    hookSpaNavigation();
    resolveBoardImage();

    if (document.documentElement) {
      startObserver();
    } else {
      window.addEventListener('DOMContentLoaded', startObserver, { once: true });
    }

    if (document.readyState === 'loading') {
      window.addEventListener('DOMContentLoaded', () => scheduleScan(document), { once: true });
    } else {
      scheduleScan(document);
    }
  }

  init();

  /* =========================================================================
   * EMBEDDED 384x384 PHOTOREALISTIC RICE TEXTURES (WHITE JASMINE & BLACK WILD)
   * Baked into a unique 64-square rotated/offset raster JPEG once per session.
   * ========================================================================= */

  function getEmbeddedTextures() {
    return {
      white: 'data:image/jpeg;base64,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',
      black: 'data:image/jpeg;base64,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'
    };
  }
})();
