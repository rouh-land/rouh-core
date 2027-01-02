/* Faults the screen finds in itself as it is used, each said once as a notice, with Fix it.
 *
 * A part wider than the window (wide_screen), words too faint (faint_text), cut off (cut_words) or lying
 * over others (text_overlap), a picture out of shape (squashed_pics) or far too big (big_pictures), words
 * no person should see (screen_junk), a press that did nothing (dead_press), a screen that jumped as it
 * drew (jumpy_screen) or has grown heavy (heavy_screen). app/build_more.js sets them up.
 */
import {
  BRISK, briskOn, briskStart, briskUsed, CRISP, crispOn, crispStart, crispUsed, CUT_SKIP, DEFT, deftOn,
  deftStart, deftUsed, FINE, fineOn, fineUsed, FRAMED, KEEN, keenOn, keenStart, keenUsed, NEAT, neatOn,
  neatUsed, NIMBLE, nimbleOn, nimbleStart, nimbleUsed, partSaid, screenName, SHARP, sharpOn, sharpStart,
  sharpUsed, shownNow, SURE, sureOn, sureTexts, sureUsed, themeNow, TIDY, tidyOn, tidyUsed
} from 'app/build_more_shared.js';
import { notify } from 'app/notices.js';

/* wide_screen */

var WIDE = { timer: 0, path: '' };

/** Whether a part that reaches past a box's right edge can be seen there: not hidden, not faded
 * out, and not inside a frame of its own between it and the box (a table that scrolls inside
 * itself, a card that cuts off what it holds, a row of forks that slides by itself, a terminal put
 * away under Read). Such a frame is a part in its own right, and is measured as one; what it cuts
 * off makes nothing slide. Petar, 3 December 2026: the screen said it was wider than the window
 * over parts nobody could see.
 * @param {Element} n @param {Element} box @returns {boolean} */
function wideSeen(n, box) {
  for (var at = /** @type {Element | null} */ (n); at && at !== box; at = at.parentElement) {
    var cs = getComputedStyle(at);
    if (cs.visibility === 'hidden' || cs.visibility === 'collapse') return false;
    if (parseFloat(cs.opacity) < 0.05) return false;
    if (at !== n && (cs.overflowX !== 'visible' || /paint|strict|content/.test(cs.contain))) return false;
    // A fixed layer never makes the page slide, and one parked off the edge is put away, not cut off.
    if (cs.position === 'fixed') return false;
  }
  return true;
}

/** The part inside a box that runs furthest past the box's right edge, its own box or the words in
 * it: the innermost such part, since its holders run past by the same. Only a part that can be
 * seen counts (`wideSeen`), and only one that starts inside the box: one wholly past the edge is
 * parked there (a panel slid away), and what holds it is what runs past, if anything does.
 * @param {Element} box @param {number} edge @returns {{node: Element, over: number} | null} */
function wideCulprit(box, edge) {
  /** @type {{node: Element, over: number} | null} */
  var worst = null;
  var all = box.querySelectorAll('*');
  for (var i = 0; i < all.length; i++) {
    var n = all[i];
    var r = n.getBoundingClientRect();
    if (!r.width || !r.height || r.left >= edge - 1) continue;
    var right = r.right;
    // Words that run out of their own box (a long address with nowhere to break) count from where they end.
    if (n.scrollWidth > n.clientWidth + 2 && n.clientWidth > 0 && getComputedStyle(n).overflowX === 'visible') {
      right = Math.max(right, r.left + n.scrollWidth);
    }
    if (right <= edge + 2) continue;
    // The phone's switch draws its bright pill beside the words, not behind them, so its colour is not found here.
    if (n.closest('[hidden], [aria-hidden="true"], svg *, script, style, template') || !wideSeen(n, box)) continue;
    var over = right - edge;
    if (!worst || over >= worst.over - 1) worst = { node: n, over: Math.max(over, worst ? worst.over : 0) };
  }
  return worst;
}

/** A part of the screen that makes the page, or one of its panes, slide sideways: the part and by
 * how much, or null. A pane is a box that scrolls up and down; one made to scroll sideways only (a
 * row of tabs, a wide table's own frame) is left alone, as is a line cut short with an ellipsis in its own box.
 * @returns {{node: Element, over: number} | null} */
function wideFind() {
  var doc = document.documentElement;
  if (doc.scrollWidth > doc.clientWidth + 2) {
    var got = wideCulprit(document.body, doc.clientWidth);
    if (got) return got;
  }
  var boxes = document.body.querySelectorAll('*');
  for (var i = 0; i < boxes.length; i++) {
    var box = boxes[i];
    if (box.scrollWidth <= box.clientWidth + 2 || box.clientHeight < 120 || box.clientWidth < 200) continue;
    var cs = getComputedStyle(box);
    // A pane that scrolls up and down and also slides, or cuts off, sideways: a part is too wide for it.
    if (!/auto|scroll/.test(cs.overflowY) || !/auto|scroll|hidden|clip/.test(cs.overflowX)) continue;
    if (box.closest('dialog:not([open]), [hidden], [aria-hidden="true"], pre, code, table, .xterm, .one-term-wrap')) continue;
    var r = box.getBoundingClientRect();
    if (!r.width || r.right < 0 || r.left > window.innerWidth) continue;
    var found = wideCulprit(box, r.left + (parseFloat(cs.borderLeftWidth) || 0) + box.clientWidth);
    if (found) return found;
  }
  return null;
}

/** The part that runs past, in words a person would use: what it is, the words or name it shows,
 * and the area of the screen it is in ("the table that starts "Name Price", in the canvas").
 * @param {Element} node @returns {string} */
function widePlain(node) {
  var tag = node.tagName.toLowerCase(), role = node.getAttribute('role') || '';
  var words = String(/** @type {HTMLElement} */ (node).innerText || node.textContent || '').replace(/\s+/g, ' ').trim();
  var name = node.getAttribute('aria-label') || node.getAttribute('title') || node.getAttribute('alt') || '';
  var shown = name || words;
  if (shown.length > 50) shown = shown.slice(0, 50).replace(/\s+\S*$/, '') + '…';
  var what = tag === 'table' || role === 'table' ? 'a table'
    : tag === 'pre' || tag === 'code' ? 'a block of code'
    : tag === 'img' || tag === 'picture' || tag === 'canvas' || tag === 'svg' || tag === 'video' ? 'a picture'
    : tag === 'button' || role === 'button' ? 'the button'
    : tag === 'a' ? 'the link'
    : tag === 'input' || tag === 'textarea' || tag === 'select' ? 'a box to type in'
    : tag === 'iframe' ? 'a page shown inside it'
    : /^h[1-6]$/.test(tag) ? 'the heading'
    : shown ? 'the words' : 'an empty box';
  var said = shown && what !== 'a picture' && what !== 'a box to type in' && what !== 'an empty box'
    ? (what === 'the words' || what === 'the button' || what === 'the link' || what === 'the heading'
      ? ' "' + shown + '"' : ' that starts "' + shown + '"') : '';
  // The area it is in, by the name the screen gives it (Canvas, Conversation, a run, a dialog).
  var area = '';
  for (var up = node.parentElement; up && up !== document.body; up = up.parentElement) {
    var label = up.getAttribute('aria-label') || '';
    if (label && label.length <= 40 && (up.matches('section, article, aside, main, nav, dialog, [role]') || up.id)) {
      area = ', in ' + (/^(a|an|the)\s/i.test(label) ? label.charAt(0).toLowerCase() + label.slice(1) : 'the ' + label.toLowerCase());
      break;
    }
  }
  return what + said + area;
}

function wideLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.wide.' + path)) return; } catch (err) { /* said in this page only */ }
  var first = wideFind();
  if (!first) return;
  // Something sliding in or out is past the edge for a moment: it counts only if it is still there.
  window.setTimeout(function () { wideSay(path, first.node); }, 900);
}

/** @param {string} path @param {Element} was */
function wideSay(path, was) {
  if (location.pathname !== path) return;
  var got = wideFind();
  if (!got || !(got.node === was || got.node.contains(was) || was.contains(got.node))) return;
  try { sessionStorage.setItem('rouh.wide.' + path, '1'); } catch (err) { /* said in this page only */ }
  var part = partSaid(got.node);
  var over = Math.round(got.over);
  var brief = [
    'A screen of Rouh\'s is wider than the window, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight
      + (window.innerWidth <= 600 ? ', a phone' : '') + ', ' + widePlain(got.node) + ' runs ' + over + ' px past the right edge: ' + part + '.',
    '',
    'Make it fit the window at this width and at 390 and 1440, with nothing sliding sideways and no words cut, show it, and land it.'
  ].join('\n');
  notify('This screen is wider than the window.', {
    tone: 'warning', kind: 'wide_screen',
    body: 'On ' + screenName() + ', ' + widePlain(got.node) + ' runs ' + over + ' px past the right edge, so the screen may slide sideways or cut words off. '
      + (KEEN.code ? 'Fix it starts a run to make it fit.' : 'Tell whoever looks after this Rouh.'),
    action: KEEN.code ? {
      label: 'Fix it',
      run: function () { keenUsed('wide_screen', 'fixed', path + ' ' + over + ' px'); keenStart(brief); }
    } : undefined,
    for: 15000
  });
}

function wideSoon() {
  window.clearTimeout(WIDE.timer);
  WIDE.timer = window.setTimeout(wideLook, 1800);
}

/** Sets up wide_screen, when it is on. */
function setUpWideScreen() {
  if (keenOn('wide_screen') && !FRAMED) {
    window.addEventListener('load', wideSoon);
    window.addEventListener('resize', wideSoon);
    wideSoon();
    window.setInterval(function () {
      if (location.pathname !== WIDE.path) { WIDE.path = location.pathname; wideSoon(); }
    }, 1000);
  }
}

/* faint_text, and screen_check's words */

/** @param {string} c @returns {number[] | null} red, green, blue and alpha */
function rgbaOf(c) {
  var m = /rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)/.exec(String(c || ''));
  if (!m) return null;
  var a = m[4] === undefined ? 1 : m[4].slice(-1) === '%' ? parseFloat(m[4]) / 100 : parseFloat(m[4]);
  return [+m[1], +m[2], +m[3], a];
}

/** @param {number[]} top @param {number[]} under */
function blend(top, under) {
  var a = top[3];
  return [top[0] * a + under[0] * (1 - a), top[1] * a + under[1] * (1 - a), top[2] * a + under[2] * (1 - a), 1];
}

/** @param {number[]} c */
function lum(c) {
  var f = function (/** @type {number} */ v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]);
}

/** The colour behind a part, as solid, or null where a picture or a gradient is behind it. @param {Element} n */
function colourBehind(n) {
  /** @type {number[][]} */
  var layers = [];
  for (var at = /** @type {Element | null} */ (n); at; at = at.parentElement) {
    var cs = getComputedStyle(at);
    if (cs.backgroundImage && cs.backgroundImage !== 'none') return null;
    var bg = rgbaOf(cs.backgroundColor);
    if (bg && bg[3] > 0) { layers.push(bg); if (bg[3] >= 1) break; }
  }
  var base = [255, 255, 255, 1];
  if (!layers.length || layers[layers.length - 1][3] < 1) {
    var root = rgbaOf(getComputedStyle(document.documentElement).backgroundColor);
    if (root && root[3] >= 1) base = root;
  }
  for (var i = layers.length - 1; i >= 0; i--) base = blend(layers[i], base);
  return base;
}

/** @param {number[]} c */
function hexOf(c) {
  return '#' + c.slice(0, 3).map(function (v) { return ('0' + Math.round(v).toString(16)).slice(-2); }).join('');
}

/** Words on the screen too faint against what is behind them, faintest first: at most `most`.
 * @param {number} most @param {Element | null} [skip] @returns {{node: Element, ratio: number, fg: string, bg: string}[]} */
function faintFind(most, skip) {
  /** @type {{node: Element, ratio: number, fg: string, bg: string}[]} */
  var got = [];
  var seen = new Set();
  // A card still coming in is faint for a moment, and is read in full right after: it is not measured
  // half way (2 January 2027: "Fix it" on a notice was called too faint while the notice faded in).
  /** @type {Element[]} */
  var moving = [];
  document.getAnimations().forEach(function (a) {
    var on = a.playState === 'running' && /** @type {KeyframeEffect | null} */ (a.effect);
    if (on && on.target && on.getComputedTiming().endTime !== Infinity) moving.push(on.target);
  });
  var walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (var t = walk.nextNode(); t && seen.size < 1500; t = walk.nextNode()) {
    if (!/\p{L}{2}/u.test(String(t.nodeValue || ''))) continue;
    var n = t.parentElement;
    if (!n || seen.has(n)) continue;
    seen.add(n);
    if (skip && skip.contains(n)) continue;
    if (moving.some(function (m) { return m.contains(n); })) continue;
    if (n.closest('[hidden], [aria-hidden="true"], dialog:not([open]), script, style, noscript, option, svg, :disabled, '
      + '[aria-disabled="true"], #bbSwitch, .ease-bubble, .notice, #pointAtBar, .xterm, .one-term-wrap, iframe')) continue;
    var r = n.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || r.bottom < 0 || r.top > window.innerHeight || r.right < 0 || r.left > window.innerWidth) continue;
    var cs = getComputedStyle(n);
    if (cs.visibility !== 'visible' || parseFloat(cs.fontSize) < 6) continue;
    var fg = rgbaOf(cs.color);
    if (!fg) continue;
    var op = 1;
    for (var up = /** @type {Element | null} */ (n); up; up = up.parentElement) op *= parseFloat(getComputedStyle(up).opacity) || 0;
    if (op < 0.05) continue;
    var bg = colourBehind(n);
    if (!bg) continue;
    var shown = blend([fg[0], fg[1], fg[2], fg[3] * op], bg);
    var a = lum(shown), b = lum(bg);
    var ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    if (ratio < 3) got.push({ node: n, ratio: ratio, fg: hexOf(shown), bg: hexOf(bg) });
  }
  got.sort(function (x, y) { return x.ratio - y.ratio; });
  return got.slice(0, most);
}

