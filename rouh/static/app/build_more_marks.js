/* Showing a run what is meant on the screen itself, rather than in words.
 *
 * Point at a part from Start a run (point_at), Alt-press one (alt_fix), hold two fingers on one (touch_fix),
 * mark several (mark_many) or select some words (select_fix); or change the words where they are
 * (words_edit) or nudge a part's size and space (nudge_part), and have the change written into the brief.
 * app/build_more.js sets them up.
 */
import {
  BRISK, briskAdd, briskOn, briskRow, briskStart, briskUsed, CUT_SKIP, DEFT, deftOn, deftStart, deftUsed,
  FRAMED, KEEN, keenOn, keenStart, keenUsed, NIMBLE, nimbleOn, nimbleStart, nimbleUsed, partSaid, screenName,
  spaceNow, SURE, sureOn, sureUsed, TIDY, tidyOn, tidyUsed
} from 'app/build_more_shared.js';
import { $, el } from 'app/helpers.js';

/* point_at */

var POINT = { on: false, keep: false, at: /** @type {Element | null} */ (null) };

function pointEnd() {
  POINT.on = false;
  var ring = $('pointAtRing');
  if (ring) ring.remove();
  var bar = $('pointAtBar');
  if (bar) bar.remove();
  document.documentElement.classList.remove('pointing-at');
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (dlg && !dlg.open) dlg.showModal();
}

/** @param {Element} node */
function pointPick(node) {
  var line = 'The part I mean: ' + partSaid(node) + ', on ' + screenName() + ' (' + location.pathname + ').';
  pointEnd();
  var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
  if (box) {
    box.value = box.value.replace(/\s+$/, '') + (box.value.trim() ? '\n\n' : '') + line + '\n';
    box.dispatchEvent(new Event('input', { bubbles: true }));
    box.focus();
    box.setSelectionRange(box.value.length, box.value.length);
  }
  keenUsed('point_at', 'pointed', location.pathname + ' ' + node.tagName.toLowerCase());
}

/** @param {number} x @param {number} y @returns {Element | null} */
function pointUnder(x, y) {
  var n = document.elementFromPoint(x, y);
  if (!n || n.closest('#pointAtBar')) return null;
  // A part with words or a name, rather than the line inside a button's picture.
  var up = n.closest('button, a, input, select, textarea, label, summary, li, p, h1, h2, h3, h4, td, th, img, [role]');
  return up || n;
}

function pointStart() {
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (!dlg) return;
  POINT.on = true;
  POINT.keep = true;
  dlg.close();
  document.documentElement.classList.add('pointing-at');
  var ring = el('div', 'point-at-ring');
  ring.id = 'pointAtRing';
  ring.hidden = true;
  document.body.appendChild(ring);
  var bar = el('div', 'point-at-bar');
  bar.id = 'pointAtBar';
  bar.setAttribute('role', 'status');
  bar.appendChild(el('p', null, 'Press the part of the screen you mean.'));
  var stop = el('button', 'ctl small', 'Stop pointing');
  stop.type = 'button';
  stop.addEventListener('click', function (e) { e.stopPropagation(); pointEnd(); });
  bar.appendChild(stop);
  document.body.appendChild(bar);
}

/** Sets up point_at, when it is on. */
function setUpPointAt() {
  if (keenOn('point_at') && KEEN.code && !FRAMED) {
    (function () {
      var box = $('oneStartBrief');
      var dlg = $('oneStartDialog');
      if (!box || !dlg) return;
      var row = el('div', 'brief-where point-at-row');
      row.setAttribute('data-creator-key', 'switch:point_at');
      row.id = 'pointAtRow';
      row.hidden = true;
      row.appendChild(el('p', 'brief-where-say', 'Is it one part of the screen? Point at it, and it is written here.'));
      var go = el('button', 'ctl small', 'Point at it');
      go.type = 'button';
      go.id = 'pointAtBtn';
      go.addEventListener('click', pointStart);
      row.appendChild(go);
      var at = box.closest('.field, label') || box;
      if (!at.parentNode) return;
      at.parentNode.insertBefore(row, at.nextSibling);
      var draw = function () { row.hidden = spaceNow() !== KEEN.code; };
      new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) { draw(); window.setTimeout(draw, 400); } })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
      var pick = $('oneStartSpace');
      if (pick) pick.addEventListener('change', draw);
      // Stepping aside is not closing: what the dialog holds (its pictures, its page) stays, so the
      // dialog's own close is not told of it. In capture, at the dialog, before its own listeners.
      dlg.addEventListener('close', function (e) {
        if (!POINT.keep) return;
        POINT.keep = false;
        e.stopImmediatePropagation();
      }, true);
      document.addEventListener('pointermove', function (e) {
        if (!POINT.on) return;
        var n = pointUnder(e.clientX, e.clientY);
        var ring = $('pointAtRing');
        if (!ring) return;
        POINT.at = n;
        if (!n) { ring.hidden = true; return; }
        var r = n.getBoundingClientRect();
        ring.hidden = false;
        ring.style.left = Math.round(r.left - 3) + 'px';
        ring.style.top = Math.round(r.top - 3) + 'px';
        ring.style.width = Math.round(r.width + 6) + 'px';
        ring.style.height = Math.round(r.height + 6) + 'px';
      }, true);
      ['pointerdown', 'mousedown', 'pointerup', 'mouseup'].forEach(function (t) {
        document.addEventListener(t, function (e) {
          if (!POINT.on || e.target instanceof Element && e.target.closest('#pointAtBar')) return;
          e.preventDefault();
          e.stopPropagation();
        }, true);
      });
      document.addEventListener('click', function (e) {
        if (!POINT.on || e.target instanceof Element && e.target.closest('#pointAtBar')) return;
        e.preventDefault();
        e.stopPropagation();
        var n = pointUnder(e.clientX, e.clientY);
        if (n) pointPick(n);
      }, true);
      document.addEventListener('keydown', function (e) {
        if (POINT.on && e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); pointEnd(); }
      }, true);
    }());
  }
}

