/* Rouh's page, the conversation: an exchange asked again. The asking, a message that has no number yet, the old
 * answer making way for the new one and coming back if none comes, and another version of it picked.
 *
 * The box a message is edited in (`editTurn`) is still in app/transcript.js.
 *
 * Part of app/transcript.js until 2 January 2027, which takes what it needs from here and hands on to the other
 * modules the names they take from it. This module runs just before it, and at its top level only makes its own
 * variables: what attaches to the page as it loads is still in app/transcript.js.
 */
import { setState } from 'app/orb.js';
import { shared } from 'app/shared.js';
import { $ } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { S, send } from 'app/socket.js';
import { chiefFolds } from 'app/chief.js';
import { routeDraw } from 'app/turnline.js';
import { closeAssistant, drawStored, drawWords, scrollDown, setBusy, T, transcriptEl, updateJump } from 'app/transcript.js';
import { exchangeOf, refreshActs, routeMark, tagRoot, turnWords } from 'app/transcript_acts.js';
import { cardInAnswer } from 'app/transcript_tools.js';

// Says whether the asking really went, so the box a message is being
// rewritten in stays open with their words in it when it did not. `tier` is
// Cheaper, Daily or Best pressed beside the "Model decision" line.
function askAgain(turn, text, tier) {
  var root = exchangeOf(turn);
  if (!root) {
    // A message of theirs with no number yet: a turn stopped in its first seconds is still storing it.
    if (turn && turn.classList.contains('user') && !turn.classList.contains('steered')) {
      return askWhenStored(turn, text, tier);
    }
    notify('That message cannot be asked again yet - it has not been stored.', { tone: 'warning' });
    return false;
  }
  if (S.busy) {
    notify('Rouh is still answering. Stop it first.', { tone: 'warning', now: true });
    return false;
  }
  /* Petar, 4 November 2026: "I later edited the message below, but it submitted
     what I have written before, not what I edited on top." The Cheaper and Smart
     buttons sit on the line just under a message being edited, and a press on one
     asked the exchange again with no words, which is the stored ones. A press
     anywhere that asks this exchange again while its question's box is open asks
     what is typed in the box, and closes it. */
  var editing = null;
  if (text == null) {
    var host = transcriptEl();
    var ask = host ? host.querySelector('.turn.user:not(.steered)[data-root="' + root + '"]') : null;
    if (ask && ask.__editing) {
      editing = ask;
      var typed = ask.__editing.value.trim();
      if (typed && typed !== ask.__editWas) text = typed;
    }
  }
  /** @type {import('./protocol').ToServer<'retry'>} */
  var out = { type: 'retry', root: root };
  if (text != null) out.text = text;
  if (tier) out.tier = tier;
  if (!send(out)) {
    notify('Not connected, so nothing was asked again.', { tone: 'error' });
    return false;
  }
  if (editing && editing.__editClose) editing.__editClose();
  setState('thinking');
  setBusy(true);
  return true;
}

/* Asked again before the message had a number. Petar, 13 December 2026: "if I stop a message by accident I
   can no longer continue it. I get an error that it was not recorded. Also I tried editing it and submitting
   but that wasn't working". The page settles the moment Stop is pressed, and the server says which exchange
   the message is a beat later, once the turn it stopped has written it down (`onExchange`). A press in
   between - Ask again, or an edit sent - waits for that number and then goes, as if it had been there all
   along. If no number ever comes (a turn stopped before it wrote anything down), the words are sent as a new
   message instead, in place of the one that was never stored, so they are never lost and never there twice. */
//: How long a press waits for the message's number before its words are sent as a new message.
var STORED_WAIT_MS = 20000;

/** @param {HTMLElement} turn @param {string | null | undefined} text @param {string | undefined} tier */
function askWhenStored(turn, text, tier) {
  var was = shared.ASK_WHEN_STORED;
  if (was) clearTimeout(was.timer);
  var words = text != null ? String(text) : turnWords(turn);
  shared.ASK_WHEN_STORED = {
    turn: turn, text: text, tier: tier, words: words,
    timer: setTimeout(function () { askStoredGiveUp(turn); }, STORED_WAIT_MS)
  };
  notify('Saving your message first, then asking it again.', { tone: 'info' });
  return true;
}

