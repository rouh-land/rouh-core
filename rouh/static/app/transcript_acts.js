/* Rouh's page, the conversation: the row of small buttons under a message - ask again, copy, edit, when, read
 * aloud, say it more simply, the arrows between its versions - kept to one line, with More for what does not fit.
 *
 * How one button is made, and ticks once it has copied (`actBtn`, `copied`), and the switch for reading every
 * answer aloud are still in app/transcript.js.
 *
 * Part of app/transcript.js until 2 January 2027, which takes what it needs from here and hands on to the other
 * modules the names they take from it. This module runs just before it, and at its top level only makes its own
 * variables: what attaches to the page as it loads is still in app/transcript.js.
 */
import { shared } from 'app/shared.js';
import { $, el } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { readAloud } from 'app/playback.js';
import { svgEl } from 'app/cards.js';
import { copyText } from 'app/runs.js';
import { routeDraw } from 'app/turnline.js';
import { actBtn, copied, editTurn, speakAllBtn, transcriptEl, wordsOf } from 'app/transcript.js';
import { askAgain, stepVersion } from 'app/transcript_again.js';

/* ---------- what a message can do -------------------------------------

   Under every message in the stream, a quiet row of icons: retry, copy and,
   on the person's own messages, edit. It exists because re-asking used to
   mean sending the same words a second time, which left the conversation
   holding the question twice with the old answer in between - which is what
   Petar was looking at on 20 September 2026.

   Retry and edit are one thing with one difference. Both ask the server to
   answer an exchange again (`retry` in PROTOCOL.md); edit sends the new
   wording with it. The answer that comes back takes the old one's place in
   the stream, and the old one is kept: the arrows in this same row step
   between the tries, and the counter says which one is being read.

   An exchange is a question and its answer, and both carry its number in
   `data-root`. That is the whole of what a button needs to know, so the same
   row works under a message drawn live, one read back out of the history,
   and one that arrived from the person's phone.  */

function actIcon(kind) {
  var svg = svgEl('svg', {
    viewBox: '0 0 24 24', width: '14', height: '14', fill: 'none',
    stroke: 'currentColor', 'stroke-width': '1.8',
    'stroke-linecap': 'round', 'stroke-linejoin': 'round' });
  svg.setAttribute('aria-hidden', 'true');
  if (kind === 'retry') {
    svg.appendChild(svgEl('path', { d: 'M20 12a8 8 0 1 1-2.3-5.6' }));
    svg.appendChild(svgEl('path', { d: 'M20 4v4.5h-4.5' }));
  } else if (kind === 'copy') {
    svg.appendChild(svgEl('rect', { class: 'ico-copy', x: '9', y: '9',
                                    width: '11', height: '11', rx: '2' }));
    svg.appendChild(svgEl('path', { class: 'ico-copy', d: 'M5 15V5a2 2 0 0 1 2-2h10' }));
    svg.appendChild(svgEl('path', { class: 'ico-copied', d: 'M5 13l4.5 4.5L19 7' }));
  } else if (kind === 'edit') {
    svg.appendChild(svgEl('path', { d: 'M4 20h4L19 9a2.1 2.1 0 0 0-3-3L5 17v3z' }));
    svg.appendChild(svgEl('path', { d: 'M14.5 7.5l2 2' }));
  } else if (kind === 'prev') {
    svg.appendChild(svgEl('path', { d: 'M14.5 6l-6 6 6 6' }));
  } else if (kind === 'next') {
    svg.appendChild(svgEl('path', { d: 'M9.5 6l6 6-6 6' }));
  } else if (kind === 'info') {
    svg.appendChild(svgEl('circle', { cx: '12', cy: '12', r: '9' }));
    svg.appendChild(svgEl('path', { d: 'M12 11v5.5M12 7.6v.4' }));
  } else if (kind === 'when') {
    svg.appendChild(svgEl('circle', { cx: '12', cy: '12', r: '9' }));
    svg.appendChild(svgEl('path', { d: 'M12 7.5V12l3 2' }));
  } else if (kind === 'more') {
    svg.appendChild(svgEl('path', { d: 'M5 12h.01M12 12h.01M19 12h.01', 'stroke-width': '2.6' }));
  } else if (kind === 'plain') {
    // Three lines growing shorter: the same said in fewer, plainer words (`rouh/say_plainer.py`).
    svg.appendChild(svgEl('path', { d: 'M4 7h16M4 12h11M4 17h6' }));
  } else if (kind === 'say') {
    // A speaker with its sound, and while it reads, a square to stop it.
    svg.appendChild(svgEl('path', { class: 'ico-say', d: 'M4 9.5h3.5L12 5.5v13l-4.5-4H4z' }));
    svg.appendChild(svgEl('path', { class: 'ico-say', d: 'M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11' }));
    svg.appendChild(svgEl('rect', { class: 'ico-stop', x: '7', y: '7', width: '10', height: '10',
                                    rx: '1.5', fill: 'currentColor' }));
  }
  return svg;
}

