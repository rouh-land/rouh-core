/* Start a run's brief, on Rouh's code: what is offered as it is typed, and what is written into it as it is sent.
 *
 * As it is typed: the four marks of a good brief (brief_check), the lines written often (usual_lines),
 * and naming a file with @ (at_files), a gene with ! (bang_genes) or a late change with ^ (caret_changes).
 * As it is sent: where the person was and what they did (brief_where, brief_steps), what the console and
 * the notices said (brief_console, brief_notices), what was in view and how it looked (brief_view,
 * brief_look), what the browser kept (brief_kept), what is switched off (brief_off), which version it was
 * (brief_version), when the screen stuck (brief_stuck) and what testers tripped on (brief_problems).
 * app/build_more.js sets them up, and that order is the order they are written in.
 */
import {
  BRISK, briskOn, briskRow, briskUsed, clock, CRISP, crispOn, crispUsed, DEFT, deftOn, deftUsed, FINE, fineOn,
  fineUsed, FRAMED, KEEN, keenOn, keenUsed, MORE, moreOn, moreUsed, NEAT, neatOn, neatUsed, PRESS_ASIDE,
  QUICK, quickOn, quickUsed, realFetch, screenName, SHARP, sharpOn, sharpUsed, spaceNow, SURE, sureOn,
  sureUsed, SWIFT, swiftOn, swiftUsed, themeNow, TIDY, tidyOn, tidyUsed
} from 'app/build_more_shared.js';
import { $, el } from 'app/helpers.js';
import { ON_SAID } from 'app/notices.js';

/* ---------- brief_check ---------- */

/** What a good brief says, each with the words that say it and what to add when it is missing. */
var MARKS = [
  { id: 'where', name: 'Where', miss: 'which screen or page, such as "on the Models page"',
    test: /(\/[a-z][\w\-/]*)|\b(on|in|at|under|beside|from)\s+(the|a|its|my|each|every)\s+\w+|\b(page|screen|menu|button|dialog|card|box|chat|notice|tab|settings|toggle|link|list|row|bar|panel)\b/i },
  { id: 'wrong', name: 'What is wrong', miss: 'what happens now, such as "nothing happens when I press it"',
    test: /\b(doesn'?t|does not|don'?t|didn'?t|isn'?t|is not|won'?t|can'?t|cannot|never|no longer|broken|breaks|wrong|fails?|failed|error|stuck|missing|gone|slow|hidden|cut off|overlap\w*|empty|nothing|only|too)\b|\b[45]\d\d\b/i },
  { id: 'should', name: 'What it should do', miss: 'what you want instead, such as "it should say why"',
    test: /\b(should|must|want|wanted|needs? to|instead|expect\w*|would like|make it|let me|so that|add|show|put|move|keep)\b/i },
  { id: 'see', name: 'How to see it', miss: 'how to see it done, such as "press Save with a wrong key"',
    test: /\b(press\w*|click\w*|tap\w*|type|open\w*|go to|drive|test|prove|check|try|see it|at (390|1440)|on a phone|on the desk|steps?)\b/i },
];

var CHECK = { complete: false };

/** @param {boolean} [typed] whether the person typed it, rather than a brief being written in for them */
function checkDraw(typed) {
  var row = $('briefCheck');
  var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
  if (!row || !box) return;
  var forCode = !!MORE.code && spaceNow() === MORE.code;
  row.hidden = !forCode;
  if (!forCode) return;
  var text = box.value;
  var missing = /** @type {string[]} */ ([]);
  MARKS.forEach(function (m) {
    var mark = row.querySelector('[data-mark="' + m.id + '"]');
    var met = m.test.test(text);
    if (mark) { mark.classList.toggle('met', met); mark.setAttribute('aria-label', m.name + (met ? ': said' : ': not said yet')); }
    if (!met) missing.push(m.miss);
  });
  var say = $('briefCheckSay');
  if (say) {
    say.textContent = !text.trim() ? 'A good brief says where, what is wrong, what it should do, and how to see it.'
      : missing.length ? 'Still to say: ' + missing[0] + '.' : 'It says all four. A run can start without guessing.';
  }
  var all = !!text.trim() && !missing.length;
  if (all && !CHECK.complete && typed) moreUsed('brief_check', 'complete', String(text.split('\n')[0]).slice(0, 120));
  CHECK.complete = all;
}

