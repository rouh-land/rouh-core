/* Music (`rouh/spotify.py`, `rouh/web/music.py`): a remote for the owner's Spotify, at /music.

   Spotify plays the sound; this page tells it what to play and where, through Rouh, which asks
   Spotify's Web API with the owner's own sign-in. The home speaker is "Rouh", the open-source
   Spotify Connect receiver on the Raspberry Pi behind the projector (`deploy/spotify-receiver/`).

   It draws everything under the layer's heading in `#musicBody`: the now-playing strip first
   (the cover, title, artist, progress, transport, volume, Liked Songs, Add to playlist and the
   speaker), then one of four parts at a time: Search, Up next, Playlists, Speakers. While
   Spotify is not connected it draws the three steps that connect it instead.

   It reads `GET /api/music` every few seconds while it is on screen and the tab is visible, and
   never otherwise; the progress moves between reads on the page's own clock. Every press is one
   `POST /api/music` and the strip is read again at once. Styles are all in musicpage.css (`msc-`). */
(function () {
  'use strict';

  var EVERY = 4000;
  var TABS = [['search', 'Search'], ['queue', 'Up next'], ['playlists', 'Playlists'], ['speakers', 'Speakers']];
  var S = { shown: false, timer: 0, tick: 0, data: null, readAt: 0, tab: 'search', q: '', found: null,
    lists: null, list: null, queue: null, menu: false, menuNew: false, connectHtml: '', busy: false, toast: null, seeking: false, volAt: 0 };

  var ICONS = {
    play: '<path class="f" d="M8 5.5v13l11-6.5z"/>',
    pause: '<path class="f" d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/>',
    next: '<path class="f" d="M6 6l8.5 6L6 18z"/><path d="M17.5 6v12"/>',
    prev: '<path class="f" d="M18 6l-8.5 6L18 18z"/><path d="M6.5 6v12"/>',
    shuffle: '<path d="M4 7h3.5c3 0 4.5 10 8 10H20M4 17h3.5c1.4 0 2.4-2 3.3-4.2M13.2 9.2C14 8 14.8 7 16 7h4"/><path d="M17.5 4.5 20 7l-2.5 2.5M17.5 14.5 20 17l-2.5 2.5"/>',
    repeat: '<path d="M5 11V9a2 2 0 0 1 2-2h11"/><path d="M15.5 4.5 18 7l-2.5 2.5M19 13v2a2 2 0 0 1-2 2H6"/><path d="M8.5 19.5 6 17l2.5-2.5"/>',
    heart: '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>',
    heartOn: '<path class="f" d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    queue: '<path d="M4 6h11M4 11h11M4 16h7"/><path d="M17 14v6M14 17h6"/>',
    note: '<path d="M9 18V6l10-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/>',
    speaker: '<rect x="6" y="3" width="12" height="18" rx="2.5"/><circle cx="12" cy="14" r="3"/><path d="M12 7h.01"/>',
    phone: '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 18h2"/>',
    computer: '<rect x="3" y="5" width="18" height="12" rx="1.5"/><path d="M8 20h8"/>',
    tv: '<rect x="3" y="5" width="18" height="12" rx="1.5"/><path d="M9 20h6M12 17v3"/>',
    volume: '<path d="M4 10v4h3.5L12 18V6L7.5 10z"/><path d="M15.5 9.5a3.5 3.5 0 0 1 0 5M18 7a7 7 0 0 1 0 10"/>',
    bars: '<path d="M6 18V10M10 18V6M14 18v-5M18 18V8"/>',
    warn: '<path d="M12 4 2.5 20h19z"/><path d="M12 10v4.5M12 17.2h.01"/>',
    search: '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',
    list: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
    remove: '<path d="M6 6l12 12M18 6 6 18"/>',
    back: '<path d="M15 5l-7 7 7 7"/>',
    person: '<circle cx="12" cy="8" r="3.5"/><path d="M5 20a7 7 0 0 1 14 0"/>',
    copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>'
  };

  function icon(name, label) {
    var body = (ICONS[name] || '').replace(/class="f"/g, 'fill="currentColor" stroke="none"');
    return '<svg class="msc-ico" viewBox="0 0 24 24" ' + (label ? 'role="img" aria-label="' + esc(label) + '"' : 'aria-hidden="true"') +
      '>' + body + '</svg>';
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function $(id) { return document.getElementById(id); }
  function body() { return $('musicBody'); }

  function clock(ms) {
    ms = Math.max(0, Math.round((ms || 0) / 1000));
    var m = Math.floor(ms / 60), s = ms % 60;
    if (m >= 60) return Math.floor(m / 60) + ':' + String(m % 60).padStart(2, '0') + ':' + String(s).padStart(2, '0');
    return m + ':' + String(s).padStart(2, '0');
  }

  function call(method, path, payload) {
    var opts = { method: method, credentials: 'same-origin', headers: { 'Accept': 'application/json' } };
    if (payload !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(payload);
    }
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) {
          var e = new Error(j.error || j.said || ('Spotify did not answer (' + r.status + ').'));
          /** @type {any} */ (e).data = j;
          throw e;
        }
        return j;
      });
    });
  }

  // ---------------------------------------------------------------- reading

  function read() {
    if (!S.shown) return Promise.resolve();
    return call('GET', '/api/music').then(function (d) {
      if (!S.data && d.connected && !(d.player && d.player.item)) S.tab = 'speakers';
      S.data = d;
      S.readAt = Date.now();
      draw();
    }).catch(function (e) {
      S.data = S.data || { connected: false, problem: e.message };
      if (S.data.connected) S.data.problem = e.message;
      draw();
    });
  }

  function schedule() {
    clearTimeout(S.timer);
    if (!S.shown) return;
    S.timer = setTimeout(function () {
      if (document.visibilityState === 'visible') read().then(schedule); else schedule();
    }, EVERY);
  }

  function player() { return S.data && S.data.player; }

  function progressNow() {
    var p = player();
    if (!p || !p.item) return 0;
    var ms = p.progress_ms || 0;
    if (p.playing && !S.seeking) ms += Date.now() - S.readAt;
    return Math.min(ms, p.item.duration_ms || ms);
  }

  // ---------------------------------------------------------------- presses

  function press(payload, after) {
    return call('POST', '/api/music', payload).then(function (j) {
      if (j && j.said) toast(j.said, j.undo || null);
      if (after) after(j);
      return read();
    }).catch(function (e) {
      toast(e.message);
      return read();
    });
  }

  function toast(text, undo) {
    S.toast = { text: text, undo: undo, at: Date.now() };
    drawToast();
    setTimeout(function () {
      if (S.toast && Date.now() - S.toast.at >= 5800) { S.toast = null; drawToast(); }
    }, 6000);
  }

  function drawToast() {
    var host = $('muToast');
    if (!host) return;
    if (!S.toast) { host.hidden = true; host.innerHTML = ''; return; }
    host.hidden = false;
    host.innerHTML = '<span>' + esc(S.toast.text) + '</span>' +
      (S.toast.undo ? '<button class="msc-btn" type="button" data-act="undo">Undo</button>' : '');
  }

  // ---------------------------------------------------------------- drawing

  function draw() {
    var host = body();
    if (!host) return;
    var d = S.data;
    if (!d) { host.innerHTML = '<p class="msc-line">Reading Spotify...</p>'; return; }
    var keep = document.activeElement && host.contains(document.activeElement) ? document.activeElement.id : '';
    if (!d.connected) {
      // Drawn again only when what it says changes, so a Client ID being typed is never wiped by a read.
      var connectHtml = '<div class="msc-page">' + connectView(d) + '</div>' + toastHost();
      if (connectHtml !== S.connectHtml || !host.querySelector('.msc-connect')) host.innerHTML = connectHtml;
      S.connectHtml = connectHtml;
    } else {
      S.connectHtml = '';
      // The parts below the strip are drawn only when they change, so typing is never interrupted.
      var page = host.querySelector('.msc-page.on');
      if (!page) {
        host.innerHTML = '<div class="msc-page on"><section id="muNow" aria-label="Now playing"></section>' +
          '<div id="muProblem"></div><div class="msc-tabs" role="tablist" aria-label="Music">' + tabs() + '</div>' +
          '<section id="muPanel" class="msc-panel" role="tabpanel"></section>' + accountLine(d) + '</div>' + toastHost();
        drawPanel();
      }
      $('muNow').innerHTML = nowView(d);
      $('muProblem').innerHTML = problemLine(d);
      var tabsEl = host.querySelector('.msc-tabs');
      if (tabsEl) tabsEl.innerHTML = tabs();
      if (S.tab === 'speakers') drawPanel();
    }
    drawToast();
    if (keep && $(keep)) $(keep).focus({ preventScroll: true });
  }

  function toastHost() { return '<div id="muToast" class="msc-toast" role="status" aria-live="polite" hidden></div>'; }

  function problemLine(d) {
    var lines = [];
    if (d.problem) lines.push(say(d.problem, true));
    if (d.account && d.account.product && d.account.product !== 'premium') {
      lines.push(say('This Spotify account is not Premium, so Spotify will not let Rouh play or pause. Search and playlists still work.', true));
    }
    if (d.reconnect) {
      lines.push('<p class="msc-say">' + icon('warn') + '<span>The home speaker "' + esc(d.home || 'Rouh') + '" needs one more permission ' +
        'from Spotify. Press Connect again and Agree once.</span><a class="msc-btn small" href="/auth/spotify/start">Connect again</a></p>');
    }
    if (d.home && !d.home_found) {
      lines.push(say('The home speaker "' + d.home + '" is not on right now. It is the projector\'s wall: it shows up in Spotify while ' +
        'the projector\'s Raspberry Pi is on and showing Rouh.'));
    }
    return lines.join('');
  }

  function say(text, bad) {
    return '<p class="msc-say' + (bad ? ' bad' : '') + '">' + icon('warn') + '<span>' + esc(text) + '</span></p>';
  }

  function deviceIcon(type) {
    type = String(type || '').toLowerCase();
    if (type === 'smartphone' || type === 'tablet') return 'phone';
    if (type === 'computer') return 'computer';
    if (type === 'tv' || type === 'castvideo' || type === 'stb') return 'tv';
    return 'speaker';
  }

  function cover(url, alt) {
    if (!url) return icon('note');
    return '<img src="' + esc(url) + '" alt="' + esc(alt || '') + '" loading="lazy" decoding="async"' + '>';
  }

  function nowView(d) {
    var p = d.player, item = p && p.item;
    var dev = p && p.device;
    var head;
    if (!item) head = 'Nothing is playing';
    else head = (p.playing ? 'Playing on ' : 'Paused on ') + (dev ? dev.name : 'Spotify');
    var dur = item ? item.duration_ms || 0 : 0;
    var at = progressNow();
    var pct = dur ? Math.min(100, at / dur * 100) : 0;
    var canVol = !!(dev && dev.can_volume);
    var vol = dev && dev.volume != null ? dev.volume : 0;
    var repeat = p ? p.repeat : 'off';
    var saved = !!d.saved;
    var speakerName = dev ? dev.name : 'Pick a speaker';
    var free = !!(d.account && d.account.product && d.account.product !== 'premium');
    return '<div class="msc-now">' +
      '<div class="msc-cover">' + (item && item.cover ? cover(item.cover, 'Cover of ' + item.album) : icon('note')) + '</div>' +
      '<div class="msc-info">' +
        '<p class="msc-head">' + (p && p.playing && item ? '<span class="msc-mark">' + icon('bars') + '</span>' : '') + esc(head) + '</p>' +
        (item ? '<h4 class="msc-title">' + esc(item.name) + '</h4>' +
          '<p class="msc-artist">' + esc(item.artists) + '</p>' +
          (item.album ? '<p class="msc-album">' + esc(item.album) + '</p>' : '')
        : '<h4 class="msc-title">Pick something to play</h4><p class="msc-album">Search below, start a playlist, or say it to Rouh.</p>') +
      '</div>' +
      '<div class="msc-progress">' +
        '<span id="muAt">' + clock(at) + '</span>' +
        '<div id="muBar" class="msc-bar" role="slider" tabindex="' + (item ? '0' : '-1') + '" aria-label="Position in the song" aria-valuemin="0" aria-valuemax="' +
          Math.round(dur / 1000) + '" aria-valuenow="' + Math.round(at / 1000) + '" aria-valuetext="' + clock(at) + ' of ' + clock(dur) + '"' +
          (item ? '' : ' aria-disabled="true"') + '><span style="width:' + pct.toFixed(2) + '%"></span></div>' +
        '<span>' + clock(dur) + '</span>' +
      '</div>' +
      '<div class="msc-controls">' +
        '<div class="msc-transport">' +
          '<button class="msc-btn icon quiet' + (p && p.shuffle && !free ? ' on' : '') + '" type="button" data-act="shuffle" aria-pressed="' + (p && p.shuffle ? 'true' : 'false') + '" title="Shuffle"' + (p && !free ? '' : ' disabled') + '>' + icon('shuffle', 'Shuffle') + '</button>' +
          '<button class="msc-btn icon quiet" type="button" data-act="previous" title="Previous"' + (item && !free ? '' : ' disabled') + '>' + icon('prev', 'Previous') + '</button>' +
          '<button class="msc-btn primary play" type="button" data-act="' + (p && p.playing ? 'pause' : 'play') + '" title="' + (p && p.playing ? 'Pause' : 'Play') + '"' + (item && !free ? '' : ' disabled') + '>' +
            icon(p && p.playing ? 'pause' : 'play', p && p.playing ? 'Pause' : 'Play') + '</button>' +
          '<button class="msc-btn icon quiet" type="button" data-act="next" title="Next"' + (item && !free ? '' : ' disabled') + '>' + icon('next', 'Next') + '</button>' +
          '<button class="msc-btn icon quiet' + (repeat !== 'off' && !free ? ' on' : '') + '" type="button" data-act="repeat" title="Repeat: ' +
            (repeat === 'track' ? 'this song' : repeat === 'context' ? 'on' : 'off') + '" aria-label="Repeat: ' + (repeat === 'track' ? 'this song' : repeat === 'context' ? 'on' : 'off') + '"' + (p && !free ? '' : ' disabled') + '>' + icon('repeat') +
            (repeat === 'track' ? '<small aria-hidden="true">1</small>' : '') + '</button>' +
        '</div>' +
        '<div class="msc-extra">' +
          '<button class="msc-btn' + (saved ? ' on' : '') + '" type="button" data-act="save" aria-pressed="' + (saved ? 'true' : 'false') + '" title="' + (saved ? 'In Liked Songs: press to take it out' : 'Save to Liked Songs') + '"' + (item ? '' : ' disabled') + '>' +
            icon(saved ? 'heartOn' : 'heart') + '<span>' + (saved ? 'Liked' : 'Like') + '</span></button>' +
          '<div class="msc-pick"><button id="muAddBtn" class="msc-btn" type="button" data-act="menu" aria-haspopup="true" aria-expanded="' + (S.menu ? 'true' : 'false') + '"' + (item && item.kind !== 'episode' ? '' : ' disabled') + '>' +
            icon('plus') + '<span>Add to playlist</span></button>' + (S.menu ? menuView() : '') + '</div>' +
          '<button class="msc-speaker-btn" type="button" data-act="speakers" title="Speakers">' + icon(deviceIcon(dev && dev.type)) + '<b>' + esc(speakerName) + '</b></button>' +
        '</div>' +
        '<label class="msc-vol" title="' + (canVol ? 'Volume' : dev ? 'This speaker sets its own volume' : 'No speaker is playing') + '">' + icon('volume') +
          '<span class="msc-hide">Volume</span>' +
          '<input id="muVol" type="range" min="0" max="100" step="1" value="' + (canVol ? vol : 50) + '"' + (canVol && !free ? '' : ' disabled') + '>' +
          '<small>' + (canVol ? vol + '%' : (dev ? 'This speaker sets its own volume' : 'No speaker playing')) + '</small></label>' +
      '</div>' +
    '</div>';
  }

  function menuView() {
    var lists = (S.lists || []).filter(function (l) { return l.mine; });
    return '<div class="msc-menu" role="menu" aria-label="Add to playlist">' +
      (S.menuNew ? '<form id="muMenuNew"><label class="msc-hide" for="muMenuName">Name of the new playlist</label>' +
        '<input id="muMenuName" type="text" maxlength="100" autocomplete="off" placeholder="Name of the new playlist">' +
        '<button type="submit">Make</button></form>' :
        '<button class="msc-new" type="button" role="menuitem" data-act="newlist">New playlist with this song</button>') +
      (S.lists && lists.length ? '<p class="msc-menu-h">Playlists you can add to, ' + lists.length + '</p>' : '') +
      (S.lists === null ? '<button type="button" disabled>Reading your playlists...</button>' :
        lists.map(function (l) {
          return '<button type="button" role="menuitem" data-act="addto" data-id="' + esc(l.id) + '" data-name="' + esc(l.name) + '">' + esc(l.name) + '</button>';
        }).join('')) + '</div>';
  }

  function tabs() {
    return TABS.map(function (t) {
      var n = '';
      if (t[0] === 'speakers' && S.data && S.data.devices) n = ' <small>' + S.data.devices.length + '</small>';
      if (t[0] === 'playlists' && S.lists) n = ' <small>' + S.lists.length + '</small>';
      return '<button class="msc-tab" type="button" role="tab" id="muTab-' + t[0] + '" aria-selected="' + (S.tab === t[0] ? 'true' : 'false') +
        '" data-act="tab" data-tab="' + t[0] + '">' + t[1] + n + '</button>';
    }).join('');
  }

  function accountLine(d) {
    var a = d.account || {};
    return '<p class="msc-foot">' + icon('person') + '<span>Spotify account: <b>' + esc(a.name || 'connected') + '</b>' +
      (a.product ? ' (' + esc(a.product === 'premium' ? 'Premium' : a.product) + ')' : '') + '</span>' +
      '<button class="msc-btn small" type="button" data-act="disconnect">Disconnect</button></p>';
  }

  function drawPanel() {
    var el = $('muPanel');
    if (!el) return;
    el.setAttribute('aria-labelledby', 'muTab-' + S.tab);
    if (S.tab === 'search') el.innerHTML = searchView();
    else if (S.tab === 'queue') el.innerHTML = queueView();
    else if (S.tab === 'playlists') el.innerHTML = S.list ? listView() : listsView();
    else el.innerHTML = speakersView();
  }

  function trackRow(t, opts) {
    opts = opts || {};
    var acts = opts.now ? '<span class="msc-mark">' + icon('bars') + 'Playing</span>' :
      '<button class="msc-btn small" type="button" data-act="playuri" data-uri="' + esc(t.uri) + '"' +
      (opts.context ? ' data-context="' + esc(opts.context) + '"' : '') + ' aria-label="Play ' + esc(t.name) + '">' + icon('play') + '<span>Play</span></button>';
    if (opts.queue !== false && t.kind !== 'album' && t.kind !== 'artist' && t.kind !== 'playlist') {
      acts += '<button class="msc-btn small icon" type="button" data-act="enqueue" data-uri="' + esc(t.uri) + '" data-name="' + esc(t.name) +
        '" title="Add to queue" aria-label="Add ' + esc(t.name) + ' to the queue">' + icon('queue') + '</button>';
    }
    if (opts.remove) {
      acts += '<button class="msc-btn small icon" type="button" data-act="remove" data-uri="' + esc(t.uri) + '" data-name="' + esc(t.name) +
        '" title="Remove from this playlist" aria-label="Remove ' + esc(t.name) + ' from this playlist">' + icon('remove') + '</button>';
    }
    var lead = opts.number ? '<span class="msc-num">' + opts.number + '</span>' :
      '<span class="msc-thumb' + (t.kind === 'artist' ? ' round' : '') + '">' + cover(t.cover, '') + '</span>';
    return '<li class="msc-item' + (opts.now ? ' now' : '') + '">' + lead + '<span class="msc-what"><b>' + esc(t.name) + '</b><span>' +
      esc(t.line || t.artists || '') + '</span></span><span class="msc-acts">' + acts + '</span></li>';
  }

  function searchView() {
    var f = S.found;
    var out = '<form class="msc-field" id="muSearch" role="search"><label for="muQ">Find a song, album, artist or playlist</label>' +
      '<input id="muQ" type="search" autocomplete="off" placeholder="Search Spotify" value="' + esc(S.q) + '">' +
      '<button class="msc-btn" type="submit">' + icon('search') + '<span>Search</span></button></form>';
    if (f === 'busy') return out + '<p class="msc-line">Searching...</p>';
    if (!f) return out + '<p class="msc-line">Up to 10 of each kind come back: Spotify gives no more.</p>';
    var groups = [['tracks', 'Songs'], ['albums', 'Albums'], ['artists', 'Artists'], ['playlists', 'Playlists']];
    var any = false;
    groups.forEach(function (g) {
      var rows = f[g[0]] || [];
      if (!rows.length) return;
      any = true;
      out += '<h5 class="msc-sub">' + g[1] + '</h5><ul class="msc-list">' + rows.map(function (t) { return trackRow(t); }).join('') + '</ul>';
    });
    if (!any) out += '<p class="msc-line">Nothing on Spotify matches "' + esc(S.q) + '".</p>';
    return out;
  }

  function queueView() {
    var q = S.queue;
    if (q === null) return '<p class="msc-line">Reading what plays next...</p>';
    var out = '';
    if (q.now) out += '<h5 class="msc-sub">Playing</h5><ul class="msc-list">' + trackRow(q.now, { queue: false, now: true }) + '</ul>';
    if (q.next && q.next.length) {
      out += '<h5 class="msc-sub">Up next, ' + q.next.length + (q.next.length === 1 ? ' song' : ' songs') + '</h5><ol class="msc-list">' +
        q.next.map(function (t, i) { return trackRow(t, { number: i + 1, queue: false }); }).join('') + '</ol>';
    } else {
      out += '<p class="msc-line">Nothing is queued yet.</p>';
    }
    return out + '<p class="msc-field"><button class="msc-btn small" type="button" data-act="tab" data-tab="search">' + icon('search') +
      '<span>Find a song to add</span></button></p>';
  }

  function listsView() {
    var lists = S.lists;
    var make = '<form class="msc-field" id="muNewList"><label for="muListName">New playlist</label>' +
      '<input id="muListName" type="text" maxlength="100" autocomplete="off" placeholder="Name it">' +
      '<button class="msc-btn" type="submit">' + icon('plus') + '<span>Make it</span></button></form>';
    if (lists === null) return make + '<p class="msc-line">Reading your playlists...</p>';
    if (!lists.length) return make + '<p class="msc-line">You have no playlists yet. Make one above, or press Add to playlist while a song plays.</p>';
    return make + '<h5 class="msc-sub">Your playlists, ' + lists.length + '</h5><ul class="msc-list">' + lists.map(function (l) {
      return '<li class="msc-item"><span class="msc-thumb">' + cover(l.cover, '') + '</span><span class="msc-what"><b>' + esc(l.name) + '</b><span>' +
        (l.count != null ? l.count + (l.count === 1 ? ' song' : ' songs') : '') + (l.mine ? '' : (l.owner ? ', by ' + esc(l.owner) : '')) + '</span></span><span class="msc-acts">' +
        '<button class="msc-btn small" type="button" data-act="playuri" data-uri="' + esc(l.uri) + '" aria-label="Play ' + esc(l.name) + '">' + icon('play') + '<span>Play</span></button>' +
        '<button class="msc-btn small icon" type="button" data-act="openlist" data-id="' + esc(l.id) + '" title="Open" aria-label="Open ' + esc(l.name) + '">' + icon('list') + '</button>' +
        '</span></li>';
    }).join('') + '</ul>';
  }

  function listView() {
    var l = S.list;
    var out = '<div class="msc-field"><button class="msc-btn small" type="button" data-act="closelist">' + icon('back') + '<span>All playlists</span></button></div>';
    if (l === 'busy') return out + '<p class="msc-line">Reading the playlist...</p>';
    out += '<h5 class="msc-sub">' + esc(l.name) + ', ' + l.items.length + (l.items.length === 1 ? ' song' : ' songs') + '</h5>';
    if (l.note) out += '<p class="msc-line">' + esc(l.note) + '</p>';
    if (!l.items.length) return out + '<p class="msc-line">No songs in it yet. Press Add to playlist while a song plays.</p>';
    return out + '<ol class="msc-list">' + l.items.map(function (t, i) {
      return trackRow(t, { number: i + 1, context: l.uri, remove: l.mine });
    }).join('') + '</ol>';
  }

  function speakersView() {
    var d = S.data || {};
    var devs = d.devices || [];
    var out = '';
    if (!devs.length) {
      out += '<p class="msc-line">No speaker is on right now. Open Spotify on a phone or computer, or wake the home speaker "' + esc(d.home || 'Rouh') + '".</p>';
    } else {
      out += '<ul class="msc-list">' + devs.map(function (v) {
        var sub = v.home ? 'Home speaker, the Raspberry Pi behind the projector' : typeName(v.type);
        if (sub.toLowerCase() === String(v.name).toLowerCase()) sub = 'Spotify app';
        if (v.volume != null && v.can_volume) sub += ', volume ' + v.volume + '%';
        return '<li class="msc-item' + (v.active ? ' now' : '') + '"><span class="msc-thumb">' + icon(deviceIcon(v.type)) + '</span><span class="msc-what"><b>' +
          esc(v.name) + '</b><span>' + esc(sub) + '</span></span><span class="msc-acts">' +
          (v.active ? '<span class="msc-mark">' + icon('bars') + 'Playing</span>' :
            '<button class="msc-btn small" type="button" data-act="transfer" data-id="' + esc(v.id) + '" data-name="' + esc(v.name) + '">Play here</button>') +
          '</span></li>';
      }).join('') + '</ul>';
    }
    return out;
  }

  function typeName(t) {
    var map = { smartphone: 'Phone', computer: 'Computer', tablet: 'Tablet', speaker: 'Speaker', tv: 'TV', avr: 'Amplifier',
      stb: 'TV box', audiodongle: 'Speaker', gameconsole: 'Game console', castvideo: 'Cast', castaudio: 'Cast speaker', automobile: 'Car' };
    return map[String(t || '').toLowerCase()] || 'Speaker';
  }

  function connectView(d) {
    var s = d.setup || {};
    var out = '<div class="msc-connect"><h4>' + (d.lapsed ? 'Spotify needs connecting again' : 'Connect Spotify') + '</h4>';
    if (d.lapsed) {
      out += '<p class="msc-line">Spotify stopped renewing Rouh\'s sign-in. Press Connect again and agree on Spotify\'s page.</p>' +
        '<p class="msc-field"><a class="msc-btn primary" href="/auth/spotify/start">Connect again</a>' +
        '<button class="msc-btn" type="button" data-act="disconnect">Disconnect</button></p></div>';
      return out;
    }
    if (d.said) out += say(d.said, !!d.bad);
    if (d.problem) out += say(d.problem, true);
    out += '<p class="msc-line">Music plays your Spotify (Premium) on any of your speakers, the home speaker "Rouh" included. ' +
      'Spotify only lets an app it knows in, so the app is made once, on your own Spotify account.</p>' +
      '<ol class="msc-steps">' +
      '<li>On <a href="https://developer.spotify.com/dashboard" target="_blank" rel="noopener">developer.spotify.com/dashboard</a>, press <b>Create app</b>. Any name; tick <b>Web API</b>.</li>' +
      '<li>Paste this as its <b>Redirect URI</b> and press Add, then Save:' +
        '<div class="msc-copy"><code id="muRedirect">' + esc(s.redirect || '') + '</code>' +
        '<button class="msc-btn small" type="button" data-act="copy">' + icon('copy') + '<span>Copy</span></button></div></li>' +
      '<li>Copy the app\'s <b>Client ID</b> into the box below and press Save. No secret is needed.</li></ol>' +
      '<form class="msc-field" id="muApp"><label for="muClient">Client ID</label>' +
      '<input id="muClient" type="text" autocomplete="off" spellcheck="false" placeholder="32 letters and numbers" value="' + esc(s.client_id || '') + '"' + (s.can_set === false ? ' disabled' : '') + '>' +
      '<button class="msc-btn" type="submit"' + (s.can_set === false ? ' disabled' : '') + '>Save</button></form>';
    if (s.can_set === false) out += '<p class="msc-line">Only an administrator of your organisation can set the app up.</p>';
    out += '<p>' + (s.client_id ? '<a class="msc-btn primary" href="/auth/spotify/start">Connect Spotify</a>' :
      '<button class="msc-btn primary" type="button" disabled>Connect Spotify</button> <span class="msc-line">Save a Client ID first.</span>') + '</p>' +
      '<p class="msc-line">Connect opens Spotify\'s own page, where you agree; Rouh keeps the sign-in sealed and never sees your password.</p></div>';
    return out;
  }

  // ---------------------------------------------------------------- the parts' data

  function loadLists(force) {
    if (S.lists !== null && !force) return Promise.resolve();
    return call('GET', '/api/music/playlists').then(function (j) {
      S.lists = j.items || [];
    }).catch(function (e) { S.lists = []; toast(e.message); }).then(function () {
      if (S.tab === 'playlists' && !S.list) drawPanel();
      var tabsEl = body() && body().querySelector('.msc-tabs');
      if (tabsEl) tabsEl.innerHTML = tabs();
      if (S.menu && $('muNow')) $('muNow').innerHTML = nowView(S.data);
    });
  }

  function loadQueue() {
    S.queue = null;
    drawPanel();
    return call('GET', '/api/music/queue').then(function (j) { S.queue = j; })
      .catch(function (e) { S.queue = { now: null, next: [] }; toast(e.message); })
      .then(function () { if (S.tab === 'queue') drawPanel(); });
  }

  function openList(id) {
    S.list = 'busy';
    drawPanel();
    call('GET', '/api/music/playlist?id=' + encodeURIComponent(id)).then(function (j) { S.list = j; })
      .catch(function (e) { S.list = null; toast(e.message); }).then(drawPanel);
  }

  function setTab(tab) {
    var onTab = !!(document.activeElement && document.activeElement.classList &&
      document.activeElement.classList.contains('msc-tab'));
    S.tab = tab;
    S.menu = false;
    var tabsEl = body() && body().querySelector('.msc-tabs');
    if (tabsEl) tabsEl.innerHTML = tabs();
    if (onTab) { var ft = $('muTab-' + tab); if (ft) ft.focus({ preventScroll: true }); }
    drawPanel();
    if (tab === 'queue') loadQueue();
    if (tab === 'playlists') loadLists(true);
  }

  // ---------------------------------------------------------------- events

  function onClick(ev) {
    var t = /** @type {HTMLElement} */ (ev.target);
    var b = /** @type {HTMLElement|null} */ (t.closest && t.closest('[data-act]'));
    if (!b) {
      if (S.menu && !(t.closest && t.closest('.msc-pick'))) { S.menu = false; $('muNow').innerHTML = nowView(S.data); }
      return;
    }
    var act = b.getAttribute('data-act');
    var p = player();
    if (act === 'tab') return setTab(b.getAttribute('data-tab') || 'search');
    if (act === 'speakers') { setTab('speakers'); var sp = $('muTab-speakers'); if (sp) sp.focus(); return; }
    if (act === 'play' || act === 'pause' || act === 'next' || act === 'previous') {
      return press({ action: act }, function () { if (S.tab === 'queue') loadQueue(); });
    }
    if (act === 'shuffle') return press({ action: 'shuffle', on: !(p && p.shuffle) });
    if (act === 'repeat') {
      var r = p ? p.repeat : 'off';
      return press({ action: 'repeat', mode: r === 'off' ? 'context' : r === 'context' ? 'track' : 'off' });
    }
    if (act === 'save' && p && p.item) return press({ action: 'save', uri: p.item.uri, on: !S.data.saved });
    if (act === 'menu') {
      S.menu = !S.menu;
      S.menuNew = false;
      $('muNow').innerHTML = nowView(S.data);
      if (S.menu) loadLists(false);
      return;
    }
    if (act === 'newlist' && p && p.item) {
      S.menuNew = true;
      $('muNow').innerHTML = nowView(S.data);
      var mn = $('muMenuName');
      if (mn) mn.focus();
      return;
    }
    if (act === 'addto' && p && p.item) {
      S.menu = false;
      var pid = b.getAttribute('data-id');
      return press({ action: 'add', playlist: pid, uri: p.item.uri }, function () {
        if (S.list && S.list !== 'busy' && S.list.id === pid) openList(pid);
        loadLists(true);
      });
    }
    if (act === 'playuri') {
      var payload = { action: 'play_uri', uri: b.getAttribute('data-uri') };
      var ctx = b.getAttribute('data-context');
      if (ctx) payload.context = ctx;
      return press(payload);
    }
    if (act === 'enqueue') return press({ action: 'queue', uri: b.getAttribute('data-uri'), name: b.getAttribute('data-name') },
      function () { if (S.tab === 'queue') loadQueue(); });
    if (act === 'openlist') return openList(b.getAttribute('data-id') || '');
    if (act === 'closelist') { S.list = null; drawPanel(); return; }
    if (act === 'remove' && S.list && S.list !== 'busy') {
      var lid = S.list.id;
      return press({ action: 'remove', playlist: lid, uri: b.getAttribute('data-uri'), name: b.getAttribute('data-name') },
        function () { openList(lid); loadLists(true); });
    }
    if (act === 'undo' && S.toast && S.toast.undo) {
      var u = S.toast.undo;
      S.toast = null;
      drawToast();
      return press(u, function () {
        if (S.list && S.list !== 'busy') openList(S.list.id);
        loadLists(true);
      });
    }
    if (act === 'transfer') return press({ action: 'transfer', device: b.getAttribute('data-id'), name: b.getAttribute('data-name') });
    if (act === 'copy') {
      var text = ($('muRedirect') || {}).textContent || '';
      var done = function () { toast('Copied. Paste it as the Redirect URI.'); };
      if (navigator.clipboard) navigator.clipboard.writeText(text).then(done, function () { toast('Select it and copy it by hand.'); });
      else toast('Select it and copy it by hand.');
      return;
    }
    if (act === 'disconnect') {
      if (!window.confirm('Disconnect Spotify from Rouh? Music stops working here until you connect again; nothing changes in Spotify.')) return;
      return call('POST', '/api/music/disconnect', {}).then(function (j) {
        S.data = null; S.lists = null; S.found = null;
        body().innerHTML = '';
        toast(j.said || 'Disconnected.');
        return read();
      }).catch(function (e) { toast(e.message); });
    }
  }

  function onSubmit(ev) {
    var f = /** @type {HTMLElement} */ (ev.target);
    if (f.id === 'muSearch') {
      ev.preventDefault();
      var q = (/** @type {HTMLInputElement} */ ($('muQ'))).value.trim();
      S.q = q;
      if (!q) { S.found = null; drawPanel(); return; }
      S.found = 'busy';
      drawPanel();
      call('GET', '/api/music/search?q=' + encodeURIComponent(q)).then(function (j) { S.found = j; })
        .catch(function (e) { S.found = null; toast(e.message); }).then(function () {
          drawPanel();
          var qi = $('muQ');
          if (qi) qi.focus({ preventScroll: true });
        });
    } else if (f.id === 'muMenuNew') {
      ev.preventDefault();
      var nm = (/** @type {HTMLInputElement} */ ($('muMenuName'))).value.trim();
      var cur = player();
      if (!nm || !cur || !cur.item) return;
      S.menu = false;
      S.menuNew = false;
      press({ action: 'create', name: nm, uri: cur.item.uri }, function () { S.lists = null; loadLists(true); });
    } else if (f.id === 'muNewList') {
      ev.preventDefault();
      var n = (/** @type {HTMLInputElement} */ ($('muListName'))).value.trim();
      if (!n) return;
      press({ action: 'create', name: n }, function () { S.lists = null; loadLists(true); });
    } else if (f.id === 'muApp') {
      ev.preventDefault();
      var id = (/** @type {HTMLInputElement} */ ($('muClient'))).value.trim();
      call('POST', '/api/music/app', { client_id: id }).then(function (j) {
        S.data = j;
        draw();
        toast(j.said || 'Saved.');
      }).catch(function (e) { toast(e.message); });
    }
  }

  function onInput(ev) {
    var t = /** @type {HTMLInputElement} */ (ev.target);
    if (t.id === 'muVol') {
      var small = t.parentElement && t.parentElement.querySelector('small');
      if (small) small.textContent = t.value + '%';
    }
  }

  function onChange(ev) {
    var t = /** @type {HTMLInputElement} */ (ev.target);
    if (t.id === 'muVol') press({ action: 'volume', percent: Number(t.value) });
  }

  function seekTo(clientX) {
    var bar = $('muBar'), p = player();
    if (!bar || !p || !p.item) return;
    var r = bar.getBoundingClientRect();
    var f = Math.min(1, Math.max(0, (clientX - r.left) / r.width));
    var ms = Math.round(f * (p.item.duration_ms || 0));
    p.progress_ms = ms;
    S.readAt = Date.now();
    paintProgress();
    press({ action: 'seek', ms: ms });
  }

  function onPointer(ev) {
    var t = /** @type {HTMLElement} */ (ev.target);
    if (!t.closest || !t.closest('#muBar')) return;
    seekTo(ev.clientX);
  }

  function onKey(ev) {
    var t = /** @type {HTMLElement} */ (ev.target);
    if (ev.key === 'Escape' && S.menu) {
      ev.stopPropagation();
      S.menu = false;
      S.menuNew = false;
      $('muNow').innerHTML = nowView(S.data);
      var a = $('muAddBtn');
      if (a) a.focus();
      return;
    }
    if (t.classList && t.classList.contains('msc-tab') && (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight')) {
      ev.preventDefault();
      var ids = TABS.map(function (x) { return x[0]; });
      var at = ids.indexOf(S.tab) + (ev.key === 'ArrowRight' ? 1 : -1);
      setTab(ids[(at + ids.length) % ids.length]);
      var nt = $('muTab-' + S.tab);
      if (nt) nt.focus();
      return;
    }
    if (t.id === 'muBar' && (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight')) {
      var p = player();
      if (!p || !p.item) return;
      ev.preventDefault();
      var ms = Math.max(0, Math.min(p.item.duration_ms, progressNow() + (ev.key === 'ArrowRight' ? 10000 : -10000)));
      p.progress_ms = ms;
      S.readAt = Date.now();
      paintProgress();
      press({ action: 'seek', ms: ms });
    }
  }

  function paintProgress() {
    var p = player();
    if (!p || !p.item) return;
    var at = progressNow(), dur = p.item.duration_ms || 0;
    var bar = $('muBar'), lab = $('muAt');
    if (lab) lab.textContent = clock(at);
    if (bar) {
      var fill = bar.querySelector('span');
      if (fill) fill.style.width = (dur ? Math.min(100, at / dur * 100) : 0).toFixed(2) + '%';
      bar.setAttribute('aria-valuenow', String(Math.round(at / 1000)));
      bar.setAttribute('aria-valuetext', clock(at) + ' of ' + clock(dur));
    }
    // A song that has just ended: read now, not at the next turn of the clock.
    if (p.playing && dur && at >= dur && Date.now() - S.readAt > 1500) { S.readAt = Date.now(); read(); }
  }

  var wired = false;
  function wire() {
    var host = body();
    if (!host || wired) return;
    wired = true;
    host.addEventListener('click', onClick);
    host.addEventListener('submit', onSubmit);
    host.addEventListener('input', onInput);
    host.addEventListener('change', onChange);
    host.addEventListener('pointerdown', onPointer);
    host.addEventListener('keydown', onKey);
    var x = $('musicClose');
    if (x) x.addEventListener('click', function () { if (window.RouhMusicHost) window.RouhMusicHost.close(); });
    document.addEventListener('keydown', function (ev) {
      if (S.shown && S.menu && ev.key === 'Escape' && !(body() && body().contains(/** @type {Node} */ (ev.target)))) onKey(ev);
    }, true);
    document.addEventListener('visibilitychange', function () { if (S.shown && document.visibilityState === 'visible') read(); });
  }

  /** What the way back from Spotify's sign-in said (`?spotify=said|error&say=...`): once, then off the address. */
  function sayFromAddress() {
    var q = new URLSearchParams(location.search);
    var said = q.get('say');
    if (!said) return;
    toast(said);
    q.delete('say');
    q.delete('spotify');
    var rest = q.toString();
    history.replaceState(history.state, '', location.pathname + (rest ? '?' + rest : '') + location.hash);
  }

  function shown() {
    wire();
    S.shown = true;
    sayFromAddress();
    read().then(function () {
      if (S.data && S.data.connected && S.lists === null) loadLists(false);
    });
    schedule();
    clearInterval(S.tick);
    S.tick = setInterval(paintProgress, 500);
  }

  function hidden() {
    S.shown = false;
    clearTimeout(S.timer);
    clearInterval(S.tick);
  }

  window.RouhMusic = { shown: shown, hidden: hidden, read: read };
  if (document.readyState !== 'loading') wire(); else document.addEventListener('DOMContentLoaded', wire);
})();
