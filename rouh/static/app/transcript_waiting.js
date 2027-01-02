/* Rouh's page, the conversation: a message sent while an answer is being written, drawn as waiting until the model
 * has read it, and cancelled before that.
 *
 * Part of app/transcript.js until 2 January 2027, which takes what it needs from here and hands on to the other
 * modules the names they take from it. This module runs just before it, and at its top level only makes its own
 * variables: what attaches to the page as it loads is still in app/transcript.js.
 */
import { el } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { S, send } from 'app/socket.js';
import { forkBtnPaint } from 'app/chats.js';
import { drawTurnFiles } from 'app/attachments.js';
import { closeAssistant, drawWords, dropEmpty, hideTyping, placeSign, scrollDown, T, transcriptEl } from 'app/transcript.js';
import { fitActs } from 'app/transcript_acts.js';

/* ---------- a message sent while the answer is being written ----------

   Petar, 17 October 2026 (fr_9fdbf628eb75): "Can you make it so that I can
   add messages during a response and it can be taken into consideration,
   instead of waiting till the last tool call". So Send works while Rouh is
   answering. What is sent then does not stop the answer: it is drawn at the
   bottom, marked as not read yet, and the model reads it at its next step -
   when the tool it is running comes back, before it decides what to do next
   (`Brain._take_steer` in rouh/brain.py). Then the mark comes off and the
   message moves to where it was read, with the answer so far above it and
   what Rouh writes after reading it below, which is the order the model
   saw. If the answer ends first, it is the next question. */

//: The mark under a message sent while the answer was being written.
var WAITING_SAID = 'Rouh reads this after the step it is on';

function firstWaiting(host) {
  return host ? host.querySelector(':scope > .turn.user.waiting') : null;
}

// Drawn the moment it is sent, last in the conversation, under the answer
// still being written.
function drawWaiting(text, files, id) {
  var t = transcriptEl();
  if (!t || !id) return;
  if (t.querySelector('.turn[data-steer="' + id + '"]')) return;
  dropEmpty();
  var w = { turn: el('div', 'turn user waiting'), body: el('div', 'turn-body') };
  w.turn.appendChild(el('div', 'turn-who', 'You'));
  w.turn.appendChild(w.body);
  w.turn.setAttribute('data-steer', id);
  t.appendChild(w.turn);
  drawTurnFiles(w, files);
  drawWords(w.body, text);
  var foot = el('div', 'waiting-foot');
  foot.appendChild(el('div', 'turn-note waiting-note', WAITING_SAID));
  var cancel = /** @type {HTMLButtonElement} */ (el('button', 'waiting-cancel', 'Cancel'));
  cancel.type = 'button';
  cancel.setAttribute('aria-label', 'Cancel this message');
  cancel.addEventListener('click', function () {
    if (send({ type: 'steer_cancel', id: id })) cancel.disabled = true;
    else notify('Not connected, so that message was not cancelled.', { tone: 'error' });
  });
  foot.appendChild(cancel);
  w.turn.appendChild(foot);
  forkBtnPaint();
  scrollDown(true);
}

/* Cancel was pressed, here or on another device. Gone, the message leaves the
   conversation as if it was never sent. Not gone, the model had read it. */
/** @param {import('./protocol').FromServer<'steer_cancelled'>} m */
function onSteerCancelled(m) {
  var host = transcriptEl();
  var b = host && host.querySelector('.turn[data-steer="' + m.id + '"]');
  if (m.ok) {
    if (b) b.remove();
    forkBtnPaint();
    return;
  }
  var cancel = /** @type {HTMLButtonElement | null} */ (b && b.querySelector('.waiting-cancel'));
  if (cancel) cancel.disabled = false;
  notify('Rouh is already reading that message, so it could not be cancelled.', { tone: 'warning' });
}

/* The model has read them. Mid-answer, the answer so far is closed where it
   stands and what Rouh writes next goes into a bubble of its own under
   them; when the answer had ended first (`question`), the first of them is
   simply the next question, and is tagged with its exchange when that
   arrives (`onExchange`). */
/** @param {import('./protocol').FromServer<'steer_taken'>} m */
function onSteerTaken(m) {
  var host = transcriptEl();
  var taken = Array.isArray(m.taken) ? m.taken : [];
  if (!host || !taken.length) return;
  if (!m.question && T.assistant) {
    var was = T.assistant.turn;
    closeAssistant();
    fitActs(was);
    T.split = m.turn_id || 0;
  }
  hideTyping();
  for (var i = 0; i < taken.length; i++) {
    var one = taken[i];
    var b = host.querySelector('.turn[data-steer="' + one.id + '"]');
    // A tab that never drew it waiting drew it as an ordinary message, or
    // will read it back with the conversation.
    if (!b) continue;
    b.classList.remove('waiting');
    var mark = b.querySelector(':scope > .waiting-foot');
    if (mark) mark.remove();
    if (!m.question) {
      b.classList.add('steered');
      if (m.root) b.setAttribute('data-root', String(m.root));
      if (one.message_id != null) b.setAttribute('data-msg', String(one.message_id));
    }
    var still = firstWaiting(host);
    if (still && still !== b) host.insertBefore(b, still);
    else if (!still) host.appendChild(b);
    fitActs(b);
  }
  if (S.busy) placeSign('thinking');
  scrollDown();
}

export { drawWaiting, firstWaiting, onSteerCancelled, onSteerTaken };
