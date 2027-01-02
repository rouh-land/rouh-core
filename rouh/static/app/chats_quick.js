/* Rouh's page, the chats: a chat on the screen the moment it is pressed. What the page keeps of
 * each chat, drawing a pressed one from it before the server answers, and asking for a chat ahead
 * of the press.
 *
 * Part of app/chats.js until 2 January 2027, and reached from there still: this module runs just
 * before it, and at its top level only makes its own variables.
 */
import 'app/runs.js';
import { $, el } from 'app/helpers.js';
import { handleMessage, S, send } from 'app/socket.js';
import { transcriptEl } from 'app/transcript.js';
import { ADDR } from 'app/address.js';
import { CHATS, chatById, forkIds } from 'app/chats.js';

/* ---------- a chat on the screen the moment it is pressed ----------

   Petar, 21 December 2026: "the most important thing is that chats and tasks load blazingly fast. I
   don't want to be clicking the active buttons on the side and waiting few seconds before I see
   changes on the screen. sometimes it feels like it is not working at all and you have a sense of
   urge to press again and again". Until then a press asked the server where the chat was, then asked
   it to open the chat, and nothing on the screen moved until the second answer came: two trips
   through the relay and the switch itself, half a second at best and seconds on a phone.

   So the page keeps each chat as the server last sent it - the newest page of its conversation, as a
   switch carries it (`QUICK.kept`) - from every switch, and from a look ahead while the pointer rests
   on a chat or once the page is idle (`glance_chat`, `chat_glance`). A press draws the chat from that
   at once, by the same hand a switch from the server is drawn with, as a move along the strip of
   forks already is (`stripGo`), and tells the server after. Its answer finds the chat on the screen
   and draws nothing - unless the chat moved on since it was kept (another newest message), when it
   is drawn again from the answer. A chat with nothing kept still moves at once: its name, its place
   in the lists and the address, with the conversation's place held by three quiet lines until the
   answer fills it (`quickOpening`). A press again on the chat on the screen does nothing at all. */
var QUICK = {
  /** What was kept of each chat, newest last. @type {Record<string, {chat: any, transcript: any[], older: string, last_id: any, marks: any[], bare: boolean, at: number}>} */
  kept: {},
  /** @type {string[]} */
  order: [],
  /** The chats asked for ahead, and when. @type {Record<string, number>} */
  glancing: {},
  /** The chat this page drew itself on a press, until the server's answer to it: what it drew. @type {{id: string, last_id: any} | null} */
  local: null,
  /** A chat is being drawn this way now (`quickOpen`). */
  drawing: false,
  /** Chats the server listed in Active (`quickKnown`). @type {Record<string, boolean>} */
  known: {},
  /** The chat the server last opened beside each task's page, by the task's folder (`quickThread`). @type {Record<string, string>} */
  threads: {}
};
//: The most chats kept: each is about 40 KB.
var QUICK_KEEP = 24;
//: A chat kept longer than this is asked for again before it is pressed, as the pointer rests on it.
var QUICK_FRESH_MS = 10 * 60 * 1000;
//: How long after it is left a chat is asked for again, and how long it had to be open for that.
var QUICK_AGAIN_MS = 1500;
var QUICK_LEFT_MS = 4000;

/** Keep a chat as the server sent it. @param {string} id @param {any} m */
function quickKeep(id, m) {
  // Not a draft, which is no chat yet, nor an incognito chat, which ends once nobody is in it.
  if (!id || !m || !Array.isArray(m.transcript) || (m.chat && (m.chat.draft || m.chat.incognito))) return;
  QUICK.kept[id] = { chat: m.chat || { id: id }, transcript: m.transcript, older: m.older || '',
                     last_id: m.last_id === undefined ? null : m.last_id, marks: m.marks || [], bare: !!m.bare,
                     at: Date.now() };
  var at = QUICK.order.indexOf(id);
  if (at >= 0) QUICK.order.splice(at, 1);
  QUICK.order.push(id);
  while (QUICK.order.length > QUICK_KEEP) delete QUICK.kept[QUICK.order.shift() || ''];
}

/** What is kept of a chat, while it is still the chat as the lists say it stands. @param {string} id */
function quickHas(id) {
  var kept = QUICK.kept[id];
  if (!kept) return null;
  // With no list to check it against (the lists are read only while they are open), what was kept is
  // drawn, and the server's answer to the press draws it again if it moved on (`quickConfirms`).
  var row = chatById(id);
  if (row && (Number(row.messages) !== Number(kept.chat.messages)
              || (row.updated_at && kept.chat.updated_at && row.updated_at !== kept.chat.updated_at))) return null;
  return kept;
}

/** Draw a pressed chat at once (see above). False when it is the server's to lay out: an address
    naming a strip of forks (an address naming none says '', the chat alone), a fork or a draft, a chat
    beside this one on its strip (`stripGo`). `from` is the chat the tab was in when the press was sent.
    @param {string} id @param {string} [strip] @param {string} [from] */
