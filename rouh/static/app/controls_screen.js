/* Rouh's page, the screen as it is measured: how much of the window can be seen, and where.
 *
 * The width pinned, the height with and without a keyboard over it, and whether anything is being
 * typed in. Out of app/controls.js, which listens for every event that moves the window and puts
 * these numbers on the page. It does nothing when it runs.
 */
import { frameTyping } from 'app/controls.js';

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

export { pinTheViewport, screenHeight, typingHere, typingAnywhere, screenMetrics };
