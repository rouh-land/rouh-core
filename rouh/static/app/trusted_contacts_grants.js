/* Rouh's page, Settings: Trusted contacts, Grants. The kinds of grant there are, and one
 * of them being made or changed.
 *
 * Part of app/runs.js until 28 December 2026, and run from there still: this module runs
 * just before it, after app/tasks.js, and at its top level only makes its own variables.
 * What it does to the page as the page loads is in `grantsStart`, which app/runs.js
 * calls at the place in its order where this code was. Other modules take these names
 * from app/runs.js.
 */
import 'app/tasks.js';
import { $, el, linkTo } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { goToAddress } from 'app/cards.js';
import { settingsSay } from 'app/runs.js';
import { tcLoad, tcWhen } from 'app/trusted_contacts.js';

/* ---------- Settings: Trusted contacts > Grants ----------
 *
 * What can be given a trusted contact (`rouh/grants.py`), from GET /api/settings/grants,
 * at /anatomy/behaviour/trusted-contacts/grants. Petar, 11 October 2026: grants are data, with a
 * name and a description for him and the words Rouh's reading is told, in a tree where a
 * grant brings what sits under it; he renames, rewords, moves and merges them here, and
 * every change is a version that can be put back.
 */
var TCG_KEY = 'grants';
var TCG = { data: null, open: '', fresh: false, busy: false };

function tcgLoad(versionsOf) {
  if (typeof fetch !== 'function') return Promise.resolve();
  return fetch('/api/settings/grants' + (versionsOf ? '?versions=' + encodeURIComponent(versionsOf) : ''),
    { credentials: 'same-origin' })
    .then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      if (!r.ok) throw new Error('grants ' + r.status);
      return r.json();
    })
    .then(function (data) {
      if (!data) return;
      TCG.data = data;
      $('tcGTrouble').hidden = true;
      tcgDraw();
    })
    .catch(function () {
      $('tcGTrouble').textContent = 'The grants could not be read from the server. Try again in a moment.';
      $('tcGTrouble').hidden = false;
    });
}

