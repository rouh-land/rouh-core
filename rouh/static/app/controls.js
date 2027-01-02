/* Rouh's page, controls, composer, the speakers (section 11 of what was one app.js).
 *
 * Imports app/welcome.js first so that it runs after it, exactly where its
 * code ran in the one file: app.js says why that matters.
 *
 * Its parts are a module each since 2 January 2027: app/controls_mic_words.js, why the microphone
 * could not be had; app/controls_sidebar.js, the navigation opened and closed;
 * app/controls_edges.js, the two edges that are dragged; app/controls_panels.js, Chat and Canvas at
 * a desk; app/controls_panes.js, the one pane a phone shows; app/controls_screen.js, the window
 * measured; app/controls_fold.js, where the navigation button stands; app/controls_box.js, the
 * message box and whose it is; and app/controls_send.js, sending what is in it. They make only their
 * own variables when they run, just before this, which wires everything, in the order it always did,
 * and hands their names on to the other modules.
 */
import 'app/welcome.js';
import { shared } from 'app/shared.js';
import { $, edgeWatch, safeParse } from 'app/helpers.js';
import { cfg, DEFAULTS, load, saveCfg } from 'app/settings.js';
import { notify } from 'app/notices.js';
import { S, send } from 'app/socket.js';
import { A, acquireMic, beginUtterance, endUtterance, MIC, micWhy, releaseMic } from 'app/voice.js';
import { PB, speakerReady, stopPlayback } from 'app/playback.js';
import { orbExpand, ORBX, setState } from 'app/orb.js';
import { atBottom, movedBySelf, dropPartial, keepEnd, onTranscriptScroll, fingerOn, fingerSeen, readerHand,
  emptyWords, mineGo, minePaint, scrollDown, showStop, stopTheTurn, transcriptEl,
  watchTheTurn } from 'app/transcript.js';
import { LAYERS, paintCovered } from 'app/cards.js';
import { projectsClose } from 'app/runs.js';
import { composerKey, forkBtnPaint, FORKS, keysPlaceholder, sendTip, touchTyping } from 'app/chats.js';
import { addrChatIsShowing } from 'app/address.js';
import { unlockAudio } from 'app/attachments.js';
import { MICNOTE, onIPhone, micWords, micSaid, macMicWords, dictationRefused } from 'app/controls_mic_words.js';
import { sbSize, sbState, sbApply, sbSet, sbResized, accountMenuPlace } from 'app/controls_sidebar.js';
import { SB_DEFAULT, dragEdge, SB_W, sbWidth, KEY_CHAT_W, chatWidth, chatNow,
  chatRestore } from 'app/controls_edges.js';
import { panelsShown, panelsKeep, panelsAtLoad, panelsPress } from 'app/controls_panels.js';
import { pane, narrow, paintPaneButton, applyPane, setPane, canvasCross, paneForCols } from 'app/controls_panes.js';
import { pinTheViewport, typingHere, typingAnywhere, screenMetrics } from 'app/controls_screen.js';
import { placeFold } from 'app/controls_fold.js';
import { growSoon, growInput, boxMore, BOX_NEW, BOX_AT, boxFit, boxGive } from 'app/controls_box.js';
import { sendTyped } from 'app/controls_send.js';

/* ----------------------------------------------------------------- 11 */

function bindSlider(id, key, fmt) {
  var input = $(id), out = $(id + 'Val');
  input.value = cfg[key];
  out.textContent = fmt(cfg[key]);
  input.addEventListener('input', function () {
    cfg[key] = parseFloat(input.value);
    out.textContent = fmt(cfg[key]);
    saveCfg();
  });
}

bindSlider('openRatio', 'openRatio', function (v) { return v.toFixed(1); });
bindSlider('closeRatio', 'closeRatio', function (v) { return v.toFixed(1); });
bindSlider('silenceMs', 'silenceMs', function (v) { return Math.round(v) + ' ms'; });
bindSlider('preRollMs', 'preRollMs', function (v) { return Math.round(v) + ' ms'; });

$('resetSettings').addEventListener('click', function () {
  for (var k in DEFAULTS) cfg[k] = DEFAULTS[k];
  saveCfg();
  ['openRatio', 'closeRatio', 'silenceMs', 'preRollMs'].forEach(function (id) {
    $(id).value = cfg[id];
    $(id).dispatchEvent(new Event('input'));
  });
  setVoice(cfg.voiceReply);
});

// Dictation: press to start, say it all, press to finish. Pauses never end
// the turn while it is on, however long - the backup for when a long pause
// must not even start an answer. Ctrl+Shift+Space does the same from anywhere
// on the page, including while typing.
function showDictation(on) {
  S.dictating = !!on;
  var b = $('dictateBtn');
  if (b) {
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    b.title = on ? 'Stop (Ctrl+Shift+Space): what you said goes into the box, for you to send'
                 : 'Dictate (Ctrl+Shift+Space): press, say it all, press again: Rouh writes it into the box. Pauses never end it.';
  }
  var label = $('dictateLabel');
  if (label) label.textContent = on ? 'Stop' : 'Dictate';
  var note = $('dictationNote');
  if (note) note.hidden = !on;
  // While dictating the line is Cancel and Stop and nothing else (Petar, 10 December 2026: "Once I
  // start recording I need stop and cancel buttons. Cancel button can replace attach and image
  // generation. Maybe submit and fork and voice conversation should disappear too"): app.css,
  // `#composerBox.dictating`.
  var box = $('composerBox');
  if (box) box.classList.toggle('dictating', !!on);
  var cancel = $('dictateCancelBtn');
  if (cancel) cancel.hidden = !on;
}

/** @param {boolean} on @param {boolean} [cancel] Cancel rather than Stop: nothing goes into the box. */
function setDictation(on, cancel) {
  on = !!on;
  if (on === !!S.dictating) return;
  // Dictating with no microphone is not a state. Whoever turns it on has
  // already opened one: every caller goes through `withMic` first.
  if (on && !S.micReady) return;
  showDictation(on);
  // The server is told as well, and not because it decides anything here:
  // the browser holds the utterance open itself. It is so that nothing is
  // answered on a clock while somebody is still dictating, however long
  // they pause (rouh/turnmarks.py).
  send({ type: 'dictation', on: on });
  if (on) {
    // Dictation holds the utterance open itself and nothing but the hard
    // cap closes it. Something already being said to the voice conversation
    // is ended as that, so the dictated words start an utterance of their own
    // (it is the utterance's start that says its words go into the box).
    if (A.utterance) endUtterance('stop');
    DICT.pieces = [];
    A.held = true;
    beginUtterance();
  } else {
    A.held = false;
    if (cancel) {
      // Whatever is still on its way back is thrown away as it arrives, and so is what came back.
      DICT.drop = A.boxWaiting;
      DICT.pieces = [];
      endUtterance('cancel');
    } else {
      endUtterance('released');
      // The box it was said for, which may not be the one on the screen by the time its words are back.
      DICT.box = BOX_AT.id;
      // Nothing left on its way back: what came back goes into the box now.
      if (!A.boxWaiting) dictationIntoBox();
    }
    // A microphone Dictate opened for itself closes with it: dictating never
    // leaves the voice conversation on (Petar, 9 December 2026: "There is a
    // crappy bug that turns on also the live talk, which is not something I
    // want"). One the person had already opened for the conversation stays.
    if (dictMic) { dictMic = false; releaseMic(); micSays(); }
  }
}

//: Whether the microphone open now was opened by Dictate alone, so Finish
//: closes it again. The voice conversation taking it over (`setMic`) clears it.
var dictMic = false;

//: Dictation's pieces, held on the page until Stop. A dictation longer than MAX_UTTERANCE_MS is sent
//: in pieces, and each came straight into the box as it was written out, in the middle of the person
//: talking (Petar, 10 December 2026: "At some point after starting to dictate it breaks through and
//: starts writing text, which is unexpected"). Now nothing reaches the box until Stop, and then all
//: of it at once. `drop` counts the pieces still on their way back from a dictation that was cancelled.
var DICT = { pieces: /** @type {string[]} */ ([]), drop: 0, box: '' };

/** One piece of what was dictated, back from the server (`dictated`). Held while dictation goes on;
    the last one back after Stop puts the whole of it into the box.
    @param {string} text */
function dictated(text) {
  // Dictated words are never in the chat, not even half heard: a preview of them there is a stray.
  dropPartial();
  A.boxWaiting = Math.max(0, A.boxWaiting - 1);
  if (DICT.drop > 0) { DICT.drop--; return; }
  text = String(text || '').trim();
  if (text) DICT.pieces.push(text);
  if (S.dictating || A.boxWaiting) return;
  dictationIntoBox();
}

/** Cancel: the dictation ends, its microphone closes, and nothing goes into the box. */
function cancelDictation() {
  if (!S.dictating) return;
  setDictation(false, true);
  var box = $('input');
  // On a phone the keyboard stays as it was.
  if (box && !touchTyping()) box.focus();
}

/** The connection came back while the person was dictating. The server lost the piece it was hearing
    and does not know dictation is on, so it is told again and a new piece starts; the pieces already
    back stay. Left as it was, the page went on holding the turn open as ordinary speech, and what was
    said next was asked of Rouh and answered like the voice conversation (Petar, 10 December 2026: "It
    also seems to put messages live like the live conversation"). */
