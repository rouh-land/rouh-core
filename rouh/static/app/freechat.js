/* Free Chat (rouh/freechat.py): a chat that looks like any other and is answered by a Claude Code
 * session. Petar, 3 December 2026: "i want users though to have the same interface as normal chat, but
 * behind it should run as a claude code session. we need a separate section for that. a link should say
 * "Free Chat" and we can put it all the way up next to the eye".
 *
 * Everything a chat already does - the messages, the tool lines, the box, Stop and Escape, a reload in
 * the middle of an answer - is the ordinary chat's. What this file adds is only what the engine change
 * needs (the design is designs/free-chat/):
 *
 * - **No link of its own** since 3 December 2026: Claude Code became the default chat (rouh/claude_code_chats.py),
 *   and the Free Chat link beside the eye went. /free still opens the newest free chat, or a new one.
 * - **The strip** (`freeStrip`), in the place of "Included content", only in a free chat: "Claude Code ·
 *   Opus 5.5 · Session 3f2a9c1e carried on", with the section's own list of free chats and New.
 * - **Options**: Chat Options' button opens the free chat's own options in a free chat (`freePop`): the
 *   model, thinking, where it works, what it may do, what it is told, extra instructions and the session.
 *   Each press is saved at once and applies from the next message.
 * - In a free chat the model word, Make a picture, Incognito and "Chat is not set up yet" are not drawn
 *   (`body.chat-free` in app.css): none of them applies to a Claude Code session.
 *
 * - **Each person's own Claude subscription** (Petar, the same day: "I want other people to put their own
 *   subscriptions to use it"): the strip says whether theirs is connected, with Connect while it is not, and
 *   the panel's first part connects it. Connecting is Claude Code's own `claude auth login` in their own
 *   folder on the worker: what it prints is shown here as it is, a small terminal, with its links, and the
 *   line they type goes to its prompt and nowhere else (`accountPaint`). This page never asks for a Claude
 *   password or token and keeps nothing of what passes through.
 *
 * Whether the chat on the screen is a free chat is asked of the server when the chat changes
 * (`GET /api/freechat/<chat>`, one row), never by reading the list in the background. Outside the chain,
 * like app/reading.js, and imported by app.js after it.
 */
import { CHATS, chatById, chatShow, showCrumb } from 'app/chats.js';
import { canvasIsWanted, narrow, sidebarDone } from 'app/controls.js';
import { $, el } from 'app/helpers.js';

/** @typedef {{ id: string, name: string, hint?: string }} Choice */
/** @typedef {{ model: string, effort: string, where: string, may: string, context: boolean, browser: boolean,
 *              extra: string }} FreeOptions */
/** @typedef {{ chat: string, free?: boolean, title?: string, options: FreeOptions, session: string, model_used: string, turns: number,
 *              choices: { models: Choice[], efforts: Choice[], where: Choice[], may: Choice[] },
 *              defaults: FreeOptions }} FreeView */

var FREE = {
  /** The chat looked at last, and what the server said of it (null: not a free chat). */
  chat: '',
  /** @type {FreeView | null} */
  data: null,
  asked: 0,
  /** Chats known to be free, so coming back to one draws its strip at once. @type {Record<string, boolean>} */
  known: {},
  saving: false
};

var link = /** @type {HTMLAnchorElement | null} */ ($('freeChatBtn'));
var strip = $('freeStrip');
var what = $('freeWhat');
var listBtn = $('freeListBtn');
var newBtn = $('freeNewBtn');
var list = $('freeList');
var rows = $('freeRows');
var pop = $('freePop');
var optsBtn = $('readingBtn');
var input = /** @type {HTMLTextAreaElement | null} */ ($('input'));
var connectBtn = $('freeConnectBtn');

/** This person's own Claude subscription, as the server last said it (`GET /api/freechat/account`).
    @type {{ known: boolean, busy: boolean, said: Record<string, any> }} */
var ACCOUNT = { known: false, busy: false, said: {} };

function currentChat() { return String((CHATS && CHATS.active) || ''); }

/** @param {string} id @returns {string} */
function modelName(id) {
  var d = FREE.data;
  var all = d ? d.choices.models : [];
  for (var i = 0; i < all.length; i++) if (all[i].id === id) return all[i].name;
  return id || 'Claude';
}

