/* Rouh's page, the address of what is on the screen, and the front door (sections 10f and 10g of what was one app.js).
 *
 * Imports app/search.js first so that it runs after it, exactly where its
 * code ran in the one file: app.js says why that matters.
 */
import { findGo, RUN_WANTED } from 'app/search.js';
import { shared } from 'app/shared.js';
import { $, browserTakes, inAppLink, linkTo } from 'app/helpers.js';
import { anatomyWent, navMark } from 'app/navgroups.js';
import { notify } from 'app/notices.js';
import { moveAsked, S, send } from 'app/socket.js';
import { stopPlayback } from 'app/playback.js';
import { endTurnOnScreen, wipeTranscript } from 'app/transcript.js';
import { CARDVIEW, cardViewing, clearTheCards, standingDown, WORKSPACE_ROUTE } from 'app/cards.js';
import { JOBVIEW, jobViewing, taskRecs, webOpen, webViewing } from 'app/tasks.js';
import { BRIEF, briefOpen, briefViewing, CANVAS, canvasDoc, canvasIs, controlOpen, controlViewing, CRUMB_HOME,
  WORK, workOpen, workViewing, DECIDE, decisionsOpen, decisionsViewing, ACTS, actionsOpen, actionsViewing, HOLD, handholdingAddress, handholdingOpen, handholdingViewing, receiptsOpen, appsAddress, appsOpen, appsViewing,
  receiptsViewing, homeOpen, homeViewing, musicOpen, musicViewing, dreamOpen, dreamViewing, notionOpen, notionViewing, ideasAddress, ideasOpen, ideasViewing, greetingsAddress, greetingsOpen, greetingsViewing, travelAddress, travelOpen, travelViewing, rmlAddress, rmlOpen, rmlViewing, APPROVALS, approvalsOpen, approvalsViewing, SOURCES, sourcesOpen, sourcesViewing, LIVE, liveOpen, liveViewing, THOUGHTS, thoughtsOpen, thoughtsViewing,
  NOTIFS, notificationsOpen, notificationsViewing,
  EVO, evolutionOpen, evolutionViewing,
  BOX, boxOpen, boxViewing,
  WATCH, watchOpen, watchViewing,
  crumbLevels, goalsOpen, goalsViewing, goNow, MEMORY, memoryAddress, memoryOpen, memoryViewing, ONE, remindersOpen,
  remindersViewing, renderThreads, runsOpen, RUNSVIEW, runsViewing, SETTINGS, settingsAddress, settingsGroupName, anatomyOnly,
  settingsOpen, settingsRead, settingsViewing, SYNAPSE, synapseOpen, synapseViewing, TASK_PREFIX, tasksOpen,
  TASKS_VIEW, tasksFrame, tasksViewing, TC, tcAddAsked, tcPerson, threadName, wsProjects, OBJ, taskUrl,
  WS, crumbStepRow, projectById, railName } from 'app/runs.js';
import { chatById, chatOpened, CHATS, chatShow, chatWanted, forkTip, quickKnows, showCrumb } from 'app/chats.js';
import { offlineOpen, offlineViewing } from 'app/offlineview.js';
import { canvasShown, chatIsWanted, panelsChoseCanvas, cols, drawerEntryTaken, drawerPopped, drawerUnwinding, narrow, setPane, TASKS_FULL,
  tasksTakeChat } from 'app/controls.js';

/* ---------------------------------------------------------------- 10f */

/* The address.
 *
 * Rouh is one document, so for a long time every one of its screens was the
 * same address: `/`. A chat opened, a task read, a project browsed and a run
 * watched were all `/`, and so none of them could be sent to anybody,
 * bookmarked, opened in a second tab, or reached again with Back. The person
 * asked for that on 22 September 2026: every chat, run, task, project or
 * other thing on the screen should have a URL of its own, and opening that
 * URL should go straight to that thing with that layout.
 *
 * Now it does. The scheme is one segment saying what it is and then the name
 * the thing already has, and `rouh/addressing.py` is the whole of it:
 *
 *     /chat/<id>                      a conversation
 *     /task/work/acme/19.pricing      a task, or a step of one
 *     /project/work/acme              a project
 *     /run/<id>                       a run
 *     /artifact/<id>                  a card
 *
 * **Navigation is not in the address.** Whether the sidebar is open, which
 * of its three lists is showing, whether the projects dashboard, Settings,
 * the search box or the Gene therapy drawer are up, and which pane a phone is
 * on, are all things a person does in order to look at an object. They are
 * not the object. None of them belongs in something you paste to somebody
 * else, so none of them is in it: there is no `?panel=`, no `#sidebar`, no
 * `&pane=`, and nothing in an address that a person would not recognise.
 *
 * Three rules keep the bar level with the screen, and they are the whole of
 * this section.
 *
 * 1. **What is written is read off the screen's own state, never
 *    remembered.** `addrNow` asks the same variables the drawing asks - the
 *    run being watched, the canvas's address, the active chat - so the bar
 *    cannot say something the screen does not, however the person got there.
 *    A task opened by clicking inside the workspace's own frame is addressed
 *    as surely as one opened from a row.
 * 2. **It is written once a press has finished happening.** One press moves
 *    several things: `showLayer` stands the other layers down, the chat
 *    follows the task, the rail redraws. `addrTouch` defers to the end of
 *    the tick so the bar is written from where all of that ended rather than
 *    three times on the way, which would have put two dead entries in the
 *    history for every click.
 * 3. **An address that has not been arrived at yet is never written over.**
 *    A page opened at `/task/…` is told which chat is active before it has
 *    finished opening the task, and that chat would otherwise overwrite
 *    where the page was going. `ADDR.wanted` holds the bar still until the
 *    page is there.
 *
 * Back and Forward are the same one path as everything else: the address is
 * read, the server is asked what it names (`find_object`), and what comes
 * back is the same open instruction a search result carries, pressed the
 * same way (`findGo`). A link, a search result, a second tab, a bookmark and
 * the Back button are one behaviour, not five.
 */

var ADDR = {
  // The address as this page last wrote it. A write that would change
  // nothing is not made, so nothing lands in the history for it.
  at: '',
  // Where the page is on its way to, and whether it has been asked for yet.
  // Nothing is written while this is set: see rule 3 above.
  wanted: null,
  asked: false,
  // Answers still to come for addresses the person has since pressed past
  // (`addrPressed`). The server answers one socket's questions in order, so
  // the next this many are dropped rather than opened over what they chose.
  dropping: 0,
  // The place in the page the address named, while that page is being
  // opened for it (`addrFound`).
  hash: '',
  // The first write of a page's life replaces rather than pushes: nobody
  // navigated, the page simply settled on what it was already showing.
  settled: false,
  // And so does the one after Back or Forward, for the same reason: the
  // person moved through the history, they did not add to it.
  replace: false,
  // Back or Forward is asking for the address now (`popstate`).
  back: false,
  // What the server has said a workspace folder is, for the moment before
  // the rail's own list of projects has arrived (`findGo`).
  kinds: Object.create(null),
  // A conversation opened because an address named it. The canvas follows
  // the conversation everywhere else; here the address has already said
  // what goes on the canvas, so this one switch does not move it.
  forChat: '',
  // And the other way round: a page opened because an address named it
  // beside a conversation. Opening a task's page picks that task's own
  // conversation everywhere else (`pickThread`); here the address has
  // already said which conversation is beside it, so this one load does
  // not replace it (`addrFound`).
  chatNamed: false,
  // Whether this page is at the front door: opened at `/`, which names
  // nothing, and nothing opened on it since. See 10g.
  front: false,
  // The task whose conversation opening its page has asked the server for
  // (`pickThread`), and the address written while it was on its way. The
  // page is on the screen a round trip before its conversation is beside
  // it, so the bar is written twice for the one press: the task beside the
  // conversation that was open, then the task beside its own. Both were
  // pushed until 23 September 2026, which left an entry for every task
  // opened that Back landed on - the task, beside General - instead of
  // going back to where the person was. The second write replaces the first
  // now, as long as nothing else has been written in between
  // (`onChatSwitched`).
  thread: '',
  half: '',
  // The person pressed somewhere before the handshake had said which
  // conversation they are in (`addrPressed`). When it does, the bar takes
  // that conversation beside what they chose, and that is no step of theirs:
  // it replaces, or Back would land on the same page without it.
  early: false,
  // The chat this tab was in when a page opened at an address that named no
  // chat beside it, and so was given its task's own (`addrOpen`): said once,
  // with the way back to it, when the task's chat has replaced it
  // (`addrLeftSaid`). Only as the page arrives, and only for a moment.
  left: '',
  leftPath: '',
  leftAt: 0,
  // That way back pressed on a phone: the chat's pane, not the page's.
  paneChat: false
};