function dictationReconnected() {
  DICT.drop = 0;
  A.boxWaiting = 0;
  if (!S.dictating) return;
  if (!S.micReady) { showDictation(false); A.held = false; return; }
  send({ type: 'dictation', on: true });
  // The piece the old connection was hearing is gone with it; the next frame opens a fresh one, for the box.
  if (A.utterance) endUtterance('stop', true);
  notify('The connection dropped while you were dictating, so the last few seconds may be missing. Keep talking, then press Stop.');
}

/** Everything dictated, into the box at the cursor, never sent, so the person reads it and sends it themselves. */
function dictationIntoBox() {
  var text = DICT.pieces.join(' ').trim();
  DICT.pieces = [];
  if (S.state === 'thinking' && !S.busy) setState('idle');
  if (!text) {
    notify('Nothing was heard while you were dictating. Try again a little closer to the microphone.');
    return;
  }
  if (DICT.box && DICT.box !== BOX_AT.id) {
    boxGive(DICT.box, text);
    notify(DICT.box === BOX_NEW ? 'What you dictated is in the box on Chats.'
      : 'What you dictated is in the box of the chat you were in.');
    return;
  }
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  if (!box) return;
  var mine = document.activeElement === box;
  var at = mine ? box.selectionStart : box.value.length;
  var end = mine ? box.selectionEnd : at;
  var before = box.value.slice(0, at), after = box.value.slice(end);
  var lead = before && !/\s$/.test(before) ? ' ' : '';
  var tail = after && !/^\s/.test(after) ? ' ' : '';
  box.value = before + lead + text + tail + after;
  var caret = (before + lead + text).length;
  box.dispatchEvent(new Event('input', { bubbles: true }));
  // On a phone the keyboard stays as it was, and the newest words are the ones in view.
  if (mine || !touchTyping()) box.focus();
  try { box.setSelectionRange(caret, caret); } catch (e) {}
  if (!mine && document.activeElement !== box) box.scrollTop = box.scrollHeight;
}

// Pressing Dictate is asking to be listened to, so it is one of the two
// presses allowed to open the microphone - the other being the microphone
// button itself - and the only thing that does the opening is `withMic`,
// which owns that decision for both of them.
function toggleDictation() {
  if (S.dictating) { setDictation(false); return; }
  // Pressed again while waiting for another app to let go: this press asks now, and waits afresh.
  stopWaitingForMic();
  // The voice conversation already has the microphone: dictate on it, and it
  // stays the conversation's when Finish is pressed.
  if (S.micReady) { setDictation(true); return; }
  // Otherwise Dictate opens one for itself and does not turn the voice
  // conversation on: `S.muted` stays as it is, the microphone button keeps
  // saying the conversation is off, and Finish closes it again (`dictMic`).
  if (!S.voiceKey) { voiceNeedsKey(); return; }
  micTrouble = '';
  dictMic = true;
  // Pressed again after it failed: the old card goes, and the button says it is asking, so the
  // answer that comes back is plainly a new one (trial 2078: "I can't tell whether Dictate checked
  // again and failed the same way, or whether it ignored me").
  if (MICNOTE.card) { MICNOTE.card.remove(); MICNOTE.card = null; }
  dictateAsking(true);
  acquireMic().then(function () {
    dictateAsking(false);
    if (dictMic && S.micReady) setDictation(true);
  }, function (err) {
    dictateAsking(false);
    if (!dictMic) return;
    dictMic = false;
    releaseMic();
    micSays();
    if (micWhy(err) === 'busy') { waitForMic(); return; }
    dictationRefused(err);
  });
}

/** Dictate's button while the microphone is being asked for. @param {boolean} on */
function dictateAsking(on) {
  var label = $('dictateLabel');
  if (label && !S.dictating) label.textContent = on ? 'Asking\u2026' : 'Dictate';
  var b = $('dictateBtn');
  if (b) b.classList.toggle('asking', on);
}

/* Dictate waiting for a microphone another app has. On an iPhone a dictation keyboard such as Wispr
   Flow, a call or a recording holds the microphone and Safari is refused it (`micWhy`, 'busy'). The
   press is not wasted: Dictate asks again by itself when the page is come back to, when it gets the
   focus, and every few seconds for a minute and a half, and starts the moment the microphone is free.
   Past that it says what to do. Nothing here opens a microphone the person did not press for: the
   wait belongs to that one press, and Stop waiting, another press of Dictate or the time running out
   ends it. */
var WAIT = { until: 0, timer: 0, tries: 0, trying: false, notice: /** @type {{ remove: () => void } | null} */ (null) };
var WAIT_FOR_MS = 90000;
var WAIT_STEPS = [2000, 3000, 4000, 6000, 8000, 10000];

function waitForMic() {
  stopWaitingForMic();
  WAIT.until = Date.now() + WAIT_FOR_MS;
  WAIT.tries = 0;
  WAIT.notice = notify('Another app is using the microphone.', {
    tone: 'warning', lasting: true, now: true,
    body: (onIPhone() ? 'A dictation keyboard, a call or a recording may have it.'
      : 'Another app or tab may have it.') + ' Dictate starts by itself once it lets go.',
    action: { label: 'Stop waiting', run: function () { stopWaitingForMic(); } }
  });
  nextMicTry();
}

function nextMicTry() {
  clearTimeout(WAIT.timer);
  if (!WAIT.until) return;
  var ms = WAIT_STEPS[Math.min(WAIT.tries, WAIT_STEPS.length - 1)];
  WAIT.timer = window.setTimeout(tryMicAgain, ms);
}

/** One more ask, while Dictate waits. */
function tryMicAgain() {
  if (!WAIT.until || WAIT.trying || S.dictating) return;
  if (Date.now() > WAIT.until) { gaveUpWaiting(); return; }
  // In the background nothing is asked: the page come back to asks at once (below).
  if (document.visibilityState === 'hidden') { nextMicTry(); return; }
  WAIT.tries++;
  WAIT.trying = true;
  dictMic = true;
  acquireMic().then(function () {
    WAIT.trying = false;
    if (!WAIT.until) return;
    if (dictMic && S.micReady) {
      endWait();
      setDictation(true);
    } else nextMicTry();
  }, function (err) {
    WAIT.trying = false;
    if (!WAIT.until) return;
    dictMic = false;
    releaseMic();
    micSays();
    if (micWhy(err) !== 'busy') { endWait(); dictationRefused(err); return; }
    nextMicTry();
  });
}

/** The wait over, its notice gone with it. */
function endWait() {
  WAIT.until = 0;
  clearTimeout(WAIT.timer);
  if (WAIT.notice) { WAIT.notice.remove(); WAIT.notice = null; }
}

/** Stop waiting, from the notice or another press: an ask still on its way is thrown away. */
function stopWaitingForMic() {
  if (!WAIT.until && !WAIT.notice) return;
  var asking = WAIT.trying;
  endWait();
  WAIT.trying = false;
  if (asking && dictMic && !S.dictating) { dictMic = false; releaseMic(); micSays(); }
}

function gaveUpWaiting() {
  endWait();
  var e = new Error('another app kept the microphone for ' + Math.round(WAIT_FOR_MS / 1000) + ' seconds');
  e.name = 'MicBusy';
  dictationRefused(e, true);
}

function micAskNow() { if (WAIT.until && document.visibilityState === 'visible') { clearTimeout(WAIT.timer); tryMicAgain(); } }
document.addEventListener('visibilitychange', micAskNow);
window.addEventListener('pageshow', micAskNow);
window.addEventListener('focus', micAskNow);

var dictateBtn = $('dictateBtn');
if (dictateBtn) dictateBtn.addEventListener('click', toggleDictation);
var dictateCancel = $('dictateCancelBtn');
if (dictateCancel) dictateCancel.addEventListener('click', cancelDictation);
document.addEventListener('keydown', function (e) {
  if (e.code === 'Space' && e.ctrlKey && e.shiftKey && !e.altKey && !e.metaKey && !e.repeat) {
    e.preventDefault();
    toggleDictation();
  }
});

// The build lines in Settings are filled in when the page is served. Opened
// straight from the folder there is nobody to fill them in, so the curly
// braces become something a person can read instead.
(function () {
  var num = $('verNum'), rev = $('verRev'), v = $('verWhen');
  if (num && num.textContent.indexOf('{{') >= 0) num.textContent = 'dev';
  if (rev && rev.textContent.indexOf('{{') >= 0) rev.textContent = 'local';
  if (!v) return;
  // The tooltip carries the same line and is filled in the same way, so it
  // needs the same fallback.
  if (v.title.indexOf('{{') >= 0) v.title = 'Opened from the folder, not served';
  var t = v.textContent;
  if (t.indexOf('{{') >= 0) { v.textContent = 'not a checkout'; return; }
  // "729d3fb, committed 8 Sep 2026". The commit is on the line above, so the
  // only thing this row has left to say is the date.
  var at = t.indexOf(', committed ');
  v.textContent = at >= 0 ? t.slice(at + 12) : t;
}());

/* ------------------------------------------------ folding the columns */

/* The transcript can still be folded away for the length of a visit -
   `set_panels` asks for it out loud, and the index does it while it has the
   window - but nothing on the page is a button for it any longer, and so
   **it is never written down**.

   It was, and that is how a browser could be left with no conversation in
   it at all. The control that folded it was the one on the canvas bar that
   gave the canvas the whole screen; it wrote `chat: false` here, and when
   it went on 21 September 2026 the last thing that could write `true` went
   with it. Anybody who had ever pressed it came back to a page with the
   column gone, a New chat they could not see and a chat in the rail that
   opened into nothing. A setting no control can undo must not outlive the
   tab, whatever is in this key from before.

   Since 23 October 2026 there is a control for it again, the Chat rail
   that a hidden chat leaves at the side of the screen, which can always
   undo it.
   So the fold is written down once more, but per chat and beside the
   canvas's, never in this key (`KEY_PANELS`, under "the two panels"). */
