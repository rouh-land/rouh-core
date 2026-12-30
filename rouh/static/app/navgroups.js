/* Rouh's page, the navigation's rail of five group boxes and the links beside it.
 *
 * Outside the chain, like app/offlineview.js. app/runs.js and app/address.js
 * import it too, so it may run before the modules above them in the chain:
 * its top level touches nothing but the page's own markup and app/helpers.js,
 * and what it calls in the others it calls only when something is pressed.
 *
 * Petar, 12 October 2026: the orb, the close button, the dedicated area for
 * Rouh, Gene therapy, the profile row, the notifications and Search stay exactly
 * as they are; "What should change is only the organization of the links
 * above that with those group tabs", and the groups are a rail of stacked
 * boxes, each the group's glyph over its name, with the picked group's links
 * in a column beside it, from the sketch on card 1462 ("I like the sketch you
 * had with the vertically stacked boxes", the same day). The links and the
 * boxes are drawn by the server from
 * the gene registry (`rouh/genes`, one manifest per gene,
 * GENES.md), never written into the page, and the same registry comes as
 * JSON (`#rouhGenes`) for what is done here:
 *
 * - a box picks its group, and is remembered on this device (`rouh.navGroup`);
 *   which one shows on load is picked before the page is painted, by the
 *   little script beside the rail in index.html: the group of the page the
 *   address opens, else the one remembered, else Now;
 * - a link whose page has no code of its own for it (`data-opens`) goes to its
 *   route, as any link inside Rouh does, or presses the control it names, and
 *   is lit while its place is open (`navMark`);
 * - Now's count is how many decisions wait (`navNowCount`, from `decisionsRows`), there
 *   and nowhere else: never a number on the orb's circle (Petar, 4 November 2026);
 * - a red mark is a breadcrumb (`dotsRoll`): a box of the rail is red only while a row
 *   in its group carries a red dot, and the menu button only while something in the
 *   menu does, so following the red always ends at the thing itself;
 * - Search opens a gene it found (`geneGo`) and draws its glyph
 *   (`geneIcon`).
 */
import { $, linkTo } from 'app/helpers.js';
import { goToAddress } from 'app/cards.js';
import { sbSet, sidebarDone } from 'app/controls.js';

// `rouh.navGroup` until 13 December 2026: a pick from before the Control room had a box is not kept,
// so every device opens on it once (Petar: "by default, unless he picked another group last").
var NAV_KEPT = 'rouh.navPick';

/** @type {{groups: {id: string, name: string}[], anatomy: any[], moved: string[], went: Object<string, string>, genes: any[]}} */
var REG = { groups: [], anatomy: [], moved: [], went: {}, genes: [] };
try {
  var raw = $('rouhGenes');
  if (raw) REG = JSON.parse(raw.textContent || '{}') || REG;
} catch (err) {}

/** @param {string} id */
function geneById(id) {
  for (var i = 0; i < REG.genes.length; i++) if (REG.genes[i].id === id) return REG.genes[i];
  return null;
}

/* The boxes of the rail, and Settings' cog in the row at the foot (`genes.FOOT_GROUP`), which shows
   its group the same way. Only the rail's boxes are tabs: the arrows move along them alone. */
function navTabs() {
  return /** @type {HTMLElement[]} */ (Array.prototype.slice.call(document.querySelectorAll('#sbTabs .sb-tab, #sbFoot .sb-foot-tab')));
}
function railTabs() {
  return /** @type {HTMLElement[]} */ (Array.prototype.slice.call(document.querySelectorAll('#sbTabs .sb-tab')));
}

/** Shows one group's links. Kept on this device when it was the person's own press.
    @param {string} group @param {boolean} [keep] */
function navGroupShow(group, keep) {
  if (!$('navTab-' + group)) return;
  navTabs().forEach(function (tab) {
    var g = tab.getAttribute('data-group') || '', on = g === group;
    if (tab.getAttribute('role') === 'tab') {
      tab.setAttribute('aria-selected', on ? 'true' : 'false');
      tab.tabIndex = on ? 0 : -1;
    } else tab.setAttribute('aria-pressed', on ? 'true' : 'false');
    var panel = $('navGroup-' + g);
    if (!panel) return;
    panel.toggleAttribute('data-off', !on);
    panel.toggleAttribute('inert', !on);
  });
  // With Settings' cog picked no box is, and the rail still has to be reachable by Tab.
  var rail = railTabs();
  if (rail.length && !rail.some(function (t) { return t.tabIndex === 0; })) rail[0].tabIndex = 0;
  if (keep) {
    try { localStorage.setItem(NAV_KEPT, group); } catch (err) {}
  }
}

