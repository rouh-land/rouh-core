/* The checks Start a run has a button for: each looks at the screen behind it, lists what it found, and
 * puts that in the brief when asked.
 *
 * Rouh's design rules (screen_check), what cannot be pressed (press_check), what the keyboard cannot reach
 * (keys_check) or shows no focus on (focus_check), the words (words_check), the colours (colour_check), the
 * type (type_check) and the headings (heading_check). app/build_more.js sets them up.
 */
import { faintFind } from 'app/build_more_measure.js';
import {
  BRISK, briskAdd, briskOn, briskRow, briskUsed, CRISP, crispOn, crispRow, crispUsed, DEFT, deftOn, deftUsed,
  FINE, fineOn, fineUsed, FRAMED, NIMBLE, nimbleOn, nimbleUsed, partSaid, PRESS_ASIDE, screenName, SHARP,
  sharpOn, sharpRow, sharpUsed, shownNow, SURE, sureOn, sureTexts, sureUsed, TIDY, tidyOn, tidyUsed,
  typeWhere
} from 'app/build_more_shared.js';
import { $, el } from 'app/helpers.js';

/* screen_check */

/** A part's name, as a screen reader says it. @param {Element} n */
function nameOf(n) {
  var label = n.getAttribute('aria-label') || n.getAttribute('title') || '';
  if (label.trim()) return label.trim();
  var by = n.getAttribute('aria-labelledby');
  if (by) {
    var said = by.split(/\s+/).map(function (id) { var o = document.getElementById(id); return o ? o.textContent || '' : ''; }).join(' ').trim();
    if (said) return said;
  }
  var words = String(/** @type {HTMLElement} */ (n).innerText || '').trim();
  if (words) return words;
  var img = n.querySelector('img[alt]:not([alt=""]), svg title');
  return img ? (img.getAttribute('alt') || img.textContent || '').trim() : '';
}

/** What the screen behind Start a run breaks of Rouh's design rules: a line for each, at most 12. */
function checkScreen() {
  var dlg = $('oneStartDialog');
  /** The same rule broken by the same kind of part (a button on every message) is one line, counted.
   * @type {{line: string, what: string, same: string, more: number}[]} */
  var rows = [];
  /** @param {string} what @param {Element} n */
  var add = function (what, n) {
    var same = what + '|' + n.tagName + '|' + (n.getAttribute('aria-label') || n.getAttribute('title')
      || String(/** @type {HTMLElement} */ (n).innerText || '').trim().slice(0, 40));
    for (var i = 0; i < rows.length; i++) if (rows[i].same === same) { rows[i].more += 1; return; }
    if (rows.length < 12) rows.push({ line: partSaid(n), what: what, same: same, more: 0 });
  };
  /** @param {string} sel */
  var all = function (sel) {
    return Array.prototype.slice.call(document.querySelectorAll(sel)).filter(function (/** @type {Element} */ n) {
      return !(dlg && dlg.contains(n)) && shownNow(n);
    });
  };
  all('button, a[href], [role="button"], [role="link"], [role="tab"], [role="menuitem"]').forEach(function (n) {
    if (!nameOf(n)) add('A button or link with no name', n);
  });
  all('input:not([type="hidden"]):not([type="submit"]):not([type="button"]):not([type="reset"]), select, textarea').forEach(function (n) {
    var id = n.id;
    var labelled = n.getAttribute('aria-label') || n.getAttribute('aria-labelledby') || n.getAttribute('title')
      || n.closest('label') || (id && document.querySelector('label[for="' + (window.CSS && CSS.escape ? CSS.escape(id) : id) + '"]'));
    if (!labelled) add('A box with no label' + (n.getAttribute('placeholder') ? ' (only a placeholder, which goes as it is typed in)' : ''), n);
  });
  all('img:not([alt])').forEach(function (n) { add('A picture with no words for who cannot see it', n); });
  var phone = window.innerWidth <= 600;
  if (phone) {
    all('button, [role="button"], input[type="checkbox"], input[type="radio"], select, summary').forEach(function (n) {
      var r = n.getBoundingClientRect();
      if (r.width < 44 - 0.5 || r.height < 44 - 0.5) add('Smaller than 44 by 44 px to press on a phone', n);
    });
  }
  faintFind(3, dlg).forEach(function (f) {
    if (rows.length < 12) rows.push({ line: partSaid(f.node), what: 'Words too faint, ' + f.fg + ' on ' + f.bg + ', ' + (Math.round(f.ratio * 10) / 10) + ' to 1', same: '', more: 0 });
  });
  var found = rows.map(function (r) {
    return r.what + (r.more ? ', ' + (r.more + 1) + ' like this one' : '') + ': ' + r.line;
  });
  return { found: found, phone: phone };
}