var KEY_COLS = 'rouh.columns.v1';
var KEY_SB_W = 'rouh.sidebar.width.v1';
var cols = (function () {
  // `chat` is not read back from this key: see above. It and `canvas` are
  // the conversation's own, read back per chat (`panelsForChat`). `canvas` is the conversation's own, read
  // back per chat once the page knows which chat it is in (`panelsForChat`);
  // until then it is what the address says (`panelsAtLoad`).
  var out = { tasks: true, chat: true, canvas: true };
  var saved = safeParse(load(KEY_COLS)) || {};
  if (typeof saved.tasks === 'boolean') out.tasks = saved.tasks;
  return out;
})();

var SB = { size: sbSize(), open: false };
SB.open = SB.size === 'wide' ? cols.tasks : false;

/* What the tasks hold of the window while they are loaded, and what they
   give back.

   The conversation, for the whole of the tasks and not only for the index.
   The index is two columns of tasks and a task's own page is a page built to
   be read; neither of them is a third of a window. Walking from the index
   into a task and having the window shrink under the press is the shape of
   the thing changing for no reason the person asked for.

   **The navigation is not theirs to take.** It was, until 22 September 2026:
   opening the tasks folded it away and closing them put it back. That is one
   column too many. The navigation is the way to every other part of Rouh and
   it has a glyph, a key and a saved fold of its own, so where the person
   left it is where it stays - open beside the tasks if that is how they had
   it, shut if not. Nothing here reads or writes it any more, which is also
   why there is no "what it was before" to keep: there is no before.

   The cross is what gives the conversation back, and it is beside the
   breadcrumb where the reader already is.

   One exception, and it is the whole of `chatIsWanted`: somebody opening a
   conversation gets one they can see. The rail and the list of chats and
   tasks are lists of conversations, so picking a row there is asking to read
   it, and New chat is asking to start one. The column comes back and stays
   back until the tasks are closed - taking it away again on the next press
   of the breadcrumb would be arguing with them. */
var TASKS_ON = false;
var TASKS_FULL = false;

//: Whether the conversation has been asked for since the tasks took the
//: window. It is on the page for the rest of this visit to them.
var CHAT_KEPT = false;

function tasksHold(on) {
  on = !!on;
  if (on !== TASKS_ON) {
    TASKS_ON = on;
    if (on) CHAT_KEPT = false;
  }
  TASKS_FULL = on && !CHAT_KEPT;
  sbApply();
  growSoon();
}

/* The tasks take the conversation back.
 *
 * The mirror of `chatIsWanted` below, and the one thing that undoes it: the
 * task browser pressed in the navigation is the person asking for the whole
 * of the window beside it (`tasksBrowse`), which outranks a conversation
 * they opened earlier in this visit to the tasks. Nothing else clears this:
 * a press of the breadcrumb is not an argument about the columns.
 */
function tasksTakeChat() { CHAT_KEPT = false; }

// Somebody is opening a conversation, so the conversation has to be on the
// page. What is loaded in the canvas is left exactly as it is, and so is the
// navigation: this is about the one column that has no control of its own.
function chatIsWanted() {
  CHAT_KEPT = true;
  // The projects are laid over this column, so a chat opened while they are
  // up would be opened onto a screen nobody can see.
  projectsClose();
  if (!TASKS_FULL && cols.chat) return;
  TASKS_FULL = false;
  // And whatever folded it before this - `set_panels`, asked out loud - is
  // over too. They are opening a conversation; they get one they can see.
  cols.chat = true;
  sbApply();
  growSoon();
}

/* The conversation put away, from the cross over it or a second press of
   the sparkle on the page, so the page has the window. Petar, 1 October
   2026: "sometimes I want the full screen for the content and I want to
   invoke the chat only at some moments."

   The mirror of `chatIsWanted`, and nothing more than a fold: what was said
   on either side is all still there when the sparkle brings it back. Over
   the tasks it is the tasks holding the window again, exactly as they did
   before it was opened; anywhere else it is the column folded, as
   `set_panels` folds it. Neither is remembered past this visit. On a phone
   the conversation is a pane, and putting it away is going to the other. */
function chatPutAway() {
  if (narrow()) { setPane('canvas'); return; }
  // Whatever puts the conversation away gives the canvas the window, so the
  // screen is never left with neither of them on it.
  cols.canvas = true;
  if (TASKS_ON) { CHAT_KEPT = false; TASKS_FULL = true; }
  else { cols.chat = false; panelsKeep(); }
  var col = $('chatCol');
  if (col && document.activeElement && col.contains(document.activeElement)) {
    try { /** @type {HTMLElement} */ (document.activeElement).blur(); } catch (err) {}
  }
  sbApply();
  growInput();
}

// Whether the conversation is on the screen now, wherever it is.
function chatOnScreen() {
  if (narrow()) return pane === 'chat';
  return addrChatIsShowing();
}

// Set from outside: the assistant asking for a column to open or close.
// Only the keys that were sent are changed, so "hide the transcript" leaves
// the sidebar alone.
window.setCols = function (want) {
  var touched = false;
  if (typeof want.tasks === 'boolean') { SB.open = want.tasks; touched = true; }
  if (typeof want.chat === 'boolean') { cols.chat = want.chat; touched = true; }
  if (typeof want.canvas === 'boolean') { cols.canvas = want.canvas; touched = true; }
  if (!touched) return;
  // Never neither: whichever was asked for last stays (`panelsShown`).
  if (!cols.chat && !cols.canvas) {
    if (want.canvas === false) cols.chat = true; else cols.canvas = true;
  }
  // Asked for out loud is as much the person's choice as a press of a
  // panel's own control, so it is this chat's from now on.
  if (typeof want.chat === 'boolean' || typeof want.canvas === 'boolean') panelsKeep();
  // Being asked out loud for a column is the person saying what they want on
  // the screen, which outranks anything the tasks are holding. They hold
  // nothing after this, so closing them gives nothing back over it either.
  TASKS_ON = TASKS_FULL = false;
  sbApply();
  if (narrow()) { var p = paneForCols(want); if (p) setPane(p); }
  growInput();
};

if ($('sidebarToggle')) {
  $('sidebarToggle').addEventListener('click', function () {
    // The button is over everything, the orb opened over the whole screen
    // included, so from there it puts the orb back first: the navigation
    // it opens is what the person asked for, and it has to be seen.
    if (ORBX.open) { orbExpand(false); sbSet(true); return; }
    sbSet(!SB.open);
  });
}
if ($('sbScrim')) {
  $('sbScrim').addEventListener('click', function () { sbSet(false); });
}

// A page reloaded with the drawer open comes back with it shut, on the
// drawer's entry: it is the address's entry from here on.
try {
  if (history.state && history.state.rouhDrawer) history.replaceState(null, '', location.href);
} catch (err) {}

/* Escape. Before anything under the drawer hears it: one press closes one
   thing, and the drawer is the thing in front. A menu open inside it, a
   name being typed into it, or the notifications its bell opened over it
   (`notices.js`), is nearer still and keeps the key. */
window.addEventListener('keydown', function (e) {
  if (e.key !== 'Escape' || e.defaultPrevented || sbState() !== 'over' || ORBX.open) return;
  if (document.querySelector('.menu:not([hidden]), #notices[data-mode="list"]')) return;
  var where = document.activeElement;
  if (where && where.closest && where.closest('input, textarea, select, dialog, [contenteditable="true"]')) return;
  e.preventDefault();
  e.stopPropagation();
  sbSet(false);
}, true);

/* The key. Cmd+B on a Mac, Ctrl+B everywhere else, which is what every
   program with a sidebar has settled on. It is taken even while the text box
   has the cursor: a plain textarea does nothing with it, and the person
   pressing it meant the sidebar. */
(function () {
  var mac = /Mac|iPhone|iPad|iPod/.test(navigator.platform || navigator.userAgent || '');
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'b' && e.key !== 'B') return;
    if (e.altKey || e.shiftKey) return;
    if (mac ? !e.metaKey : !(e.ctrlKey && !e.metaKey)) return;
    e.preventDefault();
    sbSet(!SB.open);
  });
}());

sbWidth(Number(load(KEY_SB_W)) || SB_DEFAULT);

dragEdge($('sbResize'), {
  key: KEY_SB_W,
  at: function (e) { return e.clientX - $('tasksPanel').getBoundingClientRect().left; },
  set: sbWidth,
  now: function () { return SB_W; }
});

dragEdge($('chatResize'), {
  key: KEY_CHAT_W,
  at: function (e) {
    return e.clientX - $('chatCol').getBoundingClientRect().left - FORKS.reserve;
  },
  set: chatWidth,
  now: chatNow
});

// Who is signed in, at the foot of the sidebar. The name is stamped into the
// page when it is served - the nickname on their profile, their name, or the
// name they sign in with - so there is nothing to ask anybody for; the circle
// is its first letter, or its first two words' letters where it has two.
// Saving the profile says it again (`ownName`).
ownName('');

