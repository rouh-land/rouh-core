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
 * Each row: the chat's name and its state ("needs you" in yellow, "working", "done" in green), then its
 * 📁 task, or "not filed", with the first line of its last message after it. A chat's sub-chats are folded
 * under it with their count ("↳ 12 sub-chats"), and open with one press. General is named General.
 *
 * Read from `GET /api/chathome` (`rouh/chathome.py`) while the list is on the screen, and again when the
 * chats change (`rouh:chats`, from `applyChats`), never in the background (`rouh/background_guard.py`).
 * Opening any chat, here or anywhere else, puts the list away (`rouh:chat-opened`); "‹ Chats" at a chat's
 * head (`#chatsBack`) brings it back.
 */
import { $, el } from 'app/helpers.js';
import { shared } from 'app/shared.js';
import { narrow, setPane } from 'app/controls.js';
import { CHATS, chatShow, hintPut } from 'app/chats.js';
import { findShow } from 'app/search.js';

var CH_WORDS = { working: 'working', needs: 'needs you', done: 'done' };

/** @type {{ data: any, asked: boolean, again: boolean, timer: any, open: Record<string, boolean>, on: boolean, from: string }} */
var CH = { data: null, asked: false, again: false, timer: null, open: {}, on: false, from: '' };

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
  if (!CH.on) return;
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

/** One row of the list. @param {any} c @param {boolean} sub */
function chRow(c, sub) {
  var b = el('button', 'chm-row' + (sub ? ' chm-sub' : ''));
  b.type = 'button';
  b.setAttribute('role', 'listitem');
  b.setAttribute('data-chat', c.id);
  if (sub) b.appendChild(el('span', 'chm-hook'));
  var main = el('span', 'chm-main');
  var top = el('span', 'chm-top');
  // The chat every Rouh begins with is General, whatever it was titled (Petar: "That must be the general
  // chat, but it is not labeled so").
  var title = c.general ? 'General' : (c.title || 'New chat');
  top.appendChild(el('span', 'chm-title', title));
  var state = (CHATS && CHATS.answering && CHATS.answering.indexOf(c.id) >= 0 && !c.state) ? 'working' : c.state;
  if (state) top.appendChild(el('span', 'chm-state chm-s-' + state, CH_WORDS[state] || state));
  else top.appendChild(el('span', 'chm-when', chWhen(c.updated_at)));
  main.appendChild(top);
  // Its task, or "not filed", and then how its last message begins.
  var line = el('span', 'chm-line');
  var filed = chFiled(c);
  if (filed) {
    var tag = el('span', 'chm-tag', '📁 ' + filed);
    tag.title = 'Filed in task ' + filed;
    line.appendChild(tag);
  } else if (!c.general) {
    var loose = el('span', 'chm-tag chm-loose', 'not filed');
    loose.title = 'Not filed in any task. File it from the chat\'s menu, or Rouh files it when it belongs to one.';
    line.appendChild(loose);
  }
  if (c.jobs && c.jobs.n) {
    var since = c.jobs.since && CH.data ? CH.data.now - c.jobs.since : 0;
    line.appendChild(el('span', 'chm-tag chm-job',
      c.jobs.n + (c.jobs.n === 1 ? ' job' : ' jobs') + (since > 0 ? ' · ' + chSpan(since) : '')));
  }
  if (c.last) line.appendChild(el('span', 'chm-last', (c.last_role === 'user' ? 'You: ' : '') + c.last));
  if (line.firstChild) main.appendChild(line);
  b.appendChild(main);
  b.addEventListener('click', function () { chOpen(c.id); });
  return b;
}

/** The fold under a chat with sub-chats: "↳ 12 sub-chats", and "Fold the sub-chats" once open.
    @param {string} id @param {number} n */
function chFold(id, n) {
  var open = !!CH.open[id];
  var b = el('button', 'chm-fold');
  b.type = 'button';
  b.setAttribute('aria-expanded', open ? 'true' : 'false');
  b.appendChild(el('span', 'chm-hook'));
  b.appendChild(el('span', '', open ? 'Fold the ' + n + ' sub-chats' : n + (n === 1 ? ' sub-chat' : ' sub-chats')));
  b.addEventListener('click', function () {
    CH.open[id] = !CH.open[id];
    chPaint();
  });
  return b;
}

function chPaint() {
  var d = CH.data, list = $('chomeList');
  if (!d || !list) return;
  var rows = d.chats || [], kids = /** @type {Record<string, any[]>} */ ({}), ids = {};
  rows.forEach(function (/** @type {any} */ c) { ids[c.id] = true; });
  rows.forEach(function (/** @type {any} */ c) {
    if (c.parent && ids[c.parent]) (kids[c.parent] = kids[c.parent] || []).push(c);
  });
  list.textContent = '';
  rows.forEach(function (/** @type {any} */ c) {
    if (c.parent && ids[c.parent]) return;
    var group = el('div', 'chm-group');
    group.appendChild(chRow(c, false));
    var mine = kids[c.id] || [];
    if (mine.length) {
      group.appendChild(chFold(c.id, mine.length));
      if (CH.open[c.id]) mine.forEach(function (k) { group.appendChild(chRow(k, true)); });
    }
    list.appendChild(group);
  });
  if (!rows.length) {
    var none = el('div', 'chm-empty');
    none.appendChild(el('p', 'chm-empty-head', 'No chats yet'));
    none.appendChild(el('p', '', 'Type below to start one. Every chat is still Rouh, and it remembers the others.'));
    list.appendChild(none);
  }
}

/** @param {string} id */
function chOpen(id) {
  chHide();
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
    document.documentElement.classList.add('chats-list');
    chBox(true);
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
      setTimeout(function () { if (CH.on && narrow()) setPane('chat'); }, 0);
    }
  }
  chAsk();
}

function chHide() {
  if (!CH.on) return;
  CH.on = false;
  document.documentElement.classList.remove('chats-list');
  chBox(false);
}

(function () {
  $('chomeFind').addEventListener('click', function () { findShow(true, 'chat'); });
  var back = $('chatsBack');
  if (back) back.addEventListener('click', function () { chShow(); });
  // Another chat opened, from here or from anywhere (search, the menu, a link): the list gives way. The
  // chat the page starts on, sent while the list is the home, is the one it was entered from.
  document.addEventListener('rouh:chat-opened', function (e) {
    if (!CH.on) return;
    var id = /** @type {CustomEvent} */ (e).detail.id;
    if (!CH.from) { CH.from = id; return; }
    if (id !== CH.from) chHide();
  });
  // A chat opened on purpose, from a row, Search or a link, even the one already open behind the list.
  document.addEventListener('rouh:chat-wanted', function () { if (CH.on && CH.from) chHide(); });
  // The chat the box started is open, with what was typed in it.
  document.addEventListener('rouh:chats-list-done', chHide);
  // A voice conversation is the chat's: it is had in the chat on the screen, so the list shows it.
  var talk = $('micBtn');
  if (talk) talk.addEventListener('click', function () { chHide(); }, true);
  document.addEventListener('rouh:chats', chSoon);
  // A page opened at the front door opens on Chats; a chat's or a page's own address opens that.
  if (chFrontDoor()) chShow(true);
  // Kept fresh while it is on the screen: jobs' minutes move.
  setInterval(function () { if (CH.on && !document.hidden) chAsk(); }, 60000);
}());

export { chHide, chShow };
