/* Rouh's page, search, over all five: the box over everything, the pills, the rows and what each row's menu does (section 10d of what was one app.js).
 *
 * Imports app/chats.js first so that it runs after it, exactly where its
 * code ran in the one file: app.js says why that matters.
 */
import { chatById, chatIconButton, chatIconParts, CHATS, chatShow, FORKS } from 'app/chats.js';
import { $, el, linkTo } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { send } from 'app/socket.js';
import { transcriptEl } from 'app/transcript.js';
import { goToAddress, openCardView, svgEl } from 'app/cards.js';
import { jobOpens, openTask, taskRecs } from 'app/tasks.js';
import { askDelete, CANVAS, canvasLoad, canvasStepPage, canvasTask, goNow, movedTell, OBJ, projectsOpen, tasksViewing,
  railChats, railName, runKind, runsOpen, threadName } from 'app/runs.js';
import { ADDR, addrOf, addrTouch } from 'app/address.js';
import { chatIsWanted, narrow, sidebarDone } from 'app/controls.js';
import { geneFound, geneGo, geneIcon, geneOfSection } from 'app/navgroups.js';
import { openImage } from 'app/attachments.js';
import { newcomerUsed } from 'app/newcomer.js';
import { askRouh, firstStepOn, firstStepUsed, settingOpen } from 'app/first_steps.js';
import { shared } from 'app/shared.js';

/* ---------------------------------------------------------------- 10d */

/* Search, over everything there is.
 *
 * One box over the whole window, asked for on 22 September 2026. Under the
 * field the pills - All, Chats, Tasks, Projects, Artifacts, Runs, since
 * 24 September Files, and since 12 October Pages right after Tasks, the HTML
 * pages among the artifacts alone (`searching.PAGE`) - and under those one line per result: the type as a
 * glyph, the name, a little of what matched, and at the far end the date it
 * was last worked on.
 *
 * A file is the one row that is not an object. It is a file the person
 * uploaded, found by the words in it (`rouh/uploads.py`), and it opens as
 * the file itself: its row menu is Open and Open in new tab, and nothing
 * else, because that is all its `actions` say.
 *
 * **Nothing about a result is decided here.** What matched, what to show of
 * it and what pressing it does all come from `rouh/searching.py` in the
 * answer: a row carries an `open` instruction and this file carries it out.
 * That is deliberate - the five objects each open a different way, and a
 * copy of those rules in the browser is a copy that falls behind.
 *
 * **Something is shown with every letter.** Petar, 28 December 2026: "Can you
 * make it blazing fast, immediate?" So a letter is answered at once from what
 * this page already holds - the names of Rouh's own pages, of the tasks, the
 * steps, the projects, the latest chats and the runs, and every row found
 * since the box was opened (`findLocal`) - and the server's answer, which has
 * everything, takes its place as it arrives, a tenth of a second later. Both
 * are in the one order, so what was on top stays there.
 *
 * The counts beside them are for the whole
 * answer and not for what is drawn, which is why All can say 68 while eight
 * rows are showing.
 *
 * The keys: the arrows move the highlight, Enter opens, Escape closes - and
 * closes a row's menu first where one is open. The right arrow opens the
 * highlighted row's menu, and while a menu is open its five numbers are live,
 * which is what the little squares beside its items mean. They are live only
 * then on purpose: a digit typed into the field belongs to the field, and
 * "45-12" and "task 30" are things people really search for.
 */

var FIND = {
  open: false, q: '', kind: 'all', rows: [], counts: null,
  at: -1, menu: -1, gen: 0, back: 0, timer: 0, wanted: null,
  // The question still waiting for its answer, by its `gen`, and the timer
  // that says so on the screen when the answer is slow (`findWaiting`).
  asked: 0, slow: 0,
  // Whether the rows on the screen are for the words in the field, and the question Enter was
  // pressed on before they were: its first row is opened when the answer arrives.
  fits: true, enter: 0,
  // Whether the person has moved the highlight themselves since the last letter: then it stays on
  // the row they put it on when the whole answer arrives.
  moved: false,
  // The pill last brought into view.
  pill: '',
  // How many of the latest chats are drawn: a screenful and more, and the rest as they are scrolled
  // to. All three hundred at once was most of the time the box took to open.
  shown: 0,
  // What this page can find by itself (`findHeld`), read as the box opens; every row found since,
  // by its type and id; and the whole answers, by the question (`findKey`).
  /** @type {any[] | null} */ held: null, /** @type {any[]} */ cards: [],
  /** @type {Map<string, any>} */ met: new Map(),
  /** @type {Map<string, {at: number, rows: any[], counts: any}>} */ answers: new Map(),
  // When the last letter was typed and how soon something was shown for it (`ui.search`).
  typed: 0, first: 0,
  // The task number of each chat in the list shown before anything is
  // typed, by chat id, as the server last said (`search_labels`).
  labels: {}
};

// How long the box waits before asking the server, which stops a question as
// soon as the next one comes (`_on_search`). A word of one or two letters is on
// its way to being a longer one and is in nearly everything, so it waits a
// little longer: this page's own names are on the screen meanwhile.
var FIND_WAIT = 40;
var FIND_WAIT_SHORT = 160;

// How many rows are drawn at a time before anything is typed, how many this
// page finds by itself, and how long an answer is good for if the same words
// are typed again.
var FIND_STEP = 40;
var FIND_LOCAL = 30;
var FIND_KEEP = 20000;

// How long an answer may take before the box says it is still searching,
// and before it says Rouh has not answered at all. The answer takes well
// under a second on the live data; past these something is wrong with the
// connection, and the person is told rather than left looking at a list
// that has nothing to do with what they typed (fr_7356fafcdd76).
var FIND_SLOW = 700;
var FIND_LOST = 8000;

var FIND_PILLS = ['all', 'chat', 'task', 'page', 'project', 'artifact', 'run', 'file'];

// What each of the five looks like on a row. Drawn rather than written,
// because a column of glyphs is scanned and a column of the words "chat",
// "task", "project" is read.
var FIND_ICON = {
  chat: ['M21 12a8 8 0 0 1-8 8H7l-4 3 1-5a8 8 0 1 1 17-6z'],
  task: ['M9 11l2.5 2.5L16 9', 'M4 5h16v14H4z'],
  project: ['M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'],
  artifact: ['M14 3v5h5', 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z',
             'M9 13h6M9 17h4'],
  // A page is a browser window, not a sheet: a page and an .md beside it
  // were the same sheet until 1 October 2026, when Petar asked for the pages
  // to look different and be the ones the eye lands on (fr_c72cbb0c4149).
  page: ['M3 6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
         'M3 9h18', 'M6 6.5h.01M8.5 6.5h.01', 'M7 13h10M7 16h6'],
  run: ['M4 6l5 5-5 5', 'M12 18h8'],
  // A screen of Rouh beside the chat, kept or opened lately (app/new_here.js, `rouh/first_bright.py`).
  place: ['M3 5h18v14H3z', 'M3 9h18', 'M8 13h8'],
  // The same branch the Fork button and a fork's mark wear (`forkIcon`).
  fork: ['M7 3v18', 'M7 9c0 5 4 8 11 8', 'm15 20 3-3-3-3'],
  // A Guide lesson Search found for what was typed (`rouh/newcomer.py`, search_lessons): an open book.
  lesson: ['M3 5.5c3-1.3 6-1.3 9 .5v13c-3-1.8-6-1.8-9-.5z', 'M21 5.5c-3-1.3-6-1.3-9 .5v13c3-1.8 6-1.8 9-.5z'],
  file: ['M21 11.5l-8.6 8.6a5.5 5.5 0 0 1-7.8-7.8l8.6-8.6a3.7 3.7 0 0 1 5.2 5.2l-8.6 8.6a1.8 1.8 0 0 1-2.6-2.6l7.9-7.9'],
  // A card of one of Anatomy's sections (`rouh/first_steps.py`, search_settings): three sliders.
  setting: ['M4 6h9M17 6h3', 'M4 12h3M11 12h9', 'M4 18h11M19 18h1', 'M15 4v4', 'M9 10v4', 'M17 16v4']
};

// What the pill says, for the sentence under an empty list.
var FIND_WORD = {
  chat: 'chat', task: 'task', page: 'page', project: 'project',
  artifact: 'artifact', run: 'run', file: 'file'
};

// What a row's menu offers, unless the row says otherwise. A file says
// otherwise (`searching.FILE_ACTIONS`): it has nothing to pin, rename or
// delete from here.
var FIND_ACTIONS = ['open', 'tab', 'pin', 'rename', 'delete'];
// A task or a subtask is never pinned, since 31 December 2026 (`searching.TASK_ACTIONS`): Active keeps it.
var FIND_TASK_ACTIONS = ['open', 'tab', 'rename', 'delete'];

function findCan(row, what) {
  var can = (row && Array.isArray(row.actions)) ? row.actions : FIND_ACTIONS;
  return can.indexOf(what) >= 0;
}

function findIcon(type) {
  var svg = svgEl('svg', {
    viewBox: '0 0 24 24', width: '16', height: '16', fill: 'none',
    stroke: 'currentColor', 'stroke-width': '1.7',
    'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true'
  });
  var paths = FIND_ICON[type] || FIND_ICON.artifact;
  for (var i = 0; i < paths.length; i++) svg.appendChild(svgEl('path', { d: paths[i] }));
  return svg;
}

/* The date at the end of a row: the time if it happened today, the day and
   the month this year, and the year as well before that. Short on purpose -
   it is the last column of a line that has to stay one line. */
function findWhen(at) {
  if (!at) return '';
  var d = new Date(at * 1000), now = new Date();
  var sameDay = d.toDateString() === now.toDateString();
  if (sameDay) {
    return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
  }
  return (d.getFullYear() === now.getFullYear() ? FIND_DAY : FIND_DAY_YEAR).format(d);
}
// Made once: making one is most of what writing a date costs, and every row has one.
var FIND_DAY = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
var FIND_DAY_YEAR = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' });

/* The words that matched, picked out of a line. Built as text nodes and
   never as markup: what is in here is a person's own chat title. */
function findMark(host, text, words) {
  text = String(text == null ? '' : text);
  if (!text) return;
  var low = text.toLowerCase(), at = 0;
  // A word of one letter, such as the I of "how do I connect my calendar", is lit only when it is
  // all that was typed: otherwise every i of every row lit up.
  var longer = words.some(function (w) { return String(w || '').length > 1; });
  if (longer) words = words.filter(function (w) { return String(w || '').length > 1; });
  while (at < text.length) {
    var best = -1, len = 0;
    for (var i = 0; i < words.length; i++) {
      var w = String(words[i] || '').toLowerCase();
      if (!w) continue;
      var found = low.indexOf(w, at);
      if (found >= 0 && (best < 0 || found < best)) { best = found; len = w.length; }
    }
    if (best < 0) { host.appendChild(document.createTextNode(text.slice(at))); return; }
    if (best > at) host.appendChild(document.createTextNode(text.slice(at, best)));
    host.appendChild(el('span', 'hit', text.slice(best, best + len)));
    at = best + len;
  }
}

function findWords() {
  return String(FIND.q || '').split(/\s+/).filter(function (w) { return !!w; });
}

/* ---------- opening and closing the box ---------- */

/** @param {boolean} on @param {string} [kind] the pill it opens on: Chats opens it on Chat (Petar, 17
    December 2026: "It should be defaulted to chat only, as we are here in chats"), everything else on All. */
