/* Find an ability, a page of the Gene Pool, at /evolution/pool/find (`rouh/abilities.py`, `rouh/skill_hub.py`,
   `rouh/web/skills.py`).

   ‹owner›, 4 December 2026 (task 197): "setup and build installing skills from the two repositories.
   include checks for licenses", and the same evening: "Build all of that now ... One shot."

   Top to bottom: one sentence on the two ways Rouh gains an ability and the verdict on what is installed;
   Find an ability, one box answered by rouh.land over the Gene Pool's genes and the open skill pool, with
   the pool's size and rouh.land's terms; the results, mixed, each saying its kind first: a Gene (shared by
   another Rouh) with Rebuild and its page; a Skill (from its catalog) with its licence and safety pills,
   Check (the check opens in place under its row: the outcome with its shape, the licence with its evidence,
   the safety with each finding's file and line, the model's read, then Install, Install anyway with a reason,
   or nothing with why), its listing and Report; and Build it, last every time, which starts a run with the
   search words. Then the skills installed from catalogs, newest first, with Remove (Undo in its toast) and,
   for one changed here, Offer as a gene; the workspace's own in a fold.

   Everything a catalog or another Rouh wrote is put on the page as text, never as markup. The design:
   designs/skills/ (task 169's standard, full tier). Anatomy's cards and controls (`heartbeatpage.css`); its
   own in skillspage.css. Mounted by `genepoolpage.js` (`drawFind`), and told when it is left by
   `evolutionpage.js`; it was a section of Settings, Connections until 26 December 2026. */
