// Stands in for Rouh's page and for rouh.land: made-up names, and every count is worked out from DATA.
function $(id) { return document.getElementById(id); }
var AT = '@rouhmail.com', DAY = 86400000, NOW = Date.now(), H = location.hash.slice(1);
function iso(days) { return new Date(NOW + days * DAY).toISOString(); }
function whenWords(s) { return new Date(s * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) + ', ' + new Date(s * 1000).toTimeString().slice(0, 5); }
function copyTheOldWay() { return Promise.resolve(); }
if (/^app/.test(H)) Object.defineProperty(navigator, 'userAgent', { value: navigator.userAgent + ' RouhMobile/1.0' });
var GB = 1073741824;
var FREE = { addresses: 1, replies: 50, copy_days: 30, copy_bytes: GB }, PAID = { addresses: 5, replies: 200, copy_days: 90, copy_bytes: 5 * GB };
function address(name, cap, sent, more) {
  return Object.assign({ address: name + AT, standing: 'active', awake: 'on', said: '', sending: true, send_new: false, cap: cap, sent_today: sent, next: null }, more || {});
}
function plan(state, d, more) {
  var full = ['paid', 'ending', 'late', 'included'].indexOf(state) >= 0;
  return Object.assign({ state: state, interval: full ? 'month' : '', cents: full ? 600 : 0, currency: 'EUR', prices: { month: 600, year: 6000 }, until: '', period_end: full ? iso(21) : '',
    withdraw_until: '', can_buy: !full, why_not: '', limits: full ? PAID : FREE, free: FREE, paid: PAID,
    used: { addresses: d.addresses.length, replies: d.addresses.reduce(function (n, a) { return n + a.sent_today; }, 0), copy_bytes: (full ? 214 : 38) * 1048576 },
    grace_days: 30, late_days: 14, withdraw_days: 14, terms: 'v', billing: full && state !== 'included' || state === 'grace' ? 'https://rouh.land/registry/birth/account/billing/' : '', ask: null }, more || {});
}
var MAILS = [
  { id: 4, direction: 'in', from: 'mira@harbour.example', from_name: 'Mira Lane', to: 'robin' + AT, subject: 'Friday at ten?', at: NOW / 1000 - 3600, unread: true, verified: true, files: 0, state: '', why: '', text: 'Hello Rouh,\n\nCan we move Friday to ten? The room is free until noon.\n\nMira' },
  { id: 3, direction: 'out', from: 'robin' + AT, from_name: '', to: 'desk@northline.example', subject: 'Re: Your table on Thursday', at: NOW / 1000 - 90000, unread: false, verified: false, files: 0, state: 'sent', why: '', text: 'Yes, for four, at eight.' },
  { id: 2, direction: 'in', from: 'desk@northline.example', from_name: 'Northline', to: 'robin' + AT, subject: 'Your table on Thursday', at: NOW / 1000 - 100000, unread: false, verified: true, files: 1, state: '', why: '', text: 'Shall we keep it for four?' }
];
for (var i = 0; i < 9; i++) MAILS.push(Object.assign({}, MAILS[2], { id: 200 - i, subject: 'The menu for week ' + (50 - i), files: 0, at: NOW / 1000 - (2 + i * 3) * 86400 }));
function world(h) {
  h = h.replace(/-(sure)$/, '');
  var d = { state: 'ready', told: false, sending: true, hold_days: 30, took_at: NOW / 1000 - 200, copy_days: 30, copies: 12, copies_earlier: 0, has_key: true, key_saved_at: NOW / 1000 - 5 * 86400, missed: {},
            restore: {}, messages: MAILS, addresses: [address('robin', 10, 3, { next: { cap: 25, at: iso(12) } })] };
  var many = function () { d.addresses = [address('robin', 200, 14), address('quiet.otter', 10, 2, { next: { cap: 25, at: iso(9) } }), address('harbour.desk', 25, 0)]; };
  h = h.replace(/^app-?/, '');
  if (/^(paid|sure|late|ending|grace|withdrawn|asleep|withdraw|five|new|included|adding|year|paused)/.test(h)) many();
  if (h === 'five') { d.addresses.push(address('maximiliana.konstantinova.home', 10, 0), address('orders', 10, 10)); }
  if (h === 'new' || h === 'thanks' || h === 'back') d.addresses = [address('robin', 10, 3, { next: { cap: 25, at: iso(12) } })];
  if (h === 'long') d.addresses = [address('maximiliana.konstantinova.home', 50, 50)];
  if (h === 'paused') { d.addresses[1].standing = 'paused'; d.addresses[1].sending = false; d.addresses[1].said = 'Sending is paused: two people marked its mail as spam. It still receives. Write to abuse@rouh.is if that is wrong.'; }
  d.plan = plan('free', d);
  if (/^(paid|sure|adding|five|paused|new|withdraw$|thanks)/.test(h)) d.plan = plan('paid', d, { withdraw_until: /^(new|withdraw|thanks)/.test(h) ? iso(11) : '', period_end: h === 'thanks' ? iso(31) : iso(21) });
  if (h === 'year') d.plan = plan('paid', d, { interval: 'year', cents: 6000, period_end: iso(300) });
  if (h === 'ending') d.plan = plan('ending', d);
  if (h === 'late') d.plan = plan('late', d, { until: iso(9) });
  if (h === 'included') d.plan = plan('included', d);
  if (h === 'withdrawn') h = 'grace';
  if (h === 'grace' || h === 'asleep') {
    d.addresses.slice(1).forEach(function (a) {
      a.awake = h === 'grace' ? 'receives' : 'asleep'; a.sending = false; a.sent_today = 0;
      a.said = h === 'grace' ? a.address + ' came with the paid plan, which has ended. It still receives mail until ' + planDay(iso(22), true) + ' and can\'t send. Upgrade again and it works in full.' : a.address + ' came with the paid plan, which has ended, so it takes no mail now. The name stays this Rouh\'s: upgrade again and it works.';
    });
    d.addresses[0].cap = 50;
    d.plan = plan(h === 'grace' ? 'grace' : 'free', d, { until: iso(22), used: { addresses: 3, replies: 14, copy_bytes: (h === 'grace' ? 214 : 38) * 1048576 } });
  }
  if (h === 'closed') d.plan = plan('free', d, { can_buy: false, why_not: 'The upgrade is not on sale yet.' });
  if (h === 'empty') { d.messages = []; d.addresses[0].sent_today = 0; d.plan = plan('free', d, { used: { addresses: 1, replies: 0, copy_bytes: 0 } }); }
  if (h === 'choose') { d = Object.assign(d, { state: 'choose', addresses: [], has_key: false, messages: [], suggest: ['pip', 'anna', 'ember'], used: 0 }); d.plan = plan('free', d, { can_buy: false, why_not: 'Create Rouh\'s address first: the first one is free.', used: { addresses: 0, replies: 0, copy_bytes: 0 } }); }
  if (h === 'alone' || h === 'trouble') { d.state = h; d.said = 'rouh.land did not answer.'; if (h === 'alone') { d.addresses = []; d.plan = null; d.has_key = false; } }
  if (h === 'missed') d.missed = { total: 2, newest: [{ id: 1, from: 'lena@meadow.example', subject: 'Keys', received_at: iso(-41), told: 'told', why: '' }, { id: 2, from: 'news@paper.example', subject: 'News', received_at: iso(-43), told: 'not', why: 'list' }] };
  d.copy_days = d.plan ? d.plan.limits.copy_days : 30;
  return d;
}
var DATA = world(H);
var ASK = { id: 'a1', state: 'new', n: 0 };
window.fetch = function (url, opts) {
  var body = opts && opts.body ? JSON.parse(opts.body) : {}, out = DATA;
  var look = function (n) { return n === 'anna' ? { state: 'taken', name: n, why: n + AT + ' is taken.' } : { state: 'free', name: n, address: n + AT, terms: 'v' }; };
  if (/name\/look/.test(url)) out = body.names ? { looks: body.names.map(look) } : look(body.name);
  else if (/address\/name/.test(url)) { DATA.state = 'ready'; DATA.addresses.push(address(body.name, 10, 0)); DATA.plan.used.addresses++; DATA.plan.can_buy = DATA.plan.state === 'free'; DATA.has_key = true; out = { state: 'ready', summary: DATA }; }
  else if (/message/.test(url)) { var m = MAILS.filter(function (x) { return String(x.id) === url.split('=')[1]; })[0]; out = Object.assign({}, m, { files: [] }); }
  else if (/key$/.test(url)) out = { key: 'RMAIL-7K2M9-4QHTX-1C8VN-E5RJD-3WBPA', text: '', file: 'k.txt' };
  else if (/address\/plan/.test(url)) {
    if (opts && opts.method === 'POST') { ASK = { id: 'a1', what: body.what, state: 'new', n: 0 }; out = { ask: ASK }; }
    else {
      if (ASK.state === 'new' && ++ASK.n > 0 && ASK.what && !/^(start|portal|yearly)$/.test(ASK.what)) {
        ASK.state = 'done';
        DATA = world(ASK.what === 'cancel' ? 'ending' : ASK.what === 'keep' ? 'paid' : 'grace');
      }
      out = { ask: ASK, summary: DATA };
    }
  }
  return new Promise(function (ok) { setTimeout(function () { ok({ ok: true, status: 200, json: function () { return Promise.resolve(JSON.parse(JSON.stringify(out))); } }); }, 60); });
};
function start() {
  rmailLoad().then(function () {
    if (/^sure|-sure$/.test(H)) $('rmailDown').click();
    if (/^withdraw$|-withdraw$/.test(H)) $('rmailWithdraw').click();
    if (H === 'adding') $('rmailAdd').click();
    if (H === 'opening') $('rmailUpgrade').click();
    if (H === 'open') document.querySelector('.rmail-pick').click();
    if (H === 'key') $('rmailKeyShow').click();
    if (H === 'back') { PLAN.until = Date.now() + 120000; planDraw(); }
    if (H === 'thanks') planBackLook();
    if (H === 'more') $('rmailMore').click();
    if (H === 'withdrawn') { PLAN.back = 'Withdrawn. Your money is on its way back, and a confirmation is in your email.'; planDraw(); }
    if (H === 'failed') { planSay('Stripe did not answer as it should, so nothing was changed and nothing was charged. Try again in a few minutes.', true); planDraw(); }
  });
}
