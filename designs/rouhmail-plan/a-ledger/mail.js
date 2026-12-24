/* The mail and the name (moved here from app/runs.js on 24 December 2026, when Rouh Mail became a section of its own).
 *
 * The Rouh's own address on rouhmail.com, from GET /api/settings/rouh-address (`rouh/rouhmail.py`): rouh.land gives it
 * to a Connected Rouh once its owner has picked the name. Its mail is read and answered in Rmail (`rmailpage.js`); Check
 * for mail now asks rouh.land at once.
 *
 * Below the mail: what was never collected in time, with whether its sender was told, and the mail recovery key
 * (`rouh/rouhmail_key.py`), which opens the copies rouh.land keeps locked: shown to be saved, and typed on a new
 * machine to bring the mail back. The key is asked for only when shown, and dropped from the page when it is hidden
 * again. */

var RMAIL = { data: null, busy: false, key: null, back: false, asked: false, poll: 0 };

function rmailWhy(d) {
  if (d.state === 'off') return (d.said || 'Rouh\'s own email addresses are not switched on yet.') + ' Once rouh.land switches them on, you pick Rouh\'s address here.';
  if (d.state === 'alone') return 'Your Rouh is on its own, so it has no rouhmail.com address: that comes with a Connected Rouh.';
  if (d.state === 'disabled') return 'This installation has no rouhmail.com address.';
  if (d.state === 'trouble') return (d.said || 'rouh.land did not answer.') + (/by itself/.test(d.said || '') ? '' : ' Rouh asks again by itself.');
  if (d.state === 'none') return 'This Rouh has no owner yet.';
  return 'Rouh has not asked rouh.land for its address yet. Press Check for mail now to ask.';
}

function rmailDraw() {
  var d = RMAIL.data;
  if (!d) return;
  // While rouh.land is away, everything it last said and all the mail kept here still shows.
  var ready = d.state === 'ready' || (d.state === 'trouble' && !!(d.addresses || []).length);
  var choose = d.state === 'choose';
  if (d.state !== 'ready') PLAN.adding = false;
  $('rmailState').hidden = d.state === 'ready' || choose;
  $('rmailState').className = 'settings-note' + (d.state === 'trouble' ? ' bad' : '');
  $('rmailState').textContent = d.state === 'ready' || choose ? '' : rmailWhy(d);
  addressesDraw();
  planDraw();
  rnameDraw();
  rnameLooks();
  // An address that is off has nothing to wait for or look for.
  var on = ready && (d.addresses || []).some(function (a) { return a.standing !== 'cut'; });
  $('rmailCheck').disabled = RMAIL.busy || d.state === 'alone' || d.state === 'disabled' || d.state === 'none';
  $('rmailCheck').textContent = RMAIL.busy ? 'Looking...' : 'Check for mail now';
  $('rmailCheck').hidden = !on && (ready || choose);
  $('rmailInbox').hidden = !ready;
  $('rmailMail').hidden = choose || d.state === 'alone' || d.state === 'disabled' || d.state === 'none';
  if (!ready) {
    $('rmailMissed').hidden = true;
    $('rmailSafe').hidden = !choose;
    // On a new machine the mail of the lost one comes back before there is an address here.
    if (choose) rmailDrawSafe(d);
    return;
  }
  $('rmailLook').hidden = !on;
  $('rmailLook').textContent = (d.took_at ? 'Rouh last looked ' + rmailWhen(d.took_at) + '.' : 'Rouh looks every few minutes.')
    + (d.hold_days ? ' While it is switched off or offline, mail waits up to ' + d.hold_days + ' days, then the sender is told.' : '');
  rmailDrawMissed(d);
  rmailDrawSafe(d);
}

/* When, as short as it can be said: today is a time, this year has no year. @param {number} s */
function rmailWhen(s) {
  var at = new Date(s * 1000), now = new Date();
  var time = at.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
  if (at.toDateString() === now.toDateString()) return 'today, ' + time;
  return at.toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: at.getFullYear() === now.getFullYear() ? undefined : 'numeric' }) + ', ' + time;
}

