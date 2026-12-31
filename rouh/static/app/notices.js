/* Rouh's page, notifications (`rouh/notices.py`).
 *
 * Petar, 10 October 2026 (fr_8f09d161935f): "The navigation should pop up from
 * the top, like iOS. If I have more than one, they stack on top of each other.
 * If I click the stack, they expand into a single row and a single column, and
 * I can scroll through them. If I tap one of them, I see it fully expanded in
 * the same column of items." And: "if I swipe them left, I dismiss them, and if
 * I swipe right, I go to the task, the chat, or whatever that notification
 * links to, if there's anything. If there's nothing, then nothing happens when
 * I swipe right." And: "I can push up to get away from it, meaning I'm going to
 * look at it in a little bit or later."
 *
 * So there are three ways it is on the screen:
 *
 *   off    nothing new: only the bell in the sidebar, with how many are still
 *          to read.
 *   stack  something new: the newest notice drops in at the top, the others
 *          as layers under it. Left, it is dismissed and the next one is on
 *          top; right, it goes where it leads, and is dismissed; up, the whole
 *          stack is put away under the bell; a tap goes to the chat or task
 *          it came from, or opens the column for one from neither.
 *   list   the column, from a tap on the stack or a press on the bell: every
 *          notice of the last week, newest first, scrolling: New over the
 *          last day's, Earlier over the rest (`listed`). A press on its
 *          icon opens one in place, all of it, with the decision it asks drawn
 *          inside it and a button for where it leads. The same swipes work on
 *          every row.
 *
 * A notice is told in one place (31 December 2026). This page tells the server
 * that it drew one only while somebody is at it (`attending`), and that they are
 * still there after it dropped in (`stayedHere`): then the phone stays quiet.
 * Drawn by nobody's screen, or by one they then left, it goes to the phone (the
 * server decides that), and drops in on no screen after it.
 *
 * With a mouse the same drags work, and every one of them is a button too:
 * the cross on a card, the grip under the stack, and the buttons inside an
 * opened notice. A drag that starts on a notice's words in the column is the
 * mouse choosing them, not a swipe.
 *
 * A press on a notice goes to the chat or task it came from. Petar, 25 December
 * 2026: "can the notification also take me to that chat when I click it?
 * Knowing the name is good, but I don't want to go searching for it." So its
 * "From the chat ..." is a link there, and a press anywhere on the card that is
 * not a control does the same (`pressGoes`), on the top card and in the column.
 * The strip with the icon still opens it, words can still be chosen, and one
 * from no chat or task, or that asks a decision, is pressed as it always was
 * (`from.tap`, `rouh/notice_from.py`).
 *
 * A notice that has been followed has done its job. Petar, 11 October 2026
 * (fr_a7c05457e6a3): "When I tap on the button to visit something for link
 * from the notification it has to be dismissed. I should not come back to
 * notifications and find it again there". So going where one leads - its
 * button, a swipe right, or a link inside the decision it asks - dismisses it
 * in the same press, everywhere it is shown. Answering a decision, Later and
 * opening one in place do not: they are not going anywhere.
 *
 * Opened, a notice says all of it. Petar, 10 October 2026 (fr_70b1c378cc0e):
 * "when I tap a notification, it shows in full. But in full with ellipsis.
 * Which makes no sense because that is not in full. Either give me 'see more'
 * link or something." So the server keeps every word (a finished job's whole
 * closing message, not the phone's line or two), and an opened one draws it
 * whole as the markdown it is.
 *
 * Only the strip down its left, where its icon is, opens and closes it, and a
 * chevron under the icon says which way it will go. Petar, 15 October 2026
 * (fr_8341875cfa83): "Sometimes I need to copy paste text from those
 * notifications. However I can't do that, because when I tap on them, they
 * expand contract ... I like the sidebar where the icon is. Can we make this
 * tappable and have a little icon to tell you that. Also remove the see more
 * link. It is annoying because it is close to the other buttons below." So in
 * the column a notice's words are only words, to be chosen and copied, and
 * there is no See more under them. The top card of the stack opens the column
 * from its strip, and wherever it is pressed when it came from no chat or task:
 * nothing is opened in place there.
 *
 * A tab left behind by a deploy says nothing of its own about it: the finished
 * run that put the new build live carries the Reload on its notice (`ranHere`):
 * "These are two notifications for the same thing ... if the run was a feature
 * that need restart, just add the button reload to it" (Petar, 11 October 2026,
 * fr_c09961ff435d). The page's own "Rouh has been updated" is gone since 13
 * October 2026, at his asking (`noteBuild`).
 */
import { $, el, linkTo } from 'app/helpers.js';
import { send } from 'app/socket.js';
import { shared } from 'app/shared.js';
import { A, MIC } from 'app/voice.js';
import { goToAddress, renderMarkdown } from 'app/cards.js';
import { sidebarDone } from 'app/controls.js';

/** A notice as this page holds it: the server's, which may carry a Reload (`ranHere`), or the
 *  page's own (a negative id), which may carry something to do (`run`, labelled `link_label`)
 *  and a severity (`tone`, from `notify`).
 *  and a severity (`tone`, from `notify`); and, beside it, a second thing to do (`also`, such as Say no
 *  beside an invite's Join, since 18 December 2026).
 *  @typedef {import('./protocol').Notice & { reload?: boolean, tone?: Tone, run?: () => void,
 *    also?: { label: string, run: () => void }, tech?: string }} Notice */

/** @typedef {'error' | 'warning' | 'success' | 'info'} Tone */

var NT = {
  /** The server's and the page's own together, newest first. @type {Notice[]} */
  items: [],
  /** @type {Notice[]} */
  server: [],
  /** The page's own, this tab's alone (`notify`). @type {Notice[]} */
  local: [],
  unread: 0,
  serverUnread: 0,
  /** @type {'off' | 'stack' | 'list'} */
  mode: 'off',
  /** The one opened in the column, by id, or 0. */
  open: 0,
  /** Acted on here and not yet confirmed by the server, so a listing already on its way
   *  cannot bring it back for a moment. @type {Record<number, string>} */
  acted: {},
  /** Told the server it was drawn while the person was at this page, and when, for the ones
   *  whose phone copy waits to know whether they stayed (`stayedHere`). @type {number[]} */
  seenIds: [],
  seenAt: 0,
  /** @type {Record<number, boolean>} */
  seen: {},
  /** Drawn on this page already, so only a new one drops in. */
  /** @type {Record<number, boolean>} */
  shown: {},
  /** Where New ends and Earlier begins in the column, in seconds, fixed when it opens so a
   *  notice does not move from one to the other under the finger. 0 while it is closed. */
  cut: 0,
  /** Decisions drawn inside opened notices (`decision.js`), and the host they answer through. */
  /** @type {Record<string, any>} */
  cards: {},
  host: null
};

/* How far a card has to travel, or how fast, before letting go of it counts. */
var SWIPE_PX = 96;
var SWIPE_SPEED = 0.55;   // px per ms
var UP_PX = 36;
var MOVE_PX = 8;

var ICONS = {
  job: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  reminder: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2.5M5 3.5L2.8 5.7M19 3.5l2.2 2.2"/>',
  decision: '<path d="M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7z"/><path d="M9 12l2 2 4-4"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3.8 6.6l8.2 6.2 8.2-6.2"/>',
  brief: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M5.3 18.7l1.8-1.8M16.9 7.1l1.8-1.8"/>',
  meeting: '<circle cx="9" cy="8" r="3"/><path d="M3 20a6 6 0 0 1 12 0"/><circle cx="17" cy="9" r="2.4"/><path d="M15.5 14.2A5 5 0 0 1 21 19"/>',
  conflict: '<path d="M6 3v12"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="6" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/>',
  browser: '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><path d="M3 9h18"/>',
  payment: '<rect x="2.5" y="5.5" width="19" height="13" rx="2"/><path d="M2.5 10h19M6 15h4"/>',
  heartbeat: '<path d="M3 12h4l2-5 4 10 2-5h6"/>',
  gene: '<path d="M7 3c0 6 10 6 10 12s-10 3-10 6"/><path d="M17 3c0 6-10 6-10 12s10 3 10 6"/><path d="M8.5 7h7M8.5 17h7"/>',
  error: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.4v.1"/>',
  warning: '<path d="M10.3 4.2L2.8 17.5A2 2 0 0 0 4.5 20.5h15a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0z"/><path d="M12 9.5v4M12 16.9v.1"/>',
  success: '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16.2 9.5"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.6v.1"/>',
  rouh: '<circle cx="12" cy="12" r="3.8"/><path d="M16.8 14.8C17.4 17.4 21 14.9 21.4 17.4M12 17.6C10 19.4 14 21.2 12 22.8M7.2 14.8C4.6 14 5 18.4 2.6 17.4M7.2 9.2C6.6 6.6 3 9.1 2.6 6.6M12 6.4C14 4.6 10 2.8 12 1.2M16.8 9.2C19.4 10 19 5.6 21.4 6.6"/>'
};

/** @param {string} kind */
function icon(kind) {
  var span = el('span', 'nt-ico nt-k-' + (ICONS[kind] ? kind : 'rouh'));
  span.setAttribute('aria-hidden', 'true');
  span.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor"' +
    ' stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + (ICONS[kind] || ICONS.rouh) + '</svg>';
  return span;
}

/** How long ago, the way a phone says it: now, 4m, 2h, Mon. @param {number} at */
function ago(at) {
  var s = Math.max(0, Date.now() / 1000 - at);
  if (s < 60) return 'now';
  if (s < 3600) return Math.floor(s / 60) + 'm';
  if (s < 86400) return Math.floor(s / 3600) + 'h';
  return new Date(at * 1000).toLocaleDateString([], { weekday: 'short' });
}

/* ---------- what is new, and what is on the screen ---------- */

/** The notices still to drop in at the top, newest first. Not one the person was there for on
 *  another screen: it waits under the bell, and is told once. */
function fresh() {
  return NT.items.filter(function (n) {
    return n.state === 'new' && !NT.acted[n.id] && !(n.seen && n.phone === 'skipped' && !NT.seen[n.id]);
  });
}

/** @param {Notice} n */
function isRead(n) { return n.state === 'read' || NT.acted[n.id] === 'read'; }

/** How long a notice is listed under New: a day. */
var NEW_FOR = 24 * 3600;

/** Every notice the column lists, not dismissed here, newest first, in two sections by when it
 *  came: New, the last day's, and Earlier, the rest of the week's. Read or not is the dot on
 *  each, never which section it is in. They were once split that way, unread over read, and a
 *  notice opened a minute after it came sank under ones from the night before: "In reality the
 *  food was the new thing, the ones on top in section new are the older ones. Can you double
 *  check that there ordering is correct by recency- most recent on top" (Petar, 15 October
 *  2026, fr_c57b6f2118f1). */
function listed() {
  var keep = NT.items.filter(function (n) { return NT.acted[n.id] !== 'dismiss'; });
  var cut = (NT.mode === 'list' && NT.cut) || Date.now() / 1000 - NEW_FOR;
  return {
    recent: keep.filter(function (n) { return n.at >= cut; }),
    earlier: keep.filter(function (n) { return n.at < cut; })
  };
}