function tcgPost(body) {
  return fetch('/api/settings/grants', {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then(function (r) {
    return r.json().then(function (out) { return { ok: r.ok, out: out }; },
      function () { return { ok: false, out: {} }; });
  }).then(function (a) {
    if (a.ok) {
      TCG.data = a.out;
      // What contacts' pages offer follows the grants.
      tcLoad();
    }
    return a;
  });
}

function tcgGrant(key) {
  var rows = (TCG.data && TCG.data.grants) || [];
  for (var i = 0; i < rows.length; i++) if (rows[i].key === key) return rows[i];
  return null;
}

function tcgHeldSaid(g) {
  if (g.holding === 'level') {
    return (g.held ? 'Held by ' + g.holders.join(', ') + '. ' : 'Nobody holds it yet. ') +
      'Given on a contact\'s page, under What they may do.';
  }
  if (g.holding === 'inbox') {
    return (g.held ? 'Held by ' + g.holders.join(', ') + '. ' : 'Nobody holds it yet. ') +
      'Set on a contact\'s page, under Your inbox - how far.';
  }
  if (!g.held) return 'Nobody holds it yet. Give it on a contact\'s page, under More grants.';
  var through = g.holders.filter(function (n) { return g.given.indexOf(n) < 0; });
  var said = [];
  if (g.given.length) said.push('Given to ' + g.given.join(', ') + '.');
  if (through.length) said.push('Held through a grant above it by ' + through.join(', ') + '.');
  return said.join(' ');
}

function tcgDraw() {
  var d = TCG.data;
  if (!d) return;
  var limits = $('tcGLimits');
  limits.textContent = '';
  (d.limits || []).forEach(function (l) { limits.appendChild(el('li', '', l)); });
  limits.appendChild(el('li', '', 'Whatever is granted, these wait for you every time, and the code refuses a grant whose words would cover one.'));
  var list = $('tcGList');
  list.textContent = '';
  (d.grants || []).forEach(function (g) {
    var li = el('li', '', null);
    var row = el('button', 'tc-row' + (TCG.open === g.key && !TCG.fresh ? ' open' : ''), null);
    row.type = 'button';
    row.dataset.key = g.key;
    row.style.marginLeft = Math.min(g.depth || 0, 4) * 18 + 'px';
    row.style.width = 'calc(100% - ' + Math.min(g.depth || 0, 4) * 18 + 'px)';
    row.setAttribute('aria-expanded', TCG.open === g.key && !TCG.fresh ? 'true' : 'false');
    var main = el('span', 'tc-row-main', null);
    main.appendChild(el('span', 'tc-row-name', g.name));
    // Its title, one line on what it lets Rouh do for them; the whole description is in the form.
    if (g.title || g.description) main.appendChild(el('span', 'tc-row-desc', g.title || g.description));
    // Made from words with nothing in code behind it: kept, and allows nothing (CAPABILITIES.md).
    if (g.for_review) main.appendChild(el('span', 'tc-note', 'Made from words alone: it allows nothing now, and is kept for you to look at.'));
    row.appendChild(main);
    var side = el('span', 'tc-row-side', null);
    side.appendChild(el('span', 'tc-pill' + (g.held ? ' good' : ''), g.held === 1 ? '1 holds it' : g.held + ' hold it'));
    if (g.holding !== 'grant') side.appendChild(el('span', 'tc-row-kind', g.holding === 'level' ? 'A level' : 'Your inbox'));
    row.appendChild(side);
    var chev = el('span', 'tc-chev', null);
    chev.setAttribute('aria-hidden', 'true');
    row.appendChild(chev);
    li.appendChild(row);
    list.appendChild(li);
  });
  tcgDrawForm();
}

function tcgOption(value, words, selected) {
  var o = el('option', '', words);
  o.value = value;
  if (selected) o.selected = true;
  return o;
}

function tcgDrawForm() {
  var form = $('tcGForm');
  var g = TCG.fresh ? null : tcgGrant(TCG.open);
  if (!TCG.fresh && !g) { form.hidden = true; return; }
  form.hidden = false;
  $('tcGSaid').hidden = true;
  var rows = (TCG.data && TCG.data.grants) || [];
  // The boxes are filled when a grant, or a new version of it, is opened, and never over
  // what is being typed: the list is read again under it while it is open.
  var stamp = g ? g.key + '@' + g.revision : 'new';
  var typing = form.dataset.stamp === stamp;
  form.dataset.stamp = stamp;
  $('tcGFormHead').textContent = g ? g.name : 'New grant';
  $('tcGVersion').hidden = !g;
  if (g) $('tcGVersion').textContent = 'Version ' + g.revision;
  $('tcGHeld').textContent = g ? tcgHeldSaid(g) : 'Nobody holds it until you give it, on a contact\'s page under More grants. ' +
    'Under another grant, everybody who holds that one holds this too.';
  if (!typing) {
    $('tcGName').value = g ? g.name : '';
    $('tcGTitle').value = g ? g.title || '' : '';
    $('tcGDesc').value = g ? g.description : '';
  }
  // What it lets Rouh do, as the code declares it: not the words above (CAPABILITIES.md).
  var allows = $('tcGAllows');
  allows.textContent = '';
  ((g && g.allows) || []).forEach(function (c) {
    allows.appendChild(el('li', '', c.name + ': it lets Rouh ' + (c.effects || []).join('; ') + '.'));
  });
  if (g && !(g.allows || []).length) allows.appendChild(el('li', '', 'Nothing: it was made from words alone, and words allow nothing.'));
  var parent = $('tcGParent');
  parent.textContent = '';
  parent.appendChild(tcgOption('', 'Nothing: a grant of its own', g ? !g.parent : true));
  var allowed = g ? g.parents : rows.filter(function (r) { return r.holding !== 'inbox'; }).map(function (r) { return r.key; });
  rows.forEach(function (r) {
    if (allowed.indexOf(r.key) < 0 && !(g && r.key === g.parent)) return;
    parent.appendChild(tcgOption(r.key, r.path, g ? g.parent === r.key : false));
  });
  parent.disabled = !!(g && !g.movable);
  $('tcGPlace').hidden = !(g && !g.movable);
  $('tcGPlace').textContent = g && !g.movable ? 'It keeps its place: where it sits says what comes with what, and Rouh\'s code relies on it.' : '';
  $('tcGSave').textContent = 'Save';

  var vers = $('tcGVersions');
  vers.textContent = '';
  var known = TCG.data.versions && g && TCG.data.versions.key === g.key ? TCG.data.versions.list : null;
  $('tcGVerPart').hidden = !g;
  if (g && !known) vers.appendChild(el('li', '', null)).appendChild(el('span', 'tc-none', 'Reading the versions...'));
  (known || []).forEach(function (v) {
    var li = el('li', '', null);
    li.appendChild(el('span', 'tc-when', 'Version ' + v.revision));
    var what = el('span', 'tc-what', null);
    what.appendChild(document.createTextNode(tcWhen(v.at) + (v.by_said ? ' · ' + v.by_said : '') +
      (v.revision === g.revision ? ' · as it is now' : '')));
    var why = el('span', 'tc-gv-why', (v.name !== g.name ? v.name + ': ' : '') + (v.why || ''));
    what.appendChild(why);
    if (v.case) {
      var a = el('a', '', 'Its email');
      var href = '/mail/case/' + encodeURIComponent(v.case);
      // Inside Rouh, beside the orb, like the case it names (`approvalspage.js`).
      linkTo(a, href);
      a.addEventListener('click', function (e) {
        if (e.button || e.metaKey || e.ctrlKey || e.shiftKey) return;
        goToAddress(href);
      });
      why.appendChild(document.createTextNode(' '));
      why.appendChild(a);
    }
    if (v.revision !== g.revision) {
      var back = el('button', 'ctl small', 'Put this version back');
      back.type = 'button';
      back.dataset.revision = String(v.revision);
      back.setAttribute('aria-label', 'Put version ' + v.revision + ' of ' + g.name + ' back');
      what.appendChild(el('br', '', null));
      what.appendChild(back);
    }
    li.appendChild(what);
    vers.appendChild(li);
  });
  if (g && !known) tcgLoad(g.key);
}

function tcgOpen(key, fresh) {
  TCG.open = key || '';
  TCG.fresh = !!fresh;
  $('tcGForm').dataset.stamp = '';
  tcgDraw();
  $('tcGForm').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  $('tcGName').focus({ preventScroll: true });
}

function tcgAnswered(a, onFail) {
  if (!a.ok) {
    var why = (a.out && a.out.error) || 'That was not accepted.';
    if (onFail) { onFail.textContent = why; onFail.hidden = false; } else settingsSay(why, 'bad');
    return false;
  }
  settingsSay(a.out.said || '', 'good');
  tcgDraw();
  return true;
}

/* The presses of the Grants page, as the page loads; app/runs.js calls it where this code used to run. */
function grantsStart() {
  $('tcGList').addEventListener('click', function (e) {
    var row = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('.tc-row'));
    if (!row) return;
    var key = row.dataset.key || '';
    if (TCG.open === key && !TCG.fresh) { TCG.open = ''; tcgDraw(); return; }
    tcgOpen(key, false);
  });
  $('tcGClose').addEventListener('click', function () { TCG.open = ''; TCG.fresh = false; tcgDraw(); });
  $('tcGForm').addEventListener('submit', function (e) {
    e.preventDefault();
    if (TCG.busy) return;
    var g = TCG.fresh ? null : tcgGrant(TCG.open);
    if (!TCG.fresh && !g) return;
    if (!g) return;
    var body = { act: 'save', key: g.key, name: $('tcGName').value,
      title: $('tcGTitle').value, description: $('tcGDesc').value };
    if (!g || g.movable) body.parent = $('tcGParent').value;
    var before = g ? g.revision : 0;
    TCG.busy = true;
    $('tcGSave').disabled = true;
    tcgPost(body).then(function (a) {
      TCG.busy = false;
      $('tcGSave').disabled = false;
      if (!a.ok) { tcgAnswered(a, $('tcGSaid')); return; }
      TCG.open = a.out.shown || TCG.open;
      TCG.fresh = false;
      if (document.activeElement && $('tcGForm').contains(document.activeElement)) /** @type {HTMLElement} */ (document.activeElement).blur();
      tcgAnswered(a);
      var now = tcgGrant(TCG.open);
      if (g && now && now.revision !== before) {
        // A few seconds to take it back, by putting the version before it back.
        var key = g.key;
        notify(a.out.said || 'Saved.', { tone: 'success', for: 9000, action: { label: 'Undo', run: function () {
          tcgPost({ act: 'undo', key: key, revision: before }).then(function (b) { TCG.open = key; tcgAnswered(b); });
        } } });
      }
    }).catch(function () {
      TCG.busy = false;
      $('tcGSave').disabled = false;
      $('tcGSaid').textContent = 'That could not be saved. Try again in a moment.';
      $('tcGSaid').hidden = false;
    });
  });
  $('tcGVersions').addEventListener('click', function (e) {
    var b = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('button[data-revision]'));
    var g = tcgGrant(TCG.open);
    if (!b || !g) return;
    tcgPost({ act: 'undo', key: g.key, revision: Number(b.dataset.revision) }).then(function (a) {
      tcgAnswered(a, $('tcGSaid'));
    });
  });
}

export { grantsStart, TCG_KEY, TCG, tcgLoad, tcgDraw };
