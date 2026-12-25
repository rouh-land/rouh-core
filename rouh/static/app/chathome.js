/* Chats, the list of every chat: the home (designs/chats-first/ has the design).
 *
 * It is the chat column's own screen, never a page laid over it (Petar, 17 December 2026, after the first
 * build covered the page and blocked the menu and the content tab: "general chat screen should become the
 * list of chats ... Keep the incognito"). While it is on, `html.chats-list` says so and app.css's
 * Chats part draws the column as the list: the head says Chats, with Search (on Chat only) and Incognito;
 * the list stands where the conversation was; and the composer, the same one every chat has, starts a new
 * chat with what is typed and attached in it (`listSend`, app/controls.js). The bar at the foot, the menu
 * and the content side are the page's as always, because nothing covers them.
 *
 * Each chat is one card, all alike: a bar down its left in its project's colour, then its name with when it
 * was last written in at the right; under them its 📁 task, if it is in one. A chat in no task is one line.
 * Its state is a round line-icon badge at the card's top right (needs you yellow, working purple,
 * done green), none when it has none. Nothing of its messages: the line that said how the last one
 * began is gone (Petar, 17 December 2026: "Does not give me any meaningful information"). A chat with
 * sub-chats has a chevron on its bar, a ">" that turns down when they are open, with how many there are
 * small under it: the bar folds and unfolds them, as a notice's strip does, and the rest of the card opens
 * the chat (Petar, 17 December 2026). Unfolded, the sub-chats are the same cards, a step in, oldest first.
 * There is no General (`conversations.GENERAL`): what was said in it is a chat like the others.
 *
 * The list reads as a conversation does: the oldest chat at the top, the newest at the bottom right above
 * the box, and it opens scrolled to the bottom (Petar, 17 December 2026). A chat written in again moves to
 * the bottom; one the box starts is the last row.
 *
 * Read from `GET /api/chathome` (`rouh/chathome.py`) while the list is on the screen, and again when the
 * chats change (`rouh:chats`, from `applyChats`), never in the background (`rouh/background_guard.py`).
 * One read is the 50 newest chats with all their sub-chats; the 50 before them come as the person scrolls
 * up to the top, or presses "Older chats" there, and the list stays where it was while they are put above
 * (Petar, the same day: "we shouldn't list all chats. Load 50 root level chats. And their children").
 * Search finds every chat, loaded or not.
 * Opening any chat, here or anywhere else, puts the list away (`rouh:chat-opened`); the Chats strip at the
 * left of a chat (`chatsStrip` in app/chats.js) brings it back.
 */
import { $, afterPaint, el } from 'app/helpers.js';
import { shared } from 'app/shared.js';
import { narrow, setPane } from 'app/controls.js';
import { CHATS, chatShow, hintPut, quickGlance } from 'app/chats.js';
import { findShow } from 'app/search.js';
import { addrTouch, navRename } from 'app/address.js';

var CH_WORDS = { working: 'working', needs: 'needs you', done: 'done' };

/** How many chats at the top one read brings (`chathome.PAGE`). */
var CH_PAGE = 50;

/** `want` is how many of the newest chats the list shows, which grows by a page each time the person comes
    to its top; `more` whether a read is bringing the page before; `low` how far the list was from its
    bottom before it was drawn again, so it stays where the person had it (0 opens it at the bottom).
    `stick` holds it at the bottom until it has been drawn on the screen once after being opened.
    `drawn` is what the list last put on the screen, `touching` a finger on it, `owed` a drawing it held back.
    @type {{ data: any, asked: boolean, again: boolean, timer: any, open: Record<string, boolean>, on: boolean, from: string, want: number, more: boolean, seen: IntersectionObserver | null, low: number, stick: boolean, drawn: string, touching: boolean, owed: boolean, hold: number }} */