/** Sets up brief_check, when it is on. */
function setUpBriefCheck() {
  if (moreOn('brief_check') && MORE.code && !FRAMED) {
    (function () {
      var box = $('oneStartBrief');
      var dlg = $('oneStartDialog');
      if (!box || !dlg) return;
      var row = el('div', 'brief-check');
      row.id = 'briefCheck';
      row.hidden = true;
      var marks = el('ul', 'brief-check-marks');
      marks.setAttribute('aria-label', 'What a good brief says');
      MARKS.forEach(function (m) {
        var li = el('li', 'brief-check-mark');
        li.setAttribute('data-mark', m.id);
        var tick = el('span', 'brief-check-tick');
        tick.setAttribute('aria-hidden', 'true');
        li.append(tick, el('span', null, m.name));
        marks.appendChild(li);
      });
      var say = el('p', 'brief-check-say');
      say.id = 'briefCheckSay';
      say.setAttribute('aria-live', 'polite');
      row.append(marks, say);
      // Right under the box, above the pictures and the rest of the form.
      var at = box.closest('.field, label') || box;
      at.parentNode.insertBefore(row, at.nextSibling);
      box.addEventListener('input', function (e) { checkDraw(e.isTrusted); });
      var pick = $('oneStartSpace');
      if (pick) pick.addEventListener('change', function () { checkDraw(false); });
      new MutationObserver(function () {
        if (!(/** @type {HTMLDialogElement} */ (dlg)).open) return;
        CHECK.complete = false;
        checkDraw(false);
        window.setTimeout(function () { checkDraw(false); }, 400);
      }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
    }());
  }
}

/* brief_where */

var WHERE = { screen: '', line: '', out: false };

/** Where the person was, as the brief is told it. */
function whereLine() {
  return 'Where I was: ' + screenName() + ' (' + location.pathname + '), in a window '
    + window.innerWidth + ' by ' + window.innerHeight + (window.innerWidth <= 600 ? ', a phone' : '')
    + (window.matchMedia && window.matchMedia('(pointer: coarse)').matches ? ', by touch' : '') + '.';
}

function whereDraw() {
  var row = $('briefWhere');
  if (!row) return;
  var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
  var forCode = !!QUICK.code && spaceNow() === QUICK.code;
  // Fix it, Start a run on it and the like already say where; so does a brief that names the address.
  var named = !!box && box.value.indexOf(location.pathname === '/' ? 'Where I was:' : location.pathname) >= 0;
  row.hidden = !forCode || WHERE.out || named;
  var said = $('briefWhereSay');
  if (said) said.textContent = WHERE.line;
}

/** Sets up brief_where, when it is on. */
function setUpBriefWhere() {
  if (quickOn('brief_where') && QUICK.code && !FRAMED) {
    (function () {
      var box = $('oneStartBrief');
      var dlg = $('oneStartDialog');
      var form = $('oneStartForm');
      if (!box || !dlg || !form) return;
      var row = el('div', 'brief-where');
      row.setAttribute('data-creator-key', 'switch:brief_where');
      row.id = 'briefWhere';
      row.hidden = true;
      var said = el('p', 'brief-where-say');
      said.id = 'briefWhereSay';
      var out = el('button', 'ctl small', 'Leave it out');
      out.type = 'button';
      out.addEventListener('click', function () { WHERE.out = true; whereDraw(); box.focus(); });
      row.append(said, out);
      var at = box.closest('.field, label') || box;
      var check = $('briefCheck');
      var after = check && check.parentNode === at.parentNode ? check : at;
      at.parentNode.insertBefore(row, after.nextSibling);
      // Where the person was is read as the dialog opens, before it covers the screen.
      new MutationObserver(function () {
        if (!(/** @type {HTMLDialogElement} */ (dlg)).open) return;
        WHERE = { screen: location.pathname, line: whereLine(), out: false };
        whereDraw();
        window.setTimeout(whereDraw, 400);
      }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
      box.addEventListener('input', whereDraw);
      var pick = $('oneStartSpace');
      if (pick) pick.addEventListener('change', whereDraw);
      // Into the brief as it is sent, before Start a run reads it: in capture, so first.
      document.addEventListener('submit', function (e) {
        if (e.target !== form || row.hidden || !WHERE.line) return;
        var t = /** @type {HTMLTextAreaElement} */ (box);
        if (!t.value.trim() || t.value.indexOf('Where I was:') >= 0) return;
        t.value = t.value.replace(/\s+$/, '') + '\n\n' + WHERE.line;
        quickUsed('brief_where', 'started', WHERE.screen);
      }, true);
    }());
  }
}

/* brief_steps */

/** The newest screens opened and buttons pressed, oldest first, kept only in this page. @type {{at: number, say: string}[]} */
var STEPS = [];

var STEPS_KEPT = 12;

var STEPS_SAID = 8;

var STEPS_HELD = { line: '', out: false, screen: '' };

/** @param {string} say */
function stepKeep(say) {
  var last = STEPS[STEPS.length - 1];
  if (last && last.say === say) { last.at = Date.now(); return; }
  STEPS.push({ at: Date.now(), say: say });
  if (STEPS.length > STEPS_KEPT) STEPS.shift();
}

/** What a press was on, in the words on it. @param {Element} node */
function pressName(node) {
  /** @param {string | null} w */
  var tidy = function (w) { return String(w || '').replace(/\s+/g, ' ').trim(); };
  // The words on it as they are seen first, its first line, then what it says it is.
  var seen = tidy(String(/** @type {HTMLElement} */ (node).innerText || '').split('\n')[0]);
  var words = seen && seen.length <= 48 ? seen : tidy(node.getAttribute('aria-label')) || seen || tidy(node.getAttribute('title'));
  return words.length > 60 ? words.slice(0, 60).replace(/\s+\S*$/, '') + '…' : words;
}

/** The steps, as a brief is told them; "" when there are none worth saying. */
function stepsLine() {
  var before = STEPS.filter(function (s) { return Date.now() - s.at > 600; }).slice(-STEPS_SAID);
  if (before.length < 2) return '';
  return ['What I did just before:'].concat(before.map(function (s, i) { return (i + 1) + '. ' + s.say; })).join('\n');
}

function stepsDraw() {
  var row = $('briefSteps');
  if (!row) return;
  var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
  var forCode = !!SWIFT.code && spaceNow() === SWIFT.code;
  row.hidden = !forCode || STEPS_HELD.out || !STEPS_HELD.line || (!!box && box.value.indexOf('What I did just before:') >= 0);
  var said = $('briefStepsSay');
  if (said) said.textContent = STEPS_HELD.line;
}

/** Sets up brief_steps, when it is on. */
function setUpBriefSteps() {
  if (swiftOn('brief_steps') && SWIFT.code && !FRAMED) {
    (function () {
      var box = $('oneStartBrief');
      var dlg = $('oneStartDialog');
      var form = $('oneStartForm');
      if (!box || !dlg || !form) return;
      var seenPath = '';
      var watchPath = function () {
        if (location.pathname === seenPath) return;
        seenPath = location.pathname;
        stepKeep('Opened ' + screenName() + ' (' + location.pathname + ')');
      };
      watchPath();
      window.addEventListener('popstate', watchPath);
      window.setInterval(watchPath, 700);
      document.addEventListener('click', function (e) {
        var t = /** @type {Element | null} */ (e.target instanceof Element ? e.target : null);
        var hit = t && t.closest('button, a, summary, [role="button"], [role="tab"], [role="menuitem"], [role="radio"], [role="switch"]');
        // A hidden button the menu presses for its link is the same press, said once.
        if (!hit || hit.closest('#oneStartDialog') || !(/** @type {HTMLElement} */ (hit)).getClientRects().length) return;
        var name = pressName(hit);
        if (name) stepKeep('Pressed ' + name);
        window.setTimeout(watchPath, 50);
      }, true);
      var row = el('div', 'brief-where brief-steps');
      row.setAttribute('data-creator-key', 'switch:brief_steps');
      row.id = 'briefSteps';
      row.hidden = true;
      var said = el('p', 'brief-where-say brief-steps-say');
      said.id = 'briefStepsSay';
      var out = el('button', 'ctl small', 'Leave it out');
      out.type = 'button';
      out.addEventListener('click', function () { STEPS_HELD.out = true; stepsDraw(); box.focus(); });
      row.append(said, out);
      var at = box.closest('.field, label') || box;
      var where = $('briefWhere');
      var check = $('briefCheck');
      var after = where && where.parentNode === at.parentNode ? where : check && check.parentNode === at.parentNode ? check : at;
      at.parentNode.insertBefore(row, after.nextSibling);
      new MutationObserver(function () {
        if (!(/** @type {HTMLDialogElement} */ (dlg)).open) return;
        STEPS_HELD = { line: stepsLine(), out: false, screen: location.pathname };
        stepsDraw();
        window.setTimeout(stepsDraw, 400);
      }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
      box.addEventListener('input', stepsDraw);
      var pick = $('oneStartSpace');
      if (pick) pick.addEventListener('change', stepsDraw);
      document.addEventListener('submit', function (e) {
        if (e.target !== form || row.hidden || !STEPS_HELD.line) return;
        var t = /** @type {HTMLTextAreaElement} */ (box);
        if (!t.value.trim() || t.value.indexOf('What I did just before:') >= 0) return;
        t.value = t.value.replace(/\s+$/, '') + '\n\n' + STEPS_HELD.line;
        swiftUsed('brief_steps', 'started', STEPS_HELD.line.split('\n').length - 1 + ' steps on ' + STEPS_HELD.screen);
      }, true);
    }());
  }
}

/* brief_console */

/** The newest warnings and errors written to this page's console, oldest first. @type {{at: number, level: string, said: string}[]} */
var CONSOLE = [];

var CONSOLE_KEPT = 8;

var CONSOLE_FOR = 30 * 60 * 1000;

/** @param {any[]} args */
function consoleWords(args) {
  return args.map(function (a) {
    if (a instanceof Error) return a.name + ': ' + a.message;
    if (typeof a === 'string') return a;
    try { return JSON.stringify(a); } catch (err) { return String(a); }
  }).join(' ').replace(/\s+/g, ' ').trim().slice(0, 300);
}

/** The console's lines, as a brief is told them; "" when there are none. */
function consoleLine() {
  var now = Date.now();
  var kept = CONSOLE.filter(function (c) { return now - c.at < CONSOLE_FOR; });
  if (!kept.length) return '';
  return ['What the screen\'s console said:'].concat(kept.map(function (c) {
    return '- ' + clock(c.at) + ' ' + c.level + ': ' + c.said;
  })).join('\n');
}

/** Sets up brief_console, when it is on. */
function setUpBriefConsole() {
  if (keenOn('brief_console') && KEEN.code && !FRAMED) {
    ['warn', 'error'].forEach(function (level) {
      var con = /** @type {any} */ (console);
      var was = con[level];
      con[level] = function () {
        try {
          var said = consoleWords(Array.prototype.slice.call(arguments));
          var last = CONSOLE[CONSOLE.length - 1];
          if (said && !(last && last.said === said)) {
            CONSOLE.push({ at: Date.now(), level: level === 'warn' ? 'warning' : 'error', said: said });
            if (CONSOLE.length > CONSOLE_KEPT) CONSOLE.shift();
          } else if (last && last.said === said) last.at = Date.now();
        } catch (err) { /* never in the way of the console itself */ }
        return was.apply(console, arguments);
      };
    });
    // Into the brief as it is sent, from the screen it was started on: in capture, so before Start a run reads it.
    document.addEventListener('submit', function (e) {
      var form = $('oneStartForm');
      if (!form || e.target !== form || spaceNow() !== KEEN.code) return;
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      var line = consoleLine();
      if (!box || !line || !box.value.trim() || box.value.indexOf('What the screen\'s console said:') >= 0) return;
      box.value = box.value.replace(/\s+$/, '') + '\n\n' + line;
      keenUsed('brief_console', 'started', (line.split('\n').length - 1) + ' lines on ' + location.pathname);
    }, true);
  }
}

/* brief_notices */

/** The notices this page showed, oldest first. @type {{at: number, tone: string, said: string}[]} */
var SAID_HERE = [];

var SAID_KEPT = 6;

var SAID_FOR = 30 * 60 * 1000;

/** The notices, as a brief is told them; "" when there are none. */
function saidLine() {
  var now = Date.now();
  var kept = SAID_HERE.filter(function (c) { return now - c.at < SAID_FOR; });
  if (!kept.length) return '';
  return ['What the screen told you:'].concat(kept.map(function (c) {
    return '- ' + clock(c.at) + ' ' + c.tone + ': ' + c.said;
  })).join('\n');
}

/** Sets up brief_notices, when it is on. */
function setUpBriefNotices() {
  if (briskOn('brief_notices') && BRISK.code && !FRAMED) {
    ON_SAID.hear = function (title, body, tone) {
      var said = (String(title || '') + (body ? ' ' + String(body) : '')).replace(/\s+/g, ' ').trim().slice(0, 300);
      if (!said) return;
      var last = SAID_HERE[SAID_HERE.length - 1];
      if (last && last.said === said) { last.at = Date.now(); return; }
      SAID_HERE.push({ at: Date.now(), tone: tone === 'error' ? 'error' : tone === 'warning' ? 'warning' : 'notice', said: said });
      if (SAID_HERE.length > SAID_KEPT) SAID_HERE.shift();
    };
    // Into the brief as it is sent, from the screen it was started on: in capture, so before Start a run reads it.
    document.addEventListener('submit', function (e) {
      var form = $('oneStartForm');
      if (!form || e.target !== form || spaceNow() !== BRISK.code) return;
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      var line = saidLine();
      if (!box || !line || !box.value.trim() || box.value.indexOf('What the screen told you:') >= 0) return;
      box.value = box.value.replace(/\s+$/, '') + '\n\n' + line;
      briskUsed('brief_notices', 'started', (line.split('\n').length - 1) + ' notices on ' + location.pathname);
    }, true);
  }
}

/* brief_view */

/** Where the words of what is in view are never read from. */
var VIEW_SKIP = '[hidden], [aria-hidden="true"], dialog, script, style, noscript, template, .notice, #pointAtBar, .deft-bar, '
  + '.deft-mark, .xterm, .one-term-wrap, iframe, .sr-only, .visually-hidden';

/** The headings and first words of what is on the screen now, as a brief is told them; "" when nothing. */
function viewLine() {
  /** @type {string[]} */
  var lines = [];
  /** @type {Set<string>} */
  var seen = new Set();
  // On a screen beside the chat, the screen is what was looked at; the chat only on its own address.
  var chatScreen = location.pathname === '/' || /^\/chat(\/|$)/.test(location.pathname);
  var all = document.querySelectorAll('h1, h2, h3, h4, p, li, tr, dt, dd, blockquote, figcaption, label, a[href], .turn-body');
  for (var i = 0; i < all.length && lines.length < 10; i++) {
    var n = /** @type {HTMLElement} */ (all[i]);
    if (n.closest(VIEW_SKIP)) continue;
    if (!chatScreen && n.closest('#chatCol')) continue;
    // The smallest part that says it: a paragraph rather than the answer that holds it.
    if (n.classList.contains('turn-body') && n.querySelector('p, li, h1, h2, h3, h4, td')) continue;
    if (/^(P|DD|DT|LABEL|A)$/.test(n.tagName) && n.parentElement && n.parentElement.closest('li, td, th, p')) continue;
    var r = n.getBoundingClientRect();
    if (r.width < 4 || r.height < 4 || r.bottom < 0 || r.top > window.innerHeight || r.right < 0 || r.left > window.innerWidth) continue;
    var cs = getComputedStyle(n);
    if (cs.visibility !== 'visible' || cs.display === 'none') continue;
    // A table's row is one line, its cells parted by a bar.
    var words = n.tagName === 'TR'
      ? Array.prototype.map.call(/** @type {HTMLTableRowElement} */ (n).cells, function (/** @type {HTMLElement} */ c) {
        return String(c.innerText || '').replace(/\s+/g, ' ').trim();
      }).join(' | ')
      : String(n.innerText || n.textContent || '').replace(/\s+/g, ' ').trim();
    if (words.length < 3 || seen.has(words)) continue;
    seen.add(words);
    if (words.length > 100) words = words.slice(0, 100).replace(/\s+\S*$/, '') + '…';
    lines.push('- ' + (/^H\d$/.test(n.tagName) ? 'Heading: ' : '') + words);
  }
  if (!lines.length) return '';
  return ['What was in view on ' + screenName() + ' (' + location.pathname + '), from the top of the window down:'].concat(lines).join('\n');
}

var VIEW = { line: '' };

/** Sets up brief_view, when it is on. */
function setUpBriefView() {
  if (deftOn('brief_view') && DEFT.code && !FRAMED) {
    (function () {
      var dlg = $('oneStartDialog');
      var form = $('oneStartForm');
      if (!dlg || !form) return;
      // Read as Start a run opens, before it covers the screen.
      new MutationObserver(function () {
        if ((/** @type {HTMLDialogElement} */ (dlg)).open && !PRESS_ASIDE.on) VIEW.line = viewLine();
      }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
      // Into the brief as it is sent: in capture, so before Start a run reads it.
      document.addEventListener('submit', function (e) {
        if (e.target !== form || spaceNow() !== DEFT.code || !VIEW.line) return;
        var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
        if (!box || !box.value.trim() || box.value.indexOf('What was in view on ') >= 0) return;
        box.value = box.value.replace(/\s+$/, '') + '\n\n' + VIEW.line;
        deftUsed('brief_view', 'started', location.pathname + ' ' + (VIEW.line.split('\n').length - 1) + ' lines');
        VIEW.line = '';
      }, true);
    }());
  }
}

/* brief_look */

/** How the screen looks now, in one line for a run's brief. */
function lookLine() {
  var root = document.documentElement;
  var mm = function (/** @type {string} */ q) { return !!(window.matchMedia && window.matchMedia(q).matches); };
  var theme = themeNow();
  var rootPx = parseFloat(getComputedStyle(root).fontSize) || 16;
  var tr = $('transcript');
  var chatPx = tr ? Math.round(parseFloat(getComputedStyle(tr).fontSize) || 0) : 0;
  var zoom = window.visualViewport && window.visualViewport.scale && Math.abs(window.visualViewport.scale - 1) > 0.02
    ? ', pinched in to ' + Math.round(window.visualViewport.scale * 100) + '%' : '';
  var ua = navigator.userAgent;
  var browser = (/Edg\/(\d+)/.exec(ua) && 'Edge ' + (/Edg\/(\d+)/.exec(ua) || [])[1])
    || (/(?:Chrome|CriOS)\/(\d+)/.exec(ua) && 'Chrome ' + (/(?:Chrome|CriOS)\/(\d+)/.exec(ua) || [])[1])
    || (/Firefox\/(\d+)/.exec(ua) && 'Firefox ' + (/Firefox\/(\d+)/.exec(ua) || [])[1])
    || (/Version\/(\d+[.\d]*).*Safari/.exec(ua) && 'Safari ' + (/Version\/(\d+[.\d]*)/.exec(ua) || [])[1]) || 'a browser';
  var system = /iPhone|iPad/.test(ua) ? 'iOS' : /Android/.test(ua) ? 'Android' : /Mac OS X/.test(ua) ? 'macOS'
    : /Windows/.test(ua) ? 'Windows' : /Linux/.test(ua) ? 'Linux' : '';
  var said = ['the ' + theme + ' theme',
    'text at ' + Math.round(rootPx / 16 * 100) + '%' + (chatPx ? ' (the chat at ' + chatPx + ' px)' : ''),
    'a screen of ' + (Math.round(window.devicePixelRatio * 100) / 100) + ' device pixels to a CSS pixel' + zoom];
  if (mm('(prefers-reduced-motion: reduce)')) said.push('less motion asked for');
  if (mm('(prefers-contrast: more)')) said.push('more contrast asked for');
  if (mm('(forced-colors: active)')) said.push('forced colours on');
  said.push(browser + (system ? ' on ' + system : ''));
  said.push('language ' + (navigator.language || 'not said'));
  return 'How the screen looked: ' + said.join(', ') + '.';
}

var LOOK = { line: '' };

/** Sets up brief_look, when it is on. */
function setUpBriefLook() {
  if (sureOn('brief_look') && SURE.code && !FRAMED) {
    (function () {
      var dlg = $('oneStartDialog');
      var form = $('oneStartForm');
      if (!dlg || !form) return;
      // Read as Start a run opens, before it covers the screen.
      new MutationObserver(function () {
        if ((/** @type {HTMLDialogElement} */ (dlg)).open && !PRESS_ASIDE.on) LOOK.line = lookLine();
      }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
      // Into the brief as it is sent: in capture, so before Start a run reads it.
      document.addEventListener('submit', function (e) {
        if (e.target !== form || spaceNow() !== SURE.code || !LOOK.line) return;
        var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
        if (!box || !box.value.trim() || box.value.indexOf('How the screen looked: ') >= 0) return;
        box.value = box.value.replace(/\s+$/, '') + '\n\n' + LOOK.line;
        sureUsed('brief_look', 'started', location.pathname + ' ' + LOOK.line.slice(23, 80));
        LOOK.line = '';
      }, true);
    }());
  }
}

/* brief_kept */

/** A name or a value never sent to a run: anything that may be a secret. */
var KEPT_SECRET = /token|secret|passw|api.?key|auth|cookie|session.?id|bearer|credential|private/i;

/** What holds words the person typed and has not sent: never put in a brief. */
var KEPT_TYPED = /unsent|draft|startKept|typed|quote|reply/i;

/** A value that looks like a key itself: long, and with no space in it. */
var KEPT_KEYLIKE = /^[A-Za-z0-9_\-+/=.]{32,}$/;

/** At most this many of each store, and this long a value. */
var KEPT_MOST = 24;

var KEPT_LONG = 80;

/** What Rouh's page kept in one of the browser's stores, as lines. @param {Storage} store @returns {string[]} */
function keptOf(store) {
  /** @type {string[]} */
  var keys = [];
  try {
    for (var i = 0; i < store.length; i++) {
      var k = store.key(i);
      if (k && /^(rouh|one)[._:-]/i.test(k)) keys.push(k);
    }
  } catch (err) { return []; }
  keys.sort();
  var lines = keys.slice(0, KEPT_MOST).map(function (k) {
    var v = '';
    try { v = String(store.getItem(k) || ''); } catch (err) { v = ''; }
    if (KEPT_TYPED.test(k)) return '- ' + k + ': (not sent: words you typed, ' + v.length + ' letters)';
    if (KEPT_SECRET.test(k) || KEPT_KEYLIKE.test(v.trim())) return '- ' + k + ': (not sent: it may be a secret)';
    v = v.replace(/\s+/g, ' ').trim();
    if (KEPT_SECRET.test(v)) return '- ' + k + ': (not sent: it may hold a secret)';
    return '- ' + k + ': ' + (v.length > KEPT_LONG ? v.slice(0, KEPT_LONG) + '… (' + v.length + ' letters)' : v || '(empty)');
  });
  if (keys.length > KEPT_MOST) lines.push('- and ' + (keys.length - KEPT_MOST) + ' more');
  return lines;
}

/** What the browser kept for Rouh's page, for a run's brief; "" when it kept nothing. */
function keptWords() {
  var local = [], session = [];
  try { local = keptOf(window.localStorage); } catch (err) { local = []; }
  try { session = keptOf(window.sessionStorage); } catch (err) { session = []; }
  if (!local.length && !session.length) return '';
  var out = ['What the browser kept for Rouh\'s page (a tip said once, a choice remembered; it may be why the screen behaves as it does):'];
  if (local.length) out.push('Kept for good (localStorage):', ...local);
  if (session.length) out.push('Kept for this tab (sessionStorage):', ...session);
  return out.join('\n');
}

var KEPT = { words: '' };

/** Sets up brief_kept, when it is on. */
function setUpBriefKept() {
  if (tidyOn('brief_kept') && TIDY.code && !FRAMED) {
    (function () {
      var dlg = $('oneStartDialog');
      var form = $('oneStartForm');
      if (!dlg || !form) return;
      new MutationObserver(function () {
        if ((/** @type {HTMLDialogElement} */ (dlg)).open && !PRESS_ASIDE.on) KEPT.words = keptWords();
      }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
      // Into the brief as it is sent: in capture, so before Start a run reads it.
      document.addEventListener('submit', function (e) {
        if (e.target !== form || spaceNow() !== TIDY.code) return;
        var words = KEPT.words || keptWords();
        var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
        if (!words || !box || !box.value.trim() || box.value.indexOf('What the browser kept for Rouh\'s page') >= 0) return;
        box.value = box.value.replace(/\s+$/, '') + '\n\n' + words;
        tidyUsed('brief_kept', 'started', location.pathname + ' ' + (words.match(/\n- /g) || []).length + ' kept');
        KEPT.words = '';
      }, true);
    }());
  }
}

/* brief_off */

/** What is switched off here, for a run's brief; "" when nothing is. */
function offWords() {
  if (!FINE.off.length) return '';
  return ['Switched off in this Rouh (a test world has every switch on until it is turned off there; to see the screen as it is here, '
    + 'turn these off in your world with `python manage.py feature_switch <name> off`):']
    .concat(FINE.off.map(function (s) { return '- ' + s.name + (s.title ? ': ' + s.title : ''); })).join('\n');
}

/** Sets up brief_off, when it is on. */
function setUpBriefOff() {
  if (fineOn('brief_off') && FINE.code && !FRAMED) {
    (function () {
      var form = $('oneStartForm');
      if (!form) return;
      // Into the brief as it is sent: in capture, so before Start a run reads it.
      document.addEventListener('submit', function (e) {
        if (e.target !== form || spaceNow() !== FINE.code) return;
        var words = offWords();
        var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
        if (!words || !box || !box.value.trim() || box.value.indexOf('Switched off in this Rouh') >= 0) return;
        box.value = box.value.replace(/\s+$/, '') + '\n\n' + words;
        fineUsed('brief_off', 'started', location.pathname + ' ' + FINE.off.length + ' off');
      }, true);
    }());
  }
}

/* usual_lines */

/** Where the lines are kept: words the person typed, so a run's brief is never sent them (brief_kept). */
var LINES_KEY = 'rouh.usualLinesTyped';

var LINES_MOST = 12;

/** @returns {string[]} */
function linesKept() {
  try {
    var got = JSON.parse(localStorage.getItem(LINES_KEY) || '[]');
    return Array.isArray(got) ? got.filter(function (l) { return typeof l === 'string' && l.trim(); }).slice(0, LINES_MOST) : [];
  } catch (err) { return []; }
}

/** @param {string[]} lines */
function linesKeep(lines) {
  try { localStorage.setItem(LINES_KEY, JSON.stringify(lines.slice(0, LINES_MOST))); } catch (err) { /* this browser keeps nothing */ }
}

/** The line of the brief the caret is on, or the words selected. @param {HTMLTextAreaElement} box */
function lineAtCaret(box) {
  var v = box.value;
  var a = box.selectionStart || 0, b = box.selectionEnd || 0;
  if (b > a) return v.slice(a, b).replace(/\s+/g, ' ').trim();
  var start = v.lastIndexOf('\n', a - 1) + 1;
  var end = v.indexOf('\n', a);
  return v.slice(start, end < 0 ? v.length : end).trim();
}

/** Sets up usual_lines, when it is on. */
function setUpUsualLines() {
  if (fineOn('usual_lines') && FINE.code && !FRAMED) {
    (function () {
      var row = briskRow('usualLinesRow', 'usual_lines');
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      if (!row || !box) return;
      var brief = box;
      row.classList.add('fine-lines');
      var say = el('p', 'brief-where-say', '');
      say.id = 'usualLinesSay';
      var chips = el('div', 'fine-chips');
      chips.id = 'usualLines';
      chips.setAttribute('role', 'list');
      chips.setAttribute('aria-label', 'Your usual lines');
      var keep = el('button', 'ctl small', 'Keep this line');
      keep.type = 'button';
      keep.id = 'usualKeepBtn';
      // hover: nothing opens on one; press.js keeps this older title for when the thing is held.
      keep.title = 'Keep the line the caret is on (or the words selected), to add to any brief later with one press';
      row.append(say, chips, keep);
      /** Where the caret was in the brief before a press here took the focus. */
      var at = { a: 0, b: 0 };
      brief.addEventListener('blur', function () { at.a = brief.selectionStart || 0; at.b = brief.selectionEnd || 0; });
      var draw = function () {
        var lines = linesKept();
        chips.textContent = '';
        say.textContent = lines.length ? 'Your usual lines. Press one to add it to the brief.'
          : 'Lines you write in many briefs can be kept: put the caret on one and press Keep this line.';
        lines.forEach(function (l, i) {
          var item = el('span', 'fine-chip');
          item.setAttribute('role', 'listitem');
          var add = el('button', 'fine-chip-add', l.length > 60 ? l.slice(0, 60).replace(/\s+\S*$/, '') + '…' : l);
          add.type = 'button';
          // hover: nothing opens on one; press.js keeps this older title for when the thing is held.
          add.title = 'Add to the brief: ' + l;
          add.addEventListener('click', function () {
            var v = brief.value.replace(/\s+$/, '');
            brief.value = (v ? v + '\n' : '') + l + '\n';
            brief.dispatchEvent(new Event('input', { bubbles: true }));
            brief.focus();
            brief.setSelectionRange(brief.value.length, brief.value.length);
            fineUsed('usual_lines', 'added', String(i + 1) + ' of ' + lines.length);
          });
          var x = el('button', 'fine-chip-x', '×');
          x.type = 'button';
          x.setAttribute('aria-label', 'Forget the line: ' + l.slice(0, 60));
          // hover: nothing opens on one; press.js keeps this older title for when the thing is held.
          x.title = 'Forget this line';
          x.addEventListener('click', function () {
            linesKeep(linesKept().filter(function (k) { return k !== l; }));
            draw();
            keep.focus();
          });
          item.append(add, x);
          chips.appendChild(item);
        });
        chips.hidden = !lines.length;
      };
      keep.addEventListener('click', function () {
        // The caret as it was before this press took the focus away from the brief.
        var was = { a: brief.selectionStart, b: brief.selectionEnd };
        brief.setSelectionRange(at.a, at.b);
        var l = lineAtCaret(brief).slice(0, 300);
        brief.setSelectionRange(was.a, was.b);
        if (!l) { say.textContent = 'Put the caret on a line of the brief first, then press Keep this line.'; return; }
        var lines = linesKept().filter(function (k) { return k !== l; });
        lines.unshift(l);
        linesKeep(lines);
        draw();
      });
      var dlg = $('oneStartDialog');
      if (dlg) new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) draw(); })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
      draw();
    }());
  }
}

/* brief_version */

/** When this page was loaded, and the commit Rouh runs now as /healthz last said it ("" until asked). */
var NEAT_LOADED = new Date();

var NEAT_NOW = { revision: '', asked: 0 };

function neatAskNow() {
  NEAT_NOW.asked = Date.now();
  realFetch('/healthz', { cache: 'no-store', credentials: 'same-origin' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (said) { if (said && said.revision) NEAT_NOW.revision = String(said.revision); })
    .catch(function () { /* not known: the brief says only what the page knows */ });
}

/** Which version of Rouh the screen was, for a run's brief; "" when the page does not know its own. */
function versionWords() {
  var was = NEAT.revision;
  if (!was) return '';
  var at = NEAT_LOADED.toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  var head = 'Which version of Rouh the screen was: this page was loaded on ' + at + ', drawn from commit ' + was.slice(0, 12) + '.';
  var now = NEAT_NOW.revision;
  if (!now) return head + ' Whether Rouh has changed since could not be asked; compare that commit with main before changing anything.';
  if (now === was) return head + ' Rouh still runs that commit, so what was seen is what it draws now.';
  return head + ' Rouh runs commit ' + now.slice(0, 12) + ' now, a different one: the screen was older than what Rouh runs, '
    + 'so what was seen may already have changed. Look at it again on the newest code (`git log ' + was.slice(0, 12) + '..' + now.slice(0, 12) + '`) before changing anything.';
}

/** Sets up brief_version, when it is on. */
function setUpBriefVersion() {
  if (neatOn('brief_version') && NEAT.code && !FRAMED) {
    (function () {
      var form = $('oneStartForm');
      var dlg = $('oneStartDialog');
      if (!form) return;
      // Asked as Start a run opens, so the answer is there by the time it is sent.
      if (dlg) new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) neatAskNow(); })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
      document.addEventListener('submit', function (e) {
        if (e.target !== form || spaceNow() !== NEAT.code) return;
        var words = versionWords();
        var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
        if (!words || !box || !box.value.trim() || box.value.indexOf('Which version of Rouh the screen was') >= 0) return;
        box.value = box.value.replace(/\s+$/, '') + '\n\n' + words;
        neatUsed('brief_version', 'started', location.pathname + (NEAT_NOW.revision && NEAT_NOW.revision !== NEAT.revision ? ' older' : ' same'));
      }, true);
    }());
  }
}

/* at_files */

/** @type {{files: string[] | null, asking: boolean, list: HTMLElement | null, shown: string[], at: number, from: number}} */
var ATF = { files: null, asking: false, list: null, shown: [], at: 0, from: -1 };

/** The files that fit the words after the at sign, at most 8: a name that starts with them first. @param {string} q */
function atMatch(q) {
  var all = ATF.files || [];
  var words = q.toLowerCase().split(/[\s/]+/).filter(Boolean);
  var last = words.length ? words[words.length - 1] : '';
  /** @type {{f: string, rank: number}[]} */
  var got = [];
  for (var i = 0; i < all.length && got.length < 400; i++) {
    var f = all[i], low = f.toLowerCase();
    if (!words.every(function (w) { return low.indexOf(w) >= 0; })) continue;
    var base = low.slice(low.lastIndexOf('/') + 1);
    got.push({ f: f, rank: (last && base.indexOf(last) === 0 ? 0 : base.indexOf(last) >= 0 ? 1 : 2) * 1000 + f.length });
  }
  return got.sort(function (a, b) { return a.rank - b.rank; }).slice(0, 8).map(function (g) { return g.f; });
}

function atClose() {
  if (ATF.list) ATF.list.hidden = true;
  ATF.from = -1;
  var box = $('oneStartBrief');
  if (box) box.removeAttribute('aria-activedescendant');
}

/** @param {HTMLTextAreaElement} box @param {string} f */
function atPick(box, f) {
  var v = box.value, caret = box.selectionStart || 0;
  var before = v.slice(0, ATF.from), after = v.slice(caret);
  box.value = before + f + (/^\s/.test(after) ? '' : ' ') + after;
  var at = before.length + f.length + 1;
  box.setSelectionRange(at, at);
  box.dispatchEvent(new Event('input', { bubbles: true }));
  atClose();
  box.focus();
  neatUsed('at_files', 'named', f);
}

/** @param {HTMLTextAreaElement} box */
function atDraw(box) {
  var list = ATF.list;
  if (!list) return;
  var before = box.value.slice(0, box.selectionStart || 0);
  var m = /(^|\s)@([\w.\/-]*)$/.exec(before);
  if (!m || spaceNow() !== NEAT.code) { atClose(); return; }
  ATF.from = before.length - m[2].length - 1;
  if (!ATF.files) {
    list.textContent = '';
    list.appendChild(el('div', 'slash-none', 'Reading the files of Rouh\'s code…'));
    list.hidden = false;
    if (!ATF.asking) {
      ATF.asking = true;
      realFetch('/api/build-neat/files', { credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : { files: [] }; })
        .then(function (got) { ATF.files = Array.isArray(got.files) ? got.files : []; })
        .catch(function () { ATF.files = []; })
        .then(function () { ATF.asking = false; if (ATF.from >= 0) atDraw(box); });
    }
    return;
  }
  ATF.shown = atMatch(m[2]);
  ATF.at = 0;
  list.textContent = '';
  if (!ATF.shown.length) {
    list.appendChild(el('div', 'slash-none', m[2] ? 'No file of Rouh\'s code has "' + m[2] + '" in its path.' : 'No files to name.'));
  }
  ATF.shown.forEach(function (f, i) {
    var item = el('div', 'slash-item neat-at-item' + (i === 0 ? ' on' : ''), '');
    item.id = 'neatAt' + i;
    item.setAttribute('role', 'option');
    item.setAttribute('aria-selected', i === 0 ? 'true' : 'false');
    var slash = f.lastIndexOf('/');
    item.append(el('span', 'neat-at-name', f.slice(slash + 1)), el('span', 'slash-says neat-at-dir', slash > 0 ? f.slice(0, slash) : ''));
    item.addEventListener('mousedown', function (e) { e.preventDefault(); atPick(box, f); });
    list.appendChild(item);
  });
  list.hidden = false;
  if (ATF.shown.length) box.setAttribute('aria-activedescendant', 'neatAt0');
}

/** @param {number} step */
function atMove(step) {
  var list = ATF.list;
  if (!list || !ATF.shown.length) return;
  ATF.at = (ATF.at + step + ATF.shown.length) % ATF.shown.length;
  list.querySelectorAll('.neat-at-item').forEach(function (n, i) {
    n.classList.toggle('on', i === ATF.at);
    n.setAttribute('aria-selected', i === ATF.at ? 'true' : 'false');
  });
  var on = list.querySelector('.neat-at-item.on');
  if (on) on.scrollIntoView({ block: 'nearest' });
  var box = $('oneStartBrief');
  if (box) box.setAttribute('aria-activedescendant', 'neatAt' + ATF.at);
}

/** Sets up at_files, when it is on. */
function setUpAtFiles() {
  if (neatOn('at_files') && NEAT.code && !FRAMED) {
    (function () {
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      if (!box || !box.parentNode) return;
      var brief = box;
      var list = el('div', 'neat-at-list');
      list.id = 'neatAtList';
      list.setAttribute('role', 'listbox');
      list.setAttribute('aria-label', 'Files of Rouh\'s code');
      list.hidden = true;
      brief.parentNode.insertBefore(list, brief.nextSibling);
      ATF.list = list;
      brief.setAttribute('aria-controls', 'neatAtList');
      brief.addEventListener('input', function () { atDraw(brief); });
      brief.addEventListener('click', function () { atDraw(brief); });
      brief.addEventListener('blur', function () { window.setTimeout(atClose, 150); });
      brief.addEventListener('keydown', function (e) {
        if (list.hidden) return;
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); e.stopPropagation(); atMove(e.key === 'ArrowDown' ? 1 : -1); return; }
        if ((e.key === 'Enter' || e.key === 'Tab') && ATF.shown.length && !e.shiftKey && !e.metaKey && !e.ctrlKey) {
          e.preventDefault(); e.stopPropagation(); atPick(brief, ATF.shown[ATF.at]); return;
        }
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); atClose(); }
      }, true);
      var dlg = $('oneStartDialog');
      if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) atClose(); })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    }());
  }
}

