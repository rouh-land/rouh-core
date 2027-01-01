/* Rouh's page, Settings: Trusted contacts. The tree of tasks, quests and goals on a
 * person's page, each with a level, and under it what they did lately where they decide.
 *
 * Part of app/trusted_contacts.js until 1 January 2027, and run from there still: this
 * module runs just before it, after app/tasks.js, and at its top level only makes its own
 * variables. What it does to the page as the page loads is in `trustedTreeStart` and
 * `trustedStart` there.
 */
import 'app/tasks.js';
import { $, el } from 'app/helpers.js';
import { settingsSay, levelPick, levelPickSet } from 'app/runs.js';
import { TC, tcPerson } from 'app/trusted_contacts_shared.js';

/* The one tree on a contact's page (`task_access.page_tree`; Petar, 21 October 2026: "I
   expected one interface"): every task, step, quest and goal, each with one level - None,
   Read, Edit or Decide - in the control the Share panel has too (`levelPick`), reading and
   writing the one record (`rouh/task_access.py`). A level that comes from above shows dimmed,
   with what it comes from; a row's own level overrides it, and Clear takes that away again.
   Columns and projects are ticked to give everything in them to read, now and later. Every
   press is saved at once and changes only the rows it moves: nothing is drawn again, nothing
   folds and nothing jumps (B1). A task's rows under it are made the first time it opens. */
function tcDrawTree(p) {
  var d = TC.data || {};
  var tree = $('tcTree');
  tree.textContent = '';
  TC.levels = p.task_levels || {};
  TC.nodes = {};
  TC.parent = {};
  TC.rows = {};
  (d.tree || []).forEach(function (n) { tcIndex(n, ''); });
  (d.tree || []).forEach(function (n) { tree.appendChild(tcTreeRow(n)); });
  if (!(d.tree || []).length) tree.appendChild(el('li', 'tc-dim', 'There are no tasks on this machine.'));
  // What is given on its own shows: every row above it is opened.
  Object.keys(TC.levels).forEach(function (id) {
    var lv = TC.levels[id];
    if (lv.own || lv.from === 'started') tcReveal(TC.parent[id]);
  });
  (p.grants || []).forEach(function (id) { if (TC.nodes[id]) tcReveal(TC.parent[id]); });
  $('tcFind').value = '';
  var first = (p.name || 'them').split(' ')[0];
  $('tcTreeSaid').textContent = 'Read lets ' + first + ' open it. Edit lets them change it too, and talk to Rouh in it. ' +
    'Decide lets them decide there as you would, by email: Rouh sends them its decisions and does not ask you. ' +
    'Each includes the ones before it. A quest reaches its goals, and a task its steps; a row set on its own overrides what it gets from above. ' +
    'A ticked column or project gives everything in it to read, now and later. Never theirs, even where they decide:';
  var never = $('tcNever');
  never.textContent = '';
  (d.never || []).forEach(function (n) { never.appendChild(el('li', '', n.charAt(0).toUpperCase() + n.slice(1) + '.')); });
  $('tcTreeOff').textContent = first + ' is switched off, so nothing here counts until you trust them again.';
  $('tcTreeOff').hidden = !!p.trusted;
  tcTreeSync();
}

function tcIndex(n, parent) {
  TC.nodes[n.id] = n;
  TC.parent[n.id] = parent;
  (n.kids || []).forEach(function (k) { tcIndex(k, n.id); });
}

/* One row: a fold when it has rows under it, the tick, its number, kind and name, the notes
   under them, and for a task, step, quest or goal the level. */
function tcTreeRow(n) {
  var item = n.kind !== 'column' && n.kind !== 'project';
  var li = el('li', 'tc-node' + (item ? ' tc-item' : ' tc-folder'), null);
  li.dataset.id = n.id;
  var row = el('div', 'tc-line', null);
  var kids = (n.kids || []).length;
  var fold = el(kids ? 'button' : 'span', 'tc-fold', null);
  if (kids) {
    fold.setAttribute('type', 'button');
    fold.setAttribute('aria-expanded', 'false');
    fold.setAttribute('aria-label', 'Show what is in ' + n.title);
  }
  row.appendChild(fold);
  var tick = el('input', 'tc-tick', null);
  tick.type = 'checkbox';
  tick.setAttribute('aria-label', (item ? 'Let them read ' : 'Let them read everything in ') +
    (n.code ? (TC_KIND[n.kind] || '') + ' ' + n.code + ', ' : '') + n.title);
  row.appendChild(tick);
  var words = el('span', 'tc-words', null);
  var name = el('span', 'tc-name', null);
  if (n.code) name.appendChild(el('span', 'tc-code', n.code));
  if (n.kind === 'quest' || n.kind === 'goal') name.appendChild(el('span', 'tc-pick-kind ' + n.kind, TC_KIND[n.kind]));
  name.appendChild(document.createTextNode(n.title));
  words.appendChild(name);
  words.appendChild(el('span', 'tc-notes', null));
  row.appendChild(words);
  if (item) row.appendChild(levelPick({ decide: true, label: 'What they may do with ' + (n.code ? n.code + ' ' : '') + n.title }));
  li.appendChild(row);
  if (kids) {
    var under = el('ul', 'tc-kids', null);
    under.hidden = true;
    li.appendChild(under);
    // Everything starts closed, and opens when pressed or when something in it is held.
  }
  TC.rows[n.id] = li;
  return li;
}

