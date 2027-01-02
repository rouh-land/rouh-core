/* Rouh's page, transcript (section 8 of what was one app.js).
 *
 * Imports app/orb.js first so that it runs after it, exactly where its
 * code ran in the one file: app.js says why that matters.
 *
 * What has a subject of its own is in a module beside this one, and the other modules of the page take its names from
 * here as they always did:
 *
 *   transcript_older.js      what was said before, read back as the reader nears the top
 *   transcript_links.js      a chat's link, a task's number and its address, drawn as their names
 *   transcript_acts.js       the row of buttons under a message
 *   transcript_again.js      an exchange asked again, and its versions
 *   transcript_replies.js    suggested replies
 *   transcript_stop.js       whether a turn is running, stopping it, and its end
 *   transcript_waiting.js    a message sent while an answer is being written
 *   transcript_mine.js       the arrows to the person's own messages
 *   transcript_tools.js      the calls of an answer, their cards and their questions
 */
import { clipWords } from 'app/orb.js';
import { shared } from 'app/shared.js';
import { $, browserTakes, chatsListOn, el, linkTo, now, scrollerUnsettled } from 'app/helpers.js';
import { cfg } from 'app/settings.js';
import { errorFold, notify, techLines } from 'app/notices.js';
import { S, send } from 'app/socket.js';
import { ADDR } from 'app/address.js';
import 'app/playback.js';
import { blocksUse, growMarkdown, mdGrowing } from 'app/cardblocks.js';
import { ANSWER_HELD, answerHeldGo, footnotes, goToAddress, renderBlock, resetCanvas, resetStreamCards } from 'app/cards.js';
import { growToLines, threadName } from 'app/runs.js';
import 'app/search.js';
import { CHATS, composerKey, forkBtnPaint, forkComeNow, forkKeys, forkMarksDraw, FORKS, keysHintPaint, sendKeys } from 'app/chats.js';
import { screenHeight } from 'app/controls.js';
import { chiefFolds, chiefFrom, chiefNode, chiefSent } from 'app/chief.js';
import { drawTurnFiles, isDrawn } from 'app/attachments.js';
import { liveClear, liveSay, stepsFit, stepsOver, stepsRead, stepsSaid, stepsUnsaid } from 'app/steps.js';
import { lineFor, onRecall, onRedo, recallDraw, routeDraw, traceDraw, traceMove } from 'app/turnline.js';
import { MINE, mineSoon, mineStop } from 'app/transcript_mine.js';
import { olderFrom, olderNear } from 'app/transcript_older.js';
import { chatRefs, linkMarks, linkMarksSoon, linkRefs, LINKS, linksAudit, nameFirst, outAudit, outMarks, taskRefs } from 'app/transcript_links.js';
import { actIcon, ACTS_OPEN, actsMoreShut, closeWhen, exchangeOf, fitActs, noteUnder } from 'app/transcript_acts.js';
import { askAgain, finishRetry, undoRetry } from 'app/transcript_again.js';
import { drawWaiting, firstWaiting } from 'app/transcript_waiting.js';
import { noteTurnSign, pickUpRunningTurn, showStop, STOP_SAID, turnIsRunning } from 'app/transcript_stop.js';
import { markChosenReply, REPLIES, repliesDraw } from 'app/transcript_replies.js';
import { storedTool } from 'app/transcript_tools.js';

/* ------------------------------------------------------------------ 8 */

var T = { assistant: null, partial: null, typed: null, typing: null, dots: null,
          // The exchange the turn now running is writing into, so the answer
          // being written can be told which question it answers the moment
          // it is built rather than only once it is stored. The turn's own
          // number goes with it: a bubble opened for the turn now running
          // must not be stamped with the exchange the last one was writing
          // into, which is how an answer ended up filed under the question
          // above it and a retry then took the wrong one off the screen.
          now: { turn: 0, root: 0 },
          // The turn whose answer was split by a message the person sent
          // while it was being written (`onSteerTaken`): the bubble after it
          // holds only what came after, so the finished answer, which is all
          // of it, must not be poured into that bubble whole (`onDone`).
          split: 0,
          // Whether the server has said what the conversation on screen
          // holds. Until it has, an empty transcript is one not read yet
          // rather than one with nothing in it.
          heard: false };

// Where the conversation is being drawn: the one on screen, or for the
// length of `drawTranscriptInto`, a card's copy of a chat beside it.
var HOST = { el: /** @type {HTMLElement|null} */ (null) };
function transcriptEl() { return HOST.el || $('transcript'); }

// Whether to keep following the bottom. It is a remembered decision, not
// something recalculated from the scroll position each time new text lands.
//
// The version this replaces asked "am I at the bottom?" *after* appending the
// new text. By then the new text had already made the box taller, so anything
// longer than the threshold looked like the reader had scrolled away, and
// following stopped in the middle of every reply of any length.
//
// Now only the reader changes it: scrolling up stops the following, and
// returning to the bottom starts it again.
shared.stick = true;

function atBottom(slack) {
  var t = transcriptEl();
  if (!t) return true;
  return t.scrollHeight - t.scrollTop - t.clientHeight <= (slack === undefined ? 4 : slack);
}

// When the conversation last folded away or came back (`sbApply`), and how
// long its column takes to get there: the grid's 260ms, and some to spare.
shared.foldMoved = 0;
var FOLD_SETTLES = 400;

/* Following the end, and what stops it.

   Petar, 8 October 2026 (fr_59873056b853): "after I type a message, the
   first tool use appears and activates the 'latest' button so the auto
   scroll stops working". This handler used to ask only how far the end was
   at each scroll event, and Safari sends scroll events nobody made. Its
   conversation's box gets shorter when the text box grows a line, and the
   event arrives before the ResizeObserver in controls.js has put the end
   back in view; and having been put back, it can be moved up again by the
   same forty pixels a moment later, by Safari itself. Either read as the
   reader scrolling away.

   So a scroll event that finds the end out of view stops the following
   only when it moved up, and only when the move is the reader's: it comes
   straight after their own wheel, finger, key or scrollbar (`readerHand`),
   or nothing in the conversation had just changed size, which is how a
   jump to something found on the page or to a link given the focus looks.
   Anything else is the conversation moving by itself, and while following
   is on the end is put back.

   Petar, 10 December 2026: "I load the page and scroll all the way down and
   then after a few seconds it jumps up and the latest button appears." Two
   holes let the conversation's own moves through as the reader's. A
   trackpad goes on sending wheel events for a second or two after the
   fingers leave it, and every one of them, downward too, counted as the
   reader reaching for the conversation; so a card drawn again in that time,
   which shrinks the conversation for an instant and lets the browser pull it
   up, read as the reader going up. Now only a reach that can move it up
   counts: a wheel turned up, a finger drawn down, a key, a press. And "nothing
   had just changed size" was asked before the browser had said what changed:
   it gives the scroll event first and the size change after it, in the same
   frame. Now anything drawn or loaded in the conversation counts as a change
   the moment it happens (`movedBySelf`), and a move up with no hand behind it
   is judged two frames later, once every size change has been told. */
var lastTop = 0;        // where the conversation was, as last seen or put
var fromEnd = 0;        // how far above its end that was
var unseen = false;     // it has been off the screen since it was last seen
var sizedAt = 0;        // when the box or something in it last changed size
var handAt = 0;         // when the reader last reached for it in a way that can move it up
var judging = 0;        // a move up with no hand behind it, waiting to be judged
var toldAt = 0;         // when the browser last told of a size change (`keepEnd`), as against a change drawn
var handHeld = false;   // a press on the scrollbar, not yet let go
var touchY = null;      // where a finger on it started
/* A finger on the conversation, or the glide it left: nothing in the page puts the conversation anywhere then,
   the end included (Petar, 22 December 2026, of a chat that shook at its end). What was owed is put once it
   rests. A glide is told by its scroll events, so it is over when none has come for a moment. */
var FINGER = { down: false, moved: false, last: 0, owed: false, timer: 0 };
var GLIDE_MS = 160;
var GLIDE_STOP_MS = 80;
function fingerMoves() { return FINGER.down || Date.now() - FINGER.last < GLIDE_MS; }
/** No finger is on the conversation any more, whatever was last heard of one. An iPhone can keep the end of a
    touch back until the next one, and a finger left behind like that held the end off for good: the chat opened
    next stayed where it was. So opening, sending and Latest say it, and so does a touch that starts anywhere
    else or the last finger lifting (controls.js). */
function fingerGone() { FINGER.down = false; FINGER.last = 0; }
/** The glide a flick left, ended where it is, for a move that must not fight it (Petar, 29 December 2026: "the
    screen keeps jumping because ... the inertia fights with the button press"). An iPhone's glide is the phone's
    own, and since iOS 27 it goes on over any place the page puts, two seconds of turning back and forth (seen in the
    iPhone Simulator; iOS 26 ends it by itself). A box that does not scroll ends it, so for a moment this is one
    (`.glide-over` in app.css). Whether it still glides cannot be asked: with a finger on the arrow the phone stops
    telling the page that it moves. So it is done after any scroll by finger, and shows nothing when all is at rest.
    @param {HTMLElement} t */
function glideOver(t) {
  fingerGone();
  placeLand();
  if (!FINGER.moved) return;
  FINGER.moved = false;
  handAt = 0;   // its last move, told after this, is not the reader leaving where they asked to go
  t.classList.add('glide-over');
  // Drawn once so at the least, which is when the phone is told, and a little over for a busy one.
  requestAnimationFrame(function () {
    window.setTimeout(function () { t.classList.remove('glide-over'); }, GLIDE_STOP_MS);
  });
}
function fingerRests() {
  clearTimeout(FINGER.timer);
  FINGER.timer = window.setTimeout(function () {
    if (fingerMoves()) { fingerRests(); return; }
    if (FINGER.owed) { FINGER.owed = false; keepEnd(); }
  }, GLIDE_MS + 20);
}
/** @param {TouchEvent} e */
function fingerOn(e) {
  if (e.type === 'touchstart') {
    FINGER.down = true;
    FINGER.moved = false;
    // What is pressed may be drawn again and gone before the finger lifts, and only it is told then.
    if (e.target) ['touchend', 'touchcancel'].forEach(function (kind) { e.target.addEventListener(kind, fingerOff, { once: true, passive: true }); });
    return;
  }
  if (e.type === 'touchmove') { FINGER.moved = true; return; }
}
/** @param {Event} e */
function fingerOff(e) {
  if (!FINGER.down || /** @type {TouchEvent} */ (e).touches.length) return;
  FINGER.down = false;
  FINGER.last = FINGER.moved ? Date.now() : 0;
  fingerRests();
}
/** Every touch of the page, wherever it is: a finger the conversation still believes in, and is not there.
    @param {TouchEvent} e */
function fingerSeen(e) {
  if (!FINGER.down) return;
  if (e.type === 'touchstart') {
    var t = transcriptEl();
    if (e.touches.length === 1 && t && !(e.target instanceof Node && t.contains(e.target))) { fingerGone(); fingerRests(); }
  } else fingerOff(e);
}

/* The line being read stays where it is (Petar, 27 December 2026: "when I open a chat and start reading or
   scrolling the chat jumps multiple times. Something loads or changes").

   What is above the reader goes on changing after they have scrolled up: a page of older messages, the cards that
   belong among them, a drawn page growing to its height a second later, a picture. Chrome keeps the line being
   read in place by itself while that happens, and Safari - every iPhone, and Rouh for Mac - never has: measured in
   its engine, the line went down by 1,200 pixels in five jumps after one page of older messages. Nothing here
   answered for it, and the earlier work on a chat that jumps (10, 18 and 22 December) was all about its end.

   So the conversation does it itself, the same in every browser (`overflow-anchor: none` in app.css keeps Chrome from
   doing it twice). While it is not following its end, the first thing whole on the screen is noted with how
   deep in the conversation it is (`placeNote`), at each scroll and after each change. When it is found deeper or
   less deep than that (`placeHold`: at each size change, each scroll, and once what was drawn above is in), the
   conversation moves by exactly the difference, before the change is painted.

   Not under a finger, or the glide it left: a place put then stops the glide or fights the finger. The difference is
   taken by drawing everything in it that much higher instead (`--held`, `.place-held` in app.css), which scrolls
   nothing, and it becomes a scroll once the finger rests. */
var READ = { kid: /** @type {Element | null} */ (null), chain: /** @type {{ el: Element, y: number }[]} */ ([]),
             at: 0, top: 0, tall: 0, held: 0 };
var READ_LINE = 72;   // what is read starts below this much of the top, which on a phone the chat's head covers

/** @param {Element | null} n */
function placeOk(n) {
  if (!n || !n.getClientRects().length || /** @type {HTMLElement} */ (n).offsetHeight < 1) return false;
  var how = getComputedStyle(n).position;
  return how !== 'sticky' && how !== 'absolute' && how !== 'fixed';
}

