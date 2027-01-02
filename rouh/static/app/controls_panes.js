/* Rouh's page, one pane at a time on a phone: the conversation or the canvas.
 *
 * Which of them is on the screen, the corner button that goes across, and the slide between them.
 * Out of app/controls.js, which wires the button. When it runs it makes only its own variables,
 * the pane this browser was left on among them.
 */
import { $ } from 'app/helpers.js';
import { load, store } from 'app/settings.js';
import { cardsSettle, cardsUncover, layerOpen } from 'app/cards.js';
import { cols } from 'app/controls.js';
import { panelsPaint } from 'app/controls_panels.js';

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

export { pane, narrow, paintPaneButton, applyPane, setPane, canvasCross, paneForCols };
