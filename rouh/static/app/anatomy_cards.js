/* Rouh's page, Settings: the person's own cards. Email signatures, Made by Rouh, My
 * contact card, Profile with the password, and Apple Contacts.
 *
 * Part of app/runs.js until 28 December 2026, and run from there still: this module runs
 * just before it, after app/tasks.js, and at its top level only makes its own variables.
 * What it does to the page as the page loads is in `cardsStart` and `appleStart`, which
 * app/runs.js calls at the place in its order where this code was. Other modules take
 * these names from app/runs.js.
 */
import 'app/tasks.js';
import { $ } from 'app/helpers.js';
import { ownName } from 'app/controls.js';
import { whenWords, settingsViewing, settingsSay } from 'app/runs.js';

// The Apple Contacts card's own state (GET /api/settings/apple). Made
// before app/runs.js runs, because Settings can be opened while the page is
// still being built - coming home from Google does it - and the card is
// drawn as part of opening it.
var APPLE = { data: null, editing: false, timer: null, tell: false };

/* ---------- Settings: Email signatures ----------
 *
 * The person's own two signatures, from GET /api/settings/signatures: one
 * for a new email and one for a reply or a forward (`rouh/signatures.py`).
 * Both are saved together by Save; an empty box is no signature. What comes
 * back from the save is what was kept, and the boxes are drawn from it. A
 * box typed in since is never written over by a read that lands late
 * (`edited`): that would save empty boxes over what was just typed.
 */

var SIG = { saving: false, edited: false };

function sigDraw(data) {
  $('sigNew').value = data.new || '';
  $('sigReply').value = data.reply || '';
}

function sigLoad() {
  if (typeof fetch !== 'function') return Promise.resolve();
  return fetch('/api/settings/signatures', { credentials: 'same-origin' })
    .then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      if (!r.ok) throw new Error('signatures ' + r.status);
      return r.json();
    })
    .then(function (data) {
      if (!data || SIG.saving || SIG.edited) return;
      sigDraw(data);
      $('sigSaid').textContent = '';
    })
    .catch(function () {
      $('sigSaid').textContent = 'The signatures could not be read from the server. ' +
        'Try again in a moment.';
    });
}

/* ---------- Settings: Made by Rouh ----------
 *
 * Two switches of the person's own, both off until they tick one (`rouh/made_by.py`): a quiet
 * line at the foot of what they share, and under their signature. Each is saved as it is
 * ticked, and what was kept is drawn back.
 */

function madeDraw(data) {
  $('madePages').checked = !!data.pages;
  $('madeMail').checked = !!data.mail;
  if (data.line) $('madeLine').textContent = data.line;
}

function madeSaid(data) {
  var on = [];
  if (data.pages) on.push('on pages you share');
  if (data.mail) on.push('under your emails');
  return on.length ? 'The line shows ' + on.join(' and ') + '.' : 'Both are off: nothing says where it came from.';
}

function madeLoad() {
  if (typeof fetch !== 'function') return Promise.resolve();
  return fetch('/api/settings/made-by', { credentials: 'same-origin' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (data) { if (data) madeDraw(data); })
    .catch(function () { /* the boxes stay as drawn: off */ });
}

/* ---------- Settings: My contact card ----------
 *
 * The one iCloud card whose emails are the person's own, from GET
 * /api/settings/my-card (`rouh/my_card.py`, `rouh/web/mycard.py`). Picked
 * by searching the iCloud contacts and pressing This is me; its emails are
 * added, changed and removed here, on the real card in iCloud. Nothing is
 * guessed: with no card picked only the account's address is the person's,
 * and the card says so in red until one is.
 */

var ME = { data: null, picking: false, busy: false, editing: '', timer: 0, asked: '', landAt: 0 };

function meEl(tag, cls, text) {
  var el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}

function meSaid(text, bad) {
  var p = $('meCardSaid');
  p.textContent = text || '';
  p.hidden = !text;
  p.classList.toggle('bad', !!bad);
}

function meLoad() {
  if (typeof fetch !== 'function') return Promise.resolve();
  return fetch('/api/settings/my-card', { credentials: 'same-origin' })
    .then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      if (!r.ok) throw new Error('my card ' + r.status);
      return r.json();
    })
    .then(function (data) {
      if (data && !ME.busy) { ME.data = data; meDraw(); }
      // How the addresses for shares stand on rouh.land now, asked as the page opens (at most once a minute).
      if (data && data.land && data.land.on && Date.now() - ME.landAt > 60000) { ME.landAt = Date.now(); meLandFresh(); }
    })
    .catch(function () {
      $('meCardNone').textContent = 'Your contact card could not be read from the server. Try again in a moment.';
      $('meCardNone').hidden = false;
    });
}

