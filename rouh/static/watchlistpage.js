/* The watch list, at /watch: the films and shows the person wants to watch,
   is watching and has watched (`rouh/watchlist.py`, `rouh/web/watchlist.py`).

   The owner, 28 November 2026: "I want the watch list to be a full feature in
   the navigation. with all the bells and whistles you could have." So the
   page opens on a sentence that counts the list, then Tonight - the show they
   are in the middle of with its next episode, or the first of Up next, within
   the time they say they have - then the list itself, Up next, Watched or All,
   searched, filtered and sorted. Add a title offers the matches as it is
   typed, each with its poster, year, kind and cast, because one name is often
   several titles; picking one looks its details up. A title's own page
   (/watch/<number>) has its seasons with every episode a press, its status,
   the person's rating, notes and who recommended it, where it streams and its
   trailer, and Remove, which can be undone.

   Step 202-04 (the owner: "I rewatch stuff ... shall we have multiple lists?
   tags also? also ratings should be out of 10"): a watched title has Watch
   again, which puts it first in Up next and keeps every date it was watched;
   New list makes a list of his own, shared only once he invites someone;
   free tags cut across lists and filter the list; and the rating is a pad of
   the numbers 1 to 10, the one chosen (or under the pointer) shown large,
   with Save and Clear.

   Step 202-08 (the owner: "everywhere where there is a movie shown - thumbnail or full screen or
   highlight - I should have an add to list controller and I should be able to select the playlist. and
   vice versa. for every playlist I should be able to select all the movies"): a title is on any number
   of lists. Add to list, on a card, Tonight, After that, the title page and Add a title, opens one sheet
   of every list, each a tick that saves at once; Pick titles, on every list, opens one sheet of every
   title, searched and ticked. No message after a tick, as in step 202-07.

   Every count on the page comes from the one list the server sent, so the
   headline, the tabs and Tonight always agree. The layer, its address and its
   row are app/runs.js's (`watchOpen`), handed over through
   `window.RouhWatchHost`. */
