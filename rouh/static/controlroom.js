/* History, at /control: every group of Active, in it now and taken out.

   The layer, its address and its row in the sidebar are app.js's (`controlOpen`); this file is
   handed what it needs through `window.RouhControlHost` and answers through `window.RouhControl`.
   What History lists is drawn by `RouhRoom.drawHistory` (`app/controlslots.js`).

   The old map of clusters (the Control Room of 9 October to 12 December 2026) was one press
   inside History until it was taken out on 15 December 2026, with its nightly naming, on the
   owner's word: "I removed control room. We shouldn't have that feature anymore. If anything is
   left, delete it." */
(function () {
  'use strict';

  var R = { open: false };

  function host() { return window.RouhControlHost || {}; }
  function $(id) { return document.getElementById(id); }

  function draw() {
    var body = $('crBody'), title = $('crTitle'), m = $('crMeta'), room = window.RouhRoom;
    if (!body) return;
    if (title) title.textContent = 'History';
    if (m) m.textContent = '';
    body.setAttribute('aria-busy', 'false');
    if (!room || !room.drawHistory) {
      body.textContent = '';
      var p = document.createElement('p');
      p.className = 'cr-note';
      p.textContent = 'History is not here yet.';
      body.appendChild(p);
      return;
    }
    room.drawHistory(body);
  }

  function shownNow() {
    if (R.open) return;
    R.open = true;
    draw();
  }

  function hiddenNow() { R.open = false; }

  (function wire() {
    var close = $('crClose');
    if (close) close.addEventListener('click', function () { if (host().close) host().close(); });
  })();

  window.RouhControl = {
    shown: shownNow,
    hidden: hiddenNow,
    // The groups changed on some tab or device: History follows while it shows.
    roomChanged: function () { if (R.open) draw(); }
  };
})();