/** Sets up screen_check, when it is on. */
function setUpScreenCheck() {
  if (briskOn('screen_check') && BRISK.code && !FRAMED) {
    (function () {
      var row = briskRow('screenCheckRow', 'screen_check');
      if (!row) return;
      row.appendChild(el('p', 'brief-where-say', 'Check the screen behind against Rouh\'s design rules, and put what is wrong in the brief.'));
      var go = el('button', 'ctl small', 'Check this screen');
      go.type = 'button';
      go.id = 'screenCheckBtn';
      row.appendChild(go);
      var out = el('div', 'brisk-check');
      out.id = 'screenCheckOut';
      out.setAttribute('role', 'status');
      out.hidden = true;
      row.appendChild(out);
      var dlg = $('oneStartDialog');
      if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
      go.addEventListener('click', function () {
        var got = checkScreen();
        out.textContent = '';
        out.hidden = false;
        var where = screenName() + ' (' + location.pathname + ')';
        briskUsed('screen_check', 'checked', location.pathname + ' ' + got.found.length + ' found');
        if (!got.found.length) {
          out.appendChild(el('p', 'brisk-check-say', 'Nothing on ' + where + ' breaks the rules it checks.'
            + (got.phone ? '' : ' Targets of 44 px are checked at a phone\'s width.')));
          return;
        }
        out.appendChild(el('p', 'brisk-check-say', got.found.length + (got.found.length === 12 ? ' or more' : '')
          + ' things on ' + where + ' break Rouh\'s design rules' + (got.phone ? '' : ' (targets of 44 px are checked at a phone\'s width)') + ':'));
        var ul = el('ul', 'brisk-check-list');
        // On the screen, without the part's place in the page's code, which is for the run.
        got.found.forEach(function (f) { ul.appendChild(el('li', null, f.replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+$/, ''))); });
        out.appendChild(ul);
        var put = el('button', 'ctl small', 'Put it in the brief');
        put.type = 'button';
        put.addEventListener('click', function () {
          briskAdd(['What Check this screen found on ' + where + ', in a window ' + window.innerWidth + ' by ' + window.innerHeight + ':']
            .concat(got.found.map(function (f) { return '- ' + f; })).join('\n')
            + '\n\nMake each of them meet the rule, at 390 and 1440, in both themes, and land it.');
          out.hidden = true;
        });
        out.appendChild(put);
      });
    }());
  }
}

/* press_check */

/** The buttons and links of the screen behind Start a run that another part lies over, so a press
 * never reaches them: a line for each kind, at most 10. */
function pressCovered() {
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  // A modal dialog makes everything under it out of reach, so it steps aside while the screen is
  // looked at, in the same moment, and its own close is not told of it (PRESS_ASIDE).
  if (dlg && dlg.open) {
    PRESS_ASIDE.on = true;
    dlg.close();
    try { return pressLook(null); } finally {
      dlg.showModal();
      var back = $('pressCheckBtn');
      if (back) back.focus();
    }
  }
  return pressLook(dlg);
}

/** Whether a point of a part is inside every box around it that hides what spills out: a part
 * scrolled out of its list is out of sight, not covered. @param {Element} n @param {number} x @param {number} y */
function inClips(n, x, y) {
  for (var up = n.parentElement; up && up !== document.body; up = up.parentElement) {
    var cs = getComputedStyle(up);
    if (cs.overflowX === 'visible' && cs.overflowY === 'visible') continue;
    var r = up.getBoundingClientRect();
    if (x < r.left || x > r.right || y < r.top || y > r.bottom) return false;
  }
  return true;
}

/** @param {Element | null} dlg */
function pressLook(dlg) {
  /** @type {{line: string, same: string, more: number}[]} */
  var rows = [];
  var all = document.querySelectorAll('button, a[href], [role="button"], [role="link"], [role="tab"], summary, input[type="checkbox"], input[type="radio"], select');
  for (var i = 0; i < all.length; i++) {
    var n = all[i];
    if ((dlg && dlg.contains(n)) || !shownNow(n) || n.closest(':disabled, [aria-disabled="true"], #pointAtBar, .notice')) continue;
    var r = n.getBoundingClientRect();
    var x = r.left + r.width / 2, y = r.top + r.height / 2;
    if (x < 1 || y < 1 || x > window.innerWidth - 1 || y > window.innerHeight - 1) continue;
    if (getComputedStyle(n).pointerEvents === 'none' || !inClips(n, x, y)) continue;
    var under = document.elementsFromPoint(x, y).filter(function (o) { return !(dlg && (o === dlg || dlg.contains(o))); });
    var top = under[0];
    // Nothing over it, or what is on top is the part itself, something inside it, or what holds it.
    if (!top || top === n || n.contains(top) || top.contains(n)) continue;
    var same = n.tagName + '|' + (n.getAttribute('aria-label') || String(/** @type {HTMLElement} */ (n).innerText || '').trim().slice(0, 40)) + '|' + top.tagName + top.className;
    var had = rows.filter(function (row) { return row.same === same; })[0];
    if (had) { had.more += 1; continue; }
    if (rows.length < 10) rows.push({ line: partSaid(n) + ', under ' + partSaid(top), same: same, more: 0 });
  }
  return rows.map(function (row) { return row.line + (row.more ? ', and ' + row.more + ' more like it' : ''); });
}

/** Sets up press_check, when it is on. */
function setUpPressCheck() {
  if (nimbleOn('press_check') && NIMBLE.code && !FRAMED) {
    (function () {
      var row = briskRow('pressCheckRow', 'press_check');
      if (!row) return;
      row.appendChild(el('p', 'brief-where-say', 'Find the buttons and links on the screen behind that another part covers, so a press never reaches them.'));
      var go = el('button', 'ctl small', 'What cannot be pressed here');
      go.type = 'button';
      go.id = 'pressCheckBtn';
      row.appendChild(go);
      var out = el('div', 'brisk-check');
      out.id = 'pressCheckOut';
      out.setAttribute('role', 'status');
      out.hidden = true;
      row.appendChild(out);
      var dlg = $('oneStartDialog');
      if (dlg) {
        new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
          .observe(dlg, { attributes: true, attributeFilter: ['open'] });
        // Stepping aside to look is not closing: in capture, before the dialog's own listeners.
        dlg.addEventListener('close', function (e) {
          if (!PRESS_ASIDE.on) return;
          PRESS_ASIDE.on = false;
          e.stopImmediatePropagation();
        }, true);
      }
      go.addEventListener('click', function () {
        var found = pressCovered();
        var where = screenName() + ' (' + location.pathname + ')';
        out.textContent = '';
        out.hidden = false;
        nimbleUsed('press_check', 'checked', location.pathname + ' ' + found.length + ' covered');
        if (!found.length) {
          out.appendChild(el('p', 'brisk-check-say', 'Every button and link in view on ' + where + ' can be pressed: nothing lies over one.'));
          return;
        }
        out.appendChild(el('p', 'brisk-check-say', found.length + (found.length === 10 ? ' or more' : '') + ' things on ' + where
          + ' cannot be pressed, because another part lies over them:'));
        var ul = el('ul', 'brisk-check-list');
        found.forEach(function (f) { ul.appendChild(el('li', null, f.replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+/g, ''))); });
        out.appendChild(ul);
        var put = el('button', 'ctl small', 'Put it in the brief');
        put.type = 'button';
        put.addEventListener('click', function () {
          briskAdd(['What cannot be pressed on ' + where + ', in a window ' + window.innerWidth + ' by ' + window.innerHeight
            + ' (the part named after "under" lies over it at its middle):'].concat(found.map(function (f) { return '- ' + f; })).join('\n')
            + '\n\nMake each of them reachable, at 390 and 1440, and land it.');
          out.hidden = true;
        });
        out.appendChild(put);
      });
    }());
  }
}

