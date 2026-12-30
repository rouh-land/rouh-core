/* A button tapped while a field is typed in is pressed on that one tap.

   Rouh's own page loads this, and Rouh puts it into every page it frames on
   the canvas (`pages.frame_script`): a task's or a step's page, the task
   browser, a project's page and every page a job built, with its Ask AI
   drawer and its comments. Each has text boxes with a button beside them.

   Petar, 4 October 2026, on an iPad with the floating keyboard, on the
   Synapse chat (fr_43689e0df2c9): "while my keyboard of the iPad is
   floating, I type and then I try to press buttons to submit stuff and I
   can not for some reason. I have to tap out of the input so keyboard
   disappears and then I can press on buttons". And again on 12 October 2026,
   in the Gene therapy drawer (fr_f180995a3a50), whose Mutate button was the
   one on the screen this did not reach: it sat at the foot of a sheet that
   did not shrink with the keyboard (app.css, under "Gene therapy").

   A tap reaches a button as touchstart and touchend, and then Safari decides
   whether to make a click of it - after a pause, after a hover it may count
   as the whole of the tap, and with a keyboard over part of the window it
   may not make one at all. Whatever it decided, the person's finger went
   down and came up on the button, which is all a press is. So while one of
   this page's own fields has the focus, and so may have a keyboard, a tap
   that starts and ends on the same button without moving is that button
   pressed, there and then, and the click Safari would have made of it is
   cancelled so nothing is pressed twice. The field keeps the focus, so the
   keyboard stays for the next thing typed, the way it does when Send is
   tapped with the keyboard docked.

   Two more ways the tap was lost, each answered here:

   - The page moved under the finger. A keyboard settling, or the screen
     being measured again, can slide the button between the finger going
     down and coming up. The button is the one the finger went down on, and
     where it was then counts as much as where it is now.
   - Something nobody can see was over it: a sheet fading out, still taking
     touches at no opacity. A finger that lands on something invisible goes
     to the button underneath it.

   Only a finger, only while a field is being typed in, and only buttons and
   the things that act like them, which includes a link Rouh opens in place:
   a scroll, a drag, a long press, any other link and everything at any other
   time are the browser's as they always were. */
