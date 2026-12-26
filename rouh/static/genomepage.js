/* The genome, a view of Mutations at /evolution/mutations/genome (`rouh/genelog.py`, `genome`).

   Easter egg 3 of task 197, step 197-10 ("Your genome"): every gene of this Rouh as one band,
   oldest first in the row of the navigation group it belongs to, wider when it is used more, with
   a ring over a gene that came from another Rouh; a band pressed says which gene it is and opens
   it in the gene log; Save as picture draws the same rows into a PNG, in this browser, with
   nothing sent anywhere. Only what the gene log holds is read, and no model is asked. The design
   is `designs/genome/` (journeys, states, the prototype and its handoff).

   Drawn inside Evolution's layer by `evolutionpage.js`, which hands over where to go (`ctx`). */
(function () {
  'use strict';

  var G = { data: null, error: '', view: 'picture', at: null, peek: null };

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (text != null) { n.textContent = String(text); }
    return n;
  }

  function load(current) {
    G.error = '';
    return fetch('/api/genes/genome', { credentials: 'same-origin', cache: 'no-store' }).then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      return r.json().catch(function () { return null; }).then(function (j) {
        if (!r.ok || !j) { throw new Error((j && j.error) || 'Rouh could not read its genes just now. Try again in a moment.'); }
        return j;
      });
    }).then(function (j) {
      if (j && (!current || current())) { G.data = j; }
    }, function (err) {
      if (!current || current()) { G.error = String((err && err.message) || err); }
    });
  }

  function genes() { return (G.data && G.data.genes) || []; }
  function groups() { return (G.data && G.data.groups) || []; }
  function groupName(id) {
    var gs = groups();
    for (var i = 0; i < gs.length; i++) { if (gs[i].id === id) { return gs[i].name; } }
    return id;
  }
  function maxUse() {
    var m = 0;
    genes().forEach(function (g) { if (g.uses > m) { m = g.uses; } });
    return m;
  }
  function natural(u, max) { return max ? 3 + 13 * Math.sqrt(u / max) : 7; }
  function plural(n, one) { return n + ' ' + one + (n === 1 ? '' : 's'); }
  function headline() {
    var r = (G.data && G.data.rouh) || {};
    var since = day(r.born_at) || day(r.first_at) || r.born_words || r.first_words || '';
    if (r.name && r.born_at) { return r.name + ' has ' + plural(genes().length, 'gene') + '. Born ' + since + '.'; }
    return (r.name || 'Your Rouh') + ' has ' + plural(genes().length, 'gene') + (since ? ', grown since ' + since : '') + '.';
  }
  /* A day in words, such as 14 October 2026, from seconds since 1970. */
  function day(at) {
    if (!at) { return ''; }
    try { return new Date(at * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }); } catch (e) { return ''; }
  }
  function givers() {
    var out = {};
    genes().forEach(function (g) { if (g.from) { out[g.from] = (out[g.from] || 0) + 1; } });
    return out;
  }
  function giversLine(gv) {
    var k = Object.keys(gv);
    return (k.length === 1 ? '1 Rouh' : k.length + ' Rouhs') + ' gave it genes: '
      + k.map(function (n) { return n + ' (' + gv[n] + ')'; }).join(', ') + '.';
  }

  function draw(wrap, ctx) {
    var box = el('div', 'gnm');
    wrap.appendChild(box);
    G.ctx = ctx || {};
    var crumbs = el('nav', 'gnm-crumbs');
    crumbs.setAttribute('aria-label', 'Where this is');
    crumbs.appendChild(G.ctx.link ? G.ctx.link('Mutations (Changes)', '/evolution/mutations') : el('span', '', 'Mutations (Changes)'));
    crumbs.appendChild(el('span', '', '/ Genome'));
    box.appendChild(crumbs);
    if (G.error || (G.data && G.data.on === false)) {
      var f = el('section', 'gnm-fail');
      f.appendChild(el('h2', 'gnm-fail-h', 'The genome could not be drawn.'));
      f.appendChild(el('p', '', G.error || 'The gene log is switched off. Its switch is under Other switches in Mutations (Changes).'));
      if (G.ctx.link) { f.appendChild(G.ctx.link('Back to Mutations (Changes)', '/evolution/mutations', 'gnm-back')); }
      box.appendChild(f);
      return;
    }
    if (!G.data) { box.appendChild(el('p', 'evo-loading', 'Reading your genes…')); return; }
    if (!genes().length) {
      var e = el('section', 'gnm-fail');
      e.appendChild(el('h2', 'gnm-fail-h', 'No genes written down yet.'));
      e.appendChild(el('p', '', 'The gene log has not read this Rouh\u2019s genes yet. It does so as Rouh starts and once a day; the Gene log can read them now.'));
      if (G.ctx.link) { e.appendChild(G.ctx.link('Open the gene log', '/evolution/mutations/log', 'gnm-back')); }
      box.appendChild(e);
      return;
    }
    var max = maxUse();
    var head = el('header', 'gnm-head');
    head.appendChild(el('h2', 'gnm-h', headline()));
    head.appendChild(el('p', '', 'Its genome: every ability it has, one band each, oldest first in the row of the part of Rouh it belongs to.'
      + (max ? ' A wider band is used more.' : ' Use is not counted yet, so every band is the same width.')));
    box.appendChild(head);
    var bar = el('div', 'gnm-bar');
    var views = el('div', 'gnm-views');
    views.setAttribute('role', 'group');
    views.setAttribute('aria-label', 'Show the genome as');
    [['picture', 'Picture'], ['list', 'List']].forEach(function (v) {
      var b = el('button', '', v[1]);
      b.type = 'button';
      b.setAttribute('aria-pressed', String(G.view === v[0]));
      b.addEventListener('click', function () { G.view = v[0]; G.at = null; G.peek = null; redraw(); });
      views.appendChild(b);
    });
    var save = el('button', 'gnm-save', 'Save as picture');
    save.type = 'button';
    save.addEventListener('click', savePicture);
    bar.appendChild(views);
    bar.appendChild(save);
    box.appendChild(bar);
    if (G.view === 'list') { box.appendChild(list()); return; }
    var plate = el('section', 'gnm-plate');
    plate.setAttribute('aria-label', 'The genome');
    groups().forEach(function (g) {
      var mine = genes().filter(function (x) { return x.group === g.id; });
      var row = el('div', 'gnm-row');
      row.style.setProperty('--c', 'var(--gnm-' + g.id + ')');
      var nm = el('div', 'gnm-row-name');
      nm.appendChild(el('b', '', g.name));
      nm.appendChild(el('span', '', plural(mine.length, 'gene')));
      row.appendChild(nm);
      var strand = el('div', 'gnm-strand');
      if (!mine.length) { strand.appendChild(el('span', 'gnm-empty-row', 'None yet')); }
      mine.forEach(function (x) {
        var b = el('button', 'gnm-band' + (x.from ? ' gnm-from' : '') + (x.on_trial ? ' gnm-trial' : ''));
        b.type = 'button';
        b.dataset.id = String(x.id);
        b.dataset.w = String(natural(x.uses, max));
        b.setAttribute('aria-label', x.name + (x.from ? ', from ' + x.from : '') + (x.on_trial ? ', on trial' : ''));
        // hover: the panel already on the page names the band under the pointer; nothing opens over anything.
        b.addEventListener('mouseenter', function () { G.peek = x.id; detail(); });
        b.addEventListener('mouseleave', function () { G.peek = null; detail(); });
        b.addEventListener('click', function () { G.at = x.id; G.peek = null; detail(); });
        strand.appendChild(b);
      });
      row.appendChild(strand);
      plate.appendChild(row);
    });
    var key = el('div', 'gnm-key');
    var k1 = el('span');
    k1.appendChild(el('i', 'gnm-k-thin'));
    k1.appendChild(el('i', 'gnm-k-wide'));
    k1.appendChild(document.createTextNode(max ? 'wider is used more' : 'use not counted yet'));
    var k2 = el('span');
    k2.appendChild(el('i', 'gnm-k-ring'));
    k2.appendChild(document.createTextNode('came from another Rouh'));
    var k3 = el('span');
    k3.appendChild(el('i', 'gnm-k-stripe'));
    k3.appendChild(document.createTextNode('faint and striped: still on trial'));
    key.appendChild(k1);
    key.appendChild(k2);
    key.appendChild(k3);
    key.appendChild(el('span', '', 'Press a band to see which gene it is.'));
    plate.appendChild(key);
    box.appendChild(plate);
    var gv = givers();
    if (Object.keys(gv).length) { box.appendChild(el('p', 'gnm-givers', giversLine(gv))); }
    var d = el('section', 'gnm-detail');
    d.id = 'gnDetail';
    d.setAttribute('aria-live', 'polite');
    d.hidden = true;
    box.appendChild(d);
    requestAnimationFrame(function () { fit(); detail(); });
  }

  function redraw() {
    if (G.ctx && G.ctx.redraw) { G.ctx.redraw(); }
  }

  /* One scale for every row, so the longest row fills its width and the rows stay comparable. */
  function fit() {
    var strands = document.querySelectorAll('.gnm-strand');
    if (!strands.length) { return; }
    var room = strands[0].clientWidth;
    function used(st) {
      var t = 0, bs = st.querySelectorAll('.gnm-band');
      bs.forEach(function (b) { t += b.getBoundingClientRect().width; });
      return t + Math.max(0, bs.length - 1) * 2;
    }
    function apply(k) {
      document.querySelectorAll('.gnm-band').forEach(function (b) {
        var n = /** @type {HTMLElement} */ (b);
        n.style.width = Math.max(3, Math.round(+(n.dataset.w || 7) * k * 10) / 10) + 'px';
      });
    }
    function longest() {
      var m = 0;
      strands.forEach(function (st) { m = Math.max(m, used(st)); });
      return m;
    }
    apply(1);
    var l = longest();
    if (!l || l >= room) { return; }
    var k = Math.min(6, (room - 2) / l);
    for (var i = 0; i < 3; i++) {
      apply(k);
      l = longest();
      if (l > room - 1) { k *= (room - 2) / l; } else if (l < room - 12 && k < 6) { k = Math.min(6, k * (room - 2) / l); } else { break; }
    }
    apply(k);
  }

  function find(id) {
    var gs = genes();
    for (var i = 0; i < gs.length; i++) { if (gs[i].id === id) { return i; } }
    return -1;
  }

  function detail() {
    var d = document.getElementById('gnDetail');
    if (!d) { return; }
    var id = G.peek != null ? G.peek : G.at;
    document.querySelectorAll('.gnm-band').forEach(function (b) {
      var n = /** @type {HTMLElement} */ (b);
      if (+(n.dataset.id || 0) === G.at) { n.setAttribute('aria-current', 'true'); } else { n.removeAttribute('aria-current'); }
    });
    d.textContent = '';
    var i = id == null ? -1 : find(id);
    if (i < 0) { d.hidden = true; return; }
    var x = genes()[i];
    d.hidden = false;
    d.style.setProperty('--c', 'var(--gnm-' + x.group + ')');
    var words = el('div', 'gnm-words');
    words.appendChild(el('h3', 'gnm-name', x.name));
    if (x.sentence && x.sentence !== x.name) { words.appendChild(el('p', '', x.sentence)); }
    words.appendChild(el('p', 'gnm-meta', groupName(x.group) + ', grew ' + x.made_words + ', '
      + (x.uses ? 'used ' + plural(x.uses, 'time') + ' in 30 days' : 'not used in 30 days')
      + (x.from ? ', from ' + x.from : '') + (x.on_trial ? ', still on trial' : '')));
    var href = '/evolution/mutations/log/' + x.id;
    words.appendChild(G.ctx && G.ctx.link ? G.ctx.link('Open in the gene log', href, 'gnm-open') : el('a', 'gnm-open', 'Open in the gene log'));
    d.appendChild(words);
    var steps = el('div', 'gnm-steps');
    [['‹', 'Previous gene', -1], ['›', 'Next gene', 1], ['×', 'Close', 0]].forEach(function (s) {
      var b = el('button', '', s[0]);
      b.type = 'button';
      b.setAttribute('aria-label', String(s[1]));
      b.addEventListener('click', function () {
        if (!s[2]) { G.at = null; G.peek = null; detail(); return; }
        var n = genes().length;
        var j = (find(G.at != null ? G.at : x.id) + +s[2] + n) % n;
        G.at = genes()[j].id;
        G.peek = null;
        detail();
      });
      steps.appendChild(b);
    });
    d.appendChild(steps);
    // On a phone the strip is pinned over the picture: the band it names is brought up above it.
    if (G.peek == null && window.matchMedia('(max-width: 640px)').matches) {
      var own = document.querySelector('.gnm-band[data-id="' + x.id + '"]');
      var gap = own ? own.getBoundingClientRect().bottom - (d.getBoundingClientRect().top - 16) : 0;
      if (own && gap > 0) {
        var box = own.parentElement;
        while (box && box !== document.body && !/(auto|scroll)/.test(getComputedStyle(box).overflowY)) { box = box.parentElement; }
        if (box && box !== document.body) { box.scrollTop += gap; } else { window.scrollBy(0, gap); }
      }
    }
  }

  function list() {
    var w = el('div', 'gnm-list');
    groups().forEach(function (g) {
      var mine = genes().filter(function (x) { return x.group === g.id; });
      var s = el('section');
      s.style.setProperty('--c', 'var(--gnm-' + g.id + ')');
      s.appendChild(el('h3', '', g.name + ', ' + mine.length));
      if (!mine.length) { s.appendChild(el('p', 'gnm-note', 'None yet')); w.appendChild(s); return; }
      var ol = el('ol');
      mine.forEach(function (x) {
        var li = el('li');
        var a = G.ctx && G.ctx.link ? G.ctx.link('', '/evolution/mutations/log/' + x.id, 'gnm-li') : el('a', 'gnm-li');
        a.textContent = '';
        a.appendChild(el('span', '', x.name));
        var bits = [];
        if (x.uses) { bits.push(plural(x.uses, 'use')); }
        if (x.from) { bits.push('from ' + x.from); }
        if (x.on_trial) { bits.push('on trial'); }
        a.appendChild(el('small', '', bits.join(', ')));
        li.appendChild(a);
        ol.appendChild(li);
      });
      s.appendChild(ol);
      w.appendChild(s);
    });
    return w;
  }

  /* The same rows, drawn into a picture in this browser and saved as a PNG. */
  function savePicture() {
    var host = document.querySelector('.gnm') || document.documentElement;
    var cs = getComputedStyle(host);
    var v = function (n) { return cs.getPropertyValue(n).trim(); };
    var gs = genes(), max = maxUse();
    var W = 1600, pad = 64, label = 210, line = 40, gap = 3, room = W - pad * 2 - label, rows = [], longest = 0;
    groups().forEach(function (g) {
      var t = 0;
      gs.forEach(function (x) { if (x.group === g.id) { t += natural(x.uses, max) + gap; } });
      longest = Math.max(longest, t);
    });
    var k = longest ? Math.max(1, Math.min(4, room / longest)) : 1;
    groups().forEach(function (g) {
      var mine = gs.filter(function (x) { return x.group === g.id; }), lines = [[]], at = 0;
      mine.forEach(function (gn) {
        var w = Math.max(3, Math.floor(natural(gn.uses, max) * k));
        if (at + w > room && lines[lines.length - 1].length) { lines.push([]); at = 0; }
        lines[lines.length - 1].push([gn, at, w]);
        at += w + gap;
      });
      rows.push([g, mine.length, lines]);
    });
    var gv = givers(), some = Object.keys(gv).length > 0;
    var H = pad + 140 + rows.reduce(function (s, r) { return s + Math.max(1, r[2].length) * (line + 10) + 24; }, 0) + (some ? 50 : 0) + 70;
    var c = document.createElement('canvas');
    c.width = W;
    c.height = H;
    var g = c.getContext('2d');
    if (!g) { return; }
    var sans = v('--sans') || 'sans-serif';
    g.fillStyle = v('--gnm-bg');
    g.fillRect(0, 0, W, H);
    var r0 = (G.data && G.data.rouh) || {};
    g.fillStyle = v('--gnm-text');
    g.font = '600 46px ' + sans;
    g.fillText(r0.name || 'My Rouh', pad, pad + 40);
    g.fillStyle = v('--gnm-dim');
    g.font = '24px ' + sans;
    g.fillText(headline().replace(/^.*? has /, 'Has '), pad, pad + 84);
    var y = pad + 140;
    rows.forEach(function (r) {
      g.fillStyle = v('--gnm-' + r[0].id);
      g.fillRect(pad, y + 10, 14, 14);
      g.fillStyle = v('--gnm-text');
      g.font = '600 22px ' + sans;
      g.fillText(r[0].name, pad + 24, y + 24);
      g.fillStyle = v('--gnm-dimmer');
      g.font = '18px ' + sans;
      g.fillText(plural(r[1], 'gene'), pad + 24, y + 48);
      if (!r[1]) { g.fillText('None yet', pad + label, y + 26); }
      r[2].forEach(function (ln, i) {
        ln.forEach(function (b) {
          var bx = pad + label + b[1], by = y + i * (line + 10);
          g.fillStyle = v('--gnm-' + r[0].id);
          g.globalAlpha = b[0].on_trial ? 0.4 : 1;
          g.fillRect(bx, by, b[2], line);
          g.globalAlpha = 1;
          if (b[0].from) {
            g.strokeStyle = v('--gnm-mark');
            g.lineWidth = 2.5;
            g.beginPath();
            g.arc(bx + b[2] / 2, by - 8, 4.5, 0, 7);
            g.stroke();
          }
        });
      });
      y += Math.max(1, r[2].length) * (line + 10) + 24;
    });
    if (some) {
      g.fillStyle = v('--gnm-dim');
      g.font = '20px ' + sans;
      g.fillText('○ ' + giversLine(gv), pad, y + 20);
    }
    g.fillStyle = v('--gnm-dimmer');
    g.font = '18px ' + sans;
    g.fillText('A Rouh’s genome: one band a gene, wider is used more, faint is still on trial. rouh.land', pad, H - 30);
    var a = document.createElement('a');
    a.download = 'genome-' + (r0.name || 'my-rouh').toLowerCase().replace(/[^a-z0-9]+/g, '-') + '.png';
    a.href = c.toDataURL('image/png');
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  var resizeTimer = 0;
  window.addEventListener('resize', function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () { if (document.querySelector('.gnm-strand')) { fit(); } }, 120);
  });

  window.RouhGenome = { load: load, draw: draw };
})();
