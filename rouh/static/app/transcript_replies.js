/* Rouh's page, the conversation: the suggested replies under an answer, and what a press on one does.
 *
 * Part of app/transcript.js until 2 January 2027, which takes what it needs from here and hands on to the other
 * modules the names they take from it. This module runs just before it, and at its top level only makes its own
 * variables: what attaches to the page as it loads is still in app/transcript.js.
 */
import { el } from 'app/helpers.js';
import { replyPickSend } from 'app/controls.js';
import { noteUnder } from 'app/transcript_acts.js';

/* ---------- suggested replies ------------------------------------------

   Petar, 20 December 2026: "the last message has suggestions of where to go
   next. You click those buttons and they become disabled so you can't click
   them again and they get submitted as my next message so with one tap, the
   conversation continues." An answer's offer (`rouh/suggested_replies.py`) is
   data on the answer, never its words, drawn here under it as real buttons,
   apart from the answer under a small label.

   - `one` (either/or) has round marks, as radio buttons do; `many` has square
     ones, as checkboxes do. Petar, 25 December 2026: "it has to be obvious if
     this is radio button choice or multi-select choice".
   - One under the other, all as wide as the longest, in the order the answer
     wrote them, which is the likeliest first (the rule `suggested-replies`).
   - A press sends that reply as the person's message, and every reply keeps its
     place ("after selection, they should keep their places"): the chosen one's
     mark fills, one whose chance has gone (the rest of a `one`) loses its mark,
     is struck through and is no button any more, and one still open stays a button.
   - Not pressed: Petar, 20 December 2026: "If you offer me buttons, but I
     write my own message, buttons should stay active for later." Their own
     words close nothing; the server tells the model once that they wrote
     their own, and the label says the replies are still there to tap.
   - A newer answer's offer does not close an older one: a late tap on an
     earlier answer's reply is sent then, as the next message. Read back and
     on every device, each offer is drawn as it now stands. */

/** @type {{byId: Record<string, {node: HTMLElement, offer: any}>, chosen: {text: string, offer: number}[]}} */
var REPLIES = { byId: {}, chosen: [] };

var REPLY_TICK = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4"' +
  ' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7"></path></svg>';

/** What the label over an offer says: how many may be chosen, until one is, and, on one that ended with nothing
 *  chosen, why. What was chosen and what can still be is said by the rows alone. @param {any} offer */
function repliesSaid(offer) {
  var opts = offer.options || [];
  var name = opts.length === 1 ? 'Suggested reply' : 'Suggested replies';
  if (opts.some(function (/** @type {any} */ o) { return o.state === 'chosen'; })) return name;
  if (!offer.open) return name + (offer.closed_how === 'passed' ? ' · you wrote your own' : ' · closed');
  if (opts.length === 1) return name;
  // Short enough for one line on a phone, so nothing moves when it goes. Marks to fill ask for a Send button: say
  // there is none.
  return offer.mode === 'many' ? 'Suggested · choose any, each tap sends' : 'Suggested · choose one, a tap sends it';
}

/** The offer, drawn (again) as `offer` says: every reply a row in its own place, whatever became of it. Only one
 *  that can still be pressed looks like a button; the others are the same row, disabled, so nothing moves.
 *  @param {HTMLElement} node @param {any} offer */
function repliesPaint(node, offer) {
  var opts = offer.options || [];
  node.className = 'rp' + (offer.open ? ' is-open' : ' is-closed') + ' rp-' + (offer.mode === 'many' ? 'many' : 'one');
  // Answered with the message Rouh drafted, under which these stood: over, with nothing to show (app/chief.js).
  node.hidden = offer.closed_how === 'drafted';
  var said = repliesSaid(offer);
  var head = /** @type {HTMLElement} */ (node.querySelector('.rp-head'));
  head.textContent = said;
  node.setAttribute('aria-label', said);
  var list = /** @type {HTMLElement} */ (node.querySelector('.rp-list'));
  list.textContent = '';
  opts.forEach(function (/** @type {any} */ o, /** @type {number} */ i) {
    var chosen = o.state === 'chosen', live = !!offer.open && o.state === 'open';
    var b = /** @type {HTMLButtonElement} */ (el('button', 'rp-opt' + (chosen ? ' is-chosen' : live ? '' : ' is-gone')));
    b.type = 'button';
    b.disabled = !live;
    // The mark is a shape on the screen; a screen reader hears "pressed" on the chosen one, "dimmed" on both.
    if (chosen) b.setAttribute('aria-pressed', 'true');
    b.setAttribute('data-i', String(i));
    var words = el('span', 'rp-words', String(o.text || ''));
    var mark = el('span', opts.length > 1 ? 'rp-mark' : 'rp-tick');
    mark.setAttribute('aria-hidden', 'true');
    if (chosen && (offer.mode === 'many' || opts.length === 1)) mark.innerHTML = REPLY_TICK;
    // One reply alone is no choice, so it has no mark to fill: chosen, a tick follows its words.
    if (opts.length > 1) b.appendChild(mark);
    b.appendChild(words);
    if (opts.length === 1 && chosen) b.appendChild(mark);
    if (live) b.addEventListener('click', function () { replyPress(offer, i); });
    list.appendChild(b);
  });
}