/* The count on Now: what waits on the person's answer. Red while one is urgent, which the
   Decisions row says with its own red dot (`decisionsDot`), and `dotsRoll` reads from there,
   so the red on Now is never without a red row under it.
   @param {number} count @param {boolean} [urgent] kept for callers; the row's dot decides */
function navNowCount(count, urgent) {
  var badge = $('navNowCount');
  if (!badge) return;
  badge.hidden = !count;
  badge.textContent = count ? String(count) : '';
  var tab = $('navTab-now');
  if (tab) tab.setAttribute('data-said', count ? 'Now, ' + count + ' waiting on you' : 'Now');
  dotsRoll();
}

/* ------------------------------------------------------------ red dots are breadcrumbs

   Petar, 15 December 2026: "The dot should normally be like a breadcrumb: you have a dot in an
   overall button. You click it. There you have five sections, whichever contains the active
   thing has a red dot, you click it and you get to the item with red dot. This should be the
   principle of red dots." So a red mark on anything that opens other things is never set by
   its own count: it is read from the red marks inside it, here, and only here.

   - A red mark on an item is an element with `data-dot` (or the rows' own `.sb-row-dot`),
     shown or `hidden`. A gene marks its row with `nav.marks` (`sb-row-dot`) and the thing
     itself on its own page, the same way.
   - A box of the rail is red while its group holds a shown red mark: its count turns red, or,
     with no count, it carries a plain red dot (`.sb-tab-dot`). Nothing red inside, nothing
     red on the box.
   - The menu (the orb's circle on a phone, the fold button on a desk) is red while any box,
     the rows under the groups (Chat) or the bell is (`#sbNav[data-lit]`, read by app/notices.js).
   - `RouhDots.audit()` lists every break: a red mark whose place has no shown red mark in it.
     The design check of every screen (`tools/design/record.py screens`) fails on one. */

var DOT_SEL = '[data-dot], .sb-row-dot';

/** A shown red mark inside `scope`: one with nothing `hidden` between it and the scope.
    @param {Element | null} scope */
function dotIn(scope) {
  if (!scope) return null;
  var all = scope.querySelectorAll(DOT_SEL);
  for (var i = 0; i < all.length; i++) {
    var hid = all[i].closest('[hidden]');
    if (!hid || !scope.contains(hid)) return all[i];
  }
  return null;
}

var DOTS_AT = 0;
/* Every box's red, and the menu's, from what is inside them. Cheap and idempotent: it writes
   only what changed, so the watcher below calling it again finds nothing to do. */
function dotsRoll() {
  var any = false;
  navTabs().forEach(function (tab) {
    var g = tab.getAttribute('data-group') || '';
    var lit = !!dotIn($('navGroup-' + g));
    any = any || lit;
    var count = /** @type {HTMLElement | null} */ (tab.querySelector('.sb-tab-count'));
    var dot = /** @type {HTMLElement | null} */ (tab.querySelector('.sb-tab-dot'));
    var counted = !!count && !count.hidden;
    if (count && count.classList.contains('urgent') !== (counted && lit)) count.classList.toggle('urgent', counted && lit);
    if (dot && dot.hidden !== (counted || !lit)) dot.hidden = counted || !lit;
    var said = (tab.getAttribute('data-said') || ((tab.querySelector('.sb-tab-name') || tab).textContent || '').replace(/\u00ad/g, ''))
      + (lit ? ', something waiting on you inside' : '');
    if (tab.getAttribute('aria-label') !== said) tab.setAttribute('aria-label', said);
    if (tab.hasAttribute('data-lit') !== lit) tab.toggleAttribute('data-lit', lit);
  });
  any = any || !!dotIn($('sbUnder'));
  var nav = $('sbNav');
  if (nav && nav.hasAttribute('data-lit') !== any) {
    nav.toggleAttribute('data-lit', any);
    document.dispatchEvent(new CustomEvent('rouh:navdots'));
  }
}

