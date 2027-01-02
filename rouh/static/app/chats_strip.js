/* Rouh's page, the chats: moving along the strip of sub-chats. Going from one chat of it to
 * another, where the row stands, opening and closing a sub-chat, and the movement itself. The
 * strip is laid out, and its fingers and wheel listened to, in app/chats.js.
 *
 * Part of app/chats.js until 2 January 2027, and reached from there still: this module runs just
 * before it, and at its top level only makes its own variables.
 */
import 'app/runs.js';
import { $, now } from 'app/helpers.js';
import { handleMessage, heldMoved, holdMessages, send } from 'app/socket.js';
import { hideTyping } from 'app/transcript.js';
import { ADDR, addrTouch } from 'app/address.js';
import { narrow } from 'app/controls.js';
import { CHATS, FORKS, forkTip, chatById, openChat, forkIds, forkDrawLater, forksPaint,
  forkStripComing } from 'app/chats.js';
import { forkPx, stripVar, forkRoomFor, forkWholeRow, forkRoom } from 'app/chats_room.js';
import { forkPeekFresh, forkComing } from 'app/chats_looks.js';
import { forkMarksDraw } from 'app/chats_marks.js';
import { forkBtnPaint } from 'app/chats_box.js';

/* ---------- moving along the strip is this page's own act ----------

   Petar, 23 October 2026: "clicking left and right somehow falls into a no
   mans land, where I can shuffle between left and right and can never reach
   the middle chat ... changing url doesn't have to mean refresh and loading
   information ... it should definitely NOT affect anything on screen that
   controls my interaction". Every chat of the strip is on this page already:
   the one being talked in, and each beside it, kept as it was left
   (`forkPark`) or drawn from what the server sent for its card
   (`chat_peek`). So moving to one is done here, at once, by the same hand a
   switch from the server is drawn with, and the server is told after. Until
   then the server's answer was waited for, with the middle of the strip an
   inert copy that took no typing, and a second press while it was on its way
   undid the first. Now the answer, when it comes, finds the chat already
   there and draws nothing (`FORKS.asked`, `forkBehind`). */
/** @param {string} id @param {any[]} [strip] the strip as it will be, when a close is shortening it */
function stripGo(id, strip) {
  if (!id || id === CHATS.active || ADDR.front || !CHATS.active) return false;
  var laid = strip || FORKS.strip, at = -1;
  for (var i = 0; i < laid.length; i++) if (laid[i].id === id) at = i;
  if (at < 0) return false;
  var row = laid[at], kept = FORKS.parked[id];
  var whole = !!kept && !(kept.stale && Number(row.messages) !== kept.messages);
  var peek = forkPeekFresh(row) ? FORKS.peeks[id] : null;
  if (!whole && !peek) return false;
  var chat = Object.assign({}, chatById(id) || { task: '', folder_id: null, loose: true },
                           { id: id, title: row.title, messages: row.messages, fork_of: row.fork_of || '' });
  handleMessage({ type: 'chat_switched', chat: chat, local: true, running: null,
                  transcript: whole ? [] : peek.transcript,
                  forks: { strip: laid.length > 1 ? laid : [], marks: whole ? kept.marks : peek.marks,
                           bare: whole ? kept.bare : false } });
  return true;
}

// The chat the strip has come to rest on, opened: here, or by the server
// when this page has nothing of it yet.
/** @param {string} id */
function stripHere(id) {
  if (!id || id === CHATS.active) return;
  if (stripGo(id)) send({ type: 'open_chat', id: id, strip: forkTip() });
  else openChat(id, undefined, true);
}

/* A chat of the strip pressed - its card, the name of the chat a fork came
   off, a mark of a fork already on the strip: it slides into the middle,
   and is the chat being talked in when it gets there. A press while the
   strip is still moving is where it goes next. */
/** @param {string} id */
function stripTo(id) {
  if (!id) return;
  if (STRIP.moving) { STRIP.next = id; return; }
  if (id === CHATS.active) return;
  var to = forkAt(id), cards = stripCards();
  var after = function () {
    stripHere(id);
    var next = STRIP.next;
    STRIP.next = '';
    if (next && next !== CHATS.active) stripTo(next);
  };
  if (to < 0 || !cards) { after(); return; }
  stripMove({ dest: cards[to], going: [], coming: null, count: cards.length, index: to, go: id, after: after });
}