/* keys_check */

/** What Tab reaches by itself. */
var KEYS_REACH = 'a[href], button, input, select, textarea, summary, iframe, label, [tabindex], [contenteditable="true"], [contenteditable=""]';

/** The parts of the screen behind Start a run a mouse can press and Tab cannot reach, and those
 * that jump the Tab order: a line for each kind, at most 10. */
function keysLook() {
  var dlg = $('oneStartDialog');
  /** @type {{line: string, same: string, more: number}[]} */
  var rows = [];
  /** @param {string} what @param {Element} n */
  var add = function (what, n) {
    var same = what + '|' + n.tagName + '|' + Array.prototype.slice.call(n.classList, 0, 2).join('.');
    var had = rows.filter(function (row) { return row.same === same; })[0];
    if (had) { had.more += 1; return; }
    if (rows.length < 10) rows.push({ line: what + ': ' + partSaid(n), same: same, more: 0 });
  };
  var all = document.querySelectorAll('body *');
  for (var i = 0; i < all.length && i < 6000; i++) {
    var n = all[i];
    if ((dlg && dlg.contains(n)) || n.closest('svg, .deft-bar, .deft-mark, #pointAtBar, .notice') || !shownNow(n)) continue;
    var tab = n.getAttribute('tabindex');
    if (tab !== null && parseInt(tab, 10) > 0) { add('It jumps the Tab order (tabindex ' + tab + ')', n); continue; }
    if (n.matches(KEYS_REACH) || n.closest(KEYS_REACH)) continue;
    var cs = getComputedStyle(n);
    var says = cs.cursor === 'pointer' && !(n.parentElement && getComputedStyle(n.parentElement).cursor === 'pointer');
    if (says || n.hasAttribute('onclick')) add('A mouse can press it and Tab never reaches it', n);
  }
  return rows.map(function (row) { return row.line + (row.more ? ', and ' + row.more + ' more like it' : ''); });
}

/** Sets up keys_check, when it is on. */
function setUpKeysCheck() {
  if (deftOn('keys_check') && DEFT.code && !FRAMED) {
    (function () {
      var row = briskRow('keysCheckRow', 'keys_check');
      if (!row) return;
      row.appendChild(el('p', 'brief-where-say', 'Find what on the screen behind a mouse can press and the keyboard\'s Tab never reaches.'));
      var go = el('button', 'ctl small', 'Check with the keyboard');
      go.type = 'button';
      go.id = 'keysCheckBtn';
      row.appendChild(go);
      var out = el('div', 'brisk-check');
      out.id = 'keysCheckOut';
      out.setAttribute('role', 'status');
      out.hidden = true;
      row.appendChild(out);
      var dlg = $('oneStartDialog');
      if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
      go.addEventListener('click', function () {
        var found = keysLook();
        var where = screenName() + ' (' + location.pathname + ')';
        out.textContent = '';
        out.hidden = false;
        deftUsed('keys_check', 'checked', location.pathname + ' ' + found.length + ' found');
        if (!found.length) {
          out.appendChild(el('p', 'brisk-check-say', 'Everything a mouse can press on ' + where + ' can be reached with Tab too, in order.'));
          return;
        }
        out.appendChild(el('p', 'brisk-check-say', found.length === 1 ? '1 thing on ' + where + ' does not work from the keyboard:'
          : found.length + (found.length === 10 ? ' or more' : '') + ' things on ' + where + ' do not work from the keyboard:'));
        var ul = el('ul', 'brisk-check-list');
        found.forEach(function (f) { ul.appendChild(el('li', null, f.replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+/g, ''))); });
        out.appendChild(ul);
        var put = el('button', 'ctl small', 'Put it in the brief');
        put.type = 'button';
        put.addEventListener('click', function () {
          briskAdd(['What does not work from the keyboard on ' + where + ', in a window ' + window.innerWidth + ' by ' + window.innerHeight + ':']
            .concat(found.map(function (f) { return '- ' + f; })).join('\n')
            + '\n\nMake each a real button or link that Tab reaches in reading order, with a visible focus, and land it.');
          out.hidden = true;
        });
        out.appendChild(put);
      });
    }());
  }
}

/* words_check */

/** Rouh's writing rules a screen's own words can be checked against. */
var WORD_RULES = [
  { re: /—/, said: 'A long dash, where Rouh writes a plain dash' },
  { re: /\bclick here\b/i, said: '"Click here", where the link should say where it goes' },
  { re: /\b([A-Za-z]{2,})\s+\1\b/i, said: 'A word written twice' },
  { re: /\b(TODO|FIXME|lorem ipsum)\b/i, said: 'Words left in from building it' },
  { re: /\b(e\.g\.|i\.e\.|etc\.)/i, said: 'Latin shorthand, where plain words read better ("for example", "that is")' },
  { re: /[!?]{2,}/, said: 'Two or more ! or ? together' },
  { re: /\b[A-Z]{2,}(?:\s+[A-Z]{2,}){2,}\b/, said: 'Words in capitals, which read as shouting' }
];