/** @param {number} at @returns {string} */
function when(at) {
  var s = Math.max(0, Date.now() / 1000 - at);
  if (s < 90) return 'now';
  if (s < 3600) return Math.round(s / 60) + ' min';
  if (s < 86400) return Math.round(s / 3600) + ' h';
  if (s < 2 * 86400) return 'yesterday';
  return new Date(at * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
}

/* ---------- which chat is on the screen ------------------------------------------------- */

/** @param {boolean} on */
function mark(on) {
  document.body.classList.toggle('chat-free', on);
  if (strip) strip.hidden = !on;
  if (link) {
    if (on) link.setAttribute('aria-current', 'page'); else link.removeAttribute('aria-current');
  }
  if (input) {
    if (on) {
      if (!input.hasAttribute('data-free-was')) input.setAttribute('data-free-was', input.getAttribute('aria-label') || '');
      input.setAttribute('aria-label', 'Message to Claude Code');
      input.placeholder = 'Message to Claude Code';
    } else if (input.hasAttribute('data-free-was')) {
      input.setAttribute('aria-label', input.getAttribute('data-free-was') || 'Message to Rouh');
      input.removeAttribute('data-free-was');
      input.placeholder = '';
    }
  }
  if (!on) { openPop(false); openList(false); }
}

/** @param {string} chat */
function load(chat) {
  FREE.chat = chat;
  var asked = ++FREE.asked;
  if (!chat) { FREE.data = null; mark(false); return; }
  if (FREE.known[chat] === false) { FREE.data = null; mark(false); return; }
  fetch('/api/freechat/' + encodeURIComponent(chat), { credentials: 'same-origin' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (d) {
      if (asked !== FREE.asked || FREE.chat !== chat) return;
      if (d && d.free === false) d = null;
      FREE.known[chat] = !!d;
      FREE.data = d;
      mark(!!d);
      if (d) { paintStrip(); if (pop && !pop.hidden) paintPop(); retitle(chat, d.title || ''); if (!ACCOUNT.known) accountAsk('status'); }
    })
    .catch(function () { FREE.chat = ''; });
}

/* A free chat is named after its first message as that message is answered (rouh/freechat.py). It is in no
   list of chats, which is where the head learns a new name, so the name is taken from here.
   @param {string} chat @param {string} title */
function retitle(chat, title) {
  var row = title ? chatById(chat) : null;
  if (!row || row.title === title) return;
  row.title = title;
  showCrumb();
}

/* ---------- the strip ------------------------------------------------------------------- */

function paintStrip() {
  var d = FREE.data;
  if (!what || !d) return;
  what.textContent = '';
  var off = ACCOUNT.known && !ACCOUNT.said.connected && ACCOUNT.said.connection !== 'rouh';
  var dot = el('span', 'fc-dot' + (off || !d.session ? ' fc-dot-new' : ''));
  dot.setAttribute('aria-hidden', 'true');
  what.appendChild(dot);
  what.appendChild(el('b', '', 'Claude Code'));
  var said = ' · ' + (off ? 'Your Claude subscription is not connected'
    : modelName(d.options.model) + ' · ' +
      (d.session ? 'Session ' + d.session.slice(0, 8) + ' carried on' : 'Starts with your first message'));
  what.appendChild(document.createTextNode(said));
  if (connectBtn) connectBtn.hidden = !off;
}

/** @param {boolean} on */
function openList(on) {
  if (!list || !listBtn) return;
  list.hidden = !on;
  listBtn.setAttribute('aria-expanded', on ? 'true' : 'false');
  if (on) fillList();
}

function fillList() {
  if (!rows) return;
  rows.textContent = '';
  rows.appendChild(el('p', 'fc-list-wait', 'Finding your free chats…'));
  fetch('/api/freechat', { credentials: 'same-origin' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (d) {
      if (!rows) return;
      rows.textContent = '';
      var chats = (d && d.chats) || [];
      var head = $('freeListHead');
      if (head) head.textContent = chats.length === 1 ? '1 free chat' : chats.length + ' free chats, newest first';
      var add = el('button', 'fc-row fc-row-new');
      add.type = 'button';
      add.appendChild(el('span', 'fc-row-t', '+ New free chat'));
      add.addEventListener('click', function () { openList(false); startNew(); });
      rows.appendChild(add);
      chats.forEach(function (/** @type {{id: string, title: string, at: number}} */ c) {
        FREE.known[c.id] = true;
        var b = el('button', 'fc-row');
        b.type = 'button';
        if (c.id === currentChat()) b.setAttribute('aria-current', 'true');
        b.appendChild(el('span', 'fc-row-t', c.title));
        b.appendChild(el('span', 'fc-row-w', when(c.at)));
        b.addEventListener('click', function () { openList(false); chatShow(c.id); });
        rows.appendChild(b);
      });
    })
    .catch(function () {
      if (rows) { rows.textContent = ''; rows.appendChild(el('p', 'fc-list-wait', 'The list could not be read. Try again.')); }
    });
}

function startNew() {
  if (newBtn) newBtn.setAttribute('aria-busy', 'true');
  fetch('/api/freechat', { method: 'POST', credentials: 'same-origin',
                           headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ start: true }) })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (d) {
      if (d && d.chat) { FREE.known[d.chat] = true; chatShow(d.chat); if (input) input.focus(); }
    })
    .finally(function () { if (newBtn) newBtn.removeAttribute('aria-busy'); });
}

