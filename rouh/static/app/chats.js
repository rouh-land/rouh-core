/* Rouh's page, the chats: the list in the middle column, the projects, which one you are talking in (section 10c of what was one app.js).
 *
 * Imports app/runs.js first so that it runs after it, exactly where its
 * code ran in the one file: app.js says why that matters.
 *
 * Some of its parts are a module each since 2 January 2027: app/chats_quick.js, a chat drawn the
 * moment it is pressed; app/chats_canvas.js, what goes on the canvas beside a chat;
 * app/chats_parent.js, a subtask's chat and the task above it; app/chats_strip.js, moving along
 * the strip of sub-chats, with app/chats_kept.js, its chats kept as they were left,
 * app/chats_looks.js, a chat beside the one on screen as it looks, and app/chats_room.js, the room
 * the strip takes; app/chats_marks.js, the marks sub-chats leave; and app/chats_box.js, the
 * message box's keys and its sub-chat button. All that others use of them is still reached from
 * here.
 */
import { askDelete, CANVAS, canvasChatsFollow, chatHome, canvasOn, canvasTask, openUnder, ownerWords,
  projectById, projectParts, renderThreads, startsWithEmoji, tasksViewing, taskUrl, taskWords, threadName,
  copyChatLink } from 'app/runs.js';
import { shared } from 'app/shared.js';
import { $, el, linkFresh, linkTo, now } from 'app/helpers.js';
import { tabChatKeep } from 'app/settings.js';
import { notify } from 'app/notices.js';
import { moveAsked, S, send } from 'app/socket.js';
import { stopPlayback } from 'app/playback.js';
import { setState } from 'app/orb.js';
import { editTurn, hideTyping, pickUpRunningTurn, restoreTranscript, setBusy, catchUp, emptyWords, olderBack,
  olderFrom, olderLearn, olderMoved, seenSet, transcriptEl, turnIsRunning,
  wipeTranscript } from 'app/transcript.js';
import { cardsAdriftSay, cardWaysSay, projectSaidIt, resetCanvas, resetStreamCards,
  taskSaidIt } from 'app/cards.js';
import { FIND, findAsk, findShow } from 'app/search.js';
import { ADDR, addrIsTasksOwn, addrLeftSaid, addrOf, addrTouch, FRESH, freshChatLost, freshChatOpened,
  navRename } from 'app/address.js';
import { boxFit, boxGive, boxHold, chatIsWanted, panelsForChat, panelsHold, drawTyped, narrow, sendTyped,
  setPane, sidebarDone } from 'app/controls.js';
import { draftMade, ownerFollow, OPENED, chatOpened, canvasForChat, PAGE_CHAT } from 'app/chats_canvas.js';
import { PARENT, parentOpen, parentNoteOpen, parentNoteSend } from 'app/chats_parent.js';
import { QUICK_AGAIN_MS, quickOpen, quickGlance } from 'app/chats_quick.js';
import { forkRoomFor, forkWholeRow, forkRoom } from 'app/chats_room.js';
import { forkPeekAsk, forkPeeksFollow, forkLook } from 'app/chats_looks.js';
import { forkKeptFollow } from 'app/chats_kept.js';
import { stripHere, stripTo, STRIP, stripPlace, stripCentre, stripSlide, forkStep, panesToTheirPlace, forkClose,
  forkAt, stripSettle } from 'app/chats_strip.js';
import { MARKS_DRAWN, forkMarksDraw, forkMarkOpen } from 'app/chats_marks.js';
import { forkBtnPaint, onMac, touchTyping, isSendKey, sendKeys } from 'app/chats_box.js';


/* ---------------------------------------------------------------- 10c */

/* The chats.
 *
 * What the person says used to be one endless conversation, which is one
 * context window that only ever grew. It is now several: each chat has its
 * own history, its own canvas and its own title, and exactly one of them is
 * active - the voice answers into it, the transcript column shows it, and
 * the canvas shows what was drawn in it.
 *
 * Which chat that is belongs to this tab, and so does the strip of forks
 * around it (fr_349273a9377e, and task 62 step 62-23): the server holds both
 * for each tab, and a chat or a strip opened on the phone moves nothing on
 * the desk. The list of chats is still one, and every tab is told when it
 * changes.
 *
 * They are opened from the sidebar's list of chats, and New chat at the top
 * makes an empty one and puts you in it. The list of every chat and task
 * that hung off the chat's three dots as "All chats and tasks" was taken
 * off on 30 September 2026, at Petar's asking: the sidebar and the task
 * browser already reach every one of them.
 */

var CHATS = { list: [], folders: [], active: null,
              // Which of them is the thread that is always there.
              general: '',   // there is no General since 17 December 2026 (`conversations.GENERAL`)
              // The threads being answered this instant. A turn belongs to
              // the thread it was asked in and goes on there after the
              // person has walked off to another one, so the rail says which
              // ones are still talking.
              answering: [],
              // The conversation the person is in when it is not written
              // down yet: a task opened and not talked about, or New chat
              // with nothing said (`draft` in PROTOCOL.md). It is in none of
              // the lists, because it is not a chat until something is said
              // in it; it is kept here so the head of the conversation can
              // still say whose it is.
              draft: null,
              // The chat this tab is in, as the handshake said it, for its head
              // until the list arrives a moment after (`ready`).
              own: null,
              // The whole list has come, since the page opened.
              listed: false };

/* The forks laid out around the conversation (`rouh/forks.py`, and "forks"
   in PROTOCOL.md). Beside CHATS because a fork is a chat that is in none of
   its lists: its own row is kept here, and `chatById` reads it from here. */
var FORKS = {
  // The chats laid out left to right with the one on screen among them,
  // each with the last few things said in it. Empty with no fork in sight.
  strip: [],
  // Whether the strip back to Chats was wanted when the row was last laid out (`chatsHomeWanted`).
  home: false,
  // Every fork the chat on screen has had, and the message each came off.
  marks: [],
  // Whether the chat on screen may be forked before anything is said in it:
  // a Synapse chat, whose fork keeps the dataset it was made over.
  bare: false,
  // The server's answer draws again a chat this page drew on the press (`quickOpen`), which moved on since.
  again: false,
  // A fork's own row, by id.
  rows: {},
  // Each chat beside the one on screen as the server would read it back on
  // sliding onto it (`chat_peek`), and the ones asked for, by id and count.
  peeks: {},
  peeking: {},
  // The switch on its way in is along the strip: -1 when the chat opening
  // was to the left of the one being left, 1 to its right, 0 when it is a
  // different conversation altogether. The canvas stays for the first two.
  within: 0,
  // What was sent as a fork, drawn in it once it is open.
  typed: null,
  // Each chat of the strip the person has slid away from, kept as it was,
  // with what has arrived for it since (`forkPark`), and what was held for
  // the one that has just been slid back, until it is handed over.
  parked: {},
  resumed: null,
  // The room kept for the slivers, and the conversation's width they were
  // measured against when nobody had dragged its edge (`forkTrack`).
  reserve: 0,
  pinned: 0,
  // The strip as it was last drawn, so a `chats` that changes nothing about
  // it draws nothing (`forksTake`), and one that arrives while a finger is
  // on it waits until the finger is lifted.
  drawn: '',
  later: false,
  // The switch on its way in is to the chat already on the screen, with
  // only its strip changed: nothing of the conversation is drawn again.
  same: false,
  // The number of this page's newest message that moves it to a chat or
  // changes its strip (`MOVES` in app/socket.js). A message about which chat
  // this tab is in and its strip says the number it was worked out after
  // (`asked`); an older one is behind what the page did, and its say on
  // either is not taken (`FORKS.behind`).
  asked: 0,
  // Whether the box on screen only forks (`forkBtnPaint`): Send is not drawn,
  // and Enter, Send's key, asks in a new fork instead.
  only: false
};

/* Whether a message from the server about this tab's chat and its strip was
   worked out before the page's newest move, and so is behind the screen.
   Petar, 23 October 2026: "If I close a fork it disappears, but somehow
   reappears again afterwards for a moment". The page closes a fork, or moves
   along the strip, at once (`stripGo`), and the server's lists of the chats,
   built on a thread, could still arrive afterwards carrying the strip from
   before; until now one did, and laid the fork out again. A message with no
   number (a server from before this) is taken as it always was. */
/** @param {{asked?: number}} m */
function forkBehind(m) {
  return typeof m.asked === 'number' && m.asked < FORKS.asked;
}

/* Where this tab's strip of forks ends: the deepest fork laid out to the
   right, or '' when nothing is laid out beside the chat. The strip is this
   tab's own and nobody else's (`forks.strip`): the address says it
   (`addrNow`), and the page asks for it again whenever it connects (`hello`),
   so a reload, Back and a dropped socket all lay out the same strip. */
function forkTip() {
  var n = FORKS.strip.length;
  return n > 1 ? FORKS.strip[n - 1].id : '';
}

function chatById(id) {
  for (var i = 0; i < CHATS.list.length; i++) {
    if (CHATS.list[i].id === id) return CHATS.list[i];
  }
  if (CHATS.draft && CHATS.draft.id === id) return CHATS.draft;
  // A fork is in no list (`rouh/forks.py`), so its row is where the strip
  // put it.
  if (id && FORKS.rows[id]) return FORKS.rows[id];
  if (id && CHATS.own && CHATS.own.id === id) return CHATS.own;
  return null;
}

/* Whether the thread on screen is a piece of numbered work.
 *
 * One question with one answer, because two things ask it: the chat menu,
 * which offers to make a loose chat a task, and a card, which offers to
 * write itself into the task this one already is. */
function chatIsTask() {
  var chat = CHATS ? chatById(CHATS.active) : null;
  return !!(chat && chat.task);
}

/* The head of the conversation: where you are, in one chip.
 *
 * The chat's own icon and name first, and then what it belongs to: a folder
 * glyph and the project it is in, or a task's mark and the one word Task,
 * which opens it. Petar, 1 December 2026: "on top should be the icon of the
 * chat + chat name and the ... context menu should be options for the chat
 * and the icon to hide is referring to the chat and the close button." The
 * name above the first message (`showStreamTitle`) is kept for a copy of a
 * chat that has no head, and is not drawn under one that has.
 *
 * Pressing the project narrows the sidebar's list to it, which is the same
 * thing pressing it in the sidebar does: the chip is a way back up.
 */
/* The way back to Chats, the list of every chat. Petar, 20 December 2026, of a chat opened from Chats: "there
   is a < Chat back button in blue which takes us to that chats page. In this situation, it think it should be
   on the vertical bar like the parent chats. it feels natural adn that's where I look for it now." So it is no
   longer a link in the chat's head: it is a strip at the left of the chat, drawn like a side chat's parent
   (`chatsStrip`, laid out by `forksPaint`), and in a side chat it is the top of the bar on the left, over the
   parent's strip (`forkStack`).
   Not in a task's chat, or in a sub-chat of one: the task is where it is reached from, and its page is beside
   it. Petar, 17 December 2026: "If we are on a task, and this is a chat related to a task, the chats back
   button should not exist." A sub-chat is a task's when the chat its strip starts from is. */
function chatsHomeWanted() {
  // Not while Chats itself is on the screen: the list is the column's own screen, with a head of its own.
  if (!CHATS || !CHATS.active || document.documentElement.classList.contains('chats-list')) return false;
  var mine = chatOfTask(chatById(CHATS.active));
  // A sub-chat is a task's when any chat of its strip is, itself included: one that came off General and
  // was filed in a task is that task's too (Petar's screenshot of 17 December 2026, a task's chat whose
  // parent strip is General). The strip's own rows carry `task` from the server, so this holds before the
  // lists have the parent's row.
  for (var i = 0; !mine && FORKS.strip.length > 1 && i < FORKS.strip.length; i++) {
    mine = chatOfTask(FORKS.strip[i]) || chatOfTask(chatById(FORKS.strip[i].id));
  }
  // And a sub-chat opened on a task, whatever its parent: "If we are on a task, and this is a chat related
  // to a task" (Petar, with a task's sub-chat whose parent strip was General).
  if (!mine && FORKS.strip.length > 1 && tasksViewing()) mine = true;
  return !mine;
}

