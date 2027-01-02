/* Rouh's page, small helpers (section 1 of what was one app.js).
 *
 * The first module: nothing runs before it. app.js says how the modules are
 * put in order.
 */
/* ------------------------------------------------------------------ 1 */

// An element by its id. `any`, because each caller knows which kind of element
// that id is and uses it as one - an input's value, a canvas's context - and
// a cast at every one of a few thousand calls would say nothing the id does not.
/** @type {(id: string) => any} */
var $ = function (id) { return document.getElementById(id); };

/**
 * @template {string} K
 * @param {K} tag
 * @param {string | null} [cls]
 * @param {unknown} [text]
 * @returns {K extends keyof HTMLElementTagNameMap ? HTMLElementTagNameMap[K] : HTMLElement}
 */
function el(tag, cls, text) {
  var n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = String(text);
  return /** @type {any} */ (n);
}

function esc(s) {
  return String(s).replace(/[&<>"]/g, function (c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
  });
}

/* A screen of the canvas is laid out by the width it is given, not the window's. That width is measured here and
   written on the element as `data-cq`, a word for each line it is past ("settings-max-560" while it is 560 px wide or
   less, "wl-min-..." while it is that wide or more), which its styles read: `.x:where([data-cq~="wl-max-560"] *)`.
   It is what a container query says, without the size container: in Safari's engine a size container round something
   that scrolls loses the place in it each time a part is drawn again (app.css, `#settingsView`). A line a style reads
   is in this list, and the other way round. */
/** @type {Record<string, {min?: number[], max?: number[]}>} */
var CQ_LINES = {
  settings: { max: [560] }, rules: { min: [1000], max: [559, 719] }, rulelist: { max: [600] },
  clock: { min: [600], max: [460, 520] }, gree: { max: [330, 620] }, trv: { max: [720] }, readingpop: { min: [500] },
  mu: { min: [470] }, mr: { min: [470] }, prov: { min: [760] }, pm: { min: [440] },
  pa: { max: [420] }, pl: { max: [440, 460] }, pr: { max: [420] },
  acbody: { min: [760], max: [520] }, dcbody: { min: [760] }, nf: { max: [760] },
  hhbody: { min: [700], max: [420, 520, 560] }, hb: { max: [480, 560, 760] },
  inc: { min: [1001], max: [640, 860, 1000] }, rml: { min: [760], max: [560] },
  syn: { min: [900, 1000, 1100, 1200], max: [480, 520, 560, 1199] },
  tr: { max: [560, 620, 640, 700, 860, 1100] }, wl: { max: [560, 760, 1000, 1100] },
  // Live's three measure themselves: 454 is a 480 px place less the box's own padding and line.
  chathead: { max: [520] }, lvp: { min: [760] }, lvs: { max: [620] }, lva: { min: [454], max: [453.98] },
};
/** The boxes that are in the page from the start; the rest are given to `cqWatch` where they are made. */
var CQ_HERE = {
  settings: '#settingsView', rules: '#memoryView', rulelist: '#memoryBody', clock: '.clock-body',
  readingpop: '.reading-pop', mu: '.mu-list', mr: '.mr-list', prov: '.prov-list', acbody: '#actionsBody',
  dcbody: '#decisionsBody', nf: '#nfBody', hhbody: '#handholdingBody', hb: '#heartbeatBody, #beatsBody',
  chathead: '#chatCol .crumb', rml: '.rml-wrap', syn: '#synBody', wl: '#watchBody', gree: '#greetingsBody', trv: '#travelBody', lvp: '.lv-people', lvs: '.lv-start',
};
/** @type {Record<string, number>} */
var CQ_LAST = {};
/** @type {WeakMap<Element, string>} */
var CQ_NAMES = new WeakMap();
/** @param {Element} box @param {number} width */
function cqSay(box, width) {
  var name = CQ_NAMES.get(box) || '', lines = CQ_LINES[name] || {};
  var words = (lines.min || []).filter(function (n) { return width >= n; }).map(function (n) { return name + '-min-' + n; })
    .concat((lines.max || []).filter(function (n) { return width <= n; }).map(function (n) { return name + '-max-' + n; })).join(' ');
  if (box.getAttribute('data-cq') !== words) box.setAttribute('data-cq', words);
  // What a style needs the width itself for: a beat opened under its row, the testers' panel.
  if (name === 'hb' || name === 'tr') /** @type {HTMLElement} */ (box).style.setProperty('--cq-w', width + 'px');
}
// Told after the layout and before the picture, so a first look is never at the wrong width. A box that is put away
// has no width: it keeps what it last said.
var CQ_WATCH = window.ResizeObserver ? new ResizeObserver(function (seen) {
  seen.forEach(function (e) {
    var width = e.contentRect.width;
    if (!width) return;
    CQ_LAST[CQ_NAMES.get(e.target) || ''] = width;
    cqSay(e.target, width);
  });
}) : null;
/** Measure this box from now on, by the lines of `name`. One drawn again starts at the width the last one had.
 *  @param {Element} box @param {string} name */
