/* The chat's Claude Code session, at the message box (rouh/claude_code_chats.py; Petar, 4 December 2026,
 * task 216: what Hermes and OpenClaw have and Rouh's code run chat did not).
 *
 * - The session line, over the box (`#ccLine`), only in a chat answered by Claude Code: the model, how full
 *   the conversation Claude Code holds is, and what the session has cost at list prices (the plan pays, so
 *   nothing is billed per message). From 80% full it says "nearly full" in the warning colour, with a
 *   Shorten button that sends /compact (a command sent while an answer is being written waits for it to end,
 *   rouh/claude_code_chats.py `steer_in`). A session not started yet says "new session" and $0.00.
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
/** The share at which the line warns and offers Shorten. */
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

function draw() {
  var line = $('ccLine');
  if (!line) return;
  var now = ccNow();
  line.textContent = '';
  line.hidden = !now;
  if (!now) return;
  var used = Number(now.used || 0), window_ = Number(now.window || 0);
  var share = window_ ? Math.min(100, Math.round(100 * used / window_)) : 0;
  line.classList.toggle('full', !!window_ && share >= FULL);
  // "Claude Code ·" and the model's name; on a phone only the name, which ends in an ellipsis when long.
  line.appendChild(el('span', now.model_name ? 'cc-brand' : 'cc-brand solo', now.model_name ? 'Claude Code ·' : 'Claude Code'));
  if (now.model_name) {
    var name = el('span', 'cc-name', now.model_name);
    name.title = 'Claude Code · ' + now.model_name;
    line.appendChild(name);
  }
  if (!window_) {
    // A session not started yet: its price is said too, $0.00, never left out.
    line.appendChild(el('span', 'cc-new', 'new session'));
    line.appendChild(el('span', 'cc-usd', '$' + Number(now.usd || 0).toFixed(2) + ' at list prices'));
    return;
  }
  var meter = el('span', 'cc-meter');
  meter.title = k(used) + ' of ' + k(window_) + ' tokens in the conversation Claude Code holds';
  var bar = el('span', 'cc-bar');
  bar.setAttribute('aria-hidden', 'true');
  var fill = el('i', '');
  fill.style.width = share + '%';
  bar.appendChild(fill);
  meter.appendChild(bar);
  meter.appendChild(el('span', 'cc-share', share + '% full' + (share >= FULL ? ', nearly full' : '')));
  line.appendChild(meter);
  var usd = el('span', 'cc-usd', '$' + Number(now.usd || 0).toFixed(2) + ' at list prices');
  usd.title = 'What this session would cost at list prices. Your Claude plan pays for it, so nothing is billed per message.';
  line.appendChild(usd);
  if (share >= FULL) {
    var b = el('button', 'cc-shorten', 'Shorten');
    b.type = 'button';
    b.title = 'Shorten the conversation Claude Code holds, keeping a summary (/compact)';
    b.addEventListener('click', function () { ccSend('/compact'); });
    line.appendChild(b);
  }
}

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
