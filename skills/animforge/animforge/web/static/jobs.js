'use strict';
// New job (#/new): a video (dropped, uploaded to Jobs\_uploads first) or a text prompt, trim, the character to track (click
// it on the preview), rigs, type, weapon / tool, style and sliders; or a batch (a folder of videos / a long video).
// Job view (#/job/<id>): stages from job.json and the tail of log.jsonl, refreshed every second; the Beats panel (beats.js) when the
// job has a beat sheet (a video job pauses there, "waiting for beats ok", until the owner's Beats OK). Jobs list. Filming tips.
(function () {
  const AF = window.AF, h = AF.h;
  const VIDEO = /\.(mp4|mov|mkv|webm|avi|m4v|wmv|mpg|mpeg)$/i;

  function upload(file, onProgress) {
    return new Promise((resolve, reject) => {
      const x = new XMLHttpRequest();
      x.open('POST', '/api/upload?name=' + encodeURIComponent(file.name));
      x.setRequestHeader('X-AnimForge', '1');
      x.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
      x.onload = () => {
        let d = null;
        try { d = JSON.parse(x.responseText); } catch (e) { d = { ok: false, error: 'E_HTTP', message: x.status + ' ' + x.statusText }; }
        if (x.status >= 400 || !d.ok) { const err = new Error(d.message); err.data = d; reject(err); } else resolve(d);
      };
      x.onerror = () => { const err = new Error('upload failed'); err.data = { error: 'E_OFFLINE', message: 'upload failed: is af web running?' }; reject(err); };
      x.send(file);
    });
  }

  AF.views.newjob = async function (el) {
    const [props, styles] = await Promise.all([AF.api('/api/props'), AF.api('/api/styles')]);
    const st = { upload: null, info: null, track: null, trackTime: null, url: null };
    const file = h('input', { type: 'file', accept: 'video/*', style: { display: 'none' } });
    const drop = h('div', { class: 'drop' }, 'Drop a video here (or click to pick one)');
    const bar = h('div', {}), prog = h('div', { class: 'progress', style: { display: 'none' } }, bar);
    const upInfo = h('div', { class: 'small muted' });
    const video = h('video', { controls: true, muted: true, preload: 'auto' });
    const still = h('img', { alt: '', style: { display: 'none' } });
    const overlay = h('canvas', {});
    const vidwrap = h('div', { class: 'vidwrap', style: { display: 'none' } }, video, still, overlay);
    const trackOut = h('span', { class: 'muted small' }, 'click the character to track (optional: needed when several people are in the shot)');
    const tStart = h('input', { type: 'number', step: 0.01, min: 0, placeholder: 'start s', style: { width: '90px' } });
    const tEnd = h('input', { type: 'number', step: 0.01, min: 0, placeholder: 'end s', style: { width: '90px' } });
    const setStart = h('button', {}, 'start = now'), setEnd = h('button', {}, 'end = now');
    const text = h('textarea', { rows: 3, placeholder: 'or describe it: "heavy two-handed overhead slam, 1.2 s, big anticipation"' });
    const desc = h('textarea', { rows: 2, placeholder: 'optional, for a video: your own description of the move (the beat sheet keeps it and it wins over the drafted beats)' });
    const name = h('input', { placeholder: 'job name (optional)' });
    const rigs = h('select', {}, h('option', { value: 'both' }, 'R6 + R15'), h('option', { value: 'R15' }, 'R15'), h('option', { value: 'R6' }, 'R6'));
    const type = h('select', {}, styles.types.map((t) => h('option', { value: t }, t)));
    const prop = h('select', {}, h('option', { value: '' }, 'none'), props.props.map((p) => h('option', { value: p.name }, p.name)));
    const style = h('select', {}, styles.styles.map((s) => h('option', { value: s }, s)));
    const sliders = {};
    const sliderRows = styles.sliders.map((k) => {
      const r = h('input', { type: 'range', min: 0, max: 2, step: 0.05, value: 1 }), out = h('span', { class: 'muted' }, '1.00');
      r.addEventListener('input', () => { out.textContent = (+r.value).toFixed(2); });
      sliders[k] = r;
      return h('div', { class: 'slider', style: { gridTemplateColumns: '110px 1fr 40px' } }, h('span', {}, k), r, out);
    });
    const batch = h('input', { type: 'checkbox' });
    const folder = h('input', { placeholder: 'or a folder of videos (batch): C:\\...\\References\\Pack', style: { width: '100%' } });
    const folderInfo = h('div', { class: 'small muted' });
    const submit = h('button', { class: 'primary' }, 'Create job');
    const out = h('div', { class: 'result' });
    type.value = 'combat';

    el.append(h('h2', {}, 'New job'), h('div', { class: 'newjob' },
      h('div', { class: 'panel' }, drop, file, prog, upInfo, vidwrap, h('div', {}, trackOut),
        h('div', { class: 'row', style: { marginTop: '6px' } }, 'trim', tStart, setStart, tEnd, setEnd),
        h('label', { class: 'muted', style: { display: 'block', marginTop: '10px' } }, 'text prompt'), text,
        h('label', { class: 'muted', style: { display: 'block', marginTop: '10px' } }, 'your description of the move (beat sheet)'), desc,
        h('label', { class: 'muted', style: { display: 'block', marginTop: '10px' } }, 'batch'), folder, folderInfo,
        h('label', { class: 'small' }, batch, ' batch: one long video with many moves (or the folder above) = one job with "batch": true')),
      h('div', { class: 'panel form' }, h('label', {}, 'name'), name, h('label', {}, 'rigs'), rigs, h('label', {}, 'type'), type,
        h('label', {}, 'weapon / tool (AnimForge\\props)'), prop, h('label', {}, 'style'), style, sliderRows,
        h('div', { class: 'row', style: { marginTop: '12px' } }, submit), out,
        h('p', { class: 'small muted' }, 'Filming the reference? ', h('a', { href: '#/tips' }, 'Filming tips')))));

    function showVideo(f) {
      if (st.url) URL.revokeObjectURL(st.url);
      st.url = URL.createObjectURL(f);
      vidwrap.style.display = '';
      still.style.display = 'none'; video.style.display = '';
      video.src = st.url;
      video.onerror = () => {                         // the browser cannot play it (.avi, .mkv...): stills from ffmpeg instead
        video.style.display = 'none'; still.style.display = '';
        const t = () => (st.upload ? `/api/upload/${st.upload}/frame?t=${+tStart.value || 0}` : '');
        still.src = t();
        tStart.addEventListener('change', () => { still.src = t(); });
      };
    }
    video.addEventListener('loadedmetadata', () => { sizeOverlay(); if (!tEnd.value) tEnd.value = video.duration.toFixed(2); });
    still.addEventListener('load', sizeOverlay);
    function media() { return video.style.display !== 'none' ? [video, video.videoWidth, video.videoHeight] : [still, still.naturalWidth, still.naturalHeight]; }
    function sizeOverlay() {
      const [m] = media();
      overlay.width = m.clientWidth; overlay.height = m.clientHeight;
      overlay.style.width = m.clientWidth + 'px'; overlay.style.height = (m.clientHeight - (m === video ? 40 : 0)) + 'px';
      drawTrack();
    }
    function drawTrack() {
      const g = overlay.getContext('2d');
      g.clearRect(0, 0, overlay.width, overlay.height);
      if (!st.track) return;
      const [m, vw, vh] = media();
      const x = st.track[0] / vw * m.clientWidth, y = st.track[1] / vh * m.clientHeight;
      g.strokeStyle = '#ffd24a'; g.lineWidth = 2;
      g.beginPath(); g.arc(x, y, 14, 0, Math.PI * 2); g.moveTo(x - 22, y); g.lineTo(x + 22, y); g.moveTo(x, y - 22); g.lineTo(x, y + 22); g.stroke();
    }
    overlay.addEventListener('click', (ev) => {
      const [m, vw, vh] = media();
      if (!vw) return;
      const b = overlay.getBoundingClientRect();
      st.track = [Math.round((ev.clientX - b.left) / m.clientWidth * vw), Math.round((ev.clientY - b.top) / m.clientHeight * vh)];
      st.trackTime = m === video ? +video.currentTime.toFixed(3) : (+tStart.value || 0);
      trackOut.textContent = `tracking the person at ${st.track[0]}, ${st.track[1]} (video pixels, at ${st.trackTime} s)`;
      drawTrack();
    });
    window.addEventListener('resize', sizeOverlay);
    setStart.addEventListener('click', () => { tStart.value = video.currentTime.toFixed(2); });
    setEnd.addEventListener('click', () => { tEnd.value = video.currentTime.toFixed(2); });

    async function take(f) {
      if (!f) return;
      if (!VIDEO.test(f.name)) { AF.toast(`${f.name} is not a video`, 'err'); return; }
      st.upload = null; st.track = null; st.trackTime = null;
      showVideo(f);
      prog.style.display = ''; bar.style.width = '0';
      upInfo.textContent = `uploading ${f.name} (${(f.size / 1048576).toFixed(1)} MB)...`;
      submit.disabled = true;
      try {
        const d = await upload(f, (p) => { bar.style.width = (p * 100).toFixed(1) + '%'; });
        st.upload = d.upload; st.info = d.info;
        const i = d.info || {};
        upInfo.textContent = `${d.name}: ${i.duration != null ? i.duration + ' s' : '?'}, ${i.width || '?'}x${i.height || '?'}, ${i.fps || '?'} fps (uploaded)`;
        if (!tEnd.value && i.duration) tEnd.value = i.duration;
        if (video.style.display === 'none') still.src = `/api/upload/${st.upload}/frame?t=${+tStart.value || 0}`;
      } catch (e) { upInfo.textContent = AF.errText(e); AF.toast(AF.errText(e), 'err'); } finally { submit.disabled = false; }
    }
    drop.addEventListener('click', () => file.click());
    file.addEventListener('change', () => take(file.files[0]));
    drop.addEventListener('dragover', (e) => { e.preventDefault(); drop.classList.add('over'); });
    drop.addEventListener('dragleave', () => drop.classList.remove('over'));
    drop.addEventListener('drop', (e) => { e.preventDefault(); drop.classList.remove('over'); take(e.dataTransfer.files[0]); });
    folder.addEventListener('change', async () => {
      folderInfo.textContent = '';
      if (!folder.value.trim()) return;
      try { const d = await AF.api('/api/folder?path=' + encodeURIComponent(folder.value.trim())); folderInfo.textContent = `${d.count} videos: ${d.videos.slice(0, 8).join(', ')}${d.count > 8 ? '...' : ''}`; } catch (e) { folderInfo.textContent = AF.errText(e); }
    });

    submit.addEventListener('click', async () => {
      const body = { name: name.value.trim() || null, upload: st.upload, text: text.value.trim() || null, folder: folder.value.trim() || null,
        trim: tStart.value || tEnd.value ? [+tStart.value || 0, tEnd.value ? +tEnd.value : null] : null, track_point: st.track, track_time: st.trackTime,
        rigs: rigs.value === 'both' ? ['R6', 'R15'] : [rigs.value], type: type.value, prop: prop.value || null, style: style.value,
        sliders: Object.fromEntries(Object.entries(sliders).map(([k, r]) => [k, +r.value])), batch: batch.checked, description: desc.value.trim() || null };
      submit.disabled = true;
      try {
        const d = await AF.post('/api/jobs', body);
        AF.toast(`job ${d.job.id} ${d.start.started ? 'started' : 'saved: ' + d.start.why}`, d.start.started ? 'ok' : 'warn', 9000);
        location.hash = '#/job/' + d.job.id;
      } catch (e) { out.textContent = AF.errText(e); AF.toast(AF.errText(e), 'err'); } finally { submit.disabled = false; }
    });
    return () => { window.removeEventListener('resize', sizeOverlay); if (st.url) URL.revokeObjectURL(st.url); };
  };

  AF.views.job = async function (el, params) {
    const id = params.id;
    const head = h('div', { class: 'review-head' }), stages = h('tbody'), log = h('div', { class: 'log' }), runout = h('div', { class: 'log' });
    const info = h('div', { class: 'kv' });
    el.append(head, h('div', { class: 'cols', style: { gridTemplateColumns: '1fr 1.6fr' } },
      h('div', {}, h('div', { class: 'panel' }, h('h3', {}, 'Job'), info), h('div', { style: { height: '10px' } }),
        h('div', { class: 'panel' }, h('h3', {}, 'Stages'), h('table', { class: 'list stages' }, h('thead', {}, h('tr', {}, h('th', {}, 'stage'), h('th', {}, 'state'), h('th', {}, 'seconds'), h('th', {}, 'error'))), stages))),
      h('div', {}, h('div', { class: 'panel' }, h('h3', {}, 'Log (log.jsonl)'), log), h('div', { style: { height: '10px' } }), h('div', { class: 'panel' }, h('h3', {}, 'Output (run.out)'), runout))));
    const beats = AF.beatsPanel(id, { onChange: () => refresh() });
    const beatsWrap = h('div', { style: { display: 'none', marginTop: '10px' } }, beats.el);
    const match = AF.matchPanel(id, { onChange: () => refresh() });
    const matchWrap = h('div', { style: { display: 'none', marginTop: '10px' } }, match.el);
    el.append(matchWrap, beatsWrap);
    let timer = null, alive = true, stick = true, beatsSeen = null, matchSeen = null;
    log.addEventListener('scroll', () => { stick = log.scrollTop + log.clientHeight >= log.scrollHeight - 8; });
    async function refresh() {
      let d;
      try { d = await AF.api('/api/jobs/' + encodeURIComponent(id)); } catch (e) { head.innerHTML = ''; head.append(h('pre', { class: 'fail' }, AF.errText(e))); return; }
      if (!alive) return;
      const j = d.job, inp = j.input || {};
      const start = h('button', { class: 'primary' }, 'Start (af run)');
      start.addEventListener('click', async () => { try { const r = await AF.post(`/api/jobs/${encodeURIComponent(id)}/start`); AF.toast(r.started ? 'started' : r.why, r.started ? 'ok' : 'warn'); refresh(); } catch (e) { AF.toast(AF.errText(e), 'err'); } });
      head.innerHTML = '';
      AF.put(head, h('a', { href: '#/jobs' }, '← Jobs'), h('h2', {}, j.name || j.id), h('span', { class: 'badge' + (AF.jobWaits(j.status) ? ' wait' : '') }, AF.jobStatus(j.status) || '-'),
        d.launch ? h('span', { class: 'muted' }, `started ${d.launch.when} (pid ${d.launch.pid})`) : d.run_available ? start : h('span', { class: 'warn' }, 'af run is not built yet: the job waits, queued'),
        j.clip ? h('a', { href: '#/review/' + j.clip }, 'review ' + j.clip) : null);
      info.innerHTML = '';
      const kv = [['id', j.id], ['created', j.created], ['input', inp.video ? inp.video.split(/[\\/]/).pop() : inp.folder || (inp.text ? `"${inp.text}"` : '-')],
        ['trim', inp.trim ? inp.trim.map((x) => (x == null ? 'end' : x + ' s')).join(' - ') : '-'], ['track', inp.track_point ? inp.track_point.join(', ') : '-'],
        ['rigs', (j.rigs || []).join(' + ')], ['type', j.type], ['prop', j.prop || 'none'], ['style', j.style || 'default'],
        ['sliders', Object.entries(j.sliders || {}).map(([k, v]) => `${k} ${v}`).join(', ')], ['batch', j.batch ? 'yes' : 'no'], ['outputs', (d.outputs || []).join(', ') || '-']];
      for (const [k, v] of kv) info.append(h('div', {}, k), h('div', {}, v == null ? '-' : String(v)));
      stages.innerHTML = '';
      const st = Object.entries(j.stages || {});
      if (!st.length) stages.append(h('tr', {}, h('td', { colspan: 4, class: 'muted' }, 'no stages yet')));
      for (const [name, s] of st) {
        stages.append(h('tr', {}, h('td', {}, name), h('td', { class: 'state-' + (s.state || '') }, s.state || '-'), h('td', {}, AF.fmt(s.seconds, 1)), h('td', { class: 'fail' }, s.error || '')));
      }
      log.innerHTML = '';
      for (const r of d.log || []) {
        const t = r.t ? new Date(r.t * 1000).toLocaleTimeString() : '';
        log.append(h('div', { class: r.level || '' }, `${t} ${r.stage ? '[' + r.stage + '] ' : ''}${r.msg || JSON.stringify(r)}`));
      }
      if (!(d.log || []).length) log.append(h('div', { class: 'muted' }, 'no log yet'));
      if (stick) log.scrollTop = log.scrollHeight;
      runout.textContent = (d.out || []).join('\n') || '-';
      const bs = (j.stages || {}).beats;                  // the panel reloads only when the beats stage changes (not every second)
      const key = bs ? JSON.stringify([bs.state, bs.summary, j.status]) : null;
      if (key && key !== beatsSeen) { beatsSeen = key; beatsWrap.style.display = ''; beats.load(); }
      const ms = (j.stages || {}).match, reached = ms && !['queued', 'skipped'].includes(ms.state) && !(bs && bs.state === 'waiting');
      const mkey = reached ? JSON.stringify([ms.state, ms.summary, j.status]) : null;
      if (mkey && mkey !== matchSeen) { matchSeen = mkey; matchWrap.style.display = ''; match.load(); }
    }
    await refresh();
    timer = setInterval(refresh, 1000);
    return () => { alive = false; clearInterval(timer); };
  };

  AF.views.jobs = async function (el) {
    const d = await AF.api('/api/jobs');
    el.append(h('div', { class: 'review-head' }, h('h2', {}, 'Jobs'), h('a', { href: '#/new' }, '+ new job'),
      d.run_available ? null : h('span', { class: 'warn' }, 'af run is not built yet: new jobs wait, queued')),
    h('table', { class: 'list' }, h('thead', {}, h('tr', {}, ['job', 'created', 'status', 'type', 'rigs', 'input', 'clip'].map((x) => h('th', {}, x)))),
      h('tbody', {}, d.jobs.length ? d.jobs.map((j) => h('tr', {}, h('td', {}, h('a', { href: '#/job/' + j.id }, j.id)), h('td', {}, j.created || ''),
        h('td', { class: AF.jobWaits(j.status) ? 'warn' : '' }, AF.jobStatus(j.status) || '-'), h('td', {}, j.type || ''), h('td', {}, (j.rigs || []).join(' + ')), h('td', {}, (j.batch ? '[batch] ' : '') + (j.input || '')),
        h('td', {}, typeof j.clip === 'string' ? h('a', { href: '#/review/' + j.clip }, j.clip) : '')))
        : h('tr', {}, h('td', { colspan: 7, class: 'muted' }, 'no jobs yet')))));
  };

  AF.views.tips = async function (el) {
    const d = await AF.api('/api/tips');
    el.append(h('h2', {}, 'Filming tips'), h('div', { class: 'panel' }, d.text ? h('pre', {}, d.text)
      : h('div', { class: 'muted' }, `${d.file} is missing.`)));
  };
})();