/* The name before @rouhmail.com, which the owner picks, once and for good (Petar, 24 December 2026: "let
   people register names they like", "No changing ever for now", and later that day "Some suggestions" in a
   table: Rouh's nickname, the name in the web address, its first and its last, each free or not).
   rouh.land says whether a name is free, as it is typed and for each suggestion, and gives the address to
   whoever asks first, once the button, which names it whole, is pressed. Only what is in the box is ever
   made: a pressed suggestion goes into it first, and with nothing in it nothing is made. looks: what rouh.land said of each suggested name, by name. */
var RNAME = { seq: 0, timer: 0, look: null, taking: false, looks: {}, asked: '', away: '' };
var RNAME_AWAY = 'The check is unavailable. ';

// An address that has to break breaks before its @ or after a dot, never inside a word.
function rnameShow(el, address) {
  var at = address.indexOf('@');
  el.textContent = '';
  // Before the @ or after a dot of the name.
  (at > 0 ? address.slice(0, at).split(/(?<=[.-])/).concat(address.slice(at)) : [address]).forEach(function (part, i) {
    if (i) el.appendChild(document.createElement('wbr'));
    el.appendChild(document.createTextNode(part));
  });
}

function rnameDraw() {
  var choose = (RMAIL.data || {}).state === 'choose' || PLAN.adding;
  $('rmailName').hidden = !choose;
  if (!choose) return;
  $('rmailNameAsk').textContent = (PLAN.adding ? '' : 'Your address costs nothing. ') + 'Once created, it can\'t be changed.';
  $('rmailNameIn').style.setProperty('--typed', String($('rmailNameIn').value.length || 10));
  // Past this a phone's box puts @rouhmail.com under the name (app.css).
  $('rmailNameIn').parentElement.classList.toggle('long', $('rmailNameIn').value.length > 20);
  var typed = !!$('rmailNameIn').value.trim();
  var look = RNAME.look;
  var free = !!look && look.state === 'free';
  var away = typed ? !!look && look.state === 'trouble' : !!RNAME.away;
  rnameDrawSuggest();
  var how = $('rmailNameHow');
  how.className = 'rmail-name-how' + (free ? ' free' : away || (typed && look && look.state !== 'looking') ? ' no' : '');
  // The table's rows stand empty until rouh.land has answered: this line says once that they are being checked, or cannot be.
  how.textContent = away ? (typed ? look.why : RNAME.away)
    : !typed ? (RNAME.asked && !Object.keys(RNAME.looks).length ? 'Checking...'
      : $('rmailSuggestRows').querySelector('.rmail-use') ? 'Type a name, or press a suggestion.' : 'Typing only checks if a name is free.')
      : !look || look.state === 'looking' ? 'Checking...'
        : free ? 'Free. Nobody has this address yet.'
          : 'Not free. ' + (/ is taken\.$/.test(look.why) ? 'Somebody has it.' : look.why);
  // Nothing can be made, so there is nothing to accept.
  $('rmailNameTerms').hidden = away;
  $('rmailNameAgain').hidden = !away;
  var take = $('rmailNameTake');
  if (RNAME.taking) take.textContent = 'Creating...';
  else if (free) rnameShow(take, 'Create ' + look.address);
  take.setAttribute('aria-disabled', String(RNAME.taking));
  // There only once there is an address to make.
  take.hidden = !free && !RNAME.taking;
  $('rmailNameIn').readOnly = RNAME.taking;
}