/* The link beside the eye: the newest free chat, or a new one. A Cmd-click is the browser's. */
function openSection() {
  fetch('/api/freechat', { credentials: 'same-origin' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (d) {
      var chats = (d && d.chats) || [];
      if (chats.length) { FREE.known[chats[0].id] = true; chatShow(chats[0].id); }
      else startNew();
    })
    .catch(function () { location.href = '/free'; });
}

/* ---------- the options ----------------------------------------------------------------- */

/** @param {string} key @param {Choice[]} items @param {string} now @param {string} label */
function seg(key, items, now, label) {
  var f = el('fieldset', 'fc-field');
  f.appendChild(el('legend', '', label));
  var box = el('div', 'fc-seg');
  items.forEach(function (it) {
    var l = el('label');
    var inp = /** @type {HTMLInputElement} */ (el('input'));
    inp.type = 'radio';
    inp.name = 'fc-' + key;
    inp.value = it.id;
    inp.checked = it.id === now;
    inp.addEventListener('change', function () { save(/** @type {any} */ ({ [key]: it.id })); });
    l.appendChild(inp);
    l.appendChild(el('span', '', it.name));
    box.appendChild(l);
  });
  f.appendChild(box);
  var cur = items.filter(function (it) { return it.id === now; })[0];
  if (cur && cur.hint) f.appendChild(el('p', 'fc-hint', cur.hint));
  return f;
}

/** @param {'context' | 'browser'} key @param {string} label @param {string} sub */
function toggle(key, label, sub) {
  var d = FREE.data;
  var on = !!(d && d.options[key]);
  var b = el('button', 'fc-sw');
  b.type = 'button';
  b.setAttribute('role', 'switch');
  b.setAttribute('aria-checked', on ? 'true' : 'false');
  b.appendChild(el('span', 'fc-sw-k'));
  var t = el('span', 'fc-sw-t');
  t.appendChild(el('span', '', label));
  t.appendChild(el('span', 'fc-hint', sub));
  b.appendChild(t);
  b.addEventListener('click', function () { save(/** @type {any} */ ({ [key]: !on })); });
  return b;
}

function paintPop() {
  var d = FREE.data;
  if (!pop || !d) return;
  var focused = document.activeElement && pop.contains(document.activeElement) ? document.activeElement : null;
  var focusKey = focused ? (focused.getAttribute('name') || '') + '|' + (/** @type {any} */ (focused).value || focused.textContent) : '';
  var scroll = pop.querySelector('.fc-pop-body');
  var y = scroll ? scroll.scrollTop : 0;
  pop.textContent = '';
  var head = el('div', 'fc-pop-head');
  var h = el('h2', '', 'Free Chat options');
  h.id = 'freePopHead';
  h.tabIndex = -1;
  head.appendChild(h);
  var reset = el('button', 'fc-btn', 'Defaults');
  reset.type = 'button';
  reset.addEventListener('click', function () { save({ reset: true }); });
  head.appendChild(reset);
  pop.appendChild(head);

  var body = el('div', 'fc-pop-body');
  body.appendChild(accountPaint());
  var left = el('div', 'fc-col'), right = el('div', 'fc-col');
  left.appendChild(seg('model', d.choices.models, d.options.model, 'Model'));
  left.appendChild(seg('effort', d.choices.efforts, d.options.effort, 'Thinking'));
  left.appendChild(seg('where', d.choices.where, d.options.where, 'Works in'));
  left.appendChild(seg('may', d.choices.may, d.options.may, 'May'));
  var tells = el('fieldset', 'fc-field');
  tells.appendChild(el('legend', '', 'Tells it'));
  tells.appendChild(toggle('context', 'Who I am and Rouh\'s rules', 'your name, the time, your rules for agents'));
  tells.appendChild(toggle('browser', 'A headless browser', 'to read and test web pages'));
  right.appendChild(tells);
  var extra = el('fieldset', 'fc-field');
  var lg = el('legend');
  var lab = el('label', '', 'Extra instructions');
  lab.htmlFor = 'freeExtra';
  lg.appendChild(lab);
  extra.appendChild(lg);
  var ta = /** @type {HTMLTextAreaElement} */ (el('textarea', 'fc-extra'));
  ta.id = 'freeExtra';
  ta.rows = 3;
  ta.placeholder = 'Anything it should always keep to in this chat';
  ta.value = d.options.extra || '';
  ta.addEventListener('change', function () { save({ extra: ta.value }); });
  extra.appendChild(ta);
  right.appendChild(extra);
  var ses = el('fieldset', 'fc-field');
  ses.appendChild(el('legend', '', 'Session'));
  var line = el('div', 'fc-session');
  if (d.session) {
    line.appendChild(document.createTextNode('Carried on: '));
    line.appendChild(el('code', '', d.session.slice(0, 8)));
    var fresh = el('button', 'fc-btn', 'Start a fresh session');
    fresh.type = 'button';
    fresh.addEventListener('click', function () { save({ fresh: true }); });
    line.appendChild(fresh);
  } else {
    line.appendChild(el('span', '', 'None yet: your next message starts one.'));
  }
  ses.appendChild(line);
  ses.appendChild(el('p', 'fc-hint', 'A change here applies from your next message.'));
  right.appendChild(ses);
  body.appendChild(left);
  body.appendChild(right);
  pop.appendChild(body);

  var foot = el('div', 'fc-pop-foot');
  foot.appendChild(el('span', 'fc-said', FREE.saving ? 'Saving…' : 'Saved as you choose'));
  // On a phone the options are taller than the room over the box: the foot says there is more.
  foot.appendChild(el('span', 'fc-more', '· scroll for more'));
  var done = el('button', 'fc-btn', 'Done');
  done.type = 'button';
  done.addEventListener('click', function () { openPop(false); if (optsBtn) optsBtn.focus(); });
  foot.appendChild(done);
  pop.appendChild(foot);
  var again = pop.querySelector('.fc-pop-body');
  if (again) again.scrollTop = y;
  if (focusKey) {
    var all = pop.querySelectorAll('input, button, textarea');
    for (var i = 0; i < all.length; i++) {
      var n = /** @type {any} */ (all[i]);
      if ((n.getAttribute('name') || '') + '|' + (n.value || n.textContent) === focusKey) { n.focus(); break; }
    }
  }
}

/* ---------- this person's own Claude subscription -------------------------------------- */

/** @param {string} do_ @param {string} [line] */
function accountAsk(do_, line) {
  if (ACCOUNT.busy && do_ !== 'status') return;
  ACCOUNT.busy = do_ !== 'status';
  if (ACCOUNT.busy && pop && !pop.hidden) paintPop();
  var get = do_ === 'status';
  fetch('/api/freechat/account', get ? { credentials: 'same-origin' } : {
    method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ do: do_, line: line || '' })
  })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (d) {
      ACCOUNT.busy = false;
      if (d) { ACCOUNT.known = true; ACCOUNT.said = d; }
      paintStrip();
      if (pop && !pop.hidden) paintPop();
      var typed = /** @type {HTMLInputElement | null} */ ($('freeTerm'));
      if (typed && ACCOUNT.said.waiting) typed.focus();
    })
    .catch(function () { ACCOUNT.busy = false; if (pop && !pop.hidden) paintPop(); });
}

