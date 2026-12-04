/* Anatomy, Connections, Skills, at /anatomy/connections/skills (`rouh/skill_hub.py`, `rouh/web/skills.py`).

   ‹owner›, 4 December 2026 (task 197): "setup and build installing skills from the two repositories.
   include checks for licenses."

   Top to bottom: one sentence on what a skill is and the verdict on what is installed; Find a skill
   (a field, Both / ClawHub / Hermes Skills Hub, Search, how big each catalog is); the results, each
   with Check, which opens the check in place under its row: the outcome first, with its shape (a tick,
   a triangle, a stop sign) and its word, then the licence with its evidence, the safety with each
   finding's file and line, the model's read, what it does when used and its files, then the one main
   press: Install, or Install anyway with a reason (the owner's), or nothing with why. Then the skills
   from catalogs, newest first, with source, licence, version, when and by whom, the reason for one
   installed anyway, and Remove, whose toast has Undo; the workspace's own skills in a fold.

   Everything a catalog wrote (names, summaries) is put on the page as text, never as markup. The
   design: designs/skills/ (task 169's standard, full tier). Anatomy's cards and controls
   (`heartbeatpage.css`: hb-card, hb-pill, hb-say); its own in skillspage.css. Drawn into #skillsBody;
   Anatomy says when it shows and when it is left (`settingsPages` in app/runs.js). */