function findShow(on, kind) {
  var dlg = $('searchDialog'), box = $('findInput');
  if (!dlg || !box) return;
  on = !!on;
  if (on === FIND.open) { if (on) box.focus(); return; }
  FIND.open = on;
  var btn = $('searchBtn');
  if (btn) btn.setAttribute('aria-expanded', on ? 'true' : 'false');
  if (!on) {
    findMenuShow(false);
    if (FIND.timer) { clearTimeout(FIND.timer); FIND.timer = 0; }
    FIND.enter = 0;
    try { dlg.close(); } catch (err) { dlg.removeAttribute('open'); }
    return;
  }
  try { dlg.showModal(); } catch (err) { dlg.setAttribute('open', ''); }
  // Every opening starts at All. A pill is a way of narrowing the answer in
  // front of you, not a setting: coming back a day later and being told
  // "nothing here is a task" because that is what you pressed last time is a
  // papercut every single time.
  FIND.kind = kind || 'all';
  FIND.shown = FIND_STEP;
  FIND.pill = '';
  FIND.held = null;
  FIND.met.clear();
  FIND.answers.clear();
  FIND.typed = 0;
  var list = $('findList');
  if (list) list.scrollTop = 0;
  box.value = FIND.q;
  box.focus();
  box.select();
  // The sidebar is navigation and this is the way past it: on a screen it
  // was lying over, it has nothing left to do.
  sidebarDone();
  findAsk(true);
  // Once the box is on the screen, and before the first letter.
  setTimeout(findHeld, 60);
}

/* ---------- asking ---------- */

/** @param {boolean} now @param {boolean} [again] ask even for words answered a moment ago */
function findAsk(now, again) {
  if (FIND.timer) { clearTimeout(FIND.timer); FIND.timer = 0; }
  // Every letter is a question of its own, whether or not it is ever sent: an answer still on its
  // way is to the words before.
  FIND.gen++;
  FIND.enter = 0;
  FIND.moved = false;
  if (!FIND.q.trim()) {
    findWaiting(0);
    FIND.rows = findRecent(); FIND.counts = null; FIND.at = -1; FIND.fits = true;
    findPartial(false);
    findDraw();
    findAskLabels();
    return;
  }
  if (again) FIND.answers.clear();
  var had = FIND.answers.get(findKey());
  if (had && Date.now() - had.at < FIND_KEEP) {
    findWaiting(0);
    findTake(had.rows, had.counts);
    return;
  }
  findPartial(true);
  // What this page can find by itself, at once. Finding nothing, the rows on the screen stop being
  // the answer the moment the words change and say so: they fade until the answer replaces them.
  var local = again ? [] : findLocal(FIND.q, FIND.kind);
  // A task's number whose task this page does not hold is still to come, and Enter waits for it.
  FIND.fits = local.length > 0 && (!findNumber(FIND.q) || findNumber(findLabel(local[0])) === findNumber(FIND.q));
  if (local.length) {
    FIND.rows = local; FIND.at = 0;
    findDraw();
    findFirst();
  } else if (!again) findStale(true);
  if (!now) {
    var longest = Math.max.apply(null, findWords().map(function (w) { return w.length; }));
    FIND.timer = setTimeout(findSend, longest < 3 ? FIND_WAIT_SHORT : FIND_WAIT);
    return;
  }
  findSend();
}

function findSend() {
  if (FIND.timer) { clearTimeout(FIND.timer); FIND.timer = 0; }
  // A question that could not leave this page is not one to wait for. Until
  // 22 October 2026 it went nowhere and said nothing, and the box went on
  // showing the latest chats under whatever was typed (fr_7356fafcdd76). It
  // is asked again the moment the connection is back (`findReconnected`).
  if (!send({ type: 'search', q: FIND.q, kind: FIND.kind, gen: FIND.gen })) {
    findWaiting(0);
    FIND.asked = FIND.gen;
    findSaid('Not connected to Rouh. It searches as soon as it is back.', true);
    return;
  }
  findWaiting(FIND.gen);
}

function findKey() { return FIND.kind + '\n' + findWords().join(' ').toLowerCase(); }

/* The counts are the last answer's until this one arrives, and look it. */
function findPartial(on) {
  var pills = $('findPills');
  if (pills) pills.classList.toggle('is-partial', !!on);
}

/* How soon something was on the screen for the last letter typed. */
function findFirst() {
  if (FIND.typed && !FIND.first) FIND.first = performance.now() - FIND.typed;
}

/* ---------- what this page finds by itself ---------- */

/* The names this page already holds, once for each opening of the box: nothing is asked for them.
   Each is a row as the server would send it, with the words it is found by. */
function findHeld() {
  if (FIND.held) return FIND.held;
  var held = [], seen = {};
  function add(row, more) {
    var key = row.type + ':' + row.id;
    if (seen[key]) return;
    seen[key] = true;
    held.push({ row: row, name: String(row.title || '').toLowerCase(), more: String(more || '').toLowerCase() });
  }
  railChats().forEach(function (c) {
    if (c.id !== CHATS.general) add(findChatRow(c, ''), '');
  });
  function task(t) {
    if (!t || !t.folder) return;
    var last = String(t.folder).split('/').pop() || '';
    // A step opens to the page it built (`searching._open`).
    var step = /^\d+-\d+[.-]./.test(last);
    add({ type: 'task', id: t.id, title: t.title || '', label: findFolderNumber(t.folder), snippet: '',
      pinned: false, actions: FIND_TASK_ACTIONS, at: Number(t.worked_at) || 0, url: addrOf('task', t.folder),
      open: step ? { how: 'step', step: t.folder } : { how: 'task', task: t.folder } }, last);
    (t.steps || []).forEach(task);
  }
  (OBJ.tasks || []).forEach(task);
  (OBJ.projects || []).forEach(function (p) {
    if (!p.folder) return;
    add({ type: 'project', id: p.id, title: p.title || '', label: '', snippet: '', pinned: !!p.pinned, at: 0,
      url: addrOf('project', p.folder), open: { how: 'task', task: p.folder } }, String(p.folder).split('/').pop());
  });
  Object.keys(taskRecs).forEach(function (id) {
    var r = taskRecs[id];
    if (!r || !r.title) return;
    add({ type: 'run', id: id, title: r.title, label: '', snippet: '', archived: !!r.archived,
      at: (Date.parse(r.updated_at || r.created_at || '') || 0) / 1000, url: addrOf('run', id),
      open: { how: 'run', id: id } }, '');
  });
  FIND.held = held;
  FIND.cards = findCards();
  return held;
}

/* The settings, by their headings, which are all in this page already (`first_steps.settings` finds
   them on the server, by their first line of help as well). */
function findCards() {
  var out = [];
  if (!firstStepOn('search_settings')) return out;
  document.querySelectorAll('.settings-section[data-section] h4[id]').forEach(function (h) {
    var section = h.closest('.settings-section').getAttribute('data-section');
    var gene = geneOfSection(section), head = String(h.textContent || '').replace(/\s+/g, ' ').trim();
    if (!gene || !head) return;
    out.push({ said: head.toLowerCase().match(/[a-z0-9]+/g) || [], row: { type: 'setting', id: section + '#' + h.id,
      title: head, label: '', snippet: 'Setting, in ' + gene.name, at: 0, url: gene.route,
      open: { how: 'setting', route: gene.route, card: h.id }, actions: ['open', 'tab'] } });
  });
  return out;
}

/* The settings whose heading these words name: every one begins a word of it, the shortest heading first. */
function findSettings(words) {
  var asked = words.join(' ').match(/[a-z0-9]+/g) || [];
  if (asked.join('').length < 3) return [];
  return FIND.cards.filter(function (c) {
    return asked.every(function (a) { return c.said.some(function (w) { return w.indexOf(a) === 0; }); });
  }).sort(function (a, b) { return a.said.length - b.said.length; }).slice(0, 4).map(function (c) { return c.row; });
}

/* A task's number, however it is written: 62-16, 62.16 and 62-016 are one. '' for words. */
function findNumber(text) {
  var said = String(text || '').trim();
  return /^\d+(?:[-.]\d+)*$/.test(said) ? said.split(/[-.]/).map(Number).join('-') : '';
}

/* The rows this page can show for these words now, in the order the server ranks them
   (`searching.search`): Rouh's own pages, the task a number names, names, then what was found by its
   words since the box opened, the one worked on last first among each. */
function findLocal(q, kind) {
  var words = findWords().map(function (w) { return w.toLowerCase(); });
  var asked = findNumber(q);
  var found = [], seen = {};
  function all(text) {
    for (var i = 0; i < words.length; i++) if (text.indexOf(words[i]) < 0) return false;
    return true;
  }
  function take(row, rank) {
    var key = row.type + ':' + row.id;
    if (seen[key]) return;
    seen[key] = true;
    found.push({ row: row, rank: rank });
  }
  function wanted(row) {
    return kind === 'all' || row.type === kind || (kind === 'page' && !!row.page);
  }
  // A row the server has already sent says more than the page's own copy of it: its words too.
  FIND.met.forEach(function (row) {
    if (!wanted(row)) return;
    var number = asked && row.type === 'task' && findNumber(findLabel(row)) === asked;
    if (number) take(row, 0);
    else if (all(String(row.title || '').toLowerCase())) take(row, 1);
    else if (all(String(row.snippet || '').toLowerCase())) take(row, 2);
  });
  findHeld().forEach(function (h) {
    if (!wanted(h.row)) return;
    var number = asked && h.row.type === 'task' && findNumber(h.row.label) === asked;
    if (number) take(h.row, 0);
    else if (all(h.name) || (h.more && all(h.more))) take(h.row, 1);
  });
  found.sort(function (a, b) { return a.rank - b.rank || (b.row.at || 0) - (a.row.at || 0); });
  // A setting with every word in its heading is the answer itself, and goes first (`searching.gene_lines`).
  var out = kind === 'all' ? findSettings(words).concat(geneFound(words)) : [];
  return out.concat(found.map(function (f) { return f.row; })).slice(0, FIND_LOCAL);
}

/* The answer to `gen` is on its way, or nothing is (0). Slow, the box says it
   is searching; lost, it says Rouh has not answered, and typing again or the
   connection coming back asks again. */
function findWaiting(gen) {
  if (FIND.slow) { clearTimeout(FIND.slow); FIND.slow = 0; }
  FIND.asked = gen;
  if (!gen) return;
  FIND.slow = setTimeout(function () {
    if (FIND.asked !== gen || !FIND.open) return;
    findSaid('Searching…', false);
    FIND.slow = setTimeout(function () {
      FIND.slow = 0;
      if (FIND.asked !== gen || !FIND.open) return;
      findSaid('Rouh has not answered. Type again to search again.', true);
    }, FIND_LOST - FIND_SLOW);
  }, FIND_SLOW);
}

/* The rows on the screen are not the answer to the words in the field. */
function findStale(on) {
  var host = $('findList'), head = $('findHead');
  if (host) host.classList.toggle('is-stale', !!on);
  if (on && head) head.hidden = true;
}

/* The socket is open again. A question asked while it was down, or lost
   with it, is asked again rather than left unanswered. */
function findReconnected() {
  if (FIND.open && FIND.q && FIND.asked) findAsk(true, true);
}

/* The numbers for the list before anything is typed. It is drawn from the
   chats this page already holds, which do not carry the number of the task
   each is about, so it is drawn at once with whatever numbers were known
   and drawn again when the server has said (`searching.labels`). Until 4
   October 2026 it never asked, and not one row had a number
   (fr_a898cf088d57). */
function findAskLabels() {
  // Only of the rows that are drawn, and that have none yet: a chat filed in a task says it itself.
  var ids = [], i, row;
  for (i = 0; i < FIND.rows.length && i < FIND.shown; i++) {
    row = FIND.rows[i];
    if (row.type === 'chat' && !row.label && FIND.labels[row.id] === undefined) {
      FIND.labels[row.id] = '';
      ids.push(row.id);
    }
  }
  if (ids.length) send({ type: 'search_labels', kind: 'chat', ids: ids });
}

/** @param {import('./protocol').FromServer<'search_labels'>} m */
function findLabels(m) {
  if (!m || m.kind !== 'chat') return;
  var got = m.labels || {}, ids = Object.keys(got);
  ids.forEach(function (id) { FIND.labels[id] = got[id]; });
  if (!ids.length || !FIND.open || FIND.q.trim()) return;
  // Into the rows that are there, each in its empty column: the list is not drawn again under the
  // person's finger for a number.
  var host = $('findList'), words = findWords();
  FIND.rows.forEach(function (row, i) {
    if (row.type !== 'chat' || !got[row.id] || !host) return;
    row.label = got[row.id];
    var node = host.children[i];
    if (node) node.replaceWith(findRow(row, i, words));
  });
}

/* An answer. Thrown away unless it is the answer to the word in the field
   now: a box is typed into faster than a query comes back, and an older
   answer landing last is a list that does not match what is on the screen. */
