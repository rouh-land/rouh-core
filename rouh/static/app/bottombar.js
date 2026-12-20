/* The bar at the foot of a phone: the switch between the chat and what is open.
 *
 * Petar, 16 December 2026, after the first person other than him used a Rouh of her own and could not
 * tell where to go or what was happening: one bar at the bottom of the screen, always in the same place.
 * It replaces the corner glyph that switched between the chat and the canvas (`#canvasToggle`, kept
 * unseen for what still presses it). It held the menu and the orb as well for one evening; the same
 * night he asked for his circle back: "I like the bottom tabs between chat and content. But I would like
 * to keep my old orb/menu combined floating circle." So the circle above the text box is the menu when
 * pressed and the orb when held again (`orbMenuButton` in app/orb.js), and the bar is the switch alone.
 *
 * - The switch: Chats on the left, which opens the list of chats with its New chat box (app/chathome.js;
 *   Petar, 17 December 2026: there is no General, so the chat side's home is the list), except from a
 *   task's or a step's own page, where it opens that page's chat (`pageChatShow`, app/chats.js); on the right what is open on the canvas, by the name the tab's title
 *   already gives it (`addrName`): a task by its number and its title, else the screen's name, else Your
 *   work, which opens the task browser. The side on the screen is filled; only the words change. A
 *   swipe across it does what a press does: to the left goes to what is open, to the right to the chat.
 *
 * Under 900 px only (app.css, `.bbar`): at a desk both panes are on the screen side by side and there is
 * nothing to switch. While the keyboard is up the bar steps aside, so the text box sits on the keyboard.
 * designs/bottom-bar-signposts/ has the design.
 *
 * Back and Forward (Petar, 17 December 2026) stand at the bar's two ends, Back before Chats and Forward
 * after what is open; at a desk the same two stand at the left end of the leftmost pane's head
 * (`navPlace`). Both move through the one history of the address (app/address.js, "Back and Forward"),
 * which is the browser's own, so Alt+Left and Alt+Right, a mouse's side buttons and the browser's Back
 * all agree with them. Held (or pressed with the right button), either lists the last screens that way,
 * each by its name, to jump straight to one. On the phone's home screen app, where no browser swipes
 * back, a swipe in from the left edge goes back, unless that edge already opens the menu (`edge_swipe`).
 */
import { $, el } from 'app/helpers.js';
import { narrow, SB, setPane, typingHere } from 'app/controls.js';
import { addrFolder, addrName, FACE_STATE, navCan, navGo, navList } from 'app/address.js';
import { CANVAS, tasksOpen, tasksViewing } from 'app/runs.js';
import { chShow } from 'app/chathome.js';
import { pageChatShow } from 'app/chats.js';

/** What the person calls the task browser when nothing is open on the canvas. */
var BB_NOTHING = 'Your work';

/** The words on the right hand side of the switch: what is open on the canvas. */
function bbOpenName() {
  var name = '', rel = '';
  try { name = addrName() || ''; } catch (err) { name = ''; }
  try { rel = addrFolder() || ''; } catch (err) { rel = ''; }
  if (!name || (!rel && tasksViewing())) return BB_NOTHING;
  // A task or a step by its number, then its title: "131 Rouh's installer marketplace and Gene…".
  var m = /^(\d+(?:-\d+)*)(?=[.-]|$)/.exec(rel.split('/').pop() || '');
  if (m && name.indexOf(m[1]) !== 0) name = m[1] + ' ' + name;
  return name;
}

function bbPane() {
  var app = $('app');
  return (app && app.getAttribute('data-pane')) || 'chat';
}

/** Whether a press on the left side goes to the chat of the task's or step's page on the screen
    (`pageChatShow`) rather than to the list. */
function bbToPageChat() {
  return bbPane() === 'canvas' && tasksViewing() && !!CANVAS.task;
}

function bbPaint() {
  var chat = $('bbChat'), open = $('bbOpen'), words = $('bbOpenName');
  if (!chat || !open || !words) return;
  var onChat = bbPane() !== 'canvas';
  // The left side says what a press there does: this page's chat, or the list of every chat (a tester,
  // trial 1764: "'Chats' first opens one chat").
  var side = chat.querySelector('span');
  var said = bbToPageChat() ? 'Chat' : 'Chats';
  if (side && side.textContent !== said) side.textContent = said;
  chat.setAttribute('aria-label', said === 'Chat' ? 'Chat about this page' : 'Chats, the list of every chat');
  var name = bbOpenName();
  if (words.textContent !== name) words.textContent = name;
  chat.setAttribute('aria-pressed', onChat ? 'true' : 'false');
  open.setAttribute('aria-pressed', onChat ? 'false' : 'true');
  open.setAttribute('aria-label', (onChat ? 'Show what is open: ' : 'Showing: ') + name);
  open.title = name;
}