/** The screen's own words behind Start a run that break the rules: a line for each, at most 12. */
function wordsLook() {
  var dlg = $('oneStartDialog');
  /** @type {{line: string, same: string, more: number}[]} */
  var rows = [];
  var texts = sureTexts(dlg, 6000);
  for (var i = 0; i < texts.length; i++) {
    var v = String(texts[i].nodeValue || '').replace(/\s+/g, ' ').trim();
    for (var j = 0; j < WORD_RULES.length; j++) {
      var m = WORD_RULES[j].re.exec(v);
      if (!m) continue;
      var at = Math.max(0, m.index - 30);
      var bit = (at ? '…' : '') + v.slice(at, m.index + m[0].length + 30).trim() + (m.index + m[0].length + 30 < v.length ? '…' : '');
      var same = WORD_RULES[j].said + '|' + v.slice(0, 60);
      var had = rows.filter(function (row) { return row.same === same; })[0];
      if (had) { had.more += 1; continue; }
      var where = /\(([^()]*)\), \d+ by \d+ at -?\d+,-?\d+$/.exec(partSaid(/** @type {Element} */ (texts[i].parentElement)));
      if (rows.length < 12) rows.push({ line: WORD_RULES[j].said + ': "' + bit + '"' + (where ? ' (' + where[1] + ')' : ''), same: same, more: 0 });
    }
  }
  return rows.map(function (row) { return row.line + (row.more ? ', and ' + row.more + ' more like it' : ''); });
}

/** Sets up words_check, when it is on. */
function setUpWordsCheck() {
  if (sureOn('words_check') && SURE.code && !FRAMED) {
    (function () {
      var row = briskRow('wordsCheckRow', 'words_check');
      if (!row) return;
      row.appendChild(el('p', 'brief-where-say', 'Check the screen behind\'s own words against Rouh\'s writing rules.'));
      var go = el('button', 'ctl small', 'Check the words');
      go.type = 'button';
      go.id = 'wordsCheckBtn';
      row.appendChild(go);
      var out = el('div', 'brisk-check');
      out.id = 'wordsCheckOut';
      out.setAttribute('role', 'status');
      out.hidden = true;
      row.appendChild(out);
      var dlg = $('oneStartDialog');
      if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
      go.addEventListener('click', function () {
        var found = wordsLook();
        var where = screenName() + ' (' + location.pathname + ')';
        out.textContent = '';
        out.hidden = false;
        sureUsed('words_check', 'checked', location.pathname + ' ' + found.length + ' found');
        if (!found.length) {
          out.appendChild(el('p', 'brisk-check-say', 'The words on ' + where + ' keep to the rules it checks: no long dash, no "click here", no word twice, nothing left in from building it, no shorthand, no shouting.'));
          return;
        }
        out.appendChild(el('p', 'brisk-check-say', found.length === 1 ? '1 thing in the words on ' + where + ':'
          : found.length + (found.length === 12 ? ' or more' : '') + ' things in the words on ' + where + ':'));
        var ul = el('ul', 'brisk-check-list');
        found.forEach(function (f) { ul.appendChild(el('li', null, f.replace(/ \([^()]*\)(, and \d+ more like it)?$/, '$1'))); });
        out.appendChild(ul);
        var put = el('button', 'ctl small', 'Put it in the brief');
        put.type = 'button';
        put.addEventListener('click', function () {
          briskAdd(['What Check the words found on ' + where + ':'].concat(found.map(function (f) { return '- ' + f; })).join('\n')
            + '\n\nWrite each in plain words, keeping to Rouh\'s writing rules, and land it.');
          out.hidden = true;
        });
        out.appendChild(put);
      });
    }());
  }
}

/* focus_check */

/** What the keyboard reaches. */
var FOCUS_REACH = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), '
  + 'textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"]), [contenteditable="true"], [contenteditable=""]';

/** How a part and the two around it look, in the ways a focus is shown. @param {Element} n */
function focusLook(n) {
  /** @type {string[]} */
  var out = [];
  for (var e = /** @type {Element | null} */ (n), i = 0; e && i < 3; e = e.parentElement, i++) {
    var cs = getComputedStyle(e);
    out.push([cs.outlineStyle, cs.outlineWidth, cs.outlineColor, cs.boxShadow, cs.backgroundColor, cs.borderTopColor,
      cs.borderBottomColor, cs.color, cs.textDecorationLine, i === 0 ? cs.transform : ''].join('|'));
  }
  return out.join('#');
}

/** The parts of the screen behind Start a run the keyboard reaches that look no different focused:
 * a line for each kind, at most 12, how many were tried, and how many could not be judged in this browser.
 * @returns {{rows: string[], tried: number, unjudged: number}} */
function focusLookAll() {
  var dlg = $('oneStartDialog');
  /** @type {{line: string, same: string, more: number}[]} */
  var rows = [];
  var tried = 0, unjudged = 0;
  var was = document.activeElement;
  var all = document.querySelectorAll(FOCUS_REACH);
  for (var i = 0; i < all.length && tried < 150; i++) {
    var n = /** @type {HTMLElement} */ (all[i]);
    if ((dlg && dlg.contains(n)) || n.closest('.tidy-bar, .notice, #ntList, [inert]') || !shownNow(n)) continue;
    var r = n.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    var before = focusLook(n);
    try { n.focus(/** @type {FocusOptions} */ (/** @type {any} */ ({ preventScroll: true, focusVisible: true }))); } catch (err) { continue; }
    if (document.activeElement !== n) continue;
    // A browser that will not show the focus as the keyboard would cannot be judged by it.
    if (!n.matches(':focus-visible')) { n.blur(); unjudged += 1; continue; }
    tried += 1;
    var after = focusLook(n);
    n.blur();
    if (after !== before) continue;
    var same = n.tagName + '|' + Array.prototype.slice.call(n.classList, 0, 2).join('.');
    var had = rows.filter(function (row) { return row.same === same; })[0];
    if (had) { had.more += 1; continue; }
    if (rows.length < 12) rows.push({ line: 'No sign of focus: ' + partSaid(n), same: same, more: 0 });
  }
  if (was instanceof HTMLElement) { try { was.focus({ preventScroll: true }); } catch (err) { /* it may have gone */ } }
  return { rows: rows.map(function (row) { return row.line + (row.more ? ', and ' + row.more + ' more like it' : ''); }), tried: tried, unjudged: unjudged };
}

