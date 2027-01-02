/* A trip shared with this person (`rouh/templates/rouh/travel_shared.html`): what `travelpage.js` is handed on a page of its
   own, rather than inside Rouh. Its routes are under this person's share, and a page of the trip (somebody's bag, the last
   check, their own list) is `?at=<which>` on the one address they were sent, so the phone's way back works. */
(function () {
  'use strict';
  /** @param {string} id */
  function read(id) {
    var n = document.getElementById(id);
    try { return n ? JSON.parse(n.textContent || '') : ''; } catch (e) { return ''; }
  }
  var api = read('travelApi'), base = read('travelBase'), trip = String(read('travelTrip'));
  /** The page that is asked for: the trip itself when nothing is. */
  function asked() { return new URLSearchParams(location.search).get('at') || trip; }
  function page() { /** @type {any} */ (window).RouhTravel.shown(asked()); }
  /** @type {any} */ (window).RouhTravelHost = {
    guest: true,
    api: api,
    go: function (/** @type {string} */ view) {
      var at = !view || view === trip ? '' : '?at=' + encodeURIComponent(view);
      if (at !== location.search) history.pushState(null, '', base + at);
      page();
    },
  };
  // As wide as the page is given, not the window: the same word `helpers.js` writes inside Rouh.
  function measured() {
    var b = document.getElementById('travelBody');
    if (b) b.setAttribute('data-cq', b.clientWidth && b.clientWidth <= 720 ? 'trv-max-720' : '');
  }
  window.addEventListener('resize', measured);
  window.addEventListener('popstate', page);
  measured();
  document.addEventListener('DOMContentLoaded', page);
})();
