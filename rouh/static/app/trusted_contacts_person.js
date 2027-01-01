/* Rouh's page, Settings: Trusted contacts. One person's page: who they are, their levels,
 * your inbox, the silos they see and what happens beyond all that.
 *
 * Its other parts are beside it: the tree of tasks (app/trusted_contacts_tree.js), More
 * grants (app/trusted_contacts_calendars.js) and their Telegram
 * (app/trusted_contacts_telegram.js).
 *
 * Part of app/trusted_contacts.js until 1 January 2027, and run from there still: this
 * module runs just before it, after app/tasks.js, and at its top level only makes its own
 * variables. What it does to the page as the page loads is in `trustedTreeStart` and
 * `trustedStart` there.
 */
import 'app/tasks.js';
import { $, el, siloChip } from 'app/helpers.js';
import { TC, tcCheck } from 'app/trusted_contacts_shared.js';
import { tcDrawTree, tcLatelyDraw } from 'app/trusted_contacts_tree.js';
import { tcDrawTelegram } from 'app/trusted_contacts_telegram.js';
import { tcDrawMoreGrants } from 'app/trusted_contacts_calendars.js';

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

/* Ticking a level ticks the ones above it, and unticking one unticks the
   ones below. */
function tcSyncLevels(changed) {
  var levels = Array.prototype.slice.call($('tcLevels').querySelectorAll('input[name=level]'));
  var at = levels.indexOf(changed);
  if (changed && changed.checked) levels.slice(0, at).forEach(function (x) { x.checked = true; });
  if (changed && !changed.checked) levels.slice(at + 1).forEach(function (x) { x.checked = false; });
}

export { tcPicked, tcSyncInbox, tcDrawPerson, tcSyncLevels };