/** @param {number[]} ids @param {'seen' | 'stayed' | 'later' | 'read' | 'dismiss'} what */
function act(ids, what) {
  // The page's own are this page's to change, and the server has never heard of them.
  var mine = ids.filter(function (id) { return id < 0; });
  ids = ids.filter(function (id) { return id >= 0; });
  if (mine.length && what !== 'seen' && what !== 'stayed') {
    NT.local = NT.local.filter(function (n) { return !(what === 'dismiss' && mine.indexOf(n.id) >= 0); });
    NT.local.forEach(function (n) { if (mine.indexOf(n.id) >= 0) n.state = what === 'read' || n.state === 'read' ? 'read' : 'later'; });
    merge();
  }
  if (ids.length) {
    if (what !== 'seen' && what !== 'stayed') ids.forEach(function (id) { NT.acted[id] = what; });
    send({ type: 'notice', act: what, ids: ids });
  }
  // The bell is right at once rather than when the server answers.
  if (what !== 'seen' && what !== 'stayed') count();
}

/** Whether the server's list has come once already: what is in the first one is not new. */
var heardOnce = false;

/** The server's list, on connect and whenever one is said or acted on anywhere.
 * @param {import('./protocol').FromServer<'notices'>} m */
function noticesHeard(m) {
  // A gene the registry blocklisted, or one with an update waiting (`rouh/genelab.py`):
  // the shared links in the navigation, and Meta, Gene registry, are drawn again now, so a
  // gene switched off by the blocklist is gone from every open tab at once.
  var known = {};
  NT.server.forEach(function (n) { known[n.id] = true; });
  if (heardOnce && (m.items || []).some(function (n) { return n.kind === 'gene' && !known[n.id]; })) {
    if (window.RouhNav) window.RouhNav.refresh();
    if (window.RouhGenes) window.RouhGenes.reload();
  }
  heardOnce = true;
  NT.server = (m.items || []).slice();
  NT.serverUnread = m.unread || 0;
  merge();
  // What the server has caught up with no longer needs holding here.
  var by = {};
  NT.items.forEach(function (n) { by[n.id] = n; });
  Object.keys(NT.acted).forEach(function (k) {
    var n = by[+k], did = NT.acted[+k];
    if (!n || (did === 'later' && n.state === 'later') || (did === 'read' && n.state === 'read')) {
      delete NT.acted[+k];
    }
  });
  if (NT.open && !by[NT.open]) NT.open = 0;
  settledSpare();
  if (NT.mode !== 'list') NT.mode = fresh().length ? 'stack' : 'off';
  draw();
  // The page of every one (`noticespage.js`) reads its view again.
  if (window.RouhNoticesPage) window.RouhNoticesPage.moved();
  phoneAsk();
}

/** The server's and the page's own as one list, newest first, and the count still to read.
 *  A run's notice that put live what this page is behind on carries the Reload (`ranHere`). */
function merge() {
  var server = NT.server.map(function (n) {
    return ranHere(n) ? Object.assign({}, n, { reload: true }) : n;
  });
  NT.items = NT.local.concat(server).sort(function (a, b) { return b.at - a.at; });
  count();
}

/** How many are still to read: the server's count, which is the whole week's and not only the
 *  listed ones (`listing`), less those read or dismissed here that it has not heard of yet, and
 *  the page's own. Until 4 November 2026 a press counted the listed ones again instead, so one
 *  swipe put a bell of 80 down to the unread among the 60 listed. */
function count() {
  var gone = NT.server.filter(function (n) {
    var did = NT.acted[n.id];
    return n.state !== 'read' && (did === 'dismiss' || did === 'read');
  }).length;
  NT.unread = Math.max(0, NT.serverUnread - gone) +
    NT.local.filter(function (n) { return n.state !== 'read'; }).length;
}

/** Whether a notice leads anywhere: a link, a Reload, or the page's own thing to do.
 *  @param {Notice} n */
function leads(n) { return !!(n.link || n.reload || n.run || places(n).length); }

/** Every place a notice leads when it leads to more than one, each a button of its own:
 *  a finished run's own page ("Coding details", or "See how it was done"), Chat, Task and Page, those it has, in that order
 *  (`run_report.destinations`). Petar, 13 October 2026 (fr_677001efaa72): "it should give me
 *  all the buttons ... That way, I can immediately press what I want". [] for a notice that
 *  leads to one place, which keeps its one link. @param {Notice} n */
function places(n) {
  return (n.links || []).filter(function (p) { return !!(p && p.href && p.label); });
}

/** One of those places, gone to in the one press. @param {Notice} n
 *  @param {import('./protocol').NoticeLink} p @param {string} cls */
function placeButton(n, p, cls) {
  var a = goLink(n, p.href, cls);
  a.textContent = p.label;
  a.setAttribute('data-to', p.to || '');
  if (p.title) a.title = p.title;
  return a;
}

/** Somewhere a notice leads, as a link at its address, looking as the button it was. They
 *  were buttons, with no address for a browser to open anywhere else: "the buttons are links
 *  that are not working for wheel click or right click open in new tab" (Petar, 17 October
 *  2026, fr_7407619a2fbc). So a plain press goes there in this tab and dismisses the notice,
 *  as it always did (`follow`), and everything else a link does is the browser's (`linkTo`):
 *  the middle button, Cmd or Ctrl, Open link in new tab, Copy link address, the address in
 *  the status bar. A new tab leaves the notice where it is, so another of its places can be
 *  opened beside it. @param {Notice} n @param {string} href @param {string} cls */
function goLink(n, href, cls) {
  var a = linkTo(el('a', cls), href);
  if (href.indexOf('/files/') === 0) {
    a.setAttribute('download', decodeURIComponent(href.split('/').pop() || ''));
  } else if (href.charAt(0) !== '/' || href.charAt(1) === '/') {
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
  }
  a.addEventListener('click', function (e) { e.stopPropagation(); follow(n, href); });
  // On a computer an address of Rouh's own opens beside this page (`openBeside`): said on the
  // card holding it opens, and to a screen reader, so nobody wonders whether their page goes.
  if (besideFits() && href.charAt(0) === '/' && href.charAt(1) !== '/' && href.indexOf('/files/') !== 0 && !n.reload) {
    a.dataset.about = 'Opens in its own tab, or the tab already showing it. This page stays as it is.';
  }
  return a;
}

/** Where a press on the notice itself goes: the chat or task it came from, or "" for one whose
 *  press is as it always was. @param {Notice} n */
function pressPlace(n) { return n.from && n.from.tap ? n.from.href : ''; }

/** Whether words inside `node` are chosen, to copy. @param {HTMLElement} node */
function chosenIn(node) {
  var sel = window.getSelection();
  return !!(sel && !sel.isCollapsed && (node.contains(sel.anchorNode) || node.contains(sel.focusNode)));
}

/** A press on `node` runs `run`, unless it is on something of its own (`skip`, a selector) or is
 *  a mouse dragged across the words to choose them, or letting go of chosen ones.
 *  @param {HTMLElement} node @param {string} skip @param {(e: MouseEvent) => void} run */
function pressGoes(node, skip, run) {
  var had = false, x = 0, y = 0;
  node.addEventListener('pointerdown', function (e) { had = chosenIn(node); x = e.clientX; y = e.clientY; }, true);
  node.addEventListener('click', function (e) {
    if (e.defaultPrevented || !(e.target instanceof Element) || e.target.closest(skip)) return;
    if (had || chosenIn(node) || Math.hypot(e.clientX - x, e.clientY - y) > MOVE_PX) return;
    run(e);
  });
}

/** What a swipe right, or its button, says it will do: where it leads, or else a Reload.
 *  @param {Notice} n */
function goWord(n) {
  return n.run || n.link ? (n.link_label || 'Open it') : n.reload ? 'Reload' : 'Nothing to open';
}

/** A Reload button, the card's or an opened notice's. A run's notice it is on has been
 *  read by then, so the page that comes back does not drop it in again; the moment's wait is
 *  for that to reach the server before this page goes. @param {Notice} n */
function reloadButton(n) {
  var again = el('button', 'nt-btn nt-btn-go nt-reload', 'Reload');
  again.type = 'button';
  again.title = 'Load the page again, as the build Rouh is serving now';
  again.addEventListener('click', function (e) {
    e.stopPropagation();
    act([n.id], 'read');
    setTimeout(function () { location.reload(); }, 150);
  });
  return again;
}

/** What a notice says in short, as its paragraphs: what is ready, and what is optional under it in one
 *  of its own, never in the same ("should be a separate paragraph", 31 December 2026).
 *  @param {string} text @returns {string[]} */
function shortParts(text) {
  var said = String(text || '');
  var at = said.search(/\n\s*\n+(?=\W{0,4}Optional\W{0,3}:)/i);
  return at > 0 ? [said.slice(0, at), said.slice(at).trim()] : [said];
}

/** The words a notice says, as one paragraph's plain text: the card that shows only its first
 *  lines is no place for markdown's stars and backticks. @param {string} text */
