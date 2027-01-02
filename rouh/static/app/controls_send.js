/* Rouh's page, sending what is in the message box.
 *
 * Send and Fork, a Send that waits for an upload, a suggested reply pressed, a message written
 * before its conversation was there, and the box on Chats, which starts a new chat. Out of
 * app/controls.js, which wires the form. It makes only its own variables when it runs.
 */
import { shared } from 'app/shared.js';
import { $, chatsListOn, el } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { S, send, tabChatWanted } from 'app/socket.js';
import { endUtterance } from 'app/voice.js';
import { setState } from 'app/orb.js';
import { closeAssistant, drawWaiting, drawWords, dropPartial, fitActs, newTurn, markChosenReply, scrollDown,
  setBusy, showStop, T } from 'app/transcript.js';
import { askPageNow } from 'app/runs.js';
import { CHATS, forkComeNow, FORKS } from 'app/chats.js';
import { ADDR, FRESH, freshAsk, freshChatFirst } from 'app/address.js';
import { attReady, attUploading, clearAttachments, drawAttachments, drawTurnFiles, filesForget, PICS,
  sendPicture } from 'app/attachments.js';
import { input } from 'app/controls.js';
import { growInput, boxSent, boxBack, BOX_NEW, BOX_OF, boxComing, boxGive } from 'app/controls_box.js';

/* `asFork` is Fork beside Send, or Cmd+Enter (Ctrl+Enter off a Mac, and
   Cmd/Ctrl+Shift+Enter as well): the same words, asked
   in a new fork of this chat instead of in it (`rouh/forks.py`). The fork
   opens in every tab, and this one draws the words there once it has
   (`forkTypedArrived`), the way it draws them here for Send. */

var SEND_SOON = 0;
/* A Send that waited for an upload, now that nothing is going up. */
function sendUploaded() {
  if (!shared.sendWhenUploaded || attUploading() || boxComing()) return;
  // The file is up before this page is connected again, when Rouh was away: the message waits for that too.
  if (!S.readyHere || S.switching || !S.ws || S.ws.readyState !== WebSocket.OPEN) {
    clearTimeout(SEND_SOON);
    SEND_SOON = window.setTimeout(sendUploaded, 500);
    return;
  }
  var fork = shared.sendWhenUploaded === 'fork';
  shared.sendWhenUploaded = false;
  sendTyped(fork);
}

/* Send with no words and no file that went up: said when a file is what is in the box, or it looks broken. */
function sendNothing() {
  if (!shared.attached.length) return;
  notify(shared.attached.length === 1 ? 'That file did not upload.'
    : 'Those files did not upload.', { tone: 'warning', now: true });
}

