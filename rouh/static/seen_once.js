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
// also looked at every 20 seconds and when the tab goes to the back. When the tab comes back to the front the server is asked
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
    home_screen: { key: 'rouh.es.home', read: function (v) { return !!v; }, put: 'seen' }
  };

  /** @type {Record<string, boolean>} */
  var onServer = {};
  var failed = false;
  try {
    var node = document.getElementById('rouhSeenOnce');
    var told = node ? JSON.parse(node.textContent || '{}') : {};
    failed = !node || !!told.failed;
    (Array.isArray(told.seen) ? told.seen : []).forEach(function (k) { onServer[String(k)] = true; });
  } catch (e) { failed = true; }

  /** Every server key put away on the server and not yet here: written here, as the notice would. */
  function apply() {
    Object.keys(ONCE).forEach(function (name) {
      var o = ONCE[name];
      if (onServer[name] && !o.read(get(o.key))) put(o.key, o.put);
    });
  }

  /** Every key read in this browser. @returns {string[]} */
  function readHere() {
    return Object.keys(ONCE).filter(function (name) { return ONCE[name].read(get(ONCE[name].key)); });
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
