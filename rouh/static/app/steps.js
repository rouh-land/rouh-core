/* What Rouh does on the way to an answer, on two levels: what it set out to do, and the calls it made for it.
 *
 * Petar, 30 December 2026: "After I press submit, I should see only two items ... that just changes, and doesn't
 * add a new line for each next thing." So while an answer is worked out the chat holds no line for a call: the
 * live strip over the message box says the plan and, under it, the one tool now running (`liveSay`, from `doing`
 * on the turn's `trace`, `doing_said` in rouh/turntrace.py). Once the answer's words are there, one closed line on
 * top of it, "What I did on the way", holds every line of plan with its calls under it, a group of them closed;
 * a call opens its own full-screen view (`callOpen`, `GET /api/chat/call`, rouh/call_detail.py).
 *
 * A call still has its place among the answer's words: an empty `.tool` (`toolChip` in app/transcript.js), which
 * the card it drew, its question and the run it started stand under (`cardInAnswer`, app/build_wait.js).
 */
import { $, el } from 'app/helpers.js';
import { CHATS } from 'app/chats.js';
import { clockAt, dollars, holdStill, took } from 'app/turnline.js';

/** One call, as its messages said it. @typedef {{ id: string, name: string, plain: string, input: any, done: boolean, ok: boolean,
 *  summary: string, results: any[], output: string | null, line: string, chip: HTMLElement }} Call */
/** @typedef {{ plan: string, calls: Call[], open: boolean }} Step */

/* The tools whose line says what was looked for or read, before what came of it. A web call's input arrives after
   it has started (`tool_update`); one that `loads` is Rouh loading a tool before it uses it (rouh/toolsearch.py). */
var WEB_TOOLS = {
  web_search: { key: 'query' },
  web_fetch: { key: 'url' },
  // The same address again, when web_fetch could not get the page: opened
  // in a headless browser by Rouh itself (rouh/fetchfallback.py). Its line
  // is under the failed fetch's, with the page it read or both reasons.
  browser_fetch: { key: 'url' },
  // A link to Rouh itself, read inside Rouh as the person and never through
  // the web (rouh/rouhlinks.py): asked for by the model, or put in place of a
  // web_fetch of one (rouh/fetchfallback.py).
  read_rouh_link: { key: 'url' },
  // Rouh loading a tool before it uses one (rouh/toolsearch.py): every tool
  // is declared and none is loaded until a search asks for it by name. The
  // line says what was loaded; the pattern it asked with is inside.
  tool_search_tool_regex: { key: 'pattern', loads: true },
  tool_search_tool_bm25: { key: 'query', loads: true },
  find_tools: { key: 'query', loads: true },
  // OpenAI's own search, on a turn Luna answers (`rouh/luna.py`).
  tool_search: { key: 'query', loads: true }
};

var COMMAND_TOOLS = { run_command: 'command', Bash: 'command' };

// What a call was sent. Rouh sends it as JSON text cut at 400 characters
// (brain.py `_shallow`), so it is read back into an object where it still
// parses and kept as the text it is where the cut left it unfinished. It
// used to go through JSON.stringify as it came, which drew the text of the
// text: every quote escaped, all of it on one line. Nothing at all is null.
function toolInput(input) {
  if (input == null || input === '') return null;
  if (typeof input !== 'string') return input;
  try { return JSON.parse(input); } catch (e) { return input; }
}

// What a web tool was asked for: the query, or the address.
function toolAsked(rec) {
  var web = WEB_TOOLS[rec.name], input = toolInput(rec.input);
  return web && input && typeof input === 'object' ? String(input[web.key] || '') : '';
}

function toolLine(rec) {
  var web = WEB_TOOLS[rec.name];
  if (web && web.loads) return rec.done ? (rec.summary || 'done') : 'loading';
  var asked = toolAsked(rec);
  var said = rec.name === 'web_search' && asked ? '“' + asked + '”' : asked;
  if (!rec.done) return said || 'running';
  var summary = rec.summary || (rec.ok ? 'done' : 'failed');
  return said ? said + ' · ' + summary : summary;
}