/* Say it more simply (`rouh/say_plainer.py`): one press under an answer asks for it again in
   plain words, as a message of the person's own in the box, sent the way Send sends it. The page
   is told whether its switch is on, in `#rouhPlainer`. */
var PLAINER = (function () {
  try {
    var node = document.getElementById('rouhPlainer');
    return node ? JSON.parse(node.textContent || 'null') : null;
  } catch (err) { return null; }
}());

function plainerOn() { return !!(PLAINER && PLAINER.on && PLAINER.ask); }

/** @param {HTMLElement} turn */
function sayPlainer(turn) {
  var words = turnWords(turn).replace(/\s+/g, ' ').trim();
  var box = /** @type {HTMLTextAreaElement | null} */ ($('input'));
  var go = $('sendBtn');
  if (!words || !box || !go || !PLAINER) return;
  var start = words.length > 90 ? words.slice(0, 90).replace(/\s+\S*$/, '') + '...' : words;
  box.value = String(PLAINER.ask).replace('{start}', start);
  go.click();
  fetch('/api/say-plainer', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(function () {});
}

function copyFrom(b, text, said) {
  if (!text) return;
  // An answer's own Copy also puts its look on the clipboard (`rouh/first_smooth.py`, copy_rich).
  var rich = window.RouhSmooth ? window.RouhSmooth.rich(b, text) : null;
  // The blanks still empty in it are named (`rouh/first_hour.py`, copy_blanks).
  (rich || copyText(text)).then(function () { copied(b, said); if (window.RouhHour) window.RouhHour.blanks(b, text); })
    .catch(function (err) { notify(err.message, { tone: 'error' }); });
}

// The words of a message, as they were written rather than as they are drawn.
function turnWords(turn) {
  var parts = [];
  var bodies = turn.querySelectorAll(':scope > .turn-body');
  for (var i = 0; i < bodies.length; i++) {
    if (bodies[i].classList.contains('dots')) continue;
    var said = wordsOf(bodies[i]).trim();
    // A draft's blanks as they were filled in (`rouh/first_exact.py`, blank_fill).
    if (said && window.RouhExact) said = window.RouhExact.filled(bodies[i], said);
    if (said) parts.push(said);
  }
  return parts.join('\n\n');
}

function exchangeOf(turn) {
  var root = turn && turn.getAttribute('data-root');
  return root ? Number(root) : 0;
}

/* The row itself, built once per message and kept up to date after that.

   Which buttons a message gets is decided by whose message it is: everybody's
   can be retried and copied, and only the person's own can be edited, since
   there is nothing to edit about words Rouh wrote. */
function fitActs(turn) {
  if (!turn || !turn.classList || !turn.classList.contains('turn')) return;
  if (turn.classList.contains('partial') || turn.classList.contains('typing')) return;
  // Not read yet, so there is nothing to ask again, copy or edit until it is.
  if (turn.classList.contains('waiting')) return;
  var mine = turn.classList.contains('user');
  var row = turn.querySelector(':scope > .turn-acts');
  if (!row) {
    row = el('div', 'turn-acts');
    var steps = el('div', 'turn-steps');
    steps.hidden = true;
    row.appendChild(steps);

    var askai = turn.classList.contains('askai');
    // A notice kept in its chat (`noticeMark`) answered nothing, so there is
    // nothing to answer again.
    var notice = turn.classList.contains('notice');
    // A message sent while an answer was being written, and read part way
    // through it: the exchange it is in is the question above's, so asking it
    // again or editing it would be asking that question, not this.
    var steered = turn.classList.contains('steered');
    // Somebody else's words in a shared page's conversation (`roomMark`): asking them again or editing them would
    // be the owner's turn doing what a guest said, which the server refuses too (`Session.answer_again`).
    // Nor a message Rouh sent for the person (`rouh/chief_of_staff.py`): asked again it would be theirs.
    if (turn.classList.contains('room-guest') || turn.classList.contains('cos-auto')) steered = true;
    var retry = actBtn('retry', mine ? 'Ask this again' : 'Answer this again');
    retry.addEventListener('click', function () { askAgain(turn); });
    if (!askai && !notice && !steered) row.appendChild(retry);

    var copy = actBtn('copy', mine ? 'Copy this message' : 'Copy this answer');
    copy.addEventListener('click', function () {
      copyFrom(copy, turnWords(turn), 'Copied the message');
    });
    row.appendChild(copy);

    if (mine && !askai && !steered) {
      var edit = actBtn('edit', 'Edit this message and ask again');
      edit.addEventListener('click', function () { editTurn(turn); });
      row.appendChild(edit);
    }

    var when = actBtn('when', mine ? 'When this was sent' : 'When this was written');
    when.setAttribute('aria-expanded', 'false');
    when.addEventListener('click', function () { toggleWhen(turn, when); });
    row.appendChild(when);

    // After the clock, on what the person receives: the message read aloud in
    // Rouh's own voice (fr_fc456cc390af, app/playback.js `readAloud`).
    if (!mine) {
      var say = actBtn('say', 'Read this aloud');
      say.setAttribute('aria-pressed', 'false');
      say.addEventListener('click', function () {
        // The switch for every answer comes with the first press, and only then (Petar, 22 December 2026:
        // "When you press read aloud once, it turns into a duplex of stop button and small toggle switch").
        if (!askai && !notice && !row.querySelector('.act-sayall')) say.after(speakAllBtn());
        readAloud(say, turnWords(turn));
      });
      row.appendChild(say);
    }
    // Say it more simply, on an answer, while its switch is on (`rouh/say_plainer.py`).
    if (!mine && !askai && !notice && plainerOn()) {
      var plain = actBtn('plain', 'Say it more simply');
      plain.addEventListener('click', function () { sayPlainer(turn); });
      row.appendChild(plain);
    }
    row.__steps = steps;
    ACTS_KIDS.observe(row, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden', 'aria-pressed', 'aria-checked'] });
    if (ACTS_WIDTH) ACTS_WIDTH.observe(row); else actsFitSoon(row);
  }
  // When it was: the stored message's own time, and for one drawn live, the
  // moment it was finished here.
  if (turn.__at == null) {
    var stored = turn.getAttribute('data-at');
    turn.__at = stored ? Number(stored) : Date.now() / 1000;
  }
  // Last in the message, under the words and any note, and
  // the clock's line under the row while it is open.
  turn.appendChild(row);
  var told = turn.querySelector(':scope > .turn-when');
  if (told) turn.appendChild(told);
  // A turn that did all its work through tools has no words in it, and a
  // copy button that copies nothing is a button that looks broken.
  var copyBtn = row.querySelector('.act-copy');
  if (copyBtn) copyBtn.disabled = !turnWords(turn);
  var sayBtn = row.querySelector('.act-say');
  if (sayBtn) sayBtn.disabled = !turnWords(turn);
  fitSteps(turn, row);
  return row;
}

/* ---------- one line of buttons under a message, whatever it holds ----------

   Petar, 22 December 2026: "Answer options ... Those icons should never overflow to two lines." A long answer
   has up to a dozen, some put there by other features. Their order is the style sheet's (`.turn-acts .act-*`),
   the same under every answer; the row is one line tall, and what does not fit is reached from More at its
   right end, which lists those buttons by name and presses the very ones that are out of sight. Whether More
   is needed is measured when a row changes or its width does, all rows in one pass before the next frame. */
var ACTS = { rows: /** @type {Set<HTMLElement>} */ (new Set()), queued: false };

function actsFit() {
  ACTS.queued = false;
  var rows = Array.from(ACTS.rows), over = [], i;
  ACTS.rows.clear();
  var wide = rows.map(function (row) { return row.offsetWidth; });
  for (i = 0; i < rows.length; i++) rows[i].classList.toggle('is-tight', wide[i] > 0 && wide[i] < 215);
  for (i = 0; i < rows.length; i++) {
    // What More takes at the end is given back first: the question is whether all fits without it.
    var room = wide[i], need = 0, gap = parseFloat(getComputedStyle(rows[i]).columnGap) || 0;
    for (var c = rows[i].firstElementChild; c; c = c.nextElementSibling) {
      var w = /** @type {HTMLElement} */ (c).offsetWidth;
      if (w && !c.classList.contains('act-more')) need += w + gap;
    }
    // Not on the screen: nothing to measure, and the watch on its width asks again when it is.
    over.push(room ? need - gap > room + 0.5 : null);
  }
  for (i = 0; i < rows.length; i++) {
    if (over[i] === null || rows[i].classList.contains('is-over') === over[i]) continue;
    if (over[i] && !rows[i].querySelector(':scope > .act-more')) {
      var more = actBtn('more', 'More for this message');
      more.setAttribute('aria-haspopup', 'menu');
      more.setAttribute('aria-expanded', 'false');
      more.addEventListener('click', actsMore);
      rows[i].appendChild(more);
    }
    rows[i].classList.toggle('is-over', !!over[i]);
  }
}

/** @param {HTMLElement} row */
function actsFitSoon(row) {
  ACTS.rows.add(row);
  if (ACTS.queued) return;
  ACTS.queued = true;
  requestAnimationFrame(actsFit);
}
var ACTS_WIDTH = window.ResizeObserver ? new ResizeObserver(function (seen) {
  seen.forEach(function (s) { actsFitSoon(/** @type {HTMLElement} */ (s.target)); });
}) : null;
var ACTS_KIDS = new MutationObserver(function (seen) {
  seen.forEach(function (s) { actsFitSoon(/** @type {HTMLElement} */ (s.target)); });
});

/** The buttons of a row that did not fit on its line. @param {HTMLElement} row */
function actsHidden(row) {
  var foot = row.getBoundingClientRect().bottom;
  return /** @type {HTMLButtonElement[]} */ (Array.from(row.querySelectorAll('.act:not(.act-more)'))).filter(function (b) {
    return b.offsetWidth > 0 && b.getBoundingClientRect().top >= foot - 4;
  }).sort(function (a, b) { return Number(getComputedStyle(a).order) - Number(getComputedStyle(b).order); });
}

/** @this {HTMLElement} */
function actsMore() {
  var more = this, row = /** @type {HTMLElement} */ (more.parentElement);
  if (more.getAttribute('aria-expanded') === 'true') { actsMoreShut(); return; }
  actsMoreShut();
  var menu = el('div', 'acts-menu');
  menu.setAttribute('role', 'menu');
  menu.setAttribute('aria-label', 'More for this message');
  actsHidden(row).forEach(function (b) {
    var it = el('button', 'acts-menu-row');
    it.type = 'button';
    it.setAttribute('role', 'menuitem');
    it.disabled = b.disabled;
    var ico = b.querySelector('svg');
    if (ico) it.appendChild(ico.cloneNode(true));
    it.appendChild(el('span', '', b.dataset.firstName || b.getAttribute('aria-label') || b.title));
    it.addEventListener('click', function () { actsMoreShut(); b.click(); });
    menu.appendChild(it);
  });
  if (!menu.firstChild) return;
  document.body.appendChild(menu);
  more.setAttribute('aria-expanded', 'true');
  // Over the row when there is room there, else under it, and always inside what can be seen.
  var r = more.getBoundingClientRect(), seen = window.visualViewport;
  var top = seen ? seen.offsetTop : 0, foot = top + (seen ? seen.height : window.innerHeight);
  var above = r.top - top - 16, below = foot - r.bottom - 16, up = above >= menu.offsetHeight || above >= below;
  menu.style.maxHeight = Math.max(100, up ? above : below) + 'px';
  menu.style.top = Math.round(up ? r.top - Math.min(menu.offsetHeight, above) - 6 : r.bottom + 6) + 'px';
  menu.style.left = Math.round(Math.max(8, Math.min(r.right, document.documentElement.clientWidth - 8) - menu.offsetWidth)) + 'px';
  ACTS_OPEN = { menu: menu, more: more };
  /** @type {HTMLElement} */ (menu.firstChild).focus({ preventScroll: true });
}

var ACTS_OPEN = /** @type {{ menu: HTMLElement, more: HTMLElement } | null} */ (null);
/** @param {boolean} [back] put the focus back on More */
function actsMoreShut(back) {
  var o = ACTS_OPEN;
  if (!o) return;
  ACTS_OPEN = null;
  o.menu.remove();
  o.more.setAttribute('aria-expanded', 'false');
  if (back) o.more.focus({ preventScroll: true });
}

/* The back and forward arrows, and "2 of 3" between them.

   They are drawn only where they mean something. Under an answer that is the
   only one there has ever been there is nothing to step to; under a question
   whose wording never changed, a counter would be saying "you asked this
   three times" about words that are identical, so it is the answers that
   carry the counter and the question carries it only once it has really been
   rewritten. */
function fitSteps(turn, row) {
  var steps = row.__steps;
  var root = exchangeOf(turn);
  var info = root ? shared.VERSIONS[root] : null;
  var mine = turn.classList.contains('user');
  var show = !!(info && info.versions > 1 && (!mine || info.edited));
  steps.hidden = !show;
  turn.classList.toggle('has-versions', show);
  if (!show) { steps.textContent = ''; return; }
  steps.textContent = '';
  var back = actBtn('prev', 'The previous version of this');
  back.disabled = info.version <= 1;
  back.addEventListener('click', function () { stepVersion(root, info.version - 1); });
  var count = el('span', 'turn-step-count', info.version + ' of ' + info.versions);
  count.setAttribute('aria-live', 'polite');
  var on = actBtn('next', 'The next version of this');
  on.disabled = info.version >= info.versions;
  on.addEventListener('click', function () { stepVersion(root, info.version + 1); });
  steps.appendChild(back);
  steps.appendChild(count);
  steps.appendChild(on);
}

// Every message of an exchange, brought up to date after its counter changed.
function refreshActs(root) {
  var host = transcriptEl();
  if (!host) return;
  var turns = host.querySelectorAll('.turn[data-root="' + Number(root) + '"]');
  for (var i = 0; i < turns.length; i++) fitActs(turns[i]);
}

/* A line under a message - "you stopped this", "everything above is from
   earlier" - goes under its words and above the row of icons, because the
   row is always the last thing in a message. */
function noteUnder(turn, node) {
  turn.appendChild(node);
  var row = turn.querySelector(':scope > .turn-acts');
  if (row) turn.appendChild(row);
}

/* How the model of an answer was decided (`rouh/modelrouter.py`), drawn in the
   line at the top of its answer (app/turnline.js `routeDraw`). */
function routeMark(turn, route) {
  if (!turn || !route) return;
  routeDraw(turn, route);
  fitActs(turn);
}

/* The exact date and time a message was sent or written, in the person's own
   time zone, said under its row behind the clock icon (fr_bcb7f5453426). One
   is open at a time, and a press anywhere else closes it. */
function whenWords(at) {
  var d = new Date(Number(at) * 1000);
  if (isNaN(d.getTime())) return 'Not known';
  return d.toLocaleString('en-GB', {
    weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
    timeZoneName: 'short' });
}

function closeWhen(except) {
  var host = transcriptEl();
  if (!host) return;
  var open = host.querySelectorAll('.turn > .turn-when');
  for (var i = 0; i < open.length; i++) {
    if (open[i] === except) continue;
    var b = open[i].parentNode.querySelector(':scope > .turn-acts .act-when');
    if (b) b.setAttribute('aria-expanded', 'false');
    open[i].remove();
  }
}

function toggleWhen(turn, b) {
  var said = turn.querySelector(':scope > .turn-when');
  closeWhen(null);
  if (said) return;
  said = el('p', 'turn-when', whenWords(turn.__at));
  turn.appendChild(said);
  b.setAttribute('aria-expanded', 'true');
}

function tagRoot(turn, root) {
  if (!turn || !root) return;
  turn.setAttribute('data-root', String(root));
  fitActs(turn);
}

export { actIcon, ACTS_OPEN, actsMoreShut, closeWhen, copyFrom, exchangeOf, fitActs, noteUnder, refreshActs, routeMark,
  tagRoot, turnWords };
