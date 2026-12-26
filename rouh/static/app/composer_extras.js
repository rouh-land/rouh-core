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
import { addFiles } from 'app/attachments.js';
import { CHATS } from 'app/chats.js';
import { footRoom } from 'app/controls.js';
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

/* The + menu (Petar, 22 December 2026: "Can you make it like Anthropic's Claude setup for this context menu"):
   Camera, Photos, Files, a line, Make a picture, each going straight to its own thing.

   What a phone allows, tried in Rouh's app on an iOS 26 simulator: a file button that takes no pictures opens
   Files at once; one that takes pictures always asks Photo Library or Choose Files first, whatever it accepts,
   and no web page can read the photo library to draw its photos itself. So Rouh's own iPhone app (rouh-mobile)
   opens the photos itself, in the keyboard's place, when the page tells it to (`rouhPick`), and anywhere else
   Photos is the phone's own chooser. */
var IOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
var phoneSized = function () { return window.matchMedia('(max-width: 899px)').matches; };

/** Tell Rouh's own app which chooser the next file button is for. @param {string} kind @param {number} height
    @returns {boolean} whether there is an app that opens it itself */
function tellApp(kind, height) {
  var app = /** @type {any} */ (window).webkit;
  app = app && app.messageHandlers && app.messageHandlers.rouhPick;
  if (!app) return false;
  try { app.postMessage({ kind: kind, height: height }); return true; } catch (err) { return false; }
}

/** @param {string} id @param {string} kind */
function choose(id, kind) {
  var pick = /** @type {HTMLInputElement | null} */ ($(id));
  if (!pick) return;
  var app = /** @type {any} */ (window).webkit;
  if (kind === 'photos' && phoneSized() && app && app.messageHandlers && app.messageHandlers.rouhPick) {
    // The app draws the photos in the keyboard's place: the box stands above them until they are chosen or closed.
    // The room is taken before the keyboard goes, so the page is never tall in between and the chat stays put.
    var tall = footRoom(true), at = document.activeElement;
    if (at instanceof HTMLElement && at.closest('#composer')) at.blur();
    tellApp(kind, tall);
    var typing = function (/** @type {FocusEvent} */ e) { if (e.target === $('input')) tellApp('close', 0); };
    var over = function () {
      footRoom(false);
      pick.removeEventListener('change', over);
      pick.removeEventListener('cancel', over);
      document.removeEventListener('focusin', typing);
      window.removeEventListener('rouh:picked', over);
    };
    pick.addEventListener('change', over);
    pick.addEventListener('cancel', over);
    // The app says so itself: closed with nothing chosen, the file button hears nothing.
    window.addEventListener('rouh:picked', over);
    // Pressing into the words puts the photos away for the keyboard.
    document.addEventListener('focusin', typing);
  } else tellApp(kind, 0);
  pick.click();
}

if (plusBtn && plusPop) {
  plusBtn.addEventListener('click', function (e) {
    var on = !!plusPop.hidden;
    closeAll();
    showPop(plusBtn, plusPop, on);
    if (on && e.detail === 0 && !kbUp()) {
      var first = /** @type {HTMLElement | null} */ (plusPop.querySelector('.tool-row:not([hidden]):not(:disabled)'));
      if (first) first.focus();
    }
  });
  plusPop.addEventListener('click', function (e) {
    var row = e.target instanceof Element ? e.target.closest('.tool-row') : null;
    if (!row) return;
    closeAll();
    if (row.id === 'plusPhotos') choose('photoInput', 'photos');
    else if (row.id === 'plusFiles') {
      var pick = /** @type {HTMLInputElement | null} */ ($('fileInput'));
      if (!pick) return;
      // On an iPhone "any file" opens Files at once; a list with pictures in it would ask first.
      var takes = pick.accept;
      if (IOS) pick.accept = 'application/octet-stream';
      choose('fileInput', 'files');
      pick.accept = takes;
    } else if (row.id === 'plusCamera') camOpen();
  });
  plusPop.addEventListener('keydown', function (e) {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    e.preventDefault();
    var all = Array.from(plusPop.querySelectorAll('.tool-row:not([hidden]):not(:disabled)'));
    var at = all.indexOf(/** @type {Element} */ (document.activeElement));
    /** @type {HTMLElement} */ (all[(at + (e.key === 'ArrowDown' ? 1 : all.length - 1)) % all.length]).focus();
  });
  // At a desk with no camera there is no Camera.
  var md = navigator.mediaDevices, camRow = $('plusCamera');
  if (camRow && !window.matchMedia('(any-pointer: coarse)').matches) {
    camRow.hidden = true;
    if (md && md.enumerateDevices) md.enumerateDevices().then(function (all) {
      if (camRow) camRow.hidden = !all.some(function (d) { return d.kind === 'videoinput'; });
    }).catch(function () { /* none to offer */ });
  }
}

