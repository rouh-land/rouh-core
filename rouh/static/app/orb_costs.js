/* Rouh's page, what the models cost, in the orb's place
 * (out of app/orb.js).
 *
 * Nothing here runs when the module is loaded: app/orb.js calls wireOrbUsage()
 * at the place in it where this code used to be, so everything happens in
 * the order it always did.
 */
import { goToAddress } from 'app/cards.js';
import { $, el, linkTo } from 'app/helpers.js';
import { orbExpand, orbTipHide, ORBX } from 'app/orb.js';
import { orbPanelShow } from 'app/orb_panel.js';

/* ---------- what the models cost, in the orb's place -------------------
 *
 * Petar, 29 September 2026 (fr_f861da23d084): "On the full screen of the
 * orb, I would like an icon button next to volume that will give me a
 * screen with [stats] on LLM usage instead of orb. Pull from our log and
 * give me a day by day cost split in models". 3 October (fr_f318d715a378):
 * the calls beside the cost, what one call costs, and what the calls were
 * for. 4 October (fr_2b021ac5bac9): the day by day chart as upright bars.
 *
 * Petar, 12 and 15 November 2026 (task 182): "currently I have great charts
 * but drill down is not possible", and "build the drilldowns so I can try to
 * understand through them what is going on". So every bar, part of a bar
 * and row can be pressed, and goes one level down: the total paid per use,
 * a company, a model, a use, a day, the chat, job or page that started the
 * calls, the calls, and one call with why it cost what it did. The trail at
 * the top says where he is, every step of it can be pressed, and Up one
 * level, or Escape, goes one step back; at the top Escape is the orb again.
 *
 * Every level is one question to the server (`rouh/usage_drill.py`), which
 * adds the log up in the database: /api/usage/level, /api/usage/calls and
 * /api/usage/call. Nothing is priced or added up here.
 */

//: A colour for each of a level's largest rows, from the page's own palette.
// Never the accent, which is the screen's own colour for what can be pressed, and never
// the amber of a rise.
var OU_COLOURS = ['#ab8ff3', '#4cc4b0', '#f07ea2', '#72a6f7', '#7ec86c', '#d9dee6'];
//: Each company keeps its colour on every view; anything else is given one by its own name,
//: so the same model, use or chat is the same colour wherever it appears.
var OU_FIXED = { anthropic: '#ab8ff3', openai: '#4cc4b0', voyage: '#f07ea2', google: '#72a6f7', xai: '#7ec86c' };
function ouColour(key) {
  if (OU_FIXED[key]) return OU_FIXED[key];
  var h = 0;
  for (var i = 0; i < key.length; i++) h = (h * 31 + key.charCodeAt(i)) >>> 0;
  return OU_COLOURS[h % OU_COLOURS.length];
}
//: The default order down, as the server has it (`usage_drill.ORDER`).
var OU_ORDER = ['purpose', 'provider', 'model', 'day', 'origin', 'person'];

/**
 * Where the screen is: the period, the choices made on the way down in the
 * order they were made, what the level is split by, and whether it shows the
 * level, its calls or one call.
 * @type {{seq: number, period: {kind: string, at: string, start: string, end: string},
 *   filters: Array<[string, string]>, by: string, view: string, call: number, order: string,
 *   offset: number, last: any, trail: any, thin: (() => void) | null,
 *   unpriced: boolean, side: any}}
 *
 * `unpriced` is the view of the calls with no price only (Petar, 18 November 2026: "make
 * the number a link and it should ... show us ONLY the calls without price. so I can drill
 * in the same way"), and `side` the level whose notes the side column shows.
 */
var OU = { seq: 0, period: { kind: 'days30', at: '', start: '', end: '' }, filters: [], by: '',
  view: 'level', call: 0, order: 'cost', offset: 0, last: null, trail: null, thin: null,
  unpriced: false, side: null };

function orbUsageOpen() {
  var v = $('orbUsageView');
  return !!v && !v.hidden;
}

function orbUsageShow(on) {
  var view = $('orbUsageView'), btn = $('orbUsage');
  if (!view || !btn) return;
  on = !!on && ORBX.state === 'open';
  if (on === !view.hidden) return;
  view.hidden = !on;
  btn.setAttribute('aria-pressed', on ? 'true' : 'false');
  btn.title = on ? 'Back to the orb' : 'What the models cost';
  // The orb's settings are about the shape, which is not on the screen:
  // one closes the other, whichever is opened second (`orbPanelShow`).
  if (on) orbPanelShow(false);
  orbTipHide();
  if (on) {
    // It opens where it was left, so a look at the orb and back loses nothing.
    view.scrollTop = 0;
    orbUsageLoad();
    $('orbUsageBack').focus();
  } else if (view.contains(document.activeElement)) {
    btn.focus();
  }
}

/* ---- where the screen is, and going up and down ------------------------ */

function ouHas(dim) {
  return OU.filters.some(function (f) { return f[0] === dim; });
}

// The split a level gets when nobody picked one: the next in order, which starts with the
// use (Petar, 18 November 2026: "Default split should be by USE").
function ouNext() {
  var oneDay = ouHas('day') || OU.period.kind === 'day';
  // Inside Memory, its source and then its items first (task 182, step 182-15), as the server has it
  // (`usage_drill._default_by`).
  var use = OU.filters.filter(function (f) { return f[0] === 'purpose'; })[0];
  if (use && /^synapse/.test(use[1]) && !ouHas('source')) return 'source';
  var src = OU.filters.filter(function (f) { return f[0] === 'source'; })[0];
  if (src && src[1] !== '~not' && !ouHas('item')) return 'item';
  // A guest picked: how their work ran, quick or larger and on whose bill (rouh/guest_requests.py).
  if (ouHas('person') && !ouHas('route')) return 'route';
  for (var i = 0; i < OU_ORDER.length; i++) {
    // One day is not split by day.
    if (OU_ORDER[i] === 'day' && oneDay) continue;
    if (!ouHas(OU_ORDER[i])) return OU_ORDER[i];
  }
  return '';
}

function ouDown(dim, value, view) {
  OU.filters = OU.filters.filter(function (f) { return f[0] !== dim; }).concat([[dim, value]]);
  OU.by = ouNext();
  OU.view = view || 'level';
  OU.offset = 0;
  orbUsageLoad(true);
}

// One step back up the trail. False at the top, where Escape means the orb; at the top of
// the calls with no price it goes back to every call first.
function orbUsageUp() {
  if (OU.view === 'call') { OU.view = 'calls'; orbUsageLoad(true); return true; }
  if (OU.view === 'calls') { OU.view = 'level'; OU.offset = 0; orbUsageLoad(true); return true; }
  if (!OU.filters.length) {
    if (!OU.unpriced) return false;
    ouUnpriced(false);
    return true;
  }
  var last = OU.filters[OU.filters.length - 1];
  OU.filters = OU.filters.slice(0, -1);
  if (last[0] === 'hour') OU.filters = OU.filters.filter(function (f) { return f[0] !== 'hour'; });
  OU.by = last[0] === 'hour' ? '' : last[0];
  orbUsageLoad(true);
  return true;
}

// The calls with no price only, on or off, at the same period and level. Off, a split by why
// a call has no price means nothing, so it goes.
function ouUnpriced(on) {
  OU.unpriced = !!on;
  if (!on) {
    OU.filters = OU.filters.filter(function (f) { return f[0] !== 'why'; });
    if (OU.by === 'why') OU.by = '';
  }
  if (OU.view === 'call') OU.view = 'calls';
  OU.offset = 0;
  orbUsageLoad(true);
}

function ouTo(depth) {
  OU.filters = OU.filters.slice(0, depth);
  OU.by = '';
  OU.view = 'level';
  OU.offset = 0;
  orbUsageLoad(true);
}

function ouQuery(extra) {
  var q = new URLSearchParams();
  var p = OU.period;
  q.set('period', p.kind);
  if (p.kind === 'range') {
    if (p.start) q.set('start', p.start);
    if (p.end) q.set('end', p.end);
  } else if (p.at) {
    q.set('at', p.at);
  }
  OU.filters.forEach(function (f) { q.set(f[0], f[1]); });
  if (OU.unpriced) q.set('unpriced', '1');
  Object.keys(extra || {}).forEach(function (k) { if (extra[k] !== '' && extra[k] != null) q.set(k, String(extra[k])); });
  return q.toString();
}

function orbUsageLoad(moved) {
  var mine = ++OU.seq;
  var body = $('orbUsageBody');
  body.setAttribute('aria-busy', 'true');
  var url = OU.view === 'call' ? '/api/usage/call?id=' + OU.call
    : OU.view === 'calls' ? '/api/usage/calls?' + ouQuery({ order: OU.order, offset: OU.offset })
      : '/api/usage/level?' + ouQuery({ by: OU.by });
  if (!OU.last) {
    body.textContent = '';
    body.appendChild(el('p', 'ou-wait', 'Reading the log…'));
  }
  fetch(url, { credentials: 'same-origin' })
    .then(function (r) {
      return r.json().then(function (j) {
        if (!r.ok) throw new Error((j && j.error) || ('HTTP ' + r.status));
        return j;
      });
    })
    .then(function (u) {
      if (mine !== OU.seq) return;
      OU.last = u;
      if (u.trail) OU.trail = u.trail;
      body.removeAttribute('aria-busy');
      if (OU.view === 'call') ouPaintCall(u);
      else if (OU.view === 'calls') ouPaintCalls(u);
      else { OU.side = u; ouPaintLevel(u); }
      ouPaintSide(OU.side);
      if (moved) {
        var view = $('orbUsageView');
        if (view) view.scrollTop = 0;
        var head = body.querySelector('.ou-headline');
        if (head) /** @type {HTMLElement} */ (head).focus({ preventScroll: true });
      }
    })
    .catch(function (err) {
      if (mine !== OU.seq) return;
      body.removeAttribute('aria-busy');
      body.textContent = '';
      var p = el('p', 'ou-note ou-fail', 'The log could not be read: ' + (err && err.message || err));
      body.appendChild(p);
      var again = el('button', 'ou-btn', 'Try again');
      again.type = 'button';
      again.addEventListener('click', function () { orbUsageLoad(); });
      body.appendChild(again);
    });
}

