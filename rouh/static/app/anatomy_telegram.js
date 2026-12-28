/* Rouh's page, Settings: Rouh's Telegram bot, and the person's own Telegram account.
 *
 * Part of app/runs.js until 28 December 2026, and run from there still: this module runs
 * just before it, after app/tasks.js, and at its top level only makes its own variables.
 * What it does to the page as the page loads is in `telegramStart`, which app/runs.js
 * calls at the place in its order where this code was. Other modules take these names
 * from app/runs.js.
 */
import 'app/tasks.js';
import { $ } from 'app/helpers.js';
import { settingsSay, whenWords } from 'app/runs.js';

// The Telegram account card's (GET /api/settings/telegram-account). `again` is
// Start again pressed on a login that is waiting for a code or a password: the
// first form, whatever the server holds.
var TGACC = { data: null, again: false };

// Rouh's Telegram bot card's (GET /api/settings/keys, its telegram service). `changing` is
// Change bot pressed: the form shown over a bot that is already set.
var TGBOT = { data: null, changing: false };

/* ---------- Settings: Rouh's Telegram bot ----------
 *
 * The bot Rouh writes to the phone with, kept the way every key of a service
 * is (`rouh/service_keys.py`, Settings, Keys): typed here and posted once,
 * straight to Rouh's core, which checks it with Telegram, keeps it sealed and
 * uses it at once. The token is wiped out of its box as it is sent, whatever
 * the answer, and never comes back: the card is told that one is set, its
 * last four, the chat, and what Telegram said when it was checked.
 */

function tgBotService(data) {
  var found = null;
  ((data && data.services) || []).forEach(function (sv) { if (sv.id === 'telegram') found = sv; });
  return found;
}

/** @returns {any} */
function tgBotField(sv, name) {
  var found = null;
  ((sv && sv.fields) || []).forEach(function (f) { if (f.name === name) found = f; });
  return found || {};
}

function tgBotLoad() {
  if (typeof fetch !== 'function') return Promise.resolve();
  return fetch('/api/settings/keys', { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      if (!r.ok) throw new Error('keys ' + r.status);
      return r.json();
    })
    .then(function (data) {
      if (!data) return;
      TGBOT.data = data;
      tgBotDraw();
    })
    .catch(function () {
      $('tgBotCard').hidden = false;
      $('tgBotTrouble').textContent = 'Rouh\'s bot could not be read from the server. Try again in a moment.';
      $('tgBotTrouble').hidden = false;
    });
}

function tgBotDraw() {
  var d = TGBOT.data;
  if (!d) return;
  var sv = tgBotService(d);
  $('tgBotCard').hidden = !sv;
  if (!sv) return;
  var token = tgBotField(sv, 'ROUH_TELEGRAM_BOT_TOKEN');
  var chat = tgBotField(sv, 'ROUH_TELEGRAM_CHAT_ID');
  var set = !!sv.set;
  var check = sv.check || {};
  $('tgBotNone').hidden = set;
  $('tgBotState').hidden = !set;
  $('tgBotActions').hidden = !set || !d.admin;
  $('tgBotRemove').hidden = token.source !== 'page';
  if (set) {
    var named = /@([A-Za-z0-9_]+)/.exec(check.said || '');
    $('tgBotName').textContent = named ? '@' + named[1] : 'Token ending ' + (token.last4 || '…');
    $('tgBotChat').textContent = chat.value || '-';
    $('tgBotFrom').textContent = token.source === 'page'
      ? 'Here' + (token.saved ? ', ' + token.saved : '')
      : 'In the settings file this Rouh was installed with. Setting a bot here replaces it.';
  }
  var trouble = '';
  if (check.ok === false) trouble = 'The last check failed: ' + check.said;
  $('tgBotTrouble').textContent = trouble;
  $('tgBotTrouble').hidden = !trouble;
  var showForm = d.admin && (!set || TGBOT.changing);
  $('tgBotSetup').hidden = !showForm;
  $('tgBotSetupHead').textContent = set ? 'Set another bot' : 'Set your bot';
  $('tgBotCancel').hidden = !set;
  $('tgBotSave').disabled = false;
  $('tgBotSave').textContent = 'Save';
}

