/* Rouh's page, the chats: every chat of the strip, kept as it is. A chat taken off the screen
 * whole, what arrives for it meanwhile, and putting it back with that handed over.
 *
 * Part of app/chats.js until 2 January 2027, and reached from there still: this module runs just
 * before it, and at its top level only makes its own variables.
 */
import 'app/runs.js';
import { shared } from 'app/shared.js';
import { $, now } from 'app/helpers.js';
import { handleMessage, S } from 'app/socket.js';
import { endTurnOnScreen, putBack, showStop, T, transcriptEl, turnIsRunning,
  updateJump } from 'app/transcript.js';
import { CARDS } from 'app/cards.js';
import { ADDR } from 'app/address.js';
import { sendUploaded } from 'app/controls.js';
import { FORKS, chatById } from 'app/chats.js';
import { forkBtnPaint } from 'app/chats_box.js';

/* ---------- every chat of the strip, kept as it is ----------

   Petar, 26 September 2026 (fr_a3aadda7007c): "As I scroll left and right
   between the chats they reload ... No such loading should be happening.
   Parent chats and children for that matter should stay as they are ... as
   I was waiting for a response on a child chat, I saw tool calls and I went
   to reread parent and when I came back the list of tool calls was missing
   - which is a sign of loaded chat anew."

   Sliding to another chat of the strip used to empty the conversation and
   read the next one back from the server, and a turn still running in the
   one left was then only the words it had written so far. Now the chat
   slid away from is kept: the conversation itself, not a copy - its
   bubbles, the tool lines and the half-written answer of a turn still
   running, its cards, how far it was scrolled - and the turn's own state,
   and what was typed or attached in its box (`forkPark`). The server goes
   on sending whatever a turn writes in any chat of the strip (`Turn.tabs`
   in rouh/runtime.py), and what arrives for a kept chat is held in the
   order it came (`forkHold`). Slid back, the chat is put back exactly as it
   was (`forkResume`) and what was held is handed over as though it were
   arriving that moment (`forkReplay`), so an answer that finished off
   screen is there, whole, with every tool it ran.

   A chat of the strip not shown on this page since it was loaded has
   nothing kept, and is read back from the server the first time. So is a
   kept one that stopped hearing about itself - the socket went away, or it
   was closed off the strip - when something happened in it meanwhile. */

// The page's own record of the turn on screen, which goes with the chat.
var PARK_S = ['busy', 'state', 'stopped', 'textDone', 'tools', 'turn', 'turnSign', 'turnAsked'];
//: A chat kept for longer than this many messages is read back instead: an
//: answer streamed for an hour off screen is not worth holding word by word.
var HOLD_MOST = 20000;
//: What is never held. The sound of a turn is this tab's and went with the
//: move (`stopPlayback`); an answer to a press is for the chat pressed in.
var HOLD_NOT = { audio_start: 1, audio_end: 1, answer_chat: 1 };

// The chat on screen, taken off it and kept whole.
function forkPark(id) {
  var t = transcriptEl();
  if (!id || !t || ADDR.front) return;
  var chat = chatById(id);
  var box = document.createElement('div');
  box.className = 'fork-parked';
  var kept = {
    box: box,
    T: {}, S: {}, retry: shared.RETRY, versions: shared.VERSIONS, stick: shared.stick,
    scroll: t.scrollTop,
    // And how far above its end that was, which is what is put back: older
    // messages and cards read in above it while it is kept move its top, not
    // its end (`putBack`).
    above: Math.max(0, t.scrollHeight - t.scrollTop - t.clientHeight),
    // A page of its older cards on its way now is dropped, and asked for
    // again when it is back.
    cards: { oldest: CARDS.oldest, more: CARDS.loading ? true : CARDS.more },
    messages: chat ? Number(chat.messages) : -1,
    // Its forks' marks and whether it may be forked empty, for when it is
    // slid back to before the server has said (`stripGo`).
    marks: FORKS.marks, bare: FORKS.bare,
    held: [], stale: false
  };
  var k;
  for (k in T) if (Object.prototype.hasOwnProperty.call(T, k)) kept.T[k] = T[k];
  for (k = 0; k < PARK_S.length; k++) kept.S[PARK_S[k]] = S[PARK_S[k]];
  // A fork just sent from this chat: the answer the page is waiting on is
  // the fork's. Fork cannot be pressed while this chat is answering, so this
  // one is not, and back on it Stop showed until it was read again.
  if (FORKS.typed && FORKS.typed.from === id) kept.S.busy = false;
  while (t.firstChild) box.appendChild(t.firstChild);
  // Kept as it is, and shown as it is beside the chat being talked in
  // (`forkLook`), so nothing in it may answer to the page's own names: a
  // kept "Loading what came before" would be found before the real one.
  var named = box.querySelectorAll('[id]');
  for (k = 0; k < named.length; k++) {
    named[k].setAttribute('data-parked-id', named[k].id);
    named[k].removeAttribute('id');
  }
  // Nothing the page does next may reach into what was kept: settling the
  // screen for the chat arriving takes down the sign and the empty bubble of
  // whatever turn the record points at, and that is the kept one's. So the
  // record starts again as wiping the conversation leaves it.
  for (k in T) if (Object.prototype.hasOwnProperty.call(T, k)) T[k] = null;
  T.now = { turn: 0, root: 0 };
  T.heard = false;
  shared.RETRY = null;
  shared.VERSIONS = {};
  CARDS.gen++;
  CARDS.loading = false;
  // Its box went first, to the chat arriving: what is typed in one chat of
  // the strip is that chat's, and is not sent in the next (`boxGo`).
  forkBtnPaint();
  FORKS.parked[id] = kept;
}