/** @param {string} said what the profile now calls them, or '' for what the page was served with */
function ownName(said) {
  var login = ($('whoAmI') && $('whoAmI').textContent || '').trim();
  var name = $('sbAccountName'), face = $('sbAvatar');
  var who = String(said || '').trim() || (name && name.textContent || '').trim();
  if (!who || who === 'Account') who = login;
  if (!who) return;
  if (name) { name.textContent = who; }
  var row = $('accountRow');
  if (row) row.title = 'Signed in as ' + (login || who);
  if (face) {
    // Two letters where there are two words to take them from, one where
    // there is one: "AL" for alex is not initials, it is the start of a
    // word with the rest cut off.
    var parts = who.split(/[\s._-]+/).filter(Boolean);
    face.textContent = parts.length > 1
      ? parts[0].charAt(0) + parts[1].charAt(0) : who.charAt(0);
  }
}

// What is behind the person's own name: Edit, which opens their profile,
// and signing out. They were two loose icons on a row under the name until
// 20 September 2026, which spent a row of the column on two things nobody
// presses in a day.
//
// The same menu as every three dots here (`menu.js`): a press anywhere
// else puts it away, and so do Escape and choosing an item.
var accountMenu = RouhMenu.bind($('accountRow'), $('accountMenu'), { align: accountMenuPlace });

panelsAtLoad();
if ($('chatHide')) $('chatHide').addEventListener('click', function () { panelsPress('chat'); });
if ($('canvasHide')) $('canvasHide').addEventListener('click', function () { panelsPress('canvas'); });
if ($('railChat')) $('railChat').addEventListener('click', function () { panelsPress('chat'); });
if ($('railCanvas')) $('railCanvas').addEventListener('click', function () { panelsPress('canvas'); });

// Crossing from a desk to a phone or a tablet: the panel that was alone on
// the desk is the pane, and nothing is held at a width a pane does not have.
var WAS_NARROW = narrow();
window.addEventListener('resize', function () {
  var n = narrow();
  if (n === WAS_NARROW) return;
  WAS_NARROW = n;
  ['chatCol', 'canvasPanel'].forEach(function (id) { if ($(id)) $(id).classList.remove('held'); });
  if (!n) return;
  var shown = panelsShown();
  if (!shown.chat) setPane('canvas');
  else if (!shown.canvas) setPane('chat');
});

// Three sizes of window, and the sidebar is a different thing in each. The
// pane row below has its own listener on the same event; neither knows about
// the other, and neither has to.
window.addEventListener('resize', sbResized);

sbApply(true);
chatRestore();

// Said again the moment it changes, rather than by every way of putting a
// card on the canvas or a layer over it remembering to: a card going out or
// coming home is a child of `#cards` arriving or leaving, and a layer is its
// `hidden` going on or off.
(function () {
  if (typeof MutationObserver !== 'function') return;
  var watch = new MutationObserver(function () { paintCovered(); paintPaneButton(); });
  var out = $('cards');
  if (out) watch.observe(out, { childList: true });
  for (var i = 0; i < LAYERS.length; i++) {
    var node = $(LAYERS[i]);
    if (node) watch.observe(node, { attributes: true, attributeFilter: ['hidden'] });
  }
})();

applyPane();
// The bare canvas's words and its switch wait for this (app.css, `panes-ready`): before the page's
// code has run nothing is on the canvas yet, and a phone on a slow line read "Cards open in Chat |
// Canvas" over an empty screen for a moment (Petar, 17 December 2026).
document.documentElement.classList.add('panes-ready');

if ($('canvasToggle')) {
  $('canvasToggle').addEventListener('click', function () {
    if (pane === 'canvas') canvasCross();
    else setPane('canvas');
  });
}

/** The page in a frame that says a field of its own is being typed in (`typing_script` in rouh/pages.py), or null.
    @type {MessageEventSource | null} */
var frameTyping = null;
/** Takes the keyboard's room at the foot of a phone's screen for something else of the box's, or gives it back.
    @type {(on: boolean) => number} the height taken, in pixels */
var footRoom = function () { return 0; };
/** Whether the message box is being written in on a phone (`boxFolds`): pressed, typed in, or its keyboard up. The cursor
    alone does not say so: the page can put it there with no keyboard, and Android's Back takes the keyboard and leaves it.
    `up` is whether its keyboard is up, `left` when the box was last left. */
