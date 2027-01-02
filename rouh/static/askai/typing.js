/* Typing on a page: click any text and type, as in a notebook (‹owner›, 2 January 2027, `rouh/page_typing.py`).
 *
 * The caret goes where the press was, and the browser does the typing: Enter, Backspace across two paragraphs,
 * lists, undo, dictation and the phone's own corrections are all its own. To let it, the blocks that stand in one
 * column - headings, paragraphs, lists - are editable together (the "host"), and everything else in that column
 * (a chart, a table, a button) is shut off inside it. A piece of a designed page, such as a card's heading, is
 * editable alone.
 *
 * A moment after the typing stops, or when it ends, what the blocks are now is compared with what they were, and
 * only the ones that changed are sent, as trees of text and elements, never as markup. Until Rouh has answered
 * that it is in the file, the page around this one holds the same save (`rouh-page-typed`, cards.js) and sends it
 * itself if this page goes away. Nothing is said while it works; only when it does not.
 *
 * `askai.js` starts it and lends it what it knows: where each element is in the file (`mark`), and how to move
 * those on. */
window.RouhTyping = function (has) {
  'use strict';
  var MARK = has.mark, root = has.root;
  var TEXT = /^(p|h1|h2|h3|h4|h5|h6|blockquote|pre|dt|dd|figcaption|div)$/;
  var LIST = /^(ul|ol)$/;
  var LOOSE = /^(b|strong|i|em|u|s|code|a|mark|sub|sup|small|del|ins|q|cite|abbr|span|br|wbr|font|strike|label)$/;
  var PRESSED = 'a[href],button,input,textarea,select,summary,label,option,video,audio,canvas,svg,iframe,' +
    '[role="button"],[role="tab"],[role="switch"],[onclick],nav';
  var WAIT = 700, AGAIN = 4000;
  var live = null, timer = 0, sending = null, holding = 0, slow = 0, ending = new Map(), stuck = null, after = [];

  function tagOf(n) { return n && n.tagName ? n.tagName.toLowerCase() : ''; }
  function show(el) { try { return getComputedStyle(el).display; } catch (err) { return 'inline'; } }
  function marked(el) { return !!(el && el.hasAttribute && el.hasAttribute(MARK)) && !root.contains(el); }

  /* Whether everything in ``el`` is words: text and what is only inside a line of it. */
  function wordy(el) {
    var all = el.getElementsByTagName('*');
    if (all.length > 600) return false;
    for (var i = 0; i < all.length; i++) {
      if (!LOOSE.test(tagOf(all[i])) || root.contains(all[i])) return false;
      if (tagOf(all[i]) !== 'br' && !/^(inline|none|contents)/.test(show(all[i]))) return false;
    }
    return true;
  }
  function listy(el) {
    if (!LIST.test(tagOf(el))) return false;
    for (var c = el.firstElementChild; c; c = c.nextElementSibling) {
      if (tagOf(c) !== 'li') return false;
      for (var d = c.firstElementChild; d; d = d.nextElementSibling) {
        if (LIST.test(tagOf(d)) ? !listy(d) : !(LOOSE.test(tagOf(d)) || tagOf(d) === 'p') || !wordy(d)) return false;
      }
    }
    return true;
  }
  function empty(el) { return !/\S/.test(el.textContent || '') && !el.querySelector('img,svg,canvas,video,input,button'); }
  /* A block of a column that can be typed in. */
  function block(el) {
    var t = tagOf(el);
    if (!marked(el) || show(el) === 'none') return false;
    if (LIST.test(t)) return listy(el);
    if (!TEXT.test(t) || !wordy(el)) return false;
    // An empty box is the page's own, a place its script draws in; an empty paragraph is somewhere to type.
    return t !== 'div' || !empty(el);
  }
  /* What a press on ``node`` types in: {host, one}, or null. */
  function hostOf(node) {
    var el = node && node.nodeType === 1 ? node : node && node.parentElement;
    if (!el || root.contains(el) || (el.closest && el.closest(PRESSED))) return null;
    for (var off = el; off; off = off.parentElement) {
      if (off.getAttribute('contenteditable') === 'false' && !(live && live.shut.indexOf(off) >= 0)) return null;
    }
    while (el && !marked(el)) el = el.parentElement;
    while (el && el.parentElement && /^inline/.test(show(el)) && marked(el.parentElement)) el = el.parentElement;
    if (!el || el === document.body) return null;
    var top = el;
    for (var up = el; up && up !== document.body; up = up.parentElement) if (LIST.test(tagOf(up))) top = up;
    if (top !== el && !block(top)) top = el;
    if (/^(td|th|li|dt|dd)$/.test(tagOf(top)) || !block(top)) {
      return marked(el) && /^(td|th|li|dt|dd|div|span|p|h[1-6]|blockquote|figcaption|caption)$/.test(tagOf(el)) &&
        wordy(el) && (!empty(el) || /^(td|th|li|p|h[1-6])$/.test(tagOf(el))) ? { host: el, one: true } : null;
    }
    var box = top.parentElement;
    if (!box || !marked(box) || !/^(block|flow-root|list-item)$/.test(show(box))
        || /^(div|figcaption|dt|dd)$/.test(tagOf(top))) return { host: top, one: true };
    return { host: box, one: false };
  }

  /* ---- what a block is, as a tree ---- */
  /* ``els`` takes each element of it, in the order the file will have them. */
  function tree(n, els) {
    if (n.nodeType === 3) {
      var words = n.nodeValue.replace(/\u200b/g, '');
      // A browser keeps a typed space at the edge of a line with a hard one.
      return live && live.hard ? words : words.replace(/\u00a0/g, ' ');
    }
    if (n.nodeType !== 1 || root.contains(n)) return null;
    var t = tagOf(n), own = n.hasAttribute(MARK);
    if (t === 'div' && !own) t = 'p';
    // Ask AI's and the highlighter's marks over the words, and what the page's script drew round them.
    if (!own && t !== 'p' && (n.className || n.id || n.style.cssText)) return { in: inside(n, els) };
    if (!own && /^(span|font|small|label|cite|q|abbr|ins|del|wbr)$/.test(t)) return { in: inside(n, els) };
    if (t === 'strike') t = 's';
    var said = { t: t };
    if (own) said.at = n;
    if (t === 'a' && !own) said.href = n.getAttribute('href') || '';
    els.push(n);
    said.c = t === 'br' || t === 'hr' || t === 'img' ? [] : inside(n, els);
    return said;
  }
  function inside(n, els) {
    var out = [];
    for (var c = n.firstChild; c; c = c.nextSibling) {
      // The line break a browser keeps at the end of an empty block is its own, and no part of the text.
      if (tagOf(c) === 'br' && !c.hasAttribute(MARK) && !c.nextSibling && /^(block|list-item|table-cell|flex)/.test(show(n))) break;
      var got = tree(c, els);
      (got === null ? [] : got && got.in ? got.in : [got]).forEach(function (x) {
        if (typeof x === 'string' && typeof out[out.length - 1] === 'string') out[out.length - 1] += x;
        else if (x !== '') out.push(x);
      });
    }
    return out;
  }
  function treeOf(el) { var els = []; return { node: tree(el, els), els: els }; }
  function sign(node) {
    if (typeof node === 'string') return JSON.stringify(node);
    return node.t + (node.href || '') + '[' + (node.c || []).map(sign).join(',') + ']';
  }
  /* The same text as the file is cut: at every tag. */
  function runsOf(node) {
    var runs = [''];
    (function walk(n) {
      (n.c || []).forEach(function (c) {
        if (typeof c === 'string') { runs[runs.length - 1] += c; return; }
        runs.push('');
        if (!/^(br|hr|img|wbr)$/.test(c.t)) { walk(c); runs.push(''); }
      });
    })(node);
    return runs;
  }
  function wireOf(node) {
    if (typeof node === 'string') return node;
    var said = { t: node.t };
    if (node.at) said.at = Number(node.at.getAttribute(MARK));
    if (node.href) said.href = node.href;
    if (node.c && node.c.length) said.c = node.c.map(wireOf);
    return said;
  }

  /* ---- beginning and ending ---- */
  function entry(el) {
    var typed = block(el) || (live && live.one), got = treeOf(el);
    if (!typed) return { el: el, shut: true };
    // As the file has it, not as it is drawn: a mark of Ask AI's or the page's script is only text.
    return { el: el, sig: sign(got.node), runs: has.runs(el) };
  }
  function begin(at) {
    if (live && live.host === at.host) return;
    end();
    var left = ending.get(at.host);
    live = left || { host: at.host, one: at.one, base: [], shut: [], hard: at.host.textContent.indexOf('\u00a0') >= 0 };
    // Come back to before its last save was in: what it was is still what that save is a change of.
    if (left) live.base.forEach(function (b) { if (b.shut) shut(b.el); });
    else if (at.one) live.base = [entry(at.host)];
    else {
      for (var c = at.host.firstElementChild; c; c = c.nextElementSibling) {
        if (root.contains(c) || !marked(c)) { shut(c); continue; }
        var e = entry(c);
        if (e.shut) shut(c);
        live.base.push(e);
      }
    }
    // A line with nothing on it has somewhere for the caret to stand; it is no part of the text (`inside`).
    live.base.forEach(function (b) { if (!b.shut && !b.el.firstChild && !LIST.test(tagOf(b.el))) b.el.appendChild(document.createElement('br')); });
    at.host.setAttribute('contenteditable', 'true');
    at.host.setAttribute('spellcheck', 'true');
    at.host.classList.add('askai-free');
    try { document.execCommand('defaultParagraphSeparator', false, 'p'); } catch (err) {}
    try { document.execCommand('styleWithCSS', false, 'false'); } catch (err) {}
  }
  function shut(el) {
    if (el.hasAttribute('contenteditable')) return;
    el.setAttribute('contenteditable', 'false');
    live.shut.push(el);
  }
  function end() {
    var was = live;
    if (!was) return Promise.resolve();
    clearTimeout(timer);
    var sent = save(was);
    live = null;
    was.host.removeAttribute('contenteditable');
    was.host.removeAttribute('spellcheck');
    was.host.classList.remove('askai-free');
    was.shut.forEach(function (el) { el.removeAttribute('contenteditable'); });
    ending.set(was.host, was);
    var off = function () {
      if (!stuck || stuck.live !== was) ending.delete(was.host);
      if (!stuck && !live) { var run = after; after = []; run.forEach(function (f) { f(); }); }
    };
    return sent.then(off, off);
  }

  /* ---- what changed ---- */
  function tidy() {
    if (!live || live.one) return;
    var host = live.host, sel = getSelection(), keep = sel && sel.rangeCount ? sel.getRangeAt(0).cloneRange() : null, moved = false;
    for (var c = host.firstChild; c; c = c.nextSibling) {
      // Words with no block round them, as a browser leaves them when the last one is taken out.
      if ((c.nodeType === 3 && /\S/.test(c.nodeValue)) || (c.nodeType === 1 && !marked(c) && !root.contains(c) &&
          LOOSE.test(tagOf(c)) && live.shut.indexOf(c) < 0)) {
        var p = document.createElement('p');
        host.insertBefore(p, c);
        var go = c;
        while (go && (go.nodeType === 3 || (LOOSE.test(tagOf(go)) && live.shut.indexOf(go) < 0))) { var nx = go.nextSibling; p.appendChild(go); go = nx; }
        c = p; moved = true;
      }
    }
    // What a browser adds to keep a joined line looking as it did.
    Array.prototype.forEach.call(host.querySelectorAll('span[style]:not([' + MARK + ']),font'), function (s) { s.removeAttribute('style'); });
    if (moved && keep && host.contains(keep.startContainer)) { try { sel.removeAllRanges(); sel.addRange(keep); } catch (err) {} }
  }
  function rowsNow() {
    if (live.one) return [live.host];
    return Array.prototype.filter.call(live.host.children, function (c) {
      // What the page's script put there meanwhile carries a name or a look; what typing makes does not.
      return !root.contains(c) && (marked(c) || (live.shut.indexOf(c) < 0 && !c.id && !c.className && !/^(script|style|link)$/.test(tagOf(c))));
    });
  }
  /* The ops of everything changed since the last save, and what the page is once they are made. */
  function changes(of) {
    var was = live, got;
    live = of || live;
    try { got = compare(); } finally { live = was; }
    return got;
  }
  function compare() {
    tidy();
    var rows = rowsNow(), by = new Map(), next = [], ops = [], i, j;
    live.base.forEach(function (b) { by.set(b.el, b); });
    var now = rows.map(function (el) {
      var b = by.get(el);
      if (b && b.shut) return { el: el, b: b, same: true };
      var got = treeOf(el);
      var sig = sign(got.node);
      return { el: el, b: b, node: got.node, els: got.els, sig: sig, same: !!b && b.sig === sig };
    });
    var there = new Set(rows);
    // Stretches between blocks that stand as they did.
    function emit(olds, news, left, right) {
      if (!olds.length && !news.length) return;
      var els = olds.map(function (b) { return { el: b.el, tag: tagOf(b.el), was: b.runs, shut: b.shut }; });
      var blocks = news.map(function (n) { return { node: n.node, els: n.els }; });
      var op = { els: els, blocks: blocks };
      if (!els.length) {
        var beside = left && !left.b.shut ? left : right && !right.b.shut ? right : left || right;
        if (beside) {
          op.els = [{ el: beside.el, tag: tagOf(beside.el), was: beside.b.runs, shut: beside.b.shut }];
          if (beside === left) blocks.unshift({ keep: beside.el }); else blocks.push({ keep: beside.el });
        } else op.into = live.host;
      }
      ops.push(op);
    }
    i = 0;
    var olds = [], news = [], left = null;
    for (j = 0; j < now.length; j++) {
      var n = now[j];
      if (n.b) {
        while (i < live.base.length && live.base[i] !== n.b) { if (!there.has(live.base[i].el)) olds.push(live.base[i]); i++; }
        i++;
      }
      if (n.same) { emit(olds, news, left, n); olds = []; news = []; left = n; }
      else { if (n.b) olds.push(n.b); news.push(n); }
      next.push(n.same ? n.b : { el: n.el, sig: n.sig, runs: runsOf(n.node) });
    }
    while (i < live.base.length) { if (!there.has(live.base[i].el)) olds.push(live.base[i]); i++; }
    emit(olds, news, left, null);
    return { ops: ops, next: next };
  }
  function wire(ops, id) {
    return { id: id, version: has.version(), ops: ops.map(function (op) {
      var said = { els: op.els.map(function (e) {
        var x = { at: Number(e.el.getAttribute(MARK)), tag: e.tag };
        if (!e.shut) x.was = e.was;
        return x;
      }), blocks: op.blocks.map(function (b) {
        return b.keep ? { keep: true, at: Number(b.keep.getAttribute(MARK)) } : wireOf(b.node);
      }) };
      if (op.into) said.into = Number(op.into.getAttribute(MARK));
      return said;
    }) };
  }

  /* ---- saving ---- */
  function touched() {
    if (!live) return;
    clearTimeout(timer);
    timer = setTimeout(now, WAIT);
    // The same save, held by the page around this one until this one says it is in the file.
    if (holding) return;
    holding = setTimeout(function () {
      holding = 0;
      // While one is on its way too: what is typed meanwhile is held with it, from where both began.
      if (!live || stuck) return;
      var t = performance.now(), c = changes();
      has.hold(c.ops.length ? wire(c.ops, name()) : null);
      slow = performance.now() - t;
    }, Math.min(250, 25 + 6 * slow));
  }
  function name() { return String(Date.now()) + Math.random().toString(36).slice(2); }
  function save(of) {
    var mine = of && of.base ? of : live;
    clearTimeout(timer);
    if (sending) return sending.then(function () { return save(mine); });
    if (stuck) return retry().then(function () { return save(mine); });
    if (!mine) return Promise.resolve();
    var c = changes(mine);
    if (!c.ops.length) { has.hold(null); return Promise.resolve(); }
    return send({ live: mine, ops: c.ops, next: c.next, body: wire(c.ops, name()) });
  }
  function now() { save().catch(function () {}); }
  function send(one) {
    has.hold(one.body);
    sending = has.post('/api/type', one.body).then(function (got) {
      sending = null;
      if (!got.ok) {
        if (got.j && got.j.error && got.j.error !== 'Rouh could not be reached.' && !got.j.again) {
          // Refused, and it would be again: said, with what was typed left on the page to copy.
          one.live.base = one.next;
          stuck = null;
          has.hold(null, true);
          has.tell(got.j.error, true);
          return;
        }
        stuck = one;
        has.tell('Not saved yet. Rouh is trying again.', true, true, true);
        setTimeout(function () { if (stuck === one) retry().catch(function () {}); }, AGAIN);
        throw new Error('not saved');
      }
      stuck = null;
      has.tell('', false);
      place(one, got.j);
      if (live && live === one.live) { var c = changes(); if (c.ops.length) touched(); else has.hold(null); }
      else has.hold(null);
    });
    return sending;
  }
  function retry() { var one = stuck; stuck = null; return one ? send(one) : Promise.resolve(); }
  /* Where everything is, now that the file moved on. */
  function place(one, got) {
    var fresh = new Map();
    one.ops.forEach(function (op, n) {
      var said = got.ops[n] || {}, m = 0, k = 0;
      op.blocks.forEach(function (b) {
        if (b.keep) {
          var kept = (said.kept || [])[k++];
          if (!kept) return;
          [b.keep].concat(Array.prototype.slice.call(b.keep.querySelectorAll('[' + MARK + ']'))).forEach(function (el) {
            fresh.set(el, Number(el.getAttribute(MARK)) + kept[2]);
          });
          return;
        }
        b.els.forEach(function (el) { fresh.set(el, (said.marks || [])[m++]); });
      });
    });
    var by = new Map(), had = new Map();
    fresh.forEach(function (to, el) { by.set(el.getAttribute(MARK), to); });
    if (live && !live.one) Array.prototype.forEach.call(live.host.querySelectorAll('[' + MARK + ']'), function (el) {
      if (!fresh.has(el) && by.has(el.getAttribute(MARK))) had.set(el, el.getAttribute(MARK));
    });
    has.moved(got.moved || [], function (el) { return fresh.has(el) || had.has(el); });
    // Half of a block split while this was on its way carries the mark the block had.
    if (live && !live.one) Array.prototype.forEach.call(live.host.querySelectorAll('[' + MARK + ']'), function (el) {
      if (!fresh.has(el) && had.has(el)) { var to = by.get(had.get(el)); if (to != null) fresh.set(el, to); }
    });
    fresh.forEach(function (at, el) { if (at != null) { el.setAttribute(MARK, String(at)); } });
    has.version(got.version);
    one.live.base = one.next;
    if (got.name != null) has.named(got.name);
    if (got.theirs) has.tell('This was changed while you typed. Yours is kept, and the other is in History.', true);
    if (got.again) later(has.again);
  }
  /* Something that would draw the page again waits until the typing is over. */
  function later(f) { if (live || sending || stuck) after.push(f); else f(); }

  /* ---- pressing ---- */
  function pressed(e) {
    if (e.button || e.shiftKey && live && live.host.contains(e.target) || has.busy()) return;
    if (live && live.host.contains(e.target) && !(e.target.closest && e.target.closest('[contenteditable="false"]'))) return;
    var at = hostOf(e.target);
    if (at) begin(at);
    else if (live && !root.contains(e.target)) end();
  }
  document.addEventListener('pointerdown', pressed, true);
  /* The empty room under a page's text is where its next line goes, on a page in the standard look. */
  function under(e) {
    if (document.documentElement.getAttribute('data-look') !== 'standard' || e.defaultPrevented || has.busy()) return;
    if (!/^(html|body|main)$/.test(tagOf(e.target)) || !getSelection().isCollapsed) return;
    var main = document.querySelector('main'), last = main && main.lastElementChild;
    if (!last || !marked(main) || e.clientY < last.getBoundingClientRect().bottom) return;
    if (tagOf(last) === 'p' && block(last)) { begin({ host: main, one: false }); main.focus({ preventScroll: true }); if (empty(last)) caretIn(last); else caretAfter(last); return; }
    begin({ host: main, one: false });
    var p = document.createElement('p');
    p.appendChild(document.createElement('br'));
    main.appendChild(p); main.focus({ preventScroll: true }); caretIn(p);
  }
  function caretAfter(el) {
    var r = document.createRange(), s = getSelection();
    r.selectNodeContents(el); r.collapse(false); s.removeAllRanges(); s.addRange(r);
  }
  document.addEventListener('focusout', function (e) {
    var was = live;
    if (!was || e.target !== was.host) return;
    setTimeout(function () {
      // The selection's own bar is about what is selected, and the page losing the screen ends nothing.
      if (live !== was || document.activeElement === was.host || !document.hasFocus()) { now(); return; }
      if (root.contains(document.activeElement)) { now(); return; }
      end();
    }, 0);
  }, true);
  document.addEventListener('click', function (e) {
    var a = live && e.target.closest && e.target.closest('a[href]');
    if (!a && !live) under(e);
    // A link is followed as anywhere else; its words are typed from the words beside it.
    if (a && live.host.contains(a)) { var to = a; end().then(function () { to.click(); }); e.preventDefault(); e.stopPropagation(); }
  }, true);

  /* ---- keys ---- */
  function here() {
    var s = getSelection(), n = s && s.rangeCount ? s.getRangeAt(0).startContainer : null;
    var el = n && (n.nodeType === 1 ? n : n.parentElement);
    if (!el || !live || !live.host.contains(el)) return null;
    if (live.one) return live.host;
    while (el && el.parentElement !== live.host && tagOf(el) !== 'li') el = el.parentElement;
    return el;
  }
  function lineAll() {
    var el = here(), s = getSelection();
    if (!el || empty(el)) return false;
    var r = document.createRange(), had = s.getRangeAt(0);
    r.selectNodeContents(el);
    if (!s.isCollapsed && had.toString() === r.toString()) return false;
    if (el.contains(s.focusNode) && el.contains(s.anchorNode)) { s.removeAllRanges(); s.addRange(r); return true; }
    return false;
  }
  function caretIn(el) {
    var r = document.createRange(), s = getSelection();
    r.selectNodeContents(el); r.collapse(true); s.removeAllRanges(); s.addRange(r);
  }
  function turn(el, tag) {
    var made = document.createElement(tag);
    while (el.firstChild) made.appendChild(el.firstChild);
    if (!made.firstChild) made.appendChild(document.createElement('br'));
    var put = made;
    if (tag === 'li') return made;
    el.parentNode.replaceChild(put, el);
    return put;
  }
  var STARTS = { '#': 'h1', '##': 'h2', '###': 'h3', '-': 'ul', '*': 'ul', '1.': 'ol', '>': 'blockquote' };
  /* "# ", "- " and "1. " at the start of a line make it what they make it in any notebook. */
  function shortcut() {
    var el = here(), s = getSelection();
    if (!el || live.one || tagOf(el) !== 'p' || !s.isCollapsed) return false;
    var r = document.createRange();
    r.setStart(el, 0); r.setEnd(s.anchorNode, s.anchorOffset);
    var kind = STARTS[r.toString()];
    if (!kind) return false;
    r.deleteContents();
    if (LIST.test(kind)) {
      var list = document.createElement(kind), li = turn(el, 'li');
      list.appendChild(li); el.parentNode.replaceChild(list, el); caretIn(li);
    } else caretIn(turn(el, kind));
    touched();
    return true;
  }
  function indent(out) {
    var li = here();
    if (tagOf(li) !== 'li') return false;
    var list = li.parentElement, s = getSelection(), keep = s.getRangeAt(0).cloneRange();
    if (out) {
      var over = list.parentElement;
      if (tagOf(over) !== 'li') return true;
      over.parentElement.insertBefore(li, over.nextSibling);
      if (!list.firstElementChild) list.remove();
    } else {
      var prev = li.previousElementSibling;
      if (!prev) return true;
      var into = prev.lastElementChild && LIST.test(tagOf(prev.lastElementChild)) ? prev.lastElementChild
        : prev.appendChild(document.createElement(tagOf(list)));
      into.appendChild(li);
    }
    s.removeAllRanges(); s.addRange(keep);
    touched();
    return true;
  }
  window.addEventListener('keydown', function (e) {
    if (!live || !live.host.contains(e.target)) return;
    e.stopPropagation();
    if (e.isComposing) return;
    var mod = e.metaKey || e.ctrlKey;
    if (e.key === 'Escape') { e.preventDefault(); live.host.blur(); getSelection().removeAllRanges(); end(); return; }
    if (mod && !e.altKey && /^[sS]$/.test(e.key)) { e.preventDefault(); now(); return; }
    // The line first, and the whole page when it is pressed again.
    if (mod && !e.altKey && !e.shiftKey && /^[aA]$/.test(e.key) && !live.one && lineAll()) { e.preventDefault(); return; }
    if (e.key === 'Tab') { if (indent(e.shiftKey)) e.preventDefault(); return; }
    if (e.key === ' ' && !mod && shortcut()) { e.preventDefault(); return; }
    if (e.key === 'Enter' && live.one && !mod) {
      e.preventDefault();
      // A name or a label is one line; words in a box may be several.
      if (/^(h[1-6]|span|th|dt)$/.test(tagOf(live.host))) { live.host.blur(); end(); } else document.execCommand('insertLineBreak');
    }
  }, true);
  ['keyup', 'keypress'].forEach(function (kind) {
    window.addEventListener(kind, function (e) { if (live && live.host.contains(e.target)) e.stopPropagation(); }, true);
  });
  document.addEventListener('beforeinput', function (e) {
    if (!live || !live.host.contains(e.target) || !e.getTargetRanges) return;
    // A chart or a table beside the words is never taken out with them.
    var hit = live.shut.some(function (el) {
      return e.getTargetRanges().some(function (r) {
        var x = document.createRange();
        try { x.setStart(r.startContainer, r.startOffset); x.setEnd(r.endContainer, r.endOffset); } catch (err) { return false; }
        return !x.collapsed && x.intersectsNode(el);
      });
    });
    if (hit && /^(delete|insert)/.test(e.inputType)) e.preventDefault();
  }, true);
  document.addEventListener('input', function (e) {
    if (live && live.host.contains(e.target)) touched();
  }, true);

  /* ---- pasting ---- */
  function clean(n, line) {
    if (n.nodeType === 3) return esc(n.nodeValue.replace(/[ \t\r\n]+/g, ' '));
    if (n.nodeType !== 1 || /^(style|script|meta|link|title|svg|img|head)$/.test(tagOf(n))) return '';
    var t = tagOf(n), words = '';
    for (var c = n.firstChild; c; c = c.nextSibling) words += clean(c, line);
    if (t === 'br') return line ? ' ' : '<br>';
    if (/^(b|strong|i|em|u|s|code|mark|sub|sup)$/.test(t)) {
      // Google Docs wraps all of it in a bold that is not one.
      return /^normal$/.test(n.style.fontWeight) ? words : words.trim() ? '<' + t + '>' + words + '</' + t + '>' : words;
    }
    if (t === 'a' && /^(https?:|mailto:)/i.test(n.getAttribute('href') || '')) return '<a href="' + esc(n.getAttribute('href')) + '">' + words + '</a>';
    if (line) return words;
    if (/^(p|h1|h2|h3|h4|blockquote|pre|li)$/.test(t)) {
      words = words.replace(/<\/?p>/g, '').trim();
      return words ? '<' + t + '>' + words + '</' + t + '>' : '';
    }
    if (LIST.test(t)) return '<' + t + '>' + words + '</' + t + '>';
    if (/^(div|section|article|tr|header|footer|h5|h6)$/.test(t) && words.trim() && !/<(p|h\d|ul|ol|li|blockquote|pre)>/.test(words)) return '<p>' + words + '</p>';
    return /^t[dh]$/.test(t) ? words + ' ' : words;
  }
  function esc(t) { return String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
  document.addEventListener('paste', function (e) {
    if (!live || !live.host.contains(e.target)) return;
    e.preventDefault(); e.stopPropagation();
    var d = e.clipboardData, text = d && d.getData('text/plain') || '', rich = d && d.getData('text/html') || '';
    var one = live.one || tagOf(here()) === 'li', put = '';
    if (rich) put = clean(new DOMParser().parseFromString(rich, 'text/html').body, one);
    if (!put.trim()) {
      var parts = text.replace(/\r\n?/g, '\n').split(one ? /\n+/ : /\n\s*\n|\n/).filter(function (x) { return x.trim(); });
      if (parts.length < 2 || one) { document.execCommand('insertText', false, parts.join(' ')); return; }
      put = parts.map(function (x) { return '<p>' + esc(x) + '</p>'; }).join('');
    }
    document.execCommand('insertHTML', false, put);
    touched();
  }, true);
  document.addEventListener('drop', function (e) { if (live && live.host.contains(e.target)) e.preventDefault(); }, true);

  window.addEventListener('pagehide', now);
  document.addEventListener('visibilitychange', function () { if (document.hidden) now(); });
  // A finger that only scrolled began nothing.
  document.addEventListener('pointercancel', function () { if (live && document.activeElement !== live.host) end(); }, true);

  return {
    later: later,
    on: function () { return !!live; },
    end: end,
    save: save,
    /* The caret in the page's first empty line, or its name: a page just made. */
    start: function (el) {
      var at = el && hostOf(el);
      if (!at) return;
      begin(at); at.host.focus({ preventScroll: true }); caretIn(el); el.scrollIntoView({ block: 'nearest' });
    }
  };
};