/** @param {import('./protocol').FromServer<'search_results'>} m */
function findAnswer(m) {
  if (!m || Number(m.gen || 0) !== FIND.gen) return;
  findWaiting(0);
  var rows = findFolded(Array.isArray(m.results) ? m.results : []);
  rows.forEach(function (row) {
    if (!row.branch && row.type !== 'gene' && row.type !== 'setting' && row.type !== 'lesson') {
      FIND.met.set(row.type + ':' + row.id, row);
    }
  });
  FIND.answers.set(findKey(), { at: Date.now(), rows: rows, counts: m.counts || null });
  findTake(rows, m.counts || null);
  if (FIND.typed && window.RouhTrack) {
    // How long the person waited, never what they typed.
    findFirst();
    window.RouhTrack.event('ui.search', { duration_ms: performance.now() - FIND.typed, count: rows.length,
      props: { first: Math.round(FIND.first), letters: FIND.q.trim().length } });
    FIND.typed = 0;
  }
}

/* A whole answer onto the screen. The highlight stays on the row the person moved it to, wherever that
   row is now, and is on the first otherwise. */
function findTake(rows, counts) {
  var was = FIND.moved ? FIND.rows[FIND.at] : null, enter = FIND.enter, i;
  FIND.rows = rows;
  FIND.counts = counts;
  FIND.at = rows.length ? 0 : -1;
  FIND.fits = true;
  FIND.enter = 0;
  if (was) for (i = 0; i < rows.length; i++) if (rows[i].type === was.type && rows[i].id === was.id) FIND.at = i;
  findPartial(false);
  findDraw();
  // Never Ask Rouh, which nobody had been offered when they pressed it.
  if (enter && enter === FIND.gen && rows.length) findEnter();
}

/* Enter: the highlighted row. Pressed before there was anything to show for the words typed, it waits
   for the answer rather than opening a row that was found for something else. */
function findEnter() {
  if (!FIND.fits) { FIND.enter = FIND.gen; return; }
  if (FIND.at >= 0) findAct('open', FIND.at);
  // Nothing found, and Ask Rouh offered under it: Enter asks (`rouh/first_steps.py`, search_ask).
  else if (!FIND.rows.length && $('findAskRouh') && !$('findAskRouh').hidden) $('findAskRouh').click();
}

/* Each fork found, as a line of its own under the chat it hangs off. The
   server folds them there (`searching._fold_forks`): a fork is a side
   question of one chat and not a chat of its own, so it is never a row
   among the others. Each is still a row of the list to the keys and to a
   screen reader, so Up and Down step onto it and Enter opens it - the fork
   itself, at the message that matched. Opening is all it offers: pinning,
   renaming and deleting are the chat's. */
function findFolded(rows) {
  var out = [], i, k, row, f;
  for (i = 0; i < rows.length; i++) {
    row = rows[i];
    out.push(row);
    if (!Array.isArray(row.forks)) continue;
    for (k = 0; k < row.forks.length; k++) {
      f = row.forks[k];
      out.push({
        type: 'chat', branch: true, id: f.id, title: f.title, label: '',
        snippet: f.snippet || '', at: f.at, why: f.why, open: f.open, url: f.url,
        under: findName(row), actions: ['open', 'tab']
      });
    }
  }
  return out;
}

/* ---------- drawing ---------- */

function findDraw() {
  var host = $('findList');
  if (!host) return;
  findMenuShow(false);
  var words = findWords(), i;

  for (i = 0; i < FIND_PILLS.length; i++) {
    var pill = $('findPills').children[i];
    if (!pill) continue;
    var mine = FIND_PILLS[i] === FIND.kind;
    pill.classList.toggle('on', mine);
    pill.setAttribute('aria-selected', mine ? 'true' : 'false');
    var count = pill.querySelector('.find-count');
    var n = FIND.counts ? Number(FIND.counts[FIND_PILLS[i]] || 0) : -1;
    count.hidden = n < 0;
    count.textContent = n < 0 ? '' : String(n);
  }
  // Measured only when the pill that is on changed: a measure in the middle of drawing makes the
  // browser lay the whole page out for it, with every letter.
  if (FIND.pill !== FIND.kind) { FIND.pill = FIND.kind; findPillInView(); }

  host.textContent = '';
  host.classList.remove('is-stale');
  findDrawn(FIND.q.trim() ? FIND.rows.length : FIND.shown, words);
  var head = $('findHead');
  if (head) head.hidden = !!FIND.q.trim() || !FIND.rows.length;
  findSaid(findEmptyWords(), false);
  findAskPaint();
  // A list just drawn is at its top, where its first row is.
  if (FIND.at > 0) findKeepOnScreen();
}

/* The rows up to this one, put after the ones already there. */
function findDrawn(to, words) {
  var host = $('findList');
  if (!host) return;
  var some = document.createDocumentFragment();
  for (var i = host.children.length; i < FIND.rows.length && i < to; i++) some.appendChild(findRow(FIND.rows[i], i, words));
  host.appendChild(some);
}

/* More of the latest chats, as the end of the ones drawn is scrolled or stepped to. */
function findMore(to) {
  if (FIND.q.trim() || FIND.shown >= FIND.rows.length || to < FIND.shown) return;
  FIND.shown = to + FIND_STEP;
  findDrawn(FIND.shown, []);
  findAskLabels();
}
(function () {
  var host = $('findList');
  if (host) host.addEventListener('scroll', function () {
    if (host.scrollTop + host.clientHeight * 2 > host.scrollHeight) findMore(FIND.shown);
  }, { passive: true });
}());

/* Ask Rouh instead, under "Nothing matches", once the server has answered and found nothing on
   All (`rouh/first_steps.py`, search_ask): the same words, asked in the conversation. */
function findAskPaint() {
  var b = $('findAskRouh');
  if (!b) return;
  var want = firstStepOn('search_ask') && !!FIND.q.trim() && !FIND.rows.length && FIND.kind === 'all'
    && !!FIND.counts && !FIND.counts.all;
  b.hidden = !want;
  if (want) b.textContent = 'Ask Rouh: \u201c' + FIND.q.trim() + '\u201d';
}
(function () {
  var b = $('findAskRouh');
  if (!b) return;
  b.addEventListener('click', function () {
    var q = FIND.q.trim();
    if (!q) return;
    findShow(false);
    askRouh(q);
  });
}());

/* The pill that is on is always one you can see. On a phone the pills are a
   row that scrolls sideways, and it kept wherever it was last left: every
   opening starts at All again, so the next opening showed Tasks and Runs
   with All, the one that was on, scrolled off the left edge. */
function findPillInView() {
  var row = $('findPills'), pill = row && row.querySelector('.find-pill.on');
  if (!pill || row.scrollWidth <= row.clientWidth) return;
  var box = row.getBoundingClientRect(), at = pill.getBoundingClientRect();
  var pad = 12;
  if (at.left < box.left + pad) row.scrollLeft -= box.left + pad - at.left;
  else if (at.right > box.right - pad) row.scrollLeft += at.right - (box.right - pad);
}

/* The chats, latest first, before anything is typed.

   The sidebar listed every chat until 30 September 2026, when Petar asked
   for that list to go: he gets to the work through the task browser. A
   chat that is not a task's has no page in the task browser, though, so
   this is where it is found now, on the one press that is already the way
   past navigation. General first, then what is pinned, then the rest by
   when each was last used (`railChats`). A task's own chats are here too,
   each with its task's number in front: they were left to the words typed
   until 4 October 2026, which left only the chats in no task, and so not one
   number on the list Petar opened (fr_a898cf088d57, then fr_73496cfea391).
   On the Chats pill and on All; Tasks, Projects and Runs list their own latest. */
var FIND_LATEST = { all: 'Latest chats', chat: 'Latest chats', task: 'Latest tasks', project: 'Projects', run: 'Latest runs' };
function findRecent() {
  var head = $('findHead');
  if (head) head.textContent = FIND_LATEST[FIND.kind] || '';
  // The tasks, the projects and the runs this page holds, the same way: an empty screen under Tasks read
  // as having none (trials 3956 and 3957, 28 December 2026).
  if (FIND.kind !== 'all' && FIND.kind !== 'chat') {
    if (!FIND_LATEST[FIND.kind]) return [];
    return findHeld().map(function (h) { return h.row; }).filter(function (row) { return row.type === FIND.kind; })
      .sort(function (a, b) { return b.at - a.at; });
  }
  var out = railChats().map(function (c) {
    var general = c.id === CHATS.general;
    var row = findChatRow(c, general ? 'The main chat'
      : c.messages ? c.messages + (c.messages === 1 ? ' message' : ' messages')
        : 'Nothing said yet');
    // A chat filed into a task keeps its own name here, and wears the task as a tag (`findFiled`).
    if (!general && c.task && c.task_title) {
      row.filed = { number: findFolderNumber(c.task), title: String(c.task_title), at: Number(c.filed_at) || 0 };
    }
    // General is the one chat that cannot be pinned, renamed or deleted.
    if (general) row.actions = ['open', 'tab'];
    return row;
  });
  return FIND_MORE.rows && FIND.kind === 'all' ? FIND_MORE.rows(out) : out;
}

/* One of the chats this page holds, as a row. @param {any} c @param {string} said @returns {any} */
function findChatRow(c, said) {
  var general = c.id === CHATS.general;
  return {
    type: 'chat', id: c.id, title: railName(c),
    label: general ? '' : FIND.labels[c.id] || findFolderNumber(c.task),
    pinned: !general && !!c.pinned, filed: null, snippet: said,
    at: Number(c.updated_at) || 0, url: addrOf('chat', c.id),
    open: { how: 'chat', id: c.id }, actions: null
  };
}

/* Rows of screens added to the list before anything is typed, and opening one: set by another
   module (app/new_here.js, recent_places, `rouh/first_bright.py`).
   And `everyday`, told a screen found by an everyday word was opened (`rouh/first_plain.py`, search_everyday).
   @type {{rows: ((chats: any[]) => any[]) | null, go: ((row: any) => void) | null,
     everyday: ((id: string, word: string) => void) | null}} */
var FIND_MORE = { rows: null, go: null, everyday: null };

/* The number a task's folder says it is, the way `searching.number_of_folder`
   reads it: 85 out of `rouh/assistant/85.rouh-memory`, 62-16 out of
   `.../62.rouh/62-16.sharing...`, and 11-01 for a step that says only its
   own place under 11. So a task's chat wears its number the moment the list
   is drawn, before the server has said (`findLabels`). */
function findFolderNumber(folder) {
  var parts = String(folder || '').replace(/^\/+|\/+$/g, '').split('/');
  var said = [], i, m, name;
  for (i = 0; i < parts.length; i++) {
    m = /^(\d+(?:-\d+)*)(?=[.-]|$)/.exec(parts[i]);
    if (m) said.push(m[1]);
  }
  if (!said.length) return '';
  name = said[said.length - 1];
  for (i = said.length - 2; i >= 0; i--) {
    if (name.indexOf(said[i] + '-') === 0) break;
    name = said[i] + '-' + name;
  }
  return name;
}

function findEmptyWords() {
  if (!FIND.q.trim()) return FIND.rows.length ? '' : 'Type to search everything you have.';
  if (FIND.rows.length) return '';
  if (FIND.kind !== 'all' && FIND.counts && FIND.counts.all) {
    return 'Nothing here is a ' + (FIND_WORD[FIND.kind] || FIND.kind)
      + ', but All has ' + FIND.counts.all + '.';
  }
  return 'Nothing matches “' + FIND.q + '”.';
}

function findSaid(words, bad) {
  var said = $('findSaid');
  if (!said) return;
  said.textContent = words || '';
  said.classList.toggle('bad', !!bad);
  said.hidden = !words;
}

