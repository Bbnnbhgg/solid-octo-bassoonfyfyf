'use strict';
// Shared helpers: the API client (every POST carries X-AnimForge: 1), DOM building, toasts, eases, small maths.
const AF = (window.AF = window.AF || {});
AF.views = {};

AF.h = function (tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else if (k === 'checked') el.checked = !!v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat(3)) if (c != null && c !== false) el.append(c instanceof Node ? c : String(c));
  return el;
};

// append children like AF.h does (arrays flattened, null / false skipped); Element.append would print "null" or "[object ...]"
AF.put = function (el, ...kids) {
  for (const c of kids.flat(3)) if (c != null && c !== false) el.append(c instanceof Node ? c : String(c));
  return el;
};

AF.api = async function (path, opts = {}) {
  const o = { method: opts.method || 'GET', headers: { 'X-AnimForge': '1' } };
  if (opts.body !== undefined) {
    o.body = opts.raw ? opts.body : JSON.stringify(opts.body);
    o.headers['Content-Type'] = opts.raw ? 'application/octet-stream' : 'application/json';
  }
  let r;
  try { r = await fetch(path, o); } catch (e) { const err = new Error('the AnimForge server does not answer (is af web running?)'); err.data = { error: 'E_OFFLINE', message: err.message, fix: 'af web' }; throw err; }
  let d;
  try { d = await r.json(); } catch (e) { d = { ok: false, error: 'E_HTTP', message: r.status + ' ' + r.statusText }; }
  if (!r.ok || d.ok === false) { const err = new Error(d.message || 'request failed'); err.data = d; throw err; }
  return d;
};
AF.post = (path, body) => AF.api(path, { method: 'POST', body: body || {} });
AF.clipPath = (id) => '/api/clip/' + id.split('/').map(encodeURIComponent).join('/');
AF.errText = (e) => {
  const d = e && e.data;
  if (!d) return String(e && e.message || e);
  return `${d.error || 'error'}: ${d.message || ''}` + (d.cause ? `\n${d.cause}` : '') + (d.fix ? `\nnext: ${d.fix}` : '');
};

AF.toast = function (msg, kind = 'ok', ms) {
  const box = document.getElementById('toasts');
  const t = AF.h('div', { class: 'toast ' + kind }, msg);
  t.addEventListener('click', () => t.remove());
  box.append(t);
  setTimeout(() => t.remove(), ms || (kind === 'err' ? 12000 : 5000));
};

AF.fmt = (x, nd = 2) => (x == null || x === '' ? '-' : typeof x === 'number' ? (Number.isInteger(x) ? String(x) : x.toFixed(nd)) : String(x));
AF.spans = function (frames) {
  const out = [];
  for (const f of [...new Set(frames)].sort((a, b) => a - b)) {
    if (out.length && f - out[out.length - 1][1] <= 1) out[out.length - 1][1] = f; else out.push([f, f]);
  }
  return out.map(([a, b]) => (a === b ? `${a}` : `${a}-${b}`)).join(', ');
};
AF.clamp = (x, a, b) => Math.min(b, Math.max(a, x));

// eases: f(u), u 0 at the window's edge .. 1 at the edited frame (the same curves as animforge/editors/edit_math.py)
AF.EASES = {
  'linear': (u) => u,
  'in-quad': (u) => u * u,
  'out-quad': (u) => 1 - (1 - u) ** 2,
  'in-out-quad': (u) => (u < 0.5 ? 2 * u * u : 1 - (2 - 2 * u) ** 2 / 2),
  'in-cubic': (u) => u ** 3,
  'out-cubic': (u) => 1 - (1 - u) ** 3,
  'in-out-cubic': (u) => (u < 0.5 ? 4 * u ** 3 : 1 - (2 - 2 * u) ** 3 / 2),
};
AF.bezier = function (x1, y1, x2, y2) {
  return (u) => {
    let lo = 0, hi = 1;
    for (let i = 0; i < 30; i++) {
      const t = (lo + hi) / 2;
      if (3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t * t * x2 + t ** 3 < u) lo = t; else hi = t;
    }
    const t = (lo + hi) / 2;
    return 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3;
  };
};
AF.easeFn = (name, bez) => (name === 'bezier' ? AF.bezier(...(bez || [0.25, 0.1, 0.25, 1])) : AF.EASES[name] || AF.EASES['in-out-cubic']);
AF.weight = function (f, at, falloff, ease, period) {
  let d = Math.abs(f - at);
  if (period) { d = d % period; d = Math.min(d, period - d); }
  if (falloff <= 1e-9) return d < 1e-4 ? 1 : 0;
  if (d >= falloff) return 0;
  return ease(1 - d / falloff);
};

// 3x3 / 4x4 (row-major, 16 numbers) maths for the client-side preview
AF.m3 = {
  mul: (A, B) => A.map((r) => [0, 1, 2].map((j) => r[0] * B[0][j] + r[1] * B[1][j] + r[2] * B[2][j])),
  T: (A) => [0, 1, 2].map((i) => [A[0][i], A[1][i], A[2][i]]),
  of16: (M) => [[M[0], M[1], M[2]], [M[4], M[5], M[6]], [M[8], M[9], M[10]]],
  rx: (d) => { const a = d * Math.PI / 180, c = Math.cos(a), s = Math.sin(a); return [[1, 0, 0], [0, c, -s], [0, s, c]]; },
  ry: (d) => { const a = d * Math.PI / 180, c = Math.cos(a), s = Math.sin(a); return [[c, 0, s], [0, 1, 0], [-s, 0, c]]; },
  rz: (d) => { const a = d * Math.PI / 180, c = Math.cos(a), s = Math.sin(a); return [[c, -s, 0], [s, c, 0], [0, 0, 1]]; },
  euler: (x, y, z) => AF.m3.mul(AF.m3.mul(AF.m3.rx(x), AF.m3.ry(y)), AF.m3.rz(z)),
  rotvec: (v) => {           // degrees axis * angle -> 3x3
    const a = Math.hypot(v[0], v[1], v[2]) * Math.PI / 180;
    if (a < 1e-9) return [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
    const n = Math.hypot(v[0], v[1], v[2]), k = [v[0] / n, v[1] / n, v[2] / n], c = Math.cos(a), s = Math.sin(a), t = 1 - c;
    return [[c + k[0] * k[0] * t, k[0] * k[1] * t - k[2] * s, k[0] * k[2] * t + k[1] * s],
      [k[1] * k[0] * t + k[2] * s, c + k[1] * k[1] * t, k[1] * k[2] * t - k[0] * s],
      [k[2] * k[0] * t - k[1] * s, k[2] * k[1] * t + k[0] * s, c + k[2] * k[2] * t]];
  },
};
