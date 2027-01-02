/* Rouh's page, the sidebar: the navigation down the left, opened, closed and drawn.
 *
 * Its three sizes of window, its fold, the entry the open drawer has in the history, and where the
 * menu behind the person's own name goes. Out of app/controls.js, which keeps its state (`SB`,
 * `cols`) and wires its buttons and keys. It makes only its own variable when it runs.
 */
import { $, drawerLayout } from 'app/helpers.js';
import { store } from 'app/settings.js';
import { orbMenu } from 'app/orb.js';
import { rowsFollowSidebar } from 'app/runs.js';
import { addrTouch } from 'app/address.js';
import { KEY_COLS, cols, SB } from 'app/controls.js';
import { panelsPaint } from 'app/controls_panels.js';
import { growInput } from 'app/controls_box.js';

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

// The navigation is a drawer at every width since 12 October 2026
// (`drawerLayout`), so `wide`, the docked column a desk had until then, is
// never the answer now. Its branches here and in app/orb.js are kept behind
// that one switch rather than torn out.
function sbSize() {
  if (window.innerWidth <= 640) return 'mobile';
  if (drawerLayout()) return 'narrow';
  return 'wide';
}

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

export { sbSize, sbState, sbApply, sidebarDone, sbSet, sbResized, drawerUnwinding, drawerEntryTaken,
  drawerPopped, accountMenuPlace };
