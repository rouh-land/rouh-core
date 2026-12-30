/* Hold for help: hold anything on the screen to see what it is (`rouh/hold_help.py`).
 *
 * The owner, 15 December 2026: long press or long click on everything shows a simple-English card -
 * what this button, element or page is, why it is there and how to use it - with a link to the right
 * part of the Guide; Help in the navigation is a popup that tells people to hold for info, with the
 * Guide below; and people try it more than once. Designed in `designs/hold-help/` (full tier).
 *
 * One registry (`#rouhHoldHelp`, `rouh/hold_help.json`) and several ways in, each ending at one card:
 * - A hold (finger, pen or mouse) of HOLD_MS without moving MOVE pixels: a ripple fills the thing from
 *   the press, then the card. The release is not a press. Holding the same thing again closes it.
 * - ? outside a box: explain mode, a bar at the top; the next click (or Enter on the focused thing) is
 *   explained instead of pressed. Its bar opens the list of keys (app/newcomer.js), which ? used to.
 * - The keyboard and screen readers: a thing's line is its description when it takes the focus.
 * - Help in the navigation (#helpBtn): how help works on this device, a button to practise on, and the
 *   Guide below. Ctrl or Cmd still opens the Guide in a tab of its own.
 *
 * Nothing opens because a pointer rests on a thing (the owner, 26 December 2026: "it is hard NOT positioning
 * your mouse somewhere where things won't popup"). There was a line of our own here for that, over the
 * browser's tooltip; both are gone, and what a tooltip says is on the card (`RouhAbout`, press.js): the
 * thing's own `data-about` or `title`, and the whole of a name the screen cuts short.
 *
 * Holds that already do something are left alone (OWN): typing, text and links in what is read,
 * pictures, and the orb, whose hold opens it full screen. A row that drags keeps a finger's hold; a mouse
 * drags only as it moves, so holding it still explains it. All of them are explained by ? at a desk.
 *
 * Learning it: what is held is told to the server with the person's own date, and once they have held
 * things on `need` (3) different days it is learned. Until then one small line reminds them, spaced
 * by `gaps` days and never on a day they held something, and once a day at most a hint when they go
 * back and forth between the same screens. Never a dialog. The owner's list of what is held most is in
 * About you (#holdHelpCard).
 *
 * Outside the chain, like app/help_spots.js, and imported by app.js after it.
 */
import { $, el, holdTip, topEdge } from 'app/helpers.js';
import { goToAddress } from 'app/cards.js';
import { sidebarDone } from 'app/controls.js';
import { keysShow, newcomerOn } from 'app/newcomer.js';

/** @typedef {{route: string, label: string, where?: string, kind?: string}} HoldLink */
/** @typedef {{name: string, say: string, line?: string, route?: string, title?: string, links?: HoldLink[], at?: string[],
 *             heading?: string, own_name?: boolean, kind?: string}} HoldEntry */
/** @typedef {{on: boolean, entries: Record<string, HoldEntry>, learned: boolean, days: string[], reminded: string[],
 *             lost: string, practised: boolean, first: number, gaps: number[], need: number, owner: boolean, aside: string[],
 *             most: {key: string, name: string, holds: number, people: number}[]}} HoldState */
/** @typedef {{key: string, e: HoldEntry, el: HTMLElement, gap?: boolean, own?: string}} Hit */

/** @type {HoldState} */
var S = (function () {
  /** @type {HoldState} */
  var none = { on: false, entries: {}, learned: true, days: [], reminded: [], lost: '', practised: false, first: 0,
               gaps: [], need: 3, owner: false, most: [], aside: [] };
  try {
    var node = document.getElementById('rouhHoldHelp');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    if (!got || !got.on) return none;
    return { on: true, entries: got.entries || {}, learned: !!got.learned, days: got.days || [],
             reminded: got.reminded || [], lost: String(got.lost || ''), practised: !!got.practised,
             first: Number(got.first) || 0, gaps: got.gaps || [0, 1, 2, 4, 7], need: Number(got.need) || 3,
             owner: !!got.owner, most: Array.isArray(got.most) ? got.most : [], aside: Array.isArray(got.aside) ? got.aside : [] };
  } catch (err) { return none; }
}());

var HOLD_MS = 480;
var MOVE = 10;
/* What owns its own hold, or is read rather than pressed. A link Rouh itself draws in a chat, not part of
   what is said there, carries `data-holds` and is held like any button (the ring beside a draft, app/chief.js:
   the owner, 25 December 2026, held it and nothing said what it was). */
var DRAG = '[draggable="true"]';
var OWN = 'textarea, input, select, [contenteditable=""], [contenteditable="true"], img, video, canvas,'
  + ' iframe, #orbOpen, #orbBox, .orb-layer, .transcript a:not([data-holds]), .msg a, .md a, .one-term-wrap, .web-screen,'
  // Back and Forward: held, they list the screens that way (app/bottombar.js).
  + ' .nav-back, .nav-fwd';
/* What a hold may be about when it has no entry of its own: a control that names itself. */
var CONTROL = 'button, [role="button"], a[data-inapp], summary, [role="tab"], [role="menuitem"]';
/* Words someone wrote, drawn as a page: a link or button inside them is theirs, not Rouh's interface. */
var CONTENT = '.transcript a:not([data-holds]), .turn-body a, .md a, .canvas-page .md, .card-body .md, iframe';
/* Its own layer: never explained, but the practice button is held. */
var MINE = '.hl-card, .hl-bar, .hl-line, .hl-help';

/* ---------- what a thing is ---------- */