function tgBotPost(path, body) {
  return fetch(path, {
    method: 'POST', credentials: 'same-origin', cache: 'no-store',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then(function (r) {
    return r.json().then(function (out) { return { ok: r.ok, out: out || {} }; });
  });
}

/* ---------- Settings: Telegram account ----------
 *
 * The person's own Telegram account, which opens a group for each fork made
 * on Telegram (`rouh/telegram_account.py`). A login is three forms at most,
 * one at a time, and the server says which it is waiting for: the app and
 * the phone number, the code Telegram sends, and the two-step verification
 * password. The API hash, the code and the password are wiped out of their
 * boxes as they are sent, whatever the answer; nothing secret comes back.
 */

function tgLoad() {
  if (typeof fetch !== 'function') return Promise.resolve();
  return fetch('/api/settings/telegram-account', { credentials: 'same-origin' })
    .then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      if (r.status === 503) return r.json().then(function (out) { return { off: out.error }; });
      if (!r.ok) throw new Error('telegram account ' + r.status);
      return r.json();
    })
    .then(function (data) {
      if (!data) return;
      TGACC.data = data;
      tgDraw();
    })
    .catch(function () {
      $('tgTrouble').textContent = 'The Telegram account could not be read from the server. Try again in a moment.';
      $('tgTrouble').hidden = false;
    });
}

function tgDraw() {
  var d = TGACC.data;
  if (!d) return;
  if (d.off) {
    $('tgNotConnected').textContent = d.off;
    $('tgSetup').hidden = true;
    return;
  }
  var a = d.account || {};
  var connected = !!a.connected;
  $('tgNotConnected').hidden = connected;
  $('tgState').hidden = !connected;
  $('tgActions').hidden = !connected;
  if (connected) {
    $('tgName').textContent = a.name || 'Your account';
    $('tgPhone').textContent = a.phone_hint || '-';
    $('tgWhen').textContent = whenWords(a.connected_at);
  }
  var trouble = '';
  if (a.unreadable) {
    trouble = 'Rouh cannot open the stored Telegram session with this server\'s encryption key, so connect the account again below.';
  }
  $('tgTrouble').textContent = trouble;
  $('tgTrouble').hidden = !trouble;
  // Which form: none once connected, else the step the login waits for.
  var step = connected ? '' : (TGACC.again ? 'start' : (a.state === 'code' || a.state === 'password' ? a.state : 'start'));
  $('tgSetup').hidden = connected;
  $('tgStartForm').hidden = step !== 'start';
  $('tgCodeForm').hidden = step !== 'code';
  $('tgPasswordForm').hidden = step !== 'password';
  $('tgGuide').hidden = step !== 'start';
  $('tgSend').disabled = false;
  $('tgSend').textContent = 'Send code';
  $('tgConnect').disabled = false;
  $('tgConnect').textContent = 'Connect';
  $('tgPasswordGo').disabled = false;
  $('tgPasswordGo').textContent = 'Connect';
  if (step === 'start' && !$('tgApiId').value && a.api_id) $('tgApiId').value = String(a.api_id);
}