/* The head is drawn again whenever the chat or its lists change: the strip follows when whether it is
   wanted has changed since `forksPaint` last laid the row out. */
function chatsBackPaint() {
  if (chatsHomeWanted() !== FORKS.home) forksPaint();
}
// Chats opened or put away (app/chathome.js).
document.addEventListener('rouh:chats-list', chatsBackPaint);

/** @param {any} chat */
function chatOfTask(chat) {
  return !!chat && !!(chat.task || (chat.owned_by && chat.owned_by.type === 'task'));
}

function showCrumb() {
  if (!CHATS) return;
  var chat = chatById(CHATS.active);
  // `threadName` and not `chat.title`, which is the same name the rail puts
  // on the same chat two columns to the left. The thread that is always
  // there is called General because of which thread it is; its own title is
  // whatever the model last wrote from what was said in it, and until 22
  // September 2026 this chip read "New chat" while the rail beside it read
  // "General" and both meant the same conversation.
  var name = chat ? threadName(chat) : '';
  showStreamTitle(name);
  // And at the top of the head, at every width; on a phone in the line with
  // what it belongs to (`crumbLineRest`). Not for the main chat, whose chip
  // is already its name.
  showCrumbTitle(chat && (chat.id === CHATS.general || isRobotChat(chat)) && !chat.fork_of
    && !(chat.owned_by && chat.owned_by.type === 'task') && !chat.folder_id ? '' : name);
  // A fork's glyph says what it is a fork of, and goes back there
  // (`rouh/forks.py`).
  // Closing it is not up here: it is the cross in the fork's own corner
  // (`forkX`), because a cross in the head of the screen did not say which
  // of the chats side by side it would close. Nothing on the dots is for a
  // fork either: it is filed nowhere, pinned nowhere and numbered never, so
  // they go.
  var forkOf = chat && chat.fork_of ? chat.fork_of : '';
  chatsBackPaint();
  var forkChip = $('crumbFork');
  if (forkChip) {
    forkChip.hidden = !forkOf;
    linkFresh(forkChip);
    if (forkOf) {
      var from = forkName(forkOf);
      forkChip.setAttribute('aria-label', 'Sub-chat of ' + from + '. Go back to it');
    }
  }
  var menu = $('chatMenuBtn');
  if (menu) {
    // No conversation, no controls. A page at the front door has nothing to
    // do this to, and dots on their own are a control for nothing. Nor
    // does a draft: there is no chat yet to rename, keep, move or delete,
    // and the first thing said in it is what makes one.
    // Nor the main chat, Rouh, which is the system's own chat and has no
    // options at all for now (Petar, 4 November 2026, fr_ad19bb8be13e:
    // "main rouh has no options it is the main system chat"). A fork has
    // the dots like any other chat, with Unlink on them. Since 9 December 2026 General has them
    // too, with Copy link alone on them: "an option (for every chat) to somehow copy id or some
    // kind of unique reference" (Petar).
    menu.hidden = !chat || !!chat.draft;
    menu.title = name ? 'What you can do with “' + name + '”'
      : 'What you can do with this chat';
  }
  // What this chat belongs to, which is a project or a task or nothing.
  // Read off the one link table (`owned_by`) rather than off the folder: a
  // chat attached to a task is that task's, and being a task's is what takes
  // it out of a project.
  var owned = chat ? chat.owned_by : null;
  var ofTask = !!(owned && owned.type === 'task');
  // A subtask's chat is the subtask's own, and says which task it is part
  // of, with the way up to it and Send to the task beside it
  // (`rouh/subtasknotes.py`).
  showParent(ofTask && !forkOf ? owned.parent || null : null, chat);

  // And the empty conversation says whose it is: a task's, opened and not
  // talked about yet, is the task's chat before its first word.
  var empty = $('transcriptEmpty');
  if (empty) {
    empty.textContent = (ofTask && chat.draft
      ? 'The chat about ' + taskWords(owned) + ' starts here. '
        + (owned.parent ? 'Rouh has ' + taskWords(owned.parent)
          + ' as background, and what is said here stays with the subtask. ' : '')
      : '')
      + emptyWords();
  }

  /* And what can be done to it, which depends on which of the two it is.
   *
   * A loose chat can be made a task - a new numbered one, which is a
   * different thing from being put under a task that already exists - and it
   * can be kept. A chat a task owns is already numbered and is kept by being
   * owned, so neither item is there: an item that would do nothing is worse
   * than no item. General is loose and is never numbered, and it is kept
   * already, as a matter of record rather than the person's own mark: it
   * stays at the head of the chats whatever its pin says,
   * so Pin and Un-pin on it would both do nothing anybody could see, and
   * neither is offered. */
  var promote = $('promoteChatBtn'), pin = $('pinChatBtn');
  // General is the system's own chat, never renamed or moved: Copy link is all its dots hold.
  var mainChat = !!chat && chat.id === CHATS.general && !forkOf;
  // General is a chat like the others (Chats first, 17 December 2026): it is renamed like any, and
  // only moving stays off it, as it is every chat's beginning rather than a task's.
  if ($('renameChatBtn')) $('renameChatBtn').hidden = false;
  // Move this chat, for every chat but General: to your Chats, a task or step, or under another chat
  // (Petar, 20 December 2026, in place of Unlink, Unfile and File in a task: `detachAsk`).
  if ($('ownChatBtn')) {
    $('ownChatBtn').hidden = mainChat;
    $('ownChatBtn').title = 'Move this chat to your Chats on its own, into a task or step, or under'
      + ' another chat. Every message goes with it.';
  }
  var linkItem = $('copyChatLinkBtn');
  if (linkItem) {
    linkItem.title = 'Copy this chat\'s link. Paste it into another chat and Rouh reads this one'
      + ' before it answers.';
  }
  var loose = !!chat && !chat.task;
  if (promote) {
    promote.hidden = !loose || !chat || chat.id === CHATS.general;
    promote.title = 'Give this chat the next task number and a folder in the'
      + ' workspace. Everything said in it is kept, and so is everything it'
      + ' drew.';
  }
  if (pin) {
    // Not on a fork either, which is pinned nowhere until it is unlinked.
    pin.hidden = !loose || !chat || chat.id === CHATS.general || !!forkOf;
    // The same word the three dots on every row of every list use, because
    // it is the same mark on the same chat: "keep" and "pin" for one thing
    // was two words for whoever had to find it twice.
    RouhMenu.label(pin, chat && chat.pinned ? 'Un-pin' : 'Pin');
    RouhMenu.icon(pin, chat && chat.pinned ? 'unpin' : 'pin');
    pin.title = chat && chat.pinned
      ? 'Take the mark off. The chat stays either way: nothing is ever'
        + ' deleted on a clock.'
      : 'Keep this one at the top of the chats. Nothing is deleted'
        + ' automatically either way.';
  }
  // Every chat but General, which is the one that is always there and is
  // never deleted: the server would refuse it, and an item that can only be
  // refused is not an item.
  var del = $('deleteChatBtn'), delRule = $('deleteChatRule');
  if (del) {
    del.hidden = !chat || chat.id === CHATS.general;
    if (delRule) delRule.hidden = del.hidden;
    del.title = 'Delete this chat, with everything it holds. You are asked'
      + ' first, with what else would go.';
  }

  var project = chat && chat.folder_id ? projectById(chat.folder_id) : null;
  var crumb = $('crumbProject');
  if (!crumb) return;
  // The main chat, Rouh, belongs to nothing and is never a fork, and until
  // 30 September 2026 that left the top of it empty, so nothing said which
  // chat you were in. Petar (fr_86b11501514b): "Please make it display
  // '🪸Rouh' on the top in the same style as other floating bubbles/titles
  // so I know I am in that chat." So it has the same chip a task's chat has,
  // with the coral and its name in place of the task's mark.
  var main = !!chat && chat.id === CHATS.general && !forkOf && !ofTask && !project;
  // The Robot chat has a fixed name and mark of its own the same way, a robot where General
  // has its coral (Petar, 29 November 2026: "just like general rouh chat, the robot chat
  // should have a title and an icon too"; `rouh/robotchat.py`).
  var robot = !!chat && isRobotChat(chat) && !forkOf && !ofTask && !project;
  // A chat that belongs to General as a fork that started fresh (`forks.belong`): every chat is
  // General, a fork of it, or a task's (Petar, 15 November 2026), so it says so, with the way to
  // General in the chip the way up from a subtask uses.
  showGeneralHome(!!chat && !!chat.of_general && !forkOf && !ofTask && !project);
  var show = !!(project || ofTask || main || robot);
  crumb.hidden = !show;
  linkFresh(crumb);
  // A task is drawn with a task's mark rather than the folder, which is a
  // project's: "a folder icon, which means this is a chat part of a
  // project" (Petar, 23 September 2026), and this is a task.
  crumb.classList.toggle('is-task', ofTask);
  crumb.classList.toggle('is-main', main || robot);
  // General's own head, the one that carries Incognito at its right end (Petar, 7 December 2026).
  crumb.classList.toggle('is-general', main);
  if (!show) return;
  if (robot) {
    $('crumbProjectEmoji').textContent = '🤖';
    $('crumbProjectName').textContent = name;
    crumb.title = 'This is ' + name + ', the chat of Rouh\'s robot body. Press to see the latest chats.';
    crumb.setAttribute('aria-label', name + ', the chat of Rouh\'s robot body. Show the latest chats');
    return;
  }
  if (main) {
    $('crumbProjectEmoji').textContent = '🪸';
    $('crumbProjectName').textContent = name;
    crumb.title = 'This is ' + name + ', the main chat. Press to see the latest chats.';
    crumb.setAttribute('aria-label', name + ', the main chat. Show the latest chats');
    return;
  }
  if (ofTask) {
    $('crumbProjectEmoji').textContent = '';
    var chipName = $('crumbProjectName');
    // One mark and one word, never the task's whole name: the head is the
    // chat's own, and this is only the way to its task. Petar, 1 December
    // 2026: "the task name and link can be literally one icon with word
    // ("task" or "go to task") somewhere. I don't need the whole name." The
    // whole name is on its tooltip.
    chipName.textContent = owned.parent && owned.step ? 'Subtask' : 'Task';
    crumb.title = 'This is the chat about ' + taskWords(owned)
      + '. Press to open the task.';
    crumb.setAttribute('aria-label', 'Open ' + taskWords(owned)
      + ', the task this chat is about');
    return;
  }
  var parts = projectParts(project);
  $('crumbProjectEmoji').textContent = parts.emoji;
  $('crumbProjectName').textContent = parts.name;
  crumb.title = project.folder ? 'Open ' + project.name + ', the project this chat is in'
    : 'This chat is in ' + parts.name + '. Press to see the latest chats.';
  crumb.setAttribute('aria-label', crumb.title);
}

/** @param {boolean} on */
function showGeneralHome(on) {
  PARENT.general = on;
  var chip = $('crumbParent');
  if (!chip || !on) return;
  var home = chatById(CHATS.general);
  var named = $('crumbParentName');
  named.textContent = '';
  // In the part of the chip a phone keeps (`crumb-parent-num`), since it is short.
  named.appendChild(el('span', 'crumb-parent-num', '🪸' + (home ? threadName(home) : 'Rouh')));
  chip.hidden = false;
  linkFresh(chip);
  chip.title = 'This chat belongs to the main chat. Press to go there.';
  chip.setAttribute('aria-label', 'Up to the main chat, which this chat belongs to');
}