var TYPED = { here: false, up: false, left: 0 };
(function () {
  var vv = window.visualViewport;
  if (!vv) return;
  var root = document.documentElement;
  /* Whether an on-screen keyboard is up. The one place that decides it, for everything that steps aside while
     somebody types (`html.kb-up`): the bar at the foot, the bars at the sides and the row under the title.

     `full` is the tallest the window has been seen at this width with no keyboard, which is the only honest
     yardstick: the bar at the foot measured against `window.innerHeight` until 22 December 2026, which on an
     iPhone shrinks with the keyboard a moment after the visible part does, so whether the bar went or stayed
     was a race (Petar: "Those disappear and appear ... it becomes a different layout for the same thing").
     It only grows while somebody types or has just stopped, because the first reading after a field is left is
     often still the short one; settled and quiet, it is read afresh. A keyboard is two hundred pixels and
     more: a hardware keyboard's own bar of suggestions is under 120, and a desk's window made shorter has no
     finger on it. */
  var KB = { full: 0, wide: 0, left: 0, tall: 0, room: 0, until: 0, none: false, foot: 0, dragAt: 0 };
  var touch = window.matchMedia ? window.matchMedia('(any-pointer: coarse)') : null;
  /** @param {number} seen what can be seen now */
  function keyboardUp(seen) {
    var typing = typingAnywhere(), wide = window.innerWidth, at = Date.now();
    if (wide !== KB.wide) {
      KB.wide = wide;
      // Turned on its side with the keyboard up: the glass itself, less a browser's own bars.
      KB.full = typing ? Math.min(window.innerHeight > wide ? Math.max(screen.width, screen.height)
        : Math.min(screen.width, screen.height), window.outerHeight || Infinity) - 100 : seen;
    }
    if (typing) KB.left = 0; else if (!KB.left) KB.left = at;
    if (seen > KB.full || (!typing && at - KB.left > 800 && document.activeElement === document.body)) KB.full = seen;
    if (!touch || !touch.matches || KB.full - seen <= 120) return false;
    // Left for a moment and taken up again, as when the chat changes under it, it never flickers.
    return typing || (root.classList.contains('kb-up') && at - KB.left < 150);
  }

  function setScreenHeight() {
    /* Zoomed in, by a pinch or by Safari deciding a field wanted a closer
       look. Rebuilding the page around a magnifying glass is not what
       anybody means by zooming in, so the page stops being pinned and goes
       back to being an ordinary document that pans the ordinary way.

       Leaving it pinned was the other half of 20 September 2026: the body
       stayed `position: fixed` at the full height of the window while the
       person was looking at a third of it through a magnifying glass, so
       panning around went off the bottom of the page into the background and
       the way back to the message box was not obvious. A page in the normal
       flow pans over its own content and cannot do that. */
    var zoomed = vv.scale > 1.01;
    root.classList.toggle('zoomed', zoomed);
    if (zoomed) {
      root.style.removeProperty('--screen-h');
      root.style.removeProperty('--screen-top');
      return;
    }
    /* Both are written every single time, including when they are 0. An
       earlier version wrote the offset only when it was worth writing and
       left it behind when it was not, which is a value that can stick; this
       cannot, because every event that could change it rewrites it. */
    var m = screenMetrics();
    // Slid down its own page after all: put back where it belongs, and only what will not go back is followed.
    // Never while a finger is moving the page or has just let it go: the two would pull against each other at
    // every frame, which is how the chat shook at its end on 22 December 2026.
    if (m.top > 0 && window.scrollY > 0 && Date.now() - KB.dragAt > 500) {
      window.scrollTo(0, 0);
      m = screenMetrics();
    }
    // The keyboard is on its way (`makeRoom`): the page is already as tall as it will leave.
    if (KB.until) {
      if (KB.full - m.seen > 120 || Date.now() > KB.until) {
        KB.none = KB.full - m.seen <= 120 && typingHere();
        KB.until = 0;
      } else m.seen = KB.room;
    }
    // The camera or the photos stand where the keyboard would (`footRoom`).
    var foot = KB.foot && !typingAnywhere() && !KB.until ? KB.foot : 0;
    if (foot) m.seen = Math.max(200, m.page - foot);
    root.style.setProperty('--screen-h', m.seen + 'px');
    root.style.setProperty('--screen-top', m.top + 'px');
    /* Whether an on-screen keyboard is up, for the stylesheet: the foot of
       the page is then the top of the keyboard, not the foot of the glass,
       and the home indicator's room under the text box is a band of nothing
       between the two. Petar, 6 December 2026, an iPhone in General Chat:
       "Why do we have that empty space there?" - iOS keeps
       `safe-area-inset-bottom` at 34 with the keyboard up. The height with
       nobody typing is the yardstick, because with
       `interactive-widget=resizes-content` (and in an app whose web view is
       resized for the keyboard) the layout viewport shrinks too. */
    var up = !!KB.until || !!foot || keyboardUp(Math.min(m.seen, Math.round(vv.height) || m.seen));
    if (up && !foot && !KB.until && KB.full - m.seen > 120) { KB.tall = KB.full - m.seen; KB.none = false; TYPED.up = TYPED.up || document.activeElement === input; }
    if (TYPED.up) TYPED.here = up;
    if (!up) TYPED.up = false;
    if (root.classList.contains('kb-up') !== up) {
      root.classList.toggle('kb-up', up);
      if (!up) refreshOnceSettled(AFTER_CHANGE);
    }
    // How tall the text box is allowed to grow is a share of the screen, and
    // the screen has just changed size.
    growInput();
    /* And the menu button, with the orb's circle on it, goes back to just above
       the text box. Moving the page to where the window is moves the box
       without changing its size, so nothing else tells the button. Petar,
       7 December 2026, in the iPhone app: "the menu button orb goes far off up.
       It should always be right above the input always ... Sometimes it is even
       missing." The keyboard's slide was read a moment after the button was
       placed (the later readings above), the box went down with it, and the
       circle stayed where the box had been: over the chat's name at the top, or
       above the screen altogether with a long message in the box. */
    queueFold();
  }

  /* Every measurement is read once more after the screen has had time to
     settle, and that later reading is the one that stays.

     Petar, 3 October 2026, on an iPad, with a page on the canvas
     (fr_56dcf4e03baf): "There is some kind of line that breaks my page into
     two and cause problems. We shouldn't have two sections". The page ended
     a keyboard's height above the foot of the glass, with the bare
     background under it and the navigation button alone at the bottom: the
     height read while a keyboard was up, or on its way down, had stayed
     after it had gone. Safari tells the page the keyboard is moving, but
     nothing promises an event once it has stopped, and a field inside the
     canvas's frame never reaches the focus handlers below at all. So every
     event that could move the window also books two later readings, and a
     window resize, focus leaving a field, focus coming back from the frame
     and the page being shown again are each such an event. */
  var settleTimers = [];
  function measureAndSettle() {
    setScreenHeight();
    settleTimers.forEach(clearTimeout);
    settleTimers = [setTimeout(setScreenHeight, 300), setTimeout(setScreenHeight, 900)];
  }

  /* Doing what the keyboard does, once the page has settled.

     Petar, 15 to 17 December 2026, an iPhone, Rouh on the home screen: a band
     of pure black under the top bar on every screen (a side chat, Thoughts,
     History, the canvas's pages), the content under it cut off at a hard
     straight edge, there for a tap, a long press and a selection but never
     drawn, blinking as it scrolled; and "the problem disappears when I tap on
     the input and keyboard appears", until the next load. What goes missing
     is only what iOS draws in tiles (a scroller's contents, a framed page,
     the page's own background, which is why the band is the black behind
     the page and not a colour of the page's), while the small layers drawn
     whole (the bars, the pills, the orb) are all there. WebKit on an iPhone
     paints tiles only inside the part of the page it has been told is on
     the glass, and a home-screen app launched with that not yet final (the
     34 pixels at the foot, under `wholeGlass`, are the same fault) keeps the
     wrong part for as long as nothing changes the page's size. The keyboard
     changes it: the page shrinks, WebKit works out the visible part afresh
     and every layer is tiled again. It never happened in desktop Chromium,
     Playwright's WebKit or the simulator, none of which start that way.

     So once the page has loaded, and again whenever it is shown, the
     document and the body are made one pixel taller for two frames and put
     back: WebKit reads a new page size, works the visible part out again
     and lays the screen out again, which is the whole of what the keyboard
     did. The pixel is below the foot of the glass, inside a document that
     hides its overflow, so nothing moves on the screen. Not while a
     keyboard is up, when its own measuring is in charge, nor
     zoomed in, when the page is not pinned. */
  var refreshing = false;
  function refreshGeometry() {
    // A field with the cursor in it and no keyboard up (one attached, or a page that puts the cursor there itself, as the
    // task browser did until 2 January 2027) is no reason to wait: only a keyboard that is there or on its way is.
    if (refreshing || (typingAnywhere() && root.classList.contains('kb-up')) || root.classList.contains('zoomed')) return;
    if (!window.matchMedia || !window.matchMedia('(max-width: 899px)').matches) return;
    refreshing = true;
    setScreenHeight();
    root.classList.add('geometry-refresh');
    void root.offsetHeight;
    requestAnimationFrame(function () {
      requestAnimationFrame(function () {
        root.classList.remove('geometry-refresh');
        refreshing = false;
        setScreenHeight();
      });
    });
  }
  /* And once the keyboard has gone, and once a page in a frame has come.

     Petar, 2 January 2027, on an iPad held upright: "bottom part of the screen is not being used". All tasks was
     opened from the menu two seconds after typing in a chat; the canvas and the bar at the foot were in their
     right places, but the framed list was drawn only as far down as the keyboard had left, with the bare
     background under it. The page's own heights were right by then, so measuring again changed nothing, and the
     refresh above had been made only at launch and on coming back. Never seen in the simulator, as above. The
     frame is made a pixel shorter for the same two frames (app.css), so the page inside is laid out again too. */
  var AFTER_CHANGE = [400, 1200, 3000];
  /** @type {number[]} */
  var refreshTimers = [];
  /** @param {number[]} [after] when to, in ms; the launch's own times without it */
  function refreshOnceSettled(after) {
    refreshTimers.forEach(clearTimeout);
    // Over LTE the page goes on arriving after `load`, and the frame in the
    // canvas later still, so the refresh is made again as it settles.
    refreshTimers = (after || [0, 1000, 3000, 8000]).map(function (ms) { return setTimeout(refreshGeometry, ms); });
  }
  if (document.readyState === 'complete') refreshOnceSettled();
  else window.addEventListener('load', function () { refreshOnceSettled(); }, { once: true });
  // A frame's `load` does not bubble, so it is heard on its way down. Only the canvas's page, not a card's small one.
  document.addEventListener('load', function (e) {
    if (e.target instanceof HTMLIFrameElement && e.target.closest('#tasksBody')) refreshOnceSettled(AFTER_CHANGE);
  }, true);

  vv.addEventListener('resize', measureAndSettle);
  vv.addEventListener('scroll', measureAndSettle);
  window.addEventListener('resize', measureAndSettle);
  window.addEventListener('focus', measureAndSettle);
  window.addEventListener('blur', measureAndSettle);
  window.addEventListener('pageshow', function () { measureAndSettle(); refreshOnceSettled(); });
  document.addEventListener('focusout', function () { KB.until = 0; measureAndSettle(); setTimeout(setScreenHeight, 160); });
  document.addEventListener('visibilitychange', function () {
    if (!document.hidden) { measureAndSettle(); refreshOnceSettled(); }
  });
  window.addEventListener('orientationchange', function () {
    // The measurement is wrong until the turn is over, and the glass is a
    // different width now, so the width is worth pinning again.
    setTimeout(function () { pinTheViewport(); setScreenHeight(); refreshOnceSettled(); }, 120);
  });
  /* Room for the keyboard before it comes, so the window has no reason to move.

     Petar, 22 December 2026, on his iPhone: the title row "goes up when the keyboard slides and another
     instance of the title covers it ... We should have only one instance with the title row and it should not
     budge". Measured in the app on an iOS 26 simulator: the box takes the focus at the foot of the glass, under
     where the keys will be, so iOS slides the whole window up with the keyboard (345 pixels) to show it, the
     title with it, and the page is then put back under the window (`--screen-top`), title and all: that is
     the second title. So a tap on the box first makes the page as tall as the keyboard will leave it - its
     height is remembered from the last time, or taken as two fifths of the glass - and only then gives the box
     the focus: it is above the keys already, and nothing slides. If no keyboard comes (one is attached), the
     page is tall again in a moment, and the next tap does not make room. */
  function makeRoom() {
    if (KB.none || !KB.full || root.classList.contains('kb-up')) return;
    KB.room = KB.full - (KB.tall || Math.round(KB.full * 0.4));
    KB.until = Date.now() + 1100;
    setScreenHeight();
    setTimeout(setScreenHeight, 1120);
  }
  footRoom = function (on) {
    KB.foot = on ? KB.tall || Math.round((KB.full || window.innerHeight) * 0.38) : 0;
    setScreenHeight();
    return KB.foot;
  };
  /** Where in the box's words a finger is, for the cursor: the words laid out again exactly over the box.
      @param {HTMLTextAreaElement} box @param {number} x @param {number} y @returns {number} -1 when it cannot be told */
  function wordAt(box, x, y) {
    if (!box.value || !document.caretRangeFromPoint) return box.value ? -1 : 0;
    var b = box.getBoundingClientRect(), cs = getComputedStyle(box), twin = document.createElement('div');
    // A bigger text size of theirs is a zoom of the box (`text_size`), so of its twin too.
    var z = box.offsetWidth ? b.width / box.offsetWidth : 1;
    ['font', 'letterSpacing', 'lineHeight', 'padding', 'border', 'boxSizing', 'textAlign'].forEach(function (k) {
      /** @type {any} */ (twin.style)[k] = /** @type {any} */ (cs)[k];
    });
    twin.style.cssText += ';position:fixed;z-index:2147483647;margin:0;opacity:0.01;overflow:hidden;white-space:pre-wrap;overflow-wrap:break-word;'
      + 'zoom:' + z + ';left:' + b.left / z + 'px;top:' + b.top / z + 'px;width:' + b.width / z + 'px;height:' + b.height / z + 'px';
    twin.textContent = box.value;
    document.body.appendChild(twin);
    twin.scrollTop = box.scrollTop;
    var at = document.caretRangeFromPoint(x, y);
    var got = at && at.startContainer === twin.firstChild ? at.startOffset : -1;
    twin.remove();
    return got;
  }
  /** The nearer edge of the word a finger landed in, which is where an iPhone puts the cursor: what is written next never
      splits a word. @param {string} text @param {number} at */
  function wordEdge(text, at) {
    if (at < 1 || at >= text.length) return at;
    var a = at, z = at;
    while (a > 0 && /\S/.test(text[a - 1])) a--;
    while (z < text.length && /\S/.test(text[z])) z++;
    return at - a < z - at ? a : z;
  }
  // When a finger last moved anything (`setScreenHeight`), and one more reading once it has let go.
  var from = { x: 0, y: 0 };
  document.addEventListener('touchmove', function (e) {
    var t = e.touches[0];
    if (Math.abs(t.clientX - from.x) + Math.abs(t.clientY - from.y) > 8) KB.dragAt = Date.now();
  }, { passive: true, capture: true });
  ['touchend', 'touchcancel'].forEach(function (kind) {
    document.addEventListener(kind, function () {
      if (Date.now() - KB.dragAt > 500) return;
      KB.dragAt = Date.now();
      setTimeout(setScreenHeight, 560);
    }, { passive: true, capture: true });
  });
  /** @type {{x: number, y: number, at: number} | null} */
  var tap = null;
  document.addEventListener('touchstart', function (e) {
    from = { x: e.touches[0].clientX, y: e.touches[0].clientY };
    tap = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY, at: Date.now() } : null;
  }, { passive: true, capture: true });
  document.addEventListener('touchend', function (e) {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('input')), was = tap, up = e.changedTouches[0];
    var t = e.target instanceof Element ? e.target : null;
    tap = null;
    if (!box || !was || !up || !t || !t.closest('#composerBox') || t.closest('button, a, select, input, .reading-pop, .tool-pop, .cc-edge')) return;
    if (document.activeElement === box || box.disabled || box.readOnly || !e.cancelable || e.defaultPrevented) return;
    if (Date.now() - was.at > 450 || Math.abs(up.clientX - was.x) > 10 || Math.abs(up.clientY - was.y) > 10) return;
    if (!window.matchMedia('(max-width: 899px)').matches || !touch || !touch.matches || root.classList.contains('zoomed')) return;
    e.preventDefault();
    var word = t === box ? wordEdge(box.value, wordAt(box, up.clientX, up.clientY)) : -1;
    makeRoom();
    TYPED.here = true;
    box.focus({ preventScroll: true });
    if (word >= 0) box.setSelectionRange(word, word);
  }, { passive: false, capture: true });
  /* A field taking focus is the moment the browser does the shoving, and it
     does it after the focus event rather than during it - sometimes twice,
     once for the scroll into view and once when the keyboard has finished
     coming up. So the page is put back on the way out of this turn, on the
     next frame, and once more when the keyboard is up. */
  function fieldTaken() {
    setScreenHeight();
    requestAnimationFrame(setScreenHeight);
    setTimeout(setScreenHeight, 180);
    setTimeout(setScreenHeight, 420);
    setTimeout(setScreenHeight, 1200);
  }
  document.addEventListener('focusin', function (e) {
    var tag = e.target && /** @type {HTMLElement} */ (e.target).tagName;
    if (tag !== 'INPUT' && tag !== 'TEXTAREA' && tag !== 'SELECT') return;
    fieldTaken();
  });
  // And a field inside a page in a frame, which says so itself.
  window.addEventListener('message', function (e) {
    if (!e.data || e.data.type !== 'rouh-page-typing' || !e.source) return;
    if (e.data.on) frameTyping = e.source;
    else if (frameTyping === e.source) frameTyping = null;
    else return;
    fieldTaken();
  });
  window.addEventListener('scroll', setScreenHeight, { passive: true });
  pinTheViewport();
  setScreenHeight();
}());