function quickOpen(id, strip, from) {
  if (from === undefined) from = CHATS.active;
  // Never from inside a chat being drawn this way: the page it puts on the canvas asks for its own chat
  // (`pickThread`), which is the server's to settle.
  if (QUICK.drawing || !id || !from || id === from || id === CHATS.active || ADDR.front || strip) return false;
  if (forkIds().indexOf(id) >= 0) return false;
  var row = chatById(id), kept = quickHas(id);
  if (!row && !kept) return false;
  var chat = Object.assign({}, kept ? kept.chat : {}, row || {}, { id: id });
  if (chat.fork_of || chat.draft) return false;
  QUICK.local = { id: id, last_id: kept ? kept.last_id : undefined };
  QUICK.drawing = true;
  try {
    handleMessage({ type: 'chat_switched', chat: chat, local: true, running: null,
                    transcript: kept ? kept.transcript : [], older: kept ? kept.older : '',
                    last_id: kept ? kept.last_id : null,
                    forks: { strip: [], marks: kept ? kept.marks : [], bare: kept ? kept.bare : false } });
  } finally { QUICK.drawing = false; }
  if (!kept) quickOpening();
  return true;
}

/* The conversation's place while a chat nothing was kept of is on its way: three quiet lines where
   its messages will be, said to a screen reader as the chat opening. The answer draws over them. */
function quickOpening() {
  // In place of the line an empty chat has (`emptyWords`), which Help marks for a chat with nothing in it
  // yet (app/help_spots.js): this one has, it is only on its way. Wiped with the rest when it comes.
  var t = transcriptEl(), empty = $('transcriptEmpty');
  if (!t) return;
  if (empty) empty.remove();
  var e = el('div', 'transcript-opening');
  e.setAttribute('role', 'status');
  e.setAttribute('aria-label', 'Opening the chat');
  for (var i = 0; i < 3; i++) e.appendChild(el('span', 'opening-line'));
  // Opened from under the Evolving tag, there is nobody to send them until Rouh is back: a wait that long is said.
  if (S.renewing) e.appendChild(el('p', 'empty', 'The messages come as soon as Rouh is back, usually within a minute.'));
  t.appendChild(e);
}

/** Whether the server's answer to a press finds the chat already drawn as it stands: it then draws
    nothing (`FORKS.same`). @param {any} m a `chat_switched` from the server */
function quickConfirms(m) {
  var local = QUICK.local;
  if (!local || !m.chat || m.chat.id !== local.id) return true;
  QUICK.local = null;
  return local.last_id !== undefined && local.last_id === (m.last_id === undefined ? null : m.last_id);
}

/** Whether this page knows a chat is there to be opened: in its lists, kept, or in Active, which the
    server lists (`quickKnown`). @param {string} id */
function quickKnows(id) {
  return !!id && (!!chatById(id) || !!QUICK.kept[id] || !!QUICK.known[id]);
}

/** A chat's row as it was kept, when the lists do not hold it. @param {string} id */
function quickRow(id) {
  var kept = QUICK.kept[id];
  return kept ? kept.chat : null;
}

/** A chat the server has listed somewhere this page holds (Active). @param {string} id */
function quickKnown(id) {
  if (id) QUICK.known[id] = true;
}

/** A task's page opened: the chat beside it drawn at once, when the page knows which one the server
    opens there (the one it opened there last) or holds a current copy of the task's own. The server
    is asked as always (`pickThread`), and its answer confirms it or draws the one it chose.
    @param {string} task the task's folder */
function quickThread(task) {
  if (!task) return false;
  var id = QUICK.threads[task] || '';
  if (!id) {
    for (var i = 0; i < CHATS.list.length; i++) {
      var c = CHATS.list[i];
      if (c && c.task === task && c.thread && quickHas(c.id)) { id = c.id; break; }
    }
  }
  return !!id && quickOpen(id);
}

/** Ask for a chat ahead of the press that opens it, when what is kept of it is not current. `left` is
    the chat just left, which may have been written into while it was open: it is asked for again
    unless it was kept a moment ago. @param {string} id @param {boolean} [left] */
function quickGlance(id, left) {
  if (!id || !CHATS || id === CHATS.active) return;
  var row = chatById(id);
  if (row && (row.fork_of || row.draft)) return;
  var kept = quickHas(id);
  if (kept && Date.now() - kept.at < (left ? QUICK_LEFT_MS : QUICK_FRESH_MS)) return;
  if (QUICK.glancing[id] && Date.now() - QUICK.glancing[id] < 5000) return;
  QUICK.glancing[id] = Date.now();
  send({ type: 'glance_chat', id: id });
}

/** @param {import('./protocol').FromServer<'chat_glance'>} m */
function quickGlanced(m) {
  if (!m || !m.id) return;
  delete QUICK.glancing[m.id];
  quickKeep(m.id, m);
}

export { QUICK, QUICK_AGAIN_MS, quickKeep, quickOpen, quickConfirms, quickKnows, quickRow, quickKnown,
  quickThread, quickGlance, quickGlanced };