// The exchange arrived: a press waiting for it goes now.
function askStoredGo() {
  var waiting = shared.ASK_WHEN_STORED;
  if (!waiting || !exchangeOf(waiting.turn)) return;
  shared.ASK_WHEN_STORED = null;
  clearTimeout(waiting.timer);
  // After the turn's own ending has settled on the screen, which arrives with the number.
  setTimeout(function () { askAgain(waiting.turn, waiting.text, waiting.tier); }, 0);
}

/** @param {HTMLElement} turn */
function askStoredGiveUp(turn) {
  var waiting = shared.ASK_WHEN_STORED;
  if (!waiting || waiting.turn !== turn) return;
  if (S.busy) {
    // Something is still being answered; its ending brings the number or not.
    waiting.timer = setTimeout(function () { askStoredGiveUp(turn); }, 2000);
    return;
  }
  shared.ASK_WHEN_STORED = null;
  if (exchangeOf(turn)) { askAgain(turn, waiting.text, waiting.tier); return; }
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  var go = $('sendBtn');
  if (!box || !go || !waiting.words.trim()) return;
  if (box.value.trim()) {
    notify('Your message was not saved, so it could not be asked again. Send it again from the box.',
      { tone: 'warning' });
    return;
  }
  // The bubble that was never stored, and the "you stopped this" under it, make way for the words sent anew.
  var next = turn.nextElementSibling;
  if (next && next.classList.contains('assistant') && !next.getAttribute('data-root')) next.remove();
  turn.remove();
  box.value = waiting.words;
  go.click();
}

/* Back to the exchange a branch of the conversation was taken at, once the
   conversation has been drawn again from the top (`chat_switched` with
   `redraw`): its question at the top of the screen, as the person left it. */
function branchFocus(root) {
  var host = transcriptEl();
  // Nothing on the screen is from earlier: it is the same conversation, on another branch.
  var notes = host ? host.querySelectorAll('.turn-note.from-earlier') : [];
  for (var i = 0; i < notes.length; i++) notes[i].remove();
  var at = host ? host.querySelector('.turn.user:not(.steered)[data-root="' + Number(root) + '"]')
    || host.querySelector('.turn[data-root="' + Number(root) + '"]') : null;
  if (!at) return;
  // After the page has settled: drawing a chat ends by going to its bottom.
  requestAnimationFrame(function () {
    at.scrollIntoView({ block: 'start' });
    updateJump();
  });
}

function stepVersion(root, version) {
  if (version < 1) return;
  send({ type: 'pick_version', root: root, version: version });
}

/* ---------- an exchange being answered again --------------------------- */

// The server has started answering this exchange again. The old answer comes
// off the screen and is kept to one side, and the new one is drawn where it
// was rather than at the bottom of the conversation.
/** @param {Partial<import('./protocol').FromServer<'retry'>>} m a retry, or the one a running turn is part way through */
function onRetryStart(m) {
  var host = transcriptEl();
  var root = Number(m.root);
  if (!host || !root) return;
  finishRetry();
  var ask = host.querySelector('.turn.user[data-root="' + root + '"]');
  if (ask && typeof m.text === 'string' && m.text) {
    var body = ask.querySelector(':scope > .turn-body');
    if (body) drawWords(body, m.text);
  }
  // The "you stopped this" line under the question (drawn there when the chat is read back) is over: it is being
  // answered now. A try stopped again draws its own line.
  var notes = ask ? ask.querySelectorAll(':scope > .turn-note.stopped') : [];
  for (var n = 0; n < notes.length; n++) notes[n].remove();
  var old = [].slice.call(host.querySelectorAll('.turn.assistant[data-root="' + root + '"]'));
  /* And everything said after this exchange: the new answer begins a branch of
     the conversation, and what followed the old one stays with it (Petar, 4
     November 2026: "it kept the message below instead of forking the
     conversation from that point on"). It comes back if this try is stopped
     before its question is written, and otherwise the server draws the branch
     once the turn is over (`chat_switched` with `redraw`). The messages still
     waiting to be read stay: they are what is being said now. */
  var later = [].slice.call(host.querySelectorAll('.turn[data-root]:not(.waiting)'))
    .filter(function (t) { return Number(t.getAttribute('data-root')) > root; });
  var laterAt = later.map(function (t) {
    var next = t.nextSibling;
    while (next && later.indexOf(/** @type {any} */ (next)) !== -1) next = next.nextSibling;
    return next;
  });
  var anchor = old.length ? old[old.length - 1].nextSibling
    : (ask ? ask.nextSibling : null);
  for (var i = 0; i < old.length; i++) old[i].remove();
  for (var j = 0; j < later.length; j++) later[j].remove();
  while (anchor && anchor.parentNode !== host) anchor = anchor.nextSibling;
  shared.RETRY = { root: root, turnId: m.turn_id, anchor: anchor, removed: old, drew: false,
                   later: later, laterAt: laterAt };
  T.now = { turn: m.turn_id || 0, root: root };
  closeAssistant();
  setState('thinking');
  setBusy(true);
  scrollDown();
}

