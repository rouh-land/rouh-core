/* Rouh's page, the Control room: the slots at the very top of the left column (`rouh/controlslots.py`).
 *
 * The owner, 12 December 2026 (task 62, step 62-31): the work he keeps going right now, side by
 * side, the way he keeps it in his browser's tab groups today - one emoji, a colour, at most a
 * word - "quick visual at a glance; can stretch to 15-20; clear 'I am working on this' or I delete
 * the tab group and it is 'done' or I give up". And: "Control room should be what you call desk.
 * Another word is needed for the full history", which is History, at /control (`controlroom.js`
 * draws it with `RouhRoom.drawHistory`).
 *
 * - A slot is only ever put in by him: the Control room button on a chat or task, Option D, or "Put in Control room" in a
 *   run's or chat's menu. Nothing is put in by Rouh and nothing old shows up.
 * - Its state is worked out here from what the page already knows, read from no list: a slot is
 *   **your turn** when one of its chats is unread or one of its runs stopped and was not looked
 *   at, **working** when a chat is being answered or a run is going, else **quiet**. Its count is
 *   how many of its chats and runs have something new.
 * - Folded (the column shut on a desk), the tiles alone stay, down the left edge, like vertical
 *   browser tab groups, and the page moves over to make room (`.cr-strip-on`).
 * - The browser tab's own icon and title follow the slot open in it: its emoji with the state
 *   dot, and "(2) word".
 * - Every change goes to the server and comes back to every open tab (`control_slots`).
 */
import { $, afterPaint, el, topEdge } from 'app/helpers.js';
import { ADDR, addrChatIsShowing, addrWhenShown } from 'app/address.js';
import { goToAddress, pageAhead, taskPageFolder } from 'app/cards.js';
import { chatById, CHATS, quickGlance, quickKnown, quickRow } from 'app/chats.js';
import { JOBVIEW, runsKnown, runStopped, runWantsLook, taskRecs } from 'app/tasks.js';
import { OBJ, taskUrl, tasksFrame, threadName } from 'app/runs.js';
import { sbSet, sidebarDone } from 'app/controls.js';
import { movingTo, send } from 'app/socket.js';
import { dotsRoll, navGroupShow } from 'app/navgroups.js';
import { runCard, runStage } from 'app/build_wait.js';

var API = '/api/control/slots';
var COLOURS = ['blue', 'sky', 'cyan', 'teal', 'indigo', 'violet', 'magenta', 'rose', 'red', 'orange',
  'navy', 'plum', 'wine', 'petrol', 'brown', 'slate', 'stone'];
/** @type {Record<string, string>} */
var COLOUR_NAMES = {};
COLOURS.forEach(function (c) { COLOUR_NAMES[c] = c.charAt(0).toUpperCase() + c.slice(1); });
var WORD_MAX = 50;
var UNDO_MS = 8000;
var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
  'September', 'October', 'November', 'December'];

/** Where the Active bar stands (`stripPlaceNow`). @typedef {{top: number, end: boolean, slots: {id: string, top: number, seen: boolean}[]}} StripPlace */
/** @type {{slots: import('./protocol').ControlSlot[], history: import('./protocol').ControlSlot[], asked: number, sig: string, drag: number, toastTimer: number, menuFor: number, menuItem: number, menuAnchor: HTMLElement|null, stripHere: number, stripPlace: StripPlace|null, listed: number}} */
var ROOM = { slots: [], history: [], asked: 0, sig: '', drag: 0, toastTimer: 0, menuFor: 0, menuItem: 0, menuAnchor: null, stripHere: 0, stripPlace: null, listed: 0 };

(function read() {
  try {
    var raw = $('rouhControlSlots');
    var got = raw ? JSON.parse(raw.textContent || '{}') : null;
    if (got) { ROOM.slots = got.slots || []; ROOM.history = got.history || []; }
  } catch (err) { /* a page without slots still opens */ }
})();

/* ------------------------------------------------------------ what each item says */

/* ------------------------------------------------------------ tasks and subtasks

   The owner, 13 December 2026: "The subtasks have no way to be added to the control room. And
   they need to be added. Just like chats." A task or a subtask is an item like a chat, by its id,
   which stays when it moves. What it is doing is read from the tasks the page already holds
   (`objects`, `OBJ.tasks`) and the runs (`taskRecs`): **your turn** when it waits on him with a
   question he has not answered, or has finished something he has not opened; **working** when a
   run under it, or under one of its chats, is going, or one of its chats is being answered. */

var TREE = { tasks: null, byId: Object.create(null), byFolder: Object.create(null), under: Object.create(null) };

/** Every task and subtask by id and by folder, and the ids each holds (itself and every step under
    it), worked out once for each list of tasks that arrives. */
function tree() {
  if (TREE.tasks === OBJ.tasks) return TREE;
  var byId = Object.create(null), byFolder = Object.create(null), under = Object.create(null);
  (function walk(list, above) {
    (list || []).forEach(function (t) {
      if (!t || !t.id) return;
      byId[t.id] = t;
      if (t.folder) byFolder[String(t.folder).replace(/^\/+|\/+$/g, '')] = t;
      under[t.id] = [t.id];
      above.forEach(function (a) { under[a].push(t.id); });
      walk(t.steps, above.concat([t.id]));
    });
  }(OBJ.tasks, []));
  TREE = { tasks: OBJ.tasks, byId: byId, byFolder: byFolder, under: under };
  return TREE;
}

/** A task's row as the page holds it, by its id. */
function taskRow(id) { return tree().byId[id] || null; }

/** A task's row by its folder, as its own page's address says it. */
function taskAtFolder(folder) { return tree().byFolder[String(folder || '').replace(/^\/+|\/+$/g, '')] || null; }

/** A task's or subtask's own page, by its folder (`/task/<folder>`, `rouh/addressing.py`). */
function taskAddress(folder) {
  return '/task/' + String(folder || '').split('/').filter(Boolean).map(encodeURIComponent).join('/');
}

/** "232-01 Its name", or "232 Its name": the number it is said by, then its name. */
function taskTitle(row) {
  var num = row.step || (row.number != null ? String(row.number) : '');
  return (num ? num + ' ' : '') + (row.title || '');
}

/** Whether a run this chat started is still going (`rec.chat`, the chat it was asked in and reports
    into). Petar, 13 December 2026: an improve_myself run started in a chat was "Building 18 min" on
    its card, and the chat's slot sat quiet with an empty circle - only Rouh answering in the chat
    counted as working, never the work it had handed on. @param {string} chatId */
function chatRunGoing(chatId) {
  return !!chatRun(chatId);
}

/** The newest run this chat started that is still going, by its id; "" for none. @param {string} chatId */
function chatRun(chatId) {
  var best = '', at = '';
  if (!chatId) return best;
  for (var k in taskRecs) {
    var rec = taskRecs[k];
    if (rec && rec.chat === chatId && !runStopped(rec) && !handGone(k) && String(rec.created_at || '') >= at) {
      best = k; at = String(rec.created_at || '');
    }
  }
  return best;
}

/** Whether a run's owner (`owned_by`) is one of these tasks, or a chat filed under one of them.
    @param {string[]} ids @returns {(owned: any) => boolean} */
function taskOwns(ids) {
  var mine = Object.create(null);
  ids.forEach(function (id) { mine[id] = true; });
  return function (owned) {
    if (!owned) return false;
    if (owned.type === 'task') return !!mine[owned.id];
    if (owned.type === 'chat') {
      var chat = CHATS ? chatById(owned.id) : null;
      return !!(chat && chat.owned_by && chat.owned_by.type === 'task' && mine[chat.owned_by.id]);
    }
    return false;
  };
}

/** Whether something a task holds is going: a run under it, or under one of its chats, or one of
    its chats being answered, or a run one of its chats started. The run's id when it is a run,
    "-" when only a chat is being answered, "" when nothing is going. @returns {string} */
function taskWorking(ids) {
  var ownedHere = taskOwns(ids);
  for (var k in taskRecs) {
    var rec = taskRecs[k];
    if (rec && !runStopped(rec) && (ownedHere(rec.owned_by)
        || (rec.chat && ownedHere({ type: 'chat', id: rec.chat })))) return k;
  }
  var answering = (CHATS && CHATS.answering) || [];
  for (var i = 0; i < answering.length; i++) {
    if (ownedHere({ type: 'chat', id: answering[i] })) return '-';
  }
  return '';
}

/** The newest run this chat started, whatever it is doing now, by its id; "" for none. Its card is
    the last one in the chat, so its line here says what that card says (`runCard`).
    @param {string} chatId */
function chatNewest(chatId) {
  var best = '', at = '';
  if (!chatId) return best;
  for (var k in taskRecs) {
    var rec = taskRecs[k];
    if (rec && rec.chat === chatId && !handGone(k) && String(rec.created_at || '') >= at) { best = k; at = String(rec.created_at || ''); }
  }
  return best;
}

/* ------------------------------------------------------------ the runs of a chat that are current

   Petar, 25 December 2026: "Some chats have triggered more than one run ... It would be nice if I see both
   runs in the active bar", and which of them are old was left to Rouh. A chat has one line for each of its
   current runs (`chatCurrent`), and one line, its newest run's, when none is:

   - a run that is working, waiting its turn, or asking him something is always current;
   - one that finished or failed is current for `KEPT_DAYS` days, seen or not; a failure not seen, however old;
   - one found outdated (`outdated` on its row) leaves once seen: a later run or his own words took its place, which
     the server decides by reading the chat (rouh/outdated_runs.py), since times alone cannot tell;
   - one that ran by itself, was seen (`read` on its row) and was followed by a newer run of the chat is what the
     conversation has moved past, and leaves. Runs that ran side by side are separate things and stay;
   - one started again (`restarted_as`) is the new run's.

   Until 30 December 2026 a finished run left as soon as he had seen it, so one look at a chat with six runs took
   away all six. Petar that day: "Each of those was a separate item in the sos chat in active items .I could see
   them expanded and click each separately. What happened?"

   Leaving the bar changes only the bar: the run stays in its chat. rouh/active_runs.py has the same rule for
   Rouh's own reading, and `python -m rouh.active_runs` holds the two to the same cases before a change goes live. */

var KEPT_DAYS = 3;
/** How many of a chat's runs that left its rows its menu lists, the newest. */
var OFF_MOST = 20;
/** `at`: when this page saw each run stop, 0 for one that had stopped before it opened.
    @type {{input: number, at: Record<string, number>, going: Record<string, boolean>}} */
var READ = { input: 0, at: Object.create(null), going: Object.create(null) };

/** The current ones of a chat's runs; times in ms, `stop` 0 for one that has not stopped.
    @template {{how: string, read: boolean, again: boolean, outdated: boolean, start: number, stop: number}} T
    @param {T[]} runs @param {number} now @returns {T[]} */
function runsCurrent(runs, now) {
  return runs.filter(function (r) {
    if (r.how === 'going' || r.how === 'asking') return true;
    if (r.again || (r.outdated && r.read)) return false;
    if (now - r.stop > KEPT_DAYS * 86400000 && (r.read || r.how === 'finished')) return false;
    if (!r.read) return true;
    var beside = runs.some(function (o) { return o !== r && o.start < r.stop && (!o.stop || o.stop > r.start); });
    return beside || !runs.some(function (o) { return o !== r && o.start >= r.stop; });
  });
}

/** Whether a run stands, once his own word on it is heard (`by_hand` on its row, rouh/active_hand.py): what he took
    out with its × stays out, what he put back stays, and one that stopped after he took it out is back only when it
    did not simply finish. `by_hand` in rouh/active_runs.py is the same, and its check holds the two together.
    @param {string} word @param {string} how @param {boolean} again @param {boolean} stands */
function handStands(word, how, again, stands) {
  if (word === 'out') return false;
  if (word === 'asked') return stands && how !== 'finished';
  return stands || (word === 'back' && !again);
}

/** Whether he took this run out by hand, so it says nothing of its chat here any more. @param {string} id */
function handGone(id) {
  var word = (taskRecs[id] || {}).by_hand, card = word === 'asked' ? runCard(id) : null;
  return word === 'out' || (!!card && card.how === 'finished');
}

/** The runs of a chat that are current, in the order they were started. @param {string} chatId */
function chatCurrent(chatId) { return chatRuns(chatId).stand; }

/** Every run of a chat: those that stand here, and those that do not though they could be put back.
    @param {string} chatId */
function chatRuns(chatId) {
  // One stopped on purpose asks nothing of him, so it counts as seen.
  /** @typedef {{id: string, how: string, read: boolean, meant: boolean, again: boolean, outdated: boolean, start: number, stop: number}} ChatRun */
  var all = /** @type {ChatRun[]} */ ([]), out = { stand: all, off: all };
  if (!chatId) return out;
  for (var k in taskRecs) {
    var rec = taskRecs[k];
    if (!rec || rec.chat !== chatId) continue;
    var card = runCard(k), how = card ? card.how : '';
    var over = how === 'finished' || how === 'stopped';
    all.push({ id: k, how: how, read: !!rec.read || (!!card && card.meant), again: !!rec.restarted_as, outdated: !!rec.outdated,
               meant: !!card && card.meant, start: Date.parse(rec.created_at || '') || 0,
               stop: over ? Date.parse(rec.finished_at || rec.updated_at || '') || Date.now() : 0 });
  }
  all.sort(function (a, b) { return a.start - b.start || (a.id < b.id ? -1 : 1); });
  var ruled = runsCurrent(all, Date.now());
  out.stand = all.filter(function (r) { return handStands(taskRecs[r.id].by_hand || '', r.how, r.again, ruled.indexOf(r) >= 0); });
  out.off = all.filter(function (r) { return !r.again && out.stand.indexOf(r) < 0; });
  return out;
}

/** The chat whose messages are on this screen, "" for none, and none while the phone's menu lies over it. */
function chatInFront() {
  var app = $('app');
  if (!CHATS || !CHATS.active || !addrChatIsShowing() || document.documentElement.classList.contains('chats-list')) return '';
  if (window.innerWidth < 900 && app && app.getAttribute('data-sb') === 'over') return '';
  return String(CHATS.active);
}

/** Marks the results that are in front of him as read: a failure he has seen no longer asks for him. */
function readLook() {
  var chat = document.visibilityState === 'visible' ? chatInFront() : '', here = openHere(), fresh = [];
  var page = document.visibilityState === 'visible' && here && here.kind === 'run' ? here.ref : '';
  for (var k in taskRecs) {
    var rec = taskRecs[k];
    if (!runStopped(rec)) { READ.going[k] = true; delete READ.at[k]; continue; }
    if (READ.at[k] === undefined) READ.at[k] = READ.going[k] ? Date.now() : 0;
    // Touched since it stopped: a page left open on an empty chair has shown nobody anything.
    if (rec.read || READ.input <= READ.at[k]) continue;
    if ((chat && rec.chat === chat) || k === page) fresh.push(k);
  }
  if (fresh.length && send({ type: 'runs_read', ids: fresh })) {
    fresh.forEach(function (id) { taskRecs[id].read = true; });
  }
}

/** The person did something on this page: what stopped before it has had somebody in front of it. */
function readTouched() {
  READ.input = Date.now();
}

/** Read on another tab or device. @param {string[]} ids */
function runsRead(ids) {
  (ids || []).forEach(function (id) { if (taskRecs[id]) taskRecs[id].read = true; });
  draw();
}

/** One run of a chat, as a line says it. @param {{id: string, how: string, read: boolean, meant: boolean}} run */
function runLineNow(run) {
  return { title: String((taskRecs[run.id] || {}).title || 'A run'), turn: run.how === 'asking', working: run.how === 'going',
           ended: false, done: run.how === 'finished', fresh: run.how === 'finished', stopped: run.how === 'stopped' && !run.meant ? run.id : '', halted: run.meant,
           needs: run.how === 'asking' || (run.how === 'stopped' && !run.read), run: run.id };
}

/** The newest run under a task or one of its steps, or started from one of their chats, whatever
    it is doing now; "" for none. @param {string[]} ids */
function taskNewest(ids) {
  var best = '', at = '';
  var here = taskOwns(ids);
  for (var k in taskRecs) {
    var rec = taskRecs[k];
    if (rec && (here(rec.owned_by) || (rec.chat && here({ type: 'chat', id: rec.chat })))
        && String(rec.created_at || '') >= at) { best = k; at = String(rec.created_at || ''); }
  }
  return best;
}

/** Whether a task, or a step under it, asks something of him: a question not yet answered or
    closed, or something finished he has not opened. */
function taskTurn(ids) {
  var t = tree();
  for (var i = 0; i < ids.length; i++) {
    var row = t.byId[ids[i]];
    if (!row) continue;
    if (row.state === 'waiting' && !row.answered && !row.dismissed) return true;
    if (row.new) return true;
  }
  return false;
}

/** What a chat, run or task is doing now, from what the page already holds.
    @param {{kind: string, ref: string, title: string}} item */
function itemNow(item) {
  // `stopped`: the run whose card says Stopped, in red, when the newest run here ended that way and
  // nothing here is going; "" otherwise.
  // `halted`: that run was stopped on purpose, which is said in words and never in red.
  // `fresh`: finished, and he has not seen how. `needs`: how many things here need him. `lines`: one for
  // each current run of a chat that has several.
  var out = { title: item.title || '', turn: false, working: false, ended: false, done: false, fresh: false, stopped: '', halted: false, address: '', run: '',
              needs: 0, lines: /** @type {ReturnType<typeof runLineNow>[]} */ ([]) };
  itemSay(item, out);
  if (item.kind !== 'chat') out.needs = out.turn || out.stopped ? 1 : 0;
  return out;
}

