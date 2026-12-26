'use strict';
// Library browser (home): search (catalog.find), filters pack / grade / gold / favourites / tag, favourite toggle,
// one row per clip: thumbnail (filmstrip.png), id, grade, gates ok / failing gates, review status.
(function () {
  const AF = window.AF, h = AF.h;
  let facets = null;

  AF.views.library = async function (el, params) {
    const st = Object.assign({ q: '', pack: '', grade: '', tag: '', gold: '', fav: '' }, params);
    el.innerHTML = '';
    const q = h('input', { type: 'search', placeholder: 'search: walk, Example/SwordSlash, slash heavy...', value: st.q });
    const pack = h('select', {}, h('option', { value: '' }, 'all packs'));
    const grade = h('select', {}, h('option', { value: '' }, 'any grade'), ['KEEP', 'FIX', 'REDO', 'NEW'].map((g) => h('option', { value: g }, g)));
    const tag = h('select', {}, h('option', { value: '' }, 'any tag'));
    const gold = h('input', { type: 'checkbox', checked: st.gold === '1' });
    const fav = h('input', { type: 'checkbox', checked: st.fav === '1' });
    const count = h('span', { class: 'muted' });
    const body = h('tbody'), wait = h('div');
    AF.api('/api/waiting').then((d) => { if (d.waiting.length) wait.append(waiting(d.waiting)); }).catch(() => {});
    el.append(wait,
      h('div', { class: 'filters' }, q, pack, grade, tag, h('label', {}, gold, ' gold'), h('label', {}, fav, ' favourites'), count),
      h('table', { class: 'list' },
        h('thead', {}, h('tr', {}, h('th', {}, ''), h('th', {}, 'preview'), h('th', {}, 'clip'), h('th', {}, 'grade'), h('th', {}, 'gates'),
          h('th', {}, 'review'), h('th', {}, 'rigs'), h('th', {}, 'frames'), h('th', {}, 'versions'))),
        body));

    try {
      facets = facets || (await AF.api('/api/facets'));
      for (const p of Object.keys(facets.packs).sort()) pack.append(h('option', { value: p }, `${p} (${facets.packs[p]})`));
      for (const t of facets.tags) tag.append(h('option', { value: t }, t));
    } catch (e) { AF.toast(AF.errText(e), 'err'); }
    pack.value = st.pack; grade.value = st.grade; tag.value = st.tag;

    let seq = 0, timer = null;
    async function load() {
      const p = { q: q.value.trim(), pack: pack.value, grade: grade.value, tag: tag.value, gold: gold.checked ? '1' : '', fav: fav.checked ? '1' : '' };
      const qs = new URLSearchParams(Object.entries(p).filter(([, v]) => v)).toString();
      history.replaceState(null, '', '#/' + (qs ? '?' + qs : ''));
      const my = ++seq;
      let d;
      try { d = await AF.api('/api/clips?' + qs); } catch (e) { AF.toast(AF.errText(e), 'err'); return; }
      if (my !== seq) return;
      count.textContent = `${d.count} clip${d.count === 1 ? '' : 's'}`;
      body.innerHTML = '';
      for (const c of d.clips) body.append(row(c));
      if (!d.clips.length) body.append(h('tr', {}, h('td', { colspan: 9, class: 'muted' }, 'no clips match')));
    }
    const later = () => { clearTimeout(timer); timer = setTimeout(load, 220); };
    q.addEventListener('input', later);
    for (const s of [pack, grade, tag, gold, fav]) s.addEventListener('change', load);
    await load();
    q.focus();
    return () => clearTimeout(timer);
  };

  // beat sheets and match sheets that only need the owner's word (clips not made yet have no row in the table below)
  function waiting(list) {
    return h('div', { class: 'panel waiting' }, h('h3', {}, 'Waiting for you'), list.map((w) => h('div', {},
      h('span', { class: 'badge wait' }, w.what), ' ', h('a', { href: (w.kind === 'job' ? '#/job/' : '#/review/') + w.id }, w.clip || w.id), w.kind === 'job' ? h('span', { class: 'muted small' }, ` job ${w.id}`) : null)));
  }

  function row(c) {
    const href = '#/review/' + c.id;
    const star = h('button', { class: 'star' + (c.favourite ? ' on' : ''), title: 'favourite' }, c.favourite ? '★' : '☆');
    star.addEventListener('click', async () => {
      try {
        const r = await AF.post(AF.clipPath(c.id) + '/favourite', { favourite: !c.favourite });
        c.favourite = r.favourite;
        star.className = 'star' + (c.favourite ? ' on' : '');
        star.textContent = c.favourite ? '★' : '☆';
      } catch (e) { AF.toast(AF.errText(e), 'err'); }
    });
    const gates = c.gates_ok == null ? h('span', { class: 'muted' }, 'not run')
      : c.gates_ok ? h('span', { class: 'ok' }, 'ok')
        : h('span', { class: 'fail', title: c.fails.join('\n') }, `FAIL ${c.fails.length}: ${c.fails.slice(0, 3).join(', ')}${c.fails.length > 3 ? '...' : ''}`);
    return h('tr', {},
      h('td', {}, star),
      h('td', {}, c.thumb ? h('a', { href }, h('img', { class: 'thumb', src: c.thumb, loading: 'lazy', alt: '' })) : h('span', { class: 'muted small' }, 'no sheet')),
      h('td', {}, h('a', { href }, c.id), h('div', { class: 'tags' }, (c.tags || []).join(', '))),
      h('td', {}, h('span', { class: 'badge ' + (c.grade || '') }, c.grade || '-'), c.gold ? h('span', { class: 'badge gold' }, ' gold') : null),
      h('td', {}, gates),
      h('td', {}, c.status || '-'),
      h('td', {}, (c.rigs || '').replace(',', ' + ')),
      h('td', {}, AF.fmt(c.frames) + (c.loop ? ' loop' : '')),
      h('td', {}, c.current ? `v${c.current} / ${c.versions}` : '-'));
  }
})();