/* brief_stuck */

/** A frame the screen took this long or longer to draw is a moment it could not answer a press. */
var STUCK_MARK = 200;

/** The moments kept, per screen's path: the longest few. @type {{path: string, at: number, ms: number, blocked: number, what: string}[]} */
var STUCK = [];

/** When Start a run last opened: what it does itself is not the screen's. */
var STUCK_OPENED = { at: 0 };

/** Which script held a frame, in words. @param {any} e */
function stuckWhat(e) {
  var scripts = Array.isArray(e.scripts) ? e.scripts.slice() : [];
  scripts.sort(function (/** @type {any} */ a, /** @type {any} */ b) { return (b.duration || 0) - (a.duration || 0); });
  var s = scripts[0];
  if (!s) return 'no script of the page\'s own: the browser\'s style, layout or painting';
  var src = String(s.sourceURL || '');
  try { if (src) src = new URL(src).pathname; } catch (err) { /* kept as said */ }
  src = src.replace(/\.[0-9a-f]{8,}\.js$/, '.js');
  var fn = s.sourceFunctionName ? s.sourceFunctionName + '()' : 'its top level';
  var by = s.invoker ? ', started by ' + String(s.invoker).slice(0, 60) : '';
  return (src || 'a script with no file') + ', ' + fn + ' for ' + Math.round(s.duration || 0) + ' ms' + by;
}

