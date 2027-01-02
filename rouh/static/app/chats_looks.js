/* Rouh's page, the chats: a chat beside the one on screen, as it looks. Asking the server for
 * what is in it, the copy of the chat's frame it is drawn in, and the card of a sub-chat that is
 * still being opened.
 *
 * Part of app/chats.js until 2 January 2027, and reached from there still: this module runs just
 * before it, and at its top level does nothing.
 */
import 'app/runs.js';
import { $, el } from 'app/helpers.js';
import { send } from 'app/socket.js';
import { drawTranscriptInto, drawWords } from 'app/transcript.js';
import { boxWords } from 'app/controls.js';
import { CHATS, FORKS, forkName, forkIds } from 'app/chats.js';

/* ---------- each chat beside this one, whole ----------

   Petar, 15 October 2026 (fr_60918f90d0bb): "There is a snap and after the
   snap some refresh happens. Can we not have it?" A chat beside this one
   that had not been on screen since the page loaded was drawn on its card
   from the last few things said in it, in words only, and slid onto it was
   read back from the server in its place: tool lines, the lines under each
   message and its own forks' marks arrived after the snap, all at once. So
   each one is asked for whole the moment it is beside this one
   (`peek_chat`), and its card is drawn from that by the same hand that
   draws it when it is slid onto (`drawTranscriptInto`). */

// Whether what was had of this chat is the chat as the strip has it now.
function forkPeekFresh(chat) {
  var peek = FORKS.peeks[chat.id];
  return !!peek && peek.messages === Number(chat.messages);
}

/** @param {any} chat a chat of the strip */
function forkPeekAsk(chat) {
  if (!chat || !chat.id || forkPeekFresh(chat)) return;
  var kept = FORKS.parked[chat.id];
  if (kept && !kept.stale && !kept.held.length) return;
  var want = chat.id + ' ' + Number(chat.messages);
  if (FORKS.peeking[chat.id] === want) return;
  FORKS.peeking[chat.id] = want;
  send({ type: 'peek_chat', id: chat.id });
}

// What was had of chats no longer on the strip goes.
function forkPeeksFollow() {
  var on = {}, id;
  for (var i = 0; i < FORKS.strip.length; i++) on[FORKS.strip[i].id] = true;
  for (id in FORKS.peeks) if (!on[id]) delete FORKS.peeks[id];
  for (id in FORKS.peeking) if (!on[id]) delete FORKS.peeking[id];
}

/** @param {import('./protocol').FromServer<'chat_peek'>} m */
function forkPeeked(m) {
  if (!m || !m.id) return;
  var chat = null;
  for (var i = 0; i < FORKS.strip.length; i++) if (FORKS.strip[i].id === m.id) chat = FORKS.strip[i];
  if (!chat) return;
  FORKS.peeks[m.id] = { messages: Number(m.messages), transcript: m.transcript || [], marks: m.marks || [] };
  // Its card, drawn again from it where it stands, at the end of its
  // conversation, the way the chat is read when it is slid onto.
  var pane = document.querySelector('.fork-pane[data-chat="' + m.id + '"]');
  var old = pane && pane.querySelector(':scope > .fork-look');
  if (!pane || !old || !forkPeekFresh(chat)) return;
  var look = forkLook(chat);
  look.setAttribute('inert', '');
  look.setAttribute('aria-hidden', 'true');
  pane.replaceChild(look, old);
  var t = look.querySelector('[data-was="transcript"]');
  if (t) t.scrollTop = t.scrollHeight;
}

/* The frame a chat beside this one is drawn in: the chat on screen's head
   and box, and its conversation's scroller with nothing in it. Every id is
   renamed, so nothing the page looks up by id finds the copy instead of the
   real thing (a few looks keyed by id are given again by `data-was` in
   app.css), and no frame or player is carried along.

   Never the conversation itself. Until 23 October 2026 every move along the
   strip copied the whole of the chat on screen, every message and card of
   it, once for its card and again for each card drawn from that copy, and
   the page stood still while it did (Petar: "something takes a long time to
   load and refresh, and blocks my mouse for input and typing"). A chat
   beside this one is shown with its own conversation, the very nodes, moved
   (`forkLook`). */