(function () {
  'use strict';
  if (window.__rouhPress) return;
  window.__rouhPress = true;

  // A link Rouh opens in place (`linkTo`) is pressed like the button it was.
  var PRESSABLE = 'button, [role="button"], a[data-inapp], summary, input[type="button"],' +
    ' input[type="submit"], input[type="reset"], input[type="checkbox"], input[type="radio"]';
  // A finger on glass wanders: 16 pixels is still a tap, and so is a press
  // held for a second and a half, which is how a tap is made when the last
  // one did nothing.
  var MOVE = 16, LONG = 1500;
  var down = null, handled = null;

  // Whether a field of this page's own has the focus, which is the only time
  // an on-screen keyboard can be standing in for part of the window.
  // Into a shadow root as well: a page's comments draw in one, and from out
  // here the focus is on its host and a tap lands on the host.
  function typingHere() {
    var el = document.activeElement;
    while (el && el.shadowRoot && el.shadowRoot.activeElement) el = el.shadowRoot.activeElement;
    if (!el || el === document.body) return false;
    var tag = el.tagName;
    if (tag === 'INPUT') return !/^(button|checkbox|color|file|hidden|image|radio|range|reset|submit)$/i.test(el.type);
    return tag === 'TEXTAREA' || tag === 'SELECT' || !!el.isContentEditable;
  }

  function targetOf(e) {
    var path = e.composedPath ? e.composedPath() : null;
    var t = path && path.length ? path[0] : e.target;
    return t && t.nodeType === 3 ? t.parentElement : t;
  }

  function pressable(t) {
    var b = t && t.closest ? t.closest(PRESSABLE) : null;
    if (!b || b.disabled || b.getAttribute('aria-disabled') === 'true') return null;
    if (b.closest('fieldset[disabled]')) return null;
    return b;
  }

  // Drawn at no opacity, by itself or by anything it sits in.
  function unseen(el) {
    for (var n = el; n && n.nodeType === 1; n = n.parentElement) {
      if (parseFloat(getComputedStyle(n).opacity) < 0.02) return true;
    }
    return false;
  }

  // The button under the finger: the one it landed on, or one under
  // something invisible it landed on. Never one under anything that can be
  // seen, which is the thing the person meant to tap.
  function under(e, p) {
    var b = pressable(targetOf(e));
    if (b || !document.elementsFromPoint) return b;
    var stack = document.elementsFromPoint(p.clientX, p.clientY);
    for (var i = 0; i < stack.length; i++) {
      var el = stack[i];
      if (el === document.documentElement || el === document.body) return null;
      b = pressable(el);
      if (b) return unseen(b) ? null : b;
      if (!unseen(el)) return null;
    }
    return null;
  }

  /* Each finger on its own. A tablet is held, and a thumb resting on the
     glass while the other hand types on a floating keyboard is a second touch
     the whole time: counting every touch on the screen, as this did until 13
     October 2026, let every tap go back to Safari, which makes no click of a
     tap with another finger down either. Only the finger that went down on
     the button is followed, by its own identifier, and any other is left
     alone. */
  function find(list, id) {
    for (var i = 0; list && i < list.length; i++) if (list[i].identifier === id) return list[i];
    return null;
  }

  /* ---------- a pencil's tremble is not a drag (30 December 2026)

     A finger that taps is a tap to the page: iOS says no move until it has plainly gone somewhere. An Apple
     Pencil is followed so finely that every tap comes with moves of a fraction of a pixel. A screen that takes a
     drag for its own (the message box, a run's terminal, the live browser) cancels the first move it is told of,
     and iOS then makes no press of that touch at all: no click, no cursor, no hold. The owner, on an iPad: "It is
     as if pencil is dead. Zero reaction".

     So a pencil's moves are kept from every script until it has gone STILL pixels, and are then told like any
     finger's. iOS itself still sees them all, and starts a scroll of its own at about 10, so a drag that a screen
     means to take is still taken in time. Kept here once, at the window, before anything else hears them. */
  var STILL = 8;
  var pens = {}, penNext = false;
  // Only Apple names the kind on the touch itself; elsewhere the pointer event just before it says so.
  window.addEventListener('pointerdown', function (e) { penNext = e.pointerType === 'pen'; }, { capture: true, passive: true });
  function isPen(p) { return !!p && (p.touchType === 'stylus' || !!pens[p.identifier]); }

  window.addEventListener('touchstart', function (e) {
    for (var id in pens) if (!find(e.touches, +id)) delete pens[id];
    for (var i = 0; i < e.changedTouches.length; i++) {
      var p = e.changedTouches[i];
      delete pens[p.identifier];
      if (p.touchType === 'stylus' || penNext) pens[p.identifier] = { x: p.clientX, y: p.clientY, went: false };
    }
    penNext = false;
  }, { capture: true, passive: true });

  window.addEventListener('touchmove', function (e) {
    var still = e.changedTouches.length > 0;
    for (var i = 0; i < e.changedTouches.length; i++) {
      var p = e.changedTouches[i], pen = pens[p.identifier];
      if (pen && Math.abs(p.clientX - pen.x) <= STILL && Math.abs(p.clientY - pen.y) <= STILL && !pen.went) continue;
      if (pen) pen.went = true;
      still = false;
    }
    if (still) e.stopImmediatePropagation();
  }, { capture: true, passive: true });

  document.addEventListener('touchstart', function (e) {
    // Another finger coming down while one is on a button changes nothing. A pencil does: what is down
    // already is the hand resting on the glass that holds it.
    if (down && find(e.touches, down.id) && !isPen(e.changedTouches[0])) return;
    down = null;
    var p = e.changedTouches[0];
    if (!p || !typingHere()) return;
    var b = under(e, p);
    if (!b) {
      landed(targetOf(e), p, e.touches.length);
      return;
    }
    down = { b: b, id: p.identifier, x: p.clientX, y: p.clientY, at: Date.now(), n: e.touches.length };
  }, { capture: true, passive: true });

  document.addEventListener('touchmove', function (e) {
    if (!down) return;
    var p = find(e.changedTouches, down.id);
    if (p && (Math.abs(p.clientX - down.x) > MOVE || Math.abs(p.clientY - down.y) > MOVE)) {
      missed(down, 'moved', p);
      down = null;
    }
  }, { capture: true, passive: true });

  document.addEventListener('touchcancel', function (e) {
    if (down && find(e.changedTouches, down.id)) { missed(down, 'cancelled', null); down = null; }
  }, { capture: true, passive: true });

  document.addEventListener('touchend', function (e) {
    var d = down;
    if (!d) return;
    var p = find(e.changedTouches, d.id);
    if (!p) return;
    down = null;
    if (!typingHere()) return missed(d, 'not typing', p);
    if (Date.now() - d.at > LONG) return missed(d, 'long', p);
    if (Math.abs(p.clientX - d.x) > MOVE || Math.abs(p.clientY - d.y) > MOVE) return missed(d, 'moved', p);
    // Still a button that can be pressed: the page may have changed under it
    // while it was held. Where it is now is not asked: the finger went down on
    // it and came up where it went down, and a button the page slid away in
    // between is still the one that was tapped.
    if (!d.b.isConnected || pressable(d.b) !== d.b) return missed(d, 'gone', p);
    // No click from the browser, which would go to whatever is on top, and no
    // mousedown taking the focus away.
    if (e.cancelable) e.preventDefault();
    handled = { b: d.b, at: Date.now() };
    note(d.b, 'pressed', p, d);
    d.b.click();
  }, { capture: true, passive: false });

  /* ---------- what happened to a tap made while typing, in the event log

     So that a tap that is still lost says where it went rather than leaving
     only a person saying it did nothing (`ui.tap` in rouh/events.py). Numbers
     and the names of controls only, the way every other event is: never what
     is in a field. Rouh's own page only, which is where the log is kept.

     - A tap on a button while typing that was not turned into a press, and
       why: it moved, it was held, the field had gone, the button had gone.
     - A tap while typing that landed on no button at all, when there was one
       within a finger's width of it: the clue to a page drawn in one place
       and touched in another.
     - A button pressed by the browser within a few seconds of the keyboard
       going away, with the taps made while typing just before it. That is
       the person's way round a tap that did nothing, and those taps - or
       their absence, which means Safari kept them - are what it was. */
  var RECENT = [], blurAt = 0, NEAR = 48;

  function keyOf(el) {
    if (!el || el.nodeType !== 1) return '';
    var cls = typeof el.className === 'string' ? el.className.trim().split(/\s+/)[0] : '';
    return String(el.id || el.tagName.toLowerCase() + (cls ? '.' + cls : '')).slice(0, 80);
  }

  function screen() {
    var vv = window.visualViewport, r = document.body ? document.body.getBoundingClientRect() : null;
    return {
      vvh: vv ? Math.round(vv.height) : null, vvtop: vv ? Math.round(vv.offsetTop) : null,
      scale: vv ? Math.round(vv.scale * 100) / 100 : null,
      ih: window.innerHeight, ch: document.documentElement.clientHeight,
      top: r ? Math.round(r.top) : null
    };
  }

  function emit(el, props) {
    var log = window.RouhTrack;
    if (!log || window.parent !== window) return;
    var s = screen();
    for (var k in s) props[k] = s[k];
    log.event('ui.tap', { object_type: 'control', object_id: keyOf(el), props: props });
  }

  function remember(what) {
    what.at = Date.now();
    RECENT.push(what);
    if (RECENT.length > 6) RECENT.shift();
  }

  function note(b, why, p, d) {
    remember({ t: keyOf(b), why: why, x: Math.round(p.clientX), y: Math.round(p.clientY),
               ms: Date.now() - d.at, n: d.n });
  }

  function missed(d, why, p) {
    var at = p || { clientX: d.x, clientY: d.y };
    note(d.b, why, at, d);
    emit(d.b, { why: why, x: Math.round(at.clientX), y: Math.round(at.clientY), ms: Date.now() - d.at,
                moved: Math.round(Math.max(Math.abs(at.clientX - d.x), Math.abs(at.clientY - d.y))),
                fingers: d.n });
  }

  // Landed on no button. Said only when one was close, and never for a tap
  // into a text box, which is how a caret is moved.
  function landed(t, p, n) {
    if (!t || !t.closest || t.closest('textarea, input, select, [contenteditable]')) return;
    var best = null, dist = NEAR + 1;
    var all = document.querySelectorAll(PRESSABLE);
    for (var i = 0; i < all.length; i++) {
      var r = all[i].getBoundingClientRect();
      if (!r.width || !r.height) continue;
      var dx = Math.max(r.left - p.clientX, 0, p.clientX - r.right);
      var dy = Math.max(r.top - p.clientY, 0, p.clientY - r.bottom);
      var gap = Math.max(dx, dy);
      if (gap < dist) { dist = gap; best = all[i]; }
    }
    remember({ t: keyOf(t), why: 'no button', near: best ? keyOf(best) : '', x: Math.round(p.clientX),
               y: Math.round(p.clientY), n: n });
    if (best) emit(best, { why: 'no button', landed: keyOf(t), gap: Math.round(dist),
                           x: Math.round(p.clientX), y: Math.round(p.clientY), fingers: n });
  }

  /* ---------- a tap the page was never told of (27 December 2026)

     On Chats, in the iPhone app with the keyboard up, Send did nothing for nine seconds: the page went on
     running and the finger was on the button, and not one touch, press or click reached it until another window
     had been over the app and gone. A page cannot press what it is not told of, so the app says it: it follows
     each finger on its own web view, and once a tap is over it gives the place and when the finger went down,
     by the phone's clock (`TapWatch` in the app). A tap heard here in the usual way is left alone. One that was
     not is pressed here, and written down; and if iOS hands the page that same finger after all, it is dropped,
     so nothing is pressed twice. Answers 'heard', 'pressed', 'frame' or 'nothing'. */
  var heard = [], rescued = 0, late = false;
  ['pointerdown', 'touchstart', 'click'].forEach(function (kind) {
    window.addEventListener(kind, function (e) {
      if (!e.isTrusted) return;
      heard.push(Date.now());
      if (heard.length > 12) heard.shift();
      if (kind === 'click') return;
      // Both by the page's own clock, which may stand still while the phone sleeps, and only for a while.
      late = !!rescued && e.timeStamp < rescued && performance.now() - rescued < 15000;
      if (late) e.stopImmediatePropagation();
    }, { capture: true, passive: true });
  });
  ['pointerup', 'touchend'].forEach(function (kind) {
    window.addEventListener(kind, function (e) {
      if (!late || !e.isTrusted) return;
      e.stopImmediatePropagation();
      if (kind === 'touchend' && e.cancelable) e.preventDefault();
    }, { capture: true, passive: false });
  });
  window.RouhTap = function (x, y, at) {
    if (heard.some(function (h) { return h >= at - 30; })) return 'heard';
    var vv = window.visualViewport;
    if (vv) { x += vv.offsetLeft; y += vv.offsetTop; }
    var t = document.elementFromPoint(x, y), b = pressable(t);
    if (!t) return 'nothing';
    // A frame hears its own fingers, and what is in it is not this page's to press.
    if (t.tagName === 'IFRAME') return 'frame';
    var ms = Math.round(Date.now() - at);
    remember({ t: keyOf(b || t), why: 'never came', x: Math.round(x), y: Math.round(y), ms: ms, n: 1 });
    emit(b || t, { why: 'never came', landed: keyOf(t), x: Math.round(x), y: Math.round(y), ms: ms, fingers: 1 });
    if (!b || unseen(b)) return 'nothing';
    rescued = performance.now();
    b.click();
    return 'pressed';
  };

  document.addEventListener('focusout', function (e) {
    var t = e.target;
    if (t && /^(TEXTAREA|INPUT)$/.test(t.tagName || '')) blurAt = Date.now();
  }, true);

  // Pressed by the browser soon after the keyboard went. Bubbling, so a click
  // this page swallowed is not counted.
  document.addEventListener('click', function (e) {
    if (!e.isTrusted || !blurAt || Date.now() - blurAt > 3000 || typingHere()) return;
    var b = pressable(targetOf(e));
    if (!b) return;
    var since = Date.now() - blurAt;
    blurAt = 0;
    var now = Date.now();
    // One line each, as the log keeps a list of plain values: what was touched,
    // what became of it, where, for how long, with how many fingers, how long ago.
    var before = RECENT.filter(function (r) { return now - r.at < 20000; }).map(function (r) {
      return r.t + ' ' + r.why + (r.near ? ' near ' + r.near : '') + ' at ' + r.x + ',' + r.y +
        (r.ms != null ? ' ' + r.ms + 'ms' : '') + ' fingers ' + r.n + ' ' + (now - r.at) + 'ms ago';
    });
    emit(b, { why: 'after keyboard', since_blur: since, taps_while_typing: before });
  }, false);

  // A browser that makes its click anyway gets it swallowed, once.
  document.addEventListener('click', function (e) {
    if (!e.isTrusted) return;
    // Pressed by the browser with the finger still down as far as this page was told: an iPhone can keep the
    // end of a touch back until the next one. That tap is done, and its late end is not a second press, which
    // would close the menu the first one opened.
    if (down) { missed(down, 'end kept back', null); down = null; }
    var h = handled;
    if (!h) return;
    handled = null;
    // On the button, or on the invisible thing that was over it.
    if (Date.now() - h.at > 800 || !(h.b.contains(targetOf(e)) || unseen(targetOf(e)))) return;
    e.preventDefault();
    e.stopImmediatePropagation();
  }, true);
}());