/** The moments this screen stuck, for a run's brief; "" when it never did. */
function stuckWords() {
  var path = location.pathname;
  var here = STUCK.filter(function (s) { return s.path === path; });
  if (!here.length) return '';
  here.sort(function (a, b) { return b.ms - a.ms; });
  return ['When the screen stuck: ' + screenName() + ' (' + path + ') took ' + STUCK_MARK + ' ms or more to draw a frame '
    + here.length + (here.length === 1 ? ' time' : ' times') + ' (the browser\'s long animation frames), so a press then waited. The longest:']
    .concat(here.slice(0, 5).map(function (s) {
      return '- ' + s.ms + ' ms' + (s.blocked ? ' (' + s.blocked + ' ms of it blocking)' : '') + ', '
        + Math.round(s.at / 1000) + ' s after the page opened: ' + s.what;
    })).join('\n');
}

/** Sets up brief_stuck, when it is on. */
function setUpBriefStuck() {
  if (crispOn('brief_stuck') && CRISP.code && !FRAMED && typeof PerformanceObserver === 'function'
      && (PerformanceObserver.supportedEntryTypes || []).indexOf('long-animation-frame') >= 0) {
    (function () {
      new PerformanceObserver(function (list) {
        list.getEntries().forEach(function (/** @type {any} */ e) {
          if (e.duration < STUCK_MARK) return;
          // What Start a run does as it opens is not the screen behind.
          if (STUCK_OPENED.at && e.startTime >= STUCK_OPENED.at - 50) return;
          STUCK.push({ path: location.pathname, at: Math.round(e.startTime), ms: Math.round(e.duration),
            blocked: Math.round(e.blockingDuration || 0), what: stuckWhat(e) });
          if (STUCK.length > 60) { STUCK.sort(function (a, b) { return b.ms - a.ms; }); STUCK.length = 40; }
        });
      }).observe({ type: 'long-animation-frame', buffered: true });
      var form = $('oneStartForm');
      var dlg = $('oneStartDialog');
      if (!form) return;
      if (dlg) new MutationObserver(function () {
        STUCK_OPENED.at = (/** @type {HTMLDialogElement} */ (dlg)).open ? performance.now() : 0;
      }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
      document.addEventListener('submit', function (e) {
        if (e.target !== form || spaceNow() !== CRISP.code) return;
        var words = stuckWords();
        var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
        if (!words || !box || !box.value.trim() || box.value.indexOf('When the screen stuck: ') >= 0) return;
        box.value = box.value.replace(/\s+$/, '') + '\n\n' + words;
        crispUsed('brief_stuck', 'started', location.pathname + ' ' + words.split('\n').length + ' lines');
      }, true);
    }());
  }
}

/* bang_genes */

/** @type {{genes: {key: string, name: string, what: string, files: string[], more: number}[] | null, asking: boolean, list: HTMLElement | null, shown: {key: string, name: string, what: string, files: string[], more: number}[], at: number, from: number}} */
var BANG = { genes: null, asking: false, list: null, shown: [], at: 0, from: -1 };

/** The genes that fit the words after the !, at most 8: a name that starts with them first. @param {string} q */
function bangMatch(q) {
  var all = BANG.genes || [];
  var words = q.toLowerCase().split(/\s+/).filter(Boolean);
  /** @type {{g: any, rank: number}[]} */
  var got = [];
  all.forEach(function (g) {
    var hay = (g.name + ' ' + g.key).toLowerCase();
    if (!words.every(function (w) { return hay.indexOf(w) >= 0; })) return;
    var name = g.name.toLowerCase();
    var first = words[0] || '';
    got.push({ g: g, rank: (first && name.indexOf(first) === 0 ? 0 : first && (' ' + name).indexOf(' ' + first) >= 0 ? 1 : 2) * 1000 + g.name.length });
  });
  return got.sort(function (a, b) { return a.rank - b.rank; }).slice(0, 8).map(function (x) { return x.g; });
}

function bangClose() {
  if (BANG.list) BANG.list.hidden = true;
  BANG.from = -1;
  var box = $('oneStartBrief');
  if (box) box.removeAttribute('aria-activedescendant');
}

/** @param {HTMLTextAreaElement} box @param {{key: string, name: string, what: string, files: string[], more: number}} g */
function bangPick(box, g) {
  var v = box.value, caret = box.selectionStart || 0;
  var before = v.slice(0, BANG.from), after = v.slice(caret);
  var said = 'the gene "' + g.name + '" (' + g.key + ')';
  box.value = before + said + (/^\s/.test(after) ? '' : ' ') + after;
  var at = before.length + said.length + 1;
  // Its files go at the end of the brief, once, so the run starts where the gene is.
  if (g.files.length && box.value.indexOf('Gene ' + g.key + ' owns') < 0) {
    box.value = box.value.replace(/\s+$/, '') + '\n\nGene ' + g.key + ' owns ' + g.files.join(', ')
      + (g.more ? ' and ' + g.more + ' more (rouh/genes/owners.json)' : '') + '; its commit ends with "Gene: ' + g.key + '".';
  }
  box.setSelectionRange(at, at);
  box.dispatchEvent(new Event('input', { bubbles: true }));
  bangClose();
  box.focus();
  crispUsed('bang_genes', 'named', g.key);
}

/** @param {HTMLTextAreaElement} box */
function bangDraw(box) {
  var list = BANG.list;
  if (!list) return;
  var before = box.value.slice(0, box.selectionStart || 0);
  var m = /(^|\s)!([\w'-]*(?: [\w'-]+){0,3})$/.exec(before);
  if (!m || spaceNow() !== CRISP.code) { bangClose(); return; }
  BANG.from = before.length - m[2].length - 1;
  if (!BANG.genes) {
    list.textContent = '';
    list.appendChild(el('div', 'slash-none', 'Reading Rouh\'s genes…'));
    list.hidden = false;
    if (!BANG.asking) {
      BANG.asking = true;
      realFetch('/api/build-crisp/genes', { credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : { genes: [] }; })
        .then(function (got) { BANG.genes = Array.isArray(got.genes) ? got.genes : []; })
        .catch(function () { BANG.genes = []; })
        .then(function () { BANG.asking = false; if (BANG.from >= 0) bangDraw(box); });
    }
    return;
  }
  BANG.shown = bangMatch(m[2]);
  BANG.at = 0;
  list.textContent = '';
  if (!BANG.shown.length) {
    // Words that fit no gene: the ! was most likely only an !, so the list goes away after a word.
    if (/\s$/.test(m[2]) || m[2].split(' ').length > 1) { bangClose(); return; }
    list.appendChild(el('div', 'slash-none', m[2] ? 'No gene of Rouh\'s has "' + m[2] + '" in its name.' : 'No genes to name.'));
  }
  BANG.shown.forEach(function (g, i) {
    var item = el('div', 'slash-item neat-at-item' + (i === 0 ? ' on' : ''), '');
    item.id = 'crispBang' + i;
    item.setAttribute('role', 'option');
    item.setAttribute('aria-selected', i === 0 ? 'true' : 'false');
    item.append(el('span', 'crisp-bang-name', g.name), el('span', 'slash-says neat-at-dir', g.key));
    item.addEventListener('mousedown', function (e) { e.preventDefault(); bangPick(box, g); });
    list.appendChild(item);
  });
  list.hidden = false;
  if (BANG.shown.length) box.setAttribute('aria-activedescendant', 'crispBang0');
}