/** Sets up focus_check, when it is on. */
function setUpFocusCheck() {
  if (tidyOn('focus_check') && TIDY.code && !FRAMED) {
    (function () {
      var row = briskRow('focusCheckRow', 'focus_check');
      if (!row) return;
      row.appendChild(el('p', 'brief-where-say', 'Find what on the screen behind shows no sign when the keyboard reaches it.'));
      var go = el('button', 'ctl small', 'Check the focus');
      go.type = 'button';
      go.id = 'focusCheckBtn';
      row.appendChild(go);
      var out = el('div', 'brisk-check');
      out.id = 'focusCheckOut';
      out.setAttribute('role', 'status');
      out.hidden = true;
      row.appendChild(out);
      var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
      if (!dlg) return;
      var d = dlg;
      new MutationObserver(function () { if (!d.open && !PRESS_ASIDE.on) { out.hidden = true; out.textContent = ''; } })
        .observe(d, { attributes: true, attributeFilter: ['open'] });
      go.addEventListener('click', function () {
        // The screen behind cannot take the focus while Start a run is open over it: set aside a moment, as the
        // screen is read, and open again with the brief as it was.
        PRESS_ASIDE.on = true;
        d.close();
        var got = focusLookAll();
        d.showModal();
        PRESS_ASIDE.on = false;
        go.focus();
        var found = got.rows;
        var where = screenName() + ' (' + location.pathname + ')';
        out.textContent = '';
        out.hidden = false;
        tidyUsed('focus_check', 'checked', location.pathname + ' ' + found.length + ' of ' + got.tried);
        if (!found.length) {
          out.appendChild(el('p', 'brisk-check-say', got.tried ? 'All ' + got.tried + ' parts the keyboard reaches on ' + where + ' show when they have the focus.'
            : got.unjudged ? 'This browser does not show the focus as the keyboard would when it is checked, so nothing could be judged. Check it in Chrome or Edge.'
            : 'Nothing on ' + where + ' could be reached with the keyboard to check.'));
          return;
        }
        out.appendChild(el('p', 'brisk-check-say', (found.length === 12 ? '12 or more' : String(found.length)) + ' of the ' + got.tried
          + ' parts the keyboard reaches on ' + where + (found.length === 1 ? ' shows' : ' show') + ' no sign of the focus:'));
        var ul = el('ul', 'brisk-check-list');
        found.forEach(function (f) { ul.appendChild(el('li', null, f.replace(/^No sign of focus: /, '').replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+/g, ''))); });
        out.appendChild(ul);
        var put = el('button', 'ctl small', 'Put it in the brief');
        put.type = 'button';
        put.addEventListener('click', function () {
          briskAdd(['What shows no sign of the focus on ' + where + ', in a window ' + window.innerWidth + ' by ' + window.innerHeight + ':']
            .concat(found.map(function (f) { return '- ' + f.replace(/^No sign of focus: /, ''); })).join('\n')
            + '\n\nGive each a visible focus (a ring of the accent colour on :focus-visible, kept apart from hover), and land it.');
          out.hidden = true;
        });
        out.appendChild(put);
      });
    }());
  }
}

/* colour_check */

/** The values of the screen's tokens that are colours, each as the browser draws it. @returns {string[]} */
function tokenColours() {
  /** @type {Set<string>} */
  var names = new Set();
  Array.prototype.forEach.call(document.styleSheets, function (/** @type {CSSStyleSheet} */ sheet) {
    var rules;
    try { rules = sheet.cssRules; } catch (err) { return; }
    /** @param {CSSRuleList} list */
    var walk = function (list) {
      Array.prototype.forEach.call(list, function (/** @type {any} */ r) {
        if (r.cssRules && !r.selectorText) { walk(r.cssRules); return; }
        if (!r.style || !/(^|,)\s*(:root|html|body)\b/.test(String(r.selectorText || ''))) return;
        for (var i = 0; i < r.style.length; i++) if (r.style[i].indexOf('--') === 0) names.add(r.style[i]);
      });
    };
    walk(rules);
  });
  var probe = document.createElement('span');
  probe.style.display = 'none';
  document.body.appendChild(probe);
  /** @type {Set<string>} */
  var out = new Set();
  names.forEach(function (n) {
    probe.style.color = '';
    probe.style.color = 'var(' + n + ')';
    var v = getComputedStyle(probe).color;
    // A token that is not a colour leaves the probe its default, the body's colour, which is a token too.
    if (v) out.add(colourKey(v));
  });
  probe.remove();
  return Array.from(out);
}

/** A colour as numbers, alpha last. @param {string} v @returns {number[] | null} */
function colourNums(v) {
  var m = /rgba?\(([^)]+)\)/.exec(v);
  if (!m) return null;
  var p = m[1].split(/[\s,/]+/).filter(Boolean).map(Number);
  if (p.length < 3) return null;
  return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1];
}

/** @param {string} v */
function colourKey(v) {
  var n = colourNums(v);
  return n ? n.map(function (x, i) { return i < 3 ? Math.round(x) : Math.round(x * 100) / 100; }).join(',') : v;
}