/** Claude Code's own words, with its addresses as links that open in a tab of their own.
    @param {string} text */
function termText(text) {
  var box = el('pre', 'fc-term-out');
  box.setAttribute('aria-live', 'polite');
  var at = 0, re = /https?:\/\/[^\s"'<>]+/g, m;
  while ((m = re.exec(text))) {
    box.appendChild(document.createTextNode(text.slice(at, m.index)));
    var a = /** @type {HTMLAnchorElement} */ (el('a', '', m[0]));
    a.href = m[0];
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    box.appendChild(a);
    at = m.index + m[0].length;
  }
  box.appendChild(document.createTextNode(text.slice(at)));
  return box;
}

/* Connect your Claude subscription: Claude Code's own sign-in, in a small terminal. */
function accountPaint() {
  var a = ACCOUNT.said || {};
  var f = el('fieldset', 'fc-field fc-account');
  f.appendChild(el('legend', '', 'Your Claude subscription'));
  if (!ACCOUNT.known) { f.appendChild(el('p', 'fc-hint', 'Asking Claude Code whether you are connected…')); return f; }
  if (a.unavailable) {
    f.appendChild(el('p', 'fc-hint', 'Claude Code cannot be reached right now: ' + (a.why || 'the program that runs it is not answering')));
    return f;
  }
  if (a.connection === 'rouh') {
    // An administrator's free chats run on Rouh's own Claude Code connection, the one the code runs use.
    var rl = el('div', 'fc-session');
    rl.appendChild(el('span', '', a.connected
      ? 'Using Rouh\'s Claude Code connection, the same one your code runs use.'
      : 'Rouh\'s Claude Code connection is not signed in.'));
    var toConn = /** @type {HTMLAnchorElement} */ (el('a', 'fc-btn', a.connected ? 'Connections' : 'Sign it in under Connections'));
    toConn.href = '/anatomy/connections';
    rl.appendChild(toConn);
    f.appendChild(rl);
    return f;
  }
  if (a.connected) {
    var line = el('div', 'fc-session');
    var plan = a.subscriptionType ? String(a.subscriptionType).replace(/^./, function (c) { return c.toUpperCase(); }) + ' plan' : 'subscription';
    line.appendChild(el('span', '', 'Connected to your Claude ' + plan + '.'));
    var outBtn = el('button', 'fc-btn', 'Disconnect');
    outBtn.type = 'button';
    outBtn.addEventListener('click', function () { accountAsk('logout'); });
    line.appendChild(outBtn);
    f.appendChild(line);
    f.appendChild(el('p', 'fc-hint', 'Free Chat runs only on your own subscription, signed in to your own Claude Code on this Rouh.'));
    return f;
  }
  f.appendChild(el('p', 'fc-account-head', 'Connect your Claude subscription'));
  f.appendChild(el('p', 'fc-hint', 'Free Chat runs on your own Claude subscription, in Claude Code, Anthropic\'s own program. You sign in to it yourself; Rouh never sees your Claude login and keeps nothing of it.'));
  var steps = el('ol', 'fc-steps');
  ['Press Open Claude Code\'s sign-in. Claude Code starts and shows its own words below.',
   'Open the link it prints and sign in to Claude with your own account.',
   'Claude then shows a code: type it at Claude Code\'s prompt below and press Enter.'].forEach(function (t) {
    steps.appendChild(el('li', '', t));
  });
  f.appendChild(steps);
  if (a.screen || a.waiting) {
    var term = el('div', 'fc-term');
    term.appendChild(termText(String(a.screen || '')));
    if (a.waiting) {
      var form = /** @type {HTMLFormElement} */ (el('form', 'fc-term-in'));
      var lab = el('label', 'fc-term-label', 'Type to Claude Code');
      lab.htmlFor = 'freeTerm';
      var typed = /** @type {HTMLInputElement} */ (el('input'));
      typed.id = 'freeTerm';
      typed.type = 'text';
      typed.autocomplete = 'off';
      typed.spellcheck = false;
      var go = el('button', 'fc-btn', ACCOUNT.busy ? 'Sending…' : 'Enter');
      go.type = 'submit';
      form.appendChild(lab);
      form.appendChild(typed);
      form.appendChild(go);
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        var v = typed.value;
        typed.value = '';
        accountAsk('send', v);
      });
      term.appendChild(form);
    }
    f.appendChild(term);
  }
  var acts = el('div', 'fc-session');
  if (a.waiting) {
    var stop = el('button', 'fc-btn', 'Cancel');
    stop.type = 'button';
    stop.addEventListener('click', function () { accountAsk('cancel'); });
    acts.appendChild(stop);
  } else {
    var start = el('button', 'fc-btn fc-connect', ACCOUNT.busy ? 'Starting Claude Code…' : 'Open Claude Code\'s sign-in');
    start.type = 'button';
    start.addEventListener('click', function () { accountAsk('start'); });
    acts.appendChild(start);
  }
  f.appendChild(acts);
  return f;
}