// The title a call that started a run gave it, read out of its answer's words, which are JSON
// cut at 160 characters (`_summarise` in rouh/brain.py): "" when there is none, and the words up
// to the cut when the cut fell inside it.
function runTitle(summary) {
  var m = /"title":\s*"((?:[^"\\]|\\.)*)("|…?$)/.exec(String(summary || ''));
  if (!m) return '';
  var t = m[1].replace(/…$/, '');
  try { t = JSON.parse('"' + t.replace(/\\$/, '') + '"'); } catch (e) { /* kept as it came */ }
  return m[2] === '"' ? t : t + '…';
}

// One page a search found, or the page a fetch read: its title, and its
// address as a link that opens it. Only a web address is ever made a link.
function toolResult(r) {
  var li = el('li');
  var url = String(r.url || '');
  var link = /^https?:\/\//i.test(url);
  /** @type {any} */
  var a = el(link ? 'a' : 'span', 'tool-result');
  if (link) {
    a.href = url;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
  }
  a.appendChild(el('span', 'tool-rt', r.title || url || 'Untitled'));
  if (url) a.appendChild(el('span', 'tool-ru', url));
  li.appendChild(a);
  if (r.age) li.appendChild(el('span', 'tool-age', r.age));
  return li;
}

/** What a call's line says, and the run it started or gave more work to, if it did, for app/build_wait.js. @param {Call} rec */
function callSay(rec) {
  rec.line = toolLine(rec);
  var found = rec.done && rec.ok && rec.results && rec.results[0];
  var started = found && found.run;
  if (!started) return;
  // How the run stood when the chat was read, for one older than the page's own list of runs.
  if (found.record) /** @type {any} */ (rec.chip).__run = found.record;
  if (rec.chip.getAttribute('data-run') !== String(started)) {
    rec.chip.setAttribute('data-run', String(started));
    rec.chip.setAttribute('data-run-tool', rec.name || '');
  }
  var more = rec.name === 'one_say' || rec.name === 'reply_to_task';
  var named = more ? '' : runTitle(rec.summary);
  if (named) rec.chip.setAttribute('data-run-title', named);
  rec.line = more ? 'gave more work to the run below' : 'started the run below';
}

/* ---------- the closed line and what is in it ---------- */

/** @param {any} turn @returns {Step[]} */
function stepsOf(turn) { return turn.__steps || (turn.__steps = []); }

/** A call began, with the lines of plan said for it, if any. @param {any} turn @param {string[]} plans @param {Call} rec */
function stepsCalled(turn, plans, rec) {
  var steps = stepsOf(turn);
  (plans || []).forEach(function (line) { steps.push({ plan: line, calls: [], open: false }); });
  if (!steps.length) steps.push({ plan: '', calls: [], open: false });
  steps[steps.length - 1].calls.push(rec);
  stepsFit(turn);
}

/** Lines of plan that are over (`assistant_plan`): the ones no call brought with it yet. @param {any} turn @param {string[]} lines */
function stepsSaid(turn, lines) {
  var steps = stepsOf(turn);
  lines.forEach(function (line) {
    var had = steps.find(function (s) { return s.plan === line; }) || steps.find(function (s) { return samePlan(s.plan, line); });
    if (had) had.plan = line;
    else steps.push({ plan: line, calls: [], open: false });
  });
  stepsFit(turn);
}

/** Whether a line is one a call's bar in the timeline names, which has it shorter: no full stop, cut when long,
 *  "Let me" off (`turntrace._line`). @param {string} short @param {string} line */
function samePlan(short, line) {
  var a = short.toLowerCase().replace(/[\s.:;,!\u2026]+$/, '');
  return a.length > 5 && line.toLowerCase().indexOf(a) >= 0;
}

/** A line that turned out to be the answer itself, since nothing was written after its step: its calls stay, under
 *  the line before it. @param {any} turn @param {string[]} lines */
function stepsUnsaid(turn, lines) {
  var steps = stepsOf(turn);
  lines.forEach(function (line) {
    for (var i = steps.length - 1; i >= 0; i--) {
      if (steps[i].plan !== line) continue;
      var gone = steps.splice(i, 1)[0];
      if (!gone.calls.length) return;
      if (i) steps[i - 1].calls = steps[i - 1].calls.concat(gone.calls);
      else steps.unshift({ plan: '', calls: gone.calls, open: false });
      return;
    }
  });
  stepsFit(turn);
}

