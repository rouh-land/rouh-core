/* Rouh's page, four genes for somebody new to Rouh (`rouh/new_here.py`, night 57).
 *
 * Outside the chain, like app/easy_start.js, and imported by app.js after it, and by app/runs.js
 * for key_kept. The page is told which are on in `#rouhNewHere`.
 *
 * - key_kept: on the Models page a refused key stays in its box with the reason under it
 *   (`keyKeptRefused` in app/runs.js asks `newHereOn`).
 * - caps_lock and show_password work on the pages in front of the sign-in
 *   (rouh/static/new_here_signin.js); what they kept in this tab's session is counted here, once
 *   the person is in.
 * - tap_choices: when Rouh's newest answer asks which of a short list you want, each choice is a
 *   button under it, and a press sends it as your answer.
 *
 * And night 58's four for somebody new (`rouh/first_door.py`), told which are on in `#rouhFirstDoor`:
 * - signin_plain and email_typo work on the pages in front of the sign-in
 *   (rouh/static/new_here_signin.js); what they kept in this tab's session is counted here.
 * - answer_reader: Read it full screen under each of Rouh's longer answers.
 * - step_ticks: a box to tick beside each of an answer's numbered steps, kept on this device.
 *
 * And night 59's four (`rouh/first_way.py`), told which are on in `#rouhFirstWay`:
 * - ways_plain works on Other ways in (rouh/static/new_here_signin.js); counted here once signed in.
 * - rouh_words: the first of each of Rouh's own words in an answer is marked; a press says what it is.
 * - steps_one: One at a time under an answer with numbered steps walks them, Back and Next.
 * - answer_reply: Reply under an answer quotes it above the chat's box and sends it with the message.
 */
import { $, el } from 'app/helpers.js';