function meLandFresh() {
  fetch('/api/settings/my-card/land', { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (data) {
      if (!data || ME.busy) return;
      if (data.apple) { ME.data = data; meDraw(); }
      if (data.land_problem) meSaid(data.land_problem, true);
    })
    .catch(function () { /* drawn with what was kept */ });
}

function meDraw() {
  var d = ME.data;
  if (!d) return;
  var apple = d.apple || {};
  var ready = apple.on && apple.connected && !apple.needs_new_password;
  var chosen = d.chosen;
  var off = '';
  if (!apple.on) off = 'Apple Contacts are switched off on this server, so no card can be picked.';
  else if (!apple.connected) off = 'Connect Apple Contacts first, under Apple Contacts on the left, then pick your card here.';
  else if (apple.needs_new_password) off = 'iCloud stopped accepting the app-specific password. Enter a new one under Apple Contacts before changing your card.';
  else if (!apple.synced) off = 'Your iCloud contacts are still being fetched. Your card can be picked once they are here.';
  $('meCardOff').textContent = off;
  $('meCardOff').hidden = !off;

  // No card is a choice, said plainly; a card that was picked and has gone
  // from iCloud is not, and is said in red. Picking a card is never called
  // connecting it: connected is what a mailbox is (rouh/person_addresses.py).
  var none = '';
  var only = d.account ? 'only ' + d.account + ' counts as yours' : 'no address counts as yours';
  if (d.missing) none = 'The card you picked is no longer in your iCloud contacts. Until you pick your card again, ' + only + '.';
  else if (!chosen) none = 'No card picked. Your profile is yours alone, and for mail ' + only + '.';
  $('meCardNone').textContent = none;
  $('meCardNone').hidden = !none;
  $('meCardNone').classList.toggle('bad', !!d.missing);

  $('meCardChosenPart').hidden = !chosen;
  if (chosen) {
    $('meCardName').textContent = chosen.name || '(no name)';
    $('meCardOrg').textContent = chosen.organisation || '';
    $('meCardOrg').hidden = !chosen.organisation;
  }
  $('meCardAddForm').hidden = !(chosen && ready);
  // Searching for a card only once Pick (or Pick another card) is
  // pressed: picking is the person's choice, never a form waiting to be
  // filled in.
  var picking = ready && apple.synced && ME.picking;
  $('meCardPickPart').hidden = !picking;
  $('meCardPickActions').hidden = !picking;
  $('meCardPickAgain').hidden = !ready || picking;
  $('meCardConnectPart').hidden = !!chosen || picking || !(ready && apple.synced);
  meDrawAddresses(d, chosen, ready);
}

/* Every address of theirs as one list (personaddresses.js, the same rows
   their contact card draws): label, where it comes from, silo, and whether
   it is a mailbox connected to Rouh. An address on the picked card can be
   changed or taken off it here, on the real card in iCloud. */
function meDrawAddresses(d, chosen, ready) {
  var box = $('meCardAddresses');
  box.textContent = '';
  var data = d.addresses || { person: '', rows: (d.own || []).map(function (a) {
    return { address: a, label: '', source_said: a === d.account ? 'your Rouh account' : 'iCloud card' };
  }), silos: [] };
  if (!window.RouhAddresses) return;
  var onCard = {};
  ((chosen && chosen.emails) || []).forEach(function (one) {
    onCard[String(one.address || '').toLowerCase()] = one;
  });
  var list = window.RouhAddresses.list({
    data: data, title: 'Your email addresses', editable: !!data.person,
    // Addresses people can share with you (rouh/landemails.py): the component draws each row's
    // checkmark or Verify and, open here, the address to add with its silo.
    addOpen: true, addTitle: 'Addresses people can share with you', fresh: false,
    extra: function (row, li) {
      var one = onCard[String(row.address || '').toLowerCase()];
      if (!one) return;
      if (one.never) li.appendChild(meEl('p', 'pa-acts cal-can bad', 'Rouh\'s own address: never counted as yours.'));
      if (!ready) return;
      var acts = meEl('div', 'pa-acts', null);
      if (ME.editing && ME.editing === one.address) {
        var form = meEl('form', 'me-card-row', null);
        form.setAttribute('autocomplete', 'off');
        var input = /** @type {HTMLInputElement} */ (meEl('input', '', null));
        input.type = 'text';
        input.value = one.address;
        input.spellcheck = false;
        input.setAttribute('autocapitalize', 'off');
        input.setAttribute('inputmode', 'email');
        input.setAttribute('aria-label', 'Change ' + one.address + ' to');
        var save = meEl('button', 'ctl small primary', 'Save');
        save.type = 'submit';
        var cancel = meEl('button', 'ctl small', 'Cancel');
        cancel.type = 'button';
        cancel.addEventListener('click', function () { ME.editing = ''; meDraw(); });
        form.appendChild(input);
        form.appendChild(save);
        form.appendChild(cancel);
        form.addEventListener('submit', function (e) {
          e.preventDefault();
          var now = input.value.trim();
          if (!now || now.toLowerCase() === one.address.toLowerCase()) { ME.editing = ''; meDraw(); return; }
          // Its label goes with it, so the card keeps saying what it said.
          meWrite({ add: [{ address: now, label: one.label || '' }], remove: [one.address] },
            'Changing ' + one.address + ' to ' + now + ' in iCloud...');
        });
        acts.appendChild(form);
        setTimeout(function () { input.focus(); input.select(); }, 0);
      } else {
        var change = meEl('button', 'ctl small', 'Change');
        change.type = 'button';
        change.setAttribute('aria-label', 'Change ' + one.address + ' on your card');
        change.addEventListener('click', function () { ME.editing = one.address; meDraw(); });
        var remove = meEl('button', 'ctl small', 'Remove from card');
        remove.type = 'button';
        remove.setAttribute('aria-label', 'Remove ' + one.address + ' from your card');
        remove.addEventListener('click', function () {
          meWrite({ remove: [one.address] }, 'Removing ' + one.address + ' from your card in iCloud...');
        });
        acts.appendChild(change);
        acts.appendChild(remove);
      }
      li.appendChild(acts);
    }
  });
  box.appendChild(list);
  // On a Rouh that cannot use rouh.land for shares, why not, in one line.
  if (d.land && !d.land.on && d.land.why && data.me) box.appendChild(meEl('p', 'settings-note', d.land.why));
}

function mePost(url, body) {
  return fetch(url, {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }).then(function (r) {
    return r.json().then(function (out) { return { ok: r.ok, out: out || {} }; });
  });
}

function meButtons(on) {
  /** @type {NodeListOf<HTMLButtonElement>} */
  var buttons = document.querySelectorAll('#meCardChosenPart button, #meCardAddresses button, #meCardAddForm button');
  // The addresses for shares are drawn inside #meCardAddresses, so they are held with the rest.
  for (var i = 0; i < buttons.length; i++) buttons[i].disabled = !on;
}

function meWrite(change, doing) {
  if (ME.busy) return;
  ME.busy = true;
  meSaid(doing, false);
  meButtons(false);
  mePost('/api/settings/my-card/emails', change).then(function (answer) {
    ME.busy = false;
    meButtons(true);
    if (answer.out.apple) ME.data = answer.out;
    if (answer.ok) { ME.editing = ''; $('meCardAdd').value = ''; }
    meDraw();
    meSaid(answer.ok ? (answer.out.said || 'Saved to iCloud.')
      : (answer.out.error || 'Nothing was changed.'), !answer.ok);
  }).catch(function () {
    ME.busy = false;
    meButtons(true);
    meDraw();
    meSaid('That could not be saved. Nothing was changed. Try again in a moment.', true);
  });
}

function meSearch() {
  var q = $('meCardSearch').value.trim();
  var found = $('meCardFound');
  var said = $('meCardFoundSaid');
  ME.asked = q;
  if (!q) { found.textContent = ''; said.hidden = true; return; }
  fetch('/api/settings/my-card/search?q=' + encodeURIComponent(q), { credentials: 'same-origin' })
    .then(function (r) { return r.json(); })
    .then(function (out) {
      if (ME.asked !== q) return;
      found.textContent = '';
      var rows = (out && out.found) || [];
      said.textContent = out && out.error ? out.error
        : (rows.length ? '' : 'Nobody in your iCloud contacts matches "' + q + '".');
      said.hidden = !said.textContent;
      rows.forEach(function (one) {
        var li = meEl('li', 'me-card-email', null);
        var line = meEl('div', 'me-card-line', null);
        var words = meEl('div', 'me-card-words', null);
        words.appendChild(meEl('span', 'cal-name', one.name || '(no name)'));
        if (one.organisation) words.appendChild(meEl('span', 'cal-can', one.organisation));
        var emails = (one.emails || []).map(function (e) { return e.address; }).join(', ');
        words.appendChild(meEl('span', 'cal-id mono', emails || 'No emails on this card'));
        line.appendChild(words);
        var pick = meEl('button', 'ctl small primary', 'This is me');
        pick.type = 'button';
        pick.setAttribute('aria-label', 'This is me: ' + (one.name || one.id));
        pick.addEventListener('click', function () { mePick(one.id); });
        var acts = meEl('div', 'me-card-acts', null);
        acts.appendChild(pick);
        line.appendChild(acts);
        li.appendChild(line);
        found.appendChild(li);
      });
    })
    .catch(function () {
      said.textContent = 'The contacts could not be searched just now. Try again in a moment.';
      said.hidden = false;
    });
}

function mePick(id) {
  if (ME.busy) return;
  ME.busy = true;
  mePost('/api/settings/my-card', { contact_id: id }).then(function (answer) {
    ME.busy = false;
    if (answer.out.apple) ME.data = answer.out;
    if (answer.ok) {
      ME.picking = false;
      $('meCardSearch').value = '';
      $('meCardFound').textContent = '';
      $('meCardFoundSaid').hidden = true;
    }
    meDraw();
    meSaid(answer.ok ? answer.out.said : '', false);
    if (answer.ok) profLoad();
    if (!answer.ok) {
      $('meCardFoundSaid').textContent = answer.out.error || 'That card was not picked.';
      $('meCardFoundSaid').hidden = false;
    }
  }).catch(function () {
    ME.busy = false;
    $('meCardFoundSaid').textContent = 'That card could not be picked just now. Try again in a moment.';
    $('meCardFoundSaid').hidden = false;
  });
}

/* ---------- Settings: Profile ----------
 *
 * The person's own profile, opened by Edit behind their name
 * (fr_02048b1ef832), from GET /api/settings/profile (`rouh/profile.py`):
 * their name, a nickname, the email they sign in with, a few words about
 * themselves, and the password. While their name follows the contact card
 * connected above, the two name boxes show the card's and cannot be typed in.
 */

var PROF = { data: null, busy: false };

function profSaid(id, text, bad) {
  var p = $(id);
  p.textContent = text || '';
  p.hidden = !text;
  p.classList.toggle('bad', !!bad);
}

function profLoad() {
  if (typeof fetch !== 'function') return Promise.resolve();
  return fetch('/api/settings/profile', { credentials: 'same-origin' })
    .then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      if (!r.ok) throw new Error('profile ' + r.status);
      return r.json();
    })
    .then(function (data) { if (data && !PROF.busy) { PROF.data = data; profDraw(true); } })
    .catch(function () { profSaid('profSaid', 'Your profile could not be read from the server. Try again in a moment.', true); });
}