var FAINT = { timer: 0, path: '' };

function faintLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.faint.' + path)) return; } catch (err) { /* said in this page only */ }
  var dlg = document.querySelector('dialog[open]');
  if (dlg) return;
  var got = faintFind(1)[0];
  if (!got) return;
  try { sessionStorage.setItem('rouh.faint.' + path, '1'); } catch (err) { /* said in this page only */ }
  var ratio = Math.round(got.ratio * 10) / 10;
  var part = partSaid(got.node);
  var theme = themeNow();
  var words = String(/** @type {HTMLElement} */ (got.node).innerText || got.node.textContent || '').replace(/\s+/g, ' ').trim();
  if (words.length > 60) words = words.slice(0, 60).replace(/\s+\S*$/, '') + '…';
  var brief = [
    'Words on a screen of Rouh\'s are too faint to read, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in the ' + theme + ' theme, '
      + part + ' is ' + got.fg + ' on ' + got.bg + ', ' + ratio + ' to 1, where words need 4.5 to 1 (3 to 1 when large).',
    '',
    'Make them readable in both themes with the screen\'s own colour tokens, show it at 390 and 1440, and land it.'
  ].join('\n');
  notify('Some words here are too faint to read.', {
    tone: 'warning', kind: 'faint_text',
    body: 'On ' + screenName() + ', "' + words + '" is ' + got.fg + ' on ' + got.bg + ', ' + ratio + ' to 1 where words need 4.5. '
      + (BRISK.code ? 'Fix it starts a run to make them readable.' : 'Tell whoever looks after this Rouh.'),
    action: BRISK.code ? {
      label: 'Fix it',
      run: function () { briskUsed('faint_text', 'fixed', path + ' ' + ratio); briskStart(brief); }
    } : undefined,
    for: 15000
  });
}

function faintSoon() {
  window.clearTimeout(FAINT.timer);
  FAINT.timer = window.setTimeout(faintLook, 2500);
}

/** Sets up faint_text, when it is on. */
function setUpFaintText() {
  if (briskOn('faint_text') && !FRAMED) {
    window.addEventListener('load', faintSoon);
    faintSoon();
    window.setInterval(function () {
      if (location.pathname !== FAINT.path) { FAINT.path = location.pathname; faintSoon(); }
    }, 1000);
  }
}

/* cut_words */

/** The first words on the screen cut off by the box they are in, with no "…" to say so, or null.
 * @param {Element | null} [skip] @returns {{node: Element, box: Element, words: string, side: string} | null} */
function cutFind(skip) {
  var seen = new Set();
  var walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (var t = walk.nextNode(); t && seen.size < 1500; t = walk.nextNode()) {
    var text = String(t.nodeValue || '');
    if (!/\p{L}{2}/u.test(text)) continue;
    var n = t.parentElement;
    if (!n || (skip && skip.contains(n)) || n.closest(CUT_SKIP)) continue;
    var range = document.createRange();
    range.selectNodeContents(t);
    var tr = range.getBoundingClientRect();
    if (tr.width < 2 || tr.height < 2 || tr.bottom < 0 || tr.top > window.innerHeight || tr.right < 0 || tr.left > window.innerWidth) continue;
    // The nearest box, at most four up, that hides what spills out of it.
    var box = /** @type {Element | null} */ (n);
    for (var up = 0; box && up < 4; up++, box = box.parentElement) {
      if (seen.has(box)) { box = null; break; }
      var cs = getComputedStyle(box);
      var hideX = cs.overflowX === 'hidden' || cs.overflowX === 'clip';
      var hideY = cs.overflowY === 'hidden' || cs.overflowY === 'clip';
      if (!hideX && !hideY) continue;
      seen.add(box);
      var br = box.getBoundingClientRect();
      if (br.width < 8 || br.height < 8) break;
      if (cs.textOverflow === 'ellipsis' || (cs.webkitLineClamp && cs.webkitLineClamp !== 'none')) break;
      var side = hideX && box.scrollWidth > box.clientWidth + 2 && tr.right > br.right + 2 ? 'right'
        : hideY && box.scrollHeight > box.clientHeight + 2 && tr.bottom > br.bottom + 2 ? 'bottom' : '';
      if (side) {
        var words = text.replace(/\s+/g, ' ').trim();
        return { node: n, box: box, words: words.length > 60 ? words.slice(0, 60).replace(/\s+\S*$/, '') + '…' : words, side: side };
      }
      break;
    }
  }
  return null;
}

var CUT = { timer: 0, path: '' };

function cutLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.cut.' + path)) return; } catch (err) { /* said in this page only */ }
  if (document.querySelector('dialog[open]')) return;
  var got = cutFind();
  if (!got) return;
  try { sessionStorage.setItem('rouh.cut.' + path, '1'); } catch (err) { /* said in this page only */ }
  var box = got.box.getBoundingClientRect();
  var brief = [
    'Words on a screen of Rouh\'s are cut off, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight + ', "'
      + got.words + '" in ' + partSaid(got.node) + ' runs past the ' + got.side + ' edge of '
      + (got.box === got.node ? 'its own box' : partSaid(got.box)) + ' (' + Math.round(box.width) + ' by ' + Math.round(box.height)
      + ' px), which hides what does not fit, with no "…" to say so.',
    '',
    'Make the words fit, wrap, or end in "…" with the whole of them in a title, at 390 and 1440, and land it.'
  ].join('\n');
  notify('Some words here are cut off.', {
    tone: 'warning', kind: 'cut_words',
    body: 'On ' + screenName() + ', "' + got.words + '" does not fit its box and is cut. '
      + (NIMBLE.code ? 'Fix it starts a run to make it fit.' : 'Tell whoever looks after this Rouh.'),
    action: NIMBLE.code ? {
      label: 'Fix it',
      run: function () { nimbleUsed('cut_words', 'fixed', path + ' ' + got.words.slice(0, 40)); nimbleStart(brief); }
    } : undefined,
    for: 15000
  });
}

function cutSoon() {
  window.clearTimeout(CUT.timer);
  CUT.timer = window.setTimeout(cutLook, 3000);
}

/** Sets up cut_words, when it is on. */
function setUpCutWords() {
  if (nimbleOn('cut_words') && !FRAMED) {
    window.addEventListener('load', cutSoon);
    cutSoon();
    window.setInterval(function () {
      if (location.pathname !== CUT.path) { CUT.path = location.pathname; cutSoon(); }
    }, 1000);
  }
}

/* squashed_pics */

/** The first picture on the screen drawn out of its own shape, or null.
 * @returns {{node: HTMLImageElement, drawn: string, own: string, way: string} | null} */
