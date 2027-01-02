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
 *
 * Petar, 2 January 2027, of a chat whose two runs he could not find in it: "I should be seeing the code
 * runs in the chat." A call that gives a run that exists more work (`one_say`, `reply_to_task`) names it the
 * same way, whichever chat started it. The card is whole once, at the last message that gave the run work, and
 * one line with its name, how it stands and its page at each message before that (`sweep`).
 */
import { el, expectedWords } from 'app/helpers.js';
import { taskRecs, runStopped } from 'app/tasks.js';

var STYLE = [
  '.tools > .build-wait { flex: 1 1 100%; max-width: 520px; display: grid; gap: 8px; padding: 10px 12px;',
  '  background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius-s, 6px); font-size: 12.5px; }',
  '.build-wait-top { display: flex; gap: 4px 12px; align-items: center; }',
  '.build-wait-head { flex: 1 1 auto; min-width: 0; margin: 0; line-height: 1.4; overflow-wrap: anywhere; }',
  '.build-wait-title { font-weight: 650; font-size: 13.5px; color: var(--text); }',
  '.build-wait-dot { color: var(--dim); }',
  '.build-wait-when { white-space: nowrap; }',
  '.build-wait-state { font-weight: 650; font-size: 13.5px; color: var(--text); }',
  '.build-wait-head .build-wait-title + .build-wait-dot + .build-wait-state { font-size: 12.5px; }',
  '.build-wait-time, .build-wait-expected { color: var(--dim); }',
  '.build-wait-expected { white-space: nowrap; }',
  '.build-wait-top a { flex: none; margin-left: auto; min-height: 44px; white-space: nowrap; display: inline-flex; align-items: center;',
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
  '.tools > .build-wait.brief { padding-top: 3px; padding-bottom: 3px; }',
  '.build-wait.meant .build-wait-state { color: var(--text); }',
  '.build-wait.meant .build-wait-steps li.broke { color: var(--text); }',
  '.build-wait.meant .build-wait-steps li.broke::before { background: var(--dim); }',
  '.build-wait-again { justify-self: start; min-height: 44px; }',
  '.build-wait-now { margin: 0; color: var(--dim); display: -webkit-box; -webkit-box-orient: vertical;',
  '  -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; overflow-wrap: anywhere; }',
  '.build-wait.finished .build-wait-now { -webkit-line-clamp: 3; line-clamp: 3; }',
  '.build-wait.stopped .build-wait-now { -webkit-line-clamp: 4; line-clamp: 4; }',
  '.build-wait.asking .build-wait-now { -webkit-line-clamp: 4; line-clamp: 4; color: var(--text); }',
  '.build-wait-now b { color: var(--text); font-weight: 600; }',
  '.build-wait-said { margin: 0; color: var(--text); font-weight: 600; overflow-wrap: anywhere; }',
  '@media (prefers-reduced-motion: no-preference) {',
  '  .build-wait:not(.asking) .build-wait-steps li.now::before { animation: buildWaitBreathe 1.6s ease-in-out infinite; }',
  '  @keyframes buildWaitBreathe { 50% { opacity: .45; } }',
  '}'
].join('\n');

var STAGES = ['Reading', 'Changing', 'Testing', 'Going live'];

/** Which stage a step's words show: 0 when they show none. Most of a run's steps are commands
 * ("Running python3 - <<'EOF' ...", `worklabel.describe_step`), so a command is read for what it
 * does too: Petar, 13 December 2026, a run "Building 18 min" lit none of the four stages because
 * its latest step was a Python edit run as a command. @param {string} said @param {string} status */
