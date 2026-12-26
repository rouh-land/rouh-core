/* Settings, Connections, Rmail, at /anatomy/connections/rouh-address (`rouh/rouhmail.py`, `rouh/web/rouhmail.py`; designs/rouhmail-plan/).

   Petar, 24 December 2026: "rmai becomes its own section the settings, outside of email and connections. in there it says
   the settings, the limits, the upgrade, the downgrade etc." Four cards: the addresses, with picking a name; the plan,
   which is three limits used against allowed, the optional upgrade and the way back to free; the way to the mail, which is
   read in Rmail (`rmailpage.js`), and what was never collected; and what a lost machine means: free, mail that is not in the owner's
   backup is lost; upgraded, the mail recovery key (`rouh/rouhmail_key.py`) opens the copies rouh.land keeps locked. The key is asked for only when shown, and dropped from the page when it is hidden again.

   Everything true comes from GET /api/settings/rouh-address. rouh.land holds the limits, the prices and the plan: Upgrade,
   Change plan, Cancel and the rest open its page, where they are done, and it leads back here. Anatomy says when this page shows and
   when it is left (`settingsPages` in app/runs.js). */
(function () {
'use strict';

function $(id) { return document.getElementById(id); }

function copyTheOldWay(text) {
  var box = rmailEl('textarea');
  box.value = text;
  box.setAttribute('readonly', '');
  box.style.cssText = 'position:fixed;top:-1000px';
  document.body.appendChild(box);
  box.select();
  var done = false;
  try { done = document.execCommand('copy'); } catch (err) { done = false; }
  box.remove();
  return done ? Promise.resolve() : Promise.reject(new Error('This browser would not copy it.'));
}

/* The addresses and the plan (designs/rouhmail-plan/). `PLAN` is only what the person is in the middle of:
   everything true comes from rouh.land's answer, `RMAIL.data.plan` and `.addresses`. */
var PLAN = { busy: '', said: '', bad: false, back: '', until: 0, shown: false, seen: false, adding: false, timer: 0, focus: '' };

/** A phone app's shop rules: no price in it, no buying and no way to one. */
function planInApp() { return /\bRouhMobile\//.test(navigator.userAgent); }

function rmailEl(tag, cls, text) {
  var n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = String(text);
  return n;
}

function planButton(id, text, primary, act) {
  var b = rmailEl('button', 'ctl small rmail-btn' + (primary ? ' primary' : ''), text);
  b.type = 'button';
  b.id = id;
  b.disabled = !!PLAN.busy;
  b.addEventListener('click', act);
  return b;
}

function planMoney(cents) { return '€' + (cents % 100 ? (cents / 100).toFixed(2) : cents / 100); }

function planDay(iso, year) {
  return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: year ? 'numeric' : undefined });
}

function planSize(bytes) {
  var mb = bytes / 1048576;
  return !bytes ? '0 MB' : mb < 1 ? 'under 1 MB' : mb < 1000 ? Math.round(mb) + ' MB' : (Math.round(mb / 102.4) / 10) + ' GB';
}

function planList(names) {
  return names.length < 2 ? names.join('') : names.slice(0, -1).join(', ') + ' and ' + names[names.length - 1];
}

function planEvery(interval) { return interval === 'year' ? 'year' : 'month'; }

/* What it is, in a sentence, and the one under it. */
function planHead(p, extra) {
  var app = planInApp();
  if (PLAN.until) return ['Checking your payment...', 'This usually takes a few seconds.'];
  if (p.state === 'paid') return ['Your plan: upgraded', app ? 'It renews on ' + planDay(p.period_end, true) + '.'
    : 'Paid by the ' + planEvery(p.interval) + '. Next payment: ' + planMoney(p.cents) + ' on ' + planDay(p.period_end, true) + ', VAT included.'];
  if (p.state === 'ending') return ['Your plan: upgraded until ' + planDay(p.period_end, true), 'Then it is free again, and nothing more is charged.'
    + (extra.length ? ' ' + planList(extra) + (extra.length > 1 ? ' stop' : ' stops') + ' sending then.' : '')];
  if (p.state === 'late') return ['Your payment did not go through', 'Everything works until ' + planDay(p.until, true)
    + '. After that Rmail is free again, and you owe nothing.' + (app ? ' rouh.land wrote to you about it.' : '')];
  if (p.state === 'included') return ['Your plan: upgraded, included with your Rouh', 'We host this Rouh for you, so there is nothing more to pay.'];
  if (p.state === 'grace') return ['Your plan: free again', 'Nothing is charged.'];
  return ['Your plan: free', 'Rouh and one address are free, and stay free.'];
}

/** What rouh.land holds, waiting mail and, upgraded, locked copies too: how many emails, and how much of its room. An older
    answer of rouh.land's, kept while it is away, has the copies alone. @param {any} p */
function planHeld(p) {
  var bytes = p.used.bytes == null ? p.used.copy_bytes : p.used.bytes;
  var most = p.room || p.limits.copy_bytes;
  var share = 100 * bytes / most;
  // Rounded down, so it never says full while there is room.
  var said = !bytes ? 'Nothing of ' : (p.used.emails ? rmailMail(p.used.emails) + ', ' : '') + (share < 1 ? 'under 1' : Math.min(100, Math.floor(share))) + '% of ';
  return { bytes: bytes, most: most, share: share, said: said + planSize(most) };
}

/** What rouh.land holds and for how long. Free it deletes each email once Rouh has it. @param {any} p @param {any} held */
function planHolds(p, held) {
  var mine = 'Your mail lives on your Rouh, with no storage limit from us. ';
  var full = 'New mail is refused only if ' + planSize(p.limits.held_bytes || held.most) + ' is still waiting for your Rouh, and the sender is told.';
  if (p.state === 'grace' && p.used.copies) return mine + 'We make no new copies. The ones we have are deleted on ' + planDay(p.until, true) + '.';
  if (!p.limits.copy_days) return mine + 'Once Rouh has an email, we delete ours. ' + full;
  return mine + 'We hold mail that waits for it, and a locked copy of each email it collects while upgraded, for ' + p.limits.copy_days
    + ' days. When it is full the oldest copies make room. ' + full;
}

/** What a Rouh that is off means for its mail, in the order it happens. */
function planOffline(d, p, buys) {
  var line = rmailEl('p', 'rmail-up');
  line.appendChild(rmailEl('b', '', 'If your Rouh is off: '));
  line.appendChild(document.createTextNode('new mail waits up to ' + d.hold_days + ' days, then it is deleted and the sender is told.'
    + (p.sleep_days ? ' After ' + p.sleep_days + ' days off, the address takes no new mail until Rouh is back.' + (buys ? ' With the upgrade it goes on taking it.' : '') : '')));
  return line;
}

/* Three limits: what is used of what is allowed, and what the upgrade makes of it. */
function planLimits(d, p, more) {
  var on = d.addresses.filter(function (a) { return a.awake === 'on' || a.awake === 'apart'; });
  var first = d.addresses[0] || {};
  var caps = on.reduce(function (n, a) { return n + a.cap; }, 0);
  var most = Math.min(caps, p.limits.replies);
  var next = first.next;
  // Of the addresses that count here: one that only receives, or sleeps, sends nothing.
  var sent = on.reduce(function (n, a) { return n + a.sent_today; }, 0);
  var held = planHeld(p);
  var rows = [
    { name: 'Addresses', used: on.length, most: p.limits.addresses, said: on.length + ' of ' + p.limits.addresses,
      up: 'up to ' + p.paid.addresses },
    { name: 'Replies in 24 hours', used: sent, most: most, said: sent + ' of ' + most,
      note: most && sent >= most ? 'All used. More can go as they turn a day old.' : on.length === 1 && next ? next.cap + ' a day from ' + planDay(next.at) + '.' : '',
      up: 'up to ' + p.paid.replies + ', earned over 60 days: paying does not raise it at once' },
    { name: p.limits.copy_days || p.used.copies ? 'Held on rouh.land' : 'Waiting on rouh.land', used: held.bytes, most: held.most, said: held.said,
      note: planHolds(p, held),
      up: planSize(p.paid.held_bytes || p.paid.copy_bytes) + ' can wait, and we keep a locked copy of each email that comes after you upgrade, for '
        + p.paid.copy_days + ' days' }
  ];
  var ul = rmailEl('ul', 'rmail-limits');
  rows.forEach(function (r) {
    var li = rmailEl('li');
    var top = rmailEl('div', 'rmail-limit');
    top.appendChild(rmailEl('span', '', r.name));
    top.appendChild(rmailEl('span', 'rmail-num', r.said));
    li.appendChild(top);
    var bar = rmailEl('div', 'rmail-bar' + (r.used >= r.most && r.name === 'Replies in 24 hours' ? ' full' : ''));
    bar.setAttribute('aria-hidden', 'true');
    var fill = rmailEl('span');
    fill.style.width = (r.used ? Math.max(1, Math.min(100, 100 * r.used / (r.most || 1))) : 0) + '%';
    bar.appendChild(fill);
    li.appendChild(bar);
    if (r.note) li.appendChild(rmailEl('p', 'rmail-fine', r.note));
    if (more) {
      var up = rmailEl('p', 'rmail-up');
      up.appendChild(rmailEl('span', '', 'With the upgrade: '));
      up.appendChild(document.createTextNode(r.up + '.'));
      li.appendChild(up);
    }
    ul.appendChild(li);
  });
  return ul;
}

/* The price is said here; how to pay is picked, and paid, on rouh.land. */
function planBuy(p) {
  var box = rmailEl('div', 'rmail-buy');
  box.appendChild(rmailEl('p', 'settings-note', planMoney(p.prices.month) + ' a month or ' + planMoney(p.prices.year)
    + ' a year, VAT included. Within ' + p.withdraw_days + ' days you can have all your money back.'));
  var acts = rmailEl('div', 'setting-actions');
  acts.appendChild(planOpens('rmailUpgrade', 'Upgrade', true, 'start'));
  box.appendChild(acts);
  return box;
}

/** A button that opens rouh.land's page for this Rouh's plan, where the thing itself is done. */
function planOpens(id, text, primary, what) {
  return planButton(id, PLAN.busy === what ? 'Opening rouh.land...' : text, primary, function () { planOpen(what); });
}

/** The card, the invoices and the billing details are on rouh.land, for everything somebody pays there. */
function planBilling(p) {
  var a = rmailEl('a', 'ctl small rmail-btn', 'Billing and invoices');
  a.id = 'rmailBilling';
  a.href = p.billing;
  a.target = '_blank';
  a.rel = 'noopener';
  return a;
}

function planActions(p) {
  var acts = rmailEl('div', 'setting-actions');
  if (p.state === 'late') acts.appendChild(planOpens('rmailCard', 'Update your card', true, 'card'));
  if (p.state === 'ending') acts.appendChild(planOpens('rmailKeep', 'Keep the upgrade', true, 'keep'));
  if (p.state === 'paid' && p.interval === 'month') acts.appendChild(planOpens('rmailYearly', 'Change plan', false, 'change'));
  if (p.state !== 'ending') acts.appendChild(planOpens('rmailDown', 'Cancel', false, 'cancel'));
  if (p.billing) acts.appendChild(planBilling(p));
  return acts;
}

/** Scrolls the page's own scroller and nothing outside it: `scrollIntoView` also moves Rouh's frame. To the top, or
    with `near` only as far as it takes to show it whole. @param {any} at @param {boolean} [near] */
function rmailTo(at, near) {
  var box = at && at.parentElement;
  while (box && !(box.scrollHeight > box.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(box).overflowY))) box = box.parentElement;
  if (!box) return;
  var a = at.getBoundingClientRect(), b = box.getBoundingClientRect();
  var top = a.top - b.top - 12, over = a.bottom - b.bottom + 12;
  if (!near || top < 0 || a.height > b.height - 24) box.scrollTop += top;
  else if (over > 0) box.scrollTop += over;
}

