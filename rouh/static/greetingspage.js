/* Birthdays and name days (`rouh/greetings.py`, `rouh/web/greetings.py`), at /birthdays: a ready message for each
   person who matters on their day, to copy and paste into WhatsApp or Viber by hand.

   The owner, 27 December 2026: "I will be copy pasting manually. Just store them somewhere so that I know where to
   find them." `/birthdays` is today, the next two weeks and the family's dates; `/birthdays/<n>` is one person's
   day (the notification opens it), with present ideas for a family birthday; `/birthdays/people` is who Rouh writes
   for and why. Nothing here sends anything. The morning brief draws today's messages with `messageLine`.

   Reads `GET /api/greetings...` when shown; writes `POST /api/greetings...`. Styles are in greetingspage.css. */
(function () {
  'use strict';

  var API = '/api/greetings';
  /** @type {any} */
  var S = { shown: false, view: '', list: null, item: null, people: null, found: null, q: '', error: '', busy: '',
    toast: null, toastTimer: 0, saveTimer: 0, before: null, said: '', findTimer: 0, seq: 0, unsaved: null };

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
      btn.textContent = 'Copied';
      call('/' + g.id, { act: 'copied' }).catch(function () { /* the message is copied all the same */ });
    });
  }
  /** The button before a press; one copied on an earlier visit says so. @param {boolean} copied */
  function copyWords(copied) { return copied ? 'Copy again' : 'Copy'; }

  /* ---- drawing ---- */

  /** @param {any} g @param {boolean} [day] */
  function said(g, day) {
    var what = g.occasion === 'birthday' ? (g.age ? 'turns\u00a0' + g.age : 'birthday') : (g.feast || 'name day');
    return what + (day ? ', ' + g.when : '');
  }
  /** @param {string} s */
  function first(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  /** @param {any} g @param {boolean} primary @param {any} [above] the row above: a feast is said once for a day */
  function row(g, primary, above) {
    var what = above && above.day === g.day && above.feast === g.feast && g.occasion !== 'birthday' ? '' : said(g);
    return '<li class="gree-row"><div class="gree-who"><button type="button" class="gree-name" data-go="' + g.id + '">' + esc(g.name) +
      '</button> ' + esc(what) + '</div><p class="gree-words">' + esc(g.text) + '</p>' +
      '<button type="button" class="gree-btn' + (primary && !g.copied ? ' primary' : '') + '" data-copy="' + g.id + '" aria-label="Copy the message for ' +
      esc(g.name) + '">' + copyWords(g.copied) + '</button></li>';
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
  /** @param {any} d */
  function lede(d) {
    var n = d.today.length;
    if (n) return n === 1 ? 'One message for today.' : n + ' messages for today.';
    if (d.soon.length) return 'Nobody today.';
    return d.family.length ? 'Nobody in the next two weeks.' : 'No birthdays or name days yet.';
  }
  /** @param {any} f */
  function familyRow(f) {
    var ideas = f.ideas && f.id ? '<button type="button" class="gree-btn" data-go="' + f.id + '">Present ideas</button>' : '';
    return '<li class="gree-row plain"><div class="gree-who"><b class="gree-fname">' + esc(f.name) + '</b> ' +
      esc(f.when ? (f.age ? 'turns\u00a0' + f.age + ', ' : '') + f.when : 'no birthday on the contact yet') + '</div>' + ideas + '</li>';
  }

  function drawList() {
    var d = S.list, h = '<div class="gree-page"><p class="gree-lede">' + esc(lede(d)) + '</p>';
    if (d.today.length) h += '<ul class="gree-list">' + d.today.map(function (/** @type {any} */ g, /** @type {number} */ n) { return row(g, d.today.length === 1, d.today[n - 1]); }).join('') + '</ul>';
    if (!d.today.length && !d.soon.length && !d.family.length) {
      h += '<p class="gree-small">Rouh reads them from your contacts and your calendar. Connect them in Anatomy, Connections, ' +
        'and the people close to you appear here.</p>';
    }
    byDay(d.soon).forEach(function (/** @type {any} */ day) {
      h += '<section><h2>' + esc(first(day.when)) + '</h2><ul class="gree-list">' + day.rows.map(function (/** @type {any} */ g, /** @type {number} */ n) { return row(g, false, day.rows[n - 1]); }).join('') + '</ul></section>';
    });
    if (d.family.length) {
      h += '<section><h2>Family birthdays</h2><ul class="gree-list">' + d.family.map(familyRow).join('') + '</ul></section>';
    }
    if (d.earlier.length) {
      h += '<details class="gree-fold"' + (S.earlier ? ' open' : '') + '><summary>Earlier</summary>' + d.earlier.map(function (/** @type {any} */ g) {
        return '<div class="gree-past">' + (g.copied ? TICK.replace('aria-hidden="true"', 'role="img" aria-label="Copied"') : '<span></span>') +
          '<span><b>' + esc(g.name) + '</b> ' + esc(said(g, true)) + '<br>' + esc(g.text) + '</span></div>';
      }).join('') + '</details>';
    }
    if (!d.today.length && !d.soon.length && !d.family.length && !d.earlier.length) return h + '</div>';
    h += '<div class="gree-foot"><button type="button" class="gree-btn quiet on" data-go="people">Who Rouh writes for</button></div></div>';
    return h;
  }

  /** @param {any} person @param {string} name */
  function seg(person, name) {
    return '<fieldset class="gree-seg"><legend>' + esc(name) + '</legend>' + [['family', 'Family'], ['close', 'Message'], ['brief', 'No message']]
      .map(function (o) {
        return '<label><input type="radio" name="as-' + esc(person.key) + '" value="' + o[0] + '" data-as="' + esc(person.key) + '"' +
          (person.as === o[0] ? ' checked' : '') + '><span>' + o[1] + '</span></label>';
      }).join('') + '</fieldset>';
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
    return h + '<p class="gree-small">' + esc(i.known) + '</p><ul class="gree-ideas">' + i.items.map(function (/** @type {any} */ one) {
      return '<li class="gree-idea">' + (one.picture ? '<img src="' + esc(one.picture) + '" alt="" loading="lazy">' : '') + '<div><h3>' + esc(one.title) + '</h3>' +
        '<p class="price">' + esc(one.price || 'Price not shown') + '</p><p>' + esc(one.why) + '</p>' +
        '<a href="' + esc(one.url) + '" target="_blank" rel="noopener noreferrer">' + esc(one.shop) + '</a></div></li>';
    }).join('') + '</ul></section>';
  }

  function drawItem() {
    var g = S.item;
    return '<div class="gree-page"><button type="button" class="gree-btn quiet gree-back" data-go="">' + BACK + 'All birthdays</button>' +
      '<div class="gree-head"><h2>' + esc(g.name) + '</h2><p class="gree-small">' + esc(first(said(g, true))) +
      (g.example ? '. An early example, so you can see how it works.' : '') + '</p></div>' +
      '<div class="gree-letter"><textarea id="greeText" rows="2" aria-label="The message, yours to change">' + esc(g.text) + '</textarea>' +
      '<div class="gree-acts"><button type="button" class="gree-btn main' + (g.copied ? '' : ' primary') + '" data-copy="' + g.id + '">' + copyWords(g.copied) + '</button>' +
      '<button type="button" class="gree-btn" data-act="other"' + (S.busy === 'other' ? ' disabled' : '') + '>' +
      (S.busy === 'other' ? 'Writing…' : 'Write another') + '</button>' +
      '<button type="button" class="gree-btn quiet" data-act="before"' + (S.before && S.before.id === g.id && !S.busy ? '' : ' hidden') + '>Undo</button></div>' +
      '<p id="greeSaid" class="gree-small" role="status">' + esc(S.said) + '</p></div>' + ideas(g) +
      (g.person ? '<div class="gree-why"><h2>What Rouh does on their day</h2><p class="gree-small">' + esc(g.person.why) + '</p>' + seg(g.person, 'What Rouh does for ' + g.name) +
        (g.person.as === 'family' ? '<p class="gree-small">Three days before a birthday Rouh tells you, with present ideas.</p>' : '') + '</div>' : '') + '</div>';
  }

  /** @param {any} p */
  function personRow(p) {
    return '<li class="gree-person"><div><b>' + esc(p.name) + '</b><p class="gree-small">' + esc(p.why) + '</p></div>' + seg(p, 'What Rouh does for ' + p.name) + '</li>';
  }
  function drawPeople() {
    var rows = S.found || S.people.people;
    return '<div class="gree-page"><button type="button" class="gree-btn quiet gree-back" data-go="">' + BACK + 'All birthdays</button>' +
      '<div><p class="gree-lede">Rouh writes for ' + S.people.people.filter(function (/** @type {any} */ p) { return p.as !== 'brief'; }).length + ' people.</p></div>' +
      '<div class="gree-find"><label for="greeFind">Find somebody in your contacts</label>' +
      '<input id="greeFind" type="search" autocomplete="off" value="' + esc(S.q) + '"></div>' +
      (rows.length ? '<ul class="gree-list">' + rows.map(personRow).join('') + '</ul>' : '<p class="gree-small">No contact has that name.</p>') + '</div>';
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
    return d.today.concat(d.soon).filter(function (/** @type {any} */ g) { return String(g.id) === id; })[0];
  }
  /** The same words on the list, which is drawn at once when the person goes back.
      @param {number} id @param {string} text @param {boolean} copied */
  function keepWords(id, text, copied) {
    if (!S.list) return;
    S.list.today.concat(S.list.soon).forEach(function (/** @type {any} */ g) {
      if (g.id === id) { g.text = text; g.copied = copied; }
    });
  }
  function save() {
    clearTimeout(S.saveTimer);
    var u = S.unsaved;
    if (!u) return Promise.resolve();
    S.unsaved = null;
    keepWords(u.id, u.text, false);
    return call('/' + u.id, { act: 'edit', text: u.text }).then(function () { tellBox(u.back ? 'The words from before are back.' : 'Saved.'); }).catch(function (e) { S.unsaved = S.unsaved || u; toast(e.message); });
  }
  /** What came of the words, under their buttons. @param {string} text */
  function tellBox(text) {
    S.said = text;
    var p = document.getElementById('greeSaid');
    if (p) p.textContent = text;
  }
  function other() {
    var g = S.item, was = g.text;
    S.busy = 'other';
    S.said = '';
    save().then(function () { draw(); return call('/' + g.id, { act: 'other' }); }).then(function (j) {
      S.busy = '';
      S.before = { id: j.id, text: was };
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
    // Somebody found by name joins the list at once, so the count is right.
    if (S.people && !S.people.people.some(function (/** @type {any} */ p) { return p.key === key; })) S.people.people.push(mine[0]);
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
    if (d.go !== undefined) go(d.go);
    else if (d.copy) {
      var g = find(d.copy), box = /** @type {HTMLTextAreaElement|null} */ (document.getElementById('greeText'));
      if (g) { var said = box ? box.value : g.text; save().then(function () { copyIt(g, t, said); }); }
    } else if (d.act === 'other') other();
    else if (d.act === 'before') {
      S.item.text = S.before.text;
      S.item.copied = false;
      S.unsaved = { id: S.item.id, text: S.before.text, back: true };
      S.before = null;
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
      if (!S.before || S.before.id !== S.item.id) S.before = { id: S.item.id, text: S.item.text };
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
