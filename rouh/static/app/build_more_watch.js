/* What went wrong on this screen, and what the screen is: the three the menu opens, and what they list.
 *
 * Script errors and drops of the connection to Rouh are kept, and sent for the next run's brief
 * (screen_errors, socket_drops); What went wrong here lists them (screen_trouble), Whose screen is this
 * names the genes that make it (screen_owner), and When did this screen change its newest changes
 * (screen_changes). app/build_more.js sets them up.
 */
import {
  clock, FRAMED, MORE, moreOn, moreUsed, QUICK, quickOn, quickUsed, realFetch, screenName, screenNow, SWIFT,
  swiftOn, swiftUsed
} from 'app/build_more_shared.js';
import { sbSet } from 'app/controls.js';
import { $, el } from 'app/helpers.js';
import { oneStartOpen } from 'app/runs.js';

/** Everything that went wrong on this screen since it was opened, oldest first.
 * @type {{kind: string, what: string, where: string, at: number, times: number}[]} */
var SEEN = [];

var OPENED = Date.now();

/** Not Rouh's own, or nothing to fix (the same as `page_broke`'s, in app/build_flow.js). */
var NOISE = /ResizeObserver loop|Script error\.?$|^Load failed$|NetworkError|Failed to fetch|Rouh could not be reached\. Check that this device is online|AbortError|The operation was aborted|play\(\) (request|failed)|NotAllowedError/i;

/** Something went wrong: kept for What went wrong here, and sent for the next run's brief.
 * @param {string} kind 'script' or 'request' @param {string} what @param {string} where */
function seen(kind, what, where) {
  what = String(what || '').replace(/\s+/g, ' ').trim().slice(0, 300);
  if (!what) return;
  var same = SEEN.filter(function (s) { return s.kind === kind && s.what === what && s.where === where; })[0];
  if (same) { same.times += 1; same.at = Date.now(); }
  else { SEEN.push({ kind: kind, what: what, where: where, at: Date.now(), times: 1 }); if (SEEN.length > 50) SEEN.shift(); }
  if (moreOn('screen_errors') && (kind === 'script' || kind === 'request')) {
    realFetch('/api/build-more/trouble', { method: 'POST', keepalive: true, credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: kind, what: what, where: where, screen: screenNow() }) }).catch(function () {});
  }
}

/** Whether a file is one of this page's own scripts. @param {string} file */
function ours(file) {
  if (!file) return false;
  try { return new URL(file, location.href).origin === location.origin; } catch (err) { return false; }
}

var WATCH = !FRAMED && (moreOn('screen_errors') || moreOn('request_broke') || moreOn('screen_trouble'));