function planWithdraw(p) {
  var row = rmailEl('div', 'rmail-withdraw');
  row.appendChild(planOpens('rmailWithdraw', 'Withdraw from contract here', false, 'withdraw'));
  row.appendChild(rmailEl('p', 'rmail-fine', 'Until ' + planDay(p.withdraw_until) + ' the upgrade can end at once, with all your money back.'));
  return row;
}

function planDraw() {
  var d = RMAIL.data || {};
  var p = d.plan;
  var box = $('rmailPlan');
  box.hidden = !p || (d.state !== 'ready' && d.state !== 'trouble');
  if (box.hidden) return;
  var had = document.activeElement && box.contains(document.activeElement) ? document.activeElement.id : '';
  var paying = p.state === 'paid' || p.state === 'ending' || p.state === 'late';
  box.textContent = '';
  box.setAttribute('aria-busy', String(!!PLAN.busy));
  var head = planHead(p, (d.addresses || []).slice(p.free.addresses).map(function (a) { return a.address; }));
  var h = rmailEl('h4', '', head[0]);
  h.id = 'rmailPlanHead';
  box.appendChild(h);
  h.className = p.state === 'late' && !PLAN.until ? 'rmail-bad' : '';
  box.appendChild(rmailEl('p', 'settings-note', head[1]));
  if (PLAN.back) {
    var news = rmailEl('p', 'settings-say rmail-back', PLAN.back);
    news.setAttribute('role', 'status');
    box.appendChild(news);
  }
  var buys = p.can_buy && !d.link && !planInApp() && !PLAN.until && d.state === 'ready';
  box.appendChild(planLimits(d, p, buys));
  if (d.hold_days) box.appendChild(planOffline(d, p, buys));
  if (PLAN.until || d.state !== 'ready') ; // Nothing to press until rouh.land has answered.
  else if (paying && planInApp()) box.appendChild(rmailEl('p', 'rmail-fine', 'To change or cancel it, open Rouh in a web browser.'));
  else if (paying) {
    box.appendChild(planActions(p));
    if (p.withdraw_until) box.appendChild(planWithdraw(p));
  } else if (buys) box.appendChild(planBuy(p));
  if (!paying && p.billing && !planInApp()) {
    var old = rmailEl('div', 'setting-actions');
    old.appendChild(planBilling(p));
    box.appendChild(old);
  }
  if (!paying && !buys && !d.link && p.why_not && p.state !== 'included' && !planInApp()) box.appendChild(rmailEl('p', 'rmail-fine', p.why_not));
  var said = rmailEl('p', 'settings-help' + (PLAN.bad ? ' bad' : ''), PLAN.said);
  said.id = 'rmailPlanSaid';
  said.setAttribute('role', 'status');
  said.hidden = !PLAN.said;
  box.appendChild(said);
  var to = $(PLAN.focus || had);
  PLAN.focus = '';
  if (to) to.focus({ preventScroll: true });
}

