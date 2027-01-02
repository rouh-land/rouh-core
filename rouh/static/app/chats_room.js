/* Rouh's page, the chats: the room the strip of sub-chats takes. The lengths read off the
 * stylesheet, how much room a strip keeps beside the chat, and the conversation's column widened
 * by it.
 *
 * Part of app/chats.js until 2 January 2027, and reached from there still: this module runs just
 * before it, and at its top level only makes its own variables.
 */
import 'app/runs.js';
import { $ } from 'app/helpers.js';
import { CANVAS_MIN, CHAT_W, chatRoom, narrow } from 'app/controls.js';
import { FORKS } from 'app/chats.js';

// A length off the stylesheet: how much of a chat beside this one shows,
// and the gap between two, which are not the same at a desk and on a phone.
//
// Read once for each width the page is laid out at, never in the middle of a
// move: reading a style straight after the conversation has been moved makes
// the browser work the whole page's styles out there and then, which was
// three quarters of the moment a move along the strip held the page still.
var PX = { at: '', got: /** @type {Record<string, number>} */ ({}) };
function forkPx(name) {
  var at = window.innerWidth + 'x' + window.innerHeight;
  if (PX.at !== at) { PX.at = at; PX.got = {}; }
  if (!(name in PX.got)) {
    var v = parseFloat(getComputedStyle(document.documentElement).getPropertyValue(name));
    PX.got[name] = isFinite(v) ? v : 0;
  }
  return PX.got[name];
}

/* The room the strip keeps beside the chat being talked in: one chat's
   edge when there are two on it, one either side when there are more. It is
   kept for the strip and not for where on it the person is, so moving along
   it never moves the canvas; at either end of a longer strip the one chat
   beside it shows twice as much. */
/* A length the strip is laid out by, set only when it changes. Both are
   inherited by everything under the element they are set on - the whole
   page for `--fork-w`, the conversation's column for `--strip-room` - so the
   browser works every style under it out again whenever one is set, even to
   the value it already had. The strip set both on every move and on every
   frame of every slide, which was most of a move's pause (23 October 2026). */
/** @param {HTMLElement} at @param {string} name @param {string} value */
function stripVar(at, name, value) {
  if (at.style.getPropertyValue(name) === value) return;
  at.style.setProperty(name, value);
}

function forkRoomFor(n) {
  if (n < 2) return 0;
  return (n > 2 ? 2 : 1) * (forkPx('--strip-peek') + forkPx('--strip-gap'));
}

/* Whether the chats beside this one are drawn whole, in a row a finger
   drags. Never, since 5 December 2026: Petar, with a screenshot of a fork on
   his iPhone whose parent chat stood beside it cut off at the edge, its
   words, its orb, its "56% full", Settings and Send all showing: "this is
   the old layout where side of the actual chat is on the side. Please make it
   the layout of the desktop where the chat itself is not visible, just the
   title is in a bar that is vertical." So a phone has a desk's strips too
   (`forkStrip`), and the row of whole chats (`forkPane`, `stripMove`) is
   drawn nowhere. */
function forkWholeRow() { return false; }

function forkRoom(room) {
  var col = $('chatCol');
  if (col) stripVar(col, '--strip-room', room + 'px');
  // At a desk the conversation's track is widened by it; a phone has one
  // pane and no track to widen.
  var reserve = narrow() ? 0 : room;
  if (reserve === FORKS.reserve) return;
  var shrinks = reserve < FORKS.reserve;
  FORKS.reserve = reserve;
  if (!shrinks) { forkTrack(); return; }
  /* Narrower at once, not eased (`transition: grid-template-columns` in
     app.css). A chat going off the strip is one closed, and the chat slid
     back to stands where it was slid to only in a row as narrow as it ends
     up: in a wider one there is too little to scroll, and it stood 128
     pixels to the side and eased back (fr_74e2f2bd025d). The strip going
     altogether was never eased either. */
  var app = $('app');
  if (app) app.classList.add('strip-shrinks');
  forkTrack();
  if (!app) return;
  void app.offsetWidth;
  app.classList.remove('strip-shrinks');
}

/* The conversation's track, widened by the strip.

   A dragged edge is a width in pixels and `chatWidth` already adds the
   strip's room to it (`--fork-w`). An edge nobody has dragged is a share of
   the window, and a share cannot have pixels added to it, so the width it
   has at the moment the strip opens is written down as pixels for as long
   as there is a strip, and the share is put back when there is not. */
var forkTrackTries = 0;
function forkTrack() {
  var root = document.documentElement.style;
  stripVar(document.documentElement, '--fork-w', FORKS.reserve + 'px');
  if (CHAT_W) { FORKS.pinned = 0; return; }
  if (FORKS.reserve && !FORKS.pinned && !narrow()) {
    var box = chatRoom();
    if (!box) {
      // A page opened straight into a fork gets here before it has been
      // laid out, when neither column has a width to measure yet.
      if (forkTrackTries++ < 60) window.requestAnimationFrame(forkTrack);
      return;
    }
    forkTrackTries = 0;
    FORKS.pinned = Math.round(box.width);
    root.setProperty('--chat-track', 'minmax(0px, calc(' + FORKS.pinned
      + 'px + var(--fork-w) + var(--gutter)))');
    root.setProperty('--canvas-track',
      'minmax(calc(' + CANVAS_MIN + 'px + 2 * var(--gutter)), 2fr)');
  } else if (!FORKS.reserve && FORKS.pinned) {
    FORKS.pinned = 0;
    root.removeProperty('--chat-track');
    root.removeProperty('--canvas-track');
  }
}

export { forkPx, stripVar, forkRoomFor, forkWholeRow, forkRoom };