/* A row opened or closed; what is under it is made the first time. */
function tcFold(li, open) {
  var under = li.querySelector(':scope > .tc-kids');
  if (!under) return;
  if (open && !under.dataset.made) {
    under.dataset.made = '1';
    var n = TC.nodes[li.dataset.id];
    (n.kids || []).forEach(function (k) { under.appendChild(tcTreeRow(k)); });
    tcTreeSync(under);
  }
  under.hidden = !open;
  var fold = li.querySelector(':scope > .tc-line > .tc-fold');
  if (fold) fold.setAttribute('aria-expanded', String(open));
}

/* Every row above this one opened, and this one, so what is under it shows. */
function tcReveal(id) {
  var line = [];
  for (var at = id; at; at = TC.parent[at]) line.unshift(at);
  line.forEach(function (one) { if (TC.rows[one]) tcFold(TC.rows[one], true); });
}

var TC_LEVEL = { view: 'Read', edit: 'Edit', decide: 'Decide' };

/* Whether a column or project above this row is ticked. */
function tcCoveredBy(id, grants) {
  for (var at = TC.parent[id]; at; at = TC.parent[at]) if (grants.indexOf(at) >= 0) return at;
  return '';
}

/* The rows made so far, or those inside `within`, drawn as the levels say now. */
function tcTreeSync(within) {
  var p = tcPerson(TC.open);
  if (!p) return;
  var grants = p.grants || [];
  var rows = within ? within.querySelectorAll('li.tc-node') : Object.keys(TC.rows).map(function (id) { return TC.rows[id]; });
  Array.prototype.forEach.call(rows, function (li) { tcRowDraw(li, p, grants); });
}

function tcRowDraw(li, p, grants) {
  var id = li.dataset.id;
  var n = TC.nodes[id];
  var row = li.querySelector(':scope > .tc-line');
  var tick = /** @type {HTMLInputElement} */ (row.querySelector('.tc-tick'));
  var notes = row.querySelector('.tc-notes');
  notes.textContent = '';
  var off = !p.trusted;
  if (n.kind === 'column' || n.kind === 'project') {
    var covered = tcCoveredBy(id, grants);
    tick.checked = grants.indexOf(id) >= 0 || !!covered;
    tick.disabled = off || !!covered;
    li.classList.toggle('is-inherited', !!covered);
    if (covered) notes.appendChild(el('span', 'tc-line-note', 'from ' + TC.nodes[covered].title));
    return;
  }
  var lv = TC.levels[id] || {};
  var level = lv.level || '';
  var own = lv.own || (lv.from === 'started' ? level : '');
  var inherited = !!level && !own;
  var pick = /** @type {HTMLSelectElement} */ (row.querySelector('select.level-pick'));
  levelPickSet(pick, level, { inherited: inherited, noNone: inherited });
  pick.disabled = off;
  tick.checked = !!level;
  tick.disabled = off || inherited;
  li.classList.toggle('is-inherited', inherited);
  li.classList.toggle('is-held', !!level);
  if (inherited && lv.via) notes.appendChild(el('span', 'tc-line-note', 'from ' + lv.via));
  if (lv.from === 'started') notes.appendChild(el('span', 'tc-line-note', 'They asked for it'));
  if (lv.own && lv.above) {
    notes.appendChild(el('span', 'tc-line-note', 'Over ' + (TC_LEVEL[lv.above] || lv.above) +
      (lv.above_via ? ' from ' + lv.above_via : '')));
    var clear = el('button', 'tc-clear', 'Clear');
    clear.type = 'button';
    clear.disabled = off;
    clear.setAttribute('aria-label', 'Clear the level set on ' + (n.code ? n.code + ' ' : '') + n.title +
      ', back to ' + (TC_LEVEL[lv.above] || lv.above) + ' from above');
    notes.appendChild(clear);
  }
  if (lv.by_rouh) notes.appendChild(el('span', 'tc-line-note', 'Added by Rouh'));
  if (lv.promise) notes.appendChild(el('span', 'tc-line-note tc-line-promise', 'Promise: ' + lv.promise));
}

/* One press in the tree, or an Undo under it, posted; the answer is this contact's levels,
   ticks and acts alone, put in place of what the page held. */
