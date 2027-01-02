/* Rouh's page, the conversation: whether a turn is running, stopping it, picking up one that was already running,
 * and the end of one the server never said was over.
 *
 * Part of app/transcript.js until 2 January 2027, which takes what it needs from here and hands on to the other
 * modules the names they take from it. This module runs just before it, and at its top level only makes its own
 * variables: what attaches to the page as it loads is still in app/transcript.js.
 */
import { setState } from 'app/orb.js';
import { shared } from 'app/shared.js';
import { $, chatsListOn, el, now } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { S, send } from 'app/socket.js';
import { PB, stopPlayback } from 'app/playback.js';
import { CHATS } from 'app/chats.js';
import { drawTurnFiles } from 'app/attachments.js';
import { callSay, stepsCalled, stepsFit, stepsTaken } from 'app/steps.js';
import { closeAssistant, closeEmptyAssistant, composerShape, drawWords, ensureAssistant, liveLineFit, newTurn, onDelta,
  onTrace, placeSign, scrollDown, setBusy, T, transcriptEl, withoutLine, wordsOf } from 'app/transcript.js';
import { fitActs } from 'app/transcript_acts.js';
import { onRetryStart, undoRetry } from 'app/transcript_again.js';
import { drawWaiting } from 'app/transcript_waiting.js';
import { toolChip, toolEls } from 'app/transcript_tools.js';

/* ---------- stopping a turn ------------------------------------------

   Rouh is an agentic loop, not one call: by the time the person has had
   enough, the turn may be three model calls and half a dozen tool calls in,
   with a sentence already playing out of the speaker. So Stop does three
   things at once and does not wait for any of them to agree with each other:

   1. the audio already queued in this browser is killed here, in this
      function, before anything is sent. Waiting for the server to answer
      means a second and a half of Rouh still talking after the press,
      which is the whole thing the person pressed the button about;
   2. POST /api/stop sets the flag the loop reads, so nothing more is
      thought, called or said (rouh/stopping.py);
   3. the screen settles at once: the sign goes, the answer is closed off
      with a line saying it was stopped, and the orb's own line ends.

   What it never does is reach past Rouh. A background job, a delegated
   task and a run of the one program all carry on, and the note says so.  */

//: The line drawn under an answer the person stopped. The second sentence is
//: the important one: "stop" on its own reads as "stop everything", and what
//: was handed to a worker is the person's work and is still running.
//: And how to carry on: the trial of 13 December 2026 found nothing on the screen saying the message could be
//: answered after all ("The stop notice talks about background jobs ... instead of what happened to my question").
var STOP_SAID = 'You stopped this. To have it answered after all, press the circular arrow under your message.'
  + ' Background jobs, tasks and runs already started carry on.';

// Whether there is a turn to stop: something is being written, thought about
// or said out loud. The speaking state matters as much as the other two,
// because the answer is finished long before the last sentence of it is out
// of the speaker, and that is exactly when Stop is pressed.
function turnIsRunning() {
  return !!(S.busy || S.state === 'thinking' || S.state === 'speaking' || stillSpeaking());
}

// Sound of the answer still to come out of this browser: the server is in
// the middle of sending a turn's audio, or there are buffers scheduled on
// the speaker that have not played yet. The server calls a turn over as soon
// as it has sent the last of the bytes, and the last second of it is still
// in here, so without this Stop vanished while Rouh was audibly talking.
//
// Bytes waiting for a speaker that has never been allowed to start are
// deliberately not counted. Those can sit there for a minute (`pbHoldCap`),
// and they have their own notice on screen.
function stillSpeaking() {
  if (S.stopped) return false;
  return PB.turn !== null || PB.sources.length > 0;
}

/* Stop and Send share one spot (Petar, 18 November 2026: "the stop button should be in place of the
   submit if the input is empty. if not empty, no stop button. we can just submit next message"). While a
   turn runs and nothing is typed or attached, Stop is drawn there and Send is not; the moment there is
   something to send, Send is back, Stop is gone, and Send sends it as it always has while an answer is
   being written (`sendTyped`: it waits for the model's next step). Escape still stops either way. */
