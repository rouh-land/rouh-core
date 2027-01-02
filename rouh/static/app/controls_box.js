/* Rouh's page, the message box: how tall it is, and whose words are in it.
 *
 * It grows with what is typed and folds on a phone nobody writes on; and it is one chat's at a
 * time, with what the others left unsent put by. Out of app/controls.js, which wires the box
 * (`input`). It makes only its own variables when it runs.
 */
import { shared } from 'app/shared.js';
import { $, chatsListOn } from 'app/helpers.js';
import { movingTo, S } from 'app/socket.js';
import { showStop } from 'app/transcript.js';
import { growToLines } from 'app/runs.js';
import { touchTyping } from 'app/chats.js';
import { ADDR } from 'app/address.js';
import { drawAttachments } from 'app/attachments.js';
import { TYPED, input, composerBox } from 'app/controls.js';
import { screenHeight } from 'app/controls_screen.js';
import { sendUploaded } from 'app/controls_send.js';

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

export { growSoon, growInput, boxMore, boxSent, boxBack, BOX_NEW, BOX_AT, BOX_OF, boxComing, boxFit, boxGo,
  boxAt, boxWhose, boxWords, boxHold, boxGive };