function sendTyped(asFork) {
  asFork = asFork === true;
  var text = input.value.trim();
  // "/repro colors" (or noorb, noblur, nomask, zbody, all, off): the test switches of index.html,
  // kept on this phone across reloads, for a home-screen app that has no address bar to type #repro= in.
  var repro = /^\/repro\s+([a-z][a-z+,\s-]*)$/i.exec(text);
  var switches = /** @type {any} */ (window).RouhRepro;
  if (repro && switches) {
    // Cleared the way typing would clear it, so the kept unsent words (app/first_week.js) are cleared too.
    input.value = ''; input.dispatchEvent(new Event('input')); growInput(); switches.set(repro[1]); return;
  }
  // On Chats, the list of every chat, the box starts a new chat with what is in it (`listSend`).
  // Cmd+Enter too: a sub-chat would be one of the chat behind the list, which is not on the screen.
  if (chatsListOn()) { listSend(); return; }
  // The box is asking for a picture rather than a reply.
  if (PICS.on && !asFork) { sendPicture(); return; }
  // The chat just pressed is still opening: the message waits in its box and goes once it is on the screen,
  // never into the one being left.
  if ((input.value.trim() || shared.attached.length) && boxComing()) {
    shared.sendWhenUploaded = asFork ? 'fork' : true;
    notify('Sending as soon as the chat opens.', { tone: 'info', now: true });
    return;
  }
  var files = attReady();
  // A message can be a screenshot with nothing typed under it. One still going up is waited for
  // (below), and one that did not go up says so: Send never does nothing while there is something in the box.
  if (!text && !files.length && !attUploading()) { sendNothing(); return; }
  // Sent before the conversation it is for is on the screen: it is held, on
  // the screen as the person's own, and goes the moment it is (`earlyHold`).
  // With a file still going up it waits for that instead, below: the words never go without it.
  if (!asFork && text && !files.length && !attUploading() && !conversationUp()) { earlyHold(text, shared.chiefPick(text)); return; }
  // Sent while an answer is being written, it waits for the model to read it
  // at its next step rather than stopping the answer (`drawWaiting`). A fork
  // is a new chat asked from this one as it stands, which it does not yet.
  var steer = S.busy && !asFork;
  if (S.busy && asFork) return;
  // A fork is of a chat with something in it, and Fork is only drawn in one.
  // The keys can still be pressed in an empty one, and a press that does
  // nothing has to say why.
  if (asFork && ($('forkBtn').hasAttribute('data-cannot') || ADDR.front)) {
    notify('There is nothing in this chat to fork yet. Send it as it is, and fork from the answer.',
      { tone: 'warning' });
    return;
  }
  // Nothing has been said at the front door yet, so there is no conversation
  // for this to go into. Saying it opens one, and then this runs again with
  // the box exactly as the person left it (see 10g).
  if (freshChatFirst(sendTyped)) return;
  // Something is still going up. Rather than refuse, remember that send was
  // pressed and go by itself the moment the last one settles.
  if (attUploading()) {
    shared.sendWhenUploaded = asFork ? 'fork' : true;
    notify('Sending as soon as the upload finishes.', { tone: 'info', now: true });
    return;
  }
  var broken = shared.attached.length - files.length;
  // Each with the chat it went up to: one attached before this message started a new chat
  // went up to the chat the page was in then, and is found there (`Attachments.resolve`).
  var ids = files.map(function (a) { return a.session ? { id: a.id, session_id: a.session } : a.id; });
  /** @type {import('./protocol').ToServer<'fork'> | import('./protocol').ToServer<'text'>} */
  var msg = asFork ? { type: 'fork', from: CHATS.active, text: text, attachments: ids }
    : { type: 'text', text: text, attachments: ids };
  // A fork starts with its parent's Chat Options as the person sees them, presses not yet saved included.
  var carried = asFork ? shared.forkOptions(String(CHATS.active || '')) : null;
  if (carried) /** @type {import('./protocol').ToServer<'fork'>} */ (msg).options = carried;
  // The page's own name for a message that waits, which the server says back
  // when the model has read it (`steer_taken`).
  var steerId = steer ? 's' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8) : '';
  if (steerId) /** @type {import('./protocol').ToServer<'text'>} */ (msg).steer = steerId;
  // An answer from a task's page goes with the words it was sent as, and
  // only while they are still those words (`taskSaidIt`).
  if (!asFork && shared.TYPED_ANSWER && shared.TYPED_ANSWER.text === text) {
    /** @type {import('./protocol').ToServer<'text'>} */ (msg).answers = shared.TYPED_ANSWER.answers;
  }
  shared.TYPED_ANSWER = null;
  // A suggested reply pressed under the last answer, while the words are still its words (`replyPickSend`).
  var pick = shared.REPLY_PICK;
  shared.REPLY_PICK = null;
  if (!asFork && pick && pick.text === text) {
    /** @type {import('./protocol').ToServer<'text'>} */ (msg).reply_pick = { offer: pick.offer, option: pick.option };
  }
  // The message Rouh drafted, or what the person made of it, and which of the two it is (app/chief.js).
  var drafted = shared.chiefPick(text);
  var saw = shared.chiefSaw();
  if (saw) msg.chief_saw = saw;
  if (drafted) msg.chief_pick = drafted;
  // The page open beside the chat, and what of it was selected or pointed at (`rouh/page_in_chat.py`): a
  // sub-chat's first message is about it as much as any other.
  var beside = askPageNow();
  if (beside) msg.page = beside;
  if (!asFork) {
    // And the screen it was sent from, Rouh's own address only (`rouh/fix_context.py`).
    /** @type {import('./protocol').ToServer<'text'>} */ (msg).where = (location.pathname + location.search).slice(0, 300);
  }
  if (!send(msg)) {
    notify('Not connected, so that message was not sent. It will not be queued.', { tone: 'error' });
    return;
  }
  if (broken > 0) {
    notify(broken + (broken === 1 ? ' file was' : ' files were') +
           ' not attached, so ' + (broken === 1 ? 'it was' : 'they were') + ' left out.', { tone: 'warning' });
  }
  input.value = '';
  growInput();
  // Sent, so whatever was kept of it as unsent is not (app/first_week.js, draft_kept).
  boxSent(text);
  endUtterance('typed', true);
  // One more of the person's own messages, for whoever counts them (app/mode_intro.js).
  document.dispatchEvent(new CustomEvent('rouh:said'));
  // The answer being written goes on being written above it.
  if (!steerId) closeAssistant();
  // The chips move from above the composer into the message, drawn from the
  // server's own copy so what is on screen is what was actually stored.
  /** @type {Array<{id: string, name: string, size: number, media_type: string, kind: string, session_id?: string}>} */
  var drawn = files.map(function (a) {
    return {
      id: a.id, name: a.name, size: a.size,
      media_type: a.media_type || '', kind: a.kind || 'file',
      session_id: a.session || undefined
    };
  });
  clearAttachments();
  if (asFork) {
    // Drawn in the fork, which is not open yet. Nothing else may be sent
    // meanwhile, the same as after Send. The files are kept under this
    // chat, where they were attached, so that is where the fork reads
    // them from: its own has none, and a picture read from there was a
    // broken one.
    var here = CHATS.active;
    drawn.forEach(function (f) { f.session_id = here; });
    FORKS.typed = { from: here, text: text, files: drawn };
    setBusy(true);
    // And it opens on the right now, not when the server has made it.
    forkComeNow({ text: text });
    return;
  }
  if (steerId) { drawWaiting(text, drawn, steerId); return; }
  drawTyped(text, drawn);
  if (pick && pick.text === text && T.typed) markChosenReply(T.typed.turn, pick.offer);
}