function rnameDrawSuggest() {
  var names = (RMAIL.data || {}).suggest || [];
  $('rmailSuggest').hidden = !names.length;
  var body = $('rmailSuggestRows');
  // Redrawn only when something in it changed, so a row being pressed is never taken from under the finger.
  var now = JSON.stringify([names, names.map(function (n) { return (RNAME.looks[n] || {}).state; }), !!RNAME.away, RNAME.taking]);
  if (body.dataset.now === now) return;
  body.dataset.now = now;
  body.textContent = '';
  names.forEach(function (name) {
    var look = RNAME.looks[name];
    var free = !!look && look.state === 'free';
    var tr = document.createElement('tr');
    var left = document.createElement('td');
    var right = document.createElement('td');
    var address = name + '@rouhmail.com';
    if (free) {
      var use = document.createElement('button');
      use.type = 'button';
      use.className = 'rmail-use';
      use.disabled = RNAME.taking;
      rnameShow(use, address);
      use.addEventListener('click', function () { rnameUse(name); });
      left.appendChild(use);
    } else rnameShow(left, address);
    right.textContent = free ? 'Free' : look ? 'Not free' : '';
    if (free) right.className = 'free';
    tr.appendChild(left);
    tr.appendChild(right);
    body.appendChild(tr);
  });
}

// A free suggestion goes into the box with what rouh.land said of it. Only the button makes the address, and
// rouh.land decides again then.
function rnameUse(name) {
  RNAME.seq++;
  clearTimeout(RNAME.timer);
  $('rmailNameIn').value = name;
  RNAME.look = RNAME.looks[name];
  rnameDraw();
  $('rmailNameIn').focus();
}

// How every suggestion stands, asked once for each set of names.
function rnameLooks(again) {
  var d = RMAIL.data || {};
  if (d.state !== 'choose' || PLAN.adding) return;
  var names = d.suggest || [];
  if (!names.length || (!again && RNAME.asked === names.join())) return;
  RNAME.asked = names.join();
  RNAME.away = '';
  RNAME.looks = {};
  rnameDraw();
  rmailPost('/api/settings/rouh-address/name/look', { names: names }).then(function (out) {
    if (!out) return;
    names.forEach(function (n, i) { RNAME.looks[n] = out.looks[i]; });
    rnameDraw();
  }).catch(function (err) {
    RNAME.away = RNAME_AWAY + err.message;
    rnameDraw();
  });
}

function rnameLook(wait) {
  var seq = ++RNAME.seq;
  clearTimeout(RNAME.timer);
  var name = $('rmailNameIn').value.trim();
  RNAME.look = name ? { state: 'looking' } : null;
  rnameDraw();
  if (!name) return;
  RNAME.timer = setTimeout(function () {
    rmailPost('/api/settings/rouh-address/name/look', { name: name }).then(function (out) {
      if (!out || seq !== RNAME.seq) return;
      rnameKeep(out);
    }).catch(function (err) {
      if (seq !== RNAME.seq) return;
      RNAME.look = { state: 'trouble', why: RNAME_AWAY + err.message };
      rnameDraw();
    });
  }, wait);
}

// What rouh.land last said of the name in the box, and of the same name in the table: they never disagree.
function rnameKeep(look) {
  RNAME.look = look;
  if (RNAME.looks[look.name]) RNAME.looks[look.name] = look;
  rnameDraw();
}

$('rmailNameIn').addEventListener('input', function () { rnameLook(350); });
$('rmailNameAgain').addEventListener('click', function () {
  $('rmailNameIn').focus();
  if (RNAME.away) rnameLooks(true);
  rnameLook(0);
});

// Enter, or Done on a phone's keyboard, only goes on to the button: an address is for good, so it takes a
// press on the words that say it whole.
$('rmailName').addEventListener('submit', function (e) {
  e.preventDefault();
  if (RNAME.look && RNAME.look.state === 'free') $('rmailNameTake').focus();
  else $('rmailNameIn').blur();
});

$('rmailNameTake').addEventListener('click', function () {
  var pick = RNAME.look;
  if (RNAME.taking || !pick || pick.state !== 'free') return;
  RNAME.taking = true;
  rnameDraw();
  rmailPost('/api/settings/rouh-address/name', { name: pick.name, terms: pick.terms }).then(function (out) {
    RNAME.taking = false;
    if (!out) return;
    if (out.state !== 'ready') { rnameKeep(out); return; }
    RMAIL.data = out.summary;
    PLAN.adding = false;
    PLAN.said = PLAN.back = '';
    RNAME.look = null;
    $('rmailNameIn').value = '';
    rmailDraw();
    // The one just made is the last: said by the focus on its Copy.
    var copies = $('rmailAddresses').querySelectorAll('button');
    if (copies.length) copies[copies.length - 1].focus();
  }).catch(function (err) {
    RNAME.taking = false;
    RNAME.look = { state: 'trouble', why: 'The address was not created. ' + err.message };
    rnameDraw();
  });
});

