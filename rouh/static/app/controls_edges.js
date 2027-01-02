/* Rouh's page, the edges that are dragged: the sidebar's, and the one between the conversation
 * and the canvas.
 *
 * The one gesture, and the width each edge settles on. Out of app/controls.js, which puts the
 * kept widths back and hands each edge its handle. It makes only its own variables when it runs.
 */
import { $ } from 'app/helpers.js';
import { load, store } from 'app/settings.js';
import { FORKS } from 'app/chats.js';

// 240 rather than 200 since 20 September 2026. It was the head that needed
// it then, for the name, the four statuses and the switch on one row; since
// 23 September it is the foot, where the statuses sit beside the person's
// name with search and Gene therapy, and below 240 they stop fitting.
var SB_MIN = 240, SB_MAX = 400, SB_DEFAULT = 264;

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

export { SB_DEFAULT, dragEdge, SB_W, sbWidth, KEY_CHAT_W, CANVAS_MIN, CHAT_W, chatRoom, chatWidth, chatNow,
  chatRestore };