/** Sets up listening for this page's script errors, when anything uses them. */
function setUpScreenErrors() {
  if (WATCH) {
    window.addEventListener('error', function (e) {
      if (!e.message || !ours(e.filename) || NOISE.test(e.message)) return;
      var file = String(e.filename).replace(/^https?:\/\/[^/]+/, '').replace(/^\/a\/[0-9a-f]+\//, 'rouh/static/');
      seen('script', String(e.message).replace(/^Uncaught\s+/, ''), file + ':' + e.lineno + ':' + e.colno);
    });
    window.addEventListener('unhandledrejection', function (e) {
      var r = e.reason;
      var msg = r && r.message ? String(r.message) : String(r);
      var stack = r && r.stack ? String(r.stack) : '';
      if (!stack || stack.indexOf(location.origin) < 0 || NOISE.test(msg) || (r && r.name === 'AbortError')) return;
      var first = (stack.split('\n').filter(function (l) { return l.indexOf(location.origin) >= 0; })[0] || '').trim();
      seen('script', msg, first.replace(location.origin, '').replace(/^at\s+/, '').replace(/\/a\/[0-9a-f]+\//, 'rouh/static/'));
    });
  }
}

/* ---------- screen_trouble ---------- */

/** How each kind is said, in the brief and in the list. @type {Record<string, string>} */
var KINDS = { script: 'A script error', request: 'A failed request', drop: 'A dropped connection', slow: 'A slow request' };

/** @type {Record<string, string>} */
var KIND_NAMES = { script: 'Script error', request: 'Failed request', drop: 'Dropped connection', slow: 'Slow request' };

/** Every line of what went wrong, as a run is told it. */
function troubleBrief() {
  var lines = ['These went wrong on Rouh\'s own screen, ' + screenNow() + ', since it was opened at '
    + new Date(OPENED).toISOString() + ':', ''];
  SEEN.forEach(function (s, i) {
    lines.push((i + 1) + '. ' + (KINDS[s.kind] || 'A failed request') + ': ' + s.what
      + (s.where && s.kind === 'script' ? ' (in ' + s.where + ')' : '') + (s.times > 1 ? ', ' + s.times + ' times' : '') + '.');
  });
  lines.push('', 'The window: ' + window.innerWidth + ' by ' + window.innerHeight + '. The browser: ' + navigator.userAgent + '.',
    '', 'Fix each in this one run: drive the browser to the screen, watch each fail, fix it, watch it not fail, and land it.');
  return lines.join('\n');
}

function troubleOpen() {
  sbSet(false);
  var old = $('screenTrouble');
  if (old) old.remove();
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'one-dialog trouble-dialog'));
  dlg.id = 'screenTrouble';
  dlg.setAttribute('aria-labelledby', 'screenTroubleHead');
  var form = el('form', 'trouble-form');
  form.setAttribute('method', 'dialog');
  var head = el('h2', null, 'What went wrong here');
  head.id = 'screenTroubleHead';
  form.appendChild(head);
  var n = SEEN.length;
  form.appendChild(el('p', 'trouble-say', n
    ? (n === 1 ? 'One thing went wrong' : n + ' things went wrong') + ' on this screen since it was opened at ' + clock(OPENED) + '.'
    : 'Nothing went wrong on this screen since it was opened at ' + clock(OPENED) + '.'));
  if (n) {
    var list = el('ol', 'trouble-list');
    SEEN.forEach(function (s) {
      var li = el('li', 'trouble-item');
      li.appendChild(el('span', 'trouble-kind', KIND_NAMES[s.kind] || 'Failed request'));
      li.appendChild(el('span', 'trouble-what', s.what));
      li.appendChild(el('span', 'trouble-when', clock(s.at) + (s.times > 1 ? ', ' + s.times + ' times' : '')
        + (s.where && s.kind === 'script' ? ', in ' + s.where : '')));
      list.appendChild(li);
    });
    form.appendChild(list);
  } else {
    var none = el('p', 'trouble-none', 'If something looked wrong anyway, Change something here or Start a run says it in words.');
    form.appendChild(none);
  }
  var acts = el('div', 'one-actions');
  var close = el('button', 'ctl small' + (n ? '' : ' primary'), 'Close');
  close.setAttribute('value', 'close');
  if (n) {
    var copy = el('button', 'ctl small', 'Copy the details');
    copy.type = 'button';
    copy.addEventListener('click', function () {
      try { navigator.clipboard.writeText(troubleBrief()); } catch (err) { /* nothing copied */ }
      copy.textContent = 'Copied';
    });
    acts.appendChild(copy);
  }
  acts.appendChild(close);
  if (n && MORE.code) {
    var fix = el('button', 'ctl small primary', n === 1 ? 'Fix it in a run' : 'Fix them in one run');
    fix.type = 'button';
    fix.addEventListener('click', function () {
      moreUsed('screen_trouble', 'fixed', n + ' on ' + location.pathname);
      var brief = troubleBrief();
      dlg.close();
      oneStartOpen({ brief: brief, space: MORE.code, agent: 'claude' });
    });
    acts.appendChild(fix);
  }
  form.appendChild(acts);
  dlg.appendChild(form);
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener('close', function () { dlg.remove(); });
  document.body.appendChild(dlg);
  dlg.showModal();
  moreUsed('screen_trouble', 'opened', n + ' on ' + location.pathname);
  var dropsListed = SEEN.filter(function (x) { return x.kind === 'drop'; }).length;
  if (dropsListed && quickOn('socket_drops')) quickUsed('socket_drops', 'listed', dropsListed + ' on ' + location.pathname);
}

/** Sets up screen_trouble, when it is on. */
function setUpScreenTrouble() {
  if (moreOn('screen_trouble') && !FRAMED) {
    var goTrouble = $('screenTroubleBtn');
    if (goTrouble) goTrouble.addEventListener('click', troubleOpen);
  }
}

/* socket_drops */

/** What a close code means, in words (the server's `CODES`). @type {Record<number, string>} */
var CLOSE_SAID = { 1000: 'closed normally', 1001: 'the page or the server went away', 1006: 'cut with no word why',
  1011: 'the server hit an error', 1012: 'the server was restarting', 1013: 'the server said try again later' };

var DROP = { at: 0, code: 0, why: '', screen: '' };

/** Sets up socket_drops, when it is on. */
function setUpSocketDrops() {
  if (quickOn('socket_drops') && !FRAMED) {
    window.addEventListener('rouh:socket-drop', function (e) {
      var d = /** @type {CustomEvent} */ (e).detail || {};
      // Rouh restarting after a change, or a phone putting a tab away, is nothing to fix.
      if (d.renewing || d.hidden || DROP.at) return;
      DROP = { at: Date.now(), code: Number(d.code) || 0, why: String(d.reason || ''), screen: screenNow() };
    });
    window.addEventListener('rouh:socket-back', function (e) {
      var d = /** @type {CustomEvent} */ (e).detail || {};
      if (!DROP.at) return;
      var was = DROP;
      DROP = { at: 0, code: 0, why: '', screen: '' };
      // Back on a new build: it was a restart after all.
      if (d.evolved) return;
      var away = Math.round((Date.now() - was.at) / 100) / 10;
      var said = CLOSE_SAID[was.code] || '';
      seen('drop', 'The connection to Rouh dropped (' + (was.code ? 'code ' + was.code + (said ? ', ' + said : '') : 'no close code')
        + (was.why ? ', the reason given: ' + was.why : '') + ') and was back after ' + away + ' s', was.screen);
      realFetch('/api/build-quick/drop', { method: 'POST', keepalive: true, credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: was.code, away: away, screen: was.screen, why: was.why }) }).catch(function () {});
    });
  }
}