/** What the profile calls the person at the foot of the navigation. @param {any} d */
function profOwnName(d) {
  var full = [d.first_name, d.last_name].filter(Boolean).join(' ');
  return d.nickname || full || d.username || '';
}

/** @param {boolean} fields whether the boxes are filled in again, or only what is read from them */
function profDraw(fields) {
  var d = PROF.data;
  if (!d) return;
  var following = !!(d.card && d.follow_card);
  if (fields) {
    /** @type {HTMLInputElement} */ ($('profFirst')).value = d.first_name || '';
    /** @type {HTMLInputElement} */ ($('profLast')).value = d.last_name || '';
    /** @type {HTMLInputElement} */ ($('profNick')).value = d.nickname || '';
    /** @type {HTMLSelectElement} */ ($('profPronouns')).value = d.pronouns || '';
  }
  // Who you are and your company: your own contact's, under Contact card (`profile.py`).
  if (fields) {
    /** @type {HTMLInputElement} */ ($('meCardCompany')).value = d.card_company || '';
    /** @type {HTMLTextAreaElement} */ ($('meCardAbout')).value = d.card_about || '';
  }
  $('meCardAboutPart').hidden = !d.card_contact;
  $('meCardCompanyHelp').textContent = d.card_icloud
    ? 'What Rouh calls your company. It is your iCloud card\u2019s company, so a change reaches your phone too.'
    : 'What Rouh calls your company: a company, or whatever says who you are.';
  /** @type {HTMLInputElement} */ ($('profFirst')).readOnly = following;
  /** @type {HTMLInputElement} */ ($('profLast')).readOnly = following;
  $('profFromCard').textContent = following
    ? 'Your name comes from your contact card, ' + (d.card.name || 'below') + '. To type your own, turn off keeping it in step, under Contact card.'
    : '';
  $('profFromCard').hidden = !following;
  /** @type {HTMLInputElement} */ ($('pwUser')).value = d.username || '';
  /** @type {HTMLInputElement} */ ($('profFollow')).checked = !!d.follow_card;
  $('pwCurrentField').hidden = !d.has_password;
  $('pwSave').textContent = d.has_password ? 'Change password' : 'Set a password';
  ownName(profOwnName(d));
}