/* Nothing explains itself because a mouse rests on it.

   The owner, 26 December 2026: "there are plenty of hover tips appearing everywhere. They really bug and
   annoy me ... it is hard NOT positioning your mouse somewhere where things won't popup. I think it is
   great that everything is labeled with details, but that should be paired with intentionality". So
   the browser's own tooltip is never drawn, on any page this file is on, and what it would have said
   is on the card that holding opens, with a mouse as with a finger.

   - While a mouse is over something with a `title`, the attribute is held aside and given back when
     the mouse leaves. Everything else that reads it (a screen reader, the page's own code) finds it as
     it was: on the thing itself `title`, `getAttribute`, `setAttribute` and the rest answer as if it
     had never gone. The title element of a drawing, and the browser's own words on a required or a file
     box, go the same way.
   - New code says it in `data-about`, never in `title` (`rouh/hover_guard.py` refuses the other).
   - On Rouh's own page the card is Hold for help's (app/hold_help.js), which asks `RouhAbout` here for
     a thing's words. A page in a frame, or with an address of its own, has no Hold for help: this file
     draws its card there, for the things that have something to say, and answers ? as well. */
(function () {
  'use strict';
  if (window.RouhAbout) return;
  var P = Element.prototype;
  var over = [];

  function clean(t) { return String(t == null ? '' : t).replace(/[ \t\r\f\v]+/g, ' ').trim(); }
  function named(n) {
    return n.hasAttribute('aria-label') || n.hasAttribute('aria-labelledby') || !!n.getAttribute('alt') ||
      !!clean(n.textContent) || !!(n.labels && n.labels.length);
  }

  /* ---------- the browser's tooltip, held aside while a mouse is over the thing ---------- */

  // A drawing says its tooltip in a title element inside it.
  function drawn(n) {
    if (!n.ownerSVGElement && n.localName !== 'svg') return null;
    for (var c = n.firstElementChild; c; c = c.nextElementSibling) if (c.localName === 'title') return c;
    return null;
  }
  // With no title of its own the browser writes one: "Please fill out this field", "No file chosen".
  function writes(n) {
    return (n.localName === 'input' || n.localName === 'textarea' || n.localName === 'select') &&
      (n.required || n.type === 'file' || n.hasAttribute('pattern'));
  }

  function take(n) {
    var art = drawn(n);
    var has = P.hasAttribute.call(n, 'title');
    if (art ? !art.textContent : !has && !writes(n)) return;
    var kept = { n: n, art: art, words: art ? art.textContent : has ? P.getAttribute.call(n, 'title') : null, name: '' };
    n.__rouhTitle = kept;
    if (kept.words && !named(n)) {
      kept.name = clean(kept.words);
      n.setAttribute('aria-label', kept.name);
    }
    over.push(kept);
    if (art) { art.textContent = ''; return; }
    P.removeAttribute.call(n, 'title');
    if (writes(n)) P.setAttribute.call(n, 'title', '');
    var is = function (k) { return String(k).toLowerCase() === 'title'; };
    n.getAttribute = function (k) { return is(k) ? kept.words : P.getAttribute.call(n, k); };
    n.hasAttribute = function (k) { return is(k) ? kept.words !== null : P.hasAttribute.call(n, k); };
    n.setAttribute = function (k, v) { if (is(k)) kept.words = String(v); else P.setAttribute.call(n, k, v); };
    n.removeAttribute = function (k) { if (is(k)) kept.words = null; else P.removeAttribute.call(n, k); };
    Object.defineProperty(n, 'title', { configurable: true,
      get: function () { return kept.words || ''; }, set: function (v) { kept.words = String(v); } });
  }

  function give(kept) {
    var n = kept.n;
    delete n.__rouhTitle;
    if (kept.art) {
      if (!kept.art.textContent) kept.art.textContent = kept.words;
    } else {
      delete n.getAttribute; delete n.hasAttribute; delete n.setAttribute; delete n.removeAttribute; delete n.title;
      if (kept.words !== null) n.setAttribute('title', kept.words);
      else if (P.getAttribute.call(n, 'title') === '') n.removeAttribute('title');
    }
    if (kept.name && n.getAttribute('aria-label') === kept.name) n.removeAttribute('aria-label');
  }

  function pathOf(e) {
    var path = e.composedPath ? e.composedPath() : [];
    if (path.length) return path;
    for (var n = e.target; n; n = n.parentNode) path.push(n);
    return path;
  }

  function hovered(e) {
    if (e.pointerType === 'touch') return;
    var path = pathOf(e);
    if (over.length) {
      over = over.filter(function (kept) {
        if (path.indexOf(kept.n) >= 0) return true;
        give(kept);
        return false;
      });
    }
    for (var i = 0; i < path.length; i++) {
      var n = path[i];
      if (n.nodeType === 1 && !n.__rouhTitle) take(n);
    }
  }
  // Both: a mouse moving inside a shadow root is heard out here only as it moves.
  window.addEventListener('pointerover', hovered, true);  // hover: takes the browser's tooltip away, opens nothing
  window.addEventListener('pointermove', hovered, true);
  document.documentElement.addEventListener('pointerleave', function () {
    over.forEach(give);
    over = [];
  });

  /* ---------- what a thing has to say, for whoever asks ---------- */

  /** The words a thing carries about itself, with its key when it has one; '' for none. */
  function wordsOf(n, touch) {
    if (!n || n.nodeType !== 1) return '';
    var kept = n.__rouhTitle, art = !kept && drawn(n), d = n.dataset || {};
    var said = d.about || (touch && d.tipTouch) || (kept ? kept.words : art ? art.textContent : n.getAttribute('title')) ||
      d.tip || d.firstTip || '';
    said = clean(said);
    if (said && d.key && !touch && d.tip && said.indexOf(d.key) < 0) said += ' (' + d.key + ')';
    return said;
  }

  /** The whole of any name in `n` that the screen cuts short; '' when all of it can be read. */
  function cutOff(n) {
    if (!n || n.nodeType !== 1 || !n.querySelectorAll) return '';
    var all = [n].concat(Array.prototype.slice.call(n.querySelectorAll('*'), 0, 80)), got = [];
    all.forEach(function (x) {
      if (!(x instanceof HTMLElement) || !x.clientWidth) return;
      var wide = x.scrollWidth > x.clientWidth + 1, tall = x.scrollHeight > x.clientHeight + 2;
      if (!wide && !tall) return;
      var cs = getComputedStyle(x);
      var clamp = cs.webkitLineClamp && cs.webkitLineClamp !== 'none';
      if (!((wide && cs.textOverflow === 'ellipsis' && cs.overflowX !== 'visible') || (tall && clamp))) return;
      var t = clean(x.textContent).replace(/\s+/g, ' ');
      if (t && !got.some(function (g) { return g.indexOf(t) >= 0; })) got.push(t);
    });
    return got.join(' · ').slice(0, 600);
  }

  window.RouhAbout = { words: wordsOf, cut: cutOff };

  /* ---------- the card, on a page without Hold for help ---------- */

  var HOLD_MS = 480, MOVE = 10;
  var CONTROL = 'button, [role="button"], a[href], summary, [role="tab"], [role="menuitem"], [role="switch"], [role="option"]';
  // Their own hold, or a place words are typed, chosen or watched.
  var OWN = 'textarea, input:not([type="checkbox"]):not([type="radio"]):not([type="button"]):not([type="submit"]), select,' +
    ' [contenteditable=""], [contenteditable="true"], video, audio, iframe';
  // A finger also scrolls, drags, selects words and holds links for the phone's own menu.
  var FINGER = '[draggable="true"], a[href], p, blockquote, pre, code, h1, h2, h3, h4';
  var ui = null, press = null, eat = 0, asking = false, back = null;

  function hasOwn() { return !!(window.RouhHoldHelp && window.RouhHoldHelp.on); }

  /** What a hold on this path is about, or null when nothing there has anything to say. */
  function find(path, touch) {
    var about = [], first = null, control = null;
    for (var i = 0, up = 0; i < path.length && up < 9; i++) {
      var n = path[i];
      if (n.nodeType !== 1) continue;
      up++;
      if (n === host || n.matches(OWN)) return null;
      if (touch && n.matches(FINGER) && !n.matches('button *')) return null;
      var said = control && n !== control ? '' : wordsOf(n, touch);
      if (said) {
        if (!first) first = n;
        if (about.indexOf(said) < 0) about.push(said);
      }
      if (!control && n.matches(CONTROL)) control = n;
      if (control || (first && !path.slice(i + 1, i + 7).some(function (x) { return x.nodeType === 1 && x.matches(CONTROL); }))) break;
    }
    var el = control || first || null;
    if (!el) {
      // Words cut short, with nothing else to say: all of them.
      var top = path[0] && path[0].nodeType === 1 ? path[0] : null;
      var whole = top ? cutOff(top) : '';
      return whole ? { el: top, name: whole, about: '' } : null;
    }
    var cut = cutOff(el);
    var name = clean(el.getAttribute('aria-label') || el.innerText || el.textContent).replace(/\s+/g, ' ');
    if (name.length > 160) name = name.slice(0, 160).replace(/\s+\S*$/, '') + '…';
    if (cut && name.indexOf(cut) < 0) about.unshift(cut);
    // Only what the name does not say already, word for word.
    var had = ' ' + name.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ') + ' ';
    about = about.filter(function (t) {
      return (t.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []).some(function (w) { return w.length > 3 && had.indexOf(' ' + w + ' ') < 0; });
    });
    // Words that are on the screen need no card to say them again; an icon has only its name to say.
    if (!about.length && !cut && (!name || /[\p{L}\p{N}]/u.test(el.innerText || ''))) return null;
    return { el: el, name: name, about: about.join('\n') };
  }

  var host = null;
  function build() {
    if (ui) return ui;
    host = document.createElement('div');
    host.setAttribute('data-ui', '');
    host.setAttribute('data-rouh-about', '');
    host.style.cssText = 'all:initial;position:static';
    var root = host.attachShadow({ mode: 'open' });
    root.innerHTML = '<sty' + 'le>' +
      ':host{--bg:#fff;--ink:#14171c;--dim:#4c5563;--line:#cfd5dd}:host(.dark){--bg:#1b2028;--ink:#eef1f5;--dim:#b4bdc9;--line:#3a4350}' +
      '[hidden]{display:none!important}' +
      '.card,.bar{position:fixed;z-index:2147483600;box-sizing:border-box;background:var(--bg);color:var(--ink);border:1px solid var(--line);' +
      'border-radius:12px;box-shadow:0 8px 28px rgba(0,0,0,.3);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}' +
      '.card{width:min(340px,calc(100vw - 16px));max-height:60vh;overflow:auto;padding:14px 16px 6px}' +
      'p{margin:0;overflow-wrap:anywhere;white-space:pre-line}.n{font-weight:650;font-size:15px}.a{margin-top:6px;color:var(--dim)}' +
      '.f{display:flex;justify-content:flex-end}' +
      'button{font:inherit;font-weight:600;color:var(--ink);background:none;border:0;border-radius:8px;min-height:44px;padding:0 10px;margin-right:-10px;cursor:pointer}' +
      'button:hover{text-decoration:underline}button:focus-visible{outline:2px solid currentColor;outline-offset:-4px}' +
      '.bar{top:8px;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:12px;padding:0 6px 0 14px;max-width:calc(100vw - 16px)}.bar button{margin:0}' +
      '</sty' + 'le><div class="card" role="dialog" aria-labelledby="n" aria-describedby="a" hidden><p class="n" id="n"></p><p class="a" id="a"></p>' +
      '<div class="f"><button type="button" class="x">Close</button></div></div>' +
      '<div class="bar" role="status" hidden><span>Click anything to see what it is.</span><button type="button" class="s">Stop</button></div>';
    (document.body || document.documentElement).appendChild(host);
    ui = { card: root.querySelector('.card'), n: root.querySelector('.n'), a: root.querySelector('.a'),
           x: root.querySelector('.x'), bar: root.querySelector('.bar'), s: root.querySelector('.s') };
    ui.x.addEventListener('click', function () { shut(true); });
    ui.s.addEventListener('click', function () { ask(false); });
    return ui;
  }

  // The page's own ground says whether it is dark: these pages have themes of their own.
  function dark() {
    var at = [document.body, document.documentElement];
    for (var i = 0; i < at.length; i++) {
      var c = at[i] && /rgba?\(([\d.]+)[, ]+([\d.]+)[, ]+([\d.]+)(?:[,/ ]+([\d.]+))?/.exec(getComputedStyle(at[i]).backgroundColor);
      if (c && c[4] !== '0') return c[1] * 0.3 + c[2] * 0.59 + c[3] * 0.11 < 128;
    }
    return !!(window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches);
  }

  function show(hit, byKey) {
    var u = build();
    host.className = dark() ? 'dark' : '';
    u.n.textContent = hit.name || hit.about;
    u.a.textContent = hit.name ? hit.about : '';
    u.a.hidden = !u.a.textContent;
    u.card.hidden = false;
    var r = hit.el.getBoundingClientRect(), w = u.card.offsetWidth, h = u.card.offsetHeight;
    var vw = document.documentElement.clientWidth, vh = window.innerHeight;
    // Never under an iPad's or an iPhone's status bar ("one top edge", app.css).
    var edge = 8 + (parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--sa-t')) || 0);
    var y = r.bottom + 8 + h <= vh - 8 ? r.bottom + 8 : r.top - h - 8 >= edge ? r.top - h - 8 : vh - h - 8;
    u.card.style.left = Math.round(Math.max(8, Math.min(r.left, vw - w - 8))) + 'px';
    u.card.style.top = Math.round(Math.max(edge, y)) + 'px';
    back = byKey ? hit.el : null;
    if (byKey) u.x.focus({ preventScroll: true });
  }
  function isOpen() { return !!(ui && !ui.card.hidden); }
  function shut(focus) {
    if (!isOpen()) return;
    ui.card.hidden = true;
    if (focus && back && back.isConnected) back.focus({ preventScroll: true });
    back = null;
  }
  function ask(on) {
    asking = on;
    shut();
    build().bar.hidden = !on;
    host.className = dark() ? 'dark' : '';
  }
  function letGo() {
    drop();
    if (eat) eat = Date.now();
  }
  function drop() {
    if (press) clearTimeout(press.timer);
    press = null;
  }

  window.addEventListener('pointerdown', function (e) {
    drop();
    eat = 0;
    if (hasOwn()) return;
    var path = pathOf(e);
    if (host && path.indexOf(host) >= 0) return;
    shut();
    if (asking || e.button || !e.isPrimary) return;
    var touch = e.pointerType !== 'mouse';
    var hit = find(path, touch);
    if (!hit) return;
    press = { id: e.pointerId, x: e.clientX, y: e.clientY, touch: touch, timer: setTimeout(function () {
      press = null;
      eat = Infinity;  // until the finger or the button comes up, however long the card is read
      show(hit);
    }, HOLD_MS) };
  }, true);
  window.addEventListener('pointermove', function (e) {
    if (press && e.pointerId === press.id && Math.max(Math.abs(e.clientX - press.x), Math.abs(e.clientY - press.y)) > MOVE) drop();
  }, true);
  window.addEventListener('pointerup', letGo, true);
  window.addEventListener('pointercancel', letGo, true);
  window.addEventListener('scroll', drop, true);
  window.addEventListener('dragstart', function () { drop(); shut(); }, true);
  window.addEventListener('contextmenu', function (e) {
    if ((press && press.touch) || (eat && e.pointerType !== 'mouse' && Date.now() - eat < 2500)) e.preventDefault();
  }, true);
  // Letting go after the card came is not a press on the thing it is about.
  window.addEventListener('click', function (e) {
    // A press the browser made is a finger that has come up, even when its end was never told.
    if (e.isTrusted) drop();
    var path = pathOf(e);
    if (host && path.indexOf(host) >= 0) return;
    if (eat && Date.now() - eat < 2500) {
      eat = 0;
      e.preventDefault();
      e.stopImmediatePropagation();
      return;
    }
    if (!asking) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    var hit = find(path, false);
    ask(false);
    if (hit) show(hit);
  }, true);
  window.addEventListener('keydown', function (e) {
    if (hasOwn()) return;
    if (e.key === 'Escape' && (asking || isOpen())) {
      e.preventDefault();
      e.stopImmediatePropagation();
      if (asking) ask(false); else shut(true);
      return;
    }
    if (!asking || (e.key !== 'Enter' && e.key !== ' ')) return;
    var path = [];
    for (var n = document.activeElement; n; n = n.parentElement) path.push(n);
    if (host && path[0] === host) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    var hit = find(path, false);
    ask(false);
    if (hit) show(hit, true);
  }, true);
  // ? is the page's own where it has a use for it (the task browser's list of keys).
  window.addEventListener('keydown', function (e) {
    if (e.key !== '?' || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || hasOwn()) return;
    var t = pathOf(e)[0];
    if (t && t.closest && t.closest('input, textarea, select, [contenteditable="true"], [contenteditable=""]')) return;
    e.preventDefault();
    ask(!asking);
  });
  // A screen reader hears it as the thing takes the focus; `title` it reads by itself.
  document.addEventListener('focusin', function (e) {
    var t = e.target;
    if (hasOwn() || !t || !t.dataset || t.hasAttribute('aria-description') || !(t.dataset.about || t.dataset.tip)) return;
    var said = wordsOf(t, false);
    if (said && said !== t.getAttribute('aria-label')) t.setAttribute('aria-description', said);
  });
}());