/* Each address: read out from here, copied with a thumb, and what is wrong with it, if anything is. */
function addressesDraw() {
  var d = RMAIL.data || {};
  var list = $('rmailAddresses');
  var all = d.state === 'ready' || d.state === 'trouble' ? d.addresses || [] : [];
  list.hidden = !all.length;
  list.textContent = '';
  all.forEach(function (a, i) {
    var li = rmailEl('li', a.awake === 'on' && a.standing !== 'cut' ? '' : 'off');
    var line = rmailEl('div', 'rmail-address');
    var name = rmailEl('span', 'mono');
    rnameShow(name, a.address);
    line.appendChild(name);
    if (a.standing !== 'cut' && a.awake !== 'asleep') {
      var copy = rmailEl('button', 'ctl small rmail-btn rmail-copy', 'Copy');
      copy.type = 'button';
      copy.id = 'rmailCopy-' + i;
      copy.setAttribute('aria-label', 'Copy ' + a.address);
      copy.addEventListener('click', function () { rmailCopied(copy, a.address); });
      line.appendChild(copy);
    }
    li.appendChild(line);
    // One address alone has its replies in the plan's limits, right below.
    // rouh.land's sentence names the address, for its letters: here it stands right above.
    // That it needs an account is said once, for all of them, under the list.
    var told = (d.link && a.about === 'account' ? '' : a.said || '').replace(a.address, 'It');
    if (planInApp()) told = told.replace(/ Upgrade again and it works in full\./, '').replace(/: upgrade again and it works/, '');
    var said = told || (d.link && d.link.asleep ? '' : !a.sending ? 'Replies are off for now.' : all.length > 1 ? a.sent_today + ' of ' + a.cap + ' replies in 24 hours' + (a.sent_today >= a.cap ? '. More can go as they turn a day old.' : '') : '');
    if (said) li.appendChild(rmailEl('p', 'rmail-fine' + ((a.said && a.standing !== 'active') || (!told && a.sending && all.length > 1 && a.sent_today >= a.cap) ? ' warn' : ''), said));
    list.appendChild(li);
  });
  var p = d.plan;
  var room = !!p && d.state === 'ready' && all.length < p.limits.addresses;
  var well = !d.link && all.every(function (a) { return a.standing === 'active'; });
  // One address, free: what a second takes is in the plan below. Not in the app, where nothing leads to buying.
  var sells = !!p && d.state === 'ready' && !room && p.can_buy && !planInApp() && well;
  $('rmailAdd').textContent = sells ? 'Add an address with the upgrade' : 'Add an address';
  $('rmailAdd').hidden = !sells && (!room || !well || PLAN.adding);
  $('rmailAddWhy').hidden = !room || well || !!d.link;
  $('rmailAddNo').hidden = !PLAN.adding;
  $('rmailHead').textContent = all.length > 1 ? 'Rouh\'s addresses' : 'Rouh\'s address';
}

