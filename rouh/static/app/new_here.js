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
 * And night 59's three (`rouh/first_way.py`), told which are on in `#rouhFirstWay`:
 * - ways_plain works on Other ways in (rouh/static/new_here_signin.js); counted here once signed in.
 * - rouh_words: the first of each of Rouh's own words in an answer is marked; a press says what it is.
 * - answer_reply: Reply under an answer quotes it above the chat's box and sends it with the message.
 */
import { goToAddress, newChatSaying } from 'app/cards.js';
import { chatIsWanted, chatOnScreen, growInput, narrow, ownName, SB, sbSet, sendTyped, setPane } from 'app/controls.js';
import { $, el, holdHelpLive, laterOf } from 'app/helpers.js';
import { firstStepOn } from 'app/first_steps.js';
import { addrBesideChat, addrWhenShown, NAV, navEntry, navGo } from 'app/address.js';
import { FIND_MORE, findShow } from 'app/search.js';
import { notify, ON_ERROR, ON_HOLD, ON_WORDS, plainError } from 'app/notices.js';
import { CANVAS, canvasLoad, copyText, threadName, WS } from 'app/runs.js';
import { chatById, CHATS, forksNamed, openChat } from 'app/chats.js';
import { S, send } from 'app/socket.js';
import { shared } from 'app/shared.js';
import { HTML_FRAME_CSP } from 'app/cardblocks.js';
import { openImage } from 'app/attachments.js';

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

/* An answer's words as they read (innerText), read once for each body drawn. innerText lays the page out,
   and the genes below read it for every answer of the chat after any change in it: in a long chat that was
   a layout of the whole page per answer, and the screen froze (17 December 2026). A body drawn again is a
   new element, so it is read again. */
/** @type {WeakMap<Element, string>} */
var READ_WORDS = new WeakMap();
/** @param {Element} turn */
function answerRead(turn) {
  return answerBodies(turn).map(function (b) {
    var got = READ_WORDS.get(b);
    if (got === undefined) {
      got = String(/** @type {HTMLElement} */ (b).innerText || b.textContent || '');
      // Not kept while the body is not drawn: innerText is then only its textContent.
      if (/** @type {HTMLElement} */ (b).offsetParent !== null) READ_WORDS.set(b, got);
    }
    return got;
  }).join(' ');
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
  head.tabIndex = -1;
  var close = el('button', 'ctl small', 'Close');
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
  /* The title takes the focus, not Close: a focus ring round Close was the loudest thing on a phone. */
  head.focus({ preventScroll: true });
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

/* answer_reply */

var REPLY = { quote: '' };

/** The quote of an answer a reply carries: its first words, at most this long. */
var REPLY_LONG = 160;

/** @param {Element} turn */
function replyQuote(turn) {
  // innerText, as it is read: a space between its lines and list items, which textContent runs together.
  var words = answerRead(turn).replace(/\s+/g, ' ').trim();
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
    // Whether it has words, without laying the page out: the quote itself is read when it is pressed.
    if (!row || row.querySelector('.act-reply') || !answerLength(turn)) return;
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
    // The reply is the box's it was started in, like its words (`boxGo`, app/controls.js).
    var quotes = /** @type {Record<string, string>} */ (Object.create(null));
    document.addEventListener('rouh:box-moved', function (e) {
      var d = /** @type {CustomEvent} */ (e).detail;
      quotes[d.from] = REPLY.quote;
      REPLY.quote = quotes[d.to] || '';
      replyDraw();
    });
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

if (wayOn('rouh_words') || wayOn('answer_reply')) {
  var way = { timer: 0 };
  var wayTr = $('transcript');
  if (wayTr) {
    var drawWay = function () {
      if (wayOn('rouh_words')) wordsDraw();
      if (wayOn('answer_reply')) replyButtonsDraw();
    };
    new MutationObserver(function (changes) {
      var ours = changes.every(function (c) {
        var all = Array.prototype.slice.call(c.addedNodes).concat(Array.prototype.slice.call(c.removedNodes));
        return all.length > 0 && all.every(function (/** @type {Node} */ n) {
          return n instanceof Text || n instanceof Element && (n.classList.contains('rouh-word')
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

/* ---------- night 60: rouh/first_ease.py ---------- */

/** @type {{on: string[]}} */
var EASE = (function () {
  try {
    var node = document.getElementById('rouhFirstEase');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function easeOn(name) { return EASE.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function easeUsed(name, event, detail) {
  fetch('/api/first-ease', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A small bubble beside a button, said for a few seconds: one at a time. */
var BUBBLE = { node: /** @type {HTMLElement | null} */ (null), timer: 0 };

function bubbleHide() {
  window.clearTimeout(BUBBLE.timer);
  if (BUBBLE.node) BUBBLE.node.hidden = true;
}

/** @param {Element} by @param {string} words @param {string} [lead] */
function bubbleSay(by, words, lead) {
  if (!BUBBLE.node) {
    var b = el('div', 'ease-bubble');
    b.id = 'easeBubble';
    b.setAttribute('role', 'status');
    b.setAttribute('aria-live', 'polite');
    b.hidden = true;
    document.body.appendChild(b);
    BUBBLE.node = b;
  }
  var tip = BUBBLE.node;
  // Pressed inside an open box over the page, it is said in that box: behind it nobody could read it.
  var home = by.closest('dialog[open]') || document.body;
  if (tip.parentNode !== home) home.appendChild(tip);
  tip.textContent = '';
  if (lead) tip.appendChild(el('b', null, lead + ' '));
  tip.appendChild(document.createTextNode(words));
  tip.hidden = false;
  var r = by.getBoundingClientRect();
  var w = tip.offsetWidth, h = tip.offsetHeight;
  tip.style.left = Math.round(Math.max(8, Math.min(window.innerWidth - w - 8, r.left + r.width / 2 - w / 2))) + 'px';
  // Above the whole composer when it is in it, never over the box the person types in.
  var box = by.closest('.composer-box');
  var top = box ? Math.min(r.top, box.getBoundingClientRect().top) : r.top;
  var above = top - h - 8;
  tip.style.top = Math.round(above >= 8 ? above : r.bottom + 8) + 'px';
  if (home !== document.body) {
    // A box that is blurred or scrolls counts from its own corner: put right by where it landed.
    var at = tip.getBoundingClientRect();
    tip.style.left = Math.round(2 * parseFloat(tip.style.left) - at.left) + 'px';
    tip.style.top = Math.round(2 * parseFloat(tip.style.top) - at.top) + 'px';
  }
  window.clearTimeout(BUBBLE.timer);
  BUBBLE.timer = window.setTimeout(bubbleHide, Math.max(3500, Math.min(9000, words.length * 70)));
}

/** A button's name, as it is said. @param {Element} b */
function buttonName(b) {
  var said = String(b.getAttribute('aria-label') || /** @type {HTMLElement} */ (b).innerText || b.textContent || '')
    .replace(/\s+/g, ' ').trim();
  return said.length > 40 ? said.slice(0, 40).replace(/\s+\S*$/, '') + '…' : said;
}

/** What a button says it does, or why it cannot: its tooltip's words. @param {Element} b */
function buttonWords(b) {
  var h = /** @type {HTMLElement} */ (b);
  return String(h.dataset.tipTouch || h.dataset.tip || b.getAttribute('title') || b.getAttribute('aria-description') || '')
    .replace(/\s+/g, ' ').trim();
}

/* dates_plain */

/** A date or a time as a machine writes it: 2026-12-03, 2026-12-03 14:00, 2026-12-03T14:00:00Z. */
var MACHINE_DATE = /\b(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?(?![\d:-])/g;

/** Where a date is left as it is: code, links and what other genes have marked. */
var DATE_SKIP = 'code, pre, a, kbd, samp, textarea, .plain-date, .rouh-word, .tap-choices, .cites';

/** The date as a person says it, or '' for one that is not a real date. @param {RegExpExecArray} m */
function datePlain(m) {
  var y = +m[1], mo = +m[2], d = +m[3];
  if (mo < 1 || mo > 12 || d < 1 || d > 31 || y < 1900 || y > 2200) return '';
  var at;
  if (m[4] && m[7]) at = new Date(m[0].replace(' ', 'T').replace(/([+-]\d{2})(\d{2})$/, '$1:$2'));
  else at = new Date(y, mo - 1, d, m[4] ? +m[4] : 0, m[5] ? +m[5] : 0);
  if (isNaN(at.getTime()) || at.getDate() !== (m[7] ? at.getDate() : d)) return '';
  /** @type {Intl.DateTimeFormatOptions} */
  var how = { weekday: 'long', day: 'numeric', month: 'long' };
  if (at.getFullYear() !== new Date().getFullYear()) how.year = 'numeric';
  var said = at.toLocaleDateString(undefined, how);
  if (m[4]) said += ', ' + at.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
  return said;
}

/** @param {Element} turn @returns {number} how many dates were said plainly */
function datesIn(turn) {
  var n = 0;
  answerBodies(turn).forEach(function (body) {
    var walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    /** @type {Text[]} */
    var texts = [];
    for (var t = walk.nextNode(); t; t = walk.nextNode()) {
      var up = t.parentElement;
      if (up && !up.closest(DATE_SKIP) && /\d{4}-\d{2}-\d{2}/.test(String(t.nodeValue || ''))) texts.push(/** @type {Text} */ (t));
    }
    texts.forEach(function (text) {
      var data = text.data, last = 0, m;
      var frag = document.createDocumentFragment();
      MACHINE_DATE.lastIndex = 0;
      while ((m = MACHINE_DATE.exec(data))) {
        var plain = datePlain(m);
        if (!plain) continue;
        frag.appendChild(document.createTextNode(data.slice(last, m.index)));
        var span = el('span', 'plain-date', plain);
        span.title = m[0];
        frag.appendChild(span);
        last = m.index + m[0].length;
        n += 1;
      }
      if (!last) return;
      frag.appendChild(document.createTextNode(data.slice(last)));
      if (text.parentNode) text.parentNode.replaceChild(frag, text);
    });
  });
  return n;
}

var DATES = { told: 0 };

function datesDraw() {
  answersDone().forEach(function (turn) {
    var h = /** @type {HTMLElement} */ (turn);
    if (h.dataset.datesPlain) return;
    h.dataset.datesPlain = '1';
    var n = datesIn(turn);
    // Counted once an answer at a time, and only so many a visit: an old chat's history is not news.
    if (n && DATES.told < 5) { DATES.told += 1; easeUsed('dates_plain', 'shown', n + (n === 1 ? ' date' : ' dates')); }
  });
}

/* why_disabled */

var WHY = { said: /** @type {string[]} */ ([]), pressed: /** @type {Element | null} */ (null), at: 0 };

if (easeOn('why_disabled')) {
  // A button greyed out by its own press, while it does its work, is not one that cannot be used.
  document.addEventListener('click', function (e) {
    var t = e.target instanceof Element ? e.target : null;
    var b = t ? t.closest('button, [role="button"]') : null;
    if (b) { WHY.pressed = b; WHY.at = Date.now(); }
  }, true);
  // A greyed-out button is never sent a click, but a press on it is still seen as it starts.
  document.addEventListener('pointerdown', function (e) {
    var t = e.target instanceof Element ? e.target : null;
    var b = t ? t.closest('button:disabled, [role="button"][aria-disabled="true"], button[aria-disabled="true"]') : null;
    if (!b) { bubbleHide(); return; }
    if (b === WHY.pressed && Date.now() - WHY.at < 4000) return;
    var name = buttonName(b);
    var words = buttonWords(b);
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    var form = $('composer');
    // A tooltip that only says what the button does gives no reason it is grey.
    var says = !words || !!name && words.toLowerCase().indexOf(name.toLowerCase()) === 0;
    // A button of the chat's box with no reason of its own, while the box is empty, waits for a message.
    if (says && form && box && form.contains(b) && !box.value.trim()) words = 'Write your message in the box first.';
    else if (says && words) {
      // Its tooltip says what it does, not why it is grey: said as that.
      words = 'What it does: ' + words.slice(name.length).replace(/^[\s:,.-]+/, '');
    }
    // Only a reason worth saying: a tooltip that is only the button's name says nothing new.
    if (!words || words.toLowerCase() === name.toLowerCase() || words === 'What it does: ') return;
    bubbleSay(b, words, name ? name + ' cannot be used now.' : 'This cannot be used now.');
    if (WHY.said.indexOf(name) < 0) { WHY.said.push(name); easeUsed('why_disabled', 'explained', name); }
  }, true);
}

/* hold_tip */

var HOLD = { timer: 0, shown: 0, x: 0, y: 0 };
var HOLD_MS = 500;

// Hold for help covers every button now, the composer's included (app/hold_help.js).
if (easeOn('hold_tip') && !holdHelpLive()) {
  (function () {
    var line = $('composerControls') || document.querySelector('.composer-box');
    if (!line) return;
    var holder = line;
    holder.classList.add('hold-tips');
    holder.addEventListener('pointerdown', function (e) {
      if (e.pointerType === 'mouse') return;
      var t = e.target instanceof Element ? e.target : null;
      var b = t ? t.closest('button, [role="button"]') : null;
      if (!b || !holder.contains(b) || /** @type {HTMLButtonElement} */ (b).disabled) return;
      var words = buttonWords(b) || buttonName(b);
      if (!words) return;
      HOLD.x = e.clientX; HOLD.y = e.clientY;
      window.clearTimeout(HOLD.timer);
      HOLD.timer = window.setTimeout(function () {
        HOLD.shown = Date.now();
        var name = buttonName(b);
        bubbleSay(b, words, name && name.length <= 24 && words.toLowerCase().indexOf(name.toLowerCase()) < 0 ? name + ':' : '');
        easeUsed('hold_tip', 'held', name);
      }, HOLD_MS);
    });
    var cancel = function () { window.clearTimeout(HOLD.timer); };
    holder.addEventListener('pointerup', cancel);
    holder.addEventListener('pointercancel', cancel);
    holder.addEventListener('pointermove', function (e) {
      if (Math.abs(e.clientX - HOLD.x) > 10 || Math.abs(e.clientY - HOLD.y) > 10) cancel();
    });
    // Letting go after the words were shown is not a press, and a held press opens no menu of the phone's.
    holder.addEventListener('click', function (e) {
      cancel();
      if (Date.now() - HOLD.shown < 1500) { HOLD.shown = 0; e.preventDefault(); e.stopPropagation(); }
    }, true);
    holder.addEventListener('contextmenu', function (e) {
      if (Date.now() - HOLD.shown < 1500 || HOLD.timer) e.preventDefault();
    });
  }());
}

/* answer_keep */

var KEEP_MOST = 3;
var KEEP_LONG = 120;

function keepChat() { return new URLSearchParams(location.search).get('chat') || 'conversation'; }

/** @returns {{q: string, at: number}[]} */
function keepRead() {
  try {
    var got = JSON.parse(localStorage.getItem('rouh.keep.' + keepChat()) || '[]');
    return Array.isArray(got) ? got.filter(function (k) { return k && typeof k.q === 'string'; }) : [];
  } catch (err) { return []; }
}

/** @param {{q: string, at: number}[]} list */
function keepWrite(list) {
  try { localStorage.setItem('rouh.keep.' + keepChat(), JSON.stringify(list.slice(0, KEEP_MOST))); } catch (err) { /* this page only */ }
}

/** An answer's first words, as it is kept and found again. @param {Element} turn */
function keepQuote(turn) {
  var words = answerRead(turn).replace(/\s+/g, ' ').trim();
  return words.length > KEEP_LONG ? words.slice(0, KEEP_LONG).replace(/\s+\S*$/, '') + '…' : words;
}

/** The answer on screen that a kept quote is, or null. @param {string} q */
function keepFind(q) {
  var all = answersDone();
  for (var i = all.length - 1; i >= 0; i--) if (keepQuote(all[i]) === q) return all[i];
  return null;
}

function keepStripDraw() {
  var strip = $('keptAnswers');
  if (!strip) return;
  var list = keepRead();
  strip.textContent = '';
  strip.hidden = !list.length;
  list.forEach(function (k, i) {
    var row = el('div', 'kept-answer');
    var p = el('p', 'kept-answer-say');
    p.appendChild(el('b', null, 'Kept: '));
    p.appendChild(document.createTextNode(k.q));
    var show = el('button', 'ctl small', 'Show');
    show.type = 'button';
    show.setAttribute('aria-label', 'Show the kept answer');
    show.addEventListener('click', function () {
      var turn = keepFind(k.q);
      easeUsed('answer_keep', 'shown', k.q.slice(0, 60));
      if (!turn) { p.title = 'It is further up in this chat: scroll up to load it.'; bubbleSay(show, 'It is further up in this chat: scroll up to load it, then press Show again.'); return; }
      turn.scrollIntoView({ block: 'start', behavior: 'smooth' });
      turn.classList.remove('kept-flash');
      void (/** @type {HTMLElement} */ (turn)).offsetWidth;
      turn.classList.add('kept-flash');
    });
    var x = el('button', 'ask-quote-x', '×');
    x.type = 'button';
    x.setAttribute('aria-label', 'Take it off the top');
    x.title = 'Take it off the top';
    x.addEventListener('click', function () {
      var now = keepRead();
      now.splice(i, 1);
      keepWrite(now);
      keepDraw();
    });
    row.append(p, show, x);
    strip.appendChild(row);
  });
}

var KEEP_ICON = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" '
  + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 4h6l-1 6 4 3v2H6v-2l4-3z"/><path d="M12 15v6"/></svg>';

function keepButtonsDraw() {
  var kept = keepRead().map(function (k) { return k.q; });
  // Every answer's words read first, and only then a button drawn: a button put in between two reads
  // makes the next read lay the whole page out again, once per answer of the chat.
  /** @type {{row: Element, q: string}[]} */
  var rows = [];
  answersDone().forEach(function (turn) {
    var row = turn.querySelector(':scope > .turn-acts');
    if (row) rows.push({ row: row, q: keepQuote(turn) });
  });
  rows.forEach(function (r) {
    var row = r.row, q = r.q;
    var b = /** @type {HTMLButtonElement | null} */ (row.querySelector('.act-keep'));
    if (!q) return;
    if (!b) {
      b = /** @type {HTMLButtonElement} */ (el('button', 'act act-keep'));
      b.type = 'button';
      b.innerHTML = KEEP_ICON;
      b.addEventListener('click', function () {
        var now = keepRead().filter(function (k) { return k.q !== q; });
        var on = /** @type {HTMLButtonElement} */ (this).getAttribute('aria-pressed') === 'true';
        if (!on) { now.unshift({ q: q, at: Date.now() }); easeUsed('answer_keep', 'kept', q.slice(0, 60)); }
        keepWrite(now);
        keepDraw();
      });
      var copy = row.querySelector('.act-copy');
      row.insertBefore(b, copy ? copy.nextSibling : row.firstChild);
    }
    var on = kept.indexOf(q) >= 0;
    if (b.getAttribute('aria-pressed') === (on ? 'true' : 'false')) return;
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    b.title = on ? 'Kept at the top of this chat: press to take it off' : 'Keep this answer at the top of the chat';
    b.setAttribute('aria-label', on ? 'Take it off the top of the chat' : 'Keep this answer at the top of the chat');
  });
}

function keepDraw() { keepStripDraw(); keepButtonsDraw(); }

if (easeOn('answer_keep')) {
  (function () {
    var tr = $('transcript');
    if (!tr || !tr.parentNode) return;
    var strip = el('div', 'kept-answers');
    strip.id = 'keptAnswers';
    strip.setAttribute('aria-label', 'Answers kept at the top of this chat');
    strip.hidden = true;
    tr.parentNode.insertBefore(strip, tr);
    var chat = keepChat();
    window.setInterval(function () { if (keepChat() !== chat) { chat = keepChat(); keepDraw(); } }, 1000);
    keepStripDraw();
  }());
}

if (easeOn('dates_plain') || easeOn('answer_keep')) {
  var ease = { timer: 0 };
  var easeTr = $('transcript');
  if (easeTr) {
    var drawEase = function () {
      if (easeOn('dates_plain')) datesDraw();
      if (easeOn('answer_keep')) keepButtonsDraw();
    };
    new MutationObserver(function (changes) {
      var ours = changes.every(function (c) {
        if (c.type === 'attributes') return true;
        var all = Array.prototype.slice.call(c.addedNodes).concat(Array.prototype.slice.call(c.removedNodes));
        return all.length > 0 && all.every(function (/** @type {Node} */ n) {
          return n instanceof Text || n instanceof Element && (n.classList.contains('plain-date') || n.classList.contains('act-keep')
            || n.classList.contains('rouh-word') || n.classList.contains('act-reply')
            || n.classList.contains('act-reader') || n.classList.contains('step-tick'));
        });
      });
      if (ours) return;
      window.clearTimeout(ease.timer);
      ease.timer = window.setTimeout(drawEase, 700);
    }).observe(easeTr, { childList: true, subtree: true });
    window.setTimeout(drawEase, 700);
  }
}

/* ---------- night 61: rouh/first_calm.py ---------- */

/** @type {{on: string[]}} */
var CALM = (function () {
  try {
    var node = document.getElementById('rouhFirstCalm');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function calmOn(name) { return CALM.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function calmUsed(name, event, detail) {
  fetch('/api/first-calm', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* links_press */

/** An email address, or a phone number written as one is dialled: with its country (+359 88 123 4567) or as (555) 123-4567. */
var REACH = /([A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})|((?:\+\d{1,3}[\s.-]?)(?:\(?\d{1,4}\)?[\s.-]?){2,5}\d{2,4}|\(\d{3}\)\s?\d{3}[\s.-]\d{4})(?![\d@])/g;

/** Where a number or an address is left as it is. */
var REACH_SKIP = 'code, pre, a, kbd, samp, button, textarea, .calm-link, .plain-date, .rouh-word, .tap-choices, .cites, sup';

/** @param {Element} turn @returns {number} how many were made pressable */
function reachIn(turn) {
  var n = 0;
  answerBodies(turn).forEach(function (body) {
    var walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    /** @type {Text[]} */
    var texts = [];
    for (var t = walk.nextNode(); t; t = walk.nextNode()) {
      var up = t.parentElement;
      if (up && !up.closest(REACH_SKIP) && /@|\+\d|\(\d{3}\)/.test(String(t.nodeValue || ''))) texts.push(/** @type {Text} */ (t));
    }
    texts.forEach(function (text) {
      var data = text.data, last = 0, m;
      var frag = document.createDocumentFragment();
      REACH.lastIndex = 0;
      while ((m = REACH.exec(data))) {
        var said = m[0].replace(/[\s.-]+$/, '');
        var href = '';
        if (m[1]) href = 'mailto:' + said;
        else {
          var digits = said.replace(/[^\d+]/g, '');
          var count = digits.replace(/\D/g, '').length;
          if (count < 8 || count > 15) continue;
          href = 'tel:' + (said.charAt(0) === '+' ? digits : digits.replace(/^\+?/, ''));
        }
        frag.appendChild(document.createTextNode(data.slice(last, m.index)));
        var a = /** @type {HTMLAnchorElement} */ (el('a', 'calm-link', said));
        a.href = href;
        a.dataset.reach = m[1] ? 'email' : 'phone';
        a.title = m[1] ? 'Write to ' + said : 'Call ' + said;
        frag.appendChild(a);
        last = m.index + said.length;
        n += 1;
      }
      if (!last) return;
      frag.appendChild(document.createTextNode(data.slice(last)));
      if (text.parentNode) text.parentNode.replaceChild(frag, text);
    });
  });
  return n;
}

function reachDraw() {
  answersDone().forEach(function (turn) {
    var h = /** @type {HTMLElement} */ (turn);
    if (h.dataset.calmReach) return;
    h.dataset.calmReach = '1';
    reachIn(turn);
  });
}

if (calmOn('links_press')) {
  document.addEventListener('click', function (e) {
    var a = e.target instanceof Element ? e.target.closest('a.calm-link') : null;
    if (a) calmUsed('links_press', 'pressed', /** @type {HTMLElement} */ (a).dataset.reach || '');
  }, true);
}

/* key_caught */

/** What looks like a key or a password, by its shape, and what it is called. */
var KEY_SHAPES = [
  { re: /\bsk-ant-[A-Za-z0-9_-]{20,}/, what: 'an Anthropic key' },
  { re: /\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}/, what: 'an OpenAI key' },
  { re: /\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})/, what: 'a GitHub token' },
  { re: /\bxox[abprs]-[A-Za-z0-9-]{10,}/, what: 'a Slack token' },
  { re: /\bAKIA[0-9A-Z]{16}\b/, what: 'an Amazon key' },
  { re: /\bAIza[0-9A-Za-z_-]{35}\b/, what: 'a Google key' },
  { re: /\b\d{8,10}:[A-Za-z0-9_-]{35}\b/, what: 'a Telegram bot\'s token' },
  { re: /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/, what: 'a sign-in token' },
  { re: /\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{16,}/, what: 'a Stripe key' },
  { re: /(?:password|passwd|pwd|passcode|парола|пароль)\s*(?:is|:|=)\s*\S{4,}/i, what: 'a password' }
];

var KEYC = { anyway: '', said: '' };

/** The first key or password in the words, or null. @param {string} words */
function keyIn(words) {
  for (var i = 0; i < KEY_SHAPES.length; i++) {
    var m = KEY_SHAPES[i].re.exec(words);
    if (m) return { what: KEY_SHAPES[i].what, found: m[0], at: m.index };
  }
  return null;
}

function keyPanel() {
  var have = $('calmKey');
  if (have) return have;
  // Inside the chat's box, over the words: the corner's menu button sits above the box and would hide it.
  var holder = document.querySelector('#composer .composer-box') || $('composer');
  if (!holder) return null;
  var p = el('div', 'calm-key');
  p.id = 'calmKey';
  p.setAttribute('role', 'alert');
  p.hidden = true;
  holder.insertBefore(p, holder.firstChild);
  return p;
}

function keyHide() { var p = $('calmKey'); if (p) p.hidden = true; KEYC.said = ''; }

/** @param {{what: string, found: string, at: number}} got */
function keySay(got) {
  var p = keyPanel();
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  if (!p || !box) return;
  KEYC.said = got.found;
  p.textContent = '';
  var say = el('p', 'calm-key-say');
  say.appendChild(el('b', null, 'This looks like ' + got.what + '. '));
  say.appendChild(document.createTextNode('A chat keeps every word in its history, where it can be read again. '
    + (got.what === 'a password' ? 'Rouh never needs your passwords.' : 'Keys are kept sealed in Keys, never in a chat.')));
  p.appendChild(say);
  var acts = el('div', 'calm-key-acts');
  var out = el('button', 'ctl small primary', 'Take it out');
  out.type = 'button';
  out.addEventListener('click', function () {
    var now = keyIn(box.value);
    if (now) {
      box.value = (box.value.slice(0, now.at) + box.value.slice(now.at + now.found.length)).replace(/[ \t]{2,}/g, ' ');
      box.dispatchEvent(new Event('input', { bubbles: true }));
    }
    calmUsed('key_caught', 'taken_out', got.what);
    box.focus();
    var next = keyIn(box.value);
    if (next) keySay(next); else keyHide();
  });
  acts.appendChild(out);
  if (got.what !== 'a password') {
    var keys = el('button', 'ctl small', 'Open Keys');
    keys.type = 'button';
    keys.addEventListener('click', function () { goToAddress('/anatomy/connections/keys'); });
    acts.appendChild(keys);
  }
  var anyway = el('button', 'ctl small', 'Send anyway');
  anyway.type = 'button';
  anyway.addEventListener('click', function () {
    KEYC.anyway = got.found;
    keyHide();
    var form = /** @type {HTMLFormElement | null} */ ($('composer'));
    if (form) { if (form.requestSubmit) form.requestSubmit(); else form.submit(); }
  });
  acts.appendChild(anyway);
  p.appendChild(acts);
  p.hidden = false;
  keyClearOrb(p);
  // The box grows with the panel, and the corner's button moves with it: measured again once it has.
  window.setTimeout(function () { keyClearOrb(p); }, 350);
}

/** The corner's menu button floats over the bottom left: the panel's words and buttons start past it. @param {HTMLElement} p */
function keyClearOrb(p) {
  p.style.paddingLeft = '';
  var r = p.getBoundingClientRect();
  var right = 0;
  document.querySelectorAll('#orbLayer .orb-box, #orbLayer button').forEach(function (n) {
    var o = n.getBoundingClientRect();
    if (!o.width || o.right <= r.left || o.left >= r.right || o.bottom <= r.top || o.top >= r.bottom) return;
    right = Math.max(right, o.right);
  });
  if (right) p.style.paddingLeft = Math.round(right - r.left + 10) + 'px';
}

function keyLook() {
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  if (!box) return null;
  var got = keyIn(box.value);
  if (!got || got.found === KEYC.anyway) { keyHide(); return null; }
  if (got.found !== KEYC.said) keySay(got);
  return got;
}

if (calmOn('key_caught')) {
  (function () {
    var box = $('input');
    if (!box) return;
    var timer = 0;
    box.addEventListener('input', function () { window.clearTimeout(timer); timer = window.setTimeout(keyLook, 250); });
    /** Held back before it goes, while a key is in it: in capture, before the chat's own sending. @param {Event} e */
    var hold = function (e) {
      if (!keyLook()) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      var first = /** @type {HTMLElement | null} */ (document.querySelector('#calmKey button'));
      if (first) first.focus();
    };
    document.addEventListener('submit', function (e) { if (e.target === $('composer')) hold(e); }, true);
    document.addEventListener('click', function (e) {
      var t = e.target instanceof Element ? e.target : null;
      if (t && t.closest('#forkBtn')) hold(e);
    }, true);
    box.addEventListener('keydown', function (e) { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) hold(e); }, true);
    var again = 0;
    window.addEventListener('resize', function () {
      window.clearTimeout(again);
      again = window.setTimeout(function () { var p = $('calmKey'); if (p && !p.hidden) keyClearOrb(p); }, 400);
    });
  }());
}

/* my_questions */

var MYQ_FEWEST = 4;

/** The questions asked in this chat, as drawn, oldest first. */
function myQuestions() {
  var t = $('transcript');
  if (!t) return [];
  return Array.prototype.slice.call(t.querySelectorAll('.turn.user:not(.steered):not(.waiting)')).map(function (/** @type {Element} */ turn) {
    var words = Array.prototype.map.call(turn.querySelectorAll('.turn-body'), function (/** @type {HTMLElement} */ b) {
      return String(b.innerText || b.textContent || '');
    }).join(' ').replace(/\s+/g, ' ').trim();
    return { turn: turn, words: words.length > 90 ? words.slice(0, 90).replace(/\s+\S*$/, '') + '…' : words };
  }).filter(function (q) { return q.words; });
}

function myqClose() {
  var list = $('myQuestionsList');
  var b = $('myQuestionsBtn');
  if (list) list.hidden = true;
  if (b) b.setAttribute('aria-expanded', 'false');
}

function myqDraw() {
  var bar = $('myQuestions');
  if (!bar) return;
  var all = myQuestions();
  bar.hidden = all.length < MYQ_FEWEST;
  var b = $('myQuestionsBtn');
  if (b) b.textContent = 'Your questions (' + all.length + ')';
  if (bar.hidden) myqClose();
}

function myqOpen() {
  var list = $('myQuestionsList');
  var b = $('myQuestionsBtn');
  if (!list || !b) return;
  if (!list.hidden) { myqClose(); return; }
  list.textContent = '';
  myQuestions().reverse().slice(0, 40).forEach(function (q) {
    var li = el('li');
    var go = el('button', 'calm-q', q.words);
    go.type = 'button';
    go.addEventListener('click', function () {
      myqClose();
      q.turn.scrollIntoView({ block: 'start', behavior: 'smooth' });
      q.turn.classList.remove('kept-flash');
      void (/** @type {HTMLElement} */ (q.turn)).offsetWidth;
      q.turn.classList.add('kept-flash');
      calmUsed('my_questions', 'jumped', q.words.slice(0, 60));
    });
    li.appendChild(go);
    list.appendChild(li);
  });
  list.hidden = false;
  b.setAttribute('aria-expanded', 'true');
  var first = /** @type {HTMLElement | null} */ (list.querySelector('button'));
  if (first) first.focus();
}

if (calmOn('my_questions')) {
  (function () {
    var tr = $('transcript');
    if (!tr || !tr.parentNode) return;
    var bar = el('div', 'calm-myq');
    bar.id = 'myQuestions';
    bar.hidden = true;
    var b = el('button', 'ctl small', 'Your questions');
    b.type = 'button';
    b.id = 'myQuestionsBtn';
    b.title = 'What you asked in this chat: press one to go back to it';
    b.setAttribute('aria-expanded', 'false');
    b.setAttribute('aria-controls', 'myQuestionsList');
    b.addEventListener('click', myqOpen);
    var list = el('ul', 'calm-myq-list');
    list.id = 'myQuestionsList';
    list.setAttribute('aria-label', 'Your questions in this chat, newest first');
    list.hidden = true;
    bar.append(b, list);
    tr.parentNode.insertBefore(bar, tr);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !list.hidden) { myqClose(); b.focus(); } });
    document.addEventListener('pointerdown', function (e) {
      if (!list.hidden && e.target instanceof Node && !bar.contains(e.target)) myqClose();
    });
    var timer = 0;
    new MutationObserver(function () { window.clearTimeout(timer); timer = window.setTimeout(myqDraw, 600); })
      .observe(tr, { childList: true });
    window.setTimeout(myqDraw, 700);
  }());
}

/* tab_told */

var TOLD = { base: -1, on: false, word: 'Answered · ' };

function toldPaint() {
  if (!TOLD.on) return;
  if (document.title.indexOf(TOLD.word) !== 0) document.title = TOLD.word + document.title;
}

if (calmOn('tab_told')) {
  (function () {
    var tr = $('transcript');
    if (!tr) return;
    document.addEventListener('visibilitychange', function () {
      if (document.hidden) { TOLD.base = answersDone().length; return; }
      if (TOLD.on) {
        TOLD.on = false;
        if (document.title.indexOf(TOLD.word) === 0) document.title = document.title.slice(TOLD.word.length);
        calmUsed('tab_told', 'came_back', document.title.slice(0, 60));
      }
      TOLD.base = -1;
    });
    new MutationObserver(function () {
      if (!document.hidden || TOLD.base < 0) return;
      if (answersDone().length > TOLD.base) { TOLD.on = true; toldPaint(); }
    }).observe(tr, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
    // The tab's name is set again as the address moves: put the word back while the tab is away.
    window.setInterval(function () { if (document.hidden) toldPaint(); }, 2000);
  }());
}

if (calmOn('links_press')) {
  var calm = { timer: 0 };
  var calmTr = $('transcript');
  if (calmTr) {
    new MutationObserver(function (changes) {
      var ours = changes.every(function (c) {
        var all = Array.prototype.slice.call(c.addedNodes).concat(Array.prototype.slice.call(c.removedNodes));
        return all.length > 0 && all.every(function (/** @type {Node} */ n) {
          return n instanceof Text || n instanceof Element && (n.classList.contains('calm-link') || n.classList.contains('plain-date')
            || n.classList.contains('act-keep') || n.classList.contains('rouh-word')
            || n.classList.contains('act-reply') || n.classList.contains('act-reader') || n.classList.contains('step-tick'));
        });
      });
      if (ours) return;
      window.clearTimeout(calm.timer);
      calm.timer = window.setTimeout(reachDraw, 750);
    }).observe(calmTr, { childList: true, subtree: true });
    window.setTimeout(reachDraw, 750);
  }
}

/* ---------- night 62: rouh/first_glad.py ---------- */

/** @type {{on: string[]}} */
var GLAD = (function () {
  try {
    var node = document.getElementById('rouhFirstGlad');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function gladOn(name) { return GLAD.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function gladUsed(name, event, detail) {
  fetch('/api/first-glad', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* web_links */

/** A web address written out: with its scheme, or starting www. */
var WEB = /\b(?:https?:\/\/|www\.)[^\s<>"'`]+/gi;

/** Where an address is left as it is. */
var WEB_SKIP = 'code, pre, a, kbd, samp, button, textarea, .calm-link, .plain-date, .rouh-word, .tap-choices, .cites, sup';

/** @param {Element} body @returns {number} how many were made links */
function webIn(body) {
  var n = 0;
  var walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
  /** @type {Text[]} */
  var texts = [];
  for (var t = walk.nextNode(); t; t = walk.nextNode()) {
    var up = t.parentElement;
    if (up && !up.closest(WEB_SKIP) && /https?:\/\/|www\./i.test(String(t.nodeValue || ''))) texts.push(/** @type {Text} */ (t));
  }
  texts.forEach(function (text) {
    var data = text.data, last = 0, m;
    var frag = document.createDocumentFragment();
    WEB.lastIndex = 0;
    while ((m = WEB.exec(data))) {
      // A full stop, a comma or a bracket that closes the sentence is not the address's.
      var said = m[0].replace(/[.,;:!?]+$/, '');
      while (/\)$/.test(said) && (said.match(/\(/g) || []).length < (said.match(/\)/g) || []).length) said = said.slice(0, -1);
      if (!/\.[a-z]{2,}/i.test(said)) continue;
      var href = /^www\./i.test(said) ? 'https://' + said : said;
      try { if (!/^https?:$/.test(new URL(href).protocol)) continue; } catch (err) { continue; }
      frag.appendChild(document.createTextNode(data.slice(last, m.index)));
      var a = /** @type {HTMLAnchorElement} */ (el('a', 'calm-link glad-web', said));
      a.href = href;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.title = 'Open ' + said + ' in a new tab';
      frag.appendChild(a);
      last = m.index + said.length;
      WEB.lastIndex = last;
      n += 1;
    }
    if (!last) return;
    frag.appendChild(document.createTextNode(data.slice(last)));
    if (text.parentNode) text.parentNode.replaceChild(frag, text);
  });
  return n;
}

function webDraw() {
  answersDone().forEach(function (turn) {
    answerBodies(turn).forEach(function (body) {
      var h = /** @type {HTMLElement} */ (body);
      if (h.dataset.gladWeb) return;
      h.dataset.gladWeb = '1';
      webIn(body);
    });
  });
}

if (gladOn('web_links')) {
  document.addEventListener('click', function (e) {
    var a = e.target instanceof Element ? e.target.closest('a.glad-web') : null;
    if (a) {
      var host = '';
      try { host = new URL(/** @type {HTMLAnchorElement} */ (a).href).host; } catch (err) { /* left out */ }
      gladUsed('web_links', 'pressed', host);
    }
  }, true);
}

/* answer_contents */

var CONTENTS_ICON = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" '
  + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6h11M9 12h11M9 18h11"/><path d="M4 6h.01M4 12h.01M4 18h.01"/></svg>';

/** The headings of an answer. @param {Element} turn @returns {HTMLElement[]} */
function headingsOf(turn) {
  /** @type {HTMLElement[]} */
  var got = [];
  answerBodies(turn).forEach(function (body) {
    body.querySelectorAll('h1, h2, h3, h4, h5, h6').forEach(function (h) {
      if (String(h.textContent || '').trim()) got.push(/** @type {HTMLElement} */ (h));
    });
  });
  return got;
}

/** @param {Element} turn @param {HTMLButtonElement} b */
function contentsToggle(turn, b) {
  var have = turn.querySelector(':scope > .glad-contents');
  if (have) { have.remove(); b.setAttribute('aria-expanded', 'false'); return; }
  var heads = headingsOf(turn);
  var nav = el('nav', 'glad-contents');
  nav.setAttribute('aria-label', 'Contents of this answer');
  nav.appendChild(el('p', 'glad-contents-say', 'In this answer, ' + heads.length + ' parts:'));
  var ol = el('ol', 'glad-contents-list');
  heads.forEach(function (h, i) {
    var li = el('li');
    var go = el('button', 'glad-contents-go', String(h.textContent || '').replace(/\s+/g, ' ').trim());
    go.type = 'button';
    go.addEventListener('click', function () {
      gladUsed('answer_contents', 'jumped', (i + 1) + ' of ' + heads.length);
      h.scrollIntoView({ block: 'start', behavior: 'smooth' });
      h.classList.add('glad-here');
      window.setTimeout(function () { h.classList.remove('glad-here'); }, 1800);
    });
    li.appendChild(go);
    ol.appendChild(li);
  });
  nav.appendChild(ol);
  var row = turn.querySelector(':scope > .turn-acts');
  turn.insertBefore(nav, row ? row.nextSibling : null);
  b.setAttribute('aria-expanded', 'true');
}

function contentsDraw() {
  answersDone().forEach(function (turn) {
    var row = turn.querySelector(':scope > .turn-acts');
    if (!row || row.querySelector('.act-contents')) return;
    if (headingsOf(turn).length < 3) return;
    var b = /** @type {HTMLButtonElement} */ (el('button', 'act act-contents'));
    b.type = 'button';
    b.innerHTML = CONTENTS_ICON;
    b.title = 'Contents of this answer';
    b.setAttribute('aria-label', 'Contents of this answer');
    b.setAttribute('aria-expanded', 'false');
    b.addEventListener('click', function () { contentsToggle(turn, b); });
    var copy = row.querySelector('.act-copy');
    row.insertBefore(b, copy ? copy.nextSibling : row.firstChild);
  });
}

/* read_place */

/** Where this chat's place is kept on this device. */
function placeKey() { return 'rouh.readPlace.' + location.pathname + location.search; }

/** The first words of a turn, to know it again. @param {Element} turn */
function placeWords(turn) { return String(turn.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 60); }

/** The place kept when the page opened, read once before anything scrolls. @type {{i: number, words: string, off: number} | null} */
var PLACE_WAS = (function () {
  if (!gladOn('read_place')) return null;
  try { var got = JSON.parse(localStorage.getItem(placeKey()) || 'null'); return got && got.words ? got : null; } catch (err) { return null; }
}());

var PLACE = { keep: false, timer: 0 };

function placeKeep() {
  var t = $('transcript');
  if (!t || !PLACE.keep) return;
  try {
    if (t.scrollHeight - t.scrollTop - t.clientHeight <= 40) { localStorage.removeItem(placeKey()); return; }
    var top = t.getBoundingClientRect().top;
    var turns = t.querySelectorAll(':scope > .turn');
    for (var i = 0; i < turns.length; i++) {
      var r = turns[i].getBoundingClientRect();
      if (r.bottom > top + 8) {
        localStorage.setItem(placeKey(), JSON.stringify({ i: i, words: placeWords(turns[i]), off: Math.round(top - r.top) }));
        return;
      }
    }
  } catch (err) { /* this device keeps nothing */ }
}

function placeOffer() {
  PLACE.keep = true;
  var was = PLACE_WAS;
  var t = $('transcript');
  if (!was || !t) return;
  var turns = t.querySelectorAll(':scope > .turn');
  var turn = turns[was.i] && placeWords(turns[was.i]) === was.words ? turns[was.i]
    : Array.prototype.filter.call(turns, function (/** @type {Element} */ x) { return placeWords(x) === was.words; })[0];
  if (!turn) return;
  var tr = t.getBoundingClientRect(), r = turn.getBoundingClientRect();
  if (r.top >= tr.top - 8 && r.top <= tr.bottom - 40) return;
  var j = $('jumpLatest');
  var b = el('button', 'jump glad-back', 'Back to where you were reading');
  b.type = 'button';
  b.id = 'gladBack';
  var x = el('button', 'glad-back-x');
  x.type = 'button';
  x.setAttribute('aria-label', 'Stay here');
  x.textContent = '×';
  var wrap = el('div', 'glad-back-wrap');
  wrap.appendChild(b);
  wrap.appendChild(x);
  var holder = j && j.parentNode ? j.parentNode : t.parentNode;
  if (!holder) return;
  holder.appendChild(wrap);
  // At the foot of the messages, where Latest is, and above whatever floats there (the corner's menu on a phone);
  // placed again a moment later, since those come in after the chat.
  var place = function () {
    if (!wrap.isConnected) return;
    var box = /** @type {Element} */ (holder).getBoundingClientRect();
    var tb = t.getBoundingClientRect();
    var h = wrap.offsetHeight;
    var y = Math.min(tb.bottom, box.bottom) - 12 - h;
    var wr = wrap.getBoundingClientRect();
    for (var step = 0; step < 6; step++) {
      var over = null;
      for (var k = 0; k < 3 && !over; k++) {
        var px = wr.left + 4 + k * (wr.width - 8) / 2;
        for (var py = y; py <= y + h && !over; py += h / 2) {
          var hit = document.elementsFromPoint(px, py).filter(function (o) { return !wrap.contains(o); })[0];
          if (hit && !t.contains(hit) && hit !== holder && hit !== document.body && hit !== document.documentElement
            && !hit.contains(/** @type {Node} */ (holder))) over = hit;
        }
      }
      if (!over) break;
      y = over.getBoundingClientRect().top - 8 - h;
    }
    wrap.style.top = Math.max(8, Math.round(y - box.top)) + 'px';
  };
  place();
  window.setTimeout(place, 700);
  var gone = window.setTimeout(function () { wrap.remove(); }, 20000);
  b.addEventListener('click', function () {
    window.clearTimeout(gone);
    wrap.remove();
    var tt = $('transcript');
    if (!tt || !turn.isConnected) return;
    tt.scrollTop += turn.getBoundingClientRect().top - tt.getBoundingClientRect().top + (was ? was.off : 0);
    gladUsed('read_place', 'returned', 'turn ' + (was ? was.i : 0));
  });
  x.addEventListener('click', function () { window.clearTimeout(gone); wrap.remove(); });
  // Gone once the person scrolls the chat themselves: they have chosen where to read.
  var mine = function () { window.clearTimeout(gone); wrap.remove(); };
  t.addEventListener('wheel', mine, { once: true, passive: true });
  t.addEventListener('touchmove', mine, { once: true, passive: true });
}

if (gladOn('read_place')) {
  (function () {
    var t = $('transcript');
    if (!t) return;
    t.addEventListener('scroll', function () {
      window.clearTimeout(PLACE.timer);
      PLACE.timer = window.setTimeout(placeKeep, 400);
    }, { passive: true });
    window.addEventListener('pagehide', placeKeep);
    // Once the history is drawn and the chat has gone to its end, as it does when it opens.
    window.setTimeout(placeOffer, 2500);
  }());
}

/* quote_part */

/** @type {HTMLButtonElement | null} */
var QUOTE_BUTTON = null;
var QUOTE = { words: '' };

function quoteHide() { if (QUOTE_BUTTON) QUOTE_BUTTON.hidden = true; }

function quoteButton() {
  if (QUOTE_BUTTON) return QUOTE_BUTTON;
  var b = /** @type {HTMLButtonElement} */ (el('button', 'select-ask glad-quote'));
  b.type = 'button';
  b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7h4v4H8c0 2 1 3 3 3v2c-3 0-4-2-4-5zM14 7h4v4h-3c0 2 1 3 3 3v2c-3 0-4-2-4-5z"/></svg>';
  b.appendChild(el('span', null, 'Quote'));
  b.title = 'Quote these words in your reply';
  b.hidden = true;
  b.addEventListener('mousedown', function (e) { e.preventDefault(); });
  b.addEventListener('click', quoteIt);
  document.body.appendChild(b);
  QUOTE_BUTTON = b;
  return b;
}

/** The answer's words a node is in, or null. @param {Node | null} node */
function quoteBodyOf(node) {
  var at = node && (node.nodeType === 1 ? /** @type {Element} */ (node) : node.parentElement);
  var body = at && at.closest ? at.closest('.turn.assistant > .turn-body') : null;
  return body && !at.closest('button, textarea, input') ? body : null;
}

function quoteLook() {
  var sel = window.getSelection();
  var words = sel && !sel.isCollapsed ? String(sel.toString()).replace(/\s+/g, ' ').trim() : '';
  var body = words && sel ? quoteBodyOf(sel.anchorNode) : null;
  if (!words || !body || !sel || quoteBodyOf(sel.focusNode) !== body || words.length < 2 || words.length > 1200) { quoteHide(); return; }
  var rect = sel.getRangeAt(0).getBoundingClientRect();
  if (!rect.width && !rect.height) { quoteHide(); return; }
  QUOTE.words = words;
  var b = quoteButton();
  b.hidden = false;
  var w = b.offsetWidth, h = b.offsetHeight;
  var left = rect.left + rect.width / 2 - w / 2;
  // Beside another button offered for the same words.
  var other = /** @type {HTMLElement | null} */ (document.querySelector('.select-ask:not(.glad-quote):not([hidden])'));
  if (other) left = other.getBoundingClientRect().right + 8;
  left = Math.max(8, Math.min(left, window.innerWidth - w - 8));
  var top = rect.bottom + 8 + h > window.innerHeight - 8 ? rect.top - h - 8 : rect.bottom + 8;
  b.style.left = Math.round(left) + 'px';
  b.style.top = Math.round(Math.max(8, top)) + 'px';
}

function quoteIt() {
  var words = QUOTE.words;
  quoteHide();
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  if (!words || !box) return;
  try { (window.getSelection() || { removeAllRanges: function () {} }).removeAllRanges(); } catch (err) { /* nothing selected */ }
  var quoted = words.split(/\n/).map(function (l) { return '> ' + l; }).join('\n');
  var had = box.value.replace(/\s+$/, '');
  box.value = (had ? had + '\n\n' : '') + quoted + '\n\n';
  box.dispatchEvent(new Event('input', { bubbles: true }));
  box.focus();
  box.setSelectionRange(box.value.length, box.value.length);
  gladUsed('quote_part', 'quoted', words.length + ' characters');
}

if (gladOn('quote_part')) {
  var QUOTE_TIMER = 0;
  document.addEventListener('selectionchange', function () {
    window.clearTimeout(QUOTE_TIMER);
    QUOTE_TIMER = window.setTimeout(quoteLook, 300);
  });
  window.addEventListener('scroll', quoteHide, true);
  window.addEventListener('resize', quoteHide);
}

if (gladOn('web_links') || gladOn('answer_contents')) {
  (function () {
    var tr = $('transcript');
    if (!tr) return;
    var timer = 0;
    var draw = function () {
      if (gladOn('web_links')) webDraw();
      if (gladOn('answer_contents')) contentsDraw();
    };
    new MutationObserver(function () { window.clearTimeout(timer); timer = window.setTimeout(draw, 700); })
      .observe(tr, { childList: true, subtree: true });
    window.setTimeout(draw, 700);
  }());
}

/* ---------- night 63: rouh/first_kind.py ---------- */

/** @type {{on: string[]}} */
var KIND = (function () {
  try {
    var node = document.getElementById('rouhFirstKind');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function kindOn(name) { return KIND.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function kindUsed(name, event, detail) {
  fetch('/api/first-kind', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** The tables of the finished answers. @returns {HTMLTableElement[]} */
function kindTables() {
  /** @type {HTMLTableElement[]} */
  var got = [];
  answersDone().forEach(function (turn) {
    answerBodies(turn).forEach(function (body) {
      body.querySelectorAll('table').forEach(function (t) { got.push(/** @type {HTMLTableElement} */ (t)); });
    });
  });
  return got;
}

/** A table of an answer in a box of its own, once: what both table genes hang on.
 * @param {HTMLTableElement} table @returns {HTMLElement} */
function kindWrap(table) {
  var up = table.parentElement;
  if (up && up.classList.contains('kind-table')) return up;
  var box = el('div', 'kind-table');
  table.parentNode && table.parentNode.insertBefore(box, table);
  box.appendChild(table);
  return box;
}

/* table_more */

/** The least width of a table's own room for its first column to stay put: a phone's is under it. */
var HELD_ROOM = 560;

/** Whether the first column may stay put while the rest slides: only where any two columns next to each other
 * still show whole beside it (Petar, 24 December 2026: on his iPhone a long first column left a few pixels for
 * the rest). Judged by the room the table has, not the screen's width: a chat is a narrow panel on a desk too.
 * Reads the layout and changes nothing. @param {HTMLTableElement} table */
function heldFits(table) {
  var room = table.clientWidth, row = table.rows[0];
  if (room < HELD_ROOM || table.scrollWidth <= room + 2 || !row || row.cells.length < 3) return false;
  var widths = Array.prototype.map.call(row.cells, function (/** @type {HTMLElement} */ c) { return c.offsetWidth; });
  var pair = 0;
  for (var i = 1; i < widths.length - 1; i++) pair = Math.max(pair, widths[i] + widths[i + 1]);
  return widths[0] + pair <= room;
}

/** Many tables at once, measured before any is marked. A first column that slides and would take about half of
 * the table's room is wrapped, so the columns after it show without sliding.
 * @param {HTMLTableElement[]} tables */
function moreAll(tables) {
  // Measured as it is unwrapped, so the answer is the same however often it is asked.
  tables.forEach(function (t) { t.classList.remove('kind-wrapped'); });
  var seen = tables.map(function (t) {
    return t.parentElement ? { t: t, sw: t.scrollWidth, cw: t.clientWidth, sl: t.scrollLeft, held: heldFits(t),
      first: t.rows[0] && t.rows[0].cells[0] ? t.rows[0].cells[0].offsetWidth : 0 } : null;
  });
  seen.forEach(function (m) {
    if (!m) return;
    var box = /** @type {HTMLElement} */ (m.t.parentElement);
    var over = m.sw > m.cw + 2;
    box.classList.toggle('kind-more-right', over && m.sl + m.cw < m.sw - 2);
    box.classList.toggle('kind-more-left', over && m.sl > 2);
    m.t.classList.toggle('kind-held', m.held);
    var wrap = over && !m.held && m.first > m.cw * 0.45;
    if (wrap) m.t.style.setProperty('--kind-first', Math.round(m.cw * 0.4) + 'px');
    m.t.classList.toggle('kind-wrapped', wrap);
  });
  // Wrapping changed how much there is to the side.
  seen.forEach(function (m) { if (m && m.t.classList.contains('kind-wrapped')) moreSides(m.t); });
}

/** @param {HTMLTableElement} table */
function moreSides(table) {
  var box = table.parentElement;
  if (!box) return;
  var over = table.scrollWidth > table.clientWidth + 2;
  box.classList.toggle('kind-more-right', over && table.scrollLeft + table.clientWidth < table.scrollWidth - 2);
  box.classList.toggle('kind-more-left', over && table.scrollLeft > 2);
}

/** Measured again whenever a table's own room changes: the window, a panel beside the chat, a fold opened.
 * @type {ResizeObserver | null} */
var MORE_ROOM = window.ResizeObserver ? new ResizeObserver(function (seen) {
  moreAll(seen.map(function (s) { return /** @type {HTMLTableElement} */ (s.target); }));
}) : null;

/** A table on the screen in the full-size window: the chat's shades, and its first column judged by the
 * window's own room. @param {HTMLTableElement} table */
function moreInWindow(table) {
  if (!kindOn('table_more')) return;
  kindWrap(table);
  moreAll([table]);
  table.addEventListener('scroll', function () { moreSides(table); }, { passive: true });
  if (MORE_ROOM) MORE_ROOM.observe(table);
}

function moreDraw() {
  var tables = kindTables();
  // Every box first, then every measure, then every mark: one layout for the lot, not one a table.
  tables.forEach(kindWrap);
  moreAll(tables);
  tables.forEach(function (table) {
    if (table.dataset.kindMore) return;
    table.dataset.kindMore = '1';
    if (MORE_ROOM) MORE_ROOM.observe(table);
    table.addEventListener('scroll', function () {
      moreSides(table);
      if (table.scrollLeft > 8 && table.dataset.kindMore !== 'told') {
        table.dataset.kindMore = 'told';
        kindUsed('table_more', 'scrolled', table.rows.length + ' rows, ' + (table.rows[0] ? table.rows[0].cells.length : 0) + ' columns');
      }
    }, { passive: true });
  });
}

/* table_copy */

var COPY_TABLE_ICON = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" '
  + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/>'
  + '<path d="M3 10h18M9 4v16"/></svg>';

/** @param {HTMLTableElement} table @returns {string[][]} */
function tableCells(table) {
  return Array.prototype.map.call(table.rows, function (/** @type {HTMLTableRowElement} */ row) {
    return Array.prototype.map.call(row.cells, function (/** @type {HTMLElement} */ c) {
      return String(c.innerText || c.textContent || '').replace(/\s+/g, ' ').trim();
    });
  });
}

/** @param {string} s */
function htmlSafe(s) { return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }

/** @param {HTMLTableElement} table @param {HTMLButtonElement} b */
function tableCopy(table, b) {
  var cells = tableCells(table);
  var tsv = cells.map(function (r) { return r.join('\t'); }).join('\n');
  var html = '<table>' + cells.map(function (r, i) {
    var tag = i === 0 && table.tHead ? 'th' : 'td';
    return '<tr>' + r.map(function (c) { return '<' + tag + '>' + htmlSafe(c) + '</' + tag + '>'; }).join('') + '</tr>';
  }).join('') + '</table>';
  var said = function (/** @type {boolean} */ ok) {
    var label = /** @type {HTMLElement | null} */ (b.querySelector('.kind-copy-say'));
    if (label) label.textContent = ok ? 'Copied: paste it into a spreadsheet' : 'Could not copy';
    window.setTimeout(function () { if (label) label.textContent = 'Copy table'; }, 2500);
    if (ok) kindUsed('table_copy', 'copied', cells.length + ' rows, ' + (cells[0] ? cells[0].length : 0) + ' columns');
  };
  var plain = function () {
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(tsv).then(function () { said(true); }, function () { said(false); });
    else said(false);
  };
  try {
    if (window.ClipboardItem && navigator.clipboard && navigator.clipboard.write) {
      navigator.clipboard.write([new ClipboardItem({
        'text/plain': new Blob([tsv], { type: 'text/plain' }),
        'text/html': new Blob([html], { type: 'text/html' })
      })]).then(function () { said(true); }, plain);
      return;
    }
  } catch (err) { /* the plain words instead */ }
  plain();
}

function copyDraw() {
  kindTables().forEach(function (table) {
    var box = kindWrap(table);
    if (box.querySelector(':scope > .kind-copy') || table.rows.length < 2) return;
    var b = /** @type {HTMLButtonElement} */ (el('button', 'kind-copy'));
    b.type = 'button';
    b.innerHTML = COPY_TABLE_ICON;
    b.appendChild(el('span', 'kind-copy-say', 'Copy table'));
    b.title = 'Copy this table, to paste into Google Sheets, Excel or Numbers as rows and columns';
    b.addEventListener('click', function () { tableCopy(table, b); });
    box.appendChild(b);
  });
}

/* asked_before */

/** A question's words, as they are compared. @param {string} s @returns {string[]} */
function askWords(s) {
  return String(s || '').toLowerCase().replace(/^>.*$/gm, ' ').replace(/[^\p{L}\p{N}\s]/gu, ' ').split(/\s+/).filter(Boolean);
}

/** How alike two questions are, from 0 to 1. @param {string[]} a @param {string[]} b */
function askAlike(a, b) {
  if (!a.length || !b.length) return 0;
  var A = new Set(a), B = new Set(b), both = 0;
  A.forEach(function (w) { if (B.has(w)) both += 1; });
  return both / (A.size + B.size - both);
}

/** The latest earlier question like this one that was answered, with its answer, or null.
 * @param {string} text @returns {{ask: Element, answer: Element, words: string} | null} */
function askedBefore(text) {
  var mine = askWords(text);
  if (mine.length < 3 || text.trim().length < 12) return null;
  var t = $('transcript');
  if (!t) return null;
  var asks = Array.prototype.slice.call(t.querySelectorAll('.turn.user:not(.steered):not(.waiting)')).reverse();
  for (var i = 0; i < asks.length; i++) {
    var ask = asks[i];
    var said = Array.prototype.map.call(ask.querySelectorAll('.turn-body'), function (/** @type {HTMLElement} */ b) {
      return String(b.innerText || b.textContent || '');
    }).join(' ');
    if (askAlike(mine, askWords(said)) < 0.8) continue;
    // Its answer: the first finished answer after it, before the next question.
    for (var n = ask.nextElementSibling; n; n = n.nextElementSibling) {
      if (n.classList.contains('turn') && n.classList.contains('user')) break;
      if (n.matches('.turn.assistant:not(.typing):not(.partial)')) {
        var words = said.replace(/\s+/g, ' ').trim();
        return { ask: ask, answer: n, words: words.length > 70 ? words.slice(0, 70).replace(/\s+\S*$/, '') + '…' : words };
      }
    }
  }
  return null;
}

var BEFORE = { timer: 0, got: /** @type {{ask: Element, answer: Element, words: string} | null} */ (null), off: '' };

function beforeDraw() {
  var row = $('askedBeforeRow');
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  if (!row || !box) return;
  var text = box.value;
  BEFORE.got = text.trim() && text.trim() !== BEFORE.off ? askedBefore(text) : null;
  row.hidden = !BEFORE.got;
  var said = $('askedBeforeWords');
  if (said && BEFORE.got) said.textContent = '"' + BEFORE.got.words + '"';
}

if (kindOn('asked_before')) {
  (function () {
    var form = $('composer');
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    var inBox = $('composerBox');
    if (!form || !box || !inBox) return;
    var row = el('div', 'page-about kind-before');
    row.id = 'askedBeforeRow';
    row.hidden = true;
    row.setAttribute('role', 'status');
    var p = el('p');
    p.appendChild(el('b', null, 'You asked this before: '));
    var words = el('span');
    words.id = 'askedBeforeWords';
    p.appendChild(words);
    var go = el('button', 'ctl small', 'See the answer');
    go.type = 'button';
    go.addEventListener('click', function () {
      var got = BEFORE.got;
      if (!got) return;
      BEFORE.off = (/** @type {HTMLTextAreaElement} */ (box)).value.trim();
      // The row goes once the chat has moved: the box shrinking first would read as the chat
      // growing, and the chat would be put back at its end.
      window.setTimeout(function () { row.hidden = true; }, 900);
      got.answer.scrollIntoView({ block: 'start', behavior: 'smooth' });
      got.answer.classList.remove('kept-flash');
      void (/** @type {HTMLElement} */ (got.answer)).offsetWidth;
      got.answer.classList.add('kept-flash');
      kindUsed('asked_before', 'seen', got.words.slice(0, 60));
    });
    var x = el('button', 'ask-quote-x', '×');
    x.type = 'button';
    x.setAttribute('aria-label', 'Ask it again anyway');
    x.title = 'Ask it again anyway';
    x.addEventListener('click', function () { BEFORE.off = (/** @type {HTMLTextAreaElement} */ (box)).value.trim(); row.hidden = true; box.focus(); });
    row.append(p, go, x);
    form.insertBefore(row, inBox);
    box.addEventListener('input', function () {
      window.clearTimeout(BEFORE.timer);
      BEFORE.timer = window.setTimeout(beforeDraw, 450);
    });
    form.addEventListener('submit', function () { window.clearTimeout(BEFORE.timer); row.hidden = true; BEFORE.got = null; BEFORE.off = ''; });
  }());
}

/* swipe_reply */

/** Reply to an answer: with Reply to this answer where it is on, else its first words quoted in the box. @param {Element} turn */
function swipeReply(turn) {
  var b = /** @type {HTMLElement | null} */ (turn.querySelector(':scope > .turn-acts .act-reply'));
  if (b) { b.click(); return; }
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  if (!box) return;
  var words = replyQuote(turn);
  if (!words) return;
  var had = box.value.replace(/\s+$/, '');
  box.value = (had ? had + '\n\n' : '') + '> ' + words + '\n\n';
  box.dispatchEvent(new Event('input', { bubbles: true }));
  box.focus();
  box.setSelectionRange(box.value.length, box.value.length);
}

if (kindOn('swipe_reply')) {
  (function () {
    var tr = $('transcript');
    if (!tr) return;
    var SWIPE_AT = 64;
    /** @type {{turn: HTMLElement | null, x: number, y: number, on: boolean, dx: number}} */
    var sw = { turn: null, x: 0, y: 0, on: false, dx: 0 };
    var back = function () {
      if (sw.turn) {
        var t = sw.turn;
        t.classList.remove('kind-swiping', 'kind-swipe-ready');
        t.style.transform = '';
        t.classList.add('kind-swipe-back');
        window.setTimeout(function () { t.classList.remove('kind-swipe-back'); }, 220);
      }
      sw = { turn: null, x: 0, y: 0, on: false, dx: 0 };
    };
    tr.addEventListener('touchstart', function (e) {
      back();
      if (e.touches.length !== 1) return;
      var t = e.target instanceof Element ? e.target : null;
      var turn = t ? t.closest('.turn.assistant:not(.typing):not(.partial)') : null;
      if (!turn || !t || t.closest('table, pre, code, a, button, input, textarea, select, .kind-table, [contenteditable="true"]')) return;
      sw.turn = /** @type {HTMLElement} */ (turn);
      sw.x = e.touches[0].clientX;
      sw.y = e.touches[0].clientY;
    }, { passive: true });
    tr.addEventListener('touchmove', function (e) {
      if (!sw.turn || e.touches.length !== 1) return;
      var dx = e.touches[0].clientX - sw.x, dy = e.touches[0].clientY - sw.y;
      if (!sw.on) {
        if (Math.abs(dy) > 12 && Math.abs(dy) > Math.abs(dx)) { back(); return; }
        if (dx < 14 || Math.abs(dy) > dx * 0.6) return;
        sw.on = true;
        sw.turn.classList.add('kind-swiping');
      }
      e.preventDefault();
      sw.dx = Math.max(0, Math.min(dx, 110));
      sw.turn.style.transform = 'translateX(' + Math.round(sw.dx * 0.7) + 'px)';
      sw.turn.classList.toggle('kind-swipe-ready', sw.dx >= SWIPE_AT);
    }, { passive: false });
    var done = function () {
      var turn = sw.turn, far = sw.on && sw.dx >= SWIPE_AT;
      back();
      if (turn && far) {
        swipeReply(turn);
        kindUsed('swipe_reply', 'swiped', answerLength(turn) + ' letters');
      }
    };
    tr.addEventListener('touchend', done);
    tr.addEventListener('touchcancel', back);
  }());
}

if (kindOn('table_more') || kindOn('table_copy')) {
  (function () {
    var tr = $('transcript');
    if (!tr) return;
    var timer = 0;
    var draw = function () {
      if (kindOn('table_more')) moreDraw();
      if (kindOn('table_copy')) copyDraw();
    };
    new MutationObserver(function (changes) {
      // Its own boxes and buttons are not a change of the chat.
      var ours = changes.every(function (c) {
        var all = Array.prototype.slice.call(c.addedNodes).concat(Array.prototype.slice.call(c.removedNodes));
        return all.length > 0 && all.every(function (/** @type {Node} */ n) {
          return n instanceof Element && (n.classList.contains('kind-table') || n.classList.contains('kind-copy') || n.tagName === 'TABLE');
        });
      });
      if (ours) return;
      window.clearTimeout(timer);
      timer = window.setTimeout(draw, 700);
    }).observe(tr, { childList: true, subtree: true });
    if (!MORE_ROOM) window.addEventListener('resize', function () {
      if (kindOn('table_more')) moreAll(kindTables());
    });
    window.setTimeout(draw, 700);
  }());
}


/* ---------- night 64: rouh/first_warm.py ---------- */

/** @type {{on: string[]}} */
var WARM = (function () {
  try {
    var node = document.getElementById('rouhFirstWarm');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function warmOn(name) { return WARM.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function warmUsed(name, event, detail) {
  fetch('/api/first-warm', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** Words put in the chat's box where the caret is, kept in the box's own undo where the browser has it.
 * @param {HTMLTextAreaElement} box @param {number} from @param {number} to @param {string} words */
function warmPut(box, from, to, words) {
  // The browser's editing works on the part that has the focus: a button pressed has it otherwise.
  if (document.activeElement !== box) box.focus();
  box.setSelectionRange(from, to);
  var done = false;
  // An empty insert deletes nothing in every browser: taking words out is a delete.
  try { done = words ? document.execCommand('insertText', false, words) : (from === to || document.execCommand('delete')); } catch (err) { done = false; }
  if (!done) {
    box.setRangeText(words, from, to, 'end');
    box.dispatchEvent(new Event('input', { bubbles: true }));
  }
}

/* list_continue */

var LIST = { told: false };

if (warmOn('list_continue')) {
  (function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    var form = $('composer');
    if (!box) return;
    var t = box;
    t.addEventListener('input', function (e) {
      var kind = /** @type {InputEvent} */ (e).inputType;
      if (kind !== 'insertLineBreak' && kind !== 'insertParagraph') return;
      var at = t.selectionStart;
      if (at !== t.selectionEnd || at < 1 || t.value.charAt(at - 1) !== '\n') return;
      var start = t.value.lastIndexOf('\n', at - 2) + 1;
      var line = t.value.slice(start, at - 1);
      var m = /^(\s*)(?:([-*•])|(\d{1,3})([.)]))(\s+)(.*)$/.exec(line);
      if (!m) return;
      if (!m[6].trim()) {
        // A new line on an empty item ends the list: the item's mark and that new line go, as in a notes app.
        warmPut(t, start, at, '');
        return;
      }
      var mark = m[1] + (m[2] ? m[2] : (Number(m[3]) + 1) + m[4]) + m[5];
      warmPut(t, at, at, mark);
      if (!LIST.told) {
        LIST.told = true;
        warmUsed('list_continue', 'continued', m[2] ? 'a bulleted list' : 'a numbered list, item ' + (Number(m[3]) + 1));
      }
    });
    if (form) form.addEventListener('submit', function () { LIST.told = false; });
  }());
}

/* long_paste */

/** How long a paste is before it is offered as a file: about 500 words. */
var LONG_PASTE = 3000;

var PASTED = { words: '', from: 0 };

/** A file's name for pasted words: their first words and the time. @param {string} words */
function pasteName(words) {
  var first = words.trim().split(/\s+/).slice(0, 5).join(' ').toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'pasted-text';
  var d = new Date();
  var two = function (/** @type {number} */ n) { return (n < 10 ? '0' : '') + n; };
  return first + '-' + d.getFullYear() + '-' + two(d.getMonth() + 1) + '-' + two(d.getDate()) + '-' + two(d.getHours()) + two(d.getMinutes()) + '.txt';
}

if (warmOn('long_paste')) {
  (function () {
    var form = $('composer');
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    var inBox = $('composerBox');
    if (!form || !box || !inBox) return;
    var t = box;
    var row = el('div', 'page-about kind-before warm-paste');
    row.id = 'longPasteRow';
    row.hidden = true;
    row.setAttribute('role', 'status');
    var p = el('p');
    var said = el('span');
    said.id = 'longPasteSay';
    p.appendChild(said);
    var go = el('button', 'ctl small', 'Make it a file');
    go.type = 'button';
    go.id = 'longPasteBtn';
    var x = el('button', 'ask-quote-x', '×');
    x.type = 'button';
    x.setAttribute('aria-label', 'Keep it in the message');
    x.title = 'Keep it in the message';
    row.append(p, go, x);
    form.insertBefore(row, inBox);
    var hide = function () { row.hidden = true; PASTED.words = ''; };
    x.addEventListener('click', function () { hide(); t.focus(); });
    go.addEventListener('click', function () {
      var words = PASTED.words;
      if (!words) return;
      var at = t.value.indexOf(words, Math.max(0, PASTED.from - 2));
      if (at < 0) at = t.value.indexOf(words);
      if (at < 0) { hide(); return; }
      // The words out of the box, the box's space around them tidied.
      var before = t.value.slice(0, at).replace(/[ \t]+$/, ''), after = t.value.slice(at + words.length).replace(/^[ \t]+/, '');
      warmPut(t, 0, t.value.length, (before + (before && after && !/\n$/.test(before) ? '\n' : '') + after).replace(/^\s+$/, ''));
      var file = new File([words], pasteName(words), { type: 'text/plain' });
      // Attached as a pasted file is: the chat's own paste of a file takes it (app/attachments.js).
      try {
        var dt = new DataTransfer();
        dt.items.add(file);
        t.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
      } catch (err) { /* a browser that cannot hand a file over this way keeps the words in the box */ }
      warmUsed('long_paste', 'filed', words.split(/\s+/).length + ' words');
      hide();
      t.focus();
    });
    t.addEventListener('paste', function (e) {
      var words = e.clipboardData ? e.clipboardData.getData('text/plain') : '';
      if (!words || words.length < LONG_PASTE) return;
      PASTED.words = words;
      PASTED.from = t.selectionStart;
      var count = words.trim().split(/\s+/).length;
      var lines = words.split('\n').length;
      said.textContent = '';
      said.appendChild(el('b', null, 'That is long: '));
      said.appendChild(document.createTextNode('about ' + count.toLocaleString() + ' words' + (lines > 3 ? ' on ' + lines.toLocaleString() + ' lines' : '')
        + '. As a file it is read just the same, and the chat stays easy to read.'));
      row.hidden = false;
    });
    t.addEventListener('input', function () { if (!row.hidden && t.value.indexOf(PASTED.words) < 0) hide(); });
    form.addEventListener('submit', hide);
  }());
}

/* chat_find */

/** @type {{ranges: Range[], at: number, q: string, told: string}} */
var FIND = { ranges: [], at: -1, q: '', told: '' };

/** @returns {any} */
function findHighlights() {
  var c = /** @type {any} */ (window.CSS);
  return c && c.highlights && typeof (/** @type {any} */ (window)).Highlight === 'function' ? c.highlights : null;
}

function findPaint() {
  var hl = findHighlights();
  if (!hl) return;
  var H = /** @type {any} */ (window).Highlight;
  hl.set('warm-find', new H(...FIND.ranges));
  hl.set('warm-find-now', FIND.at >= 0 && FIND.ranges[FIND.at] ? new H(FIND.ranges[FIND.at]) : new H());
}

/** Counted from the newest, as the chat is read back: 1 is the latest place the words were said. */
function findCount() {
  var c = $('chatFindCount');
  var where = $('chatFindWhere');
  if (!c) return;
  var n = FIND.ranges.length;
  // Found only in side chats' names: say what was found, never that nothing was.
  var forks = $('chatFindForkList');
  var named = forks && forks.parentElement && !(/** @type {HTMLElement} */ (forks.parentElement)).hidden ? forks.children.length : 0;
  c.textContent = !FIND.q ? '' : !n ? (named ? 'In ' + named + (named > 1 ? ' side chats\' names' : ' side chat\'s name') : 'None in this chat')
    : (n - FIND.at) + ' of ' + n + (n > 1 ? ', newest first' : '');
  if (!where) return;
  var r = FIND.at >= 0 ? FIND.ranges[FIND.at] : null;
  where.hidden = !r;
  if (!r) return;
  // Which message it is in, and the words around it, so a match can be passed over without going to it.
  var up = r.startContainer.parentElement;
  var turn = up ? up.closest('.turn') : null;
  var v = String(r.startContainer.nodeValue || '');
  var from = Math.max(0, r.startOffset - 30), to = Math.min(v.length, r.endOffset + 40);
  var around = (from ? '…' : '') + v.slice(from, to).replace(/\s+/g, ' ').trim() + (to < v.length ? '…' : '');
  where.textContent = (turn && turn.classList.contains('user') ? 'In your message: ' : 'In Rouh\'s answer: ') + '"' + around + '"';
}

/** Every place the words are in the chat's messages, in order. @param {string} q @returns {Range[]} */
function findAll(q) {
  /** @type {Range[]} */
  var got = [];
  var tr = $('transcript');
  if (!tr || !q) return got;
  var low = q.toLowerCase();
  tr.querySelectorAll('.turn > .turn-body').forEach(function (body) {
    var walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    for (var n = walk.nextNode(); n && got.length < 500; n = walk.nextNode()) {
      var v = String(n.nodeValue || '').toLowerCase();
      for (var i = v.indexOf(low); i >= 0 && got.length < 500; i = v.indexOf(low, i + low.length)) {
        var r = document.createRange();
        r.setStart(n, i);
        r.setEnd(n, i + low.length);
        got.push(r);
      }
    }
  });
  return got;
}

/** The side chats around this one whose names hold the words, under the count: each opens its chat.
 * Petar, 9 December 2026: "This search should also search in the titles of the forks". */
function findForksDraw() {
  var box = $('chatFindForks');
  var ul = $('chatFindForkList');
  if (!box || !ul) return;
  ul.textContent = '';
  var found = FIND.q ? forksNamed(FIND.q) : [];
  box.hidden = !found.length;
  var low = FIND.q.toLowerCase();
  found.slice(0, 20).forEach(function (f) {
    var li = el('li');
    var go = el('button', 'warm-find-fork');
    go.type = 'button';
    go.innerHTML = FORK_ICON;
    var name = el('span', 'warm-find-fork-name');
    // The words found, marked in the name, as they are in the messages.
    var at = f.name.toLowerCase().indexOf(low);
    name.append(document.createTextNode(f.name.slice(0, at)), el('mark', null, f.name.slice(at, at + low.length)),
      document.createTextNode(f.name.slice(at + low.length)));
    go.appendChild(name);
    go.appendChild(el('span', 'warm-find-fork-kind',
      f.kind === 'main' ? 'Main chat' : f.kind === 'task' ? 'Task' : f.kind === 'detached' ? 'Own chat' : 'Side chat'));
    go.setAttribute('aria-label', 'Open ' + (f.kind === 'main' ? 'the main chat' : f.kind === 'task' ? 'the task' : 'the side chat') + ': ' + f.name);
    go.addEventListener('click', function () {
      warmUsed('chat_find', 'found', 'side chat opened for ' + FIND.q.length + ' letters');
      findClose();
      f.open();
    });
    li.appendChild(go);
    ul.appendChild(li);
  });
}

var FORK_ICON = '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" '
  + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 3v18"/><path d="M7 9c0 5 4 8 11 8"/>'
  + '<path d="m15 20 3-3-3-3"/></svg>';

/** Go to one of what was found. @param {number} i */
function findGo(i) {
  findEnds();
  if (!FIND.ranges.length) { FIND.at = -1; findPaint(); findCount(); return; }
  // One at a time, never round from the newest to the oldest: an end is an end.
  FIND.at = Math.max(0, Math.min(FIND.ranges.length - 1, i));
  findEnds();
  findPaint();
  findCount();
  var r = FIND.ranges[FIND.at];
  var up = r.startContainer.parentElement;
  if (up) up.scrollIntoView({ block: 'center', behavior: 'smooth' });
  if (FIND.told !== FIND.q) {
    FIND.told = FIND.q;
    warmUsed('chat_find', 'found', FIND.ranges.length + ' found for ' + FIND.q.length + ' letters');
  }
}

/** Older and Newer pressable only while there is one that way. */
function findEnds() {
  var older = /** @type {HTMLButtonElement | null} */ ($('chatFindOlder'));
  var newer = /** @type {HTMLButtonElement | null} */ ($('chatFindNewer'));
  if (older) older.disabled = FIND.at <= 0;
  if (newer) newer.disabled = FIND.at < 0 || FIND.at >= FIND.ranges.length - 1;
}

/** Which of the Find sheet's two tabs is open: Search, or List messages (on a phone, where the tabs show).
 * @param {string} which */
/** Which of Find's tabs shows: Search, List messages, or Days (Petar, 10 December 2026: "days should go in
 * search"). @param {string} which */
function findTab(which) {
  var panel = $('chatFind');
  if (!panel) return;
  var dt = $('chatFindTabDays');
  if (which === 'days' && (!dt || dt.hidden)) which = 'find';
  var ft = $('chatFindTabFiles');
  if (which === 'files' && (!ft || ft.hidden)) which = 'find';
  var kt = $('chatFindTabLinks');
  if (which === 'links' && (!kt || kt.hidden)) which = 'find';
  var list = which === 'list', days = which === 'days', files = which === 'files', links = which === 'links';
  panel.setAttribute('data-tab', list || days || files || links ? which : 'find');
  [['chatFindTabFind', 'find'], ['chatFindTabList', 'list'], ['chatFindTabDays', 'days'], ['chatFindTabFiles', 'files'], ['chatFindTabLinks', 'links']].forEach(function (pair) {
    var t = $(pair[0]);
    if (!t) return;
    var on = (pair[1] === which) || (pair[1] === 'find' && !list && !days && !files && !links);
    t.setAttribute('aria-selected', String(on));
    t.tabIndex = on ? 0 : -1;
  });
  var pl = $('chatFindListPane');
  if (pl) pl.hidden = !list;
  var pd = $('chatFindDaysPane');
  if (pd) pd.hidden = !days;
  var pf = $('chatFilesList');
  if (pf && ft) pf.hidden = !files;
  if (list) findListDraw();
  if (days) daysDraw();
  if (files) filesDraw();
  var pk = $('chatLinksList');
  if (pk) pk.hidden = !links;
  if (links) handyLinksDraw();
  if (list || days || files || links) {
    var q = /** @type {HTMLInputElement | null} */ ($('chatFindQ'));
    if (q && document.activeElement === q) q.blur();
  }
}

/** The person's own messages in this chat, newest first: Your questions, as a tab of Find on a phone. */
function findListDraw() {
  var ul = $('chatFindList');
  if (!ul) return;
  ul.textContent = '';
  var mine = myQuestions().reverse();
  if (!mine.length) {
    var li0 = el('li', 'warm-find-none', 'You have not written in this chat yet.');
    ul.appendChild(li0);
    return;
  }
  mine.slice(0, 200).forEach(function (q) {
    var li = el('li');
    var go = el('button', 'warm-find-msg', q.words);
    go.type = 'button';
    go.addEventListener('click', function () {
      findClose();
      findLand(/** @type {HTMLElement} */ (q.turn), 'kept-flash');
      calmUsed('my_questions', 'jumped', q.words.slice(0, 60));
    });
    li.appendChild(go);
    ul.appendChild(li);
  });
}

/** Goes to a message picked in Find, once Find has closed, and marks it so it can be seen where it landed.
 * Until 10 December 2026 the chat, still following its end, pulled itself straight back down, so neither Days
 * nor List messages moved it at all.
 * @param {HTMLElement} turn @param {string} mark */
function findLand(turn, mark) {
  window.requestAnimationFrame(function () {
    // Going up to it is the reader moving: the chat stops following its end, or it is pulled straight back.
    shared.stick = false;
    turn.scrollIntoView({ block: 'start' });
    turn.classList.remove(mark);
    void turn.offsetWidth;
    turn.classList.add(mark);
  });
}

function findClose() {
  var panel = $('chatFind');
  if (panel) panel.hidden = true;
  findTab('find');
  FIND = { ranges: [], at: -1, q: '', told: '' };
  var forks = $('chatFindForks');
  if (forks) forks.hidden = true;
  var hl = findHighlights();
  if (hl) { hl.delete('warm-find'); hl.delete('warm-find-now'); }
  var b = $('chatFindBtn');
  if (b) b.setAttribute('aria-expanded', 'false');
  // Back to the three dots it was opened from.
  var dots = $('chatMenuBtn');
  if (dots && panel && document.activeElement && panel.contains(document.activeElement)) dots.focus();
}

var FIND_ICON = '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" '
  + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>';

if (warmOn('chat_find')) {
  (function () {
    var tr = $('transcript');
    if (!tr || !tr.parentNode) return;
    var bar = el('div', 'calm-myq warm-find-bar');
    bar.id = 'chatFindBar';
    bar.hidden = true;
    var b = el('button', 'ctl small warm-find-btn');
    b.type = 'button';
    b.id = 'chatFindBtn';
    b.innerHTML = FIND_ICON;
    b.appendChild(el('span', null, 'Find in this chat'));
    // Named for a phone too, where only its picture shows.
    b.setAttribute('aria-label', 'Find in this chat');
    b.title = 'Find words in this chat';
    b.setAttribute('aria-expanded', 'false');
    b.setAttribute('aria-controls', 'chatFind');
    bar.appendChild(b);
    var panel = el('div', 'warm-find');
    panel.id = 'chatFind';
    panel.setAttribute('role', 'search');
    panel.hidden = true;
    var q = /** @type {HTMLInputElement} */ (el('input', 'warm-find-q'));
    // A plain box: a search box draws a clear cross of its own beside Close.
    q.type = 'text';
    q.enterKeyHint = 'search';
    q.id = 'chatFindQ';
    q.placeholder = 'Words, or a side chat\'s name';
    q.setAttribute('aria-label', 'Find in this chat');
    q.autocomplete = 'off';
    // The phone's sheet: one line of tabs, Search and List messages, with Done at its end (Petar, 6 December
    // 2026). On a desk the tabs, the clear cross and the list are not drawn, and Find is as it was.
    var tabs = el('div', 'warm-find-tabs');
    tabs.setAttribute('role', 'tablist');
    tabs.setAttribute('aria-label', 'Find in this chat');
    var tf = el('button', 'warm-find-tab', 'Search');
    tf.type = 'button';
    tf.id = 'chatFindTabFind';
    tf.setAttribute('role', 'tab');
    tf.setAttribute('aria-selected', 'true');
    var tl = el('button', 'warm-find-tab', 'List messages');
    tl.type = 'button';
    tl.id = 'chatFindTabList';
    tl.setAttribute('role', 'tab');
    tl.setAttribute('aria-selected', 'false');
    tl.setAttribute('aria-controls', 'chatFindListPane');
    tl.tabIndex = -1;
    var done = el('button', 'warm-find-done', 'Done');
    done.type = 'button';
    done.title = 'Close Find (Escape)';
    // Days, the days this chat was written on, to go to one: shown when it was written on two or more.
    var td = el('button', 'warm-find-tab', 'Days');
    td.type = 'button';
    td.id = 'chatFindTabDays';
    td.setAttribute('role', 'tab');
    td.setAttribute('aria-selected', 'false');
    td.setAttribute('aria-controls', 'chatFindDaysPane');
    td.tabIndex = -1;
    td.hidden = true;
    tabs.append(tf, tl, td, done);
    var box = el('div', 'warm-find-box');
    var clear = el('button', 'warm-find-clear');
    clear.type = 'button';
    clear.id = 'chatFindClear';
    clear.hidden = true;
    clear.setAttribute('aria-label', 'Clear the words');
    clear.innerHTML = '<span><svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.4" '
      + 'stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></span>';
    box.append(q, clear);
    var listPane = el('div', 'warm-find-listpane');
    listPane.id = 'chatFindListPane';
    listPane.setAttribute('role', 'tabpanel');
    listPane.setAttribute('aria-labelledby', 'chatFindTabList');
    listPane.hidden = true;
    var listUl = el('ul', 'warm-find-list');
    listUl.id = 'chatFindList';
    listUl.setAttribute('aria-label', 'Your messages in this chat, newest first');
    listPane.append(el('p', 'warm-find-list-say', 'Every message you wrote in this chat, newest first. Press one to go to it.'), listUl);
    var count = el('span', 'warm-find-count');
    count.id = 'chatFindCount';
    count.setAttribute('aria-live', 'polite');
    var up = el('button', 'ctl small warm-find-step', '↑ Older');
    up.type = 'button';
    up.id = 'chatFindOlder';
    up.disabled = true;
    up.title = 'The one before it, further up the chat (Enter)';
    var down = el('button', 'ctl small warm-find-step', '↓ Newer');
    down.type = 'button';
    down.id = 'chatFindNewer';
    down.disabled = true;
    down.title = 'The one after it, further down the chat (Shift and Enter)';
    var whereLine = el('p', 'warm-find-where');
    whereLine.id = 'chatFindWhere';
    whereLine.hidden = true;
    var x = el('button', 'ask-quote-x', '×');
    x.type = 'button';
    x.setAttribute('aria-label', 'Close Find');
    x.title = 'Close Find (Escape)';
    var forksBox = el('div', 'warm-find-forks');
    forksBox.id = 'chatFindForks';
    forksBox.hidden = true;
    var forksUl = el('ul', 'warm-find-forklist');
    forksUl.id = 'chatFindForkList';
    forksUl.setAttribute('aria-label', 'Side chats named with these words');
    forksBox.append(el('p', 'warm-find-forks-say', 'Side chats with it in their name'), forksUl);
    var daysPane = el('div', 'warm-find-listpane');
    daysPane.id = 'chatFindDaysPane';
    daysPane.setAttribute('role', 'tabpanel');
    daysPane.setAttribute('aria-labelledby', 'chatFindTabDays');
    daysPane.hidden = true;
    var daysUl = el('ul', 'warm-find-list');
    daysUl.id = 'chatDaysList';
    daysUl.setAttribute('aria-label', 'Days in this chat, newest first');
    daysPane.append(el('p', 'warm-find-list-say'), daysUl);
    panel.append(tabs, box, count, up, down, x, whereLine, forksBox, listPane, daysPane);
    // Find is opened from the chat's three dots since 13 December 2026 (the owner moved it out of the
    // head, where Add to Active stands now), so its old row is never put on the page.
    tr.parentNode.insertBefore(panel, tr);
    var menuItem = $('chatFindMenuBtn');
    if (menuItem) {
      menuItem.hidden = false;
      menuItem.addEventListener('click', function () {
        if (panel.hidden) b.click();
        // After the menu has closed and handed focus back to its dots.
        window.setTimeout(function () { q.focus(); q.select(); }, 60);
      });
    }
    // The chat Find was opened in: it searches that chat, so it closes when another chat is opened.
    var openedIn = '';
    b.addEventListener('click', function () {
      if (!panel.hidden) { findClose(); return; }
      openedIn = CHATS.active || '';
      findDaysTab();
      panel.hidden = false;
      b.setAttribute('aria-expanded', 'true');
      q.focus();
      q.select();
    });
    var timer = 0;
    q.addEventListener('input', function () {
      clear.hidden = !q.value;
      window.clearTimeout(timer);
      timer = window.setTimeout(function () {
        FIND.q = q.value.trim().length >= 2 ? q.value.trim() : '';
        FIND.ranges = findAll(FIND.q);
        findForksDraw();
        // From the newest: what was said last is the likeliest to be looked for.
        findGo(FIND.ranges.length - 1);
        if (!FIND.q) findCount();
      }, 250);
    });
    q.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); findGo(FIND.at + (e.shiftKey ? 1 : -1)); }
      else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); findClose(); }
    });
    up.addEventListener('click', function () { findGo(FIND.at - 1); });
    down.addEventListener('click', function () { findGo(FIND.at + 1); });
    x.addEventListener('click', findClose);
    done.addEventListener('click', findClose);
    clear.addEventListener('click', function () {
      q.value = '';
      q.dispatchEvent(new Event('input'));
      q.focus();
    });
    tf.addEventListener('click', function () { findTab('find'); q.focus(); });
    tl.addEventListener('click', function () { findTab('list'); });
    td.addEventListener('click', function () { findTab('days'); });
    tabs.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      var t = e.target instanceof Element ? e.target : null;
      if (!t || !t.classList.contains('warm-find-tab')) return;
      e.preventDefault();
      var tfiles = $('chatFindTabFiles');
      var all = [tf, tl, td, tfiles].filter(function (x) { return x && !x.hidden; });
      var next = /** @type {HTMLElement} */ (all[(all.indexOf(/** @type {any} */ (t)) + (e.key === 'ArrowRight' ? 1 : all.length - 1)) % all.length]);
      findTab(next === tl ? 'list' : next === td ? 'days' : next === tfiles ? 'files' : 'find');
      next.focus();
    });
    panel.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !panel.hidden && e.target !== q) { e.preventDefault(); e.stopPropagation(); findClose(); }
    });
    var draw = function () {
      if (!panel.hidden) findDaysTab();
    };
    // On an iPad and a desk Your questions' row stands at the right end of the Included content row,
    // wherever the title row above it ends.
    var place = function () {
      var rs = $('readingStrip');
      if (!rs) return;
      var top = rs.offsetTop + 'px';
      [$('myQuestions')].forEach(function (row) { if (row) row.style.setProperty('--strip-top', top); });
    };
    var rsEl = $('readingStrip');
    var crumbEl = document.querySelector('.panel-transcript > .crumb');
    if (typeof ResizeObserver === 'function') {
      var ro = new ResizeObserver(place);
      if (rsEl) ro.observe(rsEl);
      if (crumbEl) ro.observe(crumbEl);
    }
    var dt = 0;
    new MutationObserver(function () {
      if (!panel.hidden && openedIn && CHATS.active && CHATS.active !== openedIn) { openedIn = ''; findClose(); }
      window.clearTimeout(dt); dt = window.setTimeout(function () { draw(); place(); }, 800);
    }).observe(tr, { childList: true });
    window.setTimeout(place, 900);
    window.setTimeout(draw, 900);
  }());
}

export { newHereOn, newHereUsed, doorOn, plainKeyBox, plainKeyRefused };

/* ---------- night 65: rouh/first_easy.py ---------- */

/** @type {{on: string[]}} */
var EASY = (function () {
  try {
    var node = document.getElementById('rouhFirstEasy');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function easyOn(name) { return EASY.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function easyUsed(name, event, detail) {
  fetch('/api/first-easy', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* tip_wait */

/** A notice waits until the person has stopped pressing for this long, and never longer than the most. */
var WAIT_STILL = 2000;
var WAIT_MOST = 12000;
/** Only a press this recent makes a notice wait. */
var WAIT_RECENT = 1500;

/** @type {{last: number, told: number, queue: {words: string, how: any, since: number, gone: boolean, real: {id: number, remove: () => void} | null}[], timer: number, ours: WeakSet<object>}} */
var WAIT = { last: 0, told: 0, queue: [], timer: 0, ours: new WeakSet() };

function waitTick() {
  var now = Date.now();
  WAIT.queue = WAIT.queue.filter(function (q) {
    if (q.gone) return false;
    if (now - WAIT.last < WAIT_STILL && now - q.since < WAIT_MOST) return true;
    var how = Object.assign({}, q.how);
    WAIT.ours.add(how);
    q.real = notify(q.words, how);
    // Said once in a while, not for every notice that waited.
    if (now - WAIT.told > 10 * 60 * 1000) {
      WAIT.told = now;
      easyUsed('tip_wait', 'waited', Math.round((now - q.since) / 100) / 10 + ' s: ' + String(q.words).slice(0, 60));
    }
    return false;
  });
  if (!WAIT.queue.length) { window.clearInterval(WAIT.timer); WAIT.timer = 0; }
}

if (easyOn('tip_wait')) {
  ['pointerdown', 'touchstart', 'wheel', 'keydown'].forEach(function (kind) {
    window.addEventListener(kind, function () { WAIT.last = Date.now(); }, { capture: true, passive: true });
  });
  document.addEventListener('scroll', function () { WAIT.last = Date.now(); }, { capture: true, passive: true });
  // Set once the notices are there: this module can be read before them.
  window.setTimeout(function () {
    ON_HOLD.hold = function (words, how) {
      if (WAIT.ours.has(how) || Date.now() - WAIT.last > WAIT_RECENT) return null;
      /** @type {{words: string, how: any, since: number, gone: boolean, real: {id: number, remove: () => void} | null}} */
      var q = { words: words, how: how, since: Date.now(), gone: false, real: null };
      WAIT.queue.push(q);
      if (!WAIT.timer) WAIT.timer = window.setInterval(waitTick, 250);
      return { id: 0, remove: function () { q.gone = true; if (q.real) q.real.remove(); } };
    };
  }, 0);
}

/* drop_anywhere */

var DROP = { at: 0, timer: 0 };

/** Files handed to the chat's box as a paste of files is, which app/attachments.js takes. @param {File[]} files */
function dropInto(files) {
  var box = $('input');
  if (!box || !files.length) return false;
  try {
    var dt = new DataTransfer();
    files.forEach(function (f) { dt.items.add(f); });
    box.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
    return true;
  } catch (err) { return false; }
}

/** @param {DragEvent} e */
function dropHasFiles(e) {
  var dt = e.dataTransfer;
  if (!dt) return false;
  var types = Array.prototype.slice.call(dt.types || []);
  return types.indexOf('Files') >= 0;
}

if (easyOn('drop_anywhere')) {
  (function () {
    var cover = el('div', 'easy-drop');
    cover.id = 'easyDrop';
    cover.hidden = true;
    cover.setAttribute('aria-hidden', 'true');
    var say = el('div', 'easy-drop-say');
    say.appendChild(el('b', null, 'Drop it to give it to Rouh'));
    say.appendChild(el('span', null, 'It goes with your next message in the chat.'));
    cover.appendChild(say);
    document.body.appendChild(cover);
    var hide = function () { cover.hidden = true; DROP.at = 0; window.clearInterval(DROP.timer); DROP.timer = 0; };
    // The chat's own column takes a drop itself (app/attachments.js) and says so there: only the rest is ours.
    window.addEventListener('dragover', function (e) {
      if (!dropHasFiles(e)) return;
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
      DROP.at = Date.now();
      cover.hidden = false;
      if (!DROP.timer) DROP.timer = window.setInterval(function () { if (Date.now() - DROP.at > 300) hide(); }, 150);
    });
    window.addEventListener('drop', function (e) {
      if (!dropHasFiles(e)) return;
      e.preventDefault();
      hide();
      var files = Array.prototype.slice.call((e.dataTransfer && e.dataTransfer.files) || []);
      if (!files.length) return;
      // The chat is opened first where it is not on the screen, so the files are seen going with the message.
      if (!chatOnScreen()) { if (narrow()) setPane('chat'); else chatIsWanted(); }
      window.setTimeout(function () {
        if (dropInto(files)) easyUsed('drop_anywhere', 'dropped', files.length + (files.length === 1 ? ' file' : ' files') + ' on ' + location.pathname);
      }, 120);
    });
    window.addEventListener('dragend', hide);
  }());
}

/* edge_swipe */

/** How near the left edge a swipe starts, and how far it goes before the list opens. */
var EDGE_FROM = 24;
var EDGE_GO = 56;

/** @type {{x: number, y: number, way: string, done: boolean}} */
var EDGE = { x: 0, y: 0, way: '', done: false };

function edgeListOpen() { return !!SB.open; }

if (easyOn('edge_swipe')) {
  window.addEventListener('touchstart', function (e) {
    EDGE.way = '';
    EDGE.done = false;
    if (e.touches.length !== 1 || !narrow() || document.querySelector('dialog[open]')) return;
    var t = e.touches[0];
    var open = edgeListOpen();
    if (!open && t.clientX <= EDGE_FROM) EDGE.way = 'open';
    else if (open) {
      var at = e.target instanceof Element ? e.target : null;
      // Drawn back to the left on the list, or on the shade beside it, closes it; never on a row that scrolls sideways.
      if (at && at.closest('#tasksPanel, #sbScrim') && !at.closest('input, textarea, [contenteditable="true"]')) EDGE.way = 'close';
    }
    EDGE.x = t.clientX;
    EDGE.y = t.clientY;
  }, { capture: true, passive: true });
  window.addEventListener('touchmove', function (e) {
    if (!EDGE.way || EDGE.done || e.touches.length !== 1) return;
    var t = e.touches[0];
    var dx = t.clientX - EDGE.x, dy = Math.abs(t.clientY - EDGE.y);
    if (dy > 40 && dy > Math.abs(dx)) { EDGE.way = ''; return; }
    if (EDGE.way === 'open' && dx > EDGE_GO && dy < dx * 0.6) {
      EDGE.done = true;
      sbSet(true);
      easyUsed('edge_swipe', 'opened', location.pathname);
    } else if (EDGE.way === 'close' && dx < -EDGE_GO && dy < -dx * 0.6) {
      EDGE.done = true;
      sbSet(false);
    }
  }, { capture: true, passive: true });
}

/* ---------- night 66: rouh/first_fond.py ---------- */

/** @type {{on: string[]}} */
var FOND = (function () {
  try {
    var node = document.getElementById('rouhFirstFond');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function fondOn(name) { return FOND.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function fondUsed(name, event, detail) {
  fetch('/api/first-fond', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* plain_errors */

/* Since 19 December 2026 the page says every error plainly itself, on every Rouh (`plainError` in
   app/notices.js, item 15 of task 197-09); this gene only hears each one it says, once in a while. */

var PLAINLY = { told: 0 };

if (fondOn('plain_errors')) {
  ON_WORDS.plain = function (title, body) {
    var p = plainError(title, body);
    if (!p) return null;
    var now = Date.now();
    // Said once in a while, not for every error.
    if (now - PLAINLY.told > 10 * 60 * 1000) {
      PLAINLY.told = now;
      fondUsed('plain_errors', 'said', p.title + ' from: ' + (title + ' ' + body).slice(0, 80));
    }
    return p;
  };
}

/* error_again */

/** The newest message of the person's in the chat on screen, or null. */
function lastMine() {
  var tr = $('transcript');
  if (!tr) return null;
  var mine = tr.querySelectorAll('.turn.user:not(.steered):not(.room-guest)');
  return mine.length ? /** @type {HTMLElement} */ (mine[mine.length - 1]) : null;
}

/** Ask the person's last message again, through its own Ask this again; else its words back in the box. */
function againAsk() {
  var turn = lastMine();
  if (!turn) return;
  var tries = 0;
  var go = function () {
    // The failed answer is ended a moment after its notice is said.
    if (S.busy && tries++ < 20) { window.setTimeout(go, 150); return; }
    var retry = /** @type {HTMLElement | null} */ (turn.querySelector(':scope > .turn-acts .act-retry'));
    if (retry && turn.isConnected) {
      retry.click();
      fondUsed('error_again', 'again', 'asked again');
      return;
    }
    // Not stored, so not to be asked again: its words go back into the box, ready to send.
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    var words = String((turn.querySelector('.turn-body') || turn).textContent || '').trim();
    if (!box || !words) return;
    box.value = words;
    box.dispatchEvent(new Event('input', { bubbles: true }));
    box.focus();
    box.setSelectionRange(box.value.length, box.value.length);
    fondUsed('error_again', 'again', 'put back in the box');
    notify('Your message is back in the box.', { tone: 'info', body: 'Press Send to ask it again.' });
  };
  go();
}

if (fondOn('error_again')) {
  // After every other module has set its offer (Fix it, `rouh/build_faster.py`), so it is asked first.
  window.setTimeout(function () {
    var before = ON_ERROR.offer;
    ON_ERROR.offer = function (title, body) {
      // Only an answer that failed while it was being written: the chat was busy with it as the error came.
      if (S.busy && lastMine()) return { label: 'Try it again', run: againAsk };
      return before ? before(title, body) : null;
    };
  }, 0);
}

/* chat_files */

/** The files and pictures in the chat on screen, oldest first, a picture with its address.
 * @returns {{node: HTMLElement, name: string, who: string, kind: string, src: string}[]} */
function filesHere() {
  var tr = $('transcript');
  if (!tr) return [];
  /** @type {{node: HTMLElement, name: string, who: string, kind: string, src: string}[]} */
  var out = [];
  tr.querySelectorAll('.turn .att, .turn .pic-row img, .turn .pic-set img').forEach(function (n) {
    var node = /** @type {HTMLElement} */ (n);
    var turn = node.closest('.turn');
    if (!turn || turn.closest('[hidden]')) return;
    var a = node.querySelector('.att-name');
    var img = node.tagName === 'IMG' ? /** @type {HTMLImageElement} */ (node) : /** @type {HTMLImageElement | null} */ (node.querySelector('img'));
    var name = (a && a.textContent || '').trim() || (img && img.alt) || 'A file';
    out.push({ node: node, name: name, who: turn.classList.contains('user') ? 'You gave it' : 'Rouh made it', kind: img ? 'Picture' : 'File',
      src: img ? img.currentSrc || img.src : '' });
  });
  return out;
}

function filesClose() {
  var list = $('chatFilesList');
  var b = $('chatFilesBtn');
  if (list) list.hidden = true;
  if (b) b.setAttribute('aria-expanded', 'false');
}

function filesDraw() {
  var list = $('chatFilesList');
  if (!list) return;
  var files = filesHere();
  list.textContent = '';
  list.appendChild(el('p', 'fond-files-say', (files.length === 1 ? 'One file in this chat.' : files.length + ' files in this chat, newest first.')
    + ' Press a picture to see it full size, or a file to go to it in the chat.'));
  var ul = el('ul', 'fond-files-ul');
  files.slice().reverse().forEach(function (f) {
    var li = el('li', null, '');
    var b = el('button', 'fond-file', '');
    b.type = 'button';
    // A picture shows itself small; a file its kind, as the chip in the chat does.
    if (f.src) {
      var th = /** @type {HTMLImageElement} */ (el('img', 'fond-file-thumb'));
      th.src = f.src;
      th.alt = '';
      b.appendChild(th);
    } else b.appendChild(el('span', 'fond-file-thumb fond-file-kind', (f.name.split('.').pop() || 'file').slice(0, 4).toUpperCase()));
    var words = el('span', 'fond-file-words');
    words.appendChild(el('span', 'fond-file-name', f.name));
    words.appendChild(el('span', 'fond-file-who', f.kind + ', ' + f.who.toLowerCase()));
    b.appendChild(words);
    b.addEventListener('click', function () {
      if ($('chatFindTabFiles')) findClose(); else filesClose();
      f.node.scrollIntoView({ block: 'center', behavior: 'smooth' });
      f.node.classList.add('fond-file-here');
      window.setTimeout(function () { f.node.classList.remove('fond-file-here'); }, 2600);
      // A picture opens full size, as pressing it in the chat does; a file is shown where it is, its name focused.
      var pic = /** @type {HTMLElement | null} */ (f.node.tagName === 'IMG' ? f.node : f.node.querySelector('img.att-thumb'));
      if (pic) { window.setTimeout(function () { pic.click(); }, 350); return; }
      var go = /** @type {HTMLElement | null} */ (f.node.querySelector('a') || f.node);
      try { go.focus({ preventScroll: true }); } catch (err) { /* nothing to focus */ }
    });
    li.appendChild(b);
    ul.appendChild(li);
  });
  handyFilesAll(list, files.length);
  list.appendChild(ul);
}

/* Files in this chat as a tab of Find, where Find is on: the owner, 13 December 2026, "I also asked that files
   pill is in the search feature". The Files pill over the chat is drawn only where there is no Find. */
if (fondOn('chat_files') && $('chatFind')) {
  (function () {
    var tr = $('transcript');
    var tabs = /** @type {HTMLElement | null} */ (document.querySelector('#chatFind .warm-find-tabs'));
    var done = tabs ? tabs.querySelector('.warm-find-done') : null;
    if (!tr || !tabs || !done) return;
    var t = el('button', 'warm-find-tab', 'Files');
    t.type = 'button';
    t.id = 'chatFindTabFiles';
    t.setAttribute('role', 'tab');
    t.setAttribute('aria-selected', 'false');
    t.setAttribute('aria-controls', 'chatFilesList');
    t.tabIndex = -1;
    t.hidden = true;
    tabs.insertBefore(t, done);
    var pane = el('div', 'warm-find-listpane fond-files');
    pane.id = 'chatFilesList';
    pane.setAttribute('role', 'tabpanel');
    pane.setAttribute('aria-labelledby', 'chatFindTabFiles');
    pane.hidden = true;
    /** @type {HTMLElement} */ ($('chatFind')).appendChild(pane);
    t.addEventListener('click', function () {
      findTab('files');
      fondUsed('chat_files', 'opened', String(filesHere().length) + ' files');
    });
    var count = function () {
      var n = filesHere().length;
      t.hidden = !n;
      t.textContent = 'Files (' + n + ')';
      if (!n && !pane.hidden) findTab('find');
    };
    var later = 0;
    new MutationObserver(function () {
      window.clearTimeout(later);
      later = window.setTimeout(count, 400);
    }).observe(tr, { childList: true, subtree: true });
    count();
  }());
} else if (fondOn('chat_files')) {
  (function () {
    var tr = $('transcript');
    if (!tr || !tr.parentNode) return;
    var bar = el('div', 'calm-myq fond-files-bar');
    bar.id = 'chatFilesBar';
    bar.hidden = true;
    var b = el('button', 'ctl small', 'Files');
    b.type = 'button';
    b.id = 'chatFilesBtn';
    b.title = 'The files and pictures in this chat';
    b.setAttribute('aria-expanded', 'false');
    b.setAttribute('aria-controls', 'chatFilesList');
    var list = el('div', 'calm-myq-list fond-files');
    list.id = 'chatFilesList';
    list.setAttribute('role', 'region');
    list.setAttribute('aria-label', 'Files in this chat');
    list.hidden = true;
    bar.append(b, list);
    tr.parentNode.insertBefore(bar, tr);
    var count = function () {
      var n = filesHere().length;
      bar.hidden = !n;
      b.textContent = n === 1 ? 'Files (1)' : 'Files (' + n + ')';
      if (!n) filesClose();
    };
    b.addEventListener('click', function () {
      if (!list.hidden) { filesClose(); return; }
      filesDraw();
      list.hidden = false;
      // Within the chat's own column, never under the rail beside it on a phone.
      // The head row's first pill marks where the chat's own room starts (a fork's rail of chats lies left of it).
      var col = bar.closest('.col-chat') || document.body;
      var start = col.getBoundingClientRect().left + 12;
      var strip = $('readingStrip');
      if (strip && !strip.hidden && strip.getBoundingClientRect().width) start = Math.max(start, strip.getBoundingClientRect().left);
      var room = bar.getBoundingClientRect().right - start;
      list.style.width = Math.max(220, Math.min(420, Math.round(room))) + 'px';
      b.setAttribute('aria-expanded', 'true');
      var first = /** @type {HTMLElement | null} */ (list.querySelector('.fond-file'));
      if (first) first.focus();
      fondUsed('chat_files', 'opened', String(filesHere().length) + ' files');
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !list.hidden) { e.preventDefault(); filesClose(); b.focus(); }
    }, true);
    document.addEventListener('pointerdown', function (e) {
      if (!list.hidden && e.target instanceof Node && !bar.contains(e.target)) filesClose();
    }, true);
    var later = 0;
    new MutationObserver(function () {
      window.clearTimeout(later);
      later = window.setTimeout(count, 400);
    }).observe(tr, { childList: true, subtree: true });
    count();
  }());
}

/* hash_task */

/** @type {{list: HTMLElement | null, shown: {number: number, name: string}[], at: number, from: number}} */
var HASH = { list: null, shown: [], at: 0, from: -1 };

/** The tasks the words after # fit, at most 8. @param {string} q */
function hashMatch(q) {
  q = q.toLowerCase();
  var all = (WS.tasks || []).filter(function (/** @type {any} */ t) { return t && t.number != null && t.name; });
  var out = all.filter(function (/** @type {any} */ t) {
    if (!q) return true;
    if (String(t.number).indexOf(q) === 0) return true;
    return String(t.name).toLowerCase().split(/[^a-z0-9а-я]+/i).some(function (w) { return w.indexOf(q) === 0; });
  });
  return out.slice(0, 8).map(function (/** @type {any} */ t) { return { number: Number(t.number), name: String(t.name) }; });
}

function hashClose() {
  if (HASH.list) HASH.list.hidden = true;
  HASH.shown = [];
  HASH.from = -1;
  var box = $('input');
  if (box) box.removeAttribute('aria-activedescendant');
}

function hashDraw() {
  var list = HASH.list;
  if (!list) return;
  list.textContent = '';
  var head = el('li', 'slash-head', HASH.shown.length ? 'Your tasks. Enter writes the one picked into your message.' : 'No task by that name or number. Keep typing, or press Escape.');
  head.setAttribute('role', 'presentation');
  list.appendChild(head);
  HASH.shown.forEach(function (t, i) {
    var li = el('li', 'slash-item' + (i === HASH.at ? ' on' : ''));
    li.id = 'hashItem' + i;
    li.setAttribute('role', 'option');
    li.setAttribute('aria-selected', i === HASH.at ? 'true' : 'false');
    li.appendChild(el('span', 'fond-hash-num', String(t.number)));
    li.appendChild(document.createTextNode(' ' + t.name));
    li.addEventListener('mousedown', function (e) { e.preventDefault(); });
    li.addEventListener('click', function () { hashPick(t); });
    list.appendChild(li);
  });
  list.hidden = false;
  var box = $('input');
  if (box && HASH.shown.length) box.setAttribute('aria-activedescendant', 'hashItem' + HASH.at);
  var on = $('hashItem' + HASH.at);
  if (on) on.scrollIntoView({ block: 'nearest' });
}

/** @param {{number: number, name: string}} t */
function hashPick(t) {
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  if (!box || HASH.from < 0) { hashClose(); return; }
  var caret = box.selectionStart || box.value.length;
  var put = 'task ' + t.number + ' (' + t.name + ') ';
  box.value = box.value.slice(0, HASH.from) + put + box.value.slice(caret);
  var at = HASH.from + put.length;
  hashClose();
  box.dispatchEvent(new Event('input', { bubbles: true }));
  box.focus();
  box.setSelectionRange(at, at);
  fondUsed('hash_task', 'named', 'task ' + t.number);
}

if (fondOn('hash_task')) {
  (function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    var host = box ? box.closest('form') || box.parentElement : null;
    if (!box || !host) return;
    var input = box;
    var list = el('ul', 'slash-list fond-hash-list');
    list.id = 'hashList';
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', 'Your tasks');
    list.hidden = true;
    HASH.list = list;
    host.appendChild(list);
    input.addEventListener('input', function () {
      var caret = input.selectionStart || 0;
      var m = /(^|\s)#([^\s#]{0,30})$/.exec(input.value.slice(0, caret));
      if (!m || !(WS.tasks || []).length) { if (!list.hidden) hashClose(); return; }
      HASH.from = caret - m[2].length - 1;
      HASH.shown = hashMatch(m[2]);
      HASH.at = 0;
      hashDraw();
    });
    // In capture, before the box's own keys: Enter would send the message, and Up bring back the last one.
    input.addEventListener('keydown', function (e) {
      if (list.hidden) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault(); e.stopImmediatePropagation();
        if (!HASH.shown.length) return;
        HASH.at = (HASH.at + (e.key === 'ArrowDown' ? 1 : HASH.shown.length - 1)) % HASH.shown.length;
        hashDraw();
      } else if ((e.key === 'Enter' && !e.shiftKey) || e.key === 'Tab') {
        if (!HASH.shown.length) return;
        e.preventDefault(); e.stopImmediatePropagation();
        hashPick(HASH.shown[HASH.at]);
      } else if (e.key === 'Escape') {
        e.preventDefault(); e.stopImmediatePropagation();
        hashClose();
      }
    }, true);
    input.addEventListener('blur', function () { window.setTimeout(hashClose, 150); });
  }());
}

/* ---------- night 67: rouh/first_snug.py ---------- */

/** @type {{on: string[]}} */
var SNUG = (function () {
  try {
    var node = document.getElementById('rouhFirstSnug');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function snugOn(name) { return SNUG.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function snugUsed(name, event, detail) {
  fetch('/api/first-snug', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* file_in_place */

/** Files shown as words, by their ending. */
var SNUG_TEXT = /\.(txt|md|markdown|csv|tsv|json|log|ya?ml|xml|ini|toml|py|js|ts|css|html?|sql|sh)$/i;
/** The most of a text shown in place. */
var SNUG_TEXT_MOST = 200000;

/** The dialog a file opens in, made the first time it is needed. @returns {HTMLDialogElement} */
function snugFileDialog() {
  var dlg = /** @type {HTMLDialogElement | null} */ ($('snugFile'));
  if (dlg) return dlg;
  dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'snug-file'));
  dlg.id = 'snugFile';
  dlg.setAttribute('aria-labelledby', 'snugFileName');
  var head = el('div', 'snug-file-head');
  var name = el('h2', 'snug-file-name', '');
  name.id = 'snugFileName';
  var close = el('button', 'ctl small snug-file-close', 'Close');
  close.type = 'button';
  close.addEventListener('click', function () { dlg.close(); });
  head.append(name, close);
  var body = el('div', 'snug-file-body');
  body.id = 'snugFileBody';
  var foot = el('div', 'snug-file-foot');
  foot.id = 'snugFileFoot';
  dlg.append(head, body, foot);
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener('close', function () {
    var b = $('snugFileBody');
    if (b) b.textContent = '';
    // What waited while the file was open is said now.
    var held = SNUG_HELD.splice(0);
    window.setTimeout(function () { held.forEach(function (q) { if (!q.gone) { q.how.__snugSaid = true; notify(q.words, q.how); } }); }, 400);
  });
  document.body.appendChild(dlg);
  return dlg;
}

/** A file's size in plain words: "83 B" is "83 bytes". @param {string} size */
function snugSize(size) {
  var m = /^([\d.,]+)\s*(B|kB|KB|MB|GB)$/i.exec(String(size || '').trim());
  if (!m) return '';
  var unit = m[2].toUpperCase();
  return 'Size: ' + m[1] + ' ' + (unit === 'B' ? (m[1] === '1' ? 'byte' : 'bytes') : unit);
}

/** Notices that came while a file was open, said when it closes: nothing pulls the eye from what is being read. */
var SNUG_HELD = /** @type {{words: string, how: any, gone: boolean}[]} */ ([]);

/** Open a file of the chat over it. @param {string} url @param {string} name @param {string} size */
function snugFileOpen(url, name, size) {
  var dlg = snugFileDialog();
  var body = /** @type {HTMLElement} */ ($('snugFileBody'));
  var foot = /** @type {HTMLElement} */ ($('snugFileFoot'));
  /** @type {HTMLElement} */ ($('snugFileName')).textContent = name;
  body.textContent = '';
  foot.textContent = '';
  var down = /** @type {HTMLAnchorElement} */ (el('a', 'ctl small', 'Download'));
  down.href = url + (url.indexOf('?') >= 0 ? '&' : '?') + 'download=1';
  down.setAttribute('download', name);
  var kind = 'other';
  if (/\.pdf$/i.test(name)) {
    kind = 'pdf';
    var frame = /** @type {HTMLIFrameElement} */ (el('iframe', 'snug-file-pdf'));
    frame.src = url;
    frame.title = name;
    body.appendChild(frame);
    var tab = /** @type {HTMLAnchorElement} */ (el('a', 'ctl small', 'Open in a new tab'));
    tab.href = url;
    tab.target = '_blank';
    tab.rel = 'noopener';
    // The apps have one window, and no tab to open it in.
    if (paperInApp() || /** @type {any} */ (window).rouhForMac) tab.hidden = true;
    foot.append(el('span', 'snug-file-size', snugSize(size)), tab, down);
  } else if (SNUG_TEXT.test(name)) {
    kind = 'text';
    var pre = el('pre', 'snug-file-text', 'Opening…');
    body.appendChild(pre);
    // A text is read whole here, so its size says nothing.
    foot.append(el('span', 'snug-file-size', ''), down);
    fetch(url, { credentials: 'same-origin' }).then(function (r) {
      if (!r.ok) throw new Error(String(r.status));
      return r.text();
    }).then(function (t) {
      pre.textContent = t.length > SNUG_TEXT_MOST ? t.slice(0, SNUG_TEXT_MOST) + '\n\n… the rest is in the file: press Download.' : t;
    }).catch(function () { pre.textContent = 'This file could not be opened here. Download keeps a copy on this device.'; });
  } else {
    body.appendChild(el('p', 'snug-file-say', 'This kind of file cannot be shown here. Download keeps a copy on this device, to open it there.'));
    foot.append(el('span', 'snug-file-size', snugSize(size)), down);
  }
  dlg.showModal();
  var shut = /** @type {HTMLElement | null} */ (dlg.querySelector('.snug-file-close'));
  if (shut) shut.focus();
  snugUsed('file_in_place', 'opened', kind + ' ' + name.slice(0, 60));
}

if (snugOn('file_in_place')) {
  // After the other genes have set their own hold, so theirs still runs when no file is open.
  window.setTimeout(function () {
    var before = ON_HOLD.hold;
    ON_HOLD.hold = function (words, how) {
      var dlg = /** @type {HTMLDialogElement | null} */ ($('snugFile'));
      if (dlg && dlg.open && how && !how.__snugSaid) {
        var q = { words: words, how: how, gone: false };
        SNUG_HELD.push(q);
        return { id: 0, remove: function () { q.gone = true; } };
      }
      return before ? before(words, how) : null;
    };
  }, 50);
  document.addEventListener('click', function (e) {
    var t = e.target instanceof Element ? e.target : null;
    var chip = t ? t.closest('#transcript .turn-files .att') : null;
    if (!chip || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey) return;
    // A picture already opens full size where it is pressed, and a video plays where it is (night 79's video_plays).
    if (t && (t.closest('img.att-thumb') || t.closest('video.kn-video'))) return;
    var a = /** @type {HTMLAnchorElement | null} */ (chip.querySelector('a.att-name'));
    if (!a || !a.href) return;
    e.preventDefault();
    var size = chip.querySelector('.att-size');
    snugFileOpen(a.href, (a.textContent || 'file').trim(), size ? (size.textContent || '').trim() : '');
  }, true);
}

/* chat_days and phone_qr: a row of pills beside Find and Files */

/** The day a message was written, as a key and in words. @param {number} at seconds */
function dayOf(at) {
  var d = new Date(at * 1000);
  var key = d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate();
  var today = new Date();
  var y = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 1);
  var words = key === today.getFullYear() + '-' + (today.getMonth() + 1) + '-' + today.getDate() ? 'Today'
    : key === y.getFullYear() + '-' + (y.getMonth() + 1) + '-' + y.getDate() ? 'Yesterday'
      : d.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: d.getFullYear() === today.getFullYear() ? undefined : 'numeric' });
  return { key: key, words: words };
}

/** The days of the chat on screen, oldest first, each with its first message and how many.
 * @returns {{key: string, words: string, first: HTMLElement, count: number}[]} */
function daysHere() {
  var tr = $('transcript');
  if (!tr) return [];
  /** @type {{key: string, words: string, first: HTMLElement, count: number}[]} */
  var out = [];
  tr.querySelectorAll('.turn').forEach(function (n) {
    var turn = /** @type {any} */ (n);
    if (turn.__at == null || n.closest('[hidden]') || !n.getBoundingClientRect().height) return;
    var d = dayOf(Number(turn.__at));
    var last = out[out.length - 1];
    var had = out.filter(function (o) { return o.key === d.key; })[0];
    if (had) { had.count += 1; return; }
    if (last && last.key === d.key) { last.count += 1; return; }
    out.push({ key: d.key, words: d.words, first: /** @type {HTMLElement} */ (n), count: 1 });
  });
  return out;
}

/** Find's Days tab, shown while chat_days is on and the chat was written on two or more days, with how many. */
function findDaysTab() {
  var t = $('chatFindTabDays');
  if (!t) return;
  var n = snugOn('chat_days') ? daysHere().length : 0;
  t.hidden = n < 2;
  t.textContent = 'Days (' + n + ')';
  t.setAttribute('aria-label', 'Days: this chat was written on ' + n + ' days');
  var panel = $('chatFind');
  if (t.hidden && panel && panel.getAttribute('data-tab') === 'days') findTab('find');
}

/** The days, in Find's Days tab: newest first, each going to its first message. */
function daysDraw() {
  var ul = $('chatDaysList');
  if (!ul) return;
  var days = daysHere();
  var say = ul.previousElementSibling;
  if (say) say.textContent = 'This chat was written on ' + days.length + ' days. Press one to go to its first message.';
  ul.textContent = '';
  days.slice().reverse().forEach(function (d) {
    var li = el('li');
    var b = el('button', 'warm-find-msg warm-find-day', '');
    b.type = 'button';
    b.append(el('span', 'warm-find-day-name', d.words), el('span', 'warm-find-day-n', d.count === 1 ? '1 message' : d.count + ' messages'));
    b.addEventListener('click', function () {
      findClose();
      findLand(d.first, 'kept-flash');
      snugUsed('chat_days', 'went', d.words + ', ' + d.count + ' of ' + days.length + ' days');
    });
    li.appendChild(b);
    ul.appendChild(li);
  });
}

/** Whether this is a desk: a phone has no use for a code to carry the chat to a phone. */
function snugDesk() {
  return window.innerWidth >= 900 && !(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
}

// The QR code of this chat is an item of the chat's three dots (Petar, 20 December 2026: "qr should be in the
// context menu under ... not floating freely"). It was a pill over the chat from 10 December, which at some widths
// stood on top of Add to Active. It opens the code in a dialog of its own, over the chat.
if (snugOn('phone_qr')) {
  (function () {
    var tr = $('transcript');
    var menu = $('chatMenu');
    if (!tr || !menu) return;
    var phone = el('button', 'menu-item', 'QR code for your phone');
    phone.id = 'phoneQrBtn';
    /** @type {HTMLButtonElement} */ (phone).type = 'button';
    phone.setAttribute('role', 'menuitem');
    phone.setAttribute('data-icon', 'qr');
    phone.title = 'A QR code your phone\'s camera reads, to open this chat there';
    phone.hidden = true;
    var link = $('copyChatLinkBtn');
    menu.insertBefore(phone, link && link.parentNode === menu ? link.nextSibling : null);
    var RM = /** @type {any} */ (window).RouhMenu;
    if (RM && RM.dress) RM.dress(menu);
    var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'snug-file snug-qr-dlg'));
    dlg.id = 'phoneQrBox';
    dlg.setAttribute('aria-labelledby', 'phoneQrHead');
    var head = el('div', 'snug-file-head');
    var name = el('h2', 'snug-file-name', 'Open this chat on your phone');
    name.id = 'phoneQrHead';
    var shut = el('button', 'ctl small snug-file-close', 'Close');
    /** @type {HTMLButtonElement} */ (shut).type = 'button';
    shut.addEventListener('click', function () { dlg.close(); });
    head.append(name, shut);
    var pl = el('div', 'snug-qr');
    dlg.append(head, pl);
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
    document.body.appendChild(dlg);
    phone.addEventListener('click', function () {
      var path = location.pathname + location.search;
      pl.textContent = '';
      var img = /** @type {HTMLImageElement} */ (el('img', 'snug-qr-pic'));
      img.alt = 'A QR code of this chat\'s address';
      var addr = el('p', 'snug-qr-addr', location.origin + path);
      var failed = function () { img.replaceWith(el('p', 'fond-files-say', 'The code could not be drawn just now. Type the address below on your phone instead.')); };
      fetch('/api/first-snug/qr?path=' + encodeURIComponent(path), { credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (got) {
          if (got && got.qr) { img.src = got.qr; if (got.address) addr.textContent = got.address; return; }
          failed();
        })
        .catch(failed);
      pl.append(img,
        el('p', 'fond-files-say', 'Point your phone\'s camera at the code and press the link it shows. Sign in there once if it asks; you land in this same chat.'),
        addr);
      // An address only this computer knows cannot be opened from a phone: say so first, before the steps it
      // cancels, rather than let the code fail there.
      if (/^(localhost|127\.|\[::1\])/.test(location.hostname)) {
        pl.prepend(el('p', 'fond-files-say snug-qr-local', 'This code will not work from a phone: this is this computer\'s own address, which a phone cannot open. Open Rouh in this browser by the address you usually use for it, then open this again.'));
      }
      if (!dlg.open) dlg.showModal();
      snugUsed('phone_qr', 'shown', path.slice(0, 80));
    });
    // Only at a desk, in a chat: a phone has no use for a code to carry the chat to a phone.
    var draw = function () {
      var off = !(snugDesk() && !!(CHATS && CHATS.active));
      if (phone.hidden !== off) phone.hidden = off;
      if (off && dlg.open) dlg.close();
    };
    var later = 0;
    var soon = function () { window.clearTimeout(later); later = window.setTimeout(draw, 400); };
    new MutationObserver(soon).observe(tr, { childList: true });
    window.addEventListener('resize', soon);
    var btn = $('chatMenuBtn');
    if (btn) btn.addEventListener('click', draw, true);
    draw();
  }());
}

/* ---------- night 68: rouh/first_cosy.py ---------- */

/** @type {{on: string[]}} */
var COSY = (function () {
  try {
    var node = document.getElementById('rouhFirstCosy');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function cosyOn(name) { return COSY.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function cosyUsed(name, event, detail) {
  fetch('/api/first-cosy', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** How many lines a part's words take as drawn. @param {HTMLElement} n */
function cosyLines(n) {
  var cs = getComputedStyle(n);
  var lh = parseFloat(cs.lineHeight) || (parseFloat(cs.fontSize) || 15) * 1.45;
  var pad = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
  return Math.max(1, Math.round((n.scrollHeight - pad) / lh));
}

/* fork_told */

/** Where this browser keeps that the line was understood: it is said once, on every device. The
    owner, 10 December 2026: "once I click got it, it will no longer appear on any of my devices."
    So the server keeps it too (`rouh/seen_once.py`, seen_once.js): put away anywhere, put away here. */
var FORK_KEY = 'rouh.forkTold';

function forkToldSeen() {
  if (window.rouhSeenOnce && window.rouhSeenOnce.has('fork_told')) return true;
  try { return localStorage.getItem(FORK_KEY) === '1'; } catch (err) { return false; }
}
function forkToldKeep() {
  try { localStorage.setItem(FORK_KEY, '1'); } catch (err) { /* kept on the server all the same */ }
  if (window.rouhSeenOnce) window.rouhSeenOnce.tell();
}

// Its words are what holding Fork says while hold for help is on (app/hold_help.js).
if (cosyOn('fork_told') && !forkToldSeen() && !holdHelpLive()) {
  (function () {
    var form = $('composer');
    var inBox = $('composerBox');
    if (!form || !inBox) return;
    var row = el('div', 'page-about cosy-fork');
    row.id = 'forkToldRow';
    row.hidden = true;
    row.setAttribute('role', 'status');
    var p = el('p');
    var back = el('button', 'ctl small', 'Back');
    back.type = 'button';
    back.id = 'forkToldBack';
    var ok = el('button', 'ctl small', 'Got it');
    ok.type = 'button';
    ok.id = 'forkToldOk';
    var acts = el('div', 'cosy-fork-acts');
    acts.append(back, ok);
    row.append(p, acts);
    form.insertBefore(row, inBox);
    var shownFor = '';
    var done = false;
    var finish = function () { done = true; forkToldKeep(); row.hidden = true; };
    ok.addEventListener('click', function () {
      cosyUsed('fork_told', 'understood', shownFor);
      finish();
      var box = $('input');
      if (box) box.focus();
    });
    back.addEventListener('click', function () {
      var chat = CHATS && CHATS.active ? chatById(CHATS.active) : null;
      var parent = chat && chat.fork_of ? String(chat.fork_of) : '';
      cosyUsed('fork_told', 'back', shownFor);
      finish();
      if (parent) openChat(parent, undefined, true);
    });
    var draw = function () {
      if (done) return;
      // Put away on another device while this tab was open.
      if (forkToldSeen()) { done = true; row.hidden = true; return; }
      var chat = CHATS && CHATS.active ? chatById(CHATS.active) : null;
      var parentId = chat && chat.fork_of ? String(chat.fork_of) : '';
      if (!parentId) { row.hidden = true; return; }
      if (!row.hidden && shownFor === CHATS.active) return;
      var parent = chatById(parentId);
      var name = parent ? threadName(parent) : 'the chat it came from';
      var strip = $('readingStripWords');
      var reads = strip ? String(strip.textContent || '') : '';
      var told = /left out/i.test(reads) ? ' Rouh does not read what was said there, so tell it here what it needs.'
        : /included|parents?\b/i.test(reads) ? ' Rouh reads what was said there, as it was when this side chat began.' : '';
      p.textContent = '';
      p.append(el('b', null, 'This is a side chat'), document.createTextNode(' of ' + name + '.' + told
        + ' What you write here stays here; ' + name + ' is just as you left it.'));
      back.textContent = 'Back to ' + name;
      shownFor = CHATS.active;
      row.hidden = false;
    };
    window.setInterval(draw, 1000);
    // A message sent in the side chat says it was understood, by doing it.
    form.addEventListener('submit', function () { if (!row.hidden && !done) finish(); });
  }());
}

/* fold_answers */

/** An answer longer than this many lines is long; folded, it shows this many. */
var FOLD_LONG = 8;
var FOLD_SHOWN = 3;
/** This many long answers, and the chat is worth folding. */
var FOLD_MANY = 3;

/** The long answers of the chat on screen. @returns {HTMLElement[]} */
function foldLong() {
  var tr = $('transcript');
  if (!tr) return [];
  /** @type {HTMLElement[]} */
  var out = [];
  tr.querySelectorAll('.turn:not(.user)').forEach(function (n) {
    var body = /** @type {HTMLElement | null} */ (n.querySelector(':scope > .turn-body'));
    if (!body || n.closest('[hidden]') || !body.getBoundingClientRect().height) return;
    if (body.classList.contains('cosy-ans-body') || cosyLines(body) > FOLD_LONG) out.push(body);
  });
  return out;
}

// First lines only is an item of the chat's three dots, not a pill over the chat (Petar, 10 December 2026:
// "first lines only should go in the chat context menu with ..."). Shown over a chat with enough long
// answers to fold, and while they are folded, as Whole answers, the way back.
if (cosyOn('fold_answers')) {
  (function () {
    var tr = $('transcript');
    var menu = $('chatMenu');
    if (!tr || !menu) return;
    var b = el('button', 'menu-item', 'First lines only');
    b.type = 'button';
    b.id = 'foldAnswersBtn';
    b.setAttribute('role', 'menuitem');
    b.setAttribute('data-icon', 'list');
    b.title = 'Show only the first lines of each long answer, to skim this chat; press an answer to read it whole';
    b.hidden = true;
    var rule = $('deleteChatRule');
    menu.insertBefore(b, rule && rule.parentNode === menu ? rule : null);
    var RM = /** @type {any} */ (window).RouhMenu;
    if (RM && RM.dress) RM.dress(menu);
    var words = function (/** @type {string} */ w) { if (RM && RM.label) RM.label(b, w); else b.textContent = w; };
    var folded = false;
    var fold = function (/** @type {boolean} */ on) {
      folded = on;
      tr.classList.toggle('cosy-folding', on);
      foldLong().forEach(function (body) {
        if (!body.classList.contains('cosy-ans-body')) {
          var lh = parseFloat(getComputedStyle(body).lineHeight) || 21;
          body.classList.add('cosy-ans-body');
          body.style.setProperty('--cosy-ans-h', Math.round(lh * FOLD_SHOWN + (parseFloat(getComputedStyle(body).paddingTop) || 0)) + 'px');
        }
        body.classList.toggle('cosy-ans-shut', on);
        body.setAttribute('aria-expanded', on ? 'false' : 'true');
        if (on) { body.tabIndex = 0; body.title = 'Press to read this answer whole'; }
        else { body.removeAttribute('tabindex'); body.removeAttribute('title'); }
      });
      words(on ? 'Whole answers' : 'First lines only');
      b.title = on ? 'Show every answer whole again'
        : 'Show only the first lines of each long answer, to skim this chat; press an answer to read it whole';
    };
    b.addEventListener('click', function () {
      var top = null;
      // Keep the answer at the top of the view where it is, as everything above it folds.
      var tops = foldLong().filter(function (n) { return n.getBoundingClientRect().bottom > 0; });
      if (tops.length) top = tops[0].closest('.turn');
      fold(!folded);
      if (top) top.scrollIntoView({ block: 'start' });
      if (folded) cosyUsed('fold_answers', 'folded', foldLong().length + ' answers');
    });
    /** One folded answer pressed opens. @param {Event} e */
    var openOne = function (e) {
      var t = e.target instanceof Element ? e.target : null;
      var body = t ? t.closest('.cosy-ans-shut') : null;
      if (!body) return;
      if (e instanceof KeyboardEvent && e.key !== 'Enter' && e.key !== ' ') return;
      e.preventDefault();
      body.classList.remove('cosy-ans-shut');
      body.setAttribute('aria-expanded', 'true');
      body.removeAttribute('tabindex');
      body.removeAttribute('title');
    };
    tr.addEventListener('click', openOne, true);
    tr.addEventListener('keydown', openOne, true);
    var lastChat = '';
    var draw = function () {
      var chat = CHATS && CHATS.active || '';
      if (chat !== lastChat) { lastChat = chat; if (folded) fold(false); }
      b.hidden = !folded && foldLong().length < FOLD_MANY;
    };
    var later = 0;
    new MutationObserver(function () {
      window.clearTimeout(later);
      later = window.setTimeout(function () { draw(); if (folded) fold(true); }, 450);
    }).observe(tr, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden'] });
    // Counted again as the menu opens, so it is right whatever changed since.
    var dots = $('chatMenuBtn');
    if (dots) dots.addEventListener('pointerdown', draw, true);
    draw();
  }());
}

/* big_box */

if (cosyOn('big_box')) {
  (function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    var frame = $('composerBox');
    var send = /** @type {HTMLButtonElement | null} */ ($('sendBtn'));
    if (!box || !frame || !send) return;
    var holder = frame;
    var input = box;
    var sendBtn = send;
    var open = el('button', 'tog cosy-big-btn', '');
    open.type = 'button';
    open.id = 'bigBoxBtn';
    open.title = 'Write this message in a box that fills the chat';
    open.setAttribute('aria-label', 'Bigger box');
    open.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" '
      + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 4h6v6"/><path d="M20 4l-7 7"/><path d="M10 20H4v-6"/>'
      + '<path d="M4 20l7-7"/></svg><span class="cosy-big-word">Bigger box</span>';
    open.hidden = true;
    // In the box's top right corner, never on the line of buttons under the words (app.css).
    holder.appendChild(open);
    var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'cosy-big'));
    dlg.id = 'bigBox';
    dlg.setAttribute('aria-labelledby', 'bigBoxHead');
    var head = el('div', 'cosy-big-head');
    var h = el('h2', 'cosy-big-title', 'Your message');
    h.id = 'bigBoxHead';
    var small = el('button', 'ctl small', 'Smaller');
    small.type = 'button';
    small.id = 'bigBoxSmaller';
    head.append(h, small);
    var area = /** @type {HTMLTextAreaElement} */ (el('textarea', 'cosy-big-area'));
    area.id = 'bigBoxArea';
    area.setAttribute('aria-label', 'Your message');
    var foot = el('div', 'cosy-big-foot');
    var hint = el('span', 'cosy-big-hint', 'Enter makes a new line here. Smaller takes your words back to the chat\'s box.');
    var go = el('button', 'ctl small primary cosy-big-send', 'Send');
    go.type = 'button';
    go.id = 'bigBoxSend';
    foot.append(hint, go);
    dlg.append(head, area, foot);
    document.body.appendChild(dlg);
    var back = function () {
      input.value = area.value;
      input.dispatchEvent(new Event('input', { bubbles: true }));
    };
    // Offered only once the box is as tall as it grows and scrolls (`growToLines` marks it `scrolls`).
    var draw = function () {
      // Folded to two lines on a phone, a press on the words opens it (`boxFolds`, app/controls.js).
      var maxed = !!input.value && input.classList.contains('scrolls') && !input.classList.contains('folded');
      open.hidden = !maxed;
    };
    input.addEventListener('input', draw);
    new MutationObserver(draw).observe(input, { attributes: true, attributeFilter: ['style', 'class'] });
    open.addEventListener('click', function () {
      area.value = input.value;
      dlg.showModal();
      area.focus();
      area.setSelectionRange(area.selectionEnd = input.selectionEnd || area.value.length, input.selectionEnd || area.value.length);
      cosyUsed('big_box', 'opened', input.value.split('\n').length + ' lines');
    });
    area.addEventListener('input', back);
    small.addEventListener('click', function () { dlg.close(); });
    dlg.addEventListener('close', function () {
      back();
      draw();
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
    });
    dlg.addEventListener('cancel', function () { back(); });
    area.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); go.click(); }
    });
    go.addEventListener('click', function () {
      back();
      dlg.close();
      if (input.value.trim()) sendBtn.click();
    });
    draw();
  }());
}

/* ---------- night 69: rouh/first_gentle.py ---------- */

/** @type {{on: string[]}} */
var GENTLE = (function () {
  try {
    var node = document.getElementById('rouhFirstGentle');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function gentleOn(name) { return GENTLE.on.indexOf(name) >= 0; }

/** The fetch the page had before press_busy wrapped it, so its own reports never make a button busy. */
var gentleFetch = window.fetch.bind(window);

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function gentleUsed(name, event, detail) {
  gentleFetch('/api/first-gentle', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A small line icon, the size of those under an answer. @param {string} d */
function gentleIcon(d) {
  var ns = 'http://www.w3.org/2000/svg';
  var svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('width', '14');
  svg.setAttribute('height', '14');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '1.8');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', 'true');
  d.split('|').forEach(function (p) {
    var path = document.createElementNS(ns, 'path');
    path.setAttribute('d', p);
    svg.appendChild(path);
  });
  return svg;
}

/** A button for the row under an answer, the same as its own. @param {string} kind @param {string} said @param {string} tip @param {string} d */
function gentleAct(kind, said, tip, d) {
  var b = el('button', 'act act-' + kind);
  b.type = 'button';
  b.title = said;
  b.setAttribute('aria-label', said);
  b.dataset.first = 'act-' + kind;
  b.dataset.firstName = said;
  b.dataset.firstTip = tip;
  b.appendChild(gentleIcon(d));
  return b;
}

/** An answer's words, as they read. @param {Element} turn */
function gentleWords(turn) {
  var body = /** @type {HTMLElement | null} */ (turn.querySelector(':scope > .turn-body'));
  if (!body) return '';
  // A list keeps its numbers and its dashes, which the screen draws and its words do not carry.
  var copy = /** @type {HTMLElement} */ (body.cloneNode(true));
  copy.querySelectorAll('button, input, [hidden]').forEach(function (n) { n.remove(); });
  copy.querySelectorAll('ol').forEach(function (ol) {
    var start = Number(ol.getAttribute('start')) || 1;
    Array.prototype.forEach.call(ol.children, function (/** @type {Element} */ li, /** @type {number} */ i) {
      if (li.tagName === 'LI') li.insertBefore(document.createTextNode((start + i) + '. '), li.firstChild);
    });
  });
  copy.querySelectorAll('ul > li').forEach(function (li) { li.insertBefore(document.createTextNode('- '), li.firstChild); });
  copy.style.cssText = 'position:fixed;left:-10000px;top:0;width:600px;list-style:none;';
  copy.querySelectorAll('ol, ul').forEach(function (n) { /** @type {HTMLElement} */ (n).style.listStyle = 'none'; });
  document.body.appendChild(copy);
  var words = String(copy.innerText || '');
  copy.remove();
  return words.replace(/\n{3,}/g, '\n\n').trim();
}

/** The chat on screen, by its name. */
function gentleChatName() {
  var chat = CHATS && CHATS.active ? chatById(CHATS.active) : null;
  return chat ? threadName(chat) : 'Rouh';
}

/** Every answer's row gets these buttons, as answers are drawn. @param {(turn: Element, row: Element) => void} add */
function gentleRows(add) {
  var tr = $('transcript');
  if (!tr) return;
  var host = tr;
  // Each row is looked at once. Until 17 December 2026 every row of the chat was looked at again
  // after any change in it, a word of a streaming answer included, and the print button's look
  // laid out the whole page once per answer: a long chat froze for 17 s at a desk and over a
  // minute on a phone, with each answer.
  var done = new WeakSet();
  var all = function () {
    host.querySelectorAll('.turn:not(.user):not(.partial):not(.typing) > .turn-acts').forEach(function (row) {
      if (done.has(row) || !row.parentElement) return;
      done.add(row);
      add(row.parentElement, row);
    });
  };
  var later = 0;
  new MutationObserver(function () { window.clearTimeout(later); later = window.setTimeout(all, 250); })
    .observe(host, { childList: true, subtree: true });
  all();
}

/* press_busy */

/** A request asked this soon after a press is the press's. */
var BUSY_ASKED = 400;
/** Busy shows only once the answer has kept the button waiting this long. */
var BUSY_AFTER = 500;
/** And never longer than this: a request that streams on is not a press waiting. */
var BUSY_MOST = 20000;

/** @type {{btn: HTMLElement | null, at: number, said: number}} */
var PRESSED = { btn: null, at: 0, said: 0 };

/** Presses that go somewhere, or open or close something, at once, and only read fresh words behind it: the
    orb and everything on its circle, the menu's links and boxes, the bar at the foot, Back and Forward, the
    way back to Chats and its rows, the canvas's button, a tab, and whatever folds or opens a menu. They
    never wait on what is asked, so they never wear the ring, and are never held from a second press. Until
    23 December 2026 the orb was not among them, and Open menu was held at least 15 times in two weeks. */
var BUSY_NEVER = '.orb-box > button, #orbPlug, #orbCost, .bbar button, .nav-btn, #sidebarToggle, #canvasToggle, '
  + '#jumpLatest, .sb-tab, .sb-tool, .sb-row, [data-nav], [data-inapp], .chats-strip, .fork-pane, .chm-row, .chm-side, '
  + '[role="tab"], [aria-expanded], [aria-haspopup], [data-no-busy]';

/** The button waits on this request until it is answered. @param {HTMLElement} b @param {Promise<any>} p */
function busyHold(b, p) {
  var n = /** @type {any} */ (b);
  n.__gentleN = (n.__gentleN || 0) + 1;
  var on = false;
  var show = window.setTimeout(function () {
    if (!n.__gentleN || !b.isConnected) return;
    on = true;
    var look = getComputedStyle(b);
    if (look.position === 'static') b.classList.add('gentle-busy-at');
    // The ring takes the button's own ink, and on a small button it stands in for the words.
    b.style.setProperty('--gentle-ink', look.color);
    if (b.offsetHeight <= 56 && b.offsetWidth <= 260) b.classList.add('gentle-busy-swap');
    b.classList.add('gentle-busy');
    b.setAttribute('aria-busy', 'true');
    // Counted once a minute at most: a person waiting, not every request.
    if (Date.now() - PRESSED.said > 60000) {
      PRESSED.said = Date.now();
      gentleUsed('press_busy', 'waited', String(b.getAttribute('aria-label') || b.innerText || b.title || '').replace(/\s+/g, ' ').trim().slice(0, 60));
    }
  }, BUSY_AFTER);
  var done = false;
  var end = function () {
    if (done) return;
    done = true;
    window.clearTimeout(show);
    n.__gentleN = Math.max(0, (n.__gentleN || 1) - 1);
    // The last of its requests answered takes the ring off, whichever of them put it on. Until 17 December
    // 2026 only the one that had put it on could, so a press whose first request was slow and whose second
    // ended before its own half second left the ring turning for good, and the button, which cannot be
    // pressed while it waits, dead: the phone's Chats in the bar at the foot, "spinning endlessly".
    if (!n.__gentleN && (on || b.classList.contains('gentle-busy'))) {
      b.classList.remove('gentle-busy', 'gentle-busy-at', 'gentle-busy-swap');
      b.style.removeProperty('--gentle-ink');
      b.removeAttribute('aria-busy');
    }
  };
  window.setTimeout(end, BUSY_MOST);
  p.then(end, end);
}

if (gentleOn('press_busy')) {
  (function () {
    document.addEventListener('click', function (e) {
      var t = e.target instanceof Element ? e.target : null;
      var b = t ? /** @type {HTMLElement | null} */ (t.closest('button, [role="button"], input[type="submit"]')) : null;
      if (b && b.matches(BUSY_NEVER)) b = null;
      PRESSED.btn = b;
      PRESSED.at = Date.now();
    }, true);
    var before = window.fetch;
    window.fetch = function (input, init) {
      var p = before.apply(window, /** @type {any} */ (arguments));
      var b = PRESSED.btn;
      // One the page says nobody is waiting on (`X-Rouh-Later`: the orb's own poll, the offline copy, the
      // event log) is never the press's, however close behind it: the server may keep it back for half a
      // minute on purpose, and the button pressed just before it was held all that time.
      if (b && laterOf(input, init)) b = null;
      if (b && b.isConnected && Date.now() - PRESSED.at < BUSY_ASKED && !(/** @type {any} */ (b)).disabled) {
        try { busyHold(b, p); } catch (err) { /* the request goes on all the same */ }
      }
      return p;
    };
  }());
}

/* cost_told */

/** Where this browser keeps that the line was understood; the server keeps it for every device (`rouh/seen_once.py`). */
var COST_KEY = 'rouh.costTold';

function costToldSeen() {
  if (window.rouhSeenOnce && window.rouhSeenOnce.has('cost_told')) return true;
  try { return localStorage.getItem(COST_KEY) === '1'; } catch (err) { return false; }
}
function costToldKeep() {
  try { localStorage.setItem(COST_KEY, '1'); } catch (err) { /* kept on the server all the same */ }
  if (window.rouhSeenOnce) window.rouhSeenOnce.tell();
}

// Its words are what holding the cost says while hold for help is on (app/hold_help.js).
if (gentleOn('cost_told') && !costToldSeen() && !holdHelpLive()) {
  (function () {
    var pill = $('orbCost');
    if (!pill) return;
    var cost = pill;
    var box = el('div', 'gentle-cost');
    box.id = 'costToldBox';
    box.setAttribute('role', 'status');
    box.hidden = true;
    var p = el('p', 'gentle-cost-say');
    var acts = el('div', 'gentle-cost-acts');
    var see = el('button', 'ctl small', 'See what it is made of');
    see.type = 'button';
    see.id = 'costToldSee';
    var ok = el('button', 'ctl small primary', 'Got it');
    ok.type = 'button';
    ok.id = 'costToldOk';
    acts.append(see, ok);
    box.append(p, acts);
    document.body.appendChild(box);
    var done = false;
    var finish = function () { done = true; costToldKeep(); box.hidden = true; };
    ok.addEventListener('click', function () { gentleUsed('cost_told', 'understood', cost.innerText); finish(); });
    see.addEventListener('click', function () { gentleUsed('cost_told', 'opened', cost.innerText); finish(); cost.click(); });
    var place = function () {
      var r = cost.getBoundingClientRect();
      var w = Math.min(320, window.innerWidth - 32);
      box.style.width = w + 'px';
      var left = Math.max(16, Math.min(r.left + r.width / 2 - w / 2, window.innerWidth - 16 - w));
      box.style.left = Math.round(left) + 'px';
      var h = box.offsetHeight;
      var top = r.top - h - 10 >= 8 ? r.top - h - 10 : r.bottom + 10;
      box.style.top = Math.round(Math.min(top, window.innerHeight - h - 8)) + 'px';
    };
    var draw = function () {
      if (done) return;
      if (costToldSeen()) { done = true; box.hidden = true; return; }
      var shown = !cost.hidden && cost.getClientRects().length > 0;
      if (!shown) { box.hidden = true; return; }
      var said = String(cost.innerText || '').trim().replace(/ today$/, '');
      p.textContent = '';
      p.append(el('b', null, 'This is what Rouh has cost today: ' + said + '.'),
        document.createTextNode(' It counts what was paid per use, on the key you or whoever set up Rouh connected; work on a monthly Claude or ChatGPT plan uses the plan\'s allowance and is not in it. '
          + 'Press it to see more, and to set a daily limit.'));
      box.hidden = false;
      place();
    };
    new MutationObserver(draw).observe(cost, { attributes: true, attributeFilter: ['hidden', 'style'], childList: true, subtree: true });
    window.addEventListener('resize', draw);
    window.setTimeout(draw, 1500);
  }());
}

/* answer_share */

if (gentleOn('answer_share') && typeof navigator.share === 'function') {
  gentleRows(function (turn, row) {
    if (row.querySelector('.act-share') || turn.classList.contains('notice')) return;
    var b = gentleAct('share', 'Send this answer on', 'Hands this answer to your device\'s own Share: a message, a mail or your notes.',
      'M12 3v12|M7.5 7.5L12 3l4.5 4.5|M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7');
    b.addEventListener('click', function () {
      var words = gentleWords(turn);
      if (!words) return;
      navigator.share({ title: gentleChatName(), text: words }).then(function () {
        gentleUsed('answer_share', 'shared', words.length + ' letters');
      }, function () { /* put away without sending: nothing to say */ });
    });
    var copy = row.querySelector(':scope > .act-copy');
    row.insertBefore(b, copy ? copy.nextSibling : null);
  });
}

/* ---------- night 70: rouh/first_bright.py ----------

   Eight genes for somebody's first hours with Rouh. None shows anything by itself: each is quiet,
   or waits for a press. What they remember is kept in this device's browser (localStorage), never
   in the database, and every read and write of it is wrapped, so a browser that keeps nothing
   simply has them do nothing. */

/** @type {{on: string[]}} */
var BRIGHT = (function () {
  try {
    var node = document.getElementById('rouhFirstBright');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function brightOn(name) { return BRIGHT.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function brightUsed(name, event, detail) {
  gentleFetch('/api/first-bright', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** @param {string} key @param {any} empty */
function brightRead(key, empty) {
  try {
    var got = JSON.parse(localStorage.getItem(key) || 'null');
    return got == null ? empty : got;
  } catch (err) { return empty; }
}

/** @param {string} key @param {any} value */
function brightWrite(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch (err) {}
}

/** What is beside the chat now, as the bar last settled: its address and its name. */
var BRIGHT_AT = { canvas: '', name: '', since: 0 };
/** Opened at Rouh's plain address (the front door or a chat), so nothing was asked for beside it. */
var BRIGHT_PLAIN = location.pathname === '/' || /^\/chat\//.test(location.pathname);
/* Opened at a chat's own address. On a phone, which shows one pane at a time, the screen brought back
   took the pane, and the chat the address named was behind it: Petar, 16 December 2026, a side chat's
   link opened the Guide instead ("I lose the chat"). So there the chat stays in front, and nothing
   is brought back over it; at a desk it comes back beside the chat as before. */
var BRIGHT_CHAT_NAMED = /^\/chat\/./.test(location.pathname);
var BRIGHT_BOOTED = false;
var BRIGHT_HOUR = 3600 * 1000;

/* canvas_back: the screen you had open comes back. */
var BRIGHT_BACK = { p: '', at: 0, told: false };

/** @param {string} canvas */
function brightBack(canvas) {
  if (!brightOn('canvas_back')) return false;
  var last = brightRead('rouh.brightLast', null);
  if (canvas || !BRIGHT_PLAIN || location.hash || !last || !last.p) return false;
  if (BRIGHT_CHAT_NAMED && narrow()) return false;
  if (Date.now() - Number(last.at || 0) > 12 * BRIGHT_HOUR) return false;
  // Beside the chat the address names, which stays: a page alone opens its task's own chat, so a reload
  // of a chat read beside another task's page came back to that task's chat (26 December 2026).
  if (!goToAddress(addrBesideChat(new URL(String(last.p), location.href)))) return false;
  BRIGHT_BACK = { p: String(last.p), at: Date.now(), told: false };
  return true;
}

document.addEventListener('pointerdown', function (e) {
  if (!BRIGHT_BACK.p || BRIGHT_BACK.told || Date.now() - BRIGHT_BACK.at > 120000) return;
  var t = /** @type {Element | null} */ (e.target instanceof Element ? e.target : null);
  if (!t || !t.closest('.canvas-layer') || BRIGHT_AT.canvas !== BRIGHT_BACK.p) return;
  BRIGHT_BACK.told = true;
  brightUsed('canvas_back', 'stayed', BRIGHT_BACK.p);
}, true);

/* read_spot: back to your place on a long screen. */
var BRIGHT_SPOT = { p: '', top: 0, at: 0, told: false, el: /** @type {Element | null} */ (null) };
var BRIGHT_SPOT_TIMER = 0;

/** The visible screen beside the chat that is scrolled, and how to find it again. @param {Element} el */
function brightScroller(el) {
  var layer = el.closest('.canvas-layer');
  if (!layer || !layer.id) return '';
  if (el.id) return '#' + el.id;
  var cls = String(el.className || '').split(/\s+/)[0];
  return cls ? '#' + layer.id + ' .' + cls : '';
}

document.addEventListener('scroll', function (e) {
  if (!brightOn('read_spot')) return;
  var t = e.target;
  if (!(t instanceof Element) || !BRIGHT_AT.canvas) return;
  if (t.scrollHeight < 2 * t.clientHeight) return;
  var sel = brightScroller(t);
  if (!sel) return;
  if (BRIGHT_SPOT.el === t && !BRIGHT_SPOT.told && BRIGHT_SPOT.p === BRIGHT_AT.canvas
      && Math.abs(t.scrollTop - BRIGHT_SPOT.top) >= 80 && Date.now() - BRIGHT_SPOT.at < 300000) {
    BRIGHT_SPOT.told = true;
    brightUsed('read_spot', 'read_on', BRIGHT_SPOT.p);
  }
  // A screen that has just opened scrolls to its top by itself: that is not the person reading.
  if (Date.now() - BRIGHT_AT.since < 1200) return;
  var p = BRIGHT_AT.canvas, scroller = t;
  if (BRIGHT_SPOT_TIMER) clearTimeout(BRIGHT_SPOT_TIMER);
  BRIGHT_SPOT_TIMER = window.setTimeout(function () {
    BRIGHT_SPOT_TIMER = 0;
    if (BRIGHT_AT.canvas !== p) return;
    var spots = brightRead('rouh.brightSpots', {});
    spots[p] = { top: Math.round(scroller.scrollTop), sel: sel, at: Date.now() };
    var keys = Object.keys(spots).sort(function (a, b) { return spots[b].at - spots[a].at; });
    for (var i = 40; i < keys.length; i++) delete spots[keys[i]];
    brightWrite('rouh.brightSpots', spots);
  }, 400);
}, true);

/** @param {string} canvas */
function brightSpot(canvas) {
  if (!brightOn('read_spot') || !canvas || location.hash) return;
  var spot = brightRead('rouh.brightSpots', {})[canvas];
  if (!spot || Number(spot.top) < 200 || Date.now() - Number(spot.at || 0) > 24 * BRIGHT_HOUR) return;
  window.setTimeout(function () {
    if (BRIGHT_AT.canvas !== canvas) return;
    var el = null;
    try { el = document.querySelector(String(spot.sel)); } catch (err) { el = null; }
    if (!el || !(el instanceof HTMLElement) || el.offsetParent === null) return;
    if (el.scrollTop > 40 || el.scrollHeight - el.clientHeight < spot.top) return;
    el.scrollTop = spot.top;
    BRIGHT_SPOT = { p: canvas, top: Number(spot.top), at: Date.now(), told: false, el: el };
  }, 700);
}

/* unsaved_kept and setting_undo: the cards of Settings with a Save of their own. */

/** A field whose words may be kept on this device: never a key, a token, a secret or a password.
    @param {Element | null} el */
function brightField(el) {
  if (!el || !el.id) return false;
  var form = el.closest('form.setting-form');
  if (!form || !form.id) return false;
  var tag = el.tagName;
  if (tag !== 'INPUT' && tag !== 'TEXTAREA' && tag !== 'SELECT') return false;
  var type = String(el.getAttribute('type') || 'text').toLowerCase();
  if (tag === 'INPUT' && ['text', 'email', 'url', 'number', 'tel', 'search'].indexOf(type) < 0) return false;
  var named = [el.id, el.getAttribute('name') || '', el.getAttribute('autocomplete') || '',
    el.getAttribute('aria-label') || '', el.getAttribute('placeholder') || ''].join(' ');
  var label = form.querySelector('label[for="' + el.id + '"]');
  if (label) named += ' ' + label.textContent;
  return !/key|token|secret|pass|pin\b|code|otp|card|iban|cvc|cvv/i.test(named);
}

/** @param {Element} form */
function brightFields(form) {
  return Array.prototype.filter.call(form.querySelectorAll('input, textarea, select'), brightField);
}

/** The values of a card's fields as the person first found them, by form. @type {Record<string, Record<string, string>>} */
var BRIGHT_SNAP = {};
/** The cards whose words this device put back, and are not saved yet. @type {Record<string, boolean>} */
var BRIGHT_PUT = {};
var BRIGHT_UNDOING = '';

document.addEventListener('focusin', function (e) {
  var t = /** @type {Element | null} */ (e.target instanceof Element ? e.target : null);
  if (!brightField(t) || !t) return;
  var form = /** @type {HTMLFormElement} */ (t.closest('form.setting-form'));
  if (BRIGHT_SNAP[form.id]) return;
  var snap = /** @type {Record<string, string>} */ ({});
  brightFields(form).forEach(function (f) {
    var kept = brightRead('rouh.brightUnsaved', {})[form.id + '#' + f.id];
    // Words put back are not what the server holds: what it holds is what they were put over.
    snap[f.id] = BRIGHT_PUT[form.id] && kept ? String(kept.base) : String(/** @type {HTMLInputElement} */ (f).value);
  });
  BRIGHT_SNAP[form.id] = snap;
}, true);

document.addEventListener('input', function (e) {
  if (!brightOn('unsaved_kept')) return;
  var t = /** @type {Element | null} */ (e.target instanceof Element ? e.target : null);
  if (!brightField(t) || !t || t.tagName === 'SELECT') return;
  var form = /** @type {HTMLFormElement} */ (t.closest('form.setting-form'));
  if (BRIGHT_UNDOING === form.id) return;
  var snap = BRIGHT_SNAP[form.id] || {};
  var key = form.id + '#' + t.id, v = String(/** @type {HTMLInputElement} */ (t).value);
  var all = brightRead('rouh.brightUnsaved', {});
  var base = all[key] ? String(all[key].base) : String(snap[t.id] != null ? snap[t.id] : '');
  if (v === base) delete all[key];
  else all[key] = { v: v.slice(0, 4000), base: base, at: Date.now() };
  brightWrite('rouh.brightUnsaved', all);
}, true);

/** The line under a card's Save. @param {HTMLFormElement} form @param {string} cls */
function brightLine(form, cls) {
  var line = /** @type {HTMLElement | null} */ (form.querySelector(':scope > .' + cls));
  if (!line) {
    line = el('p', 'settings-help bright-line ' + cls);
    line.setAttribute('role', 'status');
    form.appendChild(line);
  }
  return line;
}

document.addEventListener('submit', function (e) {
  var form = e.target;
  if (!(form instanceof HTMLFormElement) || !form.classList.contains('setting-form') || !form.id) return;
  var fields = brightFields(form), snap = BRIGHT_SNAP[form.id];
  // The words kept on this device for this card go: they are saved now.
  var all = brightRead('rouh.brightUnsaved', {}), had = false;
  var fid = form.id;
  fields.forEach(function (/** @type {Element} */ f) { if (all[fid + '#' + f.id]) { delete all[fid + '#' + f.id]; had = true; } });
  if (had) brightWrite('rouh.brightUnsaved', all);
  var putLine = form.querySelector(':scope > .bright-unsaved');
  if (putLine) putLine.remove();
  if (BRIGHT_PUT[form.id] && brightOn('unsaved_kept')) brightUsed('unsaved_kept', 'saved', form.id);
  delete BRIGHT_PUT[form.id];
  delete BRIGHT_SNAP[form.id];
  if (BRIGHT_UNDOING === form.id) { BRIGHT_UNDOING = ''; return; }
  if (!brightOn('setting_undo') || !snap) return;
  var before = /** @type {Record<string, string>} */ ({}), changed = 0;
  fields.forEach(function (f) {
    var now = String(/** @type {HTMLInputElement} */ (f).value);
    if (snap[f.id] != null && snap[f.id] !== now) { before[f.id] = snap[f.id]; changed++; }
  });
  if (!changed) return;
  brightUndoOffer(form, before);
}, true);

/** Put it back, under a card just saved, for a minute. @param {HTMLFormElement} form @param {Record<string, string>} before */
function brightUndoOffer(form, before) {
  var line = brightLine(form, 'bright-undo');
  line.textContent = '';
  // The card says Saved itself: this line only offers the way back.
  line.appendChild(document.createTextNode('Changed your mind? '));
  var b = el("button", "bright-undo-btn", "Put it back");
  b.type = 'button';
  b.title = 'Save what was here before you changed it';
  line.appendChild(b);
  line.hidden = false;
  var gone = window.setTimeout(function () { line.hidden = true; }, 60000);
  b.addEventListener('click', function () {
    clearTimeout(gone);
    Object.keys(before).forEach(function (id) {
      var f = /** @type {HTMLInputElement | null} */ (document.getElementById(id));
      if (!f) return;
      f.value = before[id];
      f.dispatchEvent(new Event('input', { bubbles: true }));
      f.dispatchEvent(new Event('change', { bubbles: true }));
    });
    BRIGHT_UNDOING = form.id;
    brightUsed('setting_undo', 'put_back', form.id);
    line.textContent = 'Put back and saved: ' + Object.keys(before).map(function (id) {
      var label = form.querySelector('label[for="' + id + '"]');
      var called = label ? String(label.textContent || '').trim() : 'it';
      var f = /** @type {HTMLInputElement | HTMLSelectElement | null} */ (document.getElementById(id));
      var shown = f && f.tagName === 'SELECT' ? String((/** @type {HTMLSelectElement} */ (f)).selectedOptions[0]
        ? (/** @type {HTMLSelectElement} */ (f)).selectedOptions[0].textContent : before[id]) : before[id];
      return shown ? called + ' is \u201c' + shown + '\u201d again' : called + ' is empty again';
    }).join(', ') + '.';
    try { form.requestSubmit(); } catch (err) { BRIGHT_UNDOING = ''; }
    window.setTimeout(function () { line.hidden = true; }, 4000);
  });
}

/** Words typed in a card and not saved, put back when the card is seen again. */
function brightUnsaved() {
  if (!brightOn('unsaved_kept')) return;
  var all = brightRead('rouh.brightUnsaved', {}), dirty = false;
  Object.keys(all).forEach(function (key) {
    var entry = all[key], parts = key.split('#');
    if (Date.now() - Number(entry.at || 0) > 3 * 24 * BRIGHT_HOUR) { delete all[key]; dirty = true; return; }
    var form = document.getElementById(parts[0]);
    var f = /** @type {HTMLInputElement | null} */ (document.getElementById(parts[1] || ''));
    if (!(form instanceof HTMLFormElement) || !f || form.offsetParent === null || !brightField(f)) return;
    if (document.activeElement === f || f.value !== String(entry.base) || f.value === String(entry.v)) return;
    // What the card holds on the server, before the kept words go over it, is what Put it back returns to.
    if (!BRIGHT_SNAP[form.id]) {
      var snap = /** @type {Record<string, string>} */ ({});
      brightFields(form).forEach(function (g) { snap[g.id] = String(/** @type {HTMLInputElement} */ (g).value); });
      BRIGHT_SNAP[form.id] = snap;
    }
    f.value = String(entry.v);
    BRIGHT_PUT[form.id] = true;
    brightLine(form, 'bright-unsaved').textContent = 'What you typed here before is back. It is not saved yet: press Save to keep it.';
  });
  if (dirty) brightWrite('rouh.brightUnsaved', all);
}

/* keep_screen (Keep in a screen's head, its screens at the top of Search) was taken out on
   14 December 2026, rejected by the owner. What it kept on this device goes with it. screen_link
   (Link beside it, copying the screen's address) was taken out the same day, rejected too, and with
   it the bar of buttons in a screen's head that held them. */
try { localStorage.removeItem('rouh.brightKept'); } catch (err) { /* nothing kept */ }

/** The address of a screen without the chat that was open beside it. @param {string} p */
function brightBare(p) {
  return String(p || '').replace(/([?&])chat=[^&]*&?/, '$1').replace(/[?&]$/, '');
}

/** @param {string} text */
function brightCopyOld(text) {
  var box = document.createElement('textarea');
  box.value = text;
  box.setAttribute('readonly', '');
  box.style.position = 'fixed';
  box.style.opacity = '0';
  document.body.appendChild(box);
  box.select();
  var ok = false;
  try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
  box.remove();
  return ok;
}

/* recent_places in Search, before anything is typed. */

/** @param {any[]} chats */
function brightRows(chats) {
  var head = $('findHead'), rows = /** @type {any[]} */ ([]), seen = /** @type {Record<string, boolean>} */ ({});
  var here = brightBare(BRIGHT_AT.canvas);
  /** @param {any} k @param {string} from @param {string} snippet */
  function row(k, from, snippet) {
    return { type: 'place', id: k.p, title: k.n || k.p, label: '', snippet: snippet,
      at: k.at ? Math.round(k.at / 1000) : 0, url: k.p, open: { how: 'place', path: k.p, from: from },
      actions: ['open', 'tab'] };
  }
  var lately = [];
  if (brightOn('recent_places')) {
    lately = brightRead('rouh.brightPlaces', []).filter(function (/** @type {any} */ k) {
      // Two addresses of one screen (the Guide's front and its path) are one line, the newest.
      if (!k || !k.p) return false;
      var called = 'name:' + String(k.n || k.p);
      if (seen[k.p] || seen[called] || k.p === here) return false;
      seen[k.p] = true;
      seen[called] = true;
      return true;
    }).slice(0, 6).map(function (/** @type {any} */ k) { return row(k, 'recent_places', 'Opened lately'); });
  }
  if (head) head.textContent = rows.length || lately.length ? 'Latest chats and screens' : 'Latest chats';
  return rows.concat(chats.slice(0, 5), lately, chats.slice(5));
}

/** Search is told of the screens once both modules are there (either may be evaluated first). */
function brightSearchHook() {
  if (typeof FIND_MORE !== 'object' || !FIND_MORE || FIND_MORE.go) return;
  FIND_MORE.rows = function (chats) {
    if (!brightOn('recent_places')) return chats;
    return brightRows(chats);
  };
  FIND_MORE.go = function (row) {
    goToAddress(String(row.open.path));
    brightUsed(String(row.open.from), 'opened', row.title);
  };
}
try { brightSearchHook(); } catch (err) {}

/* go_keys: G then a letter goes to a screen.

   A letter typed into nothing goes into the chat's box (`type_anywhere`, app/first_steps.js), so the
   G is held back for a moment rather than typed: a letter of the list after it goes to that screen,
   and anything else (or nothing for a second and a half) types the G, and what followed it, into the
   box exactly as before. */
var BRIGHT_GO = { at: 0, timer: 0 };
/** @type {Record<string, [string, string]>} */
var BRIGHT_KEYS = {
  g: ['/guide/path', 'the Guide'], s: ['/anatomy', 'Settings'], t: ['/tasks', 'the task browser'],
  d: ['/decisions', 'Decisions'], h: ['/brief', 'Today'], c: ['', 'the chat box']
};

/** The held G, and what followed it, typed into the chat's box as type_anywhere would. @param {string} more */
function brightGoTyped(more) {
  if (BRIGHT_GO.timer) { clearTimeout(BRIGHT_GO.timer); BRIGHT_GO.timer = 0; }
  BRIGHT_GO.at = 0;
  if (!firstStepOn('type_anywhere')) return false;
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  if (!box || box.disabled || !box.getClientRects().length || !chatOnScreen()) return false;
  box.focus();
  box.value = box.value + 'g' + more;
  try { box.setSelectionRange(box.value.length, box.value.length); } catch (err) {}
  box.dispatchEvent(new Event('input', { bubbles: true }));
  growInput();
  return true;
}

document.addEventListener('keydown', function (e) {
  if (!brightOn('go_keys') || e.defaultPrevented || e.isComposing || e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
  var where = /** @type {Element | null} */ (document.activeElement);
  if (where && where !== document.body && where.closest && where.closest(
    'input, textarea, select, dialog, iframe, [contenteditable="true"], [contenteditable=""], [role="menu"], '
    + '[role="listbox"], .one-term-wrap, .web-screen, .menu')) return;
  if (document.querySelector('dialog[open], .menu:not([hidden])')) return;
  var k = String(e.key || '');
  var held = BRIGHT_GO.at && Date.now() - BRIGHT_GO.at < 1500;
  if (held && BRIGHT_KEYS[k.toLowerCase()] && !e.shiftKey) {
    if (BRIGHT_GO.timer) { clearTimeout(BRIGHT_GO.timer); BRIGHT_GO.timer = 0; }
    BRIGHT_GO.at = 0;
    e.preventDefault();
    var to = BRIGHT_KEYS[k.toLowerCase()];
    if (to[0]) goToAddress(to[0]);
    else {
      chatIsWanted();
      var box = $('input');
      if (box) box.focus();
    }
    brightUsed('go_keys', 'went', to[1]);
    return;
  }
  if (held) {
    // Not one of the list: the G was a word's first letter after all.
    if (k.length === 1 && brightGoTyped(k)) e.preventDefault();
    else brightGoTyped('');
    return;
  }
  if (k === 'g' && !e.shiftKey) {
    e.preventDefault();
    BRIGHT_GO.at = Date.now();
    BRIGHT_GO.timer = window.setTimeout(function () { BRIGHT_GO.timer = 0; if (BRIGHT_GO.at) brightGoTyped(''); }, 1500);
  }
}, true);

/* Every address the bar settles on. */
addrWhenShown(function (want, canvas, name) {
  if (!BRIGHT.on.length) return;
  try { brightSearchHook(); } catch (err) {}
  var first = !BRIGHT_BOOTED;
  BRIGHT_BOOTED = true;
  var changed = canvas !== BRIGHT_AT.canvas;
  BRIGHT_AT = { canvas: canvas, name: name, since: changed ? Date.now() : BRIGHT_AT.since };
  if (first && brightBack(canvas)) return;
  if (brightOn('canvas_back')) brightWrite('rouh.brightLast', { p: canvas, at: Date.now() });
  var bare = brightBare(canvas);
  if (bare && brightOn('recent_places')) {
    var places = brightRead('rouh.brightPlaces', []).filter(function (/** @type {any} */ k) { return k && k.p !== bare; });
    places.unshift({ p: bare, n: name || bare, at: Date.now() });
    brightWrite('rouh.brightPlaces', places.slice(0, 12));
  }
  if (changed) brightSpot(canvas);
  [600, 1500, 3000].forEach(function (ms) { window.setTimeout(brightUnsaved, ms); });
});

/* ---------- night 71: rouh/first_clear.py ----------

   Eight more genes for somebody's first hours, most of them from what testers tripped on: the
   floating buttons over a screen's last lines, a row that opened out of sight, words they did not
   know, a screen they could not find again in the menu. What they remember is kept in this
   device's browser (localStorage), never in the database, and every read and write is wrapped. */

/** @type {{on: string[]}} */
var CLEAR = (function () {
  try {
    var node = document.getElementById('rouhFirstClear');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function clearOn(name) { return CLEAR.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function clearUsed(name, event, detail) {
  gentleFetch('/api/first-clear', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** What is beside the chat now, as the bar last settled. */
var CLEAR_AT = { canvas: '', name: '', since: 0 };

/** The screen beside the chat that is in sight, if one is. @returns {HTMLElement | null} */
function clearLayer() {
  var layers = document.querySelectorAll('.canvas-layer');
  for (var i = 0; i < layers.length; i++) {
    var l = /** @type {HTMLElement} */ (layers[i]);
    if (l.offsetParent !== null && l.getClientRects().length) return l;
  }
  return null;
}

/** The parts of a screen that scroll. @param {HTMLElement} layer @returns {HTMLElement[]} */
function clearScrollers(layer) {
  var out = /** @type {HTMLElement[]} */ ([]);
  var all = [layer].concat(/** @type {HTMLElement[]} */ (Array.prototype.slice.call(layer.querySelectorAll('*'))));
  for (var i = 0; i < all.length && out.length < 6; i++) {
    var e = all[i];
    if (e.scrollHeight <= e.clientHeight + 4 || e.clientHeight < 120) continue;
    var oy = getComputedStyle(e).overflowY;
    if (oy === 'auto' || oy === 'scroll') out.push(e);
  }
  return out;
}

/* clear_bottom: nothing floats over a screen's last lines. */

/** How far the floating menu circle and the cost chip reach up into a scroller's bottom.
    @param {HTMLElement} sc */
function clearOverlap(sc) {
  var box = sc.getBoundingClientRect(), reach = 0;
  ['orbBox', 'orbCost'].forEach(function (id) {
    var f = $(id);
    if (!f || !f.getClientRects().length || getComputedStyle(f).visibility === 'hidden') return;
    var r = f.getBoundingClientRect();
    if (!r.width || !r.height) return;
    if (r.right <= box.left || r.left >= box.right || r.top >= box.bottom || r.bottom <= box.top) return;
    reach = Math.max(reach, box.bottom - r.top);
  });
  return reach > 0 ? Math.ceil(reach + 12) : 0;
}

/** Whether a scroller holds a bar stuck to its bottom. @param {HTMLElement} sc */
function clearStuckFoot(sc) {
  for (var i = 0; i < sc.children.length; i++) {
    var cs = getComputedStyle(sc.children[i]);
    if (cs.position === 'sticky' && cs.bottom !== 'auto') return true;
  }
  return false;
}

function clearRoom() {
  if (!clearOn('clear_bottom')) return;
  var layer = clearLayer();
  if (!layer) return;
  clearScrollers(layer).forEach(function (sc) {
    /* A scroller with a bar of its own stuck to its bottom (a Guide tip's Previous and Next) keeps its
       last lines clear by itself; padding it would lift that bar into the middle of the screen. */
    if (clearStuckFoot(sc)) {
      if (sc.dataset.clearPad !== undefined) { sc.style.paddingBottom = ''; delete sc.dataset.clearPad; }
      if (sc.dataset.clearRoom !== '0') sc.dataset.clearRoom = '0';
      return;
    }
    var had = sc.dataset.clearPad;
    if (had === undefined) {
      had = String(parseFloat(getComputedStyle(sc).paddingBottom) || 0);
      sc.dataset.clearPad = had;
    }
    var room = clearOverlap(sc);
    var want = Math.max(Number(had), room);
    var now = parseFloat(sc.style.paddingBottom || '') || Number(had);
    if (Math.abs(now - want) >= 2) sc.style.paddingBottom = want + 'px';
    if (sc.dataset.clearRoom !== String(room)) sc.dataset.clearRoom = String(room);
    if (!sc.dataset.clearHeard) {
      sc.dataset.clearHeard = '1';
      sc.addEventListener('scroll', function () {
        // The use: the last lines read where the floating buttons would have covered them.
        if (Number(sc.dataset.clearRoom || 0) <= 0 || CLEAR_ROOM_TOLD[CLEAR_AT.canvas]) return;
        if (sc.scrollTop + sc.clientHeight < sc.scrollHeight - 4) return;
        CLEAR_ROOM_TOLD[CLEAR_AT.canvas] = true;
        clearUsed('clear_bottom', 'read_end', CLEAR_AT.name || CLEAR_AT.canvas);
      }, { passive: true });
    }
  });
}
/** @type {Record<string, boolean>} */
var CLEAR_ROOM_TOLD = {};

/* opened_in_view: a part you open comes into view. */

/** The part opened, brought into sight in the scroller it is in, never past what was pressed to
    open it. @param {Element} part @param {Element} [pressed] */
function clearIntoView(part, pressed) {
  if (!clearOn('opened_in_view') || !(part instanceof HTMLElement)) return;
  var layer = part.closest('.canvas-layer');
  if (!layer) return;
  window.setTimeout(function () {
    var sc = /** @type {HTMLElement | null} */ (null);
    for (var p = part.parentElement; p && p !== layer.parentElement; p = p.parentElement) {
      if (p.scrollHeight > p.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(p).overflowY)) { sc = p; break; }
    }
    if (!sc) return;
    var view = sc.getBoundingClientRect(), r = part.getBoundingClientRect();
    var bottom = view.bottom - (Number(sc.dataset.clearRoom || 0) || clearOverlap(sc));
    if (r.bottom <= bottom - 4) return;
    // As far as shows the whole of it, and never so far that its own top goes out of sight.
    var by = Math.min(r.bottom - bottom + 16, r.top - view.top - 8);
    if (pressed && pressed.isConnected) by = Math.min(by, pressed.getBoundingClientRect().top - view.top - 8);
    if (by < 24) return;
    var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    sc.scrollBy({ top: by, behavior: still ? 'auto' : 'smooth' });
    clearUsed('opened_in_view', 'shown', CLEAR_AT.name || CLEAR_AT.canvas);
  }, 80);
}

/* A details drawn already open fires toggle too, as a page draws it (Synapse's Tune tab did, and
   was thrown thousands of pixels down): only one the person opened with its summary is brought
   into view. */
/** @type {{ at: Element | null, t: number }} */
var CLEAR_SUMMARY_PRESS = { at: null, t: 0 };
['click', 'keydown'].forEach(function (kind) {
  document.addEventListener(kind, function (e) {
    var s = e.target instanceof Element ? e.target.closest('summary') : null;
    if (s) CLEAR_SUMMARY_PRESS = { at: s.parentElement, t: Date.now() };
  }, true);
});
document.addEventListener('toggle', function (e) {
  var d = e.target;
  if (!(d instanceof HTMLDetailsElement) || !d.open) return;
  if (CLEAR_SUMMARY_PRESS.at !== d || Date.now() - CLEAR_SUMMARY_PRESS.t > 1000) return;
  clearIntoView(d);
}, true);

document.addEventListener('click', function (e) {
  if (!clearOn('opened_in_view')) return;
  var t = e.target instanceof Element ? e.target.closest('[aria-expanded]') : null;
  if (!t || !t.closest('.canvas-layer') || t.closest('.run-head, summary')) return;
  var pressed = t, layer = t.closest('.canvas-layer');
  var said = (pressed.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 40);
  window.setTimeout(function () {
    // A list drawn again on the press has a new button for the same row: found by its words.
    var b = pressed;
    if (!b.isConnected && layer) {
      var again = Array.prototype.filter.call(layer.querySelectorAll('[aria-expanded="true"]'), function (/** @type {Element} */ e) {
        return (e.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 40) === said;
      });
      if (!again.length) return;
      b = again[0];
    }
    if (b.getAttribute('aria-expanded') !== 'true') return;
    var id = b.getAttribute('aria-controls');
    var part = id ? document.getElementById(id) : null;
    clearIntoView(part || b.closest('li, tr, .card, section, [class*="row"]') || b, b);
  }, 150);
}, true);

/* plain_terms: words a newcomer may not know, explained where they are. */

/** @type {[RegExp, string, string][]} the word as it is found, its name, and its meaning */
var CLEAR_TERMS = [
  [/\bAPI keys?\b/i, 'API key', 'A long secret code that lets Rouh use a service on your account. Keep it private, like a password.'],
  [/\b(?:access |refresh )?tokens?\b/i, 'token', 'A secret code a service gives Rouh, so it can act for you without your password.'],
  [/\bOAuth\b/, 'OAuth', 'The usual way to let one app use another account for you: you sign in on the service\'s own page and press Allow.'],
  [/\bMCP\b/, 'MCP', 'A standard way of plugging tools into an AI assistant, so it can reach a service such as your files or a calendar.'],
  [/\bwebhooks?\b/i, 'webhook', 'An address a service calls by itself to tell Rouh that something happened, so Rouh need not keep asking.'],
  [/\bSynapse\b/, 'Synapse', 'Rouh\'s memory of your work: the mail, meetings, documents and chats it has read, so it can find them again.'],
  [/\bgenes?\b/i, 'gene', 'One of Rouh\'s abilities. Each can be turned on or off by itself, in Evolution.'],
  [/\bworktrees?\b/i, 'worktree', 'A separate copy of the code that one job works in, so two jobs never change the same files.'],
  [/\bcommits?\b/i, 'commit', 'A saved change to the code, with a note of what changed and why.'],
  [/\bdeploy(?:s|ed)?\b/i, 'deploy', 'Putting a new version of Rouh live, so it is the one people use.'],
  [/\brepository\b/i, 'repository', 'The folder of code and its whole history.'],
  [/\bLLMs?\b/, 'LLM', 'A large language model: the kind of AI that reads and writes text, such as Claude or GPT.'],
  [/\bheadless\b/i, 'headless', 'A browser running with no window on any screen, for work nobody watches.'],
  [/\bCLI\b/, 'CLI', 'A program used by typing commands rather than pressing buttons.'],
  [/\bSSH\b/, 'SSH', 'A safe way to reach another computer over the internet and run commands on it.'],
  [/\bDNS\b/, 'DNS', 'The internet\'s address book: it turns a name like example.com into the number of a computer.'],
  [/\b(?:2FA|two-factor)\b/i, 'two-factor', 'A second check when you sign in, such as a code sent to your phone.'],
  [/\bpasskeys?\b/i, 'passkey', 'A way to sign in with your face, your finger or your phone instead of a password.'],
  [/\bClockwork\b/, 'Clockwork (Schedule)', 'Rouh\'s list of jobs that run by themselves at set times.'],
  [/\b(?:CalDAV|CardDAV)\b/, 'CalDAV', 'The standard ways calendars (CalDAV) and contacts (CardDAV) are shared between apps, as iCloud does.'],
  [/\bIMAP\b/, 'IMAP', 'The standard way a mail app reads a mailbox.'],
  [/\bJSON\b/, 'JSON', 'Plain text laid out so that programs can read it: names and their values, in braces.'],
  [/\blocalhost\b|\b127\.0\.0\.1\b/, 'localhost', 'This same computer. Another device, such as your phone, cannot reach an address that says it.']
];

/** Where a word is never underlined: what is pressed or typed, code, and Rouh's own heads. */
var CLEAR_SKIP = 'a, button, input, textarea, select, option, label, summary, code, pre, kbd, samp, script, style, svg, '
  + '[contenteditable], .run-head, .clear-term, .clear-meaning, .steady-local, .steady-panel, .nt-card, .cm-editor, .ProseMirror, dialog, [role="button"], [role="menu"]';

function clearTerms() {
  if (!clearOn('plain_terms')) return;
  var layer = clearLayer();
  if (!layer) return;
  /** @type {Record<string, boolean>} */
  var done = {};
  Array.prototype.forEach.call(layer.querySelectorAll('.clear-term'), function (/** @type {HTMLElement} */ b) {
    done[b.dataset.term || ''] = true;
  });
  if (Object.keys(done).length >= CLEAR_TERMS.length) return;
  var walk = document.createTreeWalker(layer, NodeFilter.SHOW_TEXT);
  var texts = /** @type {Text[]} */ ([]);
  for (var n = walk.nextNode(); n && texts.length < 4000; n = walk.nextNode()) {
    var t = /** @type {Text} */ (n);
    if (!t.data || t.data.length < 3 || !t.parentElement || t.parentElement.closest(CLEAR_SKIP)) continue;
    texts.push(t);
  }
  var made = 0;
  for (var i = 0; i < texts.length && made < 12; i++) {
    var text = texts[i], parent = text.parentElement;
    if (!parent || !parent.getClientRects().length) continue;
    for (var k = 0; k < CLEAR_TERMS.length; k++) {
      var term = CLEAR_TERMS[k];
      if (done[term[1]]) continue;
      var m = term[0].exec(text.data);
      if (!m) continue;
      done[term[1]] = true;
      made++;
      var word = text.splitText(m.index);
      word.splitText(m[0].length);
      var b = el('button', 'clear-term', m[0]);
      b.type = 'button';
      b.dataset.term = term[1];
      b.setAttribute('aria-expanded', 'false');
      b.title = 'What "' + m[0] + '" means';
      word.replaceWith(b);
      break;
    }
  }
}

document.addEventListener('click', function (e) {
  var b = e.target instanceof Element ? e.target.closest('.clear-term') : null;
  if (!b || !(b instanceof HTMLElement)) return;
  e.preventDefault();
  e.stopPropagation();
  var open = b.getAttribute('aria-expanded') === 'true';
  var said = b.getAttribute('aria-controls') ? document.getElementById(b.getAttribute('aria-controls') || '') : null;
  if (open) {
    b.setAttribute('aria-expanded', 'false');
    if (said) said.remove();
    return;
  }
  var name = b.dataset.term || '';
  var meant = '';
  CLEAR_TERMS.forEach(function (t) { if (t[1] === name) meant = t[2]; });
  if (!meant) return;
  // A key or a token on a card about one service says which: "Here, for Google Gemini."
  if (name === 'API key' || name === 'token') {
    var card = b.closest('section, article, .card, [class*="card"], li, fieldset');
    for (var up = card; up && !up.classList.contains('canvas-layer'); up = up.parentElement) {
      var h = up.querySelector('h2, h3, h4');
      var hw = h ? (h.textContent || '').trim() : '';
      if (hw && hw.length <= 40 && !/keys?$/i.test(hw)) { meant += ' Here, the one for ' + hw + '.'; break; }
    }
  }
  var line = el('span', 'clear-meaning', meant);
  line.setAttribute('role', 'note');
  line.id = 'clearMeaning-' + name.replace(/\W+/g, '-');
  b.setAttribute('aria-controls', line.id);
  b.setAttribute('aria-expanded', 'true');
  // At the end of the paragraph or the item the word is in, so its sentence is never cut in two.
  var block = /** @type {Element | null} */ (b.parentElement);
  while (block && !/^(block|list-item|table-cell|flex|grid)$/.test(getComputedStyle(block).display)) block = block.parentElement;
  if (block && !block.classList.contains('canvas-layer')) block.appendChild(line);
  else b.after(line);
  clearUsed('plain_terms', 'meant', name);
}, true);

/* where_menu: where a screen is in the menu, over it. */

/** The last press in the menu, so a screen opened from it is not told where it is. */
var CLEAR_MENU_AT = 0;
document.addEventListener('pointerdown', function (e) {
  if (e.target instanceof Element && e.target.closest('#sbGo, #sbTabs')) CLEAR_MENU_AT = Date.now();
}, true);
document.addEventListener('keydown', function (e) {
  if (e.key === 'Enter' && document.activeElement && document.activeElement.closest('#sbGo')) CLEAR_MENU_AT = Date.now();
}, true);

/** The menu's row for an address, its group and the group's name. @param {string} path */
function clearMenuRow(path) {
  path = String(path || '').split('?')[0].split('#')[0].replace(/\/+$/, '');
  if (!path) return null;
  var rows = document.querySelectorAll('#sbGo [data-nav][href]'), best = null, len = 0;
  for (var i = 0; i < rows.length; i++) {
    var r = rows[i].getAttribute('href') || '';
    if (r && r !== '/' && (path === r || path.indexOf(r + '/') === 0) && r.length > len) { best = rows[i]; len = r.length; }
  }
  if (!best) return null;
  var panel = best.closest('[id^="navGroup-"]');
  var group = panel ? String(panel.id).slice('navGroup-'.length) : '';
  var tab = $('navTab-' + group);
  var gname = tab ? ((tab.querySelector('.sb-tab-name') || tab).textContent || '').trim() : '';
  var rname = ((best.querySelector('.sb-row-name') || best).textContent || '').trim();
  if (!group || !gname || !rname) return null;
  return { row: /** @type {HTMLElement} */ (best), group: group, gname: gname, rname: rname, href: best.getAttribute('href') || '' };
}

/** @param {string} href */
function clearMenuKnown(href) { return brightRead('rouh.clearMenuKnown', []).indexOf(href) >= 0; }

/** @param {string} href */
function clearMenuLearnt(href) {
  var known = brightRead('rouh.clearMenuKnown', []).filter(function (/** @type {string} */ h) { return h !== href; });
  known.unshift(href);
  brightWrite('rouh.clearMenuKnown', known.slice(0, 60));
}

/** @param {boolean} fromMenu */
function clearWhere(fromMenu) {
  var layer = clearLayer();
  Array.prototype.forEach.call(document.querySelectorAll('.clear-where'), function (/** @type {HTMLElement} */ w) {
    if (!layer || !layer.contains(w) || w.dataset.on !== CLEAR_AT.canvas) w.remove();
  });
  if (!clearOn('where_menu') || !layer || !CLEAR_AT.canvas) return;
  var head = layer.querySelector('.run-head');
  if (!head || layer.querySelector('.clear-where')) return;
  var found = clearMenuRow(CLEAR_AT.canvas);
  if (!found) return;
  if (fromMenu || Date.now() - CLEAR_MENU_AT < 2500) { clearMenuLearnt(found.href); return; }
  if (clearMenuKnown(found.href)) return;
  var line = el('div', 'clear-where');
  line.dataset.on = CLEAR_AT.canvas;
  var b = el('button', 'clear-where-btn');
  b.type = 'button';
  b.appendChild(gentleIcon('M4 6h16M4 12h16M4 18h16'));
  b.appendChild(el('span', '', 'In the menu: ' + found.gname + ', ' + found.rname));
  b.setAttribute('aria-label', 'Show where this screen is in the menu: ' + found.gname + ', ' + found.rname);
  b.title = 'Open the menu where this screen is, to find it there next time';
  var f = found;
  b.addEventListener('click', function () {
    var tab = $('navTab-' + f.group);
    if (tab) /** @type {HTMLElement} */ (tab).click();
    sbSet(true);
    window.setTimeout(function () {
      f.row.classList.add('clear-lit');
      try { f.row.scrollIntoView({ block: 'nearest' }); } catch (err) {}
      try { f.row.focus({ preventScroll: true }); } catch (err) {}
      window.setTimeout(function () { f.row.classList.remove('clear-lit'); }, 2400);
    }, 120);
    clearMenuLearnt(f.href);
    line.remove();
    clearUsed('where_menu', 'found', f.gname + ', ' + f.rname);
  });
  line.appendChild(b);
  head.after(line);
}

/* screen_back: back to the screen before. Since 17 December 2026 the screen before is the one Back
   goes to (the one history of the address, app/address.js, "Back and Forward"), and the press is that
   Back: one history, never a second trail of its own beside it. */

function clearBackBtn() {
  var layer = clearLayer();
  Array.prototype.forEach.call(document.querySelectorAll('.clear-back'), function (/** @type {HTMLElement} */ b) {
    if (!layer || !layer.contains(b) || b.dataset.on !== CLEAR_AT.canvas) b.remove();
  });
  if (!clearOn('screen_back') || !layer || !CLEAR_AT.canvas) return;
  var head = layer.querySelector('.run-head');
  if (!head || head.querySelector('.clear-back')) return;
  var before = navEntry(-1);
  if (!before || Date.now() - before.at > 30 * 60 * 1000) return;
  // Two addresses of one screen (the Guide's front and its path) are not a screen before.
  if (before.n && (before.n === CLEAR_AT.name || before.n === ((NAV.list[NAV.cur] || {}).n || ''))) return;
  // A screen with a Back of its own (Settings' way back to Anatomy) keeps only its own.
  var own = head.querySelector('.settings-back, [aria-label^="Back"]:not(.nav-btn)');
  if (own && /** @type {HTMLElement} */ (own).getClientRects().length) return;
  var b = el('button', 'clear-back');
  b.type = 'button';
  b.dataset.on = CLEAR_AT.canvas;
  b.appendChild(gentleIcon('M15 6l-6 6 6 6'));
  var name = String(before.n || 'the screen before').slice(0, 40);
  b.appendChild(el('span', 'clear-back-name', name));
  b.setAttribute('aria-label', 'Back to ' + name);
  b.title = 'Back to ' + name;
  var to = before;
  b.addEventListener('click', function () {
    // To the screen named, past any reference followed inside this one (`placeFrom`, app/address.js).
    var i = NAV.cur - 1;
    while (i >= 0 && NAV.list[i] && NAV.list[i] !== to) i--;
    if (navGo(i - NAV.cur)) clearUsed('screen_back', 'back', to.n || to.p);
  });
  head.insertBefore(b, head.firstChild);
}

/* swipe_close: pull a screen down to go back to the chat, on a phone. On a phone a screen is not
   closed by a cross (it has none there) but put aside for the chat by the button at the top right
   (#canvasToggle, "Back to the chat"), which keeps it open behind; the pull presses that. */

var CLEAR_PULL = { y: 0, x: 0, dy: 0, layer: /** @type {HTMLElement | null} */ (null), x_btn: /** @type {HTMLElement | null} */ (null) };

document.addEventListener('touchstart', function (e) {
  CLEAR_PULL.layer = null;
  if (!clearOn('swipe_close') || !narrow() || e.touches.length !== 1) return;
  var t = e.target instanceof Element ? e.target : null;
  var head = t ? t.closest('.canvas-layer .run-head') : null;
  if (!head || (t && t.closest('button, a, input, textarea, select, [contenteditable]'))) return;
  var x = /** @type {HTMLElement | null} */ (head.querySelector(':scope > .layer-x'));
  if (!x || !x.getClientRects().length) {
    var toggle = $('canvasToggle');
    x = toggle && toggle.getAttribute('aria-expanded') === 'true' && toggle.getClientRects().length ? /** @type {HTMLElement} */ (toggle) : null;
  }
  if (!x) return;
  CLEAR_PULL = { y: e.touches[0].clientY, x: e.touches[0].clientX, dy: 0,
    layer: /** @type {HTMLElement} */ (head.closest('.canvas-layer')), x_btn: x };
}, { passive: true, capture: true });

document.addEventListener('touchmove', function (e) {
  var layer = CLEAR_PULL.layer;
  if (!layer) return;
  var dy = e.touches[0].clientY - CLEAR_PULL.y, dx = Math.abs(e.touches[0].clientX - CLEAR_PULL.x);
  if (dx > 40 && dx > dy) { layer.style.transform = ''; CLEAR_PULL.layer = null; return; }
  CLEAR_PULL.dy = Math.max(0, dy);
  layer.style.transition = 'none';
  layer.style.transform = CLEAR_PULL.dy ? 'translateY(' + Math.round(CLEAR_PULL.dy * 0.5) + 'px)' : '';
}, { passive: true, capture: true });

function clearPullEnd() {
  var layer = CLEAR_PULL.layer, x = CLEAR_PULL.x_btn, dy = CLEAR_PULL.dy;
  CLEAR_PULL.layer = null;
  if (!layer) return;
  layer.style.transition = '';
  layer.style.transform = '';
  if (dy < 90 || !x) return;
  x.click();
  clearUsed('swipe_close', 'closed', CLEAR_AT.name || CLEAR_AT.canvas);
}
document.addEventListener('touchend', clearPullEnd, { passive: true, capture: true });
document.addEventListener('touchcancel', function () {
  if (CLEAR_PULL.layer) { CLEAR_PULL.layer.style.transform = ''; CLEAR_PULL.layer.style.transition = ''; }
  CLEAR_PULL.layer = null;
}, { passive: true, capture: true });

/* copy_error: copy what went wrong, for whoever helps you. */

/** An error said in plain words (`rouh/first_fond.py`, plain_errors) keeps its exact words here, by
    its plain title, so whoever helps is given those too. @type {Record<string, string>} */
var CLEAR_EXACT = {};
var CLEAR_WRAPPED = new WeakSet();
function clearExactHook() {
  var f = ON_WORDS.plain;
  if (!f || CLEAR_WRAPPED.has(f)) return;
  var plainer = f;
  /** @param {string} title @param {string} body */
  var wrapped = function (title, body) {
    var r = plainer(title, body);
    if (r && clearOn('copy_error')) CLEAR_EXACT[r.title] = String(title || '') + (body ? '\n' + body : '');
    return r;
  };
  CLEAR_WRAPPED.add(wrapped);
  ON_WORDS.plain = wrapped;
}
if (clearOn('copy_error')) [0, 1000, 4000].forEach(function (ms) { window.setTimeout(clearExactHook, ms); });

/** @param {HTMLElement} card */
function clearErrorText(card) {
  var title = ((card.querySelector('.nt-title') || {}).textContent || '').trim();
  var body = ((card.querySelector('.nt-body') || {}).textContent || '').trim();
  var when = card.querySelector('time');
  var at = when ? new Date(when.getAttribute('datetime') || '').toLocaleString() : new Date().toLocaleString();
  var rev = (($('verRev') || {}).textContent || '').trim();
  var lines = ['What went wrong in Rouh: ' + title];
  if (body) lines.push(body);
  if (CLEAR_EXACT[title] && body.indexOf(CLEAR_EXACT[title].split('\n')[0]) < 0) lines.push('Its exact words: ' + CLEAR_EXACT[title]);
  lines.push('Screen: ' + location.origin + location.pathname + (CLEAR_AT.name ? ' (' + CLEAR_AT.name + ')' : ''));
  lines.push('When: ' + at);
  if (rev) lines.push('Rouh version: ' + rev);
  lines.push('Browser: ' + String(navigator.userAgent || '').slice(0, 160));
  return lines.join('\n');
}

// Every error notice has Copy for help itself since 19 December 2026, under its Details (`errorFold` in
// app/notices.js, item 15 of task 197-09); this gene hears each copy.
if (clearOn('copy_error')) {
  ON_ERROR.copied = function (title) { clearUsed('copy_error', 'copied', String(title || '').slice(0, 80)); };
}

function clearErrors() {
  if (!clearOn('copy_error')) return;
  Array.prototype.forEach.call(document.querySelectorAll('.nt-card[data-tone="error"]'), function (/** @type {HTMLElement} */ card) {
    var main = card.querySelector('.nt-main');
    if (!main || main.querySelector('.clear-copy, .err-tech')) return;
    var b = el('button', 'clear-copy');
    b.type = 'button';
    b.appendChild(gentleIcon('M9 9h10v10H9z|M5 15V5h10'));
    var said = el('span', '', 'Copy for help');
    b.appendChild(said);
    b.title = 'Copy what went wrong, to paste into a message to whoever helps you with Rouh';
    b.addEventListener('click', function (e) {
      e.stopPropagation();
      var text = clearErrorText(card);
      /** @param {boolean} ok */
      function done(ok) {
        said.textContent = ok ? 'Copied: paste it into a message' : 'Not copied: your browser said no';
        if (ok) clearUsed('copy_error', 'copied', ((card.querySelector('.nt-title') || {}).textContent || '').slice(0, 80));
        window.setTimeout(function () { said.textContent = 'Copy for help'; }, 4000);
      }
      try {
        navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(brightCopyOld(text)); });
      } catch (err) { done(brightCopyOld(text)); }
    });
    b.addEventListener('pointerdown', function (e) { e.stopPropagation(); });
    main.appendChild(b);
  });
}

/* What the page does for them, as it changes. */

var CLEAR_TICK = 0;
function clearSoon() {
  if (CLEAR_TICK || !CLEAR.on.length) return;
  CLEAR_TICK = window.setTimeout(function () {
    CLEAR_TICK = 0;
    try { clearRoom(); } catch (err) {}
    try { clearTerms(); } catch (err) {}
    try { clearErrors(); } catch (err) {}
    try { clearWhere(false); } catch (err) {}
    try { clearBackBtn(); } catch (err) {}
  }, 250);
}

if (CLEAR.on.length && window.MutationObserver) {
  new MutationObserver(function (list) {
    for (var i = 0; i < list.length; i++) {
      var t = list[i].target;
      // Its own words, put in or taken out, are not a change to answer.
      if (t instanceof Element && t.closest('.clear-term, .clear-meaning, .clear-where, .clear-back, .clear-copy, #clearKept')) continue;
      clearSoon();
      return;
    }
  }).observe(document.body, { childList: true, subtree: true });
  window.addEventListener('resize', clearSoon);
}

addrWhenShown(function (want, canvas, name) {
  if (!CLEAR.on.length) return;
  var changed = canvas !== CLEAR_AT.canvas;
  CLEAR_AT = { canvas: canvas, name: name, since: changed ? Date.now() : CLEAR_AT.since };
  var fromMenu = Date.now() - CLEAR_MENU_AT < 2500;
  window.setTimeout(function () {
    try { clearWhere(fromMenu); } catch (err) {}
    try { clearBackBtn(); } catch (err) {}
    clearSoon();
  }, 120);
});

/* ---------- night 73: rouh/first_light.py ----------

   Eight genes that make Rouh lighter to use in somebody's first hours. The night before, the owner
   rejected a row of small buttons on every screen's head, so none of these draws a button: each
   works through what is already there (the scrolling, the title, a key, the notices, the phone's
   Share sheet, the installed icon). The Guide's part (guide_why) is in handholdingpage.js; the
   manifest and the share address are the server's. */

/** @type {{on: string[]}} */
var LIGHT = (function () {
  try {
    var node = document.getElementById('rouhFirstLight');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function lightOn(name) { return LIGHT.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function lightUsed(name, event, detail) {
  gentleFetch('/api/first-light', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** The name of the screen a node is on, for what is reported. @param {Element | null} node */
function lightScreen(node) {
  var layer = node ? node.closest('.canvas-layer') : null;
  var h = layer ? layer.querySelector('.run-heading h3') : null;
  return h ? String(h.textContent || '').trim() : (layer ? layer.id : '');
}

/** Once per screen and per page load, so a habit is counted, not every scroll. @type {Record<string, boolean>} */
var LIGHT_TOLD = {};

/* float_aside: the circle and the cost step aside while a screen is scrolled. */

var ASIDE = { last: /** @type {WeakMap<HTMLElement, number>} */ (new WeakMap()), down: 0 };

/** Away while a screen is scrolled down to be read; back when it is scrolled up, or at its top or its end,
    as a phone's own bars do (trial 1502: coming back the moment the scrolling stopped, it covered the
    words being read). @param {boolean} away */
function asideSet(away) { document.body.classList.toggle('light-aside', away); }

if (lightOn('float_aside')) {
  document.addEventListener('scroll', function (e) {
    var got = e.target;
    if (!(got instanceof HTMLElement) || !got.closest('.canvas-layer')) return;
    var t = got;
    var orb = $('orbBox');
    if (!orb || !orb.getClientRects().length) return;
    var was = ASIDE.last.has(t) ? Number(ASIDE.last.get(t)) : t.scrollTop;
    var at = t.scrollTop;
    ASIDE.last.set(t, at);
    var atTop = at <= 8, atEnd = at + t.clientHeight >= t.scrollHeight - 8;
    if (atTop || atEnd || at < was - 6) { asideSet(false); ASIDE.down = 0; return; }
    if (at > was) {
      asideSet(true);
      ASIDE.down += at - was;
      // The use: a screen read downwards past where the circle sat, with it out of the way.
      var name = lightScreen(t);
      if (ASIDE.down > 240 && !LIGHT_TOLD['aside:' + name]) {
        LIGHT_TOLD['aside:' + name] = true;
        lightUsed('float_aside', 'read_clear', name);
      }
    }
  }, { capture: true, passive: true });
  // Opening another screen, or the menu, brings them back.
  document.addEventListener('click', function (e) {
    var t = e.target instanceof Element ? e.target : null;
    if (t && !t.closest('.canvas-layer')) asideSet(false);
  }, true);
}

/* title_top: a press on a screen's title takes it back to its top. */

if (lightOn('title_top')) {
  document.body.classList.add('light-title-top');
  document.addEventListener('click', function (e) {
    var t = e.target instanceof Element ? e.target : null;
    var h = t ? t.closest('.canvas-layer .run-heading h3') : null;
    if (!h) return;
    var layer = /** @type {HTMLElement} */ (h.closest('.canvas-layer'));
    var all = [layer].concat(/** @type {HTMLElement[]} */ (Array.prototype.slice.call(layer.querySelectorAll('*'))));
    var went = 0;
    var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    all.forEach(function (sc) {
      if (sc.scrollTop <= 0 || sc.scrollHeight <= sc.clientHeight + 4) return;
      went = Math.max(went, sc.scrollTop);
      sc.scrollTo({ top: 0, behavior: still ? 'auto' : 'smooth' });
    });
    if (went > 40) lightUsed('title_top', 'top', lightScreen(layer));
  });
}

/* ctrl_enter_save: Ctrl+Enter (Cmd+Enter on a Mac) in a field of a screen presses its form's Save. */

/** The button that saves what a field is part of: its form's own, or the nearest Save around it.
    @param {HTMLElement} field @returns {HTMLElement | null} */
function lightSaveFor(field) {
  var usable = function (/** @type {Element} */ b) {
    var btn = /** @type {HTMLButtonElement} */ (b);
    return !btn.disabled && btn.getClientRects().length > 0 && getComputedStyle(btn).visibility !== 'hidden';
  };
  var saveWords = /^\s*(save|keep|update|done|add)\b/i;
  var form = field.closest('form');
  if (form) {
    // Its submit button first, then the one that says it saves; a button with no type is a submit
    // button too, but only counted when it is the only one.
    var sub = Array.prototype.filter.call(form.querySelectorAll('button[type="submit"], input[type="submit"]'), usable)[0];
    if (sub) return sub;
    var named = Array.prototype.filter.call(form.querySelectorAll('button'), function (/** @type {Element} */ b) {
      return usable(b) && saveWords.test(String(b.textContent || ''));
    });
    if (named.length === 1) return named[0];
    var bare = Array.prototype.filter.call(form.querySelectorAll('button:not([type])'), usable);
    if (bare.length === 1) return bare[0];
  }
  var layer = field.closest('.canvas-layer');
  for (var p = field.parentElement, i = 0; p && p !== layer && i < 7; p = p.parentElement, i++) {
    var found = Array.prototype.filter.call(p.querySelectorAll('button'), function (/** @type {Element} */ b) {
      return usable(b) && saveWords.test(String(b.textContent || '')) && !b.closest('.run-head');
    });
    if (found.length === 1) return found[0];
    if (found.length > 1) return null;   // two of them: which one is not this key's to guess
  }
  return null;
}

if (lightOn('ctrl_enter_save')) {
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.isComposing) return;
    var t = e.target;
    if (!(t instanceof HTMLElement) || !t.closest('.canvas-layer') || t.id === 'input') return;
    if (!t.matches('input, textarea, select, [contenteditable="true"]')) return;
    var save = lightSaveFor(t);
    if (!save) return;
    e.preventDefault();
    e.stopPropagation();
    save.click();
    lightUsed('ctrl_enter_save', 'saved', lightScreen(t) + ': ' + String(save.textContent || '').trim().slice(0, 30));
  }, true);
}

/* jobs_how: the Schedule opens with how Rouh's own jobs went the last time each ran. */

var JOBS_HOW = { asked: 0, line: /** @type {any} */ (null), shownFor: 0 };

function jobsHowDraw() {
  var view = $('remindersView');
  if (!view) return;
  var shown = view.offsetParent !== null && view.getClientRects().length > 0;
  var body = view.querySelector('.clock-body');
  var old = view.querySelector('.light-jobs');
  if (!shown || !body) { JOBS_HOW.shownFor = 0; return; }
  var now = Date.now();
  if (!JOBS_HOW.shownFor) {
    JOBS_HOW.shownFor = now;
    if (now - JOBS_HOW.asked > 60000) {
      JOBS_HOW.asked = now;
      gentleFetch('/api/first-light/jobs', { credentials: 'same-origin', cache: 'no-store' })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (got) {
          JOBS_HOW.line = got && got.line ? got.line : null;
          jobsHowPaint(view, /** @type {HTMLElement} */ (view.querySelector('.clock-body')));
          if (JOBS_HOW.line) lightUsed('jobs_how', 'seen', JOBS_HOW.line.failed + ' of ' + JOBS_HOW.line.all + ' did not work');
        }).catch(function () {});
      return;
    }
  }
  if (!old || old.parentElement !== body || body.firstElementChild !== old) jobsHowPaint(view, /** @type {HTMLElement} */ (body));
  else jobsHowRows(view);
}

/** Each of Rouh's own jobs on the Schedule says, on its row, how it went the last time. @param {HTMLElement} view */
function jobsHowRows(view) {
  var line = JOBS_HOW.line;
  if (!line || !Array.isArray(line.rows)) return;
  /** @type {Record<string, any>} */
  var by = {};
  line.rows.forEach(function (/** @type {any} */ r) { by[String(r.title)] = r; });
  view.querySelectorAll('.clock-row.r-server').forEach(function (row) {
    var what = row.querySelector('.clock-what');
    var main = row.querySelector('.clock-main');
    var got = what ? by[String(what.textContent || '').trim()] : null;
    var had = row.querySelector('.light-last');
    if (!got || !main) { if (had) had.remove(); return; }
    var cls = 'light-last' + (got.ok === true ? ' ok' : got.ok === false ? ' bad' : '');
    var words = 'Last time: ' + got.said;
    if (got.ok === null || got.ok === undefined) words = 'Not run yet';
    if (had && had.textContent === words && had.className === cls) return;
    if (had) had.remove();
    main.appendChild(el('p', cls, words));
  });
}

/** @param {HTMLElement} view @param {HTMLElement | null} body */
function jobsHowPaint(view, body) {
  var old = view.querySelector('.light-jobs');
  if (old) old.remove();
  var line = JOBS_HOW.line;
  if (!line || !body) return;
  var p = el('p', 'light-jobs' + (line.ok ? ' ok' : ' bad'));
  p.setAttribute('role', 'status');
  var mark = el('span', 'light-jobs-mark', line.ok ? '✓' : '!');
  mark.setAttribute('aria-hidden', 'true');
  p.append(mark, el('span', 'light-jobs-said', line.said));
  body.insertBefore(p, body.firstChild);
  jobsHowRows(view);
}

if (lightOn('jobs_how')) {
  window.setInterval(jobsHowDraw, 700);
}

/* share_into and icon_shortcuts: Rouh opened from the phone's Share sheet or from its own icon. */

(function () {
  var q;
  try { q = new URLSearchParams(window.location.search); } catch (err) { return; }
  var shared = q.get('shared');
  var fromIcon = q.get('from') === 'icon';
  if (!shared && !fromIcon) return;
  var where = window.location.pathname;
  // The address goes back to itself without what was handed in, so a reload does not hand it in again.
  try {
    q.delete('shared');
    if (fromIcon) q.delete('from');
    var rest = q.toString();
    window.history.replaceState(window.history.state, '', where + (rest ? '?' + rest : '') + window.location.hash);
  } catch (err) { /* the address stays as it came */ }
  if (fromIcon && lightOn('icon_shortcuts')) lightUsed('icon_shortcuts', 'opened', where);
  if (!shared || !lightOn('share_into')) return;
  var words = shared.slice(0, 4000);
  var tries = 0;
  var put = function () {
    // On a phone the chat is brought forward, over a screen that came back by itself, so the box is in sight.
    if (narrow()) { try { setPane('chat'); } catch (err) { /* the chat is where it is */ } }
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    if (!box || box.offsetParent === null) {
      if (++tries < 40) window.setTimeout(put, 150);
      return;
    }
    box.value = box.value ? box.value.replace(/\s*$/, '') + '\n' + words : words;
    box.dispatchEvent(new Event('input', { bubbles: true }));
    try { growInput(); } catch (err) { /* the box grows on its next key */ }
    box.focus();
    try { box.setSelectionRange(box.value.length, box.value.length); } catch (err) { /* a box may refuse */ }
    lightUsed('share_into', 'shared', /^https?:\/\//.test(words) ? 'an address' : words.length + ' letters');
  };
  window.setTimeout(put, 300);
}());

/* ---------- night 72: rouh/first_steady.py ----------

   Six more genes for somebody's first hours, from where testers stopped: a press that opened
   another tab and seemed to do nothing, a pasted key with a space round it, an address only this
   computer can open, a long screen with no way to its parts, and a menu they hunted through. Find on
   this screen and Text size, built the same night, were rejected by the owner and are not here.
   What they remember is kept in this device's browser (localStorage), never in the database, and
   every read and write is wrapped. */

/** @type {{on: string[]}} */
var STEADY = (function () {
  try {
    var node = document.getElementById('rouhFirstSteady');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** What is beside the chat now, as the bar last settled. */
var STEADY_HERE = { canvas: '', name: '' };

/** @param {string} name */
function steadyOn(name) { return STEADY.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} [detail] */
function steadyUsed(name, event, detail) {
  gentleFetch('/api/first-steady', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** The words a person reads for a host: "chatgpt.com", never "www.chatgpt.com". @param {string} href */
function steadySite(href) {
  try {
    var u = new URL(href, location.href);
    if (u.origin === location.origin) return 'this Rouh';
    return u.hostname.replace(/^www\./, '') || 'another site';
  } catch (err) { return 'another site'; }
}

/* new_tab_said: a press that opens another tab says so, where it was pressed. */

/** What was pressed last, and when: window.open is told what opened it. */
var STEADY_PRESS = { el: /** @type {Element | null} */ (null), at: 0 };
document.addEventListener('pointerdown', function (e) {
  if (e.target instanceof Element) STEADY_PRESS = { el: e.target, at: Date.now() };
}, true);
document.addEventListener('keydown', function (e) {
  if ((e.key === 'Enter' || e.key === ' ') && document.activeElement) STEADY_PRESS = { el: document.activeElement, at: Date.now() };
}, true);

/** @param {Element} by @param {string} href @param {boolean} blocked */
function steadyTabSaid(by, href, blocked) {
  if (!by.isConnected) return;
  var site = steadySite(href);
  // The link's own words, and the site, when they differ: "BotFather (t.me)".
  var named = buttonName(by).replace(/^@/, '').replace(/…$/, '');
  // A page of this Rouh is named by the link, not as "this Rouh", which has not gone anywhere.
  if (site === 'this Rouh' && named && !/^open$|new tab/i.test(named)) site = named;
  else if (named && named.length < 30 && named.toLowerCase().indexOf(site.toLowerCase()) < 0 && !/^open$|new tab/i.test(named)) site = named + ' (' + site + ')';
  if (blocked) {
    bubbleSay(by, 'Your browser stopped the new tab for ' + site + '. Press the same button again, or allow pop-ups for Rouh in your browser.', 'Not opened.');
  } else {
    bubbleSay(by, site + ' is open in a new tab, beside this one. Rouh stays here.', 'Opened in a new tab:');
  }
  steadyUsed('new_tab_said', 'told', (blocked ? 'blocked: ' : '') + site);
}

document.addEventListener('click', function (e) {
  if (!steadyOn('new_tab_said') || e.defaultPrevented && !(e.target instanceof Element && e.target.closest('a[target="_blank"]'))) return;
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button) return;
  var a = e.target instanceof Element ? /** @type {HTMLAnchorElement | null} */ (e.target.closest('a[href]')) : null;
  if (!a || a.target !== '_blank' || /^(mailto|tel|sms|javascript):/i.test(a.getAttribute('href') || '')) return;
  if (a.hasAttribute('download')) return;
  var href = a.href;
  // Said a moment later, once the browser has opened it (a page that took the press itself says its own).
  window.setTimeout(function () { if (!e.defaultPrevented) steadyTabSaid(a, href, false); }, 60);
}, false);

(function () {
  var open = window.open;
  if (typeof open !== 'function') return;
  /** @this {Window} */
  window.open = function (url) {
    var w = open.apply(window, /** @type {any} */ (arguments));
    try {
      var by = STEADY_PRESS.el;
      var name = arguments.length > 1 ? String(arguments[1] || '') : '';
      if (steadyOn('new_tab_said') && by && Date.now() - STEADY_PRESS.at < 1500 && url && name !== '_self'
          && !by.closest('.steady-panel, .ease-bubble')) {
        var target = by.closest('button, a, [role="button"]') || by;
        var href = String(url);
        window.setTimeout(function () { steadyTabSaid(target, href, !w); }, 60);
      }
    } catch (err) {}
    return w;
  };
}());

/* paste_trim: a pasted code or address loses the spaces around it. A key, a token, a code or an
   address copied from a mail or a web page often brings a space or a new line with it, which a
   one-line box on a screen keeps and a check then refuses. */

document.addEventListener('paste', function (e) {
  if (!steadyOn('paste_trim') || e.defaultPrevented) return;
  var box = e.target instanceof HTMLInputElement ? e.target : null;
  if (!box || !box.closest('.canvas-layer') || !/^(text|password|url|email|search|tel|)$/.test(box.type)) return;
  var got = e.clipboardData ? e.clipboardData.getData('text/plain') : '';
  if (!got) return;
  var clean = got.replace(/^[\s\u00a0\u200b\ufeff]+|[\s\u00a0\u200b\ufeff]+$/g, '');
  // Only what is one word with space around it: a sentence pasted keeps its own spaces inside.
  if (clean === got || !clean || /[\r\n]/.test(clean)) return;
  e.preventDefault();
  var from = box.selectionStart == null ? box.value.length : box.selectionStart;
  var to = box.selectionEnd == null ? box.value.length : box.selectionEnd;
  box.setRangeText(clean, from, to, 'end');
  box.dispatchEvent(new Event('input', { bubbles: true }));
  var said = (box.getAttribute('aria-label') || box.placeholder || box.name || 'a box').slice(0, 60);
  steadyUsed('paste_trim', 'trimmed', said + ': ' + (got.length - clean.length) + ' taken off');
}, true);

/* this_computer_only: an address only this computer can open says so, under it. */

var STEADY_LOCAL = /\b(?:https?:\/\/)?(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::\d+)?(?:\/[^\s<>"']*)?/i;

function steadyLocal() {
  if (!steadyOn('this_computer_only')) return;
  var layer = clearLayer();
  if (!layer) return;
  var said = layer.querySelectorAll('.steady-local').length;
  if (said >= 3) return;
  var walk = document.createTreeWalker(layer, NodeFilter.SHOW_TEXT);
  var seen = 0;
  for (var n = walk.nextNode(); n && seen < 6000 && said < 3; n = walk.nextNode()) {
    seen++;
    var t = /** @type {Text} */ (n);
    var parent = t.parentElement;
    if (!parent || !STEADY_LOCAL.test(t.data)) continue;
    if (parent.closest('.run-head, .steady-local, .clear-meaning, .steady-panel, script, style, textarea')) continue;
    if (!parent.getClientRects().length) continue;
    var block = /** @type {Element | null} */ (parent);
    while (block && block !== layer && !/^(block|list-item|table-cell|flex|grid)$/.test(getComputedStyle(block).display)) block = block.parentElement;
    if (!block || block === layer || block.querySelector('.steady-local') || (block.nextElementSibling && block.nextElementSibling.classList.contains('steady-local'))) continue;
    var line = el('div', 'steady-local');
    line.setAttribute('role', 'note');
    var say = el('span', 'steady-local-say', 'This address is this computer\'s own: it works in a browser on the computer Rouh runs on, and not from a phone, another computer or a service on the internet.');
    var why = el('button', 'steady-local-why', 'Why?');
    why.type = 'button';
    why.setAttribute('aria-expanded', 'false');
    var more = el('span', 'steady-local-more', ' localhost and 127.0.0.1 are names every computer gives itself. So do this step in a browser on the computer Rouh runs on. Rouh shows an address that works from anywhere once it has one of its own on the internet: ');
    var own = /** @type {HTMLAnchorElement} */ (el('a', 'steady-local-go', 'give Rouh an address of its own, in Your Rouh'));
    own.href = '/anatomy/your-rouh';
    own.addEventListener('click', function (ev) {
      if (ev.metaKey || ev.ctrlKey || ev.shiftKey) return;
      ev.preventDefault();
      goToAddress('/anatomy/your-rouh');
    });
    more.append(own, '.');
    more.hidden = true;
    why.addEventListener('click', function (ev) {
      ev.stopPropagation();
      var b = /** @type {HTMLElement} */ (ev.currentTarget);
      var m = /** @type {HTMLElement | null} */ (b.nextElementSibling);
      var open = b.getAttribute('aria-expanded') !== 'true';
      b.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (m) m.hidden = !open;
      if (open) steadyUsed('this_computer_only', 'why', STEADY_HERE.name || STEADY_HERE.canvas);
    });
    line.append(say, ' ', why, more);
    if (/^(LI|TD|TH)$/.test(block.tagName)) block.appendChild(line);
    else block.after(line);
    said++;
  }
}

/* quicker_way: the quicker way to a screen, said once. */

/** @param {string} canvas @returns {string} the letter after G, or '' */
function steadyKeyFor(canvas) {
  var bare = String(canvas || '').split('?')[0].replace(/\/+$/, '');
  var best = '', len = 0;
  Object.keys(BRIGHT_KEYS).forEach(function (k) {
    var p = BRIGHT_KEYS[k][0];
    if (p && bare === p && p.length > len) { best = k; len = p.length; }
  });
  return best;
}

/** The last time G was pressed outside a box, to tell a screen reached by the keys. */
var STEADY_G = 0;
document.addEventListener('keydown', function (e) {
  if (e.key !== 'g' || e.ctrlKey || e.metaKey || e.altKey) return;
  var where = document.activeElement;
  if (where && where !== document.body && where.closest && where.closest('input, textarea, select, [contenteditable="true"], [contenteditable=""]')) return;
  STEADY_G = Date.now();
}, true);

/** @param {boolean} fromMenu @param {boolean} changed */
function steadyQuicker(fromMenu, changed) {
  Array.prototype.forEach.call(document.querySelectorAll('.steady-quick'), function (/** @type {HTMLElement} */ q) {
    if (q.dataset.on !== STEADY_HERE.canvas) q.remove();
  });
  // While hold for help is on, the quicker way is in what holding a menu row says, and in ? then All keys.
  if (!steadyOn('quicker_way') || holdHelpLive() || !brightOn('go_keys') || !changed || narrow() || !STEADY_HERE.canvas) return;
  var k = steadyKeyFor(STEADY_HERE.canvas);
  if (!k) return;
  var told = brightRead('rouh.steadyQuick', {});
  if (Date.now() - STEADY_G < 2500 && told[k] && told[k].told && !told[k].took) {
    told[k].took = Date.now();
    brightWrite('rouh.steadyQuick', told);
    steadyUsed('quicker_way', 'took', 'G then ' + k.toUpperCase() + ': ' + BRIGHT_KEYS[k][1]);
    return;
  }
  if (!fromMenu) return;
  var it = told[k] || { menu: 0 };
  it.menu = (it.menu || 0) + 1;
  told[k] = it;
  brightWrite('rouh.steadyQuick', told);
  if (it.menu < 2 || it.told) return;
  var layer = clearLayer();
  var head = layer ? layer.querySelector('.run-head') : null;
  if (!head) return;
  it.told = Date.now();
  brightWrite('rouh.steadyQuick', told);
  var line = el('div', 'steady-quick');
  line.dataset.on = STEADY_HERE.canvas;
  line.setAttribute('role', 'note');
  var words = el('span', 'steady-quick-say');
  words.append('Quicker next time: press ', el('kbd', null, 'G'), ', then ', el('kbd', null, k.toUpperCase()), ', from anywhere outside a box.');
  var ok = el('button', 'steady-quick-ok', 'Got it');
  ok.type = 'button';
  ok.addEventListener('click', function () { line.remove(); });
  line.append(words, ok);
  var after = /** @type {Element} */ (layer && layer.querySelector('.clear-where') || head);
  after.after(line);
}

/* The head's own button: Contents (screen_parts), opening one small panel under the head. Find
   (find_on_screen) and Text size (screen_text_size) were beside it until the owner rejected them on
   14 December 2026. */

/** @param {HTMLElement} layer @returns {{h: HTMLElement, name: string, level: number}[]} */
function steadyHeadings(layer) {
  var out = /** @type {{h: HTMLElement, name: string, level: number}[]} */ ([]);
  Array.prototype.forEach.call(layer.querySelectorAll('h2, h3, h4'), function (/** @type {HTMLElement} */ h) {
    if (out.length >= 40 || h.closest('.run-head, .steady-panel, dialog, .clear-meaning, [hidden]') || !h.getClientRects().length) return;
    var lines = String(h.innerText || h.textContent || '').split('\n').map(function (s) { return s.trim(); }).filter(Boolean);
    if (!lines.length) return;
    var name = lines.length > 1 && lines[0].length <= 12 ? lines[0] + ': ' + lines[1] : lines[0];
    name = name.length > 64 ? name.slice(0, 64).replace(/\s+\S*$/, '') + '…' : name;
    out.push({ h: h, name: name, level: Number(h.tagName.slice(1)) });
  });
  return out;
}

function steadyPanelClose() {
  Array.prototype.forEach.call(document.querySelectorAll('.steady-panel'), function (/** @type {HTMLElement} */ p) { p.remove(); });
  Array.prototype.forEach.call(document.querySelectorAll('.steady-btn[aria-expanded="true"]'), function (/** @type {HTMLElement} */ b) {
    b.setAttribute('aria-expanded', 'false');
  });
}

/** @param {HTMLElement} btn @param {string} kind @returns {HTMLElement | null} */
function steadyPanelOpen(btn, kind) {
  var was = btn.getAttribute('aria-expanded') === 'true';
  steadyPanelClose();
  if (was) return null;
  var layer = /** @type {HTMLElement | null} */ (btn.closest('.canvas-layer'));
  var head = layer ? layer.querySelector('.run-head') : null;
  if (!layer || !head) return null;
  var p = el('div', 'steady-panel steady-panel-' + kind);
  p.id = 'steadyPanel';
  p.dataset.on = STEADY_HERE.canvas;
  btn.setAttribute('aria-expanded', 'true');
  btn.setAttribute('aria-controls', p.id);
  var after = /** @type {Element} */ (head);
  while (after.nextElementSibling && /\b(clear-where|steady-quick)\b/.test(after.nextElementSibling.className)) after = after.nextElementSibling;
  after.after(p);
  return p;
}

/** @param {string} cls @param {string} icon @param {string} word @param {string} label */
function steadyBtn(cls, icon, word, label) {
  var b = el('button', 'bright-btn steady-btn ' + cls);
  b.type = 'button';
  b.setAttribute('aria-expanded', 'false');
  b.setAttribute('aria-label', label);
  b.title = label;
  b.appendChild(gentleIcon(icon));
  b.appendChild(el('span', 'steady-said', word));
  return b;
}

function steadyHeads() {
  var heads = document.querySelectorAll('.canvas-layer .run-head');
  Array.prototype.forEach.call(heads, function (/** @type {HTMLElement} */ head) {
    var layer = /** @type {HTMLElement | null} */ (head.closest('.canvas-layer'));
    var x = head.querySelector(':scope > .layer-x');
    var bar = /** @type {HTMLElement | null} */ (head.querySelector(':scope > .steady-head'));
    var parts = layer && steadyOn('screen_parts')
      ? steadyHeadings(layer).length >= 3 || sureTip(layer) : false;
    if (!parts || !x || !layer || !layer.getClientRects().length) { if (bar) bar.hidden = true; return; }
    if (!bar) {
      bar = el('span', 'steady-head');
      if (steadyOn('screen_parts')) {
        var pb = steadyBtn('steady-parts', 'M4 6h10M4 12h16M4 18h12', 'Contents', 'The contents of this screen: go to one of its parts');
        pb.addEventListener('click', steadyPartsPress);
        bar.appendChild(pb);
      }
      head.insertBefore(bar, x);
    }
    // Always last before the close cross, so it stands in the same place on every screen.
    if (bar.nextElementSibling !== x) head.insertBefore(bar, x);
    bar.hidden = false;
    var pbn = /** @type {HTMLElement | null} */ (bar.querySelector('.steady-parts'));
    if (pbn) pbn.hidden = !parts;
  });
  var open = /** @type {HTMLElement | null} */ ($('steadyPanel'));
  if (open && (open.dataset.on !== STEADY_HERE.canvas || !open.closest('.canvas-layer') || !/** @type {HTMLElement} */ (open.closest('.canvas-layer')).getClientRects().length)) steadyPanelClose();
}

/* screen_parts: the parts of this screen, one press each. */

/** @param {Event} e */
function steadyPartsPress(e) {
  var btn = /** @type {HTMLElement} */ (e.currentTarget);
  var p = steadyPanelOpen(btn, 'parts');
  if (!p) return;
  var layer = /** @type {HTMLElement} */ (btn.closest('.canvas-layer'));
  var hs = steadyHeadings(layer);
  var top = Math.min.apply(null, hs.map(function (x) { return x.level; }));
  // A Guide tip with too few parts of its own still has its Contents, for the Guide's topics (contents_topics).
  if (hs.length) p.appendChild(el('p', 'steady-panel-head', 'The contents of ' + (STEADY_HERE.name || 'this screen').replace(/^.*\|\s*/, '') + ', ' + hs.length + ':'));
  var list = el('ul', 'steady-parts-list');
  hs.forEach(function (x) {
    var li = el('li');
    li.style.paddingLeft = ((x.level - top) * 14) + 'px';
    var b = el('button', 'steady-part', x.name);
    b.type = 'button';
    b.addEventListener('click', function () {
      steadyPanelClose();
      var still = /** @type {HTMLElement} */ (x.h);
      if (!still.isConnected) return;
      for (var d = still.closest('details:not([open])'); d; d = d.parentElement && d.parentElement.closest('details:not([open])')) /** @type {HTMLDetailsElement} */ (d).open = true;
      still.style.scrollMarginTop = '14px';
      still.scrollIntoView({ block: 'start', behavior: 'auto' });
      still.classList.add('steady-lit');
      window.setTimeout(function () { still.classList.remove('steady-lit'); }, 2000);
      if (!still.hasAttribute('tabindex')) still.setAttribute('tabindex', '-1');
      try { still.focus({ preventScroll: true }); } catch (err) {}
      steadyUsed('screen_parts', 'jumped', x.name);
    });
    li.appendChild(b);
    list.appendChild(li);
  });
  if (hs.length) p.appendChild(list);
  sureTopics(p, layer);
  var first = /** @type {HTMLElement | null} */ (p.querySelector('button.steady-part'));
  if (first) first.focus();
}

document.addEventListener('keydown', function (e) {
  if (e.key !== 'Escape' || e.defaultPrevented) return;
  var p = $('steadyPanel');
  if (!p) return;
  e.preventDefault();
  e.stopPropagation();
  var btn = /** @type {HTMLElement | null} */ (document.querySelector('.steady-btn[aria-expanded="true"]'));
  steadyPanelClose();
  if (btn) btn.focus();
}, true);

/* menu_type_find: type in the open menu to find a screen. While the menu is open over the page, or
   has the cursor, letters typed narrow it to the screens whose names have them; Enter opens the
   first, Escape (or emptying it) gives the menu back as it was. */

var STEADY_MENU = { q: '', at: 0 };

function steadyMenuIsOpen() {
  var go = $('sbGo');
  if (!go || !go.getClientRects().length) return false;
  var at = document.activeElement;
  if (at && at.closest && at.closest('#sbGo, #sbTabs, #steadyMenuHint, .sb-find')) return true;
  return !!SB.open && SB.size !== 'wide';
}

/** Every row of the menu, once each, with its group's name. */
function steadyMenuRows() {
  var out = /** @type {{a: HTMLAnchorElement, name: string, group: string}[]} */ ([]);
  var seen = /** @type {Record<string, boolean>} */ ({});
  Array.prototype.forEach.call(document.querySelectorAll('#sbGo [data-nav][href]'), function (/** @type {HTMLAnchorElement} */ a) {
    var href = a.getAttribute('href') || '';
    var name = ((a.querySelector('.sb-row-name') || a).textContent || '').replace(/\s+/g, ' ').trim();
    if (!href || !name || seen[href]) return;
    seen[href] = true;
    var panel = a.closest('[id^="navGroup-"]');
    var gid = panel ? String(panel.id).slice('navGroup-'.length) : '';
    var tab = gid ? $('navTab-' + gid) : null;
    var group = tab ? ((tab.querySelector('.sb-tab-name') || tab).textContent || '').trim() : '';
    out.push({ a: a, name: name, group: group });
  });
  return out;
}

function steadyMenuDraw() {
  var go = $('sbGo');
  var box = $('steadyMenuFind');
  if (!STEADY_MENU.q) { if (box) box.remove(); if (go) go.classList.remove('steady-menu-finding'); return; }
  if (!go) return;
  if (!box) {
    box = el('div', 'steady-menu-find');
    box.id = 'steadyMenuFind';
    var input = $('steadyMenuHint');
    // Under the box while it heads the column; on a phone the box is above the columns, so first.
    go.insertBefore(box, input && input.parentElement === go ? input.nextSibling : go.firstChild);
  }
  go.classList.add('steady-menu-finding');
  box.textContent = '';
  var q = STEADY_MENU.q.toLowerCase();
  // Its name, its group, and the words of its address, which keep a screen's older name (Tuning).
  var rows = steadyMenuRows().filter(function (r) {
    return (r.name + ' ' + r.group + ' ' + (r.a.getAttribute('href') || '').replace(/[\/_-]+/g, ' ')).toLowerCase().indexOf(q) >= 0
      || !!readyWordFor(r, q);
  });
  // And screens inside a row, or behind no row, found by their everyday words (find_everyday).
  rows = rows.concat(readyMoreRows(rows, q));
  rows.sort(function (a, b) {
    var ai = a.name.toLowerCase().indexOf(q), bi = b.name.toLowerCase().indexOf(q);
    return (ai < 0 ? 99 : ai) - (bi < 0 ? 99 : bi);
  });
  var head = el('p', 'steady-menu-q');
  head.setAttribute('role', 'status');
  head.append('Finding ', el('b', null, STEADY_MENU.q), rows.length ? ': ' + rows.length + (rows.length === 1 ? ' screen' : ' screens') + '. Enter opens the first.' : ': no screen has it. Change a letter, or Escape to see the whole menu.');
  box.appendChild(head);
  if (!rows.length) sureFindToGuide(box, STEADY_MENU.q);
  var list = el('ul', 'steady-menu-list');
  rows.slice(0, 10).forEach(function (r, i) {
    var li = el('li');
    var a = /** @type {HTMLAnchorElement} */ (el('a', 'sb-row sb-do steady-menu-row' + (i === 0 ? ' steady-menu-first' : '')));
    a.href = r.a.getAttribute('href') || '';
    a.appendChild(el('span', 'sb-row-name', r.name));
    if (r.group) a.appendChild(el('span', 'steady-menu-group', r.group));
    // Found by an everyday word rather than its name: which word (find_everyday, `rouh/first_ready.py`).
    var word = r.name.toLowerCase().indexOf(q) < 0 ? readyWordFor(r, q) : '';
    if (word) a.appendChild(el('span', 'ready-menu-word', 'for \u201c' + word + '\u201d'));
    a.addEventListener('click', function (e) {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
      e.preventDefault();
      if (word) readyUsed('find_everyday', 'opened', word + ' -> ' + r.name);
      steadyMenuGo(r);
    });
    li.appendChild(a);
    list.appendChild(li);
  });
  box.appendChild(list);
}

/** @param {{a: HTMLAnchorElement, name: string, group: string}} r */
function steadyMenuGo(r) {
  var href = r.a.getAttribute('href') || '';
  STEADY_MENU.q = '';
  steadyMenuDraw();
  // Opened from the menu, as a press on its row would be (where_menu, `rouh/first_clear.py`).
  CLEAR_MENU_AT = Date.now();
  if (SB.size !== 'wide') sbSet(false);
  goToAddress(href);
  steadyUsed('menu_type_find', 'opened', r.group + ', ' + r.name);
}

/** The box at the top of the open menu: what it holds is what the menu is narrowed by. */
function steadyMenuInput() {
  var hint = $('steadyMenuHint');
  return hint ? /** @type {HTMLInputElement | null} */ (hint.querySelector('input')) : null;
}

/** @param {string} v */
function steadyMenuSet(v) {
  STEADY_MENU.q = v.replace(/^\s+/, '').slice(0, 30);
  STEADY_MENU.at = Date.now();
  var box = steadyMenuInput();
  if (box && box.value !== v) box.value = STEADY_MENU.q;
  steadyMenuDraw();
}

/* First of all the page's keys (on the window, as it is caught): a letter typed while the menu is
   open and nothing else has the cursor goes into the menu's own box. */
window.addEventListener('keydown', function (e) {
  if (!steadyOn('menu_type_find') || e.defaultPrevented || e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return;
  var at = document.activeElement;
  if (at && at !== document.body && at.closest && at.closest('input, textarea, select, [contenteditable="true"], [contenteditable=""], dialog')) return;
  if (document.querySelector('dialog[open]')) return;
  if (!steadyMenuIsOpen()) { if (STEADY_MENU.q) steadyMenuSet(''); return; }
  var k = String(e.key || '');
  if (k === 'Enter' && STEADY_MENU.q && !(at && at.closest && at.closest('#steadyMenuFind a'))) {
    var first = /** @type {HTMLElement | null} */ (document.querySelector('#steadyMenuFind .steady-menu-first'));
    e.preventDefault(); e.stopImmediatePropagation();
    if (first) first.click();
    return;
  }
  if (k === 'Escape' && STEADY_MENU.q) { e.preventDefault(); e.stopImmediatePropagation(); steadyMenuSet(''); return; }
  if (k.length !== 1 || !/[\p{L}\p{N}]/u.test(k)) return;
  var box = steadyMenuInput();
  if (!box) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  box.focus();
  box.value = (box.value + k).slice(0, 30);
  steadyMenuSet(box.value);
}, true);

// The menu opened or shut by its button: whatever was typed into it before is gone.
document.addEventListener('click', function (e) {
  if (STEADY_MENU.q && e.target instanceof Element && e.target.closest('#orbBox, .layer-x')) steadyMenuSet('');
}, true);

/** A box at the top of the open menu, on a phone as on a computer: type part of a screen's name. */
function steadyMenuHint() {
  var go = $('sbGo');
  var hint = $('steadyMenuHint');
  if (!steadyOn('menu_type_find') || !go) {
    if (hint) hint.remove();
    return;
  }
  // On a phone the menu is a drawer of two columns, and the box would take room in the right one:
  // there it is one slim line across the whole drawer, straight under its top row (Petar,
  // 14 December 2026). On a computer it stays at the top of the column of links.
  var head = /** @type {HTMLElement | null} */ (document.querySelector('#tasksPanel > .sb-head'));
  var wide = !head || !(window.matchMedia && window.matchMedia('(max-width: 899px)').matches);
  if (hint && (wide ? (hint.parentElement === go && go.firstElementChild === hint)
                    : hint.previousElementSibling === head)) return;
  if (!hint) {
    hint = el('div', 'steady-menu-hint');
    hint.id = 'steadyMenuHint';
    hint.setAttribute('role', 'search');
    var label = el('label', 'steady-menu-label');
    label.appendChild(gentleIcon('M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4'));
    var box = /** @type {HTMLInputElement} */ (el('input', 'steady-menu-input'));
    box.type = 'search';
    box.placeholder = 'Find a screen';
    box.setAttribute('aria-label', 'Find a screen in the menu');
    box.autocomplete = 'off';
    box.spellcheck = false;
    box.enterKeyHint = 'go';
    box.addEventListener('input', function () { steadyMenuSet(box.value); });
    box.addEventListener('keydown', function (e) {
      if (e.isComposing) return;
      if (e.key === 'Enter') {
        e.preventDefault(); e.stopPropagation();
        var first = /** @type {HTMLElement | null} */ (document.querySelector('#steadyMenuFind .steady-menu-first'));
        if (first) first.click();
      } else if (e.key === 'Escape' && box.value) {
        e.preventDefault(); e.stopPropagation();
        steadyMenuSet(''); box.value = '';
      } else if (e.key === 'ArrowDown') {
        var row = /** @type {HTMLElement | null} */ (document.querySelector('#steadyMenuFind a'));
        if (row) { e.preventDefault(); row.focus(); }
      }
    });
    label.appendChild(box);
    hint.appendChild(label);
  }
  if (wide) go.insertBefore(hint, go.firstChild);
  else if (head) head.after(hint);
}

/* What the page does for them, as it changes. */

var STEADY_TICK = 0;
function steadySoon() {
  if (STEADY_TICK || !STEADY.on.length) return;
  STEADY_TICK = window.setTimeout(function () {
    STEADY_TICK = 0;
    try { steadyHeads(); } catch (err) {}
    try { steadyLocal(); } catch (err) {}
    try { steadyMenuHint(); } catch (err) {}
  }, 250);
}

if (STEADY.on.length && window.MutationObserver) {
  new MutationObserver(function (list) {
    for (var i = 0; i < list.length; i++) {
      var t = list[i].target;
      // Its own words, put in or taken out, are not a change to answer.
      if (t instanceof Element && t.closest('.steady-head, .steady-panel, .steady-local, .steady-quick, #steadyMenuFind, #steadyMenuHint, .ease-bubble')) continue;
      if (t instanceof Element && (t.id === 'sbGo' || t.id === 'tasksPanel') && Array.prototype.every.call(list[i].addedNodes, function (/** @type {Node} */ a) {
        return a instanceof Element && (a.id === 'steadyMenuHint' || a.id === 'steadyMenuFind');
      }) && Array.prototype.every.call(list[i].removedNodes, function (/** @type {Node} */ a) {
        return a instanceof Element && (a.id === 'steadyMenuHint' || a.id === 'steadyMenuFind');
      })) continue;
      steadySoon();
      return;
    }
  }).observe(document.body, { childList: true, subtree: true });
  window.addEventListener('resize', steadySoon);
}

addrWhenShown(function (want, canvas, name) {
  if (!STEADY.on.length) return;
  var changed = canvas !== STEADY_HERE.canvas;
  STEADY_HERE = { canvas: canvas, name: name };
  var fromMenu = Date.now() - CLEAR_MENU_AT < 2500;
  if (changed) steadyPanelClose();
  window.setTimeout(function () {
    try { steadyQuicker(fromMenu, changed); } catch (err) {}
    steadySoon();
  }, 160);
});


/* ---------- Night 76: a sure footing in the first hours (`rouh/first_sure.py`) ----------

   Told which are on in `#rouhFirstSure`; each use is told to the server (`POST /api/first-sure`).
   - earlier_when: "Everything above is from earlier." says when, in a calm grey.
   - unanswered_line: a message sent while chat is not set up says so under it, with Set up chat.
   - sending_said: a message held at Sending… for a while says why, and that it goes by itself.
   - find_to_guide: the menu's Find a screen with no screen for the words offers the Guide's tips.
   - contents_topics: Contents on a Guide tip lists the Guide's topics under the tip's parts.
   (guide_ask_unset and guide_screen_first are in handholdingpage.js, dot_hold in app/hold_help.js.) */

/** @type {{on: string[]}} */
var SURE = (function () {
  try {
    var node = document.getElementById('rouhFirstSure');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function sureOn(name) { return !!SURE && SURE.on.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] */
function sureUsed(name, event, detail) {
  gentleFetch('/api/first-sure', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* earlier_when */

var SURE_MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
  'November', 'December'];
var SURE_DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

/** When a message was, in plain words, from where the person is now. @param {number} sec @param {Date} [now] */
function sureWhen(sec, now) {
  var d = new Date(sec * 1000);
  var n = now || new Date();
  var hm = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
  var day = function (/** @type {Date} */ x) { return new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime(); };
  var back = Math.round((day(n) - day(d)) / 86400000);
  if (back <= 0) return 'earlier today, at ' + hm;
  if (back === 1) return 'yesterday at ' + hm;
  if (back < 7) return SURE_DAYS[d.getDay()] + ' at ' + hm;
  return d.getDate() + ' ' + SURE_MONTHS[d.getMonth()] + (d.getFullYear() !== n.getFullYear() ? ' ' + d.getFullYear() : '');
}

var SURE_SEEN = /** @type {Record<string, boolean>} */ ({});
function sureEarlier() {
  var t = $('transcript');
  if (!t || !sureOn('earlier_when')) return;
  Array.prototype.forEach.call(t.querySelectorAll('.turn-note.from-earlier:not([data-sure])'), function (/** @type {HTMLElement} */ note) {
    var turn = note.closest('.turn');
    var at = turn ? Number(turn.getAttribute('data-at')) : 0;
    note.setAttribute('data-sure', '');
    if (!at) return;
    var when = sureWhen(at);
    note.textContent = 'Everything above is from ' + when + '.';
    note.classList.add('sure-when');
    if (!SURE_SEEN[when]) { SURE_SEEN[when] = true; sureUsed('earlier_when', 'seen', when); }
  });
}

/* unanswered_line */

/** The setup note's own address for setting chat up. */
function sureSetupHref() {
  var go = $('chatSetupGo');
  return (go && go.getAttribute('href')) || '/anatomy/behaviour/models';
}

function sureUnanswered() {
  if (!sureOn('unanswered_line')) return;
  var t = $('transcript');
  if (!t) return;
  var turns = t.querySelectorAll('.turn.user');
  var turn = /** @type {HTMLElement | null} */ (turns.length ? turns[turns.length - 1] : null);
  if (!turn || turn.querySelector(':scope > .sure-unanswered')) return;
  var body = turn.querySelector('.turn-body');
  var words = String(body ? (/** @type {HTMLElement} */ (body)).innerText || body.textContent || '' : '').trim();
  var line = el('p', 'sure-unanswered');
  line.setAttribute('role', 'status');
  line.dataset.words = words.slice(0, 4000);
  line.appendChild(el('span', 'sure-unanswered-said', 'Rouh could not answer this: chat is not set up yet. '));
  var a = /** @type {HTMLAnchorElement} */ (el('a', 'sure-unanswered-go', 'Set up chat'));
  a.href = sureSetupHref();
  a.addEventListener('click', function (e) {
    sureUsed('unanswered_line', 'set_up', words.slice(0, 60));
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault();
    goToAddress(a.getAttribute('href') || '/anatomy/behaviour/models');
  });
  line.appendChild(a);
  var acts = turn.querySelector(':scope > .turn-acts');
  if (acts) turn.insertBefore(line, acts); else turn.appendChild(line);
}

/** Chat came to be set up (its note gone): the lines saying it was not are stale, and go. The card
    of what was asked before (`ask_again`, app/first_week.js) offers those words again. */
function sureSetUp() {
  var box = $('chatSetup');
  if (!box || !box.hidden) return;
  Array.prototype.forEach.call(document.querySelectorAll('#transcript .sure-unanswered'), function (/** @type {HTMLElement} */ line) { line.remove(); });
}

/* sending_said */

/** @type {{shown: HTMLElement[]}} */
var SURE_HELD = { shown: [] };
/** A message held at "Sending…" for a while says why, and that it goes by itself; once it went, counted. */
function sureSending() {
  var now = Date.now();
  Array.prototype.forEach.call(document.querySelectorAll('#transcript .turn.sending > .turn-sending'), function (/** @type {HTMLElement} */ said) {
    if (!said.dataset.sureFrom) { said.dataset.sureFrom = String(now); return; }
    if (said.hasAttribute('data-sure') || now - Number(said.dataset.sureFrom) < 8000) return;
    said.setAttribute('data-sure', '');
    said.classList.add('sure-sending');
    said.textContent = navigator.onLine === false
      ? 'Not sent yet: this device is offline. It goes by itself as soon as it is back online, and stays here until then.'
      : 'Not sent yet: Rouh is not connected right now. It goes by itself the moment it is, and stays here until then.';
    SURE_HELD.shown.push(said);
  });
  SURE_HELD.shown = SURE_HELD.shown.filter(function (said) {
    if (said.isConnected) return true;
    // Held no longer: it went, as the conversation came up (`earlyFlush`), or it came back into the box.
    var t = $('transcript');
    if (t && !t.querySelector('.turn.sending')) sureUsed('sending_said', 'waited', 'went after being told why');
    return false;
  });
}

if (sureOn('sending_said')) window.setInterval(sureSending, 1000);
/** Coming back to a chat whose last message had no answer, while chat is still not set up: the same
    line under it (trial 1654: "it had no 'not answered' mark" when found later, in its side chat). */
var SURE_LAST = { timer: 0 };
function sureUnansweredLast() {
  clearTimeout(SURE_LAST.timer);
  SURE_LAST.timer = window.setTimeout(function () {
    var box = $('chatSetup'), t = $('transcript');
    if (!box || box.hidden || !t) return;
    var turns = t.querySelectorAll('.turn');
    var last = /** @type {HTMLElement | null} */ (turns.length ? turns[turns.length - 1] : null);
    if (last && last.classList.contains('user') && !last.classList.contains('sending')) sureUnanswered();
  }, 300);
}
if (sureOn('unanswered_line')) {
  window.addEventListener('rouh:chat-setup', function () { window.setTimeout(sureUnanswered, 0); });
  var sureTr = $('transcript');
  if (sureTr && window.MutationObserver) new MutationObserver(sureUnansweredLast).observe(sureTr, { childList: true });
  sureUnansweredLast();
}
if (sureOn('unanswered_line') && window.MutationObserver) {
  var sureSetupBox = $('chatSetup');
  if (sureSetupBox) new MutationObserver(sureSetUp).observe(sureSetupBox, { attributes: true, attributeFilter: ['hidden'] });
}
if (sureOn('earlier_when') && window.MutationObserver) {
  var sureT = $('transcript');
  if (sureT) {
    new MutationObserver(function () { sureEarlier(); }).observe(sureT, { childList: true, subtree: true });
    sureEarlier();
  }
}

/* find_to_guide */

/** Under the menu's Find a screen that found no screen: the Guide's tips for the same words.
    @param {HTMLElement} box @param {string} q */
function sureFindToGuide(box, q) {
  if (!sureOn('find_to_guide') || !q || q.trim().length < 3) return;
  var p = el('p', 'sure-find-guide');
  var b = /** @type {HTMLButtonElement} */ (el('button', 'sure-find-guide-go', 'Search the Guide’s tips for “' + q.trim() + '”'));
  b.type = 'button';
  b.addEventListener('click', function () {
    var words = q.trim();
    try { sessionStorage.setItem('rouh.sure.guideFind', words); } catch (err) { /* private mode: the Guide opens without them */ }
    steadyMenuSet('');
    var box2 = steadyMenuInput();
    if (box2) box2.value = '';
    CLEAR_MENU_AT = Date.now();
    if (SB.size !== 'wide') sbSet(false);
    goToAddress('/guide');
    sureUsed('find_to_guide', 'searched', words.slice(0, 60));
  });
  p.appendChild(b);
  box.appendChild(p);
}

/* contents_topics */

/** Under a Guide tip's parts in Contents: the Guide's topics, each opening at its first tip not done.
    @param {HTMLElement} p @param {HTMLElement} layer */
/** A tip of the Guide, whose Contents lists the Guide's topics even when the tip has few parts (contents_topics). @param {HTMLElement} layer */
function sureTip(layer) {
  return sureOn('contents_topics') && !!window.RouhGuideTopics && !!layer.querySelector('.hh-lesson');
}

function sureTopics(p, layer) {
  var topics = /** @type {any} */ (window).RouhGuideTopics;
  if (!sureOn('contents_topics') || typeof topics !== 'function' || !layer.querySelector('.hh-lesson, [data-k="lesson"]')) return;
  var all = /** @type {{n: number, title: string, done: number, all: number, here: boolean, href: string}[]} */ ([]);
  try { all = topics() || []; } catch (err) { all = []; }
  if (!all.length) return;
  p.appendChild(el('p', 'steady-panel-head sure-topics-head', 'The Guide’s topics, ' + all.length + ':'));
  var list = el('ul', 'steady-parts-list sure-topics');
  all.forEach(function (x) {
    var li = el('li');
    var b = el('button', 'steady-part sure-topic' + (x.here ? ' here' : ''), 'Topic ' + x.n + ', ' + x.title);
    b.type = 'button';
    b.appendChild(el('span', 'sure-topic-done', x.here ? ' (this tip’s topic)' : ' · ' + x.done + ' of ' + x.all + ' done'));
    if (x.here) b.setAttribute('aria-current', 'true');
    b.addEventListener('click', function () {
      steadyPanelClose();
      goToAddress(x.href);
      sureUsed('contents_topics', 'jumped', 'Topic ' + x.n);
    });
    li.appendChild(b);
    list.appendChild(li);
  });
  p.appendChild(list);
}


/* ---------- Night 77: a ready start in the first hours (`rouh/first_ready.py`) ----------

   Told which are on in `#rouhFirstReady`; each use is told to the server (`POST /api/first-ready`).
   - date_pasted: a date pasted or dropped as text into a date box is put in it.
   - key_first: while chat is not set up, the Models page starts with the Providers card and one line.
   - cost_rise: when the day's cost goes up, the pill beside the circle says by how much, for a moment.
   - setup_fold: "Chat is not set up yet" folds to one line, and opens again, by its heading.
   - ask_setter: the same card copies the words to send whoever set up Rouh, with the page to open.
   - find_everyday: the menu's Find a screen also finds a screen by its everyday words (in steadyMenuDraw).
   - chat_arrows: the arrow keys, Home and End move through the Chats list.
   (words_name is the server's: a chat no model could name is named from the first words.) */

/** @type {{on: string[], words: Record<string, {name: string, words: string[]}>}} */
var READY = (function () {
  try {
    var node = document.getElementById('rouhFirstReady');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], words: got.words && typeof got.words === 'object' ? got.words : {} };
  } catch (err) { return { on: [], words: {} }; }
}());

/** @param {string} name */
function readyOn(name) { return !!READY && READY.on.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] */
function readyUsed(name, event, detail) {
  gentleFetch('/api/first-ready', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* find_everyday */

/** The first of a screen's everyday words that what was typed starts (three letters or more), or one it
    is inside (four or more), or "". @param {string[]} words @param {string} q */
function readyWordIn(words, q) {
  var want = String(q || '').trim().toLowerCase();
  if (!readyOn('find_everyday') || want.length < 3) return '';
  for (var i = 0; i < words.length; i++) if (words[i].indexOf(want) === 0) return words[i];
  for (var j = 0; j < words.length; j++) if (want.length >= 4 && words[j].indexOf(want) > 0) return words[j];
  return '';
}

/** The everyday word a row of the menu is found by for what was typed, or "".
    @param {{a: HTMLAnchorElement}} r @param {string} q */
function readyWordFor(r, q) {
  if (!readyOn('find_everyday')) return '';
  var href = (r.a.getAttribute('href') || '').split(/[?#]/)[0];
  var got = READY.words[href];
  return got ? readyWordIn(got.words || [], q) : '';
}

/** Screens that are not rows of the menu themselves (Models is inside Behaviour, Notifications behind the
    bell) but whose everyday words match what was typed, as rows of their own, under the row they are
    inside when there is one. @param {{a: HTMLAnchorElement, name: string, group: string}[]} rows @param {string} q */
function readyMoreRows(rows, q) {
  if (!readyOn('find_everyday')) return [];
  var have = rows.map(function (r) { return (r.a.getAttribute('href') || '').split(/[?#]/)[0]; });
  var all = steadyMenuRows();
  /** @type {{a: HTMLAnchorElement, name: string, group: string}[]} */
  var more = [];
  Object.keys(READY.words).forEach(function (route) {
    if (have.indexOf(route) >= 0) return;
    var got = READY.words[route];
    if (!got || !got.name || !readyWordIn(got.words || [], q)) return;
    if (all.some(function (r) { return (r.a.getAttribute('href') || '').split(/[?#]/)[0] === route; })) return;
    var a = /** @type {HTMLAnchorElement} */ (document.createElement('a'));
    a.setAttribute('href', route);
    var inside = all.filter(function (r) {
      var h = (r.a.getAttribute('href') || '').split(/[?#]/)[0];
      return h.length > 1 && route.indexOf(h + '/') === 0;
    }).sort(function (x, y) { return (y.a.getAttribute('href') || '').length - (x.a.getAttribute('href') || '').length; })[0];
    more.push({ a: a, name: got.name, group: inside ? inside.name : '' });
  });
  return more.slice(0, 5);
}

/* date_pasted */

var READY_MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];

/** A date written as text, as YYYY-MM-DD, or "": 18/12/2026, 18.12.26, 18-12-2026, 2026-12-18, 2026/12/18,
    18 Dec 2026, December 18, 2026, and a day and month alone (this year). Day before month, as in
    most of the world, unless the first number cannot be a day. @param {string} text */
function readyDate(text) {
  var t = String(text || '').trim().toLowerCase().replace(/(\d)(st|nd|rd|th)\b/g, '$1').replace(/,/g, ' ');
  var now = new Date();
  /** @param {number} y @param {number} m @param {number} d */
  var ok = function (y, m, d) {
    if (y < 100) y += 2000;
    var x = new Date(y, m - 1, d);
    if (x.getFullYear() !== y || x.getMonth() !== m - 1 || x.getDate() !== d) return '';
    return y + '-' + ('0' + m).slice(-2) + '-' + ('0' + d).slice(-2);
  };
  var g = /^(\d{4})[-\/.](\d{1,2})[-\/.](\d{1,2})$/.exec(t);
  if (g) return ok(+g[1], +g[2], +g[3]);
  g = /^(\d{1,2})[-\/.](\d{1,2})(?:[-\/.](\d{2}|\d{4}))?\.?$/.exec(t);
  if (g) {
    var a = +g[1], b = +g[2], y = g[3] ? +g[3] : now.getFullYear();
    return a > 12 ? ok(y, b, a) : (b > 12 ? ok(y, a, b) : ok(y, b, a));
  }
  /** @param {string} w */
  var month = function (w) { var i = READY_MONTHS.indexOf(w.slice(0, 3)); return i < 0 ? 0 : i + 1; };
  g = /^(\d{1,2})\s+([a-z]{3,})\.?(?:\s+(\d{4}))?$/.exec(t);
  if (g && month(g[2])) return ok(g[3] ? +g[3] : now.getFullYear(), month(g[2]), +g[1]);
  g = /^([a-z]{3,})\.?\s+(\d{1,2})(?:\s+(\d{4}))?$/.exec(t);
  if (g && month(g[1])) return ok(g[3] ? +g[3] : now.getFullYear(), month(g[1]), +g[2]);
  return '';
}

/** @param {Event} e @param {string} text */
function readyDateIn(e, text) {
  var box = e.target;
  if (!readyOn('date_pasted') || !(box instanceof HTMLInputElement) || box.type !== 'date' || box.disabled || box.readOnly) return;
  var day = readyDate(text);
  if (!day) return;
  if ((box.min && day < box.min) || (box.max && day > box.max)) return;
  e.preventDefault();
  box.value = day;
  box.dispatchEvent(new Event('input', { bubbles: true }));
  box.dispatchEvent(new Event('change', { bubbles: true }));
  readyUsed('date_pasted', 'pasted', String(text).trim().slice(0, 30) + ' -> ' + day);
}

document.addEventListener('paste', function (e) {
  var data = e.clipboardData;
  if (data) readyDateIn(e, data.getData('text/plain') || data.getData('text'));
}, true);
document.addEventListener('drop', function (e) {
  var data = e.dataTransfer;
  if (data) readyDateIn(e, data.getData('text/plain') || data.getData('text'));
}, true);

/* key_first */

/** Whether chat cannot answer yet: its own note is there (`#chatSetup`, hidden by chat_ready once it can). */
function readyChatUnset() {
  var box = $('chatSetup');
  return !!box && !box.hidden;
}

var READY_KEY_TOLD = false;
function readyKeyFirst() {
  var sec = /** @type {HTMLElement | null} */ (document.querySelector('.settings-section[data-section="models"]'));
  if (!sec) return;
  var mode = /** @type {HTMLElement | null} */ (sec.querySelector('section[aria-labelledby="modesHead"]'));
  var prov = /** @type {HTMLElement | null} */ (sec.querySelector('section[aria-labelledby="providersHead"]'));
  var line = $('readyKeyLine');
  var want = readyOn('key_first') && readyChatUnset();
  if (!mode || !prov) return;
  if (!want) {
    if (line) line.remove();
    if (prov.hasAttribute('data-ready-first')) {
      prov.removeAttribute('data-ready-first');
      prov.after(mode);
    }
    return;
  }
  if (!prov.hasAttribute('data-ready-first')) {
    prov.setAttribute('data-ready-first', '');
    mode.before(prov);
  }
  if (!line) {
    line = el('p', 'ready-key-line');
    line.id = 'readyKeyLine';
    line.append(el('b', null, 'To start chatting, one key is enough.'),
      document.createTextNode(' Chat is not set up yet: give Rouh the key of any one provider below, and chat works the moment it is saved. Nothing else on this page needs changing to start.'));
    var head = prov.querySelector('.models-head');
    if (head) head.after(line); else prov.prepend(line);
  }
  if (!sec.hidden && !READY_KEY_TOLD) {
    READY_KEY_TOLD = true;
    readyUsed('key_first', 'shown', 'Models, chat not set up');
  }
}

/* cost_rise */

var READY_COST = { last: /** @type {number | null} */ (null), timer: 0, busy: false };

/** "$1.70 today" as a number of dollars, or null. @param {string} text */
function readyDollars(text) {
  var m = /\$\s*([\d,]+(?:\.\d+)?)/.exec(String(text || ''));
  return m ? Number(m[1].replace(/,/g, '')) : null;
}

function readyCostSeen() {
  var says = $('orbCostSays'), pill = $('orbCost');
  if (!says || !pill || READY_COST.busy) return;
  // The page's own "$0.00 today", before the first reading, is no reading: counted as one, every
  // opening said the whole day's spending was "just now".
  if (!pill.hasAttribute('data-read')) return;
  var now = readyDollars(says.textContent || '');
  if (now == null) return;
  var was = READY_COST.last;
  READY_COST.last = now;
  if (!readyOn('cost_rise') || was == null || now - was < 0.005) return;
  var up = now - was;
  var mine = /** @type {HTMLElement | null} */ (pill.querySelector('.ready-cost-rise'));
  if (!mine) {
    mine = el('span', 'ready-cost-rise');
    mine.setAttribute('aria-hidden', 'true');
    pill.appendChild(mine);
  }
  READY_COST.busy = true;
  mine.textContent = '+$' + (up >= 0.1 ? up.toFixed(2) : up.toFixed(3).replace(/0$/, '')) + ' just now';
  pill.classList.add('ready-rising');
  READY_COST.busy = false;
  var live = $('readyCostLive');
  if (!live) {
    live = el('span', 'sr-only');
    live.id = 'readyCostLive';
    live.setAttribute('role', 'status');
    document.body.appendChild(live);
  }
  live.textContent = 'What Rouh just did cost ' + mine.textContent.replace(' just now', '') + '; ' + (says.textContent || '') + '.';
  window.clearTimeout(READY_COST.timer);
  READY_COST.timer = window.setTimeout(function () {
    pill.classList.remove('ready-rising');
  }, 6000);
  readyUsed('cost_rise', 'shown', mine.textContent);
}

/* setup_fold */

var READY_FOLD_KEY = 'rouh.setupFolded';
function readyFolded() { try { return localStorage.getItem(READY_FOLD_KEY) === '1'; } catch (err) { return false; } }

function readySetupFold() {
  var box = $('chatSetup'), head = $('chatSetupHead');
  if (!box || !head) return;
  if (!readyOn('setup_fold')) return;
  if (!head.querySelector('.ready-fold-btn')) {
    // The heading's words go into a real button, so Tab and a screen reader find it.
    var b = el('button', 'ready-fold-btn');
    b.type = 'button';
    b.setAttribute('aria-controls', 'chatSetup');
    var words = el('span', null, head.textContent || 'Chat is not set up yet');
    words.setAttribute('data-words', '');
    b.appendChild(words);
    head.textContent = '';
    head.appendChild(b);
    b.addEventListener('click', function () {
      var folded = !box.classList.contains('ready-folded');
      try { localStorage.setItem(READY_FOLD_KEY, folded ? '1' : '0'); } catch (err) { /* this visit only */ }
      readySetupPaint();
      if (folded) readyUsed('setup_fold', 'folded', 'Chat is not set up yet');
    });
  }
  readySetupPaint();
}

function readySetupPaint() {
  var box = $('chatSetup');
  var b = box ? box.querySelector('.ready-fold-btn') : null;
  if (!box || !b) return;
  var folded = readyOn('setup_fold') && readyFolded();
  box.classList.toggle('ready-folded', folded);
  b.setAttribute('aria-expanded', folded ? 'false' : 'true');
  b.title = folded ? 'Show what this means' : 'Fold this to one line';
}

/* ask_setter */

function readyAskSetter() {
  var box = $('chatSetup'), cost = $('chatSetupCost'), go = /** @type {HTMLAnchorElement | null} */ ($('chatSetupGo'));
  if (!box || !cost || !go || !readyOn('ask_setter') || $('readyAskSetter')) return;
  var wrap = el('div', 'ready-ask-setter');
  wrap.id = 'readyAskSetter';
  var b = el('button', 'ready-ask-btn', 'Copy a message to send them');
  b.type = 'button';
  var said = el('span', 'ready-ask-said');
  said.setAttribute('role', 'status');
  // The words themselves, shown once copied, so the person reads what goes out in their name before they paste it.
  var shown = el('blockquote', 'ready-ask-words');
  shown.hidden = true;
  wrap.append(b, said, shown);
  cost.after(wrap);
  var nav = /** @type {Navigator & {share?: (d: {text: string}) => Promise<void>}} */ (navigator);
  var phone = typeof nav.share === 'function' && window.matchMedia('(pointer: coarse)').matches;
  /** @returns {{url: string, words: string}} */
  var message = function () {
    var url = new URL(go.getAttribute('href') || '/', location.origin).href;
    var name = (document.querySelector('.rouh-name') || {}).textContent || 'my Rouh';
    return { url: url, words: 'Hi, could you set up chat on ' + String(name).trim() + ' for me? It needs one AI key, '
      + 'on this page: ' + url + ' It says "Chat is not set up yet" and I cannot ask it anything until it is. Thank you!' };
  };
  b.addEventListener('click', function () {
    var m = message();
    shown.textContent = m.words;
    shown.hidden = false;
    var done = function () {
      said.textContent = 'This is what you paste to them, in any app.';
      b.textContent = 'Copied';
      b.classList.add('is-done');
      setTimeout(function () { b.textContent = 'Copy a message to send them'; b.classList.remove('is-done'); }, 4000);
      readyUsed('ask_setter', 'copied', m.url);
    };
    var fallback = function () {
      var range = document.createRange();
      range.selectNodeContents(shown);
      var sel = window.getSelection();
      if (sel) { sel.removeAllRanges(); sel.addRange(range); }
      var ok = false;
      try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
      if (ok) done(); else said.textContent = 'Select the words below and copy them.';
    };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(m.words).then(done, fallback);
    else fallback();
  });
  if (phone && nav.share) {
    // On a phone, the phone's own Send to: pick the person and the app in one go.
    var send = el('button', 'ready-ask-btn ready-ask-send', 'Send it with…');
    send.type = 'button';
    b.after(send);
    send.addEventListener('click', function () {
      var m = message();
      shown.textContent = m.words;
      shown.hidden = false;
      if (!nav.share) return;
      nav.share({ text: m.words }).then(function () { readyUsed('ask_setter', 'copied', 'shared ' + m.url); }, function () { /* closed */ });
    });
  }
}

/* chat_arrows */

var READY_ARROWS_TOLD = 0;
document.addEventListener('keydown', function (e) {
  if (!readyOn('chat_arrows') || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
  var k = e.key;
  if (k !== 'ArrowDown' && k !== 'ArrowUp' && k !== 'Home' && k !== 'End') return;
  var at = document.activeElement;
  if (!(at instanceof HTMLElement) || !at.closest('#chomeList') || !at.closest('.chm-card')) return;
  var rows = /** @type {HTMLElement[]} */ (Array.prototype.filter.call(document.querySelectorAll('#chomeList .chm-card > .chm-row'),
    function (/** @type {HTMLElement} */ r) { return r.getClientRects().length > 0; }));
  if (!rows.length) return;
  var card = at.closest('.chm-card');
  var i = rows.findIndex(function (r) { return r.parentElement === card; });
  var next = k === 'Home' ? 0 : k === 'End' ? rows.length - 1 : Math.max(0, Math.min(rows.length - 1, i + (k === 'ArrowDown' ? 1 : -1)));
  if (i >= 0 && next === i) return;
  e.preventDefault();
  rows[next].focus();
  rows[next].scrollIntoView({ block: 'nearest' });
  if (Date.now() - READY_ARROWS_TOLD > 60000) {
    READY_ARROWS_TOLD = Date.now();
    readyUsed('chat_arrows', 'moved', k);
  }
}, true);

/* What the page does for them, as it changes. */

if (READY.on.length) {
  var readyTick = 0;
  var readySoon = function () {
    if (readyTick) return;
    readyTick = window.setTimeout(function () {
      readyTick = 0;
      try { readyKeyFirst(); } catch (err) {}
      try { readySetupFold(); } catch (err) {}
      try { readyAskSetter(); } catch (err) {}
    }, 200);
  };
  readySoon();
  var readySetupBox = $('chatSetup');
  if (readySetupBox && window.MutationObserver) {
    new MutationObserver(readySoon).observe(readySetupBox, { attributes: true, attributeFilter: ['hidden'] });
  }
  var readyModels = document.querySelector('.settings-section[data-section="models"]');
  if (readyModels && window.MutationObserver) {
    new MutationObserver(readySoon).observe(readyModels, { attributes: true, attributeFilter: ['hidden'] });
  }
  var readyCost = $('orbCostSays');
  if (readyCost && window.MutationObserver) {
    readyCostSeen();
    new MutationObserver(function () { try { readyCostSeen(); } catch (err) {} })
      .observe(readyCost, { childList: true, characterData: true, subtree: true });
  }
}


/* ---------- Night 78: plain going in the first hours (`rouh/first_plain.py`) ----------

   Told which are on in `#rouhFirstPlain`; each use is told to the server (`POST /api/first-plain`).
   - search_everyday: Search's hint says it finds screens too; a screen found by an everyday word is
     counted when it is opened (the finding is the server's, `searching.gene_lines`).
   - page_wait: the "Loading…" where a page will be counts the seconds, then offers Try again.
   - key_seen: under a key the Models page refused, what was pasted (`plainKeyRefused`, from app/runs.js).
   - key_what: "What is a key?" under the setup card's line about cost, answered in one line.
   - key_show: Show and Hide beside a key box on the Models page (`plainKeyBox`, from app/runs.js).
   - chats_type: a letter typed on a chat of the Chats list opens Search with it.
   - my_jumps: Alt+Up and Alt+Down move the chat to your previous and next message.
   (guide_everyday is the Guide's own, in handholdingpage.js.) */

/** @type {{on: string[]}} */
var PLAINX = (function () {
  try {
    var node = document.getElementById('rouhFirstPlain');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function plainOn(name) { return !!PLAINX && PLAINX.on.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] */
function plainUsed(name, event, detail) {
  gentleFetch('/api/first-plain', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* search_everyday */

if (plainOn('search_everyday')) {
  var plainFindBox = /** @type {HTMLInputElement | null} */ ($('findInput'));
  // The hint says a screen can be found too (problem 24411), short enough for a phone's width.
  if (plainFindBox) plainFindBox.placeholder = 'Search chats, tasks, files, or a screen';
  // Once every module has run: app/search.js is evaluated after this one.
  window.setTimeout(function () {
    try { FIND_MORE.everyday = function (id, word) { plainUsed('search_everyday', 'opened', word + ' -> ' + id); }; } catch (err) { /* no Search here */ }
  }, 0);
}

/* page_wait */

var PLAIN_WAIT = { line: /** @type {HTMLElement | null} */ (null), since: 0, timer: 0 };

function plainWaitStop() {
  window.clearInterval(PLAIN_WAIT.timer);
  PLAIN_WAIT.timer = 0;
  PLAIN_WAIT.line = null;
  var mine = document.querySelector('#tasksBody > .plain-wait');
  if (mine) mine.remove();
}

function plainWaitTick() {
  var body = $('tasksBody');
  var line = body ? /** @type {HTMLElement | null} */ (body.querySelector(':scope > .tasks-wait')) : null;
  if (!body || !line || !body.classList.contains('loading')) { plainWaitStop(); return; }
  if (line !== PLAIN_WAIT.line) {
    // A new page asked for: its own count, from now.
    var old = body.querySelector(':scope > .plain-wait');
    if (old) old.remove();
    PLAIN_WAIT.line = line;
    PLAIN_WAIT.since = Date.now();
  }
  var secs = Math.floor((Date.now() - PLAIN_WAIT.since) / 1000);
  if (secs < 4) return;
  var mine = /** @type {HTMLElement | null} */ (body.querySelector(':scope > .plain-wait'));
  if (!mine) {
    mine = el('div', 'plain-wait');
    var said = el('p', 'plain-wait-said');
    said.setAttribute('role', 'status');
    mine.appendChild(said);
    body.appendChild(mine);
  }
  var long = secs >= 12;
  var words = long ? 'Still loading after ' + secs + ' seconds, longer than usual.' : 'Still loading, ' + secs + ' seconds so far.';
  var saidEl = /** @type {HTMLElement} */ (mine.querySelector('.plain-wait-said'));
  if (saidEl.textContent !== words) saidEl.textContent = words;
  if (long && !mine.querySelector('.plain-wait-again')) {
    var again = el('button', 'ctl small plain-wait-again', 'Try again');
    again.type = 'button';
    again.addEventListener('click', function () {
      var at = CANVAS.at;
      plainUsed('page_wait', 'retried', String(at || '').slice(-80) + ' after ' + Math.floor((Date.now() - PLAIN_WAIT.since) / 1000) + ' s');
      plainWaitStop();
      if (at) canvasLoad(at);
    });
    mine.appendChild(again);
  }
}

function plainWaitWatch() {
  var body = $('tasksBody');
  if (!body || !plainOn('page_wait') || !window.MutationObserver) return;
  new MutationObserver(function () {
    if (body.classList.contains('loading') && body.querySelector(':scope > .tasks-wait')) {
      if (!PLAIN_WAIT.timer) { PLAIN_WAIT.timer = window.setInterval(plainWaitTick, 1000); }
      plainWaitTick();
    } else if (PLAIN_WAIT.timer) plainWaitStop();
  }).observe(body, { attributes: true, attributeFilter: ['class'], childList: true });
}
plainWaitWatch();

/* key_seen */

/** How long a whole key of each company usually is, by its name as the Models page says it. */
var PLAIN_KEY_LONG = /** @type {Record<string, string>} */ ({ openai: 'about 160', anthropic: 'about 108', google: '39' });

/** Under a key the Models page refused: how many characters were pasted, and how it starts and ends,
    worked out here from the box (the key never leaves it for this); and, for a key its company does not
    know, that a new one can take a minute. @param {HTMLElement} said @param {HTMLInputElement} input
    @param {string} name @param {string} why */
function plainKeyRefused(said, input, name, why) {
  var row = said.parentNode;
  var old = row ? row.querySelector('.plain-key-seen') : null;
  if (old) old.remove();
  if (!plainOn('key_seen')) return;
  var key = String(input.value || '').trim();
  if (!key) return;
  var n = key.length;
  var ends = n >= 16 ? key.slice(0, 4) + '…' + key.slice(-4) : key.slice(0, Math.min(4, Math.max(1, n - 4))) + '…';
  var words = 'You pasted ' + n + (n === 1 ? ' character' : ' characters') + ', ' + ends + '.';
  var whole = PLAIN_KEY_LONG[String(name || '').toLowerCase()];
  if (/only part of a key/i.test(why) && whole) words += ' A whole ' + name + ' key is ' + whole + ' characters long.';
  else if (/know this key/i.test(why)) words += ' A key made in the last minute can take a minute to start working: wait a moment, then press Save again.';
  var line = el('p', 'plain-key-seen', words);
  said.after(line);
  plainUsed('key_seen', 'shown', name + ': ' + n + ' characters');
}

/* key_show */

/** Show and Hide beside a key box. @param {HTMLElement} form @param {HTMLInputElement} input @param {string} id */
function plainKeyBox(form, input, id) {
  if (!plainOn('key_show') || form.querySelector('.plain-key-show')) return;
  var b = el('button', 'plain-key-show', 'Show');
  b.type = 'button';
  b.setAttribute('aria-pressed', 'false');
  b.setAttribute('aria-label', 'Show the key in the box');
  var hide = function () {
    input.type = 'password';
    b.textContent = 'Show';
    b.setAttribute('aria-pressed', 'false');
    b.setAttribute('aria-label', 'Show the key in the box');
  };
  b.addEventListener('click', function () {
    if (input.type === 'password') {
      input.type = 'text';
      b.textContent = 'Hide';
      b.setAttribute('aria-pressed', 'true');
      b.setAttribute('aria-label', 'Hide the key in the box');
      if (input.value) plainUsed('key_show', 'shown', id + ', ' + input.value.trim().length + ' characters');
    } else hide();
    input.focus();
  });
  // A key sent to be saved goes back to dots, whatever the answer.
  form.addEventListener('submit', hide);
  input.after(b);
}

/* key_what */

function plainKeyWhat() {
  var cost = $('chatSetupCost');
  if (!cost || !plainOn('key_what') || $('plainKeyWhat')) return;
  // Inside the line about cost, at its end, so the answer sits under the word it explains, whatever the
  // card adds after that line.
  var b = el('button', 'plain-key-what-btn', 'What is a key?');
  b.type = 'button';
  b.id = 'plainKeyWhat';
  b.setAttribute('aria-expanded', 'false');
  var said = el('span', 'plain-key-what-said',
    'A key (often called an API key) is a long code you make in your account on an AI company\'s website, such as OpenAI, Anthropic or Google. '
    + 'Rouh sends it with each question, so that company answers for you and charges your account a little for each answer.');
  said.id = 'plainKeyWhatSaid';
  said.hidden = true;
  b.setAttribute('aria-controls', said.id);
  b.addEventListener('click', function () {
    var open = said.hidden;
    said.hidden = !open;
    b.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) plainUsed('key_what', 'opened', 'Chat is not set up yet');
  });
  cost.append(' ', b, said);
}

/* chats_type */

document.addEventListener('keydown', function (e) {
  if (!plainOn('chats_type') || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.isComposing) return;
  if (e.key.length !== 1 || !/[\p{L}\p{N}]/u.test(e.key)) return;
  var at = document.activeElement;
  if (!(at instanceof HTMLElement) || !at.closest('#chomeList .chm-card')) return;
  e.preventDefault();
  findShow(true);
  var box = /** @type {HTMLInputElement | null} */ ($('findInput'));
  if (!box) return;
  box.value = e.key;
  box.dispatchEvent(new Event('input', { bubbles: true }));
  plainUsed('chats_type', 'typed', 'from the Chats list');
}, true);

/* my_jumps */

var PLAIN_JUMP_TOLD = 0;

/** The element the chat scrolls in. @param {HTMLElement} t */
function plainScroller(t) {
  for (var n = /** @type {HTMLElement | null} */ (t); n && n !== document.body; n = n.parentElement) {
    var o = getComputedStyle(n).overflowY;
    if ((o === 'auto' || o === 'scroll') && n.scrollHeight > n.clientHeight) return n;
  }
  return null;
}

document.addEventListener('keydown', function (e) {
  if (!plainOn('my_jumps') || e.defaultPrevented || !e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
  if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
  // In a box with words in it, Alt and an arrow are the box's own (Option+Up moves to its start on a Mac).
  var at = document.activeElement;
  if (at instanceof HTMLTextAreaElement || at instanceof HTMLInputElement) { if (at.value) return; }
  else if (at instanceof HTMLElement && at.isContentEditable) return;
  var t = $('transcript');
  if (!t || !t.getClientRects().length) return;
  var mine = /** @type {HTMLElement[]} */ (Array.prototype.filter.call(t.querySelectorAll('.turn.user'),
    function (/** @type {HTMLElement} */ n) { return n.getClientRects().length > 0; }));
  if (!mine.length) return;
  var box = plainScroller(t);
  var top = box ? box.getBoundingClientRect().top : 0;
  var up = e.key === 'ArrowUp';
  var go = null;
  if (up) {
    for (var i = mine.length - 1; i >= 0; i--) if (mine[i].getBoundingClientRect().top < top - 6) { go = mine[i]; break; }
  } else {
    for (var j = 0; j < mine.length; j++) if (mine[j].getBoundingClientRect().top > top + 14) { go = mine[j]; break; }
  }
  e.preventDefault();
  if (!go) return;
  // At once: the chat's own keeping to its end cancels a smooth scroll half way. The flash shows where it went.
  // Going up is the reader leaving the end, as a scroll up by hand is: the chat stops following it.
  if (up) shared.stick = false;
  if (box) box.scrollTop = box.scrollTop + go.getBoundingClientRect().top - top - 8;
  else go.scrollIntoView({ block: 'start' });
  go.classList.remove('plain-jumped');
  void go.offsetWidth;
  go.classList.add('plain-jumped');
  window.setTimeout(function () { if (go) go.classList.remove('plain-jumped'); }, 1400);
  if (Date.now() - PLAIN_JUMP_TOLD > 60000) {
    PLAIN_JUMP_TOLD = Date.now();
    plainUsed('my_jumps', 'jumped', up ? 'up' : 'down');
  }
}, true);

/* What the page does for them, as it changes. */

if (plainOn('key_what')) {
  plainKeyWhat();
  var plainSetupBox = $('chatSetup');
  if (plainSetupBox && window.MutationObserver) {
    new MutationObserver(function () { try { plainKeyWhat(); } catch (err) {} })
      .observe(plainSetupBox, { attributes: true, attributeFilter: ['hidden'], childList: true, subtree: true });
  }
}


/* ---------- Night 79: knowing where you are in the first hours (`rouh/first_known.py`) ----------

   Told which are on in `#rouhFirstKnown`; each use is told to the server (`POST /api/first-known`).
   The other modules and pages ask through `window.RouhKnown` (on, used, name, busySince), so none of
   them imports this one: an import would change the order the modules run in.
   Drawn here: escape is notices.js's, the rest are where they belong, each behind its own switch:
   - name_beside (runs.js, providerkeys.py, claude_signin.html), home_calm (easy_start.js),
     video_plays (attachments.js), password_named (offsite_setup.py, backupspage.js),
     copy_works (backupspage.js), refusal_kept (runs.js), still_working (turnline.js),
     chat_busy_for (chathome.js), idea_needs_chat (ideaspage.js), day_said (runs.js),
     side_close (chats.js), key_check_says (keyspage.js), keys_all (newcomer.js),
     guide_enter_screen (handholdingpage.js), escape_notice (notices.js).
   - Here: table_open and table_csv (a table of an answer, opened in a window of its own and saved as a
     spreadsheet), chats_top (Chats pressed again goes to the top), new_chat_key (Alt+N). */

/** @type {{on: string[], known_for: Record<string, string>}} */
var KNOWNX = (function () {
  try {
    var node = document.getElementById('rouhFirstKnown');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], known_for: got.known_for || {} };
  } catch (err) { return { on: [], known_for: {} }; }
}());

/** @param {string} name */
function knownOn(name) { return !!KNOWNX && KNOWNX.on.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] */
function knownUsed(name, event, detail) {
  if (!knownOn(name)) return;
  gentleFetch('/api/first-known', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A company's name with the chat app people know it by (name_beside): "OpenAI (ChatGPT)".
 * @param {string} id @param {string} name */
function knownName(id, name) {
  var app = knownOn('name_beside') ? KNOWNX.known_for[id] : '';
  return app && String(name).indexOf(app) < 0 ? name + ' (' + app + ')' : name;
}

/** When the page first saw a chat answering (chat_busy_for), cleared when it stops. */
var KNOWN_BUSY = /** @type {Record<string, number>} */ ({});
/** @param {string} id @param {boolean} busy @returns {number} */
function knownBusySince(id, busy) {
  if (!busy) { delete KNOWN_BUSY[id]; return 0; }
  if (!KNOWN_BUSY[id]) KNOWN_BUSY[id] = Date.now();
  return KNOWN_BUSY[id];
}

window.RouhKnown = { on: knownOn, used: knownUsed, name: knownName, busySince: knownBusySince,
  /** Whether the chat on the screen is being answered this instant. */
  answering: function () { return !!(CHATS && CHATS.active && CHATS.answering && CHATS.answering.indexOf(CHATS.active) >= 0); } };

/* table_open and table_csv */

/** @param {string[][]} cells */
function knownCsv(cells) {
  return cells.map(function (r) {
    return r.map(function (c) { return /[",\n;]/.test(c) ? '"' + c.replace(/"/g, '""') + '"' : c; }).join(',');
  }).join('\r\n');
}

/** @param {HTMLTableElement} table
 * @param {{name: string, file: string, all: number}} [from] the file it was read from (csv_table, `rouh/first_smooth.py`) */
function knownTableOpen(table, from) {
  var old = document.getElementById('knTableDlg');
  if (old) old.remove();
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'kn-table-dlg'));
  dlg.id = 'knTableDlg';
  dlg.setAttribute('aria-labelledby', 'knTableHead');
  var head = el('div', 'kn-table-head');
  var cells = tableCells(table);
  var h = el('h2', 'kn-table-title', from ? from.name : 'The table, at full size');
  h.id = 'knTableHead';
  head.appendChild(h);
  head.appendChild(el('span', 'kn-table-size', (from && from.all > cells.length - 1 ? 'the first ' : '') + (cells.length - 1).toLocaleString()
    + (from && from.all > cells.length - 1 ? ' of ' + from.all.toLocaleString() : '') + (cells.length === 2 ? ' row, ' : ' rows, ')
    + (cells[0] ? cells[0].length : 0) + ' columns'));
  var close = /** @type {HTMLButtonElement} */ (el('button', 'ctl small kn-table-close', 'Close'));
  close.type = 'button';
  close.addEventListener('click', function () { dlg.close(); });
  head.appendChild(close);
  dlg.appendChild(head);
  var body = el('div', 'kn-table-body');
  var copy = /** @type {HTMLTableElement} */ (table.cloneNode(true));
  copy.removeAttribute('id');
  // Its room is the window's, not the chat's: whether its first column stays put is measured here again.
  copy.classList.remove('kind-held');
  body.appendChild(copy);
  dlg.appendChild(body);
  if (from) {
    // It is a file already: what is saved is the file itself.
    var whole = el('div', 'kn-table-foot'), down = /** @type {HTMLAnchorElement} */ (el('a', 'ctl small smo-csv-down', 'Download'));
    down.href = from.file;
    down.setAttribute('download', from.name);
    whole.appendChild(down);
    dlg.appendChild(whole);
  } else if (knownOn('table_csv')) {
    var foot = el('div', 'kn-table-foot');
    var save = /** @type {HTMLButtonElement} */ (el('button', 'ctl small kn-table-csv', 'Download as a spreadsheet'));
    save.type = 'button';
    save.title = 'Save it as a CSV file, which Google Sheets, Excel and Numbers open';
    save.addEventListener('click', function () {
      // A byte-order mark first, so Excel reads accented letters right.
      var blob = new Blob(['﻿' + knownCsv(cells)], { type: 'text/csv;charset=utf-8' });
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'table from Rouh.csv';
      document.body.appendChild(a);
      a.click();
      window.setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
      foot.querySelectorAll('.kn-table-said').forEach(function (n) { n.remove(); });
      var said = el('span', 'kn-table-said', 'Saved as “table from Rouh.csv” in your downloads.');
      said.setAttribute('role', 'status');
      foot.appendChild(said);
      knownUsed('table_csv', 'saved', (cells.length - 1) + ' rows');
    });
    foot.appendChild(save);
    dlg.appendChild(foot);
  }
  handyTableDress(dlg, body, copy);
  exaTableDress(dlg, body, copy);
  if (truOn('rows_differ') || truOn('col_copy')) truTableDress(dlg, body, copy);
  dlg.addEventListener('close', function () { dlg.remove(); });
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  document.body.appendChild(dlg);
  dlg.showModal();
  moreInWindow(copy);
  close.focus();
  if (!from) knownUsed('table_open', 'opened', (cells.length - 1) + ' rows, ' + (cells[0] ? cells[0].length : 0) + ' columns');
}

function knownTablesDraw() {
  kindTables().forEach(function (table) {
    if (table.rows.length < 2) return;
    var box = kindWrap(table);
    if (box.querySelector(':scope > .kn-table-open')) return;
    var b = /** @type {HTMLButtonElement} */ (el('button', 'kn-table-open'));
    b.type = 'button';
    b.innerHTML = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" '
      + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/></svg>';
    b.appendChild(el('span', 'kn-table-open-say', 'Open'));
    b.title = 'Open this table at full size' + (knownOn('table_csv') ? ', to read it or save it as a spreadsheet' : '');
    b.addEventListener('click', function () { knownTableOpen(table); });
    box.appendChild(b);
  });
}

if (knownOn('table_open')) {
  (function () {
    var tr = $('transcript');
    if (!tr) return;
    var timer = 0;
    new MutationObserver(function (changes) {
      var ours = changes.every(function (c) {
        var all = Array.prototype.slice.call(c.addedNodes).concat(Array.prototype.slice.call(c.removedNodes));
        return all.length > 0 && all.every(function (/** @type {Node} */ n) {
          return n instanceof Element && (n.classList.contains('kn-table-open') || n.classList.contains('kind-table')
            || n.classList.contains('kind-copy') || n.tagName === 'TABLE');
        });
      });
      if (ours) return;
      window.clearTimeout(timer);
      timer = window.setTimeout(knownTablesDraw, 750);
    }).observe(tr, { childList: true, subtree: true });
    window.setTimeout(knownTablesDraw, 1500);
  }());
}

/* chats_top: Chats pressed while the list is already there takes the list back to its top. */

if (knownOn('chats_top')) {
  (function () {
    var tab = $('bbChat');
    if (!tab) return;
    tab.addEventListener('click', function () {
      if (!document.documentElement.classList.contains('chats-list')) return;
      var list = $('chomeList');
      /** @type {HTMLElement | null} */
      var scroller = list;
      while (scroller && scroller !== document.body && scroller.scrollHeight <= scroller.clientHeight + 2) scroller = scroller.parentElement;
      if (!scroller || scroller === document.body || scroller.scrollTop < 40) return;
      var from = Math.round(scroller.scrollTop);
      var to = scroller;
      // After the press's own redraw of the list, which cuts a smooth scroll short: straight to the top.
      window.setTimeout(function () { to.scrollTop = 0; }, 0);
      knownUsed('chats_top', 'topped', from + ' px');
    }, true);
  }());
}

/* new_chat_key: Alt+N, from anywhere but a box being typed in, opens a new chat ready to type in. */

if (knownOn('new_chat_key')) {
  document.addEventListener('keydown', function (e) {
    if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.code !== 'KeyN' || e.defaultPrevented) return;
    var at = /** @type {HTMLElement | null} */ (document.activeElement);
    // In a box being typed in, Alt+N is the keyboard's own (a Mac's tilde): only from the chat's own box, empty.
    if (at && at.id !== 'input' && (at.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(at.tagName))) return;
    if (at && at.id === 'input' && /** @type {HTMLTextAreaElement} */ (at).value.trim()) return;
    if (document.querySelector('dialog[open]')) return;
    e.preventDefault();
    if (newChatSaying('', true)) {
      window.setTimeout(function () { var box = $('input'); if (box) box.focus(); }, 300);
      knownUsed('new_chat_key', 'started', location.pathname.slice(0, 60));
    }
  }, true);
}


/* ---------- Night 80: settling in during the first hours (`rouh/first_settled.py`) ----------

   Told which are on in `#rouhFirstSettled`; each use is told to the server (`POST /api/first-settled`).
   Other modules and pages ask through `window.RouhSettled` (on, used), so none of them imports this one. */

/** @type {{on: string[]}} */
var SETTLEDX = (function () {
  try {
    var node = document.getElementById('rouhFirstSettled');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function settledOn(name) { return SETTLEDX.on.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] */
function settledUsed(name, event, detail) {
  if (!settledOn(name)) return;
  gentleFetch('/api/first-settled', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

window.RouhSettled = { on: settledOn, used: settledUsed };

/* --- piece A: invisible --- */

/* setup_room: on a phone the Chats list kept the room its floating head needs at its top even under the
   chat setup card, which already stands below that head, so the first chat was cut under the card (problem
   21088). The class lets app.css give the list only a little air there; told once a page, when it serves. */
if (settledOn('setup_room')) {
  document.documentElement.classList.add('settled-setup-room');
  var settledRoomTold = false;
  /* The list stands newest at the bottom, scrolled to its end; under the card a short list only overflowed
     into its own empty room at the foot, so the end cut its first chat. When every chat fits once that empty
     room is counted, it starts at its top instead. A long list keeps its end. */
  var settledRoomLook = function () {
    var card = $('chatSetup'), list = $('chomeList');
    if (!card || card.hidden || !list || !list.offsetHeight) return;
    if (!document.documentElement.classList.contains('chats-list')) return;
    var foot = parseFloat(getComputedStyle(list).paddingBottom) || 0;
    var over = list.scrollHeight - list.clientHeight;
    if (over <= 0 || over > foot || list.scrollTop <= 0) return;
    list.scrollTop = 0;
    if (settledRoomTold) return;
    settledRoomTold = true;
    settledUsed('setup_room', 'opened', 'Chats under the setup card');
  };
  var settledRoomSoon = function () { window.requestAnimationFrame(settledRoomLook); };
  var settledRoomList = $('chomeList');
  if (settledRoomList && window.MutationObserver) {
    new MutationObserver(settledRoomSoon).observe(settledRoomList, { childList: true });
  }
  window.addEventListener('resize', settledRoomSoon);
  window.setTimeout(settledRoomLook, 1500);
}

/* setup_folds: the chat setup card folds to its one line by itself once it has been read in full on three
   visits, as its own fold button would (setup_fold, night 64), unless the person ever chose themselves.
   A visit is one sitting in a tab with the card on it (trial 2029: "the setup card shown in full on every visit"). */
var SETTLED_FOLD_SEEN = 'rouh.setupSeenVisits', SETTLED_FOLD_BY = 'rouh.setupFoldedBy';
if (settledOn('setup_folds')) {
  window.setTimeout(function () {
    var card = $('chatSetup');
    if (!card || card.hidden || !card.querySelector('.ready-fold-btn')) return;
    try {
      var chosen = localStorage.getItem(READY_FOLD_KEY);
      if (chosen === '1' && localStorage.getItem(SETTLED_FOLD_BY) === 'settled') {
        // Folded by this gene on an earlier visit and left so: it is serving this one too.
        settledUsed('setup_folds', 'opened', 'folded already');
        return;
      }
      if (chosen !== null) return; // The person chose, one way or the other: theirs stands.
      // A visit is one sitting: the pages and reloads of one tab count once.
      if (sessionStorage.getItem(SETTLED_FOLD_SEEN)) return;
      sessionStorage.setItem(SETTLED_FOLD_SEEN, '1');
      var seen = (Number(localStorage.getItem(SETTLED_FOLD_SEEN)) || 0) + 1;
      localStorage.setItem(SETTLED_FOLD_SEEN, String(seen));
      if (seen <= 3) return;
      localStorage.setItem(READY_FOLD_KEY, '1');
      localStorage.setItem(SETTLED_FOLD_BY, 'settled');
    } catch (err) { return; }
    readySetupPaint();
    settledUsed('setup_folds', 'opened', 'folded after three visits');
  }, 1200);
  // The person's own press on the fold button is theirs from then on.
  document.addEventListener('click', function (e) {
    var t = e.target instanceof Element ? e.target.closest('#chatSetup .ready-fold-btn') : null;
    if (t) { try { localStorage.removeItem(SETTLED_FOLD_BY); } catch (err) { /* this visit only */ } }
  }, true);
}

/* --- end piece A --- */


/* --- piece B: shows up by itself ---
   Each where it belongs, through `window.RouhSettledB` (asked for by app/controlslots.js, app/runs.js and
   app/chathome.js, and by the Incubator's page, incubatorpage.js):
   - history_empty_next: History's empty list says what this view holds and offers the next step.
   - key_last_asked: each key on Models says when Rouh last asked it, and how that went.
   - key_start_here: with no key yet, Models names the company to start with, and why, with its button.
   - chat_active_tile: a chat in one of your Active groups carries the group's tile in Chats.
   - score_runs_on: the Incubator's own page (incubatorpage.js) says what scores its ideas. */

/** "4 min ago", "2 h ago", "3 days ago". @param {number} secs */
function fsbAgo(secs) {
  var min = Math.max(0, Math.round(secs / 60));
  if (min < 1) return 'just now';
  if (min < 60) return min + ' min ago';
  var h = Math.round(min / 60);
  if (h < 36) return h + ' h ago';
  return Math.round(h / 24) + ' days ago';
}

/* history_empty_next */

var FSB_HIST_SAID = /** @type {Record<string, string>} */ ({ room: 'in Active now', done: 'done', dropped: 'dropped' });

/** History's list found nothing for its filter or its words: say what this view holds, and offer the next step.
 * True when it drew; false to leave the list's own words. @param {HTMLElement} list @param {{show: string, q: string}} hist
 * @param {() => void} showAll */
function fsbHistoryNone(list, hist, showAll) {
  if (!settledOn('history_empty_next')) return false;
  var q = String(hist.q || '').trim();
  var view = FSB_HIST_SAID[hist.show] || '';
  var li = el('li', 'crh-none fsb-none');
  var words = q && view ? 'No group ' + view + ' matches “' + q + '”.'
    : q ? 'No group in History matches “' + q + '”. History holds only what you made active.'
    : 'No group is ' + view + ' yet.';
  li.appendChild(el('span', 'fsb-none-said', words));
  var acts = el('span', 'fsb-none-acts');
  if (view) {
    var all = el('button', 'ctl small fsb-none-all', q ? 'Look in all of History' : 'Show all of History');
    all.type = 'button';
    all.addEventListener('click', function () { settledUsed('history_empty_next', 'next', 'all of History'); showAll(); });
    acts.appendChild(all);
  }
  if (q) {
    var find = el('button', 'ctl small fsb-none-find', 'Search all chats, tasks and runs');
    find.type = 'button';
    find.addEventListener('click', function () {
      settledUsed('history_empty_next', 'next', 'search everything');
      findShow(true);
      var box = /** @type {HTMLInputElement | null} */ ($('findInput'));
      if (!box) return;
      box.value = q;
      box.dispatchEvent(new Event('input', { bubbles: true }));
    });
    acts.appendChild(find);
  }
  li.appendChild(acts);
  list.appendChild(li);
  return true;
}

/* key_last_asked and key_start_here, on the Models page's Providers (`providersDraw` in app/runs.js) */

/** @param {HTMLElement} box the providers' box @param {any} d the Models page's answer */
function fsbKeys(box, d) {
  var asked = settledOn('key_last_asked') ? d.keys_asked : null;
  var told = false;
  (d.providers || []).forEach(function (/** @type {any} */ p) {
    var row = /** @type {HTMLElement | null} */ (box.querySelector('[data-provider="' + p.id + '"]'));
    if (!row) return;
    var had = row.querySelector('.fsb-asked');
    if (!asked || !p.has || p.pictures) { if (had) had.remove(); return; }
    var got = asked[p.id];
    var words = got ? 'Last asked ' + fsbAgo(Date.now() / 1000 - got.at) + ': ' + got.said + '.'
      : 'Not asked in the last 30 days.';
    var cls = 'fsb-asked' + (got ? (got.ok ? ' ok' : ' bad') : '');
    if (had && had.textContent === words && had.className === cls) { told = true; return; }
    if (had) had.remove();
    var line = el('p', cls, words);
    var state = row.querySelector('.prov-state');
    if (state) state.after(line); else row.appendChild(line);
    told = true;
  });
  if (told && !FSB_KEYS_TOLD && box.offsetParent) {
    FSB_KEYS_TOLD = true;
    settledUsed('key_last_asked', 'seen', 'Models');
  }
  fsbStartWith(box, d);
}
var FSB_KEYS_TOLD = false;

/** @param {HTMLElement} box @param {any} d */
function fsbStartWith(box, d) {
  // Which company to start with is Models' to say, over all of them.
  if (box.dataset.aiKeys) return;
  var sec = box.closest('section') || box.parentElement;
  var had = sec ? sec.querySelector('.fsb-start') : null;
  var s = settledOn('key_start_here') ? d.start_with : null;
  if (!s || !sec) { if (had) had.remove(); return; }
  if (had && had.getAttribute('data-for') === s.id) return;
  if (had) had.remove();
  var name = window.RouhKnown ? window.RouhKnown.name(s.id, s.name) : s.name;
  var line = el('p', 'fsb-start');
  line.setAttribute('data-for', s.id);
  var go = el('button', 'fsb-start-go', 'Start with ' + name);
  go.type = 'button';
  go.addEventListener('click', function () {
    var row = /** @type {HTMLElement | null} */ (box.querySelector('[data-provider="' + s.id + '"]'));
    if (!row) return;
    var how = /** @type {HTMLDetailsElement | null} */ (row.querySelector('details.prov-how'));
    if (how) how.open = true;
    row.scrollIntoView({ block: 'center' });
    var input = /** @type {HTMLInputElement | null} */ (row.querySelector('input.prov-key'));
    if (input) input.focus({ preventScroll: true });
    settledUsed('key_start_here', 'started', s.name);
  });
  line.appendChild(go);
  line.appendChild(document.createTextNode(': the chats here ask ' + s.model + ' first.'));
  var after = $('readyKeyLine') || sec.querySelector('.models-head');
  if (after && after.parentElement === sec) after.after(line); else box.before(line);
}

/* chat_active_tile, on each chat's card in Chats (`chRow` in app/chathome.js) */

/** The Active group a chat is in, or null. @param {string} id */
function fsbSlotOf(id) {
  var room = /** @type {any} */ (window).RouhRoom;
  var slots = room && room.slots ? room.slots() : [];
  for (var i = 0; i < slots.length; i++) {
    var items = slots[i].items || [];
    for (var j = 0; j < items.length; j++) {
      if (items[j].kind === 'chat' && String(items[j].ref) === String(id)) return slots[i];
    }
  }
  return null;
}

/** @param {HTMLElement} top the card's first line @param {HTMLElement} press the card's button @param {string} id */
function fsbChatTile(top, press, id) {
  if (!settledOn('chat_active_tile')) return;
  var slot = fsbSlotOf(id);
  if (!slot) return;
  var said = 'In Active' + (slot.word ? ': ' + slot.word : '');
  var t = el('span', 'crr-tile small fsb-tile');
  t.setAttribute('data-colour', slot.colour || 'blue');
  t.setAttribute('role', 'img');
  t.setAttribute('aria-label', said);
  t.title = said;
  t.appendChild(el('span', 'crr-emoji', slot.emoji || '📌'));
  var when = top.querySelector('.chm-when');
  if (when) top.insertBefore(t, when); else top.appendChild(t);
  press.addEventListener('click', function () { settledUsed('chat_active_tile', 'opened', slot.word || slot.emoji || ''); });
}

/** @type {any} */ (window).RouhSettledB = { historyNone: fsbHistoryNone, keys: fsbKeys, chatTile: fsbChatTile, ago: fsbAgo };

/* --- end piece B --- */


/* --- piece C: you ask for it --- */

/* chat_copy_all, chat_print and chat_cost are items of the chat's three dots; page_words is the Share menu's;
   night_parts is the Tuning page's own (evolutionpage.js). Each is offered only where it applies and works
   only when pressed. */

/** @param {string} name */
function setlOn(name) { return !!(window.RouhSettled && window.RouhSettled.on(name)); }
/** @param {string} name @param {string} event @param {string} [detail] */
function setlUsed(name, event, detail) { if (window.RouhSettled) window.RouhSettled.used(name, event, detail); }

/** Every message of a chat, oldest first, read a page at a time from the server (`/api/transcript`), at most 40 pages.
 * @param {string} id @returns {Promise<any[]>} */
function setlWholeChat(id) {
  /** @type {any[]} */
  var out = [];
  var pages = 0;
  /** @param {string} before @returns {Promise<any[]>} */
  var page = function (before) {
    var url = '/api/transcript?chat=' + encodeURIComponent(id) +
      (before ? '&before=' + encodeURIComponent(before) + '&limit=200' : '');
    return fetch(url, { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('the chat could not be read just now'); return r.json(); })
      .then(function (d) {
        out = ((d && d.transcript) || []).concat(out);
        pages += 1;
        if (d && d.older && pages < 40) return page(d.older);
        return out;
      });
  };
  return page('');
}

/** When a message was written, in words. @param {any} ts */
function setlWhen(ts) {
  var d = typeof ts === 'number' ? new Date(ts < 1e12 ? ts * 1000 : ts) : new Date(String(ts || ''));
  if (isNaN(d.getTime())) return '';
  return d.toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

/** Who wrote a message. @param {any} r */
function setlWho(r) { return r.role === 'user' ? (r.room && r.room.name ? String(r.room.name) : 'You') : 'Rouh'; }

/** The chat as plain words: its name, then each message with who wrote it and when.
 * @param {string} title @param {any[]} rows */
function setlChatWords(title, rows) {
  var parts = [title];
  rows.forEach(function (r) {
    var text = String((r && r.text) || '').trim();
    if (!text) return;
    var when = setlWhen(r.ts);
    parts.push(setlWho(r) + (when ? ', ' + when : '') + ':\n' + text);
  });
  return parts.join('\n\n') + '\n';
}

/** Words onto the clipboard, the browser's way and then the old way; false when neither would.
 * @param {Promise<string>} words @returns {Promise<boolean>} */
function setlCopy(words) {
  var clip = /** @type {any} */ (navigator).clipboard;
  var CI = /** @type {any} */ (window).ClipboardItem;
  /** @param {string} text */
  var old = function (text) {
    var box = document.createElement('textarea');
    box.value = text;
    box.setAttribute('readonly', '');
    box.style.position = 'fixed'; box.style.opacity = '0'; box.style.top = '0';
    document.body.appendChild(box);
    box.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
    box.remove();
    return ok;
  };
  /** @param {string} t */
  var plain = function (t) {
    if (clip && clip.writeText && window.isSecureContext) {
      return clip.writeText(t).then(function () { return true; }, function () { return old(t); });
    }
    return Promise.resolve(old(t));
  };
  // Given while the press is still the browser's to honour, a promise of the words keeps Safari's permission
  // through the reading (a ClipboardItem of a promise); elsewhere the words are written once read.
  if (clip && clip.write && CI && window.isSecureContext) {
    var blob = words.then(function (t) { return new Blob([t], { type: 'text/plain' }); });
    return clip.write([new CI({ 'text/plain': blob })]).then(function () { return true; },
      function () { return words.then(plain); });
  }
  return words.then(plain);
}

/** The words saved as a file, when the clipboard refused them. @param {string} name @param {string} text */
function setlSave(name, text) {
  var a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }));
  a.download = (name.replace(/[\\/:*?"<>|]+/g, ' ').trim().slice(0, 80) || 'Rouh') + '.txt';
  document.body.appendChild(a);
  a.click();
  setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

/** What an item says for a moment after its press, then its own words again, as Copy link does.
 * @param {HTMLElement} item @param {string} said @param {string} was @param {() => void} close */
function setlSay(item, said, was, close) {
  var RM = /** @type {any} */ (window).RouhMenu;
  if (RM && RM.label) RM.label(item, said); else item.textContent = said;
  window.setTimeout(function () {
    close();
    if (RM && RM.label) RM.label(item, was); else item.textContent = was;
  }, 1600);
}

/** @param {string} s */
function setlEsc(s) {
  return String(s).replace(/[&<>"]/g, function (c) {
    return c === '&' ? '&amp;' : c === '<' ? '&lt;' : c === '>' ? '&gt;' : '&quot;';
  });
}

/* Paper: what Print does where a window cannot print.

   Petar, 24 December 2026, on his iPhone, after Print this chat: "On the mobile app I get this error", which was
   "The print window was not allowed to open. Allow pop-ups for Rouh". Inside Rouh's own phone app there is one web
   view: no second window opens (`window.open` answers null), `window.print()` does nothing at all, and a link that
   saves a file puts the file where Rouh was, with no way back. There is no pop-up setting to change. Rouh added to
   an iPhone's home screen has no second window to print from either.

   So there the server lays the same thing out as a PDF (`POST /api/paper`, `rouh/page_pdf.py`, `on_paper`), and it
   is handed to the phone's own share sheet, which has Print and Save to Files in it. The phone opens that sheet
   only from a fresh press, and a PDF can take longer than a press lasts, so a small dialog says it is being made
   and then holds the button. Everywhere else printing is the browser's, as it was. */

/** Inside Rouh's own phone app. */
function paperInApp() { return /RouhMobile\//.test(navigator.userAgent || ''); }

/** Whether this window cannot print by itself. */
function paperMust() {
  return paperInApp() || /** @type {any} */ (navigator).standalone === true;
}

/** @param {File} file */
function paperCanShare(file) {
  var nav = /** @type {any} */ (navigator);
  try { return !!(nav.share && nav.canShare && nav.canShare({ files: [file] })); } catch (err) { return false; }
}

/** The dialog: `get` answers with the file, and may be asked again.
 * @param {string} busy @param {string} whole what the file holds, such as The whole chat; '' for a file of its own
 * @param {(signal: AbortSignal) => Promise<File>} get
 * @param {() => void} [done] called once, when the file is there */
function paperShow(busy, whole, get, done) {
  var old = $('paperDialog');
  if (old) old.remove();
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'one-dialog paper-dialog'));
  dlg.id = 'paperDialog';
  dlg.setAttribute('aria-labelledby', 'paperHead');
  var form = el('form');
  form.addEventListener('submit', function (e) { e.preventDefault(); });
  // One line says it all: what is being made, then the file, or why there is none.
  var said = el('h2');
  said.id = 'paperHead';
  said.setAttribute('aria-live', 'polite');
  var acts = el('div', 'one-actions');
  var shut = /** @type {HTMLButtonElement} */ (el('button', 'ctl small', 'Cancel'));
  shut.type = 'button';
  shut.id = 'paperShut';
  var go = /** @type {HTMLButtonElement} */ (el('button', 'ctl small primary', ''));
  go.type = 'button';
  go.id = 'paperGo';
  acts.appendChild(shut);
  acts.appendChild(go);
  var much = el('p', 'hint');
  form.appendChild(said);
  form.appendChild(much);
  form.appendChild(acts);
  dlg.appendChild(form);
  document.body.appendChild(dlg);
  var stop = new AbortController();
  var close = function () { if (dlg.open) dlg.close(); };
  dlg.addEventListener('close', function () { stop.abort(); dlg.remove(); });
  shut.addEventListener('click', close);
  /** @type {() => void} */
  var press = function () {};
  go.addEventListener('click', function () { press(); });

  /** @param {File} file */
  var ready = function (file) {
    var pdf = /\.pdf$/i.test(file.name);
    shut.textContent = 'Close';
    said.textContent = file.name;
    var pages = /** @type {any} */ (file).pages || 0;
    var holds = whole && pages ? whole + ', ' + pages + (pages === 1 ? ' page' : ' pages') : '';
    much.textContent = holds;
    much.hidden = !holds;
    if (paperMust() && !paperCanShare(file)) {
      said.textContent = 'This app cannot print or save files. Open Rouh in the phone’s browser and do it there.';
      return;
    }
    if (paperMust()) {
      press = function () {
        var asked = /** @type {any} */ (navigator).share({ files: [file] });
        // The phone's list is open once it has not refused: one box at a time.
        var away = setTimeout(close, 400);
        asked.then(function () {
          close();
          // Which of its list was pressed, the phone never says.
          notify('Handed to your phone', { now: true, body: (holds || file.name) + '.' +
            (pdf ? ' If you chose Print, your phone is printing it now.' : '') });
        }, function (/** @type {any} */ err) {
          clearTimeout(away);
          // Put away by the person, or not a fresh enough press, where the button is still there for the next one.
          if (err && (err.name === 'AbortError' || err.name === 'NotAllowedError')) return;
          said.textContent = 'The phone could not take the file. Press again.';
        });
      };
    } else {
      press = function () {
        var a = document.createElement('a');
        a.href = URL.createObjectURL(file);
        a.download = file.name;
        document.body.appendChild(a);
        a.click();
        setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
        close();
      };
    }
    go.textContent = !paperMust() ? 'Save the PDF' : pdf ? 'Print or save' : 'Save or share';
    go.hidden = false;
    go.focus();
    // Quick enough that the press that asked for it still counts: the phone's list at once.
    var act = /** @type {any} */ (navigator).userActivation;
    if (paperMust() && act && act.isActive) press();
  };
  var make = function () {
    go.hidden = true;
    shut.textContent = 'Cancel';
    said.textContent = busy;
    much.hidden = true;
    get(stop.signal).then(function (file) {
      if (stop.signal.aborted) return;
      if (done) { done(); done = undefined; }
      ready(file);
    }, function (err) {
      if (stop.signal.aborted) return;
      said.textContent = String((err && err.message) || 'It could not be made just now.');
      shut.textContent = 'Close';
      go.textContent = 'Try again';
      go.hidden = false;
      press = make;
    });
  };
  dlg.showModal();
  make();
}

/** A file answered by the server, or its own words for why not.
 * @param {Response} r @param {string} name @returns {Promise<File>} */
function paperFile(r, name) {
  if (!r.ok) {
    return r.json().catch(function () { return {}; }).then(function (b) {
      throw new Error((b && b.error) || 'Rouh could not give the file just now.');
    });
  }
  return r.blob().then(function (b) {
    var file = new File([b], name, { type: b.type || 'application/octet-stream' });
    return Object.assign(file, { pages: Number(r.headers.get('X-Rouh-Pages')) || 0 });
  });
}

/** The words of a file's name that every phone takes. @param {string} name */
function paperName(name) {
  return String(name || '').replace(/^[\p{Extended_Pictographic}\uFE0F\u200D\s]+/u, '').replace(/[\\/:*?"<>|]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 80) || 'From Rouh';
}

/** @param {{chat?: string, html?: string, title: string}} what @param {AbortSignal} signal @returns {Promise<File>} */
function paperMake(what, signal) {
  var zone = '';
  try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (err) { /* A4 */ }
  return fetch('/api/paper', {
    method: 'POST', credentials: 'same-origin', signal: signal, headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(Object.assign({ paper: /^America\//.test(zone) ? 'letter' : 'a4' }, what))
  }).catch(function () { throw new Error('Rouh did not answer. Check the connection.'); })
    .then(function (r) { return paperFile(r, paperName(what.title) + '.pdf'); });
}

/** A page's markup made to stand by itself: no scripts, and its own pictures in it.
 * @param {string} html @returns {Promise<string>} */
function paperAlone(html) {
  var doc = new DOMParser().parseFromString(html, 'text/html');
  var base = doc.querySelector('base');
  var at = new URL((base && base.getAttribute('href')) || '/', location.href);
  doc.querySelectorAll('script, base, meta[http-equiv], iframe').forEach(function (n) { n.remove(); });
  return Promise.all(Array.from(doc.images).map(function (img) {
    img.removeAttribute('loading');
    var src = img.getAttribute('src') || '';
    if (!src || /^(data|blob):/i.test(src)) return null;
    var from;
    try { from = new URL(src, at); } catch (err) { return null; }
    img.setAttribute('src', from.href);
    img.removeAttribute('srcset');
    if (from.origin !== location.origin) return null;
    return fetch(from.href, { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.blob() : null; })
      .then(function (b) {
        if (!b || !/^image\//.test(b.type)) return;
        return new Promise(function (ok) {
          var rd = new FileReader();
          rd.onload = function () { img.setAttribute('src', String(rd.result)); ok(null); };
          rd.onerror = function () { ok(null); };
          rd.readAsDataURL(b);
        });
      }).catch(function () { /* a picture that will not come is left out */ });
  })).then(function () { return '<!doctype html>' + doc.documentElement.outerHTML; });
}

/** The stylesheets of this page, only the rules something in `doc` answers to. @param {Document} doc */
function paperStyles(doc) {
  /** @param {CSSRuleList} rules @returns {string} */
  var keep = function (rules) {
    return Array.from(rules).map(function (r) {
      var rule = /** @type {any} */ (r);
      if (rule.selectorText !== undefined && rule.style) {
        var sel = String(rule.selectorText).replace(/::[\w-]+(\([^)]*\))?|:(before|after|hover|active|focus(-\w+)?)\b/g, '');
        try { return doc.querySelector(sel) ? rule.cssText : ''; } catch (err) { return rule.cssText; }
      }
      if (rule.cssRules && !/^@(-webkit-)?keyframes/.test(rule.cssText)) {
        var in_ = keep(rule.cssRules);
        return in_ ? rule.cssText.slice(0, rule.cssText.indexOf('{') + 1) + in_ + '}' : '';
      }
      return /^@(font-face|(-webkit-)?keyframes)/.test(rule.cssText) ? '' : rule.cssText;
    }).join('\n');
  };
  return Array.from(document.styleSheets).map(function (s) {
    try { return keep(s.cssRules); } catch (err) { return ''; }
  }).join('\n');
}

/** One part of this screen as a page of its own, with what is around it kept as empty boxes: the print styles say
 * what to leave out by where it is. @param {HTMLElement} node */
function paperPart(node) {
  var copy = /** @type {Element} */ (node.cloneNode(true));
  for (var up = node.parentElement; up; up = up.parentElement) {
    var box = /** @type {Element} */ (up.cloneNode(false));
    box.appendChild(copy);
    copy = box;
  }
  var doc = document.implementation.createHTMLDocument('');
  doc.replaceChild(doc.importNode(copy, true), doc.documentElement);
  var head = doc.createElement('head');
  var style = doc.createElement('style');
  // A dark screen's own ground would fill the paper's margins.
  style.textContent = paperStyles(doc) + '\n:root { color-scheme: light !important; background: #fff !important; }';
  head.innerHTML = '<meta charset="utf-8">';
  head.appendChild(style);
  doc.documentElement.insertBefore(head, doc.body);
  return doc.documentElement.outerHTML;
}

/** A page's own Print on a computer, from a copy of it: the frame it is drawn in may not open the print window.
 * @param {string} html */
function paperHere(html) {
  var f = document.createElement('iframe');
  // No scripts: only this page may speak to it, to print it.
  f.setAttribute('sandbox', 'allow-same-origin allow-modals');
  f.setAttribute('aria-hidden', 'true');
  f.tabIndex = -1;
  f.className = 'paper-frame';
  f.addEventListener('load', function () {
    var w = f.contentWindow;
    if (!w) return;
    w.addEventListener('afterprint', function () { setTimeout(function () { f.remove(); }, 500); });
    w.focus();
    w.print();
  }, { once: true });
  document.querySelectorAll('.paper-frame').forEach(function (n) { n.remove(); });
  f.srcdoc = html;
  document.body.appendChild(f);
}

window.RouhPaper = {
  must: paperMust,
  /** A chat, by its id. */
  chat: function (id, title, done) {
    paperShow('Making the PDF…', 'The whole chat', function (signal) {
      return paperMake({ chat: id, title: title }, signal);
    }, done);
  },
  /** A part of this screen, such as the brief. */
  part: function (node, title) {
    var html = paperPart(node);
    paperShow('Making the PDF…', 'The whole brief', function (signal) {
      return paperAlone(html).then(function (whole) { return paperMake({ html: whole, title: title }, signal); });
    });
  },
  /** A page drawn in a frame, from its own markup. */
  page: function (html, title) {
    if (!paperMust()) { paperAlone(html).then(paperHere); return; }
    paperShow('Making the PDF…', 'All of it', function (signal) {
      return paperAlone(html).then(function (whole) { return paperMake({ html: whole, title: title }, signal); });
    });
  },
  /** A file of this Rouh's to keep, in the app. */
  file: function (href, name) {
    if (!paperInApp()) { if (macMust()) macSave(href, name); else macPlain(href, name); return; }
    paperShow('Getting the file…', '', function (signal) {
      return fetch(href, { credentials: 'same-origin', signal: signal })
        .catch(function () { throw new Error('Rouh did not answer. Check the connection.'); })
        .then(function (r) { return paperFile(r, name); });
    });
  },
  /** An attached file, pressed in an app with no tabs: shown over this page when it can be, saved when it cannot. */
  open: function (href, name) {
    if (/\.(png|jpe?g|gif|webp)$/i.test(name)) openImage(href, name);
    else if (/\.pdf$/i.test(name) || SNUG_TEXT.test(name)) snugFileOpen(href, name, '');
    else window.RouhPaper.file(href, paperName(name));
  }
};

/* Rouh for Mac, up to 0.5.29: its window has no downloads at all, so macOS dropped each one and said nothing (Petar,
   26 December 2026: "pressing the link to download the file doesn't work in native app"). What that window does do
   is hand an address on another host to the person's own browser. A Rouh has more than one address of its own (the
   name it was born with stays beside the chosen one, `relay.own_addresses`), so the file goes there on the other
   one, on a link that carries its own credential (`rouh/filelinks.py`): the browser may not be signed in there. A
   version that saves files itself says `rouhForMac.saves`, and all of this stands aside. */

/** Inside a Rouh for Mac that cannot save a file itself. */
function macMust() {
  var mac = /** @type {any} */ (window).rouhForMac;
  return !!mac && !mac.saves;
}

/** @param {string} href @param {string} name @param {boolean} [tab] */
function macPlain(href, name, tab) {
  var a = document.createElement('a');
  a.href = href;
  if (tab) { a.target = '_blank'; a.rel = 'noopener'; } else a.download = name;
  // Heard by nothing of this page's: it is no link of its own.
  a.addEventListener('click', function (e) { e.stopPropagation(); });
  document.body.appendChild(a);
  a.click();
  a.remove();
}

/** @param {string} href @param {string} name */
function macSave(href, name) {
  /** @type {{ remove: () => void } | null} */
  var wait = null;
  var slow = setTimeout(function () { wait = notify('Getting the file…', { now: true, lasting: true, body: name }); }, 700);
  var at = new URL(href, location.href);
  var own = at.origin === location.origin && at.pathname.indexOf('/files/') === 0;
  /** @param {string} query @param {File} [file] */
  var ask = function (query, file) {
    return fetch('/api/app-file' + query, !file ? { credentials: 'same-origin' } : {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/octet-stream' }, body: file })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (b) {
          if (!r.ok) throw new Error(b.error || 'Rouh could not give the file just now.');
          if (!b.at) throw new Error('This version of Rouh for Mac cannot save files. Open this Rouh in your browser and press it there.');
          return b;
        });
      });
  };
  // A task's file has such a link already. One made in this page, or behind this window's own sign-in, is kept by
  // Rouh for ten minutes on one.
  (own ? ask('').then(function (b) { return b.at + at.pathname; })
    : fetch(href, { credentials: 'same-origin' }).then(function (r) {
      if (r.status === 404) throw new Error(name + ' is not there any more.');
      return paperFile(r, name);
    }).then(function (file) { return ask('?name=' + encodeURIComponent(name), file); })
      .then(function (b) { return b.at + b.href; })
  ).then(function (there) {
    macPlain(there, name, true);
    notify('Saving in your browser', { now: true, body: name });
  }, function (err) {
    notify('The file was not saved.', { tone: 'error',
      body: err instanceof TypeError ? 'Rouh did not answer. Check the connection.' : String((err && err.message) || 'Press it again.') });
  }).then(function () { clearTimeout(slow); if (wait) wait.remove(); });
}

// In the apps, a link that saves a file: a phone's web view has no downloads, so it opened a PDF over Rouh and did
// nothing with the rest. Whatever draws the link, the file goes to the phone's share sheet instead, or on a Mac to
// the browser (above).
if (paperInApp() || macMust()) {
  var PAPER_LAST = { href: '', at: 0 };
  document.addEventListener('click', function (e) {
    var t = /** @type {any} */ (e.target);
    var a = t && t.closest ? /** @type {HTMLAnchorElement | null} */ (t.closest('a[download][href], a[href^="/attachments/"]')) : null;
    if (!a || e.defaultPrevented || String(a.getAttribute('href')).charAt(0) === '#') return;
    if (!/^(blob|data):/.test(a.href) && a.origin !== location.origin) return;
    if (paperInApp() && !paperCanShare(new File(['.'], 'a.pdf', { type: 'application/pdf' }))) return;
    var name = a.getAttribute('download') || '';
    if (!name) { try { name = decodeURIComponent(a.pathname.split('/').pop() || ''); } catch (err) { name = ''; } }
    e.preventDefault();
    // A notice's link is pressed, and then its own handler presses a second one like it (`go`, app/notices.js).
    var again = PAPER_LAST.href === a.href && Date.now() - PAPER_LAST.at < 800;
    PAPER_LAST = { href: a.href, at: Date.now() };
    if (again) return;
    if (a.hasAttribute('download')) window.RouhPaper.file(a.href, paperName(name));
    else window.RouhPaper.open(a.href, (a.textContent || '').trim() || name);
  }, true);
}

(function setlChatMenu() {
  var menu = $('chatMenu');
  if (!menu) return;
  var RM = /** @type {any} */ (window).RouhMenu;
  var btn = $('chatMenuBtn');
  var closeMenu = function () { if (menu && !menu.hidden && btn) btn.click(); };
  /** @param {string} id @param {string} words @param {string} icon @param {string} tip @param {boolean} stay */
  var item = function (id, words, icon, tip, stay) {
    var b = /** @type {HTMLButtonElement} */ (el('button', 'menu-item', words));
    b.type = 'button';
    b.id = id;
    b.setAttribute('role', 'menuitem');
    b.setAttribute('data-icon', icon);
    if (stay) b.setAttribute('data-stay', '');
    b.title = tip;
    b.hidden = true;
    return b;
  };
  var copyAll = setlOn('chat_copy_all') ? item('copyWholeChatBtn', 'Copy the whole chat', 'copy',
    'Every message of this chat, with who wrote it and when, to paste into an email or a document', true) : null;
  var print = setlOn('chat_print') ? item('printChatBtn', 'Print this chat', 'pdf',
    'The whole chat laid out for paper; choose Save as PDF in the print window for a file', false) : null;
  var cost = setlOn('chat_cost') ? item('chatCostBtn', 'What this chat cost', 'money',
    'What the models cost for this chat over the last 30 days, split by what they did', false) : null;
  if (!copyAll && !print && !cost) return;
  var link = $('copyChatLinkBtn');
  var after = link && link.parentNode === menu ? link.nextSibling : null;
  if (copyAll) menu.insertBefore(copyAll, after);
  if (print) menu.insertBefore(print, after);
  var rule = $('deleteChatRule');
  if (cost) menu.insertBefore(cost, rule && rule.parentNode === menu ? rule : null);
  if (RM && RM.dress) RM.dress(menu);

  /** The open chat, when it has been saved and has words in it. */
  var here = function () {
    var chat = CHATS && CHATS.active ? chatById(CHATS.active) : null;
    if (!chat || chat.draft) return null;
    var tr = $('transcript');
    return tr && tr.querySelector('.turn') ? chat : null;
  };
  var draw = function () {
    var chat = here();
    var answered = !!chat && !!document.querySelector('#transcript .turn:not(.user)');
    if (copyAll) copyAll.hidden = !chat;
    if (print) print.hidden = !chat;
    if (cost) cost.hidden = !answered;
  };
  if (btn) btn.addEventListener('click', draw, true);
  draw();

  if (copyAll) {
    var copyItem = copyAll;
    copyItem.addEventListener('click', function () {
      var chat = here();
      if (!chat) { closeMenu(); return; }
      var title = String(chat.title || 'Chat');
      var was = 'Copy the whole chat';
      var count = 0;
      var words = setlWholeChat(chat.id).then(function (rows) {
        count = rows.filter(function (r) { return String((r && r.text) || '').trim(); }).length;
        return setlChatWords(title, rows);
      });
      if (RM && RM.label) RM.label(copyItem, 'Copying…');
      setlCopy(words).then(function (ok) {
        return words.then(function (text) {
          if (!ok) {
            // A phone that will not let the page write its clipboard: the words as a file instead.
            setlSave(title, text);
            setlSay(copyItem, 'Saved as a file instead', was, closeMenu);
          } else {
            setlSay(copyItem, 'Copied ' + count + (count === 1 ? ' message' : ' messages'), was, closeMenu);
          }
          setlUsed('chat_copy_all', 'copied', count + ' messages');
        });
      }).catch(function (err) {
        setlSay(copyItem, 'Not copied: ' + String((err && err.message) || 'it could not be read'), was, closeMenu);
      });
    });
  }

  if (print) {
    print.addEventListener('click', function () {
      var chat = here();
      if (!chat) return;
      var title = String(chat.title || 'Chat');
      // Opened on the press, so no browser takes it for a pop-up, and filled once the chat is read. Where no
      // window opens, in the phone app above all, the chat comes as a PDF (`RouhPaper`, above).
      var w = window.RouhPaper.must() ? null : window.open('', '_blank');
      if (!w) {
        window.RouhPaper.chat(chat.id, title, function () { setlUsed('chat_print', 'printed', 'as a PDF'); });
        return;
      }
      var win = w;
      win.document.title = title;
      win.document.body.textContent = 'Reading the chat…';
      setlWholeChat(chat.id).then(function (rows) {
        var html = '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>' + setlEsc(title) + '</title>' +
          '<meta name="viewport" content="width=device-width, initial-scale=1"><style>' +
          'body{font:15px/1.5 system-ui,-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;color:#111;background:#fff;max-width:46rem;margin:2rem auto;padding:0 16px}' +
          'h1{font-size:1.4rem;margin:0 0 .25rem}.made{color:#555;margin:0 0 1.5rem;font-size:.85rem}' +
          '.m{margin:0 0 1.1rem;break-inside:avoid-page}.who{font-weight:600;font-size:.85rem;color:#333}.who span{font-weight:400;color:#666}' +
          '.t{white-space:pre-wrap;margin:.2rem 0 0}.you .t{padding-left:.75rem;border-left:3px solid #ccc}' +
          '@media print{body{margin:0 auto}}</style></head><body><h1>' + setlEsc(title) + '</h1>' +
          '<p class="made">Printed from Rouh, ' + setlEsc(setlWhen(Date.now())) + '</p>';
        var n = 0, day = '';
        rows.forEach(function (r) {
          var text = String((r && r.text) || '').trim();
          if (!text) return;
          n += 1;
          // The date once, where it changes; each message after it only its time.
          var d = typeof r.ts === 'number' ? new Date(r.ts < 1e12 ? r.ts * 1000 : r.ts) : new Date(String(r.ts || ''));
          var on = isNaN(d.getTime()) ? '' : d.toDateString();
          var at = on && on === day ? d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }) : setlWhen(r.ts);
          day = on;
          html += '<div class="m' + (r.role === 'user' ? ' you' : '') + '"><div class="who">' + setlEsc(setlWho(r)) +
            ' <span>' + setlEsc(at) + '</span></div><p class="t">' + setlEsc(text) + '</p></div>';
        });
        html += '</body></html>';
        win.document.open();
        win.document.write(html);
        win.document.close();
        setlUsed('chat_print', 'printed', n + ' messages');
        setTimeout(function () { try { win.focus(); win.print(); } catch (err) { /* the window stays, to print by hand */ } }, 300);
      }).catch(function () {
        win.document.body.textContent = 'The chat could not be read just now. Close this window and press Print this chat again.';
      });
    });
  }

  if (cost) {
    cost.addEventListener('click', function () {
      var chat = here();
      if (!chat) return;
      // What the models cost (app/orb_costs.js), gone straight down to this chat: the same screen the cost beside
      // the circle opens, with this chat chosen and the whole of it one press up its trail.
      window.dispatchEvent(new CustomEvent('rouh:costs', { detail: { filters: [['origin', 'chat:' + chat.id]] } }));
      setlUsed('chat_cost', 'opened', String(chat.title || '').slice(0, 80));
    });
  }
}());

/* page_words: Copy the page's words, in the Share menu of a page on the canvas (`GET /api/first-settled/page-words`). */
(function setlPageWords() {
  if (!setlOn('page_words')) return;
  var menu = $('shareMenu'), first = $('shareChatLink');
  if (!menu || !first) return;
  var b = /** @type {HTMLButtonElement} */ (el('button', 'menu-item', 'Copy the page’s words'));
  b.type = 'button';
  b.id = 'pageWordsBtn';
  b.setAttribute('role', 'menuitem');
  b.setAttribute('data-icon', 'copy');
  b.setAttribute('data-stay', '');
  b.title = 'The page’s words, its headings, lists and tables as plain lines, to paste into an email or a message';
  b.hidden = true;
  menu.insertBefore(b, first.nextSibling);
  var RM = /** @type {any} */ (window).RouhMenu;
  if (RM && RM.dress) RM.dress(menu);
  // The page as Ask AI names it (`askDoc` in runs.js): a workspace page's path, and only an HTML page.
  var doc = function () {
    var at = String((CANVAS && CANVAS.at) || '').split('?')[0];
    if (at.indexOf('/workspace/') !== 0 || at.indexOf('/workspace/_task/') === 0) return '';
    // The file itself, when the address was its clean one, as Share and PDF read it (`shareRel`).
    if (CANVAS.page) at = String(CANVAS.page);
    var rel = at.slice('/workspace/'.length).split('?')[0];
    if (!/\.html?$/i.test(rel)) return '';
    try { return decodeURIComponent(rel); } catch (err) { return ''; }
  };
  var share = $('shareBtn');
  var closeMenu = function () { if (!menu.hidden && share) share.click(); };
  var draw = function () { b.hidden = !doc(); };
  if (share) share.addEventListener('click', draw, true);
  b.addEventListener('click', function () {
    var at = doc();
    if (!at) { closeMenu(); return; }
    var was = 'Copy the page’s words';
    var count = 0;
    var words = fetch('/api/first-settled/page-words?doc=' + encodeURIComponent(at), { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) {
        return r.json().then(function (j) { if (!r.ok) throw new Error((j && j.error) || 'it could not be read'); return j; });
      })
      .then(function (j) { count = Number(j.lines) || 0; return String(j.words || ''); });
    if (RM && RM.label) RM.label(b, 'Copying…');
    setlCopy(words).then(function (ok) {
      return words.then(function (text) {
        var parts = at.split('/').filter(Boolean);
        var name = parts.length > 1 ? parts[parts.length - 2] : 'Page';
        if (!ok) { setlSave(name, text); setlSay(b, 'Saved as a file instead', was, closeMenu); }
        else setlSay(b, 'Copied the page’s words', was, closeMenu);
        setlUsed('page_words', 'copied', at.slice(0, 90) + ' (' + count + ' lines)');
      });
    }).catch(function (err) {
      setlSay(b, 'Not copied: ' + String((err && err.message) || 'it could not be read'), was, closeMenu);
    });
  });
}());

/* --- end piece C --- */


/* --- piece D: changes how you work ---
   - reply_down: the Down arrow in an empty message box goes to the newest answer's suggested replies; the
     arrows move between them, Enter sends one as its press does, Up from the first or Escape goes back.
   - chat_new_tab: Ctrl or Cmd and a press, or the middle button, on a chat in the list opens it in a new
     browser tab, as a link does on any web page.
   - text_drop: words or a link dragged onto the chat (from another tab, an app or an answer) go into the box.
   - drop_on_chat: a file dropped on a chat in the list opens that chat and goes with its next message.
   - page_keys: Page Up and Page Down move through the chat while the cursor is in the message box. */

/** @param {string} name */
function settledD(name) { return !!(window.RouhSettled && window.RouhSettled.on(name)); }
/** @param {string} name @param {string} event @param {string} [detail] */
function settledDUsed(name, event, detail) { if (window.RouhSettled) window.RouhSettled.used(name, event, detail); }

/* reply_down */

/** Whether the replies were reached with the keyboard, so Enter on one counts as this gene's. */
var REPLY_DOWN = { armed: false };

/** The buttons of the newest suggested replies still open on the screen. @returns {HTMLButtonElement[]} */
function replyDownButtons() {
  var t = $('transcript');
  if (!t) return [];
  var offers = t.querySelectorAll('.rp.is-open');
  for (var i = offers.length - 1; i >= 0; i--) {
    var b = Array.prototype.filter.call(offers[i].querySelectorAll('.rp-list .rp-opt:not([disabled])'),
      function (/** @type {HTMLElement} */ n) { return n.getClientRects().length > 0; });
    if (b.length) return /** @type {HTMLButtonElement[]} */ (b);
  }
  return [];
}

if (settledD('reply_down')) {
  (function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    var t = $('transcript');
    if (!box || !t) return;
    box.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowDown' || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.isComposing || e.defaultPrevented) return;
      if (!box || box.value) return;
      var opts = replyDownButtons();
      if (!opts.length) return;
      e.preventDefault();
      REPLY_DOWN.armed = true;
      opts[0].focus({ preventScroll: true });
      // Low in the chat, clear of a card pinned at its head; only the chat's own part scrolls (a scrollIntoView
      // would move the parts around it too, on a phone the whole screen).
      var scroller = t ? plainScroller(t) : null;
      if (scroller) {
        // Inside what shows of the chat's part (cards over the chat can leave it short): the replies' last line
        // at its foot when they all fit, else the first reply at its head.
        var sr = scroller.getBoundingClientRect();
        var form = box.closest('.composer') || box;
        var foot = Math.min(sr.bottom, window.innerHeight, form.getBoundingClientRect().top) - 8;
        var first = opts[0].getBoundingClientRect(), last = opts[opts.length - 1].getBoundingClientRect();
        var by = Math.round(last.bottom - first.top < foot - sr.top - 8 ? last.bottom - foot : first.top - (sr.top + 8));
        if (by < 0) shared.stick = false;
        scroller.scrollTop += by;
      }
      settledDUsed('reply_down', 'went', opts.length + (opts.length === 1 ? ' reply' : ' replies'));
    });
    t.addEventListener('keydown', function (e) {
      var at = /** @type {HTMLElement} */ (e.target);
      if (!at || !at.classList || !at.classList.contains('rp-opt') || e.altKey || e.ctrlKey || e.metaKey) return;
      var list = Array.prototype.slice.call(/** @type {HTMLElement} */ (at.parentNode).querySelectorAll('.rp-opt:not([disabled])'));
      var i = list.indexOf(at);
      if (e.key === 'Escape' || (e.key === 'ArrowUp' && i === 0)) {
        e.preventDefault();
        e.stopPropagation();
        REPLY_DOWN.armed = false;
        if (box) box.focus();
        return;
      }
      if (e.key === 'ArrowDown' || e.key === 'ArrowRight') { e.preventDefault(); if (i < list.length - 1) list[i + 1].focus(); return; }
      if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') { e.preventDefault(); if (i > 0) list[i - 1].focus(); }
    });
    // Enter on a reply is the button's own click, with no pointer: counted only when the Down arrow led there.
    t.addEventListener('click', function (e) {
      var at = /** @type {HTMLElement} */ (e.target);
      var b = at && at.closest ? at.closest('.rp-opt') : null;
      if (!b || !REPLY_DOWN.armed) return;
      REPLY_DOWN.armed = false;
      // Mini Me's put words in the box and send nothing.
      if (/** @type {MouseEvent} */ (e).detail === 0 && !b.classList.contains('cos-opt')) settledDUsed('reply_down', 'sent', String(b.textContent || '').slice(0, 80));
    }, true);
  }());
}

/* chat_new_tab */

/** The chat a press landed on in the Chats list, or ''. @param {EventTarget | null} t */
function chatNewTabId(t) {
  var n = /** @type {HTMLElement | null} */ (t);
  var row = n && n.closest ? n.closest('.chm-card[data-chat] .chm-row') : null;
  var card = row ? /** @type {HTMLElement | null} */ (row.closest('.chm-card')) : null;
  return card ? String(card.getAttribute('data-chat') || '') : '';
}

/** @param {string} id */
function chatNewTabOpen(id) {
  window.open(location.origin + '/chat/' + encodeURIComponent(id), '_blank', 'noopener');
  settledDUsed('chat_new_tab', 'opened', 'a chat in a new tab');
}

if (settledD('chat_new_tab')) {
  document.addEventListener('click', function (e) {
    if (!(e.ctrlKey || e.metaKey) || e.button !== 0) return;
    var id = chatNewTabId(e.target);
    if (!id) return;
    e.preventDefault();
    e.stopPropagation();
    chatNewTabOpen(id);
  }, true);
  // The middle button: its press would start the browser's scrolling, and its click is an auxclick.
  document.addEventListener('mousedown', function (e) { if (e.button === 1 && chatNewTabId(e.target)) e.preventDefault(); }, true);
  document.addEventListener('auxclick', function (e) {
    if (e.button !== 1) return;
    var id = chatNewTabId(e.target);
    if (!id) return;
    e.preventDefault();
    e.stopPropagation();
    chatNewTabOpen(id);
  }, true);
}

/* text_drop */

/** Whether a drag carries words or a link and no file. @param {DragEvent} e */
function textDropCarries(e) {
  var dt = e.dataTransfer;
  if (!dt) return false;
  var types = Array.prototype.slice.call(dt.types || []);
  if (types.indexOf('Files') >= 0) return false;
  return types.indexOf('text/plain') >= 0 || types.indexOf('text/uri-list') >= 0;
}

/** A drag that began on something of Rouh's own that moves (a tab on the left, a row), not on words. */
var TEXT_DROP = { inside: false, timer: 0 };

if (settledD('text_drop')) {
  (function () {
    var col = $('chatCol');
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    if (!col || !box) return;
    var form = box.closest('.composer');
    var lit = function (/** @type {boolean} */ on) { if (form) form.classList.toggle('sd-drop-here', on); };
    document.addEventListener('dragstart', function (e) {
      var t = /** @type {HTMLElement} */ (e.target);
      TEXT_DROP.inside = !!(t && t.closest && t.closest('[draggable="true"]'));
    }, true);
    document.addEventListener('dragend', function () { TEXT_DROP.inside = false; lit(false); }, true);
    ['dragenter', 'dragover'].forEach(function (kind) {
      col.addEventListener(kind, function (ev) {
        var e = /** @type {DragEvent} */ (ev);
        if (TEXT_DROP.inside || !textDropCarries(e) || e.target === box) return;
        e.preventDefault();
        if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
        lit(true);
        window.clearTimeout(TEXT_DROP.timer);
        TEXT_DROP.timer = window.setTimeout(function () { lit(false); }, 300);
      });
    });
    col.addEventListener('drop', function (e) {
      if (TEXT_DROP.inside || !textDropCarries(e) || e.target === box || !box) return;
      e.preventDefault();
      lit(false);
      var dt = e.dataTransfer;
      var link = String((dt && dt.getData('text/uri-list')) || '').split(/\r?\n/)
        .filter(function (l) { return l && l.charAt(0) !== '#'; })[0] || '';
      var words = String((dt && dt.getData('text/plain')) || '').trim() || link.trim();
      if (!words) return;
      var had = box.value;
      box.value = had + (had && !/\s$/.test(had) ? ' ' : '') + words;
      box.dispatchEvent(new Event('input', { bubbles: true }));
      box.focus();
      box.setSelectionRange(box.value.length, box.value.length);
      settledDUsed('text_drop', 'dropped', link && words === link.trim() ? 'a link' : words.length + ' characters');
    });
  }());
}

/* drop_on_chat */

/** @type {{over: HTMLElement | null, timer: number}} */
var DROP_ON = { over: null, timer: 0 };

if (settledD('drop_on_chat')) {
  (function () {
    var list = $('chomeList');
    if (!list) return;
    var mark = function (/** @type {HTMLElement | null} */ card) {
      if (DROP_ON.over && DROP_ON.over !== card) DROP_ON.over.classList.remove('sd-drop-on');
      DROP_ON.over = card;
      if (card) card.classList.add('sd-drop-on');
    };
    var cardOf = function (/** @type {EventTarget | null} */ t) {
      var n = /** @type {HTMLElement | null} */ (t);
      return n && n.closest ? /** @type {HTMLElement | null} */ (n.closest('.chm-card[data-chat]')) : null;
    };
    var over = function (/** @type {DragEvent} */ e) {
      var card = cardOf(e.target);
      if (!dropHasFiles(e) || !card) { mark(null); return; }
      // Over a chat, the chat's own outline says where it goes: the column's "Drop files to attach", which
      // means the chat that is open, stays away.
      e.preventDefault();
      e.stopPropagation();
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
      var zone = $('dropZone');
      if (zone) zone.hidden = true;
      mark(card);
      window.clearTimeout(DROP_ON.timer);
      DROP_ON.timer = window.setTimeout(function () { mark(null); }, 300);
    };
    list.addEventListener('dragenter', over);
    list.addEventListener('dragover', over);
    // Before the chat's column takes the drop for the chat that is open (app/attachments.js).
    list.addEventListener('drop', function (e) {
      var card = cardOf(e.target);
      mark(null);
      if (!dropHasFiles(e) || !card) return;
      var id = String(card.getAttribute('data-chat') || '');
      var files = Array.prototype.slice.call((e.dataTransfer && e.dataTransfer.files) || []);
      if (!id || !files.length) return;
      e.preventDefault();
      e.stopPropagation();
      var zone = $('dropZone');
      if (zone) zone.hidden = true;
      var title = card.querySelector('.chm-title');
      var named = String(title ? title.textContent : 'a chat').slice(0, 60);
      // Opened as a press on it opens it, the list put away; then the files go to its box.
      var row = /** @type {HTMLElement | null} */ (card.querySelector('.chm-row'));
      if (row) row.click(); else openChat(id);
      // The chat is drawn a moment after it is opened; the files then go to its box, as a paste of files does.
      window.setTimeout(function () {
        if (dropInto(files)) settledDUsed('drop_on_chat', 'dropped', files.length + (files.length === 1 ? ' file on ' : ' files on ') + named);
      }, 250);
    });
  }());
}

/* page_keys */

var PAGE_KEYS = { told: 0 };

if (settledD('page_keys')) {
  (function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
    if (!box) return;
    box.addEventListener('keydown', function (e) {
      if ((e.key !== 'PageUp' && e.key !== 'PageDown') || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.isComposing) return;
      // A box long enough to scroll keeps the keys for itself.
      if (!box || box.scrollHeight > box.clientHeight + 2) return;
      var t = $('transcript');
      var scroller = t ? plainScroller(t) : null;
      if (!scroller) return;
      e.preventDefault();
      var up = e.key === 'PageUp';
      if (up) shared.stick = false;
      // A screenful less a few lines, of what shows of the chat: the chat's own part can be drawn taller than
      // its box says while its setup card is pinned over it, so the window's height is the measure.
      var seen = Math.min(window.innerHeight, Math.max(scroller.clientHeight, scroller.parentElement ? scroller.parentElement.clientHeight : 0));
      scroller.scrollTop += (up ? -1 : 1) * Math.max(80, Math.round(seen * 0.7));
      if (Date.now() - PAGE_KEYS.told > 60000) { PAGE_KEYS.told = Date.now(); settledDUsed('page_keys', 'paged', up ? 'up' : 'down'); }
    });
  }());
}

/* --- end piece D --- */


/* ---------- Night 81: handy in the first hours (`rouh/first_handy.py`) ----------

   Told which are on in `#rouhFirstHandy`; each use is told to the server (`POST /api/first-handy`).
   app/attachments.js, app/chathome.js, app/reading.js and app/search.js ask through `window.RouhHandy`. */

/** @type {{on: string[]}} */
var HANDY = (function () {
  try {
    var node = document.getElementById('rouhFirstHandy');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function handyOn(name) { return HANDY.on.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] */
function handyUsed(name, event, detail) {
  if (!handyOn(name)) return;
  gentleFetch('/api/first-handy', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** The chat's message box. @returns {HTMLTextAreaElement | null} */
function handyBox() { return /** @type {HTMLTextAreaElement | null} */ ($('input')); }

/* --- invisible, and what a paste does: paste_table, link_clean, link_over --- */

/** What only says where an address was copied from; "si" only where it is known to be that. */
var HANDY_TAIL = /^(?:utm_\w+|fbclid|gclid|dclid|gbraid|wbraid|msclkid|yclid|twclid|ttclid|igshid|igsh|mc_cid|mc_eid|_hsenc|_hsmi|mkt_tok|vero_id)$/i;
var HANDY_SI = /^https?:\/\/(?:[\w-]+\.)?(?:youtube\.com|youtu\.be|spotify\.com)\//i;

/** An address without its tracking tail, every other character as it was. @param {string} url */
function handyClean(url) {
  var hash = url.indexOf('#'), end = hash < 0 ? '' : url.slice(hash), head = hash < 0 ? url : url.slice(0, hash);
  var q = head.indexOf('?');
  if (q < 0) return url;
  var kept = head.slice(q + 1).split('&').filter(function (part) {
    var key = part.split('=')[0];
    return !(HANDY_TAIL.test(key) || (key === 'si' && HANDY_SI.test(url)));
  });
  return head.slice(0, q) + (kept.length ? '?' + kept.join('&') : '') + end;
}

/** The cells of the one table a copy holds, or null when it is not one: at least two rows and two columns.
 * @param {string} html @returns {string[][] | null} */
function handyCells(html) {
  if (!/<table[\s>]/i.test(html)) return null;
  var doc = new DOMParser().parseFromString(html, 'text/html');
  var tables = doc.querySelectorAll('table');
  if (tables.length !== 1) return null;
  var table = tables[0], all = (doc.body.textContent || '').replace(/\s+/g, ''), mine = (table.textContent || '').replace(/\s+/g, '');
  // Words round the table make it a page with a table in it, which is pasted as it always was.
  if (!mine || mine.length < all.length * 0.9) return null;
  /** @type {string[][]} */
  var rows = [];
  Array.prototype.forEach.call(table.rows, function (/** @type {HTMLTableRowElement} */ tr) {
    /** @type {string[]} */
    var row = [];
    Array.prototype.forEach.call(tr.cells, function (/** @type {HTMLTableCellElement} */ c) {
      row.push((c.textContent || '').replace(/\s+/g, ' ').trim().replace(/\|/g, '¦'));
      for (var i = 1; i < Math.min(c.colSpan || 1, 50); i++) row.push('');
    });
    if (row.some(Boolean)) rows.push(row);
  });
  var wide = Math.max.apply(null, [0].concat(rows.map(function (r) { return r.length; })));
  if (rows.length < 2 || wide < 2 || rows.length > 300) return null;
  rows.forEach(function (r) { while (r.length < wide) r.push(''); });
  return rows;
}

if (handyOn('paste_table') || handyOn('link_clean') || handyOn('link_over')) {
  window.addEventListener('paste', function (e) {
    var box = handyBox();
    if (!box || e.target !== box || !e.clipboardData) return;
    var text = e.clipboardData.getData('text/plain') || '';
    var from = box.selectionStart, to = box.selectionEnd;
    var one = text.trim();
    if (/^https?:\/\/\S+$/i.test(one)) {
      var clean = handyOn('link_clean') ? handyClean(one) : one;
      var picked = box.value.slice(from, to), words = picked.trim();
      if (handyOn('link_over') && words && !/[\n\[\]]/.test(words) && !/^https?:\/\//i.test(words)) {
        e.preventDefault();
        e.stopImmediatePropagation();
        var lead = picked.slice(0, picked.indexOf(words)), tail = picked.slice(lead.length + words.length);
        // A bracket in the address would end the link early.
        warmPut(box, from, to, lead + '[' + words + '](' + clean.replace(/\(/g, '%28').replace(/\)/g, '%29') + ')' + tail);
        handyUsed('link_over', 'linked', words.slice(0, 60));
        if (clean !== one) handyUsed('link_clean', 'cleaned', one.length - clean.length + ' characters off');
        return;
      }
      if (clean === one) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      // The whole address first, then the clean one over it: one Undo gives the whole address back.
      warmPut(box, from, to, one);
      warmPut(box, from, from + one.length, clean);
      handyUsed('link_clean', 'cleaned', one.length - clean.length + ' characters off');
      return;
    }
    if (!handyOn('paste_table')) return;
    var rows = handyCells(e.clipboardData.getData('text/html') || '');
    if (!rows) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    var line = function (/** @type {string[]} */ r) { return '| ' + r.join(' | ') + ' |'; };
    var before = box.value.slice(0, from), after = box.value.slice(to);
    warmPut(box, from, to, (before && !/\n\n$/.test(before) ? (/\n$/.test(before) ? '\n' : '\n\n') : '')
      + [line(rows[0]), line(rows[0].map(function () { return '---'; }))].concat(rows.slice(1).map(line)).join('\n')
      + (/^\n/.test(after) ? '\n' : '\n\n'));
    handyUsed('paste_table', 'pasted', rows.length + ' rows, ' + rows[0].length + ' columns');
  }, true);
}

/* screen_awake: the screen's own wait before it dims is held off while an answer is written or spoken or the
   microphone hears somebody, and half a minute after. The browser lets go by itself when the page is hidden. */

if (handyOn('screen_awake') && /** @type {any} */ (navigator).wakeLock) {
  (function () {
    /** @type {any} */
    var held = null;
    var asking = false, last = 0, began = 0, told = false;
    var look = function () {
      var now_ = Date.now();
      var busy = S.busy || S.dictating || S.state === 'speaking' || S.state === 'thinking';
      if (busy) {
        if (!began) { began = now_; told = false; }
        last = now_;
        if (!told && held && now_ - began >= 30000) { told = true; handyUsed('screen_awake', 'kept', S.dictating ? 'dictating' : S.state); }
      } else began = 0;
      var want = document.visibilityState === 'visible' && now_ - last < 30000;
      if (want && !held && !asking) {
        asking = true;
        /** @type {any} */ (navigator).wakeLock.request('screen').then(function (/** @type {any} */ lock) {
          asking = false;
          held = lock;
          lock.addEventListener('release', function () { if (held === lock) held = null; });
        }, function () { asking = false; });
      } else if (!want && held) { var was = held; held = null; was.release().catch(function () {}); }
    };
    window.setInterval(look, 2000);
    document.addEventListener('visibilitychange', look);
  }());
}

/* file_once */

/** Whether these files wait to be compared with what is attached: true when `then` is given the ones to keep
 * a moment later, false when nothing here could be a second copy.
 * @param {File[]} list @param {any[]} had @param {(keep: File[]) => void} then */
function handyFileOnce(list, had, then) {
  if (!handyOn('file_once')) return false;
  /** @type {{file: File, rec: any}[]} */
  var there = had.filter(function (a) { return a.file && a.status !== 'failed'; }).map(function (a) { return { file: a.file, rec: a }; });
  var alike = function (/** @type {File} */ f, /** @type {number} */ i) {
    return !!f.size && (there.some(function (h) { return h.file.size === f.size; })
      || list.some(function (o, n) { return n < i && o.size === f.size; }));
  };
  if (!list.some(alike)) return false;
  var bytes = function (/** @type {File} */ f) { return f.arrayBuffer().then(function (b) { return new Uint8Array(b); }); };
  /** @param {File} a @param {File} b @returns {Promise<boolean>} */
  var same = function (a, b) {
    if (a.size !== b.size) return Promise.resolve(false);
    // A very big one by its name and its last change, never read whole twice.
    if (a.size > 64 * 1024 * 1024) return Promise.resolve(a.name === b.name && a.lastModified === b.lastModified);
    return Promise.all([bytes(a), bytes(b)]).then(function (two) {
      for (var i = 0; i < two[0].length; i++) if (two[0][i] !== two[1][i]) return false;
      return true;
    }).catch(function () { return false; });
  };
  /** @type {File[]} */
  var keep = [];
  var spared = 0;
  var step = function (/** @type {number} */ i) {
    if (i >= list.length) {
      then(keep);
      if (spared) handyUsed('file_once', 'spared', spared + (spared === 1 ? ' file' : ' files'));
      return;
    }
    var f = list[i];
    var others = there.concat(keep.map(function (k) { return { file: k, rec: null }; }));
    Promise.all(others.map(function (o) { return same(o.file, f); })).then(function (are) {
      var at = are.indexOf(true);
      if (at < 0) keep.push(f);
      else {
        spared += 1;
        var chip = others[at].rec && others[at].rec.chip;
        // After the row is drawn again, on the chip as it then is.
        if (chip) window.setTimeout(function () {
          var now_ = others[at].rec.chip;
          if (!now_) return;
          now_.classList.add('hd-twin');
          window.setTimeout(function () { now_.classList.remove('hd-twin'); }, 1600);
        }, 60);
      }
      step(i + 1);
    });
  };
  step(0);
  return true;
}

/* --- shows up by itself --- */

/** draft_mark: a chat whose box still holds unsent words (kept by app/first_week.js) says Draft.
 * @param {HTMLElement} top @param {HTMLElement} row @param {string} id */
function handyDraft(top, row, id) {
  if (!handyOn('draft_mark') || !id) return;
  var words = '';
  try { words = window.localStorage.getItem('rouh.fw.unsent.' + id) || ''; } catch (err) { return; }
  if (!words.trim()) return;
  var mark = el('span', 'hd-draft', 'Draft');
  mark.title = 'Not sent yet: ' + words.trim().replace(/\s+/g, ' ').slice(0, 120);
  top.insertBefore(mark, top.querySelector('.chm-when'));
  row.addEventListener('click', function () { handyUsed('draft_mark', 'opened', ''); });
}

/* forgot_file */

var HANDY_SAID = new RegExp('\\bi(?:\\u2019ve|\'ve| have| am|\\u2019m|\'m)? (?:just |also )?attach(?:ed|ing)\\b'
  + '|\\b(?:see|find|read|check|open|use|summari[sz]e|translate|review) (?:the |this |my )?attach(?:ed|ment)\\b'
  + '|\\battached (?:is|are|here|files?|photos?|pictures?|images?|pdf|documents?|docs?|sheets?|spreadsheets?|screenshots?|contracts?|invoices?|letters?|csv|lists?|reports?)\\b'
  + '|\\bin the attachment\\b|(?:^|\\s)(?:прикачен[аои]?|прикачвам|прикачих|прилагам)(?=\\s|[.,:;!]|$)', 'i');

if (handyOn('forgot_file')) {
  (function () {
    var box = handyBox(), form = $('composer'), inBox = $('composerBox');
    if (!box || !form || !inBox) return;
    var t = box, timer = 0, off = false;
    var row = el('div', 'page-about kind-before warm-paste hd-forgot');
    row.hidden = true;
    row.setAttribute('role', 'status');
    row.appendChild(el('p', null, 'No file is attached yet.'));
    var go = /** @type {HTMLButtonElement} */ (el('button', 'ctl small hd-forgot-go', 'Attach a file'));
    go.type = 'button';
    var x = /** @type {HTMLButtonElement} */ (el('button', 'ask-quote-x hd-forgot-x', '×'));
    x.type = 'button';
    x.setAttribute('aria-label', 'Put this line away');
    x.title = 'Put this line away';
    row.append(go, x);
    form.insertBefore(row, inBox);
    var draw = function () {
      var words = t.value;
      if (!words.trim()) off = false;
      row.hidden = off || !!(shared.attached && shared.attached.length) || !HANDY_SAID.test(words)
        || /https?:\/\//i.test(words) || filesHere().length > 0;
    };
    var soon = function () { window.clearTimeout(timer); timer = window.setTimeout(draw, 500); };
    t.addEventListener('input', soon);
    form.addEventListener('submit', function () { row.hidden = true; off = false; soon(); });
    var chips = $('attachRow');
    if (chips) new MutationObserver(soon).observe(chips, { childList: true, attributes: true, attributeFilter: ['hidden'] });
    x.addEventListener('click', function () { off = true; row.hidden = true; t.focus(); });
    go.addEventListener('click', function () {
      var pick = $('fileInput');
      if (!pick) return;
      handyUsed('forgot_file', 'attached', '');
      pick.click();
    });
  }());
}

/* new_since: when this browser last had each chat in front of the person, and the line over what came after. */

/** The time today, the day and the time before that, and the year only when it is another. @param {number} sec */
function handyWhen(sec) {
  var d = new Date(sec * 1000), n = new Date();
  var hm = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
  if (d.toDateString() === n.toDateString()) return hm;
  return d.getDate() + ' ' + SURE_MONTHS[d.getMonth()] + (d.getFullYear() === n.getFullYear() ? '' : ' ' + d.getFullYear()) + ', ' + hm;
}

if (handyOn('new_since')) {
  (function () {
    var tr = $('transcript');
    if (!tr) return;
    var KEY = 'rouh.hd.seen';
    /** @type {Record<string, number>} */
    var seen = {};
    try { seen = JSON.parse(window.localStorage.getItem(KEY) || '{}') || {}; } catch (err) { seen = {}; }
    var here = { chat: '', from: 0, until: 0, put: false };
    var timer = 0, touched = 0;
    // A person already moving the chat is not moved again.
    ['wheel', 'touchmove'].forEach(function (k) { tr && tr.addEventListener(k, function () { touched = Date.now(); }, { passive: true }); });
    var showing = function () {
      return document.visibilityState === 'visible' && !S.switching && chatOnScreen() && CHATS.active
        && String(S.sessionId || '') === String(CHATS.active);
    };
    var draw = function () {
      if (!here.from || tr && tr.querySelector('.hd-since')) return;
      var turns = Array.prototype.slice.call(/** @type {HTMLElement} */ (tr).querySelectorAll(':scope > .turn'));
      var first = -1, answered = false;
      turns.forEach(function (/** @type {HTMLElement} */ n, /** @type {number} */ i) {
        var at = Number(n.getAttribute('data-at') || n.getAttribute('data-hd-at') || 0);
        if (!at || at <= here.from || at > here.until) return;
        if (first < 0) first = i;
        if (n.classList.contains('assistant')) answered = true;
      });
      // Nothing above it, or nothing Rouh said: there is no old part to tell it from.
      if (first < 1 || !answered) return;
      var line = el('p', 'hd-since', 'New since ' + handyWhen(here.from));
      turns[first].before(line);
      // The chat opens at its end: when the new part is taller than the screen, it opens where that part starts.
      if (!here.put && Date.now() - touched > 2000 && line.getBoundingClientRect().top < tr.getBoundingClientRect().top + 48) {
        here.put = true;   // once each time it is opened: a chat drawn again does not move under the reader
        shared.stick = false;
        // Only the chat's own scroller moves; scrollIntoView moves every box around it too.
        tr.scrollTop += line.getBoundingClientRect().top - tr.getBoundingClientRect().top - 52;
      }
      if (window.IntersectionObserver) {
        var watch = new IntersectionObserver(function (rows) {
          if (!rows.some(function (r) { return r.isIntersecting; })) return;
          watch.disconnect();
          handyUsed('new_since', 'seen', (turns.length - first) + ' messages');
        });
        watch.observe(line);
      }
    };
    var look = function () {
      if (!showing()) { here.chat = ''; return; }
      var chat = String(CHATS.active), now_ = Date.now() / 1000;
      if (here.chat !== chat) {
        var from = Number(seen[chat]) || 0;
        // Away under a minute is not away; and what comes after these first seconds is watched as it comes.
        here = { chat: chat, from: from && now_ - from > 60 ? from : 0, until: now_ + 8, put: false };
      }
      draw();
      seen[chat] = now_;
      var ids = Object.keys(seen);
      if (ids.length > 200) ids.sort(function (a, b) { return seen[a] - seen[b]; }).slice(0, ids.length - 200).forEach(function (id) { delete seen[id]; });
      try { window.localStorage.setItem(KEY, JSON.stringify(seen)); } catch (err) { /* kept for this page only */ }
    };
    new MutationObserver(function (changes) {
      changes.forEach(function (c) {
        c.addedNodes.forEach(function (n) {
          if (n instanceof HTMLElement && n.classList.contains('turn') && !n.hasAttribute('data-at')) n.setAttribute('data-hd-at', String(Date.now() / 1000));
        });
      });
      window.clearTimeout(timer);
      timer = window.setTimeout(look, 250);
    }).observe(tr, { childList: true });
    document.addEventListener('visibilitychange', look);
    window.setInterval(look, 5000);
  }());
}

/* chat_money */

/** @type {Record<string, {at: number, said: string}>} */
var HANDY_COST = {};

/** Over what goes with each message, what this chat has cost. @param {HTMLElement} box @param {string} chat */
function handyMoney(box, chat) {
  if (!handyOn('chat_money') || !chat) return;
  var put = function (/** @type {string} */ said) {
    if (!said || !box.isConnected || (box.previousElementSibling && box.previousElementSibling.classList.contains('hd-money'))) return;
    var b = /** @type {HTMLButtonElement} */ (el('button', 'hd-money'));
    b.type = 'button';
    b.appendChild(el('span', null, 'This chat, last 30 days'));
    b.appendChild(el('b', null, said));
    b.title = 'See what it went on';
    b.addEventListener('click', function () {
      handyUsed('chat_money', 'opened', said);
      window.dispatchEvent(new CustomEvent('rouh:costs', { detail: { filters: [['origin', 'chat:' + chat]] } }));
    });
    box.before(b);
  };
  var had = HANDY_COST[chat];
  if (had && Date.now() - had.at < 60000) { window.setTimeout(function () { put(had.said); }, 0); return; }
  fetch('/api/usage/level?period=days30&origin=' + encodeURIComponent('chat:' + chat), { credentials: 'same-origin' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (d) {
      var said = d && d.total && d.total.calls ? String(d.total.said || '') : '';
      // Cents are enough from ten cents up.
      if (/^\D*0\.0/.test(said) === false) said = said.replace(/(\d+\.\d{3,})/, function (m) { return Number(m).toFixed(2); });
      HANDY_COST[chat] = { at: Date.now(), said: said };
      put(said);
    }).catch(function () { /* the panel says the rest without it */ });
}

/* --- tables: table_sort, table_filter, table_total --- */

/** A cell's amount and the unit written with it, or null when it is not one number.
 * @param {string} s @returns {{n: number, unit: string} | null} */
function handyNumber(s) {
  var m = /^([^\d\s(+−-]{0,4})\s*([(+−-]?)\s*([^\d\s(+−-]{0,4})\s*(\d[\d.,'   ]*)\)?\s*([^\d]{0,12})$/.exec(String(s || '').trim());
  if (!m) return null;
  var d = m[4].replace(/['   ]/g, '').replace(/[.,]$/, '');
  var dot = d.lastIndexOf('.'), comma = d.lastIndexOf(',');
  if (dot >= 0 && comma >= 0) d = dot > comma ? d.replace(/,/g, '') : d.replace(/\./g, '').replace(',', '.');
  else if (comma >= 0) d = /^\d{1,3}(,\d{3})+$/.test(d) ? d.replace(/,/g, '') : d.replace(',', '.');
  else if (/^\d{1,3}(\.\d{3}){2,}$/.test(d)) d = d.replace(/\./g, '');
  if (!/^\d+(\.\d+)?$/.test(d)) return null;
  return { n: (/[(−-]/.test(m[2]) ? -1 : 1) * Number(d), unit: (m[1] + m[3] + m[5]).trim() };
}

/** @param {HTMLTableCellElement | undefined} c */
function handyCell(c) { return c ? (c.textContent || '').replace(/\s+/g, ' ').trim() : ''; }

/** The rows under a table's heading. @param {HTMLTableElement} table @returns {HTMLTableRowElement[]} */
function handyRows(table) {
  return Array.prototype.filter.call(table.rows, function (/** @type {HTMLTableRowElement} */ r) { return !r.closest('thead'); });
}

/** A row that adds the others up stays last. @param {HTMLTableRowElement} r */
function handyTotalRow(r) { return /^(?:grand |sub)?(?:total|sum|общо|всичко|сума)\b|^(?:общо|всичко|сума)/i.test(handyCell(r.cells[0])); }

/** Sorts a table by a column: up, then down, then the order it came in. @param {HTMLButtonElement} b */
function handySort(b) {
  var th = /** @type {HTMLTableCellElement | null} */ (b.closest('th'));
  var table = /** @type {HTMLTableElement | null} */ (b.closest('table'));
  var body = table && table.tBodies[0];
  if (!th || !table || !body) return;
  var col = th.cellIndex, was = th.getAttribute('aria-sort') || 'none';
  var next = was === 'none' ? 'ascending' : was === 'ascending' ? 'descending' : 'none';
  var rows = handyRows(table);
  rows.forEach(function (r, i) { if (!r.dataset.hdAt) r.dataset.hdAt = String(i + 1); });
  table.querySelectorAll('th[aria-sort]').forEach(function (h) { h.removeAttribute('aria-sort'); });
  if (next !== 'none') th.setAttribute('aria-sort', next);
  var words = rows.map(function (r) { return handyCell(r.cells[col]); }).filter(Boolean);
  var most = function (/** @type {(s: string) => boolean} */ is) { return words.length > 0 && words.filter(is).length >= words.length * 0.7; };
  var day = function (/** @type {string} */ s) { return /\d{4}|\d{1,2} [a-z]{3}|[a-z]{3,9} \d{1,2}/i.test(s) && /[-\/ ]/.test(s) ? Date.parse(s) : NaN; };
  /** @type {(s: string) => number} */
  var num = most(function (s) { return handyNumber(s) !== null; }) ? function (s) { var g = handyNumber(s); return g ? g.n : NaN; }
    : most(function (s) { return !isNaN(day(s)); }) ? day : function () { return NaN; };
  var way = next === 'descending' ? -1 : 1;
  rows.sort(function (a, z) {
    var ta = handyTotalRow(a), tz = handyTotalRow(z);
    if (ta !== tz) return ta ? 1 : -1;
    var back = Number(a.dataset.hdAt) - Number(z.dataset.hdAt);
    if (next === 'none' || ta) return back;
    var sa = handyCell(a.cells[col]), sz = handyCell(z.cells[col]), na = num(sa), nz = num(sz);
    // An empty cell, or a word among numbers, goes last whichever way it is sorted.
    if (!sa || !sz) return sa ? -1 : sz ? 1 : back;
    if (isNaN(na) !== isNaN(nz)) return isNaN(na) ? 1 : -1;
    var by = isNaN(na) ? sa.localeCompare(sz, undefined, { numeric: true, sensitivity: 'base' }) : na - nz;
    return by ? by * way : back;
  });
  rows.forEach(function (r) { body.appendChild(r); });
  handyUsed('table_sort', 'sorted', next);
}

/** Each heading of a finished table a press. @param {HTMLTableElement} table */
function handyHeads(table) {
  if (!table.tHead || !table.tHead.rows[0] || handyRows(table).length < 2 || table.dataset.hdHeads) return;
  table.dataset.hdHeads = '1';
  Array.prototype.forEach.call(table.tHead.rows[0].cells, function (/** @type {HTMLTableCellElement} */ th) {
    if (!handyCell(th) || th.querySelector('a, button')) return;
    var b = /** @type {HTMLButtonElement} */ (el('button', 'hd-sort'));
    b.type = 'button';
    while (th.firstChild) b.appendChild(th.firstChild);
    th.appendChild(b);
  });
}

/** Whether a column's heading says its numbers are not to be added up. @param {string} s */
function handyNoSum(s) {
  return /%|\b(?:years?|dates?|day|month|rate|avg|average|mean|median|per|each|rank|no|nr|id|code|score|rating|age|share|ratio|version|phone|size|unit|step|priority)\b|^#|(?:година|дата|ден|месец|средно|номер|рейтинг)/i.test(s);
}

/** The full-size table's own help: a box that keeps some rows, and what each column of amounts comes to.
 * @param {HTMLElement} dlg @param {HTMLElement} body @param {HTMLTableElement} table */
function handyTableDress(dlg, body, table) {
  var rows = handyRows(table), heads = table.tHead ? table.tHead.rows[0] : null;
  var size = dlg.querySelector('.kn-table-size'), whole = size ? size.textContent || '' : '';
  /** @type {() => void} */
  var sums = function () {};
  if (handyOn('table_total') && heads && rows.length > 1 && !rows.some(handyTotalRow)) {
    var foot = el('p', 'hd-totals');
    var titles = heads;
    sums = function () {
      foot.textContent = '';
      Array.prototype.forEach.call(titles.cells, function (/** @type {HTMLTableCellElement} */ h, /** @type {number} */ col) {
        var name = handyCell(h);
        if (!name || handyNoSum(name)) return;
        var shown = rows.filter(function (r) { return !r.hidden; });
        var cells = rows.map(function (r) { return handyCell(r.cells[col]); }).filter(Boolean);
        var got = cells.map(handyNumber);
        var unit = got[0] ? got[0].unit : '';
        // Every cell one amount in one unit, none a percentage or a year; else its sum would say nothing.
        if (cells.length < 2 || unit.indexOf('%') >= 0 || got.some(function (g) { return !g || g.unit !== unit; })) return;
        if (!unit && got.every(function (g) { return !!g && g.n % 1 === 0 && g.n >= 1900 && g.n <= 2100; })) return;
        var places = 0, sum = 0, sample = '';
        shown.forEach(function (r) {
          var g = handyNumber(handyCell(r.cells[col]));
          if (!g) return;
          sample = sample || handyCell(r.cells[col]);
          sum += g.n;
          places = Math.max(places, (String(g.n).split('.')[1] || '').length);
        });
        if (!sample) return;
        var number = sum.toLocaleString(undefined, { minimumFractionDigits: places && Math.max(2, places), maximumFractionDigits: Math.max(places && 2, places) });
        var said = !unit ? number : /^\d|^[(+−-]\s*\d/.test(sample) ? number + ' ' + unit : unit + (unit.length > 1 ? ' ' : '') + number;
        var b = /** @type {HTMLButtonElement} */ (el('button', 'hd-total'));
        b.type = 'button';
        b.appendChild(el('span', null, name));
        var value = el('b', null, said);
        b.appendChild(value);
        b.title = 'Copy this total';
        b.addEventListener('click', function () {
          setlCopy(Promise.resolve(said)).then(function (ok) {
            value.textContent = ok ? 'Copied' : said;
            window.setTimeout(function () { value.textContent = said; }, 1400);
            if (ok) handyUsed('table_total', 'copied', '');
          });
        });
        foot.appendChild(b);
      });
      if (foot.firstChild) foot.insertBefore(el('span', 'hd-totals-say', 'Each column added up'), foot.firstChild);
      foot.hidden = !foot.firstChild;
    };
    sums();
    if (foot.firstChild) body.after(foot);
  }
  if (handyOn('table_filter') && rows.length >= 8) {
    var q = /** @type {HTMLInputElement} */ (el('input', 'hd-filter'));
    q.type = 'search';
    q.placeholder = 'Keep rows with…';
    q.setAttribute('aria-label', 'Keep only the rows with these words');
    q.autocomplete = 'off';
    var told = false;
    q.addEventListener('input', function () {
      var words = q.value.toLowerCase().split(/\s+/).filter(Boolean), left = 0;
      rows.forEach(function (r) {
        var text = (r.textContent || '').toLowerCase();
        r.hidden = !words.every(function (w) { return text.indexOf(w) >= 0; });
        if (!r.hidden) left += 1;
      });
      if (size) size.textContent = words.length ? left + ' of ' + rows.length + ' rows' : whole;
      sums();
      if (words.length && !told) { told = true; handyUsed('table_filter', 'filtered', rows.length + ' rows'); }
    });
    // Escape empties the box first, and only then closes the table.
    q.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape' || !q.value) return;
      e.preventDefault();
      e.stopPropagation();
      q.value = '';
      q.dispatchEvent(new Event('input'));
    });
    body.before(q);
  }
}

/* --- code_save, and what is put on an answer once it is finished --- */

var HANDY_EXT = /** @type {Record<string, string>} */ ({ python: 'py', py: 'py', javascript: 'js', js: 'js', jsx: 'jsx', typescript: 'ts',
  ts: 'ts', tsx: 'tsx', html: 'html', css: 'css', json: 'json', yaml: 'yaml', yml: 'yml', bash: 'sh', sh: 'sh', shell: 'sh', zsh: 'sh',
  powershell: 'ps1', sql: 'sql', csv: 'csv', xml: 'xml', svg: 'svg', markdown: 'md', md: 'md', java: 'java', kotlin: 'kt', swift: 'swift',
  c: 'c', cpp: 'cpp', 'c++': 'cpp', 'c#': 'cs', csharp: 'cs', go: 'go', rust: 'rs', ruby: 'rb', php: 'php', r: 'r', toml: 'toml', ini: 'ini', ics: 'ics' });

/** @param {Element} box */
function handyCodeSave(box) {
  var code = box.querySelector('code');
  if (!code) return;
  var ext = HANDY_EXT[box.getAttribute('data-lang') || ''] || 'txt';
  var a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([(code.textContent || '').replace(/\n+$/, '') + '\n'], { type: 'text/plain;charset=utf-8' }));
  a.download = 'code from Rouh.' + ext;
  document.body.appendChild(a);
  a.click();
  window.setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  handyUsed('code_save', 'saved', ext);
}

if (handyOn('table_sort') || handyOn('code_save')) {
  (function () {
    var tr = $('transcript');
    if (!tr) return;
    var t = tr, timer = 0;
    var dress = function () {
      if (handyOn('table_sort')) kindTables().forEach(handyHeads);
      if (handyOn('code_save')) t.querySelectorAll('.turn.assistant .code-box').forEach(function (box) {
        if (box.querySelector('.hd-code-save') || !box.querySelector('.code-copy')) return;
        var b = /** @type {HTMLButtonElement} */ (el('button', 'act hd-code-save'));
        b.type = 'button';
        b.title = 'Save as a file';
        b.setAttribute('aria-label', 'Save as a file');
        b.innerHTML = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" '
          + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"/></svg>';
        box.appendChild(b);
      });
    };
    new MutationObserver(function () {
      window.clearTimeout(timer);
      timer = window.setTimeout(dress, 700);
    }).observe(t, { childList: true, subtree: true });
    // One listener for both, so a table opened at full size, which is a copy, sorts too.
    document.addEventListener('click', function (e) {
      var at = e.target instanceof Element ? e.target : null;
      var head = at && /** @type {HTMLButtonElement | null} */ (at.closest('.hd-sort'));
      if (head) { handySort(head); return; }
      var save = at && at.closest('.hd-code-save');
      if (save && save.parentElement) handyCodeSave(save.parentElement);
    });
    window.setTimeout(dress, 1200);
  }());
}

/* files_all */

/** Download all, over the list of a chat's files. @param {HTMLElement} pane @param {number} many */
function handyFilesAll(pane, many) {
  if (!handyOn('files_all') || many < 2) return;
  var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small hd-files-all', 'Download all'));
  b.type = 'button';
  b.addEventListener('click', function () {
    var chat = CHATS.active;
    if (!chat || b.disabled) return;
    b.disabled = true;
    b.textContent = 'Getting them…';
    var back = function (/** @type {string} */ said) {
      b.textContent = said;
      window.setTimeout(function () { b.disabled = false; b.textContent = 'Download all'; }, 2500);
    };
    fetch('/api/first-handy/files?chat=' + encodeURIComponent(chat), { credentials: 'same-origin' }).then(function (r) {
      if (!r.ok) return r.json().then(function (d) { throw new Error(String((d && (d.error || d.why)) || '')); });
      return r.blob();
    }).then(function (blob) {
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'files from Rouh.zip';
      document.body.appendChild(a);
      a.click();
      window.setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
      back('Downloaded');
      handyUsed('files_all', 'saved', many + ' files');
    }).catch(function (err) {
      back('Not downloaded');
      notify((err && err.message) || 'The files could not be read just now. Try again in a moment.', { tone: 'error' });
    });
  });
  pane.appendChild(b);
}

/* chat_links */

/** @type {{chat: string, seq: number}} */
var HANDY_LINKS = { chat: '', seq: 0 };

/** The web addresses in a chat's messages, newest first, each once. @param {any[]} rows
 * @returns {{url: string, said: string, who: string, when: string}[]} */
function handyLinks(rows) {
  /** @type {{url: string, said: string, who: string, when: string}[]} */
  var out = [];
  /** @type {Record<string, boolean>} */
  var had = {};
  rows.slice().reverse().forEach(function (r) {
    var text = String((r && r.text) || '');
    var re = /\[([^\]\n]{1,200})\]\((https?:\/\/[^\s)]+)\)|(https?:\/\/[^\s<>"'`|\]]+)/gi, m;
    while ((m = re.exec(text))) {
      var url = (m[2] || m[3] || '').replace(/[.,;:!?*_]+$/, '');
      if (m[3] && url.slice(-1) === ')' && url.indexOf('(') < 0) url = url.slice(0, -1);
      if (!url || had[url]) continue;
      had[url] = true;
      out.push({ url: url, said: m[1] ? m[1].replace(/[*_`]/g, '') : '', who: setlWho(r), when: handyLinkWhen(r.ts) });
    }
  });
  return out;
}

/** @param {any} ts seconds, or a date's words */
function handyLinkWhen(ts) {
  var sec = typeof ts === 'number' ? (ts < 1e12 ? ts : ts / 1000) : Date.parse(String(ts || '')) / 1000;
  return sec > 0 ? handyWhen(sec) : '';
}

function handyLinksDraw() {
  var pane = $('chatLinksList'), chat = CHATS.active;
  if (!pane || !chat) return;
  var box = pane, seq = ++HANDY_LINKS.seq;
  if (HANDY_LINKS.chat !== chat) box.replaceChildren(el('p', 'fond-files-say', 'Reading the chat…'));
  setlWholeChat(chat).then(function (rows) {
    if (seq !== HANDY_LINKS.seq || chat !== CHATS.active) return;
    HANDY_LINKS.chat = chat;
    var links = handyLinks(rows), ul = el('ul', 'fond-files-ul');
    links.slice(0, 300).forEach(function (k) {
      var li = el('li'), a = /** @type {HTMLAnchorElement} */ (el('a', 'fond-file hd-link'));
      a.href = k.url;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      var bare = k.url.replace(/^https?:\/\/(?:www\.)?/i, '').replace(/\/$/, '');
      var words = el('span', 'fond-file-words');
      words.appendChild(el('span', 'fond-file-name', k.said && k.said !== k.url ? k.said : bare));
      words.appendChild(el('span', 'fond-file-who', (k.said && k.said !== k.url ? bare.split('/')[0] + ', ' : '') + k.who + (k.when ? ', ' + k.when : '')));
      a.appendChild(words);
      a.addEventListener('click', function () { handyUsed('chat_links', 'opened', bare.split('/')[0]); });
      li.appendChild(a);
      ul.appendChild(li);
    });
    if (links.length) box.replaceChildren(ul);
    else box.replaceChildren(el('p', 'fond-files-say', 'No links in this chat.'));
  }).catch(function () {
    if (seq === HANDY_LINKS.seq) box.replaceChildren(el('p', 'fond-files-say', 'The chat could not be read just now. Press Links again.'));
  });
}

if (handyOn('chat_links') && $('chatFind')) {
  (function () {
    var tr = $('transcript');
    var tabs = /** @type {HTMLElement | null} */ (document.querySelector('#chatFind .warm-find-tabs'));
    var done = tabs ? tabs.querySelector('.warm-find-done') : null;
    if (!tr || !tabs || !done) return;
    var chat = tr;
    var t = /** @type {HTMLButtonElement} */ (el('button', 'warm-find-tab', 'Links'));
    t.type = 'button';
    t.id = 'chatFindTabLinks';
    t.setAttribute('role', 'tab');
    t.setAttribute('aria-selected', 'false');
    t.setAttribute('aria-controls', 'chatLinksList');
    t.tabIndex = -1;
    t.hidden = true;
    tabs.insertBefore(t, done);
    var pane = el('div', 'warm-find-listpane fond-files');
    pane.id = 'chatLinksList';
    pane.setAttribute('role', 'tabpanel');
    pane.setAttribute('aria-labelledby', 'chatFindTabLinks');
    pane.hidden = true;
    /** @type {HTMLElement} */ ($('chatFind')).appendChild(pane);
    t.addEventListener('click', function () { findTab('links'); });
    var timer = 0;
    var count = function () {
      t.hidden = !chat.querySelector('.turn .turn-body a[href^="http"], .turn .turn-body a[href^="//"]');
      if (t.hidden && !pane.hidden) findTab('find');
    };
    new MutationObserver(function () {
      window.clearTimeout(timer);
      timer = window.setTimeout(count, 400);
    }).observe(chat, { childList: true, subtree: true });
    count();
  }());
}

/* --- changes how you work: mark_keys, copy_key, chat_step, picture_zoom --- */

if (handyOn('mark_keys')) {
  window.addEventListener('keydown', function (e) {
    var box = handyBox();
    if (!box || e.target !== box || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.isComposing) return;
    var mark = e.code === 'KeyB' ? '**' : e.code === 'KeyI' ? '*' : '';
    var from = box.selectionStart, to = box.selectionEnd, v = box.value;
    // Only over selected words: with none, the keys do what they did.
    if (!mark || from === to || !v.slice(from, to).trim()) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    while (/\s/.test(v[from])) from++;
    while (/\s/.test(v[to - 1])) to--;
    var words = v.slice(from, to), n = mark.length;
    /** How many stars stand on each side: one is italic, two bold, three both. */
    var starsIn = Math.min((/^\**/.exec(words) || [''])[0].length, (/\**$/.exec(words) || [''])[0].length);
    var starsOut = Math.min((/\**$/.exec(v.slice(0, from)) || [''])[0].length, (/^\**/.exec(v.slice(to)) || [''])[0].length);
    var has = function (/** @type {number} */ s) { return n === 2 ? s >= 2 : s === 1 || s === 3; };
    if (words.length > 2 * n && has(starsIn)) {
      warmPut(box, from, to, words.slice(n, -n));
      box.setSelectionRange(from, to - 2 * n);
    } else if (has(starsOut)) {
      warmPut(box, from - n, to + n, words);
      box.setSelectionRange(from - n, to - n);
    } else {
      warmPut(box, from, to, mark + words + mark);
      box.setSelectionRange(from + n, to + n);
    }
    handyUsed('mark_keys', 'marked', n === 2 ? 'bold' : 'italic');
  }, true);
}

/** Whether Alt with a key is free to be Rouh's: not in a box being typed in but the chat's own, empty when the
 * key also types a letter. @param {KeyboardEvent} e @param {boolean} types */
function handyAlt(e, types) {
  if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.isComposing || e.defaultPrevented) return false;
  var at = /** @type {HTMLElement | null} */ (document.activeElement);
  if (at && at.id !== 'input' && (at.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(at.tagName))) return false;
  var box = handyBox();
  if (types && at && at.id === 'input' && box && box.value.trim()) return false;
  return !document.querySelector('dialog[open]');
}

if (handyOn('copy_key')) {
  document.addEventListener('keydown', function (e) {
    if (e.code !== 'KeyC' || !handyAlt(e, true) || !chatOnScreen()) return;
    var all = document.querySelectorAll('#transcript > .turn.assistant');
    for (var i = all.length - 1; i >= 0; i--) {
      var copy = /** @type {HTMLButtonElement | null} */ (all[i].querySelector('.turn-acts .act-copy'));
      if (!copy || copy.disabled) continue;
      e.preventDefault();
      // Its own copy button does it, and shows its tick; out of sight, a line says so.
      copy.click();
      var r = copy.getBoundingClientRect();
      if (!r.width || r.bottom < 0 || r.top > window.innerHeight) notify('Copied Rouh’s newest answer.');
      handyUsed('copy_key', 'copied', '');
      return;
    }
  });
}

if (handyOn('chat_step')) {
  document.addEventListener('keydown', function (e) {
    if ((e.key !== 'PageDown' && e.key !== 'PageUp') || !handyAlt(e, false) || !chatOnScreen()) return;
    // The list as it is drawn, top to bottom; before it has been drawn, the chats the page holds, newest last.
    var ids = Array.prototype.map.call(document.querySelectorAll('#chomeList .chm-card[data-chat]:not(.chm-sub)'),
      function (/** @type {HTMLElement} */ c) { return c.getAttribute('data-chat') || ''; });
    if (ids.length < 2) ids = CHATS.list.map(function (/** @type {any} */ c) { return c.id; }).reverse();
    var at = ids.indexOf(String(CHATS.active || ''));
    var next = at < 0 ? -1 : at + (e.key === 'PageDown' ? 1 : -1);
    e.preventDefault();
    if (next < 0 || next >= ids.length) return;
    openChat(ids[next]);
    handyUsed('chat_step', 'stepped', e.key === 'PageDown' ? 'down' : 'up');
  });
}

if (handyOn('picture_zoom') && $('lightbox') && $('lightboxImg')) {
  (function () {
    var box = /** @type {HTMLElement} */ ($('lightbox')), img = /** @type {HTMLImageElement} */ ($('lightboxImg'));
    box.classList.add('hd-zooms');
    /** @type {DOMRect | null} */
    var flat = null;
    var at = function (/** @type {MouseEvent} */ e) {
      if (!flat) return;
      var x = Math.max(0, Math.min(1, (e.clientX - flat.left) / flat.width)), y = Math.max(0, Math.min(1, (e.clientY - flat.top) / flat.height));
      img.style.transformOrigin = (x * 100).toFixed(2) + '% ' + (y * 100).toFixed(2) + '%';
    };
    var out = function () { flat = null; box.classList.remove('hd-zoomed'); img.style.transformOrigin = ''; };
    img.addEventListener('click', function (e) {
      e.stopPropagation();
      if (flat) { out(); return; }
      flat = img.getBoundingClientRect();
      at(e);
      box.classList.add('hd-zoomed');
      handyUsed('picture_zoom', 'zoomed', '');
    });
    box.addEventListener('pointermove', at);
    // Another picture, or the viewer closed, starts flat.
    new MutationObserver(out).observe(img, { attributes: true, attributeFilter: ['src'] });
  }());
}

window.RouhHandy = { on: handyOn, used: handyUsed, fileOnce: handyFileOnce, draftMark: handyDraft, money: handyMoney };


/* ---------- Night 82: reading, copying and writing in a chat (`rouh/first_smooth.py`) ----------

   Told which are on in `#rouhFirstSmooth`; each use is told to the server (`POST /api/first-smooth`).
   How an answer is drawn (quote_look, marks_look, code_prose) is app/cardblocks.js, which asks
   `window.RouhSmooth`, as app/transcript.js does for Copy and for a stopped answer. */

/** @type {{on: string[]}} */
var SMOOTH = (function () {
  try {
    var node = document.getElementById('rouhFirstSmooth');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function smoOn(name) { return SMOOTH.on.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] */
function smoUsed(name, event, detail) {
  if (!smoOn(name)) return;
  gentleFetch('/api/first-smooth', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* --- what is drawn in a finished answer --- */

/** What is counted as read, once a visit each: it stayed on the screen for two seconds. */
var SMO_READ = /** @type {Record<string, string>} */ ({ quote_look: '.smo-quote', marks_look: '.smo-mark', code_prose: '.smo-words',
  your_time: '.smo-yours-time', your_units: '.smo-yours-unit', colour_dot: '.smo-colour' });

/** @type {IntersectionObserver | null} */
var SMO_EYE = null;
var SMO_TOLD = /** @type {Record<string, boolean>} */ ({});

function smoWatch() {
  var tr = $('transcript');
  if (!tr || !window.IntersectionObserver) return;
  if (!SMO_EYE) SMO_EYE = new IntersectionObserver(function (rows) {
    rows.forEach(function (r) {
      var n = /** @type {any} */ (r.target);
      window.clearTimeout(n.__smoRead);
      if (!r.isIntersecting) return;
      n.__smoRead = window.setTimeout(function () {
        var name = n.__smoName;
        if (SMO_TOLD[name] || !n.isConnected || document.visibilityState !== 'visible') return;
        SMO_TOLD[name] = true;
        smoUsed(name, 'read', '');
      }, 2000);
    });
  });
  var eye = SMO_EYE;
  Object.keys(SMO_READ).forEach(function (name) {
    if (!smoOn(name) || SMO_TOLD[name]) return;
    tr && tr.querySelectorAll('.turn.assistant ' + SMO_READ[name]).forEach(function (x) {
      var n = /** @type {any} */ (x);
      if (n.__smoName) return;
      n.__smoName = name;
      eye.observe(n);
    });
  });
}

/** The pieces of text of an answer that these may touch, never inside what is skipped.
 * @param {Element} body @param {string} skip @param {RegExp} like @returns {Text[]} */
function smoTexts(body, skip, like) {
  var walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
  /** @type {Text[]} */
  var out = [];
  for (var t = walk.nextNode(); t; t = walk.nextNode()) {
    var up = t.parentElement;
    if (up && like.test(String(t.nodeValue || '')) && !up.closest(skip)) out.push(/** @type {Text} */ (t));
  }
  return out;
}

var SMO_SKIP = 'code, pre, a, button, kbd, samp, textarea, .smo-yours, .smo-colour, .tap-choices, .cites, sup, .card-head, .tool';

/* your_time */

/** A zone as it is written: how many minutes it is from UTC, or the place whose clock it follows. */
var SMO_ZONES = /** @type {Record<string, number | string>} */ ({ UTC: 0, GMT: 0, ET: 'America/New_York', EST: 'America/New_York', EDT: 'America/New_York',
  Eastern: 'America/New_York', CT: 'America/Chicago', CST: 'America/Chicago', CDT: 'America/Chicago', Central: 'America/Chicago',
  MT: 'America/Denver', MST: 'America/Denver', MDT: 'America/Denver', Mountain: 'America/Denver', PT: 'America/Los_Angeles',
  PST: 'America/Los_Angeles', PDT: 'America/Los_Angeles', Pacific: 'America/Los_Angeles', BST: 'Europe/London', CET: 'Europe/Paris',
  CEST: 'Europe/Paris', EET: 'Europe/Athens', EEST: 'Europe/Athens', JST: 540, SGT: 480, HKT: 480, AEST: 600, AEDT: 660 });
var SMO_ZONE = '(?:(UTC|GMT|E[SD]?T|C[SD]T|CT|M[SD]?T|P[SD]?T|BST|CES?T|EES?T|JST|SGT|HKT|AE[SD]T)\\b(?:([+-]\\d{1,2})(?::?(\\d{2}))?)?|(Eastern|Central|Mountain|Pacific)(?: [Tt]ime)?\\b)';
var SMO_CLOCK = '(\\d{1,2})(?:[:.](\\d{2}))?\\s?([AaPp]\\.?[Mm]\\.?)?';
var SMO_TIME = new RegExp('(?<![\\d:.,])(?:' + SMO_CLOCK + '\\s?[-–]\\s?)?' + SMO_CLOCK + '\\s?\\(?' + SMO_ZONE + '\\)?', 'g');

var SMO_MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'];
var SMO_MONTH = '(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)';
/** A day as it is written: 8 January 2027, January 8th, 2027. */
var SMO_DAY = '(?:(?:Mon|Tues?|Wed(?:nes)?|Thu(?:rs)?|Fri|Sat(?:ur)?|Sun)(?:day)?,? )?(?:the )?(?:(\\d{1,2})(?:st|nd|rd|th)?(?: of)? ' + SMO_MONTH
  + '|' + SMO_MONTH + ' (\\d{1,2})(?:st|nd|rd|th)?)(?!\\d)(?:,? (\\d{4}))?';

/** The year, month and day a match says, the next one where no year is said; null for no real day.
 * @param {string | undefined} d @param {string | undefined} mo @param {string | undefined} y */
function smoDay(d, mo, y) {
  var month = SMO_MONTHS.findIndex(function (m) { return !!mo && m.indexOf(mo.toLowerCase().slice(0, 3)) === 0; });
  var day = Number(d), now_ = new Date();
  if (month < 0 || !(day >= 1 && day <= 31)) return null;
  var year = y ? Number(y) : now_.getFullYear();
  var at = new Date(year, month, day);
  // "8 January", said in December, is the one to come.
  if (!y && at.getTime() < now_.getTime() - 60 * 86400000) at = new Date(++year, month, day);
  return at.getMonth() === month && at.getDate() === day ? { y: year, m: month, d: day } : null;
}

/** Minutes a place's clock is ahead of UTC at a moment. @param {string} place @param {number} at */
function smoAhead(place, at) {
  /** @type {Record<string, string>} */
  var p = {};
  new Intl.DateTimeFormat('en-GB', { timeZone: place, year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', hourCycle: 'h23' })
    .formatToParts(new Date(at)).forEach(function (x) { p[x.type] = x.value; });
  return Math.round((Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute) - Math.floor(at / 60000) * 60000) / 60000);
}

/** The moment a clock time in a zone is, on a day. @param {{y: number, m: number, d: number}} day @param {number} mins
 * @param {number | string} zone */
function smoMoment(day, mins, zone) {
  var wall = Date.UTC(day.y, day.m, day.d, 0, mins);
  if (typeof zone === 'number') return wall - zone * 60000;
  // Asked twice, so a day the clocks change comes out right.
  return wall - smoAhead(zone, wall - smoAhead(zone, wall) * 60000) * 60000;
}

/** Minutes past midnight, or -1 for no real time. @param {string | undefined} h @param {string | undefined} mi @param {string | undefined} half */
function smoMinutes(h, mi, half) {
  var hour = Number(h), min = Number(mi || 0);
  if (!(hour >= 0) || min > 59) return -1;
  if (half) {
    if (hour < 1 || hour > 12) return -1;
    hour = hour % 12 + (/^p/i.test(half) ? 12 : 0);
  }
  return hour > 23 ? -1 : hour * 60 + min;
}

/** A moment on the person's own clock, written as the time beside it is: 8 pm, or 20:00. @param {number} at @param {boolean} half */
function smoClock(at, half) {
  var d = new Date(at), h = d.getHours(), m = String(d.getMinutes()).padStart(2, '0');
  return half ? (h % 12 || 12) + (m === '00' ? '' : ':' + m) + (h < 12 ? ' am' : ' pm') : String(h).padStart(2, '0') + ':' + m;
}

/** The zone a match of SMO_ZONE names. @param {string | undefined} short @param {string | undefined} hours @param {string | undefined} mins
 * @param {string | undefined} long @returns {number | string | null} */
function smoZone(short, hours, mins, long) {
  var z = SMO_ZONES[short || long || ''];
  if (z == null) return null;
  if (!hours) return z;
  if (typeof z !== 'number') return z;
  return z + Number(hours) * 60 + (/^-/.test(hours) ? -1 : 1) * Number(mins || 0);
}

/** Your own time after one said in another zone. @param {Element} body */
function smoTimes(body) {
  smoTexts(body, SMO_SKIP, /\d.*(?:[A-Z]{2,4}|Eastern|Central|Mountain|Pacific)/).forEach(function (text) {
    var data = text.data, last = 0, m, frag = document.createDocumentFragment();
    var around = ((text.parentElement && text.parentElement.textContent) || data).slice(0, 2000);
    var said = new RegExp(SMO_DAY, 'i').exec(around), today = new Date();
    var day = (said && smoDay(said[1] || said[4], said[2] || said[3], said[5]))
      || { y: today.getFullYear(), m: today.getMonth(), d: today.getDate() };
    SMO_TIME.lastIndex = 0;
    while ((m = SMO_TIME.exec(data))) {
      // A bare number is a time only with its minutes or its half of the day: "3 PT" is not one.
      if (!m[5] && !m[6]) continue;
      var zone = smoZone(m[7], m[8], m[9], m[10]);
      var to = smoMinutes(m[4], m[5], m[6]), from = m[1] ? smoMinutes(m[1], m[2], m[3] || m[6]) : -1;
      var after = data.slice(m.index + m[0].length);
      // Said both ways already.
      if (zone == null || to < 0 || /^\s*[(,/=]\s*(?:which is |that is |i\.e\. )?~?\d{1,2}(?:[:.]\d{2}|\s?[ap]\.?m)/i.test(after) || /^\s*\([^)]*\btime\b/i.test(after)) continue;
      // "11 - 1 pm": the first is in the morning.
      if (from > to && m[3] == null && m[6]) from -= 720;
      var at = smoMoment(day, to, zone), start = from >= 0 ? smoMoment(day, from, zone) : 0;
      var here = -new Date(at).getTimezoneOffset();
      if (here === (typeof zone === 'number' ? zone : smoAhead(zone, at))) continue;
      var first = start || at, mine = new Date(first), theirs = Date.UTC(day.y, day.m, day.d);
      var off = Math.round((Date.UTC(mine.getFullYear(), mine.getMonth(), mine.getDate()) - theirs) / 86400000);
      frag.appendChild(document.createTextNode(data.slice(last, m.index + m[0].length)));
      frag.appendChild(el('span', 'smo-yours smo-yours-time', ' (' + (start ? smoClock(start, !!m[6]) + '–' : '') + smoClock(at, !!m[6])
        + (off > 0 ? ' the next day' : off < 0 ? ' the day before' : '') + ' your time)'));
      last = m.index + m[0].length;
    }
    if (!last) return;
    frag.appendChild(document.createTextNode(data.slice(last)));
    text.replaceWith(frag);
  });
}

/* your_units */

/** Whether the person measures in miles and Fahrenheit: where their clock is, since a browser is often in American English anywhere. */
var SMO_IMPERIAL = (function () {
  try { return /^(?:America\/(?:New_York|Chicago|Denver|Los_Angeles|Phoenix|Anchorage|Detroit|Boise|Indiana|Kentucky|North_Dakota|Juneau|Sitka|Nome|Adak|Menominee)|Pacific\/Honolulu|US\/)/
    .test(Intl.DateTimeFormat().resolvedOptions().timeZone || ''); } catch (err) { return false; }
}());

/** Each measure: how it is written, and what it is in the other. @type {[RegExp, (n: number) => [number, string]][]} */
var SMO_UNITS = SMO_IMPERIAL ? [
  [/^(?:km\/h|kph)$/i, function (n) { return [n * 0.621371, 'mph']; }],
  [/^(?:km|kilomet(?:er|re)s?)$/i, function (n) { return [n * 0.621371, 'miles']; }],
  [/^(?:met(?:er|re)s?)$/i, function (n) { return [n * 3.28084, 'ft']; }],
  [/^(?:cm|centimet(?:er|re)s?)$/i, function (n) { return [n / 2.54, 'in']; }],
  [/^(?:kg|kilos?|kilograms?)$/i, function (n) { return [n * 2.20462, 'lb']; }],
  [/^(?:°\s?C|degrees Celsius|Celsius)$/i, function (n) { return [n * 9 / 5 + 32, '°F']; }]
] : [
  [/^mph$/i, function (n) { return [n * 1.609344, 'km/h']; }],
  [/^miles?$/i, function (n) { return [n * 1.609344, 'km']; }],
  [/^(?:feet|foot|ft)$/i, function (n) { return [n * 0.3048, 'm']; }],
  [/^(?:yards?)$/i, function (n) { return [n * 0.9144, 'm']; }],
  [/^(?:inch(?:es)?)$/i, function (n) { return [n * 2.54, 'cm']; }],
  [/^(?:lbs?)$/i, function (n) { return [n * 0.45359237, 'kg']; }],
  [/^(?:oz|ounces?)$/i, function (n) { return [n * 28.349523, 'g']; }],
  [/^(?:gallons?)$/i, function (n) { return [n * 3.785412, 'L']; }],
  [/^(?:°\s?F|degrees Fahrenheit|Fahrenheit)$/i, function (n) { return [(n - 32) * 5 / 9, '°C']; }]
];
var SMO_UNIT = SMO_IMPERIAL ? 'km\\/h|kph|km|kilomet(?:er|re)s?|met(?:er|re)s?|cm|centimet(?:er|re)s?|kg|kilos?|kilograms?|°\\s?C|degrees Celsius|Celsius'
  : 'mph|miles?|feet|foot|ft|yards?|inch(?:es)?|lbs?|oz|ounces?|gallons?|°\\s?F|degrees Fahrenheit|Fahrenheit';
var SMO_MEASURE = new RegExp('(?<![\\d.,/$€£])([-−]?\\d{1,3}(?:,\\d{3})+(?:\\.\\d+)?|[-−]?\\d+(?:\\.\\d+)?)(?:\\s?(?:[-–]|to)\\s?(\\d+(?:\\.\\d+)?))?\\s?(' + SMO_UNIT + ')(?![\\p{L}\\d/])', 'giu');
/** One of the other measures already said beside it. */
var SMO_BOTH = SMO_IMPERIAL ? /\d\s?(?:mph|miles?|ft|feet|in|inch(?:es)?|lbs?|°\s?F)(?![\p{L}])/iu : /\d\s?(?:km|km\/h|m|cm|kg|g|l|ml|lit(?:er|re)s?|°\s?C)(?![\p{L}])/iu;

/** @param {number} n */
function smoRound(n) {
  var size = Math.abs(n);
  return (size >= 10 ? Math.round(n) : Math.round(n * 10) / 10).toLocaleString(undefined, { maximumFractionDigits: 1 });
}

/** @param {Element} body */
function smoMeasures(body) {
  // A table's cells stay as they are, so its columns still sort and add up.
  smoTexts(body, SMO_SKIP + ', table', /\d/).forEach(function (text) {
    var data = text.data, last = 0, m, frag = document.createDocumentFragment();
    SMO_MEASURE.lastIndex = 0;
    while ((m = SMO_MEASURE.exec(data))) {
      var unit = m[3], end = m.index + m[0].length;
      var way = SMO_UNITS.filter(function (u) { return u[0].test(unit); })[0];
      if (!way || SMO_BOTH.test(data.slice(end, end + 24)) || /\(\s*$/.test(data.slice(0, m.index)) && SMO_BOTH.test(data.slice(Math.max(0, m.index - 24), m.index))) continue;
      var low = way[1](Number(m[1].replace(/,/g, '').replace('−', '-'))), high = m[2] ? way[1](Number(m[2])) : null;
      frag.appendChild(document.createTextNode(data.slice(last, end)));
      frag.appendChild(el('span', 'smo-yours smo-yours-unit', ' (' + smoRound(low[0]) + (high ? '–' + smoRound(high[0]) : '') + (/^°/.test(low[1]) ? low[1] : ' ' + low[1]) + ')'));
      last = end;
    }
    if (!last) return;
    frag.appendChild(document.createTextNode(data.slice(last)));
    text.replaceWith(frag);
  });
}

/* colour_dot */

var SMO_HEX = /(?<![\w&/#-])#(?=[0-9a-f]*[a-f])(?:[0-9a-f]{8}|[0-9a-f]{6})(?![\w-])/gi;

/** @param {string} colour */
function smoDot(colour) {
  var dot = el('span', 'smo-colour');
  dot.setAttribute('aria-hidden', 'true');
  dot.style.backgroundColor = colour;
  return dot;
}

/** @param {Element} body */
function smoColours(body) {
  body.querySelectorAll('code').forEach(function (c) {
    var said = (c.textContent || '').trim();
    if (c.closest('pre, a, button') || c.querySelector('.smo-colour')) return;
    if (/^#(?:[0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})$/i.test(said) || /^(?:rgb|hsl|oklch)a?\([\d\s.,%/deg-]+\)$/i.test(said)) c.prepend(smoDot(said));
  });
  smoTexts(body, SMO_SKIP, /#[0-9a-f]{6}/i).forEach(function (text) {
    var data = text.data, last = 0, m, frag = document.createDocumentFragment();
    SMO_HEX.lastIndex = 0;
    while ((m = SMO_HEX.exec(data))) {
      frag.appendChild(document.createTextNode(data.slice(last, m.index)));
      frag.appendChild(smoDot(m[0]));
      last = m.index;
    }
    if (!frag.childNodes.length) return;
    frag.appendChild(document.createTextNode(data.slice(last)));
    text.replaceWith(frag);
  });
}

/* date_ics */

var SMO_AT = new RegExp(SMO_DAY + '(?:,? at|,|:| -| –| from)? (?:' + SMO_CLOCK + '\\s?[-–]\\s?)?' + SMO_CLOCK + '(?:\\s?\\(?' + SMO_ZONE + '\\)?)?(?![\\d:%])', 'gi');

/** A line of a calendar file: its own signs kept, and folded where the format asks. @param {string} name @param {string} words */
function smoIcsLine(name, words) {
  var line = name + ':' + words.replace(/\\/g, '\\\\').replace(/([;,])/g, '\\$1').replace(/\n/g, '\\n'), out = '', wide = 0;
  var bytes = new TextEncoder();
  Array.from(line).forEach(function (ch) {
    var n = bytes.encode(ch).length;
    if (wide + n > 73) { out += '\r\n '; wide = 1; }
    out += ch;
    wide += n;
  });
  return out;
}

/** @param {number} at */
function smoIcsTime(at) { return new Date(at).toISOString().replace(/[-:]|\.\d{3}/g, ''); }

/** What a date in an answer is for: the bold words of its line, else its line without the date.
 * @param {Element} from @param {string} date */
function smoWhat(from, date) {
  var line = from.closest('tr, li, p, h3, h4, h5, h6, blockquote') || from;
  var bold = line.querySelector('strong, b'), whole = '';
  if (line.tagName === 'TR') {
    whole = Array.prototype.map.call(/** @type {HTMLTableRowElement} */ (line).cells, function (/** @type {Element} */ c) { return handyCell(/** @type {HTMLTableCellElement} */ (c)); })
      .filter(function (/** @type {string} */ c) { return c && c.indexOf(date) < 0; }).join(', ');
  } else whole = Array.prototype.filter.call(line.childNodes, function (/** @type {Node} */ n) { return !(n instanceof Element && n.matches('ul, ol')); })
    .map(function (/** @type {Node} */ n) { return n.textContent || ''; }).join('').replace(/\s+/g, ' ').trim();
  var said = bold ? (bold.textContent || '').replace(/[:\s]+$/, '') : '';
  // Bold words that are the date itself name nothing.
  if (!said || /\d/.test(said) && said.indexOf(date.slice(0, 6)) >= 0) {
    said = whole;
    var at = said.indexOf(date);
    if (at >= 0) {
      // The one sentence the date is in, and in it the words round the date.
      var stop = said.indexOf('. ', at + date.length);
      var before = said.slice(Math.max(0, said.lastIndexOf('. ', at) + 1), at).replace(/[\s,.:;(–-]*(?:\b(?:is|are|will be))?(?:\s+(?:on|at|from|by|for))?\s*$/i, '');
      said = before + ' ' + said.slice(at + date.length, stop < 0 ? said.length : stop).replace(/^\s*\([^()]* your time\)/, '').replace(/^[\s,:;]+/, '');
    }
    said = said.replace(/\s*\([^()]* your time\)/g, '').replace(/[\s,.:;-]+$/, '').replace(/^[\s,.:;–-]+/, '').replace(/\s+([,.])/g, '$1').replace(/\s{2,}/g, ' ').trim();
  }
  return { title: (said || 'From Rouh').slice(0, 90), line: whole };
}

/** A date's own calendar file, on its link: from then on the press is the browser's. @param {HTMLAnchorElement} a */
function smoDateFile(a) {
  var from = Number(a.dataset.from), to = Number(a.dataset.to), what = smoWhat(a, a.textContent || '');
  var file = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Rouh//Chat//EN', 'BEGIN:VEVENT', 'UID:' + from + '-' + Math.random().toString(36).slice(2) + '@rouh',
    'DTSTAMP:' + smoIcsTime(Date.now()), 'DTSTART:' + smoIcsTime(from), 'DTEND:' + smoIcsTime(to), smoIcsLine('SUMMARY', what.title),
    smoIcsLine('DESCRIPTION', what.line), 'END:VEVENT', 'END:VCALENDAR', ''].join('\r\n');
  a.href = 'data:text/calendar;charset=utf-8,' + encodeURIComponent(file);
  a.download = (what.title.replace(/[\\/:*?"<>|]+/g, ' ').trim().slice(0, 60) || 'From Rouh') + '.ics';
}

/** Each coming date with a time, made a press. @param {Element} body */
function smoDates(body) {
  smoTexts(body, SMO_SKIP, /\d.*\d/).forEach(function (text) {
    var data = text.data, last = 0, m, frag = document.createDocumentFragment();
    SMO_AT.lastIndex = 0;
    while ((m = SMO_AT.exec(data))) {
      // 1-5 the day; 6-8 the first clock; 9-11 the clock; 12-15 its zone.
      if (!m[10] && !m[11]) continue;
      var day = smoDay(m[1] || m[4], m[2] || m[3], m[5]);
      var end = smoMinutes(m[9], m[10], m[11]), start = m[6] ? smoMinutes(m[6], m[7], m[8] || m[11]) : end;
      if (!day || end < 0 || start < 0) continue;
      if (start > end && m[8] == null && m[11]) start -= 720;
      var zone = smoZone(m[12], m[13], m[14], m[15]);
      var from = zone == null ? new Date(day.y, day.m, day.d, 0, start).getTime() : smoMoment(day, start, zone);
      var to = from + (end > start ? end - start : 60) * 60000;
      if (from < Date.now()) continue;
      var words = m[0].replace(/\s+$/, '');
      frag.appendChild(document.createTextNode(data.slice(last, m.index)));
      // A link, which breaks over two lines as the words round it do.
      var b = /** @type {HTMLAnchorElement} */ (el('a', 'smo-date', words));
      b.title = 'Save it for your calendar';
      b.dataset.from = String(from);
      b.dataset.to = String(to);
      frag.appendChild(b);
      last = m.index + words.length;
    }
    if (!last) return;
    frag.appendChild(document.createTextNode(data.slice(last)));
    text.replaceWith(frag);
  });
  // Once all of them stand in their lines, which is what each is named after.
  body.querySelectorAll('a.smo-date').forEach(function (a) { smoDateFile(/** @type {HTMLAnchorElement} */ (a)); });
}

/* quote_copy */

/** @param {Element} body */
function smoQuotes(body) {
  body.querySelectorAll('.smo-quote').forEach(function (box) {
    if (box.querySelector(':scope > .smo-quote-copy') || box.parentElement && box.parentElement.closest('.smo-quote')) return;
    var like = document.createElement('div');
    like.innerHTML = '<button type="button" class="act act-copy smo-quote-copy" title="Copy" aria-label="Copy this quote">'
      + '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
      + '<rect class="ico-copy" x="9" y="9" width="11" height="11" rx="2"></rect><path class="ico-copy" d="M5 15V5a2 2 0 0 1 2-2h10"></path>'
      + '<path class="ico-copied" d="M5 13l4.5 4.5L19 7"></path></svg></button>';
    if (like.firstChild) box.appendChild(like.firstChild);
  });
}

/* mail_open */

var SMO_SUBJECT = /^\s*(?:Subject|Subject line|Тема|Относно)\s*:\s*(\S.*)$/im;
var SMO_ADDRESS = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/;
var SMO_BYE = /^(?:(?:best|kind|warm|many)(?: regards| wishes| thanks)?|regards|thanks(?: again)?|thank you|cheers|sincerely|yours(?: truly| sincerely)?|поздрави|с уважение|благодаря)[,.!]?\s*$/im;

/** The words of a part of an answer, as they read. @param {Element} n */
function smoSaid(n) {
  if (n.tagName === 'UL' || n.tagName === 'OL') {
    return Array.prototype.map.call(n.children, function (/** @type {Element} */ li, /** @type {number} */ i) {
      return (n.tagName === 'OL' ? i + 1 + '. ' : '- ') + (/** @type {HTMLElement} */ (li).innerText || '').trim();
    }).join('\n');
  }
  return String(/** @type {HTMLElement} */ (n).innerText || n.textContent || '').trim();
}

/** The email an answer drafts: to whom, its subject, its words, and what it ends with; or null.
 * @param {Element} body @returns {{to: string, subject: string, words: string, last: Element} | null} */
function smoMail(body) {
  var block = body.querySelector('.b-text') || body;
  /** @type {Element | null} */
  var home = null;
  block.querySelectorAll('pre code, blockquote').forEach(function (x) { if (!home && SMO_SUBJECT.test(smoSaid(x))) home = x; });
  /** @type {Element[]} */
  var parts;
  var whole = false;
  if (home) {
    var at = /** @type {Element} */ (home);
    whole = true;
    parts = at.tagName === 'CODE' ? [at] : Array.prototype.slice.call(at.children);
    if (!parts.length) parts = [at];
  } else {
    parts = Array.prototype.slice.call(block.children);
    var first = parts.findIndex(function (p) { return p.tagName === 'P' && SMO_SUBJECT.test(smoSaid(p)); });
    if (first < 0) return null;
    // Who it is to may be a line of its own over the subject.
    if (first > 0 && /^\s*(?:To|До)\s*:/i.test(smoSaid(parts[first - 1]))) first -= 1;
    parts = parts.slice(first);
  }
  /** @type {string[]} */
  var said = [];
  var last = parts[0], bye = false;
  for (var i = 0; i < parts.length; i++) {
    var p = parts[i], words = smoSaid(p);
    if (!whole && i > 0 && /^(?:HR|H[1-6])$/.test(p.tagName)) break;
    // After the goodbye only the name is still the email's.
    if (bye && !whole) { if (words.length <= 60 && !/[?:]/.test(words)) { said.push(words); last = p; } break; }
    if (words) said.push(words);
    last = p;
    var close = SMO_BYE.exec(words);
    if (close) { if (words.slice(close.index + close[0].length).trim()) { if (!whole) break; } else bye = true; }
  }
  var all = said.join('\n\n'), subject = SMO_SUBJECT.exec(all);
  if (!subject) return null;
  var head = all.slice(0, subject.index), rest = all.slice(subject.index + subject[0].length).trim();
  if (rest.length < 20) return null;
  var to = /(?:To|До)\s*:[^\n]*/i.exec(head), address = to ? SMO_ADDRESS.exec(to[0]) : null;
  var end = home ? /** @type {Element} */ (home).closest('.code-box, .smo-quote') || last : last;
  return { to: address ? address[0] : '', subject: subject[1].replace(/[*_]+/g, '').trim(), words: rest, last: end };
}

/** @param {Element} body */
function smoMailDraw(body) {
  if (body.querySelector('.smo-mail')) return;
  var mail = smoMail(body);
  if (!mail) return;
  var m = mail, words = m.words.replace(/\r?\n/g, '\r\n');
  var a = /** @type {HTMLAnchorElement} */ (el('a', 'ctl small smo-mail', 'Open in my mail'));
  var start = 'mailto:' + encodeURIComponent(m.to).replace(/%40/g, '@') + '?subject=' + encodeURIComponent(m.subject);
  var full = start + '&body=' + encodeURIComponent(words);
  // Mail apps cut a longer address: then the words go by the clipboard.
  var long = full.length > 7000;
  a.href = long ? start : full;
  a.title = 'Opens your own mail app with this email filled in. Nothing is sent until you send it there.';
  a.addEventListener('click', function () {
    if (long) setlCopy(Promise.resolve(m.words)).then(function (ok) {
      notify(ok ? 'This email is long, so its words are copied. Paste them into the message.' : 'This email is too long to hand over. Copy its words from the answer.', { tone: ok ? 'info' : 'warning' });
    });
    smoUsed('mail_open', 'opened', long ? 'by the clipboard' : '');
  });
  m.last.after(a);
}

/* stop_there */

function smoStopped() {
  document.querySelectorAll('#transcript .turn-note.stopped').forEach(function (n) {
    var note = /** @type {HTMLElement} */ (n), turn = note.closest('.turn');
    if (note.dataset.smo || !turn) return;
    note.dataset.smo = '1';
    /** The message that was stopped: this one, or the last of the person's before it. @type {Element | null} */
    var mine = turn;
    while (mine && !(mine.classList.contains('user') && !mine.classList.contains('steered'))) mine = mine.previousElementSibling;
    if (!mine) return;
    note.textContent = 'You stopped this. Work it had already started carries on.';
    var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small smo-again', 'Answer it after all'));
    b.type = 'button';
    b.addEventListener('click', function () {
      // The message's own Ask this again does it.
      var again = /** @type {HTMLButtonElement | null} */ (mine && mine.querySelector('.turn-acts .act-retry'));
      if (!again || again.disabled) { notify('This message cannot be asked again. Send it again from the box.', { tone: 'warning' }); return; }
      smoUsed('stop_there', 'again', '');
      again.click();
    });
    note.appendChild(b);
  });
}

/* --- each finished answer dressed once --- */

/** @type {WeakSet<Element>} */
var SMO_DONE = new WeakSet();

function smoDress() {
  answersDone().forEach(function (turn) {
    answerBodies(turn).forEach(function (body) {
      // An answer drawn again is a new element, and is dressed again.
      var at = body.querySelector(':scope > .b-text') || body;
      if (SMO_DONE.has(at) || !at.textContent) return;
      SMO_DONE.add(at);
      if (smoOn('quote_copy')) smoQuotes(at);
      if (smoOn('mail_open')) smoMailDraw(body);
      // Before the dates, whose words are in a button of their own afterwards.
      if (smoOn('your_time')) smoTimes(at);
      if (smoOn('date_ics')) smoDates(at);
      if (smoOn('your_units')) smoMeasures(at);
      if (smoOn('colour_dot')) smoColours(at);
    });
  });
  if (smoOn('drag_out')) document.querySelectorAll('#transcript .turn-files .att:not([draggable])').forEach(function (chip) {
    if (chip.querySelector('a.att-name')) chip.setAttribute('draggable', 'true');
  });
  if (smoOn('stop_there')) smoStopped();
  smoWatch();
}

if (SMOOTH.on.length && $('transcript')) {
  (function () {
    var timer = 0;
    new MutationObserver(function () {
      window.clearTimeout(timer);
      // After dates_plain has said its dates, so they can be pressed too.
      timer = window.setTimeout(smoDress, 900);
    }).observe(/** @type {HTMLElement} */ ($('transcript')), { childList: true, subtree: true });
    document.addEventListener('click', function (e) {
      var at = e.target instanceof Element ? e.target : null;
      var date = at && /** @type {HTMLElement | null} */ (at.closest('a.smo-date'));
      if (date) {
        // Said at the end of the date's own line, where the press was.
        var line = date.closest('li, p, td, th, h3, h4, h5, h6') || date.parentElement || date, was = line.querySelector('.smo-saved');
        if (was) was.remove();
        var told = el('span', 'smo-saved', ' Saved in your downloads as a calendar file. Open it to add it to your calendar.');
        told.setAttribute('role', 'status');
        line.appendChild(told);
        window.setTimeout(function () { told.remove(); }, 8000);
        smoUsed('date_ics', 'saved', '');
        return;
      }
      var copy = at && at.closest('.smo-quote-copy');
      var quote = copy && copy.parentElement ? copy.parentElement.querySelector('blockquote') : null;
      if (!copy || !quote) return;
      var said = Array.prototype.map.call(quote.children, smoSaid).filter(Boolean).join('\n\n') || smoSaid(quote);
      setlCopy(Promise.resolve(said)).then(function (ok) {
        if (!ok) { notify('The browser did not allow the copy.', { tone: 'warning' }); return; }
        copy.classList.add('copied');
        window.setTimeout(function () { copy.classList.remove('copied'); }, 5000);
        smoUsed('quote_copy', 'copied', said.length + ' characters');
      });
    });
    window.setTimeout(smoDress, 1200);
  }());
}

/* --- day_float --- */

if (smoOn('day_float')) {
  (function () {
    var tr = $('transcript');
    if (!tr || !tr.parentElement) return;
    var t = tr, float = el('div', 'smo-day'), asked = 0, frame = 0, gone = 0, said = '', told = false, was = t.scrollTop;
    float.hidden = true;
    float.setAttribute('aria-hidden', 'true');   // each message says its own time to a screen reader
    document.body.appendChild(float);
    ['wheel', 'touchmove', 'pointerdown', 'keydown'].forEach(function (k) {
      window.addEventListener(k, function () { asked = Date.now(); }, { passive: true, capture: true });
    });
    var look = function () {
      frame = 0;
      var up = t.scrollTop < was - 1;
      was = t.scrollTop;
      // Only while the person themselves goes back; what the page moves by itself says nothing.
      if ((!up && float.hidden) || Date.now() - asked > 1500 || !chatOnScreen() || document.querySelector('dialog[open]')) return;
      var turns = t.querySelectorAll(':scope > .turn'), box = t.getBoundingClientRect(), lo = 0, hi = turns.length - 1;
      // On a phone the chat runs under its own head, which its first message is kept clear of.
      var top = box.top + Math.max(8, parseFloat(getComputedStyle(t).paddingTop) || 0);
      if (hi < 1) return;
      while (lo < hi) {
        var mid = (lo + hi) >> 1;
        if (turns[mid].getBoundingClientRect().bottom > top + 40) hi = mid; else lo = mid + 1;
      }
      var at = Number(/** @type {any} */ (turns[lo]).__at || turns[lo].getAttribute('data-at') || 0);
      var day = at ? dayOf(at).words : '';
      if (!day || day === 'Today') { float.hidden = true; said = ''; return; }
      if (day !== said) {
        float.textContent = day;
        if (said && !told) { told = true; smoUsed('day_float', 'seen', ''); }
        said = day;
      }
      float.style.top = Math.round(top) + 'px';
      float.style.left = Math.round(box.left + box.width / 2) + 'px';
      float.hidden = false;
      window.clearTimeout(gone);
      gone = window.setTimeout(function () { float.hidden = true; }, 1200);
    };
    t.addEventListener('scroll', function () { if (!frame) frame = window.requestAnimationFrame(look); }, { passive: true });
  }());
}

/* --- copy_rich --- */

/** An answer as a document would hold it: its own words and their look, none of the page's buttons or marks.
 * @param {Element} turn */
function smoHtml(turn) {
  var out = document.createElement('div');
  answerBodies(turn).forEach(function (body) {
    var copy = /** @type {Element} */ (body.cloneNode(true));
    // A formula goes as it was written, which any document takes; a filled blank as its words.
    copy.querySelectorAll('.exa-math').forEach(function (n) { n.replaceWith(/** @type {HTMLElement} */ (n).dataset.tex || ''); });
    copy.querySelectorAll('.exa-check, .exa-back, .tru-serves, .tru-diff-is, .tru-where').forEach(function (n) { n.remove(); });
    copy.querySelectorAll('.act, .ctl, .smo-saved, .kind-copy, .kn-table-open, .hd-code-save, .step-tick, .smo-colour, .task-ref-icon, .tap-choices, svg, script, style, img').forEach(function (n) { n.remove(); });
    copy.querySelectorAll('.smo-tick').forEach(function (n) { n.replaceWith(n.classList.contains('done') ? '☑ ' : '☐ '); });
    out.append.apply(out, Array.prototype.slice.call(copy.childNodes));
  });
  var keep = /^(?:P|H[1-6]|UL|OL|LI|STRONG|EM|DEL|A|CODE|PRE|TABLE|THEAD|TBODY|TR|TH|TD|BLOCKQUOTE|BR|HR)$/;
  Array.prototype.slice.call(out.querySelectorAll('*')).reverse().forEach(function (/** @type {Element} */ n) {
    if (!keep.test(n.tagName)) { n.replaceWith.apply(n, Array.prototype.slice.call(n.childNodes)); return; }
    var href = n.tagName === 'A' ? /** @type {HTMLAnchorElement} */ (n).href : '';
    // Only an address that works anywhere is still a link there.
    if (n.tagName === 'A' && !/^(?:https?|mailto|tel):/i.test(href)) { n.replaceWith.apply(n, Array.prototype.slice.call(n.childNodes)); return; }
    var from = n.tagName === 'OL' ? n.getAttribute('start') : '';
    Array.prototype.slice.call(n.attributes).forEach(function (/** @type {Attr} */ a) { n.removeAttribute(a.name); });
    if (href) n.setAttribute('href', href);
    if (from) n.setAttribute('start', from);
    if (n.tagName === 'TABLE') { n.setAttribute('border', '1'); n.setAttribute('style', 'border-collapse:collapse'); }
    if (/^T[HD]$/.test(n.tagName)) n.setAttribute('style', 'padding:4px 8px;text-align:left');
  });
  return out.innerHTML;
}

/** Copy under an answer, with its look: null where it is not one, or the browser cannot. @param {HTMLElement} b @param {string} text */
function smoRich(b, text) {
  var turn = smoOn('copy_rich') && b && b.closest ? b.closest('.turn-acts') && b.closest('.turn.assistant') : null;
  var clip = /** @type {any} */ (navigator).clipboard, CI = /** @type {any} */ (window).ClipboardItem;
  if (!turn || !CI || !clip || !clip.write || !window.isSecureContext) return null;
  var html = '';
  try { html = smoHtml(turn); } catch (err) { return null; }
  // Words with no look are copied as they always were.
  if (!/<(?:strong|em|ul|ol|table|h\d|a|pre|blockquote)\b/i.test(html)) return null;
  return clip.write([new CI({ 'text/plain': new Blob([text], { type: 'text/plain' }), 'text/html': new Blob([html], { type: 'text/html' }) })])
    .then(function () { SMO_COPIED = text; smoUsed('copy_rich', 'copied', ''); },
      function () { return setlCopy(Promise.resolve(text)).then(function (ok) { if (!ok) throw new Error('The browser did not allow the copy.'); }); });
}

/** The last answer copied: pasted back into the box it is its own words, not made over again. */
var SMO_COPIED = '';

/* --- csv_table --- */

/** The cells of a file of values, whichever mark is between them. @param {string} text @param {boolean} tabs @returns {string[][]} */
function smoCsv(text, tabs) {
  var t = text.replace(/^﻿/, '').replace(/\r\n?/g, '\n'), top = t.slice(0, 4000).split('\n')[0];
  var count = function (/** @type {string} */ c) { return top.split(c).length; };
  var mark = tabs ? '\t' : [',', ';', '\t', '|'].sort(function (a, b) { return count(b) - count(a); })[0];
  /** @type {string[][]} */
  var rows = [];
  /** @type {string[]} */
  var row = [];
  var cell = '', quoted = false;
  for (var i = 0; i <= t.length; i++) {
    var c = i < t.length ? t[i] : '\n';
    if (quoted && i < t.length) {
      if (c !== '"') cell += c;
      else if (t[i + 1] === '"') { cell += '"'; i++; }
      else quoted = false;
    } else if (c === '"' && !cell) quoted = true;
    else if (c === mark) { row.push(cell.trim()); cell = ''; }
    else if (c === '\n') {
      row.push(cell.trim());
      if (row.some(Boolean)) rows.push(row);
      row = []; cell = '';
    } else cell += c;
  }
  var wide = Math.max.apply(null, [0].concat(rows.slice(0, 2000).map(function (r) { return r.length; })));
  rows.forEach(function (r) { while (r.length < wide) r.push(''); });
  return rows;
}

/** The most rows drawn: past it the file itself is the better way. */
var SMO_ROWS = 2000;

/** @param {string} url @param {string} name @param {() => void} other what a press did before */
function smoCsvOpen(url, name, other) {
  fetch(url, { credentials: 'same-origin' }).then(function (r) {
    if (!r.ok) throw new Error(String(r.status));
    return r.text();
  }).then(function (text) {
    var rows = smoCsv(text, /\.tsv$/i.test(name));
    if (rows.length < 2 || rows[0].length < 2) { other(); return; }
    var table = /** @type {HTMLTableElement} */ (el('table', 'md-table')), head = table.createTHead().insertRow(), body = table.createTBody();
    rows[0].forEach(function (c) { head.appendChild(el('th', null, c)); });
    rows.slice(1, SMO_ROWS + 1).forEach(function (r) { var tr = body.insertRow(); r.forEach(function (c) { tr.insertCell().textContent = c; }); });
    if (handyOn('table_sort')) handyHeads(table);
    knownTableOpen(table, { name: name, file: url + (url.indexOf('?') >= 0 ? '&' : '?') + 'download=1', all: rows.length - 1 });
    smoUsed('csv_table', 'opened', rows.length - 1 + ' rows, ' + rows[0].length + ' columns');
  }).catch(other);
}

if (smoOn('csv_table')) {
  // On the window, so it is asked before the file's own opening (file_in_place), which it falls back to.
  window.addEventListener('click', function (e) {
    var t = e.target instanceof Element ? e.target : null;
    var chip = t ? t.closest('#transcript .turn-files .att') : null;
    if (!chip || e.metaKey || e.ctrlKey || e.shiftKey || /** @type {any} */ (chip).__smoPlain) return;
    var a = /** @type {HTMLAnchorElement | null} */ (chip.querySelector('a.att-name'));
    var name = a ? (a.textContent || '').trim() : '';
    if (!a || !/\.(?:csv|tsv)$/i.test(name)) return;
    e.preventDefault();
    e.stopPropagation();
    var link = a, box = /** @type {any} */ (chip);
    smoCsvOpen(a.href, name, function () { box.__smoPlain = true; link.click(); box.__smoPlain = false; });
  }, true);
}

/* --- what a paste does: paste_rich, paste_unwrap --- */

/** Copied words with their links and lists, as they are written in a message; '' where there are none to keep.
 * @param {string} html */
function smoFromHtml(html) {
  var doc = new DOMParser().parseFromString(html, 'text/html'), kept = 0, links = 0;
  if (doc.querySelector('table')) return '';
  /** @param {Node} n @param {string} pad @returns {string} */
  var read = function (n, pad) {
    if (n instanceof Text || n.nodeType === 3) return (n.nodeValue || '').replace(/[\s ]+/g, ' ');
    if (n.nodeType !== 1) return '';
    var e = /** @type {Element} */ (n), tag = e.tagName;
    if (/^(?:STYLE|SCRIPT|HEAD|TITLE|META|NOSCRIPT|TEMPLATE|SVG|BUTTON)$/i.test(tag)) return '';
    if (tag === 'BR') return '\n';
    if (tag === 'PRE') return '\n\n' + (e.textContent || '') + '\n\n';
    if (tag === 'UL' || tag === 'OL') {
      var no = Number(e.getAttribute('start') || 1);
      var items = Array.prototype.map.call(e.children, function (/** @type {Element} */ li) {
        if (li.tagName !== 'LI') return read(li, pad);
        kept += 1;
        var mark = tag === 'OL' ? no++ + '. ' : '- ';
        return pad + mark + read(li, pad + '   ').trim().replace(/\n{2,}/g, '\n');
      }).filter(function (/** @type {string} */ s) { return s.trim(); });
      return (pad ? '\n' : '\n\n') + items.join('\n') + (pad ? '' : '\n\n');
    }
    var said = Array.prototype.map.call(e.childNodes, function (/** @type {Node} */ c) { return read(c, pad); }).join('');
    if (tag === 'A') {
      var to = e.getAttribute('href') || '', words = said.replace(/\s+/g, ' ').trim();
      if (!/^https?:\/\//i.test(to) || !words) return said;
      links += 1;
      if (handyOn('link_clean')) to = handyClean(to);
      var bare = function (/** @type {string} */ s) { return s.replace(/^https?:\/\/(?:www\.)?/i, '').replace(/\/$/, ''); };
      if (bare(words) === bare(to)) return to;
      kept += 1;
      return (/^\s/.test(said) ? ' ' : '') + '[' + words.replace(/[[\]]/g, '') + '](' + to.replace(/\(/g, '%28').replace(/\)/g, '%29') + ')' + (/\s$/.test(said) ? ' ' : '');
    }
    if (/^(?:P|H[1-6]|BLOCKQUOTE)$/.test(tag)) return '\n\n' + said.trim() + '\n\n';
    if (/^(?:DIV|SECTION|ARTICLE|HEADER|FOOTER|MAIN|LI|DT|DD|DL|FIGURE|FIGCAPTION)$/.test(tag)) return '\n' + said.trim() + '\n';
    return said;
  };
  var out = read(doc.body, '').replace(/[ \t]+\n/g, '\n').replace(/\n +(?![ ]*(?:[-*]|\d+\.) )/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
  // A page's whole menu of links is not what anybody meant to copy.
  return kept && links <= 20 ? out : '';
}

/** Text whose lines a PDF broke in the middle of a sentence, joined; '' when it is not that. @param {string} text */
function smoUnwrap(text) {
  var lines = text.replace(/\r\n?/g, '\n').split('\n').map(function (l) { return l.replace(/\s+$/, ''); });
  var full = lines.filter(Boolean);
  if (full.length < 4) return '';
  var widths = full.map(function (l) { return l.length; }).sort(function (a, b) { return a - b; });
  var wide = widths[Math.floor(widths.length * 0.8)];
  if (wide < 45 || wide > 130) return '';
  var item = /^\s*(?:[-*•–▪◦]|\d{1,3}[.)]|[a-z][.)])\s/, code = /[{};]\s*$|^\s{4,}|^\s*(?:[$#>]|\/\/)|\|.*\||\t|=>/;
  if (full.filter(function (l) { return code.test(l); }).length > full.length * 0.1) return '';
  // Broken where the line was full, not where the thought ended.
  var cut = full.slice(0, -1).filter(function (l) { return l.length >= wide * 0.75 && !/[.!?:;"”)]$/.test(l); }).length;
  if (cut < (full.length - 1) * 0.5) return '';
  var out = '', joined = 0;
  lines.forEach(function (l, i) {
    var before = i ? lines[i - 1] : '';
    if (!i) { out = l; return; }
    var goes = before && l && before.length >= wide * 0.75 && !item.test(l) && !(/[.!?:]$/.test(before) && before.length < wide * 0.9);
    if (!goes) { out += '\n' + l; return; }
    joined += 1;
    // A word split over two lines is one word again.
    if (/\p{Ll}[-­‐]$/u.test(out) && /^\p{Ll}/u.test(l)) out = out.slice(0, -1) + l;
    else out += ' ' + l.replace(/^\s+/, '');
  });
  return joined >= 2 ? out : '';
}

if (smoOn('paste_rich') || smoOn('paste_unwrap')) {
  window.addEventListener('paste', function (e) {
    var box = handyBox();
    if (!box || e.target !== box || !e.clipboardData || e.defaultPrevented) return;
    var dt = e.clipboardData, plain = dt.getData('text/plain') || '', html = dt.getData('text/html') || '';
    // One address is a link's business, and a long paste is offered as a file.
    if (!plain.trim() || plain.length >= LONG_PASTE || /^\s*\S+\s*$/.test(plain) || (dt.files && dt.files.length)) return;
    if (SMO_COPIED && SMO_COPIED.trim() === plain.replace(/\r\n/g, '\n').trim()) return;
    // Inside a block of code everything stays as it is.
    if ((box.value.slice(0, box.selectionStart).match(/^```/gm) || []).length % 2) return;
    var name = '', made = '';
    if (html && smoOn('paste_rich')) { name = 'paste_rich'; made = smoFromHtml(html); }
    if (!html && smoOn('paste_unwrap')) { name = 'paste_unwrap'; made = smoUnwrap(plain); }
    if (!made || made === plain.trim()) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    var from = box.selectionStart, as = plain.replace(/\r\n?/g, '\n');
    // As it was copied first, then made over: one Undo gives it back as it was.
    warmPut(box, from, box.selectionEnd, as);
    warmPut(box, from, from + as.length, made);
    growInput();
    smoUsed(name, 'pasted', plain.length + ' characters');
  }, true);
}

/* --- box_sum --- */

/** A sum worked out, or null when it is not one: + - * / ^ ( ) and %, with what follows + or - in per cent taken of
 * what stands before it. @param {string} words @returns {number | null} */
function smoSum(words) {
  var s = words.replace(/[×xх]/gi, '*').replace(/÷/g, '/').replace(/[−–]/g, '-').replace(/(\d)[  ](?=\d{3}(?!\d))/g, '$1');
  // 1,240.50 and 1.240,50 and 12,5
  s = s.replace(/\d[\d.,]*/g, function (n) {
    var end = /[.,]$/.test(n) ? ' ' : '';
    n = n.replace(/[.,]$/, '');
    var dot = n.lastIndexOf('.'), comma = n.lastIndexOf(',');
    if (dot >= 0 && comma >= 0) n = dot > comma ? n.replace(/,/g, '') : n.replace(/\./g, '').replace(',', '.');
    else if (comma >= 0) n = /^\d{1,3}(?:,\d{3})+$/.test(n) ? n.replace(/,/g, '') : n.replace(',', '.');
    return n + end;
  });
  var at = 0, bad = false, did = 0;
  var skip = function () { while (s[at] === ' ') at++; };
  /** @returns {{n: number, part: boolean}} */
  var atom = function () {
    skip();
    if (s[at] === '-') { at++; var a = atom(); return { n: -a.n, part: a.part }; }
    var n = NaN;
    if (s[at] === '(') { at++; n = plus(); skip(); if (s[at] !== ')') bad = true; at++; }
    else { var m = /^\d+(?:\.\d+)?/.exec(s.slice(at)); if (!m) { bad = true; return { n: NaN, part: false }; } at += m[0].length; n = Number(m[0]); }
    skip();
    if (s[at] === '^') { at++; did++; n = Math.pow(n, atom().n); skip(); }
    if (s[at] === '%') { at++; return { n: n / 100, part: true }; }
    return { n: n, part: false };
  };
  /** @returns {{n: number, part: boolean}} */
  var times = function () {
    var a = atom();
    for (skip(); s[at] === '*' || s[at] === '/'; skip()) {
      var by = s[at++], b = atom();
      did++;
      a = { n: by === '*' ? a.n * b.n : a.n / b.n, part: false };
    }
    return a;
  };
  /** @returns {number} */
  var plus = function () {
    var a = times().n;
    for (skip(); s[at] === '+' || s[at] === '-'; skip()) {
      var by = s[at++] === '+' ? 1 : -1, b = times();
      did++;
      a += by * (b.part ? a * b.n : b.n);
    }
    return a;
  };
  var out = plus();
  skip();
  return bad || at < s.length || !did || !isFinite(out) ? null : Number(out.toPrecision(12));
}

if (smoOn('box_sum')) {
  (function () {
    var box = handyBox(), form = $('composer'), inBox = $('composerBox');
    if (!box || !form || !inBox) return;
    var t = box, row = el('div', 'page-about kind-before warm-paste smo-sum');
    row.hidden = true;
    row.setAttribute('role', 'status');
    var says = el('p'), go = /** @type {HTMLButtonElement} */ (el('button', 'ctl small smo-sum-go', 'Write it in'));
    go.type = 'button';
    row.append(says, go);
    form.insertBefore(row, inBox);
    var written = '';
    var look = function () {
      written = '';
      row.hidden = true;
      var at = t.selectionStart;
      if (at !== t.selectionEnd || t.value[at - 1] !== '=' && t.value.slice(at - 2, at) !== '= ') return;
      var line = t.value.slice(t.value.lastIndexOf('\n', at - 1) + 1, at).replace(/=\s?$/, '');
      var m = /(?:^|[\s:([€$£])(\(*-?\d[\d\s.,()+\-−–*x×х\/÷%^]*)$/i.exec(line);
      // A day, a phone number or a part of an address is not a sum.
      if (!m || /^\s*\d{1,4}([-\/.])\d{1,2}\1\d{1,4}\s*$/.test(m[1])) return;
      var n = smoSum(m[1].trim());
      if (n == null) return;
      // Written the way its numbers are: no marks between thousands, which a next sum would trip on.
      written = String(Math.round(n * 1e6) / 1e6);
      // The sum itself is right under it, in the box.
      says.textContent = '= ';
      says.appendChild(el('b', null, Number(written).toLocaleString(undefined, { maximumFractionDigits: 6 })));
      row.hidden = false;
    };
    var write = function () {
      if (row.hidden || !written) return false;
      var at = t.selectionStart, words = (t.value[at - 1] === ' ' ? '' : ' ') + written;
      row.hidden = true;
      warmPut(t, at, at, words);
      smoUsed('box_sum', 'written', '');
      return true;
    };
    t.addEventListener('input', look);
    form.addEventListener('submit', function () { row.hidden = true; });
    ['keyup', 'click'].forEach(function (k) { t.addEventListener(k, function () { if (!row.hidden) look(); }); });
    go.title = 'Or press Tab';
    go.addEventListener('click', function () { write(); });
    window.addEventListener('keydown', function (e) {
      if (e.target !== t || row.hidden || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
      if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); row.hidden = true; return; }
      if (e.key === 'Tab' && write()) { e.preventDefault(); e.stopImmediatePropagation(); }
    }, true);
  }());
}

/* --- wrap_pick and list_tab --- */

if (smoOn('wrap_pick') && handyBox()) {
  /** @type {HTMLTextAreaElement} */ (handyBox()).addEventListener('beforeinput', function (e) {
    var t = /** @type {HTMLTextAreaElement} */ (e.target), ev = /** @type {InputEvent} */ (e);
    var other = /** @type {Record<string, string>} */ ({ '(': ')', '[': ']', '{': '}', '"': '"', '`': '`', '“': '”', '„': '“', '«': '»' })[ev.data || ''];
    var from = t.selectionStart, to = t.selectionEnd, words = t.value.slice(from, to);
    if (ev.inputType !== 'insertText' || !other || ev.isComposing || !words.trim()) return;
    e.preventDefault();
    warmPut(t, from, to, ev.data + words + other);
    // The same words stay selected, so a second mark goes round the first.
    t.setSelectionRange(from + 1, to + 1);
    smoUsed('wrap_pick', 'wrapped', ev.data || '');
  });
}

if (smoOn('list_tab')) {
  document.addEventListener('keydown', function (e) {
    var t = handyBox();
    if (!t || e.target !== t || e.key !== 'Tab' || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    var ITEM = /^(\s*)([-*•]|\d{1,3}[.)])(\s+)/, v = t.value, from = t.selectionStart, to = t.selectionEnd;
    var start = v.lastIndexOf('\n', from - 1) + 1, end = v.indexOf('\n', Math.max(from, to - 1));
    if (end < 0) end = v.length;
    var lines = v.slice(start, end).split('\n'), first = ITEM.exec(lines[0]);
    if (!first || !lines.every(function (l) { return ITEM.test(l); })) return;
    var over = v.slice(0, Math.max(0, start - 1)).split('\n'), above = start ? ITEM.exec(over[over.length - 1]) : null;
    // With nothing above to go under, or already at the edge, Tab goes on to the next control as it does anywhere.
    if (e.shiftKey ? !first[1].length : !above || above[1].length < first[1].length) return;
    e.preventDefault();
    var by = e.shiftKey ? -Math.min(3, first[1].length) : 3;
    var made = lines.map(function (l, i) {
      var m = /** @type {RegExpExecArray} */ (ITEM.exec(l)), pad = Math.max(0, m[1].length + by), mark = m[2];
      if (!i && /\d/.test(mark)) {
        // It counts on from the last number at its new depth, or from 1.
        var no = 1;
        for (var k = over.length - 1; start && k >= 0; k--) {
          var o = ITEM.exec(over[k]);
          if (!o || o[1].length < pad) break;
          if (o[1].length === pad) { no = /\d/.test(o[2]) ? parseInt(o[2], 10) + 1 : 1; break; }
        }
        mark = no + mark.slice(-1);
      }
      return ' '.repeat(pad) + mark + m[3] + l.slice(m[0].length);
    });
    var out = made.join('\n'), shift = made[0].length - lines[0].length;
    warmPut(t, start, end, out);
    if (from === to) t.setSelectionRange(Math.max(start, from + shift), Math.max(start, from + shift));
    else t.setSelectionRange(start, start + out.length);
    smoUsed('list_tab', 'moved', e.shiftKey ? 'out' : 'in');
  });
}

/* --- folder_drop and drag_out --- */

/** The most files of a folder that go with one message. */
var SMO_FILES = 30;

/** Every file in a dropped folder and the folders in it, but what a computer keeps for itself.
 * @param {any[]} entries @returns {Promise<File[]>} */
function smoInside(entries) {
  /** @type {File[]} */
  var out = [];
  /** @param {any} en @param {number} deep @returns {Promise<any>} */
  var walk = function (en, deep) {
    if (!en || out.length > 2000 || /^(?:\.|__MACOSX$|node_modules$|Thumbs\.db$|desktop\.ini$)/i.test(en.name)) return Promise.resolve();
    if (en.isFile) return new Promise(function (ok) { en.file(function (/** @type {File} */ f) { out.push(f); ok(null); }, function () { ok(null); }); });
    if (!en.isDirectory || deep > 8) return Promise.resolve();
    var reader = en.createReader();
    // A folder is handed over a hundred at a time, until there are none.
    var more = function () {
      return new Promise(function (/** @type {(got: any[]) => void} */ ok) { reader.readEntries(ok, function () { ok([]); }); }).then(function (got) {
        if (!got.length) return null;
        return got.reduce(function (/** @type {Promise<any>} */ p, /** @type {any} */ x) { return p.then(function () { return walk(x, deep + 1); }); }, Promise.resolve()).then(more);
      });
    };
    return more();
  };
  return entries.reduce(function (/** @type {Promise<any>} */ p, x) { return p.then(function () { return walk(x, 0); }); }, Promise.resolve()).then(function () { return out; });
}

if (smoOn('folder_drop')) {
  window.addEventListener('drop', function (e) {
    var at = e.target instanceof Element ? e.target : null;
    if (!e.dataTransfer || at && at.closest('dialog, #oneTermWrap, #oneSay')) return;
    // Asked for now: a browser lets go of what was dropped once the drop is over.
    var entries = Array.prototype.map.call(e.dataTransfer.items || [], function (/** @type {any} */ i) {
      return i.kind === 'file' && i.webkitGetAsEntry ? i.webkitGetAsEntry() : null;
    }).filter(Boolean);
    var folder = /** @type {any} */ (entries.filter(function (/** @type {any} */ x) { return x.isDirectory; })[0]);
    if (!folder) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    if (!chatOnScreen()) { if (narrow()) setPane('chat'); else chatIsWanted(); }
    smoInside(entries).then(function (files) {
      if (!files.length) { notify('There is no file in the folder “' + folder.name + '”.', { tone: 'warning' }); return; }
      files.sort(function (a, b) { return a.name.localeCompare(b.name, undefined, { numeric: true }); });
      dropInto(files.slice(0, SMO_FILES));
      if (files.length > SMO_FILES) notify('The first ' + SMO_FILES + ' of the ' + files.length + ' files in “' + folder.name + '” are attached. To send them all, make the folder a .zip.', { tone: 'info' });
      smoUsed('folder_drop', 'dropped', Math.min(files.length, SMO_FILES) + ' files');
    });
  }, true);
}

if (smoOn('drag_out')) {
  (function () {
    var out = false;
    document.addEventListener('dragstart', function (e) {
      var at = e.target instanceof Element ? e.target : null;
      var chip = at ? at.closest('#transcript .turn-files .att') : null;
      var a = chip ? /** @type {HTMLAnchorElement | null} */ (chip.querySelector('a.att-name')) : null;
      out = !!(a && e.dataTransfer);
      if (!a || !e.dataTransfer) return;
      var name = (a.textContent || 'file').trim().replace(/[:\\/]/g, ' ');
      e.dataTransfer.setData('DownloadURL', 'application/octet-stream:' + name + ':' + a.href + (a.href.indexOf('?') >= 0 ? '&' : '?') + 'download=1');
      e.dataTransfer.setData('text/uri-list', a.href);
      e.dataTransfer.effectAllowed = 'copy';
    });
    document.addEventListener('dragend', function (e) {
      // Let go outside this window, and taken there.
      var past = e.clientX <= 0 || e.clientY <= 0 || e.clientX >= window.innerWidth || e.clientY >= window.innerHeight;
      if (out && past && e.dataTransfer && e.dataTransfer.dropEffect !== 'none') smoUsed('drag_out', 'dragged', '');
      out = false;
    });
  }());
}

window.RouhSmooth = { on: smoOn, used: smoUsed, rich: smoRich };


/* ---------- Night 83: an answer checked, and ready to use (`rouh/first_exact.py`) ----------

   Told which are on in `#rouhFirstExact`; each use is told to the server (`POST /api/first-exact`).
   app/cardblocks.js asks `window.RouhExact` as it draws an answer (math_look, note_marks, table_align),
   and app/transcript.js for the words a filled blank puts into a copy (blank_fill). */

/** @type {{on: string[]}} */
var EXACT = (function () {
  try {
    var node = document.getElementById('rouhFirstExact');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function exaOn(name) { return EXACT.on.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] */
function exaUsed(name, event, detail) {
  if (!exaOn(name)) return;
  gentleFetch('/api/first-exact', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* --- math_look: a formula as MathML, which every browser draws by itself --- */

var EXA_SIGNS = /** @type {Record<string, string>} */ ({ times: '×', cdot: '·', div: '÷', pm: '±', mp: '∓', leq: '≤', le: '≤', geq: '≥', ge: '≥', neq: '≠', ne: '≠',
  approx: '≈', equiv: '≡', sim: '∼', propto: '∝', infty: '∞', partial: '∂', nabla: '∇', to: '→', rightarrow: '→', leftarrow: '←', Rightarrow: '⇒', Leftarrow: '⇐',
  Leftrightarrow: '⇔', leftrightarrow: '↔', implies: '⇒', iff: '⇔', mapsto: '↦', in: '∈', notin: '∉', subset: '⊂', subseteq: '⊆', supset: '⊃', cup: '∪', cap: '∩', emptyset: '∅',
  forall: '∀', exists: '∃', neg: '¬', land: '∧', lor: '∨', angle: '∠', perp: '⊥', parallel: '∥', circ: '∘', bullet: '•', star: '⋆', ldots: '…', cdots: '⋯', dots: '…', vdots: '⋮', ddots: '⋱',
  mid: '|', vert: '|', Vert: '‖', lvert: '|', rvert: '|', langle: '⟨', rangle: '⟩', lfloor: '⌊', rfloor: '⌋', lceil: '⌈', rceil: '⌉', setminus: '∖', ll: '≪', gg: '≫', therefore: '∴', because: '∵', degree: '°', prime: '′' });
var EXA_LETTERS = /** @type {Record<string, string>} */ ({ alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ϵ', varepsilon: 'ε', zeta: 'ζ', eta: 'η', theta: 'θ', vartheta: 'ϑ', iota: 'ι', kappa: 'κ',
  lambda: 'λ', mu: 'μ', nu: 'ν', xi: 'ξ', pi: 'π', rho: 'ρ', sigma: 'σ', tau: 'τ', upsilon: 'υ', phi: 'ϕ', varphi: 'φ', chi: 'χ', psi: 'ψ', omega: 'ω', Gamma: 'Γ', Delta: 'Δ', Theta: 'Θ', Lambda: 'Λ',
  Xi: 'Ξ', Pi: 'Π', Sigma: 'Σ', Phi: 'Φ', Psi: 'Ψ', Omega: 'Ω', hbar: 'ℏ', ell: 'ℓ', Re: 'ℜ', Im: 'ℑ' });
var EXA_BIG = /** @type {Record<string, string>} */ ({ sum: '∑', prod: '∏', int: '∫', iint: '∬', oint: '∮', bigcup: '⋃', bigcap: '⋂' });
// A letter leans by its style and not by a sign of its own, which many phones have no font for.
var EXA_NAMES = /^(?:sin|cos|tan|cot|sec|csc|arcsin|arccos|arctan|sinh|cosh|tanh|log|ln|exp|det|dim|ker|gcd|deg|arg)$/;
var EXA_UNDER = /^(?:lim|max|min|sup|inf)$/;
var EXA_OVER = /** @type {Record<string, string>} */ ({ hat: '^', widehat: '^', bar: '‾', overline: '‾', vec: '→', tilde: '~', dot: '˙', ddot: '¨' });
var EXA_BOLD = /** @type {Record<string, string>} */ ({ R: 'ℝ', N: 'ℕ', Z: 'ℤ', Q: 'ℚ', C: 'ℂ', P: 'ℙ', E: '𝔼' });

/** A formula as a model writes it, drawn; '' for one with a word this does not know, which is then left as it
 * was written. @param {string} tex @param {boolean} block on a line of its own @returns {string} */
function exaTex(tex, block) {
  var toks = tex.match(/\\[a-zA-Z]+\*?|\\[^a-zA-Z]|\d+(?:\.\d+)?|\s+|[^\s]/gu) || [], at = 0;
  var skip = function () { while (at < toks.length && /^\s/.test(toks[at])) at++; };
  var mo = function (/** @type {string} */ s, /** @type {string} */ more) { return '<mo' + (more || '') + '>' + htmlSafe(s) + '</mo>'; };
  /** The words in the braces that come next, as they are. */
  var raw = function () {
    skip();
    if (toks[at] !== '{') return toks[at++] || '';
    var deep = 0, out = '';
    for (; at < toks.length; at++) {
      if (toks[at] === '{' && !deep++) continue;
      if (toks[at] === '}' && !--deep) { at++; return out; }
      out += toks[at];
    }
    throw new Error('open');
  };
  /** @param {(t: string) => boolean} end @returns {string} */
  var row = function (end) {
    var out = '';
    for (skip(); at < toks.length && !end(toks[at]); skip()) out += scripted();
    return out;
  };
  /** One thing: a letter, a number, what is in braces. @returns {string} */
  var one = function () {
    skip();
    if (at >= toks.length) throw new Error('end');
    var t = toks[at++];
    if (t === '{') { var in_ = row(function (x) { return x === '}'; }); if (toks[at++] !== '}') throw new Error('open'); return '<mrow>' + in_ + '</mrow>'; }
    if (/^\d/.test(t)) return '<mn>' + t + '</mn>';
    if (/^\p{L}$/u.test(t)) return '<mi mathvariant="normal" class="exa-letter">' + t + '</mi>';
    if (t === '}' || t === '&' || t === '^' || t === '_' || t === '\\\\') throw new Error('stray');
    if (t[0] !== '\\' || t.length === 1) return t === "'" ? mo('′', '') : mo(t === '-' ? '−' : t, /[()[\]|]/.test(t) ? ' stretchy="false"' : '');
    var w = t.slice(1);
    if (/^[%$#_&{}|]$/.test(w)) return mo(w === '|' ? '‖' : w, ' stretchy="false"');
    if (/^[,:;! ]$/.test(w) || w === 'quad' || w === 'qquad') return '<mspace width="' + ({ ',': '0.17em', ':': '0.22em', ';': '0.28em', '!': '0', ' ': '0.3em', quad: '1em', qquad: '2em' }[w]) + '"></mspace>';
    if (/^[dt]?frac$/.test(w)) { var top = one(); return '<mfrac>' + top + one() + '</mfrac>'; }
    if (/^[dt]?binom$/.test(w)) { var over = one(); return mo('(', '') + '<mfrac linethickness="0">' + over + one() + '</mfrac>' + mo(')', ''); }
    if (w === 'sqrt') {
      skip();
      if (toks[at] !== '[') return '<msqrt>' + one() + '</msqrt>';
      at++;
      var root = row(function (x) { return x === ']'; });
      at++;
      return '<mroot>' + one() + '<mrow>' + root + '</mrow></mroot>';
    }
    if (/^(?:text|textbf|textit|mathrm|operatorname|mbox)\*?$/.test(w)) return '<mtext>' + htmlSafe(raw()).replace(/^ | $/g, ' ') + '</mtext>';
    if (/^(?:mathbf|boldsymbol|bm)$/.test(w)) return '<mrow style="font-weight:700">' + one() + '</mrow>';
    if (/^(?:mathcal|mathit|displaystyle|textstyle|limits|nolimits|mathsf)$/.test(w)) return /style$|limits$/.test(w) ? '' : one();
    if (w === 'mathbb') { var letter = raw(); if (!EXA_BOLD[letter]) throw new Error(letter); return '<mi>' + EXA_BOLD[letter] + '</mi>'; }
    if (w === 'boxed') return '<mrow class="exa-boxed">' + one() + '</mrow>';
    if (EXA_OVER[w]) return '<mover accent="true">' + one() + mo(EXA_OVER[w], /over|wide|bar|vec/.test(w) ? '' : ' stretchy="false"') + '</mover>';
    if (w === 'underline') return '<munder>' + one() + mo('_', '') + '</munder>';
    if (/^[bB]igg?[lrm]?$/.test(w)) return one();
    if (w === 'left') {
      var open = edge(), inner = row(function (x) { return x === '\\right'; });
      if (toks[at++] !== '\\right') throw new Error('left');
      return '<mrow>' + open + inner + edge() + '</mrow>';
    }
    if (w === 'begin') return grid(raw());
    if (EXA_BIG[w]) return mo(EXA_BIG[w], ' largeop="true"');
    if (EXA_NAMES.test(w) || EXA_UNDER.test(w)) return '<mi mathvariant="normal">' + w + '</mi><mspace width="0.17em"></mspace>';
    if (EXA_LETTERS[w]) return '<mi mathvariant="normal"' + (/^[A-Z]/.test(w) ? '' : ' class="exa-letter"') + '>' + EXA_LETTERS[w] + '</mi>';
    if (EXA_SIGNS[w]) return mo(EXA_SIGNS[w], '');
    throw new Error(w);
  };
  /** What stands at a side of \left and \right. */
  var edge = function () {
    skip();
    var t = toks[at++] || '';
    if (t === '.') return '';
    var w = t.replace(/^\\/, '');
    return mo(EXA_SIGNS[w] || (t === '\\|' ? '‖' : w), ' stretchy="true"');
  };
  /** Rows and columns: a matrix, cases, lines set out one under another. @param {string} name */
  var grid = function (name) {
    var plain = name.replace('*', '');
    if (!/^(?:[pbvBV]?matrix|cases|aligned|align|gathered|equation|split|array)$/.test(plain)) throw new Error(name);
    if (plain === 'array') raw();
    var rows = '', cells = '', lined = /^(?:align|aligned|split)$/.test(plain), col = 0;
    var cell = function () {
      var in_ = row(function (x) { return x === '&' || x === '\\\\' || x === '\\end'; });
      cells += '<mtd' + (lined || plain === 'cases' ? ' style="text-align:' + (lined && col % 2 === 0 ? 'right' : 'left') + '"' : '') + '><mrow>' + in_ + '</mrow></mtd>';
      col++;
    };
    for (;;) {
      cell();
      var t = toks[at++];
      if (t === '&') continue;
      if (t !== '\\\\' && t !== '\\end') throw new Error('grid');
      if (cells !== '<mtd><mrow></mrow></mtd>') rows += '<mtr>' + cells + '</mtr>';
      cells = ''; col = 0;
      if (t === '\\end') { raw(); break; }
      skip();
      if (toks[at] === '\\end') { at++; raw(); break; }
    }
    var ends = /** @type {Record<string, string>} */ ({ pmatrix: '()', bmatrix: '[]', Bmatrix: '{}', vmatrix: '||', Vmatrix: '‖‖', cases: '{' })[plain] || '';
    return '<mrow>' + (ends[0] ? mo(ends[0], ' stretchy="true"') : '') + '<mtable' + (lined ? ' columnspacing="0"' : '') + '>' + rows + '</mtable>' + (ends[1] ? mo(ends[1], ' stretchy="true"') : '') + '</mrow>';
  };
  /** One thing with what stands above and below it. @returns {string} */
  var scripted = function () {
    skip();
    var t = toks[at] || '', base = one(), low = '', high = '';
    if (/^\\(?:begin|left)$/.test(t)) base = '<mrow>' + base + '</mrow>';
    for (skip(); toks[at] === '_' || toks[at] === '^' || toks[at] === "'" || /^\\(?:no)?limits$/.test(toks[at] || ''); skip()) {
      var k = toks[at++];
      if (k[0] === '\\') continue;
      if (k === '_') low += one(); else high += k === "'" ? mo('′', '') : one();
    }
    if (!low && !high) return base;
    var name = t.slice(1), under = EXA_UNDER.test(name) || (block && !!EXA_BIG[name] && !/int$/.test(name));
    // A name such as lim and the space after it are one thing.
    base = '<mrow>' + base.replace(/<mspace width="0\.17em"><\/mspace>$/, '') + '</mrow>';
    low = '<mrow>' + low + '</mrow>'; high = '<mrow>' + high + '</mrow>';
    var tag = low !== '<mrow></mrow>' && high !== '<mrow></mrow>' ? (under ? 'munderover' : 'msubsup') : low !== '<mrow></mrow>' ? (under ? 'munder' : 'msub') : (under ? 'mover' : 'msup');
    return '<' + tag + '>' + base + (/under|sub/.test(tag) ? low : '') + (/over|sup/.test(tag) ? high : '') + '</' + tag + '>' + (EXA_UNDER.test(name) ? '<mspace width="0.17em"></mspace>' : '');
  };
  try {
    var out = row(function () { return false; });
    if (!out) return '';
    return '<span class="exa-math' + (block ? ' block' : '') + '" data-tex="' + htmlSafe(tex.trim()).replace(/"/g, '&quot;') + '"><math' + (block ? ' display="block"' : '') + '><mrow>' + out + '</mrow></math></span>';
  } catch (err) { return ''; }
}

/** Whether what stands between two dollar signs is a formula and not two prices. @param {string} s */
function exaIsMath(s) {
  if (/\\[a-zA-Z]|[\^_]/.test(s)) return !/[a-z]{5,} [a-z]{3,} /i.test(s.replace(/\\text\{[^}]*\}/g, ''));
  return /^[a-zA-Z]'?(?:\([a-z]\))?$/.test(s) || (/[=<>+]/.test(s) && /[a-zA-Z]/.test(s) && !/[a-zA-Z]{3,}/.test(s));
}

var EXA_NOTES = 0;

/** What an answer's words are before they are drawn, with each formula and footnote kept aside, and how they
 * are put back. @param {string} src @param {(s: string) => string} inline how a line's own marks are drawn */
function exaBefore(src, inline) {
  var maths = exaOn('math_look'), notes = exaOn('note_marks');
  if (!(maths && /\$|\\\(|\\\[/.test(src)) && !(notes && /\[\^[^\]\s]+\]/.test(src))) return null;
  /** @type {string[]} */
  var kept = [];
  var keep = function (/** @type {string} */ html) { kept.push(html); return '' + (kept.length - 1) + ''; };
  /** @type {Record<string, string>} */
  var said = {};
  /** @type {string[]} */
  var order = [];
  var no = ++EXA_NOTES;
  // Code stays as it is, in a box or in a line.
  var parts = src.replace(/\r/g, '').split(/(^[ \t]*(?:```|~~~)[\s\S]*?(?:^[ \t]*(?:```|~~~)[^\n]*$|$(?![\s\S]))|`[^`\n]+`)/m);
  var each = function (/** @type {(s: string) => string} */ f) { parts = parts.map(function (p, i) { return i % 2 ? p : f(p); }); };
  if (maths) each(function (p) {
    var draw = function (/** @type {string} */ whole, /** @type {string} */ tex, /** @type {boolean} */ block) { var got = tex.length > 1500 ? '' : exaTex(tex, block); return got ? keep(got) : whole; };
    return p.replace(/\$\$([\s\S]+?)\$\$/g, function (w, t) { return draw(w, t, true); })
      .replace(/\\\[([\s\S]+?)\\\]/g, function (w, t) { return draw(w, t, true); })
      .replace(/\\\((.+?)\\\)/g, function (w, t) { return draw(w, t, false); })
      .replace(/(^|[^\\$\w])\$(?=\S)([^$\n]{1,200}?[^\s\\$]|[^\s$\\])\$(?![\d$])/g, function (w, b, t) { return exaIsMath(t) ? b + draw(w.slice(b.length), t, false) : w; });
  });
  if (notes) {
    each(function (p) {
      return p.replace(/^\[\^([^\]\s]+)\]:[ \t]+(.+(?:\n[ \t]{2,}\S.*)*)\n?/gm, function (_, id, words) { said[id] = words.replace(/\n\s+/g, ' '); return ''; });
    });
    each(function (p) {
      return p.replace(/\s?\[\^([^\]\s]+)\]/g, function (w, id) {
        if (!said[id]) return w;
        var n = order.indexOf(id) + 1, again = n > 0;
        if (!again) n = order.push(id);
        return keep('<sup class="exa-note"><a href="#exa-note-' + no + '-' + n + '"' + (again ? '' : ' id="exa-from-' + no + '-' + n + '"') + ' aria-label="Note ' + n + '">' + n + '</a></sup>');
      });
    });
  }
  if (!kept.length) return null;
  var back = function (/** @type {string} */ html) { return html.replace(/(\d+)/g, function (_, n) { return kept[Number(n)]; }); };
  return { src: parts.join(''), after: function (/** @type {string} */ html) {
    return back(html) + (order.length ? '<ol class="exa-notes">' + order.map(function (id, i) {
      return '<li id="exa-note-' + no + '-' + (i + 1) + '">' + back(inline(said[id])) + ' <a class="exa-back" href="#exa-from-' + no + '-' + (i + 1) + '" aria-label="Back to where you were reading">↑</a></li>';
    }).join('') + '</ol>' : '');
  } };
}

if (exaOn('note_marks')) document.addEventListener('click', function (e) {
  var a = e.target instanceof Element ? /** @type {HTMLAnchorElement | null} */ (e.target.closest('.exa-note a, a.exa-back')) : null;
  var to = a ? document.getElementById(String(a.getAttribute('href')).slice(1)) : null, t = $('transcript');
  if (!a || !to || !t || !t.contains(to)) return;
  e.preventDefault();
  // Only the chat itself moves, never the page round it.
  var box = t.getBoundingClientRect(), there = to.getBoundingClientRect();
  if (there.top < box.top + 80 || there.bottom > box.bottom - 80) t.scrollTop += there.top - box.top - box.height * 0.35;
  to.classList.add('exa-here');
  window.setTimeout(function () { if (to) to.classList.remove('exa-here'); }, 1600);
  var next = /** @type {HTMLElement | null} */ (to.matches('a') ? to : to.querySelector('.exa-back'));
  if (next) next.focus({ preventScroll: true });
  if (a.closest('.exa-note')) exaUsed('note_marks', 'went', '');
});

/* --- table_align --- */

/** How each column of a table stands: '' as it is, 'exa-r' to the right, 'exa-c' in the middle.
 * @param {string[]} rule the cells under the heading, with their colons @param {string[][]} rows @returns {string[]} */
function exaColumns(rule, rows) {
  return rule.map(function (c, i) {
    if (/^:-+:$/.test(c)) return 'exa-c';
    if (/^-+:$/.test(c)) return 'exa-r';
    if (/^:/.test(c)) return '';
    var said = rows.map(function (r) { return String(r[i] || '').replace(/[*_~]/g, '').trim(); }).filter(function (s) { return s && !/^(?:[-–—]|n\/a)$/i.test(s); });
    if (!i || said.length < 2) return '';
    var years = said.every(function (s) { return /^(?:19|20)\d{2}$/.test(s); });
    return !years && said.every(function (s) { return !!handyNumber(s); }) ? 'exa-r' : '';
  });
}

/* --- an answer dressed once it is whole --- */

var EXA_SKIP = 'code, pre, a, button, input, kbd, samp, textarea, sup, .exa-check, .exa-math, .tap-choices, .cites, .card-head, .tool, .smo-yours';

/** The words the person asked this answer with. @param {Element} turn */
function exaAsked(turn) {
  var n = turn.previousElementSibling;
  while (n && !(n.classList.contains('user') && !n.classList.contains('steered'))) n = n.previousElementSibling;
  return n ? answerBodies(n).map(function (b) { return String(/** @type {any} */ (b).__raw || b.textContent || ''); }).join('\n').slice(0, 6000) : '';
}

/** The words of a part of an answer without what Rouh's page put in them. @param {Element} n */
function exaWords(n) {
  var c = /** @type {Element} */ (n.cloneNode(true));
  c.querySelectorAll('.smo-yours, .smo-saved, .exa-check, .exa-try, .tru-serves, .tru-diff-is, .act, .ctl, .kind-copy, .kn-table-open, .step-tick, .exa-notes, .exa-note, svg').forEach(function (x) { x.remove(); });
  c.querySelectorAll('br').forEach(function (b) { b.replaceWith(' '); });
  c.querySelectorAll('p, li, h3, h4, h5, h6, td, th').forEach(function (b) { b.append(' '); });
  return (c.textContent || '').replace(/\s+/g, ' ').trim();
}

/** @param {number} n */
function exaSay(n) { return n.toLocaleString(undefined, { maximumFractionDigits: 6 }); }

/** A line that says what the page worked out, where it is about, with a way to have it put right.
 * @param {Element} after @param {string} name @param {string} says @param {string} [ask] what is written to Rouh; none where all is well */
function exaLine(after, name, says, ask) {
  var p = el('p', 'exa-check');
  p.dataset.exa = name;
  p.appendChild(el('span', null, says));
  if (ask) {
    var words = ask, b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small exa-fix', 'Ask Rouh to fix it'));
    b.type = 'button';
    b.title = 'Writes it in your message box, for you to send';
    b.addEventListener('click', function () {
      var box = handyBox();
      if (!box) return;
      var had = box.value.replace(/\s+$/, '');
      if (had.indexOf(words) < 0) warmPut(box, had.length, box.value.length, (had ? '\n' : '') + words);
      box.focus();
      growInput();
      // It is in the box now; what is wrong is still said.
      b.hidden = true;
      exaUsed(name, 'asked', '');
    });
    p.appendChild(b);
  }
  after.after(p);
}

/* sum_check */

var EXA_SUM = /(^|[\s:;,("“=≈])([(€$£]*\d[\d.,]*%?(?:\s?[)]?\s?[+\-−–×x*·÷/]\s?[(€$£]*\d[\d.,]*%?\)?)+)\s?=\s?([-−]?)[€$£]?\s?(\d[\d.,]*\d|\d)(%?)(?!\d)/g;

/** @param {Element} body */
function exaSums(body) {
  var said = 0;
  body.querySelectorAll('p, li, td').forEach(function (line) {
    if (said >= 3 || line.closest('.exa-check, blockquote .exa-check') || line.querySelector('p, li')) return;
    var words = exaWords(line), m;
    EXA_SUM.lastIndex = 0;
    while (said < 3 && (m = EXA_SUM.exec(words))) {
      var after = words.slice(m.index + m[0].length);
      // One step of a longer sum, or an answer in another unit than its numbers.
      if (/^\s?[+\-−×x*·÷/^=(](?![a-z])/i.test(after) && !/^\s?-\s/.test(after)) continue;
      if (/^\s?(?:k|m|bn|b|million|billion|thousand|h|hrs?|hours?|min(?:ute)?s?|sec(?:ond)?s?|days?|weeks?|months?|years?|dozen)\b/i.test(after)) continue;
      if (/[\p{L}\d)^]\s?[+\-−×x*·÷/^]\s?$/u.test(words.slice(0, m.index + m[1].length))) continue;
      var left = m[2].replace(/[€$£]/g, '').replace(/·/g, '*').replace(/[.,]$/, '');
      // A day or a part of an address is no sum.
      if (/^\d{1,4}([-/.])\d{1,2}\1\d{1,4}$/.test(left.replace(/\s/g, ''))) continue;
      var is = smoSum(left), right = smoSum(m[4] + '+0');
      if (is == null || right == null) continue;
      if (m[3]) right = -right;
      var places = (m[4].match(/[.,](\d{1,2}|\d{4,})$/) || ['', ''])[1].length;
      var tries = m[5] ? [is * 100, is] : [is, is * 100];
      var exact = !/[÷/%.]/.test(left), near = function (/** @type {number} */ n) {
        var off = Math.abs(n - Number(right));
        return off <= Math.pow(10, -places) * (exact ? 0.5 : 1) + 1e-9 || (!exact && off <= Math.abs(n) * 0.006);
      };
      if (near(tries[0]) || ((m[5] || /[÷/]/.test(left)) && near(tries[1]))) continue;
      // 1.000 is a thousand in much of Europe: read that way too before it is called wrong.
      if (/\d\.\d{3}(?!\d)/.test(m[0])) {
        var flat = function (/** @type {string} */ x) { return smoSum(x.replace(/\.(?=\d{3}(?!\d))/g, '')); };
        var one = flat(left), two = flat(m[4] + '+0');
        if (one != null && two != null && Math.abs(one - two) <= Math.abs(one) * 0.006) continue;
      }
      var good = m[5] ? tries[0] : is, rounded = Math.round(good * 100) / 100;
      var sum = m[2].trim(), mark = m[5] || '';
      exaLine(line.tagName === 'P' && !line.closest('li') ? line : line.lastElementChild && line.lastElementChild.matches('ul, ol') ? line.lastElementChild : line.lastChild instanceof Element ? line.lastChild : line.appendChild(document.createElement('span')),
        'sum_check', sum + ' is ' + exaSay(rounded) + mark + ', not ' + m[3] + m[4] + mark + '.',
        'Check this sum: ' + sum + ' is ' + exaSay(rounded) + mark + ', not ' + m[3] + m[4] + mark + '. Put it right, and everything that follows from it.');
      said += 1;
    }
  });
}

/* total_check and share_check */

var EXA_SPLIT = /\b(?:shares?|split|allocat\w*|portions?|proportions?|weight(?:s|ing)?|breakdown|distribut\w*|portfolio|mix|divid(?:e|ed)|% of (?:the )?(?:total|budget|income|time|whole))\b|разпредел|дял|дялове/i;

/** A percentage alone in a cell. @param {string} s */
function exaPercent(s) { var m = /^~?(\d+(?:[.,]\d+)?)\s?%$/.exec(s.trim()); return m ? Number(m[1].replace(',', '.')) : null; }

/** What does not make 100, or '' when it does, or is not a split at all. @param {number[]} parts */
function exaNotWhole(parts) {
  var sum = Math.round(parts.reduce(function (a, b) { return a + b; }, 0) * 100) / 100;
  if (parts.length < 3 || sum < 75 || sum > 130 || Math.abs(sum - 100) <= Math.max(1, parts.length * 0.5)) return '';
  return exaSay(sum) + '%';
}

/** @param {Element} body @param {string} asked */
function exaTables(body, asked) {
  body.querySelectorAll('table').forEach(function (x) {
    var table = /** @type {HTMLTableElement} */ (x), head = table.tHead ? table.tHead.rows[0] : null, rows = handyRows(table);
    if (!head || rows.length < 3 || table.closest('dialog')) return;
    var after = table.closest('.kind-table') || table, last = rows[rows.length - 1], totals = rows.filter(handyTotalRow);
    var before = after.previousElementSibling ? exaWords(after.previousElementSibling) : '';
    Array.prototype.forEach.call(head.cells, function (/** @type {HTMLTableCellElement} */ h, /** @type {number} */ col) {
      var name = handyCell(h);
      if (!col || !name) return;
      var isTotal = totals.length === 1 && totals[0] === last;
      var cells = rows.slice(0, isTotal ? -1 : undefined).map(function (r) { return handyCell(r.cells[col]); });
      var parts = cells.map(exaPercent);
      if (exaOn('share_check') && !after.nextElementSibling?.matches('.exa-check') && parts.every(function (p) { return p != null; }) && EXA_SPLIT.test(name + ' ' + before + ' ' + asked)) {
        var not = exaNotWhole(/** @type {number[]} */ (parts));
        if (not) { exaLine(after, 'share_check', 'The ' + name + ' column adds up to ' + not + ', not 100%.', 'The ' + name + ' column of your table adds up to ' + not + ', not 100%. Put it right.'); return; }
      }
      if (!exaOn('total_check') || !isTotal || handyNoSum(name)) return;
      // What is taken off is often written without its minus.
      if (rows.some(function (r) { return /discount|refund|less\b|minus|deduct|credit|отстъпка/i.test(handyCell(r.cells[0])); })) return;
      var total = handyNumber(handyCell(last.cells[col])), nums = cells.filter(Boolean).map(handyNumber);
      if (!total || nums.length < 2 || total.unit.indexOf('%') >= 0 || nums.some(function (n) { return !n || !total || n.unit !== total.unit; })) return;
      var places = 0, sum = 0;
      nums.concat([total]).forEach(function (n) { if (n) places = Math.max(places, (String(n.n).split('.')[1] || '').length); });
      nums.forEach(function (n) { if (n) sum += n.n; });
      sum = Math.round(sum * 1e4) / 1e4;
      if (Math.abs(sum - total.n) <= Math.pow(10, -places) * 1.01) return;
      var was = handyCell(last.cells[col]), shown = /^\D*\d/.test(was) && total.unit && !/^[\d(+−-]/.test(was) ? total.unit + exaSay(sum) : exaSay(sum) + (total.unit ? ' ' + total.unit : '');
      exaLine(after, 'total_check', 'The ' + name + ' column adds up to ' + shown + ', not ' + was + '.', 'The ' + name + ' column of your table adds up to ' + shown + ', not ' + was + '. Put it right, and everything that follows from it.');
    });
  });
}

/** A list that splits something. @param {Element} body @param {string} asked */
function exaSplits(body, asked) {
  body.querySelectorAll('ul, ol').forEach(function (list) {
    if (list.closest('li, .exa-notes') || list.children.length < 3) return;
    var parts = Array.prototype.map.call(list.children, function (/** @type {Element} */ li) {
      var got = exaWords(li).match(/\d+(?:[.,]\d+)?\s?%/g);
      return got && got.length === 1 ? Number(got[0].replace(/\s?%/, '').replace(',', '.')) : null;
    });
    var before = list.previousElementSibling ? exaWords(list.previousElementSibling) : '';
    if (parts.some(function (/** @type {number | null} */ p) { return p == null; }) || !EXA_SPLIT.test(before + ' ' + asked)) return;
    var not = exaNotWhole(/** @type {number[]} */ (parts));
    if (not) exaLine(list, 'share_check', 'These add up to ' + not + ', not 100%.', 'The percentages in your list add up to ' + not + ', not 100%. Put it right.');
  });
}

/* limit_check */

var EXA_NO = '(\\d{1,3}(?:[, ]\\d{3})+|\\d+)';
var EXA_LIMIT = new RegExp('\\b(?:under|within|below|at most|no (?:more|longer) than|not more than|up to|max(?:imum)?(?: of)?|(?:fewer|less|shorter) than|limit(?: of|:)?|до|най-много|под)\\s+' + EXA_NO + '[ -]?(words?|characters?|chars?|letters|думи|знака|символа)'
  + '|' + EXA_NO + '[ -]?(words?|characters?|chars?|letters|думи|знака|символа)(?: (?:or (?:less|fewer|under)|max(?:imum)?|limit|at most|tops))', 'iu');

/** @param {string} s @param {boolean} words */
function exaCount(s, words) { return words ? (s.match(/[\p{L}\p{N}][\p{L}\p{N}'’\-.,@/]*/gu) || []).length : Array.from(s).length; }

/** @param {Element} body @param {string} asked */
function exaLimit(body, asked) {
  var m = EXA_LIMIT.exec(asked);
  if (!m) return;
  var most = Number((m[1] || m[3]).replace(/[, ]/g, '')), unit = m[2] || m[4], words = /^(?:words?|думи)$/i.test(unit);
  if (!(most >= 5)) return;
  var name = words ? 'words' : 'characters', block = body.querySelector('.b-text') || body;
  var kids = Array.prototype.filter.call(block.children, function (/** @type {Element} */ k) { return !k.matches('.exa-check, .smo-mail, .exa-notes, hr'); });
  var lists = kids.filter(function (/** @type {Element} */ k) { return k.matches('ul, ol') && k.children.length > 1; });
  // Several to choose from, each to its own length.
  if (lists.length === 1 && /\beach\b|\b(?:headlines?|titles?|subject lines?|taglines?|slogans?|names?|options?|versions?|tweets?|posts?|captions?|descriptions?)\b/i.test(asked)) {
    var longest = 0, over = 0;
    Array.prototype.forEach.call(lists[0].children, function (/** @type {Element} */ li) {
      var n = exaCount(exaWords(li).replace(/\s*[([]\d+ ?(?:words?|characters?|chars?)[)\]]\s*$/i, '').replace(/^["“](.*)["”]$/, '$1'), words);
      longest = Math.max(longest, n);
      if (n > most) over += 1;
    });
    exaLine(lists[0], 'limit_check', over ? over + ' of these ' + (over === 1 ? 'has' : 'have') + ' more than ' + exaSay(most) + ' ' + name + '. The longest has ' + exaSay(longest) + '.'
      : 'The longest has ' + exaSay(longest) + ' ' + name + '.',
      over ? over + ' of these ' + (over === 1 ? 'has' : 'have') + ' more than ' + exaSay(most) + ' ' + name + '. Shorten ' + (over === 1 ? 'it' : 'them') + '.' : '');
    return;
  }
  // The draft itself, where the answer keeps it apart; else the answer without its first and last words to the person.
  var drafts = block.querySelectorAll('.smo-quote, blockquote:not(.smo-quote blockquote), .code-box.smo-words'), at = kids[kids.length - 1], said = '';
  if (drafts.length === 1) { at = drafts[0]; said = exaWords(at); }
  else {
    if (kids.length > 1 && /:$/.test(exaWords(kids[0]))) kids.shift();
    if (kids.length > 1 && /^(?:want|would you|let me know|i can|if you|do you want|shall i|need|that(?:'|’)s|this is \d|\(?\d+ (?:words|characters))/i.test(exaWords(kids[kids.length - 1]))) kids.pop();
    if (!kids.length) return;
    at = kids[kids.length - 1];
    said = kids.map(exaWords).join(' ');
  }
  var n = exaCount(said, words);
  // Far past it, the limit was for something else in what they asked.
  if (!n || n > most * 4) return;
  exaLine(at.closest('.kind-table') || at, 'limit_check', n > most ? 'That is ' + exaSay(n) + ' ' + name + '. You asked for at most ' + exaSay(most) + '.' : exaSay(n) + ' ' + name + '.',
    n > most ? 'That is ' + exaSay(n) + ' ' + name + '. Shorten it to at most ' + exaSay(most) + '.' : '');
}

/* count_check */

var EXA_WORDS = /** @type {Record<string, number>} */ ({ three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, twelve: 12, fifteen: 15, twenty: 20, 'три': 3, 'четири': 4, 'пет': 5, 'шест': 6, 'седем': 7, 'осем': 8, 'девет': 9, 'десет': 10 });
var EXA_MANY = /(?:^|[\s"“(])(?:give me|list|name|suggest|write|show me|find(?: me)?|i need|i want|make(?: me)?|come up with|what are|think of|recommend|top|best|дай ми|напиши|изброй|предложи)\s+(?:(?:me|the|a list of|your|exactly|top|best|my)\s+)*(\d{1,2}|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|три|четири|пет|шест|седем|осем|девет|десет)\s+(?!(?:minutes?|hours?|days?|weeks?|months?|years?|words?|characters?|sentences?|paragraphs?|lines?|people|percent|euros?|dollars?|pages?|or|to|and|x|in|am|pm|-)\b)(?:\p{L}[\p{L}'-]*\s+){0,3}?\p{L}[\p{L}'-]*(?:s|и|а|я)\b/iu;

/** @param {Element} body @param {string} asked */
function exaMany(body, asked) {
  var m = EXA_MANY.exec(asked);
  if (!m || EXA_MANY.exec(asked.slice(m.index + m[0].length))) return;
  var want = Number(m[1]) || EXA_WORDS[m[1].toLowerCase()] || 0, block = body.querySelector('.b-text') || body;
  var lists = Array.prototype.filter.call(block.children, function (/** @type {Element} */ k) { return k.matches('ol, ul') && !k.matches('.exa-notes'); });
  // One list under one another's headings is counted as one; a list of its own after a numbered one is not.
  var numbered = lists.filter(function (/** @type {Element} */ l) { return l.tagName === 'OL'; });
  if (!(want >= 3) || (numbered.length ? numbered : lists).length !== 1) return;
  var list = (numbered.length ? numbered : lists)[0], has = list.children.length;
  if (has === want || has < 2) return;
  exaLine(list, 'count_check', 'You asked for ' + want + '. This list has ' + has + '.', has < want ? 'You gave me ' + has + ', and I asked for ' + want + '. Add the ' + (want - has === 1 ? 'one' : want - has) + ' missing.'
    : 'You gave me ' + has + ', and I asked for ' + want + '. Keep the best ' + want + '.');
}

/* link_short */

/** @param {Element} body */
function exaLinks(body) {
  body.querySelectorAll('a[href^="http"]').forEach(function (x) {
    var a = /** @type {HTMLAnchorElement} */ (x), said = (a.textContent || '').trim();
    if (a.children.length || said.length <= 48 || !/^(?:https?:\/\/|www\.)\S+$/i.test(said) || a.closest('pre, code')) return;
    var url;
    try { url = new URL(a.href); } catch (err) { return; }
    var parts = url.pathname.split('/').filter(Boolean), end = parts[parts.length - 1] || '';
    try { end = decodeURIComponent(end); } catch (err) { /* as it is written */ }
    if (end.length > 28) end = end.slice(0, 27) + '…';
    a.textContent = url.hostname.replace(/^www\./, '') + (end ? (parts.length > 1 ? '/…/' : '/') + end : '/…');
    a.title = said;
    a.classList.add('exa-short');
  });
}

/* way_round */

var EXA_RTL = /[֐-ࣿיִ-﷿ﹰ-ﻼ]/, EXA_STRONG = /[\p{L}]/u;

/** @param {Element} body */
function exaRound(body) {
  if (!EXA_RTL.test(body.textContent || '')) return;
  body.querySelectorAll('p, li, h3, h4, h5, h6, td, th, blockquote').forEach(function (n) { if (!n.hasAttribute('dir')) n.setAttribute('dir', 'auto'); });
  body.querySelectorAll('ul, ol, table').forEach(function (n) {
    var first = EXA_STRONG.exec(n.textContent || '');
    // Its marks and its columns begin on the side its words do.
    if (first && EXA_RTL.test(first[0])) { n.setAttribute('dir', 'rtl'); n.classList.add('exa-rtl'); }
  });
  // Words with no paragraph of their own.
  if (!body.querySelector('p, li, table')) body.setAttribute('dir', 'auto');
}

/* place_map */

var EXA_STREET = "(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Way|Court|Ct|Place|Pl|Square|Sq|Highway|Hwy|Terrace|Parkway|Pkwy|Crescent|Close|Quay|Row)";
var EXA_CITY = "(?:,\\s(?:\\d{4,5}\\s)?\\p{Lu}[\\p{L}'’.-]*\\p{Ll}(?:\\s\\p{Lu}[\\p{L}'’.-]*\\p{Ll}){0,2})?(?:,?\\s[A-Z]{2}\\b)?(?:,?\\s(?:\\d{5}(?:-\\d{4})?|\\d{4}|[A-Z]{1,2}\\d[\\dA-Z]?\\s?\\d[A-Z]{2})\\b)?";
var EXA_PLACE = new RegExp("(?<![\\p{L}\\d.,-])(?:"
  + "\\d{1,5}[A-Za-z]?\\s(?:[NSEW]\\.?\\s)?(?:(?:\\p{Lu}[\\p{L}'’.-]*|\\d{1,3}(?:st|nd|rd|th))\\s){1,3}" + EXA_STREET + "\\b\\.?(?:,?\\s(?:Suite|Ste|Apt|Unit|Floor|#)\\.?\\s?[\\w-]+)?"
  + "|\\p{Lu}[\\p{Ll}-]+(?:straße|strasse|str\\.|platz|allee|gasse)\\s\\d{1,4}[a-z]?"
  + "|(?:ul\\.|bul\\.|ул\\.|бул\\.|Rue|Via|Viale|Calle|Carrer|Avenida|Av\\.|Plaza|Piazza|Rua|Avenue|Boulevard)\\s(?:(?:de|du|des|la|le|del|della|di|dei|da|do|dos|d['’])\\s?){0,2}[\"“„]?\\p{Lu}[\\p{L}'’.-]*(?:\\s\\p{Lu}[\\p{L}'’.-]*){0,3}[\"”“]?,?\\s(?:№\\s?)?\\d{1,4}[a-zA-Z]?"
  + "|\\d{1,4}(?:\\s?bis)?,?\\s(?:rue|avenue|boulevard|place|quai)\\s(?:(?:de|du|des|la|le|de la|d['’])\\s?){0,2}\\p{Lu}[\\p{L}'’-]*(?:\\s\\p{Lu}[\\p{L}'’-]*){0,2}"
  + ")" + EXA_CITY, 'gu');

/** @param {Element} body */
function exaPlaces(body) {
  smoTexts(body, EXA_SKIP, /\d.*\p{Lu}|\p{Lu}.*\d/u).forEach(function (text) {
    var data = text.data, last = 0, m, frag = document.createDocumentFragment();
    EXA_PLACE.lastIndex = 0;
    while ((m = EXA_PLACE.exec(data))) {
      var words = m[0].replace(/[\s,.]+$/, '');
      // "5 Star Way" and "In 2024 Apple Way" are no addresses by themselves.
      if (/\s(?:Way|Row|Close|Place|Court|Drive|Square|Highway)$/.test(words) && !/,/.test(words) || /\b(?:in|since|by|until)\s$/i.test(data.slice(0, m.index))) continue;
      var a = /** @type {HTMLAnchorElement} */ (el('a', 'exa-place', words));
      a.href = 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(words);
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.title = 'Open on the map';
      frag.append(document.createTextNode(data.slice(last, m.index)), a);
      last = m.index + words.length;
    }
    if (!last) return;
    frag.appendChild(document.createTextNode(data.slice(last)));
    text.replaceWith(frag);
  });
}

/* blank_fill */

/** A blank to fill in: [Your name], [date]; never a link, a tick box, a quoted aside or a part of code. */
var EXA_BLANK = /(?<![\w\])!])\[(?!(?:x|sic|ok|info|warn|warning|error|debug|trace|fail|pass|\.\.\.|…|citation needed|edited?|laughs?|inaudible|image|photo)\])(?=[^\]]*\p{L}{2})([^[\]\n^]{2,48})\](?![(:[])/giu;

/** What was filled in, by the answer's own words, so a drawing over again keeps it. @type {Record<string, Record<string, string>>} */
var EXA_FILLED = {};
try { EXA_FILLED = JSON.parse(window.sessionStorage.getItem('rouh.blanks') || '{}') || {}; } catch (err) { EXA_FILLED = {}; }

/** Kept while this tab is open, for the answers filled in last. */
function exaKeepFilled() {
  Object.keys(EXA_FILLED).slice(0, -20).forEach(function (k) { delete EXA_FILLED[k]; });
  try { window.sessionStorage.setItem('rouh.blanks', JSON.stringify(EXA_FILLED)); } catch (err) { /* on the screen all the same */ }
}

/** @param {string} words */
function exaKey(words) {
  for (var h = 5381, i = 0; i < words.length; i++) h = ((h * 33) ^ words.charCodeAt(i)) >>> 0;
  return words.length + '.' + h;
}

/** An answer's words with its blanks as they were filled in. @param {any} body @param {string} words */
function exaFilled(body, words) {
  var got = body && EXA_FILLED[exaKey(String(body.__raw || ''))];
  return got && exaOn('blank_fill') ? words.replace(EXA_BLANK, function (w, name) { return got[name] || w; }) : words;
}

/** @param {Element} body @param {Element} at */
function exaBlanks(body, at) {
  // In a box of words too, such as a letter; never in real code.
  smoTexts(at, 'a, button, input, kbd, samp, textarea, sup, .exa-check, .exa-math, .tap-choices, .cites, code:not(.smo-words code), pre:not(.smo-words > pre)', /\[/).forEach(function (text) {
    var data = text.data, last = 0, m, frag = document.createDocumentFragment();
    EXA_BLANK.lastIndex = 0;
    while ((m = EXA_BLANK.exec(data))) {
      // Words of the sentence, which break over a line as words do; a button would not.
      var b = el('span', 'exa-blank', m[0]);
      b.setAttribute('role', 'button');
      b.tabIndex = 0;
      b.dataset.blank = m[1];
      frag.append(document.createTextNode(data.slice(last, m.index)), b);
      last = m.index + m[0].length;
    }
    if (!last) return;
    frag.appendChild(document.createTextNode(data.slice(last)));
    text.replaceWith(frag);
  });
  exaBlanksShow(body);
}

/** Each blank of an answer as it stands now. @param {any} body */
function exaBlanksShow(body) {
  var got = EXA_FILLED[exaKey(String(body.__raw || ''))] || {};
  body.querySelectorAll('.exa-blank').forEach(function (/** @type {HTMLElement} */ b) {
    var name = b.dataset.blank || '', now_ = got[name] || '';
    b.textContent = now_ || '[' + name + ']';
    b.classList.toggle('filled', !!now_);
    b.setAttribute('aria-label', now_ ? now_ + ', filled in for ' + name + '. Press to change it' : 'Fill in: ' + name);
    b.title = now_ ? 'Change it' : 'Fill it in';
  });
}

/** Typing over a blank, where it stands. @param {HTMLElement} b */
function exaBlankEdit(b) {
  var body = /** @type {any} */ (b.closest('.turn-body'));
  if (!body) return;
  var key = exaKey(String(body.__raw || '')), name = b.dataset.blank || '', was = (EXA_FILLED[key] || {})[name] || '';
  var box = /** @type {HTMLInputElement} */ (el('input', 'exa-blank-in'));
  box.type = 'text';
  box.value = was;
  box.placeholder = name;
  box.setAttribute('aria-label', name);
  box.autocomplete = 'off';
  box.setAttribute('enterkeyhint', 'next');
  var fit = function () { box.style.width = Math.min(32, Math.max(8, (box.value || name).length + 2)) + 'ch'; };
  fit();
  var done = false;
  /** @param {boolean} keep @param {number} step which blank comes next: 1, -1, or 0 for none */
  var end = function (keep, step) {
    if (done) return;
    done = true;
    var said = box.value.replace(/\s+/g, ' ').trim();
    box.replaceWith(b);
    if (keep && said !== was) {
      var all = EXA_FILLED[key] || (EXA_FILLED[key] = {});
      if (said) all[name] = said; else delete all[name];
      exaKeepFilled();
      exaBlanksShow(body);
      // The mail button carries the words as they are now.
      var mail = body.querySelector('.smo-mail');
      if (mail && smoOn('mail_open')) { mail.remove(); smoMailDraw(body); }
      if (said) exaUsed('blank_fill', 'filled', '');
    }
    if (!step) return;
    var blanks = Array.prototype.slice.call(body.querySelectorAll('.exa-blank')), i = blanks.indexOf(b);
    var next = blanks.slice(step > 0 ? i + 1 : 0, step > 0 ? undefined : i).filter(function (/** @type {Element} */ n) { return !n.classList.contains('filled'); });
    var to = next[step > 0 ? 0 : next.length - 1];
    // The last one: done, with no frame left round it.
    if (to) exaBlankEdit(to);
  };
  box.addEventListener('input', fit);
  box.addEventListener('blur', function () { end(true, 0); });
  box.addEventListener('keydown', function (e) {
    if (e.isComposing) return;
    e.stopPropagation();
    if (e.key === 'Escape') { e.preventDefault(); end(false, 0); b.focus({ preventScroll: true }); }
    else if (e.key === 'Enter' || e.key === 'Tab') { e.preventDefault(); end(true, e.shiftKey ? -1 : 1); }
  });
  b.replaceWith(box);
  box.focus({ preventScroll: true });
  box.select();
}

/* html_try */

/** @param {Element} body */
function exaTries(body) {
  body.querySelectorAll('.code-box').forEach(function (box) {
    var code = (box.querySelector('code') || box).textContent || '', lang = /** @type {HTMLElement} */ (box).dataset.lang || '';
    var svg = /^\s*(?:<\?xml[^>]*>\s*)?<svg[\s>]/i.test(code) && /<\/svg>/i.test(code);
    var page = !svg && (/^\s*(?:<!doctype html|<html[\s>])/i.test(code) || (/^html?$/.test(lang) && /<(?:div|p|h\d|button|form|table|section|main|body|canvas|style|script|input|ul|nav|header)[\s>]/i.test(code)));
    if (!svg && !page || box.nextElementSibling && box.nextElementSibling.matches('.exa-try')) return;
    var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small exa-try', svg ? 'See the picture' : 'See it working'));
    b.type = 'button';
    b.addEventListener('click', function () { exaTryOpen(code, svg); });
    box.after(b);
  });
}

/** What Rouh wrote as code, drawn in a frame that can reach nothing of Rouh's and nothing outside it.
 * @param {string} code @param {boolean} svg */
function exaTryOpen(code, svg) {
  var old = document.getElementById('exaTryDlg');
  if (old) old.remove();
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'kn-table-dlg exa-try-dlg'));
  dlg.id = 'exaTryDlg';
  dlg.setAttribute('aria-labelledby', 'exaTryHead');
  var head = el('div', 'kn-table-head'), title = /<title>([^<]{1,80})<\/title>/i.exec(code), h = el('h2', title || !svg ? 'kn-table-title' : 'sr-only', '');
  h.id = 'exaTryHead';
  // As the browser reads it: a & in a name is one sign.
  h.textContent = title && new DOMParser().parseFromString(title[1], 'text/html').body.textContent || (svg ? 'The picture' : 'The page');
  var close = /** @type {HTMLButtonElement} */ (el('button', 'ctl small kn-table-close', 'Close'));
  close.type = 'button';
  close.addEventListener('click', function () { dlg.close(); });
  head.append(h, close);
  var frame = document.createElement('iframe');
  frame.className = 'exa-try-frame';
  frame.setAttribute('sandbox', 'allow-scripts');
  frame.setAttribute('referrerpolicy', 'no-referrer');
  frame.title = h.textContent || '';
  frame.srcdoc = '<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="' + HTML_FRAME_CSP + '"><meta name="viewport" content="width=device-width, initial-scale=1">'
    + (svg ? '<style>html,body{height:100%;margin:0}body{display:grid;place-items:center;background:#fff}svg{max-width:96vw;max-height:96vh}</style>' : '')
    + code.replace(/^\s*<!doctype[^>]*>/i, '').replace(/^\s*<\?xml[^>]*>/, '');
  dlg.append(head, frame);
  // What the page asks for from other sites is not fetched, and it says so rather than looking broken.
  if (/<(?:script|link)[^>]+(?:src|href)\s*=\s*["']?(?:https?:)?\/\//i.test(code)) dlg.appendChild(el('p', 'exa-try-note', 'This page also uses files from other sites, which are not loaded here.'));
  dlg.addEventListener('close', function () { dlg.remove(); });
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  document.body.appendChild(dlg);
  dlg.showModal();
  close.focus();
  exaUsed('html_try', 'opened', svg ? 'a picture' : 'a page');
}

/* table_chart and table_turn: two more ways to see a table opened at full size */

/** @param {HTMLElement} dlg @param {HTMLElement} body @param {HTMLTableElement} table */
function exaTableDress(dlg, body, table) {
  var head = table.tHead ? table.tHead.rows[0] : null, all = handyRows(table);
  if (!head || all.length < 2 || head.cells.length < 2) return;
  var titles = Array.prototype.map.call(head.cells, handyCell), foot = dlg.querySelector('.kn-table-foot');
  /** The columns whose cells are all amounts. @type {number[]} */
  var cols = [];
  titles.forEach(function (/** @type {string} */ t, /** @type {number} */ i) {
    var cells = all.map(function (r) { return handyCell(r.cells[i]); }), got = cells.filter(Boolean).map(handyNumber);
    if (i && t && got.length > 1 && got.length >= cells.length * 0.6 && got.every(function (g) { return !!g && g.unit === (got[0] || g).unit; })
      && !/^(?:year|година|id|no\.?|#|phone|телефон)$/i.test(t)) cols.push(i);
  });
  var chart = exaOn('table_chart') && cols.length > 0, turn = exaOn('table_turn') && all.length <= 40 && head.cells.length >= 3;
  if (!chart && !turn) return;
  if (!foot) { foot = el('div', 'kn-table-foot'); dlg.appendChild(foot); }
  var other = el('div', 'exa-seen'), as = '', col = cols[0];
  other.hidden = true;
  body.appendChild(other);
  /** @type {Record<string, HTMLButtonElement>} */
  var buttons = {};
  var show = function (/** @type {string} */ want) {
    as = want;
    table.hidden = !!as;
    other.hidden = !as;
    other.textContent = '';
    // The rows kept by the box above, in the order they stand.
    var rows = handyRows(table).filter(function (r) { return !r.hidden && !r.classList.contains('tru-off'); });
    if (as === 'turn') {
      var turned = exaTurned(table, rows);
      other.appendChild(turned);
      moreInWindow(turned);
    }
    if (as === 'bars') exaBars(other, titles, rows, cols, col, function (n) { col = n; show('bars'); });
    dlg.querySelectorAll('.hd-totals, .kn-table-size').forEach(function (n) { n.classList.toggle('exa-off', !!as); });
    Object.keys(buttons).forEach(function (k) { buttons[k].setAttribute('aria-pressed', String(k === as)); });
    body.scrollTop = 0; body.scrollLeft = 0;
  };
  var add = function (/** @type {string} */ k, /** @type {string} */ words, /** @type {string} */ name, /** @type {string} */ event) {
    var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small exa-as exa-as-' + k, words));
    b.type = 'button';
    b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', function () { show(as === k ? '' : k); if (as) exaUsed(name, event, all.length + ' rows'); });
    buttons[k] = b;
    /** @type {Element} */ (foot).appendChild(b);
  };
  if (chart) add('bars', 'Bars', 'table_chart', 'drawn');
  if (turn) add('turn', 'Swap rows and columns', 'table_turn', 'turned');
  var q = dlg.querySelector('.hd-filter');
  if (q) q.addEventListener('input', function () { if (as) show(as); });
  // The rows were changed by another button of the window (`rouh/first_true.py`, rows_differ).
  /** @type {any} */ (dlg).__exaAgain = function () { if (as) show(as); };
}

/** @param {HTMLTableElement} table @param {HTMLTableRowElement[]} rows */
function exaTurned(table, rows) {
  var out = /** @type {HTMLTableElement} */ (el('table', 'md-table')), lines = [/** @type {HTMLTableSectionElement} */ (table.tHead).rows[0]].concat(rows);
  var put = function (/** @type {HTMLTableRowElement} */ to, /** @type {HTMLTableCellElement | undefined} */ from, /** @type {boolean} */ head) {
    var c = document.createElement(head ? 'th' : 'td');
    if (!from) { to.appendChild(c); return; }
    // The words of a heading, not its sorting.
    var said = from.querySelector('.hd-sort') || from;
    Array.prototype.forEach.call(said.childNodes, function (/** @type {Node} */ n) { c.appendChild(n.cloneNode(true)); });
    to.appendChild(c);
  };
  var top = out.createTHead().insertRow(), body = out.createTBody();
  lines.forEach(function (l) { put(top, l.cells[0], true); });
  for (var i = 1; i < lines[0].cells.length; i++) {
    var r = body.insertRow();
    lines.forEach(function (l, n) { put(r, l.cells[i], !n); });
  }
  return out;
}

/** @param {HTMLElement} to @param {string[]} titles @param {HTMLTableRowElement[]} rows @param {number[]} cols @param {number} col @param {(n: number) => void} pick */
function exaBars(to, titles, rows, cols, col, pick) {
  if (cols.length > 1) {
    var row = el('div', 'exa-cols');
    row.setAttribute('role', 'group');
    row.setAttribute('aria-label', 'Which column');
    cols.forEach(function (c) {
      var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small exa-col', titles[c]));
      b.type = 'button';
      b.setAttribute('aria-pressed', String(c === col));
      b.addEventListener('click', function () { pick(c); var again = /** @type {HTMLElement | null} */ (to.querySelector('.exa-col[aria-pressed="true"]')); if (again) again.focus(); });
      row.appendChild(b);
    });
    to.appendChild(row);
  } else to.appendChild(el('h3', 'exa-one', titles[col]));
  // A total would make every other bar small.
  var shown = rows.filter(function (r) { return !handyTotalRow(r); }).map(function (r) { return { name: handyCell(r.cells[0]), said: handyCell(r.cells[col]), n: (handyNumber(handyCell(r.cells[col])) || { n: null }).n }; });
  var most = 0, least = 0;
  shown.forEach(function (s) { if (s.n != null) { most = Math.max(most, s.n); least = Math.min(least, s.n); } });
  var span = most - least || 1, list = el('ul', 'exa-bars');
  shown.slice(0, 200).forEach(function (s) {
    var li = el('li'), track = el('span', 'exa-track'), bar = el('span', 'exa-bar');
    bar.style.width = (s.n == null ? 0 : Math.abs(s.n) / span * 100) + '%';
    bar.style.marginLeft = (s.n == null ? 0 : (Math.min(s.n, 0) - least) / span * 100) + '%';
    track.setAttribute('aria-hidden', 'true');
    track.appendChild(bar);
    li.append(el('span', 'exa-name', s.name), track, el('span', 'exa-value', s.said || 'none'));
    list.appendChild(li);
  });
  to.appendChild(list);
}

/* --- dressed, and counted as seen --- */

var EXA_READ = /** @type {Record<string, string>} */ ({ math_look: '.exa-math', table_align: 'td.exa-r, td.exa-c', way_round: '[dir]', sum_check: '.exa-check[data-exa="sum_check"]',
  total_check: '.exa-check[data-exa="total_check"]', share_check: '.exa-check[data-exa="share_check"]', limit_check: '.exa-check[data-exa="limit_check"]', count_check: '.exa-check[data-exa="count_check"]' });
/** @type {IntersectionObserver | null} */
var EXA_EYE = null;
var EXA_TOLD = /** @type {Record<string, boolean>} */ ({});

function exaWatch() {
  var tr = $('transcript');
  if (!tr || !window.IntersectionObserver) return;
  if (!EXA_EYE) EXA_EYE = new IntersectionObserver(function (rows) {
    rows.forEach(function (r) {
      var n = /** @type {any} */ (r.target);
      window.clearTimeout(n.__exaRead);
      if (!r.isIntersecting) return;
      n.__exaRead = window.setTimeout(function () {
        var name = n.__exaName;
        if (EXA_TOLD[name] || !n.isConnected || document.visibilityState !== 'visible') return;
        EXA_TOLD[name] = true;
        exaUsed(name, /_check$/.test(name) ? 'seen' : 'read', '');
      }, 2000);
    });
  });
  var eye = EXA_EYE;
  Object.keys(EXA_READ).forEach(function (name) {
    if (!exaOn(name) || EXA_TOLD[name]) return;
    var n = 0;
    tr && tr.querySelectorAll('.turn .turn-body').forEach(function (b) {
      // One of each a message is enough to say it was seen.
      var x = /** @type {any} */ (b.querySelector(EXA_READ[name]));
      if (!x || x.__exaName || n++ > 40) return;
      x.__exaName = name;
      eye.observe(x);
    });
  });
}

/** @type {WeakSet<Element>} */
var EXA_DONE = new WeakSet();

function exaDress() {
  answersDone().forEach(function (turn) {
    /** @type {string | null} */
    var asked = null;
    var ask = function () { if (asked == null) asked = exaAsked(turn); return asked; };
    var bodies = answerBodies(turn);
    bodies.forEach(function (body) {
      var at = body.querySelector(':scope > .b-text') || body;
      if (EXA_DONE.has(at) || !at.textContent) return;
      EXA_DONE.add(at);
      if (exaOn('way_round')) exaRound(at);
      if (exaOn('blank_fill')) exaBlanks(body, at);
      if (exaOn('sum_check')) exaSums(at);
      if (exaOn('total_check') || exaOn('share_check')) exaTables(at, ask());
      if (exaOn('share_check')) exaSplits(at, ask());
      if (exaOn('count_check')) exaMany(at, ask());
      // The last words of an answer are the ones that were asked for.
      if (exaOn('limit_check') && body === bodies[bodies.length - 1]) exaLimit(at, ask());
      if (exaOn('link_short')) exaLinks(at);
      if (exaOn('place_map')) exaPlaces(at);
      if (exaOn('html_try')) exaTries(at);
    });
  });
  if (exaOn('way_round')) document.querySelectorAll('#transcript .turn.user > .turn-body').forEach(function (body) {
    var at = body.querySelector(':scope > .b-text') || body;
    if (EXA_DONE.has(at)) return;
    EXA_DONE.add(at);
    exaRound(at);
  });
  exaWatch();
}

if (EXACT.on.length && $('transcript')) {
  (function () {
    var timer = 0;
    new MutationObserver(function () {
      window.clearTimeout(timer);
      // After web_links and the table's own box, which these stand on.
      timer = window.setTimeout(exaDress, 1000);
    }).observe(/** @type {HTMLElement} */ ($('transcript')), { childList: true, subtree: true });
    document.addEventListener('click', function (e) {
      var at = e.target instanceof Element ? e.target : null;
      var blank = at && /** @type {HTMLElement | null} */ (at.closest('.exa-blank'));
      if (blank) { exaBlankEdit(blank); return; }
      if (at && at.closest('a.exa-short')) exaUsed('link_short', 'opened', '');
      if (at && at.closest('a.exa-place')) exaUsed('place_map', 'opened', '');
    });
    document.addEventListener('keydown', function (e) {
      var blank = e.target instanceof HTMLElement && e.target.matches('.exa-blank') ? e.target : null;
      if (blank && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); exaBlankEdit(blank); }
    });
    window.setTimeout(exaDress, 1300);
  }());
}

/* --- in the message box: day_typed, blank_jump, line_move, case_keys, paste_fence, way_round --- */

var EXA_WEEK = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'];
var EXA_WEEK_BG = ['неделя', 'понеделник', 'вторник', 'сряда', 'четвъртък', 'петък', 'събота'];
var EXA_WHEN = new RegExp('(?:^|[\\s(,])((?:(this|next|last|coming|този|тази|следващия|следващата|миналия|миналата)\\s+(' + EXA_WEEK.concat(EXA_WEEK_BG).join('|') + '))|(?:in|след)\\s+(\\d{1,3}|a|two|three|four|six)\\s+(days?|weeks?|months?|дни|седмици|седмица|месеца?)|(?:the\\s+)?end of (this|next|the) (month|week|year))\\s?$', 'iu');

/** The day a few typed words mean, or null. @param {string} before the words up to the caret @param {Date} today */
function exaWhen(before, today) {
  var m = EXA_WHEN.exec(before.slice(-60));
  if (!m) return null;
  var d = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  if (m[3]) {
    var day = EXA_WEEK.indexOf(m[3].toLowerCase());
    if (day < 0) day = EXA_WEEK_BG.indexOf(m[3].toLowerCase());
    // A week begins on Monday: this Friday is in this one, next Friday in the one after.
    var mine = (d.getDay() + 6) % 7, theirs = (day + 6) % 7, by = theirs - mine;
    if (/^(?:next|следващ)/i.test(m[2])) by += 7;
    else if (/^(?:last|минал)/i.test(m[2])) by = by < 0 ? by : by - 7;
    else if (by < 0) by += 7;
    d.setDate(d.getDate() + by);
  } else if (m[5]) {
    var n = Number(m[4]) || /** @type {Record<string, number>} */ ({ a: 1, two: 2, three: 3, four: 4, six: 6 })[m[4].toLowerCase()];
    if (/^(?:month|месец)/i.test(m[5])) {
      var was = d.getDate();
      d.setMonth(d.getMonth() + n);
      // 31 January and a month is the last of February, not a day in March.
      if (d.getDate() !== was) d.setDate(0);
    } else d.setDate(d.getDate() + n * (/^(?:week|седмиц)/i.test(m[5]) ? 7 : 1));
  } else {
    var on = /next/i.test(m[6]) ? 1 : 0;
    if (/month/i.test(m[7])) d = new Date(d.getFullYear(), d.getMonth() + 1 + on, 0);
    else if (/year/i.test(m[7])) d = new Date(d.getFullYear() + on, 11, 31);
    else d.setDate(d.getDate() + 6 - (d.getDay() + 6) % 7 + 7 * on);
  }
  return { words: m[1].trim(), day: d };
}

/** @param {Date} d */
function exaDaySaid(d) { return d.toLocaleDateString(/^bg/.test(document.documentElement.lang) ? 'bg' : 'en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).replace(',', ''); }

/** The blanks still in the box, outside any code. @param {string} v @returns {{from: number, to: number, name: string}[]} */
function exaBoxBlanks(v) {
  /** @type {{from: number, to: number, name: string}[]} */
  var out = [];
  var m, fences = v.indexOf('```') >= 0;
  EXA_BLANK.lastIndex = 0;
  while ((m = EXA_BLANK.exec(v))) {
    if (fences && (v.slice(0, m.index).match(/^```/gm) || []).length % 2) continue;
    out.push({ from: m.index, to: m.index + m[0].length, name: m[1] });
  }
  return out;
}

/** A line over the box with one press beside it, as a sum's is. @param {string} cls @param {string} press */
function exaRow(cls, press) {
  var form = $('composer'), inBox = $('composerBox');
  if (!form || !inBox) return null;
  var row = el('div', 'page-about kind-before warm-paste smo-sum ' + cls), says = el('p'), go = /** @type {HTMLButtonElement} */ (el('button', 'ctl small ' + cls + '-go', press));
  row.hidden = true;
  row.setAttribute('role', 'status');
  go.type = 'button';
  go.title = 'Or press Tab';
  row.append(says, go);
  form.insertBefore(row, inBox);
  return { row: row, says: says, go: go };
}

if (exaOn('day_typed') || exaOn('blank_jump')) {
  (function () {
    var box = handyBox(), form = $('composer');
    if (!box || !form) return;
    var t = box, day = exaOn('day_typed') ? exaRow('exa-day', 'Write it in') : null, blank = exaOn('blank_jump') ? exaRow('exa-next', 'Next blank') : null;
    var written = '', away = '';
    var look = function () {
      written = '';
      var got = day && t.selectionStart === t.selectionEnd ? exaWhen(t.value.slice(0, t.selectionStart), new Date()) : null;
      if (day) {
        day.row.hidden = !got;
        if (got) {
          written = exaDaySaid(got.day);
          day.says.textContent = '';
          day.says.append(el('b', null, written));
        }
      }
      if (blank) {
        var left = exaBoxBlanks(t.value), names = left.map(function (b) { return b.name; }).join('|');
        if (away && away !== names) away = '';
        blank.row.hidden = !left.length || !!got || !!away;
        if (left.length) blank.says.textContent = left.length === 1 ? 'One blank to fill: ' + left[0].name : left.length + ' blanks to fill';
      }
    };
    var write = function () {
      if (!day || day.row.hidden || !written) return false;
      var at = t.selectionStart, gap = /\s$/.test(t.value.slice(0, at)) ? '' : ' ';
      day.row.hidden = true;
      warmPut(t, at, at, gap + '(' + written + ')');
      exaUsed('day_typed', 'written', '');
      return true;
    };
    var jump = function (/** @type {boolean} */ back) {
      var left = exaBoxBlanks(t.value);
      if (!left.length) return false;
      var at = back ? t.selectionStart : t.selectionEnd;
      var to = back ? left.filter(function (b) { return b.to <= at; }).pop() || left[left.length - 1] : left.filter(function (b) { return b.from >= at; })[0] || left[0];
      t.focus();
      t.setSelectionRange(to.from, to.to);
      exaUsed('blank_jump', 'jumped', '');
      return true;
    };
    t.addEventListener('input', look);
    ['keyup', 'click', 'focus'].forEach(function (k) { t.addEventListener(k, look); });
    form.addEventListener('submit', function () { window.setTimeout(look, 0); });
    // Words put in by a press, such as an idea's, are looked at too.
    window.setTimeout(look, 1500);
    // Another chat opened empties the box with no key pressed.
    window.setInterval(function () { if (blank && !blank.row.hidden && !t.value) look(); }, 700);
    if (day) day.go.addEventListener('click', function () { write(); });
    if (blank) blank.go.addEventListener('click', function () { jump(false); });
    window.addEventListener('keydown', function (e) {
      if (e.target !== t || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
      var dayUp = !!day && !day.row.hidden, blankUp = !!blank && !blank.row.hidden;
      if (!dayUp && !blankUp) return;
      if (e.key === 'Escape') {
        e.preventDefault(); e.stopImmediatePropagation();
        if (dayUp && day) day.row.hidden = true;
        // Tab is the browser's own again.
        else if (blank) { blank.row.hidden = true; away = exaBoxBlanks(t.value).map(function (b) { return b.name; }).join('|'); }
        return;
      }
      if (e.key !== 'Tab') return;
      if (dayUp ? !e.shiftKey && write() : jump(e.shiftKey)) { e.preventDefault(); e.stopImmediatePropagation(); }
    }, true);
  }());
}

/** The lines the selection touches. @param {HTMLTextAreaElement} t */
function exaLines(t) {
  var v = t.value, from = v.lastIndexOf('\n', t.selectionStart - 1) + 1, end = v.indexOf('\n', Math.max(t.selectionStart, t.selectionEnd - 1));
  return { from: from, to: end < 0 ? v.length : end };
}

/** Numbers of a list counted again after a line moved: each run keeps the number it began with. @param {string[]} lines @param {number} first */
function exaRenumber(lines, first) {
  var no = first;
  return lines.map(function (l) { return l.replace(/^(\s*)\d{1,3}([.)]\s)/, function (_, pad, dot) { return pad + (no++) + dot; }); });
}

if (exaOn('line_move') || exaOn('case_keys')) window.addEventListener('keydown', function (e) {
  var t = handyBox();
  if (!t || e.target !== t || e.isComposing || e.defaultPrevented || e.ctrlKey || e.metaKey || !e.shiftKey) return;
  var v = t.value;
  if (exaOn('line_move') && e.altKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
    e.preventDefault();
    e.stopImmediatePropagation();
    var my = exaLines(t), up = e.key === 'ArrowUp';
    if (up ? !my.from : my.to >= v.length) return;
    var from = up ? v.lastIndexOf('\n', my.from - 2) + 1 : my.from, next = v.indexOf('\n', my.to + 1), to = up ? my.to : next < 0 ? v.length : next;
    var mine = v.slice(my.from, my.to), other = up ? v.slice(from, my.from - 1) : v.slice(my.to + 1, to);
    var lines = (up ? mine + '\n' + other : other + '\n' + mine).split('\n'), was = v.slice(from, to).split('\n');
    var flat = /^\d{1,3}[.)]\s/;
    if (was.every(function (l) { return flat.test(l); })) lines = exaRenumber(lines, parseInt(was[0], 10));
    var a = t.selectionStart - my.from, b = t.selectionEnd - my.from, made = lines.join('\n');
    warmPut(t, from, to, made);
    var start = up ? from : from + made.length - lines.slice(-mine.split('\n').length).join('\n').length;
    t.setSelectionRange(start + a, start + b);
    exaUsed('line_move', 'moved', '');
    return;
  }
  if (exaOn('case_keys') && !e.altKey && e.key === 'F3') {
    var x = t.selectionStart, y = t.selectionEnd;
    if (x === y) {
      // The word the caret is in.
      while (x > 0 && /[\p{L}\p{N}'’-]/u.test(v[x - 1])) x--;
      while (y < v.length && /[\p{L}\p{N}'’-]/u.test(v[y])) y++;
    }
    var words = v.slice(x, y), low = words.toLocaleLowerCase(), high = words.toLocaleUpperCase();
    if (low === high) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    var first = low.replace(/(^|[.!?]\s+|\n)(\P{L}*)(\p{L})/gu, function (_, a_, b_, c) { return a_ + b_ + c.toLocaleUpperCase(); });
    warmPut(t, x, y, words === high ? low : words === low ? first : high);
    t.setSelectionRange(x, y);
    exaUsed('case_keys', 'changed', '');
  }
}, true);

/** What a piece of code is written in, where that is plain. @param {string} s */
function exaLang(s) {
  if (/^\s*[{[]/.test(s)) { try { JSON.parse(s); return 'json'; } catch (err) { /* not that */ } }
  if (/^\s*(?:<!doctype html|<html|<div|<head|<body)/i.test(s)) return 'html';
  if (/^\s*(?:def|class) \w+.*:\s*$|^\s*(?:from \w[\w.]* )?import \w[\w., ]*$/m.test(s) && !/;\s*$/m.test(s)) return 'python';
  if (/^\s*(?:SELECT|INSERT INTO|UPDATE|CREATE TABLE)\b/i.test(s)) return 'sql';
  if (/^\s*(?:const|let|var|function|export|import .* from)\b/m.test(s)) return 'js';
  if (/^#!.*\b(?:ba|z)?sh\b/.test(s)) return 'bash';
  return /^\s*[.#]?[\w-]+\s*\{[^}]*:[^}]*;/.test(s) ? 'css' : '';
}

/** Whether a paste is code: most of its lines carry the signs of it. @param {string} s */
function exaIsCode(s) {
  var lines = s.split('\n').filter(function (l) { return l.trim(); });
  if (lines.length < 3) return false;
  var sign = /[{};]\s*$|^\s*[}\])]+[;,]?\s*$|[{[(]\s*$|=>|^\s*(?:def|class|function|const|let|var|import|from \S+ import|return|if \(|for \(|while \(|elif|else:|try:|except|public|private|static|#include|package|async|await|SELECT|FROM|WHERE|INSERT|echo|sudo|export)\b.*|^\s*<\/?[a-zA-Z][^>]*>|^\s*"[^"]+"\s*:|^\s*(?:\/\/|#!|\/\*|\*\/)|^\s*[\w.[\]]+\s*(?:=|\+=|:=)\s*\S|^\s*[\w-]+\s*:\s*[^;]+;\s*$|^\s*[\w.]+\(.*\)\s*$/;
  var strong = /[{};]\s*$|=>|^\s*(?:def|class|function|import|return|const|let|var|#include|SELECT)\b|<\/\w+>|^\s*"[^"]+"\s*:|\w\(.*\)/m;
  // A sentence with "from" or "return" in it is not code.
  var prose = lines.filter(function (l) { return /^\s*\p{Lu}?\p{Ll}+(?: [\p{L}'’,]+){5,}[.!?,]?\s*$/u.test(l); }).length;
  return strong.test(s) && prose <= lines.length * 0.2 && lines.filter(function (l) { return sign.test(l); }).length >= lines.length * 0.6;
}

if (exaOn('paste_fence')) window.addEventListener('paste', function (e) {
  var box = handyBox();
  if (!box || e.target !== box || !e.clipboardData || e.defaultPrevented) return;
  var dt = e.clipboardData, plain = (dt.getData('text/plain') || '').replace(/\r\n?/g, '\n'), from = box.selectionStart, v = box.value;
  // A long paste is offered as a file; one with its own marks, or put inside a block, stays as it is.
  if (!plain.trim() || plain.length >= LONG_PASTE || plain.indexOf('```') >= 0 || (dt.files && dt.files.length)) return;
  if ((v.slice(0, from).match(/^```/gm) || []).length % 2) return;
  var lang = '';
  try { lang = String(JSON.parse(dt.getData('vscode-editor-data') || '{}').mode || ''); } catch (err) { lang = ''; }
  if (lang === 'markdown' || lang === 'plaintext') return;
  if (!exaIsCode(plain) && !(lang && plain.trim().indexOf('\n') > 0)) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  var before = v.slice(0, from), after = v.slice(box.selectionEnd);
  var made = (before && !/\n$/.test(before) ? '\n' : '') + '```' + (lang || exaLang(plain)) + '\n' + plain.replace(/^\n+|\s+$/g, '') + '\n```' + (/^\n/.test(after) ? '' : '\n');
  // As it was copied first, then in its block: one Undo gives it back bare.
  warmPut(box, from, box.selectionEnd, plain);
  warmPut(box, from, from + plain.length, made);
  growInput();
  exaUsed('paste_fence', 'pasted', lang || '');
}, true);

if (exaOn('way_round') && handyBox()) {
  /** @type {HTMLTextAreaElement} */ (handyBox()).addEventListener('input', function (e) {
    var t = /** @type {HTMLTextAreaElement} */ (e.target);
    if (EXA_RTL.test(t.value)) t.setAttribute('dir', 'auto'); else if (t.getAttribute('dir') === 'auto') t.removeAttribute('dir');
  });
}

window.RouhExact = { on: exaOn, used: exaUsed, before: exaBefore, columns: exaColumns, filled: exaFilled };

/* ---------- Night 84: answers easier to trust, words quicker to write (`rouh/first_true.py`) ----------

   Told which are on in `#rouhFirstTrue`; each use is told to the server (`POST /api/first-true`).
   app/cardblocks.js asks `window.RouhTrue` as it draws an answer (note_box, fold_drawn), app/transcript.js for
   a recipe's amounts as they stand now (serves_scale), and app/chathome.js for a chat that shares its name. */

/** @type {{on: string[]}} */
var TRUE_ = (function () {
  try {
    var node = document.getElementById('rouhFirstTrue');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function truOn(name) { return TRUE_.on.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] */
function truUsed(name, event, detail) {
  if (!truOn(name)) return;
  gentleFetch('/api/first-true', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* note_box: a marked box, asked for by app/cardblocks.js. Its word says its kind; the colour only makes it quick to find. */

/** @param {string} kind @param {string} body already drawn */
function truNote(kind, body) {
  var k = kind.toLowerCase(), said = /** @type {Record<string, string>} */ ({ note: 'Note', tip: 'Tip', important: 'Important', warning: 'Warning', caution: 'Careful' })[k] || 'Note';
  return '<div class="tru-note tru-note-' + k + '"><p class="tru-note-head">' + said + '</p>' + body + '</div>';
}

/* key_caps */

var TRU_MOD = '(?:Ctrl|Control|Cmd|Command|Alt|Option|Opt|Shift|Win|Windows|Super|Meta|Fn|[⌘⌥⇧⌃])';
var TRU_KEY = '(?:' + TRU_MOD + '|Enter|Return|Esc|Escape|Tab|Space|Spacebar|Backspace|Delete|Del|Insert|Home|End|(?:Page|Pg)\\s?(?:Up|Down|Dn)|(?:Left|Right|Up|Down)(?: arrow)?|Print ?Screen|PrtSc|F(?:1[0-2]|[1-9])|[A-Z0-9]|[←→↑↓\\/.,;`=\\-\\[\\]\\\\])';
var TRU_CHORD = new RegExp('(?<![\\p{L}\\p{N}+])' + TRU_MOD + '(?:\\s?\\+\\s?' + TRU_KEY + '){1,3}(?![\\p{L}\\p{N}+])', 'gu');
var TRU_ONE = /^(?:Esc|Escape|Enter|Return|Tab|Backspace|Space ?bar|Page ?Up|Page ?Down|Caps ?Lock|[⌘⌥⇧⌃])$/;

/** @param {string} words */
function truKeys(words) {
  var out = el('span', 'tru-keys');
  words.split(/\s?\+\s?/).forEach(function (k, i) {
    if (i) out.appendChild(document.createTextNode('+'));
    out.appendChild(el('kbd', 'tru-key', k.trim()));
  });
  return out;
}

/** @param {Element} body */
function truKeyCaps(body) {
  // Written as code, alone: `Ctrl+C`, `Esc`.
  body.querySelectorAll('code').forEach(function (c) {
    if (c.closest('pre, a')) return;
    var said = (c.textContent || '').trim();
    TRU_CHORD.lastIndex = 0;
    var m = TRU_CHORD.exec(said);
    if (TRU_ONE.test(said) || (m && m[0] === said)) c.replaceWith(truKeys(said));
  });
  smoTexts(body, 'code, pre, a, button, kbd, samp, textarea, .exa-math, .tap-choices, .card-head, .tool', /<kbd>|\+/i).forEach(function (text) {
    var data = text.data, last = 0, m, frag = document.createDocumentFragment();
    var both = new RegExp('<kbd>([^<>]{1,24})</kbd>|' + TRU_CHORD.source, 'giu'), sure = new RegExp('^' + TRU_CHORD.source, 'u');
    while ((m = both.exec(data))) {
      // As it is written: ctrl+c in small letters is somebody's own words.
      if (!m[1] && !sure.test(m[0])) continue;
      frag.append(document.createTextNode(data.slice(last, m.index)), truKeys(m[1] || m[0]));
      last = m.index + m[0].length;
    }
    if (!last) return;
    frag.appendChild(document.createTextNode(data.slice(last)));
    text.replaceWith(frag);
  });
}

/* code_colour */

var TRU_WORDS = /** @type {Record<string, string>} */ ({
  js: 'await async break case catch class const continue default delete do else export extends finally for from function if import in instanceof interface let new null of return static super switch this throw true false try type typeof undefined var void while yield',
  py: 'and as assert async await break class continue def del elif else except finally for from global if import in is lambda None nonlocal not or pass raise return True False try while with yield self',
  sh: 'if then else elif fi for in do done while case esac function return export local sudo echo cd set exit',
  sql: 'select from where and or not in is null as join left right inner outer on group by order having limit offset insert into values update set delete create table index primary key foreign references drop alter add distinct count sum avg min max case when then else end union all like between desc asc',
  c: 'abstract auto bool boolean break byte case catch char class const constexpr continue default defer delete do double else enum extends extern false final finally float fn for func function go goto if implements impl import in include int interface let long match mod mut namespace new nil null nullptr override package private protected pub public return self short signed static string struct super switch template this throw throws trait true try type typedef typename union unsigned use using val var virtual void volatile where while',
  rb: 'alias and begin break case class def do else elsif end ensure false for if in module next nil not or redo require rescue retry return self super then true undef unless until when while yield',
  data: 'true false null', yaml: 'true false null yes no on off' });
var TRU_LANG = /** @type {Record<string, string>} */ ({ js: 'js', javascript: 'js', jsx: 'js', ts: 'js', typescript: 'js', tsx: 'js', mjs: 'js', py: 'py', python: 'py', python3: 'py', sh: 'sh', bash: 'sh', shell: 'sh', zsh: 'sh', console: 'sh', dockerfile: 'sh', docker: 'sh',
  sql: 'sql', postgres: 'sql', postgresql: 'sql', mysql: 'sql', sqlite: 'sql', java: 'c', kotlin: 'c', kt: 'c', swift: 'c', c: 'c', cpp: 'c', 'c++': 'c', cs: 'c', csharp: 'c', 'c#': 'c', go: 'c', rust: 'c', rs: 'c', php: 'c', dart: 'c', scala: 'c',
  rb: 'rb', ruby: 'rb', json: 'data', jsonc: 'data', json5: 'data', yaml: 'yaml', yml: 'yaml', toml: 'yaml', ini: 'yaml', env: 'yaml', html: 'html', xml: 'html', svg: 'html', vue: 'html', css: 'css', scss: 'css', less: 'css', diff: 'diff', patch: 'diff' });
/** How a note, words in quotes and the rest are written in each. */
var TRU_NOTE_IN = /** @type {Record<string, string>} */ ({ js: '\\/\\/[^\\n]*|\\/\\*[\\s\\S]*?(?:\\*\\/|$)', c: '\\/\\/[^\\n]*|\\/\\*[\\s\\S]*?(?:\\*\\/|$)', css: '\\/\\*[\\s\\S]*?(?:\\*\\/|$)',
  py: '#[^\\n]*', rb: '#[^\\n]*', sh: '(?<=^|\\s)#[^\\n]*', yaml: '(?<=^|\\s)[#;][^\\n]*', sql: '--[^\\n]*|\\/\\*[\\s\\S]*?(?:\\*\\/|$)', data: '\\/\\/[^\\n]*', html: '<!--[\\s\\S]*?(?:-->|$)' });

/** One piece of code as its parts: [what it is, its words]. @param {string} code @param {string} as @returns {[string, string][]} */
function truParts(code, as) {
  /** @type {[string, string][]} */
  var out = [];
  var words = new Set((TRU_WORDS[as] || '').split(' ')), low = as === 'sql';
  var quotes = as === 'py' ? '"""[\\s\\S]*?(?:"""|$)|\'\'\'[\\s\\S]*?(?:\'\'\'|$)|' : as === 'js' || as === 'sh' ? '`(?:[^`\\\\]|\\\\[\\s\\S])*`|' : '';
  var strings = quotes + '"(?:[^"\\\\\\n]|\\\\.)*"' + (as === 'html' || as === 'data' ? '' : '|\'(?:[^\'\\\\\\n]|\\\\.)*\'');
  var all = as === 'html' ? '(' + TRU_NOTE_IN.html + ')|(<\\/?[A-Za-z][\\w:.-]*|\\/?>)|((?<==)"[^"]*"|(?<==)\'[^\']*\')'
    : '(' + (TRU_NOTE_IN[as] || '(?!)') + ')|(' + strings + ')|((?<![\\w$.#-])-?(?:0x[\\da-fA-F]+|\\d[\\d_]*(?:\\.\\d+)?(?:e[+-]?\\d+)?)(?![\\w$]))|([A-Za-z_$@][\\w$-]*)';
  var re = new RegExp(all, 'gm'), last = 0, m;
  var put = function (/** @type {string} */ kind, /** @type {string} */ s) { if (s) out.push([kind, s]); };
  while ((m = re.exec(code))) {
    if (!m[0]) { re.lastIndex++; continue; }
    put('', code.slice(last, m.index));
    last = m.index + m[0].length;
    var after = code.slice(last, last + 24), kind = '';
    if (m[1]) kind = 'note';
    else if (as === 'html') kind = m[2] ? 'word' : 'text';
    // A name before a colon is what a value is called, not a value.
    else if (m[2]) kind = (as === 'data' || as === 'yaml') && /^\s*:/.test(after) ? 'name' : 'text';
    else if (m[3]) kind = 'number';
    else if ((as === 'yaml' && /^\s*[:=]/.test(after)) || (as === 'css' && /^\s*:[^:]/.test(after))) kind = 'name';
    else if (words.has(low ? m[4].toLowerCase() : m[4])) kind = 'word';
    else if (/^\s*\(/.test(after) && as !== 'yaml') kind = 'name';
    put(kind, m[0]);
  }
  put('', code.slice(last));
  return out;
}

/** @param {Element} body */
function truColours(body) {
  body.querySelectorAll('.code-box:not(.smo-words) > pre > code').forEach(function (at) {
    var code = at.textContent || '', box = /** @type {HTMLElement} */ (at.closest('.code-box')), said = box.dataset.lang || '';
    if (at.children.length || !code.trim() || code.length > 30000) return;
    var as = TRU_LANG[said] || '';
    if (!as && !said) as = /^(?:@@ .* @@|diff --git |--- \S+\n\+\+\+ \S+)/m.test(code) ? 'diff' : TRU_LANG[exaLang(code)] || '';
    if (!as) return;
    var frag = document.createDocumentFragment();
    if (as === 'diff') {
      code.split('\n').forEach(function (l, i, lines) {
        var kind = /^(?:\+\+\+|---) /.test(l) ? 'name' : /^@@/.test(l) ? 'note' : l[0] === '+' ? 'add' : l[0] === '-' ? 'del' : '';
        frag.append(kind ? el('span', 'tru-c-' + kind, l) : document.createTextNode(l), i < lines.length - 1 ? '\n' : '');
      });
    } else truParts(code, as).forEach(function (p) { frag.append(p[0] ? el('span', 'tru-c-' + p[0], p[1]) : document.createTextNode(p[1])); });
    if (!frag.querySelector('span')) return;
    at.textContent = '';
    at.appendChild(frag);
    box.classList.add('tru-coloured');
  });
}

/* --- what is worked out again --- */

/** A line under what it is about, as last night's checks say theirs. @param {Element} line @param {string} name @param {string} says @param {string} [ask] */
function truLine(line, name, says, ask) {
  // In a list its item holds the line; under a table's cell there is room only after the table.
  var cell = line.closest('table'), at = cell ? cell.closest('.kind-table') || cell : line;
  if (!cell && line.tagName === 'LI') at = line.lastElementChild && line.lastElementChild.matches('ul, ol, .exa-check') ? line.lastElementChild : line.appendChild(document.createElement('span'));
  while (at.nextElementSibling && at.nextElementSibling.matches('.exa-check')) at = at.nextElementSibling;
  var p = el('p', 'exa-check tru-check');
  p.dataset.tru = name;
  p.appendChild(el('span', null, says));
  if (ask) p.dataset.ask = ask;
  at.after(p);
}

/** One button for all of an answer's wrong numbers, after the last of them. @param {Element} body */
function truFix(body) {
  var lines = Array.prototype.slice.call(body.querySelectorAll('.tru-check[data-ask]')), last = lines[lines.length - 1];
  if (!last || last.querySelector('.exa-fix')) return;
  var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small exa-fix', lines.length > 1 ? 'Ask Rouh to fix these ' + lines.length : 'Ask Rouh to fix it'));
  b.type = 'button';
  b.title = 'Writes it in your message box, for you to send';
  b.addEventListener('click', function () {
    var box = handyBox();
    if (!box) return;
    var facts = lines.map(function (/** @type {HTMLElement} */ l) { return l.dataset.ask || ''; });
    var words = facts.length > 1 ? 'Put these right, and everything that follows from them:\n- ' + facts.join('\n- ') : 'Put this right, and everything that follows from it: ' + facts[0], had = box.value.replace(/\s+$/, '');
    if (had.indexOf(words) < 0) warmPut(box, had.length, box.value.length, (had ? '\n' : '') + words);
    box.focus();
    growInput();
    b.hidden = true;
    lines.forEach(function (/** @type {HTMLElement} */ l, /** @type {number} */ i) {
      var name = l.dataset.tru || '';
      if (lines.findIndex(function (/** @type {HTMLElement} */ x) { return x.dataset.tru === name; }) === i) truUsed(name, 'asked', '');
    });
  });
  last.appendChild(b);
}

/** The lines of an answer that say something, each once. @param {Element} body @param {(line: Element, words: string) => void} each */
function truSentences(body, each) {
  body.querySelectorAll('p, li, td').forEach(function (line) {
    if (line.querySelector('p, li') || line.closest('.exa-check, .tru-diff-is, .smo-quote, blockquote')) return;
    var words = exaWords(line);
    if (/\d/.test(words)) each(line, words);
  });
}

/* change_check */

var TRU_AMOUNT = '([€$£]?)\\s?(\\d[\\d.,]*\\d|\\d)\\s?(k|m|bn|b|million|billion|thousand)?(?![\\d:%])(?!\\s?(?:%|per ?cent|percent|am\\b|pm\\b))';
var TRU_CHANGE = new RegExp('(?:\\bfrom|(?<!\\p{L})от)\\s+(?:about |around |roughly |just )?' + TRU_AMOUNT + '((?:\\s\\p{L}+){0,2}?)\\s+(?:to|на|до)\\s+(?:about |around |roughly |just )?' + TRU_AMOUNT, 'giu');
var TRU_SCALE = /** @type {Record<string, number>} */ ({ k: 1e3, thousand: 1e3, m: 1e6, million: 1e6, b: 1e9, bn: 1e9, billion: 1e9 });

/** @param {Element} body */
function truChanges(body) {
  var said = 0;
  truSentences(body, function (line, whole) {
    whole.split(/(?<=[.!?;])\s+(?=\p{Lu})/u).forEach(function (words) {
      if (said >= 3 || /\b(?:per (?:year|month|annum|week|day)|a year|a month|each (?:year|month)|every (?:year|month)|annual(?:ly|i[sz]ed)?|yearly|monthly|cagr|compound|average|points?|pp)\b|на година|годишно|средно|пункт/i.test(words)) return;
      TRU_CHANGE.lastIndex = 0;
      var m = TRU_CHANGE.exec(words);
      if (!m || TRU_CHANGE.exec(words)) return;
      var pcts = words.match(/\d+(?:[.,]\d+)?\s?(?:%|per ?cent\b|percent\b)/gi);
      if (!pcts || pcts.length !== 1) return;
      var at = words.indexOf(pcts[0]), end = m.index + m[0].length, between = at > end ? words.slice(end, at) : words.slice(at + pcts[0].length, m.index);
      // It is said about these two numbers only where nothing else stands between them.
      if (at < end && at > m.index) return;
      if (at > end ? !/^(?:\s\p{L}+){0,2}[\s,(:=–—-]*(?:(?:which|that|this|it|is|was|’s|'s|a|an|by|up|down|or|of|about|around|roughly|approximately|nearly|almost|over|more|than|just|change|rise|fall|increase|decrease|growth|jump|drop|gain|cut|това|е|с|около|ръст|спад|увеличение|намаление|от)[\s:]*|[~≈+−–-])*$/iu.test(between)
        : !/^[\s,(:–—-]*(?:(?:increase|decrease|rise|fall|growth|jump|drop|gain|cut|reduction|discount|higher|lower|more|less|up|down|ръст|спад|увеличение|намаление|повече|по-малко|in|the|price|cost|sales|revenue|its?)[\s,(]*)*$/iu.test(between)) return;
      if (/^\s?(?:of\b|от\b)/i.test(words.slice(at + pcts[0].length)) && at > end) return;
      var a = smoSum(m[2] + '+0'), b = smoSum(m[6] + '+0'), is = Number(pcts[0].replace(/[^\d.,]/g, '').replace(',', '.'));
      if (a == null || b == null || !a) return;
      // 3 to 4 million: the first is in millions too. 1.000 is a thousand in much of Europe, and is left alone.
      var ka = (m[3] || '').toLowerCase(), kb = (m[7] || '').toLowerCase();
      if (/^\d{1,3}\.\d{3}$/.test(m[2]) || /^\d{1,3}\.\d{3}$/.test(m[6])) return;
      a *= TRU_SCALE[ka || kb] || 1; b *= TRU_SCALE[kb] || 1;
      if (ka && !kb) return;
      if (m[1] && m[5] && m[1] !== m[5]) return;
      // From 2020 to 2024 are years, not amounts.
      if (!m[1] && !m[5] && !ka && !kb && a >= 1900 && a <= 2100 && b >= 1900 && b <= 2100) return;
      var right = (b - a) / a * 100, off = Math.abs(Math.abs(right) - is), loose = /about|around|roughly|approx|nearly|almost|over|more than|~|≈|около|почти|над/i.test(words);
      if (off <= Math.max(loose ? 2 : 0.6, Math.abs(right) * (loose ? 0.12 : 0.02))) return;
      var good = Math.round(Math.abs(right) * 10) / 10;
      if (!good && !is) return;
      said += 1;
      var from = m[0].replace(/^\S+\s+/, ''), way = right > 0 ? 'a rise of ' : right < 0 ? 'a fall of ' : '';
      var two = 'From ' + from, got = way ? way + exaSay(good) + '%' : 'no change';
      truLine(line, 'change_check', two + ' is ' + got + ', not ' + exaSay(is) + '%.', two + ' is ' + got + ', not ' + exaSay(is) + '%.');
    });
  });
}

/* span_check */

var TRU_DAYS = new RegExp('(?:' + SMO_DAY + '|(?<![\\d:.,/-])(\\d{1,2})(?:st|nd|rd|th)?)\\s?(?:to|until|till|through|and|[-–—])\\s?' + SMO_DAY + '([^.!?\\d]{0,28}?)(\\d{1,3})[\\s-](days?|nights?)\\b', 'gi');
var TRU_HOURS = new RegExp('(?<![\\d:.,])(' + SMO_CLOCK + '\\s?(?:to|until|till|and|[-–—])\\s?' + SMO_CLOCK + ')([^.!?\\d]{0,20}?)(\\d{1,2}(?:[.,]\\d+)?)\\s?(hours?|hrs?|h|minutes?|mins?|min)\\b(?:\\s?(?:and\\s)?(\\d{1,2})\\s?(?:minutes?|mins?|min|m)\\b)?', 'gi');

/** The words that may stand between a span and its length. */
var TRU_IS_IT = /^[\s,(:=–—-]*(?:(?:is|are|was|that|this|which|a|for|or|total|of|it|’s|'s|makes|lasts|about|exactly|only|just|all|the|full|stay|trip)[\s:,-]*)*$/i;
/** And those after it that make it another one: 10 to 12 March, 5 days before Easter. */
var TRU_NOT_IT = /^\s*(?:before|after|later|earlier|ahead|ago|from|notice|in advance|away|apart|of|a week|per|each|every|early|late)\b/i;

/** @param {number} mins */
function truSpan(mins) {
  var h = Math.floor(mins / 60), m = mins % 60;
  return (h ? h + (h === 1 ? ' hour' : ' hours') : '') + (h && m ? ' ' : '') + (m || !h ? m + (m === 1 ? ' minute' : ' minutes') : '');
}

/** @param {Element} body */
function truSpans(body) {
  var said = 0;
  truSentences(body, function (line, words) {
    var m;
    if (/\b(?:business|working|week)[ -]?days?\b|работни/i.test(words)) return;
    TRU_DAYS.lastIndex = 0;
    while (said < 3 && (m = TRU_DAYS.exec(words))) {
      // What stands between must say it is this span's own length: "is 12 days", "(12 days)".
      if (!TRU_IS_IT.test(m[12]) || TRU_NOT_IT.test(words.slice(m.index + m[0].length))) continue;
      var got = truDays(m[0]);
      if (!got) continue;
      var n = Number(m[13]), nights = /^night/i.test(m[14]);
      if (n === got.days || (!nights && n === got.days + 1)) continue;
      said += 1;
      var is = nights ? got.days + (got.days === 1 ? ' night' : ' nights') : got.days + (got.days === 1 ? ' day' : ' days') + ', or ' + (got.days + 1) + ' counting both';
      truLine(line, 'span_check', got.said + ' is ' + is + ', not ' + n + '.', got.said + ' is ' + is + ', not ' + n + '.');
    }
    if (/\b(?:flight|flies|depart|arriv|layover|break|lunch|local time|time zone|minus|less|with)\w*|полет|почивка|UTC|GMT/i.test(words)) return;
    TRU_HOURS.lastIndex = 0;
    while (said < 3 && (m = TRU_HOURS.exec(words))) {
      if ((!m[3] && !m[4] && !m[6] && !m[7]) || !TRU_IS_IT.test(m[8]) || TRU_NOT_IT.test(words.slice(m.index + m[0].length))) continue;
      var a = smoMinutes(m[2], m[3], m[4]), b = smoMinutes(m[5], m[6], m[7]);
      if (a < 0 || b < 0) continue;
      var says = /^h/i.test(m[10]) ? Number(m[9].replace(',', '.')) * 60 + Number(m[11] || 0) : Number(m[9]);
      var is_ = ((b - a) % 1440 + 1440) % 1440;
      // With no am or pm said, or only once, half a day either way may be what was meant.
      var other = !m[4] || !m[7] ? [is_, (is_ + 720) % 1440] : [is_];
      var slack = /about|around|roughly|~/i.test(m[8]) || /[.,]/.test(m[9]) ? 16 : 1;
      if (!is_ || other.some(function (x) { return Math.abs(x - says) <= slack; })) continue;
      said += 1;
      var two = m[1].trim(), long = truSpan(!m[4] && m[7] && is_ > 720 ? is_ - 720 : is_);
      truLine(line, 'span_check', two + ' is ' + long + ', not ' + truSpan(says) + '.', two + ' is ' + long + ', not ' + truSpan(says) + '.');
    }
  });
}

/** The two days of a span as they are written, and how many days lie from one to the other. @param {string} s */
function truDays(s) {
  var full = new RegExp(SMO_DAY, 'gi'), got = s.match(full) || [], one = new RegExp('^' + SMO_DAY + '$', 'i');
  /** @param {string} x */
  var read = function (x) { var m = one.exec(x.trim()); return m ? { d: m[1] || m[4], mo: m[2] || m[3], y: m[5] } : null; };
  var last = got.length ? read(got[got.length - 1]) : null, first = got.length === 2 ? read(got[0]) : null;
  if (!last || got.length > 2) return null;
  if (!first) {
    // 3 to 17 March: the month is said once.
    var short = /(?:^|\D)(\d{1,2})(?:st|nd|rd|th)?\s?(?:to|until|till|through|and|[-–—])\s?/i.exec(s);
    if (!short) return null;
    first = { d: short[1], mo: last.mo, y: last.y };
  }
  var b = smoDay(last.d, last.mo, last.y), a = smoDay(first.d, first.mo, first.y || last.y);
  if (!a || !b) return null;
  var from = Date.UTC(a.y, a.m, a.d), to = Date.UTC(b.y, b.m, b.d);
  // 28 December to 3 January goes over the new year.
  if (from > to && !first.y) from = Date.UTC(b.y - 1, a.m, a.d);
  if (from > to && !last.y) to = Date.UTC(b.y + 1, b.m, b.d);
  var days = Math.round((to - from) / 86400000), over = from > Date.UTC(b.y, b.m, b.d) || to !== Date.UTC(b.y, b.m, b.d) || from !== Date.UTC(a.y, a.m, a.d);
  // Over the new year only where it is plainly that, not two days said the wrong way round.
  if (over && days > 120) return null;
  if (days <= 0 || days > 400) return null;
  var ends = s.lastIndexOf(got[got.length - 1]) + got[got.length - 1].length;
  return { days: days, said: s.slice(0, ends).trim() };
}

/* twice_check */

/** @param {Element} body @param {string} asked */
function truTwice(body, asked) {
  // Only where a list of different things was asked for: the steps of a plan may well repeat.
  if (!/\b(?:list|ideas?|names?|suggest\w*|recommend\w*|options?|examples?|places?|books?|films?|movies?|songs?|restaurants?|tools?|best|top)\b|идеи|имена|предложи|препоръчай|примери|книги|филми|места/i.test(asked)
    || /\b(?:steps?|how (?:do|to|can)|recipe|routine|schedule|itinerary|workout|agenda)\bстъпки|рецепта/i.test(asked)) return;
  body.querySelectorAll('ul, ol').forEach(function (list) {
    if (list.closest('li, .exa-notes, .smo-quote') || list.children.length < 3 || list.classList.contains('sources-list')) return;
    var seen = /** @type {Record<string, number>} */ ({}), kids = Array.prototype.slice.call(list.children), found = false;
    kids.forEach(function (/** @type {Element} */ li, /** @type {number} */ i) {
      if (found) return;
      var lead = li.querySelector(':scope > strong:first-child, :scope > p:first-child > strong:first-child'), words = exaWords(li);
      // Its bold name, where it begins with one; else its words up to where it goes on to explain itself.
      var name = (lead && words.indexOf(exaWords(lead)) === 0 ? exaWords(lead) : words.split(/\s[–—-]\s|:\s|\s\(/)[0]).replace(/[:.,;–—-]+$/, '').trim();
      var key = name.toLowerCase().replace(/^(?:the|a|an)\s+/, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
      if (key.length < 3 || name.length > 90) return;
      if (seen[key]) {
        found = true;
        var where = seen[key] + ' and ' + (i + 1), long = kids.length > 6 ? ', at ' + where : '';
        truLine(list, 'twice_check', '“' + name + '” is in this list twice' + long + '.', '“' + name + '” is in the list twice, at ' + where + '; put something else in place of the second.');
      } else seen[key] = i + 1;
    });
  });
}

/* link_truth */

var TRU_SITE = /^(?:https?:\/\/)?((?:[\w-]+\.)+(?:com|org|net|io|ai|co|uk|de|fr|bg|eu|gov|edu|app|dev|me|info|biz|es|it|nl|ch|at|pl|ro|gr|us|ca|au|jp|in|be|se|no|dk|fi|pt|ie|cz|tr|tv|shop|store|online|site))(?::\d+)?(?:[/?#]\S*)?$/i;

var TRU_SHORT = /** @type {Record<string, string>} */ ({ 'youtu.be': 'youtube', 'goo.gl': 'google', 'x.com': 'twitter', 't.co': 'twitter', 'fb.com': 'facebook', 'fb.me': 'facebook', 'amzn.to': 'amazon', 'amzn.eu': 'amazon', 'lnkd.in': 'linkedin', 'wa.me': 'whatsapp', 'g.page': 'google', 'redd.it': 'reddit' });
/** Whose site it is: the name before its ending. @param {string} host */
function truOwner(host) {
  var parts = host.split('.'), end = parts.length > 2 && /^(?:co|com|org|net|gov|ac|edu)$/.test(parts[parts.length - 2]) ? 3 : 2;
  return TRU_SHORT[parts.slice(-2).join('.')] || parts[parts.length - end] || host;
}

/** @param {Element} body */
function truLinks(body) {
  body.querySelectorAll('a[href^="http"]').forEach(function (x) {
    var a = /** @type {HTMLAnchorElement} */ (x), m = TRU_SITE.exec((a.textContent || '').trim());
    if (!m || /^(?:asp|vb|ado)\.net$/i.test(m[1]) || a.nextElementSibling && a.nextElementSibling.classList.contains('tru-where')) return;
    var says = m[1].toLowerCase().replace(/^www\./, ''), goes = a.hostname.toLowerCase().replace(/^www\./, '');
    // The same company under another ending, or its own short address, is no surprise.
    if (!goes || goes === says || goes.endsWith('.' + says) || says.endsWith('.' + goes) || truOwner(goes) === truOwner(says)) return;
    a.title = 'Opens ' + goes;
    a.after(el('span', 'smo-yours tru-where', ' (opens ' + goes + ')'));
  });
}

/* iban_check */

/** How long the number is in each country, by its first two letters (ISO 13616). */
var TRU_LONG = /** @type {Record<string, number>} */ ({ AD: 24, AE: 23, AL: 28, AT: 20, AZ: 28, BA: 20, BE: 16, BG: 22, BH: 22, BR: 29, CH: 21, CR: 22, CY: 28, CZ: 24, DE: 22, DK: 18, DO: 28, EE: 20, ES: 24, FI: 18, FO: 18, FR: 27, GB: 22, GE: 22, GI: 23, GL: 18, GR: 27, GT: 28,
  HR: 21, HU: 28, IE: 22, IL: 23, IS: 26, IT: 27, JO: 30, KW: 30, KZ: 20, LB: 28, LI: 21, LT: 20, LU: 20, LV: 21, MC: 27, MD: 24, ME: 22, MK: 19, MT: 31, NL: 18, NO: 15, PK: 24, PL: 28, PT: 25, QA: 29, RO: 24, RS: 22, SA: 24, SE: 24, SI: 19, SK: 24, SM: 27, TN: 24, TR: 26, UA: 29, XK: 20 });
var TRU_IBAN = /(?<![A-Za-z0-9])([A-Z]{2}\d{2}(?: ?[A-Z0-9]){8,34})(?![a-z0-9])/g;

/** What is wrong with a bank account number, or ''. @param {string} words the number, and whatever capitals follow it @param {boolean} ended whether it is written to its end */
function truIban(words, ended) {
  var long = TRU_LONG[words.slice(0, 2)], groups = words.split(' '), s = '';
  // An example's own made-up number is not a mistake.
  if (!long || /X{4}|0{8}/.test(words.replace(/ /g, ''))) return '';
  for (var i = 0; i < groups.length && s.length < long; i++) s += groups[i];
  if (s.length < long) return ended && s.length > long - 6 ? 'It has ' + s.length + ' letters and digits, and one that starts with ' + s.slice(0, 2) + ' has ' + long + '.' : '';
  if (s.length > long) return ended ? 'It has ' + s.length + ' letters and digits, and one that starts with ' + s.slice(0, 2) + ' has ' + long + '.' : '';
  var turned = (s.slice(4) + s.slice(0, 4)).replace(/[A-Z]/g, function (c) { return String(c.charCodeAt(0) - 55); }), left = 0;
  for (var j = 0; j < turned.length; j++) left = (left * 10 + Number(turned[j])) % 97;
  return left === 1 ? '' : 'A letter or a digit is wrong.';
}

/** The first mistyped number in some words. @param {string} words @param {boolean} writing whether the last one may still be being typed */
function truIbanIn(words, writing) {
  var m;
  TRU_IBAN.lastIndex = 0;
  while ((m = TRU_IBAN.exec(words))) {
    var why = truIban(m[1], !writing || m.index + m[0].length < words.replace(/\s+$/, '').length);
    if (why) return { number: m[1].length > 13 ? m[1].slice(0, 4) + ' … ' + m[1].replace(/ /g, '').slice(-4) : m[1], why: why };
  }
  return null;
}

/** @param {Element} body */
function truBanks(body) {
  var said = 0;
  body.querySelectorAll('p, li, td, pre').forEach(function (line) {
    if (said >= 3 || line.querySelector('p, li')) return;
    var got = truIbanIn(line.tagName === 'PRE' ? line.textContent || '' : exaWords(line), false);
    if (!got) return;
    said += 1;
    truLine(line.closest('.code-box') || line, 'iban_check', 'The bank account number ' + got.number + ' is mistyped: ' + got.why.charAt(0).toLowerCase() + got.why.slice(1) + ' Check it before you pay.', 'The bank account number ' + got.number + ' is mistyped; write it exactly as it was given to you, and say so if nobody gave it to you.');
  });
}

/* --- flow_draw: a flowchart in Mermaid's signs, drawn --- */

/** Its boxes and arrows, or null where a line of it is not understood. @param {string} code
 * @returns {{across: boolean, back: boolean, nodes: Record<string, {id: string, words: string, shape: string}>, edges: {from: string, to: string, words: string, dash: boolean, head: boolean}[]} | null} */
function truFlow(code) {
  var lines = code.replace(/%%[^\n]*/g, '').split(/\n|;/).map(function (l) { return l.trim(); }).filter(Boolean);
  var top = /^(?:graph|flowchart)(?:\s+(TB|TD|BT|LR|RL))?$/i.exec(lines[0] || '');
  if (!top) return null;
  var way = (top[1] || 'TB').toUpperCase();
  /** @type {Record<string, {id: string, words: string, shape: string}>} */
  var nodes = {};
  /** @type {{from: string, to: string, words: string, dash: boolean, head: boolean}[]} */
  var edges = [];
  var SHAPE = [[/^\(\[([\s\S]*?)\]\)/, 'round'], [/^\(\(([\s\S]*?)\)\)/, 'round'], [/^\[\[([\s\S]*?)\]\]/, 'box'], [/^\[\(([\s\S]*?)\)\]/, 'round'], [/^\{\{([\s\S]*?)\}\}/, 'round'],
    [/^\[\/([\s\S]*?)[/\\]\]/, 'box'], [/^\[\\([\s\S]*?)[/\\]\]/, 'box'], [/^\["([\s\S]*?)"\]/, 'box'], [/^\[([^\]]*)\]/, 'box'], [/^\("([\s\S]*?)"\)/, 'round'], [/^\(([^)]*)\)/, 'round'], [/^\{"([\s\S]*?)"\}/, 'ask'], [/^\{([^}]*)\}/, 'ask'], [/^>([^\]]*)\]/, 'box']];
  /** @param {string} w */
  var clean = function (w) { return w.trim().replace(/^"|"$/g, '').replace(/<br\s*\/?>/gi, '\n').replace(/<[^>]+>/g, '').replace(/&quot;|#quot;/g, '"').replace(/&amp;/g, '&').replace(/\*\*/g, '').replace(/\\n/g, '\n').trim(); };
  var ok = true;
  lines.slice(1).forEach(function (l) {
    if (!ok || /^(?:end|style|classDef|class|linkStyle|click|direction|subgraph|accTitle|accDescr)\b/i.test(l)) return;
    var rest = l;
    /** @returns {string[] | null} */
    var some = function () {
      /** @type {string[]} */
      var ids = [];
      for (;;) {
        rest = rest.trim();
        var m = /^[\p{L}\p{N}_](?:[\p{L}\p{N}_.]|-(?![-.>]))*/u.exec(rest);
        if (!m) return null;
        var id = m[0], got = null;
        rest = rest.slice(id.length);
        for (var i = 0; i < SHAPE.length && !got; i++) {
          got = /** @type {RegExp} */ (SHAPE[i][0]).exec(rest);
          if (got) { nodes[id] = { id: id, words: clean(got[1]) || id, shape: String(SHAPE[i][1]) }; rest = rest.slice(got[0].length); }
        }
        if (!nodes[id]) nodes[id] = { id: id, words: id, shape: 'box' };
        rest = rest.replace(/^:::\w+/, '').trim();
        ids.push(id);
        if (rest[0] !== '&') return ids;
        rest = rest.slice(1);
      }
    };
    var from = some();
    if (!from) { ok = false; return; }
    while (rest) {
      var a = /^(<)?(--+|==+|-\.+-?)(>|x|o)?(?:\s*\|([^|]*)\|)?/.exec(rest), words = '';
      var said = /^(--|==|-\.)\s+("[^"]*"|[^\s>|-][^|>]*?)\s*(--+|==+|\.+-)(>|x|o)?/.exec(rest);
      if (said) { words = clean(said[2]); rest = rest.slice(said[0].length); }
      else if (a) { words = clean(a[4] || ''); rest = rest.slice(a[0].length); }
      else { ok = false; return; }
      var to = some();
      if (!to) { ok = false; return; }
      var dash = said ? said[1] === '-.' : /\./.test(/** @type {RegExpExecArray} */ (a)[2]), head = !!(said ? said[4] : /** @type {RegExpExecArray} */ (a)[3]);
      from.forEach(function (f) { /** @type {string[]} */ (to).forEach(function (t) { edges.push({ from: f, to: t, words: words, dash: dash, head: head }); }); });
      from = to;
    }
  });
  var count = Object.keys(nodes).length;
  return ok && edges.length && count > 1 && count <= 80 && edges.length <= 160 ? { across: way === 'LR' || way === 'RL', back: way === 'BT' || way === 'RL', nodes: nodes, edges: edges } : null;
}

/** Words broken into lines that fit a box. @param {string} words @param {number} most */
function truWrap(words, most) {
  /** @type {string[]} */
  var out = [];
  words.split('\n').forEach(function (part) {
    var line = '';
    part.split(/\s+/).forEach(function (w) {
      while (w.length > most) { if (line) { out.push(line); line = ''; } out.push(w.slice(0, most - 1) + '-'); w = w.slice(most - 1); }
      if (line && (line + ' ' + w).length > most) { out.push(line); line = w; } else line = line ? line + ' ' + w : w;
    });
    if (line) out.push(line);
  });
  return out.length ? out : [''];
}

/** The flowchart as a picture. @param {NonNullable<ReturnType<typeof truFlow>>} flow @returns {SVGSVGElement} */
function truFlowSvg(flow) {
  var ids = Object.keys(flow.nodes), LINE = 19, NS = 'http://www.w3.org/2000/svg';
  /** @type {Record<string, any>} */
  var at = {};
  ids.forEach(function (id) {
    var n = flow.nodes[id], lines = truWrap(n.words, n.shape === 'ask' ? 18 : 24), long = Math.max.apply(null, lines.map(function (l) { return l.length; }));
    var w = Math.max(64, long * 7.7 + 28), h = lines.length * LINE + 20;
    if (n.shape === 'ask') { w = w * 1.3 + 26; h = h * 1.35 + 18; }
    at[id] = { id: id, lines: lines, shape: n.shape, w: w, h: h, row: 0, out: [], into: [] };
  });
  // An arrow back to where the chart has been is drawn, but does not decide who stands above whom.
  /** @type {Record<string, number>} */
  var seen = {};
  /** @type {Set<any>} */
  var back = new Set();
  /** @param {string} id */
  var walk = function (id) {
    seen[id] = 1;
    flow.edges.forEach(function (e) { if (e.from !== id) return; if (seen[e.to] === 1) back.add(e); else if (!seen[e.to]) walk(e.to); });
    seen[id] = 2;
  };
  ids.filter(function (id) { return !flow.edges.some(function (e) { return e.to === id && e.from !== id; }); }).concat(ids).forEach(function (id) { if (!seen[id]) walk(id); });
  for (var pass = 0, moved = true; moved && pass < ids.length + 1; pass++) {
    moved = false;
    flow.edges.forEach(function (e) { if (!back.has(e) && at[e.to].row < at[e.from].row + 1) { at[e.to].row = at[e.from].row + 1; moved = true; } });
  }
  /** @type {any[][]} */
  var rows = [];
  ids.forEach(function (id) { (rows[at[id].row] = rows[at[id].row] || []).push(at[id]); });
  /** Each arrow as the places it goes through, one a row. @type {{e: any, way: any[]}[]} */
  var ways = flow.edges.map(function (e) {
    var a = at[e.from], b = at[e.to], way = [a];
    if (!back.has(e)) for (var r = a.row + 1; r < b.row; r++) { var d = { gap: true, w: 14, h: 0, row: r, out: [], into: [] }; rows[r].push(d); way.push(d); }
    way.push(b);
    if (!back.has(e)) for (var i = 1; i < way.length; i++) { way[i - 1].out.push(way[i]); way[i].into.push(way[i - 1]); }
    return { e: e, way: way };
  });
  rows = rows.filter(Boolean);
  // Each row in the order of what it hangs from, a few times over, so fewer arrows cross.
  for (var turn = 0; turn < 6; turn++) {
    var down = turn % 2 === 0, order = down ? rows.slice(1) : rows.slice(0, -1).reverse();
    rows.forEach(function (r) { r.forEach(function (n, i) { n.i = i; }); });
    order.forEach(function (r) {
      r.forEach(function (n) { var by = down ? n.into : n.out; n.mid = by.length ? by.reduce(function (/** @type {number} */ s, /** @type {any} */ x) { return s + x.i; }, 0) / by.length : n.i; });
      r.sort(function (a, b) { return a.mid - b.mid || a.i - b.i; });
      r.forEach(function (n, i) { n.i = i; });
    });
  }
  // Across: how far along its row (x where the chart goes down, y where it goes to the side). Deep: from row to row.
  var across = flow.across, GAP = 28;
  /** @param {any} n */
  var broad = function (n) { return across ? n.h : n.w; };
  /** @param {any} n */
  var deep = function (n) { return across ? n.w : n.h; };
  rows.forEach(function (r) { var x = 0; r.forEach(function (n) { n.x = x + broad(n) / 2; x += broad(n) + GAP; }); });
  for (var t = 0; t < 14; t++) (t % 2 ? rows.slice().reverse() : rows).forEach(function (r) {
    r.forEach(function (n) { var by = n.into.concat(n.out); if (by.length) n.want = by.reduce(function (/** @type {number} */ s, /** @type {any} */ x) { return s + x.x; }, 0) / by.length; else n.want = n.x; });
    r.forEach(function (n, i) { n.x = i ? Math.max(n.want, r[i - 1].x + (broad(r[i - 1]) + broad(n)) / 2 + GAP) : n.want; });
    for (var i = r.length - 2; i >= 0; i--) r[i].x = Math.min(r[i].x, r[i + 1].x - (broad(r[i + 1]) + broad(r[i])) / 2 - GAP);
  });
  var least = Math.min.apply(null, rows.map(function (r) { return Math.min.apply(null, r.map(function (n) { return n.x - broad(n) / 2; })); })), size = 0, y = 12;
  rows.forEach(function (r, i) {
    var high = Math.max.apply(null, r.map(deep));
    // Room for the words on the arrows that leave this row.
    var said = ways.reduce(function (s, w) { return w.e.words && w.way[0].row === (r[0] && r[0].row) ? Math.max(s, across ? Math.min(w.e.words.length, 24) * 7 + 14 : 18) : s; }, 0);
    r.forEach(function (n) { n.x = n.x - least + 12; n.y = y + high / 2; size = Math.max(size, n.x + broad(n) / 2); });
    y += high + (i < rows.length - 1 ? 40 + said : 12);
  });
  var loops = ways.filter(function (w) { return back.has(w.e); }).length, wide = size + 12 + (loops ? 30 + loops * 14 : 0), tall = y;
  /** Where a point stands in the picture. @param {number} x @param {number} d @returns {[number, number]} */
  var pt = function (x, d) { var dd = flow.back ? tall - d : d; return across ? [dd, x] : [x, dd]; };
  /** @param {string} tag @param {Record<string, any>} attrs */
  var svg = function (tag, attrs) { var n = document.createElementNS(NS, tag); Object.keys(attrs).forEach(function (k) { n.setAttribute(k, String(attrs[k])); }); return n; };
  var W = Math.ceil(across ? tall : wide), H = Math.ceil(across ? wide : tall);
  var out = /** @type {SVGSVGElement} */ (svg('svg', { viewBox: '0 0 ' + W + ' ' + H, width: W, height: H, 'class': 'tru-flow', role: 'img' }));
  out.setAttribute('aria-label', 'A flowchart: ' + flow.edges.slice(0, 30).map(function (e) { return flow.nodes[e.from].words + ' to ' + flow.nodes[e.to].words + (e.words ? ' (' + e.words + ')' : ''); }).join('; '));
  /** @type {Element[]} */
  var said = [];
  var loop = 0;
  /** @param {[number, number][]} p @param {any} e @param {[number, number]} label */
  var draw = function (p, e, label) {
    var d = 'M' + p[0].join(' ');
    for (var i = 1; i < p.length; i += 3) d += 'C' + p[i].join(' ') + ' ' + p[i + 1].join(' ') + ' ' + p[i + 2].join(' ');
    out.appendChild(svg('path', { d: d, 'class': 'tru-flow-line' + (e.dash ? ' dash' : '') }));
    var end = p[p.length - 1], near = p[p.length - 2], turn_ = Math.atan2(end[1] - near[1], end[0] - near[0]);
    if (e.head) out.appendChild(svg('path', { d: 'M0 0L-9 -5L-9 5Z', 'class': 'tru-flow-head', transform: 'translate(' + end.join(' ') + ') rotate(' + (turn_ * 180 / Math.PI) + ')' }));
    if (!e.words) return;
    var w = truWrap(e.words, 24), wide_ = Math.max.apply(null, w.map(function (l) { return l.length; })) * 6.6 + 10, g = svg('g', { transform: 'translate(' + label.join(' ') + ')' });
    g.appendChild(svg('rect', { x: -wide_ / 2, y: -w.length * 8 - 1, width: wide_, height: w.length * 16 + 2, rx: 4, 'class': 'tru-flow-under' }));
    w.forEach(function (l, i) { var x = svg('text', { y: (i - (w.length - 1) / 2) * 16 + 4, 'class': 'tru-flow-said' }); x.textContent = l; g.appendChild(x); });
    said.push(g);
  };
  /** How deep a box reaches at a place along its side: a question's sides slope. @param {any} n @param {number} x */
  var edge = function (n, x) { return deep(n) / 2 * (n.shape === 'ask' ? 1 - Math.min(1, Math.abs(x - n.x) / (broad(n) / 2)) : 1); };
  /** Boxes from one side to the other, so the arrows between them do not cross. @param {any[]} all */
  var sided = function (all) { return all.slice().sort(function (x, z) { return x.x - z.x; }); };
  ways.forEach(function (w) {
    var a = w.way[0], b = w.way[w.way.length - 1];
    if (back.has(w.e)) {
      // Round the outside, back to where it came from.
      var far = size + 24 + 14 * loop++, ax = a.x + broad(a) / 2, bx = b.x + broad(b) / 2;
      var mid = (a.y + b.y) / 2;
      if (a === b) draw([pt(ax, a.y - 8), pt(ax + 34, a.y - 26), pt(ax + 34, a.y + 26), pt(ax, a.y + 8)], w.e, pt(ax + 30, a.y));
      else draw([pt(ax, a.y), pt(far, a.y), pt(far, a.y), pt(far, mid), pt(far, b.y), pt(far, b.y), pt(bx, b.y)], w.e, pt(far - (across ? 0 : 10), mid));
      return;
    }
    // Arrows that share a side leave it and reach it apart.
    var leave = a.out.length > 1 ? (sided(a.out).indexOf(w.way[1]) - (a.out.length - 1) / 2) * Math.min(22, broad(a) * 0.6 / a.out.length) : 0;
    var reach = b.into.length > 1 ? (sided(b.into).indexOf(w.way[w.way.length - 2]) - (b.into.length - 1) / 2) * Math.min(22, broad(b) * 0.6 / b.into.length) : 0;
    /** @type {[number, number][]} */
    var p = [pt(a.x + leave, a.y + edge(a, a.x + leave))];
    var x0 = a.x + leave, y0 = a.y + edge(a, x0), first = [0, 0];
    w.way.slice(1).forEach(function (n, i, all) {
      var end = i === all.length - 1, x1 = end ? n.x + reach : n.x, y1 = end ? n.y - edge(n, x1) : n.y, half = (y0 + y1) / 2;
      p.push(pt(x0, half), pt(x1, half), pt(x1, y1));
      if (!i) first = [(x0 + x1) / 2, half];
      x0 = x1; y0 = y1;
    });
    draw(p, w.e, pt(first[0], first[1]));
  });
  ids.forEach(function (id) {
    var n = at[id], c = pt(n.x, n.y), g = svg('g', { transform: 'translate(' + c.join(' ') + ')', 'class': 'tru-flow-box ' + n.shape });
    if (n.shape === 'ask') g.appendChild(svg('path', { d: 'M0 ' + -n.h / 2 + 'L' + n.w / 2 + ' 0L0 ' + n.h / 2 + 'L' + -n.w / 2 + ' 0Z' }));
    else g.appendChild(svg('rect', { x: -n.w / 2, y: -n.h / 2, width: n.w, height: n.h, rx: n.shape === 'round' ? Math.min(n.h, n.w) / 2 : 7 }));
    n.lines.forEach(function (/** @type {string} */ l, /** @type {number} */ i) { var x = svg('text', { y: (i - (n.lines.length - 1) / 2) * LINE + 5 }); x.textContent = l; g.appendChild(x); });
    out.appendChild(g);
  });
  said.forEach(function (g) { out.appendChild(g); });
  return out;
}

/** @param {Element} body */
function truFlows(body) {
  body.querySelectorAll('.code-box').forEach(function (box) {
    var code = (box.querySelector('code') || box).textContent || '', lang = /** @type {HTMLElement} */ (box).dataset.lang || '';
    if (!/^(?:mermaid|)$/.test(lang) || !/^\s*(?:%%[^\n]*\n\s*)*(?:graph|flowchart)\b/i.test(code) || box.nextElementSibling && box.nextElementSibling.matches('.tru-see')) return;
    var flow = truFlow(code);
    if (!flow) return;
    var f = flow, b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small exa-try tru-see', 'See the diagram'));
    b.type = 'button';
    b.addEventListener('click', function () {
      var old = document.getElementById('truFlowDlg');
      if (old) old.remove();
      var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'kn-table-dlg tru-flow-dlg')), head = el('div', 'kn-table-head'), close = /** @type {HTMLButtonElement} */ (el('button', 'ctl small kn-table-close', 'Close')), at = el('div', 'kn-table-body');
      dlg.id = 'truFlowDlg';
      dlg.setAttribute('aria-label', 'The diagram');
      close.type = 'button';
      close.addEventListener('click', function () { dlg.close(); });
      head.append(close);
      at.tabIndex = 0;
      at.appendChild(truFlowSvg(f));
      dlg.append(head, at);
      dlg.addEventListener('close', function () { dlg.remove(); });
      dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
      document.body.appendChild(dlg);
      dlg.showModal();
      // One wider than the window opens on its first box.
      var one = at.querySelector('.tru-flow-box');
      if (one && at.scrollWidth > at.clientWidth) { var b1 = one.getBoundingClientRect(), b2 = at.getBoundingClientRect(); at.scrollLeft = f.across && !f.back ? 0 : b1.left + b1.width / 2 - b2.left - b2.width / 2; }
      close.focus();
      truUsed('flow_draw', 'drawn', Object.keys(f.nodes).length + ' boxes');
    });
    box.after(b);
  });
}

/* --- draft_diff: the words a rewritten text took out and put in --- */

/** @param {string} s @returns {string[]} */
function truSplit(s) { return s.match(/\n+|[\p{L}\p{N}][\p{L}\p{N}'’@.,:/-]*[\p{L}\p{N}]|[\p{L}\p{N}]|[^\s\p{L}\p{N}]/gu) || []; }

/** The texts of a message: a quote, a box of words, or all of it. @param {Element} turn @returns {{words: string, at: Element, box: boolean}[]} */
function truTexts(turn) {
  /** @type {{words: string, at: Element, box: boolean}[]} */
  var out = [];
  answerBodies(turn).forEach(function (body) {
    if (turn.classList.contains('user')) {
      var raw = String(/** @type {any} */ (body).__raw || body.textContent || '');
      // What was asked about the text, said over it, is not part of it.
      out.push({ words: raw.replace(/^[^\n]{0,160}:\s*\n+/, ''), at: body, box: false });
      return;
    }
    var at = body.querySelector(':scope > .b-text') || body, boxes = at.querySelectorAll('.smo-quote, .code-box.smo-words');
    boxes.forEach(function (b) { out.push({ words: truBlockWords(b), at: b, box: true }); });
    if (boxes.length) return;
    var kids = Array.prototype.filter.call(at.children, function (/** @type {Element} */ k) { return !k.matches('.exa-check, .ctl, hr, .code-box, .tru-diff-is, .tru-serves'); });
    if (kids.length > 1 && /:$/.test(exaWords(kids[0]))) kids.shift();
    if (kids.length > 1 && /^(?:want|would you|let me know|i can|if you|do you want|shall i|i(?:’|')ve|changes?:)/i.test(exaWords(kids[kids.length - 1]))) kids.pop();
    if (kids.length) out.push({ words: kids.map(truKidWords).join('\n'), at: kids[kids.length - 1], box: false });
  });
  return out;
}

/** A part of an answer as words, a list with a line for each of its points. @param {Element} k @returns {string} */
function truKidWords(k) {
  if (!k.matches('ul, ol')) return exaWords(k);
  var dot = k.matches('ul') ? '\u2022 ' : '';
  return Array.prototype.map.call(k.children, function (/** @type {Element} */ li) { return dot + exaWords(li); }).join('\n');
}

/** @param {Element} b */
function truBlockWords(b) {
  if (b.matches('.code-box')) return ((b.querySelector('code') || b).textContent || '').trim();
  var kids = b.querySelectorAll('p, li, h3, h4, h5, h6');
  return kids.length ? Array.prototype.filter.call(kids, function (/** @type {Element} */ k) { return !k.querySelector('p, li'); }).map(exaWords).join('\n') : exaWords(b);
}

/** How much of the shorter of two texts is in the other, from 0 to 1. @param {string[]} a @param {string[]} b */
function truLike(a, b) {
  var have = /** @type {Record<string, number>} */ ({}), both = 0, word = /[\p{L}\p{N}]/u;
  a.forEach(function (w) { if (word.test(w)) have['$' + w.toLowerCase()] = (have['$' + w.toLowerCase()] || 0) + 1; });
  b.forEach(function (w) { var k = '$' + w.toLowerCase(); if (have[k] > 0) { have[k] -= 1; both += 1; } });
  var na = a.filter(function (w) { return word.test(w); }).length, nb = b.filter(function (w) { return word.test(w); }).length;
  return na && nb ? both / Math.max(Math.min(na, nb), Math.max(na, nb) * 0.45) : 0;
}

/** What stays, goes and comes, in the order it is read. @param {string[]} a @param {string[]} b @returns {[number, string[]][]} */
function truChangesOf(a, b) {
  var n = a.length, m = b.length, grid = new Uint16Array((n + 1) * (m + 1)), i, j;
  for (i = n - 1; i >= 0; i--) for (j = m - 1; j >= 0; j--) grid[i * (m + 1) + j] = a[i] === b[j] ? grid[(i + 1) * (m + 1) + j + 1] + 1 : Math.max(grid[(i + 1) * (m + 1) + j], grid[i * (m + 1) + j + 1]);
  /** @type {[number, string[]][]} */
  var out = [];
  /** @param {number} k @param {string} w */
  var put = function (k, w) { var l = out[out.length - 1]; if (l && l[0] === k) l[1].push(w); else out.push([k, [w]]); };
  for (i = 0, j = 0; i < n || j < m;) {
    if (i < n && j < m && a[i] === b[j]) { put(0, a[i]); i++; j++; }
    else if (i < n && (j >= m || grid[(i + 1) * (m + 1) + j] >= grid[i * (m + 1) + j + 1])) put(-1, a[i++]);
    else put(1, b[j++]);
  }
  // One small word left between two changes reads as part of them.
  for (i = 1; i < out.length - 1; i++) {
    var o = out[i];
    if (o[0] === 0 && o[1].length <= 1 && o[1][0] !== '\n' && !/^\n/.test(o[1][0]) && out[i - 1][0] && out[i + 1][0]) { out.splice(i, 1, [-1, o[1].slice()], [1, o[1].slice()]); i++; }
  }
  /** @type {[number, string[]][]} */
  var made = [];
  for (i = 0; i < out.length;) {
    if (!out[i][0]) { made.push(out[i++]); continue; }
    /** @type {string[]} */
    var gone = [], come = [];
    for (; i < out.length && out[i][0]; i++) { if (out[i][0] < 0) gone = gone.concat(out[i][1]); else come = come.concat(out[i][1]); }
    if (gone.length) made.push([-1, gone]);
    if (come.length) made.push([1, come]);
  }
  return made;
}

/** Words put together again as they are written. @param {string[]} words */
function truJoin(words) {
  return words.reduce(function (s, w) { return s + (!s || /^\n/.test(w) || /\n$/.test(s) || /^[.,;:!?)\]”’%…]/.test(w) || /[(\[“‘$€£/@#-]$/.test(s) ? '' : ' ') + w; }, '');
}

/** @param {Element} turn */
function truDrafts(turn) {
  truTexts(turn).forEach(function (mine) {
    var b = truSplit(mine.words), n = turn.previousElementSibling, looked = 0, best = /** @type {any} */ (null);
    if (b.length < 20 || b.length > 1600 || mine.at.nextElementSibling && mine.at.nextElementSibling.matches('.tru-diff')) return;
    for (; n && looked < 12; n = n.previousElementSibling) {
      if (!n.classList.contains('turn') || n.classList.contains('typing')) continue;
      looked += 1;
      var is = n.classList.contains('user');
      truTexts(n).forEach(function (old) {
        var a = truSplit(old.words);
        if (a.length < 20 || a.length > 1600 || a.join(' ') === b.join(' ')) return;
        var like = truLike(a, b);
        // The version Rouh wrote before comes first, the nearest; the person's own text is where there was none.
        if (like >= 0.55 && (!best || (best.his && !is))) best = { a: a, his: is };
      });
      if (best && !best.his) break;
    }
    if (!best) return;
    var from = best, go = /** @type {HTMLButtonElement} */ (el('button', 'ctl small tru-diff', 'What changed'));
    go.type = 'button';
    go.setAttribute('aria-expanded', 'false');
    go.addEventListener('click', function () {
      var open = go.nextElementSibling && go.nextElementSibling.matches('.tru-diff-is') ? go.nextElementSibling : null;
      if (open) { open.remove(); go.setAttribute('aria-expanded', 'false'); return; }
      var box = el('div', 'tru-diff-is'), words = el('div', 'tru-diff-words'), all = truChangesOf(from.a, b);
      box.appendChild(el('p', 'tru-diff-from', from.his ? 'Next to the text you sent' : 'Next to the version before'));
      all.forEach(function (p, i) {
        var text = truJoin(p[1]), next = all[i + 1];
        // A line that only ends elsewhere is not a change to see.
        if (p[0] && !text.trim()) { if (p[0] > 0) words.appendChild(document.createTextNode(text)); return; }
        var tag = p[0] < 0 ? 'del' : p[0] > 0 ? 'ins' : 'span';
        words.appendChild(el(tag, p[0] < 0 ? 'tru-out' : p[0] > 0 ? 'tru-in' : null, text));
        if (next && !/\n$/.test(text) && !/^[\n.,;:!?)\]”’%…]/.test(next[1][0]) && !/[(\[“‘$€£/@#-]$/.test(text)) words.appendChild(document.createTextNode(' '));
      });
      box.appendChild(words);
      go.after(box);
      go.setAttribute('aria-expanded', 'true');
      truUsed('draft_diff', 'opened', b.length + ' words');
    });
    mine.at.after(go);
  });
}

/* --- serves_scale --- */

var TRU_SERVES = /(?:\b(?:serves|servings?|makes|yields?)[\s:*]*(?:about\s+)?(\d{1,2})\b(?!\s*[-–]\s*\d)|\b(?:for|serves)\s+(\d{1,2})\s+(?:people|persons|servings|portions)\b|\b(\d{1,2})\s+(?:servings|portions)\b|порции\s*[:*]*\s*(\d{1,2})|за\s+(\d{1,2})\s+(?:души|порции|човека))/i;
var TRU_PARTS = /** @type {Record<string, number>} */ ({ '½': 0.5, '¼': 0.25, '¾': 0.75, '⅓': 1 / 3, '⅔': 2 / 3, '⅛': 0.125 });
var TRU_HOW = '(\\d+\\s?[½¼¾⅓⅔⅛]|[½¼¾⅓⅔⅛]|\\d+\\s\\d\\/\\d|\\d\\/\\d|\\d+(?:[.,]\\d+)?)';
var TRU_MEASURE = 'kg|g|gr|grams?|mg|ml|cl|dl|l|lit(?:er|re)s?|oz|ounces?|lbs?|pounds?|cups?|tbsps?|tablespoons?|tsps?|teaspoons?|г|гр|кг|мл|л|ч\\.\\s?л|с\\.\\s?л|ч\\.\\s?ч';
/** An amount at the start of a line, or after its name: "200 g flour", "Flour: 200 g". */
var TRU_FIRST = new RegExp('^((?:\\*\\*)?(?:[^\\d½¼¾⅓⅔⅛:–—(]{2,40}(?::|\\s[–—-])(?:\\*\\*)?\\s*)?(?:\\*\\*)?(?:about |around |~)?)' + TRU_HOW + '(?:(\\s?[-–]\\s?|\\sto\\s)' + TRU_HOW + ')?(?!\\s?(?:min|hours?|hrs?|%|°))(?=\\s?(?:' + TRU_MEASURE + ')(?![\\p{L}])|\\s|\\*|$|[x×])', 'iu');

/** @param {string} s */
function truHow(s) {
  var whole = /^(\d+)\s?([½¼¾⅓⅔⅛])$/.exec(s), mixed = /^(?:(\d+)\s)?(\d)\/(\d)$/.exec(s);
  if (TRU_PARTS[s]) return TRU_PARTS[s];
  if (whole) return Number(whole[1]) + TRU_PARTS[whole[2]];
  if (mixed) return Number(mixed[1] || 0) + Number(mixed[2]) / Number(mixed[3]);
  return Number(s.replace(',', '.'));
}

/** An amount as a cook would write it. @param {number} n @param {boolean} metric */
function truCook(n, metric) {
  if (metric && n >= 10) return String(n >= 100 ? Math.round(n / 5) * 5 : Math.round(n));
  if (metric) return String(Math.round(n * 100) / 100);
  var whole = Math.floor(n + 0.06), left = n - whole, best = '', near = 0.07;
  if (n >= 10 || Math.abs(left) <= 0.06) return String(Math.max(1, Math.round(n)));
  Object.keys(TRU_PARTS).forEach(function (k) { var off = Math.abs(TRU_PARTS[k] - left); if (off < near) { near = off; best = k; } });
  return best ? (whole || '') + best : String(Math.round(n * 10) / 10);
}

/** One line of a recipe for another number of people; null where it has no amount to change. @param {string} line @param {number} by */
function truScale(line, by) {
  var m = TRU_FIRST.exec(line);
  if (!m) return null;
  var rest = line.slice(m[0].length), unit = new RegExp('^\\s?(' + TRU_MEASURE + ')(?![\\p{L}])', 'iu').exec(rest), metric = !!unit && /^(?:kg|g|gr|grams?|mg|ml|cl|dl|l|lit(?:er|re)s?|г|гр|кг|мл|л)$/i.test(unit[1]);
  // The same amount said a second way goes with it; the size of one tin does not.
  if (unit) rest = rest.replace(new RegExp('^(' + unit[0].replace(/[.]/g, '\\.') + '\\s*[(/]\\s*(?:about |~)?)' + TRU_HOW + '(\\s?)(' + TRU_MEASURE + ')(?![\\p{L}])', 'iu'), function (_, a, n, gap, u) {
    return a + truCook(truHow(n) * by, /^(?:kg|g|gr|grams?|mg|ml|cl|dl|l)$/i.test(u)) + gap + u; });
  return m[1] + truCook(truHow(m[2]) * by, metric) + (m[4] ? m[3] + truCook(truHow(m[4]) * by, metric) : '') + rest;
}

/** How many a recipe is for now, by the answer's own words, so a drawing over again keeps it. @type {Record<string, {was: number, now: number}>} */
var TRU_FOR = {};

/** @param {Element} body @param {Element} at */
function truRecipe(body, at) {
  if (at.querySelector('.tru-serves')) return;
  var raw = String(/** @type {any} */ (body).__raw || ''), m = TRU_SERVES.exec(exaWords(at)), was = m ? Number(m[1] || m[2] || m[3] || m[4] || m[5]) : 0;
  if (!(was >= 1 && was <= 48)) return;
  var lists = Array.prototype.filter.call(at.querySelectorAll('ul'), function (/** @type {Element} */ l) {
    if (l.closest('li') || l.children.length < 3) return false;
    var with_ = Array.prototype.filter.call(l.children, function (/** @type {Element} */ li) { return !!TRU_FIRST.exec(exaWords(li)); }).length;
    // A list of amounts: most of its lines begin with one, and some are measured as food is.
    return with_ >= l.children.length * 0.55 && new RegExp('\\d\\s?(?:' + TRU_MEASURE + ')(?![\\p{L}])|\\b(?:cloves?|eggs?|onions?|pinch|handful|tins?|cans?|slices?)\\b|скилидк|яйц|лук', 'iu').test(exaWords(l));
  });
  if (!lists.length) return;
  var key = exaKey(raw), row = el('div', 'tru-serves'), less = /** @type {HTMLButtonElement} */ (el('button', 'ctl small tru-less', '−')), more = /** @type {HTMLButtonElement} */ (el('button', 'ctl small tru-more', '+')), said = el('b', null, '');
  row.setAttribute('role', 'group');
  row.setAttribute('aria-label', 'How many the amounts are for');
  said.setAttribute('role', 'status');
  less.type = more.type = 'button';
  less.setAttribute('aria-label', 'For one fewer');
  more.setAttribute('aria-label', 'For one more');
  row.append(el('span', null, 'Amounts for'), less, said, more);
  /** Each line's own amount, the piece of text it stands in. @type {{text: Text, was: string}[]} */
  var lines = [];
  lists.forEach(function (/** @type {Element} */ l) {
    Array.prototype.forEach.call(l.children, function (/** @type {Element} */ li) {
      var walk = document.createTreeWalker(li, NodeFilter.SHOW_TEXT), t, before = '';
      while ((t = /** @type {Text | null} */ (walk.nextNode()))) {
        if (/[\d½¼¾⅓⅔⅛]/.test(t.data)) { lines.push({ text: t, was: t.data }); if (!TRU_FIRST.test(t.data.replace(/^\s+/, ''))) lines.pop(); return; }
        before += t.data;
        if (before.length > 60) return;
      }
    });
  });
  if (!lines.length) return;
  // The words that say how many it serves change with it.
  var serves = smoTexts(at, 'li, table, .exa-check, .tru-serves', TRU_SERVES)[0], servesWas = serves ? serves.data : '';
  var show = function (/** @type {number} */ now_) {
    TRU_FOR[key] = { was: was, now: now_ };
    said.textContent = String(now_);
    less.disabled = now_ <= 1;
    less.title = now_ <= 1 ? 'It is for one already' : '';
    more.disabled = now_ >= 60;
    if (serves) serves.data = truServes(servesWas, now_);
    lines.forEach(function (x) {
      var pad = /^\s*/.exec(x.was), got = now_ === was ? null : truScale(x.was.replace(/^\s+/, ''), now_ / was);
      x.text.data = got == null ? x.was : (pad ? pad[0] : '') + got;
      var li = x.text.parentElement && x.text.parentElement.closest('li');
      if (li) li.classList.toggle('tru-scaled', got != null);
    });
  };
  var step = function (/** @type {number} */ by) { show(Math.max(1, Math.min(60, TRU_FOR[key].now + by))); truUsed('serves_scale', 'scaled', 'for ' + TRU_FOR[key].now); };
  less.addEventListener('click', function () { step(-1); });
  more.addEventListener('click', function () { step(1); });
  lists[0].before(row);
  show(TRU_FOR[key] ? TRU_FOR[key].now : was);
}

/** @param {string} words @param {number} n */
function truServes(words, n) { return words.replace(TRU_SERVES, function (w) { return w.replace(/\d{1,2}/, String(n)); }); }

/** An answer's words with its recipe's amounts as they stand on the screen. @param {any} body @param {string} words */
function truScaled(body, words) {
  var is = body && truOn('serves_scale') ? TRU_FOR[exaKey(String(body.__raw || ''))] : null;
  if (!is || is.now === is.was) return words;
  var by = is.now / is.was;
  return words.split('\n').map(function (l) {
    var m = /^(\s{0,3}[-*•+]\s+)(.*)$/.exec(l), got = m ? truScale(m[2], by) : null;
    return m && got != null ? m[1] + got : l;
  }).join('\n').replace(/^[\s\S]*$/, function (all) { return truServes(all, /** @type {any} */ (is).now); });
}

/* --- rows_differ and col_copy, in a table opened at full size --- */

/** @param {HTMLElement} dlg @param {HTMLElement} body @param {HTMLTableElement} table */
function truTableDress(dlg, body, table) {
  var head = table.tHead ? table.tHead.rows[0] : null, rows = handyRows(table), foot = dlg.querySelector('.kn-table-foot'), size = dlg.querySelector('.kn-table-size');
  if (!head || rows.length < 2 || head.cells.length < 2) return;
  if (!foot) { foot = el('div', 'kn-table-foot'); dlg.appendChild(foot); }
  var at = foot, titles = Array.prototype.map.call(head.cells, handyCell);
  /** @param {string} cls @param {string} words */
  var add = function (cls, words) {
    var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small ' + cls, words));
    b.type = 'button';
    at.appendChild(b);
    return b;
  };
  if (truOn('rows_differ') && titles.length >= 3 && rows.length >= 3) {
    var same = rows.filter(function (r) {
      var cells = Array.prototype.slice.call(r.cells, 1).map(function (/** @type {HTMLTableCellElement} */ c) { return handyCell(c).toLowerCase().replace(/[.\s]+$/, ''); });
      return cells.length >= 2 && !!cells[0] && cells.every(function (/** @type {string} */ c) { return c === cells[0]; });
    });
    if (same.length && same.length < rows.length) {
      var only = add('tru-only', 'Only what differs'), was = '';
      only.setAttribute('aria-pressed', 'false');
      only.addEventListener('click', function () {
        var on = only.getAttribute('aria-pressed') !== 'true';
        only.setAttribute('aria-pressed', String(on));
        same.forEach(function (r) { r.classList.toggle('tru-off', on); });
        if (size) { if (on) was = size.textContent || ''; size.textContent = on ? (rows.length - same.length) + ' of ' + rows.length + ' rows differ' : was; }
        // The bars or the turned table are drawn from the rows that are left.
        var again = /** @type {any} */ (dlg).__exaAgain;
        if (again) again();
        body.scrollTop = 0;
        if (on) truUsed('rows_differ', 'kept', same.length + ' rows left out');
      });
    }
  }
  if (truOn('col_copy')) {
    var pick = add('tru-col-copy', 'Copy one column'), row = el('div', 'exa-cols tru-cols');
    pick.setAttribute('aria-expanded', 'false');
    row.hidden = true;
    row.setAttribute('role', 'group');
    row.setAttribute('aria-label', 'Which column to copy');
    titles.forEach(function (/** @type {string} */ t, /** @type {number} */ i) {
      if (!t && i) return;
      var name = t || 'First column', b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small tru-col', name)), back = 0;
      b.type = 'button';
      b.addEventListener('click', function () {
        // The rows that are on the screen, in the order they stand in.
        var got = handyRows(table).filter(function (r) { return !r.hidden && !r.classList.contains('tru-off') && !handyTotalRow(r); }).map(function (r) { return handyCell(r.cells[i]); }).filter(Boolean);
        setlCopy(Promise.resolve(got.join('\n'))).then(function (ok) {
          b.textContent = ok ? 'Copied ' + got.length : 'Not copied';
          window.clearTimeout(back);
          back = window.setTimeout(function () { b.textContent = name; }, 5000);
          if (ok) truUsed('col_copy', 'copied', got.length + ' rows');
        });
      });
      row.appendChild(b);
    });
    pick.addEventListener('click', function () { row.hidden = !row.hidden; pick.setAttribute('aria-expanded', String(!row.hidden)); });
    at.appendChild(row);
  }
}

/* same_name, asked by app/chathome.js: what was last written in a chat that shares its name. @param {HTMLElement} row @param {HTMLElement} b @param {any} c */
function truSameName(row, b, c) {
  if (!truOn('same_name') || !c.last_said) return null;
  var line = el('span', 'chm-line tru-said', '“' + c.last_said + '”');
  line.title = 'What you last wrote in this chat';
  b.addEventListener('click', function () { truUsed('same_name', 'opened', ''); });
  row.appendChild(line);
  return line;
}

/* --- dressed, and counted as seen --- */

var TRU_READ = /** @type {Record<string, string>} */ ({ note_box: '.tru-note', key_caps: '.tru-key', code_colour: '.tru-coloured', change_check: '[data-tru="change_check"]', span_check: '[data-tru="span_check"]',
  twice_check: '[data-tru="twice_check"]', link_truth: '.tru-where', iban_check: '[data-tru="iban_check"]' });
/** @type {IntersectionObserver | null} */
var TRU_EYE = null;
var TRU_TOLD = /** @type {Record<string, boolean>} */ ({});

function truWatch() {
  var tr = $('transcript');
  if (!tr || !window.IntersectionObserver) return;
  if (!TRU_EYE) TRU_EYE = new IntersectionObserver(function (rows) {
    rows.forEach(function (r) {
      var n = /** @type {any} */ (r.target);
      window.clearTimeout(n.__truRead);
      if (!r.isIntersecting) return;
      n.__truRead = window.setTimeout(function () {
        var name = n.__truName;
        if (TRU_TOLD[name] || !n.isConnected || document.visibilityState !== 'visible') return;
        TRU_TOLD[name] = true;
        truUsed(name, /^(?:note_box|key_caps|code_colour)$/.test(name) ? 'read' : 'seen', '');
      }, 2000);
    });
  });
  var eye = TRU_EYE;
  Object.keys(TRU_READ).forEach(function (name) {
    if (!truOn(name) || TRU_TOLD[name]) return;
    var n = 0;
    tr && tr.querySelectorAll('.turn.assistant > .turn-body').forEach(function (b) {
      var x = /** @type {any} */ (b.querySelector(TRU_READ[name]));
      if (!x || x.__truName || n++ > 40) return;
      x.__truName = name;
      eye.observe(x);
    });
  });
}

/** @type {WeakSet<Element>} */
var TRU_DONE = new WeakSet();

function truDress() {
  answersDone().forEach(function (turn) {
    /** @type {string | null} */
    var asked = null;
    var fresh = false;
    answerBodies(turn).forEach(function (body) {
      var at = body.querySelector(':scope > .b-text') || body;
      if (TRU_DONE.has(at) || !at.textContent) return;
      TRU_DONE.add(at);
      fresh = true;
      if (asked == null) asked = exaAsked(turn);
      if (truOn('change_check')) truChanges(at);
      if (truOn('span_check')) truSpans(at);
      if (truOn('twice_check')) truTwice(at, asked);
      if (truOn('iban_check')) truBanks(at);
      truFix(at);
      if (truOn('link_truth')) truLinks(at);
      if (truOn('serves_scale')) truRecipe(body, at);
      if (truOn('flow_draw')) truFlows(at);
      if (truOn('code_colour')) truColours(at);
      if (truOn('key_caps')) truKeyCaps(at);
    });
    if (fresh && truOn('draft_diff')) truDrafts(turn);
  });
  truWatch();
}

if (TRUE_.on.length && $('transcript')) {
  (function () {
    var timer = 0;
    new MutationObserver(function () {
      window.clearTimeout(timer);
      // After last night's checks, which these stand beside.
      timer = window.setTimeout(truDress, 1200);
    }).observe(/** @type {HTMLElement} */ ($('transcript')), { childList: true, subtree: true });
    window.setTimeout(truDress, 1500);
  }());
}

if (truOn('fold_drawn')) document.addEventListener('toggle', function (e) {
  var d = e.target instanceof HTMLDetailsElement && e.target.matches('#transcript .tru-fold') ? e.target : null;
  if (d && d.open) truUsed('fold_drawn', 'opened', '');
}, true);

/* --- in the message box: unit_typed, zone_typed, iban_check, lines_list, word_all, up_older --- */

/** Each measure: what it measures, and how many of that one's own it is. */
var TRU_UNITS = /** @type {[RegExp, string, number, string][]} */ ([
  [/^(?:km|kilomet(?:er|re)s?|километр[аи]?|км)$/i, 'long', 1000, 'km'], [/^(?:m|met(?:er|re)s?|метр[аи]?|м)$/i, 'long', 1, 'm'], [/^(?:cm|centimet(?:er|re)s?|см)$/i, 'long', 0.01, 'cm'], [/^(?:mm|millimet(?:er|re)s?|мм)$/i, 'long', 0.001, 'mm'],
  [/^(?:mi|miles?|мил[яи])$/i, 'long', 1609.344, 'miles'], [/^(?:yd|yards?)$/i, 'long', 0.9144, 'yards'], [/^(?:ft|foot|feet)$/i, 'long', 0.3048, 'ft'], [/^(?:in|inch|inches|инча?)$/i, 'long', 0.0254, 'inches'],
  [/^(?:kg|kilos?|kilograms?|кг|кила?)$/i, 'heavy', 1000, 'kg'], [/^(?:g|grams?|г|гр|грама?)$/i, 'heavy', 1, 'g'], [/^(?:lbs?|pounds?)$/i, 'heavy', 453.59237, 'lb'], [/^(?:oz|ounces?)$/i, 'heavy', 28.349523, 'oz'], [/^(?:stones?)$/i, 'heavy', 6350.29318, 'stone'], [/^(?:tonnes?|tons?|тона?)$/i, 'heavy', 1e6, 'tonnes'],
  [/^(?:l|lit(?:er|re)s?|л|литр[аи]?)$/i, 'full', 1000, 'L'], [/^(?:ml|millilit(?:er|re)s?|мл)$/i, 'full', 1, 'ml'], [/^(?:gal|gallons?)$/i, 'full', 3785.411784, 'US gallons'], [/^(?:cups?)$/i, 'full', 236.588, 'cups'], [/^(?:tbsp|tablespoons?)$/i, 'full', 14.7868, 'tbsp'], [/^(?:tsp|teaspoons?)$/i, 'full', 4.92892, 'tsp'],
  [/^(?:kph|km\/h|kmh)$/i, 'fast', 1, 'km/h'], [/^(?:mph)$/i, 'fast', 1.609344, 'mph'], [/^(?:knots?)$/i, 'fast', 1.852, 'knots'],
  [/^(?:sqm|m2|m²|square met(?:er|re)s?|кв\.? ?м)$/i, 'wide', 1, 'm²'], [/^(?:sqft|sq ft|ft2|ft²|square (?:feet|foot))$/i, 'wide', 0.09290304, 'sq ft'], [/^(?:acres?)$/i, 'wide', 4046.8564, 'acres'], [/^(?:ha|hectares?|хектара?)$/i, 'wide', 10000, 'hectares'],
  [/^(?:minutes?|mins?|минут[аи]?)$/i, 'time', 60, 'minutes'], [/^(?:hours?|hrs?|часа?)$/i, 'time', 3600, 'hours'], [/^(?:days?|дни|ден|дена)$/i, 'time', 86400, 'days'], [/^(?:weeks?|седмиц[аи])$/i, 'time', 604800, 'weeks'], [/^(?:seconds?|secs?|секунд[аи]?)$/i, 'time', 1, 'seconds'],
  [/^(?:°?c|celsius|целзий)$/i, 'warm', 0, '°C'], [/^(?:°?f|fahrenheit|фаренхайт)$/i, 'warm', 1, '°F'] ]);
var TRU_UNIT = '((?:square |sq |кв\\.? ?)?[\\p{L}°][\\p{L}²2/]*)';
var TRU_INTO = new RegExp('(?:^|[\\s(,;:])([-−]?\\d[\\d.,]*)\\s?' + TRU_UNIT + '\\s+(?:in|to|into|в|във|на)\\s+' + TRU_UNIT + '\\s?\\??$', 'iu');

/** A measure in another, from the words up to the caret, or ''. @param {string} before */
function truInto(before) {
  var m = TRU_INTO.exec(before.slice(-80));
  if (!m) return '';
  var a = TRU_UNITS.filter(function (u) { return u[0].test(/** @type {any} */ (m)[2]); })[0], b = TRU_UNITS.filter(function (u) { return u[0].test(/** @type {any} */ (m)[3]); })[0];
  var n = smoSum(m[1].replace('−', '-').replace(/[.,]$/, '') + '+0');
  if (!a || !b || a === b || a[1] !== b[1] || n == null) return '';
  var is = a[1] === 'warm' ? (b[2] ? n * 9 / 5 + 32 : (n - 32) * 5 / 9) : n * a[2] / b[2], size = Math.abs(is);
  return is.toLocaleString(undefined, { maximumFractionDigits: size >= 100 ? 0 : size >= 10 ? 1 : size >= 0.1 ? 2 : 5 }) + ' ' + b[3];
}

/** Cities and countries people say, with the clock they follow; the rest are the clocks' own cities. */
var TRU_PLACES = /** @type {Record<string, string>} */ ({ 'san francisco': 'America/Los_Angeles', seattle: 'America/Los_Angeles', 'las vegas': 'America/Los_Angeles', 'san diego': 'America/Los_Angeles', california: 'America/Los_Angeles', la: 'America/Los_Angeles', washington: 'America/New_York', boston: 'America/New_York', miami: 'America/New_York', atlanta: 'America/New_York', philadelphia: 'America/New_York', nyc: 'America/New_York', florida: 'America/New_York',
  austin: 'America/Chicago', dallas: 'America/Chicago', houston: 'America/Chicago', texas: 'America/Chicago', montreal: 'America/Toronto', hawaii: 'Pacific/Honolulu', mumbai: 'Asia/Kolkata', delhi: 'Asia/Kolkata', 'new delhi': 'Asia/Kolkata', bangalore: 'Asia/Kolkata', bengaluru: 'Asia/Kolkata', kolkata: 'Asia/Kolkata', india: 'Asia/Kolkata', beijing: 'Asia/Shanghai', shenzhen: 'Asia/Shanghai', china: 'Asia/Shanghai', japan: 'Asia/Tokyo', osaka: 'Asia/Tokyo', korea: 'Asia/Seoul', 'south korea': 'Asia/Seoul',
  uk: 'Europe/London', england: 'Europe/London', scotland: 'Europe/London', manchester: 'Europe/London', edinburgh: 'Europe/London', ireland: 'Europe/Dublin', germany: 'Europe/Berlin', munich: 'Europe/Berlin', hamburg: 'Europe/Berlin', frankfurt: 'Europe/Berlin', france: 'Europe/Paris', lyon: 'Europe/Paris', italy: 'Europe/Rome', milan: 'Europe/Rome', spain: 'Europe/Madrid', barcelona: 'Europe/Madrid', bulgaria: 'Europe/Sofia', varna: 'Europe/Sofia', plovdiv: 'Europe/Sofia', greece: 'Europe/Athens', turkey: 'Europe/Istanbul', poland: 'Europe/Warsaw', netherlands: 'Europe/Amsterdam', switzerland: 'Europe/Zurich', geneva: 'Europe/Zurich', austria: 'Europe/Vienna', sweden: 'Europe/Stockholm', norway: 'Europe/Oslo', denmark: 'Europe/Copenhagen', finland: 'Europe/Helsinki', portugal: 'Europe/Lisbon', kyiv: 'Europe/Kiev',
  israel: 'Asia/Jerusalem', 'tel aviv': 'Asia/Jerusalem', 'abu dhabi': 'Asia/Dubai', uae: 'Asia/Dubai', 'cape town': 'Africa/Johannesburg', 'south africa': 'Africa/Johannesburg', kenya: 'Africa/Nairobi', nigeria: 'Africa/Lagos', egypt: 'Africa/Cairo', thailand: 'Asia/Bangkok', phuket: 'Asia/Bangkok', bali: 'Asia/Makassar', vietnam: 'Asia/Ho_Chi_Minh', philippines: 'Asia/Manila', 'new zealand': 'Pacific/Auckland', canberra: 'Australia/Sydney', rio: 'America/Sao_Paulo', 'rio de janeiro': 'America/Sao_Paulo', argentina: 'America/Argentina/Buenos_Aires', 'buenos aires': 'America/Argentina/Buenos_Aires',
  'ню йорк': 'America/New_York', 'лондон': 'Europe/London', 'париж': 'Europe/Paris', 'берлин': 'Europe/Berlin', 'токио': 'Asia/Tokyo', 'дубай': 'Asia/Dubai', 'лос анджелис': 'America/Los_Angeles', 'мадрид': 'Europe/Madrid', 'рим': 'Europe/Rome' });

/** The clock a place follows, or null. @param {string} said @returns {string | number | null} */
function truPlace(said) {
  var name = said.toLowerCase().replace(/\s+/g, ' ').trim();
  // Its own word first, so a name typed as a pattern of the page's is never one.
  if (Object.prototype.hasOwnProperty.call(TRU_PLACES, name)) return TRU_PLACES[name];
  if (/^[A-Z]{2,4}$/.test(said) && SMO_ZONES[said] != null) return SMO_ZONES[said];
  if (!TRU_CITIES) {
    TRU_CITIES = {};
    try { /** @type {any} */ (Intl).supportedValuesOf('timeZone').forEach(function (/** @type {string} */ z) { if (z.indexOf('/') > 0 && !/Easter|Eucla/.test(z)) /** @type {any} */ (TRU_CITIES)[String(z.split('/').pop()).replace(/_/g, ' ').toLowerCase()] = z; }); } catch (err) { /* the ones above */ }
  }
  return Object.prototype.hasOwnProperty.call(TRU_CITIES, name) ? TRU_CITIES[name] : null;
}
/** @type {Record<string, string> | null} */
var TRU_CITIES = null;

var TRU_THERE = new RegExp('(?:^|[\\s(,;:])' + SMO_CLOCK + '\\s+(?:(?:in|at|в)\\s+)?((?:\\p{L}[\\p{L}.\'’-]*\\s?){1,3}?)(?:\\s+time)?\\s?\\??$', 'iu');

/** A time in another place on the person's own clock, from the words up to the caret, or ''. @param {string} before @param {Date} today */
function truThere(before, today) {
  var m = TRU_THERE.exec(before.slice(-70));
  if (!m || (!m[2] && !m[3])) return '';
  var zone = truPlace(m[4].trim()), mins = smoMinutes(m[1], m[2], m[3]);
  if (zone == null || mins < 0) return '';
  var said = new RegExp(SMO_DAY, 'i').exec(before.slice(-200)), day = said && smoDay(said[1] || said[4], said[2] || said[3], said[5]);
  // Today there, which late in the evening is not always today here.
  var there = new Date(today.getTime() + ((typeof zone === 'number' ? zone : smoAhead(zone, today.getTime())) + today.getTimezoneOffset()) * 60000);
  var on = day || { y: there.getFullYear(), m: there.getMonth(), d: there.getDate() }, at = smoMoment(on, mins, zone), mine = new Date(at);
  if (-mine.getTimezoneOffset() === (typeof zone === 'number' ? zone : smoAhead(zone, at))) return '';
  var off = Math.round((Date.UTC(mine.getFullYear(), mine.getMonth(), mine.getDate()) - Date.UTC(on.y, on.m, on.d)) / 86400000);
  return smoClock(at, !!m[3]) + (off > 0 ? ' the next day' : off < 0 ? ' the day before' : '');
}

/** A line over the box that says what a few typed words come to, and writes it in.
 * @param {string} name @param {(before: string) => string} read @param {(got: string) => string} write @param {(got: string) => string} says */
function truTyped(name, read, write, says) {
  var box = handyBox(), form = $('composer'), r = box && form ? exaRow('tru-' + name, 'Write it in') : null;
  if (!box || !form || !r) return;
  var t = box, row = r, got = '';
  var look = function () {
    var at = t.selectionStart;
    got = at === t.selectionEnd && at ? read(t.value.slice(0, at)) : '';
    row.row.hidden = !got;
    if (!got) return;
    row.says.textContent = '';
    row.says.append(el('b', null, says(got)));
  };
  var put = function () {
    if (row.row.hidden || !got) return false;
    var at = t.selectionStart, gap = /\s$/.test(t.value.slice(0, at)) ? '' : ' ', words = write(got);
    row.row.hidden = true;
    warmPut(t, at, at, gap + words);
    truUsed(name, 'written', '');
    return true;
  };
  t.addEventListener('input', look);
  ['keyup', 'click'].forEach(function (k) { t.addEventListener(k, function () { if (!row.row.hidden) look(); }); });
  form.addEventListener('submit', function () { row.row.hidden = true; });
  row.go.addEventListener('click', function () { put(); });
  window.addEventListener('keydown', function (e) {
    if (e.target !== t || row.row.hidden || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || e.isComposing) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); row.row.hidden = true; return; }
    if (e.key === 'Tab' && put()) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);
}

if (truOn('unit_typed')) truTyped('unit_typed', truInto, function (g) { return '= ' + g; }, function (g) { return g; });
if (truOn('zone_typed')) truTyped('zone_typed', function (b) { return truThere(b, new Date()); }, function (g) { return '(' + g + ' my time)'; }, function (g) { return g + ' your time'; });

if (truOn('iban_check') && handyBox()) (function () {
  var t = /** @type {HTMLTextAreaElement} */ (handyBox()), form = $('composer'), inBox = $('composerBox'), timer = 0, told = '';
  if (!form || !inBox) return;
  var row = el('div', 'page-about kind-before warm-paste smo-sum tru-iban'), says = el('p');
  row.hidden = true;
  row.setAttribute('role', 'status');
  row.append(says);
  form.insertBefore(row, inBox);
  var look = function () {
    var got = truIbanIn(t.value, true);
    row.hidden = !got;
    if (!got) return;
    says.textContent = 'The bank account number ' + got.number + ' is mistyped: ' + got.why.charAt(0).toLowerCase() + got.why.slice(1);
    if (told !== got.number) { told = got.number; truUsed('iban_check', 'seen', 'in the message box'); }
  };
  // Once the typing rests: a number half typed is not a wrong one.
  t.addEventListener('input', function () { window.clearTimeout(timer); if (!row.hidden) look(); else timer = window.setTimeout(look, 900); });
  form.addEventListener('submit', function () { row.hidden = true; });
}());

/* The keys documents and team chats already use: Ctrl or ⌘ with Shift and 8 a list, 7 numbers, 9 a quote. */
if (truOn('lines_list') && handyBox()) window.addEventListener('keydown', function (e) {
  var t = /** @type {HTMLTextAreaElement} */ (handyBox()), as = /** @type {Record<string, string>} */ ({ Digit8: '-', Digit7: '1', Digit9: '>' })[e.code];
  if (e.target !== t || !as || !e.shiftKey || !(e.ctrlKey || e.metaKey) || e.altKey || e.isComposing) return;
  var at = exaLines(t), was = t.value.slice(at.from, at.to).split('\n'), full = was.filter(function (l) { return l.trim(); });
  if (!full.length) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  var BARE = /^(\s*)(?:[-*•]\s+|\d{1,3}[.)]\s+|>\s?)/, no = 1, has = as === '1' ? /^\s*\d{1,3}[.)]\s/ : as === '>' ? /^\s*>/ : /^\s*[-*•]\s/;
  // The same keys again take the marks off.
  var off = full.every(function (l) { return has.test(l); });
  var made = was.map(function (l) {
    if (!l.trim()) return as === '>' && !off ? '>' : l;
    var bare = l.replace(BARE, '$1');
    return off ? bare : as === '>' ? '> ' + bare : (/^\s*/.exec(bare) || [''])[0] + (as === '1' ? (no++) + '. ' : '- ') + bare.trim();
  }).join('\n');
  warmPut(t, at.from, at.to, made);
  if (was.length > 1) t.setSelectionRange(at.from, at.from + made.length);
  growInput();
  truUsed('lines_list', 'listed', off ? 'marks taken off' : as);
}, true);

if (truOn('word_all')) (function () {
  var box = handyBox(), form = $('composer'), r = box && form ? exaRow('tru-word_all', 'Change them') : null;
  if (!box || !form || !r) return;
  var t = box, row = r;
  /** The word that was typed over, and where. @type {{was: string, from: number, tail: string} | null} */
  var over = null;
  /** Every other place a word stands by itself. @param {string} v @param {string} w @param {number} from @param {number} to */
  var others = function (v, w, from, to) {
    /** @type {number[]} */
    var out = [];
    var re = new RegExp('(?<![\\p{L}\\p{N}_])' + w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?![\\p{L}\\p{N}_])', 'gu'), m;
    while ((m = re.exec(v))) if (m.index + w.length <= from || m.index >= to) out.push(m.index);
    return out;
  };
  t.addEventListener('beforeinput', function (e) {
    var ev = /** @type {InputEvent} */ (e), from = t.selectionStart, to = t.selectionEnd, v = t.value, was = v.slice(from, to).trim();
    if (e.defaultPrevented || from === to || !/^(?:insertText|insertFromPaste|insertReplacementText|insertCompositionText|deleteContentBackward|deleteContentForward)$/.test(ev.inputType)) return;
    if (from >= 0 && was.length >= 2 && was.length <= 60 && !/\n/.test(was) && /[\p{L}\p{N}]/u.test(was) && others(v, was, from, to).length) {
      var lead = v.slice(from, to).length - v.slice(from, to).replace(/^\s+/, '').length;
      over = { was: was, from: from + lead, tail: v.slice(to) };
    } else over = null;
  });
  /** What stands there now, where it is still being typed. */
  var typed = function () {
    if (!over) return '';
    var v = t.value;
    // Everything after it is as it was, so what is between is the new word.
    if (v.slice(v.length - over.tail.length) !== over.tail) { over = null; return ''; }
    return v.slice(over.from, v.length - over.tail.length).trim();
  };
  var look = function () {
    var now_ = typed();
    if (over && (now_.length > 60 || /\n/.test(now_) || now_ === over.was || t.selectionStart < over.from || t.selectionStart > t.value.length - over.tail.length)) { if (now_ !== over.was) over = null; now_ = ''; }
    var n = over && now_ ? others(t.value, over.was, over.from, t.value.length - over.tail.length).length : 0;
    row.row.hidden = !n;
    if (!n || !over) return;
    row.says.textContent = '';
    row.says.append(n === 1 ? 'Change the other “' : 'Change the other ' + n + ' “', el('b', null, over.was), '” to “', el('b', null, now_), '”?');
  };
  var change = function () {
    var now_ = typed();
    if (row.row.hidden || !over || !now_) return false;
    var o = over, v = t.value, end = v.length - o.tail.length, at = others(v, o.was, o.from, end), first = Math.min(at[0], o.from), last = Math.max(at[at.length - 1] + o.was.length, end);
    var made = '', here = first, caret = 0;
    at.concat([o.from]).sort(function (a, b) { return a - b; }).forEach(function (x) {
      made += v.slice(here, x);
      if (x === o.from) { made += v.slice(o.from, end); here = end; caret = first + made.length; } else { made += now_; here = x + o.was.length; }
    });
    made += v.slice(here, last);
    over = null;
    row.row.hidden = true;
    warmPut(t, first, last, made);
    t.setSelectionRange(caret, caret);
    truUsed('word_all', 'changed', at.length + ' places');
    return true;
  };
  t.addEventListener('input', look);
  ['keyup', 'click'].forEach(function (k) { t.addEventListener(k, function () { if (over) look(); }); });
  form.addEventListener('submit', function () { over = null; row.row.hidden = true; });
  row.go.addEventListener('click', function () { change(); });
  window.addEventListener('keydown', function (e) {
    if (e.target !== t || row.row.hidden || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || e.isComposing) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); over = null; row.row.hidden = true; return; }
    if (e.key === 'Tab' && change()) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);
}());

if (truOn('up_older')) (function () {
  var box = handyBox();
  if (!box) return;
  var t = box, shown = '';
  /** The person's own messages in this chat, the newest first, each once. @returns {string[]} */
  var mine = function () {
    /** @type {string[]} */
    var out = [];
    document.querySelectorAll('#transcript .turn.user').forEach(function (turn) {
      var words = answerBodies(turn).map(function (b) { return String(/** @type {any} */ (b).__raw || b.textContent || ''); }).join('\n').trim();
      if (words && words !== out[0]) out.unshift(words);
    });
    return out.filter(function (w, i) { return out.indexOf(w) === i; });
  };
  /** @param {string} words */
  var put = function (words) {
    shown = words;
    // Said before, so never kept as a draft (app/first_week.js), and Escape empties the box.
    if (window.RouhRecalled) window.RouhRecalled(words);
    t.value = words;
    t.dispatchEvent(new Event('input', { bubbles: true }));
    t.setSelectionRange(words.length, words.length);
    growInput();
  };
  window.addEventListener('keydown', function (e) {
    if (e.target !== t || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.isComposing || (e.key !== 'ArrowUp' && e.key !== 'ArrowDown')) return;
    var v = t.value.trim();
    if (!v) {
      shown = '';
      if (e.key !== 'ArrowUp') return;
      // The last message is brought back by last_again; where this browser does not have it, by this.
      window.setTimeout(function () { shown = t.value.trim(); if (!shown && mine().length) put(mine()[0]); }, 0);
      return;
    }
    // Changed since: the arrows move the caret, as they do in any words.
    if (!shown || v !== shown) { shown = ''; return; }
    var all = mine(), at = all.indexOf(v), to = e.key === 'ArrowUp' ? at + 1 : at - 1;
    if (e.key === 'ArrowUp' && to >= all.length) { e.preventDefault(); e.stopImmediatePropagation(); return; }
    if (at < 0 && e.key === 'ArrowDown') return;
    e.preventDefault();
    e.stopImmediatePropagation();
    put(to < 0 ? '' : all[to]);
    if (e.key === 'ArrowUp') truUsed('up_older', 'recalled', (to + 1) + ' back');
  }, true);
}());

window.RouhTrue = { on: truOn, used: truUsed, note: truNote, scaled: truScaled, sameName: truSameName };

/* ---------- Night 85: a newcomer's first hour (`rouh/first_hour.py`) ----------

   Told which are on, and the words of Connections, in `#rouhFirstHour`; each use is told to the server
   (`POST /api/first-hour`). Through `window.RouhHour`: app/cards.js asks for a command as it is run
   (prompt_copy), app/transcript.js hands over what was copied (copy_blanks), and app/reading.js asks for the
   phone's words (pill_words). */

/** @type {{on: string[], connections: Record<string, {does: string, needs: string, ask: string[]}>}} */
var HOUR = (function () {
  try {
    var node = document.getElementById('rouhFirstHour');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], connections: got.connections || {} };
  } catch (err) { return { on: [], connections: {} }; }
}());

/** @param {string} name */
function houOn(name) { return HOUR.on.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] */
function houUsed(name, event, detail) {
  if (!houOn(name)) return;
  gentleFetch('/api/first-hour', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** @param {string} key @param {string} [value] kept in this browser when given */
function houKept(key, value) {
  try {
    if (value !== undefined) window.localStorage.setItem('rouh.hou.' + key, value);
    return window.localStorage.getItem('rouh.hou.' + key) || '';
  } catch (err) { return ''; }
}

/** What is on the screen for two seconds is read: told once while the page is open. @type {IntersectionObserver | null} */
var HOU_EYE = null;
var HOU_TOLD = /** @type {Record<string, boolean>} */ ({});
/** @param {Element} node @param {string} name @param {string} event
 * @param {(name: string, event: string, detail: string) => void} [used] who counts it: `houUsed` */
function houSeen(node, name, event, used) {
  if (HOU_TOLD[name] || !window.IntersectionObserver) return;
  if (!HOU_EYE) HOU_EYE = new IntersectionObserver(function (rows) {
    rows.forEach(function (r) {
      var n = /** @type {any} */ (r.target);
      window.clearTimeout(n.__houRead);
      if (r.isIntersecting) n.__houRead = window.setTimeout(function () {
        if (HOU_TOLD[n.__houName] || !n.isConnected || document.visibilityState !== 'visible') return;
        HOU_TOLD[n.__houName] = true;
        n.__houTell(n.__houName, n.__houEvent, '');
      }, 2000);
    });
  });
  var x = /** @type {any} */ (node);
  x.__houName = name;
  x.__houEvent = event;
  x.__houTell = used || houUsed;
  HOU_EYE.observe(node);
}

/** Words in a new chat's box, not sent, with its first blank chosen; in the box there is where no chat can open.
 * @param {string} words */
function houSay(words) {
  if (narrow()) setPane('chat');
  if (!newChatSaying(words, true)) {
    var here = handyBox();
    if (!here) return;
    var had = here.value.replace(/\s+$/, '');
    warmPut(here, had.length, here.value.length, (had ? '\n\n' : '') + words);
    growInput();
  }
  var tries = 0;
  var pick = function () {
    var box = handyBox();
    if (!box) return;
    if (box.value.indexOf(words) < 0) { if (tries++ < 25) window.setTimeout(pick, 120); return; }
    // The words are put in the box without a key pressed: the lines over it are told.
    box.dispatchEvent(new Event('input', { bubbles: true }));
    box.focus();
    var first = exaBoxBlanks(box.value)[0];
    if (first) box.setSelectionRange(first.from, first.to);
    else box.setSelectionRange(box.value.length, box.value.length);
  };
  window.setTimeout(pick, 120);
}

/* --- Connections: conn_plain, conn_state, conn_ready, conn_help --- */

var HOU_WARN = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4 2.5 20h19zM12 10v4M12 17h.01"/></svg>';
var HOU_CONN = { at: 0, asking: false, is: /** @type {Record<string, {kind: string, words: string}>} */ ({}) };

/** The section of Connections that shows now, or ''. */
function houSection() {
  var s = /** @type {HTMLElement | null} */ (document.querySelector('#settingsView .settings-section:not([hidden])'));
  var id = (s && s.dataset.section) || '';
  return s && HOUR.connections[id] && s.offsetParent ? id : '';
}

/** @param {string} id */
function houTop(id) {
  var section = document.querySelector('#settingsView .settings-section[data-section="' + id + '"]');
  if (!section) return;
  var have = section.querySelector(':scope > .hou-top'), is = HOU_CONN.is[id], about = HOUR.connections[id];
  var kind = !is ? '' : is.kind === 'off' && about.needs && houOn('conn_help') ? 'help'
    : is.kind === 'live' && about.ask.length && houOn('conn_ready') && houKept('new.' + id) === '1' ? 'ready' : '';
  if (((have && /** @type {HTMLElement} */ (have).dataset.kind) || '') === kind) return;
  if (have) have.remove();
  if (!kind) return;
  var name = houName(id), top = el('div', 'hou-top');
  top.dataset.kind = kind;
  if (kind === 'help') {
    var go = /** @type {HTMLButtonElement} */ (el('button', 'ctl small hou-help', 'Take me through it in a chat'));
    go.type = 'button';
    go.title = 'Writes it in a new chat, for you to send';
    go.addEventListener('click', function () {
      houUsed('conn_help', 'opened', id);
      houSay(houSteps(id, name));
    });
    top.appendChild(go);
  } else {
    top.setAttribute('role', 'status');
    top.appendChild(el('p', null, 'Try it:'));
    about.ask.forEach(function (words) {
      var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small hou-try', words));
      b.type = 'button';
      b.title = 'Writes it in a new chat, for you to send';
      b.addEventListener('click', function () {
        houKept('new.' + id, '');
        top.remove();
        houUsed('conn_ready', 'tried', id);
        houSay(words);
      });
      top.appendChild(b);
    });
    houUsed('conn_ready', 'shown', id);
  }
  section.insertBefore(top, section.firstChild);
}

/** @param {string} id */
function houName(id) {
  var n = document.querySelector('.anatomy-menu .anatomy-item[data-section="' + id + '"] .anatomy-name');
  return (n && n.textContent) || id;
}

/** The request to be taken through a connection, with the steps its page gives, so none is made up.
 * @param {string} id @param {string} name */
function houSteps(id, name) {
  var section = document.querySelector('#settingsView .settings-section[data-section="' + id + '"]'), left = 1200;
  /** @type {string[]} */
  var steps = [];
  var list = section && Array.prototype.filter.call(section.querySelectorAll('ol'), function (/** @type {HTMLElement} */ o) { return o.offsetParent && o.children.length > 1; })[0];
  if (list) Array.prototype.forEach.call(list.children, function (/** @type {HTMLElement} */ li) {
    var words = String(li.innerText || '').replace(/^\s*\d+\s*\n/, '').replace(/\s+/g, ' ').replace(/\bhere\b/g, 'on that page').trim();
    left -= words.length;
    if (words && left > 0) steps.push((steps.length + 1) + '. ' + words);
  });
  return 'Help me connect ' + name + '. I am on Settings, Connections, ' + name
    + '. Take me through it one step at a time, and wait for me after each one. If a word is not everyday, say what it means. Keys and passwords I type on that page, never here.'
    + (steps.length ? '\n\nThe steps on that page:\n' + steps.join('\n') : '');
}

function houRows() {
  document.querySelectorAll('.anatomy-menu[data-group="connections"] .anatomy-item').forEach(function (n) {
    var row = /** @type {HTMLElement} */ (n), about = HOUR.connections[row.dataset.section || ''], is = HOU_CONN.is[row.dataset.section || ''];
    if (!about) return;
    var says = row.querySelector('.anatomy-about');
    if (houOn('conn_plain') && says && says.textContent !== about.does) says.textContent = about.does;
    if (!houOn('conn_state') || !is || is.kind === 'unknown' || (is.kind === 'off' && !about.needs)) return;
    var words = is.kind === 'off' ? about.needs : is.words, had = /** @type {HTMLElement | null} */ (row.querySelector('.hou-is'));
    if (had && had.textContent === words && had.dataset.kind === is.kind) return;
    if (had) had.remove();
    var line = el('span', 'hou-is');
    line.dataset.kind = is.kind;
    if (is.kind === 'attention') line.innerHTML = HOU_WARN;
    line.appendChild(el('span', null, words));
    row.appendChild(line);
  });
}

/** How each connection stands, asked again no more often than every few seconds. */
function houAsk() {
  if (HOU_CONN.asking || Date.now() - HOU_CONN.at < 4000) return;
  HOU_CONN.asking = true;
  gentleFetch('/api/first-hour/connections', { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (got) {
      HOU_CONN.asking = false;
      HOU_CONN.at = Date.now();
      if (!got || !got.connections) return;
      HOU_CONN.is = got.connections;
      Object.keys(HOU_CONN.is).forEach(function (id) {
        var kind = HOU_CONN.is[id].kind, was = houKept('conn.' + id);
        if (kind !== 'live' && kind !== 'off') return;
        // Only one this browser saw not connected is new: a connection of long ago is never pointed out.
        if (kind === 'live' && was === 'off') houKept('new.' + id, '1');
        if (was !== kind) houKept('conn.' + id, kind);
      });
      houRows();
      if (houSection()) houTop(houSection());
    })
    .catch(function () { HOU_CONN.asking = false; HOU_CONN.at = Date.now(); });
}

if ((houOn('conn_plain') || houOn('conn_state') || houOn('conn_ready') || houOn('conn_help')) && $('settingsView')) (function () {
  var asks = houOn('conn_state') || houOn('conn_ready') || houOn('conn_help'), timer = 0;
  houRows();
  var look = function () {
    var menu = /** @type {HTMLElement | null} */ (document.querySelector('.anatomy-menu[data-group="connections"]')), id = houSection();
    if (!id && !(menu && menu.offsetParent)) return;
    houRows();
    if (id) houTop(id);
    if (asks) houAsk();
  };
  new MutationObserver(function () { window.clearTimeout(timer); timer = window.setTimeout(look, 60); })
    .observe($('settingsView'), { attributes: true, attributeFilter: ['hidden'], subtree: true });
  // A connection being made on its own page is noticed there, and on coming back from the other site.
  window.addEventListener('focus', look);
  window.setInterval(function () {
    var id = document.visibilityState === 'visible' ? houSection() : '';
    if (id && (HOU_CONN.is[id] || {}).kind === 'off') look();
  }, 8000);
  window.setTimeout(look, 300);
  document.addEventListener('click', function (e) {
    var row = e.target instanceof Element ? /** @type {HTMLElement | null} */ (e.target.closest('.anatomy-menu[data-group="connections"] .anatomy-item')) : null;
    if (!row) return;
    houUsed('conn_plain', 'opened', row.dataset.section || '');
    if (row.querySelector('.hou-is')) houUsed('conn_state', 'opened', row.dataset.section || '');
  });
}());

/* --- who you are: name_case, my_intro, call_me, mine_typed --- */

var HOU_SMALL = /^(?:de|da|di|del|della|van|von|der|den|la|le|bin|al|el|y|и)$/i;

/** A name typed in one size of letter, with its capitals; any other as it is. @param {string} name */
function houCase(name) {
  var letters = name.replace(/[^\p{L}]/gu, '');
  var small = letters.length > 1 && letters === letters.toLowerCase();
  // JD is somebody's initials; MARIA is a held Shift.
  if (!small && !(letters.length > 3 && letters === letters.toUpperCase())) return name;
  return name.toLowerCase().replace(/[\p{L}’']+/gu, function (w, /** @type {number} */ at) {
    if (at && HOU_SMALL.test(w)) return w;
    return w.replace(/^[\p{L}]|(?<=^[odl][’'])\p{L}/gu, function (c) { return c.toUpperCase(); });
  });
}

if (houOn('name_case')) ['profFirst', 'profLast', 'profNick'].forEach(function (id) {
  var box = /** @type {HTMLInputElement | null} */ ($(id));
  if (!box) return;
  var b = box, last = '';
  b.addEventListener('change', function () {
    var made = houCase(b.value);
    // Put back by the person: it stays as they wrote it.
    if (made === b.value || made === last) return;
    last = made;
    b.value = made;
    houUsed('name_case', 'fixed', id === 'profNick' ? 'nickname' : 'name');
  });
});

if (houOn('my_intro') && $('profSave')) (function () {
  var row = $('profSave').parentElement;
  if (!row) return;
  var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small hou-intro', 'Introduce yourself to Rouh'));
  b.type = 'button';
  b.title = 'Opens a short introduction to fill in, in a new chat';
  b.addEventListener('click', function () {
    var box = function (/** @type {string} */ id) { return String((/** @type {HTMLInputElement | null} */ ($(id)) || { value: '' }).value || '').trim(); };
    var name = box('profNick') || box('profFirst');
    houUsed('my_intro', 'opened', '');
    houSay('Here is who I am. Please remember it.\n'
      + '- My name is ' + (name || '[your name]') + '.\n- I live in [your town].\n- My work is [what you do].\n'
      + '- The people I mention most are [names, and who they are].\n- What takes too much of my time is [what you want help with].\n'
      + '- I like answers that are [short, or with every detail].\n\nThen tell me the one thing you would do for me first.');
  });
  row.appendChild(b);
}());

/** Who is asking, read once when first needed. @type {Promise<any> | null} */
var HOU_ME = null;
function houMe() {
  if (!HOU_ME) HOU_ME = gentleFetch('/api/settings/profile', { credentials: 'same-origin' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .catch(function () { HOU_ME = null; return null; });
  return HOU_ME;
}

var HOU_NOT = /^(?:a|an|the|on|when|if|at|back|later|now|today|tomorrow|tonight|by|for|after|before|from|in|to|and|or|not|is|it|this|that|your|my|again|crazy|old|asap|please|mr|mrs|ms|dr|monday|tuesday|wednesday|thursday|friday|saturday|sunday)$/i;

/** The name somebody says is theirs, or ''. @param {string} words */
function houCalled(words) {
  var m = /(?:^|[.!?\n,]\s*|\b(?:hi|hello|hey|and|please|just)[,!]?\s+)(?:my name is|you can call me|call me|i am called|i[’']m called|казвам се|наричай ме|името ми е)\s+([\p{L}][\p{L}’'-]{1,29})(\s+\p{L}+)?/iu.exec(words);
  if (!m || HOU_NOT.test(m[1])) return '';
  // "call me" is said of telephones too: only a name as a name is written, or the last word said.
  if (/call me/i.test(m[0]) && m[1][0] === m[1][0].toLowerCase() && m[2]) return '';
  return houCase(m[1]);
}

if (houOn('call_me') && handyBox() && $('composer')) (function () {
  var t = /** @type {HTMLTextAreaElement} */ (handyBox()), r = exaRow('hou-name', 'Yes');
  if (!r) return;
  var row = r, name = '';
  row.go.title = 'Keeps it as your nickname, in About You';
  $('composer').addEventListener('submit', function () {
    row.row.hidden = true;
    var got = houCalled(t.value);
    if (!got || houKept('called') === got) return;
    houMe().then(function (me) {
      if (!me || [me.nickname, me.nickname ? '' : me.first_name].some(function (n) { return String(n || '').toLowerCase() === got.toLowerCase(); })) return;
      name = got;
      houKept('called', got);
      row.says.textContent = 'Should Rouh call you ' + got + '?';
      row.row.hidden = false;
      houUsed('call_me', 'shown', '');
    });
  }, true);
  row.go.addEventListener('click', function () {
    row.go.disabled = true;
    gentleFetch('/api/settings/profile', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ nickname: name }) })
      .then(function (a) { if (!a.ok) throw new Error(String(a.status)); return a.json(); })
      .then(function () {
        HOU_ME = null;
        ownName(name);
        // The question gone is the answer, and the name at the foot of the navigation is theirs.
        row.row.hidden = true;
        houUsed('call_me', 'saved', '');
      })
      .catch(function () { row.says.textContent = 'That could not be saved. Try again in a moment.'; })
      .then(function () { row.go.disabled = false; });
  });
}());

/* --- answers: prompt_copy, code_wrap, copy_blanks, other_tongue, asks_you, timer_press, numbers_sum --- */

/** A command as it is run: without the sign before it, and without what the example shows it answering.
 * @param {Element} b the Copy pressed @param {string} text */
function houCommand(b, text) {
  var box = /** @type {HTMLElement | null} */ (b.closest('.code-box')), lang = (box && box.dataset.lang) || '';
  if (!houOn('prompt_copy') || !box || (lang && !/^(?:sh|bash|shell|zsh|console|terminal|text|txt|shell-session)$/i.test(lang))) return text;
  var lines = text.split('\n'), going = false;
  if (!/^\s*\$ \S/.test(lines[0]) && !lines.some(function (l) { return /^\$ \S/.test(l); })) return text;
  var out = lines.filter(function (l) {
    var is = /^\s*\$ \S/.test(l) || going;
    going = is && /\\$/.test(l);
    return is;
  }).map(function (l) { return l.replace(/^\s*\$ /, ''); }).join('\n');
  if (!out) return text;
  houUsed('prompt_copy', 'copied', '');
  return out;
}

/** The blanks still empty in what was just copied from an answer. @param {Element} b @param {string} text */
function houBlanks(b, text) {
  if (!houOn('copy_blanks') || !b.closest('.turn.assistant') || (b.closest('.code-box') && !b.closest('.smo-words'))) return;
  /** @type {string[]} */
  var names = [];
  exaBoxBlanks(text).forEach(function (x) { if (names.indexOf(x.name) < 0) names.push(x.name); });
  if (!names.length) return;
  notify('Copied with ' + (names.length === 1 ? 'a blank' : 'blanks') + ' to fill: ' + names.slice(0, 4).join(', ') + (names.length > 4 ? ' and more' : '') + '.', { tone: 'warning', now: true });
  houUsed('copy_blanks', 'seen', String(names.length));
}

var HOU_TONGUES = /** @type {Record<string, RegExp>} */ ({
  English: /(?<!\p{L})(?:the|and|is|are|you|your|to|of|that|this|with|for|what|how|can|have|my|it|do|in|at|on|not)(?!\p{L})/giu,
  German: /(?<!\p{L})(?:der|die|das|und|ist|nicht|ich|sie|ein|eine|mit|für|auf|wie|den|zu|von|kann|haben|wir|bitte|dem|im)(?!\p{L})/giu,
  French: /(?<!\p{L})(?:le|la|les|et|est|une|des|vous|pour|que|dans|avec|je|pas|sur|votre|mon|du|au|ce|un|en)(?!\p{L})/giu,
  Spanish: /(?<!\p{L})(?:el|la|los|las|y|es|una|que|para|con|por|usted|está|mi|del|se|como|puede|más|un|en|su)(?!\p{L})/giu,
  Italian: /(?<!\p{L})(?:il|la|gli|e|è|una|che|per|con|di|non|sono|della|mi|come|può|più|un|nel|si|le)(?!\p{L})/giu });

/** The language of some words, or '' where they are too few or too mixed to say. @param {string} words */
function houTongue(words) {
  var letters = (words.match(/\p{L}/gu) || []).length, cyr = (words.match(/\p{Script=Cyrillic}/gu) || []).length;
  if (letters < 14) return '';
  if (cyr / letters > 0.7) return /[ыэё]/i.test(words) ? 'Russian' : 'Bulgarian';
  if (cyr / letters > 0.15) return '';
  var best = '', most = 0, next = 0, all = (words.match(/\p{L}+/gu) || []).length;
  Object.keys(HOU_TONGUES).forEach(function (name) {
    var n = (words.match(HOU_TONGUES[name]) || []).length;
    if (n > most) { next = most; most = n; best = name; } else if (n > next) next = n;
  });
  return most >= 2 && most / all > 0.15 && most > next * 1.5 ? best : '';
}

/** @param {Element} turn @param {string} asked */
function houOther(turn, asked) {
  // Words to be put in another language, or a text pasted to be read, are answered as they were meant.
  if (!asked || asked.length > 500 || /translat|превед|преведи|übersetz|tradu|\bin (?:english|german|french|spanish|italian|bulgarian|russian)\b|english|german|deutsch|french|spanish|italian|bulgarian|russian|език|на (?:английски|български|немски|руски)/i.test(asked)) return;
  var said = answerBodies(turn).map(exaWords).join(' '), mine = houTongue(asked), theirs = houTongue(said.slice(0, 1500));
  if (!mine || !theirs || mine === theirs || said.length < 60) return;
  var line = houLine(turn, 'other_tongue', 'Ask for it in ' + mine, function () {
    houPut('Say that again in ' + mine + ', and answer me in ' + mine + ' from now on.');
    houUsed('other_tongue', 'asked', theirs);
  });
  if (line) houSeen(line, 'other_tongue', 'seen');
}

/** Words added to what is in the message box. @param {string} words */
function houPut(words) {
  var box = handyBox();
  if (!box) return;
  var had = box.value.replace(/\s+$/, '');
  if (had.indexOf(words) < 0) warmPut(box, had.length, box.value.length, (had ? '\n' : '') + words);
  box.focus();
  growInput();
}

/** A line under the last answer with one press, gone from sight once it is answered.
 * @param {Element} turn @param {string} name @param {string} press @param {() => void} run */
function houLine(turn, name, press, run) {
  var bodies = answerBodies(turn), at = bodies[bodies.length - 1];
  if (!at || turn.querySelector('.hou-line[data-hou="' + name + '"]')) return null;
  var p = el('p', 'hou-line');
  p.dataset.hou = name;
  var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small hou-' + name, press));
  b.type = 'button';
  b.title = 'Writes it in your message box, for you to send';
  b.addEventListener('click', function () { p.hidden = true; run(); });
  p.appendChild(b);
  at.after(p);
  return p;
}

/** The questions an answer ends with, asked of the person. @param {Element} body @returns {string[]} */
function houQuestions(body) {
  var block = body.querySelector(':scope > .b-text') || body;
  if (body.querySelector('.tap-choices')) return [];
  var kids = Array.prototype.filter.call(block.children, function (/** @type {Element} */ k) { return !k.matches('.exa-check, .hou-line, hr'); });
  // They come last: what is asked in the middle is the answer's own.
  var end = kids.slice(-3).filter(function (/** @type {Element} */ k) { return k.matches('p, ul, ol') && !k.closest('blockquote'); });
  /** @type {string[]} */
  var out = [];
  end.forEach(function (/** @type {Element} */ k) {
    var parts = k.matches('p') ? [k] : Array.prototype.slice.call(k.children);
    parts.forEach(function (/** @type {Element} */ n) {
      (exaWords(n).match(/[^.!?]+(?:\.\d[^.!?]*)*[.!?]+|[^.!?]+$/g) || []).forEach(function (s) {
        var q = s.trim();
        if (/\?$/.test(q) && q.split(' ').length > 2 && q.length < 180 && out.indexOf(q) < 0) out.push(q);
      });
    });
  });
  return out;
}

var HOU_LONG = /(?<![\d.,:\p{L}])(\d{1,3})(?:\s?(?:-|–|to|до)\s?\d{1,3})?[\s-]?(seconds?|secs?|minutes?|mins?|hours?|hrs?|секунди|минути|мин|часа?)(?![\p{L}\d])(?:\s(?:and\s)?(\d{1,2})[\s-]?(?:minutes?|mins?|минути|мин)(?!\p{L}))?/giu;
var HOU_DO = /(?<!\p{L})(?:bake|boil|simmer|cook|fry|roast|grill|rest|chill|soak|steep|leave|wait|let|stir|knead|whisk|hold|stretch|rise|cool|heat|marinate|microwave|steam|proof|freeze|dry|set|breathe|plank|focus|write|work|meditate|печи|пече|вари|свари|задуши|остави|изчакай|запържи|почивай|бъркай|охлади)\p{L}*/iu;

/** @param {Element} at */
function houTimes(at) {
  smoTexts(at, SMO_SKIP + ', .hou-time, .exa-check, .hou-line, h1, h2, h3, h4, th, blockquote', /\d/).forEach(function (text) {
    var line = text.parentElement && text.parentElement.closest('li, p, td');
    if (!line || !line.closest('ol, ul, p, td') || !HOU_DO.test(line.textContent || '')) return;
    var data = text.data, last = 0, m, frag = document.createDocumentFragment();
    HOU_LONG.lastIndex = 0;
    while ((m = HOU_LONG.exec(data))) {
      var before = data.slice(0, m.index), after = data.slice(m.index + m[0].length);
      if (/(?:\b(?:in|within|every|ago|per|last|under|total(?: of)?|takes?|serves)|общо)\s*:?\s*$/i.test(before) || /^\s*(?:ago|away|drive|walk|flight|later|per|each way|before|early|late|total)\b/i.test(after)) continue;
      var unit = /^(?:h|час)/i.test(m[2]) ? 3600 : /^(?:m|мин)/i.test(m[2]) ? 60 : 1, secs = Number(m[1]) * unit + Number(m[3] || 0) * 60;
      if (secs < 5 || secs > 6 * 3600) continue;
      var b = el('span', 'hou-time', m[0]);
      b.setAttribute('role', 'button');
      b.tabIndex = 0;
      b.dataset.secs = String(secs);
      b.dataset.what = houWhat(line, m[0]);
      b.title = 'Start a timer';
      b.setAttribute('aria-label', 'Start a timer: ' + m[0]);
      frag.append(document.createTextNode(data.slice(last, m.index)), b);
      last = m.index + m[0].length;
    }
    if (!last) return;
    frag.appendChild(document.createTextNode(data.slice(last)));
    text.replaceWith(frag);
  });
}

/** What a time is for: the few words that lead to it. @param {Element} line @param {string} time */
function houWhat(line, time) {
  var words = exaWords(line), at = words.indexOf(time);
  var said = words.slice(0, at < 0 ? 40 : at).split(/[.:;!?]\s/).pop() || '';
  said = said.replace(/[\s,(]*(?:for|about|around|another|at least|за|около)?\s*(?:about|around|another|at least|около)?[\s,(]*$/i, '').trim();
  if (said.length > 34) said = said.slice(0, 34).replace(/\s+\S*$/, '') + '…';
  return said || time;
}

/** @type {{what: string, end: number, left: number, first?: boolean}[]} left in seconds while paused, else 0; first is this browser's first one */
var HOU_TIMERS = [];
var HOU_SOUND = /** @type {AudioContext | null} */ (null);

function houTimersKeep() { try { window.sessionStorage.setItem('rouh.hou.timers', JSON.stringify(HOU_TIMERS)); } catch (err) { /* it runs all the same */ } }

function houRing() {
  var c = HOU_SOUND;
  if (!c) return;
  [0, 0.35, 0.7, 1.6, 1.95, 2.3].forEach(function (at) {
    var o = c.createOscillator(), g = c.createGain(), t = c.currentTime + at;
    o.frequency.value = 880;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.25, t + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.28);
    o.connect(g).connect(c.destination);
    o.start(t);
    o.stop(t + 0.3);
  });
}

/** @param {number} s */
function houClock(s) {
  var h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, two = function (/** @type {number} */ n) { return String(n).padStart(2, '0'); };
  return (h ? h + ':' + two(m) : String(m)) + ':' + two(s % 60);
}

/** The timers over the message box, drawn again when one is started, paused or stopped. */
function houTimersDraw() {
  var form = $('composer'), inBox = $('composerBox');
  if (!form || !inBox) return;
  document.querySelectorAll('.hou-timer').forEach(function (n) { n.remove(); });
  HOU_TIMERS.forEach(function (x) {
    var row = el('div', 'page-about kind-before warm-paste smo-sum hou-timer'), says = el('p'), time = el('b', 'hou-left'), hold = /** @type {HTMLButtonElement} */ (el('button', 'ctl small hou-hold')), stop = /** @type {HTMLButtonElement} */ (el('button', 'ctl small hou-stop'));
    /** @type {any} */ (row).__timer = x;
    says.append(time, el('span', null, ' ' + x.what + (x.first ? '. It rings while this page is open.' : '')));
    hold.type = stop.type = 'button';
    hold.addEventListener('click', function () {
      var now_ = Date.now();
      if (x.left) { x.end = now_ + x.left * 1000; x.left = 0; } else x.left = Math.max(1, Math.ceil((x.end - now_) / 1000));
      houTimersKeep();
      houTimersTick();
    });
    stop.addEventListener('click', function () {
      HOU_TIMERS = HOU_TIMERS.filter(function (y) { return y !== x; });
      houTimersKeep();
      row.remove();
    });
    row.append(says, hold, stop);
    form.insertBefore(row, inBox);
  });
  houTimersTick();
}

/** A phone's screen stays on while a timer runs: one that sleeps cannot ring. @type {any} */
var HOU_AWAKE = null;
function houAwake() {
  var lock = /** @type {any} */ (navigator).wakeLock, want = HOU_TIMERS.some(function (x) { return !x.left && x.end > Date.now(); });
  if (want && !HOU_AWAKE && lock && document.visibilityState === 'visible') {
    HOU_AWAKE = {};
    lock.request('screen').then(function (/** @type {any} */ got) {
      HOU_AWAKE = got;
      got.addEventListener('release', function () { HOU_AWAKE = null; });
    }).catch(function () { /* a low battery refuses it: asked again when another timer starts */ });
  } else if (!want && HOU_AWAKE) {
    if (HOU_AWAKE.release) HOU_AWAKE.release().catch(function () {});
    HOU_AWAKE = null;
  }
}

function houTimersTick() {
  houAwake();
  document.querySelectorAll('.hou-timer').forEach(function (n) {
    var x = /** @type {any} */ (n).__timer, left = x.left || Math.ceil((x.end - Date.now()) / 1000), over = left <= 0;
    var time = /** @type {HTMLElement} */ (n.querySelector('.hou-left')), hold = /** @type {HTMLButtonElement} */ (n.querySelector('.hou-hold')), stop = /** @type {HTMLButtonElement} */ (n.querySelector('.hou-stop'));
    var words = over ? 'Time is up:' : houClock(left);
    if (time.textContent !== words) time.textContent = words;
    if (over && !x.rang) {
      x.rang = true;
      n.classList.add('over');
      if (time.nextSibling) time.nextSibling.textContent = ' ' + x.what;
      // Said aloud by a screen reader once, at the end, and never every second.
      n.setAttribute('role', 'alert');
      houTimersKeep();
      houRing();
    }
    hold.hidden = over;
    var says = x.left ? 'Go on' : 'Pause', ends = over ? 'Done' : 'Stop';
    if (hold.textContent !== says) hold.textContent = says;
    if (stop.textContent !== ends) stop.textContent = ends;
  });
}

/** @param {HTMLElement} b */
function houTimer(b) {
  var Sound = window.AudioContext || /** @type {any} */ (window).webkitAudioContext;
  // Made in the press, the only moment a browser lets a page have sound.
  try { if (!HOU_SOUND && Sound) HOU_SOUND = new Sound(); if (HOU_SOUND) HOU_SOUND.resume(); } catch (err) { HOU_SOUND = null; }
  var what = b.dataset.what || '', secs = Number(b.dataset.secs);
  if (HOU_TIMERS.some(function (x) { return x.what === what && (x.left || x.end > Date.now()); })) return;
  HOU_TIMERS = HOU_TIMERS.filter(function (x) { return x.left || x.end > Date.now(); }).slice(-2);
  HOU_TIMERS.push({ what: what, end: Date.now() + secs * 1000, left: 0, first: !houKept('timed') });
  houKept('timed', '1');
  houTimersKeep();
  houTimersDraw();
  houUsed('timer_press', 'started', secs + ' seconds');
}

if (houOn('timer_press') && $('composer')) (function () {
  try {
    var kept = JSON.parse(window.sessionStorage.getItem('rouh.hou.timers') || '[]');
    // One that ended while the page was away is said for ten minutes.
    HOU_TIMERS = (Array.isArray(kept) ? kept : []).filter(function (x) { return x && x.what && (x.left || x.end > Date.now() - 600000); });
  } catch (err) { HOU_TIMERS = []; }
  if (HOU_TIMERS.length) houTimersDraw();
  window.setInterval(function () { if (HOU_TIMERS.length || HOU_AWAKE) houTimersTick(); }, 500);
  document.addEventListener('click', function (e) {
    var b = e.target instanceof Element ? /** @type {HTMLElement | null} */ (e.target.closest('.hou-time')) : null;
    if (b) houTimer(b);
  });
  document.addEventListener('keydown', function (e) {
    var b = e.target instanceof HTMLElement && e.target.matches('.hou-time') ? e.target : null;
    if (b && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); houTimer(b); }
  });
}());

/** The numbers of a selection, all of one kind, or null. @param {string} words */
function houNumbers(words) {
  /** @type {number[]} */
  var got = [];
  var unit = '', pre = '', bad = false, places = 0;
  words.split(/[\n\t]+/).forEach(function (cell) {
    var c = cell.trim();
    if (!/\d/.test(c)) return;
    var all = c.match(/\d[\d.,\u00a0\u202f ]*/g) || [];
    var m = /^(?:[^\d€$£]*?[\s:])?([€$£]?)\s?([-−]?\d[\d.,\u00a0\u202f ]*)\s?([%€$£]|\p{L}{1,8}\.?)?$/u.exec(c);
    // A date, a time or a number inside a sentence is not one to add up.
    if (all.length !== 1 || !m || /^(?:19|20)\d\d$/.test(m[2].trim()) || /\d:\d/.test(c)) { bad = true; return; }
    var n = houNumber(m[2]), u = m[3] || '';
    if (n == null || (got.length && (u !== unit || m[1] !== pre))) { bad = true; return; }
    unit = u;
    pre = m[1];
    places = Math.max(places, (/[.,](\d{1,2})$/.exec(m[2].trim()) || ['', ''])[1].length);
    got.push(n);
  });
  if (bad || got.length < 2 || unit === '%') return null;
  var total = got.reduce(function (a, b) { return a + b; }, 0), of = got.length;
  var say = function (/** @type {number} */ n, /** @type {number} */ p) { return pre + n.toLocaleString('en', { minimumFractionDigits: p === places ? p : 0, maximumFractionDigits: p }) + (unit ? (/[€$£]/.test(unit) ? '' : ' ') + unit : ''); };
  return { total: say(total, places), average: say(total / of, Math.max(places, 1)), many: of };
}

/** 1,234.50 and 1.234,50 and 1 234 are read alike. @param {string} s @returns {number | null} */
function houNumber(s) {
  var c = s.replace(/[\s\u00a0\u202f]/g, '').replace('−', '-'), dot = c.lastIndexOf('.'), comma = c.lastIndexOf(',');
  if (dot >= 0 && comma >= 0) c = dot > comma ? c.replace(/,/g, '') : c.replace(/\./g, '').replace(',', '.');
  else if (comma >= 0) c = /^-?\d{1,3}(?:,\d{3})+$/.test(c) ? c.replace(/,/g, '') : c.replace(',', '.');
  else if (/^-?\d{1,3}(?:\.\d{3}){2,}$/.test(c)) c = c.replace(/\./g, '');
  var n = Number(c);
  return Number.isFinite(n) ? n : null;
}

if (houOn('numbers_sum')) (function () {
  var b = /** @type {HTMLButtonElement} */ (el('button', 'select-ask hou-sum')), timer = 0, total = '', told = '';
  b.type = 'button';
  b.hidden = true;
  b.title = 'Copy the total';
  b.addEventListener('mousedown', function (e) { e.preventDefault(); });
  b.addEventListener('click', function () {
    var words = total;
    copyText(words).then(function () { b.textContent = 'Copied ' + words; houUsed('numbers_sum', 'copied', ''); })
      .catch(function (/** @type {Error} */ err) { notify(err.message, { tone: 'error' }); });
  });
  document.body.appendChild(b);
  var hide = function () { b.hidden = true; };
  var look = function () {
    var sel = window.getSelection(), body = sel && !sel.isCollapsed ? quoteBodyOf(sel.anchorNode) : null;
    if (!sel || !body || quoteBodyOf(sel.focusNode) !== body) { hide(); return; }
    var words = String(sel.toString()), got = words.length < 4000 ? houNumbers(words) : null;
    if (!got) { hide(); return; }
    var rect = sel.getRangeAt(0).getBoundingClientRect();
    total = got.total;
    b.textContent = 'Total ' + got.total + ' · Average ' + got.average;
    b.hidden = false;
    // Room is left at its right for Quote, which stands beside it.
    var w = b.offsetWidth, h = b.offsetHeight, left = Math.max(8, Math.min(rect.left + rect.width / 2 - w / 2, window.innerWidth - w - 112));
    b.style.left = Math.round(left) + 'px';
    b.style.top = Math.round(Math.max(8, rect.bottom + 8 + h > window.innerHeight - 8 ? rect.top - h - 8 : rect.bottom + 8)) + 'px';
    if (told !== words) { told = words; houUsed('numbers_sum', 'shown', got.many + ' numbers'); }
  };
  // Before Quote looks, which finds its own place beside this.
  document.addEventListener('selectionchange', function () { window.clearTimeout(timer); timer = window.setTimeout(look, 220); });
  window.addEventListener('scroll', hide, true);
  window.addEventListener('resize', hide);
}());

/** @type {WeakSet<Element>} */
var HOU_DONE = new WeakSet();

function houDress() {
  var all = answersDone(), last = all[all.length - 1];
  all.forEach(function (turn) {
    var fresh = false, bodies = answerBodies(turn);
    bodies.forEach(function (body) {
      var at = body.querySelector(':scope > .b-text') || body;
      if (HOU_DONE.has(at) || !at.textContent) return;
      HOU_DONE.add(at);
      fresh = true;
      if (houOn('timer_press')) houTimes(at);
    });
    if (houOn('code_wrap')) turn.querySelectorAll('.code-box:not(.smo-words) > pre:not(.hou-wrap)').forEach(function (n) {
      var pre = /** @type {HTMLElement} */ (n), words = String(pre.textContent || '').replace(/\n+$/, '');
      if (!pre.clientWidth || pre.scrollWidth <= pre.clientWidth + 1 || words.split('\n').length > 3) return;
      pre.classList.add('hou-wrap');
      houSeen(pre, 'code_wrap', 'read');
    });
    if (!fresh || turn !== last) return;
    var next = turn.nextElementSibling;
    while (next && !next.classList.contains('user')) next = next.nextElementSibling;
    if (next) return;
    var asked = exaAsked(turn);
    if (houOn('other_tongue')) houOther(turn, asked);
    if (houOn('asks_you') && bodies.length) {
      var qs = houQuestions(bodies[bodies.length - 1]).filter(function (q) { return asked.indexOf(q) < 0; });
      // Questions somebody asked Rouh to write are not Rouh's own.
      if (qs.length > 1 && qs.length < 9 && !/question|въпрос|quiz|interview|survey/i.test(asked)) houLine(turn, 'asks_you', 'Answer these questions', function () {
        houPut(qs.map(function (q, i) { return (i + 1) + '. ' + q + '\n[answer]'; }).join('\n'));
        var box = handyBox(), first = box && exaBoxBlanks(box.value)[0];
        if (box && first) { box.setSelectionRange(first.from, first.to); box.scrollTop = 0; }
        houUsed('asks_you', 'opened', qs.length + ' questions');
      });
    }
  });
}

if (HOUR.on.length && $('transcript')) (function () {
  var timer = 0;
  // After the nights before, whose lines these stand under.
  new MutationObserver(function () { window.clearTimeout(timer); timer = window.setTimeout(houDress, 1400); })
    .observe(/** @type {HTMLElement} */ ($('transcript')), { childList: true, subtree: true });
  window.setTimeout(houDress, 1700);
}());

if (houOn('pill_words')) document.addEventListener('click', function (e) {
  var strip = e.target instanceof Element ? e.target.closest('#readingStrip') : null, short = strip && $('readingStripShort');
  if (short && short.offsetParent && /^Reads /.test(short.textContent || '')) houUsed('pill_words', 'opened', '');
}, true);

/* --- in the message box: begin_again, time_typed, emoji_typed, mine_typed, fence_enter --- */

/** A line over the box for what the typed words come to; Tab, or a press, writes it.
 * @param {string} name @param {string} press @param {(before: string, after: string) => {says: string, write: string, over?: number} | null} read over: how many typed characters it takes the place of
 * @param {(name: string, event: string, detail: string) => void} [used] who counts it: `houUsed` */
function houTyped(name, press, read, used) {
  var box = handyBox(), form = $('composer'), r = box && form ? exaRow('hou-' + name, press) : null;
  if (!box || !form || !r) return;
  var t = box, row = r, got = /** @type {ReturnType<typeof read>} */ (null);
  var look = function () {
    var at = t.selectionStart;
    got = at === t.selectionEnd && at ? read(t.value.slice(0, at), t.value.slice(at)) : null;
    // One line at a time over the box: the one that is there already keeps Tab.
    if (got && Array.prototype.some.call(form && form.querySelectorAll('.smo-sum:not([hidden]):not(.hou-timer):not(.exa-next)'), function (/** @type {Element} */ x) { return x !== row.row; })) got = null;
    row.row.hidden = !got;
    if (!got) return;
    row.says.textContent = '';
    row.says.append(el('b', null, got.says));
  };
  var put = function () {
    if (row.row.hidden || !got) return false;
    var at = t.selectionStart, words = got.write, over = got.over || 0;
    row.row.hidden = true;
    warmPut(t, at - over, at, words);
    growInput();
    (used || houUsed)(name, 'written', '');
    return true;
  };
  // After the lines of the nights before have said what they have to say.
  t.addEventListener('input', function () { window.setTimeout(look, 0); });
  ['keyup', 'click'].forEach(function (k) { t.addEventListener(k, function () { if (!row.row.hidden) look(); }); });
  form.addEventListener('submit', function () { row.row.hidden = true; });
  row.go.addEventListener('click', function () { put(); });
  window.addEventListener('keydown', function (e) {
    if (e.target !== t || row.row.hidden || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || e.isComposing) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); row.row.hidden = true; return; }
    if (e.key === 'Tab' && put()) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);
}

var HOU_COUNT = /** @type {Record<string, number>} */ ({ a: 1, an: 1, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, 'един': 1, 'два': 2, 'три': 3, 'четири': 4, 'пет': 5 });
var HOU_WAIT = /(?:^|[\s(,])(?:in|след)\s+(?:about\s+|около\s+)?(?:(half an hour|половин час)|(an hour and a half|час и половина)|(\d{1,3}|a|an|one|two|three|four|five|six|един|два|три|четири|пет)\s+(minutes?|mins?|hours?|hrs?|минути|мин|часа?)|(час))\s?$/i;

/** @param {string} before @param {Date} today */
function houWait(before, today) {
  var m = HOU_WAIT.exec(before.slice(-50));
  if (!m) return '';
  var mins = m[1] ? 30 : m[2] ? 90 : m[5] ? 60 : (Number(m[3]) || HOU_COUNT[m[3].toLowerCase()] || 0) * (/^(?:h|час)/i.test(m[4]) ? 60 : 1);
  if (!mins || mins > 24 * 60) return '';
  var at = new Date(today.getTime() + mins * 60000), half = /h1[12]/.test(new Intl.DateTimeFormat(undefined, { hour: 'numeric' }).resolvedOptions().hourCycle || '');
  return smoClock(at.getTime(), half) + (at.getDate() !== today.getDate() ? ' tomorrow' : '');
}

if (houOn('time_typed')) houTyped('time_typed', 'Write it in', function (before) {
  var got = houWait(before, new Date());
  return got ? { says: got, write: (/\s$/.test(before) ? '' : ' ') + '(at ' + got + ')' } : null;
});

var HOU_EMOJI = 'smile 😄 grin 😁 laugh 😂 joy 😂 wink 😉 love ❤️ heart ❤️ thanks 🙏 pray 🙏 please 🙏 thumbsup 👍 yes 👍 ok 👌 good 👍 thumbsdown 👎 no 👎 clap 👏 bravo 👏 party 🎉 tada 🎉 celebrate 🥳 fire 🔥 star ⭐ sparkles ✨ rocket 🚀 check ✅ done ✅ tick ✅ cross ❌ wrong ❌ warning ⚠️ question ❓ idea 💡 bulb 💡 eyes 👀 look 👀 think 🤔 thinking 🤔 sad 😢 cry 😭 angry 😠 surprised 😮 wow 😮 cool 😎 shrug 🤷 facepalm 🤦 wave 👋 hello 👋 hi 👋 bye 👋 hug 🤗 kiss 😘 sleep 😴 tired 😩 sick 🤒 sweat 😅 relief 😌 strong 💪 muscle 💪 handshake 🤝 deal 🤝 point 👉 up ⬆️ down ⬇️ right ➡️ left ⬅️ home 🏠 house 🏠 work 💼 money 💰 euro 💶 dollar 💵 card 💳 phone 📱 call 📞 mail ✉️ email ✉️ calendar 📅 date 📅 clock 🕐 time ⏰ alarm ⏰ pin 📌 place 📍 map 🗺️ car 🚗 bus 🚌 train 🚆 plane ✈️ flight ✈️ bike 🚲 ship 🚢 hotel 🏨 beach 🏖️ mountain ⛰️ sun ☀️ rain 🌧️ snow ❄️ cloud ☁️ storm ⛈️ hot 🥵 cold 🥶 coffee ☕ tea 🍵 beer 🍺 wine 🍷 pizza 🍕 burger 🍔 bread 🍞 salad 🥗 fruit 🍎 apple 🍎 cake 🎂 birthday 🎂 gift 🎁 christmas 🎄 tree 🌳 flower 🌸 dog 🐶 cat 🐱 bird 🐦 fish 🐟 baby 👶 family 👪 football ⚽ ball ⚽ run 🏃 gym 🏋️ music 🎵 film 🎬 camera 📷 picture 🖼️ book 📖 note 📝 pencil ✏️ file 📄 folder 📁 link 🔗 lock 🔒 key 🔑 search 🔍 chart 📈 bug 🐛 tool 🔧 robot 🤖 light 💡 bell 🔔 new 🆕 stop 🛑 hundred 💯 crown 👑 medal 🏅 trophy 🏆 flag 🚩'.split(' ');

if (houOn('emoji_typed')) houTyped('emoji_typed', 'Write it', function (before) {
  var m = /(?:^|[\s(])(:([a-z]{2,12}):?)$/i.exec(before.slice(-20));
  if (!m) return null;
  var want = m[2].toLowerCase(), at = -1;
  for (var i = 0; i < HOU_EMOJI.length && at < 0; i += 2) if (HOU_EMOJI[i] === want) at = i;
  // A word half typed is guessed from three letters on.
  for (var j = 0; j < HOU_EMOJI.length && at < 0 && want.length > 2 && !/:$/.test(m[1]); j += 2) if (HOU_EMOJI[j].indexOf(want) === 0) at = j;
  return at < 0 ? null : { says: HOU_EMOJI[at + 1] + ' ' + HOU_EMOJI[at], write: HOU_EMOJI[at + 1], over: m[1].length };
});

if (houOn('mine_typed')) (function () {
  var me = /** @type {any} */ (null), t = handyBox();
  houTyped('mine_typed', 'Write it in', function (before) {
    var m = /(?:^|[\s(,.])(?:my (e-?mail|name|company)(?: address)? is|(имейлът|името|фирмата) ми е)(:?)\s?$/iu.exec(before.slice(-50));
    if (!m) return null;
    if (!me) {
      houMe().then(function (got) { if (got && !me && t) { me = got; t.dispatchEvent(new Event('input', { bubbles: true })); } });
      return null;
    }
    var what = (m[1] || m[2]).toLowerCase();
    var is = /mail|имейл/.test(what) ? me.email : /name|името/.test(what) ? [me.first_name, me.last_name].filter(Boolean).join(' ') || me.nickname : me.card_company;
    return is ? { says: is, write: (/\s$/.test(before) ? '' : ' ') + is } : null;
  });
}());

if (houOn('begin_again') && handyBox() && $('composer')) (function () {
  var t = /** @type {HTMLTextAreaElement} */ (handyBox());
  var read = function () { try { var got = JSON.parse(houKept('said') || '[]'); return Array.isArray(got) ? got : []; } catch (err) { return []; } };
  /** @type {string[]} the newest first */
  var said = read();
  $('composer').addEventListener('submit', function () {
    var words = t.value.trim();
    // Never an incognito chat's words, nor anything that looks like a key or a password.
    if (words.length < 12 || words.length > 400 || words.indexOf('\n') >= 0 || document.body.classList.contains('chat-incognito') || keyIn(words)) return;
    said = [words].concat(read().filter(function (w) { return w !== words; })).slice(0, 80);
    houKept('said', JSON.stringify(said));
  }, true);
  houTyped('begin_again', 'Write the rest', function (before, after) {
    if (after || before.length < 6 || !/\S\s+\S/.test(before) || before.indexOf('\n') >= 0) return null;
    var low = before.toLowerCase(), hit = said.filter(function (w) { return w.length > before.length + 3 && w.toLowerCase().indexOf(low) === 0; })[0];
    if (!hit) return null;
    var rest = hit.slice(before.length);
    return { says: '…' + (rest.length > 90 ? rest.slice(0, 90).replace(/\s+\S*$/, '') + '…' : rest), write: rest };
  });
}());

if (houOn('fence_enter') && handyBox()) window.addEventListener('keydown', function (e) {
  var t = /** @type {HTMLTextAreaElement} */ (handyBox());
  if (e.target !== t || e.key !== 'Enter' || e.shiftKey || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
  var before = t.value.slice(0, t.selectionStart);
  if ((before.match(/^\s*```/gm) || []).length % 2 === 0) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  // As deep as the line before it.
  warmPut(t, t.selectionStart, t.selectionEnd, '\n' + (/(?:^|\n)([ \t]*)[^\n]*$/.exec(before) || ['', ''])[1]);
  growInput();
  houUsed('fence_enter', 'written', '');
}, true);

window.RouhHour = { command: houCommand, blanks: houBlanks,
  reads: function (/** @type {number} */ tokens) { return houOn('pill_words') ? tokens * 0.75 : 0; } };


/* ---------- Night 86: set-ups and answers a newcomer can rely on (`rouh/first_fair.py`) ----------

   Told which are on, and what each connection sees, in `#rouhFirstFair`; each use is told to the server
   (`POST /api/first-fair`). Through `window.RouhFair` app/cardblocks.js asks whether to draw links, tags and
   stars whole (link_whole, tags_drawn, stars_right). A key typed on a connection's page is only ever moved
   between that page's own boxes here: it is never sent, kept or counted. */

/** @type {{on: string[], sees: Record<string, {sees: string, does: string, ends: string, asks?: string}>, asks: boolean}} */
var FAIR = (function () {
  try {
    var node = document.getElementById('rouhFirstFair');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], sees: got.sees || {}, asks: !!got.asks };
  } catch (err) { return { on: [], sees: {}, asks: false }; }
}());

/** @param {string} name */
function faiOn(name) { return FAIR.on.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] never a key, nor any of its letters */
function faiUsed(name, event, detail) {
  if (!faiOn(name)) return;
  gentleFetch('/api/first-fair', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

window.RouhFair = { on: faiOn };

/* --- Connections: google_links, setup_ticks, conn_sees, conn_pick --- */

var FAI_GOOGLE = 'https://console.cloud.google.com/';
/** The page at Google each step is about, by the words of the step that name it. */
var FAI_PLACES = /** @type {[RegExp, string, string][]} */ ([
  [/^Create a project/, '', 'projectcreate'],
  [/^Open Google Auth Platform/, 'Google Auth Platform', 'auth/overview'],
  [/^External only/, 'Audience', 'auth/audience'],
  [/^In Clients/, 'Clients', 'auth/clients'],
  [/^Enable the Cloud Pub\/Sub API/, 'Cloud Pub/Sub API', 'flows/enableapi?apiid=pubsub.googleapis.com'],
  [/^Create a topic/, '', 'cloudpubsub/topic/list'],
  [/^Create a subscription/, '', 'cloudpubsub/subscription/list']]);
var FAI_APIS = 'flows/enableapi?apiid=' + ['gmail', 'drive', 'docs', 'sheets', 'slides', 'calendar-json'].map(function (a) { return a + '.googleapis.com'; }).join(',');

/** @param {string} words @param {string} path */
function faiPlace(words, path) {
  var a = /** @type {HTMLAnchorElement} */ (el('a', 'fai-place', words));
  a.href = FAI_GOOGLE + path;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  a.addEventListener('click', function () { faiUsed('google_links', 'opened', path.split('?')[0]); });
  return a;
}

function faiPlaces() {
  var apis = $('googleApis');
  document.querySelectorAll('#settingsView .settings-section[data-section="email"] .settings-steps > li:not([data-fai-place])').forEach(function (n) {
    var li = /** @type {HTMLElement} */ (n), says = String(li.textContent || '').replace(/\s+/g, ' ').trim();
    if (!says) return;
    li.dataset.faiPlace = '1';
    if (apis && li.contains(apis)) { li.append('. ', faiPlace('Turn on all six at once', FAI_APIS)); return; }
    FAI_PLACES.forEach(function (p) {
      if (!p[0].test(says)) return;
      var strong = Array.prototype.filter.call(li.querySelectorAll('strong'), function (/** @type {Element} */ s) { return p[1] && s.textContent === p[1]; })[0];
      if (strong) { strong.textContent = ''; strong.appendChild(faiPlace(p[1], p[2])); return; }
      // "Create a project": the step's own first words are the link.
      var text = Array.prototype.filter.call(li.childNodes, function (/** @type {Node} */ c) { return c.nodeType === 3 && /\S/.test(c.nodeValue || ''); })[0];
      var m = text && /Create a (?:project|topic|subscription)/.exec(text.nodeValue || '');
      if (!text || !m) return;
      var rest = /** @type {Text} */ (text).splitText(m.index);
      rest.nodeValue = (rest.nodeValue || '').slice(m[0].length);
      li.insertBefore(faiPlace(m[0], p[2]), rest);
    });
  });
}

/** The steps of a set-up, each with a box to tick, kept in this browser under the connection's name.
 * @param {HTMLElement} section @param {string} id */
function faiTicks(section, id) {
  section.querySelectorAll('ol.settings-steps, ol.sk-step-list, ol.tms-steps, ol.pcl-steps').forEach(function (list, /** @type {number} */ nth) {
    if (list.hasAttribute('data-fai') || list.children.length < 2) return;
    list.setAttribute('data-fai', '1');
    var key = 'fai.' + id + '.' + nth, done = houKept(key).split(',');
    Array.prototype.forEach.call(list.children, function (/** @type {HTMLElement} */ li, /** @type {number} */ i) {
      var box = el('label', 'step-tick fai-tick'), tick = /** @type {HTMLInputElement} */ (el('input'));
      tick.type = 'checkbox';
      tick.checked = done.indexOf(String(i)) >= 0;
      tick.setAttribute('aria-label', 'Step ' + (i + 1) + ' done');
      tick.addEventListener('change', function () {
        var now = houKept(key).split(',').filter(function (x) { return x && x !== String(i); });
        if (tick.checked) now.push(String(i));
        houKept(key, now.join(','));
        if (tick.checked) faiUsed('setup_ticks', 'ticked', id);
      });
      box.appendChild(tick);
      li.classList.add('fai-step');
      li.insertBefore(box, li.firstChild);
    });
  });
}

/** @param {HTMLElement} section @param {string} id */
function faiSees(section, id) {
  var is = FAIR.sees[id];
  if (!is || section.querySelector(':scope > .fai-sees')) return;
  var fold = /** @type {HTMLDetailsElement} */ (el('details', 'fai-sees')), list = el('dl');
  fold.appendChild(el('summary', null, 'What Rouh can see and do there'));
  [['Sees', is.sees], ['Does', is.does], ['To end it', is.ends]].forEach(function (r) {
    var dd = el('dd', null, r[1]);
    if (r[0] === 'Does' && is.asks) {
      var a = /** @type {HTMLAnchorElement} */ (el('a', null, 'Permissions'));
      a.href = '/anatomy/behaviour/permissions';
      dd.append(FAIR.asks ? ' It asks you before it sends. You can change that on ' : ' It does not ask you again before it sends what you asked for. You can change that on ', a, '.');
    }
    list.append(el('dt', null, r[0]), dd);
  });
  fold.appendChild(list);
  fold.addEventListener('toggle', function () { if (fold.open) faiUsed('conn_sees', 'opened', id); });
  var top = section.querySelector(':scope > .hou-top');
  if (top) top.after(fold); else section.insertBefore(fold, section.firstChild);
}

/** Asked once at the head of Connections, while nothing is connected. */
function faiPick() {
  var menu = document.querySelector('.anatomy-menu[data-group="connections"]'), have = menu && menu.querySelector('.fai-pick');
  if (!menu) return;
  var is = HOU_CONN.is, ids = Object.keys(is).filter(function (k) { return k !== 'devices'; });
  var none = ids.length > 0 && !ids.some(function (k) { return is[k].kind === 'live' || is[k].kind === 'attention'; });
  if (!none) { if (have) have.remove(); return; }
  if (have) return;
  var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small fai-pick', 'Help me choose the first one'));
  b.type = 'button';
  b.addEventListener('click', function () {
    faiUsed('conn_pick', 'opened', '');
    var rows = ids.map(function (id) {
      var about = HOUR.connections[id];
      return '- ' + houName(id) + (about && about.needs ? '. ' + about.needs : '');
    });
    houSay('None of my accounts is connected to you yet. Which one should I connect first? Ask me two short questions, about what I use every day and what takes my time. Then name one, say what it will do for me this week, and link its page.'
      + '\n\nWhat I can connect, and what each takes:\n' + rows.join('\n'));
  });
  menu.insertBefore(b, menu.firstChild);
}

if (['google_links', 'setup_ticks', 'conn_sees', 'conn_pick'].some(faiOn) && $('settingsView')) (function () {
  var timer = 0;
  var look = function () {
    var section = /** @type {HTMLElement | null} */ (document.querySelector('#settingsView .settings-section:not([hidden])'));
    var id = (section && section.offsetParent && section.dataset.section) || '';
    if (section && id) {
      if (faiOn('google_links') && id === 'email') faiPlaces();
      if (faiOn('setup_ticks')) faiTicks(section, id);
      if (faiOn('conn_sees')) faiSees(section, id);
    }
    var menu = /** @type {HTMLElement | null} */ (document.querySelector('.anatomy-menu[data-group="connections"]'));
    if (faiOn('conn_pick') && menu && menu.offsetParent) { houAsk(); faiPick(); }
  };
  new MutationObserver(function () { window.clearTimeout(timer); timer = window.setTimeout(look, 90); })
    .observe($('settingsView'), { attributes: true, attributeFilter: ['hidden'], childList: true, subtree: true });
  window.setTimeout(look, 400);
}());

/* --- the keys of a connection: token_found, wrong_box, google_json --- */

/** The boxes that take a key, what each key looks like, what it is called, and the page they share. */
var FAI_KEYS = /** @type {Record<string, {re: RegExp, name: string, page: string}>} */ ({
  tgBotToken: { re: /\b\d{6,12}:[A-Za-z0-9_-]{30,50}/, name: 'the bot token', page: 'telegram' },
  tgApiHash: { re: /\b[0-9a-f]{32}\b/i, name: 'App api_hash', page: 'telegram' },
  googleClientId: { re: /[\w-]+\.apps\.googleusercontent\.com/, name: 'the client id', page: 'google' },
  googleClientSecret: { re: /GOCSPX-[\w-]{16,}/, name: 'the client secret', page: 'google' },
  'skToken-bot': { re: /\bxoxb-[\w-]{10,}/, name: 'the bot token', page: 'slack' },
  'skToken-user': { re: /\bxoxp-[\w-]{10,}/, name: 'your own user token', page: 'slack' },
  'skToken-app': { re: /\bxapp-[\w-]{10,}/, name: 'the app-level token', page: 'slack' },
  applePassword: { re: /\b[a-z]{4}(?:-[a-z]{4}){3}\b/, name: 'the password', page: 'apple' } });

/** What of some pasted words is the key itself, for that box. @param {string} id @param {string} words */
function faiKey(id, words) {
  var own = FAI_KEYS[id], m = own && own.re.exec(words);
  if (m) return m[0];
  // No key of this box's kind: only the quotes and the spaces round it go.
  return words.trim().replace(/^["'“”`]+|["'“”`]+$/g, '').trim();
}

/** Words put in one of the settings' boxes as if typed. @param {HTMLInputElement} box @param {string} words */
function faiPut(box, words) {
  box.value = words;
  box.dispatchEvent(new Event('input', { bubbles: true }));
}

if (faiOn('token_found')) document.addEventListener('paste', function (e) {
  var box = /** @type {HTMLInputElement} */ (e.target);
  if (!(box instanceof HTMLInputElement) || !FAI_KEYS[box.id] || !e.clipboardData) return;
  var words = e.clipboardData.getData('text'), key = faiKey(box.id, words);
  if (!key || key === words) return;
  e.preventDefault();
  e.stopPropagation();
  faiPut(box, key);
  faiUsed('token_found', 'cleaned', FAI_KEYS[box.id].page);
}, true);

/** Said under a box, or taken away with no words. @param {HTMLInputElement} box @param {string} says @param {string} [press] @param {() => void} [run] */
function faiWrong(box, says, press, run) {
  var old = box.parentElement && box.parentElement.querySelector('.fai-wrong[data-for="' + box.id + '"]');
  if (old && says && /** @type {HTMLElement} */ (old).dataset.says === says) return;
  if (old) old.remove();
  if (!says) return;
  var p = el('div', 'fai-wrong');
  p.dataset.for = box.id;
  p.dataset.says = says;
  p.setAttribute('role', 'status');
  p.appendChild(el('span', null, says));
  if (press && run) {
    var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small fai-move', press));
    b.type = 'button';
    b.addEventListener('click', run);
    p.appendChild(b);
  }
  box.after(p);
  faiUsed('wrong_box', 'seen', '');
}

if (faiOn('wrong_box')) {
  document.addEventListener('input', function (e) {
    var box = /** @type {HTMLInputElement} */ (e.target);
    // Whether it is one of these boxes before whether it is on the screen, which lays the whole page out.
    if (!(box instanceof HTMLInputElement) || !(FAI_KEYS[box.id] || box.id === 'tmsSecret' || box.id === 'tgApiId')
      || !box.offsetParent) return;
    var v = box.value.trim(), own = FAI_KEYS[box.id];
    if (box.id === 'tmsSecret') {
      faiWrong(box, /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(v) ? 'This is the secret’s ID. Microsoft shows two: copy the one under Value.' : '');
      return;
    }
    if (!own && box.id !== 'tgApiId') return;
    var page = own ? own.page : 'telegram';
    var at = own && own.re.test(v) ? '' : Object.keys(FAI_KEYS).filter(function (id) {
      var m = id !== box.id && FAI_KEYS[id].page === page && FAI_KEYS[id].re.exec(v);
      return !!m && m[0] === v;
    })[0];
    var to = at ? /** @type {HTMLInputElement | null} */ ($(at)) : null;
    if (!at || !to || !to.offsetParent) { faiWrong(box, ''); return; }
    var other = to, says = 'This is ' + FAI_KEYS[at].name + '. It goes in the other box.';
    if (page === 'slack') says = 'This is ' + FAI_KEYS[at].name + '. It goes in the box that says ' + other.placeholder.slice(0, 5) + '…';
    if (other.value.trim()) { faiWrong(box, says); return; }
    faiWrong(box, 'This is ' + FAI_KEYS[at].name + '.', 'Move it to its box', function () {
      faiPut(other, v);
      faiPut(box, '');
      box.focus();
      faiUsed('wrong_box', 'moved', page);
    });
  });
  document.addEventListener('change', function (e) {
    var box = /** @type {HTMLInputElement} */ (e.target);
    if (!(box instanceof HTMLInputElement) || box.id !== 'applePassword') return;
    var v = box.value.trim();
    faiWrong(box, v && !/^[a-z]{4}(?:-?[a-z]{4}){3}$/.test(v) ? 'This does not look like the password Apple makes for an app, which is four groups of four small letters. Your Apple ID’s own password does not work here.' : '');
  });
}

if (faiOn('google_json') && $('googleClientForm') && $('googleSaveClient')) (function () {
  var save = $('googleSaveClient'), acts = save.parentElement, said = $('googleClientSaid');
  if (!acts) return;
  var file = /** @type {HTMLInputElement} */ (el('input')), b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small fai-file', 'Use Google’s file'));
  file.type = 'file';
  file.accept = '.json,application/json';
  file.hidden = true;
  file.id = 'faiGoogleFile';
  file.setAttribute('aria-label', 'The file Google gave you');
  b.type = 'button';
  b.addEventListener('click', function () { file.click(); });
  var say = function (/** @type {string} */ words) { said.textContent = words; said.hidden = !words; };
  file.addEventListener('change', function () {
    var f = file.files && file.files[0];
    if (!f) return;
    file.value = '';
    f.text().then(function (words) {
      var got = JSON.parse(words), web = got && got.web;
      if (got && got.installed) return say('This client was made as a Desktop app. At Google, make one of the type Web application, and use its file.');
      if (!web || !web.client_id || !web.client_secret) return say('This file has no client id and secret in it. At Google, open your client and press Download JSON.');
      faiPut(/** @type {HTMLInputElement} */ ($('googleClientId')), String(web.client_id));
      faiPut(/** @type {HTMLInputElement} */ ($('googleClientSecret')), String(web.client_secret));
      var back = String(($('googleRedirect') || {}).textContent || '').trim(), list = Array.isArray(web.redirect_uris) ? web.redirect_uris : [];
      say(back && list.indexOf(back) < 0 ? 'One thing is missing at Google: this client does not have Rouh’s address yet. Add the one from step 5 to its Authorised redirect URIs.' : '');
      faiUsed('google_json', 'filled', '');
      save.focus();
    }).catch(function () { say('That is not the file Google gives. It ends in .json and begins with client_secret.'); });
  });
  acts.append(b, file);
}());

/* --- answers: later_truth, from_memory, days_check, weekday_said, text_open --- */

/** A line under an answer that says what the page noticed, with a press that writes to Rouh.
 * @param {Element} turn @param {string} name @param {string} says @param {string} press @param {string} words */
function faiLine(turn, name, says, press, words) {
  var bodies = answerBodies(turn), at = bodies[bodies.length - 1];
  if (!at || turn.querySelector('.fai-line[data-fai="' + name + '"]')) return;
  var p = el('div', 'fai-line'), b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small fai-ask', press));
  p.dataset.fai = name;
  p.setAttribute('role', 'status');
  p.appendChild(el('span', null, says));
  b.type = 'button';
  b.addEventListener('click', function () {
    houPut(words);
    // The words in the box say it now.
    p.hidden = true;
    faiUsed(name, 'asked', '');
  });
  p.appendChild(b);
  at.after(p);
  houSeen(p, name, 'seen', faiUsed);
}

var FAI_LATER = new RegExp('\\b(?:I(?:[’\']ll| will| am going to|[’\']m going to)|let me)\\b[^.!?\\n]{0,70}?(?:get back to you|come back to you|(?:let you know|update you|message you|notify you|tell you)[^.!?\\n]{0,20} (?:when|once|as soon as)|in the background|have (?:it|this|that|them|everything|the [\\w ]{2,30}) ready (?:for you )?(?:in|by|shortly|soon|within)|(?:send|share|deliver)[^.!?\\n]{0,40} (?:shortly|soon|within (?:the|an|\\d)|in (?:a few|about|\\d)))'
  + '|\\bgive me (?:a few|some|about|\\d+|a couple of) (?:more )?(?:minutes|moments|hours|days)|\\bI(?:[’\']m| am) (?:now )?working on (?:it|this|that) (?:now|and will)'
  + '|(?:ще (?:ти|ви) (?:пиша|се обадя|кажа) (?:щом|когато|скоро))', 'i');
var FAI_MEMORY = /\b(?:(?:as of|since|up to|until) my (?:last|latest|most recent) (?:knowledge |training )?(?:update|training|cut-?off)|my (?:training data|knowledge|information|training)(?: cut-?off| only)?(?: is| was| goes| ends| only goes| may| might| stops)|(?:don[’']t|do not|can[’']t|cannot) (?:have (?:access to )?|access |check |browse |look up |see )(?:the )?(?:real[- ]time|live|current|up-to-date|latest|internet|web)\b)/i;

/** Whether an answer's turn used a tool or started work: then what it says of later may be true. @param {Element} turn */
function faiWorked(turn) {
  var n = /** @type {Element | null} */ (turn);
  while (n && !(n.classList.contains('user') && !n.classList.contains('steered'))) {
    if (n.classList.contains('tools') || n.querySelector('.tools, .tool, .run-card, [data-run]')) return true;
    n = n.previousElementSibling;
  }
  return false;
}

/** The words of an answer that are its own: no code, no quotation. @param {Element[]} bodies */
function faiOwn(bodies) {
  return bodies.map(function (b) {
    var c = /** @type {Element} */ (b.cloneNode(true));
    c.querySelectorAll('pre, code, blockquote, .code-box').forEach(function (x) { x.remove(); });
    return exaWords(c);
  }).join(' ');
}

var FAI_DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
var FAI_MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
var FAI_MONTH = '(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec|януари|февруари|март|април|май|юни|юли|август|септември|октомври|ноември|декември)';
var FAI_BG = ['януари', 'февруари', 'март', 'април', 'май', 'юни', 'юли', 'август', 'септември', 'октомври', 'ноември', 'декември'];

/** @param {string} word @returns {number} the month from 0, or -1 */
function faiMonth(word) {
  var w = word.toLowerCase(), bg = FAI_BG.indexOf(w);
  if (bg >= 0) return bg;
  for (var i = 0; i < 12; i++) if (FAI_MONTHS[i].toLowerCase().indexOf(w.slice(0, 3)) === 0) return i;
  return -1;
}

/** A day of a month, or null when there is no such day. @param {number} year @param {number} month @param {number} day */
function faiDay(year, month, day) {
  var d = new Date(year, month, day);
  return month >= 0 && d.getMonth() === month && d.getDate() === day ? d : null;
}

/** The days a plan is laid out by, from the first words of its parts; null where one part covers a stretch.
 * @param {Element} body @returns {{days: number[], numbers: number[]} | null} */
function faiPlan(body) {
  /** @type {number[]} */
  var days = [];
  /** @type {number[]} */
  var numbers = [];
  var stretch = false;
  body.querySelectorAll('h1, h2, h3, h4, h5, li, p, td:first-child, th').forEach(function (n) {
    if (n.closest('blockquote, pre, .fai-line') || (n.tagName === 'P' && !n.querySelector(':scope > strong:first-child'))) return;
    var strong = n.querySelector(':scope > strong:first-child'), head = exaWords(strong || n).slice(0, 60).split(/[:–—(]| - /)[0];
    if (/\b(?:to|through|till|until)\b|\b(?:week(?:day|end)s?)\b/i.test(head) || /^\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\s*[-–—]\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)/i.test(exaWords(n))) { stretch = stretch || /day|week/i.test(head); return; }
    var m = /^\s*(?:Mon|Tues?|Wed(?:nes)?|Thu(?:rs)?|Fri|Sat(?:ur)?|Sun)(?:day)?s?\b/i.test(head) ? head.match(/\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?=[a-z]*\b)/gi) || [] : [];
    m.forEach(function (w) {
      var at = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'].indexOf(w.toLowerCase());
      if (days.indexOf(at) < 0) days.push(at);
    });
    var d = /^\s*(?:Day|Ден)\s+(\d{1,2})\b/i.exec(head);
    if (d && numbers.indexOf(Number(d[1])) < 0) numbers.push(Number(d[1]));
  });
  return stretch ? null : { days: days, numbers: numbers };
}

/** What a plan leaves out, in words, or ''. @param {Element} body @param {string} asked */
function faiMissing(body, asked) {
  if (!/\b(?:week(?:ly)?|every day|each day|daily|7[- ]days?|seven[- ]days?|\d{1,2}[- ]days?|plan|schedule|timetable|itinerary)\b/i.test(asked)) return '';
  var plan = faiPlan(body);
  if (!plan) return '';
  var gone = /** @type {string[]} */ ([]);
  if (plan.numbers.length >= 3) {
    var want = /\b(\d{1,2})[- ]days?\b/i.exec(asked), top = Math.max.apply(null, plan.numbers), seven = /\bweek\b|seven[- ]day/i.test(asked) ? 7 : 0;
    var end = Math.max(top, want && Number(want[1]) <= 31 ? Number(want[1]) : seven);
    for (var i = 1; i <= end; i++) if (plan.numbers.indexOf(i) < 0) gone.push('Day ' + i);
  } else if (plan.days.length >= 4) {
    var week = /\b(?:week ?days?|working (?:days?|week)|work ?week|school (?:days?|week)|monday (?:to|through|till) friday)\b/i.test(asked) ? [1, 2, 3, 4, 5] : [1, 2, 3, 4, 5, 6, 0];
    var out = week.filter(function (d) { return plan.days.indexOf(d) < 0; });
    // A plan for the working days leaves the weekend out on purpose.
    if (out.length === 2 && out[0] === 6 && out[1] === 0) return '';
    gone = out.map(function (d) { return FAI_DAYS[d]; });
  }
  return gone.length && gone.length <= 2 ? gone.join(' and ') : '';
}

/** The first date of an answer that stands beside a weekday it does not fall on: the day it is, and the one written.
 * A date with no year is the nearest one to today. @param {string} words @param {Date} today */
function faiWeekday(words, today) {
  var day = '(Sunday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday)', tail = '(?:,?\\s+(\\d{4}))?(?!\\d)';
  var found = /** @type {{said: string, day: number, month: number, year: number}[]} */ ([]);
  var a = new RegExp('\\b' + day + ',?\\s+(?:the\\s+)?(\\d{1,2})(?:st|nd|rd|th)?\\s+(?:of\\s+)?' + FAI_MONTH + '\\b' + tail, 'gi');
  var b = new RegExp('\\b' + day + ',?\\s+' + FAI_MONTH + '\\s+(\\d{1,2})(?:st|nd|rd|th)?\\b' + tail, 'gi');
  words.replace(a, function (all, d, n, m, y) { found.push({ said: d, day: Number(n), month: faiMonth(m), year: Number(y) || 0 }); return all; });
  words.replace(b, function (all, d, m, n, y) { found.push({ said: d, day: Number(n), month: faiMonth(m), year: Number(y) || 0 }); return all; });
  var years = words.match(/\b(?:19|20)\d\d\b/g) || [];
  for (var i = 0; i < found.length; i++) {
    var f = found[i], at = f.year ? faiDay(f.year, f.month, f.day) : null;
    if (!f.year) {
      [-1, 0, 1].forEach(function (k) {
        var c = faiDay(today.getFullYear() + k, f.month, f.day);
        if (c && (!at || Math.abs(c.getTime() - today.getTime()) < Math.abs(at.getTime() - today.getTime()))) at = c;
      });
      // The answer speaks of another year: which one the date is in is not known.
      var is = at;
      if (is && years.some(function (y) { return Number(y) !== is.getFullYear(); })) continue;
    }
    if (at && FAI_DAYS[at.getDay()].toLowerCase() !== f.said.toLowerCase()) return { at: at, said: f.said };
  }
  return null;
}

/** The one drafted text message of an answer, or ''. @param {Element} body @param {string} asked */
function faiText(body, asked) {
  if (!/\b(?:(?:write|draft|word|compose|prepare|reply|answer|send|make)\b[^.!?\n]{0,60}\b(?:text(?: message)?|sms|imessage)|text (?:to|for) \S|sms)\b/i.test(asked) || /\be-?mail\b/i.test(asked)) return null;
  if (body.querySelector('.smo-mail')) return null;
  var parts = Array.prototype.filter.call(body.querySelectorAll('blockquote, .code-box > pre'), function (/** @type {Element} */ n) { return !n.parentElement?.closest('blockquote'); });
  if (parts.length !== 1) return null;
  var n = parts[0].cloneNode(true);
  n.querySelectorAll('button, .act, .ctl').forEach(function (/** @type {Element} */ x) { x.remove(); });
  var code = n.querySelector('code'), kids = code ? [code] : n.querySelectorAll('p').length ? Array.prototype.slice.call(n.querySelectorAll('p')) : [n];
  var words = kids.map(function (/** @type {Element} */ k) {
    k.querySelectorAll('br').forEach(function (x) { x.replaceWith('\n'); });
    return String(k.textContent || '').trim();
  }).join('\n').replace(/^[“"]|[”"]$/g, '').trim();
  return words && words.length <= 900 ? { words: words, after: parts[0].closest('.code-box, .smo-quote') || parts[0] } : null;
}

var FAI_DONE = new WeakSet();
var FAI_MESSAGES = /iPhone|iPad|iPod|Android|Macintosh/.test(navigator.userAgent);

function faiDress() {
  var all = answersDone(), last = all[all.length - 1];
  all.forEach(function (turn) {
    var fresh = false, bodies = answerBodies(turn);
    bodies.forEach(function (body) {
      var at = body.querySelector(':scope > .b-text') || body;
      if (FAI_DONE.has(at) || !at.textContent) return;
      FAI_DONE.add(at);
      fresh = true;
      var tag = at.querySelector('.fai-tag'), star = at.querySelector('.fai-star');
      if (tag) houSeen(tag, 'tags_drawn', 'read', faiUsed);
      if (star) houSeen(star, 'stars_right', 'read', faiUsed);
    });
    if (!fresh || !bodies.length) return;
    var asked = exaAsked(turn), body = bodies[bodies.length - 1];
    if (faiOn('text_open') && FAI_MESSAGES) {
      var text = faiText(body, asked);
      if (text && !turn.querySelector('.fai-text')) {
        var a = /** @type {HTMLAnchorElement} */ (el('a', 'ctl small fai-text', 'Open in Messages'));
        // Both signs: an iPhone reads the words after the second, Android after the first.
        a.href = 'sms:?&body=' + encodeURIComponent(text.words);
        a.addEventListener('click', function () { faiUsed('text_open', 'opened', ''); });
        text.after.after(a);
      }
    }
    var next = turn.nextElementSibling;
    while (next && !next.classList.contains('user')) next = next.nextElementSibling;
    if (turn !== last || next) return;
    var own = faiOwn(bodies), worked = faiWorked(turn);
    if (faiOn('later_truth') && !worked && FAI_LATER.test(own)) {
      faiLine(turn, 'later_truth', 'Nothing was started with this answer.', 'Do it now',
        'You said you would do this later, but nothing was started. Do it now, or tell me what you need from me first.');
    } else if (faiOn('from_memory') && !worked && FAI_MEMORY.test(own)) {
      faiLine(turn, 'from_memory', 'Rouh answered this from memory. It did not look anything up.', 'Look it up now',
        'Look this up on the web now, and tell me what is true today, with where you found it.');
    }
    if (faiOn('days_check')) {
      var gone = faiMissing(body, asked);
      if (gone) faiLine(turn, 'days_check', gone + (/ and /.test(gone) ? ' are' : ' is') + ' not in this plan.', 'Ask for ' + (/ and /.test(gone) ? 'them' : 'it'),
        gone + (/ and /.test(gone) ? ' are' : ' is') + ' missing from the plan. Add ' + (/ and /.test(gone) ? 'them' : 'it') + ', and keep the rest as it is.');
    }
    if (faiOn('weekday_said')) {
      var off = faiWeekday(own, new Date());
      if (off) {
        var date = off.at.getDate() + ' ' + FAI_MONTHS[off.at.getMonth()] + ' ' + off.at.getFullYear(), is = FAI_DAYS[off.at.getDay()];
        faiLine(turn, 'weekday_said', date + ' is a ' + is + ', not a ' + off.said + '.', 'Ask which is right',
          date + ' is a ' + is + ', not a ' + off.said + '. Which did you mean, the date or the day? Check it, and put your answer right.');
      }
    }
  });
}

if (FAIR.on.length && $('transcript')) (function () {
  var timer = 0;
  new MutationObserver(function () { window.clearTimeout(timer); timer = window.setTimeout(faiDress, 1500); })
    .observe(/** @type {HTMLElement} */ ($('transcript')), { childList: true, subtree: true });
  window.setTimeout(faiDress, 1800);
  if (faiOn('link_whole')) document.addEventListener('click', function (e) {
    var a = e.target instanceof Element ? e.target.closest('.b-text a[href*="%28"]') : null;
    if (a) faiUsed('link_whole', 'opened', '');
  });
}());

/* --- the message box: wrong_keys, caps_typed, nights_typed, age_typed, week_typed --- */

/** Three Cyrillic keyboards, each the letters on the keys of `FAI_QWERTY` in turn: Bulgarian as it sounds, the
 * Bulgarian typewriter's, and Russian. */
var FAI_QWERTY = "qwertyuiop[]asdfghjkl;'zxcvbnm,./`\\";
var FAI_BOARDS = [
  'явертъуиопшщасдфгхйкл;\'зьцжбнм,./чю',
  'чшертъуиопящасдфгхйкл;\'зжцвбнм,./ю\\',
  ',уеишщксдзц;ьяаожгтнвмчюйъэфхпрлб(„',
  'йцукенгшщзхъфывапролджэячсмитьбю.ё\\'];
var FAI_KNOWN = {
  en: ' the and is are you your to of that this with for what how can have my it do in at on not me when where who please did does show find write send give tell make about from was be all any next week today tomorrow meeting email mail day list need want will would could should there which if or but they we our hello thanks ',
  cy: ' и в на за се да не от са си по как какво кога къде кой моля ми ме ти аз мога може искам имам има дай кажи покажи напиши намери изпрати днес утре това тази ще ли но или до при със във беше колко защо здравей что я мне это с для у к из где когда кто пожалуйста можно хочу есть найди сегодня завтра мой моя все так если он она мы вы ' };

/** How many of some words are everyday ones of a language, and how many words there are.
 * @param {string} words @param {'en' | 'cy'} tongue */
function faiCount(words, tongue) {
  var all = words.toLowerCase().split(/[^\p{L}’']+/u).filter(Boolean);
  return { known: all.filter(function (w) { return FAI_KNOWN[tongue].indexOf(' ' + w + ' ') >= 0; }).length, all: all.length };
}

/** A sentence typed with the wrong keyboard on, as it was meant, or ''. @param {string} words */
function faiMeant(words) {
  var cyr = (words.match(/[Ѐ-ӿ]/g) || []).length, lat = (words.match(/[a-z]/gi) || []).length;
  if (words.length > 400 || (cyr && lat)) return '';
  var from = /** @type {'en' | 'cy'} */ (cyr ? 'cy' : 'en'), to = /** @type {'en' | 'cy'} */ (cyr ? 'en' : 'cy');
  var best = '', most = 0, own = faiCount(words, from).known;
  FAI_BOARDS.forEach(function (board, /** @type {number} */ nth) {
    // Latin letters that sound like the word are how many people write Cyrillic on purpose: left alone.
    if (!cyr && nth < 2) return;
    var a = cyr ? board : FAI_QWERTY, b = cyr ? FAI_QWERTY : board;
    var made = words.replace(/[\s\S]/g, function (c) {
      var at = a.indexOf(c.toLowerCase());
      if (at < 0) return c;
      return c !== c.toLowerCase() ? b[at].toUpperCase() : b[at];
    });
    var got = faiCount(made, to);
    if (got.all >= 3 && got.known >= 2 && got.known / got.all >= 0.4 && got.known >= 2 * own + 1 && got.known > most) { best = made; most = got.known; }
  });
  return best;
}

/** A sentence typed with Caps Lock on, as it should read, or ''. @param {string} words */
function faiCaps(words) {
  var up = (words.match(/\p{Lu}/gu) || []).length, low = (words.match(/\p{Ll}/gu) || []).length;
  if (up < 12 || words.length > 400 || words.trim().split(/\s+/).length < 3 || /[A-Z0-9]_[A-Z0-9]|```/.test(words)) return '';
  var turned = low > 0 && (words.match(/(?:^|\s)\p{Ll}\p{Lu}+/gu) || []).length > 0;
  if (low && !(turned && up > low * 2)) return '';
  // Capitals where Shift was held came out small: turning every letter over keeps names their capitals.
  if (turned) return words.replace(/\p{L}/gu, function (c) { return c === c.toUpperCase() ? c.toLowerCase() : c.toUpperCase(); });
  return words.toLowerCase().replace(/(^\s*|[.!?]\s+|\n\s*)(\p{L})/gu, function (_, a, c) { return a + c.toUpperCase(); }).replace(/\bi(?=[\s’',.!?]|$)/g, 'I');
}

/** Said in the language it is typed in. */
var FAI_CYR = /[Ѐ-ӿ]/;
var FAI_BG_DAYS = ['нд', 'пн', 'вт', 'ср', 'чт', 'пт', 'сб'];
var FAI_ON = '(?:\\s*(?:to|till|until|do|до|-|–|—)\\s*)';
var FAI_STAY = [
  new RegExp('(?<![\\d.,])(\\d{1,2})(?:st|nd|rd|th)?\\s+' + FAI_MONTH + FAI_ON + '(\\d{1,2})(?:st|nd|rd|th)?\\s+' + FAI_MONTH + '\\s?$', 'i'),
  new RegExp('(?<![\\d.,])(\\d{1,2})(?:st|nd|rd|th)?' + FAI_ON + '(\\d{1,2})(?:st|nd|rd|th)?\\s+(?:of\\s+)?' + FAI_MONTH + '\\s?$', 'i'),
  new RegExp('\\b' + FAI_MONTH + '\\s+(\\d{1,2})(?:st|nd|rd|th)?' + FAI_ON + FAI_MONTH + '\\s+(\\d{1,2})(?:st|nd|rd|th)?\\s?$', 'i'),
  new RegExp('\\b' + FAI_MONTH + '\\s+(\\d{1,2})(?:st|nd|rd|th)?' + FAI_ON + '(\\d{1,2})(?:st|nd|rd|th)?\\s?$', 'i')];

/** The nights between two dates just typed, where the sentence is of a stay, or null. @param {string} before @param {Date} today */
function faiNights(before, today) {
  var line = before.slice(-300);
  if (!/\b(?:hotel|room|apartment|airbnb|hostel|flat|villa|cabin|stay(?:ing)?|trip|holiday|vacation|travel(?:ling|ing)?|away|flights?|fly(?:ing)?|nights?|book(?:ing)?|visit(?:ing)?|rent)\b|хотел|стая|апартамент|пътува|почивка|нощувк|полет/i.test(line)) return null;
  /** @type {number[] | null} month, day, month, day */
  var got = null;
  var m = FAI_STAY[0].exec(line);
  if (m) got = [faiMonth(m[2]), Number(m[1]), faiMonth(m[4]), Number(m[3])];
  else if ((m = FAI_STAY[1].exec(line))) got = [faiMonth(m[3]), Number(m[1]), faiMonth(m[3]), Number(m[2])];
  else if ((m = FAI_STAY[2].exec(line))) got = [faiMonth(m[1]), Number(m[2]), faiMonth(m[3]), Number(m[4])];
  else if ((m = FAI_STAY[3].exec(line))) got = [faiMonth(m[1]), Number(m[2]), faiMonth(m[1]), Number(m[3])];
  if (!got) return null;
  var year = today.getFullYear(), a = faiDay(year, got[0], got[1]);
  if (a && a.getTime() < today.getTime() - 86400000) a = faiDay(++year, got[0], got[1]);
  var b = a && faiDay(year, got[2], got[3]);
  if (a && b && b.getTime() < a.getTime() && got[2] < got[0]) b = faiDay(year + 1, got[2], got[3]);
  var nights = a && b ? Math.round((b.getTime() - a.getTime()) / 86400000) : 0;
  if (!a || !b || nights < 1 || nights > 120) return null;
  if (FAI_CYR.test(line)) return nights + (nights === 1 ? ' нощувка, ' : ' нощувки, ') + FAI_BG_DAYS[a.getDay()] + ' до ' + FAI_BG_DAYS[b.getDay()];
  return nights + (nights === 1 ? ' night, ' : ' nights, ') + FAI_DAYS[a.getDay()].slice(0, 3) + ' to ' + FAI_DAYS[b.getDay()].slice(0, 3);
}

/** The age today of who was born on the date just typed, or ''. @param {string} before @param {Date} today */
function faiAge(before, today) {
  var said = before.slice(-60);
  var m = new RegExp('(?:\\bborn(?: on)?|роден[аи]?(?: на)?)\\s+(?:the\\s+)?(\\d{1,2})(?:st|nd|rd|th)?\\s+(?:of\\s+)?' + FAI_MONTH + ',?\\s+(\\d{4})\\s?$', 'i').exec(said);
  var day = m ? Number(m[1]) : 0, month = m ? faiMonth(m[2]) : -1, year = m ? Number(m[3]) : 0;
  if (!m) {
    m = new RegExp('\\bborn(?: on)?\\s+' + FAI_MONTH + '\\s+(\\d{1,2})(?:st|nd|rd|th)?,?\\s+(\\d{4})\\s?$', 'i').exec(said);
    if (m) { day = Number(m[2]); month = faiMonth(m[1]); year = Number(m[3]); }
  }
  var at = m ? faiDay(year, month, day) : null;
  if (!at || at.getTime() > today.getTime()) return '';
  var months = (today.getFullYear() - year) * 12 + today.getMonth() - month - (today.getDate() < day ? 1 : 0), years = Math.floor(months / 12);
  if (years > 120 || months < 1) return '';
  if (FAI_CYR.test(said)) return months < 24 ? months + ' мес.' : years + ' години';
  return months < 24 ? months + (months === 1 ? ' month old' : ' months old') : years + ' years old';
}

/** The dates of a week number just typed, as calendars in Europe count them; the nearest one ahead where no year is
 * given. @param {string} before @param {Date} today */
function faiWeek(before, today) {
  var m = /(?:^|[\s(,])(?:week|wk|cw|kw|седмица)\s?(\d{1,2})(?:,?\s+(20\d\d))?\s?$/i.exec(before.slice(-40));
  if (!m) return '';
  var n = Number(m[1]);
  if (n < 1 || n > 53) return '';
  var first = function (/** @type {number} */ year) {
    // Week 1 is the one with 4 January in it, and a week begins on Monday.
    var d = new Date(year, 0, 4);
    return new Date(year, 0, 4 - ((d.getDay() + 6) % 7) + (n - 1) * 7);
  };
  var year = Number(m[2]) || today.getFullYear(), a = first(year);
  if (!m[2] && a.getTime() + 7 * 86400000 < today.getTime()) a = first(++year);
  var thu = new Date(a.getFullYear(), a.getMonth(), a.getDate() + 3), b = new Date(a.getFullYear(), a.getMonth(), a.getDate() + 6);
  if (thu.getFullYear() !== year) return '';
  if (FAI_CYR.test(m[0])) return a.getDate() + (a.getMonth() === b.getMonth() ? '' : ' ' + FAI_BG[a.getMonth()]) + ' до ' + b.getDate() + ' ' + FAI_BG[b.getMonth()] + ' ' + b.getFullYear();
  return a.getDate() + (a.getMonth() === b.getMonth() ? '' : ' ' + FAI_MONTHS[a.getMonth()]) + ' to ' + b.getDate() + ' ' + FAI_MONTHS[b.getMonth()] + ' ' + b.getFullYear();
}

/** A line of its own words in brackets after what was typed. @param {string} name @param {(before: string, today: Date) => string | null} read */
function faiTyped(name, read) {
  if (faiOn(name)) houTyped(name, 'Write it in', function (before) {
    var says = read(before, new Date());
    return says ? { says: says, write: (/\s$/.test(before) ? '' : ' ') + '(' + says + ')' } : null;
  }, faiUsed);
}
faiTyped('nights_typed', faiNights);
faiTyped('age_typed', faiAge);
faiTyped('week_typed', faiWeek);

/** A whole message put right: said over the box, and written in its place. @param {string} name @param {(words: string) => string} read */
function faiWhole(name, read) {
  if (faiOn(name)) houTyped(name, 'Use this', function (before, after) {
    if (after || keyIn(before)) return null;
    var made = read(before);
    return made && made !== before ? { says: made.length > 120 ? made.slice(0, 120).replace(/\s+\S*$/, '') + '…' : made, write: made, over: before.length } : null;
  }, faiUsed);
}
faiWhole('wrong_keys', faiMeant);
faiWhole('caps_typed', faiCaps);

/* ---------- Night 87: a set-up done where it is easiest, and answers held to what was asked (`rouh/first_apt.py`) ----------

   Told which are on in `#rouhFirstApt`; each use is told to the server (`POST /api/first-apt`). Through
   `window.RouhApt` app/cardblocks.js asks how to draw tables, signs and lists (pipe_cell, entity_drawn, dot_list),
   app/subscriptions.js what a company's row says (key_says) and slackpage.js what the app may do (codes_folded).
   No model is asked. What somebody else is given goes by the person's own share sheet or clipboard, and is only the
   steps of the page: never what is in its boxes. */

/** @type {string[]} */
var APT = (function () {
  try {
    var node = document.getElementById('rouhFirstApt'), got = node ? JSON.parse(node.textContent || '{}') : {};
    return Array.isArray(got.on) ? got.on : [];
  } catch (err) { return []; }
}());

/** @param {string} name */
function aptOn(name) { return APT.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] never a name, a number or an address of anybody */
function aptUsed(name, event, detail) {
  if (!aptOn(name)) return;
  gentleFetch('/api/first-apt', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

window.RouhApt = { on: aptOn, used: aptUsed };

/* --- Connections: key_says, codes_folded, desk_first, steps_send, phone_here --- */

document.addEventListener('click', function (e) {
  var at = e.target instanceof Element ? e.target : null;
  if (!at) return;
  var row = aptOn('key_says') ? at.closest('.anatomy-item[data-section="ai"]') : null;
  if (row && /^Connected with /.test(String((row.querySelector('.hou-is') || {}).textContent || ''))) aptUsed('key_says', 'opened', '');
  var help = aptOn('codes_folded') ? at.closest('.sk-i') : null, note = help && document.getElementById(help.getAttribute('aria-controls') || '');
  if (note && !note.hidden && note.querySelector('.sk-codes')) aptUsed('codes_folded', 'read', '');
});

/** The set-ups that go back and forth to another site: who can do them where a company owns the account,
 * and what comes back from them. */
var APT_FAR = /** @type {Record<string, {who: string, back: string}>} */ ({
  email: { who: 'whoever looks after our Google accounts', back: 'the client id and the client secret' },
  slack: { who: 'somebody who may add apps to our Slack', back: 'the bot token (it begins with xoxb-) and the app-level token (it begins with xapp-)' },
  teams: { who: 'an administrator of our Microsoft 365', back: 'the Application (client) ID, the Directory (tenant) ID and the secret’s Value' } });

/** The steps of a connection as plain words, for somebody who does not have the page. What is done on the page
 * itself is left out, and nothing is read from any box. @param {string} id @param {HTMLElement} section */
function aptSteps(id, section) {
  var list = Array.prototype.filter.call(section.querySelectorAll('ol'), function (/** @type {HTMLElement} */ o) { return o.offsetParent && o.children.length > 1; })[0];
  if (!list) return '';
  /** @type {string[]} */
  var steps = [];
  /** @type {string[]} */
  var links = [];
  Array.prototype.forEach.call(list.children, function (/** @type {HTMLElement} */ li) {
    var c = /** @type {HTMLElement} */ (li.cloneNode(true));
    c.querySelectorAll('a[href^="https:"]').forEach(function (a) {
      var href = a.getAttribute('href') || '';
      if (links.join('\n').indexOf(href) < 0) links.push(String(a.textContent || '').trim() + ': ' + href);
      // A button of the page is a link here: named with the pages, under the steps.
      if (a.matches('.ctl')) a.replaceWith('. The page for it is below. ');
    });
    c.querySelectorAll('button, input, .fai-tick, .step-tick, .sk-step-n, .sk-guide, svg, [hidden]').forEach(function (x) { x.remove(); });
    c.querySelectorAll('code').forEach(function (x) { x.append(x.parentElement && x.parentElement.matches('li li') ? ': ' : ' '); });
    c.querySelectorAll('.tms-val').forEach(function (x) { x.append('. '); });
    c.querySelectorAll('p, div, li, br, .tms-perm-why, .tms-val-k').forEach(function (x) { x.append(x.matches('.tms-perm-why, .tms-val-k') ? (x.matches('.tms-val-k') ? ': ' : '; ') : ' '); });
    var words = String(c.textContent || '').replace(/\s+/g, ' ').replace(/\s+([.,;:])/g, '$1').replace(/;\s*$/, '').replace(/\.{2,}/g, '.').trim();
    if (!words || /\bpress Save\b/i.test(words)) return;
    steps.push((steps.length + 1) + '. ' + words);
  });
  if (steps.length < 2) return '';
  var far = APT_FAR[id];
  return 'Hello! Could you help me connect ' + (id === 'email' ? 'Google' : houName(id)) + ' to Rouh, the assistant I use? It needs ' + far.who + ', and takes a few minutes.'
    + '\n\n' + steps.join('\n') + (links.length ? '\n\nThe pages:\n' + links.join('\n') : '')
    + '\n\nWhat I need back: ' + far.back + '. These open the account like a password does. Please give them to me in person or through a password manager, not in a message.\n\nThank you!';
}

/** @param {HTMLElement} section @param {string} id */
function aptTop(section, id) {
  var far = APT_FAR[id], off = (HOU_CONN.is[id] || {}).kind === 'off';
  var old = section.querySelector(':scope > .apt-desk'), send = section.querySelector('.apt-send');
  if (!far || !off) { if (old) old.remove(); if (send) send.remove(); return; }
  var list = Array.prototype.some.call(section.querySelectorAll('ol'), function (/** @type {HTMLElement} */ o) { return o.offsetParent && o.children.length > 1; });
  if (!list) return;
  var top = section.querySelector(':scope > .hou-top[data-kind="help"]');
  if (aptOn('steps_send') && !send) {
    var phone = narrow() && !!navigator.share, says = phone ? 'Send the steps to somebody' : 'Copy the steps for somebody else';
    var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small apt-send', says));
    b.type = 'button';
    b.addEventListener('click', function () {
      var words = aptSteps(id, section);
      if (!words) return;
      if (phone) {
        navigator.share({ text: words }).then(function () { aptUsed('steps_send', 'sent', id); }).catch(function () {});
        return;
      }
      copyText(words).then(function () {
        // It stays said while the page is open: it is the only sign that the words are on the clipboard.
        b.textContent = 'Copied. Paste it in a message';
        aptUsed('steps_send', 'sent', id);
      }).catch(function () { notify('This browser would not copy it.', { tone: 'error' }); });
    });
    if (top) top.appendChild(b);
    else {
      var own = el('div', 'hou-top apt-top');
      own.appendChild(b);
      section.insertBefore(own, section.firstChild);
    }
  }
  if (aptOn('desk_first') && narrow() && !old) {
    var line = el('div', 'apt-desk'), text = el('span', null, 'This set-up is quicker at a computer.');
    var c = /** @type {HTMLButtonElement} */ (el('button', 'ctl small apt-copy', 'Copy this page’s address'));
    c.type = 'button';
    line.setAttribute('role', 'status');
    c.addEventListener('click', function () {
      copyText(location.origin + location.pathname).then(function () {
        text.textContent = 'Copied. Open it at your computer and sign in as you did here.';
        c.remove();
        aptUsed('desk_first', 'copied', id);
      }).catch(function () { text.textContent = 'At your computer, open ' + location.origin + location.pathname; });
    });
    line.append(text, c);
    section.insertBefore(line, section.firstChild);
    houSeen(line, 'desk_first', 'seen', aptUsed);
  }
}

/** Telegram's own page on the phone that has Telegram: a code to open it by, at a desk. */
function aptPhone() {
  var guide = $('tgBotGuide'), have = /** @type {HTMLDetailsElement | null} */ (document.querySelector('.apt-phone'));
  if (!guide) return;
  if (have) { have.hidden = !snugDesk(); return; }
  if (!snugDesk()) return;
  var fold = /** @type {HTMLDetailsElement} */ (el('details', 'fai-sees apt-phone')), inside = el('div', 'apt-phone-in');
  fold.append(el('summary', null, 'Do this on your phone instead'), inside);
  fold.addEventListener('toggle', function () {
    if (!fold.open || inside.childNodes.length) return;
    var failed = function () { inside.textContent = 'The code could not be drawn just now. Open this same page on your phone instead.'; };
    gentleFetch('/api/first-apt/phone', { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (got) {
      if (!got || !got.qr) return failed();
      var img = /** @type {HTMLImageElement} */ (el('img', 'snug-qr-pic')), words = el('div');
      img.src = got.qr;
      img.alt = 'A QR code of this page’s address';
      // An address only this computer knows cannot be opened from a phone.
      if (/^(localhost|127\.|\[::1\])/.test(location.hostname)) words.append(el('p', null, 'A phone cannot open this code: it holds this computer’s own address. Open Rouh here by the address you use elsewhere, then open this again.'));
      else words.append(el('p', null, 'BotFather gives you the token on the phone that has Telegram. Point its camera at this code to open this page there, so you can copy the token and paste it.'), el('p', 'apt-dim', 'The phone asks you to sign in to Rouh once.'));
      inside.append(img, words);
      aptUsed('phone_here', 'opened', '');
    }).catch(failed);
  });
  guide.before(fold);
}

if (['desk_first', 'steps_send', 'phone_here'].some(aptOn) && $('settingsView')) (function () {
  var timer = 0;
  var look = function () {
    var section = /** @type {HTMLElement | null} */ (document.querySelector('#settingsView .settings-section:not([hidden])'));
    var id = (section && section.offsetParent && section.dataset.section) || '';
    if (!section || !id) return;
    if (APT_FAR[id] && (aptOn('desk_first') || aptOn('steps_send'))) {
      houAsk();
      aptTop(section, id);
    }
    if (id === 'telegram' && aptOn('phone_here')) aptPhone();
  };
  var soon = function (/** @type {number} */ ms) { window.clearTimeout(timer); timer = window.setTimeout(look, ms); };
  new MutationObserver(function () { soon(120); }).observe($('settingsView'), { attributes: true, attributeFilter: ['hidden'], childList: true, subtree: true });
  window.addEventListener('resize', function () { soon(200); });
  // How each connection stands is asked over the network: looked at again once it can have come.
  document.addEventListener('click', function () { window.setTimeout(look, 900); });
  [400, 1500, 4000].forEach(function (ms) { window.setTimeout(look, ms); });
}());

/* --- answers: left_out, over_budget, slots_clash, sample_said, card_save, route_map, ready_by --- */

/** A line under an answer that says what the page noticed, with a press that writes to Rouh.
 * @param {Element} turn @param {string} name @param {string} says @param {string} press @param {string} words */
function aptLine(turn, name, says, press, words) {
  var bodies = answerBodies(turn), at = bodies[bodies.length - 1];
  if (!at || turn.querySelector('.fai-line[data-fai="' + name + '"]')) return;
  var p = el('div', 'fai-line'), b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small fai-ask apt-ask', press));
  p.dataset.fai = name;
  p.setAttribute('role', 'status');
  b.type = 'button';
  b.addEventListener('click', function () {
    houPut(words);
    p.hidden = true;
    aptUsed(name, 'asked', '');
  });
  p.append(el('span', null, says), b);
  at.after(p);
  houSeen(p, name, 'seen', aptUsed);
}

/** The lines of an answer, each part on its own, with no code; quotations stay. @param {Element[]} bodies
 * @returns {string[]} */
function aptLines(bodies) {
  /** @type {string[]} */
  var out = [];
  bodies.forEach(function (body) {
    var c = /** @type {Element} */ (body.cloneNode(true));
    c.querySelectorAll('pre, code, .code-box, button, .act, .ctl, .smo-yours, .smo-saved, .exa-check, .fai-line, .tap-choices, .cites, sup, svg, .sources-list, .card-head, .tool, .apt-ready').forEach(function (x) { x.remove(); });
    c.querySelectorAll('br').forEach(function (b) { b.replaceWith('\n'); });
    c.querySelectorAll('td, th').forEach(function (b) { b.append(' \u2002 '); });
    c.querySelectorAll('p, li, tr, h1, h2, h3, h4, h5, h6, ul, ol, table, blockquote, div').forEach(function (b) { b.before('\n'); b.append('\n'); });
    String(c.textContent || '').split('\n').forEach(function (l) {
      var s = l.replace(/[ \t\u00a0]+/g, ' ').trim();
      if (s) out.push(s);
    });
  });
  return out;
}

var APT_NAME = '\\p{Lu}[\\p{L}’\'-]+(?:\\s\\p{Lu}[\\p{L}’\'-]+){0,2}';
var APT_NAMES = new RegExp('(?<![\\p{L}.])(?:' + APT_NAME + ',\\s+){1,11}' + APT_NAME + ',?\\s+(?:and|&|и)\\s+' + APT_NAME, 'gu');
var APT_NOT = /^(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|january|february|march|april|may|june|july|august|september|october|november|december|i|the|a|please|and|then|also|for|with|breakfast|lunch|dinner|понеделник|вторник|сряда|четвъртък|петък|събота|неделя)s?$/i;

/** Whether a name is in some words, in any of its forms. @param {string} name @param {string} words lower case */
function aptHas(name, words) {
  return name.toLowerCase().split(/[\s-]+/).some(function (w, /** @type {number} */ i, all) {
    if (w.length < 3 && all.length > 1) return false;
    // A Cyrillic name takes endings; the beginning is enough.
    var stem = FAI_CYR.test(w) && w.length > 4 ? w.slice(0, -1) : w;
    return new RegExp('(?<!\\p{L})' + stem.replace(/[^\p{L}\d’']/gu, '') + (FAI_CYR.test(w) ? '' : '(?!\\p{L}{3})'), 'u').test(words);
  });
}

/** The one or two of a list of names that an answer leaves out. @param {string} asked @param {string} own @returns {string[]} */
function aptMissing(asked, own) {
  if (/\b(?:except|without|instead of|other than|but not|not including|which of|which one|choose (?:one|between)|pick (?:one|between)|compare .{0,30} or |kind of|such as|like)\b|кой от|коя от|освен|без /iu.test(asked)) return [];
  var words = own.toLowerCase(), gone = /** @type {string[]} */ ([]);
  (asked.match(APT_NAMES) || []).forEach(function (list) {
    var names = list.split(/,\s+(?:and|и)\s+|,\s+|\s+(?:and|&|и)\s+/).map(function (n) { return n.trim(); }).filter(Boolean);
    // The first word of a sentence has a capital of its own: "Ask Priya, Tom and Mei".
    if (/^(?:Ask|Tell|Invite|Email|Call|Seat|Give|Send|Help|Let|Compare|Plan|Split|Between|Include|Visit|See|Add|Put|Write)\s/.test(names[0])) names[0] = names[0].replace(/^\S+\s+/, '');
    names = names.filter(function (n, i) { return !APT_NOT.test(n) && names.indexOf(n) === i; });
    if (names.length < 3) return;
    var out = names.filter(function (n) { return !aptHas(n, words); });
    if (out.length && out.length <= 2 && names.length - out.length >= 2) gone = gone.concat(out);
  });
  return gone.length <= 2 ? gone : [];
}

var APT_SUM = '(?:([€$£]|(?:EUR|USD|GBP|BGN|euros?|dollars?|pounds?)\\s)\\s?(\\d[\\d.,\\u00a0 ]*\\d|\\d)|(\\d[\\d.,\\u00a0 ]*\\d|\\d)\\s?([€$£]|(?:EUR|USD|GBP|BGN|euros?|dollars?|pounds?|лв\\.?|лева|евро)(?!\\p{L})))';

/** @param {string} unit */
function aptUnit(unit) {
  var u = unit.trim().toLowerCase();
  return /^(?:€|eur|евро)/.test(u) ? '€' : /^(?:\$|usd|dollar)/.test(u) ? '$' : /^(?:£|gbp|pound)/.test(u) ? '£' : 'лв';
}

/** The amounts of money in some words. @param {string} words
 * @returns {{n: number, unit: string, at: number, end: number, said: string}[]} */
function aptMoney(words) {
  var re = new RegExp('(?<![\\p{L}\\d.,])' + APT_SUM, 'giu'), m, out = [];
  while ((m = re.exec(words))) {
    var n = houNumber(m[2] || m[3]);
    if (n != null) out.push({ n: n, unit: aptUnit(m[1] || m[4]), at: m.index, end: m.index + m[0].length, said: m[0].trim() });
  }
  return out;
}

/** An amount as the person writes money. @param {number} n @param {string} unit */
function aptSaid(n, unit) {
  var whole = Math.abs(n - Math.round(n)) < 0.005;
  var s = n.toLocaleString('en-GB', { minimumFractionDigits: whole ? 0 : 2, maximumFractionDigits: whole ? 0 : 2 });
  return unit === 'лв' ? s + ' лв' : unit + s;
}

/** How far an answer is over the money the person said, or null. @param {string} asked @param {string[]} lines */
function aptOver(asked, lines) {
  var most = aptMoney(asked).filter(function (m) {
    var before = asked.slice(Math.max(0, m.at - 40), m.at), after = asked.slice(m.end, m.end + 24);
    if (/^\s*(?:\/|per\b|each\b|a (?:night|day|month|week|person|year)|an hour|на (?:човек|месец|ден|нощ))/i.test(after)) return false;
    return /(?:\b(?:under|below|within|up to|at most|(?:no|not) more than|max(?:imum)?(?: of)?|less than|cheaper than|budget(?: is| of|:)?|spend|have|limit(?: is| of)?)|(?:под|до|бюджет(?:ът е| е| от)?|най-много|максимум))\s*(?:about |around |only |just )?$/i.test(before)
      || /^\s*(?:max\b|at most|budget|or less|or under|tops|бюджет|най-много)/i.test(after);
  });
  if (most.length !== 1) return null;
  var limit = most[0], all = lines.join('\n');
  // An answer that says so itself needs nobody to say it again.
  if (/\b(?:over|above|exceeds?|beyond|outside|more than|higher than|short of)\b[^.\n]{0,30}\b(?:budget|limit|you (?:said|have|wanted))|\bnothing (?:under|below|within)|над бюджет/i.test(all)) return null;
  var total = 0, prices = /** @type {number[]} */ ([]);
  lines.forEach(function (line) {
    var here = aptMoney(line).filter(function (m) { return m.unit === limit.unit; });
    if (!here.length || /\b(?:left|remaining|spare|sav(?:e|ed|ing|es)|discount|instead of|budget|limit|was|usually|per|each|a (?:night|day|month|person))\b|остава/i.test(line) && !/^\W*(?:grand |estimated |in |the )*total\b/i.test(line)) return;
    if (/\b(?:total|altogether|in all|comes to|adds up to|sum)\b|(?:^|[^а-я])общо(?![а-я])/i.test(line) && !/\bsub-?total\b/i.test(line)) total = here[here.length - 1].n;
    here.forEach(function (m) { prices.push(m.n); });
  });
  if (total > limit.n) return { by: total - limit.n, is: total, limit: limit.n, unit: limit.unit, total: true };
  if (total || !prices.length) return null;
  var least = Math.min.apply(null, prices);
  // A list of things to buy, and the cheapest of them is over: nothing here fits.
  return least > limit.n && prices.length <= 12 ? { by: least - limit.n, is: least, limit: limit.n, unit: limit.unit, total: false } : null;
}

var APT_CLOCK = '(\\d{1,2})(?:[:.](\\d{2}))?\\s?([ap]\\.?m\\.?)?';
var APT_SLOT = new RegExp('(?<![\\d:.,/])' + APT_CLOCK + '\\s?(?:-|–|—|to|until|till|до)\\s?' + APT_CLOCK + '(?![\\d:/%]|\\s?(?:km|min|people|°|€|\\$|£))', 'i');

/** Minutes from midnight of the two ends of a stretch of time, or null. @param {RegExpExecArray | null} m @param {number} from the group the first hour is in */
function aptSpan(m, from) {
  if (!m) return null;
  var h1 = m[from], m1 = m[from + 1], p1 = (m[from + 2] || '').charAt(0).toLowerCase(), h2 = m[from + 3], m2 = m[from + 4], p2 = (m[from + 5] || '').charAt(0).toLowerCase();
  if (!m1 && !m2 && !p1 && !p2) return null;
  var clock = function (/** @type {string} */ h, /** @type {string} */ min, /** @type {string} */ p) {
    var n = Number(h), k = Number(min || 0);
    if (n > 24 || k > 59 || (p && (n > 12 || n < 1))) return -1;
    return (p ? n % 12 + (p === 'p' ? 12 : 0) : n) * 60 + k;
  };
  var b = clock(h2, m2, p2), a = clock(h1, m1, p1);
  if (!p1 && p2 && Number(h1) <= 12) {
    // "9 to 5 pm" begins in the morning, "2 to 5 pm" in the afternoon.
    a = clock(h1, m1, p2);
    if (a >= b) a = clock(h1, m1, p2 === 'p' ? 'a' : 'p');
  }
  return a < 0 || b < 0 ? null : { from: a, to: b };
}

/** Two parts of one plan that run into each other, as they are written, or null. @param {Element} body @param {string} asked */
function aptClash(body, asked) {
  if (!/\b(?:plan|schedule|agenda|itinerary|timetable|programme|program|routine|my day|a day|timeline|run of show|running order)\b|план|разписание|програма/i.test(asked) || /\bopen(?:ing)?\b|\bshifts?\b/i.test(asked)) return null;
  var found = /** @type {{first: string, second: string} | null} */ (null);
  body.querySelectorAll('ul, ol, tbody').forEach(function (list) {
    if (found || list.closest('blockquote, .sources-list')) return;
    var last = /** @type {{from: number, to: number, said: string} | null} */ (null);
    Array.prototype.forEach.call(list.children, function (/** @type {Element} */ row) {
      var c = /** @type {Element} */ (row.cloneNode(true));
      c.querySelectorAll('ul, ol').forEach(function (x) { x.remove(); });
      var words = exaWords(c), m = APT_SLOT.exec(words.slice(0, 80)), is = aptSpan(m, 1);
      if (found || !m || !is || /\b(?:meanwhile|while|same time|parallel|during|optional(?:ly)?|alternativ\w*|or|overlap\w*|if)\b|докато|или/i.test(words)) { last = null; return; }
      var now = { from: is.from, to: is.to, said: m[0].trim() };
      // One that begins earlier than the one before is another day, or another person's: nothing is said of it.
      if (last && last.to > last.from && now.from < last.to && now.from >= last.from) found = { first: last.said, second: now.said };
      last = now;
    });
  });
  return found;
}

var APT_SAMPLE = /[\w.+-]+@(?:example\.(?:com|org|net)|(?:yourcompany|yourdomain|your-domain|domain|company|email)\.com)\b|\b(?:https?:\/\/)?(?:www\.)?example\.(?:com|org|net)\b|(?:\(\d{3}\)\s?|\b\d{3}[-. ])555[-. ]\d{4}\b|(?:\(555\)\s?|\b555[-. ])\d{3}[-. ]\d{4}\b|\b(?:123[-. ]?456[-. ]?7890)\b/i;

/** What in an answer is only an example, or ''. @param {string} asked @param {string[]} lines */
function aptSample(asked, lines) {
  if (/\b(?:example|sample|template|placeholder|dummy|fake|made[- ]up|test|fictional|mock|code|regex|format|dns|html)\b|пример|шаблон|образец|измислен/i.test(asked) || APT_SAMPLE.test(asked)) return '';
  var m = APT_SAMPLE.exec(lines.join('\n'));
  // Said by the answer itself, or an address given as how one is written.
  if (!m || /\b(?:for example|e\.g\.|placeholder|such as|replace|made[- ]up|fictional)\b/i.test(lines.filter(function (l) { return l.indexOf(m ? m[0] : '') >= 0; }).join(' '))) return '';
  return m[0];
}

var APT_PHONE = /(?<![\d/.-])(?:\+\d{1,3}[\s.-]?|\(?0)\(?\d[\d\s().-]{5,16}\d(?![\d/])|(?<![\d/.-])\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}(?![\d/])/;
var APT_MAIL = /[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}/i;
var APT_FIELD = /^(?:phone|tel(?:ephone)?|mobile|cell|e-?mail|address|website|web|site|hours|open(?:ing)?(?: hours)?|contact|name|fax|whatsapp|note|notes|location|price|прод|телефон|имейл|адрес|сайт|работно време)s?\b/i;

/** The people and places an answer gives with a phone number or an email. @param {string[]} lines */
function aptContacts(lines) {
  /** @type {{name: string, tel: string, mail: string}[]} */
  var all = [];
  var cur = /** @type {{name: string, tel: string, mail: string} | null} */ (null);
  lines.forEach(function (line) {
    var words = line.replace(/^\s*(?:\d+[.)]|[-•])\s+/, ''), tel = APT_PHONE.exec(words), mail = APT_MAIL.exec(words);
    var head = words.replace(/^(?:name|contact|име)\s*:\s*/i, '');
    var m = APT_FIELD.test(head) ? null : /^((?:Dr\.?|Prof\.?|Mr\.?|Mrs\.?|Ms\.?|The|Д-р)?\s*\p{Lu}[\p{L}\d.&’'-]*(?:\s(?:\p{Lu}[\p{L}\d.&’'-]*|of|and|de|van|von|&|the|на|и)){1,6})\s*(?:$|[:,;–—(|\u2002]|\s-\s|\bat\b|\bon\b|\bis\b|\bcan\b)/u.exec(head);
    var name = m ? m[1].replace(/[\s.]+$/, '').replace(/^(?:Call|Ring|Phone|Contact|Email|Ask|Book|Visit|Try|See|Write|Text)\s+/, '') : '';
    if (!name && tel) {
      // "Call Dr Ana Ruiz on +44…": the name stands in the sentence.
      var n = /(?:call|ring|phone|contact|reach|email|write to|ask for|обади се на|пиши на)\s+((?:Dr\.?\s|Prof\.?\s|Mr\.?\s|Mrs\.?\s|Ms\.?\s)?\p{Lu}[\p{L}’'-]+(?:\s\p{Lu}[\p{L}’'-]+){1,4})/iu.exec(words);
      if (n && /^\p{Lu}/u.test(n[1])) name = n[1];
    }
    if (name && (m && !/[.!?]$/.test(words) || tel || mail)) { cur = { name: name, tel: '', mail: '' }; all.push(cur); }
    if (!cur) return;
    if (tel && !cur.tel && tel[0].replace(/\D/g, '').length >= 8 && !/\b(?:fax|order|invoice|iban|account|vat|isbn)\b/i.test(words)) cur.tel = tel[0].trim();
    if (mail && !cur.mail && !APT_SAMPLE.test(mail[0])) cur.mail = mail[0].replace(/\.$/, '');
  });
  return all.filter(function (c, i) { return (c.tel || c.mail) && all.map(function (x) { return x.name; }).indexOf(c.name) === i; });
}

/** Contacts as one file phones and computers open. @param {{name: string, tel: string, mail: string}[]} all */
function aptCards(all) {
  return all.map(function (c) {
    var parts = c.name.replace(/^(?:Dr|Prof|Mr|Mrs|Ms|Д-р)\.?\s/, '').split(/\s+/), safe = function (/** @type {string} */ s) { return s.replace(/\\/g, '\\\\').replace(/([;,])/g, '\\$1'); };
    var last = parts.length === 2 ? parts[1] : '', first = last ? parts[0] : c.name;
    return ['BEGIN:VCARD', 'VERSION:3.0', 'N:' + safe(last) + ';' + safe(first) + ';;;', 'FN:' + safe(c.name),
      c.tel ? 'TEL;TYPE=VOICE:' + c.tel.replace(/[^\d+]/g, '') : '', c.mail ? 'EMAIL:' + c.mail : '',
      'NOTE:From a chat with Rouh\\, ' + new Date().toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }), 'END:VCARD'].filter(Boolean).join('\r\n');
  }).join('\r\n') + '\r\n';
}

/** The street addresses of an answer in the order they come. @param {string[]} lines */
function aptPlaces(lines) {
  /** @type {string[]} */
  var out = [];
  lines.forEach(function (line) {
    EXA_PLACE.lastIndex = 0;
    var m;
    while ((m = EXA_PLACE.exec(line))) {
      var words = m[0].replace(/[\s,.]+$/, '');
      if (/\s(?:Way|Row|Close|Place|Court|Drive|Square|Highway)$/.test(words) && !/,/.test(words) || /\b(?:in|since|by|until)\s$/i.test(line.slice(0, m.index))) continue;
      if (out.indexOf(words) < 0) out.push(words);
    }
  });
  return out;
}

/** How long numbered steps take together, in minutes, and whether each of them says; or null. @param {Element} body @param {string[]} lines */
function aptTakes(body, lines) {
  var said = 0, sum = 0, timed = 0, steps = 0;
  /** @param {string} words */
  var read = function (words) {
    var all = 0, m;
    HOU_LONG.lastIndex = 0;
    while ((m = HOU_LONG.exec(words))) {
      var before = words.slice(0, m.index), after = words.slice(m.index + m[0].length);
      if (/(?:\b(?:every|ago|per|last|within|in|after|serves|up to)|на всеки)\s*:?\s*$/i.test(before) || /^\s*(?:ago|away|later|per|each way|before|early|late)\b/i.test(after)) continue;
      all += /^(?:h|час)/i.test(m[2]) ? Number(m[1]) * 60 + Number(m[3] || 0) : /^(?:m|мин)/i.test(m[2]) ? Number(m[1]) : Number(m[1]) / 60;
    }
    return all;
  };
  body.querySelectorAll('ol').forEach(function (ol) {
    if (ol.closest('.sources-list, blockquote') || ol.parentElement && ol.parentElement.closest('ol') || ol.children.length < 3) return;
    Array.prototype.forEach.call(ol.children, function (/** @type {Element} */ li) {
      var is = read(exaWords(li));
      steps++;
      if (is) { sum += is; timed++; }
    });
  });
  if (timed < 2) return null;
  lines.forEach(function (l) { if (/\b(?:total(?: time)?|takes (?:about |around )?)\b|общо/i.test(l) && !said) said = read(l.replace(/^.*?\b(?:total(?: time)?|takes)\b/i, '')); });
  var whole = Math.round(Math.max(said, sum));
  return whole >= 10 && whole <= 24 * 60 ? { mins: whole, all: said > 0 || timed === steps } : null;
}

/** @param {number} mins */
function aptLong(mins) {
  var h = Math.floor(mins / 60), m = Math.round(mins % 60);
  return (h ? h + ' h' : '') + (h && m ? ' ' : '') + (m || !h ? m + ' min' : '');
}

/** When to start, asked and said in place. @param {Element} at @param {{mins: number, all: boolean}} is */
function aptReady(at, is) {
  var takes = is.mins;
  var box = el('div', 'apt-ready'), b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small apt-when', 'When do I start?'));
  b.type = 'button';
  b.addEventListener('click', function () {
    var label = el('label', null, 'Ready at'), time = /** @type {HTMLInputElement} */ (el('input', 'apt-time')), out = el('p');
    time.type = 'time';
    var next = new Date(Date.now() + takes * 60000 + 3600000);
    time.value = String(next.getHours()).padStart(2, '0') + ':00';
    out.setAttribute('role', 'status');
    var say = function () {
      var m = /^(\d\d):(\d\d)/.exec(time.value);
      if (!m) { out.textContent = ''; return; }
      var at = Number(m[1]) * 60 + Number(m[2]) - takes, day = at < 0;
      at = (at + 2880) % 1440;
      var shown = new Date(2000, 0, 1, 0, at).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
      out.textContent = '';
      out.append('Start at ', el('strong', null, shown), (day ? ' the day before' : '') + '. The steps take ' + aptLong(takes) + (is.all ? '.' : '; allow more for those with no time.'));
    };
    time.addEventListener('input', say);
    label.appendChild(time);
    box.textContent = '';
    box.append(label, out);
    say();
    time.focus();
    aptUsed('ready_by', 'asked', '');
  });
  box.appendChild(b);
  at.after(box);
}

/** The row under an answer that holds what can be taken out of it. @param {Element} body */
function aptOut(body) {
  var next = body.nextElementSibling;
  if (next && next.classList.contains('apt-out')) return next;
  var row = el('div', 'apt-out');
  body.after(row);
  return row;
}

var APT_DONE = new WeakSet();

function aptDress() {
  var all = answersDone(), last = all[all.length - 1];
  all.forEach(function (turn) {
    var fresh = false, bodies = answerBodies(turn);
    bodies.forEach(function (body) {
      var at = body.querySelector(':scope > .b-text') || body;
      if (APT_DONE.has(at) || !at.textContent) return;
      APT_DONE.add(at);
      fresh = true;
      var sign = at.querySelector('.apt-sign'), raw = String(/** @type {any} */ (body).__raw || '');
      if (sign) houSeen(sign, 'entity_drawn', 'read', aptUsed);
      var cell = aptOn('pipe_cell') && Array.prototype.filter.call(at.querySelectorAll('.md-table td'), function (/** @type {Element} */ td) { return (td.textContent || '').indexOf('|') >= 0; })[0];
      if (cell) houSeen(cell, 'pipe_cell', 'read', aptUsed);
      var dots = aptOn('dot_list') && /^\s*[•◦▪‣●]/m.test(raw) && at.querySelector('ul.md-list');
      if (dots) houSeen(dots, 'dot_list', 'read', aptUsed);
    });
    if (!fresh || !bodies.length) return;
    var asked = exaAsked(turn), body = bodies[bodies.length - 1], lines = aptLines(bodies);
    if (aptOn('card_save') && !turn.querySelector('.apt-card, .smo-mail, a[href$=".vcf"]') && !/\b(?:write|draft|reply|cv|r[ée]sum[ée]|template|sample|example)\b/i.test(asked)) {
      var cards = aptContacts(lines);
      if (cards.length && cards.length <= 8) {
        var a = /** @type {HTMLAnchorElement} */ (el('a', 'ctl small fai-text apt-card', cards.length === 1 ? 'Save this contact' : 'Save these ' + cards.length + ' contacts'));
        a.href = 'data:text/vcard;charset=utf-8,' + encodeURIComponent(aptCards(cards));
        a.download = (cards.length === 1 ? cards[0].name.replace(/[\\/:*?"<>|]+/g, ' ').trim().slice(0, 60) : 'Contacts from Rouh') + '.vcf';
        a.addEventListener('click', function () { aptUsed('card_save', 'saved', String(cards.length)); });
        aptOut(body).appendChild(a);
      }
    }
    if (aptOn('route_map') && !turn.querySelector('.apt-route') && /\b(?:plan|route|way|day|errands?|visit|tour|walk|stops?|itinerary|trip|round|order|drive|deliver\w*)\b|план|маршрут|обиколка|разходка/i.test(asked)) {
      var places = aptPlaces(lines), most = narrow() ? 5 : 10, some = places.slice(0, most);
      if (places.length >= 2) {
        var way = /** @type {HTMLAnchorElement} */ (el('a', 'ctl small fai-text apt-route', places.length > most ? 'Open the way to the first ' + most : 'Open the whole way on the map'));
        way.href = 'https://www.google.com/maps/dir/?api=1&origin=' + encodeURIComponent(some[0]) + '&destination=' + encodeURIComponent(some[some.length - 1])
          + (some.length > 2 ? '&waypoints=' + encodeURIComponent(some.slice(1, -1).join('|')) : '');
        way.target = '_blank';
        way.rel = 'noopener noreferrer';
        way.addEventListener('click', function () { aptUsed('route_map', 'opened', String(some.length)); });
        aptOut(body).appendChild(way);
      }
    }
    if (aptOn('ready_by') && !turn.querySelector('.apt-ready') && !/\b(?:each day|daily|every day|per week|a week|weekly|days?)\b/i.test(asked)) {
      var takes = aptTakes(body, lines);
      if (takes) aptReady(body, takes);
    }
    var next = turn.nextElementSibling;
    while (next && !next.classList.contains('user')) next = next.nextElementSibling;
    if (turn !== last || next) return;
    var own = lines.join('\n');
    if (aptOn('left_out') && own.length > 60 && !/\?\s*$/.test(own)) {
      var gone = aptMissing(asked, own), who = gone.join(' and ');
      if (gone.length) aptLine(turn, 'left_out', who + (gone.length > 1 ? ' are' : ' is') + ' not in this answer.', 'Ask for ' + (gone.length > 1 ? 'both' : who),
        'Your answer leaves out ' + who + '. Say what is planned for ' + who + ' too.');
    }
    if (aptOn('over_budget')) {
      var over = aptOver(asked, lines);
      if (over) aptLine(turn, 'over_budget', (over.total ? 'This is ' : 'Even the lowest price here is ') + aptSaid(over.by, over.unit) + ' over your ' + aptSaid(over.limit, over.unit) + '.', 'Ask for less',
        'I said ' + aptSaid(over.limit, over.unit) + ' at most, and ' + (over.total ? 'this comes to ' : 'the lowest price here is ') + aptSaid(over.is, over.unit) + '. Make it fit, and say what you changed. If it cannot be done for that, say so.');
    }
    if (aptOn('slots_clash')) {
      var two = aptClash(body, asked);
      if (two) aptLine(turn, 'slots_clash', 'Two things at once: ' + two.first + ' and ' + two.second + '.', 'Ask to put it right',
        'In your plan, ' + two.second + ' begins before ' + two.first + ' is over. Put the times right, and leave time to get from one to the next.');
    }
    if (aptOn('sample_said')) {
      var one = aptSample(asked, lines), kind = /@/.test(one) ? 'email address' : /[a-z]/i.test(one) ? 'web address' : 'phone number';
      if (one) aptLine(turn, 'sample_said', one + ' is a made-up ' + kind + '.', 'Ask for the real one',
        one + ' is a made-up ' + kind + '. Look up the real one and say where you found it. If you cannot find it, leave a blank there and tell me what you need from me.');
    }
  });
}

if (APT.length && $('transcript')) (function () {
  var timer = 0;
  new MutationObserver(function () { window.clearTimeout(timer); timer = window.setTimeout(aptDress, 1550); })
    .observe(/** @type {HTMLElement} */ ($('transcript')), { childList: true, subtree: true });
  window.setTimeout(aptDress, 1850);
}());

/* --- the message box: until_typed, span_typed, period_typed, vat_typed, cleared_back --- */

/** @param {string} name @param {(before: string, today: Date) => string} read */
function aptTyped(name, read) {
  if (aptOn(name)) houTyped(name, 'Write it in', function (before) {
    var says = read(before.slice(-300), new Date());
    return says ? { says: says, write: (/\s$/.test(before) ? '' : ' ') + '(' + says + ')' } : null;
  }, aptUsed);
}

var APT_FEASTS = /** @type {[RegExp, number, number][]} */ ([[/christmas eve|бъдни вечер/i, 11, 24], [/christmas|коледа/i, 11, 25], [/new year[’']?s eve/i, 11, 31],
  [/new year(?:[’']?s(?: day)?)?|нова година/i, 0, 1], [/halloween|хелоуин/i, 9, 31], [/valentine[’']?s(?: day)?|свети валентин/i, 1, 14]]);

/** The days from today to the day just typed. @param {string} before @param {Date} today */
function aptUntil(before, today) {
  var m = /(?:\b(days?|weeks?|nights?|sleeps|how long|long|countdown|time)\b[^.!?\n]{0,30}?\b(?:until|till|to)|(дни|седмици|време)[^.!?\n]{0,30}?(?:до))\s+([^.!?\n]{3,40}?)\s?$/i.exec(before);
  // "Time to go 5 May" asks for nothing.
  if (!m || /^(?:long|time)$/i.test(m[1] || '') && /\bto\s+\S+$/i.test(before) && !/how\b/i.test(before)) return '';
  var words = m[3].replace(/^(?:the|my|our)\s+/i, ''), at = /** @type {Date | null} */ (null), year = today.getFullYear();
  var d = new RegExp('^(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day,?\\s+)?(?:the\\s+)?(\\d{1,2})(?:st|nd|rd|th)?\\s+(?:of\\s+)?' + FAI_MONTH + '(?:,?\\s+(\\d{4}))?$', 'i').exec(words);
  var e = d ? null : new RegExp('^' + FAI_MONTH + '\\s+(\\d{1,2})(?:st|nd|rd|th)?(?:,?\\s+(\\d{4}))?$', 'i').exec(words);
  var month = d ? faiMonth(d[2]) : e ? faiMonth(e[1]) : -1, day = d ? Number(d[1]) : e ? Number(e[2]) : 0, said = Number((d || e || [])[3]) || 0;
  if (!d && !e) APT_FEASTS.some(function (f) {
    var is = f[0].exec(words);
    if (!is || is[0].length !== words.length) return false;
    month = f[1];
    day = f[2];
    return true;
  });
  if (month < 0) return '';
  var start = new Date(year, today.getMonth(), today.getDate());
  at = faiDay(said || year, month, day);
  if (at && !said && at.getTime() < start.getTime()) at = faiDay(year + 1, month, day);
  // Counted by the calendar, so a night the clocks change is still one night.
  var days = at ? Math.round((Date.UTC(at.getFullYear(), at.getMonth(), at.getDate()) - Date.UTC(year, today.getMonth(), today.getDate())) / 86400000) : 0;
  if (days < 1 || days > 4000) return '';
  if (FAI_CYR.test(m[0])) return days + (days === 1 ? ' ден' : ' дни');
  if (/^week/i.test(m[1] || '') && days >= 14) return Math.floor(days / 7) + ' weeks' + (days % 7 ? ' and ' + days % 7 + (days % 7 === 1 ? ' day' : ' days') : '');
  return days + (days === 1 ? ' day' : ' days');
}

var APT_HOURS = new RegExp('(?<![\\d:.,/€$£])' + APT_CLOCK + '\\s*(?:-|–|—|to|till|until|до)\\s*' + APT_CLOCK
  + '(?:,?\\s*(?:minus|less|without|with|without a|minus a|with a|and a|без|с)\\s+(?:an?\\s+)?(?:(\\d{1,3})[- ]?(?:min(?:ute)?s?|мин(?:ути)?)|(half[- ](?:an[- ])?hour|hour))(?:\\s+(?:break|lunch|pause|почивка))?)?\\s?$', 'i');

/** The hours between two times just typed, where the words are of work. @param {string} before */
function aptHours(before) {
  if (!/\b(?:work(?:ed|ing|s)?|shift|hours?|overtime|timesheet|on duty|session|lesson|parked|rented|babysat|babysitting|from)\b|работи\w*|смяна|часа|\bот\b/iu.test(before.slice(-160)) && !/(?:^|\s)от\s/i.test(before.slice(-60))) return '';
  var m = APT_HOURS.exec(before), is = aptSpan(m, 1);
  if (!m || !is) return '';
  var off = m[7] ? Number(m[7]) : m[8] ? (/half/i.test(m[8]) ? 30 : 60) : 0, mins = (is.to - is.from + 1440) % 1440 - off;
  if (mins < 5) return '';
  var h = Math.floor(mins / 60), k = mins % 60;
  if (FAI_CYR.test(m[0]) || /(?:^|\s)(?:от|работи\S*)\s/i.test(before.slice(-60))) return (h ? h + ' ч' : '') + (h && k ? ' ' : '') + (k ? k + ' мин' : '');
  return aptLong(mins);
}

/** The first and last day of a month, a quarter or a year just named. @param {string} before @param {Date} today */
function aptPeriod(before, today) {
  var m = /(?:^|[\s(,])(?:(last|previous|this|next)\s+(month|quarter|year)|(q[1-4])(?:,?\s+(20\d\d))?|(минал(?:ия|ата)|този|тази|следващ(?:ия|ата))\s+(месец|тримесечие|година))\s?$/i.exec(before.slice(-60));
  if (!m) return '';
  // A month in passing is no question of dates; a report, a sum or a list of it is.
  if (!m[3] && !/\b(?:reports?|summar\w+|numbers|sales|invoices?|compare|show|list|how (?:much|many)|total|expenses?|spen[dt]|spending|figures|revenue|orders?|results|costs?|receipts?|budget|meetings?|hours|statement|income|paid|bills?)\b|отчет|фактури|разход|оборот|продажби|колко|справка/i.test(before)) return '';
  var y = today.getFullYear(), mo = today.getMonth(), by = 0, long = 1, from = mo;
  var which = String(m[1] || m[5] || '').toLowerCase(), what = String(m[2] || m[6] || '').toLowerCase();
  by = /^(?:last|previous|минал)/.test(which) ? -1 : /^(?:next|следващ)/.test(which) ? 1 : 0;
  if (m[3]) {
    from = (Number(m[3].charAt(1)) - 1) * 3;
    long = 3;
    if (m[4]) y = Number(m[4]);
    // Q4 said in January is the one that has just ended.
    else if (from - mo > 6) y--;
  } else if (/quarter|трим/.test(what)) { from = Math.floor(mo / 3) * 3 + by * 3; long = 3; }
  else if (/year|год/.test(what)) { from = 0; y += by; long = 12; }
  else from = mo + by;
  var a = new Date(y, from, 1), b = new Date(y, from + long, 0), names = FAI_CYR.test(m[0]) ? FAI_BG : FAI_MONTHS;
  return a.getDate() + (a.getMonth() === b.getMonth() ? '' : ' ' + names[a.getMonth()]) + (FAI_CYR.test(m[0]) ? ' до ' : ' to ') + b.getDate() + ' ' + names[b.getMonth()] + ' ' + b.getFullYear();
}

/** An amount with its tax put on, taken out, or with its discount. @param {string} before */
function aptTax(before) {
  var num = '([€$£]\\s?)?(\\d[\\d.,\\u00a0]*\\d|\\d)(\\s?(?:€|\\$|£|EUR|USD|GBP|BGN|euros?|dollars?|pounds?|лв\\.?|лева|евро))?';
  var rate = '(\\d{1,2}(?:[.,]\\d{1,2})?)\\s?%\\s*(?:of\\s+)?', tax = '(VAT|tax|sales tax|GST|ДДС|tip|service(?: charge)?|бакшиш)';
  var m = new RegExp('(?<![\\p{L}\\d.,])' + num + '\\s*(plus|\\+|and|before|excluding|excl\\.?|ex\\.?|net of|with|including|incl\\.?|inc\\.?|плюс|с включен[аои]?|включително|със|с|без)\\s+(?:a\\s+)?' + rate + tax + '\\s?$', 'iu').exec(before);
  var cut = m ? null : new RegExp('(?<![\\p{L}\\d.,])' + num + '\\s*(?:with|less|minus|at|-|–|с)\\s*(?:a\\s+)?' + rate + '(?:off|discount|отстъпка)\\s?$', 'iu').exec(before);
  if (!m && !cut) return '';
  var is = /** @type {RegExpExecArray} */ (m || cut), n = houNumber(is[2]), p = Number(String(m ? m[5] : is[4]).replace(',', '.'));
  if (n == null || !n || !p || p >= 100) return '';
  var pre = (is[1] || '').trim(), post = is[3] || '';
  var say = function (/** @type {number} */ x) { return pre + (Math.round(x * 100) / 100).toLocaleString('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + post; };
  if (cut) return say(n * (1 - p / 100)) + ', ' + say(n * p / 100) + ' off';
  var how = m ? m[4].toLowerCase() : '', named = m ? m[6] : '';
  // A tip is always put on; a price "with" its tax already has it.
  var inside = !/^(?:tip|service|бакшиш)/i.test(named) && /^(?:with|incl|inc|със|с$|с включен|включително)/i.test(how);
  if (inside) { var net = n / (1 + p / 100); return say(net) + ' before ' + named + ', and ' + say(n - net) + ' ' + named; }
  return say(n * (1 + p / 100)) + ' in all, ' + say(n * p / 100) + ' ' + named;
}

aptTyped('until_typed', aptUntil);
aptTyped('span_typed', aptHours);
aptTyped('period_typed', aptPeriod);
aptTyped('vat_typed', aptTax);

if (aptOn('cleared_back')) (function () {
  var box = handyBox(), form = $('composer'), row = box && form ? exaRow('apt-back', 'Bring it back') : null;
  if (!box || !form || !row) return;
  // The longest the message was before the deleting began, and when that was.
  var t = box, r = row, most = '', since = 0, was = '', lost = '', timer = 0;
  var hide = function () { r.row.hidden = true; lost = ''; window.clearTimeout(timer); };
  t.addEventListener('input', function (e) {
    var how = String(/** @type {InputEvent} */ (e).inputType || ''), now = t.value;
    if (/^delete/.test(how) && how !== 'deleteByCut' && how !== 'deleteByDrag') {
      if (!most || Date.now() - since > 30000) { most = was; since = Date.now(); }
      if (!now.trim() && most.trim().length >= 40 && !keyIn(most)) {
        lost = most;
        r.says.textContent = 'Your message was cleared.';
        r.row.hidden = false;
        window.clearTimeout(timer);
        timer = window.setTimeout(hide, 30000);
      }
    } else { most = ''; since = 0; if (now) hide(); }
    if (!now) most = '';
    was = now;
  });
  // What the page itself puts in the box, such as another chat's draft, is not what was being typed.
  t.addEventListener('beforeinput', function () { if (t.value !== was) { was = t.value; most = ''; } });
  form.addEventListener('submit', function () { most = ''; was = ''; hide(); });
  window.addEventListener('popstate', hide);
  document.addEventListener('click', function (e) { if (!r.row.hidden && e.target instanceof Element && e.target.closest('a[href^="/chat/"], .chat-row, #newChatBtn')) hide(); });
  r.go.addEventListener('click', function () {
    if (!lost) return;
    var words = lost;
    hide();
    warmPut(t, 0, t.value.length, words);
    was = t.value;
    growInput();
    aptUsed('cleared_back', 'written', '');
  });
}());

/* ---------- Night 88: answers that heed what was said, and sums as you type (`rouh/first_heed.py`) ----------

   Told which are on in `#rouhFirstHeed`; each use is told to the server (`POST /api/first-heed`), and never what was
   said: not what somebody does not eat, and nothing of a card's number. Through `window.RouhHeed` app/cardblocks.js
   asks how to draw an answer (marks_gone, head_clean, refs_linked, rows_even) and app/mode_intro.js how much the
   permissions question says at once (perm_short). No model is asked. */

/** @type {string[]} */
var HEED = (function () {
  try {
    var node = document.getElementById('rouhFirstHeed'), got = node ? JSON.parse(node.textContent || '{}') : {};
    return Array.isArray(got.on) ? got.on : [];
  } catch (err) { return []; }
}());

/** @param {string} name */
function heedOn(name) { return HEED.indexOf(name) >= 0; }

/** @param {string} name @param {string} event @param {string} [detail] never words of anybody */
function heedUsed(name, event, detail) {
  if (!heedOn(name)) return;
  gentleFetch('/api/first-heed', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

window.RouhHeed = { on: heedOn, used: heedUsed };

/* --- food_said --- */

var HEED_MEAT = 'beef|steak|veal|pork|bacon|ham|prosciutto|pancetta|chorizo|salami|pepperoni|sausages?|chicken|turkey|duck|lamb|mince|meatballs?|gelatine?|говеждо|свинско|пиле|пилешк\\p{L}+|кайма|бекон|шунка|наденица|агнешко|месо';
var HEED_FISH = 'fish|salmon|tuna|cod|trout|mackerel|anchov(?:y|ies)|sardines?|haddock|sea bass|fish sauce|риба|сьомга|тон|скумрия';
var HEED_SHELL = 'shrimps?|prawns?|crab|lobster|mussels?|clams?|oysters?|scallops?|squid|calamari|скариди|миди|калмари';
var HEED_DAIRY = 'milk|butter|cheese|cream|yogh?urt|parmesan|feta|mozzarella|ricotta|cheddar|halloumi|mascarpone|gouda|ghee|whey|мляко|масло|сирене|кашкавал|сметана|пармезан|моцарела';
var HEED_EGG = 'eggs?|egg yolks?|egg whites?|mayonnaise|mayo|meringue|яйца|яйце|майонеза';
var HEED_NUT = 'nuts?|almonds?|walnuts?|hazelnuts?|cashews?|pecans?|pistachios?|macadamias?|praline|marzipan|nutella|pesto|ядки|бадеми|орехи|лешници|кашу|шамфъстък';
var HEED_PEA = 'peanuts?|peanut butter|satay|фъстъци|фъстъчено масло';
/** What is not eaten, as it is said, and what has it in it. @type {[RegExp, string][]} */
var HEED_FOOD = [
  [/^(?:tree )?nuts?$|^ядки$/i, HEED_NUT + '|' + HEED_PEA], [/^peanuts?$|^фъстъци$/i, HEED_PEA],
  [/^(?:dairy|lactose|milk|cow'?s milk|млечни|лактоза|мляко|млечни продукти)$/i, HEED_DAIRY], [/^(?:cheese|сирене)$/i, 'cheese|parmesan|feta|mozzarella|ricotta|cheddar|halloumi|gouda|сирене|кашкавал|пармезан|моцарела'],
  [/^(?:gluten|wheat|глутен|пшеница)$/i, 'flour|bread|breadcrumbs|baguette|pasta|spaghetti|penne|lasagne?|couscous|bulgur|barley|seitan|croutons|pita|naan|брашно|хляб|паста|спагети|кускус|булгур'],
  [/^(?:eggs?|яйца)$/i, HEED_EGG], [/^(?:fish|риба)$/i, HEED_FISH], [/^(?:shellfish|морски дарове)$/i, HEED_SHELL], [/^seafood$/i, HEED_FISH + '|' + HEED_SHELL],
  [/^(?:shrimps?|prawns?|скариди)$/i, 'shrimps?|prawns?|скариди'], [/^(?:pork|свинско)$/i, 'pork|bacon|ham|prosciutto|pancetta|chorizo|salami|pepperoni|свинско|бекон|шунка'],
  [/^(?:meat|месо)$/i, HEED_MEAT], [/^(?:beef|говеждо)$/i, 'beef|steak|veal|говеждо'], [/^(?:chicken|пилешко)$/i, 'chicken|пиле|пилешк\\p{L}+'],
  [/^(?:soya?|soybeans?|соя)$/i, 'soya?|soy sauce|tofu|tempeh|edamame|miso|соя|соев сос|тофу'], [/^(?:sesame(?: seeds?)?|сусам)$/i, 'sesame|tahini|hummus|сусам|тахан|хумус'],
  [/^(?:alcohol|алкохол)$/i, 'wine|beer|rum|brandy|vodka|whisky|prosecco|champagne|вино|бира|ром|водка|ракия'],
  [/^(?:mushrooms?|гъби)$/i, 'mushrooms?|porcini|shiitake|portobello|гъби'], [/^(?:onions?|лук)$/i, 'onions?|shallots?|лук'], [/^(?:garlic|чесън)$/i, 'garlic|чесън'],
  [/^(?:cilantro|coriander|кориандър)$/i, 'cilantro|coriander|кориандър'], [/^(?:tomato(?:es)?|домати)$/i, 'tomato(?:es)?|домати'], [/^(?:honey|мед)$/i, 'honey|мед'],
  [/^(?:bananas?|банани)$/i, 'bananas?|банани?'], [/^(?:strawberr(?:y|ies)|ягоди)$/i, 'strawberr(?:y|ies)|ягоди'], [/^(?:kiwis?|киви)$/i, 'kiwis?|киви']
];

/** What the person said they do not eat, as they said it, each with what has it in it. @param {string} words the person's own, newest last
 * @returns {{said: string, has: string}[]} */
function heedAvoids(words) {
  /** @type {{said: string, has: string}[]} */
  var out = [];
  /** @param {string} said @param {string} has */
  var put = function (said, has) { if (!out.some(function (o) { return o.said === said; })) out.push({ said: said, has: has }); };
  var lists = [/\ballerg(?:ic|y|ies) to\s+([^.!?\n;]{2,80})/gi, /\bintoleran(?:t|ce) (?:to|of)\s+([^.!?\n;]{2,60})/gi, /\b(?:can(?:no|['’])t|do(?:es)?(?:n['’]t| not)|never|cannot|must not) (?:eat|have|drink|touch)\s+([^.!?\n;]{2,60})/gi,
    /\b(?:without|with no|no|leave out|skip the|hold the)\s+([^.!?\n;]{2,60})/gi, /\b([a-z]+(?:,? (?:and|or) [a-z]+)?) allerg(?:y|ies)\b/gi, /\b([a-z]+)[- ]free\b/gi, /\b([a-z]+)[- ]intoleran(?:t|ce)\b/gi,
    /(?:алерги\p{L}+ (?:съм )?(?:към|на)|не (?:ям|яде|мога да ям)|без)\s+([^.!?\n;]{2,60})/giu];
  lists.forEach(function (re) {
    var m;
    while ((m = re.exec(words))) {
      var parts = m[1].split(/,\s*(?:and|or|и|или)?\s*|\s+(?:and|or|nor|и|или)\s+/), n = 0;
      // The list goes on while what is in it is food: "without nuts, for four people".
      for (; n < parts.length; n++) {
        var one = parts[n].trim().replace(/^(?:any|all|the|raw|cooked|no)\s+/i, '').toLowerCase(), hit = null, tries = [one, one.split(/\s+/).slice(0, 2).join(' '), one.split(/\s+/)[0]];
        for (var k = 0; k < tries.length && !hit; k++) for (var f = 0; f < HEED_FOOD.length && !hit; f++) if (HEED_FOOD[f][0].test(tries[k])) hit = { said: tries[k], has: HEED_FOOD[f][1] };
        if (!hit) break;
        put(hit.said, hit.has);
      }
    }
  });
  if (/\b(?:i['’]?m|i am|we are|we['’]re|she is|she['’]s|he is|he['’]s|is|are|for an?|a|strictly|all|make it|and) vegan\b|\bvegan (?:recipes?|menu|dinner|lunch|meals?|dish(?:es)?|breakfast|cake|guest)|\bвеган/i.test(words)) put('vegan', [HEED_MEAT, HEED_FISH, HEED_SHELL, HEED_DAIRY, HEED_EGG, 'honey|мед'].join('|'));
  else if (/\bvegetarian\b|вегетариан/i.test(words)) put('vegetarian', [HEED_MEAT, HEED_FISH, HEED_SHELL].join('|'));
  return out;
}

/** What an answer's lists have that the person does not eat. @param {Element[]} bodies @param {string} words @returns {{said: string[], has: string[]} | null} */
function heedFood(bodies, words) {
  if (/\b(?:the (?:others?|rest)|everyone else|some of (?:us|them)|half of (?:us|them)|both (?:kinds|options)|separate(?:ly)?|not vegan|not vegetarian|no longer|never mind|forget (?:the|about))\b|останалите|другите/i.test(words)) return null;
  var not = heedAvoids(words);
  if (!not.length) return null;
  /** @type {string[]} */
  var has = [];
  /** @type {string[]} */
  var said = [];
  bodies.forEach(function (body) {
    body.querySelectorAll('li, td').forEach(function (li) {
      if (li.closest('.sources-list, blockquote, pre')) return;
      var c = /** @type {Element} */ (li.cloneNode(true));
      c.querySelectorAll('ul, ol').forEach(function (x) { x.remove(); });
      var line = exaWords(c);
      // A line that speaks of leaving it out, or of what stands in for it, is the answer heeding it.
      if (/\b(?:free|avoid|without|no|not|non|never|skip|leave|instead|swap|replac\w+|substitut\w+|alternativ\w+|unless|allerg\w+|check|if|plant[- ]based|vegan|vegetarian|veggie|meatless|dairy[- ]free|omit|mock|optional)\b|без|вместо|веган|растител/i.test(line)) return;
      not.forEach(function (n) {
        var re = new RegExp('(?<![\\p{L}-])(?:' + n.has + ')(?![\\p{L}])(?!-(?:free|style))', 'giu'), m;
        while ((m = re.exec(line))) {
          var before = line.slice(Math.max(0, m.index - 24), m.index), after = line.slice(m.index + m[0].length, m.index + m[0].length + 14), what = m[0].toLowerCase();
          // Peanut butter, coconut milk, cocoa butter, rice flour: named after it, and without it.
          if (/^(?:milk|butter|cheese|cream|yogh?urt|мляко|масло)$/.test(what) && /(?:almond|coconut|oat|soya?|rice|cashew|hazelnut|peanut|nut|cocoa|shea|hemp|pea|apple|body|seed|олио|кокосово|бадемово|овесено|соево|оризово|фъстъчено)\s+(?:whipped\s+|whipping\s+|double\s+|heavy\s+)?$/i.test(before)) continue;
          if (/^(?:butter)$/.test(what) && /^\s*(?:beans?|lettuce)/i.test(after) || what === 'cream' && (/^\s*(?:of tartar|crackers?)/i.test(after) || /(?:hand|face|sun|shaving|ice)\s+$/i.test(before) && !/ice\s+$/i.test(before))) continue;
          if (/^(?:flour|bread|breadcrumbs|pasta|spaghetti|penne|брашно)$/.test(what) && /(?:rice|almond|corn|oat|chickpea|buckwheat|coconut|tapioca|lentil|cassava|potato|оризово|царевично|нахутено)\s+$/i.test(before)) continue;
          if (/^(?:nuts?)$/.test(what) && /(?:dough|coco|pine and)\s*$/i.test(before) || /^(?:ham|tuna|cod)$/.test(what) && /^\p{Lu}/u.test(m[0]) && m.index > 0) continue;
          if (has.indexOf(what) < 0 && !has.some(function (h) { return h.replace(/s$/, '') === what.replace(/s$/, ''); })) has.push(what);
          if (said.indexOf(n.said) < 0) said.push(n.said);
        }
      });
    });
  });
  return has.length ? { said: said, has: has } : null;
}

/** Two or three things as words. @param {string[]} list */
function heedList(list) { return list.length < 2 ? list.join('') : list.slice(0, -1).join(', ') + ' and ' + list[list.length - 1]; }

/* --- day_gone --- */

var HEED_DAY_A = '(\\d{1,2})(?:st|nd|rd|th)?(?:\\s?[-–]\\s?(\\d{1,2})(?:st|nd|rd|th)?)?\\s+(?:of\\s+)?' + FAI_MONTH + '(?![\\p{L}])(?:,?\\s+(\\d{4}))?(?!\\d)';
var HEED_DAY_B = FAI_MONTH + '\\s+(\\d{1,2})(?:st|nd|rd|th)?(?:\\s?[-–]\\s?(\\d{1,2})(?:st|nd|rd|th)?)?(?:,?\\s+(\\d{4}))?(?![\\d:])';

/** The days named in some words. @param {string} words
 * @returns {{day: number, to: number, month: number, year: number, said: string, at: number}[]} */
function heedDays(words) {
  /** @type {{day: number, to: number, month: number, year: number, said: string, at: number}[]} */
  var out = [];
  var a = new RegExp('(?<![\\d.,:/€$£])' + HEED_DAY_A, 'giu'), b = new RegExp('(?<![\\p{L}\\d] ?)' + HEED_DAY_B, 'giu'), m;
  while ((m = a.exec(words))) out.push({ day: Number(m[1]), to: Number(m[2]) || 0, month: faiMonth(m[3]), year: Number(m[4]) || 0, said: m[0].trim(), at: m.index });
  b.lastIndex = 0;
  while ((m = b.exec(words))) {
    var from = m.index, end = from + m[0].length;
    if (!out.some(function (o) { return o.at < end && o.at + o.said.length > from; })) out.push({ day: Number(m[2]), to: Number(m[3]) || 0, month: faiMonth(m[1]), year: Number(m[4]) || 0, said: m[0].trim(), at: from });
  }
  return out.filter(function (d) { return !!faiDay(d.year || 2024, d.month, d.day); }).sort(function (x, y) { return x.at - y.at; });
}

/** A day the answer gives as coming that was over when it was written, as it is written, or ''.
 * @param {string} asked @param {string[]} lines @param {Date} now */
function heedGone(asked, lines, now) {
  if (!/\b(?:next|upcoming|coming|when(?:['’]s| is| are| does| do| can| will| should)|plan|book|schedule|remind|deadline|this (?:year|month|week|weekend|summer|winter|spring|autumn|fall))\b|следващ|предстоящ|\bкога\b|кога е|планирай|график/i.test(asked)
    || /\b(?:was|were|did|last|previous|history|historical|born|died|founded|began|started|used to|had|past|recap|summar\w+|happened|invoice|report)\b|\bбеше\b|минал|история/i.test(asked)) return '';
  var today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime(), gone = '', coming = false;
  lines.forEach(function (line) {
    heedDays(line).forEach(function (d) {
      if (!d.year) { coming = coming || false; return; }
      var at = /** @type {Date} */ (faiDay(d.year, d.month, d.to || d.day) || faiDay(d.year, d.month, d.day)).getTime();
      if (at >= today) { coming = true; return; }
      if (gone || today - at > 3 * 366 * 86400000) return;
      if (/\b(?:was|were|last|since|held|took place|ended|started|began|published|updated|as of|previous(?:ly)?|already|past|passed|over|until|till|founded|born|died|released|signed|opened|joined|introduced|announced|valid|according)\b|беше|последн|минал/iu.test(line) || /(?:\bfrom|(?<![а-я])от)\s*$/i.test(line.slice(0, d.at))) return;
      gone = d.said;
    });
  });
  return coming ? '' : gone;
}

/* --- step_gone --- */

/** A step the answer sends to and does not have, or null. @param {Element[]} bodies @param {string[]} lines @param {string} asked */
function heedStep(bodies, lines, asked) {
  if (/\b(?:step|стъпка)\s*\d/i.test(asked)) return null;
  /** @type {number[]} */
  var have = [];
  bodies.forEach(function (body) {
    body.querySelectorAll('ol').forEach(function (ol) {
      if (ol.closest('.sources-list, blockquote') || ol.children.length < 2) return;
      var from = Number(ol.getAttribute('start')) || 1;
      Array.prototype.forEach.call(ol.children, function (_, /** @type {number} */ i) { have.push(from + i); });
    });
  });
  lines.forEach(function (l) { var m = /^\W*(?:step|стъпка)\s+(\d{1,2})\b/i.exec(l); if (m && !/^\W*(?:step|стъпка)\s+\d+\s+(?:is|was|to|of)\b/i.test(l)) have.push(Number(m[1])); });
  var most = have.length ? Math.max.apply(null, have) : 0;
  if (have.length < 3 || most < 3) return null;
  var bad = 0;
  lines.forEach(function (l) {
    if (/\b(?:guide|manual|instructions|documentation|docs|page|video|article|their|wizard|level|phase|of the (?:setup|set-up)|out of|earlier|before this|previous (?:answer|message|list))\b/i.test(l)) return;
    var re = /(?<!^\W*)(?:\b(?:steps?)|стъпк[аи])\s+(\d{1,2})(?:\s*(?:-|–|to|and|or|и|до)\s*(\d{1,2}))?(?![\d.,]*\d|\s?(?:of|°|%|min|hours?|times))/giu, m;
    while ((m = re.exec(l))) [m[1], m[2]].forEach(function (n) { var k = Number(n); if (!bad && k && have.indexOf(k) < 0) bad = k; });
  });
  return bad ? { n: bad, most: most } : null;
}

/* --- conv_check --- */

/** Each measure: its kind, and what one of it is in the kind's own; degrees are worked out apart. @type {[RegExp, string, number, string][]} */
var HEED_UNITS = [
  [/^(?:km|kilomet(?:er|re)s?)$/i, 'long', 1000, 'km'], [/^(?:m|met(?:er|re)s?)$/i, 'long', 1, 'm'], [/^(?:cm|centimet(?:er|re)s?)$/i, 'long', 0.01, 'cm'], [/^(?:mm|millimet(?:er|re)s?)$/i, 'long', 0.001, 'mm'],
  [/^(?:mi|miles?)$/i, 'long', 1609.344, 'miles'], [/^(?:ft|feet|foot)$/i, 'long', 0.3048, 'ft'], [/^(?:inch(?:es)?|in)$/i, 'long', 0.0254, 'inches'], [/^(?:yd|yards?)$/i, 'long', 0.9144, 'yards'],
  [/^(?:kg|kilos?|kilograms?)$/i, 'heavy', 1000, 'kg'], [/^(?:g|grams?)$/i, 'heavy', 1, 'g'], [/^(?:lbs?|pounds?)$/i, 'heavy', 453.592, 'lb'], [/^(?:oz|ounces?)$/i, 'heavy', 28.3495, 'oz'],
  [/^(?:km\/h|kph|kmh)$/i, 'fast', 1, 'km/h'], [/^mph$/i, 'fast', 1.609344, 'mph'], [/^(?:hectares?|ha)$/i, 'wide', 10000, 'hectares'], [/^acres?$/i, 'wide', 4046.86, 'acres'],
  [/^(?:m²|m2|sqm|square met(?:er|re)s?)$/i, 'wide', 1, 'm²'], [/^(?:ft²|sq ?ft|square feet)$/i, 'wide', 0.092903, 'sq ft'],
  [/^(?:°\s?C|degrees Celsius|Celsius)$/i, 'warm', 1, '°C'], [/^(?:°\s?F|degrees Fahrenheit|Fahrenheit)$/i, 'warm', 2, '°F']
];
var HEED_NUM = '(-?\\d{1,3}(?:,\\d{3})+(?:\\.\\d+)?|-?\\d+(?:\\.\\d+)?)';
var HEED_UNIT = '(km\\/h|kph|kmh|mph|km|kilomet(?:er|re)s?|met(?:er|re)s?|cm|centimet(?:er|re)s?|mm|millimet(?:er|re)s?|miles?|mi|feet|foot|ft²|ft|inch(?:es)?|yards?|yd|kg|kilos?|kilograms?|grams?|g|lbs?|pounds?|oz|ounces?|hectares?|ha|acres?|m²|m2|sqm|square met(?:er|re)s?|sq ?ft|square feet|m|°\\s?[CF]|degrees Celsius|degrees Fahrenheit)';
var HEED_BOTH = new RegExp('(?<![\\d.,/$€£–-])' + HEED_NUM + '\\s?' + HEED_UNIT + '(?![\\p{L}\\d/²])\\s*(\\(|=|≈|→|(?:is|are|equals|or|, or)\\s)\\s*(?:(?:about|around|approximately|approx\\.?|roughly|nearly|almost|~|≈|i\\.e\\.|equal to|the same as)\\s*)?~?' + HEED_NUM + '\\s?' + HEED_UNIT + '(?![\\p{L}\\d/²])\\s*(?=(\\)|$|[.,;:!?]))', 'giu');

/** The first measure said in another that it is not, or null. @param {string[]} lines */
function heedConv(lines) {
  var bad = /** @type {{a: string, is: string, b: string} | null} */ (null);
  lines.forEach(function (line) {
    var m;
    HEED_BOTH.lastIndex = 0;
    while (!bad && (m = HEED_BOTH.exec(line))) {
      var ua = m[2], ub = m[5], paren = m[3] === '(';
      if (paren !== (m[6] === ')')) continue;
      var a = HEED_UNITS.filter(function (u) { return u[0].test(ua); })[0], b = HEED_UNITS.filter(function (u) { return u[0].test(ub); })[0];
      var x = houNumber(m[1]), y = houNumber(m[4]);
      if (!a || !b || a[1] !== b[1] || a[3] === b[3] || x == null || y == null) continue;
      // "or" may name another choice, and a kilometre or a metre is one of the same family said smaller.
      if (/^(?:,\s*)?or\s$/i.test(m[3]) && !/\b(?:about|around|approximately|roughly)\b/i.test(m[0])) continue;
      var is = a[1] === 'warm' ? (a[2] === 1 ? x * 9 / 5 + 32 : (x - 32) * 5 / 9) : x * a[2] / b[2];
      // Cooks and road signs round; so may an answer.
      var off = a[1] === 'warm' ? Math.abs(is - y) > (b[2] === 2 ? 12 : 7) : Math.abs(is - y) > Math.max(Math.abs(is) * 0.13, /\./.test(m[4]) ? 0.06 : 0.6);
      if (!off) continue;
      var round = Math.abs(is) >= 100 || a[1] === 'warm' ? Math.round(is) : Math.abs(is) >= 1 ? Math.round(is * 10) / 10 : Math.round(is * 1000) / 1000;
      var unit = /^°/.test(b[3]) ? b[3] : ' ' + b[3];
      bad = { a: m[1] + (/^°/.test(ua) ? '' : ' ') + ua, is: round.toLocaleString('en-GB', { maximumFractionDigits: 3 }) + unit, b: m[4] + unit };
    }
  });
  return bad;
}

/* --- quiz_hide --- */

var HEED_ANSWER = /^[\s*_(\[✅✔☑→-]*(?:the )?(?:correct )?(?:answers?|solution|отговори?|верен отговор)\s*(?:to \d+|\d+)?\s*[:–—-]/i;
var HEED_KEY = /^\W*(?:(?:the )?(?:answers?|answer key|solutions?|correct answers)|отговори|верни отговори)\W*$/i;

/** The parts of an answer that give a quiz's answers, each put in one part of its own. @param {Element} body @returns {HTMLElement[]} */
function heedAnswers(body) {
  /** @type {HTMLElement[]} */
  var out = [];
  var home = body.querySelector(':scope > .b-text') || body;
  var key = Array.prototype.filter.call(home.children, function (/** @type {Element} */ n) { return /^(?:H\d|P)$/.test(n.tagName) && HEED_KEY.test(n.textContent || ''); })[0];
  if (key) {
    var rest = [], n = key.nextElementSibling;
    // As far as the next heading of its size.
    while (n && !(/^H\d$/.test(n.tagName) && /^H\d$/.test(key.tagName) && n.tagName <= key.tagName)) { rest.push(n); n = n.nextElementSibling; }
    if (!rest.length) return [];
    var box = el('div', 'hee-answer');
    key.after(box);
    rest.forEach(function (x) { box.appendChild(x); });
    return [box];
  }
  home.querySelectorAll('p, li, td, details').forEach(function (block) {
    if (block.closest('.sources-list, .hee-answer') || block.tagName === 'LI' && block.querySelector(':scope > p')) return;
    var kids = Array.prototype.slice.call(block.childNodes), start = -1, begins = true;
    for (var i = 0; i < kids.length; i++) {
      var k = kids[i], words = k.textContent || '';
      if (k.nodeName === 'BR') { begins = true; continue; }
      if (!words.trim()) continue;
      // Bold "Answer" and its colon may be two parts.
      if (begins && HEED_ANSWER.test(words + (kids[i + 1] ? kids[i + 1].textContent || '' : ''))) { start = i; break; }
      begins = false;
    }
    if (start < 0) return;
    var span = el('span', 'hee-answer');
    kids[start].before(span);
    kids.slice(start).forEach(function (/** @type {Node} */ x) { if (!(x instanceof Element && x.matches('ul, ol, button'))) span.appendChild(x); });
    out.push(span);
  });
  return out.length >= 2 ? out : [];
}

/** @param {Element} body @param {HTMLElement[]} parts */
function heedQuiz(body, parts) {
  // Over the quiz, where it is read before the answers are.
  var row = el('div', 'apt-out hee-over'), b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small fai-text hee-quiz', 'Hide the answers')), many = parts.length > 1;
  b.type = 'button';
  parts.forEach(function (p) {
    var one = /** @type {HTMLButtonElement} */ (el('button', 'ctl small hee-show', many || p.tagName === 'SPAN' ? 'Show the answer' : 'Show the answers'));
    one.type = 'button';
    one.hidden = true;
    one.addEventListener('click', function () {
      p.hidden = !p.hidden;
      one.textContent = p.hidden ? one.textContent.replace('Hide', 'Show') : one.textContent.replace('Show', 'Hide');
      b.textContent = parts.some(function (x) { return x.hidden; }) ? 'Show all the answers' : 'Hide the answers';
    });
    p.before(one);
  });
  b.addEventListener('click', function () {
    var hide = !parts.some(function (x) { return x.hidden; });
    parts.forEach(function (p) {
      var one = /** @type {HTMLElement} */ (p.previousElementSibling);
      p.hidden = hide;
      one.hidden = !hide;
      one.textContent = String(one.textContent).replace('Hide', 'Show');
    });
    b.textContent = hide ? 'Show all the answers' : 'Hide the answers';
    if (hide) heedUsed('quiz_hide', 'hidden', String(parts.length));
  });
  row.appendChild(b);
  body.before(row);
}

/* --- dates_all --- */

/** The coming days of an answer, each with what it is for, in the order they come.
 * @param {Element[]} bodies @param {Date} now @returns {{title: string, line: string, from: number, to: number, whole: boolean}[]} */
function heedDates(bodies, now) {
  /** @type {{title: string, line: string, from: number, to: number, whole: boolean}[]} */
  var out = [];
  var today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime(), old = false;
  bodies.forEach(function (body) {
    body.querySelectorAll('li, tr, p, h3, h4, h5, h6').forEach(function (line) {
      if (line.closest('.sources-list, blockquote, pre, thead') || line.tagName === 'LI' && line.querySelector(':scope > p') || line.tagName === 'P' && line.closest('td')) return;
      var a = /** @type {HTMLElement | undefined} */ (Array.prototype.filter.call(line.querySelectorAll('a.smo-date'), function (/** @type {Element} */ x) { return x.closest('li, tr, p, h3, h4, h5, h6') === line; })[0]);
      if (a) {
        var is = smoWhat(a, a.textContent || '');
        out.push({ title: is.title, line: is.line, from: Number(a.dataset.from), to: Number(a.dataset.to), whole: false });
        return;
      }
      var c = /** @type {Element} */ (line.cloneNode(true));
      c.querySelectorAll('ul, ol').forEach(function (x) { x.remove(); });
      var d = heedDays(exaWords(c))[0];
      if (!d) return;
      if (d.year && d.year < now.getFullYear()) { old = true; return; }
      var at = faiDay(d.year || now.getFullYear(), d.month, d.day);
      if (at && !d.year && at.getTime() < today) at = faiDay(now.getFullYear() + 1, d.month, d.day);
      if (!at || at.getTime() < today) return;
      var end = d.to > d.day ? faiDay(at.getFullYear(), d.month, d.to) || at : at, what = smoWhat(line, d.said);
      out.push({ title: what.title, line: what.line || exaWords(c), from: at.getTime(), to: new Date(end.getFullYear(), end.getMonth(), end.getDate() + 1).getTime(), whole: true });
    });
  });
  // An answer that tells of the past gives days with no year that are nobody's plans.
  if (old) return [];
  return out.filter(function (d, i) { return !out.slice(0, i).some(function (o) { return o.from === d.from && o.title === d.title; }); });
}

/** @param {{title: string, line: string, from: number, to: number, whole: boolean}[]} dates */
function heedIcs(dates) {
  /** @param {number} at */
  var day = function (at) { var d = new Date(at); return d.getFullYear() + String(d.getMonth() + 1).padStart(2, '0') + String(d.getDate()).padStart(2, '0'); };
  var file = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Rouh//Chat//EN'];
  dates.forEach(function (d, i) {
    file.push('BEGIN:VEVENT', 'UID:' + d.from + '-' + i + '-' + Math.random().toString(36).slice(2) + '@rouh', 'DTSTAMP:' + smoIcsTime(Date.now()),
      d.whole ? 'DTSTART;VALUE=DATE:' + day(d.from) : 'DTSTART:' + smoIcsTime(d.from), d.whole ? 'DTEND;VALUE=DATE:' + day(d.to) : 'DTEND:' + smoIcsTime(d.to),
      smoIcsLine('SUMMARY', d.title), smoIcsLine('DESCRIPTION', d.line), 'END:VEVENT');
  });
  return file.concat('END:VCALENDAR', '').join('\r\n');
}

/* --- each_pays --- */

/** An amount in cents shared, and what is left over. @param {number} n @param {number} by @param {string} unit */
function heedShare(n, by, unit) {
  var cents = Math.round(n * 100), one = Math.floor(cents / by), left = cents - one * by;
  return { each: aptSaid(one / 100, unit), left: left ? aptSaid(left / 100, unit) : '' };
}

/** The one total an answer comes to, or null. @param {string[]} lines */
function heedTotal(lines) {
  var is = /** @type {{n: number, unit: string} | null} */ (null);
  lines.forEach(function (line) {
    if (!/\b(?:total|altogether|in all|comes to|adds up to)\b|(?:^|[^а-я])общо(?![а-я])/i.test(line) || /\bsub-?total\b|\b(?:per|each|a) (?:person|head|day|night|month|week|year)\b|\beach\b|на човек/i.test(line)) return;
    var here = aptMoney(line);
    if (here.length) is = { n: here[here.length - 1].n, unit: here[here.length - 1].unit };
  });
  return is;
}

/** How many the person said they are; 0 where it is not said, -1 where nobody else is spoken of. @param {string} asked */
function heedMany(asked) {
  var m = /\b(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten)\s+(people|persons|adults|friends|colleagues|guests|of us|couples|flatmates|roommates)\b|(\d{1,2})\s+(души|човека|приятели)/i.exec(asked);
  if (m) {
    var n = Number(m[1] || m[3]) || ['', '', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'].indexOf(String(m[1]).toLowerCase());
    // "With three friends" is four of you.
    if (/\b(?:with|and) (?:my |our )?(?:\d+|\p{L}+) (?:friends|colleagues|flatmates|roommates)/iu.test(asked)) n++;
    return /couples/i.test(m[2] || '') ? n * 2 : n;
  }
  return /\b(?:friends?|group|we|us|our|everyone|flatmates|roommates|colleagues|together|team|party|split|share)\b|приятели|заедно|(?:^|\s)ние(?:\s|$)|делим/i.test(asked) ? 0 : -1;
}

/** @param {Element} body @param {{n: number, unit: string}} total @param {number} many */
function heedEach(body, total, many) {
  var box = el('div', 'apt-ready hee-each'), b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small apt-when hee-pay', 'What does each of us pay?'));
  b.type = 'button';
  b.addEventListener('click', function () {
    var label = el('label', null, 'How many of you'), num = /** @type {HTMLInputElement} */ (el('input', 'apt-time hee-many')), out = el('p');
    num.type = 'number';
    num.min = '1';
    num.max = '99';
    num.inputMode = 'numeric';
    num.value = String(many >= 2 ? many : 2);
    out.setAttribute('role', 'status');
    var say = function () {
      var n = Math.floor(Number(num.value));
      out.textContent = '';
      if (!(n >= 1 && n <= 99)) return;
      var got = heedShare(total.n, n, total.unit);
      out.append('Each pays ', el('strong', null, got.each), (got.left ? ', and ' + got.left + ' is left over.' : '.'));
    };
    num.addEventListener('input', say);
    label.appendChild(num);
    box.textContent = '';
    box.append(label, out);
    say();
    num.focus();
    num.select();
    heedUsed('each_pays', 'asked', '');
  });
  box.appendChild(b);
  body.after(box);
}

/* --- under an answer --- */

/** A line under the last answer, with a press that writes to Rouh. @param {Element} turn @param {string} name @param {string} says @param {string} press @param {string} words */
function heedLine(turn, name, says, press, words) {
  var bodies = answerBodies(turn), at = bodies[bodies.length - 1];
  if (!at || turn.querySelector('.fai-line[data-fai="' + name + '"]')) return;
  var p = el('div', 'fai-line'), b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small fai-ask hee-ask', press));
  p.dataset.fai = name;
  p.setAttribute('role', 'status');
  b.type = 'button';
  b.addEventListener('click', function () {
    houPut(words);
    // What is wrong stays said while the answer is there, and where the request went is said where it was pressed: a
    // tester took the press for the asking itself.
    b.replaceWith(el('span', 'hee-put', 'Your request is in the message box, ready to send.'));
    heedUsed(name, 'asked', '');
  });
  p.append(el('span', null, says), b);
  at.after(p);
  houSeen(p, name, 'seen', heedUsed);
}

var HEED_DONE = new WeakSet();

function heedDress() {
  var all = answersDone(), last = all[all.length - 1];
  all.forEach(function (turn) {
    var fresh = false, bodies = answerBodies(turn);
    bodies.forEach(function (body) {
      var at = body.querySelector(':scope > .b-text') || body;
      if (HEED_DONE.has(at) || !at.textContent) return;
      HEED_DONE.add(at);
      fresh = true;
      var raw = String(/** @type {any} */ (body).__raw || '');
      if (heedOn('marks_gone') && /【\d+(?::\d+)?†|oaicite:|cite|citeturn\d/.test(raw)) houSeen(at.lastElementChild || at, 'marks_gone', 'read', heedUsed);
      var head = heedOn('head_clean') && /^ {0,3}#{2,6}[\p{L}\p{N}*]|^#{1,6} .* #+\s*$|\n={3,}\s*(?:\n|$)|[^\n]\n-{3,}\s*(?:\n|$)/mu.test(raw) && at.querySelector('h3, h4, h5, h6, hr');
      if (head) houSeen(head, 'head_clean', 'read', heedUsed);
      var ref = heedOn('refs_linked') && /^ {0,3}\[[^\]^\n]+\]:\s*<?https?:/m.test(raw) && at.querySelector('a[href^="http"]');
      if (ref) houSeen(ref, 'refs_linked', 'read', heedUsed);
      var even = at.querySelector('.hee-even');
      if (even) houSeen(even, 'rows_even', 'read', heedUsed);
    });
    if (!fresh || !bodies.length) return;
    var asked = exaAsked(turn), body = bodies[bodies.length - 1], lines = aptLines(bodies), stamp = Number(/** @type {any} */ (turn).__at || turn.getAttribute('data-at') || 0);
    var now = stamp ? new Date(stamp * 1000) : new Date();
    if (heedOn('dates_all') && !turn.querySelector('.hee-dates')) {
      // What is still to come today, whenever the answer was written.
      var dates = heedDates(bodies, new Date());
      if (dates.length >= 2 && dates.length <= 60) {
        var a = /** @type {HTMLAnchorElement} */ (el('a', 'ctl small fai-text hee-dates', 'Save all ' + dates.length + ' dates as a calendar file'));
        a.href = 'data:text/calendar;charset=utf-8,' + encodeURIComponent(heedIcs(dates));
        a.download = dates.length + ' dates from Rouh.ics';
        var out = aptOut(body), told = el('p', 'hee-saved');
        told.setAttribute('role', 'status');
        // Said, and it stays said: a tester pressed twice and did not know that there was a file (trial 4603).
        a.addEventListener('click', function () {
          told.textContent = 'Saved in your downloads as “' + a.download + '”. Open it, and your calendar offers to add them all.';
          window.setTimeout(function () { a.remove(); });
          heedUsed('dates_all', 'saved', String(dates.length));
        });
        out.append(a, told);
      }
    }
    if (heedOn('each_pays') && !turn.querySelector('.hee-each')) {
      var many = heedMany(asked), total = many !== -1 && many !== 1 ? heedTotal(lines) : null;
      if (total && total.n > 0 && !/\b(?:per person|each (?:of you )?pays?|a head|per head|(?:€|\$|£)[\d.,]+ each)\b|на човек/i.test(lines.join('\n'))) heedEach(body, total, many);
    }
    if (heedOn('food_said')) {
      // What was said once in a chat holds for every answer after it, and stays said further up: an answer somebody could
      // be ill from never looks safe because the chat went on.
      var mine = $('transcript') ? Array.prototype.filter.call(/** @type {HTMLElement} */ ($('transcript')).querySelectorAll('.turn.user'), function (/** @type {Element} */ u) {
        return !!(u.compareDocumentPosition(turn) & 4); }).map(function (/** @type {Element} */ u) {
        return answerBodies(u).map(function (x) { return String(/** @type {any} */ (x).__raw || x.textContent || ''); }).join('\n'); }).join('\n').slice(-6000) : asked;
      var food = heedFood(bodies, mine);
      if (food) {
        var few = heedList(food.has.slice(0, 4)), diet = food.said.filter(function (s) { return /^veg/.test(s); })[0], none = diet && food.said.length === 1 ? diet : 'no ' + heedList(food.said.filter(function (s) { return s !== diet; }));
        heedLine(turn, 'food_said', 'You said ' + none + ', and this has ' + few + '.', diet && food.said.length === 1 ? 'Ask for a ' + diet + ' one' : 'Ask for it without ' + heedList(food.said.filter(function (s) { return s !== diet; }).slice(0, 2)),
          (/\b(?:i am|i['’]m) allergic\b|алерги(?:чен|чна) съм/i.test(mine) ? 'I am allergic and said ' : 'I said ') + none + ', and your answer has ' + few + '. Change it so there is none, and check everything else in it too.');
      }
    }
    var next = turn.nextElementSibling;
    while (next && !next.classList.contains('user')) next = next.nextElementSibling;
    if (turn !== last || next) return;
    if (heedOn('day_gone')) {
      var gone = heedGone(asked, lines, now), day = now.getDate() + ' ' + FAI_MONTHS[now.getMonth()] + ' ' + now.getFullYear();
      if (gone) heedLine(turn, 'day_gone', gone + ' has already passed.', 'Ask for the next one',
        gone + ' has already passed: today is ' + day + '. What is the next one from today? Look it up, and say where you found it.');
    }
    if (heedOn('step_gone')) {
      var step = heedStep(bodies, lines, asked);
      if (step) heedLine(turn, 'step_gone', 'There is no step ' + step.n + ' here: the last one is ' + step.most + '.', 'Ask which one is meant',
        'Your steps send me to step ' + step.n + ', and the last one is ' + step.most + '. Which one do you mean? Write the steps again with the right numbers.');
    }
    if (heedOn('conv_check')) {
      var conv = heedConv(lines);
      if (conv) heedLine(turn, 'conv_check', conv.a + ' is ' + conv.is + ', not ' + conv.b + '.', 'Ask to put it right',
        conv.a + ' is ' + conv.is + ', not ' + conv.b + '. Put it right, and check every other measure in your answer.');
    }
  });
}

/** The quizzes, before the screen is painted: their button stands over the answer, and later it would push it down. */
function heedQuizzes() {
  answersDone().forEach(function (turn) {
    var bodies = answerBodies(turn), body = bodies[bodies.length - 1], at = body && (body.querySelector(':scope > .b-text') || body);
    if (!at || HEED_QUIZ.has(at) || !at.textContent) return;
    HEED_QUIZ.add(at);
    // The answer was drawn again: the button over it held parts that are gone.
    turn.querySelectorAll('.hee-over').forEach(function (x) { x.remove(); });
    if (!/\b(?:quiz|trivia|test me|practi[cs]e|exercises?|flash ?cards?|riddles?|questions? (?:to|for|about|on)|exam|mock)\b|тест|викторина|упражнения|гатанки|въпроси/i.test(exaAsked(turn))) return;
    var parts = heedAnswers(body);
    if (parts.length) heedQuiz(body, parts);
  });
}

var HEED_QUIZ = new WeakSet();

if (heedOn('quiz_hide') && $('transcript')) (function () {
  var due = 0;
  function soon() { if (!due) due = window.requestAnimationFrame(function () { due = 0; heedQuizzes(); }); }
  new MutationObserver(soon).observe(/** @type {HTMLElement} */ ($('transcript')), { childList: true, subtree: true });
  soon();
}());

if (HEED.length && $('transcript')) (function () {
  var timer = 0;
  // After the lines of the nights before, and the dates they make a press (`smoDates`).
  new MutationObserver(function () { window.clearTimeout(timer); timer = window.setTimeout(heedDress, 1650); })
    .observe(/** @type {HTMLElement} */ ($('transcript')), { childList: true, subtree: true });
  window.setTimeout(heedDress, 1950);
}());

/* --- the message box: bank_card, box_clear --- */

/** The first bank card number in some words, or null: its length and beginning, how it is grouped, and its last digit
 * worked out from the rest, as shops check it. @param {string} words */
function heedCard(words) {
  var re = /(?<![\d\p{L}./_=-]|[+#]\s?)(?:\d{4}([ -]?)\d{4}\1\d{4}\1\d{4}|3[47]\d{2}([ -]?)\d{6}\2\d{5})(?![\d\p{L}_-]|[.,]\d)/gu, m;
  while ((m = re.exec(words))) {
    var d = m[0].replace(/\D/g, '');
    if (!/^(?:4\d{15}|5[1-5]\d{14}|2[2-7]\d{14}|6(?:011|5\d\d)\d{12}|3[47]\d{13})$/.test(d) || /^(\d)\1+$/.test(d)) continue;
    var sum = 0;
    for (var i = 0; i < d.length; i++) { var n = Number(d[d.length - 1 - i]); if (i % 2) n = n > 4 ? n * 2 - 9 : n * 2; sum += n; }
    if (sum % 10 === 0) return { found: m[0], at: m.index, end: d.slice(-4) };
  }
  return null;
}

if (heedOn('bank_card')) (function () {
  var box = handyBox(), form = $('composer'), row = box && form ? exaRow('hee-card', 'Leave only the last 4') : null;
  if (!box || !form || !row) return;
  var t = box, r = row, passed = '', warned = '';
  var look = function () {
    var got = heedCard(t.value);
    r.row.hidden = !got || got.found === passed;
    if (!got) { passed = ''; warned = ''; }
    if (r.row.hidden) return null;
    if (warned !== /** @type {{found: string}} */ (got).found) r.says.textContent = 'This is a bank card number. A chat keeps every word you send.';
    houSeen(r.row, 'bank_card', 'seen', heedUsed);
    return got;
  };
  t.addEventListener('input', look);
  r.go.addEventListener('click', function () {
    for (var got = heedCard(t.value), n = 0; got && n < 9; got = heedCard(t.value), n++) warmPut(t, got.at, got.at + got.found.length, 'card ending ' + got.end);
    look();
    growInput();
    heedUsed('bank_card', 'hidden', '');
  });
  /** Held back once, so a number pasted and sent in one go is seen first; sent again, it goes. @param {Event} e */
  var hold = function (e) {
    var got = look();
    if (!got) return;
    if (warned === got.found) { passed = got.found; r.row.hidden = true; return; }
    warned = got.found;
    r.says.textContent = 'This is a bank card number, so it was not sent yet. Send again to send it as it is.';
    e.preventDefault();
    e.stopImmediatePropagation();
    t.focus();
  };
  document.addEventListener('submit', function (e) { if (e.target === form) hold(e); }, true);
}());

if (heedOn('box_clear') && $('bigBox') && $('bigBoxArea')) (function () {
  var area = /** @type {HTMLTextAreaElement} */ ($('bigBoxArea')), send = $('bigBoxSend'), dlg = /** @type {HTMLDialogElement} */ ($('bigBox')), lost = '';
  var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small hee-clear', 'Clear'));
  b.type = 'button';
  if (send) send.before(b);
  var draw = function () {
    if (area.value) lost = '';
    b.hidden = !area.value && !lost;
    b.textContent = lost ? 'Put it back' : 'Clear';
  };
  b.addEventListener('click', function () {
    var words = lost, was = area.value;
    area.value = words;
    lost = words ? '' : was;
    area.dispatchEvent(new Event('input', { bubbles: true }));
    area.focus();
    if (!words) heedUsed('box_clear', 'cleared', '');
  });
  area.addEventListener('input', draw);
  new MutationObserver(function () { if (dlg.open) { lost = ''; draw(); } }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
}());

/* --- Connections: steps_read --- */

/** The message that steps_send copies, to read before it is sent. @param {HTMLElement} section */
function heedSteps(section) {
  var send = section.querySelector('.apt-send'), have = section.querySelector('.hee-steps'), top = send && send.closest('.hou-top');
  if (!send || !top) { if (have) have.remove(); return; }
  if (have) return;
  var fold = /** @type {HTMLDetailsElement} */ (el('details', 'fai-sees hee-steps')), text = el('p', 'hee-steps-text');
  fold.append(el('summary', null, 'Read the steps you would send'), text);
  fold.addEventListener('toggle', function () {
    if (!fold.open) return;
    // Read as it stands now: the page's steps change with what is chosen on it.
    // A long address is shown by its beginning: what is copied has it whole.
    text.textContent = aptSteps(section.dataset.section || '', section).replace(/https:\/\/\S{70,}/g, function (u) { return u.slice(0, 34) + '… (a long link, whole in the message)'; });
    heedUsed('steps_read', 'opened', section.dataset.section || '');
  });
  top.after(fold);
}

if (heedOn('steps_read') && $('settingsView')) (function () {
  var timer = 0;
  var look = function () {
    var section = /** @type {HTMLElement | null} */ (document.querySelector('#settingsView .settings-section:not([hidden])'));
    if (section && section.offsetParent && APT_FAR[section.dataset.section || '']) heedSteps(section);
  };
  new MutationObserver(function () { window.clearTimeout(timer); timer = window.setTimeout(look, 220); })
    .observe(/** @type {HTMLElement} */ ($('settingsView')), { attributes: true, attributeFilter: ['hidden'], childList: true, subtree: true });
  [600, 1800, 4300].forEach(function (ms) { window.setTimeout(look, ms); });
}());

/* --- as you type: percent_typed, from_typed, yearly_typed, split_typed, rate_typed --- */

/** What was typed, and the same without the end of its question: "3 nights at €120 in total?" and "10 working days
 * from 3 March. Which day is that?" ask what they come to as well (seen in trial 4600). @param {string} before */
function heedAsked(before) {
  var bare = before.replace(/\s*(?:,?\s*(?:in total|altogether|in all|please|общо|моля))?\s*\?*\s*$/i, '');
  var last = /^([\s\S]*\S)\s*[.,;:]\s+(?:so,?\s+)?(?:which|what|when|how|кой|коя|кога|колко|какво)(?![\p{L}])[^.!?\n]{0,60}\?*\s*$/iu.exec(before);
  return [before, bare, last ? last[1] : ''].filter(function (w, i, all) { return w && all.indexOf(w) === i; });
}

/** @param {string} name @param {(before: string, today: Date) => {says: string, write?: string} | null} read */
function heedTyped(name, read) {
  if (heedOn(name)) houTyped(name, 'Write it in', function (before) {
    var got = heedAsked(before.slice(-300)).reduce(function (/** @type {ReturnType<typeof read>} */ had, words) { return had || read(words, new Date()); }, null);
    return got ? { says: got.says, write: (/\s$/.test(before) ? '' : ' ') + '(' + (got.write || got.says) + ')' } : null;
  }, heedUsed);
}

/** The money at the end of an expression's match, from the four groups of APT_SUM. @param {RegExpExecArray} m @param {number} at */
function heedMoney(m, at) {
  var n = houNumber(m[at + 1] || m[at + 2] || '');
  return n == null || !(n > 0) ? null : { n: n, unit: aptUnit(m[at] || m[at + 3] || '') };
}

/** @param {number} n */
function heedRound(n) { return (Math.round(n * 100) / 100).toLocaleString('en-GB', { maximumFractionDigits: 2 }); }

var HEED_AMOUNT = '([€$£]?)\\s?(\\d[\\d.,\\u00a0]*\\d|\\d)\\s?(€|\\$|£|лв\\.?|лева|евро|euros?|dollars?|pounds?|EUR|USD|GBP)?';

/** @param {string} before @returns {{says: string, write?: string} | null} */
function heedPercent(before) {
  var m = new RegExp('(?<![\\d.,])(\\d{1,3}(?:[.,]\\d{1,2})?)\\s?(?:%|percent|per cent|процента?)\\s+(?:of|от)\\s+(?:the\\s+)?' + HEED_AMOUNT + '\\s?$', 'iu').exec(before), n, k;
  if (m) {
    n = houNumber(m[3]);
    var p = Number(m[1].replace(',', '.'));
    if (n == null || !n || !p) return null;
    var is = n * p / 100, unit = m[2] || m[4] ? aptUnit(m[2] || m[4]) : '';
    return { says: unit ? aptSaid(is, unit) : heedRound(is) };
  }
  var about = /\b(?:percent(?:age)?|per cent)\b|%|процент/i.test(before.slice(-160));
  m = new RegExp('(?<![\\d.,])(\\d[\\d.,]*\\d|\\d)\\s+(?:is\\s+)?(?:out of|of|от)\\s+(\\d[\\d.,]*\\d|\\d)(?:\\s+(?:in|as a)\\s+(?:percent(?:age)?|per cent|%))?\\s?$', 'i').exec(before);
  if (m && about) {
    n = houNumber(m[1]);
    k = houNumber(m[2]);
    return n != null && k ? { says: heedRound(n / k * 100) + '%' } : null;
  }
  var moved = /\b(?:increase|change|gr[eo]wn?|growth|rise|rose|risen|went|gone|raise|drop(?:ped)?|fell|fallen|decrease|cut|up|down|more|less|cheaper|dearer|difference)\b|увелич|намал|ръст|промяна|скочи|падна/i.test(before.slice(-160));
  m = about || moved ? new RegExp('(?:\\bfrom|(?<![а-я])от)\\s+' + HEED_AMOUNT + '\\s+(?:to|на|до)\\s+' + HEED_AMOUNT + '(?:\\s+(?:in|as a)\\s+(?:percent(?:age)?|per cent|%))?\\s?$', 'iu').exec(before) : null;
  if (!m) return null;
  n = houNumber(m[2]);
  k = houNumber(m[5]);
  // Hours, years and ages go from one to another too: only money, or a change that is spoken of in percent.
  if (n == null || k == null || !n || n === k || !about && !(m[1] || m[3] || m[4] || m[6])) return null;
  var by = (k - n) / n * 100;
  return { says: heedRound(Math.abs(by)) + '% ' + (by > 0 ? 'more' : 'less') };
}

/** The day so long before or after another. @param {string} before @param {Date} today @returns {{says: string, write?: string} | null} */
function heedFrom(before, today) {
  var m = /(?<![\d.,/])(\d{1,3}|an?|one|two|three|four|five|six|ten)\s+(?:(working|business|work|calendar|работни|работен)\s+)?(days?|weeks?|months?|years?|дни|ден|седмици|седмица|месеца?|години|година)\s+(from|after|before|since|prior to|след|преди|от)\s+([^.!?\n]{3,34}?)\s?$/i.exec(before);
  if (!m) return null;
  var n = Number(m[1]) || HOU_COUNT[m[1].toLowerCase()] || (/^ten$/i.test(m[1]) ? 10 : 0), words = m[5].replace(/^(?:the|on)\s+/i, ''), at = /** @type {Date | null} */ (null);
  if (!n) return null;
  var y = today.getFullYear(), start = new Date(y, today.getMonth(), today.getDate()), found = heedDays(words)[0], bg = FAI_CYR.test(m[0]);
  /** The nearest to today of the same day in three years. @param {number} month @param {number} day */
  var near = function (month, day) {
    return [y - 1, y, y + 1].map(function (k) { return faiDay(k, month, day); }).filter(Boolean).sort(function (a, b) {
      return Math.abs(/** @type {Date} */ (a).getTime() - start.getTime()) - Math.abs(/** @type {Date} */ (b).getTime() - start.getTime()); })[0] || null;
  };
  if (found && !found.to) {
    var rest = words.replace(found.said, '').replace(/^(?:mon|tues|wednes|thurs|fri|satur|sun)day,?/i, '').trim();
    if (rest) return null;
    at = found.year ? faiDay(found.year, found.month, found.day) : near(found.month, found.day);
  } else if (/^(?:next\s+)?(?:mon|tues|wednes|thurs|fri|satur|sun)day$/i.test(words)) {
    var day = FAI_DAYS.map(function (d) { return d.toLowerCase(); }).indexOf(words.replace(/^next\s+/i, '').toLowerCase());
    at = new Date(y, today.getMonth(), today.getDate() + ((day - today.getDay() + 7) % 7 || 7));
  } else if (/^(?:tomorrow|утре)$/i.test(words)) at = new Date(y, today.getMonth(), today.getDate() + 1);
  else if (/^(?:today|now|днес|сега)$/i.test(words) && m[2]) at = start;
  else APT_FEASTS.some(function (f) {
    var is = f[0].exec(words);
    if (!is || is[0].length !== words.length) return false;
    at = near(f[1], f[2]);
    return true;
  });
  if (!at) return null;
  var back = /^(?:before|prior|преди)/i.test(m[4]) ? -1 : 1, unit = m[3].toLowerCase(), d = /** @type {Date} */ (at), work = !!m[2] && !/^cal/i.test(m[2]) && /^(?:d|д)/.test(unit);
  if (work) for (var left = n; left > 0;) { d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + back); if (d.getDay() % 6) left--; }
  else if (/^(?:d|д)/.test(unit)) d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + back * n);
  else if (/^(?:w|с)/.test(unit)) d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + back * n * 7);
  else {
    // The 31st of a month that has 30 days is its last day.
    var by = back * n * (/^(?:y|г)/.test(unit) ? 12 : 1), first = new Date(d.getFullYear(), d.getMonth() + by, 1), most = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
    d = new Date(first.getFullYear(), first.getMonth(), Math.min(d.getDate(), most));
  }
  if (Math.abs(d.getFullYear() - y) > 60) return null;
  var says = d.toLocaleDateString(bg ? 'bg-BG' : 'en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).replace(',', '');
  return { says: says + (work ? (bg ? ' (празниците не са проверени)' : ' (public holidays not checked)') : ''), write: says };
}

/** A price for a year, or a yearly one for a month. @param {string} before @returns {{says: string, write?: string} | null} */
function heedYearly(before) {
  var m = new RegExp('(?<![\\p{L}\\d.,])' + APT_SUM + '\\s*(?:(?:an?|per|each|every|\\/|на)\\s*)(month|mo|week|wk|day|year|yr|месец|седмица|ден|година)\\s?$', 'iu').exec(before), is = m ? heedMoney(m, 1) : null;
  if (!m || !is) return null;
  var per = m[5].toLowerCase(), bg = FAI_CYR.test(per), unit = is.unit;
  if (/^(?:y|г)/.test(per)) return { says: aptSaid(is.n / 12, unit) + (bg ? ' на месец' : ' a month') };
  return { says: aptSaid(is.n * (/^(?:mo|м)/.test(per) ? 12 : /^(?:w|с)/.test(per) ? 52 : 365), unit) + (bg ? ' на година' : ' a year') };
}

/** Each one's part of an amount. @param {string} before @returns {{says: string, write?: string} | null} */
function heedSplit(before) {
  var many = '(\\d{1,2}|two|three|four|five|six|seven|eight|nine|ten|двама|трима|четирима|петима|шестима)', who = '(?:\\s*(?:ways?|people|persons|friends|of us|parts|души|човека|приятели))?';
  var split = '(?:split|divided?|shared?|раздел\\p{L}*|дел\\p{L}*)', by = '(?:\\s+(?:between|among(?:st)?|by|into|in|with|for|на|между|за))?\\s+(?:the\\s+)?';
  var a = new RegExp('(?:^|[^\\p{L}])' + split + '\\s+(?:the\\s+bill\\s+of\\s+|a\\s+|the\\s+)?' + HEED_AMOUNT + '(?:\\s+bill)?' + '\\s+(?:between|among(?:st)?|by|into|in|на|между|за)\\s+(?:the\\s+)?' + many + who + '\\s?$', 'iu').exec(before);
  var b = a ? null : new RegExp('(?<![\\p{L}\\d.,])' + HEED_AMOUNT + '\\s+' + split + by + many + who + '\\s?$', 'iu').exec(before);
  var m = a || b, n = m ? houNumber(m[2]) : null;
  if (!m || !n) return null;
  var names = ['', '', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'], bg = ['', '', 'двама', 'трима', 'четирима', 'петима', 'шестима'], w = m[4].toLowerCase();
  var by2 = Number(w) || Math.max(names.indexOf(w), bg.indexOf(w)), unit = m[1] || m[3] ? aptUnit(m[1] || m[3]) : '';
  if (by2 < 2) return null;
  var got = heedShare(n, by2, unit || '€'), plain = function (/** @type {string} */ s) { return unit ? s : s.replace('€', ''); }, each = FAI_CYR.test(m[0].replace(m[3] || '', '')) ? ' на човек' : ' each';
  return { says: plain(got.each) + each + (got.left ? (each === ' each' ? ', and ' + plain(got.left) + ' is left over' : ', остават ' + plain(got.left)) : ''), write: plain(got.each) + each };
}

/** So many of something at a price. @param {string} before @returns {{says: string, write?: string} | null} */
function heedRate(before) {
  var a = new RegExp('(?<![\\p{L}\\d.,€$£])(\\d{1,5}(?:[.,]\\d{1,2})?)\\s+((?:\\p{L}+[ -])?\\p{L}{2,14})\\s+(?:at|@|x|×|по)\\s+' + APT_SUM + '(?:\\s*(?:each|apiece|(?:an?|per|\\/|на)\\s*(\\p{L}{2,12})|всеки))?\\s?$', 'iu').exec(before);
  /** @param {string} s one word for one of it */
  var stem = function (s) { return s.toLowerCase().replace(/^hrs?$/, 'hour').replace(/^(?:часа|час)$/, 'час').replace(/^(?:нощувк[аи]|нощ[иа]?)$/, 'нощ').replace(/^(?:дни|ден)$/, 'ден').replace(/s$/, ''); };
  var n = 0, is = /** @type {{n: number, unit: string} | null} */ (null);
  if (a) {
    // "2 rooms for 3 nights at €120" is not settled by its last count, and a time of day is no price.
    if (/\d\s+\p{L}+\s+(?:for|x|×|and|за|и)\s+$/iu.test(before.slice(0, a.index))) return null;
    if (a[7] && stem(a[7]) !== stem(a[2].split(/[ -]/).pop() || '') && !/^(?:person|piece|unit|one|човек|брой)$/i.test(a[7])) return null;
    n = houNumber(a[1]) || 0;
    is = heedMoney(a, 3);
  } else {
    var b = new RegExp('(?<![\\p{L}\\d.,])' + APT_SUM + '\\s*(?:an?|per|\\/|на)\\s*(\\p{L}{2,12})\\s+(?:for|x|×|за)\\s+(\\d{1,5}(?:[.,]\\d{1,2})?)\\s+(\\p{L}{2,12})\\s?$', 'iu').exec(before);
    if (!b || stem(b[5]) !== stem(b[7])) return null;
    n = houNumber(b[6]) || 0;
    is = heedMoney(b, 1);
  }
  return n > 1 && is ? { says: aptSaid(n * is.n, is.unit) } : null;
}

heedTyped('percent_typed', heedPercent);
heedTyped('from_typed', heedFrom);
heedTyped('yearly_typed', heedYearly);
heedTyped('split_typed', heedSplit);
heedTyped('rate_typed', heedRate);
