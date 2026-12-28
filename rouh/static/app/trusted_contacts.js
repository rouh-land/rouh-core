/* Rouh's page, Settings: Trusted contacts. The list, one person's page with what they
 * may see and do, the tree of tasks they are given, and adding somebody.
 *
 * The Grants page inside it is app/trusted_contacts_grants.js.
 *
 * Part of app/runs.js until 28 December 2026, and run from there still: this module runs
 * just before it, after app/tasks.js, and at its top level only makes its own variables.
 * What it does to the page as the page loads is in `trustedTreeStart` and
 * `trustedStart`, which app/runs.js calls at the place in its order where this code was.
 * Other modules take these names from app/runs.js.
 */
import 'app/tasks.js';
import { $, el, siloChip } from 'app/helpers.js';
import { addrTouch } from 'app/address.js';
import { anatomySection, SETTINGS, settingsPin, settingsSay, levelPick, levelPickSet, settingsOpen } from 'app/runs.js';
import { TCG_KEY, TCG, tcgDraw, tcgLoad } from 'app/trusted_contacts_grants.js';

/* ---------- Settings: Trusted contacts ----------
 *
 * Who Rouh may deal with by email, by exact address, and for what, from
 * GET /api/settings/trusted (`rouh/web/trusted.py`). A group of Settings of
 * its own since 2 October 2026 (fr_ce3a4480d9b4): it opens on a list of
 * people, a row each with only who they are, and nothing to change there;
 * a row opens that one person at /anatomy/behaviour/trusted-contacts/<id>, the only
 * place they are seen whole and changed. Saving goes back to the list with
 * the row just saved marked, so the change is seen where it landed.
 *
 * Every press answers with the whole group again, so what is drawn is
 * always what the server holds now.
 */
var TC = { data: null, open: '', marked: '', found: null, asked: '', addAsked: '', busy: false,
  /** @type {{address: string, name: string} | null} */ addWant: null,
  /** @type {Object<string, any>} */ levels: {},
  /** @type {Object<string, any>} */ nodes: {},
  /** @type {Object<string, string>} */ parent: {},
  /** @type {Object<string, HTMLElement>} */ rows: {} };

/* Where Trusted contacts is, from the gene manifests (`anatomySection`): Behaviour's since 4
   November 2026. */
function tcRoute() {
  var sec = anatomySection('trusted-contacts');
  return sec ? sec.section.route : '/anatomy';
}

function tcLoad() {
  if (typeof fetch !== 'function') return Promise.resolve();
  return fetch('/api/settings/trusted', { credentials: 'same-origin' })
    .then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      if (!r.ok) throw new Error('trusted ' + r.status);
      return r.json();
    })
    .then(function (data) {
      if (!data) return;
      TC.data = data;
      $('tcTrouble').hidden = true;
      tcDraw();
      // The tab is named after the person opened, known only now.
      if (TC.open) addrTouch();
      tcAddAsked();
    })
    .catch(function () {
      $('tcTrouble').textContent = 'Trusted contacts could not be read from the server. Try again in a moment.';
      $('tcTrouble').hidden = false;
    });
}