function squashFind() {
  var imgs = document.querySelectorAll('img');
  for (var i = 0; i < imgs.length; i++) {
    var img = /** @type {HTMLImageElement} */ (imgs[i]);
    if (!img.complete || !img.naturalWidth || !img.naturalHeight || img.closest(CUT_SKIP)) continue;
    var src = img.currentSrc || img.src || '';
    if (/\.svg(\?|#|$)|^data:image\/svg/i.test(src)) continue;
    var cs = getComputedStyle(img);
    if (cs.objectFit !== 'fill' || cs.visibility !== 'visible' || cs.display === 'none') continue;
    var w = img.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    var h = img.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
    if (w < 24 || h < 24) continue;
    var r = img.getBoundingClientRect();
    if (r.bottom < 0 || r.top > window.innerHeight || r.right < 0 || r.left > window.innerWidth) continue;
    var off = (w / h) / (img.naturalWidth / img.naturalHeight);
    if (off > 0.9 && off < 1.1) continue;
    return { node: img, drawn: Math.round(w) + ' by ' + Math.round(h), own: img.naturalWidth + ' by ' + img.naturalHeight,
      way: off > 1 ? 'stretched wide' : 'squashed thin' };
  }
  return null;
}

var SQUASH = { timer: 0, path: '' };

function squashLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.squash.' + path)) return; } catch (err) { /* said in this page only */ }
  if (document.querySelector('dialog[open]')) return;
  var got = squashFind();
  if (!got) return;
  try { sessionStorage.setItem('rouh.squash.' + path, '1'); } catch (err) { /* said in this page only */ }
  var name = got.node.getAttribute('alt') || 'A picture';
  var brief = [
    'A picture on a screen of Rouh\'s is drawn out of its own shape, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight + ', '
      + partSaid(got.node) + ' is ' + got.way + ': it is drawn ' + got.drawn + ' px, and its own shape is ' + got.own
      + ' (' + (/^data:/.test(got.node.currentSrc || got.node.src) ? 'a picture written into the page'
        : String(got.node.currentSrc || got.node.src).slice(0, 120)) + ').',
    '',
    'Keep its shape (object-fit, or one side set and the other auto), at 390 and 1440, and land it.'
  ].join('\n');
  notify('A picture here is out of shape.', {
    tone: 'warning', kind: 'squashed_pics',
    body: '"' + name.slice(0, 40) + '" on ' + screenName() + ' is ' + got.way + '. '
      + (DEFT.code ? 'Fix it starts a run to keep its shape.' : 'Tell whoever looks after this Rouh.'),
    action: DEFT.code ? {
      label: 'Fix it',
      run: function () { deftUsed('squashed_pics', 'fixed', path + ' ' + got.drawn + ' of ' + got.own); deftStart(brief); }
    } : undefined,
    for: 15000
  });
}

function squashSoon() {
  window.clearTimeout(SQUASH.timer);
  SQUASH.timer = window.setTimeout(squashLook, 3000);
}

/** Sets up squashed_pics, when it is on. */
function setUpSquashedPics() {
  if (deftOn('squashed_pics') && !FRAMED) {
    window.addEventListener('load', squashSoon);
    squashSoon();
    window.setInterval(function () {
      if (location.pathname !== SQUASH.path) { SQUASH.path = location.pathname; squashSoon(); }
    }, 1000);
  }
}

/* screen_junk */

/** What a screen should never show a person, each with how it is said. */
var JUNK = [
  { re: /\bundefined\b/, said: '"undefined"' },
  { re: /\bNaN\b/, said: '"NaN"' },
  { re: /\[object [A-Z][A-Za-z]*\]/, said: '"[object Object]"' },
  { re: /\{\{[^{}]{0,40}\}\}/, said: 'a "{{ }}" left in' },
  { re: /\$\{[^{}]{0,40}\}/, said: 'a "${ }" left in' },
  { re: /^\s*null\s*$/, said: '"null"' }
];

/** The first words on the screen a person should never see, or null.
 * @returns {{node: Element, words: string, said: string} | null} */
function junkFind() {
  var texts = sureTexts(document.querySelector('dialog[open]'), 4000);
  for (var i = 0; i < texts.length; i++) {
    var v = texts[i].nodeValue || '';
    for (var j = 0; j < JUNK.length; j++) {
      if (!JUNK[j].re.test(v)) continue;
      var up = /** @type {Element} */ (texts[i].parentElement);
      var r = up.getBoundingClientRect();
      if (r.bottom < 0 || r.top > window.innerHeight) continue;
      var words = String(/** @type {HTMLElement} */ (up).innerText || v).replace(/\s+/g, ' ').trim();
      if (words.length > 70) words = words.slice(0, 70).replace(/\s+\S*$/, '') + '…';
      return { node: up, words: words, said: JUNK[j].said };
    }
  }
  return null;
}

var JUNKED = { timer: 0, path: '' };

function junkLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.junk.' + path)) return; } catch (err) { /* said in this page only */ }
  if (document.querySelector('dialog[open]') || document.documentElement.classList.contains('sure-editing')) return;
  var got = junkFind();
  if (!got) return;
  try { sessionStorage.setItem('rouh.junk.' + path, '1'); } catch (err) { /* said in this page only */ }
  var brief = [
    'A screen of Rouh\'s shows words from its code that a person should never see, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight + ', '
      + partSaid(got.node) + ' shows ' + got.said + ': "' + got.words + '".',
    '',
    'Find where the value is missing or not turned into words, show what it should say (or nothing, or "not known yet"), check it at 390 and 1440, and land it.'
  ].join('\n');
  notify('Something here shows ' + got.said + '.', {
    tone: 'warning', kind: 'screen_junk',
    body: 'On ' + screenName() + ', "' + got.words + '" shows words from the code, not for a person. '
      + (SURE.code ? 'Fix it starts a run to show what it should.' : 'Tell whoever looks after this Rouh.'),
    action: SURE.code ? {
      label: 'Fix it',
      run: function () { sureUsed('screen_junk', 'fixed', path + ' ' + got.said); deftStart(brief); }
    } : undefined,
    for: 15000
  });
}

function junkSoon() {
  window.clearTimeout(JUNKED.timer);
  JUNKED.timer = window.setTimeout(junkLook, 3000);
}

/** Sets up screen_junk, when it is on. */
function setUpScreenJunk() {
  if (sureOn('screen_junk') && !FRAMED) {
    window.addEventListener('load', junkSoon);
    junkSoon();
    window.setInterval(function () {
      if (location.pathname !== JUNKED.path) { JUNKED.path = location.pathname; junkSoon(); }
    }, 1000);
  }
}

/* text_overlap */

/** Where words lying over other words are not looked for: what floats over everything on purpose.
 *  An open three-dot menu is one (9 December 2026): it lay over a message for the moment Copy link
 *  says "Chat link copied", and the alarm about it landed on top of that very confirmation. */
// hover: names where a tooltip is, so as to leave it out; it makes none.
var OVERLAP_SKIP = CUT_SKIP + ', #ntList, .notices, .nt-card, .point-at-bar, .tidy-bar, [role="tooltip"], .tooltip, dialog, #sbScrim, .calm-myq-list, .slash-list, [role="menu"], .menu';

/** The rectangles the words of a text node are drawn in, one per line. @param {Text} t */
function wordRects(t) {
  var r = document.createRange();
  r.selectNodeContents(t);
  return Array.prototype.slice.call(r.getClientRects()).filter(function (/** @type {DOMRect} */ b) { return b.width > 2 && b.height > 4; });
}