function cqWatch(box, name) {
  CQ_NAMES.set(box, name);
  if (CQ_LAST[name]) cqSay(box, CQ_LAST[name]);
  if (CQ_WATCH) CQ_WATCH.observe(box);
}
Object.keys(CQ_HERE).forEach(function (name) {
  document.querySelectorAll(CQ_HERE[name]).forEach(function (box) { cqWatch(box, name); });
});
window.RouhCq = cqWatch;

/* The one main button of a screen (‹owner›, 2 January 2027, task 259: the important or primary button is yellow). Each
   main button draws with --main (midnight.css, part 3), so one alone on a screen is yellow with nothing done here. Where
   several stand together at most one keeps it: the one in the window on top, then the one marked `data-main-btn`, then
   the one of the form being filled in, then the only one on the screen that is open beside the chat. Otherwise none is the main step, and all keep the blue (`data-not-main`).
   It runs only where the yellow is on. */
var MAIN_BTNS = '.primary, .ac-main, .ou-primary, .ct-save, .ab-yes, .pp-go, .ib-step-go, .pe-go, .aps-strong, .bx-primary, .dc-main, '
  + '.dv-primary, .pair-bar-go, .hh-main, .hb2-cta, .inc-primary, .mc-primary, .nf-primary, .off-primary, '
  + '.is-main, .pr-save, .rc-zip, .th-primary, .tr-primary, .wl-primary';
/** @param {Element} e */
function mainSeen(e) {
  return !e.closest('[inert], [aria-hidden="true"]') && (e.checkVisibility ? e.checkVisibility({ visibilityProperty: true }) : e.getClientRects().length > 0);
}
function mainButton() {
  // bounded: the main buttons of one screen, a handful
  var all = Array.prototype.slice.call(document.querySelectorAll(MAIN_BTNS)).filter(mainSeen);
  var over = all.filter(function (e) { return e.closest('dialog[open], [role="dialog"], [role="alertdialog"]'); });
  var from = over.length ? over : all, form = document.activeElement && document.activeElement.closest('form');
  var one = from.length === 1 ? from[0] : from.filter(function (e) { return e.hasAttribute('data-main-btn'); })[0]
    || (form && from.filter(function (e) { return form.contains(e); })[0]) || null;
  // A screen beside a chat that has one of its own ("Set up chat" before the first key): what was opened goes first.
  var opened = one ? [] : from.filter(function (e) { return e.closest('#canvasPanel'); });
  if (opened.length === 1) one = opened[0];
  // The menu open over a screen has its own, Chats: one yellow button in sight, so the screen under it goes blue.
  var chats = document.getElementById('generalRow');
  if (!over.length && chats && chats.getClientRects().length && chats.getBoundingClientRect().right > 0 && mainSeen(chats)
    && !document.documentElement.classList.contains('chats-list')) one = null;
  all.forEach(function (e) { if (e.hasAttribute('data-not-main') !== (e !== one)) e.toggleAttribute('data-not-main', e !== one); });
}
if (document.documentElement.dataset.main === 'yellow' && window.MutationObserver) {
  var mainDue = 0, mainSoon = function () {
    if (mainDue) return;
    mainDue = window.setTimeout(function () { mainDue = 0; mainButton(); }, 120);
  };
  new MutationObserver(mainSoon).observe(document.body, { childList: true, subtree: true, attributeFilter: ['hidden', 'class', 'open', 'inert'] });
  document.addEventListener('focusin', mainSoon);
  mainSoon();
}

