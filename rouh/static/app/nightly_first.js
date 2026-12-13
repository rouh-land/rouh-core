/* The nightly feature run explains itself once, the first time it has run (task 98, gap G4).
 *
 * Outside the chain, like app/new_owner.js, and imported by app.js after it. A while after the page
 * opens it asks `/api/evolution/nightly/first` (`rouh/web/nightly_run.py`, `nightly_feature.first_run`);
 * when the person has a first night they were not told about, one dialog says what the run does, that it
 * changes Rouh's own code, what it may really spend, and that it can be paused, with Keep it on and
 * Pause it. Closed any way, it is put away on the server for good, so it is said once on every device.
 *
 * The morning after one of a person's first nights that built something (task 197, step 197-12), it
 * asks `/api/evolution/nightly/morning` first (`nightly_feature.morning`) and says that instead: what
 * each gene the night built does, why Rouh built it and where to find it, whether it is on, with Keep it
 * and Turn it off (the gene's own answers, `POST /api/evolution/genes/<id>/answer`) and Take it out (its
 * page in Mutations, where Reject asks why and takes its code out); on the first such morning the
 * first night's explanation is its last block, so the person meets one dialog, not two. Closed any
 * way, that morning is put away for good.
 */
import { el } from 'app/helpers.js';
import { goToAddress } from 'app/cards.js';

var API = '/api/evolution/nightly/first';
var MORNING = '/api/evolution/nightly/morning';
/* Its own few styles, on the page's tokens, kept here so the dialog is one file. */
var STYLE = [
  '.nightly-first-form { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; padding: 20px; }',
  '.nightly-first-form h2 { margin: 0; font-size: 17px; line-height: 1.3; text-wrap: balance; }',
  '.nightly-first-lede { margin: 0; font-size: 13.5px; line-height: 1.5; color: var(--dim); }',
  '.nightly-first-list { display: grid; gap: 4px; margin: 0; }',
  '.nightly-first-list dt { margin: 8px 0 0; font-size: 13px; font-weight: 650; color: var(--text); }',
  '.nightly-first-list dt:first-child { margin-top: 0; }',
  '.nightly-first-list dd { margin: 0; font-size: 13px; line-height: 1.5; color: var(--dim); }',
  '.nightly-first-said { margin: 0; font-size: 13px; font-weight: 600; color: var(--text); }',
  '.nightly-first-actions { flex-wrap: wrap; align-items: center; }',
  '.nightly-first-open {',
  '  margin-right: auto; display: inline-flex; align-items: center; min-height: 44px;',
  '  font-size: 13px; color: var(--accent); text-decoration: underline; text-underline-offset: 3px;',
  '}',
  '.nightly-first-open:focus-visible, .nightly-first-actions .ctl:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }',
  '.nightly-first-actions .ctl { min-height: 44px; padding-inline: 16px; }',
  '@media (max-width: 480px) {',
  '  .nightly-first-actions { justify-content: stretch; }',
  '  .nightly-first-open { width: 100%; margin-right: 0; }',
  '  .nightly-first-actions .ctl { flex: 1 1 0; }',
  '}'
].join('\n');

/** How long after the page opens it asks, so the screen has settled first. */
var AFTER = 2500;

/** @param {Record<string, any> | null} body @param {string} [url] @returns {Promise<any>} */
function call(body, url) {
  /** @type {RequestInit} */
  var init = { credentials: 'same-origin', cache: 'no-store' };
  if (body) {
    init.method = 'POST';
    init.headers = { 'Content-Type': 'application/json' };
    init.body = JSON.stringify(body);
  }
  return fetch(url || API, init).then(function (r) { return r.ok ? r.json() : null; });
}

/** @param {number} t */
function when(t) {
  try {
    return new Date(t * 1000).toLocaleString(undefined, { weekday: 'long', hour: '2-digit', minute: '2-digit' });
  } catch (err) { return ''; }
}