/** @param {Record<string, any>} change */
function save(change) {
  var chat = FREE.chat, d = FREE.data;
  if (!chat || !d) return;
  // Drawn at once, saved after: what the server says comes back is drawn when it comes.
  if (change.reset) d.options = Object.assign({}, d.defaults);
  else if (change.fresh) d.session = '';
  else d.options = Object.assign({}, d.options, change);
  FREE.saving = true;
  // Words typed into Extra instructions are saved as they leave the box, often by a press on Done or another
  // control: the panel is not drawn again under that press, only its foot says it is saving.
  var quiet = Object.keys(change).length === 1 && 'extra' in change;
  if (quiet) said('Saving…'); else paintPop();
  paintStrip();
  fetch('/api/freechat/' + encodeURIComponent(chat), {
    method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(change)
  })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (got) {
      FREE.saving = false;
      if (FREE.chat !== chat) return;
      if (got) FREE.data = got;
      if (quiet) said(got ? 'Saved' : 'That could not be saved. Try again.');
      else paintPop();
      paintStrip();
      if (!got && !quiet) said('That could not be saved. Try again.');
    })
    .catch(function () { FREE.saving = false; });
}

/** @param {string} words */
function said(words) {
  var line = pop && pop.querySelector('.fc-said');
  if (line) line.textContent = words;
}