function showStop() {
  var b = $('stopBtn'), go = $('sendBtn'), box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  var typed = !!(box && box.value.trim()) || !!(shared.attached && shared.attached.length);
  var stop = turnIsRunning() && !typed && !chatsListOn();
  // When it takes Send's place, under a pointer that has just pressed Send, so a double press is not a
  // stop of the answer it asked for (the click handler, app/controls.js).
  if (b && stop && b.hidden) b.dataset.since = String(Date.now());
  // Set only when it changes: this runs every second, and a write of the same value still wakes every
  // watcher of the page (17 December 2026).
  if (b && b.hidden !== !stop) b.hidden = !stop;
  if (go && go.hidden !== stop) go.hidden = stop;
  liveLineFit();
  composerShape();
}

/* ---------- a turn cannot be left running on screen for ever ----------

   Everything above is driven by messages, and a message that never arrives
   leaves the screen wrong with nothing to put it right. That is the bug
   this section exists for: the Stop control stayed on screen, red and
   pressable, and Rouh's own line stayed lit on the orb, both of them long
   after the answer had been given.

   There are two ends to it. The server now says a turn is over however it
   ended, including the turns that were cancelled or replaced
   (`Session.turn_is_over`). This is the other end, which does not trust
   that: if a turn has been on screen with nothing arriving for it, the page
   asks the server what is really running, and if not even that gets an
   answer it settles the screen itself. The worst a lost message can now
   cost is TURN_GONE_MS of a Stop control that does nothing.  */

//: Nothing has arrived for this long, so ask whether the turn is real.
var TURN_QUIET_MS = 4000;
//: Asked, and not even that was answered. The socket is not delivering, so
//: there is nothing more coming for this turn whatever the server thinks.
var TURN_GONE_MS = 10000;
//: The answer is written and no sound has started. Speech follows the last
//: word by a moment, never by this long, so past it there is none coming.
var SPEECH_GRACE_MS = 2500;

// Something of this turn arrived. Called for anything that belongs to one:
// its words, its tools, its states, the sound of it.
function noteTurnSign(turnId) {
  S.turnSign = now();
  if (turnId && turnId > S.turn) S.turn = turnId;
}

/* A turn that was already running in the thread this page has just arrived
   in: a reload in the middle of an answer, or opening a thread that is still
   being answered after walking away from it.

   The server holds the turn, not the page (`Turn` in rouh/server.py), so
   what it has written so far comes with the thread. It is drawn as the live
   answer and everything after it arrives the ordinary way, which is what
   makes coming back show one answer being written rather than half of one,
   frozen, with a Stop control that does nothing.

   Called with nothing when the thread is quiet, and then it is the other
   half of the same job: the screen settles, because what was on it belonged
   to the thread that has just been left. */
// Whether the question of a turn still running is drawn already: by this
// page, which typed it, or as the last thing said on a screen a reconnect
// did not draw again (`openTheStream`).
function askedOnScreen(text) {
  if (T.typed && T.typed.turn && T.typed.turn.parentNode) return true;
  var t = transcriptEl();
  var users = t ? t.querySelectorAll('.turn.user .turn-body') : [];
  var last = users.length ? /** @type {any} */ (users[users.length - 1]) : null;
  return !!last && String(last.__raw != null ? last.__raw : last.textContent).trim() === String(text).trim();
}

function pickUpRunningTurn(running) {
  // The high-water mark is per thread and this page has just changed
  // threads: a turn number from the thread it left says nothing about this
  // one, and left in place it would swallow this turn's own ending.
  S.turn = running && running.turn_id ? running.turn_id : 0;
  if (!running) { endTurnOnScreen(); return; }
  S.stopped = false;
  // A turn answering an exchange again was part way through when this page
  // arrived, and the history it has just drawn still holds the answer being
  // replaced. It comes off now, exactly as it would have if the page had
  // been here when the retry started.
  if (running.root) {
    onRetryStart({ root: running.root, turn_id: running.turn_id,
                   // The question as it is being asked this time, which the
                   // conversation does not hold yet: a retry writes nothing
                   // down until the model has answered.
                   text: running.asked || '' });
  } else if (running.asked ? !askedOnScreen(running.asked) : (running.asked_files || []).length) {
    // A question the conversation does not hold yet (`Turn.picture`), so
    // the history just drawn has no bubble for it. Asked a moment ago -
    // here, by a page that had not yet heard which chat it was in when the
    // question was sent and has read that chat back since, or on another
    // device - it is drawn as it was asked, above the answer to it. Before 21
    // October 2026 it was left out, and only a reload showed it.
    T.typed = newTurn('You', 'user');
    drawTurnFiles(T.typed, running.asked_files);
    drawWords(T.typed.body, running.asked || '');
    fitActs(T.typed.turn);
  }
  var said = answerAdopt(running);
  setBusy(true);
  setState(running.state === 'speaking' ? 'speaking' : 'thinking');
  if (said) onDelta(said, running.turn_id, running.plan);
  stepsFromTrace(running);
  // And its timeline so far, with the label in place of the dots (`trace`).
  if (running.trace) onTrace(/** @type {any} */ ({ type: 'trace', turn_id: running.turn_id, trace: running.trace }));
  // And what the person sent since, which the model has not read yet.
  var waiting = Array.isArray(running.waiting) ? running.waiting : [];
  for (var i = 0; i < waiting.length; i++) {
    drawWaiting(waiting[i].text || '', waiting[i].attachments, waiting[i].id);
  }
  noteTurnSign(running.turn_id);
  showStop();
}

