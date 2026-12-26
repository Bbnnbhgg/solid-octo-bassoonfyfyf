'use strict';
// The Beats panel (job view and review screen): a job's or a clip's beat sheet (af beats), its frames picture (beats.png), its
// status and the owner's "Beats OK" (POST /api/beats/<id>/approve). Posing waits for it (docs/RULES.md "Beat sheet first").
// Describing the beats is `af beats <id> --set N.field "..."` (or --file): written from the video at full size, frame by frame.
(function () {
  const h = AF.h;
  const path = (id) => '/api/beats/' + String(id).split('/').map(encodeURIComponent).join('/');
  const todo = (v) => !v || String(v).trim().toUpperCase() === 'TO DESCRIBE';

  // job status for people: a job paused at the beats or the match stage waits for the owner
  AF.jobStatus = (s) => ({ waiting_beats: 'waiting for beats ok', waiting_match: 'waiting for match ok' }[s] || s);
  AF.jobWaits = (s) => s === 'waiting_beats' || s === 'waiting_match';

  AF.beatsPanel = function (id, opts = {}) {
    const el = h('div', { class: 'panel beats' });
    let last = null;

    async function load() {
      let d;
      try { d = await AF.api(path(id)); } catch (e) { el.innerHTML = ''; AF.put(el, h('h3', {}, 'Beats'), h('div', { class: 'fail small' }, AF.errText(e))); return null; }
      last = d;
      render(d);
      return d;
    }

    async function act(what, btn) {
      if (btn) { btn.disabled = true; btn.textContent = what === 'approve' ? 'approving...' : 'reopening...'; }
      try {
        const d = await AF.post(path(id) + '/' + what, {});
        const go = d.start && d.start.started, why = d.start && !d.start.started ? ` (the job did not start: ${d.start.why})` : '';
        AF.toast(what === 'approve' ? (go ? 'beats ok: the job continues (af run --job)' : 'beats ok: posing may start' + why) : 'reopened: draft again', why ? 'warn' : 'ok', 6000);
        last = d;
        render(d);
        if (opts.onChange) opts.onChange(d);
      } catch (e) { AF.toast(AF.errText(e), 'err', 9000); if (last) render(last); }
    }

    function nextList(next) {
      return (next || []).length ? h('div', { class: 'small muted beats-next' }, 'next:', h('ul', {}, next.map((n) => h('li', {}, h('code', {}, n))))) : null;
    }

    function table(d, s) {
      const cols = d.fields || ['right_hand', 'left_hand', 'legs', 'body', 'weapon'];
      const heads = ['#', 'beat', 'clip frames', 'video frames'].concat(cols.map((f) => (d.labels || {})[f] || f), ['notes', 'unclear']);
      return h('div', { class: 'beats-scroll' }, h('table', { class: 'list beats-table' },
        h('thead', {}, h('tr', {}, heads.map((x) => h('th', {}, x)))),
        h('tbody', {}, s.beats.map((b) => h('tr', {}, h('td', {}, b.n), h('td', {}, b.name), h('td', {}, b.frames.join('-')), h('td', {}, b.video_frames.join('-')),
          cols.map((f) => h('td', { class: todo(b[f]) ? 'todo' : '' }, b[f] || '')),
          h('td', { class: 'small muted' }, b.notes || ''), h('td', { class: b.unclear ? 'warn' : '' }, b.unclear || ''))))));
    }

    function render(d) {
      el.innerHTML = '';
      const s = d.beats, status = d.status || 'none';
      const head = h('h3', {}, 'Beats ', h('span', { class: 'badge beats-' + status }, status === 'approved' ? 'beats ok' : status));
      if (!s) { AF.put(el, head, h('div', { class: 'muted small' }, 'no beat sheet yet (posing waits for one: docs/RULES.md "Beat sheet first")'), nextList(d.next)); return; }
      const ready = status !== 'approved' && !(d.pending || []).length;          // every field described (a reopened sheet too)
      const ok = h('button', { class: 'primary', title: ready ? 'the owner: the beats are right, posing may start' : 'describe every beat first' }, 'Beats OK');
      ok.disabled = !ready;
      ok.addEventListener('click', () => act('approve', ok));
      const reopen = h('button', { title: 'the approved sheet back to draft (posing waits again)' }, 'Reopen');
      const go = h('button', { class: 'primary', title: 'approved already (af beats --approve): af run --job continues the job' }, 'Continue the job');
      go.addEventListener('click', () => act('approve', go));                  // (an approved sheet: this only starts the job again)
      reopen.addEventListener('click', () => { if (confirm('Reopen the beat sheet? Posing waits again until a new beats ok.')) act('reopen', reopen); });
      const line = status === 'approved' ? h('span', { class: 'ok small' }, `approved by ${s.approved_by} ${s.approved || ''}`)
        : ready ? h('span', { class: 'warn small' }, 'every beat is described: waiting for the owner\'s beats ok')
          : h('span', { class: 'warn small' }, `${d.pending.length} fields TO DESCRIBE`);
      const r = s.reference || {};
      AF.put(el, head,
        h('div', { class: 'row' }, status === 'approved' ? reopen : ok, line,
          d.job_status === 'waiting_beats' ? h('span', { class: 'warn small' }, `job ${d.job} is paused here`) : null,
          status === 'approved' && d.job_status === 'waiting_beats' ? go : null),
        h('div', { class: 'small muted' }, `${r.video} · video frames ${r.start}-${r.end} at ${r.fps} fps (clip frame 0 = video frame ${r.start}) · ${d.file}`),
        s.owner_description ? h('div', { class: 'owner' }, h('b', {}, 'the owner\'s description (it wins): '), s.owner_description) : null,
        table(d, s),
        d.image_url ? h('a', { href: d.image_url, target: '_blank', title: 'beats.png at full size' }, h('img', { class: 'beats-strip', src: d.image_url, alt: 'beats.png' }))
          : h('div', { class: 'muted small' }, 'no frames picture (beats.png)'),
        status !== 'approved' ? nextList(d.next) : null);
    }

    return { el, load, data: () => last };
  };
})();