/** Whether a line of words is the top of the screen at a point of it outside another's rectangle.
 * @param {{el: Element, r: DOMRect}} box @param {DOMRect} other */
function seenBeside(box, other) {
  var y = box.r.top + box.r.height / 2;
  for (var f = 0.1; f < 1; f += 0.2) {
    var x = box.r.left + box.r.width * f;
    if (x >= other.left && x <= other.right && y >= other.top && y <= other.bottom) continue;
    var at = document.elementFromPoint(x, y);
    if (at && (box.el === at || box.el.contains(at))) return true;
  }
  return false;
}

/** The nearest part a node scrolls in, or null. @param {Element} n */
function scrollerOf(n) {
  for (var e = n.parentElement; e && e !== document.body; e = e.parentElement) {
    var cs = getComputedStyle(e);
    if (/(auto|scroll)/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 1) return e;
  }
  return null;
}

/** Whether one part's words scroll in a list the other is not in, and the list can still move them out
 * from under it. @param {Element} n @param {Element} other */
function scrollsFree(n, other) {
  var s = scrollerOf(n);
  if (!s || s.contains(other)) return false;
  return s.scrollTop > 1 && s.scrollTop + s.clientHeight < s.scrollHeight - 1;
}

/** Two parts whose words lie over each other on the screen, or null.
 * @returns {{a: Element, b: Element, aw: string, bw: string, px: number} | null} */
function overlapFind() {
  /** @type {{el: Element, r: DOMRect, w: string}[]} */
  var boxes = [];
  var walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  /** @type {Map<Element, boolean>} */
  var seen = new Map();
  for (var n = walk.nextNode(); n && boxes.length < 2500; n = walk.nextNode()) {
    var t = /** @type {Text} */ (n);
    var v = String(t.nodeValue || '').trim();
    if (v.length < 2) continue;
    var up = t.parentElement;
    if (!up) continue;
    var ok = seen.get(up);
    if (ok === undefined) {
      var cs = getComputedStyle(up);
      ok = !up.closest(OVERLAP_SKIP) && shownNow(up) && cs.visibility !== 'hidden' && Number(cs.opacity) > 0.2;
      seen.set(up, ok);
    }
    if (!ok) continue;
    wordRects(t).forEach(function (/** @type {DOMRect} */ r) {
      if (r.bottom > 0 && r.top < window.innerHeight && r.right > 0 && r.left < window.innerWidth) boxes.push({ el: up, r: r, w: v });
    });
  }
  boxes.sort(function (p, q) { return p.r.top - q.r.top; });
  for (var i = 0; i < boxes.length; i++) {
    var a = boxes[i];
    for (var j = i + 1; j < boxes.length && boxes[j].r.top < a.r.bottom; j++) {
      var b = boxes[j];
      if (a.el === b.el || a.el.contains(b.el) || b.el.contains(a.el)) continue;
      var w = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
      var h = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
      // More than a touch: a third of the smaller line's height, and the width of a letter or two.
      if (w < 8 || h < Math.min(a.r.height, b.r.height) / 3) continue;
      // Only where one is drawn over the other: what is on top at the middle of where they meet.
      var top = document.elementFromPoint(Math.max(a.r.left, b.r.left) + w / 2, Math.max(a.r.top, b.r.top) + h / 2);
      if (!top || !(a.el.contains(top) || b.el.contains(top) || top.contains(a.el) || top.contains(b.el))) continue;
      // Both seen somewhere on the screen: words wholly under another layer are not in anybody's way.
      if (!seenBeside(a, b.r) || !seenBeside(b, a.r)) continue;
      // Words that scroll under a part floating over them (Latest, a header) can be scrolled out from under
      // it, unless the list is at its end already and they never can.
      if (scrollsFree(a.el, b.el) || scrollsFree(b.el, a.el)) continue;
      return { a: a.el, b: b.el, aw: a.w.slice(0, 50), bw: b.w.slice(0, 50), px: Math.round(w * h) };
    }
  }
  return null;
}

var OVERLAP = { timer: 0, later: 0, path: '' };

function overlapLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.overlap.' + path)) return; } catch (err) { /* said in this page only */ }
  if (document.querySelector('dialog[open]') || document.documentElement.classList.contains('sure-editing')
    || document.documentElement.classList.contains('tidy-nudging')) return;
  var got = overlapFind();
  if (!got) return;
  try { sessionStorage.setItem('rouh.overlap.' + path, '1'); } catch (err) { /* said in this page only */ }
  var brief = [
    'On a screen of Rouh\'s the words of one part are drawn over the words of another, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight
      + ', scrolled ' + Math.round(window.scrollY) + ' px:',
    '> - ' + partSaid(got.a),
    '> - ' + partSaid(got.b),
    '> They meet over about ' + got.px + ' square px.',
    '',
    'Give each its own room (or move the one that floats out of the other\'s way), check it at 390 and 1440 and scrolled, and land it.'
  ].join('\n');
  notify('Words here lie over other words.', {
    tone: 'warning', kind: 'text_overlap',
    body: '"' + got.aw.slice(0, 30) + '" and "' + got.bw.slice(0, 30) + '" are drawn on top of each other on ' + screenName() + '. '
      + (TIDY.code ? 'Fix it starts a run to give each its room.' : 'Tell whoever looks after this Rouh.'),
    action: TIDY.code ? {
      label: 'Fix it',
      run: function () { tidyUsed('text_overlap', 'fixed', path + ' ' + got.aw.slice(0, 30)); deftStart(brief); }
    } : undefined,
    for: 15000
  });
}

function overlapSoon() {
  window.clearTimeout(OVERLAP.timer);
  OVERLAP.timer = window.setTimeout(overlapLook, 2500);
}

/** Sets up text_overlap, when it is on. */
function setUpTextOverlap() {
  if (tidyOn('text_overlap') && !FRAMED) {
    window.addEventListener('load', overlapSoon);
    overlapSoon();
    // Floating parts meet the words under them as the screen scrolls: looked at again once it stops.
    document.addEventListener('scroll', overlapSoon, { capture: true, passive: true });
    window.addEventListener('resize', overlapSoon);
    // And once the screen has stopped changing: a part drawn later (a pill, a label) meets words too.
    new MutationObserver(function () {
      try { if (sessionStorage.getItem('rouh.overlap.' + location.pathname)) return; } catch (err) { /* looked at again */ }
      // At most once in a while: a screen with a clock or a count on it changes all the time.
      if (OVERLAP.later) return;
      OVERLAP.later = window.setTimeout(function () { OVERLAP.later = 0; overlapLook(); }, 2500);
    }).observe(document.body, { childList: true, subtree: true });
    window.setInterval(function () {
      if (location.pathname !== OVERLAP.path) { OVERLAP.path = location.pathname; overlapSoon(); }
    }, 1000);
  }
}

/* dead_press */

/** What can be pressed, as a press that should do something. */
var DEAD_PRESSABLE = 'button, [role="button"], [role="menuitem"], [role="tab"], a[href="#"], a[href=""]';