/* ---------- the row: the chats themselves, side by side ----------

   Petar, 24 September 2026, on the first version, which drew each chat
   beside this one as a narrow card with its name, a few lines and "Back":
   "the vertical bar should be the actual chat, not a button ... I don't want
   it to snap and immediately see something else. I want to be able to slide
   like a side scroll", and then, of the desk, a screenshot of the right-hand
   edge of a real conversation - bubbles cut off by the edge, a card's line,
   the fork's own line, the box with Send - captioned "this is what I want".

   So the conversation's column holds a row that scrolls sideways
   (`#forkRow`, `.stripped` in app.css). Every chat on the strip is a card in
   it, in order, the width of the conversation. The one being talked in is
   the real one, `#chatSelf`; each other one is that chat as it looks, cut
   off by the edge of the column (`forkLook`). A finger, a trackpad, a wheel
   over the edge or a press on it moves the row, and nothing snaps it: it
   stays where it is let go, and only when another chat is the one most in
   view where it comes to rest does it carry on to that one, which is then
   the chat being talked in (`stripSettled`). */
var STRIP = { ids: '', active: '', mine: false, going: '', moving: false, placed: false, touching: false, next: '' };

// Where the row goes after the strip has been drawn again: nowhere when
// nothing moved, nowhere when the person scrolled it there themselves, and
// otherwise to the chat being talked in, sliding from the one they were in
// when that is still on the row.
function stripPlace() {
  var row = $('forkRow');
  panesToTheirPlace();
  var ids = forkIds().join(' ');
  var same = ids === STRIP.ids;
  var was = STRIP.active;
  var moved = was !== CHATS.active;
  // Nothing moved: the row stays exactly where it is, and a slide the person
  // made that the server has still to answer is still theirs. Clearing it
  // here, on a draw in between, is what threw the row back to the chat they
  // had slid away from when the answer came.
  if (!moved && same) return;
  var mine = STRIP.mine;
  STRIP.ids = ids;
  STRIP.active = CHATS.active;
  STRIP.mine = false;
  if (moved) STRIP.going = '';
  // Hidden behind the canvas there is nothing to measure; the pane coming
  // back is a resize, and that puts the chat being talked in in the middle.
  if (!row || !row.clientWidth) return;
  // The row moved there already, the moment it was pressed (`stripMove`).
  var placed = STRIP.placed;
  STRIP.placed = false;
  if (moved && placed) { row.scrollLeft = stripCentre($('chatSelf')); return; }
  if (moved && mine) return;
  var target = stripCentre($('chatSelf'));
  var from = was ? row.querySelector('.fork-pane[data-chat="' + was + '"]') : null;
  if (moved && from) {
    row.scrollLeft = stripCentre(from);
    stripSlide(row, target);
    return;
  }
  row.scrollLeft = target;
}

// Where the row has to be scrolled to for this card to stand in the middle,
// or as near the middle as the ends of the row let it.
function stripCentre(card) {
  var row = $('forkRow');
  if (!card || !row) return 0;
  var most = Math.max(0, row.scrollWidth - row.clientWidth);
  return Math.min(most, Math.max(0, card.offsetLeft - (row.clientWidth - card.offsetWidth) / 2));
}

function stripSlide(row, left) {
  if (row.scrollTo) {
    try { row.scrollTo({ left: left, behavior: 'smooth' }); return; } catch (err) { /* old engines */ }
  }
  row.scrollLeft = left;
}

// Each chat on the path, one either way: the sideways stroke of a trackpad (below). The head's count
// and its two arrows that did the same (`forkNavPaint`) are gone since 20 December 2026: the bar on the
// left is the path.
/** @param {number} by */
function forkStep(by) {
  var at = forkAt(CHATS.active), to = at >= 0 ? FORKS.strip[at + by] : null;
  if (to) stripTo(to.id);
}

// Each card beside the one being talked in, scrolled where it was left, or
// at its end - the way a conversation is read - when it was never on screen.
function panesToTheirPlace() {
  var looks = document.querySelectorAll('.fork-pane .fork-look');
  for (var i = 0; i < looks.length; i++) {
    var t = looks[i].querySelector('[data-was="transcript"]');
    if (!t) continue;
    t.scrollTop = looks[i].__scroll != null ? looks[i].__scroll : t.scrollHeight;
  }
}

/* Closing a fork is this tab's own act, and nothing can refuse it: the
   server only works out the same strip from the same two ends
   (`close_fork` in rouh/runtime.py). So it is done here, the moment the
   strip has narrowed: the strip is shortened, and when the person was in the
   fork they are in the chat it came off, which is on this page already
   (`stripGo`). The server is told after, and its answer draws nothing.
   Until 23 October 2026 the page waited for that answer, and a list of the
   chats sent before it - with the fork still on the strip - laid it out
   again for a moment (Petar: "If I close a fork it disappears, but somehow
   reappears again afterwards for a moment"). A strip the server worked out
   before the close is passed over (`forkBehind`), and if the socket goes
   first the page asks for the strip it closed to when it is back, which is
   the strip on its screen (`hello`). */