/** @param {{kind: string, ref: string, title: string}} item @param {any} out */
function itemSay(item, out) {
  if (item.kind === 'task') {
    var row = taskRow(item.ref);
    if (row) {
      var ids = tree().under[row.id] || [row.id];
      out.title = taskTitle(row);
      out.turn = taskTurn(ids);
      var going = taskWorking(ids);
      out.working = !!going;
      if (going && going !== '-') out.run = going;
      out.ended = row.state === 'done' && !out.turn && !out.working;
      out.done = row.state === 'done';
      // A task he has closed is over, whatever its last run did.
      var last = !out.working && !out.done ? taskNewest(ids) : '';
      var lastCard = last ? runCard(last) : null;
      if (lastCard && lastCard.how === 'stopped' && !lastCard.meant) out.stopped = last;
      out.address = taskAddress(row.folder);
    } else {
      // Not among the tasks yet (the list has not come), or gone: its page by the folder the
      // server said it is in, and "ended" only once the list has come without it.
      if (OBJ.tasks && OBJ.tasks.length) out.ended = true;
      out.address = taskAddress(/** @type {any} */ (item).folder || '');
    }
    if (!out.title) out.title = 'A task';
    return out;
  }
  if (item.kind === 'space') {
    // A live space (18 December 2026): its page in Live, by its id; its title as it was put in.
    out.address = '/link/space/' + encodeURIComponent(item.ref);
    if (!out.title) out.title = 'A live space';
    return out;
  }
  if (item.kind === 'chat') {
    var chat = CHATS ? chatById(item.ref) : null;
    if (chat) out.title = threadName(chat) || out.title;
    else if (CHATS && CHATS.listed) out.ended = true;
    out.run = chatRun(item.ref);
    out.working = !!(CHATS && CHATS.answering && CHATS.answering.indexOf(item.ref) >= 0) || !!out.run;
    var current = chatCurrent(item.ref), unread = !!(chat && chat.unread && chat.id !== CHATS.active);
    var stops = current.filter(function (r) { return r.how === 'stopped' && !r.meant; });
    var asks = current.filter(function (r) { return r.how === 'asking' || (r.how === 'stopped' && !r.read); }).length;
    // With none current, the chat's newest run says how its work stands, as its card in the chat does.
    var newest = current.length ? current[0].id : chatNewest(item.ref), card = newest ? runCard(newest) : null;
    var how = card ? card.how : '';
    out.turn = unread || asks > 0;
    if (current.length > 1) {
      out.lines = current.map(runLineNow);
      out.done = current.every(function (r) { return r.how === 'finished'; });
      if (stops.length) out.stopped = stops[stops.length - 1].id;
    } else {
      out.done = !out.working && how === 'finished';
      out.fresh = out.done && current.length === 1;
      if (!out.working && how === 'stopped') {
        if (card && card.meant) out.halted = true;
        else out.stopped = newest;
      }
    }
    // A failure he has seen keeps its red line, as its card has, and no longer asks for him.
    out.needs = Math.max(asks, unread ? 1 : 0);
    out.address = '/chat/' + encodeURIComponent(item.ref);
  } else {
    var rec = taskRecs[item.ref];
    if (rec) {
      var runNow = runCard(item.ref);
      out.title = rec.title || out.title;
      out.working = !!runNow && runNow.how === 'going';
      out.done = !!runNow && runNow.how === 'finished';
      // Finished is green, as on its card, opened or not; one that stopped is red, below.
      // Asking is his turn for as long as it asks, as its card says "Waiting for you", seen or not.
      out.turn = !!runNow && runNow.how === 'asking' || (!out.working && !out.done && !(runNow && runNow.meant) && runWantsLook(rec));
      if (runNow && runNow.meant) out.halted = true;
      else if (runNow && runNow.how === 'stopped') out.stopped = item.ref;
      if (out.working) out.run = item.ref;
    } else if (runsKnown()) {
      out.ended = true;
    }
    out.address = '/run/' + encodeURIComponent(item.ref);
  }
  if (!out.title) out.title = item.kind === 'chat' ? 'A chat' : 'A run';
}

/** The lines of a thing: one for each current run of a chat that has several, else its own.
    @param {ReturnType<typeof itemNow>} now */
function linesOf(now) { return now.lines.length ? now.lines : [now]; }

/** As many of these lines as there is room for, in their own order; the ones left out are the quiet and the
    finished ones first. @param {any[]} lines @param {number} most */
function linesFit(lines, most) {
  if (lines.length <= most) return lines;
  var rank = function (/** @type {any} */ n) { return n.stopped || n.turn ? 0 : n.working ? 1 : n.fresh ? 2 : 3; };
  var kept = lines.map(function (n, i) { return { n: n, i: i }; })
    .sort(function (a, b) { return rank(a.n) - rank(b.n) || a.i - b.i; }).slice(0, most);
  return kept.sort(function (a, b) { return a.i - b.i; }).map(function (x) { return x.n; });
}

/** A title without the emoji it starts with. */
function bareTitle(title) {
  var lead = leadingEmoji(title);
  return lead ? String(title).trim().slice(lead.length).trim() : String(title || '');
}

/** A slot's state and its words. @param {import('./protocol').ControlSlot} slot */
function slotNow(slot) {
  var items = (slot.items || []).map(function (it) { return { it: it, now: itemNow(it) }; });
  var turn = items.filter(function (x) { return x.now.needs; }).length;
  var count = items.reduce(function (n, x) { return n + x.now.needs; }, 0);
  var stopped = items.filter(function (x) { return x.now.stopped && x.now.needs; }).length;
  var working = items.filter(function (x) { return x.now.working; }).length;
  var ended = items.length > 0 && items.every(function (x) { return x.now.ended; });
  // Stopped goes before your turn: it is the red of the run's own card, and it needs him too.
  var state = stopped ? 'stopped' : turn ? 'turn' : working ? 'working' : 'quiet';
  var said;
  if (ended) said = 'ended';
  else if (stopped) said = items.length > 1 ? stopped + ' of ' + items.length + ' stopped' : 'stopped';
  else if (turn) said = items.length > 1 ? turn + ' of ' + items.length + ' need you' : 'your turn';
  else if (working) said = 'Rouh working';
  else if (items.length === 1 && (items[0].now.stopped || items[0].now.halted)) said = 'stopped';
  else {
    var days = Math.floor((Date.now() / 1000 - (slot.touched_at || slot.created_at || 0)) / 86400);
    said = days >= 4 ? 'quiet ' + days + ' days' : 'quiet';
  }
  // A chat's title starts with its own emoji, which the tile already shows.
  var first = items[0] ? bareTitle(items[0].now.title) : '';
  // Under the word, the name of what is in it: the one opened last, and "+N" for the rest. Its
  // state is the dot's. Petar, 13 December 2026: "where it says 'working' under the title should
  // be the chat name."
  var last = items.slice().sort(function (a, b) { return (b.it.opened_at || 0) - (a.it.opened_at || 0); })[0];
  var lastTitle = last ? bareTitle(last.now.title) : '';
  // Every row is the same two lines: the slot's title, and under it the chat's or task's own icon
  // and name. A slot with no word of its own is titled by the name the Add box suggested for it,
  // never by the chat's name moved up. Petar, 13 December 2026: "I would love it if the chat name
  // remains on the bottom, it includes the chat icon too. The title should exist." A slot left with
  // nothing in it says so, so a blank line never means "empty" (trial 1412).
  var under = !items.length ? 'Empty' : lastTitle;
  // "and 1 more" rather than "+1", which read as a riddle while the slot is folded (trial 1432);
  // drawn apart from the name, so cutting a long name short never cuts it.
  var others = items.length > 1 ? '+ ' + (items.length - 1) + ' more' : '';
  var face = last ? itemFace(last.it, last.now) : '';
  var suggested = items[0] ? suggestWord(items[0].it.kind, items[0].now.title) : '';
  // How far its work has got, when a run in it, or started from a chat in it, is going: the same
  // four stages as the run's card in the chat, the furthest of them.
  var stage = null;
  if (state === 'working') {
    items.forEach(function (x) {
      var got = x.now.run ? runStage(x.now.run) : null;
      if (got && (!stage || got.n > stage.n)) stage = got;
    });
  }
  return { items: items, state: state, said: items.length ? said : 'empty', count: count, lines: allLines(items), stopped: stopped, ended: ended, stage: stage,
           name: slot.word || suggested || 'Empty group', title: first, under: under, others: others, face: face };
}

/** Every line of a slot, thing by thing. @param {{now: ReturnType<typeof itemNow>}[]} items */
function allLines(items) {
  return items.reduce(function (all, x) { return all.concat(linesOf(x.now)); }, /** @type {any[]} */ ([]));
}

/** The title the Add box suggests for a slot from what goes in it, and the one a slot with no
    word of its own is shown by: its whole name, up to 50 letters (the owner, 13 December 2026: the
    suggested name must not be cut short), and past that cut at a word. @param {string} kind @param {string} title */
function suggestWord(kind, title) {
  var said = bareTitle(title).trim();
  if (said.length <= WORD_MAX) return said;
  var cut = said.slice(0, WORD_MAX + 1), space = cut.lastIndexOf(' ');
  return (space >= 20 ? cut.slice(0, space) : said.slice(0, WORD_MAX)).trim();
}

/** What this tab has open, read from its address first: a run's page, else a chat's, else the
    chat in the conversation column. A run left open on the canvas beside another chat is not it. */