/* screen_owner */

function ownerOpen() {
  sbSet(false);
  var old = $('screenOwner');
  if (old) old.remove();
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'one-dialog trouble-dialog whose-dialog'));
  dlg.id = 'screenOwner';
  dlg.setAttribute('aria-labelledby', 'screenOwnerHead');
  var form = el('form', 'trouble-form');
  form.setAttribute('method', 'dialog');
  var head = el('h2', null, 'Whose screen is this');
  head.id = 'screenOwnerHead';
  form.appendChild(head);
  var say = el('p', 'trouble-say', 'Looking up ' + screenName() + '…');
  form.appendChild(say);
  var list = el('div', 'whose-list');
  form.appendChild(list);
  var acts = el('div', 'one-actions');
  var close = el('button', 'ctl small', 'Close');
  close.setAttribute('value', 'close');
  acts.appendChild(close);
  form.appendChild(acts);
  dlg.appendChild(form);
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener('close', function () { dlg.remove(); });
  document.body.appendChild(dlg);
  dlg.showModal();
  var path = location.pathname;
  var name = screenName();
  quickUsed('screen_owner', 'opened', path);
  realFetch('/api/build-quick/owner?path=' + encodeURIComponent(path), { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error(String(r.status))); })
    .then(function (/** @type {{route: string, genes: {id: string, name: string, title: string, lab: boolean, switch: string, files: string[]}[], more: number}} */ got) {
      var genes = got.genes || [];
      var main = genes[0];
      say.textContent = main
        ? (genes.length === 1 ? 'One gene makes ' : genes.length + ' genes make ') + name + (got.route ? ' (' + got.route + ')' : '') + '.'
          + (got.more ? ' ' + got.more + ' more add to it.' : '')
        : 'No gene says it makes this screen.';
      genes.forEach(function (g) {
        var box = el('div', 'whose-gene');
        var top = el('div', 'whose-top');
        top.appendChild(el('span', 'whose-name', g.name));
        if (g.lab) top.appendChild(el('span', 'trouble-kind', 'Lab'));
        box.appendChild(top);
        if (g.title && g.title !== g.name) box.appendChild(el('p', 'whose-title', g.title));
        var files = el('ul', 'whose-files');
        files.setAttribute('aria-label', 'Its files');
        g.files.forEach(function (f) { files.appendChild(el('li', null, f)); });
        box.appendChild(files);
        box.appendChild(el('p', 'trouble-when', 'Gene ' + g.id + (g.switch ? ', switch ' + g.switch : '')));
        list.appendChild(box);
      });
      if (main && QUICK.code) {
        var go = el('button', 'ctl small primary', 'Start a run on it');
        go.type = 'button';
        go.addEventListener('click', function () {
          quickUsed('screen_owner', 'started', main.id);
          var brief = ['On ' + name + ' (' + path + '), which the gene ' + main.id + ' (' + main.name + ') makes.', '',
            'Its files:', ''].concat(main.files.map(function (f) { return '- ' + f; }))
            .concat(genes.length > 1 ? ['', 'Also on this screen: ' + genes.slice(1).map(function (g) { return g.id; }).join(', ') + '.'] : [])
            .concat(['', 'What to change: ']).join('\n');
          dlg.close();
          oneStartOpen({ brief: brief, space: QUICK.code, agent: 'claude' });
          var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
          if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
        });
        acts.appendChild(go);
      } else {
        close.classList.add('primary');
      }
    })
    .catch(function () {
      say.textContent = 'Rouh could not say whose screen this is. Try again in a moment.';
      close.classList.add('primary');
    });
}