/* A button tapped while a field is typed in is pressed on that one tap:
   `press.js`, which this page loads beside the module and Rouh puts into every
   page it frames (fr_43689e0df2c9, fr_f180995a3a50). */

/*
 * The microphone off and on, and the only two callers of the two functions
 * that own it.
 *
 * Off is not mute. There is no such thing here as a microphone that is open
 * but not listening: off ends the track, so the dot in the phone's status
 * bar goes out, and on asks the browser for a new one.
 *
 * It returns a promise so that a control which needs the microphone before
 * it can do its job - hold to talk, dictation - can wait for it.
 */
function setMic(muted) {
  muted = !!muted;
  // No ElevenLabs key: nothing would hear it, so no microphone is opened, and the voice panel
  // says what voice needs instead (`voiceKeyed`).
  if (!muted && !S.voiceKey) {
    voiceNeedsKey();
    return Promise.resolve();
  }
  // Turning the microphone off mid-dictation is being done with it.
  if (muted && S.dictating) setDictation(false);
  // The voice conversation opened while dictating takes the microphone over,
  // so Finish leaves it open.
  if (!muted) dictMic = false;
  S.muted = muted;
  if (muted) {
    releaseMic();
    micSays();
    return Promise.resolve();
  }
  // Started first, so the button can say it is asking rather than looking
  // pressed and doing nothing while an iPhone shows its permission prompt.
  var asking = acquireMic();
  micSays();
  return asking.then(function () {
    micSays();
  }, function (err) {
    S.muted = true;
    releaseMic();
    micSays();
    micRefused(err);
  });
}

//: What went wrong the last time the microphone was asked for, if anything.
//: Cleared by the next attempt, so the button never goes on complaining
//: about something that has since worked.
var micTrouble = '';

// What the microphone button says. Three things decide it: whether the
// speaker is waiting for a press, what the microphone is doing, and whether
// the last attempt at one failed. The press wins, because a reply nobody can
// hear is the larger silence of the two and it is the one the button can do
// something about. A button that has already said there is no microphone at
// all is left alone.
function micSays() {
  var mb = $('micBtn');
  if (!mb || mb.disabled) return;
  var opening = !!MIC.opening && !S.micReady && !dictMic;
  var on = S.micReady && !S.muted;
  mb.classList.toggle('off', !on);
  mb.classList.toggle('opening', opening);
  mb.setAttribute('aria-pressed', on ? 'false' : 'true');
  var text = mb.classList.contains('needs-press')
    ? 'Press to turn on the voice - this browser will not play sound yet'
    : opening ? 'Asking for the microphone'
    : on ? 'Voice conversation on'
    : micTrouble || (S.voiceKey ? 'Voice conversation' : 'Voice conversation: not set up yet');
  $('micLabel').textContent = text;
  mb.title = on ? 'End the voice conversation - the microphone closes, not muted' : text;
}

// Said on the screen, not to the console. A microphone that will not open is
// the one failure a person cannot see for themselves: nothing happens, and
// without this they would be left talking to a page that is not listening.
function micRefused(err) {
  var mac = micWhy(err) === 'denied' ? macMicWords('The voice conversation', 'the microphone button') : null;
  if (mac) {
    notify(mac.title, { tone: 'error', body: mac.body, action: mac.action });
    micTrouble = 'The microphone did not open. Press to try again.';
    micSays();
    return;
  }
  var words = micWords(err, 'The voice conversation', 'the microphone button');
  notify(words.title, { tone: 'error', body: words.body, tech: micSaid(err) });
  micTrouble = 'The microphone did not open. Press to try again.';
  micSays();
}

/** Whether Rouh can hear and speak here, from the handshake (`ears` on `ready`): with no ElevenLabs
    key the microphone, voice replies and dictation are not in the voice panel, which says what voice
    needs, what it costs and has the one button that sets it up, and the empty chat says to type
    (task 98, gap G13: "if we don't have key, the voice section buttons are disabled/missing").
    @param {boolean} on */
function voiceKeyed(on) {
  on = !!on;
  S.voiceKey = on;
  if (!on && S.micReady && !S.muted) setMic(true);
  // Dictate and the voice conversation stay on the line either way (Petar, 7 December 2026: "Should always
  // be visible"); without a key a press opens what voice needs (`setMic`, `voiceNeedsKey`).
  ['micBtn', 'dictateBtn'].forEach(function (id) {
    var b = $(id);
    if (b) b.classList.toggle('no-key', !on);
  });
  var note = $('voiceSetup');
  if (note) note.hidden = on;
  var pop = $('voicePop');
  if (on && pop) pop.hidden = true;
  if (on) micSays();
  var empty = $('transcriptEmpty');
  if (empty) empty.textContent = (empty.textContent || '')
    .replace(/(Say something, or type below\.|Type a message below\.)$/, emptyWords());
}

/** Something asked for the microphone with no key to hear with: the small panel over the voice buttons
    opens, where it says what voice needs; a second press closes it. Dictation's keys, from anywhere on the
    page, land here too. Escape and a press anywhere else close it (app/composer_extras.js). */
function voiceNeedsKey() {
  var pop = $('voicePop');
  if (!pop) return;
  pop.hidden = !pop.hidden;
  if (!pop.hidden) {
    var go = $('voiceSetupGo');
    if (go && document.activeElement && document.activeElement.closest && !document.activeElement.closest('#voiceWrap')) go.focus();
  }
}

$('micBtn').addEventListener('click', function () {
  // `setMic` is given the state to go to, and its argument is "off". Open
  // now means turn it off; anything else means open one, and a press is
  // also all a browser ever wanted before it would start the speaker.
  micTrouble = '';
  setMic(S.micReady && !S.muted);
});

// A voice control pressed while the microphone is closed opens it first, and
// then does what it was pressed for. This is the only reason any of them is
// allowed to reach `acquireMic`.
function withMic(then) {
  if (S.micReady && !S.muted) { then(); return; }
  setMic(false).then(function () {
    if (S.micReady && !S.muted) then();
  });
}