/* Every break of the rule on the page as it is now, in words: a red box with no red row in
   its group, a red row whose own page is open with no red item on it (a page says where its
   items are with `data-dots-for="<the row's id>"`). Empty when every red leads somewhere. */
function dotsAudit() {
  var out = [];
  navTabs().forEach(function (tab) {
    var g = tab.getAttribute('data-group') || '';
    var count = tab.querySelector('.sb-tab-count.urgent:not([hidden])');
    var dot = tab.querySelector('.sb-tab-dot:not([hidden])');
    if ((count || dot) && !dotIn($('navGroup-' + g))) out.push('the ' + g + ' box is red with no red row in its group');
  });
  Array.prototype.forEach.call(document.querySelectorAll('[data-dots-for]'), function (place) {
    var row = $(place.getAttribute('data-dots-for') || '');
    if (!row || place.closest('[hidden]')) return;
    if (dotIn(row) && !dotIn(place)) out.push('#' + row.id + ' has a red dot and its open page shows none');
  });
  return out;
}

(function () {
  // Whatever any gene does to its marks, the boxes and the menu follow: a new gene's
  // `nav.marks` dot rolls up with no code of its own.
  var watch = function () {
    if (DOTS_AT) return;
    DOTS_AT = window.requestAnimationFrame(function () { DOTS_AT = 0; dotsRoll(); });
  };
  if (window.MutationObserver) {
    ['sbNav', 'sbUnder'].forEach(function (id) {
      var at = $(id);
      if (at) new MutationObserver(watch).observe(at, { subtree: true, childList: true, attributes: true,
        attributeFilter: ['hidden', 'data-dot'] });
    });
  }
  /** @type {any} */ (window).RouhDots = { audit: dotsAudit, roll: dotsRoll };
  dotsRoll();
}());

/* A link is lit while its place is open: the one whose route is the longest
   that the address starts with, so /settings/payments lights Payments and not
   Settings as well. Every link with a route, whether the page has code of its
   own for it or not: until 22 October 2026 only the ones without were, so the
   Task browser was never lit, opened from its own row or from its address
   (fr_35eeac6a7875). A link paired with a button beside it is lit as the
   pair, which is where the stylesheet looks.
   @param {string} path */
function navMark(path) {
  path = String(path || '').split('?')[0].split('#')[0].replace(/\/+$/, '');
  // Live's own addresses from before it was called Live (`/link`, a live space at `/link/space/<id>`).
  if (path === '/link' || path.indexOf('/link/') === 0) path = '/live';
  var rows = document.querySelectorAll('#sbGo [data-nav][href]'), best = null, len = 0, i;
  for (i = 0; i < rows.length; i++) {
    // A row's own code may put the chat beside it on its address (`addrPlaceLink`): only the place counts.
    var r = (rows[i].getAttribute('href') || '').split('?')[0];
    if (r && (path === r || path.indexOf(r + '/') === 0) && r.length > len) { best = rows[i]; len = r.length; }
  }
  for (i = 0; i < rows.length; i++) (rows[i].closest('.sb-pair') || rows[i]).classList.toggle('on', rows[i] === best);
}

/* Opening a gene the way its manifest says, from a press on its link or
   from Search. @param {any} f the gene, as `#rouhGenes` has it */
function geneOpen(f) {
  if (!f) return;
  if (f.opens === 'press') {
    var target = $(f.press);
    if (target) /** @type {HTMLElement} */ (target).click();
    return;
  }
  if (f.opens === 'page') { location.assign(f.route); return; }
  if (f.route) {
    sidebarDone();
    goToAddress(f.route);
  }
}

/* Search's answer, pressed: the group it is in is picked, so the person sees
   where it lives, and then it opens as a press on its link would.
   @param {string} id */
function geneGo(id) {
  var f = geneById(id);
  if (!f) return;
  var row = f.row ? $(f.row) : null;
  if (row) {
    navGroupShow(f.group, true);
    // A link that is a switch (Demo mode) is shown where it is, never turned by finding it.
    if (row.getAttribute('aria-haspopup') === 'menu') {
      sbSet(true);
      /** @type {HTMLElement} */ (row).focus();
      return;
    }
    /** @type {HTMLElement} */ (row).click();
    return;
  }
  geneOpen(f);
}