(function () {
  'use strict';

  var W = {
    open: false, data: null, error: '', loading: false, seq: 0,
    view: 'next', q: '', kind: '', where: '', tag: '', sort: '',
    // Step 202-05: Kind, Where, Tag and Sort sit behind Filter, open or shut.
    filters: false,
    // The rating pad: the number pressed and not yet saved ({n: title, v: 1..10 or 0 to clear}), and the one hovered.
    tagDraft: '', tagOpen: false, moreOpen: false, aboutOpen: false,
    // Where to watch (step 202-06): titles asked of JustWatch on this page, the one being asked, and why one failed.
    whereAsked: {}, whereBusy: 0, whereErr: {},
    detail: 0, editing: false,
    adding: false, addQ: '', matches: [], look: 'idle', lookSeq: 0, lookTimer: 0, addBusy: '',
    minutes: '', skip: [],
    toast: null, toastTimer: 0, saved: '',
    // Step 202-07: a press on a title shows at once and is saved behind it; the newest press of each title
    // (`pend`), and the poster pictures kept between drawings so a press never loads one again (`imgs`).
    pend: {}, imgs: {}, drawN: 0,
    // Which list is shown: 'all', '0' for My list, or a shared list's id; kept in this browser.
    list: remembered(),
    // The Share a list / People sheet: null, or {mode: 'new' | 'people', id, said, link, busy, ...}.
    sheet: null,
    // The other person's page: Leave this list asked once; why the list is not theirs any more.
    leaving: false, gone: '', poll: 0,
    // Step 202-10: a list another person's Rouh shares with this one, shown by its id here (0: the person's own),
    // with the person's own lists kept aside (`home`) so the strip still shows them.
    away: 0, home: null
  };

  function remembered() {
    try { return localStorage.getItem('rouh.watch.list') || 'all'; } catch (e) { return 'all'; }
  }
  function remember(v) {
    try { localStorage.setItem('rouh.watch.list', v); } catch (e) { /* a private window */ }
  }

  var KIND = { film: 'Film', show: 'Show', miniseries: 'Mini-series', documentary: 'Documentary' };
  var SERIAL = { show: 1, miniseries: 1, documentary: 1 };
  var TIMES = [['', 'Any length'], ['30', '30 min'], ['60', '1 hour'], ['120', '2 hours']];
  var SORTS = {
    next: [['', 'My order'], ['added', 'Recently added'], ['year', 'Newest first'], ['short', 'Shortest first'],
           ['rating', 'Public rating']],
    watched: [['', 'Recently changed'], ['mine', 'My rating'], ['year', 'Newest first'], ['title', 'A to Z']],
    all: [['', 'My order'], ['added', 'Recently added'], ['title', 'A to Z'], ['year', 'Newest first'],
          ['mine', 'My rating']]
  };

  function host() { return window.RouhWatchHost || {}; }
  // Where the list is read and written: the owner's /api/watch, or, for a person a shared list was
  // shared with, the routes under their own share (`/shared/<token>/watch`, `rouh/web/watchlist.py`).
  function api(p) { return W.away ? '/api/watch/away/' + W.away + (p || '') : (host().api || '/api/watch') + (p || ''); }
  // A list another person keeps (a shared page, or, step 202-10, a list their Rouh shares with this one).
  function guest() { return !!host().guest || !!W.away; }
  function href(n) { return W.away ? '/watch/a' + W.away + '-' + n : host().href ? host().href(n) : '/watch/' + n; }
  // The address this page is at: a title, or on a list another Rouh shares, that list and a title on it.
  function addr(n) { return W.away ? 'a' + W.away + (n ? '-' + n : '') : String(n || ''); }
  function focusAddr(n) { if (host().focus) { host().focus(addr(n)); } }
  // The person's own lists and titles, whichever list is shown (step 202-10).
  function own() { return (W.away ? W.home : W.data) || {}; }
  function awayLists() { return own().away || []; }
  function awayById(id) {
    var a = awayLists();
    for (var i = 0; i < a.length; i++) { if (String(a[i].id) === String(id)) { return a[i]; } }
    return null;
  }
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (text != null) { n.textContent = String(text); }
    return n;
  }
  function button(cls, text, run, label) {
    var b = el('button', cls, text);
    b.type = 'button';
    if (label) { b.setAttribute('aria-label', label); b.title = label; }
    b.addEventListener('click', run);
    return b;
  }
  /* Its hold-for-help entry, for a button whose classes many others share (`rouh/hold_help.json`). */
  function help(b, key) { b.dataset.help = key; return b; }
  var SVG = 'http://www.w3.org/2000/svg';
  function icon(d, size) {
    var s = document.createElementNS(SVG, 'svg');
    s.setAttribute('viewBox', '0 0 24 24');
    s.setAttribute('width', String(size || 16));
    s.setAttribute('height', String(size || 16));
    s.setAttribute('aria-hidden', 'true');
    s.setAttribute('fill', 'none');
    s.setAttribute('stroke', 'currentColor');
    s.setAttribute('stroke-width', '1.8');
    s.setAttribute('stroke-linecap', 'round');
    s.setAttribute('stroke-linejoin', 'round');
    s.innerHTML = d;
    return s;
  }
  var I = {
    plus: '<path d="M12 5v14M5 12h14"/>',
    back: '<path d="M15 5l-7 7 7 7"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    play: '<polygon points="8,5 19,12 8,19"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    again: '<path d="M4.5 12a7.5 7.5 0 0 1 12.8-5.3L19.5 9M19.5 4.5V9H15M19.5 12a7.5 7.5 0 0 1-12.8 5.3L4.5 15M4.5 19.5V15H9"/>',
    tag: '<path d="M3.5 12.2V4.5a1 1 0 0 1 1-1h7.7l8.3 8.3-8.7 8.7z"/><circle cx="8" cy="8" r="1.4"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    filter: '<path d="M4 6h16M7 12h10M10 18h4"/>',
    shuffle: '<path d="M4 7h3.5c4 0 5 10 9 10H20M17 4l3 3-3 3M4 17h3.5c1.4 0 2.4-1.2 3.3-2.8M13.2 9.8C14 8.2 15 7 16.5 7H20M17 14l3 3-3 3"/>',
    up: '<path d="M12 19V5M6 11l6-6 6 6"/>',
    more: '<circle cx="5.5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="18.5" cy="12" r="1.3"/>',
    edit: '<path d="M4.5 19.5l1-4L15.8 5.2a1.8 1.8 0 0 1 2.6 0l.4.4a1.8 1.8 0 0 1 0 2.6L8.5 18.5z"/>',
    trash: '<path d="M5 7h14M10 7V4.8h4V7M7 7l1 12.5h8L17 7"/>',
    refresh: '<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 4.5v4h-4"/>',
    mail: '<rect x="3.5" y="5.5" width="17" height="13" rx="1.5"/><path d="M4 7l8 6 8-6"/>',
    link: '<path d="M14 4h6v6M20 4l-8.5 8.5M18 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10"/>',
    listadd: '<path d="M4 6.5h11M4 11.5h11M4 16.5h7"/><path d="M18 13.5v7M14.5 17h7"/>',
    people: '<circle cx="9" cy="8.5" r="3.2"/><path d="M3.5 19c.6-3.2 2.8-5 5.5-5s4.9 1.8 5.5 5"/><circle cx="16.5" cy="9.5" r="2.6"/><path d="M15.5 14.2c2.4-.3 4.4 1.2 5 4.3"/>'
  };

  /* ---- words ---- */

  // "2023-2023" is one year (step 202-05).
  function oneYear(y) { var m = /^(\d{4})-(\d{4})$/.exec(y || ''); return m && m[1] === m[2] ? m[1] : (y || ''); }
  function counted(n, one, many) { return n === 1 ? '1 ' + one : n + ' ' + many; }
  function mins(m) {
    if (!m) { return ''; }
    if (m < 60) { return m + ' min'; }
    var h = Math.floor(m / 60), r = m % 60;
    return h + ' h' + (r ? ' ' + r + ' min' : '');
  }
  function day(at) {
    if (!at) { return ''; }
    var d = new Date(at * 1000);
    var same = d.getFullYear() === new Date().getFullYear();
    return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: same ? undefined : 'numeric' });
  }
  function serial(t) { return !!SERIAL[t.kind]; }
  function epWords(n) { return n ? 'season ' + n.season + ', episode ' + n.episode : ''; }
  function epLabel(n) { return n ? 'S' + n.season + ' E' + n.episode : ''; }
  function facts(t) {
    var bits = [];
    if (t.years) { bits.push(t.years); }
    bits.push(KIND[t.kind] || t.kind);
    if (t.where) { bits.push(t.where); }
    return bits.join(', ');
  }
  function norm(s) {
    return String(s || '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '');
  }
  function rated(r) { return r ? r + '/10' : ''; }
  // Step 202-06: two switches of their own. On Up next (to watch, or watching a show), and watched.
  function onNext(t) { return t.status === 'to_watch' || t.status === 'watching'; }
  function seenIt(t) { return !!t.watched; }

  /* ---- reading and writing ---- */

  function ask(url, body) {
    var init = { credentials: 'same-origin', cache: 'no-store' };
    if (body) {
      init.method = 'POST';
      init.headers = { 'Content-Type': 'application/json' };
      init.body = JSON.stringify(body);
    }
    return fetch(url, init).then(function (r) {
      if (r.status === 401 && !guest()) { location.href = '/login'; throw new Error('Sign in first.'); }
      if ((r.status === 401 || r.status === 403 || r.status === 410) && guest()) {
        return r.json().catch(function () { return null; }).then(function (j) {
          // The sentence said first stays (a list just left says so, not that it is no longer shared).
          W.gone = W.gone || (j && j.error) || 'This list is not shared with you any more.';
          // Step 202-10: a list another Rouh shared, gone: out of the strip too.
          if (W.away && W.home && r.status === 410) {
            W.home.away = awayLists().filter(function (x) { return String(x.id) !== String(W.away); });
          }
          throw new Error(W.gone);
        });
      }
      return r.json().catch(function () { return null; }).then(function (j) {
        if (!r.ok || !j) { throw new Error((j && j.error) || 'Rouh could not do that. Try again in a moment.'); }
        return j;
      });
    });
  }

  function load(quiet) {
    var seq = ++W.seq;
    if (!quiet) { W.loading = !W.data; draw(); }
    return ask(api()).then(function (j) {
      if (seq !== W.seq) { return; }
      W.data = j; W.error = ''; W.loading = false;
      if (guest()) { W.list = String(j.list); }
      else if (W.list !== 'all' && W.list !== '0' && !listById(W.list)) { W.list = 'all'; }
      if (W.detail && !find(W.detail)) { W.detail = 0; W.editing = false; }
      draw();
    }).catch(function (e) {
      if (seq !== W.seq) { return; }
      W.loading = false; W.error = e.message; draw();
    });
  }

  function items() { return (W.data && W.data.items) || []; }
  function lists() { return (W.data && W.data.lists) || []; }
  function listById(id) {
    var all = lists();
    for (var i = 0; i < all.length; i++) { if (String(all[i].id) === String(id)) { return all[i]; } }
    return null;
  }
  // The list shown, or null on All and My list.
  function shownList() { return W.list === 'all' || W.list === '0' ? null : listById(W.list); }
  // Whether a list is kept with somebody: a list of his own with nobody on it is just his (step 202-04).
  function isShared(id) {
    if (!id) { return false; }
    if (guest()) { return true; }
    var l = listById(id);
    return !!(l && l.people && l.people.length);
  }
  function listName(id) {
    if (!id) { return 'My list'; }
    var l = listById(id);
    return l ? l.name : 'a shared list';
  }
  // Step 202-08: a title is on any number of lists. My list is its own tick (`my_list`); `lists` the others.
  function onMy(t) { return !guest() && t.my_list !== false; }
  function idsOf(t) { return t.lists || (t.list ? [t.list] : []); }
  function onList(t, key) { return key === '0' ? onMy(t) : idsOf(t).indexOf(parseInt(key, 10)) >= 0; }
  // Every list a title is on, as keys ('0' for My list).
  function keysOf(t) { return (onMy(t) ? ['0'] : []).concat(idsOf(t).map(String)); }
  // "My list and Film night", or "no list".
  function onWords(t) {
    var n = keysOf(t).map(function (k) { return listName(k === '0' ? 0 : parseInt(k, 10)); });
    return n.length ? names(n) : 'no list';
  }
  // The shared list a title is on, for who added it and the others' ratings: the guest's own, else the first shared one.
  function sharedOf(t) {
    if (guest()) { return t.list || 0; }
    var ids = idsOf(t).filter(function (id) { return isShared(id); });
    return ids[0] || 0;
  }
  // The titles of the list shown: every count, Tonight and the shelf read these.
  function inList() {
    if (W.list === 'all' || guest()) { return items(); }
    return items().filter(function (t) { return onList(t, W.list); });
  }
  function countOf(list) {
    var c = { to_watch: 0, watching: 0, off: 0, watched: 0, up_next: 0, all: 0 };
    list.forEach(function (t) {
      c[t.status] = (c[t.status] || 0) + 1; c.all += 1;
      if (onNext(t)) { c.up_next += 1; }
      if (seenIt(t)) { c.watched += 1; }
    });
    return c;
  }
  function pickList(v) {
    if (/^a\d+$/.test(v)) { openAway(parseInt(v.slice(1), 10)); return; }
    if (W.away) { goHome(v); return; }
    W.list = v; W.skip = []; W.q = ''; W.kind = ''; W.where = ''; W.tag = '';
    if (!guest()) { remember(v); }
    draw();
  }
  // Step 202-10: a list another person's Rouh shares with this one, read from that Rouh through this one.
  function openAway(id, n) {
    if (!W.away) { W.home = W.data; }
    W.away = id; W.data = null; W.gone = ''; W.leaving = false; W.sheet = null; W.adding = false;
    W.skip = []; W.q = ''; W.kind = ''; W.where = ''; W.tag = '';
    W.detail = n || 0; W.editing = false;
    focusAddr(W.detail);
    load();
    if (!W.home) { ask('/api/watch').then(function (j) { W.home = j; draw(); }).catch(function () { /* the strip shows this list alone */ }); }
  }
  function goHome(v) {
    W.away = 0; W.data = W.home; W.home = null; W.gone = ''; W.leaving = false; W.detail = 0;
    W.list = v || remembered(); W.skip = []; W.q = ''; W.kind = ''; W.where = ''; W.tag = '';
    remember(W.list);
    focusAddr('');
    if (W.data) { draw(); load(true); } else { load(); }
  }
  function find(n) {
    var all = items();
    for (var i = 0; i < all.length; i++) { if (all[i].number === n) { return all[i]; } }
    return null;
  }
  function put(item) {
    if (!W.data) { return; }
    var all = W.data.items, i;
    for (i = 0; i < all.length; i++) { if (all[i].number === item.number) { all[i] = item; break; } }
    if (i === all.length) { all.push(item); }
    recount();
  }
  function recount() { W.data.counts = countOf(items()); }
  function counts() { return countOf(inList()); }

  // Every write goes through here: the title it answers is put in place, and the page is drawn again.
  function act(url, body, done) {
    return ask(url, body || {}).then(function (j) {
      if (j.item) { put(j.item); }
      if (done) { done(j); }
      draw();
      return j;
    }).catch(function (e) { toast(e.message); draw(); });
  }

  // A press that shows at once (step 202-07, the owner: "should be a quick ajax call that doesn't refresh
  // page and image"): the title is changed here first and drawn, then the change is sent; Rouh's answer is
  // put in place without anything moving, and only the newest press of a title counts. If it cannot be
  // saved, the title goes back as it was and one short line says so.
  function atOnce(t, url, body, local, failed, done) {
    var n = t.number;
    var before = find(n) || t;
    var now = {};
    Object.keys(before).forEach(function (k) { now[k] = before[k]; });
    Object.keys(local || {}).forEach(function (k) { now[k] = local[k]; });
    put(now);
    draw();
    var mine = (W.pend[n] || 0) + 1;
    W.pend[n] = mine;
    return ask(url, body).then(function (j) {
      if (W.pend[n] !== mine) { return j; }
      delete W.pend[n];
      if (j.item) { put(j.item); }
      draw();
      if (done) { done(j); }
      return j;
    }).catch(function () {
      if (W.pend[n] !== mine) { return null; }
      delete W.pend[n];
      put(before);
      sayFailed(failed || 'That was not saved, so it is back as it was. Try again in a moment.');
      return null;
    });
  }

  // What ticking up to an episode does to a show, worked out here the same way as `watchlist.tick`, so the
  // episodes and the next press change the moment one is pressed.
  function ticked(t, season, episode) {
    var had = t.seen || {}, seen = {};
    var top = 0;
    (t.seasons || []).forEach(function (x) { if (x.n === season) { top = x.episodes || 999; } });
    episode = Math.min(episode, top || 999);
    (t.seasons || []).forEach(function (x) {
      var k = String(x.n);
      if (x.n < season) { if (x.episodes) { seen[k] = x.episodes; } }
      else if (x.n === season) { if (episode) { seen[k] = episode; } }
      else if (parseInt(had[k] || 0, 10) && episode >= top) { seen[k] = parseInt(had[k], 10); }
    });
    var count = 0, next = null;
    (t.seasons || []).forEach(function (x) {
      var got = parseInt(seen[String(x.n)] || 0, 10);
      count += Math.min(got, x.episodes || got);
      if (!next && x.episodes && got < x.episodes) { next = { season: x.n, episode: got + 1, name: x.name || '' }; }
    });
    var out = { seen: seen, episodes_seen: count, next: next };
    if (!next && t.episodes) { out.watched = true; if (t.status === 'watching') { out.status = 'to_watch'; } }
    else if (count && t.status !== 'watching') { out.status = 'watching'; }
    else if (!count && t.status === 'watching') { out.status = 'to_watch'; }
    return out;
  }

  // Step 202-08: with a picker open, a save that failed is said in the picker, where the eye is, so no
  // message covers its Done; otherwise in the one short line at the foot.
  function sayFailed(text) {
    if (W.sheet && (W.sheet.mode === 'title' || W.sheet.mode === 'pick')) { W.sheet.err = text; draw(); return; }
    draw();
    toast(text);
  }

  function toast(text, undo, rate, undoLabel) {
    clearTimeout(W.toastTimer);
    W.toast = { text: text, undo: undo || null, rate: rate || null, label: undoLabel || 'Undo' };
    W.toastTimer = setTimeout(function () { W.toast = null; drawToast(); }, rate ? 12000 : undo ? 8000 : 4500);
    drawToast();
  }

  /* ---- what is shown ---- */

  // Tonight: the show they are in the middle of first, newest touched first, then Up next in their
  // order, within the time they have. The same rule as `watchlist.tonight`, on the same list.
  function tonight() {
    var m = W.minutes ? parseInt(W.minutes, 10) : 0;
    var fits = function (t) { return !m || (t.runtime && t.runtime <= m); };
    var left = inList().filter(function (t) { return onNext(t) && fits(t); });
    var watching = left.filter(function (t) { return t.status === 'watching'; })
      .sort(function (a, b) { return b.updated_at - a.updated_at; });
    var next = left.filter(function (t) { return t.status === 'to_watch'; })
      .sort(function (a, b) { return a.rank - b.rank || a.number - b.number; });
    return watching.concat(next);
  }

  function names(list) {
    if (list.length < 2) { return list.join(''); }
    return list.slice(0, -1).join(', ') + ' and ' + list[list.length - 1];
  }
  // On a shared list: who added it, and who has seen it before, so two people can choose.
  function together(t) {
    var bits = [];
    if (W.list === 'all' && !guest() && lists().length) { bits.push('On ' + onWords(t) + '.'); }
    if (!sharedOf(t)) { return bits.join(' '); }
    bits.push((t.added_by_name || 'You') + ' added it.');
    var others = t.others || [];
    var seen = others.filter(function (o) { return o.seen_before; }).map(function (o) { return o.name; });
    if (t.seen_before) { seen.unshift('You'); }
    if (!seen.length) { bits.push(others.length === 1 ? 'Neither of you has seen it.' : 'Nobody on the list has seen it.'); }
    else { bits.push(names(seen) + (seen.length === 1 && seen[0] !== 'You' ? ' has' : ' have') + ' seen it before.'); }
    return bits.join(' ');
  }
  function why(t, list) {
    var we = sharedOf(t) ? ' together' : '';
    if (t.status === 'watching') {
      // Step 202-05: the next episode is on the press and under the bar, so the sentence stays short.
      return 'You are in the middle of it' + we + '.' + (W.list === 'all' && lists().length && !guest() ? ' On ' + onWords(t) + '.' : '');
    }
    var ahead = list.filter(function (x) { return x.status === 'to_watch'; });
    var at = ahead.indexOf(t) + 1;
    var s = at === 1 ? 'It is first in Up next, your list to watch.' : 'It is number ' + at + ' in Up next, your list to watch.';
    if (t.recommended_by) { s += ' ' + t.recommended_by + ' recommended it.'; }
    if (seenIt(t)) { s += ' You have seen it: this is to see it again.'; }
    var tg = together(t); if (tg) { s += ' ' + tg; }
    return s;
  }

  function shown() {
    var list = inList().slice();
    if (W.view === 'next') { list = list.filter(onNext); }
    if (W.view === 'watched') { list = list.filter(seenIt); }
    if (W.kind === 'film') { list = list.filter(function (t) { return t.kind === 'film'; }); }
    if (W.kind === 'show') { list = list.filter(function (t) { return serial(t); }); }
    if (W.where) { list = list.filter(function (t) { return (t.where || '') === (W.where === '-' ? '' : W.where); }); }
    if (W.tag) { list = list.filter(function (t) { return hasTag(t, W.tag); }); }
    var q = norm(W.q.trim());
    if (q) { list = list.filter(function (t) { return matchesQ(t, q); }); }
    var sort = W.sort;
    var by = {
      added: function (a, b) { return b.added_at - a.added_at; },
      year: function (a, b) { return (b.year || 0) - (a.year || 0); },
      short: function (a, b) { return (a.runtime || 9999) - (b.runtime || 9999); },
      rating: function (a, b) { return (b.rating || 0) - (a.rating || 0); },
      mine: function (a, b) { return (b.my_rating || 0) - (a.my_rating || 0) || b.updated_at - a.updated_at; },
      title: function (a, b) { return norm(a.title).localeCompare(norm(b.title)); }
    }[sort];
    if (by) { list.sort(by); }
    else if (W.view === 'watched') { list.sort(function (a, b) { return b.updated_at - a.updated_at; }); }
    else {
      var rankOf = { watching: 0, to_watch: 1, off: 2 };
      list.sort(function (a, b) {
        return (rankOf[a.status] - rankOf[b.status]) ||
          (a.status === 'watching' ? b.updated_at - a.updated_at : a.rank - b.rank) || a.number - b.number;
      });
    }
    return list;
  }

  function hasTag(t, tag) {
    var k = norm(tag);
    return (t.tags || []).some(function (x) { return norm(x) === k; });
  }
  function matchesQ(t, q) {
    return [t.title, t.cast, t.notes, t.recommended_by, t.where, (t.genres || []).join(' '), (t.tags || []).join(' '), t.years]
      .some(function (s) { return norm(s).indexOf(q) >= 0; });
  }
  // Every tag on the titles given, most used first, as [tag, count].
  function tagsOf(list) {
    var n = {}, shownAs = {};
    list.forEach(function (t) {
      (t.tags || []).forEach(function (x) { var k = norm(x); n[k] = (n[k] || 0) + 1; if (!shownAs[k]) { shownAs[k] = x; } });
    });
    return Object.keys(n).sort(function (a, b) { return n[b] - n[a] || a.localeCompare(b); })
      .map(function (k) { return [shownAs[k], n[k]]; });
  }

  /* ---- drawing ---- */

  function poster(t, cls) {
    var box = el('div', 'wl-poster' + (cls ? ' ' + cls : ''));
    var none = function () {
      box.textContent = '';
      box.classList.add('is-none');
      var hue = 0, s = t.title || '?';
      for (var i = 0; i < s.length; i++) { hue = (hue * 31 + s.charCodeAt(i)) % 360; }
      box.style.setProperty('--wl-hue', String(hue));
      var words = s.replace(/[^\p{L}\p{N} ]/gu, ' ').trim().split(/\s+/).filter(Boolean);
      var mark = el('span', 'wl-initials', (words[0] || '?').charAt(0) + (words[1] ? words[1].charAt(0) : ''));
      mark.setAttribute('aria-hidden', 'true');
      box.appendChild(mark);
      box.appendChild(el('span', 'wl-sr', 'No poster'));
    };
    if (t.poster) {
      // Step 202-07: the picture already loaded is moved into the new drawing rather than made again, so
      // a press never blanks or loads a poster. One picture can be in one place at a time.
      var key = (cls || '') + '|' + t.poster;
      var img = W.imgs[key];
      if (!img || img.dataset.drawn === String(W.drawN) || img.dataset.bad) {
        img = el('img');
        img.alt = 'Poster of ' + t.title;
        img.loading = 'lazy';
        img.decoding = 'async';
        img.addEventListener('error', function () { img.dataset.bad = '1'; });
        img.src = t.poster;
        W.imgs[key] = img;
      }
      img.dataset.drawn = String(W.drawN);
      img.onerror = none;
      if (img.dataset.bad) { none(); } else { box.appendChild(img); }
    } else { none(); }
    return box;
  }

  function progress(t, cls) {
    if (!serial(t) || !t.episodes) { return null; }
    var wrap = el('div', 'wl-progress' + (cls ? ' ' + cls : ''));
    var bar = el('div', 'wl-bar');
    bar.setAttribute('role', 'progressbar');
    bar.setAttribute('aria-valuemin', '0');
    bar.setAttribute('aria-valuemax', String(t.episodes));
    bar.setAttribute('aria-valuenow', String(t.episodes_seen));
    bar.setAttribute('aria-label', t.episodes_seen + ' of ' + t.episodes + ' episodes seen');
    var fill = el('span', 'wl-fill');
    fill.style.width = Math.round(100 * t.episodes_seen / t.episodes) + '%';
    bar.appendChild(fill);
    wrap.appendChild(bar);
    var words = t.episodes_seen + ' of ' + t.episodes + ' episodes seen';
    if (t.next && t.status === 'watching') { words = 'Next ' + epLabel(t.next) + ', ' + words; }
    wrap.appendChild(el('span', 'wl-progress-words', words));
    return wrap;
  }

  function statusMark(t) {
    var m = el('span', 'wl-status wl-status-' + t.status);
    var dot = el('span', 'wl-status-shape');
    dot.setAttribute('aria-hidden', 'true');
    m.appendChild(dot);
    m.appendChild(document.createTextNode(t.status_said || ''));
    return m;
  }

  // A rating as its number out of 10: "8/10", never stars to count.
  function score(r, who) {
    if (!r) { return null; }
    var s = el('span', 'wl-score');
    s.setAttribute('aria-label', (who || 'Your rating') + ': ' + r + ' out of 10');
    s.appendChild(el('span', 'wl-score-n', r));
    s.appendChild(el('span', 'wl-score-of', '/10'));
    return s;
  }

  // The one press a card offers: the next episode seen, a title on Up next watched, or one off it back on.
  function quick(t) {
    if (!onNext(t)) {
      var a = button('ctl small wl-quick wl-quick-again', '', function () { watchAgain(t); }, 'Watch ' + t.title + ' again');
      a.appendChild(icon(I.again, 14));
      a.appendChild(document.createTextNode('Watch again'));
      return a;
    }
    if (serial(t) && t.next) {
      // Step 202-05: one press on a card; all of it watched is the title page's Status.
      return button('ctl small wl-quick', 'Seen ' + epLabel(t.next), function () { stepOn(t); },
                    'Mark season ' + t.next.season + ', episode ' + t.next.episode + ' of ' + t.title + ' seen');
    }
    return button('ctl small wl-quick', 'Watched it', function () { doneWith(t); }, 'Mark ' + t.title + ' watched and take it off Up next');
  }

  function card(t) {
    var li = el('li', 'wl-card');
    li.dataset.number = String(t.number);
    var open = el('a', 'wl-open');
    open.href = href(t.number);
    open.addEventListener('click', function (e) {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) { return; }
      e.preventDefault();
      openDetail(t.number);
    });
    open.appendChild(poster(t));
    var text = el('span', 'wl-card-text');
    text.appendChild(el('span', 'wl-card-title', t.title));
    text.appendChild(el('span', 'wl-card-facts', facts(t) + (t.runtime ? ', ' + mins(t.runtime) + (serial(t) ? ' an episode' : '') : '')));
    var who = [];
    if (W.list === 'all' && !guest() && lists().length) { who.push('On ' + onWords(t)); }
    if (sharedOf(t)) { who.push('added by ' + (t.added_by_name || 'you')); }
    if (who.length) { text.appendChild(el('span', 'wl-card-who', who.join(', ').replace(/^./, function (x) { return x.toUpperCase(); }))); }
    open.appendChild(text);
    li.appendChild(open);
    if ((t.tags || []).length) { li.appendChild(tagChips(t.tags.slice(0, 3), t.tags.length - 3)); }
    var foot = el('div', 'wl-card-foot');
    var p = progress(t);
    if (p) { foot.appendChild(p); }
    var row = el('div', 'wl-card-row');
    if (!onNext(t)) {
      var said = el('span', 'wl-card-said');
      said.appendChild(score(t.my_rating) || el('span', 'wl-dim', 'Not rated'));
      said.appendChild(el('span', 'wl-dim', seenIt(t) ? 'watched' : 'not on Up next'));
      row.appendChild(said);
      (t.others || []).forEach(function (o) {
        row.appendChild(el('span', 'wl-dim wl-their', o.name + ': ' + (o.rating ? rated(o.rating) : 'not rated')));
      });
    } else {
      row.appendChild(statusMark(t));
      var sc = score(t.my_rating);
      if (sc) { row.appendChild(sc); }
      if (seenIt(t)) {
        var rw = el('span', 'wl-rewatch', 'Watched');
        rw.title = 'Watched, and on Up next to see again';
        row.appendChild(rw);
      }
    }
    var ca = el('div', 'wl-card-acts');
    var q = quick(t);
    if (q) { ca.appendChild(q); }
    var lb = listButton(t, 'icon');
    if (lb) { ca.appendChild(lb); }
    row.appendChild(ca);
    foot.appendChild(row);
    li.appendChild(foot);
    return li;
  }

  function headline() {
    var c = counts();
    var l = shownList();
    if (!c.all) {
      return l ? 'Nothing on ' + l.name + ' yet.' : W.list === '0' && items().length ? 'Nothing on My list yet.'
        : 'Your watch list is empty.';
    }
    return (l ? l.name + ': ' : W.list === '0' && lists().length ? 'My list: ' : '') + counted0(c);
  }
  function counted0(c) {
    var bits = [];
    if (c.watching) { bits.push(counted(c.watching, 'watching', 'watching')); }
    bits.push(counted(c.to_watch, 'to watch', 'to watch'));
    if (c.watched) { bits.push(counted(c.watched, 'watched', 'watched')); }
    return bits.join(', ').replace(/^./, function (x) { return x.toUpperCase(); }) + '.';
  }

  function drawTonight(into) {
    var all = tonight();
    var left = all.filter(function (t) { return W.skip.indexOf(t.number) < 0; });
    if (!left.length && all.length) { W.skip = []; left = all; }
    var sec = el('section', 'wl-tonight');
    sec.setAttribute('aria-labelledby', 'wlTonightH');
    var head = el('div', 'wl-tonight-head');
    var h = el('h4', 'wl-h', (shownList() && isShared(shownList().id)) || guest() ? 'Tonight, together' : 'Tonight');
    h.id = 'wlTonightH';
    head.appendChild(h);
    var times = el('div', 'wl-seg wl-times');
    times.setAttribute('role', 'group');
    times.setAttribute('aria-label', 'How long you have');
    TIMES.forEach(function (o) {
      var b = button('wl-seg-b', o[1], function () { W.minutes = o[0]; W.skip = []; draw(); });
      b.setAttribute('aria-pressed', W.minutes === o[0] ? 'true' : 'false');
      times.appendChild(b);
    });
    if (all.length || W.minutes) { head.appendChild(times); }
    sec.appendChild(head);
    var t = left[0];
    var longer = W.minutes ? inList().filter(function (x) {
      return onNext(x) && (!x.runtime || x.runtime > parseInt(W.minutes, 10));
    }).length : 0;
    if (longer && t) {
      var hid = el('p', 'wl-hint wl-hidden-note', counted(longer, 'title is', 'titles are') + ' left out: longer than ' + mins(parseInt(W.minutes, 10)) + ', or of a length not known.');
      var anyb = button('wl-inline', 'Show any length', function () { W.minutes = ''; draw(); });
      hid.appendChild(anyb);
      sec.appendChild(hid);
    }
    if (!t) {
      var none = el('div', 'wl-tonight-none');
      var c = counts();
      none.appendChild(el('p', 'wl-lede', !c.all ? 'Add a title and Tonight picks from your list.'
        : c.up_next ? 'Nothing left on your list is ' + mins(parseInt(W.minutes, 10)) + ' or shorter.'
          : 'Up next is empty: nothing on your list is waiting to be watched.'));
      if (W.minutes) {
        none.appendChild(help(button('ctl small', 'Any length', function () { W.minutes = ''; draw(); }), 'c-wl-any-length'));
      } else if (c.all) {
        none.appendChild(help(button('ctl small', 'Add a title', function () { startAdd(); }), 'c-wl-add-empty'));
      }
      sec.appendChild(none);
      into.appendChild(sec);
      return;
    }
    var pick = el('div', 'wl-pick');
    var po = el('a', 'wl-pick-poster');
    po.href = href(t.number);
    po.setAttribute('aria-label', 'Open ' + t.title);
    po.addEventListener('click', function (e) { e.preventDefault(); openDetail(t.number); });
    po.appendChild(poster(t));
    pick.appendChild(po);
    var body = el('div', 'wl-pick-body');
    var title = el('h5', 'wl-pick-title');
    var ta = el('a', '', t.title);
    ta.href = href(t.number);
    ta.addEventListener('click', function (e) { e.preventDefault(); openDetail(t.number); });
    title.appendChild(ta);
    body.appendChild(title);
    var meta = [facts(t)];
    if (t.runtime) { meta.push(mins(t.runtime) + (serial(t) ? ' an episode' : '')); }
    body.appendChild(el('p', 'wl-pick-facts', meta.join(', ')));
    body.appendChild(el('p', 'wl-pick-why', why(t, all)));
    var p = progress(t, 'is-wide');
    if (p) { body.appendChild(p); }
    var acts = el('div', 'wl-acts');
    var lead = W.detail ? 'ctl' : 'ctl wl-primary';
    if (serial(t) && t.next) {
      var main = help(button(lead, '', function () { stepOn(t); }), 'c-wl-tonight-done');
      main.appendChild(icon(I.check));
      main.appendChild(document.createTextNode('Seen ' + epWords(t.next)));
      main.setAttribute('aria-label', 'Mark season ' + t.next.season + ', episode ' + t.next.episode + ' seen');
      acts.appendChild(main);
    } else {
      var w = help(button(lead, '', function () { doneWith(t); }), 'c-wl-tonight-done');
      w.appendChild(icon(I.check));
      w.appendChild(document.createTextNode('Watched it'));
      w.setAttribute('aria-label', 'Mark ' + t.title + ' watched and take it off Up next');
      acts.appendChild(w);
    }
    var best = bestStream(t);
    if (best || t.where_url || t.links.where_find) {
      var go = el('a', 'ctl wl-ghost');
      go.href = best ? best.url : t.where_url || t.links.where_find;
      go.target = '_blank';
      go.rel = 'noopener';
      go.appendChild(icon(I.play));
      go.appendChild(document.createTextNode(best ? 'Open ' + best.service : t.where_url && t.where ? 'Open ' + t.where : 'Where to watch'));
      acts.appendChild(go);
    }
    var tl = listButton(t, 'ghost');
    if (tl) { acts.appendChild(tl); }
    if (left.length > 1) {
      var other = help(button('ctl wl-ghost', '', function () { W.skip.push(t.number); draw(); }), 'c-wl-something-else');
      other.appendChild(icon(I.shuffle));
      other.appendChild(document.createTextNode('Something else'));
      acts.appendChild(other);
    }
    body.appendChild(acts);
    pick.appendChild(body);
    var after = left.slice(1, 4);
    if (after.length) {
      var then = el('div', 'wl-then');
      then.appendChild(el('h5', 'wl-then-h', 'After that'));
      var ul = el('ol', 'wl-then-list');
      after.forEach(function (x) {
        var li = el('li');
        var a = el('a', 'wl-then-item');
        a.href = href(x.number);
        a.addEventListener('click', function (e) { e.preventDefault(); openDetail(x.number); });
        a.appendChild(poster(x, 'is-thumb'));
        var tx = el('span', 'wl-match-text');
        tx.appendChild(el('span', 'wl-then-title', x.title));
        var f = [];
        if (x.status === 'watching' && x.next) { f.push('next ' + epLabel(x.next)); }
        if (seenIt(x)) { f.push('seen before'); }
        if (x.runtime) { f.push(mins(x.runtime) + (serial(x) ? ' an episode' : '')); }
        if (x.where) { f.push(x.where); }
        tx.appendChild(el('span', 'wl-match-facts', f.join(', ') || (KIND[x.kind] || '')));
        a.appendChild(tx);
        li.appendChild(a);
        var xl = listButton(x, 'icon');
        if (xl) { li.appendChild(xl); }
        ul.appendChild(li);
      });
      then.appendChild(ul);
      pick.appendChild(then);
    }
    sec.appendChild(pick);
    into.appendChild(sec);
  }

  function select(label, value, options, change) {
    var wrap = el('label', 'wl-field wl-select');
    wrap.appendChild(el('span', 'wl-field-label', label));
    var s = el('select', 'wl-in');
    options.forEach(function (o) {
      var op = el('option', '', o[1]);
      op.value = o[0];
      if (o[0] === value) { op.selected = true; }
      s.appendChild(op);
    });
    s.addEventListener('change', function () { change(s.value); });
    wrap.appendChild(s);
    return wrap;
  }

  // A row of choices, each one press (step 202-05): Kind, Where, Tag and Sort in the Filter panel.
  function choices(label, value, options, change) {
    var g = el('div', 'wl-choices');
    g.setAttribute('role', 'group');
    g.setAttribute('aria-label', label);
    g.appendChild(el('span', 'wl-field-label', label));
    var row = el('div', 'wl-choice-row');
    options.forEach(function (o) {
      var b = button('wl-opt', '', function () { change(o[0]); });
      b.setAttribute('aria-pressed', o[0] === value ? 'true' : 'false');
      b.appendChild(el('span', '', o[1]));
      if (o[2]) { b.appendChild(el('span', 'wl-opt-n', o[2])); }
      row.appendChild(b);
    });
    g.appendChild(row);
    return g;
  }

  function drawList(into) {
    var c = counts();
    var nav = el('div', 'wl-tabs');
    nav.setAttribute('role', 'tablist');
    nav.setAttribute('aria-label', 'Which titles');
    [['next', 'Up next', c.up_next], ['watched', 'Watched', c.watched], ['all', 'All', c.all]]
      .forEach(function (v) {
        var b = button('wl-tab', '', function () { W.view = v[0]; W.sort = ''; draw(); });
        b.setAttribute('role', 'tab');
        b.setAttribute('aria-selected', W.view === v[0] ? 'true' : 'false');
        b.appendChild(document.createTextNode(v[1]));
        b.appendChild(el('span', 'wl-tab-n', v[2]));
        nav.appendChild(b);
      });
    var shelfHead = el('div', 'wl-shelf-head');
    shelfHead.appendChild(nav);
    into.appendChild(shelfHead);

    // Step 202-05: the search is always there; Kind, Where, Tag and Sort sit behind Filter, each a row of
    // choices that take one press, and every filter that is on shows as a chip with a cross.
    var tools = el('div', 'wl-tools');
    var sw = el('label', 'wl-field wl-search');
    sw.appendChild(el('span', 'wl-sr', 'Search the watch list'));
    sw.appendChild(icon(I.search));
    var si = el('input', 'wl-in');
    si.type = 'search';
    si.id = 'wlSearch';
    var bw = $('watchBody');
    si.placeholder = bw && bw.clientWidth <= 560 ? 'Search' : 'Search titles, people, notes, tags';
    si.value = W.q;
    si.autocomplete = 'off';
    si.addEventListener('input', function () { W.q = si.value; drawGrid(); });
    sw.appendChild(si);
    tools.appendChild(sw);
    var on = (W.kind ? 1 : 0) + (W.where ? 1 : 0) + (W.tag ? 1 : 0) + (W.sort ? 1 : 0);
    var fb = button('ctl wl-filter-b', '', function () {
      W.filters = !W.filters; draw();
      var fp = $('wlFilters');
      if (fp && fp.getBoundingClientRect().bottom > window.innerHeight) { fp.scrollIntoView({ block: 'nearest' }); }
    });
    fb.id = 'wlFilterB';
    fb.setAttribute('aria-expanded', W.filters ? 'true' : 'false');
    fb.setAttribute('aria-controls', 'wlFilters');
    fb.appendChild(icon(I.filter));
    fb.appendChild(document.createTextNode('Filter'));
    if (on) { fb.appendChild(el('span', 'wl-tab-n is-on', on)); }
    fb.setAttribute('aria-label', 'Filter and sort' + (on ? ', ' + on + ' on' : ''));
    tools.appendChild(fb);
    shelfHead.appendChild(tools);

    var services = {};
    inList().forEach(function (t) { services[t.where || '-'] = 1; });
    var wh = Object.keys(services).sort().map(function (k) { return [k, k === '-' ? 'Not said' : k]; });
    var tg = tagsOf(inList());
    if (W.filters) {
      var panel = el('div', 'wl-filters');
      panel.id = 'wlFilters';
      panel.appendChild(choices('Kind', W.kind, [['', 'Everything'], ['film', 'Films'], ['show', 'Shows and series']],
        function (v) { W.kind = v; draw(); }));
      if (wh.length > 1) {
        panel.appendChild(choices('Where', W.where, [['', 'Anywhere']].concat(wh), function (v) { W.where = v; draw(); }));
      }
      if (tg.length) {
        panel.appendChild(choices('Tag', W.tag, [['', 'Any tag']].concat(tg.map(function (x) { return [x[0], x[0], x[1]]; })),
          function (v) { W.tag = v; draw(); }));
      }
      panel.appendChild(choices('Sort', W.sort, SORTS[W.view], function (v) { W.sort = v; draw(); }));
      into.appendChild(panel);
    }
    var chips = [];
    if (W.kind) { chips.push([W.kind === 'film' ? 'Films' : 'Shows and series', function () { W.kind = ''; }]); }
    if (W.where) { chips.push([W.where === '-' ? 'Where: not said' : W.where, function () { W.where = ''; }]); }
    if (W.tag) { chips.push(['Tag: ' + W.tag, function () { W.tag = ''; }]); }
    if (W.sort) {
      var so = SORTS[W.view].filter(function (x) { return x[0] === W.sort; })[0];
      if (so) { chips.push(['Sorted: ' + so[1].toLowerCase(), function () { W.sort = ''; }]); }
    }
    if (chips.length && !W.filters) {
      var cr = el('ul', 'wl-chips');
      cr.setAttribute('aria-label', 'Filters that are on');
      chips.forEach(function (c) {
        var li = el('li');
        var b = button('wl-chip', '', function () { c[1](); draw(); }, 'Take off ' + c[0]);
        b.appendChild(el('span', '', c[0]));
        b.appendChild(icon(I.close, 14));
        li.appendChild(b);
        cr.appendChild(li);
      });
      into.appendChild(cr);
    }

    var grid = el('div', 'wl-grid-wrap');
    grid.id = 'wlGrid';
    into.appendChild(grid);
    drawGrid(grid);
  }

  /** @param {HTMLElement} [into] the grid's box, before it is on the page */
  function drawGrid(into) {
    var grid = into || $('wlGrid');
    if (!grid) { return; }
    grid.textContent = '';
    var list = shown();
    var filtered = W.q.trim() || W.kind || W.where || W.tag;
    // Searching Up next: a title off Up next is still there to watch again, so say where it is.
    var also = [];
    if (W.view === 'next' && (W.q.trim() || W.tag)) {
      var q = norm(W.q.trim());
      also = inList().filter(function (t) {
        return !onNext(t) && (!q || matchesQ(t, q)) && (!W.tag || hasTag(t, W.tag));
      });
    }
    function alsoNote() {
      if (!also.length) { return null; }
      var n = el('div', 'wl-also');
      n.appendChild(el('span', 'wl-hint', (also.length === 1 ? also[0].title + ' is' : counted(also.length, 'title', 'titles') + ' that match are') +
        ' not on Up next: in All, ready to watch again.'));
      n.appendChild(help(button('ctl small', also.length === 1 ? 'Show it' : 'Show them', function () { W.view = 'all'; W.sort = ''; draw(); }), 'c-wl-show-also'));
      return n;
    }
    if (!list.length) {
      var empty = el('div', 'wl-empty');
      if (filtered) {
        empty.appendChild(el('p', 'wl-lede', 'Nothing here matches.'));
        empty.appendChild(help(button('ctl small', 'Clear the search and filters', function () {
          W.q = ''; W.kind = ''; W.where = ''; W.tag = ''; draw();
        }), 'c-wl-clear-filters'));
        var an = alsoNote();
        if (an) { empty.appendChild(an); }
      } else if (W.view === 'watched') {
        empty.appendChild(el('p', 'wl-lede', 'Nothing watched yet. A title comes here when you turn Watched on, a show when its last episode is seen.'));
      } else {
        empty.appendChild(el('p', 'wl-lede', counts().all ? 'Up next is empty: nothing is waiting to be watched.'
          : 'Nothing on your list yet.'));
        empty.appendChild(help(button('ctl small', 'Add a title', function () { startAdd(); }), 'c-wl-add-empty'));
      }
      grid.appendChild(empty);
      return;
    }
    if (filtered) {
      grid.appendChild(el('p', 'wl-found', counted(list.length, 'title', 'titles') + ' found'));
      var an2 = alsoNote();
      if (an2) { grid.appendChild(an2); }
    }
    var ul = el('ul', 'wl-grid');
    list.forEach(function (t) { ul.appendChild(card(t)); });
    grid.appendChild(ul);
  }


  /* ---- lists, and the people on them ---- */

  function initials(name) {
    var words = String(name || '?').replace(/@.*$/, '').replace(/[^\p{L}\p{N} ]/gu, ' ').trim().split(/\s+/).filter(Boolean);
    return ((words[0] || '?').charAt(0) + (words[1] ? words[1].charAt(0) : '')).toUpperCase();
  }
  function face(name, cls) {
    var f = el('span', 'wl-face' + (cls ? ' ' + cls : ''), initials(name));
    f.setAttribute('aria-hidden', 'true');
    return f;
  }

  // All, My list and each shared list, with what is left to watch on each. Only once a list is shared.
  // Step 202-05: one strip, always there for the owner: All lists, My list, each list, then New list.
  // It never wraps; it scrolls inside itself, with a fade at the edge that has more.
  function drawLists(into) {
    if (host().guest) { return; }
    var wrap = el('div', 'wl-strip');
    var row = el('div', 'wl-lists');
    row.setAttribute('role', 'group');
    row.setAttribute('aria-label', 'Which list');
    // The person's own lists, even while a list another Rouh shares is shown (step 202-10).
    var mine = own(), myItems = mine.items || [], myLists = mine.lists || [], aways = awayLists();
    var none = !myLists.length && !aways.length;
    var opts = none ? [] : [['all', 'All lists', myItems]];
    opts.push(['0', 'My list', myItems.filter(function (t) { return t.my_list !== false; })]);
    myLists.forEach(function (l) {
      opts.push([String(l.id), l.name, myItems.filter(function (t) { return onList(t, String(l.id)); }), l]);
    });
    // Step 202-10: lists shared in from another Rouh come right after My list, so a phone shows them.
    var awayAt = none ? 1 : 2;
    opts.forEach(function (o, n) {
      if (n === awayAt) { aways.forEach(drawAway); }
      var c = countOf(o[2]);
      var b = button('wl-list-b', '', function () { pickList(o[0]); });
      var on = !W.away && (none ? o[0] === '0' : W.list === o[0]);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      if (o[3] && o[3].people && o[3].people.length) {
        var sh = icon(I.people, 14);
        sh.setAttribute('aria-hidden', 'true');
        b.appendChild(sh);
      }
      b.appendChild(el('span', 'wl-list-name', o[1]));
      b.appendChild(el('span', 'wl-tab-n', c.all));
      b.setAttribute('aria-label', o[1] + ', ' + counted(c.all, 'title', 'titles') + (o[3] && o[3].people.length ? ', shared' : ''));
      row.appendChild(b);
    });
    // Step 202-10: each list another person's Rouh shares with this one, after the person's own, named
    // with who keeps it; New until it has been opened once.
    if (opts.length <= awayAt) { aways.forEach(drawAway); }
    function drawAway(a) {
      var b = button('wl-list-b wl-list-away', '', function () { pickList('a' + a.id); });
      b.setAttribute('aria-pressed', String(W.away) === String(a.id) ? 'true' : 'false');
      var sh = icon(I.people, 14);
      sh.setAttribute('aria-hidden', 'true');
      b.appendChild(sh);
      b.appendChild(el('span', 'wl-list-name', a.name));
      b.appendChild(el('span', 'wl-list-from', a.owner_name));
      var n = String(W.away) === String(a.id) && W.data ? items().length : a.titles;
      if (a.new && String(W.away) !== String(a.id)) { b.appendChild(el('span', 'wl-list-newb', 'New')); }
      else if (n != null) { b.appendChild(el('span', 'wl-tab-n', n)); }
      b.setAttribute('aria-label', a.name + ', shared by ' + a.owner_name + ' from their Rouh' +
        (a.new ? ', new' : n != null ? ', ' + counted(n, 'title', 'titles') : ''));
      row.appendChild(b);
    }
    var nl = button('wl-list-b wl-list-new', '', function () { openSheet('list'); });
    nl.id = 'wlNewList';
    nl.setAttribute('aria-haspopup', 'dialog');
    nl.appendChild(icon(I.plus, 14));
    nl.appendChild(el('span', 'wl-list-name', 'New list'));
    var line = el('div', 'wl-strip-line' + (none ? '' : ' has-lists'));
    wrap.appendChild(row);
    line.appendChild(wrap);
    line.appendChild(nl);
    if (!none && W.list === 'all' && !W.away) {
      // Every list at once: Share a list sits on this row, so no line of its own is needed.
      var sa = button('wl-list-b wl-list-new', '', function () { openSheet('new'); });
      sa.id = 'wlShareBtn';
      sa.setAttribute('aria-haspopup', 'dialog');
      sa.appendChild(icon(I.people, 14));
      sa.appendChild(el('span', 'wl-list-name', 'Share a list'));
      line.appendChild(sa);
    }
    into.appendChild(line);
    // The fade says there is more to the side; it goes once the strip is scrolled to that end.
    var edge = function () {
      wrap.classList.toggle('has-more-right', row.scrollLeft + row.clientWidth < row.scrollWidth - 2);
      wrap.classList.toggle('has-more-left', row.scrollLeft > 2);
    };
    row.addEventListener('scroll', edge, { passive: true });
    requestAnimationFrame(function () {
      var on = row.querySelector('[aria-pressed="true"]');
      if (on && (on.offsetLeft + on.offsetWidth > row.scrollLeft + row.clientWidth - 56 || (row.scrollLeft > 2 && on.offsetLeft < row.scrollLeft + 56))) {
        row.scrollLeft = Math.max(0, on.offsetLeft - 60);
      }
      edge();
    });
  }

  // Step 202-10: a list another person's Rouh shared with this one and not opened yet, said once above the strip,
  // so it is seen without scrolling the strip on a phone; one press opens it.
  function drawArrived(into) {
    if (host().guest || W.away) { return; }
    awayLists().filter(function (a) { return a.new; }).slice(0, 2).forEach(function (a) {
      var row = el('div', 'wl-arrived');
      row.setAttribute('role', 'status');
      row.appendChild(icon(I.people, 16));
      var tx = el('p', 'wl-arrived-text');
      tx.appendChild(el('strong', '', a.owner_name));
      tx.appendChild(document.createTextNode(' shared the list '));
      tx.appendChild(el('strong', '', a.name));
      tx.appendChild(document.createTextNode(' with you from their Rouh.'));
      row.appendChild(tx);
      var b = button('ctl small wl-arrived-b', 'Open it', function () { pickList('a' + a.id); }, 'Open ' + a.name);
      row.appendChild(b);
      into.appendChild(row);
    });
  }

  // Who is on the list shown: you, and each person, joined or only invited.
  function drawPeople(into) {
    var l = guest() ? (lists()[0] || null) : shownList();
    var row = el('div', 'wl-people');
    if (!l) {
      // My list, or every list at once (step 202-05): who sees it, and Share a list from here.
      var others = lists().length || awayLists().length;
      if (guest() || !items().length || (W.list === 'all' && others)) { return; }
      var mine = el('p', 'wl-person wl-only');
      var mineAll = W.list === 'all' && others;
      mine.appendChild(el('span', 'wl-person-name', mineAll ? 'Every list at once' : 'Only you see My list'));
      row.appendChild(mine);
      if (!mineAll) { row.appendChild(pickButton('0')); }
      var sa = button('ctl small wl-people-b', '', function () { openSheet('new'); });
      sa.id = 'wlShareBtn';
      sa.setAttribute('aria-haspopup', 'dialog');
      sa.appendChild(icon(I.people, 14));
      sa.appendChild(document.createTextNode('Share a list'));
      row.appendChild(sa);
      into.appendChild(row);
      return;
    }
    if (!guest() && !l.people.length) {
      // A list of his own (step 202-04): nobody else sees it until he shares it.
      var only = el('p', 'wl-person wl-only');
      only.appendChild(el('span', 'wl-person-name', 'Only you'));
      only.appendChild(el('span', 'wl-dim', 'nobody else sees this list'));
      row.appendChild(only);
      var ra = el('div', 'wl-acts');
      ra.appendChild(pickButton(String(l.id)));
      var shb = help(button('ctl small wl-people-b', '', function () { openSheet('people', l.id); }), 'c-wl-share-this');
      shb.setAttribute('aria-haspopup', 'dialog');
      shb.appendChild(icon(I.people, 14));
      shb.appendChild(document.createTextNode('Share this list'));
      ra.appendChild(shb);
      var rd = help(button('ctl small wl-ghost', 'Rename or delete', function () { openSheet('manage', l.id); }), 'c-wl-rename-delete');
      rd.setAttribute('aria-haspopup', 'dialog');
      ra.appendChild(rd);
      row.appendChild(ra);
      into.appendChild(row);
      return;
    }
    var ul = el('ul', 'wl-people-list');
    ul.setAttribute('aria-label', 'On this list');
    var all = [{ name: 'You', you: true, joined: true }];
    if (guest()) { all.push({ name: l.owner_name, joined: true, owner: true }); }
    var aw = W.away ? awayById(W.away) : null;
    l.people.forEach(function (p) { if (!p.you) { all.push(p); } });
    var most = 4;
    all.slice(0, most).forEach(function (p) {
      var li = el('li', 'wl-person' + (p.joined ? '' : ' is-invited'));
      li.appendChild(face(p.name || p.email));
      var label = p.name || p.email;
      li.appendChild(el('span', 'wl-person-name', label));
      if (p.owner) { li.appendChild(el('span', 'wl-dim', aw ? 'keeps it in their Rouh' : 'shared it')); }
      else if (p.rouh && !p.you) { li.appendChild(el('span', 'wl-dim', (p.joined ? 'in their Rouh, ' : 'sent to their Rouh, ') + p.rouh)); }
      else if (!p.joined) { li.appendChild(el('span', 'wl-dim', 'invited, not opened yet')); }
      ul.appendChild(li);
    });
    if (all.length > most) { ul.appendChild(el('li', 'wl-person wl-dim', '+' + (all.length - most) + ' more')); }
    row.appendChild(ul);
    if (W.away && W.data && W.data.offline) {
      // Step 202-10: the keeper's Rouh is off; the list as it was last read, and nothing can change until it answers.
      var off = el('p', 'wl-hint wl-offline', W.data.offline);
      off.setAttribute('role', 'status');
      row.appendChild(off);
    } else if (guest() && W.data && W.data.read_only) {
      row.appendChild(el('p', 'wl-hint wl-lookonly', 'View only: ' + (l.owner_name || 'its owner') + ' keeps this list, so nothing here can be changed.'));
    }
    if (guest() && !W.leaving) {
      row.appendChild(help(button('ctl small wl-people-b', 'Leave this list', function () { W.leaving = true; draw(); }), 'c-wl-leave'));
    }
    if (!guest()) {
      row.appendChild(pickButton(String(l.id)));
      var b = help(button('ctl small wl-people-b', 'People and invites', function () { openSheet('people', l.id); }), 'c-wl-people');
      b.setAttribute('aria-haspopup', 'dialog');
      row.appendChild(b);
      // Step 202-11: the name and Delete live here, not on the share settings.
      var rd2 = help(button('ctl small wl-ghost', 'Rename or delete', function () { openSheet('manage', l.id); }), 'c-wl-rename-delete');
      rd2.setAttribute('aria-haspopup', 'dialog');
      row.appendChild(rd2);
    }
    into.appendChild(row);
    drawLeave(into);
  }

  /* ---- the Share a list and People sheet (the owner's) ---- */

  function openSheet(mode, id, from) {
    W.sheet = { mode: mode, id: id || 0, said: '', link: '', busy: false, confirmStop: false, q: '', from: from || null,
                email: '', name: '', listName: '', named: false, role: 'edit', letter: false, whyWho: '', bring: {},
                who: '', picked: null, closePeople: null };
    draw();
    var f = $('wlSheetFirst') || document.querySelector('#wlSheet [data-first]');
    if (f) { f.focus(); }
  }
  function closeSheet() {
    var from = W.sheet && W.sheet.from;
    W.sheet = null;
    draw();
    var b = (from && document.querySelector('[data-k="' + from + '"]')) || $('wlShareBtn') || $('wlNewList') || document.querySelector('.wl-people-b');
    if (b) { b.focus(); }
  }

  function field(label, input) {
    var f = el('label', 'wl-field');
    f.appendChild(el('span', 'wl-field-label', label));
    f.appendChild(input);
    return f;
  }
  function textInput(id, type, value, placeholder, onInput) {
    var i = el('input', 'wl-in');
    i.id = id; i.type = type; i.value = value || ''; i.autocomplete = 'off';
    if (placeholder) { i.placeholder = placeholder; }
    i.addEventListener('input', function () { onInput(i.value); });
    return i;
  }
  function roleChoice(S) {
    var fs = el('fieldset', 'wl-choice');
    fs.appendChild(el('legend', 'wl-field-label', 'They can'));
    [['edit', 'View and edit', 'Add titles, tick episodes, rate and note'], ['view', 'View only', 'See the list and Tonight, change nothing']]
      .forEach(function (o) {
        var lab = el('label', 'wl-radio');
        var r = el('input');
        r.type = 'radio'; r.name = 'wlRole'; r.value = o[0]; r.checked = S.role === o[0];
        r.addEventListener('change', function () { S.role = o[0]; });
        lab.appendChild(r);
        var tx = el('span', 'wl-radio-text');
        tx.appendChild(el('span', 'wl-radio-name', o[1]));
        tx.appendChild(el('span', 'wl-dim', o[2]));
        lab.appendChild(tx);
        fs.appendChild(lab);
      });
    return fs;
  }
  // Step 202-10: whether the person typed has their own Rouh, connected to this one; then the list goes
  // straight into it, with no link and no email, and the letter box steps aside.
  function rouhLineEl() {
    var p = el('p', 'wl-hint wl-rouh-line');
    p.setAttribute('aria-live', 'polite');
    p.hidden = true;
    return p;
  }
  function rouhCheck(S, line, letter, go) {
    var email = S.email.trim().toLowerCase();
    var show = function () {
      var r = S.rouh && S.rouhFor === email ? S.rouh : null;
      line.textContent = '';
      if (r) {
        line.appendChild(icon(I.people, 14));
        line.appendChild(document.createTextNode((S.name.trim() || 'They') + (S.name.trim() ? ' has' : ' have') + ' a Rouh of their own, ' + r.name +
          ', connected to yours. The list goes straight into their Watch list: no link, no email.'));
      }
      line.hidden = !r;
      if (letter) { letter.hidden = !!r; }
      if (go && !S.busy) { go.textContent = r ? 'Share with their Rouh' : 'Make the invite'; }
    };
    clearTimeout(S.rouhT);
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) { S.rouh = null; S.rouhFor = ''; show(); return; }
    show();
    if (S.rouhFor === email) { return; }
    S.rouhT = setTimeout(function () {
      ask(api('/rouh-for?email=' + encodeURIComponent(email))).then(function (j) {
        S.rouh = (j && j.rouh) || null; S.rouhFor = email;
        if (W.sheet === S) { show(); }
      }).catch(function () { S.rouh = null; S.rouhFor = email; });
    }, 150);
  }
  // Step 202-11 (Petar: "They will receive an invitation email"): inviting someone always emails them the
  // invite; there is no box to untick. The line steps aside when the list goes straight into their own Rouh.
  function letterBox() {
    var p = el('p', 'wl-hint wl-letter-line');
    p.appendChild(icon(I.mail, 14));
    p.appendChild(document.createTextNode('They will receive an invitation email.'));
    return p;
  }

  // What became of an invite: the sentence, and the link to copy whatever happened to the letter.
  function drawSaid(box, S) {
    if (!S.said) { return; }
    var said = el('div', 'wl-said');
    said.setAttribute('role', 'status');
    said.appendChild(el('p', 'wl-said-text', S.said));
    if (S.link) {
      var row = el('div', 'wl-link-row');
      var inp = el('input', 'wl-in wl-link');
      inp.readOnly = true; inp.value = S.link; inp.id = 'wlInviteLink';
      inp.setAttribute('aria-label', 'Their link');
      row.appendChild(inp);
      row.appendChild(help(button('ctl small', 'Copy the link', function () { copy(S.link); }), 'c-wl-copy-link'));
      said.appendChild(row);
    }
    box.appendChild(said);
  }
  function copy(text) {
    var done = function () { toast('The link is copied.'); };
    // Where the browser keeps the clipboard from the page (an address without https), copy the old way;
    // if even that is refused, select the link where it is shown, so only the phone's own Copy is left.
    var fallback = function () {
      var ok = false;
      var t = el('textarea');
      t.value = text; t.setAttribute('readonly', ''); t.style.position = 'fixed'; t.style.opacity = '0';
      document.body.appendChild(t);
      t.select();
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      t.remove();
      if (ok) { done(); return; }
      var shown = Array.prototype.find.call(document.querySelectorAll('#watchView input'), function (i) { return i.value === text; });
      if (shown) { shown.focus(); shown.select(); }
      toast(shown ? 'It could not be copied by itself: the link is selected, so press Copy.' : 'It could not be copied by itself: select the link and copy it.');
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, fallback);
    } else { fallback(); }
  }

  // The person box (step 202-08): one box that searches his own contacts as he types (name, email,
  // face, from his iCloud cards, `GET /api/watch/people`); a pick fills their email and name. An email
  // nobody's card holds still works: "Invite <address>" sits under the matches, and a Name box opens.
  var EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  function avatar(p) {
    if (!p.photo) { return face(p.name || p.email); }
    var f = el('span', 'wl-face has-photo');
    f.setAttribute('aria-hidden', 'true');
    var img = el('img');
    img.alt = ''; img.src = p.photo; img.loading = 'lazy';
    img.addEventListener('error', function () { f.replaceWith(face(p.name || p.email)); });
    f.appendChild(img);
    return f;
  }
  function personBox(S, changed) {
    var wrap = el('div', 'wl-who');
    var timer = 0, asked = 0, rows = [], active = -1;
    var known = W.peopleKnown;  // false once Rouh said no contacts are kept here

    function pick(p) {
      S.picked = p; S.email = p.email; S.name = p.name && p.name !== p.email ? p.name : ''; S.who = ''; S.whyWho = '';
      S.said = ''; paint(); changed();
      var c = $('wlWhoChange');
      if (c) { c.focus(); }
    }
    function paint() {
      wrap.textContent = '';
      S.closePeople = null;
      if (S.picked) {
        wrap.appendChild(el('span', 'wl-field-label', 'Who'));
        var card = el('div', 'wl-who-picked');
        card.appendChild(avatar(S.picked));
        var tx = el('span', 'wl-sheet-who');
        tx.appendChild(el('span', 'wl-person-name', S.picked.name || S.picked.email));
        tx.appendChild(el('span', 'wl-dim', S.picked.name && S.picked.name !== S.picked.email ? S.picked.email : 'not in your contacts'));
        card.appendChild(tx);
        var ch = button('ctl small', 'Change', function () {
          S.who = S.picked.contact ? S.picked.name : S.picked.email;
          S.picked = null; S.email = ''; S.name = ''; paint(); changed();
          var i = $('wlSheetFirst');
          if (i) { i.focus(); i.select(); search(i.value); }
        }, 'Change who it is shared with');
        ch.id = 'wlWhoChange';
        card.appendChild(ch);
        wrap.appendChild(card);
        if (!S.picked.contact) {
          wrap.appendChild(field('Their name (optional)', textInput('wlInvName', 'text', S.name, 'What you call them',
            function (v) { S.name = v; changed(); })));
        }
        return;
      }
      var lab = el('label', 'wl-field-label', known === false ? 'Their email' : 'Who');
      lab.htmlFor = 'wlSheetFirst';
      wrap.appendChild(lab);
      var inp = el('input', 'wl-in');
      inp.id = 'wlSheetFirst'; inp.type = 'text'; inp.value = S.who; inp.autocomplete = 'off';
      inp.setAttribute('autocapitalize', 'off'); inp.spellcheck = false;
      inp.placeholder = known === false ? 'name@example.com' : 'A name from your contacts, or an email';
      inp.setAttribute('role', 'combobox');
      inp.setAttribute('aria-autocomplete', 'list');
      inp.setAttribute('aria-expanded', 'false');
      inp.setAttribute('aria-controls', 'wlWhoList');
      wrap.appendChild(inp);
      var list = el('ul', 'wl-who-list');
      list.id = 'wlWhoList';
      list.setAttribute('role', 'listbox');
      list.setAttribute('aria-label', 'People from your contacts');
      list.hidden = true;
      wrap.appendChild(list);
      var note = el('p', 'wl-hint wl-who-note');
      note.setAttribute('aria-live', 'polite');
      wrap.appendChild(note);

      function show() {
        list.textContent = '';
        var typed = inp.value.trim();
        var opts = rows.slice();
        if (EMAIL.test(typed) && !opts.some(function (p) { return p.email.toLowerCase() === typed.toLowerCase(); })) {
          opts.push({ email: typed, name: '', fresh: true });
        }
        opts.forEach(function (p, n) {
          var li = el('li', 'wl-who-opt' + (n === active ? ' is-active' : '') + (p.fresh ? ' is-fresh' : ''));
          li.id = 'wlWhoOpt' + n;
          li.setAttribute('role', 'option');
          li.setAttribute('aria-selected', n === active ? 'true' : 'false');
          if (p.fresh) {
            var plus = el('span', 'wl-face');
            plus.setAttribute('aria-hidden', 'true');
            plus.appendChild(icon(I.plus, 14));
            li.appendChild(plus);
          } else {
            li.appendChild(avatar(p));
          }
          var tx = el('span', 'wl-sheet-who');
          tx.appendChild(el('span', 'wl-person-name', p.fresh ? 'Invite ' + p.email : p.name));
          tx.appendChild(el('span', 'wl-dim', p.fresh ? 'Not in your contacts' :
            p.email + (p.label ? ', ' + p.label : '') + (p.organisation ? ' · ' + p.organisation : '') +
            (p.rouh ? ', has a Rouh' : '')));
          li.appendChild(tx);
          // mousedown, not click: the box keeps focus until the pick is made.
          li.addEventListener('mousedown', function (e) { e.preventDefault(); choose(p); });
          list.appendChild(li);
        });
        var open = opts.length > 0;
        list.hidden = !open;
        inp.setAttribute('aria-expanded', open ? 'true' : 'false');
        if (active >= 0 && opts[active]) { inp.setAttribute('aria-activedescendant', 'wlWhoOpt' + active); }
        else { inp.removeAttribute('aria-activedescendant'); }
        var gone = typed.length >= 2 && !rows.length && known !== false;
        note.textContent = gone && !EMAIL.test(typed) ? 'Nobody in your contacts matches "' + typed + '". Write their email to invite them.' :
          known === false && !typed ? 'Your contacts are not connected to Rouh, so write their email.' : '';
        // What Make the invite found missing stays under the box until the person types again.
        if (S.whyWho) { note.textContent = S.whyWho; }
        note.hidden = !note.textContent;
        note.classList.toggle('is-wrong', !!S.whyWho);
        if (S.whyWho) { inp.setAttribute('aria-invalid', 'true'); } else { inp.removeAttribute('aria-invalid'); }
        S.closePeople = open ? function () { rows = []; active = -1; list.hidden = true; inp.setAttribute('aria-expanded', 'false'); S.closePeople = null; } : null;
        wrap._opts = opts;
      }
      function choose(p) {
        pick(p.fresh ? { email: p.email, name: '', photo: '', contact: false }
                     : { email: p.email, name: p.name, photo: p.photo, contact: true, id: p.id });
      }
      function search(q) {
        q = q.trim();
        clearTimeout(timer);
        if (q.length < 2 || known === false) { rows = []; active = -1; show(); return; }
        timer = setTimeout(function () {
          var n = ++asked;
          ask(api('/people?q=' + encodeURIComponent(q))).then(function (j) {
            if (n !== asked) { return; }
            if (j.contacts === false) { known = W.peopleKnown = false; }
            rows = j.people || []; active = rows.length ? 0 : (EMAIL.test(inp.value.trim()) ? 0 : -1);
            show();
          }).catch(function () { if (n === asked) { rows = []; active = EMAIL.test(inp.value.trim()) ? 0 : -1; show(); } });
        }, 160);
      }
      inp.addEventListener('input', function () {
        S.who = inp.value; S.whyWho = '';
        // Typed and not picked: an address counts as it is, so Make the invite still works.
        S.email = EMAIL.test(inp.value.trim()) ? inp.value.trim() : ''; S.name = '';
        active = EMAIL.test(inp.value.trim()) && !rows.length ? 0 : active;
        changed();
        show();
        search(inp.value);
      });
      inp.addEventListener('keydown', function (e) {
        var opts = wrap._opts || [];
        if (e.key === 'ArrowDown' && opts.length) { e.preventDefault(); active = (active + 1) % opts.length; show(); }
        else if (e.key === 'ArrowUp' && opts.length) { e.preventDefault(); active = (active - 1 + opts.length) % opts.length; show(); }
        else if (e.key === 'Enter' && !list.hidden && opts[active]) { e.preventDefault(); choose(opts[active]); }
      });
      inp.addEventListener('blur', function () { setTimeout(function () { if (S.closePeople && document.activeElement !== inp) { S.closePeople(); } }, 120); });
      inp.addEventListener('focus', function () { if (inp.value.trim().length >= 2) { search(inp.value); } });
      show();
      // A Rouh with no contacts kept (a new install, as a rule): ask once, as the box opens, so it says
      // from the start that it takes an email, not only after a name typed there found nobody.
      if (known === undefined) {
        ask(api('/people?q=')).then(function (j) {
          if (j.contacts !== false || known === false) { return; }
          known = W.peopleKnown = false;
          lab.textContent = 'Their email';
          inp.placeholder = 'name@example.com';
          show();
        }).catch(function () {});
      }
    }
    paint();
    return wrap;
  }
  // Make the invite with nobody picked: say what is missing in words.
  function whoMissing(S) {
    if (S.email.trim()) { return ''; }
    return S.who.trim() ? (W.peopleKnown === false ? 'That is not an email address. Write their whole address, like name@example.com.'
                                                   : 'Pick someone from your contacts, or write their whole email, first.')
                        : W.peopleKnown === false ? 'Write their email address first.' : 'Write a name from your contacts, or their email, first.';
  }

  function invite(S, id) {
    var email = S.email.trim();
    if (!email) {
      // Said right under the box it is about, where the person is looking, as well as by the button.
      S.said = S.whyWho = whoMissing(S); S.link = ''; draw();
      var f = $('wlSheetFirst');
      if (f) { f.focus(); }
      return;
    }
    S.busy = true; draw();
    var toRouh = !!(S.rouh && S.rouhFor === email);
    var body = { email: email, name: S.name.trim(), role: S.role, notify: !toRouh };
    var url = id ? api('/lists/' + id + '/invite') : api('/lists/new');
    if (!id) {
      body.list_name = (S.listName || defaultName(S)).trim();
      body.titles = Object.keys(S.bring).filter(function (k) { return S.bring[k]; }).map(Number);
    }
    ask(url, body).then(function (j) {
      W.data = j.data || W.data;
      S.busy = false; S.said = j.said; S.link = j.link || '';
      if (!id && j.list) { S.mode = 'people'; S.id = j.list.id; W.list = String(j.list.id); remember(W.list); }
      S.email = ''; S.name = ''; S.who = ''; S.picked = null; S.letter = false; S.rouh = null; S.rouhFor = '';
      draw();
    }).catch(function (e) { S.busy = false; S.said = e.message; S.link = ''; draw(); });
  }
  function defaultName(S) {
    var me = (W.data && W.data.me && W.data.me.name) || 'Me';
    var them = (S.name || S.email.replace(/@.*$/, '')).trim().split(/\s+/)[0];
    return them ? me + ' and ' + them.charAt(0).toUpperCase() + them.slice(1) : me + "'s shared list";
  }

  function drawSheet(view) {
    var S = W.sheet;
    var old = $('wlSheet');
    var oldScroll = old ? old.scrollTop : 0;
    var oldRows = $('wlPickRows');
    var rowsScroll = oldRows ? oldRows.scrollTop : 0;
    if (old) { old.remove(); }
    if (!S || !W.data) { return; }
    var back = el('div', 'wl-sheet-back');
    back.id = 'wlSheet';
    back.addEventListener('mousedown', function (e) { if (e.target === back) { closeSheet(); } });
    var box = el('section', 'wl-sheet');
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-labelledby', 'wlSheetH');
    var top = el('div', 'wl-add-top');
    var l = S.mode === 'people' || S.mode === 'manage' ? listById(S.id) : null;
    var tt = S.mode === 'title' ? find(S.id) : null;
    if ((S.mode === 'title' && !tt) || (S.mode === 'pick' && S.id !== '0' && !listById(S.id))) { W.sheet = null; return; }
    var h = el('h4', 'wl-h', S.mode === 'manage' && l ? 'Rename or delete ' + l.name : l ? l.name : S.mode === 'list' ? 'New list' : S.mode === 'title' ? 'Lists for ' + tt.title
      : S.mode === 'pick' ? 'Titles on ' + listName(S.id === '0' ? 0 : parseInt(S.id, 10)) : 'Share a list');
    h.id = 'wlSheetH';
    top.appendChild(h);
    var x = button('wl-toast-x', '', closeSheet, 'Close');
    x.appendChild(icon(I.close, 16));
    top.appendChild(x);
    box.appendChild(top);

    if (S.mode === 'title' || S.mode === 'pick') {
      box.classList.add('is-picker');
      if (S.err) { var er = el('p', 'wl-error', S.err); er.setAttribute('role', 'alert'); box.appendChild(er); }
      if (S.mode === 'title') { drawTitleLists(box, S, tt); } else { drawPickTitles(box, S); }
      back.appendChild(box); view.appendChild(back);
      back.scrollTop = oldScroll;
      var nr = $('wlPickRows');
      if (nr) { nr.scrollTop = rowsScroll; }
      return;
    }

    if (S.mode === 'manage') {
      if (!l) { W.sheet = null; return; }
      drawManage(box, S, l);
      back.appendChild(box); view.appendChild(back);
      return;
    }

    if (S.mode === 'list') {
      drawNewList(box, S);
      back.appendChild(box); view.appendChild(back);
      return;
    }

    // Step 202-10: with no rouh.land sharing here, a person whose own Rouh is connected to this one can still get a list.
    if (W.data.can_share && !W.data.rouh_peers && (S.mode === 'new' || (l && !l.people.length))) {
      box.appendChild(el('p', 'wl-lede', W.data.can_share));
      if (l) { drawListTail(box, S, l); }
      back.appendChild(box); view.appendChild(back);
      return;
    }

    if (S.mode === 'new') {
      box.appendChild(el('p', 'wl-hint', W.data.can_share
        ? 'A list you keep with someone whose own Rouh is connected to yours: it goes straight into their Watch list. Anyone else cannot get one from here yet: ' + W.data.can_share
        : 'A list you keep with someone. If their own Rouh is connected to yours, it goes straight into their Watch list; anyone else opens it with a rouh.land sign-in, from the email or the link. Nothing else of yours opens to them.'));
      var form = el('form', 'wl-sheet-form');
      form.appendChild(personBox(S, function () { nameHint(); check(); }));
      // Step 202-10: whether the person picked or typed has their own Rouh, connected to this one.
      var rl = rouhLineEl();
      form.appendChild(rl);
      var ln = textInput('wlListName', 'text', S.listName || defaultName(S), '', function (v) { S.listName = v; S.named = true; });
      form.appendChild(field('Name of the list', ln));
      function nameHint() { if (!S.named) { ln.value = defaultName(S); S.listName = ''; } }
      form.appendChild(roleChoice(S));
      var bb = bringBox(S);
      if (bb) { form.appendChild(bb); }
      var lb = letterBox(S);
      form.appendChild(lb);
      var acts = el('div', 'wl-acts');
      var go = help(el('button', 'ctl wl-primary', S.busy ? 'Making the invite...' : 'Make the invite'), 'c-wl-invite-go');
      go.type = 'submit'; go.disabled = S.busy;
      var check = function () { rouhCheck(S, rl, lb, go); };
      check();
      acts.appendChild(go);
      acts.appendChild(help(button('ctl small', 'Cancel', closeSheet), 'c-wl-sheet-cancel'));
      form.appendChild(acts);
      form.addEventListener('submit', function (e) { e.preventDefault(); invite(S, 0); });
      box.appendChild(form);
      drawSaid(box, S);
      back.appendChild(box); view.appendChild(back);
      return;
    }

    if (!l) { W.sheet = null; return; }
    drawSaid(box, S);
    var ppl = el('ul', 'wl-sheet-people');
    ppl.setAttribute('aria-label', 'People on ' + l.name);
    var me = el('li', 'wl-sheet-person');
    me.appendChild(face('You'));
    var mt = el('span', 'wl-sheet-who');
    mt.appendChild(el('span', 'wl-person-name', 'You'));
    mt.appendChild(el('span', 'wl-dim', 'made the list'));
    me.appendChild(mt);
    ppl.appendChild(me);
    l.people.forEach(function (p) {
      var li = el('li', 'wl-sheet-person');
      li.appendChild(face(p.name || p.email));
      var tx = el('span', 'wl-sheet-who');
      tx.appendChild(el('span', 'wl-person-name', p.name ? p.name : p.email));
      var state = [p.name ? p.email : '',
                   p.rouh ? 'in their Rouh, ' + p.rouh + (p.joined ? '' : ', not opened yet') : p.joined ? 'joined' : 'invited, not opened yet',
                   p.role === 'view' ? 'view only' : 'view and edit'];
      if (!p.joined && !p.mailed && !p.rouh) { state.push(p.mail_error ? 'the email did not go: ' + p.mail_error.replace(/\.$/, '') : 'no email sent'); }
      tx.appendChild(el('span', 'wl-dim', state.filter(Boolean).join(', ')));
      li.appendChild(tx);
      var pa = el('span', 'wl-acts');
      if (!p.joined && p.link && !p.rouh) { pa.appendChild(help(button('ctl small', 'Copy link', function () { copy(p.link); }, 'Copy the link for ' + (p.name || p.email)), 'c-wl-copy-link')); }
      pa.appendChild(button('ctl small wl-remove', 'Remove', function () { uninvite(l, p); }, 'Remove ' + (p.name || p.email) + ' from the list'));
      li.appendChild(pa);
      ppl.appendChild(li);
    });
    box.appendChild(ppl);

    var form2 = el('form', 'wl-sheet-form wl-sheet-invite');
    form2.appendChild(el('h5', 'wl-h', l.people.length ? 'Invite someone' : 'Share it with someone'));
    form2.appendChild(personBox(S, function () { check2(); }));
    var rl2 = rouhLineEl();
    form2.appendChild(rl2);
    form2.appendChild(roleChoice(S));
    var lb2 = letterBox(S);
    form2.appendChild(lb2);
    var a2 = el('div', 'wl-acts');
    var go2 = help(el('button', 'ctl wl-primary', S.busy ? 'Making the invite...' : 'Make the invite'), 'c-wl-invite-go');
    go2.type = 'submit'; go2.disabled = S.busy;
    var check2 = function () { rouhCheck(S, rl2, lb2, go2); };
    check2();
    a2.appendChild(go2);
    form2.appendChild(a2);
    form2.addEventListener('submit', function (e) { e.preventDefault(); invite(S, l.id); });
    box.appendChild(form2);
    drawListTail(box, S, l);
    back.appendChild(box);
    view.appendChild(back);
  }

  // Bring titles over from My list: for a new list, shared or not.
  function bringBox(S) {
    var mine = items().filter(function (t) { return onMy(t) && onNext(t); });
    if (!mine.length) { return null; }
    var fs = el('fieldset', 'wl-choice');
    fs.appendChild(el('legend', 'wl-field-label', 'Put titles from My list on it too (optional): they stay on My list'));
    var ul = el('div', 'wl-bring');
    mine.forEach(function (t) {
      var lab = el('label', 'wl-check');
      var c = el('input');
      c.type = 'checkbox'; c.checked = !!S.bring[t.number];
      c.addEventListener('change', function () { S.bring[t.number] = c.checked; });
      lab.appendChild(c);
      lab.appendChild(el('span', '', t.title));
      ul.appendChild(lab);
    });
    fs.appendChild(ul);
    return fs;
  }

  // New list: a list of his own, shared with nobody until he invites someone (step 202-04).
  function drawNewList(box, S) {
    box.appendChild(el('p', 'wl-hint', 'A list is who you watch with, such as the kids. Only you see it until you share it.'));
    box.appendChild(el('p', 'wl-hint', 'Tags are different: short words on a title, like cosy, that work across every list. It is fine to make the list empty and add titles later.'));
    var form = el('form', 'wl-sheet-form');
    form.appendChild(field('Name of the list', textInput('wlSheetFirst', 'text', S.listName, 'For example: Weekend films', function (v) { S.listName = v; })));
    var bb = bringBox(S);
    if (bb) { form.appendChild(bb); }
    var acts = el('div', 'wl-acts');
    var go = help(el('button', 'ctl wl-primary', S.busy ? 'Making the list...' : 'Make the list'), 'c-wl-make-list');
    go.type = 'submit'; go.disabled = S.busy;
    acts.appendChild(go);
    acts.appendChild(help(button('ctl small', 'Cancel', closeSheet), 'c-wl-sheet-cancel'));
    form.appendChild(acts);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var name = (S.listName || '').trim();
      if (!name) { S.said = 'Give the list a name first.'; draw(); return; }
      S.busy = true; draw();
      ask(api('/lists/new'), { list_name: name, titles: Object.keys(S.bring).filter(function (k) { return S.bring[k]; }).map(Number) })
        .then(function (j) {
          W.data = j.data || W.data;
          W.sheet = null;
          W.list = String(j.list.id); remember(W.list);
          draw();
          toast(j.list.name + ' is made. Only you see it.');
        }).catch(function (e) { S.busy = false; S.said = e.message; draw(); });
    });
    box.appendChild(form);
    if (S.said) { var sd = el('p', 'wl-error', S.said); sd.setAttribute('role', 'alert'); box.appendChild(sd); }
  }

  // The foot of the share settings (step 202-11): no name and no Delete here, only Stop sharing once the
  // list is shared; Stop sharing keeps the list, his alone.
  function drawListTail(box, S, l) {
    if (!l.people.length) { return; }
    var tail = el('div', 'wl-sheet-tail wl-stop-tail');
    if (S.confirmStop !== 'stop') {
      tail.appendChild(help(button('ctl small wl-remove', 'Stop sharing', function () { S.confirmStop = 'stop'; draw(); }, 'Stop sharing ' + l.name), 'c-wl-stop-sharing'));
    } else {
      tail.appendChild(confirmBox(S, l, false));
    }
    box.appendChild(tail);
  }
  // Rename or delete (step 202-11): the list's own sheet, from its line, for a shared list or not.
  function drawManage(box, S, l) {
    var form = el('form', 'wl-sheet-form');
    var rn = textInput('wlSheetFirst', 'text', S.listName || l.name, '', function (v) { S.listName = v; S.said = ''; });
    form.appendChild(field('Name of the list', rn));
    var acts = el('div', 'wl-acts');
    var go = help(el('button', 'ctl wl-primary', 'Save the name'), 'c-wl-save-name');
    go.type = 'submit';
    acts.appendChild(go);
    acts.appendChild(help(button('ctl small', 'Cancel', closeSheet), 'c-wl-sheet-cancel'));
    form.appendChild(acts);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var name = rn.value.trim();
      if (!name) { S.said = 'Give the list a name first.'; draw(); return; }
      if (name === l.name) { closeSheet(); return; }
      act(api('/lists/' + l.id), { name: name }, function (j) {
        if (j.data) { W.data = j.data; }
        closeSheet();
        toast('The list is called ' + name + ' now.');
      });
    });
    box.appendChild(form);
    if (S.said) { var sd = el('p', 'wl-error', S.said); sd.setAttribute('role', 'alert'); box.appendChild(sd); }
    var tail = el('div', 'wl-sheet-tail');
    if (S.confirmStop !== 'delete') {
      tail.appendChild(help(button('ctl small wl-remove', 'Delete this list', function () { S.confirmStop = 'delete'; draw(); }), 'c-wl-delete-list'));
    } else {
      tail.appendChild(confirmBox(S, l, true));
    }
    box.appendChild(tail);
  }
  function confirmBox(S, l, del) {
    var c = el('div', 'wl-confirm');
    c.setAttribute('role', 'alert');
    c.appendChild(el('p', 'wl-said-text', del
      ? 'Delete ' + l.name + '? Its titles stay on your other lists, and any on no other list go back to My list, with your ratings and notes' + (l.people.length ? '. Nobody else can open it.' : '.')
      : 'Stop sharing ' + l.name + '? Nobody else can open it from now on' + (l.people.some(function (x) { return x.rouh; }) ? ', and it goes from the Watch list of anyone who has it in their own Rouh' : '') + '. The list and its titles stay, yours alone.'));
    var ca = el('div', 'wl-acts');
    ca.appendChild(help(button('ctl small wl-remove', del ? 'Yes, delete it' : 'Yes, stop sharing', function () {
      act(api('/lists/' + l.id + (del ? '/delete' : '/stop')), {}, function (j) {
        if (j.data) { W.data = j.data; }
        if (del) { W.list = '0'; remember('0'); W.sheet = null; }
        else { S.confirmStop = false; }
        toast(del ? l.name + ' is deleted. Its titles are still on the watch list.' : l.name + ' is not shared any more. It is yours alone now.');
      });
    }), 'c-wl-confirm-yes'));
    ca.appendChild(help(button('ctl small', del ? 'Keep it' : 'Keep sharing', function () { S.confirmStop = false; draw(); }), 'c-wl-confirm-keep'));
    c.appendChild(ca);
    return c;
  }

  function uninvite(l, p) {
    act(api('/lists/' + l.id + '/uninvite'), { token: p.token }, function (j) {
      if (j.data) { W.data = j.data; }
      toast((p.name || p.email) + ' is off ' + l.name + (p.rouh ? '. It goes from their Watch list now.' : '. Their link stops working now.'), function () {
        act(api('/lists/' + l.id + '/putback'), { was: j.was }, function (k) {
          if (k.data) { W.data = k.data; }
          toast((p.name || p.email) + ' is back on ' + l.name + ', with the same link.');
        });
      });
    });
  }

  // The other person's page: Leave this list, asked once.
  function drawLeave(into) {
    if (!guest()) { return; }
    var l = lists()[0];
    var box = el('div', 'wl-leave');
    if (!W.leaving) {
      return;
    } else {
      box.setAttribute('role', 'alert');
      box.appendChild(el('p', 'wl-said-text', 'Leave ' + (l ? l.name : 'this list') + '? You will not be able to open it again unless ' +
        (l ? l.owner_name : 'its owner') + ' invites you again. Your ratings and notes stay on it.'));
      var a = el('div', 'wl-acts');
      a.appendChild(help(button('ctl small wl-remove', 'Yes, leave', function () {
        ask(api('/leave'), {}).then(function () {
          W.gone = 'You left ' + (l ? l.name : 'the list') + '.' + (W.away ? ' It is gone from your Watch list, and ' + (l ? l.owner_name : 'its keeper') + "'s Rouh was told." : '');
          if (W.away && W.home) { W.home.away = awayLists().filter(function (a) { return String(a.id) !== String(W.away); }); }
          draw();
        })
          .catch(function (e) { toast(e.message); });
      }), 'c-wl-leave-yes'));
      a.appendChild(help(button('ctl small', 'Stay', function () { W.leaving = false; draw(); }), 'c-wl-leave-stay'));
      box.appendChild(a);
    }
    into.appendChild(box);
  }

  /* ---- adding ---- */

  function startAdd() {
    W.adding = true; W.addQ = ''; W.matches = []; W.look = 'idle';
    // Step 202-08: where a new title goes, the list shown ticked (My list under All lists).
    W.addTo = [W.list === 'all' ? '0' : W.list];
    draw();
    var f = $('wlAddQ');
    if (f) { f.focus(); }
  }
  function stopAdd() {
    W.adding = false; W.addBusy = '';
    draw();
    var b = $('wlAddBtn');
    if (b) { b.focus(); }
  }

  function lookUp() {
    clearTimeout(W.lookTimer);
    var q = W.addQ.trim();
    if (q.length < 2) { W.matches = []; W.look = 'idle'; drawMatches(); return; }
    W.look = 'looking';
    drawMatches();
    W.lookTimer = setTimeout(function () {
      var seq = ++W.lookSeq;
      ask(api('/search?q=') + encodeURIComponent(q)).then(function (j) {
        if (seq !== W.lookSeq) { return; }
        W.matches = j.matches || [];
        W.look = j.offline ? 'offline' : 'done';
        drawMatches();
      }).catch(function () {
        if (seq !== W.lookSeq) { return; }
        W.matches = []; W.look = 'offline'; drawMatches();
      });
    }, 280);
  }

  // The title of theirs a match is, by its IMDb number, or its name and year: so it is not added twice.
  function already(m) {
    var all = items();
    for (var i = 0; i < all.length; i++) {
      var t = all[i];
      if (m.imdb_id && t.imdb_id === m.imdb_id) { return t; }
      if (!m.imdb_id || !t.imdb_id) {
        if (norm(t.title) === norm(m.title) && (!m.year || !t.year || t.year === m.year)) { return t; }
      }
    }
    return null;
  }

  function addPick(m) {
    W.addBusy = m ? m.key : 'name';
    drawMatches();
    var body = m ? { pick: m, title: m.title } : { title: W.addQ.trim(), lookup: false };
    if (!guest()) { body.lists = (W.addTo || ['0']).map(Number); }
    ask(api('/new'), body).then(function (j) {
      put(j.item);
      W.adding = false; W.addBusy = '';
      W.view = 'next';
      toast('Added ' + j.item.title + ' to the end of Up next, on ' + onWords(j.item) + '. Here is its page.' + (j.said ? ' ' + j.said : ''));
      openDetail(j.item.number);
    }).catch(function (e) { W.addBusy = ''; toast(e.message); drawMatches(); });
  }

  function drawAdd(into) {
    var box = el('section', 'wl-add');
    box.setAttribute('aria-labelledby', 'wlAddH');
    var top = el('div', 'wl-add-top');
    var h = el('h4', 'wl-h', guest() ? 'Add a title to ' + (lists()[0] || {}).name : 'Add a title');
    h.id = 'wlAddH';
    top.appendChild(h);
    top.appendChild(help(button('ctl small', 'Cancel', stopAdd), 'c-wl-add-cancel'));
    box.appendChild(top);
    var f = el('label', 'wl-field');
    f.appendChild(el('span', 'wl-field-label', 'Film or show'));
    var how = el('span', 'wl-hint', 'Type its name, then press the one you mean in the list that appears: that adds it.');
    how.id = 'wlAddHow';
    var q = el('input', 'wl-in wl-add-in');
    q.id = 'wlAddQ';
    q.type = 'text';
    q.autocomplete = 'off';
    q.placeholder = 'Its name, as you heard it';
    q.setAttribute('aria-describedby', 'wlAddHow');
    q.value = W.addQ;
    q.addEventListener('input', function () { W.addQ = q.value; lookUp(); });
    f.appendChild(how);
    q.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        if (W.matches[0]) { addPick(W.matches[0]); } else if (W.addQ.trim()) { addPick(null); }
      }
    });
    f.appendChild(q);
    box.appendChild(f);
    if (!guest() && lists().length) { box.appendChild(goesOn()); }
    var m = el('div', 'wl-matches');
    m.id = 'wlMatches';
    m.setAttribute('aria-live', 'polite');
    box.appendChild(m);
    into.appendChild(box);
    drawMatches();
  }

  // Whether the name typed is a title of theirs already.
  function ownFirst() {
    var q = norm(W.addQ.trim());
    return q.length >= 2 && items().some(function (t) { return norm(t.title) === q; });
  }

  function drawMatches() {
    var m = $('wlMatches');
    if (!m) { return; }
    m.textContent = '';
    var q = W.addQ.trim();
    if (W.look === 'idle') {
      m.appendChild(el('p', 'wl-hint', 'Rouh looks it up as you type and fills in the poster, seasons and details. ' +
        'You can also say "add it to my watch list" to Rouh.'));
      return;
    }
    if (W.look === 'looking' && !W.matches.length) {
      m.appendChild(el('p', 'wl-hint', 'Looking it up...'));
    }
    if (W.look === 'offline' && ownFirst()) {
      m.appendChild(el('p', 'wl-hint', 'It is on your list already:'));
    } else if (W.look === 'offline') {
      m.appendChild(el('p', 'wl-hint', 'The lookup is not answering right now. Add it by its name, and look its details up later.'));
    } else if (W.look === 'done' && !W.matches.length && !ownFirst()) {
      m.appendChild(el('p', 'wl-hint', 'No film or show by that name was found.'));
    }
    // Titles of theirs with the name typed come first, even with the lookup out of reach, so a
    // film watched before is watched again rather than added twice.
    var own = q.length >= 2 ? items().filter(function (t) {
      return norm(t.title) === norm(q) && !W.matches.some(function (m) { return already(m) === t; });
    }).map(function (t) {
      return { key: 'own' + t.number, title: t.title, year: t.year, years: t.years, kind_said: KIND[t.kind] || t.kind,
               imdb_id: t.imdb_id, poster: t.poster, cast: '' };
    }) : [];
    var shownMatches = own.concat(W.matches);
    if (shownMatches.length) {
      var ul = el('ul', 'wl-match-list');
      shownMatches.forEach(function (x) {
        var li = el('li');
        var have = already(x);
        var b = button('wl-match' + (have ? ' is-have' : ''), '', function () {
          if (!have) { addPick(x); return; }
          W.adding = false;
          if (!onNext(have)) { watchAgain(have); }
          openDetail(have.number);
        });
        b.disabled = !!W.addBusy;
        b.appendChild(poster({ title: x.title, poster: x.poster }, 'is-thumb'));
        var tx = el('span', 'wl-match-text');
        tx.appendChild(el('span', 'wl-match-title', x.title));
        tx.appendChild(el('span', 'wl-match-facts', [oneYear(x.years) || x.year || '', x.kind_said].filter(Boolean).join(', ')));
        if (x.cast) { tx.appendChild(el('span', 'wl-match-cast', x.cast)); }
        b.appendChild(tx);
        if (have) {
          tx.appendChild(el('span', 'wl-match-have', 'On ' + onWords(have) + ', ' +
            [onNext(have) ? have.status_said.toLowerCase() : 'not on Up next', seenIt(have) ? 'watched' : ''].filter(Boolean).join(', ')));
        }
        var go = have ? (!onNext(have) ? 'Watch again' : 'Open') : W.addBusy === x.key ? 'Adding...' : 'Add';
        b.appendChild(el('span', 'wl-match-go', go));
        b.setAttribute('aria-label', go + ' ' + x.title + (x.years || x.year ? ', ' + (x.years || x.year) : '') + ', ' + x.kind_said +
          (have ? ', already on ' + onWords(have) : ''));
        li.appendChild(b);
        if (have) {
          var hl = listButton(have, 'icon');
          if (hl) { li.classList.add('has-lists'); li.appendChild(hl); }
        }
        ul.appendChild(li);
      });
      m.appendChild(ul);
    }
    if (q && !own.length && !W.matches.length && W.look !== 'looking') {
      var plain = button('ctl small wl-plain', W.addBusy === 'name' ? 'Adding...' : 'Add "' + q + '" with just its name: you can press Look up its details on its page later',
        function () { addPick(null); });
      plain.disabled = !!W.addBusy;
      m.appendChild(plain);
    }
  }

  /* ---- what a press does ---- */

  // Step 202-06: the last episode turns Watched on; Up next is left as it is, with one press to take it off.
  function finishedToast(item) {
    if (onNext(item)) {
      toast('Every episode seen: ' + item.title + ' is watched.', function () {
        act(api('/') + item.number, { up_next: false }, function (j) { toast(j.item.title + ' is off Up next.'); });
      }, item, 'Off Up next');
    } else { toast('Every episode seen: ' + item.title + ' is watched.', null, item); }
  }
  function stepOn(t) {
    if (t.next) { tickTo(t, t.next.season, t.next.episode); return; }
    act(api('/') + t.number + '/tick', { step: true }, function (j) { if (j.finished) { finishedToast(j.item); } });
  }

  // Every episode seen is the one message an episode press still gives: it offers Off Up next.
  function tickTo(t, season, episode) {
    atOnce(t, api('/') + t.number + '/tick', { season: season, episode: episode }, ticked(t, season, episode),
      'That episode was not saved, so it is back as it was. Try again in a moment.', function (j) {
        if (j.finished) { finishedToast(j.item); }
      });
  }

  // The Watched switch (step 202-06): on or off, and nothing else moves.
  // Step 202-07: the switch is its own message, and pressing it again undoes it, so nothing pops up.
  function setWatched(t, on) {
    atOnce(t, api('/') + t.number, { watched: on }, { watched: on },
      'Watched was not saved, so it is back as it was. Try again in a moment.');
  }

  // The To watch switch: on Up next, or off it.
  function setUpNext(t, on) {
    atOnce(t, api('/') + t.number, { up_next: on }, { status: on ? (onNext(t) ? t.status : 'to_watch') : 'off', up_next: on },
      'To watch was not saved, so it is back as it was. Try again in a moment.');
  }

  // "Watched it" on Tonight and on a card: the one press after watching, which says what it does.
  function doneWith(t) {
    var was = { watched: seenIt(t), seen: t.seen || {}, status: t.status };
    act(api('/') + t.number, { watched: true, up_next: false }, function (j) {
      toast(j.item.title + ' is watched, and off Up next.', function () {
        act(api('/') + t.number, was);
      }, j.item.my_rating ? null : j.item);
    });
  }

  function save(t, fields, said) {
    act(api('/') + t.number, fields, function () {
      W.saved = said || 'Saved';
      var s = $('wlSaved');
      if (s) { s.textContent = W.saved; }
      setTimeout(function () { W.saved = ''; var n = $('wlSaved'); if (n) { n.textContent = ''; } }, 2500);
    });
  }

  function remove(t) {
    ask(api('/') + t.number + '/delete', {}).then(function (j) {
      W.data.items = items().filter(function (x) { return x.number !== t.number; });
      recount();
      closeDetail(true);
      toast(t.title + ' is off ' + (guest() ? listName(t.list) : 'your watch list') + '.', function () {
        ask(api('/restore'), { was: j.was }).then(function (r) { put(r.item); draw(); toast(r.item.title + ' is back.'); })
          .catch(function (e) { toast(e.message); });
      });
    }).catch(function (e) { toast(e.message); });
  }

  /* ---- lists of a title, and titles of a list (step 202-08) ---- */

  // Add to list: on a card and After that as an icon press ('icon'), on Tonight and the title page with its words.
  function listButton(t, how) {
    if (guest() || (W.data && W.data.read_only)) { return null; }
    var n = keysOf(t).length;
    var label = 'Add ' + t.title + ' to a list: on ' + onWords(t);
    var b = button(how === 'icon' ? 'wl-iconb wl-listb' : how === 'main' ? 'ctl wl-ghost wl-listb' : 'ctl wl-ghost wl-listb', '',
      function () { openSheet('title', t.number, b.dataset.k); }, label);
    b.dataset.k = 'lists-' + how + '-' + t.number;
    b.setAttribute('aria-haspopup', 'dialog');
    b.appendChild(icon(I.listadd, how === 'icon' ? 18 : 16));
    if (how !== 'icon') {
      b.appendChild(document.createTextNode(how === 'main' ? 'Lists' : 'Add to list'));
      if (how === 'main') { b.appendChild(el('span', 'wl-tab-n' + (n ? '' : ' is-zero'), n)); }
    }
    return b;
  }
  function pickButton(key) {
    var b = button('ctl small wl-people-b wl-pickb', '', function () { openSheet('pick', key, b.dataset.k); });
    b.dataset.k = 'pick-' + key;
    b.setAttribute('aria-haspopup', 'dialog');
    b.appendChild(icon(I.check, 14));
    b.appendChild(document.createTextNode('Pick titles'));
    return b;
  }

  // Every list one title is on, sent whole, so only the newest press counts (`atOnce`).
  function setLists(t, keys) {
    var ids = keys.filter(function (k) { return k !== '0'; }).map(Number).sort(function (a, b) { return a - b; });
    if (W.sheet) { W.sheet.err = ''; }
    atOnce(t, api('/') + t.number, { lists: keys.map(Number) }, { my_list: keys.indexOf('0') >= 0, lists: ids, list: ids[0] || 0 },
      'The lists of ' + t.title + ' were not saved, so they are back as they were. Try again in a moment.');
  }

  function tickRow(id, on, name, sub, change, extra) {
    var lab = el('label', 'wl-pickrow' + (on ? ' is-on' : ''));
    var c = el('input');
    c.type = 'checkbox'; c.id = id; c.checked = on;
    c.addEventListener('change', function () { change(c.checked); });
    lab.appendChild(c);
    if (extra) { lab.appendChild(extra); }
    var tx = el('span', 'wl-pickrow-text');
    tx.appendChild(el('span', 'wl-pickrow-name', name));
    if (sub) { tx.appendChild(el('span', 'wl-dim', sub)); }
    lab.appendChild(tx);
    return lab;
  }

  // The Add to list sheet: My list and every list, each a tick that saves at once; New list at its foot.
  function drawTitleLists(box, S, t) {
    var keys = keysOf(t);
    box.appendChild(el('p', 'wl-hint', keys.length ? 'On ' + onWords(t) + '. Tick every list it belongs on.'
      : 'On no list now: it shows only under All lists. Tick a list to put it on one.'));
    var rows = el('div', 'wl-pickrows');
    rows.setAttribute('role', 'group');
    rows.setAttribute('aria-label', 'Lists for ' + t.title);
    var opts = [['0', 'My list', 'only you']].concat(lists().map(function (l) {
      var p = (l.people || []).map(function (x) { return x.name || x.email; });
      return [String(l.id), l.name, p.length ? 'with ' + names(p) : 'only you'];
    }));
    opts.forEach(function (o, i) {
      var n = items().filter(function (x) { return onList(x, o[0]); }).length;
      rows.appendChild(tickRow('wlTl-' + o[0], keys.indexOf(o[0]) >= 0, o[1], o[2] + ', ' + counted(n, 'title', 'titles'), function (on) {
        var now = keysOf(find(t.number) || t).filter(function (k) { return k !== o[0]; });
        if (on) { now.push(o[0]); }
        setLists(find(t.number) || t, now);
      }));
      if (!i) { rows.lastChild.querySelector('input').dataset.first = '1'; }
    });
    box.appendChild(rows);
    var form = el('form', 'wl-newlist-row');
    var inp = textInput('wlTlNew', 'text', S.listName, 'New list, such as Weekend films', function (v) { S.listName = v; });
    inp.setAttribute('aria-label', 'Name of a new list');
    form.appendChild(inp);
    var go = el('button', 'ctl small wl-tag-go', S.busy ? 'Making it...' : 'Make it');
    go.type = 'submit'; go.disabled = S.busy;
    form.appendChild(go);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var name = (S.listName || '').trim();
      if (!name) { S.said = 'Give the new list a name first.'; draw(); return; }
      S.busy = true; S.said = ''; draw();
      ask(api('/lists/new'), { list_name: name, titles: [t.number] }).then(function (j) {
        W.data = j.data || W.data;
        S.busy = false; S.listName = '';
        draw();
        var nb = $('wlTl-' + j.list.id); if (nb) { nb.focus(); }
      }).catch(function (e2) { S.busy = false; S.said = e2.message; draw(); });
    });
    box.appendChild(form);
    if (S.said) { var sd = el('p', 'wl-error', S.said); sd.setAttribute('role', 'alert'); box.appendChild(sd); }
    var acts = el('div', 'wl-acts');
    acts.appendChild(help(button('ctl wl-primary', 'Done', closeSheet), 'c-wl-sheet-done'));
    box.appendChild(acts);
  }

  // Titles put on one list or taken off it, saved in order behind the page (one press after another).
  function pickInto(key, nums, on) {
    if (W.sheet) { W.sheet.err = ''; }
    var before = nums.map(function (n) { var x = find(n); var c = {}; Object.keys(x).forEach(function (k) { c[k] = x[k]; }); return c; });
    nums.forEach(function (n) {
      var x = find(n), c = {};
      Object.keys(x).forEach(function (k) { c[k] = x[k]; });
      if (key === '0') { c.my_list = on; }
      else {
        var id = parseInt(key, 10);
        var ids = idsOf(x).filter(function (i) { return i !== id; });
        if (on) { ids.push(id); }
        ids.sort(function (a, b) { return a - b; });
        c.lists = ids; c.list = ids[0] || 0;
      }
      put(c);
    });
    draw();
    W.pickChain = (W.pickChain || Promise.resolve()).then(function () {
      return ask(api('/lists/' + key + '/titles'), on ? { add: nums } : { remove: nums }).catch(function () {
        before.forEach(put);
        sayFailed(nums.length === 1 ? before[0].title + ' was not saved, so it is back as it was. Try again in a moment.'
          : 'Those ' + nums.length + ' titles were not saved, so they are back as they were. Try again in a moment.');
      });
    });
  }

  // Pick titles: every title of his, searched, each a tick for this list; Tick all shown.
  function drawPickTitles(box, S) {
    var key = S.id;
    var all = items().slice().sort(function (a, b) { return norm(a.title).localeCompare(norm(b.title)); });
    var onIt = all.filter(function (x) { return onList(x, key); }).length;
    var said = el('p', 'wl-hint', onIt + ' of ' + counted(all.length, 'title', 'titles') + ' on it. A tick saves at once.');
    said.id = 'wlPickSaid';
    box.appendChild(said);
    var sw = el('label', 'wl-field wl-search');
    sw.appendChild(el('span', 'wl-sr', 'Find a title'));
    sw.appendChild(icon(I.search));
    var si = el('input', 'wl-in');
    si.type = 'search'; si.id = 'wlSheetFirst'; si.autocomplete = 'off';
    si.placeholder = 'Find a title, a person, a tag';
    si.value = S.q || '';
    si.addEventListener('input', function () { S.q = si.value; drawPickRows(S); });
    sw.appendChild(si);
    box.appendChild(sw);
    var bar = el('div', 'wl-acts wl-pick-bar');
    bar.id = 'wlPickBar';
    box.appendChild(bar);
    var rows = el('div', 'wl-pickrows is-titles');
    rows.id = 'wlPickRows';
    rows.setAttribute('role', 'group');
    rows.setAttribute('aria-label', 'Titles');
    box.appendChild(rows);
    var acts = el('div', 'wl-acts wl-pick-done');
    acts.appendChild(help(button('ctl wl-primary', 'Done', closeSheet), 'c-wl-sheet-done'));
    var add = help(button('ctl wl-ghost', '', function () { W.sheet = null; W.list = key; remember(key); startAdd(); }), 'c-wl-pick-add-new');
    add.appendChild(icon(I.plus, 16));
    add.appendChild(document.createTextNode('Add a new title'));
    acts.appendChild(add);
    box.appendChild(acts);
    drawPickRows(S, rows, bar);
  }
  function drawPickRows(S, rowsIn, barIn) {
    var rows = rowsIn || $('wlPickRows'), bar = barIn || $('wlPickBar');
    if (!rows || !bar) { return; }
    var key = S.id;
    var q = norm((S.q || '').trim());
    var all = items().slice().sort(function (a, b) { return norm(a.title).localeCompare(norm(b.title)); });
    var list = q ? all.filter(function (x) { return matchesQ(x, q); }) : all;
    rows.textContent = '';
    bar.textContent = '';
    var off = list.filter(function (x) { return !onList(x, key); }).map(function (x) { return x.number; });
    var on = list.filter(function (x) { return onList(x, key); }).map(function (x) { return x.number; });
    if (list.length > 1 || (q && list.length)) {
      var tb = button('ctl small', off.length ? 'Tick all shown (' + off.length + ' more)' : 'Untick all shown (' + on.length + ')', function () {
        if (off.length) { pickInto(key, off, true); } else { pickInto(key, on, false); }
      });
      tb.dataset.k = 'pick-all';
      bar.appendChild(tb);
    }
    if (!list.length) {
      var e = el('div', 'wl-empty wl-pick-empty');
      e.appendChild(el('p', 'wl-lede', all.length ? 'No title of yours matches "' + (S.q || '').trim() + '".' : 'No titles yet: add one first.'));
      if (q) {
        e.appendChild(help(button('ctl small', 'Clear the search', function () { S.q = ''; var f = $('wlSheetFirst'); if (f) { f.value = ''; f.focus(); } drawPickRows(S); }), 'c-wl-pick-clear'));
      }
      rows.appendChild(e);
    }
    list.forEach(function (x) {
      var mark = poster(x, 'is-thumb');
      var sub = [oneYear(x.years) || '', KIND[x.kind] || ''].filter(Boolean).join(', ');
      rows.appendChild(tickRow('wlPt-' + x.number, onList(x, key), x.title, sub, function (now) { pickInto(key, [x.number], now); }, mark));
    });
    var said = $('wlPickSaid');
    if (said) {
      var n = all.filter(function (x) { return onList(x, key); }).length;
      said.textContent = n + ' of ' + counted(all.length, 'title', 'titles') + ' on it. A tick saves at once.';
    }
  }

  // Add a title: which lists it goes on, as ticks; the list shown is ticked already.
  function goesOn() {
    var fs = el('fieldset', 'wl-choice wl-goes');
    fs.appendChild(el('legend', 'wl-field-label', 'Goes on'));
    var row = el('div', 'wl-goes-row');
    [['0', 'My list']].concat(lists().map(function (l) { return [String(l.id), l.name]; })).forEach(function (o) {
      var lab = el('label', 'wl-check wl-goes-i');
      var c = el('input');
      c.type = 'checkbox'; c.id = 'wlGo-' + o[0];
      c.checked = (W.addTo || []).indexOf(o[0]) >= 0;
      c.addEventListener('change', function () {
        W.addTo = (W.addTo || []).filter(function (k) { return k !== o[0]; });
        if (c.checked) { W.addTo.push(o[0]); }
      });
      lab.appendChild(c);
      lab.appendChild(el('span', '', o[1]));
      row.appendChild(lab);
    });
    fs.appendChild(row);
    return fs;
  }

  function refresh(t) {
    toast('Looking ' + t.title + ' up again...');
    ask(api('/') + t.number + '/refresh', {}).then(function (j) {
      if (j.item) { put(j.item); }
      draw();
      toast(j.said || 'The details of ' + j.item.title + ' are up to date.');
    }).catch(function () {
      draw();
      toast('No film or show called ' + t.title + ' was found to fill in its details. Press Edit the details to add them yourself, or try again later.');
    });
  }

  function watchAgain(t) {
    var was = { status: t.status, seen: t.seen || {} };
    act(api('/') + t.number + '/again', {}, function (j) {
      toast(j.item.title + ' is first in Up next, to watch again.', function () {
        act(api('/') + t.number, { status: was.status, seen: was.seen });
      });
    });
  }

  // Tags as small chips; `more` says how many are not shown.
  function tagChips(tags, more) {
    var ul = el('ul', 'wl-tags');
    ul.setAttribute('aria-label', 'Tags');
    tags.forEach(function (x) { ul.appendChild(el('li', 'wl-tag', x)); });
    if (more > 0) { ul.appendChild(el('li', 'wl-tag is-more', '+' + more)); }
    return ul;
  }

  // The rating (step 202-06, the owner: "just tap and number get selected and that's a rating"): ten
  // numbers on one line; a tap is the rating, the chosen number stays marked, and the same number again
  // clears it. On a shared list each other person's rating sits under it.
  function ratePad(t) {
    // Step 202-10: nothing can change (View only, or the keeper's Rouh not answering): one's own rating as words.
    if (W.data && W.data.read_only) {
      return el('p', 'wl-hint wl-mine-said', (t.my_rating ? 'Your rating: ' + t.my_rating + '/10.' : 'You have not rated it.') +
        (W.data.offline ? ' ' + W.data.offline : ''));
    }
    var nums = el('div', 'wl-pad-nums');
    nums.setAttribute('role', 'group');
    nums.setAttribute('aria-label', 'My rating for ' + t.title + ', 1 to 10');
    var chosen = t.my_rating || 0;
    for (var i = 1; i <= 10; i++) {
      (function (i) {
        var b = button('wl-num' + (i === chosen ? ' on' : ''), String(i), function () {
          // Step 202-07: no message after a rating; the number fills at once, and the same number clears it.
          var v = i === chosen ? null : i;
          atOnce(t, api('/') + t.number, { my_rating: v }, { my_rating: v },
            'Your rating was not saved, so it is back as it was. Try again in a moment.');
        });
        b.dataset.k = 'rate-' + i;
        b.setAttribute('aria-pressed', i === chosen ? 'true' : 'false');
        b.setAttribute('aria-label', i + ' out of 10' + (i === chosen ? ', your rating: press again to clear it' : ''));
        nums.appendChild(b);
      })(i);
    }
    return nums;
  }

  // One row of tags under the title (step 202-06: "we already have tags above. That's where there should be
  // add"): the looked-up genres, plain, which he cannot change, then his own, edged, each with a cross, then
  // Add tag, which opens a box in place.
  function tagRow(t) {
    var wrap = el('div', 'wl-tagrow');
    var ul = el('ul', 'wl-genres');
    ul.setAttribute('aria-label', 'Genres and tags');
    (t.genres || []).forEach(function (x) {
      var li = el('li', 'wl-genre', x);
      li.title = 'Genre, looked up';
      ul.appendChild(li);
    });
    var have = t.tags || [];
    var mayChange = !(W.data && W.data.read_only);
    have.forEach(function (x) {
      var li = el('li', 'wl-tag is-own');
      li.appendChild(el('span', '', x));
      if (mayChange) {
        var rm = button('wl-tag-x', '', function () {
          var less = have.filter(function (y) { return y !== x; });
          atOnce(t, api('/') + t.number, { tags: less }, { tags: less }, 'The tag ' + x + ' could not be taken off, so it is back. Try again in a moment.');
        }, 'Take the tag ' + x + ' off');
        rm.appendChild(icon(I.close, 12));
        li.appendChild(rm);
      }
      ul.appendChild(li);
    });
    if (mayChange && !W.tagOpen) {
      var li2 = el('li', 'wl-tag-addli');
      var add = button('wl-tag-add', '', function () {
        W.tagOpen = true; draw();
        var f = $('wlTagIn'); if (f) { f.focus(); }
      }, 'Add a tag of your own');
      add.appendChild(icon(I.plus, 14));
      add.appendChild(document.createTextNode('Add tag'));
      li2.appendChild(add);
      ul.appendChild(li2);
    }
    wrap.appendChild(ul);
    if (mayChange && W.tagOpen) {
      var row = el('form', 'wl-tag-row');
      var inp = el('input', 'wl-in');
      inp.id = 'wlTagIn'; inp.type = 'text'; inp.autocomplete = 'off'; inp.value = W.tagDraft || '';
      inp.placeholder = 'A tag of yours, like cosy';
      inp.setAttribute('aria-label', 'A tag of yours');
      var dl = el('datalist');
      dl.id = 'wlTagList';
      tagsOf(items()).forEach(function (x) {
        if (!hasTag(t, x[0])) { var o = el('option'); o.value = x[0]; dl.appendChild(o); }
      });
      inp.setAttribute('list', 'wlTagList');
      inp.addEventListener('input', function () { W.tagDraft = inp.value; });
      inp.addEventListener('keydown', function (e) { if (e.key === 'Escape') { W.tagOpen = false; W.tagDraft = ''; draw(); } });
      row.appendChild(inp);
      row.appendChild(dl);
      var go = el('button', 'ctl small wl-tag-go', 'Add');
      go.type = 'submit';
      row.appendChild(go);
      row.appendChild(help(button('ctl small', 'Done', function () { W.tagOpen = false; W.tagDraft = ''; draw(); }), 'c-wl-tag-done'));
      row.addEventListener('submit', function (e) {
        e.preventDefault();
        var add = inp.value.split(/[,;]/).map(function (x) { return x.replace(/^#/, '').trim(); }).filter(Boolean)
          .filter(function (x) { return !hasTag(t, x); });
        W.tagDraft = '';
        if (!add.length) { inp.value = ''; return; }
        inp.value = '';
        atOnce(t, api('/') + t.number, { tags: have.concat(add) }, { tags: have.concat(add) },
          'The tag was not added. Try again in a moment.');
      });
      wrap.appendChild(row);
    }
    return wrap;
  }

  /* ---- one title ---- */

  function openDetail(n) {
    var body = $('watchBody');
    if (!W.detail && body) { W.listScroll = body.scrollTop; }
    W.detail = n; W.editing = false; W.tagDraft = ''; W.tagOpen = false; W.moreOpen = false; W.aboutOpen = false;
    focusAddr(n);
    draw();
    // Step 202-05 (Vesela): on a phone the title takes the whole layer, so it opens at its top.
    if (body && narrowNow()) { body.scrollTop = 0; }
    var d = $('wlDetail');
    if (d) { d.scrollTop = 0; var h = $('wlDetailTitle'); if (h) { h.focus({ preventScroll: true }); } }
  }
  function closeDetail(quiet) {
    var was = W.detail;
    W.detail = 0; W.editing = false;
    focusAddr('');
    draw();
    // Back on a phone goes to where the list was left, not the middle of it.
    var body = $('watchBody');
    if (body && narrowNow() && W.listScroll != null) { body.scrollTop = W.listScroll; }
    if (!quiet) {
      var back = document.querySelector('.wl-card[data-number="' + was + '"] .wl-open');
      if (back) { back.focus({ preventScroll: false }); }
    }
  }

  // Step 202-05 (Vesela): a link that opens in a new tab says so, since nothing changes here.
  document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest && e.target.closest('.wl-view a[target="_blank"]');
    if (a) { toast('Opened in a new tab: ' + a.textContent.trim() + '.'); }
  });
  function linkOut(href, text) {
    var a = el('a', 'wl-out');
    a.href = href;
    a.target = '_blank';
    a.rel = 'noopener';
    a.appendChild(icon(I.link, 14));
    a.appendChild(document.createTextNode(text));
    return a;
  }

  function textField(label, value, opts, onSave) {
    var f = el('label', 'wl-field');
    f.appendChild(el('span', 'wl-field-label', label));
    var input = el(opts.area ? 'textarea' : 'input', 'wl-in');
    if (!opts.area) { input.type = opts.type || 'text'; }
    if (opts.area) { input.rows = 3; }
    if (opts.placeholder) { input.placeholder = opts.placeholder; }
    if (opts.id) { input.id = opts.id; }
    input.value = value == null ? '' : String(value);
    input.addEventListener('change', function () { onSave(input.value); });
    f.appendChild(input);
    return f;
  }

  function seasonsBlock(t) {
    var wrap = el('section', 'wl-seasons wl-sec');
    wrap.setAttribute('aria-labelledby', 'wlSeasonsH');
    var h = el('h4', 'wl-h', 'Seasons');
    h.id = 'wlSeasonsH';
    wrap.appendChild(h);
    var openN = t.next ? t.next.season : (t.seasons[t.seasons.length - 1] || {}).n;
    t.seasons.forEach(function (s) {
      var seen = parseInt((t.seen || {})[String(s.n)] || 0, 10);
      var d = el('details', 'wl-season');
      if (s.n === openN) { d.open = true; }
      d.addEventListener('toggle', function () {
        if (!d.open) { return; }
        wrap.querySelectorAll('details.wl-season[open]').forEach(function (o) { if (o !== d) { o.open = false; } });
      });
      var sum = el('summary', 'wl-season-sum');
      var name = 'Season ' + s.n + (s.name ? ': ' + s.name : '');
      sum.appendChild(el('span', 'wl-season-name', name));
      var bits = [];
      if (s.year) { bits.push(String(s.year)); }
      bits.push(s.episodes ? seen + ' of ' + s.episodes + ' seen' : 'episodes not known');
      sum.appendChild(el('span', 'wl-season-facts', bits.join(', ')));
      d.appendChild(sum);
      if (s.episodes) {
        var eps = el('div', 'wl-eps');
        eps.setAttribute('role', 'group');
        eps.setAttribute('aria-label', name + ': press an episode to mark it and every one before it seen');
        for (var e = 1; e <= s.episodes; e++) {
          (function (e) {
            var on = e <= seen;
            var b = button('wl-ep' + (on ? ' on' : '') + (t.next && t.next.season === s.n && t.next.episode === e ? ' is-next' : ''),
              String(e), function () { tickTo(t, s.n, on && e === seen ? e - 1 : e); });
            b.dataset.k = 'ep-' + s.n + '-' + e;
            b.setAttribute('aria-pressed', on ? 'true' : 'false');
            b.setAttribute('aria-label', 'Episode ' + e + (on ? ', seen' : ''));
            eps.appendChild(b);
          })(e);
        }
        d.appendChild(eps);
        var row = el('div', 'wl-season-acts');
        if (seen < s.episodes) {
          row.appendChild(help(button('ctl small', 'All of season ' + s.n + ' seen', function () { tickTo(t, s.n, s.episodes); }), 'c-wl-season-all'));
        }
        if (seen) {
          row.appendChild(help(button('ctl small', 'None of it seen', function () { tickTo(t, s.n, 0); }), 'c-wl-season-none'));
        }
        d.appendChild(row);
      }
      wrap.appendChild(d);
    });
    return wrap;
  }

  function editForm(t) {
    var form = el('form', 'wl-edit');
    form.setAttribute('aria-label', 'Edit the details of ' + t.title);
    var grid = el('div', 'wl-edit-grid');
    var fields = {};
    function add(name, label, value, opts) {
      var f = textField(label, value, opts || {}, function () {});
      fields[name] = f.querySelector('input,textarea');
      grid.appendChild(f);
    }
    add('title', 'Title', t.title);
    var kind = select('Kind', t.kind, Object.keys(KIND).map(function (k) { return [k, KIND[k]]; }), function () {});
    fields.kind = kind.querySelector('select');
    grid.appendChild(kind);
    add('year', 'Year', t.year, { type: 'number' });
    add('end_year', 'Year it ended (a show)', t.end_year, { type: 'number' });
    add('runtime', serial(t) ? 'Minutes an episode' : 'Minutes', t.runtime, { type: 'number' });
    add('genres', 'Genres', (t.genres || []).join(', '), { placeholder: 'Drama, History' });
    add('seasons', 'Episodes in each season', (t.seasons || []).map(function (s) { return s.episodes; }).join(', '),
        { placeholder: 'For a show: 8, 6' });
    add('rating', 'Public rating out of 10', t.rating, { type: 'number' });
    form.appendChild(grid);
    form.appendChild(textField('About it', t.overview, { area: true }, function () {}));
    fields.overview = form.querySelector('textarea');
    var acts = el('div', 'wl-acts');
    var go = help(el('button', 'ctl wl-primary', 'Save the details'), 'c-wl-edit-save');
    go.type = 'submit';
    acts.appendChild(go);
    acts.appendChild(help(button('ctl small', 'Cancel', function () { W.editing = false; draw(); toast('Nothing was changed.'); }), 'c-wl-edit-cancel'));
    form.appendChild(acts);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var old = {};
      (t.seasons || []).forEach(function (s) { old[s.n] = s; });
      var seasons = fields.seasons.value.split(/[,\s]+/).filter(Boolean).map(function (n, i) {
        var was = old[i + 1] || {};
        return { n: i + 1, name: was.name || '', episodes: parseInt(n, 10) || 0, year: was.year || null };
      });
      var body = { title: fields.title.value, kind: fields.kind.value, year: fields.year.value || null,
                   end_year: fields.end_year.value || null, runtime: fields.runtime.value || null,
                   genres: fields.genres.value, rating: fields.rating.value || null, overview: fields.overview.value,
                   seasons: seasons };
      act(api('/') + t.number, body, function () { W.editing = false; toast('The details are saved.'); });
    });
    return form;
  }

  // Where to watch, from JustWatch (step 202-06): asked by Rouh when a title is opened and what is kept is a day
  // old or was never asked; the page draws what came back, logos kept by Rouh.
  function askWhere(t, force) {
    if (!t.looked_up || W.whereBusy) { return; }
    if (!force && (W.whereAsked[t.number] || (t.where_at && Date.now() / 1000 - t.where_at < 86400))) { return; }
    W.whereAsked[t.number] = 1; W.whereBusy = t.number; delete W.whereErr[t.number];
    ask(api('/') + t.number + '/where', force ? { force: true } : {}).then(function (j) {
      W.whereBusy = 0;
      if (j.item) { put(j.item); }
      draw();
    }).catch(function (e) {
      W.whereBusy = 0; W.whereErr[t.number] = e.message || 'JustWatch could not be reached.';
      draw();
    });
  }

  function logoOf(o) {
    var box = el('span', 'wl-logo');
    box.setAttribute('aria-hidden', 'true');
    if (o.logo_src) {
      var img = el('img');
      img.alt = '';
      img.loading = 'lazy';
      img.addEventListener('error', function () { box.textContent = initials(o.service); box.classList.add('is-none'); });
      img.src = o.logo_src;
      box.appendChild(img);
    } else { box.textContent = initials(o.service); box.classList.add('is-none'); }
    return box;
  }

  function whereBlock(t) {
    var sec = el('section', 'wl-where wl-sec');
    sec.id = 'wlWhere';
    sec.setAttribute('aria-labelledby', 'wlWhereH');
    var head = el('div', 'wl-sec-head');
    var h = el('h4', 'wl-h', 'Where to watch');
    h.id = 'wlWhereH';
    head.appendChild(h);
    sec.appendChild(head);
    var cs = t.where_to_watch || [];
    var busy = W.whereBusy === t.number;
    if (!t.looked_up) {
      sec.appendChild(el('p', 'wl-hint', 'Look up its details first: then Rouh finds where it streams.'));
      return sec;
    }
    if (!cs.length) {
      var p = el('p', 'wl-hint', busy ? 'Asking JustWatch where it streams...' : W.whereErr[t.number]
        ? 'JustWatch could not be reached, so where it streams is not known yet.' : 'Not asked yet.');
      sec.appendChild(p);
      if (!busy) { sec.appendChild(button('ctl wl-try', 'Try again', function () { askWhere(t, true); })); }
      return sec;
    }
    var cols = el('div', 'wl-where-cols');
    cs.forEach(function (c) {
      var col = el('div', 'wl-where-col');
      col.dataset.country = c.country;
      col.setAttribute('role', 'group');
      col.setAttribute('aria-label', c.said);
      col.appendChild(el('h5', 'wl-where-h', c.said));
      if (!c.offers.length) {
        col.appendChild(el('p', 'wl-hint', 'Not streaming, for rent or for sale here, as far as JustWatch knows.'));
      } else {
        var ul = el('ul', 'wl-offers');
        c.offers.forEach(function (o) {
          var li = el('li');
          var a = el('a', 'wl-offer');
          a.href = o.url || c.link;
          a.target = '_blank';
          a.rel = 'noopener';
          a.appendChild(logoOf(o));
          var tx = el('span', 'wl-offer-text');
          tx.appendChild(el('span', 'wl-offer-name', o.service));
          var how = [o.kind_said + (o.price ? ' ' + o.price : '')];
          if (o.quality) { how.push(o.quality); }
          tx.appendChild(el('span', 'wl-offer-how', how.join(', ')));
          if (c.country === 'BG' && (o.bg_audio || o.bg_subs)) {
            tx.appendChild(el('span', 'wl-offer-bg', o.bg_audio ? 'Bulgarian audio' + (o.bg_subs ? ' and subtitles' : '') : 'Bulgarian subtitles'));
          }
          a.appendChild(tx);
          a.setAttribute('aria-label', o.service + ', ' + how.join(', ') + ', ' + c.said.toLowerCase() + ' (opens in a new tab)');
          li.appendChild(a);
          ul.appendChild(li);
        });
        col.appendChild(ul);
      }
      var jw = el('a', 'wl-out wl-jw');
      jw.href = c.link; jw.target = '_blank'; jw.rel = 'noopener';
      jw.appendChild(icon(I.link, 14));
      jw.appendChild(document.createTextNode('JustWatch, ' + c.said.replace(/^In /, '')));
      col.appendChild(jw);
      cols.appendChild(col);
    });
    sec.appendChild(cols);
    var src = el('p', 'wl-dim wl-where-src', busy ? 'Asking JustWatch again...' : 'From JustWatch' + (t.where_at ? ', ' + day(t.where_at) : '') + '.');
    sec.appendChild(src);
    return sec;
  }

  // The first service that streams it, in Bulgaria first: the Open press of the button group.
  function bestStream(t) {
    var order = ['BG', 'US'];
    for (var k = 0; k < order.length; k++) {
      var c = (t.where_to_watch || []).filter(function (x) { return x.country === order[k]; })[0];
      var o = c && c.offers.filter(function (x) { return x.kind === 'stream' || x.kind === 'free' || x.kind === 'ads'; })[0];
      if (o && o.url) { return o; }
    }
    return null;
  }

  // More (step 202-06: "Move those buttons up ... and combine all buttons"): one menu in the button group.
  function moreMenu(t) {
    var wrap = el('div', 'wl-more-wrap');
    var mb = button('ctl wl-ghost wl-more-b', '', function () { W.moreOpen = !W.moreOpen; draw(); var f = document.querySelector('#wlMoreMenu button, #wlMoreMenu select'); if (W.moreOpen && f) { f.focus(); } });
    mb.id = 'wlMoreB';
    mb.setAttribute('aria-expanded', W.moreOpen ? 'true' : 'false');
    mb.setAttribute('aria-controls', 'wlMoreMenu');
    mb.appendChild(icon(I.more));
    mb.appendChild(document.createTextNode('More'));
    wrap.appendChild(mb);
    if (!W.moreOpen) { return wrap; }
    var menu = el('div', 'wl-more-menu');
    menu.id = 'wlMoreMenu';
    menu.setAttribute('role', 'group');
    menu.setAttribute('aria-label', 'More for ' + t.title);
    menu.addEventListener('keydown', function (e) { if (e.key === 'Escape') { W.moreOpen = false; draw(); var b = $('wlMoreB'); if (b) { b.focus(); } } });
    {
      var ed = help(button('wl-menu-i', '', function () { W.moreOpen = false; W.editing = true; draw(); var f = document.querySelector('.wl-edit input'); if (f) { f.focus(); } }), 'c-wl-menu-edit');
      ed.appendChild(icon(I.edit, 16));
      ed.appendChild(document.createTextNode('Edit the details'));
      menu.appendChild(ed);
    }
    var re = help(button('wl-menu-i', '', function () { W.moreOpen = false; refresh(t); }), 'c-wl-menu-lookup');
    re.appendChild(icon(I.refresh, 16));
    re.appendChild(document.createTextNode('Look up its details again'));
    re.title = 'Fills in the poster, length, seasons and where to watch again; your notes, rating and tags stay';
    menu.appendChild(re);
    if (t.can_remove !== false) {
      var rm = help(button('wl-menu-i wl-remove', '', function () { W.moreOpen = false; remove(t); }), 'c-wl-menu-remove');
      rm.appendChild(icon(I.trash, 16));
      rm.appendChild(document.createTextNode(guest() ? 'Take it off this list' : 'Remove from the watch list'));
      menu.appendChild(rm);
    }
    wrap.appendChild(menu);
    return wrap;
  }

  function toggle(label, on, run, hint) {
    var b = button('ctl wl-switch' + (on ? ' is-on' : ''), '', run);
    b.dataset.k = 'switch-' + label;
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    var mark = el('span', 'wl-switch-mark');
    mark.setAttribute('aria-hidden', 'true');
    if (on) { mark.appendChild(icon(I.check, 14)); }
    b.appendChild(mark);
    b.appendChild(document.createTextNode(label));
    b.title = hint;
    return b;
  }

  function drawDetail(into) {
    var t = find(W.detail);
    if (!t) { return; }
    askWhere(t, false);
    var d = el('section', 'wl-detail');
    d.id = 'wlDetail';
    d.dataset.n = String(t.number);
    d.setAttribute('role', 'region');
    d.setAttribute('aria-label', t.title);
    var bar = el('div', 'wl-detail-bar');
    var back = button('ctl small wl-back', '', function () { closeDetail(); });
    back.appendChild(icon(I.back));
    back.appendChild(document.createTextNode('Back to the list'));
    bar.appendChild(back);
    var saved = el('span', 'wl-saved', W.saved);
    saved.id = 'wlSaved';
    saved.setAttribute('aria-live', 'polite');
    bar.appendChild(saved);
    d.appendChild(bar);

    // The hero: the poster, and beside it what it is, its tags and what it is about (step 202-06: About "in
    // the right column on top, under" the cast).
    var hero = el('div', 'wl-hero');
    hero.appendChild(poster(t, 'is-big'));
    var info = el('div', 'wl-hero-info');
    var h = el('h4', 'wl-detail-title', t.title);
    h.id = 'wlDetailTitle';
    h.tabIndex = -1;
    info.appendChild(h);
    var f = [facts(t)];
    if (t.runtime) { f.push(mins(t.runtime) + (serial(t) ? ' an episode' : '')); }
    if (serial(t) && t.seasons.length) { f.push(counted(t.seasons.length, 'season', 'seasons') + ', ' + counted(t.episodes, 'episode', 'episodes')); }
    info.appendChild(el('p', 'wl-detail-facts', f.join(', ')));
    if (t.rating) { info.appendChild(el('p', 'wl-detail-facts', t.rating.toFixed(1) + ' out of 10 on ' + (t.rating_from || 'the web'))); }
    info.appendChild(tagRow(t));
    if (t.cast) { info.appendChild(el('p', 'wl-detail-cast', t.cast)); }
    if (t.overview) {
      var ov = el('div', 'wl-about');
      var long = t.overview.length > 180;
      var txt = el('p', 'wl-about-text' + (long && !W.aboutOpen ? ' is-clamped' : ''), t.overview);
      txt.id = 'wlAbout';
      ov.appendChild(txt);
      if (long) {
        var rm = button('wl-inline', W.aboutOpen ? 'Less' : 'Read more', function () { W.aboutOpen = !W.aboutOpen; draw(); });
        rm.setAttribute('aria-expanded', W.aboutOpen ? 'true' : 'false');
        rm.setAttribute('aria-controls', 'wlAbout');
        ov.appendChild(rm);
      }
      info.appendChild(ov);
    }
    if (!guest()) {
      // Step 202-08: which lists it is on, a press that opens them.
      var onl = button('wl-inline wl-detail-on', 'On ' + onWords(t), function () { openSheet('title', t.number, 'lists-main-' + t.number); },
        'On ' + onWords(t) + ': change its lists');
      onl.setAttribute('aria-haspopup', 'dialog');
      info.appendChild(onl);
    }
    if (!t.looked_up) {
      var nl = el('div', 'wl-notlooked');
      nl.appendChild(el('p', 'wl-hint', 'It has only its name so far.'));
      var lu = help(button('ctl small', '', function () { refresh(t); }), 'c-wl-lookup');
      lu.appendChild(icon(I.refresh, 14));
      lu.appendChild(document.createTextNode('Look up its details'));
      nl.appendChild(lu);
      info.appendChild(nl);
    }
    hero.appendChild(info);
    d.appendChild(hero);

    // One group of buttons (step 202-06): the next press, the two switches, Put first, Open, and More.
    var acts = el('div', 'wl-acts wl-detail-acts');
    acts.setAttribute('role', 'group');
    acts.setAttribute('aria-label', 'What to do with ' + t.title);
    if (serial(t) && t.next) {
      var main = help(button('ctl wl-primary', '', function () { stepOn(t); }), 'c-wl-detail-next');
      main.appendChild(icon(I.check));
      main.appendChild(document.createTextNode('Seen ' + epWords(t.next)));
      main.setAttribute('aria-label', 'Mark season ' + t.next.season + ', episode ' + t.next.episode + ' seen');
      acts.appendChild(main);
    } else if (seenIt(t) && (!onNext(t) || (serial(t) && t.episodes))) {
      // Watch again (step 202-04), one press: first in Up next, a show's episodes unticked.
      var ag = help(button('ctl wl-primary', '', function () { watchAgain(t); }), 'c-wl-detail-again');
      ag.appendChild(icon(I.again));
      ag.appendChild(document.createTextNode('Watch again'));
      ag.title = 'Put it first in Up next' + (serial(t) ? ', every episode unticked' : '');
      acts.appendChild(ag);
    }
    acts.appendChild(toggle('Watched', seenIt(t), function () { setWatched(t, !seenIt(t)); },
      seenIt(t) ? 'Watched: press to turn it off' : 'Not watched: press when you have seen it'));
    acts.appendChild(toggle('To watch', onNext(t), function () { setUpNext(t, !onNext(t)); },
      onNext(t) ? 'On Up next: press to take it off' : 'Not on Up next: press to put it on'));
    if (onNext(t)) {
      var front = help(button('ctl wl-ghost', '', function () {
        act(api('/') + t.number + '/front', {}, function (j) { toast(j.item.title + ' is first in Up next.'); });
      }), 'c-wl-put-first');
      front.appendChild(icon(I.up));
      front.appendChild(document.createTextNode('Put first'));
      front.title = 'Put it first in Up next';
      acts.appendChild(front);
    }
    var best = bestStream(t);
    if (best || t.where_url) {
      var go = el('a', 'ctl wl-ghost');
      go.href = best ? best.url : t.where_url;
      go.target = '_blank';
      go.rel = 'noopener';
      go.appendChild(icon(I.play));
      go.appendChild(document.createTextNode('Open ' + (best ? best.service : t.where || 'it')));
      acts.appendChild(go);
    }
    var ml = listButton(t, 'main');
    if (ml) { acts.appendChild(ml); }
    if (!(W.data && W.data.read_only)) { acts.appendChild(moreMenu(t)); }
    d.appendChild(acts);
    if (W.editing) { d.appendChild(editForm(t)); }
    if (serial(t) && t.episodes) {
      var p = progress(t, 'is-wide');
      if (p) { d.appendChild(p); }
    }

    // My rating: ten numbers on one line, a tap is the rating.
    var rate = el('section', 'wl-rate wl-sec');
    rate.id = 'wlRate';
    rate.setAttribute('aria-labelledby', 'wlRateH');
    var rh = el('h4', 'wl-h', 'My rating');
    rh.id = 'wlRateH';
    rate.appendChild(rh);
    rate.appendChild(ratePad(t));
    var others = sharedOf(t) ? (t.others || []) : [];
    if (others.length) {
      var ul = el('ul', 'wl-raters');
      ul.setAttribute('aria-label', 'Their ratings');
      others.forEach(function (o) {
        var r = el('li', 'wl-rater');
        r.appendChild(face(o.name));
        r.appendChild(el('span', 'wl-rater-name', o.name));
        r.appendChild(score(o.rating, o.name) || el('span', 'wl-dim', 'not rated yet'));
        if (o.note) { r.appendChild(el('p', 'wl-rater-note', o.note)); }
        ul.appendChild(r);
      });
      rate.appendChild(ul);
    }
    d.appendChild(rate);

    d.appendChild(whereBlock(t));
    if (serial(t) && t.seasons.length) { d.appendChild(seasonsBlock(t)); }

    var notes = el('section', 'wl-sec wl-notes wl-mine');
    notes.appendChild(el('h4', 'wl-h', sharedOf(t) ? 'My notes' : 'Notes'));
    if (sharedOf(t)) {
      var sb = el('label', 'wl-check');
      var cb = el('input');
      cb.type = 'checkbox'; cb.checked = !!t.seen_before;
      cb.addEventListener('change', function () { save(t, { seen_before: cb.checked }, cb.checked ? 'Marked: you have seen it before' : 'Saved'); });
      sb.appendChild(cb);
      sb.appendChild(el('span', '', 'I have seen it before, on my own'));
      notes.appendChild(sb);
    }
    notes.appendChild(textField('Recommended by', t.recommended_by, { placeholder: 'Who told you about it' },
      function (v) { save(t, { recommended_by: v }); }));
    notes.appendChild(textField(sharedOf(t) ? 'What I think' : 'Notes', t.notes, { area: true, placeholder: 'Anything to remember about it' },
      function (v) { save(t, { notes: v }); }));
    d.appendChild(notes);

    var lk = el('section', 'wl-sec');
    lk.appendChild(el('h4', 'wl-h', 'Links'));
    var outs = el('div', 'wl-outs');
    outs.appendChild(linkOut(t.links.trailer, 'Trailer'));
    if (t.links.imdb) { outs.appendChild(linkOut(t.links.imdb, 'IMDb')); }
    if (t.links.wiki) { outs.appendChild(linkOut(t.links.wiki, 'Wikipedia')); }
    lk.appendChild(outs);
    d.appendChild(lk);

    var when = ['Added ' + day(t.added_at) + (sharedOf(t) ? ' by ' + (t.added_by_name || 'you') : '')];
    if (t.started_at) { when.push('started ' + day(t.started_at)); }
    d.appendChild(el('p', 'wl-dim wl-when', when.join(', ') + '.'));
    into.appendChild(d);
  }

  function drawToast() {
    var view = $('watchView');
    if (!view) { return; }
    var old = $('wlToast');
    if (!W.toast) { if (old) { old.remove(); } return; }
    var t = old || el('div', 'wl-toast');
    t.id = 'wlToast';
    t.setAttribute('role', 'status');
    t.textContent = '';
    t.appendChild(el('span', 'wl-toast-text', W.toast.text));
    if (W.toast.rate) {
      var rt = W.toast.rate;
      t.appendChild(button('wl-toast-undo', 'Rate it', function () {
        W.toast = null; drawToast();
        if (W.detail !== rt.number) { openDetail(rt.number); }
        var first = document.querySelector('#wlRate .wl-num');
        var r = $('wlRate');
        if (r) { r.scrollIntoView({ block: 'center' }); }
        if (first) { first.focus({ preventScroll: true }); }
      }, 'Rate ' + rt.title + ' out of 10'));
    }
    if (W.toast.undo) {
      var undo = W.toast.undo;
      t.appendChild(button('wl-toast-undo', W.toast.label || 'Undo', function () { W.toast = null; drawToast(); undo(); }));
    }
    t.appendChild(button('wl-toast-x', '', function () { W.toast = null; drawToast(); }, 'Dismiss'));
    t.lastChild.appendChild(icon(I.close, 14));
    if (!old) { view.appendChild(t); }
  }

  function draw() {
    var body = $('watchBody');
    var meta = $('watchMeta');
    if (!body) { return; }
    var keep = document.activeElement && document.activeElement.id;
    var keyed = document.activeElement && document.activeElement.dataset && document.activeElement.dataset.k;
    var at = keep === 'wlSearch' || keep === 'wlAddQ' || keep === 'wlTagIn' ? document.activeElement.selectionStart : null;
    var scroll = body.scrollTop;
    var oldD = $('wlDetail');
    var dScroll = oldD && W.detail && oldD.dataset.n === String(W.detail) ? oldD.scrollTop : null;
    W.drawN += 1;
    body.textContent = '';
    if (meta) { meta.textContent = ''; }
    var page = el('div', 'wl-page' + (W.detail ? ' has-detail' : '') + (W.data && W.data.read_only ? ' is-readonly' : ''));
    var main = el('div', 'wl-main');
    if (W.detail) { main.setAttribute('aria-hidden', narrowNow() ? 'true' : 'false'); }
    if (W.gone) {
      var g = el('div', 'wl-empty wl-empty-first');
      if (W.away) {
        // Step 202-10: a list another Rouh shared is gone (left, taken off, or no longer shared): back to the person's own.
        drawLists(main);
        g.appendChild(el('p', 'wl-lede', W.gone));
        var home = button('ctl small', 'Back to your lists', function () { goHome('all'); });
        home.id = 'wlGoneHome';
        g.appendChild(home);
      } else {
        g.appendChild(el('p', 'wl-lede', W.gone));
        var to = el('a', 'ctl small', 'Everything shared with you');
        to.href = '/shared';
        g.appendChild(to);
      }
      main.appendChild(g);
      page.appendChild(main);
      body.appendChild(page);
      drawToast();
      return;
    }
    if (W.loading) {
      main.appendChild(el('p', 'wl-lede', 'Reading your watch list...'));
    } else if (W.error && !W.data) {
      main.appendChild(el('p', 'wl-error', W.error));
      main.appendChild(help(button('ctl small', 'Try again', function () { load(); }), 'c-wl-try-again'));
    } else if (W.data) {
      // Step 202-05: the sentence that counts the list, and Add a title shaped like the box it opens.
      // New list sits at the end of the lists strip, Share on the line that says who sees the list.
      var top = el('div', 'wl-top');
      top.appendChild(el('h2', 'wl-headline', headline()));
      if (!W.adding && !(W.data.read_only)) {
        var add = button(counts().all ? 'wl-addfield' : 'ctl wl-primary wl-add-btn', '', startAdd);
        add.id = 'wlAddBtn';
        add.appendChild(icon(I.plus));
        add.appendChild(el('span', 'wl-addfield-text', 'Add a title'));
        if (counts().all) { add.appendChild(el('span', 'wl-addfield-hint', 'film or show')); }
        top.appendChild(add);
      }
      if (counts().all) {
        // Step 202-05 (Vesela): the search is one press from the top, where she looked for it.
        var findb = button('ctl wl-findb', '', function () {
          var si = $('wlSearch');
          if (si) { si.scrollIntoView({ block: 'center' }); si.focus({ preventScroll: true }); }
        });
        findb.appendChild(icon(I.search));
        findb.appendChild(document.createTextNode('Search'));
        top.appendChild(findb);
      }
      main.appendChild(top);
      drawLists(main);
      drawArrived(main);
      drawPeople(main);
      if (W.adding) { drawAdd(main); }
      if (counts().all) {
        drawTonight(main);
        drawList(main);
      } else if (!W.adding) {
        var empty = el('div', 'wl-empty wl-empty-first');
        var l = shownList() || (guest() ? lists()[0] : null);
        if (l) {
          empty.appendChild(el('p', 'wl-lede', guest()
            ? 'Nothing on this list yet, so Tonight has nothing to pick. Add the first title: ' + l.owner_name + ' sees it here too.'
            : 'Nothing on ' + l.name + ' yet, so Tonight has nothing to pick. Pick titles you have, or add a new one.'));
          if (!guest() && items().length) {
            var pe = pickButton(String(l.id));
            pe.className = 'ctl wl-primary wl-pickb';
            empty.appendChild(pe);
          }
        } else if (W.list === '0' && items().length) {
          empty.appendChild(el('p', 'wl-lede', 'Nothing is on My list: your titles are on your other lists.'));
          var pm = pickButton('0');
          pm.className = 'ctl wl-primary wl-pickb';
          empty.appendChild(pm);
        } else {
          empty.appendChild(el('p', 'wl-lede', 'Keep the films and shows you want to watch here. Add one, or say to Rouh: "add Severance to my watch list".'));
        }
        main.appendChild(empty);
      }
    }
    page.appendChild(main);
    if (W.detail && W.data) { drawDetail(page); }
    body.appendChild(page);
    // The sheet first, so a tick pressed in it keeps its focus (step 202-08).
    drawSheet($('watchView'));
    body.scrollTop = scroll;
    var newD = $('wlDetail');
    if (newD && dScroll != null) { newD.scrollTop = dScroll; }
    if (keyed && !(keep && $(keep))) {
      var kb = (newD && newD.querySelector('[data-k="' + keyed + '"]')) || document.querySelector('#wlSheet [data-k="' + keyed + '"]') ||
        document.querySelector('.wl-main [data-k="' + keyed + '"]');
      if (kb) { kb.focus({ preventScroll: true }); }
    }
    if (keep && $(keep) && keep !== 'wlDetailTitle') {
      var f = $(keep);
      f.focus({ preventScroll: true });
      if (at != null && f.setSelectionRange) { try { f.setSelectionRange(at, at); } catch (e) { /* a field without a caret */ } }
    }
    drawToast();
  }

  function narrowNow() { var b = $('watchBody'); return !!b && b.clientWidth <= 1000; }

  // Escape closes a title's page and the add box before the layer itself.
  document.addEventListener('keydown', function (e) {
    if (!W.open || e.key !== 'Escape') { return; }
    if (W.sheet && W.sheet.closePeople) { e.preventDefault(); e.stopImmediatePropagation(); W.sheet.closePeople(); return; }
    if (W.sheet) { e.preventDefault(); e.stopImmediatePropagation(); closeSheet(); return; }
    if (W.detail) { e.preventDefault(); e.stopImmediatePropagation(); closeDetail(); return; }
    if (W.adding) { e.preventDefault(); e.stopImmediatePropagation(); stopAdd(); }
  }, true);

  window.RouhWatch = {
    /** @param {string} [number] one title to open, from /watch/<number> */
    shown: function (number) {
      var said = String(number || '');
      var am = /^a(\d+)(?:-(\d+))?$/.exec(said);
      if (am) {
        // Step 202-10: /watch/a<list>[-<title>], a list another Rouh shares with this one.
        var aid = parseInt(am[1], 10), an = parseInt(am[2] || '0', 10) || 0;
        W.open = true;
        if (W.away !== aid) { openAway(aid, an); return; }
        if (an !== W.detail) { W.detail = an; W.editing = false; }
        if (!W.data) { load(); } else { draw(); }
        return;
      }
      if (W.away) { W.open = true; goHome(remembered()); }
      var n = parseInt(number || '0', 10) || 0;
      var first = !W.open;
      W.open = true;
      if (n !== W.detail) { W.detail = n; W.editing = false; }
      if (first || !W.data) { load(); } else { draw(); }
      // The other person has no live line to Rouh: their page reads the list again every 30 s.
      if (guest() && !W.poll) {
        W.poll = setInterval(function () {
          if (W.open && !W.gone && !W.sheet && !W.editing && !W.adding && !document.hidden &&
              !(document.activeElement && /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName))) { load(true); }
        }, 30000);
      }
    },
    hidden: function () {
      W.open = false; W.adding = false; W.toast = null;
      drawToast();
    },
    // The list changed, here or on another screen of theirs, or by voice: read it again.
    moved: function () {
      if (!W.open) { return; }
      // A list another Rouh shared that is gone stays said as gone; only the person's own lists are read again.
      if (!(W.away && W.gone)) { load(true); }
      // A list another Rouh shares, shown: the person's own lists (and the strip) read again too.
      if (W.away) { ask('/api/watch').then(function (j) { W.home = j; draw(); }).catch(function () { /* next time */ }); }
    },
    viewing: function () { return addr(W.detail); }
  };

  var x = $('watchClose');
  if (x) { x.addEventListener('click', function () { if (host().close) { host().close(); } }); }
})();