/** @returns {any} */
function forkCopy() {
  var self = $('chatSelf');
  if (!self) return el('div');
  var copy = /** @type {HTMLElement} */ (cloneBut(self, $('transcript')));
  copy.removeAttribute('id');
  // And nothing of a movement it was taken in the middle of (`stripMove`).
  copy.removeAttribute('style');
  copy.className = 'fork-look';
  var named = copy.querySelectorAll('[id]');
  for (var i = 0; i < named.length; i++) {
    named[i].setAttribute('data-was', named[i].id);
    named[i].removeAttribute('id');
  }
  var gone = copy.querySelectorAll('iframe, video, audio, .fork-x, .panel-hide');
  for (i = 0; i < gone.length; i++) gone[i].remove();
  var typed = copy.querySelectorAll('textarea');
  for (i = 0; i < typed.length; i++) /** @type {HTMLTextAreaElement} */ (typed[i]).value = '';
  var off = copy.querySelectorAll('[data-was="jumpLatest"], [data-was="mineJump"], [data-was="liveLine"], [data-was="stopBtn"], [data-was="attachRow"]');
  for (i = 0; i < off.length; i++) /** @type {HTMLElement} */ (off[i]).hidden = true;
  // Send as it stands in a chat with nobody waiting on an answer.
  var sendIt = /** @type {HTMLButtonElement|null} */ (copy.querySelector('[data-was="sendBtn"]'));
  if (sendIt) { sendIt.disabled = false; sendIt.hidden = false; }
  return copy;
}

// A node and everything in it but what is inside `skip`, which is copied empty.
/** @param {Node} node @param {Node|null} skip @returns {Node} */
function cloneBut(node, skip) {
  var copy = node.cloneNode(false);
  if (node === skip) return copy;
  for (var kid = node.firstChild; kid; kid = kid.nextSibling) copy.appendChild(cloneBut(kid, skip));
  return copy;
}

/* One chat beside the one being talked in, as it looks. The copy kept when
   the person left it, while nothing has been said in it since; otherwise
   the conversation's own frame with this chat's last things said drawn in
   it, which is what a chat never opened on this page looks like. */
function forkLook(chat) {
  var kept = FORKS.parked[chat.id];
  var look = forkCopy();
  var t = look.querySelector('[data-was="transcript"]');
  var peek = forkPeekFresh(chat) ? FORKS.peeks[chat.id] : null;
  // The chat as it was left, itself, when nothing has happened in it since
  // or there is nothing fresher to draw it from.
  if (t && kept && (!kept.stale && !kept.held.length || !peek)) {
    t.innerHTML = '';
    t.appendChild(kept.box);
    look.__scroll = kept.scroll;
    // Its fork lines as the strip stands now.
    var marks = kept.box.querySelectorAll('.fork-mark');
    for (var k = 0; k < marks.length; k++) {
      var open = forkIds().indexOf(marks[k].getAttribute('data-fork')) >= 0;
      marks[k].classList.toggle('is-open', open);
    }
    var box = /** @type {HTMLTextAreaElement|null} */ (look.querySelector('textarea[data-was="input"]'));
    if (box) box.value = boxWords(chat.id);
  } else if (t && peek) {
    t.innerHTML = '';
    t.appendChild(el('p', 'stream-title', forkName(chat.id)));
    drawTranscriptInto(t, peek.transcript, peek.marks);
  } else if (t) {
    t.innerHTML = '';
    t.appendChild(el('p', 'stream-title', forkName(chat.id)));
    var lines = chat.said || [];
    for (var i = 0; i < lines.length; i++) {
      var mine = lines[i].role === 'user';
      var turn = el('div', 'turn ' + (mine ? 'user' : 'assistant'));
      turn.appendChild(el('div', 'turn-who', mine ? 'You' : 'Rouh'));
      var body = el('div', 'turn-body');
      turn.appendChild(body);
      drawWords(body, lines[i].text);
      t.appendChild(turn);
    }
  }
  // Its own head: the fork it is, or nothing but the two acts.
  forkHeadInto(look, forkName(chat.id), chat.fork_of || '');
  var dots = look.querySelector('[data-was="chatMenuBtn"]');
  if (dots) dots.hidden = chat.id === CHATS.general && !chat.fork_of;
  var project = look.querySelector('[data-was="crumbProject"]');
  if (project) project.hidden = true;
  return look;
}