function showParent(up, chat) {
  PARENT.up = up;
  PARENT.chat = up && chat ? chat.id : '';
  var chip = $('crumbParent'), send = $('crumbToParent'), item = $('toParentBtn');
  if ($('crumbParentSep')) $('crumbParentSep').hidden = !up;
  if (chip) {
    chip.hidden = !up;
    linkFresh(chip);
    if (up) {
      // The number and the name apart, so a phone can keep the number
      // alone: "↑ 67" in front of the subtask's own chip.
      var named = $('crumbParentName');
      named.textContent = '';
      var num = up.number != null ? String(up.number) : (up.step || '');
      if (num) named.appendChild(el('span', 'crumb-parent-num', num));
      named.appendChild(el('span', 'crumb-parent-words',
        (num ? ' · ' : '') + (up.label || up.id)));
      chip.title = 'This subtask is part of ' + taskWords(up) + '. Press to open it.';
      chip.setAttribute('aria-label', 'Up to ' + taskWords(up)
        + ', the task this subtask is part of');
    }
  }
  // Nothing to send up from a chat nobody has said anything in yet.
  var can = !!up && !!chat && !chat.draft;
  var words = up ? 'Send to ' + taskWords(up) : 'Send to the task';
  if (send) {
    send.hidden = !can;
    send.title = words + ': a decision or a note from this chat, listed on the'
      + ' task’s page and known to Rouh in its chats';
    send.setAttribute('aria-label', words);
  }
  if (item) {
    item.hidden = !can;
    RouhMenu.label(item, up && up.number != null ? 'Send to task ' + up.number
      : 'Send to the task');
  }
}

/* The chat's name, at the head of its own stream.
 *
 * Above the first message and inside the scroller, so it is there when the
 * reader is at the beginning of the conversation and gone the moment they
 * are anywhere else. That is the whole of what it is for: the top of the
 * screen no longer says which chat this is, and a name that scrolls with
 * the words costs no row of a phone to say it.
 *
 * It is written on every `showCrumb`, which is every time the chats change,
 * so a chat the model has just named stops being "New chat" here at the
 * same moment it stops being one in the rail.
 */
function showStreamTitle(name) {
  var box = $('streamTitle');
  if (!box) return;
  titleWithIcon(box, name, chatById(CHATS.active));
  box.hidden = !name;
}

/* A chat's icon, and the picker a press on it opens.

   Petar, 29 November 2026: "every chat has an icon. I would like to be able
   to click that emoji and pick a different one from a long list with search.
   we already have a search for that." A chat's icon is the emoji its title
   starts with (`rouh/chats.py`, `ensure_emoji`), so picking one renames the
   chat to the new emoji and the same words, and the list of chats announced
   back draws it everywhere the chat is named. The picker is the task icon's
   (`taskicon.js`, `RouhTaskIcon.pick`): the same search over every emoji and
   the words each is found by.

   Only a chat named by its own title has one to change: General is called
   General Chat, and a task's own chat is called by its task. */
/* The person's Robot chat, at its fixed id (`rouh/robotchat.py`, `PREFIX`). */
/** @param {any} chat */
function isRobotChat(chat) {
  return !!chat && String(chat.id || '').indexOf('robot-') === 0;
}

function chatIconParts(chat, name) {
  if (!chat || chat.draft || chat.id === CHATS.general) return null;
  var title = String(chat.title || '').trim();
  if (!title || (name != null && name !== chat.title) || !startsWithEmoji(title)) return null;
  var cut = title.search(/\s/);
  if (cut < 0) return null;
  return { emoji: title.slice(0, cut), words: title.slice(cut).trim() };
}

/* `name` into `box`, its emoji a button that changes it when it is the chat's
   own icon, and plain words otherwise. In the chat's head (`editable`) the
   words are a button too, which turns into a field to rename the chat. */
function titleWithIcon(box, name, chat, editable) {
  // A name being typed is not written over by a list of chats coming in.
  if (box.querySelector('input.chat-name-field')) return;
  var parts = chatIconParts(chat, name);
  box.textContent = '';
  var words = parts ? parts.words : (name || '');
  if (parts) box.appendChild(chatIconButton(chat, parts, 'chat-icon'));
  if (editable && chatNameEditable(chat, name)) {
    if (parts) box.appendChild(document.createTextNode(' '));
    box.appendChild(chatNameButton(chat, words));
    return;
  }
  box.appendChild(document.createTextNode(parts ? ' ' + words : words));
}

/* The chat's name, pressed to rename it in place.

   Petar, 7 December 2026: "when I click the icon/emoji in the chat title, I
   get options to change it. when I click the chat name nothing happens. I
   should be able to rename by clicking on it." So the words become a field
   with the whole name chosen, the way a desktop app's title does: Enter or
   pressing anywhere else keeps it, Escape puts it back, and an empty field
   keeps the old name. It is the same `rename_chat` Rename on the dots sends,
   with the chat's own emoji kept in front.

   Only a chat named by its own title has one to change here: General and the
   Robot chat are called by which chat they are, and a task's own chat by its
   task. */
function chatNameEditable(chat, name) {
  if (!chat || chat.draft || chat.id === CHATS.general || isRobotChat(chat)) return false;
  if (!name) return false;
  return chat.title ? name === chat.title : !chat.task;
}

var PENCIL = '<svg class="chat-name-pen" viewBox="0 0 16 16" width="13" height="13" aria-hidden="true"'
  + ' fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
  + '<path d="M10.5 2.8 13.2 5.5 5.6 13.1 2.5 13.6 3 10.4z"/><path d="M9.2 4.1 11.9 6.8"/></svg>';

/* The words, and a small pencil after them: on a touch screen, where there is
   no pointer to hover, the pencil is what says the name can be pressed
   (trial 1194, 7 December 2026: "Nothing hints that tapping it lets you
   rename"). */
/** @param {HTMLElement} b @param {string} words */
function chatNameWords(b, words) {
  b.innerHTML = '';
  b.appendChild(el('span', 'chat-name-words', words));
  b.insertAdjacentHTML('beforeend', PENCIL);
}

var NAME_SAVED = { chat: '', at: 0 };
var NAME_GLOW_MS = 900;

/** @param {HTMLElement} b @param {string} id */
function chatNameGlow(b, id) {
  var since = Date.now() - NAME_SAVED.at;
  if (NAME_SAVED.chat !== id || since >= NAME_GLOW_MS) return;
  b.style.animationDelay = (-since) + 'ms';
  b.classList.add('is-saved');
}

function chatNameButton(chat, words) {
  var b = el('button', 'chat-name', '');
  chatNameWords(b, words);
  chatNameGlow(b, chat.id);
  b.type = 'button';
  b.setAttribute('data-chat', chat.id);
  b.title = 'Rename';
  b.setAttribute('aria-label', 'Rename the chat ' + words);
  b.addEventListener('click', function (e) {
    e.preventDefault();
    e.stopPropagation();
    chatNameEdit(b);
  });
  return b;
}

/** @param {HTMLElement} button */
function chatNameEdit(button) {
  var chat = chatById(button.getAttribute('data-chat') || '');
  if (!chat) return;
  var parts = chatIconParts(chat, null);
  var was = (button.querySelector('.chat-name-words') || button).textContent || '';
  var field = /** @type {HTMLInputElement} */ (el('input', 'chat-name-field'));
  field.type = 'text';
  field.value = was;
  field.setAttribute('aria-label', 'Name of the chat');
  field.title = 'Enter keeps it, Esc puts it back';
  field.setAttribute('enterkeyhint', 'done');
  field.autocomplete = 'off';
  field.spellcheck = false;
  field.size = Math.max(8, was.length + 2);
  var done = false;
  function finish(keep) {
    if (done) return;
    done = true;
    var said = field.value.trim();
    var changed = keep && said && said !== was;
    var sent = false;
    if (changed) {
      var title = parts ? parts.emoji + ' ' + said : said;
      sent = send({ type: 'rename_chat', id: chat.id, title: title });
      if (!sent) notify('Rouh is not connected just now. Try again in a moment.');
    }
    chatNameWords(button, sent ? said : was);
    button.setAttribute('aria-label', 'Rename the chat ' + (sent ? said : was));
    if (field.parentNode) field.replaceWith(button);
    // The head is drawn again with whatever came in while it was typed.
    showCrumb();
    // A short glow on the new name says it was kept, carried on across the
    // head drawn again when the list of chats comes back with the new name.
    if (sent) {
      NAME_SAVED.chat = chat.id;
      NAME_SAVED.at = Date.now();
      var shown = document.querySelector('#crumbTitle button.chat-name');
      if (shown) chatNameGlow(/** @type {HTMLElement} */ (shown), chat.id);
    }
    if (!keep || document.activeElement === document.body) {
      var again = document.querySelector('#crumbTitle button.chat-name');
      if (again) /** @type {HTMLElement} */ (again).focus();
    }
  }
  field.addEventListener('keydown', function (e) {
    e.stopPropagation();
    if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); finish(true); }
    else if (e.key === 'Escape') { e.preventDefault(); finish(false); }
  });
  field.addEventListener('input', function () {
    field.size = Math.max(8, field.value.length + 2);
  });
  field.addEventListener('blur', function () { finish(true); });
  field.addEventListener('click', function (e) { e.stopPropagation(); });
  button.replaceWith(field);
  field.focus();
  field.select();
}

/* The dots' Rename does the same in place when the head shows the name. */
function chatNameEditHere() {
  var b = document.querySelector('#crumbTitle:not([hidden]) button.chat-name');
  if (!b || !(/** @type {HTMLElement} */ (b)).offsetWidth) return false;
  chatNameEdit(/** @type {HTMLElement} */ (b));
  return true;
}

function chatIconButton(chat, parts, cls) {
  var b = el('button', cls, parts.emoji);
  b.type = 'button';
  b.setAttribute('data-chat', chat.id);
  b.setAttribute('aria-label', 'Change the icon of ' + parts.words);
  b.title = 'Change the icon';
  b.setAttribute('aria-haspopup', 'dialog');
  // Enter on it is its own press, never the search box's "open this row".
  b.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' || e.key === ' ') e.stopPropagation();
  });
  return b;
}

function chatIconPick(button) {
  var picker = window.RouhTaskIcon;
  var chat = chatById(button.getAttribute('data-chat') || '');
  var parts = chatIconParts(chat, null);
  if (!picker || !chat || !parts) return;
  picker.pick(button, {
    label: 'Icon of ' + parts.words,
    pick: function (emoji, done) {
      emoji = String(emoji || '').replace(/\s+/g, '');
      if (!emoji) { done('Pick an emoji.'); return; }
      if (emoji === parts.emoji) { done(); return; }
      if (!send({ type: 'rename_chat', id: chat.id, title: emoji + ' ' + parts.words })) {
        done('Rouh is not connected just now. Try again in a moment.');
        return;
      }
      done();
    }
  });
}

// One press anywhere on the page: the chat's head, the top line on a phone,
// and its row in the search box all draw the same button.
document.addEventListener('click', function (e) {
  var t = /** @type {any} */ (e.target);
  var b = t && t.closest ? t.closest('button[data-chat].chat-icon, button[data-chat].find-chat-icon') : null;
  if (!b) return;
  e.preventDefault();
  e.stopPropagation();
  chatIconPick(b);
}, true);

/* The chat's title at the top of a phone's screen, and the line it is in.

   The line is what the chat belongs to - the chat it was forked from, the
   task it is part of, its project - as bubbles, and the chat's own title
   after them. Petar, 5 October 2026 (fr_511d4b99d903): "Very chat should
   display its title on top, and its parent should be to the left and if it
   is too long to fit it is draggable. But the beginning of the title is the
   beginning of the chat. Parent title bubble just shows on the left side
   that exists to hint you that it exists and if you want to see it, you can
   drag that line to the right."

   So it rests with the title a little in from the left edge and the end of
   the bubble before it showing in that little, and a finger drags the line
   either way. A line short enough to fit is given room after the title so
   it can rest the same way: the title is always where the eye starts. It
   rests again only when what is in it changes or it changes size, never
   under a finger that has just moved it because a list came in.

   Replaced (5 December 2026): the sliver of the bubble before the title is
   gone. Petar, with a screenshot of his iPhone: "The title bar also can be
   scrolled left and right but somehow something is in the way top. The
   title bar is somehow offset by half a finger. Maybe there was a logo
   before there." So the title rests at the line's own edge, the edge the
   canvas glyph keeps from the other side, with nothing showing in front of
   it; the line still drags to show what is before it. In a fork the strip
   on the left is the way back, so the fork glyph is not in front of the
   title on a phone either (app.css). */
var LINE = { key: '', frame: 0 };

