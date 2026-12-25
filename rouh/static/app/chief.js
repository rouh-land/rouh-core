/* The person's next message, drafted for them, on their own side of the chat (`rouh/chief_of_staff.py`).

   Petar, 25 December 2026: "every time a tasks stops working - either completes or stops or struggles or
   something else, I have to decide what to do and act on it." So when work reports back in a chat, the message
   they would most probably send next stands under the report, on the right where their messages are, dashed and
   unfilled because it is not sent. Send, Love it, send, or Edit in place; or their own words in the usual box,
   which replace it. Sent, it is an ordinary message of theirs.

   - It is one node, always the last thing in the conversation (`chiefNode`, `newTurn`). While it is on its way
     one quiet line stands there and says about how long that takes.
   - It never touches the box, what is typed in it, or the scroll of somebody who is reading or typing.
   - Where it is ready it takes the place of the report's own suggested replies (`cos-replaced`).
   - A message Rouh sent for them, which they allow in Settings, is marked so, and a run of them with the reports
     they answered folds into one line (`chiefFolds`). */
import { el } from 'app/helpers.js';
import { draftSend } from 'app/controls.js';
import { keepEnd, transcriptEl, updateJump } from 'app/transcript.js';

/** @typedef {{ id: number, report: number, state: 'trying' | 'writing' | 'ready', text?: string, about?: number }} ChiefDraft */

/** What they changed in a draft so far, by its number (kept through Back), and which folds they opened. */
var C = { kept: /** @type {Record<string, string>} */ ({}), open: /** @type {Record<string, boolean>} */ ({}) };

var CHEVRON = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"' +
  ' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';

/** The draft, or the line saying one is on its way, where it stands in `host`: whatever is said goes above it.
 *  Read off the screen and never remembered, because a chat of the strip is put back as it was with its own.
 *  @param {HTMLElement | null} host */
export function chiefNode(host) {
  return /** @type {HTMLElement | null} */ (host ? host.querySelector(':scope > .cos-draft, :scope > .cos-wait') : null);
}

/** The server's word on what stands on their side of the chat on screen: a draft, one on its way, or nothing.
 *  @param {ChiefDraft | null | undefined} draft @param {boolean} [quiet] drawn with the chat: nothing is scrolled */
export function chiefState(draft, quiet) {
  var host = transcriptEl();
  if (!host) return;
  var had = chiefNode(host);
  var mark = draft ? draft.id + ':' + draft.state : '';
  // Told again what is already there, by a socket opened again or another tab: an open edit stays open.
  if (had && had.getAttribute('data-draft') === mark) return;
  if (had) had.remove();
  if (!draft) return;
  var node = draft.state === 'ready' ? ready(draft) : wait(draft);
  node.setAttribute('data-draft', mark);
  host.appendChild(node);
  if (draft.state === 'ready') {
    var turn = host.querySelector('.turn.assistant[data-msg="' + Number(draft.report) + '"]');
    if (turn) turn.classList.add('cos-replaced');
  }
  if (quiet) return;
  // Following the end goes on as it was; somebody reading further up is not moved.
  keepEnd();
  updateJump();
}

/** The same, from a chat as it was read back: the report it answers carries it.
 *  @param {any[]} entries @param {boolean} [quiet] */
export function chiefFrom(entries, quiet) {
  var found = null;
  (entries || []).forEach(function (e) { if (e && e.chief) found = e.chief; });
  chiefState(found, quiet);
}

/** It is gone the moment they say something, before the server has said so. */
document.addEventListener('rouh:said', function () {
  var had = chiefNode(transcriptEl());
  if (had) had.remove();
});

/** @param {ChiefDraft} draft */
function wait(draft) {
  var about = ', about ' + (Number(draft.about) || 1) + ' min';
  var node = el('div', 'cos-wait', (draft.state === 'trying' ? 'Trying the result to draft your reply' : 'Drafting your reply') + about);
  node.setAttribute('role', 'status');
  return node;
}

/** @param {string} text @param {string} cls @param {() => void} press */
function button(text, cls, press) {
  var b = /** @type {HTMLButtonElement} */ (el('button', 'cos-btn ' + cls, text));
  b.type = 'button';
  b.addEventListener('click', press);
  return b;
}

