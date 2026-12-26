'use strict';
// The Match panel (job view and review screen): the reference video's key frames matched limb by limb (af match), the sheet that shows
// video | overlay | figure for each, and the owner's "Match OK" (POST /api/match/<id>/approve). Posing waits for it, as for the beats ok.
(function () {
  const h = AF.h;
  const path = (id) => '/api/match/' + String(id).split('/').map(encodeURIComponent).join('/');
  const WORD = { waiting: 'waiting for match ok', approved: 'match ok', marking: 'being matched', solved: 'solved, no sheet yet', skipped: 'no match needed' };

  AF.matchPanel = function (id, opts = {}) {
    const el = h('div', { class: 'panel beats' });
    let last = null;

    async function load() {
      try { last = await AF.api(path(id)); } catch (e) { el.innerHTML = ''; AF.put(el, h('h3', {}, 'Match'), h('div', { class: 'fail small' }, AF.errText(e))); return null; }
      render(last);
      return last;
    }

    async function act(what, body, btn) {
      if (btn) btn.disabled = true;
      try {
        const d = await AF.post(path(id) + '/' + what, body || {});
        const go = (d.start || []).filter((s) => s.started).length, no = (d.start || []).filter((s) => !s.started);
        const said = { approve: 'match ok: ', skip: 'no match needed: ', reopen: 'taken back: posing waits for a new match ok' }[what];
        AF.toast(said + (what === 'reopen' ? '' : go ? 'the job continues' : 'posing may start') + no.map((s) => ` (job ${s.job} did not start: ${s.why})`).join(''), no.length ? 'warn' : 'ok', 6000);
        last = d;
        render(d);
        if (opts.onChange) opts.onChange(d);
      } catch (e) { AF.toast(AF.errText(e), 'err', 9000); if (last) render(last); }
    }

    function button(text, what, title, body, cls) {
      const b = h('button', { class: cls || '', title }, text);
      b.addEventListener('click', () => { const x = body ? body() : {}; if (x) act(what, x, b); });
      return b;
    }

    function render(d) {
      el.innerHTML = '';
      const s = d.status, r = d.reference || {}, done = s === 'approved' || s === 'skipped';
      const next = (d.next || []).length && !done ? h('div', { class: 'small muted beats-next' }, 'next:', h('ul', {}, d.next.map((n) => h('li', {}, h('code', {}, n))))) : null;
      const head = h('h3', {}, 'Match ', h('span', { class: 'badge ' + (done ? 'beats-approved' : s ? 'wait' : '') }, WORD[s] || 'none'));
      if (!s) { AF.put(el, head, h('div', { class: 'muted small' }, 'no key frames of a reference video matched for this clip'), next); return; }
      const ok = button('Match OK', 'approve', s === 'waiting' ? 'the owner: every limb points the way it does in the video, posing may start' : 'the sheet must be drawn first', null, 'primary');
      ok.disabled = s !== 'waiting';
      const skip = button('No match needed', 'skip', 'the video shows no blocky character (a filmed person, an animal): pose from the beats',
        () => { const why = prompt('Why does this video need no match? (for example: a filmed person)'); return why ? { why } : null; });
      const reopen = button('Reopen', 'reopen', 'take it back: posing waits again', () => (confirm('Take the match ok back? Posing waits again until a new one.') ? {} : null));
      const line = s === 'approved' ? h('span', { class: 'ok small' }, `approved by ${d.approved_by} ${d.approved || ''}`) : s === 'skipped' ? h('span', { class: 'ok small' }, d.skipped)
        : h('span', { class: 'warn small' }, s === 'waiting' ? 'compare each figure with its video frame, limb by limb' : `${d.frames.filter((f) => f.solved).length} of ${d.frames.length} key frames solved`);
      const guess = d.frames.filter((f) => f.guess.length).map((f) => `${f.frame} (${f.guess.join(', ')})`);
      AF.put(el, head, h('div', { class: 'row' }, done ? reopen : [ok, skip], line, d.jobs.length ? h('span', { class: 'warn small' }, `job ${d.jobs.join(', ')} is paused here`) : null),
        h('div', { class: 'small muted' }, `${r.video ? r.video.split(/[\\/]/).pop() : 'no video'} · video frames ${r.start}-${r.end} · key frames (clip) ${d.frames.map((f) => f.frame).join(', ') || '-'} · ${d.file}`),
        guess.length ? h('div', { class: 'small warn' }, 'guessed (hidden or barely visible): ' + guess.join(' · ')) : null,
        d.image_url ? h('a', { href: d.image_url, target: '_blank', title: 'the sheet at full size' }, h('img', { class: 'beats-strip', src: d.image_url, alt: 'match sheet' }))
          : h('div', { class: 'muted small' }, 'no sheet drawn yet'), next);
    }

    return { el, load, data: () => last };
  };
})();
