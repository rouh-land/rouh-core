/* Settings, Connections, Phone calls, at /anatomy/connections/calls (`rouh/calls/`, `rouh/web/calls.py`).

   Petar, 5 December 2026: "rouh can you build voice calling. I will give you the spec" - the spec
   "Rouh Phone: Rented Voice with Multiple Vendors". Twilio and the other voice vendors carry the call
   and the speech; every word and every decision is Rouh's own.

   Six cards (designs/calls/), by how often each is wanted. The line: a headline sentence (answering or
   not, on which number), the three set-up steps until they are done, Rouh answers calls, Check now.
   Messages, newest first. Calls, each opening in place to its transcript. Voice vendors, with what the
   spec asks of each (last real call with its recording, 7-day lab pass rate, latency, cost a minute;
   no recording, no green) and the routing lists. Call lab and milestones. Setup, with the addresses
   to give a vendor.

   Drawn into `#callsBody` from `/api/settings/calls`. Anatomy tells it when it shows and when it is
   left (`settingsPages` in app/runs.js). */
(function () {
  'use strict';

  var S = { open: false, data: null, busy: false, said: '', error: '', seq: 0, openCall: '', detail: {},
            scenario: 'message', typed: null, copied: '', where: '', more: {}, at: '', fold: false };

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  function button(text, cls, act, label) {
    var b = el('button', 'pcl-btn' + (cls ? ' ' + cls : ''), text);
    b.type = 'button';
    if (label) b.setAttribute('aria-label', label);
    b.disabled = S.busy;
    b.addEventListener('click', act);
    return b;
  }
  function csrfToken() {
    var found = /(?:^|;\s*)rouh_csrftoken=([^;]+)/.exec(document.cookie || '');
    return found ? decodeURIComponent(found[1]) : '';
  }
  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }
  function when(ts) {
    if (!ts) return '';
    var d = new Date(ts * 1000), now = new Date();
    var same = d.toDateString() === now.toDateString();
    var t = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    return same ? 'today ' + t : d.toLocaleDateString([], { day: 'numeric', month: 'short' }) + ', ' + t;
  }
  function secs(n) {
    n = Math.round(n || 0);
    return n < 60 ? n + ' s' : Math.floor(n / 60) + ' min ' + (n % 60 ? (n % 60) + ' s' : '');
  }
  function ms(n) { return n ? (n >= 1000 ? (n / 1000).toFixed(1) + ' s' : n + ' ms') : '-'; }
  function money(n) { return n == null ? '-' : '$' + Number(n).toFixed(n > 0 && n < 0.1 ? 3 : 2); }
  function who(c) {
    if (c.caller_kind === 'owner') return 'You';
    if (c.caller_name) return c.caller_name;
    if (c.said_name) return c.said_name;
    return c.from || 'A withheld number';
  }
  /* The caller's name as an element: a name they only said on the call carries a plain note that
     nobody checked it, never a bare "(says)" (trial problems 11555, 12515). */
  function whoEl(c) {
    var w = el('span', 'pcl-who', who(c));
    if (c.caller_kind !== 'owner' && !c.caller_name && c.said_name) {
      w.appendChild(el('span', 'pcl-who-note', 'Name the caller gave'));
    }
    return w;
  }
  var OUTCOME = { message: 'Message', answered: 'Answered, no message', transferred: 'Handed over', fallback: 'Trouble',
                  failed: 'Failed', missed: 'Missed', plain: 'Plain answer', live: 'On the line' };

  function call(method, url, body) {
    var seq = ++S.seq;
    if (method === 'POST') { S.busy = true; draw(); }
    return fetch(url, { method: method, credentials: 'same-origin', cache: 'no-store',
                        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
                        body: method === 'POST' ? JSON.stringify(body || {}) : undefined })
      .then(function (r) {
        if (r.status === 401) { location.href = '/login'; return null; }
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (method === 'POST') S.busy = false;
          if (seq !== S.seq && method === 'GET') return j;
          // A look that finds nothing new draws nothing: an open fold, a choice being made, the field
          // typed in and a recording playing all stay as they are.
          if (method === 'GET' && r.ok && S.data && !S.error && JSON.stringify(S.data) === JSON.stringify(j)) return j;
          if (j && j.setup) S.data = j;
          if (r.ok) {
            S.error = '';
            if (j && j.said) S.said = j.said;
            if (method === 'POST') S.typed = null;
          } else {
            S.error = (j && j.error) || 'The server said ' + r.status + '.';
          }
          draw();
          return j;
        });
      })
      .catch(function () {
        if (method === 'POST') S.busy = false;
        S.error = 'Rouh could not be reached. Check the connection and try again.';
        draw();
      });
  }
  function load() { return call('GET', '/api/settings/calls'); }
  function post(url, body, at) { S.said = ''; S.error = ''; S.at = at || ''; return call('POST', url, body); }
  /* What a press said, drawn in the card it was pressed in, never at the top out of sight. */
  function note(c, at) {
    if (S.at !== at) return;
    if (S.error) { var e = el('p', 'pcl-error', S.error); e.setAttribute('role', 'alert'); c.appendChild(e); }
    else if (S.said) { var s = el('p', 'pcl-said', S.said); s.setAttribute('role', 'status'); c.appendChild(s); }
  }

  function openCall(id, where) {
    if (S.openCall === id && S.where === (where || '')) { S.openCall = ''; draw(); return; }
    S.openCall = id;
    S.where = where || '';
    draw();
    if (S.detail[id]) return;
    fetch('/api/settings/calls/call?id=' + encodeURIComponent(id), { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) { if (j && j.id) { S.detail[id] = j; draw(); } })
      .catch(function () {});
  }

  // --- the pieces ------------------------------------------------------------------------

  function pill(word, kind) {
    var p = el('span', 'pcl-pill ' + (kind || ''));
    p.appendChild(el('span', 'pcl-dot'));
    p.appendChild(document.createTextNode(word));
    return p;
  }
  function card(title, extra) {
    var c = el('section', 'pcl-card');
    var top = el('div', 'pcl-top');
    var h = el('h4', 'pcl-h', title);
    top.appendChild(h);
    if (extra) top.appendChild(extra);
    c.appendChild(top);
    return c;
  }
  function copyRow(label, value) {
    var row = el('div', 'pcl-copy');
    var dt = el('div', 'pcl-copy-k', label);
    var dd = el('code', 'pcl-mono pcl-copy-v', value);
    var b = button('Copy', 'small', function () {
      var said = function (t) { b.textContent = t; setTimeout(function () { b.textContent = 'Copy'; }, 1500); };
      try {
        navigator.clipboard.writeText(value).then(function () { said('Copied'); }, function () { said('Select it to copy'); });
      } catch (err) { said('Select it to copy'); }
    }, 'Copy ' + label);
    b.dataset.help = 's6-calls-copy';
    row.appendChild(dt); row.appendChild(dd); row.appendChild(b);
    return row;
  }
  function headline(d) {
    var s = d.setup, v = d.vendors[0];
    if (!d.keys_set) return { text: 'Rouh has no phone line yet. Start with Twilio’s keys.', pill: pill('Not set up', '') };
    if (!s.number) return { text: 'Twilio is connected. Pick the number that rings Rouh.', pill: pill('No number', 'warn') };
    if (v && v.health && !v.health.ok) return { text: 'The last check failed. ' + v.health.said + ' Calls may go unanswered until it is fixed.', pill: pill('Trouble', 'bad'), keys: true };
    if (!s.answering) return { text: s.number + ' rings Rouh, and callers hear the plain answering line.', pill: pill('Answering off', 'warn') };
    var n = d.messages.length;
    return { text: 'Rouh answers calls on ' + s.number + (n ? '. ' + plural(n, 'message', 'messages') + ' waiting.' : '.'),
             pill: pill('Answering', 'good') };
  }

  function lineCard(d) {
    var h = headline(d);
    var c = card('The line', h.pill);
    c.appendChild(el('p', 'pcl-lead', h.text));
    var v0 = d.vendors.filter(function (v) { return v.built; })[0];
    if (v0 && d.keys_set && !h.keys) {
      var vl = el('div', 'pcl-vline');
      var ok = v0.health && v0.health.ok, bad = v0.health && !v0.health.ok;
      // Green is kept for proved (a recorded real call and a clean lab week): working is a plain word.
      vl.appendChild(pill(ok ? 'Working' : bad ? 'Trouble' : 'Not checked', v0.green ? 'good' : bad ? 'bad' : ''));
      // Only whether the company carrying the calls works: what proves it is under Voice vendors and
      // the lab, where it cannot be read as being about the calls listed here.
      vl.appendChild(el('span', 'pcl-help', 'Calls are carried by ' + v0.name + (ok ? ': working, checked ' + when(v0.health.at) + '.' :
        bad ? ': the last check failed.' : ': not checked yet.')));
      c.appendChild(vl);
    }
    if (h.keys) { var k = el('a', 'pcl-btn primary', 'Check the keys on the Keys page'); k.href = d.keys_page; c.appendChild(k); }
    var s = d.setup;
    var steps = [
      { done: d.keys_set, text: 'Put Twilio’s Account SID and Auth Token on the Keys page.',
        act: d.keys_set ? null : function () { var a = el('a', 'pcl-btn primary', 'Open the Keys page'); a.href = d.keys_page; return a; } },
      { done: !!s.number, text: s.number ? s.number + ' rings Rouh.' : d.keys_set ? 'Pick the number in your Twilio account that rings Rouh.' :
          'Pick the number that rings Rouh. Waits for step 1: the numbers are read from your Twilio account.',
        act: (d.keys_set && !s.number) ? numberPicker : null },
      { done: s.answering, text: s.number ? 'Turn on Rouh answers calls, below.' : 'Turn on Rouh answers calls. Waits for step 2: there is no number to answer yet.', act: null },
    ];
    if (!(steps[0].done && steps[1].done && steps[2].done)) {
      var ol = el('ol', 'pcl-steps');
      steps.forEach(function (st, i) {
        var li = el('li', 'pcl-step' + (st.done ? ' done' : ''));
        var mark = el('span', 'pcl-step-n', st.done ? '✓' : String(i + 1));
        mark.setAttribute('aria-label', st.done ? 'done' : 'step ' + (i + 1));
        li.appendChild(mark);
        var body = el('div', 'pcl-step-b');
        body.appendChild(el('span', '', st.text));
        if (st.act) body.appendChild(st.act(d));
        li.appendChild(body);
        ol.appendChild(li);
      });
      c.appendChild(ol);
    }
    var row = el('div', 'pcl-actions');
    var sw = el('label', 'pcl-switch');
    var box = el('input');
    box.type = 'checkbox'; box.checked = !!s.answering; box.disabled = S.busy || !s.number || !d.admin;
    box.addEventListener('change', function () { post('/api/settings/calls/setup', { answering: box.checked }, 'line'); });
    sw.appendChild(box); sw.appendChild(el('span', 'pcl-switch-ui')); sw.appendChild(el('span', '', 'Rouh answers calls'));
    row.appendChild(sw);
    if (d.admin) {
      var check = button('Check now', d.keys_set && s.number ? '' : 'quiet', function () { post('/api/settings/calls/check', {}, 'line'); });
      check.dataset.help = 's6-calls-check';
      row.appendChild(check);
    }
    c.appendChild(row);
    if (!s.number) c.appendChild(el('p', 'pcl-help', 'The switch waits for a number that rings Rouh.'));
    note(c, 'line');
    if (s.answering) c.appendChild(el('p', 'pcl-help', 'Rouh says it is an AI assistant, takes a message, and tells you. It shares nothing private on a call, since it cannot yet check who is calling.'));
    if (!d.admin) c.appendChild(el('p', 'pcl-help', 'Only an administrator of this Rouh changes the line.'));
    return c;
  }

  function numberPicker(d) {
    var wrap = el('div', 'pcl-numbers');
    if (!d.numbers.length) {
      wrap.appendChild(el('span', 'pcl-help', 'Press Check now to list the numbers in your Twilio account.'));
      return wrap;
    }
    d.numbers.forEach(function (n, i) {
      var r = el('div', 'pcl-number');
      r.appendChild(el('span', 'pcl-mono', n.number));
      if (n.name) r.appendChild(el('span', 'pcl-help', n.name));
      if (d.admin) r.appendChild(button('Wire this number', i === 0 ? 'small primary' : 'small', function () { post('/api/settings/calls/number', { vendor: n.vendor || 'twilio', ref: n.ref }, 'line'); }));
      wrap.appendChild(r);
    });
    return wrap;
  }

  var FIRST = { messages: 5, calls: 8, lab: 5 };
  function shown(list, key) { return S.more[key] ? list : list.slice(0, FIRST[key]); }
  function moreButton(list, key, words) {
    if (list.length <= FIRST[key]) return null;
    return button(S.more[key] ? 'Show fewer' : 'Show all ' + list.length + ' ' + words, 'small quiet', function () {
      S.more[key] = !S.more[key]; draw();
    });
  }
  function isOpen(id, where) { return S.openCall === id && S.where === where; }

  function messagesCard(d) {
    var c = card('Messages', el('span', 'pcl-count', String(d.messages.length)));
    if (!d.messages.length) {
      c.appendChild(el('p', 'pcl-empty', 'No messages yet. When somebody leaves one, it is here and Rouh tells you.'));
      return c;
    }
    var ul = el('ul', 'pcl-list');
    shown(d.messages, 'messages').forEach(function (m) {
      var li = el('li', 'pcl-msg');
      li.setAttribute('data-call', m.id);
      var head = el('div', 'pcl-msg-h');
      head.appendChild(whoEl(m));
      head.appendChild(el('span', 'pcl-when', when(m.started_at)));
      li.appendChild(head);
      li.appendChild(el('p', 'pcl-gist', m.message));
      var acts = el('div', 'pcl-msg-a');
      if (m.from) { var a = el('a', 'pcl-link', 'Call ' + m.from); a.href = 'tel:' + m.from; acts.appendChild(a); }
      acts.appendChild(button(isOpen(m.id, 'm') ? 'Hide the transcript' : 'Read the transcript', 'small quiet', function () { openCall(m.id, 'm'); }));
      li.appendChild(acts);
      if (isOpen(m.id, 'm')) li.appendChild(detail(m.id));
      ul.appendChild(li);
    });
    c.appendChild(ul);
    var mb = moreButton(d.messages, 'messages', 'messages');
    if (mb) c.appendChild(mb);
    return c;
  }

  function detail(id) {
    var d = S.detail[id], box = el('div', 'pcl-detail');
    if (!d) { box.appendChild(el('p', 'pcl-help', 'Reading the call…')); return box; }
    var t = el('ol', 'pcl-transcript');
    (d.transcript || []).forEach(function (line) {
      var li = el('li', 'pcl-line ' + (line.who === 'rouh' ? 'rouh' : 'caller'));
      li.appendChild(el('span', 'pcl-line-who', line.who === 'rouh' ? 'Rouh' : 'Caller'));
      li.appendChild(el('span', 'pcl-line-t', (line.text || '') + (line.cut ? ' (cut off)' : '')));
      t.appendChild(li);
    });
    if (!(d.transcript || []).length) t.appendChild(el('li', 'pcl-help', 'Nothing was said.'));
    box.appendChild(t);
    var more = el('details', 'pcl-fold');
    more.appendChild(el('summary', '', 'Call details'));
    var inner = el('div', 'pcl-detail');
    more.appendChild(inner);
    box.appendChild(more);
    var facts = el('dl', 'pcl-facts');
    var vname = ((S.data && S.data.vendors) || []).filter(function (v) { return v.id === d.vendor; }).map(function (v) { return v.name; })[0] || d.vendor;
    [['From', d.from || 'withheld'], ['Vendor', vname], ['Length', secs(d.duration_s)],
     ['Rouh first spoke after', ms(d.first_audio_ms)], ['Rouh\u2019s replies, usual / slowest', ms(d.p50_ms) + ' / ' + ms(d.p95_ms)],
     ['Cost', money(d.cost_usd)], ['Recording', d.recording_url ? 'kept' : 'none']].forEach(function (f) {
      var x = el('div', 'pcl-fact'); x.appendChild(el('dt', '', f[0])); x.appendChild(el('dd', '', f[1])); facts.appendChild(x);
    });
    inner.appendChild(facts);
    if (d.recording_url) {
      var rec = el('div', 'pcl-rec');
      rec.appendChild(el('span', 'pcl-help', 'Recording'));
      var au = el('audio');
      au.controls = true; au.preload = 'none';
      au.src = '/api/settings/calls/recording?id=' + encodeURIComponent(d.id);
      au.setAttribute('aria-label', 'The recording of this call');
      rec.appendChild(au);
      inner.appendChild(rec);
    }
    // Only what the conversation does not already show.
    var acts = (d.actions || []).filter(function (a) { return /^(refused|silence|dtmf|transfer|fallback)$/.test(a.kind); });
    if (acts.length) {
      var ul = el('ul', 'pcl-did');
      box.insertBefore(ul, more);
      acts.forEach(function (a) {
        var words = a.kind === 'message' ? (S.where === 'm' ? 'Took the message above' : 'Took a message: ' + a.gist) : a.kind === 'fallback' ? 'Said the trouble line' :
          a.kind === 'refused' ? 'Turned down ' + a.tool : a.kind === 'silence' ? 'Caller silent: ' + a.said :
          a.kind === 'dtmf' ? 'Caller pressed ' + a.digit : a.kind === 'end' ? 'Ended the call' :
          a.kind === 'transfer' ? 'Handed the call over' : a.kind;
        ul.appendChild(el('li', '', words));
      });
    }
    if (d.verdict) box.appendChild(el('p', 'pcl-help', (d.verdict.pass ? 'Lab: passed, ' : 'Lab: failed, ') + d.verdict.why + '.'));
    return box;
  }

  function callsCard(d) {
    var c = card('Calls', el('span', 'pcl-count', String(d.calls.length)));
    if (d.calls.length) c.appendChild(el('p', 'pcl-help', 'Every call, with or without a message.'));
    if (!d.calls.length) {
      c.appendChild(el('p', 'pcl-empty', 'No calls yet. Lab calls are under Call lab, never here.'));
      return c;
    }
    var ul = el('ul', 'pcl-list');
    shown(d.calls, 'calls').forEach(function (x) {
      var li = el('li', 'pcl-call');
      li.setAttribute('data-call', x.id);
      var b = el('button', 'pcl-row');
      b.type = 'button';
      b.setAttribute('aria-expanded', isOpen(x.id, 'c') ? 'true' : 'false');
      b.appendChild(whoEl(x));
      b.appendChild(el('span', 'pcl-when', when(x.started_at)));
      b.appendChild(el('span', 'pcl-len', secs(x.duration_s)));
      b.appendChild(el('span', 'pcl-out', OUTCOME[x.outcome] || x.outcome));
      b.addEventListener('click', function () { openCall(x.id, 'c'); });
      li.appendChild(b);
      if (isOpen(x.id, 'c')) li.appendChild(detail(x.id));
      ul.appendChild(li);
    });
    c.appendChild(ul);
    var cb = moreButton(d.calls, 'calls', 'calls');
    if (cb) c.appendChild(cb);
    return c;
  }

  function vendorsCard(d) {
    var built = d.vendors.filter(function (v) { return v.built; }).length;
    var c = card('Voice vendors', el('span', 'pcl-help', built + ' of ' + d.vendors.length + ' built'));
    c.appendChild(el('p', 'pcl-help', 'The companies that carry the calls and the voice. Rouh writes every word, whichever carries it. One is built; the rest come one at a time.'));
    c.appendChild(el('p', 'pcl-help', 'Proved (green) only with a real call’s recording and every lab call this week passed.'));
    // Said whenever the table is wider than its box, at any width (measured once it is drawn).
    var wide = el('p', 'pcl-help', 'The table scrolls sideways for latency and cost.');
    wide.hidden = true;
    c.appendChild(wide);
    var scroll = el('div', 'pcl-scroll');
    scroll.tabIndex = 0;
    scroll.setAttribute('role', 'region');
    scroll.setAttribute('aria-label', 'Voice vendors, scrolls sideways');
    var t = el('table', 'pcl-table');
    var head = el('tr');
    ['Vendor', 'State', 'Last call outside the lab', 'Lab, 7 days', 'Reply p50 / p95', 'Cost a minute', 'This month'].forEach(function (h) { head.appendChild(el('th', '', h)); });
    var th = el('thead'); th.appendChild(head); t.appendChild(th);
    var tb = el('tbody');
    d.vendors.forEach(function (v) {
      var tr = el('tr', v.built ? '' : 'planned');
      var name = el('td'); name.appendChild(el('strong', '', v.name)); name.appendChild(el('div', 'pcl-help', v.wire));
      tr.appendChild(name);
      var st = el('td');
      if (!v.built) st.appendChild(pill('Planned, ' + ['', '1st', '2nd', '3rd', '4th', '5th', 'optional'][v.order], ''));
      else if (v.green) st.appendChild(pill('Proved', 'good'));
      else if (!v.keys) st.appendChild(pill('No keys', 'warn'));
      else if (v.health && !v.health.ok) st.appendChild(pill('Trouble', 'bad'));
      else st.appendChild(pill('In the lab', 'warn'));
      if (v.built && v.health) st.appendChild(el('div', 'pcl-help', v.health.ok ? 'Healthy, checked ' + when(v.health.at) : 'Last check failed'));
      tr.appendChild(st);
      var lr = el('td');
      if (v.last_real) {
        lr.appendChild(document.createTextNode(when(v.last_real.at) + (v.last_real.recording ? ', ' : ', no recording')));
        if (v.last_real.recording) {
          var ra = el('a', 'pcl-link', 'recording');
          ra.href = '/api/settings/calls/recording?id=' + encodeURIComponent(v.last_real.id);
          ra.target = '_blank'; ra.rel = 'noopener';
          lr.appendChild(ra);
        }
      } else lr.appendChild(document.createTextNode('-'));
      tr.appendChild(lr);
      tr.appendChild(el('td', '', v.built ? (v.lab_week.calls ? v.lab_week.passed + ' of ' + v.lab_week.calls + ' passed' : 'none yet') : '-'));
      tr.appendChild(el('td', '', v.built ? ms(v.p50_ms) + ' / ' + ms(v.p95_ms) : '-'));
      tr.appendChild(el('td', '', v.per_min == null ? '-' : money(v.per_min)));
      tr.appendChild(el('td', '', v.built ? money(v.month_cost) + ' of ' + money(v.cap) : '-'));
      tb.appendChild(tr);
    });
    t.appendChild(tb);
    scroll.appendChild(t);
    c.appendChild(scroll);
    requestAnimationFrame(function () { wide.hidden = scroll.scrollWidth <= scroll.clientWidth + 1; });
    var r = el('div', 'pcl-routing');
    r.appendChild(el('h5', 'pcl-sub', 'Routing: tried in this order'));
    [['inbound', 'Calls in'], ['outbound', 'Calls out'], ['sms', 'Texts']].forEach(function (j) {
      var row = el('div', 'pcl-route');
      row.appendChild(el('span', 'pcl-route-k', j[1]));
      var list = el('ol', 'pcl-route-v');
      (d.routing[j[0]] || []).forEach(function (v) {
        list.appendChild(el('li', v.skipped ? 'skipped' : '', v.name + (v.skipped ? ' - skipped: ' + v.skipped : '')));
      });
      if (!(d.routing[j[0]] || []).length) list.appendChild(el('li', 'skipped', 'none'));
      row.appendChild(list);
      r.appendChild(row);
    });
    c.appendChild(r);
    return c;
  }

  function labCard(d) {
    var proved = d.milestones.filter(function (m) { return m.state === 'proved'; }).length;
    var c = card('Call lab and milestones', el('span', 'pcl-help', proved + ' of ' + d.milestones.length + ' proved'));
    c.appendChild(el('p', 'pcl-help', 'How far phone calls are built. Each step counts only when a real call over the phone network proves it, never by code alone. Lab calls test that, and never show under Calls.'));
    var ol = el('ol', 'pcl-miles');
    var later = d.milestones.filter(function (m) { return m.state === 'later'; });
    var firstLater = later.length ? later[0].n : 0;
    var fold = null;
    d.milestones.forEach(function (m) {
      var li = el('li', 'pcl-mile ' + m.state);
      li.appendChild(pill(m.state === 'proved' ? 'Proved' : m.state === 'waiting' ? 'Next' : 'Later', m.state === 'proved' ? 'good' : m.state === 'waiting' ? 'warn' : ''));
      var b = el('div', 'pcl-mile-b');
      b.appendChild(el('strong', '', m.n + '. ' + m.name));
      b.appendChild(el('span', 'pcl-help', 'Done when: ' + m.done_when));
      li.appendChild(b);
      if (m.state === 'later' && m.n !== firstLater) {
        if (!fold) fold = el('ol', 'pcl-miles');
        fold.appendChild(li);
      } else {
        ol.appendChild(li);
      }
    });
    c.appendChild(ol);
    if (fold) {
      var det = el('details', 'pcl-fold');
      det.open = S.fold;
      det.addEventListener('toggle', function () { S.fold = det.open; });
      var more = el('summary', '', plural(fold.children.length, 'more milestone', 'more milestones'));
      more.dataset.help = 's6-calls-milestones';
      det.appendChild(more);
      det.appendChild(fold);
      c.appendChild(det);
    }
    if (d.admin) {
      var run = el('div', 'pcl-actions');
      var lab = el('label', 'pcl-field inline');
      lab.appendChild(el('span', '', 'Scenario'));
      var sel = el('select');
      Object.keys(d.lab.scenarios).forEach(function (k) {
        var o = el('option', '', d.lab.scenarios[k].name); o.value = k; if (k === S.scenario) o.selected = true; sel.appendChild(o);
      });
      sel.addEventListener('change', function () { S.scenario = sel.value; });
      lab.appendChild(sel);
      run.appendChild(lab);
      var ready = d.setup.number && d.setup.test_number;
      var sick = d.vendors[0] && d.vendors[0].health && !d.vendors[0].health.ok;
      var runB = button('Run a lab call', ready && !sick && d.setup.answering ? 'primary' : '', function () {
        var before = d.lab.calls.length;
        post('/api/settings/calls/lab', { scenario: S.scenario }, 'lab').then(function (j) { if (j && j.ok) watchLab(before, 0); });
      });
      runB.dataset.help = 's6-calls-lab-run';
      if (!ready) runB.disabled = true;
      run.appendChild(runB);
      c.appendChild(run);
      if (!ready) c.appendChild(el('p', 'pcl-help', 'The lab needs Rouh\u2019s number and the lab\u2019s own test number (under Setup).'));
      note(c, 'lab');
    } else {
      c.appendChild(el('p', 'pcl-help', 'Only an administrator of this Rouh runs the lab.'));
    }
    if (!d.lab.calls.length) {
      c.appendChild(el('p', 'pcl-empty', 'No lab calls yet.'));
      return c;
    }
    var ul = el('ul', 'pcl-list');
    shown(d.lab.calls, 'lab').forEach(function (x) {
      var li = el('li', 'pcl-call');
      li.setAttribute('data-call', x.id);
      var b = el('button', 'pcl-row');
      b.type = 'button';
      b.setAttribute('aria-expanded', isOpen(x.id, 'l') ? 'true' : 'false');
      b.appendChild(el('span', 'pcl-who', (d.lab.scenarios[x.scenario] || {}).name || x.scenario || 'Lab call'));
      b.appendChild(el('span', 'pcl-when', when(x.started_at)));
      var v = pill(x.verdict.pass ? 'Passed' : 'Failed', x.verdict.pass ? 'good' : 'bad');
      b.appendChild(v);
      b.appendChild(el('span', 'pcl-why', x.verdict.why));
      b.addEventListener('click', function () { openCall(x.id, 'l'); });
      li.appendChild(b);
      if (isOpen(x.id, 'l')) li.appendChild(detail(x.id));
      ul.appendChild(li);
    });
    c.appendChild(ul);
    var lb = moreButton(d.lab.calls, 'lab', 'lab calls');
    if (lb) c.appendChild(lb);
    return c;
  }

  /* A lab call takes a minute or so: looked for every 5 s until it is in the list, for up to 3 minutes. */
  function watchLab(before, n) {
    if (n > 36 || !S.open) return;
    setTimeout(function () {
      load().then(function () {
        var d = S.data;
        var done = d && d.lab.calls.length > before && d.lab.calls[0].ended_at;
        if (!done) watchLab(before, n + 1);
      });
    }, 5000);
  }

  function field(label, name, value, hint, attrs) {
    var w = el('label', 'pcl-field');
    w.appendChild(el('span', '', label));
    var i = el(attrs && attrs.area ? 'textarea' : 'input');
    i.name = name;
    if (!(attrs && attrs.area)) i.type = (attrs && attrs.type) || 'text';
    i.value = S.typed && name in S.typed ? S.typed[name] : (value == null ? '' : value);
    if (attrs && attrs.placeholder) i.placeholder = attrs.placeholder;
    i.disabled = !S.data.admin;
    i.addEventListener('input', function () { S.typed = S.typed || {}; S.typed[name] = i.value; });
    w.appendChild(i);
    if (hint) w.appendChild(el('span', 'pcl-help', hint));
    return w;
  }

  function setupCard(d) {
    var s = d.setup;
    var c = card('Setup');
    var f = el('form', 'pcl-form');
    f.appendChild(field('Your own numbers', 'owner_numbers', (s.owner_numbers || []).join(', '), 'A call from one of these is you.', { placeholder: '+1 415 555 0100' }));
    f.appendChild(field('Hand calls over to', 'transfer_to', s.transfer_to, 'Your mobile, for urgent calls (the next milestone).', { placeholder: '+1 415 555 0100', type: 'tel' }));
    f.appendChild(field('What Rouh says first', 'greeting', s.greeting, 'Empty is: Hello, this is Rouh, your AI assistant. {owner} is your name.', { area: true }));
    var keep = el('label', 'pcl-field');
    keep.appendChild(el('span', '', 'What is kept of a call'));
    var sel = el('select'); sel.name = 'keep'; sel.disabled = !d.admin;
    var keepNow = S.typed && 'keep' in S.typed ? S.typed.keep : s.keep;
    Object.keys(s.keeps).forEach(function (k) { var o = el('option', '', s.keeps[k]); o.value = k; if (k === keepNow) o.selected = true; sel.appendChild(o); });
    sel.addEventListener('change', function () { S.typed = S.typed || {}; S.typed.keep = sel.value; });
    keep.appendChild(sel);
    f.appendChild(keep);
    f.appendChild(field('Kept for, in days', 'keep_days', s.keep_days, '', { type: 'number' }));
    f.appendChild(field('The lab’s test number', 'test_number', s.test_number, 'A second number in the same account, that calls Rouh’s in the lab.', { placeholder: '+1 415 555 0199', type: 'tel' }));
    if (d.admin) {
      var save = button('Save', '', function () {
        var body = {};
        Array.prototype.forEach.call(f.elements, function (x) { if (x.name) body[x.name] = x.value; });
        post('/api/settings/calls/setup', body, 'setup');
      });
      save.dataset.help = 's6-calls-save';
      f.appendChild(save);
    }
    f.addEventListener('submit', function (e) { e.preventDefault(); });
    c.appendChild(f);
    note(c, 'setup');
    if (!d.admin) c.appendChild(el('p', 'pcl-help', 'Only an administrator of this Rouh changes these.'));
    var keys = el('p', 'pcl-help');
    keys.appendChild(document.createTextNode('Twilio\u2019s Account SID and Auth Token are ' + (d.keys_set ? 'kept' : 'not set yet') + ' on the '));
    var ka = el('a', 'pcl-link', 'Keys page'); ka.href = d.keys_page; keys.appendChild(ka);
    keys.appendChild(document.createTextNode(', never typed here.'));
    c.appendChild(keys);
    var hooks = el('div', 'pcl-hooks');
    hooks.appendChild(el('h5', 'pcl-sub', 'Addresses a vendor is given'));
    hooks.appendChild(el('p', 'pcl-help', 'Wiring a number puts the first two on it by itself. The brain address is for the vendors that ask the OpenAI way.'));
    hooks.appendChild(copyRow('A call comes in', d.hooks.voice));
    hooks.appendChild(copyRow('A call changes', d.hooks.status));
    hooks.appendChild(copyRow('Rouh’s brain', d.hooks.brain));
    c.appendChild(hooks);
    return c;
  }

  function draw() {
    var root = $('callsBody');
    if (!root) return;
    var d = S.data;
    root.textContent = '';
    if (!d) { root.appendChild(el('p', 'pcl-help', S.error || 'Reading the phone line…')); return; }
    var page = el('div', 'pcl-page');
    if (S.error && !S.at) { var e = el('p', 'pcl-error', S.error); e.setAttribute('role', 'alert'); page.appendChild(e); }
    /* Who called comes first once the line is answering and well: the line's card then follows the
       calls. A line that needs something (no keys, no number, answering off, a failed check) stays on
       top, where its next step is (trial problem 11554). */
    var lineFine = /\bgood\b/.test(headline(d).pill.className) && (d.messages.length || d.calls.length);
    if (!lineFine) page.appendChild(lineCard(d));
    page.appendChild(messagesCard(d));
    page.appendChild(callsCard(d));
    if (lineFine) page.appendChild(lineCard(d));
    page.appendChild(vendorsCard(d));
    page.appendChild(labCard(d));
    page.appendChild(setupCard(d));
    root.appendChild(page);
  }

  window.RouhCalls = {
    /* `callId` is the call the address opens (`/anatomy/connections/calls/<call id>`, as a notice
       links it), or nothing. */
    shown: function (callId) {
      S.open = true;
      var m = /[?&]call=(pc_[0-9a-f]+)/.exec(location.search || '');
      var want = /^pc_[0-9a-f]{20}$/.test(String(callId || '')) ? String(callId) : m ? m[1] : '';
      if (want) S.openCall = '';
      load().then(function () {
        if (!want || !S.data) return;
        var id = want, d = S.data;
        var where = d.lab.calls.some(function (x) { return x.id === id; }) ? 'l' :
          d.messages.some(function (x) { return x.id === id; }) ? 'm' : 'c';
        var list = where === 'l' ? d.lab.calls : where === 'm' ? d.messages : d.calls;
        var key = where === 'l' ? 'lab' : where === 'm' ? 'messages' : 'calls';
        var at = list.map(function (x) { return x.id; }).indexOf(id);
        if (at >= FIRST[key]) S.more[key] = true;
        openCall(id, where);
        setTimeout(function () {
          var n = document.querySelector('[data-call="' + id + '"]');
          if (n && n.scrollIntoView) n.scrollIntoView({ block: 'start' });
        }, 50);
      });
    },
    hidden: function () { S.open = false; },
  };
})();