/** Whether a colour is near one of the tokens. @param {string} key @param {number[][]} toks */
function colourKnown(key, toks) {
  // A colour mixed from tokens (color-mix) is drawn as color(srgb ...): made of tokens, so it is one of them.
  if (/^color\(/.test(key)) return true;
  var n = colourNums('rgba(' + key + ')');
  if (!n) return true;
  if (n[3] === 0) return true;
  return toks.some(function (t) {
    return Math.abs(t[0] - n[0]) <= 2 && Math.abs(t[1] - n[1]) <= 2 && Math.abs(t[2] - n[2]) <= 2 && Math.abs(t[3] - n[3]) <= 0.03;
  });
}

/** The colours of the screen behind Start a run that are none of its tokens, most used first, at most 12.
 * @returns {{rows: {colour: string, where: string, what: string, more: number}[], tokens: number, looked: number}} */
function colourLookAll() {
  var dlg = $('oneStartDialog');
  var keys = tokenColours();
  var toks = /** @type {number[][]} */ (keys.map(function (k) { return colourNums('rgba(' + k + ')'); }).filter(Boolean));
  /** @type {Map<string, {colour: string, where: string, what: string, more: number}>} */
  var found = new Map();
  var looked = 0;
  var all = document.body.querySelectorAll('*');
  for (var i = 0; i < all.length && looked < 4000; i++) {
    var n = all[i];
    if ((dlg && dlg.contains(n)) || n.closest('svg, .xterm, iframe, canvas, video, .brisk-check, #ntList') || !shownNow(n)) continue;
    looked += 1;
    var cs = getComputedStyle(n);
    var hasWords = Array.prototype.some.call(n.childNodes, function (/** @type {Node} */ c) { return c.nodeType === 3 && String(c.nodeValue || '').trim(); });
    /** @type {[string, string][]} */
    var looks = [];
    if (hasWords) looks.push(['words', cs.color]);
    looks.push(['background', cs.backgroundColor]);
    if (parseFloat(cs.borderTopWidth) > 0 && cs.borderTopStyle !== 'none') looks.push(['border', cs.borderTopColor]);
    looks.forEach(function (l) {
      var k = colourKey(l[1]);
      if (colourKnown(k, toks)) return;
      var had = found.get(k);
      if (had) { had.more += 1; return; }
      found.set(k, { colour: l[1], where: partSaid(n), what: l[0], more: 0 });
    });
  }
  var rows = Array.from(found.values()).sort(function (a, b) { return b.more - a.more; }).slice(0, 12);
  return { rows: rows, tokens: keys.length, looked: looked };
}

/** Sets up colour_check, when it is on. */
function setUpColourCheck() {
  if (fineOn('colour_check') && FINE.code && !FRAMED) {
    (function () {
      var row = briskRow('colourCheckRow', 'colour_check');
      if (!row) return;
      row.appendChild(el('p', 'brief-where-say', 'Find the colours on the screen behind that are none of its tokens.'));
      var go = el('button', 'ctl small', 'Check the colours');
      go.type = 'button';
      go.id = 'colourCheckBtn';
      row.appendChild(go);
      var out = el('div', 'brisk-check');
      out.id = 'colourCheckOut';
      out.setAttribute('role', 'status');
      out.hidden = true;
      row.appendChild(out);
      var dlg = $('oneStartDialog');
      if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
      go.addEventListener('click', function () {
        var got = colourLookAll();
        var where = screenName() + ' (' + location.pathname + ')';
        out.textContent = '';
        out.hidden = false;
        fineUsed('colour_check', 'checked', location.pathname + ' ' + got.rows.length + ' of ' + got.tokens + ' tokens');
        if (!got.tokens) { out.appendChild(el('p', 'brisk-check-say', 'This screen has no colour tokens to check against.')); return; }
        if (!got.rows.length) {
          out.appendChild(el('p', 'brisk-check-say', 'Every colour of the ' + got.looked + ' parts on ' + where + ' is one of its ' + got.tokens + ' tokens.'));
          return;
        }
        out.appendChild(el('p', 'brisk-check-say', (got.rows.length === 12 ? '12 or more colours' : got.rows.length + (got.rows.length === 1 ? ' colour' : ' colours'))
          + ' on ' + where + (got.rows.length === 1 ? ' is' : ' are') + ' none of its tokens:'));
        var ul = el('ul', 'brisk-check-list fine-colours');
        got.rows.forEach(function (r) {
          var li = el('li', null, '');
          var sw = el('span', 'fine-swatch');
          sw.style.background = r.colour;
          sw.setAttribute('aria-hidden', 'true');
          li.appendChild(sw);
          li.appendChild(document.createTextNode(r.colour + ', as ' + r.what + (r.more ? ', on ' + (r.more + 1) + ' parts' : '') + ': '
            + r.where.replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+$/, '')));
          ul.appendChild(li);
        });
        out.appendChild(ul);
        var put = el('button', 'ctl small', 'Put it in the brief');
        put.type = 'button';
        put.addEventListener('click', function () {
          briskAdd(['Colours on ' + where + ' that are none of the screen\'s tokens (the custom properties on its root), in a window '
            + window.innerWidth + ' by ' + window.innerHeight + ':']
            .concat(got.rows.map(function (r) { return '- ' + r.colour + ' as ' + r.what + (r.more ? ' (' + (r.more + 1) + ' parts)' : '') + ': ' + r.where; }))
            .join('\n') + '\n\nUse the token each is meant to be (or add one, for both themes), check it at 390 and 1440, dark and light, and land it.');
          out.hidden = true;
        });
        out.appendChild(put);
      });
    }());
  }
}

/* type_check */

/** The type of the words on the screen behind Start a run: each size, weight and font, counted.
 * @returns {{rows: {size: number, weight: string, font: string, count: number, where: string}[], small: {size: number, where: string, count: number}[], strange: {font: string, where: string, count: number}[], body: string, looked: number}} */