/* A copy's head as a fork's own is (`showCrumb`): the fork glyph, and its name after it. Nothing of either for a chat
   that is not a fork. */
function forkHeadInto(look, name, of) {
  var chip = look.querySelector('[data-was="crumbFork"]');
  if (chip) chip.hidden = !of;
  // Every chat's head is its own name (Petar, 1 December 2026), so a copy beside
  // the one talked in says its own, never the name the copy was taken with, and
  // none of what the active chat belongs to.
  var title = look.querySelector('[data-was="crumbTitle"]');
  if (title) { title.textContent = name; title.hidden = !name; }
  var up = look.querySelectorAll('[data-was="crumbParent"], [data-was="crumbParentSep"]');
  for (var i = 0; i < up.length; i++) /** @type {HTMLElement} */ (up[i]).hidden = true;
}

/* A fork being opened, until it is there: the conversation's own frame,
   with its head saying it is a fork of this chat, and in it what was asked
   and the answer's dots, or a ring while it is read back. One that was on
   this page before and has not changed since is the copy kept of it. */
function forkComing(how) {
  var mk = how.mark;
  var pane = el('div', 'fork-pane is-coming');
  if (mk) pane.setAttribute('data-chat', mk.id);
  pane.setAttribute('aria-hidden', 'true');
  var row = mk ? Object.assign({}, FORKS.rows[mk.id] || {}, { id: mk.id, fork_of: CHATS.active,
                                 messages: mk.messages, title: mk.title }) : null;
  var kept = mk && FORKS.parked[mk.id];
  var look;
  if (row && kept && !kept.stale) {
    look = forkLook(row);
  } else {
    look = forkCopy();
    var t = look.querySelector('[data-was="transcript"]');
    if (t) {
      t.innerHTML = '';
      // Its name as its mark has it, which is not on the strip to be looked
      // up (`forkName`). A fork just made has none yet, and is called what
      // the server calls a chat with none (`conversations.UNTITLED`).
      t.appendChild(el('p', 'stream-title', mk ? mk.title || '\uD83D\uDCAC New chat' : '\uD83D\uDCAC New chat'));
      var asked = how.text || (mk && String(mk.asked || '').trim()) || '';
      if (asked) {
        var turn = el('div', 'turn user');
        turn.appendChild(el('div', 'turn-who', 'You'));
        var body = el('div', 'turn-body');
        turn.appendChild(body);
        drawWords(body, asked);
        t.appendChild(turn);
      }
      if (how.text) {
        // The answer to it, on its way, as it is drawn in the fork.
        var typing = el('div', 'turn assistant typing');
        typing.appendChild(el('div', 'turn-who', 'Rouh'));
        var dots = el('div', 'turn-body');
        for (var i = 0; i < 3; i++) dots.appendChild(el('span', 'dot'));
        typing.appendChild(dots);
        t.appendChild(typing);
      } else {
        t.appendChild(el('div', 'fork-loading'));
      }
    }
    forkHeadInto(look, mk ? mk.title || '\uD83D\uDCAC New chat' : '\uD83D\uDCAC New chat', CHATS.active);
    var menu = look.querySelector('[data-was="chatMenuBtn"]');
    if (menu) menu.hidden = true;
    var project = look.querySelector('[data-was="crumbProject"]');
    if (project) project.hidden = true;
  }
  look.setAttribute('inert', '');
  look.setAttribute('aria-hidden', 'true');
  pane.appendChild(look);
  return pane;
}

export { forkPeekFresh, forkPeekAsk, forkPeeksFollow, forkPeeked, forkLook, forkComing };