function stageOf(said, status) {
  if (status === 'saving') return 4;
  var s = String(said || '');
  if (/land\.sh|git (commit|push)|\bdeploy|landing/i.test(s)) return 4;
  if (/playwright|browser|e2e\.sh|rouh-trial|test world|screenshot|shoot\.mjs|record\.py|selfcheck|\btest|pytest|curl[^\n]*127\.0\.0\.1|\bnode\b[^\n]*check/i.test(s)) return 3;
  if (/^(Editing|Writing|Creating|Making|Changing)\b/i.test(s)) return 2;
  if (/^Running\b/i.test(s) && /\bsed -i\b|apply_patch|\.write\(|open\([^)]*['"][wa]['"]|\bold\s*=|\.replace\(|\bcat\s*>|\btee\b|\bgit (add|mv|rm)\b|\bmv\b|\bcp\b/.test(s)) return 2;
  if (/^(Reading|Searching|Looking|Listing|Finding|Thinking|Using)\b/i.test(s)) return 1;
  if (/^Running\b/i.test(s) && /\b(grep|rg|cat|head|tail|ls|find|wc|sed -n|git (log|show|diff|status|grep))\b/.test(s)) return 1;
  return 0;
}

/** The furthest stage each run was seen at, kept in this browser too, so a reload, or the chat
 * opened again later, does not put a run that was testing back to nothing because its latest step
 * is a plain command. Only a run's id and a number from 1 to 4.
 * @type {Record<string, number>} */
var reached = Object.create(null);
var KEPT = 'rouh.buildStages';
try {
  var kept = JSON.parse(localStorage.getItem(KEPT) || '{}');
  if (kept && typeof kept === 'object') {
    Object.keys(kept).forEach(function (k) {
      var n = Number(kept[k]);
      if (n >= 1 && n <= 4) reached[k] = n;
    });
  }
} catch (err) { /* private window: this page only */ }

/** @param {string} id @param {number} stage */
function keep(id, stage) {
  if (!(stage > 0) || (reached[id] || 0) >= stage) return;
  reached[id] = stage;
  try {
    var ids = Object.keys(reached);
    // The newest sixty runs are plenty: a run's card is drawn only while its chat is open.
    if (ids.length > 60) ids.slice(0, ids.length - 60).forEach(function (k) { delete reached[k]; });
    localStorage.setItem(KEPT, JSON.stringify(reached));
  } catch (err) { /* nothing kept: this page still has it */ }
}

/** How far a run that is still going has got, the same as its card under the chat's line says:
 * {n: 1 to 4, name: "Changing"}, or null for a run that is not going or not known. The Control room
 * shows it on the run's slot (`app/controlslots.js`): Petar, 13 December 2026, "it doesn't show
 * progress in the widget nor in the control room". @param {string} id */
export function runStage(id) {
  var rec = taskRecs[id];
  if (!rec) return null;
  var status = String(rec.status || '');
  if (['queued', 'starting', 'running', 'saving', 'waiting'].indexOf(status) < 0) return null;
  if (status === 'queued' || status === 'starting') return null;
  var n = Math.max(reached[id] || 0, stageOf(String(rec.detail || ''), status));
  if (!n) n = 1;
  keep(id, n);
  return { n: n, name: STAGES[n - 1] };
}

/** Whether a run is over and went well, as its card under the chat's line calls it "Finished": done,
 * finished its turn (a run of the one program at its prompt, `idle`) or cleaned up at its time limit,
 * and, for a run that changes Rouh, only when some of its work reached its target. The Active list
 * (`app/controlslots.js`) colours a chat's or a run's line green by this same answer, so the two never
 * disagree: Petar, 13 December 2026, "It is completed and green in the chat, but not so in the active
 * area" - the list counted only `done`, and a run of the one program ends `idle`.
 * @param {any} rec @param {string} [tool] */
export function runFinished(rec, tool) {
  if (!rec) return false;
  var status = String(rec.status || '');
  if (status !== 'done' && status !== 'idle' && status !== 'reaped') return false;
  return !(savedNothing(rec) && (tool === 'improve_myself' || rec.kind === 'mutation'));
}

/** Whether a run that is over left nothing behind: none of its work reached its target, and its last
 * turn never ended well (`succeeded_at`, `runs.task_row`). A run that reported and did its work
 * somewhere else - the workspace, the phone app's repository - and landed it itself has nothing new
 * in its checkout, so `landed` is false; it finished all the same. Run 3f13affa, 16 December 2026:
 * archived ten minutes after its report, its card said "Stopped after 39 min ... Nothing was
 * changed" with its build 28 in TestFlight, and Petar asked "why does the run seem stopped?".
 * @param {any} rec */
function savedNothing(rec) {
  return rec.landed === false && !rec.succeeded_at;
}

/** What a run's card says it is, worked out once, here, for the card under the chat's line and for
 * the Active list's row (`app/controlslots.js`), so the two can never say different things. Petar,
 * 15 December 2026, of a run its card called "Stopped after 13 min" in red, ended for holding too
 * much memory, while its row in Active sat grey and quiet: "Can you make sure those are in sync?"
 * - `how`: "finished" (over and it went well, `runFinished`), "stopped" (over any other way: failed,
 *   died, stopped, at its prompt with nothing it changed kept), "asking" (waiting for him), or
 *   "going" (queued, starting, working, going live);
 * - `stage`: the furthest of the four stages it reached, 0 to 4; for a stopped run, where it stopped;
 * - `meant`: stopped because somebody asked for it, so it is no fault: said plainly, never in red,
 *   and it asks nothing of him (2 January 2027, a job he had stopped showed Finished, all green);
 * - `unchanged`: over, and none of its work reached its target.
 * null for a run this page has no record of. @param {string} id @param {string} [tool] */
export function runCard(id, tool) { return cardOf(id, taskRecs[id], tool); }

/** @param {string} id @param {any} rec @param {string} [tool] */
function cardOf(id, rec, tool) {
  if (!rec) return null;
  var status = String(rec.status || 'starting');
  var over = status === 'done' || status === 'idle' || status === 'reaped';
  var finished = runFinished(rec, tool);
  var asking = status === 'waiting';
  // Over, and none of its work reached its target (`landed`, the program's word, `runs.task_row`).
  // A run that changes Rouh is then stopped, whatever its exit said: run 3fd049d1 (5 December 2026)
  // ended 90 seconds in, saved nothing, and this card said "Finished" with all four stages ticked.
  // Any status that is not going, finished or asking is stopped: "killed" read as "Working" here
  // until 15 December 2026, because only failed and lost were named.
  var stopped = !finished && !asking && runStopped(rec);
  var unchanged = (over || stopped) && savedNothing(rec);
  // Only a run that is going says its stage in its latest line. Once it is over that line is its
  // report or why it stopped, whose words ("nothing of it should be deployed") are no stage.
  var stage = Math.max(reached[id] || 0, over || stopped ? 0 : stageOf(String(rec.detail || ''), status));
  // A run that is working has at least begun reading: its card never says it is going with none
  // of its four stages lit.
  if (!stage && (status === 'running' || status === 'waiting')) stage = 1;
  keep(id, stage);
  // Nothing it did was kept, so no stage past reading was done, whatever its last line said.
  if (unchanged) stage = 1;
  return { how: finished ? 'finished' : stopped ? 'stopped' : asking ? 'asking' : 'going',
           stage: stage, name: STAGES[stage - 1] || '', unchanged: unchanged, meant: stopped && status === 'killed', status: status };
}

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

/** The words a head starts with: the run's title, then its state and how long, and for a build
 * still going how long it is expected to take. Each part may be "".
 * @param {string} title @param {string} state @param {string} time @param {string} [expected] */
function head(title, state, time, expected) {
  var p = el('p', 'build-wait-head');
  if (title) p.appendChild(el('span', 'build-wait-title', title));
  if (title && (state || time)) p.appendChild(el('span', 'build-wait-dot', ' \u00b7 '));
  // The state and its time stay on one line together; only the title wraps.
  if (!state && !time) return p;
  var tail = el('span', 'build-wait-when');
  if (state) tail.appendChild(el('span', 'build-wait-state', state));
  if (state && time) tail.appendChild(document.createTextNode(' '));
  if (time) tail.appendChild(el('span', 'build-wait-time', time));
  p.appendChild(tail);
  if (expected) {
    p.appendChild(el('span', 'build-wait-dot', ' \u00b7 '));
    p.appendChild(el('span', 'build-wait-expected', expected));
  }
  return p;
}

/** Runs older than the page's own list, as they stood when their chat was read (`runs.records`).
 * @type {Record<string, any>} */
var past = Object.create(null);

/** @param {HTMLElement} box @param {string} id @param {string} tool @param {string} named
 *  @param {boolean} brief a message before the last that gave the run work: one line */
function draw(box, id, tool, named, brief) {
  var rec = taskRecs[id] || past[id];
  box.textContent = '';
  var top = el('div', 'build-wait-top');
  var title = String((rec && rec.title) || named || '').trim();
  var link = /** @type {HTMLAnchorElement} */ (el('a', null, 'Watch it live'));
  link.href = '/run/' + encodeURIComponent(id);
  if (!rec) {
    box.className = 'build-wait';
    var said = head(title, '', '');
    if (title) said.appendChild(el('span', 'build-wait-dot', ' \u00b7 '));
    said.appendChild(el('span', 'build-wait-time', 'This page has no record of this run.'));
    top.appendChild(said);
    link.textContent = 'See it on its page';
    top.appendChild(link);
    box.appendChild(top);
    return;
  }
  var card = /** @type {NonNullable<ReturnType<typeof runCard>>} */ (cardOf(id, rec, tool));
  var status = card.status;
  var detail = String(rec.detail || '');
  var finished = card.how === 'finished';
  var stopped = card.how === 'stopped';
  var unchanged = card.unchanged;
  var asking = card.how === 'asking';
  var stage = card.stage;
  var word = finished ? 'Finished' : stopped ? 'Stopped' : asking ? 'Waiting for you'
    : status === 'saving' ? 'Going live'
    : status === 'queued' || (status === 'starting' && /^Queued/.test(detail)) ? 'Waiting its turn'
    : status === 'starting' ? 'Starting'
    : (tool === 'improve_myself' || rec.kind === 'mutation' ? 'Building' : 'Working');
  var start = when(rec.created_at) || rec.at || Date.now();
  // A finished run took as long as its last good turn, not until it was put away: 3f13affa
  // reported at 01:14 and was archived at 01:24.
  var end = finished ? (when(rec.succeeded_at) || when(rec.finished_at) || when(rec.updated_at) || Date.now())
    : stopped ? (when(rec.finished_at) || when(rec.updated_at) || Date.now()) : Date.now();
  box.className = 'build-wait' + (finished ? ' finished' : stopped ? (card.meant ? ' stopped meant' : ' stopped') : asking ? ' asking' : '');
  if (brief) {
    box.className += ' brief';
    link.textContent = 'See the run';
    // Named as an addition, so one run given more work three times does not read as three runs.
    top.appendChild(head((tool === 'one_say' || tool === 'reply_to_task') && title ? 'Added to ' + title : title, word, ''));
    top.appendChild(link);
    box.appendChild(top);
    return;
  }
  // A build still going says how long it is expected to take (task 232, problem S6).
  var expected = (finished || stopped || asking) ? '' : expectedWords(Number(rec.expected_min) || 0, (end - start) / 60000);
  top.appendChild(head(title, word, ((finished || stopped) ? 'after ' : '') + took(end - start), expected));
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
    if (unchanged ? n < stage || (finished && n === stage) : finished || n < stage) li.className = 'done';
    else if (n === stage && stopped) { li.className = 'broke'; li.textContent = '';
      // The head has already said it was stopped; a job stopped on purpose says it once to the eye.
      li.appendChild(el('span', null, card.meant ? name : name + ', stopped here'));
      if (card.meant) li.appendChild(el('span', 'sr-only', ', stopped here')); }
    else if (n === stage) { li.className = 'now'; li.setAttribute('aria-current', 'step'); }
    ol.appendChild(li);
  });
  // Stopped with no stage known, four grey stages would say that it did nothing.
  if (stage || !stopped) box.appendChild(ol);
  // `asking` is a yes or no on a run's record (`runs.task_row`), and the question is its line: the
  // card said "It asks: true" for every waiting run before 13 December 2026.
  var asked = typeof rec.asking === 'string' ? rec.asking : '';
  var line = asking ? String(asked || detail || 'It is waiting for you.') : detail;
  if (unchanged && stopped) {
    // Why, in its own words, and never its last command, which is not a reason.
    line = String(rec.ended_why || '').trim();
    line = (line ? line.charAt(0).toUpperCase() + line.slice(1).replace(/\.?$/, '.')
      : card.meant ? 'It was stopped before it finished.' : 'It ended before it had saved any change.');
    // First for one stopped on purpose: the line is cut at two on a phone, and that is what they ask.
    line = card.meant ? 'Nothing was changed. ' + line : line + ' Nothing was changed.';
  }
  // A stopped run is not thinking: why it ended, or that nobody knows, and whether any of it was kept.
  var unsaid = !line && stopped;
  if (unsaid) {
    line = String(rec.ended_why || '').trim();
    line = line ? line.charAt(0).toUpperCase() + line.slice(1).replace(/\.?$/, '.') : card.meant ? 'It was stopped before it finished.' : 'It did not say why it stopped.';
    if (rec.landed) line += ' What it had saved before that is kept.';
    if (taskRecs[id] && !card.meant && !rec.restarted_as) line += ' Ask here to have it carried on.';
  }
  if (!line && !finished && !stopped) line = status === 'starting' ? 'Getting its checkout ready' : 'Thinking about its next step';
  // An ended or waiting run's report opens with its headline and its mark, as Rouh sends it to the
  // phone (`job_phone.page_text`): "✅ Done: <title>". Petar, 13 December 2026, of a card whose line
  // was only `**Needs you:** nothing.`: "The title and a missing and the emoji too".
  var mark = finished ? '\u2705 Done' : stopped ? '\u23f9\ufe0f Stopped' : asking ? '\u26a0\ufe0f Needs you' : '';
  line = plainLine(line, finished, !!mark);
  // Over its own last words; a line of ours under the card's first one needs no second headline.
  if (mark && !unsaid) {
    var said = el('p', 'build-wait-said', mark + ': ' + (title || 'this run'));
    box.appendChild(said);
  }
  if (line) {
    var now = el('p', 'build-wait-now');
    if (!mark) now.appendChild(el('b', null, 'Now: '));
    now.appendChild(document.createTextNode(line));
    now.title = line;
    box.appendChild(now);
  }
  // Never under one somebody stopped on purpose: it would ask them to take it back.
  if (unchanged && stopped && !card.meant && !rec.restarted_as && taskRecs[id]) box.appendChild(againButton(id, title || 'that run'));
}

/** A run's line in plain words: never Markdown's raw stars, ticks or hashes. A finished run's
 * "Needs you: nothing" is left out, because its headline says Done (`runs.said_of` does the same
 * on the server for every run that ends from now on; this is for the ones already kept).
 * @param {string} line @param {boolean} finished @param {boolean} marked */
function plainLine(line, finished, marked) {
  var out = String(line || '')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/^\s*(?:#{1,6}\s+|>\s*|[-*+]\s+)/, '')
    .replace(/\*\*|__|`/g, '')
    .replace(/(^|[^\w])[*_](?=\S)/g, '$1').replace(/(\S)[*_](?!\w)/g, '$1')
    .replace(/\s+/g, ' ').trim();
  if (finished && /^\W{0,4}needs you\W{0,4}:?\s*nothing\W*$/i.test(out)) return '';
  // A report's own part label ("Result:", "Why:") says nothing under the card's headline.
  if (marked) out = out.replace(/^(?:result|answer|why)\s*:\s*/i, '');
  return out.charAt(0).toUpperCase() + out.slice(1);
}

/** @type {Record<string, boolean>} the runs this page has already asked to start again */
var askedAgain = Object.create(null);

/** Start again: asked in this chat, as if typed, so Rouh starts the same work fresh.
 * @param {string} id @param {string} title */
function againButton(id, title) {
  var b = /** @type {HTMLButtonElement} */ (el('button', 'ctl small build-wait-again',
    askedAgain[id] ? 'Asked to start again' : 'Start again'));
  b.type = 'button';
  b.disabled = !!askedAgain[id];
  b.addEventListener('click', function () {
    var box = /** @type {HTMLTextAreaElement | null} */ (document.getElementById('input'));
    var form = /** @type {HTMLFormElement | null} */ (document.getElementById('composer'));
    if (!box || !form) return;
    box.value = 'Start "' + title + '" again from the beginning. It stopped before it finished and changed nothing.';
    box.dispatchEvent(new Event('input', { bubbles: true }));
    askedAgain[id] = true;
    b.disabled = true;
    b.textContent = 'Asked to start again';
    if (form.requestSubmit) form.requestSubmit(); else form.dispatchEvent(new Event('submit', { cancelable: true }));
  });
  return b;
}

/** Every line that gave a run work gets its block, and every block is drawn again: from the last line up, so
 * the first one met of a run is its whole card. An answer that gave one run work twice shows it once. */
function sweep() {
  var chips = document.querySelectorAll('.tool[data-run]');
  /** @type {Record<string, { turn: Element | null }>} the message below this one that gave each run work */
  var below = Object.create(null);
  var i, chip;
  for (i = 0; i < chips.length; i++) {
    chip = /** @type {any} */ (chips[i]);
    if (chip.__run) past[String(chip.getAttribute('data-run'))] = chip.__run;
  }
  for (i = chips.length - 1; i >= 0; i--) {
    chip = /** @type {HTMLElement} */ (chips[i]);
    var id = chip.getAttribute('data-run') || '';
    var box = /** @type {HTMLElement | null} */ (chip.nextElementSibling);
    if (box && (!box.classList.contains('build-wait') || box.getAttribute('data-for') !== id)) box = null;
    var turn = chip.closest('.turn'), after = below[id];
    if (after && turn && after.turn === turn) {
      if (box) box.remove();
      continue;
    }
    below[id] = { turn: turn };
    if (!box) {
      box = el('div', 'build-wait');
      box.setAttribute('data-for', id);
      chip.insertAdjacentElement('afterend', box);
    }
    // Only the whole card is read out as it moves on.
    if (after) box.removeAttribute('role'); else box.setAttribute('role', 'status');
    draw(box, id, chip.getAttribute('data-run-tool') || '', chip.getAttribute('data-run-title') || '', !!after);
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