/** The line being read now, noted. @param {Element | null} [on] what was just pressed: it is what stays still */
function placeNote(on) {
  var t = transcriptEl();
  READ.chain = [];
  if (!t || HOST.el || shared.stick || scrollerUnsettled(t)) return;
  var box = t.getBoundingClientRect(), line = box.top + headClear(t), at = t.scrollTop;
  READ.at = at;
  READ.top = box.top;
  READ.tall = box.height;
  /** @type {Element | null} */
  var pick = on && t.contains(on) && on !== t ? on : null;
  if (!pick) {
    var kid = READ.kid && READ.kid.parentNode === t ? READ.kid : t.firstElementChild;
    for (var back = kid && kid.previousElementSibling; back; back = back.previousElementSibling) {
      var r = back.getBoundingClientRect();
      if (r.height && r.bottom <= line) break;
      if (r.height) kid = back;
    }
    while (kid && (kid.getBoundingClientRect().bottom <= line || !placeOk(kid))) kid = kid.nextElementSibling;
    READ.kid = kid;
    pick = kid;
    // Into it, while it began above the line: a long answer is read from its middle, and what grew may be over that.
    for (var deep = 0; pick && deep < 8 && pick.getBoundingClientRect().top < line; deep++) {
      var in_ = pick.firstElementChild;
      while (in_ && (in_.getBoundingClientRect().bottom <= line || !placeOk(in_))) in_ = in_.nextElementSibling;
      if (!in_) break;
      pick = in_;
    }
    // Still something across the line, a drawn page say, which can change its own height: what comes right after it is
    // what stays still, as long as that is on the screen.
    if (pick && pick.getBoundingClientRect().top < line) {
      for (var up = /** @type {Element | null} */ (pick); up && up !== t; up = up.parentElement) {
        var after = up.nextElementSibling;
        while (after && !placeOk(after)) after = after.nextElementSibling;
        if (!after) continue;
        if (after.getBoundingClientRect().top < box.bottom - 40) pick = after;
        break;
      }
    }
  }
  // With what holds it and what comes after it, for when it is drawn again and gone.
  for (var n = pick; n && n !== t; n = n.parentElement) READ.chain.push({ el: n, y: n.getBoundingClientRect().top - box.top + at });
  var next = READ.kid && READ.kid.nextElementSibling;
  if (next && placeOk(next)) READ.chain.push({ el: next, y: next.getBoundingClientRect().top - box.top + at });
}

/** What is left on the screen of the line being read, or null. */
function placeLeft() {
  var t = transcriptEl();
  return (t && READ.chain.filter(function (c) { return t.contains(c.el) && c.el.getClientRects().length > 0; })[0]) || null;
}

/** How much deeper in the conversation the line being read is than it was noted; 0 when nothing of it is left. */
function placeMoved() {
  var t = transcriptEl(), c = placeLeft();
  return t && c ? c.el.getBoundingClientRect().top - t.getBoundingClientRect().top + t.scrollTop - c.y : 0;
}

/** What was held back from the scroll while a finger moved, scrolled now: nothing on the screen moves. */
function placeLand() {
  var t = transcriptEl();
  if (!t || !READ.held) return;
  var by = READ.held;
  READ.held = 0;
  t.classList.remove('place-held');
  t.style.removeProperty('--held');
  t.scrollTop += by;
  lastTop = t.scrollTop;
  // As deep as it really is again, so what was held back is not taken for something new.
  READ.at += by;
  READ.chain.forEach(function (c) { c.y += by; });
}

/** The line being read, back where it was on the screen if anything moved it. */
function placeHold() {
  var t = transcriptEl();
  if (!t || HOST.el) return;
  if (shared.stick) { READ.chain = []; return; }
  if (scrollerUnsettled(t)) return;
  var moving = fingerMoves();
  // At rest, or come to the end, past which there is only the room it was drawn out of.
  var foot = READ.held && t.lastElementChild ? t.lastElementChild.getBoundingClientRect().bottom : Infinity;
  if (!moving || foot < t.getBoundingClientRect().bottom) placeLand();
  var extra = 0, box = t.getBoundingClientRect(), down = box.top - READ.top;
  // Something came in over the conversation and took its room from the top: the words stay where they are all the same.
  if (READ.chain.length && Math.abs(down) >= 1 && Math.abs(box.height - READ.tall + down) < 2) extra = down;
  var by = placeMoved() + extra;
  if (Math.abs(by) >= 1) {
    if (moving) {
      READ.held += by;
      t.style.setProperty('--held', -READ.held + 'px');
      t.classList.add('place-held');
      FINGER.owed = true;
    } else t.scrollTop += by;
    lastTop = t.scrollTop;
  }
  placeNote();
}
var HAND_MS = 600;
var SIZE_MS = 300;

function onTranscriptScroll() {
  var t = transcriptEl();
  if (!t) return;
  // Back on the screen with the place it had dropped: that is not the
  // reader going up to the top, and it is put back first (`keepEnd`).
  if (unseen) { keepEnd(); return; }
  // An arrow's own move to one of the person's messages (`mineGlide`): neither the reader's hand nor
  // the end of the conversation reached.
  if (MINE.on) {
    lastTop = t.scrollTop;
    fromEnd = t.scrollHeight - t.scrollTop - t.clientHeight;
    updateJump();
    olderNear();
    return;
  }
  // Still gliding from the finger that let it go: each move of it says so.
  if (!FINGER.down && FINGER.last && Date.now() - FINGER.last < GLIDE_MS) { FINGER.last = Date.now(); fingerRests(); }
  var up = t.scrollTop < lastTop - 1;
  lastTop = t.scrollTop;
  // Nobody scrolls a conversation that is folded away or still unfolding,
  // so a scroll then is the fold's and not the reader's. The column narrows
  // to nothing and widens again, the words wrap and unwrap, and the box
  // moves by itself: on 23 September 2026 a chat about a task that was
  // folded away jumped from its end to its top the instant it began to open
  // again, which read as the reader scrolling up, and "↓ Latest" was over
  // the empty chat that Start chat on the task's page had just opened.
  var app = t.closest('.app');
  if (app && app.classList.contains('no-chat')) return;
  if (Date.now() - shared.foldMoved < FOLD_SETTLES) return;
  var now = Date.now();
  var byHand = handHeld || now - handAt < HAND_MS;
  // A little slack, because "all the way down" by hand is rarely exact, and
  // a smooth scroll can stop a pixel short. Less of it going up: the first
  // small move of somebody going up to read was taken for the end, and the
  // next thing that loaded put them back there.
  if (atBottom(up && byHand ? 12 : 28)) shared.stick = true;
  else if (up && byHand) shared.stick = false;
  else if (up && shared.stick && now - sizedAt > SIZE_MS) {
    // Left where it went until it is judged: `updateJump` would put a chat that is following back at its end.
    judgeLater(now);
    return;
  }
  else if (shared.stick) keepEnd();
  placeHold();
  if (t.clientHeight) fromEnd = t.scrollHeight - t.scrollTop - t.clientHeight;
  updateJump();
  olderNear();
}

/* A move up that no hand made and that nothing changing size explains yet:
   a jump to something found on the page, or to a link given the focus, which
   stops the following; or the conversation moving by itself, whose size
   change the browser tells only after the scroll. Two frames on, every size
   change of the frame it moved in has been told (`keepEnd` marks them), and
   it is judged then. Only by what the browser told: something drawn after
   the move, as what comes into view draws itself, is not why it moved.
   @param {number} at */
function judgeLater(at) {
  var mine = ++judging;
  requestAnimationFrame(function () {
    requestAnimationFrame(function () {
      if (mine !== judging || !shared.stick) return;
      var t = transcriptEl();
      if (!t) return;
      if (toldAt >= at || atBottom(28)) { keepEnd(); return; }
      shared.stick = false;
      placeNote();
      if (t.clientHeight) fromEnd = t.scrollHeight - t.scrollTop - t.clientHeight;
      updateJump();
      olderNear();
    });
  });
}

/** Something in the conversation was drawn, changed or loaded: the conversation moving by itself, not the
    reader (controls.js watches for it). */
/** @param {MutationRecord[] | Event} [what] */
function movedBySelf(what) {
  // A tooltip held aside under the mouse (press.js) changes nothing that is laid out.
  if (Array.isArray(what) && what.every(function (r) { return r.type === 'attributes' && (r.attributeName === 'title' || r.attributeName === 'aria-label'); })) return;
  sizedAt = Date.now();
}

/* The reader reaching for the conversation. A wheel or a trackpad turned
   up, or a finger drawn down the screen, stops the following at once,
   rather than at the scroll event the move makes, because a reply being
   written puts the end back in view with every word and can win that race
   with a slow hand. A key or a press on the scrollbar marks the scroll it
   makes as the reader's. */
function readerHand(e) {
  var t = transcriptEl();
  if (!t) return;
  var kind = e.type;
  if (kind === 'pointerup' || kind === 'pointercancel') {
    if (handHeld) { handHeld = false; handAt = Date.now(); }
    return;
  }
  mineStop();
  // Only a reach that can move the conversation up marks it as the reader's: a wheel still
  // coasting down after the fingers left the trackpad is not one (Petar, 10 December 2026).
  if (kind === 'pointerdown') {
    // A tap moves nothing up: a finger or a pencil that does says so as it moves (below).
    if (e.pointerType === 'mouse') handAt = Date.now();
    // On the scroller itself rather than on anything in it: its scrollbar.
    if (e.target === t && e.pointerType === 'mouse') handHeld = true;
    // What is pressed stays where it is, whatever the press opens or closes over it.
    var on = !shared.stick && e.target && e.target.closest ? e.target.closest('button, summary, a, [role="button"]') : null;
    if (on) { placeHold(); placeNote(on); }
    return;
  }
  if (kind === 'keydown') { handAt = Date.now(); return; }
  if (kind === 'touchstart') {
    touchY = e.touches.length === 1 ? e.touches[0].clientY : null;
    return;
  }
  if (kind === 'wheel' ? e.deltaY >= 0 || Math.abs(e.deltaX) > -e.deltaY
    : touchY == null || e.touches.length !== 1 || e.touches[0].clientY - touchY < 6) return;
  handAt = Date.now();
  if (t.scrollTop <= 0 || !shared.stick) return;
  // A box of its own in the conversation that still has room to go up, a
  // command's output or a long code block, takes the move, and the
  // conversation stays where it is.
  for (var n = e.target; n && n !== t && n.nodeType === 1; n = n.parentNode) {
    if (n.scrollTop > 0 && n.scrollHeight > n.clientHeight) return;
  }
  shared.stick = false;
  placeNote();
  updateJump();
}

function scrollDown(force) {
  if (force) { shared.stick = true; fingerGone(); }
  keepEnd();
  updateJump();
}

// The end back in view while following is on, and wherever the
// conversation is now remembered as where it was. Called whenever the box
// or anything in it changes size (controls.js), because a conversation
// that gets shorter moves up by itself, and Safari sends no scroll event
// for that: without it the next event it does send compares against a
// place the conversation has left, and reads as going up.
//
// Off the screen - behind the canvas on a phone, folded away at a desk - the
// box has no layout and no scroll, and the browser drops where it was. So
// nothing is measured then, and when it is back it goes to its end if it was
// following and otherwise to the place the reader left it, measured from the
// end, because whatever arrived meanwhile above or below is not the reader
// moving. Read as a scroll of 0, that place was the very top of the history.
//
// And while it is not following, the line being read stays where it is
// (`placeHold`), whatever changed above it.
function keepEnd() {
  var t = transcriptEl();
  if (!t) return;
  sizedAt = toldAt = Date.now();
  // Nor while it has no height of its own yet (`scrollerUnsettled`): a place
  // put then is cut to the top, and the next measure takes the top for it.
  if (scrollerUnsettled(t)) { unseen = true; return; }
  if (shared.stick) {
    if (fingerMoves()) FINGER.owed = true;
    else { placeLand(); t.scrollTop = t.scrollHeight; }
  } else if (unseen) {
    placeLand();
    t.scrollTop = placeLeft() ? READ.at + placeMoved() : t.scrollHeight - t.clientHeight - fromEnd;
    placeNote();
  } else placeHold();
  unseen = false;
  lastTop = t.scrollTop;
  fromEnd = t.scrollHeight - t.scrollTop - t.clientHeight;
  updateJump();
}

/** How far down the conversation's own box its first line in view stands, under the head. @param {HTMLElement} t */
function headClear(t) {
  return Math.max(READ_LINE, (parseFloat(getComputedStyle(t).paddingTop) || 0));
}

/* A conversation put back on the screen as it was kept (`forkResume` in
   app/chats.js): following its end if it was, and otherwise exactly as far
   above its end as the reader had left it. Put as soon as the box has a
   height of its own, which can be a moment after it is back
   (`scrollerUnsettled`); until then nothing reads its top as the reader's. */
/** @param {number} above @param {boolean} follow */
function putBack(above, follow) {
  shared.stick = !!follow;
  fingerGone();
  READ.chain = [];
  fromEnd = Math.max(0, above || 0);
  unseen = true;
  keepEnd();
}

// The place `putBack` is still waiting to put, put now if the box can take it.
function putBackNow() {
  if (unseen) keepEnd();
}

/** What an empty conversation says: to speak or type, or only to type while there is no
    ElevenLabs key, so nobody presses a microphone that hears nothing (task 98, gap G13). */
function emptyWords() {
  return S.voiceKey ? 'Say something, or type below.' : 'Type a message below.';
}