/* The keyboard: while it is up and the person is typing, the bar steps aside. */
function bbKeyboard() {
  var vv = window.visualViewport;
  var up = !!vv && typingHere() && vv.height < window.innerHeight - 120;
  document.body.classList.toggle('bbar-kb', up);
}

(function () {
  var bar = $('bottomBar');
  if (!bar) return;
  // Chats, the list and its New chat box, from either side (a swipe still goes back to the chat open).
  // Pressed on a task's or a step's own page, it is that page's chat instead (`pageChatShow`; Petar,
  // 17 December 2026: "I press chat and I expect to go to a chat that is relevant to the tasks"); pressed
  // again on the chat side, the list.
  $('bbChat').addEventListener('click', function () {
    if (bbToPageChat() && pageChatShow()) return;
    chShow();
    setPane('chat');
  });
  $('bbOpen').addEventListener('click', function () {
    // Nothing opened yet: the task browser, which is what the side says.
    if (bbOpenName() === BB_NOTHING && !tasksViewing()) tasksOpen();
    setPane('canvas');
  });
  // A swipe across the switch: left goes to what is open, right to the chat. The click a lift may
  // still send after it is not a press.
  var sw = $('bbSwitch'), from = /** @type {{ x: number, y: number, id: number } | null} */ (null);
  sw.addEventListener('pointerdown', function (e) { from = { x: e.clientX, y: e.clientY, id: e.pointerId }; });
  sw.addEventListener('pointercancel', function () { from = null; });
  sw.addEventListener('pointerup', function (e) {
    var f = from;
    from = null;
    if (!f || f.id !== e.pointerId) return;
    var dx = e.clientX - f.x, dy = e.clientY - f.y;
    if (Math.abs(dx) < 40 || Math.abs(dy) > Math.abs(dx)) return;
    if (dx < 0) $('bbOpen').click(); else setPane('chat');
    var at = performance.now();
    document.addEventListener('click', function (ev) {
      if (performance.now() - at > 400) return;
      ev.preventDefault();
      ev.stopPropagation();
    }, { capture: true, once: true });
  });
  // Said again whenever the address or the pane changes.
  document.addEventListener('rouh:bbar', bbPaint);
  if (window.MutationObserver && $('app')) {
    new MutationObserver(bbPaint).observe($('app'), { attributes: true, attributeFilter: ['data-pane'] });
  }
  window.addEventListener('resize', bbKeyboard);
  if (window.visualViewport) window.visualViewport.addEventListener('resize', bbKeyboard);
  document.addEventListener('focusin', function () { setTimeout(bbKeyboard, 300); });
  document.addEventListener('focusout', function () { setTimeout(bbKeyboard, 50); });
  bbPaint();
}());

/* ---------- Back and Forward ---------- */

/** The four buttons: the bar's two ends on a phone, the pair at a desk. */
function navButtons() {
  return [['bbBack', -1], ['bbFwd', 1], ['navBack', -1], ['navFwd', 1]].map(function (b) {
    return { el: $(/** @type {string} */ (b[0])), way: /** @type {number} */ (b[1]) };
  }).filter(function (b) { return !!b.el; });
}

function navPaint() {
  navButtons().forEach(function (b) {
    var can = navCan(b.way);
    var next = navList(b.way)[0];
    var word = b.way < 0 ? 'Back' : 'Forward';
    b.el.setAttribute('aria-disabled', can ? 'false' : 'true');
    var label = can && next ? word + ' to ' + String(next.n).slice(0, 60) : (b.way < 0 ? 'Back: nothing before this yet' : 'Forward: nothing ahead');
    b.el.setAttribute('aria-label', label);
    b.el.title = label + (narrow() ? '' : (b.way < 0 ? ' (Alt+Left)' : ' (Alt+Right)')) + (can ? '. Hold for the list' : '');
    // At a desk, the name of where it goes, in words beside the arrow (`rouh/first_known.py`, back_words,
    // problem 26034); a phone's bar has no room, and keeps the arrow alone.
    var known = window.RouhKnown;
    var wordEl = /** @type {HTMLElement | null} */ (b.el.querySelector('.kn-nav-word'));
    var say = known && known.on('back_words') && !narrow() && can && next ? String(next.n).slice(0, 18) : '';
    if (say && !wordEl) {
      wordEl = el('span', 'kn-nav-word');
      wordEl.setAttribute('aria-hidden', 'true');
      if (b.way < 0) b.el.appendChild(wordEl); else b.el.insertBefore(wordEl, b.el.firstChild);
      var way = b.way, btn = b.el;
      btn.addEventListener('click', function () {
        var w = /** @type {HTMLElement | null} */ (btn.querySelector('.kn-nav-word'));
        if (w && !w.hidden && known) known.used('back_words', 'went', way < 0 ? 'back' : 'forward');
      });
    }
    if (wordEl) { wordEl.textContent = say; wordEl.hidden = !say; }
    b.el.classList.toggle('kn-has-word', !!say);
  });
}