/** @param {Object<string, any>} body @param {string} button @param {string} said @param {boolean} refill */
function profSave(body, button, said, refill) {
  PROF.busy = true;
  if (button) /** @type {HTMLButtonElement} */ ($(button)).disabled = true;
  mePost('/api/settings/profile', body).then(function (answer) {
    PROF.busy = false;
    if (button) /** @type {HTMLButtonElement} */ ($(button)).disabled = false;
    if (answer.out.username) PROF.data = answer.out;
    // A refusal leaves what was typed in the boxes, to put right.
    profDraw(answer.ok && (refill || !button));
    profSaid(said, answer.ok ? answer.out.said : (answer.out.error || 'Nothing was changed.'), !answer.ok);
  }).catch(function () {
    PROF.busy = false;
    if (button) /** @type {HTMLButtonElement} */ ($(button)).disabled = false;
    profSaid(said, 'That could not be saved. Nothing was changed. Try again in a moment.', true);
  });
}

/* ---------- Settings: Apple Contacts ----------
 *
 * Each person's own iCloud address book, from GET /api/settings/apple. There
 * is no organisation half: iCloud needs no app registered anywhere.
 *
 * The app-specific password goes one way, like Google's client secret. It is
 * typed, posted once to be checked against iCloud, and wiped out of the box
 * whatever the answer; the server keeps it only if iCloud accepted it, and
 * never sends it back. What comes back is the Apple ID, how many contacts
 * there are, and when the last sync finished and what it changed.
 *
 * A sync runs in the background on the server, straight after a password is
 * accepted and whenever Sync now is pressed. While one is running the card
 * asks again every second and a half, and says what it did when it ends.
 */

