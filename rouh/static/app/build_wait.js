/* How far a run is, under the chat's line for the call that started it (task 197, step 197-12).
 *
 * Asking Rouh in the chat to change itself drew one green line, `improve_myself`, and Rouh's sentence
 * that it had started; then nothing in the chat until the run's "Changed: ..." came back, ten minutes
 * to an hour and a half later. Its progress was only on Metabolism and the run's own page.
 *
 * Outside the chain, like app/nightly_first.js, and imported by app.js after it. A line whose call
 * started a run carries `data-run` (`drawTool` in app/transcript.js, from `results: [{run}]` on its
 * `tool_end`, `_run_started` in rouh/brain.py, kept with the line across a reload). Under each such
 * line one block says, from the run's own `task` messages (`taskRecs` in app/tasks.js, told by the
 * `rouh:runs` event): its state and how long it has taken, the four stages it has reached (Reading,
 * Changing, Testing, Going live, read off its latest step's words and its state), that latest step,
 * and Watch it live, its page. Nothing is invented: a run this page has no record of says only where
 * to see it. Nothing is kept: the stage reached is read again from the run.
 */
import { el } from 'app/helpers.js';
import { taskRecs } from 'app/tasks.js';

var STYLE = [
  '.tools .build-wait { flex: 1 1 100%; max-width: 520px; display: grid; gap: 8px; padding: 10px 12px;',
  '  background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius-s, 6px); font-size: 12.5px; }',
  '.build-wait-top { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }',
  '.build-wait-state { font-weight: 650; font-size: 13.5px; color: var(--text); }',
  '.build-wait-time { color: var(--dim); }',
  '.build-wait-top a { margin-left: auto; min-height: 44px; display: inline-flex; align-items: center;',
  '  color: var(--accent); text-decoration: underline; text-underline-offset: 3px; }',
  '.build-wait-top a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }',
  '.build-wait-steps { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 4px; }',
  '.build-wait-steps li { display: grid; gap: 4px; font-size: 11.5px; color: var(--dim); min-width: 0; overflow-wrap: anywhere; }',
  '.build-wait-steps li::before { content: ""; height: 4px; border-radius: 2px; background: var(--line); }',
  '.build-wait-steps li.done { color: var(--text); }',
  '.build-wait-steps li.done span::before { content: ""; display: inline-block; width: 4px; height: 8px;',
  '  margin: 0 7px 2px 2px; border: solid var(--accent); border-width: 0 2px 2px 0; transform: rotate(45deg); }',
  '.build-wait-steps li.done::before { background: var(--accent); opacity: .55; }',
  '.build-wait-steps li.now { color: var(--text); font-weight: 650; }',
  '.build-wait-steps li.broke { color: var(--bad); font-weight: 650; }',
  '.build-wait-steps li.broke::before { background: var(--bad); }',
  '.build-wait-steps li.now::before { background: var(--accent); }',
  '.build-wait.finished .build-wait-steps li::before { background: var(--good); opacity: 1; }',
  '.build-wait.finished .build-wait-state { color: var(--good); }',
  '.build-wait.stopped .build-wait-state { color: var(--bad); }',
  '.build-wait-now { margin: 0; color: var(--dim); display: -webkit-box; -webkit-box-orient: vertical;',
  '  -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; overflow-wrap: anywhere; }',
  '.build-wait.finished .build-wait-now { -webkit-line-clamp: 3; line-clamp: 3; }',
  '.build-wait.asking .build-wait-now { -webkit-line-clamp: 4; line-clamp: 4; color: var(--text); }',
  '.build-wait-now b { color: var(--text); font-weight: 600; }',
  '@media (prefers-reduced-motion: no-preference) {',
  '  .build-wait:not(.asking) .build-wait-steps li.now::before { animation: buildWaitBreathe 1.6s ease-in-out infinite; }',
  '  @keyframes buildWaitBreathe { 50% { opacity: .45; } }',
  '}'
].join('\n');

var STAGES = ['Reading', 'Changing', 'Testing', 'Going live'];

/** Which stage a step's words show: 0 when they show none. @param {string} said @param {string} status */
function stageOf(said, status) {
  if (status === 'saving') return 4;
  var s = String(said || '');
  if (/land\.sh|git (commit|push)|\bdeploy|landing/i.test(s)) return 4;
  if (/playwright|browser|e2e\.sh|test world|screenshot|shoot\.mjs|record\.py|selfcheck|\btest/i.test(s)) return 3;
  if (/^(Editing|Writing|Creating|Making|Changing)\b/i.test(s)) return 2;
  if (/^(Reading|Searching|Looking|Listing|Finding|Thinking)\b/i.test(s)) return 1;
  return 0;
}

/** @type {Record<string, number>} the furthest stage each run was seen at, on this page */
var reached = Object.create(null);

/** @param {number} ms */
function took(ms) {
  var m = Math.floor(Math.max(0, ms) / 60000);
  if (m < 1) return 'under a minute';
  if (m < 60) return m + ' min';
  return Math.floor(m / 60) + ' h ' + (m % 60) + ' min';
}

/** @param {any} v @returns {number} */
function when(v) {
  if (typeof v === 'number') return v > 1e12 ? v : v * 1000;
  var t = Date.parse(String(v || ''));
  return isFinite(t) ? t : 0;
}

