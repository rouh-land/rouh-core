/* Rouh's page, the chats: the message box's keys and its sub-chat button. When the button can be
 * pressed, what a key does in a box a message is written in, and the grey words of an empty one.
 *
 * Part of app/chats.js until 2 January 2027, and reached from there still: this module runs just
 * before it, and at its top level only makes its own variables.
 */
import 'app/runs.js';
import { shared } from 'app/shared.js';
import { $ } from 'app/helpers.js';
import { S } from 'app/socket.js';
import { showStop, transcriptEl } from 'app/transcript.js';
import { ADDR } from 'app/address.js';
import { input } from 'app/controls.js';
import { CHATS, FORKS, chatById, sendTip } from 'app/chats.js';

/* Fork, beside Send. Drawn in a chat that has something in it to fork, or
   in a Synapse chat with nothing said in it yet, whose fork still carries
   the dataset it is made over (`bare`, fr_c933c22b9bef), or in a task's
   chat, or the draft of one, with nothing said in it yet, whose fork is
   still part of the task (fr_e42a59f37d17: "I imagine I can fork even the
   first message, because it will keep the main thread clean from the very
   beginning"); and pressable once something is typed or attached - the
   same things Send needs - and not while an answer is being written, when
   Send is not either. */
function forkBtnPaint() {
  var b = $('forkBtn');
  // Asked from the transcript's own drawing, which can run before the
  // sections that hold the chats and the address have.
  if (!b || !CHATS || !ADDR) return;
  var chat = chatById(CHATS.active);
  var t = transcriptEl();
  var turns = !!(t && t.querySelector('.turn'));
  var can = !ADDR.front && !!chat && (chat.draft ? FORKS.bare && !turns
    : FORKS.bare || turns);
  // Always in its place, right of Dictate (Petar, 22 December 2026), and dim where there is nothing to branch from.
  b.hidden = false;
  b.toggleAttribute('data-cannot', !can);
  // Never fork only any more. From 5 December 2026 the main chat only forked, because it was the one
  // long chat everything began in. Chats first (Petar, 17 December 2026: task chats "currently behave in
  // fork-only mode, but something there also needs to be rethought") makes every chat an ordinary one:
  // typing carries it on, and New sub-chat from here, beside Send, is the one deliberate way to branch.
  forkOnlyPaint(false);
  keysHintPaint();
  var typed = !!(input && input.value.trim()) || (shared.attached && shared.attached.length > 0);
  b.disabled = !can || !typed || !!S.busy;
  // The same two buttons on every message being edited, by the same rule:
  // Fork where there is something above the message to fork from, and
  // pressable once there are words in the box and no answer is being
  // written. Send is always pressable: a press it cannot carry out yet says
  // why (`askAgain`), where a dimmed one looked broken (27 December 2026).
  var open = t ? t.querySelectorAll('.turn.editing') : [];
  for (var i = 0; i < open.length; i++) {
    var turn = open[i];
    if (!turn.__editFork) continue;
    var above = turn.previousElementSibling;
    while (above && !above.classList.contains('turn')) above = above.previousElementSibling;
    turn.__editFork.hidden = !can || (!above && !FORKS.bare);
    turn.__editFork.disabled = !turn.__editing.value.trim() || !!S.busy;
  }
  // Typing, or clearing the box, swaps Stop and Send in their one spot.
  showStop();
}

/* Fork only. Petar, 5 December 2026: "I would like to see how this chat looks
   with only fork option, no putting a chat message here. Hide the other button
   and let it be the default action through keyboard on all devices." So in a
   chat that is not itself a fork, once there is something in it to fork, Send
   is not drawn, Fork is the filled button in its place, and Enter (the arrow's
   key at a desk) asks in a new fork; on a phone or an iPad Return is still a
   new line (`touchTyping`) and Fork is the one button that sends. A fork's own
   box keeps Send, or no conversation could be carried on anywhere. While an
   answer is being written here, Send is back, to add to it (`sendTyped`), and
   so it is in picture mode, whose Send makes the picture. */
/** @param {boolean} on */
function forkOnlyPaint(on) {
  var send = $('sendBtn'), box = $('composer'), b = $('forkBtn');
  if (on && send && send.dataset.what && send.dataset.what !== 'Send') on = false;
  FORKS.only = on;
  if (box) box.classList.toggle('fork-only', on);
  // The empty box says so (`hintPut`, put on by `keysHintPaint` straight after).
  if (input) { if (on) input.dataset.forkOnly = '1'; else delete input.dataset.forkOnly; }
  if (!b) return;
  var touch = touchTyping();
  b.dataset.key = on ? (touch ? '' : 'Enter') : (onMac() ? '⌘' : 'Ctrl') + '+Enter';
  b.setAttribute('aria-keyshortcuts', on ? 'Enter Meta+Enter Control+Enter'
    : 'Meta+Enter Control+Enter Meta+Shift+Enter Control+Shift+Enter');
  b.setAttribute('aria-label', on ? 'Ask in a new sub-chat' : 'New sub-chat from here');
}