// Something is about to be drawn in the conversation, so it is not empty
// any more, and the line that said so goes.
function dropEmpty() {
  // A card beside the conversation being drawn is not the conversation.
  if (HOST.el) return;
  var e = $('transcriptEmpty');
  if (e) e.remove();
  // And the quiet lines standing in for a chat on its way (`quickOpening`), however it then arrives: the
  // answer to the press, or a socket opened again that brings the chat with it.
  var t = transcriptEl(), coming = t ? t.querySelector(':scope > .transcript-opening') : null;
  if (coming) coming.remove();
}

/* What somebody said, in a bubble.

   A message is a block list with one text block in it, so the words go
   through the same renderer a card's text block goes through. Markdown is
   not a path of its own any more: it is what a text block holds, and it is
   drawn wherever a text block is drawn.

   The words themselves are kept on the node (`__raw`). Read back out of the
   rendered markup they would come back as the text of the markup and not as
   what was written, and a turn is re-rendered more than once - a streamed
   answer settles on its final text, and a sentence said in pieces grows. */
function drawWords(node, text) {
  if (!node) return;
  var words = text == null ? '' : String(text);
  node.__raw = words;
  node.__grows = null;
  node.classList.toggle('wordless', !words.trim());
  node.textContent = '';
  var block = null;
  var by = node.closest && node.closest('.turn');
  try { block = renderBlock(/** @type {any} */ ({ block: 'text', text: words, own: !!by && by.classList.contains('user') })); } catch (err) { block = null; }
  if (block) { node.appendChild(block); node.classList.add('rendered'); }
  else { node.textContent = words; node.classList.remove('rendered'); }
  // Over the whole message and not only this piece of it: an answer written
  // either side of a tool has its numbers above the tool and its list below.
  footnotes((node.closest && node.closest('.turn')) || node);
  // Rouh's answers name tasks by their number; the person's own words are
  // left as they typed them.
  var turn = node.closest && node.closest('.turn');
  if (!turn || !turn.classList.contains('user')) taskRefs(node);
  // A chat's link, pasted or written, by its name (`chatRefs`), in either's words.
  chatRefs(node);
  // And a task's address, the same way (`linkRefs`).
  linkRefs(node);
}

function chatRefLink(chat) {
  var a = /** @type {HTMLAnchorElement} */ (el('a', 'task-ref chat-ref'));
  var addr = '/chat/' + encodeURIComponent(chat.id);
  linkTo(a, addr);
  var name = threadName(chat) || 'A chat';
  a.title = 'The chat ' + name;
  var mark = el('span', 'task-ref-icon');
  mark.setAttribute('aria-hidden', 'true');
  mark.appendChild(RouhMenu.svg('chat'));
  a.appendChild(mark);
  a.appendChild(el('span', 'task-ref-name', name));
  a.addEventListener('click', function (e) {
    if (browserTakes(e)) return;
    e.preventDefault();
    goToAddress(addr);
  });
  return a;
}

/* The same words while they are still being written, formatted from the first one on (`growMarkdown`). What is
   named in them - a task, a chat, an address - is looked for in the blocks that changed, but never at the very
   end, where a number or an address may not be whole yet (`stillTyped`). `segWhole` draws them for good. */
/** @param {any} seg @param {string} words */
function drawGrowing(seg, words) {
  seg.classList.add('rendered');
  growMarkdown(seg, words).forEach(function (block) {
    taskRefs(block);
    chatRefs(block);
    linkRefs(block);
  });
}

/** Whether what ends at `end` of this text is the last thing written so far in words still arriving.
 * @param {Node} text @param {number} end */
function stillTyped(text, end) {
  var up = text.parentElement, seg = /** @type {any} */ (up && up.closest('.turn-body'));
  if (!seg || !seg.__grows || (text.nodeValue || '').slice(end).trim()) return false;
  var walk = document.createTreeWalker(seg, NodeFilter.SHOW_TEXT, null);
  walk.currentNode = text;
  for (var next; (next = walk.nextNode());) if ((next.nodeValue || '').trim()) return false;
  return true;
}

/** A piece that something came after, or that was stopped, as it is drawn: a mark it was cut off in the middle of
 * stays closed, unless that would take a word away. @param {string} words */
function cutShort(words) {
  var neat = mdGrowing(words), said = /[^\p{L}\p{N}]+/gu;
  return neat.replace(said, '') === words.replace(said, '') ? neat : words;
}

/** Words that are over, whatever ended them - a step, a card, a message of the person's read in the middle, a stop:
 * drawn whole, once. @param {any} seg */
function segWhole(seg) {
  if (!seg || !seg.__grows || !seg.isConnected) return;
  // A line held back stays known to it: it is still to be settled (`onPlan`).
  var all = seg.__raw;
  drawWords(seg, cutShort(heldBack(seg)));
  seg.__raw = all;
}

/** The words being written now are over, and the next go into a piece of their own. @param {any} a */
function segOver(a) {
  deltasNow();
  var seg = a.seg;
  a.seg = null;
  if (seg && a.caret.parentNode) a.caret.remove();
  segWhole(seg);
}

// The words a bubble holds, as they were written.
function wordsOf(node) {
  if (!node) return '';
  return node.__raw != null ? node.__raw : (node.textContent || '');
}

/** @param {{title: string, number: string, url: string, icon: string, img: string}} info
    @param {() => void} [go] what a press does, when it is more than opening the task */
function refLink(info, go) {
  var a = /** @type {HTMLAnchorElement} */ (el('a', 'task-ref'));
  linkTo(a, info.url);
  a.title = info.title + ' (' + info.number + ')';
  var mark = el('span', 'task-ref-icon');
  mark.setAttribute('aria-hidden', 'true');
  if (info.img) {
    var img = /** @type {HTMLImageElement} */ (el('img'));
    img.src = info.img;
    img.alt = '';
    mark.appendChild(img);
  } else {
    mark.textContent = info.icon || '';
  }
  a.appendChild(el('span', 'task-ref-num', info.number));
  if (mark.firstChild) a.appendChild(mark);
  a.appendChild(el('span', 'task-ref-name', info.title));
  a.addEventListener('click', function (e) {
    if (browserTakes(e)) return;
    e.preventDefault();
    if (go) go();
    else goToAddress(info.url);
  });
  return a;
}

/** @param {HTMLAnchorElement} a @param {{title: string, number: string, place: string}} info */
function linkPlace(a, info) {
  if (!info.place || a.querySelector('.task-ref-place')) return;
  var sep = el('span', 'task-ref-sep', '\u203a');
  sep.setAttribute('aria-hidden', 'true');
  a.append(' ', sep, ' ', el('span', 'task-ref-place', info.place));
  a.title = info.title + ' (' + info.number + '), at ' + info.place;
}

/** @param {HTMLAnchorElement} a @param {{title: string, number: string, icon: string, img: string}} info @param {string} words */
function linkMark(a, info, words) {
  a.dataset.marked = info.number || 'task';
  a.dataset.about = info.title + ' (' + info.number + ')';
  // A card's button and a line of the chat's list of links keep their own look.
  var plain = !a.closest('.b-link') && !a.classList.contains('hd-link');
  if (plain) a.classList.add('task-ref');
  var made = refLink(Object.assign({}, info, { url: a.getAttribute('href') || '' }));
  var num = made.querySelector('.task-ref-num'), icon = made.querySelector('.task-ref-icon');
  var said = info.number ? words.replace(/^(?:the\s+)?(?:sub-?(?:task|item)|task|item|step)\s+/i, '') : '';
  // Its words are only its number, "197-09" or "step 197-21": the name says the rest, as for a number in an answer.
  if (plain && said && said === info.number) { a.replaceChildren(...made.childNodes); return; }
  // Its words begin with its number, "197-09, Every place": the icon goes after it, as everywhere.
  var first = a.firstChild, led = first && first.nodeType === 3 && info.number
    ? (first.nodeValue || '').replace(new RegExp('^\\s*(?:(?:sub-?(?:task|item)|task|item|step)\\s+)?' + info.number + '(?![\\w-])[\\s,:.]*', 'i'), '') : '';
  if (plain && first && led && led !== first.nodeValue) { first.nodeValue = led; words = led; }
  // Said once: a number or an icon its own words have already is not put in front of them again.
  var has = !!info.number && new RegExp('(?:^|[^\\w-])' + info.number + '(?![\\w-])').test(words);
  if (plain && nameFirst(a, info, words)) {
    var sep = el('span', 'task-ref-sep', ' \u203a ');
    sep.setAttribute('aria-hidden', 'true');
    a.prepend(el('span', 'task-ref-in', info.title), sep);
  }
  if (icon && !(info.icon && words.indexOf(info.icon) === 0)) a.prepend(icon);
  if (num && info.number && !has) a.prepend(num);
}

blocksUse({ linked: linkMarksSoon });

outMarks();

/** @type {any} */ (window).RouhLinks = { audit: function () { return linksAudit().concat(outAudit()); } };

/** @param {import('./protocol').FromServer<'link_refs'>} m */
function onLinkRefs(m) {
  var got = {};
  (m.links || []).forEach(function (one) { got[one.asked] = one; });
  (m.asked || []).forEach(function (ask) {
    delete LINKS.asked[ask];
    if (!got[ask]) { if (!LINKS.known[ask]) LINKS.none[ask] = true; return; }
    LINKS.known[ask] = got[ask];
    if (!got[ask].place) return;
    // Drawn already with the task's name: the place its page was read for goes after it.
    document.querySelectorAll('a.task-ref[data-address]').forEach(function (a) {
      var h = /** @type {HTMLAnchorElement} */ (a);
      if (h.dataset.address === ask) linkPlace(h, got[ask]);
    });
  });
  var roots = LINKS.waiting;
  LINKS.waiting = [];
  roots.forEach(function (r) { if (r.isConnected) linkRefs(r); });
  linkMarks();
}

//: Which try of each exchange is live, and how many there are. Keyed by the
//: exchange's number. An exchange asked once is not in here at all.
shared.VERSIONS = {};

//: The retry happening this instant: which exchange, where its answer is to
//: be drawn, and the answer that was taken off the screen to make room. The
//: old one goes back if the new one never arrives, so a retry that is
//: cancelled or that fails leaves the conversation as it found it.
shared.RETRY = null;

/* What each small button under a message does, in plain words, while it is new to this person (review 50,
   problem 331): said on the card holding the button opens (press.js, `RouhAbout`). */
var ACT_FIRST = /** @type {Record<string, string>} */ ({
  retry: 'Asks the same again, for a new answer.',
  copy: 'Copies the words, to paste them somewhere else.',
  edit: 'Puts your message back in the box to change it, then asks again.',
  when: 'Shows the day and time this was written.',
  say: 'Rouh reads this answer out loud.',
  plain: 'Rouh says the same again in simpler words.'
});

function actBtn(kind, said) {
  var b = el('button', 'act act-' + kind);
  b.type = 'button';
  b.title = said;
  b.setAttribute('aria-label', said);
  if (ACT_FIRST[kind]) {
    b.dataset.first = 'act-' + kind;
    b.dataset.firstName = said;
    b.dataset.firstTip = ACT_FIRST[kind];
  }
  b.appendChild(actIcon(kind));
  return b;
}

// A tick on the icon itself for a moment, then back to the copy icon. The
// button says what happened where the press happened, rather than in a
// notice at the other end of the screen.
function copied(b, said) {
  clearTimeout(b.__copiedFor);
  // What the button says when it is not saying "copied", remembered once. A
  // second press inside the moment would otherwise read the tick's own words
  // back and the button would say "Copied" for ever.
  if (b.__said == null) b.__said = b.getAttribute('aria-label');
  b.classList.add('copied');
  b.title = said || 'Copied';
  b.setAttribute('aria-label', said || 'Copied');
  b.__copiedFor = setTimeout(function () {
    b.classList.remove('copied');
    b.title = b.__said;
    b.setAttribute('aria-label', b.__said);
  }, 1600);
}

document.addEventListener('pointerdown', function (e) {
  var t = /** @type {Node} */ (e.target);
  if (ACTS_OPEN && !ACTS_OPEN.menu.contains(t) && !ACTS_OPEN.more.contains(t)) actsMoreShut();
}, true);
document.addEventListener('scroll', function (e) {
  if (ACTS_OPEN && e.target !== ACTS_OPEN.menu) actsMoreShut();
}, true);
window.addEventListener('keydown', function (e) {
  if (!ACTS_OPEN) return;
  if (e.key === 'Escape') {
    e.preventDefault(); e.stopPropagation();
    actsMoreShut(true);
  } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    var all = Array.from(ACTS_OPEN.menu.querySelectorAll('.acts-menu-row:not(:disabled)'));
    var at = all.indexOf(/** @type {Element} */ (document.activeElement));
    /** @type {HTMLElement} */ (all[(at + (e.key === 'ArrowDown' ? 1 : all.length - 1)) % all.length]).focus();
  }
}, true);
// A button out of sight on the row, reached with Tab: More stands for it.
document.addEventListener('focusin', function (e) {
  var b = /** @type {HTMLElement} */ (e.target), row = b.parentElement;
  if (!row || !row.classList.contains('is-over') || b.classList.contains('act-more')) return;
  if (b.getBoundingClientRect().top < row.getBoundingClientRect().bottom - 4) return;
  var more = /** @type {HTMLElement | null} */ (row.querySelector(':scope > .act-more'));
  if (more) more.focus({ preventScroll: true });
});