/** @param {{night: number, started_at: number, state: string, spend: string, at: string}} d */
function show(d) {
  if (document.getElementById('nightlyFirstDialog') || document.querySelector('dialog[open]')) return;
  if (!document.getElementById('nightlyFirstStyle')) {
    var st = el('style');
    st.id = 'nightlyFirstStyle';
    st.textContent = STYLE;
    document.head.appendChild(st);
  }
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'one-dialog nightly-first'));
  dlg.id = 'nightlyFirstDialog';
  dlg.setAttribute('aria-labelledby', 'nightlyFirstHead');
  dlg.setAttribute('aria-describedby', 'nightlyFirstLede');
  var form = el('form', 'nightly-first-form');
  form.setAttribute('method', 'dialog');
  var head = el('h2', null, 'Rouh has started building new features for itself');
  head.id = 'nightlyFirstHead';
  form.appendChild(head);
  var started = when(d.started_at);
  var lede = el('p', 'nightly-first-lede', 'Its nightly feature run started for the first time'
    + (started ? ' on ' + started : '') + '. It runs every night at ' + (d.at || '04:30') + ' while it is on.');
  lede.id = 'nightlyFirstLede';
  form.appendChild(lede);
  var list = el('dl', 'nightly-first-list');
  // Every word of Rouh's own explained where a newcomer first meets it (workspace task 197, step 197-22).
  [['What it does', 'Picks ideas from the Incubator (Rouh’s list of ideas for itself, yours included), builds each as a new gene (one new ability of Rouh’s) and puts it on trial in Mutations (the page where new abilities wait for your yes or no).'],
    ['It changes Rouh’s own code', 'Each one is tested, and live by morning. Rejecting one in Mutations (Changes) takes its code out again, so Rouh is as it was.'],
    ['What it may spend', d.spend],
    ['You can pause it', 'Here, or at any time on the Nightly run page in Evolution.']].forEach(function (row) {
    list.appendChild(el('dt', null, row[0]));
    list.appendChild(el('dd', null, row[1]));
  });
  form.appendChild(list);
  var said = el('p', 'nightly-first-said');
  said.setAttribute('role', 'status');
  said.hidden = true;
  form.appendChild(said);
  var acts = el('div', 'one-actions nightly-first-actions');
  var open = /** @type {HTMLAnchorElement} */ (el('a', 'nightly-first-open', 'Open the nightly run'));
  open.href = '/evolution/nightly';
  var pause = /** @type {HTMLButtonElement} */ (el('button', 'ctl small', 'Pause it'));
  pause.type = 'button';
  var keep = /** @type {HTMLButtonElement} */ (el('button', 'ctl small primary', d.state === 'paused' ? 'Close' : 'Keep it on'));
  keep.setAttribute('value', 'keep');
  if (d.state === 'paused') { pause.hidden = true; }
  acts.appendChild(open);
  acts.appendChild(pause);
  acts.appendChild(keep);
  form.appendChild(acts);
  dlg.appendChild(form);

  var put = false;
  function putAway() {
    if (put) return;
    put = true;
    call({ seen: true }).catch(function () {});
  }
  open.addEventListener('click', function (e) {
    e.preventDefault();
    putAway();
    dlg.close();
    goToAddress('/evolution/nightly');
  });
  pause.addEventListener('click', function () {
    pause.disabled = true;
    call({ pause: true }).then(function (j) {
      put = true;
      said.hidden = false;
      said.textContent = j && j.paused
        ? 'Paused. No night starts until you turn it on again on the Nightly run page.'
        : 'It could not be paused just now. Pause it on the Nightly run page.';
      pause.hidden = true;
      keep.textContent = 'Close';
      keep.focus();
    }, function () {
      pause.disabled = false;
      said.hidden = false;
      said.textContent = 'It could not be paused just now. Pause it on the Nightly run page.';
    });
  });
  dlg.addEventListener('close', function () { putAway(); dlg.remove(); });
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  document.body.appendChild(dlg);
  try { dlg.showModal(); } catch (err) { dlg.setAttribute('open', ''); }
  keep.focus();
}

/* ---------- the morning after one of the first nights ---------- */

