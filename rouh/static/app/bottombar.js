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
 */
import { $ } from 'app/helpers.js';
import { setPane, typingHere } from 'app/controls.js';
import { addrFolder, addrName } from 'app/address.js';
import { CANVAS, tasksOpen, tasksViewing } from 'app/runs.js';
import { chHide, chShow } from 'app/chathome.js';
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
    if (bbToPageChat() && pageChatShow()) { chHide(); return; }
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

export { bbOpenName, bbPaint };