/** A stored row's steps (`steps` on a row of the transcript, rouh/memory_tool_lines.py), after those of the rows
 *  before it: calls before its first line of plan go on under the last one said. @param {any} turn
 *  @param {{plan: string, calls: string[]}[] | undefined} said @param {Call[]} recs the row's calls, as drawn */
function stepsRead(turn, said, recs) {
  var steps = stepsOf(turn);
  /** @type {Record<string, Call>} */
  var by = {};
  recs.forEach(function (r) { by[r.id] = r; });
  (said || []).forEach(function (s) {
    if (s.plan || !steps.length) steps.push({ plan: s.plan || '', calls: [], open: false });
    var into = steps[steps.length - 1];
    s.calls.forEach(function (id) { if (by[id]) { into.calls.push(by[id]); delete by[id]; } });
  });
  recs.forEach(function (r) {
    if (!by[r.id]) return;
    if (!steps.length) steps.push({ plan: '', calls: [], open: false });
    steps[steps.length - 1].calls.push(r);
  });
  stepsFit(turn);
}

/** A call taken out of the closed line it was read back in, since it is still the running answer's.
 *  @param {HTMLElement} chip */
function stepsTaken(chip) {
  var turn = chip.closest('.turn');
  if (turn) {
    stepsOf(turn).forEach(function (s) { s.calls = s.calls.filter(function (c) { return c.chip !== chip; }); });
    stepsFit(turn);
  }
  chip.remove();
}

/** The closed line, there once the answer has words or its turn is over, and never before: while Rouh works the
 *  strip over the box says it. @param {any} turn */
function stepsFit(turn) {
  var words = [].some.call(turn.children, function (/** @type {any} */ c) {
    return c.classList.contains('turn-body') && !c.classList.contains('dots') && !c.hidden;
  });
  var hide = !!turn.__working && !words;
  // Its row of buttons is for words, and there are none yet.
  turn.classList.toggle('at-work', hide);
  var steps = stepsOf(turn).filter(function (s) { return s.plan || s.calls.length; });
  var fold = /** @type {any} */ (turn.querySelector(':scope > .did'));
  if (!steps.length) { if (fold) fold.remove(); return; }
  if (!fold) fold = stepsFold(turn);
  if (fold.hidden !== hide) fold.hidden = hide;
  if (fold.classList.contains('open')) stepsDraw(turn);
}

/** The turn being answered has ended, however it did: whatever it did can be opened now. */
function stepsOver() {
  var host = $('transcript');
  if (!host) return;
  [].forEach.call(host.querySelectorAll('.turn.assistant'), function (/** @type {any} */ t) {
    if (!t.__working) return;
    t.__working = false;
    // Stopped in the middle of one: nothing runs any more, and it says so, as it does read back.
    stepsOf(t).forEach(function (s) {
      s.calls.forEach(function (c) {
        if (c.done) return;
        c.done = true; c.ok = false; c.summary = 'did not finish';
        callSay(c);
      });
    });
    stepsFit(t);
  });
}

/** @param {any} turn */
function stepsFold(turn) {
  var fold = el('div', 'did');
  var btn = /** @type {HTMLButtonElement} */ (el('button', 'did-btn', 'What I did on the way'));
  btn.type = 'button';
  btn.setAttribute('aria-expanded', 'false');
  var list = el('ol', 'did-list');
  list.hidden = true;
  btn.addEventListener('click', function () {
    foldPress(btn, list, function () {
      fold.classList.toggle('open', !list.hidden);
      if (!list.hidden) stepsDraw(turn);
    });
  });
  fold.appendChild(btn);
  fold.appendChild(list);
  // Under the line of how the reply was made, over everything the answer says.
  var line = turn.querySelector(':scope > .tline');
  var who = turn.querySelector(':scope > .turn-who');
  var after = line || who;
  turn.insertBefore(fold, after ? after.nextSibling : turn.firstChild);
  return fold;
}

/** Open or close a list, what was pressed staying where it was on the screen.
 *  @param {HTMLElement} btn @param {HTMLElement} list @param {() => void} then */
function foldPress(btn, list, then) {
  var scroller = $('transcript'), was = btn.getBoundingClientRect().top;
  list.hidden = !list.hidden;
  btn.setAttribute('aria-expanded', String(!list.hidden));
  then();
  if (scroller && scroller.contains(btn)) holdStill(scroller, btn, was);
}