var MORNING_STYLE = [
  '.nightly-morning { max-height: calc(100dvh - 32px); }',
  '.nightly-morning .nightly-first-form { grid-template-rows: auto minmax(0, 1fr) auto; max-height: inherit; padding: 0; gap: 0; }',
  '.nightly-morning-head { display: grid; gap: 6px; padding: 20px 20px 8px; }',
  '.nightly-morning-list { overflow: auto; display: grid; gap: 12px; padding: 4px 20px 12px; min-height: 0; }',
  '.nightly-morning-gene { display: grid; gap: 8px; padding: 14px; border: 1px solid var(--line); border-radius: var(--radius-s, 6px); background: var(--panel-2); }',
  '.nightly-morning-gene h3 { margin: 0; font-size: 15px; line-height: 1.35; overflow-wrap: anywhere; }',
  '.nightly-morning-kind { margin: 0; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; font-size: 12px; color: var(--dim); }',
  '.nightly-morning-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 4px; }',
  '.nightly-morning-kind.on .nightly-morning-dot { background: var(--good); }',
  '.nightly-morning-kind.off .nightly-morning-dot { border: 1.5px solid var(--dim); }',
  '.nightly-morning-gene dd, .nightly-morning-gene dt { overflow-wrap: anywhere; }',
  '.nightly-morning-acts { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }',
  '.nightly-morning-acts .ctl { min-height: 44px; padding-inline: 16px; }',
  '.nightly-morning-acts a.nightly-morning-out { margin-left: auto; }',
  '.nightly-morning-acts a { min-height: 44px; display: inline-flex; align-items: center; font-size: 13px;',
  '  color: var(--accent); text-decoration: underline; text-underline-offset: 3px; }',
  '.nightly-morning-acts a:focus-visible, .nightly-morning-acts .ctl:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }',
  '.nightly-first-said.bad { color: var(--bad); }',
  '.nightly-morning .ctl { justify-content: center; text-align: center; }',
  '.nightly-morning-every { display: grid; gap: 4px; padding-top: 12px; border-top: 1px solid var(--line-soft, var(--line)); }',
  '.nightly-morning-every p { margin: 0; font-size: 13px; line-height: 1.5; color: var(--dim); }',
  '.nightly-morning-every strong { color: var(--text); font-weight: 650; }',
  '.nightly-morning-once { margin: 0; width: 100%; font-size: 12px; color: var(--dim); }',
  '.nightly-morning .nightly-first-actions { padding: 12px 20px 16px; border-top: 1px solid var(--line-soft, var(--line)); margin: 0; }',
  '@media (max-width: 480px) {',
  '  .nightly-morning-acts .ctl { flex: 1 1 calc(50% - 4px); }',
  '  .nightly-morning-acts a { flex: 0 1 auto; }',
  '  .nightly-morning-acts a.nightly-morning-out { margin-left: 0; }',
  '}'
].join('\n');