function plain(text) {
  return String(text || '')
    .replace(/```[a-z]*\n?/gi, '')
    .replace(/^\s{0,3}#{1,6}\s+/gm, '')
    .replace(/^(\s*)[-*+]\s+/gm, '$1• ')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\([^)\s]+\)/g, '$1')
    // A table's row of dashes says nothing, and its pipes are the cells' words with a dot between.
    .replace(/^[ \t]*\|?[ \t]*:?-{3,}:?[ \t]*(\|[ \t]*:?-{3,}:?[ \t]*)*\|?[ \t]*$/gm, '')
    .replace(/^[ \t]*\|(.*)\|[ \t]*$/gm, function (_, cells) {
      return cells.split('|').map(function (c) { return c.trim(); }).filter(Boolean).join(' · ');
    })
    // A paragraph's blank line would be one of the three lines, with only the "…" on it.
    .replace(/\n\s*\n+/g, '\n')
    .trim();
}

/* ---------- drawing ---------- */

function draw() {
  var root = $('notices');
  if (!root) return;
  var list = $('ntList');
  bell();
  if (NT.mode === 'stack' && !fresh().length) NT.mode = 'off';
  // The page of every notification is open: a new one shows there, at the top of its list, so
  // it does not drop in over the page's own search and filters as well (`noticespage.js`).
  if (NT.mode === 'stack' && window.RouhNoticesPage && window.RouhNoticesPage.isOpen()) NT.mode = 'off';
  root.setAttribute('data-mode', NT.mode);
  root.hidden = NT.mode === 'off';
  // A notice's strip that has the keyboard keeps it when the list is drawn again, as it is
  // whenever the server answers.
  var had = document.activeElement && document.activeElement.closest('#ntList .nt-side');
  var hadId = had ? (had.closest('.nt-card') || had).getAttribute('data-id') : '';
  $('ntScrim').hidden = NT.mode !== 'list';
  $('ntHead').hidden = NT.mode !== 'list';
  $('ntGrip').hidden = NT.mode !== 'stack';
  list.textContent = '';
  if (NT.mode === 'off') { tellSeen(); return; }
  if (NT.mode === 'stack') drawStack(list);
  else drawList(list);
  var back = hadId ? /** @type {HTMLElement | null} */ (list.querySelector('.nt-card[data-id="' + hadId + '"] .nt-side')) : null;
  if (back) back.focus({ preventScroll: true });
  tellSeen();
}

/** @param {HTMLElement} list */
function drawStack(list) {
  var all = fresh();
  var top = all[0];
  var card = cardFor(top, 'stack');
  list.appendChild(card);
  // The others, as edges under the top card, two at most, the way a phone stacks them.
  var layers = Math.min(all.length - 1, 2);
  for (var i = 1; i <= layers; i++) {
    var layer = el('div', 'nt-layer nt-layer-' + i);
    layer.setAttribute('aria-hidden', 'true');
    list.appendChild(layer);
  }
  $('ntGrip').setAttribute('aria-label', all.length > 1
    ? 'Put these ' + all.length + ' away for later' : 'Put this away for later');
  var more = $('ntMore');
  more.hidden = all.length < 2;
  more.textContent = all.length > 1 ? 'List recent' : '';
  $('ntAll').hidden = false;
}

/** @param {HTMLElement} list */
function drawList(list) {
  $('ntMore').hidden = true;
  $('ntAll').hidden = true;
  tally();
  var got = listed();
  if (!got.recent.length && !got.earlier.length) {
    list.appendChild(el('p', 'nt-empty', 'No notifications.'));
    return;
  }
  if (got.recent.length) {
    list.appendChild(el('h3', 'nt-sec', 'New'));
    got.recent.forEach(function (n) { list.appendChild(cardFor(n, 'list')); });
  }
  if (got.earlier.length) {
    list.appendChild(el('h3', 'nt-sec', 'Earlier'));
    got.earlier.forEach(function (n) { list.appendChild(cardFor(n, 'list')); });
  }
}

/* The line under the column's name: how many are still to read, the number on the bell, and
   when the week holds more of those than the column lists (the newest 60, `LISTED` in
   rouh/notices.py), that the rest are older and not drawn, so the two numbers agree. */
function tally() {
  var line = $('ntTally');
  if (!line) return;
  var n = NT.unread;
  var kept = NT.items.filter(function (x) { return NT.acted[x.id] !== 'dismiss'; });
  var drawn = kept.filter(function (x) { return !isRead(x); }).length;
  var words = n ? n + ' to read' : 'All read';
  if (n > drawn) words += ' \u00b7 newest ' + kept.length + ' shown';
  line.textContent = words;
}

/** One notice. @param {Notice} n @param {'stack' | 'list'} where */
function cardFor(n, where) {
  var opened = where === 'list' && NT.open === n.id;
  var card = el('div', 'nt-card' + (opened ? ' open' : '') + (isRead(n) ? '' : ' unread') + (pressPlace(n) ? ' goes' : ''));
  card.setAttribute('data-id', String(n.id));
  card.setAttribute('role', 'article');
  card.setAttribute('aria-label', n.title);
  if (n.tone) card.setAttribute('data-tone', n.tone);
  // A notice of a Creator-only gene ("says so, with Fix it") is kind its switch: purple there (`rouh/creator_marks.py`).
  if (n.kind) card.setAttribute('data-creator-key', 'switch:' + n.kind);
  if (!NT.shown[n.id]) {
    NT.shown[n.id] = true;
    if (where === 'stack') card.classList.add('arrive');
  }
  // What is behind the card while it is dragged: Dismiss on the right of it as it goes left,
  // where it leads on the left of it as it goes right.
  var leftUnder = el('div', 'nt-under nt-under-go' + (leads(n) ? '' : ' none'), goWord(n));
  var rightUnder = el('div', 'nt-under nt-under-x', 'Dismiss');
  leftUnder.setAttribute('aria-hidden', 'true');
  rightUnder.setAttribute('aria-hidden', 'true');
  card.appendChild(leftUnder);
  card.appendChild(rightUnder);

  var face = el('div', 'nt-face');
  face.appendChild(side(n, where, opened));
  var main = el('div', 'nt-main');
  var top = el('div', 'nt-top');
  top.appendChild(el('span', 'nt-title', n.title));
  var when = el('time', 'nt-when', ago(n.at));
  when.setAttribute('datetime', new Date(n.at * 1000).toISOString());
  when.title = new Date(n.at * 1000).toLocaleString();
  top.appendChild(when);
  main.appendChild(top);
  // Which chat or task it came from, or what of Rouh's own made it (`rouh/notice_from.py`).
  if (n.from) {
    var came = main.appendChild(el('p', 'nt-from', n.from.href ? null : n.from.words));
    if (n.from.href) {
      var there = goLink(n, n.from.href, 'nt-from-go');
      there.textContent = n.from.words;
      came.appendChild(there);
    }
  }
  // Opened, a decision says its question itself, in its own card; anything else says every
  // word of it, drawn as the markdown it is.
  // Its details, when it has them, under the overview (a finished job's one result).
  if ((n.body || n.details) && opened && !n.decision) {
    var whole = el('div', 'nt-body nt-md');
    whole.innerHTML = renderMarkdown(n.details ? (n.body ? n.body + '\n\n---\n\n' : '') + n.details : n.body);
    main.appendChild(whole);
  } else if (n.body && !opened) {
    shortParts(n.body).forEach(function (words) { main.appendChild(el('p', 'nt-body', plain(words))); });
  }
  var meta = el('div', 'nt-meta');
  if (n.reload && !opened) {
    // The one thing to do about it, right on the card, opened or not.
    meta.appendChild(reloadButton(n));
  }
  if (n.run && !opened) {
    // The page's own notice offers its one thing to do on the card, as a Reload is.
    var doIt = el('button', 'nt-btn nt-btn-go nt-reload', goWord(n));
    doIt.type = 'button';
    doIt.addEventListener('click', function (e) { e.stopPropagation(); follow(n); });
    meta.appendChild(doIt);
    if (n.also) meta.appendChild(alsoButton(n, 'nt-btn nt-reload'));
  }
  var many = places(n);
  if (many.length && !opened) {
    // Every place it leads, side by side, so the one wanted is a press away, folded or not.
    var row = el('div', 'nt-places');
    many.forEach(function (p) { row.appendChild(placeButton(n, p, 'nt-place')); });
    meta.appendChild(row);
  } else if (n.link && !opened) {
    // Where it leads, gone to in the one press, folded or not. It was only a label once, so a
    // press on it was a press on the card and unfolded it instead: "If I press open the chat,
    // it doesn't open the chat it unfolds the full notification" (Petar, 12 October 2026,
    // fr_60dc3a8423c6). Unfolding is the rest of the card's.
    var go = goLink(n, n.link, 'nt-go');
    go.innerHTML = '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2"' +
      ' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17L17 7M9 7h8v8"/></svg>';
    go.appendChild(document.createTextNode(goWord(n)));
    meta.appendChild(go);
  }
  if (n.phone === 'sent') meta.appendChild(el('span', 'nt-phone', 'Sent to your phone'));
  if (meta.childNodes.length) main.appendChild(meta);
  // What went wrong, for whoever helps: folded under Details, with Copy for help (item 15 of 197-09).
  if (n.tone === 'error') main.appendChild(errorFold(n.title, n.body, n.tech || '', 'nt:' + n.id));
  if (opened) main.appendChild(opening(n));
  face.appendChild(main);
  card.appendChild(face);

  var x = el('button', 'nt-x');
  x.type = 'button';
  x.setAttribute('aria-label', 'Dismiss ' + n.title);
  x.innerHTML = '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.2"' +
    ' stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  x.addEventListener('click', function (e) {
    e.stopPropagation();
    fling(card, -1, function () { dismiss(n); });
  });
  card.appendChild(x);

  swipeable(card, n, where);
  return card;
}

/** The strip down a notice's left, its icon and a double chevron under it: the one place
 *  a press opens or closes it. In the stack it opens the column with this one open. The
 *  chevron is doubled because it opens and closes, which a single one elsewhere does not
 *  say: "In notifications there should be two chevrons when we talk about expanding and
 *  contracting, not just one" (Petar, 15 October 2026, fr_cdbfa478483f).
 *  @param {Notice} n @param {'stack' | 'list'} where @param {boolean} opened */
function side(n, where, opened) {
  var b = el('button', 'nt-side');
  b.type = 'button';
  b.setAttribute('aria-expanded', String(opened));
  b.setAttribute('aria-label', (opened ? 'Show less of ' : 'Show all of ') + n.title);
  b.title = opened ? 'Show less' : 'Show all of it';
  b.appendChild(icon(n.kind || n.tone || ''));
  var chev = el('span', 'nt-chev');
  chev.setAttribute('aria-hidden', 'true');
  chev.innerHTML = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor"' +
    ' stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 6.5l5 5 5-5M7 12.5l5 5 5-5"/></svg>';
  b.appendChild(chev);
  b.addEventListener('click', function (e) {
    e.stopPropagation();
    if (where === 'stack') openList(n.id);
    else tap(n, where);
  });
  b.addEventListener('keydown', function (e) {
    if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); dismiss(n); }
  });
  return b;
}

/** What an opened notice says under its words: the decision it asks, and its buttons.
 * @param {Notice} n */
function opening(n) {
  var box = el('div', 'nt-open');
  if (n.decision) {
    // The decision's own card has its answers, Later, Dismiss and the way to its context:
    // a second row of buttons beside them would be two of everything.
    box.appendChild(decisionIn(n.decision));
    // A link in it goes somewhere, which is the notice used (`used`). Caught on the way down,
    // before the link's own press takes the column away.
    box.addEventListener('click', function (e) {
      if (e.target instanceof Element && e.target.closest('a[href]')) used(n);
    }, true);
    box.addEventListener('click', function (e) { e.stopPropagation(); });
    box.addEventListener('pointerdown', function (e) { e.stopPropagation(); });
    return box;
  }
  var row = el('div', 'nt-do');
  if (n.reload) row.appendChild(reloadButton(n));
  var many = places(n);
  if (many.length) {
    // Every place it leads, each as quiet as the next: none of them is the one it is for.
    many.forEach(function (p) { row.appendChild(placeButton(n, p, 'nt-btn')); });
  } else if (n.link || n.run) {
    // Beside a Reload, where it leads is the quieter of the two. The page's own thing to do
    // goes nowhere, so it stays a button.
    var goCls = 'nt-btn' + (n.reload ? '' : ' nt-btn-go');
    var go;
    if (n.link) {
      go = goLink(n, n.link, goCls);
      go.textContent = goWord(n);
    } else {
      go = el('button', goCls, goWord(n));
      go.type = 'button';
      go.dataset.help = 's6-notice-do';
      go.addEventListener('click', function (e) { e.stopPropagation(); follow(n); });
    }
    row.appendChild(go);
    if (n.run && n.also) row.appendChild(alsoButton(n, 'nt-btn'));
  }
  // Apart from a row of places, at its far end, so it is not read as one more of them.
  var x = el('button', 'nt-btn' + (many.length ? ' nt-btn-end' : ''), 'Dismiss');
  x.type = 'button';
  x.dataset.help = 's6-notice-dismiss-word';
  x.addEventListener('click', function (e) { e.stopPropagation(); dismiss(n); });
  row.appendChild(x);
  box.appendChild(row);
  // A press inside it is its own and never closes it.
  box.addEventListener('click', function (e) { e.stopPropagation(); });
  box.addEventListener('pointerdown', function (e) { e.stopPropagation(); });
  return box;
}

/** The decision a notice asks, drawn the one way decisions are drawn (`decision.js`).
 * @param {number} id */
function decisionIn(id) {
  var mount = el('div', 'nt-decision');
  var had = NT.cards['d' + id];
  if (had && had.node) { mount.appendChild(had.node); return mount; }
  mount.appendChild(el('p', 'nt-wait', 'Loading the question…'));
  fetch('/api/decisions/' + id, { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (j) {
      mount.textContent = '';
      if (!j || !j.decision || !window.RouhDecision) {
        mount.appendChild(el('p', 'nt-wait', 'That question is not there any more.'));
        return;
      }
      if (!NT.host) {
        NT.host = window.RouhDecision.fetchHost({
          go: function (href) { closeList(); if (!openBeside(href)) goToAddress(href); }
        });
      }
      var node = window.RouhDecision.card(j.decision, NT.host, { place: 'context' });
      NT.cards['d' + id] = { node: node };
      mount.appendChild(node);
    })
    .catch(function () {
      mount.textContent = '';
      mount.appendChild(el('p', 'nt-wait', 'The question could not be loaded.'));
    });
  return mount;
}

/* ---------- what a person does with one ---------- */

/** The strip's press, or in the stack a press anywhere on a card that has no chat or task to go to.
 *  @param {Notice} n @param {'stack' | 'list'} where */
function tap(n, where) {
  if (where === 'stack') {
    // One alone opens in the column, all of it; a stack opens into the column.
    openList(fresh().length === 1 ? n.id : 0);
    return;
  }
  NT.open = NT.open === n.id ? 0 : n.id;
  // One that waited under the bell because it says there is nothing to do, now read (`rouh/first_settled.py`,
  // quiet_no_action): the page's own test of its words, the server's (`nothing_asked`).
  if (NT.open && n.state === 'later' && settledNothingAsked(n) && window.RouhSettled) {
    window.RouhSettled.used('quiet_no_action', 'read', n.title);
  }
  if (NT.open && n.state !== 'read') act([n.id], 'read');
  draw();
  var again = document.querySelector('#ntList .nt-card[data-id="' + n.id + '"]');
  if (again && again.scrollIntoView) again.scrollIntoView({ block: 'nearest' });
}

/* ---------- night 80, piece A (`rouh/first_settled.py`) ---------- */

/** quiet_no_action: whether a notice's last sentence says there is nothing to do, as the server tests it.
 *  @param {Notice} n */
function settledNothingAsked(n) {
  var text = ((n.title || '') + '. ' + (n.body || '')).replace(/\s+/g, ' ').replace(/[ .]+$/, '');
  var parts = text.split(/(?<=[.!?])\s+/);
  var last = (parts[parts.length - 1] || '').trim();
  return /^(?:nothing (?:for you )?to do(?! with)\b|no action (?:is )?needed\b)/i.test(last);
}

/** notice_here: the chat this screen shows now, or "": the chat's own address, or on a desk the chat column
 *  beside a page (`?chat=`). Nothing while the tab is not in front of the person. */
function settledChatShown() {
  // The Chats list stands where the chat would be: no chat is on the screen then.
  if (document.hidden || document.documentElement.classList.contains('chats-list')) return '';
  var col = $('chatCol'), app = $('app');
  if (!col || !col.offsetWidth) return '';
  // On a phone the chat and the page take turns: only the chat's turn shows it.
  if (app && app.getAttribute('data-pane') === 'canvas' && window.innerWidth < 900) return '';
  var m = /^\/chat\/([^/?#]+)/.exec(location.pathname);
  if (m) return decodeURIComponent(m[1]);
  return new URLSearchParams(location.search).get('chat') || '';
}

/** The chat a notice leads to and nowhere else, or "". @param {Notice} n */
function settledOnlyChat(n) {
  if (n.decision || n.reload || n.run || n.also) return '';
  var hrefs = places(n).map(function (p) { return p.href; });
  if (n.link) hrefs.push(n.link);
  if (!hrefs.length) return '';
  var ids = hrefs.map(function (h) {
    var m = /^\/chat\/([^/?#]+)/.exec(String(h));
    return m ? decodeURIComponent(m[1]) : '';
  });
  return ids.every(function (id) { return id && id === ids[0]; }) ? ids[0] : '';
}

/** The chat a job's result is in, or "": the job's notice leads there, whatever other places it offers.
 *  @param {Notice} n */
function resultOf(n) {
  var m = n.kind === 'job' && !n.decision ? /^\/chat\/([^/?#]+)/.exec(String(n.link || '')) : null;
  return m ? decodeURIComponent(m[1]) : '';
}

/** How long after the last touch, key or movement somebody is still taken to be at the screen. A chat left
 *  open on a desk nobody sits at must not keep a result off the phone. */
var ATTENDS_FOR = 120000;
var touchedAt = Date.now();
/** How long after a notice dropped in a touch means that the person was there for it, and is not the
 *  end of the movement they were in the middle of. */
var STAYED_AFTER = 1500;

/** Where the pointer was last. A browser says it moved when only the page under it did, so a pointer
 *  resting on an empty desk would be somebody at it: a move is one that got somewhere else. */
var pointerAt = '';

/** @param {PointerEvent} e */
function stillThere(e) {
  var at = e.screenX + ',' + e.screenY;
  var still = !pointerAt || pointerAt === at;
  pointerAt = at;
  return still;
}

function touched() {
  var was = attending();
  touchedAt = Date.now();
  // Back at the screen: what dropped in while nobody was at it is in front of them now.
  if (!was) tellSeen();
  stayedHere();
}
['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchmove'].forEach(function (what) {
  window.addEventListener(what, function (e) {
    if (what === 'pointermove' && stillThere(/** @type {PointerEvent} */ (e))) return;
    touched();
  }, { passive: true, capture: true });
});
// A hand in a page of the canvas never reaches this window: that page says so (`keys_script`).
window.addEventListener('message', function (e) {
  if (e.data && e.data.type === 'rouh-page-here' && e.source !== window) touched();
});

/** The person did something here after a notice dropped in, so they were at the screen for it and the
 *  phone need not say it as well. */
function stayedHere() {
  if (!NT.seenIds.length || Date.now() - NT.seenAt < STAYED_AFTER) return;
  var ids = NT.seenIds;
  NT.seenIds = [];
  act(ids, 'stayed');
}

/** Whether the person is at this screen now. */
function attending() {
  // A phone's page is the whole screen, and the app's own window does not always say that it has the focus.
  var here = document.visibilityState === 'visible' &&
    (document.hasFocus() || window.matchMedia('(pointer: coarse)').matches);
  return here && Date.now() - touchedAt < ATTENDS_FOR;
}

/** A new notice that only leads to the chat on the screen does not drop in over it: the chat shows what it
 *  says as it happens, so it is read where it is (problems 27737 and 27733, "'Open the chat' points to the
 *  chat I am already looking at"). Marked read, so it is not sent to the phone either. */
function settledSpare() {
  var here = attending() ? settledChatShown() : '';
  if (!here) return;
  // A job's result in the chat being read is already in front of the person, wherever else it leads.
  var results = fresh().filter(function (n) { return n.id >= 0 && !NT.shown[n.id] && resultOf(n) === here; });
  if (results.length) act(results.map(function (n) { return n.id; }), 'read');
  if (!window.RouhSettled || !window.RouhSettled.on('notice_here')) return;
  var spare = fresh().filter(function (n) { return n.id >= 0 && !NT.shown[n.id] && settledOnlyChat(n) === here; });
  if (!spare.length) return;
  act(spare.map(function (n) { return n.id; }), 'read');
  window.RouhSettled.used('notice_here', 'spared', spare[0].title);
}

/** @param {Notice} n */
function dismiss(n) {
  act([n.id], 'dismiss');
  if (NT.open === n.id) NT.open = 0;
  if (NT.mode !== 'list') NT.mode = fresh().length ? 'stack' : 'off';
  draw();
}

/** Gone to where it leads, so it is done with: dismissed, here and on every other screen of
 *  the person's. Drawn again a moment later rather than now, because the link that was pressed
 *  has to still be on the page for the browser to follow it. @param {Notice} n */
function used(n) {
  act([n.id], 'dismiss');
  if (NT.open === n.id) NT.open = 0;
  setTimeout(function () {
    if (NT.mode !== 'list') NT.mode = fresh().length ? 'stack' : 'off';
    draw();
  }, 0);
}

/** Where it leads, if it leads anywhere, and it is dismissed on the way (`used`). False when
 *  it leads nowhere. `href` is one of its places (`places`), pressed; without it, its link.
 *  @param {Notice} n @param {string} [href] */
function follow(n, href) {
  var link = href || n.link;
  if (n.reload && !link) { location.reload(); return true; }
  if (!link && !n.run) return false;
  act([n.id], 'dismiss');
  NT.mode = 'off';
  NT.open = 0;
  NT.cut = 0;
  // Whatever else was new was in sight while this was chosen.
  act(fresh().map(function (f) { return f.id; }), 'later');
  draw();
  if (n.run && !href) { n.run(); return true; }
  return go(link, n, true);
}

/** Whether a press on a pop-up may leave this tab as it is and go somewhere else: on a computer,
 *  yes; on a phone, or Rouh added to a home screen, there is one window, and it goes there. */
function besideFits() {
  var m = function (q) { return !!(window.matchMedia && window.matchMedia(q).matches); };
  return !m('(display-mode: standalone)') && !m('(pointer: coarse)');
}

/** Rouh's own address `link`, opened without taking this tab: "I want to click that link, but I
 *  don't want to overwrite my page. but I have this chat opened somewhere in the chrome. in some of
 *  my groups. can chrome switch to that tab if it is still opened? and if not can it open it in a
 *  new tab" (Petar, 8 December 2026). A page cannot bring another tab to the front; Rouh in Your
 *  Browser can, and on this Rouh's own pages it marks `<html data-rouh-browser>` and takes the
 *  address (rouh-land/rouh-browser, `src/rouhpage.js`, 0.1.2 and later): it switches to a tab already
 *  showing it, in any window or tab group, or opens it in a new tab beside this one. Without the
 *  extension, or with no answer from it, the address opens in a new tab. False when it is not for
 *  here (a phone, or this tab already shows it), and the caller goes there in this tab.
 *  @param {string} link */
function openBeside(link) {
  if (!besideFits()) return false;
  var url;
  try { url = new URL(link, location.href); } catch (err) { return false; }
  if (url.origin !== location.origin) return false;
  var here = function (u) { return (u.pathname.replace(/\/+$/, '') || '/') + u.search; };
  if (here(url) === here(location)) return false;
  var newTab = function () { window.open(url.href, '_blank'); };
  if (!document.documentElement.hasAttribute('data-rouh-browser')) { newTab(); return true; }
  var id = 'o' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  var settled = false;
  /** @param {boolean} ok */
  var end = function (ok) {
    if (settled) return;
    settled = true;
    window.removeEventListener('message', heard);
    clearTimeout(wait);
    // Still inside the press's few seconds, so the browser lets the new tab open.
    if (!ok) newTab();
  };
  /** @param {MessageEvent} e */
  var heard = function (e) {
    var m = e.data;
    if (e.source === window && m && m.source === 'rouh-browser' && m.id === id) end(!!m.ok);
  };
  window.addEventListener('message', heard);
  var wait = setTimeout(function () { end(false); }, 1500);
  window.postMessage({ source: 'rouh-page', op: 'open', id: id, url: url.href }, location.origin);
  return true;
}

/** Going to where a notice leads, the one way for the column and the page (`RouhNoticesKit`).
 *  From a pop-up (`beside`) an address of Rouh's own opens beside this tab (`openBeside`).
 *  @param {string} link @param {{reload?: boolean}} n @param {boolean} [beside] */
function go(link, n, beside) {
  if (link.indexOf('/files/') === 0) {
    // A file of a task's by the signed link Rouh drew for it (`rouh/filelinks.py`), such as a
    // page made into a PDF (`rouh/page_pdf.py`): saved, never opened as a place in Rouh.
    var save = document.createElement('a');
    save.href = link;
    save.setAttribute('download', decodeURIComponent(link.split('/').pop() || ''));
    document.body.appendChild(save);
    save.click();
    save.remove();
    return true;
  }
  if (/^\/mail\/renewal\//.test(link)) {
    // A renewal's Open the email (`/mail/renewal/<key>`, rouh/renewal_notice.py) says it was used
    // and sends on to the email in Gmail: in a tab of its own, as every link out of Rouh opens.
    window.open(link, '_blank', 'noopener');
    return true;
  }
  if (link.charAt(0) === '/' && link.charAt(1) !== '/') {
    if (beside && !n.reload && !/[?&]costs=1(&|#|$)/.test(link) && openBeside(link)) return true;
    // The pages the server draws by itself (a case's trace, its files) are followed as plain
    // links, as `decision.js` does: Rouh's page has no place of its own for them. A case itself,
    // `/mail/case/<key>`, is Rouh's own since 15 October 2026. And a page behind a deploy goes
    // there as a whole new load, which is its Reload on the way.
    // So is a bounce's Open (`/mail/not-arrived/<key>`, rouh/not_arrived.py), which says it was
    // used and sends the page on to the chat the email went from. So are an away reply's Open
    // (`/mail/away-after/<key>`, rouh/away_after.py) and Add it to their contact on a new number
    // in a signature (`/mail/new-number/<key>`, rouh/new_number.py), which adds it and comes back,
    // and the same on a contact's new address (`/mail/new-address/<key>`, rouh/new_address.py)
    // and new company (`/mail/new-company/<key>`, rouh/new_company.py), and an address they told
    // you (`/mail/told-address/<key>`, rouh/told_address.py), and a new job title in a signature
    // (`/mail/new-title/<key>`, rouh/new_title.py), and a new postal address in a signature
    // (`/mail/new-address-sig/<key>`, rouh/sig_address.py), and Put it on my calendar on an
    // invitation sent to Rouh only (`/mail/rouh-invited/<key>`, rouh/rouh_invited.py), and Let them in
    // on a request for access to a file in Rouh's Drive (`/mail/access-asked/<key>`, rouh/access_asked.py),
    // and Open the comment and Say Rouh has seen it on a comment asking Rouh (`/mail/comment-asks/<key>`,
    // rouh/comment_asks.py).
    // Since 26 November 2026 that is every address under `/mail/` but a case and the approvals,
    // which are Rouh's own: the payment that failed, the bank details that changed and the
    // document to sign (`/mail/payment-failed/`, `/mail/bank-changed/`, `/mail/sign-request/`)
    // were missing from the list, so a press on them went nowhere.
    if (/^\/mail\/(case\/[^/?#]+\/.|not-arrived\/|away-after\/|new-number\/|new-address\/|new-company\/|told-address\/|new-title\/|new-address-sig\/|rouh-invited\/|access-asked\/|comment-asks\/)/.test(link) ||
        (/^\/mail\//.test(link) && !/^\/mail\/(case\/[^/?#]+\/?([?#]|$)|approvals\b)/.test(link)) || n.reload) location.assign(link);
    else {
      // On a phone the bell is inside the navigation's drawer, which goes with the press like
      // after any other link followed from it, or it stays over the place just opened.
      sidebarDone();
      // What the models cost is a screen in the orb, not an address: the spending limit's notices
      // open it there (`rouh/spending_limit.py`, `wireOrbUsage`).
      if (/[?&]costs=1(&|#|$)/.test(link)) window.dispatchEvent(new Event('rouh:costs'));
      // An address of Rouh's that the page has no place for is the server's to answer, as a
      // whole page: a press is never one that goes nowhere.
      else if (!goToAddress(link)) location.assign(link);
    }
  } else {
    window.open(link, '_blank', 'noopener,noreferrer');
  }
  return true;
}

/** Push the stack away: every new one waits under the bell. */
function putAway() {
  act(fresh().map(function (n) { return n.id; }), 'later');
  NT.mode = 'off';
  draw();
}

/** @param {number} openId */
function openList(openId) {
  NT.mode = 'list';
  NT.open = openId || 0;
  NT.cut = Date.now() / 1000 - NEW_FOR;
  if (NT.open) {
    var n = NT.items.find(function (i) { return i.id === NT.open; });
    if (n && n.state !== 'read') act([n.id], 'read');
  }
  draw();
  var root = $('notices');
  root.classList.remove('listing');
  void root.offsetWidth;
  root.classList.add('listing');
  var first = /** @type {HTMLElement | null} */ (document.querySelector('#ntList .nt-side'));
  if (first) first.focus({ preventScroll: true });
}

/** Close the column. What was new in it was in sight, so it is put away rather than
 *  dropped in again. */
function closeList() {
  if (NT.mode !== 'list') return;
  act(fresh().map(function (n) { return n.id; }), 'later');
  NT.mode = 'off';
  NT.open = 0;
  NT.cut = 0;
  draw();
}

/** Tell the server which new ones the person is at the screen for: every one of the stack, whose
 *  cards under the top one show as its edges, and with the page of every notification open the ones
 *  at the top of its list. A page open on a desk nobody sits at has shown them to nobody. */
function tellSeen() {
  if (document.visibilityState !== 'visible' || !attending()) return;
  if (NT.mode === 'off' && !(window.RouhNoticesPage && window.RouhNoticesPage.isOpen())) return;
  var ids = [];
  fresh().forEach(function (n) {
    if (!NT.seen[n.id]) { NT.seen[n.id] = true; if (n.id >= 0) ids.push(n.id); }
  });
  if (!ids.length) return;
  act(ids, 'seen');
  NT.seenIds = NT.seenIds.concat(ids);
  NT.seenAt = Date.now();
}

/* ---------- swiping ---------- */

/** Send a card off the screen one way, then do what that way means.
 * @param {HTMLElement} card @param {number} dir -1 left, 1 right, 0 up @param {() => void} then */
function fling(card, dir, then) {
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduce) { then(); return; }
  card.classList.add('flung');
  card.style.transform = dir ? 'translateX(' + (dir * 120) + '%)' : 'translateY(-140%)';
  card.style.opacity = '0';
  setTimeout(then, 170);
}

/** @param {HTMLElement} card @param {Notice} n @param {'stack' | 'list'} where */
function swipeable(card, n, where) {
  var face = /** @type {HTMLElement} */ (card.querySelector('.nt-face'));
  /** @type {{x: number, y: number, t: number, id: number, axis: string, dx: number, dy: number} | null} */
  var drag = null;
  // A swipe that ends over the card is a swipe, never a press on it or on its link as well.
  var swiped = false;
  card.addEventListener('click', function (e) {
    if (!swiped) return;
    swiped = false;
    e.preventDefault();
    e.stopPropagation();
  }, true);
  if (pressPlace(n)) {
    pressGoes(card, 'button, a, summary, .nt-open, .err-tech, .nt-md', function () { follow(n, pressPlace(n)); });
  }
  card.addEventListener('pointerdown', function (e) {
    swiped = false;
    if (e.button || (e.target instanceof Element && e.target.closest('button, a:not(.nt-from-go), .nt-open, .err-tech'))) return;
    // In the column a mouse dragged across the words is choosing them to copy.
    if (where === 'list' && e.pointerType === 'mouse' && e.target instanceof Element &&
        e.target.closest('.nt-title, .nt-body')) return;
    drag = { x: e.clientX, y: e.clientY, t: performance.now(), id: e.pointerId, axis: '', dx: 0, dy: 0 };
  });
  card.addEventListener('pointermove', function (e) {
    if (!drag || e.pointerId !== drag.id) return;
    var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.axis) {
      if (Math.abs(dx) < MOVE_PX && Math.abs(dy) < MOVE_PX) return;
      if (Math.abs(dx) > Math.abs(dy)) drag.axis = 'x';
      else if (where === 'stack' && dy < 0) drag.axis = 'y';
      else { drag = null; return; }      // a scroll of the column, the browser's
      try { card.setPointerCapture(e.pointerId); } catch (err) {}
      swiped = true;
      card.classList.add('dragging');
    }
    drag.dx = dx; drag.dy = dy;
    if (drag.axis === 'x') {
      // Right with nowhere to go gives a little and no more.
      var shown = dx > 0 && !leads(n) ? dx * 0.25 : dx;
      face.style.transform = 'translateX(' + shown + 'px)';
      card.setAttribute('data-pull', dx < 0 ? 'left' : 'right');
      card.classList.toggle('past', Math.abs(dx) >= SWIPE_PX && (dx < 0 || leads(n)));
    } else {
      $('notices').style.setProperty('--nt-lift', Math.min(0, dy) + 'px');
    }
    e.preventDefault();
  });
  function end(/** @type {PointerEvent} */ e, cancelled) {
    if (!drag || e.pointerId !== drag.id) return;
    var d = drag;
    drag = null;
    card.classList.remove('dragging', 'past');
    card.removeAttribute('data-pull');
    var speed = (d.axis === 'x' ? Math.abs(d.dx) : -d.dy) / Math.max(1, performance.now() - d.t);
    if (!d.axis) {
      // One that came from a chat or task goes there, by the click that follows (`pressGoes`).
      // Of the others only the top card of the stack opens from a press anywhere on it; in the
      // column the words are left to be chosen and copied, and the strip opens it (`side`).
      if (!cancelled && where === 'stack' && !pressPlace(n)) tap(n, where);
      return;
    }
    if (d.axis === 'y') {
      $('notices').style.removeProperty('--nt-lift');
      if (!cancelled && (-d.dy >= UP_PX || speed >= SWIPE_SPEED)) {
        fling(/** @type {HTMLElement} */ ($('ntPanel')), 0, function () {
          $('ntPanel').removeAttribute('style');
          putAway();
        });
      }
      return;
    }
    var far = Math.abs(d.dx) >= SWIPE_PX || (speed >= SWIPE_SPEED && Math.abs(d.dx) > 30);
    if (!cancelled && far && d.dx < 0) {
      fling(card, -1, function () { dismiss(n); });
      return;
    }
    if (!cancelled && far && d.dx > 0 && leads(n)) {
      fling(card, 1, function () { follow(n); });
      return;
    }
    face.style.transform = '';
  }
  card.addEventListener('pointerup', function (e) { end(e, false); });
  card.addEventListener('pointercancel', function (e) { end(e, true); });
  // A drag is the card's, not the browser's: no text is picked up and carried off.
  card.addEventListener('dragstart', function (e) { e.preventDefault(); });
}

/* ---------- the bell ---------- */

function bell() {
  var b = $('noticeBell'), count = $('noticeCount');
  if (!b || !count) return;
  var n = NT.unread;
  count.hidden = !n;
  count.textContent = n > 99 ? '99+' : String(n);
  var words = n ? n + ' notification' + (n === 1 ? '' : 's') + ' to read' : 'Notifications';
  b.title = words;
  b.setAttribute('aria-label', words);
  b.classList.toggle('has', !!n);
  // With the sidebar folded away its button carries the dot, and on a phone, where the
  // orb's circle is the menu button, the circle does: for something to read, and for any red
  // dot in the menu (`#sbNav[data-lit]`, from `dotsRoll` in app/navgroups.js), so the red on
  // the button that opens the menu always leads to a red box or row inside it (Petar,
  // 15 December 2026: red dots are breadcrumbs).
  var nav = $('sbNav'), lit = !!n || !!(nav && nav.hasAttribute('data-lit'));
  var fold = $('sidebarToggle');
  if (fold) fold.classList.toggle('nt-dot', lit);
  orbDot(n, lit);
}
document.addEventListener('rouh:navdots', function () { bell(); });

/* The dot beside the orb's circle on a phone. The circle's own box clips to a circle and
   the orb's rings are drawn over it, so the dot is a badge of its own just off the circle's
   upper right, but it lives in the orb's own layer (#orbLayer) and is placed from the
   circle's own place in that layer, never from the window. Whatever moves the layer (an
   iPhone's keyboard sliding the page, a scroll) moves the two together, and whatever moves
   the circle (`orbSet` in app/orb.js rewrites the box's style) moves the dot with it.
   Petar, 10 December 2026, on an iPhone: "that red dot is still floating independently.
   Maybe it should be in the same div?" Fixed to the window and measured there, it was
   left in the middle of the list when the circle went back above the text box. Only on the
   circle: grown into the navigation's row, or opened over the screen, it says nothing. */
/** @type {HTMLElement | null} */
var ORB_DOT = null;

/** @param {number} n how many are still to read @param {boolean} [lit] a red dot anywhere in the menu */
function orbDot(n, lit) {
  var on = n > 0 || !!lit;
  var box = $('orbBox');
  if (!ORB_DOT) {
    ORB_DOT = el('span', 'nt-orb-dot');
    ORB_DOT.setAttribute('aria-hidden', 'true');
    ORB_DOT.hidden = true;
    ($('orbLayer') || document.body).appendChild(ORB_DOT);
    if (box && window.MutationObserver) {
      new MutationObserver(orbDotPlace).observe(box, { attributes: true, attributeFilter: ['style', 'class'] });
    }
    window.addEventListener('resize', orbDotPlace);
  }
  var was = ORB_DOT.getAttribute('data-count') + (ORB_DOT.getAttribute('data-on') || '');
  ORB_DOT.setAttribute('data-on', on ? '1' : '');
  // The dot has no words, so the circle's own name says it to a screen reader
  // (`orbOpenSays` in app/orb.js): "Open menu, 1 notification to read".
  ORB_DOT.setAttribute('data-count', String(n || 0));
  orbDotPlace();
  if (was !== String(n || 0) + (on ? '1' : '')) document.dispatchEvent(new CustomEvent('rouh:orbdot'));
}

function orbDotPlace() {
  var dot = ORB_DOT, box = $('orbBox'), circle = $('orbOpen');
  if (!dot) return;
  // The circle, and not the row it grows into: 66 across since 10 October 2026, when it
  // outgrew the 64 this used to allow, and the dot stopped showing at all.
  var w = box ? box.offsetWidth : 0;
  var shown = !!(dot.getAttribute('data-on') && box && w && w <= 80 &&
    circle && !circle.hidden && !box.classList.contains('moving') &&
    window.matchMedia('(max-width: 640px)').matches);
  dot.hidden = !shown;
  if (!shown || !box) return;
  // In the layer's own terms, the same ones the box is set in.
  dot.style.left = Math.round(box.offsetLeft + w - 10) + 'px';
  dot.style.top = Math.round(box.offsetTop - 1) + 'px';
}

/* ---------- what the page itself has to say ----------
 *
 * Everything the page tells the person by itself - a press that could not be
 * done, a message that was not sent, a move that landed, a reminder Rouh put
 * on Clockwork - is a notice here, the same card as the server's, of this
 * tab's alone and never sent anywhere. Until 11 October 2026 each was a bar of
 * its own at the top right (`banner`, in app/banners.js), which on a phone sat
 * across the top of the chat. Petar, on that bar (fr_f212c0ce02f6): "Anything
 * that uses that old system should be converted to our new notification system
 * and this old mechanic should be deleted."
 *
 * `tone` is how much it matters and picks its mark. One with something to do
 * about it (`action`, `{ label, run }`, or `link`, `{ label, url }`: a page of Rouh's own or
 * another site's, in a tab of its own) offers it on the card, and swiped right
 * does it; it stays new until it is done, dismissed or put away, as does an
 * error that is not over (`lasting`). Anything else has been said once it has
 * been in sight for `for` milliseconds (nine seconds unless it says), and then
 * leaves the stack, read, for the column under the bell - but not while the
 * pointer or the keyboard is on it.
 */

/** The page's own notices are numbered down from here. */
var SAID = { next: -1, keep: 30 };

/** The page's own notice's second thing to do (`also`), beside its first: done, the notice is read.
 *  @param {Notice} n @param {string} cls */
function alsoButton(n, cls) {
  var b = el('button', cls, n.also ? n.also.label : '');
  b.type = 'button';
  b.dataset.help = 's6-notice-also';
  b.addEventListener('click', function (e) {
    e.stopPropagation();
    var also = n.also;
    unsay(n.id);
    if (also) also.run();
  });
  return b;
}

/**
 * @param {string} words
 * @param {{ tone?: Tone, kind?: string, body?: string, lasting?: boolean, for?: number, now?: boolean,
 *           action?: { label: string, run: () => void } | null,
 *           also?: { label: string, run: () => void } | null,
 *           link?: { label: string, url: string } | null, details?: string,
 *           tech?: string | Record<string, any> | null }} [how]
 * @returns {{ id: number, remove: () => void }}
 */
function notify(words, how) {
  how = how || {};
  var tone = how.tone || 'info';
  // A notice that is not an error may wait while the person is pressing (`rouh/first_easy.py`, tip_wait).
  // `now`: the answer to the press just made, said at once rather than held (trial 1581).
  if (tone !== 'error' && !how.now && ON_HOLD.hold) {
    var held = ON_HOLD.hold(words, how);
    if (held) return held;
  }
  var title = String(words || '').trim() || (tone === 'error' ? 'Something failed.' : '');
  // An error with nothing to press may be offered one, such as Fix it (`rouh/build_faster.py`,
  // error_fix): it still goes by itself, as an error with no button does.
  if (tone === 'error' && !how.action && !how.link && ON_ERROR.offer) {
    var offer = ON_ERROR.offer(title, String(how.body || ''));
    if (offer) how = Object.assign({}, how, { action: offer, for: how.for || 12000 });
  }
  // An error in a machine's words said in plain ones, and its exact words kept under Details, for whoever
  // helps, with what the server said of it and the request that failed (item 15 of 197-09; the gene
  // `plain_errors`, `rouh/first_fond.py`, still hears each one it says).
  var tech = '';
  if (tone === 'error') {
    var raw = title + (how.body ? ' ' + String(how.body) : '');
    var plain = (ON_WORDS.plain || plainError)(title, String(how.body || ''));
    if (plain) {
      how = Object.assign({}, how, { body: plain.body });
      title = plain.title;
    }
    tech = techLines(how.tech);
    if (!tech && plain) tech = 'What it said: ' + raw.replace(/\s+/g, ' ').slice(0, 600);
    tech = [tech, recentFailure()].filter(Boolean).join('\n');
  }
  var body = how.body || '';
  // A notice is a title over its words, so more than a sentence is the first one over the
  // rest, rather than every word of it in bold.
  var cut = body ? null : /^(.{12,}?[.!?])\s+(\S[\s\S]*)$/.exec(title);
  if (cut && title.length > 64) { title = cut[1]; body = cut[2]; }
  // The same thing said again is the one notice, brought back to the top.
  NT.local = NT.local.filter(function (o) {
    return !(o.title === title && o.body === body && o.tone === tone && o.state !== 'read');
  });
  /** @type {Notice} */
  var n = {
    id: SAID.next--, kind: how.kind || tone, title: title, body: body,
    link: !how.action && how.link ? String(how.link.url || '') : '',
    link_label: how.action ? how.action.label : how.link ? String(how.link.label || '') : '',
    decision: null, state: 'new', phone: '',
    at: Date.now() / 1000, phoned_at: null, tone: tone
  };
  if (how.action) n.run = how.action.run;
  if (how.action && how.also) n.also = { label: String(how.also.label || ''), run: how.also.run };
  // Everything under its overview, shown once the card is opened (a slow screen's call and timings).
  if (how.details) n.details = String(how.details);
  if (tech) n.tech = tech;
  NT.local.unshift(n);
  // Told of every notice the page says itself, such as for a run's brief (`rouh/build_brisk.py`, brief_notices).
  if (ON_SAID.hear) { try { ON_SAID.hear(title, body, tone); } catch (err) { /* never in the notice's way */ } }
  // Only this tab's last few are kept: the oldest that have been read go first.
  var extra = NT.local.length - SAID.keep;
  for (var i = NT.local.length - 1; i >= 0 && extra > 0; i--) {
    if (NT.local[i].state === 'read') { NT.local.splice(i, 1); extra--; }
  }
  merge();
  if (NT.mode !== 'list') NT.mode = 'stack';
  draw();
  if (!how.lasting && (!(how.action || how.link) || how.for)) said(n, how.for || 9000);
  return { id: n.id, remove: function () { unsay(n.id); } };
}

/** Once it has been in sight long enough, it leaves the stack for the column, read.
 *  @param {Notice} n @param {number} ms */
function said(n, ms) {
  window.setTimeout(function () {
    if (NT.local.indexOf(n) < 0 || n.state === 'read') return;
    var card = document.querySelector('#ntList .nt-card[data-id="' + n.id + '"]');
    if (card && (card.matches(':hover') || card.contains(document.activeElement))) {
      said(n, 3000);
      return;
    }
    n.state = 'read';
    merge();
    if (NT.mode !== 'list') NT.mode = fresh().length ? 'stack' : 'off';
    draw();
  }, ms);
}

/** Take one of the page's own away, wherever it is. @param {number} id */
function unsay(id) {
  var had = NT.local.length;
  NT.local = NT.local.filter(function (o) { return o.id !== id; });
  if (NT.local.length === had) return;
  if (NT.open === id) NT.open = 0;
  merge();
  if (NT.mode !== 'list') NT.mode = fresh().length ? 'stack' : 'off';
  draw();
}

/* ---------- the build this page is made of ----------
 *
 * Every file the page is made of was served from /a/<hash>/, the hash being
 * that file's own content's, and the browser is told to keep it for a year:
 * nothing ever changes under that address, so a tab that is open when Rouh
 * restarts keeps working and no deploy can swap half a page out from under
 * somebody using it. The other half of that bargain is that a tab left open
 * across a deploy is still the old page afterwards.
 *
 * Until 13 October 2026 such a tab said so itself, in a notice of its own
 * ("Rouh has been updated", blue, with both commits and a Reload). Petar asked
 * that day for it to go, twice: "please stop sending the [blue] one ... Instead
 * we have the green checkmark that already has a restart button"
 * (fr_c3a5ce7d17b8), and when holding it back for two minutes still let it
 * through on a deploy no run had reported yet, "You keep displaying that
 * notification, which I requested to be gone. Can we disable/delete it?"
 * (fr_ee6b8d91a861). So the page says nothing of its own about a deploy. It
 * only notes that it is behind, so that the finished run that put the new build
 * live carries the Reload on its own notice (`ranHere`), and never reloads
 * itself: that takes the screen away from whoever is using it.
 */

// The build this page was served as, off the <meta name="rouh-build"> the
// server writes into it. Empty when there is no server in front of it - the
// folder opened straight from disk - and then there is nothing to compare.
function pageBuild() {
  var meta = document.querySelector('meta[name="rouh-build"]');
  return meta ? (meta.getAttribute('content') || '') : '';
}

// The commit this page was stamped with when it was served: {{REVISION}} in
// index.html, which is the same string the Settings panel shows. A page that
// has none says nothing rather than a word that is not a commit, so only
// seven characters of hexadecimal get past this.
function pageCommit() {
  var said = $('verRev') ? ($('verRev').textContent || '').trim() : '';
  return /^[0-9a-f]{7}$/.test(said) ? said : '';
}

/* When this page was loaded, and whether it is behind the build Rouh is serving (`behind`):
   a run whose notice was said after the one and while the other is true put live what this
   page is missing (`ranHere`). */
var BUILD = { mine: pageBuild(), commit: '', behind: false, at: Date.now() / 1000 };

/** Whether a notice is a run's that deployed what this page is behind on: said after the
 *  page was loaded, of a commit that is not the page's own. A few seconds' slack, for a
 *  server clock a little behind this one. @param {Notice} n */
function ranHere(n) {
  return !!(BUILD.behind && n.deployed && n.deployed !== BUILD.commit && n.at >= BUILD.at - 5);
}

/** The handshake's build, against this page's. Once a tab is behind it stays behind until
 *  it is reloaded, however many times it reconnects. @param {string} theirs */
function noteBuild(theirs) {
  if (BUILD.behind || !theirs || !BUILD.mine || theirs === BUILD.mine) return;
  BUILD.behind = true;
  BUILD.commit = pageCommit();
  // The full-screen orb, left open as a display, takes the new build by itself (app/orb.js, `orbCatchUp`).
  window.dispatchEvent(new Event('rouh:behind'));
  // In the iPhone app, just back in front, the new build is taken at once (`catchUp`).
  if (inApp() && Date.now() - BACK.at < BACK_WINDOW) catchUp('back');
  // A run's notice already in the list may be the one that left this page behind.
  merge();
  if (NT.mode !== 'list') NT.mode = fresh().length ? 'stack' : 'off';
  draw();
}

/* ---------- Reload, and the iPhone app catching up by itself ----------
   Petar, 6 December 2026: "On the browser, I can refresh the page or open another tab. On the
   app, what would be the equivalent of that?" ... "Maybe put a small refresh button top of the
   menu next to demo." Not a pull-down: "we are not a browser and there are many different pages
   and content and chats and types of screens". The button reloads the page the way Rouh is
   serving it now: the service worker is asked to look for a newer copy of itself first, and the
   page itself always comes from the network when there is one (sw.js), so no saved copy stands
   in for it. And the iPhone app (rouh-mobile, whose web view says RouhMobile/), brought back to
   the front behind a new build, takes it by itself - but never over words not yet sent, an open
   microphone or an open dialog, and never twice in ten minutes. */

/** Inside Rouh's own iPhone or Android app. */
function inApp() { return /RouhMobile\//.test(navigator.userAgent || ''); }

/** Load the page again, as the build Rouh is serving now. */
function reloadNow() {
  var done = function () { location.reload(); };
  try {
    var sw = navigator.serviceWorker;
    if (!sw || !sw.getRegistration) { done(); return; }
    // At most a second for the worker to look; the reload goes either way.
    var later = setTimeout(done, 1000);
    sw.getRegistration().then(function (reg) { return reg ? reg.update() : null; })
      .catch(function () {}).then(function () { clearTimeout(later); done(); });
  } catch (err) { done(); }
}

var BACK = { at: 0 };
/** How long after coming back to the front a newer build is still taken by itself: the socket
 *  says which build is live as it reconnects, which can take a few seconds on a phone. */
var BACK_WINDOW = 30000;
var CAUGHT_UP = 'rouh.app.caughtUp';

/** Whether nothing would be lost by loading the page again now. */
function safeToReload() {
  var input = /** @type {HTMLTextAreaElement|null} */ ($('input'));
  // A message Rouh drafted that nobody touched is there again after it (app/chief.js).
  if (input && shared.boxHis().trim()) return false;
  var typing = /** @type {HTMLInputElement|null} */ (document.activeElement);
  if (typing && /^(INPUT|TEXTAREA)$/.test(typing.tagName) && typing.value) return false;
  if (typing && typing.isContentEditable) return false;
  if (A.stream || MIC.opening) return false;
  // A file on its way up, or waiting for Rouh to be back.
  if (shared.attached.some(function (/** @type {any} */ a) { return a.status === 'uploading'; })) return false;
  if (document.querySelector('dialog[open]')) return false;
  return true;
}

/** The app, back in front and behind: the new build, if nothing would be lost. @param {string} why */
function catchUp(why) {
  if (!inApp() || !BUILD.behind || document.hidden || !safeToReload()) return;
  var last = 0;
  try { last = Number(sessionStorage.getItem(CAUGHT_UP)) || 0; } catch (err) { return; }
  if (Date.now() - last < 600000) return;
  try { sessionStorage.setItem(CAUGHT_UP, String(Date.now())); } catch (err) { return; }
  console.info('rouh: the app takes the new build by itself (' + why + ')');
  reloadNow();
}

document.addEventListener('visibilitychange', function () {
  if (document.hidden) return;
  BACK.at = Date.now();
  catchUp('back in front');
  phoneAsk();
});

/* ---------- a write that waits for this phone's Face ID ----------
   Petar, 26 December 2026: "No notification came." A Focus, a summary or a missed banner keeps a push
   quiet, and an app cannot see that. So with Rouh open in its app, or opened later, the app's own Face ID
   sheet comes up by itself for what this phone was asked: once for each, and never over words not yet
   sent. The app takes it from the link (rouh-mobile, `handleLink`); one older than signin/2 has no sheet
   for it. */
var SHEET_SHOWN = 'rouh.app.approvalShown';
var askSoon = 0;

/** Open the app's own sheet on this path. False where there is none. @param {string} path */
function phoneSheet(path) {
  if (!inApp() || !/ signin\/[2-9]/.test(navigator.userAgent)) return false;
  location.href = 'rouh://open?path=' + encodeURIComponent(path);
  return true;
}
window.RouhPhoneSheet = phoneSheet;

function phoneAsk() {
  clearTimeout(askSoon);
  if (document.hidden || !inApp() || !/ signin\/[2-9]/.test(navigator.userAgent)) return;
  fetch('/api/devices/approval-here', { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (j) {
      var one = j && j.approval;
      if (!one || document.hidden) return;
      var shown = '';
      try { shown = localStorage.getItem(SHEET_SHOWN) || ''; } catch (err) {}
      if (shown === String(one.id)) return;
      // Words half written, an open microphone or a dialog: asked again in a moment.
      if (!safeToReload()) { askSoon = window.setTimeout(phoneAsk, 4000); return; }
      try { localStorage.setItem(SHEET_SHOWN, String(one.id)); } catch (err) {}
      phoneSheet(one.path);
    }).catch(function () {});
}

(function wireReload() {
  var btn = $('reloadBtn');
  if (btn) btn.addEventListener('click', function () { btn.classList.add('spinning'); reloadNow(); });
  /* Cmd+R, and Ctrl+R off a Mac, do what the button does (Petar, 20 December 2026: "I would have
     loved it if CMD+R refreshes the app like from the icon in the top of the navigation"): the
     service worker looks for a newer copy first, and the button spins meanwhile. In Rouh for Mac,
     which has no Reload in its menu, the key did nothing before. The browser's hard reload
     (Cmd+Shift+R, Ctrl+Shift+R) and F5 are left to the browser. */
  window.addEventListener('keydown', function (e) {
    if (e.defaultPrevented || e.shiftKey || e.altKey || e.repeat) return;
    if (!(e.key === 'r' || e.key === 'R' || e.code === 'KeyR')) return;
    var mac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || '');
    if (mac ? !(e.metaKey && !e.ctrlKey) : !(e.ctrlKey && !e.metaKey)) return;
    e.preventDefault();
    if (btn) btn.classList.add('spinning');
    reloadNow();
  }, true);
}());

(function wire() {
  // The bell is a link to the page of every one since 26 November 2026 (`notificationsOpen` in
  // app/runs.js); the column opens from the stack, and goes there from its head.
  var page = $('ntPage');
  if (page) {
    linkTo(page, '/notifications');
    page.addEventListener('click', function (e) {
      if (e.button || e.metaKey || e.ctrlKey || e.shiftKey) return;
      closeList();
      goToAddress('/notifications');
    });
  }
  var grip = $('ntGrip');
  if (grip) grip.addEventListener('click', putAway);
  var scrim = $('ntScrim');
  if (scrim) scrim.addEventListener('click', closeList);
  var done = $('ntDone');
  if (done) done.addEventListener('click', closeList);
  var clear = $('ntClear');
  if (clear) {
    clear.addEventListener('click', function () {
      var got = listed();
      act(got.recent.concat(got.earlier).map(function (n) { return n.id; }), 'dismiss');
      closeList();
    });
  }
  var more = $('ntMore');
  if (more) more.addEventListener('click', function () { openList(0); });
  // See All, beside List recent: the page of every notification, as the column's own link goes.
  var everyOne = $('ntAll');
  if (everyOne) {
    linkTo(/** @type {HTMLAnchorElement} */ (everyOne), '/notifications');
    everyOne.addEventListener('click', function (e) {
      if (e.button || e.metaKey || e.ctrlKey || e.shiftKey) return;
      e.preventDefault();
      goToAddress('/notifications');
    });
  }
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && NT.mode === 'list') { e.preventDefault(); closeList(); return; }
    // With nothing else open, Escape puts the newest notice away, as its own close would (`rouh/first_known.py`,
    // escape_notice, problems 21247 and 24384). Never while an answer is being written, which Escape stops,
    // nor from a box with words in it, nor over a dialog or a menu.
    var known = window.RouhKnown;
    if (e.key !== 'Escape' || e.defaultPrevented || NT.mode !== 'stack' || !known || !known.on('escape_notice')) return;
    if (document.querySelector('dialog[open], [role="menu"]:not([hidden]), .menu-open')) return;
    var at = /** @type {HTMLInputElement | null} */ (document.activeElement);
    if (at && (at.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(at.tagName)) && String(at.value || '').trim()) return;
    if (known.answering()) return;
    var top = fresh()[0];
    if (!top) return;
    e.preventDefault();
    e.stopPropagation();
    dismiss(top);
    known.used('escape_notice', 'closed', String(top.kind || top.title || '').slice(0, 60));
  }, true);
  document.addEventListener('visibilitychange', tellSeen);
  // The page of every notification opened or closed: the stack steps aside for it, or comes back.
  window.addEventListener('rouh:notices-page', function () { draw(); });
  // The times on the cards ("4m") move on by themselves.
  setInterval(function () {
    var times = document.querySelectorAll('#ntList .nt-when');
    for (var i = 0; i < times.length; i++) {
      var t = /** @type {HTMLElement} */ (times[i]);
      var at = Date.parse(t.getAttribute('datetime') || '') / 1000;
      if (at) t.textContent = ago(at);
    }
  }, 30000);
})();