/* ---- the parts every level has: the trail and the period --------------- */

function ouPaintTrail(u) {
  var nav = $('orbUsageTrail');
  nav.textContent = '';
  var up = el('button', 'ou-up', 'Up one level');
  up.type = 'button';
  up.title = 'Up one level (Esc)';
  up.hidden = !OU.filters.length && OU.view === 'level';
  up.addEventListener('click', function () { orbUsageUp(); });
  nav.appendChild(up);
  // At the top of every call there is nowhere to go back to, so there is no trail at all;
  // the calls with no price always say so in it.
  nav.hidden = up.hidden && !OU.unpriced;
  var list = el('ol', 'ou-crumbs');
  var steps = [OU.unpriced ? { name: 'Calls with no price', what: 'Only the calls with no price' }
    : { name: 'Everything', what: 'Every call paid per use' }].concat(
    (u.trail || []).map(function (t) { return { name: t.name, what: t.what }; }));
  if (OU.view === 'calls' || OU.view === 'call') steps.push({ name: 'Calls', what: '' });
  if (OU.view === 'call') steps.push({ name: 'One call', what: '' });
  steps.forEach(function (s, i) {
    var li = el('li');
    var lastOne = i === steps.length - 1;
    if (lastOne) {
      var here = el('span', 'ou-crumb ou-here', s.name);
      here.setAttribute('aria-current', 'page');
      li.appendChild(here);
    } else {
      var b = el('button', 'ou-crumb', s.name);
      b.type = 'button';
      if (s.what) b.title = s.what;
      var depth = i;
      var filtersShown = (u.trail || []).length;
      b.addEventListener('click', function () {
        if (depth <= filtersShown) ouTo(depth);
        else { OU.view = 'calls'; orbUsageLoad(true); }
      });
      li.appendChild(b);
    }
    list.appendChild(li);
  });
  nav.appendChild(list);
}

function ouIso(d) {
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
}

function ouDate(iso) {
  var p = iso.split('-');
  return new Date(+p[0], +p[1] - 1, +p[2]);
}

function ouPaintPeriod(span) {
  var box = $('orbUsagePeriod');
  box.textContent = '';
  if (!span) return;
  var kinds = el('div', 'ou-kinds');
  kinds.setAttribute('role', 'group');
  kinds.setAttribute('aria-label', 'Period');
  var dayChosen = ouHas('day');
  [['day', 'Day'], ['week', 'Week'], ['month', 'Month'], ['days30', '30 days'], ['range', 'Range']].forEach(function (k) {
    var b = el('button', 'ou-kind', k[1]);
    b.type = 'button';
    var on = !dayChosen && OU.period.kind === k[0];
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    b.addEventListener('click', function () {
      // A day chosen on the way down is the period until another is picked.
      OU.filters = OU.filters.filter(function (f) { return f[0] !== 'day' && f[0] !== 'hour'; });
      // The new period is the one holding the last day shown: Week from a month is its last week.
      OU.period = { kind: k[0], at: span.to, start: span.from, end: span.to };
      OU.offset = 0;
      if (OU.view === 'call') OU.view = 'calls';
      if (k[0] === 'range') { ouPaintPeriod(span); var f = box.querySelector('input'); if (f) /** @type {HTMLElement} */ (f).focus(); return; }
      orbUsageLoad(true);
    });
    kinds.appendChild(b);
  });
  box.appendChild(kinds);

  var step = el('div', 'ou-step');
  var back = el('button', 'ou-arrow', '‹');
  back.type = 'button';
  back.setAttribute('aria-label', 'The period before');
  var fwd = el('button', 'ou-arrow', '›');
  fwd.type = 'button';
  fwd.setAttribute('aria-label', 'The period after');
  fwd.disabled = !!span.is_now;
  var said = el('span', 'ou-when', span.said);
  var move = function (dir) {
    var day = dayChosen ? 'day' : OU.period.kind;
    var at = ouDate(dir < 0 ? span.from : span.to);
    if (day === 'day') at.setDate(at.getDate() + dir);
    else if (day === 'week') at.setDate(at.getDate() + 7 * dir);
    else if (day === 'month') { at = ouDate(span.from); at.setMonth(at.getMonth() + dir); }
    else if (day === 'days30') { at = ouDate(span.to); at.setDate(at.getDate() + 30 * dir); }
    else {
      var n = span.days;
      var a = ouDate(span.from), b = ouDate(span.to);
      a.setDate(a.getDate() + n * dir); b.setDate(b.getDate() + n * dir);
      OU.period.start = ouIso(a); OU.period.end = ouIso(b);
    }
    if (dayChosen) {
      OU.filters = OU.filters.map(function (f) { return /** @type {[string, string]} */ (f[0] === 'day' ? [f[0], ouIso(at)] : f); })
        .filter(function (f) { return f[0] !== 'hour'; });
    } else if (day !== 'range') {
      OU.period.at = ouIso(at);
    }
    if (OU.view === 'call') OU.view = 'calls';
    OU.offset = 0;
    orbUsageLoad(true);
  };
  back.addEventListener('click', function () { move(-1); });
  fwd.addEventListener('click', function () { move(1); });
  step.appendChild(back);
  step.appendChild(said);
  step.appendChild(fwd);
  box.appendChild(step);

  if (OU.period.kind === 'range' && !dayChosen) {
    var form = el('form', 'ou-range');
    var from = /** @type {HTMLInputElement} */ (el('input'));
    from.type = 'date'; from.value = OU.period.start || span.from; from.id = 'ouFrom'; from.max = span.today;
    var to = /** @type {HTMLInputElement} */ (el('input'));
    to.type = 'date'; to.value = OU.period.end || span.to; to.id = 'ouTo'; to.max = span.today;
    var lf = el('label', '', 'From'); lf.htmlFor = 'ouFrom';
    var lt = el('label', '', 'To'); lt.htmlFor = 'ouTo';
    var go = el('button', 'ou-btn', 'Show');
    go.type = 'submit';
    form.appendChild(lf); form.appendChild(from); form.appendChild(lt); form.appendChild(to); form.appendChild(go);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      OU.period = { kind: 'range', at: '', start: from.value, end: to.value };
      OU.offset = 0;
      orbUsageLoad(true);
    });
    box.appendChild(form);
  }
}

/* ---- one level ----------------------------------------------------------- */

function ouCount(n) { return (n || 0).toLocaleString('en-GB'); }
function ouCalls(n) { return ouCount(n) + (n === 1 ? ' call' : ' calls'); }

function ouChange(c, cls) {
  var s = el('span', 'ou-chg ' + (cls || '') + ' ou-d-' + (c && c.dir || 'none'));
  var mark = c && c.dir === 'up' ? '▲ ' : c && c.dir === 'down' ? '▼ ' : '';
  s.textContent = mark + (c ? c.said : '');
  return s;
}

