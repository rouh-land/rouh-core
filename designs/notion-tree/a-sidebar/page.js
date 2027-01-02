/* Somebody's own Notion at /notion, as they left it, with what each page becomes on it (`rouh/notion_tree.py`).

   ‹owner›, 2 January 2027: "you have reshuffled everything out of its order and out of its place ... when I know it is a
   subpage of [a car], I know immediately", and "the experience needs to be as close as possible to Notion". So the tree is
   theirs, a tag at the right of each row says what it becomes, and a word at the top holds for all that is inside. The
   second view lists the same decisions by what they become.

   It is drawn inside the page of the import (`notionimport.js`), which gives it its tools (`K`) and sends for it: this
   file itself reaches nothing outside. */
window.RouhNotionRead = function (K) {
  'use strict';
  const h = K.h, button = K.button, icon = K.icon, many = K.many, num = K.num;
  const LOCKED = 4, DATABASE = 2, AT_ONCE = 60;
  const V = {
    uid: '', got: null, desk: null, side: null, pane: null, asked: 0, turn: 0,
    /** Every row that is known by its number, and what is in which; the same of what is looked for. */
    rows: new Map(), kids: new Map(), hits: null,
    /** What stands open, and how many of a long list are shown. */
    open: new Set(), groups: new Set(), long: new Map(),
    /** Where one is: which list, and which page (null: none, -1: the locked ones); and where one was before. */
    tab: 'notion', page: null, lock: 0, trail: [],
    words: '', unsure: false, pre: null, pop: null
  };
  const dest = (g) => V.dests[g] || { name: '', line: '', where: '', today: true, now: '' };
  const name = (r) => (r.t || '').trim() || 'Untitled';
  /** Of several: what they become. */
  const called = (g, n) => g === 'app' && n !== 1 ? 'Apps' : g === '?' ? 'Not sure' : dest(g).name;
  const q_ = (s) => '“' + s + '”';
  const small = (s) => /^I\b/.test(s) ? s : s.charAt(0).toLowerCase() + s.slice(1);
  const wrong = (e) => h('p', { class: 'wrong', role: 'alert', text: e.message });
  const later = (run, ms) => { clearTimeout(V.asked); V.asked = setTimeout(run, ms); };
  const thin = () => matchMedia('(max-width: 899px)').matches;

  /* ---- Notion's own small pictures ---- */

  const LINES = {
    empty: 'M4.500 2.500h5l3 3v8h-8zM9.300 2.700v3h3', full: 'M4.500 2.500h5l3 3v8h-8zM9.300 2.700v3h3M6.500 8.500h4M6.500 11h4',
    table: 'M2.500 3.500h11v9h-11zM2.500 6.500h11M6.300 6.500v6', lock: 'M4 7.500h8v6H4zM5.700 7.500V5.300a2.300 2.300 0 0 1 4.600 0v2.200', tri: 'M6 4l4.500 4L6 12z', tick: 'M3.500 8.500l3 3 6-7'
  };
  function line_(which, cls) {
    const s = K.svg('svg'), p = K.svg('path');
    s.setAttribute('viewBox', '0 0 16 16'); s.setAttribute('aria-hidden', 'true'); s.setAttribute('class', 'li_ ' + (cls || which));
    p.setAttribute('d', LINES[which]); s.append(p);
    return s;
  }
  /** The page's own icon where the export has it; else Notion's sheet of paper, with lines on it or empty. */
  const sign = (r) => r.i ? h('span', { class: 'emoji', 'aria-hidden': 'true', text: r.i }) : line_(r.k === LOCKED ? 'lock' : r.k === DATABASE ? 'table' : r.f ? 'full' : 'empty');

  /* ---- what it becomes ---- */

  /** What its owner set apart inside a page, by what it becomes. */
  const inside = (r) => Object.entries(r.in || {}).filter(([k]) => !['d', 'q', r.g].includes(k)).sort((a, b) => b[1] - a[1]);
  const sum = (some) => some.map(([k, n]) => called(k, n) + (n > 1 ? '\u00a0' + num(n) : '')).join(', ');
  const might = (n) => num(n) + ' might be something else';
  /** Under the name of a section: what in it is not simply part of it. */
  const also = (r) => [inside(r).length ? 'With ' + sum(inside(r).slice(0, 4)) : '', r.in && r.in.d ? might(r.in.d) : ''].filter(Boolean).join('. ');
  /** In words, for who hears the page, and for the line under a title. */
  const state = (r) => 'Becomes ' + dest(r.g).name + (r.ok && r.o ? ', you said so' : !r.o ? ', with what it is in' : r.q ? ', but I am not sure' : '');
  const tag = (r) => h('span', { class: 'tag ' + (r.q ? 'ask ' : '') + 'd-' + r.g }, r.ok && r.o ? line_('tick', 'yes_') : '', dest(r.g).name + (r.q ? '?' : ''));
  const chip = (r, full) => button('chip', [r.d && !full ? h('span', { class: 'maybe_', text: 'maybe ' + dest(r.d).name }) : !full && !r.o ? '' : tag(r)   /* what goes along with its section says nothing */, line_('tri', 'tri down')], (e) => choose(r, e.currentTarget), { 'aria-label': name(r) + '. ' + (r.d ? 'It might be ' + dest(r.d).name : state(r)) + '. Change it', 'aria-haspopup': 'dialog', 'data-n': r.n });

  /** Why, in words: what it was read as, or what a section holds. */
  const because = (w) => w.is ? (w.whole || w.from == null ? 'I read it as ' + q_(w.is) + '. ' + (w.why || '') : '')
    : w.row.g === 'pages' && w.parts && w.parts.length ? 'It holds documents of different kinds. I would keep them together.' : w.parts && w.parts.length ? 'Nearly all of it is of one kind: ' + w.parts.map(([t, k]) => (t || 'Untitled') + ' (' + small(k) + ')').join(', ') + (w.parts_more ? ' and ' + num(w.parts_more) + ' more' : '') + '.' : '';

  /* ---- one row ---- */

  const opened = (n) => V.hits && V.hits.kids.has(n) ? !V.hits.shut.has(n) : V.open.has(n);
  function row(r, deep, flat, path) {
    const shut = r.k === LOCKED, on = !flat && opened(r.n), li = h('li', { class: 'r' + (r.h ? ' hit' : '') + (V.page === r.n || (shut && V.page === -1 && V.lock === r.n) ? ' here' : '') + (path ? ' two_' : '') });
    li.style.setProperty('--deep', String(deep));
    const title = shut ? (r.pages > 1 ? num(r.pages) + ' locked pages' : 'Locked page') : name(r);
    const turn = !flat && r.c ? button('turn', line_('tri', 'tri' + (on ? ' on' : '')), () => toggle(r.n), { 'aria-expanded': String(on), 'aria-label': (on ? 'Close ' : 'Open ') + title }) : h('span', { class: 'turn' });
    put(li, flat ? '' : turn, button('name', [sign(r), h('span', null, h('span', { class: 't' + (!shut && !(r.t || '').trim() ? ' none_' : ''), text: title }), path ? h('small', { text: path }) : !shut && also(r) && !on && (r.o || !flat) ? h('small', { class: 'also_', text: also(r) }) : '')], () => go({ page: shut ? -1 : r.n, lock: r.n }), V.page === r.n ? { 'aria-current': 'page' } : {}), shut ? h('span', { class: 'chip still_' }, h('span', { class: 'tag d-private', text: 'Locked' })) : chip(r));
    return li;
  }
  const put = (n, ...all) => { n.append(...all.filter((x) => x !== '' && x != null)); return n; };
  /** What is in one page, and in what stands open in it, as rows. A long list comes a part at a time. */
  function below(up, deep, out) {
    const s = V.hits && V.hits.kids.has(up) ? V.hits : V, all = s.kids.get(up) || [], most = s !== V ? all.length : V.long.get(up) || AT_ONCE;
    all.slice(0, most).forEach((n) => { const r = s.rows.get(n); out.push(row(r, deep)); if (r.c && opened(n)) { if (s.kids.has(n) || V.kids.has(n)) below(n, deep + 1, out); else out.push(h('li', { class: 'r wait' }, h('small', { text: 'Opening it' }))); } });
    if (all.length > most) { const li = h('li', { class: 'r wait' }, button('link', num(all.length - most) + ' more', () => { V.long.set(up, most + 200); tree(); })); li.style.setProperty('--deep', String(deep)); out.push(li); }
    return out;
  }
  /** Where one is, in numbers alone, so that the page loaded again opens in the same place. */
  const keep = () => K.keep([V.tab === 'rouh' ? 1 : 0, V.page == null || V.page < 0 ? -1 : V.page, ...V.open]);
  async function toggle(n) {
    if (V.hits && V.hits.kids.has(n)) { if (!V.hits.shut.delete(n)) V.hits.shut.add(n); tree(); return; }
    if (V.open.delete(n)) { tree(); keep(); return; }
    V.open.add(n); tree(); keep();
    if (!V.kids.has(n)) await fetchIn(n);
  }
  /** Of a Notion too big for one answer, what is in a page comes as it is opened. */
  async function fetchIn(n) {
    try { const got = await K.get('tree', { uid: V.uid, under: n }); known(got.nodes, V); if (!V.kids.has(n)) V.kids.set(n, []); tree(); } catch (e) { V.open.delete(n); tree(); K.toast(e.message); }
  }
  function known(nodes, into_) {
    nodes.forEach((r) => { into_.rows.set(r.n, r); if (!into_.kids.has(r.u)) into_.kids.set(r.u, []); if (!into_.kids.get(r.u).includes(r.n)) into_.kids.get(r.u).push(r.n); });
  }
  function take(got) {
    V.got = Object.assign({}, V.got, got);
    if (got.dests) { V.dests = Object.fromEntries(got.dests); V.order = got.dests.map((d) => d[0]); V.offered = got.dests.filter((d) => d[1].offered).map((d) => d[0]); }
    const was = V.kids, asks = !got.whole && got.nodes.length;
    V.rows = new Map(); V.kids = new Map(); V.pre = null;
    known(got.nodes, V);
    if (asks) [...V.open].filter((n) => was.has(n)).forEach(fetchIn);
  }

  /* ---- the list at the left ---- */

  function tree() {
    if (!V.list) return;
    const at = V.side.scrollTop, y = scrollY, had = V.desk.contains(K.active()) ? K.active() : null, key = had && had.closest('.r') ? [...V.list.querySelectorAll('.r')].indexOf(had.closest('.r')) : -1, cls = had && had.className;
    V.list.replaceChildren(...(V.tab === 'rouh' ? sorted() : lines()));
    V.side.scrollTop = at; if (thin()) scrollTo(0, y);
    const back_ = key >= 0 && V.list.querySelectorAll('.r')[key]; if (back_) { const b = back_.querySelector('.' + String(cls).split(' ')[0]); if (b) b.focus({ preventScroll: true }); }
  }
  function lines() {
    if (V.hits && !V.hits.rows.size) return [h('p', { class: 'none', role: 'status', text: V.unsure ? 'Nothing is left to look at.' : V.words.trim().length < 2 ? 'Type two letters or more.' : 'No open page has that in its name.' })];
    return [V.hits && V.hits.more ? h('p', { class: 'none', role: 'status', text: 'The first ' + num(V.hits.n) + ' of ' + num(V.hits.found) + '. Type more of the name.' }) : '', h('ul', { class: 'tree_' }, below(-1, 0, []))].filter(Boolean);
  }
  function sorted() {
    if (!V.pre) { K.get('preview', { uid: V.uid }).then((p) => { V.pre = p; tree(); if (V.page == null && V.tab === 'rouh') start(); }).catch((e) => V.list.replaceChildren(wrong(e))); return [h('p', { class: 'none', text: 'Listing it' })]; }
    return groups().map((g) => {
      const on = V.groups.has(g.goes), d = dest(g.goes), box = h('section', { class: 'grp' + (on ? ' on' : '') });
      const label = g.goes ? h('span', { class: 'tag d-' + g.goes, text: called(g.goes) }) : h('span', { class: 'tag ask', text: 'Not decided' });
      box.append(button('grp-h', [line_('tri', 'tri' + (on ? ' on' : '')), label, h('span', { class: 'n', text: many(g.total, 'thing') + ', ' + many(g.pages, 'page') })], () => { if (!V.groups.delete(g.goes)) V.groups.add(g.goes); tree(); }, { 'aria-expanded': String(on) }));
      if (!on) { box.append(h('p', { class: 'names_', 'aria-hidden': 'true', text: g.units.slice(0, 5).map(name).join(', ') + (g.total > 5 ? ' and ' + num(g.total - 5) + ' more' : '') })); return box; }
      box.append(h('p', { class: 'about_', text: g.goes ? d.line + '. ' + (d.today ? 'You would find it ' + small(d.where) + '.' : 'This has to be built. ' + d.now) : 'I could not tell what these are. Say it here, or on the page.' }));
      const ul = h('ul', { class: 'tree_' }), by = new Map(), shown = V.long.get('g' + g.goes) || AT_ONCE;
      g.units.forEach((u) => { const k = u.c ? 'n' + u.n : u.path.join(' / '); by.set(k, [...(by.get(k) || []), u]); });
      const all = [];
      by.forEach((some, k) => {
        if (some.length < 4) { some.forEach((u) => all.push(() => row(u, 0, true, u.path.length ? 'in ' + u.path.join(' / ') : ''))); return; }
        const key = g.goes + '|' + k, up = V.groups.has(key), from = some[0].path;
        all.push(() => h('li', { class: 'r two_' }, button('name', [line_('tri', 'tri' + (up ? ' on' : '')), h('span', null, h('span', { class: 't', text: many(some.length, 'page') + (from.length ? ' from ' + q_(from[from.length - 1]) : ' at the top') }), from.length > 1 ? h('small', { text: 'in ' + from.slice(0, -1).join(' / ') }) : '')], () => { if (!V.groups.delete(key)) V.groups.add(key); tree(); }, { 'aria-expanded': String(up) })));
        if (up) some.forEach((u) => all.push(() => row(u, 1, true)));
      });
      all.slice(0, shown).forEach((f) => ul.append(f()));
      if (all.length > shown) ul.append(h('li', { class: 'r wait' }, button('link', num(all.length - shown) + ' more', () => { V.long.set('g' + g.goes, shown + 200); tree(); })));
      if (g.total > g.units.length) ul.append(h('li', { class: 'r wait' }, h('small', { text: 'And ' + num(g.total - g.units.length) + ' more. Settle some of these from the top of your Notion first.' })));
      box.append(ul);
      return box;
    }).concat(V.pre.apart.length ? [(() => { const on = V.groups.has('apart'), box = h('section', { class: 'grp' + (on ? ' on' : '') }, button('grp-h', [line_('tri', 'tri' + (on ? ' on' : '')), h('b', { text: 'Might be something else' }), h('span', { class: 'n', text: num(V.pre.apart.length) })], () => { if (!V.groups.delete('apart')) V.groups.add('apart'); tree(); }, { 'aria-expanded': String(on) })); if (on) box.append(h('p', { class: 'about_', text: 'They go along with their section until you say otherwise.' }), h('ul', { class: 'tree_' }, V.pre.apart.map((u) => row(u, 0, true, 'in ' + u.path.join(' / '))))); return box; })()] : []).concat(V.pre.locked ? [h('section', { class: 'grp' }, button('grp-h', [line_('lock'), h('span', { class: 'tag d-private', text: 'Locked already' }), h('span', { class: 'n', text: many(V.pre.locked, 'page') })], () => go({ page: -1 })))] : []);
  }
  const rank = (g) => g === '' ? -1 : V.order.indexOf(g);

  function side() {
    const s = V.got.sums, tabs = h('div', { class: 'tabs', role: 'group', 'aria-label': 'How it is listed' }, [['notion', 'Your Notion'], ['rouh', 'In Rouh']].map(([k, w]) => button('', w, () => { if (V.tab !== k || V.page != null) go({ tab: k, page: null }); }, { 'aria-pressed': String(V.tab === k) })));
    const field = h('input', { type: 'search', class: 'find', placeholder: 'Find a page', 'aria-label': 'Find a page by its name', autocomplete: 'off', spellcheck: 'false', enterkeyhint: 'search' });
    field.value = V.words;
    field.addEventListener('input', () => { V.words = field.value; V.unsure = false; if (doubt.getAttribute('aria-pressed') === 'true') { doubt.setAttribute('aria-pressed', 'false'); if (V.page == null) start(); } later(seek, 160); });
    const doubt = button('doubt', s.unsure ? num(s.unsure) + ' to look at' : '', () => { V.unsure = !V.unsure; V.words = field.value = ''; doubt.setAttribute('aria-pressed', String(V.unsure)); seek(); if (V.page == null) start(); }, { 'aria-pressed': String(V.unsure), disabled: !s.unsure && !V.unsure, hidden: !s.unsure && !V.unsure });
    V.list = h('div', { class: 'list_' });
    const on = h('div', { class: 'top_ on_' }, V.tab === 'notion' && over() ? button('main', 'See it in Rouh', () => go({ tab: 'rouh', page: null })) : '');
    V.side.replaceChildren(h('div', { class: 'cover top_ ' + (V.tab === 'rouh' ? 's-street' : hall()) }), h('div', { class: 'top_ far_' }, V.tab === 'rouh' ? '' : strip()), h('h1', { class: 'top_', text: V.tab === 'rouh' ? 'How it would look in Rouh' : over() ? 'All of it has its place.' : 'Your Notion. What goes where?' }), on, h('div', { class: 'bar_' }, h('header', null, tabs, K.dots()), V.tab === 'notion' ? h('div', { class: 'tools_' }, field, doubt) : ''), s.marks && V.tab === 'notion' ? '' : h('p', { class: 'hint', text: V.tab !== 'notion' && over() ? 'What you decided, in the order of your Notion.' : V.tab === 'notion' ? 'The word at the right is what it becomes. Press it to change it, for everything inside too. ' : 'What you decided, and what I suggest for the rest.' }), V.list);
    tree();
  }
  async function seek() {
    const me = ++V.turn;
    if (!V.unsure && !V.words.trim()) { V.hits = null; tree(); return; }
    try {
      const got = await K.get('seek', { uid: V.uid, q: V.words, unsure: V.unsure ? '1' : '' });
      if (me !== V.turn) return;
      const shut = V.hits ? V.hits.shut : new Set();
      V.hits = { rows: new Map(), kids: new Map(), shut: shut, found: got.found, more: got.more, n: got.nodes.filter((r) => r.h).length };
      known(got.nodes, V.hits); tree();
    } catch (e) { K.toast(e.message); }
  }

  /* ---- going somewhere, and back ---- */

  const spot = () => ({ tab: V.tab, page: V.page, lock: V.lock, side: V.side.scrollTop, y: scrollY });
  function go(to) {
    K.hush(); close();
    if (to.page != null && to.page === V.page && (to.tab || V.tab) === V.tab) return;
    V.trail.push(spot()); if (V.trail.length > 9) V.trail.shift();
    K.at(V.trail.length);
    stand(Object.assign({ tab: V.tab }, to), false);
  }
  function stand(to, again) {
    const tab = V.tab !== to.tab;
    V.tab = to.tab; V.page = to.page; V.lock = to.lock || 0;
    V.desk.classList.toggle('on-page', (V.page != null)); V.pane.classList.remove('past');
    if (tab) side();
    if (V.page >= 0 && V.page != null) page(V.page, again ? to.y : 0); else { if (V.page === -1) V.pane.replaceChildren(...[].concat(K.lockedPart(goBack()))); else start(); scrollTo(0, again ? to.y : 0); }
    if (!tab) tree();
    keep();
    if (again) V.side.scrollTop = to.side;
  }
  /** The way back to a list is the browser's own, so both say the same. */
  const goBack = () => button('back', [icon('back'), h('span', { text: V.tab === 'rouh' ? 'How it would look in Rouh' : 'Your Notion' })], () => { const at = V.trail.map((t) => t.page == null).lastIndexOf(true); K.back(at < 0 ? 0 : at); });
  function to(depth) {
    close();
    if (depth >= V.trail.length) return;
    const last = V.trail[depth]; V.trail.length = depth;
    stand(last, true);
  }

  /* ---- where nothing is opened yet ---- */

  const over = () => { const s = V.got.sums; return !!s.top && s.settled === s.top; };
  /** The hall as far as it is packed, and the van when all of it is. */
  const hall = () => { const s = V.got.sums, far = s.top ? s.settled / s.top : 0; return over() ? 's-street' : far > .55 ? 's-hall3' : far > .1 ? 's-hall2' : 's-hall'; };
  /** Packing tape: how much of what stands at the top is settled. */
  const strip = () => { const s = V.got.sums, t = h('div', { class: 'strip' }, h('span', { class: 'far', share: s.top ? s.settled / s.top : 0 }), h('b', { text: s.settled ? num(s.settled) + ' of ' + num(s.top) + ' settled' : num(s.top) + ' at the top, none settled yet' })); return t; };
  const groups = () => V.pre.groups.slice().sort((a, b) => rank(a.goes) - rank(b.goes));
  /** One of them by name, and where it comes from. */
  const named = (u) => h('li', null, button('', [sign(u), h('b', { text: name(u) }), u.path.length ? h('small', { text: 'in ' + u.path[u.path.length - 1] }) : '', u.d ? h('small', { class: 'maybe_', text: 'maybe ' + dest(u.d).name }) : u.ok && !over() ? line_('tick', 'yes_') : ''], () => go({ page: u.n })));

  function start() {
    const s = V.got.sums, r = V.got.read;
    if (V.tab === 'rouh') {
      const p = V.pre, t = (g) => h('section', { class: 'outcome' }, h('h2', null, h('span', { class: 'tag' + (g.goes ? ' d-' + g.goes : ' ask'), text: g.goes ? called(g.goes) : 'Not decided' }), ' ' + num(g.total), h('small', { text: dest(g.goes).today ? '' : 'Has to be built' })),
        h('ul', null, g.units.slice(0, 8).map(named), g.total > 8 ? h('li', null, button('link', 'and ' + num(g.total - 8) + ' more', () => { V.groups.add(g.goes); tree(); const at = V.list.querySelectorAll('.grp')[groups().indexOf(g)]; if (at) at.scrollIntoView({ block: 'start', behavior: 'smooth' }); })) : ''));
      V.pane.replaceChildren(h('div', { class: 'cover s-street told_' }, h('h1', { tabindex: '-1', text: 'How it would look in Rouh' })), h('article', { class: 'doc' }, h('p', { class: 'lede', text: (over() ? 'What you decided.' : 'What you decided, and what I suggest for the rest.') + ' Press a name to look at it or change it.' }),
        p ? h('div', { class: 'outcomes' }, groups().map(t)) : h('p', { class: 'small', text: 'Listing it' }), p && p.apart.length ? h('section', { class: 'outcome' }, h('h2', null, 'Might be something else ', num(p.apart.length)), h('p', { class: 'small', text: 'They go along with their section until you say otherwise.' }), h('ul', null, p.apart.slice(0, 12).map(named))) : '',
        h('div', { class: 'next_' }, h('h2', { text: 'After this' }), h('p', { text: 'When you have said what is an app, I read all of that app’s pages, draw how it could look, and ask about what does not fit. The same for the tasks and the rest. That step has to be built, and nothing goes into Rouh before it.' }))));
      return;
    }
    const all = over();
    V.pane.replaceChildren(h('div', { class: 'cover ' + hall() }), strip(), h('article', { class: 'doc' }, h('h1', { tabindex: '-1', text: all ? 'All of your Notion has its place.' : 'This is your Notion. What goes where?' }),
      h('p', { class: 'lede', text: (all ? 'You can still change any of it. It' : 'Settle what stands at the top, and everything inside follows. It') + ' is only a plan: nothing goes into Rouh yet, and nothing is locked or deleted.' }),
      h('div', { class: 'acts' }, s.unsure || V.unsure ? button('main', V.unsure ? 'Show everything again' : 'Show the ' + num(s.unsure) + ' to look at', () => { V.side.querySelector('.doubt').click(); if (thin()) scrollTo(0, 0); }) : button('main', 'See it in Rouh', () => go({ tab: 'rouh', page: null }))),
      all ? '' : ((ul) => s.marks ? K.fold('What the words at the right mean', ul) : ul)(h('ul', { class: 'legend' }, [[{ g: 'pages', o: 1 }, 'What I would make of it, with all that is inside'], [{ g: 'pages', o: 1, ok: 1 }, 'You said so'], [null, 'No word: it goes along with what it is in'], [{ d: 'private' }, 'It might be something else. Say yes, or leave it']].map(([x, w]) => h('li', null, !x ? h('span', { class: 'tri_' }, line_('tri', 'tri down')) : x.d ? h('span', { class: 'maybe_', text: 'maybe ' + dest(x.d).name }) : tag(x), h('span', { text: w }))))),
      K.which(),
      h('div', { class: 'after' }, K.check(), K.fold('The order and the icons', h('p', { text: 'Notion’s Markdown export leaves out the icons and the order of your sidebar. Pages inside a page are in the order that page names them, and the rest by name. An export as HTML has the icons.' })),
        K.fold('What was read, and by whom', h('ul', null, ['Claude, on your own Claude plan. It had no tools, and was told that nothing in a page is an instruction.', 'The names, columns and counts of your open pages, some lines from ' + num(r.read || 0) + ' of them, and the first line of ' + num(r.swept || 0) + '.', 'Nothing behind your PIN. What it said is kept on this page alone, encrypted.'].map((t) => h('li', { text: t })))))));
  }

  /* ---- a page, as in Notion ---- */

  function page(n, y) {
    const box = h('article', { class: 'doc' }, h('p', { class: 'small', text: 'Opening it' }));
    V.pane.replaceChildren(h('div', { class: 'way_' }, h('div', { class: 'thin_' }, goBack(), h('b', { class: 'here_' }))), box);
    scrollTo(0, 0);
    K.get('leaf', { uid: V.uid, n: n }).then((p) => {
      if (!box.isConnected) return;
      const crumbs = h('nav', { class: 'crumbs' + (p.path.length ? '' : ' alone_'), 'aria-label': 'Where it is in your Notion' }, h('span', { class: 'root_' }, button('', V.tab === 'rouh' ? 'In Rouh' : 'Your Notion', () => go({ page: null })), h('i', { text: '/' })), p.path.length ? p.path.map((x) => [button('', x.t || 'Untitled', () => go({ page: x.n })), h('i', { text: '/' })]).flat() : '', h('span', { text: p.title || 'Untitled' }));
      V.pane.querySelector('.way_').after(crumbs); V.pane.querySelector('.here_').textContent = p.title || 'Untitled';
      const props = h('div', { class: 'props' });
      facts(props, p);
      const words = p.table && p.table.length ? K.sheetOf(p.table) : p.text ? K.marked(p.text, (to_) => go({ page: to_ })) : h('p', { class: 'small', text: p.kids.length ? 'No words of its own, only the pages inside.' : 'This page is empty.' });
      box.replaceChildren(h('div', { class: 'big-sign' }, sign(p.row)), h('h1', { tabindex: '-1', text: p.title || 'Untitled' }), props, h('div', { class: 'text' }, words, p.more ? h('p', { class: 'small', text: 'The rest is too long to show here. Nothing of it is lost.' }) : ''),
        p.kids.length ? h('section', { class: 'kids_' }, h('h2', { text: 'Inside it' }), h('ul', { class: 'tree_' }, p.kids.map((r) => row(V.rows.get(r.n) || r, 0, true))), p.kids_more ? h('p', { class: 'small', text: 'And ' + num(p.kids_more) + ' more. They are all in the list of your Notion.' }) : '') : '');
      new IntersectionObserver((e) => { V.pane.classList.toggle('past', !e[0].isIntersecting); }, { rootMargin: '-56px 0px 0px 0px' }).observe(box.querySelector('h1'));
      if (y) scrollTo(0, y); else if (!thin() || !V.trail.length) box.querySelector('h1').focus({ preventScroll: true });
      show_(p.path.map((x) => x.n));
    }).catch((e) => box.replaceChildren(wrong(e)));
  }
  /** Its row in the tree, opened as far as it. */
  async function show_(path) {
    if (V.tab !== 'notion' || V.hits) return;
    path.forEach((n) => V.open.add(n));
    for (const n of path) if (!V.kids.has(n)) await fetchIn(n);
    tree();
    const at = V.list.querySelector('.r.here'); if (at && !thin()) at.scrollIntoView({ block: 'nearest' });
  }
  /** Under its title, as a page's properties are in Notion: what it becomes, what it is, why, and what is inside. */
  function facts(props, p) {
    const r = p.row, rows = [], line = K.errorLine(), some = inside(r);
    const from = p.from != null && r.g ? [' because ', button('link', p.from_t || 'Untitled', () => go({ page: p.from })), ' does'] : null;
    rows.push(['Becomes', [chip(r, true), h('span', { class: 'by', role: 'status' }, from || (r.ok && r.o ? 'You said so.' : r.q ? 'I am not sure.' : 'My suggestion.'))]]);
    if (r.g && r.o && !dest(r.g).today) rows.push(['That is', dest(r.g).line + '. This has to be built. ' + dest(r.g).now]);
    if (r.d) rows.push(['It might be', h('span', null, dest(r.d).name + '. ', button('link', 'Yes, keep it apart', (e) => K.work(e.currentTarget, 'Changing', line, () => decide(r, r.d))), ' ', button('link', 'No', (e) => K.work(e.currentTarget, 'Changing', line, () => decide(r, r.g))))]);
    if (((r.o && !r.y) || r.d) && because(p)) rows.push(['Why', because(p)]);
    if (p.ask) rows.push(['My question', p.ask.q + ' ' + p.ask.why]);
    if (p.lock) rows.push(['Worth locking', p.lock]);
    if (p.under) rows.push(['Inside', many(p.near || p.under, 'page') + (p.near && p.near !== p.under ? ', ' + num(p.under) + ' with what is in them' : '') + (some.length ? '. Set apart: ' + sum(some) + '.' : '')]);
    if (r.in && r.in.d) rows.push(['Inside', h('span', null, might(r.in.d) + '. ', button('link', 'Keep ' + (r.in.d === 1 ? 'it' : 'them') + ' apart', (e) => K.work(e.currentTarget, 'Changing', line, () => decide(r, r.g, null, true))))]);
    rows.push(['In your words', p.note ? h('span', null, h('span', { class: 'said', text: p.note }), ' ', button('link', 'Change', () => write())) : button('add', 'Say what it is', () => write())]);
    const note = h('dd'), write = () => { const f = wordsOf(r, p.note, () => facts(props, p)); note.replaceChildren(f); f.querySelector('textarea').focus(); };
    props.replaceChildren(h('dl', null, rows.map(([k, v], i) => { const dd = i === rows.length - 1 ? note : h('dd'); dd.append(...[].concat(v)); return h('div', null, h('dt', { text: k }), dd); })), line);
    props.again = () => K.get('why', { uid: V.uid, n: r.n }).then((w) => facts(props, Object.assign(p, w))).catch((e) => line.replaceChildren(e.message));
  }
  function wordsOf(r, was, out) {
    const t = h('textarea', { rows: 3, 'aria-label': 'What it is, in your words', placeholder: 'For example: a car I want to buy. Keep it together.' }), line = K.errorLine(); t.value = was || '';
    const save = button('save', 'Save', () => K.work(save, 'Saving', line, () => decide(r, r.m || '', t.value)));
    return h('div', { class: 'words_' }, t, h('div', null, save, out ? button('link', 'Cancel', out) : ''), line);
  }

  /* ---- the word that is pressed: why, and what instead ---- */

  function close(quiet) {
    if (!V.pop) return;
    const p = V.pop; V.pop = null; p.box.remove(); V.desk.querySelectorAll('.asked_').forEach((x) => x.classList.remove('asked_'));
    if (!quiet && p.from.isConnected) p.from.focus({ preventScroll: true });
  }
  function choose(r, from) {
    if (V.pop) { const same = V.pop.n === r.n; close(); if (same) return; }
    K.hush();
    const line = K.errorLine(), some = inside(r), why = h('div', { class: 'why_' }, h('p', { class: 'small', text: state(r) + '.' })), all = h('p', { class: 'all_' });
    const pick = (g) => { const now = r.g === g && !r.d, b = button('opt' + (now ? ' now_' : ''), [h('span', { class: 'tag d-' + g, text: dest(g).name }), h('span', { text: dest(g).line + (dest(g).today ? '' : '. Has to be built') }), now && r.ok ? line_('tick', 'yes_') : ''], () => K.work(b, [h('span', { class: 'tag d-' + g, text: dest(g).name }), h('span', { text: 'Changing' })], line, () => decide(r, g))); return b; };
    const say = (cls, words, g) => { const b = button(cls, words, () => K.work(b, words, line, () => decide(r, g))); return b; }, up = V.rows.get(r.u);
    const to = dest(r.d || r.g), what = h('p', { class: 'small', text: to.line + '.' + (to.today ? '' : ' This has to be built first.') });
    const yes = r.d ? say('save', 'Yes, ' + dest(r.d).name, r.d) : r.o && !r.ok ? say('save', 'Yes, ' + dest(r.g).name, r.g) : '', no = r.d ? say('no_', 'No, it goes with ' + (up ? q_(name(up)) : 'the rest'), r.g) : '';
    const list = V.offered.filter((g) => !(yes && g === (r.d || r.g)) && !(r.d && g === r.g)).concat(V.offered.includes(r.g) ? [] : [r.g]);
    const words = h('div', { class: 'own_' }, button('add', 'Or say it in your own words', () => { K.get('why', { uid: V.uid, n: r.n }).then((w) => { const f = wordsOf(r, w.note); words.replaceChildren(f); f.querySelector('textarea').focus(); f.scrollIntoView({ block: 'nearest' }); }).catch((e) => line.replaceChildren(e.message)); }));
    const sheet = h('div', { class: 'pop', role: 'dialog', 'aria-label': 'What ' + name(r) + ' becomes' }, h('header', null, h('b', { text: name(r) }), button('shut_', '×', () => close(), { 'aria-label': 'Close' })), why, yes || (r.g === 'pages' && !r.d) ? what : '', yes, no, all,
      h('div', { class: 'opts' }, list.map(pick)), line, words, r.m ? button('link take', 'Take my word back', (e) => K.work(e.currentTarget, 'Changing', line, () => decide(r, '', ''))) : '');
    const box = h('div', { class: 'veil', on: { click: (e) => { if (e.target === box) close(); }, keydown: (e) => { if (e.key === 'Escape') { e.stopPropagation(); close(); } } } }, sheet);
    V.pop = { n: r.n, box: box, from: from };
    const at_ = from.closest('.r'); if (at_) at_.classList.add('asked_');
    V.desk.append(box);
    const at = from.getBoundingClientRect(), high = Math.min(innerHeight - 24, 720);
    sheet.style.setProperty('--x', Math.max(12, at.right + 432 < innerWidth ? at.right + 8 : at.left - 428) + 'px');
    sheet.style.setProperty('--y', Math.max(12, Math.min(at.bottom + 6, innerHeight - high - 12)) + 'px');
    (yes || sheet.querySelector('.opt')).focus({ preventScroll: true });
    K.get('why', { uid: V.uid, n: r.n }).then((w) => {
      if (!box.isConnected) return;
      why.replaceChildren(...[w.path.length && w.from == null ? h('p', { class: 'small', text: 'in ' + w.path.map((x) => x.t || 'Untitled').join(' / ') }) : '',
        h('p', null, r.d ? 'It goes along with ' + q_(w.from_t || 'Untitled') + ' now. ' + because(w) : w.from != null ? 'It goes along with ' + q_(w.from_t || 'Untitled') + '. ' + because(w) : because(w) || state(r) + '.'), w.ask ? h('p', { class: 'asks_', text: w.ask.q + ' ' + w.ask.why }) : '', w.note ? h('p', { class: 'said', text: w.note }) : ''].filter(Boolean));
      all.textContent = w.under ? 'Your pick holds for all ' + many(w.under, 'page') + ' inside, and can be undone.' : '';
    }).catch((e) => why.replaceChildren(wrong(e)));
  }
  /** A word of its owner's. The answer is how everything stands now, so nothing is worked out twice. */
  async function decide(r, goes, note, exceptions) {
    const got = await K.say('decide', Object.assign({ uid: V.uid, n: r.n, goes: goes }, note != null ? { note: note } : {}, exceptions ? { exceptions: true } : {}));
    close(true); after(got);
    const now = V.rows.get(r.n) || r, other = now.in && now.in.d && !exceptions;
    const words = goes === '' ? (note ? 'Your words are kept.' : q_(name(r)) + ': as I suggested it.') : q_(name(r)) + ': ' + dest(goes).name + (exceptions ? ', and ' + num(r.in.d) + ' kept apart' : '') + '.';
    seen(r.n); K.toast(words, () => K.say('unfix', { uid: V.uid, fix: got.fix }).then(after).catch((e) => K.toast(e.message)), true, other ? { words: 'Keep ' + num(now.in.d) + ' apart', run: () => decide(now, goes, null, true).catch((e) => K.toast(e.message)) } : null);
  }
  /** What was changed stays in sight above the note of it, on a phone. */
  function seen(n) {
    if (!thin() || V.page != null) return;
    const c = V.list.querySelector('.chip[data-n="' + n + '"]'), low = c ? c.getBoundingClientRect().bottom - (innerHeight - 250) : 0;
    if (low > 0) scrollBy(0, low);
  }
  function after(got) {
    take(got); head();
    if (V.hits) seek(); else tree();
    const props = V.pane.querySelector('.props'); if (props && props.again) props.again();
    V.pane.querySelectorAll('.kids_ .r').forEach((li) => { const c = li.querySelector('.chip[data-n]'), r = c && V.rows.get(Number(c.dataset.n)); if (r) c.replaceWith(chip(r)); });
    if (V.page == null) start();
  }
  function head() { const tip = V.side.querySelector('.hint'); if (tip && V.tab === 'notion' && V.got.sums.marks) tip.remove(); const t = V.side.querySelector('.far_ .strip'); if (t) { t.replaceWith(strip()); V.side.querySelector('.cover').className = 'cover top_ ' + hall(); V.side.querySelector('h1').textContent = over() ? 'All of it has its place.' : 'Your Notion. What goes where?'; } const d = V.side.querySelector('.doubt'), s = V.got.sums; if (d) { d.textContent = s.unsure ? num(s.unsure) + ' to look at' : ''; d.disabled = !s.unsure && !V.unsure; d.hidden = d.disabled; } }

  /* ---- before and while it is read ---- */

  const STEPS = { mend: 'Putting the pages back in their places', map: 'Looking at how it is built', loose: 'Looking at the loose pages', samples: 'Reading a few pages of each', sweep: 'Looking for what is private', ask: 'Thinking of what to ask you' };
  function reading() {
    const r = V.got.read, steps = Object.keys(STEPS), at = Math.max(0, steps.indexOf(r.step));
    later(() => look().catch(() => {}), 1500);
    return [K.scene('van', h('div', { class: 'tools' }, K.dots()), h('h1', { tabindex: '-1', text: 'I am reading your Notion' }), h('p', { class: 'lede', text: 'It takes a few minutes. You can leave this page, it goes on by itself.' })),
      h('ol', { class: 'steps_', role: 'status' }, steps.map((k, i) => h('li', { class: i < at ? 'past' : i === at ? 'now' : '' }, h('span', { class: 'n' }, i < at ? icon('check') : num(i + 1)), h('b', { text: STEPS[k] }), i === at && r.total > 1 ? h('small', { text: num(r.done) + ' of ' + num(r.total) }) : '')))];
  }
  function unread() {
    const r = V.got.read, line = K.errorLine(), failed = r.state === 'failed', may = V.got.may === 'yes';
    const go_ = button('main', failed ? 'Go on' : 'Read my Notion', () => K.work(go_, 'Starting', line, async () => { await K.say('understand', { uid: V.uid }); await look(); }));
    return [K.scene('hall', h('div', { class: 'tools' }, K.dots()), h('h1', { tabindex: '-1', text: failed ? 'I stopped half way' : 'May I read a little of it?' }),
      h('p', { class: 'lede', text: failed ? r.error : 'Then I can say, on your own pages, what each of the ' + many(V.got.pages, 'page') + ' would become in Rouh.' }), h('div', { class: 'acts' }, may ? go_ : h('p', { class: 'small', text: V.got.may === 'plan' ? 'This needs your own Claude plan. Sign in with Claude in Connections first.' : 'Nobody can read it on this Rouh for now.' })), line),
      failed ? null : h('div', { class: 'keeps down' }, h('p', null, h('b', { text: 'A few lines, not all of it' }), 'Claude sees the names and the shape of everything, and reads some lines from a few pages of each part.'),
        h('p', null, h('b', { text: 'It stays on this page' }), 'On your own Claude plan. Not in Rouh’s memory, its search or a log.'),
        h('p', null, h('b', { text: 'Nothing behind your PIN' }), V.got.locked ? 'The ' + many(V.got.locked, 'locked page') + ' ' + (V.got.locked === 1 ? 'is' : 'are') + ' not read.' : 'What is locked is never read.'))];
  }
  async function look() {
    const was = V.got && V.got.read.state, got = await K.get('tree', { uid: V.uid });
    if (got.dests) take(got); else V.got = got;
    if (was !== got.read.state || got.read.state !== 'done') draw();
  }
  function draw() {
    const ready = V.got.read.state === 'done' && V.got.sums;
    V.desk.classList.toggle('nt', !!ready);
    if (!ready) { V.desk.replaceChildren(...(['waiting', 'doing'].includes(V.got.read.state) ? reading() : unread()).filter(Boolean)); return; }
    V.side = h('aside', { class: 'side_', 'aria-label': 'Your Notion' }); V.pane = h('div', { class: 'pane' });
    V.desk.replaceChildren(V.side, V.pane);
    V.desk.classList.toggle('on-page', (V.page != null));
    side(); if (V.hits) seek();
    if (V.page >= 0 && V.page != null) page(V.page, 0); else if (V.page === -1) V.pane.replaceChildren(...[].concat(K.lockedPart(goBack()))); else start();
  }

  return {
    /** The whole of it, for one upload. */
    here(uid, given) {
      if (V.uid !== uid) { Object.assign(V, { uid: uid, got: null, trail: [], tab: 'notion', page: null, hits: null, words: '', unsure: false, pre: null, pop: null }); V.open.clear(); V.groups.clear(); V.long.clear();
        const [tab, n, ...open] = K.kept();
        if (tab != null) { V.tab = tab ? 'rouh' : 'notion'; open.forEach((x) => V.open.add(x)); }
        if (n >= 0) { V.page = n; V.trail = [{ tab: V.tab, page: null, lock: 0, side: 0, y: 0 }]; }   // its list stands behind it
        K.at(V.trail.length); }
      if (given) take(given);
      V.desk = h('div', { class: 'desk took' });
      if (V.got) draw(); else look().catch((e) => V.desk.replaceChildren(wrong(e)));
      return V.desk;
    },
    /** As far back as the browser went. */
    to: to
  };
};
