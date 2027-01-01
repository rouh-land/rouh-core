/* Travel (`rouh/travel.py`, `rouh/web/travel.py`), at /travel: a packing list that knows which trip it is for.

   ‹owner›, 1 January 2027, of the list he kept in Notion: "I can just pack luggage without thinking about what to
   take." `/travel` is the trip that matters now, `/travel/<n>` one trip (once it is over, its one question),
   `/travel/<n>/door` what is checked at the front door, `/travel/new` a trip begun by hand and `/travel/list` the
   whole list under every trip.

   Things are laid out like clothes on a bed: each is a button, pressed as it goes in. A press is drawn at once and kept
   in `Q` until Rouh has it, so a bad connection at the door loses nothing. Reads `GET /api/travel...`; writes
   `POST /api/travel/<n>` and `POST /api/travel/list`, one change each. Styles are in travelpage.css. */
(function () {
  'use strict';

  var API = '/api/travel', KEPT = 'rouh-travel-unsaved';
  /** @type {any} */
  var S = { shown: false, view: '', home: null, trip: null, list: null, error: '', seq: 0, change: false, more: false, menu: false,
    days: false, edit: '', group: '', missed: [], unused: {}, form: null, toast: null, toastTimer: 0, busy: false, offline: false, polls: 0, noteTimer: 0, folded: null, late: {}, toastAt: 0 };
  /** What was pressed and is not with Rouh yet, oldest first: {trip, op}. @type {any[]} */
  var Q = [];
  var sending = false, retry = 0;

  /** @param {string} d @param {string} [cls] */
  function ico(d, cls) { return '<svg class="trv-ico' + (cls ? ' ' + cls : '') + '" viewBox="0 0 24 24" aria-hidden="true"><path d="' + d + '"/></svg>'; }
  var TICK = ico('m5 12.5 4.5 4.5L19 7.5'), BACK = ico('M14.5 6 8.5 12l6 6'), DOTS = ico('M5.5 12h.01M12 12h.01M18.5 12h.01', 'dots'),
    PEN = ico('M4.5 19.5l1-4.2L16.2 4.600a1.900 1.900 0 0 1 2.700 0l.5.5a1.900 1.900 0 0 1 0 2.700L8.700 18.500z'), CROSS = ico('M7 7l10 10M17 7 7 17'),
    PLUS = ico('M12 6v12M6 12h12'), LESS = ico('M6 12h12');

  /** @param {any} s */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return /** @type {any} */ ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }
  /** @param {string} id @returns {any} */
  function $(id) { return document.getElementById(id); }
  function host() { return /** @type {any} */ (window).RouhTravelHost || {}; }
  /** @param {string} view */
  function go(view) { if (host().go) host().go(view); else shown(view); }
  /** @param {number} n @param {string} one @param {string} [more] */
  function many(n, one, more) { return n + ' ' + (n === 1 ? one : more || one + 's'); }

  /** @param {string} path @param {any} [payload] @returns {Promise<any>} */
  function call(path, payload) {
    /** @type {any} */
    var opts = { method: payload ? 'POST' : 'GET', credentials: 'same-origin', headers: { Accept: 'application/json' } };
    if (payload) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(payload); opts.keepalive = true; }
    return fetch(API + path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw Object.assign(new Error(j.error || 'Rouh answered with an error (' + r.status + ').'), { said: r.status <= 500 });
        return j;
      });
    });
  }

  /* ---- what was pressed, until Rouh has it ---- */

  function keepQ() { try { if (Q.length) localStorage.setItem(KEPT, JSON.stringify(Q)); else localStorage.removeItem(KEPT); } catch (e) { /* kept in the page alone */ } }
  function readQ() { try { var got = JSON.parse(localStorage.getItem(KEPT) || '[]'); if (Array.isArray(got) && !Q.length) Q = got; } catch (e) { /* nothing was kept */ } }

  /** One change drawn on a trip, the way Rouh makes it. @param {any} t @param {any} op */
  function apply(t, op) {
    var rows = all(t), one = rows.find(function (i) { return i.id === op.item; });
    if (op.act === 'pack' && one) one.in = op.on;
    else if (op.act === 'count' && one) one.n = op.n;
    else if (op.act === 'out' && one) {
      t.groups.forEach(function (/** @type {any} */ g) { g.items = g.items.filter(function (/** @type {any} */ i) { return i !== one; }); });
      if (!one.extra) t.out.push({ id: one.id, words: one.words, why: '' });
    } else if (op.act === 'group') t.switches.forEach(function (/** @type {any} */ s) { if (s.id === op.group) s.on = op.on; });
  }
  /** Every thing on a trip, the door's too. @param {any} t @returns {any[]} */
  function all(t) { return t.groups.reduce(function (/** @type {any[]} */ a, /** @type {any} */ g) { return a.concat(g.items); }, []).concat(t.door); }

  /** @param {any} t @param {any} op */
  function push(t, op) {
    apply(t, op);
    Q.push({ trip: t.id, op: op });
    keepQ();
    send();
  }
  function send() {
    if (sending || !Q.length) return;
    sending = true;
    clearTimeout(retry);
    var first = Q[0];
    call('/' + first.trip, first.op).then(function (t) {
      Q.shift();
      keepQ();
      sending = false;
      away(false);
      if (Q.length) { send(); return; }
      took(t, first.op.act === 'pack' || first.op.act === 'count');
    }).catch(function (e) {
      sending = false;
      if (e.said) { Q.shift(); keepQ(); toast(e.message); if (Q.length) send(); else load(); return; }
      away(true);
      retry = window.setTimeout(send, 4000);
    });
  }
  /** @param {boolean} is */
  function away(is) {
    if (S.offline === is) return;
    S.offline = is;
    var line = $('travelAway');
    if (line) line.hidden = !is;
  }
  /** A trip as Rouh has it now. @param {any} t @param {boolean} [same] nothing on it moved, so nothing is drawn again */
  function took(t, same) {
    if (!S.trip || S.trip.id !== t.id) return;
    S.trip = t;
    if (S.home && S.home.trip && S.home.trip.id === t.id) S.home.trip = t;
    if (same && !t.choosing) count(); else draw();
  }

  /* ---- reading ---- */

  function load() {
    var view = S.view, seq = ++S.seq, n = parseInt(view, 10);
    S.error = '';
    draw();
    if (view === 'new') return;
    call(view === 'list' ? '/list' : n ? '/' + n : '').then(function (j) {
      if (seq !== S.seq) return;
      if (view === 'list') S.list = j;
      else {
        if (!n) S.home = j;
        S.trip = n ? j : j.trip;
        if (S.trip) Q.forEach(function (q) { if (q.trip === S.trip.id) apply(S.trip, q.op); });
      }
      if (S.trip && !S.folded) fold();
      draw();
      // Rouh is choosing the groups, or reading the calendar: look again until it has.
      if ((S.trip && (S.trip.choosing || S.trip.learned && S.trip.learned.sorting) || !n && j.reading) && S.polls++ < 20) setTimeout(function () { if (S.shown && seq === S.seq && !typing()) load(); }, 3000);
    }).catch(function (e) {
      if (seq !== S.seq) return;
      S.error = e.said ? e.message : 'There is no connection to Rouh.';
      draw();
    });
  }
  /** When the trip is opened, what is in already goes after what is not, and a group with everything in is one line. What is
   *  pressed from then on stays where it is, under the finger. */
  function fold() {
    S.folded = {};
    S.late = {};
    all(S.trip).forEach(function (/** @type {any} */ i) { if (i.in) S.late[i.id] = true; });
    S.trip.groups.forEach(function (/** @type {any} */ g) { if (g.items.length && g.items.every(function (/** @type {any} */ i) { return i.in; })) S.folded[g.id] = true; });
  }
  function typing() { var a = document.activeElement; return !!a && /INPUT|TEXTAREA|SELECT/.test(a.tagName) && !!$('travelBody') && $('travelBody').contains(a); }

  /* ---- drawing ---- */

  /** @param {string} cls @param {string} words @param {string} data @param {string} [label] */
  function btn(cls, words, data, label) { return '<button type="button" class="trv-btn ' + cls + '" ' + data + (label ? ' aria-label="' + esc(label) + '"' : '') + '>' + words + '</button>'; }

  /** @param {any} w */
  function weather(w) {
    if (!w) return '';
    var deg = function (/** @type {number} */ n) { return (n < 0 ? '−' + -n : n) + '°'; };
    return (w.kind === 'usual' ? 'Usually ' : '') + (w.low === w.high ? deg(w.low) : deg(w.low) + ' to ' + deg(w.high)) + (w.sky ? ', ' + esc(w.sky) : '');
  }
  /** A name too long for its side of the poster is set smaller, until its longest word and its lines fit. */
  function fit() {
    document.querySelectorAll('#travelBody .trv-words h2').forEach(function (x) {
      var h = /** @type {HTMLElement} */ (x);
      h.style.fontSize = '';
      for (var n = parseFloat(getComputedStyle(h).fontSize); n > 20 && (h.scrollWidth > h.clientWidth || h.offsetHeight > n * 2.1); n -= 2) h.style.fontSize = n - 2 + 'px';
    });
  }
  /** The poster on top of a page. @param {string} scene @param {string} title @param {string[]} lines @param {string} [corner] @param {string} [more] */
  function poster(scene, title, lines, corner, more) {
    var art = ($('travelBody').dataset[scene] || '');
    return '<header class="trv-poster ' + esc(scene) + (more ? ' does' : '') + '"><div class="trv-words"><h2>' + esc(title) + '</h2>' +
      lines.filter(Boolean).map(function (l) { return '<p>' + l + '</p>'; }).join('') + (more || '') + '</div>' +
      '<img src="' + esc(art) + '" alt="" width="900" height="703">' + (corner || '') + '</header>';
  }
  /** @param {any} t */
  function gone(t) {
    if (t.state === 'away') return many(t.nights, 'night') + ', under way';
    return many(t.nights, 'night') + ', ' + (t.away === 0 ? 'leaving today' : t.away === 1 ? 'leaving tomorrow' : 'leaving in ' + t.away + ' days');
  }

  /** One thing, to press as it goes in. @param {any} i */
  function thing(i) {
    var n = i.n ? '<b class="trv-n">' + i.n + '</b>' : '';
    if (S.change) {
      return '<li class="trv-chip change' + (i.in ? ' in' : '') + '">' + (i.n ? '<button type="button" class="trv-round" data-less="' + i.id + '" aria-label="One less: ' + esc(i.words) + '">' + LESS + '</button>' +
        '<span><b class="trv-n" data-n="' + i.id + '">' + i.n + '</b>' + esc(i.words) + '</span><button type="button" class="trv-round" data-plus="' + i.id + '" aria-label="One more: ' + esc(i.words) + '">' + PLUS + '</button>'
        : '<span>' + esc(i.words) + '</span>') +
        '<button type="button" class="trv-round out" data-out="' + i.id + '" aria-label="Leave out: ' + esc(i.words) + '">' + CROSS + '</button></li>';
    }
    return '<li><button type="button" class="trv-chip' + (i.b ? ' must' : '') + '" aria-pressed="' + !!i.in + '" data-pack="' + i.id + '">' + TICK + '<span>' + n + esc(i.words) + '</span></button></li>';
  }
  /** What was not in when the trip was opened, before what was. @param {any[]} items */
  function first(items) { return items.filter(function (i) { return !S.late[i.id]; }).concat(items.filter(function (i) { return S.late[i.id]; })); }
  /** @param {string} id @param {string} name @param {string} act */
  function adder(id, name, act) {
    return '<li class="trv-add"><form data-' + act + '="' + esc(id) + '"><input type="text" maxlength="120" autocomplete="off" enterkeyhint="done" placeholder="+ Add" aria-label="Add to ' + esc(name) + '"></form></li>';
  }
  /** @param {any} t */
  function switches(t) {
    if (t.choosing) return '<p class="trv-small" role="status">Choosing what fits this trip.</p>';
    var packed = all(t).some(function (i) { return i.in; }), on = t.switches.filter(function (/** @type {any} */ s) { return s.on; }), off = t.switches.length - on.length;
    var fold = packed && !S.more && off > 0;
    return '<div class="trv-switches" role="group" aria-label="What this trip is for">' + (fold ? on : t.switches).map(function (/** @type {any} */ s) {
      return '<button type="button" class="trv-switch" role="switch" aria-checked="' + !!s.on + '" data-switch="' + s.id + '">' + esc(s.name) + '</button>';
    }).join('') + (fold ? '<button type="button" class="trv-switch more" data-act="more">' + (on.length ? off + ' more' : 'Summer, winter, and more') + '</button>' : '') + '</div>';
  }
  /** @param {any} t */
  function menu(t) {
    if (!S.menu) return '';
    return '<div class="trv-menu">' + btn('', 'Change place or days', 'data-act="days"') + btn('', 'Unpack everything', 'data-act="again"') + btn('', 'Your whole list', 'data-go="list"') + btn('', 'Another trip', 'data-go="new"') +
      btn('', t.from === 'calendar' ? 'I am not going' : 'Remove this trip', 'data-act="dismiss"') + '</div>' + (S.days ? form(t) : '');
  }
  /** @param {any} t */
  function bag(t) {
    if (!S.folded) S.folded = {};
    var h = poster(t.scene, t.place, [esc(t.when), esc(gone(t)), weather(t.weather)],
      '<button type="button" class="trv-dots" data-act="menu" aria-expanded="' + S.menu + '" aria-label="More for this trip">' + DOTS + '</button>');
    h += menu(t) + switches(t);
    // Until the first thing is in, for nothing else says what a press does.
    if (!all(t).some(function (/** @type {any} */ i) { return i.in; })) h += '<p class="trv-small">Press each thing as it goes in the suitcase.</p>';
    h += '<div class="trv-groups">' + t.groups.map(function (/** @type {any} */ g) {
      if (S.folded[g.id] && g.items.every(function (/** @type {any} */ i) { return i.in; })) {
        return '<section class="trv-group in"><h3><button type="button" class="trv-h" data-unfold="' + g.id + '" aria-expanded="false">' + TICK + esc(g.name) + '</button></h3></section>';
      }
      return '<section class="trv-group"><h3>' + esc(g.name) + '</h3><ul class="trv-things">' + first(g.items).map(thing).join('') + adder(g.id, g.name, 'add') + '</ul></section>';
    }).join('') + '</div>';
    if (t.out.length) {
      var was = t.out.filter(function (/** @type {any} */ o) { return o.why === 'unused'; }), now = t.out.filter(function (/** @type {any} */ o) { return o.why !== 'unused'; });
      h += '<section class="trv-group trv-left"><h3>Left out</h3>' + [[now, ''], [was, 'You never used these last time:']].map(function (/** @type {any} */ p) {
        return p[0].length ? (p[1] ? '<p class="trv-small">' + p[1] + '</p>' : '') + '<ul class="trv-things">' + p[0].map(putBack).join('') + '</ul>' : '';
      }).join('') + '</section>';
    }
    return h;
  }

  /** @param {any} t */
  function door(t) {
    var left = bagLeft(t), done = !left && t.door.length > 0 && t.door.every(function (/** @type {any} */ i) { return i.in; });
    return btn('quiet trv-back', BACK + esc(t.place), 'data-go="' + t.id + '"') +
      poster('door', done ? 'Off you go' : esc(t.door_name), []) +
      '<ul class="trv-door">' + t.door.map(function (/** @type {any} */ i) {
        return '<li><button type="button" class="trv-big" aria-pressed="' + !!i.in + '" data-pack="' + i.id + '"><i>' + TICK + '</i><span>' + esc(i.words) + '</span></button></li>';
      }).join('') + '</ul>';
  }
  /** @param {any} t */
  function bagRows(t) { return t.groups.reduce(function (/** @type {any[]} */ a, /** @type {any} */ g) { return a.concat(g.items); }, []); }
  /** @param {any} t */
  function bagLeft(t) { return bagRows(t).filter(function (/** @type {any} */ i) { return !i.in; }).length; }

  /** The one question. @param {any} t */
  function back(t) {
    var took_ = t.groups.map(function (/** @type {any} */ g) {
      var in_ = g.items.filter(function (/** @type {any} */ i) { return i.in && !i.extra; });
      return in_.length ? '<h4>' + esc(g.name) + '</h4><ul class="trv-things">' + in_.map(function (/** @type {any} */ i) {
        return '<li><button type="button" class="trv-chip never" aria-pressed="' + !!S.unused[i.id] + '" data-never="' + i.id + '"><span>' + esc(i.words) + '</span></button></li>';
      }).join('') + '</ul>' : '';
    }).join('');
    return poster('home', 'Back from ' + t.place, []) +
      '<section class="trv-ask"><h3><label for="travelMissed">What did you wish you had?</label></h3><form data-missed="1" class="trv-line"><input id="travelMissed" type="text" maxlength="120" autocomplete="off" enterkeyhint="done">' +
      btn('', 'Add', 'data-act="missed"') + '</form>' +
      (S.missed.length ? '<ul class="trv-things">' + S.missed.map(function (/** @type {string} */ w, /** @type {number} */ n) {
        return '<li><button type="button" class="trv-chip" data-unmiss="' + n + '" aria-label="Take away: ' + esc(w) + '"><span>' + esc(w) + '</span>' + CROSS + '</button></li>';
      }).join('') + '</ul>' : '') + '</section>' +
      (took_ ? '<section class="trv-ask"><h3>What did you never use?</h3>' + took_ + '</section>' : '');
  }
  /** Something left out, one press from being back. @param {any} o */
  function putBack(o) {
    return '<li><button type="button" class="trv-chip off" data-in="' + o.id + '" aria-label="Put back: ' + esc(o.words) + '">' + PLUS + '<span>' + esc(o.words) + '</span></button></li>';
  }
  /** A trip that is over and answered. @param {any} t */
  function done(t) {
    var l = t.learned || {}, missed = l.missed || [], unused = l.unused || [], h = '';
    missed.forEach(function (/** @type {any} */ m) { h += '<li>' + esc(m.words) + (m.had ? ' was on your list already' : ' is on your list now') + (l.sorting && !m.had ? '' : ', under ' + esc(m.group)) + '.</li>'; });
    if (unused.length) h += '<li>Left out of the next suitcase:</li>';
    return poster(t.scene, t.place, [esc(t.when)]) +
      '<section class="trv-ask"><h3>' + (h ? 'For next time' : 'Nothing to change') + '</h3>' + (h ? '<ul class="trv-learned">' + h + '</ul>' : '') +
      (unused.length ? '<ul class="trv-things">' + unused.map(putBack).join('') + '</ul>' : '') +
      '<p>' + btn('', 'Change my answer', 'data-act="reopen"') + '</p></section>';
  }

  /** @param {any} d */
  function rest(d) {
    var row = function (/** @type {any} */ t) {
      return '<li><button type="button" class="trv-row" data-go="' + t.id + '"><span class="trv-stamp ' + esc(t.scene) + '"><img src="' + esc($('travelBody').dataset[t.scene] || '') + '" alt="" loading="lazy"></span><span><b>' + esc(t.place) + '</b><span>' + esc(t.when) + '</span></span></button></li>';
    };
    return (d.others.length ? '<section class="trv-rest"><ul>' + d.others.map(row).join('') + '</ul></section>' : '') +
      '<div class="trv-acts">' + (d.trip ? btn('', 'Another trip', 'data-go="new"') : '') + btn('', 'Your list', 'data-go="list"') + '</div>' +
      (d.past.length ? '<details class="trv-past"><summary>Past trips</summary><ul>' + d.past.map(row).join('') + '</ul></details>' : '');
  }
  /** @param {any} d */
  function none(d) {
    var say = d.calendar === 'on' ? 'When a trip is in your calendar, its list is ready here.' : d.calendar === 'broken' ? 'Your calendar cannot be read just now.' : 'Connect your calendar, and each trip in it has its list ready here.';
    return poster('home', d.reading ? 'Looking for your next trip' : 'No trip ahead', [say], '',
      '<p class="trv-acts">' + btn('go', 'Pack for a trip', 'data-go="new"') + (d.calendar === 'on' ? '' : '<a class="trv-btn" href="/anatomy/connections">Connections</a>') + '</p>');
  }

  /** @param {Date} d */
  function iso(d) { return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  /** @param {number} n */
  function ahead(n) { var d = new Date(); d.setDate(d.getDate() + n); return d; }
  /** Where, when and how long: a new trip, or one being changed. @param {any} [t] */
  function form(t) {
    var f = S.form || (S.form = t ? { place: t.place, start: t.start, nights: t.nights } : { place: '', start: iso(ahead(1)), nights: 3 });
    var quick = [0, 1, 2, 3, 4, 5, 6].map(function (n) { var d = ahead(n); return [iso(d), n === 0 ? 'Today' : n === 1 ? 'Tomorrow' : d.toLocaleDateString('en-GB', { weekday: 'long' })]; });
    return '<form class="trv-form" novalidate data-trip="' + (t ? t.id : '') + '"><p><label for="travelPlace">Where to?</label><input id="travelPlace" name="place" type="text" maxlength="80" autocomplete="off" required value="' + esc(f.place) + '"></p>' +
      '<fieldset><legend>When do you leave?</legend><div class="trv-things">' + quick.map(function (q) {
        return '<button type="button" class="trv-chip day" aria-pressed="' + (f.start === q[0]) + '" data-day="' + q[0] + '"><span>' + q[1] + '</span></button>';
      }).join('') + '<label class="trv-date"><span>Another day</span><input type="date" name="start" value="' + (quick.some(function (q) { return q[0] === f.start; }) ? '' : esc(f.start)) + '"></label></div></fieldset>' +
      '<fieldset><legend>How many nights?</legend><div class="trv-nights"><button type="button" class="trv-round" data-nights="-1" aria-label="One night less">' + LESS + '</button><output>' + f.nights + '</output><button type="button" class="trv-round" data-nights="1" aria-label="One night more">' + PLUS + '</button></div></fieldset>' +
      '<p class="trv-acts">' + '<button type="submit" class="trv-btn go">' + (t ? 'Save' : 'Make the list') + '</button></p></form>';
  }

  /* ---- your list ---- */

  var EACH = [['0', 'No number'], ['1', 'One a night'], ['0.5', 'One for 2 nights'], ['0.33', 'One for 3 nights']];
  /** @param {any} v @param {any[]} from @param {string} id @param {string} label @param {string} data */
  function pick(v, from, id, label, data) {
    return '<p><label for="' + id + '">' + label + '</label><select id="' + id + '" ' + data + '>' + from.map(function (o) {
      return '<option value="' + esc(o[0]) + '"' + (String(o[0]) === String(v) ? ' selected' : '') + '>' + esc(o[1]) + '</option>';
    }).join('') + '</select></p>';
  }
  /** One thing of the whole list, being changed. @param {any} g @param {any} open */
  function panel(g, open) {
    var each = open.each && !EACH.some(function (e) { return e[0] === String(open.each); }) ? EACH.concat([[String(open.each), 'As on your last trip']]) : EACH;
    return '<div class="trv-panel"><p><label for="travelWords">What</label><input id="travelWords" type="text" maxlength="120" value="' + esc(open.words) + '" data-words="' + open.id + '"></p>' +
        pick(g.id, S.list.groups.map(function (/** @type {any} */ x) { return [x.id, x.name]; }), 'travelGroup', 'Group', 'data-move="' + open.id + '"') +
        pick(open.each || 0, each, 'travelEach', 'How many', 'data-each="' + open.id + '"') +
        '<p class="trv-check"><label><input type="checkbox" data-must="' + open.id + '"' + (open.b ? ' checked' : '') + '>Never without it</label></p>' +
        (open.unused ? '<p>' + btn('', 'Take it next time', 'data-use="' + open.id + '"') + '</p>' : '') +
        '<p class="trv-acts">' + btn('', 'Done', 'data-act="shut"') + btn('quiet', 'Remove', 'data-remove="' + open.id + '"') + '</p></div>';
  }
  /** @param {any} g */
  function kept(g) {
    return '<section class="trv-group"><h3>' + esc(g.name) + '<button type="button" class="trv-round plain" data-group="' + g.id + '" aria-expanded="' + (S.group === g.id) + '" aria-label="Change the group ' + esc(g.name) + '">' + PEN + '</button></h3>' +
      (S.group === g.id ? '<div class="trv-panel"><p><label for="travelName">Name</label><input id="travelName" type="text" maxlength="60" value="' + esc(g.name) + '" data-name="' + g.id + '"></p>' +
        pick(g.when, [['always', 'On every trip'], ['switch', 'When the trip fits'], ['door', 'When you leave']], 'travelWhen', 'Comes up', 'data-when="' + g.id + '"') +
        '<p class="trv-acts">' + btn('', 'Done', 'data-act="shut"') + btn('quiet', 'Remove this group', 'data-drop="' + g.id + '"') + '</p></div>' : '') +
      '<ul class="trv-things">' + g.items.map(function (/** @type {any} */ i) {
        return '<li><button type="button" class="trv-chip' + (i.b ? ' must' : '') + (S.edit === i.id ? ' open' : '') + '" aria-expanded="' + (S.edit === i.id) + '" data-edit="' + i.id + '"><span>' + esc(i.words) + '</span>' +
          (i.unused ? '<small>left out next time</small>' : '') + '</button></li>' + (S.edit === i.id ? '<li class="trv-in">' + panel(g, i) + '</li>' : '');
      }).join('') + adder(g.id, g.name, 'keep') + '</ul>' + '</section>';
  }
  function list() {
    var l = S.list;
    var part = function (/** @type {string} */ when, /** @type {string} */ title) {
      var gs = l.groups.filter(function (/** @type {any} */ g) { return g.when === when; });
      return gs.length ? '<div class="trv-part"><h2>' + title + '</h2><div class="trv-groups">' + gs.map(kept).join('') + '</div></div>' : '';
    };
    return btn('quiet trv-back', BACK + 'Trips', 'data-go=""') + '<div class="trv-top"><h2 class="trv-title">Your list</h2><p>Each trip takes what it needs from here. Packing never changes it.</p></div>' +
      part('always', 'On every trip') + part('switch', 'When the trip fits') + part('door', 'When you leave') +
      '<form class="trv-line" data-newgroup="1"><input type="text" maxlength="60" autocomplete="off" enterkeyhint="done" placeholder="New group" aria-label="Name of a new group">' + btn('', 'Add group', 'data-act="newgroup"') + '</form>' +
      '<p class="trv-note"><label for="travelNote">Notes</label><textarea id="travelNote" rows="2" maxlength="4000">' + esc(l.note) + '</textarea></p>';
  }

  /* ---- the page ---- */

  function foot() {
    var t = S.trip, v = S.view;
    if (!t || S.error || v === 'new' || v === 'list') return '';
    var left = bagLeft(t);
    if (/door$/.test(v)) return left ? '<div class="trv-foot"><span></span>' + btn('', left === 1 ? '1 thing is not in the suitcase' : left + ' things are not in the suitcase', 'data-go="' + t.id + '"') + '</div>' : '';
    if (t.state === 'back') return '<div class="trv-foot"><span></span>' + btn('go wide', 'Done', 'data-act="done"') + '</div>';
    if (t.state === 'done') return '';
    return '<div class="trv-foot"><p class="trv-count" role="status"></p><span class="trv-zip" aria-hidden="true"><i></i></span>' +
      '<button type="button" class="trv-btn pen" data-act="change" aria-pressed="' + S.change + '" aria-label="' + (S.change ? 'Done changing the list' : 'Change what is on the list') + '">' + (S.change ? 'Done' : 'Edit') + '</button>' +
      (t.door.length ? btn(!left || t.away === 0 && t.state === 'ahead' ? 'go' : 'door', esc(t.door_name), 'data-go="' + t.id + '/door"') : '') + '</div>';
  }
  /** How much is in, said and drawn. */
  function count() {
    var t = S.trip, f = $('travelFoot'), c = f && f.querySelector('.trv-count');
    if (!t || !c) return;
    var rows = bagRows(t), left = bagLeft(t);
    c.innerHTML = !rows.length ? 'Nothing to pack' : left ? '<b>' + left + '</b> to pack' : 'All packed';
    c.classList.toggle('all', rows.length > 0 && !left);
    var out = f.querySelector('[data-go]');
    if (out) { out.classList.toggle('go', !left || t.away === 0 && t.state === 'ahead'); out.classList.toggle('door', !out.classList.contains('go')); }
    f.querySelector('.trv-zip i').style.width = (rows.length ? 100 * (rows.length - left) / rows.length : 0) + '%';
  }

  function page() {
    var v = S.view, t = S.trip;
    if (S.error) return poster('home', 'Not just now', [esc(S.error)], '', '<p class="trv-acts">' + btn('go', 'Try again', 'data-act="reload"') + '</p>');
    if (v === 'new') return btn('quiet trv-back', BACK + 'Trips', 'data-go=""') + '<div class="trv-top"><h2 class="trv-title">A new trip</h2></div>' + form();
    if (v === 'list') return S.list ? list() : '';
    if (v ? !t : !S.home) return '';
    var h = '';
    if (!v && S.home.ask) h += '<button type="button" class="trv-askrow" data-go="' + S.home.ask.id + '"><b>Back from ' + esc(S.home.ask.place) + '</b><span>What did you wish you had?</span></button>';
    if (v) h += /door$/.test(v) ? '' : btn('quiet trv-back', BACK + 'Trips', 'data-go=""');
    if (t) h += /door$/.test(v) ? door(t) : t.state === 'back' ? back(t) : t.state === 'done' ? done(t) : bag(t);
    else h += none(S.home);
    return h + (v ? '' : rest(S.home));
  }
  function draw() {
    var b = $('travelBody'), f = $('travelFoot');
    if (!b) return;
    // What had the keyboard gets it back, for the page is written anew.
    var a = /** @type {any} */ (document.activeElement), at = a && b.contains(a) ? key(a) : '', top = b.scrollTop;
    b.innerHTML = '<div class="trv-page">' + page() + '</div>';
    b.setAttribute('aria-busy', String(!S.error && S.view !== 'new' && !(S.view === 'list' ? S.list : S.view ? S.trip : S.home)));
    b.scrollTop = top;
    f.innerHTML = foot();
    b.classList.toggle('bare', !f.innerHTML);
    count();
    fit();
    var back_ = at ? b.querySelector(at) : null;
    if (back_) /** @type {HTMLElement} */ (back_).focus({ preventScroll: true });
  }
  /** A way to find an element again after the page is drawn. @param {any} a */
  function key(a) {
    if (a.id) return '#' + a.id;
    var f = a.tagName === 'INPUT' && a.closest('form'), el = f || a;
    var n = Object.keys(el.dataset)[0];
    return n ? '[data-' + n + '="' + CSS.escape(el.dataset[n]) + '"]' + (f ? ' input' : '') : '';
  }

  /** @param {string} words @param {string} [button] @param {() => void} [run] */
  function toast(words, button, run) {
    var box = $('travelToast');
    clearTimeout(S.toastTimer);
    S.toast = run || null;
    box.innerHTML = '<span>' + esc(words) + '</span>' + (button ? btn('', esc(button), 'data-act="toast"') : '');
    box.hidden = false;
    S.toastAt = Date.now();
    S.toastTimer = window.setTimeout(function () { box.hidden = true; }, button ? 9000 : 5000);
  }

  /* ---- pressing ---- */

  /** A change of the whole list. @param {any} op @param {(l: any) => void} [then] */
  function listed_(op, then) {
    return call('/list', op).then(function (l) { S.list = l; draw(); if (then) then(l); }).catch(function (e) { toast(e.said ? e.message : 'That was not saved: there is no connection to Rouh.'); });
  }
  /** A change of the trip that Rouh answers with the trip. @param {any} op @param {(t: any) => void} [then] */
  function asked(op, then) {
    var t = S.trip;
    return call('/' + t.id, op).then(function (j) { took(j); if (then) then(j); }).catch(function (e) { toast(e.said ? e.message : 'That was not saved: there is no connection to Rouh.'); });
  }

  /** @param {any} e */
  function press(e) {
    var x = e.target.closest('button');
    if (!x) return;
    var d = x.dataset, t = S.trip, one;
    if (d.go !== undefined) { go(d.go); return; }
    if (d.pack) {
      one = all(t).find(function (i) { return i.id === d.pack; });
      if (!one) return;
      push(t, { act: 'pack', item: one.id, on: !one.in });
      if (/door$/.test(S.view)) draw();   // the last one changes what the poster says
      else { x.setAttribute('aria-pressed', String(!!one.in)); count(); }
    } else if (d.switch) {
      var s = t.switches.find(function (/** @type {any} */ y) { return y.id === d.switch; });
      push(t, { act: 'group', group: s.id, on: !s.on });
      draw();
    } else if (d.less || d.plus) {
      one = all(t).find(function (i) { return i.id === (d.less || d.plus); });
      var n = Math.min(99, Math.max(1, one.n + (d.plus ? 1 : -1)));
      if (n !== one.n) { push(t, { act: 'count', item: one.id, n: n }); document.querySelectorAll('[data-n="' + one.id + '"]').forEach(function (b) { b.textContent = String(n); }); }
    } else if (d.out) {
      var gone = all(t).filter(function (/** @type {any} */ i) { return i.id === d.out; })[0];
      push(t, { act: 'out', item: d.out, on: true });
      draw();
      if (gone) toast(gone.words + ' is off this trip.', 'Undo', function () { asked({ act: 'out', item: d.out, on: false }); });
    }
    else if (d.in) asked({ act: 'out', item: d.in, on: false });
    else if (d.unfold) { delete S.folded[d.unfold]; draw(); }
    else if (d.never) { S.unused[d.never] = !S.unused[d.never]; x.setAttribute('aria-pressed', String(S.unused[d.never])); }
    else if (d.unmiss) { S.missed.splice(Number(d.unmiss), 1); draw(); }
    else if (d.day) { read(); S.form.start = d.day; draw(); }
    else if (d.nights) { read(); S.form.nights = Math.min(90, Math.max(0, S.form.nights + Number(d.nights))); draw(); }
    else if (d.edit) { S.edit = S.edit === d.edit ? '' : d.edit; S.group = ''; draw(); }
    else if (d.group) { S.group = S.group === d.group ? '' : d.group; S.edit = ''; draw(); }
    else if (d.use) listed_({ act: 'item', item: d.use, unused: false });
    else if (d.remove || d.drop) {
      S.edit = S.group = '';
      listed_(d.remove ? { act: 'remove', item: d.remove } : { act: 'drop', group: d.drop }, function (l) {
        toast(l.gone.words + ' is off your list.', 'Undo', function () { listed_({ act: 'restore', gone: l.gone }); });
      });
    } else if (d.act) act(d.act);
  }
  /** @param {string} what */
  function act(what) {
    if (what === 'more') { S.more = true; draw(); }
    else if (what === 'menu') { S.menu = !S.menu; S.days = false; S.form = null; draw(); }
    else if (what === 'days') { S.days = !S.days; S.form = null; draw(); }
    else if (what === 'change') { S.change = !S.change; draw(); }
    else if (what === 'shut') { S.edit = S.group = ''; draw(); }
    else if (what === 'reload') load();
    else if (what === 'toast') { var run = S.toast; $('travelToast').hidden = true; if (run) run(); }
    else if (what === 'missed' || what === 'newgroup') { var f = document.querySelector('[data-' + what + ']'); if (f) sent(f); }
    else if (what === 'again') {
      S.menu = false;
      asked({ act: 'again' }, function (t) { toast('Everything is out of the suitcase.', 'Undo', function () { asked({ act: 'repack', items: t.was }); }); });
    } else if (what === 'dismiss') {
      var t = S.trip;
      call('/' + t.id, { act: 'dismiss' }).then(function () {
        S.menu = false; S.trip = null; S.home = null;
        if (S.view) go(''); else load();
        toast(t.place + ' is off your trips.', 'Undo', function () { call('/' + t.id, { act: 'undismiss' }).then(function () { if (S.view) go(''); else load(); }).catch(function (e) { toast(e.message); }); });
      }).catch(function (e) { toast(e.said ? e.message : 'That was not saved: there is no connection to Rouh.'); });
    } else if (what === 'done') {
      var box = $('travelMissed');
      if (box && box.value.trim()) S.missed.push(box.value.trim());
      asked({ act: 'done', missed: S.missed, unused: Object.keys(S.unused).filter(function (k) { return S.unused[k]; }) }, function (t) { $('travelBody').scrollTop = 0; S.polls = 0; if (t.learned && t.learned.sorting) setTimeout(load, 3000); });
    } else if (what === 'reopen') asked({ act: 'reopen' }, function (j) { begin(j); draw(); });
  }
  /** The question as it was last answered. @param {any} t */
  function begin(t) { S.missed = t.missed || []; S.unused = {}; (t.was || []).forEach(function (/** @type {string} */ i) { S.unused[i] = true; }); }

  /** What stands in the form, kept before the page is drawn again. */
  function read() {
    var f = document.querySelector('.trv-form');
    if (!f || !S.form) return;
    S.form.place = /** @type {any} */ (f).place.value;
    S.form.start = /** @type {any} */ (f).start.value || S.form.start;
  }
  /** @param {any} f */
  function sent(f) {
    var d = f.dataset, box = f.querySelector('input'), words = box.value.trim();
    if (d.trip !== undefined) {
      read();
      if (!S.form.place.trim() || S.busy) { box.focus(); return; }
      S.busy = true;
      var op = { act: d.trip ? 'days' : 'new', place: S.form.place.trim(), start: S.form.start, nights: S.form.nights };
      call(d.trip ? '/' + d.trip : '', op).then(function (t) {
        S.form = null; S.busy = S.menu = S.days = false; S.polls = 0;
        if (d.trip) { took(t); if (t.choosing) load(); } else { S.home = null; go(String(t.id)); }
      }).catch(function (e) { S.busy = false; toast(e.said ? e.message : 'That was not saved: there is no connection to Rouh.'); });
      return;
    }
    if (!words) { box.focus(); return; }
    if (d.missed) { S.missed.push(words); draw(); $('travelMissed').focus(); return; }
    box.value = '';
    if (d.newgroup) { listed_({ act: 'newgroup', name: words }); return; }
    if (d.keep) { listed_({ act: 'add', group: d.keep, words: words }); return; }
    asked({ act: 'add', group: d.add, words: words }, function (t) {
      toast(words + ' is on this trip only.', 'Keep for next trips', function () { asked({ act: 'keep', item: t.added }, function () { toast(words + ' is on your list.'); }); });
    });
  }
  /** @param {any} e */
  function changed(e) {
    var x = e.target, d = x.dataset;
    if (x.name === 'start') { read(); draw(); }
    else if (d.words) { if (x.value.trim()) listed_({ act: 'item', item: d.words, words: x.value.trim() }); }
    else if (d.move) listed_({ act: 'move', item: d.move, group: x.value });
    else if (d.each) listed_({ act: 'item', item: d.each, each: Number(x.value) });
    else if (d.must) listed_({ act: 'item', item: d.must, b: x.checked });
    else if (d.name) { if (x.value.trim()) listed_({ act: 'rename', group: d.name, name: x.value.trim() }); }
    else if (d.when) listed_({ act: 'when', group: d.when, when: x.value });
  }
  function note() {
    clearTimeout(S.noteTimer);
    S.noteTimer = 0;
    var x = $('travelNote');
    if (x && S.list && x.value !== S.list.note) { S.list.note = x.value; call('/list', { act: 'note', note: x.value }).catch(function () { S.list.note = ''; toast('The note was not saved: there is no connection to Rouh.'); }); }
  }

  /** @param {string} view '' the trip that matters now, '<n>', '<n>/door', 'new' or 'list' */
  function shown(view) {
    var b = $('travelBody');
    if (!b) return;
    if (!b.dataset.wired) {
      b.dataset.wired = '1';
      readQ();
      [b, $('travelFoot'), $('travelToast')].forEach(function (x) { x.addEventListener('click', press); });
      b.addEventListener('submit', function (/** @type {any} */ e) { e.preventDefault(); sent(e.target); });
      b.addEventListener('change', changed);
      b.addEventListener('input', function (/** @type {any} */ e) { if (e.target.id === 'travelNote') { clearTimeout(S.noteTimer); S.noteTimer = window.setTimeout(note, 800); } });
      window.addEventListener('online', send);
    }
    if (S.view !== view || !S.shown) {
      note();
      if (Date.now() - S.toastAt > 600) $('travelToast').hidden = true;
      var same = S.trip && parseInt(view, 10) === S.trip.id;
      S.change = S.menu = S.more = S.days = false;
      S.form = null; S.folded = null; S.edit = S.group = ''; S.polls = 0;
      if (!same) { S.trip = view ? null : S.home && S.home.trip; S.missed = []; S.unused = {}; }
      b.scrollTop = 0;
    }
    S.shown = true;
    S.view = view;
    send();
    load();
  }

  /** @type {any} */ (window).RouhTravel = { shown: shown, hidden: function () { note(); S.shown = false; $('travelToast').hidden = true; } };
})();