function onMac() {
  return /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || '');
}

// What Cmd+Enter, or Ctrl+Enter off a Mac, is called on this keyboard, for
// Fork's tooltip on the main box and on a message being edited.
function forkKeys() {
  return onMac() ? '⌘↩' : 'Ctrl+Enter';
}

/* Whether the box is on a phone or a tablet, where Return is always a new
   line and the arrow sends. Petar, 27 November 2026: "On mobile/iPad, the
   Enter should make a new line, not submit. On computer Enter should submit."
   From 15 November until then a press of Shift, Ctrl, Cmd, Alt, Tab or Escape
   was taken for a keyboard attached and gave a phone or an iPad a desk's
   keys, and so did an iPad's trackpad (a fine pointer): an iPad with a Magic
   Keyboard, or a stray Shift, sent on Return. Now the device decides alone:
   an iPhone, iPad or Android (iPadOS Safari calls itself a Mac, and is told
   from one by its touch screen), or a touch screen with nothing finer to
   point with. A laptop with a touch screen has a trackpad or a mouse, and
   types as a desk does. The same rule is copied in every page of its own
   with a message box (taskpage.js, projectpage.js, decision.js,
   askai/askai.js, askai/comments.js). */
function touchTyping() {
  var n = navigator, ua = n.userAgent || '';
  if (/iPhone|iPad|iPod|Android|Mobi/.test(ua)) return true;
  // iPadOS Safari calls itself a Mac; a real Mac has no touch screen.
  if (/Mac/.test(n.platform || ua) && n.maxTouchPoints > 0) return true;
  return !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches
    && !window.matchMedia('(any-pointer: fine)').matches);
}

/* What a key pressed in a box a message is written in does: 'send', 'fork',
   or '' for whatever the box does with it itself (a new line, a letter).
   Petar, 15 November 2026: "can we make ENTER/RETURN submit the message and
   SHIFT+ENTER/RETURN make a new line? ... and make CMD+ENTER/RETURN fork and
   the windows equivalent." So Enter sends, Shift+Enter is a new line, and
   Cmd+Enter on a Mac, Ctrl+Enter elsewhere, asks it in a fork, and so does
   Cmd/Ctrl+Shift+Enter, the fork's keys before. From 26 September 2026
   (fr_06ec274f0b97) until then Enter was the new line and Ctrl+Enter sent;
   Ctrl+Enter no longer sends anywhere there is a fork to make.
   - A composition in progress (an IME choosing a character, a dead key, the
     key code 229 a browser gives while one is open) owns the key.
   - On a phone or an iPad Return stays a new line and the arrow sends,
     because a message sent by accident there is the worse mistake; Shift+
     Return is a new line there too, with a keyboard attached or not
     (`touchTyping`, 27 November 2026).
   - `canFork` false is a box with nothing to fork (Ask AI, a note to a
     parent task): Cmd/Ctrl+Enter sends there, the same as Enter, rather
     than doing nothing. */
function composerKey(e, canFork) {
  if (e.key !== 'Enter' || e.isComposing || e.keyCode === 229 || e.altKey) return '';
  if (e.ctrlKey || e.metaKey) return canFork === false ? 'send' : 'fork';
  if (e.shiftKey) return '';
  if (touchTyping()) return '';
  // The main box with only Fork on it (`forkOnlyPaint`): Enter forks.
  return canFork === 'only' ? 'fork' : 'send';
}

// For the boxes with nothing to fork: Enter sends, and so does Cmd/Ctrl+Enter.
function isSendKey(e) {
  return composerKey(e, false) === 'send';
}

// What sending is called on this keyboard, for Send's tooltip.
function sendKeys() {
  return touchTyping() ? 'the arrow' : 'Enter';
}

// An empty box used to say how to send what is written in it. Enter sends
// now, as everywhere else, so the words stay as they are.
function withSendKeys(words, shorter) {
  return words;
}

