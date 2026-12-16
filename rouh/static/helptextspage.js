/* Settings, Behaviour, Help texts, at /anatomy/behaviour/help-texts (`rouh/hold_help.py`,
   `rouh/web/hold_help.py`). Designed in `designs/help-texts/` (full tier).

   The owner, 15 December 2026 (chat "Contextual interface help"): "build me a page that lists every
   single clarification grouped and I want to be able to freely read and edit them and save either
   with a button or automatically. I want you to remember the old sentences you wrote and save my
   corrections so we can make analysis of how I am improving in you."

   Texts: every hold-for-help explanation, grouped by area (closed groups, the first open), with a
   search over names and words and a Changed by you switch. Each explanation is a box that grows with
   its words: typing saves by itself after a pause and on leaving the box, Save (or Ctrl+Enter) saves
   now, and Put back Rouh's words undoes the owner's. A saved change shows on the hold cards of this
   page at once (`window.RouhHoldHelp.words`) and on every other page as it opens.
   Your corrections: every change, newest first, the words before struck over the words after, with
   Rouh's first words where Rouh rewrote its own; and the whole record to download, JSON or CSV.
   Only the owner changes the words; anyone else reads them.

   A section of Anatomy, drawn into `#helpTextsBody`. Anatomy tells it when it shows and when it is
   left (`settingsPages` in app/runs.js). */