/* A silo as a small chip: its colour as a dot and its name (rouh/silos.py). `c`
   is {key, name, colour}, the colour as #rrggbb; a page that lists a thing's
   label draws one per silo, in the account's order. */
/**
 * @param {{key?: string, name?: string, colour?: string}} c
 * @returns {HTMLSpanElement}
 */
function siloChip(c) {
  var chip = el('span', 'silo-chip');
  if (c && /^#[0-9a-f]{6}$/i.test(c.colour || '')) chip.style.setProperty('--silo', c.colour);
  if (c && c.key) chip.setAttribute('data-silo', c.key);
  chip.appendChild(el('span', 'silo-dot'));
  chip.appendChild(el('span', 'silo-name', (c && c.name) || ''));
  return chip;
}

/* A thing's label as chips in a row, or nothing when it is in no silo. */
/**
 * @param {Array<{key?: string, name?: string, colour?: string}>} list
 * @param {string} [cls]
 * @returns {HTMLSpanElement | null}
 */
function siloChips(list, cls) {
  if (!list || !list.length) return null;
  var row = el('span', 'silo-chips' + (cls ? ' ' + cls : ''));
  row.setAttribute('aria-label', 'Silos: ' + list.map(function (c) { return c.name; }).join(', '));
  list.forEach(function (c) { row.appendChild(siloChip(c)); });
  return row;
}

function clamp(v, lo, hi) { return v < lo ? lo : v > hi ? hi : v; }

function now() { return Date.now(); }

function safeParse(s) { try { return JSON.parse(s); } catch (e) { return null; } }

function hexToRgb(h) {
  h = String(h).trim();
  var m = /^#?([0-9a-f]{6})$/i.exec(h);
  if (m) {
    var n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  var m2 = /rgba?\(([^)]+)\)/i.exec(h);
  if (m2) {
    var p = m2[1].split(',').map(function (x) { return parseInt(x, 10) || 0; });
    return [p[0] || 0, p[1] || 0, p[2] || 0];
  }
  return [94, 194, 255];
}

/* A link in Rouh is a link (fr_dd6276f8a9d6).

   Petar, 5 October 2026: "The links are still not clickable with Command so
   they open in a new tab, or by right-clicking and opening in a new tab.
   Maybe that's because they're not links". They were not: the sidebar's
   Task browser, Runs, Reminders and the rest were buttons, and a button has
   no address for a browser to open anywhere else. The fix of 2 October
   (a6300990) was for links inside a framed page, and never reached these.

   So whatever takes the person somewhere is an `<a href>` at the address of
   where it goes, made one here, and this is the whole of how it behaves:

   - a plain press stays in this tab and does exactly what the control
     always did - the address is not loaded, the page's own handler opens
     the place the way it always has;
   - Cmd, Ctrl or Shift held, or the middle button, is the browser's: the
     press never reaches this page's handlers, so the tab the person is in
     does not move, and the browser opens the address in a new tab or
     window the way it opens any link;
   - right-click has Open link in new tab, Copy link address and the rest,
     because it is a link.

   Alt is not in the list: on a link it downloads the page, which is never
   what anybody pressing a row meant. A link whose address depends on what
   is on the screen - the conversation beside a place, Rouh's own chat once
   its id is known - is handed a function, and its address is read again
   whenever a pointer comes over it, it is focused or it is pressed, so the
   one in the status bar, the menu and the new tab is always the current
   one.

   One control can go somewhere at one time and do something at another:
   the chip at the top of a conversation opens the task or the project the
   chat is in, and on Rouh's own chat it opens Search. With no address it
   is a button for as long as it has none - its role, a place in the Tab
   order, and Enter and Space pressing it - so it is never a link to
   nowhere. */
var LINK_HREF = new WeakMap();

/**
 * @template {HTMLElement} T
 * @param {T} a an `<a>`
 * @param {string | (() => string)} href where it goes, or how to work it out
 * @returns {T}
 */
function linkTo(a, href) {
  a.setAttribute('data-inapp', '');
  if (typeof href === 'function') {
    LINK_HREF.set(a, href);
    linkFresh(a);
  } else {
    LINK_HREF.delete(a);
    linkSet(a, href);
  }
  return a;
}

/** @param {Element} a */
function linkFresh(a) {
  var f = LINK_HREF.get(a);
  if (!f) return;
  var h = '';
  try { h = f() || ''; } catch (err) {}
  linkSet(a, h);
}

/** @param {Element} a @param {string} h */
function linkSet(a, h) {
  if (h) {
    if (a.getAttribute('href') !== h) a.setAttribute('href', h);
    if (a.getAttribute('role') === 'button') {
      a.removeAttribute('role');
      a.removeAttribute('tabindex');
    }
    return;
  }
  a.removeAttribute('href');
  if (!a.hasAttribute('role')) {
    a.setAttribute('role', 'button');
    a.setAttribute('tabindex', '0');
  }
}

/** @param {MouseEvent} e */
function browserTakes(e) {
  return !!(e.button || e.metaKey || e.ctrlKey || e.shiftKey);
}

/** @param {Event} e @returns {Element | null} */
function inAppLink(e) {
  var t = /** @type {Element} */ (e.target);
  return t && t.closest ? t.closest('a[data-inapp]') : null;
}

// On the window and in capture, so it is first: nothing of this page's own
// sees a press the browser is to have. That holds for every link on the
// page, not only the ones made here: the quests, the heartbeat, the beats
// and payments draw their own `<a href>`s and took every press on them,
// Cmd's too, and a link pressed with Cmd is the browser's whoever drew it.
// A plain press is the page's only on the links made by `linkTo`; any other
// link goes on doing what its own handler, or the browser, does with it.
window.addEventListener('click', function (e) {
  var t = /** @type {Element} */ (e.target);
  var a = t && t.closest ? t.closest('a[href]') : null;
  if (!a) return;
  var href = a.getAttribute('href') || '';
  if (!href || href.charAt(0) === '#' || /^javascript:/i.test(href)) return;
  // A button on a card that is a link (a run's archive, its dots) is that
  // button's press, held keys and all, and never the link's: Chrome follows
  // the link around a button pressed with Shift unless it is told not to.
  var inner = t.closest('button, input, select, textarea, label');
  if (inner && a.contains(inner)) { e.preventDefault(); return; }
  // Shift and Alt together mark a part where Mark several parts is on (`rouh/build_deft.py`,
  // mark_many, which listens next): that press is the page's, not the browser's.
  if (e.altKey && e.shiftKey && document.documentElement.classList.contains('deft-marking')) return;
  if (browserTakes(e)) { e.stopImmediatePropagation(); return; }
  if (a.hasAttribute('data-inapp')) e.preventDefault();
}, true);
// A link with no address for now is a button, and a button is pressed from
// the keyboard as well (`linkSet`). Last, on the way back up, so a control
// that already answers its own keys (a run's card) is not pressed twice.
window.addEventListener('keydown', function (e) {
  if ((e.key !== 'Enter' && e.key !== ' ') || e.defaultPrevented) return;
  var t = /** @type {Element} */ (e.target);
  if (!t || !t.matches || !t.matches('a[data-inapp][role="button"]')) return;
  e.preventDefault();
  /** @type {HTMLElement} */ (t).click();
});
['pointerover', 'focusin', 'pointerdown', 'contextmenu'].forEach(function (type) {
  window.addEventListener(type, function (e) {
    var a = inAppLink(e);
    if (a) linkFresh(a);
  }, true);
});

/* Whether the navigation is a drawer laid over the page rather than a column
   beside it, and so the orb's circle is the menu button (`sbSize` in
   app/controls.js, `orbMenuButton` in app/orb.js, and the drawer layout at
   the foot of app.css). It is, at every width, since 12 October 2026.

   It was a phone's alone, then a tablet's too and any window under 1100
   pixels (Petar, 10 October 2026: "Can you just extend whatever we did for
   mobile to be valid for tablet too?"), and a desk kept the docked column
   with the orb in the top left corner. Petar, 12 October 2026
   (fr_9133d49e9c12): "menu on the desktop should be the same as mobile. Orb
   is down and is used as open menu button. navigation slides the same way,
   same organization of content." So a desk is a drawer too, and the one
   question every caller asks always has the one answer. */
function drawerLayout() {
  return true;
}

/* Whether a box that scrolls has no height of its own yet, so where it is
   scrolled to means nothing. Off the screen it measures 0. And for a moment
   as a chat of a strip of forks is put back in its place, the conversation's
   box is as tall as everything in it, taller than the window, and scrolls
   not at all: a place put back then was cut to the very top, and the cards
   read the top in view as the reader going up and read older pages in.
   Petar, 28 November 2026: closing a fork of General left it "scrolled all
   the way at the top" with "tons of old cards". */
/** @param {HTMLElement | null} box */
function scrollerUnsettled(box) {
  if (!box || !box.clientHeight) return true;
  return box.clientHeight > window.innerHeight + 2 && box.scrollHeight <= box.clientHeight + 2;
}

/** For a part of the page that takes a drag for its own: while an Apple Pencil is down on `t`, nothing around it
    scrolls. A finger's first move is cancelled there and that is enough. A pencil's first moves are kept from the
    page (press.js), and once one has gone by uncancelled iOS scrolls what is around `t` whatever is cancelled
    after it: seen on a run's terminal, whose screen slid along with its history (30 December 2026).
    @param {TouchEvent} e @param {Element} t */
function penStill(e, t) {
  if (e.touches.length !== 1 || /** @type {any} */ (e.touches[0]).touchType !== 'stylus') return;
  penFree();
  for (var n = /** @type {HTMLElement | null} */ (t); n; n = n.parentElement) {
    // The window itself too: with the keyboard up iOS slides it over a page that scrolls nowhere.
    if (n !== document.documentElement && !/auto|scroll/.test(getComputedStyle(n).overflow)) continue;
    n.classList.add('pen-held');
    PEN_HELD.push(n);
  }
  // On the thing touched as well: one drawn again under the pencil is off the page, and its end never gets to the window.
  [window, e.target].forEach(function (on) {
    if (!on) return;
    ['touchend', 'touchcancel'].forEach(function (kind) { on.addEventListener(kind, penFree, { capture: true, passive: true, once: true }); });
  });
}
/** @type {HTMLElement[]} */
var PEN_HELD = [];
function penFree() {
  PEN_HELD.splice(0).forEach(function (n) { n.classList.remove('pen-held'); });
}

/** How to ask what a thing is, for the hand at this screen. Since nothing opens on a hover (26 December 2026)
    this line is what teaches it, so it is said in the words' own ink. */
function holdTip() {
  return window.matchMedia && window.matchMedia('(pointer: coarse)').matches
    ? 'Tip: hold your finger on anything to see what it does.'
    : 'Tip: hold the mouse button down on anything to see what it does.';
}
/** Whether hold for help is on (`rouh/hold_help.py`, app/hold_help.js): then the older one-off tips
    and Got it lines step aside for it. */
function holdHelpLive() {
  try {
    var node = document.getElementById('rouhHoldHelp');
    return !!(node && JSON.parse(node.textContent || '{}').on);
  } catch (err) { return false; }
}

/* `go` once the browser has drawn what was just changed: a press's own mark is seen at once, and the
   heavier work after it does not hold that frame back (21 December 2026, "chats and tasks load
   blazingly fast"). A browser that draws no frame (a tab in the background) does not hold `go`
   either: it runs within a tenth of a second whatever happens. @param {() => void} go */
function afterPaint(go) {
  var done = false;
  var run = function () { if (!done) { done = true; go(); } };
  window.requestAnimationFrame(function () { window.setTimeout(run, 0); });
  window.setTimeout(run, 100);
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

/** Whether Chats, the list of every chat, is on the screen (app/chathome.js). The chat it was opened from is
    still this tab's chat behind it, so whatever is that chat's - its activity, its Stop, its unsent words -
    asks this before it is shown on the box, which is a new chat's while the list is up. */
function chatsListOn() { return document.documentElement.classList.contains('chats-list'); }

/** How far down the window the status bar of an iPad or an iPhone reaches (`--sa-t`, app.css): what a script places
    stays under it. 0 where there is none. */
function topEdge() {
  return parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--sa-t')) || 0;
}

/** Whether something on the canvas has been scrolled up past its top edge, for the fade there ("one top edge",
    app.css). One listener for every page on it, now and later. @param {HTMLElement | null} canvas */
function edgeWatch(canvas) {
  if (!canvas) return;
  /** @type {HTMLElement | null} the one that was scrolled last */
  var last = null;
  var paint = function () {
    if (!last) return;
    var at = canvas.getBoundingClientRect(), hit = document.elementFromPoint(at.left + at.width / 2, at.top + 8);
    canvas.classList.toggle('is-scrolled', last.scrollTop > 2 && (!hit || !canvas.contains(hit) || last.contains(hit)));
  };
  canvas.addEventListener('scroll', function (e) {
    var box = /** @type {HTMLElement} */ (e.target);
    if (!topEdge() || !box.getBoundingClientRect || box.scrollHeight - box.clientHeight < 2) return;
    if (box.getBoundingClientRect().top - canvas.getBoundingClientRect().top > 2) return;
    last = box;
    canvas.classList.toggle('is-scrolled', box.scrollTop > 2);
  }, { capture: true, passive: true });
  // A screen opened over it, or closed again: the fade is the one's in front.
  new MutationObserver(paint).observe(canvas, { attributes: true, attributeFilter: ['hidden'], childList: true, subtree: true });
}

export { edgeWatch, topEdge, chatsListOn, laterOf, afterPaint, $, browserTakes, holdHelpLive, holdTip, clamp, drawerLayout, el, esc, hexToRgb, inAppLink, linkFresh, linkTo, now, penStill, safeParse, scrollerUnsettled, siloChip, siloChips };

/** Whether a connection that just went, went because Rouh is starting again on purpose, from what the page
 *  knows without asking: it knew already, the close says so, or Rouh said so just before. Petar,
 *  25 December 2026: "Whenever Rouh restarts because of a new feature, it shouldn't be reconnecting. It
 *  should say 'evolving.'" (`rouh/restarts.py`; checked by `rouh/selfcheck/restart_word.py`).
 *  @param {{known: boolean, code: number, told: number, kept: number, opened: boolean, now: number}} d
 *  `told` is when Rouh said it to this page, `kept` when it last said it to this browser, which counts only
 *  for a page that has had no connection of its own (`opened` false); 0 is never.
 *  @returns {boolean} */
export function wentOnPurpose(d) {
  // 1012 is WebSocket's own "Service Restart": uvicorn closes every socket with it when Rouh is told to
  // stop. A crash, a dead network or a sleeping phone closes with 1006 and never with this.
  if (d.known || d.code === 1012) return true;
  // Rouh goes within seconds of saying so; a drop much later is something else.
  if (d.told > 0 && d.now - d.told < 60 * 1000) return true;
  return !d.opened && d.kept > 0 && d.now - d.kept < 5 * 60 * 1000;
}

/** The same from what `/healthz` answered: Rouh down behind a way in that works (5xx), or a Rouh that
 *  evolved since this page last shook hands. No answer at all (`status` 0) is the connection.
 *  @param {{status: number, said: any, was: null | {started: number, assets: string}}} d @returns {boolean} */
export function probeOnPurpose(d) {
  // The recovery page's service answers for a Rouh that is away, and says when it did not go on purpose.
  if (d.status >= 500) return !(d.said && (d.said.starting === false || d.said.evolving === false));
  const was = d.was, said = d.said;
  if (!was || !said || !said.started || said.started === was.started) return false;
  return !!said.planned || !!(said.assets && was.assets && said.assets !== was.assets);
}

/** How long a build is expected to take, as a run's head says it, or "" for no number. The number is
 * `expected_min` on a build's row (`rouh/build_time.py`, task 232, problem S6): the model's guess from
 * its request, scaled by how past guesses went. Given how long it has taken so far, and while that is
 * well under the estimate, it says what is left ("about 10 min left of 25"), because a tester had to
 * work that out; otherwise "about 25 min expected". The chat's card for the run (app/build_wait.js)
 * and the run's own page (app/runs.js) both say it this way.
 * @param {number} m @param {number} [sofar] minutes so far */
export function expectedWords(m, sofar) {
  if (!(m > 0)) return '';
  var span = function (n) { return n < 60 ? n + ' min' : Math.floor(n / 60) + ' h' + (n % 60 ? ' ' + (n % 60) + ' min' : ''); };
  var left = typeof sofar === 'number' ? Math.round(m - sofar) : 0;
  if (left >= 2) return 'about ' + span(left) + ' left of ' + span(m);
  return 'about ' + span(m) + ' expected';
}

/* ---------- the canvas beside a chat ----------
 *
 * What goes on the canvas - a phone's Content tab - when a chat comes on the screen: the one answer, for
 * every way a chat is opened.
 *
 * Petar, 18 December 2026: "If a chat is related to a task, the task needs to open in the Content tab when I
 * open the chat, no matter whether the chat is the main chat for the task or a subchat of another chat for
 * that task." And on 22 December, from Chats with the Guide in the Content tab: "When I tap on Dancho, it
 * takes me to the chat. And this chat is associated with a task. By the content tab does not change to the
 * task and stays 'Guide'". The chat he pressed was the one open already behind the list, which the page took
 * for a chat that had not moved, so it left the canvas alone; so it did for a sub-chat of the chat open
 * behind the list, and for that sub-chat's parent. A chat the person opens now brings its task whichever
 * chat was open before; only moves the page makes by itself, and a slide along the strip of sub-chats in the
 * conversation, leave the canvas as it is.
 *
 * It decides and touches nothing, so Rouh's own checks hold it on every change (`rouh/selfcheck/chat_canvas.py`).
 */

/** @typedef {object} ChatCanvasState
 *  @property {string} home the task or step the chat belongs to, up the line of chats it came off; '' for none
 *  @property {boolean} opened the person opened this chat: its row, a link, a search result, its address
 *  @property {boolean} stayed the chat was on the screen already, or is a slide along the strip it is on
 *  @property {boolean} addressed an address named what goes beside the chat
 *  @property {boolean} goals the chat was opened from the Goals page, to be read beside it
 *  @property {boolean} on the canvas is on that task, whatever may lie over it
 *  @property {boolean} front the task pages are what is in front on the canvas
 *  @property {boolean} left the chat replaces one just deleted, and the canvas is on the level above it
 *  @property {boolean} tasks the canvas holds a page of the workspace
 */

/** `task` puts the chat's task on the canvas, `bare` clears another task's page off it, `keep` leaves it.
 *  @param {ChatCanvasState} s @returns {'task' | 'bare' | 'keep'} */
export function chatCanvas(s) {
  if (s.addressed || s.goals) return 'keep';
  if (s.home && s.opened) return s.on && s.front ? 'keep' : 'task';
  if (s.stayed) return 'keep';
  if (s.home) return s.on ? 'keep' : 'task';
  if (s.left) return 'keep';
  return s.tasks ? 'bare' : 'keep';
}

/* ---------- one file on its way up ----------
 *
 * Petar, 31 December 2026: "I tried to upload a photo and it gave me error 413 which means nothing." The
 * photo was 421 kB. Rouh was starting again on a new version, and what answers on its address meanwhile (the
 * recovery page, `guard/rescue/service.py`) refused anything over 64 kB with a bare 413. So:
 *
 * - An answer that is not Rouh's own (`notRouh`), or none at all, is Rouh being away, not the file being
 *   wrong: the file is kept, `/healthz` is asked until Rouh is back, and it goes up again by itself.
 * - Only when Rouh is there and the same thing still happens has it failed, and then `uploadWhy` says what is
 *   wrong and what to do, never a number.
 */

/** Whether an answer came from what stands in front of Rouh, or in for it. Rouh says why in its own words
 *  (`error`), so a 413 with none is not Rouh's. @param {number} status @param {any} said */
export function notRouh(status, said) {
  if (said && (said.error || said.why)) return false;
  return status === 413 || status === 502 || status === 503 || status === 504;
}

/** Why a file did not go up, where Rouh itself gave no words. `there` is said when Rouh is known to be up: only
 *  then is a 413 about the file and not the recovery page's. @param {number} status @param {boolean} [there] */
export function uploadWhy(status, there) {
  if (status === 401 || status === 403) return 'You are signed out, so it did not go up. Reload Rouh and sign in again.';
  if (status === 413) {
    return there ? 'It is too big to get through to Rouh. Send a smaller one.'
      : 'Rouh could not take it just now. Try again in a minute, or send a smaller one.';
  }
  if (status === 502 || status === 503 || status === 504) return 'Rouh is restarting, so it did not go up. Try again in a minute.';
  if (status >= 500) return 'Rouh could not save it. Try again.';
  if (!status) return 'It broke off on the way to Rouh. Try again.';
  return 'Rouh did not take it. Try again.';
}

var UP_RESTART = 'Goes up by itself once Rouh is back.';
var UP_AWAY = 'Goes up by itself once you are connected.';

/** Rouh's own answer on `/healthz`: 'up', 'restarting' (something answers in its place) or 'away'.
 *  @returns {Promise<'up'|'restarting'|'away'>} */
function rouhThere() {
  var ctl = new AbortController();
  var late = setTimeout(function () { ctl.abort(); }, 8000);
  return fetch('/healthz', { cache: 'no-store', credentials: 'same-origin', signal: ctl.signal }).then(function (r) {
    return r.json().catch(function () { return null; }).then(function (said) {
      return /** @type {'up'|'restarting'} */ (r.ok && said && said.ok ? 'up' : 'restarting');
    });
  }).catch(function () { return /** @type {'away'} */ ('away'); })
    .finally(function () { clearTimeout(late); });
}

/** Those words where a Retry button stands beside them, which says the last of them. @param {string} words */
export function besideRetry(words) { return words.replace(/ Try again\.$/, ''); }

/** Send one file up, and wait for Rouh when it is not there. Exactly one of `done` and `failed` is called,
 *  unless it is aborted; `waiting` as often as what it waits for changes, and with '' as it goes up again.
 *  @param {string} url @param {FormData} form
 *  @param {{progress?: (part: number) => void, waiting?: (words: string) => void, done: (said: any) => void,
 *    failed: (words: string) => void}} on
 *  @returns {{abort: () => void}} */
export function sendUp(url, form, on) {
  var xhr = /** @type {XMLHttpRequest | null} */ (null);
  var timer = 0, over = false, looking = false, words = '';
  //: How often it failed with Rouh itself there in between, never away.
  var broke = 0;

  function end() {
    over = true;
    clearTimeout(timer);
    window.removeEventListener('online', look);
    window.removeEventListener('rouh:socket-back', look);
  }
  /** @param {string} now */
  function say(now) {
    if (now === words) return;
    words = now;
    if (on.waiting) on.waiting(now);
  }
  function go() {
    say('');
    var x = xhr = new XMLHttpRequest();
    x.open('POST', url);
    x.upload.onprogress = function (e) {
      if (!over && on.progress && e.lengthComputable) on.progress(e.total ? e.loaded / e.total : 0);
    };
    x.onload = function () {
      if (over) return;
      var said = safeParse(x.responseText) || {};
      if (x.status >= 200 && x.status < 300 && said.id) { end(); on.done(said); return; }
      if (notRouh(x.status, said)) { wait(x.status); return; }
      end();
      on.failed(said.error || uploadWhy(x.status >= 200 && x.status < 300 ? 500 : x.status));
    };
    x.onerror = function () { if (!over) wait(0); };
    x.send(form);
  }
  /** @param {number} status */
  function wait(status) {
    xhr = null;
    if (++broke > 3) { end(); on.failed(uploadWhy(status, true)); return; }
    say(status ? UP_RESTART : UP_AWAY);
    timer = window.setTimeout(look, 800 * broke * broke);
  }
  function look() {
    if (over || xhr || looking) return;
    clearTimeout(timer);
    looking = true;
    rouhThere().then(function (there) {
      looking = false;
      if (over) return;
      if (there === 'up') { go(); return; }
      broke = 0;
      say(there === 'restarting' ? UP_RESTART : UP_AWAY);
      timer = window.setTimeout(look, 2000);
    });
  }
  window.addEventListener('online', look);
  window.addEventListener('rouh:socket-back', look);
  go();
  return { abort: function () { if (over) return; end(); if (xhr) xhr.abort(); } };
}
