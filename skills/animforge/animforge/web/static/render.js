'use strict';
// The box renderer: every part is a shaded box placed by its world matrix (row-major 16 numbers, HumanoidRootPart space:
// x right, y up, z back, the character faces -z), drawn face by face with the painter's algorithm from 4 orthographic
// cameras, the same ones as the contact sheets (Tools/baker/view4.py). Also: onion-skin ghosts, a floor grid, IK handles,
// screen <-> world for dragging, and the client-side preview of an edit (a joint turn / root move with its falloff).
(function () {
  const AF = window.AF;
  const R = (AF.R = {});
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = (a) => { const n = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / n, a[1] / n, a[2] / n]; };
  R.dot = dot; R.cross = cross; R.norm = norm;

  R.VIEWS = [['front', 0, 0], ['side', 90, 0], ['3/4', 45, 22], ['back', 180, 0]];
  R.WIN = { x0: -4.2, x1: 4.2, y0: -3.4, y1: 5.2 };

  R.camera = function (name, yaw, elev) {
    const y = yaw * Math.PI / 180, e = elev * Math.PI / 180;
    const pos = [Math.sin(y) * Math.cos(e), Math.sin(e), -Math.cos(y) * Math.cos(e)];
    const f = [-pos[0], -pos[1], -pos[2]];
    const r = norm(cross(f, [0, 1, 0]));
    const u = cross(r, f);
    const L = norm([-f[0] + 0.75 * u[0] - 0.45 * r[0], -f[1] + 0.75 * u[1] - 0.45 * r[1], -f[2] + 0.75 * u[2] - 0.45 * r[2]]);
    return { name, yaw, elev, f, r, u, L };
  };
  R.CAMS = R.VIEWS.map((v) => R.camera(...v));

  // canvas pixels <-> camera plane
  R.fit = function (canvas, zoom = 1) {
    const W = canvas.width, H = canvas.height, w = R.WIN;
    const scale = Math.min(W / (w.x1 - w.x0), H / (w.y1 - w.y0)) * zoom;
    return { W, H, scale, cx: W / 2 - (w.x0 + w.x1) / 2 * scale, cy: H / 2 + (w.y0 + w.y1) / 2 * scale };
  };
  R.project = (cam, fit, p) => [fit.cx + dot(p, cam.r) * fit.scale, fit.cy - dot(p, cam.u) * fit.scale, dot(p, cam.f)];
  R.unproject = function (cam, fit, px, py, p0) {        // the world point under the pixel, at the depth of p0
    const sx = (px - fit.cx) / fit.scale - dot(p0, cam.r), sy = (fit.cy - py) / fit.scale - dot(p0, cam.u);
    return [p0[0] + sx * cam.r[0] + sy * cam.u[0], p0[1] + sx * cam.r[1] + sy * cam.u[1], p0[2] + sx * cam.r[2] + sy * cam.u[2]];
  };
  R.apply = (M, p) => [M[0] * p[0] + M[1] * p[1] + M[2] * p[2] + M[3], M[4] * p[0] + M[5] * p[1] + M[6] * p[2] + M[7],
    M[8] * p[0] + M[9] * p[1] + M[10] * p[2] + M[11]];
  R.mul4 = function (A, B) {
    const o = new Array(16);
    for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {
      o[i * 4 + j] = A[i * 4] * B[j] + A[i * 4 + 1] * B[4 + j] + A[i * 4 + 2] * B[8 + j] + A[i * 4 + 3] * B[12 + j];
    }
    return o;
  };
  const I4 = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  R.I4 = I4;

  const FACES = [[0, 2, 6, 4, 0, -1], [1, 3, 7, 5, 0, 1], [0, 1, 5, 4, 1, -1], [2, 3, 7, 6, 1, 1], [0, 1, 3, 2, 2, -1], [4, 5, 7, 6, 2, 1]];

  // every visible face of every box: [{pts: [[px,py]x4], depth, n, name}]
  function faces(cam, fit, mats, sizes) {
    const out = [];
    for (const name in mats) {
      const M = mats[name], s = sizes[name];
      if (!M || !s) continue;
      const ax = [[M[0], M[4], M[8]], [M[1], M[5], M[9]], [M[2], M[6], M[10]]];
      const c = [];
      for (let i = 0; i < 8; i++) {
        c.push(R.project(cam, fit, R.apply(M, [(i & 1 ? 0.5 : -0.5) * s[0], (i & 2 ? 0.5 : -0.5) * s[1], (i & 4 ? 0.5 : -0.5) * s[2]])));
      }
      for (const [a, b, cc, d, axis, sign] of FACES) {
        const n = [ax[axis][0] * sign, ax[axis][1] * sign, ax[axis][2] * sign];
        if (dot(n, cam.f) >= -1e-6) continue;
        const pts = [c[a], c[b], c[cc], c[d]];
        out.push({ pts, depth: (pts[0][2] + pts[1][2] + pts[2][2] + pts[3][2]) / 4, n, name });
      }
    }
    out.sort((p, q) => q.depth - p.depth);
    return out;
  }
  R.faces = faces;

  function poly(ctx, pts) {
    ctx.beginPath();
    ctx.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
    ctx.closePath();
  }
  const rgb = (c, k = 1) => `rgb(${Math.round(AF.clamp(c[0] * k, 0, 255))},${Math.round(AF.clamp(c[1] * k, 0, 255))},${Math.round(AF.clamp(c[2] * k, 0, 255))})`;

  function floor(ctx, cam, fit, y) {
    ctx.save();
    ctx.lineWidth = 1;
    if (cam.elev === 0) {
      const a = R.project(cam, fit, [0, y, 0]);
      ctx.strokeStyle = '#6b7380';
      ctx.beginPath(); ctx.moveTo(0, a[1]); ctx.lineTo(fit.W, a[1]); ctx.stroke();
    } else {
      ctx.strokeStyle = 'rgba(120,130,145,0.45)';
      for (let k = -6; k <= 6; k++) {
        for (const [p, q] of [[[k, y, -6], [k, y, 6]], [[-6, y, k], [6, y, k]]]) {
          const a = R.project(cam, fit, p), b = R.project(cam, fit, q);
          ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
        }
      }
    }
    ctx.restore();
  }

  // ghosts: a flat silhouette of a pose, drawn opaque offscreen then laid over with alpha (no darker overlaps)
  let scratch = null;
  function ghost(ctx, cam, fit, mats, sizes, color, alpha) {
    if (!scratch || scratch.width !== fit.W || scratch.height !== fit.H) {
      scratch = document.createElement('canvas'); scratch.width = fit.W; scratch.height = fit.H;
    }
    const g = scratch.getContext('2d');
    g.clearRect(0, 0, fit.W, fit.H);
    g.fillStyle = color;
    for (const fc of faces(cam, fit, mats, sizes)) { poly(g, fc.pts); g.fill(); }
    ctx.save(); ctx.globalAlpha = alpha; ctx.drawImage(scratch, 0, 0); ctx.restore();
  }

  // scene = {mats, sizes, colors, floor, ghosts: [{mats, color, alpha}], highlight: [names], handles: [{name, p, color, on}],
  //          pivot: [x,y,z] | null, label, sub, dim}
  R.draw = function (canvas, cam, scene, zoom) {
    const ctx = canvas.getContext('2d');
    const fit = R.fit(canvas, zoom || 1);
    ctx.clearRect(0, 0, fit.W, fit.H);
    floor(ctx, cam, fit, scene.floor == null ? -3 : scene.floor);
    for (const gh of scene.ghosts || []) ghost(ctx, cam, fit, gh.mats, scene.sizes, gh.color, gh.alpha);
    const hi = new Set(scene.highlight || []);
    ctx.lineJoin = 'round';
    for (const fc of faces(cam, fit, scene.mats, scene.sizes)) {
      const col = scene.colors[fc.name] || [180, 180, 180];
      const shade = 0.42 + 0.58 * Math.max(0, dot(fc.n, cam.L));
      poly(ctx, fc.pts);
      ctx.fillStyle = rgb(col, shade);
      ctx.fill();
      ctx.lineWidth = hi.has(fc.name) ? 2.2 : 1;
      ctx.strokeStyle = hi.has(fc.name) ? '#ffd24a' : rgb(col, shade * 0.65);
      ctx.stroke();
    }
    if (scene.pivot) {
      const p = R.project(cam, fit, scene.pivot);
      ctx.strokeStyle = '#ffd24a'; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.arc(p[0], p[1], 4, 0, Math.PI * 2); ctx.stroke();
    }
    for (const hd of scene.handles || []) {
      const p = R.project(cam, fit, hd.p);
      ctx.beginPath(); ctx.arc(p[0], p[1], hd.on ? 8 : 6, 0, Math.PI * 2);
      ctx.fillStyle = hd.on ? hd.color : 'rgba(20,22,28,0.55)';
      ctx.fill();
      ctx.lineWidth = 2; ctx.strokeStyle = hd.color; ctx.stroke();
    }
    const dpr = window.devicePixelRatio || 1;
    ctx.font = `${Math.round(11 * dpr)}px system-ui, sans-serif`;
    ctx.fillStyle = scene.dim ? '#c77' : '#9aa3b2';
    ctx.fillText(cam.name + (scene.sub ? '  ' + scene.sub : ''), 6 * dpr, 14 * dpr);
    return fit;
  };

  // handles hit test: the handle under the pixel (within r px), or null
  R.hit = function (cam, fit, handles, px, py, r) {
    let best = null, bd = (r || 11) * (window.devicePixelRatio || 1);
    for (const hd of handles || []) {
      const p = R.project(cam, fit, hd.p), d = Math.hypot(p[0] - px, p[1] - py);
      if (d < bd) { bd = d; best = hd; }
    }
    return best;
  };

  // the nearest part under the pixel (its name), or null
  R.pick = function (cam, fit, mats, sizes, px, py) {
    const fs = faces(cam, fit, mats, sizes);
    for (let i = fs.length - 1; i >= 0; i--) {
      const p = fs[i].pts;
      let inside = false;
      for (let a = 0, b = p.length - 1; a < p.length; b = a++) {
        if ((p[a][1] > py) !== (p[b][1] > py) && px < (p[b][0] - p[a][0]) * (py - p[a][1]) / (p[b][1] - p[a][1]) + p[a][0]) inside = !inside;
      }
      if (inside) return fs[i].name;
    }
    return null;
  };

  // keep a canvas' pixel size in step with its CSS size
  R.size = function (canvas) {
    const dpr = window.devicePixelRatio || 1, w = Math.round(canvas.clientWidth * dpr), h = Math.round(canvas.clientHeight * dpr);
    if (w > 0 && h > 0 && (canvas.width !== w || canvas.height !== h)) { canvas.width = w; canvas.height = h; }
  };
  R.eventPx = function (canvas, ev) {
    const b = canvas.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    return [(ev.clientX - b.left) * dpr, (ev.clientY - b.top) * dpr];
  };

  // ------------------------------------------------------------------------------------------------ preview of edits
  // the parts that move when a joint turns: its part1, everything jointed below it, and tool parts welded to those
  R.below = function (data, joint) {
    const j = data.joints.find((x) => x.name === joint);
    if (!j) return new Set();
    const moved = new Set([j.part1]);
    let grew = true;
    while (grew) {
      grew = false;
      for (const k of data.joints) if (moved.has(k.part0) && !moved.has(k.part1)) { moved.add(k.part1); grew = true; }
    }
    for (const [tool, on] of Object.entries(data.attach || {})) if (moved.has(on)) moved.add(tool);
    return moved;
  };

  // a 4x4 that turns the world by R3 (3x3) about the point P
  function about(R3, P) {
    const t = [P[0] - (R3[0][0] * P[0] + R3[0][1] * P[1] + R3[0][2] * P[2]),
      P[1] - (R3[1][0] * P[0] + R3[1][1] * P[1] + R3[1][2] * P[2]),
      P[2] - (R3[2][0] * P[0] + R3[2][1] * P[1] + R3[2][2] * P[2])];
    return [R3[0][0], R3[0][1], R3[0][2], t[0], R3[1][0], R3[1][1], R3[1][2], t[1], R3[2][0], R3[2][1], R3[2][2], t[2], 0, 0, 0, 1];
  }
  R.about = about;

  // the joint's pivot and its parent's axes in the world at one sample: (part1 * C1).origin, rotation of part0
  R.jointFrame = function (data, sample, joint) {
    const j = data.joints.find((x) => x.name === joint);
    if (!j) return null;
    const M1 = sample.parts[j.part1] || sample.parts['tool:' + j.part1];
    const M0 = sample.parts[j.part0] || sample.parts['tool:' + j.part0] || I4;
    if (!M1) return null;
    const pivot = R.apply(M1, [j.c1[3], j.c1[7], j.c1[11]]);
    return { pivot, R0: AF.m3.of16(M0), j };
  };

  // preview = {kind: "rotate", joint, D (3x3, parent axes), frame, falloff, ease} | {kind: "root", offset, frame, falloff, ease}
  // -> mats of the sample with the edit layered on (the same weights as the server's edit engine)
  R.previewMats = function (data, sample, pv, moved) {
    if (!pv) return sample.parts;
    const period = data.loop ? data.frames : 0;
    const w = AF.weight(sample.f, pv.frame, pv.falloff, AF.easeFn(pv.ease, pv.bezier), period);
    if (w <= 1e-6) return sample.parts;
    if (pv.kind === 'root') {
      const out = {};
      for (const [n, M] of Object.entries(sample.parts)) {
        const o = M.slice(); o[3] += w * pv.offset[0]; o[7] += w * pv.offset[1]; o[11] += w * pv.offset[2]; out[n] = o;
      }
      return out;
    }
    const jf = R.jointFrame(data, sample, pv.joint);
    if (!jf) return sample.parts;
    const m3 = AF.m3, rv = R.rotvecOf(pv.D);
    const Dw = m3.rotvec([rv[0] * w, rv[1] * w, rv[2] * w]);
    const G = about(m3.mul(m3.mul(jf.R0, Dw), m3.T(jf.R0)), jf.pivot);
    const out = {};
    for (const [n, M] of Object.entries(sample.parts)) out[n] = moved.has(n) ? R.mul4(G, M) : M;
    return out;
  };

  // rotation vector (degrees, axis * angle) of a 3x3
  R.rotvecOf = function (M) {
    const c = AF.clamp((M[0][0] + M[1][1] + M[2][2] - 1) / 2, -1, 1), a = Math.acos(c);
    if (a < 1e-9) return [0, 0, 0];
    let v = [M[2][1] - M[1][2], M[0][2] - M[2][0], M[1][0] - M[0][1]];
    const s = Math.hypot(v[0], v[1], v[2]);
    if (s < 1e-9) {                       // 180 degrees: the axis from the diagonal
      const k = [Math.sqrt(Math.max(0, (M[0][0] + 1) / 2)), Math.sqrt(Math.max(0, (M[1][1] + 1) / 2)), Math.sqrt(Math.max(0, (M[2][2] + 1) / 2))];
      if (M[0][1] < 0) k[1] = -k[1];
      if (M[0][2] < 0) k[2] = -k[2];
      v = k;
      return [v[0] * 180, v[1] * 180, v[2] * 180];
    }
    const d = a * 180 / Math.PI / s;
    return [v[0] * d, v[1] * d, v[2] * d];
  };

  // Euler degrees [x, y, z] of R = Rx Ry Rz (CFrame.Angles order)
  R.eulerOf = function (M) {
    const y = Math.asin(AF.clamp(M[0][2], -1, 1));
    let x, z;
    if (Math.abs(M[0][2]) < 0.99999) { x = Math.atan2(-M[1][2], M[2][2]); z = Math.atan2(-M[0][1], M[0][0]); } else { x = Math.atan2(M[2][1], M[1][1]); z = 0; }
    return [x, y, z].map((a) => a * 180 / Math.PI);
  };
})();