/* ------------------------------------------------------------- the camera */

/* Live, in the keyboard's place under the box, with a cross and a shutter. `camOpen` and `camShut` are the only two
   functions that touch the camera's stream, and closing ends its track, so the green dot of a phone goes out
   with it; the microphone is app/voice.js's alone. Where a page may not have the camera live, the phone's own is
   one press away. */
var CAM = { stream: /** @type {MediaStream | null} */ (null), ask: 0 };

function camShut() {
  CAM.ask += 1;
  if (CAM.stream) CAM.stream.getTracks().forEach(function (t) { t.stop(); });
  CAM.stream = null;
  var panel = $('cam'), video = /** @type {HTMLVideoElement | null} */ ($('camVideo'));
  if (video) video.srcObject = null;
  if (panel && !panel.hidden) { panel.hidden = true; camWhole(false); footRoom(false); }
}

/** Over the whole screen, or in the keyboard's room. @param {boolean} on */
function camWhole(on) {
  $('cam').classList.toggle('is-whole', on);
  $('camGrab').setAttribute('aria-label', on ? 'Make the camera smaller' : 'Make the camera bigger');
}

/* The line at the top of the camera (Petar, 26 December 2026: "I should be able to just push it up"), as the photos
   have in the iPhone app (rouh-mobile, PagePicker.swift): dragged up it covers the screen, dragged down it is half
   again, and pulled well down from half it closes. A press does what a drag would. */
function camSized() {
  var panel = $('cam'), grab = $('camGrab');
  var from = 0, tall = 0, half = 0, moved = false, last = 0, at = 0, speed = 0, held = false;
  grab.addEventListener('pointerdown', function (e) {
    if (e.button) return;
    held = true; moved = false; speed = 0;
    from = last = e.clientY; at = e.timeStamp;
    tall = panel.getBoundingClientRect().height;
    half = parseFloat(panel.style.getPropertyValue('--cam-h')) || tall;
    grab.setPointerCapture(e.pointerId);
  });
  grab.addEventListener('pointermove', function (e) {
    if (!held || (!moved && Math.abs(e.clientY - from) < 6)) return;
    moved = true;
    panel.classList.add('is-dragged');
    panel.style.height = Math.max(half * 0.4, tall + from - e.clientY) + 'px';
    if (e.timeStamp > at) speed = (e.clientY - last) / (e.timeStamp - at);
    last = e.clientY; at = e.timeStamp;
  });
  /** @param {PointerEvent} e */
  var over = function (e) {
    if (!held) return;
    held = false;
    if (!moved) return;
    var to = tall + from - last, was = panel.classList.contains('is-whole');
    if (e.timeStamp - at > 120) speed = 0;
    void panel.offsetHeight;
    panel.classList.remove('is-dragged');
    panel.style.height = '';
    if (!was && (to < half * 0.6 || (speed > 0.9 && to < half - 24))) { camShut(); return; }
    // A clear push either way is enough; a small one goes back to where it was, unless it was a flick.
    var by = to - tall;
    camWhole(Math.abs(by) > 60 ? by > 0 : Math.abs(speed) > 0.4 ? speed < 0 : was);
  };
  grab.addEventListener('pointerup', over);
  grab.addEventListener('pointercancel', over);
  grab.addEventListener('click', function () {
    if (moved) { moved = false; return; }
    camWhole(!panel.classList.contains('is-whole'));
  });
}