function ouPaintLevel(u) {
  ouPaintTrail(u);
  ouPaintPeriod(u.period);
  var body = $('orbUsageBody');
  body.textContent = '';
  OU.by = u.by || '';
  var colour = {};
  // Each keeps its own colour where it can; a second one that would share it takes the next
  // colour nobody in this view has, so the parts of a bar can always be told apart.
  var taken = {};
  (u.series && u.series.keys || []).forEach(function (k) {
    var c = ouColour(k);
    if (taken[c] && !OU_FIXED[k]) {
      var start = OU_COLOURS.indexOf(c);
      for (var j = 1; j <= OU_COLOURS.length; j++) {
        var next = OU_COLOURS[(start + j) % OU_COLOURS.length];
        if (!taken[next]) { c = next; break; }
      }
    }
    taken[c] = true;
    colour[k] = c;
  });
  var paint = function (k) { return colour[k] || 'var(--dimmer)'; };

  // The headline: what this level cost, against the period before.
  var where = (u.trail || []).filter(function (t) { return t.dim !== 'day' && t.dim !== 'hour'; })
    .map(function (t) { return t.name; });
  var subject = where.length ? where[where.length - 1] : OU.unpriced ? 'Calls with no price' : 'Paid per use';
  // Said to screen readers only (Petar, 18 November 2026: the sentence above the big number
  // goes); it is still where the focus lands when a level opens.
  var h = el('h2', 'ou-headline ou-sr');
  h.tabIndex = -1;
  var before = u.before || {};
  var then = u.period.days === 1 ? 'the day before'
    : u.period.kind === 'month' && u.period.is_now && !ouHas('day') ? 'the same days of ' + ouMonth(u.period.before_from)
      : u.period.kind === 'month' ? ouMonth(u.period.before_from)
        : u.period.kind === 'week' ? 'the week before' : 'the ' + u.period.days + ' days before';
  var vs = before.none ? '' : !((OU.unpriced ? before.calls : before.cost) > 0) ? ', with nothing in ' + then
    : u.change.dir === 'same' ? ', about the same as ' + then : ', ' + u.change.said + ' on ' + then;
  var hourSaid = ouHas('hour') ? ' between ' + (u.trail.filter(function (t) { return t.dim === 'hour'; })[0] || {}).name : '';
  var span = ouLower(u.period.said);
  h.textContent = subject + ': ' + u.total.said + (u.period.days === 1 ? ' on ' : / to /.test(span) && !/^(this week|the )/.test(span) ? ' from ' : ' in ') +
    span + hourSaid + vs + '.';
  body.appendChild(h);
  // The chat, job, page or memory this level is about, one press away.
  var at = (u.trail || []).filter(function (t) { return t.link; }).pop();
  if (at) {
    var go = /** @type {HTMLAnchorElement} */ (linkTo(el('a', 'ou-link ou-open', 'Open ' + at.name), at.link));
    go.addEventListener('click', ouLeave);
    body.appendChild(go);
  }

  if (OU.unpriced) {
    var only = el('div', 'ou-only');
    only.appendChild(el('span', '', 'Showing only the ' + ouCalls(u.total.calls) + ' with no price'));
    var off = el('button', 'ou-onlyx', '×');
    off.type = 'button';
    off.setAttribute('aria-label', 'Show every call again');
    off.title = 'Show every call again';
    off.addEventListener('click', function () { ouUnpriced(false); });
    only.appendChild(off);
    body.appendChild(only);
  }
  var figs = el('div', 'ou-figs');
  var big = el('div', 'ou-total', u.total.said);
  figs.appendChild(big);
  var facts = el('dl', 'ou-facts');
  var fact = function (k, v, node) {
    var d = el('div');
    d.appendChild(el('dt', '', k));
    var dd = el('dd', '', v);
    if (node) dd.appendChild(node);
    d.appendChild(dd);
    facts.appendChild(d);
  };
  if (OU.unpriced) {
    fact('Tokens', ouCount(u.total.tokens));
  } else {
    fact('Calls', ouCount(u.total.calls));
    fact('Avg$/Message', u.total.per_call_said);
    var avg = facts.lastElementChild;
    if (avg) {
      /** @type {HTMLElement} */ (avg).title = 'Average cost per priced model call';
      avg.firstElementChild && avg.firstElementChild.setAttribute('aria-label', 'Average cost per priced model call');
    }
  }
  if (!before.none) {
    fact(u.period.days === 1 ? 'The day before' : 'The period before', before.said + ' ', el('small', '', u.period.before_said));
    var cd = el('div');
    cd.appendChild(el('dt', '', 'Change'));
    var cdd = el('dd');
    cdd.appendChild(ouChange(u.change));
    cd.appendChild(cdd);
    facts.appendChild(cd);
  }
  figs.appendChild(facts);
  body.appendChild(figs);

  // What is not in these dollars is said in the side column (`ouPaintSide`); what is left
  // here is about the log itself.
  var notes = [];
  // A log with no calls in it at all has no first day to name.
  if (before.none) notes.push(u.began ? 'The log begins on ' + ouDay(u.began) + ', so there is nothing before this to compare with.'
    : 'Nothing has been paid for yet, so there is nothing before this to compare with.');
  if (u.began && u.period.from < u.began && !before.none) notes.push('The log begins on ' + ouDay(u.began) + '.');
  if (notes.length) {
    var n = el('p', 'ou-note');
    n.textContent = notes.join(' ');
    body.appendChild(n);
  }

  if (!u.total.calls) {
    var empty = el('div', 'ou-empty');
    empty.appendChild(el('p', '', 'No calls in ' + ouLower(u.period.said) + '.'));
    var upb = el('button', 'ou-btn', OU.filters.length ? 'Up one level' : 'Back to the last 30 days');
    upb.type = 'button';
    upb.addEventListener('click', function () {
      if (OU.filters.length) orbUsageUp();
      else { OU.period = { kind: 'days30', at: '', start: '', end: '' }; orbUsageLoad(true); }
    });
    empty.appendChild(upb);
    body.appendChild(empty);
    return;
  }

  ouPaintChart(body, u, paint);
  ouPaintSplit(body, u, paint);

  var all = el('div', 'ou-callsbar');
  var see = el('button', 'ou-btn ou-primary', 'See the ' + ouCount(u.total.calls) + (u.total.calls === 1 ? ' call' : ' calls'));
  see.type = 'button';
  see.addEventListener('click', function () { OU.view = 'calls'; OU.offset = 0; orbUsageLoad(true); });
  all.appendChild(see);
  all.appendChild(el('span', 'ou-hint', 'Each call with its tokens, cost and what started it.'));
  body.appendChild(all);
  // Where the person comes looking for one reply's time and cost: the switch that shows them on
  // every reply (Anatomy, Meta, This build and debugging, `rouh/reply_timeline.py`).
  var each = el('p', 'ou-hint ou-replyline');
  each.appendChild(document.createTextNode('To see the time and cost of every reply in the chat, '));
  var to = /** @type {HTMLAnchorElement} */ (el('a', '', 'turn on the line on each reply'));
  to.href = '/anatomy/meta/build';
  to.addEventListener('click', ouLeave);
  each.appendChild(to);
  each.appendChild(document.createTextNode('.'));
  body.appendChild(each);
}

/* ---- the side column: what the numbers leave out ---------------------------
 *
 * Petar, 18 November 2026: "2 columns. 1 main that takes 2/3s and one clarification that
 * takes 1/3." Two notes, each a box of its own: Subscriptions (the runs the monthly plans
 * paid for, which are not in these dollars) and Not priced (the calls with no price, whose
 * number opens them alone). They follow the level last read, so the calls and one call keep
 * the notes of the level they came from.
 */
function ouPaintSide(u) {
  var side = $('orbUsageSide');
  if (!side) return;
  side.textContent = '';
  if (!u || !u.total) return;
  var shown = 0;
  var box = function (title) {
    var b = el('section', 'ou-sidenote');
    b.appendChild(el('h3', 'ou-h', title));
    side.appendChild(b);
    shown++;
    return b;
  };
  // The spending limit first: what today and this month have cost against it.
  var limit = box('Spending limit');
  limit.classList.add('ou-limit');
  ouLimit(limit);
  var plans = u.plans;
  if (plans && (plans.claude || plans.codex || plans.codex_on_key)) {
    var runs = [];
    if (plans.claude) runs.push(ouCount(plans.claude) + ' Claude Code ' + (plans.claude === 1 ? 'run' : 'runs'));
    if (plans.codex) runs.push(ouCount(plans.codex) + ' Codex ' + (plans.codex === 1 ? 'run' : 'runs'));
    var sub = box('On your plans');
    sub.appendChild(el('p', '',
      (runs.length ? runs.join(' and ') + ' on your Claude or ChatGPT plan, using its allowance, so they have no dollars here. ' +
        'Every dollar here was paid per use, on your keys.' : '') +
      (plans.codex_on_key ? ' ' + ouCount(plans.codex_on_key) + ' Codex ' + (plans.codex_on_key === 1 ? 'run was' : 'runs were') +
        ' on the OpenAI key instead, paid per use; that cost is not logged here.' : '')));
  }
  // Calls on a model no price list has, by name (Petar, 18 November 2026): never a silent $0.
  var np0 = u.total.no_price;
  if (np0 && np0.calls) {
    var miss = box('Models with no price');
    miss.classList.add('ou-sidenote-warn');
    var names = (np0.models || []).map(function (m) {
      return m.model + (np0.models.length > 1 ? ' (' + ouCount(m.calls) + ')' : '');
    });
    miss.appendChild(el('p', 'ou-missing', ouCount(np0.calls) + ' ' + (np0.calls === 1 ? 'call' : 'calls') +
      ' on models with no price: ' + names.join(', ') + '.'));
    miss.appendChild(el('p', '', 'Their cost is not in the dollars here. Prices come from the model template ' +
      'rouh.land sends every Rouh each day; once it lists ' + (names.length === 1 ? 'this model' : 'these models') +
      ', ' + (np0.calls === 1 ? 'this call is priced by itself.' : 'these calls are priced by themselves.')));
  }
  var n = u.total.unpriced || 0;
  if (u.unpriced) {
    var on = box('Not priced');
    on.appendChild(el('p', '', 'Showing only the ' + ouCalls(u.total.calls) + ' with no price. Without a price they are ' +
      'counted in calls and tokens, not dollars; each call says why it has none.'));
    ouNotCounted(on, u.total.not_counted);
    var back = el('button', 'ou-btn', 'Show every call');
    back.type = 'button';
    back.addEventListener('click', function () { ouUnpriced(false); });
    on.appendChild(back);
  } else if (n) {
    var np = box('Not priced');
    var p = el('p');
    var open = el('button', 'ou-numlink', ouCalls(n));
    open.type = 'button';
    open.title = 'Show only these calls';
    open.setAttribute('aria-label', ouCalls(n) + ' with no price: show only these');
    open.addEventListener('click', function () { ouUnpriced(true); });
    p.appendChild(open);
    p.appendChild(document.createTextNode(' had no price, so ' + (n === 1 ? 'it is' : 'they are') +
      ' counted in the calls but not in the dollars. Press the number to see only ' + (n === 1 ? 'it' : 'them') + '.'));
    np.appendChild(p);
    ouNotCounted(np, u.total.not_counted);
  }
  if (shown <= 1) {
    var none = el('p', 'ou-sideempty', 'Nothing is left out here: every call at this level was priced and paid per use.');
    side.appendChild(none);
  }
}

/* ---- the spending limit ------------------------------------------------------
 *
 * Petar, 25 November 2026, preparing the public release: "a spending limit". What Rouh paid per
 * use today and this month against the organisation's limits, a warning near them, Allow more
 * today when it has stopped at one, and the limits to change (`rouh/spending_limit.py`,
 * /api/usage/limit). Everything is worked out on the server; this only draws it. */
