/* Live (task 189, Rouh Link; called Connections and a page of its own until 22 November 2026, when
   Petar asked: "can we rename Connections to Live ?! ... when I click it - it goes to a page without
   navigation etc. can we make it a page that fits in the same framework everything else does?").

   A layer on the canvas in Rouh's own frame (`liveOpen` in app/runs.js, at /live, and at /link for
   every link already sent). Live spaces come first, with Start a live space; then Connect and the
   Rouhs this one is connected to; then, less often, a link someone sent, a contact's Rouh,
   hand-offs, agreed meetings and who else may reach this Rouh. Ended spaces and cut connections
   wait behind Show ended and Show cut. A live space opens in the same layer: its own page,
   embedded (`/link/space/<id>?in=rouh`), under the layer's head with Back to Live.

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

  function load() {
    return API.get('/api/link').then(function (st) { S = st; draw(); }).catch(function (e) {
      $('lead').textContent = 'Your Rouh could not be asked just now.';
      $('leadMore').textContent = e && e.message ? e.message : '';
    });
  }

  function draw() {
    if (!S) return;
    if (!S.born) {
      $('lead').textContent = 'Your Rouh is not born yet, so it has no name to work with other Rouhs.';
      $('leadMore').textContent = 'Its birth gives it a name and a key: Anatomy, Your Rouh, Connect to rouh.land.';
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
    var lead = ', is in ' + plural(live.length, 'live space', 'live spaces') +
      ', connected to ' + plural(connected.length, 'Rouh', 'Rouhs') + ' and has ' + plural(sent, 'invite', 'invites') + ' waiting';
    if (waiting) lead += '; ' + waiting + ' need' + (waiting === 1 ? 's' : '') + ' you';
    // The Rouh's name kept on one line ("Dignified Cumulus ·y5q6").
    var leadEl = clear($('lead'));
    leadEl.appendChild(document.createTextNode('Your Rouh, '));
    leadEl.appendChild(el('span', { class: 'lv-keep', text: String(S.me.name).replace(/ ·/, '\u00a0·') }));
    leadEl.appendChild(document.createTextNode(lead + '.'));
    $('leadMore').textContent = S.me.address ? 'Other Rouhs reach it at ' + S.me.address.replace(/^https?:\/\//, '') + '.'
      : 'It has no address other Rouhs can reach yet: Anatomy, Your Rouh, Your Rouh’s URL.';
    if (host().meta) host().meta(waiting ? waiting + ' waiting' : '');
    drawNeeds(asks, invited);
    // One primary press a view: what waits first, else Start, which is the page's own.
    // The page's primary is in Needs you when something waits, else Make a connect link.
    L.waiting = waiting;
    $('start').className = 'ctl';
    drawSpaces();
    drawPeers();
    drawForm();
    drawInvites();
    fillSilo($('spaceSide'), $('spaceSide').value, '', true);
    drawOff();
    drawMeetCals();
    drawHandoffs();
    if (L.accept && !draw.accepted) {
      draw.accepted = true;
      $('bringLink').value = L.accept;
      var box = $('bringBox');
      if (box && box.scrollIntoView) box.scrollIntoView({ block: 'center' });
      $('bringLink').focus({ preventScroll: true });
    }
  }

  function levelWord(id) {
    var l = (S.levels || []).filter(function (x) { return x.id === id; })[0];
    return l ? l.word : String(id || '');
  }

  function levelSelect(p, onchange) {
    var sel = el('select', { 'aria-label': 'Trust level for ' + p.name });
    S.levels.forEach(function (l) { sel.appendChild(el('option', { value: l.id, text: l.word, selected: l.id === p.trust })); });
    sel.addEventListener('change', function () { onchange(sel.value); });
    return sel;
  }

  function peerAct(label, body, said) {
    return API.post('/api/link/peer/' + encodeURIComponent(label), body).then(function () { if (said) toast(said); return load(); }).catch(fail);
  }

  function drawNeeds(asks, invited) {
    var box = clear($('needs'));
    $('needsBox').hidden = !(asks.length || invited.length);
    var first = true;
    asks.forEach(function (p) {
      var level = p.trust || 'known';
      var said = el('p', { class: 'lv-says', text: levelSays(level) });
      var silo = el('select', { 'aria-label': 'Silo for ' + p.name });
      fillSilo(silo, p.silo || 'personal', level, false);
      box.appendChild(el('div', { class: 'lv-item' }, [
        el('span', { class: 'lv-av rouh', 'aria-hidden': 'true', text: initials(p.name) }),
        el('div', { class: 'lv-what' }, [el('span', { class: 'lv-name', text: p.name + (p.via === 'stranger' ? ', a Rouh you do not know,' : '') + ' asks to connect.' }),
          el('span', { class: 'lv-sub', text: p.address || 'reached by the mailbox' }),
          p.note ? el('span', { class: 'lv-sub', text: p.note }) : null]),
        el('div', { class: 'lv-acts' }, [
          levelSelect(p, function (v) { level = v; said.textContent = levelSays(v); fillSilo(silo, silo.value, v, false); }),
          silo,
          btn('Connect', first ? 'lv-go' : '', function () { peerAct(p.label, { act: 'yes', level: level, silo: silo.value }, 'Connected to ' + p.name + '.'); }),
          btn('No', 'lv-quiet', function () { peerAct(p.label, { act: 'cut' }, 'Said no.'); })
        ]),
        el('div', { class: 'lv-more-box' }, [said])
      ]));
      first = false;
    });
    invited.forEach(function (s) {
      var open = inRouh(el('a', { class: 'ctl' + (first ? ' lv-go' : ''), href: spaceHref(s.space_id), text: 'Open' }));
      box.appendChild(el('div', { class: 'lv-item' }, [
        el('span', { class: 'lv-av rouh', 'aria-hidden': 'true', text: initials(holderName(s.holder)) }),
        el('div', { class: 'lv-what' }, [el('span', { class: 'lv-name', text: 'You are asked into ' + (/^live /i.test(s.kind_word) ? 'a ' : 'a live ') + s.kind_word.toLowerCase() + ': “' + s.title + '”.' }),
          el('span', { class: 'lv-sub', text: 'Held by ' + holderName(s.holder) + '’s Rouh' })]),
        el('div', { class: 'lv-acts' }, [open])
      ]));
      first = false;
    });
  }

  function holderName(label) {
    var p = (S.peers || []).filter(function (x) { return x.label === label; })[0];
    return p ? p.name.split(' ·')[0] : label;
  }

  function spaceRow(s) {
    var old = s.state === 'ended';
    return el('div', { class: 'lv-item' + (old ? ' lv-old' : '') }, [
      el('span', { class: 'lv-av', 'aria-hidden': 'true', text: (s.kind_word || '?')[0] }),
      el('div', { class: 'lv-what' }, [inRouh(el('a', { class: 'lv-name', href: spaceHref(s.space_id), text: s.title || 'Untitled' })),
        el('span', { class: 'lv-sub' }, [el('span', { class: 'lv-state ' + (old ? 'off' : 'on'), text: old ? 'Ended' : 'Live' }),
          ' · ' + s.kind_word + ', ' + (s.mine ? 'held by your Rouh' : 'held by ' + holderName(s.holder) + '’s Rouh') + ', ',
          el('span', { class: 'lv-keep', text: plural(s.members.length, 'Rouh', 'Rouhs') + ' in it' })])])
    ]);
  }

  function drawSpaces() {
    var box = clear($('spaces'));
    var live = S.spaces.filter(function (s) { return s.state === 'live'; });
    var ended = S.spaces.filter(function (s) { return s.state === 'ended'; });
    if (!live.length) {
      box.appendChild(el('p', { class: 'lv-note', text: ended.length
        ? 'No live space open now. Start one above, then ask a connected Rouh in.'
        : 'No live space yet. Start one above, then ask a connected Rouh in.' }));
    }
    live.forEach(function (s) { box.appendChild(spaceRow(s)); });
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
    if (p.state === 'connected') {
      var said = el('p', { class: 'lv-says', hidden: true });
      acts.appendChild(levelSelect(p, function (v) {
        said.hidden = false; said.textContent = levelSays(v);
        var body = { act: 'trust', level: v };
        API.post('/api/link/peer/' + encodeURIComponent(p.label), body).then(function () {
          // A level that never reaches the connection's silo moves it to one it does.
          if (p.silo && !reaches(v, p.silo)) {
            var to = silos().filter(function (x) { return reaches(v, x.key); })[0];
            return API.post('/api/link/peer/' + encodeURIComponent(p.label), { act: 'silo', silo: to ? to.key : '' })
              .then(function () { toast(p.name + ' is ' + levelWord(v) + ' now, in your ' + (to ? to.name : 'no') + ' silo: ' + levelWord(v) + ' never reaches ' + siloName(p.silo) + '.'); });
          }
          toast(p.name + ' is ' + levelWord(v) + ' now.');
        }).then(load, fail);
      }));
      var side = el('select', { 'aria-label': 'Silo for ' + p.name });
      fillSilo(side, p.silo || '', p.trust, !p.silo);
      side.addEventListener('change', function () { peerAct(p.label, { act: 'silo', silo: side.value }, p.name + ' is in your ' + siloName(side.value) + ' silo now.'); });
      acts.appendChild(side);
      acts.appendChild(btn('Cut', 'lv-cut', function () { peerAct(p.label, { act: 'cut' }, 'Cut. It can no longer reach your Rouh.'); }));
    }
    if (p.state === 'noted') acts.appendChild(btn('Connect', '', function () { connectAddress(p.address); }));
    if (p.state === 'blocked') acts.appendChild(btn('Unblock', '', function () { peerAct(p.label, { act: 'unblock' }, 'Unblocked.'); }));
    else acts.appendChild(btn('Block', 'lv-quiet lv-cut', function () { peerAct(p.label, { act: 'block' }, 'Blocked.'); }));
    acts.appendChild(btn('The log', 'lv-quiet', function () { openLog(p); }));
    var row = el('div', { class: 'lv-item' + (OLD_PEER[p.state] ? ' lv-old' : '') });
    if (p.state === 'connected' && p.trust === 'delegate') acts.appendChild(btn('Write a grant', 'lv-quiet', function () { grantForm(p, row); }));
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
        (on ? ', ' + p.trust_word + ', ' + (p.silo ? siloName(p.silo) + ' silo' : 'no silo') : '') + (p.since ? ', since ' + when(p.since) : '')])]));
    row.appendChild(acts);
    if (p.state === 'connected') row.appendChild(el('div', { class: 'lv-more-box' }, [said]));
    if (theirs.length) row.appendChild(grantsBox);
    box.appendChild(row);
  }

  function drawPeers() {
    var box = clear($('peers'));
    var current = S.peers.filter(function (p) { return p.state !== 'asked' && !OLD_PEER[p.state]; });
    var old = S.peers.filter(function (p) { return OLD_PEER[p.state]; });
    if (!current.length) {
      box.appendChild(el('div', { class: 'lv-empty' }, [el('strong', { text: old.length ? 'No Rouh connected now' : 'No Rouh connected yet' }),
        el('p', { text: 'Make a connect link above and send it to someone with a Rouh, or bring a link they sent you.' })]));
    }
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
  function copy(text) {
    (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(function () { toast('Copied.'); }, function () { toast('Select the link and copy it.'); });
  }
  function inviteRow(i) {
    var st = STATE_WORD[i.state] || ['off', i.state], live = i.state === 'waiting', ask = i.kind === 'ask';
    var who = i.for_label ? (i.for_name || i.for_label) : 'Anyone with the link';
    var how = (ask ? 'You asked to connect, ' : 'Link you made, ') + day(i.created_at);
    var facts = levelWord(i.trust) + ' · ' + (i.silo ? siloName(i.silo) + ' silo' : 'no silo') + ' · ' +
      (ask ? 'until they answer' : i.expires_at ? 'good until ' + day(i.expires_at) : 'no expiry');
    var row = el('div', { class: 'lv-item' + (live ? '' : ' lv-old') + (L.fresh === i.id ? ' lv-fresh' : ''), 'data-invite': String(i.id) });
    row.appendChild(el('span', { class: 'lv-av rouh', 'aria-hidden': 'true', text: i.for_label ? initials(who) : '∞' }));
    row.appendChild(el('div', { class: 'lv-what' }, [el('span', { class: 'lv-name', text: who }), el('span', { class: 'lv-sub', text: how }),
      el('span', { class: 'lv-sub' }, [el('span', { class: 'lv-state ' + st[0], text: st[1] }), ' · ' + facts]),
      live && i.failed_at ? el('span', { class: 'lv-sub', text: 'Tried on ' + day(i.failed_at) + ' and it did not work (' + String(i.failed_why || '').replace(/\.$/, '') + '). It still works: a failed try never uses it up.' }) : null]));
    if (!live) return row;
    var acts = el('div', { class: 'lv-acts' }), more = el('div', { class: 'lv-more-box' });
    if (!ask && i.link) {
      acts.appendChild(btn('Copy link', '', function () { copy(i.link); }));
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
      el('p', { text: 'Make one with Invite a Rouh: it shows up here, with its link and QR code, until its Rouh connects.' })]));
    live.forEach(function (i) { box.appendChild(inviteRow(i)); });
    var t = $('sentToggle');
    t.hidden = !ended.length;
    t.textContent = (L.showSent ? 'Hide ended' : 'Show ended') + ' (' + ended.length + ')';
    t.setAttribute('aria-expanded', L.showSent ? 'true' : 'false');
    old.hidden = !(L.showSent && ended.length);
    if (L.showSent) ended.forEach(function (i) { old.appendChild(inviteRow(i)); });
  }

  // Silos: the person's own (Settings, Silos). A connection, a link and a space are in one; a level
  // that never reaches a silo cannot be put in it (`trust.most_role`).
  function silos() { return (S && S.silos && S.silos.length) ? S.silos : [{ key: 'work', name: 'Work' }, { key: 'personal', name: 'Personal' }]; }
  function siloName(k) { var x = silos().filter(function (s) { return s.key === k; })[0]; return x ? x.name : (k ? k : 'no'); }
  function reaches(level, key) { return !((level === 'family' && key === 'work') || (level === 'colleague' && key === 'personal')); }
  function fillSilo(sel, chosen, level, none) {
    if (!sel || document.activeElement === sel) return sel ? sel.value : '';
    clear(sel);
    if (none) sel.appendChild(el('option', { value: '', text: 'No silo' }));
    silos().forEach(function (x) {
      var ok = reaches(level, x.key);
      var o = el('option', { value: x.key, text: x.name + (ok ? '' : ' (not for ' + levelWord(level) + ')') });
      o.disabled = !ok; sel.appendChild(o);
    });
    if (chosen && !silos().some(function (x) { return x.key === chosen; }) && !none) chosen = '';
    if (!none && (!chosen || !reaches(level, chosen))) {
      var first = silos().filter(function (x) { return reaches(level, x.key) && x.key === 'personal'; })[0] || silos().filter(function (x) { return reaches(level, x.key); })[0];
      chosen = first ? first.key : '';
    }
    sel.value = chosen;
    return chosen;
  }
  function levelSays(id) {
    var l = (S.levels || []).filter(function (x) { return x.id === id; })[0];
    return l ? l.word + ': ' + l.says + ' ' + (l.reaches || '') + '.' : '';
  }

  // Invite a Rouh: one box that finds exactly one Rouh (an email, a name, an address), or nothing.
  var F = { picked: null, asked: '', timer: 0 };
  function lengthChosen() { var r = document.querySelector('input[name="lv-length"]:checked'); return r ? r.value : '1m'; }
  function drawForm() {
    var level = $('newTrust').value, was = $('newSide').value;
    var silo = fillSilo($('newSide'), was || 'personal', level, false);
    $('trustSays').textContent = levelSays(level);
    $('siloSays').textContent = 'Its Rouh only ever sees live spaces in your ' + siloName(silo) + ' silo.' +
      (was && was !== silo ? ' Moved from ' + siloName(was) + ': ' + levelWord(level) + ' never reaches it.' : '');
    Array.prototype.forEach.call(document.querySelectorAll('#lv-levels tbody tr'), function (tr) { tr.className = tr.getAttribute('data-id') === level ? 'on' : ''; });
    var len = lengthChosen(), p = F.picked;
    $('until').hidden = len !== 'date';
    var ask = !!(p && !p.connected);
    $('length').closest('fieldset').hidden = ask;
    $('lengthSays').textContent = len === 'never' ? 'No expiry. It still works once: the first Rouh to use it connects, then it stops.'
      : len === 'date' ? 'Works once, until the end of the day you pick.'
      : 'Works once, within ' + { '1m': '1 month', '3m': '3 months', '6m': '6 months', '1y': '1 year' }[len] + '.';
    var make = $('makeLink');
    make.textContent = p && p.connected ? shortName(p.name) + ' is connected already' : ask ? 'Ask ' + shortName(p.name) + ' to connect' : 'Make a connect link';
    make.disabled = !!(p && p.connected);
    $('makeFor').hidden = !ask;
    var old = p && (S.invites || []).filter(function (i) { return i.state === 'waiting' && i.for_label === p.label; })[0];
    $('forSaid').textContent = !p ? 'An email, a Rouh’s name such as amber-fern, or its address. Leave it empty for a link anyone can use once.'
      : p.connected ? 'Change its level or silo under Your connections.'
      : 'Its person says yes on their own Live page; it lasts until they answer.' + (old ? ' This replaces the invite you sent it on ' + day(old.created_at) + '.' : '');
    // One primary press a view: the form's, unless something waits on the person.
    make.className = 'ctl' + (make.disabled || L.waiting ? '' : ' lv-go');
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
    F.picked = m;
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
    F.picked = null; $('forPicked').hidden = true; clear($('forPicked'));
    $('newFor').hidden = false; $('newFor').value = '';
    drawForm();
    if (focus) $('newFor').focus();
  }
  function drawLevels() {
    var box = clear($('levels'));
    var tb = el('tbody');
    (S.levels || []).forEach(function (l) {
      var tr = el('tr', { 'data-id': l.id }, [el('th', { scope: 'row', text: l.word }), el('td', { text: l.says }), el('td', { text: l.reaches || '' })]);
      tb.appendChild(tr);
    });
    box.appendChild(el('table', {}, [el('caption', { class: 'lv-sr', text: 'The five trust levels side by side' }),
      el('thead', {}, [el('tr', {}, [el('th', { scope: 'col', text: 'Level' }), el('th', { scope: 'col', text: 'What its Rouh may do' }), el('th', { scope: 'col', text: 'Silos' })])]), tb]));
    drawForm();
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
    $('meetCalSaid').textContent = !CALS.connected ? 'Connect Google in Anatomy to choose where agreed meetings go.'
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
    var sel = clear($('briefTo'));
    (S.peers || []).filter(function (p) { return p.state === 'connected'; }).forEach(function (p) { sel.appendChild(el('option', { value: p.label, text: p.name })); });
    $('briefForm').hidden = !sel.options.length;
    $('briefNone').hidden = !!sel.options.length;
  }

  function makeLink(onlyFor) {
    var p = F.picked, level = $('newTrust').value, silo = $('newSide').value;
    var done = function (id, words) {
      // Only Who is cleared: the next person is often invited the same way.
      unpick(false); L.fresh = id; L.qr = typeof id === 'number' ? id : L.qr; toast(words);
      load().then(function () { var r = document.querySelector('[data-invite="' + id + '"]'); if (r && r.scrollIntoView && window.innerWidth < 760) r.scrollIntoView({ block: 'nearest' }); });
      $('newFor').focus({ preventScroll: true });
    };
    $('makeLink').disabled = true;
    var after = function () { $('makeLink').disabled = false; drawForm(); };
    if (p && !p.connected && !onlyFor) {
      API.post('/api/link/connect', { address: p.address, trust: level, silo: silo }).then(function (got) {
        done('ask:' + got.label, got.state === 'connected' ? 'Connected to ' + got.name + '.' : 'Asked ' + shortName(got.name) + ' to connect. It is in Invites sent until its person answers.');
      }).catch(fail).then(after);
      return;
    }
    var len = lengthChosen(), body = { trust: level, silo: silo };
    if (len === 'never') body.never = true;
    else if (len === 'date') {
      var v = $('until').value;
      if (!v) { toast('Pick the date it stops working first.'); $('until').focus(); after(); return; }
      body.until = new Date(v + 'T23:59:59').getTime() / 1000;
    } else body.length = len;
    if (p) { body.for_label = p.label; body.for_name = p.name; }
    API.post('/api/link/invite', body).then(function (got) {
      done(got.id, 'Link made. It is in Invites sent, with its QR code.');
    }).catch(fail).then(after);
  }

  function connectAddress(address) {
    API.post('/api/link/connect', { address: address, trust: 'known', silo: 'personal' }).then(function (p) {
      toast(p.state === 'connected' ? 'Connected to ' + p.name + '.' : 'Asked ' + p.name + '; waiting for its person.'); load();
    }).catch(fail);
  }

  function openLog(p) {
    $('logTitle').textContent = 'The log with ' + p.name;
    $('logDrawer').hidden = false; $('scrim').hidden = false;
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
  function logOpen() { return $('logDrawer') && !$('logDrawer').hidden; }
  function closeLog() { $('logDrawer').hidden = true; $('scrim').hidden = true; }

  function wire() {
    if (L.wired || !$('content')) return;
    L.wired = true;
    $('makeLink').addEventListener('click', function () { makeLink(false); });
    $('makeFor').addEventListener('click', function () { makeLink(true); });
    $('newTrust').addEventListener('change', drawForm);
    $('newSide').addEventListener('change', drawForm);
    Array.prototype.forEach.call(document.querySelectorAll('input[name="lv-length"]'), function (r) {
      r.addEventListener('change', function () { drawForm(); if (r.value === 'date') $('until').focus(); });
    });
    var d = new Date(); $('until').min = d.toISOString().slice(0, 10);
    d.setFullYear(d.getFullYear() + 5); $('until').max = d.toISOString().slice(0, 10);
    finder($('newFor'), $('forDrop'), pick);
    $('compare').addEventListener('click', function () {
      var box = $('levels'), open = box.hidden;
      if (open) drawLevels();
      box.hidden = !open;
      this.setAttribute('aria-expanded', open ? 'true' : 'false');
      this.textContent = open ? 'Hide the comparison' : 'Compare the five levels';
    });
    $('sentToggle').addEventListener('click', function () { L.showSent = !L.showSent; drawInvites(); });
    $('endedToggle').addEventListener('click', function () { L.showEnded = !L.showEnded; drawSpaces(); });
    $('cutToggle').addEventListener('click', function () { L.showCut = !L.showCut; drawPeers(); });
    $('bring').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var link = $('bringLink').value.trim(); if (!link) return;
      $('bringGo').disabled = true;
      API.post('/api/link/accept', { link: link, trust: $('bringTrust').value }).then(function (p) {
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
      $('spaceTitle').placeholder = lp ? 'What it is about (or leave it to the page)' : 'What it is about';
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
      if (ev.key === 'Escape' && L.open && logOpen()) { ev.stopPropagation(); closeLog(); }
    }, true);
  }

  window.RouhLive = {
    /* The layer is up: the hub, or `accept` a link brought by /link/accept?link=. */
    shown: function (accept) {
      wire();
      if (accept) { L.accept = String(accept); draw.accepted = false; }
      var first = !L.open;
      L.open = true;
      load().then(function () { if (first || !CALS) loadCalendars(); });
      clearInterval(L.timer);
      L.timer = setInterval(function () { if (L.open && !document.hidden) load(); }, 20000);
    },
    hidden: function () {
      L.open = false;
      clearInterval(L.timer);
      if (logOpen()) closeLog();
    },
    /* Escape closes the log first, when it is open; the host asks before closing the layer. */
    closing: function () { if (logOpen()) { closeLog(); return false; } return true; }
  };
})();