/** @param {string} words */
function camSay(words) {
  var said = $('camSaid'), own = $('camOwn');
  if (said) said.hidden = !words;
  if ($('camWords')) $('camWords').textContent = words;
  if (own) own.hidden = !phoneSized();
  // Nothing to take: only the way to the phone's own camera is offered.
  $('camShot').hidden = !!words;
}

function camOpen() {
  var panel = $('cam'), video = /** @type {HTMLVideoElement | null} */ ($('camVideo')), shot = /** @type {HTMLButtonElement | null} */ ($('camShot'));
  if (!panel || !video || !shot) return;
  camShut();
  if (phoneSized()) panel.style.setProperty('--cam-h', footRoom(true) + 'px');
  var at = document.activeElement;
  if (at instanceof HTMLElement && at.closest('#composer')) at.blur();
  panel.hidden = false;
  shot.disabled = true;
  camSay('');
  var mine = CAM.ask, md = navigator.mediaDevices;
  if (!md || !md.getUserMedia) { camSay('This browser does not let a page show the camera.'); return; }
  md.getUserMedia({ audio: false, video: { facingMode: 'environment', width: { ideal: 1920 }, height: { ideal: 1440 } } }).then(function (stream) {
    if (mine !== CAM.ask) { stream.getTracks().forEach(function (t) { t.stop(); }); return; }
    CAM.stream = stream;
    video.srcObject = stream;
    video.onloadeddata = function () { shot.disabled = false; };
    var plays = video.play();
    if (plays) plays.catch(function () { if (mine === CAM.ask) camSay('The camera did not start.'); });
  }).catch(function (err) {
    if (mine !== CAM.ask) return;
    camSay(err && err.name === 'NotAllowedError' ? 'Rouh may not use the camera. Allow it in this device\'s settings.'
      : err && err.name === 'NotFoundError' ? 'No camera was found on this device.' : 'The camera did not start.');
  });
}

function camTake() {
  var video = /** @type {HTMLVideoElement | null} */ ($('camVideo'));
  if (!video || !video.videoWidth) return;
  var c = document.createElement('canvas');
  c.width = video.videoWidth;
  c.height = video.videoHeight;
  var pen = c.getContext('2d');
  if (!pen) return;
  pen.drawImage(video, 0, 0);
  c.toBlob(function (blob) {
    camShut();
    if (!blob) { notify('The photo could not be kept. Try again.', { tone: 'error' }); return; }
    var d = new Date(), two = function (/** @type {number} */ n) { return ('0' + n).slice(-2); };
    addFiles([new File([blob], 'photo-' + two(d.getHours()) + two(d.getMinutes()) + two(d.getSeconds()) + '.jpg', { type: 'image/jpeg' })]);
  }, 'image/jpeg', 0.9);
}

if ($('cam')) {
  camSized();
  $('camX').addEventListener('click', camShut);
  $('camShot').addEventListener('click', camTake);
  $('camOwn').addEventListener('click', function () { camShut(); choose('cameraInput', 'camera'); });
  // Typing again, leaving the chat or the app: the camera goes off.
  document.addEventListener('focusin', function (e) { if (e.target === $('input')) camShut(); });
  window.addEventListener('pagehide', camShut);
  document.addEventListener('visibilitychange', function () { if (document.hidden) camShut(); });
  window.addEventListener('popstate', camShut);
  window.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape' || !$('cam') || $('cam').hidden) return;
    e.preventDefault();
    e.stopPropagation();
    camShut();
    if (plusBtn) plusBtn.focus();
  }, true);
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
  // Only the open panel's own part of the line keeps it: the microphone closes the + menu.
  var parts = [[voicePop, $('voiceWrap')], [modelPop, modelPop], [setPop, $('readingWrap')], [plusPop, $('attachWrap')]];
  for (var i = 0; i < parts.length; i++) {
    var pop = parts[i][0], part = parts[i][1];
    if (pop && !pop.hidden && part && part.contains(t)) return;
  }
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