/** The page a section of Settings is on, whose address ends in the section's name. @param {string} section */
function geneOfSection(section) {
  return REG.genes.filter(function (g) { return String(g.route || '').split('/').pop() === section; })[0] || null;
}

/* Rouh's own pages these words name, as Search's rows, by the rule the server finds them by
   (`genes.find`): every word begins a word of the page's name or of one of the words people use for
   it. The page holds the registry already, so they are there with the letter that names them.
   @param {string[]} words in lower case @returns {any[]} */
function geneFound(words) {
  var asked = (words.join(' ').match(/[a-z0-9]+/g) || []);
  if (asked.join('').length < 3) return [];
  /** @param {string} text */
  function said(text) { return String(text || '').toLowerCase().match(/[a-z0-9]+/g) || []; }
  /** @param {string[]} of */
  function names(of) {
    return asked.every(function (a) { return of.some(function (w) { return w.indexOf(a) === 0; }); });
  }
  var found = [];
  REG.genes.forEach(function (g) {
    var own = (g.names || [g.name]).map(said);
    var best = own.some(names) ? 0 : (g.aliases || []).map(said).some(names) ? 1 : -1;
    if (best < 0) return;
    var exact = own.some(function (n) { return n.join(' ') === asked.join(' '); });
    found.push({ key: [exact ? 0 : 1, best, g.place !== 'list' ? 1 : 0], name: g.name, gene: g });
  });
  found.sort(function (a, b) {
    for (var i = 0; i < a.key.length; i++) if (a.key[i] !== b.key[i]) return a.key[i] - b.key[i];
    return a.name < b.name ? -1 : 1;
  });
  return found.slice(0, 4).map(function (f) {
    var g = f.gene;
    return { type: 'gene', id: g.id, title: g.title || g.name, label: '', snippet: g.about || '', at: 0,
      open: { how: 'gene', id: g.id }, url: g.route || '', actions: g.route ? ['open', 'tab'] : ['open'] };
  });
}

/* A gene's own glyph, for its row in Search.
   @param {string} id @returns {SVGSVGElement | null} */