/** @param {any} g @param {boolean} one @returns {HTMLElement} */
function geneBlock(g, one) {
  var box = el('article', 'nightly-morning-gene');
  var head = el('h3', null, g.name);
  head.id = 'nightlyMorningGene' + g.id;
  box.setAttribute('aria-labelledby', head.id);
  box.appendChild(head);
  var kind = el('p', 'nightly-morning-kind');
  if (g.kind) kind.appendChild(el('span', null, g.kind));
  var state = el('span');
  state.appendChild(el('span', 'nightly-morning-dot'));
  var stateWords = document.createTextNode('');
  state.appendChild(stateWords);
  kind.appendChild(state);
  box.appendChild(kind);
  /** @param {boolean} on */
  function stateIs(on) {
    g.on = on;
    kind.className = 'nightly-morning-kind ' + (on ? 'on' : 'off');
    stateWords.textContent = on ? 'On' : 'Off';
  }
  stateIs(!!g.on);
  var list = el('dl', 'nightly-first-list');
  [['What it does', g.what], ['Why Rouh built it', g.why], ['Where to find it', g.find]].forEach(function (row) {
    if (!row[1]) return;
    list.appendChild(el('dt', null, row[0]));
    list.appendChild(el('dd', null, row[1]));
  });
  box.appendChild(list);
  var acts = el('div', 'nightly-morning-acts');
  var keep = /** @type {HTMLButtonElement} */ (el('button', 'ctl small' + (one ? ' primary' : ''), 'Keep it'));
  keep.type = 'button';
  var flip = /** @type {HTMLButtonElement} */ (el('button', 'ctl small', g.on ? 'Turn it off' : 'Turn it on'));
  flip.type = 'button';
  var out = /** @type {HTMLAnchorElement} */ (el('a', null, 'Take it out'));
  out.href = g.address;
  out.title = 'Its page in Mutations (Changes), where Reject takes its code out of Rouh';
  out.className = 'nightly-morning-out';
  var page = /** @type {HTMLAnchorElement} */ (el('a', null, 'Open its page'));
  page.href = g.address;
  keep.hidden = !!g.kept || !g.on;
  acts.appendChild(keep);
  acts.appendChild(flip);
  acts.appendChild(page);
  acts.appendChild(out);
  box.appendChild(acts);
  var said = el('p', 'nightly-first-said');
  said.setAttribute('role', 'status');
  said.hidden = true;
  box.appendChild(said);
  /** @param {string} answer @param {HTMLButtonElement} btn @param {() => void} done */
  function answer(answer, btn, done) {
    btn.disabled = true;
    fetch('/api/evolution/genes/' + encodeURIComponent(String(g.id)) + '/answer', {
      method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ answer: answer })
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, j: j }; });
    }).then(function (got) {
      btn.disabled = false;
      said.hidden = false;
      said.classList.toggle('bad', !got.ok);
      if (!got.ok) {
        said.textContent = ((got.j && (got.j.error || got.j.why)) || 'That could not be done just now.')
          + ' You can do it on its page in Mutations (Changes).';
        return;
      }
      done();
    }, function () {
      btn.disabled = false;
      said.hidden = false;
      said.classList.add('bad');
      said.textContent = 'That could not be done just now. You can do it on its page in Mutations (Changes).';
    });
  }
  keep.addEventListener('click', function () {
    answer('keep', keep, function () {
      stateIs(true);
      g.kept = true;
      keep.hidden = true;
      flip.textContent = 'Turn it off';
      said.textContent = 'Kept. ' + g.name + ' stays on.';
    });
  });
  flip.addEventListener('click', function () {
    var on = !g.on;
    answer(on ? 'turn_on' : 'turn_off', flip, function () {
      stateIs(on);
      keep.hidden = !!g.kept || !on;
      flip.textContent = on ? 'Turn it off' : 'Turn it on';
      said.textContent = on ? 'Turned on again.'
        : 'Turned off, at once. Its code is kept; turn it on again here or in Mutations (Changes).';
    });
  });
  [page, out].forEach(function (a) {
    a.addEventListener('click', function (e) {
      e.preventDefault();
      var dlg = box.closest('dialog');
      if (dlg) /** @type {HTMLDialogElement} */ (dlg).close();
      goToAddress(g.address);
    });
  });
  return box;
}

