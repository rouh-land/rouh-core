/* Settings, Chief of Staff, at /anatomy/behaviour/chief-of-staff (`rouh/chief_of_staff.py`,
   `rouh/web/chief_of_staff.py`): whether Rouh drafts the owner's next message when work reports back, how many it
   may send in a row by itself, what they did with the drafts, and what it has learned about their taste, each note
   with their own words it came from, the chat, and a way to say it is wrong.

   Drawn into `#chiefBody` from `/api/settings/chief-of-staff`. Settings tells it when it shows and when it is left
   (`settingsPages` in app/runs.js). */
(function () {
  'use strict';

  var ROUTE = '/api/settings/chief-of-staff';
  var P = { open: false, data: null, error: '', seq: 0, more: false };

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  function go(href) {
    var host = window.RouhHeartbeatHost;
    if (host && host.go) host.go(href); else location.href = href;
  }
  function link(text, href) {
    var a = el('a', 'cos-lnk', text);
    a.href = href;
    a.addEventListener('click', function (ev) {
      if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.button) return;
      ev.preventDefault();
      go(href);
    });
    return a;
  }

  function ask(url, body) {
    return fetch(url, { credentials: 'same-origin', cache: 'no-store', method: body ? 'POST' : 'GET',
                        headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined })
      .then(function (r) {
        if (r.status === 401) { location.href = '/login'; throw new Error(''); }
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (!r.ok) throw new Error(j.error || 'The server said ' + r.status + '.');
          return j;
        });
      }, function () { throw new Error('Rouh could not be reached. Check the connection and try again.'); });
  }

  function read() {
    var seq = ++P.seq;
    ask(ROUTE).then(function (d) { if (seq === P.seq) { P.data = d; P.error = ''; draw(); } },
                    function (e) { if (seq === P.seq) { P.error = e.message; draw(); } });
  }

  /** Shown at once and saved; put back, with why, when it could not be. `focus` finds the same control again. */
  function save(change, apply, focus) {
    var was = JSON.stringify(P.data), seq = ++P.seq;
    apply(P.data);
    P.error = '';
    draw(focus);
    ask(ROUTE, change).catch(function (e) {
      if (seq !== P.seq) return;
      P.data = JSON.parse(was);
      P.error = e.message;
      draw(focus);
    });
  }

  /* ---- drawing ---- */

  function draw(focus) {
    var body = $('chiefBody');
    if (!body || !P.open) return;
    body.textContent = '';
    body.setAttribute('aria-busy', String(!P.data && !P.error));
    var page = el('div', 'cos-page');
    body.appendChild(page);
    if (P.error) {
      var say = el('p', 'hb-say bad', P.error);
      say.setAttribute('role', 'alert');
      page.appendChild(say);
    }
    if (!P.data) return;
    page.appendChild(onOff(P.data));
    page.appendChild(limit(P.data));
    page.appendChild(learned(P.data));
    if (focus) {
      var at = body.querySelector(focus);
      if (at) at.focus({ preventScroll: true });
    }
  }

  function card(title) {
    var s = el('section', 'setting-card cos-card');
    s.appendChild(el('h4', '', title));
    return s;
  }

  function onOff(d) {
    var s = el('section', 'setting-card cos-card'), row = el('div', 'cos-row');
    var b = el('button', 'cos-switch');
    b.type = 'button';
    b.setAttribute('role', 'switch');
    b.setAttribute('aria-checked', String(d.on));
    b.setAttribute('aria-label', 'Draft my next message');
    b.appendChild(el('i'));
    b.addEventListener('click', function () { save({ on: !d.on }, function (x) { x.on = !x.on; }, '.cos-switch'); });
    row.appendChild(el('h4', '', 'Draft my next message'));
    row.appendChild(b);
    s.appendChild(row);
    s.appendChild(el('p', 'settings-help', 'When work reports back in a chat, Rouh tries the result and writes what you would ' +
      'probably say next. You send it, change it or ignore it.'));
    if (d.on && d.why_not) {
      s.appendChild(el('p', 'cos-warn', 'No new drafts now. ' + d.why_not));
      s.appendChild(link('Sign in with Claude', '/anatomy/connections/keys'));
    }
    return s;
  }

  function limit(d) {
    var s = card('Send without asking me');
    var f = el('fieldset', 'cos-pick');
    f.setAttribute('aria-label', 'How many in a row');
    f.disabled = !d.on;
    ['Never', '1 in a row', '2 in a row', '3 in a row'].forEach(function (text, i) {
      var l = el('label'), r = el('input');
      r.type = 'radio';
      r.name = 'cosLimit';
      r.value = String(i);
      r.checked = d.limit === i;
      r.addEventListener('change', function () {
        save({ limit: i }, function (x) { x.limit = i; }, 'input[name="cosLimit"][value="' + i + '"]');
      });
      l.appendChild(r);
      l.appendChild(el('span', '', text));
      f.appendChild(l);
    });
    s.appendChild(f);
    if (d.on) {
      s.appendChild(el('p', 'settings-help', 'Only drafts it is sure of. Never a yes to money, to sending or publishing, to ' +
        'access, or to deleting: those wait for you, and so does closing the work.'));
    }
    var did = [['Sent as it was', d.did.sent], ['Loved', d.did.loved], ['Edited', d.did.edited], ['Wrote my own', d.did.own],
               ['Gave feedback', d.did.feedback]];
    if (d.sent_for) did.push(['Sent for me', d.sent_for]);
    var all = did.reduce(function (n, x) { return n + x[1]; }, 0);
    if (all) {
      s.appendChild(el('p', 'settings-help', 'What happened to ' + (all === 1 ? 'the one draft so far' : 'the ' + all + ' drafts so far')));
      var ul = el('ul', 'cos-did');
      did.forEach(function (x) { ul.appendChild(el('li', '', x[0] + ' ' + x[1])); });
      s.appendChild(ul);
    }
    return s;
  }

  function learned(d) {
    var s = card('What it has learned about my taste');
    if (!d.notes.length) {
      s.appendChild(el('p', 'settings-help', 'Nothing yet. When you give feedback on a draft, change it or write your own, what that says about your ' +
        'taste is noted here, and used in the next drafts.'));
      return s;
    }
    var ul = el('ul', 'cos-notes');
    d.notes.forEach(function (n) { ul.appendChild(note(n)); });
    s.appendChild(ul);
    if (d.more) {
      var more = el('button', 'ctl cos-more', 'Show older');
      more.type = 'button';
      more.disabled = P.more;
      more.addEventListener('click', function () {
        P.more = true;
        more.disabled = true;
        ask(ROUTE + '?before=' + d.notes[d.notes.length - 1].id).then(function (got) {
          d.notes = d.notes.concat(got.notes);
          d.more = got.more;
          P.more = false;
          draw();
        }, function (e) { P.more = false; P.error = e.message; draw(); });
      });
      s.appendChild(more);
    }
    return s;
  }

  function note(n) {
    var li = el('li', n.wrong ? 'cos-wrong' : '');
    li.appendChild(el('p', 'cos-note', n.text));
    if (n.quote) li.appendChild(el('p', 'cos-quote', '“' + n.quote + '”'));
    var foot = el('div', 'cos-foot');
    if (n.chat) foot.appendChild(link(n.title || 'The chat', '/chat/' + encodeURIComponent(n.chat)));
    var b = el('button', 'cos-lnk cos-mark', n.wrong ? 'Put it back' : 'This is wrong');
    b.type = 'button';
    b.setAttribute('data-note', String(n.id));
    b.addEventListener('click', function () {
      save({ note: n.id, wrong: !n.wrong }, function (x) {
        x.notes.forEach(function (o) { if (o.id === n.id) o.wrong = !o.wrong; });
      }, '[data-note="' + n.id + '"]');
    });
    foot.appendChild(b);
    li.appendChild(foot);
    return li;
  }

  window.RouhChief = {
    shown: function () { if (P.open) return; P.open = true; draw(); read(); },
    hidden: function () { P.open = false; }
  };
})();
