/* Chats, the home (Petar, 17 December 2026, card 3056; designs/chats-first/ has the design).
 *
 * The first thing on a phone and the left column at a desk is the list of every chat, newest first:
 * "Needs you · N" above it, a sub-chat under its parent with ↳, a task's chats tagged 📁 with the task's
 * number and name and never moved out of the list, a state on each row (working, needs you, done) and
 * "1 job · 6 min" while a job of it runs. The box at the foot, "New chat…", always starts a new chat;
 * pressing a row is the one way to carry an old one on. General is one chat among the others.
 *
 * Read from `GET /api/chathome` (`rouh/chathome.py`) while the list is on the screen, and again when
 * the chats change (`rouh:chats`, from `applyChats`), never in the background (`rouh/background_guard.py`).
 * Under 900 px it covers the page, above the bar at the foot, until a chat is opened; the chat's
 * "‹ Chats" (`#chatsBack`) brings it back. At a desk it is a column of its own left of the page.
 */
import { $, el } from 'app/helpers.js';
import { narrow, setPane } from 'app/controls.js';
import { CHATS, chatShow } from 'app/chats.js';
import { goToAddress, newChatSaying } from 'app/cards.js';
import { findShow } from 'app/search.js';

/** How many sub-chats a parent shows before "+N more sub-chats". */
var CH_SUBS = 3;
/** How many of what needs the person the strip names before "+N more". */
var CH_NAMED = 2;
var CH_WORDS = { working: 'working', needs: 'needs you', done: 'done' };

/** @type {{ data: any, asked: boolean, again: boolean, timer: any, open: Record<string, boolean>, on: boolean }} */
var CH = { data: null, asked: false, again: false, timer: null, open: {}, on: false };

/** Whether the list is on the screen: always at a desk, on a phone while it covers the page. */
function chShown() {
  return !narrow() || CH.on;
}

/** @param {number} secs */
function chSpan(secs) {
  var min = Math.max(1, Math.round(secs / 60));
  if (min < 60) return min + ' min';
  var h = Math.floor(min / 60), m = min % 60;
  return h + ' h' + (m ? ' ' + m + ' min' : '');
}

/** @param {number} at */
function chWhen(at) {
  if (!at) return '';
  var d = new Date(at * 1000), now = new Date();
  if (d.toDateString() === now.toDateString()) {
    return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
  }
  var days = (now.getTime() - d.getTime()) / 86400000;
  if (days < 6) return d.toLocaleDateString(undefined, { weekday: 'short' });
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
}

/** Whether this page was opened at the front door, `/`, itself or sent on from it to the Guide. */
function chFrontDoor() {
  var path = location.pathname;
  if (path === '/' || path === '') return true;
  var nav = /** @type {any} */ (performance.getEntriesByType && performance.getEntriesByType('navigation')[0]);
  return !!nav && nav.redirectCount > 0 && path.indexOf('/guide') === 0;
}

