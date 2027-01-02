/* Rouh's page, the two panels at a desk: Chat and Canvas, which of them is on the screen.
 *
 * What is shown, what each chat keeps, and the move when one is put away or comes back. Out of
 * app/controls.js, which keeps the columns' state (`cols`), what the tasks hold of the window and
 * the panels' buttons. It makes only its own variables when it runs.
 */
import { shared } from 'app/shared.js';
import { $, safeParse } from 'app/helpers.js';
import { load, store } from 'app/settings.js';
import { S } from 'app/socket.js';
import { cardsSettle, layerOpen } from 'app/cards.js';
import { canvasTask, chatHome } from 'app/runs.js';
import { chatById, CHATS } from 'app/chats.js';
import { ADDR, addrTouch } from 'app/address.js';
import { cols, TASKS_FULL, chatIsWanted, chatPutAway } from 'app/controls.js';
import { sbApply } from 'app/controls_sidebar.js';
import { pane, narrow } from 'app/controls_panes.js';
import { growSoon, growInput } from 'app/controls_box.js';

/* ------------------------------------- the two panels: Chat and Canvas

   Petar, 24 October 2026 (fr_5b66b98dfb63), from his mockups: each panel
   hides itself from the inner end of its own head (`#chatHide`,
   `#canvasHide`), and a panel put away leaves a narrow rail at its own side
   of the screen, its glyph and its name, which brings it back (`#railChat`,
   `#railCanvas`). The one panel still open cannot be turned off: an empty
   screen is not a state. Until then it was a pill of two buttons on the
   line between the panels (23 October), then a notch of two glyphs there.

   One state for every way of asking. `cols.chat` and `cols.canvas` are what
   the panels' controls, `set_panels` said out loud, the page's sparkle and a card
   arriving all change, and `panelsShown` is the one answer to what is on the
   screen, which is what the grid draws (`no-chat`, `no-canvas`), and the
   panels' controls with it. On a phone or a tablet one pane shows at a time
   and the corner glyph is the way across, as it has been; those controls
   are not drawn there, and the same two flags say which pane a desk's choice becomes.

   **Per chat.** A conversation keeps the way its panels were left, in this
   browser, so a reload, Back and coming back to it find it the same
   (`KEY_PANELS`). One nobody has chosen for starts with the conversation
   alone, unless it is a task's chat, which has its task's page.

   A chat that is not a task's always opens with the conversation alone,
   whatever it was left with: it has nothing of its own for the canvas, and
   the cards it drew are read in the conversation. Petar, 26 October 2026
   (fr_9feadc24353b): "unless that canvas was generated now, or I clicked
   show in canvas, the canvas should be blank and also closed." The canvas
   used to stand open beside every chat, holding whatever an older chat of
   the same task had drawn there.

   And the canvas opens by itself for what is put on it on purpose: a card
   kept open, a page, a run or Settings opened from anywhere. Never for a
   card being drawn (17 December 2026, "where a card is read" in
   app/cards.js). */
var KEY_PANELS = 'rouh.panels.v1';
//: How many chats' choices are kept before the oldest is let go.
var PANELS_KEPT = 400;
//: The length of the move, which is the grid's own easing (app.css).
var PANEL_MS = 260;
var PANELS = { chat: '', chosen: false, wantedAt: 0, hold: false, quietUntil: 0,
  timers: /** @type {Record<string, number>} */ ({}) };

// What is on the screen this moment: the conversation unless it is folded
// or the tasks are holding the window, and the canvas unless it was put away
// while the conversation is there to take its place.
function panelsShown() {
  var chat = !!cols.chat && !TASKS_FULL;
  return { chat: chat, canvas: !!cols.canvas || !chat };
}

function canvasShown() { return panelsShown().canvas; }

function panelsAll() {
  var all = safeParse(load(KEY_PANELS));
  return all && typeof all === 'object' ? all : {};
}

// This chat's panels, as the person has just left them.
function panelsKeep() {
  var id = CHATS && CHATS.active;
  if (!id || ADDR.front) return;
  var now = panelsShown();
  var all = panelsAll();
  delete all[id];
  all[id] = now.chat && now.canvas ? 'both' : now.chat ? 'chat' : 'canvas';
  var keys = Object.keys(all);
  for (var i = 0; i < keys.length - PANELS_KEPT; i++) delete all[keys[i]];
  store(KEY_PANELS, JSON.stringify(all));
  PANELS.chosen = true;
}