function appleLoad() {
  if (typeof fetch !== 'function') return Promise.resolve();
  return fetch('/api/settings/apple', { credentials: 'same-origin' })
    .then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      if (r.status === 503) return r.json().then(function (out) { return { off: out.error }; });
      if (!r.ok) throw new Error('apple ' + r.status);
      return r.json();
    })
    .then(function (data) {
      if (!data) return;
      APPLE.data = data;
      appleDraw();
    })
    .catch(function () {
      $('appleTrouble').textContent = 'Apple Contacts could not be read from the server. Try again in a moment.';
      $('appleTrouble').hidden = false;
    });
}

function appleChanged(n) {
  n = n || 0;
  return n === 1 ? '1 card changed' : n + ' cards changed';
}

function appleDraw() {
  var d = APPLE.data;
  if (!d) return;
  clearTimeout(APPLE.timer);
  if (d.off) {
    $('appleNotConnected').textContent = d.off;
    $('appleSetup').hidden = true;
    return;
  }
  var c = d.connection || {};
  var connected = !!c.connected;
  var revoked = !!c.needs_new_password;
  $('appleNotConnected').hidden = connected;
  $('appleState').hidden = !connected;
  $('appleActions').hidden = !connected;
  if (connected) {
    $('appleAccount').textContent = c.apple_id || '';
    $('appleWhen').textContent = whenWords(c.connected_at);
    $('appleCount').textContent = c.last_sync_at ? String(c.contacts)
      : (d.syncing ? 'counting…' : '-');
    $('appleSynced').textContent = d.syncing ? 'Syncing now…'
      : (c.last_sync_at ? whenWords(c.last_sync_at) + ', ' + appleChanged(c.last_sync_changed)
                        : 'Not yet');
  }
  // Two kinds of trouble, told apart: iCloud refusing the password, which
  // only a new one fixes, and a sync that could not finish this time, which
  // the next one may well.
  var trouble = '';
  // Not revoked: sealed under a key this server does not have, so iCloud
  // was never asked and must not be blamed.
  var unreadable = 'Rouh cannot open the stored app-specific password with this server\'s '
    + 'encryption key, so it has to be entered again below.';
  if (connected && revoked && c.unreadable) {
    trouble = unreadable;
  } else if (connected && revoked) {
    // What happened, as it was kept: when iCloud refused and during what. Never a guess
    // about why (`apple_contacts.refused_said`).
    trouble = (c.last_error || ('iCloud refused the app-specific password'
      + (c.last_attempt_at ? ' on ' + whenWords(c.last_attempt_at) : '') + '.'))
      + ' Until then Rouh can still look people up in its copy, but not change them.';
  } else if (connected && c.suspected) {
    // Refused once, or not yet across two syncs: retrying, and reads go on from the copy.
    trouble = c.last_error || 'iCloud refused Rouh just now, and Rouh is retrying.';
  } else if (connected && c.last_error && c.last_attempt_at >= c.last_sync_at) {
    trouble = 'The last sync did not finish: ' + c.last_error;
  }
  $('appleTrouble').textContent = trouble;
  $('appleTrouble').hidden = !trouble;
  // The request iCloud refused last, while the refusals are what the page is about.
  var seen = (connected && (revoked || c.suspected) && !c.unreadable) ? c.last_incident : null;
  var incident = '';
  if (seen) {
    var heads = Object.keys(seen.headers || {}).map(function (k) { return k + ': ' + seen.headers[k]; });
    incident = 'Last refusal, ' + whenWords(seen.at) + (seen.part ? ', during ' + seen.part : '') + ': '
      + (seen.method || 'a request') + ' ' + (seen.host || '') + (seen.path || '')
      + (seen.status ? ' answered ' + seen.status : '')
      + (heads.length ? ' (' + heads.join('; ') + ')' : '') + '.';
  }
  $('appleIncident').textContent = incident;
  $('appleIncident').hidden = !incident;
  $('appleSync').disabled = !!d.syncing || revoked;
  $('appleSync').textContent = d.syncing ? 'Syncing…' : 'Sync now';
  $('appleReplace').hidden = revoked;

  var form = !connected || revoked || APPLE.editing;
  $('appleSetup').hidden = !form;
  $('appleCancel').hidden = !(connected && !revoked);
  $('appleConnect').disabled = false;
  $('appleConnect').textContent = connected ? 'Check and save' : 'Connect';
  if (!$('appleId').value) $('appleId').value = (c.apple_id || d.suggested_apple_id || '');

  if (d.syncing && settingsViewing()) {
    APPLE.timer = setTimeout(appleLoad, 1500);
  } else if (APPLE.tell) {
    APPLE.tell = false;
    if (revoked && c.unreadable) {
      settingsSay(unreadable, 'bad');
    } else if (revoked) {
      settingsSay('iCloud did not accept the app-specific password this time. Enter a new one below.', 'bad');
    } else if (c.last_error && c.last_attempt_at >= c.last_sync_at) {
      settingsSay('The sync from iCloud did not finish: ' + c.last_error, 'bad');
    } else if (c.last_sync_at) {
      settingsSay('Synced from iCloud: ' + c.contacts + ' contacts, ' + appleChanged(c.last_sync_changed) + '.', 'good');
    }
  }
}

