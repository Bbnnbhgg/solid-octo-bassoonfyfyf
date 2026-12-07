// ==UserScript==
// @name         Chess.com Rice Board (Zero-Lag)
// @namespace    https://www.chess.com/
// @version      1.0.0
// @description  Replaces the Chess.com board on Live, Daily, Puzzles, and Analysis with a custom or built-in procedural 768x768 jasmine & wild rice board. Zero drag lag, stylesheet-only, Shadow DOM aware.
// @author       Arena Agent
// @match        https://www.chess.com/*
// @run-at       document-start
// @grant        GM_addStyle
// @noframes
// ==/UserScript==

(function () {
  'use strict';

  // =========================================================================
  // CONFIGURATION — Leave blank ('') to use the built-in 768x768 baked JPEG.
  //
  // Option 1: Full 8x8 board image URL (1:1 square, a8 light, a1 dark, no border).
  //           Loaded directly via CSS url() — no CORS headers required.
  // Option 2: Separate seamless square textures (baked once onto a 768x768 8x8
  //           JPEG with unique offset/90-deg-rotated crops per square).
  //           Requires CORS-enabled image hosts (e.g. GitHub raw, jsDelivr, R2, Imgur).
  // =========================================================================
  var RICE_BOARD_URL = '';
  var WHITE_RICE_TEXTURE_URL = '';
  var BLACK_RICE_TEXTURE_URL = '';

  // =========================================================================
  // CONSTANTS
  // =========================================================================
  var BOARD_SIZE = 768;
  var SQUARE_SIZE = BOARD_SIZE / 8; // 96px
  var TILE_SIZE = 256;
  var JPEG_QUALITY = 0.86;
  var THROTTLE_MS = 250;
  var CACHE_PREFIX = 'cc_rice_board_jpg_v1|';
  var STYLE_ID = 'cc-rice-board-style';
  var SHADOW_ATTR = 'data-cc-rice-board';
  var SHADOW_VER_ATTR = 'data-cc-rice-v';
  var SAFE_DATA_IMAGE_RE = /^data:image\/(?:png|jpe?g|webp|avif);base64,[A-Za-z0-9+/=\s]+$/i;

  // =========================================================================
  // URL VALIDATION & CSS ESCAPING
  // =========================================================================
  function validateImageUrl(raw, label) {
    if (typeof raw !== 'string') return '';
    var trimmed = raw.trim();
    if (!trimmed) return '';

    // Reject control characters (newlines, NUL, etc.)
    if (/[\u0000-\u001F\u007F]/.test(trimmed)) {
      if (label) console.warn('[Rice Board] Rejected ' + label + ' containing control characters.');
      return '';
    }

    // Safe raster data URIs only (explicitly disallow SVG/HTML/JS data URIs)
    if (/^data:/i.test(trimmed)) {
      var compact = trimmed.replace(/\s+/g, '');
      if (SAFE_DATA_IMAGE_RE.test(compact)) return compact;
      if (label) console.warn('[Rice Board] Rejected unsupported data URI in ' + label + '. Only raster png/jpeg/webp/avif base64 URIs are allowed.');
      return '';
    }

    try {
      var parsed = new URL(trimmed, location.href);
      if (parsed.protocol === 'https:' || parsed.protocol === 'http:') {
        return parsed.href;
      }
      if (label) console.warn('[Rice Board] Rejected ' + label + ' with disallowed protocol: ' + parsed.protocol);
      return '';
    } catch (_) {
      if (label) console.warn('[Rice Board] Rejected invalid URL in ' + label + '.');
      return '';
    }
  }

  function escapeCssUrl(url) {
    return url
      .replace(/[\u0000-\u001F\u007F]/g, '')
      .replace(/([\\"'()])/g, '\\$1');
  }

  function hashString(str) {
    var h = 2166136261 >>> 0;
    for (var i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619) >>> 0;
    }
    return h.toString(36);
  }

  // =========================================================================
  // SESSION STORAGE CACHE
  // =========================================================================
  function readCache(key) {
    try {
      var cached = sessionStorage.getItem(key);
      if (cached && cached.indexOf('data:image/jpeg;base64,') === 0) {
        return validateImageUrl(cached, '');
      }
    } catch (_) {
      // sessionStorage may be unavailable in strict privacy contexts
    }
    return '';
  }

  function writeCache(key, dataUrl) {
    try {
      sessionStorage.setItem(key, dataUrl);
    } catch (_) {
      // Evict older rice board entries once and retry
      try {
        var stale = [];
        for (var i = 0; i < sessionStorage.length; i++) {
          var k = sessionStorage.key(i);
          if (k && k.indexOf('cc_rice_board_jpg_') === 0 && k !== key) {
            stale.push(k);
          }
        }
        for (var j = 0; j < stale.length; j++) {
          sessionStorage.removeItem(stale[j]);
        }
        sessionStorage.setItem(key, dataUrl);
      } catch (__) {
        // Ignore quota errors gracefully
      }
    }
  }

  // =========================================================================
  // PROCEDURAL 768x768 RICE BOARD BAKER (OFFSCREEN CANVAS)
  // =========================================================================
  function createRng(seed) {
    var a = seed >>> 0;
    return function () {
      a = (a + 0x6d2b79f5) >>> 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function clampByte(v) {
    return v < 0 ? 0 : v > 255 ? 255 : v | 0;
  }

  function makeCanvas(w, h) {
    var c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    return c;
  }

  function stampToroidal(ctx, size, x, y, margin, drawFn) {
    var dxList = [0];
    var dyList = [0];
    if (x < margin) dxList.push(size);
    if (x > size - margin) dxList.push(-size);
    if (y < margin) dyList.push(size);
    if (y > size - margin) dyList.push(-size);

    for (var ix = 0; ix < dxList.length; ix++) {
      for (var iy = 0; iy < dyList.length; iy++) {
        ctx.save();
        ctx.translate(x + dxList[ix], y + dyList[iy]);
        drawFn(ctx);
        ctx.restore();
      }
    }
  }

  function buildJasmineTile(size) {
    var tile = makeCanvas(size, size);
    var ctx = tile.getContext('2d', { alpha: false });
    var rng = createRng(0x4a41534d); // 'JASM'

    // Warm creamy crevice base
    ctx.fillStyle = 'rgb(197, 185, 160)';
    ctx.fillRect(0, 0, size, size);

    // Subtle organic crevice speckle
    for (var s = 0; s < 560; s++) {
      var sx = rng() * size;
      var sy = rng() * size;
      var sr = 0.8 + rng() * 1.9;
      ctx.fillStyle = (s & 1) ? 'rgba(138, 123, 98, 0.24)' : 'rgba(236, 227, 207, 0.20)';
      ctx.fillRect(sx, sy, sr, sr);
    }

    // 3 overlapping depth layers of plump uncooked white jasmine rice
    var layers = [
      { count: 215, top: [216, 206, 184], bot: [184, 172, 148], hi: 0.28, sh: 0.26, chalk: 0.15 },
      { count: 235, top: [238, 230, 211], bot: [206, 195, 171], hi: 0.44, sh: 0.32, chalk: 0.30 },
      { count: 265, top: [252, 248, 236], bot: [224, 215, 193], hi: 0.62, sh: 0.36, chalk: 0.45 }
    ];

    for (var li = 0; li < layers.length; li++) {
      var L = layers[li];
      for (var i = 0; i < L.count; i++) {
        var x = rng() * size;
        var y = rng() * size;
        var angle = rng() * Math.PI * 2;
        var len = 14.0 + rng() * 6.2;
        var hl = len * 0.5;
        var w = len * (0.195 + rng() * 0.045);
        var bend = (rng() - 0.5) * 1.6;
        var jitter = ((rng() - 0.5) * 14) | 0;
        var warm = ((rng() - 0.5) * 6) | 0;
        var hasChalk = rng() < L.chalk;
        var chalkOff = (rng() - 0.5) * hl * 0.65;

        var cTop = 'rgb(' + clampByte(L.top[0] + jitter) + ',' + clampByte(L.top[1] + jitter + warm * 0.4) + ',' + clampByte(L.top[2] + jitter - warm) + ')';
        var cBot = 'rgb(' + clampByte(L.bot[0] + jitter) + ',' + clampByte(L.bot[1] + jitter + warm * 0.4) + ',' + clampByte(L.bot[2] + jitter - warm) + ')';

        stampToroidal(ctx, size, x, y, hl + 4, function (g) {
          // Fast offset ambient contact shadow (zero shadowBlur cost)
          g.save();
          g.translate(1.15, 1.35);
          g.rotate(angle);
          g.beginPath();
          g.moveTo(-hl, 0);
          g.bezierCurveTo(-hl * 0.64, -w, hl * 0.64, -w * 0.94, hl, bend);
          g.bezierCurveTo(hl * 0.64, w * 0.98, -hl * 0.64, w, -hl, 0);
          g.fillStyle = 'rgba(98, 84, 62, ' + L.sh + ')';
          g.fill();
          g.restore();

          g.rotate(angle);
          // Plump fusiform jasmine grain body
          g.beginPath();
          g.moveTo(-hl, 0);
          g.bezierCurveTo(-hl * 0.64, -w, hl * 0.64, -w * 0.92, hl, bend);
          g.bezierCurveTo(hl * 0.64, w * 0.96, -hl * 0.64, w, -hl, 0);
          g.closePath();

          var grad = g.createLinearGradient(0, -w, 0, w);
          grad.addColorStop(0, cTop);
          grad.addColorStop(0.58, cTop);
          grad.addColorStop(1, cBot);
          g.fillStyle = grad;
          g.fill();

          // Soft starchy specular ridge
          g.beginPath();
          g.ellipse(0, -w * 0.28 + bend * 0.15, hl * 0.64, w * 0.30, 0, 0, Math.PI * 2);
          g.fillStyle = 'rgba(255, 254, 248, ' + L.hi + ')';
          g.fill();

          // Optional chalky endosperm belly dot
          if (hasChalk) {
            g.beginPath();
            g.ellipse(chalkOff, w * 0.08, hl * 0.24, w * 0.24, 0, 0, Math.PI * 2);
            g.fillStyle = 'rgba(255, 252, 242, 0.38)';
            g.fill();
          }

          // Subtle grain contour separation
          g.strokeStyle = 'rgba(130, 114, 88, 0.20)';
          g.lineWidth = 0.55;
          g.stroke();
        });
      }
    }

    return tile;
  }

  function buildWildRiceTile(size) {
    var tile = makeCanvas(size, size);
    var ctx = tile.getContext('2d', { alpha: false });
    var rng = createRng(0x57494c44); // 'WILD'

    // Deep roasted espresso crevice base (not pitch black so dark chess pieces stay visible)
    ctx.fillStyle = 'rgb(34, 28, 23)';
    ctx.fillRect(0, 0, size, size);

    // Subtle dark hull crevice texture
    for (var s = 0; s < 520; s++) {
      var sx = rng() * size;
      var sy = rng() * size;
      var sr = 0.8 + rng() * 2.0;
      ctx.fillStyle = (s & 1) ? 'rgba(18, 14, 11, 0.36)' : 'rgba(82, 66, 51, 0.24)';
      ctx.fillRect(sx, sy, sr, sr);
    }

    // 3 overlapping depth layers of slender elongated black wild rice
    var layers = [
      { count: 210, lift: 0, sh: 0.40, sheen: 0.16, split: 0.14 },
      { count: 230, lift: 15, sh: 0.46, sheen: 0.24, split: 0.22 },
      { count: 265, lift: 30, sh: 0.52, sheen: 0.32, split: 0.30 }
    ];

    for (var li = 0; li < layers.length; li++) {
      var L = layers[li];
      for (var i = 0; i < L.count; i++) {
        var x = rng() * size;
        var y = rng() * size;
        var angle = rng() * Math.PI * 2;
        var len = 22.0 + rng() * 11.5;
        var hl = len * 0.5;
        var w = 1.95 + rng() * 0.82; // slender ~6:1 aspect ratio
        var bend = (rng() - 0.5) * 2.3;
        var roll = rng();
        var j = ((rng() - 0.5) * 14) | 0;
        var hasSplit = rng() < L.split;
        var splitStart = -hl * (0.28 + rng() * 0.34);
        var splitEnd = hl * (0.22 + rng() * 0.38);

        var rT, gT, bT, rB, gB, bB;
        if (roll < 0.085) {
          // Natural split-husk tan/amber grain
          rT = 136 + L.lift * 0.7 + j; gT = 109 + L.lift * 0.55 + j; bT = 80 + L.lift * 0.4 + j;
          rB = 88 + L.lift * 0.45 + j; gB = 69 + L.lift * 0.35 + j; bB = 49 + L.lift * 0.25 + j;
        } else if (roll < 0.24) {
          // Roasted mahogany-espresso grain
          rT = 92 + L.lift * 0.75 + j; gT = 74 + L.lift * 0.6 + j; bT = 57 + L.lift * 0.45 + j;
          rB = 56 + L.lift * 0.45 + j; gB = 45 + L.lift * 0.35 + j; bB = 35 + L.lift * 0.25 + j;
        } else {
          // Charcoal & dark espresso wild rice
          rT = 62 + L.lift + j; gT = 53 + L.lift * 0.88 + j; bT = 46 + L.lift * 0.76 + j;
          rB = 37 + L.lift * 0.55 + j; gB = 31 + L.lift * 0.48 + j; bB = 27 + L.lift * 0.42 + j;
        }

        var cTop = 'rgb(' + clampByte(rT) + ',' + clampByte(gT) + ',' + clampByte(bT) + ')';
        var cBot = 'rgb(' + clampByte(rB) + ',' + clampByte(gB) + ',' + clampByte(bB) + ')';

        stampToroidal(ctx, size, x, y, hl + 4, function (g) {
          // Fast offset contact shadow
          g.save();
          g.translate(1.1, 1.3);
          g.rotate(angle);
          g.beginPath();
          g.moveTo(-hl, 0);
          g.quadraticCurveTo(0, -w * 1.25 + bend, hl, 0);
          g.quadraticCurveTo(0, w * 1.25 + bend, -hl, 0);
          g.fillStyle = 'rgba(10, 8, 6, ' + L.sh + ')';
          g.fill();
          g.restore();

          g.rotate(angle);
          // Elongated tapered wild rice spindle
          g.beginPath();
          g.moveTo(-hl, 0);
          g.bezierCurveTo(-hl * 0.58, -w + bend * 0.5, hl * 0.58, -w + bend * 0.5, hl, 0);
          g.bezierCurveTo(hl * 0.58, w + bend * 0.5, -hl * 0.58, w + bend * 0.5, -hl, 0);
          g.closePath();

          var grad = g.createLinearGradient(0, -w, 0, w);
          grad.addColorStop(0, cTop);
          grad.addColorStop(0.55, cTop);
          grad.addColorStop(1, cBot);
          g.fillStyle = grad;
          g.fill();

          // Subtle waxy longitudinal husk highlight
          g.beginPath();
          g.moveTo(-hl * 0.72, -w * 0.24 + bend * 0.2);
          g.quadraticCurveTo(0, -w * 0.46 + bend * 0.42, hl * 0.72, -w * 0.22 + bend * 0.2);
          g.strokeStyle = 'rgba(196, 175, 148, ' + L.sheen + ')';
          g.lineWidth = 0.65;
          g.stroke();

          // Signature split-husk tan fissure streak
          if (hasSplit) {
            g.beginPath();
            g.moveTo(splitStart, bend * 0.22);
            g.quadraticCurveTo((splitStart + splitEnd) * 0.5, bend * 0.42 + w * 0.08, splitEnd, bend * 0.22);
            g.strokeStyle = 'rgba(182, 149, 108, 0.52)';
            g.lineWidth = 0.85;
            g.stroke();
          }

          // Fine outer edge contour
          g.strokeStyle = 'rgba(20, 15, 12, 0.36)';
          g.lineWidth = 0.5;
          g.stroke();
        });
      }
    }

    return tile;
  }

  function makeWrappedSheet(source, targetTileSize) {
    var sheet = makeCanvas(targetTileSize * 2, targetTileSize * 2);
    var ctx = sheet.getContext('2d', { alpha: false });
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';

    ctx.drawImage(source, 0, 0, targetTileSize, targetTileSize);
    ctx.drawImage(source, targetTileSize, 0, targetTileSize, targetTileSize);
    ctx.drawImage(source, 0, targetTileSize, targetTileSize, targetTileSize);
    ctx.drawImage(source, targetTileSize, targetTileSize, targetTileSize, targetTileSize);
    return sheet;
  }

  function bakeBoardJpeg(lightSource, darkSource, lightCropRatio, darkCropRatio) {
    var lightTileSz = lightSource.width === TILE_SIZE && lightSource.height === TILE_SIZE ? TILE_SIZE : 384;
    var darkTileSz = darkSource.width === TILE_SIZE && darkSource.height === TILE_SIZE ? TILE_SIZE : 384;

    var lightSheet = makeWrappedSheet(lightSource, lightTileSz);
    var darkSheet = makeWrappedSheet(darkSource, darkTileSz);

    var board = makeCanvas(BOARD_SIZE, BOARD_SIZE);
    var ctx = board.getContext('2d', { alpha: false });
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';

    var lightCrop = Math.max(64, Math.min(lightTileSz, Math.round(lightTileSz * lightCropRatio)));
    var darkCrop = Math.max(64, Math.min(darkTileSz, Math.round(darkTileSz * darkCropRatio)));

    // Standard chess orientation: row 0 = rank 8, col 0 = file a
    // Top-left (a8, r=0, c=0) is LIGHT; bottom-left (a1, r=7, c=0) is DARK.
    for (var r = 0; r < 8; r++) {
      for (var c = 0; c < 8; c++) {
        var idx = r * 8 + c;
        var isLight = ((r + c) & 1) === 0;
        var sheet = isLight ? lightSheet : darkSheet;
        var tileSz = isLight ? lightTileSz : darkTileSz;
        var cropSz = isLight ? lightCrop : darkCrop;

        // Unique coprime offset per square + 90-degree rotation + optional flip
        var ox = (isLight ? (idx * 71 + r * 37 + c * 19) : (idx * 89 + r * 53 + c * 29)) % tileSz;
        var oy = (isLight ? (idx * 107 + r * 23 + c * 61) : (idx * 131 + r * 41 + c * 73)) % tileSz;
        var rotSteps = (r * 3 + c * 5 + (idx >> 1)) & 3; // 0, 1, 2, 3 => 0/90/180/270 deg
        var flipX = ((r * 7 + c * 11) % 3) === 0 ? -1 : 1;

        var dx = c * SQUARE_SIZE;
        var dy = r * SQUARE_SIZE;

        ctx.save();
        ctx.beginPath();
        ctx.rect(dx, dy, SQUARE_SIZE, SQUARE_SIZE);
        ctx.clip();
        ctx.translate(dx + SQUARE_SIZE * 0.5, dy + SQUARE_SIZE * 0.5);
        if (rotSteps) ctx.rotate(rotSteps * Math.PI * 0.5);
        if (flipX < 0) ctx.scale(-1, 1);
        ctx.drawImage(
          sheet,
          ox, oy, cropSz, cropSz,
          -SQUARE_SIZE * 0.5, -SQUARE_SIZE * 0.5, SQUARE_SIZE, SQUARE_SIZE
        );
        ctx.restore();
      }
    }

    // Crisp, whisper-thin internal 1px ambient crease between squares (zero outer border)
    ctx.fillStyle = 'rgba(28, 21, 16, 0.20)';
    for (var k = 1; k < 8; k++) {
      var pos = k * SQUARE_SIZE;
      ctx.fillRect(pos - 0.5, 0, 1, BOARD_SIZE);
      ctx.fillRect(0, pos - 0.5, BOARD_SIZE, 1);
    }

    return board.toDataURL('image/jpeg', JPEG_QUALITY);
  }

  function getProceduralBoardJpeg() {
    var key = CACHE_PREFIX + 'builtin';
    var cached = readCache(key);
    if (cached) return cached;

    var lightTile = buildJasmineTile(TILE_SIZE);
    var darkTile = buildWildRiceTile(TILE_SIZE);
    var jpeg = bakeBoardJpeg(lightTile, darkTile, 0.48, 0.54);
    writeCache(key, jpeg);
    return jpeg;
  }

  function loadCorsImage(url) {
    return new Promise(function (resolve, reject) {
      var img = new Image();
      img.crossOrigin = 'anonymous';
      img.decoding = 'async';
      img.onload = function () {
        if (img.naturalWidth > 0 && img.naturalHeight > 0) {
          resolve(img);
        } else {
          reject(new Error('Image has zero dimensions'));
        }
      };
      img.onerror = function () {
        reject(new Error('Failed to load texture (check URL and CORS headers)'));
      };
      img.src = url;
    });
  }

  // =========================================================================
  // STYLESHEET BUILDER (STYLESHEET-ONLY — ZERO INLINE board.style WRITES)
  // =========================================================================
  function buildBoardCss(safeUrl, isShadow) {
    var esc = escapeCssUrl(safeUrl);
    var boardSelectors = isShadow
      ? ':host, :host(wc-chess-board), :host(chess-board), wc-chess-board, chess-board, .board:not(.leaderboard):not(.scoreboard):not(.message-board):not(.dashboard), .board-background, [part="board"]'
      : 'wc-chess-board, chess-board, wc-chess-board::part(board), chess-board::part(board), .board:not(.leaderboard):not(.scoreboard):not(.message-board):not(.dashboard), wc-chess-board .board, chess-board .board, .board-layout-chessboard .board, [id="board-single"], [id="board-analysis"], [id="board-daily-puzzle"], [id="board-play-computer"], [id="board-vs-personalities"]';

    var whitePieceSelectors = isShadow
      ? '.piece.wp, .piece.wn, .piece.wb, .piece.wr, .piece.wq, .piece.wk'
      : 'wc-chess-board .piece.wp, wc-chess-board .piece.wn, wc-chess-board .piece.wb, wc-chess-board .piece.wr, wc-chess-board .piece.wq, wc-chess-board .piece.wk, chess-board .piece.wp, chess-board .piece.wn, chess-board .piece.wb, chess-board .piece.wr, chess-board .piece.wq, chess-board .piece.wk, .board .piece.wp, .board .piece.wn, .board .piece.wb, .board .piece.wr, .board .piece.wq, .board .piece.wk';

    var blackPieceSelectors = isShadow
      ? '.piece.bp, .piece.bn, .piece.bb, .piece.br, .piece.bq, .piece.bk'
      : 'wc-chess-board .piece.bp, wc-chess-board .piece.bn, wc-chess-board .piece.bb, wc-chess-board .piece.br, wc-chess-board .piece.bq, wc-chess-board .piece.bk, chess-board .piece.bp, chess-board .piece.bn, chess-board .piece.bb, chess-board .piece.br, chess-board .piece.bq, chess-board .piece.bk, .board .piece.bp, .board .piece.bn, .board .piece.bb, .board .piece.br, .board .piece.bq, .board .piece.bk';

    function scoped(sel) {
      if (isShadow) return sel;
      return 'wc-chess-board ' + sel + ', chess-board ' + sel + ', .board ' + sel;
    }

    // Note: Keep piece rules strictly free of transform, transition, pointer-events,
    // and Gaussian blur / drop-shadow filters to guarantee zero drag lag.
    return [
      isShadow
        ? ':host { --cc-rice-board-img: url("' + esc + '"); --theme-board-style-image: var(--cc-rice-board-img) !important; }'
        : ':root { --cc-rice-board-img: url("' + esc + '"); --theme-board-style-image: var(--cc-rice-board-img) !important; }',
      boardSelectors + ' {',
      '  background-image: var(--cc-rice-board-img) !important;',
      '  background-size: 100% 100% !important;',
      '  background-position: 0 0 !important;',
      '  background-repeat: no-repeat !important;',
      '  background-color: rgb(222, 212, 190) !important;',
      '}',
      whitePieceSelectors + ' {',
      '  filter: sepia(0.18) saturate(0.9) brightness(1.05) contrast(1.16) !important;',
      '}',
      blackPieceSelectors + ' {',
      '  filter: sepia(0.22) saturate(0.78) brightness(1.14) contrast(1.14) !important;',
      '}',
      scoped('svg.coordinates text') + ' {',
      '  paint-order: stroke fill !important;',
      '  stroke-linejoin: round !important;',
      '  stroke-linecap: round !important;',
      '  stroke-width: 0.28em !important;',
      '  font-weight: 700 !important;',
      '  text-shadow: none !important;',
      '  filter: none !important;',
      '}',
      scoped('svg.coordinates text.coordinate-dark') + ' {',
      '  fill: rgb(32, 24, 18) !important;',
      '  stroke: rgb(251, 245, 230) !important;',
      '}',
      scoped('svg.coordinates text.coordinate-light') + ', ' +
      scoped('svg.coordinates text.coordinate-grey') + ', ' +
      scoped('svg.coordinates.outside text') + ', ' +
      scoped('svg.coordinates text:not(.coordinate-light):not(.coordinate-dark)') + ' {',
      '  fill: rgb(252, 246, 232) !important;',
      '  stroke: rgb(26, 20, 15) !important;',
      '}',
      scoped('.coordinate-light:not(text)') + ' {',
      '  color: rgb(252, 246, 232) !important;',
      '  -webkit-text-stroke: 0.22em rgb(26, 20, 15) !important;',
      '  paint-order: stroke fill !important;',
      '  font-weight: 700 !important;',
      '  text-shadow: none !important;',
      '  filter: none !important;',
      '}',
      scoped('.coordinate-dark:not(text)') + ' {',
      '  color: rgb(32, 24, 18) !important;',
      '  -webkit-text-stroke: 0.22em rgb(251, 245, 230) !important;',
      '  paint-order: stroke fill !important;',
      '  font-weight: 700 !important;',
      '  text-shadow: none !important;',
      '  filter: none !important;',
      '}'
    ].join('\n');
  }

  // =========================================================================
  // RUNTIME STATE & OPEN SHADOW DOM MANAGEMENT
  // =========================================================================
  var currentCss = '';
  var currentShadowCss = '';
  var cssVersion = 0;
  var docStyleEl = null;
  var gmVoidVersion = 0;
  var observer = null;
  var pendingDocUpdate = false;
  var pendingScan = false;
  var throttleTimer = 0;
  var dragEndTimer = 0;
  var lastScanTime = 0;
  var trackedRoots = [];
  var knownRootSet = new WeakSet();
  var boardHostSelector = 'wc-chess-board, chess-board, .board';

  function pruneAndCheckDragging() {
    if (document.querySelector('.piece.dragging')) return true;
    for (var i = trackedRoots.length - 1; i >= 0; i--) {
      var sr = trackedRoots[i];
      if (!sr.host || !sr.host.isConnected) {
        trackedRoots.splice(i, 1);
        continue;
      }
      if (sr.querySelector('.piece.dragging')) return true;
    }
    return false;
  }

  function applyDocumentStyle() {
    if (!currentCss) return;
    if (docStyleEl && docStyleEl.isConnected) {
      if (docStyleEl.textContent !== currentCss) {
        docStyleEl.textContent = currentCss;
      }
      return;
    }
    if (gmVoidVersion === cssVersion && gmVoidVersion > 0) {
      return;
    }

    if (typeof GM_addStyle === 'function') {
      try {
        var added = GM_addStyle(currentCss);
        if (added && added.nodeType === 1) {
          added.id = STYLE_ID;
          docStyleEl = added;
          return;
        }
        // GM_addStyle returned void (injected anonymously); avoid duplicate sheet for this version
        gmVoidVersion = cssVersion;
        return;
      } catch (_) {
        // Fallback below
      }
    }

    var target = document.head || document.documentElement;
    if (!target) return;
    var existing = document.getElementById(STYLE_ID);
    if (!existing) {
      existing = document.createElement('style');
      existing.id = STYLE_ID;
      target.appendChild(existing);
    }
    existing.textContent = currentCss;
    docStyleEl = existing;
  }

  function injectShadowStyle(sr) {
    if (!sr || !currentShadowCss) return;
    if (!knownRootSet.has(sr)) {
      knownRootSet.add(sr);
      trackedRoots.push(sr);
      if (observer) {
        try {
          observer.observe(sr, { childList: true, subtree: true });
        } catch (_) {
          // Ignore unobservable roots
        }
      }
    }
    var verStr = String(cssVersion);
    var styleEl = sr.querySelector('style[' + SHADOW_ATTR + '="1"]');
    if (styleEl) {
      if (styleEl.getAttribute(SHADOW_VER_ATTR) !== verStr) {
        styleEl.textContent = currentShadowCss;
        styleEl.setAttribute(SHADOW_VER_ATTR, verStr);
      }
      return;
    }
    styleEl = document.createElement('style');
    styleEl.setAttribute(SHADOW_ATTR, '1');
    styleEl.setAttribute(SHADOW_VER_ATTR, verStr);
    styleEl.textContent = currentShadowCss;
    sr.appendChild(styleEl);
  }

  function scanNodeForShadowRoots(root) {
    if (!root || typeof root.querySelectorAll !== 'function') return;

    if (root.shadowRoot) {
      injectShadowStyle(root.shadowRoot);
      scanNodeForShadowRoots(root.shadowRoot);
    }

    var hosts = root.querySelectorAll(boardHostSelector);
    for (var i = 0; i < hosts.length; i++) {
      var h = hosts[i];
      if (h.shadowRoot) {
        injectShadowStyle(h.shadowRoot);
        scanNodeForShadowRoots(h.shadowRoot);
      }
    }

    // Check custom web component parents inside board layouts that may wrap a board in an open shadowRoot
    var containers = root.querySelectorAll('[class*="board"], chess-board-wrapper, wc-chess-board-layout');
    for (var j = 0; j < containers.length; j++) {
      var el = containers[j];
      if (el.shadowRoot) {
        injectShadowStyle(el.shadowRoot);
        scanNodeForShadowRoots(el.shadowRoot);
      }
    }
  }

  function performSync(forceDoc) {
    if (pruneAndCheckDragging()) {
      pendingScan = true;
      if (forceDoc) pendingDocUpdate = true;
      return;
    }

    lastScanTime = Date.now();
    pendingScan = false;

    if (forceDoc || pendingDocUpdate || ((!docStyleEl || !docStyleEl.isConnected) && gmVoidVersion !== cssVersion)) {
      pendingDocUpdate = false;
      applyDocumentStyle();
    }

    // Refresh any already-tracked open shadow roots if CSS version changed
    for (var i = trackedRoots.length - 1; i >= 0; i--) {
      var sr = trackedRoots[i];
      if (!sr.host || !sr.host.isConnected) {
        trackedRoots.splice(i, 1);
      } else {
        injectShadowStyle(sr);
      }
    }

    if (document.documentElement) {
      scanNodeForShadowRoots(document);
    }
  }

  function scheduleSync(forceDoc) {
    if (forceDoc) pendingDocUpdate = true;
    pendingScan = true;
    if (throttleTimer) return;

    var elapsed = Date.now() - lastScanTime;
    var delay = elapsed >= THROTTLE_MS ? 0 : (THROTTLE_MS - elapsed);

    throttleTimer = setTimeout(function () {
      throttleTimer = 0;
      if (pendingScan || pendingDocUpdate) {
        performSync(pendingDocUpdate);
      }
    }, delay);
  }

  function setBoardUrl(safeUrl, immediate) {
    if (!safeUrl) return;
    currentCss = buildBoardCss(safeUrl, false);
    currentShadowCss = buildBoardCss(safeUrl, true);
    cssVersion++;

    if (immediate && !document.querySelector('.piece.dragging')) {
      applyDocumentStyle();
      performSync(false);
    } else {
      scheduleSync(true);
    }
  }

  // =========================================================================
  // OBSERVERS & SPA HISTORY HOOKS
  // =========================================================================
  function isRelevantAddedNode(node) {
    if (!node || node.nodeType !== 1) return false;
    var tag = node.tagName;
    if (tag === 'WC-CHESS-BOARD' || tag === 'CHESS-BOARD') return true;
    if (node.shadowRoot) return true;
    if (node.classList && node.classList.contains('board')) return true;
    if (tag && tag.indexOf('-') !== -1) return true;
    if (typeof node.querySelector === 'function' && node.childElementCount > 0) {
      return !!node.querySelector(boardHostSelector);
    }
    return false;
  }

  function installObservers() {
    observer = new MutationObserver(function (mutations) {
      if (pendingScan) return;
      for (var i = 0; i < mutations.length; i++) {
        var added = mutations[i].addedNodes;
        for (var j = 0; j < added.length; j++) {
          if (isRelevantAddedNode(added[j])) {
            scheduleSync(false);
            return;
          }
        }
      }
    });

    // Observe childList only — never attributes, so piece drag transform changes never trigger observer
    observer.observe(document, { childList: true, subtree: true });
    for (var k = 0; k < trackedRoots.length; k++) {
      try {
        observer.observe(trackedRoots[k], { childList: true, subtree: true });
      } catch (_) {}
    }

    // SPA navigation hooks (Live / Daily / Puzzles / Analysis route switches)
    var origPush = history.pushState;
    var origReplace = history.replaceState;
    if (typeof origPush === 'function') {
      history.pushState = function () {
        var ret = origPush.apply(this, arguments);
        scheduleSync(false);
        return ret;
      };
    }
    if (typeof origReplace === 'function') {
      history.replaceState = function () {
        var ret = origReplace.apply(this, arguments);
        scheduleSync(false);
        return ret;
      };
    }

    window.addEventListener('popstate', function () { scheduleSync(false); }, { passive: true });
    window.addEventListener('hashchange', function () { scheduleSync(false); }, { passive: true });

    // Flush deferred syncs right after a drag completes (slight delay so Chess.com clears .dragging first)
    function onDragEnd() {
      if (!pendingScan && !pendingDocUpdate) return;
      if (dragEndTimer) clearTimeout(dragEndTimer);
      dragEndTimer = setTimeout(function () {
        dragEndTimer = 0;
        if (pendingScan || pendingDocUpdate) {
          scheduleSync(pendingDocUpdate);
        }
      }, 40);
    }
    window.addEventListener('pointerup', onDragEnd, { passive: true });
    window.addEventListener('pointercancel', onDragEnd, { passive: true });
    window.addEventListener('mouseup', onDragEnd, { passive: true });
    window.addEventListener('touchend', onDragEnd, { passive: true });

    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', function () {
        scheduleSync(false);
      }, { once: true, passive: true });
    }
  }

  // =========================================================================
  // BOOTSTRAP
  // =========================================================================
  function init() {
    var fullUrl = validateImageUrl(RICE_BOARD_URL, 'RICE_BOARD_URL');
    var whiteTexUrl = validateImageUrl(WHITE_RICE_TEXTURE_URL, 'WHITE_RICE_TEXTURE_URL');
    var blackTexUrl = validateImageUrl(BLACK_RICE_TEXTURE_URL, 'BLACK_RICE_TEXTURE_URL');

    if (fullUrl) {
      // Direct 8x8 custom image URL — instant stylesheet injection, zero canvas overhead
      setBoardUrl(fullUrl, true);
    } else if (whiteTexUrl || blackTexUrl) {
      // Separate seamless textures — check cached baked 768x768 JPEG first
      var pairKey = CACHE_PREFIX + 'tex_' + hashString(whiteTexUrl + '|' + blackTexUrl);
      var cachedPair = readCache(pairKey);
      if (cachedPair) {
        setBoardUrl(cachedPair, true);
      } else {
        // Apply procedural 768x768 immediately to prevent any flash while textures load
        setBoardUrl(getProceduralBoardJpeg(), true);
        Promise.all([
          whiteTexUrl ? loadCorsImage(whiteTexUrl).catch(function (e) {
            console.warn('[Rice Board] WHITE_RICE_TEXTURE_URL fallback to built-in jasmine tile:', e.message);
            return null;
          }) : Promise.resolve(null),
          blackTexUrl ? loadCorsImage(blackTexUrl).catch(function (e) {
            console.warn('[Rice Board] BLACK_RICE_TEXTURE_URL fallback to built-in wild rice tile:', e.message);
            return null;
          }) : Promise.resolve(null)
        ]).then(function (imgs) {
          var lImg = imgs[0];
          var dImg = imgs[1];
          if (!lImg && !dImg) return;
          try {
            var lightSrc = lImg || buildJasmineTile(TILE_SIZE);
            var darkSrc = dImg || buildWildRiceTile(TILE_SIZE);
            var jpeg = bakeBoardJpeg(
              lightSrc,
              darkSrc,
              lImg ? 0.36 : 0.48,
              dImg ? 0.56 : 0.54
            );
            writeCache(pairKey, jpeg);
            setBoardUrl(jpeg, false);
          } catch (err) {
            console.warn('[Rice Board] Could not bake custom texture (likely missing CORS header):', err.message);
          }
        });
      }
    } else {
      // Built-in procedural 768x768 8x8 raster JPEG baked once & cached in sessionStorage
      setBoardUrl(getProceduralBoardJpeg(), true);
    }

    installObservers();
  }

  init();
})();
