/* Travel (`rouh/travel.py`, `rouh/web/travel.py`), at /travel: a packing list that knows which trip it is for.

   ‹owner›, 1 January 2027, of the list he kept in Notion: "I can just pack luggage without thinking about what to
   take." `/travel` is the trips ahead and `/travel/past` the ones that are over, `/travel/<n>` one trip (once it is over, its
   one question), `/travel/<n>/door` what is checked at the front door, `/travel/new` a new trip and `/travel/list` the
   master list each new trip starts from.

   ‹owner›, 2 January 2027: "main page should be the list of upcoming trips, second tab - past trips". A new trip is made from
   whatever there is of it: a pasted booking, a few words, a picture (`NEW`). Rouh reads it, shows what it understood, and
   leaves open what was not said. On a trip, the small cross of a thing takes it off for that trip alone, and the eye beside a
   category shows what of it is not needed, one press from being packed again (`spare`).

   Each trip keeps a list of its own, a new one can begin as a copy of an earlier one, and what is to do lies on the sheet
   of paper above its things. A thing nobody has a picture of is painted, and a brush works on it until it is there.

   ‹owner›, the same day, of its first look: "it is fully ugly ... Notice the dream app how beautiful it is". So every page is
   a travel poster (`designs/travel/`): an old suitcase travels by itself, the page goes on in the colour of the ground it
   stands on, and what to take lies there as painted things. Pressed, a thing goes into the suitcase along the foot and its
   print stays where it lay. Every trip that is over leaves a sticker on the suitcase. A press is drawn at once and kept
   in `Q` until Rouh has it, so a bad connection at the door loses nothing. Reads `GET /api/travel...`; writes
   `POST /api/travel/<n>` and `POST /api/travel/list`, one change each. Styles are in travelpage.css.

   ‹owner›, 2 January 2027: "I should be able to share my trip with someone ... I have my list, she has her list. We may have
   common items". So everybody on a trip has a bag of their own, and the bags stand in a row under its poster (`bags`).

   ‹owner›, the same day, after using it: "those buttons are like a tab navigation and you obviously need to know which one is
   selected. The todo list should come with every list ... Things should be happening on screen where you are". So the bags
   are the tabs of one page: the poster and the row stay, and the list under them is one's own (`/travel/<n>`), that of a
   child or a pet (`/with/<who>`), that of somebody who packs for themselves (`/see/<who>`) or what is for everyone
   (`/with/all`), each with its own to-do list. There is no way of editing to go into: a number is changed on the number,
   and where a thing goes is asked of the thing (`more_`). A thing can have a quieter line under its words (`also`), and the master list has its
   picture painted anew (`redraw`). One thing can be in several categories (`offer`, `beside`), and a list goes back to the master
   list (`reset_`). Nothing follows the page as it is scrolled. Somebody it is shared with reads this very page, in their own Travel or at their link (`travelshared.js`), with what is theirs. */
