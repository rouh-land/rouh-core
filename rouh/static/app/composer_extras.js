/* The voice button and the model, on the composer's line (Petar, 8 November 2026).
 *
 * "I am doing heavy and difficult work and I don't want cheap model to answer me. so I want
 * to redesign this experience. 1. the 3 icons for the voice should be under one icon with a
 * speaking person to save space. then remove the + sign from there. also add a new control -
 * model Cheap, Smart, Auto. and I wonder if that should be saved in the settings of the chat.
 * so I have freedom to do whatever I want. and whatever is on rouh, will be the default for
 * any new chat, unless changed later."
 *
 * The voice: since 7 December 2026 Dictate and the voice conversation stand on the line itself
 * (app/controls.js wires them), and the panel they were in only says what voice needs while there is
 * no ElevenLabs key (`voiceNeedsKey`). This closes it with the others.
 *
 * The model: Cheap, Smart or Auto for the chat on screen, read from the server and kept there
 * (the socket's `chat_model`, `chatkinds.choice_of`), never in this browser, so a reload, a restart and
 * another device all see the same. A chat nobody set follows the Models page. Shown only while the chat is
 * answered by the API (Petar, 7 December 2026): a chat on Claude Code always runs on the Smart model. Since
 * 22 December 2026 it is the first row of Settings, the same in every chat, and there the row says that
 * Claude Code answers instead (`modelRowPaint`; `body.chat-api`, set by app/reading.js).
 *
 * The panels close on Escape (before Escape stops a turn), on a press anywhere else, and on
 * their button again. Outside the chain, like app/focus.js: imported by app.js once the chain
 * has run.
 */
import { CHATS } from 'app/chats.js';
import { $, el } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { send } from 'app/socket.js';

/** @typedef {{ id: string, name: string, hint: string, model: string, model_name: string }} ModelOption */
/** @typedef {{ chat: string, choice: string, own: boolean, default: string, chooses: boolean,
 *              mode: string, remembered?: boolean, options: ModelOption[] }} ModelChoice */

var NAMES = /** @type {Record<string, string>} */ ({ cheap: 'Cheap', smart: 'Smart', auto: 'Auto' });
var MODES = /** @type {Record<string, string>} */ ({ best: 'Best', balanced: 'Balanced', saver: 'Saver' });

var voicePop = $('voicePop');
var modelBtn = /** @type {HTMLButtonElement | null} */ ($('modelBtn'));
var setBtn = /** @type {HTMLButtonElement | null} */ ($('readingBtn'));
var setPop = $('settingsPop');
var plusBtn = /** @type {HTMLButtonElement | null} */ ($('attachBtn'));
var plusPop = $('plusPop');
var modelPop = $('modelPop');
var modelWord = $('modelWord');
var modelOpts = $('modelOpts');
var modelFoot = $('modelFoot');

/* --------------------------------------------------------------- the panels */

/** @param {HTMLButtonElement | null} btn @param {HTMLElement | null} pop @param {boolean} on */
function showPop(btn, pop, on) {
  if (!btn || !pop) return;
  pop.hidden = !on;
  btn.setAttribute('aria-expanded', on ? 'true' : 'false');
  if (on) keepInside(pop);
}

/** Whether a phone's keyboard is up: the words keep the focus then, or it would go down. */
function kbUp() { return document.documentElement.classList.contains('kb-up'); }

/** A panel opens from its button's left edge and is moved back in if it would leave the window:
    the button sits anywhere on the line, from the left of a desk's wide box to the middle of a
    phone's. @param {HTMLElement} pop */
function keepInside(pop) {
  pop.style.left = '';
  var r = pop.getBoundingClientRect();
  var room = document.documentElement.clientWidth - 8;
  var shift = r.right > room ? room - r.right : 0;
  if (r.left + shift < 8) shift = 8 - r.left;
  if (shift) pop.style.left = shift + 'px';
}

function closeAll() {
  if (voicePop) voicePop.hidden = true;
  showPop(modelBtn, modelPop, false);
  showPop(setBtn, setPop, false);
  showPop(plusBtn, plusPop, false);
}

function anyOpen() {
  return [voicePop, modelPop, setPop, plusPop].some(function (p) { return !!p && !p.hidden; });
}