/* What the page of every notification (`noticespage.js`) borrows from here, so a notification
   looks and behaves there as it does in the column: its kind's mark, its words as markdown or
   as one plain paragraph, the decision it asks drawn in place, going where it leads, and
   whether it carries a Reload. */
window.RouhNoticesKit = {
  icon: function (kind) { return icon(kind); },
  plain: plain,
  parts: shortParts,
  markdown: function (text) { return renderMarkdown(text); },
  decision: function (id) { return decisionIn(id); },
  reloadable: function (n) { return ranHere(n); },
  go: function (href, n) { return go(href, n); },
  pressGoes: pressGoes
};

/* ---------- What went wrong, in two layers (item 15 of task 197-09, 19 December 2026) ----------
   Petar: "Make errors human readable - so they work both for non-technical users but also give useful
   information to technical people." Every error notice says what happened and what to do in plain words
   first. Under it, folded under Details, are what a technical person needs: the service, the error's
   type, status and code, its exact words, the request that failed, the screen, the time and Rouh's
   version, and Copy for help, which copies all of it. The server sends its half as `details`
   (`rouh/error_details.py`). Until today the plain words (`plain_errors`) and Copy for help
   (`copy_error`) were genes on trial, so only the Creator Rouh had them. */

/** Words of a machine, and what they mean in plain words: what happened, then what to do. The first that fits wins. */
var PLAIN_ERRORS = [
  { test: /Failed to fetch|NetworkError|Load failed|ERR_(INTERNET|NETWORK|CONNECTION)|net::|ECONNREFUSED|ENOTFOUND|connection (was )?(refused|reset|lost|closed)/i,
    title: 'Rouh could not be reached.', body: 'Check that this device is online, then try again. Nothing you typed is lost.' },
  { test: /\b(401)\b|unauthori[sz]ed|not signed in|session (has )?expired/i,
    title: 'You are signed out.', body: 'Sign in again, then try once more. Nothing you had typed is lost.' },
  { test: /\b(403)\b|forbidden|permission denied/i,
    title: 'That is not open to your account.', body: 'Whoever looks after this Rouh can open it for you.' },
  { test: /\b(404)\b|not found/i,
    title: 'That is no longer there.', body: 'It may have been moved or deleted. Reload the page to see what is there now.' },
  { test: /\b(429)\b|rate.?limit|too many requests|overloaded/i,
    title: 'Too much was asked at once.', body: 'Wait a minute, then try again.' },
  { test: /\b(408|504)\b|timed? ?out|ETIMEDOUT|took too long|deadline exceeded/i,
    title: 'It took too long and was stopped.', body: 'Try again in a moment.' },
  { test: /\b(500|502|503)\b|internal server error|bad gateway|service unavailable|server error/i,
    title: 'Rouh\'s server had a problem just now.', body: 'It was not done. Try again in a minute; if it keeps happening, open Details and press Copy for help.' },
  { test: /\b(TypeError|ReferenceError|SyntaxError|RangeError)\b|is not a function|cannot read propert|undefined is not|null is not|Unexpected token|JSON\.parse|\[object Object\]/i,
    title: 'Something on this screen went wrong.', body: 'Reload the page and try again. If it happens again, open Details and press Copy for help.' }
];