/* A suggested reply pressed under an answer (`repliesDraw` in app/transcript.js): its words go as the person's
   next message, exactly as if typed and sent, with which reply of which offer it was, so the server marks it
   chosen and tells the model (`rouh/suggested_replies.py`). Whatever was in the box is put back afterwards.
   Says whether it went. */
/** @param {number} offer @param {number} option @param {string} text */
function replyPickSend(offer, option, text) {
  var kept = shared.boxHis();
  shared.REPLY_PICK = { offer: offer, option: option, text: text };
  input.value = text;
  sendTyped();
  shared.REPLY_PICK = null;
  var went = input.value !== text;
  if (!went || kept) {
    input.value = kept;
    growInput();
    showStop();
    if (went) boxBack(kept);
  }
  return went;
}

/* Typed and sent before the conversation was there (23 October 2026).

   The box is on the screen from the very first paint, and the conversation
   comes when the handshake does. Petar could not tell whether what he typed
   in that moment would go to the right chat, and it did not go at all: the
   page said "Not connected, so that message was not sent", or, once the
   socket was open, sent it into whichever conversation the server opened
   before the address had been answered. So a message sent before then is
   held here, bound to the chat the address names, and drawn at once as the
   person's own, marked as sending. When that conversation is on the screen
   it is sent there, as if it had just been typed. If the page has by then
   gone somewhere else - another chat pressed meanwhile, or a chat that is
   not there any more - it is not sent anywhere: the words go back into the
   box, and the page says why. */
var EARLY = { list: /** @type {Array<{text: string, chat: string, path: string, turn: any, drafted: ReturnType<typeof shared.chiefPick>}>} */ ([]), timer: 0 };

// Whether a message sent now goes into the conversation the address names, or the chat just pressed.
function conversationUp() {
  return S.readyHere && !!S.ws && S.ws.readyState === WebSocket.OPEN && !S.switching
    && !ADDR.wanted && !!CHATS.active && !boxComing();
}

/** @param {string} text @param {ReturnType<typeof shared.chiefPick>} drafted */
function earlyHold(text, drafted) {
  EARLY.list.push({ text: text, chat: tabChatWanted(), path: location.pathname, turn: earlyDraw(text), drafted: drafted });
  input.value = '';
  growInput();
  boxSent(text);
  // Asked again every moment while anything is held, besides the handshake
  // and the switch that usually let it go.
  if (!EARLY.timer) {
    EARLY.timer = window.setInterval(function () {
      if (!EARLY.list.length) { clearInterval(EARLY.timer); EARLY.timer = 0; return; }
      earlyFlush();
    }, 400);
  }
}

/** @param {string} text */
function earlyDraw(text) {
  var turn = newTurn('You', 'user');
  drawWords(turn.body, text);
  turn.turn.classList.add('sending');
  turn.turn.appendChild(el('div', 'turn-sending', 'Sending\u2026'));
  scrollDown(true);
  return turn;
}