function chAsk() {
  if (!chShown()) return;
  if (CH.asked) { CH.again = true; return; }
  CH.asked = true;
  fetch('/api/chathome', { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (d) { if (d) { CH.data = d; chPaint(); } })
    .catch(function () {})
    .then(function () {
      CH.asked = false;
      if (CH.again) { CH.again = false; chSoon(); }
    });
}

function chSoon() {
  clearTimeout(CH.timer);
  CH.timer = setTimeout(chAsk, 250);
}

/** One row of the list. @param {any} c @param {boolean} sub */
function chRow(c, sub) {
  var b = el('button', 'chm-row' + (sub ? ' chm-sub' : ''));
  b.type = 'button';
  b.setAttribute('data-chat', c.id);
  if (CHATS && CHATS.active === c.id) b.setAttribute('aria-current', 'true');
  if (sub) b.appendChild(el('span', 'chm-hook'));
  var main = el('span', 'chm-main');
  var top = el('span', 'chm-top');
  // The chat every Rouh begins with is named in the list as its own head names it until it is renamed.
  var title = c.title || 'New chat';
  if (c.general && /^(\S+\s)?New chat$/.test(title)) title = 'General Chat';
  top.appendChild(el('span', 'chm-title', title));
  var state = (CHATS && CHATS.answering && CHATS.answering.indexOf(c.id) >= 0 && !c.state) ? 'working' : c.state;
  if (state) top.appendChild(el('span', 'chm-state chm-s-' + state, CH_WORDS[state] || state));
  else top.appendChild(el('span', 'chm-when', chWhen(c.updated_at)));
  main.appendChild(top);
  if (c.last) main.appendChild(el('span', 'chm-last', (c.last_role === 'user' ? 'You: ' : '') + c.last));
  var tags = el('span', 'chm-tags');
  if (c.number != null && c.task_title && !sub) {
    tags.appendChild(el('span', 'chm-tag', '📁 ' + c.number + ' ' + c.task_title));
  }
  if (c.jobs && c.jobs.n) {
    var since = c.jobs.since && CH.data ? CH.data.now - c.jobs.since : 0;
    tags.appendChild(el('span', 'chm-tag chm-job',
      c.jobs.n + (c.jobs.n === 1 ? ' job' : ' jobs') + (since > 0 ? ' · ' + chSpan(since) : '')));
  }
  if (tags.firstChild) main.appendChild(tags);
  b.appendChild(main);
  b.addEventListener('click', function () { chOpen(c.id); });
  return b;
}

function chPaint() {
  var d = CH.data, list = $('chomeList'), strip = $('chomeNeeds');
  if (!d || !list || !strip) return;
  // What needs the person: named, the first two, and the rest on the Decisions page.
  strip.textContent = '';
  var needs = d.needs || [], count = d.needs_count || 0;
  strip.hidden = !count;
  if (count) {
    strip.appendChild(el('span', 'chm-needs-n', 'Needs you · ' + count));
    needs.slice(0, CH_NAMED).forEach(function (n) {
      var b = el('button', 'chm-need', n.name);
      b.type = 'button';
      b.addEventListener('click', function () {
        if (n.chat) chOpen(n.chat);
        else { chHide(); goToAddress(n.href || '/decisions'); }
      });
      strip.appendChild(b);
    });
    if (count > CH_NAMED) {
      var more = el('button', 'chm-need-more', '+' + (count - CH_NAMED) + ' more');
      more.type = 'button';
      more.addEventListener('click', function () { chHide(); goToAddress('/decisions'); });
      strip.appendChild(more);
    }
  }
  // The list: every chat, newest first, each with its sub-chats under it.
  var rows = d.chats || [], kids = /** @type {Record<string, any[]>} */ ({}), ids = {};
  rows.forEach(function (/** @type {any} */ c) { ids[c.id] = true; });
  rows.forEach(function (/** @type {any} */ c) {
    if (c.parent && ids[c.parent]) (kids[c.parent] = kids[c.parent] || []).push(c);
  });
  var keep = list.scrollTop;
  list.textContent = '';
  rows.forEach(function (/** @type {any} */ c) {
    if (c.parent && ids[c.parent]) return;
    list.appendChild(chRow(c, false));
    var mine = kids[c.id] || [];
    var shown = CH.open[c.id] ? mine : mine.slice(0, CH_SUBS);
    shown.forEach(function (k) { list.appendChild(chRow(k, true)); });
    if (mine.length > shown.length) {
      var more = el('button', 'chm-more', '+' + (mine.length - shown.length) + ' more sub-chats');
      more.type = 'button';
      more.addEventListener('click', function () { CH.open[c.id] = true; chPaint(); });
      list.appendChild(more);
    }
  });
  if (!rows.length) {
    var none = el('div', 'chm-empty');
    none.appendChild(el('p', 'chm-empty-head', 'No chats yet'));
    none.appendChild(el('p', '', 'Type below to start one. Every chat is still Rouh, and it remembers the others.'));
    list.appendChild(none);
  }
  list.scrollTop = keep;
}

/** @param {string} id */
function chOpen(id) {
  chHide();
  chatShow(id);
}

function chShow() {
  if (!narrow()) return;
  CH.on = true;
  document.documentElement.classList.add('chome-on');
  chAsk();
}

function chHide() {
  if (!CH.on) return;
  CH.on = false;
  document.documentElement.classList.remove('chome-on');
}

(function () {
  var home = el('aside', 'chome');
  home.id = 'chome';
  home.setAttribute('aria-label', 'Chats');
  home.innerHTML = '<header class="chome-head"><h1 class="chome-h">Chats</h1>'
    + '<button id="chomeFind" class="chome-act" type="button" aria-label="Search" title="Search every chat, task and page">'
    + '<svg viewBox="0 0 24 24" width="19" height="19" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/></svg></button>'
    + '<button id="chomeNew" class="chome-act" type="button" aria-label="New chat" title="Start a new chat">'
    + '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg></button>'
    + '</header>'
    + '<div id="chomeNeeds" class="chm-needs" role="group" aria-label="What needs you" hidden></div>'
    + '<div id="chomeList" class="chm-list" role="list" aria-label="Every chat, newest first"></div>'
    + '<form id="chomeBox" class="chm-box"><label class="chm-box-label" for="chomeWords">New chat</label>'
    + '<textarea id="chomeWords" rows="1" placeholder="New chat…"></textarea>'
    + '<button id="chomeGo" class="chm-go" type="submit" aria-label="Start this chat" title="Start a new chat with these words">'
    + '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M5 12l7-7 7 7"/></svg></button></form>';
  document.body.appendChild(home);

  var words = /** @type {HTMLTextAreaElement} */ ($('chomeWords'));
  var box = /** @type {HTMLFormElement} */ ($('chomeBox'));
  words.addEventListener('input', function () {
    words.style.height = 'auto';
    words.style.height = Math.min(words.scrollHeight, 140) + 'px';
  });
  words.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); box.requestSubmit(); }
  });
  box.addEventListener('submit', function (e) {
    e.preventDefault();
    var said = words.value.trim();
    if (!said) { words.focus(); return; }
    if (!newChatSaying(said)) return;
    words.value = '';
    words.style.height = '';
    chHide();
    if (narrow()) setPane('chat');
  });
  $('chomeNew').addEventListener('click', function () { words.focus(); });
  $('chomeFind').addEventListener('click', function () { chHide(); findShow(true); });
  var back = $('chatsBack');
  if (back) back.addEventListener('click', chShow);

  document.addEventListener('rouh:chats', chSoon);
  window.addEventListener('resize', function () { if (!narrow()) chHide(); chSoon(); });
  // A phone opened at the front door opens on Chats; a chat's or a page's own address opens it. The
  // front door, `/`, is sent on to the Guide beside General (`views.index`, `handholding.on_start`),
  // which stays the content side, one press of the bar away.
  if (narrow() && chFrontDoor()) chShow();
  else chAsk();
  // Kept fresh while it is on the screen: jobs' minutes move.
  setInterval(function () { if (chShown() && !document.hidden) chAsk(); }, 60000);
}());

export { chHide, chShow };
