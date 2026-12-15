/* Built for you, in Evolution, at `/evolution/built` and `/evolution/built/YYYY-MM` (`rouh/web/builtforyou.py`).

   Petar, 1 December 2026 (task 197, step 197-09, item 14): "A monthly 'what I built for you' page that an
   owner can share in one tap, with their yes." One month of what Rouh built for its owner: one thing a
   request, in their words, beside what was built; the nightly run's as built overnight. Share this month
   opens a review of exactly what goes public; Share N on rouh.land is the yes. Designed in
   `designs/built-for-you/` (one direction, a-month). `window.RouhBuiltForYou` is what `evolutionpage.js`
   mounts. */
(function () {
  'use strict';

  var API = '/api/evolution/built';
  var S = { root: null, host: null, month: '', data: null, error: '', filter: 'all', busy: false,
            picked: {}, editing: '', phase: 'review', reviewError: '', page: '', dlg: null, seq: 0, current: '' };

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (text != null) { n.textContent = String(text); }
    return n;
  }
  /* `help` names its hold-for-help entry (`rouh/hold_help.json`): `bfy-btn` is every button's class here. */
  function button(cls, text, onclick, help) {
    var b = el('button', cls, text);
    b.type = 'button';
    if (onclick) { b.addEventListener('click', onclick); }
    if (help) { b.dataset.help = help; }
    return b;
  }
  function svg(paths) {
    var ns = 'http://www.w3.org/2000/svg';
    var s = document.createElementNS(ns, 'svg');
    s.setAttribute('viewBox', '0 0 24 24');
    s.setAttribute('aria-hidden', 'true');
    paths.forEach(function (d) { var p = document.createElementNS(ns, 'path'); p.setAttribute('d', d); s.appendChild(p); });
    return s;
  }
  function call(body, month) {
    var init = { credentials: 'same-origin', cache: 'no-store' };
    var url = API;
    if (body) { init.method = 'POST'; init.headers = { 'Content-Type': 'application/json' }; init.body = JSON.stringify(body); }
    else if (month) { url += '?month=' + encodeURIComponent(month); }
    return fetch(url, init).then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      return r.json().catch(function () { return null; }).then(function (j) {
        if (!r.ok || !j) { throw new Error((j && j.error) || 'Rouh could not do that just now.'); }
        return j;
      });
    });
  }
  function go(href) { if (S.host && S.host.go) { S.host.go(href); } else { location.href = href; } }
  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }
  function monthWord() { return S.data ? S.data.name.split(' ')[0] : ''; }
  var toastTimer = 0;
  function toast(text) {
    var t = document.getElementById('bfyToast');
    if (!t) { t = el('div', 'bfy-toast'); t.id = 'bfyToast'; t.setAttribute('role', 'status'); t.setAttribute('aria-live', 'polite'); document.body.appendChild(t); }
    t.textContent = text;
    t.classList.add('on');
    clearTimeout(toastTimer);
    toastTimer = window.setTimeout(function () { t.classList.remove('on'); }, 2200);
  }
  function copy(text) {
    var done = function () { toast('Link copied'); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { window.prompt('Copy the link', text); });
    } else { window.prompt('Copy the link', text); }
  }

  function load() {
    var seq = ++S.seq;
    return call(null, S.month).then(function (j) {
      if (seq !== S.seq || !j) { return; }
      S.data = j; S.error = ''; S.month = j.month;
      fresh();
      draw();
    }, function (e) { if (seq === S.seq) { S.error = String((e && e.message) || e); draw(); } });
  }
  function took(j) { S.data = j; S.month = j.month; draw(); if (S.dlg && S.dlg.open) { drawReview(); } }
  /* What the review starts with: what is public now when the month is shared, else every thing with
     nothing flagged, up to what rouh.land takes for a month. */
  function fresh() {
    var d = S.data, k = 0;
    S.picked = {};
    (d.entries || []).forEach(function (e) {
      var want = d.share.state === 'shared' ? e.shared : !e.flags.length;
      if (want && k < d.most) { S.picked[e.id] = true; k++; }
    });
  }
  function picks() { return (S.data.entries || []).filter(function (e) { return S.picked[e.id]; }).length; }
  function goMonth(month) {
    S.month = month; S.data = null; S.filter = 'all';
    if (S.host && S.host.moved) { S.host.moved('built', month === S.current ? '' : month, ''); }
    draw();
    load();
  }

  /* ---- the view ---- */
  function mark(kind) { var m = el('span', 'bfy-mk ' + (kind === 'overnight' ? 'night' : 'asked')); m.setAttribute('aria-hidden', 'true'); return m; }

  function draw() {
    var root = S.root;
    if (!root || !root.isConnected) { return; }
    root.textContent = '';
    var d = S.data;
    if (S.error) { root.appendChild(el('p', 'evo-error', S.error)); }
    if (!d) { if (!S.error) { root.appendChild(el('p', 'evo-loading', 'Reading what I built for you…')); } return; }
    if (!S.current && d.current) { S.current = d.month; }
    var bar = el('div', 'bfy-monthbar');
    var prev = button('bfy-icon', '', function () { goMonth(d.before); });
    prev.setAttribute('aria-label', 'The month before');
    prev.appendChild(svg(['M15 6l-6 6 6 6']));
    var next = button('bfy-icon', '', function () { if (d.after) { goMonth(d.after); } });
    next.setAttribute('aria-label', 'The month after');
    next.appendChild(svg(['M9 6l6 6-6 6']));
    next.disabled = !d.after;
    bar.appendChild(prev); bar.appendChild(el('strong', 'bfy-month', d.name)); bar.appendChild(next);
    root.appendChild(bar);
    var c = d.counts;
    if (!c.all) {
      var head0 = el('section', 'bfy-head');
      head0.appendChild(el('h2', '', 'Nothing built for you in ' + monthWord() + (d.current ? ' yet.' : '.')));
      root.appendChild(head0);
      var empty = el('div', 'bfy-empty');
      empty.appendChild(el('h3', '', 'Ask for something, and it shows here'));
      var p = el('p', '');
      p.appendChild(document.createTextNode('Say what you wish Rouh did, in a chat or by voice, such as '));
      p.appendChild(el('code', '', 'I wish you chased late invoices'));
      p.appendChild(document.createTextNode('. Rouh builds it into itself, and it lands here with your words.'));
      empty.appendChild(p);
      empty.appendChild(button('bfy-btn', 'See the month before', function () { goMonth(d.before); }, 'c-bfy-empty-before'));
      root.appendChild(empty);
      return;
    }
    var head = el('section', 'bfy-head');
    head.appendChild(el('h2', '', 'In ' + monthWord() + ' I built ' + plural(c.all, 'thing', 'things') + ' for you.'));
    head.appendChild(el('p', '', c.asked + ' you asked for, and ' + c.overnight + ' overnight while you slept.'));
    root.appendChild(head);
    root.appendChild(strip(d));
    root.appendChild(shareLine(d));
    var f = el('div', 'bfy-filter');
    f.setAttribute('role', 'group');
    f.setAttribute('aria-label', 'Show');
    [['all', 'All', c.all], ['asked', 'You asked', c.asked], ['overnight', 'Built overnight', c.overnight]].forEach(function (x) {
      var b = button('', x[1] + ' (' + x[2] + ')', function () { S.filter = x[0]; draw(); });
      b.setAttribute('aria-pressed', S.filter === x[0] ? 'true' : 'false');
      f.appendChild(b);
    });
    root.appendChild(f);
    weeks(d).forEach(function (wk) {
      var s = el('section', 'bfy-week');
      s.appendChild(el('h3', '', wk.label + ': ' + plural(wk.items.length, 'thing', 'things')));
      wk.items.forEach(function (e) { s.appendChild(entry(e)); });
      root.appendChild(s);
    });
    var foot = el('p', 'bfy-foot');
    foot.appendChild(document.createTextNode('What you share shows on your Rouh’s own page for the month, and in rouh.land’s weekly '));
    var a = el('a', '', 'What Rouhs built');
    a.href = d.weekly; a.target = '_blank'; a.rel = 'noopener';
    foot.appendChild(a);
    foot.appendChild(document.createTextNode('. Your name never does.'));
    root.appendChild(foot);
  }

  function strip(d) {
    var byDay = {};
    d.entries.forEach(function (e) { (byDay[e.day] = byDay[e.day] || []).push(e); });
    var sec = el('section', 'bfy-strip');
    var days = el('div', 'bfy-days');
    days.style.setProperty('--n', String(d.days));
    days.setAttribute('role', 'img');
    days.setAttribute('aria-label', 'Things built, by day: ' + plural(Object.keys(byDay).length, 'day', 'days') + ' with something built');
    var ticks = el('div', 'bfy-ticks');
    ticks.style.setProperty('--n', String(d.days));
    ticks.setAttribute('aria-hidden', 'true');
    var short = monthWord().slice(0, 3);
    for (var day = 1; day <= d.days; day++) {
      var list = (byDay[day] || []).slice().sort(function (a, b) { return a.kind === b.kind ? 0 : a.kind === 'asked' ? -1 : 1; });
      var col = el('div', 'bfy-day' + (day === d.today ? ' today' : ''));
      col.title = day + ' ' + monthWord() + ': ' + plural(list.length, 'thing', 'things');
      var room = list.length > 7 ? 6 : 7;
      list.slice(0, room).forEach(function (e) { col.appendChild(mark(e.kind)); });
      if (list.length > room) { col.appendChild(el('span', 'bfy-more', '+' + (list.length - room))); }
      days.appendChild(col);
      if ((day - 1) % 7 === 0) {
        var t = el('span', 'bfy-daytick', d.days - day < 4 ? String(day) : day + ' ' + short);
        t.style.gridColumn = day + ' / span ' + Math.min(7, d.days - day + 1);
        ticks.appendChild(t);
      }
    }
    sec.appendChild(days);
    sec.appendChild(ticks);
    var lg = el('div', 'bfy-legend');
    var a = el('span'); a.appendChild(mark('asked')); a.appendChild(document.createTextNode('You asked (' + d.counts.asked + ')'));
    var n = el('span'); n.appendChild(mark('overnight')); n.appendChild(document.createTextNode('Built overnight (' + d.counts.overnight + ')'));
    lg.appendChild(a); lg.appendChild(n);
    sec.appendChild(lg);
    return sec;
  }

  function shareLine(d) {
    var sh = el('section', 'bfy-share');
    sh.setAttribute('aria-label', 'Sharing this month');
    var p = el('p', '');
    var acts = el('div', 'bfy-acts');
    var s = d.share;
    if (!d.admin) {
      p.textContent = 'Only an administrator of this Rouh shares it.';
    } else if (!d.connected) {
      p.appendChild(el('strong', '', 'Sharing needs this Rouh connected to rouh.land. '));
      p.appendChild(document.createTextNode('Until then, nothing here leaves Rouh.'));
      acts.appendChild(button('bfy-btn primary', 'Connect to rouh.land', function () { go('/anatomy/your-rouh'); }, 'c-bfy-connect'));
    } else if (s.state === 'shared') {
      var when = s.at ? new Date(s.at * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : '';
      p.appendChild(el('strong', '', 'Shared on ' + when + ': ' + s.count + ' public on rouh.land.'));
      if (s.new_since) { p.appendChild(document.createTextNode(' ' + plural(s.new_since, 'new thing', 'new things') + ' since then, not shared.')); }
      acts.appendChild(button('bfy-btn primary', 'Copy link', function () { copy(s.page); }, 'c-bfy-copy'));
      acts.appendChild(button('bfy-btn', 'Update', openReview, 'c-bfy-update'));
      acts.appendChild(button('bfy-btn quiet', 'Take it down', function () {
        if (!window.confirm('Take ' + monthWord() + ' down from rouh.land? Its page and its things in the weekly page go.')) { return; }
        S.busy = true;
        call({ month: d.month, take_down: true }).then(function (j) { S.busy = false; took(j); toast(j.said || 'Taken down'); },
          function (e) { S.busy = false; S.error = String((e && e.message) || e); draw(); });
      }, 'c-bfy-take-down'));
    } else {
      p.appendChild(el('strong', '', s.state === 'down' ? 'Taken down. ' : 'Not shared. '));
      p.appendChild(document.createTextNode('Nothing here leaves Rouh until you say yes.'));
      acts.appendChild(button('bfy-btn primary', 'Share this month', openReview, 'c-bfy-share'));
    }
    sh.appendChild(p);
    if (acts.childNodes.length) { sh.appendChild(acts); }
    return sh;
  }

  /* Weeks from Monday to Sunday, newest first, inside the month. */
  function weeks(d) {
    var y = Number(d.month.slice(0, 4)), m = Number(d.month.slice(5)) - 1;
    var lead = (new Date(y, m, 1).getDay() + 6) % 7;
    var shown = d.entries.filter(function (e) { return S.filter === 'all' || e.kind === S.filter; });
    var out = [];
    shown.forEach(function (e) {
      var w = Math.floor((e.day - 1 + lead) / 7);
      if (!out.length || out[out.length - 1].w !== w) {
        var from = Math.max(1, w * 7 - lead + 1), to = Math.min(d.days, w * 7 - lead + 7);
        out.push({ w: w, items: [], label: (from === to ? from : from + ' to ' + to) + ' ' + monthWord() });
      }
      out[out.length - 1].items.push(e);
    });
    return out;
  }

  function entry(e) {
    var a = el('article', 'bfy-entry');
    var who = el('div', 'bfy-who');
    who.appendChild(mark(e.kind));
    who.appendChild(document.createTextNode(e.kind === 'asked' ? 'You asked' : 'Built overnight'));
    a.appendChild(who);
    a.appendChild(el('p', 'bfy-words' + (e.words ? '' : ' none'), e.words ? '“' + e.words + '”' : 'Nobody asked: the nightly run built it for you.'));
    var b = el('div', 'bfy-built');
    b.appendChild(el('span', 'bfy-lab', 'What I built'));
    b.appendChild(el('p', 'bfy-what', e.built));
    if (e.more && e.more.length) {
      var det = el('details', '');
      det.appendChild(el('summary', '', 'See all ' + (e.more.length + 1) + ' parts of it'));
      var ul = el('ul', '');
      e.more.forEach(function (x) { ul.appendChild(el('li', '', x)); });
      det.appendChild(ul);
      b.appendChild(det);
    }
    a.appendChild(b);
    var meta = el('div', 'bfy-meta');
    meta.appendChild(el('span', '', e.day + ' ' + monthWord()));
    (e.genes || []).forEach(function (g) { meta.appendChild(el('span', 'bfy-chip', g)); });
    if (e.shared) {
      var pub = el('span', 'bfy-pub');
      pub.appendChild(svg(['M5 12l4 4 10-10']));
      pub.appendChild(document.createTextNode('Shared'));
      meta.appendChild(pub);
    }
    if (e.run) {
      var open = el('a', '', 'Open the change');
      open.href = '/run/' + e.run;
      open.addEventListener('click', function (ev) { ev.preventDefault(); go('/run/' + e.run); });
      meta.appendChild(open);
    }
    a.appendChild(meta);
    return a;
  }

  /* ---- the review: exactly what goes public, and the yes ---- */
  function openReview() {
    if (!S.data) { return; }
    S.phase = 'review'; S.reviewError = ''; S.editing = '';
    fresh();
    if (!S.dlg) {
      S.dlg = el('dialog', 'bfy-dialog');
      S.dlg.setAttribute('aria-labelledby', 'bfyReviewTitle');
      S.dlg.addEventListener('close', function () { document.body.classList.remove('bfy-locked'); });
      document.body.appendChild(S.dlg);
    }
    drawReview();
    if (!S.dlg.open) { S.dlg.showModal(); document.body.classList.add('bfy-locked'); }
  }
  function closeReview() { if (S.dlg && S.dlg.open) { S.dlg.close(); } }

  function drawReview() {
    var dlg = S.dlg, d = S.data;
    if (!dlg) { return; }
    dlg.textContent = '';
    var box = el('div', 'bfy-dlg');
    var head = el('header', '');
    if (S.phase === 'done') {
      var h = el('h2', '', 'Shared'); h.id = 'bfyReviewTitle';
      head.appendChild(h);
      head.appendChild(el('p', '', plural(d.share.count, 'thing is', 'things are') + ' public now, on your Rouh’s page for ' + monthWord() + ' and in rouh.land’s weekly What Rouhs built.'));
      box.appendChild(head);
      var done = el('div', 'bfy-done');
      done.appendChild(el('p', 'bfy-addr', S.page));
      var acts = el('div', 'bfy-acts');
      acts.appendChild(button('bfy-btn primary', 'Copy link', function () { copy(S.page); }, 'c-bfy-copy'));
      var open = el('a', 'bfy-btn', 'Open it'); open.href = S.page; open.target = '_blank'; open.rel = 'noopener';
      acts.appendChild(open);
      var x = el('a', 'bfy-btn', 'Post on X');
      x.href = 'https://x.com/intent/post?text=' + encodeURIComponent('What my Rouh built for me in ' + d.name + ':') + '&url=' + encodeURIComponent(S.page);
      x.target = '_blank'; x.rel = 'noopener';
      acts.appendChild(x);
      done.appendChild(acts);
      box.appendChild(done);
      var foot0 = el('footer', '');
      var fa = el('div', 'bfy-acts end');
      fa.appendChild(button('bfy-btn', 'Done', closeReview, 'c-bfy-shared-done'));
      foot0.appendChild(fa);
      box.appendChild(foot0);
      dlg.appendChild(box);
      return;
    }
    var h2 = el('h2', '', 'Share ' + monthWord() + ' on rouh.land'); h2.id = 'bfyReviewTitle';
    head.appendChild(h2);
    head.appendChild(el('p', '', 'Anyone with the link can read what is ticked: your words and what I built.' +
      (d.rouh ? ' Your Rouh’s name, ' + d.rouh + ', shows;' : ' Your Rouh’s name shows;') + ' your name never does.'));
    box.appendChild(head);
    var list = el('div', 'bfy-list');
    var n = picks(), full = n >= d.most;
    d.entries.forEach(function (e) {
      var blocked = e.flags.some(function (f) { return f.level === 'block'; });
      var row = el('div', 'bfy-pick');
      var lab = el('label', 'bfy-tick');
      var cb = el('input');
      cb.type = 'checkbox';
      cb.checked = !!S.picked[e.id];
      cb.disabled = blocked || (full && !S.picked[e.id]) || S.busy;
      cb.setAttribute('aria-label', 'Share: ' + (e.words || e.built));
      cb.addEventListener('change', function () { S.picked[e.id] = cb.checked; drawReview(); });
      lab.appendChild(cb);
      row.appendChild(lab);
      var body = el('div', 'bfy-pbody');
      if (S.editing === e.id) {
        var fields = el('div', 'bfy-fields');
        var w = null;
        if (e.kind === 'asked') {
          var lw = el('label', '', 'Your words');
          w = el('textarea'); w.maxLength = 400; w.value = e.words;
          lw.appendChild(w); fields.appendChild(lw);
        } else {
          fields.appendChild(el('p', 'bfy-b', 'Built overnight: nobody asked, so there are no words of yours to change.'));
        }
        var lb = el('label', '', 'What I built');
        var bt = el('textarea'); bt.maxLength = 400; bt.value = e.built;
        lb.appendChild(bt); fields.appendChild(lb);
        body.appendChild(fields);
        body.appendChild(button('bfy-edit', 'Done', function () {
          var edit = { id: e.id, built: bt.value };
          if (w) { edit.words = w.value; }
          S.busy = true;
          call({ month: d.month, edit: edit }).then(function (j) {
            S.busy = false; S.editing = ''; S.data = j;
            var now = j.entries.filter(function (x) { return x.id === e.id; })[0];
            if (now && now.flags.length && S.picked[e.id] && now.flags.some(function (f) { return f.level === 'block'; })) { S.picked[e.id] = false; }
            draw(); drawReview();
          }, function (er) { S.busy = false; S.reviewError = String((er && er.message) || er); drawReview(); });
        }, 'c-bfy-edit-done'));
        if (w) { window.setTimeout(function () { w.focus(); }, 0); }
      } else {
        body.appendChild(el('p', 'bfy-w', e.words ? '“' + e.words + '”' : 'Built overnight, nobody asked'));
        body.appendChild(el('p', 'bfy-b', e.built));
        e.flags.forEach(function (f) {
          var fl = el('p', 'bfy-flag' + (f.level === 'block' ? ' block' : ''));
          fl.appendChild(svg(['M12 4l9 16H3z', 'M12 10v4M12 17v.5']));
          fl.appendChild(el('span', '', f.what + ': ' + f.found + (f.level === 'block'
            ? '. A secret never leaves Rouh: edit it out to share this one.' : '. Left out unless you tick it.')));
          body.appendChild(fl);
        });
        body.appendChild(button('bfy-edit', 'Edit', function () { S.editing = e.id; drawReview(); }, 'c-bfy-edit'));
      }
      row.appendChild(body);
      list.appendChild(row);
    });
    box.appendChild(list);
    var foot = el('footer', '');
    foot.appendChild(el('p', 'bfy-note', n + ' of ' + d.entries.length + ' ticked' + (full ? ', the most one month takes.' : '.')));
    if (S.reviewError) { var er = el('p', 'bfy-err', S.reviewError); er.setAttribute('role', 'alert'); foot.appendChild(er); }
    var acts2 = el('div', 'bfy-acts end');
    acts2.appendChild(button('bfy-btn', 'Cancel', closeReview, 'c-bfy-review-cancel'));
    var yes = button('bfy-btn primary', S.busy ? 'Sharing…' : 'Share ' + n + ' on rouh.land', function () {
      var ids = d.entries.filter(function (e) { return S.picked[e.id]; }).map(function (e) { return e.id; });
      S.busy = true; S.reviewError = ''; drawReview();
      call({ month: d.month, share: ids }).then(function (j) {
        S.busy = false; S.page = j.page || (j.share && j.share.page) || ''; S.phase = 'done';
        S.data = j; draw(); drawReview();
      }, function (e) { S.busy = false; S.reviewError = String((e && e.message) || e); drawReview(); });
    }, 'c-bfy-review-share');
    yes.disabled = !n || S.busy;
    acts2.appendChild(yes);
    foot.appendChild(acts2);
    box.appendChild(foot);
    dlg.appendChild(box);
  }

  window.RouhBuiltForYou = {
    mount: function (wrap, sub, host) {
      S.host = host || null;
      S.root = el('div', 'bfy');
      wrap.appendChild(S.root);
      var want = /^\d{4}-\d{2}$/.test(String(sub || '')) ? String(sub) : '';
      if (want !== S.month || !S.data) { S.month = want; S.data = null; S.filter = 'all'; }
      draw();
      load();
    }
  };
}());