/* An address needs a rouh.land account (Petar, 25 December 2026: "rmail should not be possible without rouh.land account").
   LINK: what this page is doing about it. Connecting goes to rouh.land and back through Your Rouh, which returns here
   (`rouh-rmail-connect`, birthpage.js); an account that only waits for its owner's email is made from a link in it, and this
   page looks until it is. */
var LINK = { busy: false, looking: false, timer: 0, until: 0, note: '', bad: false };

function linkSaid(d, l) {
  var many = (d.addresses || []).length > 1;
  var asked = l.need === 'confirm' && l.asked;
  var how = l.need === 'connect' ? 'Connect it' : asked ? 'Press the link we emailed to ' + l.asked : 'Confirm your email, ' + l.email + ',';
  if (!(d.addresses || []).length) {
    if (asked) return 'We emailed a link to ' + l.asked + '. Press it there: this page then changes by itself, and you pick Rouh\'s address.';
    return 'Rouh can have its own email address, such as name@rouhmail.com, once it has a free account on rouh.land, the home of Rouh.'
      + (l.need === 'connect' ? '' : ' Confirm your email, ' + l.email + ', to make the account.');
  }
  var stays = many ? ' The names stay yours.' : ' The name stays yours.';
  if (l.asleep) return 'No new mail comes in, because this Rouh is not connected to a rouh.land account.' + (l.need === 'connect' ? '' : ' ' + how + (asked ? '.' : ' to make the account.')) + stays;
  return 'This Rouh is not connected to a rouh.land account. ' + how + (l.until ? ' by ' + planDay(l.until, true) : '') + (l.need === 'confirm' && !asked ? ' to make the account' : '') + ', or ' + (many ? 'these addresses take' : 'this address takes')
    + ' no new mail.' + stays;
}