function findRow(row, i, words) {
  // A row found from the words that mattered of a question lights only those (`rouh/first_steps.py`).
  if (Array.isArray(row.words) && row.words.length) words = row.words;
  // A link to what it opens, the same address Open in new tab in its menu
  // opens, so Cmd-click and the browser's own menu take it to a tab too
  // (`linkTo`). Still an option of the list to the keys and a screen reader.
  // Marked `hl-nocall` as it is made: a hold on it is Rouh's to explain (app/hold_help.js), whose
  // sweep over new links would otherwise ask fourteen hundred selectors about each, with every letter.
  var node = el('a', 'find-row hl-nocall' + (i === FIND.at ? ' on' : ''));
  node.setAttribute('role', 'option');
  linkTo(node, findCan(row, 'tab') && row.url ? row.url : '');
  node.setAttribute('aria-selected', i === FIND.at ? 'true' : 'false');
  node.setAttribute('data-i', String(i));

  // A page wears its own icon and stands out from the other artifacts
  // (`searching.is_page`, `.find-row.is-page`).
  if (row.page) node.classList.add('is-page');
  // A fork, under the chat it hangs off (`findFolded`).
  if (row.branch) node.classList.add('is-branch');
  var icon = el('span', 'find-icon');
  // One of Rouh's own pages wears the glyph its link in the navigation wears
  // (`searching.gene_lines`, the gene registry).
  icon.appendChild((row.type === 'gene' && geneIcon(row.id)) ||
    findIcon(row.page ? 'page' : row.branch ? 'fork' : row.type));
  icon.title = row.type === 'gene' ? 'page in Rouh' : row.type === 'lesson' ? 'lesson in the Guide' : row.page ? 'page' : row.branch ? 'fork' : row.type;
  node.appendChild(icon);

  // The number of the task this is, or is in, in a column of its own in
  // front of the name: every row wears one, because everything here is
  // somewhere in the task browser (`searching._label`). A row in no task
  // keeps the column empty, so the names still start in one line.
  var num = el('span', 'find-num');
  findMark(num, findLabel(row), words);
  node.appendChild(num);

  var name = el('span', 'find-name');
  // A chat's emoji is its icon, and a press on it changes it (`chatIconPick`).
  var iconOf = row.type === 'chat' && !row.branch ? chatById(row.id) : null;
  var parts = iconOf ? chatIconParts(iconOf, findTitle(row)) : null;
  if (parts) {
    name.appendChild(chatIconButton(iconOf, parts, 'find-chat-icon'));
    var named = el('span', 'find-chat-words');
    findMark(named, parts.words, words);
    name.appendChild(named);
  } else {
    findMark(name, findTitle(row), words);
  }
  node.appendChild(name);

  // Found and still archived: opening it is fine, and the person should
  // know it is not on the live list before they do.
  if (row.archived) node.appendChild(el('span', 'find-tag', 'Archived'));
  if (row.filed) node.appendChild(findFiled(row.filed));
  if (row.branch) node.appendChild(el('span', 'find-tag', 'Sub-chat'));
  // Found from a word a letter or two off (`rouh/newcomer.py`, search_typos).
  if (row.near) node.appendChild(el('span', 'find-tag', 'Close match'));

  // Kept, the person's own mark, on a chat, a project, a run or a card. A task
  // or a subtask is never pinned (`searching.TASK_ACTIONS`).
  if (row.pinned) {
    var pin = el('span', 'find-pin', '📌');
    pin.title = 'Pinned';
    node.appendChild(pin);
  }

  var snip = el('span', 'find-snip');
  findMark(snip, row.snippet || '', words);
  node.appendChild(snip);

  node.appendChild(el('span', 'find-when', findWhen(row.at)));

  var acts = el('span', 'find-acts');
  var dots = el('button', 'find-dots', '⋯');
  dots.type = 'button';
  dots.setAttribute('data-act', 'menu');
  dots.setAttribute('aria-haspopup', 'menu');
  dots.setAttribute('aria-expanded', 'false');
  dots.setAttribute('aria-label', 'What to do with ' + findName(row));
  acts.appendChild(dots);
  var go = el('button', 'find-enter', '↵');
  go.type = 'button';
  go.setAttribute('data-act', 'open');
  go.setAttribute('aria-label', 'Open ' + findName(row));
  acts.appendChild(go);
  node.appendChild(acts);

  node.title = findName(row) + (row.snippet && row.snippet !== row.where
    ? '\n' + row.snippet : '') + (row.where ? '\n' + row.where : '');
  return node;
}

/* The tag of a chat that is in a task: a folder and the task's number and name. For a day after it was
   filed it says "now in" and stands out, so a chat Rouh moved on its own is seen to have moved and
   where to (Petar, 16 December 2026, signposts for automatic moves).
   @param {{number: string, title: string, at: number}} f */
function findFiled(f) {
  var fresh = !!f.at && Date.now() / 1000 - f.at < 86400;
  var tag = el('span', 'find-tag find-filed' + (fresh ? ' is-fresh' : ''));
  var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 16 16');
  svg.setAttribute('width', '12');
  svg.setAttribute('height', '12');
  svg.setAttribute('aria-hidden', 'true');
  var path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('d', 'M1.5 4.5v8h13v-6.5h-6.5l-1.5-1.5z');
  path.setAttribute('fill', 'none');
  path.setAttribute('stroke', 'currentColor');
  path.setAttribute('stroke-width', '1.4');
  path.setAttribute('stroke-linejoin', 'round');
  svg.appendChild(path);
  tag.appendChild(svg);
  var name = (f.number ? f.number + ' ' : '') + f.title;
  tag.appendChild(document.createTextNode((fresh ? 'now in ' : '') + (f.number || f.title)));
  // On a phone the number is the whole tag, so the chat's own name keeps its room (app.css).
  if (f.number) tag.appendChild(el('span', 'find-filed-name', ' ' + f.title));
  tag.title = (fresh ? 'Just filed into task ' : 'In task ') + name;
  return tag;
}

// The number a row is drawn with: the task's it is, or is in
// (`searching._label`), and the row's own number from before there was one.
function findLabel(row) {
  if (!row) return '';
  if (row.label) return String(row.label);
  return row.number != null ? String(row.number) : '';
}

// The name on a row, without that number - unless the name is nothing but
// the number, or starts with it. A task taken in from a folder is named
// from the folder, so `30.jarvis` is the task "30 Jarvis", and the column
// in front already says 30.
function findTitle(row) {
  var title = String((row && row.title) || '');
  var n = findLabel(row);
  if (!n || title === n) return title;
  if (title.indexOf(n + ' ') === 0 || title.indexOf(n + '.') === 0) {
    return title.slice(n.length + 1).replace(/^\s+/, '') || title;
  }
  return title;
}

// The whole name, number and all, for what a row is called out loud: its
// tooltip, the menu's label for a screen reader, and the delete dialog.
function findName(row) {
  if (row && row.branch) return 'the fork ' + findTitle(row) + ' of ' + row.under;
  var n = findLabel(row), title = findTitle(row);
  return n && title !== n ? n + ' ' + title : title;
}

function findMove(step) {
  if (!FIND.rows.length) return;
  var was = FIND.at;
  FIND.at = FIND.at < 0 ? (step > 0 ? 0 : FIND.rows.length - 1)
    : (FIND.at + step + FIND.rows.length) % FIND.rows.length;
  FIND.moved = true;
  findMore(FIND.at + 1);
  findPaint(was);
  findKeepOnScreen();
}

function findPaint(was) {
  var host = $('findList');
  if (!host) return;
  var nodes = host.children;
  if (was >= 0 && nodes[was]) {
    nodes[was].classList.remove('on');
    nodes[was].setAttribute('aria-selected', 'false');
  }
  if (FIND.at >= 0 && nodes[FIND.at]) {
    nodes[FIND.at].classList.add('on');
    nodes[FIND.at].setAttribute('aria-selected', 'true');
  }
}

function findKeepOnScreen() {
  var host = $('findList');
  if (!host || FIND.at < 0) return;
  var node = host.children[FIND.at];
  if (node && node.scrollIntoView) node.scrollIntoView({ block: 'nearest' });
}

/* ---------- the row menu ---------- */

function findMenuShow(on, i) {
  var menu = $('findMenu'), host = $('findList');
  if (!menu) return;
  var dots = host ? host.querySelectorAll('.find-dots') : [];
  for (var k = 0; k < dots.length; k++) dots[k].setAttribute('aria-expanded', 'false');
  if (!on) { menu.hidden = true; FIND.menu = -1; return; }
  var row = FIND.rows[i];
  if (!row) return;
  FIND.menu = i;
  RouhMenu.label($('findPin'), row.pinned ? 'Un-pin' : 'Pin');
  RouhMenu.icon($('findPin'), row.pinned ? 'unpin' : 'pin');
  // Only what this row can do. The rule over Delete goes with Delete.
  var items = menu.querySelectorAll('.menu-item');
  for (var n = 0; n < items.length; n++) {
    items[n].hidden = !findCan(row, items[n].getAttribute('data-do'));
  }
  var rule = menu.querySelector('.menu-rule');
  if (rule) rule.hidden = !findCan(row, 'delete');
  menu.hidden = false;
  var anchor = host.children[i];
  var button = anchor ? anchor.querySelector('.find-dots') : null;
  if (button) button.setAttribute('aria-expanded', 'true');
  // Its right edge under the dots, which are at the right end of the row.
  RouhMenu.place(menu, button || anchor, 'end');
}

/* ---------- what a row does ---------- */

var FIND_KEYS = { '1': 'open', '2': 'tab', '3': 'pin', '4': 'rename', '5': 'delete' };

function findAct(what, i) {
  var row = FIND.rows[i];
  if (!row || !findCan(row, what)) return;
  if (what === 'open') { findMenuShow(false); findGo(row); return; }
  if (what === 'tab') {
    findMenuShow(false);
    window.open(row.url, '_blank', 'noopener');
    return;
  }
  if (what === 'pin') {
    findMenuShow(false);
    send({ type: 'pin_object', kind: row.type, id: row.id, on: !row.pinned });
    return;
  }
  if (what === 'rename') {
    findMenuShow(false);
    var said = window.prompt('What should this be called?', row.title || '');
    if (said == null) return;
    send({ type: 'rename_object', kind: row.type, id: row.id, title: said });
    return;
  }
  if (what === 'delete') {
    findMenuShow(false);
    // The one delete dialog every cross on this page opens: it names the
    // thing, says what else goes with it counted by the server off the very
    // links the delete walks, and leaves its button disabled until that
    // sentence has arrived. A search result deletes exactly the way
    // everything else does, cascade and all (`askDelete`).
    askDelete(row.type, row.id, findName(row));
  }
}

/* Opening one, whatever it is. The instruction came with the row
   (`searching._open`), so this is four short cases and no rules of its own. */