function ouMoney(d) {
  return '$' + (d || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function ouLimit(box, got) {
  if (!got) {
    box.appendChild(el('p', '', 'Reading the limit\u2026'));
    fetch('/api/usage/limit', { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { if (j) ouLimit(box, j); else ouLimitFail(box); })
      .catch(function () { ouLimitFail(box); });
    return;
  }
  var title = box.querySelector('.ou-h');
  box.textContent = '';
  if (title) box.appendChild(title);
  box.classList.toggle('ou-sidenote-warn', got.state !== 'ok');
  // On a phone the side column is under everything: near or at the limit it comes first.
  if (box.parentElement) box.parentElement.classList.toggle('ou-side-first', got.state !== 'ok');
  [['day', 'Today', got.today, got.daily], ['month', 'This month', got.month, got.monthly]].forEach(function (r) {
    var row = el('div', 'ou-lrow');
    var off = !(r[3] > 0);
    var share = off ? 0 : Math.min(1, r[2] / r[3]);
    var over = !off && r[2] >= r[3];
    var near = !off && !over && share >= (got.set.warn_at || 0.8);
    var head = el('p', 'ou-lhead');
    head.appendChild(el('span', 'ou-lname', r[1]));
    var fig = el('span', 'ou-lfig', ouMoney(r[2]) + (off ? ', no limit' : ' of ' + ouMoney(r[3])));
    head.appendChild(fig);
    row.appendChild(head);
    if (!off) {
      var bar = el('div', 'ou-lbar' + (over ? ' over' : near ? ' near' : ''));
      bar.setAttribute('aria-hidden', 'true');
      var fill = el('span');
      fill.style.width = Math.max(share * 100, share > 0 ? 2 : 0).toFixed(1) + '%';
      bar.appendChild(fill);
      row.appendChild(bar);
      if (over || near) row.appendChild(el('p', 'ou-lstate', over ? 'Limit reached' : 'Near the limit'));
    }
    box.appendChild(row);
  });
  if (got.extra) box.appendChild(el('p', 'ou-lnote', ouMoney(got.extra) + ' more allowed for today, on both limits.'));
  if (got.words) box.appendChild(el('p', 'ou-lwords', got.words));
  var said = el('p', 'ou-capsaid');
  said.setAttribute('role', 'status');
  said.setAttribute('aria-live', 'polite');
  var send = function (body, done, button) {
    if (button) button.disabled = true;
    fetch('/api/usage/limit', { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        if (!res.ok) { said.textContent = (res.j && res.j.error) || 'It could not be saved.'; return; }
        ouLimit(box, res.j);
        var again = box.querySelector('.ou-capsaid');
        if (again) again.textContent = done;
      })
      .catch(function () { said.textContent = 'Rouh could not be reached. Try again.'; })
      .then(function () { if (button) button.disabled = false; });
  };
  if (got.state === 'reached' && got.stops && got.can_change) {
    var more = el('button', 'ou-btn ou-primary', 'Allow ' + ouMoney(got.more).replace('.00', '') + ' more today');
    more.type = 'button';
    more.addEventListener('click', function () {
      send({ more: got.more }, 'Allowed. Rouh carries on until that is spent too.', more);
    });
    box.appendChild(more);
  }
  if (got.can_change) {
    var change = el('details', 'ou-lchange');
    if (box.dataset.open === '1') change.open = true;
    change.addEventListener('toggle', function () { box.dataset.open = change.open ? '1' : ''; });
    change.appendChild(el('summary', '', 'Change the limit'));
    var form = el('form', 'ou-lform');
    var field = function (key, label, unit, value) {
      var id = 'ouLimit-' + key;
      var f = el('div', 'ou-lfield');
      var lab = el('label', '', label);
      lab.setAttribute('for', id);
      var input = /** @type {HTMLInputElement} */ (el('input', 'ou-capin'));
      input.type = 'number'; input.min = '0'; input.step = 'any'; input.id = id; input.name = key;
      input.value = String(value);
      input.setAttribute('inputmode', 'decimal');
      f.appendChild(lab); f.appendChild(input); f.appendChild(el('span', 'ou-capunit', unit));
      form.appendChild(f);
    };
    field('daily', 'A day', 'dollars, 0 for none', got.set.daily);
    field('monthly', 'A month', 'dollars, 0 for none', got.set.monthly);
    field('expensive', 'Warn me about one call over', 'dollars', got.set.expensive);
    var at = el('div', 'ou-lfield');
    var atl = el('label', '', 'At the limit');
    atl.setAttribute('for', 'ouLimit-at');
    var sel = /** @type {HTMLSelectElement} */ (el('select', 'ou-capin ou-lselect'));
    sel.id = 'ouLimit-at'; sel.name = 'at_limit';
    [['stop', 'Stop and ask me'], ['warn', 'Only warn me']].forEach(function (o) {
      var opt = /** @type {HTMLOptionElement} */ (el('option', '', o[1]));
      opt.value = o[0];
      if (got.set.at_limit === o[0]) opt.selected = true;
      sel.appendChild(opt);
    });
    at.appendChild(atl); at.appendChild(sel);
    form.appendChild(at);
    var save = el('button', 'ou-btn', 'Save');
    save.type = 'submit';
    form.appendChild(save);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var f = /** @type {HTMLFormElement} */ (form);
      var v = function (n) { return /** @type {HTMLInputElement} */ (f.elements.namedItem(n)).value; };
      send({ daily: v('daily'), monthly: v('monthly'), expensive: v('expensive'), at_limit: v('at_limit') },
        'Saved.', save);
    });
    change.appendChild(form);
    box.appendChild(change);
  } else {
    box.appendChild(el('p', 'ou-lnote', 'An administrator sets the limit.'));
  }
  box.appendChild(el('p', 'ou-lnote', 'Counts what Rouh pays per use, on your keys. Runs on your Claude or ' +
    'ChatGPT plan use its allowance and are not in it.'));
  box.appendChild(said);
}

function ouLimitFail(box) {
  var title = box.querySelector('.ou-h');
  box.textContent = '';
  if (title) box.appendChild(title);
  box.appendChild(el('p', '', 'The limit could not be read just now. Close this screen and open it again.'));
}

/* What the calls with no price most likely cost (Petar, 18 November 2026, task 182, step 182-05:
 * "about $X not counted"), so the dollars are never silently short. Worked out on the server
 * (`usage_drill.not_counted`): each call at the average price of finished calls of the same use
 * and model, in full where the company most likely charged, at half where nobody can tell, and not
 * at all where the call never reached the model. */
function ouNotCounted(box, nc) {
  if (!nc || !nc.calls) return;
  var p = el('p', 'ou-notcounted');
  p.appendChild(el('strong', '', nc.said + ' not counted'));
  p.appendChild(document.createTextNode(nc.estimated
    ? ', from finished calls of the same use and model, weighed by whether the company most likely charged.' +
      (nc.most > nc.usd + 0.005 ? ' At most ' + nc.most_said + '.' : '')
    : ': no finished calls of the same use and model to go by.'));
  p.title = 'Counted in full where the company most likely charged (lost in a restart, timed out, dropped), at half ' +
    'where it cannot be told, and not at all where the call never reached the model.' +
    (nc.estimated && nc.estimated < nc.calls ? ' ' + ouCalls(nc.calls - nc.estimated) + ' had nothing to go by.' : '');
  box.appendChild(p);
}

function ouMonth(iso) {
  return ouDate(iso).toLocaleDateString('en-GB', { month: 'long' });
}

// A link out of the screen to the chat, job or page, opened the way every
// other link inside Rouh opens a place (`goToAddress`), with the orb back in
// its corner first so the place it opens is what is on the screen.
function ouLeave(e) {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
  var a = /** @type {HTMLAnchorElement} */ (e.currentTarget);
  var href = a && a.getAttribute('href');
  if (!href) return;
  e.preventDefault();
  orbUsageShow(false);
  orbExpand(false);
  goToAddress(href);
}

function ouLower(s) {
  // "November 2026 so far" stays; "Today, Sun 15 Nov" reads "today, Sun 15 Nov" mid-sentence.
  // "The last 30 days (19 Oct to 18 Nov)" reads "the last 30 days ..." too.
  return /^(Today|This week|The )/.test(s) ? s.charAt(0).toLowerCase() + s.slice(1) : s;
}

function ouDay(iso) {
  if (!iso) return '';
  return ouDate(iso).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
}

// A round step for an axis that reaches `top`: 1, 2, 2.5 or 5 of a power of
// ten, about four of them.
function orbUsageStep(top) {
  if (!(top > 0)) return 1;
  var rough = top / 4, ten = Math.pow(10, Math.floor(Math.log10(rough)));
  return [1, 2, 2.5, 5, 10].map(function (k) { return k * ten; })
    .filter(function (s) { return s >= rough; })[0];
}

function ouPaintChart(body, u, paint) {
  var s = u.series || { points: [], unit: 'day', keys: [] };
  var pts = s.points || [];
  if (!pts.length) return;
  var part = el('section', 'ou-part');
  var hourly = s.unit === 'hour';
  var title = el('h3', 'ou-h', hourly ? 'Hour by hour' : 'Day by day');
  part.appendChild(title);
  var names = {};
  (u.rows || []).forEach(function (r) { names[r.key] = r.name; });

  // Dollars, or calls in the view of the calls with no price (`s.measure`).
  var counting = s.measure === 'calls';
  var most = 0;
  pts.forEach(function (d) { if (d.v > most) most = d.v; });
  var step = counting ? Math.max(1, orbUsageStep(most)) : orbUsageStep(most);
  var top = Math.max(step, Math.ceil(most / step - 1e-9) * step);
  var places = counting ? 0 : (String(+step.toFixed(6)).split('.')[1] || '').length;
  var money = function (v) { return (counting ? '' : '$') + v.toLocaleString('en-GB', { minimumFractionDigits: places, maximumFractionDigits: places }); };

  var chart = el('div', 'ou-chart');
  var yAxis = el('div', 'ou-yaxis');
  yAxis.setAttribute('aria-hidden', 'true');
  var plot = el('div', 'ou-plot');
  plot.setAttribute('role', 'group');
  plot.setAttribute('aria-label', (counting ? 'Calls with no price per ' : 'Cost per ') + (hourly ? 'hour' : 'day, oldest first'));
  for (var v = 0; v <= top + 1e-9; v += step) {
    var pos = (v / top * 100) + '%';
    var tick = el('span', 'ou-ytick', money(v));
    tick.style.bottom = pos;
    yAxis.appendChild(tick);
    var grid = el('i', 'ou-grid' + (v === 0 ? ' ou-base' : ''));
    grid.style.bottom = pos;
    plot.appendChild(grid);
  }
  var xAxis = el('div', 'ou-xaxis');
  xAxis.setAttribute('aria-hidden', 'true');
  var tip = el('div', 'ou-tip');
  tip.hidden = true;

  var label = function (d) {
    if (hourly) return d.at + ':00';
    return ouDate(d.at).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
  };
  // A bar opens that day (or hour) as it is, split by use: the coloured parts
  // are only a picture of the split, and the rows under the chart open those.
  var open = function (d) {
    if (hourly) {
      if (!ouHas('day')) OU.filters = OU.filters.concat([['day', u.period.from]]);
      ouDown('hour', String(+d.at));
      return;
    }
    ouDown('day', d.at);
  };
  var cols = [];
  pts.forEach(function (d) {
    var col = el('button', 'ou-col');
    col.type = 'button';
    col.setAttribute('aria-label', label(d) + ': ' + (!hourly && u.began && d.at < u.began ? 'not logged, before the log began.'
      : d.said + ', ' + ouCalls(d.calls) + (d.calls ? '. Open it.' : '.')));
    if (!d.calls) col.disabled = true;
    var stack = el('span', 'ou-stack');
    stack.style.height = (top > 0 ? d.v / top * 100 : 0) + '%';
    (d.segs || []).forEach(function (g) {
      if (!(g.v > 0)) return;
      var seg = el('span', 'ou-seg');
      seg.style.flex = (g.v / d.v * 100) + ' 1 0';
      seg.style.background = paint(g.key);
      seg.dataset.key = g.key;
      stack.appendChild(seg);
    });
    col.appendChild(stack);
    plot.appendChild(col);
    var lab = el('span', 'ou-xtick', hourly ? d.at : ouDate(d.at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }));
    xAxis.appendChild(lab);
    cols.push({ col: col, day: d, lab: lab });
    col.addEventListener('click', function () { open(d); });
  });
  plot.appendChild(tip);

  var showing = null;
  var show = function (c) {
    if (showing === c) return;
    if (showing) showing.col.classList.remove('on');
    showing = c;
    if (!c) { tip.hidden = true; return; }
    c.col.classList.add('on');
    tip.textContent = '';
    var head = el('div', 'ou-tiphead');
    head.appendChild(el('span', '', label(c.day)));
    var unlogged = !hourly && u.began && c.day.at < u.began;
    head.appendChild(el('b', '', c.day.calls ? c.day.said : unlogged ? 'not logged' : 'nothing'));
    tip.appendChild(head);
    if (!c.day.calls) tip.appendChild(el('div', 'ou-tipnone', unlogged ? 'The log begins on ' + ouDay(u.began) + '.' : 'No calls'));
    (c.day.segs || []).forEach(function (g) {
      var r = el('div', 'ou-tiprow');
      var nm = el('span');
      var sw = el('i', 'ou-sw');
      sw.style.background = paint(g.key);
      nm.appendChild(sw);
      nm.appendChild(document.createTextNode(g.key === '__other__' ? 'Everything else' : (names[g.key] || g.key || 'Not said')));
      r.appendChild(nm);
      r.appendChild(el('span', '', g.said));
      tip.appendChild(r);
    });
    if (c.day.calls) tip.appendChild(el('div', 'ou-tipnone', ouCalls(c.day.calls) + '. Press to open.'));
    tip.hidden = false;
    var pw = plot.clientWidth, x = c.col.offsetLeft, w = c.col.offsetWidth, tw = tip.offsetWidth;
    var left = x + w / 2 < pw / 2 ? x + w + 6 : x - tw - 6;
    tip.style.left = Math.max(0, Math.min(pw - tw, left)) + 'px';
  };
  cols.forEach(function (c) {
    c.col.addEventListener('pointerenter', function () { show(c); });
    c.col.addEventListener('focus', function () { show(c); });
  });
  plot.addEventListener('pointerleave', function () { show(null); });
  plot.addEventListener('focusout', function (e) { if (!plot.contains(/** @type {Node} */ (e.relatedTarget))) show(null); });

  chart.appendChild(yAxis);
  chart.appendChild(plot);
  chart.appendChild(el('span'));
  chart.appendChild(xAxis);
  part.appendChild(chart);

  if (s.split && (s.keys || []).length) {
    var key = el('div', 'ou-legend');
    var other = false;
    pts.forEach(function (d) { (d.segs || []).forEach(function (g) { if (g.key === '__other__') other = true; }); });
    s.keys.concat(other ? ['__other__'] : []).forEach(function (k) {
      var one = el('span');
      var sw = el('i', 'ou-sw');
      sw.style.background = paint(k);
      one.appendChild(sw);
      one.appendChild(document.createTextNode(k === '__other__' ? 'Everything else' : (names[k] || k || 'Not said')));
      key.appendChild(one);
    });
    part.appendChild(key);
  }
  body.appendChild(part);

  var thin = function () {
    if (!part.isConnected || !plot.clientWidth) return;
    var room = plot.clientWidth / pts.length, every = Math.max(1, Math.ceil((hourly ? 26 : 58) / room));
    cols.forEach(function (c, i) {
      // In hundredths of the plot, so a label stays under its bar at any width.
      c.lab.style.left = ((c.col.offsetLeft + c.col.offsetWidth / 2) / plot.clientWidth * 100) + '%';
      c.lab.hidden = (pts.length - 1 - i) % every !== 0;
    });
  };
  OU.thin = thin;
  requestAnimationFrame(thin);
}