function showCrumbTitle(name) {
  var title = $('crumbTitle');
  if (!title) return;
  titleWithIcon(title, name, chatById(CHATS.active), true);
  title.hidden = !name;
  // After the rest of the head is written, whose chips are in the line too.
  if (!LINE.frame) LINE.frame = requestAnimationFrame(function () {
    LINE.frame = 0;
    crumbLineRest(false);
  });
}

function crumbLineRest(again) {
  var line = $('crumbLine'), title = $('crumbTitle'), end = $('crumbEnd');
  // A desk's line is nothing of its own and has no width to scroll.
  if (!line || !title || !end || !line.clientWidth) return;
  var chips = line.querySelectorAll('.crumb-project:not([hidden])');
  var key = CHATS.active + '\n' + title.textContent + '\n' + line.clientWidth;
  for (var i = 0; i < chips.length; i++) key += '\n' + chips[i].textContent;
  if (!again && key === LINE.key) return;
  LINE.key = key;
  end.style.width = '0px';
  line.style.maxWidth = '';
  if (title.hidden) { line.scrollLeft = 0; return; }
  var pad = parseFloat(getComputedStyle(line).paddingLeft) || 0;
  // A fork's title begins with the fork glyph in front of it.
  var fork = $('crumbFork');
  var head = fork && !fork.hidden && fork.offsetWidth ? fork : title;
  var at = head.getBoundingClientRect().left - line.getBoundingClientRect().left + line.scrollLeft;
  var want = Math.round(at - pad);
  if (want <= 0) { line.scrollLeft = 0; return; }
  // The pill is as wide as the name at rest, not as the name and what stands before it.
  line.style.maxWidth = Math.ceil(title.getBoundingClientRect().right - head.getBoundingClientRect().left + end.offsetWidth) + 'px';
  var short = want + line.clientWidth - line.scrollWidth;
  if (short > 0) end.style.width = (end.offsetWidth + short) + 'px';
  line.scrollLeft = want;
}

// The line coming onto the screen - back from the canvas, a window turned
// on its side - or its title finishing in its real font is a line of a new
// size, and rests again.
if ($('crumbLine') && window.ResizeObserver) {
  new ResizeObserver(function () { crumbLineRest(false); }).observe($('crumbLine'));
  if ($('crumbTitle')) new ResizeObserver(function () { crumbLineRest(true); }).observe($('crumbTitle'));
}

// Everything the server said about the chats, from `ready` or from `chats`.
/** @param {Partial<import('./protocol').ServerMessages['chats']>} m a chats, a ready, or the active chat and forks a switch brings */
function applyChats(m) {
  if (!m) return;
  var was = CHATS.draft;
  if (Array.isArray(m.chats)) { CHATS.list = m.chats; CHATS.listed = true; navRename(); }
  if ('draft' in m) CHATS.draft = m.draft || null;
  draftMade(was);
  if (Array.isArray(m.folders)) CHATS.folders = m.folders;
  if (Array.isArray(m.answering)) {
    var answeringWas = CHATS.answering.join(' ');
    CHATS.answering = m.answering;
    // Metabolism's Chats tab draws a free chat answering from this (app/freechat.js).
    if (answeringWas !== m.answering.join(' ')) document.dispatchEvent(new CustomEvent('rouh:answering'));
  }
  // Which chat the person is in - unless this page is at the front door,
  // which is in none. The list is still drawn from this message; which of
  // its rows is open is the one thing not taken from it (see 10g).
  if (m.active_chat && !ADDR.front) CHATS.active = m.active_chat;
  if (m.general !== undefined) CHATS.general = String(m.general || '');
  if (m.general) {
    // Rouh's row in the sidebar is a link to it (`linkTo`), from now on.
    if ($('generalRow')) linkFresh($('generalRow'));
  }
  // The forks laid out around the chat that is active, and the ones marked
  // in it. Before the head is drawn, which names a fork's parent from them.
  if (m.forks) forksTake(m.forks);
  showCrumb();
  ownerFollow();
  // The projects on the runs page and General's dot are drawn from these same
  // chats, so they are drawn from the same message.
  renderThreads();
  // And the latest chats in Search, when it is open with nothing typed.
  if (FIND && FIND.open && !FIND.q) findAsk(true);
  // And the task's page on the canvas, when it lists one of them.
  canvasChatsFollow();
  // Which chat is the active one arrives here as well as in `chat_switched`
  // - it is part of `ready`, which is how a page that has just opened learns
  // what it is showing - and the address falls back to that chat whenever
  // the canvas is showing nothing of its own (see 10f). So this is where a
  // page that opened at the front door settles on an address.
  addrTouch();
  // And Chats, the home, reads its list again (app/chathome.js).
  document.dispatchEvent(new CustomEvent('rouh:chats'));
}

// Opening a chat. It is asked of the server and nothing
// is changed here: the server decides which chat is active and tells every
// tab, this one included, so there is one answer rather than a guess here
// and a correction a moment later.
/** @param {string} id @param {string} [strip] the end of the strip to lay out with it, when an address names one
    @param {boolean} [along] a slide along the strip of sub-chats, which leaves the canvas as it is */
function openChat(id, strip, along) {
  if (!id) return;
  var asked = OPEN_ASKED;
  OPEN_ASKED = false;
  // With no connection there is no server to ask: a chat this device keeps opens from its copy,
  // forks and all, on the Offline page (app/offlineview.js).
  var off = window.RouhOffline;
  if (off && !off.online() && off.hasChat(id)) { off.open('chats', id); return; }
  chatIsWanted();
  // Opened on purpose, even the chat already open behind Chats, the list of every chat: the list gives
  // way to it (app/chathome.js).
  chatWanted(id, asked);
  if (along) OPENED.id = ''; else chatOpened(id);
  /** @type {import('./protocol').ToServer<'open_chat'>} */
  var ask = { type: 'open_chat', id: id };
  if (typeof strip === 'string') ask.strip = strip;
  // Asked first, so the server works on it while this page draws, and on the screen now from what this
  // page kept of it; the server's answer confirms it (`quickOpen`).
  var from = CHATS.active;
  send(ask);
  quickOpen(id, strip, from);
  // Watched until it is open, so a press into a socket a phone left dead is not lost (`moveAsked`).
  moveAsked(id);
  boxFit();
}

/* A chat opened by its own address - a chat's row pressed on a task's or a
   project's page, a search result, a pasted link - is a chat the person
   wants to look at. At a desk it is the column beside the canvas, and
   `chatIsWanted` unfolds it; on a phone it is the other pane, so the pane
   goes to it, and `onChatSwitched` keeps it there rather than sliding the
   phone back to the task's page, which it otherwise does for a task's own
   chat so that a task opened shows its page. Petar, 4 October 2026 (fr_c497aa8de75f): "On
   the task I click the chat. It seems the chat loads but the screen
   doesn't change to the chat." */
var CHAT_SHOW = '';
/** @param {string} id @param {string} [strip] */
function chatShow(id, strip) {
  if (!id) return;
  if (narrow()) { CHAT_SHOW = id; setPane('chat'); }
  OPEN_ASKED = true;
  openChat(id, strip);
}

/* A chat asked for on purpose - a link to it, on a task's page or anywhere, a row, a search result - goes on
   the screen, and Chats, the list of every chat, gives way to it (app/chathome.js). Every road that shows a
   chat by its id says so here, the one already open behind the list included. Petar, 17 December 2026: "in
   the task, there is a chat link on the page. If I click it, it loads the list of chats, not the chat itself.
   So something major is broken, not the chat button itself." The link named the chat already open, and the
   road for that (`addrAsk`) moved the phone to the chat side without saying so, so the list stayed; and a
   press inside the task's page never reaches this page, so the list could not tell it was a press at all.
   `asked` is a person's own asking (`chatShow`), which the list always obeys; without it, the list gives way
   only once the page has been pressed or has a chat of its own behind the list (a chat the page opens by
   itself as it starts is not asked for). @param {string} id @param {boolean} [asked] */
var OPEN_ASKED = false;
function chatWanted(id, asked) {
  document.dispatchEvent(new CustomEvent('rouh:chat-wanted', { detail: { id: id, asked: !!asked } }));
}

