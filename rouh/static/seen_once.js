// Said once: a notice put away on one device is put away on every device (`rouh/seen_once.py`).
//
// The owner, 10 December 2026, on the side chat's line: "once I click got it, it will no longer
// appear on any of my devices. same for all other such messages." Each of those notices keeps that
// it was read in its own browser (localStorage), and asks only that. So this runs before any of the
// page's other scripts and, for every notice named in ONCE:
//
// - read on any device (the server's list, `#rouhSeenOnce`) and not yet here: it is written into
//   this browser's keeping exactly as the notice itself would have written it, so the notice finds
//   it already read and is never drawn;
// - read here and not on the server, which is also every notice put away before this was built:
//   it is sent to the server (POST /api/seen-once), once, and from then on holds on every device.
//
// A notice put away calls `window.rouhSeenOnce.tell()` to send it at once; the browser's keeping is
// also looked at every 20 seconds and when the tab goes to the back, which catches the tips that go
// by themselves after a number of presses. When the tab comes back to the front the server is asked
// again (GET /api/seen-once), so a notice put away on the phone goes from a desk's open tab too, and
// a notice that draws itself again and again asks `window.rouhSeenOnce.has(name)`.
//
// The numbers below are the notices' own (each file named beside it): keep them in step.
(function () {
  'use strict';

  /** @param {string} k */
  function get(k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } }
  /** @param {string} k @param {string} v */
  function put(k, v) { try { window.localStorage.setItem(k, v); } catch (e) { /* this browser keeps nothing */ } }

  // name on the server: the browser key the notice keeps, whether its value means read, and the value to write.
  var ONCE = {
    // The side chat's line, "This is a side chat of ...", Got it (app/new_here.js, fork_told).
    fork_told: { key: 'rouh.forkTold', read: function (v) { return v === '1'; }, put: '1' },
    // What the cost beside the orb is, said the first time it shows, Got it (app/new_here.js, cost_told).
    cost_told: { key: 'rouh.costTold', read: function (v) { return v === '1'; }, put: '1' },
    // The Guide's line about sliding the orb aside, Got it (handholdingpage.js).
    guide_orb_note: { key: 'rouh.guide.orbnote.v1', read: function (v) { return !!v; }, put: '1' },
    // Put Rouh on the home screen, offered once on a phone (app/easy_start.js, home_screen).
    home_screen: { key: 'rouh.es.home', read: function (v) { return !!v; }, put: 'seen' },
    // What the orb is, until it has been pressed 25 times (app/orb.js, ORB_INTRO_UNTIL).
    orb_intro: { key: 'rouh.orb.presses', read: function (v) { return Number(v) >= 25; }, put: '25' },
    // Send's tip, until two messages are sent (app/tips.js, SENT_ENOUGH).
    send_tip: { key: 'rouh.sent.v1', read: function (v) { return Number(v) >= 2; }, put: '2' }
  };
  // The first-use tips, one per button (app/firsttips.js: USES presses or SHOWS showings), as `first:<button>`.
  var FIRST = { key: 'rouh.first.v1', uses: 10, shows: 20 };

  /** @type {Record<string, boolean>} */
  var onServer = {};
  var failed = false;
  try {
    var node = document.getElementById('rouhSeenOnce');
    var told = node ? JSON.parse(node.textContent || '{}') : {};
    failed = !node || !!told.failed;
    (Array.isArray(told.seen) ? told.seen : []).forEach(function (k) { onServer[String(k)] = true; });
  } catch (e) { failed = true; }

  /** @returns {Record<string, {u?: number, s?: number}>} */
  function firsts() {
    try {
      var got = JSON.parse(get(FIRST.key) || '{}');
      return got && typeof got === 'object' && !Array.isArray(got) ? got : {};
    } catch (e) { return {}; }
  }

  /** Every server key put away on the server and not yet here: written here, as the notice would. */
  function apply() {
    Object.keys(ONCE).forEach(function (name) {
      var o = ONCE[name];
      if (onServer[name] && !o.read(get(o.key))) put(o.key, o.put);
    });
    var all = firsts();
    var changed = false;
    Object.keys(onServer).forEach(function (k) {
      if (k.indexOf('first:') !== 0) return;
      var b = k.slice(6);
      var c = all[b] || {};
      if ((c.u || 0) >= FIRST.uses || (c.s || 0) >= FIRST.shows) return;
      c.u = FIRST.uses;
      all[b] = c;
      changed = true;
    });
    if (changed) put(FIRST.key, JSON.stringify(all));
  }

  /** Every key read in this browser. @returns {string[]} */
  function readHere() {
    var out = Object.keys(ONCE).filter(function (name) { return ONCE[name].read(get(ONCE[name].key)); });
    var all = firsts();
    Object.keys(all).forEach(function (b) {
      var c = all[b] || {};
      if (/^[A-Za-z0-9_.-]{1,60}$/.test(b) && ((c.u || 0) >= FIRST.uses || (c.s || 0) >= FIRST.shows)) out.push('first:' + b);
    });
    return out;
  }

  /** @param {{seen?: string[]}} got */
  function learn(got) {
    if (!got || !Array.isArray(got.seen)) return;
    got.seen.forEach(function (k) { onServer[String(k)] = true; });
    apply();
  }

  var sending = false;
  /** Send what was read here and is not on the server yet. */
  function tell() {
    if (sending) return;
    var fresh = readHere().filter(function (k) { return !onServer[k]; });
    if (!fresh.length) return;
    sending = true;
    fetch('/api/seen-once', {
      method: 'POST', credentials: 'same-origin', cache: 'no-store', keepalive: true,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ keys: fresh })
    }).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (got) { if (got) learn(got); })
      .catch(function () { /* sent again on the next look */ })
      .then(function () { sending = false; });
  }

  /** Ask the server what was put away elsewhere. */
  function ask() {
    fetch('/api/seen-once', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (got) { if (got) { learn(got); failed = false; } tell(); })
      .catch(function () { /* asked again when the tab comes back */ });
  }

  apply();
  // Asked once more as the page starts: a page drawn from the offline copy carries an old list.
  ask();
  window.setInterval(tell, 20000);
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') tell(); else ask();
  });
  window.addEventListener('pagehide', tell);

  window.rouhSeenOnce = {
    /** Whether this notice has been put away, here or on any device. @param {string} name */
    has: function (name) {
      var o = ONCE[name];
      return !!onServer[name] || !!(o && o.read(get(o.key)));
    },
    tell: tell
  };
}());