function linkDraw() {
  var d = RMAIL.data || {}, l = d.link;
  $('rmailLink').hidden = !l;
  $('rmailLede').hidden = !!l && !(d.addresses || []).length;
  if (!l) { clearTimeout(LINK.timer); LINK.timer = LINK.until = 0; LINK.note = ''; return; }
  // Connected a moment ago: rouh.land is being asked, and nothing is asked of the owner meanwhile.
  var sure = l.need || !LINK.looking;
  $('rmailLinkSaid').textContent = sure ? linkSaid(d, l) : 'Asking rouh.land about your account...';
  var connect = $('rmailConnect');
  connect.hidden = l.need !== 'connect';
  connect.href = l.door + (l.door.indexOf('?') < 0 ? '?' : '&') + 'rouh=' + encodeURIComponent(location.origin) + (l.email ? '&email=' + encodeURIComponent(l.email) : '');
  var confirm = $('rmailConfirm');
  confirm.hidden = l.need === 'connect' || !sure;
  confirm.disabled = LINK.busy;
  confirm.classList.toggle('primary', !l.asked);
  confirm.textContent = LINK.busy ? 'Sending the link...' : l.asked ? 'Send it again' : 'Email me a link';
  $('rmailLinkNote').className = 'settings-help' + (LINK.bad ? ' bad' : '');
  $('rmailLinkNote').textContent = LINK.note;
  if (l.need === 'confirm' && l.asked && PLAN.shown && !LINK.timer) {
    LINK.until = LINK.until || Date.now() + 30 * 60000;
    if (Date.now() < LINK.until) LINK.timer = setTimeout(function () { LINK.timer = 0; linkLook(); }, 10000);
  }
}