/* select_fix */

/** @type {HTMLButtonElement | null} */
var FIX_BUTTON = null;

var FIX = { words: '', part: '' };

/** The part of Rouh's own screen a selection is in, or null where words are not the screen's. @param {Node | null} node */
function fixPartOf(node) {
  var at = node && (node.nodeType === 1 ? /** @type {Element} */ (node) : node.parentElement);
  if (!at || !at.closest) return null;
  if (at.closest('input, textarea, [contenteditable="true"], [contenteditable=""], iframe, .transcript, #transcript, '
    + 'dialog, .select-ask, .select-fix, .one-term-wrap, .xterm, pre, code')) return null;
  return at;
}

function fixHide() { if (FIX_BUTTON) FIX_BUTTON.hidden = true; }

function fixButton() {
  if (FIX_BUTTON) return FIX_BUTTON;
  var b = /** @type {HTMLButtonElement} */ (el('button', 'select-ask select-fix'));
  b.type = 'button';
  b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17v3h3l5.3-5.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z"/></svg>';
  b.appendChild(el('span', null, 'Fix this'));
  b.hidden = true;
  b.addEventListener('mousedown', function (e) { e.preventDefault(); });
  b.addEventListener('click', fixIt);
  document.body.appendChild(b);
  FIX_BUTTON = b;
  return b;
}

function fixLook() {
  var sel = window.getSelection();
  var words = sel && !sel.isCollapsed ? String(sel.toString()).replace(/\s+/g, ' ').trim() : '';
  var at = words && sel ? fixPartOf(sel.anchorNode) : null;
  if (!words || !at || !sel || !fixPartOf(sel.focusNode) || words.length < 2 || words.length > 400 || !/\p{L}/u.test(words)) { fixHide(); return; }
  var rect = sel.getRangeAt(0).getBoundingClientRect();
  if (!rect.width && !rect.height) { fixHide(); return; }
  FIX.words = words.length > 240 ? words.slice(0, 240).replace(/\s+\S*$/, '') + '…' : words;
  var holder = at.closest('button, a, li, p, h1, h2, h3, h4, td, th, label, section, article') || at;
  FIX.part = partSaid(holder);
  var b = fixButton();
  b.hidden = false;
  var w = b.offsetWidth, h = b.offsetHeight;
  var left = rect.left + rect.width / 2 - w / 2;
  // Beside Ask Rouh what this means, when that is offered for the same words.
  var ask = /** @type {HTMLElement | null} */ (document.querySelector('.select-ask:not(.select-fix):not([hidden])'));
  if (ask) left = ask.getBoundingClientRect().right + 8;
  left = Math.max(8, Math.min(left, window.innerWidth - w - 8));
  var top = rect.bottom + 8 + h > window.innerHeight - 8 ? rect.top - h - 8 : rect.bottom + 8;
  b.style.left = Math.round(left) + 'px';
  b.style.top = Math.round(Math.max(8, top)) + 'px';
}

function fixIt() {
  var words = FIX.words, part = FIX.part;
  fixHide();
  if (!words) return;
  try { (window.getSelection() || { removeAllRanges: function () {} }).removeAllRanges(); } catch (err) { /* nothing selected */ }
  keenUsed('select_fix', 'started', location.pathname + ': ' + words.slice(0, 60));
  keenStart(['On ' + screenName() + ' (' + location.pathname + '), these words:', '', '> ' + words, '',
    'They are in ' + part + '.', '', 'What is wrong with them: '].join('\n'));
}

/** Sets up select_fix, when it is on. */
function setUpSelectFix() {
  if (keenOn('select_fix') && KEEN.code && !FRAMED) {
    var FIX_TIMER = 0;
    document.addEventListener('selectionchange', function () {
      window.clearTimeout(FIX_TIMER);
      FIX_TIMER = window.setTimeout(fixLook, 300);
    });
    window.addEventListener('scroll', fixHide, true);
    window.addEventListener('resize', fixHide);
  }
}

/* alt_fix */

