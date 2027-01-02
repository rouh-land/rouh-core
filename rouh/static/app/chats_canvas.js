/* Rouh's page, the chats: what goes on the canvas beside the chat on screen. Its task's page as
 * the chat is opened, or as it becomes a task; the page drawn again once a draft is a chat; and,
 * from the bottom bar on a phone, the chat of the page that is on the canvas.
 *
 * Part of app/chats.js until 2 January 2027, and reached from there still: this module runs just
 * before it, and at its top level only makes its own variables.
 */
import { CANVAS, chatHome, canvasOn, canvasTask, CLOCK, goalsViewing, goNow, tasksFrame, settingsViewing,
  tasksViewing } from 'app/runs.js';
import { shared } from 'app/shared.js';
import { chatCanvas } from 'app/helpers.js';
import { moveAsked, send } from 'app/socket.js';
import { frameLoad, layerOpen, WORKSPACE_ROUTE } from 'app/cards.js';
import { ADDR } from 'app/address.js';
import { chatIsWanted, setPane } from 'app/controls.js';
import { CHATS, chatById, chatWanted } from 'app/chats.js';

/* A draft that has just become a chat, because something was said in it.
 *
 * The task's own page on the canvas was drawn while there was nothing in the
 * task, and says so - "Nothing in it yet" - beside the conversation that is
 * now in it. So it is drawn again, in the frame it is in, and counts the
 * chat. In place and nothing more: which columns are showing is not this
 * page's business, and a conversation that folded itself away the moment
 * its first answer arrived would be the worse surprise. */
function draftMade(was) {
  if (!was || !was.task || CHATS.draft || !chatById(was.id) || !tasksViewing()) return;
  if ((CANVAS.at || '').indexOf(WORKSPACE_ROUTE + '_task/' + was.task + '/') !== 0) return;
  var frame = tasksFrame();
  if (frame) frameLoad(frame, CANVAS.at);
}

/* The canvas follows the chat on screen into the task it has just become.

   A chat that becomes a task without being switched to - asked for in it,
   or in a fork that is then cut from its parent (`forks.cut`) - stayed
   beside whatever page was on the canvas: task 88's chat, made from a fork
   of task 87's, beside task 87's page. Petar, 4 October 2026
   (fr_3702d01d197d): a task's chat is never beside another task's
   content. So when the chat on screen is the same chat and its task is not
   the one it had, the canvas goes to that task's page, behind the
   conversation rather than in front of it. A switch to another chat is
   `onChatSwitched`'s to place, and is only remembered here. */
var OWNED = { chat: '', task: '' };
function ownerFollow() {
  var chat = CHATS.active ? chatById(CHATS.active) : null;
  var task = chat && !chat.draft ? (chat.task || '') : '';
  var was = OWNED;
  OWNED = { chat: CHATS.active || '', task: task };
  if (!task || !was.chat || was.chat !== OWNED.chat || was.task === task) return;
  if (ADDR.front || canvasOn(task)) return;
  // Not over Anatomy. Loading the task's page closed it under the person: a run they had asked
  // for in this chat landed while they were on Connections, and the page they were reading went
  // (the stack test's agents.subscriptions, 1 December 2026). The task's page goes on the canvas
  // when Anatomy is closed instead (`settingsClose`).
  if (settingsViewing()) { CANVAS.follow = { chat: OWNED.chat, task: task }; return; }
  shared.THREAD_ASKED = task;
  CANVAS.redraw = true;
  try { canvasTask(task); } finally { CANVAS.redraw = false; }
  // Loading a page folds the conversation away, and this one was being
  // talked in a moment ago.
  chatIsWanted();
}

/* The chat the person has just opened, until its task is on the canvas (`chatCanvas`, app/helpers.js).
   A press on the chat that is open already, behind Chats or beside the Guide, switches nothing, so its task
   is put there now; for any other chat it is done as the chat arrives (`onChatSwitched`). This page may not
   know the chat's task yet, its lists being read only while they are open, and then the server's answer,
   which says it, does it. */
var OPENED = { id: '', at: 0 };
/** @param {string} id */
function chatOpened(id) {
  OPENED.id = id;
  OPENED.at = Date.now();
  if (id === CHATS.active && !ADDR.front) canvasForChat(id, chatHome(id), { stayed: true, shown: true });
}

/** Put on the canvas what belongs beside a chat. `shown` keeps the conversation in front of it.
    @param {string} id @param {string} home @param {{ stayed?: boolean, shown?: boolean, addressed?: boolean, local?: boolean }} how */
function canvasForChat(id, home, how) {
  var opened = !!id && OPENED.id === id && Date.now() - OPENED.at < 20000;
  // A goal's chat, opened from the Goals page, beside it (`clockToChat`).
  var goals = !!CLOCK.keepFor && CLOCK.keepFor === id && goalsViewing();
  var does = chatCanvas({ home: home, opened: opened, stayed: !!how.stayed, addressed: !!how.addressed, goals: goals,
    on: tasksViewing() && canvasOn(home), front: layerOpen() === 'tasksView',
    left: !!shared.LEFT_UP && Date.now() - shared.LEFT_UP < 10000, tasks: tasksViewing() });
  // Once, so the server's answer to the same press never takes back a page opened since.
  if (opened && (home || goals)) OPENED.id = '';
  if (goals && !how.stayed) { CLOCK.keepFor = ''; chatIsWanted(); }
  if (does === 'bare') goNow();
  if (does !== 'task') return;
  // Put on the canvas behind the conversation, not in front of it, when the conversation is what was
  // pressed (`chatShow`).
  CANVAS.redraw = !!how.shown;
  try { canvasTask(home); } finally { CANVAS.redraw = false; }
  // And the conversation with it, in that order: loading a page folds this column away by itself, and
  // somebody whose conversation has just changed is somebody who wants to see it.
  chatIsWanted();
}

/* The bottom bar's Chats, pressed on a task's or a step's own page on a phone: that page's chat, never the
   list of every chat. Petar, 17 December 2026, on step 197-09: "I press chat and I expect to go to a chat
   that is relevant to the tasks either the main 197 or the specific chat of 197-09 if it exists. Instead it
   takes me to the list of chats." The chat on the screen already of that task or step (its own, one of its
   chats, or a fork off either) is simply shown; otherwise the server opens the one the step last talked in,
   else its task's own (`open_thread` with `page`, `conversations.chat_for_page`). False when the canvas is on
   no task's page, and Chats is the list as always. */
var PAGE_CHAT = { at: 0 };
function pageChatShow() {
  if (!tasksViewing() || !CANVAS.task) return false;
  var place = CANVAS.step || CANVAS.task;
  var here = CHATS && CHATS.active ? chatHome(CHATS.active) : '';
  setPane('chat');
  // The chat, never the list over it, whether it is the one open already or one the server picks.
  chatWanted(CHATS && CHATS.active ? String(CHATS.active) : '', true);
  if (here && (here === place || (!CANVAS.step && here === CANVAS.task))) return true;
  /** @type {import('./protocol').ToServer<'open_thread'>} */
  var ask = { type: 'open_thread', task: place, page: true };
  if (CANVAS.step) ask.up = CANVAS.task;
  PAGE_CHAT.at = Date.now();
  shared.THREAD_ASKED = place;
  send(ask);
  moveAsked('', ask);
  return true;
}

export { draftMade, ownerFollow, OPENED, chatOpened, canvasForChat, PAGE_CHAT, pageChatShow };