/** Whether words are a machine's: a code, an exception's name, a trace. @param {string} s */
function machineWords(s) {
  // A number is a status only beside a word that says so, or alone in brackets: "500 MB" is not one.
  if (/\b(HTTP|status|error|code)\s*:?\s*[1-5]\d\d\b|\(\s*[1-5]\d\d\s*\)|^\s*[1-5]\d\d\b/i.test(s)) return true;
  return /\b(HTTP|TypeError|ReferenceError|SyntaxError|RangeError|Exception|Traceback|ECONN\w+|ETIMEDOUT|ENOTFOUND|net::\w+|errno)\b|Failed to fetch|NetworkError|Load failed|Unexpected token|is not a function|cannot read propert|\[object Object\]|Internal Server Error|Bad Gateway|Service Unavailable|Too Many Requests|Forbidden|Unauthori[sz]ed/i.test(s);
}

/** An error in a machine's words, said in plain ones, or null when its words are already plain.
 *  @param {string} title @param {string} body
 *  @returns {{ title: string, body: string, details: string } | null} */
function plainError(title, body) {
  var all = title + ' ' + body;
  if (!machineWords(all)) return null;
  for (var i = 0; i < PLAIN_ERRORS.length; i++) {
    var p = PLAIN_ERRORS[i];
    if (p.test.test(all)) return { title: p.title, body: p.body, details: 'What it said: ' + all.replace(/\s+/g, ' ').slice(0, 600) };
  }
  return { title: 'Something went wrong, so that was not done.',
    body: 'Try again; if it happens again, open Details and press Copy for help.',
    details: 'What it said: ' + all.replace(/\s+/g, ' ').slice(0, 600) };
}