function geneIcon(id) {
  var f = geneById(id);
  if (!f || !f.icon) return null;
  var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  var attrs = { viewBox: '0 0 24 24', width: '16', height: '16', fill: 'none', stroke: 'currentColor',
    'stroke-width': '1.7', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' };
  Object.keys(attrs).forEach(function (k) { svg.setAttribute(k, attrs[k]); });
  // The registry's own drawing, from the server's gene manifests (`rouh/genes`
  // checks that it is nothing but lines and shapes).
  svg.innerHTML = f.icon;
  return svg;
}

(function () {
  var bar = $('sbTabs');
  if (!bar) return;
  bar.addEventListener('click', function (e) {
    var tab = e.target && /** @type {Element} */ (e.target).closest ? /** @type {Element} */ (e.target).closest('.sb-tab') : null;
    if (!tab) return;
    navGroupShow(tab.getAttribute('data-group') || '', true);
  });
  // The arrows move along the boxes, up and down the rail as a list of tabs
  // does everywhere (left and right too), and the group follows the focus.
  bar.addEventListener('keydown', function (e) {
    var tabs = railTabs(), at = tabs.indexOf(/** @type {HTMLElement} */ (document.activeElement)), to = -1;
    if (at < 0) return;
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') to = (at + 1) % tabs.length;
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') to = (at - 1 + tabs.length) % tabs.length;
    else if (e.key === 'Home') to = 0;
    else if (e.key === 'End') to = tabs.length - 1;
    if (to < 0) return;
    e.preventDefault();
    tabs[to].focus();
    navGroupShow(tabs[to].getAttribute('data-group') || '', true);
  });

  navWire(document.querySelectorAll('#sbGo [data-opens]'));
  navMark(location.pathname);
  Array.prototype.forEach.call(document.querySelectorAll('#sbFoot .sb-foot-tab'), function (/** @type {HTMLElement} */ cog) {
    cog.addEventListener('click', function () { navGroupShow(cog.getAttribute('data-group') || '', true); });
  });
})();

/* The links with no code of their own, by what their manifest says. A link
   stays a link (`linkTo`), so Cmd-click still opens it in a tab of its own.
   A link a gene's link is drawn as (Anatomy as its groups) is no gene of
   its own and goes to the address it was drawn with.
   @param {NodeListOf<Element> | Element[]} rows */
function navWire(rows) {
  for (var i = 0; i < rows.length; i++) {
    (function (row) {
      var f = geneById(row.getAttribute('data-nav') || '');
      if (!f && row.classList.contains('sb-as-link')) f = { route: row.getAttribute('href') || '', opens: 'address' };
      if (!f) return;
      if (row.tagName === 'A' && f.route) linkTo(/** @type {HTMLAnchorElement} */ (row), f.route);
      row.addEventListener('click', function () { geneOpen(f); });
    })(rows[i]);
  }
}

/* The shared genes' links drawn again from the server, after one of them was
   switched on or off in Meta, Gene registry (`genespage.js`, `rouh/genelab.py`).
   They stand last in their groups, so only they are taken out and put back;
   Rouh's own links, and what is bound to them, are left as they are. */
function navRefresh() {
  return fetch('/api/settings/genes/nav', { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (got) {
      if (!got || !got.groups || !got.genes) return;
      REG.genes = got.genes.genes || REG.genes;
      var old = document.querySelectorAll('#sbGo [data-nav^="shared-"]');
      for (var i = 0; i < old.length; i++) old[i].remove();
      Object.keys(got.groups).forEach(function (g) {
        var panel = $('navGroup-' + g);
        if (!panel || !got.groups[g]) return;
        panel.insertAdjacentHTML('beforeend', got.groups[g]);
      });
      navWire(document.querySelectorAll('#sbGo [data-nav^="shared-"]'));
      navMark(location.pathname);
    })
    .catch(function () {});
}
/* A gene's own address, from its manifest, for the scripts outside the page's modules that link
   to one (`synapse.js` to Models), so a section that moves is linked where it is. */
function geneRoute(/** @type {string} */ id) {
  var f = geneById(id);
  return f && f.route ? String(f.route) : '';
}
window.RouhNav = { refresh: navRefresh, route: geneRoute };

/* Anatomy's groups, each with its sections in the order its page stacks them, from the
   gene manifests (`genes.anatomy`): {id, name, route, sections: [{id, name, gene, route}],
   lists: its menu's lists of rows, five of them in Connections}. */
function anatomyGroups() {
  return /** @type {{id: string, name: string, route: string, sections: {id: string, name: string, title?: string, gene: string, route: string}[], lists: {id: string, name: string, rows: {section: string, item: string, name: string, route: string}[]}[]}[]} */ (
    REG.anatomy || []);
}

/* The old names of the sections moved on 4 November 2026 (`genes.MOVED`), whose old addresses
   are sent on nowhere. */
function anatomyMoved() {
  return /** @type {string[]} */ (REG.moved || []);
}

/* The old addresses of the sections that are a page outside Anatomy now, each with where it is
   (`genes.WENT`): Find an ability, a page of the Gene Pool since 26 December 2026. */
function anatomyWent() {
  return /** @type {Object<string, string>} */ (REG.went || {});
}

/* ---------- Creator only: purple marks (`rouh/creator_marks.py`) ----------

   Petar, 14 December 2026: what is only on his own Creator Rouh, and never on a Rouh instance, is
   marked purple, so he can see what goes out and what stays in and catch a mistake. The server hands
   `#rouhCreatorMarks` only on the Creator Rouh, drawn from the very gates that keep each thing off an
   instance; anywhere else it is `{on: false}` and nothing here runs. Marked:
   - a link of the navigation whose gene is creator-only (`data-nav`);
   - any link inside Rouh whose address is a creator-only page (`a[href]`);
   - anything that says whose it is (`data-creator-key="switch:<name>"`, `lean:<job>`, `rule-scope:creator`);
   - and the whole window, framed, while the page open is a creator-only page. */
/** @type {{on: boolean, said?: string, switches?: string[], genes?: string[],
    routes?: {route: string, creator: boolean}[], lean?: string[], rule_scope?: string, gates?: string[]}} */
var CM = { on: false };
try {
  var cmRaw = $('rouhCreatorMarks');
  if (cmRaw) CM = JSON.parse(cmRaw.textContent || 'null') || CM;
} catch (err) {}
var CM_SAID = CM.said || 'Creator only, not on instances';
/** @type {Object<string, boolean>} */
var CM_KEYS = {};
(CM.switches || []).forEach(function (n) { CM_KEYS['switch:' + n] = true; });
(CM.lean || []).forEach(function (n) { CM_KEYS['lean:' + n] = true; });
(CM.genes || []).forEach(function (n) { CM_KEYS['gene:' + n] = true; });
if (CM.rule_scope) CM_KEYS['rule-scope:' + CM.rule_scope] = true;
(CM.gates || []).forEach(function (n) { CM_KEYS[n] = true; });
/** Gene addresses, longest first, so a page is judged by the gene address it most nearly is. */
var CM_ROUTES = (CM.routes || []).filter(function (r) { return r.route && r.route !== '/'; })
  .sort(function (a, b) { return b.route.length - a.route.length; });

/** Whether an address inside Rouh is a creator-only page. @param {string} path */
function creatorPage(path) {
  if (!CM.on) return false;
  var p = String(path || '').replace(/\/+$/, '') || '/';
  for (var i = 0; i < CM_ROUTES.length; i++) {
    var r = CM_ROUTES[i].route;
    if (p === r || p.indexOf(r + '/') === 0) return !!CM_ROUTES[i].creator;
  }
  return false;
}

/** Marks one element, once: the purple edge, and the words when the pointer rests on it.
    @param {Element} n */
function creatorMark(n) {
  if (n.classList.contains('cr-only')) return;
  n.classList.add('cr-only');
  var t = n.getAttribute('title');
  n.setAttribute('title', t ? t + ' (' + CM_SAID + ')' : CM_SAID);
}

/** @param {Element} n */
function creatorOf(n) {
  var key = n.getAttribute('data-creator-key');
  if (key) return !!CM_KEYS[key];
  var nav = n.getAttribute('data-nav');
  if (nav && CM_KEYS['gene:' + nav]) return true;
  if (n.tagName === 'A') {
    var a = /** @type {HTMLAnchorElement} */ (n);
    var href = a.getAttribute('href') || '';
    if (!href || href.charAt(0) === '#' || /^[a-z]+:/i.test(href) && a.origin !== location.origin) return false;
    return creatorPage(a.pathname);
  }
  return false;
}

var cmPath = '';
/** What each element was last judged by, so a sweep looks again only at what is new or changed. */
var cmSeen = new WeakMap();
function creatorSweep() {
  if (!CM.on) return;
  var all = document.querySelectorAll('[data-creator-key], [data-nav], a[href]');
  for (var i = 0; i < all.length; i++) {
    var n = all[i];
    var sig = (n.getAttribute('data-creator-key') || '') + '|' + (n.getAttribute('data-nav') || '') + '|' + (n.getAttribute('href') || '');
    if (cmSeen.get(n) === sig) continue;
    cmSeen.set(n, sig);
    if (!n.classList.contains('cr-only') && creatorOf(n)) creatorMark(n);
  }
  if (location.pathname !== cmPath) {
    cmPath = location.pathname;
    document.documentElement.classList.toggle('cr-page', creatorPage(cmPath));
  }
}

if (CM.on) {
  var cmSoon = 0;
  var cmLater = function () {
    if (cmSoon) return;
    cmSoon = window.setTimeout(function () { cmSoon = 0; creatorSweep(); }, 250);
  };
  document.documentElement.classList.add('cr-here');
  var cmTag = document.createElement('div');
  cmTag.className = 'cr-page-tag';
  cmTag.setAttribute('aria-hidden', 'true');
  cmTag.textContent = 'Only on your Rouh, not on other people\'s';
  document.body.appendChild(cmTag);
  new MutationObserver(cmLater).observe(document.body, { childList: true, subtree: true });
  window.addEventListener('popstate', cmLater);
  // An address changed by the page itself changes no markup at times: looked at once a second.
  window.setInterval(function () { if (location.pathname !== cmPath) creatorSweep(); }, 1000);
  creatorSweep();
}

export { anatomyGroups, anatomyMoved, anatomyWent, dotsRoll, geneFound, geneGo, geneIcon, geneOfSection, navGroupShow, navMark, navNowCount };