// This tab's chat changed. What was on the screen belonged to the
// chat it was in a moment ago, so the transcript is emptied and this
// one's is drawn, and the canvas reads this one's cards back from the start.
/** @param {import('./protocol').FromServer<'chat_switched'>} m */
function onChatSwitched(m) {
  var chat = m.chat || {};
  // Whether this is the chat the front door asked for, read before anything
  // below moves the page off it (see 10g).
  // And only the new chat it asked for, a draft of no task: another chat opened first is not it.
  var fresh = FRESH.asked && !!chat.draft && !chat.task;
  if (FRESH.asked && !fresh) freshChatLost();
  // The second half of opening a task's page, when the bar already said the
  // first half: this writes over that entry rather than adding one (`ADDR`).
  if (ADDR.thread && chat.task === ADDR.thread && ADDR.half && ADDR.half === ADDR.at) {
    ADDR.replace = true;
  }
  ADDR.thread = '';
  ADDR.half = '';
  // The panels this chat was left with, or starts with - unless this is a
  // move along a strip of forks, where the canvas is the strip's.
  if (chat.id && !FORKS.within && !FORKS.same) panelsForChat(chat);
  panelsHold(true);
  // Chats, the list of every chat, gives way to a chat being opened (app/chathome.js). The box goes to the
  // chat once the page is in it, below (`boxHold`), never to the one being left on the way.
  if (chat.id) boxHold(true);
  if (chat.id && !FORKS.same) document.dispatchEvent(new CustomEvent('rouh:chat-opened', { detail: { id: chat.id } }));
  if (chat.id) {
    // The chat being left, kept again as it is now once the person has moved on, when it changed
    // while they were in it: coming back to it is then as quick as going to it (`quickGlance`).
    var left = CHATS.active;
    if (left && left !== chat.id) setTimeout(function () { quickGlance(left, true); }, QUICK_AGAIN_MS);
    CHATS.active = chat.id;
    tabChatKeep(chat.id);
    // Which task's thread is open now, however it was opened - here, on the
    // phone, or out loud - so the canvas never asks for one that is already
    // open and never fails to ask for one that is not (`pickThread`).
    shared.THREAD_ASKED = chat.task || '';
    // A chat made a moment ago is not in the list yet: the list follows in
    // its own message. Putting it in here is what stops the name beside
    // "Transcript" going blank for the instant in between.
    //
    // Unless it is a draft: a task opened, or New chat pressed, with nothing
    // said yet. That is not a chat and goes in no list; it is kept beside
    // them until the first thing said in it makes it one, under this same
    // id, and the list that arrives then has it in.
    //
    // Nor is a fork: it is in no list at all, and its row is kept beside
    // them for the same reason a draft's is (`FORKS.rows`).
    var known = chatById(chat.id);
    if (chat.draft) CHATS.draft = chat;
    else if (chat.fork_of) FORKS.rows[chat.id] = chat;
    else if (known) { known.title = chat.title || known.title; known.folder_id = chat.folder_id || null; }
    else CHATS.list.unshift(chat);
    // Attachments are uploaded to /attachments/{chat} before the message
    // carrying them is sent, so this has to follow the chat and not the tab.
    S.sessionId = chat.id;
    boxHold(false);
    var idBox = $('sessId');
    if (idBox) { idBox.textContent = chat.id; idBox.title = chat.id; }
  }
  // The chat the page's arrival put aside, said with the way back (`addrLeftSaid`).
  addrLeftSaid(chat);
  // The sound of the thread being left goes with it. It is that thread's
  // answer being spoken, the person has just opened another one, and a voice
  // that carried on would be talking over what they moved to look at. It
  // also settles the screen: an `audio_end` for a thread this page is no
  // longer showing is one it will never draw, and the Stop control waits on
  // that message (`stillSpeaking`).
  stopPlayback();
  // A chat of the strip that was kept as it was is back on the screen
  // already, cards and all (`forkResume`): nothing is read again. Nor is the
  // chat already on the screen, sent again with only its strip changed
  // (Back onto a strip, Rouh in the navigation): wiping it and drawing it
  // again is what threw the reader back to its end.
  var same = FORKS.same;
  FORKS.same = false;
  var again = FORKS.again;
  FORKS.again = false;
  var resumed = !!FORKS.resumed || same;
  if (!resumed) {
    wipeTranscript();
    restoreTranscript(m.transcript);
    // And where what came before it begins, for reading it back as the reader scrolls up.
    // A chat drawn on a press from what was kept of it carries its own mark (`quickOpen`); a move
    // along the strip goes on from the mark this page had.
    if (m.local && m.older === undefined) olderMoved(chat.id || '');
    else olderFrom(chat.id || '', m.older || '');
    // What the page is up to in it, read with it (`catchUp`).
    if (!m.local || typeof m.last_id === 'number') seenSet(chat.id || '', m.last_id);
  } else if (!same) olderBack(chat.id || '');
  // The server's answer to a move the page made itself says it for a chat
  // the page had no mark for.
  else olderLearn(chat.id || '', m.older || '');
  showCrumb();
  // Along a strip of forks the canvas is the strip's, not the chat's: what
  // was on it stays, and only this chat's own cards are read back into its
  // conversation. "It opens up and slides to show itself, and the canvas
  // does not move" (`rouh/forks.py`).
  var within = FORKS.within;
  FORKS.within = 0;
  // A chat put back as it was kept may have been written into since (`catchUp`).
  if (resumed) { cardWaysSay(); cardsAdriftSay(); if (!same) setTimeout(function () { catchUp(true); }, 0); }
  else if (within) { resetStreamCards(); cardsAdriftSay(); }
  else resetCanvas();
  // Whatever was being written belonged to the thread that was on screen a
  // moment ago and is still being written there; this thread has a turn of
  // its own or it has none. Coming back to one that is still being answered
  // shows it being answered, from the words it has so far.
  //
  // Unless this is the fresh chat the front door asked for: it is empty, and
  // there was nothing on the screen to stand down. Settling anyway is what
  // would take the orb off listening in the middle of the first sentence
  // said at the front door (see 10g).
  if (fresh) S.turn = 0; else if (!resumed) pickUpRunningTurn(m.running);
  // The server's answer to a move this page made itself (`stripGo`) is the
  // first word on a turn running in that chat that the page had not heard.
  else if (same && m.running && !turnIsRunning()) pickUpRunningTurn(m.running);
  /* The canvas follows the conversation.
   *
   * A chat a numbered task owns **is** that task, so being in it means
   * having its page on the canvas; a loose chat has no page of its own, so
   * whatever is loaded there belongs to something else and goes. The rail
   * has always done this when a thread is picked in it (`openThread`), and
   * doing it here instead of there is what makes it true however the chat
   * was opened: from the list, from a link, from Back, from the phone, or
   * out loud. It is also what lets one address say both which conversation
   * you are in and what is beside it - `/task/<folder>` would otherwise
   * sometimes mean the task's page and sometimes a bare canvas.
   *
   * Nothing is reloaded when the canvas is already on it: `pickThread` is
   * answered by the `THREAD_ASKED` set above, so this cannot ask the server
   * for the thread it has only just been told about.
   */
  var addressed = !!(ADDR.forChat && ADDR.forChat === chat.id);
  ADDR.forChat = '';
  var shown = !!(CHAT_SHOW && CHAT_SHOW === chat.id);
  CHAT_SHOW = '';
  // The chat of the task's or step's page on the canvas, which the bottom bar's Chats asked for
  // (`pageChatShow`): the server picked which, and it is the one the person is taken to.
  if (PAGE_CHAT.at && Date.now() - PAGE_CHAT.at < 20000 && !chat.fork_of) shown = true;
  PAGE_CHAT.at = 0;
  /* The task the chat belongs to: its own, or for a nested chat (a fork, which has no task of its own) the
     task of the chat it came off, however deep (`chatHome`). Petar, 18 December 2026: "If a chat is related
     to a task, the task needs to open in the Content tab when I open the chat, no matter whether the chat is
     the main chat for the task or a subchat of another chat for that task." Until then a fork opened from
     the Chats list, a link or Back put nothing beside itself, and the Content tab went blank. Loading the
     task's page leaves the fork open: the conversation on screen is already that task's
     (`chatInCanvasTask`). */
  var home = chat.task ? String(chat.task) : (chat.fork_of && chat.id ? chatHome(chat.id) : '');
  // `stayed`: a move along the strip of forks, the chat on screen with its strip changed, or the server's
  // answer drawing again a chat this page drew on the press (`quickOpen`), which was placed then. Whatever
  // the canvas holds - a card, a task's page, a run - stays put, unless the person opened this chat.
  // `addressed`: an address named this conversation, and what is beside it too, so the canvas is the
  // address's to set. A subtask's chat is beside the subtask's page.
  canvasForChat(String(chat.id || ''), home, { stayed: !!within || same || again,
    shown: shown || !!within || same || again, addressed: addressed || !!ADDR.wanted });
  shared.LEFT_UP = 0;
  panelsHold(false);
  // The conversation is the thing the address falls back to when the canvas
  // is showing nothing of its own, so a chat opened here - or on the phone,
  // or out loud - is a chat the bar has to say (see 10f).
  addrTouch();
  // And whatever was said at the front door while there was nothing to say
  // it in: this is the conversation it asked for (see 10g).
  if (fresh) freshChatOpened();
  // And whatever was typed into a project's own box, which asked for this
  // conversation the same way and for the same reason (`projectChat`).
  projectSaidIt(chat);
  // And what a task's page asked to have said in it (`taskChat`).
  taskSaidIt();
  // And the question this tab has just sent as a fork, which opened this
  // chat to be asked in (`sendTyped`).
  forkTypedArrived(chat);
  // On a phone the panes are one at a time, and a chat opened from the list
  // is read in the conversation. Going there is what the click was for, and
  // the list has done its job, so it closes behind them: "All chats and
  // tasks", on the chevron beside the chat's name, is what opens it again.
  // On a wide screen every column is already on the page and the list
  // stays.
  //
  // Unless the conversation only moved because a task was loaded in the
  // canvas. Picking a task is picking its thread, so the thread follows -
  // but the person asked for the task, and being thrown onto an empty
  // conversation and made to press the corner glyph to see what they
  // pressed for is not what they asked for. They stay on what they loaded.
  //
  // Start chat on the task's own page is the exception: the person asked
  // for the conversation, not for the page they were already on. So is the
  // chat itself pressed, on that page's Chats list or anywhere else that
  // opens it by its own address (`chatShow`).
  var asked = shown || (!!chat.task && chat.task === shared.TASK_CHAT_ASKED);
  shared.TASK_CHAT_ASKED = '';
  if (!narrow()) return;
  // A move along the strip of forks - the parent's strip pressed, an arrow,
  // a slide - is made from the conversation and is the conversation the
  // person asked for, and so is the server's answer to it, the chat on
  // screen sent again: the phone stays on the pane it is on. Petar, 17
  // December 2026: the parent chat's strip of a fork of a task's chat
  // pressed "switches me to the content tab, instead of keeping at chat
  // and just going to parent chat", because the parent is the task's own
  // chat and the task's page was on the canvas.
  // The same for a chat drawn on the press and drawn again from the server's answer: the press chose the
  // pane, and the answer used to put a phone on the task's page instead of the chat that was pressed.
  if (within || same || again) return;
  // Chats still on the screen after this chat came (Back onto an entry with the list over a task's page,
  // app/chathome.js `chHolding`) is the chat side's, so that side stays.
  var list = document.documentElement.classList.contains('chats-list');
  setPane(!asked && !list && tasksViewing() && canvasOn(chat.task) ? 'canvas' : 'chat');
}

/* ---------- forks ----------

   Petar, 24 September 2026 (fr_6fd33e631405): "anytime I'm in a
   conversation and don't understand something, I would like to ask for
   clarification. That might trigger an entirely new conversation, but at
   the same time, I don't want to lose where we are in the main thread."

   `rouh/forks.py` is what a fork is. This is the page's half:

   - **Fork, beside Send**, or Ctrl+Shift+Enter (Cmd on a Mac), sends what
     is typed into a new fork of this chat instead of into it. The fork
     opens to the right, and this chat stays on the left.
   - **The strip.** The chats a fork hangs between are a row in the
     conversation's column, left to right: where it all started, each fork
     of the one before, and the canvas after all of them, where it always
     was. The chat being talked in is the column, and the chats either side
     of it are themselves, cut off by its edges; the row slides sideways
     (the row, below). The canvas does not move.
   - **The marks.** Every fork is marked in the conversation it came off,
     where it came off, with the whole of what was asked in it, and the mark
     opens it again: after it is closed, or when another fork of the same
     chat has taken its place on the strip.
   - **Closing** a fork, from the cross in its own corner, takes it and
     every fork below it off the strip, and puts the person back in the chat
     it came off when they were in it. Nothing is deleted.
   - **Every chat of the strip stays as it is** while another is on screen,
     a turn still running in it included, and nothing is read back when it
     is slid into view again (`forkPark`). */

function forkIcon(size) {
  var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('width', String(size));
  svg.setAttribute('height', String(size));
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '2');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  // Petar's pick, 19 November 2026 ("6c"), the same as the Fork button's; turned upside down on 7 December 2026,
  // so the branch goes down ("I want to have the sense that the flow is going down, not up").
  svg.innerHTML = '<path d="M7 3v18"/><path d="M7 9c0 5 4 8 11 8"/><path d="m15 20 3-3-3-3"/>';
  return svg;
}

/* What a chat on the strip is called: the name it goes by everywhere else
   on the page (`threadName`), from whichever row there is.

   Not the strip's `title` on its own, which is the chat's stored title.
   General's is whatever the model last wrote from what was said in it, so
   until 26 September 2026 (fr_8f780f8b2c92) a fork of General opened about
   a contact's login said at the top of the screen that it was a "Fork of
   🚀 Deploy service restart issue", a chat nowhere on the list, while the
   list and General's own head both said General. */
function forkName(id) {
  var chat = chatById(id);
  for (var i = 0; !chat && i < FORKS.strip.length; i++) {
    if (FORKS.strip[i].id === id) chat = FORKS.strip[i];
  }
  return chat ? threadName(chat) : 'the chat it came from';
}

function forkIds() {
  var out = [];
  for (var i = 0; i < FORKS.strip.length; i++) out.push(FORKS.strip[i].id);
  return out;
}

/* Whether a `chat_switched` is a move along the strip on screen, and from
   which side. Read off the strip the message carries and the one the page
   had, so opening a fork (the new strip has both), going back along one
   (both strips have both) and closing one (only the old strip had the fork)
   are all moves along it, and opening any other chat is not. */
/** @param {import('./protocol').FromServer<'chat_switched'>} m */
function forkWithin(m) {
  var to = m.chat && m.chat.id, from = CHATS.active;
  if (!to || !from || to === from || ADDR.front) return 0;
  var next = [];
  var laid = (m.forks && m.forks.strip) || [];
  for (var i = 0; i < laid.length; i++) next.push(laid[i].id);
  var a = next.indexOf(from), b = next.indexOf(to);
  if (a >= 0 && b >= 0) return b < a ? -1 : 1;
  var prev = forkIds();
  a = prev.indexOf(from); b = prev.indexOf(to);
  if (a >= 0 && b >= 0) return b < a ? -1 : 1;
  return 0;
}

