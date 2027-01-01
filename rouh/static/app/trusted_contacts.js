/* Rouh's page, Settings: Trusted contacts. Reading the group, showing the list or one person,
 * and every press of it.
 *
 * Its parts are a module each since 1 January 2027: app/trusted_contacts_list.js, the list and
 * the queues; app/trusted_contacts_person.js, one person's page, with
 * app/trusted_contacts_tree.js, the tree of tasks they are given,
 * app/trusted_contacts_calendars.js, More grants and their calendars, and
 * app/trusted_contacts_telegram.js, their Telegram; app/trusted_contacts_adding.js, adding
 * somebody; and app/trusted_contacts_shared.js, what these share.
 * The Grants page inside it is app/trusted_contacts_grants.js.
 *
 * Part of app/runs.js until 28 December 2026, and run from there still: this module runs
 * just before it, after app/tasks.js, and at its top level only makes its own variables.
 * What it does to the page as the page loads is in `trustedTreeStart` and
 * `trustedStart`, which app/runs.js calls at the place in its order where this code was.
 * Other modules take these names from app/runs.js.
 */
import 'app/tasks.js';
import { $, el } from 'app/helpers.js';
import { addrTouch } from 'app/address.js';
import { SETTINGS, settingsPin, settingsSay, settingsOpen } from 'app/runs.js';
import { TCG_KEY, TCG, tcgDraw, tcgLoad } from 'app/trusted_contacts_grants.js';
import { TC, tcPost, tcPerson, tcTicked, tcAnswered } from 'app/trusted_contacts_shared.js';
import { tcDrawList, tcDrawQueues } from 'app/trusted_contacts_list.js';
import { tcPicked, tcSyncInbox, tcDrawPerson, tcSyncLevels } from 'app/trusted_contacts_person.js';
import { tcFold, tcReveal, tcRowPost } from 'app/trusted_contacts_tree.js';
import { tcWhen } from 'app/trusted_contacts_telegram.js';
import { tcSyncCalendarGrant, tcCalendarsTicked, tcSyncMore, tcMoreTicked } from 'app/trusted_contacts_calendars.js';
import { tcInboxPicks, tcDrawFound, tcAddAsked, tcAdd } from 'app/trusted_contacts_adding.js';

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

// A row, Back and Cancel are real links, so they open in a new tab too; an
// ordinary press moves within the page.
function tcLinkPress(e, id) {
  if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  settingsSay('');
  tcShow(id);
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
