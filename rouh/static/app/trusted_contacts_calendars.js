/* Rouh's page, Settings: Trusted contacts. More grants on a person's page: the grants
 * given one by one, the calendars picked under the ones that commit your time, and the
 * person's grants of their own.
 *
 * Part of app/trusted_contacts.js until 1 January 2027, and run from there still: this
 * module runs just before it, after app/tasks.js, and at its top level only makes its own
 * variables. What it does to the page as the page loads is in `trustedTreeStart` and
 * `trustedStart` there.
 */
import 'app/tasks.js';
import { $, el } from 'app/helpers.js';
import { settingsSay } from 'app/runs.js';
import { TC, tcPost, tcCheck, tcTicked, tcAnswered } from 'app/trusted_contacts_shared.js';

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

export { tcDrawMoreGrants, tcSyncCalendarGrant, tcCalendarsTicked, tcSyncMore, tcMoreTicked };