(function () {
  'use strict';

  var HOST = /** @type {any} */ (window).RouhTravelHost || {}, API = HOST.api || '/api/travel', KEPT = 'rouh-travel-unsaved' + (HOST.api || '');
  /** @type {any} */
  var S = { shown: false, view: '', trip: null, list: null, error: '', seq: 0, more: false, menu: false,
    days: false, edit: '', group: '', missed: [], unused: {}, form: null, toast: null, toastTimer: 0, busy: false, offline: false, polls: 0, noteTimer: 0, stuck: 0, folded: null, late: {}, toastAt: 0, trips: null, copy: false, like: 0, all: false, at: {},
    who: '', found: null, pick: null, asks: 0, leave: false, stale: false, touched: 0,
    main: null, lists: {}, open: '', spare: {}, redo: false, sheet: '' };   // the trip whose tabs these are, each list as last read, the thing and the categories that are open, the to-do list being changed, and whether the person folded it
  /** What a new trip is made from, kept until it is made: the words, the pictures, and where it stands: tell, reading or check. @type {any} */
  var NEW = { step: 'tell', text: '', pics: [], key: '', timer: 0 };
  var PICTURES = 4, SIDE = 2000;
  /** What was pressed and is not with Rouh yet, oldest first: {trip, op}. @type {any[]} */
  var Q = [];
  var sending = false, retry = 0;

  /** @param {string} d @param {string} [cls] */
  function ico(d, cls) { return '<svg class="trv-ico' + (cls ? ' ' + cls : '') + '" viewBox="0 0 24 24" aria-hidden="true"><path d="' + d + '"/></svg>'; }
  var TICK = ico('m5 12.5 4.5 4.5L19 7.5'), BACK = ico('M14.5 6 8.5 12l6 6'), DOTS = ico('M5.5 12h.01M12 12h.01M18.5 12h.01', 'dots'),
    PEN = ico('M4.5 19.5l1-4.2L16.2 4.600a1.900 1.900 0 0 1 2.700 0l.5.5a1.900 1.900 0 0 1 0 2.700L8.700 18.500z'), CROSS = ico('M7 7l10 10M17 7 7 17'),
    PLUS = ico('M12 6v12M6 12h12'), LESS = ico('M6 12h12'), PAST = ico('m7.5 9.500 4.500 4.500 4.500-4.500'), EYE = ico('M2.800 12c2.300-4 5.400-6 9.200-6s6.900 2 9.200 6c-2.300 4-5.400 6-9.200 6s-6.900-2-9.200-6zM12 14.700a2.700 2.700 0 1 0 0-5.400 2.700 2.700 0 0 0 0 5.400z'), UNSEEN = ico('M2.800 12c2.300-4 5.400-6 9.200-6s6.900 2 9.200 6c-2.300 4-5.400 6-9.200 6s-6.900-2-9.200-6zM12 14.700a2.700 2.700 0 1 0 0-5.400 2.700 2.700 0 0 0 0 5.400zM4.500 19.500l15-15'), PHOTO = ico('M4.5 8.500h3.200l1.600-2.500h5.400l1.600 2.500h3.200v10.500h-15zM12 16.800a3.300 3.300 0 1 0 0-6.600 3.300 3.300 0 0 0 0 6.600z');

  var PARCEL = 152;   // the plain parcel of `travel_pics.py`, until Rouh says what the thing looks like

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
    if (payload) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(payload); opts.keepalive = opts.body.length < 2e4; }   // a browser refuses to keep a large one alive, such as pictures
    return fetch(API + path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw Object.assign(new Error(j.error || 'Rouh answered with an error (' + r.status + ').'), { said: r.status <= 500, gone: r.status === 410 });
        return j;
      });
    });
  }

  /* ---- what was pressed, until Rouh has it ---- */

  function keepQ() { try { if (Q.length) localStorage.setItem(KEPT, JSON.stringify(Q)); else localStorage.removeItem(KEPT); } catch (e) { /* kept in the page alone */ } }
  function readQ() { try { var got = JSON.parse(localStorage.getItem(KEPT) || '[]'); if (Array.isArray(got) && !Q.length) Q = got; } catch (e) { /* nothing was kept */ } }

  /** Where a trip's list is read and changed: one's own, or the one of somebody who is packed for. @param {any} t */
  function of(t) { return t.see ? '/' + t.main + '/see/' + t.goer.key : t.goer ? '/' + t.main + '/with/' + t.goer.id : '/' + t.id; }
  /** Whether something kept in `Q` is for this list. @param {any} q @param {any} t */
  function meant(q, t) { return (q.at || '/' + q.trip) === of(t); }

  /** One change drawn on a trip, the way Rouh makes it. @param {any} t @param {any} op */
  function apply(t, op) {
    var rows = all(t), same = rows.filter(function (i) { return i.id === op.item; }), one = same[0];   // one thing, in each category it is in
    if (/^common_/.test(op.act)) shared(t, op);
    else if (/^(pack|count|also)$/.test(op.act)) same.forEach(function (i) { if (op.act === 'pack') i.in = op.on; else if (op.act === 'count') i.n = op.n; else i.also = op.words; });
    else if (op.act === 'out' && op.on && one) {
      t.groups.forEach(function (/** @type {any} */ g) { var k = g.items.findIndex(function (/** @type {any} */ i) { return i.id === op.item; }); if (k >= 0) t.out.push(Object.assign({}, g.items.splice(k, 1)[0], { why: '', in: false, group: g.id })); });
    } else if (op.act === 'out' && !op.on) {   // needed again, at the end of its category
      t.out.filter(function (/** @type {any} */ i) { return i.id === op.item; }).forEach(function (/** @type {any} */ back_) {
        var g_ = t.groups.find(function (/** @type {any} */ g) { return g.id === back_.group; });
        if (g_) { t.out.splice(t.out.indexOf(back_), 1); g_.items.push(Object.assign({}, back_, { in: false })); }
      });
    } else if (/^(all_)?todo/.test(op.act)) errand_(t, op);
    else if (op.act === 'group') {
      var sw = t.switches.find(function (/** @type {any} */ s) { return s.id === op.group; }), at = t.groups.findIndex(function (/** @type {any} */ g) { return g.id === op.group; });
      if (sw) sw.on = op.on;
      if (!op.on && at >= 0) t.groups.splice(at, 1);   // back on, its things come with Rouh's answer
    }
  }
  /** One change of a to-do list: the one that goes with this packing list, or the one of all of them. @param {any} t @param {any} op */
  function errand_(t, op) {
    var of_all = /^all_/.test(op.act), act_ = op.act.replace(/^all_/, ''), list_ = of_all ? party(t).todo : t.todo, k = list_.findIndex(function (/** @type {any} */ d) { return d.id === op.item; });
    if (act_ === 'todo_add') { if (k < 0) list_.splice(op.at === undefined ? list_.length : op.at, 0, { id: op.item, words: op.words, done: !!op.on }); }
    else if (k < 0) return;
    else if (act_ === 'todo') list_[k].done = op.on;
    else if (act_ === 'todo_edit') list_[k].words = op.words;
    else list_.splice(k, 1);
  }
  /** Every thing on a trip, the door's too. @param {any} t @returns {any[]} */
  function all(t) { return t.groups.reduce(function (/** @type {any[]} */ a, /** @type {any} */ g) { return a.concat(g.items); }, []).concat(t.door); }

  /** @param {any} t @param {any} op */
  function push(t, op) {
    apply(t, op);
    Q.push({ trip: t.id, at: of(t), op: op });
    keepQ();
    send();
  }
  function send() {
    if (sending || !Q.length) return;
    sending = true;
    clearTimeout(retry);
    var first = Q[0];
    call(first.at || '/' + first.trip, first.op).then(function (t) {
      Q.shift();
      keepQ();
      sending = false;
      away(false);
      if (Q.length) { send(); return; }
      took(t, /^(pack|count|also|(all_)?todo|common_(pack|take|out|also))/.test(first.op.act) || (first.op.act === 'common_add' ? false : undefined));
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
  /** What of a trip others can change, and is to be seen. @param {any} t */
  function look(t) {
    var bits = function (/** @type {any[]} */ l) { return (l || []).map(function (i) { return [i.id, i.words, i.also || '', i.pic, !!i.in, i.n || 0, !!i.done, i.by || '', i.in_by || '', i.group || '', i.with || '']; }); }, p = party(t);
    return JSON.stringify([t.groups.map(function (/** @type {any} */ g) { return [g.id, bits(g.items)]; }), bits(t.todo), bits(p.todo), bits(p.common), p.people.filter(function (/** @type {any} */ x) { return !x.you; })]);
  }
  /** Keeps a list as it was read, for when its tab is pressed again; the trip's own carries who is on it. @param {any} t */
  function hold(t) { S.trip = S.lists[of(t)] = t; if (!t.goer) S.main = t; }
  /** The trip a list is part of. @param {any} t */
  function main(t) { return t.goer ? S.main || t : t; }
  /** A trip as Rouh has it now. @param {any} t @param {boolean} [same] nothing on it moved, so nothing is drawn again */
  function took(t, same) {
    if (!S.trip || of(S.trip) !== of(t)) return;
    if (same && look(S.trip) !== look(t)) S.stale = true;   // somebody else did something meanwhile: drawn at the next quiet moment
    hold(t);
    if (same && !t.choosing) count(); else if (same === undefined || !typing()) draw(); else { around(); S.stale = true; }
    watch();
  }

  /* ---- reading ---- */

  function load() {
    var view = S.view, seq = ++S.seq, n = parseInt(view, 10);
    S.error = S.gone = '';
    draw();
    if (view === 'new') { trips(); hear(); return; }
    (n ? both_(n) : call(where())).then(function (j) {
      if (seq !== S.seq) return;
      if (/^list/.test(view)) S.list = j;
      else if (!n) {   // the older ones already asked for stay, so the way back is to the same place
        var had = S.trips;
        if (had && had.total === j.total && had.past.length > j.past.length) j.past = j.past.concat(had.past.slice(j.past.length));
        S.trips = j;
      }
      else {
        var waited = S.trip && S.trip.waits;
        hold(j);
        Q.forEach(function (q) { if (meant(q, S.trip)) apply(S.trip, q.op); });
        if (!S.folded || waited) fold();
      }
      draw();
      watch();
      hearken();
      // Rouh is choosing the groups, or reading the calendar: look again until it has.
      if ((n ? j.choosing || j.learned && j.learned.sorting : j.reading) && S.polls++ < 20) setTimeout(function () { if (S.shown && seq === S.seq && !typing()) load(); }, 3000);
    }).catch(function (e) {
      if (seq !== S.seq) return;
      S.error = e.said ? e.message : 'There is no connection to Rouh.';
      S.gone = e.gone ? 'Off this trip' : e.said && /see/.test(view) ? 'Not shown' : '';
      draw();
    });
  }
  /** A trip, and with it the list of the tab that is open when that is somebody else's. @param {number} n @returns {Promise<any>} */
  function both_(n) {
    var who = /^\d+\/see\/(.+)$/.exec(S.view), at_ = where();
    if (at_ === '/' + n) return call(at_).then(function (j) { S.main_was = S.main; return j; });
    return Promise.all([call('/' + n), who ? null : call(at_)]).then(function (got) {
      S.main_was = S.main;
      S.main = S.lists[of(got[0])] = got[0];
      if (!who) return got[1];
      var p = party(got[0]).people.find(function (/** @type {any} */ x) { return x.key === who[1]; }), shut_ = { id: n, main: n, see: true, closed: true, goer: p, scene: got[0].scene, place: got[0].place, groups: [], switches: [], door: [], out: [], todo: [] };
      if (!p) throw Object.assign(new Error('They are not on this trip any more.'), { said: true });
      // Somebody who keeps their list to themselves has a tab too: who they are, and what can be changed about them.
      return !p.open ? shut_ : call(at_).catch(function (e) { if (e.said && !e.gone) return shut_; throw e; });
    });
  }
  /** A list that is being read, so that its tab is there already. @param {string} view */
  function waits(view) {
    var who = view.split('/').pop(), p = party(S.main).people.find(function (/** @type {any} */ x) { return x.key === who || String(x.goer) === who; });
    return !p ? null : { id: S.main.id, main: S.main.id, waits: true, see: !p.goer, goer: Object.assign({}, p, { id: p.goer || 0 }), groups: [], switches: [], door: [], out: [], todo: [] };
  }
  /** What the page that is open reads. */
  function where() {
    var n = parseInt(S.view, 10), who = /^(?:list\/|\d+\/with\/)(\d+)$/.exec(S.view);
    var at_ = /^\d+(\/see\/[a-z0-9]+)$/.exec(S.view);
    return at_ ? '/' + n + at_[1] : /^list/.test(S.view) ? '/list' + (who ? '?goer=' + who[1] : '') : who ? '/' + n + '/with/' + who[1] : n ? '/' + n : '';
  }
  /** What the others did, drawn round a field somebody is writing in: the field and its keyboard stay. */
  function around() {
    var b = $('travelBody'), at = document.activeElement, next = document.createElement('div');
    next.innerHTML = page();
    var sec_ = function (/** @type {any} */ x) { return '[data-sec="' + CSS.escape(x.dataset.sec) + '"]'; }, list = /** @type {any[]} */ (Array.from(next.querySelectorAll('[data-sec]')));
    b.querySelectorAll('[data-sec]').forEach(function (x) { if (!x.contains(at) && !next.querySelector(sec_(x))) x.remove(); });
    list.forEach(function (x, n) {   // a category that had nothing until now
      var before = n ? b.querySelector(sec_(list[n - 1])) : null, after = list.slice(n + 1).map(function (y) { return b.querySelector(sec_(y)); }).find(Boolean);
      if (!b.querySelector(sec_(x))) { if (before) before.after(x.cloneNode(true)); else if (after) after.before(x.cloneNode(true)); }
    });
    var said_now = next.querySelector('.trv-words');
    if (said_now && !b.querySelector('.trv-words').contains(at)) { b.querySelector('.trv-words').replaceWith(said_now); fit(); }
    ['.trv-bags'].concat(list.map(sec_)).forEach(function (q) {
      var old = b.querySelector(q), now = next.querySelector(q);
      if (!old || !now) return;
      if (!old.contains(at)) { old.replaceWith(now.cloneNode(true)); return; }
      var mine_ = at && at.closest('li'), list_ = now.querySelector('.trv-things');
      if (!old.querySelector('h3') && now.querySelector('h3')) old.prepend(now.querySelector('h3').cloneNode(true));
      if (!mine_ || !list_) return;
      Array.from(old.querySelectorAll('.trv-things > li')).forEach(function (li) { if (li !== mine_) li.remove(); });
      Array.from(list_.children).forEach(function (li) { if (!li.querySelector('form')) mine_.before(li.cloneNode(true)); });
    });
    count();
  }
  var listening = 0;
  /** While several people pack, what the others do is seen here within a few seconds. */
  function hearken() {
    clearTimeout(listening);
    if (!S.shown || !S.trip || !/^\d/.test(S.view) || party(main(S.trip)).people.length < 2) return;
    listening = window.setTimeout(function () {
      if (!S.trip) return;   // they left it
      var at = of(S.trip), seq = S.seq;
      if (document.hidden || Q.length || sending || S.busy || Date.now() - S.touched < 1500) { hearken(); return; }
      both_(parseInt(S.view, 10)).then(function (j) {
        if (seq !== S.seq || !S.trip || of(S.trip) !== at || Q.length || sending || S.busy || Date.now() - S.touched < 1500) return;
        away(false);
        var was = JSON.stringify([S.main_was, S.trip]);
        hold(j);
        if (JSON.stringify([S.main, j]) === was && (!S.stale || typing())) return;   // nothing new, and nothing to draw while somebody writes
        S.stale = typing();   // the rest of the page, once the field is left
        if (S.stale) around(); else draw();
      }).catch(function (e) { if (e.gone || e.said && S.trip && S.trip.see) { S.trip = S.main = null; S.lists = {}; load(); } }).then(hearken);   // off the trip, or a list nobody shows any more
    }, 5000);
  }
  /** Every trip, for the ones another can begin as a copy of. */
  function trips() {
    call('').then(function (j) { S.trips = j; if (S.shown && (S.view === 'new' && NEW.step === 'check' || S.copy)) { read(); draw(); } }).catch(function () { /* a new trip begins without them */ });
  }
  /** The rest of the trips that are over. */
  function older() {
    call('?from=' + S.trips.past.length).then(function (j) { S.trips.past = S.trips.past.concat(j.past); S.trips.total = j.total; draw(); }).catch(function (e) { toast(e.said ? e.message : 'There is no connection to Rouh.'); });
  }

  /* ---- pictures being painted ---- */

  var watching = 0;
  /** Everything on the page that has a picture of its own, with how it is found again. @returns {any[]} */
  function drawn() { return /^list/.test(S.view) ? S.list ? S.list.groups.reduce(function (/** @type {any[]} */ a, /** @type {any} */ g) { return a.concat(g.items); }, []) : [] : S.trip ? all(S.trip) : []; }
  /** Looks again while something is being painted, and puts each picture where the brush was, with nothing else moved. */
  function watch() {
    clearTimeout(watching);
    if (!S.shown || !/^(\d+(\/with\/\d+)?|list(\/\d+)?)$/.test(S.view) || !drawn().some(function (i) { return i.making; })) return;
    watching = window.setTimeout(function () {
      var view = S.view, whole = /^list/.test(view);
      call(where()).then(function (j) {
        if (S.view !== view || !whole && !S.trip) return;
        var now = /** @type {Record<string, any>} */ ({});
        (whole ? j.groups.reduce(function (/** @type {any[]} */ a, /** @type {any} */ g) { return a.concat(g.items); }, []) : all(j)).forEach(function (/** @type {any} */ i) { now[i.id] = i; });
        drawn().forEach(function (i) {
          var new_ = now[i.id];
          if (!i.making || !new_ || new_.making) return;
          i.making = false;
          var other = i.pic !== new_.pic;
          i.pic = new_.pic; i.olds = new_.olds; i.again = new_.again; i.unpainted = new_.unpainted;
          var block = document.querySelector('#travelBody [data-anew="' + CSS.escape(i.id) + '"]');
          if (block) block.outerHTML = redraw(i);
          document.querySelectorAll('#travelBody [data-of="' + CSS.escape(i.id) + '"]').forEach(function (x) {
            var box = document.createElement('div');
            box.innerHTML = pic(i.pic, x.innerHTML.replace(/^<i><\/i>/, ''), other ? 'came' : '', i.id);
            x.replaceWith(/** @type {any} */ (box.firstChild));
          });
          document.querySelectorAll('#travelBody [data-wet="' + CSS.escape(i.id) + '"]').forEach(function (x) { x.remove(); });
          if (new_.unpainted && !(block && new_.again)) toast(new_.again ? 'No new picture came for ' + i.words + ', so it keeps the one it has.' : 'No picture came for ' + i.words + '. Rouh tries again later.');
        });
        watch();
      }).catch(watch);
    }, 3000);
  }

  /** When the trip is opened, what is in already goes after what is not, and a group with everything in is one line. What is
   *  pressed from then on stays where it is, under the finger. */
  function fold() {
    S.folded = {};
    S.late = {};
    all(S.trip).forEach(function (/** @type {any} */ i) { if (i.in) S.late[i.id] = true; });
    S.rank = {};
    S.gaps = {};
    S.trip.groups.forEach(function (/** @type {any} */ g) { if (g.items.length && g.items.every(function (/** @type {any} */ i) { return i.in; })) S.folded[g.id] = true; });
    var n = errands(S.trip).length;   // the suitcase comes first once it is being packed, unless the person opened the sheet
    if (S.sheet !== 'open' && (chips(S.trip) || n && (S.sheet === 'shut' || begun(S.trip) || !open(S.trip)))) S.folded.todo = true;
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
  /* ---- what is painted ---- */

  /** The address of a picture by its name in the page's data. @param {string} name */
  function art(name) { var b = $('travelBody'); return b && b.dataset[name] || ''; }
  /** One painted thing: twelve stand on a sheet, four by three, or a picture of its own. @param {any} n @param {string} [inside] @param {string} [cls] @param {string} [of] */
  function pic(n, inside, cls, of) {
    var as = of ? ' data-of="' + esc(of) + '"' : '';
    if (typeof n === 'string') return '<span class="trv-pic own' + (cls ? ' ' + cls : '') + '"' + as + ' style="--s:url(&quot;' + esc(n) + '&quot;)"><i></i>' + (inside || '') + '</span>';
    n = Number(n) || 0;
    var sheet = art('things').split('|')[Math.floor(n / 12)] || '', at = n % 12;
    return '<span class="trv-pic' + (cls ? ' ' + cls : '') + '"' + as + ' style="--s:url(&quot;' + esc(sheet) + '&quot;);--x:' + (at % 4) * 100 / 3 + '%;--y:' + Math.floor(at / 4) * 50 + '%"><i></i>' + (inside || '') + '</span>';
  }

  /** A thing's picture, or the brush that is painting it; painted anew, the picture it has stays under the brush. @param {any} i @param {string} [inside] */
  function shape(i, inside) { return i.making && i.again ? pic(i.pic, inside, 'anew', i.id) : i.making ? '<span class="trv-pic wet" data-of="' + esc(i.id) + '"><i></i>' + (inside || '') + '</span>' : pic(i.pic, inside, '', i.id); }
  /** @param {any} i */
  function wet(i) { return i.making ? '<small class="trv-said" data-wet="' + esc(i.id) + '">, its picture is being painted</small>' : ''; }

  /** The quieter line under a thing's words, when it has one. @param {any} i */
  function also(i) { return i.also ? '<small class="trv-also">' + esc(i.also) + '</small>' : ''; }
  /** The other categories the same thing is in, so that its tick there is no surprise. @param {any} i */
  function beside(i) { return i.with && i.with.length ? '<small class="trv-with">Also in ' + esc(i.with.join(', ')) + '</small>' : ''; }
  /** Several names as they are said. @param {string[]} w @param {number} [most] */
  function names_(w, most) { var n = most && w.length > most ? most : w.length, rest = w.length - n; return w.slice(0, rest ? n : Math.max(1, n - 1)).join(', ') + (rest ? ' and ' + rest + ' more' : n > 1 ? ' and ' + w[n - 1] : ''); }
  /** A thing as it stands in one category: what is opened under it is opened there alone. @param {any} g @param {any} i */
  function at_(g, i) { return (g ? g.id : '') + '/' + i.id; }
  /** The field that line is written in. @param {any} i @param {string} label @param {string} as the name it is found by */
  function alsoField(i, label, as) { return '<p class="trv-clear"><label for="travelAlso">' + label + '</label><input id="travelAlso" type="text" maxlength="200" autocomplete="off" enterkeyhint="done" placeholder="For example: and charger" value="' + esc(i.also || '') + '" data-' + as + '="' + esc(i.id) + '"></p>'; }

  var RULER = document.createElement('canvas').getContext('2d');
  /** How wide words are at 100 px in the poster letters. @param {string} words */
  function wide(words) { if (!RULER) return words.length * 48; RULER.font = '900 100px "Travel Poster", Impact, sans-serif'; return RULER.measureText(words).width; }
  /** The title of a poster, as large as its sheet lets it be: on one line, two or three, whichever is largest. */
  function fit() {
    document.querySelectorAll('#travelView .trv-words h2, #travelView .trv-words textarea').forEach(function (x) {
      var h = /** @type {any} */ (x), box = /** @type {HTMLElement} */ (h.parentElement), said = String(h.value === undefined ? h.dataset.said : h.value || h.placeholder).toLocaleUpperCase(), words = said.split(/\s+/),
        pad = getComputedStyle(box), room = box.clientWidth - parseFloat(pad.paddingLeft) - parseFloat(pad.paddingRight) - (slim() && box.closest('.high') && box.parentElement.querySelector('.dots') ? 54 : 0), high = Math.min(parseFloat(getComputedStyle(h).getPropertyValue('--high')) || 110, slim() ? 999 : (box.parentElement.clientHeight || 999) * 0.42), best = { size: 0, lines: [said] };
      for (var n = 1; n <= Math.min(3, words.length); n++) {
        var lines = broken(words, n), size = Math.min(high / (n * 0.83), room * 99 / Math.max.apply(null, lines.map(wide)));
        if (size > best.size * 1.08) best = { size: size, lines: lines };
      }
      h.style.setProperty('font-size', Math.max(26, Math.floor(best.size)) + 'px', 'important');   // over Rouh's own size for a field on a phone
      if (h.value === undefined) h.innerHTML = best.lines.map(esc).join('<br>');
      else h.rows = best.lines.length;
    });
  }
  /** Words on n lines, as even as they go. @param {string[]} words @param {number} n @returns {string[]} */
  function broken(words, n) {
    if (n === 1) return [words.join(' ')];
    /** @type {string[]} */
    var best = [], least = Infinity;
    for (var k = 1; k <= words.length - n + 1; k++) {
      var one = [words.slice(0, k).join(' ')].concat(broken(words.slice(k), n - 1)), most = Math.max.apply(null, one.map(wide));
      if (most < least) { least = most; best = one; }
    }
    return best;
  }

  /** Where the pictures of a poster are: the place's own once it is painted, or the scene's. @param {string} scene @param {any} [own] */
  function sheets(scene, own) { return { tall: own && own.tall || art(scene + 'Tall'), wide: own && own.wide || art(scene) }; }
  /** Whether the page is as narrow as a phone's, as its styles measure it. */
  function slim() { return $('travelBody').clientWidth <= 720; }
  /** The poster's picture for the width the page has; while it is packed, a low band of the wide one, so the things are in sight. */
  function dress() {
    var x = /** @type {any} */ (document.querySelector('#travelBody .trv-scene'));
    if (x) x.style.setProperty('--img', 'url("' + (slim() && !x.closest('.packing') ? x.dataset.tall : x.dataset.wide) + '")');
  }
  /** The page at the width it has now. */
  function sized() {
    dress();
    fit();
  }
  var BIRDS = '<svg class="trv-birds" viewBox="0 0 120 40" aria-hidden="true"><path d="M8 20q9-10 17 0q8-10 17 0"/><path d="M70 30q7-8 13 0q6-8 13 0"/></svg>';
  /** What moves in each scene, over its picture: the suitcase itself (the same picture again, seen only around it), and the air. @type {Record<string, string>} */
  var ALIVE = { snow: '<i class="trv-moves"></i><i class="trv-snow"></i><i class="trv-snow near"></i>', sun: '<i class="trv-moves"></i>' + BIRDS, city: '<i class="trv-moves"></i><i class="trv-glow"></i><i class="trv-glow two"></i>',
    hills: '<i class="trv-moves"></i>' + BIRDS, door: '<i class="trv-moves"></i>', home: '<i class="trv-moves"></i><i class="trv-glow"></i>', 'new': '<i class="trv-moves"></i>' + BIRDS, list: '<i class="trv-moves"></i>', trips: '<i class="trv-moves"></i><i class="trv-steam"></i>' };
  /** The poster a page begins with. @param {string} scene @param {string} title @param {string[]} lines
   *  @param {{back?: string, corner?: string, own?: any, title?: string, low?: boolean}} [o] */
  function poster(scene, title, lines, o) {
    o = o || {};
    var at = sheets(scene, o.own);
    ground(scene);
    return '<header class="trv-poster ' + esc(scene) + (o.back ? o.corner ? ' both' : o.low ? ' low' : '' : ' high') + (o.own ? ' own' : '') + (o.rides ? ' theirs' : '') + '"><div class="trv-scene" data-tall="' + esc(at.tall) + '" data-wide="' + esc(at.wide) + '">' + (ALIVE[scene] || '') + (o.rides || '') + '</div>' +
      '<div class="trv-bar">' + (o.back || '<span></span>') + (o.corner || '') + '</div>' +
      '<div class="trv-words">' + (o.title || '<h2 data-said="' + esc(title) + '">' + esc(title) + '</h2>') +
      lines.filter(Boolean).map(function (l) { return '<p>' + l + '</p>'; }).join('') + '</div></header>';
  }
  /** The whole page stands on the ground of its poster. @param {string} scene */
  function ground(scene) { var v = $('travelView'); if (v) v.dataset.ground = scene; }
  /** The one way back, a level up. @param {string} where @param {string} view */
  function backTo(where, view) { return '<button type="button" class="trv-round" data-go="' + view + '" aria-label="Back to ' + esc(where) + '">' + BACK + '<small>' + esc((where === 'your past trips' ? 'past trips' : where).replace(/^./, function (c) { return c.toUpperCase(); })) + '</small></button>'; }

  /** Three stickers for each kind of place, and where on each its words go: left, top and width, in parts of it, and how large they get. */
  var SCENES = ['snow', 'sun', 'city', 'hills'], BAND = [[20, 71, 60], [27, 69, 46], [17, 73, 66], [24, 63, 52, 0.13], [20, 71, 60], [19, 73, 62], [10, 67, 80, 0.115], [20, 73, 60], [20, 71, 60], [24, 63, 52, 0.13], [24, 69, 52], [18, 73, 64]];
  /** The sticker a trip leaves on the suitcase. @param {any} t @param {string} [cls] @param {string} [at] */
  function sticker(t, cls, at) {
    var n = Math.max(0, SCENES.indexOf(t.scene)) * 3 + t.id % 3, b = BAND[n], name = String(t.place).split(',')[0].toLocaleUpperCase(), year = (/\d{4}/.exec(t.start || '') || [''])[0];
    return '<span class="trv-sticker ' + (cls || '') + '" style="--s:url(&quot;' + esc(art('labels')) + '&quot;);--x:' + (n % 4) * 100 / 3 + '%;--y:' + Math.floor(n / 4) * 50 + '%;' + (at || '') + '">' +
      '<span style="left:' + b[0] + '%;top:' + b[1] + '%;width:' + b[2] + '%"><b style="font-size:calc(var(--w) * ' + Math.min(b[3] || 0.17, b[2] * 0.97 / wide(name)).toFixed(3) + ')">' + esc(name) + '</b><i>' + year + '</i></span></span>';
  }
  /** Where the stickers go on a suitcase: left, top, and how far each is turned. */
  var SPOTS = [[4, 22, -7], [33, 20, 4], [64, 46, 6], [4, 58, 4], [34, 58, -5]];
  /** The person's own suitcase, with a sticker for each of the last trips. @param {any[]} past */
  function suitcase(past) {
    var h = '<section class="trv-case" aria-label="Your suitcase">' + (past.length ? '' : '<p>Every trip leaves a sticker on it.</p>') + '<div class="trv-suits">';
    for (var k = 0; k < Math.max(1, past.length); k += SPOTS.length) {
      h += '<div class="trv-suit"><img src="' + esc(art('case')) + '" alt="" width="1000" height="748">' + past.slice(k, k + SPOTS.length).map(function (/** @type {any} */ t, /** @type {number} */ n) {
        var s = SPOTS[n];
        return '<button type="button" data-go="' + t.id + '" aria-label="' + esc(t.place + ', ' + t.when) + '" style="left:' + s[0] + '%;top:' + s[1] + '%;transform:rotate(' + s[2] + 'deg)">' + sticker(t) + '</button>';
      }).join('') + '</div>';
    }
    return h + '</div></section>';
  }

  /** @param {any} t */
  function gone(t) {
    if (t.state === 'away') return many(t.nights, 'night') + ', under way';
    return many(t.nights, 'night') + ', ' + (t.away === 0 ? 'leaving today' : t.away === 1 ? 'leaving tomorrow' : 'leaving in ' + t.away + ' days');
  }

  /** While it is packed: how long there is, and for what weather. @param {any} t */
  function soon(t) { return (t.state === 'away' ? 'Under way' : t.away === 0 ? 'Leaving today' : t.away === 1 ? 'Leaving tomorrow' : 'In ' + t.away + ' days') + (t.weather && !t.choosing ? ', ' + weather({ low: t.weather.low, high: t.weather.high }) : ''); }

  /** One thing, to press as it goes in. @param {any} i @param {any} g its category */
  function thing(i, g) {
    var open_ = S.open === at_(g, i);
    return '<li class="trv-item' + (open_ ? ' open' : '') + '"><button type="button" class="trv-thing" aria-pressed="' + !!i.in + '" data-pack="' + i.id + '">' + shape(i, TICK) + '<span class="trv-name">' + esc(i.words) + also(i) + beside(i) + wet(i) + '</span></button>' +
      '<button type="button" class="trv-off" data-out="' + i.id + '" aria-label="Not needed for this trip: ' + esc(i.words) + '">' + CROSS + '</button>' + more_(i, movable(S.trip), g) + '</li>' + (open_ ? options(i, g) : '');
  }
  /** Whether a thing of one's own can be for everyone. @param {any} t */
  function movable(t) { return several(t) && !t.goer && party(t).can && !t.offline; }
  /** What else there is to do with a thing, at its corner: its number, or three dots where it has none, for what stands under it or for everyone. @param {any} i @param {boolean} can @param {any} g */
  function more_(i, can, g) {
    return !i.n && !can && !i.also && !i.with ? '' : '<button type="button" class="trv-more' + (i.n ? ' trv-many' : '') + '" data-more="' + esc(at_(g, i)) + '" aria-expanded="' + (S.open === at_(g, i)) + '" aria-label="' + (i.n ? 'Take ' + i.n + ', change it: ' : 'More for this: ') + esc(i.words) + '">' + (i.n ? '<b class="trv-n" data-n="' + i.id + '">' + i.n + '</b>' : DOTS) + '</button>';
  }
  /** The strip under a thing whose corner was pressed. @param {any} i @param {any} g */
  function options(i, g) {
    return '<li class="trv-in"><div class="trv-panel trv-strip"><b>' + esc(i.words) + '</b>' +
      (i.n ? '<span class="trv-step"><button type="button" data-less="' + i.id + '" aria-label="One less: ' + esc(i.words) + '">' + LESS + '</button><output data-n="' + i.id + '">' + i.n + '</output><button type="button" data-plus="' + i.id + '" aria-label="One more: ' + esc(i.words) + '">' + PLUS + '</button></span>' : '') +
      (movable(S.trip) ? btn('', 'For everyone', 'data-everyone="' + esc(i.id) + '"', 'One is enough for everyone: ' + i.words) : '') + SHUT_ + alsoField(i, 'Clarification, for this trip', 'also') +
      (i.with ? btn('quiet', 'Take it out of ' + esc(g.name), 'data-unlink="' + esc(i.id) + '" data-from="' + esc(g.id) + '"') : '') + '</div></li>';
  }
  var SHUT_ = '<button type="button" class="trv-round plain" data-more="" aria-label="Close">' + CROSS + '</button>';
  /** What of a category is not needed, less what went on the list for everyone. @param {any} t @param {any} g @returns {any[]} */
  function spare(t, g) { return t.out.filter(function (/** @type {any} */ o) { return o.group === g.id && !party(t).common.some(function (/** @type {any} */ c) { return c.id === o.id; }); }); }
  /** The eye beside a category, when something of it is not needed. @param {any} t @param {any} g */
  function eye(t, g) {
    var n = spare(t, g).length;
    return !n ? '' : '<button type="button" class="trv-eye" data-spare="' + esc(g.id) + '" aria-expanded="' + !!S.spare[g.id] + '" aria-label="' + (S.spare[g.id] ? 'Hide' : 'Show') + ' what you do not need: ' + esc(g.name) + ', ' + n + '">' + (S.spare[g.id] ? EYE : UNSEEN) + '<b>' + n + '</b></button>';
  }
  /** What of a category is not needed this time, while its eye is open. @param {any} t @param {any} g */
  function spares(t, g) {
    var list_ = S.spare[g.id] ? spare(t, g) : [];
    return !list_.length ? '' : '<div class="trv-spare"><p>Not needed this time. Tap what you need after all.</p><ul class="trv-things">' + list_.map(putBack).join('') + '</ul></div>';
  }
  /** What is said of a cross: where the thing went, the first time only. @param {any} g */
  function unneeded_(g) { var first_ = !S.told_; S.told_ = true; return ': not needed.' + (first_ && g ? ' To have it back, press the eye.' : ''); }
  /** Who sees what is put on the list for everyone. @param {any} t */
  function seers(t) { var o = party(t).people.filter(function (/** @type {any} */ x) { return x.kind === 'person' && !x.you; }); return o.length === 1 ? o[0].name + ' sees' : 'The others see'; }
  /** Whether anything was in when the page was drawn. @param {any} t */
  function begun(t) { return all(t).some(function (i) { return i.in; }); }
  /** What was not in when the trip was opened, before what was. @param {any[]} items */
  function first(items) { return items.filter(function (i) { return !S.late[i.id]; }).concat(items.filter(function (i) { return S.late[i.id]; })); }
  /** @param {string} id @param {string} name @param {string} act */
  function adder(id, name, act) {
    return '<li class="trv-add"><form data-' + act + '="' + esc(id) + '"><input type="text" maxlength="120" autocomplete="off" enterkeyhint="done" placeholder="Add" aria-label="Add to ' + esc(name) + '">' + PLUS + '</form></li>';
  }
  /** What the trip is for. All of it until packing begins, for that is when it is looked over; then what it takes, and the rest behind one press. @param {any} t */
  function switches(t) {
    if (t.choosing) return '<p class="trv-small" role="status">Choosing what fits this trip.</p>';
    var on = t.switches.filter(function (/** @type {any} */ s) { return s.on; }), off = t.switches.length - on.length, fresh_ = !begun(t), tight = fresh_ && !S.more && slim() && off > 1, row = tight && on.length < 3;   // one line to slide, unless it would hide one that is on
    if (packing(t)) {
      var all_ = S.more ? t.switches : on;
      return labels(all_, 'switch', !S.more && slim(), off > 0 || S.more ? S.more ? 'Fewer' : 'More' : '', S.folded.todo ? '<button type="button" class="trv-switch todo" data-unfold="todo" aria-expanded="false">' + (open(t) ? '<b>' + open(t) + '</b>' : errands(t).length ? TICK : PLUS) + todo_of(t) + '</button>' : '');
    }
    return labels(tight && !row ? on : fresh_ ? on.concat(t.switches.filter(function (/** @type {any} */ s) { return !s.on; })) : S.more ? t.switches : on, 'switch', row,
      (fresh_ ? tight || S.more && slim() : off > 0 || S.more) ? S.more ? 'Fewer' : tight ? 'More' : on.length ? 'More' : 'Summer, winter and more' : '');
  }
  /** Groups as luggage labels to press. @param {any[]} list @param {string} as the name each is pressed by @param {boolean} row on one line to slide @param {string} more what the press for the rest says @param {string} [front] what stands before them */
  function labels(list, as, row, more, front) {
    return '<div class="trv-switches' + (row ? ' row' : '') + '" role="group" aria-label="What this trip is for">' + (front || '') + list.map(function (s) {
      return '<button type="button" class="trv-switch" role="switch" aria-checked="' + !!s.on + '" data-' + as + '="' + s.id + '">' + pic(s.pic, TICK) + esc(s.name) + '</button>';
    }).join('') + (more ? '<button type="button" class="trv-switch more" data-act="more" aria-expanded="' + S.more + '">' + more + PAST + '</button>' : '') + '</div>';
  }
  /** What is done once: of the list that is open first, then of the trip. @param {any} t */
  function menu(t) {
    if (!S.menu) return '';
    var m = main(t), own = !t.goer && !/with\/all$/.test(S.view), made = !theirs(m);
    return '<div class="trv-menu"><div>' +
      (t.goer && !t.see && made ? btn('', esc(t.goer.name) + ': the list for every trip', 'data-go="list/' + t.goer.id + '"') : '') +
      (t.goer && !t.see ? (begun(t) ? btn('', 'Unpack everything of ' + esc(t.goer.name), 'data-act="again"') : '') + (made ? btn('', 'Take ' + esc(t.goer.name) + ' off the trip', 'data-act="stays"') : '') : '') +
      (made ? btn('', 'Add who is coming', 'data-act="add"') : '') + btn('', 'Master list', 'data-go="list"') + (own && m.copies ? btn('', 'Copy an earlier trip', 'data-act="copy"') : '') + (own || t.goer && !t.see && made && !of_all(t) ? btn('', 'Reset to ' + (t.goer ? 'the list for every trip' : 'master list'), 'data-reset=""') : '') + (made ? btn('', 'Change place or days', 'data-act="days" aria-expanded="' + S.days + '"') : '') + (own && begun(m) ? btn('', 'Unpack everything', 'data-act="again"') : '') +
      (!made ? btn('', S.leave ? 'Yes, leave it' : 'Leave this trip', 'data-act="leave"') + (HOST.guest ? '<a class="trv-btn" href="/shared">Shared with you</a><a class="trv-btn" href="/logout">Sign out</a>' : '') : btn('', m.from === 'calendar' ? 'I am not going' : 'Remove this trip', 'data-act="dismiss"')) + '</div>' + (S.days ? form(m) : '') + '</div>';
  }
  /** What there is to do with a whole category. @param {any} g */
  function dots_(g) { return g.own || S.trip.goer && theirs(main(S.trip)) ? '' : '<button type="button" class="trv-round plain trv-dots" data-sort="' + esc(g.id) + '" aria-expanded="' + (S.sort === g.id) + '" aria-label="More for ' + esc(g.name) + '">' + DOTS + '</button>'; }
  /** Bringing a list, or one category of it, back to the master list: the press for it, then what it would change. @param {any} t @param {any} [g] */
  function reset_(t, g) {
    var l = S.reset, here = l && l.group === (g ? g.id : ''), whole_ = t.goer ? 'the list for every trip' : 'master list', r = here && l.said, h = '';
    if (!here && (!g || S.sort !== g.id)) return '';
    if (!here) return '<div class="trv-panel trv-strip"><button type="button" class="trv-btn" data-reset="' + esc(g.id) + '">Reset to ' + whole_ + '</button></div>';
    var line = function (/** @type {any[]} */ list_, /** @type {string} */ one, /** @type {string} */ more) { if (list_.length) h += '<li><b>' + list_.length + ' ' + (list_.length === 1 ? one : more) + '</b> ' + esc(names_(list_, 4)) + '</li>'; };
    line(r.renamed.map(function (/** @type {any} */ x) { return x[0] + ' → ' + x[1]; }), 'new name', 'new names');
    line(r.also, 'other clarification', 'other clarifications');
    line(r.numbers, 'other number', 'other numbers');
    line(r.new, 'added', 'added');
    line(r.back, 'comes back', 'come back');
    line(r.moved, 'in another category', 'in other categories');
    line(r.away, 'goes to not needed', 'go to not needed');
    return '<div class="trv-panel trv-reset" role="group" aria-label="Reset to ' + whole_ + '"><p><b>' + (h ? 'Make ' + (g ? esc(g.name) : 'this list') + ' as on ' + (t.goer ? '' : 'your ') + whole_ + '?' : (g ? esc(g.name) : 'This list') + ' has the same things already') + '</b></p>' + (h ? '<ul>' + h + '</ul>' : '') + '<p>' + (h ? 'What is packed stays packed.' : 'Only pictures and order can change.') + '</p>' +
      '<p class="trv-acts">' + btn('', 'Reset', 'data-act="reset"') + btn('quiet', 'Leave it', 'data-act="noreset"') + '</p></div>';
  }
  /** A trip: its poster, whose list is open, and that list. @param {any} t the list @param {string} [as] all, for what is for everyone */
  function bag(t, as) {
    if (!S.folded) S.folded = {};
    var m = main(t), me = party(m).people.find(function (/** @type {any} */ x) { return x.you; }), tabs_ = party(m).people.length > 1, which_ = as || (t.goer ? t.goer.key : me && me.key) || '';
    return menu(t) + poster(m.scene, m.place, packing(m) ? [esc(soon(m))] : [esc(m.when), esc(gone(m))], { own: theirs(m) ? '' : m.poster, rides: theirs(m) ? luggage(Object.assign({}, me, { photo: '' })) : '', back: home('your trips', ''),   // the menu hangs over the poster from its corner
      corner: '<button type="button" class="trv-round dots" data-act="menu" aria-expanded="' + S.menu + '" aria-label="More for this trip">' + DOTS + '</button>' }) + bags(m, which_) +
      (tabs_ ? '<div class="trv-list" id="travelList" role="tabpanel" aria-labelledby="travelBag-' + esc(which_) + '">' : '') + (!as && !t.goer && me && several(m) ? '<label class="trv-seen"><span>Others can see my list and to-do</span><input type="checkbox" role="switch" data-open="1"' + (me.open ? ' checked' : '') + '></label>' : '') + (t.waits ? '' : as ? everyone(t) : t.see ? look_at(t) : packs(t)) + (tabs_ ? '</div>' : '');
  }
  /** One's own list, or that of somebody who is packed for. @param {any} t */
  function packs(t) {
    var g_ = t.goer, h = g_ ? '' : S.copy ? choose(t) : begun(t) ? '' : alike(t);
    h = reset_(t) + h;
    h += (g_ && !t.switches.length && !S.folded.todo ? '' : switches(t)) + (t.weather && !g_ && !t.choosing && !packing(t) ? '<p class="trv-small">' + weather(t.weather) + '.</p>' : '');
    // Until the first thing is in, for nothing else says what a press does.
    if (!begun(t) && !g_) h = h.replace(/<\/p>$/, '') + (/<\/p>$/.test(h) ? ' ' : '<p class="trv-small">') + 'Tap what you pack, and the cross of what you do not need.</p>';
    return h + (g_ ? '' : dropped(t)) + paper(t) + t.groups.map(function (/** @type {any} */ g) {
      var all_ = g_ ? [] : under(t, g.name), mine_ = all_.filter(function (c) { return free(t, c) || yours(t, c); }), has = g.items.concat(mine_);
      if (S.folded[g.id] && has.length && has.every(function (/** @type {any} */ i) { return i.in; })) {
        return '<section class="trv-group in"><h3><button type="button" class="trv-h" data-unfold="' + g.id + '" aria-expanded="false">' + esc(g.name) + TICK + '</button>' + eye(t, g) + dots_(g) + '</h3>' + reset_(t, g) + spares(t, g) + '</section>';
      }
      return '<section class="trv-group" data-sec="' + esc(g.id) + '"><h3>' + esc(g.name) + eye(t, g) + dots_(g) + '</h3>' + reset_(t, g) + spares(t, g) + '<ul class="trv-things">' + ranked(t, all_, 0, 1).map(function (c) { return ours(t, c); }).join('') + first(g.items).map(function (i) { return thing(i, g); }).join('') + ranked(t, all_, 2).map(function (c) { return ours(t, c); }).join('') + adder(g.id, g.name, 'add') + '</ul></section>';
    }).join('') + (g_ ? '' : forAll(t));
  }

  /* ---- who is coming ---- */

  /** The way back out of a trip, where there is anything behind it. @param {string} where_ @param {string} view */
  function home(where_, view) { return HOST.guest ? '' : backTo(where_, view); }
  /** Whether somebody else made the trip. @param {any} t */
  function theirs(t) { return t.mine === false; }
  /** @param {any} t */
  function party(t) { var p = t.party || { people: [], common: [], can: true }; if (!p.todo) p.todo = []; return p; }
  /** Whether somebody else packs for themselves on it, so that one thing can be enough for all. @param {any} t */
  function several(t) { return !!party(t).shared; }
  /** The bag each of them has: whoever made the trip the old suitcase, a child the rucksack with the bear, a pet its own. @param {any} p */
  function luggage(p) {
    var others = S.trip ? party(main(S.trip)).people.filter(function (/** @type {any} */ x) { return x.kind === 'person' && !x.owner; }) : [], k = others.findIndex(function (/** @type {any} */ x) { return x.key === p.key; }), n = p.kind === 'pet' ? 5 : p.kind === 'child' ? 4 : p.owner ? 0 : 1 + (k < 0 ? others.length : k) % 3;
    return '<span class="trv-bag" style="--x:' + n % 3 * 50 + '%;--y:' + Math.floor(n / 3) * 100 + '%;--s:url(&quot;' + esc(art('bags')) + '&quot;)">' + (p.photo && !p.you ? '<img src="' + esc(p.photo) + '" alt="">' : '') + '</span>';
  }
  /** What holds the things for everyone. */
  function hamper() { return '<span class="trv-bag all" style="--s:url(&quot;' + esc(art('hamper')) + '&quot;)"></span>'; }
  /** What stands under a name. @param {any} p */
  function still(p) { return p.left === undefined ? p.joined ? '' : !p.token ? 'Not yet' : !p.rouh && !p.mailed ? 'Not sent' : 'Invited' : p.left ? p.left + ' left' : p.took ? 'All in' : 'Empty'; }
  /** Everybody's bag, side by side: the tabs of the trip, each with its own list under them. @param {any} t the trip @param {string} on whose list is open */
  function bags(t, on) {
    var all_ = party(t).people, add = theirs(t) || packing(t) ? '' : '<div class="trv-more-of"><button type="button" data-act="add" aria-expanded="' + (S.who === 'add') + '"' + (all_.length < 2 ? '' : ' aria-label="Add who is coming"') + '>' + PLUS + '<b>' + (all_.length < 2 ? 'Add who is coming' : 'Add<span> somebody</span>') + '</b></button></div>', n = all_.length + (several(t) ? 1 : 0);
    if (all_.length < 2) return (begun(t) || S.who === 'add' ? '' : '<div class="trv-bags lone">' + add + '</div>') + (S.who === 'add' ? adding() : '');
    var tab = function (/** @type {string} */ key_, /** @type {string} */ view, /** @type {string} */ says) { return '<li role="presentation"><button type="button" role="tab" id="travelBag-' + esc(key_) + '" aria-controls="travelList" aria-selected="' + (key_ === on) + '" data-go="' + t.id + view + '">' + says + '</button></li>'; };
    return '<div class="trv-bags many' + (n > 4 ? ' full' : '') + (several(t) && all_.length === 4 ? ' five' : several(t) && all_.length === 3 ? ' four' : '') + (n % 4 ? '' : ' even') + '"><ul role="tablist" aria-label="Whose list">' + all_.map(function (/** @type {any} */ p) {
      return tab(p.key, p.you ? '' : p.goer ? '/with/' + p.goer : '/see/' + p.key, luggage(p) + '<b>' + (p.you ? 'You' : esc(p.name)) + '</b><small' + (/\d/.test(still(p)) ? '' : ' class="says"') + '>' + still(p) + '</small>');
    }).join('') + (several(t) ? tab('all', '/with/all', hamper() + '<b>Everyone</b><small>' + stands(t) + '</small>') : '') + '</ul>' + add + '</div>' + (t.offline ? '<p class="trv-small" role="status">' + esc(t.offline) + '</p>' : '') + (S.who === 'add' ? adding() : '');
  }
  var SHUT = '<button type="button" class="trv-round plain" data-act="nobody" aria-label="Close">' + CROSS + '</button>';
  /** The bags at the top, so the sheet under them is seen whole. */
  function inSight() { var x = document.querySelector('#travelBody .trv-bags'); var s_ = document.querySelector('#travelBody .trv-slip'); if (slim() && x) x.scrollIntoView({ block: 'start' }); else if (s_) s_.scrollIntoView({ block: 'nearest' }); }
  /** What there is to say of somebody who packs for themselves, and to change for whoever made the trip. @param {any} t the trip @param {any} p */
  function about(t, p) {
    var made = !theirs(t), says = p.left === undefined ? !made ? p.name + ' has not opened the trip yet.' : p.mailed ? 'The link went to ' + p.email + ' and is not opened yet.' : 'Send the link to ' + p.email + '.' :
      (p.rouh ? p.name + ' packs in ' + p.rouh + '. ' : '') + (p.open ? '' : 'Only ' + p.name + ' sees what is on this list, and what is to do.');
    return !says && !(made && !p.owner) ? '' : '<section class="trv-slip" aria-label="' + esc(p.name) + '">' + (says ? '<p>' + esc(says) + '</p>' : '') + (made && !p.owner ?
      '<p class="trv-check"><label><input type="checkbox" data-allow="' + esc(p.token) + '"' + (p.can ? ' checked' : '') + '>Can change what you share</label></p><p class="trv-acts">' +
      (p.link ? btn('', 'Copy the link', 'data-link="' + esc(p.link) + '"') : '') + btn('quiet', 'Take off the trip', 'data-unshare="' + esc(p.token) + '"') + '</p>' : '') + '</section>';
  }
  /** The sheet somebody is added on. */
  function adding() {
    return '<section class="trv-slip" aria-label="Who is coming?"><h3><label for="travelWho">Who is coming?</label>' + SHUT + '</h3><input id="travelWho" type="text" maxlength="120" autocomplete="off" autocapitalize="words" spellcheck="false" enterkeyhint="search" placeholder="A name, or an email address" value="' + esc(S.asked || '') + '">' +
      '<div id="travelFound" aria-live="polite">' + results() + '</div></section>';
  }
  /** @type {any[]} */
  var FOUND = [];
  /** Whoever the letters find. */
  function results() {
    FOUND = [];
    var f = S.found, said = String(S.asked || '').trim(), mail = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(said);
    if (!f) return '';
    var rows = f.people.filter(function (/** @type {any} */ p) { return said || !p.on; });   // who is coming stands right above
    if (mail && !rows.some(function (/** @type {any} */ p) { return p.emails.indexOf(said.toLowerCase()) >= 0; })) rows = [{ id: '', call: said.charAt(0).toUpperCase() + said.split('@')[0].slice(1), name: '', about: '', kind: 'person', photo: '', emails: [said], typed: true }].concat(rows);
    if (!rows.length) return '<p>' + (said ? f.contacts ? 'Nobody in your contacts is called that. An email address works too.' : 'Write the whole email address.' : f.closed ? '' : 'Nobody is told until you share the trip with them.') + '</p>';
    FOUND = rows;
    return (S.pick || f.closed ? '' : '<p>Nobody is told until you share the trip with them.</p>') + '<ul>' + rows.map(function (/** @type {any} */ p, /** @type {number} */ n) {
      var on = S.pick && S.pick.id === p.id && S.pick.call === p.call, about_ = String(p.about || ''), full = [p.name !== p.call ? p.name : '', about_.indexOf(p.call + ', ') === 0 ? about_.slice(p.call.length + 2) : about_].filter(Boolean).join(', ');
      return '<li><button type="button" class="trv-whom" data-add="' + n + '"' + (p.on ? ' disabled' : '') + (asks(p) ? ' aria-expanded="' + !!on + '"' : '') + '>' + luggage(p) + '<span><b>' + esc(p.call) + '</b>' + (full ? '<small>' + esc(full) + '</small>' : '') + '</span>' + (p.on ? TICK : on ? '' : PLUS) + '</button>' + (on ? chosen(p) : '') + '</li>';
    }).join('') + '</ul>';
  }
  /** Whether there are two ways for somebody to come along: packing for themselves, or packed for. @param {any} p */
  function asks(p) { return p.kind === 'person' && p.emails.length > 0; }
  /** Somebody who can pack for themselves. @param {any} p */
  function chosen(p) {
    var at = S.pick.at;
    if (S.found.closed) return '<form><p>This Rouh is not connected to rouh.land, so a trip cannot be shared from it yet. You can still pack for ' + esc(p.call) + '.</p>' + (p.id ? '<p class="trv-acts">' + btn('', 'I pack for ' + esc(p.call), 'data-act="packfor"') + '</p>' : '') + '</form>';
    return '<form data-share="1"><p>' + esc(p.call) + ' gets this trip and a list of their own, and sees what is for everyone and the bags you pack for others' + (party(main(S.trip)).people.some(function (/** @type {any} */ x) { return x.you && x.open; }) ? '' : ', not your own list or what you have to do') + '.</p>' +
      (p.emails.length > 1 ? '<fieldset><legend>Which address?</legend>' + p.emails.map(function (/** @type {string} */ e) { return '<label><input type="radio" name="email" value="' + esc(e) + '"' + (e === at ? ' checked' : '') + '>' + esc(e) + '</label>'; }).join('') + '</fieldset>' : '') +
      (p.rouh ? '<p>It goes straight into their own Rouh.</p>' : '<label><input type="checkbox" name="notify"' + (S.pick.quiet ? '' : ' checked') + '>Send the link by email' + (p.emails.length > 1 || p.typed ? '' : ' to ' + esc(at)) + '</label>' + (S.pick.quiet ? '<p>Nobody is told. You get the link to send yourself.</p>' : '')) +
      '<p class="trv-acts"><button type="submit" class="trv-btn go">Share the trip</button>' + (p.id ? btn('quiet', 'I pack for ' + esc(p.call), 'data-act="packfor"') : '') + '</p></form>';
  }
  /** Asks who the letters find, a moment after the last one. */
  function seek() {
    var n = ++S.asks, said = String(S.asked || '').trim();
    clearTimeout(S.seeks);
    S.seeks = setTimeout(function () {
      if (!S.trip) return;
      call('/people?trip=' + main(S.trip).id + '&q=' + encodeURIComponent(said)).then(function (j) { if (n === S.asks && S.who === 'add') { S.found = j; S.pick = null; refound(); } }).catch(function (e) { toast(e.said ? e.message : 'There is no connection to Rouh.'); });
    }, S.found ? 220 : 0);
  }
  function refound() { var x = $('travelFound'); if (x) x.innerHTML = results(); }
  /** Somebody comes along, or not any more. @param {any} op @param {(j: any) => void} [then] */
  function people(op, then) {
    var t = S.trip;
    if (S.busy) return;
    S.busy = true;
    call('/' + main(t).id + '/people', op).then(function (j) { S.busy = false; S.main = S.lists[of(j)] = j; if (!t.goer) took(j); else if (S.trip === t && t.see && op.act === 'allow') { t.goer = party(j).people.find(function (/** @type {any} */ x) { return x.key === t.goer.key; }) || t.goer; draw(); } else draw(); hearken(); if (then) then(j); }).catch(function (e) { S.busy = false; toast(e.said ? e.message : 'That was not saved: there is no connection to Rouh.'); });
  }
  /** A child, a pet or somebody else who is packed for. @param {any} p */
  function along(p) {
    people({ act: 'add', contact: p.id }, function (j) {
      S.pick = null;
      if (S.asked) { S.who = S.asked = ''; draw(); } else seek();
      inSight();   // the bag that is there now, or the field, clear of what is said at the foot   // from the first ones offered there may be another to press
      toast(p.call + (asks(p) ? ' is coming, and was not told.' : ' is coming.'), 'Undo', function () { people({ act: 'remove', goer: j.done.goer }, S.who === 'add' ? seek : undefined); });
    });
  }

  /* ---- what one of is enough for ---- */

  /** One change of the list for everyone, drawn at once. @param {any} t @param {any} op */
  function shared(t, op) {
    var p = party(t), me = p.people.find(function (/** @type {any} */ x) { return x.you; }) || { key: '', name: '' }, c = p.common.find(function (/** @type {any} */ x) { return x.id === op.item; });
    if (op.act === 'common_add' && !c) p.common.push({ id: op.item, words: op.words, group: op.group || '', also: op.also || '', pic: PARCEL, in: false, by: '', by_name: '' });
    else if (!c) return;
    else if (op.act === 'common_out') p.common.splice(p.common.indexOf(c), 1);
    else if (op.act === 'common_also') c.also = op.words;
    else if (op.act === 'common_pack') { c.in = op.on; c.in_by = op.on ? me.key : ''; c.in_name = op.on ? me.name : ''; }
    else if (op.act === 'common_take') { c.by = op.on ? me.key : ''; c.by_name = op.on ? me.name : ''; }
  }
  /** @param {any} t @param {string} key */
  function isMe(t, key) { return party(t).people.some(function (/** @type {any} */ x) { return x.you && x.key === key; }); }
  /** What one brings for everyone: how much of it is not in, and how much is. @param {any} t */
  function mine(t) {
    var me = party(t).people.find(function (/** @type {any} */ x) { return x.you; }), held = me ? party(t).common.filter(function (/** @type {any} */ c) { return yours(t, c); }) : [];
    return { left: held.filter(function (/** @type {any} */ c) { return !c.in; }).length, took: held.filter(function (/** @type {any} */ c) { return c.in; }).length };
  }
  /** Whether one brings it: what one took, and everything once nobody else packs for themselves. @param {any} t @param {any} c */
  function yours(t, c) { return !several(t) || !!c.by && isMe(t, c.by); }
  /** Whether nobody brings it and it is not in: what somebody has yet to take. @param {any} t @param {any} c */
  function free(t, c) { return several(t) && !c.in && !c.by; }
  /** The same category on two people's lists is the one with the same name. @param {string} a @param {string} b */
  function same_(a, b) { return String(a || '').trim().toLocaleLowerCase() === String(b || '').trim().toLocaleLowerCase(); }
  /** The category a thing for everyone stands in here: where one's own list has the same words, for two lists seldom name their
   *  categories alike; then the one it was put in. @param {any} t @param {any} c @returns {string} */
  function home_of(t, c) {
    var g = t.groups.find(function (/** @type {any} */ x) { return same_(x.name, c.group); }) || t.groups.find(function (/** @type {any} */ x) { return x.items.some(function (/** @type {any} */ i) { return same_(i.words, c.words) || typeof c.pic === 'number' && c.pic !== PARCEL && i.pic === c.pic; }); });   // the same picture is the same thing in other words
    return g ? g.name : c.group || '';
  }
  /** What is for everyone in one category. @param {any} t @param {string} name @returns {any[]} */
  function under(t, name) { return party(t).common.filter(function (/** @type {any} */ c) { return same_(home_of(t, c), name) || (c.with || []).some(function (/** @type {string} */ x) { return same_(x, name); }); }); }
  /** What is for everyone and in none of the categories on one's own list. @param {any} t @returns {any[]} */
  function loose(t) { return party(t).common.filter(function (/** @type {any} */ c) { return !t.groups.some(function (/** @type {any} */ g) { return same_(g.name, home_of(t, c)); }); }); }
  /** Where a thing stands among the others: what nobody took, one's own, what somebody else brings, what is in. It keeps the
   *  place it had when the page was opened, under the finger. @param {any} t @param {any} c */
  function rank(t, c) {
    if (S.rank[c.id] === undefined) S.rank[c.id] = c.in ? 3 : free(t, c) ? 0 : yours(t, c) ? 1 : 2;
    return S.rank[c.id];
  }
  /** @param {any} t @param {any[]} list @param {number} [from] @param {number} [to] the first and last rank */
  function ranked(t, list, from, to) { return list.filter(function (c) { var r = rank(t, c); return r >= (from || 0) && r <= (to === undefined ? 3 : to); }).sort(function (a, b) { return rank(t, a) - rank(t, b); }); }

  /** One thing one of is enough for. @param {any} t @param {any} c @param {boolean} [whole] on the page that has them all, where it can be ticked for somebody else too */
  function ours(t, c, whole) {
    var can = party(t).can && !t.offline, me = yours(t, c), other = !me && !free(t, c), both = several(t), open_ = '';
    var face_ = pic(c.pic, TICK, '', c.id) + '<span class="trv-name">' + esc(c.words) + also(c) + '</span>';
    var mine_ = can && c.mine && both, menu_ = can && (whole ? mine_ : true);
    if (S.open === c.id && menu_) open_ = '<li class="trv-in"><div class="trv-panel trv-strip"><b>' + esc(c.words) + '</b>' + (mine_ ? btn('', 'Only for me', 'data-alone="' + esc(c.id) + '"') : '') + (whole ? '' : btn('', 'Nobody needs it', 'data-nomore="' + esc(c.id) + '"')) + SHUT_ + alsoField(c, 'Clarification, for everyone', 'ouralso') + '</div></li>';
    return '<li class="trv-one' + (other ? ' other' : '') + (open_ ? ' open' : '') + '"><button type="button" class="trv-thing" aria-pressed="' + !!c.in + '" data-all="' + esc(c.id) + '"' + (can && (whole || !other) ? '' : ' disabled') + '>' + face_ + '</button>' + (can && whole && !c.in ? '<button type="button" class="trv-off" data-nomore="' + esc(c.id) + '" aria-label="Nobody needs it: ' + esc(c.words) + '">' + CROSS + '</button>' : '') +
      (menu_ ? '<button type="button" class="trv-more" data-more="' + esc(c.id) + '" aria-expanded="' + !!open_ + '" aria-label="' + 'Change: ' + esc(c.words) + '">' + DOTS + '</button>' : '') +
      (!both ? '' : c.in ? (isMe(t, c.in_by) ? '' : '<small class="trv-by">' + esc(c.in_name || 'Somebody') + ' packed it</small>') : other ? '<small class="trv-by">' + esc(c.by_name || 'Somebody') + ' brings it</small>' :
        can ? '<button type="button" class="trv-take' + (me ? ' mine' : '') + '" aria-pressed="' + me + '" aria-label="I bring it: ' + esc(c.words) + '" data-take="' + esc(c.id) + '"><span>' + (me ? 'You bring it' : 'I’ll bring it') + '</span></button>' : '<small class="trv-by">Nobody yet</small>') + '</li>' + open_;
  }
  /** How it stands with what is for everyone. @param {any} t */
  function stands(t) {
    var c = party(t).common, n = c.filter(function (/** @type {any} */ i) { return free(t, i); }).length, do_ = party(t).todo.filter(function (/** @type {any} */ d) { return !d.done; }).length;
    var out = c.filter(function (/** @type {any} */ i) { return !i.in; }).length;
    return n ? n + ' to take' : out ? out + ' to pack' : do_ ? do_ + ' to do' : c.length ? 'All in' : 'Empty';   // what is next, and never that all is well while something is open
  }
  /** What was to be brought by somebody who is not coming any more. @param {any} t */
  function dropped(t) {
    /** @type {Record<string, string[]>} */
    var by = {};
    party(t).common.forEach(function (/** @type {any} */ c) { if (c.was && free(t, c)) (by[c.was] = by[c.was] || []).push(c.words); });
    return Object.keys(by).map(function (n) { return '<p class="trv-small" role="status">' + esc(n) + ' is not coming any more. Nobody brings this now: ' + by[n].map(esc).join(', ') + '.</p>'; }).join('');
  }
  /** What is for everyone and has no category here. @param {any} t */
  function forAll(t) {
    var c = loose(t);
    return !c.length ? '' : '<section class="trv-group" data-sec="all"><h3>Also for everyone</h3><ul class="trv-things">' + ranked(t, c).map(function (i) { return ours(t, i); }).join('') + '</ul></section>';
  }
  /** Everything one of is enough for: who brings what, and what nobody took. @param {any} t */
  function everyone(t) {
    var c = party(t).common, can = party(t).can && !t.offline, names = /** @type {string[]} */ ([]);
    t.groups.concat(t.out_groups, c.map(function (/** @type {any} */ i) { return { name: home_of(t, i) }; })).forEach(function (/** @type {any} */ g) { if (g.name && under(t, g.name).length && !names.some(function (x) { return same_(x, g.name); })) names.push(g.name); });
    var first_ = function (/** @type {string} */ x) { return Math.min.apply(null, under(t, x).map(function (c_) { return rank(t, c_) ? 1 : 0; })); };   // where something is still to be taken comes first
    names.sort(function (x, y) { return first_(x) - first_(y); });
    var rest = under(t, ''), part = function (/** @type {string} */ name, /** @type {any[]} */ list, /** @type {string} */ id) {
      return '<section class="trv-group" data-sec="' + esc(id) + '"' + (name || names.length ? '><h3>' + esc(name || 'Anything else') + '</h3>' : ' aria-label="For everyone">') + '<ul class="trv-things">' + ranked(t, list).map(function (i) { return ours(t, i, true); }).join('') + (can ? adder(name, name ? name + ', for everyone' : 'what is for everyone', 'common') : '') + '</ul></section>';
    };
    return dropped(t) + paper(t) + (c.length ? '' : '<p class="trv-small">Write down what you need only one of, such as sunscreen or a charger. Then any of you can say: I’ll bring it.</p>') +
      names.map(function (x) { return part(x, under(t, x), 'e-' + x); }).join('') + (rest.length || can ? part('', rest, 'rest') : '');
  }
  /** @param {string} n */
  function whose(n) { return n + (/s$/i.test(n) ? '’' : '’s'); }
  /** The tab of somebody who packs for themselves: what there is to say of them, and their list while they let the others look. @param {any} t */
  function look_at(t) {
    var p = party(main(t)).people.find(function (/** @type {any} */ x) { return x.key === t.goer.key; }) || t.goer;
    return (t.closed ? '' : '<p class="trv-small">Only ' + esc(p.name) + ' can change this list.</p>' + paper(t)) + t.groups.map(function (/** @type {any} */ g) {
      return '<section class="trv-group"><h3>' + esc(g.name) + '</h3><ul class="trv-things">' + g.items.map(function (/** @type {any} */ i) {
        return '<li><div class="trv-thing look' + (i.in ? ' in' : '') + '">' + pic(i.pic, TICK) + '<span class="trv-name">' + esc(i.words) + also(i) + (i.in ? '<small class="trv-said">, packed</small>' : '') + '</span></div>' + (i.n ? '<span class="trv-more trv-many"><b class="trv-n">' + i.n + '</b></span>' : '') + '</li>';
      }).join('') + '</ul></section>';
    }).join('') + about(main(t), p);
  }

  /** Whether the to-do list that is open is the one of all of them. @param {any} t */
  function of_all(t) { return !t.goer && /with\/all$/.test(S.view); }
  /** The to-do list that goes with the list that is open. What is for everyone is one's own once nobody else packs. @param {any} t @returns {any[]} */
  function errands(t) { return of_all(t) ? party(t).todo : t.goer || several(t) ? t.todo : t.todo.concat(party(t).todo); }
  /** Whose the to-do list is, when there is more than one. @param {any} t */
  function todo_of(t) { return party(main(t)).people.length < 2 ? 'To do' : of_all(t) ? 'Everyone’s to-do' : t.goer ? esc(whose(t.goer.name)) + ' to-do' : 'Your to-do'; }
  /** Whether what is to do folds to a label beside what the trip is for, rather than to a line. @param {any} t */
  function chips(t) { return packing(t) && !of_all(t) && !t.see; }
  /** What is to be done before the trip, on a sheet of paper clipped over the things. @param {any} t */
  function paper(t) {
    var list_ = errands(t), can = !t.see && (!of_all(t) || party(t).can && !t.offline), chip = chips(t), title = todo_of(t), left_ = open(t);
    if (!list_.length && !can || chip && S.folded.todo) return '';   // a label beside what the trip is for (`switches`)
    var shut_ = S.folded.todo && list_.length, redo = S.redo && can && !shut_ && list_.length;
    var head_ = !list_.length && !chip ? '' : '<h3><button type="button" class="trv-h" data-unfold="todo" aria-expanded="' + !shut_ + '"><span>' + title + '</span>' + (shut_ ? left_ ? '<b>' + left_ + '</b>' : '<small>All done</small>' : '') + PAST + '</button>' +
      (can && list_.length && !shut_ ? redo ? btn('', 'Done', 'data-act="redo"', 'Done changing what is to do') : '<button type="button" class="trv-round plain" data-act="redo" aria-label="Change or delete what is to do">' + PEN + '</button>' : '') + '</h3>';
    if (shut_) return '<section class="trv-paper shut">' + head_ + '</section>';
    return '<section class="trv-paper" data-sec="todo" aria-label="' + title + '">' + head_ + '<ul>' + list_.map(function (/** @type {any} */ d) {
      return '<li>' + (redo ? '<textarea class="trv-errand" data-retodo="' + esc(d.id) + '" rows="1" maxlength="160" autocomplete="off" enterkeyhint="done" aria-label="To do">' + esc(d.words) + '</textarea><button type="button" class="trv-round plain" data-untodo="' + esc(d.id) + '" aria-label="Delete: ' + esc(d.words) + '">' + CROSS + '</button>' :
        errand(d, can ? 'button type="button" aria-pressed="' + !!d.done + '" data-todo="' + esc(d.id) + '"' : 'span data-done="' + !!d.done + '"')) + '</li>';
    }).join('') + '</ul>' + (can ? '<form data-todos="1"><label>' + PLUS + '<input type="text" maxlength="160" autocomplete="off" enterkeyhint="done" placeholder="' + (list_.length ? 'Add' : 'To do before you go') + '" aria-label="Add to what is to do"></label></form>' : '') + '</section>';
  }
  /** One change of a to-do list, sent to the one the line is on. @param {any} op @param {any} [on] the list it was on */
  function jot(op, on) {
    var t = on && S.lists[of(on)] || S.trip, all_ = op.act === 'todo_add' ? op.all === undefined ? of_all(t) : op.all : !t.goer && party(t).todo.some(function (/** @type {any} */ d) { return d.id === op.item; });
    delete op.all;
    if (all_) op.act = 'all_' + op.act;
    push(t, op);
    return all_;
  }
  /** Whether several are on it and packing has begun: then what is to pack comes first, and everything else is small. @param {any} t */
  function packing(t) { var m = t && main(t); return !!m && party(m).people.length > 1 && begun(m); }
  /** How much of what is to do is not done. @param {any} t */
  function open(t) { return errands(t).filter(function (/** @type {any} */ d) { return !d.done; }).length; }
  /** One line of the sheet. @param {any} d @param {string} as */
  function errand(d, as) { return '<' + as + ' class="trv-todo"><span class="trv-box">' + TICK + '</span><span class="trv-what"><span>' + esc(d.words) + '</span></span></' + as.split(' ')[0] + '>'; }

  /** A trip in small: its sticker once it is over, and until then a corner of its poster. @param {any} o */
  function token(o) { return /^(ahead|away)$/.test(o.state) ? '<img class="trv-mini" src="' + esc(sheets(o.scene, o.poster).wide) + '" alt="">' : sticker(o); }
  /** Another trip, by the sticker it leaves. @param {any} o @param {string} data @param {boolean} [on] */
  function stamp(o, data, on) {
    return '<button type="button" class="trv-stamp" ' + data + (on === undefined ? '' : ' aria-pressed="' + on + '"') + ' aria-label="' + esc('As for ' + o.place + ', ' + o.when + ', ' + many(o.nights, 'night')) + '">' + token(o) + (on ? TICK : '') + '<span><b>' + esc(o.place) + '</b>' + many(o.nights, 'night') + '</span></button>';
  }
  /** Every trip one can be a copy of, those to the same place first. @param {string} place @param {number} [but] @returns {any[]} */
  function sources(place, but) {
    var s = S.trips, said = place.trim().split(',')[0].toLocaleLowerCase(), near = function (/** @type {any} */ o) { return said.length > 2 && o.place.toLocaleLowerCase().indexOf(said) === 0 ? 0 : 1; };
    return !s ? [] : (s.ask ? [s.ask] : []).concat(s.past, s.ahead).filter(function (/** @type {any} */ o) { return o.id !== but; }).sort(function (/** @type {any} */ a, /** @type {any} */ b) { return near(a) - near(b); });
  }
  /** What the new trip copies, in words. */
  function as_said() { var o = sources('').find(function (x) { return x.id === S.like; }); return (o ? 'As for ' + o.place + ', with' : 'With') + ' nothing packed.'; }
  /** Which trip this one is packed as. @param {any} t */
  function choose(t) {
    var from = sources(t.place, t.id);
    return '<section class="trv-group"><h3>Pack as for</h3><div class="trv-stamps">' + from.slice(0, S.all ? 99 : 6).map(function (o) { return stamp(o, 'data-copy="' + o.id + '"'); }).join('') + '</div><p class="trv-acts">' +
      (from.length > 6 && !S.all ? btn('', 'Show ' + (from.length - 6) + ' more', 'data-act="all"') : '') + btn('', 'Not now', 'data-act="copy"') + '</p></section>';
  }
  /** Another trip by its name, and by its month when it went to the same place. @param {any} o @param {any} t */
  function which(o, t) {
    if (!o.start || o.place !== t.place) return o.place;
    var d = new Date(o.start + 'T12:00'), now = new Date();
    return o.place + ' in ' + d.toLocaleDateString('en-GB', Math.abs(+d - +now) < 300 * 864e5 ? { month: 'long' } : { month: 'long', year: 'numeric' });
  }
  /** A trip like this one, offered once. @param {any} t */
  function alike(t) {
    var o = t.like;
    return !o || t.choosing ? '' : '<section class="trv-like">' + token(o) + '<div><h3>Pack as for ' + esc(which(o, t)) + '?</h3><p>That list takes the place of this one, with numbers for ' + many(t.nights, 'night') + '.</p><p class="trv-acts">' + btn('', 'Copy it', 'data-copy="' + o.id + '"') + btn('quiet', 'No', 'data-act="unlike"') + '</p></div></section>';
  }

  /** @param {any} t */
  function door(t) {
    party(t).common.forEach(function (/** @type {any} */ c) { if (free(t, c)) S.gaps[c.id] = true; });   // what nobody took when the page was opened stays, under the finger
    var can = party(t).can && !t.offline, gaps = party(t).common.filter(function (/** @type {any} */ c) { return S.gaps[c.id]; }), done = !bagLeft(t) && !mine(t).left && !gaps.some(function (/** @type {any} */ c) { return free(t, c); }) && t.door.length > 0 && t.door.every(function (/** @type {any} */ i) { return i.in; });
    return poster('door', done ? 'Off you go' : t.door_name, [], { back: backTo(t.place, String(t.id)) }) +
      '<ul class="trv-door">' + gaps.map(function (/** @type {any} */ c) {
        var me = yours(t, c), nobody_ = free(t, c);
        return '<li class="trv-gap"><button type="button" class="trv-tag" aria-pressed="' + !!c.in + '" ' + (nobody_ && !c.in ? 'data-take="' + esc(c.id) + '" aria-label="I bring it: ' + esc(c.words) + '"' : 'data-all="' + esc(c.id) + '"') + (can && (me || nobody_) ? '' : ' disabled') + '>' + pic(c.pic, TICK, '', c.id) + '<span class="trv-name">' + esc(c.words) + also(c) + '<small' + (nobody_ && !c.in ? ' class="go">I’ll bring it' : '>' + (me ? 'You bring it' : esc(c.by_name || c.in_name || 'Somebody') + ' brings it')) + '</small></span></button></li>';
      }).join('') + t.door.map(function (/** @type {any} */ i) {
        return '<li><button type="button" class="trv-tag" aria-pressed="' + !!i.in + '" data-pack="' + i.id + '">' + pic(i.pic, TICK) + '<span class="trv-name">' + esc(i.words) + also(i) + '</span></button></li>';
      }).join('') + '</ul>';
  }
  /** @param {any} t */
  function bagRows(t) { return once(t.groups.reduce(function (/** @type {any[]} */ a, /** @type {any} */ g) { return a.concat(g.items); }, [])); }
  /** Each thing once, in however many categories it is. @param {any[]} rows @returns {any[]} */
  function once(rows) { var had = /** @type {Record<string, boolean>} */ ({}); return rows.filter(function (i) { return !had[i.id] && (had[i.id] = true); }); }
  /** @param {any} t */
  function bagLeft(t) { return bagRows(t).filter(function (/** @type {any} */ i) { return !i.in; }).length; }

  /** The one question. @param {any} t */
  function back(t) {
    var rows_ = bagRows(t), took_ = t.groups.map(function (/** @type {any} */ g) {
      var in_ = g.items.filter(function (/** @type {any} */ i) { return i.in && !i.extra && rows_.indexOf(i) >= 0; });
      return !in_.length ? '' : '<h4>' + esc(g.name) + '</h4><ul class="trv-things">' + in_.map(function (/** @type {any} */ i) {
        return '<li><button type="button" class="trv-thing never" aria-pressed="' + !!S.unused[i.id] + '" data-never="' + i.id + '">' + pic(i.pic, CROSS) + '<span class="trv-name">' + esc(i.words) + also(i) + '</span></button></li>';
      }).join('') + '</ul>';
    }).join('');
    return poster('home', 'Home again', ['Back from ' + esc(t.place) + '.'], { back: home('your past trips', 'past') }) +
      '<section class="trv-group"><h3><label for="travelMissed">What did you wish you had?</label></h3><form data-missed="1" class="trv-line"><input id="travelMissed" type="text" maxlength="120" autocomplete="off" enterkeyhint="done">' +
      btn('', 'Add', 'data-act="missed"') + '</form>' +
      (S.missed.length ? '<ul class="trv-notes">' + S.missed.map(function (/** @type {string} */ w, /** @type {number} */ n) {
        return '<li><button type="button" data-unmiss="' + n + '" aria-label="Take away: ' + esc(w) + '">' + esc(w) + CROSS + '</button></li>';
      }).join('') + '</ul>' : '') + '</section>' +
      (took_ ? '<section class="trv-group"><h3>What did you never use?</h3>' + took_ + '</section>' : '');
  }
  /** Something not needed, one press from being back. @param {any} o */
  function putBack(o) {
    return '<li><button type="button" class="trv-thing off" data-in="' + o.id + '" aria-label="Needed after all: ' + esc(o.words) + '">' + pic(o.pic, PLUS) + '<span class="trv-name">' + esc(o.words) + also(o) + '</span></button></li>';
  }
  /** A trip that is over and answered. @param {any} t */
  function done(t) {
    var l = t.learned || {}, missed = l.missed || [], unused = l.unused || [], packed = bagRows(t).filter(function (/** @type {any} */ i) { return i.in; }), h = '';
    missed.forEach(function (/** @type {any} */ m) { h += '<li><span>' + esc(m.words) + (m.had ? ': on your list already' : ': on your list now') + (l.sorting && !m.had ? '' : ', under ' + esc(m.group)) + '.</span>' + (m.had ? '' : btn('', 'Take it off', 'data-off="' + m.id + '"')) + '</li>'; });
    if (unused.length) h += '<li>' + (unused.length === 1 ? 'This stays' : 'These stay') + ' home next time:</li>';
    var say = packed.length ? many(packed.length, 'thing') + ' packed for ' + many(t.nights, 'night') : many(t.nights, 'night'), said = !t.learned ? '' :
      '<section class="trv-group trv-next" aria-label="For next time">' + (h ? '<h3>For next time</h3><ul class="trv-learned">' + h + '</ul>' : '<h3>Nothing to change</h3>') +
      (unused.length ? '<ul class="trv-things">' + unused.map(putBack).join('') + '</ul>' : '') + '<p class="trv-acts">' + btn('', 'Change my answer', 'data-act="reopen"') + '</p></section>';
    return poster(t.scene, t.place, [esc(t.when), say], { own: t.poster, low: true, back: home('your past trips', 'past') }) +
      '<div class="trv-stuck">' + sticker(t, S.stuck === t.id ? 'now' : '') + '</div>' + (S.told === t.id ? said + went(t) : went(t) + said);   // what was just answered is read first
  }
  /** The list of a trip that is over, to read. @param {any} t */
  function went(t) {
    var any = bagRows(t).some(function (/** @type {any} */ i) { return i.in; });
    var lay = function (/** @type {any[]} */ items) { return '<ul class="trv-things">' + items.map(function (i) { return '<li><span class="trv-thing">' + shape(i, i.n ? '<b class="trv-n">' + i.n + '</b>' : '') + '<span class="trv-name">' + esc(i.words) + also(i) + '</span></span></li>'; }).join('') + '</ul>'; };
    var left = any ? bagRows(t).filter(function (/** @type {any} */ i) { return !i.in; }) : [];
    return t.groups.map(function (/** @type {any} */ g) {
        var in_ = g.items.filter(function (/** @type {any} */ i) { return i.in || !any; });
        return in_.length ? '<section class="trv-group"><h3>' + esc(g.name) + '</h3>' + lay(in_) + '</section>' : '';
      }).join('') + (left.length ? '<section class="trv-group trv-left"><h3>Not packed</h3>' + lay(left) + '</section>' : '') +
      (t.todo.concat(party(t).todo).length ? '<section class="trv-paper" aria-label="What was to do"><h3>To do</h3><ul>' + t.todo.concat(party(t).todo).map(function (/** @type {any} */ d) { return '<li>' + errand(d, 'span data-done="' + !!d.done + '"') + '</li>'; }).join('') + '</ul></section>' : '');
  }

  /** Every trip there is, on two tabs: the ones ahead as their posters, the ones behind by their stickers. @param {any} d */
  function journeys(d) {
    var past = S.view === 'past', tab = function (/** @type {string} */ view, /** @type {string} */ name, /** @type {boolean} */ on) {
      return '<button type="button" role="tab" id="travelTab' + name + '" aria-controls="travelTrips" aria-selected="' + on + '" data-go="' + view + '">' + name + '</button>';
    }, ask = d.ask ? card(d.ask, 'Back from ' + d.ask.place, 'home', 'What did you miss?', '') : '';
    return poster('trips', 'Your trips', [], { corner: btn('paper', 'Master list', 'data-go="list"') }) +
      '<div class="trv-tabs" role="tablist" aria-label="Your trips">' + tab('', 'Upcoming', !past) + tab('past', 'Past', past) + '</div>' +
      '<div id="travelTrips" role="tabpanel" aria-labelledby="travelTab' + (past ? 'Past' : 'Upcoming') + '">' + (past ? been(d, ask) : coming(d, ask)) + '</div>';
  }
  /** @param {any} d @param {string} ask the trip there is a question about */
  function coming(d, ask) {
    return (d.ahead.length || ask ? '<section class="trv-rest"><ul>' + ask + d.ahead.map(function (/** @type {any} */ t) {
      return card(t, t.place, t.scene, t.when, (t.state === 'away' ? 'Under way' : t.away === 0 ? 'Leaving today' : t.away === 1 ? 'Leaving tomorrow' : 'In ' + t.away + ' days') + ': ' + (t.left ? t.left + ' to pack' : 'all packed') + (t.todo ? ', ' + t.todo + ' to do' : ''));
    }).join('') + '</ul></section>' : '') + (d.ahead.length ? '' : none(d)) + (d.past.length ? suitcase(d.past.slice(0, 2 * SPOTS.length)) : '');
  }
  /** @param {any} d @param {string} ask */
  function been(d, ask) {
    if (!d.past.length && !ask) return suitcase([]);
    return (ask ? '<section class="trv-rest"><ul>' + ask + '</ul></section>' : '') + '<section class="trv-group trv-been"><ul>' + d.past.map(function (/** @type {any} */ t) {
      return '<li><button type="button" data-go="' + t.id + '">' + sticker(t) + '<span><b>' + esc(t.place) + '</b><span>' + esc(t.when) + '</span></span></button></li>';
    }).join('') + '</ul>' + (d.total > d.past.length ? '<p class="trv-acts">' + btn('', 'Show more', 'data-act="older"') + '</p>' : '') + '</section>';
  }

  /** Another trip, as a strip of its poster. @param {any} t @param {string} title @param {string} scene @param {string} [when] what its stub says @param {string} [left] */
  function card(t, title, scene, when, left) {
    return '<li><button type="button" class="trv-card ' + esc(scene) + '" data-go="' + t.id + '"><img src="' + esc(sheets(scene, scene === t.scene && t.poster).wide) + '" alt="" loading="lazy"><b>' + esc(title) + '</b>' + (t.by ? '<span>Shared by ' + esc(t.by) + '</span>' : '') + '<em><strong>' + esc(when) + '</strong>' + esc(left) + '</em>' + '</button></li>';
  }
  /** @param {any} d */
  function none(d) {
    var say = d.calendar === 'on' ? 'When a trip is in your calendar, its list is ready here.' : d.calendar === 'broken' ? 'Your calendar cannot be read just now.' : 'Connect your calendar, and each trip in it has its list ready here.';
    return '<section class="trv-group trv-none"><h3>' + (d.reading ? 'Looking for your next trip' : 'No trip ahead') + '</h3><p>' + say + '</p>' +
      (d.calendar === 'on' ? '' : '<p class="trv-acts"><a class="trv-btn" href="/anatomy/connections">Connections</a></p>') + '</section>';
  }

  /** @param {Date} d */
  function iso(d) { return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  /** @param {number} n */
  function ahead(n) { var d = new Date(); d.setDate(d.getDate() + n); return d; }
  /** Where, when and how long: a new trip, or one being changed. @param {any} [t] */
  function form(t) {
    var f = S.form || (S.form = t ? { place: t.place, start: t.start, nights: t.nights } : blank());
    var quick = [0, 1, 2, 3, 4, 5, 6].map(ahead), other = !!f.start && !quick.some(function (q) { return iso(q) === f.start; }), far = new Date(f.start + 'T12:00');
    var leaf = function (/** @type {string} */ top, /** @type {any} */ big) { return '<small>' + top + '</small><b>' + big + '</b>'; },
      name = function (/** @type {Date} */ d, /** @type {number} */ n) { return n === 0 ? 'Today' : n === 1 ? 'Tomorrow' : d.toLocaleDateString('en-GB', { weekday: 'short' }); };
    return '<form class="trv-form" novalidate id="travelForm" data-trip="' + (t ? t.id : '') + '">' + (t ? '<p><label for="travelPlace">Where to?</label><input id="travelPlace" name="place" type="text" maxlength="80" autocomplete="off" required value="' + esc(f.place) + '"></p>' : twin(f) + '<div>') +
      '<fieldset id="travelDay"><legend>Which day do you leave?' + (f.read && !f.start ? '<small>Rouh did not find it.</small>' : '') + '</legend><div class="trv-days">' + quick.map(function (d, n) {
        return '<button type="button" aria-pressed="' + (f.start === iso(d)) + '" data-day="' + iso(d) + '">' + leaf(name(d, n), d.getDate()) + '</button>';
      }).join('') + '<label class="trv-date' + (other ? ' on' : '') + '">' + leaf(other ? far.toLocaleDateString('en-GB', { month: 'short' }) : 'Later', other ? far.getDate() : '…') + '<input type="date" name="start" aria-label="Another day" value="' + esc(f.start) + '"></label></div></fieldset>' +
      '<fieldset class="trv-long" id="travelLong"><legend>How many nights?' + (f.read && f.start && f.nights === null ? '<small>Rouh did not find it.</small>' : '') + '</legend><div class="trv-nights"><button type="button" class="trv-round" data-nights="-1" aria-label="One night less">' + LESS + '</button><output>' + (f.nights === null ? '?' : f.nights) + '</output><button type="button" class="trv-round" data-nights="1" aria-label="One night more">' + PLUS + '</button></div></fieldset>' +
      (t ? '<p class="trv-acts"><button type="submit" class="trv-btn go">Save</button></p>' : '</div><div>' + found(f) + '</div>' + as_(f)) + '</form>';
  }
  /** A new trip nothing is known of: what is not known is asked, never guessed. */
  function blank() { return { place: '', start: '', nights: null, switches: null, todo: [], facts: null, read: false }; }
  /** What else Rouh read: what the trip is for, unless it is packed as another, and what is to do before it. @param {any} f */
  function found(f) {
    var on = (f.switches || []).filter(function (/** @type {any} */ s) { return s.on; }), tight = !S.more && slim() && f.switches && f.switches.length > 3, row = tight && on.length < 3;
    return (f.switches && f.switches.length && !S.like ? '<fieldset class="trv-for"><legend>What is it for?</legend>' + labels(tight && !row ? on : f.switches, 'for', row, tight ? 'More' : slim() && f.switches.length > 3 ? 'Fewer' : '') + '</fieldset>' : '') +
      '<section class="trv-paper" aria-label="To do before you go">' + (f.todo.length ? '<h3>To do</h3>' : '') + '<ul>' + f.todo.map(function (/** @type {string} */ w, /** @type {number} */ n) {
        return '<li><textarea class="trv-errand" rows="1" maxlength="160" autocomplete="off" aria-label="To do">' + esc(w) + '</textarea><button type="button" class="trv-round plain" data-notodo="' + n + '" aria-label="Take off: ' + esc(w) + '">' + CROSS + '</button></li>';
      }).join('') + '<li><label>' + PLUS + '<textarea class="trv-errand" rows="1" maxlength="160" autocomplete="off" enterkeyhint="done" placeholder="' + (f.todo.length ? 'Add' : 'To do before you go') + '" aria-label="Add to what is to do"></textarea></label></li></ul></section>';
  }
  /** Each line of what is to do, as tall as its words. */
  function tall() { document.querySelectorAll('#travelView .trv-errand').forEach(function (/** @type {any} */ x) { x.style.height = 'auto'; x.style.height = x.scrollHeight + 'px'; }); }
  /** The trip this may be already, when one to the same place is on the same days. @param {any} f */
  function twin(f) {
    var said = f.place.trim().split(',')[0].toLocaleLowerCase(), day = function (/** @type {string} */ s, /** @type {number} */ n) { var d = new Date(s + 'T12:00'); d.setDate(d.getDate() + n); return iso(d); };
    var o = said && f.start && S.trips && S.trips.ahead.find(function (/** @type {any} */ x) { return x.place.split(',')[0].toLocaleLowerCase() === said && x.start <= day(f.start, f.nights || 0) && f.start <= day(x.start, x.nights); });
    return o ? '<section class="trv-like">' + token(o) + '<div><h3>Is it this one?</h3><p>' + esc(o.place) + ', ' + esc(o.when) + ', is on your trips already.</p><p class="trv-acts">' + btn('go', 'Open it', 'data-go="' + o.id + '"') + '</p></div></section>' : '';
  }
  /** What the new trip begins with: what fits the place, or the list of an earlier one. @param {any} f */
  function as_(f) {
    var from = sources(f.place), least = S.all ? 99 : 5;
    if (!from.length) return '';
    if (S.like) from = from.filter(function (o) { return o.id === S.like; }).concat(from.filter(function (o) { return o.id !== S.like; }));
    return '<fieldset class="trv-as"><legend>Pack as for another trip?</legend><div class="trv-stamps"><button type="button" class="trv-stamp fresh" data-like="0" aria-pressed="' + !S.like + '"><i>New<br>list</i>' + (S.like ? '' : TICK) + '<span>What fits the place</span></button>' +
      from.slice(0, least).map(function (o) { return stamp(o, 'data-like="' + o.id + '"', S.like === o.id); }).join('') + '</div>' + (from.length > least ? '<p class="trv-acts">' + btn('', 'Show ' + (from.length - least) + ' more', 'data-act="all"') + '</p>' : '') + '</fieldset>';
  }
  /** A new trip: first whatever there is of it, then what Rouh made of that, to be put right. */
  function fresh() {
    var leave = backTo(!S.from ? 'your trips' : S.from === 'past' ? 'your past trips' : 'the trip', S.from);
    if (NEW.step !== 'check') {
      var busy = NEW.step === 'reading';
      return poster('new', 'New trip', [S.like ? as_said() : ''], { back: leave }) + '<form class="trv-paper trv-tell' + (busy ? ' reads' : '') + '" id="travelTell" data-tell="1"><label for="travelText">Where to, and when?</label>' +
        '<textarea id="travelText" rows="5" maxlength="20000"' + (busy ? ' readonly' : '') + ' placeholder="Paste a booking, or write it your way: Lisbon from Friday to Monday, work and a day at the beach. Buy sun cream.">' + esc(NEW.text) + '</textarea>' +
        '<div class="trv-snaps">' + NEW.pics.map(function (/** @type {any} */ p, /** @type {number} */ n) {
          return '<span class="trv-snap">' + (p.plain ? '<i>' + esc(p.name) + '</i>' : '<img src="' + esc(p.url) + '" alt="Picture ' + (n + 1) + '">') + (busy ? '' : '<button type="button" class="trv-off" data-nopic="' + n + '" aria-label="Take away picture ' + (n + 1) + '"><span>' + CROSS + '</span></button>') + '</span>';
        }).join('') + (busy || NEW.pics.length >= PICTURES ? '' : '<label class="trv-photo">' + PHOTO + '<span>' + (NEW.pics.length ? 'Another' : 'Add a ticket or a picture') + '</span><input type="file" id="travelPhoto" accept="image/*" multiple></label>') + '</div></form>';
    }
    return poster('new', '', [], { back: '<button type="button" class="trv-round" data-act="retell" aria-label="Back to what you wrote">' + BACK + '</button>', title: '<textarea id="travelPlace" aria-label="Where to?" rows="1" maxlength="80" autocomplete="off" autocapitalize="words" spellcheck="false" enterkeyhint="done" placeholder="Where to?" aria-describedby="travelWants">' + esc(S.form && S.form.place || '') + '</textarea><p id="travelWants" role="status">' + said_() + '</p>' }) + form();
  }
  /** What stands under the place: its days, or what went wrong. */
  function said_() {
    var f = S.form || blank();
    if (f.failed) return esc(f.failed);
    if (!f.start || f.nights === null) return S.like ? as_said() : f.read && !f.place.trim() ? 'Rouh did not find the place.' : '';
    var a = new Date(f.start + 'T12:00'), z = new Date(f.start + 'T12:00'), say = function (/** @type {Date} */ d, /** @type {boolean} */ month) { return d.toLocaleDateString('en-GB', month ? { weekday: 'short', day: 'numeric', month: 'long' } : { weekday: 'short', day: 'numeric' }).replace(',', ''); };
    z.setDate(z.getDate() + f.nights);
    return f.nights ? say(a, a.getMonth() !== z.getMonth()) + ' to ' + say(z, true) : say(a, true);
  }

  /* ---- what a new trip is read from ---- */

  /** One picture, small enough to send and large enough to read. @param {File} file @returns {Promise<any>} */
  function snap(file) {
    var url = URL.createObjectURL(file), im = new Image();
    return new Promise(function (ok, no) { im.onload = ok; im.onerror = no; im.src = url; }).then(function () {
      var k = Math.min(1, SIDE / Math.max(im.naturalWidth, im.naturalHeight)), c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(im.naturalWidth * k));
      c.height = Math.max(1, Math.round(im.naturalHeight * k));
      var x = /** @type {any} */ (c.getContext('2d'));
      x.fillStyle = '#fff';
      x.fillRect(0, 0, c.width, c.height);
      x.drawImage(im, 0, 0, c.width, c.height);
      return { url: c.toDataURL('image/jpeg', 0.86), name: file.name };
    }, function () {   // a kind this browser cannot draw, which Rouh may still open
      if (file.size > 4e6) throw new Error('too large');
      return new Promise(function (ok, no) { var r = new FileReader(); r.onload = function () { ok({ url: r.result, name: file.name, plain: true }); }; r.onerror = no; r.readAsDataURL(file); });
    }).finally(function () { URL.revokeObjectURL(url); });
  }
  /** @param {any} files */
  function pictures(files) {
    var some = Array.from(files).filter(function (/** @type {any} */ f) { return /^image\//.test(f.type) || /\.hei[cf]$/i.test(f.name); }), room = PICTURES - NEW.pics.length - (NEW.making ? NEW.making.many : 0);
    if (some.length > room) toast('Rouh reads ' + PICTURES + ' pictures at the most.');
    some = some.slice(0, Math.max(0, room));
    if (!some.length) return;
    var mine = some.reduce(function (/** @type {Promise<any>} */ before, /** @type {any} */ f) {
      return before.then(function () { return snap(f); }).then(function (p) { NEW.pics.push(p); draw(); }).catch(function () { toast('That picture could not be opened.'); }).then(function () { making.many--; });
    }, NEW.making ? NEW.making.done : Promise.resolve()).then(function () { if (NEW.making === making) NEW.making = null; });
    var making = { many: some.length + (NEW.making ? NEW.making.many : 0), done: mine };
    NEW.making = making;
  }
  /** Gives Rouh what there is of the trip, and waits for what it makes of it. */
  function tell() {
    if (NEW.making) {   // a picture still being made small: it is waited for, never left behind
      if (!NEW.wants) { NEW.wants = true; toast('Opening the picture.'); NEW.making.done.then(function () { NEW.wants = false; if (NEW.step === 'tell' && S.view === 'new') tell(); }); }
      return;
    }
    var words = NEW.text.trim();
    if (!words && !NEW.pics.length) {
      if (!S.like) { toast('Write where you are going, or add a picture.'); $('travelText').focus(); return; }
      check(Object.assign(blank(), { place: (sources('').find(function (o) { return o.id === S.like; }) || { place: '' }).place }));
      return;
    }
    hush();
    NEW.step = 'reading';
    NEW.key = '';
    draw();
    call('', { act: 'read', text: words, pictures: NEW.pics.map(function (/** @type {any} */ p) { return p.url; }) }).then(function (j) { if (NEW.step === 'reading') { NEW.key = j.key; hear(); } }).catch(unread);
  }
  /** @param {any} e */
  function unread(e) {
    if (NEW.step !== 'reading') return;
    if (!e.said) { NEW.step = 'tell'; if (S.view === 'new') draw(); toast('There is no connection to Rouh. What you wrote is still here.'); return; }
    check(Object.assign(blank(), { failed: 'Rouh could not read it just now. Fill it in here.' }));
  }
  /** Asks whether it is read, until it is. */
  function hear() {
    clearTimeout(NEW.timer);
    if (NEW.step !== 'reading' || !NEW.key) return;
    var key_ = NEW.key;
    call('/read/' + key_).then(function (j) {
      if (NEW.key !== key_ || NEW.step !== 'reading') return;
      if (j.reading) { NEW.timer = window.setTimeout(hear, 1200); return; }
      if (j.failed) { unread({ said: true }); return; }
      if (j.like && !S.like) S.like = j.like;
      check(Object.assign(blank(), j, { read: true }, !j.place && !j.start && j.nights === null ? { read: false, failed: 'Rouh found no trip in it. Fill it in here, or go back and add to it.' } : {}));
    }).catch(function (e) { if (e.said) unread(e); else NEW.timer = window.setTimeout(hear, 3000); });
  }
  /** What is known of the new trip, to be put right. @param {any} f */
  function check(f) {
    NEW.step = 'check';
    NEW.key = '';
    S.form = NEW.form = f;
    hush();
    if (S.view !== 'new' || !S.shown) return;
    S.more = S.all = false;
    draw();
    $('travelBody').scrollTop = 0;
  }

  /* ---- your list ---- */

  var EACH = [['0', 'No number'], ['1', 'One a night'], ['0.5', 'One for 2 nights'], ['0.33', 'One for 3 nights']];
  /** @param {any} v @param {any[]} from @param {string} id @param {string} label @param {string} data */
  function pick(v, from, id, label, data) {
    return '<p><label for="' + id + '">' + label + '</label><select id="' + id + '" ' + data + '>' + from.map(function (o) {
      return '<option value="' + esc(o[0]) + '"' + (String(o[0]) === String(v) ? ' selected' : '') + '>' + esc(o[1]) + '</option>';
    }).join('') + '</select></p>';
  }
  /** Another picture of a thing, and the ones it had. @param {any} i */
  function redraw(i) {
    var olds = i.olds || [];
    return '<div class="trv-redraw" data-anew="' + esc(i.id) + '">' + (i.making ? '<p role="status">Painting takes about a minute.</p>' :
      (i.unpainted && i.again ? '<p role="status">No new picture came.</p>' : S.refused && S.refused.id === i.id ? '<p role="status">' + esc(S.refused.why) + '</p>' : '') + btn('', 'Redraw the picture', 'data-redraw="' + esc(i.id) + '"')) +
      (olds.length && !i.making ? '<div><b>Bring a picture back</b>' + olds.map(function (/** @type {any} */ o, /** @type {number} */ n) { return '<button type="button" data-old="' + o.id + '" data-whose="' + esc(i.id) + '" aria-label="Bring back picture ' + (n + 1) + ' of ' + esc(i.words) + '">' + pic(o.pic) + '</button>'; }).join('') + '</div>' : '') + '</div>';
  }
  /** One thing of the whole list, being changed. @param {any} g @param {any} open */
  function panel(g, open) {
    var each = open.each && !EACH.some(function (e) { return e[0] === String(open.each); }) ? EACH.concat([[String(open.each), 'As on your last trip']]) : EACH;
    return '<div class="trv-panel"><p><label for="travelWords">What</label><input id="travelWords" type="text" maxlength="120" value="' + esc(open.words) + '" data-words="' + open.id + '"></p>' + alsoField(open, 'Clarification', 'mainalso') + redraw(open) +
        (open.with ? '<p>Also in ' + esc(names_(open.with)) + '. What you change here changes there.</p>' : '') +
        pick(g.id, S.list.groups.map(function (/** @type {any} */ x) { return [x.id, x.name]; }), 'travelGroup', 'Group', 'data-move="' + open.id + '" data-from="' + g.id + '"') + '<small>This moves it. To have it in two groups, type it in the other one too.</small>' +
        pick(open.each || 0, each, 'travelEach', 'How many', 'data-each="' + open.id + '"') +
        '<p class="trv-check"><label><input type="checkbox" data-must="' + open.id + '"' + (open.b ? ' checked' : '') + '>Never without it</label></p>' +
        (open.unused ? '<p>' + btn('', 'Take it next time', 'data-use="' + open.id + '"') + '</p>' : '') +
        '<p class="trv-acts">' + btn('', 'Done', 'data-act="shut"') + btn('quiet', open.with ? 'Take it out of ' + esc(g.name) : 'Remove', 'data-remove="' + open.id + '" data-from="' + g.id + '"') + '</p></div>';
  }
  /** @param {any} g */
  function kept(g) {
    return '<section class="trv-group"><h3>' + esc(g.name) + '<button type="button" class="trv-round plain" data-group="' + g.id + '" aria-expanded="' + (S.group === g.id) + '" aria-label="Change the group ' + esc(g.name) + '">' + PEN + '</button></h3>' +
      (S.group === g.id ? '<div class="trv-panel"><p><label for="travelName">Name</label><input id="travelName" type="text" maxlength="60" value="' + esc(g.name) + '" data-name="' + g.id + '"></p>' +
        pick(g.when, [['always', 'On every trip'], ['switch', 'When the trip fits'], ['door', 'When you leave']], 'travelWhen', 'Comes up', 'data-when="' + g.id + '"') +
        '<p class="trv-acts">' + btn('', 'Done', 'data-act="shut"') + btn('quiet', 'Remove this group', 'data-drop="' + g.id + '"') + '</p></div>' : '') +
      '<ul class="trv-things">' + g.items.map(function (/** @type {any} */ i) {
        var open_ = S.edit === at_(g, i);
        return '<li><button type="button" class="trv-thing' + (open_ ? ' open' : '') + (i.unused ? ' away' : '') + '" aria-expanded="' + open_ + '" data-edit="' + at_(g, i) + '">' + shape(i) + '<span class="trv-name">' + esc(i.words) + also(i) + beside(i) + wet(i) +
          (i.unused ? '<small>stays home next time</small>' : '') + '</span></button></li>' + (open_ ? '<li class="trv-in">' + panel(g, i) + '</li>' : '');
      }).join('') + adder(g.id, g.name, 'keep') + '</ul>' + '</section>';
  }
  function list() {
    var l = S.list;
    var part = function (/** @type {string} */ when, /** @type {string} */ title) {
      var gs = l.groups.filter(function (/** @type {any} */ g) { return g.when === when; });
      return gs.length ? '<div class="trv-part"><h2>' + title + '</h2>' + gs.map(kept).join('') + '</div>' : '';
    };
    var g_ = l.goer;
    return poster('list', g_ ? g_.name : 'Master list', [g_ ? 'The list for every trip' : ''], { back: g_ && !S.from ? backTo('the master list', 'list') : backTo(!S.from ? 'your trips' : S.from === 'past' ? 'your past trips' : 'the trip', S.from) }) +
      (l.goers && l.goers.length ? '<ul class="trv-bags" aria-label="Who else there is a list for">' + l.goers.map(function (/** @type {any} */ p) { return '<li><button type="button" data-go="list/' + p.id + '">' + luggage(p) + '<b>' + esc(p.name) + '</b></button></li>'; }).join('') + '</ul>' : '') +
      part('always', 'Every new trip') + part('switch', 'When the trip fits') + part('door', 'When you leave') +
      '<form class="trv-line" data-newgroup="1"><input type="text" maxlength="60" autocomplete="off" enterkeyhint="done" placeholder="New group" aria-label="Name of a new group">' + btn('', 'Add group', 'data-act="newgroup"') + '</form>' +
      '<p class="trv-note"><label for="travelNote">Notes</label><textarea id="travelNote" rows="2" maxlength="4000">' + esc(l.note) + '</textarea></p>';
  }

  /* ---- the page ---- */

  function foot() {
    var t = S.trip, v = S.view;
    var bare = function (/** @type {string} */ x) { return '<div class="trv-foot">' + x + '</div>'; };
    if (S.error) return S.gone && HOST.guest ? '' : bare(btn('go wide', 'Try again', 'data-act="reload"'));
    if (v === 'new') {
      return bare(NEW.step === 'tell' ? '<button type="submit" form="travelTell" class="trv-btn go wide">Next</button>' : NEW.step === 'reading' ? '<p class="trv-count" role="status">Reading it</p>' + btn('paper', 'Fill it in myself', 'data-act="byhand"') :
        '<button type="submit" form="travelForm" class="trv-btn ' + (S.form && twin(S.form) ? 'paper' : 'go') + ' wide">' + 'Make the list' + '</button>');
    }
    if (/^list/.test(v)) return S.list ? bare('<p class="trv-count"><b>' + bagRows(S.list).length + '</b>things</p>') : '';
    if (!v || v === 'past') return S.trips ? bare(btn('go wide', 'New trip', 'data-go="new"')) : '';
    if (!t) return '';
    var left = bagLeft(t) + mine(t).left;
    if (/door$/.test(v)) return left ? bare('<p class="trv-count" role="status"></p>' + btn('paper', left + ' not packed', 'data-go="' + String(t.id) + '"')) : bare('<p class="trv-count" role="status"></p>');
    if (t.state === 'back') return '<div class="trv-foot">' + btn('go wide', 'Done', 'data-act="done"') + '</div>';
    if (t.state === 'done') return HOST.guest ? '' : bare(btn('go wide', 'Pack this again', 'data-go="new" data-as="' + t.id + '"'));
    return bare('<p class="trv-count" role="status"></p>' + (main(t).door.length && !t.see ? btn('paper', esc(main(t).door_name), 'data-go="' + main(t).id + '/door"') : ''));
  }
  /** How much is in, said and drawn. */
  function count() {
    var t = S.trip, f = $('travelFoot'), c = f && f.querySelector('.trv-count');
    if (!t || !c) return;
    var at_door = /door$/.test(S.view), every_ = of_all(t), m = main(t), rows = every_ ? party(t).common : at_door ? t.door : bagRows(t), tab_ = at_door ? null : document.querySelector('#travelBody .trv-bags [aria-selected="true"] small');
    var held = at_door ? { left: party(t).common.filter(function (/** @type {any} */ i) { return free(t, i); }).length, took: 0 } : every_ || t.goer ? { left: 0, took: 0 } : mine(t), left = rows.filter(function (/** @type {any} */ i) { return !i.in; }).length + held.left, took_ = rows.length + held.left + held.took - left;
    var p = party(m).people.find(function (/** @type {any} */ x) { return t.goer ? x.key === t.goer.key : x.you; });
    if (p && !every_ && !at_door && !t.see) { p.left = left; p.took = took_; }   // the row says it too, here and on the next tab
    if (tab_) tab_.textContent = every_ ? stands(t) : p ? still(p) : '';
    var for_ = t.goer ? '<br>for ' + esc(t.goer.name) : '';
    if (t.see || t.waits) { c.innerHTML = p && p.left ? '<b' + (p.left > 99 ? ' class="many"' : '') + '>' + p.left + '</b><span>left' + for_ + '</span>' : p ? '<span>' + still(p) + for_ + '</span>' : ''; return; }
    if (every_) { c.innerHTML = stands(t) === 'Empty' ? '' : stands(t).replace(/^(\d+) (.*)$/, '<b>$1</b><span>$2</span>').replace(/^All in$/, '<b>All in</b>'); c.classList.toggle('all', stands(t) === 'All in'); return; }
    c.innerHTML = !rows.length && !left ? 'Nothing to pack' : left ? '<b' + (left > 99 ? ' class="many"' : '') + '>' + left + '</b><span>to ' + (at_door ? 'go' : 'pack') + for_ + '</span>' : at_door ? '' : '<b>All in</b>';   // at the door the poster says it
    c.classList.toggle('all', rows.length > 0 && !left);
    var out = at_door ? null : f.querySelector('[data-go]'), turn = !t.goer && !every_ && (!left || t.away === 0 && t.state === 'ahead');
    if (out) { out.classList.toggle('go', turn); out.classList.toggle('paper', !turn); }
  }

  function page() {
    var v = S.view, t = S.trip;
    if (S.error) return poster('home', S.gone || 'Not just now', [esc(S.error)], { back: /see|with/.test(v) ? backTo('the trip', String(parseInt(v, 10))) : v ? home('your trips', '') : '' });
    if (v === 'new') return fresh();
    if (/^list/.test(v)) return S.list ? list() : '';
    if (!v || v === 'past') return S.trips ? journeys(S.trips) : '';
    if (!t) return '';
    return /with\/all$/.test(v) ? bag(t, 'all') : t.goer ? bag(t) : /door$/.test(v) ? door(t) : t.state === 'back' ? back(t) : t.state === 'done' ? done(t) : bag(t);
  }
  function draw() {
    var b = $('travelBody'), f = $('travelFoot');
    if (!b) return;
    // What had the keyboard gets it back, for the page is written anew.
    var a = /** @type {any} */ (document.activeElement), at = a && b.contains(a) ? key(a) : '', top = b.scrollTop, row = b.querySelector('.trv-switches.row'), slid = row ? row.scrollLeft : 0;
    b.innerHTML = '<div class="trv-page' + (S.trip && /^\d+(\/(with|see)\/.+)?$/.test(S.view) ? packing(S.trip) ? ' begun packing' : begun(main(S.trip)) ? ' begun' : '' : '') + '">' + page() + '</div>';
    b.setAttribute('aria-busy', String(!S.error && S.view !== 'new' && !(/^list/.test(S.view) ? S.list : parseInt(S.view, 10) ? S.trip : S.trips)));
    b.scrollTop = top;
    if (slid && (row = b.querySelector('.trv-switches.row'))) row.scrollLeft = slid;
    f.innerHTML = foot();
    b.classList.toggle('bare', !f.innerHTML);
    count();
    sized();
    tall();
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

  function hush() { $('travelToast').hidden = true; }

  /* ---- pressing ---- */

  /** A change of the whole list; why a picture was not painted stays said beside its button. @param {any} op @param {(l: any) => void} [then] */
  function listed_(op, then) {
    var at_ = /^list/.test(S.view) ? where() : '/list';
    // One after the other: what was just written is there before its picture is painted.
    S.refused = null;
    return (S.line = (S.line || Promise.resolve()).catch(function () { /* said already */ }).then(function () { return call(at_, op); })).then(function (l) { S.list = l; draw(); watch(); if (then) then(l); }).catch(function (e) { if (e.said && op.act === 'redraw' && S.edit.split('/')[1] === op.item) { S.refused = { id: op.item, why: e.message }; draw(); } else toast(e.said ? e.message : 'That was not saved: there is no connection to Rouh.'); });
  }
  /** A change of the trip that Rouh answers with the trip. @param {any} op @param {(t: any) => void} [then] */
  function asked(op, then) {
    var t = S.trip;
    return call(of(t), op).then(function (j) { took(j); if (then) then(j); }).catch(function (e) { toast(e.said ? e.message : 'That was not saved: there is no connection to Rouh.'); });
  }

  /** The name of a category that is open. @param {any} id */
  function name_(id) { var g = (/^list/.test(S.view) ? S.list : S.trip).groups.find(function (/** @type {any} */ y) { return y.id === id; }); return g ? g.name : 'that category'; }
  /** A tick is the same wherever the thing stands. @param {any} i */
  function ticks(i) { document.querySelectorAll('#travelBody [data-pack="' + CSS.escape(i.id) + '"]').forEach(function (y) { y.setAttribute('aria-pressed', String(!!i.in)); }); }

  /* ---- a thing there is already, while one is typed ---- */

  /** Everything there is to choose from: the master list as it is open, or what Rouh says of this trip. @returns {any[]} */
  function known() {
    if (!/^list/.test(S.view)) return S.known && S.known.of === of(S.trip) ? S.known.all : [];
    return once(S.list.groups.reduce(function (/** @type {any[]} */ a, /** @type {any} */ g) { return a.concat(g.items); }, [])).map(function (i) {
      return Object.assign({}, i, { groups: S.list.groups.filter(function (/** @type {any} */ g) { return g.items.some(function (/** @type {any} */ y) { return y.id === i.id; }); }) });
    });
  }
  /** Asks Rouh for them as the field of a trip is opened. */
  function learn_() {
    var t = S.trip;
    if (/^list/.test(S.view) || !t || t.offline) return;
    call(of(t), { act: 'known' }).then(function (j) { S.known = { of: of(t), all: j.known || [] }; var x = /** @type {any} */ (document.activeElement); if (x && x.closest && x.closest('[data-add], [data-keep]')) offer(x); }).catch(function () { /* then it is a new one */ });
  }
  /** What is like the letters so far, under the field: a press puts that very thing in this category too. @param {any} x the field */
  function offer(x) {
    var form_ = x.closest('form'), into = form_.dataset.add || form_.dataset.keep, li = form_.closest('li'), old = li.nextElementSibling, q = plain_(x.value);
    if (old && old.matches('.trv-known')) old.remove();
    if (!q) return;
    var like = known().map(function (i) { var w = plain_(i.words), all_ = w + ' ' + plain_(i.also); return { i: i, at: w.indexOf(q) === 0 ? 0 : (' ' + all_).indexOf(' ' + q) >= 0 ? 1 : q.length > 2 && all_.indexOf(q) >= 0 ? 2 : 9 }; })
      .filter(function (y) { return y.at < 9; }).sort(function (a, b) { return a.at - b.at; }).slice(0, 4);
    if (!like.length) return;
    li.insertAdjacentHTML('afterend', '<li class="trv-in trv-known"><div class="trv-panel"><p>Tap to have the same one in ' + esc(name_(into)) + ' too.</p>' + like.map(function (y) {
      var i = y.i, here = i.groups.some(function (/** @type {any} */ g) { return g.id === into; });
      return '<button type="button" data-known="' + esc(i.id) + '" data-into="' + esc(into) + '">' + pic(i.pic) + '<span class="trv-name">' + esc(i.words) + also(i) + '<small>' + (here ? 'Here already' : 'In ' + esc(names_(i.groups.map(function (/** @type {any} */ g) { return g.name; }), 3))) + '</small></span></button>';
    }).join('') + '</div></li>');
    // Over the keyboard, with the field still in sight.
    var list_ = li.nextElementSibling, v = window.visualViewport, end = Math.min(v ? v.height + v.offsetTop : window.innerHeight, $('travelFoot').getBoundingClientRect().top), b = $('travelBody'), low = list_.getBoundingClientRect().bottom + 8 - end, room = li.getBoundingClientRect().top - b.getBoundingClientRect().top - 60;
    if (low > 0) b.scrollTop += Math.max(0, Math.min(low, room));
  }
  /** Letters alike however they are written. @param {any} w */
  function plain_(w) { return String(w || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase().replace(/\s+/g, ' ').trim(); }
  /** The same thing in one more category. @param {any} id @param {any} into */
  function linked(id, into) {
    var i = known().find(function (y) { return y.id === id; }), n = name_(into);
    if (!i) return;
    var here = i.groups.some(function (/** @type {any} */ g) { return g.id === into; }), said = here ? i.words + ' is in ' + n + ' already.' : i.words + ' is in ' + n + ' too.';
    if (document.activeElement) /** @type {any} */ (document.activeElement).blur();
    if (/^list/.test(S.view)) { if (here) { draw(); toast(said); } else listed_({ act: 'link', item: id, group: into }, function () { toast(said, 'Undo', function () { listed_({ act: 'remove', item: id, from: into }); }); }); return; }
    asked({ act: 'link', item: id, group: into }, function (t) {
      draw();
      if (here || t.goer && !t.mine) { toast(said); return; }
      toast(i.words + ' is in ' + n + ' too, on this trip.', 'Keep for next trips', function () { asked({ act: 'keep', item: id, group: into }, function () { toast(i.words + ' is in ' + n + ' on ' + (t.goer ? 'the list for every trip' : 'your master list') + ' too.'); }); });
    });
  }

  /** The thing goes into the suitcase along the foot, and the suitcase takes it. @param {any} x its button */
  function drop(x) {
    var from = x.querySelector('.trv-pic'), foot_ = document.querySelector('#travelView .trv-foot');
    if (!from || !foot_ || !from.animate || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    var a = from.getBoundingClientRect(), z = foot_.getBoundingClientRect(), c = from.cloneNode(true), view = $('travelView').getBoundingClientRect();
    c.classList.add('falls');
    c.style.cssText += ';left:' + (a.left - view.left) + 'px;top:' + (a.top - view.top) + 'px;width:' + a.width + 'px';
    $('travelView').insertBefore(c, $('travelFoot'));
    var across = (z.left + z.width / 2 - a.left - a.width / 2) * 0.35, down = z.top + 26 - a.top;
    c.animate([{ transform: 'none' }, { transform: 'translate(' + across * 0.25 + 'px,-22px) scale(1.06) rotate(-4deg)', offset: 0.28, easing: 'cubic-bezier(.5,0,.9,.5)' }, { transform: 'translate(' + across + 'px,' + down + 'px) scale(.7) rotate(8deg)' }], { duration: 480, easing: 'ease-out' }).onfinish = function () {
      c.remove();
      foot_.animate([{ transform: 'none' }, { transform: 'translateY(4px)' }, { transform: 'none' }], { duration: 190, easing: 'ease-out' });
    };
  }

  /** What is not needed fades where it lies before the rest closes up, so a second tap never takes its neighbour. @param {any} x @param {() => void} then */
  function fades(x, then) {
    x.classList.add('goes');
    window.setTimeout(then, 320);
  }

  /** @param {any} e */
  function press(e) {
    var x = e.target.closest('button');
    if (!x) return;
    // A finger on a button does not take a field's keyboard away, so what was written in it is kept here, before the press.
    var held = /** @type {any} */ (document.activeElement);
    if (held && held.matches('.trv-panel input[type="text"]') && !held.closest('form')) held.blur();
    var d = x.dataset, t = S.trip, one;
    if (d.go !== undefined) {
      S.as = Number(d.as) || 0;
      go(d.go);
      return;
    }
    if (d.pack) {
      one = all(t).find(function (i) { return i.id === d.pack; });
      if (!one) return;
      push(t, { act: 'pack', item: one.id, on: !one.in });
      if (/door$/.test(S.view)) draw();   // the last one changes what the poster says
      else { ticks(one); if (one.in) drop(x); count(); }
    } else if (d.all) {
      one = party(t).common.find(function (/** @type {any} */ i) { return i.id === d.all; });
      push(t, { act: 'common_pack', item: one.id, on: !one.in });
      if (one.in) drop(x);
      draw();
    } else if (d.take) {
      one = party(t).common.find(function (/** @type {any} */ i) { return i.id === d.take; });
      push(t, { act: 'common_take', item: one.id, on: x.getAttribute('aria-pressed') !== 'true' });
      draw();
    } else if (d.nomore) {
      one = party(t).common.find(function (/** @type {any} */ i) { return i.id === d.nomore; });
      S.open = '';
      push(t, { act: 'common_out', item: one.id });
      draw();
      toast(one.words + ': off the list for everyone.', 'Undo', function () { asked({ act: 'common_back', item: one.id }); });
    } else if (d.more !== undefined) { S.open = S.open === d.more ? '' : d.more; draw(); var strip = document.querySelector('#travelBody .trv-strip'); if (strip) strip.scrollIntoView({ block: 'nearest' });
    } else if (d.sort !== undefined) { S.sort = S.sort === d.sort ? '' : d.sort; S.reset = null; draw();
    } else if (d.reset !== undefined) {
      asked({ act: 'reset', group: d.reset, look: true }, function (j) { S.reset = { group: d.reset, said: j.reset }; S.menu = false; draw(); var say = document.querySelector('#travelBody .trv-reset'); if (say) say.scrollIntoView({ block: 'nearest' }); });
    } else if (d.unlink) {
      one = all(t).find(function (i) { return i.id === d.unlink; });
      S.open = '';
      asked({ act: 'unlink', item: d.unlink, group: d.from }, function () { toast(one.words + ' is not in ' + name_(d.from) + ' now.', 'Undo', function () { asked({ act: 'link', item: d.unlink, group: d.from }); }); });
    } else if (d.known) linked(d.known, d.into);
    else if (d.spare) { S.spare[d.spare] = !S.spare[d.spare]; draw();
    } else if (d.everyone || d.alone) {
      var id_ = d.everyone || d.alone, to = d.everyone ? 'everyone' : 'alone', back_ = d.everyone ? 'alone' : 'everyone', it_ = all(t).concat(party(t).common).find(function (/** @type {any} */ i) { return i.id === id_; });
      S.open = '';
      asked({ act: to, item: id_ }, function () { toast(it_.words + (d.everyone ? ' is for everyone now. ' + seers(t) + ' that you bring it.' : ' is only on your list now.'), 'Undo', function () { asked({ act: back_, item: id_ }); }); });
    } else if (d.add !== undefined) {
      var p_ = FOUND[Number(d.add)];
      if (!p_) return;
      $('travelToast').hidden = true;   // what was said of the last one
      if (!asks(p_)) { along(p_); return; }
      S.pick = S.pick && S.pick.id === p_.id && S.pick.call === p_.call ? null : Object.assign({}, p_, { at: p_.emails[0] });
      refound();
      var ways = document.querySelector('#travelFound form');
      if (ways) ways.scrollIntoView({ block: 'nearest' });
    } else if (d.link) {
      navigator.clipboard.writeText(d.link).then(function () { toast('The link is copied. It opens for that address alone.'); }, function () { toast(d.link || ''); });
    } else if (d.unshare) {
      people({ act: 'unshare', token: d.unshare }, function (j) { go(String(main(S.trip).id)); toast(j.done.name + ' is off the trip.', 'Undo', function () { people({ act: 'putback', was: j.done.was }); }); });
    } else if (d.switch) {
      var s = t.switches.find(function (/** @type {any} */ y) { return y.id === d.switch; });
      push(t, { act: 'group', group: s.id, on: !s.on });
      draw();
    } else if (d.less || d.plus) {
      one = all(t).find(function (i) { return i.id === (d.less || d.plus); });
      var n = Math.min(99, Math.max(1, one.n + (d.plus ? 1 : -1)));
      if (n !== one.n) { push(t, { act: 'count', item: one.id, n: n }); document.querySelectorAll('[data-n="' + one.id + '"]').forEach(function (b) { b.textContent = String(n); }); }
    } else if (d.out) {
      var gone = all(t).filter(function (/** @type {any} */ i) { return i.id === d.out; })[0], was = gone && gone.in;
      var from_ = t.groups.find(function (/** @type {any} */ g) { return g.items.indexOf(gone) >= 0; });
      S.open = '';
      push(t, { act: 'out', item: d.out, on: true });
      count();
      document.querySelectorAll('#travelBody [data-out="' + CSS.escape(d.out) + '"]').forEach(function (y) { /** @type {any} */ (y.closest('li')).classList.add('goes'); });
      fades(x.closest('li'), draw);
      if (gone) toast(gone.words + unneeded_(from_), 'Undo', function () {   // back as it was: in the suitcase if it was in it
        var now_ = S.lists[of(t)] || t;
        push(now_, { act: 'out', item: d.out, on: false });
        if (was) push(now_, { act: 'pack', item: d.out, on: true });
        draw();
      });
    } else if (d.in && t.state !== 'done') {
      push(t, { act: 'out', item: d.in, on: false });
      draw();
    } else if (d.in || d.off) { asked({ act: 'out', item: d.in || d.off, on: false });
    } else if (d.for) { read(); S.form.switches.forEach(function (/** @type {any} */ y) { if (y.id === d.for) y.on = !y.on; }); draw(); }
    else if (d.notodo) { read(); S.form.todo.splice(Number(d.notodo), 1); draw(); }
    else if (d.nopic) { NEW.pics.splice(Number(d.nopic), 1); draw(); }
    else if (d.todo) {
      one = errands(t).find(function (/** @type {any} */ y) { return y.id === d.todo; });
      jot({ act: 'todo', item: one.id, on: !one.done });
      x.setAttribute('aria-pressed', String(!!one.done));
    } else if (d.untodo) {
      var list_ = errands(t), off = list_.find(function (/** @type {any} */ y) { return y.id === d.untodo; }), stood = list_.indexOf(off), all_ = jot({ act: 'todo_out', item: off.id });
      if (!errands(t).length) S.redo = false;
      draw();
      toast('Deleted: ' + off.words + '.', 'Undo', function () {   // the trip may have been read again since, or another tab opened
        jot({ act: 'todo_add', item: off.id, words: off.words, on: off.done, at: stood, all: all_ }, t);
        draw();
      });
    } else if (d.copy) {
      var src = Number(d.copy), named = t.like && t.like.id === src ? t.like : sources('').find(function (o) { return o.id === src; }) || { place: 'that trip' };
      asked({ act: 'copy', from: src }, function () {
        S.copy = false; S.folded = null; fold(); draw();
        toast('The list is copied from ' + which(named, t) + ': ' + many(bagLeft(S.trip), 'thing') + ', none packed yet.', 'Undo', function () { asked({ act: 'uncopy' }); });
      });
    } else if (d.like !== undefined) { read(); S.like = Number(d.like); var src_ = sources('').find(function (o) { return o.id === S.like; }); if (src_ && !S.form.place.trim()) S.form.place = src_.place; draw(); }
    else if (d.unfold) { if (S.folded[d.unfold]) delete S.folded[d.unfold]; else S.folded[d.unfold] = true; if (d.unfold === 'todo') { S.sheet = S.folded.todo ? 'shut' : 'open'; S.redo = false; } draw(); }
    else if (d.never) { S.unused[d.never] = !S.unused[d.never]; x.setAttribute('aria-pressed', String(S.unused[d.never])); }
    else if (d.unmiss) { S.missed.splice(Number(d.unmiss), 1); draw(); }
    else if (d.day) { read(); S.form.start = d.day; draw(); }
    else if (d.nights) { read(); S.form.nights = S.form.nights === null ? Math.max(0, Number(d.nights)) : Math.min(90, Math.max(0, S.form.nights + Number(d.nights))); draw(); }
    else if (d.edit) { S.edit = S.edit === d.edit ? '' : d.edit; S.group = ''; draw(); }
    else if (d.group) { S.group = S.group === d.group ? '' : d.group; S.edit = ''; draw(); }
    else if (d.redraw) listed_({ act: 'redraw', item: d.redraw });
    else if (d.old) listed_({ act: 'picture', item: d.whose, picture: Number(d.old) });
    else if (d.use) listed_({ act: 'item', item: d.use, unused: false });
    else if (d.remove || d.drop) {
      S.edit = S.group = '';
      listed_(d.remove ? { act: 'remove', item: d.remove, from: d.from } : { act: 'drop', group: d.drop }, function (l) {
        toast((l.gone.still && l.gone.still.length ? l.gone.words + ' is out of ' + l.gone.from + ' and stays in ' + names_(l.gone.still) : 'Off your master list: ' + l.gone.words) + '.', 'Undo', function () { listed_({ act: 'restore', gone: l.gone }); });
      });
    } else if (d.act) act(d.act);
  }
  /** @param {string} what */
  function act(what) {
    if (what === 'add') { S.menu = false; S.who = S.who === 'add' ? '' : 'add'; S.asked = ''; S.found = S.pick = null; draw(); if (S.who) { seek(); inSight(); var field = $('travelWho'); if (field && window.matchMedia('(pointer: fine)').matches) field.focus({ preventScroll: true }); } }
    else if (what === 'nobody') { S.who = ''; draw(); }
    else if (what === 'redo') { S.redo = !S.redo; draw(); }
    else if (what === 'packfor') along(S.pick);
    else if (what === 'stays') {
      var g_ = S.trip.goer, n_ = S.trip.main;
      people({ act: 'remove', goer: g_.id }, function (/** @type {any} */ j) {
        go(String(n_));
        toast(g_.name + ' stays at home.', 'Undo', function () { people({ act: 'add', contact: j.done.gone }); });
      });
    } else if (what === 'leave') {
      if (!S.leave) { S.leave = true; draw(); return; }
      call(of(main(S.trip)) + '/leave', { act: 'leave' }).then(function () {
        S.menu = S.leave = false; S.trips = null;
        if (HOST.guest) { S.trip = S.main = null; S.lists = {}; S.gone = 'Off this trip'; S.error = 'You left it. Nobody waits for your bag any more.'; draw(); } else { S.trip = null; go(''); toast('You left the trip.'); }
      }).catch(function (e) { toast(e.said ? e.message : 'That was not saved: there is no connection to Rouh.'); });
    }
    else if (what === 'more') { S.more = !S.more; draw(); }
    else if (what === 'all') { read(); S.all = true; draw(); }
    else if (what === 'older') older();
    else if (what === 'unlike') asked({ act: 'unlike' });
    else if (what === 'noreset') { S.reset = null; S.sort = ''; draw(); }
    else if (what === 'reset') {
      var only_ = S.reset.group;
      asked({ act: 'reset', group: only_ }, function () {
        S.reset = null; S.sort = ''; S.folded = null; fold(); draw();
        toast((only_ ? name_(only_) : 'This list') + ': as on ' + (S.trip.goer ? 'the list for every trip' : 'your master list') + ' now.', 'Undo', function () { asked({ act: 'uncopy' }); });
      });
    }
    else if (what === 'copy') { S.copy = !S.copy; S.menu = S.all = false; if (S.copy) trips(); draw(); $('travelBody').scrollTop = 0; }
    else if (what === 'menu') { S.menu = !S.menu; S.days = S.leave = false; S.form = null; draw(); }
    else if (what === 'days') { S.days = !S.days; S.form = null; draw(); }
    else if (what === 'shut') { S.edit = S.group = ''; draw(); }
    else if (what === 'reload') load();
    else if (what === 'retell') { read(); NEW.step = 'tell'; S.form = NEW.form = null; draw(); $('travelBody').scrollTop = 0; }
    else if (what === 'byhand') check(blank());
    else if (what === 'toast') { var run = S.toast; $('travelToast').hidden = true; if (run) run(); }
    else if (what === 'missed' || what === 'newgroup') { var f = document.querySelector('[data-' + what + ']'); if (f) sent(f); }
    else if (what === 'again') {
      S.menu = false;
      asked({ act: 'again' }, function (t) { toast('Everything is out of the suitcase.', 'Undo', function () { asked({ act: 'repack', items: t.was }); }); });
    } else if (what === 'dismiss') {
      var t = main(S.trip);
      call('/' + t.id, { act: 'dismiss' }).then(function () {
        S.menu = false; S.trip = null; S.trips = null;
        go('');
        toast(t.place + ' is off your trips.', 'Undo', function () { call('/' + t.id, { act: 'undismiss' }).then(function () { if (S.view) go(''); else load(); }).catch(function (e) { toast(e.message); }); });
      }).catch(function (e) { toast(e.said ? e.message : 'That was not saved: there is no connection to Rouh.'); });
    } else if (what === 'done') {
      var box = $('travelMissed');
      if (box && box.value.trim()) S.missed.push(box.value.trim());
      asked({ act: 'done', missed: S.missed, unused: Object.keys(S.unused).filter(function (k) { return S.unused[k]; }) }, function (t) { S.stuck = S.told = t.id; draw(); S.stuck = 0; $('travelBody').scrollTop = 0; S.polls = 0; if (t.learned && t.learned.sorting) setTimeout(load, 3000); });
    } else if (what === 'reopen') asked({ act: 'reopen' }, function (j) { begin(j); draw(); });
  }
  /** The question as it was last answered. @param {any} t */
  function begin(t) { S.missed = t.missed || []; S.unused = {}; (t.was || []).forEach(function (/** @type {string} */ i) { S.unused[i] = true; }); }

  /** What stands in the form, kept before the page is drawn again. */
  function read() {
    var f = document.querySelector('.trv-form');
    if (!f || !S.form) return;
    S.form.place = $('travelPlace').value.replace(/\s+/g, ' ');
    S.form.start = /** @type {any} */ (f).start.value || S.form.start;
    var lines = Array.from(f.querySelectorAll('.trv-errand')).map(function (/** @type {any} */ x) { return x.value.replace(/\s+/g, ' ').trim(); });
    if (lines.length) S.form.todo = lines.filter(function (w, n) { return w || n < lines.length - 1; });
  }
  /** @param {any} f */
  function sent(f) {
    var d = f.dataset, box = f.querySelector('input'), words = box ? box.value.trim() : '';
    document.querySelectorAll('#travelBody .trv-known').forEach(function (y) { y.remove(); });   // what was typed is its own thing
    if (d.trip !== undefined) {
      read();
      var f_ = S.form, wants = !f_.place.trim() ? ['Write where you are going.', 'travelPlace'] : !f_.start ? ['Choose the day you leave.', 'travelDay'] : f_.nights === null ? ['Say how many nights.', 'travelLong'] : null;
      if (wants) { toast(wants[0]); var at = $(wants[1]); at.scrollIntoView({ block: 'center' }); (at.matches('fieldset') ? at.querySelector('button') : at).focus({ preventScroll: true }); return; }
      if (S.busy) return;
      S.busy = true;
      /** @type {any} */
      var op = { act: d.trip ? 'days' : 'new', place: f_.place.trim(), start: f_.start, nights: f_.nights };
      if (!d.trip) {
        Object.assign(op, { like: S.like || undefined, todo: f_.todo.filter(Boolean) });
        if (f_.switches && !S.like) op.on = f_.switches.filter(function (/** @type {any} */ y) { return y.on; }).map(function (/** @type {any} */ y) { return y.id; });
        if (f_.facts && f_.facts.place === op.place) op.facts = f_.facts;   // of another place they say nothing
      }
      call(d.trip ? '/' + d.trip : '', op).then(function (t) {
        S.form = null; S.busy = S.menu = S.days = false; S.polls = 0;
        if (d.trip) { S.lists = {}; S.main = null; if (S.trip && S.trip.goer) load(); else { took(t); if (t.choosing) load(); } } else { NEW = { step: 'tell', text: '', pics: [], key: '', timer: 0 }; S.like = 0; go(String(t.id)); }
      }).catch(function (e) { S.busy = false; toast(e.said ? e.message : 'That was not saved: there is no connection to Rouh.'); });
      return;
    }
    if (d.tell) { tell(); return; }
    if (d.share) {
      var p = S.pick, at_ = f.email ? f.email.value : p.at, mail = !!f.notify && f.notify.checked;
      people({ act: 'share', email: at_, name: p.call, contact: p.id, notify: mail }, function (j) {
        S.who = S.asked = ''; S.pick = S.found = null;
        draw();
        inSight();   // the bag that is there now
        toast(j.done.said, j.done.link && !j.done.sent ? 'Copy the link' : '', function () { navigator.clipboard.writeText(j.done.link).then(function () { toast('The link is copied. It opens for ' + at_ + ' alone.'); }, function () { toast(j.done.link); }); });
      });
      return;
    }
    if (!words) { box.focus(); return; }
    if (d.todos) {
      jot({ act: 'todo_add', item: 't' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), words: words.replace(/\s+/g, ' ') });
      draw();
      var next = $('travelBody').querySelector('[data-todos] input');
      if (next) { next.value = ''; next.focus(); }
      return;
    }
    if (d.common !== undefined) {
      var home_ = d.common || (S.trip.groups.find(function (/** @type {any} */ g) { return g.items.some(function (/** @type {any} */ i) { return same_(i.words, words); }); }) || {}).name;   // where one's own list has the same
      push(S.trip, { act: 'common_add', group: home_ || undefined, item: 'c' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), words: words.replace(/\s+/g, ' ') });
      draw();
      var more_ = $('travelBody').querySelector('[data-common="' + CSS.escape(d.common) + '"] input');
      if (more_) { more_.value = ''; more_.focus(); }
      return;
    }
    if (d.missed) { S.missed.push(words); draw(); $('travelMissed').focus(); return; }
    box.value = '';
    if (d.newgroup) { listed_({ act: 'newgroup', name: words }); return; }
    if (d.keep) { listed_({ act: 'add', group: d.keep, words: words }); return; }
    asked({ act: 'add', group: d.add, words: words }, function (t) {
      watch();
      if (t.goer && !t.mine) { toast(t.goer.name + ' has it now: ' + words + '.'); return; }   // what is remembered is for whoever made the trip
      toast('Only for this trip: ' + words + '.', 'Keep for next trips', function () { asked({ act: 'keep', item: t.added }, function () { toast((t.goer ? 'On the list for every trip: ' : 'On your master list: ') + words + '.'); }); });
    });
  }
  /** @param {any} e */
  function changed(e) {
    var x = e.target, d = x.dataset;
    if (x.name === 'start') { read(); draw(); }
    else if (x.id === 'travelPhoto') { pictures(x.files); x.value = ''; }
    else if (d.open) { var see_ = x.checked; asked({ act: 'open', on: see_ }, function () { S.menu = false; draw(); toast(see_ ? 'The others can see your list and what you have to do. Only you can change them.' : 'Only you see your list now.'); }); }
    else if (d.retodo) { var said = x.value.replace(/\s+/g, ' ').trim(), line_ = errands(S.trip).find(function (/** @type {any} */ y) { return y.id === d.retodo; }); if (line_ && said && said !== line_.words) jot({ act: 'todo_edit', item: d.retodo, words: said }); else if (line_ && !said) x.value = line_.words; }
    else if (d.allow) { var yes = x.checked; people({ act: 'allow', token: d.allow, on: yes }); }
    else if (x.name === 'email') S.pick.at = x.value;
    else if (x.name === 'notify') { S.pick.quiet = !x.checked; refound(); var tick_ = /** @type {any} */ (document.querySelector('#travelFound [name="notify"]')); if (tick_) tick_.focus({ preventScroll: true }); }
    else if (d.words) { if (x.value.trim()) listed_({ act: 'item', item: d.words, words: x.value.trim() }); }
    else if (d.mainalso) listed_({ act: 'item', item: d.mainalso, also: x.value });
    else if (d.also || d.ouralso) noted(x);
    else if (d.move) { S.edit = x.value + '/' + d.move; listed_({ act: 'move', item: d.move, from: d.from, group: x.value }); }
    else if (d.each) listed_({ act: 'item', item: d.each, each: Number(x.value) });
    else if (d.must) listed_({ act: 'item', item: d.must, b: x.checked });
    else if (d.name) { if (x.value.trim()) listed_({ act: 'rename', group: d.name, name: x.value.trim() }); }
    else if (d.when) listed_({ act: 'when', group: d.when, when: x.value });
  }
  /** What is written under a thing of a trip, put there with nothing else moved: a finger may be on its way to the next. @param {any} x */
  function noted(x) {
    var id = x.dataset.also || x.dataset.ouralso, words = x.value.replace(/\s+/g, ' ').trim(), tiles = x.dataset.also ? document.querySelectorAll('#travelBody [data-pack="' + CSS.escape(id) + '"] .trv-name') : [x.closest('.trv-in').previousElementSibling.querySelector('.trv-name')];
    push(S.trip, { act: x.dataset.also ? 'also' : 'common_also', item: id, words: words });
    tiles.forEach(function (/** @type {any} */ name) {
      var old = name && name.querySelector('.trv-also');
      if (old) old.remove();
      if (name) name.firstChild.after(document.createRange().createContextualFragment(also({ also: words })));
    });
  }
  function note() {
    clearTimeout(S.noteTimer);
    S.noteTimer = 0;
    var x = $('travelNote');
    if (x && S.list && x.value !== S.list.note) { S.list.note = x.value; call('/list', { act: 'note', note: x.value }).catch(function () { S.list.note = ''; toast('The note was not saved: there is no connection to Rouh.'); }); }
  }

  /** @param {string} view '' the trips ahead, '<n>', '<n>/door', 'new', 'list' or 'past' */
  function shown(view) {
    var b = $('travelBody');
    if (!b) return;
    var fold_ = false;
    if (view === 'trips') view = '';   // its address until 2 January 2027
    if (!b.dataset.wired) {
      b.dataset.wired = '1';
      readQ();
      $('travelView').addEventListener('pointerdown', function () { S.touched = Date.now(); }, { passive: true });   // nothing is drawn again under a finger
      [b, $('travelFoot'), $('travelToast')].forEach(function (x) { if (x) x.addEventListener('click', press); });
      b.addEventListener('submit', function (/** @type {any} */ e) { e.preventDefault(); sent(e.target); });
      b.addEventListener('change', changed);
      b.addEventListener('keydown', function (/** @type {any} */ e) {
        if (e.target.id === 'travelWho' && e.key === 'Enter') {   // the keyboard goes, and the one person it found is pressed
          e.target.blur();
          window.setTimeout(function () { var found_ = document.querySelectorAll('#travelFound [data-add]:not([disabled])'); if (found_.length === 1 && found_[0].getAttribute('aria-expanded') !== 'true') /** @type {HTMLElement} */ (found_[0]).click(); }, 600);
          return;
        }
        if (e.target.id === 'travelAlso' && e.key === 'Enter') { e.preventDefault(); e.target.blur(); if (!/^list/.test(S.view)) { S.open = ''; draw(); } return; }
        if (e.target.matches('[data-retodo]') && e.key === 'Enter') { e.preventDefault(); e.target.blur(); return; }   // what was written is kept as the field is left
        if (e.target.matches('[role="tab"]') && /^Arrow(Left|Right)$/.test(e.key)) {
          var tabs_ = Array.from(e.target.closest('[role="tablist"]').querySelectorAll('[role="tab"]')), to_ = /** @type {any} */ (tabs_[(tabs_.indexOf(e.target) + (e.key === 'ArrowRight' ? 1 : tabs_.length - 1)) % tabs_.length]), id_ = to_.id;
          e.preventDefault(); to_.click(); if ($(id_)) $(id_).focus({ preventScroll: true });
          return;
        }
        if (e.target.matches('.trv-errand') && e.key === 'Enter') { e.preventDefault(); read(); draw(); var end = b.querySelectorAll('.trv-errand'); /** @type {any} */ (end[end.length - 1]).focus(); return; }
        if (e.target.id === 'travelPlace' && e.key === 'Enter' && e.target.rows) { e.preventDefault(); e.target.blur(); } });
      b.addEventListener('click', function (/** @type {any} */ e) { if (e.target.name === 'start' && e.target.showPicker) { try { e.target.showPicker(); } catch (x) { /* the browser opens it itself */ } } });
      b.addEventListener('mousedown', function (/** @type {any} */ e) { if (e.target.closest('.trv-known')) e.preventDefault(); });   // the field keeps its place, and the press lands where it was made
      b.addEventListener('focusin', function (/** @type {any} */ e) { if (e.target.matches('[data-add] input')) learn_(); });
      b.addEventListener('input', function (/** @type {any} */ e) { if (e.target.matches('[data-add] input, [data-keep] input')) offer(e.target); if (e.target.id === 'travelPlace' && e.target.rows) { read(); fit(); var as = b.querySelector('.trv-as'); if (as && S.form) as.outerHTML = as_(S.form); S.form.failed = ''; $('travelWants').innerHTML = said_(); } if (e.target.id === 'travelText') { NEW.text = e.target.value; hush(); } if (e.target.id === 'travelWho') { S.asked = e.target.value; seek(); } if (e.target.matches('.trv-errand')) tall(); if (e.target.id === 'travelNote') { clearTimeout(S.noteTimer); S.noteTimer = window.setTimeout(note, 800); } });
      b.addEventListener('paste', function (/** @type {any} */ e) { var files = e.clipboardData && e.clipboardData.files; if (e.target.id === 'travelText' && NEW.step === 'tell' && files && files.length) { e.preventDefault(); e.stopPropagation(); pictures(files); } });
      window.addEventListener('online', send);
      var shut = function () { S.menu = S.days = false; S.form = null; draw(); };
      $('travelView').addEventListener('click', function (/** @type {any} */ e) { if (S.menu && e.target.isConnected && !e.target.closest('.trv-menu, .dots')) { e.preventDefault(); e.stopPropagation(); shut(); } }, true);
      window.addEventListener('keydown', function (/** @type {any} */ e) { if (e.key === 'Escape' && S.menu && S.shown) { e.preventDefault(); e.stopPropagation(); shut(); var dots = b.querySelector('.dots'); if (dots) dots.focus(); } }, true);
      if (document.fonts) document.fonts.load('900 100px "Travel Poster"').then(fit, function () { /* the plain letters then */ });
      if (window.ResizeObserver) new ResizeObserver(sized).observe(b);
    }
    if (S.view !== view || !S.shown) {
      note();
      var tabs = /^(past)?$/, swap = S.shown && tabs.test(view) && tabs.test(S.view), from = S.shown && !tabs.test(S.view) && tabs.test(view) && S.at[view] || 0;
      if (S.shown && tabs.test(S.view)) S.at[S.view] = b.scrollTop;
      if (Date.now() - S.toastAt > 600) $('travelToast').hidden = true;
      // The tabs of one trip: its poster and its row stay where they are, and the list that was read before is there at once.
      var same = S.main && /^\d/.test(view) && parseInt(view, 10) === S.main.id, tab_ = same && S.shown && !/door$/.test(view) && !/door$/.test(S.view) && /^\d/.test(S.view);
      // The master list and a new trip are opened from a trip too, and lead back to that one.
      if (view === 'new') {
        if (NEW.again) { NEW.again = false; NEW.step = 'tell'; NEW.form = null; }   // that was another one
        S.like = S.as || (NEW.step === 'check' ? S.like : 0);
        // Packed as an earlier trip, there is nothing to read: only its days are asked.
        if (S.as && S.trip && S.trip.id === S.as) { NEW.again = true; NEW.step = 'check'; NEW.form = Object.assign(blank(), { place: S.trip.place, nights: S.trip.nights }); }
      }
      S.as = S.told = 0;
      S.copy = S.all = false;
      if (/^(list|new)/.test(view)) { if (!/^(list|new)/.test(S.view || '')) S.from = /^(\d+(\/(with|see)\/[a-z0-9]+)?|past)$/.test(S.view || '') ? S.view : ''; }
      if (S.view !== view) { S.list = null; S.who = S.asked = ''; S.found = S.pick = null; S.leave = false; }
      S.menu = S.days = S.redo = false; S.open = S.sort = ''; S.reset = null;
      if (!tab_) S.more = false;
      S.form = view === 'new' && NEW.step === 'check' ? NEW.form : null; S.folded = null; S.edit = S.group = ''; S.polls = 0;
      if (same) S.trip = S.lists[/\/(see|with\/\d)/.test(view) ? '/' + view : '/' + S.main.id] || null;
      else { S.trip = S.main = null; S.lists = {}; S.spare = {}; S.sheet = ''; S.missed = []; S.unused = {}; }
      if (same && !S.trip) S.trip = waits(view);   // its tab is open at once, and its list a moment later
      if (S.trip) fold_ = true;
      if (!swap && !tab_) b.scrollTop = 0;
    }
    S.shown = true;
    S.view = view;
    if (fold_) fold();
    send();
    load();
    if (from) b.scrollTop = from;   // back where it was
    var ticket = swap && b.querySelector('.trv-tabs');
    if (ticket && ticket.getBoundingClientRect().top < b.getBoundingClientRect().top) b.scrollTop += ticket.getBoundingClientRect().top - b.getBoundingClientRect().top - (parseFloat(getComputedStyle(b).scrollPaddingTop) || 0);   // clear of the phone's own clock
  }

  /** @type {any} */ (window).RouhTravel = { shown: shown, hidden: function () { note(); S.shown = false; $('travelToast').hidden = true; } };
})();
