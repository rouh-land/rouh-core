/* Rouh's page, controls, composer, the speakers (section 11 of what was one app.js).
 *
 * Imports app/welcome.js first so that it runs after it, exactly where its
 * code ran in the one file: app.js says why that matters.
 */
import 'app/welcome.js';
import { shared } from 'app/shared.js';
import { $, chatsListOn, drawerLayout, edgeWatch, el, safeParse } from 'app/helpers.js';
import { cfg, DEFAULTS, load, saveCfg, store } from 'app/settings.js';
import { notify } from 'app/notices.js';
import { movingTo, S, send, tabChatWanted } from 'app/socket.js';
import { A, acquireMic, beginUtterance, endUtterance, MIC, micWhy, releaseMic } from 'app/voice.js';
import { PB, speakerReady, stopPlayback } from 'app/playback.js';
import { orbExpand, orbMenu, orbRowHeight, ORBX, setState } from 'app/orb.js';
import { atBottom, closeAssistant, movedBySelf, drawWaiting, drawWords, dropPartial, fitActs, keepEnd, newTurn, onTranscriptScroll, fingerOn, fingerSeen, readerHand,
  emptyWords, markChosenReply, mineGo, minePaint, scrollDown, setBusy, showStop, stopTheTurn, T, transcriptEl, watchTheTurn } from 'app/transcript.js';
import { CARDS_UP, cardsSettle, cardsUncover, layerOpen, LAYERS, paintCovered } from 'app/cards.js';
import { askPageNow, canvasTask, chatHome, growToLines, projectsClose, rowsFollowSidebar } from 'app/runs.js';
import { chatById, CHATS, composerKey, forkBtnPaint, forkComeNow, FORKS, keysPlaceholder, sendTip, touchTyping } from 'app/chats.js';
import { ADDR, addrChatIsShowing, addrTouch, FRESH, freshAsk, freshChatFirst } from 'app/address.js';
import { attReady, attUploading, clearAttachments, drawAttachments, drawTurnFiles, filesForget, PICS, sendPicture, unlockAudio } from 'app/attachments.js';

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

//: Dictate's last card about the microphone, taken away by the next press.
var MICNOTE = { card: /** @type {{ remove: () => void } | null} */ (null), why: '', at: 0 };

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

/** The kind of phone, whose settings are the ones to name: 'ios' (an iPad says it is a Mac, with a
    touch screen), 'android', or '' for anything else. @returns {'ios' | 'android' | ''} */