/** Sets up alt_fix, when it is on. */
function setUpAltFix() {
  if (briskOn('alt_fix') && BRISK.code && !FRAMED) {
    (function () {
      var row = briskRow('altFixRow', 'alt_fix');
      if (row && window.matchMedia && window.matchMedia('(hover: hover)').matches) {
        row.classList.add('brisk-tip');
        row.appendChild(el('p', 'brief-where-say', 'Next time: hold ' + (/Mac/.test(navigator.platform) ? 'Option' : 'Alt')
          + ' and press any part of a screen, and a run starts here with that part written in.'));
      } else if (row) row.remove();
      /** @param {Event} e */
      var ours = function (e) {
        var m = /** @type {MouseEvent} */ (e);
        if (!m.altKey || m.button !== 0 || POINT.on) return null;
        var t = e.target instanceof Element ? e.target : null;
        if (!t || t.closest('dialog[open], input, textarea, select, [contenteditable="true"], .xterm, .one-term-wrap, iframe')) return null;
        return t;
      };
      ['pointerdown', 'mousedown', 'pointerup', 'mouseup'].forEach(function (type) {
        document.addEventListener(type, function (e) { if (ours(e)) { e.preventDefault(); e.stopPropagation(); } }, true);
      });
      document.addEventListener('click', function (e) {
        if (!ours(e)) return;
        e.preventDefault();
        e.stopPropagation();
        var n = pointUnder(e.clientX, e.clientY);
        if (!n) return;
        briskUsed('alt_fix', 'pressed', location.pathname + ' ' + n.tagName.toLowerCase());
        briskStart(['On ' + screenName() + ' (' + location.pathname + '), this part: ' + partSaid(n) + '.', '', 'What is wrong with it: '].join('\n'));
      }, true);
    }());
  }
}

/* touch_fix */

/** Sets up touch_fix, when it is on. */
function setUpTouchFix() {
  if (nimbleOn('touch_fix') && NIMBLE.code && !FRAMED) {
    (function () {
      var row = briskRow('touchFixRow', 'touch_fix');
      if (row && window.matchMedia && window.matchMedia('(pointer: coarse)').matches) {
        row.classList.add('brisk-tip');
        row.appendChild(el('p', 'brief-where-say', 'Next time: hold two fingers still on any part of a screen for a moment, and a run starts here with that part written in.'));
      } else if (row) row.remove();
      var held = { timer: 0, x: 0, y: 0 };
      var stop = function () { window.clearTimeout(held.timer); held.timer = 0; };
      /** @param {TouchList} ts */
      var mid = function (ts) { return { x: (ts[0].clientX + ts[1].clientX) / 2, y: (ts[0].clientY + ts[1].clientY) / 2 }; };
      document.addEventListener('touchstart', function (e) {
        stop();
        if (e.touches.length !== 2 || POINT.on || document.querySelector('dialog[open]')) return;
        var t = e.target instanceof Element ? e.target : null;
        if (t && t.closest('input, textarea, select, [contenteditable="true"], .xterm, .one-term-wrap, iframe')) return;
        var m = mid(e.touches);
        held.x = m.x; held.y = m.y;
        held.timer = window.setTimeout(function () {
          held.timer = 0;
          var n = pointUnder(held.x, held.y);
          if (!n) return;
          nimbleUsed('touch_fix', 'pressed', location.pathname + ' ' + n.tagName.toLowerCase());
          nimbleStart(['On ' + screenName() + ' (' + location.pathname + '), this part: ' + partSaid(n) + '.', '', 'What is wrong with it: '].join('\n'));
        }, 550);
      }, { passive: true, capture: true });
      document.addEventListener('touchmove', function (e) {
        if (!held.timer) return;
        if (e.touches.length !== 2) { stop(); return; }
        var m = mid(e.touches);
        if (Math.abs(m.x - held.x) > 12 || Math.abs(m.y - held.y) > 12) stop();
      }, { passive: true, capture: true });
      document.addEventListener('touchend', stop, { passive: true, capture: true });
      document.addEventListener('touchcancel', stop, { passive: true, capture: true });
    }());
  }
}

/* mark_many */

/** The parts marked, in the order they were pressed. @type {{node: Element, said: string, ring: HTMLElement}[]} */
var DEFT_MARKS = [];

function marksPlace() {
  DEFT_MARKS.forEach(function (m) {
    var r = m.node.getBoundingClientRect();
    m.ring.style.left = Math.round(r.left - 3) + 'px';
    m.ring.style.top = Math.round(r.top - 3) + 'px';
    m.ring.style.width = Math.round(r.width + 6) + 'px';
    m.ring.style.height = Math.round(r.height + 6) + 'px';
    m.ring.hidden = !m.node.isConnected;
  });
}

function marksClear() {
  DEFT_MARKS.forEach(function (m) { m.ring.remove(); });
  DEFT_MARKS = [];
  marksBar();
}