/** Sets up screen_owner, when it is on. */
function setUpScreenOwner() {
  if (quickOn('screen_owner') && !FRAMED) {
    var goOwner = $('screenOwnerBtn');
    if (goOwner) goOwner.addEventListener('click', ownerOpen);
  }
}

/* screen_changes */

/** @param {string} iso */
function changeDay(iso) {
  var d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) + ', ' + clock(d.getTime());
}

function changesOpen() {
  sbSet(false);
  var old = $('screenChanges');
  if (old) old.remove();
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'one-dialog trouble-dialog whose-dialog'));
  dlg.id = 'screenChanges';
  dlg.setAttribute('aria-labelledby', 'screenChangesHead');
  var form = el('form', 'trouble-form');
  form.setAttribute('method', 'dialog');
  var head = el('h2', null, 'When did this screen change');
  head.id = 'screenChangesHead';
  form.appendChild(head);
  var say = el('p', 'trouble-say', 'Reading the changes to ' + screenName() + '…');
  form.appendChild(say);
  var list = el('ol', 'trouble-list');
  list.hidden = true;
  form.appendChild(list);
  var acts = el('div', 'one-actions');
  var close = el('button', 'ctl small', 'Close');
  close.setAttribute('value', 'close');
  acts.appendChild(close);
  form.appendChild(acts);
  dlg.appendChild(form);
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener('close', function () { dlg.remove(); });
  document.body.appendChild(dlg);
  dlg.showModal();
  var path = location.pathname;
  var name = screenName();
  swiftUsed('screen_changes', 'opened', path);
  realFetch('/api/build-swift/changes?path=' + encodeURIComponent(path), { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error(String(r.status))); })
    .then(function (/** @type {{gene: string, name: string, files: string[], changes: {sha: string, at: string, subject: string}[], error: string}} */ got) {
      var all = got.changes || [];
      if (got.error || !all.length) {
        say.textContent = got.error || ('No change to the files of ' + name + ' is in this Rouh\'s history.');
        close.classList.add('primary');
        return;
      }
      say.textContent = 'The newest ' + (all.length === 1 ? 'change' : all.length + ' changes') + ' to the '
        + got.files.length + (got.files.length === 1 ? ' file' : ' files') + ' of ' + name
        + (got.name && got.name !== name ? ', made by ' + got.name : '') + ', newest first.';
      list.hidden = false;
      all.forEach(function (c) {
        var li = el('li', 'trouble-item');
        li.appendChild(el('span', 'trouble-kind', changeDay(c.at)));
        li.appendChild(el('span', 'trouble-what', c.subject));
        li.appendChild(el('span', 'trouble-when', 'Commit ' + c.sha));
        list.appendChild(li);
      });
      if (SWIFT.code) {
        var go = el('button', 'ctl small primary', 'Start a run on it');
        go.type = 'button';
        go.addEventListener('click', function () {
          swiftUsed('screen_changes', 'started', path + ' ' + all[0].sha);
          var brief = ['On ' + name + ' (' + path + '), which the gene ' + got.gene + ' makes. Its newest changes, newest first:', '']
            .concat(all.slice(0, 5).map(function (c) { return '- ' + c.sha + ' (' + c.at.slice(0, 10) + '): ' + c.subject; }))
            .concat(['', 'Its files: ' + got.files.join(', ') + '.', '', 'What changed for the worse, and since when: ']).join('\n');
          dlg.close();
          oneStartOpen({ brief: brief, space: SWIFT.code, agent: 'claude' });
          var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
          if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
        });
        acts.appendChild(go);
      } else {
        close.classList.add('primary');
      }
    })
    .catch(function () {
      say.textContent = 'Rouh could not read this screen\'s changes. Try again in a moment.';
      close.classList.add('primary');
    });
}

/** Sets up screen_changes, when it is on. */
function setUpScreenChanges() {
  if (swiftOn('screen_changes') && !FRAMED) {
    var goChanges = $('screenChangesBtn');
    if (goChanges) goChanges.addEventListener('click', changesOpen);
  }
}

export {
  seen, ours, WATCH, setUpScreenErrors, setUpScreenTrouble, setUpSocketDrops, setUpScreenOwner,
  setUpScreenChanges
};
