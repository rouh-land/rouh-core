/* Rouh's page, Settings: Trusted contacts. A person's own Telegram account on their page.
 *
 * Part of app/trusted_contacts.js until 1 January 2027, and run from there still: this
 * module runs just before it, after app/tasks.js, and at its top level only makes its own
 * variables. What it does to the page as the page loads is in `trustedTreeStart` and
 * `trustedStart` there.
 */
import 'app/tasks.js';
import { $, el } from 'app/helpers.js';
import { TC } from 'app/trusted_contacts_shared.js';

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

export { tcWhen, tcDrawTelegram };
