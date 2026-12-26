'use strict';
// The hash router: #/ (library), #/review/<clip id>, #/new, #/job/<id>, #/jobs, #/tips. Each view is
// AF.views.<name>(element, params) and may return a cleanup function (stops timers, players, sounds).
(function () {
  const AF = window.AF;
  let cleanup = null, seq = 0;

  function parse() {
    const raw = decodeURIComponent((location.hash || '#/').slice(1));
    const [path, qs] = raw.split('?');
    const params = Object.fromEntries(new URLSearchParams(qs || ''));
    const p = path.replace(/^\/+/, '');
    if (p.startsWith('review/')) return ['review', Object.assign(params, { id: p.slice(7) })];
    if (p.startsWith('job/')) return ['job', Object.assign(params, { id: p.slice(4) })];
    if (p === 'new') return ['newjob', params];
    if (p === 'jobs') return ['jobs', params];
    if (p === 'tips') return ['tips', params];
    return ['library', params];
  }

  async function route() {
    const [name, params] = parse();
    const my = ++seq;
    if (cleanup) { try { cleanup(); } catch (e) { console.error(e); } cleanup = null; }
    document.querySelectorAll('header nav a').forEach((a) => {
      const n = a.dataset.nav;
      a.classList.toggle('active', n === name || (n === 'library' && name === 'review') || (n === 'jobs' && name === 'job') || (n === 'new' && name === 'newjob'));
    });
    const el = document.getElementById('view');
    el.innerHTML = '';
    try {
      const c = await AF.views[name](el, params);
      if (my === seq) cleanup = c || null; else if (c) c();
    } catch (e) {
      console.error(e);
      el.append(AF.h('div', { class: 'panel' }, AF.h('pre', { class: 'fail' }, AF.errText(e))));
    }
  }

  async function status() {
    const s = document.getElementById('status');
    try {
      const d = await AF.api('/api/status');
      const g = d.library.by_grade || {};
      s.textContent = `${d.library.clips} clips · ` + Object.entries(g).map(([k, v]) => `${k} ${v}`).join(' · ') +
        (d.run_available ? '' : ' · af run not built yet (jobs stay queued)');
      AF.runAvailable = d.run_available;
    } catch (e) { s.textContent = 'server offline: run af web'; }
  }

  window.addEventListener('hashchange', route);
  window.addEventListener('DOMContentLoaded', () => { route(); status(); setInterval(status, 30000); });
})();
