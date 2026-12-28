/* What the genes for building Rouh faster share (app/build_more.js has the list of them).
 *
 * Each night's settings, read from the page (which of its genes are on, and the workspace of Rouh's own
 * code), with how one of them is counted as used and how a run is started from it; then what several
 * nights use: a part of the screen said in words, the screen's own words, its theme, whether a part is
 * shown, and a row or some words put into Start a run.
 */
import { $, el } from 'app/helpers.js';
import { oneStartOpen } from 'app/runs.js';

/** @type {{on: string[], code: string}} */
var MORE = (function () {
  try {
    var node = document.getElementById('rouhBuildMore');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function moreOn(name) { return MORE.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function moreUsed(name, event, detail) {
  realFetch('/api/build-more', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** Inside the phone frame (`phone_view`) the page is the person's screen, not a second desk. */
var FRAMED = (function () { try { return window.self !== window.top; } catch (err) { return true; } }());

/** The browser's own fetch, before app/build_more_requests.js wraps it. */
var realFetch = window.fetch.bind(window);

/** The screen, as a run is told it. */
function screenNow() { return location.pathname + location.search; }

/** @param {number} t */
function clock(t) {
  var d = new Date(t);
  return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
}

/** What the dialog's space picker says now. */
function spaceNow() {
  var pick = /** @type {HTMLSelectElement | null} */ ($('oneStartSpace'));
  return pick ? pick.value : '';
}

/* ---------- night 58: rouh/build_quick.py ---------- */

/** @type {{on: string[], code: string, screens: string[][]}} */
var QUICK = (function () {
  try {
    var node = document.getElementById('rouhBuildQuick');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || ''),
      screens: Array.isArray(got.screens) ? got.screens : [] };
  } catch (err) { return { on: [], code: '', screens: [] }; }
}());

/** @param {string} name */
function quickOn(name) { return QUICK.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function quickUsed(name, event, detail) {
  realFetch('/api/build-quick', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** The screen's name, from the gene that has its address, or the page's own title. */
function screenName() {
  var path = location.pathname;
  for (var i = 0; i < QUICK.screens.length; i++) {
    var r = QUICK.screens[i][0];
    if (path === r || path.indexOf(r.replace(/\/$/, '') + '/') === 0) return QUICK.screens[i][1];
  }
  return path === '/' ? 'the main page' : (document.title || path);
}

/* ---------- night 59: rouh/build_swift.py ---------- */

/** @type {{on: string[], code: string}} */
var SWIFT = (function () {
  try {
    var node = document.getElementById('rouhBuildSwift');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function swiftOn(name) { return SWIFT.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function swiftUsed(name, event, detail) {
  realFetch('/api/build-swift', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* ---------- night 60: rouh/build_keen.py ---------- */

/** @type {{on: string[], code: string}} */
var KEEN = (function () {
  try {
    var node = document.getElementById('rouhBuildKeen');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function keenOn(name) { return KEEN.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function keenUsed(name, event, detail) {
  realFetch('/api/build-keen', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A part of the screen, as a brief is told it: its kind, its words and where it is.
 * @param {Element} node */
function partSaid(node) {
  /** @param {Element} n */
  var step = function (n) {
    var s = n.tagName.toLowerCase();
    if (n.id) return s + '#' + n.id;
    var cls = Array.prototype.slice.call(n.classList, 0, 2).filter(function (c) { return !/^(on|open|active|hidden|show)$/.test(c); });
    return s + (cls.length ? '.' + cls.join('.') : '');
  };
  var path = [];
  for (var at = /** @type {Element | null} */ (node); at && at !== document.body && path.length < 4; at = at.parentElement) {
    path.unshift(step(at));
    if (at.id) break;
  }
  var words = String(/** @type {HTMLElement} */ (node).innerText || node.textContent || '').replace(/\s+/g, ' ').trim();
  if (words.length > 80) words = words.slice(0, 80).replace(/\s+\S*$/, '') + '…';
  var name = node.getAttribute('aria-label') || node.getAttribute('title') || '';
  var kind = node.getAttribute('role') || node.tagName.toLowerCase();
  var r = node.getBoundingClientRect();
  // A short label ("Save") is one of many: the part it sits in says which.
  var within = '';
  if ((words || name).length < 24) {
    for (var up = node.parentElement, i = 0; up && up !== document.body && i < 5; up = up.parentElement, i++) {
      var first = String(/** @type {HTMLElement} */ (up).innerText || '').split('\n').map(function (l) { return l.trim(); })
        .filter(Boolean)[0] || '';
      if (first && first !== words && first !== name) { within = ', in the part that starts "' + first.slice(0, 60) + '"'; break; }
    }
  }
  return kind + (words ? ' saying "' + words + '"' : name ? ' named "' + name + '"' : '') + within
    + ' (' + path.join(' > ') + '), ' + Math.round(r.width) + ' by ' + Math.round(r.height)
    + ' at ' + Math.round(r.left) + ',' + Math.round(r.top);
}

/** A brief opened in Start a run on Rouh's code, its caret at the end. @param {string} brief */
function keenStart(brief) {
  oneStartOpen({ brief: brief, space: KEEN.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

/* ---------- night 61: rouh/build_brisk.py ---------- */

/** @type {{on: string[], code: string}} */
var BRISK = (function () {
  try {
    var node = document.getElementById('rouhBuildBrisk');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function briskOn(name) { return BRISK.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function briskUsed(name, event, detail) {
  realFetch('/api/build-brisk', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A brief opened in Start a run on Rouh's code, its caret at the end. @param {string} brief */
function briskStart(brief) {
  oneStartOpen({ brief: brief, space: BRISK.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

/** Words added to Start a run's brief, as if typed. @param {string} words */
function briskAdd(words) {
  var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
  if (!box) return;
  box.value = box.value.replace(/\s+$/, '') + (box.value.trim() ? '\n\n' : '') + words + '\n';
  box.dispatchEvent(new Event('input', { bubbles: true }));
  box.focus();
  box.setSelectionRange(box.value.length, box.value.length);
}

/** A row of Start a run's dialog, under the brief, shown only while the run is on Rouh's code.
 * @param {string} id @param {string} [sw] its gene's switch, for its purple mark @returns {HTMLElement | null} */
function briskRow(id, sw) {
  var box = $('oneStartBrief');
  var dlg = $('oneStartDialog');
  if (!box || !dlg) return null;
  var row = el('div', 'brief-where brisk-row');
  row.id = id;
  // Every one of these is a Creator-only gene's: purple on the Creator Rouh (`rouh/creator_marks.py`).
  if (sw) row.setAttribute('data-creator-key', 'switch:' + sw);
  row.hidden = true;
  var at = box.closest('.field, label') || box;
  if (!at.parentNode) return null;
  var after = $('pointAtRow') && $('pointAtRow').parentNode === at.parentNode ? $('pointAtRow') : at;
  at.parentNode.insertBefore(row, /** @type {Element} */ (after).nextSibling);
  var draw = function () { row.hidden = spaceNow() !== BRISK.code; };
  new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) { draw(); window.setTimeout(draw, 400); } })
    .observe(dlg, { attributes: true, attributeFilter: ['open'] });
  var pick = $('oneStartSpace');
  if (pick) pick.addEventListener('change', draw);
  return row;
}

/** @param {Element} n */
function shownNow(n) {
  if (n.closest('[hidden], [aria-hidden="true"], dialog:not([open]), template, .brisk-check')) return false;
  var r = n.getBoundingClientRect();
  if (!r.width || !r.height) return false;
  var cs = getComputedStyle(n);
  return cs.visibility === 'visible' && cs.display !== 'none';
}

/* ---------- night 62: rouh/build_nimble.py ---------- */

/** @type {{on: string[], code: string}} */
var NIMBLE = (function () {
  try {
    var node = document.getElementById('rouhBuildNimble');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function nimbleOn(name) { return NIMBLE.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function nimbleUsed(name, event, detail) {
  realFetch('/api/build-nimble', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A brief opened in Start a run on Rouh's code. @param {string} brief */
function nimbleStart(brief) {
  oneStartOpen({ brief: brief, space: NIMBLE.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

/** Where words are never looked at for being cut. */
var CUT_SKIP = '[hidden], [aria-hidden="true"], dialog:not([open]), script, style, noscript, option, svg, textarea, input, select, '
  + '.notice, #pointAtBar, .xterm, .one-term-wrap, iframe, .sr-only, .visually-hidden, [contenteditable="true"], '
  // Folded on purpose, with a press to open it (night 68: fold_answers).
  + '.cosy-ans-shut';

/** Start a run's dialog stepping aside for a moment, so the screen behind it can be looked at: not a closing. */
var PRESS_ASIDE = { on: false };

/* ---------- night 63: rouh/build_deft.py ---------- */

/** @type {{on: string[], code: string}} */
var DEFT = (function () {
  try {
    var node = document.getElementById('rouhBuildDeft');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function deftOn(name) { return DEFT.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function deftUsed(name, event, detail) {
  realFetch('/api/build-deft', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A brief opened in Start a run on Rouh's code, its caret at the end. @param {string} brief */
function deftStart(brief) {
  oneStartOpen({ brief: brief, space: DEFT.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

/* ---------- night 64: rouh/build_sure.py ---------- */

/** @type {{on: string[], code: string}} */
var SURE = (function () {
  try {
    var node = document.getElementById('rouhBuildSure');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function sureOn(name) { return SURE.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function sureUsed(name, event, detail) {
  realFetch('/api/build-sure', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** Where a screen's own words are never read from: the chat's messages are what was said, not the screen's words. */
var SURE_SKIP = CUT_SKIP + ', #transcript .turn, pre, code, kbd, .sure-bar, .deft-bar, .brisk-check';

/** The words of the screen behind, as text nodes whose part is shown, the open dialog left out.
 * @param {Element | null} dlg @param {number} most @returns {Text[]} */
function sureTexts(dlg, most) {
  /** @type {Text[]} */
  var got = [];
  var walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  /** @type {Map<Element, boolean>} */
  var seen = new Map();
  for (var n = walk.nextNode(); n && got.length < most; n = walk.nextNode()) {
    var t = /** @type {Text} */ (n);
    if (!t.nodeValue || !t.nodeValue.trim()) continue;
    var up = t.parentElement;
    if (!up) continue;
    var ok = seen.get(up);
    if (ok === undefined) {
      ok = !(dlg && dlg.contains(up)) && !up.closest(SURE_SKIP) && shownNow(up);
      seen.set(up, ok);
    }
    if (ok) got.push(t);
  }
  return got;
}

/** The theme the screen is drawn in, from its own background: Rouh is dark whatever the system asks
 * for, unless its own theme says otherwise. */
function themeNow() {
  var m = /rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(getComputedStyle(document.body).backgroundColor || '');
  if (!m) return document.documentElement.dataset.theme || 'dark';
  return (0.299 * Number(m[1]) + 0.587 * Number(m[2]) + 0.114 * Number(m[3])) / 255 > 0.5 ? 'light' : 'dark';
}

/* ---------- night 65: rouh/build_tidy.py ---------- */

/** @type {{on: string[], code: string}} */
var TIDY = (function () {
  try {
    var node = document.getElementById('rouhBuildTidy');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function tidyOn(name) { return TIDY.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function tidyUsed(name, event, detail) {
  realFetch('/api/build-tidy', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* ---------- night 66: rouh/build_fine.py ---------- */

/** @type {{on: string[], code: string, off: {name: string, title: string}[]}} */
var FINE = (function () {
  try {
    var node = document.getElementById('rouhBuildFine');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || ''), off: Array.isArray(got.off) ? got.off : [] };
  } catch (err) { return { on: [], code: '', off: [] }; }
}());

/** @param {string} name */
function fineOn(name) { return FINE.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function fineUsed(name, event, detail) {
  realFetch('/api/build-fine', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* ---------- night 67: rouh/build_neat.py ---------- */

/** @type {{on: string[], code: string, revision: string}} */
var NEAT = (function () {
  try {
    var node = document.getElementById('rouhBuildNeat');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || ''), revision: String(got.revision || '') };
  } catch (err) { return { on: [], code: '', revision: '' }; }
}());

/** @param {string} name */
function neatOn(name) { return NEAT.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function neatUsed(name, event, detail) {
  realFetch('/api/build-neat', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* ---------- night 68: rouh/build_crisp.py ---------- */

/** @type {{on: string[], code: string}} */
var CRISP = (function () {
  try {
    var node = document.getElementById('rouhBuildCrisp');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function crispOn(name) { return CRISP.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function crispUsed(name, event, detail) {
  realFetch('/api/build-crisp', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A row of Start a run under the brief, shown only while the run is on Rouh's code. @param {string} id @param {string} [sw] its gene's switch */
function crispRow(id, sw) {
  var box = $('oneStartBrief');
  var dlg = $('oneStartDialog');
  if (!box || !dlg) return null;
  var row = el('div', 'brief-where brisk-row');
  row.id = id;
  // Every one of these is a Creator-only gene's: purple on the Creator Rouh (`rouh/creator_marks.py`).
  if (sw) row.setAttribute('data-creator-key', 'switch:' + sw);
  row.hidden = true;
  var at = box.closest('.field, label') || box;
  if (!at.parentNode) return null;
  var after = $('pointAtRow') && $('pointAtRow').parentNode === at.parentNode ? $('pointAtRow') : at;
  at.parentNode.insertBefore(row, /** @type {Element} */ (after).nextSibling);
  var draw = function () { row.hidden = spaceNow() !== CRISP.code; };
  new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) { draw(); window.setTimeout(draw, 400); } })
    .observe(dlg, { attributes: true, attributeFilter: ['open'] });
  var pick = $('oneStartSpace');
  if (pick) pick.addEventListener('change', draw);
  return row;
}

/** Start a run on Rouh's code with this brief written. @param {string} brief */
function crispStart(brief) {
  oneStartOpen({ brief: brief, space: CRISP.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

/** A part, without where it sits on the screen. @param {string} w */
function typeWhere(w) { return w.replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+$/, '').replace(/, \d+ by \d+ at -?\d+,-?\d+$/, ''); }

/* ---------- night 69: rouh/build_sharp.py ---------- */

/** @type {{on: string[], code: string}} */
var SHARP = (function () {
  try {
    var node = document.getElementById('rouhBuildSharp');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function sharpOn(name) { return SHARP.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function sharpUsed(name, event, detail) {
  realFetch('/api/build-sharp', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A row of Start a run under the brief, shown only while the run is on Rouh's code. @param {string} id @param {string} [sw] its gene's switch */
function sharpRow(id, sw) {
  var box = $('oneStartBrief');
  var dlg = $('oneStartDialog');
  if (!box || !dlg) return null;
  var row = el('div', 'brief-where brisk-row');
  row.id = id;
  // Every one of these is a Creator-only gene's: purple on the Creator Rouh (`rouh/creator_marks.py`).
  if (sw) row.setAttribute('data-creator-key', 'switch:' + sw);
  row.hidden = true;
  var at = box.closest('.field, label') || box;
  if (!at.parentNode) return null;
  var after = $('pointAtRow') && $('pointAtRow').parentNode === at.parentNode ? $('pointAtRow') : at;
  at.parentNode.insertBefore(row, /** @type {Element} */ (after).nextSibling);
  var draw = function () { row.hidden = spaceNow() !== SHARP.code; };
  new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) { draw(); window.setTimeout(draw, 400); } })
    .observe(dlg, { attributes: true, attributeFilter: ['open'] });
  var pick = $('oneStartSpace');
  if (pick) pick.addEventListener('change', draw);
  return row;
}

/** Start a run on Rouh's code with this brief written. @param {string} brief */
function sharpStart(brief) {
  oneStartOpen({ brief: brief, space: SHARP.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

export {
  MORE, moreOn, moreUsed, FRAMED, realFetch, screenNow, clock, spaceNow, QUICK, quickOn, quickUsed,
  screenName, SWIFT, swiftOn, swiftUsed, KEEN, keenOn, keenUsed, partSaid, keenStart, BRISK, briskOn,
  briskUsed, briskStart, briskAdd, briskRow, shownNow, NIMBLE, nimbleOn, nimbleUsed, nimbleStart, CUT_SKIP,
  PRESS_ASIDE, DEFT, deftOn, deftUsed, deftStart, SURE, sureOn, sureUsed, sureTexts, themeNow, TIDY, tidyOn,
  tidyUsed, FINE, fineOn, fineUsed, NEAT, neatOn, neatUsed, CRISP, crispOn, crispUsed, crispRow, crispStart,
  typeWhere, SHARP, sharpOn, sharpUsed, sharpRow, sharpStart
};