/* The list a held button opens. */
var NAVL = { open: false, way: -1, from: /** @type {HTMLElement | null} */ (null) };

/** @param {number} way @param {HTMLElement} from */
function navListOpen(way, from) {
  var box = $('navList'), rows = $('navListRows'), head = $('navListHead');
  if (!box || !rows || !head) return;
  var list = navList(way);
  if (!list.length) return;
  head.textContent = way < 0 ? 'Back to' : 'Forward to';
  rows.textContent = '';
  list.forEach(function (it) {
    var li = document.createElement('li');
    li.appendChild(navRow(it, way));
    rows.appendChild(li);
  });
  box.hidden = false;
  var shade = $('navListShade');
  if (shade) shade.hidden = false;
  NAVL.open = true;
  NAVL.way = way;
  NAVL.from = from;
  // Beside the button it came from: over the bar on a phone, under the pair at a desk.
  var r = from.getBoundingClientRect(), vw = window.innerWidth, vh = window.innerHeight;
  var w = Math.min(340, vw - 16);
  box.style.width = w + 'px';
  var left = way < 0 ? r.left : r.right - w;
  box.style.left = Math.max(8, Math.min(vw - w - 8, left)) + 'px';
  if (r.top > vh / 2) { box.style.top = ''; box.style.bottom = Math.round(vh - r.top + 6) + 'px'; }
  else { box.style.bottom = ''; box.style.top = Math.round(r.bottom + 6) + 'px'; }
  var first = /** @type {HTMLElement | null} */ (rows.querySelector('button'));
  if (first) first.focus({ preventScroll: true });
}

/* One step of the list, drawn as a card of the Chats list is (app/chathome.js; Petar, 18 December 2026:
   "should have the icons/emojis and maybe project and status. A little bit like the list of chats, just
   no toggle for subs"): the bar down its left in its project's colour, its emoji and name, its state at
   the right, and under them where it is filed, or what was open beside it. No chevron: a step has no
   sub-chats to fold. */
/** The state's mark, the Chats list's own (`chRow`): a tick, a "!" or a clock. */
var NAV_MARK = /** @type {Record<string, string>} */ ({ done: '<path d="m5 12 4 4L19 6"/>', needs: '<path d="M12 5v9m0 4v.01"/>',
  working: '<circle cx="12" cy="12" r="8"/><path d="M12 7v5l3 2"/>' });
/** A task's status drawn as the chat state it means. */
var NAV_AS = /** @type {Record<string, string>} */ ({ waiting: 'needs', 'in-progress': 'working' });

/** @param {{delta: number, n: string, p: string, e: string, w: string, st: string, cc: string, o: string}} it @param {number} way */
function navRow(it, way) {
  var b = document.createElement('button');
  b.type = 'button';
  b.className = 'nav-list-row';
  if (it.cc) b.style.setProperty('--cc', it.cc);
  var top = document.createElement('span');
  top.className = 'nav-list-top';
  var name = document.createElement('span');
  name.className = 'nav-list-name';
  if (it.e) {
    var face = document.createElement('span');
    face.className = 'nav-list-face';
    face.setAttribute('aria-hidden', 'true');
    face.textContent = it.e;
    name.appendChild(face);
  }
  name.appendChild(document.createTextNode(it.n));
  top.appendChild(name);
  var said = navKind(it.p);
  var state = FACE_STATE[it.st] || '';
  if (state) {
    var look = NAV_AS[it.st] || it.st;
    var chip = document.createElement('span');
    chip.className = 'nav-list-state nav-s-' + (NAV_MARK[look] ? look : 'other');
    if (NAV_MARK[look]) {
      chip.insertAdjacentHTML('beforeend', '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor"'
        + ' stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
        + NAV_MARK[look] + '</svg>');
    }
    chip.appendChild(document.createTextNode(state));
    top.appendChild(chip);
  }
  b.appendChild(top);
  var where = it.w ? '📁 ' + it.w : it.o ? 'beside ' + it.o : '';
  if (where) {
    var line = document.createElement('span');
    line.className = 'nav-list-where';
    line.textContent = where;
    b.appendChild(line);
  }
  b.setAttribute('aria-label', (way < 0 ? 'Back to ' : 'Forward to ') + it.n
    + (said.toLowerCase() !== String(it.n).toLowerCase() ? ', ' + said.toLowerCase() : '')
    + (it.w ? ', in ' + it.w : it.o ? ', beside ' + it.o : '') + (state ? ', ' + state.toLowerCase() : ''));
  b.addEventListener('click', function () { navListClose(false); navGo(it.delta); });
  return b;
}

