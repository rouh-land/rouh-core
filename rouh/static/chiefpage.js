/* Settings, Behaviour, Mini Me, at /anatomy/behaviour/mini-me (`rouh/chief_of_staff.py`, `rouh/chief_score.py`,
   `rouh/web/chief_of_staff.py`): how good the drafts of the owner's next message are, how one is made and at which
   step they fail, when Rouh drafts, whether and from which confidence it may send, what that confidence rests on, real cases to open, the numbers behind it, what it
   believes about their taste, and how the score is worked out. Every number is counted by the server over the same
   newest hundred replies, and nothing is drawn that is not measured.

   Drawn into `#chiefBody` from `/api/settings/chief-of-staff`. Settings tells it when it shows and when it is left
   (`settingsPages` in app/runs.js). */
(function () {
  'use strict';

  var ROUTE = '/api/settings/chief-of-staff';
  var P = { open: false, data: null, error: '', seq: 0, more: false, did: '', step: '', list: 0, opened: {}, how: false, about: '', go: false };

  var DID = { sent: 'Sent as it was', loved: 'Loved and sent', edited: 'Edited, then sent', picked: 'Took another choice',
              own: 'Wrote your own', feedback: 'Gave feedback instead', auto: 'Sent for you, and wrong', nothing: 'No answer needed' };
  var MOMENT = { work: 'Work reported back', talk: 'Discussions', quick: 'Quick answers' };
  var OF = { both: 'in both', half: 'half there', his: 'only you', draft: 'only the draft', file: 'only your file could tell, not counted' };
  /** The steps of making a draft, each with how it fails, what is done about it now and what could help. */
  var STEPS = [
    { key: 'saw', name: 'Looks', what: 'Reads what you said in the chat and Rouh’s answer. When work reports back, it also uses the result.',
      miss: 'did not see it', now: 'It reads the last nine turns of the chat. Finished work it opens and uses for up to 11 minutes.',
      next: 'Reading further back, and trying results that come as an answer too.' },
    { key: 'idea', name: 'Thinks', what: 'Looks for what is broken, feels off, would please you, follows next, or is the wrong thing to do.',
      miss: 'never had the idea', now: 'It has to try all five before it writes, and sees your last corrections.',
      next: 'Learning from your past chats which ideas you usually have. Rouh asks you before it reads them.' },
    { key: 'choice', name: 'Chooses', what: 'Keeps the few points you would care about and drops the rest. With nothing left and nothing waiting on you, it says so instead.',
      miss: 'had it and dropped it', now: 'Your last corrections stand in front of it, your feedback first.',
      next: 'Learning from your past chats what you let pass. Rouh asks you before it reads them.' },
    { key: 'words', name: 'Writes', what: 'Says it the way you write.', miss: 'put it badly',
      now: 'It copies the length and tone of your own messages in the same chat.', next: 'More of your edits to copy from.' }];
  var CHEVRON = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"' +
    ' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  function add(node) {
    for (var i = 1; i < arguments.length; i++) if (arguments[i]) node.appendChild(arguments[i]);
    return node;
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
  function press(cls, text, f) {
    var b = el('button', cls, text);
    b.type = 'button';
    b.addEventListener('click', f);
    return b;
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
    ask(ROUTE).then(function (d) { if (seq === P.seq) { P.data = d; P.did = P.step = ''; P.error = ''; draw(); } },
                    function (e) { if (seq === P.seq) { P.error = e.message; draw(); } });
  }

  /** Shown at once and saved; put back, with why, when it could not be. `focus` finds the same control again. */
  function save(change, apply, undo, focus) {
    var seq = ++P.seq;
    apply(P.data);
    P.error = '';
    draw(focus);
    ask(ROUTE, change).catch(function (e) {
      if (seq !== P.seq) return;
      undo(P.data);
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
    var page = add(body, el('div', 'mini-page')).lastChild;
    if (P.error) {
      var say = el('p', 'hb-say bad', P.error);
      say.setAttribute('role', 'alert');
      page.appendChild(say);
    }
    var d = P.data;
    if (!d) return;
    add(page, hero(d), choices(d), sending(d), rests(d), machine(d), replies(d), d.accuracy.n || d.nothing.n ? numbers(d) : null, learned(d), how(d));
    if (P.go) {
      P.go = false;
      $('miniSure').scrollIntoView({ block: 'start' });
    }
    if (focus) {
      var at = body.querySelector(focus);
      if (at) at.focus({ preventScroll: true });
    }
  }

  function card(title, cls) {
    var s = el('section', 'setting-card mini-card' + (cls ? ' ' + cls : ''));
    if (title) s.appendChild(el('h4', '', title));
    return s;
  }
  function help(text) { return el('p', 'settings-help', text); }
  function band(s) { return s == null ? '' : s < 50 ? 'mm-red' : s < 70 ? 'mm-orange' : s < 90 ? 'mm-blue' : 'mm-green'; }
  function ring(score, size) { return window.RouhRing ? window.RouhRing(score, size) : el('span', '', score == null ? '–' : score + '%'); }

  function bar(name, n, score, note) {
    var b = el('div', 'mini-bar ' + band(score)), l = el('span', '', name + ' ');
    b.style.setProperty('--w', (score || 0) + '%');
    add(l, el('em', '', n + (note || '')));
    return add(b, l, el('b', '', score == null ? '–' : score + '%'), el('i'));
  }

  function hero(d) {
    var s = card('', 'mini-hero'), side = el('div'), a = d.accuracy, big = ring(a.score, 'big');
    big.setAttribute('role', 'img');
    big.setAttribute('aria-label', a.score == null ? 'No score yet' : 'Accuracy ' + a.score + '%');
    add(s, big, side);
    if (!a.n) {
      return add(s, add(side, el('h4', '', 'No score yet'),
        help('Once you reply to a draft, a separate judge compares the two, and the number starts here.'))) && s;
    }
    var took = d.did.filter(function (x) { return x.key !== 'own' && x.key !== 'feedback' && x.key !== 'auto'; });
    var n = took.reduce(function (t, x) { return t + x.n; }, 0);
    var mean = n ? Math.round(took.reduce(function (t, x) { return t + x.n * (x.score || 0); }, 0) / n) : null;
    var own = d.did.filter(function (x) { return x.key === 'own'; })[0], back = d.did.filter(function (x) { return x.key === 'feedback' || x.key === 'auto'; });
    // Feedback instead of an answer, and a message it sent that you then said was wrong: together, so the parts add up.
    var told = back.reduce(function (t, x) { return t + x.n; }, 0);
    var toldMean = told ? Math.round(back.reduce(function (t, x) { return t + x.n * (x.score || 0); }, 0) / told) : null;
    add(side, el('h4', '', 'How closely Rouh\u2019s drafts matched what you really said'),
      help(a.n < a.of ? 'Over ' + (a.n === 1 ? 'one reply' : a.n + ' replies') + ' so far. It will jump about until there are ' + a.of + '.'
        : 'Over your last ' + a.of + ' replies.'),
      n ? bar('Match when you sent or changed the draft', n, mean, n === 1 ? ' reply' : ' replies') : null,
      own.n ? bar('Match when you wrote your own', own.n, own.score, own.n === 1 ? ' reply' : ' replies') : null,
      told ? bar('Match when you gave feedback or said it was wrong', told, toldMean, told === 1 ? ' time' : ' times') : null);
    return s;
  }

  function machine(d) {
    var s = card('How a draft is made'), k = d.steps, ol = el('ol', 'mini-steps');
    var most = Math.max.apply(null, STEPS.map(function (x) { return k[x.key]; }));
    var sum = STEPS.reduce(function (n, x) { return n + k[x.key]; }, 0);
    var top = STEPS.filter(function (x) { return k[x.key] === most; });
    var weak = sum >= 5 && top.length === 1 ? top[0] : null;
    if (d.accuracy.n) {
      var where = [];
      if (sum) where.push(sum + ' at one of these steps');
      if (k.other) where.push(k.other + ' where you spoke of something nobody could have known');
      if (k.none) where.push(k.none + ' where no one step was at fault');
      if (k.unread) where.push(k.unread + ' not looked at yet');
      s.appendChild(help('Of ' + (d.accuracy.n === 1 ? 'one draft, ' : d.accuracy.n + ' drafts, ') + k.misses + ' missed something' +
        (where.length ? ': ' + where.join(', ') : '') + '.'));
    }
    STEPS.forEach(function (x, i) {
      var li = el('li', 'mini-step' + (x === weak ? ' mini-weak' : ''));
      add(li, add(el('h5'), el('small', '', i + 1), el('span', '', x.name), x === weak ? el('em', '', 'Weakest') : null), help(x.what),
        sum ? add(el('div', 'mini-miss'), el('b', '', k[x.key]), el('span', '', x.miss)) : null);
      ol.appendChild(li);
    });
    s.appendChild(ol);
    if (weak) {
      add(s, add(el('dl', 'mini-better'), el('dt', '', 'Done now'), el('dd', '', weak.now), el('dt', '', 'Could help'), el('dd', '', weak.next)),
        press('cos-lnk mini-see', most === 1 ? 'See the one it missed' : 'See the ' + most + ' it missed', function () {
          filter('', weak.key, function () {
            var at = $('miniReplies');
            if (at) at.scrollIntoView({ block: 'start' });
          });
        }));
    } else if (sum) s.appendChild(help('Too few misses to say which step is weakest.'));
    return s;
  }

  function pick(name, words, at, label, off, change) {
    var f = el('fieldset', 'cos-pick');
    f.setAttribute('aria-label', label);
    f.disabled = !!off;
    words.forEach(function (text, i) {
      var l = el('label'), r = el('input');
      r.type = 'radio';
      r.name = name;
      r.value = String(i);
      r.checked = i === at;
      r.addEventListener('change', function () { change(i, 'input[name="' + name + '"][value="' + i + '"]'); });
      f.appendChild(add(l, r, el('span', '', text)));
    });
    return f;
  }

  /** What the settings of it were, and how they are put back when they could not be saved. */
  function undoOf(d) {
    var was = { on: d.on, when: d.when, auto: d.auto, bar: d.bar };
    return function (x) { x.on = was.on; x.when = was.when; x.auto = was.auto; x.bar = was.bar; };
  }

  function choices(d) {
    var s = card('Draft my next message'), back = undoOf(d);
    add(s, pick('cosWhen', ['After every answer', 'Only when work reports back', 'Off'], !d.on ? 2 : d.when === 'work' ? 1 : 0, 'When to draft', false,
      function (i, focus) {
        var when = i === 1 ? 'work' : 'always';
        save(i === 2 ? { on: false } : { when: when }, function (x) { x.on = i !== 2; if (x.on) x.when = when; }, back, focus);
      }));
    if (d.on && d.why_not) add(s, el('p', '', 'No new drafts now. ' + d.why_not), link('Sign in with Claude', '/anatomy/connections/keys'));
    return s;
  }

  /** What it would have done at this bar with the drafts so far. */
  function would(d) {
    var got = { same: 0, changed: 0, left: 0 }, n = 0;
    d.sure.would.forEach(function (w) { if (w[0] >= d.bar) { got[w[1]] += 1; n += 1; } });
    var all = d.sure.drafts, of = all === 1 ? 'your one draft so far' : 'your last ' + all + ' drafts';
    if (!all) return 'There are no drafts yet to say what it would have sent.';
    if (!n) return all === 1 ? 'It would not have sent your one draft so far.' : 'It would have sent none of ' + of + '.';
    var parts = [got.same ? 'You sent ' + got.same + ' of those just as written' : '', got.changed ? 'changed or replaced ' + got.changed : '',
      got.left ? 'left ' + got.left + ' alone' : ''].filter(Boolean).join(', ');
    return 'It would have sent ' + n + ' of ' + of + '. ' + (got.same ? parts : 'You ' + parts) + '.';
  }

  /** Sending for them: off until they switch it on, and from which confidence. */
  function sending(d) {
    var s = card(''), title = 'Send for me when it is sure enough', back = undoOf(d);
    var on = press('mini-switch', '', function () {
      save({ auto: !d.auto }, function (x) { x.auto = !x.auto; }, back, '.mini-switch');
    });
    on.setAttribute('role', 'switch');
    on.setAttribute('aria-checked', String(!!d.auto));
    on.setAttribute('aria-label', title);
    on.disabled = !d.on;
    var set = el('div', 'mini-sure'), l = el('label', '', 'Sure enough is'), out = el('output'), r = el('input'), says = el('p');
    r.id = 'miniBar';
    l.htmlFor = r.id;
    r.type = 'range';
    r.min = 0;
    r.max = 100;
    r.value = d.bar;
    var tell = function () {
      set.style.setProperty('--b', d.bar + '%');
      out.textContent = d.bar + '%';
      r.setAttribute('aria-valuetext', d.bar + '%');
      says.textContent = would(d);
    };
    r.addEventListener('input', function () {
      d.bar = Math.max(50, Math.min(99, Number(r.value)));
      r.value = d.bar;
      tell();
    });
    r.addEventListener('change', function () { save({ bar: d.bar }, function () {}, back, '#miniBar'); });
    tell();
    return add(s, add(el('div', 'mini-head'), el('h4', '', title), on), add(set, add(l, out), r), says,
      help('You see it for ten seconds first, and one press or one letter stops it. At most three in a row without a word from you. ' +
        'Money, sending to others, access, deleting and decisions always wait for you.'),
      d.sent_for ? el('p', '', 'Sent for you so far: ' + d.sent_for) : null);
  }

  /** What the second circle's number comes from. */
  function rests(d) {
    var s = card('What the confidence rests on'), dl = el('dl', 'mini-rest'), c = d.sure;
    s.id = 'miniSure';
    if (P.about) s.appendChild(el('p', '', 'The draft you came from: ' + P.about + '.'));
    var name = { chat: 'Messages in chats', work: 'Messages about finished work', nothing: 'No answer needed' };
    s.appendChild(help('How often you sent drafts like it exactly as written. Under ' + c.enough + ' of a kind it stays red.'));
    c.rests.forEach(function (x) {
      if (x.n) dl.appendChild(add(el('div'), el('dt', '', name[x.key]), el('dd', '', x.right + ' of ' + x.n + (x.key === 'nothing' ? ' were right' : ' unchanged'))));
    });
    return dl.childNodes.length ? add(s, dl) : s;
  }

  /* ---- the cases ---- */

  function filter(did, step, then) {
    var seq = ++P.list;
    P.did = did;
    P.step = step;
    ask(ROUTE + '?cases=1&did=' + did + '&step=' + step).then(function (got) {
      if (seq !== P.list || !P.data) return;
      P.data.cases = got;
      P.error = '';
      redrawReplies();
      if (then) then();
    }, function (e) { P.error = e.message; draw(); });
  }

  function redrawReplies() {
    var at = $('miniReplies');
    if (!at || !at.parentNode) return;
    var held = document.activeElement && at.contains(document.activeElement) ? document.activeElement.id : '';
    at.parentNode.replaceChild(replies(P.data), at);
    if (held && $(held)) $(held).focus({ preventScroll: true });
  }

  function replies(d) {
    var s = card('Drafts and what you really said');
    s.id = 'miniReplies';
    if (!d.accuracy.n && !d.nothing.n) return add(s, help('Each one is kept here once you reply.'));
    var f = el('div', 'mini-filters');
    [['did', 'What you did', DID], ['step', 'Where it failed', { saw: 'Did not see it', idea: 'Never had the idea', choice: 'Had it and dropped it', words: 'Put it badly' }]]
      .forEach(function (q) {
        var pickOne = el('select');
        pickOne.id = 'mini-' + q[0];
        add(pickOne, new Option('All', ''));
        Object.keys(q[2]).forEach(function (o) { add(pickOne, new Option(q[2][o], o)); });
        pickOne.value = P[q[0]];
        pickOne.addEventListener('change', function () {
          filter(q[0] === 'did' ? pickOne.value : P.did, q[0] === 'step' ? pickOne.value : P.step);
        });
        f.appendChild(add(el('label', '', q[1]), pickOne));
      });
    s.appendChild(f);
    var list = el('div');
    d.cases.rows.forEach(function (c) { list.appendChild(one(c)); });
    if (!d.cases.rows.length) list.appendChild(help('None like that.'));
    s.appendChild(list);
    if (d.cases.more) {
      var more = press('ctl cos-more mini-older', 'Show older', function () {
        more.disabled = true;
        var seq = P.list;
        ask(ROUTE + '?cases=1&did=' + P.did + '&step=' + P.step + '&before=' + d.cases.rows[d.cases.rows.length - 1].id).then(function (got) {
          if (seq !== P.list) return;
          got.rows.forEach(function (c) { list.appendChild(one(c)); });
          d.cases = { rows: d.cases.rows.concat(got.rows), more: got.more };
          if (got.more) more.disabled = false; else more.remove();
        }, function (e) { P.error = e.message; draw(); });
      });
      s.appendChild(more);
    }
    return s;
  }

  function when(at) {
    var then = new Date(at * 1000), today = new Date();
    var clock = then.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    return (then.toDateString() === today.toDateString() ? clock
      : then.toLocaleDateString([], { day: 'numeric', month: 'short' }) + ', ' + clock).replace(/ /g, ' ');
  }

  function one(c) {
    var x = el('details', 'mini-case'), s = el('summary'), t = el('span'), body = el('div', 'mini-in');
    t.style.minWidth = '0';
    add(t, el('span', 'mini-one', c.said || (c.right ? 'You said it was correct' : '')), el('span', 'mini-one', [DID[c.did], when(c.at), c.title].filter(Boolean).join(' · ')));
    add(s, ring(c.score, 'small'), t);
    s.insertAdjacentHTML('beforeend', CHEVRON);
    add(x, s, body);
    var fill = function () {
      if (P.opened[c.id]) { inside(body, P.opened[c.id]); return; }
      ask(ROUTE + '?case=' + c.id).then(function (got) { P.opened[c.id] = got; inside(body, got); },
        function (e) { body.textContent = e.message; });
    };
    x.addEventListener('toggle', function () { if (x.open && !body.childNodes.length) fill(); });
    return x;
  }

  function inside(body, c) {
    body.textContent = '';
    var part = function (title, words, node) {
      if (!words && !node) return;
      var s = add(el('section'), el('h5', '', title));
      if (node) { body.appendChild(add(s, node)); return; }
      var q = el('div', 'mini-q', words);
      s.appendChild(q);
      if (words.length > 420 || words.split('\n').length > 6) {
        q.className = 'mini-q mini-cut';
        var all = press('cos-lnk mini-all', 'Show all', function () { q.className = 'mini-q'; all.remove(); });
        s.appendChild(all);
      }
      body.appendChild(s);
    };
    part('Rouh said', c.shown.replace(/\*\*/g, '').replace(/^#+ /gm, ''));
    if (!c.nothing) part('The draft', c.draft);
    if (c.said !== c.draft) part('You said', c.said);
    if (c.right) part('You pressed', 'Correct');
    var took = c.took.map(function (i) { return c.others[i]; }).filter(Boolean);
    if (took.length) part(c.adds ? 'What you added from beside it' : 'The choice you took instead', took.join('\n'));
    if (c.late) part('When it came', c.added ? 'You were already writing, and added it to your words.' : 'You were already writing, and sent your words without it.');
    part('With it', (c.files || []).join('\n'));
    part('Your feedback', c.feedback);
    if (c.points.length) {
      var ul = el('ul', 'mini-points');
      c.points.forEach(function (p) { ul.appendChild(add(el('li', '', p.text + ' '), el('small', '', OF[p.of] || ''))); });
      part('Point by point', '', ul);
    }
    var step = STEPS.filter(function (x) { return x.key === c.missed; })[0];
    if (c.score < 90) part('Where it failed', c.missed_why ? (step ? step.name + ': ' : '') + c.missed_why : c.why);
    if (c.chat) body.appendChild(link('Open the chat', '/chat/' + encodeURIComponent(c.chat)));
  }

  /* ---- the numbers ---- */

  function numbers(d) {
    var s = card('The numbers behind it'), t = el('div', 'mini-tables');
    var a = add(el('div', 'mini-half'), el('h5', '', 'What you did with it')), b = add(el('div', 'mini-half'), el('h5', '', 'What it answered'));
    d.did.forEach(function (x) { if (x.n) a.appendChild(bar(DID[x.key], x.n, x.score)); });
    d.moments.forEach(function (x) { if (x.n) b.appendChild(bar(MOMENT[x.key], x.n, x.score)); });
    var not = [d.ignored ? d.ignored + ' you never answered' : '', d.before ? d.before + ' where you were faster than the draft' : '',
      d.files.alone ? d.files.alone + ' only about a file' : ''].filter(Boolean);
    var l = d.late, late = l.missed + l.added;
    var came = [l.passed ? l.passed + (l.passed === 1 ? ' was' : ' were') + ' there before you began, and you wrote your own' : '',
      late ? late + ' came while you were writing: ' + l.added + ' added, ' + l.missed + ' not added' : ''].filter(Boolean);
    if (came.length) a.appendChild(help('Drafts: ' + came.join('. ') + '.'));
    if (not.length) a.appendChild(help('Not counted: ' + not.join(', ') + '.'));
    if (d.accuracy.n) s.appendChild(add(t, a, b));
    if (d.nothing.n) s.appendChild(nothing(d.nothing));
    if (d.files.points) {
      add(s, add(el('div', 'mini-set mini-files'), el('h5', '', 'What only your files could tell'),
        help((d.files.points === 1 ? 'One point in one reply' : d.files.points + ' points in ' + (d.files.replies === 1 ? 'one reply' : d.files.replies + ' replies')) +
          ' came from a file the draft could not see, so the score leaves ' + (d.files.points === 1 ? 'it' : 'them') + ' out.')));
    }
    if (!d.accuracy.n) return s;
    var over = add(el('div', 'mini-set'), el('h5', '', 'Over time'));
    if (d.trend) {
      var g = el('div', 'mini-trend');
      g.setAttribute('role', 'img');
      g.setAttribute('aria-label', 'Accuracy, ten replies a bar, oldest first: ' + d.trend.join(', '));
      d.trend.forEach(function (n) {
        var x = el('div', band(n));
        x.style.setProperty('--h', n);
        g.appendChild(add(x, el('span', '', n), el('i')));
      });
      add(over, g, help('Ten replies a bar, newest on the right.'));
    } else over.appendChild(help('Drawn once ' + d.trend_needs + ' replies are scored. ' + d.accuracy.n + (d.accuracy.n === 1 ? ' is.' : ' are.')));
    return add(s, over);
  }

  /** The times it said there was nothing to do: a kind of its own, in no other number here. */
  function nothing(k) {
    return add(el('div', 'mini-set mini-nothing'), el('h5', '', 'When it said no answer was needed'),
      bar('It was right', k.right + ' of ' + k.n, k.score),
      help('Kept apart, so it does not change the number at the top.'));
  }

  function learned(d) {
    var s = card('What it believes about your taste');
    if (!d.notes.length) {
      return add(s, help('Nothing yet. What you change, write yourself or say in feedback is noted here and used in the next drafts.'));
    }
    var ul = el('ul', 'cos-notes');
    d.notes.forEach(function (n) { ul.appendChild(note(n)); });
    s.appendChild(ul);
    if (d.more) {
      var more = press('ctl cos-more mini-notes', 'Show older', function () {
        P.more = true;
        more.disabled = true;
        ask(ROUTE + '?before=' + d.notes[d.notes.length - 1].id).then(function (got) {
          d.notes = d.notes.concat(got.notes);
          d.more = got.more;
          P.more = false;
          draw();
        }, function (e) { P.more = false; P.error = e.message; draw(); });
      });
      more.disabled = P.more;
      s.appendChild(more);
    }
    return s;
  }

  function note(n) {
    var li = el('li', n.wrong ? 'cos-wrong' : '');
    li.appendChild(el('p', 'cos-note', n.text));
    if (n.quote && !n.wrong) li.appendChild(el('p', 'cos-quote', '“' + n.quote + '”'));
    var foot = el('div', 'cos-foot');
    if (n.chat) foot.appendChild(link(n.title || 'The chat', '/chat/' + encodeURIComponent(n.chat)));
    var turn = function (x) { x.notes.forEach(function (o) { if (o.id === n.id) o.wrong = !o.wrong; }); };
    var b = press('cos-mark', n.wrong ? 'Put it back' : 'This is wrong', function () {
      save({ note: n.id, wrong: !n.wrong }, turn, turn, '[data-note="' + n.id + '"]');
    });
    b.setAttribute('data-note', String(n.id));
    foot.appendChild(b);
    li.appendChild(foot);
    return li;
  }

  function how(d) {
    var x = el('details', 'setting-card mini-card mini-fold'), s = el('summary'), body = el('div'), m = d.measure;
    x.open = P.how;
    x.addEventListener('toggle', function () { P.how = x.open; });
    s.innerHTML = CHEVRON;
    s.appendChild(el('span', '', 'How the score is worked out'));
    ['The draft is written before your message exists. When you reply, a separate judge gets only the two messages and what they answer. It is not told which is yours, or how the draft was made.',
     'It lists the points in both. A point in both counts 1, one that is half there counts a half, one that only you or only the draft made counts 0. The score is the average over all of them.',
     'Sent or loved as it was is 100. Feedback that says the draft was wrong is 0. The ring is the average of your last ' + d.accuracy.of + ' replies.',
     'Only words are scored, so a file you attach changes nothing. A point you could make only because of that file is left out of the score and counted on its own above; anything the conversation already gave away still counts.',
     'When no answer is needed, it says so and drafts nothing. That has a number of its own, never part of the ring: Correct counts as right, and feedback that says it was wrong, or a message of yours about that same result, counts as a miss. Leaving it alone, or writing about something else, is not counted.',
     'Taking another choice from beside the draft, or adding one, is a kind of its own. It is still compared with the draft alone, so it rarely scores 100: the draft was not quite it. But the idea was there, so it counts as the wrong pick between ideas, never as an idea nobody had. The case shows which one you took.',
     'Sending as it was lifts the number easily, so your own messages are shown apart.',
     'Not counted: a message Mini Me sent by itself, unless you gave feedback on it or took it back, and drafts you never answered, and replies you sent before the draft was there. Nor a draft written again from your feedback: you had told it what to say.']
      .forEach(function (t) { body.appendChild(el('p', '', t)); });
    var day = new Date(m.since + 'T12:00:00').toLocaleDateString([], { day: 'numeric', month: 'long', year: 'numeric' });
    body.appendChild(help(m.version === '1' ? 'First version of the measure, ' + day + '. If it changes, this line says so and what it changes is scored again.'
      : 'Version ' + m.version + ' of the measure, since ' + day + '. ' + m.note + (m.again ? ' Still to be scored again: ' + m.again + '.' : '')));
    return add(x, s, body);
  }

  window.RouhChief = {
    shown: function () { if (P.open) return; P.open = true; draw(); read(); },
    hidden: function () { P.open = false; P.about = ''; },
    /** Pressed on a draft's own circle: the page opens at what that number comes from, with the number said there. */
    about: function (said) { P.about = said; P.go = true; if (P.open && P.data) draw(); }
  };
})();