var CH = { data: null, asked: false, again: false, timer: null, open: {}, on: false, from: '', want: CH_PAGE,
  more: false, seen: null, low: 0, stick: true, drawn: '', touching: false, owed: false, hold: 0 };

/** @param {number} secs */
function chSpan(secs) {
  var min = Math.max(1, Math.round(secs / 60));
  if (min < 60) return min + ' min';
  var h = Math.floor(min / 60), m = min % 60;
  return h + ' h' + (m ? ' ' + m + ' min' : '');
}

/** When a chat was last written in, short and friendly (Petar, 17 December 2026: "Top right should be
    date/time in short friendly format"): the time today ("07:00"), "Yesterday", the weekday within the
    week ("Mon"), the day and month this year ("12 Dec"), and the year too before that ("12 Dec 2025").
    The words are the page's own English, so the day comes before the month everywhere.
    @param {number} at */
function chWhen(at) {
  if (!at) return '';
  var d = new Date(at * 1000), now = new Date();
  if (d.toDateString() === now.toDateString()) {
    return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
  }
  var day0 = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  var then0 = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  var days = Math.round((day0 - then0) / 86400000);
  if (days === 1) return 'Yesterday';
  if (days > 1 && days < 7) return d.toLocaleDateString('en-GB', { weekday: 'short' });
  if (d.getFullYear() === now.getFullYear()) return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

/** Whether this page was opened at the front door, `/`, itself or sent on from it to the Guide. */
function chFrontDoor() {
  if (new URLSearchParams(location.search).get('chat')) return false;
  var path = location.pathname;
  if (path === '/' || path === '') return true;
  var nav = /** @type {any} */ (performance.getEntriesByType && performance.getEntriesByType('navigation')[0]);
  return !!nav && nav.redirectCount > 0 && path.indexOf('/guide') === 0;
}

function chAsk() {
  if (!CH.on) return;
  if (CH.asked) { CH.again = true; return; }
  CH.asked = true;
  fetch('/api/chathome?limit=' + CH.want, { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (d) { if (d) { CH.data = d; chPaint(); navRename(); } })
    .catch(function () {})
    .then(function () {
      CH.asked = false;
      if (CH.again) { CH.again = false; chSoon(); }
    });
}

/** The page of chats before the oldest one the list has, put above it. */
function chMore() {
  var d = CH.data;
  if (!CH.on || CH.more || !d || !d.more || !d.after) return;
  CH.more = true;
  chMoreFoot();
  fetch('/api/chathome?limit=' + CH_PAGE + '&after=' + encodeURIComponent(d.after),
    { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (got) {
      // A read of the whole list that landed meanwhile is newer than this page's start: only a list still
      // ending where this page starts takes it.
      if (!got || CH.data !== d) return;
      var have = /** @type {Record<string, boolean>} */ ({});
      d.chats.forEach(function (/** @type {any} */ c) { have[c.id] = true; });
      var fresh = (got.chats || []).filter(function (/** @type {any} */ c) { return !have[c.id]; });
      CH.data = { chats: d.chats.concat(fresh), general: d.general, now: got.now, more: got.more, after: got.after };
      CH.want = chRoots(CH.data.chats) || CH_PAGE;
    })
    .catch(function () {})
    .then(function () { CH.more = false; chPaint(); });
}

/** How many chats at the top level a list has. @param {any[]} rows */
function chRoots(rows) {
  var ids = /** @type {Record<string, boolean>} */ ({}), n = 0;
  rows.forEach(function (/** @type {any} */ c) { ids[c.id] = true; });
  rows.forEach(function (/** @type {any} */ c) { if (!(c.parent && ids[c.parent])) n += 1; });
  return n;
}

/** The top of the list: "Older chats" while there are more, which come by itself as it scrolls into view;
    "Loading older chats…" while they come. */
function chMoreFoot() {
  var list = $('chomeList');
  if (!list) return;
  var foot = /** @type {HTMLElement | null} */ (list.querySelector('.chm-foot'));
  var d = CH.data;
  if (!d || !d.more) { if (foot) foot.remove(); return; }
  if (!foot) {
    foot = el('div', 'chm-foot');
    var b = el('button', 'chm-more');
    b.type = 'button';
    b.id = 'chomeMore';
    b.addEventListener('click', chMore);
    foot.appendChild(b);
    list.insertBefore(foot, list.firstChild);
    if (!CH.seen && 'IntersectionObserver' in window) {
      CH.seen = new IntersectionObserver(function (seen) {
        // Not while the list is being opened at its bottom: only once the person has scrolled up to it.
        if (seen.some(function (e) { return e.isIntersecting; }) && !CH.stick) chMore();
      }, { rootMargin: '600px 0px 0px 0px' });
    }
    if (CH.seen) { CH.seen.disconnect(); CH.seen.observe(foot); }
  }
  var btn = /** @type {HTMLButtonElement} */ (foot.querySelector('.chm-more'));
  btn.textContent = CH.more ? 'Loading older chats…' : 'Older chats';
  btn.disabled = CH.more;
}

function chSoon() {
  clearTimeout(CH.timer);
  CH.timer = setTimeout(chAsk, 250);
}

/** The task a chat is filed in, as its tag says it: its number and name, a sub-task's "19-01" read off its
    folder; '' for a chat filed in nothing. @param {any} c */
function chFiled(c) {
  if (!c.task && c.number == null) return '';
  var num = c.number != null ? String(c.number) : '';
  if (!num) {
    var leaf = String(c.task || '').split('/').pop() || '';
    var m = /^(\d+(?:-\d+)*)\./.exec(leaf);
    num = m ? m[1] : '';
  }
  return ((num ? num + ' ' : '') + (c.task_title || '')).trim() || 'a task';
}

/** The colour of a chat's bar, as a task's mark has always drawn it: a name of the
    palette or a hex; '' for none. @param {string} cc */
function chColour(cc) {
  if (!cc) return '';
  // Yellow belongs to Needs you here. Keep a project's other colours, and use blue for its yellow.
  if (/^(amber|yellow|gold)$/i.test(cc)) return 'var(--cat-blue)';
  if (/^#[0-9a-f]{6}$/i.test(cc)) {
    var r = parseInt(cc.slice(1, 3), 16), g = parseInt(cc.slice(3, 5), 16), b = parseInt(cc.slice(5, 7), 16);
    var hi = Math.max(r, g, b), lo = Math.min(r, g, b), delta = hi - lo;
    var hue = delta ? 60 * (hi === r ? (g - b) / delta : hi === g ? 2 + (b - r) / delta : 4 + (r - g) / delta) : 0;
    if (hue >= 35 && hue <= 75 && delta > hi * 0.2) return 'var(--cat-blue)';
    return cc;
  }
  return 'var(--cat-' + cc + ')';
}

/** A chat's name split into the emoji it starts with (`rouh/chats.py`, `ensure_emoji`) and its words, or
    null when it starts with none. The emoji is one picture: its joiners, skin tones and variation marks too.
    @param {string} title */
function chLead(title) {
  var m = /^((?:\p{Extended_Pictographic}|\p{Regional_Indicator}{2})(?:\uFE0F|\u20E3|[\u{1F3FB}-\u{1F3FF}]|\u200D\p{Extended_Pictographic}\uFE0F?)*)\s+(\S[\s\S]*)$/u.exec(String(title || '').trim());
  return m ? { emoji: m[1], words: m[2] } : null;
}

/** One chat, a card like every other (Petar, 17 December 2026: "Every line is different size, look,
    etc. ... so much neater, because they are all the same"): the bar down its left in the colour of its
    project, with the chevron that folds its sub-chats when it has any and how many under it, level with
    the second line; then the name and date, with its state in the card's top-right badge; and,
    when it is in a task, a second line with its 📁 task. A chat in no task is
    one line. A running job's time is in its badge's label and long-press help. The bar and its chevron fold and
    unfold, as a notice's strip does; the rest of the card opens the chat.
    A sub-chat says a task only when it is not its parent's, which is beside it already.
    @param {any} c @param {number} depth @param {number} subs @param {any} [up] its parent
    @param {() => void} [open] what pressing it does, if not opening the chat here */
function chRow(c, depth, subs, up, open) {
  var card = el('div', 'chm-card' + (depth ? ' chm-sub' : ''));
  card.setAttribute('role', 'listitem');
  card.setAttribute('data-chat', c.id);
  if (depth) card.style.setProperty('--depth', String(Math.min(depth, 3)));
  var cc = chColour(String(c.color || ''));
  if (cc) card.style.setProperty('--cc', cc);
  var title = c.title || 'New chat';
  var unfolded = !!CH.open[c.id];
  var side;
  if (subs) {
    side = el('button', 'chm-side');
    side.type = 'button';
    side.setAttribute('aria-expanded', unfolded ? 'true' : 'false');
    var says = (unfolded ? 'Fold the ' : 'Show the ') + subs + (subs === 1 ? ' sub-chat of ' : ' sub-chats of ') + title;
    side.setAttribute('aria-label', says);
    side.title = says;
    var chev = el('span', 'chm-chev');
    chev.setAttribute('aria-hidden', 'true');
    chev.innerHTML = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor"' +
      ' stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M9.5 6l6 6-6 6"/></svg>';
    side.appendChild(chev);
    side.appendChild(el('span', 'chm-count', String(subs)));
    side.addEventListener('click', function () {
      CH.open[c.id] = !CH.open[c.id];
      chPaint();
      var again = /** @type {HTMLElement | null} */ (document.querySelector('#chomeList .chm-card[data-chat="' + c.id + '"] .chm-side'));
      if (again) {
        again.focus({ preventScroll: true });
        // The list holds its distance from the bottom, so sub-chats opened under a chat push it up: keep
        // the chat itself on the screen, under the head, with its sub-chats below it.
        var mine = /** @type {HTMLElement | null} */ (again.closest('.chm-card'));
        if (mine && CH.open[c.id]) mine.scrollIntoView({ block: 'nearest' });
      }
    });
  } else {
    side = el('span', 'chm-side');
    side.setAttribute('aria-hidden', 'true');
  }
  card.appendChild(side);
  var b = el('button', 'chm-row');
  b.type = 'button';
  var state = (CHATS && CHATS.answering && CHATS.answering.indexOf(c.id) >= 0 && !c.state) ? 'working' : c.state;
  var since = c.jobs && c.jobs.n && c.jobs.since && CH.data ? CH.data.now - c.jobs.since : 0;
  if (state) {
    card.classList.add('chm-has-state');
    var badge = el('span', 'chm-badge chm-s-' + state);
    // Fixed SVG paths, not platform emoji; shape and the accessible label both carry state.
    var mark = ({ done: '<path d="m5 12 4 4L19 6"/>',
      needs: '<path d="M12 5v9m0 4v.01"/>',
      working: '<circle cx="12" cy="12" r="8"/><path d="M12 7v5l3 2"/>' })[state] || '';
    badge.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"' +
      ' stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"' +
      ' aria-hidden="true" focusable="false">' + mark + '</svg>';
    badge.setAttribute('role', 'img');
    var label = CH_WORDS[state] || state;
    if (c.jobs && c.jobs.n) label += '; ' + c.jobs.n + (c.jobs.n === 1 ? ' job' : ' jobs') +
      ' running' + (since > 0 ? ' for ' + chSpan(since) : '');
    badge.setAttribute('aria-label', label);
    badge.title = label;
    b.appendChild(badge);
  }
  var top = el('span', 'chm-top');
  var name = el('span', 'chm-title');
  var lead = chLead(title);
  if (lead) name.appendChild(el('span', 'chm-face', lead.emoji));
  name.appendChild(document.createTextNode(lead ? lead.words : title));
  top.appendChild(name);
  // A chat answering now says for how long, beside its time (`rouh/first_known.py`, chat_busy_for,
  // problems 24485 and 24518), counted from when this page first saw it answering.
  var known = window.RouhKnown;
  var busy = !!(CHATS && CHATS.answering && CHATS.answering.indexOf(c.id) >= 0);
  var busyFrom = known && known.on('chat_busy_for') ? known.busySince(c.id, busy) : 0;
  if (busyFrom) {
    var w = el('span', 'chm-when kn-busy-for', knownBusyWords(busyFrom));
    w.setAttribute('data-from', String(busyFrom));
    top.appendChild(w);
    b.addEventListener('click', function () {
      if (known) known.used('chat_busy_for', 'opened', Math.floor((Date.now() - busyFrom) / 60000) + ' min');
    });
  } else {
    top.appendChild(el('span', 'chm-when', chWhen(c.updated_at)));
  }
  // Only the filing belongs on a second line; running time is in the badge’s help.
  // A sub-chat is shown under or inside its parent, which already says its task: it says one only when it
  // is filed somewhere else, so the sub-chats of a filed chat are one line too, not its folder again and
  // again (a tester, 17 December 2026: "'19 The shelves' six times in a row").
  var filed = chFiled(c);
  if (up && filed === chFiled(up)) filed = '';
  if (filed) {
    var line = el('span', 'chm-line');
    var tag = el('span', 'chm-tag', '📁 ' + filed);
    tag.title = 'Filed in task ' + filed;
    line.appendChild(tag);
    b.appendChild(top);
    b.appendChild(line);
  } else {
    card.classList.add('chm-one');
    b.appendChild(top);
  }
  // Two chats with one name show what was last written in each (`rouh/first_true.py`, same_name).
  if (window.RouhTrue && window.RouhTrue.sameName(b, b, c)) card.classList.remove('chm-one');
  b.addEventListener('click', function () {
    if (open) { open(); return; }
    // The row stays pressed while the chat comes, and the browser draws that before the chat is put on
    // the screen, so the press is seen the moment it lands (21 December 2026).
    b.classList.add('chm-opening');
    afterPaint(function () { chOpen(c.id); });
  });
  // Read ahead while the pointer rests on it, or as a finger lands, so the press draws it at once
  // (`quickGlance`, app/chats.js).
  if (!open) {
    var rest = 0;
    b.addEventListener('pointerenter', function () { rest = window.setTimeout(function () { quickGlance(c.id); }, 60); });
    b.addEventListener('pointerleave', function () { window.clearTimeout(rest); });
    b.addEventListener('pointerdown', function () { quickGlance(c.id); });
  }
  // A chat in one of the Active groups carries the group's tile (`rouh/first_settled.py`, chat_active_tile).
  var settledB = /** @type {any} */ (window).RouhSettledB;
  if (settledB) settledB.chatTile(top, b, c.id);
  // A chat whose box still holds words not sent says Draft (`rouh/first_handy.py`, draft_mark).
  if (window.RouhHandy) window.RouhHandy.draftMark(top, b, c.id);
  card.appendChild(b);
  return card;
}

/** Only the list scrolls, behind its floating transparent header. */
function chScroller() {
  var list = $('chomeList');
  return list;
}

/** How far the list is from its bottom now. */
function chLow() {
  var s = chScroller();
  return s ? Math.max(0, s.scrollHeight - s.scrollTop - s.clientHeight) : 0;
}

/** Back where it was, as far from the bottom as before it was drawn: chats put above leave it in place. */
function chKeep() {
  var s = chScroller();
  if (!s || !CH.on) return;
  s.scrollTop = Math.max(0, s.scrollHeight - s.clientHeight - CH.low);
  if (s.clientHeight > 0) CH.stick = false;
}

function chPaint() {
  var d = CH.data, list = $('chomeList');
  if (!d || !list) return;
  // Never under a finger: a row taken away between the press and the lift is a press that went nowhere
  // (Petar, 17 December 2026, on the iPhone app: "often times I click on one of the active items and
  // nothing happens"). Drawn as soon as it lifts.
  if (CH.touching) { CH.owed = true; return; }
  CH.owed = false;
  if (CH.stick || !CH.on) CH.low = 0;
  else if (list.childElementCount) CH.low = chLow();
  var rows = d.chats || [], kids = /** @type {Record<string, any[]>} */ ({}), ids = {};
  rows.forEach(function (/** @type {any} */ c) { ids[c.id] = true; });
  rows.forEach(function (/** @type {any} */ c) {
    if (c.parent && ids[c.parent] && c.parent !== c.id) (kids[c.parent] = kids[c.parent] || []).push(c);
  });
  // Drawn aside first, and put on the screen only when it says something new: every change to any chat
  // reads the list again, and drawing the same rows again each time took the row being pressed away.
  var fresh = el('div', '');
  /** A chat and, unfolded, its sub-chats and theirs, each a card a step further in.
      @param {HTMLElement} into @param {any} c @param {number} depth @param {Record<string, boolean>} seen
      @param {any} [up] */
  function put(into, c, depth, seen, up) {
    if (seen[c.id]) return;
    seen[c.id] = true;
    var mine = kids[c.id] || [];
    into.appendChild(chRow(c, depth, mine.length, up));
    // Its own task, or the one it is in through its parent.
    var through = (chFiled(c) || !up) ? c : up;
    if (mine.length && CH.open[c.id]) mine.forEach(function (k) { put(into, k, depth + 1, seen, through); });
  }
  // Sub-chats oldest first, top to bottom.
  Object.keys(kids).forEach(function (k) {
    kids[k].sort(function (a, b) { return (a.created_at || 0) - (b.created_at || 0); });
  });
  // The read is newest first; the list is oldest at the top, newest at the bottom.
  rows.slice().reverse().forEach(function (/** @type {any} */ c) {
    if (c.parent && ids[c.parent]) return;
    var group = el('div', 'chm-group');
    put(group, c, 0, {});
    fresh.appendChild(group);
  });
  if (!rows.length) {
    var none = el('div', 'chm-empty');
    none.appendChild(el('p', 'chm-empty-head', 'No chats yet'));
    none.appendChild(el('p', '', 'Type below to start one. Rouh names it, and every chat remembers the others.'));
    fresh.appendChild(none);
  }
  var said = fresh.innerHTML;
  if (said !== CH.drawn || !list.querySelector('.chm-group, .chm-empty')) {
    CH.drawn = said;
    list.textContent = '';
    while (fresh.firstChild) list.appendChild(fresh.firstChild);
  }
  chMoreFoot();
  chKeep();
}

/** A chat as a card of the list, to stand for it somewhere else: a sub-chat's mark in its parent's
    conversation (`forkMark`, app/chats.js; Petar, 17 December 2026: "Relayout it nicely, you have a model -
    the new chats page"). The same card, with nothing it holds folded in it; pressing it opens the chat, or
    does `open`. @param {any} c @param {any} [up] the chat it is under @param {() => void} [open] */
function chCard(c, up, open) {
  var card = chRow(c, 0, 0, up, open);
  card.removeAttribute('role');
  return card;
}
shared.chCard = chCard;

/** What the list last said of a chat: its state (`working`, `needs`, `done` or '') and the colour of its
    bar, for Back's list (`navFace`, app/address.js); null for a chat it has not listed. @param {string} id */
function chSays(id) {
  var rows = CH.data && CH.data.chats || [];
  for (var i = 0; i < rows.length; i++) {
    if (rows[i].id === id) return { state: String(rows[i].state || ''), color: chColour(String(rows[i].color || '')) };
  }
  return null;
}
shared.chSays = chSays;

/** The colour of a task's project, as the list draws a chat filed in it; '' when it lists none.
    @param {string} rel */
function chTaskColour(rel) {
  var rows = CH.data && CH.data.chats || [];
  for (var i = 0; i < rows.length; i++) {
    if (rows[i].task === rel && rows[i].color) return chColour(String(rows[i].color));
  }
  return '';
}
shared.chTaskColour = chTaskColour;
shared.chColour = chColour;

/** @param {string} id */
function chOpen(id) {
  // Another chat's arrival writes the address once, the list gone and that chat in it; written here as
  // well, the chat behind the list would be one more entry, which Back would land on for nothing.
  chHide(!!id && String(id) !== String(CHATS && CHATS.active || ''));
  chatShow(id);
}

/** The box says what it does here: starts a new chat. @param {boolean} on */
function chBox(on) {
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  if (!box) return;
  if (on) box.dataset.newChat = '1'; else delete box.dataset.newChat;
  hintPut(box);
}

/** @param {boolean} [boot] the page opening on it, while its panes are still being set up */
function chShow(boot) {
  CH.from = CHATS && CHATS.active ? String(CHATS.active) : '';
  if (!CH.on) {
    CH.on = true;
    CH.stick = true;   // it opens at its bottom, on the newest
    if (CH.data) chPaint();
    document.documentElement.classList.add('chats-list');
    // The chat column lays itself out again without the strip back to Chats (`chatsHomeWanted`, app/chats.js).
    document.dispatchEvent(new CustomEvent('rouh:chats-list'));
    // The tab is named by `addrShow` once the list's own entry is written: named here, the entry the
    // person was on would be called Chats in Back's list.
    chBox(true);
    // The list has an address of its own, a step on from where the person was (`addrListShowing`).
    addrTouch();
  }
  // On a phone the list is the chat side's, so that side is the one shown; a page opening at the front
  // door does it once its panes are set up.
  if (narrow()) {
    if (!boot) setPane('chat');
    else {
      // The front door opens the Guide behind the chat side; until the person first presses or types,
      // nothing the page does by itself takes a phone off Chats (`showLayer`, app/cards.js).
      shared.chatsBoot = true;
      var moved = function () {
        shared.chatsBoot = false;
        window.removeEventListener('pointerdown', moved, true);
        window.removeEventListener('keydown', moved, true);
      };
      window.addEventListener('pointerdown', moved, true);
      window.addEventListener('keydown', moved, true);
      setTimeout(function () { if (CH.on && narrow()) { setPane('chat'); chKeep(); } }, 0);
    }
  }
  requestAnimationFrame(chKeep);
  chAsk();
}

/** @param {boolean} [quiet] what comes next writes the address */
function chHide(quiet) {
  if (!CH.on) return;
  CH.on = false;
  CH.hold = 0;
  document.documentElement.classList.remove('chats-list');
  document.dispatchEvent(new CustomEvent('rouh:chats-list'));
  chBox(false);
  if (!quiet) addrTouch();
}

/* Back or Forward onto an entry with the list over another screen: that screen is opened, and the chat it
   brings must not put the list away as a chat opened on purpose would. Held until the person presses or
   types, or for a few seconds, whichever is first. */
function chHolding() {
  return !!CH.hold && Date.now() - CH.hold < 6000;
}

(function () {
  $('chomeFind').addEventListener('click', function () { findShow(true, 'chat'); });
  // A finger on the list holds its rows still until it lifts (`chPaint`).
  var list = $('chomeList');
  if (list) {
    list.addEventListener('pointerdown', function () { CH.touching = true; });
    var lift = function () {
      if (!CH.touching) return;
      // After the click the lift sends, so the row pressed is still the one it lands on.
      setTimeout(function () { CH.touching = false; if (CH.owed) chPaint(); }, 60);
    };
    window.addEventListener('pointerup', lift, true);
    window.addEventListener('pointercancel', lift, true);
  }
  // The strip back to Chats at the left of a chat (`chatsStrip` in app/chats.js).
  document.addEventListener('rouh:chats-home', function () { chShow(); });
  // Another chat opened, from here or from anywhere (search, the menu, a link): the list gives way. The
  // chat the page starts on, sent while the list is the home, is the one it was entered from.
  document.addEventListener('rouh:chat-opened', function (e) {
    if (!CH.on) return;
    var id = /** @type {CustomEvent} */ (e).detail.id;
    if (!CH.from || chHolding()) {
      CH.from = id;
      // On a phone the list is the chat side's: a page arriving under it does not take the screen.
      if (chHolding() && narrow()) setPane('chat');
      return;
    }
    if (id !== CH.from) chHide();
  });
  // A chat opened on purpose, from a row, Search or a link, even the one already open behind the list. One
  // the page opens by itself as it starts is not: until it has, or until the person first presses or types,
  // the list stays (a page whose start opened nothing left the first search result behind the list: trial
  // 1681).
  // The person's own press or key lets go of a list held by Back (`chHolding`).
  var letGo = function () { CH.hold = 0; };
  window.addEventListener('pointerdown', letGo, true);
  window.addEventListener('keydown', letGo, true);
  var pressed = false;
  var press = function () {
    pressed = true;
    window.removeEventListener('pointerdown', press, true);
    window.removeEventListener('keydown', press, true);
  };
  window.addEventListener('pointerdown', press, true);
  window.addEventListener('keydown', press, true);
  document.addEventListener('rouh:chat-wanted', function (e) {
    var asked = !!(/** @type {CustomEvent} */ (e).detail || {}).asked;
    if (CH.on && !chHolding() && (asked || CH.from || pressed)) chHide();
  });
  // The chat the box started is open, with what was typed in it.
  document.addEventListener('rouh:chats-list-done', function () { chHide(); });
  // A voice conversation is the chat's: it is had in the chat on the screen, so the list shows it.
  var talk = $('micBtn');
  if (talk) talk.addEventListener('click', function () { chHide(); }, true);
  document.addEventListener('rouh:chats', chSoon);
  // Whatever opened General opens Chats now (`openGeneral`, app/runs.js).
  // And Back or Forward onto an entry with the list, or off one (app/address.js, `popstate`).
  document.addEventListener('rouh:chats-show', function (e) {
    var d = /** @type {CustomEvent} */ (e).detail || {};
    chShow();
    if (d.hold) CH.hold = Date.now();
  });
  document.addEventListener('rouh:chats-hide', function () { chHide(); });
  // A page opened at the front door opens on Chats; a chat's or a page's own address opens that, and with
  // `chats=1` the list over it, held while what it names opens.
  if (chFrontDoor()) chShow(true);
  else if (/[?&]chats=1(&|$)/.test(location.search)) { chShow(true); CH.hold = Date.now(); }
  // Kept fresh while it is on the screen: jobs' minutes move.
  setInterval(function () { if (CH.on && !document.hidden) chAsk(); }, 60000);
}());

export { chCard, chHide, chShow };

/* chat_busy_for (`rouh/first_known.py`): how long, in words, and kept true while the list stays open. */
/** @param {number} from */
function knownBusyWords(from) {
  var mins = Math.floor((Date.now() - from) / 60000);
  return 'Working, ' + (mins < 1 ? 'under a minute' : mins + ' min');
}
setInterval(function () {
  Array.prototype.forEach.call(document.querySelectorAll('.kn-busy-for[data-from]'), function (/** @type {HTMLElement} */ n) {
    var words = knownBusyWords(Number(n.getAttribute('data-from')) || Date.now());
    if (n.textContent !== words) n.textContent = words;
  });
}, 30000);