/** Where a press doing nothing is not looked for: the notices, the run's own tools, what floats over everything on purpose. */
// hover: names where a tooltip is, so as to leave it out; it makes none.
var DEAD_SKIP = '#ntList, .notices, .nt-card, #oneStartDialog, .point-at-bar, .tidy-bar, .deft-bar, [role="tooltip"], .xterm, '
  + '[disabled], [aria-disabled="true"], [data-dead-ok], input, select, textarea, label';

/** How long a press has to show it did something. */
var DEAD_WAIT = 1500;

/** The press being watched (when it was, and whether anything came of it). @type {{at: number, did: boolean}} */
var DEAD = { at: 0, did: false };

/** What changes by itself (a meter, the orb, a clock) and what is asked every while (a poll): when each was last
 * seen with no press being watched. Only what is not one of them counts as a press doing something. */
var DEAD_BUSY = { parts: new WeakMap(), asks: new Map() };

/** How long something is taken as changing by itself after it last did, and a poll as polling. */
var DEAD_QUIET = 6000;

var DEAD_POLL = 90000;

/** Something asked of the server or another tab: counted only if it is not one asked every while anyway.
 * @param {string} what */
function deadAsk(what) {
  var now = Date.now();
  if (!DEAD.at) { DEAD_BUSY.asks.set(what, now); return; }
  var last = DEAD_BUSY.asks.get(what);
  if (last && now - last < DEAD_POLL && now - DEAD.at > 50) return;
  DEAD.did = true;
}

/** A part changed: counted only if neither it nor the parts around it change by themselves. @param {Element} n */
function deadChanged(n) {
  var now = Date.now();
  if (!DEAD.at) {
    for (var e = /** @type {Element | null} */ (n), i = 0; e && i < 3; e = e.parentElement, i++) DEAD_BUSY.parts.set(e, now);
    return;
  }
  for (var u = /** @type {Element | null} */ (n), j = 0; u && j < 3; u = u.parentElement, j++) {
    var last = DEAD_BUSY.parts.get(u);
    if (last && DEAD.at - last < DEAD_QUIET) return;
  }
  DEAD.did = true;
}

/** The address a request went to, without what changes every time. @param {any} u */
function deadWhere(u) {
  try { return new URL(String(u && u.url ? u.url : u), location.href).pathname; } catch (err) { return String(u); }
}

/** A press that did nothing, named once a button and a screen, with Fix it. @param {Element} b */
function deadSay(b) {
  var path = location.pathname;
  var said = partSaid(b);
  var key = 'rouh.deadPress.' + path + '|' + said.replace(/, \d+ by \d+ at -?\d+,-?\d+$/, '').slice(0, 160);
  try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, '1'); } catch (err) { /* said once in this page only */ }
  var name = String(/** @type {HTMLElement} */ (b).innerText || '').replace(/\s+/g, ' ').trim()
    || b.getAttribute('aria-label') || b.getAttribute('title') || 'a button';
  var brief = [
    'On a screen of Rouh\'s a button was pressed and nothing came of it: nothing near it on the screen changed, nothing new was asked of the server, and the screen did not move, for ' + (DEAD_WAIT / 1000) + ' seconds. The screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight + ':',
    '> - ' + said,
    '',
    'Find what this button is meant to do and make it do it (or say why it cannot, or take it away), check it at 390 and 1440, and land it.'
  ].join('\n');
  notify('That press did nothing.', {
    tone: 'warning', kind: 'dead_press',
    body: '"' + name.slice(0, 40) + '" on ' + screenName() + ' changed nothing when pressed. '
      + (FINE.code ? 'Fix it starts a run to make it work.' : 'Tell whoever looks after this Rouh.'),
    action: FINE.code ? {
      label: 'Fix it',
      run: function () { fineUsed('dead_press', 'fixed', path + ' ' + name.slice(0, 40)); deftStart(brief); }
    } : undefined,
    for: 15000
  });
}

/** Sets up dead_press, when it is on. */
function setUpDeadPress() {
  if (fineOn('dead_press') && !FRAMED) {
    (function () {
      // Anything asked of the server, a tab or a copy counts as something done, unless it is asked every while anyway.
      var f = window.fetch;
      window.fetch = function (u) { deadAsk('fetch ' + deadWhere(u)); return f.apply(window, /** @type {any} */ (arguments)); };
      var xo = XMLHttpRequest.prototype.open;
      XMLHttpRequest.prototype.open = function (m, u) { /** @type {any} */ (this).__deadWhere = deadWhere(u); return xo.apply(this, /** @type {any} */ (arguments)); };
      var xs = XMLHttpRequest.prototype.send;
      XMLHttpRequest.prototype.send = function () { deadAsk('xhr ' + (/** @type {any} */ (this).__deadWhere || '')); return xs.apply(this, /** @type {any} */ (arguments)); };
      var ws = WebSocket.prototype.send;
      WebSocket.prototype.send = function (d) {
        var kind = '';
        try { kind = String(JSON.parse(String(d)).type || ''); } catch (err) { kind = ''; }
        if (kind !== 'ping' && kind !== 'pong') deadAsk('ws ' + kind);
        return ws.apply(this, /** @type {any} */ (arguments));
      };
      var wo = window.open;
      window.open = function () { if (DEAD.at) DEAD.did = true; return wo.apply(window, /** @type {any} */ (arguments)); };
      // A press that opens the browser's own picker (the paperclip's file chooser, a date or a colour) did something,
      // though nothing of the page changes until a file is chosen: the dialog is the browser's, not the page's.
      var ic = HTMLInputElement.prototype.click;
      HTMLInputElement.prototype.click = function () { if (DEAD.at) DEAD.did = true; return ic.apply(this, /** @type {any} */ (arguments)); };
      var isp = HTMLInputElement.prototype.showPicker;
      if (isp) HTMLInputElement.prototype.showPicker = function () { if (DEAD.at) DEAD.did = true; return isp.apply(this, /** @type {any} */ (arguments)); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        var cw = navigator.clipboard.writeText;
        navigator.clipboard.writeText = function () { if (DEAD.at) DEAD.did = true; return cw.apply(navigator.clipboard, /** @type {any} */ (arguments)); };
      }
      // Always watching, so what changes by itself is known before a press is.
      new MutationObserver(function (list) {
        for (var i = 0; i < list.length; i++) {
          var t = list[i].target;
          var n = t instanceof Element ? t : t.parentElement;
          // A tip that goes at any press, and the notices, are not what a press did.
          if (!n || n.closest('#ntList, .notices, .nt-card, [data-rouh-about]')) continue;
          deadChanged(n);
        }
      }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, characterData: true });
      document.addEventListener('click', function (e) {
        var t = e.target instanceof Element ? e.target : null;
        var b = t ? t.closest(DEAD_PRESSABLE) : null;
        if (!b || b.closest(DEAD_SKIP) || !e.isTrusted || DEAD.at) return;
        if (document.documentElement.classList.contains('tidy-nudging') || document.documentElement.classList.contains('sure-editing')) return;
        var pressed = b;
        var where = location.href;
        var focused = document.activeElement;
        DEAD.at = Date.now();
        DEAD.did = false;
        window.setTimeout(function () {
          var took = document.activeElement !== focused && document.activeElement !== pressed && document.activeElement !== document.body
            && !pressed.contains(document.activeElement);
          window.setTimeout(function () {
            var nothing = !DEAD.did && location.href === where && !took && pressed.isConnected;
            DEAD.at = 0;
            if (nothing && shownNow(pressed)) deadSay(pressed);
          }, DEAD_WAIT);
        }, 0);
      }, true);
    }());
  }
}