/** @param {number} step */
function bangMove(step) {
  var list = BANG.list;
  if (!list || !BANG.shown.length) return;
  BANG.at = (BANG.at + step + BANG.shown.length) % BANG.shown.length;
  list.querySelectorAll('.neat-at-item').forEach(function (n, i) {
    n.classList.toggle('on', i === BANG.at);
    n.setAttribute('aria-selected', i === BANG.at ? 'true' : 'false');
  });
  var on = list.querySelector('.neat-at-item.on');
  if (on) on.scrollIntoView({ block: 'nearest' });
  var box = $('oneStartBrief');
  if (box) box.setAttribute('aria-activedescendant', 'crispBang' + BANG.at);
}

/** Sets up bang_genes, when it is on. */
function setUpBangGenes() {
  if (crispOn('bang_genes') && CRISP.code && !FRAMED) {
    (function () {
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      if (!box || !box.parentNode) return;
      var brief = box;
      var list = el('div', 'neat-at-list');
      list.id = 'crispBangList';
      list.setAttribute('role', 'listbox');
      list.setAttribute('aria-label', 'Rouh\'s genes');
      list.hidden = true;
      brief.parentNode.insertBefore(list, brief.nextSibling);
      BANG.list = list;
      brief.addEventListener('input', function () { bangDraw(brief); });
      brief.addEventListener('click', function () { bangDraw(brief); });
      brief.addEventListener('blur', function () { window.setTimeout(bangClose, 150); });
      brief.addEventListener('keydown', function (e) {
        if (list.hidden) return;
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); e.stopPropagation(); bangMove(e.key === 'ArrowDown' ? 1 : -1); return; }
        if ((e.key === 'Enter' || e.key === 'Tab') && BANG.shown.length && !e.shiftKey && !e.metaKey && !e.ctrlKey) {
          e.preventDefault(); e.stopPropagation(); bangPick(brief, BANG.shown[BANG.at]); return;
        }
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); bangClose(); }
      }, true);
      var dlg = $('oneStartDialog');
      if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) bangClose(); })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    }());
  }
}