/** @param {boolean} refocus */
function navListClose(refocus) {
  var box = $('navList');
  if (!box || !NAVL.open) return;
  box.hidden = true;
  var shade = $('navListShade');
  if (shade) shade.hidden = true;
  NAVL.open = false;
  if (refocus && NAVL.from) NAVL.from.focus({ preventScroll: true });
}

/** What kind of screen an address is, in a word, beside its name in the list. @param {string} p */
function navKind(p) {
  var seg = String(p || '').split('?')[0].split('/')[1] || '';
  var KINDS = /** @type {Record<string, string>} */ ({ chat: 'Chat', task: 'Task', project: 'Project', run: 'Run',
    artifact: 'Card', tasks: 'Your work', settings: 'Settings', guide: 'Guide', search: 'Search', live: 'Active',
    memory: 'Rules', synapse: 'Synapse', evolution: 'Evolution', decisions: 'Decisions', actions: 'Actions' });
  return KINDS[seg] || (seg ? seg.charAt(0).toUpperCase() + seg.slice(1).replace(/-/g, ' ') : 'Chats');
}

/** A few words beside a button for a moment. @param {HTMLElement} btn @param {string} words */
function navHint(btn, words) {
  var old = document.querySelector('.nav-hint');
  if (old) old.remove();
  var tip = document.createElement('div');
  tip.className = 'nav-hint';
  tip.setAttribute('role', 'status');
  tip.textContent = words;
  document.body.appendChild(tip);
  var r = btn.getBoundingClientRect(), w = tip.offsetWidth, vw = window.innerWidth;
  tip.style.left = Math.max(8, Math.min(vw - w - 8, r.left + r.width / 2 - w / 2)) + 'px';
  if (r.top > window.innerHeight / 2) tip.style.bottom = Math.round(window.innerHeight - r.top + 6) + 'px';
  else tip.style.top = Math.round(r.bottom + 6) + 'px';
  window.setTimeout(function () { tip.remove(); }, 1800);
}

/* A press goes one screen; a hold (half a second) or a right press opens the list. */
/** @param {HTMLElement} btn @param {number} way */
function navWire(btn, way) {
  var timer = 0, held = false;
  btn.addEventListener('pointerdown', function (e) {
    if (e.button !== 0) return;
    held = false;
    window.clearTimeout(timer);
    timer = window.setTimeout(function () {
      held = true;
      if (navCan(way)) navListOpen(way, btn);
    }, 500);
  });
  ['pointerup', 'pointercancel', 'pointerleave'].forEach(function (k) {
    btn.addEventListener(k, function () { window.clearTimeout(timer); });
  });
  btn.addEventListener('click', function (e) {
    if (held) { held = false; e.preventDefault(); return; }
    if (NAVL.open) navListClose(false);
    // A dimmed one pressed says why it does nothing, beside itself, for a moment.
    if (!navGo(way)) navHint(btn, way < 0 ? 'Nothing to go back to yet' : 'Nothing ahead: go back first');
  });
  btn.addEventListener('contextmenu', function (e) {
    e.preventDefault();
    if (NAVL.open && NAVL.from === btn) return;
    if (navCan(way)) navListOpen(way, btn);
  });
}