/** Is it in an account now? rouh.land is asked, quietly: once it is, the box for the name is here by itself. */
function linkLook() {
  var d = RMAIL.data || {};
  if (LINK.looking || LINK.busy || !PLAN.shown || !(d.link || d.state === 'choose')) return;
  LINK.looking = true;
  linkDraw();
  rmailPost('/api/settings/rouh-address/check', {}).then(function (out) {
    LINK.looking = false;
    if (!out) return;
    var had = !!RMAIL.data.link;
    RMAIL.data = out;
    rmailDraw();
    if (had && !out.link && out.state === 'choose') $('rmailNameIn').focus({ preventScroll: true });
  }).catch(function () {
    LINK.looking = false;
    linkDraw();
  });
}

$('rmailConnect').addEventListener('click', function () {
  try { localStorage.setItem('rouh-rmail-connect', String(Date.now())); } catch (err) { /* then Your Rouh is where it ends */ }
});

$('rmailConfirm').addEventListener('click', function () {
  if (LINK.busy) return;
  LINK.busy = true;
  LINK.note = '';
  LINK.bad = false;
  linkDraw();
  rmailPost('/api/rouh-land/account/confirm', {}).then(function (out) {
    LINK.busy = false;
    if (!out) return;
    if (out.connected) { linkLook(); return; }
    var again = !!RMAIL.data.link.asked;
    RMAIL.data.link.asked = out.waiting_email || RMAIL.data.link.email;
    if (again) LINK.note = 'Not there after a minute? Look in spam.';
    LINK.until = 0;
    linkDraw();
  }).catch(function (err) {
    LINK.busy = false;
    LINK.note = err.message;
    LINK.bad = true;
    linkDraw();
  });
});

document.addEventListener('visibilitychange', function () { if (!document.hidden) linkLook(); });

// --- asking rouh.land ---------------------------------------------------------------------------------------------

function planSay(text, bad) { PLAN.said = text; PLAN.bad = !!bad; }

/** rouh.land's page for this Rouh's plan, in this tab. This Rouh signs for it, so nobody signs in there, and it leads
    back here. Nothing is bought, changed or ended by pressing it here. */
function planOpen(what) {
  if (PLAN.busy) return;
  PLAN.busy = what;
  PLAN.back = '';
  planSay('');
  planDraw();
  rmailPost('/api/settings/rouh-address/plan', { 'do': what }).then(function (out) {
    if (!out) return;
    if (!out.ask.url) throw new Error('rouh.land did not open the page. Try again in a minute.');
    location.href = out.ask.url;
  }).catch(function (err) {
    PLAN.busy = '';
    planSay(err.message, true);
    planDraw();
  });
}

/** The plan as rouh.land has it now. */
function planLook() {
  return rmailAsk('/api/settings/rouh-address/plan').then(function (out) {
    if (out) RMAIL.data = out.summary;
    return out;
  });
}