// The retry is over, one way or the other. An answer that never arrived
// leaves the old one exactly where it was: a retry that was stopped, or that
// failed, must not take an answer away as its parting act.
function finishRetry() {
  var was = shared.RETRY;
  shared.RETRY = null;
  if (!was || was.drew) return;
  var host = transcriptEl();
  if (!host) return;
  var at = was.anchor && was.anchor.parentNode === host ? was.anchor : null;
  for (var i = 0; i < was.removed.length; i++) host.insertBefore(was.removed[i], at);
  // What followed it, back where it was.
  var later = was.later || [];
  for (var j = 0; j < later.length; j++) {
    var next = was.laterAt[j];
    host.insertBefore(later[j], next && next.parentNode === host ? next : null);
  }
}

/* A retry that was replaced or interrupted wrote nothing down at all: the
   question of a cancelled turn never reaches the conversation, so the try
   the person was replacing is still the live one. What the model had written
   before it was cut off goes, and the answer taken off the screen to make
   room for it comes back - otherwise the screen holds an answer the server
   has no record of, under a question whose real answer is the one that was
   just hidden. */
function undoRetry(turnId) {
  if (!shared.RETRY) return;
  if (turnId && shared.RETRY.turnId && Number(turnId) !== Number(shared.RETRY.turnId)) return;
  var host = transcriptEl();
  if (host && shared.RETRY.drew && shared.RETRY.turnId) {
    var drawn = host.querySelectorAll('.turn.assistant[data-turn="' + shared.RETRY.turnId + '"]');
    for (var i = 0; i < drawn.length; i++) drawn[i].remove();
    if (T.assistant && !T.assistant.turn.parentNode) closeAssistant();
    shared.RETRY.drew = false;
  }
  finishRetry();
}