/* The history just drawn holds the steps of the running answer that are over, as an answer: what is written from now
   on goes on in that one, under one name and one closed line, as on a page that watched. Says what it wrote that the
   history does not have. @param {any} running @returns {string} */
function answerAdopt(running) {
  var said = String(running.said || ''), host = transcriptEl();
  var turns = host ? host.querySelectorAll(':scope > .turn') : [];
  var last = /** @type {any} */ (turns[turns.length - 1]);
  if (T.assistant || running.root || !last || !last.classList.contains('assistant')
      || last.classList.contains('notice') || last.classList.contains('askai')) return said;
  var asks = host.querySelectorAll(':scope > .turn.user[data-root]');
  if (!asks.length || asks[asks.length - 1].getAttribute('data-root') !== last.getAttribute('data-root')) return said;
  last.setAttribute('data-turn', String(running.turn_id));
  last.__working = true;
  var held = running.plan || [];
  [].forEach.call(last.querySelectorAll(':scope > .turn-body'), function (/** @type {any} */ b) {
    var words = wordsOf(b).trim();
    // The line of the step under way reads back as the answer's last words, since nothing follows it yet.
    if (held.indexOf(words) >= 0 || words === held.join('\n\n')) { b.remove(); return; }
    var rest = words ? withoutLine(said, words) : null;
    if (rest != null) said = rest;
  });
  T.assistant = /** @type {any} */ ({ turn: last, body: null, text: '', seg: null, segText: '', tools: null, caret: el('span', 'caret') });
  stepsFit(last);
  return said;
}

/* The calls a turn made before this page arrived, from its timeline: what it did on the way has them all, as it
   does for a page that watched. @param {any} running */
function stepsFromTrace(running) {
  var host = transcriptEl();
  var lanes = (running.trace && running.trace.lanes || []).filter(function (/** @type {any} */ l) {
    return l.kind === 'tool' && String(l.id).indexOf('tool-') === 0;
  });
  // The step under way is this answer's, though the history drew its calls so far under the step before.
  var now = lanes.filter(function (/** @type {any} */ l) { return l.state === 'running'; });
  var plan = '';
  lanes.forEach(function (/** @type {any} */ l) {
    var id = String(l.id).slice(5);
    var drawn = /** @type {HTMLElement | null} */ (host && host.querySelector('.tool[data-call="' + CSS.escape(id) + '"]'));
    if (!host || (drawn && now.indexOf(l) < 0 && !(l.plan && now.some(function (/** @type {any} */ n) { return n.plan === l.plan; })))) return;
    if (drawn) stepsTaken(drawn);
    var rec = toolChip({ id: id, name: l.name, input: l.input });
    rec.done = l.state !== 'running';
    rec.ok = l.state !== 'failed';
    rec.summary = l.result || '';
    callSay(rec);
    var a = ensureAssistant(running.turn_id);
    if (!a.tools) { a.tools = el('div', 'tools'); a.turn.insertBefore(a.tools, a.seg || null); }
    a.tools.appendChild(rec.chip);
    toolEls[id] = rec;
    stepsCalled(a.turn, l.plan && l.plan !== plan ? [l.plan] : [], rec);
    plan = l.plan || plan;
    if (!rec.done) S.tools++;
  });
}

// The turn on this screen is over, whatever the server did or did not say.
// Used by the watchdog below and by a socket that has gone away. What is
// already scheduled on the speaker is left to play out and takes the word in
// the title bar with it when it drains (`src.onended`); nothing more of the
// turn is expected to arrive, which is what clearing PB.turn says.
function endTurnOnScreen() {
  PB.turn = null;
  T.split = 0;
  setBusy(false);
  closeEmptyAssistant();
  if (!PB.sources.length) setState('idle');
  showStop();
}

