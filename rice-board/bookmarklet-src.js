// Readable source for the self-contained Chess.com Rice Board ON/OFF toggle bookmarklet.
// Built into single-line URI-safe bookmarklets via: node rice-board/build.mjs
(function () {
  if (window.__ccRiceBoardOff) {
    window.__ccRiceBoardOff();
    return;
  }

  var RICE_BOARD_URL = '';
  var WHITE_RICE_TEXTURE_URL = '';
  var BLACK_RICE_TEXTURE_URL = '';

  var BOARD_SZ = 768;
  var SQ = 96;
  var TILE = 256;
  var THROTTLE = 250;
  var CACHE_PFX = 'cc_rice_board_jpg_v1|';
  var STYLE_ID = 'cc-rice-board-style';
  var SH_ATTR = 'data-cc-rice-board';
  var SH_VER = 'data-cc-rice-v';
  var HOST_SEL = 'wc-chess-board,chess-board,.board';
  var DATA_RE = /^data:image\/(?:png|jpe?g|webp|avif);base64,[A-Za-z0-9+/=\s]+$/i;
  var CTRL_RE = /[\u0000-\u001F\u007F]/;

  function toast(msg) {
    var host = document.body || document.documentElement;
    if (!host) return;
    var old = document.getElementById('cc-rice-toast');
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var el = document.createElement('div');
    el.id = 'cc-rice-toast';
    el.textContent = msg;
    el.style.cssText = 'position:fixed;right:14px;bottom:14px;z-index:2147483647;padding:7px 13px;border-radius:8px;font:600 12px/1.2 system-ui,-apple-system,sans-serif;color:rgb(252,246,232);background:rgb(32,25,19);border:1px solid rgb(186,162,126);pointer-events:none;opacity:1;transition:opacity 0.25s ease';
    host.appendChild(el);
    setTimeout(function () { el.style.opacity = '0'; }, 1050);
    setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 1350);
  }

  function validUrl(raw, lbl) {
    if (typeof raw !== 'string') return '';
    var s = raw.trim();
    if (!s || CTRL_RE.test(s)) return '';
    if (/^data:/i.test(s)) {
      var c = s.replace(/\s+/g, '');
      if (DATA_RE.test(c)) return c;
      if (lbl) console.warn('[Rice Board] Rejected data URI in ' + lbl);
      return '';
    }
    try {
      var u = new URL(s, location.href);
      if (u.protocol === 'https:' || u.protocol === 'http:') return u.href;
      if (lbl) console.warn('[Rice Board] Rejected protocol in ' + lbl + ': ' + u.protocol);
    } catch (_) {
      if (lbl) console.warn('[Rice Board] Invalid URL in ' + lbl);
    }
    return '';
  }

  function escCss(u) {
    return u.replace(/[\u0000-\u001F\u007F]/g, '').replace(/([\\"'()])/g, '\\$1');
  }

  function hashStr(s) {
    var h = 2166136261 >>> 0;
    for (var i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619) >>> 0;
    }
    return h.toString(36);
  }

  function getCache(k) {
    try {
      var v = sessionStorage.getItem(k);
      if (v && v.indexOf('data:image/jpeg;base64,') === 0) return validUrl(v, '');
    } catch (_) {}
    return '';
  }

  function setCache(k, v) {
    try {
      sessionStorage.setItem(k, v);
    } catch (_) {
      try {
        var del = [];
        for (var i = 0; i < sessionStorage.length; i++) {
          var sk = sessionStorage.key(i);
          if (sk && sk.indexOf('cc_rice_board_jpg_') === 0 && sk !== k) del.push(sk);
        }
        for (var j = 0; j < del.length; j++) sessionStorage.removeItem(del[j]);
        sessionStorage.setItem(k, v);
      } catch (__) {}
    }
  }

  function mkRng(seed) {
    var a = seed >>> 0;
    return function () {
      a = (a + 1831565813) >>> 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function clamp(v) {
    return v < 0 ? 0 : v > 255 ? 255 : v | 0;
  }

  function mkCvs(w, h) {
    var c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    return c;
  }

  function stamp(ctx, sz, x, y, m, fn) {
    var dx = [0];
    var dy = [0];
    if (x < m) dx.push(sz);
    if (x > sz - m) dx.push(-sz);
    if (y < m) dy.push(sz);
    if (y > sz - m) dy.push(-sz);
    for (var ix = 0; ix < dx.length; ix++) {
      for (var iy = 0; iy < dy.length; iy++) {
        ctx.save();
        ctx.translate(x + dx[ix], y + dy[iy]);
        fn(ctx);
        ctx.restore();
      }
    }
  }

  function jasmineTile(sz) {
    var c = mkCvs(sz, sz);
    var ctx = c.getContext('2d', { alpha: false });
    var rng = mkRng(1245795149);
    ctx.fillStyle = 'rgb(197,185,160)';
    ctx.fillRect(0, 0, sz, sz);
    for (var s = 0; s < 560; s++) {
      ctx.fillStyle = (s & 1) ? 'rgba(138,123,98,0.24)' : 'rgba(236,227,207,0.20)';
      var r = 0.8 + rng() * 1.9;
      ctx.fillRect(rng() * sz, rng() * sz, r, r);
    }
    var layers = [
      [215, 216, 206, 184, 184, 172, 148, 0.28, 0.26, 0.15],
      [235, 238, 230, 211, 206, 195, 171, 0.44, 0.32, 0.30],
      [265, 252, 248, 236, 224, 215, 193, 0.62, 0.36, 0.45]
    ];
    for (var li = 0; li < layers.length; li++) {
      var L = layers[li];
      for (var i = 0; i < L[0]; i++) {
        var x = rng() * sz;
        var y = rng() * sz;
        var ang = rng() * 6.283185;
        var len = 14 + rng() * 6.2;
        var hl = len * 0.5;
        var w = len * (0.195 + rng() * 0.045);
        var bend = (rng() - 0.5) * 1.6;
        var j = ((rng() - 0.5) * 14) | 0;
        var wm = ((rng() - 0.5) * 6) | 0;
        var chk = rng() < L[9];
        var chkX = (rng() - 0.5) * hl * 0.65;
        var cT = 'rgb(' + clamp(L[1] + j) + ',' + clamp(L[2] + j + wm * 0.4) + ',' + clamp(L[3] + j - wm) + ')';
        var cB = 'rgb(' + clamp(L[4] + j) + ',' + clamp(L[5] + j + wm * 0.4) + ',' + clamp(L[6] + j - wm) + ')';
        stamp(ctx, sz, x, y, hl + 4, function (g) {
          g.save();
          g.translate(1.15, 1.35);
          g.rotate(ang);
          g.beginPath();
          g.moveTo(-hl, 0);
          g.bezierCurveTo(-hl * 0.64, -w, hl * 0.64, -w * 0.94, hl, bend);
          g.bezierCurveTo(hl * 0.64, w * 0.98, -hl * 0.64, w, -hl, 0);
          g.fillStyle = 'rgba(98,84,62,' + L[8] + ')';
          g.fill();
          g.restore();
          g.rotate(ang);
          g.beginPath();
          g.moveTo(-hl, 0);
          g.bezierCurveTo(-hl * 0.64, -w, hl * 0.64, -w * 0.92, hl, bend);
          g.bezierCurveTo(hl * 0.64, w * 0.96, -hl * 0.64, w, -hl, 0);
          g.closePath();
          var gr = g.createLinearGradient(0, -w, 0, w);
          gr.addColorStop(0, cT);
          gr.addColorStop(0.58, cT);
          gr.addColorStop(1, cB);
          g.fillStyle = gr;
          g.fill();
          g.beginPath();
          g.ellipse(0, -w * 0.28 + bend * 0.15, hl * 0.64, w * 0.30, 0, 0, 6.283185);
          g.fillStyle = 'rgba(255,254,248,' + L[7] + ')';
          g.fill();
          if (chk) {
            g.beginPath();
            g.ellipse(chkX, w * 0.08, hl * 0.24, w * 0.24, 0, 0, 6.283185);
            g.fillStyle = 'rgba(255,252,242,0.38)';
            g.fill();
          }
          g.strokeStyle = 'rgba(130,114,88,0.20)';
          g.lineWidth = 0.55;
          g.stroke();
        });
      }
    }
    return c;
  }

  function wildTile(sz) {
    var c = mkCvs(sz, sz);
    var ctx = c.getContext('2d', { alpha: false });
    var rng = mkRng(1464421444);
    ctx.fillStyle = 'rgb(34,28,23)';
    ctx.fillRect(0, 0, sz, sz);
    for (var s = 0; s < 520; s++) {
      ctx.fillStyle = (s & 1) ? 'rgba(18,14,11,0.36)' : 'rgba(82,66,51,0.24)';
      var r = 0.8 + rng() * 2;
      ctx.fillRect(rng() * sz, rng() * sz, r, r);
    }
    var layers = [
      [210, 0, 0.40, 0.16, 0.14],
      [230, 15, 0.46, 0.24, 0.22],
      [265, 30, 0.52, 0.32, 0.30]
    ];
    for (var li = 0; li < layers.length; li++) {
      var L = layers[li];
      var lf = L[1];
      for (var i = 0; i < L[0]; i++) {
        var x = rng() * sz;
        var y = rng() * sz;
        var ang = rng() * 6.283185;
        var len = 22 + rng() * 11.5;
        var hl = len * 0.5;
        var w = 1.95 + rng() * 0.82;
        var bend = (rng() - 0.5) * 2.3;
        var roll = rng();
        var j = ((rng() - 0.5) * 14) | 0;
        var sp = rng() < L[4];
        var sp0 = -hl * (0.28 + rng() * 0.34);
        var sp1 = hl * (0.22 + rng() * 0.38);
        var rT, gT, bT, rB, gB, bB;
        if (roll < 0.085) {
          rT = 136 + lf * 0.7 + j; gT = 109 + lf * 0.55 + j; bT = 80 + lf * 0.4 + j;
          rB = 88 + lf * 0.45 + j; gB = 69 + lf * 0.35 + j; bB = 49 + lf * 0.25 + j;
        } else if (roll < 0.24) {
          rT = 92 + lf * 0.75 + j; gT = 74 + lf * 0.6 + j; bT = 57 + lf * 0.45 + j;
          rB = 56 + lf * 0.45 + j; gB = 45 + lf * 0.35 + j; bB = 35 + lf * 0.25 + j;
        } else {
          rT = 62 + lf + j; gT = 53 + lf * 0.88 + j; bT = 46 + lf * 0.76 + j;
          rB = 37 + lf * 0.55 + j; gB = 31 + lf * 0.48 + j; bB = 27 + lf * 0.42 + j;
        }
        var cT = 'rgb(' + clamp(rT) + ',' + clamp(gT) + ',' + clamp(bT) + ')';
        var cB = 'rgb(' + clamp(rB) + ',' + clamp(gB) + ',' + clamp(bB) + ')';
        stamp(ctx, sz, x, y, hl + 4, function (g) {
          g.save();
          g.translate(1.1, 1.3);
          g.rotate(ang);
          g.beginPath();
          g.moveTo(-hl, 0);
          g.quadraticCurveTo(0, -w * 1.25 + bend, hl, 0);
          g.quadraticCurveTo(0, w * 1.25 + bend, -hl, 0);
          g.fillStyle = 'rgba(10,8,6,' + L[2] + ')';
          g.fill();
          g.restore();
          g.rotate(ang);
          g.beginPath();
          g.moveTo(-hl, 0);
          g.bezierCurveTo(-hl * 0.58, -w + bend * 0.5, hl * 0.58, -w + bend * 0.5, hl, 0);
          g.bezierCurveTo(hl * 0.58, w + bend * 0.5, -hl * 0.58, w + bend * 0.5, -hl, 0);
          g.closePath();
          var gr = g.createLinearGradient(0, -w, 0, w);
          gr.addColorStop(0, cT);
          gr.addColorStop(0.55, cT);
          gr.addColorStop(1, cB);
          g.fillStyle = gr;
          g.fill();
          g.beginPath();
          g.moveTo(-hl * 0.72, -w * 0.24 + bend * 0.2);
          g.quadraticCurveTo(0, -w * 0.46 + bend * 0.42, hl * 0.72, -w * 0.22 + bend * 0.2);
          g.strokeStyle = 'rgba(196,175,148,' + L[3] + ')';
          g.lineWidth = 0.65;
          g.stroke();
          if (sp) {
            g.beginPath();
            g.moveTo(sp0, bend * 0.22);
            g.quadraticCurveTo((sp0 + sp1) * 0.5, bend * 0.42 + w * 0.08, sp1, bend * 0.22);
            g.strokeStyle = 'rgba(182,149,108,0.52)';
            g.lineWidth = 0.85;
            g.stroke();
          }
          g.strokeStyle = 'rgba(20,15,12,0.36)';
          g.lineWidth = 0.5;
          g.stroke();
        });
      }
    }
    return c;
  }

  function wrap2x2(src, tsz) {
    var sh = mkCvs(tsz * 2, tsz * 2);
    var ctx = sh.getContext('2d', { alpha: false });
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(src, 0, 0, tsz, tsz);
    ctx.drawImage(src, tsz, 0, tsz, tsz);
    ctx.drawImage(src, 0, tsz, tsz, tsz);
    ctx.drawImage(src, tsz, tsz, tsz, tsz);
    return sh;
  }

  function bakeJpeg(lSrc, dSrc, lRatio, dRatio) {
    var lT = lSrc.width === TILE && lSrc.height === TILE ? TILE : 384;
    var dT = dSrc.width === TILE && dSrc.height === TILE ? TILE : 384;
    var lSh = wrap2x2(lSrc, lT);
    var dSh = wrap2x2(dSrc, dT);
    var b = mkCvs(BOARD_SZ, BOARD_SZ);
    var ctx = b.getContext('2d', { alpha: false });
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    var lC = Math.max(64, Math.min(lT, Math.round(lT * lRatio)));
    var dC = Math.max(64, Math.min(dT, Math.round(dT * dRatio)));
    for (var r = 0; r < 8; r++) {
      for (var c = 0; c < 8; c++) {
        var idx = r * 8 + c;
        var lt = ((r + c) & 1) === 0;
        var tsz = lt ? lT : dT;
        var csz = lt ? lC : dC;
        var ox = (lt ? (idx * 71 + r * 37 + c * 19) : (idx * 89 + r * 53 + c * 29)) % tsz;
        var oy = (lt ? (idx * 107 + r * 23 + c * 61) : (idx * 131 + r * 41 + c * 73)) % tsz;
        var rot = (r * 3 + c * 5 + (idx >> 1)) & 3;
        var flip = ((r * 7 + c * 11) % 3) === 0;
        var dx = c * SQ;
        var dy = r * SQ;
        ctx.save();
        ctx.beginPath();
        ctx.rect(dx, dy, SQ, SQ);
        ctx.clip();
        ctx.translate(dx + 48, dy + 48);
        if (rot) ctx.rotate(rot * 1.5707963);
        if (flip) ctx.scale(-1, 1);
        ctx.drawImage(lt ? lSh : dSh, ox, oy, csz, csz, -48, -48, SQ, SQ);
        ctx.restore();
      }
    }
    ctx.fillStyle = 'rgba(28,21,16,0.20)';
    for (var k = 1; k < 8; k++) {
      var p = k * SQ;
      ctx.fillRect(p - 0.5, 0, 1, BOARD_SZ);
      ctx.fillRect(0, p - 0.5, BOARD_SZ, 1);
    }
    return b.toDataURL('image/jpeg', 0.86);
  }

  function builtinJpeg() {
    var k = CACHE_PFX + 'builtin';
    var hit = getCache(k);
    if (hit) return hit;
    var j = bakeJpeg(jasmineTile(TILE), wildTile(TILE), 0.48, 0.54);
    setCache(k, j);
    return j;
  }

  function loadImg(u) {
    return new Promise(function (res, rej) {
      var im = new Image();
      im.crossOrigin = 'anonymous';
      im.onload = function () { im.naturalWidth > 0 ? res(im) : rej(new Error('empty')); };
      im.onerror = function () { rej(new Error('load')); };
      im.src = u;
    });
  }

  function pieceSel(pfx, isShadow) {
    var list = ['p', 'n', 'b', 'r', 'q', 'k'];
    var scopes = isShadow ? [''] : ['wc-chess-board ', 'chess-board ', '.board '];
    var out = [];
    for (var s = 0; s < scopes.length; s++) {
      for (var i = 0; i < list.length; i++) {
        out.push(scopes[s] + '.piece.' + pfx + list[i]);
      }
    }
    return out.join(',');
  }

  function sc(sel, isShadow) {
    return isShadow ? sel : 'wc-chess-board ' + sel + ',chess-board ' + sel + ',.board ' + sel;
  }

  function buildCss(url, isShadow) {
    var e = escCss(url);
    var bSel = isShadow
      ? ':host,:host(wc-chess-board),:host(chess-board),wc-chess-board,chess-board,.board:not(.leaderboard):not(.scoreboard):not(.message-board):not(.dashboard),.board-background,[part="board"]'
      : 'wc-chess-board,chess-board,wc-chess-board::part(board),chess-board::part(board),.board:not(.leaderboard):not(.scoreboard):not(.message-board):not(.dashboard),wc-chess-board .board,chess-board .board,.board-layout-chessboard .board,[id="board-single"],[id="board-analysis"],[id="board-daily-puzzle"],[id="board-play-computer"],[id="board-vs-personalities"]';
    return (isShadow ? ':host' : ':root') + '{--cc-rice-board-img:url("' + e + '");--theme-board-style-image:var(--cc-rice-board-img)!important}' +
      bSel + '{background-image:var(--cc-rice-board-img)!important;background-size:100% 100%!important;background-position:0 0!important;background-repeat:no-repeat!important;background-color:rgb(222,212,190)!important}' +
      pieceSel('w', isShadow) + '{filter:sepia(0.18) saturate(0.9) brightness(1.05) contrast(1.16)!important}' +
      pieceSel('b', isShadow) + '{filter:sepia(0.22) saturate(0.78) brightness(1.14) contrast(1.14)!important}' +
      sc('svg.coordinates text', isShadow) + '{paint-order:stroke fill!important;stroke-linejoin:round!important;stroke-linecap:round!important;stroke-width:0.28em!important;font-weight:700!important;text-shadow:none!important;filter:none!important}' +
      sc('svg.coordinates text.coordinate-dark', isShadow) + '{fill:rgb(32,24,18)!important;stroke:rgb(251,245,230)!important}' +
      sc('svg.coordinates text.coordinate-light', isShadow) + ',' +
      sc('svg.coordinates text.coordinate-grey', isShadow) + ',' +
      sc('svg.coordinates.outside text', isShadow) + ',' +
      sc('svg.coordinates text:not(.coordinate-light):not(.coordinate-dark)', isShadow) + '{fill:rgb(252,246,232)!important;stroke:rgb(26,20,15)!important}' +
      sc('.coordinate-light:not(text)', isShadow) + '{color:rgb(252,246,232)!important;-webkit-text-stroke:0.22em rgb(26,20,15)!important;paint-order:stroke fill!important;font-weight:700!important;text-shadow:none!important;filter:none!important}' +
      sc('.coordinate-dark:not(text)', isShadow) + '{color:rgb(32,24,18)!important;-webkit-text-stroke:0.22em rgb(251,245,230)!important;paint-order:stroke fill!important;font-weight:700!important;text-shadow:none!important;filter:none!important}';
  }

  var alive = true;
  var curCss = '';
  var curShCss = '';
  var ver = 0;
  var docEl = null;
  var pendDoc = false;
  var pendScan = false;
  var tmr = 0;
  var dragTmr = 0;
  var lastScan = 0;
  var roots = [];
  var rootSet = new WeakSet();
  var obs = null;

  function isDragging() {
    if (document.querySelector('.piece.dragging')) return true;
    for (var i = roots.length - 1; i >= 0; i--) {
      var sr = roots[i];
      if (!sr.host || !sr.host.isConnected) { roots.splice(i, 1); continue; }
      if (sr.querySelector('.piece.dragging')) return true;
    }
    return false;
  }

  function applyDoc() {
    if (!alive || !curCss) return;
    if (docEl && docEl.isConnected) {
      if (docEl.textContent !== curCss) docEl.textContent = curCss;
      return;
    }
    var tgt = document.head || document.documentElement;
    if (!tgt) return;
    var el = document.getElementById(STYLE_ID);
    if (!el) {
      el = document.createElement('style');
      el.id = STYLE_ID;
      tgt.appendChild(el);
    }
    el.textContent = curCss;
    docEl = el;
  }

  function applySh(sr) {
    if (!alive || !sr || !curShCss) return;
    if (!rootSet.has(sr)) {
      rootSet.add(sr);
      roots.push(sr);
      if (obs) { try { obs.observe(sr, { childList: true, subtree: true }); } catch (_) {} }
    }
    var vs = String(ver);
    var st = sr.querySelector('style[' + SH_ATTR + '="1"]');
    if (st) {
      if (st.getAttribute(SH_VER) !== vs) {
        st.textContent = curShCss;
        st.setAttribute(SH_VER, vs);
      }
      return;
    }
    st = document.createElement('style');
    st.setAttribute(SH_ATTR, '1');
    st.setAttribute(SH_VER, vs);
    st.textContent = curShCss;
    sr.appendChild(st);
  }

  function scan(root) {
    if (!root || typeof root.querySelectorAll !== 'function') return;
    if (root.shadowRoot) { applySh(root.shadowRoot); scan(root.shadowRoot); }
    var els = root.querySelectorAll(HOST_SEL + ',[class*="board"],chess-board-wrapper,wc-chess-board-layout');
    for (var i = 0; i < els.length; i++) {
      if (els[i].shadowRoot) { applySh(els[i].shadowRoot); scan(els[i].shadowRoot); }
    }
  }

  function sync(forceDoc) {
    if (!alive) return;
    if (isDragging()) {
      pendScan = true;
      if (forceDoc) pendDoc = true;
      return;
    }
    lastScan = Date.now();
    pendScan = false;
    if (forceDoc || pendDoc || !docEl || !docEl.isConnected) {
      pendDoc = false;
      applyDoc();
    }
    for (var i = roots.length - 1; i >= 0; i--) {
      var sr = roots[i];
      if (!sr.host || !sr.host.isConnected) roots.splice(i, 1);
      else applySh(sr);
    }
    scan(document);
  }

  function sched(forceDoc) {
    if (!alive) return;
    if (forceDoc) pendDoc = true;
    pendScan = true;
    if (tmr) return;
    var gap = Date.now() - lastScan;
    tmr = setTimeout(function () {
      tmr = 0;
      if (alive && (pendScan || pendDoc)) sync(pendDoc);
    }, gap >= THROTTLE ? 0 : THROTTLE - gap);
  }

  function setUrl(u, now) {
    if (!alive || !u) return;
    curCss = buildCss(u, false);
    curShCss = buildCss(u, true);
    ver++;
    if (now && !isDragging()) {
      applyDoc();
      sync(false);
    } else {
      sched(true);
    }
  }

  function isRel(n) {
    if (!n || n.nodeType !== 1) return false;
    var t = n.tagName;
    if (t === 'WC-CHESS-BOARD' || t === 'CHESS-BOARD' || n.shadowRoot) return true;
    if (n.classList && n.classList.contains('board')) return true;
    if (t && t.indexOf('-') !== -1) return true;
    return n.childElementCount > 0 && !!n.querySelector(HOST_SEL);
  }

  obs = new MutationObserver(function (ms) {
    if (pendScan || !alive) return;
    for (var i = 0; i < ms.length; i++) {
      var ad = ms[i].addedNodes;
      for (var j = 0; j < ad.length; j++) {
        if (isRel(ad[j])) { sched(false); return; }
      }
    }
  });
  obs.observe(document, { childList: true, subtree: true });

  var origPush = history.pushState;
  var origRep = history.replaceState;
  var wrappedPush = null;
  var wrappedRep = null;
  if (typeof origPush === 'function') {
    wrappedPush = function () { var r = origPush.apply(this, arguments); sched(false); return r; };
    history.pushState = wrappedPush;
  }
  if (typeof origRep === 'function') {
    wrappedRep = function () { var r = origRep.apply(this, arguments); sched(false); return r; };
    history.replaceState = wrappedRep;
  }

  function onNav() { sched(false); }
  function onUp() {
    if (!pendScan && !pendDoc) return;
    if (dragTmr) clearTimeout(dragTmr);
    dragTmr = setTimeout(function () {
      dragTmr = 0;
      if (alive && (pendScan || pendDoc)) sched(pendDoc);
    }, 40);
  }

  window.addEventListener('popstate', onNav, { passive: true });
  window.addEventListener('hashchange', onNav, { passive: true });
  window.addEventListener('pointerup', onUp, { passive: true });
  window.addEventListener('pointercancel', onUp, { passive: true });
  window.addEventListener('mouseup', onUp, { passive: true });
  window.addEventListener('touchend', onUp, { passive: true });

  window.__ccRiceBoardOff = function () {
    alive = false;
    if (tmr) { clearTimeout(tmr); tmr = 0; }
    if (dragTmr) { clearTimeout(dragTmr); dragTmr = 0; }
    if (obs) { obs.disconnect(); obs = null; }
    if (wrappedPush && history.pushState === wrappedPush) history.pushState = origPush;
    if (wrappedRep && history.replaceState === wrappedRep) history.replaceState = origRep;
    window.removeEventListener('popstate', onNav);
    window.removeEventListener('hashchange', onNav);
    window.removeEventListener('pointerup', onUp);
    window.removeEventListener('pointercancel', onUp);
    window.removeEventListener('mouseup', onUp);
    window.removeEventListener('touchend', onUp);
    if (docEl && docEl.parentNode) docEl.parentNode.removeChild(docEl);
    var stray = document.getElementById(STYLE_ID);
    if (stray && stray.parentNode) stray.parentNode.removeChild(stray);
    for (var i = 0; i < roots.length; i++) {
      var st = roots[i].querySelector('style[' + SH_ATTR + '="1"]');
      if (st && st.parentNode) st.parentNode.removeChild(st);
    }
    roots.length = 0;
    delete window.__ccRiceBoardOff;
    toast('Rice Board: OFF');
  };

  var fu = validUrl(RICE_BOARD_URL, 'RICE_BOARD_URL');
  var wu = validUrl(WHITE_RICE_TEXTURE_URL, 'WHITE_RICE_TEXTURE_URL');
  var bu = validUrl(BLACK_RICE_TEXTURE_URL, 'BLACK_RICE_TEXTURE_URL');

  if (fu) {
    setUrl(fu, true);
  } else if (wu || bu) {
    var pk = CACHE_PFX + 'tex_' + hashStr(wu + '|' + bu);
    var hit = getCache(pk);
    if (hit) {
      setUrl(hit, true);
    } else {
      setUrl(builtinJpeg(), true);
      Promise.all([
        wu ? loadImg(wu).catch(function () { console.warn('[Rice Board] WHITE_RICE_TEXTURE_URL failed (CORS/URL)'); return null; }) : Promise.resolve(null),
        bu ? loadImg(bu).catch(function () { console.warn('[Rice Board] BLACK_RICE_TEXTURE_URL failed (CORS/URL)'); return null; }) : Promise.resolve(null)
      ]).then(function (im) {
        if (!alive || (!im[0] && !im[1])) return;
        try {
          var j = bakeJpeg(im[0] || jasmineTile(TILE), im[1] || wildTile(TILE), im[0] ? 0.36 : 0.48, im[1] ? 0.56 : 0.54);
          setCache(pk, j);
          setUrl(j, false);
        } catch (err) {
          console.warn('[Rice Board] Texture bake failed (CORS):', err.message);
        }
      });
    }
  } else {
    setUrl(builtinJpeg(), true);
  }

  toast('Rice Board: ON');
})();