/* Petar, 16 November 2026: "nowhere does it say SHIFT + ENTER is a new line".
   Not as a line under the box, which took room, but in the box's own grey
   words while it is empty: at a desk, or on a phone or a tablet once a
   keyboard of its own is seen, they end with this. On a phone's own keyboard
   Return is the new line already, and they say nothing more. Whoever sets a
   box's placeholder sets its own words; the hint is put on, or taken off, as
   it is set and whenever the keyboard changes (`keysHintPaint`).
   The words before the slash went on 27 November 2026 (`hintPut`). */
// Kept on the functions themselves, which are there before this module has
// run: app/controls.js and app/runs.js, which ask for it, can run first.
function newLineSaid() { return ' \u00b7 Shift+Enter for a new line'; }

/** @returns {{boxes: HTMLTextAreaElement[], watch: MutationObserver | null}} */
function hinted() {
  var h = /** @type {any} */ (hinted);
  if (!h.kept) {
    h.kept = { boxes: [], watch: window.MutationObserver ? new MutationObserver(function (changes) {
      changes.forEach(function (c) { hintPut(/** @type {HTMLTextAreaElement} */ (c.target)); });
    }) : null };
  }
  return h.kept;
}

/* Petar, 27 November 2026, from his iPhone: "the helper text before the slash. Meaning leave everything
   after the slash. So I want people to know slash brings in commands ... Remove the 'type to Rouh' or
   'ask about this page'. ... keep the shift enter on Desktop only, mobile does a new line by default."
   So the chat's empty box says "/ for more" (where "/" opens its list, `data-slash` from
   app/easy_start.js), and at a desk " · Shift+Enter for a new line" after it; its own words, which
   are now empty for the chat (rouh/templates/rouh/index.html, `PAGE_PLACEHOLDER` in app/runs.js),
   come first when a mode gives some ("Describe the picture"). The hints are taken off before they are
   put on, so setting the words again, or reading them back, never doubles them. */
var SLASH_SAID = '/ for more';
// And first, while the box only forks (`forkOnlyPaint`), what it does with what is typed.
var FORK_SAID = 'Asks in a new sub-chat';
//: The idle one-line box's own words (`composerShape`, app/transcript.js): the keys and "/ for more" wait until
//: it is opened, so the line stays one line (Petar, 7 December 2026).
var IDLE_SAID = 'Message Rouh';
var IDLE_FORK_SAID = 'Ask in a new sub-chat';
//: On Chats, the list of every chat, the box starts a new chat (`data-new-chat`, app/chathome.js).
var NEW_SAID = 'New chat\u2026';
/** @param {HTMLTextAreaElement} box */
function hintPut(box) {
  var was = box.getAttribute('placeholder') || '';
  var keys = newLineSaid().slice(3);
  var words = was.split(' \u00b7 ').filter(function (p) {
    return p !== SLASH_SAID && p !== keys && p !== FORK_SAID && p !== IDLE_SAID && p !== IDLE_FORK_SAID && p !== NEW_SAID;
  }).join(' \u00b7 ');
  var want = box.dataset.newChat ? (box.dataset.idle ? NEW_SAID : [NEW_SAID, touchTyping() ? '' : keys].filter(Boolean).join(' \u00b7 '))
    : box.dataset.idle ? (box.dataset.forkOnly ? IDLE_FORK_SAID : words || IDLE_SAID) : [box.dataset.forkOnly ? FORK_SAID : '', words, box.dataset.slash ? SLASH_SAID : '',
    touchTyping() ? '' : keys].filter(Boolean).join(' \u00b7 ');
  if (want !== was) box.setAttribute('placeholder', want);
}

/** A box a message is written in, whose empty words say Shift+Enter. @param {HTMLTextAreaElement | null} box */
function keysPlaceholder(box) {
  var h = hinted();
  if (!box || h.boxes.indexOf(box) >= 0) return;
  h.boxes.push(box);
  if (h.watch) h.watch.observe(box, { attributes: true, attributeFilter: ['placeholder'] });
  hintPut(box);
}

/* The keys, said where they are used: Shift+Enter in each box's empty words, and Send's in its
   tooltip, put on again whenever the keyboard changes. Petar, 16 November 2026: not under the box,
   where it took room at the bottom; holding a button says its key as well (app/hold_help.js). The
   line of them in the empty chat went with the welcome, 22 November 2026 (review 51). */
function keysHintPaint() {
  hinted().boxes.forEach(hintPut);
  var b = $('sendBtn');
  if (b && b.dataset.what) sendTip();
}

export { forkBtnPaint, onMac, forkKeys, touchTyping, composerKey, isSendKey, sendKeys, withSendKeys, hintPut,
  keysPlaceholder, keysHintPaint };