/** @param {{night: number, genes: any[], first: boolean, state: string, spend: string, at: string}} d */
function showMorning(d) {
  if (document.getElementById('nightlyFirstDialog') || document.querySelector('dialog[open]')) return;
  [['nightlyFirstStyle', STYLE], ['nightlyMorningStyle', MORNING_STYLE]].forEach(function (pair) {
    if (document.getElementById(pair[0])) return;
    var st = el('style');
    st.id = pair[0];
    st.textContent = pair[1];
    document.head.appendChild(st);
  });
  var genes = d.genes || [];
  var one = genes.length === 1;
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'one-dialog nightly-first nightly-morning'));
  dlg.id = 'nightlyFirstDialog';
  dlg.setAttribute('aria-labelledby', 'nightlyMorningHead');
  dlg.setAttribute('aria-describedby', 'nightlyMorningLede');
  var form = el('form', 'nightly-first-form');
  form.setAttribute('method', 'dialog');
  var top = el('div', 'nightly-morning-head');
  var head = el('h2', null, 'While you slept, Rouh built ' + (one ? '1 thing' : genes.length + ' things') + ' for you');
  head.id = 'nightlyMorningHead';
  top.appendChild(head);
  var lede = el('p', 'nightly-first-lede', 'Night ' + d.night + ' changed Rouh’s own code, tested '
    + (one ? 'it' : 'each') + ' in a copy of Rouh, and made it live. Keep what you like; turn off what you do not.');
  lede.id = 'nightlyMorningLede';
  top.appendChild(lede);
  form.appendChild(top);
  var list = el('div', 'nightly-morning-list');
  genes.forEach(function (g) { list.appendChild(geneBlock(g, one)); });
  var pause = null;
  if (d.first) {
    var every = el('div', 'nightly-morning-every');
    var line = el('p');
    line.appendChild(el('strong', null, 'Rouh does this every night at ' + (d.at || '04:30') + '. '));
    line.appendChild(document.createTextNode(d.spend || ''));
    every.appendChild(line);
    every.appendChild(el('p', null, 'You can pause it here, or any time later on its Nightly run page.'));
    list.appendChild(every);
  }
  form.appendChild(list);
  var said = el('p', 'nightly-first-said');
  said.setAttribute('role', 'status');
  said.hidden = true;
  var acts = el('div', 'one-actions nightly-first-actions');
  acts.appendChild(el('p', 'nightly-morning-once', 'Shown once: closed any way, it does not come back on any device. Everything it built stays listed on one page, where each can be taken out.'));
  var open = /** @type {HTMLAnchorElement} */ (el('a', 'nightly-first-open', 'See everything it built'));
  open.href = '/evolution/mutations';
  acts.appendChild(open);
  if (d.first && d.state !== 'paused') {
    pause = /** @type {HTMLButtonElement} */ (el('button', 'ctl small', 'Pause the nightly run'));
    pause.type = 'button';
    acts.appendChild(pause);
  }
  var close = /** @type {HTMLButtonElement} */ (el('button', 'ctl small' + (one ? '' : ' primary'), 'Close'));
  close.setAttribute('value', 'close');
  acts.appendChild(close);
  form.appendChild(acts);
  dlg.appendChild(form);

  var put = false;
  function putAway() {
    if (put) return;
    put = true;
    call({ seen: d.night }, MORNING).catch(function () {});
  }
  open.addEventListener('click', function (e) {
    e.preventDefault();
    dlg.close();
    goToAddress('/evolution/mutations');
  });
  if (pause) {
    var p = pause;
    p.addEventListener('click', function () {
      p.disabled = true;
      call({ pause: true }).then(function (j) {
        said.hidden = false;
        said.textContent = j && j.paused
          ? 'Paused. No night starts until you turn it on again on the Nightly run page.'
          : 'It could not be paused just now. Pause it on the Nightly run page.';
        p.hidden = true;
        acts.insertAdjacentElement('beforebegin', said);
      }, function () {
        p.disabled = false;
        said.hidden = false;
        said.textContent = 'It could not be paused just now. Pause it on the Nightly run page.';
        acts.insertAdjacentElement('beforebegin', said);
      });
    });
  }
  dlg.addEventListener('close', function () { putAway(); dlg.remove(); });
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  document.body.appendChild(dlg);
  try { dlg.showModal(); } catch (err) { dlg.setAttribute('open', ''); }
  var first = /** @type {HTMLElement | null} */ (dlg.querySelector('.nightly-morning-acts .ctl'));
  (first || close).focus();
}

setTimeout(function () {
  call(null, MORNING).then(function (m) {
    if (m && m.show && m.genes && m.genes.length) { showMorning(m); return; }
    return call(null).then(function (d) { if (d && d.show) show(d); });
  }).catch(function () {});
}, AFTER);
