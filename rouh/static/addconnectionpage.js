/* Settings, Connections, Add another, at /anatomy/connections/add/<category> (`rouh/new_connection.py`,
   `rouh/web/new_connection.py`).

   ‹owner›, 26 December 2026: "In each category, there should be a button - "Add another" and it should basically
   become a request for a new integration - one short sentence should let the person know they can type anything
   they want and it will get built. Maybe after the first submission a quick overview and evaluation should be
   displayed and then a button build or input to modify for another evaluation."

   One column that changes with where the request is: ask, looking, the answer (its verdict and Build it first,
   then what you get, how it connects, what you provide, what might not work, then the change box), started.
   The request is kept by the server, so leaving in the middle loses nothing. Nothing is built before Build it.
   Everything a person or a model wrote is put on the page as text, never as markup. The design:
   designs/add-connection/. Drawn into #addConnectionBody; Anatomy says when it shows (`settingsPages`). */
(function () {
  'use strict';

  var URL_ = '/api/settings/new-connection';
  /** @type {{open: boolean, category: string, data: any, busy: string, error: string, words: string,
   *          change: string, started: any, seq: number, near: string, all: boolean, changing: boolean}} */
  var S = { open: false, category: 'other', data: null, busy: '', error: '', words: '', change: '',
            started: null, seq: 0, near: '', all: false, changing: false };
  var timer = 0;

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  function csrfToken() {
    var found = /(?:^|;\s*)rouh_csrftoken=([^;]+)/.exec(document.cookie || '');
    return found ? decodeURIComponent(found[1]) : '';
  }

  function call(method, body) {
    return fetch(URL_ + (method === 'GET' ? '?category=' + encodeURIComponent(S.category) : ''), {
      method: method, credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
      body: method === 'POST' ? JSON.stringify(Object.assign({ category: S.category }, body)) : undefined
    }).then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      return r.json().catch(function () { return {}; }).then(function (j) {
        return { ok: r.ok, body: j || {}, error: r.ok ? '' : ((j && j.error) || 'Rouh could not do that. Try again.') };
      });
    }).catch(function () {
      return { ok: false, body: {}, error: 'Rouh could not be reached. Check the connection and try again.' };
    });
  }

  function again() {
    clearTimeout(timer);
    if (S.open && S.data && S.data.state === 'looking') timer = window.setTimeout(load, 2000);
  }

  function load() {
    var seq = ++S.seq;
    var was = S.data && S.data.state;
    return call('GET').then(function (got) {
      if (!got || seq !== S.seq || !S.open) return;
      if (got.ok) {
        S.data = got.body;
        S.error = '';
      } else if (!S.data) S.error = got.error;
      // Still being looked at: nothing on the screen changed, so nothing is drawn again.
      if (!(was === 'looking' && S.data && S.data.state === 'looking')) draw(was === 'looking');
      again();
    });
  }

  /** @param {string} name @param {any} body @param {(got: any) => void} [then] */
  function act(name, body, then) {
    if (S.busy) return;
    S.busy = name; S.error = ''; S.near = body.change ? 'adcChange' : body.words ? 'adcWords' : '';
    S.seq++;
    draw(false);
    call('POST', Object.assign({ do: name }, body)).then(function (got) {
      S.busy = '';
      if (!got) return;
      if (got.ok) { S.data = got.body; if (then) then(got.body); }
      else { S.error = got.error; if (got.body && got.body.state) S.data = got.body; }
      draw(!S.error);
      again();
    });
  }

  function button(text, cls, help, press) {
    var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl ' + cls, text));
    b.type = 'button';
    b.dataset.help = help;
    b.disabled = !!S.busy;
    b.addEventListener('click', press);
    return b;
  }
  function link(text, href, cls, help) {
    var a = /** @type {HTMLAnchorElement} */ (el('a', cls, text));
    a.href = href;
    a.dataset.help = help;
    return a;
  }

  /* A box with its label and one button, which waits for some words. */
  function box(o) {
    var form = el('form', 'adc-form');
    var lab = /** @type {HTMLLabelElement} */ (el('label', o.quiet ? 'adc-hide' : 'adc-label', o.label));
    var t = /** @type {HTMLTextAreaElement} */ (el('textarea', 'adc-box'));
    t.id = o.id; lab.htmlFor = o.id;
    t.rows = o.rows; t.maxLength = 2000; t.value = o.value; t.placeholder = o.hint || '';
    var go = /** @type {HTMLButtonElement} */ (el('button', 'ctl ' + (o.primary ? 'primary' : ''), o.go));
    go.type = 'submit'; go.dataset.help = o.help;
    var ready = function () { go.disabled = !!S.busy || t.value.trim().length < 2; };
    // As tall as what is in it, so all of it can be read back.
    var grow = function () { t.style.height = 'auto'; if (t.scrollHeight) t.style.height = (t.scrollHeight + 2) + 'px'; };
    t.addEventListener('input', function () { o.kept(t.value); ready(); grow(); });
    window.requestAnimationFrame(grow);
    t.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && !go.disabled) { e.preventDefault(); o.send(t.value.trim()); }
    });
    form.addEventListener('submit', function (e) { e.preventDefault(); if (!go.disabled) o.send(t.value.trim()); });
    ready();
    var row = el('div', 'adc-row');
    row.appendChild(go);
    if (o.away) row.appendChild(button('Cancel', '', 'd-addc-cancel', o.away));
    if (S.error && S.near === o.id) {
      var e = el('p', 'adc-stop bad', S.error);
      e.setAttribute('role', 'alert');
      form.append(lab, t, e, row);
    } else form.append(lab, t, row);
    if (o.note) row.appendChild(el('p', 'adc-note', o.note));
    return form;
  }

  /* Why something cannot be done here, and the one thing to do about it. */
  function stop(why, alone) {
    var p = el('div', 'adc-stop' + (alone ? ' alone' : ''));
    p.appendChild(el('p', '', why.why));
    if (why.href) p.appendChild(link(why.link, why.href, 'ctl primary adc-go', 'd-addc-fix'));
    return p;
  }

  function ask(page) {
    var d = S.data, sec = el('section', 'adc-part');
    if (d.may && !d.ai) sec.appendChild(el('h4', 'adc-lead', d.build
      ? 'Type anything you want Rouh to connect to, and see what it would take.'
      : 'Type anything you want Rouh to connect to, and it can be built.'));
    if (d.ai) sec.appendChild(stop(d.ai, true));
    else if (d.build) sec.appendChild(stop(d.build, !d.may));
    if (d.may && !d.ai) {
      sec.appendChild(box({ id: 'adcWords', label: 'What do you want to connect?', quiet: true, rows: 3, value: S.words,
        hint: d.category.example, go: S.busy === 'look' ? 'One moment…' : 'See what it takes', primary: true,
        help: 'd-addc-look', note: d.build ? '' : 'Nothing is built until you press Build it.',
        kept: function (v) { S.words = v; },
        send: function (v) { act('look', { words: v }, function () { S.words = ''; }); } }));
    }
    page.appendChild(sec);
  }

  /* What was asked for here before, under whatever is on the screen, so a build that runs is always in sight. */
  function earlier(page) {
    var d = S.data;
    if (d.recent && d.recent.length) {
      var past = el('section', 'adc-part');
      past.appendChild(el('h4', 'adc-h', 'Asked for before'));
      var ul = el('ul', 'adc-past');
      d.recent.forEach(function (r) {
        var li = el('li'), a = link('', r.href, 'adc-pastrow', 'd-addc-past');
        a.append(el('span', 'adc-pastname', r.title), el('span', 'adc-state ' + r.state, r.state_name));
        li.appendChild(a);
        ul.appendChild(li);
      });
      past.appendChild(ul);
      page.appendChild(past);
    }
  }

  function words(page) {
    var d = S.data, q = el('blockquote', 'adc-words');
    q.appendChild(el('p', '', d.words));
    (d.changes || []).forEach(function (c) { q.appendChild(el('p', 'adc-change', c)); });
    page.appendChild(q);
    if (d.words.length + (d.changes || []).join('').length > 600) {
      if (!S.all) q.classList.add('short');
      page.appendChild(button(S.all ? 'Show less' : 'Show all of it', 'adc-quiet adc-more', 'd-addc-all', function () {
        S.all = !S.all; draw(false);
      }));
    }
  }

  function looking(page) {
    words(page);
    var p = el('p', 'adc-busy');
    p.setAttribute('role', 'status');
    p.append(el('span', 'adc-dot'), el('span', '', ((S.data.changes || []).length
      ? 'Looking again with what you added.' : 'Working out what it takes.') + ' You can leave: the answer is here when you come back.'));
    page.appendChild(p);
    page.appendChild(button('Cancel', 'adc-quiet', 'd-addc-over', over));
  }

  /* Their words go back into the empty box, so nothing they wrote is lost. */
  function over() {
    var were = [S.data.words].concat(S.data.changes || []).join('\n');
    act('reset', {}, function () { S.words = were; S.change = ''; S.changing = false; });
  }

  var MARK = { yes: 'M5 12.5l4.5 4.5L19 7.5', already: 'M5 12.5l4.5 4.5L19 7.5', partly: 'M12 7v6M12 16.6v.4',
               no: 'M7 7l10 10M17 7L7 17', unclear: 'M9.4 9.3a2.7 2.7 0 1 1 3.9 2.5c-.9.5-1.3 1-1.3 2M12 16.7v.3' };
  function mark(kind) {
    var ns = 'http://www.w3.org/2000/svg', s = document.createElementNS(ns, 'svg');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
    s.setAttribute('class', 'adc-mark ' + kind);
    var c = document.createElementNS(ns, 'circle');
    c.setAttribute('cx', '12'); c.setAttribute('cy', '12'); c.setAttribute('r', '10.2');
    var p = document.createElementNS(ns, 'path');
    p.setAttribute('d', MARK[kind] || MARK.partly);
    s.append(c, p);
    return s;
  }

  function fact(dl, name, what) {
    var list = Array.isArray(what) ? what : [what];
    list = list.filter(Boolean);
    if (!list.length) return;
    var row = el('div', 'adc-fact'), dd = el('dd');
    if (list.length === 1) dd.textContent = list[0];
    else {
      var ul = el('ul');
      list.forEach(function (x) { ul.appendChild(el('li', '', x)); });
      dd.appendChild(ul);
    }
    row.append(el('dt', '', name), dd);
    dl.appendChild(row);
  }

  /* What was asked and what it takes, as words to send to whoever can add it. */
  function copyIt() {
    var b = button('Copy it to send', '', 'd-addc-copy', function () {
      var d = S.data, k = d.look, out = [d.words].concat(d.changes || [], '', k.headline);
      [['What you get', k.get], ['How it connects', k.how], ['What you provide', k.need], ['What might not work', k.risks]]
        .forEach(function (f) { if (f[1] && f[1].length) out.push('', f[0] + ':', [].concat(f[1]).join('\n')); });
      navigator.clipboard.writeText(out.join('\n')).then(function () { b.textContent = 'Copied'; },
        function () {
          // A browser that lets no page copy: the words themselves, to select.
          var t = /** @type {HTMLTextAreaElement} */ (el('textarea', 'adc-box'));
          b.disabled = true;
          t.readOnly = true; t.rows = 6; t.value = out.join('\n'); t.setAttribute('aria-label', 'The words to send');
          b.parentNode.appendChild(t); t.select();
        });
    });
    return b;
  }

  function answer(page) {
    var d = S.data, k = d.look, can = k.answer === 'yes' || k.answer === 'partly';
    words(page);
    var sec = el('section', 'adc-part adc-answer');
    var head = el('div', 'adc-verdict'), h = el('h4', 'adc-lead', k.headline);
    h.tabIndex = -1; h.id = 'adcVerdict';
    head.append(mark(k.answer), h);
    sec.appendChild(head);
    if (k.reply) sec.appendChild(el('p', 'adc-text', k.reply));
    if (can && d.build) sec.appendChild(stop(d.build));
    var both = el('div', 'adc-row');
    if (k.here) both.appendChild(link('Open ' + k.here.name, k.here.href, 'ctl primary', 'd-addc-here'));
    var opens = (can || !!k.here) && !d.ai, open = !d.ai && (!opens || S.changing);
    // While a change is written the main button is Look again: building what is being changed is not on offer.
    if (can && d.build) both.appendChild(copyIt());
    if (can && !d.build && !open) both.appendChild(button(S.busy === 'build' ? 'Starting…' : 'Build it', 'primary', 'd-addc-build', function () {
      act('build', { look: d.id }, function (got) { S.started = got.started; S.change = ''; S.changing = false; });
    }));
    if (opens && !open) {
      var c = button('Change it', '', 'd-addc-change', function () {
        S.changing = true;
        draw(false);
        var t = $('adcChange');
        if (t) t.focus({ preventScroll: true });
      });
      c.id = 'adcChangeIt';
      both.appendChild(c);
    }
    if (both.childElementCount) sec.appendChild(both);
    if (can && !d.build && !open && d.uses) sec.appendChild(el('p', 'adc-note', d.uses));
    var dl = el('dl', 'adc-facts');
    if (k.answer !== 'already') fact(dl, 'What you get', k.get);
    fact(dl, k.answer === 'no' ? 'Why not' : 'How it connects', k.how);
    fact(dl, 'What you provide', can && !k.need.length ? 'Nothing.' : k.need);
    fact(dl, 'What might not work', k.risks);
    // Why it cannot be, before what else to ask for.
    if (k.answer === 'no' && dl.childElementCount) sec.appendChild(dl);
    // Right under the verdict and their own words, so both stay in sight while they write.
    if (open) {
      sec.appendChild(box({ id: 'adcChange', label: k.ask || (opens ? 'Ask a question, or say what should be different.' : 'Say more, or ask for it another way.'),
        rows: 2, value: S.change, go: S.busy === 'look' ? 'One moment…' : 'Look again', primary: !k.here, help: 'd-addc-again',
        away: opens ? function () { S.changing = false; S.change = ''; S.error = ''; draw(false); } : null,
        kept: function (v) { S.change = v; },
        send: function (v) { act('look', { change: v }, function () { S.change = ''; S.changing = false; }); } }));
    }
    if (d.ai) sec.appendChild(stop(d.ai));
    if (k.answer !== 'no' && dl.childElementCount) sec.appendChild(dl);
    page.appendChild(sec);
    page.appendChild(button('Start over', 'adc-quiet', 'd-addc-over', over));
  }

  function failed(page) {
    words(page);
    var p = el('p', 'adc-stop alone', S.data.said);
    p.setAttribute('role', 'alert');
    page.appendChild(p);
    if (S.data.ai) page.appendChild(stop(S.data.ai));
    var row = el('div', 'adc-row');
    row.append(button('Try again', 'primary', 'd-addc-retry', function () { act('look', { retry: true }); }),
               button('Start over', 'adc-quiet', 'd-addc-over', over));
    page.appendChild(row);
  }

  function started(page) {
    var s = S.started, sec = el('section', 'adc-part adc-answer'), head = el('div', 'adc-verdict');
    var h = el('h4', 'adc-lead', 'Being built: ' + s.title);
    h.tabIndex = -1; h.id = 'adcVerdict';
    head.appendChild(h);
    sec.appendChild(head);
    sec.appendChild(el('p', 'adc-text', s.said));
    var row = el('div', 'adc-row');
    row.append(link('See the work', s.href, 'ctl primary', 'd-addc-work'),
               button('Ask for another', '', 'd-addc-next', function () { S.started = null; S.words = ''; draw(false);
                 var t = $('adcWords'); if (t) t.focus(); }));
    sec.appendChild(row);
    page.appendChild(sec);
  }

  /* Whether the box an error is about will be on the page, so it is said there and not at the top too. */
  function boxShows(id) {
    var d = S.data;
    if (!d || S.started || d.ai || !d.may) return false;
    return id === 'adcChange' ? d.state === 'ready' : d.state === 'none';
  }

  /** @param {boolean} [land] whether to put the reader at what just changed */
  function draw(land) {
    var body = $('addConnectionBody');
    if (!body) return;
    var held = document.activeElement && body.contains(document.activeElement) ? document.activeElement.id : '';
    var page = el('div', 'adc-page');
    if (S.data && S.data.category) page.appendChild(el('p', 'adc-where', S.data.category.name));
    if (S.error && !(S.near && boxShows(S.near))) {
      var e = el('p', 'adc-stop bad', S.error);
      e.setAttribute('role', 'alert');
      page.appendChild(e);
    }
    if (S.started) started(page);
    else if (!S.data) { if (!S.error) page.appendChild(el('p', 'adc-note', 'One moment…')); }
    else if (S.data.state === 'looking') looking(page);
    else if (S.data.state === 'ready' && S.data.look) answer(page);
    else if (S.data.state === 'failed') failed(page);
    else ask(page);
    if (S.data && !S.started) earlier(page);
    body.replaceChildren(page);
    var to = land ? $('adcVerdict') : held ? $(held) : null;
    if (to) to.focus({ preventScroll: !land });
  }

  window.RouhAddConnection = {
    /** @param {string} [category] */
    shown: function (category) {
      var now = category || 'other';
      if (now !== S.category || !S.open) { S.data = null; S.started = null; S.error = ''; S.words = ''; S.change = ''; S.changing = false; }
      S.open = true; S.category = now;
      draw(false);
      load();
    },
    hidden: function () { S.open = false; clearTimeout(timer); }
  };
})();