//: `chosen` is true only when a person pressed the button. Everything else
//: - the value restored at load, and the machine's setting arriving with
//: `ready` - is a default, and a default must never look like a decision.
function setVoice(on, chosen) {
  cfg.voiceReply = !!on;
  if (chosen) cfg.voiceChosen = true;
  saveCfg();
  $('voiceBtn').setAttribute('aria-pressed', on ? 'true' : 'false');
  $('voiceBtn').classList.toggle('off', !on);
  $('voiceLabel').textContent = on ? 'Voice replies on' : 'Voice replies off';
  $('voiceBtn').title = $('voiceLabel').textContent;
  // The switch under each answer and the row in Chat Settings say the same (`speakAllPaint`, app/reading.js).
  window.dispatchEvent(new CustomEvent('rouh:voice-replies', { detail: !!on }));
  if (on) S.toldAboutVoice = false;
  send({ type: 'set_mode', voice_reply: !!on });
  if (!on) {
    stopPlayback();
    // Nothing is owed any more, so the complaint about a silent speaker goes
    // with it. Switching the voice back on starts the question again.
    speakerReady();
  } else {
    // Switching the voice off stops playback, which arms the tail-drop. It
    // must not outlive the switch: a reply already in flight when the button
    // goes back on is one the person has just asked to hear.
    PB.dropTailUntil = 0;
  }
}

$('voiceBtn').addEventListener('click', function () {
  setVoice(!cfg.voiceReply, true);
  // Switching the voice on is itself the press a browser is waiting for, and
  // without this line it is the one press that gets wasted: `unlockAudio`
  // runs from a listener on the document, which sees the click before this
  // handler does, and at that moment voice replies are still off, so it
  // declines to build a speaker. Then the next reply arrives with no press
  // in hand. Asking again here spends the same press, now that the answer
  // has changed.
  if (cfg.voiceReply) unlockAudio();
});
setVoice(cfg.voiceReply);
voiceKeyed(S.voiceKey);

// The Stop button. Escape does the same thing from the keyboard.
// It comes up in Send's own spot (`showStop`), so a press in its first half second is the second half of a
// double press on Send, and is let go. Escape is never held back.
$('stopBtn').addEventListener('click', function () {
  if (Date.now() - Number($('stopBtn').dataset.since || 0) < 500) return;
  stopTheTurn();
});
showStop();
// And the beat that takes it away again when the turn it belongs to ended
// without saying so. See `watchTheTurn`.
setInterval(watchTheTurn, 1000);

/* ------------------------------------------------------- the composer */

var input = $('input');
var composerBox = $('composerBox');
var composerControls = $('composerControls');

if (input) {
  // A press that is no scroll, or a letter: with a keyboard attached nothing else says it is written in.
  ['click', 'keydown'].forEach(function (kind) {
    input.addEventListener(kind, function (e) { if (e.isTrusted && !TYPED.here) { TYPED.here = true; growInput(); } });
  });
  input.addEventListener('input', growInput);
  input.addEventListener('scroll', boxMore, { passive: true });
  input.addEventListener('focus', growInput);
  input.addEventListener('blur', function () {
    TYPED.up = TYPED.here = false;
    TYPED.left = Date.now();
    setTimeout(growInput, 170);
  });
  input.addEventListener('input', forkBtnPaint);
  input.addEventListener('keydown', function (e) {
    // Enter sends, Shift+Enter is the new line the box makes of it, and
    // Cmd+Enter (Ctrl+Enter off a Mac) sends as a fork, as Cmd/Ctrl+Shift+
    // Enter still does: the same as Fork beside Send (`composerKey`,
    // `rouh/forks.py`). Ctrl+Enter no longer sends. A phone or an iPad
    // keeps Return as a new line and the arrow sends, keyboard attached or
    // not (`touchTyping`).
    var does = composerKey(e, FORKS.only ? 'only' : undefined);
    if (!does) return;
    e.preventDefault();
    if (does === 'fork') { forkSubmit(); return; }
    $('composer').requestSubmit ? $('composer').requestSubmit() : sendTyped();
  });
  keysPlaceholder(/** @type {HTMLTextAreaElement} */ (input));
  sendTip('Send');
}

// Anywhere on the block, including the empty space on the control line,
// means "put the cursor back in the text".
if (composerBox) {
  composerBox.addEventListener('mousedown', function (e) {
    var t = e.target;
    if (t && t.closest && t.closest('button, select, a, textarea, input, label, .cc-pop')) return;
    e.preventDefault();
    TYPED.here = true;
    if (input) { input.focus(); growInput(); }
  });
}

window.addEventListener('resize', growInput);
if (window.ResizeObserver && composerControls) {
  new ResizeObserver(growInput).observe(composerControls);
}
growInput();

var foldQueued = false;
function queueFold() {
  if (foldQueued) return;
  foldQueued = true;
  requestAnimationFrame(function () { foldQueued = false; placeFold(); });
}
window.addEventListener('resize', queueFold);
if (window.visualViewport) {
  window.visualViewport.addEventListener('resize', queueFold);
  window.visualViewport.addEventListener('scroll', queueFold);
}
if (window.ResizeObserver) {
  var foldWatch = new ResizeObserver(queueFold);
  document.querySelectorAll('.col-chat .composer').forEach(function (c) { foldWatch.observe(c); });
  ['sbFoot', 'sbUnder'].forEach(function (id) { if ($(id)) foldWatch.observe($(id)); });
  // The height the menu's links have, less whatever else stands in the column with them (a tip above
  // them), for a list that scrolls by itself among them (Active's): `--menu-room`.
  var menuBody = /** @type {HTMLElement | null} */ (document.querySelector('.sb-body')), menuNav = $('sbNav');
  var menuGrid = menuNav && /** @type {HTMLElement | null} */ (menuNav.querySelector('.sb-navgrid'));
  if (menuBody && menuNav && menuGrid) {
    var menuRoom = function () {
      var app = /** @type {HTMLElement} */ (document.querySelector('.app'));
      // Only the open menu ends its links above the row; shut, there is nothing to fit.
      if (!menuBody.clientHeight || app.getAttribute('data-sb') === 'shut') return;
      app.style.setProperty('--menu-room', menuBody.clientHeight - (menuNav.offsetHeight - menuGrid.offsetHeight) + 'px');
    };
    var menuWatch = new ResizeObserver(menuRoom);
    menuWatch.observe(menuBody);
    menuWatch.observe(menuNav);
  }
}
// Which pane is showing, the drawer opening,
// the Gene therapy sheet and board closing and giving the button back: each
// moves the box, or the button, without changing the box's size.
if (window.MutationObserver) {
  var foldMarks = new MutationObserver(queueFold);
  var foldApp = document.querySelector('.app');
  if (foldApp) foldMarks.observe(foldApp, { attributes: true, attributeFilter: ['data-pane', 'data-sb', 'data-gt', 'data-board'] });
  document.querySelectorAll('.col-chat').forEach(function (c) {
    foldMarks.observe(c, { attributes: true, attributeFilter: ['class', 'data-chat'] });
  });
}
queueFold();

document.addEventListener('rouh:chats-list', function () { boxFit(); showStop(); });
if (input) input.addEventListener('input', function () { if (!BOX_AT.id) boxFit(); });

$('composer').addEventListener('submit', function (e) {
  e.preventDefault();
  // With only Fork on the box (`forkOnlyPaint`) whatever submits it asks in a fork.
  var asFork = FORKS.only || SUBMIT_FORK.on;
  SUBMIT_FORK.on = false;
  sendTyped(asFork);
});

/* Fork, pressed or keyed, goes through the form's submit like Send does, so
   what the page adds to a message as it is sent (the answer it replies to,
   app/new_here.js) goes into a fork too, and is taken off the box after. */
var SUBMIT_FORK = { on: false };
function forkSubmit() {
  var form = /** @type {HTMLFormElement} */ ($('composer'));
  if (!form.requestSubmit) { sendTyped(true); return; }
  SUBMIT_FORK.on = true;
  try { form.requestSubmit(); } finally { SUBMIT_FORK.on = false; }
}
window.rouhForkSubmit = forkSubmit;
// Send pressed before this code had loaded (index.html), carried out once every module
// after this one has run too: the modules run one after another in one go, and sending
// now would reach for the picture controls and the attachments before they exist.
window.rouhComposer = true;
if (window.rouhSendPressed) {
  window.rouhSendPressed = false;
  setTimeout(function () { sendTyped(); }, 0);
}

/* The pill takes the reader to the very end of the conversation, and does
   nothing else.

   It used to put the cursor in the text box as well, and on a phone that is
   the keyboard coming up: the window shrinks by the keyboard's height from
   the bottom, the conversation is cut short by exactly that much, and the
   last thing said is under the text box again. Petar, 23 September 2026:
   "should bring me down all the way, but not activate the keyboard and
   input". So focus is left wherever it was - a press that is refused on
   mousedown is one that does not move it, which is what keeps a keyboard
   that was already up from going down again as well.

   And the end is held for a moment after the press, in case the
   conversation is still growing when it lands: a picture coming in, the
   last of a card being drawn. The reader scrolling away ends that at once,
   and a reply still being written is followed by scrollDown() as ever. */