/* brief_problems */

/** The testers' open problems on the screen behind, read as Start a run opens.
 * @type {{path: string, list: {number: number, what: string, how_bad: string, count: number, decided: string, fix: string}[] | null}} */
var TRIPPED = { path: '', list: null };

var TRIPPED_BAD = { blocked: 'stopped the tester', confused: 'confused the tester', annoyed: 'annoyed the tester', minor: 'minor' };

/** The problems, as a brief is told them; "" when there are none. */
function trippedWords() {
  var list = TRIPPED.list;
  if (!list || !list.length || TRIPPED.path !== location.pathname) return '';
  return ['What testers tripped on here: the trials found ' + (list.length === 1 ? 'this problem' : 'these problems') + ' on '
    + screenName() + ' (' + location.pathname + '), still open, worst and most seen first (rouh-trial problem <n> has each whole):']
    .concat(list.map(function (p) {
      var bad = /** @type {Record<string, string>} */ (TRIPPED_BAD)[p.how_bad] || p.how_bad;
      var what = p.what + (/[.!?"')]$/.test(p.what) ? '' : '.');
      return '- Problem ' + p.number + ', ' + bad + ', seen ' + p.count + (p.count === 1 ? ' time' : ' times') + ': ' + what
        + (p.decided ? ' The owner decided: "' + p.decided + '"' : p.fix ? ' The tester suggested: ' + p.fix : '');
    })).concat(['Fix those this change touches on the way, the owner\'s way where they decided, and say which.']).join('\n');
}

/** Sets up brief_problems, when it is on. */
function setUpBriefProblems() {
  if (sharpOn('brief_problems') && SHARP.code && !FRAMED) {
    (function () {
      var form = $('oneStartForm');
      var dlg = $('oneStartDialog');
      if (!form || !dlg) return;
      var ask = function () {
        var path = location.pathname;
        if (TRIPPED.path === path && TRIPPED.list) return;
        TRIPPED.path = path;
        TRIPPED.list = null;
        realFetch('/api/build-sharp/problems?path=' + encodeURIComponent(path), { credentials: 'same-origin' })
          .then(function (r) { return r.ok ? r.json() : { problems: [] }; })
          .then(function (got) { if (TRIPPED.path === path) TRIPPED.list = Array.isArray(got.problems) ? got.problems : []; })
          .catch(function () { TRIPPED.list = []; });
      };
      new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) ask(); })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
      document.addEventListener('submit', function (e) {
        if (e.target !== form || spaceNow() !== SHARP.code) return;
        var words = trippedWords();
        var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
        if (!words || !box || !box.value.trim() || box.value.indexOf('What testers tripped on here: ') >= 0) return;
        box.value = box.value.replace(/\s+$/, '') + '\n\n' + words;
        sharpUsed('brief_problems', 'started', location.pathname + ' ' + (TRIPPED.list || []).length + ' problems');
      }, true);
    }());
  }
}

