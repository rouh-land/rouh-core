/* Rouh's page, where the navigation button stands: just above the text box, never on it.
 *
 * The box it stands on, the row the orb grows into in the open menu, and the measuring of both.
 * Out of app/controls.js, which asks for it whenever something moves (`queueFold`). It makes only
 * its own variables when it runs.
 */
import { $ } from 'app/helpers.js';
import { orbRowHeight } from 'app/orb.js';
import { queueFold } from 'app/controls.js';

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

export { FOLD_GAP, foldBox, menuRowTop, placeFold };