function forkClose(id) {
  if (!id) return;
  var shut = forkAt(id), at = forkAt(CHATS.active);
  if (shut < 1 || at < 0) { send({ type: 'close_fork', id: id }); return; }
  var back = FORKS.strip[shut - 1].id, inside = at >= shut;
  var left = FORKS.strip.slice(0, shut);
  var done = function () {
    // In the fork, and the chat it came off not on this page to move to:
    // the server's answer brings it.
    if (inside && !stripGo(back, left)) { send({ type: 'close_fork', id: id }); return; }
    if (!inside) {
      FORKS.strip = left.length > 1 ? left : [];
      forksPaint();
      forkMarksDraw();
      forkBtnPaint();
      addrTouch();
    }
    send({ type: 'close_fork', id: id });
  };
  var cards = STRIP.moving ? null : stripCards();
  if (!cards) { done(); return; }
  stripMove({ dest: cards[inside ? shut - 1 : at], going: cards.slice(shut), coming: null,
              count: shut, index: inside ? shut - 1 : at, go: inside ? back : '', after: done });
}

/* ---------- the strip moves the moment it is pressed ----------

   Petar, 21 October 2026 (fr_74e2f2bd025d), of closing a fork: "it should
   immediately close and slide over to the previous (parent) chat. And it
   should slide over, not jump", and then, of the slide that did that: "it
   feels like it stays open and then it disappears and things change. can we
   make it instead reduce width to 0 without crunching the contents ... also
   can you make the opposite true? when I click a fork it should immediately
   expand to the right by expanding width of the side chat ... a loading
   circle inside can appear, but the visuals and mechanics should be
   immediate and intuitive."

   So every press that changes the strip moves it at once, in one movement,
   from where it is to where the server's answer will put it
   (`stripMove`): a fork closed narrows to nothing where it stands, with
   everything after it, while the chat it came off slides into its place; a
   fork opened widens from nothing beside the chat it comes off, while that
   chat slides aside; a chat of the strip pressed slides into the middle.
   What is in a card keeps its width as the card narrows or widens, and the
   card cuts it off (`.strip-sized` in app.css). The server's answer is held
   until the movement is over (`holdMessages`), and then puts the real chat
   exactly where its card has got to (`STRIP.placed`), so nothing moves
   again. A fork being opened is its question and a sign that the answer is
   on its way, or a ring while the chat is read, until it arrives
   (`forkComing`). With no answer the strip is put back as it was. */

//: How long the strip takes to get there, the way a sheet moves on iOS.
var MOVE_MS = 320;

function forkAt(id) {
  for (var i = 0; i < FORKS.strip.length; i++) if (FORKS.strip[i].id === id) return i;
  return -1;
}

// The cards of the strip on screen, in its order, or null when it is not
// on screen as the page has it.
function stripCards() {
  var col = $('chatCol'), row = $('forkRow');
  if (!col || !row || !col.classList.contains('stripped') || !row.clientWidth || ADDR.front) return null;
  // Strips are not cards a chat slides along: a press there opens the chat
  // at once (`forkStrip`).
  if (!forkWholeRow()) return null;
  var cards = Array.prototype.slice.call(
    row.querySelectorAll('#forkLeft > .fork-pane, #chatSelf, #forkRight > .fork-pane'));
  return cards.length === FORKS.strip.length ? cards : null;
}

/* Opening: a fork just sent (`text`), or one marked in this chat (`mark`),
   widens in on the right of the chat it comes off, and whatever was on the
   right of that chat narrows away. Says whether the strip is moving. */
function forkComeNow(how) {
  var row = $('forkRow'), col = $('chatCol'), self = $('chatSelf'), right = $('forkRight');
  if (!row || !col || !self || !right || ADDR.front || !CHATS.active) return false;
  if (!forkWholeRow()) return forkStripComing(how);
  var was = col.classList.contains('stripped');
  var at = was ? forkAt(CHATS.active) : 0;
  if (at < 0) return false;
  if (!was) {
    // One chat alone is not a row of cards yet: it is made one, as wide as
    // the column, for the new card to come in beside.
    stripVar(col, '--strip-room', '0px');
    col.classList.add('stripped');
  }
  var cards = was ? stripCards() : (row.clientWidth ? [self] : null);
  if (!cards) {
    if (!was) col.classList.remove('stripped');
    return false;
  }
  // The chat a fork is sent from is not answering it: the dots `sendTyped`
  // put up here belong to the fork, and are drawn in its card.
  if (how.text) hideTyping();
  var pane = forkComing(how);
  right.hidden = false;
  right.insertBefore(pane, right.firstChild);
  return stripMove({
    dest: pane, going: cards.slice(at + 1), coming: pane,
    count: at + 2, index: at + 1, go: how.mark ? how.mark.id : '',
    until: ['chat_switched'], stop: ['fork_refused'], most: 6000
  });
}

