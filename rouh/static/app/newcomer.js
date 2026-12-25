/* Rouh's page, three genes for somebody using Rouh for the first time (`rouh/newcomer.py`, night 51).
 *
 * Outside the chain, like app/tips.js, and imported by app.js after it. The page is told which are
 * on in `#rouhNewcomer`. (nav_plain, a plain line atop each navigation group, was taken out on
 * 15 December 2026.)
 *
 * - keys_list: ? pressed outside a text box, a terminal or a dialog lists every key Rouh answers
 *   to, and what each does.
 * - search_typos and search_lessons are Search's (`app/search.js`): it reports their use with
 *   `newcomerUsed` from here.
 */
import { $, el, holdHelpLive } from 'app/helpers.js';

/** @type {{on: string[]}} */
var NEW = (function () {
  try {
    var node = document.getElementById('rouhNewcomer');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [] };
  } catch (err) { return { on: [] }; }
}());

/** @param {string} name */
function newcomerOn(name) { return NEW.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} [detail] */
function newcomerUsed(name, detail) {
  fetch('/api/newcomer', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, detail: String(detail || '') }) }).catch(function () {});
}

/* keys_list: ? lists the keys Rouh answers to. */
var MAC = /Mac|iPhone|iPad|iPod/.test(navigator.platform || navigator.userAgent || '');
var CMD = MAC ? '⌘' : 'Ctrl+';

/** @returns {[string, string][]} Each key, and what it does, in the order a newcomer needs them. */
function keysRows() {
  var rows = keysAll();
  // Ctrl+Enter in Start a run's brief, while its switch is on (`rouh/run_desk.py`, start_keys).
  try {
    var desk = JSON.parse((document.getElementById('rouhRunDesk') || {}).textContent || '{}');
    if (Array.isArray(desk.on) && desk.on.indexOf('start_keys') >= 0) {
      rows.splice(5, 0, [CMD + 'Enter', 'In Start a run’s brief: start the run']);
    }
  } catch (err) {}
  // G then a letter, while its switch is on (`rouh/first_bright.py`, go_keys).
  try {
    var bright = JSON.parse((document.getElementById('rouhFirstBright') || {}).textContent || '{}');
    if (Array.isArray(bright.on) && bright.on.indexOf('go_keys') >= 0) {
      rows.splice(2, 0, ['G then G', 'Go to the Guide'], ['G then S', 'Go to Settings'],
        ['G then T', 'Go to the task browser'], ['G then D', 'Go to Decisions'],
        ['G then H', 'Go to Today'], ['G then C', 'Go to the chat box']);
    }
  } catch (err) {}
  return rows;
}

/** @returns {[string, string][]} */
function keysAll() {
  /** @type {[string, string][]} */
  var base = [
    [CMD + 'K', 'Search everything: chats, tasks, pages, runs and Rouh’s own pages'],
    [MAC ? '⌥⌘R' : 'Alt+R', 'Ask Rouh from any screen: what you type or attach starts a new chat, and it opens' + (MAC ? '' : '. If another program opens instead, press Ctrl+Alt+R')],
    [CMD + 'B', 'Show or hide the navigation'],
    [CMD + 'F', 'Find words on the screen: the chat, the canvas and whatever is open over them. Enter for the next, Shift+Enter for the one before, Escape to close'],
    [CMD + 'R', 'Reload Rouh as the newest version, like Reload at the top of the navigation (' + CMD + 'Shift+R is still the browser’s own)'],
    ['Enter', 'Send what you typed'],
    ['Shift+Enter', 'A new line in what you are typing'],
    [CMD + 'Enter', 'Fork the chat: send it as a side chat of its own'],
    ['Ctrl+Shift+Space', 'Start or stop dictation'],
    ['Escape', 'Close what is open over the canvas, one step at a time; while Rouh is answering, stop the answer'],
    ['1 to 4', 'Answer a conflict card with the choice of that number'],
    ['Arrow keys', 'Move between the navigation’s groups, and between the rows of Search'],
    ['?', holdHelpLive() ? 'Explain the next thing you click' : 'This list'],
  ];
  return base.concat(knownKeys());
}

/* The keys the list left out, named too (`rouh/first_known.py`, keys_all): Back and Forward, the Active
   places, Alt+N and Escape for a notice, each only where it is on. */
/** @returns {[string, string][]} */
function knownKeys() {
  var known = window.RouhKnown;
  if (!known || !known.on('keys_all')) return [];
  /** @type {[string, string][]} */
  var more = [
    ['Alt+Left, Alt+Right', 'Back and Forward, to the screen before or after'],
    ['Alt+1 to Alt+9', 'Open what is in that place of Active'],
  ];
  if (known.on('new_chat_key')) more.push(['Alt+N', 'A new chat, ready to type in, from any screen']);
  var handy = window.RouhHandy;
  if (handy && handy.on('copy_key')) more.push(['Alt+C', 'Copy Rouh’s newest answer']);
  if (handy && handy.on('chat_step')) more.push(['Alt+Page Up, Alt+Page Down', 'The chat above or below in your list']);
  if (handy && handy.on('mark_keys')) more.push([CMD + 'B, ' + CMD + 'I', 'Bold or italic, for words selected in the message box']);
  if (known.on('escape_notice')) more.push(['Escape', 'With nothing open, put the newest notice away']);
  return more;
}

function keysDialog() {
  var dlg = /** @type {HTMLDialogElement | null} */ ($('keysDialog'));
  if (dlg) return dlg;
  dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'one-dialog keys-dialog'));
  dlg.id = 'keysDialog';
  dlg.setAttribute('aria-labelledby', 'keysHead');
  var form = el('form', 'keys-form');
  form.setAttribute('method', 'dialog');
  var head = el('h2', null, 'Keys Rouh answers to');
  head.id = 'keysHead';
  form.appendChild(head);
  form.appendChild(el('p', 'hint', 'On a desk’s keyboard. On a phone, every one of these is a button too.'));
  var list = el('dl', 'keys-list');
  keysRows().forEach(function (row) {
    var dt = el('dt');
    dt.appendChild(el('kbd', null, row[0]));
    list.appendChild(dt);
    list.appendChild(el('dd', null, row[1]));
  });
  form.appendChild(list);
  var acts = el('div', 'one-actions');
  var close = el('button', 'ctl small primary', 'Close');
  close.setAttribute('value', 'close');
  acts.appendChild(close);
  form.appendChild(acts);
  dlg.appendChild(form);
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  document.body.appendChild(dlg);
  return dlg;
}

function keysShow() {
  var dlg = keysDialog();
  if (dlg.open) return;
  dlg.showModal();
  newcomerUsed('keys_list', 'opened');
  if (window.RouhKnown && window.RouhKnown.on('keys_all')) window.RouhKnown.used('keys_all', 'opened', knownKeys().length + ' more keys');
}

document.addEventListener('keydown', function (e) {
  if (e.key !== '?' || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
  if (!newcomerOn('keys_list')) return;
  var where = /** @type {Element | null} */ (document.activeElement);
  if (where && where.closest && where.closest('input, textarea, select, dialog, [contenteditable="true"], .one-term-wrap, .web-screen.mine')) return;
  if (document.querySelector('dialog[open]')) return;
  e.preventDefault();
  keysShow();
});

export { keysShow, newcomerOn, newcomerUsed };