/* caret_changes */

/** @type {{list: {sha: string, day: string, subject: string, files: string[], more: number}[] | null, asking: boolean, box: HTMLElement | null, shown: {sha: string, day: string, subject: string, files: string[], more: number}[], at: number, from: number}} */
var CARET = { list: null, asking: false, box: null, shown: [], at: 0, from: -1 };

/** The changes that fit the words after the ^, at most 8, newest first. @param {string} q */
function caretMatch(q) {
  var words = q.toLowerCase().split(/\s+/).filter(Boolean);
  return (CARET.list || []).filter(function (c) {
    var hay = (c.sha + ' ' + c.subject + ' ' + c.files.join(' ')).toLowerCase();
    return words.every(function (w) { return hay.indexOf(w) >= 0; });
  }).slice(0, 8);
}

function caretClose() {
  if (CARET.box) CARET.box.hidden = true;
  CARET.from = -1;
  var b = $('oneStartBrief');
  if (b) b.removeAttribute('aria-activedescendant');
}

/** @param {HTMLTextAreaElement} box @param {{sha: string, day: string, subject: string, files: string[], more: number}} c */
function caretPick(box, c) {
  var v = box.value, caret = box.selectionStart || 0;
  var before = v.slice(0, CARET.from), after = v.slice(caret);
  var said = 'the change ' + c.sha + ' ("' + c.subject + '", ' + c.day + ')';
  box.value = before + said + (/^\s/.test(after) ? '' : ' ') + after;
  var at = before.length + said.length + 1;
  if (c.files.length && box.value.indexOf('Change ' + c.sha + ' touched') < 0) {
    box.value = box.value.replace(/\s+$/, '') + '\n\nChange ' + c.sha + ' touched ' + c.files.join(', ')
      + (c.more ? ' and ' + c.more + ' more' : '') + ' (git show ' + c.sha + ').';
  }
  box.setSelectionRange(at, at);
  box.dispatchEvent(new Event('input', { bubbles: true }));
  caretClose();
  box.focus();
  sharpUsed('caret_changes', 'named', c.sha);
}