/** @param {ChiefDraft} draft */
function ready(draft) {
  var words = String(draft.text || '');
  var node = el('div', 'cos-draft');
  node.setAttribute('role', 'group');
  node.setAttribute('aria-label', 'Your next message, drafted, not sent');

  /** @param {string} text @param {'sent' | 'loved' | 'edited'} choice */
  function go(text, choice) {
    // Sent, `rouh:said` takes this down and the message is drawn in its place.
    draftSend(text, { draft: draft.id, choice: choice });
  }

  function view() {
    node.className = 'cos-draft';
    node.textContent = '';
    node.appendChild(el('div', 'cos-label', 'Drafted for you, not sent'));
    node.appendChild(el('div', 'cos-words', words));
    var acts = el('div', 'cos-acts');
    acts.appendChild(button(C.kept[draft.id] && C.kept[draft.id] !== words ? 'Go on editing' : 'Edit', 'cos-edit', edit));
    acts.appendChild(button('Love it, send', 'cos-love', function () { go(words, 'loved'); }));
    acts.appendChild(button('Send', 'cos-send', function () { go(words, 'sent'); }));
    node.appendChild(acts);
  }

  function edit() {
    node.className = 'cos-draft cos-editing';
    node.textContent = '';
    var box = /** @type {HTMLTextAreaElement} */ (el('textarea', 'cos-words'));
    box.value = C.kept[draft.id] || words;
    box.setAttribute('aria-label', 'Your message');
    var grow = function () { box.style.height = 'auto'; box.style.height = (box.scrollHeight + 3) + 'px'; };
    var send = button('Send', 'cos-send', function () { if (box.value.trim()) go(box.value.trim(), 'edited'); });
    box.addEventListener('input', function () {
      C.kept[draft.id] = box.value;
      send.disabled = !box.value.trim();
      grow();
    });
    box.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); send.click(); }
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); back(); }
    });
    var back = function () {
      view();
      var first = /** @type {HTMLElement | null} */ (node.querySelector('.cos-edit'));
      if (first) first.focus({ preventScroll: true });
    };
    var acts = el('div', 'cos-acts');
    acts.appendChild(button('Back', 'cos-back', back));
    acts.appendChild(send);
    node.appendChild(box);
    node.appendChild(acts);
    grow();
    box.focus({ preventScroll: true });
    keepEnd();
  }

  view();
  return node;
}

/** The messages Rouh sent for them, folded: from the first report it answered up to the newest one, which stays in
 *  sight with whatever they said themselves. Only words are folded; a card or a question stays where it is.
 *  Drawn again from what is on the screen, so it holds however the messages came. @param {HTMLElement | null} [into] */
export function chiefFolds(into) {
  var host = into || transcriptEl();
  if (!host) return;
  host.querySelectorAll(':scope > .cos-fold').forEach(function (b) { b.remove(); });
  host.querySelectorAll(':scope > .cos-hid').forEach(function (n) { n.classList.remove('cos-hid'); });
  if (!host.querySelector(':scope > .cos-auto')) return;
  var turns = /** @type {HTMLElement[]} */ ([].slice.call(host.querySelectorAll(':scope > .turn')));
  var from = -1, count = 0, lastAuto = -1;
  var close = function (/** @type {number} */ end) {
    if (count) fold(/** @type {HTMLElement} */ (host), turns, from, lastAuto, end, count);
    from = -1; count = 0; lastAuto = -1;
  };
  turns.forEach(function (t, i) {
    if (t.classList.contains('cos-auto')) {
      if (!count) from = i > 0 && turns[i - 1].classList.contains('assistant') ? i - 1 : i;
      count += 1;
      lastAuto = i;
    } else if (t.classList.contains('user')) close(i);
  });
  close(turns.length);
}

/** @param {HTMLElement} host @param {HTMLElement[]} turns @param {number} from @param {number} lastAuto @param {number} end @param {number} count */
function fold(host, turns, from, lastAuto, end, count) {
  // Up to the newest report after the last of them. While there is none yet, the report just answered and the
  // answer to it are the newest thing here, so they stay in sight and only what came before them folds.
  var to = -1;
  for (var i = end - 1; i > lastAuto && to < 0; i--) if (turns[i].classList.contains('notice')) to = i - 1;
  if (to < 0) {
    if (count < 2) return;
    count -= 1;
    to = lastAuto - 1;
    while (to > from && !turns[to].classList.contains('notice')) to--;
    to -= 1;
  }
  var hid = turns.slice(from, to + 1);
  var key = hid[0].getAttribute('data-msg') || String(from);
  var b = /** @type {HTMLButtonElement} */ (el('button', 'cos-fold'));
  b.type = 'button';
  b.innerHTML = CHEVRON;
  b.appendChild(document.createTextNode('Rouh answered for you ' + (count === 1 ? 'once' : count + ' times')));
  var set = function (/** @type {boolean} */ open) {
    b.setAttribute('aria-expanded', String(open));
    hid.forEach(function (t) { t.classList.toggle('cos-hid', !open); });
  };
  b.addEventListener('click', function () { C.open[key] = b.getAttribute('aria-expanded') !== 'true'; set(C.open[key]); });
  host.insertBefore(b, hid[0]);
  set(!!C.open[key]);
}