/** The details' fields, by the name each is shown with, in the order shown (`error_details.LABELS`). */
var TECH_LABELS = [['service', 'Service'], ['where', 'Where in Rouh'], ['error', 'Error type'], ['status', 'Status'],
  ['code', 'Code'], ['said', 'What it said'], ['request_id', 'Request id'], ['at', 'When'],
  ['ref', 'Reference in Rouh\'s log']];

/** The server's details (`rouh/error_details.py`) as "Label: value" lines; words pass as they are.
 *  @param {any} tech @returns {string} */
function techLines(tech) {
  if (!tech) return '';
  if (typeof tech === 'string') return tech;
  if (typeof tech !== 'object') return '';
  return TECH_LABELS.filter(function (l) { return tech[l[0]] !== undefined && tech[l[0]] !== null && tech[l[0]] !== ''; })
    .map(function (l) { return l[1] + ': ' + String(tech[l[0]]); }).join('\n');
}

/** What a request the network failed says, wherever a screen shows it (`watchRequests`). */
var NETWORK_PLAIN = 'Rouh could not be reached. Check that this device is online, then try again.';

/** The last request of this page's that failed: what a notice said within seconds of it is about it.
 *  @type {{ at: number, line: string, tech: string }} */
var FAILED = { at: 0, line: '', tech: '' };