function findGo(row) {
  if (!row) return;
  var how = (row.open && row.open.how) || 'none';
  // Found by its name in the other alphabet, or past an accent (`rouh/first_handy.py`, find_alphabet).
  if (row.alphabet && window.RouhHandy) window.RouhHandy.used('find_alphabet', 'opened', row.type);
  findShow(false);
  // What the server just said this folder is. A task and a project are both
  // a page on the canvas and both are addressed by their folder, so the
  // address bar has to know which word to put in front of it. It works that
  // out from the projects the rail already holds (`addrIsProject`), and
  // that list can still be on its way on the load that opened this very
  // address - so what the server said is kept, and believed first.
  if (how === 'task' && row.open.task) ADDR.kinds[row.open.task] = row.type;
  // The list of every chat, when the box was opened from it on a phone, gives way to what was picked.
  // Left up, it took the phone back to itself as the task's own chat followed the task's page
  // (`onChatSwitched`), half a second after the page had come (trial 3956, 28 December 2026).
  if (how !== 'chat' && narrow()) document.dispatchEvent(new CustomEvent('rouh:chats-list-done'));
  if (how === 'chat') { findMsgWant(row); chatShow(row.open.id); return; }
  /* The page first and the conversation after it, which is the order
     `openTaskThread` keeps when the same task is pressed in the rail.
     Loading a page takes the conversation by itself (`tasksHold`), so a
     conversation asked for before the load is folded away again by it, and
     a task opened from a link landed in a different layout from the same
     task opened from a row. They are one layout now.

     A project is the one that really does take the window: it is a page to
     browse and has no conversation of its own, and pressing it in the rail
     has always opened it that way (`pinnedProjectRow`). */
  if (how === 'task') {
    canvasTask(row.open.task);
    if (row.type !== 'project') chatIsWanted();
    return;
  }
  // A step opens to its own page, the same as a press on it anywhere else
  // (`openStepItem`), and a reload of that page's address lands back on it.
  if (how === 'step') { canvasStepPage(row.open.step); chatIsWanted(); return; }
  // Something inside a task or a project - a note, a folder, a page - which
  // only an address asks for (`searching._inside_line`). Exactly what the
  // press on its line loaded, laid out as the object it is in is laid out.
  if (how === 'page') {
    // What the folder is, which for a task's own page or document is the
    // task, whatever the row is drawn as (`searching._doc_line`).
    var over = row.open.kind || row.type;
    ADDR.kinds[row.open.task] = over;
    canvasLoad(row.open.page);
    if (over !== 'project') chatIsWanted();
    return;
  }
  // A card, a page, a document: the artifact itself, on its own layer over
  // the canvas. It used to be whatever owned it, which for every card on a
  // task's page was that page again (`searching._open`).
  if (how === 'card') { openCardView(row.open.id); return; }
  if (how === 'run') { findGoRun(row.open.id); return; }
  if (how === 'place' && FIND_MORE.go) { FIND_MORE.go(row); return; }
  if (how === 'projects') { projectsOpen(); return; }
  if (how === 'file') { findGoFile(row.open, row.title); return; }
  if (how === 'gene') {
    if (row.open.near) newcomerUsed('search_typos', row.open.id);
    if (row.open.plain) firstStepUsed('search_words', row.open.id);
    if (row.open.everyday && FIND_MORE.everyday) FIND_MORE.everyday(row.open.id, String(row.open.everyday));
    geneGo(row.open.id);
    return;
  }
  // A card of one of Anatomy's sections, at its section (`rouh/first_steps.py`, search_settings).
  if (how === 'setting') { settingOpen(row.open.route, row.open.card); return; }
  // A Guide lesson, at its own page (`rouh/newcomer.py`, search_lessons).
  if (how === 'lesson') {
    newcomerUsed('search_lessons', row.open.id);
    sidebarDone();
    goToAddress(row.open.route);
    return;
  }
  notify('There is nothing built to open for “' + findName(row)
    + '” yet.', { tone: 'info' });
}

/* The message a search matched, in the chat it opens: the server is asked which it is as the
   chat is opened (`searching.message_at`), and the chat, once both are here, is scrolled to it
   and lights it for a moment, so a fork or a chat found by something said halfway up is opened
   there and not at its end. Kept only for a little while: a switch that never comes must not
   throw some later chat about. Every row carried its message until 28 December 2026, which was
   most of what a search spent its time on, for the one row that is opened. */
var FIND_MSG_WAIT = 15000;

function findMsgWant(row) {
  FIND.msg = null;
  // A row under the latest chats was not found by any words.
  if (!row || !FIND.q.trim()) return;
  if (!send({ type: 'search_message', chat: row.open.id, q: FIND.q })) return;
  FIND.msg = { chat: row.open.id, msg: 0, ex: 0, words: findWords(),
    shown: !!CHATS && CHATS.active === row.open.id, until: Date.now() + FIND_MSG_WAIT };
}

/** @param {import('./protocol').FromServer<'search_message'>} m */
function findMsgHere(m) {
  var want = FIND.msg;
  if (!want || !m || want.chat !== m.of) return;
  if (!m.msg) { FIND.msg = null; return; }
  want.msg = Number(m.msg);
  want.ex = Number(m.ex) || 0;
  if (want.shown) findMsgReveal(want.chat);
}

function findMsgReveal(chatId) {
  var want = FIND.msg;
  if (!want) return;
  if (Date.now() > want.until) { FIND.msg = null; return; }
  if (want.chat !== chatId) return;
  want.shown = true;
  if (!want.msg) return;
  FIND.msg = null;
  var sel = '.turn[data-msg="' + want.msg + '"], .turn[data-msgs~="' + want.msg + '"]';
  // A turn drawn live, and kept as it was along a strip (`forkPark`), has
  // only its exchange: then it is the one of that exchange that says the
  // words, or the exchange's question.
  function turn() {
    var t = transcriptEl();
    if (!t) return null;
    var at = t.querySelector(sel);
    if (at || !want.ex) return at;
    var of = t.querySelectorAll('.turn[data-root="' + want.ex + '"]'), i, k, said;
    for (i = of.length - 1; i >= 0; i--) {
      said = String(of[i].textContent || '').toLowerCase();
      for (k = 0; k < want.words.length; k++) {
        if (said.indexOf(String(want.words[k]).toLowerCase()) < 0) break;
      }
      if (k === want.words.length) return of[i];
    }
    return of[0] || null;
  }
  function there() {
    var at = turn();
    if (at && at.scrollIntoView) at.scrollIntoView({ block: 'center' });
    return at;
  }
  // After the frame the transcript is drawn in, and once more after what
  // is read back with it - its cards - has had its moment to push the
  // conversation to its end.
  // Looked for again until it is there: a chat whose transcript is still being drawn has not got it
  // in that first frame.
  requestAnimationFrame(function look() {
    if (FIND.msg || !CHATS || CHATS.active !== chatId || Date.now() > want.until) return;
    var at = there();
    if (!at) { setTimeout(look, 80); return; }
    at.classList.add('found-turn');
    setTimeout(there, 400);
    setTimeout(function () { at.classList.remove('found-turn'); }, 2600);
  });
}

/* A file the person uploaded, opened as the file itself and never as the
   words read out of it: a picture in the same viewer a press on it in the
   conversation opens, a PDF or plain text in a tab of its own, and anything
   a browser would not show on this address handed over as the download it
   is, without a blank tab left behind. Which of the three is the server's
   answer (`uploads._shown_as`), not this file's. */
