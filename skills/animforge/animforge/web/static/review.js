'use strict';
// The review screen #/review/<clip id>[?rig=R15&v=3]: the reference video frame next to the result from 4 angles (box
// renderer), player (play / pause, frame step, 1x / 0.25x, loop, R6 / R15), timeline (keys, failing gate frames, markers you
// drag / add / delete), gate rows, approve / reject (the same functions as af approve / af reject), marker sounds, the editor,
// the Beats panel (beats.js: the clip's beat sheet and the owner's Beats OK) and the Match panel (match.js: the video's key frames and their Match OK).
(function () {
  const AF = window.AF, h = AF.h, R = AF.R;
  const isOnline = (s) => /^(rbxassetid:|https?:)/i.test(s) || /^\d+$/.test(s);
  const failName = (x) => (typeof x === 'string' ? x : `${x.rig}:${x.gate}`);

  // a clip that is not made yet, with its beat sheet and its match: both come before the posing
  async function notMade(el, id, err) {
    const beats = AF.beatsPanel(id), match = AF.matchPanel(id);
    const [b, m] = await Promise.all([beats.load(), match.load()]);
    if (!(b && b.beats) && !(m && m.status)) throw err;
    AF.put(el, h('div', { class: 'review-head' }, h('a', { href: '#/' }, '← Library'), h('h2', {}, id), h('span', { class: 'badge NEW' }, 'not made yet')),
      [match, beats].map((p) => h('div', { style: { marginTop: '10px' } }, p.el)));
  }

  AF.views.review = async function (el, params) {
    const id = params.id;
    const S = { id, rig: params.rig || null, version: params.v ? +params.v : null, f: 0, playing: false, speed: 1, loop: true,
      data: null, detail: null, gateSel: null, muted: false, undo: [], mats: null, sample: null };
    let alive = true, raf = 0, last = 0, dirty = true, dragView = null, refGen = 0;
    const fits = [], refCache = new Map(), refFailed = new Set(), warned = new Set(), regionStep = {};
    let soundNames = {};
    AF.api('/api/sounds').then((d) => { soundNames = d.sounds || {}; }).catch(() => {});
    const base = AF.clipPath(id);

    try { S.detail = await AF.api(base); } catch (e) {
      if ((e.data || {}).error !== 'E_NO_CLIP') throw e;
      return notMade(el, id, e);
    }
    const rigs = Object.keys(S.detail.joints).sort();
    if (!S.rig || !rigs.includes(S.rig)) S.rig = rigs.includes('R15') ? 'R15' : rigs[0];

    // ------------------------------------------------------------------------------------------------ layout
    const btn = (label, fn, cls, title) => { const b = h('button', { class: cls || '', title }, label); b.addEventListener('click', fn); return b; };
    const gradeB = h('span', { class: 'badge' }), goldB = h('span', { class: 'badge gold' }, 'gold');
    const verSel = h('select', { title: 'version' });
    const rigBtns = rigs.map((r) => btn(r, () => { S.rig = r; load(true); }));
    const sheetA = h('a', { target: '_blank' }, 'contact sheet');
    const restoreB = btn('Restore this version', () => restore(S.data.version), '', 'make this older version current again (as a new version)');
    const headInfo = h('span', { class: 'muted' });
    const refImg = h('img', { alt: '' }), refLabel = h('div', { class: 'label' });
    const refBox = h('div', { class: 'refbox' }, refLabel, refImg);
    const canv = R.CAMS.map((cam) => h('canvas', { title: cam.name }));
    const views = h('div', { class: 'views strip' }, canv);
    const playB = btn('▶', () => toggle(), 'primary', 'play / pause (space)');
    const speedB = btn('1x', () => { S.speed = S.speed === 1 ? 0.25 : 1; speedB.textContent = S.speed + 'x'; speedB.classList.toggle('on', S.speed !== 1); }, '', 'speed');
    const loopB = btn('loop', () => { S.loop = !S.loop; loopB.classList.toggle('on', S.loop); }, 'on', 'loop');
    const muteB = btn('sound on', () => { S.muted = !S.muted; muteB.textContent = S.muted ? 'sound off' : 'sound on'; }, '', 'marker sounds');
    const layoutB = btn('2 x 2', () => { views.classList.toggle('strip'); layoutB.textContent = views.classList.contains('strip') ? '2 x 2' : '1 row'; dirty = true; });
    const frameOut = h('span', { class: 'frame' });
    const tlc = h('canvas', { class: 'timeline' });
    const gatesP = h('div', { class: 'panel gates' });
    const reviewP = h('div', { class: 'panel' });
    const marksP = h('div', { class: 'panel' });
    const editor = AF.editor(S, { post: postOps, redraw: () => { dirty = true; }, seek, undo });

    el.append(
      h('div', { class: 'review-head' }, h('a', { href: '#/' }, '← Library'), h('h2', {}, id), gradeB, goldB, verSel, restoreB, rigBtns, sheetA, headInfo),
      h('div', { class: 'stage' }, refBox, views),
      h('div', { class: 'controls' }, btn('⏮', () => seek(0), '', 'first frame (Home)'), btn('◀', () => step(-1), '', 'back a frame (←)'), playB,
        btn('▶|', () => step(1), '', 'forward a frame (→)'), btn('⏭', () => seek(S.data.frames), '', 'last frame (End)'), frameOut, speedB, loopB, muteB, layoutB,
        h('span', { class: 'muted small' }, 'timeline: drag to scrub (shift = half frames) · drag a marker to move it · double-click the marker lane to add · select + Delete removes')),
      tlc,
      h('div', { class: 'cols' }, h('div', {}, gatesP, h('div', { style: { height: '10px' } }), reviewP), editor.el, marksP));
    const beats = AF.beatsPanel(id), match = AF.matchPanel(id);
    el.append(h('div', { style: { marginTop: '10px' } }, beats.el), h('div', { style: { marginTop: '10px' } }, match.el));
    beats.load();
    match.load();

    const timeline = new AF.Timeline(tlc, { frames: 1, loop: false, keys: [], markers: [], bad: {}, editable: false, onSeek: seek,
      onMarkerMove: (m, to) => postOps([{ op: 'marker', action: 'move', name: m.name, frame: m.frame, to }], `move ${m.name}`).catch(() => timeline.draw()),
      onMarkerAdd: (f) => postOps([{ op: 'marker', action: 'add', name: addName.value, frame: f }], `add ${addName.value}`).catch(() => {}),
      onSelect: () => {} });

    // ------------------------------------------------------------------------------------------------ data
    async function reloadDetail() { S.detail = await AF.api(base); }
    async function load(keepFrame) {
      const qs = new URLSearchParams({ rig: S.rig, step: '0.5' });
      if (S.version) qs.set('version', S.version);
      let d;
      try { d = await AF.api(base + '/frames?' + qs); } catch (e) { AF.toast(AF.errText(e), 'err'); return; }
      if (!alive) return;
      S.data = d;
      S.f = keepFrame ? Math.min(S.f, d.frames) : 0;
      rigBtns.forEach((b, i) => b.classList.toggle('on', rigs[i] === S.rig));
      verSel.innerHTML = '';
      for (const v of d.versions) verSel.append(h('option', { value: v }, `v${v}${v === d.current ? ' (current)' : ''}`));
      verSel.value = d.version;
      restoreB.style.display = d.version !== d.current ? '' : 'none';
      header();
      timeline.set({ frames: d.frames, loop: d.loop, keys: d.keys, markers: d.markers, bad: badMap(), editable: () => editor.enabled() });
      gatesPanel(); reviewPanel(); marksPanel();
      editor.refresh();
      preloadRefs();
      dirty = true;
    }
    verSel.addEventListener('change', () => { const v = +verSel.value; S.version = v === S.data.current ? null : v; load(true); });

    function header() {
      const m = S.detail.clip, d = S.data;
      gradeB.className = 'badge ' + (m.grade || ''); gradeB.textContent = m.grade || 'no grade';
      if (S.detail.locked_rigs.length) gradeB.textContent += ` (KEEP: ${S.detail.locked_rigs.join(', ')})`;
      goldB.style.display = m.gold ? '' : 'none';
      sheetA.style.display = S.detail.files.sheet ? '' : 'none';
      if (S.detail.files.sheet) sheetA.href = S.detail.files.sheet;
      headInfo.textContent = `${d.frames} frames @ ${d.fps} fps${d.loop ? ', loop' : ''} · review: ${(S.detail.review || {}).status || '-'}` +
        (d.prop ? ` · prop ${d.prop}` : '') + (m.type ? ` · ${m.type}` : '');
    }
    function gateRows() { const g = S.data.gates; return g && g.rigs[S.rig] ? g.rigs[S.rig].gates : null; }
    function badMap() {
      const out = {}, rows = gateRows();
      if (!rows) return out;
      for (const [name, r] of Object.entries(rows)) for (const f of r.bad || []) (out[f] = out[f] || []).push(name);
      return out;
    }
    const sampleAt = (f) => S.data.samples[AF.clamp(Math.round(f / S.data.step), 0, S.data.samples.length - 1)];
    const wrap = (f) => (S.data.loop ? ((f % S.data.frames) + S.data.frames) % S.data.frames : AF.clamp(f, 0, S.data.frames));

    // ------------------------------------------------------------------------------------------------ panels
    const SAY = ['penetration', 'tool_floor', 'limits', 'head', 'feet', 'jitter'];      // the rows whose "allowed" text says why a number over the limit passes
    function gatesPanel() {
      const rows = gateRows(), d = S.data;
      gatesP.innerHTML = '';
      AF.put(gatesP, h('h3', {}, `Gates ${S.rig}`), d.gates_stale ? h('div', { class: 'warn small' }, `these gates are for another version: re-run them`) : null);
      if (!rows) gatesP.append(h('div', { class: 'muted' }, d.gates ? `no ${S.rig} gates` : 'gates not run for this version'));
      for (const [name, r] of Object.entries(rows || {})) {
        const row = h('div', { class: 'g' + (S.gateSel === name ? ' sel' : '') },
          h('b', {}, name), h('span', { class: r.warn ? 'warn' : r.ok ? 'ok' : r.accepted ? 'warn' : 'fail' }, r.warn ? 'LOOK' : r.ok ? 'ok' : 'FAIL'),
          h('span', {}, `${AF.fmt(r.value, 3)}${r.limit != null ? ' / ' + AF.fmt(r.limit, 3) : ''}${r.frames ? ' · frames ' + r.frames : ''}`),
          !r.ok && (r.why || r.fix) ? h('div', { class: 'why' }, r.why || '', r.fix && !r.accepted ? h('div', {}, 'fix: ' + r.fix) : null) : null,
          r.accepted ? h('div', { class: 'why' }, 'you accepted this on this clip: ' + r.accepted) : null,
          r.kept ? h('div', { class: 'why' }, 'kept on purpose, the move wins: ' + r.kept) : null,
          r.warn ? h('div', { class: 'why' }, r.warn + '; look at it yourself') : null,
          r.allowed && SAY.includes(name) && !r.kept && !r.accepted ? h('div', { class: 'why' }, 'allowed: ' + r.allowed) : null,
          r.note ? h('div', { class: 'why' }, r.note) : null);
        row.addEventListener('click', () => {
          S.gateSel = S.gateSel === name ? null : name;
          timeline.highlight = S.gateSel ? new Set(r.bad || []) : null;
          if (S.gateSel && (r.bad || []).length) seek(r.bad[0]);
          gatesPanel(); timeline.draw();
        });
        gatesP.append(row);
      }
      const fails = (d.gates && d.gates.fails) || [], acc = (d.gates && d.gates.accepted) || [], look = (d.gates && d.gates.warnings) || [];
      const passed = ['all gates pass', acc.length ? `${acc.length} accepted by the owner by name` : '', look.length ? `${look.length} to look at` : ''];
      gatesP.append(h('div', { class: 'row', style: { marginTop: '8px' } }, btn('Re-run gates', regate, '', 'run the automatic gates on the current version'),
        h('span', { class: fails.length ? 'fail small' : 'ok small' }, d.gates ? (fails.length ? 'FAIL ' + fails.map(failName).join(', ') : passed.filter(Boolean).join(', ')) : '')));
    }
    async function regate() {
      try { AF.toast('running gates...', 'ok', 2000); await AF.post(base + '/gates'); await reloadDetail(); await load(true); AF.toast('gates re-run'); } catch (e) { AF.toast(AF.errText(e), 'err'); }
    }

    function reviewPanel() {
      const r = S.detail.review || {}, m = S.detail.clip;
      const note = h('textarea', { rows: 2, placeholder: 'note: why (required)' });
      const tags = h('input', { placeholder: 'tags (approve): heavy, slash' });
      const frames = h('input', { placeholder: 'frames (reject): 12-14' });
      const general = h('input', { type: 'checkbox' });
      const force = h('input', { type: 'checkbox' });
      const gatesOk = (m.gates || {}).ok;
      const out = h('div', { class: 'result' });
      const send = async (what, body) => {
        try {
          const res = await AF.post(base + '/' + what, body);
          out.textContent = (res.text || []).join('\n') + (res.next ? '\nnext: ' + res.next.join(' | ') : '');
          AF.toast((res.text || [what + ' saved']).join('\n'));
          await reloadDetail(); header(); reviewPanel();
        } catch (e) { out.textContent = AF.errText(e); AF.toast(AF.errText(e), 'err'); }
      };
      reviewP.innerHTML = '';
      AF.put(reviewP, h('h3', {}, 'Review'),
        h('div', { class: 'kv' }, h('div', {}, 'status'), h('div', {}, r.status || '-'), h('div', {}, 'grade'), h('div', {}, m.grade || '-'),
          h('div', {}, 'gold'), h('div', {}, m.gold ? `yes (v${m.gold_version || '?'})` : 'no')),
        (r.history || []).slice(-3).map((x) => h('div', { class: 'small muted' }, `${x.when || ''} ${x.by || ''}: ${x.verdict || ''} v${x.version || '?'}: ${x.note || ''}`)),
        note, h('div', { class: 'row' }, tags, frames),
        h('div', { class: 'row' },
          btn('Approve', () => send('approve', { note: note.value, tags: tags.value, force: force.checked }), 'good', 'af approve: into the Gold Library'),
          gatesOk ? null : h('label', { class: 'small', title: 'approve although the gates fail (your call)' }, force, ' even if gates fail'),
          btn('Reject', () => send('reject', { note: note.value, frames: frames.value, general: general.checked }), 'bad', 'af reject'),
          h('label', { class: 'small', title: 'also propose the note as a general rule (RULE_PROPOSALS.md)' }, general, ' general rule')),
        out);
    }

    const addName = h('select', {}, (S.detail.markers || ['Hit']).map((n) => h('option', { value: n }, n)));
    function marksPanel() {
      const d = S.data, ev = d.events || {};
      const markers = d.markers || [], names = [...new Set(markers.map((m) => m.name))];
      const addF = h('input', { type: 'number', step: 1, min: 0, max: d.frames, value: Math.round(S.f), style: { width: '64px' } });
      const sMarker = h('select', {}, names.map((n) => h('option', { value: n }, n)));
      const sPath = h('input', { placeholder: 'rbxasset://sounds/swordslash.wav or a file in the AnimForge folder', style: { width: '100%' } });
      const sVol = h('input', { type: 'number', step: 0.05, min: 0, max: 1, value: 0.5, style: { width: '64px' } });
      const sPitch = h('input', { type: 'number', step: 0.05, min: 0.25, max: 4, value: 1, style: { width: '64px' } });
      const vMarker = h('select', {}, names.map((n) => h('option', { value: n }, n)));
      const vName = h('input', { placeholder: 'effect: Slash' });
      const ops = (o, label) => postOps(o, label).catch(() => {});
      marksP.innerHTML = '';
      AF.put(marksP, h('h3', {}, 'Markers'),
        h('ul', { class: 'events' }, markers.map((m) => h('li', {}, h('b', { style: { color: AF.MARKER_COLORS[m.name] || '#9fb3c8' } }, m.name), ` @ ${m.frame} `,
          btn('go', () => seek(m.frame)), btn('×', () => ops([{ op: 'marker', action: 'delete', name: m.name, frame: m.frame }], `delete ${m.name}`), '', 'delete')))),
        h('div', { class: 'row' }, addName, 'at', addF, btn('Add marker', () => ops([{ op: 'marker', action: 'add', name: addName.value, frame: +addF.value }], `add ${addName.value}`))),
        h('h3', { style: { marginTop: '12px' } }, 'Sounds (play on markers)'),
        h('ul', { class: 'events' }, (ev.sound || []).map((s, i) => h('li', {}, `${s.marker}: ${s.sound} (vol ${s.volume}, pitch ${s.pitch}) `,
          btn('▶', () => playSound(s, true), '', 'play now'), btn('×', () => ops([{ op: 'event', kind: 'sound', action: 'delete', index: i }], 'delete sound'), '', 'delete')))),
        names.length ? h('div', {}, h('div', { class: 'row' }, sMarker, 'vol', sVol, 'pitch', sPitch), sPath,
          btn('Add sound', () => ops([{ op: 'event', kind: 'sound', action: 'add', marker: sMarker.value, sound: sPath.value.trim(), volume: +sVol.value, pitch: +sPitch.value }], 'add sound')))
          : h('div', { class: 'muted small' }, 'add a marker first'),
        h('h3', { style: { marginTop: '12px' } }, 'VFX'),
        h('ul', { class: 'events' }, (ev.vfx || []).map((v, i) => h('li', {}, `${v.marker}: ${v.effect || v.name || ''} `,
          btn('×', () => ops([{ op: 'event', kind: 'vfx', action: 'delete', index: i }], 'delete vfx'), '', 'delete')))),
        names.length ? h('div', { class: 'row' }, vMarker, vName, btn('Add VFX', () => ops([{ op: 'event', kind: 'vfx', action: 'add', marker: vMarker.value, effect: vName.value.trim() }], 'add vfx'))) : null);
    }

    // ------------------------------------------------------------------------------------------------ edits
    async function postOps(ops, label) {
      AF.toast(`saving: ${label}...`, 'ok', 2500);
      try {
        const res = await AF.post(base + '/edit', { ops, by: 'owner' });
        const same = res.version === res.parent;
        const lines = [`${label}: ${same ? `v${res.version} kept (events only)` : `v${res.version} (from v${res.parent})`}`];
        if ((res.gates_changed || []).length) lines.push('gates: ' + res.gates_changed.join('; '));
        if (res.gates && !res.gates.ok) lines.push('still failing: ' + (res.gates.fails || []).join(', '));
        for (const w of res.warnings || []) lines.push('note: ' + w);
        AF.toast(lines.join('\n'), res.gates && !res.gates.ok ? 'warn' : 'ok', 9000);
        if (!same) S.undo.push(res.parent);
        S.version = null;
        await reloadDetail();
        await load(true);
        return res;
      } catch (e) { AF.toast(AF.errText(e), 'err'); throw e; }
    }
    async function restore(v) {
      try {
        const res = await AF.post(base + '/restore', { version: v });
        AF.toast(`v${res.restored} restored as v${res.version}`);
        S.version = null;
        await reloadDetail(); await load(true);
        return res;
      } catch (e) { AF.toast(AF.errText(e), 'err'); return null; }
    }
    async function undo() {
      const d = S.data, prev = d.versions.filter((x) => x < d.current);
      const v = S.undo.length ? S.undo[S.undo.length - 1] : prev[prev.length - 1];
      if (!v) { AF.toast('nothing to undo', 'warn'); return; }
      if (!window.confirm(`Undo: restore v${v} as a new version of ${id}?`)) return;
      if (await restore(v)) S.undo.pop();
    }

    // ------------------------------------------------------------------------------------------------ reference frames
    const refKey = (k) => `${S.rig}|${S.data.version}|${k}`;
    const refUrl = (k) => `${base}/ref?frame=${k}&rig=${S.rig}&version=${S.data.version}&h=480`;
    function preloadRefs() {
      const d = S.data, gen = ++refGen, n = Math.floor(d.frames);
      if (!d.reference.has) return;
      let next = 0, active = 0;
      const pump = () => {
        while (alive && gen === refGen && active < 3 && next <= n) {
          const k = next++, key = refKey(k);
          if (refCache.has(key) || refFailed.has(key)) continue;
          active++;
          const im = new Image();
          im.onload = () => { refCache.set(key, im); active--; if (k === Math.round(S.f)) dirty = true; pump(); };
          im.onerror = () => { refFailed.add(key); active--; pump(); };
          im.src = refUrl(k);
        }
      };
      pump();
    }
    function showRef(k) {
      const d = S.data;
      if (!d.reference.has) { refImg.style.display = 'none'; refLabel.textContent = 'no reference video for this clip'; return; }
      const key = refKey(k), im = refCache.get(key);
      refImg.style.display = '';
      if (im) { if (refImg.src !== im.src) refImg.src = im.src; refLabel.textContent = `reference frame ${d.reference.start != null ? d.reference.start + k : k}`; }
      else refLabel.textContent = refFailed.has(key) ? `reference frame ${k}: not available` : `loading reference frame ${k}...`;
    }

    // ------------------------------------------------------------------------------------------------ sounds
    // logical names (footstep, whoosh, impact, thud) play the same Roblox install files as BuiltinSounds.luau, footsteps
    // cycling through the file's step regions; +- pitch_random / volume_random like the runtime
    function playSound(ev, now) {
      if (S.muted && !now) return;
      const src = String(ev.sound || '');
      if (!src) return;
      const def = soundNames[src.toLowerCase()];
      if (isOnline(def ? def.id : src)) {
        if (!warned.has(src)) { warned.add(src); AF.toast(`${src} is an online sound: only local files play here`, 'warn'); }
        return;
      }
      const jitter = (k) => 1 + (Math.random() * 2 - 1) * (+k || 0);
      let url = '/api/file?path=' + encodeURIComponent(src);
      if (def && def.regions && def.regions.length) {
        const k = (regionStep[src] = ((regionStep[src] == null ? -1 : regionStep[src]) + 1) % def.regions.length);
        url += `#t=${def.regions[k][0]},${def.regions[k][1]}`;
      }
      const a = new Audio(url);
      a.volume = AF.clamp((ev.volume == null ? 0.5 : +ev.volume) * (def ? def.volume : 1) * jitter(ev.volume_random), 0, 1);
      a.preservesPitch = false; a.mozPreservesPitch = false; a.webkitPreservesPitch = false;
      a.playbackRate = AF.clamp((ev.pitch == null ? 1 : +ev.pitch) * (def ? def.pitch : 1) * jitter(ev.pitch_random), 0.25, 4);
      a.play().catch(() => { if (!warned.has(src)) { warned.add(src); AF.toast(`cannot play ${src}: not a local file inside the AnimForge folder or Roblox's content\\sounds`, 'warn'); } });
    }
    function fire(a, b) {                            // markers in (a, b]
      for (const m of S.data.markers || []) {
        if (m.frame > a && m.frame <= b) for (const ev of (S.data.events || {}).sound || []) if (ev.marker === m.name) playSound(ev);
      }
    }

    // ------------------------------------------------------------------------------------------------ player
    function toggle() { if (!S.data) return; if (!S.playing && !S.loop && S.f >= S.data.frames) S.f = 0; S.playing = !S.playing; playB.textContent = S.playing ? '⏸' : '▶'; }
    function seek(f) { if (!S.data) return; S.f = AF.clamp(f, 0, S.data.frames); dirty = true; }
    function step(k) { S.playing = false; playB.textContent = '▶'; seek(Math.round(S.f) + k); }
    function tick(t) {
      if (!alive) return;
      raf = requestAnimationFrame(tick);
      const dt = last ? Math.min(0.1, (t - last) / 1000) : 0;
      last = t;
      if (S.playing && S.data) {
        const n = S.data.frames, prev = S.f;
        let f = prev + dt * S.data.fps * S.speed;
        if (f >= n) {
          fire(prev, n);
          if (S.loop) { f %= n; fire(-1e-9, f); } else { f = n; S.playing = false; playB.textContent = '▶'; }
        } else fire(prev, f);
        S.f = f; dirty = true;
      }
      if (dirty) { dirty = false; draw(); }
    }
    function draw() {
      const d = S.data;
      if (!d) return;
      const s = sampleAt(S.f), pv = editor.preview(), moved = pv && pv.kind === 'rotate' ? editor.moved() : null;
      const mats = R.previewMats(d, s, pv, moved);
      S.mats = mats; S.sample = s;
      const ghosts = editor.onion() ? [-2, -1, 1, 2].map((k) => ({ mats: R.previewMats(d, sampleAt(wrap(S.f + k)), pv, moved),
        color: k < 0 ? '#5b9bff' : '#ff9a4d', alpha: Math.abs(k) === 1 ? 0.42 : 0.24 })) : [];
      const handles = editor.handles(mats), hi = editor.highlight();
      const bad = timeline.o.bad[Math.round(S.f)];
      canv.forEach((c, i) => {
        R.size(c);
        fits[i] = R.draw(c, R.CAMS[i], { mats, sizes: d.parts, colors: d.colors, floor: d.floor, ghosts, highlight: hi, handles,
          sub: i === 0 ? `frame ${S.f.toFixed(1)}${bad ? '  FAIL ' + bad.join(', ') : ''}` : '', dim: !!bad && i === 0 });
      });
      timeline.setCursor(S.f);
      frameOut.textContent = `frame ${S.f.toFixed(1)} / ${d.frames}  (v${d.version} ${S.rig})`;
      showRef(Math.round(S.f));
      editor.drawCurves();
    }

    // ------------------------------------------------------------------------------------------------ input
    canv.forEach((c, i) => c.addEventListener('mousedown', (ev) => {
      if (ev.button !== 0 || !fits[i] || !S.mats) return;
      const [px, py] = R.eventPx(c, ev);
      if (editor.pointer('down', R.CAMS[i], fits[i], px, py, ev, S.mats, S.sample)) {
        ev.preventDefault(); S.playing = false; playB.textContent = '▶'; dragView = i; c.classList.add('drag'); dirty = true;
      }
    }));
    const onMove = (ev) => {
      if (dragView == null) return;
      const c = canv[dragView], [px, py] = R.eventPx(c, ev);
      editor.pointer('move', R.CAMS[dragView], fits[dragView], px, py, ev, S.mats, S.sample);
    };
    const onUp = (ev) => {
      if (dragView == null) return;
      const c = canv[dragView], [px, py] = R.eventPx(c, ev);
      c.classList.remove('drag');
      const i = dragView;
      dragView = null;
      editor.pointer('up', R.CAMS[i], fits[i], px, py, ev, S.mats, S.sample);
      dirty = true;
    };
    const onKey = (ev) => {
      if (/^(INPUT|TEXTAREA|SELECT)$/.test((ev.target || {}).tagName || '')) return;
      if (ev.key === ' ') { ev.preventDefault(); toggle(); } else if (ev.key === 'ArrowLeft') step(-1); else if (ev.key === 'ArrowRight') step(1);
      else if (ev.key === 'Home') seek(0); else if (ev.key === 'End') seek(S.data.frames);
      else if ((ev.key === 'Delete' || ev.key === 'Backspace') && timeline.sel && timeline.editable()) {
        const m = timeline.sel; timeline.sel = null;
        postOps([{ op: 'marker', action: 'delete', name: m.name, frame: m.frame }], `delete ${m.name}`).catch(() => {});
      }
    };
    const onResize = () => { dirty = true; };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    window.addEventListener('keydown', onKey);
    window.addEventListener('resize', onResize);

    S.timeline = timeline; S.editor = editor; S.fits = fits; S.canvases = canv;
    AF.current = S;                                  // the open review, for the browser console (and UI tests)
    await load(false);
    raf = requestAnimationFrame(tick);
    return () => {
      alive = false; cancelAnimationFrame(raf); timeline.destroy();
      if (AF.current === S) AF.current = null;
      window.removeEventListener('mousemove', onMove); window.removeEventListener('mouseup', onUp);
      window.removeEventListener('keydown', onKey); window.removeEventListener('resize', onResize);
    };
  };
})();