/** @type {{on: string[]}} */
var HERE = (function () {
  try {
    var node = document.getElementById('rouhNewHere');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function newHereOn(name) { return HERE.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function newHereUsed(name, event, detail) {
  fetch('/api/new-here', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* ---------- caps_lock and show_password: what the sign-in kept ---------- */

[['caps_lock', 'warned'], ['show_password', 'shown']].forEach(function (pair) {
  try {
    var key = 'rouh.nh.' + pair[0];
    if (!sessionStorage.getItem(key)) return;
    sessionStorage.removeItem(key);
    if (newHereOn(pair[0])) newHereUsed(pair[0], pair[1], 'on the sign-in');
  } catch (err) { /* no storage: nothing kept */ }
});

/* ---------- tap_choices ---------- */

/** The most choices that are buttons, and the longest one, in letters. */
var MOST = 6;
var LONGEST = 100;

/** A list item's words as an answer: its bold start when it has one, else the item up to a dash or
 *  a colon when it goes on to explain itself. @param {Element} li */
function choiceWords(li) {
  var whole = String(li.textContent || '').replace(/\s+/g, ' ').trim();
  var lead = li.firstElementChild;
  if (lead && /^(STRONG|B)$/.test(lead.tagName)) {
    var bold = String(lead.textContent || '').replace(/\s+/g, ' ').trim();
    if (bold && whole.indexOf(bold) === 0) whole = bold;
  }
  if (whole.length > 40) {
    var cut = whole.split(/\s[-–]\s|:\s/)[0];
    if (cut && cut.length >= 2) whole = cut;
  }
  return whole.replace(/[.;,:]+$/, '').trim();
}

/** Everything said after a node in the answer, its own later siblings and its holders'.
 * @param {Element} node @param {Element} body */
function textAfter(node, body) {
  var said = '';
  for (var at = node; at && at !== body; at = at.parentElement) {
    for (var n = at.nextElementSibling; n; n = n.nextElementSibling) said += ' ' + (n.textContent || '');
  }
  return said.replace(/\s+/g, ' ').trim();
}

/** The choices the newest answer offers, or none: a short list with a question just before or after
 *  it, at the end of the answer. @param {Element} body @returns {string[]} */
function choicesIn(body) {
  var lists = body.querySelectorAll('ol, ul');
  if (!lists.length) return [];
  var list = lists[lists.length - 1];
  if (list.querySelector('ol, ul')) return [];
  var items = Array.prototype.filter.call(list.children, function (/** @type {Element} */ c) { return c.tagName === 'LI'; });
  if (items.length < 2 || items.length > MOST) return [];
  var words = items.map(choiceWords);
  if (words.some(function (/** @type {string} */ w) { return !w || w.length > LONGEST; })) return [];
  var after = textAfter(list, body);
  var before = list.previousElementSibling ? String(list.previousElementSibling.textContent || '').trim() : '';
  // Asked after the list ("Which of these?"), or just before it ("Which would you like?"), and the list
  // the last thing said but that question.
  var asked = after ? (after.length <= 240 && /\?$/.test(after)) : /\?\s*$|\?[^.!?]*:\s*$/.test(before);
  if (!asked) return [];
  // The same words twice is not a choice between them.
  return words.filter(function (/** @type {string} */ w, /** @type {number} */ i) { return words.indexOf(w) === i; });
}

var TAP = { timer: 0 };

function tapDraw() {
  var t = $('transcript');
  if (!t) return;
  var turns = t.querySelectorAll(':scope > .turn');
  var last = turns.length ? turns[turns.length - 1] : null;
  // Only the newest answer, and only once it has stopped being written.
  t.querySelectorAll('.tap-choices').forEach(function (row) { if (!last || row.parentNode !== last) row.remove(); });
  if (!last || !last.classList.contains('assistant') || last.classList.contains('typing')) return;
  if (t.querySelector('.turn.typing') || last.querySelector('.tap-choices')) return;
  var bodies = last.querySelectorAll(':scope > .turn-body:not(.dots)');
  var body = bodies.length ? bodies[bodies.length - 1] : null;
  if (!body) return;
  var choices = choicesIn(body);
  if (choices.length < 2) return;
  var row = el('div', 'tap-choices');
  row.setAttribute('role', 'group');
  row.setAttribute('aria-label', 'Answer with a press');
  choices.forEach(function (words) {
    var b = el('button', 'tap-choice', words);
    b.type = 'button';
    b.title = 'Send "' + words + '" as your answer';
    b.addEventListener('click', function () { tapSend(words); });
    row.appendChild(b);
  });
  body.parentNode.insertBefore(row, body.nextSibling);
}

/** Send the choice as the person's answer, as if typed and sent. @param {string} words */
function tapSend(words) {
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  var form = /** @type {HTMLFormElement | null} */ ($('composer'));
  if (!box || !form) return;
  box.value = words;
  box.dispatchEvent(new Event('input', { bubbles: true }));
  document.querySelectorAll('#transcript .tap-choices').forEach(function (row) { row.remove(); });
  newHereUsed('tap_choices', 'tapped', words);
  if (form.requestSubmit) form.requestSubmit(); else form.dispatchEvent(new Event('submit', { cancelable: true }));
}

if (newHereOn('tap_choices')) {
  var tr = $('transcript');
  if (tr) {
    new MutationObserver(function (changes) {
      // Its own row coming and going is not a change of the answer.
      var ours = changes.every(function (c) {
        var all = Array.prototype.slice.call(c.addedNodes).concat(Array.prototype.slice.call(c.removedNodes));
        return all.length > 0 && all.every(function (/** @type {Node} */ n) {
          return n instanceof Element && n.classList.contains('tap-choices');
        });
      });
      if (ours) return;
      window.clearTimeout(TAP.timer);
      TAP.timer = window.setTimeout(tapDraw, 700);
    }).observe(tr, { childList: true, subtree: true });
    window.setTimeout(tapDraw, 700);
  }
}

/* ---------- night 58: rouh/first_door.py ---------- */

/** @type {{on: string[]}} */
var DOOR = (function () {
  try {
    var node = document.getElementById('rouhFirstDoor');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function doorOn(name) { return DOOR.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function doorUsed(name, event, detail) {
  fetch('/api/first-door', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

[['signin_plain', 'signed_in'], ['email_typo', 'fixed']].forEach(function (pair) {
  try {
    var key = 'rouh.nh.' + pair[0];
    if (!sessionStorage.getItem(key)) return;
    sessionStorage.removeItem(key);
    if (doorOn(pair[0])) doorUsed(pair[0], pair[1], 'on the sign-in');
  } catch (err) { /* no storage: nothing kept */ }
});

/** An answer's words, as the person reads them. @param {Element} turn */
function answerBodies(turn) {
  return Array.prototype.filter.call(turn.querySelectorAll(':scope > .turn-body'),
    function (/** @type {Element} */ b) { return !b.classList.contains('dots'); });
}

/** @param {Element} turn */
function answerLength(turn) {
  return answerBodies(turn).reduce(function (/** @type {number} */ n, /** @type {Element} */ b) {
    return n + String(b.textContent || '').replace(/\s+/g, ' ').trim().length;
  }, 0);
}

/* answer_reader */

/** How long an answer is, in letters, before it has Read it full screen. */
var READ_LONG = 600;

/** @param {Element} turn */
function readerOpen(turn) {
  var old = $('answerReader');
  if (old) old.remove();
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'answer-reader'));
  dlg.id = 'answerReader';
  dlg.setAttribute('aria-labelledby', 'answerReaderHead');
  var bar = el('div', 'answer-reader-bar');
  var head = el('h2', null, "Rouh's answer");
  head.id = 'answerReaderHead';
  var close = el('button', 'ctl small primary', 'Close');
  close.type = 'button';
  close.addEventListener('click', function () { dlg.close(); });
  bar.append(head, close);
  var page = el('div', 'answer-reader-page');
  answerBodies(turn).forEach(function (b) {
    var copy = /** @type {Element} */ (b.cloneNode(true));
    copy.querySelectorAll('button, .tap-choices, .step-tick, input').forEach(function (n) { n.remove(); });
    copy.removeAttribute('id');
    copy.querySelectorAll('[id]').forEach(function (n) { n.removeAttribute('id'); });
    page.appendChild(copy);
  });
  dlg.append(bar, page);
  dlg.addEventListener('close', function () { dlg.remove(); });
  document.body.appendChild(dlg);
  dlg.showModal();
  close.focus();
  page.scrollTop = 0;
  doorUsed('answer_reader', 'opened', answerLength(turn) + ' letters');
}

var READER_ICON = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" '
  + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>';

/** Read it full screen under every longer answer that has its row of buttons. */
function readerDraw() {
  var t = $('transcript');
  if (!t) return;
  t.querySelectorAll('.turn.assistant > .turn-acts').forEach(function (row) {
    var turn = row.parentElement;
    if (!turn || row.querySelector('.act-reader')) return;
    if (answerLength(turn) < READ_LONG) return;
    var b = el('button', 'act act-reader');
    b.type = 'button';
    b.title = 'Read it full screen';
    b.setAttribute('aria-label', 'Read it full screen');
    b.innerHTML = READER_ICON;
    b.addEventListener('click', function () { readerOpen(/** @type {Element} */ (turn)); });
    var steps = row.querySelector('.turn-steps');
    var copy = row.querySelector('.act-copy');
    row.insertBefore(b, copy ? copy.nextSibling : steps ? steps.nextSibling : row.firstChild);
  });
}

/* step_ticks */

/** At least this many numbered steps, each no longer than this, are ticked off. */
var STEPS_FEWEST = 3;
var STEP_LONGEST = 400;

/** A short, stable name for a list, from its words. @param {string} text */
function listKey(text) {
  var h = 5381;
  for (var i = 0; i < text.length; i++) h = ((h << 5) + h + text.charCodeAt(i)) | 0;
  return 'rouh.ticks.' + (h >>> 0).toString(36);
}

/** @param {string} key @returns {number[]} */
function ticksRead(key) {
  try { var got = JSON.parse(localStorage.getItem(key) || '[]'); return Array.isArray(got) ? got : []; } catch (err) { return []; }
}

/** @param {string} key @param {number[]} done */
function ticksWrite(key, done) {
  try {
    if (done.length) localStorage.setItem(key, JSON.stringify(done)); else localStorage.removeItem(key);
  } catch (err) { /* kept for this visit only */ }
}

var TICKED = /** @type {Record<string, boolean>} */ ({});

/** Whether a list is a question's choices (Answer with a press's), not steps. @param {Element} list */
function asksWhich(list) {
  var next = list.nextElementSibling;
  var after = next ? String(next.textContent || '').trim() : '';
  var before = list.previousElementSibling ? String(list.previousElementSibling.textContent || '').trim() : '';
  return /\?$/.test(after) && after.length <= 240 || (!next && /\?\s*$/.test(before));
}

/** @param {Element} list */
function ticksFit(list) {
  if (list.getAttribute('data-ticks')) return;
  var items = Array.prototype.filter.call(list.children, function (/** @type {Element} */ c) { return c.tagName === 'LI'; });
  if (items.length < STEPS_FEWEST || asksWhich(list)) return;
  if (items.some(function (/** @type {Element} */ li) { return String(li.textContent || '').trim().length > STEP_LONGEST; })) return;
  var key = listKey(items.map(function (/** @type {Element} */ li) { return String(li.textContent || '').replace(/\s+/g, ' ').trim(); }).join('|'));
  list.setAttribute('data-ticks', key);
  list.classList.add('step-list');
  var done = ticksRead(key);
  items.forEach(function (/** @type {Element} */ li, /** @type {number} */ n) {
    var words = String(li.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 60);
    var box = /** @type {HTMLLabelElement} */ (el('label', 'step-tick'));
    var input = /** @type {HTMLInputElement} */ (el('input'));
    input.type = 'checkbox';
    input.checked = done.indexOf(n) >= 0;
    input.setAttribute('aria-label', 'Done: ' + words);
    box.appendChild(input);
    li.classList.toggle('step-done', input.checked);
    li.insertBefore(box, li.firstChild);
    input.addEventListener('change', function () {
      var now = ticksRead(key).filter(function (i) { return i !== n; });
      if (input.checked) now.push(n);
      now.sort(function (a, b) { return a - b; });
      ticksWrite(key, now);
      li.classList.toggle('step-done', input.checked);
      if (input.checked && !TICKED[key]) {
        TICKED[key] = true;
        doorUsed('step_ticks', 'ticked', now.length + ' of ' + items.length + ' steps');
      }
    });
  });
}

function ticksDraw() {
  var t = $('transcript');
  if (!t) return;
  t.querySelectorAll('.turn.assistant:not(.typing):not(.partial)').forEach(function (turn) {
    answerBodies(turn).forEach(function (b) { b.querySelectorAll('ol').forEach(ticksFit); });
  });
}

if (doorOn('answer_reader') || doorOn('step_ticks')) {
  var door = { timer: 0 };
  var doorTr = $('transcript');
  if (doorTr) {
    var drawDoor = function () {
      if (doorOn('answer_reader')) readerDraw();
      if (doorOn('step_ticks')) ticksDraw();
    };
    new MutationObserver(function (changes) {
      // Its own buttons and boxes coming are not a change of an answer.
      var ours = changes.every(function (c) {
        var all = Array.prototype.slice.call(c.addedNodes).concat(Array.prototype.slice.call(c.removedNodes));
        return all.length > 0 && all.every(function (/** @type {Node} */ n) {
          return n instanceof Element && (n.classList.contains('act-reader') || n.classList.contains('step-tick'));
        });
      });
      if (ours) return;
      window.clearTimeout(door.timer);
      door.timer = window.setTimeout(drawDoor, 600);
    }).observe(doorTr, { childList: true, subtree: true });
    window.setTimeout(drawDoor, 600);
  }
}

/* ---------- night 59: rouh/first_way.py ---------- */

/** @type {{on: string[], words: {word: string, say: string, href: string}[]}} */
var WAY = (function () {
  try {
    var node = document.getElementById('rouhFirstWay');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], words: Array.isArray(got.words) ? got.words : [] };
  } catch (err) { return { on: [], words: [] }; }
}());

/** @param {string} name */
function wayOn(name) { return WAY.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function wayUsed(name, event, detail) {
  fetch('/api/first-way', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

try {
  if (sessionStorage.getItem('rouh.nh.ways_plain')) {
    sessionStorage.removeItem('rouh.nh.ways_plain');
    if (wayOn('ways_plain')) wayUsed('ways_plain', 'signed_in', 'after Other ways in');
  }
} catch (err) { /* no storage: nothing kept */ }

/** Finished answers of Rouh's in the transcript. */
function answersDone() {
  var t = $('transcript');
  return t ? Array.prototype.slice.call(t.querySelectorAll('.turn.assistant:not(.typing):not(.partial)')) : [];
}

/* rouh_words */

/** Where words are never marked. */
var WORD_SKIP = 'a, code, pre, button, summary, h1, h2, h3, .rouh-word, .step-tick, .tap-choices, .cites, sup';

/** @param {string} w */
function wordPattern(w) {
  return new RegExp('(^|[^\\p{L}\\p{N}_-])(' + w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')(?=$|[^\\p{L}\\p{N}_-])', 'u');
}

var WORD_RE = WAY.words.map(function (w) { return { w: w, re: wordPattern(w.word) }; });

function wordPopClose() {
  var old = $('rouhWordPop');
  if (old) old.remove();
  document.querySelectorAll('.rouh-word[aria-expanded="true"]').forEach(function (b) { b.setAttribute('aria-expanded', 'false'); });
}

/** @param {HTMLElement} btn @param {{word: string, say: string, href: string}} w */
function wordPopOpen(btn, w) {
  var was = btn.getAttribute('aria-expanded') === 'true';
  wordPopClose();
  if (was) return;
  var pop = el('div', 'rouh-word-pop');
  pop.id = 'rouhWordPop';
  pop.setAttribute('role', 'dialog');
  pop.setAttribute('aria-label', w.word);
  pop.appendChild(el('p', 'rouh-word-say', w.say));
  var row = el('div', 'rouh-word-acts');
  if (w.href) {
    var go = /** @type {HTMLAnchorElement} */ (el('a', 'ctl small', 'Open ' + w.word));
    go.href = w.href;
    row.appendChild(go);
  }
  var close = el('button', 'ctl small', 'Close');
  close.type = 'button';
  close.addEventListener('click', function () { wordPopClose(); btn.focus(); });
  row.appendChild(close);
  pop.appendChild(row);
  document.body.appendChild(pop);
  var r = btn.getBoundingClientRect();
  var width = Math.min(300, window.innerWidth - 32);
  pop.style.width = width + 'px';
  pop.style.left = Math.max(16, Math.min(r.left, window.innerWidth - width - 16)) + 'px';
  var below = r.bottom + 8;
  pop.style.top = (below + pop.offsetHeight > window.innerHeight - 8 ? Math.max(8, r.top - pop.offsetHeight - 8) : below) + 'px';
  btn.setAttribute('aria-expanded', 'true');
  close.focus();
  wayUsed('rouh_words', 'opened', w.word);
}

/** Mark the first of each of Rouh's own words in one answer's text. @param {Element} body */
function wordsMark(body) {
  if (body.getAttribute('data-words')) return;
  body.setAttribute('data-words', '1');
  var done = /** @type {Record<string, boolean>} */ ({});
  WORD_RE.forEach(function (pair) {
    var w = pair.w;
    if (done[w.word.toLowerCase().replace(/s$/, '')]) return;
    var walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        var p = n.parentElement;
        return p && !p.closest(WORD_SKIP) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
      }
    });
    var node;
    while ((node = walk.nextNode())) {
      var text = node.nodeValue || '';
      var m = pair.re.exec(text);
      if (!m) continue;
      var at = m.index + m[1].length;
      var rest = /** @type {Text} */ (node).splitText(at);
      rest.splitText(m[2].length);
      var btn = el('button', 'rouh-word', m[2]);
      btn.type = 'button';
      btn.setAttribute('aria-expanded', 'false');
      btn.title = 'What is ' + w.word + '?';
      btn.addEventListener('click', function (e) { e.stopPropagation(); wordPopOpen(/** @type {HTMLElement} */ (e.currentTarget), w); });
      rest.parentNode.replaceChild(btn, rest);
      done[w.word.toLowerCase().replace(/s$/, '')] = true;
      break;
    }
  });
}

function wordsDraw() {
  if (!WORD_RE.length) return;
  answersDone().forEach(function (turn) {
    answerBodies(turn).forEach(function (b) { b.querySelectorAll('.b-text').forEach(wordsMark); });
  });
}

if (wayOn('rouh_words')) {
  document.addEventListener('click', function (e) {
    var pop = $('rouhWordPop');
    if (pop && e.target instanceof Node && !pop.contains(e.target)) wordPopClose();
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && $('rouhWordPop')) wordPopClose(); });
  window.addEventListener('resize', wordPopClose);
}

/* steps_one */

/** The first list of numbered steps in an answer, as one at a time walks them. @param {Element} turn @returns {Element[]} */
function stepsOf(turn) {
  var found = /** @type {Element[]} */ ([]);
  answerBodies(turn).some(function (b) {
    return Array.prototype.some.call(b.querySelectorAll('ol'), function (/** @type {Element} */ list) {
      var items = Array.prototype.filter.call(list.children, function (/** @type {Element} */ c) { return c.tagName === 'LI'; });
      if (items.length < STEPS_FEWEST || asksWhich(list)) return false;
      if (items.some(function (/** @type {Element} */ li) { return String(li.textContent || '').trim().length > STEP_LONGEST; })) return false;
      found = items;
      return true;
    });
  });
  return found;
}

/** @param {Element[]} items */
function stepsKey(items) {
  return listKey(items.map(function (li) { return String(li.textContent || '').replace(/\s+/g, ' ').trim(); }).join('|')).replace('rouh.ticks.', 'rouh.onestep.');
}

/** @param {Element} turn */
function stepsOneOpen(turn) {
  var items = stepsOf(turn);
  if (!items.length) return;
  var key = stepsKey(items);
  var at = 0;
  try { at = Math.max(0, Math.min(items.length - 1, parseInt(localStorage.getItem(key) || '0', 10) || 0)); } catch (err) { at = 0; }
  var old = $('stepsOne');
  if (old) old.remove();
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'answer-reader steps-one'));
  dlg.id = 'stepsOne';
  dlg.setAttribute('aria-labelledby', 'stepsOneHead');
  var bar = el('div', 'answer-reader-bar');
  var head = el('h2', null, '');
  head.id = 'stepsOneHead';
  head.setAttribute('aria-live', 'polite');
  var close = el('button', 'ctl small', 'Close');
  close.type = 'button';
  close.addEventListener('click', function () { dlg.close(); });
  bar.append(head, close);
  var page = el('div', 'answer-reader-page');
  var step = el('div', 'steps-one-step b-text');
  page.appendChild(step);
  var foot = el('div', 'steps-one-foot');
  var back = el('button', 'ctl small', 'Back');
  back.type = 'button';
  var next = el('button', 'ctl small primary', 'Next');
  next.type = 'button';
  foot.append(back, next);
  function draw() {
    head.textContent = 'Step ' + (at + 1) + ' of ' + items.length;
    var copy = /** @type {Element} */ (items[at].cloneNode(true));
    copy.querySelectorAll('button, .step-tick, input, .tap-choices').forEach(function (n) { n.remove(); });
    copy.querySelectorAll('[id]').forEach(function (n) { n.removeAttribute('id'); });
    var p = el('div', 'steps-one-words');
    while (copy.firstChild) p.appendChild(copy.firstChild);
    step.replaceChildren(p);
    back.disabled = at === 0;
    next.textContent = at === items.length - 1 ? 'Done' : 'Next';
    try { localStorage.setItem(key, String(at)); } catch (err) { /* kept for this visit only */ }
  }
  back.addEventListener('click', function () { if (at > 0) { at -= 1; draw(); } });
  next.addEventListener('click', function () {
    if (at === items.length - 1) { try { localStorage.removeItem(key); } catch (err) { /* nothing kept */ } dlg.close(); return; }
    at += 1;
    draw();
  });
  dlg.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowRight' && at < items.length - 1) { at += 1; draw(); }
    if (e.key === 'ArrowLeft' && at > 0) { at -= 1; draw(); }
  });
  dlg.append(bar, page, foot);
  dlg.addEventListener('close', function () { dlg.remove(); });
  document.body.appendChild(dlg);
  draw();
  dlg.showModal();
  next.focus();
  wayUsed('steps_one', 'opened', items.length + ' steps, from step ' + (at + 1));
}

var STEPS_ICON = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" '
  + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 6h3M4 12h3M4 18h3M11 6h9M11 12h9M11 18h9"/><path d="M17 9l3 3-3 3"/></svg>';

function stepsOneDraw() {
  answersDone().forEach(function (turn) {
    var row = turn.querySelector(':scope > .turn-acts');
    if (!row || row.querySelector('.act-steps-one') || !stepsOf(turn).length) return;
    var b = el('button', 'act act-steps-one');
    b.type = 'button';
    b.title = 'One step at a time';
    b.setAttribute('aria-label', 'One step at a time');
    b.innerHTML = STEPS_ICON;
    b.addEventListener('click', function () { stepsOneOpen(turn); });
    var copy = row.querySelector('.act-reader') || row.querySelector('.act-copy');
    row.insertBefore(b, copy ? copy.nextSibling : row.firstChild);
  });
}

/* answer_reply */

var REPLY = { quote: '' };

/** The quote of an answer a reply carries: its first words, at most this long. */
var REPLY_LONG = 160;

/** @param {Element} turn */
function replyQuote(turn) {
  // innerText, as it is read: a space between its lines and list items, which textContent runs together.
  var words = answerBodies(turn).map(function (b) { return String(/** @type {HTMLElement} */ (b).innerText || b.textContent || ''); })
    .join(' ').replace(/\s+/g, ' ').trim();
  return words.length > REPLY_LONG ? words.slice(0, REPLY_LONG).replace(/\s+\S*$/, '') + '…' : words;
}

function replyDraw() {
  var row = $('answerReplyRow');
  if (!row) return;
  row.hidden = !REPLY.quote;
  var said = $('answerReplyWords');
  if (said) said.textContent = REPLY.quote;
}

/** @param {Element} turn */
function replyTo(turn) {
  REPLY.quote = replyQuote(turn);
  replyDraw();
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  if (box) box.focus();
}

var REPLY_ICON = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" '
  + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 6 6v5"/></svg>';

function replyButtonsDraw() {
  answersDone().forEach(function (turn) {
    var row = turn.querySelector(':scope > .turn-acts');
    if (!row || row.querySelector('.act-reply') || !replyQuote(turn)) return;
    var b = el('button', 'act act-reply');
    b.type = 'button';
    b.title = 'Reply to this answer';
    b.setAttribute('aria-label', 'Reply to this answer');
    b.innerHTML = REPLY_ICON;
    b.addEventListener('click', function () { replyTo(turn); });
    // After Copy, not first: the orb can sit over the start of the newest answer's row.
    var copy = row.querySelector('.act-copy');
    row.insertBefore(b, copy ? copy.nextSibling : row.firstChild);
  });
}

if (wayOn('answer_reply')) {
  (function () {
    var form = $('composer');
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    var inBox = $('composerBox');
    if (!form || !box || !inBox) return;
    var row = el('div', 'page-about answer-reply');
    row.id = 'answerReplyRow';
    row.hidden = true;
    var p = el('p');
    p.appendChild(el('b', null, 'Replying to: '));
    var words = el('span');
    words.id = 'answerReplyWords';
    p.appendChild(words);
    var x = el('button', 'ask-quote-x', '×');
    x.type = 'button';
    x.setAttribute('aria-label', 'Take the reply off');
    x.title = 'Take the reply off';
    x.addEventListener('click', function () { REPLY.quote = ''; replyDraw(); box.focus(); });
    row.append(p, x);
    form.insertBefore(row, inBox);
    // Into the message as it is sent, before the composer reads it: in capture, so first.
    document.addEventListener('submit', function (e) {
      if (e.target !== form || !REPLY.quote) return;
      var text = box.value.trim();
      if (!text) return;
      box.value = '> Replying to your answer: "' + REPLY.quote + '"\n\n' + text;
      wayUsed('answer_reply', 'sent', REPLY.quote.length + ' letters quoted');
      REPLY.quote = '';
      replyDraw();
    }, true);
  }());
}

if (wayOn('rouh_words') || wayOn('steps_one') || wayOn('answer_reply')) {
  var way = { timer: 0 };
  var wayTr = $('transcript');
  if (wayTr) {
    var drawWay = function () {
      if (wayOn('rouh_words')) wordsDraw();
      if (wayOn('steps_one')) stepsOneDraw();
      if (wayOn('answer_reply')) replyButtonsDraw();
    };
    new MutationObserver(function (changes) {
      var ours = changes.every(function (c) {
        var all = Array.prototype.slice.call(c.addedNodes).concat(Array.prototype.slice.call(c.removedNodes));
        return all.length > 0 && all.every(function (/** @type {Node} */ n) {
          return n instanceof Text || n instanceof Element && (n.classList.contains('rouh-word') || n.classList.contains('act-steps-one')
            || n.classList.contains('act-reply') || n.classList.contains('act-reader') || n.classList.contains('step-tick'));
        });
      });
      if (ours) return;
      window.clearTimeout(way.timer);
      way.timer = window.setTimeout(drawWay, 650);
    }).observe(wayTr, { childList: true, subtree: true });
    window.setTimeout(drawWay, 650);
  }
}

export { newHereOn, newHereUsed, doorOn };
