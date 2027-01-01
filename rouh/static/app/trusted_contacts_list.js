/* Rouh's page, Settings: Trusted contacts. The list: a row for each person, and under it
 * the queues of Approvals and the time of its reminder.
 *
 * Part of app/trusted_contacts.js until 1 January 2027, and run from there still: this
 * module runs just before it, after app/tasks.js, and at its top level only makes its own
 * variables. What it does to the page as the page loads is in `trustedTreeStart` and
 * `trustedStart` there.
 */
import 'app/tasks.js';
import { $, el } from 'app/helpers.js';
import { anatomySection } from 'app/runs.js';
import { TC, tcPost, tcAnswered } from 'app/trusted_contacts_shared.js';

/* Where Trusted contacts is, from the gene manifests (`anatomySection`): Behaviour's since 4
   November 2026. */
function tcRoute() {
  var sec = anatomySection('trusted-contacts');
  return sec ? sec.section.route : '/anatomy';
}

function tcLevelName(key) {
  var levels = (TC.data && TC.data.levels) || [];
  for (var i = 0; i < levels.length; i++) if (levels[i].key === key) return levels[i].name;
  return key;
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

export { tcDrawList, tcDrawQueues };
