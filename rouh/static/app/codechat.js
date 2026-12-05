/* The chat's Claude Code session, at the message box (rouh/claude_code_chats.py; Petar, 4 December 2026,
 * task 216: what Hermes and OpenClaw have and Rouh's code run chat did not).
 *
 * - How full it is, as a 3 px line on the top edge of the box (`#ccLine`), only in a chat answered by Claude
 *   Code, filled to the share of the conversation Claude Code holds (Petar, 5 December 2026: the line over
 *   the box that said "Claude Code · Opus 5.5 · 36% full" took room; the model and Claude Code are on the
 *   chat's detailed debug page). Hover, or a tap on a phone, says "36% full" and how many tokens. From 80%
 *   full the line and its words are in the warning colour, and the words carry a Shorten button that sends
 *   /compact (a command sent while an answer is being written waits for it to end, rouh/claude_code_chats.py
 *   `steer_in`); at 100% Claude Code shortens it by itself. A session not started yet says "new session".
 * - The chat's commands, for the slash list over the box (`ccCommands`, drawn by app/easy_start.js): the
 *   server's own list (`claude_code_chats.COMMANDS`), so a command and its words are written in one place.
 *
 * The server says it on `ready` and `chat_switched` (the field `claude_code`) and after every answer (the
 * message `claude_code`), each for one chat (app/socket.js hands them here). A leaf module: it imports only
 * app/helpers.js, so it can be imported anywhere in the chain (app.js).
 *
 * Design: designs/code-run-chat/ (full tier).
 */
import { $, el } from 'app/helpers.js';

/** @typedef {{name: string, arg: string, says: string}} CcCommand */
/** @typedef {{on: boolean, model?: string, model_name?: string, effort?: string, session?: string, used?: number,
 *    window?: number, usd?: number, answers?: number, commands?: CcCommand[]}} CcLine */

/** What each chat's line says, by chat id, and the chat on this tab. */
var CC = { /** @type {Record<string, CcLine>} */ by: {}, chat: '' };
/** The share at which the line warns and its words offer Shorten. */
var FULL = 80;

/** @param {number} n */
function k(n) {
  return n >= 10000 ? Math.round(n / 1000) + 'k' : n >= 1000 ? (n / 1000).toFixed(1) + 'k' : String(n);
}

/** The line for the chat on this tab, or null when it is not answered by Claude Code. @returns {CcLine | null} */
function ccNow() {
  var got = CC.by[CC.chat];
  return got && got.on ? got : null;
}

/** The commands the slash list offers in this chat: none unless Claude Code answers it. @returns {CcCommand[]} */
function ccCommands() {
  var now = ccNow();
  return now && Array.isArray(now.commands) ? now.commands : [];
}

/** The words over the line: open while pinned by a press, and on a desk while the pointer is over it. */
function popOpen(/** @type {boolean} */ open) {
  var edge = $('ccLine'), btn = $('ccEdgeBtn');
  if (!edge || !btn) return;
  edge.classList.toggle('open', open);
  btn.setAttribute('aria-expanded', open ? 'true' : 'false');
}

function draw() {
  var edge = $('ccLine'), btn = $('ccEdgeBtn'), pop = $('ccPop');
  if (!edge || !btn || !pop) return;
  var now = ccNow();
  edge.hidden = !now;
  pop.textContent = '';
  if (!now) { popOpen(false); return; }
  var used = Number(now.used || 0), window_ = Number(now.window || 0);
  var share = window_ ? Math.min(100, Math.round(100 * used / window_)) : 0;
  var full = !!window_ && share >= FULL;
  edge.classList.toggle('full', full);
  var fill = /** @type {HTMLElement | null} */ (edge.querySelector('.cc-edge-line i'));
  if (fill) fill.style.width = share + '%';
  var says = !window_ ? 'New session' : share + '% full' + (full ? ', nearly full' : '');
  btn.setAttribute('aria-label', 'This chat: ' + says.toLowerCase() + '. Press for more');
  pop.appendChild(el('span', 'cc-share', says));
  if (window_) pop.appendChild(el('span', 'cc-tokens', k(used) + ' of ' + k(window_) + ' tokens in this chat\'s Claude Code session'));
  else pop.appendChild(el('span', 'cc-tokens', 'the next message starts this chat\'s Claude Code session'));
  if (full) {
    var b = el('button', 'cc-shorten', 'Shorten');
    b.type = 'button';
    b.title = 'Shorten the conversation Claude Code holds, keeping a summary (/compact)';
    b.addEventListener('click', function () { popOpen(false); ccSend('/compact'); });
    pop.appendChild(b);
  }
}

(function wire() {
  var edge = $('ccLine'), btn = $('ccEdgeBtn');
  if (!edge || !btn) return;
  btn.addEventListener('click', function () { popOpen(!edge.classList.contains('open')); });
  // A press anywhere else, or Escape, closes the words a press opened.
  document.addEventListener('pointerdown', function (e) {
    if (edge.classList.contains('open') && !edge.contains(/** @type {Node} */ (e.target))) popOpen(false);
  }, true);
  window.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape' || !edge.classList.contains('open')) return;
    e.preventDefault();
    e.stopPropagation();
    popOpen(false);
    btn.focus();
  }, true);
})();

/** A command sent as the person would send it: typed into the box and sent. @param {string} words */
function ccSend(words) {
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  var form = /** @type {HTMLFormElement | null} */ ($('composer'));
  if (!box || !form) return;
  box.value = words;
  form.requestSubmit();
  // The box is empty again: anything that follows its words (the slash list) hears so.
  box.dispatchEvent(new Event('input', { bubbles: true }));
}

/** What the server said of a chat's line: on `ready`, `chat_switched` and `claude_code` (app/socket.js).
    @param {string} kind @param {any} m */
function ccHeard(kind, m) {
  if (!m) return;
  if (kind === 'ready') {
    CC.chat = String(m.session_id || '');
    if (m.claude_code) CC.by[CC.chat] = m.claude_code;
  } else if (kind === 'chat_switched') {
    var row = m.chat;
    CC.chat = String((row && typeof row === 'object' ? row.id : row) || CC.chat);
    if (m.claude_code) CC.by[CC.chat] = m.claude_code;
  } else if (kind === 'claude_code') {
    var chat = String(m.chat || CC.chat);
    var keep = /** @type {any} */ (Object.assign({}, m));
    delete keep.type; delete keep.chat; delete keep.turn_id;
    CC.by[chat] = keep;
  }
  draw();
}

export { ccCommands, ccHeard, ccNow, ccSend };