/** Back from rouh.land. It hears of a payment within seconds, so it is asked until it has; anything else is done already. */
function planBack() {
  // From the address this page was opened at: by now Rouh has written its own over it.
  var nav = performance.getEntriesByType('navigation')[0];
  var how = nav && !PLAN.seen ? new URL(nav.name).searchParams.get('upgrade') : '';
  PLAN.seen = true;
  var clean = new URL(location.href);
  if (clean.searchParams.has('upgrade')) {
    clean.searchParams.delete('upgrade');
    history.replaceState(history.state, '', clean);
  }
  var state = ((RMAIL.data || {}).plan || {}).state;
  if (!state) return false;
  if (how === 'done' || how === 'withdrawn') {
    planLook().catch(function () {}).then(function () {
      if (how === 'withdrawn') PLAN.back = 'Withdrawn. Your money is on its way back, and a confirmation is in your email.';
      rmailDraw();
      rmailTo($('rmailPlan'), true);
    });
    return true;
  }
  if (how !== 'paid') return false;
  PLAN.until = Date.now() + 120000;
  rmailDraw();
  rmailTo($('rmailPlan'), true);
  planBackLook();
  return true;
}

/** What changed at rouh.land since this Rouh last looked, such as a card that was put right on Stripe's page. */
function planFresh() {
  var now = function () { var d = RMAIL.data || {}; return JSON.stringify([d.plan, d.link]); };
  var before = now();
  if ((RMAIL.data || {}).state !== 'ready') return;
  planLook().then(function () {
    if (PLAN.shown && !PLAN.busy && now() !== before) rmailDraw();
  }).catch(function () {});
}

function planBackLook() {
  planLook().catch(function () {}).then(function () {
    var p = (RMAIL.data || {}).plan || {};
    if (!PLAN.until) return;
    if (p.state === 'paid' || p.state === 'ending') {
      PLAN.back = 'Thank you. You can add ' + (p.limits.addresses - p.used.addresses) + ' more addresses.';
      clearTimeout(PLAN.timer);
      PLAN.until = 0;
    } else if (Date.now() > PLAN.until) {
      PLAN.back = 'The payment has not arrived yet. If you paid, the upgrade comes on by itself within minutes: do not pay again.';
      PLAN.until = 0;
    } else {
      PLAN.timer = setTimeout(planBackLook, 3000);
    }
    rmailDraw();
  });
}

// --- the mail, the name and the key ------------------------------------------------------------------------------------

var RMAIL = { data: null, busy: false, key: null, back: false, asked: false, poll: 0 };