/* The presses of the signatures, Made by Rouh, the contact card and the profile, as the page loads; app/runs.js calls it where this code used to run. */
function cardsStart() {
  ['sigNew', 'sigReply'].forEach(function (id) {
    $(id).addEventListener('input', function () { SIG.edited = true; });
  });
  $('sigForm').addEventListener('submit', function (e) {
    e.preventDefault();
    if (SIG.saving) return;
    SIG.saving = true;
    $('sigSave').disabled = true;
    $('sigSaid').textContent = 'Saving...';
    fetch('/api/settings/signatures', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ 'new': $('sigNew').value, reply: $('sigReply').value }),
    }).then(function (r) {
      return r.json().then(function (out) { return { ok: r.ok, out: out }; });
    }).then(function (answer) {
      SIG.saving = false;
      $('sigSave').disabled = false;
      if (!answer.ok) {
        $('sigSaid').textContent = answer.out.error || 'That was not saved.';
        return;
      }
      SIG.edited = false;
      sigDraw(answer.out);
      var none = [];
      if (!answer.out.new) none.push('new emails');
      if (!answer.out.reply) none.push('replies and forwards');
      $('sigSaid').textContent = 'Saved.' + (none.length
        ? ' No signature on ' + none.join(' or ') + '.' : '');
    }).catch(function () {
      SIG.saving = false;
      $('sigSave').disabled = false;
      $('sigSaid').textContent = 'That could not be saved. Try again in a moment.';
    });
  });
  [['madePages', 'pages'], ['madeMail', 'mail']].forEach(function (pair) {
    $(pair[0]).addEventListener('change', function () {
      var box = $(pair[0]), sent = {};
      sent[pair[1]] = box.checked;
      $('madeSaid').textContent = 'Saving...';
      fetch('/api/settings/made-by', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(sent),
      }).then(function (r) {
        if (!r.ok) throw new Error('made-by ' + r.status);
        return r.json();
      }).then(function (data) {
        madeDraw(data);
        $('madeSaid').textContent = 'Saved. ' + madeSaid(data);
      }).catch(function () {
        box.checked = !box.checked;
        $('madeSaid').textContent = 'That could not be saved. Try again in a moment.';
      });
    });
  });
  $('meCardAddForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var address = $('meCardAdd').value.trim();
    if (!address) { meSaid('Type the address to add.', true); return; }
    meWrite({ add: [{ address: address, label: 'other' }] },
      'Adding ' + address + ' to your card in iCloud...');
  });
  $('meCardSearchForm').addEventListener('submit', function (e) {
    e.preventDefault();
    clearTimeout(ME.timer);
    meSearch();
  });
  $('meCardSearch').addEventListener('input', function () {
    clearTimeout(ME.timer);
    ME.timer = setTimeout(meSearch, 250);
  });
  $('meCardPickAgain').addEventListener('click', function () {
    ME.picking = true;
    meSaid('', false);
    meDraw();
    $('meCardSearch').focus();
  });
  $('meCardPickCancel').addEventListener('click', function () {
    ME.picking = false;
    meDraw();
  });
  $('meCardForget').addEventListener('click', function () {
    if (ME.busy) return;
    ME.busy = true;
    mePost('/api/settings/my-card', { forget: true }).then(function (answer) {
      ME.busy = false;
      if (answer.out.apple) ME.data = answer.out;
      ME.picking = false;
      ME.editing = '';
      meDraw();
      meSaid('', false);
      profLoad();
    }).catch(function () { ME.busy = false; });
  });
  $('meCardConnect').addEventListener('click', function () {
    ME.picking = true;
    meSaid('', false);
    meDraw();
    $('meCardSearch').focus();
  });
  $('profForm').addEventListener('submit', function (e) {
    e.preventDefault();
    if (PROF.busy) return;
    var body = {
      nickname: /** @type {HTMLInputElement} */ ($('profNick')).value,
      pronouns: /** @type {HTMLSelectElement} */ ($('profPronouns')).value
    };
    if (!(PROF.data && PROF.data.card && PROF.data.follow_card)) {
      body.first_name = /** @type {HTMLInputElement} */ ($('profFirst')).value;
      body.last_name = /** @type {HTMLInputElement} */ ($('profLast')).value;
    }
    profSave(body, 'profSave', 'profSaid', true);
  });
  // Who you are and your company, kept on your own contact (`profile.py`, `people.People.me`).
  $('meCardAboutForm').addEventListener('submit', function (e) {
    e.preventDefault();
    if (PROF.busy) return;
    profSave({ card_company: /** @type {HTMLInputElement} */ ($('meCardCompany')).value,
               card_about: /** @type {HTMLTextAreaElement} */ ($('meCardAbout')).value },
             'meCardAboutSave', 'meCardAboutSaid', true);
  });
  $('profFollow').addEventListener('change', function () {
    profSave({ follow_card: /** @type {HTMLInputElement} */ ($('profFollow')).checked }, '', 'meCardSaid', false);
  });
  $('pwForm').addEventListener('submit', function (e) {
    e.preventDefault();
    if (PROF.busy) return;
    var boxes = ['pwCurrent', 'pwNew', 'pwAgain'].map(function (id) { return /** @type {HTMLInputElement} */ ($(id)); });
    PROF.busy = true;
    /** @type {HTMLButtonElement} */ ($('pwSave')).disabled = true;
    mePost('/api/settings/profile/password', { current: boxes[0].value, 'new': boxes[1].value, again: boxes[2].value })
      .then(function (answer) {
        PROF.busy = false;
        /** @type {HTMLButtonElement} */ ($('pwSave')).disabled = false;
        if (answer.ok) {
          boxes.forEach(function (b) { b.value = ''; });
          if (PROF.data) { PROF.data.has_password = true; profDraw(false); }
        }
        profSaid('pwSaid', answer.ok ? answer.out.said : (answer.out.error || 'The password was not changed.'), !answer.ok);
      }).catch(function () {
        PROF.busy = false;
        /** @type {HTMLButtonElement} */ ($('pwSave')).disabled = false;
        profSaid('pwSaid', 'The password could not be changed just now. Try again in a moment.', true);
      });
  });
}

