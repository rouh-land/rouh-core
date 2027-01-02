/* The page's requests: one that failed (request_broke), one that was slow (request_slow), a file of
 * Rouh's own that did not load (asset_broke), and Check the requests in Start a run (requests_check).
 *
 * request_broke and request_slow each wrap the browser's fetch, in the order app/build_more.js sets them up.
 */
import {
  briskAdd, briskRow, FRAMED, MORE, moreOn, moreUsed, NEAT, neatOn, neatUsed, QUICK, quickOn, quickUsed,
  realFetch, screenName, screenNow, SWIFT, swiftOn, swiftUsed
} from 'app/build_more_shared.js';
import { ours, seen, WATCH } from 'app/build_more_watch.js';
import { $, el, laterOf, notRouh } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { ONE, oneOpen, oneStartOpen } from 'app/runs.js';
import { S } from 'app/socket.js';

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

/** A 413 with none of Rouh's own words: the recovery page, which answers while Rouh starts again, refusing a file
 * it cannot take (`sendUp` in app/helpers.js). Anything else is false at once. @param {Response} r @returns {Promise<boolean>} */
function standInRefused(r) {
  if (r.status !== 413) return Promise.resolve(false);
  return r.clone().json().catch(function () { return null; }).then(function (said) { return notRouh(413, said); });
}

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

/** Sets up request_broke, when it is on. */
function setUpRequestBroke() {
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
        return standInRefused(r).then(function (refused) { return answered(r, refused); });
      });
      /** @param {Response} r @param {boolean} refused */
      function answered(r, refused) {
        if (r.status < 500 && !refused) return r;
        var away = refused || proxyAway(r.status) || S.renewing;
        if (!away) { fault(r, ''); return r; }
        // Asked again only when doing it twice cannot do it twice: a reading, or a change the
        // proxy never handed to Rouh. A 504, or a 5xx from Rouh itself as it went, may have been done.
        var safe = refused || onlyReads(method) || r.status === 502 || r.status === 503;
        if (!safe) { awaySay(method, path, true); return r; }
        return afterBack(onlyReads(method) ? method + ' ' + path : '', function () {
          return sendAgain(input, init, spare && spare.clone());
        }, signal).then(function (again) {
          if (!again) { awaySay(method, path, false); return r; }
          if (again.status >= 500) fault(again, 'It was first answered ' + r.status + ', as though Rouh was starting again,'
            + ' was sent again once Rouh\'s /healthz answered, and failed again.');
          return again;
        });
      }
    };
  }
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

/** Sets up the time of the person's own last press, key or step back (`askedNow`). */
function setUpAsked() {
  ['pointerdown', 'keydown', 'popstate'].forEach(function (ev) {
    window.addEventListener(ev, function () { ASKED.at = Date.now(); }, true);
  });
}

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
  var ended = { done: 1, unfinished: 1, failed: 1, lost: 1, refused: 1, reaped: 1, stopped: 1 };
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

/** Sets up request_slow, when it is on. */
function setUpRequestSlow() {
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

/** Sets up asset_broke, when it is on. */
function setUpAssetBroke() {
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

/** Sets up requests_check, when it is on. */
function setUpRequestsCheck() {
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
}

export { setUpRequestBroke, setUpAsked, setUpRequestSlow, setUpAssetBroke, setUpRequestsCheck };