function forksTake(f) {
  FORKS.strip = Array.isArray(f.strip) ? f.strip : [];
  FORKS.marks = Array.isArray(f.marks) ? f.marks : [];
  FORKS.bare = !!f.bare;
  // A fork that is in the lists now was detached (Unlink, `detachAsk`), here or
  // in another tab: the row the strip kept for it is the list's from here
  // on, which does not call it a fork. Where it went is said by the bar the
  // move puts up in the tab that detached it (`detachAnswered`).
  for (var id in FORKS.rows) {
    for (var n = 0; n < CHATS.list.length; n++) {
      if (CHATS.list[n].id === id) { delete FORKS.rows[id]; break; }
    }
  }
  forkKeptFollow();
  forkPeeksFollow();
  for (var i = 0; i < FORKS.strip.length; i++) {
    var c = FORKS.strip[i];
    if (!c.fork_of) continue;
    // The strip's row is fresher about the title and the count; the row the
    // switch carried knows everything else a chat row says.
    var row = FORKS.rows[c.id] || { id: c.id, task: '', folder_id: null, loose: true };
    row.title = c.title; row.titled = c.titled; row.messages = c.messages;
    row.fork_of = c.fork_of;
    FORKS.rows[c.id] = row;
  }
  // Drawn again only when what it draws has changed. A `chats` arrives
  // whenever anything about any chat does - a turn starting or ending
  // anywhere, a title written - and drawing the strip from it each time took
  // the chats beside this one off and put them back, and put the row back in
  // the middle under a finger that was moving it. A strip that is
  // the same is left exactly as it is.
  var drawn = forkDrawnAs();
  if (drawn !== FORKS.drawn) {
    if (STRIP.touching || STRIP.moving) FORKS.later = true;
    else { FORKS.drawn = drawn; forksPaint(); }
  }
  var marked = JSON.stringify(FORKS.marks) + ' ' + forkIds().join(' ');
  if (marked !== MARKS_DRAWN) forkMarksDraw();
  forkBtnPaint();
}

// What the strip as drawn depends on: which chats, which of them is in the
// middle, and what each beside it says of itself.
function forkDrawnAs() {
  var parts = [CHATS.active || '', ADDR.front ? 'front' : '', headFloats() ? 'phone' : narrow() ? 'tablet' : 'desk'];
  for (var i = 0; i < FORKS.strip.length; i++) {
    var c = FORKS.strip[i];
    parts.push(c.id + ':' + c.messages + ':' + c.title + ':' + (c.fork_of || ''));
  }
  return parts.join('|');
}

// A strip that changed while a finger was on it, drawn once it is lifted.
function forkDrawLater() {
  if (!FORKS.later || STRIP.touching || STRIP.moving) return;
  FORKS.later = false;
  FORKS.drawn = forkDrawnAs();
  forksPaint();
}

/* The chat's head over the whole column while there are strips either side of the chat (Petar, 17
   December 2026, on a sub-chat of a task's chat: the strips "should not go all the way up ... the top
   line which is the emoji icon, the title, the options and the X should take the entire space from the
   very left to the very right"). On a computer and a tablet the head is a row in the chat's card, so it is
   moved out of the card into `#chatHeadLift`, above the row of strips, and back into the card when the
   strips go. On a phone the head is fixed to the window already, and the style sheet keeps it at full
   width there and starts the strips under it. */
function headFloats() { return window.matchMedia('(max-width: 640px)').matches; }

/** @param {boolean} on */
function headLift(on) {
  var lift = $('chatHeadLift'), card = document.querySelector('#chatSelf .panel-transcript');
  if (!lift || !card) return;
  var up = on && !headFloats();
  var crumb = up ? card.querySelector(':scope > .crumb') : lift.querySelector(':scope > .crumb');
  if (crumb) {
    if (up) lift.appendChild(crumb);
    else card.insertBefore(crumb, card.firstChild);
  }
  lift.hidden = !up;
}

// A phone turned on its side, or a window drawn across that width: the head goes to the other place at once.
window.matchMedia('(max-width: 640px)').addEventListener('change', function () {
  if (STRIP.touching || STRIP.moving) FORKS.later = true;
  else forksPaint();
});

function forksPaint() {
  var left = $('forkLeft'), right = $('forkRight'), col = $('chatCol'), row = $('forkRow');
  if (!left || !right || !col || !row) return;
  FORKS.drawn = forkDrawnAs();
  stripSettle();
  left.innerHTML = '';
  right.innerHTML = '';
  var strip = FORKS.strip, at = -1, i;
  for (i = 0; i < strip.length; i++) if (strip[i].id === CHATS.active) at = i;
  var forked = strip.length > 1 && at >= 0 && !ADDR.front;
  FORKS.home = chatsHomeWanted();
  var home = FORKS.home && !ADDR.front;
  var on = forked || home;
  left.hidden = !(home || (forked && at > 0));
  right.hidden = !forked || at === strip.length - 1;
  col.classList.toggle('stripped', on);
  headLift(on);
  // A sub-chat's own number on its path, in its title before its icon, as the strips on the left number the
  // chats above it: with 1, 2, 3 on the bar and 4 here, the bar reads as the way up (trial 2052: a tester
  // could not tell what the strips' numbers meant). On a phone the title is the pill, so it is inside it.
  var title = $('crumbTitle');
  if (title) {
    if (forked && at > 0) title.setAttribute('data-depth', String(at + 1));
    else title.removeAttribute('data-depth');
  }
  // The cross in the corner of the chat being talked in, when it is a fork.
  // Unlink is on its three dots since 4 November 2026, not a circle here.
  var self = $('chatSelf'), lifted = $('chatHeadLift');
  var had = document.querySelectorAll('#chatSelf > .fork-x, #chatCol .crumb > .fork-x');
  for (i = 0; i < had.length; i++) had[i].remove();
  if (!on) { forkRoom(0); STRIP.ids = ''; STRIP.active = ''; STRIP.placed = false; return; }
  if (self && forked && strip[at].fork_of) {
    // In the head when the head is lifted over the strips (`headLift`), just before Hide, so the cross
    // is the head's last glyph but one; otherwise floating in the chat's own corner, as before.
    var crumbUp = lifted && !lifted.hidden ? lifted.querySelector('.crumb') : null;
    if (crumbUp) crumbUp.insertBefore(forkX(strip[at]), $('chatHide'));
    else self.appendChild(forkX(strip[at]));
  }
  if (!forkWholeRow()) {
    // The bar on the left is the whole path up, one strip a level, and nothing else leads up: Chats at the
    // top (`chatsStrip`), then every chat this one came from, the main chat first and the parent last, so
    // the parent stands nearest. Petar, 20 December 2026, of the bar split into Chats and the parent: "I
    // kind of love that. that by itself could replace the dropdown. we can have space for up to 3,4 deep
    // level". So the count and its menu of the whole path are gone, and a path deeper than `FORK_UP` keeps
    // its nearest chats, each numbered from the main chat, so the numbers still say how deep it goes.
    // The fork from this one is the strip on the right.
    var ups = [];
    for (i = forked ? Math.max(0, at - FORK_UP) : at; forked && i < at; i++) ups.push(forkStrip(strip[i], i, 'left'));
    if (home) ups.unshift(chatsStrip(ups.length > 0));
    if (ups.length > 1) left.appendChild(forkStack(ups));
    else if (ups.length) left.appendChild(ups[0]);
    if (forked && at < strip.length - 1) right.appendChild(forkStrip(strip[at + 1], at + 1, 'right'));
  } else if (forked) {
    for (i = 0; i < at; i++) left.appendChild(forkPane(strip[i], i));
    for (i = at + 1; i < strip.length; i++) right.appendChild(forkPane(strip[i], i));
  }
  // Only a side chat's strips widen the column: Chats' strip takes its room from the chat, so going between
  // Chats and a chat never moves the canvas.
  forkRoom(forked ? forkRoomFor(strip.length) : 0);
  stripPlace();
  stripNamesFit();
  for (i = 0; forked && i < strip.length; i++) if (i !== at) forkPeekAsk(strip[i]);
}

function forkPane(chat, index) {
  var pane = el('div', 'fork-pane');
  pane.setAttribute('data-chat', chat.id);
  pane.setAttribute('role', 'group');
  var name = forkName(chat.id);
  pane.setAttribute('aria-label', (index === 0 ? 'Main chat: ' : 'Sub-chat: ') + name);
  pane.title = name;
  var look = forkLook(chat);
  // Looked at, not used: nothing in it takes a press or a focus, and a press
  // anywhere on it lands on the card, which slides it in.
  look.setAttribute('inert', '');
  // And read out as the card's own label, not as a second set of every
  // control on the page.
  look.setAttribute('aria-hidden', 'true');
  pane.appendChild(look);
  // Its own cross, which is a real one: the copy under it is only looked at.
  if (chat.fork_of) pane.appendChild(forkX(chat));
  pane.addEventListener('click', function () { stripTo(chat.id); });
  return pane;
}

/* ---------- at a desk: strips either side, and the count in the head ----------

   Petar, 26 October 2026 (fr_341089f4b07a): "please implement this setup for
   chats and canvas. title bar alignments, forks in sidebars", with a mockup
   of a fork between the chat it came off and the fork from it, each of those
   a dimmed strip with its number and its name read sideways, and in the
   fork's head a back arrow, the count ("2 / 3", which opens the whole path),
   and an on arrow, before its name. A press on a strip, an arrow, a row of
   the path or a sideways stroke of a trackpad opens that chat at once
   (`stripGo`). The rest of the strip is not drawn at a desk: the count says
   it is there and the path lists it. A phone has the same strips since
   5 December 2026 (`forkWholeRow`), narrower, and its head has no count:
   the strip beside it is the way back. */
/** @param {any} chat @param {number} index @param {string} side */
function forkStrip(chat, index, side) {
  var name = forkName(chat.id);
  var b = el('button', 'fork-pane fork-strip is-' + side);
  b.type = 'button';
  b.setAttribute('data-chat', chat.id);
  b.setAttribute('aria-label', (index === 0 ? 'Main chat' : 'Sub-chat ' + index) + ': ' + name);
  b.title = name;
  b.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none"'
    + ' stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    + (side === 'left' ? '<path d="m14.5 6-6 6 6 6"/>' : '<path d="m9.5 6 6 6-6 6"/>') + '</svg>';
  b.appendChild(el('span', 'fork-strip-no', String(index + 1)));
  b.appendChild(el('span', 'fork-strip-name', name));
  b.addEventListener('click', function () { stripTo(chat.id); });
  // A side chat's strip on the right has its own close, so it is put away from its parent without going
  // into it first (`rouh/first_known.py`, side_close, problem 21380). Inside the button, so the strip stays
  // one thing; its press does not reach the strip's.
  if (index > 0 && side === 'right' && window.RouhKnown && window.RouhKnown.on('side_close')) {
    var x = el('span', 'kn-strip-x');
    x.setAttribute('role', 'button');
    x.tabIndex = 0;
    x.setAttribute('aria-label', 'Close the side chat ' + name);
    x.title = 'Close this side chat';
    x.innerHTML = '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor"'
      + ' stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>';
    var shut = function (/** @type {Event} */ e) {
      e.preventDefault();
      e.stopPropagation();
      forkClose(chat.id);
      if (window.RouhKnown) window.RouhKnown.used('side_close', 'closed', name);
    };
    x.addEventListener('click', shut);
    x.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') shut(e); });
    b.appendChild(x);
  }
  return b;
}

/* The strip back to Chats, the list of every chat (`chatsHomeWanted`): a side chat's parent strip in
   look, its chevron and its name read sideways, here the word Chats. `compact`, over a side chat's parent
   strip: only as tall as its chevron, glyph and word, and the parent's strip takes the rest of the bar.
   @param {boolean} compact */
function chatsStrip(compact) {
  var b = el('button', 'fork-pane fork-strip is-left chats-strip' + (compact ? ' is-compact' : ''));
  b.type = 'button';
  b.setAttribute('aria-label', 'Back to Chats, the list of every chat');
  b.title = 'Back to Chats';
  b.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none"'
    + ' stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    + '<path d="m14.5 6-6 6 6 6"/></svg>'
    + '<svg class="chats-strip-glyph" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none"'
    + ' stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    + '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-4.9A8 8 0 1 1 21 12Z"/></svg>';
  b.appendChild(el('span', 'fork-strip-name', 'Chats'));
  // app/chathome.js opens the list (`chShow`); it imports this module, so it is told rather than called.
  b.addEventListener('click', function () { document.dispatchEvent(new CustomEvent('rouh:chats-home')); });
  return b;
}

/* The bar on the left of a side chat: Chats' strip and the strip of every chat on the path above, one
   over the other, in one column. @param {HTMLElement[]} strips */
function forkStack(strips) {
  var box = el('div', 'fork-stack');
  for (var i = 0; i < strips.length; i++) box.appendChild(strips[i]);
  return box;
}