/* Over the box, as Chat Options' own panel is (app/reading.js `place`). */
function place() {
  if (!pop || pop.hidden) return;
  var box = $('composerBox'), comp = $('composer');
  if (!box || !comp) return;
  var b = box.getBoundingClientRect(), c = comp.getBoundingClientRect();
  pop.style.left = Math.max(0, Math.round(b.left - c.left)) + 'px';
  pop.style.right = Math.max(0, Math.round(c.right - b.right)) + 'px';
  var above = Math.round(b.top - 16);
  pop.style.maxHeight = Math.max(200, Math.min(600, above)) + 'px';
}

/** @param {boolean} on */
function openPop(on) {
  if (!pop) return;
  pop.hidden = !on;
  if (optsBtn) optsBtn.setAttribute('aria-expanded', on ? 'true' : 'false');
  if (on) {
    openList(false);
    paintPop();
    place();
    var h = $('freePopHead');
    if (h) h.focus();
  }
}

/* ---------- wiring ---------------------------------------------------------------------- */

if (link) {
  link.addEventListener('click', function (e) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    // As every link in the drawer: on a phone or a tablet the drawer goes, and the chat is in front.
    sidebarDone();
    openSection();
  });
}
if (listBtn) listBtn.addEventListener('click', function () { openList(!!(list && list.hidden)); });
if (newBtn) newBtn.addEventListener('click', function () { openList(false); startNew(); });
if (connectBtn) connectBtn.addEventListener('click', function () { openPop(true); });

// Chat Options, in a free chat, is the free chat's options: taken before app/reading.js hears the press.
document.addEventListener('click', function (e) {
  var t = /** @type {Element | null} */ (e.target);
  if (!t || !t.closest) return;
  if (FREE.data && t.closest('#readingBtn')) {
    e.preventDefault();
    e.stopPropagation();
    openPop(!!(pop && pop.hidden));
    return;
  }
  // A press anywhere else closes the list and the panel.
  if (list && !list.hidden && !t.closest('#freeList') && !t.closest('#freeListBtn')) openList(false);
  if (pop && !pop.hidden && !t.closest('#freePop') && !t.closest('#readingBtn')) openPop(false);
}, true);

document.addEventListener('keydown', function (e) {
  if (e.key !== 'Escape') return;
  if (pop && !pop.hidden) {
    e.preventDefault();
    e.stopPropagation();
    openPop(false);
    if (optsBtn) optsBtn.focus();
  } else if (list && !list.hidden) {
    e.preventDefault();
    e.stopPropagation();
    openList(false);
    if (listBtn) listBtn.focus();
  }
}, true);

window.addEventListener('resize', place);

