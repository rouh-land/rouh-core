/* The server of the prototype: an invented Notion of the real size, and the same answers the real one gives. Nothing here is anybody's. */
(function () {
  window.RouhDreamLock = { MAC: 'mac', macState: async () => null };
  Object.defineProperty(document.getElementById('notion'), 'activeElement', { get: () => document.activeElement });
  let r = 7; const rnd = (n) => { r = (r * 1103515245 + 12345) % 2147483648; return r % n; };
  const AREAS = ['Me', 'Home', 'Work', 'Shop on the corner', 'Reading & watching', 'Kitchen table', 'Mountains', 'Old things', 'Ideas', 'Learning', 'Family', 'People', 'Money', 'Band', 'Misc 2'];
  const BIG = [
    ['v4', 'Me', 156, 'journal', 3, 1], ['Zone 2', 'Mountains', 64, 'tracker', 3], ['Dr. Anders', 'Me', 11, 'health', 2, 1], ['Places to be', 'Mountains', 37, 'trips', 3], ['Shelf', 'Reading & watching', 84, 'library', 3], ['Sunday films', 'Reading & watching', 65, 'library', 3],
    ['Larkfield', 'Home', 108, 'project', 3], ['Tuesday food', 'Kitchen table', 38, 'recipes', 3], ['Drawer', 'Home', 29, 'reference', 2], ['Fridays', 'Work', 143, 'clients', 2], ['Monday', 'Work', 96, 'meetings', 3], ['Now / Later', 'Work', 44, 'tasks', 3],
    ['Life OS Ultimate', '', 77, 'template', 3], ['Sparks', 'Ideas', 46, 'ideas', 2], ['Northlight', 'Band', 26, 'project', 1, 0, { q: 'Is this a job with an end, or something you are writing?', why: 'There are costs and meetings, as in a project, and 14 long pages that read like chapters.', a: ['project', 'writing'] }],
    ['Hanna', 'People', 23, 'personal', 1, 1, { q: 'Notes about one person: private, or only to reach them?', why: 'Birthdays and sizes, and also how the two of you are doing.', a: ['personal', 'people'] }], ['Everybody', 'People', 62, 'people', 3], ['Spring', 'Home', 12, 'reference', 1, 0, { q: 'A garden list that goes on, or the project of one spring?', why: 'Half the pages are lists of plants. The others have dates, all from one April.', a: ['reference', 'project'] }],
    ['A very long name that somebody gave to a page one evening and never thought of again', 'Old things', 20, 'notes', 2], ['', 'Misc 2', 8, 'unknown', 1, 0, { q: 'Lists from a shop, or loose notes?', why: 'Some pages are orders. The rest are single lines with nothing in common.', a: ['records', 'pile'] }], ['🎸', 'Band', 31, 'writing', 2], ['Evening course', 'Learning', 58, 'study', 3], ['2019', 'Money', 24, 'money', 3]];
  const NAMES = 'Stairs,Blue folder,Lists,Ana,Before June,Tools,Van,Second try,Quotes,Plan B,Sizes,Winter,The other one,Forms,Notes 3,Thursday,Tiles,Copies,Bike,Rules,Ferry,Open points,Paint,Radio,Spare keys'.split(',');
  const KS = ['notes', 'reference', 'project', 'writing', 'tasks', 'ideas', 'records', 'goals', 'events', 'places', 'things', 'empty'];
  const KINDS = window.MADE_UP_KINDS;
  let id = 0, at = 0; const things = [], areas = AREAS.map((t, i) => ({ n: 5000 + i, title: t }));
  const add = (title, area, pages, kind, sure, lock, ask, single) => { const a = areas.find((x) => x.title === area); things.push({ id: ++id, n: (at += 300), title: title, kind: kind, sure: sure, pages: pages, top: a ? { n: a.n, title: a.title } : null, trail: !single && a && rnd(5) === 0 ? [NAMES[rnd(25)]] : [], told: false, lock: !!lock, alone: !lock && pages > 40 && rnd(4) === 0 ? 1 + rnd(3) : 0, ask: ask || null, single: !!single }); };
  BIG.forEach((b) => add(...b));
  for (let i = 0; i < 86; i++) add(NAMES[rnd(25)] + (rnd(3) ? '' : ' ' + (2 + rnd(7))), AREAS[rnd(15)], 1 + rnd(7), KS[rnd(12)], 1 + (rnd(5) > 0) + (rnd(3) > 0), 0, null, false);
  for (let i = 0; i < 52; i++) add(NAMES[rnd(25)] + ' ' + (i + 1), AREAS[rnd(15)], 1, KS[rnd(12)], 1 + (rnd(4) > 0) + (rnd(3) > 0), 0, null, true);
  const mode = new URLSearchParams(location.search).get('as') || '';
  let read = mode === 'new' || mode === 'noplan' ? { state: 'none' } : mode === 'reading' ? { state: 'doing', step: 'samples', done: 42, total: 108 } : mode === 'failed' ? { state: 'failed', error: 'Your Claude plan seems to be used up for now. Try again later. What is done is kept.' } : { state: 'done', read: 224, swept: 790 };
  const back = {}; let fixes = 0;
  const pages = () => things.reduce((n, t) => n + t.pages, 0);
  const mine = () => JSON.parse(JSON.stringify({ read: read, may: mode === 'noplan' ? 'plan' : 'yes', pages: pages(), locked: 225, kinds: KINDS.kinds, groups: KINDS.groups, things: mode ? [] : things.filter((t) => t.pages), areas: areas }));
  const keep = (run) => { const f = ++fixes; back[f] = JSON.stringify(things); const id_ = run(); return { mine: mine(), fix: f, id: id_ }; };
  const of = (q) => things.find((t) => t.id === Number(q));
  const LINES = ['Rain all day. I did not go in the end, and it was the right thing.', 'Third man, third opinion. This one tapped the wall for a long time.', 'They want it before the summer, and they want it cheaper.', 'Bedroom left 118 by 141. Measure again, the tape slipped.', 'Ask Ida about the boxes. Two are missing.', ''];
  const TITLES = ['Lunch with dad, then the dentist', 'New car smell', 'Call, 4 March', 'The damp', 'How to Travel Light', 'Hill repeats', 'Window sizes', 'Packing, the small bag', 'Untitled', 'What they said no to'];
  const some = (t, from, n) => Array.from({ length: Math.max(0, Math.min(n, t.pages - from)) }, (_, i) => ({ n: t.n + from + i + (t.pages > 1 ? 1 : 0), title: t.pages === 1 ? t.title : TITLES[(from + i) % 10] + (from + i > 9 ? ' ' + (from + i) : ''), line: LINES[(from + i) % 6], kind: 'page', pages: !t.single && (from + i) % 17 === 3 ? 4 : 0 }));
  const TEXT = '## Tuesday\n\nRain all day. I did not go in the end, and it was the right thing.\n\n- [x] Ask about the boxes\n- [ ] Measure the **left** window again\n\n| Room | Width | Height |\n|---|---|---|\n| Bedroom left | 118 | 141 |\n| Kitchen | 96 | 120 |\n\n> The tape slipped, so none of this is to be trusted.\n\n' + 'Then a long stretch of nothing much, which I still like to read again. We ate late. Somebody played the piano two floors up, badly, and then well.\n\n'.repeat(5);
  const ANSWERS = {
    state: () => ({ lock: true, understands: true, mine: mine(), imports: [{ uid: 'made-up', name: 'Export.zip', size: 2.1e9, state: 'ready', pages: 1751, locked: 225, locked_files: 12, databases: 57, images: 900, files: 120, made_at: 1798800000, counts: { files: 3120, faults: 3, parts_gone: 0, twice: 4 } }] }),
    mine: () => { if (read.state === 'doing' && read.done < 108) read.done += 6; return mine(); },
    understand: () => { read = { state: 'doing', step: 'map', done: 1, total: 3 }; return {}; },
    thing: (q) => { const t = of(q.id); return { why: { journal: 'Every page is one day of yours, told by you, and none has another inside it.', library: 'Each row has an author and a state, from to read to gave up.' }[t.kind] || 'The pages are about one subject and lean on each other.', was: t.id % 4 === 0 ? 'From its name I had taken it for notes. Reading a few pages changed that.' : '', lock_why: t.lock ? 'It says how you feel about people who are named.' : '', lock_off: !!t.off, changed: t.was && t.was !== t.kind ? t.was : '',
      alone: t.alone ? some(t, 0, t.alone).map((p) => ({ n: p.n, title: p.title, why: 'reads like a diary entry' })) : [], makes: t.kind === 'tasks' ? '23 tasks. 21 are done and stay behind.' : t.kind === 'people' ? '41 contacts. The other 21 pages have no number, address or birthday.' : '', behind: t.id === 1 ? 14 : 0, opens: t.pages > 5,
      slips: Array.from({ length: Math.min(t.pages, 240) }, (_, i) => [t.n + i + 1, i % 9 === 5 ? 0 : 200 + ((i * 7919) % 1800), i % Math.ceil(t.pages / 6) === 2 ? 1 : t.alone && i % 50 === 7 ? 2 : 0]),
      evidence: [['62%', 'have a day in their name'], [180, 'words is the usual length'], [2, 'tables among them'], [Math.min(6, t.pages), 'of them I read in part']], items: some(t, 0, 40), next: t.pages > 40 ? 40 : null }; },
    inside: (q) => q.id ? { items: some(of(q.id), Number(q.after), 40), next: of(q.id).pages > Number(q.after) + 40 ? Number(q.after) + 40 : null } : { items: [], next: null },
    leaf: (q) => { const n = Number(q.n), t = [...things].reverse().find((x) => x.n <= n && n < x.n + 300), i = t ? n - t.n - 1 : -1; return { n: n, title: t ? (t.pages === 1 ? t.title : TITLES[((i % 10) + 10) % 10]) : 'An area', thing: t ? t.id : 0, text: n % 5 === 4 ? '' : TEXT, table: n % 7 === 5 ? [['Name', 'Author', 'State'], ['Piranesi', 'S. Clarke', 'read'], ['Stoner', 'J. Williams', 'gave up']] : null, pages: i % 17 === 3 ? 4 : 0, items: i % 17 === 3 ? some(things[1], 0, 4) : [], next: null, over: t && t.top ? [t.top.title, t.title || 'No name'] : [], lock: t && t.lock ? 'It says how you feel about people who are named.' : '', makes: '' }; },
    five: () => ({ items: [1, 7, 10, 2, 9].map((i) => { const t = of(i), p = some(t, rnd(Math.max(1, t.pages - 1)), 1)[0]; return { n: p.n, title: p.title, line: p.line || LINES[2], thing: t.id }; }) }),
    find: (q) => { const got = things.filter((t) => t.title.toLowerCase().includes(q.q.toLowerCase())).slice(0, 30); return { items: got.map((t) => ({ n: t.n, title: t.title, line: t.top ? 'In ' + t.top.title : '', thing: { id: t.id, kind: t.kind }, pages: t.pages > 1 ? t.pages : 0 })), more: false }; },
    is: (b) => keep(() => { const t = of(b.id); t.lock = KINDS.kinds[b.kind].shut && (t.kind !== b.kind || t.lock); t.was = t.was || t.kind; t.kind = b.kind; t.told = true; }),
    yes: (b) => keep(() => { b.ids.forEach((i) => { of(i).told = true; }); }),
    shut: (b) => keep(() => { const t = of(b.id); t.lock = b.on; t.off = !b.on; }),
    apart: (b) => keep(() => { b.ns.forEach((n) => { const t = [...things].reverse().find((x) => x.n <= n); t.pages -= 1; const i = n - t.n - 1; things.push(Object.assign({}, t, { id: ++id, n: 90000 + id, title: TITLES[((i % 10) + 10) % 10], pages: 1, kind: b.kind, told: true, single: true, ask: null, lock: false, alone: 0 })); }); return id; }),
    whole: (b) => keep(() => { const a = areas.find((x) => x.n === b.n), inn = things.filter((t) => t.top && t.top.n === a.n), n = inn.reduce((x, t) => x + t.pages, 0); inn.forEach((t) => { t.pages = 0; }); things.push({ id: ++id, n: 80000 + id, title: a.title, kind: b.kind, sure: 3, pages: n, top: null, trail: [], told: true, lock: false, alone: 0, ask: null, single: false }); return id; }),
    unfix: (b) => { const was = JSON.parse(back[b.fix]); things.splice(0, things.length, ...was); return { mine: mine() }; }
  };
  window.fetch = async (path, init) => {
    const url = new URL(path, 'https://made.up'), word = url.pathname.split('/').pop(), q = init && init.body ? JSON.parse(init.body) : Object.fromEntries(url.searchParams);
    await new Promise((ok) => setTimeout(ok, 30));
    if (!ANSWERS[word]) return new Response(JSON.stringify({ error: 'The drawing does not go this far.' }), { status: 404 });
    return new Response(JSON.stringify(ANSWERS[word](q)), { status: 200 });
  };
})();