/* Settings: one button in every chat, and its two rows, which model answers and this chat's settings
   (Petar, 22 December 2026: "combined under one settings button and then it gives two options and then you
   get the actual settings"). The second row's own press is app/reading.js's, or app/freechat.js's in a free
   chat. */
if (setBtn && setPop) {
  setBtn.addEventListener('click', function (e) {
    e.stopPropagation();
    var on = setPop.hidden;
    closeAll();
    modelRowPaint();
    showPop(setBtn, setPop, on);
    if (on && e.detail === 0 && !kbUp()) /** @type {HTMLElement} */ (setPop.querySelector('.tool-row:not(:disabled)')).focus();
  });
}

/* The + 's small panel, opened beside the device's own file choices (app/attachments.js), which a web page
   cannot add a row to. It stays until something in it, or anywhere else, is pressed, so it is still there when
   the phone's own menu is put away. */
if (plusBtn && plusPop) {
  plusBtn.addEventListener('click', function () {
    closeAll();
    // On Chats, the list, there is no chat yet to draw a picture in: + is the file choices alone.
    if (!document.documentElement.classList.contains('chats-list')) showPop(plusBtn, plusPop, true);
  });
  // Files chosen, or Make a picture pressed: it has done what it was opened for.
  if ($('fileInput')) $('fileInput').addEventListener('change', closeAll);
  if ($('pictureBtn')) $('pictureBtn').addEventListener('click', closeAll);
}

if (modelBtn && modelPop) {
  modelBtn.addEventListener('click', function (e) {
    e.stopPropagation();
    closeAll();
    showPop(modelBtn, modelPop, true);
    {
      var picked = /** @type {HTMLElement | null} */ (modelPop.querySelector('[aria-checked="true"]'));
      if (picked && e.detail === 0 && !kbUp()) picked.focus();
    }
  });
}

// A press anywhere outside an open panel and its button closes it. A press inside it does not:
// the voice controls stay on screen with their new state, and the model panel closes itself
// once a choice is made.
document.addEventListener('pointerdown', function (e) {
  if (!anyOpen()) return;
  var t = /** @type {Node} */ (e.target);
  var wraps = [$('voiceWrap'), modelPop, $('readingWrap'), $('attachWrap')];
  for (var i = 0; i < wraps.length; i++) if (wraps[i] && wraps[i].contains(t)) return;
  closeAll();
}, true);

// Escape closes the panel first, and only the press after it stops a turn (app/cards.js).
window.addEventListener('keydown', function (e) {
  if (e.key !== 'Escape' || !anyOpen()) return;
  var back = plusPop && !plusPop.hidden ? plusBtn : voicePop && !voicePop.hidden ? $('micBtn') : setBtn;
  var at = document.activeElement;
  var inside = [voicePop, modelPop, setPop, plusPop].some(function (p) { return !!p && p.contains(at); });
  e.preventDefault();
  e.stopPropagation();
  closeAll();
  if (back && inside) back.focus();
}, true);

/* ------------------------------------------------------------- the model */

var MODEL = { chat: '', data: /** @type {ModelChoice | null} */ (null),
              before: /** @type {ModelChoice | null} */ (null) };

function currentChat() {
  return String((CHATS && CHATS.active) || '');
}

/** What Auto answers with: the two models it picks between. @param {ModelChoice} d */
function autoWords(d) {
  var by = /** @type {Record<string, string>} */ ({});
  d.options.forEach(function (o) { by[o.id] = o.model_name; });
  return by.cheap && by.smart ? by.cheap + ' or ' + by.smart : '';
}

/** The first row of Settings. Where the choice counts for nothing the row stays, and says who answers
    instead, so the menu is the same in every chat. */
function modelRowPaint() {
  if (!modelBtn || !modelWord) return;
  var body = document.body.classList, d = MODEL.data;
  var why = body.contains('chat-free') ? "Picked in this chat's settings"
    : !body.contains('chat-api') ? 'Claude Code answers this chat'
    : d && !d.chooses ? 'Set for this kind of chat, on the Models page' : '';
  var said = why || (d ? NAMES[d.choice] || 'Custom' : 'Auto');
  if (modelWord.textContent !== said) modelWord.textContent = said;
  if (modelBtn.disabled !== !!why) modelBtn.disabled = !!why;
}