function marksBar() {
  var bar = $('deftMarkBar');
  if (!DEFT_MARKS.length) { if (bar) bar.remove(); return; }
  if (!bar) {
    bar = el('div', 'point-at-bar deft-bar');
    bar.id = 'deftMarkBar';
    bar.setAttribute('role', 'status');
    bar.appendChild(el('p', null, ''));
    var go = el('button', 'ctl small primary', 'Start a run');
    go.type = 'button';
    go.addEventListener('click', function () {
      var parts = DEFT_MARKS.map(function (m, i) { return (i + 1) + '. ' + m.said; });
      var path = location.pathname;
      deftUsed('mark_many', 'started', path + ' ' + DEFT_MARKS.length + ' parts');
      marksClear();
      deftStart(['On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight
        + ', these ' + parts.length + ' parts:'].concat(parts).concat(['', 'What is wrong with each: ']).join('\n'));
    });
    var x = el('button', 'ctl small', 'Clear');
    x.type = 'button';
    x.addEventListener('click', marksClear);
    bar.append(go, x);
    document.body.appendChild(bar);
  }
  var p = bar.querySelector('p');
  if (p) p.textContent = DEFT_MARKS.length === 1 ? '1 part marked. Shift and ' + (/Mac/.test(navigator.platform) ? 'Option' : 'Alt') + '-press more.'
    : DEFT_MARKS.length + ' parts marked.';
}

/** @param {Element} n */
function markToggle(n) {
  for (var i = 0; i < DEFT_MARKS.length; i++) {
    if (DEFT_MARKS[i].node === n) {
      DEFT_MARKS[i].ring.remove();
      DEFT_MARKS.splice(i, 1);
      DEFT_MARKS.forEach(function (m, j) { m.ring.dataset.n = String(j + 1); });
      marksBar();
      return;
    }
  }
  if (DEFT_MARKS.length >= 12) return;
  var ring = el('div', 'point-at-ring deft-mark');
  ring.dataset.n = String(DEFT_MARKS.length + 1);
  document.body.appendChild(ring);
  DEFT_MARKS.push({ node: n, said: partSaid(n), ring: ring });
  marksPlace();
  marksBar();
}

/** Sets up mark_many, when it is on. */
function setUpMarkMany() {
  if (deftOn('mark_many') && DEFT.code && !FRAMED) {
    (function () {
      // Tells the page's link rule (`helpers.js`) that Shift and Alt on a link is a mark, not the browser's.
      document.documentElement.classList.add('deft-marking');
      var row = briskRow('markManyRow', 'mark_many');
      if (row && window.matchMedia && window.matchMedia('(hover: hover)').matches) {
        row.classList.add('brisk-tip');
        row.appendChild(el('p', 'brief-where-say', 'Several things to fix? Hold Shift and ' + (/Mac/.test(navigator.platform) ? 'Option' : 'Alt')
          + ' and press each part of a screen, then Start a run: one run gets them all.'));
      } else if (row) row.remove();
      /** @param {Event} e */
      var ours = function (e) {
        var m = /** @type {MouseEvent} */ (e);
        if (!m.altKey || !m.shiftKey || m.button !== 0 || POINT.on) return null;
        var t = e.target instanceof Element ? e.target : null;
        if (!t || t.closest('dialog[open], input, textarea, select, [contenteditable="true"], .xterm, .one-term-wrap, iframe, .deft-bar')) return null;
        return t;
      };
      // On the window, in capture, so before Alt-press (alt_fix) and the part's own listeners.
      ['pointerdown', 'mousedown', 'pointerup', 'mouseup'].forEach(function (type) {
        window.addEventListener(type, function (e) { if (ours(e)) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
      });
      window.addEventListener('click', function (e) {
        if (!ours(e)) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        var n = pointUnder(e.clientX, e.clientY);
        if (n) markToggle(n);
      }, true);
      window.addEventListener('scroll', function () { if (DEFT_MARKS.length) marksPlace(); }, true);
      window.addEventListener('resize', function () { if (DEFT_MARKS.length) marksPlace(); });
      document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && DEFT_MARKS.length && !document.querySelector('dialog[open]')) marksClear(); });
    }());
  }
}

/* words_edit */

/** The words being changed: each text node pressed, in its own box while it is typed on.
 * @type {{text: Text, was: string, box: HTMLElement, said: string}[]} */
var EDITS = [];

/** The text node under a point, or null. @param {number} x @param {number} y @returns {{node: Text, at: number} | null} */
function textAt(x, y) {
  var d = /** @type {any} */ (document);
  if (d.caretRangeFromPoint) {
    var r = d.caretRangeFromPoint(x, y);
    if (r && r.startContainer && r.startContainer.nodeType === 3) return { node: r.startContainer, at: r.startOffset };
  } else if (d.caretPositionFromPoint) {
    var p = d.caretPositionFromPoint(x, y);
    if (p && p.offsetNode && p.offsetNode.nodeType === 3) return { node: p.offsetNode, at: p.offset };
  }
  return null;
}

/** The words pressed: the text node under the point, or else the last words of the part pressed, the caret at their end.
 * @param {number} x @param {number} y @returns {{node: Text, at: number} | null} */