function phoneKind() {
  var ua = navigator.userAgent || '';
  if (/iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return 'ios';
  if (/Android/.test(ua)) return 'android';
  return '';
}
function onIPhone() { return phoneKind() === 'ios'; }

/** Why the microphone could not be had, in plain words, for Dictate or the voice conversation.
    @param {any} err @param {string} what 'Dictate' or 'The voice conversation'
    @param {string} again what to press after @param {boolean} [waited] Dictate already waited for it
    @returns {{ title: string, body: string }} */
function micWords(err, what, again, waited) {
  var why = micWhy(err);
  var phone = onIPhone();
  var kind = phoneKind();
  // Dictate's card has Type instead to press, which says it already; the voice conversation's has not.
  var tail = what === 'Dictate' ? '' : ' Typing still works.';
  // Where to allow it. On a phone, a microphone that is not found may be missing, in another app's
  // hands or not allowed, so both checks are named: one tester read it as surely permission (trial
  // 2078: "plugging in a headset won't help"), the next as surely no device (trial 2079: "the headline
  // blames permission").
  var allow = kind === 'ios'
    ? 'Allow it in Safari under aA, Website Settings, Microphone, or in Settings, Apps, Safari, Microphone.'
    : kind === 'android'
      ? 'Allow it in the browser: press the icon left of the address, then Permissions, and turn on Microphone.'
      : 'Allow the microphone for this site in the browser\'s settings.';
  if (why === 'none' && kind) return {
    title: what + ' found no microphone it can use.',
    body: (kind === 'ios' ? 'Close any app using it, and allow it in Safari under aA, Website Settings, Microphone.'
      : 'Close any app using it, and allow it under the icon left of the address, Permissions.')
      + ' Then press ' + again + ' again.' + tail
  };
  if (why === 'denied') return {
    title: what + ' cannot use the microphone: it is not allowed for Rouh.',
    body: allow + ' Then press ' + again + ' again.' + tail
  };
  if (why === 'none') return {
    title: what + ' found no microphone on this device.',
    body: 'Connect a microphone or headset, then press ' + again + ' again.' + tail
  };
  if (why === 'busy') return {
    title: waited ? what + ' still cannot get the microphone: another app is using it.'
      : what + ' cannot use the microphone: another app is using it.',
    body: (phone
      ? 'Stop it first, such as a dictation keyboard, a call or a recording, then press ' + again + ' again.'
      : 'Close the other app or tab using it, then press ' + again + ' again.') + tail
  };
  if (why === 'unanswered') return {
    title: what + ' got no answer from the microphone.',
    body: (phone ? 'If your iPhone asked whether Rouh may use the microphone, answer it.' : 'If the browser asked whether Rouh may use the microphone, answer it.')
      + ' Another app holding the microphone can also cause this. Then press ' + again + ' again.' + tail
  };
  if (why === 'unsupported') return {
    title: what + ' cannot reach a microphone in this browser.',
    body: (phone ? 'Open Rouh in Safari or as a Home Screen app.' : 'Open Rouh in a current browser such as Safari, Chrome or Firefox.') + tail
  };
  return {
    title: what + ' could not open the microphone.',
    body: 'Press ' + again + ' to try again.' + tail
  };
}

/** What the browser said, for Details and Copy for help. @param {any} err */
function micSaid(err) {
  if (!err) return '';
  var name = err.name && err.name !== 'Error' ? String(err.name) : '';
  var said = err.message ? String(err.message) : '';
  var both = [name, said].filter(Boolean).join(': ');
  var session = err.rouhSession ? 'Audio session: ' + String(err.rouhSession) : '';
  return [both ? 'What the browser said: ' + both : '', session].filter(Boolean).join('\n');
}

/** Whether the page is inside Rouh for Mac, where a refused microphone is the Mac's to allow, not a browser's
    (Petar, 20 December 2026, of the error below in the Mac app: there is no browser setting to find there).
    `bridge` is the app's own (`window.rouhForMac`, 0.5.17 on); an older app shows only as a Mac web view
    with no browser's name in its user agent, and cannot be given the microphone until it is updated.
    @returns {{ bridge: Window['rouhForMac'] | null } | null} */
function macApp() {
  if (window.rouhForMac) return { bridge: window.rouhForMac };
  var ua = navigator.userAgent || '';
  if (/Macintosh/.test(ua) && /AppleWebKit\//.test(ua) && !/(Safari|Chrome|Firefox|Edg|OPR)\//.test(ua)) return { bridge: null };
  return null;
}

/** A microphone refused in Rouh for Mac, said in the Mac's words, with the Mac's settings to press.
    @param {string} what 'Dictate' or 'The voice conversation' @param {string} again what to press after
    @returns {{ title: string, body: string, action: { label: string, run: () => void } | null } | null} */
function macMicWords(what, again) {
  var mac = macApp();
  if (!mac) return null;
  if (!mac.bridge) return {
    title: what + ' cannot use the microphone in this version of Rouh for Mac.',
    body: 'Choose Check for Updates in Rouh\'s menu in the menu bar, then open this window again and press ' + again + '. Typing still works.',
    action: null
  };
  var bridge = mac.bridge;
  if (bridge.mic === 'restricted') return {
    title: what + ' cannot use the microphone: this Mac\'s administrator does not allow it.',
    body: 'Ask whoever manages this Mac to allow the microphone for Rouh for Mac. Typing still works.',
    action: null
  };
  return {
    title: what + ' cannot use the microphone: macOS has not allowed Rouh for Mac to use it.',
    body: 'In System Settings, open Privacy & Security, then Microphone, and turn on Rouh for Mac. Then press ' + again + ' again. Typing still works.',
    action: { label: 'Open Microphone settings', run: function () { bridge.openMicrophoneSettings(); } }
  };
}

/** Dictate could not open a microphone: said in plain words, on the screen, with the box to type in
    as the one thing to press. It says nothing on the voice conversation's button, which was never
    pressed: a retry offered there would look like starting the conversation the person did not want.
    @param {any} err @param {boolean} [waited] it already waited for another app to let go */
function dictationRefused(err, waited) {
  var words = micWords(err, 'Dictate', 'Dictate', waited);
  var title = words.title, body = words.body;
  // The same answer to another press says so, or the card looks as if the press did nothing
  // (trials 2078 and 2079: "I couldn't tell if the retry happened").
  var why = micWhy(err);
  if (MICNOTE.why === why && Date.now() - MICNOTE.at < 120000 && title.indexOf(' still ') < 0) {
    title = title.replace(/^Dictate /, 'Dictate still ');
  }
  MICNOTE.why = why;
  MICNOTE.at = Date.now();
  var typeInstead = { label: 'Type instead', run: function () { var box = $('input'); if (box) box.focus(); } };
  var mac = micWhy(err) === 'denied' ? macMicWords('Dictate', 'Dictate') : null;
  if (mac) {
    MICNOTE.card = notify(mac.title, { tone: 'error', body: mac.body, tech: micSaid(err),
      action: mac.action || typeInstead, also: mac.action ? typeInstead : null });
    return;
  }
  MICNOTE.card = notify(title, { tone: 'error', body: body, tech: micSaid(err), action: typeInstead });
}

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

/* ------------------------------------------------ the sidebar, and the fold

   The navigation down the left is one thing in three sizes of window, and
   the width of the window decides which, with one exception for a finger:

     wide    1100 and over. Docked: it is a track of the grid, it pushes the
             page over, and everything beside it resizes with it.
     narrow  641 to 1099, and a touch screen up to 1366, an iPad Pro lying
             down (since 10 October 2026). Folded by itself, because the
             reading gets tight. Opened, it floats on top of the page rather
             than pushing it, and a press anywhere past it closes it again.
     mobile  640 and under. The same drawer, and it takes about four fifths
             of the width rather than all of it: the strip of page left
             beside it is dimmed, and a press on that strip closes it.

   Wherever it is a drawer, the orb's circle is the button that opens it,
   and grows into the row at its foot (`orbMenu` in app/orb.js).

   Folding by itself must never fight a decision somebody made. So a person's
   own press is honoured for as long as the window stays the size it was when
   they made it, and only a move from one of the three to another puts the
   sidebar back to what that size opens with: open when docked, away
   otherwise. The wide one is remembered between reloads, beside the fold of
   the transcript; the other two are not, because arriving on a phone to a
   screen covered by navigation is not what anybody wants.

   `--sb-w` is the width it was dragged to, in this browser, and the CSS
   builds the grid's first track out of it. */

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
// 240 rather than 200 since 20 September 2026. It was the head that needed
// it then, for the name, the four statuses and the switch on one row; since
// 23 September it is the foot, where the statuses sit beside the person's
// name with search and Gene therapy, and below 240 they stop fitting.
var SB_MIN = 240, SB_MAX = 400, SB_DEFAULT = 264;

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

// The navigation is a drawer at every width since 12 October 2026
// (`drawerLayout`), so `wide`, the docked column a desk had until then, is
// never the answer now. Its branches here and in app/orb.js are kept behind
// that one switch rather than torn out.
function sbSize() {
  if (window.innerWidth <= 640) return 'mobile';
  if (drawerLayout()) return 'narrow';
  return 'wide';
}

var SB = { size: sbSize(), open: false };
SB.open = SB.size === 'wide' ? cols.tasks : false;

// What the app element is told, which is the whole of the difference between
// the shapes: the stylesheet reads this attribute and nothing else.
//
// There were three of them and there are two: a phone used to get `full`, a
// sidebar covering the screen edge to edge, and now gets the same `over` a
// narrow window gets - a drawer over most of the width with the page dimmed
// beside it. Petar, 23 September 2026: "when navigation opens, it shouldn't
// take up the entire screen like we currently have it. It should take about
// 70% to 80%. The right side is darkened, and I can tap on it to discard the
// sidebar." How wide the drawer is at that size is the stylesheet's, not
// this function's.
function sbState() {
  if (!SB.open) return 'shut';
  if (SB.size === 'wide') return 'docked';
  return 'over';
}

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

// One fold glyph, fixed in the corner of the window, and its name says what
// pressing it does now. There were two of
// them until 20 September 2026, one in the sidebar and one beside the
// breadcrumb, so the control moved into the conversation's own panel every
// time it was used.
function markFold() {
  var btn = $('sidebarToggle');
  if (!btn) return;
  var shown = SB.open;
  btn.setAttribute('aria-expanded', shown ? 'true' : 'false');
  // A drawer over the page is closed, at whatever width it is a drawer, and
  // the button is drawn as a cross saying so (the stylesheet, on `over`).
  var says = shown ? (sbState() === 'over' ? 'Close the navigation' : 'Hide sidebar')
    : 'Show sidebar';
  btn.setAttribute('aria-label', says);
}

function sbApply(silent) {
  var app = $('app');
  if (!app) return;
  // On the first pass the saved state is where the page starts, so it must
  // not be animated into place.
  if (silent) app.style.transition = 'none';
  app.setAttribute('data-sb', sbState());
  // What `set_panels` and the saved fold have always called this column, and
  // it is the wide screen's answer alone. A phone folds the navigation away
  // by itself and is closed again with the cross, and neither of those is
  // the person saying anything about the desk they will open this on next.
  if (SB.size === 'wide') cols.tasks = SB.open;
  panelsPaint(silent);
  markFold();
  // Wherever the navigation is a drawer the orb's circle is the menu button,
  // and the open menu is that circle grown into the row at the foot of it.
  orbMenu(SB.open && SB.size !== 'wide', silent);
  drawerHistory();
  // The press-past-it that closes a floating sidebar. There is nothing to
  // press past when it is docked, and nothing showing when it is away.
  var scrim = $('sbScrim');
  if (scrim) scrim.hidden = sbState() !== 'over';
  // The sidebar's fold, and nothing else. `chat` is this visit's only.
  store(KEY_COLS, JSON.stringify({ tasks: cols.tasks }));
  // The row menu and the rename field hang over the sidebar's rows rather
  // than inside it, so they go when it does. This is the one place that
  // opens and closes it, from every way of asking.
  rowsFollowSidebar(SB.open);
  // The links are at the foot of the column, where a thumb is. A window too
  // short for all of them opens the column scrolled to its foot, so the
  // links are there first and what is above them is the part scrolled to.
  var body = SB.open && document.querySelector('.sb-body');
  if (body) body.scrollTop = body.scrollHeight;
  if (silent) requestAnimationFrame(function () { app.style.transition = ''; });
}

/* The press that navigated was also the press that is done with the
 * navigation.
 *
 * Everywhere but a wide window the sidebar is a drawer lying over the page,
 * so whatever was just opened is underneath it and the drawer has nothing
 * left to say. Petar, 23 September 2026: "Whenever I choose something from
 * the sidebar that would load a page, the sidebar goes away again, and I
 * have the navigation button up top."
 *
 * What it is **not** is every press inside the drawer. Drilling in stays
 * put: the three dots on a row, the chevron that shows a task's steps, a
 * project that narrows the list under it. Those are the person still
 * reading the navigation, and closing it under them would be taking the
 * menu away at the moment they opened it.
 */
function sidebarDone() {
  if (SB.size !== 'wide') sbSet(false);
}

// A deliberate press, from the glyph, the key or the assistant. It works the
// same whether or not the tasks are loaded, and is remembered either way.
function sbSet(open) {
  open = !!open;
  if (SB.open === open) return;
  SB.open = open;
  sbApply();
  growInput();
}

// The window changed size. Only a move from one of the three to another
// touches the fold: within one of them, what the person asked for stands.
function sbResized() {
  var size = sbSize();
  if (size === SB.size) return;
  SB.size = size;
  SB.open = size === 'wide' ? cols.tasks : false;
  sbApply();
  growInput();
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

/* Back closes the navigation, and so does Escape, wherever it is a drawer
   over the page (a phone's alone until 10 October 2026, and a tablet's too
   since).

   There the open navigation is a screen over the page, and Back is how
   a phone or a tablet leaves a screen. So opening it there adds one entry to the history,
   at the same address and marked as the drawer's, and Back takes that entry
   off by closing the drawer, with nothing else on the page touched. Closed
   any other way - the cross, the page beside it, Escape, a link followed,
   the row opening the orb - it takes its entry back off itself, so the
   history is exactly what it was before the drawer opened, and the next
   Back goes where it would have gone.

   While that is happening the address waits (`drawerUnwinding`, read by
   app/address.js): a link followed from the drawer writes its own address,
   and written before the drawer's entry is off it would be written on top of
   it and then taken off with it. */
var DRAWER = { entry: false, unwinding: false, timer: 0 };

function drawerHistory() {
  var want = SB.open && SB.size !== 'wide';
  if (want && !DRAWER.entry && !DRAWER.unwinding) {
    try {
      history.pushState({ rouhDrawer: 1 }, '', location.href);
      DRAWER.entry = true;
    } catch (err) { /* no history to add to: Back is then the browser's own */ }
  } else if (!want && DRAWER.entry) {
    DRAWER.entry = false;
    DRAWER.unwinding = true;
    // Back always answers, but not always at once, and the address must not
    // wait on it for ever.
    clearTimeout(DRAWER.timer);
    DRAWER.timer = setTimeout(drawerUnwound, 800);
    history.back();
  }
}

function drawerUnwound() {
  if (!DRAWER.unwinding) return;
  DRAWER.unwinding = false;
  clearTimeout(DRAWER.timer);
  addrTouch();
  // Opened again while the last entry was coming off: it gets its own.
  drawerHistory();
}

function drawerUnwinding() { return DRAWER.unwinding; }

/* The address is about to be written while the drawer's entry is the one
   on top - a link in the drawer that leaves it open. The new address takes
   that entry's place rather than going on top of it, and the drawer has no
   entry of its own after that: Back from there is the page's. */
function drawerEntryTaken() {
  if (!DRAWER.entry) return false;
  DRAWER.entry = false;
  return true;
}

/* Back or Forward, asked first by the address (its `popstate` in
   app/address.js), so that the drawer's entry coming off is never taken for
   the person going somewhere. True when it was the drawer's and nothing else
   is to be done: the entry this page took off itself, or Back pressed with
   the drawer open, which closes it and leaves the page under it as it is. */
function drawerPopped() {
  if (DRAWER.unwinding) { drawerUnwound(); return true; }
  if (!DRAWER.entry) return false;
  DRAWER.entry = false;
  sbSet(false);
  return true;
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

/* --------------------------------------------- the edges, dragged

   Two boundaries on this page are dragged: the sidebar's right edge, and the
   line between the conversation and the canvas. The gesture is one gesture,
   so it is written once, in `dragEdge`, and each edge hands it the three
   things that are its own - what a pointer means in pixels, what to do with
   a width, and where to write the width down.

   Every width goes on the root element rather than on the column it belongs
   to, because what actually moves is a track of the grid and not the element
   sitting in it; writing it on the element would have left the track the
   width it always was. The easing on those tracks is off for the length of a
   drag, so the edge follows the pointer exactly rather than trailing it. */

/* `spec.at(e)` turns a pointer into the width being asked for, `spec.set(px)`
   puts a width on the page and answers with the one it settled on, and
   `spec.now()` reads back what is on the page this moment. `spec.key` is
   where it is remembered between visits. */
function dragEdge(handle, spec) {
  if (!handle) return;
  var held = 0, grab = 0;

  function done() {
    handle.classList.remove('dragging');
    $('app').classList.remove('edge-dragging');
    document.body.style.removeProperty('cursor');
    if (handle.releasePointerCapture && held) {
      try { handle.releasePointerCapture(held); } catch (err) { /* already gone */ }
    }
    held = 0;
    store(spec.key, String(spec.now()));
    window.dispatchEvent(new Event('resize'));
  }

  handle.addEventListener('pointerdown', function (e) {
    if (e.button) return;
    // Stops the drag selecting the text either side of the edge, and with it
    // the focus a press would have given the separator - so it is given
    // here, which is what puts the arrow keys on the edge just pressed.
    e.preventDefault();
    if (handle.focus) handle.focus({ preventScroll: true });
    held = e.pointerId;
    // Where on the handle it was taken hold of: the line is in the middle of
    // a gap wider than it, and the edge must not jump to the pointer on the
    // first move.
    grab = spec.at(e) - spec.now();
    handle.classList.add('dragging');
    // Focused by a pointer, which is not a keyboard's focus to be lit for
    // once the pointer has let go and moved off it.
    handle.classList.add('pointed');
    $('app').classList.add('edge-dragging');
    // Whatever the pointer crosses while it is held, it is still resizing.
    document.body.style.cursor = 'col-resize';
    if (handle.setPointerCapture) handle.setPointerCapture(e.pointerId);
  });
  handle.addEventListener('pointermove', function (e) { if (held) spec.set(spec.at(e) - grab); });
  handle.addEventListener('blur', function () { handle.classList.remove('pointed'); });
  handle.addEventListener('pointerup', done);
  handle.addEventListener('pointercancel', done);
  // A separator is walked with the arrows as well as dragged, and a drag is
  // the one gesture a keyboard cannot make at all.
  handle.addEventListener('keydown', function (e) {
    var step = e.key === 'ArrowLeft' ? -16 : e.key === 'ArrowRight' ? 16 : 0;
    if (!step) return;
    handle.classList.remove('pointed');
    e.preventDefault();
    store(spec.key, String(spec.set(spec.now() + step)));
    window.dispatchEvent(new Event('resize'));
  });
}

/* The sidebar's right edge. Between 240 and 400, and `--sb-w` is the grid's
   first track. */
var SB_W = SB_DEFAULT;

function sbWidth(px) {
  var w = Math.max(SB_MIN, Math.min(SB_MAX, Math.round(px)));
  SB_W = w;
  document.documentElement.style.setProperty('--sb-w', w + 'px');
  var handle = $('sbResize');
  if (handle) handle.setAttribute('aria-valuenow', String(w));
  return w;
}

sbWidth(Number(load(KEY_SB_W)) || SB_DEFAULT);

dragEdge($('sbResize'), {
  key: KEY_SB_W,
  at: function (e) { return e.clientX - $('tasksPanel').getBoundingClientRect().left; },
  set: sbWidth,
  now: function () { return SB_W; }
});

/* The edge between the conversation and the canvas.

   It has no width of its own until somebody moves it: the stylesheet gives
   the two columns shares of what is left, and that is what everybody who
   never drags it goes on seeing. The moment it is dragged the conversation
   becomes the width it was dragged to - written as a track whose smallest
   size is nothing, so a window too narrow for that width squeezes the
   conversation rather than pushing the page off the side of itself - and the
   canvas takes the rest with a floor of its own under it. The floor is what
   stops either column being dragged away to nothing, and it is in the grid
   rather than only in the clamp below, so it holds when the window narrows,
   when the sidebar is dragged wider, and when the Gene therapy drawer pushes the
   page in. None of those has to tell this code anything, and the width the
   person chose is given straight back when the room for it returns.

   Remembered in this browser, and one width for the whole page: walking into
   a task and back out again finds the edge where it was left. */
var KEY_CHAT_W = 'rouh.chat.width.v1';
// 300 is the narrowest this column has ever been allowed to be - it is the
// floor the stylesheet uses between 900 and 1180 - and 320 keeps a card on
// the canvas readable. Neither is a width anybody would choose; they are the
// two ends nobody may drag past.
var CHAT_MIN = 300, CANVAS_MIN = 320;
//: The width the conversation was dragged to, or 0 while nobody has.
var CHAT_W = 0;

// What there is to share: the conversation, the gutter between the two, and
// the canvas. Both ends of it stand still while the edge is dragged, so it
// can be measured on every frame without the answer moving under the drag.
// Nothing to measure while the conversation is folded away, and nothing to
// drag either, because the handle is inside the column and goes with it.
function chatRoom() {
  var chat = $('chatCol'), canvas = $('canvasPanel');
  if (!chat || !canvas) return null;
  var a = chat.getBoundingClientRect(), b = canvas.getBoundingClientRect();
  if (!a.width || !b.width) return null;
  return { width: a.width, room: b.right - a.left, gutter: Math.max(0, b.left - a.right) };
}

// The widest the conversation may be, which is whatever leaves the canvas
// its floor. There is no number to write down for it: it moves with the
// window, the sidebar and the Gene therapy drawer.
function chatMost(box) {
  return Math.round(Math.max(CHAT_MIN, box.room - box.gutter - CANVAS_MIN - FORKS.reserve));
}

// What the separator says about itself, which a screen reader reads and
// nobody else sees.
function chatSay(w, most) {
  var handle = $('chatResize');
  if (!handle) return;
  handle.setAttribute('aria-valuenow', String(w));
  handle.setAttribute('aria-valuemax', String(most));
}

/* `px` is the conversation itself, edge to edge, which is what the pointer
   is pointing at and what is worth writing down. A track is wider than the
   column standing in it by the margin that makes the gutter, so the gutter
   is added back here - in CSS rather than in the arithmetic, because it is
   10 rather than 12 between 900 and 1180 and the grid may as well work that
   out for itself. */
function chatWidth(px) {
  var box = chatRoom();
  if (!box) return CHAT_W;
  var most = chatMost(box);
  var w = Math.max(CHAT_MIN, Math.min(most, Math.round(px)));
  CHAT_W = w;
  // A dragged width is the conversation's own; the room for a strip of
  // forks either side of it is added on top (`forkTrack`).
  FORKS.pinned = 0;
  var root = document.documentElement.style;
  root.setProperty('--chat-track',
    'minmax(0px, calc(' + w + 'px + var(--fork-w) + var(--gutter)))');
  root.setProperty('--canvas-track',
    'minmax(calc(' + CANVAS_MIN + 'px + 2 * var(--gutter)), 2fr)');
  chatSay(w, most);
  return w;
}

// Where the edge is now. Before anything is dragged that is whatever share
// the stylesheet gave the column, which is what the arrow keys have to start
// from: stepping from nothing would snap the edge to its floor on the first
// press.
function chatNow() {
  if (CHAT_W) return CHAT_W;
  var box = chatRoom();
  return box ? Math.round(box.width - FORKS.reserve) : CHAT_MIN;
}

// Put back after `sbApply` and not before it: what there is to share is
// measured off the page, and until the sidebar has been told whether it is
// docked the page is not yet the shape this browser last left it in.
function chatRestore() {
  var saved = Number(load(KEY_CHAT_W)) || 0;
  if (saved) { chatWidth(saved); return; }
  // Nothing written down, so the stylesheet's share stands. The separator
  // still has to be able to say where it is and how far it goes.
  var box = chatRoom();
  if (box) chatSay(Math.round(box.width - FORKS.reserve), chatMost(box));
}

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

/* Where that menu goes: against the name that opened it, and never over the
   orb. Petar, 13 October 2026 (fr_02048b1ef832): "that menu should not appear
   over the orb. Should be glued to the button that pressed it - the profile
   with name". It rose from above the orb's row until then, the row standing
   between it and the name.

   Straight above the name, its left edge on the name's, wherever that clears
   the orb: on a tablet or a phone, where the rows under the orb are a finger
   high, it always does. Where it would reach the orb - a desk, whose rows are
   shorter - it opens beside the name instead, its foot on the name's foot,
   out over the bell and Search, which nobody presses while the menu is up.
   Fixed to the window and placed afresh each time it opens and whenever the
   window changes, so it is wherever the name is.
   @param {HTMLElement} menu @param {HTMLElement} button */
function accountMenuPlace(menu, button) {
  var b = button.getBoundingClientRect();
  if (!b.width && !b.height) return;
  var GAP = 4, EDGE = 8, W = window.innerWidth;
  menu.style.width = Math.round(Math.min(Math.max(b.width, 184), W - 2 * EDGE)) + 'px';
  var w = menu.offsetWidth, h = menu.offsetHeight;
  var orb = /** @type {HTMLElement | null} */ (document.querySelector('.orb-layer .orb-box'));
  var o = orb && orb.getClientRects().length ? orb.getBoundingClientRect() : null;
  /** @param {number} left @param {number} top */
  function clear(left, top) {
    return !o || left >= o.right || left + w <= o.left || top >= o.bottom + GAP || top + h <= o.top - GAP;
  }
  var left = Math.max(EDGE, Math.min(b.left, W - w - EDGE));
  var top = b.top - GAP - h;
  if (top < EDGE || !clear(left, top)) {
    var beside = Math.max(EDGE, Math.min(b.right + GAP, W - w - EDGE));
    var low = Math.max(EDGE, b.bottom - h);
    if (clear(beside, low)) { left = beside; top = low; }
  }
  menu.style.left = Math.round(left) + 'px';
  menu.style.top = Math.round(Math.max(EDGE, top)) + 'px';
}

/* ------------------------------------- the two panels: Chat and Canvas

   Petar, 24 October 2026 (fr_5b66b98dfb63), from his mockups: each panel
   hides itself from the inner end of its own head (`#chatHide`,
   `#canvasHide`), and a panel put away leaves a narrow rail at its own side
   of the screen, its glyph and its name, which brings it back (`#railChat`,
   `#railCanvas`). The one panel still open cannot be turned off: an empty
   screen is not a state. Until then it was a pill of two buttons on the
   line between the panels (23 October), then a notch of two glyphs there.

   One state for every way of asking. `cols.chat` and `cols.canvas` are what
   the panels' controls, `set_panels` said out loud, the page's sparkle and a card
   arriving all change, and `panelsShown` is the one answer to what is on the
   screen, which is what the grid draws (`no-chat`, `no-canvas`), and the
   panels' controls with it. On a phone or a tablet one pane shows at a time
   and the corner glyph is the way across, as it has been; those controls
   are not drawn there, and the same two flags say which pane a desk's choice becomes.

   **Per chat.** A conversation keeps the way its panels were left, in this
   browser, so a reload, Back and coming back to it find it the same
   (`KEY_PANELS`). One nobody has chosen for starts with the conversation
   alone, unless it is a task's chat, which has its task's page.

   A chat that is not a task's always opens with the conversation alone,
   whatever it was left with: it has nothing of its own for the canvas, and
   the cards it drew are read in the conversation. Petar, 26 October 2026
   (fr_9feadc24353b): "unless that canvas was generated now, or I clicked
   show in canvas, the canvas should be blank and also closed." The canvas
   used to stand open beside every chat, holding whatever an older chat of
   the same task had drawn there.

   And the canvas opens by itself for what is put on it on purpose: a card
   kept open, a page, a run or Settings opened from anywhere. Never for a
   card being drawn (17 December 2026, "where a card is read" in
   app/cards.js). */
var KEY_PANELS = 'rouh.panels.v1';
//: How many chats' choices are kept before the oldest is let go.
var PANELS_KEPT = 400;
//: The length of the move, which is the grid's own easing (app.css).
var PANEL_MS = 260;
var PANELS = { chat: '', chosen: false, wantedAt: 0, hold: false, quietUntil: 0,
  timers: /** @type {Record<string, number>} */ ({}) };

// What is on the screen this moment: the conversation unless it is folded
// or the tasks are holding the window, and the canvas unless it was put away
// while the conversation is there to take its place.
function panelsShown() {
  var chat = !!cols.chat && !TASKS_FULL;
  return { chat: chat, canvas: !!cols.canvas || !chat };
}

function canvasShown() { return panelsShown().canvas; }

function panelsAll() {
  var all = safeParse(load(KEY_PANELS));
  return all && typeof all === 'object' ? all : {};
}

// This chat's panels, as the person has just left them.
function panelsKeep() {
  var id = CHATS && CHATS.active;
  if (!id || ADDR.front) return;
  var now = panelsShown();
  var all = panelsAll();
  delete all[id];
  all[id] = now.chat && now.canvas ? 'both' : now.chat ? 'chat' : 'canvas';
  var keys = Object.keys(all);
  for (var i = 0; i < keys.length - PANELS_KEPT; i++) delete all[keys[i]];
  store(KEY_PANELS, JSON.stringify(all));
  PANELS.chosen = true;
}

// Before the page knows which chat it is in: the address. A conversation's
// own address is that chat's, and the front door is a conversation alone;
// any other address names something on the canvas.
function panelsAtLoad() {
  var path = location.pathname;
  var m = /^\/chat\/([^/?#]+)/.exec(path);
  if (m) {
    // A chat's own address is a chat that is not a task's, or one whose
    // task is not known yet: the conversation alone until it is
    // (`panelsForChat`).
    cols.canvas = false;
  } else if (path === '/' || path === '') {
    cols.canvas = false;
  }
}
panelsAtLoad();

/* A chat is on the screen now: its panels as it left them, or as it starts.

   `chat` is the chat's row, or null at the front door. Not along a strip of
   forks, where the canvas is the strip's and nothing moves. */
function panelsForChat(chat) {
  var id = chat && chat.id ? chat.id : '';
  // The page arriving: what it settles into in the next moment is where it
  // opens, not a move anybody should watch.
  if (!S.readyOnce) PANELS.quietUntil = Date.now() + 2000;
  if (id && id === PANELS.chat) return;
  PANELS.chat = id;
  var task = !!(chat && chat.task);
  var saved = id && task ? panelsAll()[id] : '';
  PANELS.chosen = !!saved;
  if (saved) {
    cols.chat = saved !== 'canvas';
    cols.canvas = saved !== 'chat';
  } else {
    cols.chat = true;
    cols.canvas = task;
  }
  // Something was put on the canvas a moment ago and opening it is what
  // brought this chat: a task picked in the navigation loads its page and
  // then its thread. The page is what was asked for.
  if (Date.now() - PANELS.wantedAt < 2500) cols.canvas = true;
  if (narrow()) {
    var shown = panelsShown();
    if (!shown.canvas && typeof pane !== 'undefined' && pane === 'canvas') cols.canvas = true;
  }
  sbApply(Date.now() < PANELS.quietUntil);
  growSoon();
}

// The person left this chat with the canvas alone on the screen.
function panelsChoseCanvas() {
  var id = CHATS && CHATS.active;
  return !!id && !narrow() && panelsAll()[id] === 'canvas';
}

/* While a chat is being opened, the canvas it brings with it - a task's own
   page - must not overrule what the person chose for that chat. */
function panelsHold(on) { PANELS.hold = !!on && PANELS.chosen; }

/* Something has been put on the canvas: open it, if it is away.

   A page, a run or Settings opened there is not remembered as this chat's:
   its address brings it back on a reload, and the canvas with it. A card
   drawn in this chat is (`keep`), since the card is the chat's own and is on
   the screen from now on, a reload included. */
function canvasIsWanted(keep) {
  if (PANELS.hold) return;
  PANELS.wantedAt = Date.now();
  if (canvasShown() && cols.canvas) return;
  cols.canvas = true;
  if (keep && PANELS.chosen) panelsKeep();
  sbApply(Date.now() < PANELS.quietUntil);
  growInput();
}

/* The canvas put away when there is nothing on it: no card, no page, no run.
   Pressing Rouh is going to the conversation, and a bare canvas beside it
   is only an empty column. Petar, 26 October 2026 (fr_9feadc24353b): the
   canvas should be blank and also closed unless something was put on it. */
function canvasAwayIfBare() {
  if (narrow() || !cols.canvas || layerOpen()) return;
  var out = $('cards');
  if (out && out.querySelector('.card')) return;
  cols.canvas = false;
  sbApply();
  growInput();
}

/* A press of a panel's Hide, or of the rail a hidden panel leaves. */
function panelsPress(which) {
  var now = panelsShown();
  if (which === 'chat') {
    if (now.chat) { if (now.canvas) chatPutAway(); return; }
    chatIsWanted();
    panelsKeep();
    return;
  }
  if (now.canvas) {
    if (!now.chat) return;
    cols.canvas = false;
  } else {
    cols.canvas = true;
    canvasRefill();
  }
  panelsKeep();
  sbApply();
  growInput();
}

/* The canvas brought back with nothing on it, in a task's chat: its task's
   page is what belongs there, as it does when the chat is opened. Only when
   nothing is: a page left on it while it was away is still there. */
function canvasRefill() {
  var chat = CHATS && CHATS.active ? chatById(CHATS.active) : null;
  // A nested chat's task is the one of the chat it came off (`chatHome`), as it is when it is opened.
  var home = chat ? (chat.task ? String(chat.task) : chatHome(chat.id)) : '';
  if (!home || layerOpen()) return;
  try { canvasTask(home); } catch (err) { /* the canvas stays bare */ }
  // A task's page takes the window by itself as it loads (`tasksHold`), and
  // the conversation it was opened beside is what was on the screen.
  chatIsWanted();
}

/* Hidden panels keep their width while they are away, so nothing in them is
   laid out again: the conversation keeps its place in the scroll, a page on
   the canvas its own. A panel coming back keeps it for the length of the
   move and is then given the width of its track. Only at a desk: the
   stylesheet reads `--held-w` there and nowhere else. */
function panelHold(node, key, hide, animate) {
  if (!node) return;
  clearTimeout(PANELS.timers[key]);
  if (hide) {
    if (!animate) { node.classList.remove('held'); return; }
    var w = node.getBoundingClientRect().width;
    if (w > 0) {
      node.style.setProperty('--held-w', Math.round(w) + 'px');
      node.classList.add('held');
    }
    return;
  }
  if (!node.classList.contains('held')) return;
  if (!animate) { node.classList.remove('held'); return; }
  PANELS.timers[key] = window.setTimeout(function () {
    node.classList.remove('held');
  }, PANEL_MS + 40);
}

function reducedMotion() {
  return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
}

function panelsPaint(silent) {
  var app = $('app');
  if (!app) return;
  var now = panelsShown();
  var noChat = !now.chat, noCanvas = !now.canvas;
  var wasChat = app.classList.contains('no-chat');
  var wasCanvas = app.classList.contains('no-canvas');
  if (wasChat !== noChat || wasCanvas !== noCanvas) {
    shared.foldMoved = Date.now();
    var animate = !silent && !reducedMotion() && !narrow();
    if (wasChat !== noChat) panelHold($('chatCol'), 'chat', noChat, animate);
    if (wasCanvas !== noCanvas) panelHold($('canvasPanel'), 'canvas', noCanvas, animate);
    if (!animate) app.style.transition = 'none';
    app.classList.toggle('no-chat', noChat);
    app.classList.toggle('no-canvas', noCanvas);
    if (!animate) requestAnimationFrame(function () { app.style.transition = ''; });
    // A card is read on the canvas while there is one, and in the
    // conversation while there is not. After this has been drawn, and not
    // inside it: putting a card out is what may have asked for the canvas.
    if (wasCanvas !== noCanvas) window.setTimeout(cardsSettle, 0);
    // The address names what is on the screen, and either panel is or is not.
    // The conversation too: beside a page it is the `?chat=` of the address
    // (`addrNow`), and until 29 November 2026 only the canvas moving wrote it,
    // so a chat brought back from its rail beside a page was on the screen and
    // not in the address. A reload then opened the page's own chat instead,
    // and the one the person had been in - a fork, in no list - was lost.
    if (wasCanvas !== noCanvas || wasChat !== noChat) addrTouch();
  }
  panelsCtlPaint(now);
}

/* What each panel's controls say. A hidden button is not in the tab order,
   so the one panel left open has no Hide and the panel away has its rail;
   the stylesheet draws them from `no-chat` and `no-canvas`, and this keeps
   the controls a screen reader is given the same. */
function panelsCtlPaint(now) {
  var both = now.chat && now.canvas;
  var set = [['chatHide', !both], ['canvasHide', !both],
             ['railChat', now.chat], ['railCanvas', now.canvas]];
  for (var i = 0; i < set.length; i++) {
    var btn = $(set[i][0]);
    if (!btn) continue;
    var off = /** @type {boolean} */ (set[i][1]);
    if (off) btn.setAttribute('aria-hidden', 'true'); else btn.removeAttribute('aria-hidden');
    btn.tabIndex = off ? -1 : 0;
  }
}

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

/* -------------------------------------- one pane at a time, on a phone */

/* Below 900px the conversation and the canvas do not fit beside each other,
   so exactly one of them is on screen: one glyph in the top right corner of
   the window names it, and pressing it moves to the other, the new pane
   sliding in from the side it is on.

   A swipe left or right across the pane did the same until 26 September
   2026, and it went. A thumb scrolling a conversation is never quite
   vertical, and it took the person to the canvas when all they meant was
   to read on. Petar: "There seems to be some kind of slide action that
   opens the canvas while I am on a chat... Can you please remove that? I
   have a canvas button." So the corner is the only way across, and a finger
   on either pane only ever scrolls it.

   That corner was a strip of two labelled tabs across the foot of the
   screen until 21 September 2026. It cost every screen a row of height, on
   the one device with none to spare, to say what the corner beside the
   chat's name says in a glyph.

   The sidebar is not one of these panes. It is navigation: it opens from the
   fold glyph beside the breadcrumb, over whatever is on screen, and closes
   again. It was a third pane until 20 September 2026, which meant reaching
   the navigation replaced what you were reading and there was no way to see
   both at once.

   Which pane it was is kept in this browser beside the folded transcript
   above, so a reload comes back where the person was. Above 900px the
   corner button is not drawn: the attribute is still set and the stylesheet
   ignores it. */
var KEY_PANE = 'rouh.pane.v1';
// Left to right, the same order as the columns on a wide screen: the
// conversation, the canvas. The slide between them comes in from the side
// the pane is on, so it has to say the same thing as the grid.
var PANES = ['chat', 'canvas'];

var pane = (function () {
  var saved = load(KEY_PANE);
  // The conversation, because that is how you talk to it. A browser that
  // last had the runs pane, from before the sidebar stopped being one, comes
  // back to the conversation rather than to a pane that is not there.
  return PANES.indexOf(saved) >= 0 ? saved : 'chat';
})();

function narrow() {
  return !!(window.matchMedia && window.matchMedia('(max-width: 899px)').matches);
}

// The element the pane on screen is made of. The orb sits in its corner, so
// it needs to know which it is.
function paneEl() {
  if (pane !== 'chat') return $('canvasPanel');
  /* The conversation's pane is whichever of its two panels is showing. It
     used to be the transcript and only the transcript, and the moment the
     page's own side of the surface was on instead, the transcript measured
     nothing - so the orb fell back to the corner of the window and sat on
     top of the text box it is supposed to ride above. */
  var ask = $('pagePanel');
  if (ask && !ask.hidden) return ask;
  return document.querySelector('.panel-transcript');
}

// The corner button says both what pressing it does and where the person
// is: the canvas glyph on the conversation, the cross on the canvas. The
// stylesheet picks the glyph off `data-pane`; this says it in words, for
// anybody reading the page rather than looking at it.
//
// And whether the canvas behind it holds anything: a card, or a page, a
// task, a run or Settings opened over it. `holds` turns the glyph's lines
// orange, so the conversation says at a glance that there is something to
// go back to. Petar, 26 September 2026: "if there is anything on canvas,
// can you make the white lines orange from the icon? So something hints me
// something Is there." That is the one thing it says: the dot it wore until
// 24 September said something else, and why it went is in the stylesheet
// beside `#canvasToggle`.
function canvasHolds() {
  var out = $('cards');
  return !!layerOpen() || !!(out && out.querySelector('.card'));
}

function paintPaneButton() {
  var btn = $('canvasToggle');
  if (!btn) return;
  var open = pane === 'canvas';
  var holds = canvasHolds();
  var out = $('cards');
  var label = !open ? (holds ? 'Open the canvas, which has something on it' : 'Open the canvas')
    : layerOpen() || (out && out.querySelector('.card')) ? 'Show the conversation, and keep this open'
      : 'Show the conversation';
  btn.dataset.about = label;
  btn.setAttribute('aria-label', label);
  btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  btn.classList.toggle('holds', holds);
  /* What the corner is, in words, while it is new (review 50, problem 298): the two places it switches
     between, and which one it goes to now. */
  btn.dataset.first = 'pane-toggle';
  btn.dataset.firstName = open ? 'Back to the chat' : 'The canvas';
  btn.dataset.firstTip = open
    ? 'The speech bubble takes you back to the conversation, where you talk to Rouh. What is open here stays open: the square brings it back.'
    : 'This square opens the canvas, where Rouh shows pages, tables and pictures. In the canvas the same button becomes a speech bubble that brings you back to the chat.';
}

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

function applyPane() {
  var app = $('app');
  if (!app) return;
  app.setAttribute('data-pane', pane);
  paintPaneButton();
}

function setPane(next) {
  if (PANES.indexOf(next) < 0 || next === pane) return;
  var was = pane;
  pane = next;
  // The pane a phone moves to is a panel the desk will have open too.
  if (next === 'canvas') cols.canvas = true; else cols.chat = true;
  panelsPaint(true);
  applyPane();
  store(KEY_PANE, pane);
  slidePane(was, next);
  // The pane that has arrived is a different size and in a different place
  // from the one that went, and the orb, the text box and a run's terminal
  // all measure themselves against whatever they are in.
  window.dispatchEvent(new Event('resize'));
  // Kept cards over a page are a desk's; a phone keeps none (`cardsSettle`).
  if (next === 'chat') { cardsUncover(); cardsSettle(); }
}

/* The slide. The pane that arrives comes in from its own side - the canvas
   from the right, the conversation from the left, the order of the columns
   at a desk - and pushes the one that goes off the other way, so a press
   of the corner reads as a move between two places side by side rather than
   as the screen being swapped. Petar asked for exactly that of a card sent
   full screen: "canvas slides sideways to fill screen".

   The pane that goes is `display: none` the moment `data-pane` changes, so
   `pane-leaving` holds it on screen for the length of the slide. Only on a
   phone, and never for somebody who has asked their system for less
   motion: they get the pane at once, faded in as it always was. */
var SLIDE_MS = 240;
var SLIDING = null;

function paneRoot(which) { return which === 'canvas' ? $('canvasPanel') : $('chatCol'); }

function slidePane(was, next) {
  if (SLIDING) SLIDING();
  if (!narrow() || !was || typeof Element.prototype.animate !== 'function') return;
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  var comes = paneRoot(next), goes = paneRoot(was);
  if (!comes || !goes) return;
  var right = PANES.indexOf(next) > PANES.indexOf(was);
  var ease = 'cubic-bezier(0.2, 0.8, 0.2, 1)';
  goes.classList.add('pane-leaving');
  comes.classList.add('pane-arriving');
  var a = comes.animate([{ transform: 'translateX(' + (right ? '100%' : '-100%') + ')' },
                         { transform: 'translateX(0)' }], { duration: SLIDE_MS, easing: ease });
  var b = goes.animate([{ transform: 'translateX(0)', opacity: 1 },
                        { transform: 'translateX(' + (right ? '-30%' : '30%') + ')', opacity: 0.4 }],
                       { duration: SLIDE_MS, easing: ease, fill: 'forwards' });
  var done = false;
  function end() {
    if (done) return;
    done = true;
    SLIDING = null;
    goes.classList.remove('pane-leaving');
    comes.classList.remove('pane-arriving');
    b.cancel();
    // Anything that measured the pane while it was on its way in measured
    // it off the side of the screen - the orb, which is placed against its
    // corner on the next frame, was left out there - so everything is told
    // again, now that the pane is where it stays.
    window.dispatchEvent(new Event('resize'));
  }
  SLIDING = function () { a.cancel(); end(); };
  a.onfinish = end;
  a.oncancel = end;
  // And by the clock as well, in case the animation is never run to its
  // end - a tab put in the background halfway through - since until then
  // the pane that went is still on the page under the one that came.
  window.setTimeout(end, SLIDE_MS + 120);
}

applyPane();
// The bare canvas's words and its switch wait for this (app.css, `panes-ready`): before the page's
// code has run nothing is on the canvas yet, and a phone on a slow line read "Cards open in Chat |
// Canvas" over an empty screen for a moment (Petar, 17 December 2026).
document.documentElement.classList.add('panes-ready');

/* One corner, two things to say. On the conversation it opens the canvas
   over the whole screen; on the canvas it is a speech bubble, and it goes
   back to the conversation.

   It is a switch between two places, never a close. Whatever is open on
   the canvas - a task, a page, the Synapse debugger, a run, Settings -
   stays open behind it, and the canvas glyph, orange while it holds
   something, brings back exactly that. Petar, 4 October 2026: "I should
   basically not be closing it but switching between chats (including
   forks) and content." (fr_30f188faa389)

   From 24 September until then it was a cross that closed the layer down
   its own closer and only gave the conversation back once nothing was
   left, so the canvas glyph opened onto a bare canvas and the task had to
   be found again from the task browser. Before that it had kept the layer,
   but beside the layer's own cross, and two crosses doing two things were
   the trouble then (see `#tasksClose` in the stylesheet). The layer's own
   cross is still not drawn on a phone, and nothing there needs it: opening
   anything else from the navigation puts it in place of what was open.

   A card read full screen on a phone is not on the canvas at all: it opens
   in the card drawer over everything (`cardDrawerOpen` in app/cards.js). */
function canvasCross() {
  setPane('chat');
}

if ($('canvasToggle')) {
  $('canvasToggle').addEventListener('click', function () {
    if (pane === 'canvas') canvasCross();
    else setPane('canvas');
  });
}

// Which pane the assistant means when it is asked to open or close a column.
// On a wide screen "hide the transcript" folds a column away; there are no
// columns to fold here, so the same words mean "show me this one instead".
// Asking for the sidebar is not one of them: the sidebar opens over whatever
// pane is showing and does not replace it, so `setCols` has already done the
// whole of that by the time this is asked.
function paneForCols(want) {
  if (want.chat === true) return 'chat';
  if (want.chat === false) return 'canvas';
  if (want.canvas === true) return 'canvas';
  if (want.canvas === false) return 'chat';
  return '';
}

/* -------------------------------- the screen, when a keyboard is over it */

/* On a phone the page is exactly the height of the window and nothing on it
   scrolls as a page, which is what stops the scroll-within-a-scroll. That
   only works while "the window" and "what you can see" are the same thing,
   and the moment the on-screen keyboard comes up they are not. iOS does not
   shrink the layout viewport for the keyboard: `100dvh` still measures all
   the way down to the foot of the glass, so the text box is underneath the
   keys, and the page cannot be scrolled to reach it because it is
   deliberately not scrollable.

   `window.visualViewport` is the part that is left, and it is the thing to
   measure. Its height goes into `--screen-h`, the stylesheet builds the page
   out of that instead of `100dvh`, and the text box ends up sitting on top
   of the keyboard where a person expects it.

   A pinch zoom shrinks the visual viewport as well, and rebuilding the page
   around a magnifying glass is not what anybody means by zooming in, so a
   scale above 1 is left alone and the window is the honest answer. */

/* The belt to the meta tag's brace: pin the width in numbers.

   Safari had widened the layout viewport to 506 CSS pixels on a 430 pixel
   screen and drawn everything at 0.85, with nothing on the page wider than
   the page's own shell - so there was nothing to find and nothing to fix by
   making things narrower. `minimum-scale=1` in the meta tag forbids the
   zoom-out that does it. This checks whether it was listened to, and if the
   layout viewport still does not match the glass, says the width as a
   number instead of as `device-width`, which leaves nothing to interpret.

   `screen.width` is the glass and does not move when Safari zooms, which is
   what makes the comparison meaningful. Once per load and once per turn of
   the phone, never in a loop: if the second attempt does not take either,
   the page is not the thing deciding this. */
function pinTheViewport() {
  var glass = screen.width;
  var meta = document.querySelector('meta[name="viewport"]');
  if (!glass || !meta) return;
  var laid = document.documentElement.clientWidth;
  if (!laid || glass / laid > 0.99) return;
  if (meta.getAttribute('data-pinned-at') === String(glass)) return;
  meta.setAttribute('data-pinned-at', String(glass));
  meta.setAttribute('content',
    'width=' + glass + ', initial-scale=1, minimum-scale=1, shrink-to-fit=no,' +
    ' viewport-fit=cover, interactive-widget=resizes-content');
}

// What a person can see of the window, in pixels.
function screenHeight() {
  var vv = window.visualViewport;
  if (vv && vv.scale <= 1.01 && vv.height > 0) return vv.height;
  return window.innerHeight;
}

/* Putting the page back where it belongs.

   Nothing on a phone is a page that scrolls: the html element and the body
   are both the height of the visible window and both hide their overflow, so
   a scroll offset of any kind is the browser having shoved the document
   about to lift a focused field clear of the keyboard. It has nothing to
   lift it out of the way of any more, so it goes back to zero.

   This used to do more, and the more was worse than the bug. If Safari had
   panned the layout viewport up under the visual one it wrote the offset
   into a `--screen-top` that brought the pinned body down to match. The
   offset it read is a moment in the middle of Safari moving the page, and
   the value latched: Safari panned back, no further event came, and the body
   stayed pinned three hundred pixels down its own screen with nothing but
   background above it. That is the black screen of 20 September 2026, and
   scrolling up to find the message box is what a person had to do about it.
   Pinning the page is what stops the pan happening at all, so there is
   nothing left to compensate for and nothing left to latch. */
/* Measured on an iPhone on 20 September 2026, and these are the numbers the
   three failed attempts were each missing a piece of.

   The layout viewport is 912 pixels tall and stays 912 whatever the keyboard
   does. It is the whole of the area Safari can slide the window over, and
   `document.documentElement.clientHeight` is it.

   The visual viewport is what the person can see. With the keyboard up it is
   428, and `visualViewport.offsetTop` said 457: Safari had slid the window
   457 pixels down the page. `window.scrollY` was 0 at the same moment, every
   time, which is the fact that had been guessed wrong twice. It is not the
   document scrolling. Nothing JavaScript can do puts it back, and every
   `scrollTo(0, 0)` written here was aimed at something that was never moving.
   The page has to go to where the window is instead.

   So a page 428 tall pinned at the top of a 912 tall layout viewport, with
   the window showing 457 to 885 of it, is a person looking at a part of the
   page that has nothing on it. That is the black screen, and it is the whole
   of the black screen.

   The other number in the same readings: when Safari collapses its toolbars
   it zooms the page out to 0.85, and `visualViewport.height` then reports up
   to 1218 - more than the 912 the page has to live in. Written straight into
   the height, that is a page taller than the window, which is the other half
   of the report: "the page is too big and I have to scroll to get to the
   inputs". Both are fixed by measuring against the layout viewport and never
   trusting the visual one to be smaller than it. */
// Whether a field of this page's own has the focus, which is the only time
// an on-screen keyboard can be standing in for part of the window.
function typingHere() {
  /** @type {any} */
  var el = document.activeElement;
  if (!el || el === document.body) return false;
  var tag = el.tagName;
  if (tag === 'INPUT') return !/^(button|checkbox|color|file|hidden|image|radio|range|reset|submit)$/i.test(el.type);
  return tag === 'TEXTAREA' || tag === 'SELECT' || !!el.isContentEditable;
}

/** The page in a frame that says a field of its own is being typed in (`typing_script` in rouh/pages.py), or null.
    @type {MessageEventSource | null} */
var frameTyping = null;
/** Whether anything on the screen is being typed in: a field of this page's, or one in the frame that has the focus.
    The frame's word counts only while it does, so a page that went away without a word leaves nothing latched. */
function typingAnywhere() {
  if (typingHere()) return true;
  var el = document.activeElement;
  return !!frameTyping && !!el && el.tagName === 'IFRAME' &&
    /** @type {HTMLIFrameElement} */ (el).contentWindow === frameTyping;
}

/* Installed to the home screen and held upright, the window is the glass.

   iOS 26 starts a home-screen app with the web view's idea of its own size
   not yet final, and puts it right only when something changes the size
   again, which is what the keyboard does. Petar, 15 to 17 December 2026, an
   iPhone: a band of pure black 34 pixels tall at the foot of the screen,
   exactly the home indicator's room (`safe-area-inset-bottom`), because the
   page was measured 898 tall on 932 pixels of glass, gone for good once the
   keyboard had been up. So when nothing has the focus (no keyboard, and no
   field in the canvas's frame shrinking the window for one) and the
   shortfall is no bigger than a safe area, the screen's own height is the
   answer. A keyboard is two hundred pixels and more, and is never mistaken
   for this; turned on its side `screen.width` is not the window's width any
   more, and nothing is changed. */
function wholeGlass(page) {
  var nav = /** @type {any} */ (navigator);
  var standalone = nav.standalone === true ||
    !!(window.matchMedia && window.matchMedia('(display-mode: standalone)').matches);
  if (!standalone) return page;
  var el = document.activeElement;
  if (el && el !== document.body && el !== document.documentElement) return page;
  if (!screen.height || Math.abs(screen.width - window.innerWidth) > 1) return page;
  var short = screen.height - page;
  return short > 0 && short <= 64 ? screen.height : page;
}

function screenMetrics() {
  var vv = window.visualViewport;
  // The pannable area. Never the visual viewport, which lies in both
  // directions: smaller under a keyboard, larger under a zoom-out.
  var page = document.documentElement.clientHeight || window.innerHeight;
  if (!vv) return { page: page, seen: page, top: 0 };
  /* Nobody typing, no keyboard: the page is the whole window.

     The visual viewport is only ever asked while one of this page's own
     fields has the focus, because that is the only time a keyboard can be
     over it for a reason this page has to answer. Otherwise its height is
     not believed at all. Petar, 3 October 2026, on an iPad
     (fr_56dcf4e03baf): "There is some kind of line that breaks my page into
     two", and then "Still have that split after refresh". The page stopped
     about 660 pixels down a window 1080 tall, the canvas's black edge drawn
     across it as a line and the bare background under it, and a reload did
     not mend it: the height came from the visual viewport, nothing on the
     page had the focus, and the layout viewport - which the navigation
     button, fixed to the foot of it, showed was the whole window - was the
     number that should have been used. A field inside the canvas's frame
     counts while the frame says it is being typed in (`frameTyping`):
     Petar, 29 December 2026, writing a comment on a page on his iPhone, had
     the page's tools under the phone's clock, because the window had been
     slid down for the keyboard and nothing here followed it. */
  if (!typingAnywhere()) {
    page = wholeGlass(page);
    return { page: page, seen: page, top: 0 };
  }
  var seen = Math.round(vv.height);
  /* Zoomed out - which Safari does to itself as it collapses its toolbars -
     the visual viewport covers more of the page than there is window to put
     it in, and reports a height the page cannot have: 1218 on a 912 layout
     viewport, measured. That one is clamped. At a scale of 1 it is the
     honest number and is taken as it is, even when the layout viewport is a
     frame behind it: clamping it there held the page at 432 for a frame
     after the keyboard had gone and the window was 731 again, which is 299
     pixels of nothing at the foot of the screen. */
  if (vv.scale < 0.99) seen = Math.min(seen, page);
  /* Where the window is, and nothing more. This used to be clamped to what
     was left of the layout viewport below the window, on the assumption
     that the layout viewport does not move when a keyboard arrives. With
     `interactive-widget=resizes-content` it does: measured at the moment
     Safari had slid the window 299 pixels down, the layout viewport had
     already shrunk to the same 432 as the window, so the clamp worked out
     as 0 and pinned the page 299 pixels above what could be seen. A
     screenful of nothing, for as long as the keyboard took to arrive. */
  var top = Math.max(0, Math.round(vv.offsetTop || 0));
  return { page: page, seen: seen, top: top };
}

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
    if (root.classList.contains('kb-up') !== up) root.classList.toggle('kb-up', up);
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
     hides its overflow, so nothing moves on the screen. Not while a field
     has the focus, when the keyboard's own measuring is in charge, nor
     zoomed in, when the page is not pinned. */
  var refreshing = false;
  function refreshGeometry() {
    if (refreshing || typingAnywhere() || root.classList.contains('zoomed')) return;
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
  var refreshTimers = [];
  function refreshOnceSettled() {
    refreshTimers.forEach(clearTimeout);
    // Over LTE the page goes on arriving after `load`, and the frame in the
    // canvas later still, so the refresh is made again as it settles.
    refreshTimers = [0, 1000, 3000, 8000].map(function (ms) { return setTimeout(refreshGeometry, ms); });
  }
  if (document.readyState === 'complete') refreshOnceSettled();
  else window.addEventListener('load', refreshOnceSettled, { once: true });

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

// The text, the level meter and the control line are three rows of one
// column, each with its own room: the stylesheet does that, and nothing here
// needs to measure the controls to keep the text clear of them. What is left
// to decide is how tall the text is allowed to get, which is the only thing
// the control line's height still changes - the taller it is, the less of
// the window is left for the text.
//
// Grows upward, because the composer is pinned to the bottom of the column
// and the transcript above it gives up the height. Fifteen lines, or nearly
// half the window, whichever comes first, and then it scrolls instead of
// growing (`growToLines`).
/* The box measured once, just before the next frame is drawn, for the moves that change the columns
   while a chat or a page is being put on the screen. Measured there and then, it made the browser lay
   the whole page out in the middle of the move, and again after it: a third of a press's 150 ms (21
   December 2026, "chats and tasks load blazingly fast"). */
var GROW_SOON = 0;
function growSoon() {
  if (GROW_SOON) return;
  GROW_SOON = window.requestAnimationFrame(function () { GROW_SOON = 0; growInput(); });
}

function growInput() {
  if (!input) return;
  // The meter and the controls under the text are part of the block the
  // person sees, so the share of the window is shared with them.
  var below = 0;
  if (composerBox) below = Math.max(0, composerBox.clientHeight - input.offsetHeight);
  // Over a phone's keyboard Mini Me's row shares it too, or a long draft pushes the row up under the head.
  var row = $('cosBar');
  if (row && screenHeight() < 640) below += row.offsetHeight;
  var folds = boxFolds(), was = input.classList.contains('folded');
  // Measured, the words are one line tall for a moment. The block keeps its height meanwhile, laid out before and after
  // (the two readings): Safari moves a conversation at its end the moment it is given that room, and leaves it there.
  if (composerBox) { composerBox.style.minHeight = composerBox.offsetHeight + 'px'; void composerBox.offsetHeight; }
  growToLines(input, Math.round(screenHeight() * 0.45) - below, folds ? 2 : 0);
  if (composerBox) { void composerBox.offsetHeight; composerBox.style.minHeight = ''; }
  if (folds !== was) {
    input.classList.toggle('folded', folds);
    // Read from its first word, and the rest is scrolled to.
    if (folds) input.scrollTop = 0;
    document.dispatchEvent(new CustomEvent('rouh:box-folds'));
  }
  boxMore();
}

/* On a phone the box is two lines while nobody writes in it, whatever is in it, so the conversation has the screen (Petar,
   26 December 2026: "When I get rid of the keyboard, the input box should shrink to two lines so I can see more of the
   screen"). It goes by whether the box is being written in, so a tablet with a keyboard attached is as tall as its words
   while the cursor is in it. A box just left waits a moment: the cursor is often back at once, and what was pressed is not
   moved from under the finger. On a computer it never folds. */
function boxFolds() {
  if (!touchTyping()) return false;
  if (document.activeElement === input) return !TYPED.here;
  return Date.now() - TYPED.left > 150;
}

/** Which way there is more of the words than the folded box shows: that edge fades (`.composer-input.folded`, app.css). */
function boxMore() {
  var folded = input.classList.contains('folded'), top = input.scrollTop, over = input.scrollHeight - input.clientHeight;
  input.classList.toggle('more-below', folded && top < over - 2);
  // At its end only: between the two, both lines would be half gone.
  input.classList.toggle('more-above', folded && over > 2 && top >= over - 2);
}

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

/* On a phone the navigation button stands just above the text box, never on
   it. It is fixed in the bottom left corner, and the box at the foot of the
   conversation grows a line at a time, gains a row of attachments and moves
   up over the keyboard, so where "just above" is has to be measured. It sat
   level with the line that was typed on until 30 September 2026, with the
   words starting past it; Petar: "Navigation button sits on top of the
   input. It needs to be above it".

   Its place is the stylesheet's, on every screen: just above where a
   one-line box rests at the foot, whether or not there is a box there. It
   sat on the stylesheet's lower corner wherever there was no box until
   1 October 2026, so it jumped between a chat and the welcome or the
   canvas; Petar: "the navigation button is moving up and down depending on
   whether we have input. Can we just keep it always above the input and
   not have a shift?" It only ever goes higher than that place, and only
   while a box docked at the foot of the conversation reaches above it -
   more lines, attachments, or the keyboard - so it is never on the box.
   The one measurement corrects itself against where the button really
   landed, so it is right whatever the page is fixed to.

   The open drawer has a place of its own (`menuRowTop`): its row, and Chats, Robot and Feedback under
   it, rest at the foot just above the person's name, whatever the box holds. From 1 October to
   28 December 2026 the cross stood where the button had been, so a draft or a file in the box lifted
   the row with it, left a black gap under it and took the room from the links. Petar, 28 December 2026:
   "breaking this consistency of the open/close location and always shifting the close and chat rows to
   the bottom". The orb glides between the two places instead (`orbPlace` in app/orb.js). */
var FOLD_GAP = 8;
/* The text box the circle stands on, on a phone: the first one at the foot of
   a conversation that is on the screen. `orbTarget` in app/orb.js reads it as
   well, to put the circle on its top edge directly. */
/** @returns {HTMLElement | null} */
function foldBox() {
  /** @type {HTMLElement | null} */
  var box = null;
  if (window.matchMedia('(max-width: 899px)').matches) {
    /** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll('.col-chat .composer')).forEach(function (c) {
      if (!box && c.getBoundingClientRect().height > 0) box = c;
    });
  }
  return box;
}
/* How far the menu's last line, Chats, Robot and Feedback, stands off the person's row under it, and
   how far under the orb's row it hangs. */
var MENU_AIR = 4, MENU_UNDER_GAP = 2;
/* The top of the row the orb grows into in the open menu, measured up from the person's row at its foot.
   `circle` is the height of the menu button. Null while there is no menu to measure. */
/** @param {number} circle @returns {number | null} */
function menuRowTop(circle) {
  var foot = $('sbFoot'), under = $('sbUnder'), fr = foot && foot.getBoundingClientRect();
  if (!fr || !fr.height || !circle) return null;
  var uh = under ? under.getBoundingClientRect().height : 0;
  return Math.round(fr.top - MENU_AIR - uh - MENU_UNDER_GAP - orbRowHeight(circle));
}
/* What the stylesheet needs of it: how far the links stop above the person's row (`--fold-nav-room`),
   and where the line under the orb's row hangs (`--fold-under-top`). */
function placeMenu() {
  var btn = $('sidebarToggle'), app = /** @type {HTMLElement} */ (document.querySelector('.app')), foot = $('sbFoot');
  var circle = btn ? btn.offsetHeight : 0, top = menuRowTop(circle);
  if (top === null || !app || !foot) return;
  app.style.setProperty('--fold-nav-room', Math.max(0, Math.round(foot.getBoundingClientRect().top - top + FOLD_GAP)) + 'px');
  app.style.setProperty('--fold-under-top', top + orbRowHeight(circle) + MENU_UNDER_GAP + 'px');
}
function placeFold() {
  placeMenu();
  var btn = $('sidebarToggle'), app = /** @type {HTMLElement} */ (document.querySelector('.app'));
  if (!btn || !app) return;
  // Hidden - the Gene therapy sheet takes it off the page - it has no box to
  // measure, and a box of nothing read as its place moved it a screen's
  // height off the bottom: the sheet closed onto a page with no way to the
  // navigation. Petar, 1 October 2026, on an iPad: "when I open feedback
  // then close it the menu button is missing". It is measured again the
  // moment it is back (the marks watched below).
  if (!btn.getClientRects().length) return;
  var box = foldBox();
  // A box still moving is somewhere it is not staying: the button waits
  // where it is, and is placed when the box has landed.
  var gliding = /** @type {HTMLElement | null} */ (box);
  // A glide that ends, never a glow that runs for as long as the box is there.
  var moving = (gliding && gliding.getAnimations ? gliding.getAnimations() : []).filter(function (a) {
    var t = a.effect && a.effect.getComputedTiming ? a.effect.getComputedTiming() : null;
    return !t || t.endTime !== Infinity;
  });
  if (moving.length) {
    // Placed again once it lands: nothing else is sure to ask.
    Promise.all(moving.map(function (a) { return a.finished; })).then(queueFold, queueFold);
    return;
  }
  app.classList.toggle('fold-docked', !!box);
  // Back to its own place first, then up only if the box reaches it.
  btn.style.removeProperty('bottom');
  // At a desk the button keeps its corner, but a text box grown up under it (a long message, a quote put
  // in it) pushes it up too, so the box's first words are never under the menu.
  if (!box) {
    var mine = btn.getBoundingClientRect();
    /** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll('.col-chat .composer')).forEach(function (c) {
      var r = c.getBoundingClientRect();
      if (!box && r.height > 0 && r.left < mine.right && r.right > mine.left && r.top < mine.bottom && r.bottom > mine.top) box = c;
    });
  }
  if (box) {
    var want = box.getBoundingClientRect().top - FOLD_GAP;
    var now = parseFloat(getComputedStyle(btn).bottom) || 0;
    var off = btn.getBoundingClientRect().bottom - want;
    /* On a phone it sits right on top of the box at every height of it, the
       one-line box with the keyboard down included, so it reads as part of the
       box ("always right above the input"); at a desk it only moves up out of
       a box grown up under it. */
    var docked = app.classList.contains('fold-docked');
    if (off >= 0.5 || (docked && off <= -0.5)) btn.style.bottom = Math.max(0, Math.round(now + off)) + 'px';
  }
}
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

/* `asFork` is Fork beside Send, or Cmd+Enter (Ctrl+Enter off a Mac, and
   Cmd/Ctrl+Shift+Enter as well): the same words, asked
   in a new fork of this chat instead of in it (`rouh/forks.py`). The fork
   opens in every tab, and this one draws the words there once it has
   (`forkTypedArrived`), the way it draws them here for Send. */
/* The box's words have gone: sent, held to send, or asked of the picture model. Whatever kept
   them as unsent words lets them go (`rouh:box-sent`, app/first_week.js). @param {string} text */
function boxSent(text) {
  // Nor is a copy of them put by for another chat still unsent.
  Object.keys(BOX_OF).forEach(function (id) {
    if (BOX_OF[id].words.trim() === text.trim() && !BOX_OF[id].files.length) delete BOX_OF[id];
  });
  document.dispatchEvent(new CustomEvent('rouh:box-sent', { detail: { text: text } }));
}
/* The box's words are back in it because they did not go after all (a fork refused, a held send
   that could not go): unsent words again, kept as such (`rouh:box-back`). @param {string} text */
function boxBack(text) {
  document.dispatchEvent(new CustomEvent('rouh:box-back', { detail: { text: text } }));
}

/* The box is one chat's at a time. Petar, 29 November 2026: a question typed in General was in the box
   of task 122's chat the moment the task was opened in that tab. And 25 December 2026, of the box on Chats:
   "the new chat has to have its own remembered text or blank. whatever I wrote in this chat input shouldn't
   be transferred to other chats". Chats is drawn over the chat it was opened from, which stays this tab's
   chat, so what was typed there was that chat's: kept as its unsent words, and in its box when it opened.

   So whose box it is, is said here and nowhere else (`BOX_AT.id`): a chat's id, the one just pressed while
   it is still on its way (`boxComing`), or `BOX_NEW` while Chats is on the screen. Whenever that changes
   (`boxFit`: a chat opened, Chats shown or put away) what is in the box - its words, its files, a Send
   waiting on an upload - is put by for the one it belongs to, and the next one's own is put back, or an
   empty box. app/first_week.js keeps the words past a reload (`rouh:box-leave`). */
var BOX_NEW = 'new-chat';
var BOX_AT = { id: '', hold: false };
/** @type {Record<string, {words: string, files: any[], later: boolean | 'fork'}>} */
var BOX_OF = Object.create(null);

/** The chat pressed that has not arrived yet, or ''. What is typed after the press is for it, though the
    chat being left is still on the screen. */
function boxComing() {
  var to = String(movingTo() || '');
  return to && to !== String(S.sessionId || '') ? to : '';
}

/* The box goes to whoever's it is now. */
function boxFit() {
  if (!input || BOX_AT.hold) return;
  var here = String(S.sessionId || '');
  // Nobody's yet, on a page still opening: what is typed meanwhile is for the chat it opens on. Once that
  // chat is the one its address asked for, the box is that chat's.
  if (!BOX_AT.id && !ADDR.wanted && here) {
    BOX_AT.id = here;
    // Said like any other move, so that this chat's files are put back over it (app/attachments.js).
    boxMoved('', here);
  }
  var to = chatsListOn() ? BOX_NEW : boxComing() || here;
  if (to) boxGo(to);
  // A Send that waited for its chat to open, once it has.
  if (shared.sendWhenUploaded && !boxComing()) setTimeout(sendUploaded, 0);
}

/** @param {string} to */
function boxGo(to) {
  var from = BOX_AT.id;
  if (!input || !to || to === from) return;
  BOX_AT.id = to;
  if (!from) { boxMoved(from, to); return; }
  // A draft nobody touched is not this chat's words: it is put back from the chat itself (app/chief.js).
  var words = shared.boxHis(), files = shared.attached;
  if (words.trim() || files.length) BOX_OF[from] = { words: words, files: files, later: shared.sendWhenUploaded };
  else delete BOX_OF[from];
  var back = BOX_OF[to] || { words: '', files: [], later: false };
  delete BOX_OF[to];
  document.dispatchEvent(new CustomEvent('rouh:box-leave', { detail: { from: from, to: to, text: words } }));
  if (input.value !== back.words) { input.value = back.words; growInput(); }
  shared.attached = back.files;
  shared.sendWhenUploaded = back.later;
  if (files.length || back.files.length) drawAttachments();
  boxMoved(from, to);
  // Send was pressed while a file was going up, and it finished while the box was another chat's.
  if (back.later) setTimeout(function () { if (BOX_AT.id === to) sendUploaded(); }, 0);
}

/** Whose the box is, as it is, settling nothing. */
function boxAt() { return BOX_AT.id; }

/** Whose the box is, or '' while that is not settled. */
function boxWhose() { boxFit(); return BOX_AT.hold ? '' : BOX_AT.id; }

/** What is put by, unsent, for a chat that is not on the screen. @param {string} id */
function boxWords(id) { return BOX_OF[id] ? BOX_OF[id].words : ''; }

/* A chat is arriving: whose box it is waits until the page has moved to it (`onChatSwitched`). @param {boolean} on */
function boxHold(on) {
  BOX_AT.hold = on;
  if (!on) boxFit();
}

/** @param {string} from @param {string} to */
function boxMoved(from, to) {
  showStop();
  document.dispatchEvent(new CustomEvent('rouh:box-moved', { detail: { from: from, to: to } }));
}

/* Words that did not go, back in the box they were written in, whether or not it is the one on the screen.
   @param {string} id @param {string} text */
function boxGive(id, text) {
  if (!input) return;
  var here = !id || id === BOX_AT.id;
  var kept = here ? null : BOX_OF[id] || { words: '', files: [], later: false };
  var had = kept ? kept.words : shared.boxHis();
  var words = text + (had.trim() ? '\n\n' + had : '');
  if (!kept) { input.value = words; growInput(); showStop(); boxBack(text); return; }
  kept.words = words;
  BOX_OF[id] = kept;
  document.dispatchEvent(new CustomEvent('rouh:box-give', { detail: { chat: id, text: words } }));
}

var SEND_SOON = 0;
/* A Send that waited for an upload, now that nothing is going up. */
function sendUploaded() {
  if (!shared.sendWhenUploaded || attUploading() || boxComing()) return;
  // The file is up before this page is connected again, when Rouh was away: the message waits for that too.
  if (!S.readyHere || S.switching || !S.ws || S.ws.readyState !== WebSocket.OPEN) {
    clearTimeout(SEND_SOON);
    SEND_SOON = window.setTimeout(sendUploaded, 500);
    return;
  }
  var fork = shared.sendWhenUploaded === 'fork';
  shared.sendWhenUploaded = false;
  sendTyped(fork);
}

document.addEventListener('rouh:chats-list', function () { boxFit(); showStop(); });
if (input) input.addEventListener('input', function () { if (!BOX_AT.id) boxFit(); });

/* Send with no words and no file that went up: said when a file is what is in the box, or it looks broken. */
function sendNothing() {
  if (!shared.attached.length) return;
  notify(shared.attached.length === 1 ? 'That file did not upload.'
    : 'Those files did not upload.', { tone: 'warning', now: true });
}

function sendTyped(asFork) {
  asFork = asFork === true;
  var text = input.value.trim();
  // "/repro colors" (or noorb, noblur, nomask, zbody, all, off): the test switches of index.html,
  // kept on this phone across reloads, for a home-screen app that has no address bar to type #repro= in.
  var repro = /^\/repro\s+([a-z][a-z+,\s-]*)$/i.exec(text);
  var switches = /** @type {any} */ (window).RouhRepro;
  if (repro && switches) {
    // Cleared the way typing would clear it, so the kept unsent words (app/first_week.js) are cleared too.
    input.value = ''; input.dispatchEvent(new Event('input')); growInput(); switches.set(repro[1]); return;
  }
  // On Chats, the list of every chat, the box starts a new chat with what is in it (`listSend`).
  // Cmd+Enter too: a sub-chat would be one of the chat behind the list, which is not on the screen.
  if (chatsListOn()) { listSend(); return; }
  // The box is asking for a picture rather than a reply.
  if (PICS.on && !asFork) { sendPicture(); return; }
  // The chat just pressed is still opening: the message waits in its box and goes once it is on the screen,
  // never into the one being left.
  if ((input.value.trim() || shared.attached.length) && boxComing()) {
    shared.sendWhenUploaded = asFork ? 'fork' : true;
    notify('Sending as soon as the chat opens.', { tone: 'info', now: true });
    return;
  }
  var files = attReady();
  // A message can be a screenshot with nothing typed under it. One still going up is waited for
  // (below), and one that did not go up says so: Send never does nothing while there is something in the box.
  if (!text && !files.length && !attUploading()) { sendNothing(); return; }
  // Sent before the conversation it is for is on the screen: it is held, on
  // the screen as the person's own, and goes the moment it is (`earlyHold`).
  // With a file still going up it waits for that instead, below: the words never go without it.
  if (!asFork && text && !files.length && !attUploading() && !conversationUp()) { earlyHold(text, shared.chiefPick(text)); return; }
  // Sent while an answer is being written, it waits for the model to read it
  // at its next step rather than stopping the answer (`drawWaiting`). A fork
  // is a new chat asked from this one as it stands, which it does not yet.
  var steer = S.busy && !asFork;
  if (S.busy && asFork) return;
  // A fork is of a chat with something in it, and Fork is only drawn in one.
  // The keys can still be pressed in an empty one, and a press that does
  // nothing has to say why.
  if (asFork && ($('forkBtn').hasAttribute('data-cannot') || ADDR.front)) {
    notify('There is nothing in this chat to fork yet. Send it as it is, and fork from the answer.',
      { tone: 'warning' });
    return;
  }
  // Nothing has been said at the front door yet, so there is no conversation
  // for this to go into. Saying it opens one, and then this runs again with
  // the box exactly as the person left it (see 10g).
  if (freshChatFirst(sendTyped)) return;
  // Something is still going up. Rather than refuse, remember that send was
  // pressed and go by itself the moment the last one settles.
  if (attUploading()) {
    shared.sendWhenUploaded = asFork ? 'fork' : true;
    notify('Sending as soon as the upload finishes.', { tone: 'info', now: true });
    return;
  }
  var broken = shared.attached.length - files.length;
  // Each with the chat it went up to: one attached before this message started a new chat
  // went up to the chat the page was in then, and is found there (`Attachments.resolve`).
  var ids = files.map(function (a) { return a.session ? { id: a.id, session_id: a.session } : a.id; });
  /** @type {import('./protocol').ToServer<'fork'> | import('./protocol').ToServer<'text'>} */
  var msg = asFork ? { type: 'fork', from: CHATS.active, text: text, attachments: ids }
    : { type: 'text', text: text, attachments: ids };
  // A fork starts with its parent's Chat Options as the person sees them, presses not yet saved included.
  var carried = asFork ? shared.forkOptions(String(CHATS.active || '')) : null;
  if (carried) /** @type {import('./protocol').ToServer<'fork'>} */ (msg).options = carried;
  // The page's own name for a message that waits, which the server says back
  // when the model has read it (`steer_taken`).
  var steerId = steer ? 's' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8) : '';
  if (steerId) /** @type {import('./protocol').ToServer<'text'>} */ (msg).steer = steerId;
  // An answer from a task's page goes with the words it was sent as, and
  // only while they are still those words (`taskSaidIt`).
  if (!asFork && shared.TYPED_ANSWER && shared.TYPED_ANSWER.text === text) {
    /** @type {import('./protocol').ToServer<'text'>} */ (msg).answers = shared.TYPED_ANSWER.answers;
  }
  shared.TYPED_ANSWER = null;
  // A suggested reply pressed under the last answer, while the words are still its words (`replyPickSend`).
  var pick = shared.REPLY_PICK;
  shared.REPLY_PICK = null;
  if (!asFork && pick && pick.text === text) {
    /** @type {import('./protocol').ToServer<'text'>} */ (msg).reply_pick = { offer: pick.offer, option: pick.option };
  }
  // The message Rouh drafted, or what the person made of it, and which of the two it is (app/chief.js).
  var drafted = shared.chiefPick(text);
  var saw = shared.chiefSaw();
  if (saw) msg.chief_saw = saw;
  if (drafted) msg.chief_pick = drafted;
  // The page open beside the chat, and what of it was selected or pointed at (`rouh/page_in_chat.py`): a
  // sub-chat's first message is about it as much as any other.
  var beside = askPageNow();
  if (beside) msg.page = beside;
  if (!asFork) {
    // And the screen it was sent from, Rouh's own address only (`rouh/fix_context.py`).
    /** @type {import('./protocol').ToServer<'text'>} */ (msg).where = (location.pathname + location.search).slice(0, 300);
  }
  if (!send(msg)) {
    notify('Not connected, so that message was not sent. It will not be queued.', { tone: 'error' });
    return;
  }
  if (broken > 0) {
    notify(broken + (broken === 1 ? ' file was' : ' files were') +
           ' not attached, so ' + (broken === 1 ? 'it was' : 'they were') + ' left out.', { tone: 'warning' });
  }
  input.value = '';
  growInput();
  // Sent, so whatever was kept of it as unsent is not (app/first_week.js, draft_kept).
  boxSent(text);
  endUtterance('typed', true);
  // One more of the person's own messages, for whoever counts them (app/mode_intro.js).
  document.dispatchEvent(new CustomEvent('rouh:said'));
  // The answer being written goes on being written above it.
  if (!steerId) closeAssistant();
  // The chips move from above the composer into the message, drawn from the
  // server's own copy so what is on screen is what was actually stored.
  /** @type {Array<{id: string, name: string, size: number, media_type: string, kind: string, session_id?: string}>} */
  var drawn = files.map(function (a) {
    return {
      id: a.id, name: a.name, size: a.size,
      media_type: a.media_type || '', kind: a.kind || 'file',
      session_id: a.session || undefined
    };
  });
  clearAttachments();
  if (asFork) {
    // Drawn in the fork, which is not open yet. Nothing else may be sent
    // meanwhile, the same as after Send. The files are kept under this
    // chat, where they were attached, so that is where the fork reads
    // them from: its own has none, and a picture read from there was a
    // broken one.
    var here = CHATS.active;
    drawn.forEach(function (f) { f.session_id = here; });
    FORKS.typed = { from: here, text: text, files: drawn };
    setBusy(true);
    // And it opens on the right now, not when the server has made it.
    forkComeNow({ text: text });
    return;
  }
  if (steerId) { drawWaiting(text, drawn, steerId); return; }
  drawTyped(text, drawn);
  if (pick && pick.text === text && T.typed) markChosenReply(T.typed.turn, pick.offer);
}

/* A suggested reply pressed under an answer (`repliesDraw` in app/transcript.js): its words go as the person's
   next message, exactly as if typed and sent, with which reply of which offer it was, so the server marks it
   chosen and tells the model (`rouh/suggested_replies.py`). Whatever was in the box is put back afterwards.
   Says whether it went. */
/** @param {number} offer @param {number} option @param {string} text */
function replyPickSend(offer, option, text) {
  var kept = shared.boxHis();
  shared.REPLY_PICK = { offer: offer, option: option, text: text };
  input.value = text;
  sendTyped();
  shared.REPLY_PICK = null;
  var went = input.value !== text;
  if (!went || kept) {
    input.value = kept;
    growInput();
    showStop();
    if (went) boxBack(kept);
  }
  return went;
}

/* Typed and sent before the conversation was there (23 October 2026).

   The box is on the screen from the very first paint, and the conversation
   comes when the handshake does. Petar could not tell whether what he typed
   in that moment would go to the right chat, and it did not go at all: the
   page said "Not connected, so that message was not sent", or, once the
   socket was open, sent it into whichever conversation the server opened
   before the address had been answered. So a message sent before then is
   held here, bound to the chat the address names, and drawn at once as the
   person's own, marked as sending. When that conversation is on the screen
   it is sent there, as if it had just been typed. If the page has by then
   gone somewhere else - another chat pressed meanwhile, or a chat that is
   not there any more - it is not sent anywhere: the words go back into the
   box, and the page says why. */
var EARLY = { list: /** @type {Array<{text: string, chat: string, path: string, turn: any, drafted: ReturnType<typeof shared.chiefPick>}>} */ ([]), timer: 0 };

// Whether a message sent now goes into the conversation the address names, or the chat just pressed.
function conversationUp() {
  return S.readyHere && !!S.ws && S.ws.readyState === WebSocket.OPEN && !S.switching
    && !ADDR.wanted && !!CHATS.active && !boxComing();
}

/** @param {string} text @param {ReturnType<typeof shared.chiefPick>} drafted */
function earlyHold(text, drafted) {
  EARLY.list.push({ text: text, chat: tabChatWanted(), path: location.pathname, turn: earlyDraw(text), drafted: drafted });
  input.value = '';
  growInput();
  boxSent(text);
  // Asked again every moment while anything is held, besides the handshake
  // and the switch that usually let it go.
  if (!EARLY.timer) {
    EARLY.timer = window.setInterval(function () {
      if (!EARLY.list.length) { clearInterval(EARLY.timer); EARLY.timer = 0; return; }
      earlyFlush();
    }, 400);
  }
}

/** @param {string} text */
function earlyDraw(text) {
  var turn = newTurn('You', 'user');
  drawWords(turn.body, text);
  turn.turn.classList.add('sending');
  turn.turn.appendChild(el('div', 'turn-sending', 'Sending\u2026'));
  scrollDown(true);
  return turn;
}

// Off the screen before the conversation is drawn under it, which draws only into an empty one.
function earlyLift() {
  EARLY.list.forEach(function (x) { if (x.turn && x.turn.turn) x.turn.turn.remove(); x.turn = null; });
}

// The conversation is here: what was held goes, as one message, or back into the box.
function earlyFlush() {
  if (!EARLY.list.length) return;
  if (!conversationUp()) {
    // Still on its way: still on the screen, under whatever was drawn meanwhile.
    EARLY.list.forEach(function (x) {
      if (!x.turn || !x.turn.turn || !x.turn.turn.isConnected) x.turn = earlyDraw(x.text);
    });
    return;
  }
  var held = EARLY.list;
  EARLY.list = [];
  held.forEach(function (x) { if (x.turn && x.turn.turn) x.turn.turn.remove(); });
  var text = held.map(function (x) { return x.text; }).join('\n\n');
  var moved = held.some(function (x) {
    return (x.chat && x.chat !== CHATS.active) || x.path !== location.pathname;
  });
  /** @type {import('./protocol').ToServer<'text'>} */
  var msg = { type: 'text', text: text, attachments: [] };
  if (held.length === 1 && held[0].drafted) msg.chief_pick = held[0].drafted;
  if (moved || S.busy || !send(msg)) {
    // In the box of the chat they were written for, never the one the page went to.
    boxGive(held[0].chat, text);
    notify(moved ? 'Not sent: the page went to another conversation before it was ready. Your words are in the box of the chat you wrote them in.'
      : 'Not sent yet: your words are back in the box.', { tone: 'warning' });
    return;
  }
  endUtterance('typed', true);
  drawTyped(text, []);
}

// A message this tab typed, on the screen as it was sent, and the turn it
// starts.
function drawTyped(text, files) {
  // A preview of words still being said is not this message, and never stays beside it
  // (Petar, 21 December 2026, a dictated message shown twice: "But I see it double on the screen").
  dropPartial();
  T.typed = newTurn('You', 'user');
  drawTurnFiles(T.typed, files);
  drawWords(T.typed.body, text);
  fitActs(T.typed.turn);
  scrollDown(true);
  setState('thinking');
  // Nothing else may be sent until the reply lands. Typing carries on.
  setBusy(true);
}

/* The composer on Chats, the list of every chat (app/chathome.js; Petar, 17 December 2026: "We already
   have a minimal input form ... Use that one and don't make a new one"): what is typed and attached starts
   a new chat. The chat is asked for, and once it is open (`freshChatOpened`) the words and the files are
   put back in its box and sent from there, exactly as anything typed in a chat is; the list gives way to
   it then (`rouh:chats-list-done`). Nothing is lost when Rouh is not connected: it stays in the box. */
function listSend() {
  var text = input.value.trim();
  if (!text && !attReady().length && !attUploading()) { sendNothing(); return; }
  if (attUploading()) {
    shared.sendWhenUploaded = true;
    notify('Starting the chat as soon as the upload finishes.', { tone: 'info', now: true });
    return;
  }
  if (FRESH.asked) { notify('Starting the chat. Your message goes as soon as it opens.', { tone: 'info', now: true }); return; }
  if (!send({ type: 'new_chat' })) {
    notify('Not connected, so the chat was not started. Your words are still in the box.', { tone: 'error' });
    return;
  }
  var files = shared.attached.slice();
  freshAsk(true);
  var go = /** @type {import('./address.js').FreshGo} */ (function () {
    document.dispatchEvent(new CustomEvent('rouh:chats-list-done'));
    // They are this chat's now, and the new-chat box is empty.
    delete BOX_OF[BOX_NEW];
    filesForget(BOX_NEW);
    document.dispatchEvent(new CustomEvent('rouh:box-give', { detail: { chat: BOX_NEW, text: '' } }));
    input.value = text;
    shared.attached = files;
    drawAttachments();
    growInput();
    sendTyped();
  });
  // Another chat was opened first: they stay in the box they were typed in, and go nowhere else.
  go.lost = function (late) {
    if (late) return;
    notify('Not sent: you opened another chat before the new one was ready. Your words are still in the box on Chats.',
      { tone: 'warning' });
  };
  FRESH.waiting.push(go);
}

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

export { boxAt, macApp, replyPickSend, foldBox, footRoom, FOLD_GAP, menuRowTop, typingHere, boxBack, boxComing, boxFit, boxGive, boxGo, boxHold, boxWhose, boxWords, BOX_NEW, boxSent, sendUploaded, dictated, dictationReconnected, voiceKeyed, accountMenu, ownName, CANVAS_MIN, canvasAwayIfBare, canvasIsWanted, canvasShown, CHAT_W, chatIsWanted, chatOnScreen, chatPutAway, chatRoom,
  cols, drawerEntryTaken, drawerPopped, drawerUnwinding, drawTyped, earlyFlush, earlyLift, growInput, input, micSays, narrow, paintPaneButton, pane, queueFold, SB, screenHeight,
  panelsChoseCanvas, panelsForChat, panelsHold, panelsShown, sbSet, sendTyped, setMic, setPane, setVoice, showDictation, sidebarDone, TASKS_FULL,
  tasksHold, tasksTakeChat };