(function () {
  'use strict';

  var WAIT = 1500;
  /* Whether there is a keyboard to name Ctrl+Enter for. */
  var KEYS = !!(window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches);
  var D = { open: false, data: null, fixes: null, error: '', tab: 'texts', q: '', only: false, opened: {}, seq: 0 };

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  function getJSON(url) {
    return fetch(url, { credentials: 'same-origin', cache: 'no-store' }).then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error((j && j.error) || 'The server said ' + r.status + '.');
        return j;
      });
    });
  }

  function load() {
    var seq = ++D.seq;
    return getJSON('/api/hold-help/texts').then(function (j) {
      if (seq !== D.seq || !j) return;
      D.data = j;
      D.byPlace = null;
      D.error = '';
      draw();
    }).catch(function (err) {
      if (seq !== D.seq) return;
      D.error = err && err.message && !/fetch/i.test(err.message) ? err.message
        : 'Rouh could not be reached. Check the connection and try again.';
      draw();
    });
  }
  function loadFixes() {
    return getJSON('/api/hold-help/corrections').then(function (j) {
      if (!j) return;
      D.fixes = j.corrections || [];
      if (D.tab === 'fixes') drawFixes();
    }).catch(function (err) {
      D.fixes = null;
      var box = $('htFixes');
      if (box && D.tab === 'fixes') {
        box.textContent = '';
        box.appendChild(el('p', 'ht-say bad', (err && err.message) || 'The corrections could not be read.'));
      }
    });
  }

  /* ---- what each entry says ---- */

  function every() {
    var out = [];
    ((D.data && D.data.areas) || []).forEach(function (a) { a.entries.forEach(function (e) { out.push(e); }); });
    return out;
  }
  function changed(e) { return !!(e.yours && (e.yours.say || e.yours.line)); }
  /** Whether the owner changed this text's words or its Guide links: what Changed by you shows. */
  function anyChange(e) { return changed(e) || linksChanged(e); }
  function linksChanged(e) { return !!(e.yours && e.yours.guide && e.yours.guide.length); }
  /** The Guide places a card links to now, in order: the owner's, else Rouh's. */
  function guideOf(e) { return (e.yours && e.yours.guide && e.yours.guide.length) ? e.yours.guide : (e.rouh.guide || []); }
  /** One place of the Guide by its name (`hold_help.places`), or null for one the Guide no longer has. */
  function placeOf(to) {
    if (!D.byPlace) {
      D.byPlace = {};
      ((D.data && D.data.places) || []).forEach(function (p) { D.byPlace[p.to] = p; });
    }
    return D.byPlace[to] || null;
  }
  function words(e, field) { return (e.yours && e.yours[field]) || e.rouh[field] || ''; }
  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }
  function grow(t) {
    t.style.height = 'auto';
    t.style.height = (t.scrollHeight + 2) + 'px';
  }

  /* ---- drawing ---- */

  function draw() {
    var body = $('helpTextsBody');
    if (!body || !D.open) return;
    body.textContent = '';
    if (D.error) {
      var bad = el('p', 'hb-say bad', D.error);
      bad.setAttribute('role', 'status');
      body.appendChild(bad);
      var again = el('button', 'ctl small', 'Try again');
      again.type = 'button';
      again.dataset.help = 's6-ht-again';
      again.addEventListener('click', function () { D.error = ''; draw(); load(); });
      body.appendChild(again);
      return;
    }
    if (!D.data) { body.appendChild(el('p', 'hb-empty', 'Reading the help texts…')); return; }
    var head = el('p', 'ht-head');
    head.id = 'htHead';
    body.appendChild(head);
    if (D.data.on === false) {
      body.appendChild(el('p', 'settings-help', 'Hold for help is switched off on this Rouh, so no card shows these words until it is on again (Evolution, Mutations).'));
    }
    gapsDraw(body);
    var tabs = el('div', 'ht-tabs');
    tabs.setAttribute('role', 'tablist');
    tabs.setAttribute('aria-label', 'Help texts');
    [['texts', 'Texts'], ['fixes', D.data.may_edit ? 'Your corrections' : 'Corrections']].forEach(function (t) {
      var b = el('button', 'ht-tab', t[1]);
      b.type = 'button';
      b.id = t[0] === 'texts' ? 'htTabTexts' : 'htTabFixes';
      b.setAttribute('role', 'tab');
      b.setAttribute('aria-controls', t[0] === 'texts' ? 'htTexts' : 'htFixes');
      b.setAttribute('aria-selected', D.tab === t[0] ? 'true' : 'false');
      if (t[0] === 'fixes') { var n = el('span', 'ht-n'); n.id = 'htFixN'; b.appendChild(n); }
      b.addEventListener('click', function () { tab(t[0]); });
      tabs.appendChild(b);
    });
    body.appendChild(tabs);

    var texts = el('div');
    texts.id = 'htTexts';
    texts.setAttribute('role', 'tabpanel');
    texts.setAttribute('aria-labelledby', 'htTabTexts');
    var tools = el('div', 'ht-tools');
    var find = el('input', 'ht-search');
    find.id = 'htSearch';
    find.type = 'search';
    find.autocomplete = 'off';
    find.placeholder = 'Find a help text, by name or words';
    find.setAttribute('aria-label', 'Find a help text, by name or words');
    find.value = D.q;
    find.addEventListener('input', function () { D.q = find.value.trim(); drawTexts(); });
    tools.appendChild(find);
    var only = el('label', 'ht-only');
    var box = el('input');
    box.type = 'checkbox';
    box.id = 'htOnly';
    box.checked = D.only;
    box.addEventListener('change', function () { D.only = box.checked; drawTexts(); });
    only.appendChild(box);
    only.appendChild(document.createTextNode(D.data.may_edit ? ' Changed by you' : ' Changed by the owner'));
    tools.appendChild(only);
    texts.appendChild(tools);
    var say = el('p', 'ht-say');
    say.id = 'htSay';
    say.setAttribute('role', 'status');
    texts.appendChild(say);
    var areas = el('div', 'ht-areas');
    areas.id = 'htAreas';
    texts.appendChild(areas);
    body.appendChild(texts);

    var fixes = el('div');
    fixes.id = 'htFixes';
    fixes.setAttribute('role', 'tabpanel');
    fixes.setAttribute('aria-labelledby', 'htTabFixes');
    body.appendChild(fixes);
    headDraw();
    tab(D.tab);
  }

  /* What people held that has no explanation of its own yet (`hold_help.gaps`): the card they saw said what
     the control says of itself and what it is part of, and the gap waits here to be written into
     rouh/hold_help.json. The landing's screen check refuses any it can see, so these are the rare ones only a
     person reached. */
  function gapsDraw(body) {
    var gaps = (D.data && D.data.gaps) || [];
    if (!gaps.length) return;
    var box = el('details', 'ht-gaps');
    box.id = 'htGaps';
    var sum = el('summary', null, plural(gaps.length, 'thing', 'things') + ' people held with no explanation of their own yet');
    box.appendChild(sum);
    box.appendChild(el('p', 'settings-help', 'Their card showed what the control says of itself and what it is part of. '
      + 'Ask Rouh to write them in a chat, such as: write the help texts that are missing.'));
    var ul = el('ul', 'ht-gap-list');
    gaps.forEach(function (g) {
      var li = el('li');
      li.appendChild(el('b', null, g.name));
      li.appendChild(el('span', 'ht-gap-where', (g.page ? 'on ' + g.page + ', ' : '') + plural(g.n, 'hold', 'holds')
        + (g.people > 1 ? ' by ' + g.people + ' people' : '')));
      li.appendChild(el('code', 'ht-gap-at', g.at));
      ul.appendChild(li);
    });
    box.appendChild(ul);
    body.appendChild(box);
  }

  function headDraw() {
    var h = $('htHead');
    if (!h || !D.data) return;
    var all = every(), mine = all.filter(anyChange).length;
    h.textContent = '';
    h.appendChild(el('b', null, plural(all.length, 'help text', 'help texts')));
    h.appendChild(document.createTextNode(' in ' + D.data.areas.length + ' areas, each A to Z: the words on the card that opens when you hold a button, a menu row or a page name, and the places in the Guide that card links to. '));
    var fixes = D.data.corrections || 0;
    h.appendChild(document.createTextNode(D.data.may_edit
      ? (mine ? 'Your words or links are in ' + mine + ' of them now' : 'Rouh’s own words and links are in all of them now')
        + (fixes === 2 ? ', and Your corrections keeps both changes you made, put back ones included. '
          : fixes > 2 ? ', and Your corrections keeps all ' + fixes + ' changes you made, put back ones included. '
          : fixes ? ', and Your corrections keeps the change you made. ' : '. ')
      : 'Only the owner of this Rouh changes these words and links.'));
    if (D.data.may_edit) {
      h.appendChild(el('span', 'ht-how', 'Type in any box: it saves by itself a moment after you stop (Save now does it at once), '
        + 'the card shows your words straight away, and Put back Rouh’s words undoes it. Each Guide link opens in a new tab; '
        + 'Add a Guide link, the arrows and Remove save at once.'));
    }
    var n = $('htFixN');
    if (n) {
      n.textContent = D.data.corrections ? String(D.data.corrections) : '';
      n.setAttribute('aria-label', plural(D.data.corrections || 0, 'correction', 'corrections'));
    }
  }

  function tab(which) {
    D.tab = which;
    var t = $('htTabTexts'), f = $('htTabFixes');
    if (t) t.setAttribute('aria-selected', which === 'texts' ? 'true' : 'false');
    if (f) f.setAttribute('aria-selected', which === 'fixes' ? 'true' : 'false');
    var texts = $('htTexts'), fixes = $('htFixes');
    if (texts) texts.hidden = which !== 'texts';
    if (fixes) fixes.hidden = which !== 'fixes';
    if (which === 'fixes') { drawFixes(); loadFixes(); } else drawTexts();
  }

  /** How many texts a group draws at a time. */
  var PAGE = 40;

  function group(id, title, rows, total, open) {
    var d = el('details', 'ht-area');
    d.open = open;
    var s = el('summary');
    s.appendChild(el('span', 'ht-area-name', title));
    s.appendChild(el('span', 'ht-area-n', total));
    d.appendChild(s);
    var list = el('ul', 'ht-list');
    d.appendChild(list);
    // Drawn only once its group is open, and PAGE at a time: with every control of Rouh explained (about 1,800
    // texts, 15 December 2026) the whole list at once was tens of thousands of parts, too heavy for a phone.
    var shown = 0;
    var more = el('button', 'ctl small ht-more');
    more.type = 'button';
    more.dataset.help = 's6-ht-more';
    more.addEventListener('click', function () { fill(); });
    function fill() {
      // Among names from every area, each says where it is: its own place, or its area.
      rows.slice(shown, shown + PAGE).forEach(function (e) { list.appendChild(entryRow(e, id === 'named' ? areaOf(e) : '')); });
      shown = Math.min(rows.length, shown + PAGE);
      list.querySelectorAll('textarea').forEach(function (t) { grow(/** @type {HTMLTextAreaElement} */ (t)); });
      var left = rows.length - shown;
      if (left > 0) {
        more.textContent = 'Show the next ' + Math.min(PAGE, left) + ' of ' + left + ' more';
        d.appendChild(more);
      } else if (more.parentNode) more.remove();
    }
    d.addEventListener('toggle', function () {
      if (!D.q && !D.only) D.opened[id] = d.open;
      if (d.open && !shown) fill();
    });
    if (open) fill();
    return d;
  }

  function drawTexts() {
    var box = $('htAreas');
    if (!box || !D.data) return;
    box.textContent = '';
    var q = D.q.toLowerCase(), found = 0, named = [];
    // Names first: a search for "You" finds the thing called You, not every text with "you" in it.
    if (q) every().forEach(function (e) { if ((!D.only || anyChange(e)) && e.name.toLowerCase().indexOf(q) >= 0) named.push(e); });
    named.sort(function (a, b) {
      return (a.name.toLowerCase() === q ? 0 : 1) - (b.name.toLowerCase() === q ? 0 : 1) || a.name.length - b.name.length;
    });
    if (named.length) {
      found += named.length;
      box.appendChild(group('named', 'Names with “' + D.q + '”', named, plural(named.length, 'text', 'texts'), true));
    }
    D.data.areas.forEach(function (a) {
      var rows = a.entries.filter(function (e) {
        if (D.only && !anyChange(e)) return false;
        if (named.indexOf(e) >= 0) return false;
        return !q || (words(e, 'say') + ' ' + words(e, 'line') + ' ' + (e.where || '')).toLowerCase().indexOf(q) >= 0;
      });
      if (!rows.length) return;
      found += rows.length;
      var mine = a.entries.filter(anyChange).length;
      var total = (q || D.only ? rows.length + ' of ' : '') + plural(a.entries.length, 'text', 'texts') + (mine ? ', ' + mine + (D.data.may_edit ? ' yours' : ' changed by the owner') : '');
      box.appendChild(group(a.id, a.name, rows, total, !!((D.only && !q) || D.opened[a.id] || (q && !named.length))));
    });
    var say = $('htSay');
    if (say) {
      say.textContent = (q || D.only) && found
        ? (named.length ? plural(named.length, 'name matches', 'names match')
          + (found > named.length ? ', and ' + plural(found - named.length, 'more text has', 'more texts have') + ' those words.' : '.')
          : plural(found, 'help text has', 'help texts have') + (q ? ' those words.' : ' your words.'))
        : '';
      say.hidden = !say.textContent;
    }
    if (!found) {
      var empty = el('div', 'ht-empty');
      empty.appendChild(el('b', null, D.only && !q ? (D.data.may_edit ? 'You have changed none yet.' : 'The owner has changed none yet.') : 'No help text has those words.'));
      var clear = el('button', 'ctl small', 'Show all help texts');
      clear.type = 'button';
      clear.dataset.help = 's6-ht-show-all';
      clear.addEventListener('click', function () {
        D.q = '';
        D.only = false;
        var f = /** @type {HTMLInputElement | null} */ ($('htSearch')), o = /** @type {HTMLInputElement | null} */ ($('htOnly'));
        if (f) f.value = '';
        if (o) o.checked = false;
        drawTexts();
      });
      empty.appendChild(clear);
      box.appendChild(empty);
    }
    requestAnimationFrame(function () {
      box.querySelectorAll('details[open] textarea').forEach(function (t) { grow(/** @type {HTMLTextAreaElement} */ (t)); });
    });
  }

  /** @param {any} e */
  function areaOf(e) {
    var found = '';
    (D.data.areas || []).forEach(function (a) { if (a.entries.indexOf(e) >= 0) found = a.name; });
    return found ? 'under “' + found + '”' : '';
  }

  /** @param {any} e @param {string} [area] */
  function entryRow(e, area) {
    var li = el('li', 'ht-entry');
    li.setAttribute('data-key', e.key);
    var name = el('div', 'ht-name', e.name);
    // Where it sits, for the names more than one control shares ("Cancel", "Close").
    if (e.where || area) name.appendChild(el('span', 'ht-where', e.where || area));
    var mark = el('span', 'ht-mine', D.data.may_edit ? 'Your words' : 'The owner’s words');
    mark.hidden = !changed(e);
    name.appendChild(mark);
    li.appendChild(name);
    var fields = [['say', 'What a hold on ' + e.name + ' says']];
    if (e.rouh.line) fields.push(['line', 'The short line for ' + e.name + ', shown when the pointer rests on it']);
    var editors = [];
    fields.forEach(function (f) {
      // A caption only where there are two boxes to tell apart.
      if (e.rouh.line) {
        li.appendChild(el('div', 'ht-label', f[0] === 'line' ? 'Short line, when the pointer rests on it' : 'On the card a hold opens'));
      }
      var t = /** @type {HTMLTextAreaElement} */ (el('textarea', 'ht-box' + (f[0] === 'line' ? ' ht-line' : '')));
      t.rows = f[0] === 'line' ? 1 : 2;
      t.value = words(e, f[0]);
      t.setAttribute('aria-label', f[1]);
      t.maxLength = f[0] === 'line' ? 200 : 1200;
      t.readOnly = !D.data.may_edit;
      li.appendChild(t);
      editors.push({ field: f[0], box: t, saved: t.value, timer: 0 });
    });
    var kept = el('p', 'ht-kept');
    kept.hidden = true;
    li.appendChild(kept);
    var rouhFold = el('details', 'ht-rouh');
    rouhFold.appendChild(el('summary', null, 'Show what Rouh wrote'));
    var rouhSay = el('p', null, e.rouh.say);
    rouhFold.appendChild(rouhSay);
    if (e.rouh.line) rouhFold.appendChild(el('p', 'ht-rouh-line', 'Short line: ' + e.rouh.line));
    rouhFold.hidden = !changed(e);
    var linksBox = linksBlock(e, li);
    if (!D.data.may_edit) {
      li.appendChild(rouhFold);
      li.appendChild(linksBox);
      return li;
    }
    var row = el('div', 'ht-row');
    var state = el('span', 'ht-state', '');
    state.setAttribute('role', 'status');
    var back = el('button', 'ctl small ht-back', 'Put back Rouh’s words');
    back.type = 'button';
    back.hidden = !changed(e);
    var save = el('button', 'ctl small primary ht-save', 'Save now');
    save.type = 'button';
    save.hidden = true;
    row.appendChild(back);
    row.appendChild(state);
    row.appendChild(save);
    li.appendChild(row);
    li.appendChild(rouhFold);
    li.appendChild(linksBox);

    function dirty() { return editors.some(function (x) { return x.box.value.trim() !== x.saved; }); }
    function said(cls, words) {
      state.className = 'ht-state' + (cls ? ' ' + cls : '');
      state.textContent = words;
      if (cls) { save.disabled = false; save.textContent = 'Save now'; }
    }
    function after() {
      var mine = changed(e);
      mark.hidden = !mine;
      back.hidden = !mine;
      rouhFold.hidden = !mine;
      save.hidden = !dirty();
      headDraw();
      var area = li.closest('.ht-area');
      if (area) {
        var n = area.querySelector('.ht-area-n');
        var a = D.data.areas.filter(function (x) { return x.entries.indexOf(e) >= 0; })[0];
        if (n && a && !D.q && !D.only) {
          var m = a.entries.filter(anyChange).length;
          n.textContent = plural(a.entries.length, 'text', 'texts') + (m ? ', ' + m + ' yours' : '');
        }
      }
    }
    function send(x, how) {
      clearTimeout(x.timer);
      var v = x.box.value.trim();
      if (how !== 'reset' && v === x.saved) return Promise.resolve();
      if (!v && how === 'auto') return Promise.resolve();
      if (!v && how !== 'reset') {
        said('bad', 'Not saved: an explanation cannot be empty.');
        kept.hidden = false;
        kept.textContent = 'Kept for now: ' + x.saved;
        save.hidden = false;
        return Promise.resolve();
      }
      kept.hidden = true;
      said('', 'Saving…');
      save.disabled = true;
      save.textContent = 'Saving…';
      return fetch('/api/hold-help/texts', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },  // the token is put on by csrf.js
        body: JSON.stringify({ key: e.key, field: x.field, words: v, how: how === 'reset' ? 'reset' : 'typed' })
      }).then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (!r.ok) throw new Error((j && j.error) || 'The server said ' + r.status + '.');
          return j;
        });
      }).then(function (j) {
        e.yours = j.yours || {};
        var now = x.field === 'say' ? j.say : j.line;
        x.saved = String(now || '');
        // The words as kept (spaces made single); unless more was typed while it was saved.
        if (how === 'reset' || x.box.value.trim() === v) x.box.value = x.saved;
        grow(x.box);
        if (D.data) D.data.corrections = (D.data.corrections || 0) + 1;
        D.fixes = null;
        said('ok', how === 'reset' ? 'Rouh’s words are back: hold “' + e.name + '” to see them'
          : 'Saved: hold “' + e.name + '” to see your words');
        after();
        if (window.RouhHoldHelp && window.RouhHoldHelp.words) {
          window.RouhHoldHelp.words(e.key, { say: words(e, 'say'), line: words(e, 'line') });
        }
      }).catch(function (err) {
        said('bad', 'Not saved: ' + ((err && err.message && !/fetch/i.test(err.message)) ? err.message
          : 'Rouh could not be reached. Your words are still here; press Save to try again.'));
        save.hidden = false;
      });
    }
    function sendAll(how) {
      return editors.reduce(function (p, x) { return p.then(function () { return send(x, how); }); }, Promise.resolve());
    }
    editors.forEach(function (x) {
      x.box.addEventListener('input', function () {
        grow(x.box);
        save.hidden = !dirty();
        said('', dirty() ? 'Saves by itself in a moment' + (KEYS ? ' (or Ctrl+Enter)' : '') : '');
        clearTimeout(x.timer);
        x.timer = window.setTimeout(function () { send(x, 'auto'); }, WAIT);
      });
      x.box.addEventListener('blur', function () { if (x.box.value.trim() !== x.saved) send(x); });
      x.box.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); sendAll(); }
      });
    });
    save.addEventListener('click', function () {
      // Answer the press at once; the row says Saved or Not saved when the server has answered.
      save.disabled = true;
      save.textContent = 'Saving…';
      sendAll();
    });
    back.addEventListener('click', function () {
      editors.forEach(function (x) { clearTimeout(x.timer); });
      var todo = editors.filter(function (x) { return e.yours && e.yours[x.field]; });
      todo.reduce(function (p, x) { return p.then(function () { return send(x, 'reset'); }); }, Promise.resolve());
    });
    return li;
  }

  /* The Guide links of one text (the owner, 16 December 2026): where its card sends people, most relevant
     first, each a real link. The owner adds, removes and reorders them; each change saves at once, is kept
     in Your corrections, and shows on this page's cards at once. A card always links somewhere: the last
     link cannot be removed, and Put back Rouh's links undoes the owner's. */
  function linksBlock(e, li) {
    var box = el('div', 'ht-links');
    var head = el('div', 'ht-links-head');
    var label = el('span', 'ht-label', 'Guide links on its card, most relevant first');
    label.id = 'htLinks-' + e.key.replace(/[^a-z0-9-]/gi, '-');
    head.appendChild(label);
    var mine = el('span', 'ht-mine', D.data.may_edit ? 'Your links' : 'The owner’s links');
    head.appendChild(mine);
    box.appendChild(head);
    var list = el('ol', 'ht-link-list');
    list.setAttribute('aria-labelledby', label.id);
    box.appendChild(list);
    var state = el('span', 'ht-state', '');
    state.setAttribute('role', 'status');
    var tools = el('div', 'ht-link-tools');
    var add = el('button', 'ctl small ht-link-add', 'Add a Guide link');
    add.type = 'button';
    var back = el('button', 'ctl small ht-link-back', 'Put back Rouh’s links');
    back.type = 'button';
    var picker = el('div', 'ht-link-pick');
    picker.hidden = true;
    if (D.data.may_edit) {
      tools.appendChild(add);
      tools.appendChild(back);
      tools.appendChild(state);
      box.appendChild(tools);
      box.appendChild(picker);
    }

    function draw() {
      var got = guideOf(e);
      mine.hidden = !linksChanged(e);
      back.hidden = !linksChanged(e);
      add.hidden = got.length >= (D.data.links_most || 5);
      list.textContent = '';
      got.forEach(function (to, i) {
        var p = placeOf(to);
        var row = el('li', 'ht-link');
        var words = el('span', 'ht-link-words');
        var a = el('a', 'ht-link-a', p ? p.label : to);
        a.href = p ? p.route : '/guide';
        a.target = '_blank';
        a.rel = 'noopener';
        words.appendChild(a);
        words.appendChild(el('span', 'ht-link-where', p ? (p.kind === 'topic' ? 'A whole topic: every tip in it' : p.where)
          : 'No longer in the Guide: remove it or pick another'));
        row.appendChild(words);
        if (D.data.may_edit) {
          var acts = el('span', 'ht-link-acts');
          [['up', 'Move up', i === 0], ['down', 'Move down', i === got.length - 1], ['remove', 'Remove', got.length < 2]]
            .forEach(function (b) {
              var btn = el('button', 'ht-link-btn ht-link-' + b[0]);
              btn.type = 'button';
              btn.setAttribute('aria-label', b[1] + ': ' + (p ? p.label : to));
              btn.title = b[0] === 'remove' && got.length < 2 ? 'A card always links to the Guide: add another first' : b[1];
              btn.disabled = !!b[2];
              btn.innerHTML = b[0] === 'up' ? '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M6 15l6-6 6 6"/></svg>'
                : b[0] === 'down' ? '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>'
                : '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
              btn.addEventListener('click', function () {
                var next = got.slice();
                if (b[0] === 'remove') next.splice(i, 1);
                else { var j = b[0] === 'up' ? i - 1 : i + 1; next[i] = got[j]; next[j] = got[i]; }
                send(next, 'typed', b[0] === 'remove' ? 'Removed' : 'Moved', b[0] === 'remove' ? '' : next[b[0] === 'up' ? i - 1 : i + 1]);
              });
              acts.appendChild(btn);
            });
          row.appendChild(acts);
        }
        list.appendChild(row);
      });
    }
    function said(cls, words) {
      state.className = 'ht-state' + (cls ? ' ' + cls : '');
      state.textContent = words;
    }
    function send(next, how, done, focus) {
      said('', 'Saving…');
      return fetch('/api/hold-help/texts', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },  // the token is put on by csrf.js
        body: JSON.stringify({ key: e.key, field: 'guide', links: next, how: how })
      }).then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (!r.ok) throw new Error((j && j.error) || 'The server said ' + r.status + '.');
          return j;
        });
      }).then(function (j) {
        e.yours = j.yours || {};
        if (D.data) D.data.corrections = (D.data.corrections || 0) + 1;
        D.fixes = null;
        draw();
        said('ok', how === 'reset' ? 'Rouh’s links are back' : done + ': hold “' + e.name + '” to see its links');
        headDraw();
        if (window.RouhHoldHelp && window.RouhHoldHelp.words) window.RouhHoldHelp.words(e.key, { links: j.links || [] });
        // Keep the focus on the same link's control after a move.
        if (focus) {
          var at = guideOf(e).indexOf(focus), row = list.children[at];
          var btn = row && row.querySelector('.ht-link-btn:not([disabled])');
          if (btn) /** @type {HTMLElement} */ (btn).focus();
        } else { add.focus(); }
      }).catch(function (err) {
        said('bad', 'Not saved: ' + ((err && err.message && !/fetch/i.test(err.message)) ? err.message
          : 'Rouh could not be reached. Try again in a moment.'));
      });
    }
    /* Every place of the Guide, as the Guide orders it: each topic, then its tips, each tip's sections
       under it, so the right one is found by reading down or by typing its first letters. */
    function openPicker() {
      picker.textContent = '';
      var lab = el('label', 'ht-label', 'Which part of the Guide');
      var sel = /** @type {HTMLSelectElement} */ (el('select', 'ht-link-select'));
      sel.id = 'htPick-' + e.key.replace(/[^a-z0-9-]/gi, '-');
      lab.htmlFor = sel.id;
      var have = guideOf(e), group = null;
      sel.appendChild(new Option('Choose a topic, tip or section', ''));
      (D.data.places || []).forEach(function (p) {
        if (p.kind === 'topic') {
          group = document.createElement('optgroup');
          group.label = p.label;
          sel.appendChild(group);
        }
        var words = p.kind === 'topic' ? 'The whole topic: ' + p.label
          : p.kind === 'section' ? '\u2003Section: ' + p.label : p.label;
        var o = new Option(words, p.to);
        o.disabled = have.indexOf(p.to) >= 0;
        (group || sel).appendChild(o);
      });
      var go = el('button', 'ctl small primary', 'Add it');
      go.type = 'button';
      go.disabled = true;
      var stop = el('button', 'ctl small', 'Cancel');
      stop.type = 'button';
      sel.addEventListener('change', function () { go.disabled = !sel.value; });
      go.addEventListener('click', function () {
        if (!sel.value) return;
        picker.hidden = true;
        add.hidden = false;
        send(guideOf(e).concat([sel.value]), 'typed', 'Added');
      });
      stop.addEventListener('click', function () { picker.hidden = true; add.hidden = false; add.focus(); });
      var row = el('div', 'ht-link-pick-row');
      row.appendChild(sel);
      row.appendChild(go);
      row.appendChild(stop);
      picker.appendChild(lab);
      picker.appendChild(row);
      picker.hidden = false;
      add.hidden = true;
      sel.focus();
    }
    add.addEventListener('click', openPicker);
    back.addEventListener('click', function () { send(e.rouh.guide || [], 'reset', ''); });
    draw();
    return box;
  }

  function when(at) {
    try {
      return new Date((at || 0) * 1000).toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric',
                                                                     hour: '2-digit', minute: '2-digit' });
    } catch (err) { return new Date((at || 0) * 1000).toISOString(); }
  }

  function drawFixes() {
    var box = $('htFixes');
    if (!box) return;
    box.textContent = '';
    if (D.fixes === null) { box.appendChild(el('p', 'hb-empty', 'Reading your corrections…')); return; }
    var keys = {};
    D.fixes.forEach(function (c) { keys[c.key] = 1; });
    var sum = el('div', 'ht-sum');
    var n = Object.keys(keys).length;
    sum.appendChild(el('p', null, D.fixes.length
      ? plural(D.fixes.length, 'correction', 'corrections') + ' on ' + plural(n, 'help text', 'help texts') + ', newest first.'
      : 'Nothing corrected yet. Download keeps Rouh’s words for every text.'));
    var dl = el('a', 'ctl small ht-dl', 'Download all (JSON)');
    dl.href = '/api/hold-help/export';
    dl.setAttribute('download', '');
    var csv = el('a', 'ctl small ht-dl', 'Corrections as a spreadsheet (CSV)');
    csv.href = '/api/hold-help/export?format=csv';
    csv.setAttribute('download', '');
    var dls = el('div', 'ht-dls');
    dls.appendChild(dl);
    dls.appendChild(csv);
    sum.appendChild(dls);
    box.appendChild(sum);
    if (!D.fixes.length) {
      var empty = el('div', 'ht-empty');
      empty.appendChild(el('b', null, 'No corrections yet.'));
      empty.appendChild(document.createTextNode('Change any help text under Texts and it is kept here, with the words before beside yours and Rouh’s first words.'));
      box.appendChild(empty);
      return;
    }
    var list = el('ol', 'ht-fixes');
    D.fixes.forEach(function (c) {
      var li = el('li', 'ht-fix' + (c.field === 'guide' ? ' ht-fix-links' : ''));
      var top = el('div', 'ht-fix-top');
      top.appendChild(el('b', null, c.name + (c.field === 'line' ? ', short line' : c.field === 'guide' ? ', Guide links' : '')));
      top.appendChild(el('span', null, (areaName(c.area) ? areaName(c.area) + ' · ' : '') + when(c.at)
        + (c.how === 'reset' ? (c.field === 'guide' ? ' · Rouh’s links put back' : ' · Rouh’s words put back') : '')));
      li.appendChild(top);
      if (c.rouh && c.rouh !== c.was) {
        var then = el('div', 'ht-side ht-then');
        then.appendChild(el('span', 'ht-who', c.field === 'guide' ? 'Rouh’s links' : 'Rouh’s words'));
        then.appendChild(el('del', null, c.rouh));
        li.appendChild(then);
      }
      var was = el('div', 'ht-side ht-was');
      was.appendChild(el('span', 'ht-who', c.rouh === c.was ? (c.field === 'guide' ? 'Rouh’s links' : 'Rouh’s words') : 'Before'));
      was.appendChild(el('del', null, c.was));
      li.appendChild(was);
      var now = el('div', 'ht-side ht-now');
      now.appendChild(el('span', 'ht-who', c.how === 'reset' ? 'Back to' : c.field === 'guide' ? (D.data && D.data.may_edit ? 'You chose' : 'The owner chose') : (D.data && D.data.may_edit ? 'You wrote' : 'The owner wrote')));
      now.appendChild(el('ins', null, c.now));
      li.appendChild(now);
      if (c.first && c.first !== c.was) {
        var f = el('details', 'ht-first');
        f.appendChild(el('summary', null, 'Rouh’s first words, before its own rewrite'));
        f.appendChild(el('p', null, c.first));
        li.appendChild(f);
      }
      list.appendChild(li);
    });
    box.appendChild(list);
  }
  function areaName(id) {
    var a = ((D.data && D.data.areas) || []).filter(function (x) { return x.id === id; })[0];
    return a ? a.name : '';
  }

  /* ---- shown and left ---- */

  function shownNow() {
    if (D.open) return;
    D.open = true;
    D.error = '';
    draw();
    load();
  }
  function hiddenNow() { D.open = false; }

  window.RouhHelpTexts = { shown: shownNow, hidden: hiddenNow, reload: load };
})();