function textPressed(x, y) {
  var hit = textAt(x, y);
  if (hit && (hit.node.nodeValue || '').trim()) return hit;
  var n = document.elementFromPoint(x, y);
  if (!n) return null;
  /** @type {Text | null} */
  var last = null;
  for (var c = n.firstChild; c; c = c.nextSibling) if (c.nodeType === 3 && (c.nodeValue || '').trim()) last = /** @type {Text} */ (c);
  return last ? { node: last, at: String(last.nodeValue || '').replace(/\s+$/, '').length } : null;
}

function editsBar() {
  var bar = $('sureEditBar');
  if (!bar) return;
  var n = editsChanged().length;
  var p = bar.querySelector('p');
  if (p) p.textContent = n ? n + (n === 1 ? ' change. ' : ' changes. ') + 'Press more words, or Done.'
    : 'Press any words on the screen and type the new ones.';
}

/** The parts whose words were changed, with what they were and what they are now. */
function editsChanged() {
  return EDITS.filter(function (e) { return String(e.box.innerText || '').replace(/\s+/g, ' ').trim() !== e.was.replace(/\s+/g, ' ').trim(); })
    .map(function (e) { return { was: e.was.replace(/\s+/g, ' ').trim(), now: String(e.box.innerText || '').replace(/\s+/g, ' ').trim(), said: e.said }; });
}

/** The screen put back as it was, and Start a run open again; with the changes written in when done.
 * @param {boolean} done */
function editsEnd(done) {
  var changed = done ? editsChanged() : [];
  EDITS.forEach(function (e) {
    e.text.nodeValue = e.was;
    if (e.box.isConnected) e.box.replaceWith(e.text);
  });
  EDITS = [];
  document.documentElement.classList.remove('sure-editing');
  var bar = $('sureEditBar');
  if (bar) bar.remove();
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (dlg && !dlg.open) dlg.showModal();
  if (!changed.length) { var b = $('wordsEditBtn'); if (b) b.focus(); return; }
  briskAdd(['Change these words on ' + screenName() + ' (' + location.pathname + '), where they are written in the code:']
    .concat(changed.map(function (c, i) { return (i + 1) + '. From "' + c.was + '" to "' + c.now + '" (' + c.said + ')'; }))
    .join('\n') + '\n\nChange each wherever the same words are shown, keep the rest as it is, and land it.');
  sureUsed('words_edit', 'started', location.pathname + ' ' + changed.length + ' changed');
}

/** A text node of the screen, put in a box that can be typed in, the caret where it was pressed.
 * @param {Text} text @param {number} at */
function editsTake(text, at) {
  var up = text.parentElement;
  if (!up) return;
  var box = /** @type {HTMLElement} */ (el('span', 'sure-edit'));
  box.contentEditable = 'true';
  box.spellcheck = true;
  box.setAttribute('role', 'textbox');
  box.setAttribute('aria-label', 'New words for "' + String(text.nodeValue || '').trim().slice(0, 40) + '"');
  EDITS.push({ text: text, was: String(text.nodeValue || ''), box: box, said: partSaid(up) });
  text.replaceWith(box);
  box.appendChild(text);
  box.focus();
  var sel = window.getSelection();
  if (sel) {
    var r = document.createRange();
    r.setStart(text, Math.min(at, (text.nodeValue || '').length));
    r.collapse(true);
    sel.removeAllRanges();
    sel.addRange(r);
  }
  box.addEventListener('input', editsBar);
}

function editsStart() {
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (!dlg) return;
  dlg.close();
  document.documentElement.classList.add('sure-editing');
  var bar = el('div', 'point-at-bar sure-bar');
  bar.id = 'sureEditBar';
  bar.setAttribute('role', 'status');
  bar.appendChild(el('p', null, ''));
  var done = el('button', 'ctl small primary', 'Done');
  done.type = 'button';
  done.addEventListener('click', function () { editsEnd(true); });
  var stop = el('button', 'ctl small', 'Cancel');
  stop.type = 'button';
  stop.addEventListener('click', function () { editsEnd(false); });
  bar.append(done, stop);
  document.body.appendChild(bar);
  editsBar();
}

