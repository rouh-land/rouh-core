/* Rouh's page, the conversation: the two arrows that go to the person's own message before and after what is being
 * read.
 *
 * Part of app/transcript.js until 2 January 2027, which takes what it needs from here and hands on to the other
 * modules the names they take from it. This module runs just before it, and at its top level only makes its own
 * variables: what attaches to the page as it loads is still in app/transcript.js.
 */
import { shared } from 'app/shared.js';
import { $ } from 'app/helpers.js';
import { CHATS } from 'app/chats.js';
import { atBottomOf, glideOver, updateJump } from 'app/transcript.js';
import { OLDER, olderLoad } from 'app/transcript_older.js';

/* The two arrows at the right wall of the chat, at every width (Petar, 27 December 2026; on an iPad and a desk since
   30 December): up to the beginning of the person's own message before what is being read, which from a reply is the
   message it answers, and down to their next one. Only their own: they stopped at Rouh's too for two days, and he took
   that back ("Those icons should jump only to my messages", 30 December 2026). Where there is none that way the arrow
   goes and its place is kept, so the other never moves (app.css `.mine-jump`; Alt and the arrows do the same from a
   keyboard, `my_jumps` in app/new_here.js).

   Everything is measured from one line: where the chat's first message stands at rest, clear of the name and
   the row floating over the top. The move is worked out anew at every frame, because what is above can grow
   on the way (an older page read back, a picture coming in), and a press during it counts from the message it
   is on its way to. `wait` is the chat an older page is awaited in, when the message before is not drawn yet. */
var MINE = { on: false, run: 0, to: /** @type {HTMLElement | null} */ (null), wait: '', due: false };
//: How far from the line, in pixels, a message still counts as standing on it.
var MINE_SLACK = 8;
var MINE_MS = 260;
//: How long the message is held there after the press, while an older page just read back is still growing above it.
var MINE_HOLD = 1500;
//: The least room under the floating head for the two arrows to stand in.
var MINE_ROOM = 100;

/** The person's own messages on the screen, oldest first: not a guest's, nor one Mini Me sent. @returns {HTMLElement[]} */
function mineTurns() {
  var t = $('transcript');
  if (!t) return [];
  return Array.prototype.filter.call(t.querySelectorAll(':scope > .turn.user:not(.room-guest):not(.cos-auto)'),
    function (/** @type {HTMLElement} */ n) { return n.getBoundingClientRect().height > 0; });
}

/** @param {HTMLElement} t */
function mineLine(t) {
  return t.getBoundingClientRect().top + (parseFloat(getComputedStyle(t).paddingTop) || 0)
    + (parseFloat(getComputedStyle(t, '::before').height) || 0);
}

/** The person's messages before and after what is being read; one of theirs read part way is itself the one before. @param {HTMLElement} t */
function mineAround(t) {
  var all = mineTurns(), at = MINE.on && MINE.to ? all.indexOf(MINE.to) : -1;
  if (at >= 0) return { before: all[at - 1] || null, after: all[at + 1] || null };
  var line = mineLine(t), before = null, after = null;
  for (var i = 0; i < all.length && !after; i++) {
    var top = all[i].getBoundingClientRect().top;
    if (top < line - MINE_SLACK) before = all[i];
    else if (top > line + MINE_SLACK) after = all[i];
  }
  return { before: before, after: after };
}

function mineMore() { return !!OLDER.before && OLDER.chat === CHATS.active; }

function mineSoon() {
  if (MINE.due) return;
  MINE.due = true;
  requestAnimationFrame(function () { MINE.due = false; minePaint(); });
}

function minePaint() {
  var box = $('mineJump'), t = $('transcript'), up = $('mineUp'), down = $('mineDown');
  if (!box || !t || !up || !down || !t.clientHeight) return;
  var near = mineAround(t);
  // At the very end nothing further down can be brought to the top.
  var on = { up: !!near.before || mineMore(), down: !!near.after && !atBottomOf(t, MINE_SLACK) };
  var had = document.activeElement;
  box.hidden = t.getBoundingClientRect().bottom - mineLine(t) < MINE_ROOM;
  up.classList.toggle('is-none', !on.up);
  down.classList.toggle('is-none', !on.down);
  // The arrow a keyboard was on has gone: the other one, or the conversation, takes its focus.
  if ((had === up && !on.up) || (had === down && !on.down)) {
    (on.up ? up : on.down ? down : t).focus({ preventScroll: true });
  }
}

/** @param {string} chat the chat an older page is awaited in, or none */
function mineWaits(chat) {
  MINE.wait = chat;
  var up = $('mineUp');
  if (up) up.setAttribute('aria-busy', String(!!chat));
}

function mineStop() {
  if (MINE.wait) mineWaits('');
  if (!MINE.on) return;
  MINE.on = false;
  MINE.to = null;
  MINE.run++;
  mineSoon();
}

/** To the beginning of one of the person's messages, or of the conversation. @param {HTMLElement | null} to */
function mineGlide(to) {
  var t = $('transcript');
  if (!t) return;
  glideOver(t);
  var still = !!window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var run = ++MINE.run, began = performance.now(), gone = 0;
  MINE.on = true;
  MINE.to = to;
  // The reader leaving the end, as a scroll by hand is: a reply being written no longer takes them down.
  shared.stick = false;
  (function step() {
    if (run !== MINE.run) return;
    var spent = performance.now() - began;
    if (shared.stick || (to && !to.isConnected) || (gone === 1 && spent > MINE_HOLD)) { mineStop(); return; }
    var k = still ? 1 : Math.min(1, spent / MINE_MS), way = 1 - Math.pow(1 - k, 3), there = gone === 1;
    var left = to ? to.getBoundingClientRect().top - mineLine(t) : -t.scrollTop;
    if (k < 1) t.scrollTop += left * (way - gone) / (1 - gone);
    else if (Math.abs(left) >= 1) t.scrollTop += left;
    gone = way;
    if (k === 1 && !there) {
      // The last message under a short answer cannot come up to the line: a moment's outline says which it is.
      if (to && Math.abs(to.getBoundingClientRect().top - mineLine(t)) > MINE_SLACK) {
        to.classList.add('plain-jumped');
        window.setTimeout(function () { to.classList.remove('plain-jumped'); }, 1400);
      }
      // At the end of the conversation it follows the end again, as when the reader scrolls there.
      if (atBottomOf(t, 28)) { shared.stick = true; mineStop(); updateJump(); return; }
    }
    requestAnimationFrame(step);
  }());
  updateJump();
}

/** @param {boolean} up */
function mineGo(up) {
  var t = $('transcript');
  if (!t) return;
  var near = mineAround(t), to = up ? near.before : near.after;
  if (to) { mineWaits(''); mineGlide(to); return; }
  if (!up || !mineMore()) return;
  // The one before is further back than this page has read: it goes there once it is drawn (`mineCame`).
  mineWaits(CHATS.active || '');
  if (!OLDER.loading) olderLoad();
}

// An older page is drawn: a press that was waiting for it goes now.
function mineCame() {
  mineSoon();
  if (!MINE.wait) return;
  if (MINE.wait !== CHATS.active) { mineWaits(''); return; }
  var t = $('transcript'), before = t && mineAround(t).before;
  if (!before && mineMore()) { if (!OLDER.loading) olderLoad(); return; }
  mineWaits('');
  mineGlide(before);
}

export { MINE, mineCame, mineGo, minePaint, mineSoon, mineStop, mineWaits };