/* How many chats above this one the bar on the left shows: a chat four deep has all three of its own, with
   Chats over them, and each keeps a few words of its name at a desk and on a phone (Petar, 20 December 2026:
   "space for up to 3,4 deep level"; with four, the middle strips kept only their emoji). */
var FORK_UP = 3;

/* A strip's name, read sideways, cut after its last whole word that fits rather than mid-word (Petar,
   20 December 2026: "cutting long names the right place"), with an ellipsis. When not even the first word
   after the chat's emoji fits, the style sheet's ellipsis cuts inside it instead: a few letters say more than
   the emoji alone. Measured again whenever the bar changes size. */
function stripNamesFit() {
  var names = document.querySelectorAll('#forkLeft .fork-strip-name, #forkRight .fork-strip-name');
  for (var i = 0; i < names.length; i++) {
    var n = /** @type {HTMLElement} */ (names[i]);
    var full = n.getAttribute('data-full');
    if (full == null) { full = n.textContent || ''; n.setAttribute('data-full', full); }
    n.textContent = full;
    if (!n.clientHeight || n.scrollHeight <= n.clientHeight + 1) continue;
    var words = full.split(' '), fits = false;
    for (var k = words.length - 1; k >= 1 && !fits; k--) {
      var kept = words.slice(0, k).join(' ');
      if (!/[\p{L}\p{N}]/u.test(kept)) break;
      n.textContent = kept + '\u2026';
      fits = n.scrollHeight <= n.clientHeight + 1;
    }
    if (!fits) n.textContent = full;
  }
}
if (window.ResizeObserver && $('forkLeft')) {
  var stripFitLater = 0;
  var stripFitWatch = new ResizeObserver(function () {
    window.cancelAnimationFrame(stripFitLater);
    stripFitLater = window.requestAnimationFrame(stripNamesFit);
  });
  stripFitWatch.observe(/** @type {HTMLElement} */ ($('forkLeft')));
  if ($('forkRight')) stripFitWatch.observe(/** @type {HTMLElement} */ ($('forkRight')));
}

/* A fork being opened at a desk: its strip on the right at once, saying
   what was asked, until the server's answer lays the strip out with it. */
function forkStripComing(how) {
  var col = $('chatCol'), right = $('forkRight');
  if (!col || !right) return false;
  if (how.text) hideTyping();
  var at = col.classList.contains('stripped') && FORKS.strip.length > 1 ? forkAt(CHATS.active) : 0;
  if (at < 0) return false;
  var mk = how.mark;
  var name = (mk && (mk.title || String(mk.asked || '').trim())) || how.text || '💬 New chat';
  var b = forkStrip({ id: mk ? mk.id : '' }, at + 1, 'right');
  b.classList.add('is-coming');
  b.setAttribute('aria-hidden', 'true');
  b.tabIndex = -1;
  var label = b.querySelector('.fork-strip-name');
  if (label) label.textContent = name;
  b.title = name;
  right.innerHTML = '';
  right.appendChild(b);
  right.hidden = false;
  col.classList.add('stripped');
  // The room it takes is the room the strip the answer brings will keep.
  var count = Math.max(at + 2, FORKS.strip.length);
  forkRoom(forkRoomFor(count));
  return true;
}

// The row has come to rest. With the chat being talked in still the one
// most in view, it stays exactly where it was let go: a little way across
// is a little way across, and nothing springs back. With another one most
// in view, the row carries on until that one is in the middle, and it is
// the one being talked in.
(function () {
  var col = $('chatCol'), row = $('forkRow');
  if (!col || !row) return;
  var timer = 0, touching = false;
  // Only while the row is on the screen. Hidden behind the canvas it
  // measures nothing, every card stands at nought, and the first of them
  // would be taken for the one most in view.
  function stripShown() {
    return col.classList.contains('stripped') && row.clientWidth > 0;
  }
  function stripSettled() {
    window.clearTimeout(timer);
    if (touching || STRIP.moving || !stripShown()) return;
    var cards = row.querySelectorAll('.fork-pane, #chatSelf');
    var from = row.scrollLeft, to = from + row.clientWidth, best = null, most = -1;
    for (var i = 0; i < cards.length; i++) {
      var a = cards[i].offsetLeft, b = a + cards[i].offsetWidth;
      var seen = Math.min(b, to) - Math.max(a, from);
      if (seen > most) { most = seen; best = cards[i]; }
    }
    var id = best && best.getAttribute('data-chat');
    if (!id || id === CHATS.active || id === STRIP.going) return;
    STRIP.going = id;
    STRIP.mine = true;
    stripSlide(row, stripCentre(best));
    stripHere(id);
  }
  function later() {
    window.clearTimeout(timer);
    timer = window.setTimeout(stripSettled, 180);
  }
  row.addEventListener('scroll', function () {
    if (stripShown()) later();
  }, { passive: true });
  function lifted() {
    touching = false;
    STRIP.touching = false;
    forkDrawLater();
    later();
  }
  row.addEventListener('touchstart', function () { touching = true; STRIP.touching = true; }, { passive: true });
  row.addEventListener('touchend', lifted, { passive: true });
  row.addEventListener('touchcancel', lifted, { passive: true });
  // A wheel turned over a chat at the edge moves the row, the way a
  // trackpad's sideways stroke does anywhere on it: the chat at the edge
  // has nothing of its own to scroll.
  row.addEventListener('wheel', function (e) {
    if (!stripShown() || Math.abs(e.deltaX) >= Math.abs(e.deltaY)) return;
    if (!e.target || !e.target.closest || !e.target.closest('.fork-pane')) return;
    row.scrollLeft += e.deltaY;
    e.preventDefault();
  }, { passive: false });
  // At a desk a trackpad's sideways stroke over the conversation goes to the
  // chat beside it, once a stroke, unless what it is over scrolls sideways
  // itself (a wide table, a block of code).
  var stroke = 0, strokeAt = 0, quietUntil = 0;
  function scrollsSideways(node) {
    for (var n = node; n && n !== row; n = n.parentElement) {
      if (n.scrollWidth > n.clientWidth + 1) {
        var x = getComputedStyle(n).overflowX;
        if (x === 'auto' || x === 'scroll') return true;
      }
    }
    return false;
  }
  row.addEventListener('wheel', function (e) {
    if (!stripShown() || narrow() || Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return;
    if (scrollsSideways(e.target)) return;
    e.preventDefault();
    var t = now();
    // The rest of a stroke that has already moved, still coasting.
    if (t < quietUntil) { quietUntil = t + 250; return; }
    if (t - strokeAt > 300) stroke = 0;
    strokeAt = t;
    stroke += e.deltaX;
    if (Math.abs(stroke) < 90) return;
    var by = stroke > 0 ? 1 : -1;
    stroke = 0;
    quietUntil = t + 250;
    forkStep(by);
  }, { passive: false });
  // A card is a share of the column, so a column that changes size - a
  // window turned on its side, a keyboard coming up, the pane coming back
  // from the canvas, the sidebar folding - puts the chat being talked in
  // back in the middle.
  function again() {
    // Not while the strip is moving, nor once it has moved somewhere the
    // server has still to say it is (`stripMove`): this is the column
    // changing size under it, and it is in the middle already.
    if (STRIP.moving || STRIP.placed || !stripShown()) return;
    row.scrollLeft = stripCentre($('chatSelf'));
    panesToTheirPlace();
  }
  if (window.ResizeObserver) new ResizeObserver(again).observe(row);
  else window.addEventListener('resize', again);
}());

/* The cross in the top right corner of every fork on the strip, the one
   being talked in and each one beside it. Petar, 26 September 2026
   (fr_a3aadda7007c): "the close button for that specific fork should be a
   floating x circle in the top right corner on the fork itself. Currently
   there seems to be X in the title bar, but it is not clear which of the
   chats it will close. So I expect, each of the nested chats has its own
   close button that closes this chat and all its children". It rides on its
   chat as the row slides, so it is never in doubt whose it is. Closing puts
   the person in the chat it came off when they were in it or below it
   (`close_fork` in rouh/runtime.py); the chat where it all started has no
   cross, because it is not a fork. */
function forkX(chat) {
  var name = forkName(chat.id);
  var x = el('button', 'fork-x');
  x.type = 'button';
  x.setAttribute('data-fork', chat.id);
  x.setAttribute('aria-label', 'Close the sub-chat ' + name + ', and every fork from it');
  x.title = 'Close this fork and every fork from it. Each stays marked in the chat it came'
    + ' off, and opens again from there.';
  x.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none"'
    + ' stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  x.addEventListener('click', function (e) {
    // Not a press on the chat under it, which would slide that chat in.
    e.stopPropagation();
    forkClose(chat.id);
  });
  return x;
}

/* The signpost at the top of a chat that came off another: "← From your conversation on Tuesday 15
   December", a link back to the chat it left, open at that point. Petar, 16 December 2026: a chat moved
   or forked by Rouh on its own (a Clockwork question, a chat made a task) must say where it came from,
   as the place it left says where it went (`forkMark`). From the chat's own row,
   `came_from` (`forks.came_off`). Drawn once, above the first message drawn; above older messages still
   to be read, it waits until they are.
   @param {HTMLElement} t */
function cameFromDraw(t) {
  var was = t.querySelector('.came-from');
  if (was) was.remove();
  if (!ADDR || ADDR.front) return;
  var chat = chatById(CHATS.active) || (CHATS.own && CHATS.own.id === CHATS.active ? CHATS.own : null);
  var from = chat && chat.came_from;
  if (!from || !from.id) return;
  var older = $('streamOlder');
  if (older && !older.hidden) return;
  var line = el('p', 'came-from');
  line.appendChild(el('span', 'came-from-arr', '\u2190'));
  var day = '';
  if (from.when) {
    try {
      day = new Date(Number(from.when) * 1000).toLocaleDateString('en-GB',
        { weekday: 'long', day: 'numeric', month: 'long' }).replace(',', '');
    } catch (err) { day = ''; }
  }
  line.appendChild(document.createTextNode('From ' + String(from.name || 'a chat')));
  var go = linkTo(el('a', 'came-from-go', day ? ' on ' + day : ''), addrOf('chat', from.id));
  if (!day) go.textContent = ', open it';
  go.addEventListener('click', function (e) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault();
    openChat(from.id);
  });
  line.appendChild(go);
  line.title = 'Where this conversation started: ' + String(from.name || 'a chat')
    + '. Press to go back there.';
  var first = t.querySelector('.turn');
  if (first) t.insertBefore(line, first);
  else t.insertBefore(line, t.firstChild);
}

/* One mark: the sub-chat as a card of the Chats list, under the message it
   came off; the whole card is the press that opens it.

   A fork that became a task is cut from this chat (`forks.cut`,
   fr_3702d01d197d): it is that task's own chat now, so its mark names the
   task and opens it, with its page, rather than laying the chat out beside
   this one. */
function forkMark(mk) {
  // On the right is this tab's strip, which is the only strip there is.
  var open = forkIds().indexOf(mk.id) >= 0;
  var line = el('div', 'fork-mark' + (open ? ' is-open' : '') + (mk.task ? ' is-task' : '')
    + (mk.detached ? ' is-detached' : ''));
  line.setAttribute('data-fork', mk.id);
  // A card of the Chats list, the very same (`chCard`, app/chathome.js). Petar, 17 December 2026, of the old
  // "Continued in sub-chat ... · 2 messages · Open it" with its name a word a line on a phone: "Remove 'open
  // it' and remove 'continued' ... Relayout it nicely, you have a model - the new chats page." Its bar in
  // its colour, its name on one line with its time, its task (if any) with its state; nothing of what was
  // said in it, which stays in the tooltip.
  var task = mk.task || null;
  var titled = !!mk.titled && !!String(mk.title || '').trim();
  var name = titled ? String(mk.title).trim()
    : task ? (task.name || (task.number != null ? 'Task ' + task.number : 'Task')) : 'New chat';
  var c = { id: mk.id, title: name, state: mk.state || '', updated_at: mk.updated_at, jobs: mk.jobs || null,
    color: mk.color || (task && task.color) || '',
    task: mk.folder || (task && task.folder) || '',
    number: mk.number != null ? mk.number : (task ? task.number : null),
    task_title: mk.task_title || (task && task.name) || '' };
  var up = { task: mk.up_folder || '', number: mk.up_number, task_title: mk.up_title || '' };
  var go = function () { forkMarkOpen(mk); };
  var card = shared.chCard ? shared.chCard(c, up, go) : el('button', 'chm-row', name);
  if (!shared.chCard) card.addEventListener('click', go);
  var asked = String(mk.asked || '').trim();
  var row = card.querySelector('.chm-row') || card;
  row.setAttribute('title', (task ? 'A sub-chat from here, now the chat of ' + taskWords({ number: task.number, label: name })
    : mk.detached ? 'A sub-chat from here, filed on its own now' : 'A sub-chat from here')
    + '. Press to open it: ' + name + (asked && asked !== name ? '\n' + asked : ''));
  line.appendChild(card);
  return line;
}