/* jumpy_screen */

/** The web's own mark for a screen that moves too much as it loads ("needs improvement" from 0.1). */
var JUMP_MARK = 0.1;

/** How long the screen has to hold still before what moved is said. */
var JUMP_SETTLE = 1500;

var JUMP = { path: '', score: 0, parts: /** @type {string[]} */ ([]), timer: 0 };

/** Said at most once a day. @param {number} score @param {string[]} parts */
function jumpSay(score, parts) {
  var path = location.pathname;
  // At most once a day, whichever screen: Rouh's screens share one frame, and what jumps on one jumps on most.
  var key = 'rouh.jumpyScreen';
  var day = new Date().toDateString();
  try { if (localStorage.getItem(key) === day) return; localStorage.setItem(key, day); } catch (err) { /* said in this page only */ }
  var shift = Math.round(score * 100) / 100;
  var brief = [
    'On a screen of Rouh\'s, parts moved by themselves after they were drawn, with nothing pressed: the browser measured a layout shift of '
      + shift + ' (the web\'s own mark for "needs improvement" is ' + JUMP_MARK + '). The screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight + ', these moved:',
  ].concat(parts.map(function (p) { return '> - ' + p; })).concat([
    '',
    'Make them hold still as the screen draws (keep room for what arrives late: a size on pictures, a height on what fills in), check it at 390 and 1440, and land it.'
  ]).join('\n');
  notify('This screen jumped as it drew.', {
    tone: 'warning', kind: 'jumpy_screen',
    body: 'Parts of ' + screenName() + ' moved by themselves after they were drawn (a shift of ' + shift + '). '
      + (NEAT.code ? 'Fix it starts a run to make them hold still.' : 'Tell whoever looks after this Rouh.'),
    action: NEAT.code ? {
      label: 'Fix it',
      run: function () { neatUsed('jumpy_screen', 'fixed', path + ' ' + shift); deftStart(brief); }
    } : undefined,
    for: 15000
  });
}

/** How a part moved, in words. @param {DOMRectReadOnly} a @param {DOMRectReadOnly} b */
function jumpMoved(a, b) {
  var dx = Math.round(b.x - a.x), dy = Math.round(b.y - a.y);
  /** @type {string[]} */
  var said = [];
  if (dy) said.push(Math.abs(dy) + ' px ' + (dy > 0 ? 'down' : 'up'));
  if (dx) said.push(Math.abs(dx) + ' px ' + (dx > 0 ? 'right' : 'left'));
  if (said.length) return 'moved ' + said.join(' and ');
  return 'changed size, from ' + Math.round(a.width) + ' by ' + Math.round(a.height) + ' to ' + Math.round(b.width) + ' by ' + Math.round(b.height);
}

/** Sets up jumpy_screen, when it is on. */
function setUpJumpyScreen() {
  if (neatOn('jumpy_screen') && !FRAMED && typeof PerformanceObserver === 'function'
      && (PerformanceObserver.supportedEntryTypes || []).indexOf('layout-shift') >= 0) {
    (function () {
      new PerformanceObserver(function (list) {
        list.getEntries().forEach(function (/** @type {any} */ e) {
          if (e.hadRecentInput) return;
          if (JUMP.path !== location.pathname) { JUMP.path = location.pathname; JUMP.score = 0; JUMP.parts = []; }
          JUMP.score += e.value;
          (e.sources || []).forEach(function (/** @type {any} */ s) {
            var n = s.node instanceof Element ? s.node : s.node && s.node.parentElement;
            // What floats over everything on purpose is not the screen moving.
            // hover: names where a tooltip is, so as to leave it out; it makes none.
            if (!n || n.closest('#ntList, .notices, .nt-card, [role="tooltip"], dialog')) return;
            var said = partSaid(n).replace(/, \d+ by \d+ at -?\d+,-?\d+$/, '')
              + ', ' + jumpMoved(s.previousRect, s.currentRect);
            if (JUMP.parts.length < 5 && JUMP.parts.indexOf(said) < 0) JUMP.parts.push(said);
          });
        });
        window.clearTimeout(JUMP.timer);
        JUMP.timer = window.setTimeout(function () {
          if (JUMP.score >= JUMP_MARK && JUMP.parts.length && JUMP.path === location.pathname) jumpSay(JUMP.score, JUMP.parts.slice());
        }, JUMP_SETTLE);
      }).observe({ type: 'layout-shift', buffered: true });
    }());
  }
}

/* heavy_screen */

/** More parts than this, and a screen is heavy: every press and every change then costs more. */
var HEAVY_MARK = 15000;

/** How often the screen is counted. */
var HEAVY_EVERY = 20000;

/** The parts that hold the most of the screen, each the narrowest part holding a large share.
 * @param {number} all @returns {{where: string, parts: number}[]} */
function heavyParts(all) {
  /** @type {{n: Element, parts: number}[]} */
  var big = [];
  document.querySelectorAll('body [id], body main, body section, body ul, body ol').forEach(function (n) {
    var parts = n.getElementsByTagName('*').length;
    if (parts >= all * 0.2) big.push({ n: n, parts: parts });
  });
  // The narrowest: a part is left out when a part inside it holds most of what it holds.
  var narrow = big.filter(function (b) {
    return !big.some(function (o) { return o !== b && b.n.contains(o.n) && o.parts >= b.parts * 0.6; });
  });
  narrow.sort(function (a, b) { return b.parts - a.parts; });
  return narrow.slice(0, 3).map(function (b) {
    return { where: partSaid(b.n).replace(/, \d+ by \d+ at -?\d+,-?\d+$/, ''), parts: b.parts };
  });
}

/** Said at most once a day. @param {number} all */
function heavySay(all) {
  var key = 'rouh.heavyScreen';
  var day = new Date().toDateString();
  try { if (localStorage.getItem(key) === day) return; localStorage.setItem(key, day); } catch (err) { /* said in this page only */ }
  var path = location.pathname;
  var parts = heavyParts(all);
  var mins = Math.round(performance.now() / 60000);
  var count = all.toLocaleString('en-GB');
  var brief = [
    'A screen of Rouh\'s has grown too heavy: ' + screenName() + ' (' + path + ') holds ' + count + ' parts (elements), '
      + 'past the ' + HEAVY_MARK.toLocaleString('en-GB') + ' Rouh marks as heavy, ' + mins + ' min after it opened, in a window '
      + window.innerWidth + ' by ' + window.innerHeight + '. Every press, every change and every new message costs more on a screen this size, most on a phone.',
    '',
    'The parts that hold the most:'
  ].concat(parts.map(function (p) { return '- ' + p.where + ': ' + p.parts.toLocaleString('en-GB') + ' parts'; })).concat([
    '',
    'Draw only what is in view or near it (or fold what is far away), keep what is not seen out of the page, check it at 390 and 1440, and land it.'
  ]).join('\n');
  notify('This screen has grown heavy.', {
    tone: 'warning', kind: 'heavy_screen',
    body: screenName() + ' now holds ' + count + ' parts, which makes it slower to use, most on a phone. '
      + 'Fix it starts a run to make it lighter.',
    action: {
      label: 'Fix it',
      run: function () { crispUsed('heavy_screen', 'fixed', path + ' ' + all + ' parts'); crispStart(brief); }
    },
    for: 15000
  });
}

