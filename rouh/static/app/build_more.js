/* Rouh's page, four genes for building Rouh faster (`rouh/build_more.py`, night 57).
 *
 * Outside the chain, like app/build_flow.js, and imported by app.js after it. The page is told which
 * are on, and the workspace of Rouh's own code, in `#rouhBuildMore`.
 *
 * - screen_errors: each script error of this page, and each request Rouh's server answered with a
 *   failure, is sent to the server, which hands the newest to the next run of Rouh's code.
 * - request_broke: a request Rouh's server answered with a failure (500 and over) is said once as a
 *   notice with Fix it (Start a run on Rouh's code, the request and its answer written) or Copy,
 *   saying what it was for, that it was not done, and whether that matters. One that met Rouh
 *   starting again after a change waits for it and is sent again, and is never offered Fix it.
 * - screen_trouble: What went wrong here (the menu's link presses `#screenTroubleBtn`) lists what
 *   this screen had go wrong since it was opened, with Fix them in one run and Copy the details.
 * - brief_check: under Start a run's brief, on Rouh's code, four marks of what a good brief says,
 *   each ticked as its words are typed.
 *
 * And night 58's four for building Rouh faster (`rouh/build_quick.py`), told which are on in
 * `#rouhBuildQuick`:
 * - socket_drops: a drop of the connection to Rouh with no restart behind it is listed in What went
 *   wrong here, and sent, once it is back, for the next run's brief.
 * - request_slow: a reading of Rouh's server that takes `SLOW_MS` or more is said once as a notice
 *   with Fix it: the server says which page, which call, where the time went and whether the fix is
 *   for every one of a kind or this page only (`POST /api/build-quick/slow`, `rouh/slow_reads.py`).
 * - screen_owner: Whose screen is this (the menu's link presses `#screenOwnerBtn`): the genes that
 *   make the screen you are on, their files, and Start a run on it.
 * - brief_where: Start a run on Rouh's code carries a line of where you were into its brief.
 *
 * And night 59's four (`rouh/build_swift.py`), told which are on in `#rouhBuildSwift`:
 * - brief_files: the server's only (a run's brief is given the files of the screen you were on).
 * - asset_broke: a stylesheet, script or picture of Rouh's own that did not load is said once, with
 *   Fix it.
 * - screen_changes: When did this screen change (the menu's link presses `#screenChangesBtn`): the
 *   newest changes to the screen's files, with Start a run on it.
 * - brief_steps: Start a run on Rouh's code carries the last screens opened and buttons pressed.
 */
import { sbSet } from 'app/controls.js';
import { $, el } from 'app/helpers.js';
import { notify, ON_SAID } from 'app/notices.js';
import { ONE, oneOpen, oneStartOpen } from 'app/runs.js';
import { S } from 'app/socket.js';