/* One press, posted; the answer is the whole group again. */
function tcPost(body) {
  return fetch('/api/settings/trusted', {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then(function (r) {
    return r.json().then(function (out) { return { ok: r.ok, out: out }; },
      function () { return { ok: false, out: {} }; });
  }).then(function (a) {
    if (a.ok) TC.data = a.out;
    return a;
  });
}

function tcPerson(id) {
  var rows = (TC.data && TC.data.rows) || [];
  for (var i = 0; i < rows.length; i++) if (String(rows[i].id) === String(id)) return rows[i];
  return null;
}

function tcLevelName(key) {
  var levels = (TC.data && TC.data.levels) || [];
  for (var i = 0; i < levels.length; i++) if (levels[i].key === key) return levels[i].name;
  return key;
}

/* Open one person, or the list for ''. The address follows. */
function tcShow(id) {
  TC.open = id ? String(id) : '';
  if (TC.open) TC.marked = '';
  // The Grants panel is read afresh each time it is opened.
  if (TC.open === TCG_KEY) TCG.data = null;
  TC.tgCode = null;
  tcDraw();
  // The address names the section now, and the page is brought to it.
  SETTINGS.section = 'trusted-contacts';
  settingsPin('trusted-contacts');
  addrTouch();
}

function tcDraw() {
  var d = TC.data;
  var grantsOpen = TC.open === TCG_KEY;
  var person = TC.open && !grantsOpen && d ? tcPerson(TC.open) : null;
  if (TC.open && !grantsOpen && d && !person) {
    // An address for somebody since removed, or never here.
    TC.open = '';
    settingsSay('That contact is not in your trusted contacts.', 'bad');
    addrTouch();
  }
  var opened = !!TC.open;
  $('tcListCard').hidden = opened;
  $('tcQueues').hidden = opened;
  $('tcPerson').hidden = !opened || grantsOpen;
  $('tcGrants').hidden = !grantsOpen;
  if (grantsOpen) { if (TCG.data) tcgDraw(); else tcgLoad(TCG.open); }
  if (!d) return;
  if (person) tcDrawPerson(person);
  tcDrawList();
  tcDrawQueues();
  tcInboxPicks($('tcAdd'));
}

/* The "Your inbox - how far" pick on the add forms: every standing reach but
   A sender or label, which needs its senders named on the person's page. */
function tcInboxPicks(root) {
  var d = TC.data;
  if (!d || !root) return;
  root.querySelectorAll('select.tc-inbox-pick').forEach(function (select) {
    var was = select.value || 'none';
    select.textContent = '';
    (d.inbox_scopes || []).forEach(function (c) {
      if (c.key === 'senders') return;
      var o = el('option', '', c.name);
      o.value = c.key;
      if (c.key === was) o.selected = true;
      select.appendChild(o);
    });
  });
}

function tcRadio(name, value, checked, title, said, note) {
  var label = el('label', 'tc-check', null);
  var box = el('input', '', null);
  box.type = 'radio';
  box.name = name;
  box.value = value;
  box.checked = !!checked;
  label.appendChild(box);
  var words = el('span', '', null);
  words.appendChild(title);
  if (said) words.appendChild(el('span', 'tc-said', said));
  if (note) words.appendChild(el('span', 'tc-note', note));
  label.appendChild(words);
  return label;
}

function tcPicked(box, name) {
  var on = box.querySelector('input[name=' + name + ']:checked');
  return on ? on.value : '';
}

/* The senders box shows only while A sender or label is picked. */
function tcSyncInbox() {
  $('tcInboxFromField').hidden = tcPicked($('tcInbox'), 'inbox') !== 'senders';
}

function tcDrawList() {
  var d = TC.data;
  var rows = d.rows || [];
  var n = d.trusted_count || 0;
  $('tcCount').textContent = n === 1 ? '1 trusted now.' : n + ' trusted now.';
  $('tcNobody').hidden = rows.length > 0;
  var list = $('tcList');
  list.textContent = '';
  rows.forEach(function (p) {
    var li = el('li', '', null);
    var a = el('a', 'tc-row' + (String(p.id) === TC.marked ? ' marked' : ''), null);
    a.href = tcRoute() + '/' + p.id;
    a.dataset.id = String(p.id);
    var main = el('span', 'tc-row-main', null);
    main.appendChild(el('span', 'tc-row-name', p.name || '(no name)'));
    var addrs = p.addresses || [];
    var line = addrs.length ? addrs[0] : 'No address ticked';
    if (addrs.length > 1) line += '  +' + (addrs.length - 1) + ' more';
    main.appendChild(el('span', 'tc-row-addr' + (addrs.length ? ' mono' : ''), line));
    a.appendChild(main);
    var side = el('span', 'tc-row-side', null);
    side.appendChild(el('span', 'tc-pill' + (p.trusted ? ' good' : ''), p.trusted ? 'Trusted' : 'Not trusted'));
    var levels = p.levels || [];
    if (p.trusted && levels.length) side.appendChild(el('span', 'tc-row-level', tcLevelName(levels[levels.length - 1])));
    a.appendChild(side);
    var chev = el('span', 'tc-chev', null);
    chev.setAttribute('aria-hidden', 'true');
    a.appendChild(chev);
    li.appendChild(a);
    list.appendChild(li);
  });
}

function tcDrawTiming() {
  var t = TC.data.timing || {};
  // Never over what is being typed: only when the box does not have the cursor.
  if (document.activeElement === $('tcRemindHours')) return;
  $('tcRemindHours').value = t.remind_hours != null ? String(t.remind_hours) : '';
}

function tcDrawQueues() {
  tcDrawTiming();
  var groups = TC.data.groups || [];
  var list = $('tcQueueList');
  list.textContent = '';
  groups.forEach(function (g) {
    var li = el('li', 'me-card-line', null);
    var words = el('span', 'me-card-words', null);
    words.appendChild(el('span', 'tc-q-name', g.name));
    words.appendChild(el('span', 'tc-q-count', g.members === 1 ? '1 contact' : g.members + ' contacts'));
    li.appendChild(words);
    var gone = el('button', 'ctl small', 'Remove');
    gone.type = 'button';
    gone.setAttribute('aria-label', 'Remove the queue ' + g.name);
    gone.addEventListener('click', function () {
      tcPost({ act: 'remove_group', group: g.id }).then(tcAnswered);
    });
    li.appendChild(gone);
    list.appendChild(li);
  });
  if (!groups.length) list.appendChild(el('li', 'me-card-none', 'No queues yet.'));
}

function tcCheck(name, value, checked, title, said) {
  var label = el('label', 'tc-check', null);
  var box = el('input', '', null);
  box.type = 'checkbox';
  box.name = name;
  box.value = value;
  box.checked = !!checked;
  label.appendChild(box);
  var words = el('span', '', null);
  words.appendChild(title);
  if (said) words.appendChild(el('span', 'tc-said', said));
  label.appendChild(words);
  return label;
}

function tcDrawPerson(p) {
  var d = TC.data;
  $('tcPName').textContent = p.name || '(no name)';
  $('tcPPill').className = 'tc-pill' + (p.trusted ? ' good' : '');
  $('tcPPill').textContent = p.trusted ? 'Trusted' : 'Not trusted';
  $('tcPOrg').textContent = p.organisation || '';
  $('tcPOrg').hidden = !p.organisation;
  $('tcName').value = p.name || '';
  $('tcMore').value = '';
  $('tcNote').value = p.note || '';
  $('tcSaid').hidden = true;

  var addrs = $('tcAddrs');
  addrs.textContent = '';
  (p.addresses || []).forEach(function (a) {
    addrs.appendChild(tcCheck('address', a, true, el('span', 'mono', a)));
  });
  (p.others || []).forEach(function (a) {
    var words = el('span', 'mono', a);
    words.appendChild(el('span', 'tc-dim', ' on their card, not trusted'));
    addrs.appendChild(tcCheck('address', a, false, words));
  });
  if (!(p.addresses || []).length && !(p.others || []).length) {
    addrs.appendChild(el('span', 'tc-dim', 'No address yet. Add one below.'));
  }

  var levels = $('tcLevels');
  levels.textContent = '';
  (d.levels || []).forEach(function (c) {
    levels.appendChild(tcCheck('level', c.key, (p.levels || []).indexOf(c.key) >= 0,
      document.createTextNode(c.name), c.said));
  });

  tcDrawTree(p);
  tcSyncLevels(null);
  tcDrawMoreGrants(p);

  var name0 = p.name || 'them';
  $('tcInboxSaid').textContent = 'How far Rouh may read your own inbox for ' + name0 + ', when what they ask needs it. ' +
    'Only from the addresses ticked above. Every read is written down, and the latest are below.';
  var inbox = $('tcInbox');
  inbox.textContent = '';
  (d.inbox_scopes || []).forEach(function (c) {
    inbox.appendChild(tcRadio('inbox', c.key, (p.inbox_scope || 'none') === c.key,
      document.createTextNode(c.name), c.said, c.key === 'write' ? d.inbox_note : ''));
  });
  $('tcInboxFrom').value = (p.inbox_from || []).join(', ');
  tcSyncInbox();
  var reads = $('tcReads');
  reads.textContent = '';
  (p.inbox_reads || []).forEach(function (r) {
    var li = el('li', '', null);
    li.appendChild(el('span', 'tc-when', r.when));
    var what = el('span', 'tc-what', null);
    what.appendChild(document.createTextNode(r.what + (r.inbox ? ', in ' + r.inbox : '') +
      (r.once ? ' (allowed once)' : '') + ' '));
    if (r.case) {
      var a = el('a', '', 'Its email');
      a.href = r.case;
      what.appendChild(a);
    }
    li.appendChild(what);
    reads.appendChild(li);
  });
  if (!(p.inbox_reads || []).length) reads.appendChild(el('li', '', null)).appendChild(
    el('span', 'tc-none', 'Nothing read for them yet.'));
  $('tcZone').value = p.zone || '';

  // The silos they see (rouh/silos.py): the ones shown to others until you tick theirs.
  var sees = $('tcSees');
  sees.textContent = '';
  var seesNow = p.sees_now || [];
  (d.silos || []).forEach(function (c) {
    sees.appendChild(tcCheck('sees', c.key, seesNow.indexOf(c.key) >= 0, siloChip(c), null));
  });
  var others = (d.silos || []).filter(function (c) { return (d.silos_others || []).indexOf(c.key) >= 0; })
    .map(function (c) { return c.name; });
  sees.appendChild(el('p', 'tc-said', (p.sees == null ? 'Until you change it, what you show others: ' :
    'Others see, until you set theirs: ') + (others.join(', ') || 'nothing') +
    '. Ticking every silo shows them everything, things in no silo too.'));

  var beyond = $('tcBeyond');
  beyond.textContent = '';
  (d.beyonds || []).forEach(function (c) {
    beyond.appendChild(tcRadio('beyond', c.key, (p.beyond || 'ask') === c.key,
      document.createTextNode(c.name), c.said));
  });

  var select = $('tcGroup');
  select.textContent = '';
  var none = el('option', '', 'No queue');
  none.value = '';
  select.appendChild(none);
  (d.groups || []).forEach(function (g) {
    var o = el('option', '', g.name);
    o.value = String(g.id);
    if (g.id === p.group_id) o.selected = true;
    select.appendChild(o);
  });

  var name = p.name || 'them';
  $('tcToggle').textContent = p.trusted ? 'Stop trusting ' + name : 'Trust ' + name + ' again';
  $('tcSave').disabled = false;
  tcDrawTelegram(p);
  tcLatelyDraw(p);
}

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

/* Their own Telegram account (`rouh/telegram_guests.py`): Petar makes a code,
   they send it to the bot from their own Telegram, and he confirms the
   account here. Nothing is linked any other way. The code is shown only in
   the answer to the press that made it, and never again. */
function tcWhen(ts) {
  if (!ts) return '';
  return new Date(ts * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

function tcDrawTelegram(p) {
  var d = TC.data || {};
  var t = p.telegram || {};
  var name = p.name || 'them';
  var acts = $('tcTgActs');
  acts.textContent = '';
  var code = TC.tgCode && String(TC.tgCode.id) === String(p.id) && t.state === 'waiting' ? TC.tgCode : null;
  $('tcTgCode').hidden = !code;
  function button(label, act, cls, extra) {
    var b = el('button', 'ctl small' + (cls ? ' ' + cls : ''), label);
    b.type = 'button';
    b.dataset.act = act;
    if (extra) b.dataset.tg = extra;
    acts.appendChild(b);
    return b;
  }
  var said;
  if (t.state === 'linked') {
    said = 'Linked to ' + t.account + ' since ' + tcWhen(t.linked_at) + '. What ' + name +
      ' writes to Rouh there is handled exactly as their email is: the same levels, grants and approvals, and the answer goes back on Telegram.';
    button('Unlink', 'tg_unlink', 'danger');
  } else if (t.state === 'claimed') {
    said = 'A Telegram account sent ' + name + '\'s code on ' + tcWhen(t.claimed_at) + ': ' + t.account +
      '. Confirm it only if that is ' + name + '\'s own account. Nothing it sends reaches Rouh until you do.';
    button('Confirm it is ' + name + '\'s', 'tg_confirm', 'primary', t.tg_user_id);
    button('Refuse', 'tg_refuse', '');
  } else if (t.state === 'waiting') {
    said = 'A link code is out until ' + tcWhen(t.expires_at) + '. Nothing is linked until ' + name +
      ' sends it to the bot from their own Telegram and you confirm the account here.';
    button('Make a new code', 'tg_code', '');
    button('Withdraw the code', 'tg_unlink', '');
  } else {
    said = (t.state === 'lapsed' ? 'The last code lapsed unused. ' : '') +
      'Not linked. Rouh answers ' + name + ' on Telegram only once they link their own account: make a code here and send it to them, ' +
      'they send it to the bot from their own Telegram, and you confirm the account here before anything they write there is read.';
    var make = button('Make a link code', 'tg_code', '');
    if (d.telegram_off) {
      make.disabled = true;
      said += ' ' + d.telegram_off;
    }
  }
  $('tcTgSaid').textContent = said;
  if (code) {
    $('tcTgCodeSaid').textContent = 'Send ' + name + ' this link to open on their own phone, or the line under it to send to the bot. It works once, until ' + tcWhen(code.until) + ', and is not shown again.';
    $('tcTgLink').hidden = !code.link;
    $('tcTgLink').href = code.link || '#';
    $('tcTgLink').textContent = code.link || '';
    $('tcTgCommand').textContent = code.command;
  }
}

/* Ticking a level ticks the ones above it, and unticking one unticks the
   ones below. */
function tcSyncLevels(changed) {
  var levels = Array.prototype.slice.call($('tcLevels').querySelectorAll('input[name=level]'));
  var at = levels.indexOf(changed);
  if (changed && changed.checked) levels.slice(0, at).forEach(function (x) { x.checked = true; });
  if (changed && !changed.checked) levels.slice(at + 1).forEach(function (x) { x.checked = false; });
}

function tcTicked(box, name) {
  return Array.prototype.slice.call(box.querySelectorAll('input[name=' + name + ']'))
    .filter(function (x) { return x.checked && !x.disabled; })
    .map(function (x) { return x.value; });
}

/* More grants on a contact's page (`rouh/grants.py`): every grant given as a row -
   Clockwork, Memory, Shared task and any made under Grants - ticked one by one. One that
   sits under another the contact has, a grant ticked here or a level ticked above, comes
   with it, and shows so, ticked and not to be unticked on its own. */
function tcDrawMoreGrants(p) {
  var d = TC.data || {};
  var given = p.extra_grants || [];
  var first = (p.name || 'them').split(' ')[0];
  $('tcMoreSaid').textContent = 'Beyond the levels, each given to ' + first + ' on its own. ' +
    'One under another comes with it.';
  var box = $('tcMoreGrants');
  box.textContent = '';
  (d.more_grants || []).forEach(function (g) {
    if (g.by_calendar) { box.appendChild(tcCalendarGrant(g, given)); return; }
    var label = el('label', 'tc-check', null);
    label.style.setProperty('--depth', String(g.depth || 0));
    var input = el('input', '', null);
    input.type = 'checkbox';
    input.name = 'more_grant';
    input.value = g.key;
    input.checked = given.indexOf(g.key) >= 0;
    input.dataset.was = input.checked ? '1' : '';
    label.appendChild(input);
    var words = el('span', '', null);
    words.appendChild(document.createTextNode(g.name));
    if (g.description) words.appendChild(el('span', 'tc-said', g.description));
    var note = el('span', 'tc-said tc-comes', '');
    note.hidden = true;
    words.appendChild(note);
    label.appendChild(words);
    box.appendChild(label);
  });
  if (!(d.more_grants || []).length) box.appendChild(el('span', 'tc-dim', 'There are none yet.'));
  tcDrawCapGrants(p, box);
  tcSyncMore();
  if (box.querySelector('.tc-cal-grant')) tcCalendarsLoad(p);
}

/** @type {Object<string, string>} */
var TC_CAP_EVENT = { approved: 'Given by you', allowed_once: 'Allowed once by you', used: 'Used',
  freed: 'Free again: the call it was used for made nothing', revoked: 'Taken back',
  suspended: 'Suspended', resumed: 'In force again', declined: 'Declined' };

/* Their grants of their own (CAPABILITIES.md): each in the one sentence Rouh's code made from
   exactly what it gives, its state, and under Details what it lets Rouh do, how often it was
   used, the message it came from and its history. One in force can be taken back here, at
   once. Nothing is drawn when they have none. */
function tcDrawCapGrants(p, box) {
  var mine = p.cap_grants || [];
  if (!mine.length) return;
  var list = el('div', 'tc-capgrants', null);
  list.id = 'tcCapGrants';
  mine.forEach(function (g) {
    var live = g.state_now === 'active' || g.state_now === 'suspended';
    var row = el('div', 'tc-capgrant' + (live ? '' : ' tc-capgrant-off'), null);
    row.id = 'capGrant-' + g.id;
    var top = el('div', 'tc-capgrant-top', null);
    top.appendChild(el('span', 'tc-capgrant-words', g.wording));
    top.appendChild(el('span', 'tc-auth-pill ' + (g.state_now === 'active' ? 'done' : g.state_now === 'suspended' ? 'refused' : ''), g.state_said));
    row.appendChild(top);
    if (g.state_now === 'suspended' && g.suspended_reason) row.appendChild(el('span', 'tc-note', g.suspended_reason));
    var more = el('details', 'tc-capgrant-more', null);
    more.id = 'capGrantMore-' + g.id;
    more.appendChild(el('summary', '', 'Details'));
    (g.effects || []).forEach(function (e) { more.appendChild(el('span', 'tc-said', 'It lets Rouh ' + e + '.')); });
    if (g.about) more.appendChild(el('span', 'tc-said', g.about));
    more.appendChild(el('span', 'tc-said', 'Used ' + g.uses_done + ' time' + (g.uses_done === 1 ? '' : 's') +
      (g.uses_today ? ', ' + g.uses_today + ' in the last day' : '') + '. ' + g.name + ', version ' + g.version + '.'));
    if (g.case_href) {
      var from = el('span', 'tc-said', 'From ');
      var a = el('a', '', 'the message it was asked in');
      a.href = g.case_href;
      from.appendChild(a);
      more.appendChild(from);
    }
    if (g.reason) more.appendChild(el('span', 'tc-said', 'Your reason: “' + g.reason + '”'));
    var hist = el('ul', 'tc-auth-acts tc-capgrant-history', null);
    (g.events || []).forEach(function (e) {
      var li = el('li', 'tc-said', null);
      li.textContent = new Date(e.at * 1000).toLocaleString() + ': ' + (TC_CAP_EVENT[e.kind] || e.kind) +
        (e.detail && e.detail.reason ? ' - “' + e.detail.reason + '”' : '') +
        (e.detail && e.detail.why ? ' - ' + e.detail.why : '');
      hist.appendChild(li);
    });
    more.appendChild(hist);
    row.appendChild(more);
    if (live) {
      var back = el('button', 'ctl small tc-capgrant-back', 'Take it back');
      back.type = 'button';
      back.id = 'capGrantBack-' + g.id;
      back.addEventListener('click', function () {
        if (TC.busy) return;
        TC.busy = true;
        back.disabled = true;
        tcPost({ act: 'cap_revoke', id: p.id, grant: g.id }).then(function (r) {
          TC.busy = false;
          tcAnswered(r);
        }).catch(function () {
          TC.busy = false;
          back.disabled = false;
          settingsSay('That could not be done. Try again in a moment.', 'bad');
        });
      });
      row.appendChild(back);
    }
    list.appendChild(row);
  });
  box.appendChild(list);
}

/* A grant that lifts committing Petar's time is given one calendar at a time (Petar, 16 October
   2026, fr_6c6d23abe250: "you pick which calendar specifically you approve"). Its own box is
   not drawn: it is held while at least one calendar under it is ticked, and only those are
   reached (`grants.calendars_of`). The calendars are asked of Google as the page is drawn. */
function tcCalendarGrant(g, given) {
  var wrap = el('div', 'tc-cal-grant', null);
  wrap.style.setProperty('--depth', String(g.depth || 0));
  wrap.dataset.grant = g.key;
  var head = el('div', 'tc-cal-head', null);
  var input = el('input', '', null);
  input.type = 'checkbox';
  input.name = 'more_grant';
  input.value = g.key;
  input.hidden = true;
  input.checked = given.indexOf(g.key) >= 0;
  input.dataset.was = input.checked ? '1' : '';
  head.appendChild(input);
  var words = el('span', '', null);
  words.appendChild(el('span', 'tc-cal-name', g.name));
  if (g.description) words.appendChild(el('span', 'tc-said', g.description));
  var note = el('span', 'tc-said tc-comes', '');
  note.hidden = true;
  words.appendChild(note);
  head.appendChild(words);
  wrap.appendChild(head);
  var list = el('div', 'tc-cals', null);
  list.appendChild(el('span', 'tc-dim', 'Asking Google which calendars Rouh can change...'));
  wrap.appendChild(list);
  return wrap;
}

var TC_CALS = { seq: 0 };

function tcCalendarsLoad(p) {
  var mine = ++TC_CALS.seq;
  if (typeof fetch !== 'function') return;
  fetch('/api/settings/google/calendars', { credentials: 'same-origin' })
    .then(function (r) {
      return r.json().then(function (out) { return { ok: r.ok, out: out }; });
    })
    .then(function (a) {
      if (mine !== TC_CALS.seq) return;
      tcCalendarsDraw(p, a.ok ? a.out : { say: (a.out && a.out.error) || 'Google did not list the calendars.' });
    })
    .catch(function () {
      if (mine !== TC_CALS.seq) return;
      tcCalendarsDraw(p, { say: 'The calendars could not be read. Try again in a moment.' });
    });
}

/* Only the calendars Rouh may change are offered: the grant is for changing them. One given
   before there was a choice reaches every calendar, so all of them start ticked. If Google
   cannot be asked, nothing about the grant changes on Save. */
function tcCalendarsDraw(p, d) {
  var cals = (d.calendars || []).filter(function (c) { return c.access === 'owner' || c.access === 'writer'; });
  var reach = p.grant_calendars || {};
  $('tcMoreGrants').querySelectorAll('.tc-cal-grant').forEach(function (wrap) {
    var key = wrap.dataset.grant;
    var list = wrap.querySelector('.tc-cals');
    list.textContent = '';
    if (!cals.length) {
      var why = d.say || (d.connected === false ? 'Google is not connected, so there are no calendars to pick yet.'
        : 'Rouh cannot change any calendar through ' + (d.account || 'its Google account') + ' yet.');
      list.appendChild(el('span', 'tc-dim', why));
      return;
    }
    var held = Object.prototype.hasOwnProperty.call(reach, key);
    var ids = held ? reach[key] : [];
    cals.forEach(function (c) {
      var name = el('span', '', c.name || c.id);
      if (c.theirs) name.appendChild(el('span', 'cal-whose', 'Yours'));
      else if (c.primary) name.appendChild(el('span', 'cal-whose', 'This account\'s own'));
      var on = held && (ids === null || ids.indexOf(c.id) >= 0);
      var label = tcCheck('grant_calendar', c.id, on, name, c.id !== (c.name || c.id) ? c.id : '');
      label.querySelector('input').dataset.was = on ? '1' : '';
      list.appendChild(label);
    });
    if (held && ids === null) {
      list.appendChild(el('span', 'tc-said', 'Given before calendars could be picked, so it reaches every calendar, ' +
        'and any connected later, until you save.'));
    }
    wrap.dataset.drawn = '1';
  });
  tcSyncMore();
}

/* The grant is held while a calendar under it is ticked. */
function tcSyncCalendarGrant(wrap) {
  var master = /** @type {HTMLInputElement} */ (wrap.querySelector('input[name=more_grant]'));
  if (master.disabled) return;
  master.checked = !!wrap.querySelector('input[name=grant_calendar]:checked');
}

/* The calendars ticked under each calendar grant, by its key, for the ones drawn from Google
   and not coming with something above. */
function tcCalendarsTicked() {
  /** @type {Object<string, string[]>} */
  var out = {};
  $('tcMoreGrants').querySelectorAll('.tc-cal-grant').forEach(function (wrap) {
    var master = /** @type {HTMLInputElement} */ (wrap.querySelector('input[name=more_grant]'));
    if (wrap.dataset.drawn !== '1' || master.disabled) return;
    out[wrap.dataset.grant] = Array.prototype.slice.call(wrap.querySelectorAll('input[name=grant_calendar]'))
      .filter(function (x) { return x.checked; })
      .map(function (x) { return x.value; });
  });
  return out;
}

function tcMoreGrant(key) {
  var list = (TC.data && TC.data.more_grants) || [];
  for (var i = 0; i < list.length; i++) if (list[i].key === key) return list[i];
  return null;
}

/* Which of them come with something ticked: a grant above, or a level above. */
function tcSyncMore() {
  var boxes = Array.prototype.slice.call($('tcMoreGrants').querySelectorAll('input[name=more_grant]'));
  var levels = tcTicked($('tcLevels'), 'level');
  var on = {};
  boxes.forEach(function (b) { if (b.checked && !b.disabled) on[b.value] = true; });
  boxes.forEach(function (box) {
    var g = tcMoreGrant(box.value);
    var from = '';
    (g ? g.above : []).forEach(function (k) {
      if (from) return;
      if (on[k] || (g.above_levels.indexOf(k) >= 0 && levels.indexOf(k) >= 0)) from = g.above_names[k] || k;
    });
    var note = /** @type {HTMLElement} */ (box.parentElement.querySelector('.tc-comes'));
    if (from) {
      if (!box.disabled) box.dataset.was = box.checked ? '1' : '';
      box.checked = true;
      box.disabled = true;
      note.textContent = 'Comes with ' + from + '.';
      note.hidden = false;
    } else {
      if (box.disabled) { box.disabled = false; box.checked = box.dataset.was === '1'; }
      note.hidden = true;
    }
    // A calendar grant that comes with something above reaches every calendar with it.
    var wrap = box.closest('.tc-cal-grant');
    if (wrap) {
      wrap.querySelectorAll('input[name=grant_calendar]').forEach(function (c) {
        if (from && !c.disabled) { c.dataset.was = c.checked ? '1' : ''; c.checked = true; c.disabled = true; }
        else if (!from && c.disabled) { c.disabled = false; c.checked = c.dataset.was === '1'; }
      });
      if (!from) tcSyncCalendarGrant(wrap);
    }
  });
}

/* What is given as rows: what is ticked on its own, and what was given before and now also
   comes with something above, so taking that away later leaves it as it was. */
function tcMoreTicked() {
  return Array.prototype.slice.call($('tcMoreGrants').querySelectorAll('input[name=more_grant]'))
    .filter(function (x) { return x.checked && (!x.disabled || x.dataset.was === '1'); })
    .map(function (x) { return x.value; });
}

/* What a press said, and the list or the person drawn again. */
function tcAnswered(a) {
  if (!a.ok) {
    settingsSay((a.out && a.out.error) || 'That was not accepted.', 'bad');
    return a;
  }
  settingsSay(a.out.said || '', 'good');
  tcDraw();
  return a;
}

// A row, Back and Cancel are real links, so they open in a new tab too; an
// ordinary press moves within the page.
function tcLinkPress(e, id) {
  if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  settingsSay('');
  tcShow(id);
}

function tcDrawFound(found, q) {
  var box = $('tcFound');
  box.textContent = '';
  box.hidden = false;
  if (!found.length) {
    box.appendChild(el('p', 'settings-help', 'Nobody in your contacts matches “' + q + '”, or they are already in the list.'));
    // Asked for by address and not in the contacts: the form below already holds them.
    if (TC.addAsked && q === TC.addAsked) $('tcManual').open = true;
    return;
  }
  found.forEach(function (f) {
    var form = el('form', 'tc-hit', null);
    var who = el('div', 'me-card-who', null);
    who.appendChild(el('span', 'me-card-name', f.name || '(no name)'));
    if (f.organisation) who.appendChild(el('span', 'me-card-org', f.organisation));
    form.appendChild(who);
    var emails = f.emails || [];
    if (emails.length) {
      form.appendChild(el('span', 'tc-k', 'Tick each address to trust, exactly'));
      var checks = el('div', 'tc-checks', null);
      emails.forEach(function (a) {
        checks.appendChild(tcCheck('address', a, emails.length === 1, el('span', 'mono', a)));
      });
      form.appendChild(checks);
    } else {
      form.appendChild(el('span', 'tc-dim', 'No address on this contact.'));
    }
    var pick = el('label', 'models-field', 'Your inbox - how far');
    var inboxPick = el('select', 'tc-inbox-pick', null);
    pick.appendChild(inboxPick);
    form.appendChild(pick);
    var said = el('p', 'settings-help bad', null);
    said.hidden = true;
    form.appendChild(said);
    var go = el('button', 'ctl small primary', 'Trust ' + (f.name || 'them'));
    go.type = 'submit';
    go.disabled = !emails.length;
    var acts = el('div', 'setting-actions', null);
    acts.appendChild(go);
    form.appendChild(acts);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      tcAdd({ contact_id: f.id, name: f.name || '', addresses: tcTicked(form, 'address'),
        inbox_scope: inboxPick.value || 'none' }, said);
    });
    box.appendChild(form);
  });
  tcInboxPicks(box);
}

/* Somebody Rouh could not help, asked for by address (?add=<address>&name=<name>, read into
   `TC.addWant` with the rest of the address): the button of the notice Rouh gives when a person
   it does not know writes to it on Slack (`rouh/slack_team.py`). Add a contact opens with them
   looked up in the contacts and their name and address in the form below, so trusting them is
   one press. Once the group's list is drawn, and once. */
function tcAddAsked() {
  var want = TC.addWant;
  if (!want || !TC.data || TC.open) return;
  TC.addWant = null;
  TC.addAsked = want.address;
  $('tcAdd').hidden = false;
  $('tcAddBtn').setAttribute('aria-expanded', 'true');
  $('tcAddBtn').textContent = 'Close';
  $('tcAddBtn').classList.remove('primary');
  $('tcFindBox').value = want.address;
  $('tcNewName').value = want.name;
  $('tcNewAddr').value = want.address;
  $('tcFindGo').click();
}

/* Somebody new, trusted with Communication, and marked in the list. */
function tcAdd(who, said) {
  said.hidden = true;
  var body = { act: 'save', trusted: true, levels: ['communicate'] };
  for (var k in who) if (Object.prototype.hasOwnProperty.call(who, k)) body[k] = who[k];
  tcPost(body).then(function (a) {
    if (!a.ok) {
      said.textContent = (a.out && a.out.error) || 'That was not accepted.';
      said.hidden = false;
      return;
    }
    TC.marked = String(a.out.saved || '');
    $('tcAdd').hidden = true;
    $('tcAddBtn').setAttribute('aria-expanded', 'false');
    $('tcAddBtn').textContent = 'Add a contact';
    $('tcAddBtn').classList.add('primary');
    $('tcFound').hidden = true;
    $('tcFindBox').value = '';
    $('tcNewName').value = '';
    $('tcNewAddr').value = '';
    $('tcNewInbox').value = 'none';
    $('tcManual').open = false;
    a.out.said = (a.out.said || '') + ' Open them in the list to grant more.';
    tcAnswered(a);
  }).catch(function () {
    said.textContent = 'That could not be saved. Try again in a moment.';
    said.hidden = false;
  });
}

/* The presses of the tree, of what a person did lately and of their Telegram, as the page loads; app/runs.js calls it where this code used to run. */
function trustedTreeStart() {
  $('tcTree').addEventListener('click', function (e) {
    var t = /** @type {HTMLElement} */ (e.target);
    var fold = t.closest('button.tc-fold');
    if (fold) {
      var li = fold.closest('li.tc-node');
      tcFold(li, fold.getAttribute('aria-expanded') !== 'true');
      return;
    }
    var clear = t.closest('button.tc-clear');
    var at = /** @type {HTMLElement | null} */ (clear && clear.closest('li.tc-node'));
    if (clear && at) tcRowPost({ act: 'task_level', task: at.dataset.id, level: '' }, clear);
  });
  $('tcTree').addEventListener('change', function (e) {
    var t = /** @type {HTMLInputElement} */ (e.target);
    var li = /** @type {HTMLElement | null} */ (t.closest('li.tc-node'));
    if (!li) return;
    var id = li.dataset.id;
    var n = TC.nodes[id];
    if (t.classList.contains('level-pick')) {
      tcRowPost({ act: 'task_level', task: id, level: t.value }, t);
    } else if (t.classList.contains('tc-tick')) {
      if (n.kind === 'column' || n.kind === 'project') tcRowPost({ act: 'tick', node: id, on: t.checked }, t);
      // Ticking a row with nothing on it gives Read; unticking it takes its own level away.
      else tcRowPost({ act: 'task_level', task: id, level: t.checked ? 'view' : '' }, t);
    }
  });
  /* Find in the tree: the rows whose name or number has what is typed, and the rows they are
     in, opened; everything else is out of the way until the box is empty again. */
  $('tcFind').addEventListener('input', function () {
    var q = this.value.trim().toLowerCase().replace(/^#/, '');
    var keep = {};
    if (q) {
      Object.keys(TC.nodes).forEach(function (id) {
        var n = TC.nodes[id];
        if ((n.code && (n.code === q || n.code.indexOf(q) === 0)) || n.title.toLowerCase().indexOf(q) >= 0) {
          for (var at = id; at; at = TC.parent[at]) keep[at] = true;
          tcReveal(TC.parent[id]);
        }
      });
    }
    Object.keys(TC.rows).forEach(function (id) { TC.rows[id].hidden = !!q && !keep[id]; });
  });
  $('tcTreeInfo').addEventListener('click', function () {
    var more = $('tcTreeMore');
    more.hidden = !more.hidden;
    this.setAttribute('aria-expanded', String(!more.hidden));
  });
  $('tcLately').addEventListener('click', function (e) {
    var b = /** @type {HTMLButtonElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('button[data-act-id]'));
    if (!b) return;
    tcRowPost({ act: 'authority_undo', act_id: b.dataset.actId }, b);
  });
  $('tcTgActs').addEventListener('click', function (e) {
    var b = e.target.closest('button[data-act]');
    var p = tcPerson(TC.open);
    if (!b || !p || TC.busy) return;
    var act = b.dataset.act;
    if (act === 'tg_unlink' && (p.telegram || {}).state === 'linked' &&
        !window.confirm('Unlink ' + (p.name || 'them') + '\'s Telegram account? Nothing they write there reaches Rouh after this.')) return;
    TC.busy = true;
    b.disabled = true;
    tcPost({ act: act, id: p.id, tg_user_id: b.dataset.tg || '' }).then(function (a) {
      TC.busy = false;
      TC.tgCode = a.ok && a.out.tg_code ? a.out.tg_code : null;
      tcAnswered(a);
      if (!a.ok) b.disabled = false;
    }).catch(function () {
      TC.busy = false;
      b.disabled = false;
      settingsSay('That could not be done. Try again in a moment.', 'bad');
    });
  });
}

/* The presses of the list, a person's form and adding somebody, after the Grants page's own, as the page loads; app/runs.js calls it where this code used to run. */
function trustedStart() {
  $('tcLevels').addEventListener('change', function (e) {
    if (e.target.name === 'level') { tcSyncLevels(e.target); tcSyncMore(); }
  });
  $('tcMoreGrants').addEventListener('change', function (e) {
    var box = /** @type {HTMLInputElement} */ (e.target);
    if (box.name === 'grant_calendar') tcSyncCalendarGrant(box.closest('.tc-cal-grant'));
    tcSyncMore();
  });
  $('tcInbox').addEventListener('change', tcSyncInbox);
  $('tcForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var p = tcPerson(TC.open);
    if (!p || TC.busy) return Promise.resolve(null);
    TC.busy = true;
    $('tcSave').disabled = true;
    $('tcSaid').hidden = true;
    tcPost({
      act: 'save', id: p.id, contact_id: p.contact_id || '', trusted: !!p.trusted,
      name: $('tcName').value, addresses: tcTicked($('tcAddrs'), 'address'),
      more: $('tcMore').value, levels: tcTicked($('tcLevels'), 'level'),
      more_grants: tcMoreTicked(),
      grant_calendars: tcCalendarsTicked(),
      inbox_scope: tcPicked($('tcInbox'), 'inbox') || 'none', inbox_from: $('tcInboxFrom').value,
      beyond: tcPicked($('tcBeyond'), 'beyond') || 'ask',
      sees: tcTicked($('tcSees'), 'sees'),
      zone: $('tcZone').value.trim(),
      group: $('tcGroup').value, note: $('tcNote').value,
    }).then(function (a) {
      TC.busy = false;
      $('tcSave').disabled = false;
      if (!a.ok) {
        $('tcSaid').textContent = (a.out && a.out.error) || 'That was not accepted.';
        $('tcSaid').hidden = false;
        return;
      }
      // Back to the list, with the row just saved marked.
      TC.marked = String(a.out.saved || p.id);
      TC.open = '';
      tcAnswered(a);
      var body = $('settingsView').querySelector('.settings-body');
      if (body) body.scrollTop = 0;
      addrTouch();
    }).catch(function () {
      TC.busy = false;
      $('tcSave').disabled = false;
      $('tcSaid').textContent = 'That could not be saved. Try again in a moment.';
      $('tcSaid').hidden = false;
    });
  });
  $('tcToggle').addEventListener('click', function () {
    var p = tcPerson(TC.open);
    if (!p) return;
    tcPost({ act: p.trusted ? 'untrust' : 'trust', id: p.id }).then(tcAnswered);
  });
  $('tcRemove').addEventListener('click', function () {
    var p = tcPerson(TC.open);
    if (!p) return;
    if (!window.confirm('Remove ' + (p.name || 'them') + ' from your trusted contacts? ' +
      'Their email is then answered with Communication only, like anybody else.')) return;
    tcPost({ act: 'remove', id: p.id }).then(function (a) {
      if (a.ok) { TC.open = ''; addrTouch(); }
      tcAnswered(a);
    });
  });
  $('tcList').addEventListener('click', function (e) {
    var row = e.target.closest('.tc-row');
    if (row) tcLinkPress(e, row.dataset.id);
  });
  $('tcBack').addEventListener('click', function (e) { tcLinkPress(e, ''); });
  $('tcGBack').addEventListener('click', function (e) { tcLinkPress(e, ''); });
  $('tcGrantsBtn').addEventListener('click', function (e) { tcLinkPress(e, TCG_KEY); });
  $('tcCancel').addEventListener('click', function (e) { tcLinkPress(e, ''); });
  $('tcAddBtn').addEventListener('click', function () {
    var open = $('tcAdd').hidden;
    $('tcAdd').hidden = !open;
    $('tcAddBtn').setAttribute('aria-expanded', open ? 'true' : 'false');
    $('tcAddBtn').textContent = open ? 'Close' : 'Add a contact';
    $('tcAddBtn').classList.toggle('primary', !open);
    if (open) $('tcFindBox').focus();
  });
  $('tcFindForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var q = $('tcFindBox').value.trim();
    var box = $('tcFound');
    if (!q) { box.hidden = true; return; }
    TC.asked = q;
    fetch('/api/settings/trusted/find?q=' + encodeURIComponent(q), { credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (out) {
        if (TC.asked !== q) return;
        tcDrawFound(out.found || [], q);
      })
      .catch(function () {
        box.textContent = '';
        box.appendChild(el('p', 'settings-note bad', 'Your contacts could not be searched. Try again in a moment.'));
        box.hidden = false;
      });
  });
  $('tcNewForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var said = $('tcNewForm').querySelector('.tc-new-said');
    if (!said) {
      said = el('p', 'settings-help bad tc-new-said', null);
      said.setAttribute('role', 'alert');
      $('tcNewForm').insertBefore(said, $('tcNewForm').lastElementChild);
    }
    tcAdd({ name: $('tcNewName').value, more: $('tcNewAddr').value,
      inbox_scope: $('tcNewInbox').value || 'none' }, said);
  });
  $('tcQueueForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var name = $('tcQueueName').value.trim();
    if (!name) return;
    tcPost({ act: 'add_group', group_name: name }).then(function (a) {
      if (a.ok) $('tcQueueName').value = '';
      tcAnswered(a);
    });
  });
  $('tcTimingForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var remind = $('tcRemindHours').value.trim();
    if (remind === '') {
      settingsSay('Give the time, in hours. 0 means never.', 'bad');
      return;
    }
    $('tcTimingSave').disabled = true;
    tcPost({ act: 'timing', remind_hours: Number(remind) })
      .then(function (a) {
        $('tcTimingSave').disabled = false;
        var focused = document.activeElement;
        if (focused instanceof HTMLElement) focused.blur();
        tcAnswered(a);
      })
      .catch(function () {
        $('tcTimingSave').disabled = false;
        settingsSay('The time could not be saved. Try again in a moment.', 'bad');
      });
  });
  // A link elsewhere in Settings to one of its groups, such as the line under
  // New mail that says where trusted contacts are now.
  $('settingsView').addEventListener('click', function (e) {
    var link = e.target.closest('a[data-settings-go]');
    if (!link || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    settingsOpen(link.dataset.settingsGo);
  });
}

export { trustedTreeStart, trustedStart, TC, tcLoad, tcPerson, tcDraw, tcWhen, tcAddAsked };