// Off the screen before the conversation is drawn under it, which draws only into an empty one.
function earlyLift() {
  EARLY.list.forEach(function (x) { if (x.turn && x.turn.turn) x.turn.turn.remove(); x.turn = null; });
}

// The conversation is here: what was held goes, as one message, or back into the box.
function earlyFlush() {
  if (!EARLY.list.length) return;
  if (!conversationUp()) {
    // Still on its way: still on the screen, under whatever was drawn meanwhile.
    EARLY.list.forEach(function (x) {
      if (!x.turn || !x.turn.turn || !x.turn.turn.isConnected) x.turn = earlyDraw(x.text);
    });
    return;
  }
  var held = EARLY.list;
  EARLY.list = [];
  held.forEach(function (x) { if (x.turn && x.turn.turn) x.turn.turn.remove(); });
  var text = held.map(function (x) { return x.text; }).join('\n\n');
  var moved = held.some(function (x) {
    return (x.chat && x.chat !== CHATS.active) || x.path !== location.pathname;
  });
  /** @type {import('./protocol').ToServer<'text'>} */
  var msg = { type: 'text', text: text, attachments: [] };
  if (held.length === 1 && held[0].drafted) msg.chief_pick = held[0].drafted;
  if (moved || S.busy || !send(msg)) {
    // In the box of the chat they were written for, never the one the page went to.
    boxGive(held[0].chat, text);
    notify(moved ? 'Not sent: the page went to another conversation before it was ready. Your words are in the box of the chat you wrote them in.'
      : 'Not sent yet: your words are back in the box.', { tone: 'warning' });
    return;
  }
  endUtterance('typed', true);
  drawTyped(text, []);
}

// A message this tab typed, on the screen as it was sent, and the turn it
// starts.
function drawTyped(text, files) {
  // A preview of words still being said is not this message, and never stays beside it
  // (Petar, 21 December 2026, a dictated message shown twice: "But I see it double on the screen").
  dropPartial();
  T.typed = newTurn('You', 'user');
  drawTurnFiles(T.typed, files);
  drawWords(T.typed.body, text);
  fitActs(T.typed.turn);
  scrollDown(true);
  setState('thinking');
  // Nothing else may be sent until the reply lands. Typing carries on.
  setBusy(true);
}

/* The composer on Chats, the list of every chat (app/chathome.js; Petar, 17 December 2026: "We already
   have a minimal input form ... Use that one and don't make a new one"): what is typed and attached starts
   a new chat. The chat is asked for, and once it is open (`freshChatOpened`) the words and the files are
   put back in its box and sent from there, exactly as anything typed in a chat is; the list gives way to
   it then (`rouh:chats-list-done`). Nothing is lost when Rouh is not connected: it stays in the box. */
function listSend() {
  var text = input.value.trim();
  if (!text && !attReady().length && !attUploading()) { sendNothing(); return; }
  if (attUploading()) {
    shared.sendWhenUploaded = true;
    notify('Starting the chat as soon as the upload finishes.', { tone: 'info', now: true });
    return;
  }
  if (FRESH.asked) { notify('Starting the chat. Your message goes as soon as it opens.', { tone: 'info', now: true }); return; }
  if (!send({ type: 'new_chat' })) {
    notify('Not connected, so the chat was not started. Your words are still in the box.', { tone: 'error' });
    return;
  }
  var files = shared.attached.slice();
  freshAsk(true);
  var go = /** @type {import('./address.js').FreshGo} */ (function () {
    document.dispatchEvent(new CustomEvent('rouh:chats-list-done'));
    // They are this chat's now, and the new-chat box is empty.
    delete BOX_OF[BOX_NEW];
    filesForget(BOX_NEW);
    document.dispatchEvent(new CustomEvent('rouh:box-give', { detail: { chat: BOX_NEW, text: '' } }));
    input.value = text;
    shared.attached = files;
    drawAttachments();
    growInput();
    sendTyped();
  });
  // Another chat was opened first: they stay in the box they were typed in, and go nowhere else.
  go.lost = function (late) {
    if (late) return;
    notify('Not sent: you opened another chat before the new one was ready. Your words are still in the box on Chats.',
      { tone: 'warning' });
  };
  FRESH.waiting.push(go);
}

export { sendUploaded, sendTyped, replyPickSend, earlyLift, earlyFlush, drawTyped };