/** Draw an answer's offer under it. Other offers stay as they are: each is pressable until pressed.
 *  @param {HTMLElement} turn @param {any} offer */
function repliesDraw(turn, offer) {
  if (!turn || !offer || !Array.isArray(offer.options) || !offer.options.length) return;
  var key = String(offer.id);
  var had = REPLIES.byId[key];
  if (had && had.node.isConnected && had.node.parentNode === turn) { had.offer = offer; repliesPaint(had.node, offer); return; }
  var node = el('div', 'rp');
  node.setAttribute('role', 'group');
  node.setAttribute('data-offer', key);
  var head = el('div', 'rp-head');
  node.appendChild(head);
  node.appendChild(el('div', 'rp-list'));
  repliesPaint(node, offer);
  noteUnder(turn, node);
  REPLIES.byId[key] = { node: node, offer: offer };
  // Its chosen replies, to mark the person's messages that were them as they are read back; added to, not
  // replaced, since a reply tapped later under an older answer is read back after newer answers.
  REPLIES.chosen = REPLIES.chosen.concat((offer.options || []).filter(function (o) { return o.state === 'chosen'; })
    .map(function (o) { return { text: String(o.text || '').trim(), offer: Number(offer.id) }; }));
}

/** A press: locked at once, as the mode says, and sent as the person's message. Put back if it could not go.
 *  @param {any} offer @param {number} i */
function replyPress(offer, i) {
  var held = REPLIES.byId[String(offer.id)];
  if (!held || !held.offer.open) return;
  var before = held.offer;
  var opts = before.options.map(function (o, k) {
    if (k === i) return Object.assign({}, o, { state: 'chosen' });
    return before.mode === 'one' && o.state === 'open' ? Object.assign({}, o, { state: 'unused' }) : o;
  });
  var left = opts.some(function (o) { return o.state === 'open'; });
  var now = Object.assign({}, before, { options: opts, open: before.mode === 'many' && left,
    closed_how: before.mode === 'many' && left ? '' : 'chosen' });
  held.offer = now;
  repliesPaint(held.node, now);
  var went = replyPickSend(Number(before.id), i, String(before.options[i].text || ''));
  if (!went) { held.offer = before; repliesPaint(held.node, before); }
}

/** The server's word on an offer: chosen, passed over or closed, from this tab or another. @param {any} offer */
function repliesState(offer) {
  if (!offer) return;
  var held = REPLIES.byId[String(offer.id)];
  if (!held) return;
  held.offer = offer;
  if (held.node.isConnected) repliesPaint(held.node, offer);
}

/** A message of the person's that was a pressed reply. Just above it the reply stands with its mark filled, which
 *  says so already; one offered under an earlier answer (a tap later, after writing their own) says it in words.
 *  @param {HTMLElement} turn @param {number} [offer] */
function markChosenReply(turn, offer) {
  if (!turn || turn.querySelector(':scope > .rp-from')) return;
  var before = /** @type {Element | null} */ (turn.previousElementSibling);
  while (before && !(before.classList.contains('turn') && before.classList.contains('assistant'))) before = before.previousElementSibling;
  if (offer == null || !before || before.querySelector('.rp[data-offer="' + Number(offer) + '"]')) return;
  turn.insertBefore(el('div', 'rp-from', 'Suggested reply to an earlier answer'), turn.querySelector(':scope > .turn-body'));
}

export { markChosenReply, REPLIES, repliesDraw, repliesState };