/** Every step, drawn when the line is opened, and again when something in it changes. @param {any} turn */
function stepsDraw(turn) {
  var list = turn.querySelector(':scope > .did > .did-list');
  if (!list) return;
  var on = /** @type {any} */ (document.activeElement);
  var key = on && list.contains(on) ? on.getAttribute('data-k') : null;
  list.textContent = '';
  var lanes = stepsLanes(turn);
  stepsOf(turn).forEach(function (step, n) {
    if (!step.plan && !step.calls.length) return;
    var li = el('li', 'did-step');
    if (step.plan) li.appendChild(el('div', 'did-plan', step.plan));
    if (step.calls.length === 1) {
      li.appendChild(callRow(turn, step, step.calls[0], lanes));
    } else if (step.calls.length) {
      var btn = /** @type {HTMLButtonElement} */ (el('button', 'did-group'));
      btn.type = 'button';
      btn.setAttribute('data-k', 'g' + n);
      btn.setAttribute('aria-expanded', String(step.open));
      var bad = step.calls.filter(function (c) { return c.done && !c.ok; }).length;
      btn.appendChild(el('span', 'did-n', step.calls.length + ' tool calls' + (bad ? ', ' + bad + ' failed' : '')));
      btn.appendChild(el('span', 'did-which', whichCalls(step.calls)));
      var rows = el('div', 'did-calls');
      var fill = function () {
        if (!rows.firstChild) step.calls.forEach(function (c) { rows.appendChild(callRow(turn, step, c, lanes)); });
      };
      rows.hidden = !step.open;
      if (step.open) fill();
      btn.addEventListener('click', function () {
        foldPress(btn, rows, function () { step.open = !rows.hidden; if (step.open) fill(); });
      });
      li.appendChild(btn);
      li.appendChild(rows);
    }
    list.appendChild(li);
  });
  if (key) {
    var again = /** @type {HTMLElement | null} */ (list.querySelector('[data-k="' + CSS.escape(key) + '"]'));
    if (again) again.focus({ preventScroll: true });
  }
}

/** What the calls of a group did, each once with how often it ran. @param {Call[]} calls */
function whichCalls(calls) {
  /** @type {Map<string, number>} */
  var n = new Map();
  calls.forEach(function (c) { n.set(c.plain, (n.get(c.plain) || 0) + 1); });
  return Array.from(n).map(function (x) { return x[1] > 1 ? x[0] + ' \u00d7' + x[1] : x[0]; }).join(', ');
}

/** The calls' bars in the turn's timeline, by call, for when each ran and for how long. @param {any} turn */
function stepsLanes(turn) {
  /** @type {Record<string, any>} */
  var by = {};
  var host = $('transcript'), root = turn.getAttribute('data-root');
  var from = [turn];
  if (root && host) from = from.concat([].slice.call(host.querySelectorAll('.turn.assistant[data-root="' + Number(root) + '"]')));
  from.forEach(function (t) {
    (t.__lanes || []).forEach(function (/** @type {any} */ l) { if (String(l.id).indexOf('tool-') === 0) by[String(l.id).slice(5)] = l; });
  });
  return by;
}