function findGoFile(open, name) {
  if (!open || !open.url) return;
  if (open.as === 'picture') { openImage(open.url, name); return; }
  if (open.as === 'tab') { window.open(open.url, '_blank', 'noopener'); return; }
  var a = document.createElement('a');
  a.href = open.url;
  a.download = name || '';
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

//: A run asked for by its own address before the rail's list of runs had
//: arrived. A page opened at `/run/<id>` asks for it the moment the socket
//: is up, which is before the first snapshot of the runs has landed, so the
//: ask is held here and tried again when it does (`runsArrived`).
var RUN_WANTED = '';

/* A run opens where a run lives: on the task list, and for a run of the one
   program that means its terminal on the canvas, which is what pressing its
   row does (`openTask`). A run the list has forgotten says so rather than
   opening nothing. */
function findGoRun(id) {
  var rec = taskRecs[id];
  if (!rec) { RUN_WANTED = id; return; }
  RUN_WANTED = '';
  // Opened, and never closed. Pressing the deploy card toggles it, which is
  // right for a press and wrong for an address: a run reached by its own
  // link has to end up open whether or not its card already was. A run and
  // one of Rouh's own jobs both open on the canvas, which never closes on a
  // second press.
  if (rec.mode === 'one' || jobOpens(rec) || !rec.open) openTask(rec);
  // Any other run opens on its card, on the runs page.
  if (rec.mode !== 'one' && !jobOpens(rec)) {
    runsOpen(runKind(rec));
    var host = $('tasksList'), nodes = host ? host.children : [];
    for (var i = 0; i < nodes.length; i++) {
      if (nodes[i].getAttribute('data-id') === String(id) && nodes[i].scrollIntoView) {
        nodes[i].scrollIntoView({ block: 'nearest' });
        break;
      }
    }
  }
}

/* The rail's runs have arrived, which is where a run asked for by its own
   address before there was a list lands. Only a whole snapshot is allowed
   to give up on one: a single run's own message says nothing about whether
   another exists. */
function runsArrived(whole) {
  if (!RUN_WANTED) return;
  if (taskRecs[RUN_WANTED]) { findGoRun(RUN_WANTED); return; }
  if (!whole) return;
  RUN_WANTED = '';
  notify('That run is not on the task list any more.', { tone: 'warning' });
  addrTouch();
}

/* A pin or a rename came back. The list is asked again rather than patched:
   what changed may have changed what matches, and a row renamed out of the
   query has to leave the list it was renamed in. */
/** @param {import('./protocol').FromServer<'object_changed'>} m */
function findChanged(m) {
  if (!m) return;
  if (!m.ok) {
    var why = m.why || 'That could not be done.';
    if (FIND.open) findSaid(why, true); else notify(why, { tone: 'error' });
    return;
  }
  if (FIND.open) { FIND.held = null; FIND.met.clear(); findAsk(true, true); }
}

/* ---------- Move this chat ----------

   Petar, 20 December 2026: "when I press unlink, I get a popup that allows me to select a task, but not
   NONE. there is a different option that is file in a task, which does have some tasks (I don't
   understand why some are without numbers) but also doesn't have a search. so it is confusing.
   basically a wrongly started chat should be able to get to the root chat list and also to any other
   place - chat or task."

   So there is one box for every chat, a side chat or not, on the chat's three dots as Move this chat…
   (it replaced Unlink, Unfile and File in a task, which were three ways into two half-pickers). Right
   under the field is the button Move to your Chats, on its own: no task, and hanging off no other chat
   (a button of its own since 21 December 2026, when it was the first row of the list: "movingg it to
   chats should be a more prominent button"). Under it, two columns on a desk, tasks and steps beside
   chats ("side by side, not under each other"), one under the other on a phone. Before anything is
   typed, the tasks and steps last talked about and the latest chats, a handful each; typed
   words are asked of the server, which searches tasks, steps and chats as the search box does
   (`rouh/chatmove.py`), so a box over two thousand tasks still opens at once. Every task and step wears
   its number; a task made with New task has none yet, and its row says so.

   The arrows move, Enter or a press picks, and picking is the whole move: one `place_chat`, which the
   server carries out or refuses in a sentence. The answer is `attached`, the answer every move has, so
   the bar that says where it went is the one every move puts up (`movedTell`). Escape, the cross and a
   press outside close it, and nothing has moved.

   It is still called `detach…` in the names here, where it began (6 October 2026, a fork detached into
   a task); `moveAsk` is the same box. */

/** @type {{chat: string, q: string, rows: any[], at: number, gen: number, timer: any, busy: boolean, where: any, wait: boolean, picked: any, keyed: boolean}} */
var DETACH = { chat: '', q: '', rows: [], at: -1, gen: 0, timer: 0, busy: false, where: null,
               wait: false, picked: null, keyed: false };

//: The one line that is always first: back to the list of chats, in no task and under no chat.
/** @type {any} */
var MOVE_ROOT = { type: 'root', id: '', title: 'Your Chats, on its own',
                  snippet: 'No task, and under no other chat' };

/** @param {any} chat */
function detachAsk(chat) {
  var dlg = $('detachDialog'), box = $('detachInput');
  if (!dlg || !box || !chat || !chat.id) return;
  var row = chatById(chat.id) || chat;
  DETACH = { chat: chat.id, q: '', rows: [], at: -1, gen: DETACH.gen, timer: 0,
             busy: false, where: moveWhereNow(row), wait: true, picked: null, keyed: false };
  $('detachHead').textContent = 'Move this chat';
  moveSayWhat(row);
  dlg.classList.remove('is-busy');
  box.value = '';
  detachSaid('', false);
  try { dlg.showModal(); } catch (err) { dlg.setAttribute('open', ''); }
  box.focus();
  detachSearch(true);
}
var moveAsk = detachAsk;

/* Where the chat is now, as far as this page knows it, until the server says (`where` on the first
   answer): under the chat it hangs off, in its task, or on its own. */
function moveWhereNow(row) {
  if (row && row.fork_of) {
    var up = chatById(row.fork_of) || FORKS.strip.filter(function (f) { return f.id === row.fork_of; })[0];
    return { kind: 'chat', id: row.fork_of, label: up ? threadName(up) : '' };
  }
  if (row && row.task_id) return { kind: 'task', id: row.task_id,
                                    label: (row.number != null ? row.number + ' ' : '') + (row.task_title || '') };
  return { kind: 'root' };
}

function moveSayWhat(row) {
  var w = DETACH.where || { kind: 'root' }, now;
  var own = row || chatById(DETACH.chat) || {};
  var where = (/^\d+-/.test(w.label || '') ? 'step ' : 'task ') + (w.label || '');
  if (w.kind === 'chat') now = 'is a side chat of \u201c' + (w.label || 'another chat') + '\u201d';
  else if (w.kind === 'task' && own.thread) now = 'is the chat of ' + where;
  else if (w.kind === 'task') now = 'is in ' + where;
  else now = 'is in your Chats, on its own';
  // Named always, a task's own chat too (trial 2071: "the move panel does not name the chat").
  // By its name on the Chats list; a task's own chat with no name of its own would only repeat the task's.
  var name = railName(own);
  if (own.thread && name === threadName(own)) name = '';
  $('detachWhat').textContent = (name ? '\u201c' + name + '\u201d' : 'This chat') + ' '
    + now + '. Every message goes with it.';
  // Already in your Chats: the button would move nothing, and the line above says where it is.
  var wrap = $('moveRootWrap');
  if (wrap) wrap.hidden = w.kind === 'root';
}

function detachClose() {
  var dlg = $('detachDialog');
  if (!dlg) return;
  try { dlg.close(); } catch (err) { dlg.removeAttribute('open'); }
}

function detachOpen() {
  var dlg = $('detachDialog');
  return !!dlg && dlg.open;
}

/* Ask the server: the handful before anything is typed, or what the words find. Typing waits for a
   pause, as the search box does; Enter asks at once. */
function detachSearch(now) {
  if (DETACH.timer) { clearTimeout(DETACH.timer); DETACH.timer = 0; }
  if (!now) {
    DETACH.timer = setTimeout(function () { DETACH.timer = 0; detachSearch(true); }, FIND_WAIT_SHORT);
    return;
  }
  DETACH.gen++;
  DETACH.wait = true;
  detachDraw();
  send({ type: 'move_places', q: DETACH.q, chat: DETACH.chat, gen: DETACH.gen });
}

/* An answer, kept only when it is the answer to the words in the field now. */
/** @param {import('./protocol').FromServer<'move_places'>} m */
function detachAnswer(m) {
  if (!m || Number(m.gen || 0) !== DETACH.gen || !detachOpen()) return;
  if (m.where) { DETACH.where = m.where; moveSayWhat(null); }
  DETACH.wait = false;
  var rows = (Array.isArray(m.rows) ? m.rows : []).filter(function (row) {
    return !(row.type === 'chat' && row.id === DETACH.chat);
  });
  // Tasks and steps first, then chats: the order the arrows walk them, left column then right.
  DETACH.rows = rows.filter(function (row) { return row.type === 'task'; })
    .concat(rows.filter(function (row) { return row.type !== 'task'; }));
  // After a word, the first place it is not in already, so Enter picks what the word found. Before
  // one, nothing: Enter on an untouched box moves nothing (the arrows or a press choose).
  DETACH.at = -1;
  for (var i = 0; DETACH.q && i < DETACH.rows.length; i++) {
    if (!moveHere(DETACH.rows[i])) { DETACH.at = i; break; }
  }
  detachDraw();
}

//: Whether this row is where the chat is now.
function moveHere(row) {
  var w = DETACH.where || { kind: 'root' };
  if (row.type === 'root') return w.kind === 'root';
  return w.kind === row.type && w.id === row.id;
}

/* Two groups of the one list: tasks and steps, and chats. Each has its heading and, with nothing in
   it, says so in its own column, so the other column never slides across into its place. */
function detachDraw() {
  var host = $('detachList');
  if (!host) return;
  var words = DETACH.q ? String(DETACH.q).split(/\s+/).filter(function (w) { return !!w; }) : [];
  host.textContent = '';
  var cols = [
    { type: 'task', id: 'moveColTasks',
      head: DETACH.q ? 'Tasks and steps' : 'Tasks and steps you talked about last',
      none: DETACH.q ? 'No task or step matches.' : 'No tasks yet.' },
    { type: 'chat', id: 'moveColChats',
      head: (DETACH.q ? 'Chats' : 'Latest chats') + ' \u00b7 it becomes a side chat of the one you pick',
      none: DETACH.q ? 'No chat matches.' : 'No other chats yet.' }];
  cols.forEach(function (c) {
    var col = el('div', 'chmv-col');
    col.setAttribute('role', 'group');
    col.setAttribute('aria-labelledby', c.id);
    var head = el('p', 'find-head move-head', c.head);
    head.id = c.id;
    col.appendChild(head);
    var n = 0;
    for (var i = 0; i < DETACH.rows.length; i++) {
      var row = DETACH.rows[i];
      if ((row.type === 'task') !== (c.type === 'task')) continue;
      col.appendChild(detachRow(row, i, words));
      n++;
    }
    if (!n) col.appendChild(el('p', 'chmv-none', DETACH.wait ? (DETACH.q ? 'Looking\u2026' : '') : c.none));
    host.appendChild(col);
  });
  if (DETACH.busy) return;
  detachSaid('', false);
  detachKeepOnScreen();
}

/* The row Enter would pick is lit only where there is a keyboard to press it, or once a word is typed or
   an arrow pressed: on a phone a lit first row read as a choice already made (trial 2053). */
function moveShowAt() {
  return !!(DETACH.q || DETACH.keyed || !window.matchMedia('(hover: none)').matches);
}

/* One place, drawn the way the search box draws a row: its glyph, its number in a column of its own,
   its name, and a few words after it. */
function detachRow(row, i, words) {
  var here = moveHere(row);
  var node = el('div', 'find-row move-row' + (i === DETACH.at && moveShowAt() ? ' on' : '') + (here ? ' is-here' : ''));
  node.setAttribute('role', 'option');
  node.setAttribute('aria-selected', i === DETACH.at ? 'true' : 'false');
  if (here) node.setAttribute('aria-disabled', 'true');
  node.setAttribute('data-i', String(i));
  var icon = el('span', 'find-icon');
  icon.appendChild(findIcon(row.type === 'chat' && row.side ? 'fork' : row.type));
  node.appendChild(icon);
  var num = el('span', 'find-num');
  if (row.type === 'task') findMark(num, row.label || '', words);
  else if (row.type === 'chat' && row.label) findMark(num, row.label, words);
  node.appendChild(num);
  var name = el('span', 'find-name');
  findMark(name, row.title || '', words);
  node.appendChild(name);
  var said = here ? 'It is here now'
    : row.type === 'task' && row.loose ? 'No number yet: made with New task'
        : row.type === 'task' && row.step ? 'Step'
          : row.type === 'task' ? detachState(row.state)
            : row.side ? 'Side chat' : '';
  node.appendChild(el('span', 'find-snip', said || ''));
  node.appendChild(el('span', 'find-when', row.type === 'chat' ? findWhen(row.at) : ''));
  node.title = here ? 'It is here already'
    : row.type === 'task' ? 'Move it into ' + (row.step ? 'step ' : 'task ') + (row.label ? row.label + ' ' : '')
        + (row.title || '')
        : 'Move it under “' + (row.title || 'this chat') + '”, as a side chat';
  return node;
}

function detachState(state) {
  return { waiting: 'Waiting on you', done: 'Done' }[String(state || '')] || '';
}

function detachNode(host, i) {
  return host ? host.querySelector('.find-row[data-i="' + i + '"]') : null;
}

function detachMove(step) {
  if (!DETACH.rows.length) return;
  var host = $('detachList'), was = DETACH.at;
  DETACH.keyed = true;
  DETACH.at = DETACH.at < 0 ? (step > 0 ? 0 : DETACH.rows.length - 1)
    : (DETACH.at + step + DETACH.rows.length) % DETACH.rows.length;
  detachPaint(host, was);
  detachKeepOnScreen();
}

function detachPaint(host, was) {
  var a = detachNode(host, was), b = detachNode(host, DETACH.at);
  if (a) { a.classList.remove('on'); a.setAttribute('aria-selected', 'false'); }
  if (b) { b.classList.add('on'); b.setAttribute('aria-selected', 'true'); }
}

function detachKeepOnScreen() {
  var node = detachNode($('detachList'), DETACH.at);
  if (node && node.scrollIntoView) node.scrollIntoView({ block: 'nearest' });
}

function detachSaid(words, bad) {
  var said = $('detachSaid');
  if (!said) return;
  said.textContent = words || '';
  said.classList.toggle('bad', !!bad);
  said.hidden = !words;
}

/* Picked: the one message that moves it, and the box waits for the answer, so a second press cannot
   send it twice. The place it is in already moves nothing, and says so. */
function detachPick(i) {
  movePickRow(DETACH.rows[i]);
}

/** @param {any} row */
function movePickRow(row) {
  if (!row || DETACH.busy || !DETACH.chat) return;
  if (moveHere(row)) { detachSaid('It is there already. Pick another place, or Escape to leave it.', false); return; }
  DETACH.busy = true;
  DETACH.picked = row;
  $('detachDialog').classList.add('is-busy');
  detachSaid(row.type === 'root' ? 'Moving it to your Chats…'
    : 'Moving it to “' + (row.title || '') + '”…', false);
  send({ type: 'place_chat', id: DETACH.chat, to: row.type, target: row.id || '' });
}

/* The answer to a pick, which is `attached` about the chat. True when it was this box's to take: it
   closes and the bar says where the chat went, or it stays open and says why not. A chat moved into a
   task opens that task beside it, as opening a task's chat does (18 December 2026). */
/** @param {import('./protocol').FromServer<'attached'>} m */
function detachAnswered(m) {
  if (!m || !DETACH.busy || m.kind !== 'chat' || m.id !== DETACH.chat) return false;
  DETACH.busy = false;
  $('detachDialog').classList.remove('is-busy');
  if (!m.ok) {
    detachSaid(m.why || 'It could not be moved there.', true);
    return true;
  }
  var picked = DETACH.picked, moved = DETACH.chat;
  var leftTask = !!(DETACH.where && DETACH.where.kind === 'task');
  DETACH.chat = '';
  detachClose();
  movedTell(m, 'moved');
  // The chat on screen is put there again by the server, laid out where it is now (`place_chat`).
  var onScreen = moved === CHATS.active
    || FORKS.strip.some(function (f) { return f.id === moved; });
  // What it reads changed with where it is (a side chat reads the chat above it): its Context
  // line is asked again (app/reading.js).
  window.dispatchEvent(new CustomEvent('rouh:reading-again'));
  // The Content tab follows where the chat is now (Petar, 18 December 2026: a chat of a task opens that
  // task beside it): under a chat of a task, that task; out of a task into your Chats, nothing of it.
  if (onScreen && picked && picked.type === 'chat') {
    var parent = chatById(picked.id);
    if (parent && parent.task) {
      moveBehind(String(parent.task));
      chatIsWanted();
    } else if (leftTask && tasksViewing()) goNow();
  }
  if (onScreen && picked && picked.type === 'root' && leftTask && tasksViewing()) goNow();
  if (picked && picked.type === 'task' && m.owner && onScreen) {
    var folder = m.owner.folder || '';
    // Beside the chat, which stays where it is in the address (`movedOpen` does the same).
    if (folder) {
      moveBehind(folder);
      // And the chat stays in view beside it: loading a page folds the chat away by itself.
      chatIsWanted();
    }
  }
  return true;
}

/* A task's page put on the canvas behind the chat that was just moved into it, never in front of it: the
   address keeps the chat, and on a phone the chat stays the pane on screen (`onChatSwitched` does the
   same for a chat opened). The bar's Open button is the press that goes to the page. */
/** @param {string} folder */
function moveBehind(folder) {
  ADDR.chatNamed = true;
  CANVAS.redraw = true;
  try { canvasTask(folder); } finally { ADDR.chatNamed = false; CANVAS.redraw = false; }
}

(function () {
  var dlg = $('detachDialog'), box = $('detachInput'), list = $('detachList');
  if (!dlg || !box || !list) return;
  $('detachClose').addEventListener('click', detachClose);
  $('moveRootBtn').addEventListener('click', function () { movePickRow(MOVE_ROOT); });
  // Closed however it was closed, nothing moves: a pick still on its way is answered, and the answer
  // is put in the bar instead.
  dlg.addEventListener('close', function () {
    if (DETACH.timer) { clearTimeout(DETACH.timer); DETACH.timer = 0; }
    if (!DETACH.busy) DETACH.chat = '';
  });
  // A press on the backdrop, which is the dialog element itself.
  dlg.addEventListener('click', function (e) {
    if (e.target === dlg) detachClose();
  });
  box.addEventListener('input', function () {
    DETACH.q = box.value.trim();
    detachSearch(false);
  });
  list.addEventListener('click', function (e) {
    var node = e.target && e.target.closest ? e.target.closest('.find-row') : null;
    if (node) detachPick(Number(node.getAttribute('data-i')));
  });
  // Hovering a row moves the highlight with it, as it does in the box.
  list.addEventListener('mousemove', function (e) {
    var node = e.target && e.target.closest ? e.target.closest('.find-row') : null;
    if (!node) return;
    var i = Number(node.getAttribute('data-i'));
    if (i === DETACH.at) return;
    var was = DETACH.at;
    DETACH.at = i;
    detachPaint(list, was);
  });
  dlg.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowDown') { e.preventDefault(); detachMove(1); return; }
    if (e.key === 'ArrowUp') { e.preventDefault(); detachMove(-1); return; }
    if (e.key === 'Enter' && !e.isComposing) {
      // Enter on a button (Move to your Chats, the cross) is that button's own press.
      if (e.target && e.target !== box && e.target.tagName === 'BUTTON') return;
      e.preventDefault();
      // Words typed faster than the answer: Enter asks now and waits for what comes back.
      if (DETACH.timer || DETACH.wait) { if (DETACH.timer) detachSearch(true); return; }
      if (DETACH.at >= 0) detachPick(DETACH.at);
    }
  });
}());