/** @param {ModelChoice | null} d */
function draw(d) {
  if (!modelBtn || !modelWord || !modelOpts || !modelFoot) return;
  modelRowPaint();
  if (!d) return;
  modelOpts.textContent = '';
  d.options.forEach(function (o) {
    var b = el('button', 'model-opt');
    b.type = 'button';
    b.setAttribute('role', 'radio');
    b.setAttribute('aria-checked', o.id === d.choice ? 'true' : 'false');
    b.dataset.choice = o.id;
    b.tabIndex = o.id === d.choice ? 0 : -1;
    b.appendChild(el('span', 'model-opt-mark'));
    var top = el('span', 'model-opt-name', o.name);
    var which = o.id === 'auto' ? autoWords(d) : o.model_name;
    if (which) top.appendChild(el('span', 'model-opt-model', which));
    b.appendChild(top);
    b.appendChild(el('span', 'model-opt-hint', o.hint));
    b.addEventListener('click', function () { pick(o.id); });
    modelOpts.appendChild(b);
  });
  modelFoot.textContent = '';
  // Petar, 23 November 2026 (review 52 of the Guide, problem 358): a chat starts on Auto, and whatever
  // the person picks is remembered for their next chats; a Guide link to the tip that teaches this.
  if (d.chooses) {
    modelFoot.appendChild(el('span', '', 'Your pick holds for this chat, and your new chats start on it.'));
  } else {
    modelFoot.appendChild(el('span', '', 'This chat answers on what it is for, from the Models page (' + (MODES[d.mode] || d.mode) + ').'));
  }
  modelFoot.appendChild(guideLink());
}

/** The Guide's tip on choosing the model, opened in Rouh. */
var MODEL_TIP = '/guide/lesson/chat-model';
function guideLink() {
  var a = /** @type {HTMLAnchorElement} */ (el('a', 'model-guide', 'Guide: which model to pick'));
  a.href = MODEL_TIP;
  a.addEventListener('click', function (e) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    var host = window.RouhHandholdingHost;
    if (!host || !host.show) return;
    e.preventDefault();
    showPop(modelBtn, modelPop, false);
    host.show(MODEL_TIP);
  });
  return a;
}

// Arrow keys move between the three, as a group of radio buttons does.
if (modelOpts) {
  modelOpts.addEventListener('keydown', function (e) {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp' && e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    var all = Array.prototype.slice.call(modelOpts.querySelectorAll('.model-opt'));
    var at = all.indexOf(document.activeElement);
    if (at < 0) return;
    e.preventDefault();
    var next = all[(at + (e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : all.length - 1)) % all.length];
    next.focus();
  });
}

/** Ask the server what this chat is on. Over the socket, like the choice itself: a tab's messages
    are handled in order, so a choice made and a message sent straight after it are kept in that
    order. False while the socket is down; the next look asks again. @param {string} chat */
function load(chat) {
  if (!modelBtn) return;
  if (!chat) { MODEL.chat = ''; MODEL.data = null; draw(null); return; }
  if (send({ type: 'chat_model', chat: chat })) MODEL.chat = chat;
}

/** @param {string} choice "" to follow the Models page again */
function pick(choice) {
  var chat = MODEL.chat || currentChat();
  if (!chat) return;
  showPop(modelBtn, modelPop, false);
  if (setBtn && !kbUp()) setBtn.focus();
  if (!send({ type: 'chat_model', chat: chat, choice: choice })) {
    notify('The model for this chat could not be set: Rouh is not connected. Try again in a moment.', { tone: 'error' });
    return;
  }
  // Shown at once; the server's answer follows, and puts it back with the reason if it was not kept.
  var before = MODEL.data;
  MODEL.before = before;
  if (before) {
    var shown = /** @type {ModelChoice} */ (Object.assign({}, before, { choice: choice || before.default, own: !!choice }));
    MODEL.data = shown;
    draw(shown);
  }
}

/** What the server says a chat is on: an answer to this tab, or a choice made on another of the
    person's tabs. `detail` null is the Models page changing: ask again. @param {Event} e */