/** One call, as a line that opens its own view. @param {any} turn @param {Step} step @param {Call} rec @param {Record<string, any>} lanes */
function callRow(turn, step, rec, lanes) {
  var btn = /** @type {HTMLButtonElement} */ (el('button', 'did-call'));
  btn.type = 'button';
  btn.setAttribute('data-k', 'c' + rec.id);
  // Only one that failed, or still runs, is marked: most work, and a mark on each says nothing.
  var mark = el('span', 'did-mark' + (!rec.done ? ' on' : rec.ok ? '' : ' bad'));
  if (!rec.done || !rec.ok) {
    mark.setAttribute('role', 'img');
    mark.setAttribute('aria-label', rec.done ? 'Failed' : 'Running');
  }
  btn.appendChild(mark);
  btn.appendChild(el('span', 'did-name', rec.plain));
  // Data cut off in the middle tells a reader nothing; its own view has all of it.
  btn.appendChild(el('span', 'did-sum', /^\s*[{[]/.test(rec.line) ? '' : rec.line));
  var lane = lanes[rec.id];
  if (lane && lane.end_ms != null) btn.appendChild(el('span', 'did-time', took(lane.end_ms - lane.start_ms)));
  btn.addEventListener('click', function () { callOpen(rec, step.plan, lane, btn); });
  return btn;
}

/* ---------- one call, whole ---------- */

/** Everything recorded of one call, over the whole screen: what it was for, how long it took, what it cost, what it
 *  was given, what came back, and the thinking before it. What this page already holds is there at once, and the
 *  rest as soon as it is read. @param {Call} rec @param {string} plan @param {any} lane @param {HTMLElement} from */
function callOpen(rec, plan, lane, from) {
  var dlg = /** @type {any} */ ($('callView'));
  if (!dlg) {
    dlg = el('dialog', 'call-view');
    dlg.id = 'callView';
    dlg.setAttribute('aria-labelledby', 'callViewHead');
    dlg.addEventListener('close', function () {
      var back = dlg.__from && dlg.__from.isConnected ? dlg.__from
        : dlg.__key && document.querySelector('.did [data-k="' + CSS.escape(dlg.__key) + '"]');
      if (back) back.focus({ preventScroll: true });
      dlg.__for = '';
    });
    document.body.appendChild(dlg);
  }
  dlg.__from = from;
  dlg.__key = from.getAttribute('data-k');
  dlg.__for = rec.id;
  var input = toolInput(rec.input);
  var command = COMMAND_TOOLS[rec.name];
  callDraw(dlg, rec, plan, {
    at: null, ms: lane && lane.end_ms != null ? lane.end_ms - lane.start_ms : null, reading: true,
    request: input == null ? '' : typeof input === 'string' ? input
      : command && input[command] ? String(input[command])
        : Object.keys(input).map(function (k) { return k + ': ' + (typeof input[k] === 'string' ? input[k] : JSON.stringify(input[k])); }).join('\n'),
    response: rec.output != null ? rec.output : rec.summary, done: rec.done, ok: rec.ok, whole: false
  });
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
  fetch('/api/chat/call?chat=' + encodeURIComponent(CHATS.active || '') + '&call=' + encodeURIComponent(rec.id),
    { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; })
    .then(function (got) {
      if (!dlg.open || dlg.__for !== rec.id) return;
      callDraw(dlg, rec, plan, got || Object.assign({}, dlg.__got, { reading: false }));
    });
}

/** What a call cost, from what was recorded and nothing else. @param {any} got */
function costSaid(got) {
  if (got.cost != null) return dollars(got.cost);
  if (!got.request_cost) return 'No price was recorded for this call.';
  var n = got.request_cost.others;
  return dollars(got.request_cost.cost) + ' for Rouh to decide on this' + (n ? ' and ' + n + ' other ' + (n === 1 ? 'call' : 'calls') : '');
}

/** @param {any} dlg @param {Call} rec @param {string} plan @param {any} got */
function callDraw(dlg, rec, plan, got) {
  dlg.__got = got;
  var focus = dlg.contains(document.activeElement);
  dlg.textContent = '';
  var top = el('header', 'call-top');
  var h = el('h2', '', rec.plain);
  h.id = 'callViewHead';
  top.appendChild(h);
  var x = /** @type {HTMLButtonElement} */ (el('button', 'ctl small', 'Close'));
  x.type = 'button';
  x.id = 'callViewClose';
  x.addEventListener('click', function () { dlg.close(); });
  top.appendChild(x);
  dlg.appendChild(top);
  var body = el('div', 'call-body');
  if (plan) body.appendChild(el('p', 'call-why', plan));
  if (!got.done) body.appendChild(el('p', rec.done ? 'call-out' : 'call-note', rec.done ? 'It did not finish.' : 'It is still running.'));
  else if (!got.ok) body.appendChild(el('p', 'call-out', 'It failed.'));
  /** @param {string} name @param {string} words @param {string} [note] @param {HTMLElement} [first] */
  var part = function (name, words, note, first) {
    var sec = el('section', 'call-part');
    sec.appendChild(el('h3', '', name));
    if (first) sec.appendChild(first);
    if (words) {
      var pre = el('pre', '', words);
      pre.tabIndex = 0;
      pre.setAttribute('role', 'region');
      pre.setAttribute('aria-label', name);
      sec.appendChild(pre);
    }
    if (note) sec.appendChild(el('p', 'call-note', note));
    body.appendChild(sec);
  };
  part('Request', got.request, got.request ? '' : 'It was given nothing.');
  var pages = rec.results.filter(function (r) { return r && r.url; });
  /** @type {HTMLElement | undefined} */
  var links;
  if (pages.length) {
    links = el('ul', 'call-pages');
    pages.forEach(function (r) { /** @type {HTMLElement} */ (links).appendChild(toolResult(r)); });
  }
  part('Response', got.response, !got.done && !rec.done ? 'Nothing has come back yet.'
    : !got.response && !links ? 'It gave nothing back.'
      : got.cut ? 'The rest is too long to show here.'
        : got.whole || got.reading || links ? '' : 'Only the beginning was kept.', links);
  if (got.thinking || got.thought) {
    var others = got.request_cost ? got.request_cost.others : 0;
    var sec = el('section', 'call-part');
    sec.appendChild(el('h3', '', 'Thinking'));
    if (got.thinking) sec.appendChild(el('p', 'call-thinking', got.thinking));
    var note = got.thinking ? (others ? 'Before this and ' + others + ' other ' + (others === 1 ? 'call.' : 'calls.') : '')
      : 'Rouh thought before this, but the words were not kept.';
    if (note) sec.appendChild(el('p', 'call-note', note));
    body.appendChild(sec);
  }
  // What it asked and what came back first; how long, how much and the tool's own name after.
  var facts = el('dl', 'call-facts');
  /** @param {string} k @param {string} v */
  var fact = function (k, v) { facts.appendChild(el('dt', '', k)); facts.appendChild(el('dd', '', v)); };
  var when = got.at ? 'started ' + clockAt(got.at).replace(/\.\d+$/, '') : '';
  var long = got.ms != null ? took(got.ms) : '';
  fact('Time', [long, when].filter(Boolean).join(', ') || (got.reading ? '\u2026' : 'Not recorded'));
  fact('Cost', got.reading ? '\u2026' : costSaid(got));
  if (rec.name) fact('Tool', rec.name);
  body.appendChild(facts);
  dlg.appendChild(body);
  if (focus || !dlg.open) setTimeout(function () { if (dlg.open) x.focus({ preventScroll: true }); }, 0);
}

/* ---------- while it works: two lines, each changing in its place ---------- */

/** How long a tool's words stay at least, so a quick one can be read and a burst does not flicker. */
var LEAST_MS = 450;
var LIVE = { want: { plan: '', tool: '' }, at: 0, timer: 0, asked: 0 };

/** What Rouh is doing now, for the strip over the box. @param {{plan?: string, tool?: string, more?: number}} doing */
function liveSay(doing) {
  LIVE.want = { plan: doing.plan || '',
    tool: doing.tool ? doing.tool + (doing.more ? ', and ' + doing.more + ' more' : '') : '' };
  if (LIVE.timer) return;
  var left = LEAST_MS - (Date.now() - LIVE.at);
  if (left > 0 && !$('liveLine').hidden) {
    LIVE.timer = window.setTimeout(function () { LIVE.timer = 0; livePaint(); }, left);
    return;
  }
  livePaint();
}

/** Nothing of the last turn is left for the next one. */
function liveClear() {
  if (LIVE.timer) clearTimeout(LIVE.timer);
  LIVE = { want: { plan: '', tool: '' }, at: 0, timer: 0, asked: 0 };
  livePaint();
}

/** How many questions of this answer wait for the person: nothing runs until they are answered, so the strip says
 *  that and stands still. @param {number} n */
function liveAsked(n) {
  LIVE.asked = n;
  livePaint();
}

function livePaint() {
  var line = $('liveLine');
  if (!line) return;
  /** @param {string} sel @param {string} words */
  var put = function (sel, words) {
    var n = line.querySelector(sel);
    if (!n || n.textContent === words) return;
    n.textContent = words;
    LIVE.at = Date.now();
  };
  put('.live-line-said', LIVE.want.plan || 'Sending');
  var tool = LIVE.asked ? 'Waiting for your answer' : LIVE.want.tool;
  put('.live-line-tool-said', tool);
  line.classList.toggle('has-tool', !!tool);
  line.classList.toggle('waits', !!LIVE.asked);
}

export { callSay, liveAsked, liveClear, liveSay, stepsCalled, stepsFit, stepsOver, stepsRead, stepsSaid, stepsTaken, stepsUnsaid };