/** Sets up words_edit, when it is on. */
function setUpWordsEdit() {
  if (sureOn('words_edit') && SURE.code && !FRAMED) {
    (function () {
      var row = briskRow('wordsEditRow', 'words_edit');
      if (!row) return;
      row.appendChild(el('p', 'brief-where-say', 'Is it the wording? Change the words on the screen where they are, and each change is written here.'));
      var go = el('button', 'ctl small', 'Change words here');
      go.type = 'button';
      go.id = 'wordsEditBtn';
      go.addEventListener('click', editsStart);
      row.appendChild(go);
      var editing = function () { return document.documentElement.classList.contains('sure-editing'); };
      /** @param {Event} e */
      var outside = function (e) {
        var t = e.target instanceof Element ? e.target : null;
        return !!t && !t.closest('#sureEditBar');
      };
      // The screen's own listeners hear nothing while words are changed. The pointer's press is not
      // prevented, or the mouse's press after it, which takes the words, would never come.
      window.addEventListener('pointerdown', function (e) {
        if (editing() && outside(e)) e.stopImmediatePropagation();
      }, true);
      window.addEventListener('mousedown', function (e) {
        if (!editing() || !outside(e)) return;
        var t = /** @type {Element} */ (e.target);
        e.stopImmediatePropagation();
        if (t.closest('.sure-edit')) return;
        e.preventDefault();
        var hit = textPressed(e.clientX, e.clientY);
        var up = hit && hit.node.parentElement;
        if (!hit || !up || !(hit.node.nodeValue || '').trim() || up.closest(CUT_SKIP + ', #sureEditBar, .sure-edit')) return;
        editsTake(hit.node, hit.at);
      }, true);
      ['pointerup', 'mouseup', 'click', 'dblclick', 'auxclick', 'contextmenu'].forEach(function (type) {
        window.addEventListener(type, function (e) {
          if (!editing() || !outside(e)) return;
          e.stopImmediatePropagation();
          if (type !== 'pointerup' && type !== 'mouseup') e.preventDefault();
        }, true);
      });
      window.addEventListener('keydown', function (e) {
        if (!editing()) return;
        if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); editsEnd(false); return; }
        var t = e.target instanceof Element ? e.target : null;
        if (!t || !t.closest('.sure-edit')) return;
        // Its own words only: the screen's keys stay out of it, and Enter finishes this part.
        e.stopImmediatePropagation();
        if (e.key === 'Enter') { e.preventDefault(); (/** @type {HTMLElement} */ (t)).blur(); editsBar(); }
      }, true);
    }());
  }
}

/* nudge_part */

/** What a nudge changes, each a step at a time: its name, the property, and the step in px. */
var NUDGES = [
  { key: 'room', said: 'Room inside', prop: 'padding', step: 4 },
  { key: 'around', said: 'Room around', prop: 'margin', step: 4 },
  { key: 'wide', said: 'Width', prop: 'width', step: 8 },
  { key: 'words', said: 'Words', prop: 'font-size', step: 1 }
];

/** The parts nudged, each with its style as it was, what it was in px, and the steps taken.
 * @type {{el: HTMLElement, style: string | null, said: string, from: Record<string, string>, steps: Record<string, number>, x: number, y: number}[]} */
var NUDGED = [];

var NUDGE = { now: -1 };

/** A part's size of one kind, read now, as CSS would write it. @param {Element} n @param {string} prop */
function nudgeRead(n, prop) {
  var cs = getComputedStyle(n);
  if (prop === 'padding') return [cs.paddingTop, cs.paddingRight, cs.paddingBottom, cs.paddingLeft].join(' ').replace(/^(\S+) \1 \1 \1$/, '$1').replace(/^(\S+) (\S+) \1 \2$/, '$1 $2');
  if (prop === 'margin') return [cs.marginTop, cs.marginRight, cs.marginBottom, cs.marginLeft].join(' ').replace(/^(\S+) \1 \1 \1$/, '$1').replace(/^(\S+) (\S+) \1 \2$/, '$1 $2');
  if (prop === 'width') return Math.round(n.getBoundingClientRect().width) + 'px';
  return cs.getPropertyValue(prop);
}

/** The part being nudged drawn as its steps say. @param {number} i */
function nudgeApply(i) {
  var p = NUDGED[i];
  if (!p) return;
  // Back to the part's own style first, so what is not nudged keeps what it had.
  if (p.style === null) p.el.removeAttribute('style'); else p.el.setAttribute('style', p.style);
  var cs = getComputedStyle(p.el);
  NUDGES.forEach(function (k) {
    var s = p.steps[k.key] || 0;
    if (!s) return;
    var d = s * k.step;
    if (k.prop === 'padding' || k.prop === 'margin') {
      var parts = String(p.from[k.key]).split(' ').map(function (v) { return parseFloat(v) || 0; });
      while (parts.length < 4) parts = parts.length === 1 ? [parts[0], parts[0], parts[0], parts[0]] : [parts[0], parts[1], parts[0], parts[1]];
      p.el.style.setProperty(k.prop, parts.map(function (v) { return Math.max(0, v + d) + 'px'; }).join(' '), 'important');
    } else if (k.prop === 'width') {
      p.el.style.setProperty('width', Math.max(8, parseFloat(p.from[k.key]) + d) + 'px', 'important');
      if (cs.display === 'inline') p.el.style.setProperty('display', 'inline-block', 'important');
    } else {
      p.el.style.setProperty(k.prop, Math.max(6, parseFloat(p.from[k.key]) + d) + 'px', 'important');
    }
  });
  if (p.x || p.y) p.el.style.setProperty('translate', p.x + 'px ' + p.y + 'px', 'important');
}

