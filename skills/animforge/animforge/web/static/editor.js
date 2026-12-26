'use strict';
// The clip editor panel of the review screen. Every change becomes edit ops (see animforge/editors/README.md) POSTed to
// /api/clip/<id>/edit, which saves a NEW version and re-runs the gates; the screen then reloads. Before that the change is
// previewed here, on the client, with the same falloff weights as the server.
//   rotate: X/Y/Z sliders (degrees, parent part axes) or drag a limb in a view (turns it about its joint, screen axis)
//   ik: drag a hand / foot dot in a view (side view: forward/back and up/down)     move root: x y z studs
//   key interp at the cursor; onion skin; curves of the selected joint (Euler angles over time) with ease presets
(function () {
  const AF = window.AF, h = AF.h, R = AF.R, m3 = AF.m3;
  const AXC = ['#ff6b6b', '#7be0a5', '#6fb6ff'];
  const PRESETS = [['linear', 'linear'], ['in-out-cubic', 'smooth'], ['out-cubic', 'soft at frame'], ['in-cubic', 'sharp at frame'],
    ['in-out-quad', 'gentle'], ['bezier', 'bezier']];
  const snap = (f) => Math.round(f * 2) / 2;
  const css = (c) => `rgb(${c[0]},${c[1]},${c[2]})`;

  AF.editor = function (S, hooks) {
    const E = { joint: null, rot: [0, 0, 0], root: [0, 0, 0], at: null, falloff: 4, ease: 'in-out-cubic', bez: [0.25, 0.1, 0.25, 1],
      drag: null, onion: false, auto: true, busy: false, moved: null, movedKey: '' };

    const num = (v, step, w) => h('input', { type: 'number', step, value: v, style: { width: (w || 64) + 'px' } });
    const jointSel = h('select', {});
    const atOut = h('span', { class: 'muted' });
    const sl = [0, 1, 2].map((i) => {
      const range = h('input', { type: 'range', min: -180, max: 180, step: 0.5, value: 0 });
      const box = num(0, 0.5);
      const set = (v) => { E.rot[i] = +v || 0; range.value = E.rot[i]; box.value = E.rot[i]; touch(); };
      range.addEventListener('input', () => set(range.value));
      box.addEventListener('input', () => set(box.value));
      range.addEventListener('change', () => { if (E.auto) apply(); });
      return { range, box, row: h('div', { class: 'slider' }, h('b', { style: { color: AXC[i] } }, 'XYZ'[i]), range, box) };
    });
    const fall = h('input', { type: 'range', min: 0, max: 16, step: 0.5, value: E.falloff });
    const fallN = num(E.falloff, 0.5, 56);
    const setFall = (v) => { E.falloff = Math.max(0, +v || 0); fall.value = E.falloff; fallN.value = E.falloff; hooks.redraw(); drawCurves(); };
    fall.addEventListener('input', () => setFall(fall.value));
    fallN.addEventListener('input', () => setFall(fallN.value));
    const easeSel = h('select', {}, (S.detail.eases || Object.keys(AF.EASES).concat('bezier')).map((e) => h('option', { value: e }, e)));
    const bez = E.bez.map((v, i) => { const b = num(v, 0.05, 54); b.addEventListener('input', () => { E.bez[i] = +b.value; hooks.redraw(); drawCurves(); }); return b; });
    const bezRow = h('div', { class: 'row small' }, 'bezier', bez);
    const presetBtns = PRESETS.map(([e, label]) => { const b = h('button', { title: e }, label); b.addEventListener('click', () => setEase(e)); return b; });
    function setEase(e) {
      E.ease = e; easeSel.value = e;
      presetBtns.forEach((b, i) => b.classList.toggle('on', PRESETS[i][0] === e));
      bezRow.style.display = e === 'bezier' ? '' : 'none';
      hooks.redraw(); drawCurves();
    }
    easeSel.addEventListener('change', () => setEase(easeSel.value));
    const rootIn = [0, 1, 2].map((i) => { const b = num(0, 0.05, 64); b.addEventListener('input', () => { E.root[i] = +b.value || 0; touch(); }); return b; });
    const auto = h('input', { type: 'checkbox', checked: E.auto });
    auto.addEventListener('change', () => { E.auto = auto.checked; });
    const onion = h('input', { type: 'checkbox' });
    onion.addEventListener('change', () => { E.onion = onion.checked; hooks.redraw(); });
    const curves = h('canvas', { class: 'curves' });
    curves.addEventListener('mousedown', (ev) => {
      const [px] = R.eventPx(curves, ev), d = window.devicePixelRatio || 1;
      hooks.seek(snap(AF.clamp((px - 8 * d) / (curves.width - 16 * d), 0, 1) * S.data.frames));
    });
    const btn = (label, cls, fn, title) => { const b = h('button', { class: cls || '', title }, label); b.addEventListener('click', fn); return b; };
    const applyBtn = btn('Apply turn', 'primary', () => apply());
    const rootBtn = btn('Apply move', 'primary', () => applyRoot());
    const interpBtns = ['linear', 'constant', 'hermite'].map((k) => btn(k, '', () => commit([{ op: 'set_key_interp', rig: S.rig, frame: snap(S.f), interp: k }], 'key ' + k),
      'set the interpolation of the key at the cursor'));
    const undoBtn = btn('Undo last edit', '', () => hooks.undo(), 'restore the version before the last edit (as a new version)');
    const msg = h('div', { class: 'result' });
    jointSel.addEventListener('change', () => { E.joint = jointSel.value || null; resetTurn(); drawCurves(); hooks.redraw(); });

    const el = h('div', { class: 'panel editor' },
      h('h3', {}, 'Editor'),
      h('div', { class: 'small muted' }, 'Drag a limb in a view to turn it about its joint; drag a dot (hand / foot) for IK. ',
        '(Grabbed close to its joint, a sideways drag turns it: half a degree per pixel.) ',
        'Edits land at the "at" frame and fade out over ± falloff frames. Each applied change is a new version (gates re-run).'),
      h('div', { class: 'section row' }, 'joint', jointSel, 'at', atOut, btn('at cursor', '', () => { E.at = snap(S.f); touch(); })),
      h('div', { class: 'section' }, sl.map((s) => s.row),
        h('div', { class: 'row' }, applyBtn, btn('Reset', '', () => { resetTurn(); resetRoot(); hooks.redraw(); drawCurves(); }),
          h('label', { class: 'small' }, auto, ' apply on release'))),
      h('div', { class: 'section' }, h('div', { class: 'row' }, 'falloff', fall, fallN, 'frames'),
        h('div', { class: 'row' }, 'ease', easeSel), h('div', { class: 'row ease-btns' }, presetBtns), bezRow),
      h('div', { class: 'section row' }, 'move root', rootIn, 'studs', rootBtn),
      h('div', { class: 'section row' }, 'key at cursor:', interpBtns),
      h('div', { class: 'section' }, h('div', { class: 'row' }, h('label', {}, onion, ' onion skin ±2 frames'), undoBtn), curves),
      msg);

    function enabled() {
      const d = S.data, why = blocked();
      return d && !why;
    }
    function blocked() {
      const d = S.data;
      if (!d) return 'loading';
      if (S.detail.keep) return 'KEEP: this clip is locked (only the owner changes its grade)';
      if ((S.detail.locked_rigs || []).includes(S.rig)) return `${S.rig} is graded KEEP: switch to the other rig to edit`;
      if (d.version !== d.current) return `viewing v${d.version}; edits apply to the current version (v${d.current})`;
      if (E.busy) return 'saving...';
      return null;
    }
    function touch() {
      if (E.at == null) E.at = snap(S.f);
      atOut.textContent = String(E.at);
      hooks.redraw(); drawCurves();
    }
    function resetTurn() { E.rot = [0, 0, 0]; sl.forEach((s) => { s.range.value = 0; s.box.value = 0; }); if (!E.root.some((x) => x)) E.at = null; atOut.textContent = E.at == null ? '-' : String(E.at); }
    function resetRoot() { E.root = [0, 0, 0]; rootIn.forEach((b) => { b.value = 0; }); if (!E.rot.some((x) => x)) E.at = null; atOut.textContent = E.at == null ? '-' : String(E.at); }
    const easeOp = () => (E.ease === 'bezier' ? { ease: 'bezier', bezier: E.bez.slice() } : { ease: E.ease });
    const r2 = (v, k = 100) => v.map((x) => Math.round(x * k) / k);

    async function commit(ops, label) {
      const why = blocked();
      if (why) { AF.toast(why, 'warn'); return false; }
      E.busy = true; refreshState();
      try { await hooks.post(ops, label); return true; } catch (e) { return false; } finally { E.busy = false; refreshState(); }
    }
    async function apply() {
      if (!E.joint || !E.rot.some((x) => Math.abs(x) > 1e-6)) return;
      const op = Object.assign({ op: 'rotate', rig: S.rig, frame: E.at == null ? snap(S.f) : E.at, joint: E.joint, rotate: r2(E.rot), falloff: E.falloff }, easeOp());
      if (await commit([op], `turn ${E.joint}`)) { resetTurn(); }
    }
    async function applyRoot() {
      if (!E.root.some((x) => Math.abs(x) > 1e-6)) return;
      const op = Object.assign({ op: 'move_root', rig: S.rig, frame: E.at == null ? snap(S.f) : E.at, offset: r2(E.root, 1000), falloff: E.falloff }, easeOp());
      if (await commit([op], 'move root')) { resetRoot(); }
    }

    function preview() {
      if (!enabled() || E.at == null) return null;
      if (E.joint && E.rot.some((x) => Math.abs(x) > 1e-6)) {
        return { kind: 'rotate', joint: E.joint, D: m3.euler(...E.rot), frame: E.at, falloff: E.falloff, ease: E.ease, bezier: E.bez };
      }
      if (E.root.some((x) => Math.abs(x) > 1e-6)) return { kind: 'root', offset: E.root.slice(), frame: E.at, falloff: E.falloff, ease: E.ease, bezier: E.bez };
      return null;
    }
    function moved() {
      const key = S.data.version + '|' + S.rig + '|' + E.joint;
      if (E.movedKey !== key) { E.moved = R.below(S.data, E.joint); E.movedKey = key; }
      return E.moved;
    }
    function highlight() {
      if (!E.joint || !S.data) return [];
      const j = S.data.joints.find((x) => x.name === E.joint);
      return j ? [j.part1, 'tool:' + j.part1] : [];
    }
    function handles(mats) {
      if (!enabled()) return [];
      return Object.entries(S.data.effectors).filter(([, e]) => mats[e.part]).map(([name, e]) => {
        const dragging = E.drag && E.drag.kind === 'ik' && E.drag.name === name;
        return { name, p: dragging ? E.drag.p : R.apply(mats[e.part], e.point), color: css(S.data.colors[e.part] || [220, 220, 220]), on: dragging };
      });
    }
    function jointFor(part) {
      if (!part) return null;
      const name = part.startsWith('tool:') ? (S.data.attach[part] || part.slice(5)) : part;
      const j = S.data.joints.find((x) => x.part1 === name);
      return j ? j.name : null;
    }
    function selectJoint(name) {
      if (name === E.joint) return;
      E.joint = name; jointSel.value = name || ''; resetTurn(); drawCurves();
    }
    const angle = (px, py, c) => Math.atan2(-(py - c[1]), px - c[0]);

    // pointer events from the view canvases: true = handled
    function pointer(type, cam, fit, px, py, ev, mats, sample) {
      if (type === 'down') {
        if (!enabled()) return false;
        const hd = R.hit(cam, fit, handles(mats), px, py);
        if (hd) { E.drag = { kind: 'ik', name: hd.name, p: hd.p, p0: hd.p, cam, fit }; hooks.redraw(); return true; }
        const part = R.pick(cam, fit, mats, S.data.parts, px, py);
        const joint = jointFor(part);
        if (!joint) return false;
        selectJoint(joint);
        const jf = R.jointFrame(S.data, sample, joint);
        if (!jf) return true;
        if (E.at == null) E.at = snap(S.f);
        const c = R.project(cam, fit, jf.pivot), near = Math.hypot(px - c[0], py - c[1]) < 40 * (window.devicePixelRatio || 1);
        E.drag = { kind: 'rot', cam, fit, c, a0: angle(px, py, c), base: m3.euler(...E.rot), R0: jf.R0, x0: px, y0: py, moved: false, near };
        touch();
        return true;
      }
      const d = E.drag;
      if (!d) return false;
      if (type === 'move') {
        if (d.kind === 'ik') { d.p = R.unproject(d.cam, d.fit, px, py, d.p0); hooks.redraw(); return true; }
        if (Math.hypot(px - d.x0, py - d.y0) > 3) d.moved = true;
        let da = angle(px, py, d.c) - d.a0;
        while (da > Math.PI) da -= 2 * Math.PI;
        while (da < -Math.PI) da += 2 * Math.PI;
        const deg = d.near ? -(px - d.x0) / (window.devicePixelRatio || 1) * 0.5 : da * 180 / Math.PI, f = d.cam.f;
        const G = m3.rotvec([-f[0] * deg, -f[1] * deg, -f[2] * deg]);
        E.rot = R.eulerOf(m3.mul(m3.mul(m3.mul(m3.T(d.R0), G), d.R0), d.base)).map((x) => Math.round(x * 10) / 10);
        sl.forEach((s, i) => { s.range.value = E.rot[i]; s.box.value = E.rot[i]; });
        touch();
        return true;
      }
      if (type === 'up') {
        E.drag = null;
        if (d.kind === 'ik') {
          if (Math.hypot(d.p[0] - d.p0[0], d.p[1] - d.p0[1], d.p[2] - d.p0[2]) > 0.01) {
            commit([Object.assign({ op: 'ik', rig: S.rig, frame: snap(S.f), effector: d.name, target: r2(d.p, 1000), falloff: E.falloff }, easeOp())], 'IK ' + d.name);
          }
          hooks.redraw();
        } else if (d.moved && E.auto) apply();
        return true;
      }
      return false;
    }

    // the selected joint's turn (Euler degrees in its parent's axes) over the clip; dashed = with the edit being previewed
    function drawCurves() {
      const c = curves;
      R.size(c);
      const g = c.getContext('2d'), d = window.devicePixelRatio || 1, W = c.width, H = c.height;
      g.clearRect(0, 0, W, H);
      g.font = `${Math.round(10 * d)}px system-ui, sans-serif`;
      const data = S.data;
      if (!data || !E.joint || !data.local[E.joint]) { g.fillStyle = '#7d8596'; g.fillText('pick a joint (or click a limb) to see its curves', 10 * d, 20 * d); return; }
      const L = data.local[E.joint], n = data.frames, X = (f) => 8 * d + f / n * (W - 16 * d);
      const pv = preview();
      let P = null;
      if (pv && pv.kind === 'rotate' && pv.joint === E.joint) {
        const rv = R.rotvecOf(pv.D), ease = AF.easeFn(pv.ease, pv.bezier), period = data.loop ? n : 0;
        P = L.map((a, i) => {
          const w = AF.weight(data.samples[i].f, pv.frame, pv.falloff, ease, period);
          if (w <= 1e-6) return a;
          const e = R.eulerOf(m3.mul(m3.rotvec([rv[0] * w, rv[1] * w, rv[2] * w]), m3.euler(...a)));
          return e.map((v, k) => v + 360 * Math.round((a[k] - v) / 360));
        });
      }
      let lo = Infinity, hi = -Infinity;
      for (const s of [L, P]) if (s) for (const a of s) for (const v of a) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
      if (hi - lo < 10) { const m = (hi + lo) / 2; lo = m - 5; hi = m + 5; }
      const Y = (v) => H - 14 * d - (v - lo) / (hi - lo) * (H - 28 * d);
      if (E.at != null && E.falloff > 0) {                     // the edit's weight profile
        const ease = AF.easeFn(E.ease, E.bez);
        g.fillStyle = 'rgba(255,210,74,0.12)';
        g.beginPath(); g.moveTo(X(Math.max(0, E.at - E.falloff)), H);
        for (let f = Math.max(0, E.at - E.falloff); f <= Math.min(n, E.at + E.falloff) + 1e-9; f += 0.25) g.lineTo(X(f), H - AF.weight(f, E.at, E.falloff, ease, 0) * (H - 10 * d));
        g.lineTo(X(Math.min(n, E.at + E.falloff)), H); g.closePath(); g.fill();
      }
      g.strokeStyle = '#2c303b'; g.lineWidth = 1;
      for (const k of data.keys) { const x = Math.round(X(k.f)) + 0.5; g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke(); }
      for (const [s, dash] of [[L, []], [P, [4 * d, 3 * d]]]) {
        if (!s) continue;
        g.setLineDash(dash);
        for (let k = 0; k < 3; k++) {
          g.strokeStyle = AXC[k]; g.lineWidth = 1.5 * d; g.beginPath();
          s.forEach((a, i) => { const x = X(data.samples[i].f), y = Y(a[k]); if (i) g.lineTo(x, y); else g.moveTo(x, y); });
          g.stroke();
        }
      }
      g.setLineDash([]);
      g.strokeStyle = '#fff'; g.beginPath(); g.moveTo(X(S.f), 0); g.lineTo(X(S.f), H); g.stroke();
      g.fillStyle = '#9aa3b2';
      g.fillText(`${E.joint}  ${hi.toFixed(0)}°`, 8 * d, 11 * d);
      g.fillText(`${lo.toFixed(0)}°`, 8 * d, H - 3 * d);
      const i = Math.min(L.length - 1, Math.max(0, Math.round(S.f / data.step)));
      g.fillText(L[i].map((v, k) => 'xyz'[k] + ' ' + v.toFixed(1)).join('  '), W - 170 * d, 11 * d);
    }

    function refreshState() {
      const why = blocked();
      msg.textContent = why && why !== 'loading' ? why : '';
      for (const b of [applyBtn, rootBtn, ...interpBtns, undoBtn]) b.disabled = !!why;
    }
    function refresh() {                    // new data (another version / rig)
      const names = (S.detail.joints[S.rig] || []);
      jointSel.innerHTML = '';
      AF.put(jointSel, h('option', { value: '' }, '(pick)'), names.map((n) => h('option', { value: n }, n)));
      if (!names.includes(E.joint)) E.joint = null;
      jointSel.value = E.joint || '';
      E.movedKey = '';
      resetTurn(); resetRoot();
      setEase(E.ease);
      refreshState();
      drawCurves();
    }
    return { el, refresh, preview, moved, handles, pointer, drawCurves, highlight, onion: () => E.onion, enabled, refreshState };
  };
})();
