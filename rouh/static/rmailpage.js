/* Rmail (`rouh/rmail.py`, `rouh/web/rmail.py`): the inbox of Rouh's own address, at /rmail, under Work.

   The owner, 24 December 2026: "we now need an inbox. please read what https://www.hey.com/ does and do that
   setup. should be accessible through WORK>Rmail". Its ways of working, in Rouh's words and look: somebody new
   waits to be let in, each sender's mail goes to the box the owner chose, new stands above seen, and what is to
   be answered or kept at hand waits in two piles at the foot.

   It draws everything under the layer's heading in `#rmlBody`, by the place after /rmail in the address:
   nothing (Inbox), reading, receipts, people, later, aside, back, files, kept-out, trash, find/<words>, answer, write,
   t/<conversation>, together/<ids>, from/<sender>. Every word of an email is drawn as text, never as markup, and
   nothing in one is loaded. Each list is read only while the page is open; the number in the menu comes with the
   other sidebar numbers (`rouh/sidebar_counts.py`) and the server's `rmail` message. Styles: rmailpage.css
   (`rml-`). */
(function () {
  'use strict';

  var API = '/api/rmail';
  var S = { shown: false, place: '', data: {}, pages: {}, error: '', picked: {}, menu: '', toast: null, toastTimer: 0, drafts: {},
    replying: 0, empty: 0, letter: { to: '', subject: '', text: '' }, refused: '', sending: 0, sent: {}, scroll: {}, prev: {}, long: {}, asked: 0, busy: false, focus: '', whole: {}, checking: false, checked: '', due: 0 };

  var BOX = { inbox: 'Inbox', reading: 'Reading', receipts: 'Receipts' };
  var KIND = { pictures: 'Pictures', documents: 'Documents', sheets: 'Sheets', calendar: 'Calendar', other: 'Other' };

  var UI = {
    inbox: '<path d="M4 13.5 6.5 5h11L20 13.5V19H4z"/><path d="M4 13.5h4.5l1.2 2.5h4.6l1.2-2.5H20"/>',
    reading: '<path d="M12 6.5C10 5 7 4.6 4 5v13c3-.4 6 0 8 1.5 2-1.5 5-1.9 8-1.5V5c-3-.4-6 0-8 1.5z"/><path d="M12 6.5v13"/>',
    receipts: '<path d="M6 3.5h12v17l-2-1.4-2 1.4-2-1.4-2 1.4-2-1.4-2 1.4z"/><path d="M9 8.5h6M9 12.5h6"/>',
    search: '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',
    more: '<path d="M6 12h.01M12 12h.01M18 12h.01" stroke-width="3"/>',
    back: '<path d="M14.5 5.5 8 12l6.5 6.5"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    reply: '<path d="M10 6 4.5 11.5 10 17"/><path d="M5 11.5h8.5a6 6 0 0 1 6 6V19"/>',
    later: '<circle cx="12" cy="12" r="8"/><path d="M12 7.5V12l3 2"/>',
    aside: '<path d="M8 4h8v4.5l2.5 4H13V20l-1 1-1-1v-7.5H5.5l2.5-4z"/>',
    bring: '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 1.5h-15z"/><path d="M10 20.5h4"/>',
    clip: '<path d="m19 11-7.3 7.3a4.3 4.3 0 0 1-6-6L13 5a2.9 2.9 0 0 1 4 4l-7.2 7.3a1.4 1.4 0 0 1-2-2L14 8"/>',
    note: '<path d="M5 4.5h14v10l-5 5H5z"/><path d="M14 19.5v-5h5"/>',
    mute: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z"/><path d="m16 9.5 5 5M21 9.5l-5 5"/>',
    trash: '<path d="M5 7h14M10 7V4.5h4V7M7 7l.8 12.5h8.4L17 7"/>',
    pencil: '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
    eye: '<path d="M2.5 12S6 6 12 6s9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6z"/><circle cx="12" cy="12" r="2.5"/>',
    merge: '<path d="M6 4v4c0 4 6 4 6 8v4M18 4v4c0 4-6 4-6 8"/>',
    door: '<path d="M6 20.5V4h9v16.5M3.5 20.5h17"/><path d="M12 12.5h.01" stroke-width="2.5"/>',
    file: '<path d="M6.5 3.5h7l4 4v13h-11z"/><path d="M13.5 3.5v4h4"/>',
    warn: '<path d="M12 4 21 19.5H3z"/><path d="M12 10v4.5M12 17h.01"/>',
    copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5v-2a2 2 0 0 0-2-2h-7a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h2"/>'
  };

  /* ---- small things ---- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function svg(name) { return '<svg class="rml-ico" viewBox="0 0 24 24" aria-hidden="true">' + UI[name] + '</svg>'; }
  function $(id) { return document.getElementById(id); }
  function body() { return $('rmlBody'); }
  function host() { return window.RouhRmailHost || {}; }
  function many(n, one, more) { return n + ' ' + (n === 1 ? one : more); }
  /** Words as text, with its web addresses pressable: they open away from Rouh. */
  function linked(s) {
    return esc(s).replace(/https?:\/\/[^\s<>"'&]+(?:&amp;[^\s<>"'&]+)*/g, function (u) {
      var tail = (u.match(/[.,;:!?)\]]+$/) || [''])[0];
      u = u.slice(0, u.length - tail.length);
      return '<a href="' + u + '" target="_blank" rel="noopener noreferrer nofollow">' + u + '</a>' + tail;
    });
  }
  function when(t, long) {
    var d = new Date(t * 1000), now = new Date();
    var clock = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    var day = d.toLocaleDateString([], d.getFullYear() === now.getFullYear() ? { day: 'numeric', month: 'short' } : { day: 'numeric', month: 'short', year: 'numeric' });
    var ahead = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime() - new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()) / 864e5);
    if (ahead === 0) return long ? 'Today, ' + clock : clock;
    if (long) return d.toLocaleDateString([], { weekday: 'short' }) + ' ' + day + ', ' + clock;
    return Math.abs(ahead) < 6 ? d.toLocaleDateString([], { weekday: 'short' }) : day;
  }
  function size(n) { return n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB'; }
  function initials(name) {
    var w = String(name || '?').replace(/[^\p{L}\p{N}@ ]/gu, ' ').trim().split(/[\s@]+/);
    return ((w[0] || '?').charAt(0) + (w.length > 1 && name.indexOf('@') < 0 ? w[w.length - 1].charAt(0) : '')).toUpperCase();
  }

  function call(method, path, payload) {
    var opts = { method: method, credentials: 'same-origin', cache: 'no-store', headers: { 'Accept': 'application/json' } };
    if (payload !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(payload);
    }
    return fetch(path, opts).catch(function () { throw new Error('Rouh could not be reached.'); }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.error || (r.status === 401 ? 'Your sign-in has run out. Reload Rouh and sign in again.' : 'Rouh answered with an error (' + r.status + ').'));
        return j;
      });
    });
  }

  /* ---- where the page is ---- */
  function at() {
    var p = S.place.split('/');
    return { view: p[0] || 'inbox', arg: p.length > 1 ? decodeURIComponent(p.slice(1).join('/')) : '' };
  }
  function go(place, quiet, up) {
    var b = body(), was = S.place;
    // Where Back goes from here: the place it was opened from, however deep.
    if (!quiet && !up && was !== place) S.prev[place] = was;
    if (b && !quiet) S.scroll[S.place] = b.scrollTop;
    S.place = place || '';
    S.picked = {}; S.menu = ''; S.error = ''; S.replying = 0; S.refused = ''; S.checked = '';
    if (!quiet && host().address) host().address(S.place);
    draw();
    if (b) b.scrollTop = S.scroll[S.place] || 0;
    load();
    if (!quiet) { var h = b && b.querySelector('[data-top]'); (h || b).focus({ preventScroll: true }); }
  }
  function up() {
    var a = at();
    // A conversation or a sender goes back to where it was opened from, when that is known.
    go(a.view === 't' || a.view === 'together' || a.view === 'from' ? (S.prev[S.place] || '') : a.view === 'answer' ? 'later' : '', false, true);
  }

  function listUrl(after) {
    // Write shows no list; it needs only how the address stands.
    var a = at(), q = 'view=' + (a.view === 'write' ? 'back' : a.view);
    if (a.view === 'find') q += '&q=' + encodeURIComponent(a.arg);
    if (a.view === 'files' && a.arg) q += '&kind=' + encodeURIComponent(a.arg);
    if (a.view === 'from') q += '&sender=' + encodeURIComponent(a.arg);
    return API + '?' + q + (after ? '&after=' + encodeURIComponent(after) : '');
  }
  function isThreads(v) { return v === 't' || v === 'together' || v === 'answer'; }
  function load() {
    var place = S.place, a = at(), mine = ++S.asked;
    var ask = a.view === 'answer'
      ? call('GET', API + '?view=later').then(function (j) {
        if (!j.rows.length) return { threads: [], counts: j.counts, state: j.state, any: j.any };
        return call('GET', API + '/threads?ids=' + j.rows.slice(0, 20).map(function (r) { return r.id; }).join(','))
          .then(function (t) { t.left = Math.max(0, j.counts.later - t.threads.length); t.any = true; return t; });
      })
      : isThreads(a.view) ? call('GET', API + '/threads?ids=' + a.arg + (S.whole[a.arg] ? '&whole=1' : '')).then(function (t) { t.any = true; return t; })
      : call('GET', listUrl(''));
    return ask.then(function (j) {
      if (mine !== S.asked || place !== S.place) return;
      var had = S.data[place];
      if (had && had.rows && j.rows && had.deep && j.more) {
        // Lines read further down stay under the new first page.
        var last = j.rows[j.rows.length - 1], have = {};
        j.rows.forEach(function (r) { have[r.id] = 1; });
        j.rows = j.rows.concat(had.rows.filter(function (r) { return !have[r.id] && r.at <= last.at; }));
        j.more = had.more; j.deep = true;
      }
      if (a.view === 'answer' && had) {
        // One answered a moment ago stays in its place, said so, until the page is left.
        var now = {};
        j.threads.forEach(function (t) { now[t.id] = t; });
        j.threads = had.threads.map(function (t) { return now[t.id] || (S.sent[t.id] ? t : null); }).filter(Boolean)
          .concat(j.threads.filter(function (t) { return !had.threads.some(function (h) { return h.id === t.id; }); }));
      }
      S.error = '';
      S.data[place] = j;
      count(j.counts);
      draw();
      if (a.view === 't' || a.view === 'together') seen(j.threads);
    }).catch(function (e) {
      if (mine !== S.asked || place !== S.place) return;
      S.error = (e && e.message) || 'Rouh could not be reached.';
      draw();
    });
  }
  function further() {
    var place = S.place, d = S.data[place];
    if (!d || !d.more || S.busy) return;
    S.busy = true;
    draw();
    call('GET', listUrl(d.more)).then(function (j) {
      S.busy = false;
      if (place !== S.place) return;
      var first = j.rows[0];
      d.rows = d.rows.concat(j.rows); d.more = j.more; d.deep = true;
      S.focus = first ? '[data-line="' + first.id + '"]' : '';
      draw();
    }).catch(function (e) { S.busy = false; flash(e.message); });
  }
  /** Opened, so not new any more: said to Rouh once they are on the screen. */
  function seen(threads) {
    var ids = threads.filter(function (t) { return t.new || (t.back_at && t.back_at * 1000 <= Date.now()); }).map(function (t) { return t.id; });
    if (!ids.length) return;
    call('POST', API + '/act', { ids: ids, do: 'seen' }).then(function (j) { count(j.counts); stale(); }).catch(function () {});
  }
  function stale() { var keep = S.data[S.place]; S.data = {}; if (keep) S.data[S.place] = keep; }

  /** The number beside Rmail in the menu. */
  function count(c) {
    if (!c) return;
    hint(c.new + c.due + c.people);
  }
  function hint(n) {
    var h = $('rmlHint');
    if (h) h.textContent = n ? String(n) : '';
  }

  /* ---- drawing ---- */
  function draw() {
    var b = body();
    if (!b) return;
    var a = at(), d = S.data[S.place];
    var typing = document.activeElement, box = typing && b.contains(typing) && /^(TEXTAREA|INPUT)$/.test(typing.tagName) && typing.id
      ? { id: typing.id, from: typing.selectionStart, to: typing.selectionEnd } : null;
    var held = !box && typing && b.contains(typing) && typing !== b ? selectorOf(typing) : '';
    var top = b.scrollTop;
    var h;
    if (!d && S.error) h = trouble();
    else if (!d) h = '<div class="rml-page" aria-busy="true"><p class="rml-sub rml-wait">Reading your mail...</p></div>';
    else if (d.state !== 'ready' && !d.any) h = notOn(d);
    else h = '<div class="rml-page rml-at-' + esc(a.view) + '">' + bannerOf(d) + (S.error ? '<p class="rml-said bad" role="alert">' + esc(S.error) + '</p>' : '') +
      (isThreads(a.view) ? threadsView(a, d) : (LISTS[a.view] || LISTS.inbox)(d, a)) + '</div>';
    b.innerHTML = h;
    b.scrollTop = top;
    foot(a, d);
    if (box) {
      var f = $(box.id);
      if (f) { f.focus({ preventScroll: true }); try { f.setSelectionRange(box.from, box.to); } catch (e) {} }
    } else if (S.focus || held) {
      var t = (S.focus && document.querySelector('#rmlView ' + S.focus)) || (held && b.querySelector(held));
      if (t) t.focus({ preventScroll: !S.focus });
    }
    b.querySelectorAll('textarea').forEach(grow);
    // The whole box, with Send reply in it, and not only its first line.
    if (S.focus.indexOf('#rmlR') === 0 && $(S.focus.slice(1))) $(S.focus.slice(1)).closest('form').scrollIntoView({ block: 'end' });
    S.focus = '';
  }
  function selectorOf(el) {
    var keys = ['line', 'pick', 'go', 'do', 'menu', 'decide'];
    for (var i = 0; i < keys.length; i++) if (el.dataset[keys[i]] !== undefined) return '[data-' + keys[i] + '="' + String(el.dataset[keys[i]]).replace(/"/g, '\\"') + '"]';
    return '';
  }
  function grow(t) { t.style.height = 'auto'; t.style.height = Math.min(420, t.scrollHeight + 2) + 'px'; }

  function trouble() {
    return '<div class="rml-page"><div class="rml-empty" role="alert"><strong>Your mail could not be read.</strong><span>' + esc(S.error) +
      '</span><button type="button" class="rml-btn" data-do="reload">Try again</button></div></div>';
  }
  /** Something rouh.land has to say about the address, over the mail. */
  function bannerOf(d) {
    var said = d.told ? d.said : d.state === 'off' ? 'The address is switched off at rouh.land, so no new mail comes in. What came is here.'
      : d.state === 'account' || d.state === 'disabled' ? 'This Rouh has no address now, so no new mail comes in. What came is here.' : '';
    return said ? '<p class="rml-said" role="status">' + svg('warn') + '<span>' + esc(said) + '</span></p>' : '';
  }

  /** The address is not on: that, what is missing, and the one thing the owner can do now. */
  function notOn(d) {
    var choose = d.state === 'choose', off = d.state === 'off' || d.state === 'unasked';
    if (!choose && !off) {
      var why = { account: ['Rmail needs a rouh.land account.', 'It is free. Connect this Rouh to one, then pick Rouh\'s email address.'],
        disabled: ['Rouh\'s address is turned off here.', 'Whoever runs this installation turned it off (ROUH_MAIL=0).'],
        trouble: ['Rouh\'s address could not be checked.', d.said || 'Rouh asks again by itself.'] }[d.state] || ['There is no mail here yet.', ''];
      return '<div class="rml-page rml-off"><header><h2 class="rml-lede" data-top tabindex="-1">' + esc(why[0]) + '</h2><p class="rml-sub">' + esc(why[1]) + '</p></header>' +
        (d.state === 'trouble' ? checkBtn() : d.state === 'account' ? '<div><button type="button" class="rml-btn primary" data-do="pickaddress">Set it up in Settings</button></div>' : '') + '</div>';
    }
    function step(state, title, line, extra) {
      return '<li class="rml-step ' + state + '"><span class="rml-step-mark">' + (state === 'done' ? svg('check') : '') + '</span><div><strong>' + title +
        '</strong><span>' + line + '</span>' + (extra || '') + '</div></li>';
    }
    return '<div class="rml-page rml-off"><header><h2 class="rml-lede" data-top tabindex="-1">' +
      (choose ? 'Rmail is ready for its address.' : 'Rmail is not switched on yet.') + '</h2>' +
      '<p class="rml-sub">This is the inbox of Rouh\'s own email address, name@rouhmail.com.' + '</p></header>' +
      '<ol class="rml-steps">' +
      (choose ? step('done', 'rouh.land has switched its mail on', '')
        : step('now', 'rouh.land switches its mail on', d.state === 'off' ? (/not switched on/.test(d.said || '') ? '' : esc(d.said || '')) : 'Rouh has not asked yet.', checkBtn())) +
      step(choose ? 'now' : 'next', 'You pick Rouh\'s address', choose ? 'Once, and it stays. Rouh says as you type whether a name is free.' : 'In Settings, once, and it stays.',
        choose ? '<button type="button" class="rml-btn primary" data-do="pickaddress">Pick the address</button>' : '') +
      step('next', 'Somebody writes', 'Their first email waits here for you to let them in.') + '</ol></div>';
  }
  function checkBtn() {
    return '<div class="rml-check"><button type="button" class="rml-btn" data-do="check"' + (S.checking ? ' disabled' : '') + '>' + (S.checking ? 'Asking rouh.land...' : 'Ask again now') + '</button>' +
      (S.checked ? '<span role="status">' + esc(S.checked) + '</span>' : '') + '</div>';
  }

  /** The three boxes, Find and More. */
  function tabs(a, d) {
    var h = '<nav class="rml-tabs" aria-label="Rmail">';
    Object.keys(BOX).forEach(function (k) {
      h += '<button type="button" class="rml-tab" data-go="' + (k === 'inbox' ? '' : k) + '"' + (a.view === k ? ' aria-current="page"' : '') + '>' + BOX[k] + '</button>';
    });
    h += '<span class="rml-tabs-end"><button type="button" class="rml-round" data-do="find" aria-label="Find mail">' + svg('search') + '</button>' +
      '<span class="rml-has-menu"><button type="button" class="rml-round" data-menu="page" aria-haspopup="menu" aria-expanded="' + (S.menu === 'page') + '" aria-label="More of Rmail">' + svg('more') + '</button>' +
      (S.menu === 'page' ? menu([a.view !== 'inbox' && d.counts.people && ['go:people', 'door', 'New people', d.counts.people], ['go:back', 'bring', 'Coming back', d.counts.back], ['go:files', 'file', 'Files'], ['go:kept-out', 'x', 'Kept out'], ['go:trash', 'trash', 'Trash'],
        ['do:check', 'inbox', 'Check for mail now'], !window.matchMedia('(pointer: coarse)').matches && ['do:keys', 'pencil', 'Keys']]) : '') + '</span></span></nav>';
    return h;
  }
  function menu(items) {
    return '<div class="rml-menu" role="menu">' + items.filter(Boolean).map(function (i) {
      var w = i[0].split(':');
      return '<button type="button" role="menuitem" data-' + w[0] + '="' + w[1] + '">' + svg(i[1]) + '<span>' + esc(i[2]) + '</span>' + (i[3] ? '<b>' + i[3] + '</b>' : '') + '</button>';
    }).join('') + '</div>';
  }
  /** The head of every list that is not one of the three boxes. */
  function head(title, sub) {
    return '<header class="rml-head"><button type="button" class="rml-round" data-do="up" aria-label="Back">' + svg('back') + '</button>' +
      '<div><h2 class="rml-lede" data-top tabindex="-1">' + title + '</h2>' + (sub ? '<p class="rml-sub">' + sub + '</p>' : '') + '</div></header>';
  }
  function group(title, rows, extra) {
    if (!rows.length) return '';
    return '<section class="rml-group"><div class="rml-group-head"><h3>' + title + '</h3>' + (extra || '') + '</div><ul class="rml-list">' + rows.map(line).join('') + '</ul></section>';
  }
  function more(d) {
    return d.more ? '<button type="button" class="rml-btn rml-further" data-do="further"' + (S.busy ? ' disabled' : '') + '>' + (S.busy ? 'Reading...' : 'Show more') + '</button>' : '';
  }
  function none(strong, line) { return '<div class="rml-empty">' + (strong ? '<strong>' + strong + '</strong>' : '') + (line ? '<span>' + line + '</span>' : '') + '</div>'; }

  /** One conversation in a list. Its circle picks it; the rest opens it. */
  function line(r) {
    var on = !!S.picked[r.id], b = r.bundle;
    var target = b ? (b.new ? 'together/' + b.ids.join(',') : 'from/' + r.sender) : 't/' + r.id;
    if (b && b.new === 1) target = 't/' + b.ids[0];
    return '<li class="rml-line' + (on ? ' on' : '') + (r.new ? ' new' : '') + '">' +
      '<button type="button" class="rml-face" data-pick="' + r.id + '" aria-pressed="' + on + '" aria-label="Pick: ' + esc(r.who) + ', ' + esc(r.title.slice(0, 80)) + '">' + (on ? svg('check') : '<span>' + esc(initials(r.who)) + '</span>') + '</button>' +
      '<button type="button" class="rml-open" data-line="' + r.id + '" data-go="' + target + '">' +
      (at().view === 'from' && r.count < 2 ? '' : '<span class="rml-who">' + (at().view === 'from' ? '' : '<b>' + esc(r.who) + '</b>') + (b ? '<i>' + (b.new ? many(b.new, 'new', 'new') + ' of ' + b.n : many(b.n, 'conversation', 'conversations')) + '</i>' : r.count > 1 ? '<i>' + r.count + ' messages</i>' : '') + '</span>') +
      '<span class="rml-title">' + esc(r.title) + '</span>' +
      '<span class="rml-preview">' + (r.answered && !r.unsent ? 'Replied: ' : '') + esc(r.preview) + '</span>' +
      (r.note ? '<span class="rml-note">' + svg('note') + '<span>Your note: ' + esc(r.note) + '</span></span>' : '') +
      (r.unsent ? '<span class="rml-flag">' + svg('warn') + 'Your reply was not sent</span>' : '') +
      (!r.confirmed ? '<span class="rml-flag">' + svg('warn') + 'Sender not confirmed</span>' : '') + '</button>' +
      '<span class="rml-end"><time>' + (r.back_at && r.back_at * 1000 > Date.now() ? when(r.back_at, true) : when(r.at)) + '</time><span>' + (r.muted ? '<span role="img" aria-label="Muted">' + svg('mute') + '</span>' : '') +
      (r.files ? '<span role="img" aria-label="' + many(r.files, 'file', 'files') + '">' + svg('clip') + '</span>' : '') + '</span></span></li>';
  }

  /** A new email. Its words stay here until it is sent. */
  function writing(d) {
    var n = S.letter;
    function field(k, name, type, more) { return '<label for="rmlW' + k + '">' + name + '</label><input id="rmlW' + k + '" data-letter="' + k + '" type="' + type + '" value="' + esc(n[k]) + '"' + more + '>'; }
    if (!d.writing) return head('Write') + none('', 'rouh.land has not opened writing to new people for this address yet. You can answer whoever writes.');
    return head('New email') + '<form class="rml-letter-new" data-form="write" novalidate><p class="rml-sub">From Rouh\'s address, ' + esc(d.address) + '</p>' +
      field('to', 'To', 'email', ' autocomplete="off" autocapitalize="none" spellcheck="false"') + field('subject', 'Subject', 'text', ' autocomplete="off" maxlength="300"') +
      '<label for="rmlWtext">Message</label><textarea id="rmlWtext" data-letter="text" rows="8">' + esc(n.text) + '</textarea>' +
      (S.refused ? '<p class="rml-flag" role="alert">' + svg('warn') + '<span>' + esc(S.refused) + '</span></p>' : '') +
      '<div><button type="submit" class="rml-btn primary"' + (S.sending ? ' disabled' : '') + '>' + (S.sending ? 'Sending...' : 'Send') + '</button></div></form>';
  }
  function post() {
    if (S.sending) return;
    var n = S.letter;
    S.refused = '';
    S.sending = -1;
    draw();
    call('POST', API + '/write', n).then(function (j) {
      S.sending = 0;
      S.letter = { to: '', subject: '', text: '' };
      stale();
      count(j.counts);
      go(j.id ? 't/' + j.id : '', false, true);
    }).catch(function (e) { S.sending = 0; S.refused = e.message; draw(); });
  }

  var LISTS = {
    write: function (d) { return writing(d); },
    inbox: function (d, a) {
      var n = d.counts.new + d.counts.due, h = tabs(a, d) + '<header><h2 class="rml-lede" data-top tabindex="-1">' + (n ? many(n, 'new conversation', 'new conversations') + '.' : 'Nothing new.') + '</h2>' + (d.writing ? '<button type="button" class="rml-btn rml-write" data-go="write">Write</button>' : '') + address(d) + '</header>';
      if (d.waiting && d.waiting.length) {
        var c = d.counts.people, names = d.waiting.map(function (p) { return p.name + (p.confirmed ? '' : ' (may be pretending)'); });
        h += '<button type="button" class="rml-door" data-go="people">' + svg('door') + '<span><strong>' + many(c, 'person is', 'people are') + ' writing to you for the first time</strong><span>' +
          esc(names.join(', ')) + (c > names.length ? ' and ' + (c - names.length) + ' more' : '') + '</span></span><span class="rml-door-go">Let in or keep out</span></button>';
      }
      var fresh = d.fresh || [], due = d.due || [];
      var ids = [];
      fresh.forEach(function (r) { ids = ids.concat(r.bundle && r.bundle.ids.length ? r.bundle.ids : [r.id]); });
      h += group('Back today', due) + group('New', fresh, ids.length > 1 ? '<button type="button" class="rml-btn quiet" data-go="together/' + ids.slice(0, 20).join(',') + '">' + (ids.length > 20 ? 'Read the first 20 in one go' : 'Read all in one go') + '</button>' : '');
      if (!due.length && !fresh.length && !d.rows.length) h += (d.any ? '' : none('', 'Give people the address above. Whoever writes first waits here for your yes.'));
      return h + group('Seen', d.rows) + more(d);
    },
    reading: function (d, a) {
      var h = tabs(a, d);
      if (!d.rows.length) return h + none('Nothing to read yet.', 'Send a newsletter here from its sender\'s page, or as you let them in.');
      return h + d.rows.map(function (r) {
        return '<article class="rml-letter"><header><button type="button" class="rml-face" data-pick="' + r.id + '" aria-pressed="' + !!S.picked[r.id] + '" aria-label="Pick: ' + esc(r.title.slice(0, 80)) + '">' +
          (S.picked[r.id] ? svg('check') : '<span>' + esc(initials(r.who)) + '</span>') + '</button><div><h3><button type="button" class="rml-letter-title" data-line="' + r.id + '" data-go="t/' + r.id + '">' + esc(r.title) + '</button></h3>' +
          '<p class="rml-sub"><button type="button" class="rml-name" data-go="from/' + r.sender + '">' + esc(r.who) + '</button> <time>' + when(r.at) + '</time></p></div></header>' +
          '<div class="rml-words' + (S.long[r.id] ? ' whole' : '') + '">' + linked(r.text) + '</div>' +
          (r.cut && S.long[r.id] ? '<button type="button" class="rml-btn quiet" data-go="t/' + r.id + '">Open the rest</button>'
            : (r.text || '').length > 700 || (r.text || '').split('\n').length > 12 ? '<button type="button" class="rml-btn quiet" data-read="' + r.id + '" aria-expanded="' + !!S.long[r.id] + '">' + (S.long[r.id] ? 'Show less' : 'Read all of it') + '</button>' : '') + '</article>';
      }).join('') + more(d);
    },
    receipts: function (d, a) {
      var h = tabs(a, d);
      if (!d.rows.length) return h + none('No receipts yet.', 'Send a shop\'s mail here from its sender\'s page, or as you let them in.');
      var months = [], by = {};
      d.rows.forEach(function (r) {
        var m = new Date(r.at * 1000).toLocaleDateString([], { month: 'long', year: 'numeric' });
        if (!by[m]) { by[m] = []; months.push(m); }
        by[m].push(r);
      });
      return h + months.map(function (m) { return group(m, by[m]); }).join('') + more(d);
    },
    people: function (d) {
      var h = head(d.counts.people ? many(d.counts.people, 'person', 'people') + ' to let in or keep out.' : 'Nobody is waiting.', d.counts.people ? 'They are not told what you choose, and you can change it later.' : '');
      return h + '<ul class="rml-people">' + d.rows.map(function (p) {
        return '<li class="rml-person"><div class="rml-person-who"><span class="rml-face still"><span>' + esc(initials(p.name)) + '</span></span><div><b>' + esc(p.name) + '</b>' + (p.name !== p.addr ? '<span>' + esc(p.addr) + '</span>' : '') + '</div><time>' + when(p.at) + '</time></div>' +
          (p.confirmed ? '' : unsure(p.addr)) +
          '<button type="button" class="rml-first" data-line="p' + p.id + '" data-go="t/' + p.thread + '"><strong>' + esc(p.title) + '</strong><span>' + esc(p.preview) + '</span>' + (p.n > 1 ? '<i>and ' + (p.n - 1) + ' more from them</i>' : '') + '</button>' + doors(p) + '</li>';
      }).join('') + '</ul>' + more(d);
    },
    'kept-out': function (d) {
      return head('Kept out', 'Their mail is kept, and nothing says that it came.') + (d.rows.length ? '<ul class="rml-people">' + d.rows.map(function (p) {
        return '<li class="rml-kept"><div><b>' + esc(p.name) + '</b>' + (p.name !== p.addr ? '<span>' + esc(p.addr) + '</span>' : '') + '<span>' + many(p.n, 'conversation', 'conversations') + (p.title ? ', the last: ' + esc(p.title) : '') + '</span></div>' +
          '<button type="button" class="rml-btn" data-decide="' + p.id + ':yes:inbox" data-name="' + esc(p.name) + '">Let in</button></li>';
      }).join('') + '</ul>' + more(d) : none('You keep nobody out.', ''));
    },
    later: function (d) {
      var n = d.counts.later;
      return head(n ? many(n, 'conversation', 'conversations') + ' to answer.' : 'Nothing waits for an answer.') +
        (n && !d.sending ? (d.told ? '' : '<p class="rml-sub">Replies are not switched on yet at rouh.land.</p>') : n ? '<div><button type="button" class="rml-btn primary" data-go="answer">' + (n > 1 ? 'Answer them one after another' : 'Answer it') + '</button></div>' : none('Press Reply later on a conversation and it waits here.', '')) + bare(d);
    },
    aside: function (d) {
      return head(d.counts.aside ? many(d.counts.aside, 'conversation', 'conversations') + ' set aside.' : 'Nothing is set aside.') + (d.rows.length ? '' : none('Set aside what you want at hand, such as a booking.', '')) + bare(d);
    },
    back: function (d) {
      return head(d.counts.back ? many(d.counts.back, 'conversation', 'conversations') + ' coming back.' : 'Nothing is coming back.', d.rows.length ? 'Each stands at the top of the Inbox at its time.' : '') +
        (d.rows.length ? '' : none('Press Remind me on a conversation and pick a time.', '')) + bare(d);
    },
    trash: function (d) {
      return head('Trash', 'Nothing here is deleted by itself. A new answer brings a conversation back.') + (d.rows.length ? '' : none('The trash is empty.', '')) + bare(d);
    },
    find: function (d, a) {
      return '<header class="rml-head"><button type="button" class="rml-round" data-do="up" aria-label="Back">' + svg('back') + '</button><form class="rml-find" role="search" data-form="find">' + svg('search') +
        '<label class="rml-hide" for="rmlFind">Find mail</label><input id="rmlFind" type="search" autocomplete="off" enterkeyhint="search" placeholder="A name, a word, a booking number" value="' + esc(S.q !== undefined ? S.q : a.arg) + '"></form></header>' +
        (!a.arg ? '<p class="rml-sub">Every word is looked for in names, subjects, files, notes and the mail itself.</p>' : d.rows.length ? bare(d) : none('No mail has "' + esc(a.arg) + '".', 'Try fewer words.'));
    },
    files: function (d, a) {
      var total = 0, k = d.kinds || {};
      Object.keys(k).forEach(function (x) { total += k[x]; });
      return head(total ? many(total, 'file', 'files') + ' people sent you.' : 'No files yet.') +
        (total ? '<div class="rml-chips" role="group" aria-label="Kinds of file"><button type="button" class="rml-chip" data-go="files" aria-pressed="' + !a.arg + '">All <b>' + total + '</b></button>' + Object.keys(KIND).filter(function (x) { return k[x]; }).map(function (x) {
          return '<button type="button" class="rml-chip" data-go="files/' + x + '" aria-pressed="' + (a.arg === x) + '">' + KIND[x] + ' <b>' + k[x] + '</b></button>';
        }).join('') + '</div>' : '') +
        '<ul class="rml-files">' + d.rows.map(function (f) {
          return '<li><a class="rml-file" data-line="' + f.id + '" href="' + API + '/file/' + f.message + '/' + f.part + '" download="' + esc(f.name) + '"><span><b>' + esc(f.name) + '</b><span>' + size(f.size) + '</span></span></a>' +
            '<button type="button" class="rml-name" data-go="t/' + f.thread + '">' + esc(f.who) + ': ' + esc(f.title) + '</button><time>' + when(f.at) + '</time></li>';
        }).join('') + '</ul>' + more(d);
    },
    from: function (d) {
      var p = d.person, to = p.verdict === 'yes' ? p.box : p.verdict === 'no' ? 'no' : '';
      function choice(v, name) { return '<button type="button" class="rml-chip" data-decide="' + p.id + ':' + (v === 'no' ? 'no:' : 'yes:' + v) + '" data-name="' + esc(p.name) + '" aria-pressed="' + (to === v) + '">' + name + '</button>'; }
      function toggle(k, name, line) {
        return '<button type="button" class="rml-switch" role="switch" data-switch="' + k + '" aria-checked="' + !!p[k] + '"><span><b>' + name + '</b><span>' + line + '</span></span><span class="rml-knob" aria-hidden="true"></span></button>';
      }
      return head(esc(p.name), p.name !== p.addr ? esc(p.addr) : '') + (p.confirmed ? '' : unsure(p.addr)) +
        '<section class="rml-settle"><h3 id="rmlGoes">' + (to ? 'Their mail goes to' : 'Not let in yet. Send their mail to') + '</h3><div class="rml-chips" role="group" aria-labelledby="rmlGoes">' + choice('inbox', 'Inbox') + choice('reading', 'Reading') + choice('receipts', 'Receipts') + choice('no', 'Keep out') + '</div>' +
        (p.verdict === 'yes' ? toggle('notify', 'Tell me when they write', 'A notice each time. Everybody else stays quiet.') + (p.box !== 'reading' ? toggle('bundled', 'Keep them on one line', 'All their mail behind one line of the list.') : '') : '') + '</section>' +
        '<section class="rml-group"><div class="rml-group-head"><h3>' + many(d.total, 'conversation', 'conversations') + '</h3></div></section>' + bare(d);
    }
  };
  function bare(d) { return d.rows.length ? '<ul class="rml-list">' + d.rows.map(line).join('') + '</ul>' + more(d) : ''; }
  function address(d) {
    return d.address ? '<p class="rml-sub rml-address"><span>' + esc(d.address) + '</span><button type="button" class="rml-round small" data-do="copy" aria-label="Copy Rouh\'s address">' + svg('copy') + '</button></p>' : '';
  }
  function unsure(addr, open) {
    return '<p class="rml-flag">' + svg('warn') + '<span>' + esc(String(addr).split('@')[1] || 'Their domain') + ' did not confirm this came from them. It may be somebody pretending' + (open ? ', so Rouh does not answer it' : '') + '.</span></p>';
  }
  /** Yes or no, always in the same places; the safer one stands out for somebody who may be pretending. Then the two quieter boxes. */
  function doors(p) {
    function b(v, words, cls) { return '<button type="button" class="' + cls + '" data-decide="' + p.id + ':' + v + '" data-name="' + esc(p.name) + '">' + words + '</button>'; }
    return '<div class="rml-doors">' + b('yes:inbox', 'Let in', 'rml-btn') + b('no:', 'Keep out', 'rml-btn' + (p.confirmed ? '' : ' strong')) + '</div>' +
      '<p class="rml-sub rml-or">Or let them in to ' + b('yes:reading', 'Reading, for newsletters', 'rml-name') + b('yes:receipts', 'Receipts, for orders', 'rml-name') + '</p>';
  }

  /* ---- conversations ---- */
  function threadsView(a, d) {
    var one = a.view === 't';
    if (a.view === 'answer') {
      var left = d.threads.filter(function (t) { return !S.sent[t.id]; }).length + (d.left || 0);
      return head(left ? many(left, 'answer', 'answers') + ' to write.' : 'All answered.') + d.threads.map(function (t) {
        var last = t.messages.filter(function (m) { return !m.out; }).pop();
        return '<article class="rml-pair"><div class="rml-pair-said"><h3><button type="button" class="rml-letter-title" data-go="t/' + t.id + '">' + esc(t.title) + '</button></h3>' + (last ? message(last, true) : '') + '</div><div class="rml-pair-box">' +
          (S.sent[t.id] ? '<p class="rml-done" role="status">' + svg('check') + 'Answered</p>' : box(t)) + '</div></article>';
      }).join('') + (!d.threads.length ? none('Nothing waits for an answer.', '') : '');
    }
    var h = one ? '' : head(many(d.threads.length, 'conversation', 'conversations') + ', one after another.');
    return h + d.threads.map(function (t) { return thread(t, one, d); }).join('');
  }
  function thread(t, one, d) {
    var title = '<h2 class="rml-lede" ' + (one ? 'data-top tabindex="-1"' : '') + '>' + esc(t.title) + '</h2>';
    var where = !one ? '' : t.trashed ? 'Trash' : t.box === 'reading' || t.box === 'receipts' ? BOX[t.box] : '';
    var h = '<article class="rml-thread" data-thread="' + t.id + '"><header class="rml-head">' + (one ? '<button type="button" class="rml-round" data-do="up" aria-label="Back">' + svg('back') + '</button>' : '') + '<div>' + title +
      '<p class="rml-sub"><button type="button" class="rml-name" data-go="from/' + t.sender + '">' + (t.reply_to ? 'About ' : 'To ') + esc(t.who) + '</button>' + (where ? '<span>' + where + '</span>' : '') + (t.muted ? '<span>Muted</span>' : '') +
      (t.renamed && t.subject ? '<span>Their subject: ' + esc(t.subject) + '</span>' : '') + (t.back_at && t.back_at * 1000 > Date.now() ? '<span>Back ' + when(t.back_at, true) + '</span>' : '') + '</p></div></header>';
    if (t.note) h += '<button type="button" class="rml-note big" data-do="note" data-id="' + t.id + '" aria-label="Change the note: ' + esc(t.note) + '">' + svg('note') + '<span>' + esc(t.note) + '</span></button>';
    var forged = t.messages.some(function (m) { return !m.out && !m.confirmed; });
    if (forged) h += unsure(t.addr, true);
    // The older ones are folded, so its name, the newest message and what answers it are on one screen.
    var n = t.messages.length, theirs = t.messages.map(function (m) { return !m.out; }).lastIndexOf(true);
    var from = S.whole[t.id] || n + t.earlier < 7 ? 0 : Math.min(n - 3, theirs < 0 ? n : theirs), before = from + t.earlier;
    if (before) h += '<div><button type="button" class="rml-btn quiet" data-whole="' + t.id + '">Show ' + many(before, 'earlier message', 'earlier messages') + '</button></div>';
    var last = '';
    h += t.messages.map(function (m, i) {
      if (i < from) return '';
      // An address is said once, and again only when somebody else writes.
      var known = m.out || m.from === last;
      if (!m.out) last = m.from;
      return message(m, i === n - 1 || i === theirs, t, known);
    }).join('');
    if (t.trackers) h += '<p class="rml-sub rml-eye">' + svg('eye') + '<span>' + many(t.trackers, 'hidden picture', 'hidden pictures') + ' in here would have told the sender you read it. Rouh did not load ' + (t.trackers === 1 ? 'it' : 'them') + '.</span></p>';
    if (t.box === 'people' && one) h += '<div class="rml-ask"><p>Let ' + esc(t.who) + ' in?</p>' + doors(t.person) + '</div>';
    else if (t.box === 'out' && one) h += '<div class="rml-ask"><p>You keep ' + esc(t.who) + ' out.</p><div class="rml-doors"><button type="button" class="rml-btn" data-decide="' + t.sender + ':yes:inbox" data-name="' + esc(t.who) + '">Let in</button></div></div>';
    else if (S.replying === t.id) h += box(t);
    else if (!one && !t.no_reply) h += '<div><button type="button" class="rml-btn" data-do="reply" data-id="' + t.id + '">' + svg('reply') + 'Reply</button></div>';
    if (one && t.no_reply && t.reply_to && !forged && t.box !== 'out' && !(d.told && t.no_reply === d.said) && t.box !== 'people') h += '<p class="rml-sub">' + esc(t.no_reply) + '</p>';
    return h + '</article>';
  }
  function message(m, open, t, known) {
    var top = '<b>' + (m.out ? (m.rouh ? 'Rouh\'s answer' : t && !t.reply_to ? 'Your email' : 'Your reply') : esc(m.name)) + '</b>' + (!known && !m.out && m.name !== m.from ? '<span class="rml-addr">' + esc(m.from) + '</span>' : '') + '<time>' + when(m.at, true) + '</time>';
    var state = !m.out ? '' : m.state === 'queued' ? '<p class="rml-sub">On its way.</p>' : m.state === 'held' ? '<p class="rml-flag">' + svg('later') + '<span>Not sent yet. ' + esc(m.why) + ' It goes by itself when it can.</span></p>' : m.state === 'failed' || m.state === 'refused' ? '<p class="rml-flag">' + svg('warn') + '<span>Not sent. ' + esc(m.why || 'rouh.land gave no reason.') + '</span></p>' + (t && !t.no_reply ? '<div><button type="button" class="rml-btn" data-again="' + m.id + '" data-id="' + t.id + '">Write it again</button></div>' : '') : '';
    var inside = '<div class="rml-words">' + (m.text ? linked(m.text) : m.files.length ? '' : '<span class="rml-sub">No words.</span>') + '</div>' +
      (m.quoted ? '<details class="rml-quoted"><summary>What they answered to</summary><div class="rml-words">' + linked(m.quoted) + '</div></details>' : '') +
      (m.files.length ? '<div class="rml-got">' + m.files.map(function (f) {
        var in_ = svg('file') + '<span><b>' + esc(f.name) + '</b><span>' + size(f.size) + '</span></span>';
        return m.out ? '<span class="rml-file">' + in_ + '</span>' : '<a class="rml-file" href="' + API + '/file/' + m.id + '/' + f.part + '" download="' + esc(f.name) + '">' + in_ + '</a>';
      }).join('') + '</div>' : '') + state;
    return open ? '<section class="rml-msg' + (m.out ? ' mine' : '') + '"><header>' + top + '</header>' + inside + '</section>'
      : '<details class="rml-msg' + (m.out ? ' mine' : '') + '"><summary>' + top + '<span class="rml-preview">' + esc(m.text.slice(0, 160)) + '</span></summary>' + inside + '</details>';
  }
  function box(t) {
    if (t.no_reply) return '<p class="rml-sub">' + esc(t.no_reply) + '</p>';
    var d = S.data[S.place];
    return '<form class="rml-reply" data-form="reply" data-id="' + t.id + '"><label for="rmlR' + t.id + '">From Rouh\'s address, ' + esc(t.reply_from || d.address) + (t.reply_to === t.who ? '' : ', to ' + esc(t.reply_to)) + '</label><textarea id="rmlR' + t.id + '" rows="4" data-draft="' + t.id + '" placeholder="Write your answer">' + esc(S.drafts[t.id] || '') + '</textarea>' +
      '<div><button type="submit" class="rml-btn primary"' + (S.sending ? ' disabled' : '') + '>' + (S.sending === t.id ? 'Sending...' : 'Send reply') + '</button>' + (S.replying === t.id ? '<button type="button" class="rml-btn quiet" data-do="unreply">Close, keep draft</button>' : '') +
      (S.empty === t.id ? '<span role="alert">Write your answer first.</span>' : '') + '</div></form>';
  }

  /* ---- the foot: the piles, or what can be done with what is picked or open ---- */
  function foot(a, d) {
    var f = $('rmlFoot');
    if (!f) return;
    var ids = Object.keys(S.picked), h = '', on = d && (d.state === 'ready' || d.any);
    if (on && ids.length) {
      var view = a.view, box = BOX[view] ? view : '';
      h = '<div class="rml-bar" role="toolbar" aria-label="With what you picked"><span class="rml-bar-n">' + ids.length + ' picked</span>' +
        (view === 'trash' ? act('restore', 'inbox', 'Put back') : view === 'later' || view === 'aside' ? act('done', 'check', 'Done') : view === 'back' ? act('now', 'inbox', 'Back to Inbox now') : act('later', 'later', 'Reply later') + act('aside', 'aside', 'Set aside')) +
        (ids.length > 1 && view !== 'trash' ? act('together', 'reading', 'Read in one go') : view !== 'trash' ? act('back', 'bring', 'Remind me') : '') +
        moreBtn([ids.length > 1 && ['do:back', 'bring', 'Remind me'], box !== 'inbox' && ['do:move-inbox', 'inbox', 'Move to Inbox'], box !== 'reading' && ['do:move-reading', 'reading', 'Move to Reading'], box !== 'receipts' && ['do:move-receipts', 'receipts', 'Move to Receipts'],
          ['do:seen', 'eye', 'Mark as seen'], ['do:new', 'inbox', 'Mark as new'], ['do:mute', 'mute', 'Mute'], ids.length > 1 && ['do:merge', 'merge', 'Merge into one'], view !== 'trash' && ['do:trash', 'trash', 'Trash']]) +
        '<button type="button" class="rml-round" data-do="unpick" aria-label="Pick nothing">' + svg('x') + '</button></div>';
    } else if (on && a.view === 't' && d.threads.length && d.threads[0].box !== 'people' && S.replying !== d.threads[0].id) {
      var t = d.threads[0];
      h = '<div class="rml-bar" role="toolbar" aria-label="With this conversation">' + (t.trashed ? act('restore', 'inbox', 'Put back') : t.box === 'out' ? '' :
        (t.no_reply ? '' : act('reply', 'reply', 'Reply', t.answered ? '' : 'primary')) + (t.reply_to || t.pile === 'later' ? act(t.pile === 'later' ? 'done' : 'later', 'later', 'Reply later', '', t.pile === 'later') : '') + act(t.pile === 'aside' ? 'done' : 'aside', 'aside', 'Set aside', '', t.pile === 'aside') +
        act('back', 'bring', 'Remind me') + moreBtn([['do:rename', 'pencil', 'Rename'], ['do:note', 'note', t.note ? 'Change the note' : 'Note to self'], t.box !== 'inbox' && ['do:move-inbox', 'inbox', 'Move to Inbox'], t.box !== 'reading' && ['do:move-reading', 'reading', 'Move to Reading'],
          t.box !== 'receipts' && ['do:move-receipts', 'receipts', 'Move to Receipts'], ['do:new', 'eye', 'Mark as new'], ['do:' + (t.muted ? 'unmute' : 'mute'), 'mute', t.muted ? 'Stop muting' : 'Mute'], ['do:trash', 'trash', 'Trash']])) + '</div>';
      if (t.box === 'out') h = '';
    } else if (on && BOX[a.view] && d.counts && (d.counts.later || d.counts.aside)) {
      h = '<div class="rml-piles">' + pile('later', 'Reply later', d.counts.later) + pile('aside', 'Set aside', d.counts.aside) + '</div>';
    }
    if (S.toast) h = '<div class="rml-toast" role="status"><span>' + esc(S.toast.text) + '</span>' + (S.toast.undo ? '<button type="button" class="rml-btn" data-do="undo">Undo</button>' : '') + '</div>' + h;
    f.innerHTML = h;
    f.hidden = !h;
  }
  function act(what, icon, name, cls, on) {
    return '<button type="button" class="rml-act ' + (cls || '') + '" data-do="' + what + '"' + (on !== undefined ? ' aria-pressed="' + !!on + '"' : '') + '>' + svg(icon) + '<span>' + name + '</span></button>';
  }
  function moreBtn(items) {
    return '<span class="rml-has-menu up"><button type="button" class="rml-act" data-menu="act" aria-haspopup="menu" aria-expanded="' + (S.menu === 'act') + '">' + svg('more') + '<span>More</span></button>' + (S.menu === 'act' ? menu(items) : '') + '</span>';
  }
  /** A pile of letters, as many edges showing as there are letters, up to three. */
  function pile(place, name, n) {
    if (!n) return '';
    return '<button type="button" class="rml-pile n' + Math.min(3, n) + '" data-go="' + place + '">' + svg(place) + '<span>' + name + '</span><b>' + n + '</b></button>';
  }

  /* ---- a word at the foot, with Undo ---- */
  function flash(text, undo) {
    clearTimeout(S.toastTimer);
    S.toast = { text: text, undo: undo || null };
    foot(at(), S.data[S.place]);
    S.toastTimer = setTimeout(function () { S.toast = null; foot(at(), S.data[S.place]); }, undo ? 9000 : 4500);
  }

  /* ---- doing ---- */
  var SAID = { later: 'Waits under Reply later', aside: 'Set aside', done: 'Taken off the pile', now: 'Back in the Inbox', seen: 'Seen', new: 'New again', mute: 'Muted. New answers stay quiet', unmute: 'Not muted any more',
    trash: 'In the trash', restore: 'Put back', move: 'Moved' };
  /** What leaves this list the moment it is done, before Rouh has answered. */
  function leaves(what) { return !isThreads(at().view) && ['later', 'aside', 'done', 'now', 'back', 'trash', 'restore', 'move'].indexOf(what) >= 0 && at().view !== 'from' && at().view !== 'find'; }
  function drop(ids) {
    var d = S.data[S.place];
    if (!d) return;
    ['rows', 'fresh', 'due'].forEach(function (k) { if (d[k]) d[k] = d[k].filter(function (r) { return ids.indexOf(String(r.id)) < 0; }); });
  }
  function doIt(what, ids, extra, said) {
    ids = ids.map(String);
    var single = at().view === 't', payload = { ids: ids.map(Number), do: what, lines: !!BOX[at().view] };
    Object.keys(extra || {}).forEach(function (k) { payload[k] = extra[k]; });
    if (leaves(what)) { drop(ids); }
    S.picked = {}; S.menu = '';
    draw();
    return call('POST', API + '/act', payload).then(function (j) {
      stale();
      count(j.counts);
      if (S.data[S.place]) S.data[S.place].counts = j.counts;
      // Put away: the list it came from is what comes next.
      if (single && ['later', 'aside', 'back', 'trash', 'new'].indexOf(what) >= 0) up(); else load();
      flash((ids.length > 1 ? ids.length + ' conversations: ' + said.charAt(0).toLowerCase() + said.slice(1) : said) + '.', j.was && j.was.length ? function () {
        call('POST', API + '/act', { do: 'undo', was: j.was }).then(function () { stale(); load(); }).catch(function (e) { flash(e.message); });
      } : null);
      return j;
    }).catch(function (e) { load(); flash(e.message); });
  }
  function decide(id, verdict, box, name) {
    var d = S.data[S.place], view = at().view, card = d && d.rows && view === 'people';
    if (card) { d.rows = d.rows.filter(function (p) { return p.id !== id; }); draw(); }
    var payload = { id: id, verdict: verdict };
    if (box) payload.box = box;
    return call('POST', API + '/sender', payload).then(function (j) {
      stale();
      count(j.counts);
      load();
      flash(verdict === 'no' ? name + ' is kept out.' : name + ' is in. Their mail goes to ' + BOX[j.person.box] + '.', function () {
        var w = j.was;
        call('POST', API + '/sender', { id: id, verdict: w.verdict, box: w.box }).then(function () { stale(); load(); }).catch(function (e) { flash(e.message); });
      });
    }).catch(function (e) { load(); flash(e.message); });
  }
  function send(id) {
    var text = (S.drafts[id] || '').trim();
    if (S.sending) return;
    if (!text) { S.empty = id; S.focus = '#rmlR' + id; draw(); return; }
    S.sending = id;
    draw();
    call('POST', API + '/reply', { id: id, text: text }).then(function (j) {
      S.sending = 0;
      delete S.drafts[id];
      S.sent[id] = true;
      S.replying = 0;
      stale();
      if (at().view === 't') S.data[S.place] = Object.assign(j, { any: true });
      count(j.counts);
      draw();
      load();
    }).catch(function (e) { S.sending = 0; draw(); flash(e.message + ' Your words are still here.'); });
  }

  /* ---- the small window: a time, a name, a note, a question ---- */
  function dialog(title, inside, done) {
    var d = $('rmlDialog');
    if (d) d.remove();
    var back = document.activeElement;
    d = document.createElement('dialog');
    d.id = 'rmlDialog';
    d.className = 'rml-dialog';
    d.setAttribute('aria-labelledby', 'rmlDialogTitle');
    d.innerHTML = '<form method="dialog"><header><h3 id="rmlDialogTitle">' + esc(title) + '</h3><button type="button" class="rml-round" data-close aria-label="Close">' + svg('x') + '</button></header>' + inside + '</form>';
    d.addEventListener('click', function (e) {
      var t = e.target.closest ? e.target.closest('[data-close],[data-value]') : null;
      if (e.target === d || (t && t.dataset.close !== undefined)) { d.close(); return; }
      if (t) { d.close(); done(t.dataset.value); }
    });
    d.addEventListener('submit', function (e) {
      e.preventDefault();
      var f = d.querySelector('input,textarea'), v = f ? f.value : '';
      if (f && f.type === 'datetime-local' && !v) { f.focus(); return; }
      d.close();
      done(v);
    });
    d.addEventListener('close', function () { d.remove(); if (back && back.isConnected) back.focus({ preventScroll: true }); });
    ($('rmlView') || document.body).appendChild(d);
    d.showModal();
    var first = d.querySelector('input:not([type="datetime-local"]),textarea');
    if (first) first.focus();
  }
  function askTime(ids) {
    var now = new Date();
    function on(days, h) { var d = new Date(now); d.setDate(d.getDate() + days); d.setHours(h, 0, 0, 0); return d; }
    var toSat = (6 - now.getDay() + 7) % 7 || 7, toMon = (1 - now.getDay() + 7) % 7 || 7;
    var list = [['In three hours', new Date(Math.ceil((now.getTime() + 3 * 36e5) / 9e5) * 9e5)], now.getHours() < 17 && ['This evening', on(0, 18)], ['Tomorrow morning', on(1, 8)],
      toSat > 1 && ['On Saturday', on(toSat, 9)], toMon > 1 && ['On Monday', on(toMon, 8)], ['In a month', on(30, 8)]].filter(Boolean);
    function local(d) { return new Date(d.getTime() - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 16); }
    dialog('When should it come back?', '<div class="rml-times">' + list.map(function (t) { return '<button type="button" data-value="' + t[1].getTime() / 1000 + '"><span>' + t[0] + '</span><time>' + (/^On /.test(t[0]) ? when(t[1].getTime() / 1000, true).replace(/^\S+ /, '') : when(t[1].getTime() / 1000, true)) + '</time></button>'; }).join('') +
      '</div><label for="rmlTime">Or at another time</label><div class="rml-time"><input id="rmlTime" type="datetime-local" min="' + local(now) + '"><button type="submit" class="rml-btn">Remind me then</button></div>', function (v) {
      var t = /^\d+(\.\d+)?$/.test(v) ? Number(v) : new Date(v).getTime() / 1000;
      if (t) doIt('back', ids, { at: t }, 'Comes back ' + when(t, true));
    });
  }
  function askWords(what, t) {
    var name = what === 'rename';
    dialog(name ? 'Rename it, for you only' : 'Note to self', '<label for="rmlWords">' + (name ? 'Your name for it. Empty puts their subject back.' : 'Only you see it, here and in the list.') + '</label>' +
      (name ? '<input id="rmlWords" type="text" maxlength="300" value="' + esc(t.title) + '">' : '<textarea id="rmlWords" rows="4" maxlength="2000">' + esc(t.note) + '</textarea>') +
      '<div><button type="submit" class="rml-btn primary">' + (name ? 'Rename' : 'Keep the note') + '</button></div>', function (v) {
      doIt(what, [t.id], { text: name && v.trim() === t.subject ? '' : v }, name ? 'Renamed' : v.trim() ? 'Note kept' : 'Note taken off');
    });
  }
  function askMerge(ids) {
    var rows = [], d = S.data[S.place];
    ['due', 'fresh', 'rows'].forEach(function (k) { rows = rows.concat((d && d[k]) || []); });
    var longest = rows.filter(function (r) { return ids.indexOf(String(r.id)) >= 0; }).sort(function (x, y) { return y.count - x.count; })[0];
    dialog('Merge ' + ids.length + ' into one?', '<p>They become one conversation here, for you only. This cannot be undone.</p><label for="rmlWords">What to call it</label><input id="rmlWords" type="text" maxlength="300" value="' + esc(longest ? longest.title : '') + '"><div><button type="submit" class="rml-btn primary">Merge them</button></div>',
      function (v) { doIt('merge', ids, { text: v }, 'Merged'); });
  }
  function keys() {
    dialog('Keys', '<dl class="rml-keys">' + [['1 2 3', 'Inbox, Reading, Receipts'], ['J K', 'Down and up the list'], ['Enter', 'Open'], ['X', 'Pick'], ['R', 'Reply'], ['L', 'Reply later'], ['A', 'Set aside'], ['B', 'Remind me'], ['M', 'Mute'], ['T', 'Trash'], ['F', 'Find'], ['U', 'Back to the list']]
      .map(function (k) { return '<div><dt>' + k[0].split(' ').map(function (c) { return '<kbd>' + c + '</kbd>'; }).join(' ') + '</dt><dd>' + k[1] + '</dd></div>'; }).join('') + '</dl>', function () {});
  }

  /** What an action is about: what is picked, or the open conversation. */
  function about() {
    var ids = Object.keys(S.picked), d = S.data[S.place];
    return ids.length ? ids : at().view === 't' && d && d.threads.length ? [String(d.threads[0].id)] : [];
  }
  function perform(what, btn) {
    var d = S.data[S.place], ids = about(), open = d && d.threads && (d.threads.filter(function (t) { return btn && btn.dataset.id ? String(t.id) === btn.dataset.id : true; })[0]);
    if (what === 'reload') { load(); return; }
    if (what === 'up') { up(); return; }
    if (what === 'further') { further(); return; }
    if (what === 'find') { S.q = undefined; S.focus = '#rmlFind'; go('find'); var f = $('rmlFind'); if (f) f.focus(); else S.focus = '#rmlFind'; return; }
    if (what === 'keys') { S.menu = ''; draw(); keys(); return; }
    if (what === 'unreply') { S.replying = 0; S.empty = 0; S.focus = '[data-do="reply"]'; draw(); return; }
    if (what === 'unpick') { S.picked = {}; draw(); return; }
    if (what === 'undo') { var u = S.toast && S.toast.undo; S.toast = null; foot(at(), d); if (u) u(); return; }
    if (what === 'pickaddress') { if (host().settings) host().settings(); return; }
    if (what === 'copy') { if (navigator.clipboard) navigator.clipboard.writeText(d.address).then(function () { flash('Address copied.'); }, function () { flash('The address could not be copied.'); }); return; }
    if (what === 'check') {
      S.checking = true; S.menu = ''; draw();
      call('POST', '/api/settings/rouh-address/check', {}).then(function (j) { S.checking = false; S.checked = j.notice === 'Nothing new.' ? 'No more mail has come.' : j.notice || (j.state === 'off' ? 'Still not on.' : ''); stale(); if (S.checked && (d.state === 'ready' || d.any)) flash(S.checked); load(); })
        .catch(function (e) { S.checking = false; S.checked = e.message; draw(); if (d && d.any) flash(e.message); });
      return;
    }
    if (what === 'reply') { if (!open || open.no_reply) return; S.replying = open.id; S.focus = '#rmlR' + open.id; draw(); return; }
    if (what === 'rename' || what === 'note') { S.menu = ''; draw(); if (open) askWords(what, open); return; }
    if (!ids.length) return;
    if (what === 'together') { go('together/' + ids.slice(0, 20).join(',')); return; }
    if (what === 'back') { S.menu = ''; draw(); askTime(ids); return; }
    if (what === 'merge') { S.menu = ''; draw(); askMerge(ids); return; }
    if (what.indexOf('move-') === 0) { doIt('move', ids, { to: what.slice(5) }, 'Moved to ' + BOX[what.slice(5)]); return; }
    if (SAID[what]) doIt(what, ids, {}, SAID[what]);
  }

  function press(e) {
    var t = e.target.closest('button');
    if (!t || t.disabled) return;
    var d = t.dataset;
    if (d.menu) {
      S.menu = S.menu === d.menu ? '' : d.menu;
      draw();
      var first = document.querySelector('#rmlView .rml-menu button');
      if (S.menu && first) first.focus({ preventScroll: true });
      return;
    }
    if (d.pick) { if (S.picked[d.pick]) delete S.picked[d.pick]; else S.picked[d.pick] = true; S.menu = ''; draw(); return; }
    if (d.decide) { var w = d.decide.split(':'); decide(Number(w[0]), w[1], w[2], d.name || ''); return; }
    if (d.switch) {
      var p = S.data[S.place].person, payload = { id: p.id };
      payload[d.switch] = !p[d.switch];
      p[d.switch] = !p[d.switch];
      S.focus = '[data-switch="' + d.switch + '"]';
      draw();
      call('POST', API + '/sender', payload).then(function () { stale(); }).catch(function (x) { load(); flash(x.message); });
      return;
    }
    if (d.again) {
      var of = S.data[S.place].threads.filter(function (x) { return String(x.id) === d.id; })[0];
      S.drafts[d.id] = of.messages.filter(function (m) { return String(m.id) === d.again; })[0].text;
      S.replying = of.id; S.focus = '#rmlR' + of.id; draw(); return;
    }
    if (d.read) { S.long[d.read] = !S.long[d.read]; draw(); return; }
    if (d.whole) { S.whole[d.whole] = true; go(at().view === 't' ? S.place : 't/' + d.whole, at().view === 't'); return; }
    if (d.go !== undefined) { S.q = undefined; go(d.go); return; }
    if (d.do) perform(d.do, t);
  }

  function wire() {
    var v = $('rmlView');
    if (!v || v.dataset.wired) return;
    v.dataset.wired = '1';
    v.addEventListener('click', function (e) {
      if (e.target.closest('#rmlDialog')) return;
      if (S.menu && !e.target.closest('.rml-has-menu')) { S.menu = ''; draw(); }
      press(e);
    });
    v.addEventListener('input', function (e) {
      if (e.target.dataset.draft) {
        S.drafts[e.target.dataset.draft] = e.target.value;
        grow(e.target);
        if (S.empty) { S.empty = 0; var no = e.target.form.querySelector('[role="alert"]'); if (no) no.remove(); }
      }
      if (e.target.dataset.letter) {
        S.letter[e.target.dataset.letter] = e.target.value;
        if (S.refused) { S.refused = ''; var red = e.target.form.querySelector('[role="alert"]'); if (red) red.remove(); }
        if (e.target.id === 'rmlWtext') grow(e.target); }
      if (e.target.id === 'rmlFind') {
        S.q = e.target.value;
        clearTimeout(S.due);
        S.due = setTimeout(function () { if (at().view === 'find') { S.place = 'find' + (S.q.trim() ? '/' + encodeURIComponent(S.q.trim()) : ''); if (host().address) host().address(S.place, true); load(); } }, 300);
      }
    });
    v.addEventListener('submit', function (e) {
      if (e.target.closest('#rmlDialog')) return;
      e.preventDefault();
      if (e.target.dataset.form === 'reply') send(Number(e.target.dataset.id));
      if (e.target.dataset.form === 'write') post();
    });
    v.addEventListener('keydown', keyed);
  }
  function keyed(e) {
    if (e.target.closest('#rmlDialog')) return;
    var words = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && e.target.dataset.draft) { e.preventDefault(); send(Number(e.target.dataset.draft)); return; }
    if (e.key === 'Escape') {
      var had = S.menu ? '[data-menu="' + S.menu + '"]' : '';
      if (S.menu) { S.menu = ''; S.focus = had; draw(); }
      else if (Object.keys(S.picked).length) { S.picked = {}; draw(); }
      else if (S.replying && words) { S.replying = 0; draw(); var b = $('rmlBody'); if (b) b.focus({ preventScroll: true }); }
      else if (S.place) up();
      else return;
      e.stopPropagation(); e.preventDefault();
      return;
    }
    if (S.menu && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      var all = [].slice.call(document.querySelectorAll('#rmlView .rml-menu button')), i = all.indexOf(document.activeElement);
      e.preventDefault();
      if (all.length) all[(i + (e.key === 'ArrowDown' ? 1 : all.length - 1) + all.length) % all.length].focus();
      return;
    }
    if (words || e.ctrlKey || e.metaKey || e.altKey) return;
    var k = e.key.toLowerCase(), did = true, lines = [].slice.call(document.querySelectorAll('#rmlBody [data-line]')), here = lines.indexOf(document.activeElement);
    var cur = here >= 0 ? lines[here].dataset.line : '';
    if (k === '1') go(''); else if (k === '2') go('reading'); else if (k === '3') go('receipts');
    else if (k === 'j' || k === 'k') { var n = lines[here < 0 ? 0 : Math.max(0, Math.min(lines.length - 1, here + (k === 'j' ? 1 : -1)))]; if (n) n.focus(); }
    else if (k === 'x' && /^\d+$/.test(cur)) { if (S.picked[cur]) delete S.picked[cur]; else S.picked[cur] = true; draw(); }
    else if (k === 'f') perform('find'); else if (k === 'u' && S.place) up();
    else if (k === 'r' && at().view === 't') perform('reply');
    else if ({ l: 1, a: 1, b: 1, m: 1, t: 1 }[k]) {
      if (!about().length && /^\d+$/.test(cur) && at().view !== 'files') S.picked[cur] = true;
      // The next line has the focus once this one is gone.
      var next = lines[here + 1] || lines[here - 1];
      if (next && here >= 0 && k !== 'b') S.focus = '[data-line="' + next.dataset.line + '"]';
      if (about().length) perform({ l: 'later', a: 'aside', b: 'back', m: 'mute', t: 'trash' }[k]); else did = false;
    } else did = false;
    if (did) { e.preventDefault(); e.stopPropagation(); }
  }

  window.RouhRmail = {
    /** The page is on the screen, at a place under /rmail. @param {string} place */
    shown: function (place) { S.shown = true; wire(); S.sent = {}; go(place || '', true); },
    hidden: function () { S.shown = false; S.menu = ''; S.picked = {}; var d = $('rmlDialog'); if (d) d.close(); },
    /** The mail changed on the server: the number, and the open page. @param {number} n */
    moved: function (n) {
      hint(n);
      stale();
      if (S.shown && !$('rmlDialog') && !S.menu && !S.sending) load();
    },
    /** The number beside the name in the menu, from the sidebar's numbers. @param {number} n */
    counted: hint
  };
}());