function typeLookAll() {
  var dlg = $('oneStartDialog');
  var body = String(getComputedStyle(document.body).fontFamily || '');
  var bodyFirst = body.split(',')[0].trim().replace(/["']/g, '').toLowerCase();
  // Code and emoji have fonts of their own on purpose.
  var monoish = /mono|menlo|consolas|courier|sfmono|emoji/i;
  /** @type {Map<string, {size: number, weight: string, font: string, count: number, where: string}>} */
  var found = new Map();
  /** @type {Map<number, {size: number, where: string, count: number}>} */
  var small = new Map();
  /** @type {Map<string, {font: string, where: string, count: number}>} */
  var strange = new Map();
  var looked = 0;
  var all = document.body.querySelectorAll('*');
  for (var i = 0; i < all.length && looked < 4000; i++) {
    var n = all[i];
    if ((dlg && dlg.contains(n)) || n.closest('svg, .xterm, iframe, canvas, video, .brisk-check, #ntList') || !shownNow(n)) continue;
    var hasWords = Array.prototype.some.call(n.childNodes, function (/** @type {Node} */ c) { return c.nodeType === 3 && String(c.nodeValue || '').trim(); });
    if (!hasWords) continue;
    looked += 1;
    var cs = getComputedStyle(n);
    var size = Math.round(parseFloat(cs.fontSize) * 10) / 10;
    var weight = String(cs.fontWeight);
    var first = String(cs.fontFamily || '').split(',')[0].trim().replace(/["']/g, '');
    var key = size + '|' + weight + '|' + first;
    var had = found.get(key);
    if (had) had.count += 1;
    else found.set(key, { size: size, weight: weight, font: first, count: 1, where: partSaid(n) });
    if (size < 12) {
      var s = small.get(size);
      if (s) s.count += 1; else small.set(size, { size: size, where: partSaid(n), count: 1 });
    }
    if (first.toLowerCase() !== bodyFirst && !monoish.test(first)) {
      var f = strange.get(first);
      if (f) f.count += 1; else strange.set(first, { font: first, where: partSaid(n), count: 1 });
    }
  }
  var rows = Array.from(found.values()).sort(function (a, b) { return b.size - a.size || b.count - a.count; });
  return { rows: rows, small: Array.from(small.values()).sort(function (a, b) { return a.size - b.size; }),
    strange: Array.from(strange.values()).sort(function (a, b) { return b.count - a.count; }), body: bodyFirst, looked: looked };
}

/** Sets up type_check, when it is on. */
function setUpTypeCheck() {
  if (crispOn('type_check') && CRISP.code && !FRAMED) {
    (function () {
      var row = crispRow('typeCheckRow', 'type_check');
      if (!row) return;
      row.appendChild(el('p', 'brief-where-say', 'See every size, weight and font of the words on the screen behind, with what is too small to read.'));
      var go = el('button', 'ctl small', 'Check the type');
      go.type = 'button';
      go.id = 'typeCheckBtn';
      row.appendChild(go);
      var out = el('div', 'brisk-check');
      out.id = 'typeCheckOut';
      out.setAttribute('role', 'status');
      out.hidden = true;
      row.appendChild(out);
      var dlg = $('oneStartDialog');
      if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
      go.addEventListener('click', function () {
        var got = typeLookAll();
        var where = screenName() + ' (' + location.pathname + ')';
        out.textContent = '';
        out.hidden = false;
        var sizes = Array.from(new Set(got.rows.map(function (r) { return r.size; }))).sort(function (a, b) { return b - a; });
        crispUsed('type_check', 'checked', location.pathname + ' ' + sizes.length + ' sizes, ' + got.small.length + ' small');
        if (!got.rows.length) { out.appendChild(el('p', 'brisk-check-say', 'There are no words on ' + where + ' to check.')); return; }
        var head = 'The words on ' + where + ' come in ' + sizes.length + (sizes.length === 1 ? ' size' : ' sizes') + ' ('
          + sizes.map(function (s) { return s + ' px'; }).join(', ') + ') and ' + got.rows.length + ' looks of size, weight and font, in '
          + got.looked + ' parts.';
        /** @type {string[]} */
        var lines = [head];
        out.appendChild(el('p', 'brisk-check-say', head));
        /** @param {string} title @param {string[]} items */
        var part = function (title, items) {
          if (!items.length) return;
          out.appendChild(el('p', 'brisk-check-say neat-req-head', title));
          var ul = el('ul', 'brisk-check-list');
          items.forEach(function (t) { ul.appendChild(el('li', null, t)); });
          out.appendChild(ul);
          lines.push('', title);
          items.forEach(function (t) { lines.push('- ' + t); });
        };
        part('Too small to read well (under 12 px):', got.small.map(function (s) {
          return s.size + ' px, on ' + s.count + (s.count === 1 ? ' part' : ' parts') + ', such as ' + typeWhere(s.where);
        }));
        part('Not the screen\'s own font (' + got.body + '):', got.strange.slice(0, 6).map(function (f) {
          return f.font + ', on ' + f.count + (f.count === 1 ? ' part' : ' parts') + ', such as ' + typeWhere(f.where);
        }));
        part('Every look, largest first:', got.rows.slice(0, 14).map(function (r) {
          return r.size + ' px, weight ' + r.weight + ', ' + r.font + ': ' + r.count + (r.count === 1 ? ' part' : ' parts');
        }).concat(got.rows.length > 14 ? [(got.rows.length - 14) + ' more looks, each on fewer parts'] : []));
        var put = el('button', 'ctl small', 'Put it in the brief');
        put.type = 'button';
        put.addEventListener('click', function () {
          briskAdd('The type on ' + where + ', in a window ' + window.innerWidth + ' by ' + window.innerHeight + ':\n\n'
            + lines.join('\n') + '\n\nBring the sizes to the screen\'s own scale, nothing under 12 px for words people read, and its own font; check it at 390 and 1440, and land it.');
          out.hidden = true;
        });
        out.appendChild(put);
      });
    }());
  }
}

/* heading_check */

/** The screen behind Start a run as its outline of headings, with what is wrong with it.
 * @returns {{rows: {level: number, words: string, where: string}[], wrong: string[]}} */
function headingLook() {
  var dlg = $('oneStartDialog');
  /** @type {{level: number, words: string, where: string}[]} */
  var rows = [];
  /** @type {string[]} */
  var wrong = [];
  document.querySelectorAll('h1, h2, h3, h4, h5, h6, [role="heading"]').forEach(function (n) {
    if ((dlg && dlg.contains(n)) || !shownNow(n)) return;
    var level = /^H[1-6]$/.test(n.tagName) ? Number(n.tagName.slice(1)) : Number(n.getAttribute('aria-level')) || 2;
    var words = String(/** @type {HTMLElement} */ (n).innerText || n.textContent || '').replace(/\s+/g, ' ').trim()
      || n.getAttribute('aria-label') || '';
    rows.push({ level: level, words: words.slice(0, 90), where: typeWhere(partSaid(n)) });
  });
  var ones = rows.filter(function (r) { return r.level === 1; }).length;
  if (rows.length && !ones) wrong.push('No first heading (h1): nothing says what the screen is.');
  if (ones > 1) wrong.push(ones + ' first headings (h1), where a screen has one.');
  var last = 0;
  rows.forEach(function (r) {
    if (!r.words) wrong.push('A heading with no words, at level ' + r.level + ': ' + r.where);
    if (last && r.level > last + 1) wrong.push('From level ' + last + ' straight to ' + r.level + ', a level skipped, at "' + (r.words || r.where) + '"');
    last = r.level;
  });
  return { rows: rows, wrong: wrong.slice(0, 12) };
}

/** Sets up heading_check, when it is on. */
function setUpHeadingCheck() {
  if (sharpOn('heading_check') && SHARP.code && !FRAMED) {
    (function () {
      var row = sharpRow('headingCheckRow', 'heading_check');
      if (!row) return;
      row.appendChild(el('p', 'brief-where-say', 'See the headings of the screen behind as an outline, with a level skipped or a heading with no words.'));
      var go = el('button', 'ctl small', 'Check the headings');
      go.type = 'button';
      go.id = 'headingCheckBtn';
      row.appendChild(go);
      var out = el('div', 'brisk-check');
      out.id = 'headingCheckOut';
      out.setAttribute('role', 'status');
      out.hidden = true;
      row.appendChild(out);
      var dlg = $('oneStartDialog');
      if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
      go.addEventListener('click', function () {
        var got = headingLook();
        var where = screenName() + ' (' + location.pathname + ')';
        out.textContent = '';
        out.hidden = false;
        sharpUsed('heading_check', 'checked', location.pathname + ' ' + got.rows.length + ' headings, ' + got.wrong.length + ' wrong');
        if (!got.rows.length) {
          var none = 'There are no headings on ' + where + ': a screen reader cannot jump through it, and nothing says what its parts are.';
          out.appendChild(el('p', 'brisk-check-say', none));
          var put0 = el('button', 'ctl small', 'Put it in the brief');
          put0.type = 'button';
          put0.addEventListener('click', function () {
            briskAdd(none + '\n\nGive it one first heading that says what it is and a heading for each part, check it at 390 and 1440, and land it.');
            out.hidden = true;
          });
          out.appendChild(put0);
          return;
        }
        var head = got.wrong.length
          ? where + ' has ' + got.rows.length + (got.rows.length === 1 ? ' heading' : ' headings') + ', and ' + got.wrong.length + (got.wrong.length === 1 ? ' thing is' : ' things are') + ' wrong with them.'
          : where + ' has ' + got.rows.length + (got.rows.length === 1 ? ' heading' : ' headings') + ', in order, with nothing wrong.';
        /** @type {string[]} */
        var lines = [head];
        out.appendChild(el('p', 'brisk-check-say', head));
        if (got.wrong.length) {
          var ul = el('ul', 'brisk-check-list');
          got.wrong.forEach(function (t) { ul.appendChild(el('li', null, t)); });
          out.appendChild(ul);
          lines.push('');
          got.wrong.forEach(function (t) { lines.push('- ' + t); });
        }
        out.appendChild(el('p', 'brisk-check-say neat-req-head', 'The outline:'));
        var ol = el('ul', 'brisk-check-list sharp-outline');
        lines.push('', 'The outline:');
        got.rows.slice(0, 30).forEach(function (r) {
          var li = el('li', null, 'h' + r.level + ' ' + (r.words || '(no words)'));
          li.style.paddingLeft = ((r.level - 1) * 12) + 'px';
          ol.appendChild(li);
          lines.push(new Array(r.level).join('  ') + '- h' + r.level + ' ' + (r.words || '(no words)'));
        });
        if (got.rows.length > 30) { ol.appendChild(el('li', null, (got.rows.length - 30) + ' more')); lines.push('- ' + (got.rows.length - 30) + ' more'); }
        out.appendChild(ol);
        var put = el('button', 'ctl small', 'Put it in the brief');
        put.type = 'button';
        put.addEventListener('click', function () {
          briskAdd('The headings of ' + where + ':\n\n' + lines.join('\n')
            + '\n\nGive the screen one first heading, and a heading for each of its parts in order, with no level skipped; check it at 390 and 1440, and land it.');
          out.hidden = true;
        });
        out.appendChild(put);
      });
    }());
  }
}

export {
  setUpScreenCheck, setUpPressCheck, setUpKeysCheck, setUpWordsCheck, setUpFocusCheck, setUpColourCheck,
  setUpTypeCheck, setUpHeadingCheck
};