function ouPaintSplit(body, u, paint) {
  if (!u.by) return;
  var part = el('section', 'ou-part');
  var head = el('div', 'ou-splithead');
  head.appendChild(el('h3', 'ou-h', 'Split by'));
  var chips = el('div', 'ou-chips');
  chips.setAttribute('role', 'group');
  chips.setAttribute('aria-label', 'Split by');
  (u.can_split || []).forEach(function (c) {
    var b = el('button', 'ou-chip', c.said);
    b.type = 'button';
    b.setAttribute('aria-pressed', c.dim === u.by ? 'true' : 'false');
    b.addEventListener('click', function () { OU.by = c.dim; orbUsageLoad(); });
    chips.appendChild(b);
  });
  head.appendChild(chips);
  part.appendChild(head);

  var rows = u.rows || [];
  // In the view of the calls with no price, rows are measured in calls, with their tokens.
  var counting = !!u.unpriced;
  var size = function (r) { return counting ? r.calls : r.cost; };
  var dearest = 0;
  rows.forEach(function (r) { if (size(r) > dearest) dearest = size(r); });
  /** @type {any} */
  var grow = null;
  if (u.by !== 'day') rows.forEach(function (r) { if (r.change && r.change.delta > 0.005 && (!grow || r.change.delta > grow.change.delta)) grow = r; });
  if (grow && rows.length > 1 && !(u.before && u.before.none)) {
    part.appendChild(el('p', 'ou-grew', 'Grew the most: ' + grow.name + ', ' + grow.change.said + '.'));
  }
  var list = el('ul', 'ou-rows');
  var labels = el('li', 'ou-row ou-rowhead');
  labels.setAttribute('aria-hidden', 'true');
  [[u.by_said, 'ou-rname'], ['', 'ou-rbar ou-rbarhead'], [counting ? 'Calls' : 'Cost', 'ou-rfig'], [counting ? 'Tokens' : 'Calls', 'ou-rfig'], ['Against before', 'ou-rfig']]
    .forEach(function (t) { labels.appendChild(el('span', t[1], t[0])); });
  list.appendChild(labels);
  rows.forEach(function (r) {
    // Each row says where it opens: a memory use opens split by its source (`ouNext`).
    var next = ouNextAfter(u.by, r.key);
    var li = el('li');
    var b = el('button', 'ou-row');
    b.type = 'button';
    var name = el('span', 'ou-rname');
    var sw = el('i', 'ou-sw');
    sw.style.background = paint(r.key);
    name.appendChild(sw);
    name.appendChild(el('span', 'ou-rtext', r.name));
    var bar = el('span', 'ou-rbar');
    bar.setAttribute('aria-hidden', 'true');
    var fill = el('i');
    fill.style.width = (dearest > 0 && size(r) > 0 ? Math.max(size(r) / dearest * 100, 0.8) : 0) + '%';
    fill.style.background = paint(r.key);
    bar.appendChild(fill);
    var cost = el('span', 'ou-rfig ou-rcost', counting ? ouCount(r.calls) : r.said);
    var calls = el('span', 'ou-rfig');
    var n = el('span', 'ou-n', ouCount(counting ? r.tokens : r.calls));
    n.dataset.unit = counting ? ' tokens' : r.calls === 1 ? ' call' : ' calls';
    calls.appendChild(n);
    if (r.unpriced && !counting) calls.appendChild(el('small', '', ouCount(r.unpriced) + ' not priced'));
    var chg = el('span', 'ou-rfig');
    // Days are each their own, so a day against the period before says nothing.
    if (u.by !== 'day') chg.appendChild(ouChange(r.change));
    b.appendChild(name);
    b.appendChild(bar);
    b.appendChild(cost);
    b.appendChild(calls);
    b.appendChild(chg);
    b.setAttribute('aria-label', r.name + ': ' + (counting ? ouCalls(r.calls) + ', ' + ouCount(r.tokens) + ' tokens'
      : r.said + ', ' + ouCalls(r.calls)) + ', ' + (r.change ? r.change.said : '') +
      '. Open it' + (next ? ', split by ' + next : '') + '.');
    b.addEventListener('click', function () { ouDown(u.by, r.key); });
    li.appendChild(b);
    list.appendChild(li);
  });
  part.appendChild(list);
  if (u.caps) part.appendChild(ouCaps(u, rows));
  if (u.more) {
    part.appendChild(el('p', 'ou-note', 'And ' + ouCount(u.more.count) + ' more, ' + u.more.said + ' together over ' +
      ouCalls(u.more.calls) + '. See the calls below for every one.'));
  }
  body.appendChild(part);
}

/* What each person a page is shared with may spend in a month, on the split by person, for the owner to change
   (`rouh/guest_caps.py`). Petar, 23 November 2026: "Each guest gets a monthly cap with a conservative default the
   owner can change". */
/* Where a guest's quick change ends (rouh/guest_limits.py, Petar, 11 December 2026): past any of these the
   page's conversation does not make the change; it becomes a larger request, which runs on the guest's own
   subscription, on the paid API if their share allows, or waits for the owner's approval. */