function rmailMail(n) { return n + (n === 1 ? ' email' : ' emails'); }

function rmailDay(ms) {
  return new Date(ms).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' });
}

function rmailTold(m) {
  if (m.told === 'told') return 'Sender told';
  if (m.told === 'waiting') return 'Sender will be told';
  return 'Sender not told: ' + ({
    unconfirmed: 'the address may be forged',
    failed: 'the notice could not be delivered'
  }[m.why] || 'no clear sender');
}

function rmailDrawMissed(d) {
  var missed = d.missed || {};
  var newest = missed.newest || [];
  $('rmailMissed').hidden = !newest.length;
  if (!newest.length) return;
  // Newsletters and automatic emails are counted, not listed: a person's own are what is worth asking for again.
  var rows = newest.filter(function (m) { return m.why !== 'list' && m.why !== 'automatic'; });
  var robots = newest.length - rows.length;
  $('rmailMissedSaid').textContent = rmailMail(missed.total) + ' waited more than ' + d.hold_days + ' days and '
    + (missed.total === 1 ? 'was' : 'were') + ' deleted unread, so ' + (missed.total === 1 ? 'it' : 'they') + ' cannot be brought back'
    + (robots ? ', ' + robots + ' of them ' + (robots === 1 ? 'a newsletter or an automatic email' : 'newsletters or automatic emails') : '') + '.';
  var list = $('rmailMissedList');
  list.textContent = '';
  rows.forEach(function (m) {
    var li = document.createElement('li');
    li.className = 'mbox-row';
    var main = document.createElement('div');
    main.className = 'mbox-main';
    var top = document.createElement('span');
    top.className = 'mbox-email';
    top.textContent = (m.from || 'Somebody') + ': ' + (m.subject || '(no subject)');
    var sub = document.createElement('span');
    sub.className = 'mbox-sub';
    sub.textContent = rmailDay(Date.parse(m.received_at)) + ' · ' + rmailTold(m);
    main.appendChild(top);
    main.appendChild(sub);
    li.appendChild(main);
    list.appendChild(li);
  });
}

function rmailDrawSafe(d) {
  var choose = d.state === 'choose';
  $('rmailSafe').hidden = !d.has_key && !choose;
  if (!d.has_key && !choose) return;
  var back = d.restore || {};
  var working = back.state === 'working';
  $('rmailOlder').hidden = RMAIL.back || choose;
  $('rmailKeyShow').hidden = choose;
  $('rmailSafeHead').textContent = choose ? 'Only if you lost a machine with an earlier Rouh' : 'If this machine is lost';
  $('rmailSafeSaid').textContent = choose
    ? 'Its recent mail can come back here.'
    : 'Only your mail recovery key opens the locked copies of recent mail that rouh.land keeps for you'
    + (d.key_saved_at ? '.' : ', so save it somewhere else: a password manager, or on paper.') ;
  // Mail from before this machine is here to be had: said first, with the form open for the key.
  var earlier = d.copies_earlier && !working;
  if (earlier && !RMAIL.asked) { RMAIL.asked = true; RMAIL.back = true; }
  $('rmailSaved').className = 'settings-note' + (!earlier && !d.key_saved_at ? ' bad' : '');
  $('rmailSaved').textContent = earlier
    ? rmailMail(d.copies_earlier) + ' from before this machine ' + (d.copies_earlier === 1 ? 'is' : 'are')
      + ' waiting.'
    : d.key_saved_at ? 'You saved your key on ' + rmailDay(d.key_saved_at * 1000) + '.' : 'You have not saved your key yet.';
  // While a saved key is being typed, nothing here is about this machine's own.
  $('rmailSaved').hidden = choose || (RMAIL.back && !earlier);
  $('rmailActs').hidden = RMAIL.back;
  $('rmailKey').hidden = !RMAIL.key;
  $('rmailKeyText').textContent = RMAIL.key ? RMAIL.key.key : '';
  $('rmailKeyShow').textContent = RMAIL.key ? 'Hide my key' : 'Show my key';
  $('rmailKeyShow').setAttribute('aria-expanded', String(!!RMAIL.key));
  $('rmailKeyShow').classList.toggle('primary', !RMAIL.key && !d.key_saved_at && !earlier);
  $('rmailKeySaved').hidden = !!d.key_saved_at;
  $('rmailBackForm').hidden = !RMAIL.back;
  $('rmailBackGo').disabled = working;
  $('rmailBackNo').hidden = working;
  $('rmailBackGo').textContent = working ? 'Bringing it back...' : 'Bring it back';
  if (working) rmailSafeSay('Bringing mail back: ' + back.done + ' of ' + back.total + '...');
  if (working && !RMAIL.poll) {
    RMAIL.poll = setTimeout(function () {
      RMAIL.poll = 0;
      rmailLoad().then(rmailBackEnded);
    }, 1000);
  }
}