/** Sets up heavy_screen, when it is on. */
function setUpHeavyScreen() {
  if (crispOn('heavy_screen') && CRISP.code && !FRAMED) {
    (function () {
      var look = function () {
        if (document.hidden) return;
        var all = document.getElementsByTagName('*').length;
        if (all > HEAVY_MARK) heavySay(all);
      };
      window.setTimeout(look, 8000);
      window.setInterval(look, HEAVY_EVERY);
    }());
  }
}

/* big_pictures */

/** A picture sent at this many times the pixels it is drawn with, or more, is far bigger than it is shown. */
var BIGPIC_TIMES = 4;

/** And only past this many pixels of its own: a small icon twice its size costs nothing. */
var BIGPIC_PIXELS = 1000000;

/** What a picture weighed as it came, from the browser's timings; 0 when it is not known. @param {string} src */
function bigPicBytes(src) {
  try {
    var got = /** @type {PerformanceResourceTiming[]} */ (performance.getEntriesByName(src));
    var e = got[got.length - 1];
    return e ? (e.encodedBodySize || e.transferSize || 0) : 0;
  } catch (err) { return 0; }
}

/** A size in words. @param {number} b */
function bigPicSize(b) {
  if (!b) return '';
  return b >= 1048576 ? (Math.round(b / 104857.6) / 10) + ' MB' : Math.max(1, Math.round(b / 1024)) + ' KB';
}

/** The pictures on the screen far bigger than they are shown, the heaviest first.
 * @returns {{node: HTMLImageElement, src: string, own: string, drawn: string, times: number, bytes: number}[]} */
function bigPicFind() {
  var dpr = window.devicePixelRatio || 1;
  /** @type {{node: HTMLImageElement, src: string, own: string, drawn: string, times: number, bytes: number}[]} */
  var out = [];
  var seen = /** @type {Record<string, boolean>} */ ({});
  Array.prototype.forEach.call(document.images, function (/** @type {HTMLImageElement} */ img) {
    if (!img.complete || !img.naturalWidth || !img.naturalHeight || !shownNow(img)) return;
    var r = img.getBoundingClientRect();
    if (r.width < 8 || r.height < 8) return;
    var own = img.naturalWidth * img.naturalHeight;
    var drawn = r.width * r.height * dpr * dpr;
    if (own < BIGPIC_PIXELS || own < drawn * BIGPIC_TIMES) return;
    var src = img.currentSrc || img.src || '';
    if (seen[src]) return;
    seen[src] = true;
    out.push({ node: img, src: src, own: img.naturalWidth + ' by ' + img.naturalHeight,
      drawn: Math.round(r.width) + ' by ' + Math.round(r.height), times: Math.round(own / drawn), bytes: bigPicBytes(src) });
  });
  out.sort(function (a, b) { return b.bytes - a.bytes || b.times - a.times; });
  return out;
}

/** Where a picture came from, short. @param {string} src */
function bigPicWhere(src) {
  if (/^data:/.test(src)) return 'a picture written into the page (data:)';
  try { var u = new URL(src, location.href); return u.origin === location.origin ? u.pathname : u.host + u.pathname; } catch (err) { return src.slice(0, 120); }
}

/** Said at most once a day for a screen. @param {ReturnType<typeof bigPicFind>} found */
function bigPicSay(found) {
  var path = location.pathname;
  var key = 'rouh.bigPictures';
  var day = new Date().toDateString();
  try {
    var kept = JSON.parse(localStorage.getItem(key) || '{}');
    if (kept[path] === day) return;
    kept[path] = day;
    localStorage.setItem(key, JSON.stringify(kept));
  } catch (err) { /* said in this page only */ }
  var weight = found.reduce(function (n, f) { return n + f.bytes; }, 0);
  var brief = [
    'Pictures on a screen of Rouh\'s are sent far bigger than they are shown: ' + screenName() + ' (' + path + '), in a window '
      + window.innerWidth + ' by ' + window.innerHeight + ' at ' + (window.devicePixelRatio || 1) + ' device pixels to a pixel, draws '
      + found.length + (found.length === 1 ? ' picture' : ' pictures') + ' with a quarter of its own pixels or fewer'
      + (weight ? ', ' + bigPicSize(weight) + ' in all' : '') + '. Every one is fetched, decoded and held whole, which is slow on a phone and on a slow line.',
    '',
    'The pictures, heaviest first:'
  ].concat(found.slice(0, 6).map(function (f) {
    return '- ' + bigPicWhere(f.src) + ': ' + f.own + ' pixels drawn at ' + f.drawn + ' (' + f.times + ' times the pixels)'
      + (f.bytes ? ', ' + bigPicSize(f.bytes) : '') + '; ' + partSaid(f.node).replace(/, \d+ by \d+ at -?\d+,-?\d+$/, '');
  })).concat([
    '',
    'Send each at about the size it is drawn (a smaller copy made where it is kept, or srcset for the few sizes it is shown at), check it at 390 and 1440, and land it.'
  ]).join('\n');
  notify(found.length === 1 ? 'A picture here is far bigger than it is shown.' : found.length + ' pictures here are far bigger than they are shown.', {
    tone: 'warning', kind: 'big_pictures',
    body: 'This screen fetches ' + (weight ? bigPicSize(weight) + ' of pictures' : 'pictures') + ' it draws far smaller, which is slow on a phone. '
      + 'Fix it starts a run to send them at their size.',
    action: {
      label: 'Fix it',
      run: function () { sharpUsed('big_pictures', 'fixed', path + ' ' + found.length + ' pictures'); sharpStart(brief); }
    },
    for: 15000
  });
}

/** Sets up big_pictures, when it is on. */
function setUpBigPictures() {
  if (sharpOn('big_pictures') && SHARP.code && !FRAMED) {
    (function () {
      var look = function () {
        if (document.hidden) return;
        var found = bigPicFind();
        if (found.length) bigPicSay(found);
      };
      window.setTimeout(look, 6000);
      window.setInterval(look, 20000);
    }());
  }
}

export {
  setUpWideScreen, faintFind, setUpFaintText, setUpCutWords, setUpSquashedPics, setUpScreenJunk,
  setUpTextOverlap, setUpDeadPress, setUpJumpyScreen, setUpHeavyScreen, setUpBigPictures
};