/* ------------------------------------------------------------ find on the screen */

/* Find, over everything on the screen: Cmd+F, or Ctrl+F off a Mac.
 *
 * Petar, 20 December 2026: "also I would love it if I had CMD +F to search on all content panes.
 * chat, content, hovers like widget or settings… and highlight in gray each appearance and the
 * active one in yellow. follow chrome's search concept."
 *
 * So it is Chrome's find bar: a small bar at the top right, the words, "3 of 12", Previous, Next
 * and Close. It looks through every part of the window a person can see - the chat, the canvas,
 * Settings, the navigation, a panel open over them - and, when a dialog is open, through that
 * dialog alone, since nothing behind it can be reached. A task's page on the canvas is a frame,
 * whose words this page cannot read, so the page is sent the words and marks and counts them
 * itself (`pages.find_script`); its matches are counted where the frame stands on the screen.
 *
 * Case is ignored and a run of spaces matches one space. Each match is grey and the current one
 * yellow, drawn with the browser's highlight layer, so no word on the page is rewritten and a page
 * redrawing itself under the bar loses nothing. It counts again as the screen changes (a reply
 * arriving, a panel opening). Enter and Shift+Enter, Cmd+G and Cmd+Shift+G, and F3 go to the next
 * and the one before, round from the end to the start as in Chrome; Escape closes it and takes
 * the marks away. The chat's own Find, on its three dots, is left as it is: it also finds side
 * chats by name and goes by day, and the two never mark at once.
 */
var PFIND_MAX = 2000;
var PFIND_MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || '');
/** One match: a range on this page, or the `i`th of the frame's own. @typedef {{r?: Range, f?: HTMLIFrameElement, i?: number}} PFindHit */
var PFIND = {
  open: false, q: '', gen: 0, at: -1, capped: false,
  /** @type {PFindHit[]} */ hits: [],
  /** The frame on the canvas the words were sent to, and how many it found for this `gen`. @type {HTMLIFrameElement | null} */
  frame: null, frameN: 0, frameAt: -2,
  /** Where the keyboard was when the bar opened, given back when it closes. @type {Element | null} */
  back: null,
  timer: 0, typing: 0,
  /** @type {MutationObserver | null} */ watch: null,
};

/** @returns {any} */
function pfindLayer() {
  var c = /** @type {any} */ (window.CSS);
  return c && c.highlights && typeof (/** @type {any} */ (window)).Highlight === 'function' ? c.highlights : null;
}

/** The dialog in front, when one is open as a dialog: only it can be reached, so only it is searched. */
function pfindDialog() {
  var open = document.querySelectorAll('dialog[open]');
  for (var i = open.length - 1; i >= 0; i--) {
    try { if (open[i].matches(':modal')) return /** @type {HTMLElement} */ (open[i]); } catch (err) { return null; }
  }
  return null;
}

/** The task page on the canvas, while it is showing. @returns {HTMLIFrameElement | null} */
function pfindFrame() {
  var f = /** @type {HTMLIFrameElement | null} */ (document.querySelector('#tasksView:not([hidden]) #tasksBody > iframe'));
  return f && f.contentWindow && pfindSeen(f) ? f : null;
}

/** Drawn and showing: not display none, not hidden, not see-through, not a sliver read only by a screen reader. @param {Element} e */
function pfindSeen(e) {
  var any = /** @type {any} */ (e);
  if (typeof any.checkVisibility === 'function') {
    if (any.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return true;
  } else if (e.getClientRects().length) return true;
  // A wrapper drawn as its children alone (display: contents) has no box, and is "not visible" for it;
  // what is in it is judged by itself.
  return getComputedStyle(e).display === 'contents';
}

/** Every match of `q` in what can be seen, in the order it stands on the screen. @param {string} q @returns {PFindHit[]} */
function pfindAll(q) {
  /** @type {PFindHit[]} */
  var hits = [];
  PFIND.capped = false;
  if (!q) return hits;
  var bar = $('pageFind');
  var root = pfindDialog() || document.body;
  var want = q.toLowerCase().replace(/\s+/g, ' ');
  var frame = PFIND.frame;
  /** @type {Text[]} */ var nodes = [];
  /** @type {number[]} */ var offs = [];
  var flat = '', space = false;
  /** @type {Map<Element, boolean>} */ var sized = new Map();
  function match() {
    for (var j = flat.indexOf(want); j >= 0 && hits.length < PFIND_MAX; j = flat.indexOf(want, j + want.length)) {
      var r = document.createRange();
      try {
        r.setStart(nodes[j], offs[j]);
        r.setEnd(nodes[j + want.length - 1], offs[j + want.length - 1] + 1);
        hits.push({ r: r });
      } catch (err) { /* a node gone while it was being read */ }
    }
    if (hits.length >= PFIND_MAX) PFIND.capped = true;
    nodes = []; offs = []; flat = ''; space = false;
  }
  var walk = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, { acceptNode: function (n) {
    if (n.nodeType === 3) return NodeFilter.FILTER_ACCEPT;
    var e = /** @type {Element} */ (n);
    if (e === bar) return NodeFilter.FILTER_REJECT;
    var tag = e.tagName;
    if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'NOSCRIPT' || tag === 'TEMPLATE' || tag === 'TEXTAREA'
      || tag === 'SELECT' || tag === 'OPTION' || tag === 'title' || tag === 'TITLE') return NodeFilter.FILTER_REJECT;
    if (tag === 'DIALOG' && e !== root && !(/** @type {HTMLDialogElement} */ (e)).open) return NodeFilter.FILTER_REJECT;
    if ((/** @type {HTMLElement} */ (e)).hidden || !pfindSeen(e)) return NodeFilter.FILTER_REJECT;
    return NodeFilter.FILTER_SKIP;
  } });
  for (var n = walk.nextNode(); n && !PFIND.capped; n = walk.nextNode()) {
    var v = String(n.nodeValue || '');
    if (!v) continue;
    var up = n.parentElement;
    if (up && up.tagName === 'IFRAME') continue;
    // A word kept off the screen for a screen reader only, one pixel square: not something to find.
    if (up) {
      var big = sized.get(up);
      if (big === undefined) { var b = up.getBoundingClientRect(); big = b.width > 1 || b.height > 1; sized.set(up, big); }
      if (!big) continue;
    }
    for (var i = 0; i < v.length; i++) {
      var c = v.charAt(i);
      if (c === ' ' || c === '\n' || c === '\t' || c === '\r' || c === '\f' || c === ' ') {
        if (space) continue;
        c = ' ';
        space = true;
      } else space = false;
      var lo = c.toLowerCase();
      flat += lo.length === 1 ? lo : c;
      nodes.push(/** @type {Text} */ (n));
      offs.push(i);
    }
    if (flat.length > 200000) match();
  }
  match();
  // The frame's own, counted where the frame stands among the rest.
  if (frame && frame.isConnected && PFIND.frameN > 0 && root.contains(frame)) {
    var at = hits.length;
    for (var h = 0; h < hits.length; h++) {
      var r0 = /** @type {Range} */ (hits[h].r);
      if (r0.comparePoint(frame, 0) < 0) { at = h; break; }
    }
    /** @type {PFindHit[]} */ var ours = [];
    for (var k = 0; k < PFIND.frameN; k++) ours.push({ f: frame, i: k });
    hits.splice.apply(hits, /** @type {any} */ ([at, 0].concat(/** @type {any} */ (ours))));
  }
  return hits;
}

/** In sight: on the screen and inside every box around it that scrolls. @param {Range} r */
function pfindInSight(r) {
  var b = r.getBoundingClientRect();
  if (!b.width && !b.height) return false;
  if (b.top < 0 || b.bottom > window.innerHeight || b.left < 0 || b.right > window.innerWidth) return false;
  for (var e = r.startContainer.parentElement; e && e !== document.body; e = e.parentElement) {
    var s = getComputedStyle(e);
    if (s.overflowX === 'visible' && s.overflowY === 'visible') continue;
    var c = e.getBoundingClientRect();
    if (b.top < c.top || b.bottom > c.bottom || b.left < c.left || b.right > c.right) return false;
  }
  return true;
}

function pfindPaint() {
  var hl = pfindLayer();
  if (!hl) return;
  var H = /** @type {any} */ (window).Highlight;
  /** @type {Range[]} */ var mine = [];
  PFIND.hits.forEach(function (h) { if (h.r) mine.push(h.r); });
  hl.set('rouh-find', new H(...mine));
  var now = PFIND.at >= 0 && PFIND.hits[PFIND.at] && PFIND.hits[PFIND.at].r ? new H(PFIND.hits[PFIND.at].r) : new H();
  now.priority = 1;
  hl.set('rouh-find-now', now);
}

function pfindCount() {
  var c = $('pageFindCount');
  if (!c) return;
  var n = PFIND.hits.length;
  var said = !PFIND.q ? '' : !n ? 'None' : (PFIND.at + 1) + ' of ' + n + (PFIND.capped ? '+' : '');
  if (c.textContent !== said) c.textContent = said;
  var q = $('pageFindQ');
  if (q) q.classList.toggle('none', !!PFIND.q && !n);
  var prev = /** @type {HTMLButtonElement | null} */ ($('pageFindPrev'));
  var next = /** @type {HTMLButtonElement | null} */ ($('pageFindNext'));
  if (prev && prev.disabled !== !n) prev.disabled = !n;
  if (next && next.disabled !== !n) next.disabled = !n;
}

/** Tell the frame the words, and which of its own is the current one (-1 for none). @param {boolean} go @param {boolean} [again] */
function pfindTellFrame(go, again) {
  var f = PFIND.frame;
  if (!f || !f.contentWindow) return;
  var h = PFIND.hits[PFIND.at];
  var at = h && h.f === f ? /** @type {number} */ (h.i) : -1;
  if (!go && !again && at === PFIND.frameAt) return;
  PFIND.frameAt = at;
  try { f.contentWindow.postMessage({ type: 'rouh-frame-find', q: PFIND.q, at: at, go: go, gen: PFIND.gen, again: !!again }, '*'); } catch (err) {}
}

/** Go to one of them, round from the end to the start. @param {number} i */
function pfindGo(i) {
  var n = PFIND.hits.length;
  PFIND.at = n ? ((i % n) + n) % n : -1;
  pfindPaint();
  pfindCount();
  var h = PFIND.hits[PFIND.at];
  if (h && h.r) {
    if (!pfindInSight(h.r)) {
      var up = h.r.startContainer.parentElement;
      // Going up the chat is the reader moving: it stops following its end, or it is pulled straight back.
      if (up && up.closest('#transcript')) shared.stick = false;
      if (up) up.scrollIntoView({ block: 'center', inline: 'nearest' });
    }
  } else if (h && h.f) {
    h.f.scrollIntoView({ block: 'nearest' });
  }
  pfindTellFrame(!!(h && h.f));
}