// The chat a `chat_switched` opens, put back as it was kept, when it was.
// Answers what was held for it, or null when it is to be read back instead.
/** @param {import('./protocol').FromServer<'chat_switched'>} m */
function forkResume(m) {
  var id = m.chat && m.chat.id;
  var kept = id ? FORKS.parked[id] : null;
  if (!kept) return null;
  delete FORKS.parked[id];
  // It stopped hearing about itself while it was kept (`forkKeptFollow`).
  // Only a chat nothing happened in since - no turn running in it, and as
  // many messages as it had - is still what the server holds.
  if (kept.stale && (m.running || Number(m.chat.messages) !== kept.messages)) return null;
  var t = transcriptEl();
  if (!t) return null;
  t.innerHTML = '';
  var named = kept.box.querySelectorAll('[data-parked-id]');
  for (var n = 0; n < named.length; n++) {
    named[n].id = named[n].getAttribute('data-parked-id') || '';
    named[n].removeAttribute('data-parked-id');
  }
  // The very nodes, moved back: nothing is drawn again.
  while (kept.box.firstChild) t.appendChild(kept.box.firstChild);
  var k;
  for (k in T) if (Object.prototype.hasOwnProperty.call(T, k)) delete T[k];
  for (k in kept.T) if (Object.prototype.hasOwnProperty.call(kept.T, k)) T[k] = kept.T[k];
  for (k = 0; k < PARK_S.length; k++) S[PARK_S[k]] = kept.S[PARK_S[k]];
  // A kept turn has been quiet on this screen for as long as it was off it,
  // which is not the quiet the watchdog is for.
  S.turnSign = now();
  shared.RETRY = kept.retry;
  shared.VERSIONS = kept.versions;
  shared.stick = kept.stick;
  CARDS.gen++;
  CARDS.oldest = kept.cards.oldest;
  CARDS.more = kept.cards.more;
  CARDS.loading = false;
  CARDS.keepCanvas = false;
  var b = $('sendBtn');
  if (b) b.disabled = false;
  forkBtnPaint();
  showStop();
  updateJump();
  // At the very end of it, whatever was being read when it was left. Petar,
  // 5 December 2026: back on the chat a fork came off "I am at the very top
  // where there are random canvas items. I should be always at the very
  // bottom." Until then the place it was left was put back, measured from its
  // end at the width it was left at, which on a phone was a screen or more up,
  // among the cards of earlier answers.
  putBack(0, true);
  return kept.held;
}

// Something for a chat of the strip that is not the one on screen.
function forkHold(m) {
  var kept = FORKS && FORKS.parked[m.chat];
  if (!kept || kept.stale || HOLD_NOT[m.type]) return;
  if (kept.held.length >= HOLD_MOST) { kept.stale = true; kept.held = []; return; }
  kept.held.push(m);
}

function forkKeptStale() {
  if (!FORKS) return;
  for (var id in FORKS.parked) FORKS.parked[id].stale = true;
}

//: How many chats are kept at most, on the strip or off it.
var KEPT_MOST = 8;

/* The kept chats, after the strip has been told again. One still on it
   takes the count of messages the strip gives it, which is how many its
   conversation and what is held for it hold between them. One that has
   come off it - closed, with the forks under it - is kept too, but nothing
   arrives for it any more, so it is stale: opened again from its mark with
   nothing having happened in it, it comes back as it was, tool lines and
   all, which reading it back would not draw. The oldest to come off go
   first when more are kept than `KEPT_MOST`. */
function forkKeptFollow() {
  var rows = {}, off = [], id;
  for (var i = 0; i < FORKS.strip.length; i++) rows[FORKS.strip[i].id] = FORKS.strip[i];
  for (id in FORKS.parked) {
    var kept = FORKS.parked[id];
    if (rows[id]) {
      if (!kept.stale) kept.messages = Number(rows[id].messages);
      kept.off = 0;
    } else {
      kept.stale = true;
      if (!kept.off) kept.off = now();
      off.push(id);
    }
  }
  off.sort(function (a, b) { return FORKS.parked[a].off - FORKS.parked[b].off; });
  var many = Object.keys(FORKS.parked).length;
  for (var k = 0; k < off.length && many > KEPT_MOST; k++, many--) delete FORKS.parked[off[k]];
}

// What was held for the chat just slid back, handed over in order. Then the
// turn on screen is what the server says it is at the switch: a turn the
// chat was left in the middle of, and whose end was never held because it
// happened here - the chat a fork was sent from, waiting on nothing - ends.
/** @param {import('./protocol').FromServer<'chat_switched'>} m */
function forkReplay(m) {
  var held = FORKS.resumed;
  FORKS.resumed = null;
  if (!held) return;
  for (var i = 0; i < held.length; i++) {
    try {
      handleMessage(held[i]);
    } catch (err) {
      console.error('rouh: a held "' + held[i].type + '" could not be handled:', err);
    }
  }
  // Not after a move of this page's own, which knows nothing of the turn yet:
  // the server's answer to it says, and a turn left running here is still
  // running (`stripGo`).
  if (!m.local && !m.running && turnIsRunning()) endTurnOnScreen();
  // An upload that finished while the chat was kept, with Send pressed
  // before it did, goes now.
  sendUploaded();
}

export { forkPark, forkResume, forkHold, forkKeptStale, forkKeptFollow, forkReplay };