/* Read answers aloud: the one setting for every answer (Voice replies, `setVoice` in app/controls.js), as a
   small switch beside Stop, on an answer whose Read this aloud was pressed (Petar, 22 December 2026: "If I turn
   the toggle switch it stays on. But this switch appears only if we pressed the read aloud once"). It presses
   the setting's own button, so the press is the one a browser waits for before it will play sound, and every
   copy of it is repainted from the setting when it changes (`rouh:voice-replies`). */
function speakAllOn() {
  var b = $('voiceBtn');
  return !!b && b.getAttribute('aria-pressed') === 'true';
}

/** @param {HTMLElement} b @param {boolean} on */
function speakAllSays(b, on) {
  b.setAttribute('aria-checked', on ? 'true' : 'false');
  var said = 'Read every answer aloud: ' + (on ? 'on' : 'off');
  if (b.dataset.tip !== undefined) b.dataset.tip = said; else b.title = said;
}

function speakAllBtn() {
  var b = el('button', 'act act-sayall');
  b.type = 'button';
  b.setAttribute('role', 'switch');
  b.setAttribute('aria-label', 'Read every answer aloud');
  b.dataset.first = 'act-sayall';
  b.dataset.firstName = 'Read every answer aloud';
  b.dataset.firstTip = 'On, Rouh reads every answer out loud as it arrives, in every chat. The same switch is in Chat Settings.';
  b.appendChild(el('span', 'act-sw'));
  speakAllSays(b, speakAllOn());
  b.addEventListener('click', function () {
    var v = $('voiceBtn');
    if (v) v.click();
  });
  return b;
}

/** Every copy of the switch, after the setting changed. @param {boolean} on */
function speakAllPaint(on) {
  var all = document.querySelectorAll('.act-sayall');
  for (var i = 0; i < all.length; i++) speakAllSays(/** @type {HTMLElement} */ (all[i]), on);
}
window.addEventListener('rouh:voice-replies', function (e) {
  speakAllPaint(!!(/** @type {CustomEvent} */ (e).detail));
});

document.addEventListener('click', function (ev) {
  var t = /** @type {Element|null} */ (ev.target);
  if (t && t.closest && (t.closest('.act-when') || t.closest('.turn-when'))) return;
  closeWhen(null);
});

onRedo(function (turn, tier) { return askAgain(turn, null, tier); });

/* ---------- editing a message in place --------------------------------

   The bubble becomes the box at the foot of the chat, with the same words
   in it: the text on top, and on the line under it Fork and Send, the
   main box's own two buttons, in the place they have there. Petar, 26 September
   2026 (fr_16b9bf1db8db): "When I edit a message I should have a fork and
   submit buttons the same as in my main input". They are copies of those
   two, lit by the same rule (`forkBtnPaint`), so the two boxes cannot
   drift apart.

   Send asks the new words in place of the old ones (`askAgain`). Fork asks
   them in a fork that comes off just above this message, as the chat stood
   when it was first asked (`rouh/forks.py`), and this message and its
   answer stay as they were. The keys are the main box's too: Enter sends,
   Shift+Enter is a new line, Cmd+Enter (Ctrl+Enter off a Mac, or either
   with Shift) forks rather than sends (`composerKey`), and Escape cancels, which is also a button, because this
   is used with a thumb as much as with a keyboard. */
function editTurn(turn, words) {
  if (turn.__editing) { turn.__editing.focus(); return; }
  var body = turn.querySelector(':scope > .turn-body');
  if (!body) return;
  var was = wordsOf(body);
  var box = el('div', 'turn-edit composer-box');
  var area = el('textarea', 'composer-input turn-edit-box');
  area.value = words != null ? words : was;
  area.rows = 1;
  area.setAttribute('enterkeyhint', 'enter');
  area.setAttribute('aria-label', 'Edit this message and ask again');
  var row = el('div', 'turn-edit-acts');
  var cancel = el('button', 'ctl small', 'Cancel');
  cancel.type = 'button';
  cancel.title = 'Keep the message as it was (Esc)';
  var fork = likeComposer('forkBtn', 'Send the edited message as a sub-chat');
  fork.title = 'New sub-chat from here: ask this in a sub-chat to the right, from just above this message,'
    + ' and keep this chat as it is (' + forkKeys() + ')';
  var sendIt = likeComposer('sendBtn', 'Send the edited message');
  sendIt.title = 'Send: ask this here, in place of what was asked (' + sendKeys() + ')';
  row.appendChild(cancel);
  row.appendChild(fork);
  row.appendChild(sendIt);
  box.appendChild(area);
  box.appendChild(row);

  function close() {
    turn.__editing = null;
    turn.__editClose = null;
    box.remove();
    body.hidden = false;
    turn.classList.remove('editing');
  }
  function commit() {
    var text = area.value.trim();
    if (!text) { area.focus(); return; }
    // Sent as it was, it is asked again with the same words, never closed with nothing happening.
    if (askAgain(turn, text === was.trim() ? null : text)) close();
    else area.focus();
  }
  function forkIt() {
    // The keys can be pressed where Fork is not drawn, and a press that
    // does nothing has to say why, as it does in the main box.
    if (fork.hidden) {
      notify('This is the first message in this chat, so there is nothing above it to fork'
        + ' from. Send it to ask it again here.', { tone: 'warning' });
      area.focus();
      return;
    }
    if (forkFromEdit(turn, area.value.trim())) close();
    else area.focus();
  }
  function grow() {
    growToLines(area, Math.round(screenHeight() * 0.45) - row.offsetHeight);
  }
  cancel.addEventListener('click', close);
  fork.addEventListener('click', forkIt);
  sendIt.addEventListener('click', commit);
  area.addEventListener('input', function () { grow(); forkBtnPaint(); });
  area.addEventListener('keydown', function (e) {
    if (e.isComposing) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
    else {
      // Enter asks it again here, Shift+Enter is a new line, and Cmd+Enter
      // (Ctrl+Enter off a Mac) asks it in a fork, as in the main box.
      var does = composerKey(e);
      if (does) e.preventDefault();
      if (does === 'fork') forkIt();
      else if (does === 'send') commit();
    }
  });
  // A press on the box around the words, the line under them included, puts
  // the cursor back in them, as it does in the main box.
  box.addEventListener('mousedown', function (e) {
    var t = /** @type {HTMLElement} */ (e.target);
    if (t.closest && t.closest('button, textarea')) return;
    e.preventDefault();
    area.focus();
  });

  body.hidden = true;
  turn.classList.add('editing');
  turn.insertBefore(box, body.nextSibling);
  turn.__editing = area;
  // The words it was opened with, and how it is closed, for a press that asks
  // this exchange again from somewhere else while it is open (`askAgain`).
  turn.__editWas = was.trim();
  turn.__editClose = close;
  turn.__editFork = fork;
  turn.__editSend = sendIt;
  forkBtnPaint();
  grow();
  area.focus();
  area.setSelectionRange(area.value.length, area.value.length);
}

// One of the main box's buttons, for the box a message is edited in: the
// same element, icon, word and look, with nothing of the original's that
// belongs to it alone - its id, and Send being the main form's submit.
function likeComposer(id, label) {
  var b = $(id).cloneNode(true);
  b.removeAttribute('id');
  b.type = 'button';
  b.hidden = false;
  b.disabled = false;
  b.setAttribute('aria-label', label);
  return b;
}

/* Fork, on the box a message is edited in: the new words asked in a fork
   of this chat that comes off just above the message (`fork_and_ask` in
   rouh/runtime.py, which also carries the files it was asked with). Says
   whether it went, so the box stays open with the words in it when it did
   not. The fork opens to the right and draws what was asked, as a fork
   from the main box does (`forkTypedArrived`). */
function forkFromEdit(turn, text) {
  var root = exchangeOf(turn);
  if (!text) return false;
  if (!root) {
    notify('That message cannot be forked from yet - it has not been stored.', { tone: 'warning' });
    return false;
  }
  if (S.busy) {
    notify('Rouh is still answering. Stop it first, then fork.', { tone: 'warning' });
    return false;
  }
  var carried = shared.forkOptions(String(CHATS.active || ''));
  if (!send(carried ? { type: 'fork', from: CHATS.active, text: text, root: root, options: carried }
    : { type: 'fork', from: CHATS.active, text: text, root: root })) {
    notify('Not connected, so nothing was forked.', { tone: 'error' });
    return false;
  }
  // Drawn in the fork once it is open, with the files the message was
  // asked with, which are kept under this chat and go with the new words.
  var here = CHATS.active;
  var files = (turn.__files || []).map(function (f) {
    return Object.assign({}, f, { session_id: f.session_id || here });
  });
  FORKS.typed = { from: here, text: text, files: files };
  setBusy(true);
  forkComeNow({ text: text });
  return true;
}

/* `before` is where the turn goes when it is not simply the next thing said:
   history being drawn again in the place it already had, and the answer to
   an exchange being answered again, which belongs where the old answer was
   and not at the bottom of the conversation. */
function newTurn(who, cls, before) {
  dropEmpty();
  var turn = el('div', 'turn ' + cls);
  turn.appendChild(el('div', 'turn-who', who));
  var body = el('div', 'turn-body');
  turn.appendChild(body);
  var t = transcriptEl();
  if (before && before.parentNode === t) { t.insertBefore(turn, before); return { turn: turn, body: body }; }
  // Above the messages still waiting to be read, which stay the last thing
  // in the conversation until the model reads them (`drawWaiting`).
  // And above the message drafted for the person, which is not said yet (app/chief.js).
  var waiting = t ? firstWaiting(t) || chiefNode(t) : null;
  // Above the three dots, never below them. The dots mean "a reply is being
  // written", so anything that arrives while they are showing was said
  // BEFORE that reply - and appending it underneath put the person's own
  // words below the answer that was still being written for them.
  if (T.typing && T.typing.parentNode === t) t.insertBefore(turn, T.typing);
  else if (waiting) t.insertBefore(turn, waiting);
  else t.appendChild(turn);
  // A chat with something in it is one that can be forked.
  forkBtnPaint();
  return { turn: turn, body: body };
}

/* One row of stored conversation, drawn where it belongs.

   Used by both halves of the same job: the whole transcript read back on a
   handshake, and one exchange drawn again when the person steps to another
   try of it.  */
function drawStored(e, before, last) {
  var parts = e && Array.isArray(e.parts) && e.parts.length ? e.parts : null;
  if (!e || (!e.text && !parts && !e.steps && !(e.attachments && e.attachments.length))) return null;
  // A turn the person stopped. It is stored as one of their messages,
  // because that is what the model reads, but it was never something they
  // said: on screen it is the line under the answer that stops there.
  if (e.stopped) {
    if (last) noteUnder(last.turn, el('div', 'turn-note stopped', STOP_SAID));
    return null;
  }
  var mine = e.role === 'user';
  // The next round of an answer the one before it began: live they were one
  // answer under one name, words and the lines of its calls in the order
  // they came, and read back they still are (fr_3f1814427840).
  if (!mine && !e.askai && sameAnswer(last, e, before)) {
    drawParts(last, e);
    // The pictures or the clip a tool of this answer made, written as a row of
    // their own when the turn ended: read back, they stay under it, as they
    // were while it was answered (they were lost on a reload until 5 December
    // 2026, because only the row's words and lines were drawn here).
    if (e.attachments && e.attachments.length) drawTurnFiles(last, e.attachments);
    if (e.replies) repliesDraw(last.turn, e.replies);
    return last;
  }
  // One Rouh sent for them, as they allow, is on their side and says so (`rouh/chief_of_staff.py`).
  var turn = newTurn(e.sent_for ? 'Sent by Mini Me' : mine ? 'You' : 'Rouh', mine ? (e.sent_for ? 'user cos-auto' : 'user') : 'assistant', before);
  if (e.askai) askaiMark(turn, e.askai, mine);
  if (e.room && mine) roomMark(turn, e.room);
  if (e.notice && !mine) noticeMark(turn);
  if (e.steered && mine) turn.turn.classList.add('steered');
  // Which row of the conversation this is, and when it was. A card says
  // which message it came after, and this is what it is matched against
  // when the stream is put back together (`placeByAnchor`).
  if (e.id != null) turn.turn.setAttribute('data-msg', String(e.id));
  if (e.ts != null) turn.turn.setAttribute('data-at', String(e.ts));
  // And which exchange it is part of, which is what retry, edit and the
  // arrows all name.
  if (e.root != null) {
    turn.turn.setAttribute('data-root', String(e.root));
    if (e.versions > 1) {
      shared.VERSIONS[Number(e.root)] = { version: Number(e.version) || 1,
                                   versions: Number(e.versions),
                                   edited: !!e.edited };
    }
  }
  drawTurnFiles(turn, e.attachments);
  if ((parts || e.steps) && !mine) {
    turn.body.remove();
    drawParts(turn, e);
  } else if (!mine && !e.text && (e.attachments || []).some(isDrawn)) {
    // Only pictures, as the picture controls write them: the set is the
    // answer, as it was while it was drawn (`picPlace`), with no empty words
    // under it.
    turn.body.remove();
  } else {
    drawWords(turn.body, e.text);
    turn.body.__row = e.id;
  }
  if (e.sent_for) chiefSent(turn.turn, e.chief_sent);
  // What Master's look-ups did for it, kept for the line in its answer.
  if (mine && e.recall) recallDraw(turn.turn, e.recall, false);
  // And how the answer was made, in one line at the top of its first part
  // (app/turnline.js): every step of it (`rouh/turntrace.py`), else what was kept.
  if (!mine && e.route && e.route.trace && e.root != null) {
    var host = transcriptEl();
    var first = host && host.querySelector('.turn.assistant[data-root="' + Number(e.root) + '"]');
    if (first === turn.turn || (first && !first.querySelector(':scope > .tline'))) {
      /** @type {any} */ (first).__lanes = e.route.trace.lanes;
      traceDraw(first, e.route.trace, false);
    }
  }
  if (!mine && e.route) routeDraw(turn.turn, e.route);
  // An answer that is the plain words of a failure keeps its details under it, read back too
  // (item 15 of task 197-09, `rouh/error_details.py`).
  var failed = !mine && e.route && e.route.trace && e.route.trace.failed;
  if (failed && !turn.turn.querySelector(':scope > .err-tech')) {
    turn.turn.appendChild(errorFold(String(e.text || '').trim().split('\n')[0].slice(0, 200), '', techLines(failed),
      'turn:' + String(e.id || '')));
  }
  if (!mine) lineFor(turn.turn);
  fitActs(turn.turn);
  // The replies the answer offered, under it; a message of the person's that was one of them, marked so.
  if (!mine && e.replies) repliesDraw(turn.turn, e.replies);
  var said = String(e.text || '').trim();
  var pressed = -1;
  if (mine) REPLIES.chosen.some(function (c, k) { if (c.text === said) { pressed = k; return true; } return false; });
  if (pressed >= 0) { markChosenReply(turn.turn, REPLIES.chosen[pressed].offer); REPLIES.chosen.splice(pressed, 1); }
  return turn;
}