/* A finger moving on the box moves nothing but the box (Petar, 22 December 2026: "my finger sliding in the input
   should have 0 influence on the content underneath"). On an iPhone a drag that nothing under it can take
   slides the whole window over the page, and the page being put back under it (`setScreenHeight`) is what
   fought the finger. So a drag is the browser's only where something in the box can scroll that way - a long
   text, a panel, the picture's settings - and is dropped anywhere else. The same holds for the whole page while
   the keyboard is up, the title row included. A finger that rested first is placing the cursor or selecting,
   and is left alone. So is an Apple Pencil in a field: a stroke there is iPadOS's own handwriting. Its tremble
   while it taps never gets here (press.js). */
(function () {
  /** @type {{x: number, y: number, at: number, take: '' | 'browser' | 'drop'}} */
  var F = { x: 0, y: 0, at: 0, take: '' };
  /** Whether anything from `t` up can scroll the way the finger goes. @param {EventTarget | null} t @param {number} dx @param {number} dy @param {boolean} box */
  function scrolls(t, dx, dy, box) {
    var across = Math.abs(dx) > Math.abs(dy);
    for (var n = t instanceof Element ? t : null; n && n !== document.body; n = n.parentElement) {
      var room = across ? n.scrollWidth - n.clientWidth : n.scrollHeight - n.clientHeight;
      if (room < 2) continue;
      var how = getComputedStyle(n)[across ? 'overflowX' : 'overflowY'];
      if (how !== 'auto' && how !== 'scroll') continue;
      // Under the box a scroller at its end hands nothing on; in the conversation its own bounce is right.
      if (!box) return true;
      var at = across ? n.scrollLeft : n.scrollTop, d = across ? dx : dy;
      if (d > 0 ? at > 0 : at < room - 1) return true;
    }
    return false;
  }
  document.addEventListener('touchstart', function (e) {
    F.x = e.touches[0].clientX; F.y = e.touches[0].clientY; F.at = Date.now();
    F.take = e.touches.length > 1 ? 'browser' : '';
    // A pencil's first moves are kept from this page (press.js), and once one has gone by uncancelled iOS slides
    // the window whatever is cancelled after it. So where nothing under a pencil can scroll, the window is held
    // still from the start, until the pencil is lifted.
    var t = /** @type {Element | null} */ (e.target instanceof Element ? e.target : null), root = document.documentElement;
    if (F.take || !t || /** @type {any} */ (e.touches[0]).touchType !== 'stylus' || root.classList.contains('zoomed')) return;
    if (!t.closest('#composer') && !root.classList.contains('kb-up')) return;
    if (t.closest('input, textarea') || scrolls(t, 0, 1, false) || scrolls(t, 1, 0, false)) return;
    root.style.overflow = 'hidden';
    root.style.overscrollBehavior = 'none';
  }, { passive: true, capture: true });
  ['touchend', 'touchcancel'].forEach(function (kind) {
    document.addEventListener(kind, function (e) {
      if (/** @type {TouchEvent} */ (e).touches.length) return;
      document.documentElement.style.overflow = '';
      document.documentElement.style.overscrollBehavior = '';
    }, { passive: true, capture: true });
  });
  document.addEventListener('touchmove', function (e) {
    if (e.touches.length > 1 || document.documentElement.classList.contains('zoomed')) return;
    if (!F.take) {
      var t = /** @type {Element | null} */ (e.target instanceof Element ? e.target : null);
      var box = !!(t && t.closest('#composer'));
      if (!box && !document.documentElement.classList.contains('kb-up')) { F.take = 'browser'; return; }
      var dx = e.touches[0].clientX - F.x, dy = e.touches[0].clientY - F.y;
      if (!dx && !dy) return;
      var pen = /** @type {any} */ (e.touches[0]).touchType === 'stylus';
      F.take = (t && t.closest('input, textarea') && (pen || Date.now() - F.at > 350)) || scrolls(t, dx, dy, box) ? 'browser' : 'drop';
    }
    if (F.take === 'drop' && e.cancelable) e.preventDefault();
  }, { passive: false, capture: true });
}());
/* A press on the box's own buttons leaves the words' focus where it is while the keyboard is up, so Settings
   or + never puts the keyboard away under the finger. */
composerControls.addEventListener('mousedown', function (e) {
  if (document.documentElement.classList.contains('kb-up')) e.preventDefault();
});
var jumpBtn = $('jumpLatest');
var jumpHold = 0;
function toLatest() {
  var t = transcriptEl();
  if (!t) return;
  scrollDown(true);
  var mine = ++jumpHold, at = t.scrollTop, until = Date.now() + 1500;
  (function hold() {
    if (mine !== jumpHold || !shared.stick) return;
    // Growing leaves scrollTop where it was; only the reader moves it up.
    if (t.scrollTop < at - 1 && !atBottom(1)) return;
    t.scrollTop = t.scrollHeight;
    at = t.scrollTop;
    if (Date.now() < until) requestAnimationFrame(hold);
  }());
}
if (jumpBtn) {
  jumpBtn.addEventListener('mousedown', function (e) { e.preventDefault(); });
  jumpBtn.addEventListener('click', function () {
    // Pressed from the keyboard, the focus is on the pill, which is about to
    // go. It goes to the conversation it was in rather than to nowhere. Asked
    // first, because the browser drops it the moment the pill is laid out
    // as hidden, which the scroll below does.
    var had = document.activeElement === jumpBtn;
    toLatest();
    if (had) transcriptEl().focus({ preventScroll: true });
  });
}
// To the person's own message before and after (app/transcript.js `mineGo`). The press takes no focus.
[$('mineUp'), $('mineDown')].forEach(function (b) {
  if (!b) return;
  b.addEventListener('mousedown', function (e) { e.preventDefault(); });
  b.addEventListener('click', function () { mineGo(b.id === 'mineUp'); });
});
window.addEventListener('resize', minePaint);
transcriptEl().addEventListener('scroll', onTranscriptScroll, { passive: true });
['wheel', 'touchstart', 'touchmove', 'keydown', 'pointerdown'].forEach(function (kind) {
  transcriptEl().addEventListener(kind, readerHand, { passive: true });
['touchstart', 'touchmove'].forEach(function (kind) {
  transcriptEl().addEventListener(kind, fingerOn, { passive: true });
});
['touchstart', 'touchend', 'touchcancel'].forEach(function (kind) {
  window.addEventListener(kind, fingerSeen, { passive: true, capture: true });
});
});
['pointerup', 'pointercancel'].forEach(function (kind) {
  window.addEventListener(kind, readerHand, { passive: true });
});
// A conversation at its end stays at its end when its box changes size: the
// keyboard coming up under a phone's text box, the text box growing a line,
// the window being made smaller. The box shrinks from the bottom, and
// without this it took the latest message with it.
//
// And when anything in it does, by itself, with nothing calling
// scrollDown(): a tool's line opening onto what it found, a picture in a
// card arriving, the words wrapping again in a column that changed width.
// Every message, card and line of the conversation is watched, as it
// arrives and for as long as it is there.
if (window.ResizeObserver) {
  var pinEnd = new ResizeObserver(keepEnd);
  pinEnd.observe(transcriptEl());
  [].forEach.call(transcriptEl().children, function (c) { pinEnd.observe(c); });
  new MutationObserver(function (changes) {
    changes.forEach(function (c) {
      [].forEach.call(c.addedNodes, function (n) { if (n.nodeType === 1) pinEnd.observe(n); });
      [].forEach.call(c.removedNodes, function (n) { if (n.nodeType === 1) pinEnd.unobserve(n); });
    });
  }).observe(transcriptEl(), { childList: true });
}
// What scrolls on the canvas fades under an iPad's or an iPhone's status bar.
edgeWatch($('canvasPanel'));
// And the moment anything in it is drawn, changed or loaded, before the browser has laid it out:
// a scroll that comes of it is the conversation moving by itself, and the end is put back rather
// than the following stopped (app/transcript.js `judgeLater`, Petar, 10 December 2026).
new MutationObserver(movedBySelf).observe(transcriptEl(),
  { childList: true, subtree: true, characterData: true, attributes: true });
['load', 'error', 'toggle'].forEach(function (kind) {
  transcriptEl().addEventListener(kind, movedBySelf, true);
});

export { footRoom, dictated, dictationReconnected, voiceKeyed, accountMenu, ownName, chatIsWanted, chatOnScreen,
  chatPutAway, cols, input, micSays, queueFold, SB, setMic, setVoice, showDictation, TASKS_FULL, tasksHold,
  tasksTakeChat, KEY_COLS, frameTyping, TYPED, composerBox };
export { macApp } from 'app/controls_mic_words.js';
export { drawerEntryTaken, drawerPopped, drawerUnwinding, sbSet, sidebarDone } from 'app/controls_sidebar.js';
export { CANVAS_MIN, CHAT_W, chatRoom } from 'app/controls_edges.js';
export { canvasAwayIfBare, canvasIsWanted, canvasShown, panelsChoseCanvas, panelsForChat, panelsHold,
  panelsShown } from 'app/controls_panels.js';
export { narrow, paintPaneButton, pane, setPane } from 'app/controls_panes.js';
export { typingHere, screenHeight } from 'app/controls_screen.js';
export { foldBox, FOLD_GAP, menuRowTop } from 'app/controls_fold.js';
export { boxAt, boxBack, boxComing, boxFit, boxGive, boxGo, boxHold, boxWhose, boxWords, BOX_NEW, boxSent,
  growInput } from 'app/controls_box.js';
export { replyPickSend, sendUploaded, drawTyped, earlyFlush, earlyLift, sendTyped } from 'app/controls_send.js';