/* The movement itself. `dest` is the card of the chat that is to be the
   one talked in, which ends up where the strip the answer brings puts it:
   `count` cards, it the `index`th. Everything is worked out from that
   strip: how much of a chat beside it shows (`forkRoomFor`), how much wider
   the conversation's track is at a desk (`forkRoom`), and so where that
   card stands. Each frame moves all of them the same share of the way. */
function stripMove(p) {
  var row = $('forkRow'), col = $('chatCol'), app = $('app');
  if (!row || !col) return false;
  var desk = !narrow();
  var gap = forkPx('--strip-gap');
  var room0 = parseFloat(col.style.getPropertyValue('--strip-room')) || 0;
  var room1 = forkRoomFor(p.count);
  var reserve0 = desk ? FORKS.reserve || 0 : 0, reserve1 = desk ? room1 : 0;
  var rowW1 = row.clientWidth + reserve1 - reserve0, card1 = rowW1 - room1;
  var off1 = p.index * (card1 + gap);
  var most1 = Math.max(0, p.count * card1 + (p.count - 1) * gap - rowW1);
  var x1 = p.count > 1 ? off1 - Math.min(most1, Math.max(0, off1 - (rowW1 - card1) / 2)) : 0;
  var x0 = p.dest.offsetLeft - row.scrollLeft;
  // A track getting wider is set as it will be, so that it is held at a
  // width in pixels, which the frames below then widen it to; one getting
  // narrower is narrowed by them and set by the answer.
  if (reserve1 > reserve0) forkRoom(room1);
  if (app) app.classList.add('strip-moving');
  var going = p.going.map(function (c) {
    var w = c.offsetWidth;
    c.classList.add('strip-sized');
    c.style.setProperty('--sized-w', w + 'px');
    return w;
  });
  if (p.coming) {
    p.coming.classList.add('strip-sized');
    p.coming.style.setProperty('--sized-w', card1 + 'px');
  }
  STRIP.moving = true;
  STRIP.placed = true;
  // The row coming to rest on that chat is not the person asking to open
  // it (`stripSettled`): the press is what opens it.
  STRIP.going = p.go || '';
  // Opening a fork waits for the server, which makes it; nothing else does.
  if (p.until) holdMessages({ most: p.most, until: p.until, stop: p.stop, undo: stripUndo });
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var t0 = now(), took = reduce ? 0 : MOVE_MS;
  function at(a, b, e) { return a + (b - a) * e; }
  function frame() {
    var t = took ? Math.min(1, (now() - t0) / took) : 1;
    var e = 1 - Math.pow(1 - t, 3);
    if (room1 !== room0) stripVar(col, '--strip-room', at(room0, room1, e) + 'px');
    if (desk && reserve1 !== reserve0) stripVar(document.documentElement, '--fork-w', at(reserve0, reserve1, e) + 'px');
    for (var i = 0; i < p.going.length; i++) p.going[i].style.flex = '0 0 ' + going[i] * (1 - e) + 'px';
    if (p.coming) p.coming.style.flex = '0 0 ' + card1 * e + 'px';
    row.scrollLeft = p.dest.offsetLeft - at(x0, x1, e);
    if (t < 1) { window.requestAnimationFrame(frame); return; }
    if (app) app.classList.remove('strip-moving');
    if (p.coming) {
      p.coming.classList.remove('strip-sized');
      p.coming.style.flex = '';
    }
    STRIP.moving = false;
    if (p.until) heldMoved();
    forkDrawLater();
    if (p.after) p.after();
  }
  frame();
  return true;
}

// What a movement did to the strip, undone, before it is laid out again.
function stripSettle() {
  var row = $('forkRow');
  if (!row) return;
  var sized = row.querySelectorAll('.strip-sized');
  for (var i = 0; i < sized.length; i++) {
    sized[i].classList.remove('strip-sized');
    /** @type {HTMLElement} */ (sized[i]).style.flex = '';
    /** @type {HTMLElement} */ (sized[i]).style.removeProperty('--sized-w');
  }
  stripVar(document.documentElement, '--fork-w', (FORKS.reserve || 0) + 'px');
}

// No answer came: the strip as the page last heard it.
function stripUndo() {
  STRIP.placed = false;
  STRIP.going = '';
  forksPaint();
}

export { stripHere, stripTo, STRIP, stripPlace, stripCentre, stripSlide, forkStep, panesToTheirPlace, forkClose,
  forkAt, forkComeNow, stripSettle };