(function () {
  'use strict';

  /** @type {{open: boolean, data: any, busy: string, error: string, said: string, query: string,
   *          results: any, searching: boolean, checks: Object<string, any>, checking: string, anyway: string,
   *          reason: string, reporting: string, report: string, toast: any, seq: number}} */
  var S = { open: false, data: null, busy: '', error: '', said: '', query: '', results: null,
            searching: false, checks: {}, checking: '', anyway: '', reason: '', reporting: '', report: '',
            toast: null, seq: 0 };
  var toastTimer = 0;

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  /* Each kind of button its own hold-for-help entry (`rouh/hold_help.json`). */
  var HELP = /** @type {Record<string, string>} */ ({ 'Rebuild': 'd-skills-rebuild', 'Check': 'd-skills-check',
    'Checking…': 'd-skills-check', 'Hide the check': 'd-skills-check', 'Report': 'd-skills-report',
    'Cancel the report': 'd-skills-report', 'Build it': 'd-skills-build', 'Install': 'd-skills-install',
    'Install anyway…': 'd-skills-anyway', 'Cancel': 'd-skills-anyway-cancel', 'Offer as a gene': 'd-skills-offer',
    'Remove': 'd-skills-remove', 'Undo': 'd-skills-undo' });
  function button(text, cls, act, label) {
    var b = el('button', 'ctl small' + (cls ? ' ' + cls : ''), text);
    b.type = 'button';
    if (label) b.setAttribute('aria-label', label);
    if (HELP[text]) b.dataset.help = HELP[text];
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
  var CATALOG = { clawhub: 'ClawHub', hermes: 'Hermes Skills Hub', agentskills: 'agentskills.io' };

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
    S.searching = true; S.results = null; S.checks = {}; S.anyway = ''; S.error = ''; S.said = ''; S.reporting = '';
    draw();
    call('GET', '/api/settings/skills/find?q=' + encodeURIComponent(q)).then(function (got) {
      S.searching = false;
      if (!got) return;
      if (got.ok) S.results = { query: got.body.query || q, rows: got.body.results || [], said: got.body.said || [],
                                pool: got.body.counts || {}, from: got.body.from || '' };
      else S.error = got.error;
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
      if (got.ok) {
        S.checks[k] = got.body;
        // The row's pills say what the check found, not what the index had read.
        r.licence = { spdx: got.body.licence.spdx, name: got.body.licence.name, verdict: got.body.licence.verdict };
        r.safety = { verdict: got.body.safety.verdict };
      } else S.checks[k] = { failed: got.error };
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
    page.appendChild(el('p', 'sk-lede', 'Rouh gains an ability two ways: a gene another Rouh shared, rebuilt here through ' +
      'Rouh’s own checks, or a skill from a public catalog, installed as it is once its licence and safety are checked.'));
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
                  : 'No skills from catalogs yet, and ' + own.length + ' of this workspace’s own. Find one below.'));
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
    card.setAttribute('aria-label', 'Find an ability');
    card.appendChild(el('h3', 'hb-h', 'Find an ability'));
    var form = el('form', 'sk-search');
    form.setAttribute('role', 'search');
    var label = el('label', 'sk-hide', 'What should Rouh be able to do?');
    label.htmlFor = 'skillsQuery';
    var input = /** @type {HTMLInputElement} */ (el('input'));
    input.id = 'skillsQuery';
    input.type = 'search';
    input.placeholder = 'read PDFs, check the weather';
    input.maxLength = 120;
    input.autocomplete = 'off';
    input.value = S.query;
    input.addEventListener('input', function () { S.query = input.value; });
    form.appendChild(label);
    form.appendChild(input);
    var go = el('button', 'ctl small', S.searching ? 'Finding…' : 'Find');
    go.type = 'submit';
    go.id = 'skillsSearch';
    go.disabled = S.searching;
    form.appendChild(go);
    form.addEventListener('submit', function (e) { e.preventDefault(); search(); });
    card.appendChild(form);
    var pool = S.results && S.results.pool && S.results.pool.offered ? S.results.pool.offered : null;
    var total = 0;
    if (pool) Object.keys(pool).forEach(function (k) { total += pool[k] || 0; });
    else total = ((d.counts || {}).clawhub || 0) + ((d.counts || {}).hermes || 0);
    var about = function (n) { return (Math.round(n / 100) * 100).toLocaleString('en'); };
    var direct = S.results && S.results.from === 'here';
    var words = direct ? 'ClawHub and the Hermes Skills Hub, searched directly. '
      : total ? 'About ' + about(total) + ' skills and the Gene Pool (Shared abilities)’s genes, indexed by rouh.land. '
      : 'The Gene Pool (Shared abilities)’s genes and the public skill catalogs, indexed by rouh.land. ';
    var note = el('p', 'sk-note', words + 'Nothing is run while you look. ');
    var terms = el('a', 'sk-link inline', 'rouh.land’s terms');
    terms.href = d.terms || 'https://rouh.land/terms/'; terms.target = '_blank'; terms.rel = 'noopener noreferrer';
    note.appendChild(terms);
    card.appendChild(note);
    if (S.results && !d.can_install) card.appendChild(el('p', 'sk-note', 'Only an administrator can install, rebuild or build. Anyone can report.'));
    if (S.searching) card.appendChild(busyLine('Finding genes and skills for “' + S.query.trim() + '”…'));
    if (S.results) card.appendChild(results(d));
    return card;
  }

  function busyLine(text) {
    var b = el('div', 'sk-busy');
    b.setAttribute('role', 'status');
    b.appendChild(el('span', 'sk-dot'));
    b.appendChild(el('span', '', text));
    return b;
  }

  function results(d) {
    var wrap = el('div', 'sk-results');
    wrap.tabIndex = -1;
    wrap.setAttribute('aria-label', 'Results for ' + S.results.query);
    S.results.said.forEach(function (s) { wrap.appendChild(el('p', 'sk-warnline', s)); });
    var ul = el('ul', 'sk-rows');
    var found = S.results.rows.filter(function (r) { return r.kind !== 'build'; });
    if (!found.length) ul.appendChild(el('li', 'sk-row hb-empty', 'No gene or skill matches “' + S.results.query + '”.'));
    S.results.rows.forEach(function (r) {
      if (r.kind === 'gene') ul.appendChild(geneRow(r, d));
      else if (r.kind === 'skill') ul.appendChild(skillRow(r));
      else if (r.kind === 'build') ul.appendChild(buildRow(r, d));
    });
    wrap.appendChild(ul);
    return wrap;
  }

  function pill(cls, text) { return el('span', 'hb-pill' + (cls ? ' ' + cls : ''), text); }

  function geneRow(r, d) {
    var li = el('li', 'sk-row');
    var top = el('div', 'sk-top');
    top.appendChild(el('span', 'sk-name', r.title));
    top.appendChild(pill('sk-kind sk-gene', 'Gene'));
    top.appendChild(el('span', 'sk-by', 'shared by ' + (r.publisher || 'another Rouh') + ', rebuilt here through Rouh’s checks'));
    li.appendChild(top);
    if (r.summary) li.appendChild(el('p', 'sk-sum', r.summary));
    var acts = el('div', 'sk-acts');
    if (d.can_install) acts.appendChild(button('Rebuild', '', function () { act('rebuild', { id: r.id, name: r.title, summary: r.summary, url: r.url },
                                                                               'Starting a run that rebuilds ' + r.title + '…'); }, 'Rebuild ' + r.title));
    if (r.url) {
      var a = el('a', 'sk-link', 'Its page');
      a.href = r.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
      acts.appendChild(a);
    }
    li.appendChild(acts);
    return li;
  }

  var LIC = { allowed: ['yes', 'Licence: '], refused: ['failed', 'Licence: '], none: ['blocking', 'Licence: none'] };
  var SAFE = { clean: ['yes', 'Safety: clean'], caution: ['blocking', 'Safety: needs a look'], dangerous: ['failed', 'Safety: dangerous'] };

  function skillRow(r) {
    var k = key(r);
    var li = el('li', 'sk-row');
    var top = el('div', 'sk-top');
    top.appendChild(el('span', 'sk-name', r.title));
    top.appendChild(pill('sk-kind', 'Skill'));
    if (r.installed) top.appendChild(pill('yes', 'Installed'));
    if (r.flagged) top.appendChild(pill('blocking', 'Flagged by ClawHub'));
    var by = ['from ' + (r.catalog_name || CATALOG[r.catalog] || r.catalog) + (r.from ? ' (' + r.from + ')' : ''),
              r.publisher ? 'by ' + r.publisher : '', r.downloads ? r.downloads.toLocaleString('en') + ' downloads' : '']
      .filter(Boolean).join(' · ');
    top.appendChild(el('span', 'sk-by', by));
    li.appendChild(top);
    var lic = r.licence || {}, safe = r.safety || {};
    var v = el('div', 'sk-top sk-verdicts');
    var lp = LIC[lic.verdict];
    v.appendChild(lp ? pill(lp[0], lic.verdict === 'none' ? lp[1] : lp[1] + (lic.spdx || lic.name || lic.verdict))
                     : pill('', 'Licence: not read yet'));
    var sp = SAFE[safe.verdict];
    v.appendChild(sp ? pill(sp[0], sp[1]) : pill('', 'Safety: not read yet'));
    li.appendChild(v);
    if (r.summary) li.appendChild(el('p', 'sk-sum', r.summary));
    var acts = el('div', 'sk-acts');
    var open = !!S.checks[k];
    var b = button(S.checking === k ? 'Checking…' : open ? 'Hide the check' : 'Check', '', function () { check(r); },
                   (open ? 'Hide the check of ' : 'Check ') + r.title);
    b.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (S.checking && S.checking !== k) b.disabled = true;
    acts.appendChild(b);
    if (r.url) {
      var a = el('a', 'sk-link', r.catalog === 'clawhub' ? 'Open on ClawHub' : /skills\.sh/.test(r.url) ? 'Open on skills.sh' :
                 r.catalog === 'agentskills' ? 'Open on agentskills.io' : 'Open on GitHub');
      a.href = r.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
      acts.appendChild(a);
    }
    var reporting = S.reporting === k;
    var rb = button(reporting ? 'Cancel the report' : 'Report', 'sk-quiet', function () {
      S.reporting = reporting ? '' : k; S.report = ''; draw();
      var t = $('skillsReport'); if (t) t.focus();
    }, (reporting ? 'Cancel the report of ' : 'Report ') + r.title);
    acts.appendChild(rb);
    li.appendChild(acts);
    if (reporting) li.appendChild(reportForm(r));
    if (S.checking === k) li.appendChild(busyLine('Fetching its files and checking them. Nothing is run.'));
    if (open) li.appendChild(checkBox(k, S.checks[k]));
    return li;
  }

  function reportForm(r) {
    var form = el('form', 'sk-reason');
    var l = el('label', '', 'What is wrong with ' + r.title + '? rouh.land’s staff read every report.');
    l.htmlFor = 'skillsReport';
    var t = /** @type {HTMLTextAreaElement} */ (el('textarea'));
    t.id = 'skillsReport'; t.rows = 2; t.maxLength = 2000; t.value = S.report;
    t.placeholder = 'For example: it asks for my password.';
    var acts = el('div', 'sk-acts');
    var send = el('button', 'ctl small', 'Send the report');
    send.type = 'submit';
    send.dataset.help = 'd-skills-send-report';
    send.disabled = S.report.trim().length < 4 || !!S.busy;
    t.addEventListener('input', function () { S.report = t.value; send.disabled = S.report.trim().length < 4 || !!S.busy; });
    acts.appendChild(send);
    form.appendChild(l); form.appendChild(t); form.appendChild(acts);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (S.report.trim().length < 4) return;
      act('report', { catalog: r.catalog, ref: r.ref, hash: r.hash || '', reason: S.report.trim() }, 'Sending the report…',
          function () { S.reporting = ''; S.report = ''; });
    });
    return form;
  }

  function buildRow(r, d) {
    var li = el('li', 'sk-row');
    var box = el('div', 'sk-build');
    var top = el('div', 'sk-top');
    top.appendChild(el('span', 'sk-name', 'Build it'));
    top.appendChild(pill('sk-kind', 'New'));
    box.appendChild(top);
    box.appendChild(el('p', 'sk-sum', 'Nothing here fits? Rouh builds “' + r.summary + '” into itself, as a gene of its own, through its usual checks.'));
    if (d.can_install) {
      var acts = el('div', 'sk-acts');
      acts.appendChild(button('Build it', '', function () { act('build', { query: r.summary }, 'Starting a run that builds “' + r.summary + '”…'); },
                              'Build “' + r.summary + '”'));
      box.appendChild(acts);
    }
    li.appendChild(box);
    return li;
  }

  /* Rebuild, Build it, Report and Offer: one press, a sentence back in a toast. */
  function act(what, body, busy, done) {
    if (S.busy) return;
    S.busy = busy; S.error = ''; S.said = '';
    draw();
    call('POST', '/api/settings/skills/' + what, body).then(function (got) {
      S.busy = '';
      if (!got) return;
      if (got.ok) { if (done) done(); showToast(got.body.said || 'Done.', null); }
      else S.error = got.error;
      draw();
    });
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
    go.dataset.help = 'd-skills-anyway-go';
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
    card.appendChild(el('h3', 'hb-h', 'Installed from catalogs' + (mine.length ? ' (' + mine.length + ')' : '')));
    if (!mine.length) card.appendChild(el('p', 'hb-empty', 'None yet. A skill you install shows here with where it came from, its licence and its version, and can be removed.'));
    mine.slice().sort(function (a, b) { return (b.installed_at || '').localeCompare(a.installed_at || ''); }).forEach(function (s) {
      var item = el('div', 'sk-skill');
      var top = el('div', 'sk-top');
      top.appendChild(el('span', 'sk-name', s.title));
      top.appendChild(el('span', 'hb-pill sk-kind', 'Skill'));
      top.appendChild(el('span', 'hb-pill', s.source));
      item.appendChild(top);
      var bits = [s.licence || 'No licence', s.version ? 'version ' + s.version : 'no version',
                  'installed ' + when(s.installed_at) + (s.installed_by ? ' by ' + s.installed_by : ''),
                  s.codex ? 'for Claude Code and Codex jobs' : 'for Claude Code jobs'].filter(Boolean);
      item.appendChild(el('p', 'sk-meta', bits.join(' · ')));
      if (s.improved && s.improved.length) {
        var ch = el('p', 'sk-anyway');
        ch.appendChild(el('b', '', 'Changed here: '));
        ch.appendChild(document.createTextNode(s.improved.join(', ')));
        item.appendChild(ch);
      }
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
      if (d.can_install && s.improved && s.improved.length) {
        acts.appendChild(button('Offer as a gene', '', function () { act('offer', { name: s.name }, 'Making ' + s.title + ' a gene…'); },
                                'Offer ' + s.title + ' as a gene'));
      }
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
    if (!d.can_install) card.appendChild(el('p', 'sk-note', 'Only an administrator can install, rebuild, build or remove. Anyone can report.'));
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

  /* Put into the page. The body is the same one each time, so what was typed and found is still there
     on the way back. */
  var held = /** @type {HTMLElement | null} */ (null);
  function mount(wrap) {
    if (!held) { held = el('div', 'hb-body'); held.id = 'skillsBody'; }
    wrap.appendChild(held);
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

  window.RouhSkills = { mount: mount, hidden: hiddenNow, reload: load };
})();