/** @param {string} method @param {string} url @returns {string} */
function requestLine(method, url) {
  var path = url;
  try { var u = new URL(url, location.href); path = u.origin === location.origin ? u.pathname : u.origin + u.pathname; } catch (err) {}
  return String(method || 'GET').toUpperCase() + ' ' + path;
}

(function watchRequests() {
  var real = window.fetch;
  if (typeof real !== 'function' || /** @type {any} */ (real).rouhWatched) return;
  /** @param {RequestInfo | URL} input @param {RequestInit} [init] */
  var watched = function (input, init) {
    var method = (init && init.method) || (input instanceof Request ? input.method : 'GET');
    var url = input instanceof Request ? input.url : String(input);
    return real.call(window, input, init).then(function (r) {
      if (r.status >= 400) {
        var at = Date.now();
        FAILED = { at: at, line: 'Request: ' + requestLine(method, url) + ' answered ' + r.status, tech: '' };
        if (/json/.test(r.headers.get('content-type') || '')) {
          r.clone().json().then(function (j) {
            if (FAILED.at !== at || !j || typeof j !== 'object') return;
            FAILED.tech = techLines(j.details) || (j.error ? 'Its answer: ' + String(j.error).slice(0, 300) : '');
          }, function () {});
        }
      }
      return r;
    }, function (err) {
      var said = String((err && err.message) || err).slice(0, 120);
      FAILED = { at: Date.now(), line: 'Request: ' + requestLine(method, url) + ' did not reach Rouh (' + said + ')', tech: '' };
      // A request the network failed comes back in the browser's words ("Failed to fetch", "Load failed"),
      // which every screen that shows err.message showed as they were: it is said plainly here, once, for
      // all of them. Still a TypeError, with the browser's own words as its cause; a stop on purpose
      // (AbortError) passes as it is.
      if (err instanceof TypeError) {
        var plainly = new TypeError(NETWORK_PLAIN, { cause: err });
        throw plainly;
      }
      throw err;
    });
  };
  /** @type {any} */ (watched).rouhWatched = true;
  window.fetch = /** @type {typeof window.fetch} */ (watched);
}());