function heard(e) {
  var d = /** @type {CustomEvent} */ (e).detail;
  if (!d) { MODEL.chat = ''; return; }
  if (d.error) {
    if (d.chat === MODEL.chat && MODEL.before) { MODEL.data = MODEL.before; draw(MODEL.before); }
    notify(d.error, { tone: 'error' });
  }
  MODEL.before = null;
  if (d.chat !== currentChat() || !d.options) return;
  MODEL.data = d;
  draw(d);
}

// The chat on screen changes in many places (a click in the list, a fork, the address, a new
// chat): its id is looked at a few times a second, which is a comparison and nothing more, and
// the server is asked only when it changed, after the socket came back, and when the page
// comes back into view. A choice made on another device arrives by itself (`chat_model`).
if (modelBtn) {
  draw(null);
  window.addEventListener('rouh:chat-model', heard);
  setInterval(function () {
    var chat = currentChat();
    if (chat !== MODEL.chat) load(chat);
  }, 400);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) MODEL.chat = ''; });
}

/* ------------------------------------------------ the Chrome tabs paired with this chat */
// Petar, 8 December 2026: a chat continued in Rouh in Your Browser's side panel is paired with a Chrome tab,
// and that pairing shows here, "Paired with Chrome tab: <title>", with Unpair, which the extension hears too
// (`browser_pairs`, `browser_unpair`; rouh/panel_chats.py).

var PAIRS = { chat: '', tabs: /** @type {{device: string, tab: number, title: string}[]} */ ([]) };
var pairsBox = $('browserPairs');

function drawPairs() {
  if (!pairsBox) return;
  pairsBox.textContent = '';
  var tabs = PAIRS.chat === currentChat() ? PAIRS.tabs : [];
  pairsBox.hidden = !tabs.length;
  tabs.forEach(function (t) {
    var row = el('div', 'bp-row');
    row.appendChild(el('span', 'bp-dot'));
    var words = el('span', 'bp-words');
    words.title = 'This chat is open in the Rouh side panel of your Chrome tab "' + (t.title || 'a tab') + '"';
    words.appendChild(el('span', 'bp-lead', 'This chat is also open in Chrome\'s side panel, beside the tab '));
    words.appendChild(el('span', 'bp-lead-short', 'Also open in Chrome, beside '));
    words.appendChild(el('span', 'bp-title', '\u201c' + (t.title || 'a tab') + '\u201d'));
    row.appendChild(words);
    var b = /** @type {HTMLButtonElement} */ (el('button', 'bp-unpair', 'Unpair from Chrome'));
    b.type = 'button';
    b.title = 'Stop showing this chat in that tab\'s side panel';
    b.setAttribute('aria-label', 'Unpair: stop showing this chat in the side panel of the Chrome tab ' + (t.title || ''));
    b.addEventListener('click', function () {
      if (!send({ type: 'browser_unpair', chat: PAIRS.chat, device: t.device, tab: t.tab })) {
        notify('Not unpaired: Rouh is not connected. Try again in a moment.', { tone: 'error' });
        return;
      }
      PAIRS.tabs = PAIRS.tabs.filter(function (x) { return !(x.device === t.device && x.tab === t.tab); });
      drawPairs();
      notify('Unpaired. This chat is no longer shown in the side panel of "' + (t.title || 'that tab') + '" in Chrome.', { tone: 'success' });
    });
    row.appendChild(b);
    pairsBox.appendChild(row);
  });
}

if (pairsBox) {
  window.addEventListener('rouh:browser-pairs', function (e) {
    var d = /** @type {CustomEvent} */ (e).detail;
    if (!d || d.chat !== currentChat()) return;
    PAIRS.chat = d.chat;
    PAIRS.tabs = Array.isArray(d.tabs) ? d.tabs : [];
    drawPairs();
  });
  var asked = '';
  setInterval(function () {
    var chat = currentChat();
    if (chat === asked) return;
    asked = chat;
    PAIRS.chat = chat; PAIRS.tabs = [];
    drawPairs();
    if (chat && !send({ type: 'browser_pairs', chat: chat })) asked = '';
  }, 400);
  window.addEventListener('rouh:socket-back', function () { asked = ''; });
}

export { closeAll as composerPopsClose };
