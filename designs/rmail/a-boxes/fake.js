/* Made-up mail, and a small stand-in for Rouh's side of it (`rouh/rmail.py`), so the prototype can be pressed.
   #~off, #~choose, #~empty, #~many, #~away, #~paused and #~nosend open it in those states. */
var NOW_S = Date.now() / 1000, H = 3600, D = 86400;
var MODE = (location.hash.match(/~([a-z]+)/) || [])[1] || '';
var P = {}, T = [], M = 0;
function person(id, name, addr, verdict, box, more) {
  P[id] = Object.assign({ id: id, name: name, addr: addr, confirmed: true, verdict: verdict, box: box || 'inbox', bundled: false, notify: false, made_at: NOW_S }, more || {});
}
function msg(p, ago, text, more) {
  return Object.assign({ id: ++M, out: false, from: P[p].addr, name: P[p].name, to: 'quiet.harbour@rouhmail.com', at: NOW_S - ago, text: text, quoted: '', confirmed: P[p].confirmed, trackers: 0, state: '', why: '', files: [] }, more || {});
}
function me(p, ago, text, more) { return msg(p, ago, text, Object.assign({ out: true, from: 'quiet.harbour@rouhmail.com', to: P[p].addr, state: 'sent' }, more || {})); }
function talk(p, subject, messages, more) {
  T.push(Object.assign({ id: T.length + 1, p: p, subject: subject, title: '', messages: messages, isnew: false, muted: false, note: '', pile: '', pile_at: 0, back_at: 0, trashed_at: 0, box: '' }, more || {}));
}
person(1, 'Ana Lindqvist', 'ana@harbourworks.example', 'yes', 'inbox', { notify: true });
person(2, 'Tomas Berg', 'tomas@oakandpine.example', 'yes');
person(3, 'Coast Ferries', 'bookings@coastferries.example', 'yes');
person(4, 'Mira Okafor', 'mira@studiofold.example', 'yes');
person(5, 'Jon Hale', 'jon@northgate.example', 'yes');
person(6, 'Shipyard builds', 'builds@shipyard.example', 'yes', 'inbox', { bundled: true });
person(7, 'The Tidewater Letter', 'letters@tidewater.example', 'yes', 'reading');
person(8, 'Small Kitchens', 'post@smallkitchens.example', 'yes', 'reading');
person(9, 'Lamp & Wick', 'receipts@lampandwick.example', 'yes', 'receipts');
person(10, 'Boat Insure', 'hello@boatinsure.example', 'yes');
person(11, 'Petra Novak', 'petra@lakesidechoir.example', '');
person(12, 'Bright Leads', 'offers@brightleads.example', '');
person(13, 'Ana Lindqvist', 'ana@harbourworks.example', '', 'inbox', { confirmed: false });
person(14, 'Pushy Sales', 'no@pushy.example', 'no');
person(15, 'Dr. Wilhelmina Featherstonehaugh-Cholmondeley, Harbour Heritage Trust', 'wilhelmina.featherstonehaugh-cholmondeley@harbour-heritage-trust.example', 'yes');
if (MODE !== 'empty') {
  talk(1, 'Lease for the boathouse, two questions', [
    msg(1, 3 * D, 'Hi,\n\nThe landlord sent the lease back. Two things before we sign:\n\n1. The deposit is three months, not two.\n2. They want the keys back by 10 January.\n\nCould you tell me by Friday whether that works?\n\nAna', { files: [{ part: 0, name: 'Lease-draft-3.pdf', size: 182000, kind: 'documents' }] }),
    me(1, 2 * D, 'Hello Ana,\n\nThree months is fine. I will ask about the keys and write again tomorrow.\n\nRouh'),
    msg(1, 20 * 60, 'Thank you, that was quick. They now say 17 January for the keys, so we only need your yes on the deposit.\n\nAna', { quoted: 'Three months is fine. I will ask about the keys and write again tomorrow.' })], { isnew: true });
  talk(2, 'Kitchen shelves: Thursday or Monday?', [msg(2, 2 * H, 'The oak came in early. I can fit the shelves on Thursday at 9 or Monday at 14. Which suits you?\n\nTomas', { files: [{ part: 0, name: 'shelf-sketch.png', size: 64000, kind: 'pictures' }] })], { isnew: true });
  [['Deploy finished: site-2214', 'All checks passed in 4 minutes.', 50 * 60], ['Deploy finished: site-2213', 'All checks passed in 5 minutes.', 5 * H], ['Deploy failed: site-2212', 'The image step ran out of space.', 9 * H], ['Deploy finished: site-2211', 'All checks passed.', 3 * D]].forEach(function (x, i) { talk(6, x[0], [msg(6, x[2], x[1])], { isnew: i < 3 }); });
  talk(3, 'Your crossing on 28 December, booking 7Q4-KLM', [msg(3, 26 * H, 'Booking 7Q4-KLM\nOne car, two people. Check in by 07:15, sailing at 08:00 from gate 3.\n\nhttps://coastferries.example/booking/7Q4-KLM')], { pile: 'aside', pile_at: NOW_S - D });
  talk(4, 'Can you send the logo files again?', [msg(4, 30 * H, 'The link has run out. Could you send the logo as SVG again, please?\n\nMira')], { pile: 'later', pile_at: NOW_S - D });
  talk(5, 'Numbers for the January meeting', [msg(5, 40 * H, 'Here is the sheet. Tell me if row 14 looks wrong to you too.\n\nJon', { files: [{ part: 0, name: 'January.xlsx', size: 22000, kind: 'sheets' }] })], { pile: 'later', pile_at: NOW_S - 2 * H });
  talk(4, 'Invoice 2026-118', [msg(4, 5 * D, 'Invoice attached, due in 14 days.', { files: [{ part: 0, name: 'Invoice-2026-118.pdf', size: 41000, kind: 'documents' }] })]);
  talk(5, 'Lunch in the new year', [msg(5, 6 * D, 'Shall we say the second week of January?'), me(5, 5.6 * D, 'Gladly. Wednesday the 13th at 12:30?')], { note: 'Ask Mira to join' });
  talk(15, 'Regarding the forthcoming restoration of the eighteenth-century harbour wall and the many permissions that it will unfortunately require', [msg(15, 7 * D, 'Dear all, please find below the list of permissions.'), me(15, 6.9 * D, 'Thank you. Could you send the map as well?', { state: 'failed', why: 'Their mailbox is full.' })], { muted: true });
  var tide = 'The tide tables for January are out, and the first big spring tide falls on the 5th.\n\nLast month forty of you wrote in about winter moorings. Three things came up again and again: lines that chafe, covers that hold water, and batteries left on charge.\n\nLines first. A bowline over a bare cleat saws itself through in one storm. Put a hose over it, or better, a leather sleeve, and look at it every week.\n\n';
  talk(7, 'Winter moorings, and what forty of you do about them', [msg(7, 7 * H, tide + tide + tide + 'See you in January.', { trackers: 1 })]);
  talk(8, 'Six soups that keep for a week', [msg(8, 2 * D, 'Start with onions, always. Slowly, in more butter than feels right, until they are the colour of a violin.\n\nThen choose: barley and mushroom, red lentil, white bean with sage.')]);
  talk(9, 'Receipt for your order 88120', [msg(9, D, '2 x lamp oil, 1 x wick. Total 24.60 euro.')]);
  talk(9, 'Receipt for your order 87002', [msg(9, 24 * D, '1 x storm lantern. Total 61.00 euro.')]);
  talk(10, 'Your policy renews on 31 January', [msg(10, 8 * D, 'Nothing to do unless something changed.')], { back_at: NOW_S + 5 * D });
  talk(11, 'Could Rouh help us with the spring concert?', [msg(11, 40 * 60, 'Hello, Ana gave me this address. We need somebody to keep the list of who sings on which evening. Would that be possible?\n\nPetra Novak, Lakeside Choir')], { isnew: true });
  talk(12, 'Quick question about your growth goals', [msg(12, 4 * H, 'Are you the right person to talk to about 10x more leads? Just reply YES.')], { isnew: true });
  talk(13, 'Urgent: new bank details', [msg(13, 90 * 60, 'Please pay the deposit to this account instead, today.')], { isnew: true });
  talk(14, 'Last chance', [msg(14, 3 * D, 'Buy.')]);
  var forty = []; for (var k = 0; k < 40; k++) forty.push((k % 2 ? me : msg)(5, 20 * D - k * 6 * H, 'Message ' + (k + 1) + ' about where the mast should stand, and why it should not.'));
  talk(5, 'Where the mast should stand', forty);
  talk(2, 'No words, only a drawing', [msg(2, 12 * D, '', { files: [{ part: 0, name: 'hinge.png', size: 88000, kind: 'pictures' }] })]);
}
if (MODE === 'many') for (var i = 0; i < 900; i++) talk(1 + (i % 5), 'Older conversation ' + (i + 1), [msg(1 + (i % 5), 9 * D + i * 3 * H, 'Some words from a while ago.')], { isnew: i < 57 });
function boxOf(t) { var p = P[t.p]; return p.verdict === 'no' ? 'out' : !p.verdict ? 'people' : t.box || p.box; }
function last(t) { return t.messages[t.messages.length - 1]; }
function row(t) {
  var p = P[t.p], l = last(t), n = function (k) { return t.messages.reduce(function (a, m) { return a + (k === 'files' ? m.files.length : m[k]); }, 0); };
  return { id: t.id, who: p.name, addr: p.addr, sender: p.id, confirmed: p.confirmed, box: boxOf(t), title: t.title || t.subject, subject: t.subject, renamed: !!t.title, preview: l.text.replace(/\s+/g, ' ').slice(0, 220), at: l.at,
    count: t.messages.length, files: n('files'), trackers: n('trackers'), 'new': t.isnew, muted: t.muted, note: t.note, pile: t.pile, back_at: t.back_at, answered: l.out, unsent: l.out && l.state === 'failed', trashed: !!t.trashed_at };
}
function live(f) { return T.filter(function (t) { return !t.trashed_at && ['people', 'out'].indexOf(boxOf(t)) < 0 && f(t); }).sort(function (a, b) { return last(b).at - last(a).at; }); }
function soon(t) { return t.back_at && t.back_at <= Date.now() / 1000; }
function waiting() { return Object.keys(P).map(function (k) { return P[k]; }).filter(function (p) { return !p.verdict && T.some(function (t) { return t.p === p.id; }); }); }
function counts() {
  return { 'new': live(function (t) { return boxOf(t) === 'inbox' && t.isnew && !t.back_at; }).length, due: live(soon).length, later: live(function (t) { return t.pile === 'later'; }).length, aside: live(function (t) { return t.pile === 'aside'; }).length,
    back: live(function (t) { return t.back_at && !soon(t); }).length, people: waiting().length };
}
function bundled(list) {
  var out = [], by = {};
  list.forEach(function (t) {
    if (!P[t.p].bundled) { out.push(row(t)); return; }
    if (by[t.p]) return;
    by[t.p] = 1;
    var all = live(function (x) { return x.p === t.p && boxOf(x) === boxOf(t) && !x.pile && !x.back_at; }), fresh = all.filter(function (x) { return x.isnew; });
    out.push(Object.assign(row(t), all.length > 1 ? { bundle: { n: all.length, 'new': fresh.length, ids: fresh.map(function (x) { return x.id; }) } } : {}));
  });
  return out;
}
function people(list) {
  return list.map(function (p) {
    var mine = T.filter(function (t) { return t.p === p.id; }).sort(function (a, b) { return last(b).at - last(a).at; }), r = mine.length ? row(mine[0]) : {};
    return Object.assign({}, p, { n: mine.length, thread: r.id, title: r.title, preview: r.preview, at: r.at });
  });
}
function standing() { return { state: MODE === 'off' ? 'off' : MODE === 'choose' ? 'choose' : MODE === 'away' ? 'trouble' : 'ready', address: MODE === 'off' || MODE === 'choose' ? '' : 'quiet.harbour@rouhmail.com', said: MODE === 'off' ? 'Rouh\'s own email addresses are not switched on yet.' : MODE === 'away' ? 'rouh.land could not be reached. It is asked again by itself.' : MODE === 'paused' ? 'Sending from this address is paused: three letters came back in one day. Mail still comes in. Write to abuse@rouhmail.com to object.' : '', told: MODE === 'paused', sending: MODE !== 'paused' && MODE !== 'nosend', writing: MODE !== 'paused' && MODE !== 'nosend', any: ['off', 'choose', 'away'].indexOf(MODE) < 0 && T.length > 0 }; }
function answerGet(u) {
  var q = u.searchParams, v = q.get('view'), after = Number(q.get('after') || 0), out = Object.assign({ view: v, counts: counts(), rows: [], more: '' }, standing());
  if (/threads$/.test(u.pathname)) {
    out.threads = q.get('ids').split(',').map(function (i) { return T.filter(function (t) { return t.id === Number(i); })[0]; }).filter(Boolean).map(function (t) {
      return Object.assign(row(t), { person: P[t.p], earlier: 0, messages: t.messages, reply_to: t.messages.some(function (m) { return !m.out; }) ? P[t.p].name : '', no_reply: !P[t.p].confirmed ? P[t.p].addr.split('@')[1] + ' did not confirm that this came from them, so Rouh does not answer it.' : boxOf(t) === 'people' ? 'Let them in first, then you can answer.' : MODE === 'paused' ? standing().said : MODE === 'nosend' ? 'Replies are not switched on yet at rouh.land.' : '' });
    });
    return out;
  }
  if (!T.length && standing().state !== 'ready') return out;
  if (['off', 'choose', 'away'].indexOf(MODE) >= 0) return out;
  function cut(list) { out.more = list.length > after + 40 ? String(after + 40) : ''; return list.slice(after, after + 40); }
  if (v === 'inbox') {
    out.waiting = people(waiting()).sort(function (a, b) { return b.at - a.at; }).slice(0, 3);
    out.due = live(soon).map(row);
    out.fresh = bundled(live(function (t) { return boxOf(t) === 'inbox' && t.isnew && !t.back_at; })).slice(0, 60);
    var has = {}; out.fresh.forEach(function (r) { if (r.bundle) has[r.sender] = 1; });
    out.rows = cut(bundled(live(function (t) { return boxOf(t) === 'inbox' && !t.isnew && !t.pile && !t.back_at && !has[t.p]; })));
  } else if (v === 'reading' || v === 'receipts') {
    out.rows = cut(bundled(live(function (t) { return boxOf(t) === v && !t.pile && !t.back_at; }))).map(function (r) { var t = last(T.filter(function (x) { return x.id === r.id; })[0]).text; r.text = t; r.cut = false; return r; });
  } else if (v === 'people') out.rows = people(waiting()).sort(function (a, b) { return b.at - a.at; });
  else if (v === 'kept-out') out.rows = people(Object.keys(P).map(function (k) { return P[k]; }).filter(function (p) { return p.verdict === 'no'; }));
  else if (v === 'later' || v === 'aside') out.rows = live(function (t) { return t.pile === v; }).map(row);
  else if (v === 'back') out.rows = live(function (t) { return t.back_at && !soon(t); }).map(row);
  else if (v === 'trash') out.rows = T.filter(function (t) { return t.trashed_at; }).map(row);
  else if (v === 'find') { var w = (q.get('q') || '').toLowerCase().split(/\s+/).filter(Boolean); if (w.length) out.rows = cut(live(function (t) { var s = JSON.stringify([t.subject, t.title, t.note, P[t.p].name, P[t.p].addr, t.messages.map(function (m) { return m.text; })]).toLowerCase(); return w.every(function (x) { return s.indexOf(x) >= 0; }); })).map(row); }
  else if (v === 'from') { var pid = Number(q.get('sender')); out.person = P[pid]; out.rows = T.filter(function (t) { return t.p === pid && !t.trashed_at; }).map(row); out.total = out.rows.length; }
  else if (v === 'files') {
    var all = []; live(function () { return true; }).forEach(function (t) { t.messages.forEach(function (m) { m.files.forEach(function (f) { all.push({ id: m.id, message: m.id, part: f.part, name: f.name, kind: f.kind, size: f.size, at: m.at, thread: t.id, title: t.title || t.subject, who: P[t.p].name }); }); }); });
    out.kinds = {}; all.forEach(function (f) { out.kinds[f.kind] = (out.kinds[f.kind] || 0) + 1; });
    out.rows = all.filter(function (f) { return !q.get('kind') || f.kind === q.get('kind'); });
  }
  return out;
}
var KEEP = ['box', 'isnew', 'muted', 'pile', 'pile_at', 'back_at', 'trashed_at', 'title', 'note'];
function answerPost(path, b) {
  var t = Date.now() / 1000;
  if (/sender$/.test(path)) { var p = P[b.id], was = { verdict: p.verdict, box: p.box }; ['verdict', 'box', 'bundled', 'notify'].forEach(function (k) { if (k in b) p[k] = b[k]; }); return { person: p, was: was, counts: counts() }; }
  if (/reply$/.test(path)) { var c = T.filter(function (x) { return x.id === b.id; })[0]; c.messages.push(me(c.p, 0, b.text, { state: 'queued' })); c.pile = ''; c.isnew = false; return answerGet(new URL('/api/rmail/threads?ids=' + b.id, 'http://x.example')); }
  if (/write$/.test(path)) { person(99, b.to, b.to, 'yes'); talk(99, b.subject, [me(99, 0, b.text, { state: 'queued' })]); return { id: T.length, counts: counts() }; }
  if (/check$/.test(path)) return { state: standing().state, notice: MODE === 'off' ? 'Still not on.' : MODE === 'away' ? 'rouh.land still cannot be reached.' : 'Nothing new.' };
  if (b.do === 'undo') { b.was.forEach(function (w) { Object.assign(T.filter(function (x) { return x.id === w.id; })[0], w); }); return { was: [], counts: counts() }; }
  var mine = T.filter(function (x) { return b.ids.indexOf(x.id) >= 0; });
  var before = mine.map(function (x) { var o = { id: x.id }; KEEP.forEach(function (k) { o[k] = x[k]; }); return o; });
  if (b.do === 'merge') { var keep = mine[0]; mine.slice(1).forEach(function (x) { keep.messages = keep.messages.concat(x.messages); T.splice(T.indexOf(x), 1); }); keep.messages.sort(function (x, y) { return x.at - y.at; }); keep.title = b.text; return { was: [], id: keep.id, counts: counts() }; }
  mine.forEach(function (x) {
    if (b.do === 'seen') { x.isnew = false; if (soon(x)) x.back_at = 0; } else if (b.do === 'new') x.isnew = true;
    else if (b.do === 'later' || b.do === 'aside') { x.pile = b.do; x.pile_at = t; x.isnew = false; x.back_at = 0; } else if (b.do === 'done') x.pile = '';
    else if (b.do === 'back') { x.back_at = b.at; x.pile = ''; x.isnew = false; } else if (b.do === 'now') x.back_at = 0; else if (b.do === 'move') x.box = b.to;
    else if (b.do === 'mute') { x.muted = true; x.isnew = false; } else if (b.do === 'unmute') x.muted = false; else if (b.do === 'trash') { x.trashed_at = t; x.pile = ''; x.isnew = false; }
    else if (b.do === 'restore') x.trashed_at = 0; else if (b.do === 'rename') x.title = b.text; else if (b.do === 'note') x.note = b.text;
  });
  return { was: before, counts: counts() };
}
window.fetch = function (path, o) {
  var u = new URL(path, 'http://rouh.example'), got = o && o.method === 'POST' ? answerPost(u.pathname, JSON.parse(o.body)) : answerGet(u);
  return Promise.resolve({ ok: true, status: 200, json: function () { return Promise.resolve(JSON.parse(JSON.stringify(got))); } });
};