/* The tab's title on a page of Testing (called Trials until 22 November 2026): the page's own name when it said one, then where it is. */
function trialsTitle(sub, title) {
  var where = sub === 'problems' ? 'Problems' : sub === 'testers' ? 'Testers' : sub === 'testers/new' ? 'New tester'
    : sub === 'teams' ? 'Teams' : /^team\//.test(sub) ? 'Team'
    : sub === 'how' ? 'How testing works' : /^jobs?\//.test(sub) ? 'Job ' + sub.replace(/^\w+\//, '')
    : /^journey\//.test(sub) ? 'Journey ' + sub.slice(8)
    : /^problem\//.test(sub) ? 'Problem ' + sub.slice(8) : /^tester\//.test(sub) ? 'Tester'
    : /^\d+$/.test(sub) ? 'Test run ' + sub : '';
  if (!where) return 'Testing';
  // A problem's page says its number in its test run, "Test run 49 · #12 · <what>", which its own title carries.
  if (/^problem\//.test(sub) && title) return title + ' - Testing';
  return (title ? title + ' - ' : '') + where + ' - Testing';
}

/* One object's address. The two that are folders in the workspace are named
   by their folder, because that is what they are called everywhere a person
   meets them; the other three have no folder and are named by their id.
   Same rule as `addressing.name_of`, and the server is what decides it for
   a row (`searching._line` puts the address on every one). */
function addrOf(kind, name) {
  if (!kind || !name) return '';
  return '/' + kind + '/'
    + String(name).split('/').map(encodeURIComponent).join('/');
}

//: The five words an address may begin with, and the five the server
//: answers (`addressing.KINDS`). Anything else is not an address.
var ADDR_KINDS = ['chat', 'task', 'project', 'run', 'artifact'];

/* The task browser's own top, which is the one address that names a place
   rather than an object (`addressing.BROWSER`). It had none until
   22 September 2026, and the cost of that was not a missing link: with
   nothing of its own to say, the bar fell through to the conversation
   underneath, and a conversation a numbered task owns carries that task's
   address - so pressing Task browser after reading task 19 left the bar
   saying `/task/work/acme/19.pricing` over a screen showing the whole
   workspace. Plural, against `/task/<folder>` singular. */
var ADDR_BROWSER = '/tasks';
//: The Live browser, which is a place like the task browser's top rather
//: than an object (`addressing.WEB`).
var ADDR_WEB = '/browser';
//: Clockwork and the Goals page, two more places (`addressing.CLOCKWORK`,
//: `addressing.GOALS`). Clockwork was Reminders, at /reminders, until 8 October
//: 2026; that address is read as Clockwork's still, and the bar then says
//: /clockwork, so an old link or bookmark lands where it always did.
var ADDR_REMINDERS = '/clockwork';
var ADDR_REMINDERS_OLD = '/reminders';
var ADDR_GOALS = '/goals';
//: The Control Room, one more place (`addressing.CONTROL`).
var ADDR_CONTROL = '/control';
//: Metabolism, the runs page, one more (`addressing.METABOLISM`): everyday work
//: at /metabolism, and the runs that change Rouh itself at /metabolism/mutations.
//: It was Runs, at /runs, until 14 October 2026; that address is read as
//: Metabolism's still, and the bar then says /metabolism.
var ADDR_RUNS = '/metabolism';
var ADDR_RUNS_OLD = '/runs';
//: The morning brief (`addressing.BRIEF`).
var ADDR_BRIEF = '/brief';
//: The heartbeat's old address, which lands on its section of Anatomy
//: (`addressing.HEARTBEAT`), and the quests, every one and each by its task's number
//: (`addressing.QUESTS`). A quest's old address, `/work/<id>`, is sent on by the server.
var ADDR_HEARTBEAT = '/heartbeat';
var ADDR_WORK = '/quests';
//: Decisions, every one and one in focus by its number (`addressing.DECISIONS`).
var ADDR_DECISIONS = '/decisions';
// Your part (`rouh/actions.py`), and one action by its number.
var ADDR_ACTIONS = '/actions';
// The Guide (`rouh/handholding.py`): its pages, and each lesson's own page at /guide/lesson/<id>.
// Handholding, at /handholding, until 21 November 2026: an old address is read as the same place,
// and the bar is written over with its address now.
var ADDR_HANDHOLDING = '/guide';
var ADDR_HANDHOLDING_OLD = '/handholding';
//: Receipts, every receipt and invoice in the mail by month (`addressing.RECEIPTS`).
var ADDR_RECEIPTS = '/receipts';
//: Apps (`addressing.APPS`): the person's apps and apps servers.
var ADDR_APPS = '/apps';
//: Home automations, the house's lights and devices (`addressing.HOME`).
var ADDR_HOME = '/home';
//: Music, the owner's Spotify (`addressing.MUSIC`).
var ADDR_MUSIC = '/music';
//: The dream journal (`addressing.DREAM_JOURNAL`). Which of its views is open is never in the address.
var ADDR_DREAM = '/dream-journal';
//: Import from Notion (`addressing.NOTION`). Nothing of what is open there is ever in the address.
var ADDR_NOTION = '/notion';
//: Ideas, things Rouh can do for the person, and one idea's sheet (`addressing.IDEAS`).
var ADDR_IDEAS = '/ideas';
//: Birthdays and name days, one day, and who Rouh writes for (`addressing.BIRTHDAYS`).
var ADDR_BIRTHDAYS = '/birthdays';
//: Travel, one trip, its door list, every trip, a new trip and the whole list (`addressing.TRAVEL`).
var ADDR_TRAVEL = '/travel';
//: Rmail, the inbox of Rouh's own address, and every place in it (`addressing.RMAIL`).
var ADDR_RMAIL = '/rmail';
//: Agent instructions, what every agent Rouh starts is told first (`addressing.AGENT_INSTRUCTIONS`): rules since
//: 30 October 2026, so the address opens the Rules page on those with their Agent switch on, `/rules?label=agent`.
var ADDR_INSTR = '/agent-instructions';
//: Rules, every rule Rouh follows, one group of them open at /rules/<group>, and What context/rules were included at
//: /rules/told; `?label=` shows only the rules with the labels it names, one or several, `?label=from-chat,agent`
//: (`?from=`, its name until 30 October 2026, still does), and `?mine=1` only the person's own (`addressing.RULES`).
var ADDR_RULES = '/rules';
//: Approvals, what Rouh stopped on for the person's decision (`addressing.MAIL_APPROVALS`).
var ADDR_APPROVALS = '/mail/approvals';
//: One of them, a mail case, by its random key, in the same layer (`addressing.MAIL_CASE`).
var ADDR_CASE = '/mail/case';
//: One task's footnoted pages, their sources checked, by the task's or step's folder
//: (`addressing.SOURCES`). Alone, with no folder, it is the task browser's: Sources
//: belongs to a task since 13 October 2026 (fr_fce8f51c00d6).
var ADDR_SOURCES = '/sources';
//: Evolution: Parameters; Mutations, its views and one gene (with the old views' and the
//: morning deck's addresses, which `evolutionpage.js` sends on); and the Gene Pool and one
//: family of it (`addressing.EVOLUTION`, `rouh/evolution.py`).
var ADDR_EVOLUTION = '/evolution';
// Its lists are `new` (where it opens), `trial`, `passed` and `failed`, and its month view `month`,
// since 19 October 2026 (fr_650809f11685); `out` (Out of trial, 18 October), `week`, `deck` and the four older
// names are still read, and open the view each became (fr_d658dc2bb730).
var EVO_SUB = /^(new|trial|passed|failed|unused|month|genome|out|review|rouh|off|rejected|week|deck|log|log\/\d+|gene\/\d+(\/(essence|trial|versions|history|card|mutations|decisions|questions|learning))?)$/;
// The Pool's families by id; since 25 October 2026 its two pages, `outgoing` (with one gene on it) and
// `incoming`; since 26 December 2026 `find`, Find an ability (`skillspage.js`); `yours`, the outgoing list's address from 22 October, still opens it.
var EVO_POOL = /^([0-9a-f]{1,16}|yours|yours\/\d+|outgoing|outgoing\/\d+|incoming|find)$/;
//: Live, Rouh Link's hub, and a live space in it (`addressing.LIVE`); `/link` is its address in
//: every link sent before 22 November 2026, and a live space's own is still `/link/space/<id>`.
var ADDR_LIVE = '/live';
var ADDR_LINK = '/link';
//: The person's thoughts, every one and one in focus by its number (`addressing.THOUGHTS`).
var ADDR_THOUGHTS = '/thoughts';
//: Every notification ever kept, with the view in the query (`addressing.NOTIFICATIONS`).
var ADDR_NOTIFICATIONS = '/notifications';
//: The box, what the person keeps from the model (`addressing.BOX`).
var ADDR_BOX = '/box';
//: The watch list, and one title on it (`addressing.WATCH`).
var ADDR_WATCH = '/watch';
//: What this device keeps for when there is no connection (`addressing.OFFLINE`).
var ADDR_OFFLINE = '/offline';
//: Feedback, a door rather than a place (`addressing.FEEDBACK`): the page with the panel open,
//: which is navigation and so never what the bar says afterwards; and /feedback/mine, All
//: feedback, the person's own. It was Gene therapy, at /gene-therapy, from 12 October to
//: 23 November 2026, and the server sends that address here.
var ADDR_FEEDBACK = '/feedback';
//: Synapse's lab, and one dataset of it (`addressing.SYNAPSE`).
var ADDR_SYNAPSE = '/synapse';
//: Anatomy, its groups under it and a section of each under that (`addressing.ANATOMY`),
//: and Settings, whose addresses until 14 October 2026 each name a section of one now.
var ADDR_ANATOMY = '/anatomy';
var ADDR_SETTINGS = '/settings';

/* What one address holds, or null where it holds nothing - which is what
   the front door is.

   The path is the object on the canvas and `chat` is the conversation
   beside it, and an address may carry either on its own: `/chat/<id>` is a
   conversation with nothing loaded, `/run/<id>` is a run beside whatever
   conversation is open, and the two together are the whole screen. */
/* `strip` is where the strip of forks laid out around that conversation
   ends, when it goes on past it to the right: `/chat/<id>?strip=<fork>` is
   a chat with a fork of it open beside it (`forks.strip`). The strip is the
   tab's own, and the address is how a reload, a link and Back bring the
   same one back (principle B2). */
function addrRead(path, query) {
  var got = addrReadPlace(path, query);
  if (got) {
    var found = /[?&]strip=([^&#]*)/.exec(String(query || ''));
    var strip = '';
    if (found) {
      try { strip = decodeURIComponent(found[1]); } catch (err) { strip = found[1]; }
    }
    got.strip = strip;
  }
  return got;
}

function addrReadPlace(path, query) {
  var parts = String(path || '').split('?')[0].split('/').filter(Boolean);
  var chat = '';
  var found = /[?&]chat=([^&#]*)/.exec(String(query || ''));
  if (found) {
    try { chat = decodeURIComponent(found[1]); } catch (err) { chat = found[1]; }
  }
  // The one that names no object on the canvas. It carries `browser` rather
  // than a kind and an id, and `addrAsk` acts on it there instead of asking
  // the server; it takes a conversation beside it like any other path.
  if (parts.length === 1 && '/' + parts[0] === ADDR_BROWSER) {
    // And which list it shows, `?view=rouh=thoughts` (`addrWithView`).
    var view = /[?&]view=([^&#]*)/.exec(String(query || ''));
    var said = '';
    if (view) {
      try { said = decodeURIComponent(view[1]); } catch (err) { said = view[1]; }
    }
    return { kind: '', id: '', chat: chat, browser: true, view: said };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_WEB) {
    return { kind: '', id: '', chat: chat, web: true };
  }
  if (parts.length === 1 && ('/' + parts[0] === ADDR_REMINDERS || '/' + parts[0] === ADDR_REMINDERS_OLD)) {
    // `?item=<id>`, one item to open it on: where a notification an item said leads.
    var item = /[?&]item=(\d+)/.exec(String(query || ''));
    return { kind: '', id: '', chat: chat, clock: 'reminders', item: item ? item[1] : '' };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_GOALS) {
    return { kind: '', id: '', chat: chat, clock: 'goals' };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_CONTROL) {
    return { kind: '', id: '', chat: chat, control: true };
  }
  // `runs` is the tab named, or '' for none, which opens on Everyday work unless
  // it was opened from Evolution or over a mutation's run (`runsOpen`).
  if ('/' + parts[0] === ADDR_RUNS || '/' + parts[0] === ADDR_RUNS_OLD) {
    if (parts.length === 1) return { kind: '', id: '', chat: chat, runs: '' };
    if (parts.length === 2 && (parts[1] === 'mutations' || parts[1] === 'everyday' || parts[1] === 'chats')) {
      return { kind: '', id: '', chat: chat,
               runs: parts[1] === 'mutations' ? 'mutation' : parts[1] === 'chats' ? 'chats' : 'everyday' };
    }
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_BRIEF) {
    return { kind: '', id: '', chat: chat, brief: '' };
  }
  // Every brief kept, and one of them by its day (fr_5fb00def9d2d).
  if (parts.length === 2 && '/' + parts[0] === ADDR_BRIEF &&
      (parts[1] === 'past' || /^\d{4}-\d{2}-\d{2}$/.test(parts[1]))) {
    return { kind: '', id: '', chat: chat, brief: parts[1] };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_HEARTBEAT) {
    return { kind: '', id: '', chat: chat, settings: 'heartbeat' };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_WORK) {
    return { kind: '', id: '', chat: chat, work: '' };
  }
  // A quest by its record, `/work/<id>`, as its first links said: the server
  // knows its number (`web/quests.old_address`).
  if (parts.length === 2 && parts[0] === 'work' && /^\d+$/.test(parts[1])) {
    return { kind: '', id: '', chat: chat, work: '', record: parts[1] };
  }
  if (parts.length === 2 && '/' + parts[0] === ADDR_WORK && /^\d+$/.test(parts[1])) {
    return { kind: '', id: '', chat: chat, work: parts[1] };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_DECISIONS) {
    return { kind: '', id: '', chat: chat, decisions: '' };
  }
  // One by its number (`decision_numbers.py`). A handle it had (a482) is sent on to its
  // number by the server (`web/decisions.old_address`).
  if (parts.length === 2 && '/' + parts[0] === ADDR_DECISIONS && /^\d+$/.test(parts[1])) {
    return { kind: '', id: '', chat: chat, decisions: parts[1] };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_ACTIONS) {
    return { kind: '', id: '', chat: chat, actions: '' };
  }
  if (parts.length === 2 && '/' + parts[0] === ADDR_ACTIONS && /^\d+$/.test(parts[1])) {
    return { kind: '', id: '', chat: chat, actions: parts[1] };
  }
  // The Guide's section: its first page, one of its pages, or one lesson.
  var guide = parts.length && ('/' + parts[0] === ADDR_HANDHOLDING || '/' + parts[0] === ADDR_HANDHOLDING_OLD);
  if (parts.length === 1 && guide) {
    return { kind: '', id: '', chat: chat, handholding: '' };
  }
  if (parts.length === 2 && guide && /^[a-z0-9-]+$/.test(parts[1])) {
    return { kind: '', id: '', chat: chat, handholding: parts[1] };
  }
  // A lesson's own page, and where it was opened from (`?from=`), which its Back goes to.
  if (parts.length === 3 && guide && parts[1] === 'lesson' && /^[a-z0-9-]+$/.test(parts[2])) {
    var came = /[?&]from=([a-z0-9-]+)/.exec(String(query || ''));
    return { kind: '', id: '', chat: chat, handholding: '', lesson: parts[2], from: came ? came[1] : '' };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_RECEIPTS) {
    return { kind: '', id: '', chat: chat, receipts: true };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_APPS) {
    return { kind: '', id: '', chat: chat, apps: true, appsView: '' };
  }
  if (parts.length === 2 && '/' + parts[0] === ADDR_APPS && /^[a-z0-9-]{1,40}$/.test(parts[1])) {
    return { kind: '', id: '', chat: chat, apps: true, appsView: parts[1] };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_HOME) {
    return { kind: '', id: '', chat: chat, home: true };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_DREAM) {
    return { kind: '', id: '', chat: chat, dream: true };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_NOTION) {
    return { kind: '', id: '', chat: chat, notion: true };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_MUSIC) {
    return { kind: '', id: '', chat: chat, music: true };
  }
  if (parts.length <= 2 && '/' + parts[0] === ADDR_IDEAS && (parts.length === 1 || /^[a-z0-9-]{1,60}$/.test(parts[1]))) {
    return { kind: '', id: '', chat: chat, ideas: true, idea: parts[1] || '' };
  }
  if (parts.length <= 2 && '/' + parts[0] === ADDR_BIRTHDAYS && (parts.length === 1 || /^([1-9]\d{0,8}|people)$/.test(parts[1]))) {
    return { kind: '', id: '', chat: chat, birthdays: parts[1] || '' };
  }
  if ('/' + parts[0] === ADDR_TRAVEL && (parts.length === 1 || /^([1-9]\d{0,8}(\/door|\/with\/(\d{1,12}|all)|\/see\/[a-z0-9]{1,24})?|new|list(\/\d{1,12})?|past|trips)$/.test(parts.slice(1).join('/')))) {
    return { kind: '', id: '', chat: chat, travel: parts.slice(1).join('/') };
  }
  if ('/' + parts[0] === ADDR_RMAIL) {
    return { kind: '', id: '', chat: chat, rmail: parts.slice(1).join('/') };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_INSTR) {
    return { kind: '', id: '', chat: chat, rules: '', from: 'agent' };
  }
  if ('/' + parts[0] === ADDR_RULES && (parts.length === 1 || (parts.length === 2 && /^[a-z]{2,20}$/.test(parts[1])))) {
    var from = /[?&](?:label|from)=([a-z,-]+)/.exec(String(query || ''));
    // `?mine=1`: only the person's own rules, with every built-in one out of sight (review 49, problem 427).
    var mine = /[?&]mine=1(?:&|$)/.test(String(query || ''));
    return { kind: '', id: '', chat: chat, rules: parts[1] || '', from: from ? from[1] : '', mine: mine };
  }
  if (parts.length === 2 && '/' + parts.join('/') === ADDR_APPROVALS) {
    return { kind: '', id: '', chat: chat, approvals: true };
  }
  // Only the case itself: its files and the rest under it are the server's.
  if (parts.length === 3 && '/' + parts.slice(0, 2).join('/') === ADDR_CASE && /^[A-Za-z0-9_-]{6,80}$/.test(parts[2])) {
    return { kind: '', id: '', chat: chat, approvals: true, mailCase: parts[2] };
  }
  if ('/' + parts[0] === ADDR_SOURCES) {
    if (parts.length === 1) return { kind: '', id: '', chat: chat, browser: true };
    return { kind: '', id: '', chat: chat, sources: addrTrimmed(parts.slice(1).join('/')) };
  }
  if ('/' + parts[0] === ADDR_EVOLUTION) {
    if (parts.length === 1) return { kind: '', id: '', chat: chat, evolution: { page: 'mutations', sub: '' } };
    // Tuning, called Parameters at /evolution/parameters until 21 November 2026.
    if (parts.length === 2 && (parts[1] === 'tuning' || parts[1] === 'parameters')) {
      return { kind: '', id: '', chat: chat, evolution: { page: 'parameters', sub: '' } };
    }
    // The Incubator, and one idea in it by its number; and the nightly feature run's own page.
    if (parts[1] === 'incubator' && (parts.length === 2 || (parts.length === 3 && /^(INC-)?\d{1,6}$/i.test(parts[2])))) {
      return { kind: '', id: '', chat: chat, evolution: { page: 'incubator', sub: parts.length === 3 ? 'INC-' + parts[2].replace(/^INC-/i, '') : '' } };
    }
    // Trials: every try, one try by its number, and the list of problems.
    // Trials: the jobs, one job, one try by its number, the problems and one problem, the testers, one
    // tester and the form that adds or changes one, and how trials work.
    // A journey is /journey/<n>; /job/<n> was its address while journeys were called jobs, and still opens it.
    // A job (one request, with its journeys) is /jobs/<n> (22 November 2026).
    // Testing was called Trials, at /evolution/trials, until 22 November 2026; the server sends those on,
    // and one read here opens the same page, whose address is then written as /evolution/testing.
    if ((parts[1] === 'testing' || parts[1] === 'trials') && /^(?:|\d{1,6}|problems|(?:job|journey|jobs)\/\d{1,6}|problem\/\d{1,6}|testers|testers\/new|tester\/[a-z0-9]{1,40}(?:\/edit)?|teams|team\/[a-z0-9-]{1,40}|how)$/
        .test(parts.slice(2).join('/'))) {
      return { kind: '', id: '', chat: chat, evolution: { page: 'trials', sub: parts.slice(2).join('/') } };
    }
    if (parts.length === 2 && parts[1] === 'nightly') {
      return { kind: '', id: '', chat: chat, evolution: { page: 'nightly', sub: '' } };
    }
    // Built for you: this month, or one month by YYYY-MM (task 197, 197-09 item 14).
    if (parts[1] === 'built' && (parts.length === 2 || (parts.length === 3 && /^\d{4}-\d{2}$/.test(parts[2])))) {
      return { kind: '', id: '', chat: chat, evolution: { page: 'built', sub: parts.length === 3 ? parts[2] : '' } };
    }
    // Mutations was the Gene library, at `/evolution/library`, until 14 October 2026, and the
    // Gene Pool one of its views (fr_a982710d30c7): a link kept in a notice or a decision from
    // then opens where it is now.
    var evoOld = parts[1] === 'library' && parts[2] === 'pool';
    if (parts[1] === 'pool' || evoOld) {
      var poolSub = parts.slice(evoOld ? 3 : 2).join('/');
      if (!poolSub || EVO_POOL.test(poolSub)) {
        return { kind: '', id: '', chat: chat, evolution: { page: 'pool', sub: poolSub } };
      }
    }
    if (parts[1] === 'mutations' || parts[1] === 'library') {
      var evoSub = parts.slice(2).join('/');
      if (!evoSub || EVO_SUB.test(evoSub)) {
        return { kind: '', id: '', chat: chat, evolution: { page: 'mutations', sub: evoSub } };
      }
    }
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_BOX) {
    return { kind: '', id: '', chat: chat, box: '' };
  }
  if (parts.length === 2 && '/' + parts[0] === ADDR_BOX && /^\d+$/.test(parts[1])) {
    return { kind: '', id: '', chat: chat, box: parts[1] };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_WATCH) {
    return { kind: '', id: '', chat: chat, watch: '' };
  }
  // A list another person's Rouh shares (step 202-10): /watch/a<list> and /watch/a<list>-<title>.
  if (parts.length === 2 && '/' + parts[0] === ADDR_WATCH && /^(\d+|a\d+(-\d+)?)$/.test(parts[1])) {
    return { kind: '', id: '', chat: chat, watch: parts[1] };
  }
  // Live: /live or /link, /link/accept?link= with a link to bring, and a live space.
  if (('/' + parts[0] === ADDR_LIVE || '/' + parts[0] === ADDR_LINK) && parts.length <= 3) {
    if (parts.length === 1) return { kind: '', id: '', chat: chat, live: { space: '', accept: '' } };
    if (parts.length === 2 && parts[1] === 'accept') {
      var bring = /[?&]link=([^&#]*)/.exec(String(query || ''));
      var brought = '';
      if (bring) {
        try { brought = decodeURIComponent(bring[1].replace(/\+/g, ' ')); } catch (err) { brought = bring[1]; }
      }
      return { kind: '', id: '', chat: chat, live: { space: '', accept: brought.slice(0, 400) } };
    }
    if (parts.length === 3 && parts[1] === 'space' && /^[A-Za-z0-9_-]{1,40}$/.test(parts[2])) {
      return { kind: '', id: '', chat: chat, live: { space: parts[2], accept: '' } };
    }
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_THOUGHTS) {
    return { kind: '', id: '', chat: chat, thoughts: '' };
  }
  // The notifications, and the view they are in (`noticespage.js`), less the conversation.
  if (parts.length === 1 && '/' + parts[0] === ADDR_NOTIFICATIONS) {
    var nfView = new URLSearchParams(String(query || ''));
    nfView.delete('chat');
    nfView.delete('strip');
    return { kind: '', id: '', chat: chat, notifications: nfView.toString() };
  }
  if (parts.length === 2 && '/' + parts[0] === ADDR_THOUGHTS && /^\d+$/.test(parts[1])) {
    return { kind: '', id: '', chat: chat, thoughts: parts[1] };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_OFFLINE) {
    return { kind: '', id: '', chat: chat, offline: true };
  }
  if (parts.length === 1 && '/' + parts[0] === ADDR_FEEDBACK) {
    return { kind: '', id: '', chat: chat, feedback: 'panel' };
  }
  if (parts.length === 2 && '/' + parts[0] === ADDR_FEEDBACK && parts[1] === 'mine') {
    return { kind: '', id: '', chat: chat, feedback: 'mine' };
  }
  // The lab's Improvements page, and one attempt on it (`rouh/synapse/improvements.py`).
  if (parts.length === 3 && '/' + parts[0] === ADDR_SYNAPSE && parts[1] === 'improvements' && /^\d+$/.test(parts[2])) {
    return { kind: '', id: '', chat: chat, synapse: 'improvements/' + parts[2] };
  }
  // A dataset's Dreams page, one night on it, or what waits (`rouh/synapse/dreaming.py`).
  if ((parts.length === 3 || parts.length === 4) && '/' + parts[0] === ADDR_SYNAPSE && parts[2] === 'dreams' &&
      /^[0-9a-f-]{36}$/.test(parts[1]) && (parts.length === 3 || /^(\d+|waiting)$/.test(parts[3]))) {
    return { kind: '', id: '', chat: chat, synapse: parts.slice(1).join('/') };
  }
  if (parts.length <= 2 && parts.length && '/' + parts[0] === ADDR_SYNAPSE) {
    return { kind: '', id: '', chat: chat, synapse: parts[1] || '' };
  }
  // Anatomy's status board, one of its groups, or a section of one with what is opened in
  // it; and Settings' old addresses, each the section it named (`settingsRead`). A name this
  // page does not know is the board, where the groups are there to pick from.
  if (parts.length && ('/' + parts[0] === ADDR_ANATOMY || '/' + parts[0] === ADDR_SETTINGS)) {
    // A section that is a page outside Anatomy now (`genes.WENT`), named by its old address.
    var went = anatomyWent()['/' + parts.join('/')];
    if (went) return addrReadPlace(went, query);
    var at = settingsRead(parts.slice(1), '/' + parts[0] === ADDR_SETTINGS);
    // A moved section's old address is nowhere on this page: the server's, which is not found.
    if (at.gone) return null;
    // Somebody to set up on Trusted contacts, asked for by address (`tcAddAsked`).
    var asked = new URLSearchParams(String(query || ''));
    // And what a section keeps in the query, such as the beats' filters (`beatspage.js`).
    var kept = new URLSearchParams(String(query || ''));
    ['chat', 'strip', 'add', 'name'].forEach(function (k) { kept.delete(k); });
    return { kind: '', id: '', chat: chat, settings: at.where, item: at.item,
      add: asked.get('add') || '', addName: asked.get('name') || '', query: kept.toString() };
  }
  if (!parts.length || ADDR_KINDS.indexOf(parts[0]) < 0) {
    return chat ? { kind: '', id: '', chat: chat } : null;
  }
  var name = parts.slice(1).map(function (p) {
    try { return decodeURIComponent(p); } catch (err) { return p; }
  }).join('/');
  if (!name) return chat ? { kind: '', id: '', chat: chat } : null;
  return { kind: parts[0], id: name, chat: chat };
}

/* Where in the workspace the canvas is, as two paths.

   `folder` is the task or project whose page it is, which decides the word
   at the front of the address. `rel` is exactly what is shown, which is the
   rest of it: that folder itself, or one of its notes, a folder of one of
   its steps, a code file, or a page one of them built. Read off `CANVAS`
   rather than kept beside it: `canvasLoad` is reached from the rail, the
   breadcrumb, a search result and a link clicked inside the frame, and only
   the address it ended at is true for all four.

   `rel` went no deeper than the step until 23 September 2026, so opening a
   folder or a note on a task's page left the bar on the task and Back had
   nothing to go back to. Petar: "urls should change on every click." It is
   the path of the thing now, the same path the eyebrow over it shows, and
   `addressing.inside` reads it back. */
function addrPlace() {
  if (!tasksViewing()) return { folder: '', rel: '' };
  var at = String(CANVAS.at || ''), path = at.split('?')[0], rel;
  if (path.indexOf(TASK_PREFIX) === 0) {
    rel = addrTrimmed(path.slice(TASK_PREFIX.length));
    var doc = canvasDoc();
    return { folder: rel, rel: doc ? rel + '/' + doc : rel };
  }
  // A page is named by where it is, which is its own file.
  if (path.indexOf(WORKSPACE_ROUTE) === 0) {
    rel = addrTrimmed(path.slice(WORKSPACE_ROUTE.length));
    if (rel) return { folder: CANVAS.task || rel, rel: rel };
  }
  // A step drawn from its blocks (`canvasStep`), which has no address of
  // its own in the frame.
  rel = CANVAS.step || CANVAS.task || '';
  return { folder: rel, rel: rel };
}

function addrTrimmed(rel) {
  try { rel = decodeURIComponent(rel); } catch (err) {}
  return rel.replace(/^\/+|\/+$/g, '');
}

// What the canvas is showing, as a workspace path (`addrPlace`).
function addrFolder() { return addrPlace().rel; }

/* Is this folder one of the workspace's projects rather than a task? The
   rail already holds every project with its folder (`wsProjects`), so the
   two are told apart here without asking the server, which is what lets the
   bar be written in the same tick as the click. */
function addrIsProject(rel) {
  if (ADDR.kinds[rel]) return ADDR.kinds[rel] === 'project';
  var all = wsProjects(), i;
  for (i = 0; i < all.length; i++) if (all[i].folder === rel) return true;
  return false;
}

/* A workspace folder's address, a project's or a task's by which it is. */
function addrOfFolder(rel) {
  return addrOf(addrIsProject(rel) ? 'project' : 'task', rel);
}

/* What is on the screen, as an address.

   In the order one thing covers another: a run's terminal and a workspace
   page are both on the canvas and only one of them can be there, and
   underneath both of them there is always a conversation.

   A run with no terminal of its own - a worker here rather than a run of
   the one program - opens on the canvas as well since 24 September 2026
   (`jobOpen`), and is addressed the same way, `/run/<id>`: to whoever
   follows the link, a job is a job. */
function addrOnCanvas() {
  // A card being read is the thing on the canvas, and it has an address of
  // its own, so the bar says it and a link to it comes back to it.
  if (cardViewing()) return addrOf('artifact', CARDVIEW.id);
  // Settings lies over whatever else is open, so it is what is in front.
  if (settingsViewing()) return settingsAddress();
  if (ONE && ONE.viewing && ONE.selected) return addrOf('run', ONE.selected);
  if (jobViewing()) return addrOf('run', JOBVIEW.id);
  if (webViewing()) return ADDR_WEB;
  if (remindersViewing()) return ADDR_REMINDERS;
  if (goalsViewing()) return ADDR_GOALS;
  if (controlViewing()) return ADDR_CONTROL;
  if (synapseViewing()) return ADDR_SYNAPSE + (SYNAPSE.ds ? '/' + SYNAPSE.ds : '');
  if (runsViewing()) return ADDR_RUNS + (RUNSVIEW.kind === 'mutation' ? '/mutations' : RUNSVIEW.kind === 'chats' ? '/chats' : '');
  if (briefViewing()) return ADDR_BRIEF + (BRIEF.view ? '/' + BRIEF.view : '');
  if (workViewing()) return ADDR_WORK + (WORK.id ? '/' + WORK.id : '');
  if (decisionsViewing()) return ADDR_DECISIONS + (DECIDE.id ? '/' + DECIDE.id : '');
  if (actionsViewing()) return ADDR_ACTIONS + (ACTS.id ? '/' + ACTS.id : '');
  if (handholdingViewing()) return handholdingAddress();
  if (receiptsViewing()) return ADDR_RECEIPTS;
  if (appsViewing()) return appsAddress();
  if (homeViewing()) return ADDR_HOME;
  if (musicViewing()) return ADDR_MUSIC;
  if (dreamViewing()) return ADDR_DREAM;
  if (notionViewing()) return ADDR_NOTION;
  if (ideasViewing()) return ideasAddress();
  if (greetingsViewing()) return greetingsAddress();
  if (travelViewing()) return travelAddress();
  if (rmlViewing()) return rmlAddress();
  if (memoryViewing()) return memoryAddress();
  if (approvalsViewing()) return APPROVALS.key ? ADDR_CASE + '/' + encodeURIComponent(APPROVALS.key) : ADDR_APPROVALS;
  if (sourcesViewing()) return ADDR_SOURCES + '/' + SOURCES.folder.split('/').map(encodeURIComponent).join('/');
  if (evolutionViewing()) return ADDR_EVOLUTION + '/' + (EVO.page === 'parameters' ? 'tuning' : EVO.page === 'trials' ? 'testing' : EVO.page) + (EVO.page !== 'parameters' && EVO.page !== 'nightly' && EVO.sub ? '/' + EVO.sub : '');
  if (liveViewing()) return LIVE.space ? ADDR_LINK + '/space/' + encodeURIComponent(LIVE.space) : ADDR_LIVE;
  if (thoughtsViewing()) return ADDR_THOUGHTS + (THOUGHTS.id ? '/' + THOUGHTS.id : '');
  if (notificationsViewing()) return ADDR_NOTIFICATIONS + (NOTIFS.query ? '?' + NOTIFS.query : '');
  if (boxViewing()) return ADDR_BOX + (BOX.id ? '/' + BOX.id : '');
  if (watchViewing()) return ADDR_WATCH + (WATCH.id ? '/' + WATCH.id : '');
  if (offlineViewing()) return ADDR_OFFLINE;
  if (!tasksViewing()) return '';
  var place = addrPlace();
  // The tasks are up with nothing opened out of them, which is the browser's
  // own top and has its own address. Answering '' here is what let the bar
  // fall through to the conversation and name a task nobody was looking at.
  if (!place.rel) return ADDR_BROWSER;
  return addrOf(addrIsProject(place.folder) ? 'project' : 'task', place.rel);
}

/* Is what the canvas is showing the conversation's own?

   A task's page beside that task's thread is one object on the screen, not
   two: they are the same task, and one address says both. A step of it is
   the same task's as well. Anything else - a project beside a chat, a run
   beside a chat - is two things, and the address has to say both of them. */
function addrIsTheChats(rel, chat) {
  if (!addrIsTasksOwn(chat)) return false;
  return rel === chat.task || rel.indexOf(chat.task + '/') === 0;
}

/* Is this chat the one its task's address brings back?

   A task has one conversation, the one opening it opens, and only that one
   is the task twice over. Another chat put under the task with Where this
   belongs is the task's too, but `/task/<folder>` alone opens the task's
   own and not that one, so that one is named beside the task's page like
   any other chat is (`thread`, from `conversations._as_row`). A row from a
   server older than the flag has none and is taken as the task's own, which
   is what every task chat was taken as before. */
function addrIsTasksOwn(chat) {
  return !!(chat && chat.task && chat.thread !== false);
}

/* Is the conversation one of the panels, or is it folded away?

   A project browsed on its own takes the whole window, and a column that
   has been folded is not on the screen - naming a conversation that is not
   there would be the same fault from the other end. The fold and nothing
   else: which pane a phone is showing is navigation, both panes are open
   behind it, and an address is the same address on a phone and at a desk
   (`sbApply` draws exactly this pair as `no-chat`). */
function addrChatIsShowing() {
  return !!(typeof cols !== 'undefined' && cols.chat && !TASKS_FULL);
}

/* What is on the screen, as an address - **both panels of it**.

   The middle of this page is two panels, and for a while the address named
   only one. Petar caught it on 22 September 2026 with a run open beside a
   conversation: the bar said `/run/42e4cff6` and said nothing about the
   chat two inches to its left, so opening that link again put the run next
   to whichever conversation happened to be active rather than next to that
   one. The screen was two things and the address was one.

   So it is two now, when they are two:

       /task/work/acme/19.pricing            one thing: the task's page, and
                                             the task's own thread beside it
       /run/42e4cff6?chat=chat-9f2a1b3c      two: the run, and the
                                             conversation it is open beside
       /project/work/acme?chat=…             two: the project's page, and
                                             the conversation beside it

   **The query names an object, never a panel.** It is the conversation - a
   chat, by the only name a chat has - and it is there for exactly the
   reason the path is there: something is on the screen and a link has to
   bring it back. There is still no `?panel=`, no `?sidebar=`, no `?pane=`,
   and nothing in an address that is not a thing you can point at. */
/* The task browser's top with the list it is showing: the Archive, Others'
   tasks, Made by Rouh and the process picked there, a column or a project
   (`taskbrowser.js`, `rouh-page-view`), as `/tasks?view=rouh=thoughts`. In the
   address, so a reload, a link opened in a new tab and Back from a task come
   to the same list (principle B2). */
function addrWithView(addr) {
  // The beats' search and filters, the same way (`beatspage.js`).
  if (settingsViewing() && SETTINGS.section === 'beats' && SETTINGS.beatsQuery) {
    return addr + (addr.indexOf('?') === -1 ? '?' : '&') + SETTINGS.beatsQuery;
  }
  // The try page's filter (`trialspage.js`), after its address.
  if (evolutionViewing() && EVO.page === 'trials' && EVO.query) {
    return addr + (addr.indexOf('?') === -1 ? '?' : '&') + EVO.query;
  }
  if (!TASKS_VIEW.view || addr.split('?')[0] !== ADDR_BROWSER) return addr;
  return addr + (addr.indexOf('?') === -1 ? '?' : '&') + 'view=' + encodeURIComponent(TASKS_VIEW.view);
}

/* The end of the strip of forks around the conversation, when it goes on
   past the conversation to the right, or '' (`addrRead`). */
function addrStripNow() {
  var tip = forkTip();
  return tip && CHATS && tip !== CHATS.active ? tip : '';
}

function addrWithStrip(addr) {
  var tip = addrStripNow();
  if (!tip) return addr;
  return addr + (addr.indexOf('?') === -1 ? '?' : '&') + 'strip=' + encodeURIComponent(tip);
}

/** The address a link in a message names, with the conversation it was pressed in kept beside it, as the
    address bar would say it: a page opened from a message is read beside that message. A link that names
    a conversation, or one beside its page, goes as it is written. @param {URL} u @returns {string} */
function addrBesideChat(u) {
  var to = u.pathname + u.search;
  var here = CHATS && CHATS.active && !ADDR.front && !/^\/chat\//.test(u.pathname) && !u.searchParams.has('chat');
  if (here) to = addrWithStrip(to + (u.search ? '&' : '?') + 'chat=' + encodeURIComponent(CHATS.active));
  return to + u.hash;
}

/* Chats, the list of every chat (app/chathome.js), is a screen of its own on the chat side, so it has an
   address of its own: what is beside it, with `chats=1` after it (`/task/<folder>?chat=<id>&chats=1`), and
   at the front door `/` alone, which is Chats already. Opening it is a step forward like any other screen,
   so Back from it is where the person was, and Back to it brings the list back (Petar, 18 December 2026:
   "Getting to the list of chats doesn't seem to add to the history stack ... Every url change whether
   content or chat should cause the back button to have extra item"). The chat named beside it is the one
   behind the list, which a chat opened from the list replaces. */
function addrListShowing() {
  return document.documentElement.classList.contains('chats-list');
}

/** @param {string} search the address's query, with its `?` */
function addrListNamed(search) {
  return /[?&]chats=1(&|$)/.test(String(search || ''));
}

/** @param {string} addr @param {boolean} list */
function addrWithList(addr, list) {
  var bare = String(addr || '').replace(/([?&])chats=1(&|$)/, function (all, before, after) { return after ? before : ''; });
  if (!list || !bare || bare === '/') return bare;
  return bare + (bare.indexOf('?') === -1 ? '?' : '&') + 'chats=1';
}

function addrNow() {
  var at = addrPlaceNow();
  return at ? addrWithList(at, addrListShowing()) : at;
}

function addrPlaceNow() {
  var chat = CHATS && CHATS.active ? chatById(CHATS.active) : null;
  // A canvas put away is not on the screen, so the address does not name
  // what is left loaded on it - not even a task's page beside its own chat,
  // which would open the canvas again on a reload (`canvasShown`).
  var away = !narrow() && !canvasShown();
  var on = away ? '' : addrOnCanvas();
  if (!on) {
    if (!chat) return CHATS && CHATS.active ? addrWithStrip(addrOf('chat', CHATS.active)) : '/';
    if (away) return addrWithStrip(addrOf('chat', chat.id));
    // A conversation a numbered task owns **is** that task - one object, not
    // two that can drift, which is the whole of why the rail names such a
    // thread after its task and there is nothing to switch to. So it has one
    // address and that address is the task's. Opening it comes back to
    // exactly here: the task's page on the canvas, and its thread picked.
    return addrWithStrip(addrIsTasksOwn(chat) ? addrOf('task', chat.task) : addrOf('chat', chat.id));
  }
  if (!addrChatIsShowing()) return addrWithView(on);
  if (addrIsTheChats(addrFolder(), chat)) return addrWithView(addrWithStrip(on));
  var id = chat ? chat.id : (CHATS && CHATS.active) || '';
  // A place whose address has a query of its own (`/rules?label=agent`) takes the conversation after it.
  return addrWithView(addrWithStrip(id ? on + (on.indexOf('?') === -1 ? '?' : '&') + 'chat=' + encodeURIComponent(id) : on));
}

/* A link to one of the places, made from where the person is now.

   The place, and the conversation they are in beside it - which is exactly
   what the bar says once a plain press has opened it there (`addrNow`) - so
   a new tab opened onto Clockwork with Cmd is the same screen the press
   would have made in this one. At the front door there is no conversation,
   and the place goes alone. */
function addrPlaceLink(place) {
  var id = CHATS && CHATS.active;
  return id && !ADDR.front ? place + '?chat=' + encodeURIComponent(id) : place;
}

/* The sidebar's rows are links (`linkTo`), to these addresses. The task
   browser's is `/tasks` alone: it takes the conversation's column as well,
   so there is nothing beside it to name. Rouh's own row is its chat, once
   the server has said which chat that is. */
[['runsRow', ADDR_RUNS], ['briefRow', ADDR_BRIEF], ['controlRow', ADDR_CONTROL],
 ['synapseRow', ADDR_SYNAPSE], ['remindersRow', ADDR_REMINDERS], ['goalsRow', ADDR_GOALS],
 ['questsRow', ADDR_WORK], ['decisionsRow', ADDR_DECISIONS], ['actionsRow', ADDR_ACTIONS], ['crDecisions', ADDR_DECISIONS],
 ['receiptsRow', ADDR_RECEIPTS], ['nav-apps-section', ADDR_APPS], ['homeBtn', ADDR_HOME], ['helpBtn', ADDR_HANDHOLDING], ['approvalsRow', ADDR_APPROVALS], ['thoughtsRow', ADDR_THOUGHTS],
 ['boxRow', ADDR_BOX], ['watchRow', ADDR_WATCH],
 ['webRow', ADDR_WEB]].forEach(function (row) {
  var a = $(row[0]);
  if (a) linkTo(a, function () { return addrPlaceLink(row[1]); });
});
if ($('generalRow')) {
  linkTo($('generalRow'), function () {
    return CHATS && CHATS.general ? addrOf('chat', CHATS.general) : '';
  });
}

/* What the tab is called, so a bookmark and a pasted link read as the thing
   rather than as the app. The name is the one already on the screen for
   whatever `addrNow` just addressed. */
function addrName() {
  if (cardViewing()) return CARDVIEW.title || 'Card';
  // Anatomy lies over whatever else is open, as `addrOnCanvas` says, so the tab is called
  // what is in front and not Metabolism or a run left under it.
  if (settingsViewing()) {
    if (SETTINGS.section === 'trusted-contacts' && TC.open === 'grants') return 'Grants - Trusted contacts';
    var opened = SETTINGS.section === 'trusted-contacts' && TC.open && tcPerson(TC.open);
    if (opened) return (opened.name || 'Trusted contact') + ' - Trusted contacts';
    // A section is a page of its own inside its group: "Payments - Money".
    // A group with one section is that section's page, named once (Your Rouh).
    if (SETTINGS.section && anatomyOnly(SETTINGS.page) === SETTINGS.section) return settingsGroupName(SETTINGS.page);
    if (SETTINGS.section === 'ai') return $('settingsTitle').textContent + ' - Connections';
    if (SETTINGS.section) return settingsGroupName(SETTINGS.section) + ' - ' + settingsGroupName(SETTINGS.page);
    return settingsGroupName(SETTINGS.page) || 'Settings (Anatomy)';
  }
  if (ONE && ONE.viewing && ONE.selected) return addrRunName(ONE.selected);
  if (jobViewing()) return addrRunName(JOBVIEW.id);
  if (webViewing()) return 'Live browser';
  if (remindersViewing()) return 'Schedule (Clockwork)';
  if (goalsViewing()) return 'Goals';
  if (controlViewing()) return 'History';
  if (synapseViewing()) return SYNAPSE.ds && SYNAPSE.name ? SYNAPSE.name + ' - Memory (Synapse)' : 'Memory (Synapse)';
  if (runsViewing()) return RUNSVIEW.kind === 'mutation' ? 'Mutations (Changes) - Runs (Metabolism)'
    : RUNSVIEW.kind === 'chats' ? 'Chats - Runs (Metabolism)' : 'Runs (Metabolism)';
  if (briefViewing()) {
    if (BRIEF.view === 'past') return 'Past briefs';
    if (!BRIEF.view) return 'Morning brief';
    // "Morning brief, Wednesday 7 October", for one kept on another day.
    var on = new Date(BRIEF.view + 'T12:00:00Z');
    return 'Morning brief, ' + (isNaN(on.getTime()) ? BRIEF.view : on.toLocaleDateString('en-GB',
      { timeZone: 'UTC', weekday: 'long', day: 'numeric', month: 'long' }));
  }
  if (workViewing()) return WORK.id ? (WORK.title || 'Quest ' + WORK.id) + ' - Long-term projects (Quests)' : 'Long-term projects (Quests)';
  if (decisionsViewing()) return 'Decisions';
  if (actionsViewing()) return ACTS.id ? 'Action ' + ACTS.id + ' - Your part' : 'Your part';
  if (handholdingViewing()) return 'Guide';
  if (receiptsViewing()) return 'Receipts';
  if (appsViewing()) return 'Apps';
  if (homeViewing()) return 'Home automations';
  if (musicViewing()) return 'Music';
  if (dreamViewing()) return 'Dream journal';
  if (notionViewing()) return 'Import from Notion';
  if (ideasViewing()) return 'Ideas';
  if (greetingsViewing()) return 'Birthdays and name days';
  if (travelViewing()) return 'Travel';
  if (rmlViewing()) return 'Rmail';
  if (memoryViewing()) {
    if (MEMORY.group === 'told') return 'What context/rules were included - Rules';
    if (MEMORY.group === 'agents') return 'What agents start with - Rules';
    var g = ((MEMORY.data && MEMORY.data.groups) || []).filter(function (x) { return x.key === MEMORY.group; })[0];
    return g ? g.name + ' - Rules' : 'Rules';
  }
  if (approvalsViewing()) return APPROVALS.key ? (APPROVALS.name ? APPROVALS.name + ' - Approvals' : 'Approvals') : 'Approvals';
  if (sourcesViewing()) return SOURCES.title ? 'Sources - ' + SOURCES.title : 'Sources';
  if (evolutionViewing()) return EVO.page === 'parameters' ? 'Nightly build settings (Tuning) - Evolution'
    : EVO.page === 'incubator' ? (EVO.sub ? EVO.sub + (EVO.title ? ' ' + EVO.title : '') + ' - Feature ideas (Incubator)' : 'Feature ideas (Incubator)')
    : EVO.page === 'nightly' ? 'Nightly run - Evolution'
    : EVO.page === 'built' ? 'Built for you - Evolution'
    : EVO.page === 'trials' ? trialsTitle(EVO.sub, EVO.title)
    : EVO.page === 'pool' ? (EVO.sub && EVO.title ? EVO.title + ' - Shared abilities (Gene Pool)' : EVO.sub ? EVO.title || 'Shared abilities (Gene Pool)' : 'Shared abilities (Gene Pool)')
    : (EVO.title ? EVO.title + ' - Changes (Mutations)' : 'Changes (Mutations)');
  if (liveViewing()) return LIVE.space ? (LIVE.title || 'Live space') + ' - Live' : 'Live';
  if (thoughtsViewing()) return THOUGHTS.id ? 'Thought ' + THOUGHTS.id + ' - Thoughts' : 'Thoughts';
  if (notificationsViewing()) return 'Notifications';
  if (boxViewing()) return BOX.id ? 'Box ' + BOX.id + ' - Secrets (Boxes)' : 'Secrets (Boxes)';
  if (watchViewing()) return 'Watch list';
  if (offlineViewing()) return 'Offline';
  var rel = addrFolder();
  // The browser's own top, called what the breadcrumb already calls it.
  if (!rel && tasksViewing()) return CRUMB_HOME;
  if (rel) {
    // The page's own title where it has one, and otherwise the name the
    // breadcrumb is already showing, off the same `crumbLevels` the bar is
    // drawn from - so the tab and the bar can never say two different
    // things about one object. The home level is skipped: "All tasks" is
    // the top of the tree and not the name of what is loaded.
    var levels = crumbLevels(), named = '', i;
    for (i = 1; i < levels.length; i++) {
      named = levels[i].words || levels[i].name || named;
    }
    return CANVAS.title || named || rel.split('/').pop();
  }
  return '';
}

/* What the tab is called, which is also what the browser's own held Back lists each step as: the same
   row Rouh's held Back draws (`navFaces`, below), in words, "🔙 Chat history navigation · 📁 197 The
   launch · Done". The chat and what is open beside it go together when a desk shows both, the chat first
   (Petar, 23 November 2026, review 52 of the Guide, problem 343: "for rouh chat + content should be Rouh
   Chat | [Content title]. for other task chats should be just the task, because they are related"), and
   Chats on the screen is what the tab names, not the chat behind it (trial 1687). */
function addrTitle() {
  var f = navFaces();
  var main = faceWords(f.main, true);
  return f.other ? main + ' | ' + faceWords(f.other, false) : main;
}

/* ---------------------------------------------------------------- What a step is called

   Petar, 18 December 2026, of the list a held Back opens: "The history steps when I hold the back button
   should have the icons/emojis and maybe project and status. A little bit like the list of chats, just no
   toggle for subs". So every step is a face, the same parts a card of the Chats list has (app/chathome.js):
   its emoji `e`, its name `n`, where it is filed `w` (a chat's task, a task's project, a step's task), its
   state `st` (a chat's working, needs or done, a task's or a step's status) and the colour of its
   project's bar `cc`. Rouh's own list draws it as a card (app/bottombar.js); the tab, and the browser's
   own held Back, which can only show words, say it in words (`faceWords`). */

/** @typedef {{e: string, n: string, w: string, st: string, cc: string}} NavFace */

/** A state in words: a chat's, as the Chats list says it, and a task's or a step's status. */
var FACE_STATE = /** @type {Record<string, string>} */ ({ working: 'Working', needs: 'Needs you', done: 'Done',
  'in-progress': 'In progress', 'not-started': 'Not started', none: '', waiting: 'Needs you', stopped: 'Stopped' });

/** The emoji of each kind of screen, by the first part of its address: a browser shows no picture of ours. */
var FACE_ICON = /** @type {Record<string, string>} */ ({ chat: '💬', task: '📋', step: '📄', project: '📁',
  tasks: '🗂️', run: '⚙️', artifact: '🗒️', browser: '🌐', clockwork: '⏰', goals: '🎯', control: '🕘',
  synapse: '🧠', metabolism: '🏃', brief: '☀️', quests: '🗺️', decisions: '⚖️', actions: '🙋', guide: '🧭',
  receipts: '🧾', apps: '🧩', home: '🏠', music: '🎵', 'dream-journal': '🌙', notion: '📥', ideas: '💡', birthdays: '🎂', travel: '🧳', rmail: '📬', rules: '📜', 'agent-instructions': '📜', mail: '✉️',
  sources: '📚', evolution: '🧬', live: '📡', link: '📡', thoughts: '💭', notifications: '🔔', box: '🔐',
  watch: '👀', offline: '📴', settings: '⚙️', anatomy: '⚙️' });

/** Words cut to `max`, at a word where one is near. @param {string} s @param {number} max */
function faceCut(s, max) {
  s = String(s || '').replace(/\s+/g, ' ').trim();
  if (s.length <= max) return s;
  var cut = s.slice(0, max - 1), sp = cut.lastIndexOf(' ');
  return (sp > max * 0.6 ? cut.slice(0, sp) : cut).replace(/[\s,.;:-]+$/, '') + '…';
}

/** A name split into the emoji it starts with and its words, as the Chats list splits a chat's
    (`chLead`, app/chathome.js). @param {string} title */
function faceLead(title) {
  var m = /^((?:\p{Extended_Pictographic}|\p{Regional_Indicator}{2})(?:\uFE0F|\u20E3|[\u{1F3FB}-\u{1F3FF}]|\u200D\p{Extended_Pictographic}\uFE0F?)*)\s+(\S[\s\S]*)$/u.exec(String(title || '').trim());
  return m ? { emoji: m[1], words: m[2] } : { emoji: '', words: String(title || '').trim() };
}

/** A face said in words: the whole of it, or (`whole` false) its emoji and name only, for the second of two.
    @param {NavFace} f @param {boolean} whole */
function faceWords(f, whole) {
  var head = (f.e ? f.e + ' ' : '') + faceCut(f.n, whole ? 48 : 32);
  if (!whole) return head;
  return [head, faceCut(f.w, 28), FACE_STATE[f.st] || ''].filter(Boolean).join(' · ');
}

/** The project a task is filed in: its name and the colour of its bar. @param {string} rel @param {any} [t] */
function faceProject(rel, t) {
  var p = t && t.folder_id ? projectById(t.folder_id) : null;
  if (!p) {
    var up = String(rel || '').split('/').slice(0, -1).join('/');
    var all = wsProjects();
    for (var i = 0; i < all.length && up; i++) if (all[i].folder === up) { p = all[i]; break; }
  }
  return p ? String(p.name || '') : '';
}

/** A task by its number and name, in its project, with its status. @param {string} rel */
function faceTask(rel) {
  var t = null, all = (WS && WS.tasks) || [];
  for (var i = 0; i < all.length; i++) if (all[i].rel === rel) { t = all[i]; break; }
  var d = CANVAS.taskData && CANVAS.taskData.rel === rel ? CANVAS.taskData : null;
  var m = /^(\d+)\./.exec(String(rel || '').split('/').pop() || '');
  var num = t && t.number != null ? String(t.number) : d && d.number != null ? String(d.number) : m ? m[1] : '';
  var name = (t && t.name) || (d && d.name) || (CANVAS.task === rel && !CANVAS.step ? addrName() : '')
    || String(rel || '').split('/').pop().replace(/^[\d-]+\./, '').replace(/[-_]/g, ' ');
  if (num && name.indexOf(num + ' ') !== 0) name = num + ' ' + name;
  var said = (d && d.color && shared.chColour ? shared.chColour(String(d.color)) : '')
    || (shared.chTaskColour ? shared.chTaskColour(rel) : '');
  return { e: (t && t.icon) || (d && d.icon) || FACE_ICON.task, n: name, w: faceProject(rel, t) || (d && d.project) || '', st: String((t && t.status) || (d && d.status) || ''), cc: said };
}

/** What is open on the canvas, as a face. */
function facePlace() {
  var on = addrOnCanvas(), kind = on.split('?')[0].split('/')[1] || '';
  var name = addrName() || '';
  if (kind === 'task' && CANVAS.task) {
    var task = faceTask(CANVAS.task);
    if (!CANVAS.step) return task;
    // A page of an item by its own name, and the item's page that is called what the item is, as the item.
    if (!/^\d+(-\d+)*\./.test(CANVAS.step.split('/').pop() || '')) {
      if (!name || task.n === name || task.n.replace(/^\d+ /, '') === name) return task;
      return { e: FACE_ICON.step, n: name, w: task.n, st: '', cc: task.cc };
    }
    var row = crumbStepRow();
    var num = row ? String(row.number || '') : CANVAS.step.split('/').pop().split('.')[0];
    var title = (row && row.title) || name;
    return { e: (row && row.icon) || FACE_ICON.step, n: (num && title.indexOf(num) !== 0 ? num + ' ' : '') + title,
      w: task.n, st: String((row && (row.status || row.state)) || ''), cc: task.cc };
  }
  if (kind === 'run') {
    var id = ONE && ONE.viewing && ONE.selected ? ONE.selected : JOBVIEW.id;
    var run = ONE && ONE.runs ? ONE.runs[id] : null, st = String((run && run.state) || '');
    return { e: FACE_ICON.run, n: name, w: '', st: /^(running|working|started)$/.test(st) ? 'working' : st === 'done' ? 'done' : '', cc: '' };
  }
  return { e: FACE_ICON[kind] || '📄', n: name || 'Rouh', w: '', st: '', cc: '' };
}

/** A chat as the Chats list shows it: its own emoji and name, the task it is filed in or its project, and
    its state. A task's own conversation is the task. @param {any} chat */
function faceChat(chat) {
  if (chat.id !== CHATS.general && addrIsTasksOwn(chat) && !(chat.titled && chat.title)) return faceTask(chat.task);
  var lead = faceLead(railName(chat));
  var said = shared.chSays ? shared.chSays(chat.id) : null;
  var st = CHATS.answering && CHATS.answering.indexOf(chat.id) >= 0 ? 'working' : said ? said.state : '';
  var where = '';
  if (chat.task) {
    var t = faceTask(chat.task);
    where = chat.number != null && chat.task_title ? chat.number + ' ' + chat.task_title : t.n;
  } else if (chat.folder_id) {
    var p = projectById(chat.folder_id);
    where = p ? String(p.name || '') : '';
  }
  return { e: lead.emoji || FACE_ICON.chat, n: lead.words || 'New chat', w: where, st: st || '',
    cc: (said && said.color) || (chat.task && shared.chTaskColour ? shared.chTaskColour(chat.task) : '') };
}

/** What the screen is, as one face and, at a desk with a chat beside something else, the other beside it.
    On a phone it is the side being looked at. @returns {{main: NavFace, other: NavFace | null}} */
function navFaces() {
  var chat = CHATS && CHATS.active ? chatById(CHATS.active) : null;
  var place = null;
  try {
    if (addrOnCanvas() && (narrow() || canvasShown())) place = facePlace();
  } catch (err) { place = null; }
  if (addrListShowing()) {
    // On a phone the list is the chat side's, so while the other side is being looked at the step is what
    // is open there. Named Chats, every page opened over the list was called the same and Back passed over
    // them all as one screen settling (Petar, 19 December 2026: "hosting an html page of a task does not
    // add to the history stack").
    if (narrow() && place && navPaneNow() === 'canvas') return { main: place, other: null };
    return { main: { e: FACE_ICON.chat, n: 'Chats', w: '', st: '', cc: '' }, other: narrow() ? null : place };
  }
  var talk = chat ? faceChat(chat) : null;
  if (!place) return { main: talk || { e: '', n: 'Rouh', w: '', st: '', cc: '' }, other: null };
  if (!talk || !addrChatIsShowing() || addrIsTheChats(addrFolder(), chat)) return { main: place, other: null };
  if (narrow()) return { main: navPaneNow() === 'chat' ? talk : place, other: null };
  if (talk.n === place.n) return { main: talk, other: null };
  return { main: talk, other: place };
}

/* What a run is called: what the one program says about it where that has
   arrived, and otherwise what its card in the rail already says. The two
   are asked in that order because the program's detail is fetched after the
   run is opened, and the tab should not be called "Run" for the half second
   in between. */
function addrRunName(id) {
  var run = ONE && ONE.runs ? ONE.runs[id] : null, rec = taskRecs[id];
  return (run && run.title) || (rec && (rec.title || rec.brief)) || 'Run';
}

var addrSoon = null;

function addrTouch() {
  if (addrSoon) return;
  addrSoon = setTimeout(function () { addrSoon = null; addrShow(); }, 0);
}

function addrShow() {
  // The drawer's own entry is coming off the history: written now, this
  // would go on top of it and come off with it (`drawerHistory`). It is
  // written the moment that is done.
  if (drawerUnwinding()) return;
  if (ADDR.wanted || RUN_WANTED) return;
  /* Every panel over the canvas is a place with an address of its own now.
     Memory, the Rules page, was the last one held on the conversation it was
     opened over, with no address of its own, until 29 October 2026, when its
     groups were each given one (Petar's B2: Back, a reload and Cmd-click work);
     `addrOnCanvas` names it like every other place. Settings was a panel like
     it until 30 September 2026 (fr_59e04ad20ac8). */
  var want = addrNow();
  // Nothing is on the screen yet, which is the moment between the page
  // loading and the server saying which chat is active. The bar is left
  // exactly as it is: writing `/` here would settle the page on the front
  // door, and the real address a heartbeat later would then be pushed on
  // top of it, leaving a dead entry that Back lands on and nothing happens.
  //
  // Unless the page is at the front door, where `/` is not a moment on the
  // way to an address: it is the address, nothing is open, and the bar and
  // the tab say exactly that. Settling on it is also what makes the next
  // thing opened a step forward, so Back comes back here (see 10g).
  if (!want) return;
  if (want === '/' && !ADDR.front) return;
  var handshake = ADDR.early && !!(CHATS && CHATS.active);
  if (handshake) ADDR.early = false;
  var here = location.pathname + (location.search || '');
  if (want !== here) {
    try {
      var overDrawer = drawerEntryTaken();
      // Each entry carries its place in this tab's trail (`NAV`, below). The drawer's entry the new
      // address takes over sits one past the screen under it, so that write is a step forward too.
      if (ADDR.settled && !ADDR.replace && !overDrawer && !handshake && !navTraveling()) history.pushState(navStep(want), '', want);
      else history.replaceState(overDrawer ? navStep(want) : navStay(want), '', want);
    } catch (err) { return; }
  }
  ADDR.at = want;
  ADDR.settled = true;
  ADDR.replace = false;
  navMark(want);
  // The first address written while a task's conversation is on its way is
  // the half its arrival writes over; a different one after it is another
  // press altogether, and that one is kept.
  if (ADDR.thread) {
    if (!ADDR.half) ADDR.half = want;
    else if (ADDR.half !== want) { ADDR.thread = ''; ADDR.half = ''; }
  }
  document.title = addrTitle();
  navNamed(want);
  // The bar at the foot of a phone names what is open (app/bottombar.js).
  document.dispatchEvent(new CustomEvent('rouh:bbar'));
  var shownTo = ADDR_SHOWN || [];
  for (var h = 0; h < shownTo.length; h++) {
    try { shownTo[h](want, addrOnCanvas(), addrName()); } catch (err) {}
  }
}

/* ---------------------------------------------------------------- Back and Forward

   Petar, 17 December 2026: "I constantly switch between different things - pages, chats, etc. ... because
   I am juggling so many things, I feel like I sometimes need back button. And accordingly forward
   button." The history above already holds one entry for every screen the person moves to, and only
   for that (a scroll, a menu, a sheet or a message sent writes no address), so Back and Forward are
   that history and nothing else: the buttons (app/bottombar.js), Alt+Left and Alt+Right, a mouse's side
   buttons, a phone's swipe and the browser's own Back all move through the same entries, and the
   page goes where the address then names (`popstate`, above).

   What the browser does not tell a page is where in that history the tab stands, what each entry was
   called or how far down it was read. So each entry Rouh writes carries its place in its state (`rn`),
   and this tab keeps the rest beside it, in the tab's own storage (it is the tab's history, so another
   tab has its own): the address, the name the tab had, when it was last on the screen, and where each
   of its scrolling parts stood, read only from the person's own scrolling, so a screen being drawn
   anew never writes over where they were. Back to an entry scrolls its parts back there. A screen's
   own "Back to <name>" in its head (`screen_back`, app/new_here.js) reads the entry before from here
   and goes there the same way, so there is one history, never two. */
var NAV_KEY = 'rouh.navTrail';
/** How many entries behind the one on the screen are kept, and how many the held Back lists. */
var NAV_KEEP = 60;
var NAV_SHOWN = 15;
/** @typedef {{p: string, n: string, at: number, s: Record<string, number>, pane?: string, e?: string, w?: string, st?: string, cc?: string, o?: string, f?: {at: string, s: NavSpot}, j?: number}} NavEntry */
/** Where a page of the workspace was read to, as the page itself says it (`pages.place_script`).
    @typedef {{y: number, k: string, ids: string[]}} NavSpot */
/** @typedef {{cur: number, top: number, list: Record<string, NavEntry>}} NavTrail */

/* Kept past a reload, and past the app being closed (Petar, 19 December 2026: "Every time I refresh or
   reload the page, it loses the history. Should be more persistent. At least local storage for like 20
   items"). The tab's own storage holds its trail while the tab lives; this device's storage holds the
   last `NAV_STORE` screens of each tab as well, under the tab's own name (`NAV_TAB`), so two tabs never
   write over each other's. A page that starts with no history of its own (a phone's app opened again, a
   reload that began the page afresh) takes back its own tab's trail, or the newest one on this device,
   and the browser's history is written again from it, so Back, the phone's swipe and the held list all
   reach those screens as before. One device's only: nothing of it goes anywhere else. */
var NAV_STORE = 20;
var NAV_STORE_KEY = 'rouh.navTrails';
var NAV_TAB_KEY = 'rouh.navTab';
/** The place the phone app's page was sent back to, said once by the page that signs it in. */
var NAV_AGAIN_KEY = 'rouh.navAgain';
/** How long a trail is worth taking back, and how long a tab that says nothing is still taken to be open. */
var NAV_STORE_DAYS = 7;
var NAV_ALIVE_MS = 90000;
/** @type {string} */
var NAV_TAB = '';
/** The page was loaded again onto an entry of this tab's (a reload): its side and places are put back. */
var NAV_BACK_AGAIN = false;
/** The phone app began this page again, at the screen it had been on: the person did not leave it. */
var NAV_APP_AGAIN = false;
/** @type {NavTrail} */
var NAV = navLoad();

/** @returns {Record<string, {at: number, live: number, shut: boolean, trail: NavTrail}>} */
function navStored() {
  try {
    var got = JSON.parse(localStorage.getItem(NAV_STORE_KEY) || 'null');
    return got && typeof got === 'object' && got.tabs && typeof got.tabs === 'object' ? got.tabs : {};
  } catch (err) { return {}; }
}

/** The last `NAV_STORE` screens up to the one on the screen, and what is ahead of it, renumbered from 0.
    @param {NavTrail} t @param {boolean} ahead */
function navTrim(t, ahead) {
  /** @type {NavTrail} */
  var out = { cur: 0, top: 0, list: {} };
  var from = Math.max(0, t.cur - NAV_STORE + 1), to = ahead ? Math.min(t.top, t.cur + NAV_STORE) : t.cur, n = 0;
  for (var i = from; i <= to; i++) {
    var e = t.list[i];
    if (!e || typeof e.p !== 'string') continue;
    out.list[n] = e;
    if (i <= t.cur) out.cur = n;
    out.top = n;
    n++;
  }
  return out;
}

/** Whether an address taken back still names a screen of Rouh's: a path of this origin it can read. @param {string} p */
function navResolves(p) {
  if (typeof p !== 'string' || p.charAt(0) !== '/' || p.charAt(1) === '/') return false;
  var path = p.split('?')[0].split('#')[0], q = p.indexOf('?') >= 0 ? p.slice(p.indexOf('?')).split('#')[0] : '';
  if (/^\/(login|logout|accounts|api|a|static|workspace|internal|m)\//.test(path + '/')) return false;
  if (path === '/') return true;
  try { return !!addrRead(path, q); } catch (err) { return true; }
}

function navLoad() {
  var st = history.state, tab = '', mine = null;
  try { tab = sessionStorage.getItem(NAV_TAB_KEY) || ''; } catch (err) {}
  try { mine = JSON.parse(sessionStorage.getItem(NAV_KEY) || 'null'); } catch (err) {}
  if (!(mine && mine.list && typeof mine.top === 'number')) mine = null;
  var tabs = navStored(), now = Date.now();
  // The tab's name came with a copy of another tab that is still open (a duplicated tab): its own from here.
  var fresh = !st || typeof st.rn !== 'number';
  var other = tab && tabs[tab] && !tabs[tab].shut && now - tabs[tab].live < NAV_ALIVE_MS;
  if (!tab || (fresh && other)) tab = 't' + now.toString(36) + Math.random().toString(36).slice(2, 7);
  NAV_TAB = tab;
  try { sessionStorage.setItem(NAV_TAB_KEY, tab); } catch (err) {}
  if (!fresh) {
    NAV_BACK_AGAIN = true;
    if (mine) { mine.cur = st.rn; return mine; }
    var kept = tabs[tab] && tabs[tab].trail;
    if (kept && kept.list && kept.list[st.rn]) return { cur: st.rn, top: Math.max(st.rn, kept.top), list: kept.list };
    return { cur: st.rn, top: st.rn, list: {} };
  }
  // A page with no history of its own. Opened from a link in another of Rouh's pages it starts its own,
  // as any new tab does; otherwise it takes back this tab's trail, or the newest one on this device.
  // The newest, whether or not its tab still looks open: a phone's app swiped away never says it closed,
  // so the trail it left looks open for a while, and an app opened again at once found nothing (Petar,
  // 19 December 2026: "I just closed the app and reopened it. Lost the history"). One still open is copied,
  // never shared, so two tabs open at once each go on with their own; one that said it closed is taken over.
  var linked = false;
  try {
    var ref = document.referrer ? new URL(document.referrer) : null;
    linked = !!ref && ref.origin === location.origin && !(tabs[tab]) &&
      !/^\/(login|logout|accounts)(\/|$)/.test(ref.pathname);
  } catch (err) {}
  var back = mine && !other ? mine : tabs[tab] && !other ? tabs[tab].trail : null;
  if (!back && !linked) {
    var keys = Object.keys(tabs), bestAt = 0, bestKey = '';
    for (var k = 0; k < keys.length; k++) {
      var t = tabs[keys[k]];
      if (!t || !t.trail || now - t.at > NAV_STORE_DAYS * 86400000) continue;
      if (t.at > bestAt) { bestAt = t.at; back = t.trail; bestKey = keys[k]; }
    }
    // Taken over by this tab, under its own name, when the tab it came from is gone: the next new tab
    // does not get it a second time.
    var was = bestKey ? tabs[bestKey] : null;
    if (was && (was.shut || now - was.live >= NAV_ALIVE_MS)) {
      delete tabs[bestKey];
      try { localStorage.setItem(NAV_STORE_KEY, JSON.stringify({ v: 1, tabs: tabs })); } catch (err) {}
    }
  }
  return navRebuild(back);
}

/** The browser's history written again from a trail taken back: each of its screens an entry, and the
    address the page was opened at the last of them (the same entry when it is the one it was last on).
    @param {NavTrail | null} back */
function navRebuild(back) {
  var here = location.pathname + (location.search || '');
  var hash = location.hash || '';
  /** @type {NavEntry[]} */
  var steps = [];
  if (back && back.list) {
    var t = navTrim(back, false);
    for (var i = 0; i <= t.cur; i++) if (t.list[i] && navResolves(t.list[i].p)) steps.push(t.list[i]);
  }
  // Two screens in a row with the same address are one.
  steps = steps.filter(function (e, i) { return !i || steps[i - 1].p !== e.p; });
  /** @type {NavEntry | null} */
  var again = null;
  if (steps.length && steps[steps.length - 1].p === here) again = steps.pop() || null;
  // The phone app's page begun again where it was (`_where_it_was` in rouh/web/mobile.py): that screen, with its
  // side and the places it was read to, as after a reload.
  var asked = '';
  try { asked = sessionStorage.getItem(NAV_AGAIN_KEY) || ''; sessionStorage.removeItem(NAV_AGAIN_KEY); } catch (err) {}
  NAV_APP_AGAIN = asked === here;
  if (!NAV_APP_AGAIN) again = null;
  NAV_BACK_AGAIN = !!again;
  if (!steps.length && !again) return { cur: 0, top: 0, list: {} };
  /** @type {NavTrail} */
  var out = { cur: 0, top: 0, list: {} };
  try {
    steps.forEach(function (e, i) {
      out.list[i] = e;
      if (i === 0) history.replaceState({ rn: 0 }, '', e.p);
      else history.pushState({ rn: i }, '', e.p);
    });
    var n = steps.length;
    out.list[n] = again || { p: here, n: '', at: Date.now(), s: {} };
    if (n) history.pushState({ rn: n }, '', here + hash);
    else history.replaceState({ rn: 0 }, '', here + hash);
    out.cur = n;
    out.top = n;
  } catch (err) {
    try { history.replaceState({ rn: 0 }, '', here + hash); } catch (e2) {}
    return { cur: 0, top: 0, list: {} };
  }
  try { sessionStorage.setItem(NAV_KEY, JSON.stringify(out)); } catch (err) {}
  return out;
}

/** Set as the page goes away, and cleared only if it comes back: a page being left says it is hidden after
    it says it is gone, and that must not make it open again. */
var NAV_GONE = false;
/** This tab's trail on this device, and whether the tab is still open. */
function navStore() {
  try {
    var tabs = navStored(), now = Date.now();
    tabs[NAV_TAB] = { at: now, live: now, shut: NAV_GONE, trail: navTrim(NAV, true) };
    // A few tabs' worth, newest first.
    var keys = Object.keys(tabs).sort(function (a, b) { return (tabs[b].at || 0) - (tabs[a].at || 0); });
    keys.slice(6).forEach(function (k) { delete tabs[k]; });
    localStorage.setItem(NAV_STORE_KEY, JSON.stringify({ v: 1, tabs: tabs }));
  } catch (err) {}
}
// Said once a minute while the tab is open, and once more as it closes, so another page can tell a tab
// still open (whose trail it copies) from one closed (whose trail it takes over).
window.setInterval(function () { if (!document.hidden) navStore(); }, 30000);
window.addEventListener('pagehide', function () { NAV_GONE = true; navStore(); });
window.addEventListener('pageshow', function (e) { if (e.persisted) { NAV_GONE = false; navStore(); } });
document.addEventListener('visibilitychange', function () { if (!NAV_GONE) navStore(); });

function navSave() {
  try { sessionStorage.setItem(NAV_KEY, JSON.stringify(NAV)); } catch (err) {}
  navStore();
}
var navSaveTimer = 0;
function navSaveSoon() {
  if (navSaveTimer) return;
  navSaveTimer = window.setTimeout(function () { navSaveTimer = 0; navSave(); }, 400);
}

/** The state of a new entry, one step on from the screen: what was ahead of it is gone, as in the browser.
    @param {string} want */
function navStep(want) {
  var i = NAV.cur + 1;
  Object.keys(NAV.list).forEach(function (k) { if (+k >= i || +k < i - NAV_KEEP) delete NAV.list[k]; });
  NAV.cur = i;
  NAV.top = i;
  NAV.list[i] = { p: want, n: '', at: Date.now(), s: {}, pane: navPaneNow() };
  navSave();
  return { rn: i };
}

/** The state of the entry on the screen, written over with a new address: the same place in the trail.
    @param {string} want */
function navStay(want) {
  var st = history.state;
  var i = st && typeof st.rn === 'number' ? st.rn : NAV.cur;
  NAV.cur = i;
  var was = NAV.list[i];
  NAV.list[i] = { p: want, n: was ? was.n : '', at: Date.now(), s: was ? was.s : {}, pane: was ? was.pane : navPaneNow() };
  if (was && was.f) NAV.list[i].f = was.f;
  if (was && was.j) NAV.list[i].j = was.j;
  navSave();
  return Object.assign({}, st && typeof st === 'object' && !st.rouhDrawer ? st : {}, { rn: i });
}

/** An entry takes the face of the screen on it (`navFaces`): its name and the rest, and `o`, what was
    beside it, in words. @param {NavEntry} e */
function navFaceTo(e) {
  var f;
  try { f = navFaces(); } catch (err) { f = { main: { e: '', n: 'Rouh', w: '', st: '', cc: '' }, other: null }; }
  e.n = f.main.n || 'Rouh';
  e.e = f.main.e;
  e.w = f.main.w;
  e.st = f.main.st;
  e.cc = f.main.cc;
  e.o = f.other ? faceWords(f.other, false) : '';
}

/** The address is settled and the tab named: the entry on the screen takes both.
    @param {string} want */
function navNamed(want) {
  var st = history.state;
  // An entry written by something else here without its place (the front door's, a reload on the
  // drawer's) is given the place the trail says the tab is at.
  if (!st || st.rn !== NAV.cur) {
    if (st && st.rouhDrawer) return;
    try { history.replaceState(Object.assign({}, st && typeof st === 'object' ? st : {}, { rn: NAV.cur }), '', location.href); } catch (err) {}
  }
  var e = NAV.list[NAV.cur] || (NAV.list[NAV.cur] = { p: want, n: '', at: 0, s: {} });
  e.p = want;
  navFaceTo(e);
  e.at = Date.now();
  navSave();
  navTell();
}

/* What names a step often arrives after the step is written: the task list, a task's steps, the chats and
   what the Chats list says of them. When it does, the step on the screen and the tab are named again, the
   address left as it is, so a step is never left called by its bare folder. Only while the address is
   settled on the entry it names: written over any other, the name would go to the wrong step. */
var navRenameSoon = 0;
function navRename() {
  if (navRenameSoon) return;
  navRenameSoon = window.setTimeout(function () {
    navRenameSoon = 0;
    var e = NAV.list[NAV.cur];
    if (!e || !ADDR.settled || ADDR.wanted || location.pathname + location.search !== e.p) return;
    var was = (e.e || '') + e.n + (e.w || '') + (e.st || '') + (e.cc || '') + (e.o || '');
    navFaceTo(e);
    var title = addrTitle();
    if (document.title !== title) {
      document.title = title;
      // The bar at the foot of a phone names what is open the same way, so it is told too.
      document.dispatchEvent(new CustomEvent('rouh:bbar'));
    }
    if ((e.e || '') + e.n + (e.w || '') + (e.st || '') + (e.cc || '') + (e.o || '') !== was) { navSave(); navTell(); }
  }, 120);
}

/* Back or Forward happened, from anywhere: the tab is now at that entry, and its parts scroll back to
   where they were read to. */
function navArrived() {
  var st = history.state;
  if (!st || typeof st.rn !== 'number') return;
  NAV_TRAVEL = { at: Date.now(), input: NAV_INPUT };
  NAV.cur = st.rn;
  if (st.rn > NAV.top) NAV.top = st.rn;
  navSave();
  navTell();
  var e = NAV.list[st.rn];
  if (e) navRestore(e.s || {}, e.pane || '');
  NAV_PLACE = e && e.f ? { f: e.f, at: Date.now() } : null;
  placeSend();
}

/* Where a page of the workspace was read to. The page is in a frame of its own origin, so nothing here can
   read or move its scroll: it says where it is itself, and is asked to go back there (`pages.place_script`).
   A reference followed inside a page (a footnote's number) is a step of the history, with the page's own
   address on it, so every Back there is goes to the words it was pressed in: Maria, 16 December 2026, "I
   click on the reference and then I cannot go back to the exact place i was on". */
/** @type {{f: {at: string, s: NavSpot}, at: number} | null} */
var NAV_PLACE = null;
/** A page opened by a reference in another page offers the way back too. When it was pressed. */
var NAV_REF = 0;

function placeSend() {
  var frame = tasksFrame();
  if (!NAV_PLACE || Date.now() - NAV_PLACE.at > 10000 || !frame || CANVAS.at !== NAV_PLACE.f.at) return;
  try { frame.contentWindow.postMessage({ type: 'rouh-frame-place', spot: NAV_PLACE.f.s }, '*'); } catch (err) {}
}

/** @param {any} s @returns {NavSpot | null} */
function placeRead(s) {
  if (!s || typeof s.y !== 'number' || !(s.y >= 0 && s.y < 1e8)) return null;
  return { y: s.y, k: String(s.k || '').slice(0, 300),
    ids: (Array.isArray(s.ids) ? s.ids : []).slice(0, 8).map(function (/** @type {any} */ i) { return String(i).slice(0, 200); }) };
}

/** What the page on the canvas says of its place. @param {any} m */
function placeFrom(m) {
  if (m.ready) { placeSend(); return; }
  var e = NAV.list[NAV.cur];
  if (!e || ADDR.wanted) return;
  if (m.back) {
    // The step the reference made, taken back: whatever the browser's own Back would do.
    if ((e.j || NAV_REF) && NAV.list[NAV.cur - 1]) { NAV_REF = 0; history.back(); }
    return;
  }
  var spot = placeRead(m.spot);
  if (!spot) return;
  NAV_PLACE = null;
  NAV_INPUT++;
  e.f = { at: CANVAS.at, s: spot };
  if (m.ref) NAV_REF = Date.now();
  if (m.jump && ADDR.settled && !(history.state && history.state.rouhDrawer)) {
    var here = location.pathname + (location.search || '');
    try { history.pushState(navStep(here), '', here); } catch (err) { return; }
    var n = NAV.list[NAV.cur];
    n.n = e.n; n.e = e.e; n.w = e.w; n.st = e.st; n.cc = e.cc; n.o = e.o;
    n.j = 1;
    navTell();
  }
  navSaveSoon();
}

/** Whether the page now being opened was opened by a reference in the one before. */
function placeRef() { return Date.now() - NAV_REF < 10000; }

/* On a phone one side shows at a time, the chat or what is open, and which is not in the address. An
   entry keeps the side the person was looking at, so Back to a page read beside a chat shows the page,
   not the chat the address also names. */
function navPaneNow() {
  var app = $('app');
  return (app && app.getAttribute('data-pane')) || '';
}
if (window.MutationObserver && $('app')) {
  new MutationObserver(function () {
    // While a screen reached by Back is settling, the side is the entry's, not a new choice.
    if (navTraveling()) return;
    var e = NAV.list[NAV.cur];
    if (e && navPaneNow()) {
      e.pane = navPaneNow();
      // On a phone the side being looked at is what the step is (`navFaces`), so the step and the tab are
      // named again: the address does not change when only the side does. A moment later, not now: a side
      // turned by a press that also opens something is followed by that thing's own step, and named now,
      // the step being left would take the new thing's name (a chat's step called All tasks).
      if (narrow()) window.setTimeout(navRename, 300);
      navSaveSoon();
    }
  }).observe(/** @type {HTMLElement} */ ($('app')), { attributes: true, attributeFilter: ['data-pane'] });
}

/* A screen reached by Back or Forward often settles in more than one write (the page, then the chat
   beside it). Each is the same entry being arrived at, never a step on, until the person presses, types
   or scrolls something themselves: a step written then would take away every screen ahead. */
var NAV_TRAVEL = { at: 0, input: -1 };
function navTraveling() { return Date.now() - NAV_TRAVEL.at < 2500 && NAV_INPUT === NAV_TRAVEL.input; }

function navTell() { document.dispatchEvent(new CustomEvent('rouh:nav')); }

/* An entry by the same name as the one beside it is the same screen settling (the Guide's front, then
   its path), not a screen of its own: Back and Forward pass over it, and the list names it once. */

/** How many entries away the next screen is, back (-1) or forward (1), or 0 when there is none.
    @param {number} dir */
function navNext(dir) {
  var way = dir < 0 ? -1 : 1, here = NAV.list[NAV.cur], name = here ? here.n : '';
  // A reference followed inside a page is a step of its own, though the page is the same (`placeFrom`).
  var jumped = way < 0 ? here : NAV.list[NAV.cur + 1];
  if (jumped && jumped.j && NAV.list[NAV.cur + way] && NAV.cur + way <= NAV.top) return way;
  for (var d = way; Math.abs(d) <= NAV_KEEP; d += way) {
    var e = NAV.list[NAV.cur + d];
    if (!e || NAV.cur + d < 0 || NAV.cur + d > NAV.top) return 0;
    if (!name || e.n !== name || navParts(e.p, NAV.list[NAV.cur].p)) return d;
  }
  return 0;
}

/** Two pages of one explainer, each at its own address in the step's folder: one name, and still two places
    to go between. The folder's own address and `index.html` are its first page. @param {string} a @param {string} b */
function navParts(a, b) {
  var bare = function (/** @type {string} */ p) { return p.split(/[?#]/)[0].replace(/\/(index\.html)?$/, ''); };
  var x = bare(a), y = bare(b), up = function (/** @type {string} */ p) { return p.slice(0, p.lastIndexOf('/')); };
  if (x === y || x.indexOf('/task/') !== 0 || y.indexOf('/task/') !== 0) return false;
  var part = function (/** @type {string} */ p) { return /^[A-Za-z][A-Za-z0-9_-]*$/.test(p.slice(p.lastIndexOf('/') + 1)); };
  return up(x) === up(y) ? part(x) && part(y) : (up(x) === y && part(x)) || (up(y) === x && part(y));
}

/** What the next screen that way is called, or "" when it is a place in the one being read. @param {number} way */
function navNextName(way) {
  var d = navNext(way), here = NAV.list[NAV.cur], e = NAV.list[NAV.cur + d];
  return !d || !e || !here || e.n === here.n ? '' : e.n || e.p;
}

/** Whether there is a screen to go to, back (-1) or forward (1). @param {number} dir */
function navCan(dir) { return navNext(dir) !== 0; }

/** The screen `delta` screens away (-1 the one before), if this tab knows it. @param {number} delta */
function navEntry(delta) {
  var list = navList(delta < 0 ? -1 : 1), it = list[Math.abs(delta) - 1];
  return it ? NAV.list[NAV.cur + it.delta] || null : null;
}

/** Go back (negative) or forward to an entry `delta` away, as the browser's own buttons would; -1 and 1
    are the next screen that way. @param {number} delta */
function navGo(delta) {
  if (delta === -1 || delta === 1) delta = navNext(delta);
  var i = NAV.cur + delta;
  if (!delta || i < 0 || i > NAV.top || !NAV.list[i]) return false;
  history.go(delta);
  return true;
}

/** The screens behind the one on the screen, nearest first (`way` -1), or ahead of it (1), named.
    @param {number} way */
function navList(way) {
  /** @type {{delta: number, n: string, p: string, at: number, e: string, w: string, st: string, cc: string, o: string}[]} */
  var out = [];
  var here = NAV.list[NAV.cur], last = here ? (here.e || '') + (here.n || here.p) : '';
  for (var d = way; Math.abs(d) <= NAV_KEEP && out.length < NAV_SHOWN; d += way) {
    var e = NAV.list[NAV.cur + d];
    if (!e) break;
    var n = e.n || e.p;
    if ((e.e || '') + n === last) continue;
    last = (e.e || '') + n;
    out.push({ delta: d, n: n, p: e.p, at: e.at, e: e.e || '', w: e.w || '', st: e.st || '', cc: e.cc || '', o: e.o || '' });
  }
  return out;
}

/* Where each part was scrolled to. Only the person's own scrolling counts: a wheel, a finger, the
   scrolling keys, or the scrollbar held; a press anywhere else ends it, so the screen a press opens,
   drawn into the same part from its top, never writes over the place left behind. */
var NAV_USER = 0;
/** Counts every press, key, wheel and finger: a scroll back that is under way stops at the next one. */
var NAV_INPUT = 0;
var NAV_SCROLL_KEYS = { ArrowUp: 1, ArrowDown: 1, PageUp: 1, PageDown: 1, Home: 1, End: 1, ' ': 1 };
function navUserScrolls() { NAV_USER = Date.now(); NAV_INPUT++; }
/** @param {Window} win */
function navWatch(win) {
  win.addEventListener('wheel', navUserScrolls, { capture: true, passive: true });
  win.addEventListener('touchmove', navUserScrolls, { capture: true, passive: true });
  win.addEventListener('keydown', function (e) {
    if (NAV_SCROLL_KEYS[/** @type {keyof typeof NAV_SCROLL_KEYS} */ (e.key)]) navUserScrolls();
    navKey(e);
  }, true);
  win.addEventListener('pointerdown', function (e) {
    var t = e.target;
    NAV_INPUT++;
    // Held on a scrollbar: the press lands on the part that scrolls itself.
    if (t instanceof Element && t.scrollHeight > t.clientHeight + 1 && e.offsetX > t.clientWidth) navUserScrolls();
    else NAV_USER = 0;
  }, true);
}
navWatch(window);

/* Alt+Left and Alt+Right, wherever the focus is: in the page, or in a page of the workspace in its frame
   (the task browser puts it in its filter box). A box being typed in keeps them (a word at a time on a
   Mac), unless it is empty. */
/** @param {KeyboardEvent} e */
function navKey(e) {
  if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.isComposing || e.defaultPrevented) return;
  if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
  var t = /** @type {any} */ (e.target);
  if (t && (t.isContentEditable || (/^(INPUT|TEXTAREA)$/.test(t.tagName) && t.value))) return;
  e.preventDefault();
  navGo(e.key === 'ArrowLeft' ? -1 : 1);
}

/** A name for a part that scrolls, found again on the same screen: its id, or its class under the
    nearest id. @param {Element} t */
function navPartKey(t) {
  if (t.id) return '#' + CSS.escape(t.id);
  var cls = (t.classList && t.classList[0]) ? '.' + CSS.escape(t.classList[0]) : t.tagName.toLowerCase();
  var up = t.parentElement ? t.parentElement.closest('[id]') : null;
  return up ? '#' + CSS.escape(up.id) + ' ' + cls : cls;
}

/** @param {Event} e @param {HTMLIFrameElement | null} frame */
function navScrolled(e, frame) {
  if (!NAV_USER || Date.now() - NAV_USER > 1500) return;
  var t = e.target, doc = frame ? frame.contentDocument : document;
  if (!doc) return;
  var part = t === doc || t === doc.documentElement || t === doc.body ? doc.scrollingElement : t;
  if (!part || typeof (/** @type {any} */ (part)).scrollTop !== 'number') return;
  // Never the conversation: a chat always opens at its very end (Petar, 27 December 2026: "the chat doesn't load at
  // the very end. I have to always scroll to the bottom manually"), and put back here it fought with that.
  if (/** @type {Element} */ (part).id === 'transcript') return;
  var key = frame ? 'frame|' + navPartKey(frame) : (part === document.scrollingElement ? 'page' : navPartKey(/** @type {Element} */ (part)));
  var entry = NAV.list[NAV.cur];
  if (!entry) return;
  entry.s = entry.s || {};
  entry.s[key] = Math.round(/** @type {Element} */ (part).scrollTop);
  var keys = Object.keys(entry.s);
  if (keys.length > 8) delete entry.s[keys[0]];
  navSaveSoon();
}
document.addEventListener('scroll', function (e) { navScrolled(e, null); }, { capture: true, passive: true });
// A page of the workspace in its frame scrolls inside it, where this page hears nothing: each frame
// of the same origin is listened to as it loads.
document.addEventListener('load', function (e) {
  if (!(e.target instanceof HTMLIFrameElement)) return;
  var f = e.target;
  if (f.id === 'notionFrame') return;   // nor are the titles of a Notion import anybody's to listen beside (`rouh/notion_import.py`)
  if (f.id === 'dreamFrame') return;   // the dream journal's keys and presses are its own (`rouh/dream_journal.py`)
  try {
    var w = f.contentWindow, d = f.contentDocument;
    if (!w || !d) return;
    navWatch(w);
    d.addEventListener('scroll', function (ev) { navScrolled(ev, f); }, { capture: true, passive: true });
  } catch (err) { /* another origin's page keeps its own */ }
}, true);

/** The part a key names, on the screen now. @param {string} key */
function navPart(key) {
  try {
    if (key === 'page') return document.scrollingElement;
    if (key.indexOf('frame|') === 0) {
      var f = document.querySelector(key.slice(6));
      return f instanceof HTMLIFrameElement && f.contentDocument ? f.contentDocument.scrollingElement : null;
    }
    return document.querySelector(key);
  } catch (err) { return null; }
}

/* Scrolled back as the screen fills: each part goes back to its place once it is long enough to,
   for two and a half seconds, or until the person scrolls or presses something themselves. */
/** @param {Record<string, number>} spots @param {string} side */
function navRestore(spots, side) {
  // One noted before the conversation was left out is in this tab's history still.
  var keys = Object.keys(spots || {}).filter(function (k) { return k !== '#transcript'; });
  if (!keys.length && !side) return;
  var until = Date.now() + 2500, input = NAV_INPUT;
  NAV_USER = 0;
  var tick = function () {
    if (NAV_INPUT !== input || Date.now() > until) return;
    if (side && narrow() && navPaneNow() && navPaneNow() !== side) setPane(side);
    keys.forEach(function (k) {
      var part = navPart(k), y = spots[k];
      if (!part || !part.getClientRects().length) return;
      if (part.scrollHeight - part.clientHeight >= y - 2 && Math.abs(part.scrollTop - y) > 2) part.scrollTop = y;
    });
    window.setTimeout(tick, 120);
  };
  window.setTimeout(tick, 60);
}

/* Told of every address the bar settles on, with what is beside the chat and its name: set by
   another module (app/new_here.js, night 70's genes for somebody's first hours, `rouh/first_bright.py`).
   Left without a value here, so a module evaluated before this one can still be told.
   @type {((want: string, canvas: string, name: string) => void)[] | undefined} */
var ADDR_SHOWN;
/** @param {(want: string, canvas: string, name: string) => void} fn */
function addrWhenShown(fn) { (ADDR_SHOWN || (ADDR_SHOWN = [])).push(fn); }

/* A reload of a screen this tab was already on: once the page has settled on it, the side a phone was
   looking at and the places it was read to come back, as Back brings them back, rather than the side the
   address alone would give (Chats over a page on a phone is the chat side). */
(function () {
  var st = history.state;
  var e = st && typeof st.rn === 'number' && NAV_BACK_AGAIN ? NAV.list[st.rn] : null;
  if (e && e.f) NAV_PLACE = { f: e.f, at: Date.now() };
  if (!e || (!e.pane && !Object.keys(e.s || {}).length)) return;
  var side = e.pane || '', spots = e.s || {}, done = false;
  NAV_TRAVEL = { at: Date.now(), input: NAV_INPUT };
  addrWhenShown(function () {
    if (done) return;
    done = true;
    NAV_TRAVEL = { at: Date.now(), input: NAV_INPUT };
    navRestore(spots, side);
  });
}());

/* Going to what an address names. The server turns the path into the same
   open instruction a result row carries, so this is one message and no
   rules of its own. Sent once the socket is up, because it cannot be sent
   before.

   The conversation goes first and the canvas after it, because the canvas
   follows the conversation (`onChatSwitched`) and the last one to move is
   the one that wins. `ADDR.forChat` is how that follow is stood down for
   this one switch: the address has already said what belongs on the canvas,
   and it is not what this chat would have put there. */
function addrAsk() {
  if (!ADDR.wanted || ADDR.asked) return;
  var want = ADDR.wanted;
  // A chat address is a request to see it, including the already-active shortcut below.
  // Otherwise Active, task links and notifications leave the Chats list over that chat.
  if (want.kind === 'chat') document.dispatchEvent(new CustomEvent('rouh:chat-wanted', { detail: { id: want.id } }));
  // The conversation, unless it is already the one open: asking for a chat
  // that is active hands every tab its transcript again for nothing, and a
  // link followed while you are already in that conversation is the
  // ordinary case rather than a rare one.
  if (want.chat && want.chat !== (CHATS && CHATS.active)) {
    ADDR.forChat = want.chat;
    if (!send({ type: 'open_chat', id: want.chat, strip: want.strip || '' })) return;
  } else if (want.chat && (want.strip || '') !== addrStripNow()) {
    // The conversation already open, with another strip around it: Back
    // onto a fork that was open beside it. Only the strip changes.
    if (!send({ type: 'open_chat', id: want.chat, strip: want.strip || '' })) return;
  }
  /* A conversation's own address, naming the conversation the handshake
     has already opened, which is every page opened or reloaded at one: it
     is on the screen, so nothing is asked again. Until 22 October 2026 it
     was asked for a second time, and the answer emptied the conversation
     and drew it again a moment after the page had drawn it. */
  if (want.kind === 'chat' && !want.hash && CHATS && want.id === CHATS.active) {
    if (S.switching) chatStays(want.strip || '');
    else if ((want.strip || '') !== addrStripNow()) {
      if (!send({ type: 'open_chat', id: want.id, strip: want.strip || '' })) return;
    }
    ADDR.wanted = null;
    ADDR.asked = false;
    // The conversation is on the screen - unless it was put away in this
    // chat, which its own address coming back must not undo (`panelsForChat`).
    if (!panelsChoseCanvas()) {
      chatIsWanted();
      if (narrow()) setPane('chat');
      // On the screen means the chat itself, never Chats, the list, left standing over it (`chatWanted`).
      chatWanted(want.id, true);
    }
    // And its task beside it, as for any chat opened - but not on Back or Forward, which would put a page
    // back where the person had none, so that Back seemed to do nothing.
    if (!ADDR.back) chatOpened(want.id);
    addrTouch();
    return;
  }
  /* The browser's own top names no object on the canvas, so there is
     nothing to resolve: it is opened here, down the same call the sidebar
     button makes, and the conversation the address named is put back beside
     it exactly as `addrFound` puts it back beside a page. */
  if (want.browser) {
    ADDR.wanted = null;
    ADDR.asked = false;
    if (!want.opened) browserOpen(want);
    if (want.chat) chatIsWanted();
    return;
  }
  // The Live browser names no object either: it is opened here, the way
  // its row in the sidebar opens it, whether or not a browser is open.
  if (want.web) {
    ADDR.wanted = null;
    ADDR.asked = false;
    webOpen();
    if (want.chat) chatIsWanted();
    return;
  }
  // So do Clockwork and the Goals page, which is where a reminder sent to
  // the phone links to.
  if (want.clock) {
    ADDR.wanted = null;
    ADDR.asked = false;
    if (want.clock === 'goals') goalsOpen(); else remindersOpen('', want.item || '');
    if (want.chat) chatIsWanted();
    return;
  }
  // And the Control Room.
  if (want.control) {
    ADDR.wanted = null;
    ADDR.asked = false;
    controlOpen();
    if (want.chat) chatIsWanted();
    return;
  }
  // And Metabolism, on the tab its address names.
  if (want.runs !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    runsOpen(want.runs);
    if (want.chat) chatIsWanted();
    return;
  }
  // And Synapse, its homepage or one dataset with its chat beside it.
  if (want.synapse !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    synapseOpen(want.synapse);
    if (want.chat) chatIsWanted();
    return;
  }
  // And the morning brief, which is where its link on the phone goes.
  if (want.brief !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    briefOpen(want.brief);
    if (want.chat) chatIsWanted();
    return;
  }
  // And the quests, or one quest, which is where its link on the phone goes.
  if (want.work !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    workOpen(want.work);
    if (want.record) {
      fetch('/work/' + want.record, { method: 'HEAD', credentials: 'same-origin' })
        .then(function (r) {
          var got = /\/quests\/(\d+)$/.exec(new URL(r.url).pathname);
          if (got && WORK.open && !WORK.id) workOpen(got[1]);
        })
        .catch(function () {});
    }
    if (want.chat) chatIsWanted();
    return;
  }
  // And the decisions, or one in focus, which is where a Telegram about one links to.
  if (want.decisions !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    decisionsOpen(want.decisions);
    if (want.chat) chatIsWanted();
    return;
  }
  // And Your part, or one action in full.
  if (want.actions !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    actionsOpen(want.actions);
    if (want.chat) chatIsWanted();
    return;
  }
  // And Handholding, or one of its lessons.
  if (want.handholding !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    // A section of a tip (`#<slug>`) or a whole topic (`#topic-<id>`), as a hold's card links to them.
    if (want.hash && window.RouhHandholding && window.RouhHandholding.aimAt) window.RouhHandholding.aimAt(want.hash);
    handholdingOpen(want.handholding, want.lesson || '', want.from || '');
    if (want.chat) chatIsWanted();
    return;
  }
  // And the receipts.
  if (want.receipts) {
    ADDR.wanted = null;
    ADDR.asked = false;
    receiptsOpen();
    if (want.chat) chatIsWanted();
    return;
  }
  // And the apps.
  if (want.apps) {
    ADDR.wanted = null;
    ADDR.asked = false;
    appsOpen(want.appsView || '');
    if (want.chat) chatIsWanted();
    return;
  }
  // And the house.
  if (want.home) {
    ADDR.wanted = null;
    ADDR.asked = false;
    homeOpen();
    if (want.chat) chatIsWanted();
    return;
  }
  // And the dream journal.
  if (want.dream) {
    ADDR.wanted = null;
    ADDR.asked = false;
    dreamOpen();
    if (want.chat) chatIsWanted();
    return;
  }
  // And the import from Notion.
  if (want.notion) {
    ADDR.wanted = null;
    ADDR.asked = false;
    notionOpen();
    if (want.chat) chatIsWanted();
    return;
  }
  // And the music.
  if (want.music) {
    ADDR.wanted = null;
    ADDR.asked = false;
    musicOpen();
    if (want.chat) chatIsWanted();
    return;
  }
  // And the ideas, or one idea's sheet.
  if (want.ideas) {
    ADDR.wanted = null;
    ADDR.asked = false;
    ideasOpen(want.idea || '');
    if (want.chat) chatIsWanted();
    return;
  }
  // And Travel, at one of its pages.
  if (want.travel !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    travelOpen(want.travel);
    if (want.chat) chatIsWanted();
    return;
  }
  // And the birthdays and name days, or one person's day.
  if (want.birthdays !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    greetingsOpen(want.birthdays);
    if (want.chat) chatIsWanted();
    return;
  }
  // And Rmail, at one of its lists, a conversation or a sender.
  if (want.rmail !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    rmlOpen(want.rmail);
    if (want.chat) chatIsWanted();
    return;
  }
  // And the rules, one group of them, or What context/rules were included.
  if (want.rules !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    memoryOpen(want.rules, want.from, !!want.mine);
    if (want.chat) chatIsWanted();
    return;
  }
  // And the mail approvals.
  if (want.approvals) {
    ADDR.wanted = null;
    ADDR.asked = false;
    // A step of the case (#approval-2) is carried to its page.
    approvalsOpen(want.mailCase || '', want.mailCase ? want.hash || '' : '');
    if (want.chat) chatIsWanted();
    return;
  }
  // And one task's checked sources.
  if (want.sources) {
    ADDR.wanted = null;
    ADDR.asked = false;
    sourcesOpen(want.sources);
    if (want.chat) chatIsWanted();
    return;
  }
  // And Evolution: Parameters, Mutations at one of its views or one gene, or the Gene Pool.
  if (want.evolution) {
    ADDR.wanted = null;
    ADDR.asked = false;
    evolutionOpen(want.evolution.page, want.evolution.sub);
    if (want.chat) chatIsWanted();
    return;
  }
  // And the box.
  if (want.box !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    boxOpen(false, want.box);
    if (want.chat) chatIsWanted();
    return;
  }
  // And the watch list, or one title on it.
  if (want.watch !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    watchOpen(want.watch);
    if (want.chat) chatIsWanted();
    return;
  }
  // And Live, or a live space in it.
  if (want.live) {
    ADDR.wanted = null;
    ADDR.asked = false;
    liveOpen(want.live.space, want.live.accept);
    if (want.chat) chatIsWanted();
    return;
  }
  // And the notifications, in the view the address says.
  if (want.notifications !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    notificationsOpen(want.notifications);
    if (want.chat) chatIsWanted();
    return;
  }
  // And the thoughts, or one of them in focus.
  if (want.thoughts !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    thoughtsOpen(want.thoughts);
    if (want.chat) chatIsWanted();
    return;
  }
  // And what this device keeps offline, which needs no connection to open.
  if (want.offline) {
    ADDR.wanted = null;
    ADDR.asked = false;
    offlineOpen('', '');
    if (want.chat) chatIsWanted();
    return;
  }
  // And the Feedback panel, opened the way the person opens it: its own row, pressed; or All
  // feedback, by the panel's own link. Pressed rather than called, so this module does not
  // import the panel's and move where that one runs (app.js says why the order matters).
  if (want.feedback) {
    ADDR.wanted = null;
    ADDR.asked = false;
    if (want.feedback === 'mine') {
      var all = $('gtAll');
      if (all) all.click();
      return;
    }
    var fb = $('feedbackBtn');
    if (fb && fb.getAttribute('aria-expanded') !== 'true') fb.click();
    if (want.chat) chatIsWanted(); else addrTouch();
    return;
  }
  // And Anatomy, at its status board, a group's page or a section of one.
  if (want.settings !== undefined) {
    ADDR.wanted = null;
    ADDR.asked = false;
    if (want.add) TC.addWant = { address: want.add, name: want.addName || '' };
    settingsOpen(want.settings, want.item, want.query);
    tcAddAsked();
    if (want.chat) chatIsWanted();
    return;
  }
  if (!want.kind) { ADDR.wanted = null; ADDR.asked = false; addrTouch(); return; }
  // A task's page pressed while it is the page on the canvas already: nothing is read again, and the
  // page the person is reading stays where they are in it (Petar, 21 December 2026: pressing again
  // "must never ... make the screen jump").
  if ((want.kind === 'task' || want.kind === 'project') && !want.hash && !want.chat && tasksViewing()
      && canvasIs(want.id)) {
    if (S.switching) chatStays(addrStripNow());
    ADDR.wanted = null;
    ADDR.asked = false;
    if (want.kind !== 'project') chatIsWanted();
    addrTouch();
    return;
  }
  // A chat in the lists, or a task or project this page holds, is opened at once, the way the server
  // would answer for it, rather than after asking it where the thing is (`addrKnown`).
  var known = addrKnown(want);
  if (known) { addrOpen({ type: 'object_found', ok: true, row: known }); return; }
  ADDR.asked = send({ type: 'find_object', kind: want.kind, id: want.id });
  // With no connection a task or a project is its own address: its page is opened from this
  // device's copy, which says so plainly when the page is not in it (`canvasLost`).
  if (!ADDR.asked && (want.kind === 'task' || want.kind === 'project')
      && window.RouhOffline && !window.RouhOffline.online()) {
    addrOffline(want);
  }
}

/* The chat on the screen was asked for again while another was still on its way: it is asked for last, so
   the answer to the other is behind it and is passed over (`forkBehind`). Until 25 December 2026 nothing
   was sent, and the late one then took the screen from the one pressed last. @param {string} strip */
function chatStays(strip) {
  if (!CHATS || !CHATS.active) return;
  if (send({ type: 'open_chat', id: CHATS.active, strip: strip })) moveAsked(CHATS.active);
}

/* Somewhere else is wanted now: an answer still to come for the address before it is not opened over it
   (`ADDR.dropping`). */
function addrLetGo() {
  if (ADDR.wanted && ADDR.asked) ADDR.dropping++;
  ADDR.asked = false;
}

/* What the server's `find_object` would answer for an address this page can answer itself, or null.

   Petar, 21 December 2026: "I don't want to be clicking the active buttons on the side and waiting
   few seconds before I see changes on the screen." Every press on a chat or a task in Active, in the
   lists or on a page's link went through an address, and every address was first asked of the server
   (`searching.find_one`), a trip through the relay before anything else could start. For the two
   things pressed most it is the same answer every time and the page has it already: a chat the
   lists hold is opened as a chat (`chatShow`), and a task's or project's own folder, as the rows of
   tasks and projects name it, is that page (`canvasTask`). Anything else - a number, a note inside a
   task, a place in a page, a chat in no list - is still the server's to find. */
/** @param {any} want @returns {any} */
function addrKnown(want) {
  if (!want || want.hash || !want.id) return null;
  var id = String(want.id);
  if (want.kind === 'chat') {
    var chat = chatById(id);
    if (chat && chat.draft) return null;
    return quickKnows(id) ? { type: 'chat', title: chat ? chat.title || '' : '', open: { how: 'chat', id: id } } : null;
  }
  if (want.kind !== 'task' && want.kind !== 'project') return null;
  if (/^\d+$/.test(id)) return null;
  var kind = addrFolderKind(id);
  if (!kind) return null;
  ADDR.kinds[id] = kind;
  return { type: kind, open: { how: 'task', task: id } };
}

/* Whether a folder is a task (or a step) or a project this page holds the row of, by the folder its
   row names; '' when it holds none. The rows are walked once for each list that arrives. */
var KNOWN_FOLDERS = { tasks: /** @type {any} */ (null), projects: /** @type {any} */ (null),
                      kinds: /** @type {Record<string, string>} */ ({}) };
/** @param {string} folder */
function addrFolderKind(folder) {
  var folders = CHATS ? CHATS.folders : null;
  if (KNOWN_FOLDERS.tasks !== OBJ.tasks || KNOWN_FOLDERS.projects !== folders) {
    var projects = wsProjects();
    /** @type {Record<string, string>} */
    var kinds = {};
    (function walk(/** @type {any[]} */ list) {
      (list || []).forEach(function (t) {
        if (!t) return;
        if (t.folder) kinds[String(t.folder).replace(/^\/+|\/+$/g, '')] = 'task';
        walk(t.steps);
      });
    }(OBJ.tasks));
    (projects || []).forEach(function (/** @type {any} */ p) {
      if (p && p.folder) kinds[String(p.folder).replace(/^\/+|\/+$/g, '')] = 'project';
    });
    KNOWN_FOLDERS = { tasks: OBJ.tasks, projects: folders, kinds: kinds };
  }
  return KNOWN_FOLDERS.kinds[String(folder || '').replace(/^\/+|\/+$/g, '')] || '';
}

/* An address of a task, a project or what is inside one, answered on this device with no
   connection, the way the server answers it (`searching._inside_line`): the object's own page,
   a page inside it as itself, and a note, a goal's page or a step's How to do it on the
   object's page (`?doc=`). Whatever the copy does not hold says so on the canvas. */
function addrOffline(want) {
  var id = String(want.id || '');
  // An address by the task's number (/task/7) is opened by the folder the copy keeps it under.
  if (/^\d+$/.test(id) && window.RouhOffline && window.RouhOffline.taskRel) id = window.RouhOffline.taskRel(id) || id;
  var parts = id.split('/').filter(Boolean);
  // The deepest numbered folder is the task or step; anything after it is inside it.
  var at = -1, top = -1;
  for (var i = 0; i < parts.length; i++) {
    if (/^\d+(-\d+)*\./.test(parts[i]) && !/\.(md|html?|txt|json)$/i.test(parts[i])) {
      at = i;
      if (top < 0) top = i;
    }
  }
  var row;
  if (at < 0 || at === parts.length - 1) {
    row = { type: want.kind, open: { how: 'task', task: id } };
  } else {
    var enc = function (/** @type {string[]} */ list) { return list.map(encodeURIComponent).join('/'); };
    var folder = parts.slice(0, at + 1), inside = parts.slice(at + 1);
    var page = /\.html?$/i.test(inside[inside.length - 1])
      ? '/workspace/' + enc(folder.concat(inside))
      : '/workspace/_task/' + enc(folder) + '/?doc=' + encodeURIComponent(inside.join('/'));
    row = { type: want.kind, open: { how: 'page', task: parts.slice(0, top + 1).join('/'), page: page, kind: 'task' } };
  }
  addrOpen({ type: 'object_found', ok: true, row: row });
}

/* The server's answer to `find_object`. One the person has pressed past
   while it was on its way is theirs no longer (`addrPressed`). */
/** @param {import('./protocol').FromServer<'object_found'>} m */
function addrFound(m) {
  if (ADDR.dropping > 0) { ADDR.dropping--; return; }
  addrOpen(m);
}

/* The answer, whatever it was, from the server or from this device's copy
   (`addrOffline`). The bar is let go of either way: an address for something
   since deleted says so and stays where the page really is, rather than
   holding the whole address bar still for the rest of the session. */
/** @param {import('./protocol').FromServer<'object_found'>} m */
function addrOpen(m) {
  var want = ADDR.wanted;
  ADDR.wanted = null;
  ADDR.asked = false;
  if (!m || !m.ok || !m.row) {
    ADDR.paneChat = false;
    notify(m && m.why ? m.why : 'That is not there any more.', { tone: 'warning' });
    addrTouch();
    return;
  }
  // The page goes up without taking the conversation the address named
  // away: `/task/<folder>?chat=<id>` reloaded used to come back to the
  // task's own conversation instead, because loading the task's page asked
  // for it. A chat put under a task with Move this chat is addressed
  // exactly this way, so it could not be reloaded or linked to at all.
  ADDR.chatNamed = !!(want && want.chat);
  // A place in the page the address named (`#evidence`), which the server
  // never sees: the page is taken there once it is in the frame, as it is
  // for a link inside a page (`canvasLoad`). A link opened in a new tab
  // from a page's own "source 1" lands on the source (`_rouh_address`).
  ADDR.hash = (want && want.hash) || '';
  // A page arriving at an address with no chat beside it opens its task's own
  // chat, and the one this tab was in goes. That is what the address says, and
  // it is also exactly how a chat dropped from an address was lost on a reload
  // with no way to know which it was (Petar, 29 November 2026): a fork is in no
  // list. So which one it was is kept, and said once the task's has replaced it.
  ADDR.left = '';
  var was = CHATS && CHATS.active ? chatById(CHATS.active) : null;
  if (!ADDR.settled && !(want && want.chat) && was && was.id !== CHATS.general && !addrIsTasksOwn(was)) {
    ADDR.left = was.id;
    ADDR.leftPath = location.pathname;
    ADDR.leftAt = Date.now();
  }
  // And an address with no chat beside a task's page names the task's own
  // chat, so it is asked for even when this task's page was last opened beside
  // another chat: that open marks the task asked (`pickThread`), to keep the
  // named chat while the person reads on, and Back to the entry without it
  // then kept the other chat and wrote it over that entry (29 November 2026).
  if (!(want && want.chat) && !addrIsTasksOwn(was)) shared.THREAD_ASKED = '';
  try {
    // A conversation's own address opens it with the strip of forks the
    // address names around it, or with none (`addrRead`).
    if (want && want.kind === 'chat' && !want.hash && m.row.open && m.row.open.how === 'chat') {
      chatShow(m.row.open.id, want.strip || '');
    } else {
      findGo(m.row);
    }
  } finally { ADDR.chatNamed = false; ADDR.hash = ''; }
  // The address named a conversation beside what has just been opened, so
  // the conversation is part of the screen being put back. A project's page
  // takes the whole window when it is browsed on its own (`findGo`), and
  // this is not that: it is two panels, and both of them are in the link.
  if (want && want.chat) chatIsWanted();
  if (ADDR.paneChat) { ADDR.paneChat = false; setPane('chat'); }
}

/* A chat is on the screen now. If it took the place of the chat this tab was
   in as the page arrived (`ADDR.left`), say so, with a button that puts that
   chat back beside the same page - the address `?chat=` would have said. */
function addrLeftSaid(chat) {
  var id = ADDR.left;
  if (!id || !chat || !chat.id) return;
  ADDR.left = '';
  if (chat.id === id || Date.now() - ADDR.leftAt > 10000) return;
  var row = chatById(id);
  var name = row ? threadName(row) : '';
  var path = ADDR.leftPath;
  notify(name ? 'You were in “' + name + '”. This page opened its own chat.'
    : 'You were in another chat. This page opened its own chat.', {
    tone: 'info', for: 20000,
    action: { label: 'Back to that chat', run: function () { addrReturn(path, id); } }
  });
}

/* The page at `path`, with the chat `id` beside it, as if that address had
   been followed: a step forward, so Back is the page with its own chat. */
function addrReturn(path, id) {
  var want = addrRead(path, '?chat=' + encodeURIComponent(id));
  if (!want) return;
  ADDR.wanted = want;
  ADDR.asked = false;
  // On a phone one pane shows, and the chat is what was asked for: once the
  // page has been put back too, which would otherwise bring its pane forward.
  ADDR.paneChat = narrow();
  addrAsk();
}

/* A panel that was covering the canvas has closed. The address was held
   still while it was up, so what it says is still where the person was; the
   canvas was emptied underneath to make room for the panel, so this is what
   puts it back, down the same one path a link takes. Nothing happens in the
   ordinary case, where the address already says what is on the screen. */
function addrBack() {
  // Not while this closer is one of the layers being stood down for another
  // that is opening. That is a move to somewhere else, not a panel closing,
  // and the address is about to follow it.
  if (standingDown || ADDR.wanted) return;
  var want = addrRead(location.pathname, location.search);
  // An address that is only a conversation needs no putting back: closing
  // the panel reveals it, which is the whole of what a chat's address
  // means. An address that names a conversation **beside** something keeps
  // it, because that conversation is one of the two panels being restored
  // and loading a page over it folds it away (`addrFound`). The browser's
  // own top has no kind and is still something to put back: the canvas was
  // emptied for the panel and the browser was what was in it.
  if (!want || (!want.kind && !want.browser && !want.web) || want.kind === 'chat') return;
  // And `addrOnCanvas` rather than `addrNow`, which falls back to the
  // conversation: a task's conversation carries that task's own address, so
  // asking `addrNow` here would answer "already there" for the one case
  // this exists for - a task's page stood down for Settings.
  if (addrOnCanvas() === location.pathname) return;
  ADDR.wanted = want;
  ADDR.asked = false;
  addrAsk();
}

/* Back and Forward. The address changed without this page doing it, so the
   page goes to whatever it now names, and what that opens is written back
   as a replacement rather than as a new entry - the person moved through
   the history, they did not add to it. */
window.addEventListener('popstate', function () {
  // The navigation drawer's own entry on a phone, which is not a place, and not a move through the
  // history either: the screen under it stays where it is in the trail.
  if (drawerPopped()) return;
  navArrived();
  addrLetGo();
  ADDR.settled = true;
  ADDR.replace = true;
  // Chats on or off over the same screen is all this entry changes: the list comes or goes, and nothing
  // is asked of the server, so the chat behind it and the page beside it stay exactly as they are.
  var bare = addrWithList(location.pathname + (location.search || ''), false);
  var list = addrListNamed(location.search) || bare === '/';
  if (bare === addrWithList(addrNow(), false) && (bare !== '/' || ADDR.front)) {
    ADDR.wanted = null;
    document.dispatchEvent(new CustomEvent(list ? 'rouh:chats-show' : 'rouh:chats-hide', { detail: { back: true } }));
    addrTouch();
    return;
  }
  // Somewhere else, with the list over it: it is opened, and the list stays over whatever chat that
  // brings, until the person presses something (`chHold`, app/chathome.js).
  document.dispatchEvent(new CustomEvent(list ? 'rouh:chats-show' : 'rouh:chats-hide', { detail: { back: true, hold: list } }));
  ADDR.wanted = addrRead(location.pathname, location.search) || frontDoorShut();
  if (list && ADDR.wanted) ADDR.paneChat = narrow();
  if (ADDR.wanted) {
    ADDR.back = true;
    try { addrAsk(); } finally { ADDR.back = false; }
    return;
  }
  frontDoorGo();
});

/* The task browser, as an address opens it. */
function browserOpen(want) {
  want.opened = true;
  // `/tasks` with no conversation beside it is the browser across the
  // whole window, which is how the navigation's own button opens it
  // (`tasksBrowse`). Without this, Back or Forward onto it from a task's
  // page kept that page's conversation open beside it, and the bar then
  // said so, over an entry that had not.
  if (!want.chat) tasksTakeChat();
  if (typeof want.view === 'string') TASKS_VIEW.view = want.view;
  tasksOpen();
}

/* A page opened at `/tasks` opens the browser at once.

   The browser is a page of the workspace, fetched like any other, and needs
   nothing from the socket. Until 22 October 2026 it waited for the handshake
   all the same, as an object's address must (`addrAsk`), and the handshake
   is the longest thing a page waits for: on the first Rouh, a minute after
   deploy and with six other tabs open, Petar typed the address, waited
   sixteen seconds without the browser, and opened it from the navigation
   instead (fr_35eeac6a7875), where it opens on a socket that is already
   up. So it is opened here, as
   the page starts, before the socket and ahead of everything else this
   page fetches. A conversation the address names beside it still needs the
   socket, and is opened when the handshake comes, by `addrAsk`. Called by
   app.js once every module has run, because opening it touches state that
   modules after this one make (the columns, Gene therapy's board). */
function addrEarly() {
  var want = ADDR.wanted;
  if (!want || !want.browser || want.opened) return;
  browserOpen(want);
  if (!want.chat) ADDR.wanted = null;
}

/* The front door is shut (see 10g).

   Petar, 21 October 2026 (fr_d621c6a10c3a), of `/` with its hello and its
   things to try: "remove those two screens from [my Rouh], instead - redirect
   to [my Rouh]/chat/conversation". So an address that names nothing -
   `/`, `/one/`, an old bookmark, the app opened from a phone's home screen,
   a "Back to Rouh" link - is read as General's own address, and the bar is
   made to say so, as a replacement: nobody went to `/`, so there is no
   entry for Back to land on. `/?chat=<id>` opens that chat instead.

   It is done here and not by the server, because the service worker keeps
   its copy of the page by asking `/` for it, and a redirect there would stop
   it keeping one (`sw.js`).

   Since 17 December 2026 there is no General (`conversations.GENERAL`): an
   address that names nothing is the front door again, which is Chats with its
   New chat box (app/chathome.js), and the first thing said there starts a new
   chat (`freshChatFirst`). Only `/?chat=<id>` is turned into that chat. */
function frontDoorShut() {
  var found = /[?&]chat=([^&#]*)/.exec(location.search || '');
  var chat = '';
  if (found) {
    try { chat = decodeURIComponent(found[1]); } catch (err) { chat = found[1]; }
  }
  if (!chat) return null;
  var to = addrOf('chat', chat);
  try { history.replaceState(null, '', to + location.hash); } catch (err) {}
  return addrRead(to, '');
}

/* The person's own press wins.

   An address on its way - the one the page was opened at, before the
   handshake has let it be asked about, or one Back or a link has just named -
   holds the bar still (rule 3 above) and is opened the moment it is answered.
   Somebody who presses a link in the navigation in that moment has chosen
   somewhere else. Until 17 October 2026 their press opened, the bar stayed on
   the address the page was opened at, and the answer then opened that page
   over the one they had chosen (fr_4551bf5b86f4), on every page the loading
   screen does not cover, online and offline alike.

   So a press on one of the page's own links lets go of the address on its
   way, first, in capture, before the link's own handler opens what it names:
   that open writes the bar the ordinary way, and an answer already asked for
   is dropped when it comes (`ADDR.dropping`). The conversation the address
   named is left alone: a switch already asked for still arrives, and
   `ADDR.forChat` still keeps it from moving the canvas.

   And what they chose is a step forward from the address the bar still says,
   rather than written over it: Back goes to that address and opens it, the
   way Back goes to anywhere else this tab has been. */
function addrPressed() {
  if (!ADDR.wanted) return;
  if (ADDR.asked) ADDR.dropping++;
  ADDR.wanted = null;
  ADDR.asked = false;
  ADDR.settled = true;
  ADDR.replace = false;
  if (!(CHATS && CHATS.active)) ADDR.early = true;
}

window.addEventListener('click', function (e) {
  if (!ADDR.wanted || browserTakes(e) || !inAppLink(e)) return;
  addrPressed();
}, true);

/* The socket is gone, and with it every answer it still owed. An address that
   was asked about is asked again on the next one (`ready`), or opened from
   this device's copy if there is no next one (`offlineReplay`). */
function addrSocketGone() {
  ADDR.asked = false;
  ADDR.dropping = 0;
}

/* A page opened at an object's own address, or at one of the `/?open=…`
   links that were what "open in new tab" put in the bar until this section
   existed. Either way the address names one object and the page goes there.
   The old shape is tidied out of the bar as it is read, because it has been
   acted on and the object's own address is about to be written over it. */
(function () {
  var want = addrRead(location.pathname, location.search);
  if (!want) {
    var found = /[?&]open=([^&#]+)/.exec(location.search || '');
    if (found) {
      var said = found[1];
      try { said = decodeURIComponent(said); } catch (err) {}
      var cut = said.indexOf(':');
      if (cut > 0) {
        want = { kind: said.slice(0, cut), id: said.slice(cut + 1), chat: '' };
      }
      try {
        history.replaceState(null, '', location.pathname + location.hash);
      } catch (err) {}
    }
  }
  if (!want) want = frontDoorShut();
  // The Guide opened as the page's own address - the root sends a person here until they say
  // "Don't show this link" - opens beside Chats, the list on the left and the Guide on the canvas
  // (app/chathome.js, `chFrontDoor`); it opened beside General until 17 December 2026.
  if (want && /^#./.test(location.hash || '')) want.hash = location.hash;
  ADDR.wanted = want;
  ADDR.front = !want;
  // Chats over what it names: on a phone the list is the chat side's, so that side is the one shown once
  // the page has arrived (`addrListShowing`).
  if (want && addrListNamed(location.search)) ADDR.paneChat = narrow();
}());

/* The loading screen, for a page opened at an address.

   Getting to what an address names is several steps, and every one of them
   used to be drawn: the sidebar before the script had sorted its lists, the
   conversation that was active on the server, the one the address named, a
   task's bar over an empty frame, and at last the task. On 29 September 2026
   Petar opened a task's page on his phone and watched a broken page, a blank
   one and a chat go by before it (fr_ba374cbf694f), and asked that nothing
   be on the screen that is not meant to be displayed.

   So a page opened at an address starts covered, by `#bootVeil` in
   index.html, and the head of that page decides it before anything is
   painted (`html.booting`). It comes off once, in one step, when the screen
   is what the address named: the address has been answered (`ADDR.wanted`)
   and the conversation it opened has arrived (`S.switching`). A page on the
   canvas is not waited for: it has its own loading line (`canvasLoad`). The front
   door has nothing on its way, and a notice the page says by itself (`notify`)
   is something to read, so either
   takes it off at once; and it never outlasts `BOOT_LONGEST`, whatever
   failed to answer. */
var BOOT = { settledAt: 0 };
var BOOT_LONGEST = 15000;
// Some switches are never answered with a `chat_switched` (the one asked
// for was already open), so one still pending this long after everything
// else is there is taken as done.
var BOOT_SWITCH_GRACE = 1500;

// What the loading screen is still waiting for, or '' when nothing.
function bootWaiting() {
  if (ADDR.front) return '';
  if (ADDR.wanted) return 'address';
  // Not the page on the canvas (23 October 2026): it shows its own loading
  // line, and a task's page can take seconds to build. Waiting for it kept
  // the conversation, there a second after the address was opened, under
  // this screen for nine seconds more on the first Rouh.
  if (S.switching) {
    if (!BOOT.settledAt) BOOT.settledAt = performance.now();
    if (performance.now() - BOOT.settledAt < BOOT_SWITCH_GRACE) return 'chat';
  }
  return '';
}

function bootWatch() {
  var root = document.documentElement;
  if (!root.classList.contains('booting')) return;
  // Two frames running, so that what has just been put in place is painted
  // under the cover before the cover comes off.
  var calm = 0;
  (function tick() {
    var give = performance.now() > BOOT_LONGEST
      || !!document.querySelector('#notices:not([hidden]) .nt-card[data-tone]');
    calm = bootWaiting() ? 0 : calm + 1;
    if (give || calm >= 2) {
      root.classList.remove('booting');
      return;
    }
    requestAnimationFrame(tick);
  }());
}
bootWatch();

/* ---------------------------------------------------------------- 10g */

/* The front door.
 *
 * `/` names nothing, and until 22 September 2026 a page opened there went
 * looking for something to be: the handshake says which chat the person is
 * in, the page drew it, and the bar followed it. So opening the site's root
 * put you back in the last task's page with last
 * night's conversation on the screen. Petar asked for that to stop, in
 * these words: going to the root should not redirect to the last thing, and
 * should not load anything on the screen - neither chat nor anything in the
 * canvas.
 *
 * So `/` is a place now, and the place is empty. No conversation, no
 * transcript, no cards, nothing on the canvas, the bar left at `/` and the
 * tab called Rouh: the shell, the box and the controls, ready for a fresh
 * start. Every other address is untouched - `/task/…`, `/chat/…` and the
 * rest open exactly what they name, which is what they are for.
 *
 * Shut from 21 October to 17 December 2026 (`frontDoorShut`), when an
 * address that names nothing opened General. With General gone it is open
 * again, and it is Chats: the list of chats with the New chat box under it
 * (app/chathome.js).
 *
 * Three rules, and they are the whole of it.
 *
 * 1. **Nothing is opened for you.** The handshake still carries the active
 *    chat, because the rail draws every chat and marks none of them open,
 *    and it still carries that chat's transcript and whatever turn is
 *    running in it. None of that is drawn here (`ready`), the page takes no
 *    session id for it, and anything that arrives for it afterwards is
 *    dropped - the same rule, and the same line, as for a conversation the
 *    page has left.
 * 2. **The first thing said opens a conversation.** There is none to say it
 *    in, so saying it makes one: a new chat, the same one the New chat
 *    button makes, and the words go into that rather than into whatever was
 *    open last night. Typing, attaching a file and opening the microphone
 *    are all saying something, and all three go through `freshChatFirst`.
 *    What is typed is not sent until the server says the chat is open:
 *    opening a chat wipes the transcript, and a message drawn before that
 *    arrived would have been wiped along with it.
 * 3. **The front door closes behind you, and Back opens it again.** A
 *    conversation opened in this tab - from the rail, from a task, or by
 *    the first thing said here - ends it, and this is an
 *    ordinary page again. Back to `/` returns to it with nothing on it
 *    (`frontDoorGo`), because Back is meant to put the person where they
 *    were, and where they were was a page with nothing on it.
 *
 * None of this is on the wire. Which chat a tab is in is that tab's own
 * (`tabChatWanted`), and the front door is one more such state: a page at
 * it changes nothing for any other, and the first thing said here is an
 * ordinary `new_chat`, which moves this tab and no other.
 */

//: What the front door has asked the server for, and what is waiting on it.
//: More than one thing can be: a file going up and the message it was
//: attached to are two presses and one conversation to put them both in.
/** What waits for the new chat, and what is done instead when another chat opens first.
    @typedef {(() => void) & { lost?: (late?: boolean) => void }} FreshGo */
var FRESH = { asked: false, waiting: /** @type {FreshGo[]} */ ([]) };

/* Asked for, or no longer. Send says so for as long as it lasts: on Chats the words stay in the box until the new
   chat is there, about a second on a phone, and until then nothing on the screen had changed, so the press looked
   lost (27 December 2026: Send pressed four times in 1.3 seconds). */
/** @param {boolean} on */
function freshAsk(on) {
  FRESH.asked = on;
  var go = $('sendBtn');
  if (!go || go.hasAttribute('aria-busy') === on) return;
  if (on) go.setAttribute('aria-busy', 'true'); else go.removeAttribute('aria-busy');
}

/* A conversation to say it in, before this is done.
 *
 * Returns true when it has taken the work over, so the caller stops: it is
 * run again, unchanged, the moment the new chat is open. False means there
 * is already a conversation and the caller carries on as it always did -
 * which is every page that is not at the front door, so this costs nothing
 * anywhere else.
 *
 * `go` may be left out where there is nothing to run afterwards: opening
 * the microphone only needs the chat to exist by the time speech reaches
 * the server, and the server takes one socket's messages in order.
 */
function freshChatFirst(go) {
  if (!ADDR.front) return false;
  // Asked for once, however many things are waiting on it: a file attached
  // and the message it was attached to are two presses and one conversation.
  if (!FRESH.asked) {
    // Not connected: the caller is left to fail in its own words, which say
    // more than anything that could be said here.
    if (!send({ type: 'new_chat' })) return false;
    freshAsk(true);
  }
  if (go) FRESH.waiting.push(go);
  return true;
}

// The conversation asked for above is open, and the screen has settled on
// it. Whatever was waiting goes now, into a page that is no longer at the
// front door.
function freshChatOpened() {
  var waiting = FRESH.waiting;
  freshAsk(false);
  FRESH.waiting = [];
  for (var i = 0; i < waiting.length; i++) waiting[i]();
}

/* Another chat opened before the one asked for: a row pressed while the new chat was still on its way. What
   waited was for the new chat, and is never done in this one. Until 25 December 2026 it was, so a message
   sent from Chats went into whichever chat was opened next (Petar: "sometimes I submit text in the wrong
   chat"). The server passes over its answer to the first ask, so the new chat is not coming. */
/** @param {boolean} [late] nothing else was opened: the new chat was asked for and never came (`switchLate`) */
function freshChatLost(late) {
  var waiting = FRESH.waiting;
  freshAsk(false);
  FRESH.waiting = [];
  waiting.forEach(function (go) { if (go.lost) go.lost(late); });
}

/* Back to the front door: `/`, with nothing on it.
 *
 * A page opens there and Back returns to it, and both are this, so the two
 * cannot drift apart. Everything that belonged to the conversation being
 * left goes with it - the words, the cards, the sound - and the canvas goes
 * back to bare. Nothing is said to the server: which chat is active is the
 * person's, and they have not left it, they have walked out to the front of
 * the house.
 */
function frontDoorGo() {
  ADDR.front = true;
  ADDR.wanted = null;
  ADDR.asked = false;
  CHATS.active = '';
  S.sessionId = null;
  S.turn = 0;
  shared.THREAD_ASKED = '';
  $('sessId').textContent = '-';
  $('sessId').title = '';
  // The sound of the conversation being left goes with it, exactly as it
  // does when another one is opened (`onChatSwitched`), and so does the Stop
  // control: whatever is still being answered is being answered in there,
  // and there is nothing on this screen to stop.
  stopPlayback();
  endTurnOnScreen();
  wipeTranscript();
  clearTheCards();
  goNow();
  showCrumb();
  renderThreads();
  addrShow();
}

export { NAV_APP_AGAIN, navStep, navCan, navNextName, navEntry, navGo, navList, navRename, NAV, placeFrom, placeRef, FACE_STATE,
  addrFolder, addrTitle, ADDR, ADDR_BROWSER, addrAsk, addrBack, addrBesideChat, addrEarly, addrChatIsShowing, addrFound, addrOffline, addrIsTasksOwn, addrLeftSaid, addrLetGo, addrSocketGone,
  addrName, addrOf, addrOfFolder, addrOnCanvas, addrPlaceLink, addrWhenShown, addrRead, addrTouch, bootWaiting, FRESH, freshAsk, freshChatFirst, freshChatLost, freshChatOpened };