/** @param {HTMLTextAreaElement} box */
function caretDraw(box) {
  var list = CARET.box;
  if (!list) return;
  var before = box.value.slice(0, box.selectionStart || 0);
  var m = /(^|\s)\^([\w'.\/-]*(?: [\w'.\/-]+){0,3})$/.exec(before);
  if (!m || spaceNow() !== SHARP.code) { caretClose(); return; }
  CARET.from = before.length - m[2].length - 1;
  if (!CARET.list) {
    list.textContent = '';
    list.appendChild(el('div', 'slash-none', 'Reading Rouh\'s latest changes…'));
    list.hidden = false;
    if (!CARET.asking) {
      CARET.asking = true;
      realFetch('/api/build-sharp/changes', { credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : { changes: [] }; })
        .then(function (got) { CARET.list = Array.isArray(got.changes) ? got.changes : []; })
        .catch(function () { CARET.list = []; })
        .then(function () { CARET.asking = false; if (CARET.from >= 0) caretDraw(box); });
    }
    return;
  }
  CARET.shown = caretMatch(m[2]);
  CARET.at = 0;
  list.textContent = '';
  if (!CARET.shown.length) {
    if (/\s$/.test(m[2]) || m[2].split(' ').length > 1) { caretClose(); return; }
    list.appendChild(el('div', 'slash-none', m[2] ? 'No recent change of Rouh\'s has "' + m[2] + '" in it.' : 'No changes to name.'));
  }
  CARET.shown.forEach(function (c, i) {
    var item = el('div', 'slash-item neat-at-item' + (i === 0 ? ' on' : ''), '');
    item.id = 'sharpCaret' + i;
    item.setAttribute('role', 'option');
    item.setAttribute('aria-selected', i === 0 ? 'true' : 'false');
    item.append(el('span', 'sharp-caret-subject', c.subject), el('span', 'slash-says sharp-caret-sha', c.sha));
    // hover: nothing opens on one; press.js keeps this older title for when the thing is held.
    item.title = c.subject + ' (' + c.sha + ', ' + c.day + ')';
    item.addEventListener('mousedown', function (e) { e.preventDefault(); caretPick(box, c); });
    list.appendChild(item);
  });
  list.hidden = false;
  if (CARET.shown.length) box.setAttribute('aria-activedescendant', 'sharpCaret0');
}

/** @param {number} step */
function caretMove(step) {
  var list = CARET.box;
  if (!list || !CARET.shown.length) return;
  CARET.at = (CARET.at + step + CARET.shown.length) % CARET.shown.length;
  list.querySelectorAll('.neat-at-item').forEach(function (n, i) {
    n.classList.toggle('on', i === CARET.at);
    n.setAttribute('aria-selected', i === CARET.at ? 'true' : 'false');
  });
  var on = list.querySelector('.neat-at-item.on');
  if (on) on.scrollIntoView({ block: 'nearest' });
  var b = $('oneStartBrief');
  if (b) b.setAttribute('aria-activedescendant', 'sharpCaret' + CARET.at);
}

/** Sets up caret_changes, when it is on. */
function setUpCaretChanges() {
  if (sharpOn('caret_changes') && SHARP.code && !FRAMED) {
    (function () {
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      if (!box || !box.parentNode) return;
      var brief = box;
      var list = el('div', 'neat-at-list');
      list.id = 'sharpCaretList';
      list.setAttribute('role', 'listbox');
      list.setAttribute('aria-label', 'Rouh\'s latest changes');
      list.hidden = true;
      brief.parentNode.insertBefore(list, brief.nextSibling);
      CARET.box = list;
      brief.addEventListener('input', function () { caretDraw(brief); });
      brief.addEventListener('click', function () { caretDraw(brief); });
      brief.addEventListener('blur', function () { window.setTimeout(caretClose, 150); });
      brief.addEventListener('keydown', function (e) {
        if (list.hidden) return;
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); e.stopPropagation(); caretMove(e.key === 'ArrowDown' ? 1 : -1); return; }
        if ((e.key === 'Enter' || e.key === 'Tab') && CARET.shown.length && !e.shiftKey && !e.metaKey && !e.ctrlKey) {
          e.preventDefault(); e.stopPropagation(); caretPick(brief, CARET.shown[CARET.at]); return;
        }
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); caretClose(); }
      }, true);
      var dlg = $('oneStartDialog');
      if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) caretClose(); })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    }());
  }
}

export {
  setUpBriefCheck, setUpBriefWhere, setUpBriefSteps, setUpBriefConsole, setUpBriefNotices, setUpBriefView,
  setUpBriefLook, setUpBriefKept, setUpBriefOff, setUpUsualLines, setUpBriefVersion, setUpAtFiles,
  setUpBriefStuck, setUpBangGenes, setUpBriefProblems, setUpCaretChanges
};
