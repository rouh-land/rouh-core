/* Birthdays and name days (`rouh/greetings.py`, `rouh/web/greetings.py`), at /birthdays: a ready message for each
   person who matters on their day, to copy and paste into WhatsApp or Viber by hand.

   The owner, 27 December 2026: "I will be copy pasting manually. Just store them somewhere so that I know where to
   find them." `/birthdays` is today, the next two weeks and the family's dates; `/birthdays/<n>` is one person's
   day (the notification opens it), with present ideas for a family birthday; `/birthdays/people` is who Rouh writes
   for and why. Nothing here sends anything. The morning brief draws today's messages with `messageLine`.

   Each day is a greeting card: rose paper and a cake, whose candles are the age, for a birthday; green paper and a
   bunch of flowers for a name day. The family are photos on a string. (28 December 2026: "make it prettier, fairly
   basic right now - bare bones".)

   Reads `GET /api/greetings...` when shown; writes `POST /api/greetings...`. Styles are in greetingspage.css. */
(function () {
  'use strict';

  var API = '/api/greetings';
  /** @type {any} */
  var S = { shown: false, view: '', list: null, item: null, people: null, found: null, q: '', error: '', busy: '',
    toast: null, toastTimer: 0, saveTimer: 0, before: null, said: '', findTimer: 0, seq: 0, unsaved: null, typing: '', word: '' };

  var TICK = '<svg class="gree-ico" viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>';
  var BACK = '<svg class="gree-ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M14.5 6 8.5 12l6 6"/></svg>';

  /** @param {any} s */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return /** @type {any} */ ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }
  function body() { return document.getElementById('greetingsBody'); }
  function host() { return /** @type {any} */ (window).RouhGreetingsHost || {}; }

  /** @param {string} path @param {any} [payload] @returns {Promise<any>} */
  function call(path, payload) {
    /** @type {any} */
    var opts = { method: payload ? 'POST' : 'GET', credentials: 'same-origin', headers: { Accept: 'application/json' } };
    if (payload) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(payload); opts.keepalive = true; }
    return fetch(API + path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.error || 'Rouh answered with an error (' + r.status + ').');
        return j;
      });
    });
  }

  function load() {
    var view = S.view, seq = ++S.seq;
    S.error = '';
    draw();
    call(view ? '/' + view : '').then(function (j) {
      if (seq !== S.seq) return;
      if (!view) S.list = j; else if (view === 'people') S.people = j; else S.item = j;
      draw();
      if (view && view !== 'people' && j.ideas && j.ideas.state === 'looking') setTimeout(again, 15000, seq);
    }).catch(function (e) {
      if (seq !== S.seq) return;
      S.error = e.message || 'Rouh could not be reached.';
      draw();
    });
  }
  /** @param {number} seq */
  function again(seq) { if (S.shown && seq === S.seq && !S.unsaved) load(); }

  /* ---- copying ---- */

  /** The browser's own copy where the clipboard is refused. @param {string} text */
  function copyOld(text) {
    var box = document.createElement('textarea');
    box.value = text;
    box.setAttribute('readonly', '');
    box.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
    document.body.appendChild(box);
    box.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    box.remove();
    return ok;
  }
  /** @param {string} text @param {(ok: boolean) => void} done */
  function copy(text, done) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(copyOld(text)); });
    } else done(copyOld(text));
  }
  /** @param {any} g @param {HTMLElement} btn @param {string} text */
  function copyIt(g, btn, text) {
    copy(text, function (ok) {
      if (!ok) { btn.textContent = 'Press and hold the words'; return; }
      g.copied = true;
      keepWords(g.id, text, true);
      btn.classList.remove('primary');
      btn.innerHTML = copyWords(true);
      tellBox('');
      call('/' + g.id, { act: 'copied' }).catch(function () { /* the message is copied all the same */ });
    });
  }
  /** The button before a press; one copied, now or on an earlier visit, is ticked. @param {boolean} copied */
  function copyWords(copied) { return copied ? TICK + 'Copied' : 'Copy'; }

  /* ---- drawing ---- */

  /** What a card says of the day: "Turns 41", or the feast. @param {any} g */
  function said(g) {
    return g.occasion === 'birthday' ? (g.age ? 'Turns ' + g.age : 'Birthday') : (g.feast || 'Name day');
  }
  /** @param {any} g */
  function past(g) { return (g.occasion === 'birthday' && g.age ? 'Turned\u00a0' + g.age : said(g)) + ', ' + g.when; }
  /** @param {string} s */
  function first(s) { return s.charAt(0).toUpperCase() + s.slice(1); }

  /** The same numbers for the same person every time, so their flowers do not change. @param {number} seed */
  function dice(seed) {
    var n = seed | 0;
    return function () {
      n = (n + 0x6D2B79F5) | 0;
      var t = Math.imul(n ^ (n >>> 15), 1 | n);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  /** One flower of a bunch. @param {number} x @param {number} y @param {number} size @param {number} petals @param {string} kind @param {number} turn */
  function flower(x, y, size, petals, kind, turn) {
    var h = '<g transform="translate(' + x + ' ' + y + ') rotate(' + turn + ')">';
    for (var i = 0; i < petals; i++) {
      h += '<ellipse class="' + kind + '" cx="0" cy="' + (-size * 0.62) + '" rx="' + (size * 0.34).toFixed(1) + '" ry="' + (size * 0.5).toFixed(1) +
        '" transform="rotate(' + (360 / petals * i).toFixed(1) + ')"/>';
    }
    return h + '<circle class="heart" r="' + (size * 0.27).toFixed(1) + '"/></g>';
  }
  /** A bunch of flowers, for a name day. @param {number} id */
  function bunch(id) {
    var r = dice(id + 7), spots = [[120, 48, 30], [70, 68, 26], [170, 66, 27], [96, 104, 25], [148, 106, 25], [44, 112, 20], [196, 110, 20]];
    var kinds = ['a', 'b', 'c'], from = Math.floor(r() * 3), step = 1 + Math.floor(r() * 2), h = '<g class="stem">', tops = '';
    spots.forEach(function (/** @type {number[]} */ s, /** @type {number} */ i) {
      var x = Math.round(s[0] + (r() - 0.5) * 22), y = Math.round(s[1] + (r() - 0.5) * 18);
      h += '<path d="M' + x + ' ' + y + 'Q' + (120 + (x - 120) * 0.35).toFixed(0) + ' 150 ' + (120 + (120 - x) * 0.16).toFixed(0) + ' 214"/>';
      tops += flower(x, y, Math.round(s[2] * (0.85 + r() * 0.3)), 5 + Math.floor(r() * 4), kinds[(from + i * step) % 3], Math.round(r() * 60));
    });
    return h + '</g><g class="leaf"><path d="M92 150C66 152 48 144 38 130c22-4 44 0 54 20z"/><path d="M150 152c24 2 42-6 52-20-22-4-42 0-52 20z"/></g>' + tops +
      '<path class="bow" d="M120 172c-10-14-30-14-30-2s20 12 30 2c10 10 30 10 30-2s-20-12-30 2zM118 172l-14 26M122 172l14 26"/>';
  }
  /** A cake whose candles are the age, for a birthday. @param {number} age */
  function cake(age) {
    var marks = age ? String(age).split('') : ['', '', ''], wide = age ? 42 : 30, from = 120 - wide * (marks.length - 1) / 2;
    var h = marks.map(function (m, i) {
      var x = from + wide * i, top = m ? 40 : 52;
      return '<path class="flame" d="M' + x + ' ' + (top - 30) + 'c8 9 9 14 9 18a9 9 0 0 1-18 0c0-4 1-9 9-18z"/><path class="wick" d="M' + x + ' ' + (top - 5) + 'v9"/>' +
        (m ? '<text class="num" x="' + x + '" y="96" text-anchor="middle">' + m + '</text>' : '<rect class="num" x="' + (x - 5) + '" y="' + top + '" width="10" height="50" rx="4"/>');
    }).join('');
    return h + '<rect class="tier" x="66" y="98" width="108" height="50" rx="10"/><path class="ice" d="M66 110a12 12 0 0 1 12-12h84a12 12 0 0 1 12 12v8c0 9-13 9-13 0 0-6-12-6-12 0v8c0 9-14 9-14 0v-6c0-7-13-7-13 0 0 8-14 8-14 0v-2c0-7-13-7-13 0v6c0 9-15 9-15 0 0-8-14-7-14-2z"/>' +
      '<rect class="tier low" x="40" y="146" width="160" height="56" rx="12"/><g class="dots"><circle cx="64" cy="174" r="5"/><circle cx="92" cy="174" r="5"/><circle cx="120" cy="174" r="5"/><circle cx="148" cy="174" r="5"/><circle cx="176" cy="174" r="5"/></g>' +
      '<path class="plate" d="M22 206h196"/>';
  }
  /** @param {any} g */
  function art(g) {
    // The cake says the age itself, so nothing beside it repeats it.
    return '<svg class="gree-art" viewBox="0 0 240 220" ' + (g.occasion === 'birthday' && g.age ? 'role="img" aria-label="Turns ' + g.age + '"' : 'aria-hidden="true"') + '>' + (g.occasion === 'birthday' ? cake(g.age) : bunch(g.id)) + '</svg>';
  }
  /** Somebody's photo, or their initial on card paper. @param {any} p @param {string} [size] */
  function face(p, size) {
    return '<span class="gree-face' + (size ? ' ' + size : '') + '" aria-hidden="true">' +
      (p.photo ? '<img src="' + esc(p.photo) + '" alt="" loading="lazy">' : esc((p.name || '?').trim().charAt(0).toUpperCase())) + '</span>';
  }

  /** One person's card in the list. @param {any} g @param {boolean} big @param {boolean} feast whether the day's heading already says the feast */
  function card(g, big, feast) {
    var bday = g.occasion === 'birthday', what = bday ? (g.age || big ? '' : 'Birthday') : (feast && !big) || (big && !g.feast) ? '' : said(g);
    return '<li class="gree-card ' + (g.occasion === 'birthday' ? 'rose' : 'leaf') + (big ? ' big' : '') + '">' + art(g) +
      '<div class="gree-who">' + (g.photo ? face(g) : '') + '<div><h3><button type="button" class="gree-name" data-go="' + g.id + '">' + esc(g.name) + (big ? (bday ? '’s birthday is today' : '’s name day is today') : '') + '</button></h3>' +
      (what ? '<p>' + esc(what) + '</p>' : '') + '</div></div>' +
      '<p class="gree-words">' + esc(g.text) + '</p><div class="gree-acts">' +
      '<button type="button" class="gree-btn' + (big && !g.copied ? ' primary' : '') + '" data-copy="' + g.id + '" aria-label="Copy the message for ' + esc(g.name) + '">' + copyWords(g.copied) + '</button>' +
      '<button type="button" class="gree-btn quiet" data-change="' + g.id + '" aria-label="Change the message for ' + esc(g.name) + '">Change words</button></div></li>';
  }
  /** The one feast every name day of a day shares, or "". @param {any[]} rows */
  function feastOf(rows) {
    var names = rows.filter(function (g) { return g.occasion !== 'birthday'; }).map(function (g) { return g.feast; });
    return names.length && names.every(function (n) { return n === names[0]; }) ? names[0] : '';
  }
  /** @param {any[]} rows @param {boolean} big */
  function cards(rows, big) {
    var feast = feastOf(rows);
    return '<ul class="gree-cards' + (big ? ' one' : rows.length > 4 ? ' many' : '') + '">' + rows.map(function (g) { return card(g, big, !!feast); }).join('') + '</ul>';
  }
  /** @param {any[]} rows */
  function byDay(rows) {
    /** @type {any[]} */
    var days = [];
    rows.forEach(function (g) {
      var last = days[days.length - 1];
      if (!last || last.day !== g.day) days.push(last = { day: g.day, when: g.when, rows: [] });
      last.rows.push(g);
    });
    return days;
  }
  /** @param {number} n @param {string} one */
  function many(n, one) { return n === 1 ? 'a ' + one : n + ' ' + one + 's'; }
  /** @param {any} d */
  function lede(d) {
    var t = d.today, b = t.filter(function (/** @type {any} */ g) { return g.occasion === 'birthday'; }).length, n = t.length - b;
    if (t.length) return first([b ? many(b, 'birthday') : '', n ? many(n, 'name day') : ''].filter(Boolean).join(' and ')) + ' today';
    if (d.soon.length) return 'Nobody to congratulate today';
    return d.family.length ? 'Nobody to congratulate in the next two weeks' : 'No birthdays or name days yet';
  }
  /** One of the family, a photo on the string. @param {any} f */
  function pegged(f) {
    var in_ = '<svg class="gree-cord" viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true"><path d="M0 4Q50 24 100 4"/></svg>' +
      '<span class="gree-print">' + face(f, 'print') + '</span><b>' + esc(f.name) + '</b>' +
      '<span>' + esc(f.when ? first(f.when.replace(/^[A-Z]\w+day, /, '')) : 'No birthday on the contact') + '</span>' + (f.when && f.age ? '<span>turns ' + f.age + '</span>' : '');
    return '<li>' + (f.ideas && f.id ? '<button type="button" class="gree-peg" data-go="' + f.id + '">' + in_ + '<em>Present ideas</em></button>' : '<div class="gree-peg">' + in_ + '</div>') + '</li>';
  }

  function drawList() {
    var d = S.list, one = d.today.length === 1, feast = feastOf(d.today);
    // One today says it all on its own card.
    var h = '<div class="gree-page"><section>' + (one ? '' : '<p class="gree-lede">' + esc(lede(d)) + '</p>') + (feast && !one ? '<p class="gree-small">' + esc(feast) + '</p>' : '');
    if (d.today.length) h += cards(d.today, one);
    if (!d.today.length && !d.soon.length && !d.family.length) {
      h = h.replace('<section>', '<section class="gree-none"><svg class="gree-art" viewBox="0 0 240 220" aria-hidden="true">' + bunch(3) + '</svg>');
      h += '<p class="gree-small">Rouh reads them from your contacts and your calendar. Connect them, and the people close to you appear here.</p>' +
        '<p><a class="gree-btn primary" href="/anatomy/connections">Open Connections</a></p>';
    }
    h += '</section>';
    byDay(d.soon).forEach(function (/** @type {any} */ day) {
      var more = feastOf(day.rows);
      h += '<section><h2>' + esc(first(day.when)) + (more ? ' <span>' + esc(more) + '</span>' : '') + '</h2>' + cards(day.rows, false) + '</section>';
    });
    if (d.family.length) {
      h += '<section><h2>Family birthdays</h2><ul class="gree-string">' + d.family.map(pegged).join('') + '</ul></section>';
    }
    if (d.earlier.length) {
      h += '<details class="gree-fold"' + (S.earlier ? ' open' : '') + '><summary>Earlier messages</summary><ul>' + d.earlier.map(function (/** @type {any} */ g, /** @type {number} */ n) {
        // The day and its feast once, not on every row that shares them.
        var what = past(g), same = n > 0 && past(d.earlier[n - 1]) === what;
        return '<li class="gree-past">' + (g.copied ? TICK.replace('aria-hidden="true"', 'role="img" aria-label="Copied"') : '<span></span>') +
          '<div><button type="button" class="gree-name" data-go="' + g.id + '">' + esc(g.name) + '</button>' + (same ? '' : ' <span>' + esc(what) + '</span>') + '<p>' + esc(g.text) + '</p></div></li>';
      }).join('') + '</ul></details>';
    }
    if (!d.today.length && !d.soon.length && !d.family.length && !d.earlier.length) return h + '</div>';
    return h + '<div class="gree-foot"><button type="button" class="gree-btn" data-go="people">Who Rouh writes for</button></div></div>';
  }

  /** @param {any} person @param {string} name */
  function seg(person, name) {
    return '<fieldset class="gree-seg"><legend>' + esc(name) + '</legend>' + [['family', 'Family'], ['close', 'Message'], ['brief', 'No message']]
      .map(function (o) {
        return '<label><input type="radio" name="as-' + esc(person.key) + '" value="' + o[0] + '" data-as="' + esc(person.key) + '"' +
          (person.as === o[0] ? ' checked' : '') + '><span>' + o[1] + '</span></label>';
      }).join('') + '</fieldset>';
  }

  var PRESENT = '<svg class="gree-gift" viewBox="0 0 120 90" aria-hidden="true"><rect class="tier" x="28" y="36" width="64" height="44" rx="5"/><rect class="tier low" x="22" y="26" width="76" height="16" rx="5"/>' +
    '<path class="bow" d="M60 26v54M60 26c-6-14-24-16-24-6s16 8 24 6c8 2 24 4 24-6s-18-8-24 6z"/></svg>';
  /** One present idea; the first is the best, and is drawn larger. @param {any} one */
  function idea(one) {
    return '<li class="gree-idea"><a href="' + esc(one.url) + '" target="_blank" rel="noopener noreferrer">' +
      '<span class="gree-pic">' + (one.picture ? '<img src="' + esc(one.picture) + '" alt="" loading="lazy">' : PRESENT) + '</span>' +
      '<span class="gree-about"><b>' + esc(one.title) + '</b><span class="gree-tags"><span class="gree-price">' + esc(one.price) + '</span>' +
      (one.guess ? '<span class="gree-guess">A guess</span>' : '') + '</span>' +
      '<span class="gree-reason">' + esc(one.why) + '</span><span class="gree-shop">' + esc(one.shop) + '</span></span></a></li>';
  }
  /** @param {any} g */
  function ideas(g) {
    var i = g.ideas;
    if (!i) return '';
    var h = '<section><h2>Present ideas</h2>';
    if (i.state === 'looking') return h + '<p class="gree-small" role="status">Rouh is looking. It takes about ten minutes, and you can leave this page.</p></section>';
    if (i.state !== 'ready') {
      return h + '<p class="gree-small">' + esc(i.note || 'None yet.') + '</p><p><button type="button" class="gree-btn" data-act="find">Look for ideas</button></p></section>';
    }
    return h + '<p class="gree-small">' + esc(i.known) + '</p><ul class="gree-ideas">' + i.items.map(idea).join('') + '</ul></section>';
  }

  function drawItem() {
    // Opened to change its words, there is nothing yet that was copied.
    var g = S.item, bday = g.occasion === 'birthday', done = g.copied && !S.typing;
    var when = g.when.replace(/ (?=[A-Z]\w+$)/, '\u00a0');
    var day = bday ? (g.age ? 'Turns ' + g.age + ' ' + (/^(today|tomorrow|yesterday)$/.test(g.when) ? '' : 'on ') + when : 'Birthday ' + when) : said(g) + ', ' + when;
    return '<div class="gree-page"><button type="button" class="gree-btn quiet gree-back" data-go="">' + BACK + 'All birthdays</button>' +
      '<section class="gree-card open ' + (bday ? 'rose' : 'leaf') + '">' + art(g) +
      '<div class="gree-who">' + (g.photo ? face(g, 'large') : '') + '<div><h2>' + esc(g.name) + '</h2><p>' + esc(day) + '</p></div></div>' +
      '<div class="gree-letter"><label for="greeText">Press a word to change it, or type over it all</label><textarea id="greeText" rows="2">' + esc(g.text) + '</textarea>' +
      '<div class="gree-acts"><button type="button" class="gree-btn main' + (done ? '' : ' primary') + '" data-copy="' + g.id + '">' + copyWords(done) + '</button>' +
      '<button type="button" class="gree-btn" data-act="other"' + (S.busy === 'other' ? ' disabled' : '') + '>' +
      (S.busy === 'other' ? 'Writing…' : 'Write another') + '</button>' +
      '<button type="button" class="gree-btn quiet" data-act="before"' + (S.before && S.before.id === g.id && !S.busy ? '' : ' hidden') + '>Undo</button></div>' +
      '<p id="greeSaid" role="status">' + esc(S.said) + '</p></div>' +
      (g.example ? '<p class="gree-early">This is an early example, so you can see how it works.</p>' : '') + '</section>' + ideas(g) +
      (g.person ? '<section class="gree-why"><h2>What Rouh does on their day</h2><p class="gree-small">' + esc(g.person.why) + '</p>' + seg(g.person, 'What Rouh does for ' + g.name) + '</section>' : '') + '</div>';
  }

  /** @param {any} p */
  function personRow(p) {
    return '<li class="gree-person">' + face(p) + '<div><b>' + esc(p.name) + '</b><p class="gree-small">' + esc(p.why) + '</p></div>' + seg(p, 'What Rouh does for ' + p.name) + '</li>';
  }
  var GROUPS = [['family', 'Family', 'A message on the day, and present ideas three days before a birthday.'],
    ['close', 'Message', 'A message on their birthday and name day.'], ['brief', 'No message', 'Only named in the morning brief.']];
  function drawPeople() {
    var all = S.people.people, h = '<div class="gree-page"><button type="button" class="gree-btn quiet gree-back" data-go="">' + BACK + 'All birthdays</button>' +
      '<p class="gree-lede">Rouh writes for ' + all.filter(function (/** @type {any} */ p) { return p.as !== 'brief'; }).length + ' people</p>' +
      '<div class="gree-find"><label for="greeFind">Find somebody in your contacts</label>' +
      '<input id="greeFind" type="search" autocomplete="off" value="' + esc(S.q) + '"></div>';
    if (S.found) return h + (S.found.length ? '<ul class="gree-people">' + S.found.map(personRow).join('') + '</ul>' : '<p class="gree-small">No contact has that name.</p>') + '</div>';
    GROUPS.forEach(function (o) {
      // Where they were when the page was read: nobody jumps away from under the finger that picked.
      var rows = all.filter(function (/** @type {any} */ p) { return (p.was || p.as) === o[0]; });
      if (rows.length) h += '<section><h2>' + o[1] + '</h2><p class="gree-small">' + o[2] + '</p><ul class="gree-people">' + rows.map(personRow).join('') + '</ul></section>';
    });
    return h + '</div>';
  }

  function draw() {
    var b = body();
    if (!b) return;
    var had = S.view === '' ? S.list : S.view === 'people' ? S.people : S.item && String(S.item.id) === S.view && S.item;
    var active = /** @type {any} */ (document.activeElement), focus = active && active.id;
    var focused = active && active.dataset && active.dataset.as ? active : null;
    if (!had) {
      b.innerHTML = S.error ? '<div class="gree-page"><div class="gree-empty" role="alert"><p class="gree-lede">' + esc(S.error) +
        '</p><button type="button" class="gree-btn" data-act="reload">Try again</button></div></div>' : '<div class="gree-page" aria-busy="true"></div>';
      return;
    }
    b.innerHTML = (S.view === '' ? drawList() : S.view === 'people' ? drawPeople() : drawItem()) + (S.toast ? '<div class="gree-toast" role="status"><span>' +
      esc(S.toast) + '</span></div>' : '');
    var on = focused && b.querySelector('[data-as="' + focused.dataset.as + '"][value="' + focused.value + '"]');
    if (on) /** @type {HTMLElement} */ (on).focus({ preventScroll: true });
    // Change words was pressed on a card: what is lit is what typing replaces, and here that is all of it.
    if (S.typing && S.typing === S.view) {
      S.typing = '';
      var t = /** @type {HTMLTextAreaElement|null} */ (document.getElementById('greeText'));
      if (t) { t.focus(); t.setSelectionRange(0, t.value.length); }
    }
    if (focus === 'greeFind') {
      var f = /** @type {HTMLInputElement|null} */ (document.getElementById('greeFind'));
      if (f) { f.focus(); f.setSelectionRange(f.value.length, f.value.length); }
    }
  }
  /** What went wrong, for a moment. @param {string} text */
  function toast(text) {
    clearTimeout(S.toastTimer);
    S.toast = text;
    S.toastTimer = setTimeout(function () { S.toast = null; if (!S.unsaved) draw(); }, 7000);
    draw();
  }

  /* ---- doing ---- */

  /** @param {string} id */
  function find(id) {
    if (S.item && String(S.item.id) === id && S.view === id) return S.item;
    var d = S.list || { today: [], soon: [] };
    return d.today.concat(d.soon, d.earlier || []).filter(function (/** @type {any} */ g) { return String(g.id) === id; })[0];
  }
  /** The same words on the list, which is drawn at once when the person goes back.
      @param {number} id @param {string} text @param {boolean} copied */
  function keepWords(id, text, copied) {
    if (!S.list) return;
    S.list.today.concat(S.list.soon, S.list.earlier || []).forEach(function (/** @type {any} */ g) {
      if (g.id === id) { g.text = text; g.copied = copied; }
    });
  }
  function save() {
    clearTimeout(S.saveTimer);
    var u = S.unsaved;
    if (!u) return Promise.resolve();
    S.unsaved = null;
    keepWords(u.id, u.text, false);
    return call('/' + u.id, { act: 'edit', text: u.text }).then(function () { tellBox(u.back ? '' : 'Saved.'); }).catch(function (e) { S.unsaved = S.unsaved || u; toast(e.message); });
  }
  /** What came of the words, under their buttons. @param {string} text */
  function tellBox(text) {
    S.said = text;
    var p = document.getElementById('greeSaid');
    if (p) p.textContent = text;
  }
  /** Words that were there, for Undo, one on top of another. @param {number} id @param {string} text @param {boolean} typed */
  function kept(id, text, typed) {
    S.before = { id: id, text: text, typed: typed, under: S.before && S.before.id === id ? S.before : null };
  }
  function other() {
    var g = S.item, was = g.text;
    S.busy = 'other';
    S.said = '';
    save().then(function () { draw(); return call('/' + g.id, { act: 'other' }); }).then(function (j) {
      S.busy = '';
      kept(j.id, was, false);
      S.item = j;
      S.said = '';
      keepWords(j.id, j.text, false);
      draw();
    }).catch(function (e) { S.busy = ''; S.said = e.message; draw(); });
  }
  /** @param {string} key @param {string} as */
  function setAs(key, as) {
    /** @type {any[]} */
    var all = [];
    if (S.item && S.item.person) all.push(S.item.person);
    all = all.concat(S.found || [], (S.people && S.people.people) || []);
    var mine = all.filter(function (p) { return p.key === key; });
    if (!mine.length) return;
    var was = mine[0].as;
    mine.forEach(function (p) { p.as = as; });
    // Somebody found by name joins the list at once, under what was just picked, so the count is right.
    mine.forEach(function (p) { p.was = p.was || was; });
    if (S.people && !S.people.people.some(function (/** @type {any} */ p) { return p.key === key; })) { mine[0].was = as; S.people.people.push(mine[0]); }
    draw();
    call('/person', { key: key, as: as }).catch(function (e) { mine.forEach(function (p) { p.as = was; }); toast(e.message); });
  }
  /** @param {string} view */
  function go(view) { save().then(function () { if (host().go) host().go(view); else shown(view); }); }

  /** @param {any} e */
  function press(e) {
    var t = e.target.closest('button');
    if (!t) return;
    var d = t.dataset;
    if (d.change) { S.typing = d.change; go(d.change); }
    else if (d.go !== undefined) go(d.go);
    else if (d.copy) {
      var g = find(d.copy), box = /** @type {HTMLTextAreaElement|null} */ (document.getElementById('greeText'));
      if (g) { var said = box ? box.value : g.text; save().then(function () { copyIt(g, t, said); }); }
    } else if (d.act === 'other') other();
    else if (d.act === 'before') {
      S.item.text = S.before.text;
      S.item.copied = false;
      S.unsaved = { id: S.item.id, text: S.before.text, back: true };
      S.before = S.before.under;
      draw();
      save();
    } else if (d.act === 'reload') load();
    else if (d.act === 'find') {
      t.disabled = true;
      call('/' + S.item.id, { act: 'find' }).then(function (j) { S.item = j; draw(); setTimeout(again, 15000, S.seq); }).catch(function (x) { toast(x.message); });
    }
  }
  /** @param {any} e */
  function typed(e) {
    if (e.target.id === 'greeText') {
      // What was there before the first change, one press away.
      if (!S.before || S.before.id !== S.item.id || !S.before.typed) kept(S.item.id, S.item.text, true);
      var back = document.querySelector('[data-act="before"]');
      if (back) back.removeAttribute('hidden');
      tellBox('');
      S.item.text = e.target.value;
      S.item.copied = false;
      var c = document.querySelector('.gree-acts .main');
      if (c) { c.innerHTML = copyWords(false); c.classList.add('primary'); }
      S.unsaved = { id: S.item.id, text: e.target.value };
      clearTimeout(S.saveTimer);
      S.saveTimer = setTimeout(save, 700);
      grow();
    } else if (e.target.id === 'greeFind') {
      S.q = e.target.value;
      clearTimeout(S.findTimer);
      if (!S.q.trim()) { S.found = null; draw(); return; }
      S.findTimer = setTimeout(function () {
        var q = S.q;
        call('/find?q=' + encodeURIComponent(q)).then(function (j) { if (q === S.q) { S.found = j.people; draw(); } }).catch(function (x) { toast(x.message); });
      }, 200);
    }
  }
  /** A press in the message lights the word under it, so typing changes that word and nothing else. The same word
   *  pressed again, or the end of the message, only puts the cursor there. @param {any} e */
  function pickWord(e) {
    var t = e.target;
    if (t.id !== 'greeText' || t.selectionStart !== t.selectionEnd) return;
    var at = t.selectionStart, from = at, to = at, letter = /[\p{L}\p{M}\p{N}'’-]/u;
    while (from > 0 && letter.test(t.value[from - 1])) from--;
    while (to < t.value.length && letter.test(t.value[to])) to++;
    var word = from + '-' + to + t.value;
    if (from === to || at === t.value.length || word === S.word) { S.word = ''; return; }
    S.word = word;
    t.setSelectionRange(from, to);
  }
  /** Where the box does not grow by itself. */
  function grow() {
    var t = document.getElementById('greeText');
    if (t && !(window.CSS && CSS.supports('field-sizing', 'content'))) { t.style.height = 'auto'; t.style.height = t.scrollHeight + 2 + 'px'; }
  }

  /** @param {string} view '' the list, a number, or 'people' */
  function shown(view) {
    var b = body();
    if (!b) return;
    if (!b.dataset.wired) {
      b.dataset.wired = '1';
      b.addEventListener('click', press);
      b.addEventListener('click', pickWord);
      // A finger on words already lit moves no cursor: they go dark as it lands, so the press finds its word.
      b.addEventListener('pointerdown', function (e) {
        var t = /** @type {HTMLTextAreaElement} */ (e.target);
        if (t.id === 'greeText' && t === document.activeElement) t.setSelectionRange(t.selectionStart, t.selectionStart);
      });
      b.addEventListener('input', typed);
      b.addEventListener('change', function (e) {
        var t = /** @type {HTMLInputElement} */ (e.target);
        if (t.dataset.as) setAs(t.dataset.as, t.value);
      });
      b.addEventListener('toggle', function (e) { S.earlier = /** @type {HTMLDetailsElement} */ (e.target).open; }, true);
    }
    if (S.view !== view || !S.shown) { S.q = ''; S.found = null; S.toast = null; S.said = ''; S.before = null; b.scrollTop = 0; }
    S.shown = true;
    S.view = view;
    load();
  }

  /** The ready message under somebody's name in the morning brief: the words, Copy, and the way to change them.
      @param {any} g @returns {HTMLElement} */
  function messageLine(g) {
    var box = document.createElement('div');
    box.className = 'gree-line';
    var p = document.createElement('p');
    p.textContent = g.text;
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'gree-btn';
    b.setAttribute('aria-label', 'Copy the message for ' + g.name);
    b.innerHTML = copyWords(g.copied);
    b.addEventListener('click', function () { copyIt(g, b, g.text); });
    box.appendChild(p);
    box.appendChild(b);
    return box;
  }

  /** @type {any} */ (window).RouhGreetings = { shown: shown, hidden: function () { save(); S.shown = false; }, messageLine: messageLine,
    drawn: grow };
})();
