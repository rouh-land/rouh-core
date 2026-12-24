/* The addresses and the plan (designs/rouhmail-plan/). `PLAN` is only what the person is in the middle of:
   everything true comes from rouh.land's answer, `RMAIL.data.plan` and `.addresses`. */
var PLAN = { interval: 'month', step: '', busy: '', said: '', bad: false, back: '', until: 0, shown: false, seen: false, adding: false, timer: 0, focus: '' };
var PLAN_TERMS = 'https://rouh.land/terms/mail/#m-12';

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
      up: 'up to ' + p.paid.addresses + '. You pick each name, at the top of this page' },
    { name: 'Replies in 24 hours', used: sent, most: most, said: sent + ' of ' + most,
      note: most && sent >= most ? 'All used. More can go as they turn a day old.' : on.length === 1 && next ? 'It grows by itself: ' + next.cap + ' a day from ' + planDay(next.at) + '.'
        : on.length > 1 ? 'All addresses together. A new one starts at 10 a day and grows.' : '',
      up: 'up to ' + p.paid.replies + '. Every address starts at 10 and earns it over 60 days: paying does not raise it at once' },
    { name: 'Locked copies', used: p.used.copy_bytes, most: p.limits.copy_bytes,
      said: planSize(p.used.copy_bytes) + ' of ' + planSize(p.limits.copy_bytes), 
      note: 'Copies of recent mail that only your key opens, in case this machine is lost. Kept ' + p.limits.copy_days + ' days.' + (p.state === 'grace' ? ' Yours from before stay until ' + planDay(p.until, true) + '.' : ''),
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

function planBuy(p) {
  var box = rmailEl('div', 'rmail-buy');
  var pick = rmailEl('fieldset', 'rmail-pay');
  pick.appendChild(rmailEl('legend', 'sr-only', 'Pay by the month or by the year'));
  [['month', planMoney(p.prices.month) + ' a month', 'VAT included'], ['year', planMoney(p.prices.year) + ' a year', planMoney(p.prices.year / 12) + ' a month, VAT included']]
    .forEach(function (x) {
      var label = rmailEl('label', 'rmail-pay-one');
      var input = document.createElement('input');
      input.type = 'radio';
      input.name = 'rmailPay';
      input.id = 'rmailPay-' + x[0];
      input.checked = PLAN.interval === x[0];
      input.disabled = !!PLAN.busy;
      input.addEventListener('change', function () { PLAN.interval = x[0]; PLAN.focus = input.id; planDraw(); });
      label.appendChild(input);
      var words = rmailEl('span');
      words.appendChild(rmailEl('b', '', x[1]));
      if (x[2]) words.appendChild(rmailEl('span', 'rmail-fine', x[2]));
      label.appendChild(words);
      pick.appendChild(label);
    });
  box.appendChild(pick);
  var acts = rmailEl('div', 'setting-actions');
  acts.appendChild(planButton('rmailUpgrade', PLAN.busy === 'start' ? 'Opening the payment page...'
    : 'Upgrade for ' + planMoney(p.prices[PLAN.interval]) + ' a ' + PLAN.interval, true, function () { planAsk('start'); }));
  box.appendChild(acts);
  box.appendChild(rmailEl('p', 'settings-note', 'Within ' + p.withdraw_days + ' days you can have all your money back.'));
  var fine = rmailEl('p', 'rmail-fine', 'You pay on Stripe\'s page, and it renews each ' + PLAN.interval
    + ' until you go back to free here. Your other addresses then still receive for ' + p.grace_days
    + ' days and sleep after that; their names stay yours. By upgrading you accept the ');
  var a = rmailEl('a', '', 'Rouh Mail Terms');
  a.href = PLAN_TERMS;
  a.target = '_blank';
  a.rel = 'noopener';
  fine.appendChild(a);
  fine.appendChild(document.createTextNode('.'));
  box.appendChild(fine);
  return box;
}

/* Between the first press and the second: what changes, on which days, with this Rouh's own addresses. */
function planSure(d, p) {
  var withdraw = PLAN.step === 'withdraw';
  // A payment that failed bought no more days: going back then is at once.
  var now = withdraw || p.state === 'late';
  var extra = d.addresses.slice(p.free.addresses).map(function (a) { return a.address; });
  var many = extra.length > 1;
  var end = now ? new Date() : new Date(p.period_end);
  var gone = new Date(end.getTime() + p.grace_days * 86400000);
  var box = rmailEl('div', 'rmail-sure');
  var h = rmailEl('h5', '', withdraw ? 'Withdraw and get your money back?'
    : now ? 'Go back to free now?' : 'Go back to free on ' + planDay(p.period_end, true) + '?');
  h.tabIndex = -1;
  h.id = 'rmailSureHead';
  box.appendChild(h);
  var ul = rmailEl('ul', 'rmail-what');
  var say = function (t) { ul.appendChild(rmailEl('li', '', t)); };
  say(withdraw ? 'The upgrade ends now. Everything you paid for it goes back to your card.'
    : now ? 'The upgrade ends now. Nothing is charged, and you owe nothing.' : 'Until then nothing changes. After it nothing is charged.');
  if (!withdraw && p.withdraw_until) say('Want your money back instead? Until ' + planDay(p.withdraw_until) + ' press Withdraw from contract here.');
  say(d.addresses[0].address + ' goes on working, free.');
  if (extra.length) {
    say(planList(extra) + (many ? ' still get' : ' still gets') + ' mail until ' + planDay(gone, true) + ', but cannot send. Then '
      + (many ? 'they sleep. The names stay yours' : 'it sleeps. The name stays yours')
      + (planInApp() ? '.' : many ? ' and wake if you upgrade again.' : ' and wakes if you upgrade again.'));
  }
  say('On ' + planDay(gone, true) + ' locked copies older than ' + p.free.copy_days + ' days or past ' + planSize(p.free.copy_bytes)
    + ' are deleted. Every email already here in Rouh stays.');
  box.appendChild(ul);
  var acts = rmailEl('div', 'setting-actions');
  acts.appendChild(planButton('rmailSureYes', PLAN.busy ? 'Asking rouh.land...' : withdraw ? 'Confirm withdrawal' : now ? 'Go back to free now' : 'Go back to free on ' + planDay(p.period_end),
    true, function () { planAsk(withdraw ? 'withdraw' : 'cancel'); }));
  acts.appendChild(planButton('rmailSureNo', 'Keep the upgrade', false, function () {
    PLAN.focus = withdraw ? 'rmailWithdraw' : 'rmailDown';
    PLAN.step = '';
    planDraw();
  }));
  box.appendChild(acts);
  return box;
}

function planStep(step) {
  return function () { PLAN.step = step; PLAN.said = ''; PLAN.focus = 'rmailSureHead'; planDraw(); planSee('.rmail-sure'); };
}

/** The card, the invoices and the billing details are on rouh.land, for everything somebody pays there. */
function planBilling(p) {
  var a = rmailEl('a', 'ctl small rmail-btn', 'Card, invoices and billing');
  a.id = 'rmailBilling';
  a.href = p.billing;
  a.target = '_blank';
  a.rel = 'noopener';
  return a;
}

function planActions(p) {
  var acts = rmailEl('div', 'setting-actions');
  var app = planInApp();
  var add = function (id, text, primary, act) { acts.appendChild(planButton(id, text, primary, act)); };
  var ask = function (what) { return function () { planAsk(what); }; };
  // Going on paying is buying, so not in the app.
  if (p.state === 'ending' && !app) add('rmailKeep', PLAN.busy === 'keep' ? 'Asking rouh.land...' : 'Keep it for ' + planMoney(p.cents) + ' a ' + planEvery(p.interval), true, ask('keep'));
  if (p.state === 'paid' && p.interval === 'month' && !app)
    add('rmailYearly', PLAN.busy === 'yearly' ? 'Opening...' : 'Pay ' + planMoney(p.prices.year) + ' a year instead', false, ask('yearly'));
  if (p.billing && !app) acts.appendChild(planBilling(p));
  if (p.state !== 'ending') add('rmailDown', 'Go back to free', false, planStep('cancel'));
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

/** On a phone the step can open below the screen: brought into it, whole when it fits. */
function planSee(what) { rmailTo($('rmailPlan').querySelector(what), true); }

function planWithdraw(p) {
  var row = rmailEl('div', 'rmail-withdraw');
  row.appendChild(planButton('rmailWithdraw', 'Withdraw from contract here', false, planStep('withdraw')));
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
  if (!paying) PLAN.step = '';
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
  if (p.state === 'late' && !planInApp()) {
    var mend = rmailEl('div', 'setting-actions');
    mend.appendChild(planButton('rmailCard', PLAN.busy === 'portal' ? 'Opening...' : 'Update your card', PLAN.step !== 'cancel', function () { planAsk('portal'); }));
    box.appendChild(mend);
    box.appendChild(rmailEl('p', 'rmail-fine', 'Another card pays it at once, on Stripe\'s page. Then come back here.'));
  }
  var buys = p.can_buy && !planInApp() && !PLAN.until && d.state === 'ready';
  box.appendChild(planLimits(d, p, buys));
  if (PLAN.step) box.appendChild(planSure(d, p));
  else if (PLAN.until || d.state !== 'ready') ; // Nothing to press until rouh.land has answered.
  else if (paying) {
    box.appendChild(planActions(p));
    if (p.withdraw_until) box.appendChild(planWithdraw(p));
  } else if (buys) box.appendChild(planBuy(p));
  if (!paying && p.billing && !PLAN.step && !planInApp()) {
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

/** One thing asked of the plan: kept at rouh.land, done there within seconds, and looked at until it is. */
function planAsk(what) {
  if (PLAN.busy) return;
  PLAN.busy = what;
  PLAN.back = '';
  planSay('');
  planDraw();
  rmailPost('/api/settings/rouh-address/plan', { what: what, interval: PLAN.interval, terms: ((RMAIL.data || {}).plan || {}).terms })
    .then(function (out) { if (out) planWait(out.ask, Date.now() + 90000); }).catch(planFailed);
}

function planFailed(err) {
  PLAN.busy = '';
  planSay(err.message, true);
  planDraw();
}

function planWait(ask, until) {
  if (ask.state === 'ready') {
    // Stripe's page, in this tab: it comes back here.
    location.href = ask.url;
    return;
  }
  if (ask.state === 'failed') { planFailed(new Error(ask.said)); return; }
  if (ask.state === 'done') {
    var step = PLAN.step;
    PLAN.busy = '';
    PLAN.step = '';
    // Said at the top of the card, where its heading has just changed.
    PLAN.back = step === 'withdraw' ? 'Withdrawn. Your money is on its way back, and a confirmation is in your email.' : '';
    rmailDraw();
    $('rmailPlanHead').tabIndex = -1;
    $('rmailPlanHead').focus({ preventScroll: true });
    rmailTo($('rmailPlan'), true);
    return;
  }
  if (Date.now() > until) { planFailed(new Error('rouh.land is slow just now. It is still being done: look here again in a minute.')); return; }
  setTimeout(function () {
    planLook(ask.id).then(function (out) { if (out) planWait(out.ask || ask, until); }).catch(planFailed);
  }, 1500);
}

/** The plan as rouh.land has it now. */
function planLook(id) {
  return rmailAsk('/api/settings/rouh-address/plan' + (id ? '?ask=' + encodeURIComponent(id) : '')).then(function (out) {
    if (out) RMAIL.data = out.summary;
    return out;
  });
}

/** Back from Stripe's page: rouh.land hears of the payment within seconds, so it is asked until it has. */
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
  if (how !== 'paid' || !state) return false;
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
  planLook('').then(function () {
    if (PLAN.shown && !PLAN.step && !PLAN.busy && JSON.stringify((RMAIL.data || {}).plan) !== before) rmailDraw();
  }).catch(function () {});
}

function planBackLook() {
  planLook('').catch(function () {}).then(function () {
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