/** @type {{on: string[], code: string}} */
var MORE = (function () {
  try {
    var node = document.getElementById('rouhBuildMore');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function moreOn(name) { return MORE.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function moreUsed(name, event, detail) {
  realFetch('/api/build-more', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** Inside the phone frame (`phone_view`) the page is the person's screen, not a second desk. */
var FRAMED = (function () { try { return window.self !== window.top; } catch (err) { return true; } }());

/** The browser's own fetch, before this module wraps it. */
var realFetch = window.fetch.bind(window);

/** Everything that went wrong on this screen since it was opened, oldest first.
 * @type {{kind: string, what: string, where: string, at: number, times: number}[]} */
var SEEN = [];
var OPENED = Date.now();

/** Not Rouh's own, or nothing to fix (the same as `page_broke`'s, in app/build_flow.js). */
var NOISE = /ResizeObserver loop|Script error\.?$|^Load failed$|NetworkError|Failed to fetch|Rouh could not be reached\. Check that this device is online|AbortError|The operation was aborted|play\(\) (request|failed)|NotAllowedError/i;

/** The screen, as a run is told it. */
function screenNow() { return location.pathname + location.search; }

/** Something went wrong: kept for What went wrong here, and sent for the next run's brief.
 * @param {string} kind 'script' or 'request' @param {string} what @param {string} where */
function seen(kind, what, where) {
  what = String(what || '').replace(/\s+/g, ' ').trim().slice(0, 300);
  if (!what) return;
  var same = SEEN.filter(function (s) { return s.kind === kind && s.what === what && s.where === where; })[0];
  if (same) { same.times += 1; same.at = Date.now(); }
  else { SEEN.push({ kind: kind, what: what, where: where, at: Date.now(), times: 1 }); if (SEEN.length > 50) SEEN.shift(); }
  if (moreOn('screen_errors') && (kind === 'script' || kind === 'request')) {
    realFetch('/api/build-more/trouble', { method: 'POST', keepalive: true, credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: kind, what: what, where: where, screen: screenNow() }) }).catch(function () {});
  }
}

/** Whether a file is one of this page's own scripts. @param {string} file */
function ours(file) {
  if (!file) return false;
  try { return new URL(file, location.href).origin === location.origin; } catch (err) { return false; }
}

var WATCH = !FRAMED && (moreOn('screen_errors') || moreOn('request_broke') || moreOn('screen_trouble'));

if (WATCH) {
  window.addEventListener('error', function (e) {
    if (!e.message || !ours(e.filename) || NOISE.test(e.message)) return;
    var file = String(e.filename).replace(/^https?:\/\/[^/]+/, '').replace(/^\/a\/[0-9a-f]+\//, 'rouh/static/');
    seen('script', String(e.message).replace(/^Uncaught\s+/, ''), file + ':' + e.lineno + ':' + e.colno);
  });
  window.addEventListener('unhandledrejection', function (e) {
    var r = e.reason;
    var msg = r && r.message ? String(r.message) : String(r);
    var stack = r && r.stack ? String(r.stack) : '';
    if (!stack || stack.indexOf(location.origin) < 0 || NOISE.test(msg) || (r && r.name === 'AbortError')) return;
    var first = (stack.split('\n').filter(function (l) { return l.indexOf(location.origin) >= 0; })[0] || '').trim();
    seen('script', msg, first.replace(location.origin, '').replace(/^at\s+/, '').replace(/\/a\/[0-9a-f]+\//, 'rouh/static/'));
  });
}

/* ---------- request_broke ---------- */

/* Petar, 28 November 2026: "every time rouh evolves, and is down I get this notification. it
   feels wrong. first of all it doesn't tell me what couldn't happen. then i don't know if it
   will ever happen and how critical it was". While Rouh starts again after a change lands, the
   proxy in front of it (Caddy, `deploy/stack/compose.yml`, edge) answers every request 502, and
   the screen's own refreshes - the orb's load, what was read, the day's one thing - each came
   back as "could not do that" with Fix it. So now:

   - A request answered 502, 503 or 504 (the proxy saying Rouh is not there), or any 5xx while
     the socket says Rouh is Evolving (`S.renewing`), waits for Rouh to answer `/healthz` again
     and is sent again then, and the screen gets that answer as though nothing happened. Asking
     again is only for what cannot have been done twice: anything that only reads, and a change
     the proxy never handed to Rouh (502 or 503). Nothing is said if it then works.
   - If Rouh is not back within `AWAY_MS`, or the request was a change that may have reached it,
     one plain notice says what it was, that it was not done, whether that matters, and that it
     will not be tried again by itself. No Fix it: a restart is not a fault in the code.
   - A real fault (Rouh answered and failed, or failed again once back) says the same three
     things, and only then offers Fix it. */

var BROKE = { said: /** @type {string[]} */ ([]) };

//: How long a request waits for Rouh to come back from a restart before it is given up.
var AWAY_MS = 4 * 60 * 1000;
//: How often `/healthz` is asked while Rouh is away.
var AWAY_EVERY = 2000;

/** One shared wait for Rouh to answer again, however many requests are waiting on it.
 * @type {{back: Promise<boolean>|null, again: Record<string, Promise<Response>>}} */
var AWAY = { back: null, again: {} };

/** Rouh answering `/healthz` with its database up: true when it does, false after `AWAY_MS`. */
function rouhBack() {
  if (AWAY.back) return AWAY.back;
  var until = Date.now() + AWAY_MS;
  AWAY.back = new Promise(function (resolve) {
    function ask() {
      realFetch('/healthz', { cache: 'no-store', credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : null; })
        .catch(function () { return null; })
        .then(function (said) {
          if (said && said.ok) { resolve(true); return; }
          if (Date.now() >= until) { resolve(false); return; }
          setTimeout(ask, AWAY_EVERY);
        });
    }
    setTimeout(ask, 800);
  });
  AWAY.back.then(function () { AWAY.back = null; });
  return AWAY.back;
}

/** What a request was for, in the person's words, from where it went.
 * @type {[RegExp, string][]} */
var WHAT = [
  [/^\/api\/machine\/load/, 'how busy this machine is, for the orb'],
  [/^\/api\/reading/, 'which messages of this chat you have read'],
  [/^\/api\/brief\/one-thing/, "the day's one thing"],
  [/^\/api\/brief/, 'the morning brief'],
  [/^\/api\/easy-start/, 'the getting-started tips'],
  [/^\/api\/transcript/, "this chat's earlier messages"],
  [/^\/api\/threads/, 'the list of chats'],
  [/^\/api\/canvas/, 'the cards on the canvas'],
  [/^\/api\/workspace|^\/api\/task-docs|^\/api\/task-time/, 'the tasks and their files'],
  [/^\/api\/offline/, "this device's offline copy"],
  [/^\/api\/settings/, 'your settings'],
  [/^\/api\/reminders/, 'your reminders'],
  [/^\/api\/goals|^\/api\/quests/, 'your goals'],
  [/^\/api\/decisions/, 'a decision'],
  [/^\/api\/comments/, 'comments'],
  [/^\/api\/usage/, 'usage and costs'],
  [/^\/api\/job|^\/api\/one\//, 'a run'],
  [/^\/api\/share/, 'sharing'],
  [/^\/api\/rules/, 'the rules'],
  [/^\/api\/highlights/, 'highlights'],
  [/^\/api\/notifications/, 'the notifications'],
  [/^\/api\/page-pdf|^\/api\/page-gdoc/, 'a copy of a page'],
];

/** @param {string} path */
function whatFor(path) {
  var p = path.split('?')[0];
  for (var i = 0; i < WHAT.length; i++) if (WHAT[i][0].test(p)) return WHAT[i][1];
  return 'something this screen asked for (' + p + ')';
}

/** Only reads, so asking twice changes nothing. @param {string} method */
function onlyReads(method) { return method === 'GET' || method === 'HEAD'; }

/** The brief Fix it writes for one failed request.
 * @param {string} method @param {string} path @param {number} status @param {string} said @param {string} how */
function requestBrief(method, path, status, said, how) {
  var lines = [
    'A request of Rouh\'s own page failed, and the screen said so:',
    '',
    '> ' + method + ' ' + path + ' (' + whatFor(path) + ') was answered ' + status + '.',
  ];
  if (how) lines.push('', how);
  if (said) lines.push('', 'What the server answered, the start of it:', '```', said, '```');
  lines.push('',
    'The screen: ' + screenNow() + ', at ' + new Date().toISOString() + ', in a window '
      + window.innerWidth + ' by ' + window.innerHeight + '.',
    'The browser: ' + navigator.userAgent + '.',
    '', 'Rouh\'s own log will have the error behind it. Drive the browser to that screen and watch it fail, '
      + 'fix the cause, watch it not fail, and land it.');
  return lines.join('\n');
}

/** Say a real fault once a path, three a screen at most: what it was, that it was not done and
 * will not be tried again, whether that matters, and Fix it.
 * @param {string} method @param {string} path @param {number} status @param {string} said @param {string} how */
function requestSay(method, path, status, said, how) {
  var key = method + ' ' + path.split('?')[0];
  if (BROKE.said.indexOf(key) >= 0 || BROKE.said.length >= 3) return;
  BROKE.said.push(key);
  var details = requestBrief(method, path, status, said, how);
  var reads = onlyReads(method);
  /** @type {{label: string, run: () => void}} */
  var action = MORE.code ? {
    label: 'Fix it',
    run: function () {
      moreUsed('request_broke', 'opened', key + ' ' + status);
      oneStartOpen({ brief: details, space: MORE.code, agent: 'claude' });
    }
  } : {
    label: 'Copy the details',
    run: function () {
      moreUsed('request_broke', 'copied', key + ' ' + status);
      try { navigator.clipboard.writeText(details); } catch (err) { /* nothing copied */ }
      notify('The details are copied.', { tone: 'success', body: 'Paste them to whoever looks after this Rouh.' });
    }
  };
  var what = whatFor(path);
  notify(reads ? 'Part of this screen could not load.' : 'Something you did was not done.', {
    tone: 'warning', kind: 'request_broke',
    body: (reads ? 'Loading ' : 'Saving ') + what + ' hit an error in Rouh (' + status + ') and will not be retried. '
      + (reads ? 'Nothing you did is lost; this screen may be out of date. ' : 'Do it again if you need it. ')
      + (MORE.code ? 'Fix it starts a run to fix the cause.' : 'Copy the details for whoever looks after this Rouh.'),
    action: action, for: 15000
  });
}

/** Rouh stayed away longer than a request could wait, or a change may have reached it as it
 * went: said once a path, plainly, and with nothing to fix. @param {string} method @param {string} path @param {boolean} cut */
function awaySay(method, path, cut) {
  var key = 'away ' + method + ' ' + path.split('?')[0];
  if (BROKE.said.indexOf(key) >= 0) return;
  BROKE.said.push(key);
  var what = whatFor(path);
  if (onlyReads(method)) {
    notify('Rouh is taking long to come back.', {
      tone: 'info', kind: 'request_away',
      body: 'It is restarting after a change, so ' + what + ' did not refresh. Nothing is lost: it refreshes once Rouh is back.',
      for: 12000
    });
  } else {
    notify(cut ? 'Rouh restarted while saving.' : 'Rouh was restarting: not saved.', {
      tone: 'warning', kind: 'request_away',
      body: (cut ? 'Saving ' + what + ' may not have finished. ' : 'Saving ' + what + ' did not reach it. ')
        + 'It will not be retried: do it again once Rouh is back.',
      for: 20000
    });
  }
}

/** The page's own requests to Rouh's server, and none of these genes' own. @param {string} path */
function watched(path) {
  return path.indexOf('/api/') === 0 && path.indexOf('/api/build-more') !== 0;
}

/** The answer came from the proxy, not from Rouh: Rouh was not there. @param {number} status */
function proxyAway(status) { return status === 502 || status === 503 || status === 504; }

/** The request once more, as it was first sent; null when its body cannot be sent twice.
 * @param {RequestInfo|URL} input @param {RequestInit|undefined} init @param {Request|null} spare */
function sendAgain(input, init, spare) {
  if (init && init.body && typeof ReadableStream === 'function' && init.body instanceof ReadableStream) return null;
  if (spare) return realFetch(spare, init);
  return realFetch(input, init);
}

/** Wait for Rouh, then ask again; the same reading asked many times while away is asked once.
 * @param {string} key @param {() => Promise<Response>|null} again @param {AbortSignal|null|undefined} signal
 * @returns {Promise<Response|null>} null when Rouh did not come back in time */
function afterBack(key, again, signal) {
  var waited = rouhBack().then(function (back) {
    if (!back) return null;
    if (key && AWAY.again[key]) return AWAY.again[key].then(function (r) { return r.clone(); });
    var p = again();
    if (!p) return null;
    if (key) {
      AWAY.again[key] = p;
      p.then(function () { delete AWAY.again[key]; }, function () { delete AWAY.again[key]; });
      return p.then(function (r) { return r.clone(); });
    }
    return p;
  });
  if (!signal) return waited;
  return new Promise(function (resolve, reject) {
    var gone = function () { reject(new DOMException('The operation was aborted.', 'AbortError')); };
    if (signal.aborted) { gone(); return; }
    signal.addEventListener('abort', gone, { once: true });
    waited.then(resolve, reject);
  });
}

if (WATCH) {
  window.fetch = function (input, init) {
    var url = '';
    var method = 'GET';
    try {
      url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
      method = String((init && init.method) || (typeof input === 'object' && 'method' in input ? input.method : 'GET')).toUpperCase();
    } catch (err) { /* not one to look at */ }
    var at;
    try { at = new URL(url, location.href); } catch (err) { return realFetch(input, init); }
    if (at.origin !== location.origin || !watched(at.pathname)) return realFetch(input, init);
    var path = at.pathname + at.search;
    // A Request is used up by sending it: a copy is kept in case it is sent again.
    /** @type {Request|null} */
    var spare = null;
    try { if (input instanceof Request) spare = input.clone(); } catch (err) { spare = null; }
    var signal = (init && init.signal) || (input instanceof Request ? input.signal : null);
    /** @param {Response} r @param {string} how */
    var fault = function (r, how) {
      var copy = r.clone();
      copy.text().then(function (text) {
        var said = String(text || '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 400);
        seen('request', method + ' ' + path.split('?')[0] + ' was answered ' + r.status
          + (said ? ': ' + said.slice(0, 160) : ''), path);
        if (moreOn('request_broke')) requestSay(method, path, r.status, said, how);
      }).catch(function () {});
    };
    return realFetch(input, init).then(function (r) {
      if (r.status < 500) return r;
      var away = proxyAway(r.status) || S.renewing;
      if (!away) { fault(r, ''); return r; }
      // Asked again only when doing it twice cannot do it twice: a reading, or a change the
      // proxy never handed to Rouh. A 504, or a 5xx from Rouh itself as it went, may have been done.
      var safe = onlyReads(method) || r.status === 502 || r.status === 503;
      if (!safe) { awaySay(method, path, true); return r; }
      return afterBack(onlyReads(method) ? method + ' ' + path : '', function () {
        return sendAgain(input, init, spare && spare.clone());
      }, signal).then(function (again) {
        if (!again) { awaySay(method, path, false); return r; }
        if (again.status >= 500) fault(again, 'It was first answered ' + r.status + ', as though Rouh was starting again,'
          + ' was sent again once Rouh\'s /healthz answered, and failed again.');
        return again;
      });
    });
  };
}

/* ---------- screen_trouble ---------- */

/** How each kind is said, in the brief and in the list. @type {Record<string, string>} */
var KINDS = { script: 'A script error', request: 'A failed request', drop: 'A dropped connection', slow: 'A slow request' };
/** @type {Record<string, string>} */
var KIND_NAMES = { script: 'Script error', request: 'Failed request', drop: 'Dropped connection', slow: 'Slow request' };

/** Every line of what went wrong, as a run is told it. */
function troubleBrief() {
  var lines = ['These went wrong on Rouh\'s own screen, ' + screenNow() + ', since it was opened at '
    + new Date(OPENED).toISOString() + ':', ''];
  SEEN.forEach(function (s, i) {
    lines.push((i + 1) + '. ' + (KINDS[s.kind] || 'A failed request') + ': ' + s.what
      + (s.where && s.kind === 'script' ? ' (in ' + s.where + ')' : '') + (s.times > 1 ? ', ' + s.times + ' times' : '') + '.');
  });
  lines.push('', 'The window: ' + window.innerWidth + ' by ' + window.innerHeight + '. The browser: ' + navigator.userAgent + '.',
    '', 'Fix each in this one run: drive the browser to the screen, watch each fail, fix it, watch it not fail, and land it.');
  return lines.join('\n');
}

/** @param {number} t */
function clock(t) {
  var d = new Date(t);
  return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
}

function troubleOpen() {
  sbSet(false);
  var old = $('screenTrouble');
  if (old) old.remove();
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'one-dialog trouble-dialog'));
  dlg.id = 'screenTrouble';
  dlg.setAttribute('aria-labelledby', 'screenTroubleHead');
  var form = el('form', 'trouble-form');
  form.setAttribute('method', 'dialog');
  var head = el('h2', null, 'What went wrong here');
  head.id = 'screenTroubleHead';
  form.appendChild(head);
  var n = SEEN.length;
  form.appendChild(el('p', 'trouble-say', n
    ? (n === 1 ? 'One thing went wrong' : n + ' things went wrong') + ' on this screen since it was opened at ' + clock(OPENED) + '.'
    : 'Nothing went wrong on this screen since it was opened at ' + clock(OPENED) + '.'));
  if (n) {
    var list = el('ol', 'trouble-list');
    SEEN.forEach(function (s) {
      var li = el('li', 'trouble-item');
      li.appendChild(el('span', 'trouble-kind', KIND_NAMES[s.kind] || 'Failed request'));
      li.appendChild(el('span', 'trouble-what', s.what));
      li.appendChild(el('span', 'trouble-when', clock(s.at) + (s.times > 1 ? ', ' + s.times + ' times' : '')
        + (s.where && s.kind === 'script' ? ', in ' + s.where : '')));
      list.appendChild(li);
    });
    form.appendChild(list);
  } else {
    var none = el('p', 'trouble-none', 'If something looked wrong anyway, Change something here or Start a run says it in words.');
    form.appendChild(none);
  }
  var acts = el('div', 'one-actions');
  var close = el('button', 'ctl small' + (n ? '' : ' primary'), 'Close');
  close.setAttribute('value', 'close');
  if (n) {
    var copy = el('button', 'ctl small', 'Copy the details');
    copy.type = 'button';
    copy.addEventListener('click', function () {
      try { navigator.clipboard.writeText(troubleBrief()); } catch (err) { /* nothing copied */ }
      copy.textContent = 'Copied';
    });
    acts.appendChild(copy);
  }
  acts.appendChild(close);
  if (n && MORE.code) {
    var fix = el('button', 'ctl small primary', n === 1 ? 'Fix it in a run' : 'Fix them in one run');
    fix.type = 'button';
    fix.addEventListener('click', function () {
      moreUsed('screen_trouble', 'fixed', n + ' on ' + location.pathname);
      var brief = troubleBrief();
      dlg.close();
      oneStartOpen({ brief: brief, space: MORE.code, agent: 'claude' });
    });
    acts.appendChild(fix);
  }
  form.appendChild(acts);
  dlg.appendChild(form);
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener('close', function () { dlg.remove(); });
  document.body.appendChild(dlg);
  dlg.showModal();
  moreUsed('screen_trouble', 'opened', n + ' on ' + location.pathname);
  var dropsListed = SEEN.filter(function (x) { return x.kind === 'drop'; }).length;
  if (dropsListed && quickOn('socket_drops')) quickUsed('socket_drops', 'listed', dropsListed + ' on ' + location.pathname);
}

if (moreOn('screen_trouble') && !FRAMED) {
  var goTrouble = $('screenTroubleBtn');
  if (goTrouble) goTrouble.addEventListener('click', troubleOpen);
}

/* ---------- brief_check ---------- */

/** What a good brief says, each with the words that say it and what to add when it is missing. */
var MARKS = [
  { id: 'where', name: 'Where', miss: 'which screen or page, such as "on the Models page"',
    test: /(\/[a-z][\w\-/]*)|\b(on|in|at|under|beside|from)\s+(the|a|its|my|each|every)\s+\w+|\b(page|screen|menu|button|dialog|card|box|chat|notice|tab|settings|toggle|link|list|row|bar|panel)\b/i },
  { id: 'wrong', name: 'What is wrong', miss: 'what happens now, such as "nothing happens when I press it"',
    test: /\b(doesn'?t|does not|don'?t|didn'?t|isn'?t|is not|won'?t|can'?t|cannot|never|no longer|broken|breaks|wrong|fails?|failed|error|stuck|missing|gone|slow|hidden|cut off|overlap\w*|empty|nothing|only|too)\b|\b[45]\d\d\b/i },
  { id: 'should', name: 'What it should do', miss: 'what you want instead, such as "it should say why"',
    test: /\b(should|must|want|wanted|needs? to|instead|expect\w*|would like|make it|let me|so that|add|show|put|move|keep)\b/i },
  { id: 'see', name: 'How to see it', miss: 'how to see it done, such as "press Save with a wrong key"',
    test: /\b(press\w*|click\w*|tap\w*|type|open\w*|go to|drive|test|prove|check|try|see it|at (390|1440)|on a phone|on the desk|steps?)\b/i },
];

/** What the dialog's space picker says now. */
function spaceNow() {
  var pick = /** @type {HTMLSelectElement | null} */ ($('oneStartSpace'));
  return pick ? pick.value : '';
}

var CHECK = { complete: false };

/** @param {boolean} [typed] whether the person typed it, rather than a brief being written in for them */
function checkDraw(typed) {
  var row = $('briefCheck');
  var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
  if (!row || !box) return;
  var forCode = !!MORE.code && spaceNow() === MORE.code;
  row.hidden = !forCode;
  if (!forCode) return;
  var text = box.value;
  var missing = /** @type {string[]} */ ([]);
  MARKS.forEach(function (m) {
    var mark = row.querySelector('[data-mark="' + m.id + '"]');
    var met = m.test.test(text);
    if (mark) { mark.classList.toggle('met', met); mark.setAttribute('aria-label', m.name + (met ? ': said' : ': not said yet')); }
    if (!met) missing.push(m.miss);
  });
  var say = $('briefCheckSay');
  if (say) {
    say.textContent = !text.trim() ? 'A good brief says where, what is wrong, what it should do, and how to see it.'
      : missing.length ? 'Still to say: ' + missing[0] + '.' : 'It says all four. A run can start without guessing.';
  }
  var all = !!text.trim() && !missing.length;
  if (all && !CHECK.complete && typed) moreUsed('brief_check', 'complete', String(text.split('\n')[0]).slice(0, 120));
  CHECK.complete = all;
}

if (moreOn('brief_check') && MORE.code && !FRAMED) {
  (function () {
    var box = $('oneStartBrief');
    var dlg = $('oneStartDialog');
    if (!box || !dlg) return;
    var row = el('div', 'brief-check');
    row.id = 'briefCheck';
    row.hidden = true;
    var marks = el('ul', 'brief-check-marks');
    marks.setAttribute('aria-label', 'What a good brief says');
    MARKS.forEach(function (m) {
      var li = el('li', 'brief-check-mark');
      li.setAttribute('data-mark', m.id);
      var tick = el('span', 'brief-check-tick');
      tick.setAttribute('aria-hidden', 'true');
      li.append(tick, el('span', null, m.name));
      marks.appendChild(li);
    });
    var say = el('p', 'brief-check-say');
    say.id = 'briefCheckSay';
    say.setAttribute('aria-live', 'polite');
    row.append(marks, say);
    // Right under the box, above the pictures and the rest of the form.
    var at = box.closest('.field, label') || box;
    at.parentNode.insertBefore(row, at.nextSibling);
    box.addEventListener('input', function (e) { checkDraw(e.isTrusted); });
    var pick = $('oneStartSpace');
    if (pick) pick.addEventListener('change', function () { checkDraw(false); });
    new MutationObserver(function () {
      if (!(/** @type {HTMLDialogElement} */ (dlg)).open) return;
      CHECK.complete = false;
      checkDraw(false);
      window.setTimeout(function () { checkDraw(false); }, 400);
    }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
  }());
}

/* ---------- night 58: rouh/build_quick.py ---------- */

/** @type {{on: string[], code: string, screens: string[][]}} */
var QUICK = (function () {
  try {
    var node = document.getElementById('rouhBuildQuick');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || ''),
      screens: Array.isArray(got.screens) ? got.screens : [] };
  } catch (err) { return { on: [], code: '', screens: [] }; }
}());

/** @param {string} name */
function quickOn(name) { return QUICK.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function quickUsed(name, event, detail) {
  realFetch('/api/build-quick', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** The screen's name, from the gene that has its address, or the page's own title. */
function screenName() {
  var path = location.pathname;
  for (var i = 0; i < QUICK.screens.length; i++) {
    var r = QUICK.screens[i][0];
    if (path === r || path.indexOf(r.replace(/\/$/, '') + '/') === 0) return QUICK.screens[i][1];
  }
  return path === '/' ? 'the main page' : (document.title || path);
}

/* socket_drops */

/** What a close code means, in words (the server's `CODES`). @type {Record<number, string>} */
var CLOSE_SAID = { 1000: 'closed normally', 1001: 'the page or the server went away', 1006: 'cut with no word why',
  1011: 'the server hit an error', 1012: 'the server was restarting', 1013: 'the server said try again later' };

var DROP = { at: 0, code: 0, why: '', screen: '' };

if (quickOn('socket_drops') && !FRAMED) {
  window.addEventListener('rouh:socket-drop', function (e) {
    var d = /** @type {CustomEvent} */ (e).detail || {};
    // Rouh restarting after a change, or a phone putting a tab away, is nothing to fix.
    if (d.renewing || d.hidden || DROP.at) return;
    DROP = { at: Date.now(), code: Number(d.code) || 0, why: String(d.reason || ''), screen: screenNow() };
  });
  window.addEventListener('rouh:socket-back', function (e) {
    var d = /** @type {CustomEvent} */ (e).detail || {};
    if (!DROP.at) return;
    var was = DROP;
    DROP = { at: 0, code: 0, why: '', screen: '' };
    // Back on a new build: it was a restart after all.
    if (d.evolved) return;
    var away = Math.round((Date.now() - was.at) / 100) / 10;
    var said = CLOSE_SAID[was.code] || '';
    seen('drop', 'The connection to Rouh dropped (' + (was.code ? 'code ' + was.code + (said ? ', ' + said : '') : 'no close code')
      + (was.why ? ', the reason given: ' + was.why : '') + ') and was back after ' + away + ' s', was.screen);
    realFetch('/api/build-quick/drop', { method: 'POST', keepalive: true, credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code: was.code, away: away, screen: was.screen, why: was.why }) }).catch(function () {});
  });
}

/* request_slow */

//: A reading that takes this long, or longer, is said.
var SLOW_MS = 8000;

//: A reading is the person's - one they are waiting for - when it starts this soon after their own
//: press, key or step back, after a page was put on the screen (`showLayer`), or after the page
//: opened (`OPEN_MS`). Only those are said as a notice. Every other reading - a sidebar number, a
//: list read again after a change somewhere, a timer, a reconnect's catch-up - is listed in What
//: went wrong here and never said: "your goals were slow", then "Clockwork was slow", came on
//: screens that showed neither, from readings nobody asked for (Petar, 29 November 2026).
var ASKED_MS = 4000;
var OPEN_MS = 10000;
var ASKED = { at: Date.now() };
['pointerdown', 'keydown', 'popstate'].forEach(function (ev) {
  window.addEventListener(ev, function () { ASKED.at = Date.now(); }, true);
});

/** Whether a reading started now is one the person asked for. */
function askedNow() {
  var now = Date.now();
  var shown = Number(window.rouhAskedAt) || 0;
  return now - ASKED.at < ASKED_MS || now - shown < ASKED_MS
    || (typeof performance !== 'undefined' && performance.now() < OPEN_MS);
}
var SLOW = { said: /** @type {string[]} */ ([]), asking: /** @type {string[]} */ ([]) };

/** The brief Fix it writes for a slow reading when the server could not say more. @param {string} path @param {number} ms @param {number} status */
function slowBrief(path, ms, status) {
  return [
    'A reading of Rouh\'s own page was slow, and the screen said so:',
    '',
    '> GET ' + path + ' (' + whatFor(path) + ') took ' + (ms / 1000).toFixed(1) + ' s to answer, with ' + status + '.',
    '',
    'The screen: ' + screenNow() + ' (' + screenName() + '), at ' + new Date().toISOString() + ', in a window '
      + window.innerWidth + ' by ' + window.innerHeight + '.',
    'The browser: ' + navigator.userAgent + '.',
    '', 'Find where the time goes (the view, its queries, anything it waits on), make it answer in well under '
      + 'a second, show the time before and after, and land it.'
  ].join('\n');
}

/** What the server says of one slow reading (`rouh/slow_reads.py`).
 * @typedef {{ target: string, scope: string, every: string, item: string, title: string, headline: string,
 *   body: string, details: string, brief: string, call: { endpoint: string, method: string } }} SlowSaid */

/** A run of Rouh's own code still going on the same fix: its brief's first line names the shared
 * path (`slow reading: GET /api/transcript?chat={chat}`), whichever chat was slow. @param {string} title */
function slowRunOn(title) {
  var mark = (/\(slow reading: [^)]+\)/.exec(title) || [''])[0];
  if (!mark || !ONE || !ONE.runs) return '';
  var ended = { done: 1, unfinished: 1, failed: 1, lost: 1, refused: 1, reaped: 1 };
  for (var id in ONE.runs) {
    var r = ONE.runs[id];
    if (r && !ended[r.state] && String(r.title || '').indexOf(mark) >= 0) return id;
  }
  return '';
}

/** Say a slow reading once for each code path it is slow in, two a screen at most: the page, the
 * call, where the time went, and what Fix it will fix (every one of a kind, or this page only).
 * @param {string} path @param {number} ms @param {number} status @param {string} timing @param {string} later
 * @param {boolean} asked whether the person asked for it (`askedNow`) */
function slowSay(path, ms, status, timing, later, asked) {
  var key = path.split('?')[0];
  seen('slow', 'GET ' + key + ' took ' + (ms / 1000).toFixed(1) + ' s' + (asked ? '' : ', behind the screen'), path);
  // A reading for something not on the screen (`X-Rouh-Later: now`), or one nobody asked for
  // (`askedNow`), kept nobody waiting: it is listed in What went wrong here and never said.
  if (later === 'now' || !asked) return;
  if (SLOW.said.length >= 2 || !QUICK.code || SLOW.asking.indexOf(key) >= 0) return;
  SLOW.asking.push(key);
  realFetch('/api/build-quick/slow', { method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ method: 'GET', path: path, ms: Math.round(ms), status: status, timing: timing,
      screen: screenNow(), later: later }) })
    .then(function (r) { return r.ok ? r.json() : null; })
    .catch(function () { return null; })
    .then(function (/** @type {SlowSaid | null} */ got) {
      // Several chats or tasks slow the same way are one notice: the target is the shared path.
      var target = got && got.target ? got.target : 'page:' + key;
      if (SLOW.said.indexOf(target) >= 0 || SLOW.said.length >= 2) return;
      SLOW.said.push(target);
      if (!got) {
        notify('This screen was slow to load.', {
          tone: 'warning', kind: 'request_slow',
          body: 'GET ' + key + ' (' + whatFor(path) + ') took ' + (ms / 1000).toFixed(1) + ' s. Fix it starts a run to make it quick.',
          action: { label: 'Fix it', run: function () {
            quickUsed('request_slow', 'opened', key + ' ' + Math.round(ms) + ' ms');
            oneStartOpen({ brief: slowBrief(path, ms, status), space: QUICK.code, agent: 'claude' });
          } },
          for: 15000
        });
        return;
      }
      var said = got;
      var going = slowRunOn(said.title);
      notify(said.headline, {
        tone: 'warning', kind: 'request_slow',
        body: going ? said.body.split('\n')[0] + '\nAlready being fixed' + (said.every ? ' for ' + said.every : '') + ' (run ' + going + ').'
          : said.body,
        details: said.details,
        action: going ? { label: 'Open the run', run: function () { oneOpen(going); } }
          : { label: 'Fix it', run: function () {
            // Started meanwhile, here or on another device: that run, not a second one.
            var now = slowRunOn(said.title);
            if (now) { oneOpen(now); return; }
            quickUsed('request_slow', 'opened', said.target + ' ' + Math.round(ms) + ' ms');
            oneStartOpen({ brief: said.brief, space: QUICK.code, agent: 'claude' });
          } },
        for: 20000
      });
    });
}

/** The `X-Rouh-Later` a reading was asked with, or "". @param {any} input @param {any} init */
function laterOf(input, init) {
  try {
    var h = (init && init.headers) || (typeof input === 'object' && input && input.headers) || null;
    if (!h) return '';
    if (typeof h.get === 'function') return h.get('X-Rouh-Later') || '';
    if (Array.isArray(h)) {
      var row = h.find(function (kv) { return String(kv[0]).toLowerCase() === 'x-rouh-later'; });
      return row ? String(row[1]) : '';
    }
    for (var k in h) if (k.toLowerCase() === 'x-rouh-later') return String(h[k]);
  } catch (err) { /* a header we cannot read is not one */ }
  return '';
}

if (quickOn('request_slow') && !FRAMED) {
  var fetchBefore = window.fetch;
  window.fetch = function (input, init) {
    var url = '';
    var method = 'GET';
    try {
      url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
      method = String((init && init.method) || (typeof input === 'object' && 'method' in input ? input.method : 'GET')).toUpperCase();
    } catch (err) { return fetchBefore(input, init); }
    var at;
    try { at = new URL(url, location.href); } catch (err) { return fetchBefore(input, init); }
    // Only Rouh's own readings: a change may take its time on purpose.
    if (at.origin !== location.origin || method !== 'GET' || at.pathname.indexOf('/api/') !== 0
        || at.pathname.indexOf('/api/build-') === 0) return fetchBefore(input, init);
    // Nor one the page asked to wait behind the person's own work (`X-Rouh-Later: 1`, the
    // offline copy and the sidebar's rows): its time is spent waiting on purpose.
    if (laterOf(input, init) === '1') return fetchBefore(input, init);
    var started = Date.now();
    var asked = askedNow();
    var hiddenAt = document.visibilityState === 'hidden';
    var renewingAt = !!S.renewing;
    var later = laterOf(input, init);
    return fetchBefore(input, init).then(function (r) {
      var ms = Date.now() - started;
      // Not while Rouh restarts, not a tab put away, not a machine asleep, and not a failure (request_broke's).
      if (ms >= SLOW_MS && ms < 10 * 60 * 1000 && r.status < 500 && !renewingAt && !S.renewing
          && !hiddenAt && document.visibilityState !== 'hidden') {
        slowSay(at.pathname + at.search, ms, r.status, r.headers.get('Server-Timing') || '', later, asked);
      }
      return r;
    });
  };
}

/* screen_owner */

function ownerOpen() {
  sbSet(false);
  var old = $('screenOwner');
  if (old) old.remove();
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'one-dialog trouble-dialog whose-dialog'));
  dlg.id = 'screenOwner';
  dlg.setAttribute('aria-labelledby', 'screenOwnerHead');
  var form = el('form', 'trouble-form');
  form.setAttribute('method', 'dialog');
  var head = el('h2', null, 'Whose screen is this');
  head.id = 'screenOwnerHead';
  form.appendChild(head);
  var say = el('p', 'trouble-say', 'Looking up ' + screenName() + '…');
  form.appendChild(say);
  var list = el('div', 'whose-list');
  form.appendChild(list);
  var acts = el('div', 'one-actions');
  var close = el('button', 'ctl small', 'Close');
  close.setAttribute('value', 'close');
  acts.appendChild(close);
  form.appendChild(acts);
  dlg.appendChild(form);
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener('close', function () { dlg.remove(); });
  document.body.appendChild(dlg);
  dlg.showModal();
  var path = location.pathname;
  var name = screenName();
  quickUsed('screen_owner', 'opened', path);
  realFetch('/api/build-quick/owner?path=' + encodeURIComponent(path), { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error(String(r.status))); })
    .then(function (/** @type {{route: string, genes: {id: string, name: string, title: string, lab: boolean, switch: string, files: string[]}[], more: number}} */ got) {
      var genes = got.genes || [];
      var main = genes[0];
      say.textContent = main
        ? (genes.length === 1 ? 'One gene makes ' : genes.length + ' genes make ') + name + (got.route ? ' (' + got.route + ')' : '') + '.'
          + (got.more ? ' ' + got.more + ' more add to it.' : '')
        : 'No gene says it makes this screen.';
      genes.forEach(function (g) {
        var box = el('div', 'whose-gene');
        var top = el('div', 'whose-top');
        top.appendChild(el('span', 'whose-name', g.name));
        if (g.lab) top.appendChild(el('span', 'trouble-kind', 'Lab'));
        box.appendChild(top);
        if (g.title && g.title !== g.name) box.appendChild(el('p', 'whose-title', g.title));
        var files = el('ul', 'whose-files');
        files.setAttribute('aria-label', 'Its files');
        g.files.forEach(function (f) { files.appendChild(el('li', null, f)); });
        box.appendChild(files);
        box.appendChild(el('p', 'trouble-when', 'Gene ' + g.id + (g.switch ? ', switch ' + g.switch : '')));
        list.appendChild(box);
      });
      if (main && QUICK.code) {
        var go = el('button', 'ctl small primary', 'Start a run on it');
        go.type = 'button';
        go.addEventListener('click', function () {
          quickUsed('screen_owner', 'started', main.id);
          var brief = ['On ' + name + ' (' + path + '), which the gene ' + main.id + ' (' + main.name + ') makes.', '',
            'Its files:', ''].concat(main.files.map(function (f) { return '- ' + f; }))
            .concat(genes.length > 1 ? ['', 'Also on this screen: ' + genes.slice(1).map(function (g) { return g.id; }).join(', ') + '.'] : [])
            .concat(['', 'What to change: ']).join('\n');
          dlg.close();
          oneStartOpen({ brief: brief, space: QUICK.code, agent: 'claude' });
          var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
          if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
        });
        acts.appendChild(go);
      } else {
        close.classList.add('primary');
      }
    })
    .catch(function () {
      say.textContent = 'Rouh could not say whose screen this is. Try again in a moment.';
      close.classList.add('primary');
    });
}

if (quickOn('screen_owner') && !FRAMED) {
  var goOwner = $('screenOwnerBtn');
  if (goOwner) goOwner.addEventListener('click', ownerOpen);
}

/* brief_where */

var WHERE = { screen: '', line: '', out: false };

/** Where the person was, as the brief is told it. */
function whereLine() {
  return 'Where I was: ' + screenName() + ' (' + location.pathname + '), in a window '
    + window.innerWidth + ' by ' + window.innerHeight + (window.innerWidth <= 600 ? ', a phone' : '')
    + (window.matchMedia && window.matchMedia('(pointer: coarse)').matches ? ', by touch' : '') + '.';
}

function whereDraw() {
  var row = $('briefWhere');
  if (!row) return;
  var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
  var forCode = !!QUICK.code && spaceNow() === QUICK.code;
  // Fix it, Start a run on it and the like already say where; so does a brief that names the address.
  var named = !!box && box.value.indexOf(location.pathname === '/' ? 'Where I was:' : location.pathname) >= 0;
  row.hidden = !forCode || WHERE.out || named;
  var said = $('briefWhereSay');
  if (said) said.textContent = WHERE.line;
}

if (quickOn('brief_where') && QUICK.code && !FRAMED) {
  (function () {
    var box = $('oneStartBrief');
    var dlg = $('oneStartDialog');
    var form = $('oneStartForm');
    if (!box || !dlg || !form) return;
    var row = el('div', 'brief-where');
    row.setAttribute('data-creator-key', 'switch:brief_where');
    row.id = 'briefWhere';
    row.hidden = true;
    var said = el('p', 'brief-where-say');
    said.id = 'briefWhereSay';
    var out = el('button', 'ctl small', 'Leave it out');
    out.type = 'button';
    out.addEventListener('click', function () { WHERE.out = true; whereDraw(); box.focus(); });
    row.append(said, out);
    var at = box.closest('.field, label') || box;
    var check = $('briefCheck');
    var after = check && check.parentNode === at.parentNode ? check : at;
    at.parentNode.insertBefore(row, after.nextSibling);
    // Where the person was is read as the dialog opens, before it covers the screen.
    new MutationObserver(function () {
      if (!(/** @type {HTMLDialogElement} */ (dlg)).open) return;
      WHERE = { screen: location.pathname, line: whereLine(), out: false };
      whereDraw();
      window.setTimeout(whereDraw, 400);
    }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
    box.addEventListener('input', whereDraw);
    var pick = $('oneStartSpace');
    if (pick) pick.addEventListener('change', whereDraw);
    // Into the brief as it is sent, before Start a run reads it: in capture, so first.
    document.addEventListener('submit', function (e) {
      if (e.target !== form || row.hidden || !WHERE.line) return;
      var t = /** @type {HTMLTextAreaElement} */ (box);
      if (!t.value.trim() || t.value.indexOf('Where I was:') >= 0) return;
      t.value = t.value.replace(/\s+$/, '') + '\n\n' + WHERE.line;
      quickUsed('brief_where', 'started', WHERE.screen);
    }, true);
  }());
}

/* ---------- night 59: rouh/build_swift.py ---------- */

/** @type {{on: string[], code: string}} */
var SWIFT = (function () {
  try {
    var node = document.getElementById('rouhBuildSwift');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function swiftOn(name) { return SWIFT.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function swiftUsed(name, event, detail) {
  realFetch('/api/build-swift', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* asset_broke */

/** The files said this visit, and how many a screen says at most. */
var ASSET = { said: /** @type {string[]} */ ([]) };
var ASSET_MOST = 2;

/** What kind of file an element is, in words. @param {Element} node */
function assetKind(node) {
  var tag = node.tagName;
  if (tag === 'LINK') return 'the stylesheet';
  if (tag === 'SCRIPT') return 'the script';
  if (tag === 'IMG') return 'the picture';
  return 'the file';
}

/** A file of Rouh's own that did not load: said once, with Fix it. @param {Element} node @param {string} url */
function assetSay(node, url) {
  var file = url.replace(location.origin, '');
  if (ASSET.said.indexOf(file) >= 0 || ASSET.said.length >= ASSET_MOST) return;
  ASSET.said.push(file);
  var kind = assetKind(node);
  var name = file.replace(/^\/a\/[0-9a-f]+\//, 'rouh/static/');
  var brief = [
    'A file of Rouh\'s own page did not load, and the screen said so:',
    '',
    '> ' + kind.replace(/^the /, '') + ' ' + file + ' did not load (' + node.tagName.toLowerCase() + ').',
    '',
    'The screen: ' + screenNow() + ' (' + screenName() + '), at ' + new Date().toISOString() + ', in a window '
      + window.innerWidth + ' by ' + window.innerHeight + '.',
    'The browser: ' + navigator.userAgent + '.',
    '', 'Find why ' + name + ' is not served (its address, its name after a change, how static files are served), '
      + 'make it load, show it loading, and land it.'
  ].join('\n');
  notify('Part of this screen did not load.', {
    tone: 'warning', kind: 'asset_broke',
    body: 'Rouh could not load ' + kind + ' ' + name + ', so this screen may look wrong or miss something. '
      + (SWIFT.code ? 'Fix it starts a run to find out why.' : 'Tell whoever looks after this Rouh.'),
    action: SWIFT.code ? {
      label: 'Fix it',
      run: function () {
        swiftUsed('asset_broke', 'fixed', file);
        oneStartOpen({ brief: brief, space: SWIFT.code, agent: 'claude' });
      }
    } : undefined,
    for: 15000
  });
}

if (swiftOn('asset_broke') && !FRAMED) {
  // A file that does not load says so only to a listener in capture: its error does not bubble.
  window.addEventListener('error', function (e) {
    var node = e.target;
    if (!(node instanceof Element) || node === /** @type {any} */ (window)) return;
    var url = '';
    if (node instanceof HTMLLinkElement && /stylesheet/i.test(node.rel)) url = node.href;
    else if (node instanceof HTMLScriptElement) url = node.src;
    else if (node instanceof HTMLImageElement) url = node.currentSrc || node.src;
    if (!url || !ours(url) || /^data:|^blob:/.test(url)) return;
    // A picture in a card or a page is the person's or a site's; only Rouh's own files are said.
    if (node instanceof HTMLImageElement && !/\/(a|static)\//.test(new URL(url, location.href).pathname)) return;
    assetSay(node, url);
  }, true);
}

/* screen_changes */

/** @param {string} iso */
function changeDay(iso) {
  var d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) + ', ' + clock(d.getTime());
}

function changesOpen() {
  sbSet(false);
  var old = $('screenChanges');
  if (old) old.remove();
  var dlg = /** @type {HTMLDialogElement} */ (el('dialog', 'one-dialog trouble-dialog whose-dialog'));
  dlg.id = 'screenChanges';
  dlg.setAttribute('aria-labelledby', 'screenChangesHead');
  var form = el('form', 'trouble-form');
  form.setAttribute('method', 'dialog');
  var head = el('h2', null, 'When did this screen change');
  head.id = 'screenChangesHead';
  form.appendChild(head);
  var say = el('p', 'trouble-say', 'Reading the changes to ' + screenName() + '…');
  form.appendChild(say);
  var list = el('ol', 'trouble-list');
  list.hidden = true;
  form.appendChild(list);
  var acts = el('div', 'one-actions');
  var close = el('button', 'ctl small', 'Close');
  close.setAttribute('value', 'close');
  acts.appendChild(close);
  form.appendChild(acts);
  dlg.appendChild(form);
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener('close', function () { dlg.remove(); });
  document.body.appendChild(dlg);
  dlg.showModal();
  var path = location.pathname;
  var name = screenName();
  swiftUsed('screen_changes', 'opened', path);
  realFetch('/api/build-swift/changes?path=' + encodeURIComponent(path), { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error(String(r.status))); })
    .then(function (/** @type {{gene: string, name: string, files: string[], changes: {sha: string, at: string, subject: string}[], error: string}} */ got) {
      var all = got.changes || [];
      if (got.error || !all.length) {
        say.textContent = got.error || ('No change to the files of ' + name + ' is in this Rouh\'s history.');
        close.classList.add('primary');
        return;
      }
      say.textContent = 'The newest ' + (all.length === 1 ? 'change' : all.length + ' changes') + ' to the '
        + got.files.length + (got.files.length === 1 ? ' file' : ' files') + ' of ' + name
        + (got.name && got.name !== name ? ', made by ' + got.name : '') + ', newest first.';
      list.hidden = false;
      all.forEach(function (c) {
        var li = el('li', 'trouble-item');
        li.appendChild(el('span', 'trouble-kind', changeDay(c.at)));
        li.appendChild(el('span', 'trouble-what', c.subject));
        li.appendChild(el('span', 'trouble-when', 'Commit ' + c.sha));
        list.appendChild(li);
      });
      if (SWIFT.code) {
        var go = el('button', 'ctl small primary', 'Start a run on it');
        go.type = 'button';
        go.addEventListener('click', function () {
          swiftUsed('screen_changes', 'started', path + ' ' + all[0].sha);
          var brief = ['On ' + name + ' (' + path + '), which the gene ' + got.gene + ' makes. Its newest changes, newest first:', '']
            .concat(all.slice(0, 5).map(function (c) { return '- ' + c.sha + ' (' + c.at.slice(0, 10) + '): ' + c.subject; }))
            .concat(['', 'Its files: ' + got.files.join(', ') + '.', '', 'What changed for the worse, and since when: ']).join('\n');
          dlg.close();
          oneStartOpen({ brief: brief, space: SWIFT.code, agent: 'claude' });
          var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
          if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
        });
        acts.appendChild(go);
      } else {
        close.classList.add('primary');
      }
    })
    .catch(function () {
      say.textContent = 'Rouh could not read this screen\'s changes. Try again in a moment.';
      close.classList.add('primary');
    });
}

if (swiftOn('screen_changes') && !FRAMED) {
  var goChanges = $('screenChangesBtn');
  if (goChanges) goChanges.addEventListener('click', changesOpen);
}

/* brief_steps */

/** The newest screens opened and buttons pressed, oldest first, kept only in this page. @type {{at: number, say: string}[]} */
var STEPS = [];
var STEPS_KEPT = 12;
var STEPS_SAID = 8;
var STEPS_HELD = { line: '', out: false, screen: '' };

/** @param {string} say */
function stepKeep(say) {
  var last = STEPS[STEPS.length - 1];
  if (last && last.say === say) { last.at = Date.now(); return; }
  STEPS.push({ at: Date.now(), say: say });
  if (STEPS.length > STEPS_KEPT) STEPS.shift();
}

/** What a press was on, in the words on it. @param {Element} node */
function pressName(node) {
  /** @param {string | null} w */
  var tidy = function (w) { return String(w || '').replace(/\s+/g, ' ').trim(); };
  // The words on it as they are seen first, its first line, then what it says it is.
  var seen = tidy(String(/** @type {HTMLElement} */ (node).innerText || '').split('\n')[0]);
  var words = seen && seen.length <= 48 ? seen : tidy(node.getAttribute('aria-label')) || seen || tidy(node.getAttribute('title'));
  return words.length > 60 ? words.slice(0, 60).replace(/\s+\S*$/, '') + '…' : words;
}

/** The steps, as a brief is told them; "" when there are none worth saying. */
function stepsLine() {
  var before = STEPS.filter(function (s) { return Date.now() - s.at > 600; }).slice(-STEPS_SAID);
  if (before.length < 2) return '';
  return ['What I did just before:'].concat(before.map(function (s, i) { return (i + 1) + '. ' + s.say; })).join('\n');
}

function stepsDraw() {
  var row = $('briefSteps');
  if (!row) return;
  var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
  var forCode = !!SWIFT.code && spaceNow() === SWIFT.code;
  row.hidden = !forCode || STEPS_HELD.out || !STEPS_HELD.line || (!!box && box.value.indexOf('What I did just before:') >= 0);
  var said = $('briefStepsSay');
  if (said) said.textContent = STEPS_HELD.line;
}

if (swiftOn('brief_steps') && SWIFT.code && !FRAMED) {
  (function () {
    var box = $('oneStartBrief');
    var dlg = $('oneStartDialog');
    var form = $('oneStartForm');
    if (!box || !dlg || !form) return;
    var seenPath = '';
    var watchPath = function () {
      if (location.pathname === seenPath) return;
      seenPath = location.pathname;
      stepKeep('Opened ' + screenName() + ' (' + location.pathname + ')');
    };
    watchPath();
    window.addEventListener('popstate', watchPath);
    window.setInterval(watchPath, 700);
    document.addEventListener('click', function (e) {
      var t = /** @type {Element | null} */ (e.target instanceof Element ? e.target : null);
      var hit = t && t.closest('button, a, summary, [role="button"], [role="tab"], [role="menuitem"], [role="radio"], [role="switch"]');
      // A hidden button the menu presses for its link is the same press, said once.
      if (!hit || hit.closest('#oneStartDialog') || !(/** @type {HTMLElement} */ (hit)).getClientRects().length) return;
      var name = pressName(hit);
      if (name) stepKeep('Pressed ' + name);
      window.setTimeout(watchPath, 50);
    }, true);
    var row = el('div', 'brief-where brief-steps');
    row.setAttribute('data-creator-key', 'switch:brief_steps');
    row.id = 'briefSteps';
    row.hidden = true;
    var said = el('p', 'brief-where-say brief-steps-say');
    said.id = 'briefStepsSay';
    var out = el('button', 'ctl small', 'Leave it out');
    out.type = 'button';
    out.addEventListener('click', function () { STEPS_HELD.out = true; stepsDraw(); box.focus(); });
    row.append(said, out);
    var at = box.closest('.field, label') || box;
    var where = $('briefWhere');
    var check = $('briefCheck');
    var after = where && where.parentNode === at.parentNode ? where : check && check.parentNode === at.parentNode ? check : at;
    at.parentNode.insertBefore(row, after.nextSibling);
    new MutationObserver(function () {
      if (!(/** @type {HTMLDialogElement} */ (dlg)).open) return;
      STEPS_HELD = { line: stepsLine(), out: false, screen: location.pathname };
      stepsDraw();
      window.setTimeout(stepsDraw, 400);
    }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
    box.addEventListener('input', stepsDraw);
    var pick = $('oneStartSpace');
    if (pick) pick.addEventListener('change', stepsDraw);
    document.addEventListener('submit', function (e) {
      if (e.target !== form || row.hidden || !STEPS_HELD.line) return;
      var t = /** @type {HTMLTextAreaElement} */ (box);
      if (!t.value.trim() || t.value.indexOf('What I did just before:') >= 0) return;
      t.value = t.value.replace(/\s+$/, '') + '\n\n' + STEPS_HELD.line;
      swiftUsed('brief_steps', 'started', STEPS_HELD.line.split('\n').length - 1 + ' steps on ' + STEPS_HELD.screen);
    }, true);
  }());
}

/* ---------- night 60: rouh/build_keen.py ---------- */

/** @type {{on: string[], code: string}} */
var KEEN = (function () {
  try {
    var node = document.getElementById('rouhBuildKeen');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function keenOn(name) { return KEEN.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function keenUsed(name, event, detail) {
  realFetch('/api/build-keen', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A part of the screen, as a brief is told it: its kind, its words and where it is.
 * @param {Element} node */
function partSaid(node) {
  /** @param {Element} n */
  var step = function (n) {
    var s = n.tagName.toLowerCase();
    if (n.id) return s + '#' + n.id;
    var cls = Array.prototype.slice.call(n.classList, 0, 2).filter(function (c) { return !/^(on|open|active|hidden|show)$/.test(c); });
    return s + (cls.length ? '.' + cls.join('.') : '');
  };
  var path = [];
  for (var at = /** @type {Element | null} */ (node); at && at !== document.body && path.length < 4; at = at.parentElement) {
    path.unshift(step(at));
    if (at.id) break;
  }
  var words = String(/** @type {HTMLElement} */ (node).innerText || node.textContent || '').replace(/\s+/g, ' ').trim();
  if (words.length > 80) words = words.slice(0, 80).replace(/\s+\S*$/, '') + '…';
  var name = node.getAttribute('aria-label') || node.getAttribute('title') || '';
  var kind = node.getAttribute('role') || node.tagName.toLowerCase();
  var r = node.getBoundingClientRect();
  // A short label ("Save") is one of many: the part it sits in says which.
  var within = '';
  if ((words || name).length < 24) {
    for (var up = node.parentElement, i = 0; up && up !== document.body && i < 5; up = up.parentElement, i++) {
      var first = String(/** @type {HTMLElement} */ (up).innerText || '').split('\n').map(function (l) { return l.trim(); })
        .filter(Boolean)[0] || '';
      if (first && first !== words && first !== name) { within = ', in the part that starts "' + first.slice(0, 60) + '"'; break; }
    }
  }
  return kind + (words ? ' saying "' + words + '"' : name ? ' named "' + name + '"' : '') + within
    + ' (' + path.join(' > ') + '), ' + Math.round(r.width) + ' by ' + Math.round(r.height)
    + ' at ' + Math.round(r.left) + ',' + Math.round(r.top);
}

/** A brief opened in Start a run on Rouh's code, its caret at the end. @param {string} brief */
function keenStart(brief) {
  oneStartOpen({ brief: brief, space: KEEN.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

/* brief_console */

/** The newest warnings and errors written to this page's console, oldest first. @type {{at: number, level: string, said: string}[]} */
var CONSOLE = [];
var CONSOLE_KEPT = 8;
var CONSOLE_FOR = 30 * 60 * 1000;

/** @param {any[]} args */
function consoleWords(args) {
  return args.map(function (a) {
    if (a instanceof Error) return a.name + ': ' + a.message;
    if (typeof a === 'string') return a;
    try { return JSON.stringify(a); } catch (err) { return String(a); }
  }).join(' ').replace(/\s+/g, ' ').trim().slice(0, 300);
}

/** The console's lines, as a brief is told them; "" when there are none. */
function consoleLine() {
  var now = Date.now();
  var kept = CONSOLE.filter(function (c) { return now - c.at < CONSOLE_FOR; });
  if (!kept.length) return '';
  return ['What the screen\'s console said:'].concat(kept.map(function (c) {
    return '- ' + clock(c.at) + ' ' + c.level + ': ' + c.said;
  })).join('\n');
}

if (keenOn('brief_console') && KEEN.code && !FRAMED) {
  ['warn', 'error'].forEach(function (level) {
    var con = /** @type {any} */ (console);
    var was = con[level];
    con[level] = function () {
      try {
        var said = consoleWords(Array.prototype.slice.call(arguments));
        var last = CONSOLE[CONSOLE.length - 1];
        if (said && !(last && last.said === said)) {
          CONSOLE.push({ at: Date.now(), level: level === 'warn' ? 'warning' : 'error', said: said });
          if (CONSOLE.length > CONSOLE_KEPT) CONSOLE.shift();
        } else if (last && last.said === said) last.at = Date.now();
      } catch (err) { /* never in the way of the console itself */ }
      return was.apply(console, arguments);
    };
  });
  // Into the brief as it is sent, from the screen it was started on: in capture, so before Start a run reads it.
  document.addEventListener('submit', function (e) {
    var form = $('oneStartForm');
    if (!form || e.target !== form || spaceNow() !== KEEN.code) return;
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    var line = consoleLine();
    if (!box || !line || !box.value.trim() || box.value.indexOf('What the screen\'s console said:') >= 0) return;
    box.value = box.value.replace(/\s+$/, '') + '\n\n' + line;
    keenUsed('brief_console', 'started', (line.split('\n').length - 1) + ' lines on ' + location.pathname);
  }, true);
}

/* wide_screen */

var WIDE = { timer: 0, path: '' };

/** Whether a part that reaches past a box's right edge can be seen there: not hidden, not faded
 * out, and not inside a frame of its own between it and the box (a table that scrolls inside
 * itself, a card that cuts off what it holds, a row of forks that slides by itself, a terminal put
 * away under Read). Such a frame is a part in its own right, and is measured as one; what it cuts
 * off makes nothing slide. Petar, 3 December 2026: the screen said it was wider than the window
 * over parts nobody could see.
 * @param {Element} n @param {Element} box @returns {boolean} */
function wideSeen(n, box) {
  for (var at = /** @type {Element | null} */ (n); at && at !== box; at = at.parentElement) {
    var cs = getComputedStyle(at);
    if (cs.visibility === 'hidden' || cs.visibility === 'collapse') return false;
    if (parseFloat(cs.opacity) < 0.05) return false;
    if (at !== n && (cs.overflowX !== 'visible' || /paint|strict|content/.test(cs.contain))) return false;
    // A fixed layer never makes the page slide, and one parked off the edge is put away, not cut off.
    if (cs.position === 'fixed') return false;
  }
  return true;
}

/** The part inside a box that runs furthest past the box's right edge, its own box or the words in
 * it: the innermost such part, since its holders run past by the same. Only a part that can be
 * seen counts (`wideSeen`), and only one that starts inside the box: one wholly past the edge is
 * parked there (a panel slid away), and what holds it is what runs past, if anything does.
 * @param {Element} box @param {number} edge @returns {{node: Element, over: number} | null} */
function wideCulprit(box, edge) {
  /** @type {{node: Element, over: number} | null} */
  var worst = null;
  var all = box.querySelectorAll('*');
  for (var i = 0; i < all.length; i++) {
    var n = all[i];
    var r = n.getBoundingClientRect();
    if (!r.width || !r.height || r.left >= edge - 1) continue;
    var right = r.right;
    // Words that run out of their own box (a long address with nowhere to break) count from where they end.
    if (n.scrollWidth > n.clientWidth + 2 && n.clientWidth > 0 && getComputedStyle(n).overflowX === 'visible') {
      right = Math.max(right, r.left + n.scrollWidth);
    }
    if (right <= edge + 2) continue;
    if (n.closest('[hidden], [aria-hidden="true"], svg *, script, style, template') || !wideSeen(n, box)) continue;
    var over = right - edge;
    if (!worst || over >= worst.over - 1) worst = { node: n, over: Math.max(over, worst ? worst.over : 0) };
  }
  return worst;
}

/** A part of the screen that makes the page, or one of its panes, slide sideways: the part and by
 * how much, or null. A pane is a box that scrolls up and down; one made to scroll sideways only (a
 * row of tabs, a wide table's own frame) is left alone, as is a line cut short with an ellipsis in its own box.
 * @returns {{node: Element, over: number} | null} */
function wideFind() {
  var doc = document.documentElement;
  if (doc.scrollWidth > doc.clientWidth + 2) {
    var got = wideCulprit(document.body, doc.clientWidth);
    if (got) return got;
  }
  var boxes = document.body.querySelectorAll('*');
  for (var i = 0; i < boxes.length; i++) {
    var box = boxes[i];
    if (box.scrollWidth <= box.clientWidth + 2 || box.clientHeight < 120 || box.clientWidth < 200) continue;
    var cs = getComputedStyle(box);
    // A pane that scrolls up and down and also slides, or cuts off, sideways: a part is too wide for it.
    if (!/auto|scroll/.test(cs.overflowY) || !/auto|scroll|hidden|clip/.test(cs.overflowX)) continue;
    if (box.closest('dialog:not([open]), [hidden], [aria-hidden="true"], pre, code, table, .xterm, .one-term-wrap')) continue;
    var r = box.getBoundingClientRect();
    if (!r.width || r.right < 0 || r.left > window.innerWidth) continue;
    var found = wideCulprit(box, r.left + (parseFloat(cs.borderLeftWidth) || 0) + box.clientWidth);
    if (found) return found;
  }
  return null;
}

/** The part that runs past, in words a person would use: what it is, the words or name it shows,
 * and the area of the screen it is in ("the table that starts "Name Price", in the canvas").
 * @param {Element} node @returns {string} */
function widePlain(node) {
  var tag = node.tagName.toLowerCase(), role = node.getAttribute('role') || '';
  var words = String(/** @type {HTMLElement} */ (node).innerText || node.textContent || '').replace(/\s+/g, ' ').trim();
  var name = node.getAttribute('aria-label') || node.getAttribute('title') || node.getAttribute('alt') || '';
  var shown = name || words;
  if (shown.length > 50) shown = shown.slice(0, 50).replace(/\s+\S*$/, '') + '…';
  var what = tag === 'table' || role === 'table' ? 'a table'
    : tag === 'pre' || tag === 'code' ? 'a block of code'
    : tag === 'img' || tag === 'picture' || tag === 'canvas' || tag === 'svg' || tag === 'video' ? 'a picture'
    : tag === 'button' || role === 'button' ? 'the button'
    : tag === 'a' ? 'the link'
    : tag === 'input' || tag === 'textarea' || tag === 'select' ? 'a box to type in'
    : tag === 'iframe' ? 'a page shown inside it'
    : /^h[1-6]$/.test(tag) ? 'the heading'
    : shown ? 'the words' : 'an empty box';
  var said = shown && what !== 'a picture' && what !== 'a box to type in' && what !== 'an empty box'
    ? (what === 'the words' || what === 'the button' || what === 'the link' || what === 'the heading'
      ? ' "' + shown + '"' : ' that starts "' + shown + '"') : '';
  // The area it is in, by the name the screen gives it (Canvas, Conversation, a run, a dialog).
  var area = '';
  for (var up = node.parentElement; up && up !== document.body; up = up.parentElement) {
    var label = up.getAttribute('aria-label') || '';
    if (label && label.length <= 40 && (up.matches('section, article, aside, main, nav, dialog, [role]') || up.id)) {
      area = ', in ' + (/^(a|an|the)\s/i.test(label) ? label.charAt(0).toLowerCase() + label.slice(1) : 'the ' + label.toLowerCase());
      break;
    }
  }
  return what + said + area;
}

function wideLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.wide.' + path)) return; } catch (err) { /* said in this page only */ }
  var first = wideFind();
  if (!first) return;
  // Something sliding in or out is past the edge for a moment: it counts only if it is still there.
  window.setTimeout(function () { wideSay(path, first.node); }, 900);
}

/** @param {string} path @param {Element} was */
function wideSay(path, was) {
  if (location.pathname !== path) return;
  var got = wideFind();
  if (!got || !(got.node === was || got.node.contains(was) || was.contains(got.node))) return;
  try { sessionStorage.setItem('rouh.wide.' + path, '1'); } catch (err) { /* said in this page only */ }
  var part = partSaid(got.node);
  var over = Math.round(got.over);
  var brief = [
    'A screen of Rouh\'s is wider than the window, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight
      + (window.innerWidth <= 600 ? ', a phone' : '') + ', ' + widePlain(got.node) + ' runs ' + over + ' px past the right edge: ' + part + '.',
    '',
    'Make it fit the window at this width and at 390 and 1440, with nothing sliding sideways and no words cut, show it, and land it.'
  ].join('\n');
  notify('This screen is wider than the window.', {
    tone: 'warning', kind: 'wide_screen',
    body: 'On ' + screenName() + ', ' + widePlain(got.node) + ' runs ' + over + ' px past the right edge, so the screen may slide sideways or cut words off. '
      + (KEEN.code ? 'Fix it starts a run to make it fit.' : 'Tell whoever looks after this Rouh.'),
    action: KEEN.code ? {
      label: 'Fix it',
      run: function () { keenUsed('wide_screen', 'fixed', path + ' ' + over + ' px'); keenStart(brief); }
    } : undefined,
    for: 15000
  });
}

function wideSoon() {
  window.clearTimeout(WIDE.timer);
  WIDE.timer = window.setTimeout(wideLook, 1800);
}

if (keenOn('wide_screen') && !FRAMED) {
  window.addEventListener('load', wideSoon);
  window.addEventListener('resize', wideSoon);
  wideSoon();
  window.setInterval(function () {
    if (location.pathname !== WIDE.path) { WIDE.path = location.pathname; wideSoon(); }
  }, 1000);
}

/* point_at */

var POINT = { on: false, keep: false, at: /** @type {Element | null} */ (null) };

function pointEnd() {
  POINT.on = false;
  var ring = $('pointAtRing');
  if (ring) ring.remove();
  var bar = $('pointAtBar');
  if (bar) bar.remove();
  document.documentElement.classList.remove('pointing-at');
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (dlg && !dlg.open) dlg.showModal();
}

/** @param {Element} node */
function pointPick(node) {
  var line = 'The part I mean: ' + partSaid(node) + ', on ' + screenName() + ' (' + location.pathname + ').';
  pointEnd();
  var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
  if (box) {
    box.value = box.value.replace(/\s+$/, '') + (box.value.trim() ? '\n\n' : '') + line + '\n';
    box.dispatchEvent(new Event('input', { bubbles: true }));
    box.focus();
    box.setSelectionRange(box.value.length, box.value.length);
  }
  keenUsed('point_at', 'pointed', location.pathname + ' ' + node.tagName.toLowerCase());
}

/** @param {number} x @param {number} y @returns {Element | null} */
function pointUnder(x, y) {
  var n = document.elementFromPoint(x, y);
  if (!n || n.closest('#pointAtBar')) return null;
  // A part with words or a name, rather than the line inside a button's picture.
  var up = n.closest('button, a, input, select, textarea, label, summary, li, p, h1, h2, h3, h4, td, th, img, [role]');
  return up || n;
}

function pointStart() {
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (!dlg) return;
  POINT.on = true;
  POINT.keep = true;
  dlg.close();
  document.documentElement.classList.add('pointing-at');
  var ring = el('div', 'point-at-ring');
  ring.id = 'pointAtRing';
  ring.hidden = true;
  document.body.appendChild(ring);
  var bar = el('div', 'point-at-bar');
  bar.id = 'pointAtBar';
  bar.setAttribute('role', 'status');
  bar.appendChild(el('p', null, 'Press the part of the screen you mean.'));
  var stop = el('button', 'ctl small', 'Stop pointing');
  stop.type = 'button';
  stop.addEventListener('click', function (e) { e.stopPropagation(); pointEnd(); });
  bar.appendChild(stop);
  document.body.appendChild(bar);
}

if (keenOn('point_at') && KEEN.code && !FRAMED) {
  (function () {
    var box = $('oneStartBrief');
    var dlg = $('oneStartDialog');
    if (!box || !dlg) return;
    var row = el('div', 'brief-where point-at-row');
    row.setAttribute('data-creator-key', 'switch:point_at');
    row.id = 'pointAtRow';
    row.hidden = true;
    row.appendChild(el('p', 'brief-where-say', 'Is it one part of the screen? Point at it, and it is written here.'));
    var go = el('button', 'ctl small', 'Point at it');
    go.type = 'button';
    go.id = 'pointAtBtn';
    go.addEventListener('click', pointStart);
    row.appendChild(go);
    var at = box.closest('.field, label') || box;
    if (!at.parentNode) return;
    at.parentNode.insertBefore(row, at.nextSibling);
    var draw = function () { row.hidden = spaceNow() !== KEEN.code; };
    new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) { draw(); window.setTimeout(draw, 400); } })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    var pick = $('oneStartSpace');
    if (pick) pick.addEventListener('change', draw);
    // Stepping aside is not closing: what the dialog holds (its pictures, its page) stays, so the
    // dialog's own close is not told of it. In capture, at the dialog, before its own listeners.
    dlg.addEventListener('close', function (e) {
      if (!POINT.keep) return;
      POINT.keep = false;
      e.stopImmediatePropagation();
    }, true);
    document.addEventListener('pointermove', function (e) {
      if (!POINT.on) return;
      var n = pointUnder(e.clientX, e.clientY);
      var ring = $('pointAtRing');
      if (!ring) return;
      POINT.at = n;
      if (!n) { ring.hidden = true; return; }
      var r = n.getBoundingClientRect();
      ring.hidden = false;
      ring.style.left = Math.round(r.left - 3) + 'px';
      ring.style.top = Math.round(r.top - 3) + 'px';
      ring.style.width = Math.round(r.width + 6) + 'px';
      ring.style.height = Math.round(r.height + 6) + 'px';
    }, true);
    ['pointerdown', 'mousedown', 'pointerup', 'mouseup'].forEach(function (t) {
      document.addEventListener(t, function (e) {
        if (!POINT.on || e.target instanceof Element && e.target.closest('#pointAtBar')) return;
        e.preventDefault();
        e.stopPropagation();
      }, true);
    });
    document.addEventListener('click', function (e) {
      if (!POINT.on || e.target instanceof Element && e.target.closest('#pointAtBar')) return;
      e.preventDefault();
      e.stopPropagation();
      var n = pointUnder(e.clientX, e.clientY);
      if (n) pointPick(n);
    }, true);
    document.addEventListener('keydown', function (e) {
      if (POINT.on && e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); pointEnd(); }
    }, true);
  }());
}

/* select_fix */

/** @type {HTMLButtonElement | null} */
var FIX_BUTTON = null;
var FIX = { words: '', part: '' };

/** The part of Rouh's own screen a selection is in, or null where words are not the screen's. @param {Node | null} node */
function fixPartOf(node) {
  var at = node && (node.nodeType === 1 ? /** @type {Element} */ (node) : node.parentElement);
  if (!at || !at.closest) return null;
  if (at.closest('input, textarea, [contenteditable="true"], [contenteditable=""], iframe, .transcript, #transcript, '
    + 'dialog, .select-ask, .select-fix, .one-term-wrap, .xterm, pre, code')) return null;
  return at;
}

function fixHide() { if (FIX_BUTTON) FIX_BUTTON.hidden = true; }

function fixButton() {
  if (FIX_BUTTON) return FIX_BUTTON;
  var b = /** @type {HTMLButtonElement} */ (el('button', 'select-ask select-fix'));
  b.type = 'button';
  b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17v3h3l5.3-5.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z"/></svg>';
  b.appendChild(el('span', null, 'Fix this'));
  b.hidden = true;
  b.addEventListener('mousedown', function (e) { e.preventDefault(); });
  b.addEventListener('click', fixIt);
  document.body.appendChild(b);
  FIX_BUTTON = b;
  return b;
}

function fixLook() {
  var sel = window.getSelection();
  var words = sel && !sel.isCollapsed ? String(sel.toString()).replace(/\s+/g, ' ').trim() : '';
  var at = words && sel ? fixPartOf(sel.anchorNode) : null;
  if (!words || !at || !sel || !fixPartOf(sel.focusNode) || words.length < 2 || words.length > 400 || !/\p{L}/u.test(words)) { fixHide(); return; }
  var rect = sel.getRangeAt(0).getBoundingClientRect();
  if (!rect.width && !rect.height) { fixHide(); return; }
  FIX.words = words.length > 240 ? words.slice(0, 240).replace(/\s+\S*$/, '') + '…' : words;
  var holder = at.closest('button, a, li, p, h1, h2, h3, h4, td, th, label, section, article') || at;
  FIX.part = partSaid(holder);
  var b = fixButton();
  b.hidden = false;
  var w = b.offsetWidth, h = b.offsetHeight;
  var left = rect.left + rect.width / 2 - w / 2;
  // Beside Ask Rouh what this means, when that is offered for the same words.
  var ask = /** @type {HTMLElement | null} */ (document.querySelector('.select-ask:not(.select-fix):not([hidden])'));
  if (ask) left = ask.getBoundingClientRect().right + 8;
  left = Math.max(8, Math.min(left, window.innerWidth - w - 8));
  var top = rect.bottom + 8 + h > window.innerHeight - 8 ? rect.top - h - 8 : rect.bottom + 8;
  b.style.left = Math.round(left) + 'px';
  b.style.top = Math.round(Math.max(8, top)) + 'px';
}

function fixIt() {
  var words = FIX.words, part = FIX.part;
  fixHide();
  if (!words) return;
  try { (window.getSelection() || { removeAllRanges: function () {} }).removeAllRanges(); } catch (err) { /* nothing selected */ }
  keenUsed('select_fix', 'started', location.pathname + ': ' + words.slice(0, 60));
  keenStart(['On ' + screenName() + ' (' + location.pathname + '), these words:', '', '> ' + words, '',
    'They are in ' + part + '.', '', 'What is wrong with them: '].join('\n'));
}

if (keenOn('select_fix') && KEEN.code && !FRAMED) {
  var FIX_TIMER = 0;
  document.addEventListener('selectionchange', function () {
    window.clearTimeout(FIX_TIMER);
    FIX_TIMER = window.setTimeout(fixLook, 300);
  });
  window.addEventListener('scroll', fixHide, true);
  window.addEventListener('resize', fixHide);
}

/* ---------- night 61: rouh/build_brisk.py ---------- */

/** @type {{on: string[], code: string}} */
var BRISK = (function () {
  try {
    var node = document.getElementById('rouhBuildBrisk');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function briskOn(name) { return BRISK.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function briskUsed(name, event, detail) {
  realFetch('/api/build-brisk', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A brief opened in Start a run on Rouh's code, its caret at the end. @param {string} brief */
function briskStart(brief) {
  oneStartOpen({ brief: brief, space: BRISK.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

/** Words added to Start a run's brief, as if typed. @param {string} words */
function briskAdd(words) {
  var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
  if (!box) return;
  box.value = box.value.replace(/\s+$/, '') + (box.value.trim() ? '\n\n' : '') + words + '\n';
  box.dispatchEvent(new Event('input', { bubbles: true }));
  box.focus();
  box.setSelectionRange(box.value.length, box.value.length);
}

/** A row of Start a run's dialog, under the brief, shown only while the run is on Rouh's code.
 * @param {string} id @param {string} [sw] its gene's switch, for its purple mark @returns {HTMLElement | null} */
function briskRow(id, sw) {
  var box = $('oneStartBrief');
  var dlg = $('oneStartDialog');
  if (!box || !dlg) return null;
  var row = el('div', 'brief-where brisk-row');
  row.id = id;
  // Every one of these is a Creator-only gene's: purple on the Creator Rouh (`rouh/creator_marks.py`).
  if (sw) row.setAttribute('data-creator-key', 'switch:' + sw);
  row.hidden = true;
  var at = box.closest('.field, label') || box;
  if (!at.parentNode) return null;
  var after = $('pointAtRow') && $('pointAtRow').parentNode === at.parentNode ? $('pointAtRow') : at;
  at.parentNode.insertBefore(row, /** @type {Element} */ (after).nextSibling);
  var draw = function () { row.hidden = spaceNow() !== BRISK.code; };
  new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) { draw(); window.setTimeout(draw, 400); } })
    .observe(dlg, { attributes: true, attributeFilter: ['open'] });
  var pick = $('oneStartSpace');
  if (pick) pick.addEventListener('change', draw);
  return row;
}

/* brief_notices */

/** The notices this page showed, oldest first. @type {{at: number, tone: string, said: string}[]} */
var SAID_HERE = [];
var SAID_KEPT = 6;
var SAID_FOR = 30 * 60 * 1000;

/** The notices, as a brief is told them; "" when there are none. */
function saidLine() {
  var now = Date.now();
  var kept = SAID_HERE.filter(function (c) { return now - c.at < SAID_FOR; });
  if (!kept.length) return '';
  return ['What the screen told you:'].concat(kept.map(function (c) {
    return '- ' + clock(c.at) + ' ' + c.tone + ': ' + c.said;
  })).join('\n');
}

if (briskOn('brief_notices') && BRISK.code && !FRAMED) {
  ON_SAID.hear = function (title, body, tone) {
    var said = (String(title || '') + (body ? ' ' + String(body) : '')).replace(/\s+/g, ' ').trim().slice(0, 300);
    if (!said) return;
    var last = SAID_HERE[SAID_HERE.length - 1];
    if (last && last.said === said) { last.at = Date.now(); return; }
    SAID_HERE.push({ at: Date.now(), tone: tone === 'error' ? 'error' : tone === 'warning' ? 'warning' : 'notice', said: said });
    if (SAID_HERE.length > SAID_KEPT) SAID_HERE.shift();
  };
  // Into the brief as it is sent, from the screen it was started on: in capture, so before Start a run reads it.
  document.addEventListener('submit', function (e) {
    var form = $('oneStartForm');
    if (!form || e.target !== form || spaceNow() !== BRISK.code) return;
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    var line = saidLine();
    if (!box || !line || !box.value.trim() || box.value.indexOf('What the screen told you:') >= 0) return;
    box.value = box.value.replace(/\s+$/, '') + '\n\n' + line;
    briskUsed('brief_notices', 'started', (line.split('\n').length - 1) + ' notices on ' + location.pathname);
  }, true);
}

/* faint_text, and screen_check's words */

/** @param {string} c @returns {number[] | null} red, green, blue and alpha */
function rgbaOf(c) {
  var m = /rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)/.exec(String(c || ''));
  if (!m) return null;
  var a = m[4] === undefined ? 1 : m[4].slice(-1) === '%' ? parseFloat(m[4]) / 100 : parseFloat(m[4]);
  return [+m[1], +m[2], +m[3], a];
}

/** @param {number[]} top @param {number[]} under */
function blend(top, under) {
  var a = top[3];
  return [top[0] * a + under[0] * (1 - a), top[1] * a + under[1] * (1 - a), top[2] * a + under[2] * (1 - a), 1];
}

/** @param {number[]} c */
function lum(c) {
  var f = function (/** @type {number} */ v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]);
}

/** The colour behind a part, as solid, or null where a picture or a gradient is behind it. @param {Element} n */
function colourBehind(n) {
  /** @type {number[][]} */
  var layers = [];
  for (var at = /** @type {Element | null} */ (n); at; at = at.parentElement) {
    var cs = getComputedStyle(at);
    if (cs.backgroundImage && cs.backgroundImage !== 'none') return null;
    var bg = rgbaOf(cs.backgroundColor);
    if (bg && bg[3] > 0) { layers.push(bg); if (bg[3] >= 1) break; }
  }
  var base = [255, 255, 255, 1];
  if (!layers.length || layers[layers.length - 1][3] < 1) {
    var root = rgbaOf(getComputedStyle(document.documentElement).backgroundColor);
    if (root && root[3] >= 1) base = root;
  }
  for (var i = layers.length - 1; i >= 0; i--) base = blend(layers[i], base);
  return base;
}

/** @param {number[]} c */
function hexOf(c) {
  return '#' + c.slice(0, 3).map(function (v) { return ('0' + Math.round(v).toString(16)).slice(-2); }).join('');
}

/** Words on the screen too faint against what is behind them, faintest first: at most `most`.
 * @param {number} most @param {Element | null} [skip] @returns {{node: Element, ratio: number, fg: string, bg: string}[]} */
function faintFind(most, skip) {
  /** @type {{node: Element, ratio: number, fg: string, bg: string}[]} */
  var got = [];
  var seen = new Set();
  var walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (var t = walk.nextNode(); t && seen.size < 1500; t = walk.nextNode()) {
    if (!/\p{L}{2}/u.test(String(t.nodeValue || ''))) continue;
    var n = t.parentElement;
    if (!n || seen.has(n)) continue;
    seen.add(n);
    if (skip && skip.contains(n)) continue;
    if (n.closest('[hidden], [aria-hidden="true"], dialog:not([open]), script, style, noscript, option, svg, :disabled, '
      + '[aria-disabled="true"], .composer-tip, .notice, #pointAtBar, .xterm, .one-term-wrap, iframe')) continue;
    var r = n.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || r.bottom < 0 || r.top > window.innerHeight || r.right < 0 || r.left > window.innerWidth) continue;
    var cs = getComputedStyle(n);
    if (cs.visibility !== 'visible' || parseFloat(cs.fontSize) < 6) continue;
    var fg = rgbaOf(cs.color);
    if (!fg) continue;
    var op = 1;
    for (var up = /** @type {Element | null} */ (n); up; up = up.parentElement) op *= parseFloat(getComputedStyle(up).opacity) || 0;
    if (op < 0.05) continue;
    var bg = colourBehind(n);
    if (!bg) continue;
    var shown = blend([fg[0], fg[1], fg[2], fg[3] * op], bg);
    var a = lum(shown), b = lum(bg);
    var ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    if (ratio < 3) got.push({ node: n, ratio: ratio, fg: hexOf(shown), bg: hexOf(bg) });
  }
  got.sort(function (x, y) { return x.ratio - y.ratio; });
  return got.slice(0, most);
}

var FAINT = { timer: 0, path: '' };

function faintLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.faint.' + path)) return; } catch (err) { /* said in this page only */ }
  var dlg = document.querySelector('dialog[open]');
  if (dlg) return;
  var got = faintFind(1)[0];
  if (!got) return;
  try { sessionStorage.setItem('rouh.faint.' + path, '1'); } catch (err) { /* said in this page only */ }
  var ratio = Math.round(got.ratio * 10) / 10;
  var part = partSaid(got.node);
  var theme = themeNow();
  var words = String(/** @type {HTMLElement} */ (got.node).innerText || got.node.textContent || '').replace(/\s+/g, ' ').trim();
  if (words.length > 60) words = words.slice(0, 60).replace(/\s+\S*$/, '') + '…';
  var brief = [
    'Words on a screen of Rouh\'s are too faint to read, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in the ' + theme + ' theme, '
      + part + ' is ' + got.fg + ' on ' + got.bg + ', ' + ratio + ' to 1, where words need 4.5 to 1 (3 to 1 when large).',
    '',
    'Make them readable in both themes with the screen\'s own colour tokens, show it at 390 and 1440, and land it.'
  ].join('\n');
  notify('Some words here are too faint to read.', {
    tone: 'warning', kind: 'faint_text',
    body: 'On ' + screenName() + ', "' + words + '" is ' + got.fg + ' on ' + got.bg + ', ' + ratio + ' to 1 where words need 4.5. '
      + (BRISK.code ? 'Fix it starts a run to make them readable.' : 'Tell whoever looks after this Rouh.'),
    action: BRISK.code ? {
      label: 'Fix it',
      run: function () { briskUsed('faint_text', 'fixed', path + ' ' + ratio); briskStart(brief); }
    } : undefined,
    for: 15000
  });
}

function faintSoon() {
  window.clearTimeout(FAINT.timer);
  FAINT.timer = window.setTimeout(faintLook, 2500);
}

if (briskOn('faint_text') && !FRAMED) {
  window.addEventListener('load', faintSoon);
  faintSoon();
  window.setInterval(function () {
    if (location.pathname !== FAINT.path) { FAINT.path = location.pathname; faintSoon(); }
  }, 1000);
}

/* screen_check */

/** A part's name, as a screen reader says it. @param {Element} n */
function nameOf(n) {
  var label = n.getAttribute('aria-label') || n.getAttribute('title') || '';
  if (label.trim()) return label.trim();
  var by = n.getAttribute('aria-labelledby');
  if (by) {
    var said = by.split(/\s+/).map(function (id) { var o = document.getElementById(id); return o ? o.textContent || '' : ''; }).join(' ').trim();
    if (said) return said;
  }
  var words = String(/** @type {HTMLElement} */ (n).innerText || '').trim();
  if (words) return words;
  var img = n.querySelector('img[alt]:not([alt=""]), svg title');
  return img ? (img.getAttribute('alt') || img.textContent || '').trim() : '';
}

/** @param {Element} n */
function shownNow(n) {
  if (n.closest('[hidden], [aria-hidden="true"], dialog:not([open]), template, .brisk-check')) return false;
  var r = n.getBoundingClientRect();
  if (!r.width || !r.height) return false;
  var cs = getComputedStyle(n);
  return cs.visibility === 'visible' && cs.display !== 'none';
}

/** What the screen behind Start a run breaks of Rouh's design rules: a line for each, at most 12. */
function checkScreen() {
  var dlg = $('oneStartDialog');
  /** The same rule broken by the same kind of part (a button on every message) is one line, counted.
   * @type {{line: string, what: string, same: string, more: number}[]} */
  var rows = [];
  /** @param {string} what @param {Element} n */
  var add = function (what, n) {
    var same = what + '|' + n.tagName + '|' + (n.getAttribute('aria-label') || n.getAttribute('title')
      || String(/** @type {HTMLElement} */ (n).innerText || '').trim().slice(0, 40));
    for (var i = 0; i < rows.length; i++) if (rows[i].same === same) { rows[i].more += 1; return; }
    if (rows.length < 12) rows.push({ line: partSaid(n), what: what, same: same, more: 0 });
  };
  /** @param {string} sel */
  var all = function (sel) {
    return Array.prototype.slice.call(document.querySelectorAll(sel)).filter(function (/** @type {Element} */ n) {
      return !(dlg && dlg.contains(n)) && shownNow(n);
    });
  };
  all('button, a[href], [role="button"], [role="link"], [role="tab"], [role="menuitem"]').forEach(function (n) {
    if (!nameOf(n)) add('A button or link with no name', n);
  });
  all('input:not([type="hidden"]):not([type="submit"]):not([type="button"]):not([type="reset"]), select, textarea').forEach(function (n) {
    var id = n.id;
    var labelled = n.getAttribute('aria-label') || n.getAttribute('aria-labelledby') || n.getAttribute('title')
      || n.closest('label') || (id && document.querySelector('label[for="' + (window.CSS && CSS.escape ? CSS.escape(id) : id) + '"]'));
    if (!labelled) add('A box with no label' + (n.getAttribute('placeholder') ? ' (only a placeholder, which goes as it is typed in)' : ''), n);
  });
  all('img:not([alt])').forEach(function (n) { add('A picture with no words for who cannot see it', n); });
  var phone = window.innerWidth <= 600;
  if (phone) {
    all('button, [role="button"], input[type="checkbox"], input[type="radio"], select, summary').forEach(function (n) {
      var r = n.getBoundingClientRect();
      if (r.width < 44 - 0.5 || r.height < 44 - 0.5) add('Smaller than 44 by 44 px to press on a phone', n);
    });
  }
  faintFind(3, dlg).forEach(function (f) {
    if (rows.length < 12) rows.push({ line: partSaid(f.node), what: 'Words too faint, ' + f.fg + ' on ' + f.bg + ', ' + (Math.round(f.ratio * 10) / 10) + ' to 1', same: '', more: 0 });
  });
  var found = rows.map(function (r) {
    return r.what + (r.more ? ', ' + (r.more + 1) + ' like this one' : '') + ': ' + r.line;
  });
  return { found: found, phone: phone };
}

if (briskOn('screen_check') && BRISK.code && !FRAMED) {
  (function () {
    var row = briskRow('screenCheckRow', 'screen_check');
    if (!row) return;
    row.appendChild(el('p', 'brief-where-say', 'Check the screen behind against Rouh\'s design rules, and put what is wrong in the brief.'));
    var go = el('button', 'ctl small', 'Check this screen');
    go.type = 'button';
    go.id = 'screenCheckBtn';
    row.appendChild(go);
    var out = el('div', 'brisk-check');
    out.id = 'screenCheckOut';
    out.setAttribute('role', 'status');
    out.hidden = true;
    row.appendChild(out);
    var dlg = $('oneStartDialog');
    if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    go.addEventListener('click', function () {
      var got = checkScreen();
      out.textContent = '';
      out.hidden = false;
      var where = screenName() + ' (' + location.pathname + ')';
      briskUsed('screen_check', 'checked', location.pathname + ' ' + got.found.length + ' found');
      if (!got.found.length) {
        out.appendChild(el('p', 'brisk-check-say', 'Nothing on ' + where + ' breaks the rules it checks.'
          + (got.phone ? '' : ' Targets of 44 px are checked at a phone\'s width.')));
        return;
      }
      out.appendChild(el('p', 'brisk-check-say', got.found.length + (got.found.length === 12 ? ' or more' : '')
        + ' things on ' + where + ' break Rouh\'s design rules' + (got.phone ? '' : ' (targets of 44 px are checked at a phone\'s width)') + ':'));
      var ul = el('ul', 'brisk-check-list');
      // On the screen, without the part's place in the page's code, which is for the run.
      got.found.forEach(function (f) { ul.appendChild(el('li', null, f.replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+$/, ''))); });
      out.appendChild(ul);
      var put = el('button', 'ctl small', 'Put it in the brief');
      put.type = 'button';
      put.addEventListener('click', function () {
        briskAdd(['What Check this screen found on ' + where + ', in a window ' + window.innerWidth + ' by ' + window.innerHeight + ':']
          .concat(got.found.map(function (f) { return '- ' + f; })).join('\n')
          + '\n\nMake each of them meet the rule, at 390 and 1440, in both themes, and land it.');
        out.hidden = true;
      });
      out.appendChild(put);
    });
  }());
}

/* alt_fix */

if (briskOn('alt_fix') && BRISK.code && !FRAMED) {
  (function () {
    var row = briskRow('altFixRow', 'alt_fix');
    if (row && window.matchMedia && window.matchMedia('(hover: hover)').matches) {
      row.classList.add('brisk-tip');
      row.appendChild(el('p', 'brief-where-say', 'Next time: hold ' + (/Mac/.test(navigator.platform) ? 'Option' : 'Alt')
        + ' and press any part of a screen, and a run starts here with that part written in.'));
    } else if (row) row.remove();
    /** @param {Event} e */
    var ours = function (e) {
      var m = /** @type {MouseEvent} */ (e);
      if (!m.altKey || m.button !== 0 || POINT.on) return null;
      var t = e.target instanceof Element ? e.target : null;
      if (!t || t.closest('dialog[open], input, textarea, select, [contenteditable="true"], .xterm, .one-term-wrap, iframe')) return null;
      return t;
    };
    ['pointerdown', 'mousedown', 'pointerup', 'mouseup'].forEach(function (type) {
      document.addEventListener(type, function (e) { if (ours(e)) { e.preventDefault(); e.stopPropagation(); } }, true);
    });
    document.addEventListener('click', function (e) {
      if (!ours(e)) return;
      e.preventDefault();
      e.stopPropagation();
      var n = pointUnder(e.clientX, e.clientY);
      if (!n) return;
      briskUsed('alt_fix', 'pressed', location.pathname + ' ' + n.tagName.toLowerCase());
      briskStart(['On ' + screenName() + ' (' + location.pathname + '), this part: ' + partSaid(n) + '.', '', 'What is wrong with it: '].join('\n'));
    }, true);
  }());
}

/* ---------- night 62: rouh/build_nimble.py ---------- */

/** @type {{on: string[], code: string}} */
var NIMBLE = (function () {
  try {
    var node = document.getElementById('rouhBuildNimble');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function nimbleOn(name) { return NIMBLE.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function nimbleUsed(name, event, detail) {
  realFetch('/api/build-nimble', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A brief opened in Start a run on Rouh's code. @param {string} brief */
function nimbleStart(brief) {
  oneStartOpen({ brief: brief, space: NIMBLE.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

/* cut_words */

/** Where words are never looked at for being cut. */
var CUT_SKIP = '[hidden], [aria-hidden="true"], dialog:not([open]), script, style, noscript, option, svg, textarea, input, select, '
  + '.notice, #pointAtBar, .xterm, .one-term-wrap, iframe, .sr-only, .visually-hidden, [contenteditable="true"], '
  // Folded on purpose, with a press to open it (night 68: fold_answers).
  + '.cosy-ans-shut';

/** The first words on the screen cut off by the box they are in, with no "…" to say so, or null.
 * @param {Element | null} [skip] @returns {{node: Element, box: Element, words: string, side: string} | null} */
function cutFind(skip) {
  var seen = new Set();
  var walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (var t = walk.nextNode(); t && seen.size < 1500; t = walk.nextNode()) {
    var text = String(t.nodeValue || '');
    if (!/\p{L}{2}/u.test(text)) continue;
    var n = t.parentElement;
    if (!n || (skip && skip.contains(n)) || n.closest(CUT_SKIP)) continue;
    var range = document.createRange();
    range.selectNodeContents(t);
    var tr = range.getBoundingClientRect();
    if (tr.width < 2 || tr.height < 2 || tr.bottom < 0 || tr.top > window.innerHeight || tr.right < 0 || tr.left > window.innerWidth) continue;
    // The nearest box, at most four up, that hides what spills out of it.
    var box = /** @type {Element | null} */ (n);
    for (var up = 0; box && up < 4; up++, box = box.parentElement) {
      if (seen.has(box)) { box = null; break; }
      var cs = getComputedStyle(box);
      var hideX = cs.overflowX === 'hidden' || cs.overflowX === 'clip';
      var hideY = cs.overflowY === 'hidden' || cs.overflowY === 'clip';
      if (!hideX && !hideY) continue;
      seen.add(box);
      var br = box.getBoundingClientRect();
      if (br.width < 8 || br.height < 8) break;
      if (cs.textOverflow === 'ellipsis' || (cs.webkitLineClamp && cs.webkitLineClamp !== 'none')) break;
      var side = hideX && box.scrollWidth > box.clientWidth + 2 && tr.right > br.right + 2 ? 'right'
        : hideY && box.scrollHeight > box.clientHeight + 2 && tr.bottom > br.bottom + 2 ? 'bottom' : '';
      if (side) {
        var words = text.replace(/\s+/g, ' ').trim();
        return { node: n, box: box, words: words.length > 60 ? words.slice(0, 60).replace(/\s+\S*$/, '') + '…' : words, side: side };
      }
      break;
    }
  }
  return null;
}

var CUT = { timer: 0, path: '' };

function cutLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.cut.' + path)) return; } catch (err) { /* said in this page only */ }
  if (document.querySelector('dialog[open]')) return;
  var got = cutFind();
  if (!got) return;
  try { sessionStorage.setItem('rouh.cut.' + path, '1'); } catch (err) { /* said in this page only */ }
  var box = got.box.getBoundingClientRect();
  var brief = [
    'Words on a screen of Rouh\'s are cut off, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight + ', "'
      + got.words + '" in ' + partSaid(got.node) + ' runs past the ' + got.side + ' edge of '
      + (got.box === got.node ? 'its own box' : partSaid(got.box)) + ' (' + Math.round(box.width) + ' by ' + Math.round(box.height)
      + ' px), which hides what does not fit, with no "…" to say so.',
    '',
    'Make the words fit, wrap, or end in "…" with the whole of them in a title, at 390 and 1440, and land it.'
  ].join('\n');
  notify('Some words here are cut off.', {
    tone: 'warning', kind: 'cut_words',
    body: 'On ' + screenName() + ', "' + got.words + '" does not fit its box and is cut. '
      + (NIMBLE.code ? 'Fix it starts a run to make it fit.' : 'Tell whoever looks after this Rouh.'),
    action: NIMBLE.code ? {
      label: 'Fix it',
      run: function () { nimbleUsed('cut_words', 'fixed', path + ' ' + got.words.slice(0, 40)); nimbleStart(brief); }
    } : undefined,
    for: 15000
  });
}

function cutSoon() {
  window.clearTimeout(CUT.timer);
  CUT.timer = window.setTimeout(cutLook, 3000);
}

if (nimbleOn('cut_words') && !FRAMED) {
  window.addEventListener('load', cutSoon);
  cutSoon();
  window.setInterval(function () {
    if (location.pathname !== CUT.path) { CUT.path = location.pathname; cutSoon(); }
  }, 1000);
}

/* press_check */

/** The buttons and links of the screen behind Start a run that another part lies over, so a press
 * never reaches them: a line for each kind, at most 10. */
function pressCovered() {
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  // A modal dialog makes everything under it out of reach, so it steps aside while the screen is
  // looked at, in the same moment, and its own close is not told of it (PRESS_ASIDE).
  if (dlg && dlg.open) {
    PRESS_ASIDE.on = true;
    dlg.close();
    try { return pressLook(null); } finally {
      dlg.showModal();
      var back = $('pressCheckBtn');
      if (back) back.focus();
    }
  }
  return pressLook(dlg);
}

var PRESS_ASIDE = { on: false };

/** Whether a point of a part is inside every box around it that hides what spills out: a part
 * scrolled out of its list is out of sight, not covered. @param {Element} n @param {number} x @param {number} y */
function inClips(n, x, y) {
  for (var up = n.parentElement; up && up !== document.body; up = up.parentElement) {
    var cs = getComputedStyle(up);
    if (cs.overflowX === 'visible' && cs.overflowY === 'visible') continue;
    var r = up.getBoundingClientRect();
    if (x < r.left || x > r.right || y < r.top || y > r.bottom) return false;
  }
  return true;
}

/** @param {Element | null} dlg */
function pressLook(dlg) {
  /** @type {{line: string, same: string, more: number}[]} */
  var rows = [];
  var all = document.querySelectorAll('button, a[href], [role="button"], [role="link"], [role="tab"], summary, input[type="checkbox"], input[type="radio"], select');
  for (var i = 0; i < all.length; i++) {
    var n = all[i];
    if ((dlg && dlg.contains(n)) || !shownNow(n) || n.closest(':disabled, [aria-disabled="true"], #pointAtBar, .notice')) continue;
    var r = n.getBoundingClientRect();
    var x = r.left + r.width / 2, y = r.top + r.height / 2;
    if (x < 1 || y < 1 || x > window.innerWidth - 1 || y > window.innerHeight - 1) continue;
    if (getComputedStyle(n).pointerEvents === 'none' || !inClips(n, x, y)) continue;
    var under = document.elementsFromPoint(x, y).filter(function (o) { return !(dlg && (o === dlg || dlg.contains(o))); });
    var top = under[0];
    // Nothing over it, or what is on top is the part itself, something inside it, or what holds it.
    if (!top || top === n || n.contains(top) || top.contains(n)) continue;
    var same = n.tagName + '|' + (n.getAttribute('aria-label') || String(/** @type {HTMLElement} */ (n).innerText || '').trim().slice(0, 40)) + '|' + top.tagName + top.className;
    var had = rows.filter(function (row) { return row.same === same; })[0];
    if (had) { had.more += 1; continue; }
    if (rows.length < 10) rows.push({ line: partSaid(n) + ', under ' + partSaid(top), same: same, more: 0 });
  }
  return rows.map(function (row) { return row.line + (row.more ? ', and ' + row.more + ' more like it' : ''); });
}

if (nimbleOn('press_check') && NIMBLE.code && !FRAMED) {
  (function () {
    var row = briskRow('pressCheckRow', 'press_check');
    if (!row) return;
    row.appendChild(el('p', 'brief-where-say', 'Find the buttons and links on the screen behind that another part covers, so a press never reaches them.'));
    var go = el('button', 'ctl small', 'What cannot be pressed here');
    go.type = 'button';
    go.id = 'pressCheckBtn';
    row.appendChild(go);
    var out = el('div', 'brisk-check');
    out.id = 'pressCheckOut';
    out.setAttribute('role', 'status');
    out.hidden = true;
    row.appendChild(out);
    var dlg = $('oneStartDialog');
    if (dlg) {
      new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
        .observe(dlg, { attributes: true, attributeFilter: ['open'] });
      // Stepping aside to look is not closing: in capture, before the dialog's own listeners.
      dlg.addEventListener('close', function (e) {
        if (!PRESS_ASIDE.on) return;
        PRESS_ASIDE.on = false;
        e.stopImmediatePropagation();
      }, true);
    }
    go.addEventListener('click', function () {
      var found = pressCovered();
      var where = screenName() + ' (' + location.pathname + ')';
      out.textContent = '';
      out.hidden = false;
      nimbleUsed('press_check', 'checked', location.pathname + ' ' + found.length + ' covered');
      if (!found.length) {
        out.appendChild(el('p', 'brisk-check-say', 'Every button and link in view on ' + where + ' can be pressed: nothing lies over one.'));
        return;
      }
      out.appendChild(el('p', 'brisk-check-say', found.length + (found.length === 10 ? ' or more' : '') + ' things on ' + where
        + ' cannot be pressed, because another part lies over them:'));
      var ul = el('ul', 'brisk-check-list');
      found.forEach(function (f) { ul.appendChild(el('li', null, f.replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+/g, ''))); });
      out.appendChild(ul);
      var put = el('button', 'ctl small', 'Put it in the brief');
      put.type = 'button';
      put.addEventListener('click', function () {
        briskAdd(['What cannot be pressed on ' + where + ', in a window ' + window.innerWidth + ' by ' + window.innerHeight
          + ' (the part named after "under" lies over it at its middle):'].concat(found.map(function (f) { return '- ' + f; })).join('\n')
          + '\n\nMake each of them reachable, at 390 and 1440, and land it.');
        out.hidden = true;
      });
      out.appendChild(put);
    });
  }());
}

/* touch_fix */

if (nimbleOn('touch_fix') && NIMBLE.code && !FRAMED) {
  (function () {
    var row = briskRow('touchFixRow', 'touch_fix');
    if (row && window.matchMedia && window.matchMedia('(pointer: coarse)').matches) {
      row.classList.add('brisk-tip');
      row.appendChild(el('p', 'brief-where-say', 'Next time: hold two fingers still on any part of a screen for a moment, and a run starts here with that part written in.'));
    } else if (row) row.remove();
    var held = { timer: 0, x: 0, y: 0 };
    var stop = function () { window.clearTimeout(held.timer); held.timer = 0; };
    /** @param {TouchList} ts */
    var mid = function (ts) { return { x: (ts[0].clientX + ts[1].clientX) / 2, y: (ts[0].clientY + ts[1].clientY) / 2 }; };
    document.addEventListener('touchstart', function (e) {
      stop();
      if (e.touches.length !== 2 || POINT.on || document.querySelector('dialog[open]')) return;
      var t = e.target instanceof Element ? e.target : null;
      if (t && t.closest('input, textarea, select, [contenteditable="true"], .xterm, .one-term-wrap, iframe')) return;
      var m = mid(e.touches);
      held.x = m.x; held.y = m.y;
      held.timer = window.setTimeout(function () {
        held.timer = 0;
        var n = pointUnder(held.x, held.y);
        if (!n) return;
        nimbleUsed('touch_fix', 'pressed', location.pathname + ' ' + n.tagName.toLowerCase());
        nimbleStart(['On ' + screenName() + ' (' + location.pathname + '), this part: ' + partSaid(n) + '.', '', 'What is wrong with it: '].join('\n'));
      }, 550);
    }, { passive: true, capture: true });
    document.addEventListener('touchmove', function (e) {
      if (!held.timer) return;
      if (e.touches.length !== 2) { stop(); return; }
      var m = mid(e.touches);
      if (Math.abs(m.x - held.x) > 12 || Math.abs(m.y - held.y) > 12) stop();
    }, { passive: true, capture: true });
    document.addEventListener('touchend', stop, { passive: true, capture: true });
    document.addEventListener('touchcancel', stop, { passive: true, capture: true });
  }());
}


export { troubleOpen };

/* ---------- night 63: rouh/build_deft.py ---------- */

/** @type {{on: string[], code: string}} */
var DEFT = (function () {
  try {
    var node = document.getElementById('rouhBuildDeft');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function deftOn(name) { return DEFT.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function deftUsed(name, event, detail) {
  realFetch('/api/build-deft', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A brief opened in Start a run on Rouh's code, its caret at the end. @param {string} brief */
function deftStart(brief) {
  oneStartOpen({ brief: brief, space: DEFT.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

/* brief_view */

/** Where the words of what is in view are never read from. */
var VIEW_SKIP = '[hidden], [aria-hidden="true"], dialog, script, style, noscript, template, .notice, #pointAtBar, .deft-bar, '
  + '.deft-mark, .xterm, .one-term-wrap, iframe, .sr-only, .visually-hidden';

/** The headings and first words of what is on the screen now, as a brief is told them; "" when nothing. */
function viewLine() {
  /** @type {string[]} */
  var lines = [];
  /** @type {Set<string>} */
  var seen = new Set();
  // On a screen beside the chat, the screen is what was looked at; the chat only on its own address.
  var chatScreen = location.pathname === '/' || /^\/chat(\/|$)/.test(location.pathname);
  var all = document.querySelectorAll('h1, h2, h3, h4, p, li, tr, dt, dd, blockquote, figcaption, label, a[href], .turn-body');
  for (var i = 0; i < all.length && lines.length < 10; i++) {
    var n = /** @type {HTMLElement} */ (all[i]);
    if (n.closest(VIEW_SKIP)) continue;
    if (!chatScreen && n.closest('#chatCol')) continue;
    // The smallest part that says it: a paragraph rather than the answer that holds it.
    if (n.classList.contains('turn-body') && n.querySelector('p, li, h1, h2, h3, h4, td')) continue;
    if (/^(P|DD|DT|LABEL|A)$/.test(n.tagName) && n.parentElement && n.parentElement.closest('li, td, th, p')) continue;
    var r = n.getBoundingClientRect();
    if (r.width < 4 || r.height < 4 || r.bottom < 0 || r.top > window.innerHeight || r.right < 0 || r.left > window.innerWidth) continue;
    var cs = getComputedStyle(n);
    if (cs.visibility !== 'visible' || cs.display === 'none') continue;
    // A table's row is one line, its cells parted by a bar.
    var words = n.tagName === 'TR'
      ? Array.prototype.map.call(/** @type {HTMLTableRowElement} */ (n).cells, function (/** @type {HTMLElement} */ c) {
        return String(c.innerText || '').replace(/\s+/g, ' ').trim();
      }).join(' | ')
      : String(n.innerText || n.textContent || '').replace(/\s+/g, ' ').trim();
    if (words.length < 3 || seen.has(words)) continue;
    seen.add(words);
    if (words.length > 100) words = words.slice(0, 100).replace(/\s+\S*$/, '') + '…';
    lines.push('- ' + (/^H\d$/.test(n.tagName) ? 'Heading: ' : '') + words);
  }
  if (!lines.length) return '';
  return ['What was in view on ' + screenName() + ' (' + location.pathname + '), from the top of the window down:'].concat(lines).join('\n');
}

var VIEW = { line: '' };

if (deftOn('brief_view') && DEFT.code && !FRAMED) {
  (function () {
    var dlg = $('oneStartDialog');
    var form = $('oneStartForm');
    if (!dlg || !form) return;
    // Read as Start a run opens, before it covers the screen.
    new MutationObserver(function () {
      if ((/** @type {HTMLDialogElement} */ (dlg)).open && !PRESS_ASIDE.on) VIEW.line = viewLine();
    }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
    // Into the brief as it is sent: in capture, so before Start a run reads it.
    document.addEventListener('submit', function (e) {
      if (e.target !== form || spaceNow() !== DEFT.code || !VIEW.line) return;
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      if (!box || !box.value.trim() || box.value.indexOf('What was in view on ') >= 0) return;
      box.value = box.value.replace(/\s+$/, '') + '\n\n' + VIEW.line;
      deftUsed('brief_view', 'started', location.pathname + ' ' + (VIEW.line.split('\n').length - 1) + ' lines');
      VIEW.line = '';
    }, true);
  }());
}

/* squashed_pics */

/** The first picture on the screen drawn out of its own shape, or null.
 * @returns {{node: HTMLImageElement, drawn: string, own: string, way: string} | null} */
function squashFind() {
  var imgs = document.querySelectorAll('img');
  for (var i = 0; i < imgs.length; i++) {
    var img = /** @type {HTMLImageElement} */ (imgs[i]);
    if (!img.complete || !img.naturalWidth || !img.naturalHeight || img.closest(CUT_SKIP)) continue;
    var src = img.currentSrc || img.src || '';
    if (/\.svg(\?|#|$)|^data:image\/svg/i.test(src)) continue;
    var cs = getComputedStyle(img);
    if (cs.objectFit !== 'fill' || cs.visibility !== 'visible' || cs.display === 'none') continue;
    var w = img.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    var h = img.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
    if (w < 24 || h < 24) continue;
    var r = img.getBoundingClientRect();
    if (r.bottom < 0 || r.top > window.innerHeight || r.right < 0 || r.left > window.innerWidth) continue;
    var off = (w / h) / (img.naturalWidth / img.naturalHeight);
    if (off > 0.9 && off < 1.1) continue;
    return { node: img, drawn: Math.round(w) + ' by ' + Math.round(h), own: img.naturalWidth + ' by ' + img.naturalHeight,
      way: off > 1 ? 'stretched wide' : 'squashed thin' };
  }
  return null;
}

var SQUASH = { timer: 0, path: '' };

function squashLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.squash.' + path)) return; } catch (err) { /* said in this page only */ }
  if (document.querySelector('dialog[open]')) return;
  var got = squashFind();
  if (!got) return;
  try { sessionStorage.setItem('rouh.squash.' + path, '1'); } catch (err) { /* said in this page only */ }
  var name = got.node.getAttribute('alt') || 'A picture';
  var brief = [
    'A picture on a screen of Rouh\'s is drawn out of its own shape, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight + ', '
      + partSaid(got.node) + ' is ' + got.way + ': it is drawn ' + got.drawn + ' px, and its own shape is ' + got.own
      + ' (' + (/^data:/.test(got.node.currentSrc || got.node.src) ? 'a picture written into the page'
        : String(got.node.currentSrc || got.node.src).slice(0, 120)) + ').',
    '',
    'Keep its shape (object-fit, or one side set and the other auto), at 390 and 1440, and land it.'
  ].join('\n');
  notify('A picture here is out of shape.', {
    tone: 'warning', kind: 'squashed_pics',
    body: '"' + name.slice(0, 40) + '" on ' + screenName() + ' is ' + got.way + '. '
      + (DEFT.code ? 'Fix it starts a run to keep its shape.' : 'Tell whoever looks after this Rouh.'),
    action: DEFT.code ? {
      label: 'Fix it',
      run: function () { deftUsed('squashed_pics', 'fixed', path + ' ' + got.drawn + ' of ' + got.own); deftStart(brief); }
    } : undefined,
    for: 15000
  });
}

function squashSoon() {
  window.clearTimeout(SQUASH.timer);
  SQUASH.timer = window.setTimeout(squashLook, 3000);
}

if (deftOn('squashed_pics') && !FRAMED) {
  window.addEventListener('load', squashSoon);
  squashSoon();
  window.setInterval(function () {
    if (location.pathname !== SQUASH.path) { SQUASH.path = location.pathname; squashSoon(); }
  }, 1000);
}

/* keys_check */

/** What Tab reaches by itself. */
var KEYS_REACH = 'a[href], button, input, select, textarea, summary, iframe, label, [tabindex], [contenteditable="true"], [contenteditable=""]';

/** The parts of the screen behind Start a run a mouse can press and Tab cannot reach, and those
 * that jump the Tab order: a line for each kind, at most 10. */
function keysLook() {
  var dlg = $('oneStartDialog');
  /** @type {{line: string, same: string, more: number}[]} */
  var rows = [];
  /** @param {string} what @param {Element} n */
  var add = function (what, n) {
    var same = what + '|' + n.tagName + '|' + Array.prototype.slice.call(n.classList, 0, 2).join('.');
    var had = rows.filter(function (row) { return row.same === same; })[0];
    if (had) { had.more += 1; return; }
    if (rows.length < 10) rows.push({ line: what + ': ' + partSaid(n), same: same, more: 0 });
  };
  var all = document.querySelectorAll('body *');
  for (var i = 0; i < all.length && i < 6000; i++) {
    var n = all[i];
    if ((dlg && dlg.contains(n)) || n.closest('svg, .deft-bar, .deft-mark, #pointAtBar, .notice') || !shownNow(n)) continue;
    var tab = n.getAttribute('tabindex');
    if (tab !== null && parseInt(tab, 10) > 0) { add('It jumps the Tab order (tabindex ' + tab + ')', n); continue; }
    if (n.matches(KEYS_REACH) || n.closest(KEYS_REACH)) continue;
    var cs = getComputedStyle(n);
    var says = cs.cursor === 'pointer' && !(n.parentElement && getComputedStyle(n.parentElement).cursor === 'pointer');
    if (says || n.hasAttribute('onclick')) add('A mouse can press it and Tab never reaches it', n);
  }
  return rows.map(function (row) { return row.line + (row.more ? ', and ' + row.more + ' more like it' : ''); });
}

if (deftOn('keys_check') && DEFT.code && !FRAMED) {
  (function () {
    var row = briskRow('keysCheckRow', 'keys_check');
    if (!row) return;
    row.appendChild(el('p', 'brief-where-say', 'Find what on the screen behind a mouse can press and the keyboard\'s Tab never reaches.'));
    var go = el('button', 'ctl small', 'Check with the keyboard');
    go.type = 'button';
    go.id = 'keysCheckBtn';
    row.appendChild(go);
    var out = el('div', 'brisk-check');
    out.id = 'keysCheckOut';
    out.setAttribute('role', 'status');
    out.hidden = true;
    row.appendChild(out);
    var dlg = $('oneStartDialog');
    if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    go.addEventListener('click', function () {
      var found = keysLook();
      var where = screenName() + ' (' + location.pathname + ')';
      out.textContent = '';
      out.hidden = false;
      deftUsed('keys_check', 'checked', location.pathname + ' ' + found.length + ' found');
      if (!found.length) {
        out.appendChild(el('p', 'brisk-check-say', 'Everything a mouse can press on ' + where + ' can be reached with Tab too, in order.'));
        return;
      }
      out.appendChild(el('p', 'brisk-check-say', found.length === 1 ? '1 thing on ' + where + ' does not work from the keyboard:'
        : found.length + (found.length === 10 ? ' or more' : '') + ' things on ' + where + ' do not work from the keyboard:'));
      var ul = el('ul', 'brisk-check-list');
      found.forEach(function (f) { ul.appendChild(el('li', null, f.replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+/g, ''))); });
      out.appendChild(ul);
      var put = el('button', 'ctl small', 'Put it in the brief');
      put.type = 'button';
      put.addEventListener('click', function () {
        briskAdd(['What does not work from the keyboard on ' + where + ', in a window ' + window.innerWidth + ' by ' + window.innerHeight + ':']
          .concat(found.map(function (f) { return '- ' + f; })).join('\n')
          + '\n\nMake each a real button or link that Tab reaches in reading order, with a visible focus, and land it.');
        out.hidden = true;
      });
      out.appendChild(put);
    });
  }());
}

/* mark_many */

/** The parts marked, in the order they were pressed. @type {{node: Element, said: string, ring: HTMLElement}[]} */
var DEFT_MARKS = [];

function marksPlace() {
  DEFT_MARKS.forEach(function (m) {
    var r = m.node.getBoundingClientRect();
    m.ring.style.left = Math.round(r.left - 3) + 'px';
    m.ring.style.top = Math.round(r.top - 3) + 'px';
    m.ring.style.width = Math.round(r.width + 6) + 'px';
    m.ring.style.height = Math.round(r.height + 6) + 'px';
    m.ring.hidden = !m.node.isConnected;
  });
}

function marksClear() {
  DEFT_MARKS.forEach(function (m) { m.ring.remove(); });
  DEFT_MARKS = [];
  marksBar();
}

function marksBar() {
  var bar = $('deftMarkBar');
  if (!DEFT_MARKS.length) { if (bar) bar.remove(); return; }
  if (!bar) {
    bar = el('div', 'point-at-bar deft-bar');
    bar.id = 'deftMarkBar';
    bar.setAttribute('role', 'status');
    bar.appendChild(el('p', null, ''));
    var go = el('button', 'ctl small primary', 'Start a run');
    go.type = 'button';
    go.addEventListener('click', function () {
      var parts = DEFT_MARKS.map(function (m, i) { return (i + 1) + '. ' + m.said; });
      var path = location.pathname;
      deftUsed('mark_many', 'started', path + ' ' + DEFT_MARKS.length + ' parts');
      marksClear();
      deftStart(['On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight
        + ', these ' + parts.length + ' parts:'].concat(parts).concat(['', 'What is wrong with each: ']).join('\n'));
    });
    var x = el('button', 'ctl small', 'Clear');
    x.type = 'button';
    x.addEventListener('click', marksClear);
    bar.append(go, x);
    document.body.appendChild(bar);
  }
  var p = bar.querySelector('p');
  if (p) p.textContent = DEFT_MARKS.length === 1 ? '1 part marked. Shift and ' + (/Mac/.test(navigator.platform) ? 'Option' : 'Alt') + '-press more.'
    : DEFT_MARKS.length + ' parts marked.';
}

/** @param {Element} n */
function markToggle(n) {
  for (var i = 0; i < DEFT_MARKS.length; i++) {
    if (DEFT_MARKS[i].node === n) {
      DEFT_MARKS[i].ring.remove();
      DEFT_MARKS.splice(i, 1);
      DEFT_MARKS.forEach(function (m, j) { m.ring.dataset.n = String(j + 1); });
      marksBar();
      return;
    }
  }
  if (DEFT_MARKS.length >= 12) return;
  var ring = el('div', 'point-at-ring deft-mark');
  ring.dataset.n = String(DEFT_MARKS.length + 1);
  document.body.appendChild(ring);
  DEFT_MARKS.push({ node: n, said: partSaid(n), ring: ring });
  marksPlace();
  marksBar();
}

if (deftOn('mark_many') && DEFT.code && !FRAMED) {
  (function () {
    // Tells the page's link rule (`helpers.js`) that Shift and Alt on a link is a mark, not the browser's.
    document.documentElement.classList.add('deft-marking');
    var row = briskRow('markManyRow', 'mark_many');
    if (row && window.matchMedia && window.matchMedia('(hover: hover)').matches) {
      row.classList.add('brisk-tip');
      row.appendChild(el('p', 'brief-where-say', 'Several things to fix? Hold Shift and ' + (/Mac/.test(navigator.platform) ? 'Option' : 'Alt')
        + ' and press each part of a screen, then Start a run: one run gets them all.'));
    } else if (row) row.remove();
    /** @param {Event} e */
    var ours = function (e) {
      var m = /** @type {MouseEvent} */ (e);
      if (!m.altKey || !m.shiftKey || m.button !== 0 || POINT.on) return null;
      var t = e.target instanceof Element ? e.target : null;
      if (!t || t.closest('dialog[open], input, textarea, select, [contenteditable="true"], .xterm, .one-term-wrap, iframe, .deft-bar')) return null;
      return t;
    };
    // On the window, in capture, so before Alt-press (alt_fix) and the part's own listeners.
    ['pointerdown', 'mousedown', 'pointerup', 'mouseup'].forEach(function (type) {
      window.addEventListener(type, function (e) { if (ours(e)) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
    });
    window.addEventListener('click', function (e) {
      if (!ours(e)) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      var n = pointUnder(e.clientX, e.clientY);
      if (n) markToggle(n);
    }, true);
    window.addEventListener('scroll', function () { if (DEFT_MARKS.length) marksPlace(); }, true);
    window.addEventListener('resize', function () { if (DEFT_MARKS.length) marksPlace(); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && DEFT_MARKS.length && !document.querySelector('dialog[open]')) marksClear(); });
  }());
}

/* ---------- night 64: rouh/build_sure.py ---------- */

/** @type {{on: string[], code: string}} */
var SURE = (function () {
  try {
    var node = document.getElementById('rouhBuildSure');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function sureOn(name) { return SURE.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function sureUsed(name, event, detail) {
  realFetch('/api/build-sure', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** Where a screen's own words are never read from: the chat's messages are what was said, not the screen's words. */
var SURE_SKIP = CUT_SKIP + ', #transcript .turn, pre, code, kbd, .sure-bar, .deft-bar, .brisk-check';

/** The words of the screen behind, as text nodes whose part is shown, the open dialog left out.
 * @param {Element | null} dlg @param {number} most @returns {Text[]} */
function sureTexts(dlg, most) {
  /** @type {Text[]} */
  var got = [];
  var walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  /** @type {Map<Element, boolean>} */
  var seen = new Map();
  for (var n = walk.nextNode(); n && got.length < most; n = walk.nextNode()) {
    var t = /** @type {Text} */ (n);
    if (!t.nodeValue || !t.nodeValue.trim()) continue;
    var up = t.parentElement;
    if (!up) continue;
    var ok = seen.get(up);
    if (ok === undefined) {
      ok = !(dlg && dlg.contains(up)) && !up.closest(SURE_SKIP) && shownNow(up);
      seen.set(up, ok);
    }
    if (ok) got.push(t);
  }
  return got;
}

/* brief_look */

/** The theme the screen is drawn in, from its own background: Rouh is dark whatever the system asks
 * for, unless its own theme says otherwise. */
function themeNow() {
  var m = /rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(getComputedStyle(document.body).backgroundColor || '');
  if (!m) return document.documentElement.dataset.theme || 'dark';
  return (0.299 * Number(m[1]) + 0.587 * Number(m[2]) + 0.114 * Number(m[3])) / 255 > 0.5 ? 'light' : 'dark';
}

/** How the screen looks now, in one line for a run's brief. */
function lookLine() {
  var root = document.documentElement;
  var mm = function (/** @type {string} */ q) { return !!(window.matchMedia && window.matchMedia(q).matches); };
  var theme = themeNow();
  var rootPx = parseFloat(getComputedStyle(root).fontSize) || 16;
  var tr = $('transcript');
  var chatPx = tr ? Math.round(parseFloat(getComputedStyle(tr).fontSize) || 0) : 0;
  var zoom = window.visualViewport && window.visualViewport.scale && Math.abs(window.visualViewport.scale - 1) > 0.02
    ? ', pinched in to ' + Math.round(window.visualViewport.scale * 100) + '%' : '';
  var ua = navigator.userAgent;
  var browser = (/Edg\/(\d+)/.exec(ua) && 'Edge ' + (/Edg\/(\d+)/.exec(ua) || [])[1])
    || (/(?:Chrome|CriOS)\/(\d+)/.exec(ua) && 'Chrome ' + (/(?:Chrome|CriOS)\/(\d+)/.exec(ua) || [])[1])
    || (/Firefox\/(\d+)/.exec(ua) && 'Firefox ' + (/Firefox\/(\d+)/.exec(ua) || [])[1])
    || (/Version\/(\d+[.\d]*).*Safari/.exec(ua) && 'Safari ' + (/Version\/(\d+[.\d]*)/.exec(ua) || [])[1]) || 'a browser';
  var system = /iPhone|iPad/.test(ua) ? 'iOS' : /Android/.test(ua) ? 'Android' : /Mac OS X/.test(ua) ? 'macOS'
    : /Windows/.test(ua) ? 'Windows' : /Linux/.test(ua) ? 'Linux' : '';
  var said = ['the ' + theme + ' theme',
    'text at ' + Math.round(rootPx / 16 * 100) + '%' + (chatPx ? ' (the chat at ' + chatPx + ' px)' : ''),
    'a screen of ' + (Math.round(window.devicePixelRatio * 100) / 100) + ' device pixels to a CSS pixel' + zoom];
  if (mm('(prefers-reduced-motion: reduce)')) said.push('less motion asked for');
  if (mm('(prefers-contrast: more)')) said.push('more contrast asked for');
  if (mm('(forced-colors: active)')) said.push('forced colours on');
  said.push(browser + (system ? ' on ' + system : ''));
  said.push('language ' + (navigator.language || 'not said'));
  return 'How the screen looked: ' + said.join(', ') + '.';
}

var LOOK = { line: '' };

if (sureOn('brief_look') && SURE.code && !FRAMED) {
  (function () {
    var dlg = $('oneStartDialog');
    var form = $('oneStartForm');
    if (!dlg || !form) return;
    // Read as Start a run opens, before it covers the screen.
    new MutationObserver(function () {
      if ((/** @type {HTMLDialogElement} */ (dlg)).open && !PRESS_ASIDE.on) LOOK.line = lookLine();
    }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
    // Into the brief as it is sent: in capture, so before Start a run reads it.
    document.addEventListener('submit', function (e) {
      if (e.target !== form || spaceNow() !== SURE.code || !LOOK.line) return;
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      if (!box || !box.value.trim() || box.value.indexOf('How the screen looked: ') >= 0) return;
      box.value = box.value.replace(/\s+$/, '') + '\n\n' + LOOK.line;
      sureUsed('brief_look', 'started', location.pathname + ' ' + LOOK.line.slice(23, 80));
      LOOK.line = '';
    }, true);
  }());
}

/* screen_junk */

/** What a screen should never show a person, each with how it is said. */
var JUNK = [
  { re: /\bundefined\b/, said: '"undefined"' },
  { re: /\bNaN\b/, said: '"NaN"' },
  { re: /\[object [A-Z][A-Za-z]*\]/, said: '"[object Object]"' },
  { re: /\{\{[^{}]{0,40}\}\}/, said: 'a "{{ }}" left in' },
  { re: /\$\{[^{}]{0,40}\}/, said: 'a "${ }" left in' },
  { re: /^\s*null\s*$/, said: '"null"' }
];

/** The first words on the screen a person should never see, or null.
 * @returns {{node: Element, words: string, said: string} | null} */
function junkFind() {
  var texts = sureTexts(document.querySelector('dialog[open]'), 4000);
  for (var i = 0; i < texts.length; i++) {
    var v = texts[i].nodeValue || '';
    for (var j = 0; j < JUNK.length; j++) {
      if (!JUNK[j].re.test(v)) continue;
      var up = /** @type {Element} */ (texts[i].parentElement);
      var r = up.getBoundingClientRect();
      if (r.bottom < 0 || r.top > window.innerHeight) continue;
      var words = String(/** @type {HTMLElement} */ (up).innerText || v).replace(/\s+/g, ' ').trim();
      if (words.length > 70) words = words.slice(0, 70).replace(/\s+\S*$/, '') + '…';
      return { node: up, words: words, said: JUNK[j].said };
    }
  }
  return null;
}

var JUNKED = { timer: 0, path: '' };

function junkLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.junk.' + path)) return; } catch (err) { /* said in this page only */ }
  if (document.querySelector('dialog[open]') || document.documentElement.classList.contains('sure-editing')) return;
  var got = junkFind();
  if (!got) return;
  try { sessionStorage.setItem('rouh.junk.' + path, '1'); } catch (err) { /* said in this page only */ }
  var brief = [
    'A screen of Rouh\'s shows words from its code that a person should never see, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight + ', '
      + partSaid(got.node) + ' shows ' + got.said + ': "' + got.words + '".',
    '',
    'Find where the value is missing or not turned into words, show what it should say (or nothing, or "not known yet"), check it at 390 and 1440, and land it.'
  ].join('\n');
  notify('Something here shows ' + got.said + '.', {
    tone: 'warning', kind: 'screen_junk',
    body: 'On ' + screenName() + ', "' + got.words + '" shows words from the code, not for a person. '
      + (SURE.code ? 'Fix it starts a run to show what it should.' : 'Tell whoever looks after this Rouh.'),
    action: SURE.code ? {
      label: 'Fix it',
      run: function () { sureUsed('screen_junk', 'fixed', path + ' ' + got.said); deftStart(brief); }
    } : undefined,
    for: 15000
  });
}

function junkSoon() {
  window.clearTimeout(JUNKED.timer);
  JUNKED.timer = window.setTimeout(junkLook, 3000);
}

if (sureOn('screen_junk') && !FRAMED) {
  window.addEventListener('load', junkSoon);
  junkSoon();
  window.setInterval(function () {
    if (location.pathname !== JUNKED.path) { JUNKED.path = location.pathname; junkSoon(); }
  }, 1000);
}

/* words_check */

/** Rouh's writing rules a screen's own words can be checked against. */
var WORD_RULES = [
  { re: /—/, said: 'A long dash, where Rouh writes a plain dash' },
  { re: /\bclick here\b/i, said: '"Click here", where the link should say where it goes' },
  { re: /\b([A-Za-z]{2,})\s+\1\b/i, said: 'A word written twice' },
  { re: /\b(TODO|FIXME|lorem ipsum)\b/i, said: 'Words left in from building it' },
  { re: /\b(e\.g\.|i\.e\.|etc\.)/i, said: 'Latin shorthand, where plain words read better ("for example", "that is")' },
  { re: /[!?]{2,}/, said: 'Two or more ! or ? together' },
  { re: /\b[A-Z]{2,}(?:\s+[A-Z]{2,}){2,}\b/, said: 'Words in capitals, which read as shouting' }
];

/** The screen's own words behind Start a run that break the rules: a line for each, at most 12. */
function wordsLook() {
  var dlg = $('oneStartDialog');
  /** @type {{line: string, same: string, more: number}[]} */
  var rows = [];
  var texts = sureTexts(dlg, 6000);
  for (var i = 0; i < texts.length; i++) {
    var v = String(texts[i].nodeValue || '').replace(/\s+/g, ' ').trim();
    for (var j = 0; j < WORD_RULES.length; j++) {
      var m = WORD_RULES[j].re.exec(v);
      if (!m) continue;
      var at = Math.max(0, m.index - 30);
      var bit = (at ? '…' : '') + v.slice(at, m.index + m[0].length + 30).trim() + (m.index + m[0].length + 30 < v.length ? '…' : '');
      var same = WORD_RULES[j].said + '|' + v.slice(0, 60);
      var had = rows.filter(function (row) { return row.same === same; })[0];
      if (had) { had.more += 1; continue; }
      var where = /\(([^()]*)\), \d+ by \d+ at -?\d+,-?\d+$/.exec(partSaid(/** @type {Element} */ (texts[i].parentElement)));
      if (rows.length < 12) rows.push({ line: WORD_RULES[j].said + ': "' + bit + '"' + (where ? ' (' + where[1] + ')' : ''), same: same, more: 0 });
    }
  }
  return rows.map(function (row) { return row.line + (row.more ? ', and ' + row.more + ' more like it' : ''); });
}

if (sureOn('words_check') && SURE.code && !FRAMED) {
  (function () {
    var row = briskRow('wordsCheckRow', 'words_check');
    if (!row) return;
    row.appendChild(el('p', 'brief-where-say', 'Check the screen behind\'s own words against Rouh\'s writing rules.'));
    var go = el('button', 'ctl small', 'Check the words');
    go.type = 'button';
    go.id = 'wordsCheckBtn';
    row.appendChild(go);
    var out = el('div', 'brisk-check');
    out.id = 'wordsCheckOut';
    out.setAttribute('role', 'status');
    out.hidden = true;
    row.appendChild(out);
    var dlg = $('oneStartDialog');
    if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    go.addEventListener('click', function () {
      var found = wordsLook();
      var where = screenName() + ' (' + location.pathname + ')';
      out.textContent = '';
      out.hidden = false;
      sureUsed('words_check', 'checked', location.pathname + ' ' + found.length + ' found');
      if (!found.length) {
        out.appendChild(el('p', 'brisk-check-say', 'The words on ' + where + ' keep to the rules it checks: no long dash, no "click here", no word twice, nothing left in from building it, no shorthand, no shouting.'));
        return;
      }
      out.appendChild(el('p', 'brisk-check-say', found.length === 1 ? '1 thing in the words on ' + where + ':'
        : found.length + (found.length === 12 ? ' or more' : '') + ' things in the words on ' + where + ':'));
      var ul = el('ul', 'brisk-check-list');
      found.forEach(function (f) { ul.appendChild(el('li', null, f.replace(/ \([^()]*\)(, and \d+ more like it)?$/, '$1'))); });
      out.appendChild(ul);
      var put = el('button', 'ctl small', 'Put it in the brief');
      put.type = 'button';
      put.addEventListener('click', function () {
        briskAdd(['What Check the words found on ' + where + ':'].concat(found.map(function (f) { return '- ' + f; })).join('\n')
          + '\n\nWrite each in plain words, keeping to Rouh\'s writing rules, and land it.');
        out.hidden = true;
      });
      out.appendChild(put);
    });
  }());
}

/* words_edit */

/** The words being changed: each text node pressed, in its own box while it is typed on.
 * @type {{text: Text, was: string, box: HTMLElement, said: string}[]} */
var EDITS = [];

/** The text node under a point, or null. @param {number} x @param {number} y @returns {{node: Text, at: number} | null} */
function textAt(x, y) {
  var d = /** @type {any} */ (document);
  if (d.caretRangeFromPoint) {
    var r = d.caretRangeFromPoint(x, y);
    if (r && r.startContainer && r.startContainer.nodeType === 3) return { node: r.startContainer, at: r.startOffset };
  } else if (d.caretPositionFromPoint) {
    var p = d.caretPositionFromPoint(x, y);
    if (p && p.offsetNode && p.offsetNode.nodeType === 3) return { node: p.offsetNode, at: p.offset };
  }
  return null;
}

/** The words pressed: the text node under the point, or else the last words of the part pressed, the caret at their end.
 * @param {number} x @param {number} y @returns {{node: Text, at: number} | null} */
function textPressed(x, y) {
  var hit = textAt(x, y);
  if (hit && (hit.node.nodeValue || '').trim()) return hit;
  var n = document.elementFromPoint(x, y);
  if (!n) return null;
  /** @type {Text | null} */
  var last = null;
  for (var c = n.firstChild; c; c = c.nextSibling) if (c.nodeType === 3 && (c.nodeValue || '').trim()) last = /** @type {Text} */ (c);
  return last ? { node: last, at: String(last.nodeValue || '').replace(/\s+$/, '').length } : null;
}

function editsBar() {
  var bar = $('sureEditBar');
  if (!bar) return;
  var n = editsChanged().length;
  var p = bar.querySelector('p');
  if (p) p.textContent = n ? n + (n === 1 ? ' change. ' : ' changes. ') + 'Press more words, or Done.'
    : 'Press any words on the screen and type the new ones.';
}

/** The parts whose words were changed, with what they were and what they are now. */
function editsChanged() {
  return EDITS.filter(function (e) { return String(e.box.innerText || '').replace(/\s+/g, ' ').trim() !== e.was.replace(/\s+/g, ' ').trim(); })
    .map(function (e) { return { was: e.was.replace(/\s+/g, ' ').trim(), now: String(e.box.innerText || '').replace(/\s+/g, ' ').trim(), said: e.said }; });
}

/** The screen put back as it was, and Start a run open again; with the changes written in when done.
 * @param {boolean} done */
function editsEnd(done) {
  var changed = done ? editsChanged() : [];
  EDITS.forEach(function (e) {
    e.text.nodeValue = e.was;
    if (e.box.isConnected) e.box.replaceWith(e.text);
  });
  EDITS = [];
  document.documentElement.classList.remove('sure-editing');
  var bar = $('sureEditBar');
  if (bar) bar.remove();
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (dlg && !dlg.open) dlg.showModal();
  if (!changed.length) { var b = $('wordsEditBtn'); if (b) b.focus(); return; }
  briskAdd(['Change these words on ' + screenName() + ' (' + location.pathname + '), where they are written in the code:']
    .concat(changed.map(function (c, i) { return (i + 1) + '. From "' + c.was + '" to "' + c.now + '" (' + c.said + ')'; }))
    .join('\n') + '\n\nChange each wherever the same words are shown, keep the rest as it is, and land it.');
  sureUsed('words_edit', 'started', location.pathname + ' ' + changed.length + ' changed');
}

/** A text node of the screen, put in a box that can be typed in, the caret where it was pressed.
 * @param {Text} text @param {number} at */
function editsTake(text, at) {
  var up = text.parentElement;
  if (!up) return;
  var box = /** @type {HTMLElement} */ (el('span', 'sure-edit'));
  box.contentEditable = 'true';
  box.spellcheck = true;
  box.setAttribute('role', 'textbox');
  box.setAttribute('aria-label', 'New words for "' + String(text.nodeValue || '').trim().slice(0, 40) + '"');
  EDITS.push({ text: text, was: String(text.nodeValue || ''), box: box, said: partSaid(up) });
  text.replaceWith(box);
  box.appendChild(text);
  box.focus();
  var sel = window.getSelection();
  if (sel) {
    var r = document.createRange();
    r.setStart(text, Math.min(at, (text.nodeValue || '').length));
    r.collapse(true);
    sel.removeAllRanges();
    sel.addRange(r);
  }
  box.addEventListener('input', editsBar);
}

function editsStart() {
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (!dlg) return;
  dlg.close();
  document.documentElement.classList.add('sure-editing');
  var bar = el('div', 'point-at-bar sure-bar');
  bar.id = 'sureEditBar';
  bar.setAttribute('role', 'status');
  bar.appendChild(el('p', null, ''));
  var done = el('button', 'ctl small primary', 'Done');
  done.type = 'button';
  done.addEventListener('click', function () { editsEnd(true); });
  var stop = el('button', 'ctl small', 'Cancel');
  stop.type = 'button';
  stop.addEventListener('click', function () { editsEnd(false); });
  bar.append(done, stop);
  document.body.appendChild(bar);
  editsBar();
}

if (sureOn('words_edit') && SURE.code && !FRAMED) {
  (function () {
    var row = briskRow('wordsEditRow', 'words_edit');
    if (!row) return;
    row.appendChild(el('p', 'brief-where-say', 'Is it the wording? Change the words on the screen where they are, and each change is written here.'));
    var go = el('button', 'ctl small', 'Change words here');
    go.type = 'button';
    go.id = 'wordsEditBtn';
    go.addEventListener('click', editsStart);
    row.appendChild(go);
    var editing = function () { return document.documentElement.classList.contains('sure-editing'); };
    /** @param {Event} e */
    var outside = function (e) {
      var t = e.target instanceof Element ? e.target : null;
      return !!t && !t.closest('#sureEditBar');
    };
    // The screen's own listeners hear nothing while words are changed. The pointer's press is not
    // prevented, or the mouse's press after it, which takes the words, would never come.
    window.addEventListener('pointerdown', function (e) {
      if (editing() && outside(e)) e.stopImmediatePropagation();
    }, true);
    window.addEventListener('mousedown', function (e) {
      if (!editing() || !outside(e)) return;
      var t = /** @type {Element} */ (e.target);
      e.stopImmediatePropagation();
      if (t.closest('.sure-edit')) return;
      e.preventDefault();
      var hit = textPressed(e.clientX, e.clientY);
      var up = hit && hit.node.parentElement;
      if (!hit || !up || !(hit.node.nodeValue || '').trim() || up.closest(CUT_SKIP + ', #sureEditBar, .sure-edit')) return;
      editsTake(hit.node, hit.at);
    }, true);
    ['pointerup', 'mouseup', 'click', 'dblclick', 'auxclick', 'contextmenu'].forEach(function (type) {
      window.addEventListener(type, function (e) {
        if (!editing() || !outside(e)) return;
        e.stopImmediatePropagation();
        if (type !== 'pointerup' && type !== 'mouseup') e.preventDefault();
      }, true);
    });
    window.addEventListener('keydown', function (e) {
      if (!editing()) return;
      if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); editsEnd(false); return; }
      var t = e.target instanceof Element ? e.target : null;
      if (!t || !t.closest('.sure-edit')) return;
      // Its own words only: the screen's keys stay out of it, and Enter finishes this part.
      e.stopImmediatePropagation();
      if (e.key === 'Enter') { e.preventDefault(); (/** @type {HTMLElement} */ (t)).blur(); editsBar(); }
    }, true);
  }());
}

/* ---------- night 65: rouh/build_tidy.py ---------- */

/** @type {{on: string[], code: string}} */
var TIDY = (function () {
  try {
    var node = document.getElementById('rouhBuildTidy');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function tidyOn(name) { return TIDY.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function tidyUsed(name, event, detail) {
  realFetch('/api/build-tidy', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* brief_kept */

/** A name or a value never sent to a run: anything that may be a secret. */
var KEPT_SECRET = /token|secret|passw|api.?key|auth|cookie|session.?id|bearer|credential|private/i;
/** What holds words the person typed and has not sent: never put in a brief. */
var KEPT_TYPED = /unsent|draft|startKept|typed|quote|reply/i;
/** A value that looks like a key itself: long, and with no space in it. */
var KEPT_KEYLIKE = /^[A-Za-z0-9_\-+/=.]{32,}$/;
/** At most this many of each store, and this long a value. */
var KEPT_MOST = 24;
var KEPT_LONG = 80;

/** What Rouh's page kept in one of the browser's stores, as lines. @param {Storage} store @returns {string[]} */
function keptOf(store) {
  /** @type {string[]} */
  var keys = [];
  try {
    for (var i = 0; i < store.length; i++) {
      var k = store.key(i);
      if (k && /^(rouh|one)[._:-]/i.test(k)) keys.push(k);
    }
  } catch (err) { return []; }
  keys.sort();
  var lines = keys.slice(0, KEPT_MOST).map(function (k) {
    var v = '';
    try { v = String(store.getItem(k) || ''); } catch (err) { v = ''; }
    if (KEPT_TYPED.test(k)) return '- ' + k + ': (not sent: words you typed, ' + v.length + ' letters)';
    if (KEPT_SECRET.test(k) || KEPT_KEYLIKE.test(v.trim())) return '- ' + k + ': (not sent: it may be a secret)';
    v = v.replace(/\s+/g, ' ').trim();
    if (KEPT_SECRET.test(v)) return '- ' + k + ': (not sent: it may hold a secret)';
    return '- ' + k + ': ' + (v.length > KEPT_LONG ? v.slice(0, KEPT_LONG) + '… (' + v.length + ' letters)' : v || '(empty)');
  });
  if (keys.length > KEPT_MOST) lines.push('- and ' + (keys.length - KEPT_MOST) + ' more');
  return lines;
}

/** What the browser kept for Rouh's page, for a run's brief; "" when it kept nothing. */
function keptWords() {
  var local = [], session = [];
  try { local = keptOf(window.localStorage); } catch (err) { local = []; }
  try { session = keptOf(window.sessionStorage); } catch (err) { session = []; }
  if (!local.length && !session.length) return '';
  var out = ['What the browser kept for Rouh\'s page (a tip said once, a choice remembered; it may be why the screen behaves as it does):'];
  if (local.length) out.push('Kept for good (localStorage):', ...local);
  if (session.length) out.push('Kept for this tab (sessionStorage):', ...session);
  return out.join('\n');
}

var KEPT = { words: '' };

if (tidyOn('brief_kept') && TIDY.code && !FRAMED) {
  (function () {
    var dlg = $('oneStartDialog');
    var form = $('oneStartForm');
    if (!dlg || !form) return;
    new MutationObserver(function () {
      if ((/** @type {HTMLDialogElement} */ (dlg)).open && !PRESS_ASIDE.on) KEPT.words = keptWords();
    }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
    // Into the brief as it is sent: in capture, so before Start a run reads it.
    document.addEventListener('submit', function (e) {
      if (e.target !== form || spaceNow() !== TIDY.code) return;
      var words = KEPT.words || keptWords();
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      if (!words || !box || !box.value.trim() || box.value.indexOf('What the browser kept for Rouh\'s page') >= 0) return;
      box.value = box.value.replace(/\s+$/, '') + '\n\n' + words;
      tidyUsed('brief_kept', 'started', location.pathname + ' ' + (words.match(/\n- /g) || []).length + ' kept');
      KEPT.words = '';
    }, true);
  }());
}

/* text_overlap */

/** Where words lying over other words are not looked for: what floats over everything on purpose.
 *  An open three-dot menu is one (9 December 2026): it lay over a message for the moment Copy link
 *  says "Chat link copied", and the alarm about it landed on top of that very confirmation. */
var OVERLAP_SKIP = CUT_SKIP + ', #ntList, .notices, .nt-card, .point-at-bar, .tidy-bar, [role="tooltip"], .tooltip, dialog, #sbScrim, .calm-myq-list, .slash-list, [role="menu"], .menu';

/** The rectangles the words of a text node are drawn in, one per line. @param {Text} t */
function wordRects(t) {
  var r = document.createRange();
  r.selectNodeContents(t);
  return Array.prototype.slice.call(r.getClientRects()).filter(function (/** @type {DOMRect} */ b) { return b.width > 2 && b.height > 4; });
}

/** Whether a line of words is the top of the screen at a point of it outside another's rectangle.
 * @param {{el: Element, r: DOMRect}} box @param {DOMRect} other */
function seenBeside(box, other) {
  var y = box.r.top + box.r.height / 2;
  for (var f = 0.1; f < 1; f += 0.2) {
    var x = box.r.left + box.r.width * f;
    if (x >= other.left && x <= other.right && y >= other.top && y <= other.bottom) continue;
    var at = document.elementFromPoint(x, y);
    if (at && (box.el === at || box.el.contains(at))) return true;
  }
  return false;
}

/** The nearest part a node scrolls in, or null. @param {Element} n */
function scrollerOf(n) {
  for (var e = n.parentElement; e && e !== document.body; e = e.parentElement) {
    var cs = getComputedStyle(e);
    if (/(auto|scroll)/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 1) return e;
  }
  return null;
}

/** Whether one part's words scroll in a list the other is not in, and the list can still move them out
 * from under it. @param {Element} n @param {Element} other */
function scrollsFree(n, other) {
  var s = scrollerOf(n);
  if (!s || s.contains(other)) return false;
  return s.scrollTop > 1 && s.scrollTop + s.clientHeight < s.scrollHeight - 1;
}

/** Two parts whose words lie over each other on the screen, or null.
 * @returns {{a: Element, b: Element, aw: string, bw: string, px: number} | null} */
function overlapFind() {
  /** @type {{el: Element, r: DOMRect, w: string}[]} */
  var boxes = [];
  var walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  /** @type {Map<Element, boolean>} */
  var seen = new Map();
  for (var n = walk.nextNode(); n && boxes.length < 2500; n = walk.nextNode()) {
    var t = /** @type {Text} */ (n);
    var v = String(t.nodeValue || '').trim();
    if (v.length < 2) continue;
    var up = t.parentElement;
    if (!up) continue;
    var ok = seen.get(up);
    if (ok === undefined) {
      var cs = getComputedStyle(up);
      ok = !up.closest(OVERLAP_SKIP) && shownNow(up) && cs.visibility !== 'hidden' && Number(cs.opacity) > 0.2;
      seen.set(up, ok);
    }
    if (!ok) continue;
    wordRects(t).forEach(function (/** @type {DOMRect} */ r) {
      if (r.bottom > 0 && r.top < window.innerHeight && r.right > 0 && r.left < window.innerWidth) boxes.push({ el: up, r: r, w: v });
    });
  }
  boxes.sort(function (p, q) { return p.r.top - q.r.top; });
  for (var i = 0; i < boxes.length; i++) {
    var a = boxes[i];
    for (var j = i + 1; j < boxes.length && boxes[j].r.top < a.r.bottom; j++) {
      var b = boxes[j];
      if (a.el === b.el || a.el.contains(b.el) || b.el.contains(a.el)) continue;
      var w = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
      var h = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
      // More than a touch: a third of the smaller line's height, and the width of a letter or two.
      if (w < 8 || h < Math.min(a.r.height, b.r.height) / 3) continue;
      // Only where one is drawn over the other: what is on top at the middle of where they meet.
      var top = document.elementFromPoint(Math.max(a.r.left, b.r.left) + w / 2, Math.max(a.r.top, b.r.top) + h / 2);
      if (!top || !(a.el.contains(top) || b.el.contains(top) || top.contains(a.el) || top.contains(b.el))) continue;
      // Both seen somewhere on the screen: words wholly under another layer are not in anybody's way.
      if (!seenBeside(a, b.r) || !seenBeside(b, a.r)) continue;
      // Words that scroll under a part floating over them (Latest, a header) can be scrolled out from under
      // it, unless the list is at its end already and they never can.
      if (scrollsFree(a.el, b.el) || scrollsFree(b.el, a.el)) continue;
      return { a: a.el, b: b.el, aw: a.w.slice(0, 50), bw: b.w.slice(0, 50), px: Math.round(w * h) };
    }
  }
  return null;
}

var OVERLAP = { timer: 0, later: 0, path: '' };

function overlapLook() {
  var path = location.pathname;
  try { if (sessionStorage.getItem('rouh.overlap.' + path)) return; } catch (err) { /* said in this page only */ }
  if (document.querySelector('dialog[open]') || document.documentElement.classList.contains('sure-editing')
    || document.documentElement.classList.contains('tidy-nudging')) return;
  var got = overlapFind();
  if (!got) return;
  try { sessionStorage.setItem('rouh.overlap.' + path, '1'); } catch (err) { /* said in this page only */ }
  var brief = [
    'On a screen of Rouh\'s the words of one part are drawn over the words of another, and the screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight
      + ', scrolled ' + Math.round(window.scrollY) + ' px:',
    '> - ' + partSaid(got.a),
    '> - ' + partSaid(got.b),
    '> They meet over about ' + got.px + ' square px.',
    '',
    'Give each its own room (or move the one that floats out of the other\'s way), check it at 390 and 1440 and scrolled, and land it.'
  ].join('\n');
  notify('Words here lie over other words.', {
    tone: 'warning', kind: 'text_overlap',
    body: '"' + got.aw.slice(0, 30) + '" and "' + got.bw.slice(0, 30) + '" are drawn on top of each other on ' + screenName() + '. '
      + (TIDY.code ? 'Fix it starts a run to give each its room.' : 'Tell whoever looks after this Rouh.'),
    action: TIDY.code ? {
      label: 'Fix it',
      run: function () { tidyUsed('text_overlap', 'fixed', path + ' ' + got.aw.slice(0, 30)); deftStart(brief); }
    } : undefined,
    for: 15000
  });
}

function overlapSoon() {
  window.clearTimeout(OVERLAP.timer);
  OVERLAP.timer = window.setTimeout(overlapLook, 2500);
}

if (tidyOn('text_overlap') && !FRAMED) {
  window.addEventListener('load', overlapSoon);
  overlapSoon();
  // Floating parts meet the words under them as the screen scrolls: looked at again once it stops.
  document.addEventListener('scroll', overlapSoon, { capture: true, passive: true });
  window.addEventListener('resize', overlapSoon);
  // And once the screen has stopped changing: a part drawn later (a pill, a label) meets words too.
  new MutationObserver(function () {
    try { if (sessionStorage.getItem('rouh.overlap.' + location.pathname)) return; } catch (err) { /* looked at again */ }
    // At most once in a while: a screen with a clock or a count on it changes all the time.
    if (OVERLAP.later) return;
    OVERLAP.later = window.setTimeout(function () { OVERLAP.later = 0; overlapLook(); }, 2500);
  }).observe(document.body, { childList: true, subtree: true });
  window.setInterval(function () {
    if (location.pathname !== OVERLAP.path) { OVERLAP.path = location.pathname; overlapSoon(); }
  }, 1000);
}

/* focus_check */

/** What the keyboard reaches. */
var FOCUS_REACH = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), '
  + 'textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"]), [contenteditable="true"], [contenteditable=""]';

/** How a part and the two around it look, in the ways a focus is shown. @param {Element} n */
function focusLook(n) {
  /** @type {string[]} */
  var out = [];
  for (var e = /** @type {Element | null} */ (n), i = 0; e && i < 3; e = e.parentElement, i++) {
    var cs = getComputedStyle(e);
    out.push([cs.outlineStyle, cs.outlineWidth, cs.outlineColor, cs.boxShadow, cs.backgroundColor, cs.borderTopColor,
      cs.borderBottomColor, cs.color, cs.textDecorationLine, i === 0 ? cs.transform : ''].join('|'));
  }
  return out.join('#');
}

/** The parts of the screen behind Start a run the keyboard reaches that look no different focused:
 * a line for each kind, at most 12, how many were tried, and how many could not be judged in this browser.
 * @returns {{rows: string[], tried: number, unjudged: number}} */
function focusLookAll() {
  var dlg = $('oneStartDialog');
  /** @type {{line: string, same: string, more: number}[]} */
  var rows = [];
  var tried = 0, unjudged = 0;
  var was = document.activeElement;
  var all = document.querySelectorAll(FOCUS_REACH);
  for (var i = 0; i < all.length && tried < 150; i++) {
    var n = /** @type {HTMLElement} */ (all[i]);
    if ((dlg && dlg.contains(n)) || n.closest('.tidy-bar, .notice, #ntList, [inert]') || !shownNow(n)) continue;
    var r = n.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    var before = focusLook(n);
    try { n.focus(/** @type {FocusOptions} */ (/** @type {any} */ ({ preventScroll: true, focusVisible: true }))); } catch (err) { continue; }
    if (document.activeElement !== n) continue;
    // A browser that will not show the focus as the keyboard would cannot be judged by it.
    if (!n.matches(':focus-visible')) { n.blur(); unjudged += 1; continue; }
    tried += 1;
    var after = focusLook(n);
    n.blur();
    if (after !== before) continue;
    var same = n.tagName + '|' + Array.prototype.slice.call(n.classList, 0, 2).join('.');
    var had = rows.filter(function (row) { return row.same === same; })[0];
    if (had) { had.more += 1; continue; }
    if (rows.length < 12) rows.push({ line: 'No sign of focus: ' + partSaid(n), same: same, more: 0 });
  }
  if (was instanceof HTMLElement) { try { was.focus({ preventScroll: true }); } catch (err) { /* it may have gone */ } }
  return { rows: rows.map(function (row) { return row.line + (row.more ? ', and ' + row.more + ' more like it' : ''); }), tried: tried, unjudged: unjudged };
}

if (tidyOn('focus_check') && TIDY.code && !FRAMED) {
  (function () {
    var row = briskRow('focusCheckRow', 'focus_check');
    if (!row) return;
    row.appendChild(el('p', 'brief-where-say', 'Find what on the screen behind shows no sign when the keyboard reaches it.'));
    var go = el('button', 'ctl small', 'Check the focus');
    go.type = 'button';
    go.id = 'focusCheckBtn';
    row.appendChild(go);
    var out = el('div', 'brisk-check');
    out.id = 'focusCheckOut';
    out.setAttribute('role', 'status');
    out.hidden = true;
    row.appendChild(out);
    var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
    if (!dlg) return;
    var d = dlg;
    new MutationObserver(function () { if (!d.open && !PRESS_ASIDE.on) { out.hidden = true; out.textContent = ''; } })
      .observe(d, { attributes: true, attributeFilter: ['open'] });
    go.addEventListener('click', function () {
      // The screen behind cannot take the focus while Start a run is open over it: set aside a moment, as the
      // screen is read, and open again with the brief as it was.
      PRESS_ASIDE.on = true;
      d.close();
      var got = focusLookAll();
      d.showModal();
      PRESS_ASIDE.on = false;
      go.focus();
      var found = got.rows;
      var where = screenName() + ' (' + location.pathname + ')';
      out.textContent = '';
      out.hidden = false;
      tidyUsed('focus_check', 'checked', location.pathname + ' ' + found.length + ' of ' + got.tried);
      if (!found.length) {
        out.appendChild(el('p', 'brisk-check-say', got.tried ? 'All ' + got.tried + ' parts the keyboard reaches on ' + where + ' show when they have the focus.'
          : got.unjudged ? 'This browser does not show the focus as the keyboard would when it is checked, so nothing could be judged. Check it in Chrome or Edge.'
          : 'Nothing on ' + where + ' could be reached with the keyboard to check.'));
        return;
      }
      out.appendChild(el('p', 'brisk-check-say', (found.length === 12 ? '12 or more' : String(found.length)) + ' of the ' + got.tried
        + ' parts the keyboard reaches on ' + where + (found.length === 1 ? ' shows' : ' show') + ' no sign of the focus:'));
      var ul = el('ul', 'brisk-check-list');
      found.forEach(function (f) { ul.appendChild(el('li', null, f.replace(/^No sign of focus: /, '').replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+/g, ''))); });
      out.appendChild(ul);
      var put = el('button', 'ctl small', 'Put it in the brief');
      put.type = 'button';
      put.addEventListener('click', function () {
        briskAdd(['What shows no sign of the focus on ' + where + ', in a window ' + window.innerWidth + ' by ' + window.innerHeight + ':']
          .concat(found.map(function (f) { return '- ' + f.replace(/^No sign of focus: /, ''); })).join('\n')
          + '\n\nGive each a visible focus (a ring of the accent colour on :focus-visible, kept apart from hover), and land it.');
        out.hidden = true;
      });
      out.appendChild(put);
    });
  }());
}

/* nudge_part */

/** What a nudge changes, each a step at a time: its name, the property, and the step in px. */
var NUDGES = [
  { key: 'room', said: 'Room inside', prop: 'padding', step: 4 },
  { key: 'around', said: 'Room around', prop: 'margin', step: 4 },
  { key: 'wide', said: 'Width', prop: 'width', step: 8 },
  { key: 'words', said: 'Words', prop: 'font-size', step: 1 }
];

/** The parts nudged, each with its style as it was, what it was in px, and the steps taken.
 * @type {{el: HTMLElement, style: string | null, said: string, from: Record<string, string>, steps: Record<string, number>, x: number, y: number}[]} */
var NUDGED = [];
var NUDGE = { now: -1 };

/** A part's size of one kind, read now, as CSS would write it. @param {Element} n @param {string} prop */
function nudgeRead(n, prop) {
  var cs = getComputedStyle(n);
  if (prop === 'padding') return [cs.paddingTop, cs.paddingRight, cs.paddingBottom, cs.paddingLeft].join(' ').replace(/^(\S+) \1 \1 \1$/, '$1').replace(/^(\S+) (\S+) \1 \2$/, '$1 $2');
  if (prop === 'margin') return [cs.marginTop, cs.marginRight, cs.marginBottom, cs.marginLeft].join(' ').replace(/^(\S+) \1 \1 \1$/, '$1').replace(/^(\S+) (\S+) \1 \2$/, '$1 $2');
  if (prop === 'width') return Math.round(n.getBoundingClientRect().width) + 'px';
  return cs.getPropertyValue(prop);
}

/** The part being nudged drawn as its steps say. @param {number} i */
function nudgeApply(i) {
  var p = NUDGED[i];
  if (!p) return;
  // Back to the part's own style first, so what is not nudged keeps what it had.
  if (p.style === null) p.el.removeAttribute('style'); else p.el.setAttribute('style', p.style);
  var cs = getComputedStyle(p.el);
  NUDGES.forEach(function (k) {
    var s = p.steps[k.key] || 0;
    if (!s) return;
    var d = s * k.step;
    if (k.prop === 'padding' || k.prop === 'margin') {
      var parts = String(p.from[k.key]).split(' ').map(function (v) { return parseFloat(v) || 0; });
      while (parts.length < 4) parts = parts.length === 1 ? [parts[0], parts[0], parts[0], parts[0]] : [parts[0], parts[1], parts[0], parts[1]];
      p.el.style.setProperty(k.prop, parts.map(function (v) { return Math.max(0, v + d) + 'px'; }).join(' '), 'important');
    } else if (k.prop === 'width') {
      p.el.style.setProperty('width', Math.max(8, parseFloat(p.from[k.key]) + d) + 'px', 'important');
      if (cs.display === 'inline') p.el.style.setProperty('display', 'inline-block', 'important');
    } else {
      p.el.style.setProperty(k.prop, Math.max(6, parseFloat(p.from[k.key]) + d) + 'px', 'important');
    }
  });
  if (p.x || p.y) p.el.style.setProperty('translate', p.x + 'px ' + p.y + 'px', 'important');
}

/** What was changed on each part, in words, for the brief. */
function nudgeChanges() {
  /** @type {string[]} */
  var out = [];
  NUDGED.forEach(function (p) {
    /** @type {string[]} */
    var said = [];
    NUDGES.forEach(function (k) {
      if (!p.steps[k.key]) return;
      said.push(k.said.toLowerCase() + ' (' + k.prop + ') from ' + p.from[k.key] + ' to ' + nudgeRead(p.el, k.prop));
    });
    if (p.x || p.y) said.push('moved ' + [p.x ? Math.abs(p.x) + ' px ' + (p.x > 0 ? 'right' : 'left') : '', p.y ? Math.abs(p.y) + ' px ' + (p.y > 0 ? 'down' : 'up') : '']
      .filter(Boolean).join(' and '));
    if (said.length) out.push(p.said + ': ' + said.join('; '));
  });
  return out;
}

/** A part's name for the bar, short. @param {Element} n */
function nudgeName(n) {
  var said = partSaid(n).replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+$/, '');
  return said.length > 70 ? said.slice(0, 70).replace(/\s+\S*$/, '') + '…' : said;
}

function nudgeBar() {
  var bar = $('tidyNudgeBar');
  if (!bar) return;
  var p = NUDGED[NUDGE.now];
  var say = bar.querySelector('.tidy-say');
  var tools = /** @type {HTMLElement | null} */ (bar.querySelector('.tidy-tools'));
  var n = nudgeChanges().length;
  var named = p ? nudgeName(p.el) : '';
  var stop = /…$/.test(named) ? ' ' : '. ';
  if (say) say.textContent = !p ? 'Press the part of the screen to nudge.'
    : 'Nudging ' + named
      + (n ? stop + n + (n === 1 ? ' part changed.' : ' parts changed.') : stop + 'Press another part to nudge it instead.');
  if (tools) tools.hidden = !p;
  NUDGES.forEach(function (k) {
    var v = bar.querySelector('[data-now="' + k.key + '"]');
    if (v && p) v.textContent = nudgeRead(p.el, k.prop);
  });
}

/** Take a part to nudge, or go back to one already taken. @param {HTMLElement} n */
function nudgeTake(n) {
  NUDGED.forEach(function (p) { p.el.classList.remove('tidy-nudged-now'); });
  var at = -1;
  NUDGED.forEach(function (p, i) { if (p.el === n) at = i; });
  if (at < 0) {
    /** @type {Record<string, string>} */
    var from = {};
    NUDGES.forEach(function (k) { from[k.key] = nudgeRead(n, k.prop); });
    NUDGED.push({ el: n, style: n.getAttribute('style'), said: partSaid(n), from: from, steps: {}, x: 0, y: 0 });
    at = NUDGED.length - 1;
  }
  NUDGE.now = at;
  n.classList.add('tidy-nudged-now');
  nudgeBar();
}

/** The screen put back as it was, and Start a run open again; with the changes written in when done.
 * @param {boolean} done */
function nudgeEnd(done) {
  var changed = done ? nudgeChanges() : [];
  NUDGED.forEach(function (p) {
    p.el.classList.remove('tidy-nudged-now');
    if (p.style === null) p.el.removeAttribute('style'); else p.el.setAttribute('style', p.style);
  });
  NUDGED = [];
  NUDGE.now = -1;
  document.documentElement.classList.remove('tidy-nudging');
  var bar = $('tidyNudgeBar');
  if (bar) bar.remove();
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (dlg && !dlg.open) dlg.showModal();
  if (!changed.length) { var b = $('nudgePartBtn'); if (b) b.focus(); return; }
  briskAdd(['Change the size and space of these parts on ' + screenName() + ' (' + location.pathname + '), in a window '
    + window.innerWidth + ' by ' + window.innerHeight + ', as they were nudged on the screen:']
    .concat(changed.map(function (c, i) { return (i + 1) + '. ' + c; }))
    .join('\n') + '\n\nMake each change in the part\'s own style (in its tokens where it has them), check it at 390 and 1440, and land it.');
  tidyUsed('nudge_part', 'started', location.pathname + ' ' + changed.length + ' nudged');
}

/** One step of one kind on the part being nudged. @param {string} key @param {number} by */
function nudgeStep(key, by) {
  var p = NUDGED[NUDGE.now];
  if (!p) return;
  if (key === 'x') p.x += by * 4;
  else if (key === 'y') p.y += by * 4;
  else p.steps[key] = (p.steps[key] || 0) + by;
  nudgeApply(NUDGE.now);
  nudgeBar();
}

function nudgeStart() {
  var dlg = /** @type {HTMLDialogElement | null} */ ($('oneStartDialog'));
  if (!dlg) return;
  dlg.close();
  document.documentElement.classList.add('tidy-nudging');
  var bar = el('div', 'point-at-bar tidy-bar');
  bar.id = 'tidyNudgeBar';
  bar.setAttribute('role', 'group');
  bar.setAttribute('aria-label', 'Nudge a part');
  var say = el('p', 'tidy-say', '');
  say.setAttribute('role', 'status');
  bar.appendChild(say);
  var tools = el('div', 'tidy-tools');
  tools.hidden = true;
  /** @param {string} key @param {string} said @param {string} less @param {string} more */
  var line = function (key, said, less, more) {
    var row = el('div', 'tidy-tool');
    row.appendChild(el('span', 'tidy-tool-name', said));
    var minus = el('button', 'ctl small', '−');
    minus.type = 'button';
    minus.setAttribute('aria-label', less);
    minus.title = less;
    minus.dataset.nudge = key;
    minus.dataset.by = '-1';
    var now = el('span', 'tidy-tool-now');
    now.dataset.now = key;
    var plus = el('button', 'ctl small', '+');
    plus.type = 'button';
    plus.setAttribute('aria-label', more);
    plus.title = more;
    plus.dataset.nudge = key;
    plus.dataset.by = '1';
    row.append(minus, now, plus);
    tools.appendChild(row);
  };
  line('room', 'Room inside', 'Less room inside', 'More room inside');
  line('around', 'Room around', 'Less room around', 'More room around');
  line('wide', 'Width', 'Narrower', 'Wider');
  line('words', 'Words', 'Smaller words', 'Bigger words');
  var move = el('div', 'tidy-tool tidy-move');
  move.appendChild(el('span', 'tidy-tool-name', 'Move'));
  [['x', -1, '←', 'Move left'], ['y', -1, '↑', 'Move up'], ['y', 1, '↓', 'Move down'], ['x', 1, '→', 'Move right']].forEach(function (m) {
    var b = el('button', 'ctl small', String(m[2]));
    b.type = 'button';
    b.setAttribute('aria-label', String(m[3]));
    b.title = String(m[3]);
    b.dataset.nudge = String(m[0]);
    b.dataset.by = String(m[1]);
    move.appendChild(b);
  });
  tools.appendChild(move);
  bar.appendChild(tools);
  tools.addEventListener('click', function (e) {
    var b = e.target instanceof Element ? e.target.closest('button[data-nudge]') : null;
    if (b instanceof HTMLElement) nudgeStep(String(b.dataset.nudge), Number(b.dataset.by));
  });
  var ends = el('div', 'tidy-ends');
  var done = el('button', 'ctl small primary', 'Done');
  done.type = 'button';
  done.addEventListener('click', function () { nudgeEnd(true); });
  var stop = el('button', 'ctl small', 'Cancel');
  stop.type = 'button';
  stop.addEventListener('click', function () { nudgeEnd(false); });
  ends.append(done, stop);
  bar.appendChild(ends);
  document.body.appendChild(bar);
  nudgeBar();
}

if (tidyOn('nudge_part') && TIDY.code && !FRAMED) {
  (function () {
    var row = briskRow('nudgePartRow', 'nudge_part');
    if (!row) return;
    row.appendChild(el('p', 'brief-where-say', 'Is it the size or the space? Nudge a part where it stands, and each change is written here in pixels.'));
    var go = el('button', 'ctl small', 'Nudge a part');
    go.type = 'button';
    go.id = 'nudgePartBtn';
    go.addEventListener('click', nudgeStart);
    row.appendChild(go);
    var nudging = function () { return document.documentElement.classList.contains('tidy-nudging'); };
    /** @param {Event} e */
    var outside = function (e) {
      var t = e.target instanceof Element ? e.target : null;
      return !!t && !t.closest('#tidyNudgeBar');
    };
    // The screen's own listeners hear nothing while parts are nudged; a press takes the part pressed.
    ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click', 'dblclick', 'auxclick', 'contextmenu', 'touchstart', 'touchend'].forEach(function (type) {
      window.addEventListener(type, function (e) {
        if (!nudging() || !outside(e)) return;
        e.stopImmediatePropagation();
        if (type !== 'touchstart' && type !== 'touchend') e.preventDefault();
        if (type !== 'click') return;
        var t = /** @type {Element} */ (e.target);
        var part = t.closest('button, a, input, select, textarea, label, img, svg, li, p, h1, h2, h3, h4, span, [class]');
        if (part instanceof HTMLElement && part !== document.body && part !== document.documentElement && !part.closest(CUT_SKIP)) nudgeTake(part);
      }, { capture: true, passive: false });
    });
    window.addEventListener('keydown', function (e) {
      if (!nudging()) return;
      if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); nudgeEnd(false); return; }
      var arrows = { ArrowLeft: ['x', -1], ArrowRight: ['x', 1], ArrowUp: ['y', -1], ArrowDown: ['y', 1] };
      var a = /** @type {Record<string, (string|number)[]>} */ (arrows)[e.key];
      var t = e.target instanceof Element ? e.target : null;
      if (a && NUDGE.now >= 0 && !(t && t.closest('input, textarea'))) {
        e.preventDefault();
        e.stopImmediatePropagation();
        nudgeStep(String(a[0]), Number(a[1]));
      }
    }, true);
  }());
}

/* ---------- night 66: rouh/build_fine.py ---------- */

/** @type {{on: string[], code: string, off: {name: string, title: string}[]}} */
var FINE = (function () {
  try {
    var node = document.getElementById('rouhBuildFine');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || ''), off: Array.isArray(got.off) ? got.off : [] };
  } catch (err) { return { on: [], code: '', off: [] }; }
}());

/** @param {string} name */
function fineOn(name) { return FINE.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function fineUsed(name, event, detail) {
  realFetch('/api/build-fine', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* brief_off */

/** What is switched off here, for a run's brief; "" when nothing is. */
function offWords() {
  if (!FINE.off.length) return '';
  return ['Switched off in this Rouh (a test world has every switch on until it is turned off there; to see the screen as it is here, '
    + 'turn these off in your world with `python manage.py feature_switch <name> off`):']
    .concat(FINE.off.map(function (s) { return '- ' + s.name + (s.title ? ': ' + s.title : ''); })).join('\n');
}

if (fineOn('brief_off') && FINE.code && !FRAMED) {
  (function () {
    var form = $('oneStartForm');
    if (!form) return;
    // Into the brief as it is sent: in capture, so before Start a run reads it.
    document.addEventListener('submit', function (e) {
      if (e.target !== form || spaceNow() !== FINE.code) return;
      var words = offWords();
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      if (!words || !box || !box.value.trim() || box.value.indexOf('Switched off in this Rouh') >= 0) return;
      box.value = box.value.replace(/\s+$/, '') + '\n\n' + words;
      fineUsed('brief_off', 'started', location.pathname + ' ' + FINE.off.length + ' off');
    }, true);
  }());
}

/* dead_press */

/** What can be pressed, as a press that should do something. */
var DEAD_PRESSABLE = 'button, [role="button"], [role="menuitem"], [role="tab"], a[href="#"], a[href=""]';
/** Where a press doing nothing is not looked for: the notices, the run's own tools, what floats over everything on purpose. */
var DEAD_SKIP = '#ntList, .notices, .nt-card, #oneStartDialog, .point-at-bar, .tidy-bar, .deft-bar, [role="tooltip"], .xterm, '
  + '[disabled], [aria-disabled="true"], [data-dead-ok], input, select, textarea, label';
/** How long a press has to show it did something. */
var DEAD_WAIT = 1500;

/** The press being watched (when it was, and whether anything came of it). @type {{at: number, did: boolean}} */
var DEAD = { at: 0, did: false };
/** What changes by itself (a meter, the orb, a clock) and what is asked every while (a poll): when each was last
 * seen with no press being watched. Only what is not one of them counts as a press doing something. */
var DEAD_BUSY = { parts: new WeakMap(), asks: new Map() };
/** How long something is taken as changing by itself after it last did, and a poll as polling. */
var DEAD_QUIET = 6000;
var DEAD_POLL = 90000;

/** Something asked of the server or another tab: counted only if it is not one asked every while anyway.
 * @param {string} what */
function deadAsk(what) {
  var now = Date.now();
  if (!DEAD.at) { DEAD_BUSY.asks.set(what, now); return; }
  var last = DEAD_BUSY.asks.get(what);
  if (last && now - last < DEAD_POLL && now - DEAD.at > 50) return;
  DEAD.did = true;
}

/** A part changed: counted only if neither it nor the parts around it change by themselves. @param {Element} n */
function deadChanged(n) {
  var now = Date.now();
  if (!DEAD.at) {
    for (var e = /** @type {Element | null} */ (n), i = 0; e && i < 3; e = e.parentElement, i++) DEAD_BUSY.parts.set(e, now);
    return;
  }
  for (var u = /** @type {Element | null} */ (n), j = 0; u && j < 3; u = u.parentElement, j++) {
    var last = DEAD_BUSY.parts.get(u);
    if (last && DEAD.at - last < DEAD_QUIET) return;
  }
  DEAD.did = true;
}

/** The address a request went to, without what changes every time. @param {any} u */
function deadWhere(u) {
  try { return new URL(String(u && u.url ? u.url : u), location.href).pathname; } catch (err) { return String(u); }
}

/** A press that did nothing, named once a button and a screen, with Fix it. @param {Element} b */
function deadSay(b) {
  var path = location.pathname;
  var said = partSaid(b);
  var key = 'rouh.deadPress.' + path + '|' + said.replace(/, \d+ by \d+ at -?\d+,-?\d+$/, '').slice(0, 160);
  try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, '1'); } catch (err) { /* said once in this page only */ }
  var name = String(/** @type {HTMLElement} */ (b).innerText || '').replace(/\s+/g, ' ').trim()
    || b.getAttribute('aria-label') || b.getAttribute('title') || 'a button';
  var brief = [
    'On a screen of Rouh\'s a button was pressed and nothing came of it: nothing near it on the screen changed, nothing new was asked of the server, and the screen did not move, for ' + (DEAD_WAIT / 1000) + ' seconds. The screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight + ':',
    '> - ' + said,
    '',
    'Find what this button is meant to do and make it do it (or say why it cannot, or take it away), check it at 390 and 1440, and land it.'
  ].join('\n');
  notify('That press did nothing.', {
    tone: 'warning', kind: 'dead_press',
    body: '"' + name.slice(0, 40) + '" on ' + screenName() + ' changed nothing when pressed. '
      + (FINE.code ? 'Fix it starts a run to make it work.' : 'Tell whoever looks after this Rouh.'),
    action: FINE.code ? {
      label: 'Fix it',
      run: function () { fineUsed('dead_press', 'fixed', path + ' ' + name.slice(0, 40)); deftStart(brief); }
    } : undefined,
    for: 15000
  });
}

if (fineOn('dead_press') && !FRAMED) {
  (function () {
    // Anything asked of the server, a tab or a copy counts as something done, unless it is asked every while anyway.
    var f = window.fetch;
    window.fetch = function (u) { deadAsk('fetch ' + deadWhere(u)); return f.apply(window, /** @type {any} */ (arguments)); };
    var xo = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function (m, u) { /** @type {any} */ (this).__deadWhere = deadWhere(u); return xo.apply(this, /** @type {any} */ (arguments)); };
    var xs = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.send = function () { deadAsk('xhr ' + (/** @type {any} */ (this).__deadWhere || '')); return xs.apply(this, /** @type {any} */ (arguments)); };
    var ws = WebSocket.prototype.send;
    WebSocket.prototype.send = function (d) {
      var kind = '';
      try { kind = String(JSON.parse(String(d)).type || ''); } catch (err) { kind = ''; }
      if (kind !== 'ping' && kind !== 'pong') deadAsk('ws ' + kind);
      return ws.apply(this, /** @type {any} */ (arguments));
    };
    var wo = window.open;
    window.open = function () { if (DEAD.at) DEAD.did = true; return wo.apply(window, /** @type {any} */ (arguments)); };
    // A press that opens the browser's own picker (the paperclip's file chooser, a date or a colour) did something,
    // though nothing of the page changes until a file is chosen: the dialog is the browser's, not the page's.
    var ic = HTMLInputElement.prototype.click;
    HTMLInputElement.prototype.click = function () { if (DEAD.at) DEAD.did = true; return ic.apply(this, /** @type {any} */ (arguments)); };
    var isp = HTMLInputElement.prototype.showPicker;
    if (isp) HTMLInputElement.prototype.showPicker = function () { if (DEAD.at) DEAD.did = true; return isp.apply(this, /** @type {any} */ (arguments)); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      var cw = navigator.clipboard.writeText;
      navigator.clipboard.writeText = function () { if (DEAD.at) DEAD.did = true; return cw.apply(navigator.clipboard, /** @type {any} */ (arguments)); };
    }
    // Always watching, so what changes by itself is known before a press is.
    new MutationObserver(function (list) {
      for (var i = 0; i < list.length; i++) {
        var t = list[i].target;
        var n = t instanceof Element ? t : t.parentElement;
        // A tip that goes at any press, and the notices, are not what a press did.
        if (!n || n.closest('#ntList, .notices, .nt-card, #firstTip, [role="tooltip"], .tooltip')) continue;
        deadChanged(n);
      }
    }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, characterData: true });
    document.addEventListener('click', function (e) {
      var t = e.target instanceof Element ? e.target : null;
      var b = t ? t.closest(DEAD_PRESSABLE) : null;
      if (!b || b.closest(DEAD_SKIP) || !e.isTrusted || DEAD.at) return;
      if (document.documentElement.classList.contains('tidy-nudging') || document.documentElement.classList.contains('sure-editing')) return;
      var pressed = b;
      var where = location.href;
      var focused = document.activeElement;
      DEAD.at = Date.now();
      DEAD.did = false;
      window.setTimeout(function () {
        var took = document.activeElement !== focused && document.activeElement !== pressed && document.activeElement !== document.body
          && !pressed.contains(document.activeElement);
        window.setTimeout(function () {
          var nothing = !DEAD.did && location.href === where && !took && pressed.isConnected;
          DEAD.at = 0;
          if (nothing && shownNow(pressed)) deadSay(pressed);
        }, DEAD_WAIT);
      }, 0);
    }, true);
  }());
}

/* colour_check */

/** The values of the screen's tokens that are colours, each as the browser draws it. @returns {string[]} */
function tokenColours() {
  /** @type {Set<string>} */
  var names = new Set();
  Array.prototype.forEach.call(document.styleSheets, function (/** @type {CSSStyleSheet} */ sheet) {
    var rules;
    try { rules = sheet.cssRules; } catch (err) { return; }
    /** @param {CSSRuleList} list */
    var walk = function (list) {
      Array.prototype.forEach.call(list, function (/** @type {any} */ r) {
        if (r.cssRules && !r.selectorText) { walk(r.cssRules); return; }
        if (!r.style || !/(^|,)\s*(:root|html|body)\b/.test(String(r.selectorText || ''))) return;
        for (var i = 0; i < r.style.length; i++) if (r.style[i].indexOf('--') === 0) names.add(r.style[i]);
      });
    };
    walk(rules);
  });
  var probe = document.createElement('span');
  probe.style.display = 'none';
  document.body.appendChild(probe);
  /** @type {Set<string>} */
  var out = new Set();
  names.forEach(function (n) {
    probe.style.color = '';
    probe.style.color = 'var(' + n + ')';
    var v = getComputedStyle(probe).color;
    // A token that is not a colour leaves the probe its default, the body's colour, which is a token too.
    if (v) out.add(colourKey(v));
  });
  probe.remove();
  return Array.from(out);
}

/** A colour as numbers, alpha last. @param {string} v @returns {number[] | null} */
function colourNums(v) {
  var m = /rgba?\(([^)]+)\)/.exec(v);
  if (!m) return null;
  var p = m[1].split(/[\s,/]+/).filter(Boolean).map(Number);
  if (p.length < 3) return null;
  return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1];
}

/** @param {string} v */
function colourKey(v) {
  var n = colourNums(v);
  return n ? n.map(function (x, i) { return i < 3 ? Math.round(x) : Math.round(x * 100) / 100; }).join(',') : v;
}

/** Whether a colour is near one of the tokens. @param {string} key @param {number[][]} toks */
function colourKnown(key, toks) {
  // A colour mixed from tokens (color-mix) is drawn as color(srgb ...): made of tokens, so it is one of them.
  if (/^color\(/.test(key)) return true;
  var n = colourNums('rgba(' + key + ')');
  if (!n) return true;
  if (n[3] === 0) return true;
  return toks.some(function (t) {
    return Math.abs(t[0] - n[0]) <= 2 && Math.abs(t[1] - n[1]) <= 2 && Math.abs(t[2] - n[2]) <= 2 && Math.abs(t[3] - n[3]) <= 0.03;
  });
}

/** The colours of the screen behind Start a run that are none of its tokens, most used first, at most 12.
 * @returns {{rows: {colour: string, where: string, what: string, more: number}[], tokens: number, looked: number}} */
function colourLookAll() {
  var dlg = $('oneStartDialog');
  var keys = tokenColours();
  var toks = /** @type {number[][]} */ (keys.map(function (k) { return colourNums('rgba(' + k + ')'); }).filter(Boolean));
  /** @type {Map<string, {colour: string, where: string, what: string, more: number}>} */
  var found = new Map();
  var looked = 0;
  var all = document.body.querySelectorAll('*');
  for (var i = 0; i < all.length && looked < 4000; i++) {
    var n = all[i];
    if ((dlg && dlg.contains(n)) || n.closest('svg, .xterm, iframe, canvas, video, .brisk-check, #ntList') || !shownNow(n)) continue;
    looked += 1;
    var cs = getComputedStyle(n);
    var hasWords = Array.prototype.some.call(n.childNodes, function (/** @type {Node} */ c) { return c.nodeType === 3 && String(c.nodeValue || '').trim(); });
    /** @type {[string, string][]} */
    var looks = [];
    if (hasWords) looks.push(['words', cs.color]);
    looks.push(['background', cs.backgroundColor]);
    if (parseFloat(cs.borderTopWidth) > 0 && cs.borderTopStyle !== 'none') looks.push(['border', cs.borderTopColor]);
    looks.forEach(function (l) {
      var k = colourKey(l[1]);
      if (colourKnown(k, toks)) return;
      var had = found.get(k);
      if (had) { had.more += 1; return; }
      found.set(k, { colour: l[1], where: partSaid(n), what: l[0], more: 0 });
    });
  }
  var rows = Array.from(found.values()).sort(function (a, b) { return b.more - a.more; }).slice(0, 12);
  return { rows: rows, tokens: keys.length, looked: looked };
}

if (fineOn('colour_check') && FINE.code && !FRAMED) {
  (function () {
    var row = briskRow('colourCheckRow', 'colour_check');
    if (!row) return;
    row.appendChild(el('p', 'brief-where-say', 'Find the colours on the screen behind that are none of its tokens.'));
    var go = el('button', 'ctl small', 'Check the colours');
    go.type = 'button';
    go.id = 'colourCheckBtn';
    row.appendChild(go);
    var out = el('div', 'brisk-check');
    out.id = 'colourCheckOut';
    out.setAttribute('role', 'status');
    out.hidden = true;
    row.appendChild(out);
    var dlg = $('oneStartDialog');
    if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    go.addEventListener('click', function () {
      var got = colourLookAll();
      var where = screenName() + ' (' + location.pathname + ')';
      out.textContent = '';
      out.hidden = false;
      fineUsed('colour_check', 'checked', location.pathname + ' ' + got.rows.length + ' of ' + got.tokens + ' tokens');
      if (!got.tokens) { out.appendChild(el('p', 'brisk-check-say', 'This screen has no colour tokens to check against.')); return; }
      if (!got.rows.length) {
        out.appendChild(el('p', 'brisk-check-say', 'Every colour of the ' + got.looked + ' parts on ' + where + ' is one of its ' + got.tokens + ' tokens.'));
        return;
      }
      out.appendChild(el('p', 'brisk-check-say', (got.rows.length === 12 ? '12 or more colours' : got.rows.length + (got.rows.length === 1 ? ' colour' : ' colours'))
        + ' on ' + where + (got.rows.length === 1 ? ' is' : ' are') + ' none of its tokens:'));
      var ul = el('ul', 'brisk-check-list fine-colours');
      got.rows.forEach(function (r) {
        var li = el('li', null, '');
        var sw = el('span', 'fine-swatch');
        sw.style.background = r.colour;
        sw.setAttribute('aria-hidden', 'true');
        li.appendChild(sw);
        li.appendChild(document.createTextNode(r.colour + ', as ' + r.what + (r.more ? ', on ' + (r.more + 1) + ' parts' : '') + ': '
          + r.where.replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+$/, '')));
        ul.appendChild(li);
      });
      out.appendChild(ul);
      var put = el('button', 'ctl small', 'Put it in the brief');
      put.type = 'button';
      put.addEventListener('click', function () {
        briskAdd(['Colours on ' + where + ' that are none of the screen\'s tokens (the custom properties on its root), in a window '
          + window.innerWidth + ' by ' + window.innerHeight + ':']
          .concat(got.rows.map(function (r) { return '- ' + r.colour + ' as ' + r.what + (r.more ? ' (' + (r.more + 1) + ' parts)' : '') + ': ' + r.where; }))
          .join('\n') + '\n\nUse the token each is meant to be (or add one, for both themes), check it at 390 and 1440, dark and light, and land it.');
        out.hidden = true;
      });
      out.appendChild(put);
    });
  }());
}

/* usual_lines */

/** Where the lines are kept: words the person typed, so a run's brief is never sent them (brief_kept). */
var LINES_KEY = 'rouh.usualLinesTyped';
var LINES_MOST = 12;

/** @returns {string[]} */
function linesKept() {
  try {
    var got = JSON.parse(localStorage.getItem(LINES_KEY) || '[]');
    return Array.isArray(got) ? got.filter(function (l) { return typeof l === 'string' && l.trim(); }).slice(0, LINES_MOST) : [];
  } catch (err) { return []; }
}

/** @param {string[]} lines */
function linesKeep(lines) {
  try { localStorage.setItem(LINES_KEY, JSON.stringify(lines.slice(0, LINES_MOST))); } catch (err) { /* this browser keeps nothing */ }
}

/** The line of the brief the caret is on, or the words selected. @param {HTMLTextAreaElement} box */
function lineAtCaret(box) {
  var v = box.value;
  var a = box.selectionStart || 0, b = box.selectionEnd || 0;
  if (b > a) return v.slice(a, b).replace(/\s+/g, ' ').trim();
  var start = v.lastIndexOf('\n', a - 1) + 1;
  var end = v.indexOf('\n', a);
  return v.slice(start, end < 0 ? v.length : end).trim();
}

if (fineOn('usual_lines') && FINE.code && !FRAMED) {
  (function () {
    var row = briskRow('usualLinesRow', 'usual_lines');
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (!row || !box) return;
    var brief = box;
    row.classList.add('fine-lines');
    var say = el('p', 'brief-where-say', '');
    say.id = 'usualLinesSay';
    var chips = el('div', 'fine-chips');
    chips.id = 'usualLines';
    chips.setAttribute('role', 'list');
    chips.setAttribute('aria-label', 'Your usual lines');
    var keep = el('button', 'ctl small', 'Keep this line');
    keep.type = 'button';
    keep.id = 'usualKeepBtn';
    keep.title = 'Keep the line the caret is on (or the words selected), to add to any brief later with one press';
    row.append(say, chips, keep);
    /** Where the caret was in the brief before a press here took the focus. */
    var at = { a: 0, b: 0 };
    brief.addEventListener('blur', function () { at.a = brief.selectionStart || 0; at.b = brief.selectionEnd || 0; });
    var draw = function () {
      var lines = linesKept();
      chips.textContent = '';
      say.textContent = lines.length ? 'Your usual lines. Press one to add it to the brief.'
        : 'Lines you write in many briefs can be kept: put the caret on one and press Keep this line.';
      lines.forEach(function (l, i) {
        var item = el('span', 'fine-chip');
        item.setAttribute('role', 'listitem');
        var add = el('button', 'fine-chip-add', l.length > 60 ? l.slice(0, 60).replace(/\s+\S*$/, '') + '…' : l);
        add.type = 'button';
        add.title = 'Add to the brief: ' + l;
        add.addEventListener('click', function () {
          var v = brief.value.replace(/\s+$/, '');
          brief.value = (v ? v + '\n' : '') + l + '\n';
          brief.dispatchEvent(new Event('input', { bubbles: true }));
          brief.focus();
          brief.setSelectionRange(brief.value.length, brief.value.length);
          fineUsed('usual_lines', 'added', String(i + 1) + ' of ' + lines.length);
        });
        var x = el('button', 'fine-chip-x', '×');
        x.type = 'button';
        x.setAttribute('aria-label', 'Forget the line: ' + l.slice(0, 60));
        x.title = 'Forget this line';
        x.addEventListener('click', function () {
          linesKeep(linesKept().filter(function (k) { return k !== l; }));
          draw();
          keep.focus();
        });
        item.append(add, x);
        chips.appendChild(item);
      });
      chips.hidden = !lines.length;
    };
    keep.addEventListener('click', function () {
      // The caret as it was before this press took the focus away from the brief.
      var was = { a: brief.selectionStart, b: brief.selectionEnd };
      brief.setSelectionRange(at.a, at.b);
      var l = lineAtCaret(brief).slice(0, 300);
      brief.setSelectionRange(was.a, was.b);
      if (!l) { say.textContent = 'Put the caret on a line of the brief first, then press Keep this line.'; return; }
      var lines = linesKept().filter(function (k) { return k !== l; });
      lines.unshift(l);
      linesKeep(lines);
      draw();
    });
    var dlg = $('oneStartDialog');
    if (dlg) new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) draw(); })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    draw();
  }());
}

/* ---------- night 67: rouh/build_neat.py ---------- */

/** @type {{on: string[], code: string, revision: string}} */
var NEAT = (function () {
  try {
    var node = document.getElementById('rouhBuildNeat');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || ''), revision: String(got.revision || '') };
  } catch (err) { return { on: [], code: '', revision: '' }; }
}());

/** @param {string} name */
function neatOn(name) { return NEAT.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function neatUsed(name, event, detail) {
  realFetch('/api/build-neat', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/* brief_version */

/** When this page was loaded, and the commit Rouh runs now as /healthz last said it ("" until asked). */
var NEAT_LOADED = new Date();
var NEAT_NOW = { revision: '', asked: 0 };

function neatAskNow() {
  NEAT_NOW.asked = Date.now();
  realFetch('/healthz', { cache: 'no-store', credentials: 'same-origin' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (said) { if (said && said.revision) NEAT_NOW.revision = String(said.revision); })
    .catch(function () { /* not known: the brief says only what the page knows */ });
}

/** Which version of Rouh the screen was, for a run's brief; "" when the page does not know its own. */
function versionWords() {
  var was = NEAT.revision;
  if (!was) return '';
  var at = NEAT_LOADED.toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  var head = 'Which version of Rouh the screen was: this page was loaded on ' + at + ', drawn from commit ' + was.slice(0, 12) + '.';
  var now = NEAT_NOW.revision;
  if (!now) return head + ' Whether Rouh has changed since could not be asked; compare that commit with main before changing anything.';
  if (now === was) return head + ' Rouh still runs that commit, so what was seen is what it draws now.';
  return head + ' Rouh runs commit ' + now.slice(0, 12) + ' now, a different one: the screen was older than what Rouh runs, '
    + 'so what was seen may already have changed. Look at it again on the newest code (`git log ' + was.slice(0, 12) + '..' + now.slice(0, 12) + '`) before changing anything.';
}

if (neatOn('brief_version') && NEAT.code && !FRAMED) {
  (function () {
    var form = $('oneStartForm');
    var dlg = $('oneStartDialog');
    if (!form) return;
    // Asked as Start a run opens, so the answer is there by the time it is sent.
    if (dlg) new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) neatAskNow(); })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    document.addEventListener('submit', function (e) {
      if (e.target !== form || spaceNow() !== NEAT.code) return;
      var words = versionWords();
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      if (!words || !box || !box.value.trim() || box.value.indexOf('Which version of Rouh the screen was') >= 0) return;
      box.value = box.value.replace(/\s+$/, '') + '\n\n' + words;
      neatUsed('brief_version', 'started', location.pathname + (NEAT_NOW.revision && NEAT_NOW.revision !== NEAT.revision ? ' older' : ' same'));
    }, true);
  }());
}

/* jumpy_screen */

/** The web's own mark for a screen that moves too much as it loads ("needs improvement" from 0.1). */
var JUMP_MARK = 0.1;
/** How long the screen has to hold still before what moved is said. */
var JUMP_SETTLE = 1500;
var JUMP = { path: '', score: 0, parts: /** @type {string[]} */ ([]), timer: 0 };

/** Said at most once a day. @param {number} score @param {string[]} parts */
function jumpSay(score, parts) {
  var path = location.pathname;
  // At most once a day, whichever screen: Rouh's screens share one frame, and what jumps on one jumps on most.
  var key = 'rouh.jumpyScreen';
  var day = new Date().toDateString();
  try { if (localStorage.getItem(key) === day) return; localStorage.setItem(key, day); } catch (err) { /* said in this page only */ }
  var shift = Math.round(score * 100) / 100;
  var brief = [
    'On a screen of Rouh\'s, parts moved by themselves after they were drawn, with nothing pressed: the browser measured a layout shift of '
      + shift + ' (the web\'s own mark for "needs improvement" is ' + JUMP_MARK + '). The screen said so:',
    '',
    '> On ' + screenName() + ' (' + path + '), in a window ' + window.innerWidth + ' by ' + window.innerHeight + ', these moved:',
  ].concat(parts.map(function (p) { return '> - ' + p; })).concat([
    '',
    'Make them hold still as the screen draws (keep room for what arrives late: a size on pictures, a height on what fills in), check it at 390 and 1440, and land it.'
  ]).join('\n');
  notify('This screen jumped as it drew.', {
    tone: 'warning', kind: 'jumpy_screen',
    body: 'Parts of ' + screenName() + ' moved by themselves after they were drawn (a shift of ' + shift + '). '
      + (NEAT.code ? 'Fix it starts a run to make them hold still.' : 'Tell whoever looks after this Rouh.'),
    action: NEAT.code ? {
      label: 'Fix it',
      run: function () { neatUsed('jumpy_screen', 'fixed', path + ' ' + shift); deftStart(brief); }
    } : undefined,
    for: 15000
  });
}

/** How a part moved, in words. @param {DOMRectReadOnly} a @param {DOMRectReadOnly} b */
function jumpMoved(a, b) {
  var dx = Math.round(b.x - a.x), dy = Math.round(b.y - a.y);
  /** @type {string[]} */
  var said = [];
  if (dy) said.push(Math.abs(dy) + ' px ' + (dy > 0 ? 'down' : 'up'));
  if (dx) said.push(Math.abs(dx) + ' px ' + (dx > 0 ? 'right' : 'left'));
  if (said.length) return 'moved ' + said.join(' and ');
  return 'changed size, from ' + Math.round(a.width) + ' by ' + Math.round(a.height) + ' to ' + Math.round(b.width) + ' by ' + Math.round(b.height);
}

if (neatOn('jumpy_screen') && !FRAMED && typeof PerformanceObserver === 'function'
    && (PerformanceObserver.supportedEntryTypes || []).indexOf('layout-shift') >= 0) {
  (function () {
    new PerformanceObserver(function (list) {
      list.getEntries().forEach(function (/** @type {any} */ e) {
        if (e.hadRecentInput) return;
        if (JUMP.path !== location.pathname) { JUMP.path = location.pathname; JUMP.score = 0; JUMP.parts = []; }
        JUMP.score += e.value;
        (e.sources || []).forEach(function (/** @type {any} */ s) {
          var n = s.node instanceof Element ? s.node : s.node && s.node.parentElement;
          // What floats over everything on purpose is not the screen moving.
          if (!n || n.closest('#ntList, .notices, .nt-card, [role="tooltip"], dialog')) return;
          var said = partSaid(n).replace(/, \d+ by \d+ at -?\d+,-?\d+$/, '')
            + ', ' + jumpMoved(s.previousRect, s.currentRect);
          if (JUMP.parts.length < 5 && JUMP.parts.indexOf(said) < 0) JUMP.parts.push(said);
        });
      });
      window.clearTimeout(JUMP.timer);
      JUMP.timer = window.setTimeout(function () {
        if (JUMP.score >= JUMP_MARK && JUMP.parts.length && JUMP.path === location.pathname) jumpSay(JUMP.score, JUMP.parts.slice());
      }, JUMP_SETTLE);
    }).observe({ type: 'layout-shift', buffered: true });
  }());
}

/* requests_check */

/** The screen's requests to Rouh since it opened, read from the browser's own timings.
 * @returns {{count: number, bytes: number, since: number, slow: {path: string, ms: number}[], big: {path: string, bytes: number}[], again: {path: string, times: number}[]}} */
function requestsLook() {
  var all = /** @type {PerformanceResourceTiming[]} */ (performance.getEntriesByType('resource'));
  /** @type {Map<string, number>} */
  var times = new Map();
  /** @type {{path: string, ms: number, bytes: number}[]} */
  var rows = [];
  var bytes = 0;
  all.forEach(function (e) {
    var u;
    try { u = new URL(e.name); } catch (err) { return; }
    if (u.origin !== location.origin) return;
    var path = (u.pathname + u.search).slice(0, 140);
    var b = e.transferSize || e.encodedBodySize || 0;
    bytes += b;
    times.set(path, (times.get(path) || 0) + 1);
    rows.push({ path: path, ms: Math.round(e.duration), bytes: b });
  });
  var slow = rows.slice().sort(function (a, b) { return b.ms - a.ms; }).filter(function (r) { return r.ms >= 300; }).slice(0, 5);
  var big = rows.slice().sort(function (a, b) { return b.bytes - a.bytes; }).filter(function (r) { return r.bytes >= 50 * 1024; }).slice(0, 5);
  /** @type {{path: string, times: number}[]} */
  var again = [];
  times.forEach(function (n, p) { if (n > 1) again.push({ path: p, times: n }); });
  again.sort(function (a, b) { return b.times - a.times; });
  return { count: rows.length, bytes: bytes, since: Math.round(performance.now() / 60000),
    slow: slow.map(function (r) { return { path: r.path, ms: r.ms }; }),
    big: big.map(function (r) { return { path: r.path, bytes: r.bytes }; }), again: again.slice(0, 5) };
}

/** @param {number} b */
function neatSize(b) { return b >= 1048576 ? (Math.round(b / 104857.6) / 10) + ' MB' : Math.max(1, Math.round(b / 1024)) + ' KB'; }

if (neatOn('requests_check') && NEAT.code && !FRAMED) {
  (function () {
    // The browser keeps 250 timings unless asked for more; a screen left open asks for more than that.
    try { performance.setResourceTimingBufferSize(2000); } catch (err) { /* the browser's own number holds */ }
    var row = briskRow('requestsCheckRow', 'requests_check');
    if (!row) return;
    row.appendChild(el('p', 'brief-where-say', 'See what the screen behind asked Rouh for since it opened: the slowest, the largest and what was asked again.'));
    var go = el('button', 'ctl small', 'Check the requests');
    go.type = 'button';
    go.id = 'requestsCheckBtn';
    row.appendChild(go);
    var out = el('div', 'brisk-check');
    out.id = 'requestsCheckOut';
    out.setAttribute('role', 'status');
    out.hidden = true;
    row.appendChild(out);
    var dlg = $('oneStartDialog');
    if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    go.addEventListener('click', function () {
      var got = requestsLook();
      var where = screenName() + ' (' + location.pathname + ')';
      out.textContent = '';
      out.hidden = false;
      neatUsed('requests_check', 'checked', location.pathname + ' ' + got.count + ' requests');
      var head = 'Since ' + where + ' opened' + (got.since ? ' ' + got.since + ' min ago' : '') + ', it asked Rouh for '
        + got.count + (got.count === 1 ? ' thing, ' : ' things, ') + neatSize(got.bytes) + ' in all.';
      out.appendChild(el('p', 'brisk-check-say', head));
      /** @type {string[]} */
      var lines = [head];
      /** @param {string} title @param {string[]} items */
      var part = function (title, items) {
        if (!items.length) return;
        out.appendChild(el('p', 'brisk-check-say neat-req-head', title));
        var ul = el('ul', 'brisk-check-list');
        items.forEach(function (t) { ul.appendChild(el('li', null, t)); });
        out.appendChild(ul);
        lines.push('', title);
        items.forEach(function (t) { lines.push('- ' + t); });
      };
      part('The slowest:', got.slow.map(function (r) { return r.path + ', ' + (r.ms >= 1000 ? (Math.round(r.ms / 100) / 10) + ' s' : r.ms + ' ms'); }));
      part('The largest:', got.big.map(function (r) { return r.path + ', ' + neatSize(r.bytes); }));
      part('Asked more than once:', got.again.map(function (r) { return r.path + ', ' + r.times + ' times'; }));
      if (!got.slow.length && !got.big.length && !got.again.length) {
        out.appendChild(el('p', 'brisk-check-say', 'Nothing took 300 ms or more, nothing was 50 KB or more, and nothing was asked twice.'));
        return;
      }
      var put = el('button', 'ctl small', 'Put it in the brief');
      put.type = 'button';
      put.addEventListener('click', function () {
        briskAdd('What ' + where + ' asked Rouh for, in a window ' + window.innerWidth + ' by ' + window.innerHeight + ':\n\n'
          + lines.join('\n') + '\n\nMake what is slow faster, what is large smaller, and ask once what is asked again, where each should be; then land it.');
        out.hidden = true;
      });
      out.appendChild(put);
    });
  }());
}

/* at_files */

/** @type {{files: string[] | null, asking: boolean, list: HTMLElement | null, shown: string[], at: number, from: number}} */
var ATF = { files: null, asking: false, list: null, shown: [], at: 0, from: -1 };

/** The files that fit the words after the at sign, at most 8: a name that starts with them first. @param {string} q */
function atMatch(q) {
  var all = ATF.files || [];
  var words = q.toLowerCase().split(/[\s/]+/).filter(Boolean);
  var last = words.length ? words[words.length - 1] : '';
  /** @type {{f: string, rank: number}[]} */
  var got = [];
  for (var i = 0; i < all.length && got.length < 400; i++) {
    var f = all[i], low = f.toLowerCase();
    if (!words.every(function (w) { return low.indexOf(w) >= 0; })) continue;
    var base = low.slice(low.lastIndexOf('/') + 1);
    got.push({ f: f, rank: (last && base.indexOf(last) === 0 ? 0 : base.indexOf(last) >= 0 ? 1 : 2) * 1000 + f.length });
  }
  return got.sort(function (a, b) { return a.rank - b.rank; }).slice(0, 8).map(function (g) { return g.f; });
}

function atClose() {
  if (ATF.list) ATF.list.hidden = true;
  ATF.from = -1;
  var box = $('oneStartBrief');
  if (box) box.removeAttribute('aria-activedescendant');
}

/** @param {HTMLTextAreaElement} box @param {string} f */
function atPick(box, f) {
  var v = box.value, caret = box.selectionStart || 0;
  var before = v.slice(0, ATF.from), after = v.slice(caret);
  box.value = before + f + (/^\s/.test(after) ? '' : ' ') + after;
  var at = before.length + f.length + 1;
  box.setSelectionRange(at, at);
  box.dispatchEvent(new Event('input', { bubbles: true }));
  atClose();
  box.focus();
  neatUsed('at_files', 'named', f);
}

/** @param {HTMLTextAreaElement} box */
function atDraw(box) {
  var list = ATF.list;
  if (!list) return;
  var before = box.value.slice(0, box.selectionStart || 0);
  var m = /(^|\s)@([\w.\/-]*)$/.exec(before);
  if (!m || spaceNow() !== NEAT.code) { atClose(); return; }
  ATF.from = before.length - m[2].length - 1;
  if (!ATF.files) {
    list.textContent = '';
    list.appendChild(el('div', 'slash-none', 'Reading the files of Rouh\'s code…'));
    list.hidden = false;
    if (!ATF.asking) {
      ATF.asking = true;
      realFetch('/api/build-neat/files', { credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : { files: [] }; })
        .then(function (got) { ATF.files = Array.isArray(got.files) ? got.files : []; })
        .catch(function () { ATF.files = []; })
        .then(function () { ATF.asking = false; if (ATF.from >= 0) atDraw(box); });
    }
    return;
  }
  ATF.shown = atMatch(m[2]);
  ATF.at = 0;
  list.textContent = '';
  if (!ATF.shown.length) {
    list.appendChild(el('div', 'slash-none', m[2] ? 'No file of Rouh\'s code has "' + m[2] + '" in its path.' : 'No files to name.'));
  }
  ATF.shown.forEach(function (f, i) {
    var item = el('div', 'slash-item neat-at-item' + (i === 0 ? ' on' : ''), '');
    item.id = 'neatAt' + i;
    item.setAttribute('role', 'option');
    item.setAttribute('aria-selected', i === 0 ? 'true' : 'false');
    var slash = f.lastIndexOf('/');
    item.append(el('span', 'neat-at-name', f.slice(slash + 1)), el('span', 'slash-says neat-at-dir', slash > 0 ? f.slice(0, slash) : ''));
    item.addEventListener('mousedown', function (e) { e.preventDefault(); atPick(box, f); });
    list.appendChild(item);
  });
  list.hidden = false;
  if (ATF.shown.length) box.setAttribute('aria-activedescendant', 'neatAt0');
}

/** @param {number} step */
function atMove(step) {
  var list = ATF.list;
  if (!list || !ATF.shown.length) return;
  ATF.at = (ATF.at + step + ATF.shown.length) % ATF.shown.length;
  list.querySelectorAll('.neat-at-item').forEach(function (n, i) {
    n.classList.toggle('on', i === ATF.at);
    n.setAttribute('aria-selected', i === ATF.at ? 'true' : 'false');
  });
  var on = list.querySelector('.neat-at-item.on');
  if (on) on.scrollIntoView({ block: 'nearest' });
  var box = $('oneStartBrief');
  if (box) box.setAttribute('aria-activedescendant', 'neatAt' + ATF.at);
}

if (neatOn('at_files') && NEAT.code && !FRAMED) {
  (function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (!box || !box.parentNode) return;
    var brief = box;
    var list = el('div', 'neat-at-list');
    list.id = 'neatAtList';
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', 'Files of Rouh\'s code');
    list.hidden = true;
    brief.parentNode.insertBefore(list, brief.nextSibling);
    ATF.list = list;
    brief.setAttribute('aria-controls', 'neatAtList');
    brief.addEventListener('input', function () { atDraw(brief); });
    brief.addEventListener('click', function () { atDraw(brief); });
    brief.addEventListener('blur', function () { window.setTimeout(atClose, 150); });
    brief.addEventListener('keydown', function (e) {
      if (list.hidden) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); e.stopPropagation(); atMove(e.key === 'ArrowDown' ? 1 : -1); return; }
      if ((e.key === 'Enter' || e.key === 'Tab') && ATF.shown.length && !e.shiftKey && !e.metaKey && !e.ctrlKey) {
        e.preventDefault(); e.stopPropagation(); atPick(brief, ATF.shown[ATF.at]); return;
      }
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); atClose(); }
    }, true);
    var dlg = $('oneStartDialog');
    if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) atClose(); })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
  }());
}

/* ---------- night 68: rouh/build_crisp.py ---------- */

/** @type {{on: string[], code: string}} */
var CRISP = (function () {
  try {
    var node = document.getElementById('rouhBuildCrisp');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function crispOn(name) { return CRISP.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function crispUsed(name, event, detail) {
  realFetch('/api/build-crisp', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A row of Start a run under the brief, shown only while the run is on Rouh's code. @param {string} id @param {string} [sw] its gene's switch */
function crispRow(id, sw) {
  var box = $('oneStartBrief');
  var dlg = $('oneStartDialog');
  if (!box || !dlg) return null;
  var row = el('div', 'brief-where brisk-row');
  row.id = id;
  // Every one of these is a Creator-only gene's: purple on the Creator Rouh (`rouh/creator_marks.py`).
  if (sw) row.setAttribute('data-creator-key', 'switch:' + sw);
  row.hidden = true;
  var at = box.closest('.field, label') || box;
  if (!at.parentNode) return null;
  var after = $('pointAtRow') && $('pointAtRow').parentNode === at.parentNode ? $('pointAtRow') : at;
  at.parentNode.insertBefore(row, /** @type {Element} */ (after).nextSibling);
  var draw = function () { row.hidden = spaceNow() !== CRISP.code; };
  new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) { draw(); window.setTimeout(draw, 400); } })
    .observe(dlg, { attributes: true, attributeFilter: ['open'] });
  var pick = $('oneStartSpace');
  if (pick) pick.addEventListener('change', draw);
  return row;
}

/** Start a run on Rouh's code with this brief written. @param {string} brief */
function crispStart(brief) {
  oneStartOpen({ brief: brief, space: CRISP.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

/* brief_stuck */

/** A frame the screen took this long or longer to draw is a moment it could not answer a press. */
var STUCK_MARK = 200;
/** The moments kept, per screen's path: the longest few. @type {{path: string, at: number, ms: number, blocked: number, what: string}[]} */
var STUCK = [];
/** When Start a run last opened: what it does itself is not the screen's. */
var STUCK_OPENED = { at: 0 };

/** Which script held a frame, in words. @param {any} e */
function stuckWhat(e) {
  var scripts = Array.isArray(e.scripts) ? e.scripts.slice() : [];
  scripts.sort(function (/** @type {any} */ a, /** @type {any} */ b) { return (b.duration || 0) - (a.duration || 0); });
  var s = scripts[0];
  if (!s) return 'no script of the page\'s own: the browser\'s style, layout or painting';
  var src = String(s.sourceURL || '');
  try { if (src) src = new URL(src).pathname; } catch (err) { /* kept as said */ }
  src = src.replace(/\.[0-9a-f]{8,}\.js$/, '.js');
  var fn = s.sourceFunctionName ? s.sourceFunctionName + '()' : 'its top level';
  var by = s.invoker ? ', started by ' + String(s.invoker).slice(0, 60) : '';
  return (src || 'a script with no file') + ', ' + fn + ' for ' + Math.round(s.duration || 0) + ' ms' + by;
}

/** The moments this screen stuck, for a run's brief; "" when it never did. */
function stuckWords() {
  var path = location.pathname;
  var here = STUCK.filter(function (s) { return s.path === path; });
  if (!here.length) return '';
  here.sort(function (a, b) { return b.ms - a.ms; });
  return ['When the screen stuck: ' + screenName() + ' (' + path + ') took ' + STUCK_MARK + ' ms or more to draw a frame '
    + here.length + (here.length === 1 ? ' time' : ' times') + ' (the browser\'s long animation frames), so a press then waited. The longest:']
    .concat(here.slice(0, 5).map(function (s) {
      return '- ' + s.ms + ' ms' + (s.blocked ? ' (' + s.blocked + ' ms of it blocking)' : '') + ', '
        + Math.round(s.at / 1000) + ' s after the page opened: ' + s.what;
    })).join('\n');
}

if (crispOn('brief_stuck') && CRISP.code && !FRAMED && typeof PerformanceObserver === 'function'
    && (PerformanceObserver.supportedEntryTypes || []).indexOf('long-animation-frame') >= 0) {
  (function () {
    new PerformanceObserver(function (list) {
      list.getEntries().forEach(function (/** @type {any} */ e) {
        if (e.duration < STUCK_MARK) return;
        // What Start a run does as it opens is not the screen behind.
        if (STUCK_OPENED.at && e.startTime >= STUCK_OPENED.at - 50) return;
        STUCK.push({ path: location.pathname, at: Math.round(e.startTime), ms: Math.round(e.duration),
          blocked: Math.round(e.blockingDuration || 0), what: stuckWhat(e) });
        if (STUCK.length > 60) { STUCK.sort(function (a, b) { return b.ms - a.ms; }); STUCK.length = 40; }
      });
    }).observe({ type: 'long-animation-frame', buffered: true });
    var form = $('oneStartForm');
    var dlg = $('oneStartDialog');
    if (!form) return;
    if (dlg) new MutationObserver(function () {
      STUCK_OPENED.at = (/** @type {HTMLDialogElement} */ (dlg)).open ? performance.now() : 0;
    }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
    document.addEventListener('submit', function (e) {
      if (e.target !== form || spaceNow() !== CRISP.code) return;
      var words = stuckWords();
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      if (!words || !box || !box.value.trim() || box.value.indexOf('When the screen stuck: ') >= 0) return;
      box.value = box.value.replace(/\s+$/, '') + '\n\n' + words;
      crispUsed('brief_stuck', 'started', location.pathname + ' ' + words.split('\n').length + ' lines');
    }, true);
  }());
}

/* heavy_screen */

/** More parts than this, and a screen is heavy: every press and every change then costs more. */
var HEAVY_MARK = 15000;
/** How often the screen is counted. */
var HEAVY_EVERY = 20000;

/** The parts that hold the most of the screen, each the narrowest part holding a large share.
 * @param {number} all @returns {{where: string, parts: number}[]} */
function heavyParts(all) {
  /** @type {{n: Element, parts: number}[]} */
  var big = [];
  document.querySelectorAll('body [id], body main, body section, body ul, body ol').forEach(function (n) {
    var parts = n.getElementsByTagName('*').length;
    if (parts >= all * 0.2) big.push({ n: n, parts: parts });
  });
  // The narrowest: a part is left out when a part inside it holds most of what it holds.
  var narrow = big.filter(function (b) {
    return !big.some(function (o) { return o !== b && b.n.contains(o.n) && o.parts >= b.parts * 0.6; });
  });
  narrow.sort(function (a, b) { return b.parts - a.parts; });
  return narrow.slice(0, 3).map(function (b) {
    return { where: partSaid(b.n).replace(/, \d+ by \d+ at -?\d+,-?\d+$/, ''), parts: b.parts };
  });
}

/** Said at most once a day. @param {number} all */
function heavySay(all) {
  var key = 'rouh.heavyScreen';
  var day = new Date().toDateString();
  try { if (localStorage.getItem(key) === day) return; localStorage.setItem(key, day); } catch (err) { /* said in this page only */ }
  var path = location.pathname;
  var parts = heavyParts(all);
  var mins = Math.round(performance.now() / 60000);
  var count = all.toLocaleString('en-GB');
  var brief = [
    'A screen of Rouh\'s has grown too heavy: ' + screenName() + ' (' + path + ') holds ' + count + ' parts (elements), '
      + 'past the ' + HEAVY_MARK.toLocaleString('en-GB') + ' Rouh marks as heavy, ' + mins + ' min after it opened, in a window '
      + window.innerWidth + ' by ' + window.innerHeight + '. Every press, every change and every new message costs more on a screen this size, most on a phone.',
    '',
    'The parts that hold the most:'
  ].concat(parts.map(function (p) { return '- ' + p.where + ': ' + p.parts.toLocaleString('en-GB') + ' parts'; })).concat([
    '',
    'Draw only what is in view or near it (or fold what is far away), keep what is not seen out of the page, check it at 390 and 1440, and land it.'
  ]).join('\n');
  notify('This screen has grown heavy.', {
    tone: 'warning', kind: 'heavy_screen',
    body: screenName() + ' now holds ' + count + ' parts, which makes it slower to use, most on a phone. '
      + 'Fix it starts a run to make it lighter.',
    action: {
      label: 'Fix it',
      run: function () { crispUsed('heavy_screen', 'fixed', path + ' ' + all + ' parts'); crispStart(brief); }
    },
    for: 15000
  });
}

if (crispOn('heavy_screen') && CRISP.code && !FRAMED) {
  (function () {
    var look = function () {
      if (document.hidden) return;
      var all = document.getElementsByTagName('*').length;
      if (all > HEAVY_MARK) heavySay(all);
    };
    window.setTimeout(look, 8000);
    window.setInterval(look, HEAVY_EVERY);
  }());
}

/* type_check */

/** The type of the words on the screen behind Start a run: each size, weight and font, counted.
 * @returns {{rows: {size: number, weight: string, font: string, count: number, where: string}[], small: {size: number, where: string, count: number}[], strange: {font: string, where: string, count: number}[], body: string, looked: number}} */
function typeLookAll() {
  var dlg = $('oneStartDialog');
  var body = String(getComputedStyle(document.body).fontFamily || '');
  var bodyFirst = body.split(',')[0].trim().replace(/["']/g, '').toLowerCase();
  // Code and emoji have fonts of their own on purpose.
  var monoish = /mono|menlo|consolas|courier|sfmono|emoji/i;
  /** @type {Map<string, {size: number, weight: string, font: string, count: number, where: string}>} */
  var found = new Map();
  /** @type {Map<number, {size: number, where: string, count: number}>} */
  var small = new Map();
  /** @type {Map<string, {font: string, where: string, count: number}>} */
  var strange = new Map();
  var looked = 0;
  var all = document.body.querySelectorAll('*');
  for (var i = 0; i < all.length && looked < 4000; i++) {
    var n = all[i];
    if ((dlg && dlg.contains(n)) || n.closest('svg, .xterm, iframe, canvas, video, .brisk-check, #ntList') || !shownNow(n)) continue;
    var hasWords = Array.prototype.some.call(n.childNodes, function (/** @type {Node} */ c) { return c.nodeType === 3 && String(c.nodeValue || '').trim(); });
    if (!hasWords) continue;
    looked += 1;
    var cs = getComputedStyle(n);
    var size = Math.round(parseFloat(cs.fontSize) * 10) / 10;
    var weight = String(cs.fontWeight);
    var first = String(cs.fontFamily || '').split(',')[0].trim().replace(/["']/g, '');
    var key = size + '|' + weight + '|' + first;
    var had = found.get(key);
    if (had) had.count += 1;
    else found.set(key, { size: size, weight: weight, font: first, count: 1, where: partSaid(n) });
    if (size < 12) {
      var s = small.get(size);
      if (s) s.count += 1; else small.set(size, { size: size, where: partSaid(n), count: 1 });
    }
    if (first.toLowerCase() !== bodyFirst && !monoish.test(first)) {
      var f = strange.get(first);
      if (f) f.count += 1; else strange.set(first, { font: first, where: partSaid(n), count: 1 });
    }
  }
  var rows = Array.from(found.values()).sort(function (a, b) { return b.size - a.size || b.count - a.count; });
  return { rows: rows, small: Array.from(small.values()).sort(function (a, b) { return a.size - b.size; }),
    strange: Array.from(strange.values()).sort(function (a, b) { return b.count - a.count; }), body: bodyFirst, looked: looked };
}

/** A part, without where it sits on the screen. @param {string} w */
function typeWhere(w) { return w.replace(/ \([^()]*\), \d+ by \d+ at -?\d+,-?\d+$/, '').replace(/, \d+ by \d+ at -?\d+,-?\d+$/, ''); }

if (crispOn('type_check') && CRISP.code && !FRAMED) {
  (function () {
    var row = crispRow('typeCheckRow', 'type_check');
    if (!row) return;
    row.appendChild(el('p', 'brief-where-say', 'See every size, weight and font of the words on the screen behind, with what is too small to read.'));
    var go = el('button', 'ctl small', 'Check the type');
    go.type = 'button';
    go.id = 'typeCheckBtn';
    row.appendChild(go);
    var out = el('div', 'brisk-check');
    out.id = 'typeCheckOut';
    out.setAttribute('role', 'status');
    out.hidden = true;
    row.appendChild(out);
    var dlg = $('oneStartDialog');
    if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    go.addEventListener('click', function () {
      var got = typeLookAll();
      var where = screenName() + ' (' + location.pathname + ')';
      out.textContent = '';
      out.hidden = false;
      var sizes = Array.from(new Set(got.rows.map(function (r) { return r.size; }))).sort(function (a, b) { return b - a; });
      crispUsed('type_check', 'checked', location.pathname + ' ' + sizes.length + ' sizes, ' + got.small.length + ' small');
      if (!got.rows.length) { out.appendChild(el('p', 'brisk-check-say', 'There are no words on ' + where + ' to check.')); return; }
      var head = 'The words on ' + where + ' come in ' + sizes.length + (sizes.length === 1 ? ' size' : ' sizes') + ' ('
        + sizes.map(function (s) { return s + ' px'; }).join(', ') + ') and ' + got.rows.length + ' looks of size, weight and font, in '
        + got.looked + ' parts.';
      /** @type {string[]} */
      var lines = [head];
      out.appendChild(el('p', 'brisk-check-say', head));
      /** @param {string} title @param {string[]} items */
      var part = function (title, items) {
        if (!items.length) return;
        out.appendChild(el('p', 'brisk-check-say neat-req-head', title));
        var ul = el('ul', 'brisk-check-list');
        items.forEach(function (t) { ul.appendChild(el('li', null, t)); });
        out.appendChild(ul);
        lines.push('', title);
        items.forEach(function (t) { lines.push('- ' + t); });
      };
      part('Too small to read well (under 12 px):', got.small.map(function (s) {
        return s.size + ' px, on ' + s.count + (s.count === 1 ? ' part' : ' parts') + ', such as ' + typeWhere(s.where);
      }));
      part('Not the screen\'s own font (' + got.body + '):', got.strange.slice(0, 6).map(function (f) {
        return f.font + ', on ' + f.count + (f.count === 1 ? ' part' : ' parts') + ', such as ' + typeWhere(f.where);
      }));
      part('Every look, largest first:', got.rows.slice(0, 14).map(function (r) {
        return r.size + ' px, weight ' + r.weight + ', ' + r.font + ': ' + r.count + (r.count === 1 ? ' part' : ' parts');
      }).concat(got.rows.length > 14 ? [(got.rows.length - 14) + ' more looks, each on fewer parts'] : []));
      var put = el('button', 'ctl small', 'Put it in the brief');
      put.type = 'button';
      put.addEventListener('click', function () {
        briskAdd('The type on ' + where + ', in a window ' + window.innerWidth + ' by ' + window.innerHeight + ':\n\n'
          + lines.join('\n') + '\n\nBring the sizes to the screen\'s own scale, nothing under 12 px for words people read, and its own font; check it at 390 and 1440, and land it.');
        out.hidden = true;
      });
      out.appendChild(put);
    });
  }());
}

/* bang_genes */

/** @type {{genes: {key: string, name: string, what: string, files: string[], more: number}[] | null, asking: boolean, list: HTMLElement | null, shown: {key: string, name: string, what: string, files: string[], more: number}[], at: number, from: number}} */
var BANG = { genes: null, asking: false, list: null, shown: [], at: 0, from: -1 };

/** The genes that fit the words after the !, at most 8: a name that starts with them first. @param {string} q */
function bangMatch(q) {
  var all = BANG.genes || [];
  var words = q.toLowerCase().split(/\s+/).filter(Boolean);
  /** @type {{g: any, rank: number}[]} */
  var got = [];
  all.forEach(function (g) {
    var hay = (g.name + ' ' + g.key).toLowerCase();
    if (!words.every(function (w) { return hay.indexOf(w) >= 0; })) return;
    var name = g.name.toLowerCase();
    var first = words[0] || '';
    got.push({ g: g, rank: (first && name.indexOf(first) === 0 ? 0 : first && (' ' + name).indexOf(' ' + first) >= 0 ? 1 : 2) * 1000 + g.name.length });
  });
  return got.sort(function (a, b) { return a.rank - b.rank; }).slice(0, 8).map(function (x) { return x.g; });
}

function bangClose() {
  if (BANG.list) BANG.list.hidden = true;
  BANG.from = -1;
  var box = $('oneStartBrief');
  if (box) box.removeAttribute('aria-activedescendant');
}

/** @param {HTMLTextAreaElement} box @param {{key: string, name: string, what: string, files: string[], more: number}} g */
function bangPick(box, g) {
  var v = box.value, caret = box.selectionStart || 0;
  var before = v.slice(0, BANG.from), after = v.slice(caret);
  var said = 'the gene "' + g.name + '" (' + g.key + ')';
  box.value = before + said + (/^\s/.test(after) ? '' : ' ') + after;
  var at = before.length + said.length + 1;
  // Its files go at the end of the brief, once, so the run starts where the gene is.
  if (g.files.length && box.value.indexOf('Gene ' + g.key + ' owns') < 0) {
    box.value = box.value.replace(/\s+$/, '') + '\n\nGene ' + g.key + ' owns ' + g.files.join(', ')
      + (g.more ? ' and ' + g.more + ' more (rouh/genes/owners.json)' : '') + '; its commit ends with "Gene: ' + g.key + '".';
  }
  box.setSelectionRange(at, at);
  box.dispatchEvent(new Event('input', { bubbles: true }));
  bangClose();
  box.focus();
  crispUsed('bang_genes', 'named', g.key);
}

/** @param {HTMLTextAreaElement} box */
function bangDraw(box) {
  var list = BANG.list;
  if (!list) return;
  var before = box.value.slice(0, box.selectionStart || 0);
  var m = /(^|\s)!([\w'-]*(?: [\w'-]+){0,3})$/.exec(before);
  if (!m || spaceNow() !== CRISP.code) { bangClose(); return; }
  BANG.from = before.length - m[2].length - 1;
  if (!BANG.genes) {
    list.textContent = '';
    list.appendChild(el('div', 'slash-none', 'Reading Rouh\'s genes…'));
    list.hidden = false;
    if (!BANG.asking) {
      BANG.asking = true;
      realFetch('/api/build-crisp/genes', { credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : { genes: [] }; })
        .then(function (got) { BANG.genes = Array.isArray(got.genes) ? got.genes : []; })
        .catch(function () { BANG.genes = []; })
        .then(function () { BANG.asking = false; if (BANG.from >= 0) bangDraw(box); });
    }
    return;
  }
  BANG.shown = bangMatch(m[2]);
  BANG.at = 0;
  list.textContent = '';
  if (!BANG.shown.length) {
    // Words that fit no gene: the ! was most likely only an !, so the list goes away after a word.
    if (/\s$/.test(m[2]) || m[2].split(' ').length > 1) { bangClose(); return; }
    list.appendChild(el('div', 'slash-none', m[2] ? 'No gene of Rouh\'s has "' + m[2] + '" in its name.' : 'No genes to name.'));
  }
  BANG.shown.forEach(function (g, i) {
    var item = el('div', 'slash-item neat-at-item' + (i === 0 ? ' on' : ''), '');
    item.id = 'crispBang' + i;
    item.setAttribute('role', 'option');
    item.setAttribute('aria-selected', i === 0 ? 'true' : 'false');
    item.append(el('span', 'crisp-bang-name', g.name), el('span', 'slash-says neat-at-dir', g.key));
    item.addEventListener('mousedown', function (e) { e.preventDefault(); bangPick(box, g); });
    list.appendChild(item);
  });
  list.hidden = false;
  if (BANG.shown.length) box.setAttribute('aria-activedescendant', 'crispBang0');
}

/** @param {number} step */
function bangMove(step) {
  var list = BANG.list;
  if (!list || !BANG.shown.length) return;
  BANG.at = (BANG.at + step + BANG.shown.length) % BANG.shown.length;
  list.querySelectorAll('.neat-at-item').forEach(function (n, i) {
    n.classList.toggle('on', i === BANG.at);
    n.setAttribute('aria-selected', i === BANG.at ? 'true' : 'false');
  });
  var on = list.querySelector('.neat-at-item.on');
  if (on) on.scrollIntoView({ block: 'nearest' });
  var box = $('oneStartBrief');
  if (box) box.setAttribute('aria-activedescendant', 'crispBang' + BANG.at);
}

if (crispOn('bang_genes') && CRISP.code && !FRAMED) {
  (function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (!box || !box.parentNode) return;
    var brief = box;
    var list = el('div', 'neat-at-list');
    list.id = 'crispBangList';
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', 'Rouh\'s genes');
    list.hidden = true;
    brief.parentNode.insertBefore(list, brief.nextSibling);
    BANG.list = list;
    brief.addEventListener('input', function () { bangDraw(brief); });
    brief.addEventListener('click', function () { bangDraw(brief); });
    brief.addEventListener('blur', function () { window.setTimeout(bangClose, 150); });
    brief.addEventListener('keydown', function (e) {
      if (list.hidden) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); e.stopPropagation(); bangMove(e.key === 'ArrowDown' ? 1 : -1); return; }
      if ((e.key === 'Enter' || e.key === 'Tab') && BANG.shown.length && !e.shiftKey && !e.metaKey && !e.ctrlKey) {
        e.preventDefault(); e.stopPropagation(); bangPick(brief, BANG.shown[BANG.at]); return;
      }
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); bangClose(); }
    }, true);
    var dlg = $('oneStartDialog');
    if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) bangClose(); })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
  }());
}

/* ---------- night 69: rouh/build_sharp.py ---------- */

/** @type {{on: string[], code: string}} */
var SHARP = (function () {
  try {
    var node = document.getElementById('rouhBuildSharp');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return { on: Array.isArray(got.on) ? got.on : [], code: String(got.code || '') };
  } catch (err) { return { on: [], code: '' }; }
}());

/** @param {string} name */
function sharpOn(name) { return SHARP.on.indexOf(name) >= 0; }

/** One of them used: counted by the server. @param {string} name @param {string} event @param {string} detail */
function sharpUsed(name, event, detail) {
  realFetch('/api/build-sharp', { method: 'POST', keepalive: true, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ switch: name, event: event, detail: String(detail || '').slice(0, 120) }) }).catch(function () {});
}

/** A row of Start a run under the brief, shown only while the run is on Rouh's code. @param {string} id @param {string} [sw] its gene's switch */
function sharpRow(id, sw) {
  var box = $('oneStartBrief');
  var dlg = $('oneStartDialog');
  if (!box || !dlg) return null;
  var row = el('div', 'brief-where brisk-row');
  row.id = id;
  // Every one of these is a Creator-only gene's: purple on the Creator Rouh (`rouh/creator_marks.py`).
  if (sw) row.setAttribute('data-creator-key', 'switch:' + sw);
  row.hidden = true;
  var at = box.closest('.field, label') || box;
  if (!at.parentNode) return null;
  var after = $('pointAtRow') && $('pointAtRow').parentNode === at.parentNode ? $('pointAtRow') : at;
  at.parentNode.insertBefore(row, /** @type {Element} */ (after).nextSibling);
  var draw = function () { row.hidden = spaceNow() !== SHARP.code; };
  new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) { draw(); window.setTimeout(draw, 400); } })
    .observe(dlg, { attributes: true, attributeFilter: ['open'] });
  var pick = $('oneStartSpace');
  if (pick) pick.addEventListener('change', draw);
  return row;
}

/** Start a run on Rouh's code with this brief written. @param {string} brief */
function sharpStart(brief) {
  oneStartOpen({ brief: brief, space: SHARP.code, agent: 'claude' });
  window.setTimeout(function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }, 60);
}

/* brief_problems */

/** The testers' open problems on the screen behind, read as Start a run opens.
 * @type {{path: string, list: {number: number, what: string, how_bad: string, count: number, decided: string, fix: string}[] | null}} */
var TRIPPED = { path: '', list: null };

var TRIPPED_BAD = { blocked: 'stopped the tester', confused: 'confused the tester', annoyed: 'annoyed the tester', minor: 'minor' };

/** The problems, as a brief is told them; "" when there are none. */
function trippedWords() {
  var list = TRIPPED.list;
  if (!list || !list.length || TRIPPED.path !== location.pathname) return '';
  return ['What testers tripped on here: the trials found ' + (list.length === 1 ? 'this problem' : 'these problems') + ' on '
    + screenName() + ' (' + location.pathname + '), still open, worst and most seen first (rouh-trial problem <n> has each whole):']
    .concat(list.map(function (p) {
      var bad = /** @type {Record<string, string>} */ (TRIPPED_BAD)[p.how_bad] || p.how_bad;
      var what = p.what + (/[.!?"')]$/.test(p.what) ? '' : '.');
      return '- Problem ' + p.number + ', ' + bad + ', seen ' + p.count + (p.count === 1 ? ' time' : ' times') + ': ' + what
        + (p.decided ? ' The owner decided: "' + p.decided + '"' : p.fix ? ' The tester suggested: ' + p.fix : '');
    })).concat(['Fix those this change touches on the way, the owner\'s way where they decided, and say which.']).join('\n');
}

if (sharpOn('brief_problems') && SHARP.code && !FRAMED) {
  (function () {
    var form = $('oneStartForm');
    var dlg = $('oneStartDialog');
    if (!form || !dlg) return;
    var ask = function () {
      var path = location.pathname;
      if (TRIPPED.path === path && TRIPPED.list) return;
      TRIPPED.path = path;
      TRIPPED.list = null;
      realFetch('/api/build-sharp/problems?path=' + encodeURIComponent(path), { credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : { problems: [] }; })
        .then(function (got) { if (TRIPPED.path === path) TRIPPED.list = Array.isArray(got.problems) ? got.problems : []; })
        .catch(function () { TRIPPED.list = []; });
    };
    new MutationObserver(function () { if ((/** @type {HTMLDialogElement} */ (dlg)).open) ask(); })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    document.addEventListener('submit', function (e) {
      if (e.target !== form || spaceNow() !== SHARP.code) return;
      var words = trippedWords();
      var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
      if (!words || !box || !box.value.trim() || box.value.indexOf('What testers tripped on here: ') >= 0) return;
      box.value = box.value.replace(/\s+$/, '') + '\n\n' + words;
      sharpUsed('brief_problems', 'started', location.pathname + ' ' + (TRIPPED.list || []).length + ' problems');
    }, true);
  }());
}

/* big_pictures */

/** A picture sent at this many times the pixels it is drawn with, or more, is far bigger than it is shown. */
var BIGPIC_TIMES = 4;
/** And only past this many pixels of its own: a small icon twice its size costs nothing. */
var BIGPIC_PIXELS = 1000000;

/** What a picture weighed as it came, from the browser's timings; 0 when it is not known. @param {string} src */
function bigPicBytes(src) {
  try {
    var got = /** @type {PerformanceResourceTiming[]} */ (performance.getEntriesByName(src));
    var e = got[got.length - 1];
    return e ? (e.encodedBodySize || e.transferSize || 0) : 0;
  } catch (err) { return 0; }
}

/** A size in words. @param {number} b */
function bigPicSize(b) {
  if (!b) return '';
  return b >= 1048576 ? (Math.round(b / 104857.6) / 10) + ' MB' : Math.max(1, Math.round(b / 1024)) + ' KB';
}

/** The pictures on the screen far bigger than they are shown, the heaviest first.
 * @returns {{node: HTMLImageElement, src: string, own: string, drawn: string, times: number, bytes: number}[]} */
function bigPicFind() {
  var dpr = window.devicePixelRatio || 1;
  /** @type {{node: HTMLImageElement, src: string, own: string, drawn: string, times: number, bytes: number}[]} */
  var out = [];
  var seen = /** @type {Record<string, boolean>} */ ({});
  Array.prototype.forEach.call(document.images, function (/** @type {HTMLImageElement} */ img) {
    if (!img.complete || !img.naturalWidth || !img.naturalHeight || !shownNow(img)) return;
    var r = img.getBoundingClientRect();
    if (r.width < 8 || r.height < 8) return;
    var own = img.naturalWidth * img.naturalHeight;
    var drawn = r.width * r.height * dpr * dpr;
    if (own < BIGPIC_PIXELS || own < drawn * BIGPIC_TIMES) return;
    var src = img.currentSrc || img.src || '';
    if (seen[src]) return;
    seen[src] = true;
    out.push({ node: img, src: src, own: img.naturalWidth + ' by ' + img.naturalHeight,
      drawn: Math.round(r.width) + ' by ' + Math.round(r.height), times: Math.round(own / drawn), bytes: bigPicBytes(src) });
  });
  out.sort(function (a, b) { return b.bytes - a.bytes || b.times - a.times; });
  return out;
}

/** Where a picture came from, short. @param {string} src */
function bigPicWhere(src) {
  if (/^data:/.test(src)) return 'a picture written into the page (data:)';
  try { var u = new URL(src, location.href); return u.origin === location.origin ? u.pathname : u.host + u.pathname; } catch (err) { return src.slice(0, 120); }
}

/** Said at most once a day for a screen. @param {ReturnType<typeof bigPicFind>} found */
function bigPicSay(found) {
  var path = location.pathname;
  var key = 'rouh.bigPictures';
  var day = new Date().toDateString();
  try {
    var kept = JSON.parse(localStorage.getItem(key) || '{}');
    if (kept[path] === day) return;
    kept[path] = day;
    localStorage.setItem(key, JSON.stringify(kept));
  } catch (err) { /* said in this page only */ }
  var weight = found.reduce(function (n, f) { return n + f.bytes; }, 0);
  var brief = [
    'Pictures on a screen of Rouh\'s are sent far bigger than they are shown: ' + screenName() + ' (' + path + '), in a window '
      + window.innerWidth + ' by ' + window.innerHeight + ' at ' + (window.devicePixelRatio || 1) + ' device pixels to a pixel, draws '
      + found.length + (found.length === 1 ? ' picture' : ' pictures') + ' with a quarter of its own pixels or fewer'
      + (weight ? ', ' + bigPicSize(weight) + ' in all' : '') + '. Every one is fetched, decoded and held whole, which is slow on a phone and on a slow line.',
    '',
    'The pictures, heaviest first:'
  ].concat(found.slice(0, 6).map(function (f) {
    return '- ' + bigPicWhere(f.src) + ': ' + f.own + ' pixels drawn at ' + f.drawn + ' (' + f.times + ' times the pixels)'
      + (f.bytes ? ', ' + bigPicSize(f.bytes) : '') + '; ' + partSaid(f.node).replace(/, \d+ by \d+ at -?\d+,-?\d+$/, '');
  })).concat([
    '',
    'Send each at about the size it is drawn (a smaller copy made where it is kept, or srcset for the few sizes it is shown at), check it at 390 and 1440, and land it.'
  ]).join('\n');
  notify(found.length === 1 ? 'A picture here is far bigger than it is shown.' : found.length + ' pictures here are far bigger than they are shown.', {
    tone: 'warning', kind: 'big_pictures',
    body: 'This screen fetches ' + (weight ? bigPicSize(weight) + ' of pictures' : 'pictures') + ' it draws far smaller, which is slow on a phone. '
      + 'Fix it starts a run to send them at their size.',
    action: {
      label: 'Fix it',
      run: function () { sharpUsed('big_pictures', 'fixed', path + ' ' + found.length + ' pictures'); sharpStart(brief); }
    },
    for: 15000
  });
}

if (sharpOn('big_pictures') && SHARP.code && !FRAMED) {
  (function () {
    var look = function () {
      if (document.hidden) return;
      var found = bigPicFind();
      if (found.length) bigPicSay(found);
    };
    window.setTimeout(look, 6000);
    window.setInterval(look, 20000);
  }());
}

/* heading_check */

/** The screen behind Start a run as its outline of headings, with what is wrong with it.
 * @returns {{rows: {level: number, words: string, where: string}[], wrong: string[]}} */
function headingLook() {
  var dlg = $('oneStartDialog');
  /** @type {{level: number, words: string, where: string}[]} */
  var rows = [];
  /** @type {string[]} */
  var wrong = [];
  document.querySelectorAll('h1, h2, h3, h4, h5, h6, [role="heading"]').forEach(function (n) {
    if ((dlg && dlg.contains(n)) || !shownNow(n)) return;
    var level = /^H[1-6]$/.test(n.tagName) ? Number(n.tagName.slice(1)) : Number(n.getAttribute('aria-level')) || 2;
    var words = String(/** @type {HTMLElement} */ (n).innerText || n.textContent || '').replace(/\s+/g, ' ').trim()
      || n.getAttribute('aria-label') || '';
    rows.push({ level: level, words: words.slice(0, 90), where: typeWhere(partSaid(n)) });
  });
  var ones = rows.filter(function (r) { return r.level === 1; }).length;
  if (rows.length && !ones) wrong.push('No first heading (h1): nothing says what the screen is.');
  if (ones > 1) wrong.push(ones + ' first headings (h1), where a screen has one.');
  var last = 0;
  rows.forEach(function (r) {
    if (!r.words) wrong.push('A heading with no words, at level ' + r.level + ': ' + r.where);
    if (last && r.level > last + 1) wrong.push('From level ' + last + ' straight to ' + r.level + ', a level skipped, at "' + (r.words || r.where) + '"');
    last = r.level;
  });
  return { rows: rows, wrong: wrong.slice(0, 12) };
}

if (sharpOn('heading_check') && SHARP.code && !FRAMED) {
  (function () {
    var row = sharpRow('headingCheckRow', 'heading_check');
    if (!row) return;
    row.appendChild(el('p', 'brief-where-say', 'See the headings of the screen behind as an outline, with a level skipped or a heading with no words.'));
    var go = el('button', 'ctl small', 'Check the headings');
    go.type = 'button';
    go.id = 'headingCheckBtn';
    row.appendChild(go);
    var out = el('div', 'brisk-check');
    out.id = 'headingCheckOut';
    out.setAttribute('role', 'status');
    out.hidden = true;
    row.appendChild(out);
    var dlg = $('oneStartDialog');
    if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) { out.hidden = true; out.textContent = ''; } })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
    go.addEventListener('click', function () {
      var got = headingLook();
      var where = screenName() + ' (' + location.pathname + ')';
      out.textContent = '';
      out.hidden = false;
      sharpUsed('heading_check', 'checked', location.pathname + ' ' + got.rows.length + ' headings, ' + got.wrong.length + ' wrong');
      if (!got.rows.length) {
        var none = 'There are no headings on ' + where + ': a screen reader cannot jump through it, and nothing says what its parts are.';
        out.appendChild(el('p', 'brisk-check-say', none));
        var put0 = el('button', 'ctl small', 'Put it in the brief');
        put0.type = 'button';
        put0.addEventListener('click', function () {
          briskAdd(none + '\n\nGive it one first heading that says what it is and a heading for each part, check it at 390 and 1440, and land it.');
          out.hidden = true;
        });
        out.appendChild(put0);
        return;
      }
      var head = got.wrong.length
        ? where + ' has ' + got.rows.length + (got.rows.length === 1 ? ' heading' : ' headings') + ', and ' + got.wrong.length + (got.wrong.length === 1 ? ' thing is' : ' things are') + ' wrong with them.'
        : where + ' has ' + got.rows.length + (got.rows.length === 1 ? ' heading' : ' headings') + ', in order, with nothing wrong.';
      /** @type {string[]} */
      var lines = [head];
      out.appendChild(el('p', 'brisk-check-say', head));
      if (got.wrong.length) {
        var ul = el('ul', 'brisk-check-list');
        got.wrong.forEach(function (t) { ul.appendChild(el('li', null, t)); });
        out.appendChild(ul);
        lines.push('');
        got.wrong.forEach(function (t) { lines.push('- ' + t); });
      }
      out.appendChild(el('p', 'brisk-check-say neat-req-head', 'The outline:'));
      var ol = el('ul', 'brisk-check-list sharp-outline');
      lines.push('', 'The outline:');
      got.rows.slice(0, 30).forEach(function (r) {
        var li = el('li', null, 'h' + r.level + ' ' + (r.words || '(no words)'));
        li.style.paddingLeft = ((r.level - 1) * 12) + 'px';
        ol.appendChild(li);
        lines.push(new Array(r.level).join('  ') + '- h' + r.level + ' ' + (r.words || '(no words)'));
      });
      if (got.rows.length > 30) { ol.appendChild(el('li', null, (got.rows.length - 30) + ' more')); lines.push('- ' + (got.rows.length - 30) + ' more'); }
      out.appendChild(ol);
      var put = el('button', 'ctl small', 'Put it in the brief');
      put.type = 'button';
      put.addEventListener('click', function () {
        briskAdd('The headings of ' + where + ':\n\n' + lines.join('\n')
          + '\n\nGive the screen one first heading, and a heading for each of its parts in order, with no level skipped; check it at 390 and 1440, and land it.');
        out.hidden = true;
      });
      out.appendChild(put);
    });
  }());
}

/* caret_changes */

/** @type {{list: {sha: string, day: string, subject: string, files: string[], more: number}[] | null, asking: boolean, box: HTMLElement | null, shown: {sha: string, day: string, subject: string, files: string[], more: number}[], at: number, from: number}} */
var CARET = { list: null, asking: false, box: null, shown: [], at: 0, from: -1 };

/** The changes that fit the words after the ^, at most 8, newest first. @param {string} q */
function caretMatch(q) {
  var words = q.toLowerCase().split(/\s+/).filter(Boolean);
  return (CARET.list || []).filter(function (c) {
    var hay = (c.sha + ' ' + c.subject + ' ' + c.files.join(' ')).toLowerCase();
    return words.every(function (w) { return hay.indexOf(w) >= 0; });
  }).slice(0, 8);
}

function caretClose() {
  if (CARET.box) CARET.box.hidden = true;
  CARET.from = -1;
  var b = $('oneStartBrief');
  if (b) b.removeAttribute('aria-activedescendant');
}

/** @param {HTMLTextAreaElement} box @param {{sha: string, day: string, subject: string, files: string[], more: number}} c */
function caretPick(box, c) {
  var v = box.value, caret = box.selectionStart || 0;
  var before = v.slice(0, CARET.from), after = v.slice(caret);
  var said = 'the change ' + c.sha + ' ("' + c.subject + '", ' + c.day + ')';
  box.value = before + said + (/^\s/.test(after) ? '' : ' ') + after;
  var at = before.length + said.length + 1;
  if (c.files.length && box.value.indexOf('Change ' + c.sha + ' touched') < 0) {
    box.value = box.value.replace(/\s+$/, '') + '\n\nChange ' + c.sha + ' touched ' + c.files.join(', ')
      + (c.more ? ' and ' + c.more + ' more' : '') + ' (git show ' + c.sha + ').';
  }
  box.setSelectionRange(at, at);
  box.dispatchEvent(new Event('input', { bubbles: true }));
  caretClose();
  box.focus();
  sharpUsed('caret_changes', 'named', c.sha);
}

/** @param {HTMLTextAreaElement} box */
function caretDraw(box) {
  var list = CARET.box;
  if (!list) return;
  var before = box.value.slice(0, box.selectionStart || 0);
  var m = /(^|\s)\^([\w'.\/-]*(?: [\w'.\/-]+){0,3})$/.exec(before);
  if (!m || spaceNow() !== SHARP.code) { caretClose(); return; }
  CARET.from = before.length - m[2].length - 1;
  if (!CARET.list) {
    list.textContent = '';
    list.appendChild(el('div', 'slash-none', 'Reading Rouh\'s latest changes…'));
    list.hidden = false;
    if (!CARET.asking) {
      CARET.asking = true;
      realFetch('/api/build-sharp/changes', { credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : { changes: [] }; })
        .then(function (got) { CARET.list = Array.isArray(got.changes) ? got.changes : []; })
        .catch(function () { CARET.list = []; })
        .then(function () { CARET.asking = false; if (CARET.from >= 0) caretDraw(box); });
    }
    return;
  }
  CARET.shown = caretMatch(m[2]);
  CARET.at = 0;
  list.textContent = '';
  if (!CARET.shown.length) {
    if (/\s$/.test(m[2]) || m[2].split(' ').length > 1) { caretClose(); return; }
    list.appendChild(el('div', 'slash-none', m[2] ? 'No recent change of Rouh\'s has "' + m[2] + '" in it.' : 'No changes to name.'));
  }
  CARET.shown.forEach(function (c, i) {
    var item = el('div', 'slash-item neat-at-item' + (i === 0 ? ' on' : ''), '');
    item.id = 'sharpCaret' + i;
    item.setAttribute('role', 'option');
    item.setAttribute('aria-selected', i === 0 ? 'true' : 'false');
    item.append(el('span', 'sharp-caret-subject', c.subject), el('span', 'slash-says sharp-caret-sha', c.sha));
    item.title = c.subject + ' (' + c.sha + ', ' + c.day + ')';
    item.addEventListener('mousedown', function (e) { e.preventDefault(); caretPick(box, c); });
    list.appendChild(item);
  });
  list.hidden = false;
  if (CARET.shown.length) box.setAttribute('aria-activedescendant', 'sharpCaret0');
}

/** @param {number} step */
function caretMove(step) {
  var list = CARET.box;
  if (!list || !CARET.shown.length) return;
  CARET.at = (CARET.at + step + CARET.shown.length) % CARET.shown.length;
  list.querySelectorAll('.neat-at-item').forEach(function (n, i) {
    n.classList.toggle('on', i === CARET.at);
    n.setAttribute('aria-selected', i === CARET.at ? 'true' : 'false');
  });
  var on = list.querySelector('.neat-at-item.on');
  if (on) on.scrollIntoView({ block: 'nearest' });
  var b = $('oneStartBrief');
  if (b) b.setAttribute('aria-activedescendant', 'sharpCaret' + CARET.at);
}

if (sharpOn('caret_changes') && SHARP.code && !FRAMED) {
  (function () {
    var box = /** @type {HTMLTextAreaElement | null} */ ($('oneStartBrief'));
    if (!box || !box.parentNode) return;
    var brief = box;
    var list = el('div', 'neat-at-list');
    list.id = 'sharpCaretList';
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', 'Rouh\'s latest changes');
    list.hidden = true;
    brief.parentNode.insertBefore(list, brief.nextSibling);
    CARET.box = list;
    brief.addEventListener('input', function () { caretDraw(brief); });
    brief.addEventListener('click', function () { caretDraw(brief); });
    brief.addEventListener('blur', function () { window.setTimeout(caretClose, 150); });
    brief.addEventListener('keydown', function (e) {
      if (list.hidden) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); e.stopPropagation(); caretMove(e.key === 'ArrowDown' ? 1 : -1); return; }
      if ((e.key === 'Enter' || e.key === 'Tab') && CARET.shown.length && !e.shiftKey && !e.metaKey && !e.ctrlKey) {
        e.preventDefault(); e.stopPropagation(); caretPick(brief, CARET.shown[CARET.at]); return;
      }
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); caretClose(); }
    }, true);
    var dlg = $('oneStartDialog');
    if (dlg) new MutationObserver(function () { if (!(/** @type {HTMLDialogElement} */ (dlg)).open) caretClose(); })
      .observe(dlg, { attributes: true, attributeFilter: ['open'] });
  }());
}