// Before the page knows which chat it is in: the address. A conversation's
// own address is that chat's, and the front door is a conversation alone;
// any other address names something on the canvas.
function panelsAtLoad() {
  var path = location.pathname;
  var m = /^\/chat\/([^/?#]+)/.exec(path);
  if (m) {
    // A chat's own address is a chat that is not a task's, or one whose
    // task is not known yet: the conversation alone until it is
    // (`panelsForChat`).
    cols.canvas = false;
  } else if (path === '/' || path === '') {
    cols.canvas = false;
  }
}


/* A chat is on the screen now: its panels as it left them, or as it starts.

   `chat` is the chat's row, or null at the front door. Not along a strip of
   forks, where the canvas is the strip's and nothing moves. */
function panelsForChat(chat) {
  var id = chat && chat.id ? chat.id : '';
  // The page arriving: what it settles into in the next moment is where it
  // opens, not a move anybody should watch.
  if (!S.readyOnce) PANELS.quietUntil = Date.now() + 2000;
  if (id && id === PANELS.chat) return;
  PANELS.chat = id;
  var task = !!(chat && chat.task);
  var saved = id && task ? panelsAll()[id] : '';
  PANELS.chosen = !!saved;
  if (saved) {
    cols.chat = saved !== 'canvas';
    cols.canvas = saved !== 'chat';
  } else {
    cols.chat = true;
    cols.canvas = task;
  }
  // Something was put on the canvas a moment ago and opening it is what
  // brought this chat: a task picked in the navigation loads its page and
  // then its thread. The page is what was asked for.
  if (Date.now() - PANELS.wantedAt < 2500) cols.canvas = true;
  if (narrow()) {
    var shown = panelsShown();
    if (!shown.canvas && typeof pane !== 'undefined' && pane === 'canvas') cols.canvas = true;
  }
  sbApply(Date.now() < PANELS.quietUntil);
  growSoon();
}

// The person left this chat with the canvas alone on the screen.
function panelsChoseCanvas() {
  var id = CHATS && CHATS.active;
  return !!id && !narrow() && panelsAll()[id] === 'canvas';
}

/* While a chat is being opened, the canvas it brings with it - a task's own
   page - must not overrule what the person chose for that chat. */
function panelsHold(on) { PANELS.hold = !!on && PANELS.chosen; }

/* Something has been put on the canvas: open it, if it is away.

   A page, a run or Settings opened there is not remembered as this chat's:
   its address brings it back on a reload, and the canvas with it. A card
   drawn in this chat is (`keep`), since the card is the chat's own and is on
   the screen from now on, a reload included. */
function canvasIsWanted(keep) {
  if (PANELS.hold) return;
  PANELS.wantedAt = Date.now();
  if (canvasShown() && cols.canvas) return;
  cols.canvas = true;
  if (keep && PANELS.chosen) panelsKeep();
  sbApply(Date.now() < PANELS.quietUntil);
  growInput();
}

/* The canvas put away when there is nothing on it: no card, no page, no run.
   Pressing Rouh is going to the conversation, and a bare canvas beside it
   is only an empty column. Petar, 26 October 2026 (fr_9feadc24353b): the
   canvas should be blank and also closed unless something was put on it. */
function canvasAwayIfBare() {
  if (narrow() || !cols.canvas || layerOpen()) return;
  var out = $('cards');
  if (out && out.querySelector('.card')) return;
  cols.canvas = false;
  sbApply();
  growInput();
}

/* A press of a panel's Hide, or of the rail a hidden panel leaves. */
function panelsPress(which) {
  var now = panelsShown();
  if (which === 'chat') {
    if (now.chat) { if (now.canvas) chatPutAway(); return; }
    chatIsWanted();
    panelsKeep();
    return;
  }
  if (now.canvas) {
    if (!now.chat) return;
    cols.canvas = false;
  } else {
    cols.canvas = true;
    canvasRefill();
  }
  panelsKeep();
  sbApply();
  growInput();
}

/* The canvas brought back with nothing on it, in a task's chat: its task's
   page is what belongs there, as it does when the chat is opened. Only when
   nothing is: a page left on it while it was away is still there. */
function canvasRefill() {
  var chat = CHATS && CHATS.active ? chatById(CHATS.active) : null;
  // A nested chat's task is the one of the chat it came off (`chatHome`), as it is when it is opened.
  var home = chat ? (chat.task ? String(chat.task) : chatHome(chat.id)) : '';
  if (!home || layerOpen()) return;
  try { canvasTask(home); } catch (err) { /* the canvas stays bare */ }
  // A task's page takes the window by itself as it loads (`tasksHold`), and
  // the conversation it was opened beside is what was on the screen.
  chatIsWanted();
}

/* Hidden panels keep their width while they are away, so nothing in them is
   laid out again: the conversation keeps its place in the scroll, a page on
   the canvas its own. A panel coming back keeps it for the length of the
   move and is then given the width of its track. Only at a desk: the
   stylesheet reads `--held-w` there and nowhere else. */
function panelHold(node, key, hide, animate) {
  if (!node) return;
  clearTimeout(PANELS.timers[key]);
  if (hide) {
    if (!animate) { node.classList.remove('held'); return; }
    var w = node.getBoundingClientRect().width;
    if (w > 0) {
      node.style.setProperty('--held-w', Math.round(w) + 'px');
      node.classList.add('held');
    }
    return;
  }
  if (!node.classList.contains('held')) return;
  if (!animate) { node.classList.remove('held'); return; }
  PANELS.timers[key] = window.setTimeout(function () {
    node.classList.remove('held');
  }, PANEL_MS + 40);
}

function reducedMotion() {
  return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
}

function panelsPaint(silent) {
  var app = $('app');
  if (!app) return;
  var now = panelsShown();
  var noChat = !now.chat, noCanvas = !now.canvas;
  var wasChat = app.classList.contains('no-chat');
  var wasCanvas = app.classList.contains('no-canvas');
  if (wasChat !== noChat || wasCanvas !== noCanvas) {
    shared.foldMoved = Date.now();
    var animate = !silent && !reducedMotion() && !narrow();
    if (wasChat !== noChat) panelHold($('chatCol'), 'chat', noChat, animate);
    if (wasCanvas !== noCanvas) panelHold($('canvasPanel'), 'canvas', noCanvas, animate);
    if (!animate) app.style.transition = 'none';
    app.classList.toggle('no-chat', noChat);
    app.classList.toggle('no-canvas', noCanvas);
    if (!animate) requestAnimationFrame(function () { app.style.transition = ''; });
    // A card is read on the canvas while there is one, and in the
    // conversation while there is not. After this has been drawn, and not
    // inside it: putting a card out is what may have asked for the canvas.
    if (wasCanvas !== noCanvas) window.setTimeout(cardsSettle, 0);
    // The address names what is on the screen, and either panel is or is not.
    // The conversation too: beside a page it is the `?chat=` of the address
    // (`addrNow`), and until 29 November 2026 only the canvas moving wrote it,
    // so a chat brought back from its rail beside a page was on the screen and
    // not in the address. A reload then opened the page's own chat instead,
    // and the one the person had been in - a fork, in no list - was lost.
    if (wasCanvas !== noCanvas || wasChat !== noChat) addrTouch();
  }
  panelsCtlPaint(now);
}

/* What each panel's controls say. A hidden button is not in the tab order,
   so the one panel left open has no Hide and the panel away has its rail;
   the stylesheet draws them from `no-chat` and `no-canvas`, and this keeps
   the controls a screen reader is given the same. */
function panelsCtlPaint(now) {
  var both = now.chat && now.canvas;
  var set = [['chatHide', !both], ['canvasHide', !both],
             ['railChat', now.chat], ['railCanvas', now.canvas]];
  for (var i = 0; i < set.length; i++) {
    var btn = $(set[i][0]);
    if (!btn) continue;
    var off = /** @type {boolean} */ (set[i][1]);
    if (off) btn.setAttribute('aria-hidden', 'true'); else btn.removeAttribute('aria-hidden');
    btn.tabIndex = off ? -1 : 0;
  }
}

export { panelsShown, canvasShown, panelsKeep, panelsAtLoad, panelsForChat, panelsChoseCanvas, panelsHold,
  canvasIsWanted, canvasAwayIfBare, panelsPress, panelsPaint };