function rmailWhy(d) {
  if (d.state === 'off') return (d.said || 'Rouh\'s own email addresses are not switched on yet.') + ' Once rouh.land switches them on, you pick Rouh\'s address here.';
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
  linkDraw();
  $('rmailState').hidden = d.state === 'ready' || choose || d.state === 'account';
  $('rmailState').className = 'settings-note' + (d.state === 'trouble' ? ' bad' : '');
  $('rmailState').textContent = $('rmailState').hidden ? '' : rmailWhy(d);
  addressesDraw();
  planDraw();
  rnameDraw();
  rnameLooks();
  // An address that is off has nothing to wait for or look for.
  var on = ready && (d.addresses || []).some(function (a) { return a.standing !== 'cut'; });
  $('rmailCheck').disabled = RMAIL.busy || d.state === 'account' || d.state === 'disabled' || d.state === 'none';
  $('rmailCheck').textContent = RMAIL.busy ? 'Looking...' : 'Check for mail now';
  $('rmailCheck').hidden = !on && (ready || choose);
  $('rmailInbox').hidden = !ready;
  $('rmailMail').hidden = choose || d.state === 'account' || d.state === 'disabled' || d.state === 'none';
  if (!ready) {
    $('rmailMissed').hidden = true;
    $('rmailSafe').hidden = !choose;
    // On a new machine the mail of the lost one comes back before there is an address here.
    if (choose) rmailDrawSafe(d);
    return;
  }
  $('rmailLook').hidden = !on;
  $('rmailLook').textContent = (d.took_at ? 'Rouh last looked ' + rmailWhen(d.took_at) + '.' : 'Rouh looks every few minutes.')
    + (d.hold_days && !d.plan ? ' While it is switched off or offline, mail waits up to ' + d.hold_days + ' days, then the sender is told.' : '');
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

function rmailMail(n) { return n.toLocaleString() + (n === 1 ? ' email' : ' emails'); }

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
  // Copies, and the key that opens them, come with the upgrade; free, the owner's own backup is the way back.
  var copies = d.copy_days > 0 || d.copies > 0;
  var free = !choose && !copies;
  $('rmailSafe').hidden = !choose && !(d.plan && d.address) && !d.has_key;
  if ($('rmailSafe').hidden) return;
  var back = d.restore || {};
  var working = back.state === 'working';
  // One thing at a time: with the key on the screen, or being typed, only what that needs is there.
  $('rmailSafeSaid').hidden = free && RMAIL.back;
  $('rmailBack').hidden = !!RMAIL.key;
  $('rmailOlder').hidden = RMAIL.back || choose || free || !!RMAIL.key;
  $('rmailBackup').hidden = RMAIL.back || !free;
  $('rmailBackupLink').textContent = d.backup_at ? 'See your backup of Rouh' : 'Set up a backup of Rouh, mail included';
  $('rmailKeyShow').hidden = !d.has_key || !copies;
  $('rmailBack').textContent = free || choose ? 'Bring back mail from an upgraded Rouh' : 'Bring mail back';
  $('rmailSafeSaid').className = free ? 'settings-note' : 'settings-help';
  $('rmailSafeHead').textContent = choose ? 'Only if you lost a machine with an earlier Rouh' : 'If this machine is lost';
  $('rmailSafeSaid').textContent = choose
    ? 'If its Rmail was upgraded, its recent mail can come back here.'
    : free ? (d.backup_at
        ? 'Your mail comes back with your own backup of Rouh, last made on ' + rmailDay(d.backup_at * 1000) + '. Only newer mail is lost.'
        : 'You have no backup of Rouh away from this machine, so all your mail is lost with it.')
    : 'Only your mail recovery key opens the locked copies of recent mail that rouh.land keeps for you'
    + (d.key_saved_at || !d.has_key ? '.' : ', so save it somewhere else: a password manager, or on paper.');
  // Mail from before this machine is here to be had: said first, with the form open for the key.
  var earlier = d.copies_earlier && !working;
  if (earlier && !RMAIL.asked) { RMAIL.asked = true; RMAIL.back = true; }
  $('rmailSaved').className = 'settings-note' + (!earlier && !d.key_saved_at ? ' bad' : '');
  $('rmailSaved').textContent = earlier
    ? rmailMail(d.copies_earlier) + ' from before this machine ' + (d.copies_earlier === 1 ? 'is' : 'are')
      + ' waiting.'
    : d.key_saved_at ? 'You saved your key on ' + rmailDay(d.key_saved_at * 1000) + '.' : 'You have not saved your key yet.';
  // While a saved key is being typed, nothing here is about this machine's own.
  $('rmailSaved').hidden = choose || free || (!d.has_key && !earlier) || ((RMAIL.back || RMAIL.key) && !earlier);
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
  // In the page, or the apps' own way of saving a file never hears it (`RouhPaper`, app/new_here.js).
  document.body.appendChild(a);
  a.click();
  setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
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

// --- shown and left -----------------------------------------------------------------------------------------------

function shown() {
  PLAN.shown = true;
  rmailLoad().then(function () {
    if (planBack()) return;
    var d = RMAIL.data || {};
    if (d.link || d.state === 'choose') linkLook();
    else planFresh();
  });
}

function hidden() {
  if (!PLAN.shown) return;
  PLAN.shown = false;
  PLAN.back = '';
  PLAN.until = 0;
  clearTimeout(PLAN.timer);
  clearTimeout(LINK.timer);
  LINK.timer = LINK.until = 0;
  LINK.note = '';
  RMAIL.key = null;
  rmailDraw();
}

// The browser's Back from Stripe's page gives this page as it was left, still opening that one.
window.addEventListener('pageshow', function (e) {
  if (!e.persisted || !PLAN.shown) return;
  PLAN.busy = '';
  rmailLoad().then(planFresh);
});

window.RouhMail = { shown: shown, hidden: hidden };
})();