// Which exchange this turn is writing into, and how many tries it has behind
// it now. The first one arrives as soon as the question is stored, which is
// the first moment there is anything for a button to name.
/** @param {import('./protocol').FromServer<'exchange'>} m */
function onExchange(m) {
  var host = transcriptEl();
  var root = Number(m.root);
  if (!host || !root) return;
  if (m.versions > 1) {
    shared.VERSIONS[root] = { version: Number(m.version) || 1,
                       versions: Number(m.versions) || 1, edited: !!m.edited };
  } else {
    delete shared.VERSIONS[root];
  }
  T.now = { turn: m.turn_id || 0, root: root };
  // An exchange begun by a note of Rouh's own - a finished job, a run's
  // question - has no question of the person's anywhere on the screen, and
  // a message of theirs still waiting for its own answer is not it.
  if (!m.note && !host.querySelector('.turn.user:not(.steered)[data-root="' + root + '"]')) {
    // The question of the turn now running: the newest of the person's
    // messages that does not belong to an exchange yet.
    var asks = host.querySelectorAll('.turn.user:not([data-root]):not(.waiting):not(.steered)');
    for (var i = asks.length - 1; i >= 0; i--) {
      if (asks[i].classList.contains('partial')) continue;
      tagRoot(asks[i], root);
      break;
    }
  }
  // And the answer, by the number of the turn writing it, which is the one
  // thing that cannot be mistaken for the turn before it.
  var answers = m.turn_id
    ? host.querySelectorAll('.turn.assistant[data-turn="' + m.turn_id + '"]') : [];
  for (var k = 0; k < answers.length; k++) {
    if (m.route) routeDraw(answers[k], m.route);
    tagRoot(answers[k], root);
  }
  if (T.assistant) {
    var its = T.assistant.turn.getAttribute('data-turn');
    if (!its || !m.turn_id || Number(its) === Number(m.turn_id)) {
      if (m.route) routeDraw(T.assistant.turn, m.route);
      tagRoot(T.assistant.turn, root);
    }
  }
  // The line goes with the question (`routeDraw`), whether or not the answer
  // has begun; an answer drawn before this said which exchange it was (a reply
  // that came quickly) is how an exchange with no question on the screen gets it.
  var question = m.route && !m.note
    ? host.querySelector('.turn.user:not(.steered)[data-root="' + root + '"]') : null;
  if (question) routeMark(question, m.route);
  else if (m.route) {
    var drawn = host.querySelectorAll('.turn.assistant[data-root="' + root + '"]');
    for (var d = 0; d < drawn.length; d++) routeMark(drawn[d], m.route);
  }
  // A turn stopped before any word of it was written leaves only the "you stopped this" line, drawn by the page
  // with no turn number: it is this exchange's answer, so asking again takes it off with the rest.
  var ask = !m.note ? host.querySelector('.turn.user:not(.steered)[data-root="' + root + '"]') : null;
  var after = ask ? ask.nextElementSibling : null;
  if (after && after.classList.contains('assistant') && !after.getAttribute('data-root')
      && !after.getAttribute('data-turn') && after.querySelector(':scope > .turn-note.stopped')) {
    after.setAttribute('data-root', String(root));
  }
  refreshActs(root);
  askStoredGo();
}

// The person stepped to another try. The exchange is drawn again from what
// the server sent, in the place it already had in the stream.
/** @param {import('./protocol').FromServer<'version_picked'>} m */
function onVersionPicked(m) {
  var host = transcriptEl();
  var root = Number(m.root);
  if (!host || !root) return;
  if (m.versions > 1) {
    shared.VERSIONS[root] = { version: Number(m.version) || 1,
                       versions: Number(m.versions) || 1, edited: !!m.edited };
  } else {
    delete shared.VERSIONS[root];
  }
  var mine = [].slice.call(host.querySelectorAll('.turn[data-root="' + root + '"]'));
  var anchor = mine.length ? mine[mine.length - 1].nextSibling : null;
  while (anchor && mine.indexOf(anchor) !== -1) anchor = anchor.nextSibling;
  // A card sits inside the answer that drew it. It is not that answer's to
  // take with it: it goes back in its place once the try is drawn, or where
  // the answer was when its place is not in this one.
  var kept = [];
  for (var i = 0; i < mine.length; i++) {
    var inside = mine[i].querySelectorAll('.card-slot');
    for (var j = 0; j < inside.length; j++) {
      if (anchor) host.insertBefore(inside[j], anchor);
      else host.appendChild(inside[j]);
      kept.push(inside[j]);
    }
    mine[i].remove();
  }
  var rows = Array.isArray(m.messages) ? m.messages : [];
  var last = null;
  for (var k = 0; k < rows.length; k++) {
    var drew = drawStored(rows[k], anchor, last);
    if (drew) last = drew;
  }
  chiefFolds();
  for (var n = 0; n < kept.length; n++) {
    var place = kept[n].__place;
    if (place && place.call) cardInAnswer(kept[n], place.call, null, place.at);
  }
  refreshActs(root);
  scrollDown();
}

export { askAgain, branchFocus, finishRetry, onExchange, onRetryStart, onVersionPicked, stepVersion, undoRetry };
