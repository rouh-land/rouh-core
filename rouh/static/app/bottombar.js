/* The bar at the foot of a phone: the menu, the switch between the chat and what is open, and the orb.
 *
 * Petar, 16 December 2026, after the first person other than him used a Rouh of her own and could not
 * tell where to go or what was happening: "one bar at the bottom of the screen, always in the same
 * place: [menu button] [Chat | <what's open> switch] [orb]". It replaces the corner glyph that switched
 * between the chat and the canvas (`#canvasToggle`, kept unseen for what still presses it) and the
 * circle above the text box that was the menu when pressed and the orb when held.
 *
 * - The menu button opens and closes the navigation (`sbSet`), and wears the menu's red dot, which
 *   app/notices.js sets with the bell's (`bell`): red only while something inside the menu is.
 * - The switch: Chat on the left; on the right what is open on the canvas, by the name the tab's title
 *   already gives it (`addrName`): a task by its number and its title, else the screen's name, else Your
 *   work, which opens the task browser. The side on the screen is filled; only the words change. A
 *   swipe across it does what a press does: to the left goes to what is open, to the right to the chat.
 * - The orb is drawn in the bar's right hand end (`bbarOn` and `orbTarget` in app/orb.js), and a press
 *   opens it over the whole screen; a red count on it says how many jobs wait on the person
 *   (`rouh:orbwaiting`), and the open orb shows each of them.
 *
 * Under 900 px only (app.css, `.bbar`): at a desk both panes are on the screen side by side and there is
 * nothing to switch. While the keyboard is up the bar steps aside, so the text box sits on the keyboard.
 * designs/bottom-bar-signposts/ has the design.
 */
import { $ } from 'app/helpers.js';
import { sbSet, setPane, typingHere } from 'app/controls.js';
import { addrFolder, addrName } from 'app/address.js';
import { tasksOpen, tasksViewing } from 'app/runs.js';
import { bbarOn } from 'app/orb.js';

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

function bbPaint() {
  var chat = $('bbChat'), open = $('bbOpen'), words = $('bbOpenName'), menu = $('bbMenu');
  if (!chat || !open || !words) return;
  var onChat = bbPane() !== 'canvas';
  var name = bbOpenName();
  if (words.textContent !== name) words.textContent = name;
  chat.setAttribute('aria-pressed', onChat ? 'true' : 'false');
  open.setAttribute('aria-pressed', onChat ? 'false' : 'true');
  open.setAttribute('aria-label', (onChat ? 'Show what is open: ' : 'Showing: ') + name);
  open.title = name;
  if (menu) {
    var app = $('app'), shown = !!app && app.getAttribute('data-sb') === 'over';
    menu.setAttribute('aria-expanded', shown ? 'true' : 'false');
    menu.classList.toggle('is-open', shown);
    var lit = menu.getAttribute('data-lit') || '', n = Number(menu.getAttribute('data-unread')) || 0;
    menu.setAttribute('aria-label', (shown ? 'Close the menu' : 'Open the menu') + (shown ? ''
      : n ? ', ' + n + ' notification' + (n === 1 ? '' : 's') + ' to read'
        : lit ? ', something waiting on you inside' : ''));
  }
}

/* The orb's red count: jobs waiting on the person. It lives in the orb's own layer, over the circle,
   because the circle is drawn there and over the bar. */
var BB_COUNT = { node: /** @type {HTMLElement | null} */ (null), n: 0 };
function bbCountPlace() {
  var node = BB_COUNT.node, box = $('orbBox'), layer = $('orbLayer');
  if (!node || !box || !layer) return;
  var shown = BB_COUNT.n > 0 && bbarOn() && layer.getAttribute('data-orb') !== 'open';
  node.hidden = !shown;
  if (!shown) return;
  node.textContent = BB_COUNT.n > 99 ? '99+' : String(BB_COUNT.n);
  node.style.left = Math.round(box.offsetLeft + box.offsetWidth - 14) + 'px';
  node.style.top = Math.round(box.offsetTop - 6) + 'px';
}
function bbCount(n) {
  BB_COUNT.n = n || 0;
  if (!BB_COUNT.node && $('orbLayer')) {
    var node = document.createElement('span');
    node.className = 'bbar-count';
    node.setAttribute('aria-hidden', 'true');
    node.hidden = true;
    $('orbLayer').appendChild(node);
    BB_COUNT.node = node;
    var box = $('orbBox');
    if (box && window.MutationObserver) {
      new MutationObserver(bbCountPlace).observe(box, { attributes: true, attributeFilter: ['style', 'class'] });
    }
  }
  bbCountPlace();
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
  $('bbChat').addEventListener('click', function () { setPane('chat'); });
  $('bbOpen').addEventListener('click', function () {
    // Nothing opened yet: the task browser, which is what the side says.
    if (bbOpenName() === BB_NOTHING && !tasksViewing()) tasksOpen();
    setPane('canvas');
  });
  $('bbMenu').addEventListener('click', function () {
    var app = $('app');
    sbSet(!(app && app.getAttribute('data-sb') === 'over'));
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
  // Said again whenever the address, the pane or the navigation changes.
  document.addEventListener('rouh:bbar', bbPaint);
  document.addEventListener('rouh:bbarmenu', bbPaint);
  document.addEventListener('rouh:orbwaiting', function (e) {
    bbCount(/** @type {CustomEvent} */ (e).detail ? /** @type {CustomEvent} */ (e).detail.count : 0);
  });
  if (window.MutationObserver && $('app')) {
    new MutationObserver(bbPaint).observe($('app'), { attributes: true, attributeFilter: ['data-pane', 'data-sb'] });
  }
  if ($('orbLayer') && window.MutationObserver) {
    new MutationObserver(bbCountPlace).observe($('orbLayer'), { attributes: true, attributeFilter: ['data-orb'] });
  }
  window.addEventListener('resize', function () { bbCountPlace(); bbKeyboard(); });
  if (window.visualViewport) window.visualViewport.addEventListener('resize', bbKeyboard);
  document.addEventListener('focusin', function () { setTimeout(bbKeyboard, 300); });
  document.addEventListener('focusout', function () { setTimeout(bbKeyboard, 50); });
  bbPaint();
}());

export { bbOpenName, bbPaint };
