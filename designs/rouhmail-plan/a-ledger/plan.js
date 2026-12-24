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

/* Three limits: what is used of what is allowed, and what the upgrade makes of it. */
function planLimits(d, p, more) {
  var on = d.addresses.filter(function (a) { return a.awake === 'on'; });
  var first = d.addresses[0] || {};
  var caps = on.reduce(function (n, a) { return n + a.cap; }, 0);
  var most = Math.min(caps, p.limits.replies);
  var next = first.next;
  // Of the addresses that count here: one that only receives, or sleeps, sends nothing.
  var sent = on.reduce(function (n, a) { return n + a.sent_today; }, 0);
  var rows = [
    { name: 'Addresses', used: on.length, most: p.limits.addresses, said: on.length + ' of ' + p.limits.addresses,
      up: 'up to ' + p.paid.addresses },
    { name: 'Replies in 24 hours', used: sent, most: most, said: sent + ' of ' + most,
      note: most && sent >= most ? 'All used. More can go as they turn a day old.' : on.length === 1 && next ? next.cap + ' a day from ' + planDay(next.at) + '.' : '',
      up: 'up to ' + p.paid.replies + ', earned over 60 days: paying does not raise it at once' },
    { name: 'Locked copies', used: p.used.copy_bytes, most: p.limits.copy_bytes,
      said: planSize(p.used.copy_bytes) + ' of ' + planSize(p.limits.copy_bytes), 
      note: (more ? 'Copies of recent mail that only your key opens, in case this machine is lost. ' : '') + 'Kept ' + p.limits.copy_days + ' days.' + (p.state === 'grace' ? ' Yours from before stay until ' + planDay(p.until, true) + '.' : ''),
      up: planSize(p.paid.copy_bytes) + ', kept ' + p.paid.copy_days + ' days' }
  ];
  var ul = rmailEl('ul', 'rmail-limits');
  rows.forEach(function (r) {
    var li = rmailEl('li');
    var top = rmailEl('div', 'rmail-limit');
    top.appendChild(rmailEl('span', '', r.name));
    top.appendChild(rmailEl('span', 'rmail-num', r.said));
    li.appendChild(top);
    var bar = rmailEl('div', 'rmail-bar' + (r.used >= r.most && r.name !== 'Addresses' ? ' full' : ''));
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
  var buys = p.can_buy && !planInApp() && !PLAN.until && d.state === 'ready';
  box.appendChild(planLimits(d, p, buys));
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
  if (!paying && !buys && p.why_not && p.state !== 'included' && !planInApp()) box.appendChild(rmailEl('p', 'rmail-fine', p.why_not));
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
    var told = (a.said || '').replace(a.address, 'It');
    if (planInApp()) told = told.replace(/ Upgrade again and it works in full\./, '').replace(/: upgrade again and it works/, '');
    var said = told || (!a.sending ? 'Replies are off for now.' : all.length > 1 ? a.sent_today + ' of ' + a.cap + ' replies in 24 hours' + (a.sent_today >= a.cap ? '. More can go as they turn a day old.' : '') : '');
    if (said) li.appendChild(rmailEl('p', 'rmail-fine' + ((a.said && a.standing !== 'active') || (!told && a.sending && all.length > 1 && a.sent_today >= a.cap) ? ' warn' : ''), said));
    list.appendChild(li);
  });
  var p = d.plan;
  var room = !!p && d.state === 'ready' && all.length < p.limits.addresses;
  var well = all.every(function (a) { return a.standing === 'active'; });
  // One address, free: what a second takes is in the plan below. Not in the app, where nothing leads to buying.
  var sells = !!p && d.state === 'ready' && !room && p.can_buy && !planInApp() && well;
  $('rmailAdd').textContent = sells ? 'Add an address with the upgrade' : 'Add an address';
  $('rmailAdd').hidden = !sells && (!room || !well || PLAN.adding);
  $('rmailAddWhy').hidden = !room || well;
  $('rmailAddNo').hidden = !PLAN.adding;
  $('rmailHead').textContent = all.length > 1 ? 'Rouh\'s addresses' : 'Rouh\'s address';
}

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
  var before = JSON.stringify((RMAIL.data || {}).plan);
  if ((RMAIL.data || {}).state !== 'ready') return;
  planLook().then(function () {
    if (PLAN.shown && !PLAN.busy && JSON.stringify((RMAIL.data || {}).plan) !== before) rmailDraw();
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