if (link || strip) {
  // The chat on screen changes in many places; its id is looked at a few times a second, and the server
  // asked only when it changed, and again when the page comes back into view.
  setInterval(function () {
    var chat = currentChat();
    if (chat !== FREE.chat) load(chat);
    // Chat Options' name is app/reading.js's to write, and in a free chat it is the free chat's options.
    if (FREE.data && optsBtn && optsBtn.getAttribute('aria-label') !== 'Free Chat options') {
      optsBtn.setAttribute('aria-label', 'Free Chat options');
    }
  }, 400);
  document.addEventListener('visibilitychange', function () {
    if (!document.hidden && FREE.data) { var c = FREE.chat; FREE.chat = ''; FREE.known[c] = true; load(c); }
  });
  // The first message of a free chat starts its session: the strip says so once the server has it, asked a
  // few times after the message is sent and never again once it is there (`rouh:said`, app/controls.js).
  document.addEventListener('rouh:said', function () {
    if (!FREE.data || FREE.data.session) return;
    var chat = FREE.chat, tries = 0;
    var look = setInterval(function () {
      tries += 1;
      if (FREE.chat !== chat || (FREE.data && FREE.data.session) || tries > 20) { clearInterval(look); return; }
      FREE.chat = '';
      load(chat);
    }, 3000);
  });
}

/* ---------- Metabolism's Chats tab ------------------------------------------------------ */

/* Petar, 3 December 2026: "I don't see this claude code in metabolism. can you add another category "Chats"
   next to "everyday work", "Mutations". I want to see it listed there." So Metabolism has a third tab, and
   on it the Claude Code session behind each of the person's free chats, the way runs are listed beside it:
   a dot for what it is doing (answering now, quiet at its prompt, not started), the chat's name, the
   session's id as words the browser's find reaches, the model and how hard it thinks, and how many turns
   it has answered and when. Pressing one opens its chat in the conversation column, where it is carried
   on. Read from GET /api/freechat while Metabolism is open, never behind it; whether one is answering is
   the chats being answered the server tells every tab (`rouh:answering`, app/chats.js). */

/** @typedef {{ id: string, title: string, at: number, session: boolean, session_id?: string, model?: string,
 *              model_name?: string, effort?: string, turns?: number, created?: number }} FreeRow */

var TAB = {
  /** Metabolism is open (any tab), and so the list may be read. */
  open: false,
  /** The Chats tab is the one showing. */
  on: false,
  /** @type {FreeRow[] | null} */
  rows: null,
  failed: false,
  asked: 0,
  /** @type {number} */
  again: 0,
  /** @type {number} */
  later: 0,
  /** Chats seen answering on this page: once one has answered it has a session, even before the list is
      read again, so the row never says "nothing asked yet" in the moment between. @type {Record<string, boolean>} */
  ran: {}
};
var tabBtn = $('runsTabChats');
var tabList = $('runsChatsList');
var tabHead = $('runsChatsHead');

/** @param {string} id */
function answeringNow(id) { return !!(CHATS && CHATS.answering && CHATS.answering.indexOf(id) >= 0); }

function chatsRead() {
  var asked = ++TAB.asked;
  fetch('/api/freechat', { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (d) {
      if (asked !== TAB.asked) return;
      TAB.failed = !d;
      if (d) TAB.rows = d.chats || [];
      chatsPaint();
    })
    .catch(function () { if (asked === TAB.asked) { TAB.failed = true; chatsPaint(); } });
}

/** @param {number} at @returns {string} */
function ago(at) {
  var w = when(at);
  return w === 'now' ? 'just now' : /^\d/.test(w) ? w + ' ago' : w;
}

/** @param {FreeRow} c */
function chatRow(c) {
  var going = answeringNow(c.id);
  if (going) TAB.ran[c.id] = true;
  var started = c.session || !!TAB.ran[c.id];
  var state = going ? 'running' : started ? 'idle' : 'queued';
  var word = going ? 'Answering now' : started ? 'Quiet, waiting for your next message' : 'Not started: no message yet';
  var a = /** @type {HTMLAnchorElement} */ (el('a', 'task fc-session s-' + state));
  a.href = '/chat/' + encodeURIComponent(c.id);
  if (c.id === currentChat()) a.setAttribute('aria-current', 'true');
  var top = el('div', 'task-top');
  var dot = el('span', 'task-dot');
  dot.setAttribute('role', 'img');
  dot.setAttribute('aria-label', word);
  dot.title = word;
  top.appendChild(dot);
  top.appendChild(el('div', 'task-title', c.title || 'New free chat'));
  a.appendChild(top);
  var ids = el('div', 'task-ids');
  var sid = c.session_id || '';
  var idWord = el('span', 'task-id', sid ? sid.slice(0, 8) : 'no session yet');
  idWord.title = sid ? 'Its Claude Code session: ' + sid : 'Its Claude Code session starts with its first message';
  ids.appendChild(idWord);
  var model = (c.model_name || c.model || 'Claude') + (c.effort ? ' · ' + effortWord(c.effort) + ' thinking' : '');
  ids.appendChild(el('span', 'task-model', model));
  a.appendChild(ids);
  var turns = c.turns || 0;
  var line = going ? 'Answering now' + (turns ? ', after ' + turns + (turns === 1 ? ' turn' : ' turns') : '')
    : started && !turns ? 'Just answered'
    : started ? (turns === 1 ? '1 turn' : turns + ' turns') + ', last ' + ago(c.at)
    : 'Started ' + ago(c.created || c.at) + ', nothing asked yet';
  a.appendChild(el('div', 'fc-session-line', line));
  a.title = 'Open this chat to carry it on';
  a.addEventListener('click', function (e) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;   // a tab of its own is the browser's
    e.preventDefault();
    FREE.known[c.id] = true;
    // Metabolism stays on the screen beside the chat, so the session can be watched answering from here.
    if (!narrow()) canvasIsWanted();
    chatShow(c.id);
  });
  return a;
}