/* At a desk: the pair at the start of the head of whichever pane is leftmost. */
function navHead() {
  // The pane at the top left of what is really on the screen (a pane laid out under another is not),
  // past the menu when it stands open at the left.
  var pane = null;
  for (var x = 24; x < Math.min(window.innerWidth, 900) && !pane; x += 48) {
    var at = document.elementFromPoint(x, 30);
    pane = at ? at.closest('#chatCol, #canvasPanel') : null;
  }
  if (!pane) return null;
  var canvas = $('canvasPanel');
  if (pane.id === 'chatCol') {
    var lift = $('chatHeadLift');
    if (lift && !lift.hidden) return lift;
    return /** @type {HTMLElement | null} */ (document.querySelector('#chatSelf .panel-transcript > .crumb'));
  }
  var bar = $('canvasBar');
  if (bar && !bar.hidden) return bar;
  var layers = canvas ? canvas.querySelectorAll('.canvas-layer') : [];
  for (var i = layers.length - 1; i >= 0; i--) {
    var layer = /** @type {HTMLElement} */ (layers[i]);
    if (layer.hidden || !layer.getClientRects().length) continue;
    var h = /** @type {HTMLElement | null} */ (layer.querySelector('.run-head'));
    if (h && h.getClientRects().length) return h;
  }
  return canvas;
}

function navPlace() {
  var pair = $('navPair');
  if (!pair) return;
  if (narrow()) { if (!pair.hidden) pair.hidden = true; return; }
  var head = navHead();
  if (!head) { pair.hidden = true; return; }
  var floating = head.id === 'canvasPanel';
  pair.classList.toggle('nav-pair-float', floating);
  if (pair.parentElement !== head || head.firstElementChild !== pair) head.insertBefore(pair, head.firstChild);
  if (pair.hidden) pair.hidden = false;
}

/** The left edge of the phone's home screen app swipes back: no browser is there to do it. */
function navEdgeSwipes() {
  var nav = /** @type {any} */ (navigator);
  var ios = /iPhone|iPad|iPod/.test(navigator.userAgent || '');
  var app = nav.standalone === true || /RouhMobile\//.test(navigator.userAgent || '');
  if (!ios || !app) return false;
  // The menu's own edge swipe (`edge_swipe`, rouh/first_easy.py) has the left edge when it is on.
  try {
    var node = document.getElementById('rouhFirstEasy');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    if (Array.isArray(got.on) && got.on.indexOf('edge_swipe') >= 0) return false;
  } catch (err) {}
  return true;
}

(function () {
  navButtons().forEach(function (b) { navWire(b.el, b.way); });
  document.addEventListener('rouh:nav', navPaint);
  document.addEventListener('rouh:nav', function () { window.setTimeout(navPlace, 0); });
  document.addEventListener('rouh:bbar', function () { window.setTimeout(navPlace, 0); });
  window.addEventListener('resize', function () { navPlace(); navListClose(false); });
  // The heads are drawn again as screens open and close; the pair follows the one on the left.
  window.setInterval(function () { if (!document.hidden) navPlace(); }, 800);
  document.addEventListener('keydown', function (e) {
    // Alt+Left and Alt+Right are the history's own (app/address.js, `navKey`).
    if (NAVL.open && e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); navListClose(true); }
  }, true);
  // A tap away from the open list closes it and goes nowhere (Petar, 19 December 2026: "when I tap away in
  // case I decide not to go back it doesn't close"). The shade under the list takes the tap, so a page in
  // its frame, which this document hears nothing from, cannot keep it, and what is under it is not pressed.
  var shade = $('navListShade');
  if (shade) {
    shade.addEventListener('pointerdown', function (e) { e.preventDefault(); e.stopPropagation(); navListClose(false); });
    shade.addEventListener('click', function (e) { e.preventDefault(); e.stopPropagation(); navListClose(false); });
  }
  document.addEventListener('pointerdown', function (e) {
    if (!NAVL.open) return;
    var t = e.target instanceof Element ? e.target : null;
    if (t && t.closest('#navList')) return;
    if (t && NAVL.from && NAVL.from.contains(t)) return;
    navListClose(false);
  }, true);
  if (navEdgeSwipes()) {
    var edge = /** @type {{x: number, y: number} | null} */ (null);
    window.addEventListener('touchstart', function (e) {
      edge = null;
      if (e.touches.length !== 1 || !narrow() || SB.open || document.querySelector('dialog[open]')) return;
      var t = e.touches[0];
      if (t.clientX <= 20) edge = { x: t.clientX, y: t.clientY };
    }, { capture: true, passive: true });
    window.addEventListener('touchend', function (e) {
      var f = edge;
      edge = null;
      if (!f || !e.changedTouches.length) return;
      var t = e.changedTouches[0], dx = t.clientX - f.x, dy = Math.abs(t.clientY - f.y);
      if (dx > 70 && dy < dx * 0.5) navGo(-1);
    }, { capture: true, passive: true });
  }
  navPaint();
  navPlace();
}());

export { bbOpenName, bbPaint, navPaint };