/** @param {HTMLElement} box @param {string} id @param {string} tool */
function draw(box, id, tool) {
  var rec = taskRecs[id];
  box.textContent = '';
  var top = el('div', 'build-wait-top');
  var link = /** @type {HTMLAnchorElement} */ (el('a', null, 'Watch it live'));
  link.href = '/run/' + encodeURIComponent(id);
  if (!rec) {
    box.className = 'build-wait';
    top.appendChild(el('span', 'build-wait-time', 'This page has no record of this run.'));
    link.textContent = 'See it on its page';
    top.appendChild(link);
    box.appendChild(top);
    return;
  }
  var status = String(rec.status || 'starting');
  var detail = String(rec.detail || '');
  var finished = status === 'done' || status === 'idle' || status === 'reaped';
  var stopped = status === 'failed' || status === 'lost';
  var asking = status === 'waiting';
  var stage = Math.max(reached[id] || 0, stageOf(detail, status));
  reached[id] = stage;
  var word = finished ? 'Finished' : stopped ? 'Stopped' : asking ? 'Waiting for you'
    : status === 'saving' ? 'Going live'
    : status === 'queued' || (status === 'starting' && /^Queued/.test(detail)) ? 'Waiting its turn'
    : status === 'starting' ? 'Starting'
    : (tool === 'improve_myself' ? 'Building' : 'Working');
  var start = when(rec.created_at) || rec.at || Date.now();
  var end = (finished || stopped) ? (when(rec.finished_at) || when(rec.updated_at) || Date.now()) : Date.now();
  box.className = 'build-wait' + (finished ? ' finished' : stopped ? ' stopped' : asking ? ' asking' : '');
  top.appendChild(el('span', 'build-wait-state', word));
  top.appendChild(el('span', 'build-wait-time', ((finished || stopped) ? 'after ' : '') + took(end - start)));
  if (finished || stopped) link.textContent = 'See the run';
  else if (asking) link.textContent = 'Answer on its page';
  top.appendChild(link);
  box.appendChild(top);
  var ol = el('ol', 'build-wait-steps');
  ol.setAttribute('aria-label', 'How far it is');
  STAGES.forEach(function (name, i) {
    var n = i + 1;
    var li = el('li');
    li.appendChild(el('span', null, name));
    if (finished || n < stage) li.className = 'done';
    else if (n === stage && stopped) { li.className = 'broke'; li.textContent = '';
      li.appendChild(el('span', null, name + ', stopped here')); }
    else if (n === stage) { li.className = 'now'; li.setAttribute('aria-current', 'step'); }
    ol.appendChild(li);
  });
  box.appendChild(ol);
  var line = asking ? String(rec.asking || detail || 'It is waiting for you.') : detail;
  if (!line && !finished) line = status === 'starting' ? 'Getting its checkout ready' : 'Thinking about its next step';
  if (line) {
    var now = el('p', 'build-wait-now');
    now.appendChild(el('b', null, finished ? 'Said: ' : stopped ? 'Why: ' : asking ? 'It asks: ' : 'Now: '));
    now.appendChild(document.createTextNode(line));
    now.title = line;
    box.appendChild(now);
  }
}

/** Every line that started a run gets its block, and every block is drawn again. */
function sweep() {
  var chips = document.querySelectorAll('.tool[data-run]');
  for (var i = 0; i < chips.length; i++) {
    var chip = /** @type {HTMLElement} */ (chips[i]);
    var id = chip.getAttribute('data-run') || '';
    var box = /** @type {HTMLElement | null} */ (chip.nextElementSibling);
    if (!box || !box.classList.contains('build-wait') || box.getAttribute('data-for') !== id) {
      box = el('div', 'build-wait');
      box.setAttribute('data-for', id);
      box.setAttribute('role', 'status');
      chip.insertAdjacentElement('afterend', box);
    }
    draw(box, id, chip.getAttribute('data-run-tool') || '');
  }
}

var queued = false;
function soon() {
  if (queued) return;
  queued = true;
  requestAnimationFrame(function () { queued = false; sweep(); });
}

if (!document.getElementById('buildWaitStyle')) {
  var st = el('style');
  st.id = 'buildWaitStyle';
  st.textContent = STYLE;
  document.head.appendChild(st);
}
window.addEventListener('rouh:runs', soon);
/** Whether a node is, or holds, a line that started a run. @param {Node} n */
function holdsRun(n) {
  if (!(n instanceof HTMLElement)) return false;
  return n.matches('.tool[data-run]') || !!n.querySelector('.tool[data-run]');
}
// Its own blocks being drawn are never a reason to draw again: only a line that started a run,
// arriving (a turn, a chat opened, a reload) or being named (`data-run`).
new MutationObserver(function (list) {
  for (var i = 0; i < list.length; i++) {
    var m = list[i];
    if (m.type === 'attributes') { soon(); return; }
    for (var j = 0; j < m.addedNodes.length; j++) if (holdsRun(m.addedNodes[j])) { soon(); return; }
  }
}).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-run'] });
// The time it has taken moves on even when the run says nothing new.
setInterval(soon, 30000);
soon();