/** @param {string} id @returns {string} */
function effortWord(id) {
  return ({ low: 'low', medium: 'medium', high: 'high', xhigh: 'extra high', max: 'max' })[id] || id;
}

function chatsPaint() {
  var rows = TAB.rows || [];
  if (tabBtn) {
    var count = tabBtn.querySelector('.runs-tab-count');
    var going = rows.filter(function (c) { return answeringNow(c.id); }).length;
    if (count) { count.textContent = String(rows.length); /** @type {HTMLElement} */ (count).hidden = TAB.rows === null; }
    tabBtn.setAttribute('aria-label', 'Chats: ' + (TAB.rows === null ? 'the Claude Code sessions behind Free Chat'
      : rows.length + (rows.length === 1 ? ' Claude Code session' : ' Claude Code sessions')
        + (going ? ', ' + going + ' answering now' : '')));
  }
  if (!TAB.on || !tabList) return;
  var keep = tabList.scrollTop;
  tabList.textContent = '';
  if (TAB.rows === null) {
    if (tabHead) tabHead.textContent = TAB.failed ? 'Your free chats could not be read.' : 'Reading your free chats…';
    if (TAB.failed) {
      var again = el('button', 'ctl small', 'Try again');
      again.type = 'button';
      again.addEventListener('click', chatsRead);
      tabList.appendChild(again);
    }
    return;
  }
  var busy = rows.filter(function (c) { return answeringNow(c.id); }).length;
  if (tabHead) {
    tabHead.textContent = !rows.length ? ''
      : (rows.length === 1 ? '1 Claude Code session' : rows.length + ' Claude Code sessions')
        + ' behind your free chats' + (busy ? ', ' + busy + ' answering now' : ', none answering now')
        + '. Press one to open its chat.';
  }
  if (!rows.length) {
    var empty = el('div', 'fc-sessions-empty');
    empty.appendChild(el('p', 'empty', 'No free chat yet. Each one you start runs as a Claude Code session, and is listed here.'));
    var start = el('button', 'ctl small', 'Start a free chat');
    start.type = 'button';
    start.addEventListener('click', startNew);
    empty.appendChild(start);
    tabList.appendChild(empty);
    return;
  }
  rows.forEach(function (c) { tabList && tabList.appendChild(chatRow(c)); });
  tabList.scrollTop = keep;
}

if (tabBtn) {
  document.addEventListener('rouh:runs-chats', function (e) {
    var d = /** @type {CustomEvent} */ (e).detail || {};
    var was = TAB.open;
    TAB.open = !!d.open;
    TAB.on = !!d.on;
    if (!TAB.open) return;
    // Read when Metabolism opens, for the tab's count, and again whenever the tab is pressed.
    if (!was || TAB.on) chatsRead();
    chatsPaint();
  });
  // A chat started or finished answering: the dot at once, and the turns and name once the server has them.
  document.addEventListener('rouh:answering', function () {
    if (!TAB.open) return;
    chatsPaint();
    clearTimeout(TAB.again);
    clearTimeout(TAB.later);
    TAB.again = window.setTimeout(chatsRead, 700);
    // And once more a little later: the turn's count is written as its answer is kept, which can be
    // just after the chat stops being answered.
    TAB.later = window.setTimeout(chatsRead, 3500);
  });
}

export { FREE };