/* What Master's look-ups are doing for one of the person's messages, drawn in
   the line of its answer (`rouh/recalling.py`, app/turnline.js). */
/** @param {import('./protocol').FromServer<'recall'>} m */
function onRecallMessage(m) {
  onRecall(transcriptEl(), m);
}

// Whether a stored row of Rouh's is more of the answer drawn just before it:
// the same exchange, and nothing - no card, no note - in between.
function sameAnswer(last, e, before) {
  if (!last || !last.turn || e.root == null) return false;
  var t = last.turn;
  if (!t.classList.contains('assistant') || t.classList.contains('askai')
      || t.classList.contains('notice')) return false;
  if (t.getAttribute('data-root') !== String(e.root)) return false;
  var host = transcriptEl();
  if (!host || t.parentNode !== host) return false;
  var next = t.nextElementSibling;
  return before ? next === before : !next;
}

/* One stored answer's words and tool lines, in the bubble it belongs to.
   Words are a `.turn-body` each and lines a `.tools` row each, which is the
   shape a live answer has (`onDelta`, `toolsRow`), so it looks the same and
   copies the same. Placed above the row of buttons, which stays last. */
function drawParts(turn, e) {
  var t = turn.turn;
  var acts = t.querySelector(':scope > .turn-acts');
  var parts = Array.isArray(e.parts) && e.parts.length ? e.parts
    : (e.text ? [{ text: e.text }] : []);
  /** @type {any[]} */
  var calls = [];
  for (var i = 0; i < parts.length; i++) {
    var p = parts[i], node;
    if (Array.isArray(p.tools)) {
      // Calls with no words between them are one row, across rounds too,
      // as they were live: the row the next one joins (`toolsRow`).
      var prev = acts ? acts.previousElementSibling : t.lastElementChild;
      var joins = prev && prev.classList.contains('tools');
      node = joins ? prev : el('div', 'tools');
      // Each call says which row it is from, as each piece of words does: a
      // card drawn by one round of the answer goes after that round's calls
      // and before the next one's (`cardInAnswer`).
      for (var k = 0; k < p.tools.length; k++) {
        var rec = storedTool(p.tools[k]);
        rec.chip.__row = e.id;
        node.appendChild(rec.chip);
        calls.push(rec);
      }
      if (joins) continue;
    } else if (p.text) {
      node = el('div', 'turn-body');
      node.__row = e.id;
      t.insertBefore(node, acts);
      // An answer stopped in the middle of bold words reads as it did when it was stopped (`segWhole`).
      drawWords(node, String(p.text).split('**').length % 2 ? p.text : cutShort(String(p.text)));
      node.__raw = String(p.text);
      continue;
    } else {
      continue;
    }
    t.insertBefore(node, acts);
  }
  // What it did on the way, in its one closed line (app/steps.js).
  if (calls.length || e.steps) stepsRead(t, e.steps, calls);
  // Every row it holds, so a card drawn after any of them is placed under it.
  if (e.id != null) {
    var had = t.getAttribute('data-msgs');
    t.setAttribute('data-msgs', (had ? had + ' ' : '') + String(e.id));
  }
  if (acts) fitActs(t);
}

function restoreTranscript(entries) {
  // The server has sent the conversation so far. Without this a reload showed
  // an empty column and looked like everything had been forgotten, which is
  // a poor answer to "what were we just saying". Says whether it drew
  // anything, because what was drawn is what the cards are placed among.
  //
  // Nothing in it is an answer too: the conversation is empty, not unread.
  T.heard = true;
  if (!Array.isArray(entries) || !entries.length) return false;
  var t = transcriptEl();
  if (!t) return false;
  // Live turns already drawn: only what is drafted for the person may have changed meanwhile.
  if (t.querySelector('.turn')) { chiefFrom(entries); return false; }
  dropEmpty();
  var last = null;
  for (var i = 0; i < entries.length; i++) {
    var drew = drawStored(entries[i], null, last);
    if (drew) last = drew;
  }
  chiefFolds();
  chiefFrom(entries, true);
  // Not while the person has said nothing here yet: under Rouh's own first words alone,
  // written into General as the first run ends (`firstrun.GREETING`), nothing came earlier
  // than they did. Those words are an answer of Rouh's since 9 November 2026, so the model
  // reads them, and no longer a notice; what is asked is whether anybody talked.
  var talked = entries.some(function (e) { return e && !e.notice && e.role === 'user'; });
  if (last && talked) {
    earlierNote(last.turn);
  }
  // And where each fork of it came off, among the messages it came off.
  forkMarksDraw();
  scrollDown(true);
  return !!last;
}

/* "Everything above is from earlier", under the last message a chat was opened with. Off unless its switch in
   Mutations is turned on (`earlier_when`, rouh/first_sure.py): Petar, 22 December 2026: "Remove the "everything
   above is from earlier" line. If that's a gene toggle it off without deleting." */
/** @param {HTMLElement} turn */
function earlierNote(turn) {
  var on = false;
  try {
    var told = document.getElementById('rouhFirstSure');
    on = !!told && (JSON.parse(told.textContent || '{}').on || []).indexOf('earlier_when') >= 0;
  } catch (err) { /* not told: off */ }
  if (on) noteUnder(turn, el('div', 'turn-note from-earlier', 'Everything above is from earlier.'));
}

/* A chat beside this one on its strip of forks, drawn into `host` - the
   conversation of its card (`forkLook`) - by the very hand that draws it
   when it is slid onto (`restoreTranscript`), from the very transcript
   (`chat_peek`), with its own forks' marks. So the card and the chat are the
   same thing, and the slide onto it ends on what was already showing.
   Petar, 15 October 2026 (fr_60918f90d0bb): "There is a snap and after the
   snap some refresh happens. Can we not have it?"

   Nothing of the conversation on screen is touched: the record of its turn,
   its versions and its marks are put back as they were, whatever happens. */
/** @param {HTMLElement} host @param {any[]} entries @param {any[]} marks */
function drawTranscriptInto(host, entries, marks) {
  var keptT = {}, k;
  for (k in T) if (Object.prototype.hasOwnProperty.call(T, k)) keptT[k] = T[k];
  var versions = shared.VERSIONS, ownMarks = FORKS.marks;
  var last = null;
  HOST.el = host;
  shared.VERSIONS = {};
  FORKS.marks = Array.isArray(marks) ? marks : [];
  try {
    for (var i = 0; i < (entries || []).length; i++) {
      var drew = drawStored(entries[i], null, last);
      if (drew) last = drew;
    }
    chiefFolds();
    chiefFrom(entries, true);
    forkMarksDraw();
  } finally {
    HOST.el = null;
    shared.VERSIONS = versions;
    FORKS.marks = ownMarks;
    for (k in keptT) if (Object.prototype.hasOwnProperty.call(keptT, k)) T[k] = keptT[k];
    forkBtnPaint();
  }
  return !!last;
}

/* One chat, on the screen: what was said and what was drawn, in the order it
   happened.

   The two halves arrive separately - the words come down the socket with
   `ready`, the cards are fetched from /api/canvas/cards - and the cards are
   placed among the words, so the words have to be drawn first. That is the
   whole reason this exists rather than the two being started side by side.

   A reconnect draws nothing: this conversation is already on the screen, and
   reading the cards back over it would undo anything the person has taken
   off it.

   Except when the socket went in the middle of a turn (`cut`). Then the
   screen holds that turn as it was when the socket went - a tool still
   "running", an answer half written - and the record may hold more: the
   finished answer, or the sentence written when a restart cut it short
   (`Memory.mark_interrupted`). So the words are drawn again from the record,
   as a reload would draw them, and this chat's cards are read back among
   them while the canvas stays as it is. Petar, 19 October 2026
   (fr_433563836c27): a restart in the middle of a turn left it on screen as
   it was until the page was reloaded. */
/** @param {any[]} entries @param {boolean} [cut] */
function openTheStream(entries, cut) {
  var on = transcriptEl();
  if (cut && on && on.querySelector('.turn')) {
    // A reader who had scrolled up is put back where they were, measured
    // from the end, rather than thrown to it: a socket that came back is not
    // the reader moving.
    var fromEnd = shared.stick || !on.clientHeight ? -1 : on.scrollHeight - on.scrollTop;
    wipeTranscript();
    restoreTranscript(entries);
    resetStreamCards();
    if (fromEnd >= 0 && on.scrollHeight > fromEnd) {
      shared.stick = false;
      on.scrollTop = on.scrollHeight - fromEnd;
      lastTop = on.scrollTop;
      placeNote();
      updateJump();
    }
    return;
  }
  var drawn = restoreTranscript(entries);
  var t = transcriptEl();
  if (!drawn && t && t.querySelector('.turn')) return;
  resetCanvas();
}

/* Catching up with what was said while this page was not listening.

   Every tab standing in a chat is sent what is said in it as it is said
   (`Turn.tabs`, `Hub.mirror`), but only while its socket is open. A tab left
   in the background is throttled or frozen by the browser, a laptop sleeps,
   a phone locks, Rouh restarts for a deploy: the socket goes and comes back,
   and whatever was written into the chat in between - a run's report, an
   answer finished in another tab - was never drawn, because a reconnect
   draws nothing over a conversation already on the screen (`openTheStream`).
   Only a reload showed it (20 November 2026).

   So the page keeps, for each chat, the newest row it is up to (`last_id` on
   `ready`, on `chat_switched` and at the end of every turn it watched), and
   when the socket comes back, when the tab is shown again and when the window
   is focused, it compares that with the record. Anything newer is read back
   from the record, as a reload would draw it, with the reader kept where they
   were; nothing newer draws nothing, so the tab that asked never sees an
   answer twice. Not while a turn is running here: that one is arriving live. */
var SEEN = { at: /** @type {Record<string, number>} */ ({}), gen: 0, last: 0 };
//: How soon after one catch-up another may be asked for, in milliseconds: focus and visibility come together.
var SEEN_GAP = 2000;

/** The record says this chat is up to `id` and the page has drawn it all. @param {string} chat @param {any} id */
function seenSet(chat, id) {
  if (chat) SEEN.at[chat] = typeof id === 'number' ? id : 0;
}

/** The page has been sent everything up to `id` in this chat, live. @param {string} chat @param {any} id */
function seenUpTo(chat, id) {
  if (!chat || typeof id !== 'number' || SEEN.at[chat] === undefined) return;
  if (id > SEEN.at[chat]) SEEN.at[chat] = id;
}

/** Whether the record holds something newer than this page drew. @param {string} chat @param {any} id */
function seenMissed(chat, id) {
  return !!chat && typeof id === 'number' && SEEN.at[chat] !== undefined && id > SEEN.at[chat];
}

