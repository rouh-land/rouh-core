/* Ideas (`rouh/ideas.py`, `rouh/web/ideas.py`): things Rouh can do for the person, at /ideas.

   The owner, 19 December 2026 (task 239): "Make the same feature in Rouh.
   Obviously, Rouh can do a lot more, so we will be adding to this feature list, or ideas list."

   It draws everything under the layer's heading in `#ideasBody`: one sentence with the counts, Find and the
   groups as chips, then each group's ideas as rows (glyph, the offer, its second line, and what it needs when it
   is not ready), then Hidden and where the ideas come from. A row opens the idea's sheet: what you will get,
   what Rouh needs and its state, the exact words, and Start in a chat (sent), Change the words first (put in the
   box of a new chat), More like this, Learn how in the Guide and Not for me. `/ideas/<id>` opens with that
   sheet open.

   It reads `GET /api/ideas` when it is shown, and writes only `POST /api/ideas/hidden`. Starting a chat is the
   page's own (`window.RouhIdeasHost.start`), through the composer like anything typed. Styles are all in
   ideaspage.css (`ide-`). */
(function () {
  'use strict';

  var API = '/api/ideas';
  var S = { shown: false, data: null, error: '', loading: false, group: 'all', q: '', menu: '', sheet: '', want: '',
    toast: null, toastTimer: 0, hiddenOpen: false, focusAfter: '', after: '' };

  var UI = {
    search: '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    dots: '<path d="M6 12h.01M12 12h.01M18 12h.01" stroke-width="3"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    eyeoff: '<path d="M3 3l18 18"/><path d="M10.6 6.1A9.6 9.6 0 0 1 12 6c6 0 9.5 6 9.5 6a17 17 0 0 1-2.8 3.4M6.6 7.6A16.6 16.6 0 0 0 2.5 12s3.5 6 9.5 6a9 9 0 0 0 4-.9"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
    spark: '<path d="M12 3.5 13.8 10.2 20.5 12l-6.7 1.8L12 20.5l-1.8-6.7L3.5 12l6.7-1.8z"/>',
    book: '<path d="M4.5 5.5A2 2 0 0 1 6.5 3.5h12v15h-12a2 2 0 0 0-2 2z"/><path d="M4.5 20.5v-15M18.5 18.5v2h-12"/>',
    pencil: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
    chat: '<path d="M4 5.5h16v10H10l-4.5 4v-4H4z"/>'
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function svg(body, label) {
    return '<svg class="ide-ico" viewBox="0 0 24 24" ' + (label ? 'role="img" aria-label="' + esc(label) + '"' : 'aria-hidden="true"') +
      '>' + (body || '') + '</svg>';
  }
  function glyph(name) { return svg(((S.data && S.data.glyphs) || {})[name] || UI.spark); }
  function $(id) { return document.getElementById(id); }
  function body() { return $('ideasBody'); }
  function host() { return window.RouhIdeasHost || {}; }

  function call(method, path, payload) {
    var opts = { method: method, credentials: 'same-origin', headers: { 'Accept': 'application/json' } };
    if (payload !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(payload);
    }
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) {
          var why = j.error || (r.status === 401 || r.status === 403 ? 'Your sign-in has run out. Reload Rouh and sign in again.'
            : 'Rouh answered with an error (' + r.status + ').');
          throw new Error(why);
        }
        return j;
      });
    });
  }

  function load() {
    S.loading = true;
    S.error = '';
    draw();
    return call('GET', API).then(function (j) {
      S.data = j;
      S.loading = false;
      draw();
      if (S.want) { var w = S.want; S.want = ''; openSheet(w, true); }
    }).catch(function (e) {
      S.loading = false;
      S.error = e && e.message ? e.message : 'Rouh could not be reached.';
      draw();
    });
  }

  /* ---- what is on offer ---- */
  function all() { return (S.data && S.data.ideas) || []; }
  function hiddenMap() { return (S.data && S.data.hidden) || {}; }
  function visible() { var h = hiddenMap(); return all().filter(function (i) { return !h[i.id]; }); }
  function byId(id) { for (var i = 0, a = all(); i < a.length; i++) if (a[i].id === id) return a[i]; return null; }
  function words(i) { return (i.offer + ' ' + i.line + ' ' + i.say + ' ' + (i.makes || []).join(' ')).toLowerCase(); }
  function matches(i) {
    var q = S.q.trim().toLowerCase();
    if (!q) return true;
    var w = words(i);
    return q.split(/\s+/).every(function (t) { return w.indexOf(t) >= 0; });
  }
  function needLabel(i) {
    var not = (i.needs || []).filter(function (n) { return n.kind !== 'live'; });
    if (!not.length) return null;
    var n = not[0];
    if (n.kind === 'unknown') return { cls: 'unknown', text: n.name.charAt(0).toUpperCase() + n.name.slice(1) + ': status unknown' };
    return { cls: '', text: (n.kind === 'attention' ? 'Check ' : 'Needs ') + n.name };
  }

  /* ---- drawing ---- */
  function draw() {
    var b = body();
    if (!b) return;
    if (!S.data) {
      if (S.error) {
        b.innerHTML = '<div class="ide-page"><div class="ide-empty" role="alert"><strong>The ideas could not be read.</strong>' +
          '<span>' + esc(S.error) + '</span><button type="button" class="ide-btn" data-act="reload">Try again</button></div></div>';
      } else {
        b.innerHTML = '<div class="ide-page"><p class="ide-sub" aria-busy="true">Reading the ideas...</p></div>';
      }
      return;
    }
    var vis = visible();
    var ready = vis.filter(function (i) { return i.ready; }).length;
    var shown = vis.filter(matches);
    var groups = S.data.groups || [];
    var counts = {};
    shown.forEach(function (i) { counts[i.group] = (counts[i.group] || 0) + 1; });
    if (S.group !== 'all' && !counts[S.group]) S.group = 'all';

    var h = '<div class="ide-page">';
    h += '<header><p class="ide-lede">' + vis.length + ' things Rouh can do for you. <span>' +
      (ready === vis.length ? 'All of them are ready to start now.' : ready + ' are ready to start now.') + '</span></p>' +
      '<p class="ide-sub">' + esc(S.data.intro || 'Press one to start it in a chat.') + '</p></header>';
    h += '<div class="ide-tools"><div class="ide-find" role="search">' + svg(UI.search) +
      '<label class="ide-hide" for="ideFind">Find an idea</label>' +
      '<input id="ideFind" type="search" autocomplete="off" placeholder="Find an idea: flights, inbox, money..." value="' + esc(S.q) + '">' +
      (S.q ? '<button type="button" class="ide-clear" data-act="clear" aria-label="Clear the search">' + svg(UI.x) + '</button>' : '') +
      '</div>';
    h += '<ul class="ide-chips" aria-label="Groups">';
    h += '<li><button type="button" class="ide-chip" data-group="all" aria-pressed="' + (S.group === 'all') + '">All <b>' + shown.length + '</b></button></li>';
    groups.forEach(function (g) {
      if (!counts[g.id]) return;
      h += '<li><button type="button" class="ide-chip" data-group="' + esc(g.id) + '" aria-pressed="' + (S.group === g.id) + '">' +
        esc(g.name) + ' <b>' + counts[g.id] + '</b></button></li>';
    });
    h += '</ul></div>';

    if (!shown.length) {
      h += '<div class="ide-empty" role="status"><strong>' + (S.q ? 'No idea mentions "' + esc(S.q.trim()) + '".' : 'Every idea is hidden.') +
        '</strong><span>' + (S.q ? 'Try another word, or just ask Rouh in a chat.' : 'Bring some back from Hidden below.') + '</span>' +
        (S.q ? '<button type="button" class="ide-btn" data-act="clear">Clear the search</button>' : '') + '</div>';
    }
    groups.forEach(function (g) {
      if (S.group !== 'all' && S.group !== g.id) return;
      var list = shown.filter(function (i) { return i.group === g.id; });
      if (!list.length) return;
      h += '<section class="ide-group" aria-labelledby="ideG-' + esc(g.id) + '"><h2 id="ideG-' + esc(g.id) + '">' + esc(g.name) + '</h2>' +
        (g.about ? '<p>' + esc(g.about) + '</p>' : '') + '<ul class="ide-list">';
      list.forEach(function (i) { h += row(i); });
      h += '</ul></section>';
    });

    var hid = all().filter(function (i) { return hiddenMap()[i.id]; });
    h += '<footer class="ide-foot">';
    if (hid.length) {
      h += '<button type="button" class="ide-btn" data-act="hidden" aria-expanded="' + S.hiddenOpen + '">' + svg(UI.eyeoff) +
        'Hidden (' + hid.length + ')</button>';
      if (S.hiddenOpen) {
        h += '<ul class="ide-hidden-list" aria-label="Hidden ideas">';
        hid.forEach(function (i) {
          h += '<li><span>' + esc(i.offer) + '</span><button type="button" class="ide-btn quiet" data-show="' + esc(i.id) + '">Show again</button></li>';
        });
        h += '</ul>';
      }
    }
    h += '<span>' + esc(S.data.more || '') + '</span></footer>';
    if (S.toast) {
      h += '<div class="ide-toast" role="status"><span>' + esc(S.toast.text) + '</span>' +
        (S.toast.undo ? '<button type="button" class="ide-btn" data-act="undo">Undo</button>' : '') + '</div>';
    }
    h += '</div>';

    var a = document.activeElement;
    var keep = a && a.id === 'ideFind';
    var caret = keep ? a.selectionStart : 0;
    var inside = a && b.contains(a) && a !== b;
    var near = S.focusAfter || (inside && a.dataset ? (a.dataset.open || a.dataset.menu || a.dataset.group || a.dataset.act || '') : '');
    S.focusAfter = '';
    b.innerHTML = h;
    if (keep) { var f = $('ideFind'); f.focus(); try { f.setSelectionRange(caret, caret); } catch (e) {} return; }
    if (inside || near) refocus(b, near);
  }

  /* Focus back where it was after the list is drawn again; an idea just hidden hands it to the Undo, and
     the Undo gone hands it to the row that took its place. */
  function refocus(b, near) {
    var t = (near && (b.querySelector('[data-act="' + near + '"]') || b.querySelector('[data-open="' + near + '"]') ||
      b.querySelector('[data-group="' + near + '"]'))) || b.querySelector('[data-act="undo"]') || b.querySelector('.ide-open');
    if (t) t.focus({ preventScroll: true });
  }

  function row(i) {
    var need = needLabel(i);
    var h = '<li class="ide-row" data-id="' + esc(i.id) + '">';
    h += '<button type="button" class="ide-open" data-open="' + esc(i.id) + '" aria-haspopup="dialog">' +
      '<span class="ide-tile">' + glyph(i.glyph) + '</span><span class="ide-words">' +
      '<span class="ide-offer">' + esc(i.offer) + '</span><span class="ide-line">' + esc(i.line) + '</span>' +
      (need ? '<span class="ide-need ' + need.cls + '">' + esc(need.text) + '</span>' : '') + '</span></button>';
    h += '<button type="button" class="ide-more" data-menu="' + esc(i.id) + '" aria-haspopup="menu" aria-expanded="' + (S.menu === i.id) +
      '" aria-label="More for: ' + esc(i.offer) + '">' + svg(UI.dots) + '</button>';
    if (S.menu === i.id) {
      h += '<div class="ide-menu" role="menu">' +
        '<button type="button" role="menuitem" data-open="' + esc(i.id) + '">' + svg(UI.chat) + 'Open</button>' +
        '<button type="button" role="menuitem" data-like="' + esc(i.id) + '">' + svg(UI.spark) + 'More like this</button>' +
        '<button type="button" role="menuitem" data-hide="' + esc(i.id) + '">' + svg(UI.eyeoff) + 'Not for me</button></div>';
    }
    return h + '</li>';
  }

  /* ---- the sheet ---- */
  function sheetEl() {
    var d = $('ideasSheet');
    if (d) return d;
    d = document.createElement('dialog');
    d.id = 'ideasSheet';
    d.className = 'ide-sheet';
    d.setAttribute('aria-labelledby', 'ideSheetTitle');
    d.addEventListener('click', function (e) {
      if (e.target === d) { d.close(); return; }
      act(e);
    });
    d.addEventListener('close', function () {
      var was = S.sheet;
      S.sheet = '';
      if (host().address) host().address('');
      var back = was && document.querySelector('.ide-open[data-open="' + was + '"]');
      if (back) back.focus();
    });
    (($('ideasView')) || document.body).appendChild(d);
    return d;
  }

  function openSheet(id, fromAddress) {
    var i = byId(id);
    if (!i) {
      if (fromAddress) flash('That idea is no longer on the list.');
      return;
    }
    S.menu = '';
    S.sheet = id;
    var d = sheetEl();
    var connected = host().connected ? host().connected() : true;
    var h = '<div class="ide-sheet-scroll"><div class="ide-sheet-head"><span class="ide-tile">' + glyph(i.glyph) + '</span><div>' +
      '<h3 id="ideSheetTitle">' + esc(i.offer) + '</h3><p class="ide-sheet-line">' + esc(i.line) + '</p></div>' +
      '<button type="button" class="ide-x" data-act="close" aria-label="Close">' + svg(UI.x) + '</button></div>';
    if (i.makes && i.makes.length) {
      h += '<div class="ide-part"><h4>What you\'ll get</h4><ul class="ide-gets">';
      i.makes.forEach(function (m) { h += '<li>' + svg(UI.check) + '<span>' + esc(m) + '</span></li>'; });
      h += '</ul></div>';
    }
    if (i.needs && i.needs.length) {
      h += '<div class="ide-part"><h4>What Rouh needs</h4><ul class="ide-needs">';
      i.needs.forEach(function (n) {
        var cap = n.name.charAt(0).toUpperCase() + n.name.slice(1);
        h += '<li><span>' + esc(cap) + '</span><span class="ide-state ' + esc(n.kind) + '">' + esc(n.words || n.kind) + '</span>' +
          (n.kind !== 'live' && n.kind !== 'unknown' && n.lesson ? '<button type="button" class="ide-btn quiet" data-lesson="' + esc(n.lesson) + '">How to connect</button>' : '') +
          '</li>';
      });
      h += '</ul>';
      if (!i.ready) h += '<p class="ide-not-ready">You can still start it: Rouh will say in the chat what it needs first.</p>';
      h += '</div>';
    }
    h += '<div class="ide-part"><h4>What Rouh will be asked</h4><p class="ide-say">' + esc(i.say) + '</p>' +
      '<p class="ide-say-note">' + (/[\s:]$/.test(i.say) ? 'Finish the sentence with your own details.' : 'You can change the words before it is sent.') + '</p></div>';
    h += '</div><div class="ide-sheet-acts">';
    // Chat that cannot answer yet, said before Start rather than after (`rouh/first_known.py`, idea_needs_chat,
    // problems 26119, 26181, 25289).
    var unset = connected && host().chatUnset ? host().chatUnset() : null;
    if (unset) h += '<p class="ide-warn ide-needs-chat" role="note">Chat is not set up yet, so Rouh cannot answer this yet. ' +
      'Setting it up takes a key from an AI company, paid per use; until then the words can wait in a chat, unsent.</p>';
    if (!connected) h += '<p class="ide-warn" role="alert">Rouh is not connected right now, so no chat can start. ' +
      '<button type="button" class="ide-btn" data-copy="' + esc(i.id) + '">Copy the words</button></p>';
    var unfinished = /[\s:]$/.test(i.say);
    h += '<div class="ide-sheet-main">' +
      // Until chat can answer (trial 1977): setting it up is the main step, and the words wait in a chat unsent,
      // so no chat is left holding only a failure.
      (unset
        ? '<button type="button" class="ide-btn primary" data-setupchat="' + esc(unset.href) + '" data-title="' + esc(i.offer || '') + '">' + svg(UI.chat) + 'Set up chat</button>' +
          '<button type="button" class="ide-btn" data-start="' + esc(i.id) + '" data-send="0">' + svg(UI.pencil) + 'Put the words in a chat</button>'
      : unfinished
        ? '<button type="button" class="ide-btn primary" data-start="' + esc(i.id) + '" data-send="0"' + (connected ? '' : ' disabled') + '>' + svg(UI.pencil) + 'Start in a chat</button>'
        : '<button type="button" class="ide-btn primary" data-start="' + esc(i.id) + '" data-send="1"' + (connected ? '' : ' disabled') + '>' + svg(UI.chat) + 'Start in a chat</button>' +
          '<button type="button" class="ide-btn" data-start="' + esc(i.id) + '" data-send="0"' + (connected ? '' : ' disabled') + '>' + svg(UI.pencil) + 'Change the words first</button>') +
      '</div><div class="ide-sheet-side">' +
      '<button type="button" class="ide-btn quiet" data-like="' + esc(i.id) + '"' + (connected ? '' : ' disabled') + '>' + svg(UI.spark) + 'More like this</button>' +
      (i.lesson ? '<button type="button" class="ide-btn quiet" data-lesson="' + esc(i.lesson) + '" aria-label="Learn how in the Guide">' + svg(UI.book) + 'Learn how</button>' : '') +
      '<button type="button" class="ide-btn quiet" data-hide="' + esc(i.id) + '">' + svg(UI.eyeoff) + 'Not for me</button></div></div>';
    d.innerHTML = h;
    if (!d.open) d.showModal();
    if (host().address) host().address(id);
    // The sheet itself takes focus, so Tab goes on to its buttons without a ring drawn on one at once.
    d.tabIndex = -1;
    d.focus();
  }

  function closeSheet() { var d = $('ideasSheet'); if (d && d.open) d.close(); }

  /* ---- doing ---- */
  function flash(text, undo) {
    clearTimeout(S.toastTimer);
    S.toast = { text: text, undo: undo || null };
    draw();
    S.toastTimer = setTimeout(function () {
      var had = document.activeElement && document.activeElement.dataset && document.activeElement.dataset.act === 'undo';
      S.toast = null;
      if (had) S.focusAfter = S.after || '';
      draw();
    }, undo ? 8000 : 4000);
  }

  function setHidden(id, gone, quiet) {
    var held = hiddenMap();
    if (gone) held[id] = Date.now() / 1000; else delete held[id];
    S.data.hidden = held;
    S.menu = '';
    var i = byId(id);
    if (gone) {
      var li = document.querySelector('.ide-row[data-id="' + id + '"]');
      var next = li && (li.nextElementSibling || li.previousElementSibling);
      S.after = next ? next.getAttribute('data-id') : '';
      S.focusAfter = 'undo';
    } else if (quiet) { S.focusAfter = id; }
    if (!quiet) flash(gone ? 'Hidden: ' + (i ? i.offer : 'that idea') : 'Back on the list.', gone ? function () { setHidden(id, false, true); } : null);
    else draw();
    return call('POST', API + '/hidden', { idea: id, hidden: gone }).then(function (j) {
      if (j && j.hidden) { S.data.hidden = j.hidden; draw(); }
    }).catch(function (e) {
      if (gone) delete S.data.hidden[id]; else S.data.hidden[id] = 1;
      flash(e && e.message ? e.message : 'That could not be saved.');
    });
  }

  function start(id, send) {
    var i = byId(id);
    if (!i || !host().start) return;
    if (host().start(i.say, !!send)) {
      closeSheet();
    } else {
      flash('Rouh is not connected right now, so no chat could start.');
    }
  }

  function moreLike(id) {
    var i = byId(id);
    if (!i || !host().start) return;
    var g = ((S.data.groups || []).filter(function (x) { return x.id === i.group; })[0] || {}).name || '';
    var say = 'On your Ideas page I liked this one: "' + i.offer + '". Suggest five more things like it' +
      (g ? ' (' + g.toLowerCase() + ')' : '') + ' that you could do for me, from what you know about me. One line each, then ask which one to start.';
    if (host().start(say, true)) closeSheet(); else flash('Rouh is not connected right now, so no chat could start.');
  }

  function copyWords(id, btn) {
    var i = byId(id);
    if (!i || !navigator.clipboard) return;
    navigator.clipboard.writeText(i.say).then(function () { btn.textContent = 'Copied'; }, function () { btn.textContent = 'Could not copy'; });
  }

  function act(e) {
    var t = e.target.closest('button');
    if (!t) return;
    var d = t.dataset;
    if (d.open) { openSheet(d.open); return; }
    if (d.menu) { S.menu = S.menu === d.menu ? '' : d.menu; draw(); var m = document.querySelector('.ide-menu button'); if (S.menu && m) m.focus(); return; }
    if (d.group) { S.group = d.group; S.menu = ''; draw(); return; }
    if (d.hide) { closeSheet(); setHidden(d.hide, true); return; }
    if (d.show) { setHidden(d.show, false); return; }
    if (d.start) { start(d.start, d.send === '1'); return; }
    if (d.like) { moreLike(d.like); return; }
    if (d.copy) { copyWords(d.copy, t); return; }
    if (d.setupchat) { closeSheet(); if (host().chatSetupGo) host().chatSetupGo(d.title || '', d.setupchat); return; }
    if (d.lesson) { closeSheet(); if (host().lesson) host().lesson(d.lesson); return; }
    if (d.act === 'close') { closeSheet(); return; }
    if (d.act === 'clear') { S.q = ''; draw(); var f = $('ideFind'); if (f) f.focus(); return; }
    if (d.act === 'hidden') { S.hiddenOpen = !S.hiddenOpen; draw(); return; }
    if (d.act === 'reload') { load(); return; }
    if (d.act === 'undo') { var u = S.toast && S.toast.undo; S.toast = null; if (u) u(); else draw(); return; }
  }

  function wire() {
    var b = body();
    if (!b || b.dataset.wired) return;
    b.dataset.wired = '1';
    b.addEventListener('click', act);
    b.addEventListener('input', function (e) {
      if (e.target.id !== 'ideFind') return;
      S.q = e.target.value;
      draw();
    });
    b.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && S.menu) {
        var was = S.menu;
        S.menu = '';
        draw();
        var back = document.querySelector('.ide-more[data-menu="' + was + '"]');
        if (back) back.focus();
        e.stopPropagation();
      }
    });
    document.addEventListener('click', function (e) {
      if (S.menu && !e.target.closest('.ide-menu') && !e.target.closest('.ide-more')) { S.menu = ''; draw(); }
    });
  }

  window.RouhIdeas = {
    /** The layer is on the screen: read the ideas again, so a connection made meanwhile shows. */
    shown: function (id) {
      S.shown = true;
      wire();
      if (id) S.want = id;
      load();
    },
    hidden: function () { S.shown = false; S.menu = ''; closeSheet(); },
    /** `/ideas/<id>` while the page is already open. */
    open: function (id) { if (S.data) openSheet(id, true); else S.want = id; },
    /** The idea whose sheet is open, for the address bar. */
    current: function () { return S.sheet; }
  };
})();