/** What was changed on each part, in words, for the brief. */
function nudgeChanges() {
  /** @type {string[]} */
  var out = [];
  NUDGED.forEach(function (p) {
    /** @type {string[]} */
    var said = [];
    NUDGES.forEach(function (k) {
      if (!p.steps[k.key]) return;
      said.push(k.said.toLowerCase() + ' (' + k.prop + ') from ' + p.from[k.key] + ' to ' + nudgeRead(p.el, k.prop));
    });
    if (p.x || p.y) said.push('moved ' + [p.x ? Math.abs(p.x) + ' px ' + (p.x > 0 ? 'right' : 'left') : '', p.y ? Math.abs(p.y) + ' px ' + (p.y > 0 ? 'down' : 'up') : '']
      .filter(Boolean).join(' and '));
    if (said.length) out.push(p.said + ': ' + said.join('; '));
  });
  return out;
}

/** A part's name for the bar, short. @param {Element} n */
function nudgeName(n) {
  var said = partSaid(n).replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+$/, '');
  return said.length > 70 ? said.slice(0, 70).replace(/\s+\S*$/, '') + '…' : said;
}

function nudgeBar() {
  var bar = $('tidyNudgeBar');
  if (!bar) return;
  var p = NUDGED[NUDGE.now];
  var say = bar.querySelector('.tidy-say');
  var tools = /** @type {HTMLElement | null} */ (bar.querySelector('.tidy-tools'));
  var n = nudgeChanges().length;
  var named = p ? nudgeName(p.el) : '';
  var stop = /…$/.test(named) ? ' ' : '. ';
  if (say) say.textContent = !p ? 'Press the part of the screen to nudge.'
    : 'Nudging ' + named
      + (n ? stop + n + (n === 1 ? ' part changed.' : ' parts changed.') : stop + 'Press another part to nudge it instead.');
  if (tools) tools.hidden = !p;
  NUDGES.forEach(function (k) {
    var v = bar.querySelector('[data-now="' + k.key + '"]');
    if (v && p) v.textContent = nudgeRead(p.el, k.prop);
  });
}

/** Take a part to nudge, or go back to one already taken. @param {HTMLElement} n */
function nudgeTake(n) {
  NUDGED.forEach(function (p) { p.el.classList.remove('tidy-nudged-now'); });
  var at = -1;
  NUDGED.forEach(function (p, i) { if (p.el === n) at = i; });
  if (at < 0) {
    /** @type {Record<string, string>} */
    var from = {};
    NUDGES.forEach(function (k) { from[k.key] = nudgeRead(n, k.prop); });
    NUDGED.push({ el: n, style: n.getAttribute('style'), said: partSaid(n), from: from, steps: {}, x: 0, y: 0 });
    at = NUDGED.length - 1;
  }
  NUDGE.now = at;
  n.classList.add('tidy-nudged-now');
  nudgeBar();
}

/** The screen put back as it was, and Start a run open again; with the changes written in when done.
 * @param {boolean} done */
function nudgeEnd(done) {
  var changed = done ? nudgeChanges() : [];
  NUDGED.forEach(function (p) {
    p.el.classList.remove('tidy-nudged-now');
    if (p.style === null) p.el.removeAttribute('style'); else p.el.setAttribute('style', p.style);
  });
  NUDGED = [];
  NUDGE.now = -1;
  document.documentElement.classList.remove('tidy-nudging');
  var bar = $('tidyNudgeBar');
  if (bar) bar.remove();
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (dlg && !dlg.open) dlg.showModal();
  if (!changed.length) { var b = $('nudgePartBtn'); if (b) b.focus(); return; }
  briskAdd(['Change the size and space of these parts on ' + screenName() + ' (' + location.pathname + '), in a window '
    + window.innerWidth + ' by ' + window.innerHeight + ', as they were nudged on the screen:']
    .concat(changed.map(function (c, i) { return (i + 1) + '. ' + c; }))
    .join('\n') + '\n\nMake each change in the part\'s own style (in its tokens where it has them), check it at 390 and 1440, and land it.');
  tidyUsed('nudge_part', 'started', location.pathname + ' ' + changed.length + ' nudged');
}

/** One step of one kind on the part being nudged. @param {string} key @param {number} by */
function nudgeStep(key, by) {
  var p = NUDGED[NUDGE.now];
  if (!p) return;
  if (key === 'x') p.x += by * 4;
  else if (key === 'y') p.y += by * 4;
  else p.steps[key] = (p.steps[key] || 0) + by;
  nudgeApply(NUDGE.now);
  nudgeBar();
}