// A turn the server has declared over. It arrives for the turns that did not
// end tidily - cancelled, replaced by the next question, or ended by a
// socket going away - which are exactly the ones that used to end in
// silence. Carries the number of the turn it is about, because by the time
// it arrives a newer turn may have started, and that one is not over.
function onTurnEnd(turnId) {
  noteTurnSign();
  // A turn that ended behind a newer one says nothing about the newer one,
  // which is still running and still stoppable.
  if (turnId && S.turn && turnId < S.turn) return;
  // This message is only ever sent for a turn that did not end the way a
  // turn is meant to, which for a retry means nothing of it was stored.
  undoRetry(turnId);
  endTurnOnScreen();
}

function watchTheTurn() {
  // The sound draining is the one thing that changes what Stop should be
  // doing without any message arriving, so it is re-read here every beat.
  showStop();
  if (!turnIsRunning() || S.stopped) return;
  if (PB.sources.length) { noteTurnSign(); return; }   // it is talking
  if (!S.turnSign) S.turnSign = now();
  var quiet = now() - S.turnSign;
  // The answer is written, nothing of Rouh's own is running, and no sound
  // has started. Then the turn is over and the speech is not coming.
  if (S.textDone && !S.tools && quiet >= SPEECH_GRACE_MS) { endTurnOnScreen(); return; }
  if (quiet < TURN_QUIET_MS) return;
  // Ask. The server is the only thing that knows whether the model is still
  // going, and its answer is a state message, which counts as a sign of life
  // and puts this clock back - so a genuinely long turn is never cut short
  // while the socket is working.
  if (now() - S.turnAsked >= TURN_QUIET_MS && send({ type: 'get_state' })) {
    S.turnAsked = now();
    return;
  }
  // Not even the asking got through, for long enough that nothing is coming
  // down this socket. Whatever the server is doing, this page is not being
  // told about it, so the turn on screen is finished here.
  if (quiet >= TURN_GONE_MS) endTurnOnScreen();
}

// The person pressed Stop or Escape. Both controls check for themselves that
// there is something to stop; this checks again, because a line saying "you
// stopped this" under an answer that finished an hour ago would be a lie.
// setBusy and setState both put the button away, so it is not done again here.
function stopTheTurn() {
  if (!turnIsRunning()) return;
  S.stopped = true;
  stopPlayback();
  markStopped();
  setBusy(false);
  setState('idle');
  fetch('/api/stop', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    // The conversation on this tab's screen, which is this tab's own:
    // another tab may be talking in another one.
    body: JSON.stringify({ chat: CHATS.active || '' }),
    credentials: 'same-origin'
  }).catch(function () {
    // The flag never landed, so the turn is still going on the server. Say
    // so rather than leave a screen that claims it stopped.
    notify('The stop did not reach the server. Say something to take over the turn.', { tone: 'error' });
  });
}

// The line under the answer, drawn once however many ways the stop arrives.
// A turn that was nothing but tools keeps its tools and gets the line under
// them; a turn that had not drawn anything yet gets a line of its own, so a
// press is never silent.
function markStopped() {
  placeSign(null);
  var host = T.assistant ? T.assistant.turn : null;
  if (!host) {
    var t = transcriptEl();
    var turns = t ? t.querySelectorAll('.turn.assistant') : null;
    host = turns && turns.length ? turns[turns.length - 1] : null;
    // Stopped before a word of it came: the line goes under the message it was for, not under the answer
    // before it, where nobody looks (`rouh/first_smooth.py`, stop_there).
    if (host && window.RouhSmooth && window.RouhSmooth.on('stop_there')) {
      // A message still waiting its turn was not what was stopped.
      var asked = t ? t.querySelectorAll('.turn.user:not(.waiting):not(.steered)') : null;
      var newest = asked && asked.length ? asked[asked.length - 1] : null;
      if (newest && (host.compareDocumentPosition(newest) & Node.DOCUMENT_POSITION_FOLLOWING)) host = null;
    }
  }
  if (!host) {
    var turn = newTurn('Rouh', 'assistant');
    turn.body.remove();
    host = turn.turn;
  }
  if (!host.querySelector('.turn-note.stopped')) {
    host.appendChild(el('div', 'turn-note stopped', STOP_SAID));
  }
  closeAssistant();
  scrollDown();
}

export { endTurnOnScreen, markStopped, noteTurnSign, onTurnEnd, pickUpRunningTurn, showStop, stillSpeaking, STOP_SAID,
  stopTheTurn, turnIsRunning, watchTheTurn };