function openHere() {
  var path = location.pathname, m = /^\/run\/([^/?#]+)/.exec(path);
  if (m) return { kind: 'run', ref: decodeURIComponent(m[1]) };
  m = /^\/chat\/([^/?#]+)/.exec(path);
  if (m) return { kind: 'chat', ref: decodeURIComponent(m[1]) };
  m = /^\/(?:link|live)\/space\/([^/?#]+)/.exec(path);
  if (m) return { kind: 'space', ref: decodeURIComponent(m[1]) };
  // A task's or a subtask's own page, by its folder; the deepest folder is the step.
  m = /^\/task\/(.+?)\/?$/.exec(path);
  if (m) {
    var folder = m[1].split('/').map(function (p) { try { return decodeURIComponent(p); } catch (err) { return p; } }).join('/');
    var row = taskAtFolder(folder);
    return row ? { kind: 'task', ref: String(row.id), folder: folder } : { kind: 'task', ref: '', folder: folder };
  }
  if (JOBVIEW && JOBVIEW.id) return { kind: 'run', ref: String(JOBVIEW.id) };
  var asked = new URLSearchParams(location.search).get('chat');
  if (asked) return { kind: 'chat', ref: asked };
  if (CHATS && CHATS.active) return { kind: 'chat', ref: String(CHATS.active) };
  return null;
}

/** Everything of a slot's that can be on this tab's screen, what its address names first: that, and the
    chat beside it, since a chat filed in a task opens with the task's page beside it, under the task's
    address. @returns {{kind: string, ref: string}[]} */
function onScreenNow() {
  /** @type {{kind: string, ref: string}[]} */
  var on = [], here = openHere();
  if (here && here.ref) on.push({ kind: here.kind, ref: here.ref });
  if (here && here.kind !== 'chat' && CHATS && CHATS.active && addrChatIsShowing()
      && !document.documentElement.classList.contains('chats-list')) on.push({ kind: 'chat', ref: String(CHATS.active) });
  return on;
}

/* The slot pressed last, and the thing in it, marked as the open one from the press itself on. Petar, 25
   December 2026: "I want it to immediately have the border and the shape when I click it. Instead ... I
   click it, see a quick selection, and then it disappears, and then the page loads. When the page is
   loaded, it gets selected again". The mark was made on the press, and the next drawing of the bar (the
   server's own answer to the press, tens of milliseconds later) took it off, because it read what is open
   from an address that is written only once the thing has arrived.
   While it is on its way (`going`) the mark is its, whatever the bar is drawn again for. It is over when it
   is on the screen, when Back or something else was asked for since, or when nothing is on its way any more
   and it is not there: then the bar says what is really on the screen. Afterwards it only decides between
   two slots that are both on the screen, a task and a chat beside it: the one pressed. */
/** @typedef {{slot: number, kind: string, ref: string, going: boolean, began: boolean, want: any, at: number, idle: number}} Pressed */
/** @type {Pressed|null} */
var PRESSED = null;
//: The longest a press holds the mark with nothing on the screen for it, and how long nothing has to be on
//: its way before it is taken not to be coming: the page writes its address a moment after it has moved.
var PRESSED_LONGEST_MS = 20000;
var PRESSED_IDLE_MS = 400;

/** Whether the thing pressed is still on its way. @param {Pressed} p @param {boolean} there it is on the screen */
function pressedGoing(p, there) {
  if (!p.began) return true;
  if (Date.now() - p.at > PRESSED_LONGEST_MS) return false;
  // Another address asked for since, or the same one still to be answered.
  if (ADDR.wanted) return ADDR.wanted === p.want;
  var chat = movingTo();
  if (chat && p.kind === 'chat') return chat === p.ref;
  if (there) return false;
  if (!p.idle) { p.idle = Date.now(); window.setTimeout(draw, PRESSED_IDLE_MS + 20); }
  return Date.now() - p.idle < PRESSED_IDLE_MS;
}

/** The slot marked as the open one, with the thing in it that is open, or null.
    @returns {{slot: import('./protocol').ControlSlot, kind: string, ref: string}|null} */
function shownNow() {
  var on = onScreenNow(), p = PRESSED;
  if (p) {
    var ref = p.ref, kind = p.kind, held = slotById(p.slot);
    if (!held || !(held.items || []).some(function (it) { return it.kind === kind && it.ref === ref; })) PRESSED = null;
    else {
      var there = on.some(function (o) { return o.kind === kind && o.ref === ref; });
      if (p.going && !pressedGoing(p, there)) p.going = false;
      if (p.going || there) return { slot: held, kind: kind, ref: ref };
    }
  }
  for (var i = 0; i < on.length; i++) {
    var slot = slotHolding(on[i].kind, on[i].ref);
    if (slot) return { slot: slot, kind: on[i].kind, ref: on[i].ref };
  }
  return null;
}

/** The slot marked as the open one, or null. */
function slotHere() {
  var shown = shownNow();
  return shown ? shown.slot : null;
}

/* ------------------------------------------------------------ talking to the server */

function post(body) {
  return fetch(API, {
    method: 'POST', credentials: 'same-origin', cache: 'no-store',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
  }).then(function (r) {
    return r.json().catch(function () { return {}; }).then(function (j) {
      if (j && Array.isArray(j.slots)) roomHeard(j);
      if (!r.ok || !j.ok) throw new Error((j && j.why) || 'That did not work.');
      return j;
    });
  });
}

/** The slots, read again: only after the socket came back, since the page was given them. */
function roomAsk() {
  ROOM.asked++;
  if (ROOM.asked === 1) return;
  fetch(API, { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (j) { if (j) roomHeard(j); })
    .catch(function () { /* offline: the slots stay as they were */ });
}

/** @param {{slots: any[], history: any[]}} m */
function roomHeard(m) {
  if (!m || !Array.isArray(m.slots)) return;
  ROOM.slots = m.slots;
  ROOM.history = Array.isArray(m.history) ? m.history : ROOM.history;
  ROOM.sig = '';
  draw();
  var ctl = /** @type {any} */ (window).RouhControl;
  if (ctl && ctl.roomChanged) ctl.roomChanged();
}

/* ------------------------------------------------------------ drawing */

function tile(slot, cls) {
  var t = el('span', 'crr-tile ' + (cls || ''));
  t.setAttribute('data-colour', slot.colour || 'blue');
  t.appendChild(el('span', 'crr-emoji', slot.emoji || '📌'));
  return t;
}

/** A slot's word, and under it the name of what is in it (its state is the dot's; the words
    say it to a screen reader). @param {ReturnType<typeof slotNow>} now */
function slotWords(now) {
  var words = el('span', 'crr-words');
  words.appendChild(el('span', 'crr-name', now.name || ''));
  var sub = el('span', 'crr-said');
  // No state word here: the stage lines on the right of the row say it (Petar, 16 December 2026:
  // "Please remove the status from the active items. We already see on the side with the flat
  // dashed lines"); a screen reader still hears it from the sr-only words below.
  if (now.face) sub.appendChild(el('span', 'crr-said-face', now.face));
  sub.appendChild(el('span', 'crr-said-name', now.under || ''));
  if (now.others) sub.appendChild(el('span', 'crr-said-more', now.others));
  if (now.ended || !now.items.length) sub.setAttribute('data-state', 'ended');
  words.appendChild(sub);
  words.appendChild(el('span', 'sr-only', ', ' + now.said));
  return words;
}

/** On the right of a row, one thin line of the four stages for each thing in the group, stacked:
    yellow when it needs him, green when it is done, else how far its work has got. Petar, 13
    December 2026: drop the status circle; one line of four stages per chat in the group, stacked,
    at least five fitting in the row's height. @param {ReturnType<typeof slotNow>} now */
function slotMarks(now) {
  var marks = el('span', 'crr-marks');
  linesFit(now.lines, LINES_MAX).forEach(function (n) { marks.appendChild(stageLine(n)); });
  return marks;
}

/** As many lines as a row shows; past them the group's other things are under its fold. */
var LINES_MAX = 6;

/** Whether Active is drawn as "Clearer status" (`_active_clear` in rouh/web/views.py): the look he picked on 31
    December 2026 from step 169-25, on his own Rouh first. Its style is the last part of controlslots.css. */
var CLEAR = document.documentElement.getAttribute('data-active-look') === 'clear';

/** Every line of a group as a bar under its picture, never a "+N": one as wide as the picture, up to four side by
    side, five to eight in two rows of four, more in two rows of narrower ones, and a third row only past 24.
    The room is always that of two rows, so a job that starts or ends moves no row. The owner, 31 December 2026:
    "instead of +3 if we have more than 3 run for a group, we should list all status bars".
    @param {HTMLElement} box @param {any[]} lines */
function statusBars(box, lines) {
  var n = lines.length, across = n <= 4 ? n : n <= 8 ? 4 : Math.min(12, Math.max(8, Math.ceil(n / 2)));
  box.style.setProperty('--across', String(across || 1));
  box.setAttribute('data-bars', n <= 1 ? 'one' : n <= 4 ? 'row' : n <= 8 ? 'rows' : 'many');
  lines.forEach(function (/** @type {any} */ line) { box.appendChild(stageLine(line)); });
}

/** What the clearer look reads off a group's lines: `still` with nothing going on, `over` when what was going on is
    done and nothing in it is his turn, so what moves or needs him stands out. @param {ReturnType<typeof slotNow>} now */
function calmOf(now) {
  var hows = now.lines.map(function (n) { return lineOf(n).how; });
  if (hows.every(function (how) { return how === 'quiet'; })) return 'still';
  return !now.count && hows.every(function (how) { return how === 'quiet' || how === 'done'; }) ? 'over' : '';
}

/** What one line says. @param {any} n a thing (`itemNow`) or one of its runs (`runLineNow`) */
function lineOf(n) {
  var stage = n.working && n.run ? runStage(n.run) : null;
  if (n.stopped) {
    // Red where its card's stages are red: the ones it got through, and the one it stopped at.
    var card = runCard(n.stopped), at = card ? Math.max(card.stage, 1) : 1;
    return { how: 'stopped', n: at, at: card && card.name || '', said: 'stopped' + (card && card.name ? ' at ' + card.name : '') };
  }
  if (n.fresh) return { how: 'done', n: 4, said: 'finished' };
  if (n.turn) return { how: 'turn', n: 4, said: 'needs you' };
  if (n.done) return { how: 'done', n: 4, said: 'done' };
  if (n.working) return { how: 'going', n: stage ? stage.n : 1, said: stage ? stage.name + ', step ' + stage.n + ' of 4' : 'working' };
  return { how: 'quiet', n: 0, said: n.ended ? 'ended' : n.halted ? 'stopped' : 'quiet' };
}

/** One line: four short segments. @param {any} n */
function stageLine(n) {
  var got = lineOf(n);
  var line = el('span', 'crr-line');
  line.setAttribute('data-how', got.how);
  for (var i = 1; i <= 4; i++) {
    var seg = el('i');
    seg.setAttribute('aria-hidden', 'true');
    if (i < got.n || (got.how !== 'going' && got.how !== 'stopped' && i <= got.n)) seg.className = 'on';
    else if (i === got.n) seg.className = 'now';
    line.appendChild(seg);
  }
  line.appendChild(el('span', 'sr-only', ', ' + bareTitle(n.title) + ': ' + got.said));
  return line;
}

function dot(state, label) {
  var d = el('span', 'crr-dot');
  d.setAttribute('data-state', state);
  d.setAttribute('role', 'img');
  d.setAttribute('aria-label', label);
  return d;
}

function stateWord(state) {
  return state === 'stopped' ? 'stopped' : state === 'turn' ? 'your turn' : state === 'working' ? 'working' : 'quiet';
}

function signature() {
  var here = shownNow();
  return JSON.stringify([ROOM.slots.map(function (s) {
    var n = slotNow(s);
    return [s.id, s.emoji, s.colour, s.word, n.state, n.said, n.count, n.name, n.under, n.face,
            n.items.map(function (x) { var l = lineOf(x.now); return [x.it.id, x.now.title, x.now.needs, x.now.working, l.how, l.n]; }),
            n.lines.map(function (line) { var l = lineOf(line); return [line.run, line.title, l.how, l.n, l.said, line.needs]; }),
            n.stage ? n.stage.n : 0,
            unfolded(s.id)];
  }), ROOM.history.length, here ? [here.slot.id, here.kind, here.ref] : 0, JSON.stringify(openHere()), document.getElementById('app') ? $('app').getAttribute('data-sb') : '',
  window.innerWidth >= 900]);
}

/* A slot holding more than one thing unfolds under its chevron, each thing on a line of its own.
   Petar, 13 December 2026. Which slots are open is kept on this device. */
var FOLD_KEY = 'rouh.controlRoomOpen';
/** @type {number[]|null} */
var FOLDS = null;
function folds() {
  if (FOLDS) return FOLDS;
  FOLDS = [];
  try {
    var kept = JSON.parse(localStorage.getItem(FOLD_KEY) || '[]');
    if (Array.isArray(kept)) FOLDS = kept.filter(function (n) { return typeof n === 'number'; });
  } catch (err) { FOLDS = []; }
  return FOLDS;
}
/** @param {number} id */
function unfolded(id) { return folds().indexOf(id) >= 0; }
/** @param {number} id */
function foldToggle(id) {
  var list = folds(), at = list.indexOf(id);
  if (at >= 0) list.splice(at, 1); else list.push(id);
  try { localStorage.setItem(FOLD_KEY, JSON.stringify(list.slice(-60))); } catch (err) {}
  ROOM.sig = '';
  draw();
  var b = /** @type {HTMLElement|null} */ (document.querySelector('#crRoomSlots [data-id="' + id + '"] .crr-open'));
  if (b) b.focus({ preventScroll: true });
}

/** The emoji a thing in a slot is known by: a chat's own, a task's icon, else one for its kind. */
function itemFace(it, now) {
  if (it.kind === 'task') {
    return leadingEmoji(String(/** @type {any} */ (it).icon || '')) || leadingEmoji(now.title) || '📋';
  }
  if (it.kind === 'run') return '⚙️';
  if (it.kind === 'space') return leadingEmoji(now.title) || '🤝';
  return leadingEmoji(now.title) || '💬';
}

/* Drawn only once the page's other modules have run: this one is imported before the chats
   and the runs are ready, and a drawing that throws must never stop the page. */
var STARTED = false;
function draw() {
  if (!STARTED) return;
  try { readLook(); } catch (err) { console.warn('Control room: what was read not marked', err); }
  try { drawNow(); } catch (err) { console.warn('Control room: not drawn', err); }
  try { menuCopy(); } catch (err) { console.warn('Control room: the menu not fitted to the bar', err); }
  try { drawHere(); } catch (err) { console.warn('Control room: its buttons not drawn', err); }
  try { aheadWarm(); } catch (err) { console.warn('Control room: nothing read ahead', err); }
}

/* The Control room button where the work is: on a task's
   page and each subtask card in the frame (`taskpage.js`, `.tk-room`). Petar, 13 December 2026:
   "make it obvious from the chat and content that those can be added to control room." In no
   slot it says "Control room +"; in one, it is that slot's tile, in its colour. */
var HERE = { chat: '', frame: '' };

/** The slot's look, for a button: its emoji, its colour as a colour, and its name. */
function slotLook(slot) {
  var colour = slot.colour || 'blue';
  var c = getComputedStyle(document.documentElement).getPropertyValue('--crr-' + colour).trim();
  if (!c) {
    var probe = $('crRoom') || document.body;
    c = getComputedStyle(probe).getPropertyValue('--crr-' + colour).trim();
  }
  return { slot: slot.id, emoji: slot.emoji || '📌', colour: colour, c: c,
           name: slot.word || slotNow(slot).title };
}

function drawHere() {
  activeSay();
  runActiveSay();
  frameTell(false);
}

/* Add to Active, the same button on a chat's head (`#chatActiveBtn`, left of its three dots), on a run's
   (`#oneActive`), on one of Rouh's own jobs (`#jobActive`) and on a live space's (`#liveActive`); a task's page
   draws it alike (`.tk-room`, taskpage.js). Petar, 30 December 2026: "I want it very obvious if a chat or task or
   run is already in the active. Either gray for non-added and bright blue for added, or maybe we should use the
   assigned icon since it has it when active?" Both: a grey bolt while it is in no group; filled in the accent's
   bright blue, with its group's own icon, once it is, so the state is never colour alone. Beside the words
   "In Active" the icon stands in the bolt's place; with no room for words the bolt stays before it (trial 4654:
   a speech bubble on blue said "chat", not "Active"). */
var BOLT = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" '
  + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M13.5 3 5.5 13.5h6L10.5 21l8-10.5h-6z"/></svg>';

/** What the button says and how it looks. @param {HTMLElement} b @param {any} holder the group it is in, or null
    @param {string} then what a press offers once it is in one */
function activePaint(b, holder, then) {
  b.setAttribute('aria-label', holder ? 'In Active, in ' + (holder.word || slotNow(holder).title) + ': ' + then : 'Add to Active');
  b.classList.toggle('is-held', !!holder);
  var face = b.querySelector('.cr-active-face'), words = b.querySelector('.cr-active-words');
  if (face) {
    face.innerHTML = BOLT;
    if (holder && holder.emoji) face.appendChild(el('span', 'cr-active-icon', holder.emoji));
  }
  if (words) words.textContent = holder ? 'In Active' : 'Add to Active';
}

/** What a button was last painted for, so it is painted again only when that changes. */
function activeKey(id, holder) {
  return id + '|' + (holder ? [holder.id, holder.emoji, holder.word || slotNow(holder).title].join(',') : '');
}

function activeSay() {
  var put = $('chatActiveBtn');
  if (!put) return;
  var id = CHATS && CHATS.active ? String(CHATS.active) : '';
  var holder = id ? slotHolding('chat', id) : null;
  var key = activeKey(id, holder);
  if (key === HERE.chat) return;
  HERE.chat = key;
  put.hidden = !id;
  activePaint(put, holder, 'edit or move it');
}

/* A run's head, for the run it was painted for. The owner, 16 December 2026: "Is it possible to have a button
   here 'add to active' and thus an active can take me to the code run. Sometimes some of the features don't
   have respective chats or tasks." */
var RUN_SAID = /** @type {Record<string, string>} */ ({});
// And on a live space's head (`#liveActive`, 18 December 2026), for the space open there (`data-space`).
var RUN_HEADS = ['oneActive', 'jobActive', 'liveActive'];
function runActiveSay() {
  RUN_HEADS.forEach(function (bid) {
    var b = $(bid);
    if (!b) return;
    var kind = b.dataset.space ? 'space' : 'run';
    var id = b.dataset.space || b.dataset.run || '';
    var holder = id ? slotHolding(kind, id) : null;
    var key = activeKey(id, holder);
    if (key === RUN_SAID[bid]) return;
    RUN_SAID[bid] = key;
    activePaint(b, holder, 'edit or move it');
  });
}
window.addEventListener('rouh:room-say', function () { try { runActiveSay(); } catch (err) {} });
RUN_HEADS.forEach(function (bid) {
  var b = $(bid);
  if (b) b.addEventListener('click', function () {
    if (b.dataset.space) putOpen({ kind: 'space', ref: b.dataset.space, title: b.dataset.title || '' });
    else if (b.dataset.run) putOpen({ kind: 'run', ref: b.dataset.run, title: b.dataset.title || '' });
  });
});

(function activeButton() {
  var b = $('chatActiveBtn'), tr = $('transcript');
  if (!b) return;
  b.addEventListener('click', function () {
    // This chat, the one on screen, even with a run open beside it.
    var id = CHATS && CHATS.active ? String(CHATS.active) : '';
    var chat = id ? chatById(id) : null;
    putOpen(id ? { kind: 'chat', ref: id, title: chat ? threadName(chat) : '' } : null);
  });
  // Another chat on screen: said for it at once, and looked at again as its messages are drawn.
  var say = function () { try { activeSay(); } catch (err) {} };
  document.addEventListener('rouh:chat-opened', function () { window.setTimeout(say, 0); });
  var later = 0;
  if (tr) new MutationObserver(function () {
    window.clearTimeout(later);
    later = window.setTimeout(say, 300);
  }).observe(tr, { childList: true });
  window.setTimeout(say, 900);
})();

/** What the task page in the frame is held in: its own folder '' and each subtask's under it. */
function frameHeld() {
  var folder = taskPageFolder();
  if (!folder) return null;
  /** @type {Record<string, any>} */
  var held = {};
  ROOM.slots.forEach(function (slot) {
    (slot.items || []).forEach(function (it) {
      if (it.kind !== 'task') return;
      var f = String(/** @type {any} */ (it).folder || '');
      if (!f) { var row = taskRow(it.ref); f = row ? String(row.folder || '') : ''; }
      f = f.replace(/^\/+|\/+$/g, '');
      if (f === folder) held[''] = slotLook(slot);
      else if (f.indexOf(folder + '/') === 0) held[f.slice(folder.length + 1)] = slotLook(slot);
    });
  });
  return held;
}

/** Tell the task page in the frame what is in the room; only when it changed, unless asked. */
function frameTell(asked) {
  var frame = tasksFrame();
  var held = frame ? frameHeld() : null;
  if (!frame || !held) { HERE.frame = ''; return; }
  var said = JSON.stringify(held);
  if (!asked && said === HERE.frame) return;
  HERE.frame = said;
  try { frame.contentWindow.postMessage({ type: 'rouh-room-held', held: held }, '*'); } catch (err) {}
}

function drawNow() {
  var sig = signature();
  if (sig === ROOM.sig) return;
  ROOM.sig = sig;
  drawColumn();
  drawStrip();
  drawTab();
}

function drawColumn() {
  var list = $('crRoomSlots');
  if (!list) return;
  var here = slotHere();
  list.textContent = '';
  var turns = 0, working = 0;
  ROOM.slots.forEach(function (slot, n) {
    var now = slotNow(slot);
    // The things that need him, one by one, never the groups that hold them: a group with two
    // asks counts two, and its own dot, which only rolls theirs up, counts nothing. Petar, 15
    // December 2026: the Active box said 1 over a group saying "2 need you".
    turns += now.count;
    working += now.items.filter(function (x) { return x.now.working; }).length;
    var li = el('li', 'crr-slot');
    li.setAttribute('data-id', String(slot.id));
    li.setAttribute('data-state', now.state);
    li.draggable = true;
    var several = now.items.length > 1, open1 = several && unfolded(slot.id);
    // The whole row is its one action: a slot with one thing in it opens it, a slot with several
    // folds open to show them, and its chevron, at the very left, says which. Petar, 13 December
    // 2026: "maybe the entire button can just do this action and this extra fancy ui is not needed."
    var open = el('button', 'crr-open');
    open.type = 'button';
    open.setAttribute('data-act', several ? 'fold' : 'open');
    // What needs him is counted on the row that says it: here, or on the things listed under it.
    var named = now.items.length === 1 ? now.items[0].now.lines : [];
    open.setAttribute('data-turns', String(open1 || named.some(function (n) { return n.needs; }) ? 0 : now.count));
    if (several) open.setAttribute('aria-expanded', open1 ? 'true' : 'false');
    if (here && here.id === slot.id) { open.setAttribute('aria-current', 'true'); li.classList.add('here'); }
    var key = n < 9 ? ' (Option ' + (n + 1) + ')' : '';
    open.title = (several ? (open1 ? 'Fold: ' : 'Show the ' + now.items.length + ' in it: ') : '')
      + (slot.word ? slot.word + ': ' : '') + now.items.map(function (x) { return x.now.title; }).join(', ')
      + ' - ' + now.lines.map(function (n) { return lineOf(n).said; }).join(', ') + key;
    var chev = el('span', 'crr-chev');
    chev.setAttribute('aria-hidden', 'true');
    if (several) chev.innerHTML = '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3.5 10.5 8 6 12.5"/></svg>';
    open.appendChild(chev);
    var face = tile(slot);
    if (now.state === 'turn' || now.state === 'stopped') face.appendChild(turnDot(now.items.length > 1 || now.state === 'stopped' ? now.said : 'your turn'));
    // Its runs by name stand under it, each with its own line: not twice.
    var marked = now.items.length !== 1 || !now.items[0].now.lines.length;
    if (CLEAR) {
      // The status under the picture, as on the bar, and what it took beside the name goes to the name.
      li.setAttribute('data-calm', calmOf(now));
      var stand = el('span', 'crr-stand');
      stand.appendChild(face);
      if (marked) {
        var bars = el('span', 'crr-bars');
        statusBars(bars, now.lines);
        stand.appendChild(bars);
      }
      open.appendChild(stand);
      open.appendChild(slotWords(now));
    } else {
      open.appendChild(face);
      open.appendChild(slotWords(now));
      if (marked) open.appendChild(slotMarks(now));
    }
    li.appendChild(open);
    var dots = el('button', 'crr-dots');
    dots.type = 'button';
    dots.setAttribute('data-act', 'menu');
    dots.setAttribute('aria-haspopup', 'menu');
    dots.setAttribute('aria-label', 'What to do with ' + (now.name || 'this slot'));
    dots.title = 'Edit, Done or Dropped';
    dots.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="currentColor"><circle cx="5" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/><circle cx="19" cy="12" r="1.7"/></svg>';
    li.appendChild(dots);
    if (open1) {
      var subs = thingRows(now, false, null);
      li.appendChild(subs);
    }
    // A chat with several current runs names each of them under it, for as long as they are current: a
    // finger has nothing to rest on the lines with, as the pointer has at a desk (`cardShow`).
    if (now.items.length === 1 && now.items[0].now.lines.length) li.appendChild(runRows(now.items[0].now, now.items[0].it.ref));
    list.appendChild(li);
  });
  // No "1 your turn · 1 working" line over the list any more (Petar, 14 December 2026): the
  // counts are on the rail's Active box (`boxCount`). History stands under the list (15 December).
  var empty = $('crRoomEmpty');
  if (empty) empty.hidden = ROOM.slots.length > 0;
  boxCount(turns, working);
  menuMore();
}

/** The lines of one thing, stacked. @param {ReturnType<typeof itemNow>} n */
function stageLines(n) {
  var all = el('span', 'crr-marks');
  linesFit(linesOf(n), LINES_MAX).forEach(function (line) { all.appendChild(stageLine(line)); });
  return all;
}

/** A chat's current runs by name, each opening its own page. @param {ReturnType<typeof itemNow>} now
    @param {string} chat the runs' own chat, to have beside that page */
function runRows(now, chat) {
  var ul = el('ul', 'crr-runs');
  ul.setAttribute('aria-label', 'Runs of ' + bareTitle(now.title));
  now.lines.forEach(function (n) {
    var li = el('li'), a = /** @type {HTMLAnchorElement} */ (el('a', 'crr-run'));
    li.setAttribute('data-turns', n.needs ? '1' : '0');
    a.href = '/run/' + encodeURIComponent(n.run) + '?chat=' + encodeURIComponent(chat);
    a.setAttribute('data-act', 'openrun');
    a.draggable = false;
    // In words too: a phone has no hover, and dashes alone left a tester guessing (trial 3218).
    var text = el('span', 'crr-run-text'), said = lineOf(n).said;
    text.appendChild(el('span', 'crr-run-name', n.title));
    var words = el('span', 'crr-run-said', said.charAt(0).toUpperCase() + said.slice(1));
    // In the clearer look the bar stands before its words, and its old place is the ×'s.
    if (CLEAR) words.prepend(stageLine(n));
    text.appendChild(words);
    a.appendChild(text);
    if (n.needs) a.appendChild(turnDot(n.stopped ? 'stopped' : 'your turn'));
    if (!CLEAR) a.appendChild(stageLine(n));
    li.appendChild(a);
    if (CLEAR) {
      li.className = 'crr-run-row';
      li.setAttribute('data-run', n.run);
      li.appendChild(offButton('offrun', n.title));
    }
    ul.appendChild(li);
  });
  return ul;
}

/** The × of a row in an opened group: out of the group in one press, with Undo in the note. Petar, 31 December 2026:
    "I should be able to have an x on each run to basically get rid of it from the group".
    @param {string} act @param {string} title */
function offButton(act, title) {
  var b = el('button', 'crr-x');
  b.type = 'button';
  b.setAttribute('data-act', act);
  b.setAttribute('aria-label', 'Take ' + bareTitle(title) + ' out of the group');
  b.innerHTML = '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  return b;
}

/** Each thing in a slot on a line of its own, with a chat's current runs by name under it: in the menu's list
    under the slot's row, and beside the bar for the icon pressed there.
    @param {ReturnType<typeof slotNow>} now
    @param {boolean} beside in the list beside the bar, where each says its state in words too
    @param {{kind: string, ref: string}|null} at the thing open now, marked in the list beside the bar */
function thingRows(now, beside, at) {
  var subs = el('ul', 'crr-subs');
  subs.setAttribute('aria-label', 'In ' + (now.name || 'this slot'));
  now.items.forEach(function (x) {
    var runs = x.now.lines, sub = el('li', 'crr-sub');
    sub.setAttribute('data-item', String(x.it.id));
    var told = runs.some(function (n) { return n.needs; });
    sub.setAttribute('data-turns', String(told ? 0 : x.now.needs));
    var go = el('button', 'crr-sub-open');
    go.type = 'button';
    go.setAttribute('data-act', 'opensub');
    go.setAttribute('data-own-tip', '');
    var face = el('span', 'crr-sub-face', itemFace(x.it, x.now));
    // Beside the bar the red marks add up to the icon's red number: a run that needs him carries its own.
    var red = beside && told ? 0 : x.now.needs;
    if (red) face.appendChild(turnDot(x.now.stopped && !runs.length ? 'stopped' : 'your turn'));
    go.appendChild(face);
    var name = el('span', 'crr-sub-name', bareTitle(x.now.title));
    // Beside the bar, nothing going on is said by saying nothing: no word and no grey dashes.
    var line = lineOf(x.now), still = beside && line.how === 'quiet' && !x.now.ended;
    var said = runs.length ? (red ? 'needs you' : '') : still ? '' : line.said;
    if (beside && said) {
      var text = el('span', 'crr-run-text');
      text.appendChild(name);
      text.appendChild(el('span', 'crr-run-said', said.charAt(0).toUpperCase() + said.slice(1)));
      go.appendChild(text);
    } else go.appendChild(name);
    if (!runs.length && !still) {
      if (CLEAR) {
        // Under its picture, as the group's own bars are under the group's.
        var stand = el('span', 'crr-sub-stand');
        face.before(stand);
        stand.appendChild(face);
        stand.appendChild(stageLine(x.now));
      } else go.appendChild(stageLine(x.now));
    }
    if (at && at.kind === x.it.kind && at.ref === x.it.ref) { sub.classList.add('here'); go.setAttribute('aria-current', 'page'); }
    sub.appendChild(go);
    // The only thing in its slot has the slot's own dots, right beside it on the bar.
    if (!beside || now.items.length > 1) {
      var more = el('button', 'crr-dots crr-sub-dots');
      more.type = 'button';
      more.setAttribute('data-act', 'submenu');
      more.setAttribute('aria-haspopup', 'menu');
      more.setAttribute('aria-label', 'What to do with ' + bareTitle(x.now.title));
      more.innerHTML = '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" fill="currentColor"><circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/></svg>';
      sub.appendChild(more);
    }
    // The only thing in a group is the group: it leaves with the group's own Done or Drop.
    if (CLEAR && now.items.length > 1) sub.appendChild(offButton('offsub', x.now.title));
    subs.appendChild(sub);
    if (runs.length) subs.appendChild(runRows(x.now, x.it.ref));
  });
  return subs;
}

/* The count on the Control room's box in the rail: the things on his turn (each one asking or
   stopped, inside whichever group holds it), in red, else the number working, else none. Petar,
   13 December 2026; counted by thing and not by group since 15 December 2026, so the count is
   always the sum of the "N need you" the groups say and of the red dots on the things in them. */
function boxCount(turns, working) {
  var badge = $('navControlCount'), tab = $('navTab-control');
  var n = turns || working;
  if (badge) {
    badge.hidden = !n;
    badge.textContent = n ? String(n) : '';
  }
  // Red is not set here: it is read from the rows' own red dots (`turnDot`), one on each slot on
  // his turn, by `dotsRoll` in app/navgroups.js, so the red count and the red rows always agree.
  if (tab) tab.setAttribute('data-said', 'Active' + (turns ? ', ' + turns + ' need you'
    : working ? ', ' + working + ' working' : ''));
  dotsRoll();
}

/* The red dot on a slot, or on one thing inside it, that is on his turn: the end of the
   breadcrumb from the red count on the rail's Active box (Petar, 15 December 2026: "whichever
   contains the active thing has a red dot, you click it and you get to the item with red dot").
   @param {string} said */
function turnDot(said) {
  var d = el('span', 'crr-reddot');
  d.setAttribute('data-dot', '');
  d.setAttribute('role', 'img');
  d.setAttribute('aria-label', said);
  // Its words where a pointer rests on it, or a finger holds it: the row keeps its two lines
  // (the owner, 13 December 2026), so the dot says what it is about here.
  d.title = said.charAt(0).toUpperCase() + said.slice(1) + ': this is what the red count on Active is about';
  return d;
}

/* The Active bar: on a desk with the menu shut, the slots stand down the left edge. Petar, 20
   December 2026: "super convinient and I can switch so easily between the different jobs ... I love
   how I can see that some of those are spinning", and five things missing: one badge rather than a
   red dot and a count, the names ("Name and second row can be on hover (without delay)"), the full
   status ("like the 4 dashes ... Status can be under the picture"), the ⋯ menu ("Dots … can be on
   the side"), a group that toggles open ("we need space on the left for > too"), and "if one is
   selected and I am on this screen - it should be obvious to me". designs/active-bar/. */

/** A desk wide enough for the bar, with something in Active to show in it. */
function deskBar() {
  return window.innerWidth >= 900 && ROOM.slots.length > 0;
}

function stripOn() {
  var app = $('app');
  return !!app && app.getAttribute('data-sb') === 'shut' && deskBar();
}

var DOTS_V = '<svg viewBox="0 0 4 16" width="4" height="16" aria-hidden="true" fill="currentColor"><circle cx="2" cy="3" r="1.6"/><circle cx="2" cy="8" r="1.6"/><circle cx="2" cy="13" r="1.6"/></svg>';
var CHEV = '<svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3.5 10.5 8 6 12.5"/></svg>';
/** As many stage lines as stand under a folded tile; "+N" says the rest. */
var STRIP_LINES = 3;

/** The mark on a tile's corner: one red number for what needs him, top right, never a red dot
    beside a count (his point 1). No spinner: Petar, 20 December 2026, "remove the spinner. 4 dashes
    are good enough to show progress". @param {HTMLElement} tileBtn @param {number} count */
function cornerMarks(tileBtn, count) {
  if (count) {
    var b = el('span', 'crr-sbadge', String(count));
    b.setAttribute('data-dot', '');
    b.setAttribute('aria-hidden', 'true');
    tileBtn.appendChild(b);
  }
}

/* Where the bar stands stays the person's (Petar, 24 December 2026: "after the scroll it jumps to a
   different place and is covered again"). So a redraw changes only the slots: the list that scrolls,
   the count and History are made once and kept, and nothing that holds room beside the list comes and
   goes while it is read. Then what was on screen is put back where it was, whatever changed above it. */

/** @param {HTMLElement} list @returns {StripPlace} */
function stripPlaceNow(list) {
  var box = list.getBoundingClientRect();
  return {
    top: list.scrollTop,
    end: list.scrollTop > 4 && list.scrollTop + list.clientHeight >= list.scrollHeight - 4,
    slots: Array.prototype.map.call(list.children, function (/** @type {HTMLElement} */ li) {
      var r = li.getBoundingClientRect();
      return { id: String(li.getAttribute('data-id')), top: r.top - box.top, seen: r.bottom > box.top };
    })
  };
}

/** @param {HTMLElement} list @param {StripPlace|null} was */
function stripPlaceBack(list, was) {
  if (!was) return;
  /** @type {Record<string, HTMLElement>} */
  var by = {};
  var ids = Array.prototype.map.call(list.children, function (/** @type {HTMLElement} */ li) {
    var id = String(li.getAttribute('data-id'));
    by[id] = li;
    return id;
  });
  var kept = was.slots.filter(function (s) { return !!by[s.id]; });
  var moved = kept.some(function (s, i) { return i > 0 && ids.indexOf(s.id) < ids.indexOf(kept[i - 1].id); });
  var last = was.slots[was.slots.length - 1];
  var want = was.top;
  // At its very end with the same slot last: still at its end, even where that slot grew a line.
  if (was.end && last && ids[ids.length - 1] === last.id) want = list.scrollHeight - list.clientHeight;
  else if (was.top > 4 && !moved) {
    var at = kept.filter(function (s) { return s.seen; })[0];
    if (at) want = list.scrollTop + by[at.id].getBoundingClientRect().top - list.getBoundingClientRect().top - at.top;
  }
  // Set only when it is off, so a scroll still under way is not cut short.
  if (Math.abs(list.scrollTop - want) >= 1) list.scrollTop = want;
}

/** The bar's own parts, made once. @param {HTMLElement} strip */
function stripParts(strip) {
  var list = /** @type {HTMLElement|null} */ (strip.querySelector('.crr-slist'));
  if (list) return list;
  list = el('ol', 'crr-slist');
  list.setAttribute('aria-label', 'Active slots');
  list.addEventListener('scroll', function () { cardHide(); stripMore(); listPlace(); }, { passive: true });
  // Each arrow at the end it points to: up under the sign, down at the foot.
  var head = el('div', 'crr-shead');
  var sign = el('span', 'crr-ssign', '⚡️Active');
  // The bar itself is already named Active to a screen reader.
  sign.setAttribute('aria-hidden', 'true');
  head.appendChild(sign);
  head.appendChild(arrowMake(list, 'up'));
  strip.appendChild(head);
  strip.appendChild(list);
  var foot = el('div', 'crr-sfoot');
  foot.appendChild(arrowMake(list, 'down'));
  // History, the one link Active had in the menu, which a desk leaves Active out of (`menuCopy`).
  var hist = /** @type {HTMLAnchorElement} */ (el('a', 'crr-shist'));
  hist.id = 'crStripHistory';
  hist.href = '/control';
  hist.setAttribute('aria-label', 'History of Active');
  hist.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>';
  hist.addEventListener('click', function (e) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault();
    goToAddress('/control');
  });
  foot.appendChild(hist);
  strip.appendChild(foot);
  return list;
}

function drawStrip() {
  var strip = $('crRoomStrip'), app = $('app');
  if (!strip || !app) return;
  var on = stripOn();
  // Read before anything moves, and kept while the bar is away, so it comes back where it was.
  var stood = /** @type {HTMLElement|null} */ (strip.querySelector('.crr-slist'));
  if (stood && !strip.hidden && stood.clientHeight) ROOM.stripPlace = stripPlaceNow(stood);
  app.classList.toggle('cr-strip-on', on);
  strip.hidden = !on;
  cardHide();
  if (!on) { listClose(); if (stood) stood.replaceChildren(); return; }
  var at = shownNow(), here = at ? at.slot : null;
  var list = stripParts(strip), rows = document.createDocumentFragment();
  ROOM.slots.forEach(function (slot, n) {
    var now = slotNow(slot);
    // More than one line of dashes, more than one thing: several chats, or one chat with several runs.
    var several = now.lines.length > 1;
    var li = el('li', 'crr-sslot');
    li.draggable = true;
    li.setAttribute('data-id', String(slot.id));
    li.setAttribute('data-state', now.state);
    var mine = !!here && here.id === slot.id;
    if (mine) li.classList.add('here');
    var row = el('div', 'crr-srow');
    row.appendChild(el('span'));
    var b = el('button', 'crr-stile');
    b.type = 'button';
    b.setAttribute('data-act', several ? 'list' : 'open');
    b.setAttribute('data-turns', String(now.count));
    if (several) b.setAttribute('aria-expanded', ROOM.listed === slot.id ? 'true' : 'false');
    if (mine) b.setAttribute('aria-current', 'page');
    var label = (now.name || 'Slot') + ', ' + (now.ended ? 'ended' : now.lines.map(function (n) { return lineOf(n).said; }).join(', '))
      + (now.count ? ', ' + now.count + (now.count === 1 ? ' needs' : ' need') + ' you' : '') + (mine ? ', open now' : '') + (n < 9 ? ' (Option ' + (n + 1) + ')' : '');
    b.setAttribute('aria-label', label);
    // Its own name card comes on a hover, so Help's resting line stays away (app/hold_help.js).
    b.setAttribute('data-own-tip', '');
    if (several) {
      var chev = el('span', 'crr-schev');
      chev.setAttribute('aria-hidden', 'true');
      chev.innerHTML = CHEV;
      b.appendChild(chev);
    }
    b.appendChild(tile(slot));
    cornerMarks(b, now.count);
    row.appendChild(b);
    var dots = el('button', 'crr-sdots');
    dots.type = 'button';
    dots.setAttribute('data-act', 'menu');
    dots.setAttribute('aria-haspopup', 'menu');
    dots.setAttribute('aria-label', 'What to do with ' + (now.name || 'this slot'));
    dots.innerHTML = DOTS_V;
    row.appendChild(dots);
    li.appendChild(row);
    // Under the tile, its status: one line of the four stages for each thing in it.
    var lines = el('div', 'crr-slines');
    lines.setAttribute('aria-hidden', 'true');
    if (CLEAR) {
      li.setAttribute('data-calm', calmOf(now));
      statusBars(lines, now.lines);
    } else {
      linesFit(now.lines, STRIP_LINES).forEach(function (n) { lines.appendChild(stageLine(n)); });
      if (now.lines.length > STRIP_LINES) lines.appendChild(el('span', 'crr-slines-more', '+' + (now.lines.length - STRIP_LINES)));
    }
    li.appendChild(lines);
    rows.appendChild(li);
  });
  list.replaceChildren(rows);
  stripRoom(strip);
  stripPlaceBack(list, ROOM.stripPlace);
  // The slot just opened is in view, wherever it was opened from.
  var opened = here ? here.id : 0;
  if (opened && opened !== ROOM.stripHere) {
    var mark = list.querySelector('.crr-sslot.here .crr-stile');
    if (mark) mark.scrollIntoView({ block: 'nearest' });
  }
  ROOM.stripHere = opened;
  stripMore();
  listDraw();
}

/* What an icon of the bar holds, opened beside it by a press on the icon and closed by another. Petar, 30
   December 2026, on his iPad: "This view gives me neither four listed nor a toggle to open them. Effectively I
   have no choice but to click the main icon which doesn't take me to exactly where I need ... a toggle u can open
   by clicking the main sos icon". That icon held one chat with six runs, so a run counts like a chat: whatever has
   more than one line of dashes opens its list, and an icon with one opens that. Beside the bar rather than
   under the icon, where there is no room for a name. Until then a small > left of a group opened it under the
   icon as emoji alone, named only to a pointer. */

/** @returns {HTMLElement|null} */
function listBox() { return $('crStripList'); }

/** Opens the list of this slot, or closes it when it is the one open. @param {number} id @param {boolean} byKey */
function listToggle(id, byKey) {
  if (ROOM.listed === id) { listClose(byKey); return; }
  listClose();
  ROOM.listed = id;
  cardHide();
  var tile = listTile();
  if (tile) tile.setAttribute('aria-expanded', 'true');
  listDraw();
  var first = /** @type {HTMLElement|null} */ (document.querySelector('#crStripList [data-act]'));
  // By keyboard into the list; a press leaves the keyboard on the icon, which the same press closes.
  if (byKey ? first : tile) /** @type {HTMLElement} */ (byKey ? first : tile).focus({ preventScroll: true });
}

/** The icon the open list belongs to. @returns {HTMLElement|null} */
function listTile() {
  return document.querySelector('#crRoomStrip .crr-sslot[data-id="' + ROOM.listed + '"] .crr-stile');
}

/** @param {boolean} [refocus] */
function listClose(refocus) {
  if (!ROOM.listed) return;
  var tile = listTile(), box = listBox();
  ROOM.listed = 0;
  if (box) box.remove();
  if (tile) {
    tile.setAttribute('aria-expanded', 'false');
    if (refocus) tile.focus({ preventScroll: true });
  }
}

/** The open list as it stands now: drawn again with the bar, its scroll and the keyboard's place kept. */
function listDraw() {
  var slot = ROOM.listed ? slotById(ROOM.listed) : null, tile = listTile(), old = listBox();
  var now = slot ? slotNow(slot) : null;
  if (!slot || !tile || !now || now.lines.length < 2) { listClose(); return; }
  var box = el('div', 'crr-spop');
  box.id = 'crStripList';
  box.setAttribute('data-id', String(slot.id));
  box.appendChild(el('p', 'crr-spop-name', now.name));
  var at = shownNow();
  box.appendChild(thingRows(now, true, at && at.slot.id === slot.id ? at : null));
  var top = old ? old.scrollTop : 0;
  var held = old ? Array.prototype.indexOf.call(old.querySelectorAll('[data-act]'), document.activeElement) : -1;
  if (old) old.replaceWith(box); else /** @type {HTMLElement} */ ($('crRoomStrip')).appendChild(box);
  listPlace();
  box.scrollTop = top;
  if (held >= 0) {
    var again = /** @type {HTMLElement|undefined} */ (box.querySelectorAll('[data-act]')[held]);
    if (again) again.focus({ preventScroll: true });
  }
}

/** Level with its icon, and whole inside the window; gone once its icon is scrolled out of the bar. */
function listPlace() {
  var box = listBox(), tile = listTile();
  if (!box || !tile) return;
  var r = tile.getBoundingClientRect(), list = /** @type {HTMLElement} */ (tile.closest('.crr-slist')).getBoundingClientRect();
  var mid = r.top + r.height / 2;
  if (mid < list.top || mid > list.bottom) { listClose(); return; }
  box.style.setProperty('--at', Math.round(Math.min(r.top, window.innerHeight - box.offsetHeight - 20)) + 'px');
}

/* "↑ +2 ●1" over Active's list and "↓ +4 ●2" under it, on the bar and in the open menu alike: how many slots are
   out of view that way, and how many of the things out of view that way need him, so one that does is never
   hidden without a sign. Each is there only while something is hidden its way, follows the scroll as it goes, and
   pressed takes the list that way. Petar, 24 December 2026: "if it is bottom put arrow down +4, if it is top put
   arrow top +2 and then obviously add red dot"; and 31 December 2026, of the menu, which had a button of its own
   at the foot: "add the one we have defined for all screen sizes". */

/** @param {HTMLElement} list the list it counts and moves @param {'up'|'down'} way */
function arrowMake(list, way) {
  var more = /** @type {HTMLButtonElement} */ (el('button', 'crr-smore none'));
  more.type = 'button';
  more.setAttribute('data-to', way);
  more.addEventListener('click', function () {
    var end = list.scrollHeight - list.clientHeight, to = list.scrollTop + list.clientHeight * (way === 'up' ? -0.8 : 0.8);
    // With less than a slot left after it, all the way: never a last slot left half in the fade.
    list.scrollTo({ top: to < 60 ? 0 : to > end - 60 ? end : to, behavior: 'smooth' });
  });
  return more;
}

function stripMore() {
  var strip = $('crRoomStrip');
  if (!strip || strip.hidden) return;
  var list = /** @type {HTMLElement|null} */ (strip.querySelector('.crr-slist'));
  if (!list) return;
  stripRoom(strip);
  arrowsSay(list, Array.prototype.slice.call(strip.querySelectorAll('.crr-smore')));
}

/** The same two in the open menu. */
function menuMore() {
  var list = $('crRoomSlots');
  if (!list || !list.clientHeight) return;
  var both = Array.prototype.slice.call(/** @type {HTMLElement} */ (list.parentNode).querySelectorAll('.crr-smore'));
  arrowsRoom(list, both);
  arrowsSay(list, both);
}

/** @param {HTMLElement} list @param {HTMLElement[]} both */
function arrowsSay(list, both) {
  var box = list.getBoundingClientRect();
  var count = { up: 0, down: 0 }, turn = { up: 0, down: 0 };
  /** @param {Element} node @returns {'up'|'down'|''} */
  var way = function (node) {
    var r = node.getBoundingClientRect(), mid = r.top + r.height / 2;
    /** @type {'up'|'down'|''} */
    var at = mid > box.bottom ? 'down' : mid < box.top ? 'up' : '';
    if (at) turn[at] += Number(node.getAttribute('data-turns')) || 0;
    return at;
  };
  Array.prototype.forEach.call(list.children, function (/** @type {HTMLElement} */ li) {
    var face = li.querySelector('.crr-stile, .crr-open'), at = face ? way(face) : '';
    if (at) count[at]++;
    // The things listed under a slot in the menu, one by one where they run past an edge their slot does not.
    Array.prototype.forEach.call(li.querySelectorAll('.crr-sub, .crr-runs > li'), function (row) {
      var to = way(row);
      if (to && to !== at) count[to]++;
    });
  });
  var held = document.activeElement;
  both.forEach(function (more) {
    var to = more.getAttribute('data-to') === 'up' ? 'up' : 'down', n = count[to], red = turn[to];
    // Asked on every step of a scroll, so it is written again only when it says something else.
    var said = n + ' ' + red;
    if (more.getAttribute('data-said') === said) return;
    more.setAttribute('data-said', said);
    more.classList.toggle('none', !n);
    more.replaceChildren(el('span', 'crr-sway', to === 'up' ? '↑' : '↓'), document.createTextNode(' +' + n));
    if (red) { more.appendChild(document.createTextNode(' ')); more.appendChild(el('b', null, '●' + red)); }
    more.setAttribute('aria-label', n + ' more ' + (to === 'up' ? 'above' : 'below') + ' in Active'
      + (red ? ', ' + red + (red === 1 ? ' needs' : ' need') + ' you' : ''));
  });
  // Pressed until nothing is left its way: the keyboard goes on from the other one.
  if (held && both.indexOf(/** @type {HTMLElement} */ (held)) >= 0 && held.classList.contains('none')) {
    var other = both.filter(function (more) { return !more.classList.contains('none'); })[0];
    if (other) other.focus({ preventScroll: true });
  }
}

/** The bar's down arrow only: the up arrow's room is the head's own, always there. @param {HTMLElement} strip */
function stripRoom(strip) {
  arrowsRoom(/** @type {HTMLElement} */ (strip.querySelector('.crr-slist')), [/** @type {HTMLElement} */ (strip.querySelector('.crr-sfoot .crr-smore'))]);
}

/** The arrows' room beside the list: there while the slots do not all fit without it, and never taken away
    and put back in between. Safari moves a list standing at its end up by that much, and leaves it
    there with the last slot covered. @param {HTMLElement} list @param {HTMLElement[]} arrows those that take from the list */
function arrowsRoom(list, arrows) {
  // What they take from it: themselves, and the gap beside each.
  var room = arrows.reduce(function (sum, more) {
    if (more.hidden) return sum;
    var css = getComputedStyle(more), gap = getComputedStyle(/** @type {HTMLElement} */ (more.parentNode)).rowGap;
    return sum + more.offsetHeight + [css.marginTop, css.marginBottom, gap].reduce(function (n, v) { return n + (parseFloat(v) || 0); }, 0);
  }, 0);
  var over = list.scrollHeight > list.clientHeight + room + 1;
  arrows.forEach(function (more) { if (more.hidden === over) more.hidden = !over; });
}

/* The card beside the bar with a tile's name, the thing in it opened last and each thing's
   status in words, the moment the pointer reaches the tile or the keyboard does ("Name and second
   row can be on hover (without delay)"). Drawn by the page rather than the browser's title, which
   waits a second and more. */
var CARD = { at: /** @type {HTMLElement|null} */ (null) };

/** @param {HTMLElement} target a tile */
function cardShow(target) {
  var slot = slotOf(target);
  // Its list is open beside it, and says all the card would.
  if (!slot || slot.id === ROOM.listed) return;
  var card = $('crStripCard');
  if (!card) {
    card = el('div', 'crr-scard');
    card.id = 'crStripCard';
    card.setAttribute('aria-hidden', 'true');
    card.hidden = true;
    document.body.appendChild(card);
  }
  var now = slotNow(slot);
  card.textContent = '';
  card.appendChild(el('div', 'crr-scard-name', now.name || 'Slot'));
  // A slot with one thing in it of the slot's own name says that name once.
  var same = !now.others && !!now.under && bareTitle(now.under) === bareTitle(now.name || '');
  var under = el('div', 'crr-scard-under');
  if (now.face) under.appendChild(el('span', 'crr-scard-face', now.face));
  under.appendChild(el('span', null, now.under || ''));
  if (now.others) under.appendChild(el('span', 'crr-scard-more', now.others));
  if (now.ended || !now.items.length) under.setAttribute('data-state', 'ended');
  if (!same) card.appendChild(under);
  // Each line by name: a chat's current runs by their own names, so two of them are told apart.
  var all = now.lines, shown = CLEAR ? all : linesFit(all, 6);
  if (shown.length) {
    var ul = el('ul', 'crr-scard-said');
    shown.forEach(function (x) {
      var row = el('li');
      var line = stageLine(x);
      var sr = line.querySelector('.sr-only');
      if (sr) sr.remove();
      row.appendChild(line);
      var said = lineOf(x).said;
      said = said.charAt(0).toUpperCase() + said.slice(1);
      row.appendChild(el('span', null, (shown.length > 1 ? bareTitle(x.title) + ': ' : '') + said));
      ul.appendChild(row);
    });
    if (all.length > shown.length) ul.appendChild(el('li', 'crr-scard-rest', '+ ' + (all.length - shown.length) + ' more'));
    card.appendChild(ul);
  }
  card.hidden = false;
  CARD.at = target;
  var r = target.getBoundingClientRect(), bar = $('crRoomStrip');
  var left = bar ? bar.getBoundingClientRect().right + 6 : r.right + 8;
  var h = card.offsetHeight;
  card.style.left = left + 'px';
  card.style.top = Math.max(8 + topEdge(), Math.min(window.innerHeight - h - 8, r.top + r.height / 2 - h / 2)) + 'px';
}

function cardHide() {
  var card = $('crStripCard');
  if (card && !card.hidden) card.hidden = true;
  CARD.at = null;
}

/* Point 5 (Petar, 20 December 2026: "if it is there for the desktop, should we also have it in
   the navigation just for consistency? It feels a bit pointless."): on a desk with the bar there,
   the menu leaves out Active's box and its panel, and another group is shown in its place; with
   nothing in Active, or on a phone, where there is no bar, Active is in the menu as before. To
   put it back on a desk, make this return without hiding anything. */
function menuCopy() {
  var tab = $('navTab-control'), panel = $('navGroup-control');
  if (!tab || !panel) return;
  var hide = deskBar();
  if (tab.hidden === hide) return;
  tab.hidden = hide;
  panel.hidden = hide;
  if (hide && tab.getAttribute('aria-selected') === 'true') {
    var other = /** @type {HTMLElement|null} */ (document.querySelector('#sbTabs .sb-tab:not([hidden]):not(#navTab-control)'));
    if (other) navGroupShow(other.getAttribute('data-group') || '', false);
  } else if (!hide) {
    var kept = '';
    try { kept = localStorage.getItem('rouh.navPick') || ''; } catch (err) {}
    if (!kept || kept === 'control') navGroupShow('control', false);
  }
  dotsRoll();
}

/* ------------------------------------------------------------ the browser tab */

var TAB = { icon: '', title: '', mine: '' };

function iconLink() {
  return /** @type {HTMLLinkElement|null} */ (document.querySelector('link[rel~="icon"]'));
}

function drawTab() {
  var link = iconLink();
  // Chats is its own screen; the active conversation underneath must not rename its tab.
  var slot = document.documentElement.classList.contains('chats-list') ? null : slotHere();
  if (!slot) {
    if (TAB.icon && link) link.href = TAB.icon;
    TAB.icon = '';
    if (TAB.mine && document.title === TAB.mine && TAB.title) document.title = TAB.title;
    TAB.mine = '';
    return;
  }
  var now = slotNow(slot);
  if (link) {
    if (!TAB.icon) TAB.icon = link.href;
    var drawn = tabIcon(slot, now.state);
    if (drawn) link.href = drawn;
  }
  var want = (now.count ? '(' + now.count + ') ' : '') + (slot.word || now.title || 'Rouh');
  if (document.title !== want) {
    if (!TAB.mine || document.title !== TAB.mine) TAB.title = document.title;
    TAB.mine = want;
    document.title = want;
  }
}

var ICONS = Object.create(null);
function tabIcon(slot, state) {
  var key = slot.emoji + '|' + slot.colour + '|' + state;
  if (ICONS[key]) return ICONS[key];
  try {
    var c = document.createElement('canvas');
    c.width = 64; c.height = 64;
    var g = c.getContext('2d');
    if (!g) return '';
    g.font = '48px "Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",sans-serif';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillText(slot.emoji || '📌', 30, 36);
    if (state !== 'quiet') {
      g.beginPath();
      g.arc(52, 12, 11, 0, Math.PI * 2);
      g.fillStyle = '#06080c';
      g.fill();
      g.beginPath();
      g.arc(52, 12, 8, 0, Math.PI * 2);
      if (state === 'turn') { g.fillStyle = '#f2b45e'; g.fill(); }
      else if (state === 'stopped') { g.fillStyle = '#ff7a70'; g.fill(); }
      else { g.lineWidth = 4; g.strokeStyle = '#57d9a3'; g.stroke(); }
    }
    ICONS[key] = c.toDataURL('image/png');
    return ICONS[key];
  } catch (err) { return ''; }
}

/* The page's own code names the tab as it moves (`addrNow`); the slot's name goes back over it. */
(function watchTitle() {
  var t = document.querySelector('title');
  if (!t || !window.MutationObserver) return;
  new MutationObserver(function () {
    if (!TAB.mine || document.title === TAB.mine) return;
    TAB.title = document.title;
    ROOM.sig = '';
    draw();
  }).observe(t, { childList: true, characterData: true, subtree: true });
})();

/* ------------------------------------------------------------ opening a slot */

function slotById(id) {
  for (var i = 0; i < ROOM.slots.length; i++) if (ROOM.slots[i].id === id) return ROOM.slots[i];
  return null;
}

/** The thing a press on the slot opens: the one that needs him, else the one opened last. */
function slotPick(slot) {
  var now = slotNow(slot);
  var waiting = now.items.filter(function (x) { return x.now.turn; })[0];
  if (waiting) return waiting.it;
  return (slot.items || []).slice().sort(function (a, b) { return (b.opened_at || 0) - (a.opened_at || 0); })[0] || null;
}

/** Opens the slot: on the item that needs him, else the one opened last. */
function openSlot(slot, item) {
  if (!slot) return;
  var pick = item || slotPick(slot);
  if (!pick) return;
  listClose();
  var address = itemNow(pick).address;
  // The tile is the open one the moment it is pressed, before anything has been read: the press is
  // seen to have landed (Petar, 21 December 2026: "sometimes it feels like it is not working at all
  // and you have a sense of urge to press again and again"), and it stays the open one (`PRESSED`).
  /** @type {Pressed} */
  var press = { slot: slot.id, kind: pick.kind, ref: pick.ref, going: true, began: false, want: null, at: Date.now(), idle: 0 };
  PRESSED = press;
  stripMark(slot.id);
  if (pick.kind === 'chat') quickKnown(pick.ref);
  // The rest once the browser has drawn that mark: putting a big chat or a task's page on the screen
  // takes the page a tenth of a second and more, and the mark is not to wait for it.
  afterPaint(function () {
    // Pressed past before it began: only the last press goes anywhere.
    if (PRESSED !== press) return;
    var goes = goToAddress(address);
    press.began = true;
    press.want = goes ? ADDR.wanted : null;
    sidebarDone();
  });
  post({ do: 'opened', slot: slot.id, item: pick.id }).catch(function () {});
}

/** The bar's tile of this slot marked as the open one in the tiles as they stand, and nothing else: the
    next drawing says the same. @param {number} id */
function stripMark(id) {
  var strip = $('crRoomStrip');
  if (!strip || strip.hidden) return;
  strip.querySelectorAll('.crr-sslot').forEach(function (li) {
    var mine = Number(li.getAttribute('data-id')) === id, button = li.querySelector('.crr-stile');
    li.classList.toggle('here', mine);
    if (button) { if (mine) button.setAttribute('aria-current', 'page'); else button.removeAttribute('aria-current'); }
  });
}

/* What a slot opens, read ahead of the press: the moment the pointer rests on its tile, and on the
   press itself on a touch screen, where nothing rests first. A chat is asked for as the switch would
   send it (`quickGlance`), and a task's page, or the page of the task a chat belongs to, is read into
   the canvas's keeping (`pageAhead`); the press then draws from what came. Anything kept and current
   is not asked for again. */
function slotAhead(slot, item) {
  var pick = item || slotPick(slot);
  if (!pick) return;
  if (pick.kind === 'chat') {
    quickGlance(pick.ref);
    var chat = chatById(pick.ref) || quickRow(pick.ref);
    if (chat && chat.task) pageAhead(taskUrl(String(chat.task)));
  } else if (pick.kind === 'task') {
    var row = taskRow(pick.ref);
    var folder = String((row ? row.folder : /** @type {any} */ (pick).folder) || '').replace(/^\/+|\/+$/g, '');
    if (folder) pageAhead(taskUrl(folder));
  }
}

/** The thing a pointer is over in the bar or the menu's list, with its slot. @param {Event} e */
function aheadAt(e) {
  var t = /** @type {HTMLElement} */ (e.target);
  var act = t && t.closest ? t.closest('[data-act="open"], [data-act="opensub"], [data-act="fold"]') : null;
  if (!act) return null;
  var slot = slotOf(act);
  if (!slot) return null;
  var line = act.closest('.crr-sub');
  var id = line ? Number(line.getAttribute('data-item')) : 0;
  var thing = id ? (slot.items || []).filter(function (it) { return it.id === id; })[0] || null : null;
  return { slot: slot, item: thing };
}

var AHEAD = { timer: 0, warmed: false };
/** @param {HTMLElement|null} box the bar or the menu's list */
function aheadWire(box) {
  if (!box) return;
  // A pointer passing over the bar on its way somewhere else reads nothing: it has to rest a moment.
  box.addEventListener('pointerover', function (e) {
    window.clearTimeout(AHEAD.timer);
    var at = aheadAt(e);
    if (at) AHEAD.timer = window.setTimeout(function () { slotAhead(at.slot, at.item); }, AHEAD_REST_MS);
  });
  box.addEventListener('pointerout', function () { window.clearTimeout(AHEAD.timer); });
  box.addEventListener('pointerdown', function (e) {
    var at = aheadAt(e);
    if (at) slotAhead(at.slot, at.item);
  });
}
//: How long the pointer rests on a tile before what it opens is read ahead.
var AHEAD_REST_MS = 60;
//: The most chats in Active read ahead once the page is idle, and how far apart.
var AHEAD_WARM = 12;
var AHEAD_WARM_GAP_MS = 250;
//: The most task pages read ahead once the page is idle.
var AHEAD_PAGES = 6;

/* Once Active has come and the page is idle, the chat each slot opens is read ahead, one at a time,
   so the first press on any of them is as quick as the second. Once a page, at a desk, where the bar
   stands: a phone reads ahead only what is pressed. */
function aheadWarm() {
  if (AHEAD.warmed || !deskBar() || !CHATS || !CHATS.active) return;
  AHEAD.warmed = true;
  var ids = [], pages = [];
  ROOM.slots.forEach(function (slot) {
    var pick = slotPick(slot);
    if (!pick) return;
    if (pick.kind === 'chat' && ids.indexOf(pick.ref) < 0) ids.push(pick.ref);
    var folder = '';
    if (pick.kind === 'task') {
      var row = taskRow(pick.ref);
      folder = String((row ? row.folder : /** @type {any} */ (pick).folder) || '');
    } else if (pick.kind === 'chat') {
      var chat = chatById(pick.ref) || quickRow(pick.ref);
      folder = chat && chat.task ? String(chat.task) : '';
    }
    folder = folder.replace(/^\/+|\/+$/g, '');
    if (folder && pages.indexOf(folder) < 0) pages.push(folder);
  });
  ids = ids.slice(0, AHEAD_WARM);
  // The tasks' pages after the chats, each in the server's quiet lane: a big task's page is a third of a
  // second of the server's work, and whatever the person does meanwhile goes first.
  pages = pages.slice(0, AHEAD_PAGES);
  var next = function () {
    var id = ids.shift();
    if (id) quickGlance(id);
    else {
      var folder = pages.shift();
      if (!folder) return;
      pageAhead(taskUrl(folder), true);
    }
    window.setTimeout(next, AHEAD_WARM_GAP_MS);
  };
  var idle = /** @type {any} */ (window).requestIdleCallback;
  if (typeof idle === 'function') idle(next, { timeout: 3000 }); else window.setTimeout(next, 1500);
}

/* ------------------------------------------------------------ putting something in */

/** What this tab has open, to be put in, with its title. */
function onScreen() {
  var here = openHere();
  if (!here) return null;
  if (here.kind === 'run') {
    var rec = taskRecs[here.ref];
    return { kind: 'run', ref: here.ref, title: rec ? (rec.title || '') : '' };
  }
  if (here.kind === 'space') {
    var head = $('liveTitle');
    return { kind: 'space', ref: here.ref, title: head ? (head.textContent || '').trim() : '' };
  }
  if (here.kind === 'task') {
    var row = here.ref ? taskRow(here.ref) : taskAtFolder(here.folder);
    return { kind: 'task', ref: here.ref, folder: here.folder, title: row ? taskTitle(row) : '' };
  }
  var chat = CHATS ? chatById(here.ref) : null;
  return { kind: 'chat', ref: here.ref, title: chat ? threadName(chat) : '' };
}

/** The emoji a title starts with, or ''. */
function leadingEmoji(text) {
  var s = String(text || '').trim();
  if (!s) return '';
  var first = '';
  try {
    var seg = new Intl.Segmenter(undefined, { granularity: 'grapheme' });
    var it = seg.segment(s)[Symbol.iterator]().next();
    first = it.value ? it.value.segment : '';
  } catch (err) { first = Array.from(s)[0] || ''; }
  return /\p{Extended_Pictographic}/u.test(first) ? first : '';
}

/* A new slot's colour, already picked when the box opens so Add works at once (the owner, 15
   December 2026: "When I add something to active, can you make sure a random color is already
   selected for me?"): a random one of those no slot has yet, so neighbours differ; with every
   colour taken, a random one of the least used, never the newest slot's own. */
function freeColour() {
  /** @type {Record<string, number>} */
  var count = {};
  COLOURS.forEach(function (c) { count[c] = 0; });
  ROOM.slots.forEach(function (s) { if (s.colour in count) count[s.colour]++; });
  var least = Math.min.apply(null, COLOURS.map(function (c) { return count[c]; }));
  var last = ROOM.slots.length ? ROOM.slots[ROOM.slots.length - 1].colour : '';
  var pool = COLOURS.filter(function (c) { return count[c] === least; });
  if (pool.length > 1) pool = pool.filter(function (c) { return c !== last; });
  return pool[Math.floor(Math.random() * pool.length)];
}

/** A task's slot starts with the task's own icon when it is an emoji, else a clipboard. */
function taskEmoji(what) {
  return leadingEmoji(what.emoji) || leadingEmoji(what.title) || '📋';
}

function slotHolding(kind, ref) {
  for (var i = 0; i < ROOM.slots.length; i++) {
    var items = ROOM.slots[i].items || [];
    for (var j = 0; j < items.length; j++) if (items[j].kind === kind && items[j].ref === ref) return ROOM.slots[i];
  }
  return null;
}

/** @type {{what: {kind: string, ref: string, title: string, folder?: string, emoji?: string}|null, colour: string, back: HTMLElement|null, said: string}} */
var PUT = { what: null, colour: 'blue', back: null, said: '' };

/* The emoji of the box, kept on its button, which opens Rouh's own emoji picker. */
function emojiOf(id) { return ($(id) && $(id).getAttribute('data-emoji')) || ''; }
function emojiSet(id, emoji) {
  var b = $(id);
  if (!b) return;
  b.setAttribute('data-emoji', emoji);
  b.textContent = emoji;
  b.setAttribute('aria-label', 'Emoji ' + emoji + ', pick another');
}

/** The Put in box, for one chat, run or task not in Active yet. One that is in a group already opens that
    group's own edit box instead, so saving can never make a second group (Petar, 30 December 2026: "editing
    stuff doesn't edit it, it creates another one").
    @param {{kind: string, ref: string, title: string, folder?: string, emoji?: string}|null} what
    @param {boolean} [apart] a group of its own for it, asked for by name in that box */
function putOpen(what, apart) {
  var box = /** @type {HTMLDialogElement|null} */ ($('crPut'));
  if (!box) return;
  if (!what) { toast('Open a chat, a run or a task first, then put it in.'); return; }
  // A task from its own page comes by its folder: its id, when the page has the task, says which
  // slot holds it already.
  if (what.kind === 'task' && !what.ref && what.folder) {
    var known = taskAtFolder(what.folder);
    if (known) what.ref = String(known.id);
  }
  var holder = what.ref ? slotHolding(what.kind, what.ref) : null;
  if (holder && !apart) { editOpen(holder, what); return; }
  PUT.what = what;
  PUT.back = /** @type {HTMLElement|null} */ (document.activeElement);
  var title = what.title || kindName(what.kind);
  $('crPutTitle').textContent = holder ? 'New group' : 'Add to Active';
  $('crPutGo').textContent = holder ? 'Make group' : 'Add';
  // The slots already in the room come first, one press each: "We need the ability to add to a
  // previous tab that is already open."
  var into = $('crPutInto');
  into.textContent = '';
  $('crPutIntoWrap').hidden = !ROOM.slots.length || !!holder;
  ROOM.slots.forEach(function (s) { into.appendChild(intoButton(s, 'Add to', function () { putGo(s.id); })); });
  $('crPutNote').textContent = holder ? bareTitle(title) + ' leaves '
    + (holder.word || slotNow(holder).title) + '.' : '';
  $('crPutNote').hidden = !holder;
  // An emoji suggested up front: its own, else one for what it is.
  emojiSet('crPutEmoji', leadingEmoji(title) || (what.kind === 'run' ? '⚙️' : what.kind === 'task' ? taskEmoji(what) : what.kind === 'space' ? '🤝' : '💬'));
  var word = /** @type {HTMLInputElement} */ ($('crPutWord'));
  word.value = '';
  // A task's number, "232-01", is the word it is said by; else the start of its name. Left empty,
  // the slot takes this very suggestion as its title.
  word.placeholder = suggestWord(what.kind, title);
  PUT.colour = freeColour();
  // Said as picked for them until they pick one themselves.
  $('crPutColourHint').hidden = false;
  drawSwatches($('crPutColours'), PUT.colour, function (c) {
    PUT.colour = c; $('crPutColourHint').hidden = true;
  });
  $('crPutError').textContent = '';
  box.showModal();
  $('crPutIntoHead').textContent = 'Add to group' + intoMore(into, ROOM.slots.length);
  // On a phone the word field takes the keyboard only when pressed, so the whole box is in sight.
  if (window.innerWidth >= 900) word.focus();
  else $('crPutEmoji').focus();
}

/** What a thing with no title is called. @param {string} kind */
function kindName(kind) {
  return kind === 'chat' ? 'This chat' : kind === 'task' ? 'This task' : kind === 'space' ? 'This live space' : 'This run';
}

/** One group to press in a list of groups. @param {any} s @param {string} verb @param {() => void} go */
function intoButton(s, verb, go) {
  var name = s.word || slotNow(s).title;
  var b = el('button', 'crr-into');
  b.type = 'button';
  b.setAttribute('data-slot', String(s.id));
  b.setAttribute('aria-label', verb + ' ' + (s.emoji || '') + ' ' + name);
  b.appendChild(tile(s, 'small'));
  b.appendChild(el('span', 'crr-into-name', name));
  b.addEventListener('click', go);
  return b;
}

/** A list of groups longer than its room fades at its foot; the words its heading then adds.
    @param {HTMLElement} into @param {number} count */
function intoMore(into, count) {
  var more = into.scrollHeight > into.clientHeight + 1;
  into.classList.toggle('more', more);
  return more ? ' · all ' + count + ', scroll for more' : '';
}

function drawSwatches(host, picked, onPick) {
  host.textContent = '';
  var named = $(host.id.replace('Colours', 'ColourName'));
  if (named) named.textContent = COLOUR_NAMES[picked] || '';
  COLOURS.forEach(function (c) {
    var lab = el('label', 'crr-swatch');
    var input = /** @type {HTMLInputElement} */ (el('input'));
    input.type = 'radio';
    input.name = host.id + 'Colour';
    input.value = c;
    input.checked = c === picked;
    input.addEventListener('change', function () {
      if (!input.checked) return;
      if (named) named.textContent = COLOUR_NAMES[c];
      onPick(c);
    });
    lab.appendChild(input);
    var chip = el('span', 'crr-chip');
    chip.setAttribute('data-colour', c);
    lab.appendChild(chip);
    lab.appendChild(el('span', 'sr-only', COLOUR_NAMES[c]));
    lab.title = COLOUR_NAMES[c];
    host.appendChild(lab);
  });
}

/* The emoji button opens the picker a chat's icon opens (`RouhTaskIcon.pick`, taskicon.js):
   search over every emoji and the words each is found by. @param {string} id */
function emojiPick(id) {
  var b = $(id), picker = /** @type {any} */ (window).RouhTaskIcon;
  if (!b || !picker) return;
  picker.pick(b, {
    label: 'Emoji of the slot',
    pick: function (/** @type {string} */ emoji, /** @type {(words?: string) => void} */ done) {
      emoji = String(emoji || '').replace(/\s+/g, '');
      if (!emoji) { done('Pick an emoji.'); return; }
      emojiSet(id, emoji);
      done();
    }
  });
}

function putClose() {
  var box = /** @type {HTMLDialogElement|null} */ ($('crPut'));
  if (box && box.open) box.close();
  if (PUT.back && PUT.back.focus && document.contains(PUT.back)) PUT.back.focus();
}

/** @param {number} [into] a slot to add it to, else a new slot */
function putGo(into) {
  var what = PUT.what;
  if (!what) return;
  var body = { do: 'put', kind: what.kind, ref: what.ref, title: what.title };
  // A task from its own page is named by its folder, which the server reads its id from.
  if (what.kind === 'task' && what.folder) body.folder = what.folder;
  if (into) body.slot = into;
  else {
    body.emoji = emojiOf('crPutEmoji');
    var typed = /** @type {HTMLInputElement} */ ($('crPutWord'));
    body.word = typed.value.trim() || typed.placeholder;
    body.colour = PUT.colour;
  }
  // The press shows itself at once, inside the button that was pressed: its words become a turning
  // ring and "Adding...", and nothing in the box can be pressed again until the answer is in (the
  // owner, 13 December 2026: "The loading circle is broken and terrible ... Gotta do a better job
  // of user experience once I click/tap the button").
  var pressed = into ? /** @type {HTMLElement|null} */ (document.querySelector('#crPutInto [data-slot="' + into + '"]'))
                     : $('crPutGo');
  var again = going($('crPutForm'), pressed, into ? '' : $('crPutTitle').textContent === 'New group' ? 'Making\u2026' : 'Adding\u2026');
  $('crPutError').textContent = '';
  post(body).then(function () {
    again();
    putClose();
    // No toast after it: the one that said "Added to Active ... Show Active" sat over the message box
    // and the phone's keyboard, and the owner asked for it gone (19 December 2026, "Remove this
    // popup."). What was put in already says so where it was pressed: its button turns to In Active.
  }).catch(function (err) { again(); $('crPutError').textContent = err.message; });
}

/**
 * A box waits on its answer: the pressed button shows a turning ring inside it (with `words` in
 * place of its own when given), and every button and field of the box is held until it is undone.
 * Gives back what puts it all back.
 * @param {HTMLElement|null} box @param {HTMLElement|null} pressed @param {string} words
 */
function going(box, pressed, words) {
  /** @type {Array<HTMLButtonElement|HTMLInputElement>} */
  var held = [];
  if (box) box.querySelectorAll('button, input').forEach(function (n) {
    var c = /** @type {HTMLButtonElement} */ (n);
    if (!c.disabled) { c.disabled = true; held.push(c); }
  });
  if (box) box.setAttribute('aria-busy', 'true');
  /** @type {Node[]} */
  var kept = [];
  if (pressed) {
    pressed.classList.add('btn-going');
    if (words) {
      kept = Array.prototype.slice.call(pressed.childNodes);
      pressed.textContent = '';
      pressed.appendChild(el('span', 'btn-going-ring'));
      pressed.appendChild(el('span', 'btn-going-words', words));
    } else pressed.appendChild(el('span', 'btn-going-ring btn-going-end'));
  }
  return function () {
    held.forEach(function (c) { c.disabled = false; });
    if (box) box.removeAttribute('aria-busy');
    if (!pressed) return;
    pressed.classList.remove('btn-going');
    if (words) {
      pressed.textContent = '';
      kept.forEach(function (n) { pressed.appendChild(n); });
    } else {
      var ring = pressed.querySelector(':scope > .btn-going-end');
      if (ring) ring.remove();
    }
  };
}

/* ------------------------------------------------------------ a slot's menu */

/** @param {any} slot @param {HTMLElement} anchor @param {any} [thing] one thing in the slot */
/** @param {any} slot @param {HTMLElement} anchor @param {any} [thing] one thing in it @param {boolean} [list] the runs
    of that chat that are not among its rows, each to be put back, in place of what can be done */
function menuOpen(slot, anchor, thing, list) {
  var menu = $('crMenu');
  if (!menu || !slot) return;
  ROOM.menuFor = slot.id;
  ROOM.menuItem = thing ? thing.id : 0;
  menu.textContent = '';
  menu.classList.toggle('crr-off', !!list);
  // Each with its icon, as on every other menu of three dots (`menu.js`): Petar, 13 December
  // 2026, "I would love it if there were icons in the context menu".
  function item(label, act, icon, danger) {
    var b = el('button', 'menu-item' + (danger ? ' danger' : ''), label);
    b.type = 'button';
    b.setAttribute('role', 'menuitem');
    b.setAttribute('data-act', act);
    if (icon) b.setAttribute('data-icon', icon);
    menu.appendChild(b);
    return b;
  }
  /** The way back for the runs of a chat that are not among its rows. @param {{kind: string, ref: string}} it */
  function offItem(it) {
    var n = CLEAR && it.kind === 'chat' ? chatRuns(it.ref).off.length : 0;
    if (n) item('Jobs taken out (' + n + ')', 'offlist', 'history');
  }
  if (list) {
    var chat = thing || slot.items[0];
    menu.appendChild(el('p', 'crr-off-head', 'Press a job to put it back'));
    chatRuns(chat.ref).off.reverse().slice(0, OFF_MOST).forEach(function (r) {
      var rec = taskRecs[r.id], b = item('', 'offback', ''), text = el('span', 'crr-run-text', bareTitle(rec.title || 'A run'));
      b.setAttribute('data-run', r.id);
      b.appendChild(text);
      text.appendChild(el('span', 'crr-run-said', rec.outdated || lineOf(runLineNow(r)).said + (r.stop ? ' ' + when(r.stop / 1000) : '')));
    });
  } else if (thing) {
    // One thing in the slot, from its own dots under the slot's chevron.
    item('Take out of this group', 'remove', 'takeout');
    item('Move to another group', 'moveitem', 'move');
    offItem(thing);
  } else {
    // Petar, 13 December 2026: "Edit", and no "Take out ..." for each thing here: they are under
    // the slot's chevron, each with its own dots.
    // No Move up or Move down: Petar, 13 December 2026, "Remove "move up and down" those are
    // draggable" - a slot is moved by dragging it, or by keyboard on its row.
    item('Rename or edit', 'edit', 'edit');
    if ((slot.items || []).length === 1) offItem(slot.items[0]);
    menu.appendChild(el('hr', 'menu-rule'));
    item('Done', 'done', 'done');
    item('Drop', 'dropped', 'dropped', true);
    // Where Move up and Move down were: how a slot moves now (trial 1438: "no drag handle and
    // no 'move to top'").
    // On the bar a slot is dragged by its tile; the menu's foot line speaks of the list's rows.
    var fromBar = !!$('crRoomStrip') && /** @type {HTMLElement} */ ($('crRoomStrip')).contains(anchor);
    {
      var how = el('p', 'menu-foot', fromBar ? 'To move it, drag the tile up or down.' : 'To move it, drag the row up or down.');
      how.setAttribute('role', 'none');
      menu.appendChild(how);
    }
  }
  if (window.RouhMenu) window.RouhMenu.dress(menu);
  menu.hidden = false;
  var r = anchor.getBoundingClientRect();
  var w = menu.offsetWidth, h = menu.offsetHeight;
  var left = Math.min(r.left, window.innerWidth - w - 8);
  var top = r.bottom + 4 + h > window.innerHeight - 8 ? Math.max(8 + topEdge(), r.top - h - 4) : r.bottom + 4;
  var bar = $('crRoomStrip');
  if (bar && bar.contains(anchor) && !anchor.closest('.crr-spop')) {
    // From the bar: beside it, level with the ⋯, and upwards near the foot of the window.
    left = bar.getBoundingClientRect().right + 6;
    top = r.top + h > window.innerHeight - 8 ? Math.max(8 + topEdge(), r.bottom - h) : r.top;
    cardHide();
  }
  menu.style.left = Math.max(8, left) + 'px';
  menu.style.top = top + 'px';
  anchor.setAttribute('aria-expanded', 'true');
  ROOM.menuAnchor = anchor;
  var first = /** @type {HTMLElement|null} */ (menu.querySelector('.menu-item'));
  if (first) first.focus();
}

function menuClose(refocus) {
  var menu = $('crMenu');
  if (!menu || menu.hidden) return;
  menu.hidden = true;
  if (ROOM.menuAnchor) {
    ROOM.menuAnchor.setAttribute('aria-expanded', 'false');
    if (refocus && document.contains(ROOM.menuAnchor)) ROOM.menuAnchor.focus();
  }
  ROOM.menuAnchor = null;
}

function menuAct(act, itemId, run) {
  var slot = slotById(ROOM.menuFor);
  var thingId = ROOM.menuItem;
  if (act === 'offlist' && slot && ROOM.menuAnchor) {
    menuOpen(slot, ROOM.menuAnchor, (slot.items || []).filter(function (it) { return it.id === thingId; })[0], true);
    return;
  }
  menuClose(false);
  if (!slot) return;
  if (act === 'edit') { editOpen(slot); return; }
  if (act === 'offback' && run) { runHand(run, 'back'); return; }
  var thing = (slot.items || []).filter(function (it) { return it.id === thingId; })[0];
  if (act === 'remove' && thing) { takeOutOne(slot, thing); return; }
  if (act === 'moveitem' && thing) {
    // The group's own box, with the groups it can move to already open.
    editOpen(slot, thingOf(thing));
    editMoveShow(true);
    return;
  }
  if (act === 'done' || act === 'dropped') takeOut(slot, act);
}

/** One run of a chat out of its rows with its ×, or back among them, on the screen at once. It goes on working, and
    stays in its chat and in the list of runs. @param {string} id @param {string} to out or back */
function runHand(id, to) {
  var rec = taskRecs[id];
  if (!rec) return;
  var was = rec.by_hand || '', title = bareTitle(rec.title || 'A run');
  function set(/** @type {string} */ word) {
    rec.by_hand = word;
    ROOM.sig = '';
    draw();
    return post({ do: 'run', run: id, to: word }).catch(function (err) { rec.by_hand = was; ROOM.sig = ''; draw(); toast(err.message); throw err; });
  }
  set(to).then(function () {
    // Back in its rows it has its × again, so only taking out needs an Undo; and the note says the way back for
    // whoever is slower than the note (trial 4714: "nothing here says where it went or how to get it back").
    if (to === 'back') { toast(title + ' is back.'); return; }
    toast(title + ' is out. To bring it back later: the three dots, then Jobs taken out.', function () {
      set(was).then(function () { toast(title + ' is back.'); }, function () {});
    });
  }, function () {});
}

/* One thing out of a slot: it leaves the Control room, and the toast says so, with Undo, which
   puts it back in the same slot (trial 1417: "unsure where the item went, and there's no undo"). */
function takeOutOne(slot, it) {
  var name = slot.word || slotNow(slot).title;
  var title = itemNow(it).title;
  post({ do: 'remove', item: it.id }).then(function () {
    toast('Taken out of ' + name + '. ' + bareTitle(title) + ' is no longer active.', function () {
      post({ do: 'put', kind: it.kind, ref: it.ref, title: it.title || title, slot: slot.id })
        .then(function () { toast('Back in ' + name + '.'); })
        .catch(function (err) { toast(err.message); });
    });
  }).catch(function (err) { toast(err.message); });
}

function takeOut(slot, how) {
  var name = slot.word || slotNow(slot).title;
  var at = ROOM.slots.indexOf(slot);
  post({ do: 'out', slot: slot.id, how: how }).then(function () {
    toast((how === 'done' ? 'Done: ' : 'Dropped: ') + name + '. It is in History.', function () {
      // Undo puts it back where it was, not at the bottom.
      post({ do: 'back', slot: slot.id, at: at }).then(function () { toast('Back in Active.'); })
        .catch(function (err) { toast(err.message); });
    });
  }).catch(function (err) { toast(err.message); });
}

function move(slot, by) {
  var ids = ROOM.slots.map(function (s) { return s.id; });
  var at = ids.indexOf(slot.id), to = at + by;
  if (at < 0 || to < 0 || to >= ids.length) return;
  ids.splice(at, 1);
  ids.splice(to, 0, slot.id);
  reorder(ids, slot.id);
}

function reorder(ids, focus) {
  // Moved on the screen at once; the server's answer comes back as the same order.
  var by = {};
  ROOM.slots.forEach(function (s) { by[s.id] = s; });
  ROOM.slots = ids.map(function (id) { return by[id]; }).filter(Boolean);
  ROOM.sig = '';
  draw();
  if (focus) {
    var b = document.querySelector(stripOn() ? '#crRoomStrip [data-id="' + focus + '"] .crr-stile'
      : '#crRoomSlots [data-id="' + focus + '"] .crr-open');
    if (b) /** @type {HTMLElement} */ (b).focus();
  }
  post({ do: 'order', ids: ids }).catch(function (err) { toast(err.message); });
}

/** A thing in a slot, as the boxes take it. @param {any} it */
function thingOf(it) { return { kind: it.kind, ref: it.ref, title: itemNow(it).title, folder: it.folder || '' }; }

/* The one box that edits a group: its emoji, colour and name, with Done, Drop and Move to. It is what the
   blue button on a chat, run or task in Active opens, and what Rename or edit in the group's menu opens.
   Petar, 30 December 2026: "Should be edit by default and two buttons for done and drop. And maybe change
   should include 'move to…'". No preview, here or in Put in: the same day, "Also remove the preview". */
/** @type {{slot: number, colour: string, what: {kind: string, ref: string, title: string, folder?: string}|null, back: HTMLElement|null}} */
var EDIT = { slot: 0, colour: 'blue', what: null, back: null };

/** @param {any} slot @param {{kind: string, ref: string, title: string, folder?: string}} [what] the one thing in
    it this was opened from, which Move to moves; from the group's own menu, the only thing in it, if it has one */
function editOpen(slot, what) {
  var box = /** @type {HTMLDialogElement|null} */ ($('crEdit'));
  if (!box) return;
  var items = slot.items || [], alone = items.length <= 1;
  EDIT.slot = slot.id;
  EDIT.colour = slot.colour;
  EDIT.what = what || (items.length === 1 ? thingOf(items[0]) : null);
  EDIT.back = what ? /** @type {HTMLElement|null} */ (document.activeElement) : null;
  emojiSet('crEditEmoji', slot.emoji);
  var word = /** @type {HTMLInputElement} */ ($('crEditWord'));
  word.value = slot.word || '';
  // A group without a name of its own goes by what is in it.
  word.placeholder = slot.word ? '' : slotNow(slot).title;
  drawSwatches($('crEditColours'), slot.colour, function (c) { EDIT.colour = c; });
  // Done and Drop are the whole group's, so with several things in it they say how many go. Never a bare
  // Done beside Save: it read as "done editing" (trial 4665, which could not tell what Move to moves either).
  $('crEditDone').textContent = alone ? 'Mark done' : 'All ' + items.length + ' done';
  $('crEditDrop').textContent = alone ? 'Drop' : 'Drop all ' + items.length;
  if (EDIT.what) $('crEditMoveBtn').textContent = 'Move ' + kindName(EDIT.what.kind).replace(/^This (live )?/, '') + ' to…';
  editInto(slot, alone);
  editMoveShow(false);
  $('crEditError').textContent = '';
  box.showModal();
  // On a phone nothing is pressed or typed in until they choose to, so no field is ringed as if it were.
  if (window.innerWidth >= 900) word.focus(); else $('crEditTitle').focus();
}

/** The places the thing can move to: every other group, a new one, or out of Active. The last two only when it
    shares its group: alone, a new group is the one it has, and out of Active is Done or Drop.
    @param {any} slot @param {boolean} alone */
function editInto(slot, alone) {
  var into = $('crEditInto');
  // In the box's foot, always in sight, rather than at the end of a long list.
  var others = $('crEditOthers');
  into.textContent = '';
  others.textContent = '';
  var what = EDIT.what;
  if (what) {
    ROOM.slots.forEach(function (s) {
      if (s.id !== slot.id) into.appendChild(intoButton(s, 'Move to', function () { editMove(s.id); }));
    });
    if (!alone) {
      var other = function (/** @type {string} */ id, /** @type {string} */ words, /** @type {() => void} */ go) {
        var b = el('button', 'crr-into crr-into-plain', words);
        b.type = 'button';
        b.id = id;
        b.addEventListener('click', go);
        others.appendChild(b);
      };
      other('crEditNew', 'New group', function () {
        editKept($('crEditNew')).then(function (ok) { if (ok) { editClose(); putOpen(what, true); } });
      });
      other('crEditOut', 'Out of Active', function () {
        var it = (slot.items || []).filter(function (x) { return x.kind === what.kind && x.ref === what.ref; })[0];
        if (it) editKept($('crEditOut')).then(function (ok) { if (ok) { editClose(); takeOutOne(slot, it); } });
      });
    }
  }
  $('crEditMoveBtn').hidden = !into.childNodes.length && !others.childNodes.length;
}

/** Move to has the box to itself: the groups in place of the fields, and Back. A list scrolling inside a box that
    scrolls hid the groups at its end (trial 4673), and there can be thirty of them. @param {boolean} open */
function editMoveShow(open) {
  open = open && !!EDIT.what && !$('crEditMoveBtn').hidden;
  $('crEditForm').classList.toggle('is-moving', open);
  $('crEditTitle').textContent = open && EDIT.what
    ? 'Move ' + bareTitle(EDIT.what.title || kindName(EDIT.what.kind)) + ' to' : 'Edit group';
  $('crEditCancel').textContent = open ? 'Back' : 'Cancel';
  $('crEdit').scrollTop = 0;
}

/** Cancel, or Back from the groups to the fields. */
function editBack() {
  if (!$('crEditForm').classList.contains('is-moving')) { editClose(); return; }
  editMoveShow(false);
  $('crEditMoveBtn').focus();
}

function editClose() {
  /** @type {HTMLDialogElement} */ ($('crEdit')).close();
  var b = EDIT.back && document.contains(EDIT.back) ? EDIT.back
    : /** @type {HTMLElement|null} */ (document.querySelector('#crRoomSlots [data-id="' + EDIT.slot + '"] .crr-dots'));
  if (b) b.focus();
}

/** What the box now says, kept on the group. Every way out of the box but Cancel goes through it, so a new
    name typed before Done or Move to is not lost. True once it is kept; else the box says why it is not.
    @param {HTMLElement|null} pressed @param {string} [words] */
function editKept(pressed, words) {
  var slot = slotById(EDIT.slot);
  var emoji = emojiOf('crEditEmoji'), word = /** @type {HTMLInputElement} */ ($('crEditWord')).value.trim();
  $('crEditError').textContent = '';
  if (slot && slot.emoji === emoji && (slot.word || '') === word && slot.colour === EDIT.colour) return Promise.resolve(true);
  var again = going($('crEditForm'), pressed, words || '');
  return post({ do: 'edit', slot: EDIT.slot, emoji: emoji, word: word, colour: EDIT.colour })
    .then(function () { again(); return true; })
    .catch(function (err) { again(); $('crEditError').textContent = err.message; return false; });
}

function editGo() {
  editKept($('crEditGo'), 'Saving\u2026').then(function (ok) { if (ok) editClose(); });
}

/** @param {string} how done or dropped */
function editOut(how) {
  editKept($(how === 'done' ? 'crEditDone' : 'crEditDrop')).then(function (ok) {
    var slot = slotById(EDIT.slot);
    if (!ok) return;
    editClose();
    if (slot) takeOut(slot, how);
  });
}

/** @param {number} into the group it moves to */
function editMove(into) {
  var what = EDIT.what;
  var pressed = /** @type {HTMLElement|null} */ (document.querySelector('#crEditInto [data-slot="' + into + '"]'));
  if (!what) return;
  var body = { do: 'put', kind: what.kind, ref: what.ref, title: what.title, slot: into };
  if (what.kind === 'task' && what.folder) body.folder = what.folder;
  editKept(pressed).then(function (ok) {
    if (!ok) return;
    var again = going($('crEditForm'), pressed, '');
    var from = EDIT.slot, to = slotById(into), name = to ? to.word || slotNow(to).title : '';
    post(body).then(function () {
      again();
      editClose();
      // One press moves it, so the note says where it went and takes it back (trial 4668).
      toast(bareTitle(what.title || kindName(what.kind)) + ' is in ' + name + ' now.', function () {
        post(Object.assign({}, body, { slot: from })).then(function () { toast('Moved back.'); })
          .catch(function (err) { toast(err.message); });
      });
    }).catch(function (err) { again(); $('crEditError').textContent = err.message; });
  });
}

/* ------------------------------------------------------------ the toast, with Undo */

/** @param {string} text @param {() => void} [undo] @param {string} [label] a press other than Undo, such as Show Active */
function toast(text, undo, label) {
  var t = $('crToast');
  if (!t) return;
  clearTimeout(ROOM.toastTimer);
  t.textContent = '';
  t.appendChild(el('span', 'crr-toast-words', text));
  if (undo) {
    var b = el('button', label ? 'crr-undo crr-show' : 'crr-undo', label || 'Undo');
    b.type = 'button';
    b.addEventListener('click', function () { clearTimeout(ROOM.toastTimer); t.hidden = true; undo(); });
    t.appendChild(b);
  }
  t.hidden = false;
  ROOM.toastTimer = window.setTimeout(function () { t.hidden = true; }, undo ? UNDO_MS : 4000);
}

/* ------------------------------------------------------------ History, drawn into /control */

function when(t) {
  var d = new Date(t * 1000), now = new Date();
  var days = Math.floor((new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
    - new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()) / 86400000);
  if (days <= 0) return 'today';
  if (days === 1) return 'yesterday';
  return d.getDate() + ' ' + MONTHS[d.getMonth()] + (d.getFullYear() !== now.getFullYear() ? ' ' + d.getFullYear() : '');
}

var HIST = { q: '', show: 'all' };

/** History: every slot, in the room now and taken out, newest first. @param {HTMLElement} host */
function drawHistory(host) {
  host.textContent = '';
  var wrap = el('div', 'crh');
  var inRoom = ROOM.slots.length, out = ROOM.history.length;
  var head = el('p', 'crh-head', inRoom + ' active, ' + out + ' taken out');
  wrap.appendChild(head);
  var tools = el('div', 'crh-tools');
  var lab = el('label', 'crh-search');
  lab.appendChild(el('span', 'sr-only', 'Search History'));
  var q = /** @type {HTMLInputElement} */ (el('input'));
  q.type = 'search';
  q.placeholder = 'Search words, emoji, chats, runs and tasks';
  q.value = HIST.q;
  lab.appendChild(q);
  tools.appendChild(lab);
  var seg = el('div', 'crh-seg');
  seg.setAttribute('role', 'group');
  seg.setAttribute('aria-label', 'Show');
  [['all', 'All'], ['room', 'In the room'], ['done', 'Done'], ['dropped', 'Dropped']].forEach(function (p) {
    var b = el('button', 'crh-segb', p[1]);
    b.type = 'button';
    b.setAttribute('aria-pressed', String(HIST.show === p[0]));
    b.addEventListener('click', function () { HIST.show = p[0]; drawHistory(host); });
    seg.appendChild(b);
  });
  tools.appendChild(seg);
  wrap.appendChild(tools);
  var list = el('ul', 'crh-list');
  wrap.appendChild(list);
  function fill() {
    list.textContent = '';
    var needle = HIST.q.trim().toLowerCase();
    var rows = ROOM.slots.map(function (s) { return { s: s, room: true }; })
      .concat(ROOM.history.map(function (s) { return { s: s, room: false }; }));
    rows = rows.filter(function (r) {
      if (HIST.show === 'room' && !r.room) return false;
      if ((HIST.show === 'done' || HIST.show === 'dropped') && r.s.how !== HIST.show) return false;
      if (!needle) return true;
      var text = [r.s.emoji, r.s.word].concat((r.s.items || []).map(function (it) { return itemNow(it).title; })).join(' ').toLowerCase();
      return text.indexOf(needle) >= 0;
    });
    if (!rows.length) {
      // With groups to find, the next step rather than a closed door (`rouh/first_settled.py`, history_empty_next).
      var settledB = /** @type {any} */ (window).RouhSettledB;
      if (inRoom + out > 0 && settledB && settledB.historyNone(list, HIST, function () {
        HIST.show = 'all'; HIST.q = ''; drawHistory(host);
      })) return;
      list.appendChild(el('li', 'crh-none', inRoom + out === 0
        ? 'Nothing yet. Make a chat or task active from its own page or its ⋯ menu. Or Option D.'
        : 'Nothing matches.'));
      return;
    }
    rows.forEach(function (r) {
      var s = r.s, now = slotNow(s);
      var li = el('li', 'crh-row');
      li.appendChild(tile(s));
      var words = el('div', 'crh-words');
      words.appendChild(el('span', 'crh-name', s.word || now.title));
      words.appendChild(el('span', 'crh-items', now.items.map(function (x) { return x.now.title; }).join(' · ')));
      li.appendChild(words);
      var tag = el('span', 'crh-tag', r.room ? 'In the room' : (s.how === 'done' ? 'Done ' : 'Dropped ') + when(s.taken_out_at));
      tag.setAttribute('data-how', r.room ? 'room' : s.how);
      li.appendChild(tag);
      var acts = el('span', 'crh-acts');
      var open = el('button', 'ctl small', 'Open');
      open.type = 'button';
      open.addEventListener('click', function () {
        var pick = (s.items || []).slice().sort(function (a, b) { return (b.opened_at || 0) - (a.opened_at || 0); })[0];
        if (pick) goToAddress(itemNow(pick).address);
      });
      acts.appendChild(open);
      if (!r.room) {
        var back = el('button', 'ctl small', 'Put back');
        back.type = 'button';
        back.addEventListener('click', function () {
          post({ do: 'back', slot: s.id }).then(function () { toast('Back in Active.'); })
            .catch(function (err) { toast(err.message); });
        });
        acts.appendChild(back);
      }
      li.appendChild(acts);
      list.appendChild(li);
    });
  }
  q.addEventListener('input', function () { HIST.q = q.value; fill(); });
  fill();
  host.appendChild(wrap);
}

/* ------------------------------------------------------------ wiring */

/** Opens the menu at Active, its slots at the top and the first in focus. */
function showActive() {
  if (deskBar()) {
    // On a desk Active is the bar, not a group of the menu (`menuCopy`): shut the menu and go there.
    sidebarDone();
    window.setTimeout(function () {
      var at = /** @type {HTMLElement|null} */ (document.querySelector('#crRoomStrip .crr-sslot.here .crr-stile, #crRoomStrip .crr-stile'));
      if (at) at.focus();
    }, 60);
    return;
  }
  sbSet(true);
  navGroupShow('control', true);
  var body = /** @type {HTMLElement|null} */ (document.querySelector('.sb-body'));
  if (body) window.setTimeout(function () { body.scrollTop = 0; }, 30);
  var first = /** @type {HTMLElement|null} */ (document.querySelector('#crRoomSlots .crr-open'));
  if (first) window.setTimeout(function () { first.focus(); }, 60);
}

function slotOf(node) {
  var li = node && node.closest ? node.closest('[data-id]') : null;
  return li ? slotById(Number(li.getAttribute('data-id'))) : null;
}

(function wire() {
  var list = $('crRoomSlots'), strip = $('crRoomStrip');
  function onPress(e) {
    var t = /** @type {HTMLElement} */ (e.target);
    var act = t.closest ? t.closest('[data-act]') : null;
    if (!act) return;
    var slot = slotOf(act);
    if (!slot) return;
    var what = act.getAttribute('data-act');
    if (what === 'openrun') {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
      e.preventDefault();
      listClose();
      goToAddress(/** @type {HTMLAnchorElement} */ (act).getAttribute('href') || '');
      sidebarDone();
    }
    else if (what === 'offrun' || what === 'offsub') {
      var row = /** @type {HTMLElement} */ (act.closest('[data-run], [data-item]')), keys = !e.detail;
      var all = /** @type {HTMLElement} */ (e.currentTarget), nth = Array.prototype.indexOf.call(all.querySelectorAll('.crr-x'), act);
      if (what === 'offrun') runHand(row.getAttribute('data-run') || '', 'out');
      else {
        var gone = (slot.items || []).filter(function (it) { return String(it.id) === row.getAttribute('data-item'); })[0];
        if (gone) takeOutOne(slot, gone);
      }
      // With the keys, the next row's × is under the finger, so several go one after another.
      if (keys) window.setTimeout(function () {
        var left = /** @type {NodeListOf<HTMLElement>} */ (all.querySelectorAll('.crr-x'));
        if (left.length && !all.contains(document.activeElement)) left[Math.min(nth, left.length - 1)].focus();
      }, what === 'offrun' ? 0 : 400);
    }
    else if (what === 'open') openSlot(slot);
    else if (what === 'fold') foldToggle(slot.id);
    // A key's press is a click with no count (`detail`).
    else if (what === 'list') listToggle(slot.id, !e.detail);
    else if (what === 'opensub' || what === 'submenu') {
      var line = act.closest('.crr-sub');
      var id = line ? Number(line.getAttribute('data-item')) : 0;
      var thing = (slot.items || []).filter(function (it) { return it.id === id; })[0];
      if (!thing) return;
      if (what === 'opensub') openSlot(slot, thing);
      else if (ROOM.menuFor === slot.id && ROOM.menuItem === id && !$('crMenu').hidden) menuClose(true);
      else menuOpen(slot, /** @type {HTMLElement} */ (act), thing);
    }
    else if (what === 'menu') {
      var anchor = /** @type {HTMLElement} */ (act);
      if (ROOM.menuItem) { menuOpen(slot, anchor); return; }
      if (ROOM.menuFor === slot.id && !$('crMenu').hidden) { menuClose(true); return; }
      menuOpen(slot, anchor);
    }
  }
  if (list) {
    list.addEventListener('click', onPress);
    list.addEventListener('contextmenu', function (e) {
      var slot = slotOf(e.target);
      if (!slot) return;
      e.preventDefault();
      var li = /** @type {HTMLElement} */ (/** @type {HTMLElement} */ (e.target).closest('.crr-slot'));
      menuOpen(slot, /** @type {HTMLElement} */ (li.querySelector(':scope > .crr-dots') || li));
    });
    // Dragged to a new place; dropped on another slot, it takes that slot's place.
    list.addEventListener('dragstart', function (e) {
      var slot = slotOf(e.target);
      if (!slot) return;
      ROOM.drag = slot.id;
      if (e.dataTransfer) { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', String(slot.id)); }
      /** @type {HTMLElement} */ (e.target).classList.add('dragging');
    });
    list.addEventListener('dragover', function (e) {
      if (!ROOM.drag) return;
      e.preventDefault();
      var over = slotOf(e.target);
      Array.prototype.forEach.call(list.children, function (li) {
        li.classList.toggle('drop-over', !!over && Number(li.getAttribute('data-id')) === over.id && over.id !== ROOM.drag);
      });
    });
    list.addEventListener('drop', function (e) {
      if (!ROOM.drag) return;
      e.preventDefault();
      var over = slotOf(e.target);
      var from = ROOM.drag;
      ROOM.drag = 0;
      if (!over || over.id === from) { ROOM.sig = ''; draw(); return; }
      var ids = ROOM.slots.map(function (s) { return s.id; });
      ids.splice(ids.indexOf(from), 1);
      ids.splice(ids.indexOf(over.id) + (ROOM.slots.indexOf(over) > ROOM.slots.indexOf(/** @type {any} */ (slotById(from))) ? 1 : 0), 0, from);
      reorder(ids, from);
    });
    list.addEventListener('dragend', function () {
      ROOM.drag = 0;
      Array.prototype.forEach.call(list.children, function (li) { li.classList.remove('drop-over', 'dragging'); });
    });
    // The bar's own two arrows, each at the end it points to.
    list.before(arrowMake(list, 'up'));
    list.after(arrowMake(list, 'down'));
    list.addEventListener('scroll', menuMore, { passive: true });
    if (typeof ResizeObserver === 'function') new ResizeObserver(function () { menuMore(); }).observe(list);
  }
  aheadWire(list);
  aheadWire(strip);
  if (strip) {
    strip.addEventListener('click', onPress);
    strip.addEventListener('contextmenu', function (e) {
      var slot = slotOf(e.target);
      if (!slot) return;
      e.preventDefault();
      var sub = /** @type {HTMLElement|null} */ (/** @type {HTMLElement} */ (e.target).closest('.crr-sub'));
      var dots = /** @type {HTMLElement|null} */ (sub && sub.querySelector('.crr-dots'));
      if (sub && dots) {
        var thing = (slot.items || []).filter(function (it) { return it.id === Number(sub.getAttribute('data-item')); })[0];
        if (thing) { menuOpen(slot, dots, thing); return; }
      }
      menuOpen(slot, /** @type {HTMLElement} */ (strip.querySelector('.crr-sslot[data-id="' + slot.id + '"] .crr-sdots')));
    });
    // The name and status the moment the pointer or the keyboard reaches a tile, never after a wait.
    var cardFor = function (/** @type {Event} */ e) {
      var t = /** @type {HTMLElement} */ (e.target);
      return /** @type {HTMLElement|null} */ (t && t.closest ? t.closest('.crr-stile') : null);
    };
    strip.addEventListener('pointerover', function (e) {
      var t = cardFor(e);
      if (t && t !== CARD.at && $('crMenu').hidden) cardShow(t);
    });
    strip.addEventListener('pointerout', function (e) {
      var t = cardFor(e);
      if (t && !t.contains(/** @type {Node} */ (e.relatedTarget))) cardHide();
    });
    // By keyboard only: a click leaves its focus on the tile, and the card must not stay up over the bar.
    strip.addEventListener('focusin', function (e) {
      var t = cardFor(e);
      if (t && t.matches(':focus-visible')) cardShow(t); else cardHide();
    });
    strip.addEventListener('focusout', cardHide);
    strip.addEventListener('pointerdown', cardHide);
    strip.addEventListener('click', cardHide);
    strip.addEventListener('keydown', function (e) {
      var box = listBox();
      if (!box || !box.contains(/** @type {Node} */ (e.target)) || (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') || e.altKey) return;
      var rows = Array.prototype.slice.call(box.querySelectorAll('.crr-sub-open, .crr-run'));
      var line = /** @type {HTMLElement} */ (e.target).closest('li'), on = rows.findIndex(function (r) { return r.parentNode === line; });
      e.preventDefault();
      rows[(on + (e.key === 'ArrowDown' ? 1 : -1) + rows.length) % rows.length].focus();
    });
    // A press anywhere else closes the list; the icon's own press does it itself, and a row's menu is part of it.
    document.addEventListener('pointerdown', function (e) {
      if (!ROOM.listed) return;
      var on = /** @type {Node} */ (e.target), menu = $('crMenu');
      if ([listBox(), listTile(), menu, $('crToast')].some(function (n) { return !!n && n.contains(on); })) return;
      listClose();
    }, true);
    // A press inside the page beside the chat is that frame's, and all this page hears of it is losing the focus.
    window.addEventListener('blur', function () {
      if (document.activeElement && document.activeElement.tagName === 'IFRAME') listClose();
    });
    // Dragged up or down the bar, as the rows of the menu's list are.
    var stripSlots = function () { return Array.prototype.slice.call(strip.querySelectorAll('.crr-sslot')); };
    strip.addEventListener('dragstart', function (e) {
      var slot = slotOf(e.target);
      if (!slot || /** @type {HTMLElement} */ (e.target).closest('.crr-spop')) return;
      listClose();
      cardHide();
      ROOM.drag = slot.id;
      if (e.dataTransfer) { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', String(slot.id)); }
      /** @type {HTMLElement} */ (e.target).classList.add('dragging');
    });
    strip.addEventListener('dragover', function (e) {
      if (!ROOM.drag) return;
      e.preventDefault();
      var over = slotOf(e.target);
      stripSlots().forEach(function (li) {
        li.classList.toggle('drop-over', !!over && Number(li.getAttribute('data-id')) === over.id && over.id !== ROOM.drag);
      });
    });
    strip.addEventListener('drop', function (e) {
      if (!ROOM.drag) return;
      e.preventDefault();
      var over = slotOf(e.target), from = ROOM.drag;
      ROOM.drag = 0;
      if (!over || over.id === from) { ROOM.sig = ''; draw(); return; }
      var ids = ROOM.slots.map(function (s) { return s.id; });
      var down = ROOM.slots.indexOf(over) > ROOM.slots.indexOf(/** @type {any} */ (slotById(from)));
      ids.splice(ids.indexOf(from), 1);
      ids.splice(ids.indexOf(over.id) + (down ? 1 : 0), 0, from);
      reorder(ids, from);
    });
    strip.addEventListener('dragend', function () {
      ROOM.drag = 0;
      stripSlots().forEach(function (li) { li.classList.remove('drop-over', 'dragging'); });
    });
  }
  // History is the gene's own link, at the top right over the slots (`controlRow`), opened by address.js.
  // The chat's own three dots: open the column at Active. (Adding the chat is the bolt on its head.)
  var chatSee = $('chatRoomSeeBtn');
  if (chatSee) chatSee.addEventListener('click', showActive);
  // The task page in the frame asks what is in the room when it loads (`taskpage.js`); only the
  // frame Rouh put it in is answered.
  window.addEventListener('message', function (e) {
    var m = e.data;
    var frame = tasksFrame();
    if (!m || m.type !== 'rouh-room-ask' || !frame || e.source !== frame.contentWindow) return;
    frameTell(true);
  });
  /** @type {Array<[string, () => void]>} */ ([
    ['crEditDone', function () { editOut('done'); }],
    ['crEditDrop', function () { editOut('dropped'); }],
    ['crEditMoveBtn', function () { editMoveShow(true); $('crEditTitle').focus(); }],
    ['crEditCancel', editBack]
  ]).forEach(function (p) {
    var b = $(p[0]);
    if (b) b.addEventListener('click', p[1]);
  });
  var menu = $('crMenu');
  if (menu) {
    menu.addEventListener('click', function (e) {
      var b = /** @type {HTMLElement} */ (e.target).closest('[data-act]');
      if (b) menuAct(b.getAttribute('data-act') || '', b.getAttribute('data-item'), b.getAttribute('data-run') || '');
    });
    menu.addEventListener('keydown', function (e) {
      var items = Array.prototype.slice.call(menu.querySelectorAll('.menu-item'));
      var at = items.indexOf(document.activeElement);
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); menuClose(true); }
      else if (e.key === 'ArrowDown') { e.preventDefault(); items[(at + 1) % items.length].focus(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); items[(at - 1 + items.length) % items.length].focus(); }
      else if (e.key === 'Tab') menuClose(false);
    });
    document.addEventListener('pointerdown', function (e) {
      if (!menu.hidden && !menu.contains(/** @type {Node} */ (e.target))
          && !(ROOM.menuAnchor && ROOM.menuAnchor.contains(/** @type {Node} */ (e.target)))) menuClose(false);
    }, true);
  }
  var put = $('crPutForm');
  if (put) put.addEventListener('submit', function (e) { e.preventDefault(); putGo(); });
  var putEmoji = $('crPutEmoji');
  if (putEmoji) putEmoji.addEventListener('click', function () { emojiPick('crPutEmoji'); });
  var editEmoji = $('crEditEmoji');
  if (editEmoji) editEmoji.addEventListener('click', function () { emojiPick('crEditEmoji'); });
  var putCancel = $('crPutCancel');
  if (putCancel) putCancel.addEventListener('click', putClose);
  var edit = $('crEditForm');
  if (edit) edit.addEventListener('submit', function (e) { e.preventDefault(); editGo(); });
  // From a run's or chat's own menu in the task list (`rowMenuAct`).
  window.addEventListener('rouh:room-put', function (e) {
    var d = /** @type {CustomEvent} */ (e).detail || {};
    putOpen({ kind: d.kind, ref: String(d.id || ''), title: d.title || '', folder: d.folder ? String(d.folder) : '',
              emoji: d.emoji ? String(d.emoji) : '' });
  });
  // Option 1-9 opens a slot, Option D puts what is open in, Option Up and Down move the slot in focus.
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { cardHide(); listClose(true); }
    if (!e.altKey || e.ctrlKey || e.metaKey) return;
    var code = e.code || '';
    var digit = /^Digit([1-9])$/.exec(code);
    if (digit) {
      var slot = ROOM.slots[Number(digit[1]) - 1];
      if (!slot) return;
      e.preventDefault();
      // As a press on its icon: a slot with several things opens their list.
      if (stripOn() && slotNow(slot).lines.length > 1) listToggle(slot.id, true); else openSlot(slot);
      return;
    }
    if (code === 'KeyD') { e.preventDefault(); putOpen(onScreen()); return; }
    if (code === 'ArrowUp' || code === 'ArrowDown') {
      var focused = slotOf(document.activeElement);
      if (focused && ((list && list.contains(document.activeElement)) || (strip && strip.contains(document.activeElement)))) {
        e.preventDefault();
        move(focused, code === 'ArrowUp' ? -1 : 1);
      }
    }
  });
  var app = $('app');
  if (app && window.MutationObserver) {
    new MutationObserver(function () {
      draw();
      // On a phone the menu opens at its top, where the slots are (the column scrolls under them).
      if (app.getAttribute('data-sb') === 'over' && window.innerWidth < 900 && ROOM.slots.length) {
        var body = /** @type {HTMLElement|null} */ (document.querySelector('.sb-body'));
        if (body) window.setTimeout(function () { body.scrollTop = 0; }, 30);
      }
    }).observe(app, { attributes: true, attributeFilter: ['data-sb'] });
  }
  window.addEventListener('resize', function () { draw(); menuMore(); stripMore(); listPlace(); });
  // What is open is marked with the address, not at the next look: a thing that arrived, and Back or
  // Forward, which the person has asked for since any press on the bar.
  addrWhenShown(function () { draw(); });
  window.addEventListener('popstate', function () {
    if (PRESSED) PRESSED.going = false;
    draw();
  });
  // The chats and runs move by themselves (an answer arrives, a run stops): the state follows,
  // read from what the page already holds, and drawn only when something changed.
  window.setInterval(draw, 1500);
  // Somebody is in front of the page: what stopped before this has been seen (`readLook`). Only a time is
  // kept on each, so a pointer crossing the page costs nothing.
  ['pointerdown', 'keydown', 'wheel', 'touchstart'].forEach(function (name) {
    window.addEventListener(name, readTouched, { capture: true, passive: true });
  });
  window.addEventListener('pointermove', function (e) { if (e.movementX || e.movementY) readTouched(); }, { capture: true, passive: true });
  window.setTimeout(function () { STARTED = true; draw(); }, 0);
})();

/** @type {any} */ (window).RouhRoom = { drawHistory: drawHistory, slots: function () { return ROOM.slots; } };

export { putOpen, roomAsk, roomHeard, runsRead };