function tcRowPost(body, control) {
  var p = tcPerson(TC.open);
  if (!p || TC.busy) { tcTreeSync(); return Promise.resolve(null); }
  TC.busy = true;
  if (control) control.disabled = true;
  body.id = p.id;
  return fetch('/api/settings/trusted', {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then(function (r) {
    return r.json().then(function (out) { return { ok: r.ok, out: out }; },
      function () { return { ok: false, out: {} }; });
  }).then(function (a) {
    TC.busy = false;
    if (control) control.disabled = false;
    if (!a.ok) {
      settingsSay((a.out && a.out.error) || 'That was not accepted.', 'bad');
    } else {
      var now = tcPerson(a.out.id) || p;
      now.task_levels = a.out.task_levels || {};
      now.grants = a.out.grants || [];
      now.authority = a.out.authority || now.authority;
      // Ticking a project turns Your tasks on, which the form above shows as it is now.
      (now.levels = a.out.levels || now.levels || []);
      $('tcLevels').querySelectorAll('input[name=level]').forEach(function (x) {
        if (now.levels.indexOf(x.value) >= 0) x.checked = true;
      });
      if (String(now.id) === String(TC.open)) {
        TC.levels = now.task_levels;
        tcLatelyDraw(now);
      }
      settingsSay(a.out.said || '', 'good');
    }
    tcTreeSync();
    return a;
  }).catch(function () {
    TC.busy = false;
    if (control) control.disabled = false;
    settingsSay('That could not be saved. Try again in a moment.', 'bad');
    tcTreeSync();
    return null;
  });
}

/* Lately: only what they did where they decide, with Undo, closed until opened. What was
   given them is the tree's, and nobody's quoted words are shown: Petar, 12 October 2026, "I
   don't need to prove it here that I have allowed it". The words stay in the record
   (`DelegateAct.words`). */
function tcLatelyDraw(p) {
  var auth = p.authority || { acts: [] };
  var first = (p.name || 'them').split(' ')[0];
  var OUT = { done: 'Done', refused: 'Refused', for_owner: 'Held for you', answered: 'You answered', undone: 'Undone' };
  var theirs = (auth.acts || []).filter(function (x) {
    return ['grant', 'extend', 'revoke', 'undo'].indexOf(x.act) < 0;
  });
  $('tcLatelyHead').textContent = 'What ' + first + ' did lately' + (theirs.length ? ' (' + theirs.length + ')' : '');
  var acts = $('tcLately');
  acts.textContent = '';
  theirs.forEach(function (x) {
    // A row written before 20 October 2026 may still say for_petar.
    if (x.outcome === 'for_petar') x.outcome = 'for_owner';
    var li = el('li', 'tc-auth-row', null);
    var main = el('div', 'tc-auth-main', null);
    if (x.work_title || x.work_code) main.appendChild(tcAuthWork(x.work_kind, x.work_code, x.work_title, ''));
    var line = el('span', 'tc-auth-line', null);
    if (OUT[x.outcome]) line.appendChild(el('span', 'tc-auth-pill ' + x.outcome, OUT[x.outcome]));
    var what = x.outcome === 'refused' ? (x.why || x.said) : (x.said || x.why);
    if (what) line.appendChild(el('span', 'tc-auth-what', what));
    main.appendChild(line);
    if (x.undone_said) main.appendChild(el('span', 'tc-auth-sub', 'Undone: ' + x.undone_said));
    main.appendChild(el('span', 'tc-auth-day', tcDay(x.at)));
    li.appendChild(main);
    if (x.can_undo) {
      var u = el('button', 'ctl small', 'Undo');
      u.type = 'button';
      u.dataset.actId = String(x.id);
      u.setAttribute('aria-label', 'Undo: ' + (x.said || x.act));
      li.appendChild(u);
    }
    acts.appendChild(li);
  });
  if (!theirs.length) acts.appendChild(el('li', 'tc-none', 'Nothing yet.'));
}

/* The work a decision is in, on one line in bold: "19-17 Pricing architecture v2", "Quest 4
   Find a venue". */
function tcAuthWork(kind, code, title, href) {
  var nameEl = el('span', 'tc-auth-name', null);
  var said = (kind === 'quest' ? 'Quest ' : '') + (code ? code + ' ' : '') + (title || '');
  if (href) {
    var a = el('a', '', said);
    a.href = href;
    nameEl.appendChild(a);
  } else nameEl.textContent = said;
  return nameEl;
}

/* A day as Petar says it, "10 Oct", with the year only when it is not this one. */
function tcDay(ts) {
  if (!ts) return '';
  var d = new Date(ts * 1000);
  var thisYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString('en-GB', thisYear ? { day: 'numeric', month: 'short' }
    : { day: 'numeric', month: 'short', year: 'numeric' });
}

var TC_KIND = { task: 'Task', step: 'Step', goal: 'Goal', quest: 'Quest' };

export { tcDrawTree, tcFold, tcReveal, tcRowPost, tcLatelyDraw };