// One POST of the login, and what to do with its answer: the next form, or
// the words it came back with under the form it was sent from.
function tgPost(path, body, button, busy, saidId) {
  var said = $(saidId);
  said.hidden = true;
  button.disabled = true;
  button.textContent = busy;
  return fetch(path, {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then(function (r) {
    return r.json().then(function (out) { return { ok: r.ok, out: out }; });
  }).then(function (answer) {
    if (answer.out && answer.out.account) TGACC.data = answer.out;
    tgDraw();
    if (!answer.ok) {
      said.textContent = (answer.out && answer.out.error) || 'That was not accepted.';
      said.hidden = false;
      return false;
    }
    settingsSay(answer.out.said || '', (answer.out.account || {}).connected ? 'good' : null);
    return true;
  }).catch(function () {
    tgDraw();
    said.textContent = 'Telegram could not be asked. Try again in a moment.';
    said.hidden = false;
    return false;
  });
}

/* The presses of both Telegram cards, as the page loads; app/runs.js calls it where this code used to run. */
function telegramStart() {
  $('tgBotForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var said = $('tgBotSaid');
    var values = { ROUH_TELEGRAM_BOT_TOKEN: $('tgBotToken').value.trim(),
                   ROUH_TELEGRAM_CHAT_ID: $('tgBotChatId').value.trim() };
    // The token leaves the page with this one request and is not kept in it.
    $('tgBotToken').value = '';
    said.hidden = true;
    $('tgBotSave').disabled = true;
    $('tgBotSave').textContent = 'Checking with Telegram…';
    tgBotPost('/api/settings/keys/save', { service: 'telegram', values: values }).then(function (answer) {
      values = null;
      var out = answer.out;
      if (out.services) TGBOT.data = out;
      if (answer.ok) {
        TGBOT.changing = false;
        $('tgBotChatId').value = '';
      }
      tgBotDraw();
      if (!answer.ok) {
        said.textContent = out.error || 'That was not accepted.';
        said.hidden = false;
        $('tgBotToken').focus();
        return;
      }
      settingsSay((out.said || 'Rouh\'s bot is set.') + ' Rouh reads what you write there within half a minute, with nothing to restart.', 'good');
    }).catch(function () {
      values = null;
      tgBotDraw();
      said.textContent = 'Rouh could not be reached. Try again in a moment.';
      said.hidden = false;
    });
  });
  $('tgBotChange').addEventListener('click', function () {
    TGBOT.changing = true;
    tgBotDraw();
    $('tgBotToken').focus();
  });
  $('tgBotCancel').addEventListener('click', function () {
    TGBOT.changing = false;
    $('tgBotToken').value = '';
    $('tgBotChatId').value = '';
    $('tgBotSaid').hidden = true;
    tgBotDraw();
  });
  $('tgBotRemove').addEventListener('click', function () {
    $('tgBotRemove').disabled = true;
    tgBotPost('/api/settings/keys/remove', { service: 'telegram' })
      .then(function (answer) {
        $('tgBotRemove').disabled = false;
        if (answer.out.services) TGBOT.data = answer.out;
        TGBOT.changing = false;
        var sv = tgBotService(TGBOT.data);
        settingsSay(sv && sv.set
          ? 'The bot set here is removed. The one in the settings file this Rouh was installed with is used again.'
          : 'Rouh\'s bot is removed. Nothing reaches your phone until you set one again.', null);
        tgBotDraw();
      })
      .catch(function () {
        $('tgBotRemove').disabled = false;
        settingsSay('The bot could not be removed. Try again in a moment.', 'bad');
      });
  });
  $('tgStartForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var body = {
      api_id: $('tgApiId').value.trim(),
      api_hash: $('tgApiHash').value.trim(),
      phone: $('tgPhoneNumber').value.trim(),
    };
    $('tgApiHash').value = '';
    TGACC.again = false;
    tgPost('/api/settings/telegram-account', body, $('tgSend'), 'Asking Telegram…', 'tgStartSaid')
      .then(function (ok) { if (ok) $('tgCode').focus(); });
  });
  $('tgCodeForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var body = { code: $('tgCode').value.trim() };
    $('tgCode').value = '';
    tgPost('/api/settings/telegram-account/code', body, $('tgConnect'), 'Checking with Telegram…', 'tgCodeSaid')
      .then(function (ok) {
        if (ok && !$('tgPasswordForm').hidden) $('tgPassword').focus();
      });
  });
  $('tgPasswordForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var body = { password: $('tgPassword').value };
    $('tgPassword').value = '';
    tgPost('/api/settings/telegram-account/password', body, $('tgPasswordGo'), 'Checking with Telegram…', 'tgPasswordSaid');
  });
  Array.prototype.forEach.call(document.querySelectorAll('.tg-again'), function (b) {
    b.addEventListener('click', function () {
      TGACC.again = true;
      $('tgCode').value = '';
      $('tgPassword').value = '';
      $('tgCodeSaid').hidden = true;
      $('tgPasswordSaid').hidden = true;
      tgDraw();
      $('tgApiHash').focus();
    });
  });
  $('tgDisconnect').addEventListener('click', function () {
    $('tgDisconnect').disabled = true;
    fetch('/api/settings/telegram-account/disconnect', { method: 'POST', credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (out) {
        $('tgDisconnect').disabled = false;
        if (out && out.account) TGACC.data = out;
        TGACC.again = false;
        settingsSay('Your Telegram account is disconnected: Rouh\'s session was logged out and forgotten. Forks made from now on live in the private chat with the bot.', null);
        tgDraw();
      })
      .catch(function () {
        $('tgDisconnect').disabled = false;
        settingsSay('The Telegram account could not be disconnected. Try again in a moment.', 'bad');
      });
  });
}

export { telegramStart, tgBotLoad, tgLoad };