function nudgeStart() {
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (!dlg) return;
  dlg.close();
  document.documentElement.classList.add('tidy-nudging');
  var bar = el('div', 'point-at-bar tidy-bar');
  bar.id = 'tidyNudgeBar';
  bar.setAttribute('role', 'group');
  bar.setAttribute('aria-label', 'Nudge a part');
  var say = el('p', 'tidy-say', '');
  say.setAttribute('role', 'status');
  bar.appendChild(say);
  var tools = el('div', 'tidy-tools');
  tools.hidden = true;
  /** @param {string} key @param {string} said @param {string} less @param {string} more */
  var line = function (key, said, less, more) {
    var row = el('div', 'tidy-tool');
    row.appendChild(el('span', 'tidy-tool-name', said));
    var minus = el('button', 'ctl small', '−');
    minus.type = 'button';
    minus.setAttribute('aria-label', less);
    // hover: nothing opens on one; press.js keeps this older title for when the thing is held.
    minus.title = less;
    minus.dataset.nudge = key;
    minus.dataset.by = '-1';
    var now = el('span', 'tidy-tool-now');
    now.dataset.now = key;
    var plus = el('button', 'ctl small', '+');
    plus.type = 'button';
    plus.setAttribute('aria-label', more);
    // hover: nothing opens on one; press.js keeps this older title for when the thing is held.
    plus.title = more;
    plus.dataset.nudge = key;
    plus.dataset.by = '1';
    row.append(minus, now, plus);
    tools.appendChild(row);
  };
  line('room', 'Room inside', 'Less room inside', 'More room inside');
  line('around', 'Room around', 'Less room around', 'More room around');
  line('wide', 'Width', 'Narrower', 'Wider');
  line('words', 'Words', 'Smaller words', 'Bigger words');
  var move = el('div', 'tidy-tool tidy-move');
  move.appendChild(el('span', 'tidy-tool-name', 'Move'));
  [['x', -1, '←', 'Move left'], ['y', -1, '↑', 'Move up'], ['y', 1, '↓', 'Move down'], ['x', 1, '→', 'Move right']].forEach(function (m) {
    var b = el('button', 'ctl small', String(m[2]));
    b.type = 'button';
    b.setAttribute('aria-label', String(m[3]));
    // hover: nothing opens on one; press.js keeps this older title for when the thing is held.
    b.title = String(m[3]);
    b.dataset.nudge = String(m[0]);
    b.dataset.by = String(m[1]);
    move.appendChild(b);
  });
  tools.appendChild(move);
  bar.appendChild(tools);
  tools.addEventListener('click', function (e) {
    var b = e.target instanceof Element ? e.target.closest('button[data-nudge]') : null;
    if (b instanceof HTMLElement) nudgeStep(String(b.dataset.nudge), Number(b.dataset.by));
  });
  var ends = el('div', 'tidy-ends');
  var done = el('button', 'ctl small primary', 'Done');
  done.type = 'button';
  done.addEventListener('click', function () { nudgeEnd(true); });
  var stop = el('button', 'ctl small', 'Cancel');
  stop.type = 'button';
  stop.addEventListener('click', function () { nudgeEnd(false); });
  ends.append(done, stop);
  bar.appendChild(ends);
  document.body.appendChild(bar);
  nudgeBar();
}

/** Sets up nudge_part, when it is on. */
function setUpNudgePart() {
  if (tidyOn('nudge_part') && TIDY.code && !FRAMED) {
    (function () {
      var row = briskRow('nudgePartRow', 'nudge_part');
      if (!row) return;
      row.appendChild(el('p', 'brief-where-say', 'Is it the size or the space? Nudge a part where it stands, and each change is written here in pixels.'));
      var go = el('button', 'ctl small', 'Nudge a part');
      go.type = 'button';
      go.id = 'nudgePartBtn';
      go.addEventListener('click', nudgeStart);
      row.appendChild(go);
      var nudging = function () { return document.documentElement.classList.contains('tidy-nudging'); };
      /** @param {Event} e */
      var outside = function (e) {
        var t = e.target instanceof Element ? e.target : null;
        return !!t && !t.closest('#tidyNudgeBar');
      };
      // The screen's own listeners hear nothing while parts are nudged; a press takes the part pressed.
      ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click', 'dblclick', 'auxclick', 'contextmenu', 'touchstart', 'touchend'].forEach(function (type) {
        window.addEventListener(type, function (e) {
          if (!nudging() || !outside(e)) return;
          e.stopImmediatePropagation();
          if (type !== 'touchstart' && type !== 'touchend') e.preventDefault();
          if (type !== 'click') return;
          var t = /** @type {Element} */ (e.target);
          var part = t.closest('button, a, input, select, textarea, label, img, svg, li, p, h1, h2, h3, h4, span, [class]');
          if (part instanceof HTMLElement && part !== document.body && part !== document.documentElement && !part.closest(CUT_SKIP)) nudgeTake(part);
        }, { capture: true, passive: false });
      });
      window.addEventListener('keydown', function (e) {
        if (!nudging()) return;
        if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); nudgeEnd(false); return; }
        var arrows = { ArrowLeft: ['x', -1], ArrowRight: ['x', 1], ArrowUp: ['y', -1], ArrowDown: ['y', 1] };
        var a = /** @type {Record<string, (string|number)[]>} */ (arrows)[e.key];
        var t = e.target instanceof Element ? e.target : null;
        if (a && NUDGE.now >= 0 && !(t && t.closest('input, textarea'))) {
          e.preventDefault();
          e.stopImmediatePropagation();
          nudgeStep(String(a[0]), Number(a[1]));
        }
      }, true);
    }());
  }
}

export { setUpPointAt, setUpSelectFix, setUpAltFix, setUpTouchFix, setUpMarkMany, setUpWordsEdit, setUpNudgePart };
