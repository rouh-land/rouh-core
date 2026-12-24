/* Live (task 189, Rouh Link; called Connections and a page of its own until 22 November 2026, when
   Petar asked: "can we rename Connections to Live ?! ... when I click it - it goes to a page without
   navigation etc. can we make it a page that fits in the same framework everything else does?").

   A layer on the canvas in Rouh's own frame (`liveOpen` in app/runs.js, at /live, and at /link for
   every link already sent). Redesigned 12 December 2026 (step 189-13, `designs/live-hub/`): a short
   headline whose counts lead to their sections; Needs you; the live spaces, with Start on one line;
   the people (Your connections beside Invites sent); then Settings and less often, folded rows (a
   link someone sent, a contact's Rouh, hand-offs, agreed meetings, who else may reach this Rouh).
   Invite is a sheet opened from the layer's head, so it is one press from anywhere on the page.
   Ended spaces, cut connections and ended invites wait behind Show ended and Show cut. A live space
   opens in the same layer: its own page, embedded (`/link/space/<id>?in=rouh`), under the layer's
   head with Back to Live.

   Every press is one call to this Rouh (/api/link...), and the page is drawn again from its answer.
   The layer, its address and its row in the navigation are app/runs.js's, handed over through
   `window.RouhLiveHost`. */
