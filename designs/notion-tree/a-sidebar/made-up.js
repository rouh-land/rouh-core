/* The server of the prototype: an invented Notion, and the same answers the real one gives. Nothing here is anybody's. */
(function () {
  window.RouhDreamLock = { MAC: 'mac', macState: async () => null };
  Object.defineProperty(document.getElementById('notion'), 'activeElement', { get: () => document.activeElement });
  let r = 7; const rnd = (n) => { r = (r * 1103515245 + 12345) % 2147483648; return r % n; };
  const KINDS = { journal: ['Journal', 'private'], tasks: ['To-do list', 'task'], project: ['Project', 'pages'], recipes: ['Recipes', 'app'], library: ['Books, films and links', 'app'], tracker: ['Habits and measures', 'app'], notes: ['Notes on subjects', 'pages'], reference: ['To look up', 'pages'],
    meetings: ['Meeting notes', 'pages'], people: ['People', 'people'], trips: ['Trips', 'travel'], goals: ['Goals', 'goals'], events: ['Dates', 'calendar'], template: ['A template, hardly used', 'archive'], pile: ['Loose notes', 'pages'], unknown: ['I cannot tell', 'pages'] };
  const SAW = { 'The old van': 'Wiring, roof and papers for one van, and what it cost.', Kitchen: 'Soups, bread and dishes for guests, each with what goes in.', Larkfield: 'Plans, costs and talks with the town for one building.', Mondays: 'One page for each Monday, with who was there.', 'Evening course': 'Lessons in order, with exercises.', 'Songs for the road': 'Titles with a singer, no dates.', House: 'Boiler, paint and neighbours, things you look up again.', Northlight: 'Costs and dates, and 14 long pages.', Hanna: 'Her birthday and sizes, and also how the two of you are doing.' };
  const WHY = { journal: 'Every page is one day, told by you.', recipes: 'Each page has what goes in and what to do.', tracker: 'The same few numbers, week after week.', library: 'Each row has an author and a state.', trips: 'Days, hotels and a packing list.', template: 'Notion’s own starter page, never filled in.', unknown: 'The few lines on it could be orders or notes.' };
  // title, kind ('' = it only holds others), how sure, what is inside; * a database; # locked
  const T = [
    ['Me', '', 0, [['v4', 'journal', 90, 156], ['#', '', 0, 1], ['#', '', 0, 1], ['#', '', 0, 1], ['#', '', 0, 1], ['#', '', 0, 1], ['Goals for this year', 'goals', 82, 6], ['Morning list', 'tracker', 70, [['*Weeks', '', 0, 40], ['How it works', '', 0, 0]]], ['Hanna', 'people', 44, 7]]],
    ['The old van', 'project', 78, [['Sound', '', 0, [['Speakers', '', 0, 0], ['Wiring', '', 0, 3]]], ['Papers', '', 0, 4], ['What it cost', '', 0, 0], ['Roof', '', 0, [['Window sizes', '', 0, 0], ['Rust', '', 0, 2]]], ['Songs for the road', 'library', 84, 12]]],
    ['Kitchen', 'recipes', 93, [['Soups', '', 0, 9], ['Bread', '', 0, 14], ['For guests', '', 0, 11]]],
    ['Work', '', 0, [['*Everything to do', 'tasks', 95, 150], ['Mondays', 'meetings', 91, 96], ['Larkfield', 'project', 88, [['Plans', '', 0, 12], ['*Costs', '', 0, 30], ['Talks with the town', '', 0, 8]]], ['Handbook', 'reference', 80, 22], ['Sparks', 'notes', 55, 18], ['Who is who', 'people', 90, 41]]],
    ['Reading & watching', 'library', 94, [['*Shelf', '', 0, 84], ['*Sunday films', '', 0, 65], ['Quotes', '', 0, 0]]], ['Mountains', '', 0, [['Places to be', 'trips', 88, 37], ['Zone 2', 'tracker', 90, 64], ['Boots', 'reference', 62, 0], ['Hut numbers', 'reference', 81, 0]]],
    ['🎸 Band', '', 0, [['Northlight', 'project', 42, 26], ['Chords', 'reference', 85, 12], ['Dates', 'events', 86, 9]]], ['House', 'reference', 76, [['Boiler', '', 0, 0], ['Paint colours', '', 0, 0], ['Spring', '', 0, 12], ['Neighbours', 'people', 74, 5]]], ['Life OS Ultimate', 'template', 97, 77],
    ['Evening course', 'notes', 85, 58], ['Inbox', '', 0, [['Blue folder', 'pile', 66, 0], ['Thursday', 'pile', 71, 0], ['Second try', 'pile', 64, 0], ['Ask Ida', 'pile', 77, 0], ['Tiles', 'reference', 61, 0], ['Ferry', 'trips', 70, 0], ['Untitled', 'unknown', 20, 0], ['Radio', 'pile', 68, 0]]],
    ['A very long name that somebody gave to a page one evening and never thought of again', 'notes', 66, 4], ['Orders 3', 'unknown', 24, 8], ['', 'pile', 72, 0], ['Money', 'reference', 79, [['*2019', '', 0, 24], ['Accounts', '', 0, 0]]], ['To sell', 'notes', 58, 0], ['Empty page', 'template', 92, 0], ['Winter cabin', 'trips', 86, 6], ['Router settings', 'reference', 71, 0], ['Gifts', 'notes', 83, 11], ['House rules', 'reference', 90, 0], ['Old phone numbers', 'people', 77, 0], ['Letters to the council', 'project', 74, 5], ['Running', 'tracker', 89, 30], ['#', '', 0, 1]];
  const NAMES = 'Stairs,Lists,Before June,Tools,Plan B,Sizes,Winter,The other one,Forms,Notes,Copies,Bike,Rules,Open points,Paint,Spare keys'.split(',');
  const all = new Map(), kids = new Map(); let id = -1;
  const grow = (up, some) => { kids.set(up, some.map(([t, kind, sure, inn]) => { const n = ++id, lock = t === '#', base = /^\*/.test(t), e = /^(\p{Extended_Pictographic})\s*(.*)$/u.exec(t);
    all.set(n, { n: n, u: up, lock: lock, k: lock ? 4 : base ? 2 : up >= 0 && all.get(up).k === 2 ? 1 : 0, t: lock ? '' : e ? e[2] : t.replace('*', ''), i: e ? e[1] : '', kind: kind, sure: sure, full: !!inn || (t !== 'Empty page' && n % 11 !== 3), mark: null, note: '' });
    if (!lock && inn) grow(n, Array.isArray(inn) ? inn : Array.from({ length: inn }, (_, i) => [NAMES[(i + n) % 16] + (i > 15 ? ' ' + i : ''), '', 0, 0])); return n; })); };
  grow(-1, T);
  const under = (n) => (kids.get(n) || []).flatMap((k) => [k, ...under(k)]);
  const size = (n) => under(n).length + 1, base = (x) => x.sure < 60 && x.kind !== 'journal' ? 'pages' : KINDS[x.kind][1];
  const apart = (x) => x.kind === 'journal' ? 'private' : ['library', 'recipes', 'tracker'].includes(x.kind) && x.sure >= 80 && size(x.n) >= 10 ? 'app' : x.kind === 'people' && x.sure >= 85 && size(x.n) >= 5 ? 'people' : x.kind === 'tasks' ? 'task' : '';
  const parts = (n) => (kids.get(n) || []).flatMap((k) => all.get(k).lock ? [] : all.get(k).kind ? [k] : parts(k));
  const whole = (n) => { const by = {}; let t = 0, p = 0; parts(n).forEach((k) => { const g = base(all.get(k)); by[g] = by[g] || [0, 0]; by[g][0]++; by[g][1] += size(k); t++; p += size(k); }); return (Object.entries(by).find(([, v]) => v[0] >= .6 * t && v[1] >= .6 * p) || ['pages'])[0]; };
  function decide() {
    const walk = (up, over) => (kids.get(up) || []).forEach((n) => { const x = all.get(n), m = x.mark;
      x.e = x.lock ? { g: 'private', by: 'lock', from: n } : m ? { g: m, by: 'you', from: over.g === m ? over.from : n } : over.g ? { g: over.g, by: over.by, from: over.from } : { g: x.kind ? base(x) : parts(n).length ? whole(n) : 'pages', by: 'rouh', from: n };
      x.e.ok = over.ok || !!m; const d = !x.lock && !m && over.g && x.kind && !over.other ? apart(x) : ''; x.e.d = d !== x.e.g ? d : ''; x.e.other = over.other && !m || !!x.e.d; walk(n, x.e); });
    walk(-1, { g: '', by: '', from: -1, ok: false });
    all.forEach((x) => { x.in = {}; });
    all.forEach((x) => { [x.e.d ? 'd' : '', x.e.by === 'you' && x.e.from === x.n ? x.e.g : ''].filter(Boolean).forEach((k) => { for (let u = x.u; u >= 0; u = all.get(u).u) all.get(u).in[k] = (all.get(u).in[k] || 0) + 1; }); });
  }
  const unsure = (x) => !!x.e.d;
  const mode = new URLSearchParams(location.search).get('as') || '';
  if (mode === 'settled' || mode === 'sure') kids.get(-1).forEach((n) => { if (!all.get(n).lock) { const k = all.get(n).kind; all.get(n).mark = k && KINDS[k][1] ? KINDS[k][1] : ['app', 'pages', 'archive', 'task'][n % 4]; } });
  decide();
  const row = (n, hit) => { const x = all.get(n), e = x.e; if (x.lock) return { n: n, u: x.u, k: 4, c: 0, pages: x.pages || 1 };
    return { n: n, u: x.u, k: x.k, t: x.t, g: e.g, c: (kids.get(n) || []).length, i: x.i, f: x.full, o: e.from === n, y: e.by === 'you', m: x.mark || '', ok: e.ok, q: false, d: e.d, in: Object.keys(x.in).length ? x.in : undefined, h: hit && hit.has(n) }; };
  const walk = (up) => { const some = kids.get(up) || [], locks = some.filter((n) => all.get(n).lock), few = locks.length > 3; if (few) all.get(locks[0]).pages = 31; return some.filter((n) => !(few && locks.slice(1).includes(n))).flatMap((n) => [n, ...walk(n)]); };
  const path = (n) => { const out = []; for (let u = all.get(n).u; u >= 0; u = all.get(u).u) out.unshift(u); return out; };
  const sums = () => { const top = kids.get(-1).filter((n) => !all.get(n).lock); return { pages: [...all.values()].filter((x) => !x.lock).length, top: top.length, marks: [...all.values()].filter((x) => x.mark).length, settled: top.filter((n) => all.get(n).e.ok).length, unsure: [...all.values()].filter(unsure).length, locked: 225 }; };
  let read = mode === 'new' || mode === 'noplan' ? { state: 'none' } : mode === 'reading' ? { state: 'doing', step: 'samples', done: 42, total: 108 } : mode === 'failed' ? { state: 'failed', error: 'Your Claude plan seems to be used up for now. Try again later. What is done is kept.' } : { state: 'done', read: 224, swept: 790 };
  const tree = () => read.state !== 'done' ? { read: read, may: mode === 'noplan' ? 'plan' : 'yes', pages: [...all.values()].filter((x) => !x.lock).length, locked: 225, nodes: [] } : Object.assign({}, window.MADE_UP_KINDS, { read: read, nodes: walk(-1).map((n) => row(n)), whole: true, sums: sums() });
  const why = (n) => { const x = all.get(n), e = x.e, from = all.get(e.from), k = x.kind || (e.by && from.kind) || ''; return { n: n, title: x.t, icon: x.i, path: path(n).map((u) => ({ n: u, t: all.get(u).t })), is: k ? KINDS[k][0] : '', why: SAW[x.t] || WHY[k] || (k ? 'The pages are about one subject and lean on each other.' : ''), from: e.from === n ? null : e.from, from_t: e.from === n ? '' : from.t, whole: !!x.kind, near: (kids.get(n) || []).filter((k) => !all.get(k).lock).length, parts: (k ? [] : parts(n)).slice(0, 5).map((y) => [all.get(y).t, KINDS[all.get(y).kind][0]]), parts_more: Math.max(0, (k ? [] : parts(n)).length - 5),
    ask: x.t === 'Northlight' && unsure(x) ? { q: 'Is this a job with an end, or something you go on writing?', why: 'There are costs and dates, and 14 long pages that read like chapters.' } : null, row: row(n), lock: x.kind === 'journal' ? 'It tells your days, and how you felt.' : '', under: under(n).length, note: x.note }; };
  const TEXT = '## Tuesday\n\nRain all day. I did not go in the end, and it was the right thing.\n\n- [x] Ask about the boxes\n- [ ] Measure the **left** window again\n\n| Room | Width | Height |\n|---|---|---|\n| Bedroom left | 118 | 141 |\n| Kitchen | 96 | 120 |\n\n> The tape slipped, so none of this is to be trusted.\n\n' + 'Then a long stretch of nothing much, which I still like to read again. Somebody played the piano two floors up, badly, and then well.\n\n'.repeat(3);
  const back = {}; let fixes = 0;
  const ANSWERS = {
    state: () => ({ lock: true, understands: true, tree: tree(), imports: [{ uid: 'made-up', name: 'Export.zip', size: 2.1e9, state: 'ready', pages: [...all.values()].filter((x) => !x.lock).length, locked: 225, locked_files: 12, databases: 57, images: 900, files: 120, made_at: 1798800000, counts: { files: 3120, faults: 3, parts_gone: 0, twice: 4 } }] }),
    tree: () => { if (read.state === 'doing' && read.done < 108) read.done += 6; return tree(); },
    understand: () => { read = { state: 'doing', step: 'map', done: 1, total: 3 }; return {}; },
    seek: (q) => { const hit = walk(-1).filter((n) => { const x = all.get(n); return !x.lock && (q.unsure ? unsure(x) : q.q.length > 1 && x.t.toLowerCase().includes(q.q.toLowerCase())); }), now = new Set(hit.slice(0, 60)), keep = new Set([...now].flatMap((n) => [n, ...path(n)])); return { nodes: walk(-1).filter((n) => keep.has(n)).map((n) => row(n, now)), found: hit.length, more: hit.length > now.size }; },
    preview: () => { const by = {}, count = {}; walk(-1).forEach((n) => { const x = all.get(n); if (x.lock) return; count[x.e.from] = (count[x.e.from] || 0) + 1; if (x.e.from === n && x.e.g) (by[x.e.g] = by[x.e.g] || []).push(n); });
      return { groups: Object.entries(by).map(([g, ns]) => ({ goes: g, total: ns.length, unsure: ns.filter((n) => unsure(all.get(n))).length, pages: ns.reduce((s, n) => s + count[n], 0), units: ns.map((n) => Object.assign(row(n), { path: path(n).map((u) => all.get(u).t || 'Untitled'), pages: count[n] })) })), locked: 225, apart: [...all.values()].filter((x) => x.e.d).map((x) => Object.assign(row(x.n), { path: path(x.n).map((u) => all.get(u).t || 'Untitled') })), sums: sums() }; },
    why: (q) => why(Number(q.n)),
    leaf: (q) => { const n = Number(q.n), x = all.get(n); return Object.assign(why(n), { kids: (kids.get(n) || []).filter((k) => !all.get(k).lock).slice(0, 100).map((k) => row(k)), kids_more: 0, text: x.k !== 2 && x.full && n % 7 !== 2 ? TEXT : '', table: x.k === 2 ? [['Name', 'Author', 'State'], ['Piranesi', 'S. Clarke', 'read'], ['Stoner', 'J. Williams', 'gave up']] : null }); },
    decide: (b) => { const f = ++fixes; back[f] = JSON.stringify([...all.values()].map((x) => [x.n, x.mark, x.note])); const x = all.get(b.n), other = b.exceptions ? under(b.n).filter((n) => all.get(n).e.d).map((n) => [n, all.get(n).e.d]) : []; x.mark = b.goes || null; if (b.note != null) x.note = b.note; other.forEach(([n, g]) => { all.get(n).mark = g; }); decide(); return Object.assign(tree(), { fix: f }); },
    unfix: (b) => { JSON.parse(back[b.fix]).forEach(([n, m, note]) => { all.get(n).mark = m; all.get(n).note = note; }); decide(); return tree(); }
  };
  window.fetch = async (path_, init) => {
    const url = new URL(path_, 'https://made.up'), word = url.pathname.split('/').pop(), q = init && init.body ? JSON.parse(init.body) : Object.fromEntries(url.searchParams);
    await new Promise((ok) => setTimeout(ok, 30));
    if (!ANSWERS[word]) return new Response(JSON.stringify({ error: 'The drawing does not go this far.' }), { status: 404 });
    return new Response(JSON.stringify(ANSWERS[word](q)), { status: 200 });
  };
})();
