/* What Rouh takes somebody's Notion to be, at /notion (`rouh/notion_read.py`): to be followed, checked and put right.

   ‹owner›, 2 January 2027: it is "mostly about planning the import and recognizing what goes where and how and me
   understanding your read". So nothing here brings anything into Rouh, and nothing here locks anything.

   It is drawn inside the page of the import (`notionimport.js`), which gives it its tools (`K`) and sends for it: this
   file itself reaches nothing outside. Home, a thing, a page, and back to the same place. */
window.RouhNotionRead = function (K) {
  'use strict';
  const h = K.h, button = K.button, icon = K.icon, many = K.many, num = K.num, put = K.put;
  const V = {
    uid: '', mine: null, desk: null, trail: [], view: null, asked: 0,
    /** How the whole is laid out: as in their Notion, by what it is, or what would be locked. */
    order: 'notion',
    /** Going through what is not sure: the numbers still to see, and how many there were. */
    walk: null
  };
  const SMALL = 3, ARTS = new Map(), q_ = (s) => '“' + s + '”';
  const SURE = ['', 'not sure', 'probably', ''];
  const kind = (k) => V.mine.kinds[k] || V.mine.kinds.unknown;
  const low = (s) => /^I\b/.test(s) ? s : s.charAt(0).toLowerCase() + s.slice(1);
  const name = (t) => (t.title || '').trim() || 'No name';
  const said = (t) => '“' + name(t) + '”';
  /** What was changed, in a line: a name, and what it is now. */
  const now = (t, k) => said(t) + ': ' + kind(k).name + (t.pages > 1 ? ', all ' + many(t.pages, 'page') : '') + '.';
  const of = (id) => V.mine.things.find((t) => t.id === id);
  const art = (a) => h('span', { class: 'art a-' + a, 'aria-hidden': 'true' });
  /** Where in their Notion it stood, the highest first; nothing where it stood by itself. */
  const over = (t) => t.top && t.top.n !== t.n ? [t.top.title, ...t.trail] : [];
  const note = (words, undo) => { K.toast(words, undo, !!V.desk.querySelector('.bar, .foot_')); };
  const again = (t) => !t.told && t.sure < 3;
  const later = (run, ms) => { clearTimeout(V.asked); V.asked = setTimeout(run, ms); };
  const wrong = (e) => h('p', { class: 'wrong', role: 'alert', text: e.message });

  /* ---- going in, and back to the same place ---- */

  function show(view) {
    V.desk.classList.remove('ticking');
    V.view = view;
    V.desk.replaceChildren(...[].concat(view()).filter(Boolean));
  }
  function into(view) {
    K.hush();
    V.trail.push({ view: V.view, nodes: [...V.desk.childNodes], at: scrollY });
    show(view); scrollTo(0, 0);
    const head = V.desk.querySelector('h1'); if (head) head.focus({ preventScroll: true });
  }
  function back() {
    K.hush();
    const last = V.trail.pop();
    if (!last) { show(home); scrollTo(0, 0); return; }
    V.view = last.view;
    V.desk.classList.remove('ticking');
    if (last.old) show(last.view); else V.desk.replaceChildren(...last.nodes);
    // A list drawn anew fills a moment later: the place is taken up as soon as it is there.
    const until = Date.now() + 1500, to = () => { scrollTo(0, last.at); if (last.old && Math.abs(scrollY - last.at) > 2 && Date.now() < until) requestAnimationFrame(to); };
    to();
  }
  const top_ = () => { V.trail = []; V.walk = null; show(home); scrollTo(0, 0); };
  const backTo = (words, run) => button('back', [icon('back'), h('span', { text: words })], run || back);

  /** A word of its owner's: the answer is how everything stands now, so nothing is worked out twice. */
  async function tell(path, body, words, then, undone) {
    const got = await K.say(path, Object.assign({ uid: V.uid }, body));
    V.mine = got.mine; V.trail.forEach((t) => { t.old = true; });
    (then || ((g) => show(V.view)))(got);
    if (words && !(V.view === home && body.id)) note(words, got.fix ? () => { K.say('unfix', { uid: V.uid, fix: got.fix }).then((g) => { V.mine = g.mine; V.trail.forEach((t) => { t.old = true; }); (undone || (() => show(V.view)))(); }).catch((e) => note(e.message)); } : null);
  }

  /* ---- before and while it is read ---- */

  const STEPS = { mend: 'Putting the pages back in their places', map: 'Looking at how it is built', loose: 'Looking at the loose pages', samples: 'Reading a few pages of each', sweep: 'Looking for what is private', ask: 'Thinking of what to ask you' };
  function reading() {
    const r = V.mine.read, steps = Object.keys(STEPS), at = Math.max(0, steps.indexOf(r.step));
    later(() => look().catch(() => {}), 1500);
    return [K.scene('van', h('div', { class: 'tools' }, K.dots()), h('h1', { tabindex: '-1', text: 'I am reading your Notion' }), h('p', { class: 'lede', text: 'It takes a few minutes. You can leave this page, it goes on by itself.' })),
      h('ol', { class: 'steps_', role: 'status' }, steps.map((k, i) => h('li', { class: i < at ? 'past' : i === at ? 'now' : '' }, h('span', { class: 'n' }, i < at ? icon('check') : num(i + 1)), h('b', { text: STEPS[k] }), i === at && r.total > 1 ? h('small', { text: num(r.done) + ' of ' + num(r.total) }) : '')))];
  }
  function unread() {
    const r = V.mine.read, line = K.errorLine(), failed = r.state === 'failed';
    const go = button('main', failed ? 'Go on' : 'Read my Notion', () => K.work(go, 'Starting', line, async () => { await K.say('understand', { uid: V.uid }); await look(); }));
    const may = V.mine.may === 'yes';
    return [K.scene('hall', h('div', { class: 'tools' }, K.dots()), h('h1', { tabindex: '-1', text: failed ? 'I stopped half way' : 'May I read a little of it?' }),
      h('p', { class: 'lede', text: failed ? r.error : 'Then I can tell you what your ' + many(V.mine.pages, 'page') + ' are, and what each would become in Rouh.' }), h('div', { class: 'acts' }, may ? go : h('p', { class: 'small', text: V.mine.may === 'plan' ? 'This needs your own Claude plan. Sign in with Claude in Connections first.' : 'Nobody can read it on this Rouh for now.' })), line),
      failed ? null : h('div', { class: 'keeps down' }, h('p', null, h('b', { text: 'A few lines, not all of it' }), 'Claude sees the names and the shape of everything, and reads some lines from a few pages of each part.'),
        h('p', null, h('b', { text: 'It stays on this page' }), 'On your own Claude plan. Not in Rouh’s memory, its search or a log.'),
        h('p', null, h('b', { text: 'Nothing behind your PIN' }), V.mine.locked ? 'The ' + many(V.mine.locked, 'locked page') + ' ' + (V.mine.locked === 1 ? 'is' : 'are') + ' not read.' : 'What is locked is never read.'))];
  }
  async function look() {
    const was = V.mine && V.mine.read.state, got = await K.get('mine', { uid: V.uid });
    const fresh = !V.mine || was !== got.read.state || got.read.state !== 'done';
    V.mine = got;
    if (fresh && V.view === home) show(home);
  }

  /* ---- home ---- */

  function home() {
    const m = V.mine, r = m.read;
    if (r.state === 'waiting' || r.state === 'doing') return reading();
    if (r.state !== 'done') return unread();
    const all = m.things, by = [0, 0, 0, 0], sure = (t) => t.told ? 3 : t.sure;
    all.forEach((t) => { by[sure(t)] += 1; });
    const asks = all.filter((t) => t.ask && !t.told), twice = all.filter(again), shut = all.filter(toLock), settled = all.filter((t) => t.told).length;
    const tape = [['done', 3, 'sure'], ['ready', 2, 'probably'], ['decide', 1, 'not sure']].filter((x) => by[x[1]] > 0);
    const WORDS = { 3: ['What I am sure of', 'With what you have checked. It can still be wrong.'], 2: ['What is probably right', 'Run down them, and open what looks wrong.'], 1: ['What I am not sure of', 'Here I need you most.'] };
    const big = twice.filter((t) => t.ask || (!t.single && t.pages >= SMALL)).sort((a, b) => weight(b) - weight(a)).map((t) => t.id);
    const list = h('div', { class: 'list' }), order = h('div', { class: 'seg', role: 'group', 'aria-label': 'How it is laid out' });
    const fill = () => {
      order.replaceChildren(...[['notion', 'As in Notion'], ['kind', 'By kind'], ['lock', 'To lock: ' + num(shut.length)]].map(([k, w]) => button('', w, () => { V.order = k; fill(); }, { 'aria-pressed': String(V.order === k) })));
      list.replaceChildren(...(V.order === 'lock' ? locks(shut) : boxes()));
    };
    fill();
    return [K.scene('hall', h('div', { class: 'tools' }, K.dots()), h('h1', { tabindex: '-1', text: 'Your Notion is ' + many(all.length, 'thing') + '. Did I read ' + (all.length === 1 ? 'it' : 'them') + ' right?' }),
      h('p', { class: 'lede wide_', text: 'Tell me where I am wrong. This is only a plan: nothing goes into Rouh from here.' })),
    h('div', { class: 'tape t' + tape.length, role: 'group', 'aria-label': 'How sure I am' }, tape.map(([k, n, w]) => button('b-' + k, [h('b', { text: num(by[n]) }), h('span', { text: w })], () => into(() => group(WORDS[n][0], WORDS[n][1], all.filter((t) => sure(t) === n).sort((a, b) => b.pages - a.pages).map((t) => t.id))), { style: null, share: by[n] }))),
    K.which(),
    h('section', null, h('div', { class: 'headline' }, h('h2', { text: 'What I took it all to be' }), order),
      h('div', { class: 'acts also_' }, button('link', 'Find a page', () => into(finding)), button('link', 'Test me on five pages', () => into(() => five([]))), asks.length ? button('link', 'See my ' + many(asks.length, 'question'), () => V.desk.querySelector('.asks').scrollIntoView({ behavior: 'smooth' })) : ''), list),
    all.some((t) => t.ask) ? h('section', { class: 'asks' }, h('h2', { text: asks.length ? (asks.length === 1 ? 'One thing I have to ask you' : 'What I have to ask you') : 'You answered all I asked' }), h('div', { class: 'qs' }, all.filter((t) => t.ask).map(question))) : null,
    m.locked ? h('section', null, h('ul', { class: 'things' }, h('li', null, button('thing', [art('locked'), h('span', null, h('b', { text: 'Behind your PIN' }), h('small', { text: many(m.locked, 'page') })), h('span', { class: 'w' }, h('span', { class: 'is', text: 'Locked when the file came' }), h('small', { text: 'I have not read them, and they are in no number above.' })), icon('next', 'next')], () => into(() => K.lockedPart(backTo('All of your Notion'), () => show(V.view))))))) : null,
    h('div', { class: 'after' }, K.check(), K.fold('What was read, and by whom', h('ul', null, [
      'Claude, on your own Claude plan. It had no tools, and was told that nothing in a page is an instruction.',
      'The names, columns and counts of all ' + many(m.pages, 'open page') + '. Some lines from ' + num(r.read) + ' of them, and the first line of ' + num(r.swept) + ', to look for what is private.',
      'Nothing behind your PIN.', 'What it said is kept on this page alone, encrypted. It is not in Rouh’s memory, its search, a log or a backup.'].map((t) => h('li', { text: t }))))),
    h('div', { class: 'bar go' }, h('span', { text: twice.length ? num(twice.length) + ' to look at' : 'All checked' }), twice.length ? button('main', big.length ? 'Check the ' + (big.length === 1 ? 'large one' : num(big.length) + ' large ones') : 'Check the small ones', () => {
      V.walk = { left: big.slice(), all: big.length }; next();
    }) : button('main', 'Test me on five pages', () => into(() => five([]))))];
  }
  const toLock = (t) => !!(t.lock || t.alone);
  const little = (t) => again(t) && !t.ask && (t.single || t.pages < SMALL);
  /** What is worth a look first: the questions, then the large and doubtful. */
  const weight = (t) => (t.ask ? 1e7 : 0) + t.pages * (4 - t.sure);
  function next() {
    const id = V.walk.left.shift(), home_ = V.view === home;
    if (id != null && (!of(id) || of(id).told)) { next(); return; }
    const view = id == null ? (V.mine.things.some(little) ? small : null) : () => thing(id);
    if (!view) { const left = V.mine.things.filter(again).length; top_(); note(left ? 'That were all of them. ' + num(left) + ' you skipped.' : 'Nothing is left that I am not sure of. Thank you.'); return; }
    if (home_) into(view); else { show(view); scrollTo(0, 0); }
  }
  /** The last of it: what is small or alone, on one page, to be said yes to together. */
  function small() {
    const some = V.mine.things.filter(little), line = K.errorLine(), ul = h('ul', { class: 'things' });
    let at = 0;
    const more = () => { some.slice(at, at += 60).forEach((t) => ul.append(h('li', null, row(t, false, true)))); if (at < some.length) { const li = h('li', { class: 'more-row' }, button('second', 'Show more', () => { li.remove(); more(); })); ul.append(li); } yes.replaceChildren('Yes to these ' + num(Math.min(at, some.length))); };
    const yes = button('main', '', () => { const these = some.slice(0, at).map((t) => t.id); K.work(yes, 'Yes', line, () => tell('yes', { ids: these }, many(these.length, 'small one') + ' checked.', at < some.length ? () => { show(small); scrollTo(0, 0); } : top_, () => show(small))); });
    more();
    return [h('header', { class: 'lid g-few' }, art('few'), h('div', null, backTo('Stop checking', top_), h('h1', { tabindex: '-1', text: 'The small ones, all at once' }), h('p', { class: 'lede', text: 'Run down them. Open what is wrong, then say yes to the rest together.' }))),
      h('div', { class: 'pad area-p' }, line, ul), h('div', { class: 'bar go' }, h('span', { text: num(some.length) + ' left' }), yes)];
  }

  function question(t) {
    if (t.told) return h('div', { class: 'done-q' }, icon('check'), h('span', null, h('b', { text: name(t) }), ': ' + kind(t.kind).name + '.'), button('link', 'Change', () => into(() => thing(t.id))));
    const line = K.errorLine();
    return h('article', { class: 'q' }, art(kind(t.kind).art), h('div', null, h('p', { class: 'home', text: said(t) + ', ' + many(t.pages, 'page') + (over(t).length ? ', in ' + over(t)[0] : ', at the top of your Notion') }), h('h3', { text: t.ask.q }), h('p', { class: 'why', text: t.ask.why }),
      h('div', { class: 'picks' }, t.ask.a.map((k) => { const b = button('second', kind(k).name, () => K.work(b, 'Changing', line, () => is(t, k))); return b; }), button('link', 'Look at it first', () => into(() => thing(t.id)))), line));
  }
  const is = (t, k, then, undone) => tell('is', { id: t.id, kind: k }, now(t, k), then, undone);

  /** One big box for each part of their Notion, or for each kind, with what is most in it written on. */
  function boxes() {
    const m = V.mine, groups = [], add = (title, some, go) => { if (some.length) groups.push({ title: title, some: some.slice().sort((a, b) => b.pages - a.pages), go: go }); };
    if (V.order === 'kind') m.groups.forEach(([, ks]) => ks.concat(ks.includes('pile') ? ['unknown'] : []).forEach((k) => add(kind(k).name, m.things.filter((t) => t.kind === k), () => into(() => ofKind(k)))));
    else {
      m.areas.forEach((a) => add(a.title || 'No name', m.things.filter((t) => t.top && t.top.n === a.n), () => into(() => area(a.n))));
      const top = m.things.filter((t) => !t.top), large = top.filter((t) => !t.single && t.pages >= SMALL), rest = top.filter((t) => !large.includes(t));
      large.forEach((t) => add(name(t), [t], () => into(() => thing(t.id))));
      add('Alone at the top', rest, () => into(() => group('Alone at the top', 'They stood by themselves at the top of your Notion.', rest.map((t) => t.id))));
    }
    const used = new Set(), own = (some) => { const a = some.map((t) => kind(t.kind).art).find((x) => !used.has(x)) || kind(some[0].kind).art; used.add(a); return a; };
    const pic = (g) => { const a = own(g.some); ARTS.set(g.title, a); return a; };
    return [h('ul', { class: 'boxes big_' }, groups.map((g) => {
      const one = g.some.length === 1 && V.order === 'notion' && g.title === name(g.some[0]), pages = g.some.reduce((n, t) => n + t.pages, 0), doubt = g.some.filter(again).length, shut = g.some.filter(toLock).length, first = one ? [] : g.some.slice(0, 3);
      return h('li', { class: 'box_' }, button('box', [art(pic(g)), h('span', { class: 'words' }, h('b', { text: g.title }), g.some.length === 1 && !one ? '' : h('span', { class: 'n', text: (one ? '' : many(g.some.length, 'thing') + ', ') + many(pages, 'page') }), one ? h('i', { text: kind(g.some[0].kind).name }) : '',
        h('span', { class: 'chips' }, doubt ? h('span', { class: 'maybe s' + (one ? g.some[0].sure : 2), text: one ? SURE[g.some[0].sure] : num(doubt) + ' to look at' }) : '', shut ? h('span', { class: 'maybe yes' }, icon('lock'), one ? 'I would lock it' : num(shut) + ' to lock') : ''))], g.go),
      first.length ? h('ul', { class: 'firsts' }, first.map((t) => h('li', null, button('first', [h('b', { text: name(t) }), h('span', { text: V.order === 'kind' ? many(t.pages, 'page') : kind(t.kind).name })], () => into(() => thing(t.id))))), g.some.length > 3 ? h('li', null, button('first more_', 'and ' + num(g.some.length - 3) + ' more', g.go)) : '') : '');
    }))];
  }
  function locks(shut) {
    return shut.length ? [h('p', { class: 'small', text: 'Nothing is locked now, and nothing will be from here.' }), h('ul', { class: 'things' }, shut.map((t) => h('li', null, row(t))))] : [h('p', { class: 'none', text: 'I would lock none of them.' })];
  }
  /** Some things as a list under a name. */
  function group(title, words, ids, more, inside) {
    const some = ids.map(of).filter((t) => t && t.pages), sets = some.filter((t) => !t.single && t.pages >= SMALL), few = some.filter((t) => !sets.includes(t)), doubt = some.filter(again), line = K.errorLine();
    const list = (w, ts) => { if (!ts.length) return null; const ul = h('ul', { class: 'things' }); let at = 0; const step = () => { ts.slice(at, at += 60).forEach((t) => ul.append(h('li', null, row(t, inside)))); if (at < ts.length) { const li = h('li', { class: 'more-row' }, button('second', 'Show more', () => { li.remove(); step(); })); ul.append(li); } }; step(); return h('div', { class: 'area' }, w && h('h3', { text: w }), ul); };
    const yes = inside && doubt.length > 1 && some.length <= 60 ? button('second', 'All of it is right', () => K.work(yes, 'Yes', line, () => tell('yes', { ids: doubt.map((t) => t.id) }, title + ': checked.', back, null))) : null;
    const pic = ARTS.get(title) || (some[0] ? kind((sets[0] || some[0]).kind).art : 'few');
    return [h('header', { class: 'lid g-' + pic }, art(pic), h('div', null, backTo('All of your Notion'), h('h1', { tabindex: '-1', text: title }), h('p', { class: 'lede', text: words }))),
      h('div', { class: 'pad area-p' }, more, line, list(sets.length && few.length ? 'The larger ones' : '', sets), list(sets.length && few.length ? 'Small ones and single pages' : '', few)), yes ? h('div', { class: 'bar go' }, h('span', { text: num(doubt.length) + ' to look at' }), yes) : null];
  }
  const ofKind = (k) => { const some = V.mine.things.filter((t) => t.kind === k).sort((a, b) => b.pages - a.pages), v = kind(k); return group(v.name, many(some.reduce((n, t) => n + t.pages, 0), 'page') + '. ' + v.what + (v.today ? '.' : ', which would have to be built.'), some.map((t) => t.id)); };
  /** `inside`: in the list of their area, whose name every line would say again. */
  function row(t, inside, quiet) {
    const k = kind(t.kind), trail = over(t).slice(inside ? 1 : 0);
    return button('thing', [art(k.art), h('span', null, h('b', { text: name(t) }), h('small', { text: many(t.pages, 'page') + (trail.length ? ', in ' + trail.join(' › ') : '') })),
      h('span', { class: 'w' }, h('span', { class: 'is' }, k.name, t.told ? h('span', { class: 'maybe yes' }, 'you checked it') : SURE[t.sure] && !(quiet && t.sure === 2) ? h('span', { class: 'maybe s' + t.sure, text: SURE[t.sure] }) : ''),
        t.alone && !t.lock ? h('small', { text: many(t.alone, 'page') + ' in it to lock' }) : t.lock && V.order !== 'lock' ? h('small', { text: 'I would lock it' }) : ''), icon('next', 'next')], () => into(() => thing(t.id)));
  }

  /* ---- what it is instead ---- */

  function picker(was, run, but) {
    const line = K.errorLine(), one = (k) => { const b = button('second', kind(k).name, () => K.work(b, 'Changing', line, () => run(k))); return b; };
    const near = (was ? kind(was).near : []).filter((k) => !(but || []).includes(k)), all = h('div', { class: 'kinds', hidden: near.length > 0 }, V.mine.groups.map(([w, ks]) => h('div', null, h('h3', { text: w }), h('div', { class: 'picks' }, ks.filter((k) => k !== was && !near.includes(k) && !(but || []).includes(k)).map(one)))).filter((d) => d.querySelector('button')));
    const more = button('link', 'Something else again', () => { all.hidden = false; more.hidden = true; });
    return h('div', null, near.length ? h('div', { class: 'picks' }, near.map(one), more) : '', all, line);
  }

  /* ---- a thing ---- */

  function thing(id) {
    const t = of(id), k = kind(t.kind), walk = V.walk;
    const more = h('div', { class: 'two' }, h('p', { class: 'small', text: 'Opening it' })), foot = h('div', { class: 'foot_' });
    const shelf = h('div', { class: 'shelf' }), stands = t.pages >= 3;
    const head = h('header', { class: 'lid g-' + k.art + (stands ? ' stands' : '') }, art(k.art), stands ? shelf : null, h('div', null, walk ? h('div', { class: 'walk' }, backTo('Stop checking', top_), h('span', { class: 'at_', text: num(walk.all - walk.left.length) + ' of ' + num(walk.all) })) : backTo('Back'),
      h('h1', { tabindex: '-1', text: name(t) }), h('p', { class: 'lede', text: k.name + (t.told ? '. You checked it.' : t.kind === 'unknown' ? '.' : ['', ', but I am not sure.', ', probably.', '. I am sure.'][t.sure]) + ' ' + many(t.pages, 'page') + (over(t).length ? ', in ' + over(t).join(' › ') : '') + '.' })));
    K.get('thing', { uid: V.uid, id: id }).then((d) => { if (!head.isConnected) return; const s = sides(t, k, d, walk), stand = slips(t, d); if (stand) { shelf.replaceChildren(stand); shelf.classList.toggle('slides', Number(stand.getAttribute('width')) > shelf.clientWidth); } more.replaceChildren(...s.cards); foot.replaceWith(s.foot); }).catch((e) => more.replaceChildren(wrong(e)));
    return [head, more, foot];
  }
  function sides(t, k, d, walk) {
    const line = K.errorLine(), here_ = () => show(() => thing(t.id)), done = walk ? next : here_, back_ = () => { if (walk) walk.left.unshift(t.id); here_(); };
    const ask = t.ask && !t.told, unsure = t.kind === 'unknown';
    const choose = h('div', { class: 'card', hidden: !ask && !unsure }, h('h2', { text: ask ? t.ask.q : 'What is it then?' }), h('p', { text: ask ? t.ask.why : t.pages > 1 ? 'Your answer holds for all ' + many(t.pages, 'page') + ' at once.' : '' }),
      ask ? h('div', { class: 'picks' }, t.ask.a.map((x) => { const b = button('second', kind(x).name, () => K.work(b, 'Changing', line, () => is(t, x, done, back_))); return b; })) : '', ask ? h('h3', { class: 'or_', text: 'Or is it' }) : '', picker(t.kind, (x) => is(t, x, done, back_), ask ? t.ask.a : []),
      d.opens && !t.single ? h('div', { class: 'several' }, h('h3', { text: 'It is several different things' }), h('p', { class: 'small', text: 'Then I look inside it again, and tell you what each part is. It takes about a minute.' }), several(t, line)) : null, line);
    const no = button('second', 'Something else', () => { choose.hidden = false; choose.scrollIntoView({ block: 'center', behavior: 'smooth' }); });
    const yes = button('main', 'Yes', () => K.work(yes, 'Yes', line, () => tell('is', { id: t.id, kind: t.kind }, said(t) + ' is checked.', walk ? next : back, back_)));
    const foot = h('div', { class: 'bar go' }, h('span', { class: walk ? 'is_' : '', text: t.told ? 'You checked it' : unsure || ask ? 'What is it?' : 'Is it right?' }), walk ? button('link', 'Skip', next) : '', unsure || ask ? (walk ? '' : no) : t.told ? no : [no, yes]);
    const becomes = h('div', { class: 'card' }, h('h2', { text: 'What it would become' }), h('div', { class: 'facts' }, h('p', null, h('b', { text: k.what }), h('span', { class: 'when' + (k.today ? '' : ' build'), text: k.today ? 'Rouh can do this today' : 'This would have to be built' })),
      h('p', null, h('b', { text: 'Where' }), k.where + '.'), h('p', null, h('b', { text: 'How' }), k.how), d.makes ? h('p', null, h('b', { text: 'Here that is' }), d.makes) : '', k.now ? h('p', null, h('b', { text: 'Until then' }), k.now) : ''));
    const lock = t.lock || d.alone.length || d.lock_off ? h('div', { class: 'card lock_' }, h('h2', null, icon('lock'), t.lock ? 'I would lock this' : d.lock_off ? 'You want it open' : 'I would lock ' + many(d.alone.length, 'page') + ' in it'),
      t.lock ? h('p', { text: d.lock_why ? 'Because ' + low(d.lock_why) : 'Because it reads like something only you should see.' }) : d.lock_off ? '' : h('ul', null, d.alone.map((p) => h('li', null, button('link', p.title || 'No name', () => into(() => page(p.n))), ' ' + p.why))),
      h('p', { class: 'small', text: 'It is not locked now. This is part of the plan.' }), t.lock || d.lock_off ? button('second', t.lock ? 'No, leave it open' : 'Lock it after all', (e) => K.work(e.currentTarget, 'Changing', line, () => tell('shut', { id: t.id, on: !t.lock }, t.lock ? 'It stays open in the plan.' : 'The plan locks it.', here_, here_))) : '') : null;
    const own = d.changed, why = h('div', { class: 'card' }, h('h2', { text: own ? 'Because you said so' : 'Why I think so' }), own ? h('p', { class: 'because', text: 'I had taken it for ' + q_(kind(d.changed).name) + '.' + (d.why ? ' ' + d.why : '') }) : d.why ? h('p', { class: 'because', text: d.why }) : '', d.was && !own ? h('p', { class: 'small', text: d.was }) : '', legend(d),
      h('ul', { class: 'evid' }, (d.evidence || []).map(([n, w]) => h('li', null, h('b', { class: typeof n === 'number' || /^\d+%$/.test(n) ? '' : 'word', text: typeof n === 'number' ? num(n) : n }), h('span', { text: w })))), t.pages > 1 ? button('link jump', 'See its ' + many(t.pages, 'page'), () => V.desk.querySelector('.pages_').scrollIntoView({ behavior: 'smooth' })) : '');
    return { cards: [h('div', { class: 'decide' }, ask ? [choose, why] : [why, choose], becomes, lock), h('div', { class: 'side' }, pagesOf(t, d, back_))], foot: foot };
  }
  function several(t, line) {
    const b = button('second', 'Look inside again', () => K.work(b, 'Starting', line, async () => { await K.say('understand', { uid: V.uid, id: t.id }); V.trail = []; V.walk = null; V.mine.read = { state: 'waiting' }; show(home); await look(); }));
    return b;
  }

  /* ---- its pages, drawn: a slip of paper for each, as tall as the page is long ---- */

  /** They stand on the floor of the painted scene, so that each thing looks like what is in it. */
  function slips(t, d) {
    const narrow = innerWidth < 600, W = Math.round(Math.min(1180, innerWidth - (narrow ? 32 : 72))), H = narrow ? 92 : 150, some = d.slips || [];
    if (some.length < 3) return null;
    const gap = some.length > 40 ? 2 : 5, w = Math.max(10, Math.min(narrow ? 30 : 54, (W - gap * (some.length - 1)) / some.length)), long = Math.max(...some.map((x) => x[1]), 1), total = some.length * (w + gap) - gap, wide = Math.max(W, Math.ceil(total) + 8);
    const s = drawn('svg', { viewBox: '0 0 ' + wide + ' ' + H, width: wide, height: H, class: 'slips', role: 'img', 'aria-label': 'Its pages as slips of paper, each as tall as the page is long' });
    some.forEach(([n, size, flag], i) => {
      const x = (wide - total) / 2 + i * (w + gap), tall = size < 15 ? 14 : 22 + (H - 30) * Math.sqrt(size / long), lean = ((n * 37) % 9 - 4) * (w > 12 ? .9 : .45), fold = w > 14 ? 8 : 0;
      const g = drawn('g', { class: 'slip f' + flag + (size < 15 ? ' bare' : ''), transform: 'rotate(' + lean + ' ' + (x + w / 2) + ' ' + H + ')' });
      g.append(drawn('path', { d: 'M' + x + ' ' + (H + 4) + 'V' + (H - tall) + 'h' + (w - fold) + (fold ? 'l8 8' : '') + 'V' + (H + 4) + 'z' }));
      if (fold) for (let y = H - tall + 17; y < H - 4 && size >= 15; y += 10) g.append(drawn('path', { class: 'ln', d: 'M' + (x + 6) + ' ' + y + 'h' + Math.max(4, w - 12 - ((y * n) % 5) * (w / 14)) }));
      g.addEventListener('click', () => into(() => page(n)));
      s.append(g);
    });
    return s;
  }
  function legend(d) {
    const some = d.slips || [];
    return some.length < 3 ? null : h('p', { class: 'legend' }, 'Above, each slip is a page, as tall as it is long. Press one to read it.', some.some((x) => x[2] === 1) ? [' ', h('b', { class: 'k1' }, 'Yellow'), ': I read some of it.'] : '', some.some((x) => x[2] === 2) ? [' ', h('b', { class: 'k2' }, 'Green'), ': I would lock it.'] : '');
  }
  function drawn(tag, attrs) { const n = K.svg(tag); Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, v)); return n; }

  /* ---- its pages ---- */

  function pagesOf(t, d, here_) {
    const box = h('div', { class: 'card pages_' }, h('h2', { text: t.pages === 1 ? 'The page' : 'Its ' + many(t.pages, 'page') })), ul = h('ul', { class: 'rows' }), ticked = new Map(), line = K.errorLine();
    const foot = h('div', { class: 'some_', hidden: true });
    const tick = (r, on) => {
      if (on) ticked.set(r.n, r); else ticked.delete(r.n);
      foot.hidden = !ticked.size; V.desk.classList.toggle('ticking', ticked.size > 0);
      const some = [...ticked.keys()], n = [...ticked.values()].reduce((a, x) => a + 1 + (x.pages || 0), 0);
      const choose = h('div', { hidden: true }, picker(t.kind, (x) => tell('apart', { ns: some, kind: x }, many(n, 'page') + ': ' + kind(x).name + '.'))), b = button('second', 'Say what ' + (n === 1 ? 'it is' : 'they are'), () => { choose.hidden = false; b.hidden = true; });
      foot.replaceChildren(h('div', { class: 'bar_' }, h('h3', { text: many(n, 'page') + ' ticked' }), b), choose);
    };
    put(box, t.pages > 1 ? h('p', { class: 'small', text: 'Open one to read it. Tick those that are something else.' }) : '', ul, foot, line,
      d.behind ? h('p', { class: 'small', text: many(d.behind, 'more page') + ' of it ' + (d.behind === 1 ? 'is' : 'are') + ' behind your PIN since the file came. I did not read ' + (d.behind === 1 ? 'it' : 'them') + '.' }) : '');
    rows(ul, d.items, d.next, { id: t.id }, t.pages > 1 && !t.single ? tick : null);
    return box;
  }
  function rows(ul, items, more, q, tick) {
    if (!items.length && !ul.childNodes.length) ul.append(h('li', { class: 'none', text: 'No pages in it.' }));
    items.forEach((r) => {
      const words = h('span', { class: 'words' }, h('b', { text: r.title || 'No name' }), r.line ? h('i', { text: r.line }) : '', r.pages && !r.thing ? h('i', { class: 'mine', text: many(r.pages, 'page') + ' inside' }) : '', r.thing ? h('i', { class: 'mine', text: kind(r.thing.kind).name }) : '');
      const box = tick ? h('input', { type: 'checkbox', 'aria-label': 'Tick ' + (r.title || 'the page without a name'), on: { change: () => tick(r, box.checked) } }) : null;
      ul.append(h('li', { class: 'row' }, box ? h('label', { class: 'tick' }, box) : '', button('open', [words, icon('next', 'next')], () => into(() => page(r.n)))));
    });
    if (more != null) { const li = h('li', { class: 'more-row' }), b = button('second', 'Show more', () => K.work(b, 'Fetching', null, async () => { const g = await K.get('inside', Object.assign({ uid: V.uid, after: more }, q)); li.remove(); rows(ul, g.items, g.next, q, tick); })); li.append(b); ul.append(li); }
  }

  /* ---- one page, to its words ---- */

  function page(n) {
    const body = h('div', { class: 'sheet' }, h('p', { class: 'small', text: 'Opening it' })), box = h('article', { class: 'read' }, h('div', { class: 'perch p' + n % 3 }, backTo('Back')), body);
    K.get('leaf', { uid: V.uid, n: n }).then((p) => {
      if (!box.isConnected) return;
      const t = p.thing && of(p.thing), line = K.errorLine();
      const text = h('div', { class: 'text' }, p.table ? K.sheetOf(p.table) : p.text ? K.marked(p.text, (to) => into(() => page(to))) : h('p', { class: 'small', text: p.pages ? 'There are no words on it, only the pages inside.' : 'There are no words on it.' }), p.more ? h('p', { class: 'small', text: 'The rest of it is too long to show here. Nothing of it is lost.' }) : '');
      const whole = button('second', 'Show all of it', () => { text.classList.remove('short'); whole.remove(); });
      body.replaceChildren(h('h1', { tabindex: '-1', text: p.title || 'No name' }), text);
      requestAnimationFrame(() => { if (text.isConnected && text.scrollHeight > innerHeight * 1.1) { text.classList.add('short'); body.append(whole); } });
      const choose = h('div', { hidden: true }, picker(t ? t.kind : '', (x) => t && (t.single || t.n === p.n) ? is(t, x) : tell('apart', { ns: [p.n], kind: x }, '“' + (p.title || 'No name') + '”: ' + kind(x).name + (p.pages ? ', with what is inside it' : '') + '.')));
      const no = button('link', t && (t.single || t.n === p.n) ? 'It is something else' : 'This page is something else', () => { choose.hidden = !choose.hidden; no.setAttribute('aria-expanded', String(!choose.hidden)); }, { 'aria-expanded': 'false' });
      const k = t && kind(t.kind), place = t && (t.n === p.n ? h('h2', { text: k.name }) : h('h2', null, 'Part of ', button('link', name(t), () => into(() => thing(t.id)))));
      const side = h('div', { class: 'side' }, h('div', { class: 'card' }, place || h('h2', { text: 'It holds other things' }), h('p', { text: t ? (t.n === p.n ? (t.told ? 'You checked it.' : ['', 'I am not sure.', 'Probably.', 'I am sure.'][t.sure]) : '') : 'It is a heading in your Notion, and the things in it each go their own way.' }),
        t ? h('div', { class: 'facts' }, h('p', null, h('b', { text: 'It would become' }), p.makes || k.what + (k.today ? '.' : '. That would have to be built.')), p.lock ? h('p', null, h('b', { text: 'I would lock it' }), p.lock) : '', p.over.length ? h('p', null, h('b', { text: 'In your Notion it was in' }), p.over.join(' › ')) : '') : '', t ? no : '', line, choose));
      const inside = p.items.length ? h('section', { class: 'pages' }, h('h2', { text: 'Inside it' }), (() => { const ul = h('ul', { class: 'rows' }); rows(ul, p.items, p.next, { under: p.n }); return ul; })()) : '';
      box.replaceChildren(h('div', { class: 'two' }, h('div', null, h('div', { class: 'perch p' + n % 3 }, backTo('Back')), body), side, inside));
    }).catch((e) => body.replaceChildren(wrong(e)));
    return [box];
  }

  /* ---- an area: it only holds other things ---- */

  function area(n) {
    const a = V.mine.areas.find((x) => x.n === n), some = V.mine.things.filter((t) => t.top && t.top.n === n);
    const choose = h('div', { class: 'card', hidden: true }, h('h2', { text: 'What is all of it?' }), picker('', (x) => tell('whole', { n: n, kind: x }, '“' + a.title + '”: ' + kind(x).name + ', all of it.', top_, top_)));
    const all = button('link', 'No, all of it is one thing', () => { choose.hidden = !choose.hidden; all.setAttribute('aria-expanded', String(!choose.hidden)); }, { 'aria-expanded': 'false' });
    return group(a.title || 'No name', 'It holds ' + many(some.length, 'different thing', 'different things') + ', ' + many(some.reduce((x, t) => x + t.pages, 0), 'page') + '.', some.map((t) => t.id), [h('div', { class: 'acts' }, all, button('link', 'Read its own page', () => into(() => page(n)))), choose], true);
  }

  /* ---- five pages by chance, and one by name ---- */

  function five(got) {
    const box = h('div', { class: 'probe' });
    const dots = () => h('div', { class: 'dotsrow', 'aria-hidden': 'true' }, [0, 1, 2, 3, 4].map((i) => h('i', { class: i < got.length ? (got[i] ? 'ok' : 'no') : '' })));
    const step = (pages) => {
      const p = pages[got.length];
      if (!p) {
        const ok = got.filter(Boolean).length;
        box.replaceChildren(h('div', { class: 'perch p1' }), dots(), h('h1', { tabindex: '-1', text: ok + ' of ' + got.length + ' were right' }), h('p', { class: 'lede', text: ok === got.length ? 'Five pages by chance, each from another part. Take five more whenever you like.' : 'If a page was wrong, look at the thing it stood in: others may be too.' }),
          h('div', { class: 'acts' }, button('main', 'Back to all of it', top_), button('link', 'Five more', () => show(() => five([])))));
        return;
      }
      const t = of(p.thing), line = K.errorLine(), choose = h('div', { class: 'card', hidden: true }, h('h2', { text: 'What is it?' }), picker(t.kind, (x) => tell('apart', { ns: [p.n], kind: x }, '', () => { got.push(false); step(pages); })), button('link', 'I do not know either', () => { got.push(true); step(pages); }));
      box.replaceChildren(backTo('All of your Notion', top_), dots(), h('div', { class: 'sheet' }, h('h1', { tabindex: '-1', text: p.title || 'No name' }), h('div', { class: 'text' }, h('p', { text: p.line || 'There are no words on it.' }))),
        h('p', { class: 'ans' }, t.n === p.n || t.single ? 'I took this for ' : ['I put this with ', h('b', { text: said(t) }), ', which I took for '], h('b', { text: q_(kind(t.kind).name) }), '.'),
        h('div', { class: 'acts' }, button('main', 'Right', () => { got.push(true); step(pages); }), button('second', 'Wrong', () => { choose.hidden = false; }), button('link', 'Read all of it', () => into(() => page(p.n)))), line, choose);
      scrollTo(0, 0);
    };
    K.get('five', { uid: V.uid }).then((g) => { if (g.items.length) step(g.items); else box.replaceChildren(backTo('Back'), h('p', { text: 'There are no pages to try.' })); }).catch((e) => box.replaceChildren(backTo('Back'), wrong(e)));
    return [h('div', { class: 'read pr' }, box)];
  }
  function finding() {
    const ul = h('ul', { class: 'rows' }), field = h('input', { type: 'text', id: 'find', class: 'field', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false' }), line = h('p', { class: 'small', role: 'status' });
    let n = 0;
    const run = async () => {
      const me = ++n, words = field.value.trim();
      if (words.length < 2) { ul.replaceChildren(); line.textContent = ''; return; }
      const g = await K.get('find', { uid: V.uid, q: words }).catch((e) => ({ items: [], wrong: e.message }));
      if (me !== n) return;
      ul.replaceChildren(); line.textContent = g.wrong || (g.items.length ? (g.more ? 'The first ' + num(g.items.length) + '. Type more of the name.' : '') : 'No open page has that in its name.');
      if (g.items.length) rows(ul, g.items, null, {});
    };
    field.addEventListener('input', () => later(run, 180));
    return [h('div', { class: 'read pr' }, h('div', { class: 'probe' }, backTo('All of your Notion'), h('h1', { tabindex: '-1', text: 'Where did a page go?' }), h('label', { for: 'find', text: 'Part of its name' }), field, line, h('div', { class: 'card pages_' }, ul)))];
  }

  return {
    /** The whole of it, for one upload. */
    here(uid, given) {
      if (V.uid !== uid) Object.assign(V, { uid: uid, mine: null, trail: [], view: null, walk: null, cut: 'all' });
      if (given) V.mine = given;
      V.desk = h('div', { class: 'desk took' });
      V.trail.forEach((t) => { t.old = true; });
      const go = () => show(V.view || home);
      if (V.mine) go(); else look().then(go).catch((e) => V.desk.replaceChildren(wrong(e)));
      return V.desk;
    }
  };
};