/** Count again, keeping the current one where it was. @param {boolean} fresh the words changed */
function pfindRun(fresh) {
  /** @type {PFindHit | null} */
  var was = PFIND.hits[PFIND.at] || null;
  var f = pfindFrame();
  if (f !== PFIND.frame) { PFIND.frame = f; PFIND.frameN = 0; PFIND.frameAt = -2; if (f) fresh = true; }
  PFIND.hits = pfindAll(PFIND.q);
  var at = -1;
  if (!fresh && was) {
    for (var i = 0; i < PFIND.hits.length; i++) {
      var h = PFIND.hits[i];
      if (was.r && h.r && h.r.startContainer === was.r.startContainer && h.r.startOffset === was.r.startOffset) { at = i; break; }
      if (was.f && h.f === was.f && h.i === was.i) { at = i; break; }
    }
    if (at < 0) at = Math.min(PFIND.at, PFIND.hits.length - 1);
    PFIND.at = at;
    pfindPaint();
    pfindCount();
    pfindTellFrame(false);
    return;
  }
  // New words: the first one in sight, as Chrome starts from where the reader is; else the first.
  for (var j = 0; j < PFIND.hits.length && at < 0; j++) {
    var r = PFIND.hits[j].r;
    if (r && pfindInSight(r)) at = j;
  }
  if (at < 0) for (var k = 0; k < PFIND.hits.length && at < 0; k++) if (PFIND.hits[k].f) at = k;
  pfindGo(at < 0 ? 0 : at);
  if (fresh && PFIND.frame) { PFIND.gen += 1; pfindTellFrame(false, true); }
}

/** The screen changed under the bar: count again, at most every third of a second, never on every word of a reply. */
function pfindLater() {
  if (!PFIND.open || !PFIND.q || PFIND.timer) return;
  PFIND.timer = window.setTimeout(function () {
    PFIND.timer = 0;
    if (PFIND.open && PFIND.q) pfindRun(false);
  }, 350);
}

/** @returns {HTMLElement} */
function pfindBar() {
  var bar = $('pageFind');
  if (bar) return bar;
  bar = el('div', 'page-find');
  bar.id = 'pageFind';
  bar.setAttribute('role', 'search');
  bar.setAttribute('aria-label', 'Find on this screen');
  bar.hidden = true;
  var q = /** @type {HTMLInputElement} */ (el('input', 'page-find-q'));
  q.id = 'pageFindQ';
  q.type = 'text';
  q.autocomplete = 'off';
  q.spellcheck = false;
  q.enterKeyHint = 'search';
  q.placeholder = 'Find on this screen';
  q.setAttribute('aria-label', 'Find on this screen');
  var count = el('span', 'page-find-count');
  count.id = 'pageFindCount';
  count.setAttribute('aria-live', 'polite');
  var line = el('span', 'page-find-line');
  line.setAttribute('aria-hidden', 'true');
  /** @param {string} id @param {string} label @param {string} path */
  function btn(id, label, path) {
    var b = /** @type {HTMLButtonElement} */ (el('button', 'page-find-btn'));
    b.type = 'button';
    b.id = id;
    b.setAttribute('aria-label', label);
    b.title = label;
    b.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" '
      + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' + path + '"/></svg>';
    return b;
  }
  var prev = btn('pageFindPrev', 'The one before (Shift+Enter)', 'm6 15 6-6 6 6');
  var next = btn('pageFindNext', 'The next one (Enter)', 'm6 9 6 6 6-6');
  var x = btn('pageFindClose', 'Close Find (Escape)', 'M6 6l12 12M18 6 6 18');
  prev.disabled = next.disabled = true;
  bar.append(q, count, line, prev, next, x);
  q.addEventListener('input', function () {
    window.clearTimeout(PFIND.typing);
    PFIND.typing = window.setTimeout(function () {
      var w = q.value.replace(/^\s+/, '');
      if (w === PFIND.q) return;
      PFIND.q = w;
      PFIND.gen += 1;
      pfindRun(true);
    }, 90);
  });
  q.addEventListener('keydown', function (e) {
    if (e.isComposing) return;
    if (e.key === 'Enter') { e.preventDefault(); pfindStep(e.shiftKey ? -1 : 1); }
    else if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); pfindClose(); }
  });
  bar.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && e.target !== q) { e.preventDefault(); e.stopImmediatePropagation(); pfindClose(); return; }
    // The bar's keys are its own: in an open dialog, Enter would otherwise also open that dialog's chosen row,
    // and the arrows move its list. Rouh's keys over the whole window listen before this and still work.
    e.stopPropagation();
  });
  prev.addEventListener('click', function () { pfindStep(-1); });
  next.addEventListener('click', function () { pfindStep(1); });
  x.addEventListener('click', function () { pfindClose(); });
  document.body.appendChild(bar);
  return bar;
}

/** Next or the one before, with the words in the box counted first if they were still being typed. @param {number} by */
function pfindStep(by) {
  var q = /** @type {HTMLInputElement | null} */ ($('pageFindQ'));
  var w = q ? q.value.replace(/^\s+/, '') : PFIND.q;
  if (w !== PFIND.q) { window.clearTimeout(PFIND.typing); PFIND.q = w; PFIND.gen += 1; pfindRun(true); return; }
  if (!PFIND.hits.length) return;
  pfindGo(PFIND.at + by);
}

/** The bar on top of everything, in the open dialog when there is one, which alone can be reached. @param {HTMLElement} bar */
function pfindPlace(bar) {
  var host = pfindDialog() || document.body;
  var pop = typeof (/** @type {any} */ (bar)).showPopover === 'function';
  if (bar.parentElement !== host) {
    if (pop && bar.matches(':popover-open')) (/** @type {any} */ (bar)).hidePopover();
    host.appendChild(bar);
  }
  bar.hidden = false;
  if (pop) {
    if (!bar.hasAttribute('popover')) bar.setAttribute('popover', 'manual');
    if (!bar.matches(':popover-open')) (/** @type {any} */ (bar)).showPopover();
  }
}

function pfindOpen() {
  var bar = pfindBar();
  var q = /** @type {HTMLInputElement} */ ($('pageFindQ'));
  // The chat's own Find closes, so the two never mark the screen at once.
  var chatQ = $('chatFindQ');
  var chatPanel = $('chatFind');
  if (chatQ && chatPanel && !chatPanel.hidden) chatQ.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }));
  // Words picked on the screen are what is looked for, as in Chrome; else the words of last time.
  var sel = window.getSelection ? String(window.getSelection() || '') : '';
  var picked = sel && sel.length <= 200 && !/\n/.test(sel.trim()) && !bar.contains(document.activeElement) ? sel.trim() : '';
  if (!PFIND.open) {
    var a = document.activeElement;
    PFIND.back = a && a !== document.body && a !== q ? a : null;
  }
  pfindPlace(bar);
  if (picked) q.value = picked;
  q.focus();
  q.select();
  var again = !PFIND.open;
  PFIND.open = true;
  if (!PFIND.watch && typeof MutationObserver === 'function') {
    PFIND.watch = new MutationObserver(function (list) {
      // A dialog opened or closed: the bar goes to the one in front, or back onto the page, at once.
      if (PFIND.open && !bar.hidden && bar.parentElement !== (pfindDialog() || document.body)) {
        var had = bar.contains(document.activeElement) || document.activeElement === document.body;
        pfindPlace(bar);
        if (had) q.focus({ preventScroll: true });
        pfindLater();
      }
      for (var i = 0; i < list.length; i++) {
        if (!bar.contains(list[i].target)) { pfindLater(); return; }
      }
    });
    PFIND.watch.observe(document.body, { childList: true, subtree: true, characterData: true,
      attributes: true, attributeFilter: ['hidden', 'open'] });
  }
  var w = q.value.replace(/^\s+/, '');
  if (w !== PFIND.q || again) { PFIND.q = w; PFIND.gen += 1; pfindRun(true); }
}

function pfindClose() {
  if (!PFIND.open) return;
  PFIND.open = false;
  window.clearTimeout(PFIND.timer);
  window.clearTimeout(PFIND.typing);
  PFIND.timer = 0;
  if (PFIND.watch) { PFIND.watch.disconnect(); PFIND.watch = null; }
  var hl = pfindLayer();
  if (hl) { hl.delete('rouh-find'); hl.delete('rouh-find-now'); }
  var f = PFIND.frame;
  if (f && f.contentWindow) try { f.contentWindow.postMessage({ type: 'rouh-frame-find', q: '', at: -1, gen: PFIND.gen }, '*'); } catch (err) {}
  PFIND.hits = [];
  PFIND.at = -1;
  PFIND.frame = null;
  PFIND.frameN = 0;
  PFIND.frameAt = -2;
  var bar = $('pageFind');
  if (bar) {
    var had = bar.contains(document.activeElement);
    try { if (bar.matches(':popover-open')) (/** @type {any} */ (bar)).hidePopover(); } catch (err) {}
    bar.hidden = true;
    var back = PFIND.back;
    PFIND.back = null;
    if (had && back && back.isConnected && typeof (/** @type {any} */ (back)).focus === 'function') {
      try { (/** @type {HTMLElement} */ (back)).focus({ preventScroll: true }); } catch (err) {}
    }
  }
}

/** Cmd+F, Ctrl+F off a Mac; and, while the bar is open, Cmd+G, Cmd+Shift+G and F3 to go on. @param {KeyboardEvent} e */
function pfindKey(e) {
  if (e.defaultPrevented || e.altKey || e.isComposing) return;
  if (e.key === 'F3' && !e.metaKey && !e.ctrlKey) {
    if (!PFIND.open) return;
    e.preventDefault();
    pfindStep(e.shiftKey ? -1 : 1);
    return;
  }
  var k = String(e.key || '').toLowerCase();
  if (k !== 'f' && k !== 'g' && e.code !== 'KeyF' && e.code !== 'KeyG') return;
  if (PFIND_MAC ? !(e.metaKey && !e.ctrlKey) : !(e.ctrlKey && !e.metaKey)) return;
  var g = k === 'g' || (k !== 'f' && e.code === 'KeyG');
  if (g) {
    if (!PFIND.open) return;
    e.preventDefault();
    pfindStep(e.shiftKey ? -1 : 1);
    return;
  }
  if (e.shiftKey) return;
  e.preventDefault();
  pfindOpen();
}
window.addEventListener('keydown', pfindKey, true);

// The task page on the canvas: how many it found, and Cmd+F or Cmd+G pressed inside it.
window.addEventListener('message', function (e) {
  var m = e.data;
  if (!m || (m.type !== 'rouh-page-found' && m.type !== 'rouh-page-findkey')) return;
  var f = pfindFrame();
  if (!f || e.source !== f.contentWindow) return;
  if (m.type === 'rouh-page-findkey') {
    if (m.key === 'f') pfindOpen();
    else if (m.key === 'g' && PFIND.open) pfindStep(m.shift ? -1 : 1);
    return;
  }
  if (!PFIND.open || f !== PFIND.frame || (m.gen | 0) !== PFIND.gen) return;
  var n = Math.max(0, Math.min(PFIND_MAX, Number(m.n) | 0));
  if (n === PFIND.frameN) return;
  var fresh = PFIND.frameN === 0 && !PFIND.hits.some(function (h) { return !!h.r; });
  PFIND.frameN = n;
  pfindRun(false);
  // Found only in the page: go to its first, as the words were just typed.
  if (fresh && n) {
    for (var i = 0; i < PFIND.hits.length; i++) if (PFIND.hits[i].f) { pfindGo(i); break; }
  }
});

export { detachAnswer, detachAnswered, detachAsk, moveAsk, FIND, FIND_KEYS, FIND_MORE, findAct, findAnswer, findAsk, findReconnected,
  findChanged, findGo, findLabels, findMenuShow, findMove, findMsgReveal, findPaint, findShow,
  findEnter, findMsgHere, RUN_WANTED, runsArrived };
