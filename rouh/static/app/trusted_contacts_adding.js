/* Rouh's page, Settings: Trusted contacts. Adding somebody: found in your contacts, typed
 * by hand, or asked for by address.
 *
 * Part of app/trusted_contacts.js until 1 January 2027, and run from there still: this
 * module runs just before it, after app/tasks.js, and at its top level only makes its own
 * variables. What it does to the page as the page loads is in `trustedTreeStart` and
 * `trustedStart` there.
 */
import 'app/tasks.js';
import { $, el } from 'app/helpers.js';
import { TC, tcPost, tcCheck, tcTicked, tcAnswered } from 'app/trusted_contacts_shared.js';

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

export { tcInboxPicks, tcDrawFound, tcAddAsked, tcAdd };