// The end of bringing mail back, said once, when the page saw it working.
function rmailBackEnded() {
  var back = (RMAIL.data || {}).restore || {};
  if (back.state !== 'done' && back.state !== 'stopped') return;
  if (back.state === 'done') {
    RMAIL.back = false;
    RMAIL.key = null;
    $('rmailBackKey').value = '';
    rmailDraw();
  }
  rmailSafeSay(back.said, back.state === 'stopped');
}

// Saying it is saved is the next thing to press only once it has been copied or downloaded.
function rmailKeyTaken(taken) {
  $('rmailKeyCopy').classList.toggle('primary', !taken);
  $('rmailKeySaved').classList.toggle('primary', taken);
}

function rmailSafeSay(text, bad) {
  $('rmailSafeNote').className = 'settings-help' + (bad ? ' bad' : '');
  if ($('rmailSafeNote').textContent !== text) $('rmailSafeNote').textContent = text;
}

function rmailPost(url, body) {
  return rmailAsk(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
}

function rmailAsk(url, opts) {
  return fetch(url, Object.assign({ credentials: 'same-origin', cache: 'no-store' }, opts || {}))
    .then(function (r) {
      if (r.status === 401) { location.href = '/login'; return null; }
      return r.json().catch(function () { return {}; }).then(function (out) {
        if (!r.ok) throw new Error(out.error || 'That did not work. Try again in a moment.');
        return out;
      });
    });
}

function rmailLoad() {
  if (typeof fetch !== 'function') return Promise.resolve();
  return rmailAsk('/api/settings/rouh-address').then(function (data) {
    if (!data) return;
    RMAIL.data = data;
    rmailDraw();
  }).catch(function (err) {
    $('rmailState').hidden = false;
    $('rmailState').className = 'settings-note bad';
    $('rmailState').textContent = (err && err.message) || 'Rouh\'s own address could not be read just now.';
  });
}

$('rmailInbox').addEventListener('click', function () { if (window.RouhRmailHost) window.RouhRmailHost.inbox(); });

$('rmailCheck').addEventListener('click', function () {
  if (RMAIL.busy) return;
  RMAIL.busy = true;
  rmailDraw();
  $('rmailSaid').className = 'settings-help';
  $('rmailSaid').textContent = 'Asking rouh.land...';
  rmailAsk('/api/settings/rouh-address/check', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
    .then(function (out) {
      RMAIL.busy = false;
      if (!out) return;
      RMAIL.data = out;
      $('rmailSaid').textContent = out.notice || '';
      rmailDraw();
    }).catch(function (err) {
      RMAIL.busy = false;
      $('rmailSaid').className = 'settings-help bad';
      $('rmailSaid').textContent = err.message;
      rmailDraw();
    });
});

function rmailCopied(button, text) {
  var may = navigator.clipboard && navigator.clipboard.writeText;
  (may ? navigator.clipboard.writeText(text).catch(function () { return copyTheOldWay(text); }) : copyTheOldWay(text)).then(function () {
    button.textContent = 'Copied';
    setTimeout(function () { button.textContent = 'Copy'; }, 2000);
  }).catch(function () {});
}

$('rmailAdd').addEventListener('click', function () {
  var p = RMAIL.data.plan;
  if (RMAIL.data.addresses.length >= p.limits.addresses || p.state === 'free' || p.state === 'grace') {
    rmailTo($('rmailPlan'));
    $('rmailUpgrade').focus({ preventScroll: true });
    return;
  }
  PLAN.adding = true;
  RNAME.look = null;
  $('rmailNameIn').value = '';
  rmailDraw();
  $('rmailNameIn').focus();
});

$('rmailAddNo').addEventListener('click', function () {
  PLAN.adding = false;
  rnameLook(0);
  $('rmailNameIn').value = '';
  rmailDraw();
  $('rmailAdd').focus();
});

$('rmailKeyShow').addEventListener('click', function () {
  rmailSafeSay('');
  if (RMAIL.key) { RMAIL.key = null; rmailDraw(); return; }
  rmailPost('/api/settings/rouh-address/key', {}).then(function (out) {
    if (!out) return;
    RMAIL.key = out;
    RMAIL.back = false;
    rmailKeyTaken(!!(RMAIL.data || {}).key_saved_at);
    rmailDraw();
    $('rmailKeyText').focus();
  }).catch(function (err) { rmailSafeSay(err.message, true); });
});

$('rmailKeyCopy').addEventListener('click', function () {
  if (!RMAIL.key) return;
  var key = RMAIL.key.key;
  var may = navigator.clipboard && navigator.clipboard.writeText;
  (may ? navigator.clipboard.writeText(key).catch(function () { return copyTheOldWay(key); }) : copyTheOldWay(key)).then(function () {
    rmailKeyTaken(true);
    rmailSafeSay('Copied. Paste it somewhere other than this machine.');
  }).catch(function () {
    getSelection().selectAllChildren($('rmailKeyText'));
    rmailKeyTaken(true);
    rmailSafeSay('This browser does not let Rouh copy it. It is selected: copy it by hand, or download it as a file.', true);
  });
});

$('rmailKeyFile').addEventListener('click', function () {
  if (!RMAIL.key) return;
  var a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([RMAIL.key.text], { type: 'text/plain' }));
  a.download = RMAIL.key.file;
  a.click();
  setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  rmailKeyTaken(true);
  rmailSafeSay('Downloaded. Move the file somewhere other than this machine.');
});

$('rmailKeySaved').addEventListener('click', function () {
  rmailPost('/api/settings/rouh-address/key', { saved: true }).then(function (out) {
    if (!out) return;
    RMAIL.data = out;
    RMAIL.key = null;
    rmailSafeSay('');
    rmailDraw();
    $('rmailKeyShow').focus();
  }).catch(function (err) { rmailSafeSay(err.message, true); });
});

$('rmailBack').addEventListener('click', function () {
  RMAIL.back = true;
  RMAIL.key = null;
  rmailSafeSay('');
  rmailDraw();
  $('rmailBackKey').focus();
});

$('rmailBackNo').addEventListener('click', function () {
  RMAIL.back = false;
  $('rmailBackKey').value = '';
  rmailSafeSay('');
  rmailDraw();
  $('rmailBack').focus();
});

$('rmailBackForm').addEventListener('submit', function (e) {
  e.preventDefault();
  rmailSafeSay('Checking the key...');
  $('rmailBackGo').disabled = true;
  rmailPost('/api/settings/rouh-address/restore', { key: $('rmailBackKey').value }).then(function (out) {
    if (!out) return;
    RMAIL.data = out;
    rmailDraw();
    rmailBackEnded();
  }).catch(function (err) {
    $('rmailBackGo').disabled = false;
    rmailSafeSay(err.message, true);
    $('rmailBackKey').focus();
  });
});