/** Ask the record whether anything was written here while this page was away, and draw it. @param {boolean} [now_] */
function catchUp(now_) {
  var chat = CHATS && CHATS.active;
  if (!chat || ADDR.front || HOST.el || SEEN.at[chat] === undefined || turnIsRunning()) return;
  if (document.visibilityState === 'hidden') return;
  var t = now();
  if (!now_ && t - SEEN.last < SEEN_GAP) return;
  SEEN.last = t;
  var gen = ++SEEN.gen;
  fetch('/api/transcript?chat=' + encodeURIComponent(chat), { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (data) {
      if (!data || gen !== SEEN.gen || chat !== CHATS.active || HOST.el || turnIsRunning()) return;
      if (!seenMissed(chat, data.last_id)) return;
      openTheStream(data.transcript, true);
      olderFrom(chat, data.older || '');
      seenSet(chat, data.last_id);
      if (data.running) pickUpRunningTurn(data.running);
    })
    .catch(function () { /* the next focus, or the next socket, asks again */ });
}

document.addEventListener('visibilitychange', function () {
  if (document.visibilityState === 'visible') catchUp();
});
window.addEventListener('focus', function () { catchUp(); });

// Take everything off the transcript and leave it as it was when the page
// opened. Two things ask for this: the Clear button, and switching to
// another chat, which is the same act - what is on the screen is one chat's
// conversation, and the next one's is about to be drawn in its place.
function wipeTranscript() {
  hideTyping();
  transcriptEl().innerHTML = '';
  // The chat's name goes back above everything, including the note below:
  // it is the head of the conversation, and a page of older messages read
  // back is placed under that note and so stays under this too.
  var title = el('p', 'stream-title', '');
  title.id = 'streamTitle';
  title.hidden = true;
  transcriptEl().appendChild(title);
  // The note that says there is more history above goes back first, because
  // everything read back is placed under it.
  var older = el('p', 'stream-older', 'Loading what came before…');
  older.id = 'streamOlder';
  older.hidden = true;
  transcriptEl().appendChild(older);
  var p = el('p', 'empty', emptyWords());
  p.id = 'transcriptEmpty';
  transcriptEl().appendChild(p);
  T.assistant = null;
  T.dots = null;
  T.partial = null;
  T.typed = null;
  T.lastUser = null;
  T.lastUserTurn = null;
  // Another conversation's exchanges are not this one's.
  T.now = { turn: 0, root: 0 };
  shared.RETRY = null;
  shared.VERSIONS = {};
  forkBtnPaint();
}

/* A question asked in Ask AI and its answer, in this conversation.

   Petar, 27 September 2026 (fr_dd4ac24658fa): "ask ai doesn't get included
   in the orb and it should". So every exchange on the This page side is
   written into the conversation on the Rouh side as well, which is the one
   the orb and the voice carry on (`Memory.add_askai`). It is drawn as what
   it was: the person's question, with the page it was about and the passage
   they selected over it, and the answer Ask AI gave, both labelled. Neither
   offers to be asked again or edited here, because that would ask Rouh a
   question that was Ask AI's, without the page in front of it. */
function askaiMark(turn, about, mine) {
  turn.turn.classList.add('askai');
  var who = turn.turn.querySelector(':scope > .turn-who');
  if (who) who.textContent = mine ? 'You, in Ask AI' : 'Rouh, in Ask AI';
  if (!mine) return;
  var head = el('div', 'askai-about');
  head.appendChild(el('span', 'askai-page', 'On ' + (about.title || about.doc || 'the page')));
  if (about.passage) head.appendChild(el('span', 'askai-passage', clipWords(about.passage, 160)));
  turn.body.parentNode.insertBefore(head, turn.body);
}

/* A message somebody else said in a shared page's conversation (`rouh/rooms.py`): their name over it, not "You",
   and the passage they asked about. Petar, 23 November 2026: "the same chat, just different permissions for
   different people". */
function roomMark(turn, said) {
  turn.turn.classList.add('room-guest');
  var who = turn.turn.querySelector(':scope > .turn-who');
  if (who) who.textContent = said.kind === 'link' ? (said.label || 'A visitor with the link')
    : (said.label || 'A guest') + ', shared with them';
  if (said.name && who) who.title = said.name + (said.may ? ' - ' + said.may : '');
  if (!said.quote) return;
  var head = el('div', 'askai-about');
  head.appendChild(el('span', 'askai-passage', clipWords(said.quote, 160)));
  turn.body.parentNode.insertBefore(head, turn.body);
}

/* A notice's words, kept in the chat it leads to (`Memory.add_notice`).

   Petar, 12 October 2026 (fr_c8fb46a5a132): "That same content in the
   notification needs to be posted in the chat for permanence. Otherwise
   notifications disappear and I can never reread then". So a finished run's
   notice is one of Rouh's messages in its chat too, every word of it, drawn
   the moment it is said and read back with the chat. It answered nothing, so
   it is not offered to be answered again (`fitActs`). */
function noticeMark(turn) {
  turn.turn.classList.add('notice');
}

function askaiSaid(rows) {
  if (!Array.isArray(rows) || !rows.length) return;
  for (var i = 0; i < rows.length; i++) drawStored(rows[i], null, null);
  scrollDown();
}

/** @param {import('./protocol').FromServer<'transcript_add'>} m */
function addTurnFromElsewhere(m) {
  // Said or typed on the phone while this desktop was open, or the other way
  // round. It is drawn exactly as a restored turn is, with the same labels:
  // it is the same person and the same conversation, so nothing marks it out
  // as having come from somewhere else.
  var text = m.text || '';
  var files = m.attachments;
  if (!text && !(files && files.length)) return;
  var mine = m.role === 'user';
  // Sent on another device while the answer here is being written, and not
  // read yet: drawn waiting, as it is there.
  if (mine && m.steer) { drawWaiting(text, files, m.steer); return; }
  var turn = newTurn(m.sent_for ? 'Sent by Mini Me' : mine ? 'You' : 'Rouh', mine ? (m.sent_for ? 'user cos-auto' : 'user') : 'assistant');
  if (m.ts != null) turn.turn.__at = Number(m.ts);
  if (m.notice && !mine) {
    noticeMark(turn);
    // Its row, so a card drawn after it is put after it (`placeByAnchor`).
    if (m.id != null) turn.turn.setAttribute('data-msg', String(m.id));
    if (m.id != null) turn.turn.setAttribute('data-root', String(m.id));
  }
  drawTurnFiles(turn, files);
  drawWords(turn.body, text);
  // A job's report that ended with suggested replies: buttons under it, as under an answer.
  if (!mine && m.replies) repliesDraw(turn.turn, m.replies);
  if (m.sent_for) chiefSent(turn.turn, m.chief_sent);
  // Which exchange it is arrives a moment later, with `exchange`, and the row
  // under it grows its arrows then. See onExchange.
  fitActs(turn.turn);
  // A run of messages sent for the person folds as it grows, unless they are reading further up.
  if (shared.stick) chiefFolds();
  scrollDown();
}

function onStt(text, final, turnId) {
  // A typed message is already on screen. If the server echoes it back as a
  // transcript, correct that turn rather than printing the sentence twice.
  if (T.typed) {
    if (!final) return;
    drawWords(T.typed.body, text);
    T.typed = null;
    closeAssistant();
    scrollDown(true);
    return;
  }
  // Words that carry on the question already on screen - said before Rouh
  // had finished answering it - join that message rather than starting one.
  var joins = !!(turnId && T.lastUser && T.lastUserTurn === turnId && T.lastUser.turn.parentNode);
  if (!final) {
    // The transcriber keeps sending "still being said" updates after it has
    // already settled on a sentence, repeating words it has just finalised.
    // Drawing those made a second, dashed copy of a message that was already
    // on screen.
    if (settled(text)) return;
    if (joins) { showTail(text); scrollDown(); return; }
    if (!T.partial) {
      var p = newTurn('You', 'user partial');
      T.partial = p;
    }
    T.partial.body.textContent = text;
    scrollDown();
    return;
  }
  hideTail();
  if (joins) {
    dropPartial();
    if (text) {
      drawWords(T.lastUser.body, wordsOf(T.lastUser.body) + ' ' + text);
      remember(text);
    }
  } else if (T.partial) {
    T.partial.turn.classList.remove('partial');
    drawWords(T.partial.body, text);
    T.lastUser = T.partial;
    T.lastUserTurn = turnId || null;
    T.partial = null;
    remember(text);
  } else if (text) {
    // One thought said with pauses arrives as several transcripts, and they
    // all go to the model as one question. Printing each as its own message
    // made six bubbles for one sentence and, worse, made the screen disagree
    // with what the model was actually sent - so an answer that was correct
    // for its input looked stupid against what was on screen.
    //
    // Pieces of the same turn are therefore joined into one message.
    if (turnId && T.lastUser && T.lastUserTurn === turnId) {
      drawWords(T.lastUser.body, wordsOf(T.lastUser.body) + ' ' + text);
    } else {
      T.lastUser = newTurn('You', 'user');
      drawWords(T.lastUser.body, text);
      T.lastUserTurn = turnId || null;
    }
    remember(text);
  }
  if (T.lastUser) fitActs(T.lastUser.turn);
  closeAssistant();
  scrollDown(true);
}

/* One sign that Rouh is working, and only one: three dots while it thinks
   or waits on a tool, a blinking cursor while its words arrive. It sits after
   the last thing already on screen, never above it.

   Seen live on a phone: a Rouh bubble with nothing in it but a blinking
   cursor, then a finished tool, a running job, and under them a second Rouh
   bubble with three dots. The model's first run had gone straight to its
   tools, so a bubble was opened for words that never came, and the next run
   drew its own dots below: two signs at once, the cursor above everything
   that had happened since.

   So a Rouh turn is built from its parts as they arrive - words, a row of
   tools, more words - and a bubble for words is drawn only once there are
   words to put in it. */
function ensureAssistant(turnId) {
  if (T.assistant) {
    if (turnId && !T.assistant.turn.getAttribute('data-turn')) {
      T.assistant.turn.setAttribute('data-turn', String(turnId));
    }
    return T.assistant;
  }
  // Anything still marked as being said was never finished. It cannot be
  // part of the question now being answered, so it does not stay on screen.
  dropPartial();
  hideTail();
  // An exchange being answered again has a place in the stream already, and
  // the new answer belongs in it rather than at the bottom.
  var where = shared.RETRY && !shared.RETRY.drew ? shared.RETRY.anchor : null;
  var a = newTurn('Rouh', 'assistant', where);
  if (shared.RETRY && !shared.RETRY.drew) shared.RETRY.drew = true;
  if (T.now.root && T.now.turn === turnId) {
    a.turn.setAttribute('data-root', String(T.now.root));
  }
  a.body.remove();
  a.body = null;
  a.text = '';        // every word of the answer, in the order written
  a.seg = null;       // the words being written now
  a.segText = '';
  a.tools = null;     // the row the next tool joins, while nothing is written after it
  a.caret = el('span', 'caret');
  /** @type {any} */ (a.turn).__working = true;
  stepsFit(a.turn);
  // Which question it answers, so an answer the person talked over can be
  // found and taken away again. See onRetract.
  if (turnId) a.turn.setAttribute('data-turn', String(turnId));
  T.assistant = a;
  // The turn takes over from the dots that stood in for it, and the timeline moves with it.
  traceMove(T.typing, a.turn);
  hideTyping();
  return a;
}

// A part of the answer goes after everything already in the turn.
function addPart(a, node) {
  a.turn.insertBefore(node, T.dots && T.dots.parentNode === a.turn ? T.dots : null);
}

// Put up the one sign - 'thinking', 'writing' or nothing - and take down
// whatever showed before.
function placeSign(kind) {
  var a = T.assistant;
  /* The sign already where it goes is left there. A long quiet step - a command running for minutes - has
     the page ask the server every few seconds whether the turn is still going (`watchTheTurn`), and each
     "thinking" that answers comes back through `setBusy(true)` to here: the sign was taken down and drawn
     again every time, its dot starting its pulse over and the chat put back at its end for nothing
     (Petar, 18 December 2026: "go up and down every few seconds"). */
  if (kind === 'thinking' && a && !T.typing && T.dots && T.dots.parentNode === a.turn && a.turn.lastElementChild === T.dots &&
      !(a.caret && a.caret.parentNode)) {
    scrollDown();
    return;
  }
  if (a && a.caret.parentNode) a.caret.remove();
  if (T.dots && T.dots.parentNode) T.dots.remove();
  T.dots = null;
  if (kind === 'writing' && a && a.seg) {
    hideTyping();
    caretPlace(a.seg).appendChild(a.caret);
  } else if (kind === 'thinking' && a) {
    hideTyping();
    T.dots = dotsBody();
    a.turn.appendChild(T.dots);
  } else if (kind === 'thinking') {
    showTyping();
  } else {
    hideTyping();
  }
  scrollDown();
}

/** Where the cursor goes: straight after the last word, inside the block that holds it. @param {any} seg */
function caretPlace(seg) {
  var at = seg;
  for (var last = at.lastElementChild; last && /^(?:DIV|P|UL|OL|LI|BLOCKQUOTE|H[1-6]|TABLE|TBODY|TR|TD|PRE|CODE|DETAILS)$/.test(last.tagName); last = at.lastElementChild) {
    // A block of code ends with its Copy button; words after a list inside an item are the item's.
    if (at.tagName === 'LI' && at.lastChild !== last && (at.lastChild.nodeValue || '').trim()) break;
    at = last.classList.contains('code-box') ? last.querySelector('code') || last : last;
  }
  return at;
}

/* The sign while Rouh works: what it is doing now, in a few words (`trace.now`),
   beside one pulsing dot. Petar, 23 October 2026: "The bouncing dots replaced by a
   label for what is actually going on." Until the server's first word on it, the
   message is on its way. */
function dotsBody() {
  var body = el('div', 'turn-body dots');
  body.setAttribute('role', 'status');
  body.appendChild(el('span', 'dot'));
  body.appendChild(el('span', 'dots-said', TRACE.now || 'Sending'));
  return body;
}

/** The label in every sign on the page, as the live timeline says it, and the strip over the box.
 *  @param {any} tl the turn's timeline, `trace` */
function dotsSay(tl) {
  TRACE.now = tl.now || '';
  liveSay(tl.doing || { plan: TRACE.now });
  liveLineFit();
  var host = transcriptEl();
  if (!host || !TRACE.now) return;
  Array.prototype.forEach.call(host.querySelectorAll('.dots .dots-said'), function (n) {
    if (n.textContent !== TRACE.now) n.textContent = TRACE.now;
  });
}

/* The live strip: what Rouh set out to do and, under it, the one tool now running (`doing` on `trace`), in one
   steady place on top of the box. Petar, 20 December 2026, of the words at the end of the reply: "it is a bad
   spot there. Moves and jumps and you can't see it and there are tool calls"; and on 30 December: "only two
   items ... that just changes, and doesn't add a new line for each next thing". It is the one sign of work on
   the screen, and always as tall: what it takes while it is there, the conversation keeps under its end while
   it is not (`.live-room` in app.css), so nothing moves as it comes and goes. Shown while this chat's answer is
   being worked out, gone when it ends. */
function liveLineFit() {
  var line = $('liveLine');
  if (!line) return;
  // Not over Chats: the box there is a new chat's, and this is the chat behind it (Petar, 25 December 2026:
  // "this activity must be from an active chat ... coming to this Chats page shouldn't have had that").
  var on = !!S.busy && !chatsListOn();
  if (line.hidden === !on) return;
  line.hidden = !on;
  var host = $('transcript');
  if (host) host.classList.toggle('live-room', !on);
}

/** The live timeline of the turn running in this chat (`trace`). */
var TRACE = { now: '', turn: '' };

/* The timeline of the turn now running (`trace`, `rouh/turntrace.py`): the label
   in place of the dots, the "Model decision" line the moment the router decides,
   and the lanes at the top of the reply, or of the placeholder standing for it. */
/** @param {import('./protocol').FromServer<'trace'>} m */
function onTrace(m) {
  var host = transcriptEl();
  var tl = m.trace;
  if (!host || !tl) return;
  if (TRACE.turn !== m.turn_id) { TRACE.turn = m.turn_id; TRACE.now = ''; }
  if (tl.state === 'running') dotsSay(tl);
  // The person's message it answers, whose memory and model decision go in the same line.
  var question = null;
  if (!tl.note) {
    question = host.querySelector('.turn.user[data-trace="' + m.turn_id + '"]');
    if (!question && tl.root) question = host.querySelector('.turn.user:not(.steered)[data-root="' + tl.root + '"]');
    if (!question) {
      var asks = host.querySelectorAll('.turn.user:not([data-root]):not(.waiting):not(.steered):not(.partial)');
      question = asks.length ? asks[asks.length - 1] : null;
    }
    if (question) question.setAttribute('data-trace', String(m.turn_id));
  }
  var reply = host.querySelector('.turn.assistant[data-turn="' + m.turn_id + '"]');
  if (!reply && T.assistant) {
    var its = T.assistant.turn.getAttribute('data-turn');
    if (!its || its === String(m.turn_id)) reply = T.assistant.turn;
  }
  if (!reply && tl.state === 'running' && S.busy) {
    showTyping();
    reply = T.typing;
  }
  if (reply) {
    // When each call ran and for how long, for its line and its view (app/steps.js).
    /** @type {any} */ (reply).__lanes = tl.lanes;
    traceDraw(reply, Object.assign({ turn_id: m.turn_id }, tl), true, question);
    if (reply.querySelector(':scope > .did.open')) stepsFit(reply);
  }
  // How the model was decided, as soon as it was.
  if (tl.route && question) routeDraw(question, tl.route);
}

/** @param {string} text @param {any} turnId @param {string[]} [plan] the lines these words end with that may be what
 *  Rouh is about to do (`Live.held`, rouh/plan_lines.py): kept out of the reply until that is settled */
function onDelta(text, turnId, plan) {
  var fresh = !T.assistant || !T.assistant.seg;
  // Words after a tool start on a line of their own, below it.
  if (fresh) text = String(text || '').replace(/^\s+/, '');
  if (!text) return;
  var a = ensureAssistant(turnId);
  if (!a.seg) {
    a.seg = el('div', 'turn-body');
    a.segText = '';
    addPart(a, a.seg);
    a.tools = null;
  }
  a.segText += text;
  a.text += text;
  // Drawn formatted as it arrives (`drawGrowing`); `segWhole` and `settleWords` draw it for good.
  a.seg.__raw = a.segText;
  a.seg.__held = plan || [];
  // Drawn at most once a frame (`deltasNow`), not once a word: each drawing
  // and the scroll after it lays out the page, and in a long chat that is a
  // tenth of a second or more. A word every 25 ms then kept the screen busy
  // for many times as long as the answer took (17 December 2026: an
  // 11-second answer froze a desk for 99 s and a phone for over 3 minutes). A
  // slow screen now draws several words at once and keeps up.
  DELTA.seg = a.seg;
  DELTA.a = a;
  if (!DELTA.raf) DELTA.raf = requestAnimationFrame(deltasNow);
}

/** @type {{raf: number, seg: any, a: any}} */
var DELTA = { raf: 0, seg: null, a: null };

/* The words that arrived since the last frame, drawn now. Called by the frame,
   and first thing for every other message (app/socket.js) and every change of
   the answer's parts here, so nothing ever lands before words that came ahead
   of it. A hidden page draws no frames: its words wait for the next message
   or for the page to be looked at. */
function deltasNow() {
  if (DELTA.raf) { cancelAnimationFrame(DELTA.raf); DELTA.raf = 0; }
  var seg = DELTA.seg, a = DELTA.a;
  DELTA.seg = DELTA.a = null;
  if (!seg || !seg.isConnected || typeof seg.__raw !== 'string') return;
  var words = heldBack(seg);
  if (a && a.caret.parentNode) a.caret.remove();
  drawGrowing(seg, words);
  if (seg.hidden !== !words) seg.hidden = !words;
  if (a) stepsFit(a.turn);
  if (a && T.assistant === a && a.seg === seg) placeSign(words ? 'writing' : 'thinking');
}

/** A piece of words without the lines at its end that may be a plan. @param {any} seg */
function heldBack(seg) {
  var words = String(seg.__raw || ''), held = seg.__held || [];
  for (var i = held.length - 1; i >= 0; i--) {
    var at = words.lastIndexOf(held[i]);
    if (at < 0 || words.slice(at + held[i].length).trim()) break;
    words = words.slice(0, at).replace(/\s+$/, '');
  }
  return words;
}

/** What a piece of words held back is settled: these lines of it are what Rouh set out to do, and the rest is the
 *  reply's. @param {any} seg @param {string[]} plans */
function heldSettle(seg, plans) {
  if (!seg || typeof seg.__raw !== 'string') return;
  seg.__held = plans;
  var words = heldBack(seg);
  // Drawn whole, formatted: until 30 December 2026 the plain words were put back here, over an answer already
  // formatted too.
  var all = seg.__raw;
  drawWords(seg, cutShort(words));
  seg.__raw = all;
  seg.hidden = !words;
}

// What was written without one line of it, the last there is; null when it is not there.
/** @param {string} text @param {string} line */
function withoutLine(text, line) {
  var at = text.lastIndexOf(line);
  if (at < 0) return null;
  var above = text.slice(0, at).replace(/\s+$/, '');
  return above + (above ? '\n\n' : '') + text.slice(at + line.length).replace(/^\s+/, '');
}

/* The lines Rouh writes before each step ("Checking whether it was paid."), once their step is over and the
   answer goes on: out of the answer's words and into its closed line (`rouh/plan_lines.py` decides which they
   are, live and read back; this only draws it). Petar, 25 December 2026: they "should disappear or be bunched
   under a collapsible item but should not be in my main response". The rows of calls left with nothing between
   them are one row, as they are when the answer is read back (`drawParts`). */
/** @param {string[]} lines @param {any} turnId */
function onPlan(lines, turnId) {
  deltasNow();
  var host = transcriptEl(), a = T.assistant;
  if (!host || !Array.isArray(lines)) return;
  var turns = /** @type {HTMLElement[]} */ ([].slice.call(host.querySelectorAll('.turn.assistant[data-turn="' + Number(turnId) + '"]')));
  if (a && turns.indexOf(a.turn) < 0) turns.push(a.turn);
  /** @type {Map<HTMLElement, string[]>} */
  var found = new Map();
  lines.forEach(function (line) {
    for (var i = turns.length - 1; i >= 0; i--) {
      var segs = turns[i].querySelectorAll(':scope > .turn-body:not(.dots)');
      for (var k = segs.length - 1; k >= 0; k--) {
        var seg = /** @type {any} */ (segs[k]);
        var rest = withoutLine(wordsOf(seg), line);
        if (rest == null) continue;
        if (a && a.turn === turns[i]) {
          a.text = withoutLine(a.text, line) || '';
          if (a.seg === seg) { a.segText = rest; if (!rest.trim()) a.seg = null; }
        }
        if (rest.trim()) {
          seg.__raw = rest;
          heldSettle(seg, seg.__held || []);
        } else seg.remove();
        found.set(turns[i], (found.get(turns[i]) || []).concat(line));
        return;
      }
    }
  });
  found.forEach(function (gone, t) {
    stepsSaid(t, gone);
    var rows = t.querySelectorAll(':scope > .tools');
    for (var i = rows.length - 1; i > 0; i--) {
      var up = rows[i].previousElementSibling;
      if (up && up.classList.contains('turn-acts')) up = up.previousElementSibling;
      if (!up || !up.classList.contains('tools')) continue;
      while (rows[i].firstChild) up.appendChild(rows[i].firstChild);
      if (a && a.tools === rows[i]) a.tools = up;
      rows[i].remove();
    }
  });
}

// A reply that was opened and never written. The turn is over, so a sign
// under "Rouh" is a lie: it says something is coming and nothing is. It
// happens when a turn does all its work through tools and has nothing left
// to say. A turn with a tool keeps the tool; one with nothing at all goes.
function closeEmptyAssistant() {
  if (!T.assistant) return;
  if ((T.assistant.text || '').trim()) return;
  placeSign(null);
  if (T.assistant.turn && !T.assistant.turn.querySelector('.tool')) {
    if (T.assistant.turn.parentNode) T.assistant.turn.remove();
    T.assistant = null;
    return;
  }
  closeAssistant();
}

function closeAssistant() {
  deltasNow();
  var a = T.assistant;
  // Stopped or cut short: nothing it wrote stays hidden.
  if (a) [].forEach.call(a.turn.children, function (/** @type {any} */ c) {
    if (c.__held && c.__held.length && !(a.turn.__steps || []).some(function (/** @type {any} */ s) { return c.__held.indexOf(s.plan) >= 0; })) heldSettle(c, []);
  });
  if (a && a.caret && a.caret.parentNode) a.caret.remove();
  if (T.dots && T.dots.parentNode) T.dots.remove();
  T.dots = null;
  T.assistant = null;
  // Whoever closed it, its words are over. A message of the person's read in the middle of an answer closed the
  // first half here and only the second was ever formatted at the end (Petar, 30 December 2026).
  if (a) [].forEach.call(a.turn.children, segWhole);
}

/** @param {any} text @param {any} usage @param {any} turnId @param {any} spent
 *  @param {Record<string, any> | null} [failed] the details of a failure whose plain words are this answer
 *  @param {any} [replies] the replies it offers (`rouh/suggested_replies.py`) */
function onDone(text, usage, turnId, spent, failed, replies) {
  var words = typeof text === 'string' ? text : '';
  var written = T.assistant ? (T.assistant.text || '') : '';
  // An answer the person's message was read in the middle of is two bubbles,
  // and this one is only what came after it.
  if (T.split && (!turnId || T.split === turnId)) words = written;
  T.split = 0;
  if (!words.trim() && !written.trim()) {
    // Nothing was said. A "Rouh" heading over an empty box reads as a reply
    // that failed to arrive - live, one request drawn as five questions left
    // three of them - so none is drawn, and one a tool opened keeps only the
    // tool. See closeEmptyAssistant.
    hideTyping();
    closeEmptyAssistant();
    T.typed = null;
    scrollDown();
    return;
  }
  var a = ensureAssistant(turnId);
  placeSign(null);
  settleWords(a, words);
  // "I stopped hearing it" turned out to be this button, switched off and
  // forgotten. Silence with no explanation is indistinguishable from a fault,
  // so the first silent reply says which it is.
  if (!cfg.voiceReply && !S.toldAboutVoice) {
    S.toldAboutVoice = true;
    var note = el('div', 'turn-note');
    note.textContent = 'Spoken replies are off. Turn them on with the Voice replies button.';
    a.turn.appendChild(note);
  }
  // What the turn cost is said once, at the top of the reply, on the closed line of how it was made
  // (`app/turnline.js`): the whole turn's time, the main model's tokens and one total. Petar,
  // 3 December 2026: "what if we just remove the bottom numbers and include them on the top." The
  // line under the answer is gone; what its hover said, request by request, is on the main model's
  // rows of the opened timeline, and the old results trimmed are kept here for its last row.
  if (spent && spent.trimmed) a.turn.__trimmed = spent.trimmed;
  // An answer that is the plain words of a failure has its details folded under it, for whoever
  // helps, with Copy for help (item 15 of task 197-09, `rouh/error_details.py`).
  if (failed) a.turn.appendChild(errorFold(words.trim().split('\n')[0].slice(0, 200), '', techLines(failed),
    'turn:' + String(turnId || '')));
  fitActs(a.turn);
  // The replies it offers, as buttons under it (`repliesDraw`).
  if (replies) repliesDraw(a.turn, replies);
  closeAssistant();
  T.typed = null;
  scrollDown();
}

// The finished answer is the one to keep. One piece of writing takes the
// final text whole, as it always did, since it has any word the stream
// missed. Pieces written either side of tools keep their places.
function settleWords(a, final) {
  deltasNow();
  // A line still held back was the answer after all: nothing was written once its step was over.
  [].forEach.call(a.turn.children, function (/** @type {any} */ c) {
    if (!c.__held || !c.__held.length) return;
    var said = c.__held;
    heldSettle(c, []);
    stepsUnsaid(a.turn, said);
  });
  var segs = [], i;
  for (i = 0; i < a.turn.children.length; i++) {
    var c = a.turn.children[i];
    if (c.classList.contains('turn-body') && !c.classList.contains('dots')) segs.push(c);
  }
  if (!segs.length) {
    if (!final.trim()) return;
    var seg = el('div', 'turn-body');
    drawWords(seg, final.trim());
    addPart(a, seg);
    a.text = final;
    return;
  }
  if (segs.length === 1) {
    if (final.length >= a.text.length) a.text = final;
    drawWords(segs[0], a.text.trim());
    return;
  }
  for (i = 0; i < segs.length; i++) {
    var own = wordsOf(segs[i]).trim();
    drawWords(segs[i], i < segs.length - 1 ? cutShort(own) : own);
    segs[i].__raw = own;
  }
}

// The person carried on before the answer was finished, so the answer to
// what they had said so far goes: from the screen, as it goes from what the
// model is sent. A tool it had already run stays in view, because it ran.
function onRetract(turnId) {
  deltasNow();
  placeSign(null);
  var t = transcriptEl();
  var bubbles = t ? [].slice.call(t.querySelectorAll('.turn.assistant[data-turn="' + turnId + '"]')) : [];
  if (T.assistant && !T.assistant.turn.getAttribute('data-turn')) bubbles.push(T.assistant.turn);
  for (var i = 0; i < bubbles.length; i++) {
    var bubble = bubbles[i];
    if (bubble.querySelector('.tool')) {
      var said = [].slice.call(bubble.querySelectorAll('.turn-body'));
      for (var k = 0; k < said.length; k++) said[k].remove();
    } else if (bubble.parentNode) {
      bubble.remove();
    }
  }
  if (T.assistant && bubbles.indexOf(T.assistant.turn) !== -1) T.assistant = null;
  // The same is true of an answer taken back: it was never the conversation,
  // so an exchange being answered again goes back to the try it had.
  undoRetry(turnId);
  setBusy(false);
}

/* While a reply is being written: the send button is off, one sign says
   Rouh is at work, and the jump-to-latest pill is allowed to show. Every
   way a turn can end has to switch this back off, including the ways that
   are failures - a send button stuck off for ever would make a bad minute
   look like a broken product. */
function setBusy(on) {
  // Busy again means a new turn, and a new turn is never the stopped one.
  if (on) {
    S.stopped = false;
    // A new turn starts with none of the last one's: no words yet, none of
    // its tools open, and the clock the watchdog reads starting now.
    S.textDone = false;
    S.tools = 0;
    noteTurnSign();
  }
  // Every way a turn can end comes through here, which is where a retry
  // that produced nothing puts the answer it took down back on the screen.
  if (!on) finishRetry();
  S.busy = !!on;
  if (!on) { stepsOver(); liveClear(); }
  // Send stays usable while an answer is being written: what is sent then
  // waits, and the model reads it at its next step (`sendTyped`).
  var b = $('sendBtn');
  if (b) b.disabled = false;
  forkBtnPaint();
  placeSign(on ? 'thinking' : null);
  updateJump();
  showStop();
  // An answer from a task's page that came into this chat while Rouh was
  // answering something else in it goes now, once this ending has settled
  // (`answerHeldGo`).
  if (!on && ANSWER_HELD) setTimeout(answerHeldGo, 0);
}

/* The box's shape (Petar, 7 December 2026: "I liked that both companies bring input to a single line"). Idle,
   it is one line - its five buttons with the words between them, the same five in the same places as when it
   is open (Petar, 22 December 2026: "Every time in every chat I have a different set of options ... be able
   to fit always in one line of buttons") - and the style sheet does the rest
   (`#composerBox.idle`, "the chat's buttons are circles" in app.css). It opens once the words are pressed or
   anything is in it, and stays open while it is being used: a press inside it keeps it open, so a tool under
   the words is never pulled away from under the pointer; a press anywhere else, or the focus leaving it, lets
   it close again. Focusing a button on the idle line does not open it, so that button stays where it was
   pressed. `has-text` swaps the wave for Send once there is something to send. */
// The page is served with the box idle (index.html), the shape it nearly always opens in, so it does not
// fold up under the reader as the page's code arrives; `painted` makes the first pass say the hint anyway.
var SHAPE = { kept: false, painted: false };

function composerShape() {
  var box = $('composerBox'), input = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  if (!box || !input) return;
  var form = $('composer');
  var typed = !!input.value.trim() || !!(shared.attached && shared.attached.length);
  var shown = function (/** @type {string} */ id) { var n = $(id); return !!n && !n.hidden; };
  var busy = typed || (document.activeElement === input && !input.dataset.loadFocus) || SHAPE.kept
    || shown('attachRow') || shown('pictureBar') || shown('dictationNote') || shown('pageAbout') || shown('readingPop')
    || shown('modelPop')
    // A draft just cleared: the box keeps its room, so Bring back stands where Clear was pressed (app/chief.js).
    || !!document.querySelector('#cosBar.cos-off');
  box.classList.toggle('has-text', typed);
  if (box.classList.contains('idle') === !busy && SHAPE.painted) return;
  SHAPE.painted = true;
  box.classList.toggle('idle', !busy);
  if (busy) delete input.dataset.idle; else input.dataset.idle = '1';
  keysHintPaint();
}

(function () {
  var form = $('composer'), input = $('input');
  if (!form || !input) return;
  input.addEventListener('input', composerShape);
  input.addEventListener('focus', composerShape);
  form.addEventListener('focusin', function () {
    var box = $('composerBox');
    if (box && !box.classList.contains('idle')) SHAPE.kept = true;
    composerShape();
  });
  form.addEventListener('focusout', function () {
    setTimeout(function () {
      if (!form.contains(document.activeElement)) SHAPE.kept = false;
      composerShape();
    }, 0);
  });
  // The person's own first press or key, anywhere, ends the caret the page put there by itself.
  var awake = function () { delete input.dataset.loadFocus; };
  document.addEventListener('keydown', function () { if (input.dataset.loadFocus) { awake(); setTimeout(composerShape, 0); } }, true);
  input.addEventListener('blur', awake);
  document.addEventListener('pointerdown', function (e) {
    awake();
    var t = /** @type {Node} */ (e.target);
    var box = $('composerBox');
    SHAPE.kept = form.contains(t) && !!box && !box.classList.contains('idle');
    // After the press has done what it does, which may be a panel opening or the box emptying.
    setTimeout(composerShape, 0);
  }, true);
  // Something drawn in it, or a panel of it opened, by anything else on the page.
  var watch = new MutationObserver(composerShape);
  ['attachRow', 'pictureBar', 'dictationNote', 'pageAbout', 'readingPop', 'modelPop'].forEach(function (id) {
    var n = $(id);
    if (n) watch.observe(n, { attributes: true, attributeFilter: ['hidden', 'class'] });
  });
  composerShape();
}());

// The last few things the transcriber settled on, so a repeat of one of them
// is recognised as a repeat rather than drawn again.
var SETTLED = [];

function remember(text) {
  var key = norm(text);
  if (!key) return;
  SETTLED.push(key);
  if (SETTLED.length > 6) SETTLED.shift();
}

function settled(text) {
  var key = norm(text);
  if (!key) return false;
  for (var i = 0; i < SETTLED.length; i++) {
    if (SETTLED[i] === key || SETTLED[i].indexOf(key) === 0) return true;
  }
  return false;
}

function norm(text) {
  return String(text || '').toLowerCase().replace(/[^a-z0-9\u0400-\u04ff]+/g, ' ').trim();
}

function dropPartial() {
  if (T.partial) {
    if (T.partial.turn.parentNode) T.partial.turn.remove();
    T.partial = null;
  }
}

// The words still being said, shown at the end of the message they will join.
function showTail(text) {
  var body = T.lastUser.body;
  if (!T.tail || T.tail.parentNode !== body) {
    hideTail();
    T.tail = el('span', 'tail');
    body.appendChild(T.tail);
  }
  T.tail.textContent = ' ' + text;
}

function hideTail() {
  if (T.tail && T.tail.parentNode) T.tail.remove();
  T.tail = null;
}

function showTyping() {
  if (T.typing || !transcriptEl()) return;
  dropEmpty();
  var turn = el('div', 'turn assistant typing');
  turn.appendChild(el('div', 'turn-who', 'Rouh'));
  turn.appendChild(dotsBody());
  var t = transcriptEl();
  var waiting = firstWaiting(t);
  if (waiting) t.insertBefore(turn, waiting);
  else t.appendChild(turn);
  T.typing = turn;
  scrollDown();
}

function hideTyping() {
  if (T.typing) {
    if (T.typing.parentNode) T.typing.remove();
    T.typing = null;
  }
}

// The pill appears whenever the reader has scrolled up, not only while a
// reply is arriving. Scrolling back to the bottom puts it away.
//
// It used to require a reply to be in flight, which meant scrolling up to
// read something older left no way back except scrolling all the way down by
// hand - exactly the situation it exists for.
//
// And it answers to where the conversation is, not only to whether it is
// meant to be following: following with the end out of view is a
// conversation that was left behind, and it is put back there. Petar,
// 17 October 2026 (fr_5fcd2acebed7): "it puts me on the very top. Then I
// don't have a latest button and I have to scroll all the way down."
function updateJump() {
  var j = $('jumpLatest');
  if (!j) return;
  var t = $('transcript');
  if (shared.stick && t && t.clientHeight && !atBottomOf(t, 28) && fingerMoves()) FINGER.owed = true;
  else if (shared.stick && t && t.clientHeight && !atBottomOf(t, 28)) {
    t.scrollTop = t.scrollHeight;
    lastTop = t.scrollTop;
    fromEnd = t.scrollHeight - t.scrollTop - t.clientHeight;
  }
  // Within a line of the end there is nowhere to be taken to.
  j.hidden = shared.stick || !!(t && t.clientHeight && atBottomOf(t, 28));
  mineSoon();
}

function atBottomOf(t, slack) {
  return t.scrollHeight - t.scrollTop - t.clientHeight <= slack;
}

export { headClear, actBtn, emptyWords, movedBySelf, fingerOn, onLinkRefs, hideTyping, drawTranscriptInto, addPart,
  addTurnFromElsewhere, onRecallMessage, askaiSaid, atBottom, closeAssistant, closeEmptyAssistant, drawWords, dropEmpty,
  dropPartial, editTurn, deltasNow, ensureAssistant, newTurn, onDelta, onDone, onTrace, onPlan, onRetract, onStt,
  onTranscriptScroll, openTheStream, composerShape, fingerGone, fingerSeen, keepEnd, placeNote, putBack, putBackNow, catchUp,
  seenMissed, seenSet, seenUpTo, readerHand, restoreTranscript, scrollDown, segOver, setBusy, T, transcriptEl, updateJump,
  wipeTranscript, HOST, drawStored, stillTyped, chatRefLink, refLink, linkPlace, linkMark, copied, wordsOf, speakAllBtn,
  liveLineFit, withoutLine, placeSign, atBottomOf, glideOver, heldSettle };
export { olderBack, olderFrom, olderLearn, olderMoved } from 'app/transcript_older.js';
export { outMarks, onTaskRefs } from 'app/transcript_links.js';
export { copyFrom, fitActs } from 'app/transcript_acts.js';
export { branchFocus, onExchange, onRetryStart, onVersionPicked } from 'app/transcript_again.js';
export { markChosenReply, repliesState } from 'app/transcript_replies.js';
export { endTurnOnScreen, markStopped, noteTurnSign, onTurnEnd, pickUpRunningTurn, showStop, stillSpeaking, stopTheTurn,
  turnIsRunning, watchTheTurn } from 'app/transcript_stop.js';
export { drawWaiting, onSteerCancelled, onSteerTaken } from 'app/transcript_waiting.js';
export { mineGo, minePaint } from 'app/transcript_mine.js';
export { cardInAnswer, cardInLiveAnswer, onPermissionAsk, onPermissionDone, onToolEnd, onToolStart, onToolUpdate } from 'app/transcript_tools.js';