(function () {
  'use strict';

  var API = window.LINK_API || {
    get: function (path) { return fetch(path, { credentials: 'same-origin', cache: 'no-store' }).then(answer); },
    post: function (path, body) {
      return fetch(path, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json',
        'X-CSRFToken': csrf() }, body: JSON.stringify(body || {}) }).then(answer);
    }
  };
  function csrf() {
    var found = /(?:^|;\s*)rouh_csrftoken=([^;]+)/.exec(document.cookie || '');
    return found ? decodeURIComponent(found[1]) : '';
  }
  function answer(r) {
    return r.json().catch(function () { return {}; }).then(function (j) {
      if (!r.ok) { var e = new Error(j.error || ('Rouh answered ' + r.status)); e.status = r.status; throw e; }
      return j;
    });
  }
  function host() { return window.RouhLiveHost || {}; }
  function go(href) {
    if (host().go) host().go(href); else location.href = href;
  }

  var S = null;
  var L = { open: false, wired: false, timer: 0, accept: '', showEnded: false, showCut: false, sub: '' };
  var $ = function (id) { return document.getElementById('lv-' + id); };
  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (k === 'text') e.textContent = attrs[k];
      else if (k === 'class') e.className = attrs[k];
      else if (k.slice(0, 2) === 'on') e.addEventListener(k.slice(2), attrs[k]);
      else if (attrs[k] !== false && attrs[k] != null) e.setAttribute(k, attrs[k] === true ? '' : attrs[k]);
    });
    (kids || []).forEach(function (k) { if (k != null) e.appendChild(typeof k === 'string' ? document.createTextNode(k) : k); });
    return e;
  }
  function btn(text, cls, onclick, attrs) {
    var a = { class: 'ctl' + (cls ? ' ' + cls : ''), type: 'button', text: text, onclick: onclick };
    Object.keys(attrs || {}).forEach(function (k) { a[k] = attrs[k]; });
    return el('button', a);
  }
  function clear(n) { while (n && n.firstChild) n.removeChild(n.firstChild); return n; }
  function toast(words) {
    var t = $('toast'); if (!t) return;
    t.textContent = words; t.hidden = false;
    clearTimeout(toast.t); toast.t = setTimeout(function () { t.hidden = true; }, 6000);
  }
  function fail(e) { toast(e && e.message ? e.message : 'That did not work.'); }
  function initials(name) {
    var n = String(name || '?').replace(/·.*/, '').trim().split(/\s+/);
    return ((n[0] || '?')[0] + ((n[1] || '')[0] || '')).toUpperCase();
  }
  function when(at) {
    if (!at) return '';
    return new Date(at * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'long' });
  }
  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }
  // A count in the headline, a link to its section.
  function jump(id, words) {
    return el('a', { href: '#lv-' + id, text: words, onclick: function (ev) {
      ev.preventDefault(); var t = $(id); if (!t) return;
      t.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
      var f = t.querySelector('a, button, input'); if (f) f.focus({ preventScroll: true });
      t.classList.remove('lv-landed'); void t.offsetWidth; t.classList.add('lv-landed');
    } });
  }
  // A space's address in Rouh: /link/space/<id>, the one every link already sent uses.
  function spaceHref(id) { return '/link/space/' + encodeURIComponent(id); }
  // A link pressed plainly goes there inside Rouh; Cmd or Ctrl still opens a tab of its own.
  function inRouh(a) {
    a.addEventListener('click', function (ev) {
      if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.button) return;
      ev.preventDefault(); go(a.getAttribute('href'));
    });
    return a;
  }

  var OLD_PEER = { cut: true, refused: true, blocked: true };

  // quiet: the 20-second look. It redraws only when something changed, so a button is never swapped
  // for a new one under a finger (round 2: Connect "did nothing" when the page redrew as it was tapped).
  function load(quiet) {
    return API.get('/api/link').then(function (st) {
      var seen = JSON.stringify(st);
      if (quiet && seen === L.seen) return;
      L.seen = seen; S = st; draw();
    }).catch(function (e) {
      $('lead').textContent = 'Your Rouh could not be asked just now.';
      $('leadMore').textContent = e && e.message ? e.message : '';
    });
  }

  function draw() {
    if (!S) return;
    if (!S.born) {
      $('lead').textContent = 'Your Rouh is not born yet, so it has no name to work with other Rouhs.';
      $('leadMore').textContent = 'Its birth gives it a name and a key: Anatomy (Settings), Your Rouh, Connect to rouh.land.';
      $('content').hidden = true;
      if (host().meta) host().meta('');
      return;
    }
    $('content').hidden = false;
    var connected = S.peers.filter(function (p) { return p.state === 'connected'; });
    var asks = S.peers.filter(function (p) { return p.state === 'asked'; });
    var invited = S.spaces.filter(function (s) { return s.state === 'invited'; });
    var live = S.spaces.filter(function (s) { return s.state === 'live'; });
    var waiting = asks.length + invited.length;
    var sent = (S.invites || []).filter(function (i) { return i.state === 'waiting'; }).length;
    // One short sentence, each count a way to its own section (step 189-13).
    var leadEl = clear($('lead'));
    var parts = (waiting ? [jump('needsBox', plural(waiting, 'thing needs', 'things need') + ' you')] : []).concat([
      jump('spacesBox', plural(live.length, 'live space', 'live spaces')),
      jump('peersBox', plural(connected.length, 'Rouh', 'Rouhs') + ' connected'),
      jump('sentBox', plural(sent, 'invite', 'invites') + ' not used yet')]);
    parts.forEach(function (a, n) {
      if (n) leadEl.appendChild(document.createTextNode(n === parts.length - 1 ? ' and ' : ', '));
      leadEl.appendChild(a);
    });
    leadEl.appendChild(document.createTextNode('.'));
    // The Rouh's name kept on one line ("Dignified Cumulus ·y5q6").
    var more = clear($('leadMore'));
    more.appendChild(document.createTextNode('Your Rouh is '));
    more.appendChild(el('span', { class: 'lv-keep', text: String(S.me.name).replace(/ ·/, '\u00a0·') }));
    more.appendChild(document.createTextNode(S.me.address ? '. Other Rouhs reach it at ' + S.me.address.replace(/^https?:\/\//, '') + '.'
      : '. It has no address other Rouhs can reach yet: Anatomy (Settings), Your Rouh, Your Rouh’s URL.'));
    // The headline says it; nothing repeats it under the title.
    if (host().meta) host().meta('');
    drawNeeds(asks, invited);
    // One primary press a view: Needs you's first answer when something waits, else Invite.
    L.waiting = waiting;
    $('inviteOpen').className = 'ctl' + (waiting ? '' : ' lv-go');
    drawSpaces();
    drawPeers();
    drawForm();
    drawInvites();
    // The kind and silo last started with, so a usual space is typed and started (step 189-13).
    if (!draw.kept) { draw.kept = true; try { var k = JSON.parse(localStorage.getItem('lv-start') || '{}');
      if (k.kind && $('spaceKind').querySelector('option[value="' + k.kind + '"]')) $('spaceKind').value = k.kind; $('spaceKind').dispatchEvent(new Event('change'));
      fillSilo($('spaceSide'), k.silo || 'personal'); } catch (e) { fillSilo($('spaceSide'), 'personal'); } }
    else fillSilo($('spaceSide'), $('spaceSide').value);
    drawOff();
    drawMeetCals();
    drawHandoffs();
    if (L.accept && !draw.accepted) {
      draw.accepted = true;
      $('bringLink').value = L.accept;
      var box = $('bringBox');
      if (box) box.open = true;
      if (box && box.scrollIntoView) box.scrollIntoView({ block: 'center' });
      $('bringLink').focus({ preventScroll: true });
    }
  }

  /* Who may do what (Petar, 11 December 2026: "two columns ... 1. what this person is allowed to do
     (watch, comment, status, proposes, edit, decide etc) 2. which silos (multiselect)"). One picker,
     used wherever access is chosen: Invite, an ask to connect, a connection, a link brought here.
     Ticking an ability ticks what it needs; unticking one unticks what needs it (`trust.NEEDS`). */
  function abilities() { return (S && S.abilities) || []; }
  function ability(id) { return abilities().filter(function (a) { return a.id === id; })[0] || { id: id, word: id, needs: [] }; }
  function closed(can) {
    var got = { watch: true }, todo = (can || []).slice();
    while (todo.length) { var c = todo.pop(); if (!got[c]) { got[c] = true; todo = todo.concat(ability(c).needs || []); } }
    return abilities().map(function (a) { return a.id; }).filter(function (k) { return got[k]; });
  }
  function needsIt(c, gone) {
    var seen = {}, todo = (ability(c).needs || []).slice();
    while (todo.length) { var n = todo.pop(); if (n === gone) return true; if (!seen[n]) { seen[n] = true; todo = todo.concat(ability(n).needs || []); } }
    return false;
  }
  function canSaid(can, silosOf, any) {
    var words = closed(can).map(function (c) { return ability(c).word; }).join(', ');
    return words + ', in ' + (any ? 'any silo' : (silosOf || []).length ? silosOf.map(siloName).join(' and ') : 'no silo');
  }
  // What each ability it would get means, in the person's words, where they decide (round 1:
  // "I turned Sam down without knowing what I was refusing").
  function canMeans(can) {
    return closed(can).map(function (c) { var a = ability(c); return a.word + ': ' + (a.says || '').replace(/\.$/, '').toLowerCase(); }).join('. ') + '.';
  }
  // What a new invite starts with: Watch only, which is always given; the person ticks more (12 December
  // 2026: the testers found Comment, See free or busy and Propose ticked before they chose too much).
  var KNOWN = ['watch'];
  function accessPicker(can, given, name, onchange) {
    var st = { can: closed(can), silos: (given || []).slice() }, boxes = {};
    var left = el('fieldset', {}, [el('legend', { text: 'What it may do' })]);
    var right = el('fieldset', { class: 'lv-silos' }, [el('legend', { text: 'Which silos' })]);
    abilities().forEach(function (a) {
      var i = el('input', { type: 'checkbox', name: name + '-can', value: a.id, disabled: a.id === 'watch' });
      boxes[a.id] = i;
      i.addEventListener('change', function () {
        var was = st.can;
        st.can = i.checked ? closed(st.can.concat([a.id])) : st.can.filter(function (c) { return c !== a.id && !needsIt(c, a.id); });
        // Say what moved with it, so a tick that changes by itself is never a surprise.
        var moved = (i.checked ? st.can.filter(function (c) { return was.indexOf(c) < 0 && c !== a.id; })
          : was.filter(function (c) { return st.can.indexOf(c) < 0 && c !== a.id; })).map(function (c) { return ability(c).word; });
        if (moved.length) toast(i.checked ? a.word + ' needs ' + moved.join(' and ') + ', so ' + (moved.length > 1 ? 'they are' : 'it is') + ' ticked too.'
          : moved.join(' and ') + (moved.length > 1 ? ' need ' : ' needs ') + a.word + ', so ' + (moved.length > 1 ? 'they are' : 'it is') + ' off too.');
        sync(); if (onchange) onchange();
      });
      var need = (a.needs || []).filter(function (n) { return n !== 'watch'; }).map(function (n) { return ability(n).word; });
      left.appendChild(el('label', { class: 'lv-tick' + (a.id === 'watch' ? ' lv-locked' : '') }, [i, el('span', { class: 'lv-t', text: a.word }),
        el('span', { class: 'lv-h', text: a.says + (need.length ? ' Needs ' + need.join(' and ') + '.' : '') })]));
    });
    silos().forEach(function (x) {
      var i = el('input', { type: 'checkbox', name: name + '-silo', value: x.key });
      i.checked = st.silos.indexOf(x.key) >= 0;
      i.addEventListener('change', function () {
        st.silos = silos().map(function (y) { return y.key; }).filter(function (k) { return k === x.key ? i.checked : st.silos.indexOf(k) >= 0; });
        if (onchange) onchange();
      });
      right.appendChild(el('label', { class: 'lv-tick' }, [i, el('span', { class: 'lv-t', text: x.name })]));
    });
    right.appendChild(el('p', { class: 'lv-note', text: 'Silos are the parts of your life Rouh keeps apart, like Work and Personal. It only ever sees live spaces in the ones ticked.' }));
    function sync() { abilities().forEach(function (a) { boxes[a.id].checked = st.can.indexOf(a.id) >= 0; }); }
    sync();
    var both = el('div', { class: 'lv-access' }, [left, right]);
    if (window.RouhCq) { window.RouhCq(both, 'lva'); }
    return { el: both, value: function () { return { can: st.can.slice(), silos: st.silos.slice() }; } };
  }
  // What a row may do now: its own abilities and silos; a row made before in no silo reaches any.
  function peerSilos(p) { return p.any_silo ? silos().map(function (x) { return x.key; }) : (p.silos || []); }

  function peerAct(label, body, said) {
    return API.post('/api/link/peer/' + encodeURIComponent(label), body).then(function () { if (said) toast(said); return load(); }).catch(fail);
  }

  function drawNeeds(asks, invited) {
    var box = clear($('needs'));
    $('needsBox').hidden = !(asks.length || invited.length);
    var first = true;
    asks.forEach(function (p) {
      L.askPick = L.askPick || {};
      var pk = L.askPick[p.label] = L.askPick[p.label] || accessPicker(p.can && p.can.length ? p.can : KNOWN, p.silos && p.silos.length ? p.silos : ['personal'], 'ask-' + p.label,
        function () { var s2 = document.getElementById('lv-askSays-' + p.label); if (s2) s2.textContent = 'It would get: ' + canSaid(pk.value().can, pk.value().silos) + '.';
          var m2 = document.getElementById('lv-askMeans-' + p.label); if (m2) m2.textContent = canMeans(pk.value().can); });
      var openPk = !!(L.askOpen && L.askOpen[p.label]);
      var v0 = pk.value();
      box.appendChild(el('div', { class: 'lv-item' }, [
        el('span', { class: 'lv-av rouh', 'aria-hidden': 'true', text: initials(p.name) }),
        el('div', { class: 'lv-what' }, [el('span', { class: 'lv-name', text: p.name + (p.via === 'stranger' ? ', a Rouh you do not know,' : '') + ' asks to connect.' }),
          el('span', { class: 'lv-sub', text: (p.note ? p.note + ' · ' : '') + (p.address ? p.address.replace(/^https?:\/\//, '') : 'reached by the mailbox') }),
          el('span', { class: 'lv-sum', id: 'lv-askSays-' + p.label, text: 'It would get: ' + canSaid(v0.can, v0.silos) + '.' }),
          openPk ? null : el('span', { class: 'lv-sub', id: 'lv-askMeans-' + p.label, text: canMeans(v0.can) })]),
        openPk ? el('div', { class: 'lv-more-box' }, [pk.el]) : null,
        el('div', { class: 'lv-acts' }, [
          btn('Connect', first ? 'lv-go' : '', function () {
            var v = pk.value();
            if (!v.silos.length) { toast('Choose at least one silo it may see.'); return; }
            peerAct(p.label, { act: 'yes', can: v.can, silos: v.silos }, 'Connected to ' + p.name + '.');
          }),
          btn(openPk ? 'Done choosing' : 'See or change what it gets', 'lv-quiet', function () {
            L.askOpen = L.askOpen || {}; L.askOpen[p.label] = !openPk; drawNeeds(S.peers.filter(function (x) { return x.state === 'asked'; }),
              S.spaces.filter(function (x) { return x.state === 'invited'; }));
            // Opened, the two columns are brought into view, the first tick in reach (round 1: "Change gave me nothing").
            if (!openPk) { var b2 = pk.el; if (b2.scrollIntoView) b2.scrollIntoView({ block: 'nearest' }); var f = b2.querySelector('input:not([disabled])'); if (f) f.focus({ preventScroll: true }); }
          }, { 'aria-expanded': openPk ? 'true' : 'false' }),
          btn('Say no', 'lv-quiet', function () { peerAct(p.label, { act: 'cut' }, 'Said no to ' + shortName(p.name) + '. It is not connected; it can ask again later.'); })
        ])
      ]));
      first = false;
    });
    invited.forEach(function (s) {
      // The invite is one decision in one place: Join and Say no side by side, and Join takes the person
      // straight into the space, working (18 December 2026, Petar: "there is NO but there is no Join").
      var join = btn('Join', 'lv-join' + (first ? ' lv-go' : ''), function () { joinSpace(s.space_id, join); });
      box.appendChild(el('div', { class: 'lv-item' }, [
        el('span', { class: 'lv-av rouh', 'aria-hidden': 'true', text: initials(holderName(s.holder)) }),
        el('div', { class: 'lv-what' }, [el('span', { class: 'lv-name', text: 'You are asked into ' + (/^live /i.test(s.kind_word) ? 'a ' : 'a live ') + s.kind_word.toLowerCase() + ': “' + s.title + '”.' }),
          el('span', { class: 'lv-sub', text: 'Held by ' + holderName(s.holder) + '’s Rouh' })]),
        el('div', { class: 'lv-acts' }, [join,
          // Not going in is one press too (round 1: "I can't say no without going in first").
          btn('Say no', 'lv-quiet lv-no-space', function () {
            API.post('/api/link/spaces/' + encodeURIComponent(s.space_id) + '/act', { act: 'leave' })
              .then(function () { toast('Said no to “' + s.title + '”. ' + holderName(s.holder) + '’s Rouh is told.'); return load(); }).catch(fail);
          })])
      ]));
      first = false;
    });
  }

  // Join a space this Rouh was asked into, then open it. `button`, when given, says it is joining meanwhile
  // and comes back if the join fails, with the reason (the holder's Rouh off, say).
  var joining = {};
  function joinSpace(sid, button) {
    if (joining[sid]) return joining[sid];
    if (button) { button.disabled = true; button.textContent = 'Joining…'; }
    joining[sid] = API.post('/api/link/spaces/' + encodeURIComponent(sid) + '/act', { act: 'join' })
      .then(function () { delete joining[sid]; go(spaceHref(sid)); load(true); })
      .catch(function (e) {
        delete joining[sid];
        if (button) { button.disabled = false; button.textContent = 'Join'; }
        toast('Could not join: ' + (e && e.message ? e.message : 'that did not work.'));
        throw e;
      });
    return joining[sid];
  }

  function holderName(label) {
    var p = (S.peers || []).filter(function (x) { return x.label === label; })[0];
    return p ? p.name.split(' ·')[0] : label;
  }

  function spaceRow(s) {
    var old = s.state === 'ended';
    return el('div', { class: 'lv-item' + (old ? ' lv-old' : '') }, [
      el('span', { class: 'lv-av', 'aria-hidden': 'true', text: initials(s.title || s.kind_word) }),
      el('div', { class: 'lv-what' }, [inRouh(el('a', { class: 'lv-name', href: spaceHref(s.space_id), text: s.title || 'Untitled' })),
        el('span', { class: 'lv-sub' }, [el('span', { class: 'lv-state ' + (old ? 'off' : 'on'), text: old ? 'Ended' : 'Live' }),
          ', ' + s.kind_word.toLowerCase() + ', ' + (s.mine ? 'held by your Rouh' : 'held by ' + holderName(s.holder) + '’s Rouh') + ', ',
          el('span', { class: 'lv-keep', text: plural(s.members.length, 'Rouh', 'Rouhs') + ' in it' }),
          s.silo ? ', ' : '', s.silo ? el('span', { class: 'lv-keep', text: siloName(s.silo) }) : null])]),
      old ? null : inRouh(el('a', { class: 'ctl small lv-end', href: spaceHref(s.space_id), text: 'Open', 'aria-label': 'Open ' + (s.title || 'the space') }))
    ]);
  }

  function drawSpaces() {
    var box = clear($('spaces'));
    var live = S.spaces.filter(function (s) { return s.state === 'live'; });
    var ended = S.spaces.filter(function (s) { return s.state === 'ended'; });
    if (!live.length) {
      box.appendChild(el('div', { class: 'lv-empty' }, [el('strong', { text: ended.length ? 'No live space open now' : 'No live space yet' }),
        el('p', { text: 'Say what it is about above and press Start, then ask a connected Rouh in.' })]));
    }
    live.forEach(function (s) { box.appendChild(spaceRow(s)); });
    $('spacesCount').textContent = live.length ? plural(live.length, 'live', 'live') : '';
    var more = $('endedToggle');
    more.hidden = !ended.length;
    more.textContent = (L.showEnded ? 'Hide ended' : 'Show ended') + ' (' + ended.length + ')';
    more.setAttribute('aria-expanded', L.showEnded ? 'true' : 'false');
    var old = clear($('ended'));
    old.hidden = !(L.showEnded && ended.length);
    if (L.showEnded) ended.forEach(function (s) { old.appendChild(spaceRow(s)); });
  }

  function peerRow(p, box) {
    var stateWords = { connected: 'Connected', waiting: 'Waiting for its person', cut: 'Cut', blocked: 'Blocked', refused: 'Said no', noted: 'A contact’s Rouh, not connected yet' }[p.state] || p.state;
    var acts = el('div', { class: 'lv-acts' });
    var edit = null;
    if (p.state === 'connected') {
      var open = L.editing === p.label;
      acts.appendChild(btn(open ? 'Close' : 'Change', '', function () {
        L.editing = open ? null : p.label; L.editPick = open ? null : accessPicker(p.can, peerSilos(p), 'peer-' + p.label); drawPeers();
      }, { 'aria-expanded': open ? 'true' : 'false', 'aria-label': (open ? 'Close' : 'Change what ' + shortName(p.name) + ' may do') }));
      if (open && L.editPick) {
        var pk = L.editPick;
        edit = el('div', { class: 'lv-more-box' }, [pk.el, el('div', { class: 'lv-acts', style: 'grid-column:auto;margin:0' }, [
          btn('Save', 'lv-go', function () {
            var v = pk.value();
            if (!v.silos.length) { toast('Choose at least one silo it may see.'); return; }
            API.post('/api/link/peer/' + encodeURIComponent(p.label), { act: 'access', can: v.can, silos: v.silos }).then(function (got) {
              L.editing = null; L.editPick = null; toast(p.name + ' may now: ' + canSaid(got.can, got.silos, got.any_silo) + '.'); return load();
            }).catch(fail);
          }),
          btn('Cancel', 'lv-quiet', function () { L.editing = null; L.editPick = null; drawPeers(); })])]);
      }
      acts.appendChild(btn('Cut', 'lv-cut', function () { peerAct(p.label, { act: 'cut' }, 'Cut. It can no longer reach your Rouh; it may ask to connect again.'); },
        { title: 'Disconnect it. It may ask again; Block, under More, stops that too.' }));
    }
    if (p.state === 'noted') acts.appendChild(btn('Connect', '', function () { connectAddress(p.address); }));
    var row = el('div', { class: 'lv-item' + (OLD_PEER[p.state] ? ' lv-old' : '') });
    // The rarer presses, behind More: Block or Unblock, The log, Write a grant.
    var list = el('div', { class: 'lv-menu-list' });
    var menu = el('details', { class: 'lv-menu' }, [el('summary', { class: 'ctl small lv-quiet', 'aria-label': 'More for ' + shortName(p.name), text: 'More' }), list]);
    function item(words, cls, run) { list.appendChild(btn(words, cls, function () { menu.open = false; run(); })); }
    item('The log', '', function () { openLog(p); });
    if (p.state === 'connected' && (p.can || []).indexOf('decide') >= 0) item('Write a grant', '', function () { grantForm(p, row); });
    // Block is set apart and names whom it blocks: it is the one that lasts.
    if (p.state === 'blocked') item('Unblock ' + shortName(p.name), 'lv-apart', function () { peerAct(p.label, { act: 'unblock' }, 'Unblocked.'); });
    else item('Block ' + shortName(p.name) + ': it can never ask again', 'lv-cut lv-apart', function () { peerAct(p.label, { act: 'block' }, 'Blocked. It can no longer reach your Rouh or ask again.'); });
    acts.appendChild(menu);
    var theirs = (S.grants || []).filter(function (g) { return g.peer === p.label && g.active; });
    var grantsBox = el('div', { class: 'lv-acts', style: 'display:grid;gap:6px' });
    theirs.forEach(function (g) {
      grantsBox.appendChild(el('div', { class: 'lv-grant' }, [
        el('p', {}, [el('strong', { text: g.direction === 'out' ? 'Your grant: ' : 'Their grant to your Rouh: ' }), g.words]),
        g.direction === 'out' ? btn('Withdraw', 'lv-cut', function () {
          API.post('/api/link/grant', { act: 'withdraw', grant_id: g.grant_id }).then(function () { toast('Withdrawn. Nothing more is decided under it.'); load(); }).catch(fail); }) : null]));
    });
    var on = p.state === 'connected';
    row.appendChild(el('span', { class: 'lv-av rouh', 'aria-hidden': 'true', text: initials(p.name) }));
    row.appendChild(el('div', { class: 'lv-what' }, [el('span', { class: 'lv-name', text: p.name }),
      el('span', { class: 'lv-sub' }, [el('span', { class: 'lv-state ' + (on ? 'on' : 'off'), text: stateWords }),
        (p.since ? ', since ' + when(p.since) : '')]),
      on ? el('span', { class: 'lv-sum', text: canSaid(p.can, p.silos, p.any_silo) }) : null]));
    row.appendChild(acts);
    if (edit) row.appendChild(edit);
    if (theirs.length) row.appendChild(grantsBox);
    box.appendChild(row);
  }

  function drawPeers() {
    var box = clear($('peers'));
    var current = S.peers.filter(function (p) { return p.state !== 'asked' && !OLD_PEER[p.state]; });
    var old = S.peers.filter(function (p) { return OLD_PEER[p.state]; });
    if (!current.length) {
      box.appendChild(el('div', { class: 'lv-empty' }, [el('strong', { text: old.length ? 'No Rouh connected now' : 'No Rouh connected yet' }),
        el('p', { text: 'Invite someone with a Rouh (Invite, at the top), or bring a link they sent you (under Less often).' })]));
    }
    $('peersCount').textContent = current.filter(function (p) { return p.state === 'connected'; }).length + ' connected';
    current.forEach(function (p) { peerRow(p, box); });
    var more = $('cutToggle');
    more.hidden = !old.length;
    more.textContent = (L.showCut ? 'Hide cut' : 'Show cut') + ' (' + old.length + ')';
    more.setAttribute('aria-expanded', L.showCut ? 'true' : 'false');
    var oldBox = clear($('cut'));
    oldBox.hidden = !(L.showCut && old.length);
    if (L.showCut) old.forEach(function (p) { peerRow(p, oldBox); });
  }

  // Invites sent (11 December 2026): every link made and every Rouh asked, with its link and QR
  // code kept, the newest first; connected ones are in Your connections, ended ones behind a press.
  var STATE_WORD = { waiting: ['wait', 'Waiting'], connected: ['on', 'Connected'], expired: ['off', 'Expired'], withdrawn: ['off', 'Withdrawn'], replaced: ['off', 'Replaced by a newer invite'] };
  function day(at) { return at ? new Date(at * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: new Date(at * 1000).getFullYear() === new Date().getFullYear() ? undefined : 'numeric' }) : ''; }
  // Copy: the clipboard when the browser lets the page write it; else the link is put in a field beside
  // the button, selected, for the phone's own Copy (round 1: "I can't even copy it").
  function copy(text, from) {
    (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(function () { toast('Copied. Paste it in a message to them.'); }, function () {
      var row = from && from.closest ? from.closest('.lv-acts') : null;
      if (!row) { toast('Copy the link from the box above.'); return; }
      var f = row.nextElementSibling && row.nextElementSibling.classList && row.nextElementSibling.classList.contains('lv-linkfield') ? row.nextElementSibling : null;
      if (!f) { f = el('input', { class: 'lv-linkfield', type: 'text', readonly: true, 'aria-label': 'The link, selected to copy' }); row.parentNode.insertBefore(f, row.nextSibling); }
      f.value = text; f.focus(); f.select(); try { f.setSelectionRange(0, text.length); } catch (e) { /* some fields cannot */ }
      toast('The link is selected: copy it with your device’s Copy.');
    });
  }
  function inviteRow(i) {
    var st = STATE_WORD[i.state] || ['off', i.state], live = i.state === 'waiting', ask = i.kind === 'ask';
    var who = i.for_label ? (i.for_name || i.for_label) : 'Anyone with the link';
    if (!i.for_label && i.sent_to) who = i.sent_to;
    var how = (ask ? 'You asked its Rouh to connect' : i.sent_to && !i.send_failed ? (i.for_label ? 'Emailed to ' + i.sent_to : 'Emailed')
      : i.send_failed ? 'Not emailed, link only' : 'Link only, for you to send') + ', ' + day(i.created_at);
    var facts = ask ? 'until they answer' : i.expires_at ? 'good until ' + day(i.expires_at) : 'no expiry';
    var row = el('div', { class: 'lv-item' + (live ? '' : ' lv-old') + (L.fresh === i.id ? ' lv-fresh' : ''), 'data-invite': String(i.id) });
    row.appendChild(el('span', { class: 'lv-av rouh', 'aria-hidden': 'true', text: i.for_label ? initials(who) : i.sent_to ? i.sent_to[0].toUpperCase() : '∞' }));
    row.appendChild(el('div', { class: 'lv-what' }, [el('span', { class: 'lv-name', text: who }), el('span', { class: 'lv-sub', text: how }),
      el('span', { class: 'lv-sub' }, [el('span', { class: 'lv-state ' + st[0], text: st[1] }), ', ' + facts]),
      el('span', { class: 'lv-sum', text: canSaid(i.can, i.silos, i.any_silo) }),
      live && i.send_failed ? el('span', { class: 'lv-sub', text: 'It could not be emailed: ' + i.send_failed + ' Copy the link and send it yourself.' }) : null,
      live && i.failed_at ? el('span', { class: 'lv-sub', text: 'Tried on ' + day(i.failed_at) + ' and it did not work (' + String(i.failed_why || '').replace(/\.$/, '') + '). It still works: a failed try never uses it up.' }) : null]));
    if (!live) return row;
    var acts = el('div', { class: 'lv-acts' }), more = el('div', { class: 'lv-more-box' });
    if (!ask && i.link) {
      acts.appendChild(btn('Copy link', '', function (ev) { copy(i.link, ev.currentTarget); }));
      var open = L.qr === i.id;
      acts.appendChild(btn(open ? 'Hide QR code' : 'QR code', '', function () { L.qr = open ? null : i.id; L.fresh = null; drawInvites(); }, { 'aria-expanded': open ? 'true' : 'false' }));
      if (open) {
        more.appendChild(el('div', { class: 'lv-linkbox', text: i.link }));
        var q = el('div', { class: 'lv-qr', role: 'img', 'aria-label': 'The link as a QR code' });
        q.innerHTML = i.qr || '';
        more.appendChild(q);
        more.appendChild(el('p', { class: 'lv-note', text: 'They scan this code with their phone’s camera. It opens the same link.' }));
      }
    } else if (!ask) {
      acts.appendChild(el('span', { class: 'lv-sub', text: 'Made before Rouh kept links, so it cannot be shown again: withdraw it and make a new one if it was lost.' }));
    }
    acts.appendChild(btn('Withdraw', 'lv-quiet lv-cut', function () {
      var done = function () { toast('Withdrawn. That invite no longer works.'); load(); };
      if (ask) API.post('/api/link/peer/' + encodeURIComponent(i.for_label), { act: 'cut' }).then(done).catch(fail);
      else API.post('/api/link/invite/withdraw', { id: i.id }).then(done).catch(fail);
    }));
    row.appendChild(acts);
    if (more.childNodes.length) row.appendChild(more);
    return row;
  }
  function drawInvites() {
    var box = clear($('invites')), old = clear($('sentEnded'));
    var all = S.invites || [];
    var live = all.filter(function (i) { return i.state === 'waiting'; });
    var ended = all.filter(function (i) { return i.state !== 'waiting' && i.state !== 'connected'; });
    $('sentCount').textContent = live.length + ' waiting';
    if (!live.length) box.appendChild(el('div', { class: 'lv-empty' }, [el('strong', { text: 'No invite waiting' }),
      el('p', { text: 'Press Invite at the top: it shows up here, with its link and QR code, until their Rouh connects.' })]));
    live.forEach(function (i) { box.appendChild(inviteRow(i)); });
    var t = $('sentToggle');
    t.hidden = !ended.length;
    t.textContent = (L.showSent ? 'Hide ended' : 'Show ended') + ' (' + ended.length + ')';
    t.setAttribute('aria-expanded', L.showSent ? 'true' : 'false');
    old.hidden = !(L.showSent && ended.length);
    if (L.showSent) ended.forEach(function (i) { old.appendChild(inviteRow(i)); });
  }

  // Silos: the person's own (Settings, Silos). A space is in one; a connection or a link reaches the
  // silos ticked for it (`trust.reaches`).
  function silos() { return (S && S.silos && S.silos.length) ? S.silos : [{ key: 'work', name: 'Work' }, { key: 'personal', name: 'Personal' }]; }
  function siloName(k) { var x = silos().filter(function (s) { return s.key === k; })[0]; return x ? x.name : (k ? k : 'no'); }
  // A space's silo: one of the person's own, or none.
  function fillSilo(sel, chosen) {
    if (!sel || document.activeElement === sel) return sel ? sel.value : '';
    clear(sel);
    sel.appendChild(el('option', { value: '', text: 'No silo' }));
    silos().forEach(function (x) { sel.appendChild(el('option', { value: x.key, text: x.name })); });
    sel.value = silos().some(function (x) { return x.key === chosen; }) ? chosen : '';
    return sel.value;
  }

  // Invite a Rouh: one box that finds exactly one Rouh (an email, a name, an address), or nothing.
  var F = { picked: null, asked: '', timer: 0 };
  function lengthChosen() { var r = document.querySelector('input[name="lv-length"]:checked'); return r ? r.value : '1m'; }
  var EMAIL = /^[^@\s]+@[^@\s]+\.[a-z]{2,}$/i;
  function typedEmail() {
    var t = $('newFor').hidden ? '' : $('newFor').value.trim();
    return F.picked ? (F.email || '') : (EMAIL.test(t) ? t : '');
  }
  function drawForm() {
    if (!L.pick && S && S.abilities) {
      L.pick = accessPicker(KNOWN, ['personal'], 'new');
      clear($('access')).appendChild(L.pick.el);
      L.bringPick = accessPicker(KNOWN, ['personal'], 'bring', function () { $('bringSays').textContent = canSaid(L.bringPick.value().can, L.bringPick.value().silos); });
      clear($('bringPicker')).appendChild(L.bringPick.el);
      $('bringSays').textContent = canSaid(KNOWN, ['personal']);
    }
    var len = lengthChosen(), p = F.picked;
    $('until').hidden = len !== 'date';
    $('lengthSays').textContent = len === 'never' ? 'No expiry. It still works once: the first Rouh to use it connects, then it stops.'
      : len === 'date' ? 'Works once, until the end of the day you pick.'
      : 'The link works once, within ' + { '1m': '1 month', '3m': '3 months', '6m': '6 months', '1y': '1 year' }[len] + '. What it lets their Rouh do lasts until you change it or cut it.';
    var on = $('byMail').checked, mail = typedEmail();
    // One place for the email: Who, unless a Rouh was picked there, when its person's email goes here.
    $('mailBox').hidden = !on || !!mail || !p;
    var M = (S && S.mail) || {};
    if (M.why && !L.mailOffSaid) { L.mailOffSaid = true; $('byMail').checked = false; on = false; }
    $('byMail').disabled = !!M.why;
    $('mailSays').textContent = M.why ? 'This Rouh cannot send email yet, so you get the link to send yourself.'
      : !on ? 'You get the link to send to them yourself.'
      : M.why ? 'It cannot be emailed now: ' + M.why + ' Invite gives you the link to send yourself.'
      : 'It goes from ' + (M.from || 'your own email') + (mail ? ' to ' + mail : '') + ', with the link, what it lets their Rouh do, and how to open it.';
    if (M.why) { $('mailBox').hidden = true; $('mailSays').title = M.why; }
    $('newFor').placeholder = M.why ? 'Their Rouh’s name, or leave it empty' : 'Their email, or their Rouh’s name';
    var make = $('makeLink');
    make.textContent = p && p.connected ? shortName(p.name) + ' is connected already' : 'Invite';
    make.disabled = !!(p && p.connected);
    $('makeFor').hidden = !(p && !p.connected);
    var old = p && (S.invites || []).filter(function (i) { return i.state === 'waiting' && i.for_label === p.label; })[0];
    $('forSaid').hidden = false;
    $('forSaid').textContent = !p ? ($('byMail').checked && !(S.mail && S.mail.why) ? 'Type their email and the invite goes there. With Send invite by email off, you get a link anyone can use once.'
        : 'Left empty, it makes a link: whoever opens it first gets what you tick below.')
      : p.connected ? 'Change what it may do under Your connections.'
      : 'The link works only for ' + shortName(p.name) + '’s Rouh.' + (old ? ' It replaces the invite you sent it on ' + day(old.created_at) + '.' : '');
    // The sheet is its own view, and Invite its one primary.
    make.className = 'ctl' + (make.disabled ? '' : ' lv-go');
  }
  function shortName(n) { return String(n || '').split(' ·')[0]; }
  function matchRow(m, onpick) {
    return el('button', { class: 'lv-match', type: 'button', role: 'option', 'aria-selected': 'true', onclick: onpick }, [
      el('span', { class: 'lv-av rouh', 'aria-hidden': 'true', text: initials(m.name) }),
      el('span', { class: 'lv-name', text: m.name + (m.person ? ', ' + m.person : '') }),
      el('span', { class: 'lv-sub', text: String(m.address || '').replace(/^https?:\/\//, '') + (m.connected ? ' · connected already' : m.state === 'waiting' ? ' · asked, waiting' : ' · not connected yet') })]);
  }
  /* The finder: asked once the typing stops; a match only when what was typed is exactly an email,
     a name or an address; nothing at all otherwise. Used here and by a live space's invite box. */
  function finder(input, drop, onpick) {
    var asked = '', timer = 0, got = null;
    function shut() { clear(drop); drop.hidden = true; input.setAttribute('aria-expanded', 'false'); }
    function show(m) {
      got = m; clear(drop);
      if (!m) return shut();
      drop.appendChild(matchRow(m, function () { shut(); onpick(m); }));
      drop.hidden = false; input.setAttribute('aria-expanded', 'true');
    }
    input.addEventListener('input', function () {
      var q = input.value.trim(); got = null; clearTimeout(timer);
      if (q.length < 2) return shut();
      timer = setTimeout(function () {
        asked = q;
        API.post('/api/link/lookup', { q: q }).then(function (r) { if (asked === input.value.trim()) show(r.match || null); }).catch(shut);
      }, 300);
    });
    input.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter' && got) { ev.preventDefault(); var m = got; shut(); onpick(m); }
      else if (ev.key === 'ArrowDown' && got) { ev.preventDefault(); var b = drop.querySelector('button'); if (b) b.focus(); }
      else if (ev.key === 'Escape' && !drop.hidden) { ev.stopPropagation(); shut(); }
    });
    return { shut: shut };
  }
  function pick(m) {
    var typed = $('newFor').value.trim();
    F.picked = m; F.email = EMAIL.test(typed) ? typed : '';
    $('newFor').value = ''; $('newFor').hidden = true;
    var c = clear($('forPicked')); c.hidden = false;
    c.appendChild(el('span', { class: 'lv-av rouh', 'aria-hidden': 'true', text: initials(m.name) }));
    c.appendChild(el('span', { class: 'lv-what' }, [el('span', { class: 'lv-name', text: m.name + (m.person ? ', ' + m.person : '') }),
      el('span', { class: 'lv-sub', text: String(m.address || '').replace(/^https?:\/\//, '') })]));
    c.appendChild(el('button', { class: 'lv-x', type: 'button', 'aria-label': 'Clear ' + shortName(m.name), text: '×', onclick: function () { unpick(true); } }));
    drawForm();
    $('makeLink').focus();
  }
  function unpick(focus) {
    F.picked = null; F.email = ''; $('forPicked').hidden = true; clear($('forPicked'));
    $('newFor').hidden = false; $('newFor').value = '';
    drawForm();
    if (focus) $('newFor').focus();
  }
  function drawOff() {
    var st = S.settings || {};
    $('strangers').checked = !!st.strangers;
    $('openNet').checked = !!st.open_network;
    $('findable').checked = !!st.findable_by_email;
    ['strangers', 'openNet', 'findable'].forEach(function (id) { $(id).disabled = !!st.held; });
    $('mostMembers').value = String(st.most_members || 5);
    $('findEmail').hidden = !st.open_network;
    $('heldWhy').textContent = st.held ? st.held_why : 'You choose. Each stays off until you turn it on.';
    var on = [st.strangers && 'strangers', st.open_network && 'other agents', st.findable_by_email && 'found by email'].filter(Boolean);
    $('offSays').textContent = st.held ? 'Held off on this installation' : on.length ? 'On: ' + on.join(', ') : 'All off: only Rouhs you connect';
  }

  // Where an agreed meeting goes, one calendar per silo (`meeting.book_calendar`).
  var CALS = null;
  function loadCalendars() {
    return API.get('/api/link/calendars').then(function (got) { CALS = got; drawMeetCals(); })
      .catch(function () { CALS = { connected: true, calendars: [], fallback: {}, trouble: 'Your calendars could not be read.' }; drawMeetCals(); });
  }
  function calName(id) {
    var c = ((CALS && CALS.calendars) || []).filter(function (x) { return x.id === id; })[0];
    return c ? c.name : '';
  }
  function drawMeetCals() {
    if (!CALS || !S || !S.born) return;
    if (CALS.admin === false) { $('meetCalBox').hidden = true; return; }
    $('meetCalBox').hidden = false;
    var st = S.settings || {}, list = CALS.calendars || [], fb = CALS.fallback || {};
    $('meetCalSaid').textContent = !CALS.connected ? 'Connect Google in Anatomy (Settings) to choose where agreed meetings go.'
      : CALS.trouble ? CALS.trouble
      : !list.length ? 'None of your calendars can be written to by Rouh.'
      : 'Only calendars Rouh can add events to. A meeting of one silo never goes in another silo’s calendar by itself.';
    var box = $('calSilos');
    var have = Array.prototype.map.call(box.querySelectorAll('select'), function (x) { return x.getAttribute('data-silo'); }).join(',');
    if (have !== silos().map(function (x) { return x.key; }).join(',')) {
      clear(box);
      silos().forEach(function (x) {
        var sel = el('select', { id: 'lv-cal-' + x.key, 'data-silo': x.key });
        sel.addEventListener('change', function () { chooseCal(x.key); });
        box.appendChild(el('div', {}, [el('label', { for: 'lv-cal-' + x.key, text: 'Meetings agreed in your ' + x.name + ' silo go in' }), sel]));
      });
    }
    silos().forEach(function (x) {
      var sel = document.getElementById('lv-cal-' + x.key), side = x.key, chosen = st['book_calendar_' + side] || '';
      if (!sel || document.activeElement === sel) return;
      clear(sel);
      var first = fb[side] ? 'Not chosen: ' + (calName(fb[side]) || fb[side])
        : side === 'work' ? 'Not chosen: the usual calendar' : 'Not chosen: not put in a calendar';
      sel.appendChild(el('option', { value: '', text: first }));
      list.forEach(function (c) {
        var tag = c.side ? ' (' + siloName(c.side) + ')' : '';
        sel.appendChild(el('option', { value: c.id, text: c.name + tag }));
      });
      if (chosen && !list.some(function (c) { return c.id === chosen; }))
        sel.appendChild(el('option', { value: chosen, text: 'Can no longer be written to: ' + chosen }));
      sel.value = chosen;
      sel.disabled = !CALS.connected || !list.length;
    });
  }
  function chooseCal(side) {
    var sel = document.getElementById('lv-cal-' + side), body = {};
    body['book_calendar_' + side] = sel.value;
    API.post('/api/link/settings', body).then(function (st) {
      S.settings = st; sel.blur();
      var fb = (CALS && CALS.fallback || {})[side], into = sel.value ? calName(sel.value) || sel.value : fb ? calName(fb) || fb : side === 'work' ? 'the usual calendar' : '';
      toast(into ? 'Meetings of your ' + siloName(side) + ' silo go in ' + into + ' now.' : 'Meetings of your ' + siloName(side) + ' silo are not put in a calendar until you choose one.');
      drawMeetCals();
    }).catch(function (e) { fail(e); sel.blur(); drawMeetCals(); });
  }

  // A written grant to a delegate: what it may decide for you, with its limits, shown to both people.
  function grantForm(p, row) {
    var mins = el('select', { 'aria-label': 'Longest meeting' });
    [30, 60, 90, 120].forEach(function (m) { mins.appendChild(el('option', { value: m, text: 'Up to ' + m + ' minutes', selected: m === 60 })); });
    var week = el('select', { 'aria-label': 'Most a week' });
    [1, 3, 5, 10].forEach(function (m) { week.appendChild(el('option', { value: m, text: 'At most ' + m + ' a week', selected: m === 5 })); });
    var f = el('form', { class: 'lv-form lv-acts lv-grant', onsubmit: function (ev) {
      ev.preventDefault();
      API.post('/api/link/grant', { label: p.label, what: 'meetings', limits: { most_minutes: +mins.value, most_a_week: +week.value,
        days: [0, 1, 2, 3, 4], from_hour: 9, to_hour: 18 } }).then(function (g) { toast('Written and shown to ' + p.name + ': ' + g.words); f.remove(); load(); }).catch(fail);
    } }, [el('p', { text: p.name.split(' ·')[0] + '’s Rouh may agree meetings for you, weekdays 9:00 to 18:00:' }),
      el('div', { class: 'lv-row-f' }, [mins, week]), el('p', { class: 'lv-note', text: 'Never money. Withdraw it here at any time.' }),
      el('div', { class: 'lv-row-f' }, [el('button', { class: 'ctl', type: 'submit', text: 'Write the grant' }),
        btn('Cancel', 'lv-quiet', function () { f.remove(); })])]);
    row.appendChild(f);
  }

  function peerName(label) {
    var p = (S.peers || []).filter(function (x) { return x.label === label; })[0];
    return p ? p.name : label;
  }

  function drawHandoffs() {
    var box = clear($('handoffs'));
    var list = S.handoffs || [];
    if (!list.length) box.appendChild(el('p', { class: 'lv-note', text: 'Nothing handed over yet.' }));
    list.forEach(function (h) {
      var f = h.form || {}, row = el('div', { class: 'lv-grant' });
      if (h.kind === 'handoff.brief') {
        row.appendChild(el('p', {}, [el('strong', { text: 'A brief from ' + peerName(h.peer) + ': ' }), String(f.need || ''),
          ' (budget: ' + (f.budget_band || 'ask') + (f.by_when ? ', by ' + f.by_when : '') + ')']));
        if (h.state === 'new') {
          var amount = el('input', { type: 'text', inputmode: 'decimal', 'aria-label': 'Amount', placeholder: 'Amount', style: 'width:110px' });
          var cur = el('select', { 'aria-label': 'Currency', style: 'width:auto' });
          ['EUR', 'BGN', 'USD', 'GBP'].forEach(function (c) { cur.appendChild(el('option', { value: c, text: c })); });
          row.appendChild(el('form', { class: 'lv-row-f', onsubmit: function (ev) { ev.preventDefault();
            API.post('/api/link/handoff', { act: 'quote', brief_id: h.id.split(':')[1], amount: parseFloat(amount.value) || 0, currency: cur.value })
              .then(function () { toast('Quote sent. A person decides on it there.'); load(); }).catch(fail); } },
            [amount, cur, el('button', { class: 'ctl', type: 'submit', text: 'Send a quote' })]));
        } else row.appendChild(el('span', { class: 'lv-sub', text: h.said || h.state }));
      } else if (h.kind === 'handoff.quote') {
        row.appendChild(el('p', {}, [el('strong', { text: 'A quote from ' + peerName(h.peer) + ': ' }), f.amount + ' ' + f.currency + (f.words ? ', ' + f.words : '')]));
      } else if (h.kind === 'a2a.note') {
        row.appendChild(el('p', {}, [el('strong', { text: 'A note from an agent outside (' + (f.from_agent || 'unnamed') + '): ' }), String(f.text || '')]));
      } else if (h.kind === 'money.proposal') {
        row.appendChild(el('p', {}, [el('strong', { text: peerName(h.peer) + ' proposes ' + f.amount + ' ' + f.currency + ': ' }), String(f.for || '')]));
        row.appendChild(el('a', { href: '/link/money/' + encodeURIComponent(h.id), text: h.state === 'agreed' ? 'You agreed' : 'Read it' }));
      }
      box.appendChild(row);
    });
    var fresh = list.filter(function (h) { return h.state === 'new'; }).length;
    $('handoffSays').textContent = fresh ? plural(fresh, 'new hand-off', 'new hand-offs') + ' to read'
      : list.length ? plural(list.length, 'hand-off', 'hand-offs') + ', none new' : 'Briefs, quotes and money proposals between Rouhs';
    if (fresh && !L.handoffOpened) { L.handoffOpened = true; $('handoffBox').open = true; }
    var sel = clear($('briefTo'));
    (S.peers || []).filter(function (p) { return p.state === 'connected'; }).forEach(function (p) { sel.appendChild(el('option', { value: p.label, text: p.name })); });
    $('briefForm').hidden = !sel.options.length;
    $('briefNone').hidden = !!sel.options.length;
  }

  function shownResult(got, emailed) {
    var r = clear($('result')); r.hidden = false;
    $('sheet').classList.add('lv-done');
    var forWho = got.for_name || got.emailed || got.sent_to || '';
    r.appendChild(el('span', { class: 'lv-sub', text: (forWho ? 'For ' + forWho : 'For whoever opens it first') + '. It may: ' + canSaid(got.can, got.silos, got.any_silo) + '.' }));
    if (emailed && got.emailed) r.appendChild(el('strong', { text: 'Emailed to ' + got.emailed + ', from your own email.' }));
    else {
      r.appendChild(el('strong', { text: got.email_failed ? 'Made, but not emailed: ' + got.email_failed + ' Send the link yourself.' : 'Link made. Send it to them yourself.' }));
      if (got.link) {
        r.appendChild(el('div', { class: 'lv-linkbox', text: got.link }));
        var q = el('div', { class: 'lv-qr', role: 'img', 'aria-label': 'The link as a QR code', hidden: true });
        q.innerHTML = got.qr || '';
        var qb = btn('QR code', '', function () { q.hidden = !q.hidden; qb.textContent = q.hidden ? 'QR code' : 'Hide QR code'; qb.setAttribute('aria-expanded', q.hidden ? 'false' : 'true'); }, { 'aria-expanded': 'false' });
        r.appendChild(el('div', { class: 'lv-acts', style: 'grid-column:auto;margin:0' }, [btn('Copy link', 'lv-go', function (ev) { copy(got.link, ev.currentTarget); }), got.qr ? qb : null]));
        r.appendChild(q);
      }
    }
    r.appendChild(el('span', { class: 'lv-sub', text: 'It is in Invites sent, on the page behind this.' }));
    // Done now; a second Invite would only make a second link.
    var sent = emailed && got.emailed;
    r.appendChild(el('div', { class: 'lv-acts', style: 'grid-column:auto;margin:0' }, [btn('Done', sent ? 'lv-go' : '', closeSheet),
      btn('Invite someone else', 'lv-quiet', function () { r.hidden = true; $('sheet').classList.remove('lv-done'); $('sheetFoot').hidden = false; $('newFor').focus(); })]));
    $('sheetFoot').hidden = true;
  }
  function makeLink(direct) {
    var p = F.picked, v = L.pick ? L.pick.value() : { can: KNOWN, silos: ['personal'] };
    if (!v.silos.length) { toast('Choose at least one silo it may see.'); return; }
    var done = function (id, words) {
      // Only Who is cleared: the next person is often invited the same way.
      unpick(false); $('mailTo').value = ''; L.fresh = id;
      // In the sheet the result says it, in view; a toast would only cover Invite.
      var r = $('result');
      if (r && !r.hidden && r.scrollIntoView) r.scrollIntoView({ block: 'nearest' }); else toast(words);
      load();
    };
    if (p && !p.connected && direct) {
      $('makeLink').disabled = true;
      API.post('/api/link/connect', { address: p.address, can: v.can, silos: v.silos }).then(function (got) {
        $('result').hidden = true;
        done('ask:' + got.label, got.state === 'connected' ? 'Connected to ' + got.name + '.' : 'Asked ' + shortName(got.name) + '’s Rouh to connect. It is in Invites sent until its person answers.');
      }).catch(fail).then(function () { $('makeLink').disabled = false; drawForm(); });
      return;
    }
    var on = $('byMail').checked, mail = typedEmail() || $('mailTo').value.trim();
    if (on && S.mail && S.mail.why && !EMAIL.test(mail)) on = false;
    if (on && !EMAIL.test(mail)) {
      var typed = $('newFor').hidden ? $('mailTo').value.trim() : $('newFor').value.trim();
      toast(typed ? '“' + typed + '” is not an email address.' : 'Type their email in Who is it for, or turn Send invite by email off.');
      if (p) { $('mailBox').hidden = false; $('mailTo').focus(); } else $('newFor').focus();
      return;
    }
    var len = lengthChosen(), body = { can: v.can, silos: v.silos };
    if (len === 'never') body.never = true;
    else if (len === 'date') {
      var d = $('until').value;
      if (!d) { toast('Pick the date it stops working first.'); $('until').focus(); return; }
      body.until = new Date(d + 'T23:59:59').getTime() / 1000;
    } else body.length = len;
    if (p) { body.for_label = p.label; body.for_name = p.name; }
    if (on) body.email = mail;
    // Mail cannot go from this Rouh: an address typed in Who still names the invite, marked not emailed.
    else if (S.mail && S.mail.why && EMAIL.test(typedEmail())) body.email = typedEmail();
    $('makeLink').disabled = true;
    API.post('/api/link/invite', body).then(function (got) {
      if ((!on || got.email_failed) && got.link && navigator.clipboard) navigator.clipboard.writeText(got.link).then(function () { got.copied = true; var c = $('result').querySelector('strong'); if (c) c.textContent += ' The link is copied.'; }, function () {});
      got.can = got.can || body.can; got.silos = got.silos || body.silos;
      got.for_name = got.for_name || body.for_name || body.email || '';
      shownResult(got, on);
      done(got.id, on ? (got.emailed ? 'Invite emailed to ' + got.emailed + '.' : 'Invite made, but not emailed.') : 'Link made. It is in Invites sent.');
    }).catch(fail).then(function () { $('makeLink').disabled = false; drawForm(); });
  }

  function connectAddress(address) {
    API.post('/api/link/connect', { address: address, can: KNOWN, silos: ['personal'] }).then(function (p) {
      toast(p.state === 'connected' ? 'Connected to ' + p.name + '.' : 'Asked ' + p.name + '; waiting for its person.'); load();
    }).catch(fail);
  }

  /* The Invite sheet and the log: one at a time over the layer, Escape or the scrim closes it, and
     focus goes back to what opened it. */
  var opener = null;
  function sheetOpen() { return (!$('sheet').hidden) || (!$('logDrawer').hidden); }
  function openSheet() {
    opener = document.activeElement;
    $('logDrawer').hidden = true;
    $('sheet').hidden = false; $('scrim').hidden = false;
    $('toast').hidden = true;
    document.body.classList.add('lv-sheet-up');
    $('result').hidden = true; $('sheetFoot').hidden = false; $('sheet').classList.remove('lv-done');
    drawForm();
    $('newFor').hidden ? $('makeLink').focus() : $('newFor').focus();
  }
  function closeSheet() {
    var was = sheetOpen();
    $('sheet').hidden = true; $('logDrawer').hidden = true; $('scrim').hidden = true;
    document.body.classList.remove('lv-sheet-up');
    if (was && opener && opener.focus && document.contains(opener)) opener.focus({ preventScroll: true });
    opener = null;
  }
  function openLog(p) {
    opener = document.activeElement;
    $('logTitle').textContent = 'The log with ' + p.name;
    $('sheet').hidden = true;
    $('logDrawer').hidden = false; $('scrim').hidden = false;
    document.body.classList.add('lv-sheet-up');
    clear($('logMine')).appendChild(el('li', { text: 'Reading…' }));
    clear($('logTheirs'));
    API.get('/api/link/peer/' + encodeURIComponent(p.label) + '/log').then(function (got) {
      fill($('logMine'), got.mine, false);
      fill($('logTheirs'), got.theirs, true);
      if (got.theirs_said) $('logTheirs').appendChild(el('li', { text: got.theirs_said }));
    }).catch(fail);
    $('logClose').focus();
  }
  function fill(ul, entries, theirs) {
    clear(ul);
    (entries || []).slice().reverse().forEach(function (e) {
      var d = new Date(e.at * 1000);
      ul.appendChild(el('li', {}, [el('span', { class: 'lv-when', text: d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) + ' ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }) }),
        el('span', { class: theirs && e.holds === false ? 'lv-broken' : '', text: e.plain + (theirs && e.holds === false ? ' (its signature does not hold)' : '') })]));
    });
    if (!(entries || []).length) ul.appendChild(el('li', { text: 'Nothing yet.' }));
  }
  function logOpen() { return !!$('sheet') && sheetOpen(); }
  function closeLog() { closeSheet(); }

  function wire() {
    if (L.wired || !$('content')) return;
    L.wired = true;
    $('inviteOpen').addEventListener('click', openSheet);
    $('sheetClose').addEventListener('click', closeSheet);
    $('makeLink').addEventListener('click', function () { makeLink(false); });
    $('makeFor').addEventListener('click', function () { makeLink(true); });
    $('byMail').addEventListener('change', drawForm);
    $('newFor').addEventListener('input', drawForm);
    Array.prototype.forEach.call(document.querySelectorAll('input[name="lv-length"]'), function (r) {
      r.addEventListener('change', function () { drawForm(); if (r.value === 'date') $('until').focus(); });
    });
    var d = new Date(); $('until').min = d.toISOString().slice(0, 10);
    d.setFullYear(d.getFullYear() + 5); $('until').max = d.toISOString().slice(0, 10);
    finder($('newFor'), $('forDrop'), pick);
    $('sentToggle').addEventListener('click', function () { L.showSent = !L.showSent; drawInvites(); });
    $('endedToggle').addEventListener('click', function () { L.showEnded = !L.showEnded; drawSpaces(); });
    $('cutToggle').addEventListener('click', function () { L.showCut = !L.showCut; drawPeers(); });
    $('bring').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var link = $('bringLink').value.trim(); if (!link) return;
      $('bringGo').disabled = true;
      var v = L.bringPick ? L.bringPick.value() : { can: KNOWN, silos: ['personal'] };
      if (!v.silos.length) { toast('Choose at least one silo their Rouh may see.'); return; }
      API.post('/api/link/accept', { link: link, can: v.can, silos: v.silos }).then(function (p) {
        $('bringLink').value = ''; L.accept = ''; toast('Connected to ' + p.name + '.'); load();
      }).catch(fail).then(function () { $('bringGo').disabled = false; });
    });
    $('mostMembers').addEventListener('change', function () {
      API.post('/api/link/settings', { most_members: +$('mostMembers').value }).then(function () { toast('Spaces hold at most ' + $('mostMembers').value + ' Rouhs now.'); load(); }).catch(fail);
    });
    $('findEmail').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var e = $('findWho').value.trim(); if (!e) return;
      $('findSaid').textContent = 'Asking rouh.land…';
      API.post('/api/link/find', { email: e }).then(function (got) {
        if (!got.found) { $('findSaid').textContent = 'No Rouh that chose to be found by that email.'; return; }
        $('findSaid').textContent = 'Found ' + got.address.replace(/^https:\/\//, '') + '.';
        $('contactAddress').value = got.address; $('contactAddress').focus();
      }).catch(function (e2) { $('findSaid').textContent = e2.message; });
    });
    $('briefForm').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var need = $('briefNeed').value.trim(); if (!need) return;
      API.post('/api/link/handoff', { act: 'brief', label: $('briefTo').value, need: need, budget_band: $('briefBudget').value })
        .then(function () { $('briefNeed').value = ''; toast('Brief handed over, in its fixed form.'); load(); }).catch(fail);
    });
    $('fromContact').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var a = $('contactAddress').value.trim(); if (a) connectAddress(a);
    });
    /* A Live page (kind `html`, `rouh/link/pagein.py`) starts blank or from HTML pasted here; its
       title may be left empty, and is then the pasted page's own, or "A new page". */
    function pasting() { var p = document.querySelector('input[name="lv-pageFrom"]:checked'); return !!p && p.value === 'paste'; }
    function showPageFrom() {
      var lp = $('spaceKind').value === 'html';
      $('pageFrom').hidden = !lp;
      $('pageHtml').hidden = !(lp && pasting());
      $('spaceTitle').placeholder = lp ? 'Start a live page: what is it about? (or leave it to the page)' : 'Start a live space: what is it about?';
    }
    $('spaceKind').addEventListener('change', showPageFrom);
    Array.prototype.forEach.call(document.querySelectorAll('input[name="lv-pageFrom"]'), function (r) {
      r.addEventListener('change', function () { showPageFrom(); if (pasting()) $('pageHtml').focus(); });
    });
    $('newSpace').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var t = $('spaceTitle').value.trim();
      var kind = $('spaceKind').value;
      var body = { title: t, kind: kind, silo: $('spaceSide').value };
      if (kind === 'html') {
        if (pasting()) {
          body.html = $('pageHtml').value;
          if (!body.html.trim()) { toast('Paste the page’s HTML first, or pick Blank page.'); $('pageHtml').focus(); return; }
        }
      } else if (!t) { toast('Say what it is about first.'); $('spaceTitle').focus(); return; }
      $('start').disabled = true;
      try { localStorage.setItem('lv-start', JSON.stringify({ kind: kind, silo: body.silo })); } catch (e) { /* not kept: fine */ }
      API.post('/api/link/spaces', body).then(function (got) { $('spaceTitle').value = ''; go(got.url); })
        .catch(fail).then(function () { $('start').disabled = false; });
    });
    ['strangers', 'openNet', 'findable'].forEach(function (id) {
      $(id).addEventListener('change', function () {
        var body = {}; body[{ strangers: 'strangers', openNet: 'open_network', findable: 'findable_by_email' }[id]] = $(id).checked;
        API.post('/api/link/settings', body).then(function () { load(); }).catch(function (e) { fail(e); load(); });
      });
    });
    $('logClose').addEventListener('click', closeLog);
    $('scrim').addEventListener('click', closeLog);
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape' && L.open && logOpen() && !(document.activeElement === $('newFor') && !$('forDrop').hidden)) { ev.stopPropagation(); closeLog(); }
      if (ev.key === 'Tab' && L.open && logOpen()) {
        var box = !$('sheet').hidden ? $('sheet') : $('logDrawer');
        var f = Array.prototype.filter.call(box.querySelectorAll('button, input, select, textarea, a[href]'), function (x) { return !x.disabled && x.offsetParent !== null; });
        if (!f.length) return;
        if (ev.shiftKey && document.activeElement === f[0]) { ev.preventDefault(); f[f.length - 1].focus(); }
        else if (!ev.shiftKey && document.activeElement === f[f.length - 1]) { ev.preventDefault(); f[0].focus(); }
      }
    }, true);
  }

  window.RouhLive = {
    /* The layer is up: the hub, or `accept` a link brought by /link/accept?link=. */
    shown: function (accept) {
      wire();
      if ($('headActs')) $('headActs').hidden = false;
      if (accept) { L.accept = String(accept); draw.accepted = false; }
      var first = !L.open;
      L.open = true;
      load().then(function () { if (first || !CALS) loadCalendars(); });
      clearInterval(L.timer);
      L.timer = setInterval(function () { if (L.open && !document.hidden) load(true); }, 20000);
    },
    hidden: function () {
      L.open = false;
      if ($('headActs')) $('headActs').hidden = true;
      clearInterval(L.timer);
      if (logOpen()) closeLog();
    },
    /* Join a space this Rouh was asked into and open it (the notice's Join, app/runs.js). */
    join: function (sid) { return joinSpace(String(sid || '')); },
    /* Say no to a space this Rouh was asked into (the notice's Say no). */
    sayNo: function (sid) {
      return API.post('/api/link/spaces/' + encodeURIComponent(String(sid || '')) + '/act', { act: 'leave' })
        .then(function () { if (L.open) load(); });
    },
    /* Escape closes the log first, when it is open; the host asks before closing the layer. */
    closing: function () { if (logOpen()) { closeLog(); return false; } return true; }
  };
})();