/* Send's tooltip, with what it does in this mode ('Send', 'Make the picture'):
   its key, and Shift+Enter's beside it where Enter is the key. */
function sendTip(what) {
  var b = $('sendBtn');
  if (!b) return;
  b.dataset.what = what || b.dataset.what || 'Send';
  b.title = b.dataset.what + ' (' + sendKeys() + ')' + (touchTyping() ? '' : ' \u00b7 Shift+Enter: new line');
}

(function () {
  var b = $('forkBtn');
  if (!b) return;
  // Petar's own words for it, 16 November 2026, with its key, on the card holding it opens.
  // Icon only since 18 November 2026, so it starts with its name.
  b.dataset.tip = 'Fork this chat: branch off this message to a new side chat. You can easily close it or switch '
    + 'to parent chat later. Keeps your parent chat clean of the side topics.';
  b.dataset.key = (onMac() ? '⌘' : 'Ctrl') + '+Enter';
  // Through the form's submit (`forkSubmit` in app/controls.js), once that has loaded.
  b.addEventListener('click', function () {
    if (window.rouhForkSubmit) window.rouhForkSubmit(); else sendTyped(true);
  });
}());

// The fork this tab asked for is open: what was typed is drawn in it, the
// same way a message typed into any chat is drawn by the tab that typed it.
function forkTypedArrived(chat) {
  var typed = FORKS.typed;
  if (!typed || !chat || chat.fork_of !== typed.from) return;
  FORKS.typed = null;
  drawTyped(typed.text, typed.files);
}

// Crossing 900 pixels changes how wide the strips are and whether the
// conversation's track is widened for them, so the strip is laid out again.
(function () {
  if (!window.matchMedia) return;
  var mq = window.matchMedia('(max-width: 899px)');
  var again = function () { forksPaint(); };
  if (mq.addEventListener) mq.addEventListener('change', again);
  else if (mq.addListener) mq.addListener(again);
}());

/* The three chips at the head of a conversation go somewhere, so each is a
   link to where it goes (`linkTo`): the chat a fork came off, the task a
   subtask is part of, and the task or the project the chat is in. A press
   opens that beside this conversation, so the address names this one beside
   it, the way the bar does once it is open (`addrNow`); a task's own chat
   is that task's address already. On Rouh's own chat the project chip opens
   Search, which is somewhere to look rather than somewhere to go, and it is
   a button there. */
function crumbBeside(path) {
  return CHATS.active ? path + '?chat=' + encodeURIComponent(CHATS.active) : path;
}

if ($('crumbFork')) {
  linkTo($('crumbFork'), function () {
    var chat = chatById(CHATS.active);
    return chat && chat.fork_of ? addrOf('chat', chat.fork_of) : '';
  });
}
linkTo($('crumbParent'), function () {
  if (PARENT.general) return addrOf('chat', CHATS.general);
  var up = PARENT.up;
  return up && up.folder ? crumbBeside(addrOf('task', up.folder)) : '';
});
linkTo($('crumbProject'), function () {
  var chat = chatById(CHATS.active);
  if (!chat) return '';
  if (chat.owned_by && chat.owned_by.type === 'task') {
    if (!chat.task) return '';
    return addrIsTasksOwn(chat) ? addrOf('task', chat.task) : crumbBeside(addrOf('task', chat.task));
  }
  var project = chat.folder_id ? projectById(chat.folder_id) : null;
  return project && project.folder ? crumbBeside(addrOf('project', project.folder)) : '';
});

if ($('crumbFork')) {
  // The strip slides back on the press, the way pressing the chat beside
  // does (`stripTo`), rather than standing still until the server has
  // answered and then jumping. Petar, 21 October 2026 (fr_2c7e491ab5a6):
  // "on click it should basically slide to the parent but without the
  // delay we have now".
  $('crumbFork').addEventListener('click', function () {
    var chat = chatById(CHATS.active);
    if (!chat || !chat.fork_of) return;
    stripTo(chat.fork_of);
  });
}

/** @param {import('./protocol').FromServer<'fork_refused'>} m */
function forkRefused(m) {
  var from = FORKS.typed ? FORKS.typed.from : String(S.sessionId || '');
  FORKS.typed = null;
  setBusy(false);
  setState('listening');
  // Fork on a message being edited: the words go back into that box.
  var t = transcriptEl();
  var edited = m.root && t ? t.querySelector('.turn.user[data-root="' + Number(m.root) + '"]') : null;
  if (edited) {
    editTurn(edited, m.text || '');
  } else if (m.text) {
    boxGive(from, m.text);
  }
  forkBtnPaint();
  // A desk's strip put up for it on the press (`forkStripComing`) goes.
  if (document.querySelector('.fork-strip.is-coming')) forksPaint();
  notify(m.why || 'That could not be forked.', { tone: 'error' });
}

/* The chevron on the chat's name, and what is behind it.
 *
 * What used to be along the head of this column - the way to every chat, and
 * renaming this one - is here, because a thing you do to what you are
 * looking at belongs on what you are looking at. Starting a new chat is not
 * one of them: that is navigation, and it is at the top of the sidebar with
 * the rest of it.
 */
//
// It is the one menu every three dots on this page open (`menu.js`): it
// closes on the next press anywhere else, on Escape and on choosing an
// item, which is what every menu does and what a person expects without
// being told, and the arrow keys walk it.
var chatMenuShow = RouhMenu.bind($('chatMenuBtn'), $('chatMenu'));

$('crumbProject').addEventListener('click', function () {
  var chat = chatById(CHATS.active);
  // A chat that belongs to a task opens that task's own page, beside the
  // chat: the way back from the conversation to what it is about, which is
  // the other half of the chat button on that page. It opened a dialog
  // listing what was under the task until 23 September 2026, which was not
  // the task and had no way on to it.
  if (chat && chat.owned_by && chat.owned_by.type === 'task') {
    taskFromChat(chat);
    return;
  }
  // A project of the workspace has a page, which is everything in it. The
  // chip showed the chats list, opened at the project, until 30 September
  // 2026, when that list went; the latest chats are in Search now.
  var project = chat && chat.folder_id ? projectById(chat.folder_id) : null;
  if (project && project.folder) { canvasTask(project.folder); return; }
  findShow(true);
});

$('crumbParent').addEventListener('click', parentOpen);
$('crumbToParent').addEventListener('click', parentNoteOpen);
$('toParentBtn').addEventListener('click', function () {
  chatMenuShow(false);
  parentNoteOpen();
});
$('parentNoteCancel').addEventListener('click', function () {
  $('parentNoteDialog').close();
});
$('parentNoteForm').addEventListener('submit', function (e) {
  e.preventDefault();
  parentNoteSend();
});
// Enter sends and Shift+Enter is a new line, as in every message box
// (`composerKey`); there is nothing to fork, so Cmd+Enter sends too.
$('parentNoteText').addEventListener('keydown', function (e) {
  if (isSendKey(e)) {
    e.preventDefault();
    parentNoteSend();
  }
});

// The task's page, from its chat. Already on the canvas at a desk, there is
// nothing to load and nothing is reloaded: the page stays where it was
// scrolled to. A phone shows one pane at a time, so there it is the pane.
function taskFromChat(chat) {
  var rel = chat.task || '';
  if (!rel) {
    openUnder('task', chat.owned_by.id, ownerWords(chat.owned_by));
    return;
  }
  var there = tasksViewing() && !CANVAS.step
    && String(CANVAS.at || '').split('?')[0] === taskUrl(rel);
  if (!there) canvasTask(rel);
  // Opening a page folds the conversation away when the tasks have the
  // window; this was pressed from inside the conversation, which stays.
  chatIsWanted();
  if (narrow()) setPane('canvas');
  sidebarDone();
}

$('renameChatBtn').addEventListener('click', function () {
  chatMenuShow(false);
  var chat = chatById(CHATS.active);
  if (!chat) return;
  if (chatNameEditHere()) return;
  var said = window.prompt('What should this chat be called?', chat.title);
  if (said == null) return;
  send({ type: 'rename_chat', id: chat.id, title: said });
});

// Its own address, to paste into another chat (`copyChatLink`): straight from the press, so an
// iPhone lets it reach the clipboard.
$('copyChatLinkBtn').addEventListener('click', function () {
  var chat = chatById(CHATS.active);
  if (!chat || chat.draft) { chatMenuShow(false); return; }
  copyChatLink(chat.id, $('copyChatLinkBtn'), function () { chatMenuShow(false); });
});

/* "This one is work."
 *
 * The chat takes the next task number, keeps every message - it is the same
 * conversation, nothing is copied - and a folder for it is written into the
 * workspace from the row. It is asked for here, about the chat the person is
 * in, because that is the moment they know: they have been talking about
 * something and it turns out to be a piece of work. */
$('promoteChatBtn').addEventListener('click', function () {
  chatMenuShow(false);
  var chat = chatById(CHATS.active);
  if (!chat || chat.task) return;
  send({ type: 'promote_thread', id: chat.id });
});

$('pinChatBtn').addEventListener('click', function () {
  chatMenuShow(false);
  var chat = chatById(CHATS.active);
  if (!chat) return;
  send({ type: 'pin_thread', id: chat.id, on: !chat.pinned });
});

/* Delete, from inside the chat. Petar, 24 September 2026: "The three-dot
   menu does not have Delete on a chat, and it should have Delete."

   The one delete dialog, as from the chat's row in the sidebar: it names
   the chat, the server counts what else goes with it, and nothing is
   deleted until its button is pressed (`askDelete`). Deleting the chat you
   are in leaves you in General, on every tab and at General's own address,
   because the server moves every tab whose chat has gone there
   (`delete_object` in runtime.py), rather than on a page for a chat that is
   not there any more. */
$('deleteChatBtn').addEventListener('click', function () {
  chatMenuShow(false);
  var chat = chatById(CHATS.active);
  if (!chat || chat.id === CHATS.general) return;
  askDelete('chat', chat.id, threadName(chat));
});

export { applyChats, chatById, chatIsTask, chatMenuShow, CHATS, chatShow, forkBehind, forkTip, forkRefused, FORKS, forkWithin, onChatSwitched,
  openChat, sendTip, chatIconButton, chatIconParts, chatWanted, showCrumb, forkName, forkIds, forkDrawLater, forksPaint, forkStripComing,
  cameFromDraw, forkMark };
export { chatOpened, pageChatShow } from 'app/chats_canvas.js';
export { onNoteSent } from 'app/chats_parent.js';
export { quickConfirms, quickGlance, quickGlanced, quickKeep, quickKnown, quickKnows, quickRow, quickThread,
  QUICK } from 'app/chats_quick.js';
export { forkPeeked } from 'app/chats_looks.js';
export { forkHold, forkKeptStale, forkPark, forkReplay, forkResume } from 'app/chats_kept.js';
export { forkComeNow } from 'app/chats_strip.js';
export { forkMarksDraw, forksNamed } from 'app/chats_marks.js';
export { hintPut, forkBtnPaint, composerKey, forkKeys, keysHintPaint, touchTyping, isSendKey, keysPlaceholder,
  sendKeys, withSendKeys } from 'app/chats_box.js';