/** The failed request a notice said now is about, as lines, or "". */
function recentFailure() {
  if (!FAILED.at || Date.now() - FAILED.at > 8000) return '';
  return [FAILED.line, FAILED.tech].filter(Boolean).join('\n');
}

/** Everything about one error, ready to paste into a message to whoever helps.
 *  @param {string} title @param {string} body @param {string} tech */
function helpText(title, body, tech) {
  var rev = (($('verRev') || {}).textContent || '').trim();
  var lines = ['What went wrong in Rouh: ' + title];
  if (body) lines.push(body);
  if (tech) lines.push('', tech, '');
  lines.push('Address in Rouh: ' + location.origin + location.pathname + location.search);
  lines.push('Copied: ' + new Date().toLocaleString());
  if (rev) lines.push('Rouh version: ' + rev);
  lines.push('Browser: ' + String(navigator.userAgent || '').slice(0, 160));
  return lines.join('\n');
}

/** Words onto the clipboard, the old way where the new one is refused. @param {string} text */
function copyWords(text) {
  /** @param {string} t */
  function old(t) {
    var area = document.createElement('textarea');
    area.value = t;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed'; area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
    area.remove();
    return ok;
  }
  try {
    return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return old(text); });
  } catch (err) { return Promise.resolve(old(text)); }
}

/** Which folds are open, by key, so a redraw of the notices keeps them as they were. @type {Record<string, boolean>} */
var FOLD_OPEN = {};

/** The Details fold of one error: its technical lines and Copy for help. Closed until pressed.
 *  @param {string} title @param {string} body @param {string} tech @param {string} key */
function errorFold(title, body, tech, key) {
  // Copy for help stays in sight beside the fold, so a person who never opens Details can still pass it on
  // (trial 1964, Hades: "There's no visible way to copy the error for someone else").
  var box = el('div', 'err-tech');
  var fold = /** @type {HTMLDetailsElement} */ (el('details', 'err-tech-fold'));
  if (FOLD_OPEN[key]) fold.open = true;
  fold.addEventListener('toggle', function () { FOLD_OPEN[key] = fold.open; });
  var sum = el('summary', 'err-tech-sum', 'Details');
  sum.title = 'For whoever helps you: what failed, in its own words, and where';
  fold.appendChild(sum);
  var shown = [tech, 'Address in Rouh: ' + location.pathname + location.search].filter(Boolean).join('\n');
  fold.appendChild(el('pre', 'err-tech-lines', shown));
  var b = el('button', 'err-tech-copy');
  b.type = 'button';
  var said = el('span', '', 'Copy for help');
  b.appendChild(said);
  b.title = 'Copy what went wrong, to paste into a message to whoever helps you with Rouh';
  b.addEventListener('click', function (e) {
    e.stopPropagation();
    copyWords(helpText(title, body, tech)).then(function (ok) {
      said.textContent = ok ? 'Copied: paste it into a message' : 'Not copied: select the lines above instead';
      if (ok && ON_ERROR.copied) { try { ON_ERROR.copied(title); } catch (err) { /* never in the way */ } }
      window.setTimeout(function () { said.textContent = 'Copy for help'; }, 4000);
    });
  });
  box.appendChild(b);
  box.appendChild(fold);
  // A press inside it is the fold's: not the card's opening, nor the start of a swipe.
  box.addEventListener('click', function (e) { e.stopPropagation(); });
  box.addEventListener('pointerdown', function (e) { e.stopPropagation(); });
  return box;
}

/** What an error with nothing to press is offered, set by another module (app/build_faster.js), and who is
 *  told when an error's Copy for help copied (app/new_here.js, copy_error).
 *  @type {{offer: ((title: string, body: string) => ({label: string, run: () => void} | null)) | null,
 *          copied: ((title: string) => void) | null}} */
var ON_ERROR = { offer: null, copied: null };

/** Told of each notice the page says itself (`rouh/build_brisk.py`). @type {{hear: ((title: string, body: string, tone: string) => void) | null}} */
var ON_SAID = { hear: null };

/** Asked first of every notice that is not an error, set by another module (app/new_here.js, tip_wait):
 *  one it takes is said later, by calling notify again, and its handle is given back now.
 *  @type {{hold: ((words: string, how: any) => ({ id: number, remove: () => void } | null)) | null}} */
var ON_HOLD = { hold: null };

/** Asked of every error, set by another module (app/new_here.js, plain_errors): words of a machine said in plain
 *  ones, with the exact words for the notice's details, or null to leave it as it is.
 *  @type {{plain: ((title: string, body: string) => ({ title: string, body: string, details: string } | null)) | null}} */
var ON_WORDS = { plain: null };

export { errorFold, notify, noteBuild, noticesHeard, ON_ERROR, ON_HOLD, ON_SAID, ON_WORDS, plainError, techLines };