(function () {
  'use strict';

  /** @type {{open: boolean, data: any, busy: string, error: string, said: string, query: string,
   *          catalog: string, results: any, searching: boolean, checks: Object<string, any>,
   *          checking: string, anyway: string, reason: string, toast: any, seq: number}} */
  var S = { open: false, data: null, busy: '', error: '', said: '', query: '', catalog: 'both', results: null,
            searching: false, checks: {}, checking: '', anyway: '', reason: '', toast: null, seq: 0 };
  var toastTimer = 0;

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  function button(text, cls, act, label) {
    var b = el('button', 'ctl small' + (cls ? ' ' + cls : ''), text);
    b.type = 'button';
    if (label) b.setAttribute('aria-label', label);
    b.disabled = !!S.busy;
    b.addEventListener('click', act);
    return b;
  }
  function plural(n, one) { return n + ' ' + one + (n === 1 ? '' : 's'); }
  function key(r) { return r.catalog + ':' + r.ref; }
  function csrfToken() {
    var found = /(?:^|;\s*)rouh_csrftoken=([^;]+)/.exec(document.cookie || '');
    return found ? decodeURIComponent(found[1]) : '';
  }
  function deviceZone() {
    try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (err) { return ''; }
  }
  var CATALOG = { clawhub: 'ClawHub', hermes: 'Hermes Skills Hub' };

  /* ---- talking to the server ---- */

  function call(method, url, body) {
    return fetch(url, { method: method, credentials: 'same-origin', cache: 'no-store',
                        headers: { 'Content-Type': 'application/json', 'X-Time-Zone': deviceZone(),
                                   'X-CSRFToken': csrfToken() },
                        body: method === 'POST' ? JSON.stringify(body || {}) : undefined })
      .then(function (r) {
        if (r.status === 401) { location.href = '/login'; return null; }
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (j && j.skills) S.data = j;
          return { ok: r.ok, body: j || {}, error: r.ok ? '' : ((j && j.error) || 'The server said ' + r.status + '.') };
        });
      })
      .catch(function () { return { ok: false, body: {}, error: 'Rouh could not be reached. Check the connection and try again.' }; });
  }

  function load() {
    var seq = ++S.seq;
    return call('GET', '/api/settings/skills').then(function (got) {
      if (!got || seq !== S.seq) return;
      S.error = got.ok ? '' : got.error;
      draw();
    });
  }

  function search() {
    var q = S.query.trim();
    if (!q || S.searching) return;
    S.searching = true; S.results = null; S.checks = {}; S.anyway = ''; S.error = ''; S.said = '';
    draw();
    call('GET', '/api/settings/skills/search?q=' + encodeURIComponent(q) + '&catalog=' + S.catalog).then(function (got) {
      S.searching = false;
      if (!got) return;
      if (got.ok) S.results = { query: q, rows: got.body.results || [], said: got.body.said || [] };
      else S.error = got.error;
      if (got.ok && got.body.counts && S.data) S.data.counts = got.body.counts;
      draw();
      var first = document.querySelector('#skillsBody .sk-results');
      if (first) /** @type {HTMLElement} */ (first).focus();
    });
  }

  function check(r) {
    var k = key(r);
    if (S.checks[k]) { delete S.checks[k]; S.anyway = ''; draw(); return; }
    if (S.checking) return;
    S.checking = k; S.error = ''; S.said = '';
    draw();
    call('POST', '/api/settings/skills/look', { catalog: r.catalog, ref: r.ref }).then(function (got) {
      S.checking = '';
      if (!got) return;
      if (got.ok) S.checks[k] = got.body;
      else S.checks[k] = { failed: got.error };
      draw();
      var box = /** @type {HTMLElement | null} */ (document.querySelector('#skillsBody .sk-check[data-key="' + CSS.escape(k) + '"]'));
     // The verdict is the answer: its row, name first, is brought to the top so a phone never leaves it below the fold.
      var row = box && box.closest('.sk-row');
      if (box) box.focus({ preventScroll: true });
      if (row) row.scrollIntoView({ block: 'start', behavior: 'smooth' });
    });
  }

  function install(k, override) {
    var rev = S.checks[k];
    if (!rev || S.busy) return;
    S.busy = 'Installing ' + rev.title + '…';
    draw();
    call('POST', '/api/settings/skills/install', { token: rev.token, seen: rev.sha256, override: override || '' })
      .then(function (got) {
        S.busy = '';
        if (!got) return;
        if (got.ok) {
          delete S.checks[k]; S.anyway = ''; S.reason = '';
          (S.results && S.results.rows || []).forEach(function (r) { if (key(r) === k) r.installed = true; });
          showToast('Installed ' + rev.title + '. Every job Rouh starts can use it now.', null);
        } else {
          rev.installError = got.error;
        }
        draw();
      });
  }

  function remove(s) {
    if (S.busy) return;
    S.busy = 'Removing ' + s.title + '…';
    draw();
    call('POST', '/api/settings/skills/remove', { name: s.name }).then(function (got) {
      S.busy = '';
      if (!got) return;
      if (got.ok) {
        (S.results && S.results.rows || []).forEach(function (r) { if (r.catalog === s.catalog && r.ref === s.ref) r.installed = false; });
        showToast('Removed ' + s.title + '.', function () {
          call('POST', '/api/settings/skills/restore', { name: s.name }).then(function (back) {
            if (back && !back.ok) { S.error = back.error; }
            else showToast('Put ' + s.title + ' back.', null);
            draw();
          });
        });
      } else S.error = got.error;
      draw();
    });
  }

  function showToast(text, undo) {
    S.toast = { text: text, undo: undo };
    clearTimeout(toastTimer);
    toastTimer = window.setTimeout(function () { S.toast = null; drawToast(); }, undo ? 8000 : 5000);
    drawToast();
  }

  /* ---- drawing ---- */

  function draw() {
    var body = $('skillsBody');
    if (!body || !S.open) return;
    var active = document.activeElement && body.contains(document.activeElement) ? document.activeElement.id : '';
    body.setAttribute('aria-busy', S.busy || S.searching || S.checking ? 'true' : 'false');
    body.textContent = '';
    var page = el('div', 'hb-page sk-page');
    body.appendChild(page);
    page.appendChild(el('p', 'sk-lede', 'A skill teaches an agent one job: a SKILL.md, sometimes with scripts. Rouh finds them ' +
      'in two public catalogs, checks each one’s licence and safety, and installs it where every job it starts can use it.'));
    var d = S.data;
    var said = S.busy || S.error || S.said;
    var say = el('p', 'hb-say' + (S.error ? ' bad' : ''), said);
    say.setAttribute('role', 'status');
    say.hidden = !said;
    if (!d) {
      page.appendChild(say);
      if (!S.error) page.appendChild(el('p', 'hb-empty', 'Reading the skills…'));
      return;
    }
    var mine = (d.skills || []).filter(function (s) { return s.removable; });
    var own = (d.skills || []).filter(function (s) { return !s.removable; });
    page.appendChild(el('p', 'sk-verdict', !d.workspace ? 'This Rouh has no workspace, which is where skills are kept.' :
      mine.length ? plural(mine.length, 'skill') + ' from catalogs and ' + own.length + ' of this workspace’s own. Every job Rouh starts can use them.'
                  : 'No skills from catalogs yet, and ' + own.length + ' of this workspace’s own. Search below to find one.'));
    page.appendChild(say);
    page.appendChild(searchCard(d));
    page.appendChild(installedCard(mine, own, d));
    drawToast();
    if (active) {
      var again = $(active);
      if (again) again.focus();
    }
  }

  function searchCard(d) {
    var card = el('section', 'hb-card sk-card');
    card.setAttribute('aria-label', 'Find a skill');
    card.appendChild(el('h3', 'hb-h', 'Find a skill'));
    var form = el('form', 'sk-search');
    form.setAttribute('role', 'search');
    var label = el('label', 'sk-hide', 'What the skill is for');
    label.htmlFor = 'skillsQuery';
    var input = /** @type {HTMLInputElement} */ (el('input'));
    input.id = 'skillsQuery';
    input.type = 'search';
    input.placeholder = 'pdf, invoices, kubernetes';
    input.maxLength = 120;
    input.autocomplete = 'off';
    input.value = S.query;
    input.addEventListener('input', function () { S.query = input.value; });
    form.appendChild(label);
    form.appendChild(input);
    var go = el('button', 'ctl small', S.searching ? 'Searching…' : 'Search');
    go.type = 'submit';
    go.id = 'skillsSearch';
    go.disabled = S.searching;
    form.appendChild(go);
    form.addEventListener('submit', function (e) { e.preventDefault(); search(); });
    card.appendChild(form);
    var seg = el('div', 'sk-seg');
    seg.setAttribute('role', 'group');
    seg.setAttribute('aria-label', 'Which catalog');
    [['both', 'Both'], ['clawhub', 'ClawHub'], ['hermes', 'Hermes Skills Hub']].forEach(function (c) {
      var b = el('button', '', c[1]);
      b.type = 'button';
      b.id = 'skillsCat-' + c[0];
      b.setAttribute('aria-pressed', S.catalog === c[0] ? 'true' : 'false');
      b.addEventListener('click', function () { S.catalog = c[0]; draw(); });
      seg.appendChild(b);
    });
    card.appendChild(seg);
    var c = d.counts || {};
    var about = function (n) { return (Math.round(n / 100) * 100).toLocaleString('en'); };
    card.appendChild(el('p', 'sk-note', (c.clawhub ? 'About ' + about(c.clawhub) + ' skills on ClawHub and ' +
      about(c.hermes || 0) + ' on the Hermes Skills Hub. ' : 'ClawHub and the Hermes Skills Hub. ') +
      'Nothing is run while you look.'));
    if (S.searching) card.appendChild(busyLine('Searching ' + (S.catalog === 'both' ? 'both catalogs' : CATALOG[S.catalog]) + '…'));
    if (S.results) card.appendChild(results());
    return card;
  }

  function busyLine(text) {
    var b = el('div', 'sk-busy');
    b.setAttribute('role', 'status');
    b.appendChild(el('span', 'sk-dot'));
    b.appendChild(el('span', '', text));
    return b;
  }

  function results() {
    var wrap = el('div', 'sk-results');
    wrap.tabIndex = -1;
    wrap.setAttribute('aria-label', 'Results for ' + S.results.query);
    S.results.said.forEach(function (s) { wrap.appendChild(el('p', 'sk-warnline', 'Not searched: ' + s)); });
    if (!S.results.rows.length) {
      wrap.appendChild(el('p', 'hb-empty', 'Nothing matched “' + S.results.query + '”' +
        (S.results.said.length ? '.' : ' in ' + (S.catalog === 'both' ? 'either catalog' : CATALOG[S.catalog]) + '.') +
        ' Try fewer or plainer words.'));
      return wrap;
    }
    var ul = el('ul', 'sk-rows');
    S.results.rows.forEach(function (r) {
      var k = key(r);
      var li = el('li', 'sk-row');
      var top = el('div', 'sk-top');
      top.appendChild(el('span', 'sk-name', r.title));
      top.appendChild(el('span', 'hb-pill', CATALOG[r.catalog] || r.catalog));
      if (r.installed) top.appendChild(el('span', 'hb-pill yes', 'Installed'));
      if (r.flagged) top.appendChild(el('span', 'hb-pill blocking', 'Flagged by ClawHub'));
      var by = [r.publisher ? 'by ' + r.publisher : '', r.from || '', r.downloads ? r.downloads.toLocaleString('en') + ' downloads' : '']
        .filter(Boolean).join(' · ');
      if (by) top.appendChild(el('span', 'sk-by', by));
      li.appendChild(top);
      if (r.summary) li.appendChild(el('p', 'sk-sum', r.summary));
      var acts = el('div', 'sk-acts');
      var open = !!S.checks[k];
      var b = button(S.checking === k ? 'Checking…' : open ? 'Hide the check' : 'Check', '', function () { check(r); },
                     (open ? 'Hide the check of ' : 'Check ') + r.title);
      b.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (S.checking && S.checking !== k) b.disabled = true;
      acts.appendChild(b);
      if (r.url) {
        var a = el('a', 'sk-link', r.catalog === 'clawhub' ? 'Open on ClawHub' : /skills\.sh/.test(r.url) ? 'Open on skills.sh' : 'Open on GitHub');
        a.href = r.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
        acts.appendChild(a);
      }
      li.appendChild(acts);
      if (S.checking === k) li.appendChild(busyLine('Fetching its files and checking them. Nothing is run.'));
      if (open) li.appendChild(checkBox(k, S.checks[k]));
      ul.appendChild(li);
    });
    wrap.appendChild(ul);
    return wrap;
  }

  var SHAPES = {
    install: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M8 12.5l3 3 5-6"/></svg>',
    override: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 3.5 21.5 20h-19z"/><path d="M12 10v4.5M12 17.5v.01"/></svg>',
    refused: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M8.2 3h7.6L21 8.2v7.6L15.8 21H8.2L3 15.8V8.2z"/><path d="M9 9l6 6M15 9l-6 6"/></svg>'
  };
  var HEADS = { install: 'It would install.', override: 'It installs only if you say so.', refused: 'It cannot be installed.' };
  var SAFETY = { clean: 'Clean', caution: 'Needs a look', dangerous: 'Dangerous' };

  function checkBox(k, rev) {
    var box = el('div', 'sk-check');
    box.tabIndex = -1;
    box.setAttribute('data-key', k);
    box.setAttribute('role', 'region');
    box.setAttribute('aria-label', 'What the check found');
    if (rev.failed) {
      box.appendChild(el('p', 'sk-warnline', 'It could not be checked: ' + rev.failed));
      return box;
    }
    var o = el('div', 'sk-outcome ' + rev.decision);
    o.innerHTML = SHAPES[rev.decision] || '';
    var t = el('div');
    t.appendChild(el('strong', '', HEADS[rev.decision] + ' '));
    t.appendChild(el('span', '', rev.why));
    o.appendChild(t);
    box.appendChild(o);
    var dl = el('dl', 'sk-facts');
    function row(name, value) {
      dl.appendChild(el('dt', '', name));
      var dd = el('dd');
      if (typeof value === 'string') dd.textContent = value; else dd.appendChild(value);
      dl.appendChild(dd);
    }
    var lic = rev.licence || {};
    var ev = (lic.evidence || []).map(function (e) { return (e.name === lic.name ? '' : e.name + ' in ') + e.where; });
    var lf = el('div');
    lf.appendChild(el('span', 'hb-pill ' + ({ allowed: 'yes', refused: 'failed', none: 'blocking' }[lic.verdict] || ''),
                      { allowed: 'Allowed', refused: 'Refused', none: 'None found' }[lic.verdict] || lic.verdict));
    lf.appendChild(document.createTextNode(' ' + (lic.name || 'None') + (ev.length ? ', from ' + ev.join('; ') : '')));
    row('Licence', lf);
    if (lic.note) row('', lic.note);
    var safe = rev.safety || {};
    var sf = el('div');
    sf.appendChild(el('span', 'hb-pill ' + ({ clean: 'yes', caution: 'blocking', dangerous: 'failed' }[safe.verdict] || ''), SAFETY[safe.verdict] || safe.verdict));
    var finds = (safe.findings || []).slice(0, 8);
    var others = (safe.said || []);
    if (finds.length || others.length) {
      var ul = el('ul', 'sk-finds');
      finds.forEach(function (f) {
        ul.appendChild(el('li', f.severity, 'It ' + f.what + ' (' + f.file + (f.line ? ', line ' + f.line : '') + ')'));
      });
      others.forEach(function (s) { ul.appendChild(el('li', s.verdict, s.by + ': ' + s.why)); });
      sf.appendChild(ul);
    }
    row('Safety', sf);
    var m = rev.model || {};
    var why = String(m.why || 'There was no model to ask.').replace(/\.?$/, '.');
    row('Model’s read', m.done ? (m.summary || SAFETY[m.verdict] || '') : 'Not read. ' + why + ' The checks above stand.');
    if (safe.notes && safe.notes.length) row('When used', 'it ' + safe.notes.join(', '));
    var scripts = safe.scripts || 0;
    row('Files', plural((rev.files || []).length, 'file') + ', ' + (scripts ? plural(scripts, 'script') : 'no scripts') +
        (rev.version ? ' · version ' + rev.version : ''));
    box.appendChild(dl);
    if (rev.installError) box.appendChild(el('p', 'sk-warnline', rev.installError));
    if (rev.decision === 'refused') return box;
    if (!rev.can_install) {
      box.appendChild(el('p', 'sk-note', 'Only an administrator can install skills.'));
      return box;
    }
    if (rev.decision === 'install') {
      box.appendChild(button('Install', 'primary sk-main', function () { install(k, ''); }, 'Install ' + rev.title));
      box.appendChild(el('p', 'sk-note', 'Installs exactly the ' + plural((rev.files || []).length, 'file') + ' checked here, none of them able to run by itself.'));
      return box;
    }
    if (S.anyway !== k) {
      box.appendChild(button('Install anyway…', 'sk-main', function () { S.anyway = k; S.reason = ''; draw();
        var i = $('skillsReason'); if (i) i.focus(); }));
      return box;
    }
    var form = el('form', 'sk-reason');
    var l = el('label', '', 'Why install it anyway? Kept with the skill.');
    l.htmlFor = 'skillsReason';
    var input = /** @type {HTMLTextAreaElement} */ (el('textarea'));
    input.id = 'skillsReason';
    input.rows = 2;
    input.maxLength = 500;
    input.value = S.reason;
    input.addEventListener('input', function () { S.reason = input.value; go.disabled = S.reason.trim().length < 4 || !!S.busy; });
    form.appendChild(l);
    form.appendChild(input);
    var acts = el('div', 'sk-acts');
    var go = el('button', 'ctl small primary', 'Install anyway');
    go.type = 'submit';
    go.disabled = S.reason.trim().length < 4 || !!S.busy;
    acts.appendChild(go);
    acts.appendChild(button('Cancel', '', function () { S.anyway = ''; S.reason = ''; draw(); }));
    form.appendChild(acts);
    form.addEventListener('submit', function (e) { e.preventDefault(); if (S.reason.trim().length >= 4) install(k, S.reason.trim()); });
    box.appendChild(form);
    return box;
  }

  function when(iso) {
    if (!iso) return '';
    var t = new Date(iso);
    return isNaN(t.getTime()) ? '' : t.toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
  }

  function installedCard(mine, own, d) {
    var card = el('section', 'hb-card sk-card');
    card.setAttribute('aria-label', 'Installed skills');
    card.appendChild(el('h3', 'hb-h', 'From catalogs' + (mine.length ? ' (' + mine.length + ')' : '')));
    if (!mine.length) card.appendChild(el('p', 'hb-empty', 'None yet. A skill you install shows here with where it came from, its licence and its version, and can be removed.'));
    mine.slice().sort(function (a, b) { return (b.installed_at || '').localeCompare(a.installed_at || ''); }).forEach(function (s) {
      var item = el('div', 'sk-skill');
      var top = el('div', 'sk-top');
      top.appendChild(el('span', 'sk-name', s.title));
      top.appendChild(el('span', 'hb-pill', s.source));
      item.appendChild(top);
      var bits = [s.licence || 'No licence', s.version ? 'version ' + s.version : 'no version',
                  'installed ' + when(s.installed_at) + (s.installed_by ? ' by ' + s.installed_by : ''),
                  s.codex ? 'for Claude Code and Codex jobs' : 'for Claude Code jobs'].filter(Boolean);
      item.appendChild(el('p', 'sk-meta', bits.join(' · ')));
      if (s.override) {
        var an = el('p', 'sk-anyway');
        an.appendChild(el('b', '', 'Installed anyway: '));
        an.appendChild(document.createTextNode('“' + s.override.why + '”'));
        item.appendChild(an);
      }
      var acts = el('div', 'sk-acts');
      var det = el('details', 'sk-why');
      det.appendChild(el('summary', '', s.override ? 'What it was stopped for' : 'Why it was allowed'));
      det.appendChild(el('p', 'sk-note', s.override ? s.override.what : (s.licence_why || '') + ' Checks: ' + (SAFETY[s.safety] || s.safety || 'not recorded') + '.'));
      if (s.url) {
        var a = el('a', 'sk-link', 'Its listing');
        a.href = s.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
        det.appendChild(a);
      }
      acts.appendChild(det);
      if (d.can_install) acts.appendChild(button('Remove', '', function () { remove(s); }, 'Remove ' + s.title));
      item.appendChild(acts);
      card.appendChild(item);
    });
    var fold = el('details', 'sk-own');
    fold.appendChild(el('summary', '', 'This workspace’s own (' + own.length + ')'));
    var ul = el('ul', 'sk-ownlist');
    own.forEach(function (s) {
      var li = el('li');
      li.appendChild(el('span', '', s.name));
      li.appendChild(el('span', 'sk-by', s.licence || 'made here'));
      ul.appendChild(li);
    });
    if (!own.length) ul.appendChild(el('li', 'sk-by', 'None.'));
    fold.appendChild(ul);
    card.appendChild(fold);
    if (!d.can_install) card.appendChild(el('p', 'sk-note', 'Only an administrator can install or remove skills.'));
    return card;
  }

  function drawToast() {
    var old = $('skillsToast');
    if (old) old.remove();
    if (!S.toast || !S.open) return;
    var t = el('div', 'sk-toast');
    t.id = 'skillsToast';
    t.setAttribute('role', 'status');
    t.appendChild(el('span', '', S.toast.text));
    var undo = S.toast.undo;
    if (undo) t.appendChild(button('Undo', '', function () { S.toast = null; clearTimeout(toastTimer); drawToast(); undo(); }));
    document.body.appendChild(t);
  }

  /* ---- shown and left ---- */

  function shownNow() {
    if (S.open) return;
    S.open = true;
    S.error = ''; S.said = '';
    draw();
    load();
  }

  function hiddenNow() {
    S.open = false;
    S.toast = null;
    drawToast();
  }

  window.RouhSkills = { shown: shownNow, hidden: hiddenNow, reload: load };
})();