var BY_ID = /** @type {Record<string, string>} */ ({});
var BY_SEL = /** @type {{sel: string, key: string}[]} */ ([]);
var BY_HEAD = /** @type {Record<string, string>} */ ({});
Object.keys(S.entries).forEach(function (key) {
  var e = S.entries[key];
  (e.at || []).forEach(function (sel) {
    if (/^#[\w-]+$/.test(sel)) BY_ID[sel.slice(1)] = key;
    else BY_SEL.push({ sel: sel, key: key });
  });
  if (key.indexOf('nav:') === 0) {
    BY_HEAD[e.name.toLowerCase()] = key;
    if (e.heading) BY_HEAD[e.heading.toLowerCase()] = key;
  }
});

/* Every selector at once (the ones this browser can read), so the nearly every node that matches none of them is
   told so in one call rather than one for each of 1,428: every link drawn is asked about up to six parents up
   (`guardLinks`), and the Testing suite's job page spent 666 ms there (20 December 2026). */
var ANY_SEL = BY_SEL.filter(function (x) {
  try { document.createDocumentFragment().querySelector(x.sel); return true; } catch (err) { return false; }
}).map(function (x) { return x.sel; }).join(', ');
/** The entry the first of the selectors a node matches stands for, or "". @param {Element} n */
function selKey(n) {
  if (!ANY_SEL || !n.matches(ANY_SEL)) return '';
  for (var j = 0; j < BY_SEL.length; j++) {
    try { if (n.matches(BY_SEL[j].sel)) return BY_SEL[j].key; } catch (err) { /* a selector this browser cannot read */ }
  }
  return '';
}

/** The words a control says of itself: `data-hold-name` where its label says more than a heading should. @param {HTMLElement} n */
function ownName(n) {
  var said = n.dataset.holdName || n.getAttribute('aria-label') || n.dataset.tip || n.innerText || n.textContent || n.getAttribute('title') || '';
  said = String(said).replace(/\s+/g, ' ').trim();
  return said.length > 160 ? said.slice(0, 160).replace(/\s+\S*$/, '') + '…' : said;
}

/** What a thing says about itself: its tooltip's words. @param {Element | null} n @param {boolean} [touch] */
function aboutOf(n, touch) {
  return n && window.RouhAbout ? window.RouhAbout.words(n, touch) : '';
}
/** Whether `words` are not already in what the card says. @param {string} words @param {string} said */
function isNew(words, said) {
  var had = String(said).toLowerCase();
  if (had.indexOf(words.toLowerCase()) >= 0) return false;
  return (words.toLowerCase().match(/[\p{L}\p{N}']+/gu) || []).some(function (w) { return w.length > 1 && had.indexOf(w) < 0; });
}
/** The card's own words for this very thing, under what its kind is: the whole of a name cut short, then
    what its tooltip would have said. @param {Element} from the node held @param {Hit} hit @returns {Hit} */
function withOwn(from, hit) {
  var said = hit.e.name + ' ' + hit.e.say, own = /** @type {string[]} */ ([]);
  var touch = touchFirst();
  /** @param {string} words */
  var add = function (words) {
    if (words && isNew(words, said + ' ' + own.join(' '))) own.push(words);
  };
  // Of a control all of it; of a whole part of the screen only the piece held.
  if (window.RouhAbout) add(window.RouhAbout.cut(hit.el.matches(CONTROL + ', a[href]') ? hit.el : from));
  for (var n = /** @type {Element | null} */ (from); n; n = n.parentElement) {
    add(aboutOf(n, touch));
    if (n === hit.el) break;
  }
  return own.length ? Object.assign({}, hit, { own: own.map(sentence).join('\n') }) : hit;
}

/** The entry a node stands for, walking up a few parents, with its own words. `own` lets a thing that owns
    its hold be explained (? then a click); `mouse` lets one that drags be. @param {EventTarget | null} t
    @param {boolean} [own] @param {boolean} [mouse] @returns {Hit | null} */
function hitOf(t, own, mouse) {
  var hit = entryOf(t, own, mouse);
  return hit && hit.key !== 'practice' && t instanceof Element ? withOwn(t, hit) : hit;
}
/** @param {EventTarget | null} t @param {boolean} [own] @param {boolean} [mouse] @returns {Hit | null} */
function entryOf(t, own, mouse) {
  var start = t instanceof Element ? t : null;
  if (!start || !S.on) return null;
  if (start.closest(MINE)) {
    var practice = /** @type {HTMLElement | null} */ (start.closest('[data-practice]'));
    return practice ? { key: 'practice', e: { name: 'Practice', say: '' }, el: practice } : null;
  }
  if (!own && (start.closest(OWN) || (!mouse && start.closest(DRAG)))) return null;
  // The nearest thing that only has words of its own: explained when no control or entry is around it. A
  // finger held on what is read is choosing words, so there only a mouse or ? asks.
  var plain = /** @type {Hit | null} */ (null);
  for (var n = /** @type {Element | null} */ (start), i = 0; n && i < 6; n = n.parentElement, i++) {
    var h = /** @type {HTMLElement} */ (n);
    var key = (h.id && BY_ID[h.id]) || '';
    if (!key && h.dataset && h.dataset.help) key = h.dataset.help;
    if (!key && h.dataset && h.dataset.nav && S.entries['nav:' + h.dataset.nav]) key = 'nav:' + h.dataset.nav;
    if (!key && h.matches('.run-heading > h3, .run-heading > h2')) {
      var name = String(h.textContent || '').replace(/\s+/g, ' ').trim().toLowerCase();
      key = BY_HEAD[name] || BY_HEAD[name.replace(/^.*\(([^()]+)\)$/, '$1')] || BY_HEAD[name.replace(/\s*\(.*\)$/, '')] || '';
    }
    if (!key) key = selKey(h);
    if (key && S.entries[key]) {
      var e = S.entries[key];
      // One entry for many controls of a kind (each model's lock, each term's "what it means"): the card is
      // named with the control's own words, and says what that kind is and does.
      if (e.own_name) {
        var mine = ownName(h);
        if (mine && mine.toLowerCase() !== e.name.toLowerCase()) e = Object.assign({}, e, { name: mine, kind: e.name });
      }
      return { key: key, e: e, el: h };
    }
    if (h.matches(CONTROL)) {
      // Its own words: the name it shows, and its longer label or tooltip as what it does.
      var shown = String(h.innerText || '').replace(/\s+/g, ' ').trim();
      var label = String(h.getAttribute('aria-label') || '').trim();
      var said = shown && shown.length <= 40 ? shown : ownName(h);
      if (!said) return null;
      var tip = aboutOf(h, touchFirst()) || (label !== said ? label : '');
      return { key: 'own:' + said.slice(0, 60), e: { name: said, say: fallback(h, said, tip) }, el: h, gap: true };
    }
    if (!plain && aboutOf(h)) {
      var words = String(h.innerText || h.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
      plain = { key: 'own:' + (words || aboutOf(h)).slice(0, 60), el: h,
                e: { name: words && words.length <= 160 ? words : sentence(aboutOf(h)), say: words && words.length <= 160 ? sentence(aboutOf(h)) : '' } };
    }
    // Words that are read, not pressed, are the browser's: selecting them, looking them up.
    if (h.matches('p, li, td, pre, code, blockquote, label')) return own || mouse ? plain : null;
  }
  return plain && (own || mouse || !plain.el.closest('.transcript, .md, .canvas-page')) ? plain : null;
}
/* No entry of its own: never "no explanation" (the owner, 15 December 2026: "it said there is no
   explanation for this ... make sure none are empty like that"). What the control says of itself, what it
   is part of, and where to ask; the gap is told to the server, so the owner sees it on Help texts. The
   landing's screen check (`audit` below, `tools/design/record.py screens`) fails on any such control. */
/** @param {HTMLElement} h @param {string} said @param {string} tip */
function fallback(h, said, tip) {
  var parts = [];
  var kind = h.matches('a') ? 'link' : h.matches('[role="tab"]') ? 'tab' : h.matches('summary') ? 'section that opens and closes'
    : h.matches('[role="menuitem"]') ? 'choice in a menu' : h.matches('[role="switch"], [aria-pressed]') ? 'switch' : 'button';
  if (tip && saysMore(tip, said)) parts.push(sentence(tip));
  else parts.push('A ' + kind + ' that reads "' + said + '"' + (tip && tip !== said ? ' (' + tip + ')' : '') + '.');
  var inside = partOf(h);
  if (inside) parts.push('It is part of ' + inside.name + ': ' + sentence(lineOf(inside)));
  else {
    var region = regionOf(h);
    if (region) parts.push('It is in ' + region + '.');
  }
  parts.push('Ask Rouh in the chat what "' + said + '" does here, and it will tell you.');
  return parts.join(' ');
}
/** @param {string} t */
function sentence(t) {
  var s = String(t || '').trim();
  if (!s) return s;
  s = s.charAt(0).toUpperCase() + s.slice(1);
  return /[.!?]$/.test(s) ? s : s + '.';
}
/** The nearest thing around a control that has an entry of its own. @param {HTMLElement} h @returns {HoldEntry | null} */
function partOf(h) {
  for (var n = h.parentElement; n && n !== document.body; n = n.parentElement) {
    var key = (n.id && BY_ID[n.id]) || (n.dataset && n.dataset.help) || '';
    if (!key) key = selKey(n);
    if (key && S.entries[key]) return S.entries[key];
  }
  return null;
}
/** Where on the screen a control sits, in the screen's own words: the nearest labelled part, or the heading
    of the part it is in. @param {HTMLElement} h */
function regionOf(h) {
  for (var n = h.parentElement; n && n !== document.body; n = n.parentElement) {
    var label = n.getAttribute('aria-label');
    if (label && /^(section|article|aside|nav|main|form|dialog|div)$/i.test(n.tagName) && (n.getAttribute('role') || n.tagName !== 'DIV')) {
      return label.replace(/\.$/, '');
    }
    var head = n.querySelector(':scope > h1, :scope > h2, :scope > h3, :scope > header h1, :scope > header h2');
    if (head && head.textContent && head.textContent.trim()) return 'the part headed "' + head.textContent.replace(/\s+/g, ' ').trim().slice(0, 50) + '"';
  }
  return '';
}
/** A selector a person writing its entry can use: its id, or its tag and classes, and where it sits.
    @param {HTMLElement} h */
function pathOf(h) {
  /** @param {Element} n */
  var one = function (n) {
    if (n.id) return '#' + n.id;
    var cls = typeof n.className === 'string' ? n.className.trim().split(/\s+/).filter(function (c) { return c && !/^(on|open|active|busy|hidden|copied|done|go)$/.test(c); }).slice(0, 3) : [];
    var data = ['act', 'kind', 'view', 'tab', 'nav', 'go', 'what', 'mode'].filter(function (d) { return n.getAttribute('data-' + d); })
      .map(function (d) { return '[data-' + d + '="' + n.getAttribute('data-' + d) + '"]'; }).slice(0, 1);
    return n.tagName.toLowerCase() + cls.map(function (c) { return '.' + c; }).join('') + data.join('');
  };
  var me = one(h);
  if (h.id) return me;
  for (var n = h.parentElement, i = 0; n && n !== document.body && i < 8; n = n.parentElement, i++) {
    if (n.id) return '#' + n.id + ' ' + me;
  }
  return me;
}
/* ---------- links held for help: no menu of the phone's ----------
   The owner, 15 December 2026, holding the bell on an iPhone: "Some links ... open up other stuff when you
   hold your finger". A control that is a link (the bell, the menu's screens, a task's row) is a real
   <a href> so that it opens like a link; a phone answers a held link with its own menu (iPhone: a preview
   and Open Link, Copy Link, Share; Android: Open in new tab, Copy link address), over the card. Every link
   a hold explains is marked `hl-nocall` (app.css: -webkit-touch-callout: none and no dragging), as it is
   drawn, so that iPhone Safari never offers its menu; a tap still opens it. Links in what is read (a
   message, a page's own words) are not explained by a hold and keep the phone's menu. */
var NOCALL = 'hl-nocall';
/** Mark every link in `root` that a hold explains. @param {ParentNode} root */
function guardLinks(root) {
  if (!S.on) return;
  var links = /** @type {Element[]} */ ([]);
  if (root instanceof Element && root.matches('a[href]')) links.push(root);
  if (root.querySelectorAll) root.querySelectorAll('a[href]').forEach(function (a) { links.push(a); });
  links.forEach(function (a) {
    if (a.classList.contains(NOCALL)) return;
    if (entryOf(a)) a.classList.add(NOCALL);
  });
}
/** The links between a held node and the thing it stands for, marked at the press too, for a link drawn
    in a way the sweep missed. @param {EventTarget | null} t @param {Element} upTo */
function noMenu(t, upTo) {
  for (var n = t instanceof Element ? t : null, i = 0; n && i < 8; n = n.parentElement, i++) {
    if (n.matches('a[href]')) n.classList.add(NOCALL);
    if (n === upTo) break;
  }
  var own = upTo.closest('a[href]');
  if (own) own.classList.add(NOCALL);
}
var GUARD = { nodes: /** @type {Node[]} */ ([]), timer: 0 };
if (S.on && typeof MutationObserver === 'function') {
  new MutationObserver(function (list) {
    list.forEach(function (m) { m.addedNodes.forEach(function (n) { if (n.nodeType === 1) GUARD.nodes.push(n); }); });
    if (GUARD.timer || !GUARD.nodes.length) return;
    GUARD.timer = window.setTimeout(function () {
      GUARD.timer = 0;
      var nodes = GUARD.nodes;
      GUARD.nodes = [];
      nodes.forEach(function (n) { if (n.isConnected) guardLinks(/** @type {Element} */ (n)); });
    }, 60);
  }).observe(document.documentElement, { childList: true, subtree: true });
}
/** Every link on the page now that a hold explains and that a phone would still answer with its own menu:
    what the landing's screen check fails on (`tools/design/record.py`, `CHECK_JS`). @param {boolean} [all] */
function menus(all) {
  if (!S.on) return [];
  guardLinks(document);
  var out = /** @type {string[]} */ ([]);
  document.querySelectorAll('a[href]').forEach(function (node) {
    var a = /** @type {HTMLElement} */ (node);
    if (!all && !drawn(a)) return;
    var hit = entryOf(a);
    if (!hit) return;
    var cs = /** @type {CSSStyleDeclaration & {webkitTouchCallout?: string, webkitUserDrag?: string}} */ (getComputedStyle(a));
    // WebKit says what its menu will do; elsewhere the mark and what it draws stand for it.
    var callout = cs.webkitTouchCallout !== undefined && cs.webkitTouchCallout !== '' ? cs.webkitTouchCallout : (a.classList.contains(NOCALL) ? 'none' : 'default');
    var drag = cs.webkitUserDrag !== undefined && cs.webkitUserDrag !== '' ? cs.webkitUserDrag : 'none';
    if (callout !== 'none' || drag === 'element') out.push(pathOf(a) + ' "' + hit.e.name + '"');
  });
  return out;
}

/** Whether a node is drawn on the screen now. @param {Element} n */
function drawn(n) {
  return !!(n instanceof HTMLElement && n.getClientRects().length && getComputedStyle(n).visibility !== 'hidden');
}
/** Every control on the page now that a hold, a long click or ? would explain with no
    entry of its own: what the landing's screen check fails on (`tools/design/record.py`, `CHECK_JS`).
    `all` also lists ones not drawn at the moment. @param {boolean} [all] */
function audit(all) {
  if (!S.on) return [];
  var out = /** @type {{name: string, at: string, tip: string, shown: boolean}[]} */ ([]);
  var seen = /** @type {Record<string, boolean>} */ ({});
  document.querySelectorAll(CONTROL + ', [data-help]').forEach(function (node) {
    var n = /** @type {HTMLElement} */ (node);
    // What is read rather than pressed: a link in a message, a page's own words.
    if (n.closest(MINE + ', ' + CONTENT)) return;
    var shown = drawn(n);
    if (!shown && !all) return;
    // Never seen or pressed by a person, with why (`aside` in rouh/hold_help.json).
    if (S.aside.some(function (sel) { try { return n.matches(sel); } catch (err) { return false; } })) return;
    var hit = entryOf(n, true);
    if (!hit || !hit.gap || hit.el !== n) return;
    var at = pathOf(n);
    if (seen[at + '|' + hit.e.name]) return;
    seen[at + '|' + hit.e.name] = true;
    out.push({ name: hit.e.name, at: at, tip: n.getAttribute('title') || n.getAttribute('aria-label') || '', shown: shown });
  });
  return out;
}
/** Whether a control's own label says more than its name: "Settings, You" for You does not, so it is not
    shown as if it were an explanation. @param {string} tip @param {string} name */
function saysMore(tip, name) {
  var own = /** @type {string[]} */ (String(name).toLowerCase().match(/[a-z0-9']+/g) || []);
  var plain = ['the', 'a', 'an', 'and', 'or', 'of', 'to', 'in', 'on', 'for', 'it', 'is', 'this', 'settings', 'menu', 'open', 'opens', 'press', 'button'];
  var extra = (/** @type {string[]} */ (String(tip).toLowerCase().match(/[a-z0-9']+/g) || [])).filter(function (w) {
    return own.indexOf(w) < 0 && plain.indexOf(w) < 0;
  });
  return extra.length >= 3;
}
/** @param {HoldEntry} e */
function lineOf(e) {
  if (e.line) return e.line;
  var m = /^(.+?[.!?])(\s|$)/.exec(e.say);
  return m ? m[1] : e.say;
}

/* ---------- telling the server ---------- */

function today() {
  var d = new Date();
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
}
/** @param {string} act @param {string} [key] */
function tell(act, key) {
  return fetch('/api/hold-help', { method: 'POST', credentials: 'same-origin', keepalive: true,
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ act: act, key: key || '', day: today() }) })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (got) {
      if (!got) return;
      S.learned = !!got.learned;
      S.days = got.days || S.days;
      S.reminded = got.reminded || S.reminded;
      S.lost = String(got.lost || S.lost);
      drawCard();
    })
    .catch(function () { /* counted next time, on this device's own record below */ });
}

/* ---------- the card ---------- */

var card = el('div', 'hl-card');
card.id = 'hlCard';
card.setAttribute('role', 'dialog');
card.setAttribute('aria-modal', 'false');
card.setAttribute('aria-labelledby', 'hlName');
card.setAttribute('aria-describedby', 'hlSay hlOwn');
card.hidden = true;
card.innerHTML = '<p class="hl-name" id="hlName"></p><p class="hl-say" id="hlSay"></p><p class="hl-own" id="hlOwn" hidden></p>'
  + '<p class="hl-tip" id="hlTip" hidden>' + holdTip() + '</p>'
  + '<div class="hl-links" id="hlLinks" hidden><p class="hl-links-h" id="hlLinksHead">Learn it in the Guide</p>'
  + '<ul class="hl-link-list" id="hlLinkList" aria-labelledby="hlLinksHead"></ul></div>'
  + '<div class="hl-acts"><button type="button" class="ctl small hl-close" id="hlClose">Close</button></div>';
var ring = el('div', 'hl-ring');
ring.hidden = true;
ring.setAttribute('aria-hidden', 'true');
ring.appendChild(el('i'));
var bar = el('div', 'hl-bar');
bar.id = 'hlBar';
bar.setAttribute('role', 'status');
bar.hidden = true;
bar.innerHTML = '<span>Click anything to see what it is.</span>'
  + '<button type="button" class="ctl small" id="hlKeysBtn">All keys</button>'
  + '<button type="button" class="ctl small" id="hlBarStop">Stop <kbd>Esc</kbd></button>';
var line = el('div', 'hl-line');
line.id = 'hlLine';
line.setAttribute('role', 'note');
line.hidden = true;
line.innerHTML = '<p id="hlLineSay"></p><button type="button" class="hl-line-close" id="hlLineClose" aria-label="Close the tip">'
  + '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'
  + '<path d="M6 6l12 12M18 6L6 18"/></svg></button>';
var help = el('div', 'hl-help');
help.id = 'hlHelp';
help.setAttribute('role', 'dialog');
help.setAttribute('aria-modal', 'false');
help.setAttribute('aria-labelledby', 'hlHelpHead');
help.hidden = true;
help.innerHTML = '<h2 id="hlHelpHead">Hold anything to learn what it is</h2><ul class="hl-ways" id="hlWays"></ul>'
  + '<div class="hl-try" id="hlTry"><button type="button" class="ctl small primary hl-try-btn" id="hlTryBtn" data-practice>Hold me</button>'
  + '<p id="hlTrySay">Try it here: hold this button until it fills.</p></div>'
  + '<div class="hl-acts"><a class="hl-more" id="hlGuide" href="/guide">Open the Guide</a>'
  + '<button type="button" class="ctl small hl-close" id="hlHelpClose">Close</button></div>';
if (S.on) {
  [card, ring, bar, line, help].forEach(function (n) { document.body.appendChild(n); });
  document.body.classList.add('hl-on');
  if (touchFirst()) document.body.classList.add('hl-touch');
}

function touchFirst() {
  return !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
}
function phone() {
  return !!(window.matchMedia && window.matchMedia('(max-width: 600px)').matches);
}

var OPEN = { hit: /** @type {Hit | null} */ (null), back: /** @type {HTMLElement | null} */ (null) };

/* Night 76 (`rouh/first_sure.py`, dot_hold): the round menu button, explained while it carries a red
   dot (? then a click here, or its own (?) icon, app/help_spots.js), says which places want you, by name,
   rather than what the button is in general. */
var SURE_ON = (function () {
  try {
    var node = document.getElementById('rouhFirstSure');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return Array.isArray(got.on) ? got.on : [];
  } catch (err) { return []; }
}());
/** The places with a red dot, as "Decisions, under Now", or [] when the menu has none. */
function redPlaces() {
  var nav = $('sbNav');
  if (!nav || !nav.hasAttribute('data-lit')) return [];
  var out = /** @type {string[]} */ ([]);
  Array.prototype.forEach.call(document.querySelectorAll('.sb-tab[data-lit]'), function (/** @type {HTMLElement} */ tab) {
    var g = tab.getAttribute('data-group') || '';
    var box = ((tab.querySelector('.sb-tab-name') || tab).textContent || '').replace(/\u00ad/g, '').trim();
    var panel = $('navGroup-' + g);
    var rows = /** @type {string[]} */ ([]);
    if (panel) Array.prototype.forEach.call(panel.querySelectorAll('[data-dot], .sb-row-dot'), function (/** @type {HTMLElement} */ d) {
      var hid = d.closest('[hidden]');
      if (hid && panel.contains(hid)) return;
      var row = d.closest('a, button, .sb-row');
      var name = row ? String(((row.querySelector('.sb-row-name') || row).textContent) || '').replace(/\s+/g, ' ').trim() : '';
      if (name && rows.indexOf(name) < 0) rows.push(name.slice(0, 40));
    });
    if (box) out.push(rows.length ? rows.join(', ') + ', under ' + box : box);
  });
  return out;
}
/** What the menu button's red dot is for, in one sentence, or '' with no red dot; counted once a sentence. */
var DOT_TOLD = { said: '' };
function dotWhy() {
  if (SURE_ON.indexOf('dot_hold') < 0) return '';
  var places = redPlaces();
  if (!places.length) return '';
  var said = 'Its red dot: something waits on you in ' + places.join('; and in ') + '. Open the menu and follow the red to it.';
  if (DOT_TOLD.said !== said) {
    DOT_TOLD.said = said;
    fetch('/api/first-sure', { method: 'POST', keepalive: true, credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ switch: 'dot_hold', event: 'asked', detail: places.join('; ').slice(0, 120) }) }).catch(function () {});
  }
  return said;
}
window.RouhDotWhy = dotWhy;
/** @param {Hit} hit @returns {Hit} */
function withDots(hit) {
  if (!hit.el.closest('#orbOpen, #orbBox')) return hit;
  var said = dotWhy(), now = window.RouhOrbSays ? window.RouhOrbSays() : '';
  return Object.assign({}, hit, { own: now || hit.own || '' },
    said ? { e: Object.assign({}, hit.e, { say: said + ' ' + hit.e.say }) } : null);
}
/** @param {Hit} hit @param {boolean} [byKey] */
function show(hit, byKey) {
  helpShow(false);
  hit = withDots(hit);
  $('hlName').textContent = hit.e.name;
  $('hlSay').textContent = hit.e.say;
  var mine = /** @type {HTMLElement} */ ($('hlOwn'));
  mine.textContent = hit.own || '';
  mine.hidden = !hit.own;
  // The tip about holding only where it teaches: on a (?) icon's card, opened by a press. A card opened
  // by holding something needs no tip to hold things (the owner, 15 December 2026: "It is post-factum").
  /** @type {HTMLElement} */ ($('hlTip')).hidden = !hit.el.closest('.help-spot, .page-what');
  drawLinks(hit.e);
  card.hidden = false;
  place(card, hit.el);
  OPEN.hit = hit;
  OPEN.back = byKey ? hit.el : null;
  if (byKey) /** @type {HTMLElement} */ ($('hlClose')).focus({ preventScroll: true });
  if (hit.key !== 'practice-card') held(hit.key);
  if (hit.gap) gapTold(hit);
}
/* A control with no entry, held: told once a visit, so the owner sees it on Help texts. @param {Hit} hit */
var GAPS_TOLD = /** @type {Record<string, boolean>} */ ({});
function gapTold(hit) {
  var at = pathOf(hit.el);
  if (GAPS_TOLD[at]) return;
  GAPS_TOLD[at] = true;
  fetch('/api/hold-help', { method: 'POST', credentials: 'same-origin', keepalive: true,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ act: 'gap', key: hit.key, day: today(),
                           gap: { name: hit.e.name, at: at, page: location.pathname } }) })
    .catch(function () { /* told next time */ });
}

/** Beside the thing at a desk, above it when it is low on the screen; just above the message box on a
    phone. @param {HTMLElement} box @param {HTMLElement} by */
function place(box, by) {
  box.style.left = box.style.top = box.style.bottom = box.style.maxHeight = '';
  if (phone()) {
    var up = aboveComposer();
    box.style.bottom = up + 'px';
    // Never past the top of what can be seen, under the clock and the chat's name.
    box.style.maxHeight = Math.max(150, window.innerHeight - up - 60) + 'px';
    return;
  }
  var r = by.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight;
  var left = Math.min(Math.max(8, r.left), window.innerWidth - w - 8);
  var top = r.top > window.innerHeight * 0.55 ? r.top - h - 8 : r.bottom + 8;
  var compose = $('composer');
  if (compose && compose.getClientRects().length) {
    var c = compose.getBoundingClientRect();
    // Never lying over the message box.
    if (top + h > c.top && top < c.bottom && left + w > c.left && left < c.right) top = c.top - h - 8;
  }
  top = Math.max(8 + topEdge(), Math.min(top, window.innerHeight - h - 8));
  // Pushed back over the thing by a lack of room above and below: it stands to one side of it instead.
  if (top < r.bottom && top + h > r.top && left < r.right && left + w > r.left) {
    if (r.left - w - 8 >= 8) left = r.left - w - 8;
    else if (r.right + 8 + w <= window.innerWidth - 8) left = r.right + 8;
  }
  box.style.left = Math.round(left) + 'px';
  box.style.top = Math.round(top) + 'px';
}
/** How far from the foot of the window the message box's top is, or 8 when it is not on screen. */
function aboveComposer() {
  // Measured against what can be seen: with a phone's keyboard up the window is still as tall as the glass,
  // and its foot, where the card stood until 22 December 2026, is behind the keys.
  var vv = window.visualViewport;
  var foot = vv ? Math.min(window.innerHeight, vv.offsetTop + vv.height) : window.innerHeight;
  var low = Math.max(0, Math.round(window.innerHeight - foot)) + 8;
  var box = $('composer');
  if (!box || !box.getClientRects().length) return low;
  var r = box.getBoundingClientRect();
  if (r.top < 230 || r.top > foot) return low;
  return Math.max(low, Math.round(window.innerHeight - r.top + 8));
}

/** @param {boolean} [back] put the focus back on the thing explained */
function closeCard(back) {
  if (card.hidden) return;
  card.hidden = true;
  var was = OPEN.back;
  OPEN.hit = null;
  OPEN.back = null;
  if (back && was && was.isConnected) was.focus({ preventScroll: true });
}
$('hlClose') && /** @type {HTMLElement} */ ($('hlClose')).addEventListener('click', function () { closeCard(true); });
/* Every place in the Guide that teaches the thing held, the most relevant first, each a real link
   (the owner, 16 December 2026): a tip, a section of one, or a whole topic. A plain press opens it in
   this tab; Ctrl, Cmd, Shift, the middle button and the browser's own menu work as on any link.
   @param {HoldEntry} e */
function drawLinks(e) {
  var list = $('hlLinkList'), box = $('hlLinks');
  if (!list || !box) return;
  list.textContent = '';
  var got = (e.links && e.links.length) ? e.links : (e.route ? [{ route: e.route, label: e.title || 'The Guide', where: '' }] : []);
  got.forEach(function (l) {
    var li = el('li');
    var a = /** @type {HTMLAnchorElement} */ (el('a', 'hl-link'));
    a.href = l.route;
    a.appendChild(el('span', 'hl-link-t', l.label));
    if (l.where) a.appendChild(el('span', 'hl-link-w', l.kind === 'topic' ? 'A whole topic: ' + l.where : l.where));
    li.appendChild(a);
    list.appendChild(li);
  });
  /** @type {HTMLElement} */ ($('hlLinksHead')).textContent = got.length > 1 ? 'Learn it in the Guide, in ' + got.length + ' places'
    : 'Learn it in the Guide';
  box.hidden = !got.length;
}
$('hlLinkList') && /** @type {HTMLElement} */ ($('hlLinkList')).addEventListener('click', function (e) {
  var me = /** @type {MouseEvent} */ (e);
  var a = /** @type {HTMLAnchorElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('a.hl-link'));
  if (!a) return;
  var hit = OPEN.hit;
  if (hit) tell('guide', hit.key);
  if (me.ctrlKey || me.metaKey || me.shiftKey || me.altKey || me.button) return;
  e.preventDefault();
  var to = a.getAttribute('href') || '/guide';
  closeCard();
  // A link followed from the navigation closes it, as its own rows do (`sidebarDone`).
  sidebarDone();
  goToAddress(to);
});

/* ---------- the hold ---------- */

var H = { hit: /** @type {Hit | null} */ (null), x: 0, y: 0, timer: 0, soon: 0, shown: 0, id: -1, type: 'mouse' };

/** @param {HTMLElement} on @param {number} x @param {number} y */
function ripple(on, x, y) {
  var r = on.getBoundingClientRect();
  ring.style.left = r.left + 'px';
  ring.style.top = r.top + 'px';
  ring.style.width = r.width + 'px';
  ring.style.height = r.height + 'px';
  ring.style.borderRadius = getComputedStyle(on).borderRadius || '10px';
  var dot = /** @type {HTMLElement} */ (ring.firstChild);
  dot.style.left = (x - r.left) + 'px';
  dot.style.top = (y - r.top) + 'px';
  ring.style.setProperty('--hl-grow', String(Math.ceil(Math.hypot(r.width, r.height) / 10) + 1));
  ring.classList.remove('go');
  ring.hidden = false;
  void ring.offsetWidth;
  ring.classList.add('go');
}
function rippleStop() {
  ring.hidden = true;
  ring.classList.remove('go');
}
function holdCancel() {
  clearTimeout(H.soon);
  clearTimeout(H.timer);
  H.timer = 0;
  if (!H.shown) H.hit = null;
  rippleStop();
}

window.addEventListener('pointerdown', function (e) {
  // Which kind of pointer pressed last: only a finger or a pen ever loses the menu of a link.
  H.type = e.pointerType || 'mouse';
  if (!S.on || e.button || !e.isPrimary) return;
  H.shown = 0;
  var hit = hitOf(e.target, false, e.pointerType === 'mouse');
  if (!hit) { H.hit = null; return; }
  noMenu(e.target, hit.el);
  H.hit = hit;
  H.x = e.clientX;
  H.y = e.clientY;
  H.id = e.pointerId;
  // The ripple starts only once it is plainly a hold, so a quick press does not flicker.
  clearTimeout(H.soon);
  H.soon = window.setTimeout(function () { if (H.hit === hit) ripple(hit.el, H.x, H.y); }, 140);
  clearTimeout(H.timer);
  H.timer = window.setTimeout(function () {
    H.timer = 0;
    H.shown = Infinity;  // until it is let go, however long the card is read meanwhile
    rippleStop();
    if (!H.hit) return;
    if (H.hit.key === 'practice') { practised(H.hit.el); return; }
    // The same thing held again closes its card.
    if (OPEN.hit && OPEN.hit.key === H.hit.key && !card.hidden) { closeCard(); return; }
    show(H.hit);
  }, HOLD_MS);
}, true);
window.addEventListener('pointermove', function (e) {
  if (!H.timer || e.pointerId !== H.id) return;
  if (Math.abs(e.clientX - H.x) > MOVE || Math.abs(e.clientY - H.y) > MOVE) holdCancel();
}, true);
window.addEventListener('pointerup', function () { if (H.timer) holdCancel(); if (H.shown) H.shown = Date.now(); }, true);
// A cancelled press after the card came keeps its mark: the next press forgets it (pointerdown above).
window.addEventListener('pointercancel', function () { holdCancel(); if (H.shown) H.shown = Date.now(); }, true);
window.addEventListener('scroll', function () { if (H.timer) holdCancel(); }, true);
// Letting go after the card came is not a press, and a held press opens no menu of the phone's.
window.addEventListener('click', function (e) {
  // A press the browser made is a finger that has come up, whether or not it says so. On an iPhone the end of a
  // touch (pointerup and touchend) can be kept back until the next touch, seen after the app's photo panel had
  // been open: the click came 0.1 s after the finger went down and its end seconds later, so a tap on + opened
  // its menu and then this card over it (the owner, 26 December 2026: "I didn't press and hold").
  if (H.timer && e.isTrusted) holdCancel();
  if (H.shown && Date.now() - H.shown < 2500) {
    H.shown = 0;
    H.hit = null;
    e.preventDefault();
    e.stopImmediatePropagation();
    return;
  }
  if (EXPLAIN.on) {
    var t = /** @type {Element} */ (e.target);
    if (t && t.closest && t.closest('.hl-bar')) return;
    var hit = hitOf(e.target, true);
    if (!hit || hit.key === 'practice') return;
    e.preventDefault();
    e.stopImmediatePropagation();
    explain(false);
    show(hit, true);
    tell('explain', hit.key);
  }
}, true);
// A phone's own menu for a held link (Open Link, Copy Link, Share, a preview) never comes over the card:
// Android Chrome opens it on this event; iPhone Safari opens it unless the link is marked (guardLinks).
// Only for a finger or a pen: a mouse's right click keeps the browser's own menu (open in a new tab, copy
// the link's address), as a middle click and Ctrl or Cmd and a click keep opening a new tab (the owner,
// 15 December 2026: "I want to be able on desktop to have real links").
window.addEventListener('contextmenu', function (e) {
  var by = /** @type {PointerEvent} */ (e).pointerType || H.type;
  if (by === 'mouse') return;
  if (H.timer || (H.shown && Date.now() - H.shown < 2500)) { e.preventDefault(); return; }
  if (entryOf(e.target)) e.preventDefault();
}, true);
// Nor does a link held by a finger or a pen start being dragged away.
window.addEventListener('dragstart', function (e) {
  if (H.type !== 'mouse') { if (H.timer || H.shown) e.preventDefault(); return; }
  // A mouse that starts dragging what it held wants it moved, not explained.
  if (H.timer) holdCancel();
  if (H.shown) closeCard();
}, true);
/* With a phone's keyboard up, it stays up: letting go after a hold, and any press on the card or that puts it
   away, leaves the words' focus where it is, so nothing in the layout moves (Petar, 22 December 2026: "I would
   have preferred not to change layout and thus keep keyboard open"). With the keyboard down nothing here opens it. */
var AWAY = 0;
function kbUp() { return document.documentElement.classList.contains('kb-up'); }
window.addEventListener('touchend', function (e) {
  if (H.shown && kbUp() && e.cancelable) e.preventDefault();
}, { capture: true, passive: false });
window.addEventListener('mousedown', function (e) {
  if (!kbUp()) return;
  var t = e.target instanceof Element ? e.target : null;
  if ((t && t.closest('.hl-card')) || Date.now() - AWAY < 700) e.preventDefault();
}, true);
// A press outside an open card or Help closes it.
document.addEventListener('pointerdown', function (e) {
  var t = /** @type {Element} */ (e.target);
  if (!t || !t.closest) return;
  if (!card.hidden && !t.closest('.hl-card') && !(H.hit && OPEN.hit && H.hit.key === OPEN.hit.key)) { AWAY = Date.now(); closeCard(); }
  if (!help.hidden && !t.closest('.hl-help, #helpBtn')) helpShow(false);
}, true);

/* ---------- the keyboard and screen readers ---------- */

document.addEventListener('focusin', function (e) {
  var hit = hitOf(e.target, true);
  if (!hit || hit.key === 'practice' || hit.key.indexOf('own:') === 0) return;
  // Said again each time, for a control whose own words change (Send while Rouh answers).
  if (hit.el.hasAttribute('aria-description') && !hit.el.__hlSaid) return;
  hit.el.__hlSaid = true;
  hit.el.setAttribute('aria-description', lineOf(hit.e) + (hit.own ? ' ' + hit.own : ''));
});

/* ? then a click: explain mode. */
var EXPLAIN = { on: false };
/** @param {boolean} on */
function explain(on) {
  EXPLAIN.on = on;
  document.body.classList.toggle('hl-explaining', on);
  bar.hidden = !on;
  if (on) { closeCard(); helpShow(false); line.hidden = true; }
}
/** Whether the keys go to something being typed in. @param {EventTarget | null} t */
function typing(t) {
  var where = t instanceof Element ? t : null;
  return !!(where && where.closest && where.closest('input, textarea, select, [contenteditable="true"], [contenteditable=""], .one-term-wrap, .web-screen.mine'));
}
window.addEventListener('keydown', function (e) {
  if (!S.on) return;
  if (e.key === '?' && !e.ctrlKey && !e.metaKey && !e.altKey && !typing(e.target)) {
    if (document.querySelector('dialog[open]')) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    explain(!EXPLAIN.on);
    return;
  }
  if (e.key === 'Escape') {
    if (EXPLAIN.on) { e.preventDefault(); e.stopImmediatePropagation(); explain(false); return; }
    if (!card.hidden) { e.preventDefault(); e.stopImmediatePropagation(); closeCard(true); return; }
    if (!help.hidden) { e.preventDefault(); e.stopImmediatePropagation(); helpShow(false); /** @type {HTMLElement} */ ($('helpBtn')).focus(); return; }
  }
  if (EXPLAIN.on && (e.key === 'Enter' || e.key === ' ') && !typing(e.target)) {
    var hit = hitOf(document.activeElement, true);
    if (hit && hit.key !== 'practice') {
      e.preventDefault();
      e.stopImmediatePropagation();
      explain(false);
      show(hit, true);
      tell('explain', hit.key);
    }
  }
}, true);
var keysBtn = /** @type {HTMLButtonElement | null} */ ($('hlKeysBtn'));
if (keysBtn) {
  keysBtn.hidden = !newcomerOn('keys_list');
  keysBtn.addEventListener('click', function () { explain(false); keysShow(); });
}
var stop = $('hlBarStop');
if (stop) stop.addEventListener('click', function () { explain(false); });

/* ---------- Help in the navigation ---------- */

var ICONS = /** @type {Record<string, string>} */ ({
  hand: '<path d="M8 13V6.5a1.5 1.5 0 0 1 3 0V12M11 11V5a1.5 1.5 0 0 1 3 0v6M14 11V6.5a1.5 1.5 0 0 1 3 0V14a6 6 0 0 1-6 6h-.5A5.5 5.5 0 0 1 5 15.5V13a1.5 1.5 0 0 1 3 0"/>',
  key: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h.01M11 10h.01M15 10h.01M8 14h8"/>'
});
function ways() {
  var list = touchFirst()
    ? [['hand', 'Hold your finger on any button, icon or name for a moment. A card says what it is, why it is there and how to use it.']]
    : [['hand', 'Hold the mouse button down on anything for a moment.'], ['key', 'Or press the ? key, then click it, or Tab to it and press Enter.']];
  var ul = $('hlWays');
  if (!ul) return;
  ul.textContent = '';
  list.forEach(function (w) {
    var li = el('li');
    li.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7"'
      + ' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICONS[w[0]] + '</svg>';
    li.appendChild(document.createTextNode(w[1]));
    ul.appendChild(li);
  });
}
/** @param {boolean} on */
function helpShow(on) {
  if (help.hidden === !on) return;
  help.hidden = !on;
  var b = $('helpBtn');
  if (b) b.setAttribute('aria-expanded', on ? 'true' : 'false');
  if (!on) return;
  ways();
  closeCard();
  line.hidden = true;
  var t = $('hlTry');
  if (t) t.classList.remove('done');
  var said = $('hlTrySay');
  if (said) said.textContent = 'Try it here: hold this button until it fills.';
  help.style.left = help.style.top = '';
  if (!phone() && b) {
    var r = b.getBoundingClientRect();
    help.style.left = Math.round(Math.max(8, Math.min(r.left, window.innerWidth - help.offsetWidth - 8))) + 'px';
    help.style.top = Math.round(r.bottom + 8) + 'px';
  }
  /** @type {HTMLElement} */ ($('hlTryBtn')).focus({ preventScroll: true });
  tell('help_opened');
}
if (S.on) {
  var helpBtn = $('helpBtn');
  if (helpBtn) {
    helpBtn.setAttribute('aria-haspopup', 'dialog');
    helpBtn.setAttribute('aria-controls', 'hlHelp');
    helpBtn.setAttribute('aria-expanded', 'false');
    helpBtn.setAttribute('title', 'Help: how to see what anything is, and the Guide');
  }
  // Before the Guide's own handlers (app/runs.js, the link's own in app/address.js): Help is the popup.
  window.addEventListener('click', function (e) {
    var t = /** @type {Element} */ (e.target);
    if (!t || !t.closest || !t.closest('#helpBtn')) return;
    var me = /** @type {MouseEvent} */ (e);
    if (me.ctrlKey || me.metaKey || me.shiftKey || me.button) return;
    if (H.shown) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    helpShow(help.hidden);
  }, true);
}
var helpClose = $('hlHelpClose');
if (helpClose) helpClose.addEventListener('click', function () {
  helpShow(false);
  var b = $('helpBtn');
  if (b) b.focus({ preventScroll: true });
});
var guide = $('hlGuide');
if (guide) guide.addEventListener('click', function (e) {
  var me = /** @type {MouseEvent} */ (e);
  tell('guide', 'help');
  if (me.ctrlKey || me.metaKey || me.shiftKey || me.button) return;
  e.preventDefault();
  helpShow(false);
  goToAddress('/guide');
});
/* Its practice button, held. @param {HTMLElement} btn */
function practised(btn) {
  var box = btn.closest('.hl-try');
  if (box) {
    box.classList.add('done');
    var p = box.querySelector('p');
    if (p) p.textContent = 'That is it. Hold anything else the same way.';
  }
  if (S.days.indexOf(today()) < 0) S.days = S.days.concat([today()]);
  line.hidden = true;
  tell('practised', 'help');
  // The real card, so the first one is seen here.
  helpShow(false);
  show({ key: 'practice-card', el: /** @type {HTMLElement} */ ($('helpBtn')) || btn, e: { name: 'Hold me',
    say: 'This is the card holding shows. Hold any button, icon or name in Rouh the same way to see what it is, why it is there and how to use it.',
    // The Guide stays one press away, as it was in Help: the tip about holding first.
    links: [{ route: '/guide/lesson/hold-help', label: 'Hold anything to see what it is', where: 'Topic 1, Meet Rouh', kind: 'lesson' },
            { route: '/guide', label: 'The whole Guide', where: 'every topic, from the start', kind: 'page' }] } });
}
/* Pressed rather than held: say how. */
var tryBtn = $('hlTryBtn');
if (tryBtn) tryBtn.addEventListener('click', function (e) {
  var box = $('hlTry'), said = $('hlTrySay');
  if (!box || !said || box.classList.contains('done')) return;
  // A keyboard has no hold: Enter here is its practice, and its card says its own way.
  if (/** @type {MouseEvent} */ (e).detail === 0) {
    practised(/** @type {HTMLElement} */ (tryBtn));
    $('hlSay').textContent = 'On a keyboard: press ? outside a box, then Tab to anything and press Enter, and this card says what it is.';
    /** @type {HTMLElement} */ ($('hlClose')).focus({ preventScroll: true });
    return;
  }
  said.textContent = (touchFirst() ? 'Keep your finger on it until it fills.' : 'Keep the mouse button down until it fills.');
});

/* ---------- learned, reminded, lost ---------- */

/** Something held: counted, and today is a day it was used. @param {string} key */
function held(key) {
  if (S.days.indexOf(today()) < 0) S.days = S.days.concat([today()]);
  S.learned = S.learned || new Set(S.days).size >= S.need;
  line.hidden = true;
  tell('held', key);
}
/** @param {string} a @param {string} b */
function daysBetween(a, b) {
  return Math.round((Date.parse(b + 'T12:00:00') - Date.parse(a + 'T12:00:00')) / 864e5);
}
/** @param {number} when */
function dayOf(when) {
  var d = new Date(when * 1000);
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
}
/* A reminder is due when it is not learned, nothing was held today, fewer than `gaps` were shown, none
   today, and its gap has passed since the first visit or the last reminder. */
function remindDue() {
  var now = today();
  if (S.learned || S.days.indexOf(now) >= 0 || S.reminded.indexOf(now) >= 0) return false;
  var n = S.reminded.length;
  if (n >= S.gaps.length) return false;
  var from = n ? S.reminded[n - 1] : (S.first ? dayOf(S.first) : now);
  return daysBetween(from, now) >= S.gaps[n];
}
/** Whether the screen is quiet enough for a small line. */
function quiet() {
  // The menu's own tip says it already (one tip on the screen at a time).
  var menuSays = typeof menuTipDraw === 'function' && menuTip && !menuTip.hidden && menuTip.getClientRects().length > 0;
  return !menuSays && card.hidden && help.hidden && !EXPLAIN.on && !document.querySelector('dialog[open]')
    && !document.querySelector('.help-card:not([hidden])');
}
/** @param {string} words */
function lineShow(words) {
  var say = $('hlLineSay');
  if (say) say.textContent = words;
  line.hidden = false;
  linePlace();
}
function linePlace() {
  if (line.hidden) return;
  line.style.bottom = aboveComposer() + 'px';
  var box = $('composer');
  line.style.left = '';
  line.style.right = '';
  if (!phone() && box && box.getClientRects().length) {
    var r = box.getBoundingClientRect();
    line.style.left = Math.round(Math.max(8, Math.min(r.left, window.innerWidth - line.offsetWidth - 8))) + 'px';
  }
}
var lineClose = $('hlLineClose');
if (lineClose) lineClose.addEventListener('click', function () {
  line.hidden = true;
  tell('reminder_closed');
});
window.addEventListener('resize', function () { linePlace(); if (OPEN.hit && !card.hidden) place(card, OPEN.hit.el); });

if (S.on) {
  // The reminder waits a little after the page opens, and for a quiet screen.
  window.setTimeout(function remind() {
    if (!remindDue()) return;
    if (!quiet() || document.hidden) { window.setTimeout(remind, 15000); return; }
    S.reminded = S.reminded.concat([today()]);
    lineShow(holdTip());
    tell('reminded');
  }, 20000);
  // Back and forth between the same screens within a minute: one hint, once a day, until learned.
  var TRAIL = /** @type {[string, number][]} */ ([]);
  var where = location.pathname + location.search;
  window.setInterval(function () {
    var now = location.pathname + location.search;
    if (now === where) return;
    where = now;
    var t = Date.now();
    TRAIL = TRAIL.filter(function (p) { return t - p[1] < 60000; }).concat([[now, t]]);
    var v = TRAIL.map(function (p) { return p[0]; }), n = v.length;
    if (n < 4 || v[n - 1] !== v[n - 3] || v[n - 2] !== v[n - 4] || v[n - 1] === v[n - 2]) return;
    if (S.learned || S.lost === today() || !line.hidden || !quiet()) return;
    S.lost = today();
    TRAIL = [];
    lineShow('Looking for something? Hold any name in the menu to see what is behind it.');
    tell('lost');
  }, 1000);
}

/* ---------- in the menu: where people look for a thing's meaning ---------- */

/* Until it is learned, one closable line at the top of the navigation (trial 1545: a tester looked for
   what Evolution is in the menu, and the reminder at the foot of the screen was under three layers). */
var menuTip = el('div', 'hl-menu-tip');
menuTip.id = 'hlMenuTip';
menuTip.setAttribute('role', 'note');
menuTip.innerHTML = '<p></p><button type="button" class="hl-line-close" aria-label="Close the tip">'
  + '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'
  + '<path d="M6 6l12 12M18 6L6 18"/></svg></button>';
/** @type {HTMLElement} */ (menuTip.querySelector('p')).textContent = 'Tip: hold any name here to see what it is.';
var MENU = { closed: false };
try { MENU.closed = sessionStorage.getItem('rouh.holdHelp.menuTip') === '1'; } catch (err) { /* shown this visit */ }
function menuTipDraw() {
  var nav = $('sbNav');
  if (!S.on || !nav) return;
  if (!menuTip.isConnected) nav.insertBefore(menuTip, nav.firstChild);
  menuTip.hidden = S.learned || MENU.closed || S.days.indexOf(today()) >= 0;
}
/** @type {HTMLElement} */ (menuTip.querySelector('button')).addEventListener('click', function () {
  MENU.closed = true;
  try { sessionStorage.setItem('rouh.holdHelp.menuTip', '1'); } catch (err) { /* this visit only */ }
  menuTipDraw();
  tell('reminder_closed');
});
menuTipDraw();

/* ---------- About you: Hold for help, and what people hold most ---------- */

guardLinks(document);

function drawCard() {
  if (typeof menuTipDraw === 'function' && menuTip) menuTipDraw();
  var box = $('holdHelpCard');
  if (!box) return;
  box.hidden = !S.on;
  if (!S.on) return;
  var days = Math.min(new Set(S.days).size, S.need);
  var count = $('holdHelpDays');
  if (count) count.textContent = S.learned ? 'You have learned it: no more reminders.'
    : 'You have held things on ' + days + ' of ' + S.need + ' days. Until then a small tip reminds you now and then.';
  var most = $('holdMost');
  if (!most) return;
  most.hidden = !S.owner;
  if (!S.owner) return;
  var list = $('holdMostList');
  if (!list) return;
  list.textContent = '';
  if (!S.most.length) {
    list.appendChild(el('li', 'hl-most-empty', 'Nothing held yet. What people hold most shows here.'));
    return;
  }
  var top = S.most[0].holds || 1;
  S.most.forEach(function (m) {
    var li = el('li');
    li.appendChild(el('b', null, m.name));
    li.appendChild(el('span', null, m.holds + (m.holds === 1 ? ' hold' : ' holds')
      + (m.people > 1 ? ', ' + m.people + ' people' : '')));
    var bar = el('div', 'hl-most-bar');
    bar.setAttribute('aria-hidden', 'true');
    var fill = el('i');
    fill.style.width = Math.max(4, Math.round(m.holds / top * 100)) + '%';
    bar.appendChild(fill);
    li.appendChild(bar);
    list.appendChild(li);
  });
}
drawCard();

/** Whether hold for help is on: the older ways of helping step aside for it. */
function holdHelpOn() { return S.on; }

window.RouhHoldHelp = {
  on: S.on,
  explain: function (/** @type {Element} */ t) { var hit = hitOf(t, true); if (hit) show(hit, true); },
  audit: audit,
  menus: menus,
  /* The owner's own words from Help texts (`helptextspage.js`), on the cards of this page at once;
     every other page reads them from the server when it opens. */
  words: function (/** @type {string} */ key, /** @type {{say?: string, line?: string, links?: HoldLink[]}} */ got) {
    var e = S.entries[key];
    if (!e) return;
    if (got.say) e.say = got.say;
    if (got.line) e.line = got.line;
    if (got.links && got.links.length) {
      e.links = got.links;
      e.route = got.links[0].route;
      e.title = got.links[0].label;
    }
  },
};

export { holdHelpOn };