/* The presses of the Apple Contacts card, as the page loads; app/runs.js calls it where this code used to run. */
function appleStart() {
  $('appleForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var said = $('appleSaid');
    said.hidden = true;
    var body = JSON.stringify({
      apple_id: $('appleId').value.trim(),
      app_password: $('applePassword').value,
    });
    // Out of the box before the answer comes back, whatever it is.
    $('applePassword').value = '';
    $('appleConnect').disabled = true;
    $('appleConnect').textContent = 'Checking with iCloud…';
    fetch('/api/settings/apple', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: body,
    }).then(function (r) {
      return r.json().then(function (out) { return { ok: r.ok, out: out }; });
    }).then(function (answer) {
      if (answer.out && answer.out.connection) APPLE.data = answer.out;
      if (!answer.ok) {
        appleDraw();
        said.textContent = answer.out.error || 'That was not accepted.';
        said.hidden = false;
        return;
      }
      APPLE.editing = false;
      APPLE.tell = true;
      settingsSay(answer.out.said || 'iCloud accepted it.', 'good');
      appleDraw();
    }).catch(function () {
      $('appleConnect').disabled = false;
      $('appleConnect').textContent = 'Connect';
      said.textContent = 'That could not be checked. Try again in a moment.';
      said.hidden = false;
    });
  });
  $('appleReplace').addEventListener('click', function () {
    APPLE.editing = true;
    $('appleSaid').hidden = true;
    appleDraw();
    $('applePassword').focus();
  });
  $('appleCancel').addEventListener('click', function () {
    APPLE.editing = false;
    $('applePassword').value = '';
    $('appleSaid').hidden = true;
    appleDraw();
  });
  $('appleSync').addEventListener('click', function () {
    $('appleSync').disabled = true;
    fetch('/api/settings/apple/sync', { method: 'POST', credentials: 'same-origin' })
      .then(function (r) {
        return r.json().then(function (out) { return { ok: r.ok, out: out }; });
      })
      .then(function (answer) {
        if (answer.out && answer.out.connection) APPLE.data = answer.out;
        if (!answer.ok) {
          settingsSay(answer.out.error || 'The sync could not be started.', 'bad');
        } else {
          APPLE.tell = true;
          settingsSay('Syncing with iCloud…', null);
        }
        appleDraw();
      })
      .catch(function () {
        $('appleSync').disabled = false;
        settingsSay('The sync could not be started. Try again in a moment.', 'bad');
      });
  });
  $('appleDisconnect').addEventListener('click', function () {
    $('appleDisconnect').disabled = true;
    fetch('/api/settings/apple/disconnect', { method: 'POST', credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (out) {
        $('appleDisconnect').disabled = false;
        APPLE.editing = false;
        if (out && out.connection) APPLE.data = out;
        settingsSay('Apple Contacts are disconnected. The password and Rouh\'s copy of your contacts are gone; nothing in iCloud was touched.', null);
        appleDraw();
      })
      .catch(function () {
        $('appleDisconnect').disabled = false;
        settingsSay('Apple Contacts could not be disconnected. Try again in a moment.', 'bad');
      });
  });
}

export { cardsStart, appleStart, APPLE, sigLoad, madeLoad, meLoad, profLoad, appleLoad };
