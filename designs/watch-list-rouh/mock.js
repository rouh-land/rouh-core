/* Step 202-10 (from 202-06's): also the other person's own Rouh, with a list Alex's Rouh shares into it (`/api/watch/away/<id>`).
   Step 202-06 (from 202-05's). The prototype's stand-in for Rouh's watch list API (steps 202-03 and 202-04): the same answers the real
   routes give, kept in memory over sample titles, so the real page script runs offline. */
(function () {
  'use strict';
  var AS = window.PROTO_AS || 'petar';
  var NOW = Date.now() / 1000, DAY = 86400;
  var PEOPLE = {
    petar: { name: 'Alex', email: 'alex@example.com' },
    maria: { name: 'Мира Петкова-Иванова', email: 'mira@example.com' },
    ivan: { name: 'Ivo', email: 'ivo@example.com' },
    elena: { name: 'Lena', email: 'lena@example.com' },
    georgi: { name: 'Gogo', email: 'gogo@example.com' },
    nina: { name: '', email: 'nia.k@example.com' }
  };
  // A drawn stand-in logo: a rounded square in the service's colour with its first letter (data, no request).
  function logo(letter, bg) {
    return 'data:image/svg+xml;utf8,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" rx="9" fill="' + bg + '"/><text x="20" y="27" font-family="Arial" font-size="20" font-weight="700" text-anchor="middle" fill="#fff">' + letter + '</text></svg>');
  }
  var SERVICES = {
    flix: ['Streamflix', logo('S', '#b3261e')], apple: ['Apple TV Store', logo('A', '#3c3c41')],
    shop: ['Video Shop', logo('V', '#1f5fa8')], free: ['Free Cinema', logo('F', '#2e7d4f')],
    max: ['Max Plus', logo('M', '#4b2ba8')], tiny: ['Tiny Local TV', '']
  };
  function offer(svc, kind, price, quality, bg) {
    var said = { stream: 'Stream', rent: 'Rent', buy: 'Buy', free: 'Free', ads: 'Free with ads' }[kind];
    return { service: SERVICES[svc][0], logo_src: SERVICES[svc][1], kind: kind, kind_said: said, price: price || '',
             quality: quality || 'HD', url: 'https://example.test/' + svc, bg_audio: bg === 'audio', bg_subs: !!bg };
  }
  // Where each title streams, as Rouh keeps it from JustWatch: [US offers, Bulgaria offers], or 'none' (not asked yet).
  var WHERE = {
    9: [[offer('apple', 'rent', '$3.99', '4K'), offer('shop', 'rent', '$3.99'), offer('apple', 'buy', '$9.99', '4K'), offer('shop', 'buy', '$12.99')],
        [offer('flix', 'stream', '', 'HD', 'subs'), offer('max', 'stream', '', 'HD', 'audio'), offer('apple', 'rent', '€2.99', '4K', 'subs'), offer('tiny', 'free', '', 'SD')]],
    1: [[offer('flix', 'stream', '', '4K')], [offer('flix', 'stream', '', '4K', 'subs')]],
    2: [[offer('apple', 'buy', '$19.99'), offer('free', 'ads', '', 'SD')], []],
    3: [[offer('max', 'stream', '', '4K'), offer('apple', 'rent', '$5.99'), offer('apple', 'buy', '$14.99')], [offer('max', 'stream', '', 'HD', 'subs')]],
    6: [[offer('flix', 'stream')], [offer('flix', 'stream', '', 'HD', 'audio')]]
  };
  // The owner's real shape (28 November 2026, JustWatch): rent or buy in the US, two streams in Bulgaria.
  var WHERE_SMALL = {
    2: [[offer('shop', 'rent', '$3.99', '4K'), offer('apple', 'rent', '$3.99', '4K'), offer('shop', 'buy', '$4.99', '4K'), offer('apple', 'buy', '$4.99', '4K')],
        [offer('flix', 'stream', '', '4K'), offer('max', 'stream', '', 'HD', 'subs'), offer('apple', 'rent', '€2.99', '4K', 'subs'), offer('apple', 'buy', '€8.99', '4K', 'subs')]]
  };
  function whereOf(t) { return (window.PROTO_SET === 'small' ? WHERE_SMALL : WHERE)[t.number]; }
  function where(t) {
    var w = whereOf(t);
    if (!w) { return []; }
    return [{ country: 'US', said: 'In the US', offers: w[0], link: 'https://example.test/us' },
            { country: 'BG', said: 'In Bulgaria', offers: w[1], link: 'https://example.test/bg' }];
  }
  // A drawn stand-in poster: two colours and the title, so the prototype shows the page with pictures.
  function art(title, a, b) {
    var svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 300"><rect width="200" height="300" fill="' + a + '"/>' +
      (title.split('').reduce(function (a, ch) { return a + ch.charCodeAt(0); }, 0) % 3 === 0 ? '<circle cx="150" cy="80" r="70" fill="' + b + '" opacity=".75"/>'
        : title.split('').reduce(function (a, ch) { return a + ch.charCodeAt(0); }, 0) % 3 === 1 ? '<path d="M0 190 L70 90 L120 150 L160 110 L200 170 L200 200 L0 200Z" fill="' + b + '" opacity=".8"/>'
          : '<rect x="30" y="40" width="140" height="140" fill="none" stroke="' + b + '" stroke-width="14"/>') + '<rect y="200" width="200" height="100" fill="#000" opacity=".35"/>' +
      '<text x="14" y="262" font-family="Georgia,serif" font-size="22" fill="#fff">' + title.replace(/&/g, '&amp;') + '</text></svg>';
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  }
  var FULL = {
    lists: [
      { id: 1, name: 'Alex and Mira', people: [{ key: 'maria', joined: true, role: 'edit', mailed: true, token: 't1' }] },
      { id: 2, name: 'Film club', people: [
        { key: 'ivan', joined: true, role: 'edit', mailed: true, token: 't2' },
        { key: 'elena', joined: true, role: 'edit', mailed: true, token: 't3' },
        { key: 'georgi', joined: true, role: 'view', mailed: true, token: 't4' },
        { key: 'nina', joined: false, role: 'edit', mailed: false, mail_error: 'Mail is not set up on this Rouh.', token: 't5' }] },
      { id: 3, name: 'С децата (with the kids)', people: [] }
    ],
    items: [
      { number: 1, title: 'The Sunken Cities', kind: 'documentary', years: '2022-2024', where: 'Netflix', status: 'to_watch',
        seasons: [{ n: 1, name: '', episodes: 8, year: 2022 }, { n: 2, name: 'The Americas', episodes: 6, year: 2024 }],
        seen: {}, runtime: 45, list: 0, by: 'petar', rank: 1, added_at: NOW - 1 * DAY, genres: ['Documentary', 'History'],
        overview: 'A journalist travels the world looking for traces of a lost civilisation.', marks: {},
        tags: ['history', 'cosy'], poster: art('The Sunken Cities', '#1f3b4d', '#c58b3a') },
      { number: 9, title: 'The Long Orbit', imdb_id: 'tt9000002', kind: 'film', years: '2019', where: 'Netflix', status: 'to_watch', runtime: 116, list: 0,
        by: 'petar', rank: 0, added_at: NOW - 400 * DAY, genres: ['Science fiction'], watched: true, imdb_id: 'tt9000002', rating: 7.4, cast: 'Ines Varga, Tomas Reel',
        overview: 'A crew of five sets out for a moon that answers back. When the ship turns for home, the course it plots leads somewhere else, and the youngest of them has to decide whether to trust the machine that raised her. Shot on the salt flats in long, quiet takes.',
        tags: ['sci-fi', 'rewatch-worthy', 'cosy'], marks: { petar: { rating: 9 } }, poster: art('The Long Orbit', '#2a2f45', '#8fb3d9') },
      { number: 10, title: 'A Bear in Town', kind: 'film', years: '2017', where: 'HBO Max', status: 'to_watch', runtime: 103, list: 3,
        by: 'petar', rank: 1, added_at: NOW - 4 * DAY, genres: ['Family', 'Comedy', 'Animation'], tags: ['cosy', 'with the kids', 'feel-good', 'family', 'comedy',
        'british', 'rainy day', 'christmas', 'short', 'bears', 'favourites', 'second watch'], marks: {} },
      { number: 2, title: 'Harbour Lights', imdb_id: 'tt9000001', kind: 'show', years: '2022-', where: 'Apple TV+', status: 'watching',
        seasons: [{ n: 1, name: '', episodes: 9, year: 2022 }, { n: 2, name: '', episodes: 10, year: 2025 }],
        seen: { '1': 9, '2': 3 }, runtime: 55, list: 1, by: 'maria', rank: 1, added_at: NOW - 20 * DAY, genres: ['Drama', 'Mystery'],
        overview: 'A harbour town keeps its secrets until the lighthouse goes dark.',
        marks: { maria: { seen_before: false } }, poster: art('Harbour Lights', '#123a3a', '#e0b44c') },
      { number: 3, title: 'Desert Crown: Part Two', kind: 'film', years: '2024', where: 'HBO Max', status: 'to_watch', runtime: 166,
        list: 1, by: 'petar', rank: 2, added_at: NOW - 6 * DAY, recommended_by: 'Ivo', genres: ['Science fiction'],
        marks: { maria: { seen_before: true } }, poster: art('Desert Crown II', '#5a3418', '#e8a85a') },
      { number: 4, title: 'Горска сянка', kind: 'film', years: '2024', where: '', status: 'to_watch', runtime: 98, list: 1, by: 'maria',
        rank: 3, added_at: NOW - 2 * DAY, genres: ['Horror'], marks: {} },
      { number: 5, title: 'El Archivo del Tiempo: La Película Definitiva', kind: 'film', years: '2025', where: 'RTVE Play',
        status: 'to_watch', runtime: 112, list: 1, by: 'maria', rank: 4, added_at: NOW - 1 * DAY, marks: {} },
      { number: 6, title: 'Iron Shore', kind: 'show', years: '2024', where: 'Disney+', status: 'off', watched: true,
        seasons: [{ n: 1, name: '', episodes: 10, year: 2024 }], seen: { '1': 10 }, runtime: 58, list: 1, by: 'petar', rank: 5,
        added_at: NOW - 60 * DAY,  poster: art('Iron Shore', '#3b1d1d', '#c94f3d'),
        marks: { petar: { rating: 10, note: '' }, maria: { rating: 8, note: 'Slow first two episodes, then I could not stop.' } } },
      { number: 7, title: 'Small Hours', kind: 'film', years: '2023', where: 'MUBI', status: 'to_watch', runtime: 124, list: 2,
        by: 'ivan', rank: 1, added_at: NOW - 3 * DAY, marks: { elena: { seen_before: true } }, poster: art('Small Hours', '#24344d', '#f2d27a') },
      { number: 8, title: 'The Quiet Garden', kind: 'film', years: '2023', where: '', status: 'off', watched: true, runtime: 105, list: 2,
        by: 'elena', rank: 2, added_at: NOW - 40 * DAY, 
        marks: { petar: { rating: 8 }, ivan: { rating: 10 }, elena: { rating: 7 } } },
      { number: 11, title: 'Night Ferry', kind: 'film', years: '', where: '', status: 'to_watch', list: 0, by: 'petar', rank: 6,
        added_at: NOW - 0.1 * DAY, name_only: true, marks: {} }
    ],
    next: 12
  };
  // The owner's real shape on 28 November 2026, with made-up titles: three to watch on My list, no lists, nobody invited.
  var SMALL = {
    lists: [],
    items: [
      { number: 1, title: 'The Sunken Cities', kind: 'documentary', years: '2022-2024', where: 'Netflix', status: 'to_watch',
        seasons: [{ n: 1, name: '', episodes: 8, year: 2022 }, { n: 2, name: 'The Americas', episodes: 6, year: 2024 }],
        seen: {}, runtime: 45, list: 0, by: 'petar', rank: 1, added_at: NOW - 1 * DAY, genres: ['Documentary', 'History'],
        overview: 'A journalist travels the world looking for traces of a lost civilisation.', marks: {},
        poster: art('The Sunken Cities', '#1f3b4d', '#c58b3a') },
      { number: 2, title: 'The Glass Maze', kind: 'film', years: '2014', where: '', status: 'off', watched: true, runtime: 113, list: 0,
        by: 'petar', rank: 2, added_at: NOW - 1 * DAY, genres: ['Action', 'Science fiction', 'Thriller'], marks: {},
        cast: 'Dean Ashby, Kara Stone', overview: 'A boy wakes in a lift with no memory and climbs out into a glade walled in by a maze that changes every night.', poster: art('The Glass Maze', '#20302a', '#9fd18b') },
      { number: 3, title: 'The Century of Wanting', kind: 'miniseries', years: '2002', where: '', status: 'to_watch', runtime: 58, list: 0,
        seasons: [{ n: 1, name: '', episodes: 4, year: 2002 }], seen: {}, by: 'petar', rank: 3, added_at: NOW - 0.2 * DAY,
        genres: ['Documentary'], marks: {} }
    ],
    next: 4
  };
  if (window.PROTO_SET === 'many') {
    ['Documentaries', 'Сериали за уикенда с цялото семейство', 'Horror nights', 'Oscars 2026', 'Mum and dad', 'Travel'].forEach(function (n, i) {
      FULL.lists.push({ id: 4 + i, name: n, people: [] });
    });
  }
  var EMPTY = { lists: [], items: [], next: 1 };
  var S = window.PROTO_SET === 'small' ? SMALL : window.PROTO_SET === 'empty' ? EMPTY : FULL;
  var MYLIST = AS === 'petar' || AS === 'mira-rouh' ? null : 1;
  // Mira's own Rouh (step 202-10): two titles and one list of her own, and the list Alex's Rouh shares into it.
  var MIRA = {
    lists: [{ id: 7, name: 'Кино с Ива', people: [] }],
    items: [
      { number: 1, title: 'Night Ferry', kind: 'film', years: '2021', where: '', status: 'to_watch', runtime: 101, list: 0, by: 'mira-rouh',
        rank: 1, added_at: NOW - 3 * DAY, genres: ['Thriller'], marks: {}, poster: art('Night Ferry', '#1d2b3a', '#d9a441') },
      { number: 2, title: 'Salt Roads', kind: 'show', years: '2024', where: 'Disney+', status: 'watching',
        seasons: [{ n: 1, name: '', episodes: 10, year: 2024 }], seen: { '1': 4 }, runtime: 58, list: 7, by: 'mira-rouh', rank: 2,
        added_at: NOW - 9 * DAY, marks: {}, poster: art('Salt Roads', '#2b3b1d', '#c9a43d') }
    ],
    next: 3
  };
  PEOPLE['mira-rouh'] = { name: 'Mira', email: 'mira@example.com' };
  var AWAY = [{ id: 4, name: 'Alex and Mira', owner_name: 'Alex', rouh: 'Diplomatic Antares', role: 'edit',
                new: !!window.PROTO_NEW, titles: 5, up_next: 4 }];
  var ROUHS = { 'mira@example.com': 'Dear Weigela', 'lena@example.com': 'Quiet Fern' };
  if (AS === 'mira-rouh') { S = MIRA; }
  // The keeper's people: Mira in her own Rouh, the rest as before.
  FULL.lists[0].people[0].rouh = 'Dear Weigela';
  // And one person invited by the link, not opened yet (states.md, MUST 3).
  PEOPLE.nia2 = { name: 'Nia', email: 'nia.k@example.com' };
  FULL.lists[0].people.push({ key: 'nia2', joined: false, role: 'edit', mailed: false, token: 't9' });

  function total(t) { return (t.seasons || []).reduce(function (a, s) { return a + s.episodes; }, 0); }
  function seenN(t) { return (t.seasons || []).reduce(function (a, s) { return a + Math.min(s.episodes, (t.seen || {})[s.n] || 0); }, 0); }
  function nextEp(t) {
    var ss = t.seasons || [];
    for (var i = 0; i < ss.length; i++) {
      var got = (t.seen || {})[ss[i].n] || 0;
      if (got < ss[i].episodes) { return { season: ss[i].n, episode: got + 1 }; }
    }
    return null;
  }
  function membersOf(id) {
    var l = S.lists.filter(function (x) { return x.id === id; })[0];
    return l ? ['petar'].concat(l.people.filter(function (p) { return p.joined; }).map(function (p) { return p.key; })) : ['petar'];
  }
  function nameOf(k) { return k === 'petar' ? 'Alex' : (PEOPLE[k].name || PEOPLE[k].email); }
  function view(t) {
    var m = t.marks[AS] || {};
    var others = !t.list ? [] : membersOf(t.list).filter(function (k) { return k !== AS; }).map(function (k) {
      var o = t.marks[k] || {};
      return { name: nameOf(k), rating: o.rating || null, note: o.note || '', seen_before: !!o.seen_before };
    });
    var serial = t.kind !== 'film';
    return {
      number: t.number, title: t.title, kind: t.kind, years: t.years, where: t.where || '', where_url: t.where ? 'https://' + t.where.toLowerCase().replace(/[^a-z]/g, '') + '.example/title/' + t.number : '', status: t.status,
      status_said: { to_watch: 'To watch', watching: 'Watching', off: 'Not on Up next' }[t.status],
      up_next: t.status !== 'off', watched: !!t.watched, where_to_watch: where(t), where_at: whereOf(t) ? NOW - 3600 : 0,
      seasons: t.seasons || [], seen: t.seen || {}, episodes: serial ? total(t) : 0, episodes_seen: serial ? seenN(t) : 0,
      next: serial ? nextEp(t) : null, runtime: t.runtime, genres: t.genres || [], rating: t.rating || null, rating_from: t.rating ? 'TVmaze' : '',
      overview: t.overview || '', cast: t.cast || '', poster: t.poster || '', my_rating: m.rating || null, notes: m.note || '',
      recommended_by: t.recommended_by || '', rank: t.rank, added_at: t.added_at, updated_at: t.updated_at || t.added_at,
      started_at: null, looked_up: !t.name_only,
      links: { where_find: '#where', trailer: '#trailer', imdb: t.imdb_id ? '#imdb' : '', wiki: t.imdb_id ? '#wiki' : '' },
      list: t.list, added_by_name: t.by === AS ? '' : nameOf(t.by), others: others, seen_before: !!m.seen_before,
      tags: t.tags || [], imdb_id: t.imdb_id || '', year: +t.years || null,
      can_remove: AS === 'petar' || t.by === AS
    };
  }
  function people(l) {
    return l.people.map(function (p) {
      return { token: p.token, email: PEOPLE[p.key].email, name: PEOPLE[p.key].name, joined: p.joined, role: p.role,
               mailed: p.mailed, mail_error: p.mail_error || '', link: p.rouh ? '' : 'https://rouh.example/shared/' + p.token,
               rouh: p.rouh || '', you: p.key === AS || (AS === 'maria' && p.key === 'maria') };
    });
  }
  function data() {
    var its = S.items.filter(function (t) { return MYLIST ? t.list === MYLIST : true; }).map(view);
    var ls = S.lists.filter(function (l) { return MYLIST ? l.id === MYLIST : true; }).map(function (l) {
      // As the real server answers a person a list is shared with: only those who joined, and themselves.
      return { id: l.id, name: l.name, owner_name: 'Alex',
               people: people(l).filter(function (p) { return !MYLIST || p.joined || p.you; }) };
    });
    var out = { items: its, lists: ls, me: { name: AS === 'petar' ? 'Alex' : nameOf(AS) }, guest: !!MYLIST, list: MYLIST || 0,
             can_share: '', read_only: !!window.PROTO_RO };
    if (!MYLIST) { out.away = AS === 'mira-rouh' ? AWAY : []; out.rouh_peers = 2; }
    return out;
  }
  function item(n) { return S.items.filter(function (t) { return t.number === n; })[0]; }
  function setStatus(t, st) { t.status = st; }
  function setWatched(t, on) {
    if (on && t.kind !== 'film' && nextEp(t)) {
      (t.seasons || []).forEach(function (s) { t.seen[s.n] = s.episodes; });
      if (t.status === 'watching') { t.status = 'to_watch'; }
    }
    t.watched = !!on;
  }
  function answer(body, status) {
    return Promise.resolve(new Response(JSON.stringify(body), { status: status || 200, headers: { 'Content-Type': 'application/json' } }));
  }
  var MATCHES = [
    { key: 'tt9000002', imdb_id: 'tt9000002', title: 'The Long Orbit', year: 2019, kind: 'film', kind_said: 'Film', cast: 'Ines Varga, Tomas Reel' },
    { key: 'tt9000003', imdb_id: 'tt9000003', title: 'The Long Orbit', years: '2023-2023', kind: 'miniseries', kind_said: 'Mini-series', cast: 'Ana Ferreira' },
    { key: 'tt9000004', title: 'Small Hours', year: 2025, kind: 'film', kind_said: 'Film', cast: 'Patrick Hale' }
  ];
  window.fetch = function (url, init) {
    var u = new URL(url, location.href), p = u.pathname.replace(/^.*\/api\/watch/, ''), b = {};
    try { b = init && init.body ? JSON.parse(init.body) : {}; } catch (e) { b = {}; }
    var m;
    // Step 202-10: a list Alex's Rouh shares into Mira's, answered as Alex's Rouh answers it.
    if ((m = /^\/away\/(\d+)(\/.*)?$/.exec(p))) {
      var rest = m[2] || '';
      if (window.PROTO_GONE) { AWAY = []; return answer({ error: 'Alex is not sharing Alex and Mira with you any more.' }, 410); }
      if (rest === '/leave') { AWAY = []; return answer({ ok: true, left: true }); }
      if (window.PROTO_OFF) {
        if (rest) { return answer({ error: "Alex's Rouh is not answering, so this was not saved." }, 503); }
      }
      var keep = [AS, MYLIST, S];
      AS = 'maria'; MYLIST = 1; S = FULL;
      var got;
      try {
        got = window.fetch(location.href.split('?')[0].replace(/[^/]*$/, '') + 'api/watch' + rest, init);
      } finally { AS = keep[0]; MYLIST = keep[1]; S = keep[2]; }
      return got.then(function (r) { return r.json().then(function (j) {
        if (!rest) {
          j.away = { id: 4, rouh: 'Diplomatic Antares', owner_name: 'Alex' };
          if (window.PROTO_OFF) { j.read_only = true; j.offline = "Alex's Rouh is not answering, so this is the list as it was on 28 Nov, 21:04. Changes can be made once it answers again."; }
        }
        (j.items || []).forEach(function (t) { if (t.poster && t.poster.indexOf('data:') !== 0) { t.poster = ''; } });
        return new Response(JSON.stringify(j), { status: r.status, headers: { 'Content-Type': 'application/json' } });
      }); });
    }
    if (p === '/people') {
      // Step 202-09's person box: the keeper's own contacts the words find, each saying whether they have a Rouh.
      var q2 = (u.searchParams.get('q') || '').toLowerCase();
      var book = [{ id: 'c1', name: 'Lena Dimova', email: 'lena@example.com' }, { id: 'c2', name: 'Lev Ivanov', email: 'lev@example.com' },
                  { id: 'c3', name: 'Мира Петкова-Иванова', email: 'mira@example.com' }];
      return answer({ contacts: true, people: book.filter(function (c) { return (c.name + ' ' + c.email).toLowerCase().indexOf(q2) >= 0; })
        .map(function (c) { return { id: c.id, name: c.name, email: c.email, label: 'home', organisation: '', photo: '', rouh: ROUHS[c.email] || '' }; }) });
    }
    if (p === '/rouh-for') {
      var who = (u.searchParams.get('email') || '').toLowerCase();
      return answer({ rouh: ROUHS[who] ? { label: ROUHS[who].toLowerCase().replace(/ /g, '-'), name: ROUHS[who] } : null });
    }
    if (p === '' || p === '/') { return answer(data()); }
    if (p === '/search') {
      var q = (u.searchParams.get('q') || '').toLowerCase();
      return answer({ matches: MATCHES.filter(function (x) { return x.title.toLowerCase().indexOf(q.slice(0, 3)) === 0; }), offline: false });
    }
    if (p === '/new') {
      var t = { number: S.next++, title: b.title, kind: (b.pick && b.pick.kind) || 'film', years: String((b.pick && (b.pick.years || b.pick.year)) || ''),
                status: 'to_watch', list: MYLIST || b.list || 0, by: AS, rank: 0, added_at: Date.now() / 1000, marks: {}, seasons: [], seen: {} };
      S.items.push(t);
      return answer({ ok: true, item: view(t), said: '' });
    }
    if (p === '/leave') { return answer({ ok: true }); }
    if (p === '/restore' && S.gone) { S.items.push(S.gone); var back = S.gone; S.gone = null; return answer({ ok: true, item: view(back) }); }
    if (p === '/lists/new') {
      if (S.lists.some(function (x) { return x.name.toLowerCase() === String(b.list_name).toLowerCase(); })) {
        return answer({ error: 'You have a list called ' + b.list_name + ' already: give this one another name, or invite them to that one with People and invites.' }, 400);
      }
      var id = S.lists.length + 1;
      if (!b.email) {
        S.lists.push({ id: id, name: b.list_name, people: [] });
        (b.titles || []).forEach(function (n) { item(n).list = id; });
        return answer({ ok: true, data: data(), list: { id: id, name: b.list_name } });
      }
      var key = 'new' + id;
      PEOPLE[key] = { name: b.name || '', email: b.email };
      var nr = ROUHS[String(b.email).toLowerCase()];
      S.lists.push({ id: id, name: b.list_name, people: [{ key: key, joined: !!nr, role: b.role, mailed: false, rouh: nr || '',
        mail_error: b.notify && !nr ? 'Mail is not set up on this Rouh.' : '', token: 'n' + id }] });
      (b.titles || []).forEach(function (n) { item(n).list = id; });
      if (nr) {
        return answer({ ok: true, data: data(), list: { id: id }, link: '', rouh: { name: nr },
          said: 'It is in ' + (b.name || b.email) + "'s Watch list now, in their Rouh, " + nr + '. No link or email was needed.' });
      }
      return answer({ ok: true, data: data(), list: { id: id }, link: 'https://rouh.example/shared/n' + id,
        said: b.notify ? 'Shared with ' + b.email + ', but the email did not go: Mail is not set up on this Rouh. Send them the link below yourself.'
          : 'Shared with ' + b.email + '. No email was sent, so they will not know until you tell them: send them the link below. They open it by signing in with rouh.land as that address.' });
    }
    if ((m = /^\/lists\/(\d+)(\/[a-z]+)?$/.exec(p))) {
      var l = S.lists.filter(function (x) { return x.id === +m[1]; })[0];
      if (!m[2]) { l.name = b.name; return answer({ ok: true, data: data() }); }
      if (m[2] === '/invite') {
        var k2 = 'inv' + Math.random().toString(36).slice(2, 6);
        PEOPLE[k2] = { name: b.name || '', email: b.email };
        var rr = ROUHS[String(b.email).toLowerCase()];
        l.people.push({ key: k2, joined: !!rr, role: b.role, mailed: !!b.notify, token: k2, rouh: rr || '' });
        if (rr) {
          return answer({ ok: true, data: data(), link: '', rouh: { name: rr },
            said: 'It is in ' + (b.name || b.email) + "'s Watch list now, in their Rouh, " + rr + '. No link or email was needed.' });
        }
        return answer({ ok: true, data: data(), link: 'https://rouh.example/shared/' + k2,
          said: b.notify ? 'Shared with ' + b.email + ', and an email with the link went to them.' : 'Shared with ' + b.email + '. No email was sent: send them the link yourself.' });
      }
      if (m[2] === '/uninvite') {
        var gone = l.people.filter(function (x) { return x.token === b.token; })[0];
        l.people = l.people.filter(function (x) { return x !== gone; });
        return answer({ ok: true, data: data(), was: gone });
      }
      if (m[2] === '/putback') { l.people.push(b.was); return answer({ ok: true, data: data() }); }
      if (m[2] === '/stop') { l.people = []; return answer({ ok: true, data: data() }); }
      if (m[2] === '/delete') {
        S.items.forEach(function (t) { if (t.list === l.id) { t.list = 0; } });
        S.lists = S.lists.filter(function (x) { return x !== l; });
        return answer({ ok: true, data: data() });
      }
    }
    if ((m = /^\/(\d+)(\/[a-z]+)?$/.exec(p))) {
      var t2 = item(+m[1]);
      if (!m[2]) {
        if ('seen' in b) { t2.seen = b.seen; }
        if ('status' in b) { setStatus(t2, b.status); }
        if ('up_next' in b) { setStatus(t2, b.up_next ? 'to_watch' : 'off'); }
        if ('watched' in b) { setWatched(t2, b.watched); }
        if ('list' in b) { t2.list = b.list; }
        if ('my_rating' in b) { (t2.marks[AS] = t2.marks[AS] || {}).rating = b.my_rating; }
        if ('notes' in b) { (t2.marks[AS] = t2.marks[AS] || {}).note = b.notes; }
        if ('seen_before' in b) { (t2.marks[AS] = t2.marks[AS] || {}).seen_before = b.seen_before; }
        if ('seen' in b) { t2.seen = b.seen; }
        if ('tags' in b) { t2.tags = b.tags; }
        return answer({ ok: true, item: view(t2) });
      }
      if (m[2] === '/tick') {
        var nx = b.step ? nextEp(t2) : { season: b.season, episode: b.episode };
        if (nx) { t2.seen[nx.season] = nx.episode; }
        if (t2.status !== 'watching') { t2.status = 'watching'; }
        var fin = seenN(t2) === total(t2) && !t2.watched;
        if (seenN(t2) === total(t2)) { t2.watched = true; t2.status = 'to_watch'; }
        return answer({ ok: true, item: view(t2), finished: fin });
      }
      if (m[2] === '/again') { t2.status = 'to_watch'; t2.seen = {}; t2.rank = -2; return answer({ ok: true, item: view(t2) }); }
      if (m[2] === '/front') { t2.rank = -1; return answer({ ok: true, item: view(t2) }); }
      if (m[2] === '/delete') { S.items = S.items.filter(function (x) { return x !== t2; }); S.gone = t2; return answer({ ok: true, was: { number: t2.number } }); }
      if (m[2] === '/where') {
        if (window.PROTO_WHEREFAIL) { return answer({ error: 'The details could not be looked up: JustWatch did not answer (ConnectTimeout).' }, 502); }
        return answer({ ok: true, item: view(t2) });
      }
      if (m[2] === '/refresh') { return answer({ ok: true, item: view(t2), said: 'Its details are up to date.' }); }
    }
    return answer({ error: 'Not in the prototype.' }, 404);
  };
})();