function ouLimits(limits) {
  var box = el('details', 'brown-toggle ou-limits');
  box.appendChild(el('summary', null, 'Where a quick change ends'));
  var body = el('div', 'brown-toggle-body');
  body.appendChild(el('p', 'ou-note', 'A guest\u2019s change past any of these is not made in the conversation: it ' +
    'becomes a larger request, run on their own Claude subscription, on the paid API if their share allows it, ' +
    'or waiting for your approval.'));
  var inputs = {};
  limits.forEach(function (l) {
    var f = el('div', 'ou-capline');
    var id = 'ouLimit-' + l.key;
    var lab = el('label', 'ou-caplabel', l.said);
    lab.setAttribute('for', id);
    var input = /** @type {HTMLInputElement} */ (el('input', 'ou-capin'));
    input.type = 'number'; input.id = id; input.min = String(l.min); input.max = String(l.max);
    input.step = l.key === 'request_usd' ? '0.05' : '1';
    input.value = String(l.value);
    input.setAttribute('inputmode', 'decimal');
    f.appendChild(lab); f.appendChild(input);
    f.appendChild(el('span', 'ou-capmonth', 'Default ' + l['default']));
    body.appendChild(f);
    inputs[l.key] = input;
  });
  var said = el('p', 'ou-capsaid');
  said.setAttribute('role', 'status');
  var save = el('button', 'ctl small', 'Save the limits');
  save.type = 'button';
  save.addEventListener('click', function () {
    var sent = {};
    Object.keys(inputs).forEach(function (k) { sent[k] = inputs[k].value; });
    save.disabled = true;
    fetch('/api/usage/guest-limits', { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(sent) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (got) { said.textContent = got.ok ? 'Saved.' : (got.j && got.j.error) || 'They could not be saved.'; })
      .catch(function () { said.textContent = 'Rouh could not be reached. Try again.'; })
      .then(function () { save.disabled = false; });
  });
  body.appendChild(save);
  body.appendChild(said);
  box.appendChild(body);
  return box;
}

function ouCaps(u, rows) {
  var box = el('div', 'ou-caps');
  box.appendChild(el('h3', 'ou-h', 'What guests may spend'));
  box.appendChild(el('p', 'ou-note', 'Each person a page is shared with can spend up to their monthly cap on its ' +
    'conversation. Near it they are told; at it Rouh stops answering them until the next month.'));
  var said = el('p', 'ou-capsaid');
  said.setAttribute('role', 'status');
  said.setAttribute('aria-live', 'polite');
  function line(label, value, own, key) {
    var f = el('div', 'ou-capline');
    var id = 'ouCap-' + (key || 'default').replace(/[^a-z0-9]/gi, '');
    var lab = el('label', 'ou-caplabel', label);
    lab.setAttribute('for', id);
    var input = /** @type {HTMLInputElement} */ (el('input', 'ou-capin'));
    input.type = 'number'; input.min = '0'; input.max = '1000'; input.step = '1'; input.id = id;
    input.value = String(value);
    input.setAttribute('inputmode', 'decimal');
    var unit = el('span', 'ou-capunit', 'dollars a month');
    var save = el('button', 'ctl small', 'Save');
    save.type = 'button';
    save.addEventListener('click', function () {
      var body = key ? { person: key, amount: input.value } : { 'default': input.value };
      save.disabled = true;
      fetch('/api/usage/guest-cap', { method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (got) {
          said.textContent = got.ok ? (key ? label + ': saved.' : 'Saved for everybody without a cap of their own.')
            : (got.j && got.j.error) || 'It could not be saved.';
          if (got.ok) orbUsageLoad();
        })
        .catch(function () { said.textContent = 'Rouh could not be reached. Try again.'; })
        .then(function () { save.disabled = false; });
    });
    f.appendChild(lab); f.appendChild(input); f.appendChild(unit); f.appendChild(save);
    f.appendChild(el('span', 'ou-capmonth', own ? 'Their own cap.' : ''));
    return f;
  }
  box.appendChild(line('Everybody, unless set below', u.caps['default'], false, ''));
  if (u.caps.limits) box.appendChild(ouLimits(u.caps.limits));
  rows.forEach(function (r) {
    var c = u.caps.rows && u.caps.rows[r.key];
    if (!c) return;
    var f = line(r.name, c.cap, c.own, r.key);
    var note = f.querySelector('.ou-capmonth');
    note.className = 'ou-capmonth' + (c.stopped ? ' stopped' : c.near ? ' near' : '');
    note.textContent = (c.stopped ? 'Stopped: ' : c.near ? 'Near the cap: ' : '') + c.month_said + ' this month' +
      (c.own ? ', their own cap' : '');
    box.appendChild(f);
  });
  box.appendChild(said);
  return box;
}

function ouNextAfter(dim, value) {
  var keep = OU.filters;
  OU.filters = keep.concat([[dim, value == null ? '_' : String(value)]]);
  var n = ouNext();
  OU.filters = keep;
  return ({ provider: 'company', model: 'model', purpose: 'use', day: 'day', origin: 'chat, job or page', why: 'why no price',
    source: 'memory source', item: 'item', person: 'person', route: 'route' })[n] || '';
}

/* ---- the calls ---------------------------------------------------------- */

function ouTokens(n) {
  if (!n) return '0';
  if (n < 1000) return String(n);
  if (n < 100000) return (n / 1000).toFixed(1).replace(/\.0$/, '') + 'k';
  return Math.round(n / 1000) + 'k';
}

function ouPaintCalls(u) {
  ouPaintTrail(u);
  ouPaintPeriod(u.period);
  var body = $('orbUsageBody');
  body.textContent = '';
  var where = (u.trail || []).filter(function (t) { return t.dim !== 'day' && t.dim !== 'hour'; })
    .map(function (t) { return t.name; });
  var h = el('h2', 'ou-headline');
  h.tabIndex = -1;
  h.textContent = ouCount(u.count) + (u.order === 'failed' ? ' failed' : '') + (u.count === 1 ? ' call' : ' calls') +
    (u.unpriced ? ' with no price' : '') +
    (where.length ? ' for ' + where[where.length - 1] : '') + (u.period.days === 1 ? ' on ' : ' in ') + ouLower(u.period.said) +
    (u.order === 'failed' ? ', newest first.' : ', ' + (u.order === 'time' ? 'newest' : u.unpriced ? 'most tokens' : 'dearest') + ' first.');
  body.appendChild(h);

  var sort = el('div', 'ou-chips');
  sort.setAttribute('role', 'group');
  sort.setAttribute('aria-label', 'Order');
  [['cost', u.unpriced ? 'Most tokens first' : 'Dearest first'], ['time', 'Newest first'], ['failed', 'Failed only']].forEach(function (o) {
    var b = el('button', 'ou-chip', o[1]);
    b.type = 'button';
    b.setAttribute('aria-pressed', u.order === o[0] ? 'true' : 'false');
    b.addEventListener('click', function () { OU.order = o[0]; OU.offset = 0; orbUsageLoad(); });
    sort.appendChild(b);
  });
  body.appendChild(sort);
  body.appendChild(el('p', 'ou-hint', 'Tokens are the pieces of text a model reads and writes; a thousand tokens are about 750 words. ' +
    'Fresh is read at the full price, from cache far cheaper. Press a call to see why it cost what it did.'));

  var list = el('ul', 'ou-calls');
  var head = el('li', 'ou-call ou-callhead');
  head.setAttribute('aria-hidden', 'true');
  ['When', 'What for', 'Fresh in', 'From cache', 'To cache', 'Out', 'Cost', 'Took'].forEach(function (t, i) {
    head.appendChild(el('span', i < 2 ? 'ou-cw' : 'ou-cn', t));
  });
  list.appendChild(head);
  (u.calls || []).forEach(function (c) {
    var li = el('li');
    var b = el('button', 'ou-call');
    b.type = 'button';
    var when = el('span', 'ou-cw ou-cwhen', c.when);
    var what = el('span', 'ou-cw ou-cwhat');
    what.appendChild(el('b', '', c.use));
    what.appendChild(el('small', '', c.model + ' – ' + (c.source ? c.source + ' – ' : '') + c.origin.name + (c.status !== 'ok' ? ' – ' + c.status_said : '')));
    // Why it has no price, when Rouh can tell (`usage_drill.why_unpriced`).
    if (c.why_unpriced) what.appendChild(el('small', 'ou-why', 'No price: ' + c.why_unpriced.charAt(0).toLowerCase() + c.why_unpriced.slice(1)));
    b.appendChild(when);
    b.appendChild(what);
    [['Fresh in', c.fresh], ['From cache', c.cache_read], ['To cache', c.cache_write], ['Out', c.output]].forEach(function (t) {
      var n = el('span', 'ou-cn');
      n.appendChild(el('i', 'ou-clab', t[0] + ' '));
      n.appendChild(document.createTextNode(ouTokens(t[1])));
      b.appendChild(n);
    });
    var cost = el('span', 'ou-cn ou-ccost');
    cost.appendChild(el('i', 'ou-clab', 'Cost '));
    cost.appendChild(document.createTextNode(c.said));
    b.appendChild(cost);
    var took = el('span', 'ou-cn');
    took.appendChild(el('i', 'ou-clab', 'Took '));
    took.appendChild(document.createTextNode(c.took));
    b.appendChild(took);
    b.setAttribute('aria-label', c.when + ', ' + c.use + ' on ' + c.model + ', ' + c.said + '. Why it cost this.');
    b.addEventListener('click', function () { OU.call = c.id; OU.view = 'call'; orbUsageLoad(true); });
    li.appendChild(b);
    list.appendChild(li);
  });
  body.appendChild(list);

  var pages = el('div', 'ou-pages');
  if (u.offset > 0) {
    var prev = el('button', 'ou-btn', 'The 50 before');
    prev.type = 'button';
    prev.addEventListener('click', function () { OU.offset = Math.max(0, u.offset - 50); orbUsageLoad(true); });
    pages.appendChild(prev);
  }
  pages.appendChild(el('span', 'ou-hint', (u.count ? (u.offset + 1) + ' to ' + (u.offset + (u.calls || []).length) + ' of ' : '') + ouCount(u.count)));
  if (u.more) {
    var nextb = el('button', 'ou-btn', 'The next 50');
    nextb.type = 'button';
    nextb.addEventListener('click', function () { OU.offset = u.offset + 50; orbUsageLoad(true); });
    pages.appendChild(nextb);
  }
  body.appendChild(pages);
}

/* ---- one call ----------------------------------------------------------- */

function ouPaintCall(c) {
  ouPaintTrail({ trail: OU.trail || ouTrailNow() });
  $('orbUsagePeriod').textContent = '';
  var body = $('orbUsageBody');
  body.textContent = '';
  var h = el('h2', 'ou-headline');
  h.tabIndex = -1;
  h.textContent = c.why;
  body.appendChild(h);
  body.appendChild(el('p', 'ou-sub', c.when + ' – ' + c.use + ' – ' + c.company + ', ' + c.model));
  ouPaintExchange(body, c.exchange);

  var parts = c.parts || [];
  if (parts.length) {
    var sec = el('section', 'ou-part');
    sec.appendChild(el('h3', 'ou-h', 'What the cost is made of'));
    var bar = el('div', 'ou-split');
    bar.setAttribute('aria-hidden', 'true');
    parts.forEach(function (p, i) {
      if (!(p.share > 0)) return;
      var s = el('i');
      s.style.flex = (p.share * 100) + ' 1 0';
      s.style.background = OU_COLOURS[i % OU_COLOURS.length];
      bar.appendChild(s);
    });
    sec.appendChild(bar);
    var t = el('table', 'ou-ptable');
    var th = el('thead');
    var tr = el('tr');
    ['Part', 'Tokens', 'Price a million', 'Cost'].forEach(function (x) { var c2 = el('th', '', x); c2.scope = 'col'; tr.appendChild(c2); });
    th.appendChild(tr);
    t.appendChild(th);
    var tb = el('tbody');
    parts.forEach(function (p, i) {
      var r = el('tr');
      var nm = el('th');
      nm.scope = 'row';
      var sw = el('i', 'ou-sw');
      sw.style.background = OU_COLOURS[i % OU_COLOURS.length];
      nm.appendChild(sw);
      nm.appendChild(document.createTextNode(p.name));
      nm.appendChild(el('small', '', p.said));
      r.appendChild(nm);
      r.appendChild(el('td', '', p.tokens == null ? String(p.count) : ouCount(p.tokens)));
      r.appendChild(el('td', '', p.per_million == null ? '' : '$' + (+p.per_million.toFixed(3))));
      r.appendChild(el('td', 'ou-pcost', p.money));
      tb.appendChild(r);
    });
    t.appendChild(tb);
    sec.appendChild(t);
    if (!c.parts_match) {
      sec.appendChild(el('p', 'ou-note', 'The log says this call cost ' + c.said + '; these parts are worked out from its tokens and list prices, ' +
        'and differ, because this model is billed at a rate of its own.'));
    }
    body.appendChild(sec);
  } else if (c.cost == null && c.status === 'ok') {
    body.appendChild(el('p', 'ou-note', 'Only its tokens are logged for this call, not its price, so it has no dollars here.'));
  }

  var pieces = (c.pieces || []).filter(function (p) { return p.chars; });
  if (c.makeup && c.makeup.kept) {
    ouPaintMakeup(body, c.makeup);
    if (c.rules) ouPaintRules(body, c.rules);
  } else if (pieces.length) {
    var ps = el('section', 'ou-part');
    ps.appendChild(el('h3', 'ou-h', 'What it sent'));
    ps.appendChild(el('p', 'ou-hint', (c.sent ? ouCount(c.sent) + ' tokens in all, ' + Math.round((c.cached_share || 0) * 100) +
      '% of them read from the cache. ' : '') + 'Made of, in characters:'));
    var most = 0;
    pieces.forEach(function (p) { if (p.chars > most) most = p.chars; });
    var pl = el('ul', 'ou-pieces');
    pieces.forEach(function (p) {
      var li = el('li');
      li.appendChild(el('span', 'ou-rtext', p.name));
      var b = el('span', 'ou-rbar');
      var f = el('i');
      f.style.width = Math.max(p.chars / most * 100, 1) + '%';
      b.appendChild(f);
      li.appendChild(b);
      li.appendChild(el('span', 'ou-rfig', ouCount(p.chars)));
      pl.appendChild(li);
    });
    ps.appendChild(pl);
    var conv = (c.pieces || []).filter(function (p) { return p.last; })[0];
    if (conv && (c.pieces || []).some(function (p) { return /\d+ messages$/.test(p.name); })) ps.appendChild(el('p', 'ou-hint', 'The newest message was ' + ouCount(conv.last) + ' characters; the rest is the conversation so far, sent again with every call.'));
    body.appendChild(ps);
  } else {
    body.appendChild(el('p', 'ou-note', 'What this call sent is not logged in parts, only its size: ' + ouCount(c.request_bytes) + ' bytes.'));
  }
  if (c.makeup && !c.makeup.kept && c.makeup.note && pieces.length) body.appendChild(el('p', 'ou-note', c.makeup.note));

  var fs = el('section', 'ou-part');
  fs.appendChild(el('h3', 'ou-h', 'Everything else the log knows'));
  var dl = el('dl', 'ou-facts ou-callfacts');
  var fact = function (k, v, node) {
    if (!v && !node) return;
    var d = el('div');
    d.appendChild(el('dt', '', k));
    var dd = el('dd', '', v || '');
    if (node) dd.appendChild(node);
    d.appendChild(dd);
    dl.appendChild(d);
  };
  var started = null;
  if (c.origin && c.origin.link) {
    started = /** @type {HTMLAnchorElement} */ (linkTo(el('a', 'ou-link', c.origin.name), c.origin.link));
    started.addEventListener('click', ouLeave);
  }
  fact('What started it', started ? '' : (c.origin && c.origin.name), started);
  // Which source fed it, for a memory call, and the item it was working on (task 182, step 182-15).
  fact('Memory source', c.source);
  fact('Item', c.source_key);
  fact('Paid', 'Per use, through Rouh\'s own ' + c.company + ' key');
  fact('No price because', c.why_unpriced);
  fact('Thinking', [c.thinking, c.effort ? 'effort ' + c.effort : ''].filter(Boolean).join(', '));
  fact('Longest answer allowed', c.max_tokens ? ouCount(c.max_tokens) + ' tokens' : '');
  fact('How it ended', c.status_said + (c.error ? ': ' + c.error : ''));
  fact('Took', c.took + (c.first_word !== 'not logged' ? ', first word after ' + c.first_word : ''));
  fact('Try', c.attempt > 1 ? 'Try ' + c.attempt + ': it was sent again after a failure' : 'The first try');
  if (c.same_turn && c.same_turn.calls > 1) fact('The same reply', c.same_turn.calls + ' calls in all, ' + c.same_turn.said + ' together');
  if (c.same_request > 0) fact('Sent again word for word', c.same_request + (c.same_request === 1 ? ' more time' : ' more times'));
  fs.appendChild(dl);
  body.appendChild(fs);
}

/* What one call was made of (`rouh/call_makeup.py`, task 182, step 182-18): the owner's "where the 380,000
   tokens come from. Is it the history of the chat, files from the task, loaded memory, or what?" Whether the
   cache hit and why, then one bar of the cost by group, a table of every part under its group, and the ten
   largest single items. */
var OU_GROUP_COLOURS = { instructions: OU_COLOURS[0], tools: OU_COLOURS[3], history: OU_COLOURS[1],
  turn: OU_COLOURS[2], output: OU_COLOURS[4] };

/* Which of Rouh's built-in rules this call's message was given, by tier (`rouh/rule_tiers.py`, task 182, step
   182-23): what the message was spotted to be about, the rules told for it alone, the tools that brought their
   own, and a flag for anything it touched with none of its rules in front of the model. */
/** @param {HTMLElement} body @param {any} r */
function ouPaintRules(body, r) {
  var sec = el('section', 'ou-part ou-rules');
  sec.appendChild(el('h3', 'ou-h', 'Rules this message was given'));
  var list = function (/** @type {string[]} */ xs) { return xs && xs.length ? xs.join(', ') : ''; };
  var flags = r.flags || [];
  var head = el('p', 'ou-cache ou-cache-' + (flags.length ? 'missed' : 'hit'));
  head.appendChild(el('strong', 'ou-cachetag', flags.length ? 'Flagged' : 'Covered'));
  head.appendChild(document.createTextNode(' ' + (flags.length
    ? 'It touched ' + list(flags) + ' with none of its rules loaded.'
    : (r.touched && r.touched.length ? 'Every topic it touched had its rules: ' + list(r.touched) + '.'
      : 'It touched none of the topics whose rules come only when needed.'))));
  sec.appendChild(head);
  var dl = el('dl', 'ou-facts ou-callfacts');
  var fact = function (/** @type {string} */ k, /** @type {string} */ v) {
    if (!v) return;
    var d = el('div');
    d.appendChild(el('dt', '', k));
    d.appendChild(el('dd', '', v));
    dl.appendChild(d);
  };
  fact('Spotted in the message', list(r.topics) || 'nothing');
  fact('Told for this message alone', r.tier3 && r.tier3.length
    ? list(r.tier3) + ', about ' + ouCount(r.tier3_tokens) + ' tokens' : 'none');
  fact('Came with a loaded tool', list(r.tier2) || 'none');
  fact('Built-in rules', r.version ? 'In tiers (version ' + r.version + ')' : 'All sent with every message');
  sec.appendChild(dl);
  body.appendChild(sec);
}

/** @param {HTMLElement} body @param {any} m */
function ouPaintMakeup(body, m) {
  var sec = el('section', 'ou-part ou-makeup');
  sec.appendChild(el('h3', 'ou-h', 'What this call was made of'));
  var cache = m.cache || {};
  if (cache.said) {
    var cp = el('p', 'ou-cache ou-cache-' + (cache.state || 'none'));
    var label = { hit: 'Cache hit', partly: 'Cache partly hit', missed: 'Cache missed', none: 'No cache' }[cache.state] || 'Cache';
    cp.appendChild(el('strong', 'ou-cachetag', label));
    var said = String(cache.said).replace(/^The cache (hit|missed)[:,]?\s*/, '');
    cp.appendChild(document.createTextNode(' ' + said.charAt(0).toUpperCase() + said.slice(1)));
    sec.appendChild(cp);
    (cache.facts || []).forEach(function (f) { sec.appendChild(el('p', 'ou-hint', f)); });
  }
  var groups = (m.groups || []).filter(function (g) { return g.tokens > 0; });
  var bar = el('div', 'ou-split');
  bar.setAttribute('role', 'img');
  bar.setAttribute('aria-label', groups.map(function (g) { return g.name + ' ' + Math.round(g.share * 100) + '%'; }).join(', '));
  groups.forEach(function (g) {
    if (!(g.share > 0)) return;
    var s = el('i');
    s.style.flex = (g.share * 100) + ' 1 0';
    s.style.background = OU_GROUP_COLOURS[g.group] || OU_COLOURS[5];
    s.title = g.name + ': ' + Math.round(g.share * 100) + '% of the cost';
    bar.appendChild(s);
  });
  sec.appendChild(bar);

  var t = el('table', 'ou-ptable ou-mtable');
  var th = el('thead');
  var tr = el('tr');
  ['Part', 'Tokens', 'Cost', 'Share'].forEach(function (x) { var c2 = el('th', '', x); c2.scope = 'col'; tr.appendChild(c2); });
  th.appendChild(tr);
  t.appendChild(th);
  var tb = el('tbody');
  groups.forEach(function (g) {
    var r = el('tr', 'ou-mgroup');
    var nm = el('th');
    nm.scope = 'row';
    var sw = el('i', 'ou-sw');
    sw.style.background = OU_GROUP_COLOURS[g.group] || OU_COLOURS[5];
    nm.appendChild(sw);
    nm.appendChild(document.createTextNode(g.name));
    if (g.group === 'tools' && m.tools) nm.appendChild(el('small', '', m.tools.sent + ' sent in full' + (m.tools.waiting ? ', ' + m.tools.waiting + ' more only named, to be searched for' : '')));
    if (g.group === 'history' && m.messages) nm.appendChild(el('small', '', ouCount(m.messages) + (m.messages === 1 ? ' message' : ' messages') + ' sent'));
    r.appendChild(nm);
    r.appendChild(el('td', '', ouCount(g.tokens)));
    r.appendChild(el('td', 'ou-pcost', g.money));
    r.appendChild(el('td', '', Math.round(g.share * 100) + '%'));
    tb.appendChild(r);
    (m.parts || []).filter(function (p) { return p.group === g.group && p.tokens > 0; }).forEach(function (p) {
      if (g.group === 'output' || g.group === 'tools') return;
      var pr = el('tr', 'ou-mpart');
      var pn = el('th', '', p.name);
      pn.scope = 'row';
      pr.appendChild(pn);
      pr.appendChild(el('td', '', ouCount(p.tokens)));
      pr.appendChild(el('td', '', p.money));
      pr.appendChild(el('td', '', Math.round(p.share * 100) + '%'));
      tb.appendChild(pr);
    });
  });
  t.appendChild(tb);
  sec.appendChild(t);
  if (m.chat) {
    var since = m.chat.since ? new Date(m.chat.since * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '';
    sec.appendChild(el('p', 'ou-hint', 'This chat: ' + m.chat.kind + ' It holds ' + ouCount(m.chat.messages_held) + ' messages' + (since ? ', the first on ' + since : '') + '.'));
  }
  body.appendChild(sec);

  var big = m.largest || [];
  if (big.length) {
    var ls = el('section', 'ou-part');
    ls.appendChild(el('h3', 'ou-h', 'The largest single items'));
    var box = el('div', 'ou-tablebox');
    var lt = el('table', 'ou-ptable ou-ltable');
    var lh = el('thead');
    var lr = el('tr');
    ['Item', 'Tokens', 'Cost'].forEach(function (x) { var c2 = el('th', '', x); c2.scope = 'col'; lr.appendChild(c2); });
    lh.appendChild(lr);
    lt.appendChild(lh);
    var lb = el('tbody');
    big.forEach(function (it) {
      var r = el('tr');
      var nm = el('th', '', it.label);
      nm.scope = 'row';
      nm.appendChild(el('small', '', it.kind + (it.where ? ', ' + it.where : '')));
      r.appendChild(nm);
      r.appendChild(el('td', '', ouCount(it.tokens)));
      r.appendChild(el('td', 'ou-pcost', it.money));
      lb.appendChild(r);
    });
    lt.appendChild(lb);
    box.appendChild(lt);
    ls.appendChild(box);
    body.appendChild(ls);
  }
  if (m.how) body.appendChild(el('p', 'ou-note', 'About these numbers: ' + m.how.charAt(0).toLowerCase() + m.how.slice(1)));
}

/* What the call was asked, by whom, and what came back (`usage_drill.exchange`): the owner's
   first question on this page, so it comes before what the cost is made of. Each text is a block
   that wraps at any width, cut to a few lines with Show all when it is longer. */
function ouPaintExchange(body, x) {
  if (!x) return;
  var sec = el('section', 'ou-part ou-qa');
  sec.appendChild(el('h3', 'ou-h', 'What was asked and what came back'));
  var shown = false;
  if (x.who) {
    var w = el('p', 'ou-qa-who');
    w.appendChild(el('span', 'ou-qa-k', (x.who_said || 'Asked by') + ' '));
    w.appendChild(el('span', '', x.who));
    sec.appendChild(w);
  }
  if (x.request && x.request.words) {
    shown = true;
    var rq = ouQaBlock(sec, 'The request', x.request.words, x.request.truncated, 'the first 4,000 characters');
    if (x.request.pointed_at) {
      var pt = el('p', 'ou-qa-point');
      pt.appendChild(el('span', 'ou-qa-k', 'Pointing at: '));
      pt.appendChild(el('span', '', x.request.pointed_at));
      rq.insertBefore(pt, rq.children[1]);
    }
  }
  if (x.response && (x.response.words || (x.response.tools || []).length)) {
    shown = true;
    var label = x.response.whole_question ? 'Ask AI\'s answer' : 'The response';
    var rs = ouQaBlock(sec, label, x.response.words, x.response.truncated, 'the first 8,000 characters');
    var tools = x.response.tools || [];
    if (tools.length) {
      var tl = el('p', 'ou-qa-tools');
      tl.appendChild(el('span', 'ou-qa-k', tools.length === 1 ? 'Tool it called: ' : 'Tools it called: '));
      var counted = {};
      tools.forEach(function (t) { counted[t] = (counted[t] || 0) + 1; });
      Object.keys(counted).forEach(function (t) {
        tl.appendChild(el('code', 'ou-qa-tool', t + (counted[t] > 1 ? ' \u00d7' + counted[t] : '')));
      });
      rs.appendChild(tl);
    }
  }
  var changed = x.changed || [];
  if (changed.length) {
    shown = true;
    var cb = el('div', 'ou-qa-block');
    cb.appendChild(el('h4', 'ou-qa-label', 'What it changed on the page'));
    var ul = el('ul', 'ou-qa-changed');
    changed.forEach(function (t) { ul.appendChild(el('li', '', t)); });
    cb.appendChild(ul);
    sec.appendChild(cb);
  }
  if (x.note) sec.appendChild(el('p', shown ? 'ou-note' : 'ou-qa-none', x.note));
  body.appendChild(sec);
}

function ouQaBlock(sec, label, words, cut, kept) {
  var b = el('div', 'ou-qa-block');
  b.appendChild(el('h4', 'ou-qa-label', label));
  var t = el('div', 'ou-qa-text ou-qa-clamp', words || '');
  if (!words) {
    t.classList.add('ou-qa-empty');
    t.textContent = 'No words: only the tool call below.';
  }
  b.appendChild(t);
  if (cut) b.appendChild(el('p', 'ou-hint', 'Cut here: the log keeps ' + kept + '.'));
  sec.appendChild(b);
  var more = /** @type {HTMLButtonElement} */ (el('button', 'ou-qa-more', 'Show all'));
  more.type = 'button';
  more.setAttribute('aria-expanded', 'false');
  more.hidden = true;
  more.addEventListener('click', function () {
    var open = t.classList.toggle('ou-qa-clamp') === false;
    more.textContent = open ? 'Show less' : 'Show all';
    more.setAttribute('aria-expanded', open ? 'true' : 'false');
  });
  b.insertBefore(more, t.nextSibling);
  requestAnimationFrame(function () { more.hidden = !(t.scrollHeight > t.clientHeight + 2); });
  return b;
}

function ouTrailNow() {
  return OU.filters.map(function (f) { return { dim: f[0], value: f[1], name: f[1], what: '' }; });
}

// Wired from app/orb.js, at the place in it where this code always ran.
function wireOrbUsage() {
  var btn = $('orbUsage'), back = $('orbUsageBack');
  if (!btn || !back) return;
  btn.addEventListener('click', function () { orbUsageShow(!orbUsageOpen()); });
  back.addEventListener('click', function () { orbUsageShow(false); });
  window.addEventListener('resize', function () {
    if (!orbUsageOpen()) return;
    if (OU.thin) OU.thin();
  });
  // A link to the screen itself, `?costs=1`: the spending limit's notices lead here
  // (`rouh/spending_limit.py`). The orb opens over the whole screen, then the screen in it.
  var open = function (e) {
    // Asked for a split (`detail.by`, such as "route" from Models' "See which plan answered"): the top level, split so.
    var by = e && e.detail && e.detail.by;
    if (by) { OU.filters = []; OU.by = String(by); OU.view = 'level'; OU.unpriced = false; }
    // Asked for one thing already chosen (`detail.filters`, such as a chat from its three dots, chat_cost of
    // `rouh/first_settled.py`): that level, split the next way down, over the last 30 days.
    var chosen = e && e.detail && e.detail.filters;
    if (Array.isArray(chosen) && chosen.length) {
      OU.filters = chosen.map(function (f) { return [String(f[0]), String(f[1])]; });
      OU.by = ''; OU.view = 'level'; OU.unpriced = false; OU.offset = 0;
      OU.period = { kind: 'days30', at: '', start: '', end: '' };
    }
    orbExpand(true);
    var tries = 0;
    var wait = function () {
      if (ORBX.state === 'open') { orbUsageShow(true); return; }
      if (++tries < 40) setTimeout(wait, 100);
    };
    wait();
  };
  // The same from a notice's button, without leaving the page (app/notices.js).
  window.addEventListener('rouh:costs', open);
  var at = new URL(window.location.href);
  if (at.searchParams.get('costs') === '1') {
    at.searchParams.delete('costs');
    try { history.replaceState(history.state, '', at.pathname + at.search + at.hash); } catch (e) { /* kept */ }
    open();
  }
}

export { orbUsageOpen, orbUsageShow, orbUsageUp, wireOrbUsage };
