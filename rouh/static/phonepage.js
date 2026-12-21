/* Your Rouh, the card "Your Rouh's URL" (`rouh/relay.py`, `rouh/web/relay.py`): Connections, Phone
   until 7 November 2026, when step 141-17 moved it to Your Rouh and Petar's Correction 1 renamed the
   phone address its URL, with an (i) beside the title that says what kind of URL it is.

   The one place a Rouh's URL is: the address the relay gave it at birth, Turn on URL (where the
   chat's setup step "Reach me from my phone" sends the owner), the real state of the line to the
   relay (Connected, Reconnecting, Connecting, Off), this month's traffic beside the fair limit when
   the relay says it, the QR code that signs the owner in on the phone once, and, in a card of its own at the foot of Your
   Rouh, the emergency Close my Rouh to the internet (`drawClose`).

   Change (19 November 2026, Petar: "there should be a "Change/update" link next to my current
   link"): a link beside the address opens an editor in place, the name before the relay's domain
   checked as it is typed (its shape here, whether it is free by rouh.land), Save and Cancel. Saved,
   the card follows the move step by step (rouh.land, the relay's route, the certificate, the check
   from outside) and says when it is done, or that the old address was put back
   (`relay.change_name`).

   One address (7 December 2026, Petar: "we should not have two links and we should always use only
   the new one"): every link the Rouh makes uses the address shown here, and the born name, once a
   name is chosen, is "backup and emergency access", said under the address and never offered to
   share. Before a change the editor says in plain words what it does to the links already sent, and
   Save waits for a tick that says so was read (the server asks for it too).

   Drawn into `#phoneBody` from `/api/settings/phone`, read again every few seconds while it shows
   and the URL is on; Your Rouh (`birthpage.js`) tells it how the Rouh stands with rouh.land
   (`land`), and it tells Your Rouh's headline and tiles what it found. Anatomy tells it when it
   shows and when it is left (`settingsPages` in app/runs.js). */
(function () {
  'use strict';

  var P = { open: false, data: null, busy: false, error: '', link: null, timer: 0, seq: 0, seen: '', info: false, confirmOff: false,
            land: /** @type {{kind: string, admin: boolean, owner: string} | null} */ (null),
            /* Change: the editor, while it is open. */
            edit: /** @type {{value: string, verdict: string, why: string, seq: number, timer: number, held?: any, gone?: boolean} | null} */ (null) };
  var EVERY = 3000;

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  function button(text, cls, act) {
    var b = el('button', 'ctl small' + (cls ? ' ' + cls : ''), text);
    b.type = 'button';
    b.disabled = P.busy;
    b.addEventListener('click', act);
    return b;
  }
  function csrfToken() {
    var found = /(?:^|;\s*)rouh_csrftoken=([^;]+)/.exec(document.cookie || '');
    return found ? decodeURIComponent(found[1]) : '';
  }
  function gb(bytes) {
    var n = bytes / 1e9;
    return (n >= 10 ? Math.round(n) : Math.round(n * 10) / 10) + ' GB';
  }
  function day(at) {
    try {
      return new Date(at * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' });
    } catch (err) { return ''; }
  }
  function clock(at) {
    try {
      return new Date(at * 1000).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
    } catch (err) { return ''; }
  }

  /** @param {string} method @param {string} url @param {Object} [sent] */
  function call(method, url, sent) {
    var seq = ++P.seq;
    if (method === 'POST') { P.busy = true; draw(); }
    return fetch(url, { method: method, credentials: 'same-origin', cache: 'no-store',
                        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
                        body: method === 'POST' ? JSON.stringify(sent || {}) : undefined })
      .then(function (r) {
        if (r.status === 401) { location.href = '/login'; return null; }
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (method === 'POST') P.busy = false;
          if (seq !== P.seq && method === 'GET') return j;
          var error = r.ok ? '' : ((j && j.error) || 'The server said ' + r.status + '.');
          // A look that found nothing new leaves the page as it is (B1).
          var seen = JSON.stringify([j, error]);
          if (method === 'GET' && seen === P.seen) return j;
          P.seen = seen;
          if (j && j.link) P.link = j;
          else if (j && 'state' in j) P.data = j;
          // A sign-in code for an address the card no longer shows is put away.
          if (P.link && P.data && P.data.preferred && P.link.address !== P.data.preferred) P.link = null;
          P.error = error;
          // The editor is never drawn over while the person types in it, but for a name that is moving here
          // from another of their Rouhs (moved on rouh.land): then the card follows the move.
          if (method === 'GET' && P.edit && !(j && j.rename && j.rename.state === 'working')) return j;
          draw();
          return j;
        });
      })
      .catch(function () {
        P.busy = false;
        P.error = 'Rouh could not be reached.';
        draw();
        return null;
      });
  }

  function load() { return call('GET', '/api/settings/phone'); }

  var WORDS = {
    connected: ['Connected', 'yes'],
    reconnecting: ['Reconnecting', 'wait'],
    unreachable: ['Can\u2019t be reached right now', 'no'],
    connecting: ['Connecting', 'wait'],
    off: ['Off', 'no']
  };

  function stateLine(d) {
    var w = WORDS[d.state] || WORDS.off;
    var line = el('p', 'hb-state ph-state ' + d.state);
    line.appendChild(el('span', 'hb-pulse'));
    line.appendChild(el('b', '', w[0]));
    if (d.said) line.appendChild(el('span', 'ph-said', d.said));
    return line;
  }

  /* What Your Rouh says of its connection (`birthpage.js`), which changes what this card offers:
     a free or disconnected Rouh has no URL, a stopped one has it off, a member presses nothing. */
  function land() { return P.land || { kind: '', admin: true, owner: '' }; }
  function say(text, undo) { if (window.RouhBirth && window.RouhBirth.toast) window.RouhBirth.toast(text, undo); }
  function help(text) { return el('p', 'settings-help', text); }

  function draw() {
    var body = $('phoneBody');
    if (!body || !P.open) return;
    var d = P.data;
    var L = land();
    var page = el('div', 'hb-page yr-url');
    if (P.error) page.appendChild(el('p', 'hb-say bad', P.error));
    if (!d) {
      if (!P.error) page.appendChild(el('p', 'hb-empty', 'Reading…'));
      body.replaceChildren(page);
      tell();
      return;
    }
    var admin = d.admin && L.admin !== false;
    if (!d.relay) {
      page.appendChild(el('p', 'hb-empty', 'This installation has no relay, so it has no URL.'));
    } else if (L.kind === 'free' || L.kind === 'code' || L.kind === 'disconnected' || d.connected_choice === false && !d.hostname) {
      var none = el('div', 'yr-empty');
      none.appendChild(el('p', '', L.kind === 'disconnected'
        ? 'No URL while disconnected. It waits for this Rouh, and comes back when it connects again.'
        : 'No URL yet. It comes with connecting to rouh.land, above.'));
      none.appendChild(help(L.kind === 'disconnected' ? 'Nothing is open to the internet while it is disconnected.'
        : 'This ' + (d.independent || 'Independent Rouh') + ' opens nothing to the internet.'));
      page.appendChild(none);
    } else if (!d.hostname) {
      page.appendChild(el('p', 'hb-empty', d.pending || 'Its URL has not come from ' + d.service + ' yet.'));
      if (d.claim_error) page.appendChild(el('p', 'hb-say bad', d.claim_error));
      if (admin) {
        var again = el('div', 'hb-actions');
        again.id = 'phoneAskUrl';
        again.appendChild(button(d.connected_choice ? 'Ask for it again' : 'Get its URL',
          d.connected_choice ? '' : 'primary', function () { call('POST', '/api/settings/phone/claim'); }));
        page.appendChild(again);
        page.appendChild(help('Nothing is open to the internet until you then turn it on.'));
      }
    } else if (d.removed) {
      // Removed from the owner's account on rouh.land: no address answers, so none is shown.
      P.edit = null;
      page.appendChild(el('p', 'hb-say bad', d.removed));
    } else {
      var shown = d.preferred || d.address;
      var mv = d.rename && d.rename.state === 'working';
      if (P.edit && (!admin || !d.on || mv)) P.edit = null;
      if (P.edit) {
        page.appendChild(editor(d));
      } else {
        var addr = el('p', 'ph-address');
        if (mv) {
          // While it moves, the address is the one it is moving to, not yet a link; the backup address
          // that answers meanwhile is said under it, never shown as the one to use.
          addr.appendChild(el('span', '', d.rename.to));
        } else {
          var a = el('a', '', bare(shown));
          a.href = shown;
          a.target = '_blank';
          a.rel = 'noopener';
          addr.appendChild(a);
        }
        if (admin && d.on && !mv && L.kind !== 'stopped') {
          var ch = el('button', 'ph-change', 'Change');
          ch.type = 'button';
          ch.id = 'phChange';
          ch.setAttribute('aria-label', 'Change your Rouh’s URL');
          ch.disabled = P.busy;
          ch.addEventListener('click', openEditor);
          addr.appendChild(ch);
        }
        page.appendChild(addr);
        page.appendChild(sharedLine(d));
        if (d.address) page.appendChild(backupLine(d));
      }
      if (d.rename && !(P.edit && d.rename.state !== 'working')) page.appendChild(moving(d));
      if (L.kind === 'stopped') {
        var off = el('p', 'hb-state ph-state off');
        off.appendChild(el('span', 'hb-pulse'));
        off.appendChild(el('b', '', 'Off'));
        off.appendChild(el('span', 'ph-said', 'while rouh.land has stopped this Rouh.'));
        page.appendChild(off);
        body.replaceChildren(page);
        tell();
        return;
      }
      page.appendChild(stateLine(d));
      if (!d.on && d.off && d.off.said) page.appendChild(el('p', 'hb-say bad', d.off.said));
      if (d.on && d.checked && !d.checked.ok && d.checked.error) {
        page.appendChild(el('p', 'hb-say bad', 'Checked from outside at ' + clock(d.checked.at) + ': ' + d.checked.error + '.'));
      }
      if (d.on && d.limit_bytes && d.usage) {
        var used = el('div', 'ph-usage');
        used.appendChild(el('span', '', 'This month ' + gb(d.usage.bytes) + ' of ' + gb(d.limit_bytes)
          + (d.usage.slowed ? ', slowed until the month ends' : '')));
        var bar = el('span', 'ph-bar');
        var fill = el('span', 'ph-fill' + (d.usage.slowed ? ' slowed' : ''));
        fill.style.width = Math.min(100, Math.round(100 * d.usage.bytes / d.limit_bytes)) + '%';
        bar.appendChild(fill);
        used.appendChild(bar);
        page.appendChild(used);
      }
      if (!admin) {
        page.appendChild(el('p', 'yr-member', 'Only ' + (L.owner || 'its owner') + ', who owns this Rouh, can change this.'));
      } else {
        var acts = el('div', 'hb-actions');
        if (!d.on) {
          acts.appendChild(button('Turn on URL', 'primary', function () {
            P.link = null;
            call('POST', '/api/settings/phone/on').then(function (j) {
              if (j && !j.error) say('URL on.');
              tick();
            });
          }));
        } else {
          // Nothing that closes the address sits here, beside what people press every day: Petar, 10 December
          // 2026, after a Turn off beside Show sign-in code took an address offline unnoticed. Closing it is the
          // emergency card at the foot of Your Rouh (`drawClose`).
          if (d.state === 'connected' && !P.edit) {
            acts.appendChild(button(P.link ? 'New sign-in code' : 'Show sign-in code', 'primary', function () {
              call('POST', '/api/settings/phone/signin');
            }));
          }
        }
        if (!P.edit) page.appendChild(acts);
        if (!d.on) page.appendChild(help('Turning it on lets your phone open this Rouh from anywhere. Only people who sign in can use it. Nothing is open to the internet until then.'));
      }
      if (d.on && P.link && d.state === 'connected') page.appendChild(qrCard(P.link));
      if (d.certificate && d.certificate.until) {
        var info = el('details', 'info ph-info');
        info.open = P.info;
        info.addEventListener('toggle', function () { P.info = info.open; });
        info.appendChild(el('summary', '', 'Locked end to end'));
        info.appendChild(el('p', 'hb-note', 'Locked with its own certificate, good until ' + day(d.certificate.until)
          + '. rouh.land’s relay passes it on by its name and never sees what is in it.'
          + (d.on && d.checked && d.checked.ok ? ' Checked from outside at ' + clock(d.checked.at) + '.' : '')));
        page.appendChild(info);
      } else if (d.on && d.certificate && d.certificate.error) {
        page.appendChild(el('p', 'hb-say bad', 'No certificate yet: ' + d.certificate.error));
      }
    }
    body.replaceChildren(page);
    drawClose(d, admin);
    tell();
  }

  /* The one way to close the address, for an emergency (a lost phone, a suspected break-in): a card of
     its own at the foot of Your Rouh, never beside an everyday button, asking first and saying what it
     does. Shown only to an administrator while the address is open. */
  function drawClose(d, admin) {
    var card = $('yrClose'), box = $('phoneClose');
    if (!card || !box) return;
    var show = !!(d && d.relay && d.hostname && d.on && admin);
    card.hidden = !show;
    if (!show) { P.confirmOff = false; box.replaceChildren(); return; }
    var page = el('div', 'hb-page');
    page.appendChild(el('p', 'hb-note', 'For an emergency, such as a lost phone or a suspected break-in. It closes your Rouh\u2019s URL at once: '
      + 'every phone signed in and every link you sent stop reaching it. Rouh keeps working on this computer, you are told on your phone, '
      + 'and you open it again with Turn on URL above.'));
    var acts = el('div', 'hb-actions');
    if (!P.confirmOff) {
      acts.appendChild(button('Close my Rouh to the internet\u2026', 'yr-quiet', function () { P.confirmOff = true; draw(); }));
    } else {
      page.appendChild(el('p', 'hb-say bad', 'Close ' + (d.current || d.hostname) + ' now? Nobody can reach your Rouh from outside until you turn it on again.'));
      acts.appendChild(button('Close it now', 'danger', function () {
        P.confirmOff = false;
        P.link = null;
        call('POST', '/api/settings/phone/off').then(function (j) {
          if (j && !j.error) say('Closed to the internet. Turn on URL opens it again.');
        });
      }));
      acts.appendChild(button('Keep it open', 'yr-quiet', function () { P.confirmOff = false; draw(); }));
    }
    page.appendChild(acts);
    box.replaceChildren(page);
  }

  /** A whole address as it is read: no scheme. @param {string} u */
  function bare(u) { return String(u || '').replace(/^https?:\/\//, ''); }

  /* Under the address (Petar, 7 December 2026): every link the Rouh makes uses this address, and the
     born name, once another is chosen, is only for backup and emergencies (`relay.share_address`,
     `relay.backup_address`). */
  /** @param {any} d */
  function sharedLine(d) {
    var p = el('p', 'settings-help ph-shared');
    p.id = 'phShared';
    if (d.rename && d.rename.state === 'working') {
      // Between the old name, gone at once, and the new one, not ready yet: the backup address answers.
      p.textContent = 'While it moves, your Rouh answers at its backup address. Links you share use ' + d.rename.to + ' once it is ready.';
      return p;
    }
    p.textContent = 'Every link you share uses this address.';
    return p;
  }

  /* Backup address (Petar, 7 December 2026): the born address, by that name, one press away. Nobody
     is expected to remember it; it is listed here, on the rouh.land account page and in the letter
     rouh.land sends when the Rouh is born. */
  /** @param {any} d */
  function backupLine(d) {
    var box = el('div', 'ph-backup');
    box.id = 'phBackup';
    box.appendChild(el('span', 'ph-backup-l', 'Backup address'));
    // In this tab: pressed, the page goes there at once (signed in by the round trip, `/phone/hop`).
    var a = el('a', '', bare(d.address));
    a.href = d.address;
    box.appendChild(a);
    box.appendChild(el('p', 'settings-help', d.backup
      ? 'For when your address is not working. Don’t share it. It is also on your rouh.land account.'
      : 'Your address is also your backup until you choose a name with Change. It is also on your rouh.land account.'));
    return box;
  }

  /** "today at 14:05", "tomorrow at 09:30", on this browser's clock. @param {number} at */
  function when(at) {
    var t = new Date(at * 1000), now = new Date();
    var morrow = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
    var dayWord = t.toDateString() === now.toDateString() ? 'today'
      : t.toDateString() === morrow.toDateString() ? 'tomorrow'
      : 'on ' + t.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
    return dayWord + ' at ' + clock(at);
  }

  /** How many changes are left today, or when the next is allowed. @param {any} d */
  function changesLine(d) {
    var c = d.changes || { left: 1, limit: 2, days: 15, next_at: 0 };
    var p = el('p', 'ph-limit' + (c.left ? '' : ' none'));
    p.id = 'phLimit';
    p.textContent = c.left
      ? 'You can change your address ' + c.limit + ' times in any ' + (c.days || 15) + ' days. '
        + (c.left === c.limit ? 'Both are left.' : (c.left === 1 ? 'One is left' : c.left + ' are left')
          + (c.back_at ? '; another comes back ' + when(c.back_at) + '.' : '.'))
      : 'You have changed your address ' + c.limit + ' times in the last ' + (c.days || 15) + ' days. You can change it again ' + when(c.next_at) + '.';
    return p;
  }
  function noneLeft() { var c = P.data && P.data.changes; return !!(c && c.left === 0); }

  /* --- Change --------------------------------------------------------------------------------- */

  /** The part before the relay's domain, as rouh.land reads what was typed. @param {string} v */
  function plain(v) {
    v = String(v || '').trim().toLowerCase();
    var dom = '.' + ((P.data && P.data.domain) || 'rouh.is');
    if (v.slice(-dom.length) === dom) v = v.slice(0, -dom.length);
    return v.replace(/[\s_]+/g, '-').replace(/[^a-z0-9-]/g, '');
  }
  function label(host) { return String(host || '').split('.')[0]; }
  /** What is wrong with a name's shape, or ''. rouh.land holds names to 3 to 30 characters. */
  function shape(n) {
    if (!n) return '';
    if (n.length < 3 || n.length > 30) return 'Use 3 to 30 letters, digits or dashes.';
    if (/^-|-$/.test(n) || n.indexOf('--') >= 0) return 'A name cannot start or end with a dash, or have two dashes together.';
    if (!/[a-z]/.test(n)) return 'A name needs at least one letter.';
    return '';
  }

  function openEditor() {
    var d = P.data;
    if (!d) return;
    P.edit = { value: label(d.current || d.hostname), verdict: 'same', why: 'That is your address now.', seq: 0, timer: 0 };
    draw();
    var input = /** @type {HTMLInputElement | null} */ ($('phNewName'));
    if (input) { input.focus(); input.select(); }
  }
  function closeEditor() {
    if (!P.edit) return;
    clearTimeout(P.edit.timer);
    P.edit = null;
    draw();
    var ch = $('phChange');
    if (ch) ch.focus();
  }

  /** Looks the name up: its shape here, at once; whether it is free by rouh.land, after a pause. */
  function judge() {
    var E = P.edit, d = P.data;
    if (!E || !d) return;
    clearTimeout(E.timer);
    var n = plain(E.value);
    var seq = ++E.seq;
    if (!n) { E.verdict = 'empty'; E.why = 'Type the name you want before .' + d.domain + '.'; return verdict(); }
    if (n === label(d.current || d.hostname)) { E.verdict = 'same'; E.why = 'That is your address now.'; return verdict(); }
    var bad = shape(n);
    if (bad) { E.verdict = 'bad'; E.why = bad; return verdict(); }
    if (n === label(d.hostname)) {
      E.verdict = 'ok'; E.why = 'The address it was born with. Save to go back to it.';
      return verdict();
    }
    E.verdict = 'checking'; E.why = 'Checking ' + n + '.' + d.domain + '…';
    verdict();
    E.timer = setTimeout(function () {
      fetch('/api/settings/phone/name?name=' + encodeURIComponent(n), { credentials: 'same-origin', cache: 'no-store' })
        .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return [r.ok, j]; }); })
        .then(function (got) {
          if (!P.edit || seq !== P.edit.seq) return;
          var j = got[1] || {};
          if (!got[0]) { P.edit.verdict = 'error'; P.edit.why = 'Could not check it: ' + (j.error || 'rouh.land did not answer') ; }
          else if (j.yours && j.name !== label(d.current || d.hostname)) { load(); return; }
          else if (j.held_by) { P.edit.verdict = 'held'; P.edit.held = j.held_by; P.edit.why = j.why; }
          else if (j.available) { P.edit.verdict = 'ok'; P.edit.why = (j.name || n) + '.' + d.domain + ' is available.'; }
          else { P.edit.verdict = 'bad'; P.edit.why = j.why || 'That name is not available.'; }
          verdict();
        })
        .catch(function () {
          if (!P.edit || seq !== P.edit.seq) return;
          P.edit.verdict = 'error'; P.edit.why = 'Could not check it: Rouh could not be reached.';
          verdict();
        });
    }, 350);
  }

  var MARKS = {
    ok: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8.5l3.2 3L13 4.5"/></svg>',
    bad: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>',
    wait: '<span class="ph-spin" aria-hidden="true"></span>',
    dot: '<span class="ph-hollow" aria-hidden="true"></span>'
  };

  /** "3 days ago", "10 minutes ago". @param {number} at */
  function ago(at) {
    var m = Math.max(0, Math.round((Date.now() / 1000 - at) / 60));
    var n = m < 60 ? m : m < 1440 ? Math.round(m / 60) : Math.round(m / 1440);
    var unit = m < 60 ? 'minute' : m < 1440 ? 'hour' : 'day';
    return m < 2 ? 'a moment ago' : n + ' ' + unit + (n === 1 ? '' : 's') + ' ago';
  }

  /* A name another of the owner's own Rouhs has (rouh.land says which only to their Rouhs): which one,
     when it was last heard from, and the page on rouh.land that moves the name here. */
  /** @param {any} h */
  function heldLine(h) {
    var E = /** @type {{gone?: boolean}} */ (P.edit || {});
    var GONE = 'Finish in the rouh.land tab. The name then comes here by itself.';
    var box = el('span', '', h.name + ', another of your Rouhs, has ' + plain(P.edit ? P.edit.value : '') + '. '
      + (h.seen ? 'It was last heard from ' + ago(h.seen) + '.' : 'It has not been heard from.'));
    if (h.move && !noneLeft()) {
      box.appendChild(document.createTextNode(' '));
      var a = el('a', 'ph-take', 'Move it here, on rouh.land');
      a.id = 'phTake';
      a.href = h.move;
      a.target = '_blank';
      a.rel = 'noopener';
      a.setAttribute('aria-label', 'Move it here, on rouh.land in a new tab');
      // The press opens another tab, so this one says what goes on.
      a.addEventListener('click', function () {
        E.gone = true;
        next.textContent = GONE;
      });
      box.appendChild(a);
      var next = el('span', '', E.gone ? GONE : '');
      next.setAttribute('role', 'status');
      box.appendChild(next);
    }
    return box;
  }
  // Back from rouh.land: the name is looked at again, and set up here if it was moved.
  window.addEventListener('focus', function () { if (P.open && P.edit && P.edit.verdict === 'held') judge(); });

  /** The line under the field, and Save on or off, changed in place so typing is never interrupted. */
  function verdict() {
    var E = P.edit, line = $('phVerdict'), save = /** @type {HTMLButtonElement | null} */ ($('phSave'));
    if (!E || !line) return;
    var v = E.verdict;
    // No change left in the window: a good name is not offered as if Save would take it (`changesLine`).
    var held = v === 'ok' && noneLeft();
    if (held) {
      line.className = 'ph-verdict wait';
      line.innerHTML = '';
      line.appendChild(el('span', '', 'You can save this once a change is allowed again, below.'));
      if (save) save.disabled = true;
      return;
    }
    line.className = 'ph-verdict ' + (v === 'ok' ? 'ok' : v === 'bad' || v === 'error' ? 'bad' : 'wait');
    line.innerHTML = v === 'ok' ? MARKS.ok : v === 'bad' || v === 'error' ? MARKS.bad : v === 'checking' ? MARKS.wait : '';
    line.appendChild(v === 'held' && E.held ? heldLine(E.held) : el('span', '', E.why));
    if (save) save.disabled = P.busy || v !== 'ok' || noneLeft() || !confirmed();
    // What a change does is said only for a name that can be taken here.
    var other = v === 'held', limit = $('phLimit'), warn = $('phOld');
    if (limit) limit.style.display = other && !noneLeft() ? 'none' : '';
    if (warn) warn.style.display = other ? 'none' : '';
    // Why Change address is off when only the tick is missing.
    var need = $('phNeed');
    if (need) need.hidden = !(v === 'ok' && !noneLeft() && !confirmed());
  }

  /** Whether the tick under the warning is on, or there is none to tick (nothing sent can break). */
  function confirmed() {
    var box = /** @type {HTMLInputElement | null} */ ($('phConfirm'));
    return !box || box.checked;
  }

  /* What a change does to the links already sent, in plain words, before Save (Petar, 7 December
     2026: "If someone changes the url, they should be warned that all their shares will be void
     effective immediately"). The links' paths never change, only the name in front of them. */
  /** @param {any} d */
  function warning(d) {
    var cur = d.current || d.hostname;
    var c = d.changes || { left: 2, limit: 2, days: 15, held_days: 30 };
    var box = el('div', 'ph-warn');
    box.id = 'phOld';
    var list = el('ul', 'ph-warn-list');
    /** @param {Array<string | Node>} parts */
    function item(parts) {
      var li = el('li');
      parts.forEach(function (x) { li.appendChild(typeof x === 'string' ? document.createTextNode(x) : x); });
      list.appendChild(li);
    }
    var breaks = !!(d.chosen && cur === d.chosen);
    if (breaks) {
      box.appendChild(el('p', 'ph-warn-h', 'Before you change it'));
      item(['Every link you’ve sent on ', el('b', '', cur), ' stops working at once: shared pages, tasks, connect links, all of them. Nothing forwards them.']);
      item(['Each link works again with the new address in place of ', el('b', '', cur), ', so you’ll need to send them again.']);
      item(['Phones and bookmarks that use ', el('b', '', cur), ' need the new address too.']);
      item([cur + ' is kept for you for ' + (c.held_days || 30) + ' days, so nobody else can take it.']);
    } else {
      box.appendChild(el('p', 'ph-warn-h', 'What changes'));
      item(['Every link Rouh makes from now on uses the new address.']);
      item(['Links you’ve already sent on ', el('b', '', cur), ' keep working: it stays as backup and emergency access.']);
    }
    // The limit's numbers are the line under the form (`changesLine`); this says only when a change counts.
    item(['It counts toward the limit above only once the new address is working.']);
    box.appendChild(list);
    if (breaks) {
      var ok = el('label', 'ph-confirm');
      var tick = /** @type {HTMLInputElement} */ (el('input'));
      tick.type = 'checkbox';
      tick.id = 'phConfirm';
      ok.appendChild(tick);
      ok.appendChild(el('span', '', 'I understand that links I’ve sent on ' + cur + ' stop working now.'));
      box.appendChild(ok);
    }
    return box;
  }

  /** @param {any} d */
  function editor(d) {
    var E = /** @type {{value: string, verdict: string, why: string, seq: number, timer: number, gone?: boolean}} */ (P.edit);
    var f = el('form', 'ph-edit');
    f.setAttribute('novalidate', '');
    f.appendChild(el('label', 'ph-edit-l', 'New address')).setAttribute('for', 'phNewName');
    var field = el('div', 'ph-field');
    var input = /** @type {HTMLInputElement} */ (el('input'));
    input.id = 'phNewName';
    input.type = 'text';
    input.value = E.value;
    input.autocomplete = 'off';
    input.spellcheck = false;
    input.setAttribute('autocapitalize', 'none');
    input.setAttribute('maxlength', '40');
    input.setAttribute('aria-describedby', 'phVerdict phLimit phOld');
    input.addEventListener('input', function () {
      var at = input.selectionStart, before = input.value;
      var low = before.toLowerCase().replace(/[\s_]/g, '-');
      if (low !== before) { input.value = low; try { input.setSelectionRange(at, at); } catch (err) { /* */ } }
      E.value = input.value;
      E.gone = false;
      judge();
    });
    field.appendChild(input);
    field.appendChild(el('span', 'ph-suffix', '.' + d.domain));
    f.appendChild(field);
    var line = el('p', 'ph-verdict wait');
    line.id = 'phVerdict';
    line.setAttribute('aria-live', 'polite');
    f.appendChild(line);
    // How many changes are left, right under the name and above the warning, so it is seen
    // before anything else (a phone's tester found it below the fold, 21 December 2026).
    f.appendChild(changesLine(d));
    f.appendChild(warning(d));
    var need = el('p', 'ph-need');
    need.id = 'phNeed';
    need.hidden = true;
    need.textContent = 'Tick the box above to change it.';
    f.appendChild(need);
    var acts = el('div', 'hb-actions');
    var save = /** @type {HTMLButtonElement} */ (el('button', 'ctl small primary', 'Change address'));
    save.type = 'submit';
    save.id = 'phSave';
    acts.appendChild(save);
    acts.appendChild(button('Cancel', 'yr-quiet', closeEditor));
    f.appendChild(acts);
    f.addEventListener('change', function (e) {
      if (e.target && /** @type {HTMLElement} */ (e.target).id === 'phConfirm') verdict();
    });
    f.addEventListener('submit', function (e) {
      e.preventDefault();
      if (!P.edit || P.edit.verdict !== 'ok' || P.busy || !confirmed()) return;
      var n = plain(P.edit.value);
      clearTimeout(P.edit.timer);
      P.edit = null;
      call('POST', '/api/settings/phone/name', { name: n, confirm: true }).then(function (j) {
        // This page was on the name just given up, which stops at once: on, signed in, at the born address.
        if (j && !j.error && j.go) { location.href = j.go; return; }
        if (j && j.error) {
          // Refused before anything moved: the editor comes back with the reason.
          P.edit = { value: n, verdict: 'bad', why: j.error, seq: 0, timer: 0 };
          P.error = '';
          draw();
          verdict();
          var again = /** @type {HTMLInputElement | null} */ ($('phNewName'));
          if (again) again.focus();
        }
      });
    });
    f.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closeEditor(); }
    });
    setTimeout(verdict, 0);
    return f;
  }

  /** The move on its way, or how it ended: under the address. @param {any} d */
  function moving(d) {
    var R = d.rename;
    var box = el('div', 'ph-move ' + R.state);
    box.setAttribute('role', 'status');
    if (R.state === 'working') {
      var head = el('p', 'ph-move-h');
      head.appendChild(document.createTextNode('Moving to '));
      head.appendChild(el('b', '', R.to));
      box.appendChild(head);
      var list = el('ol', 'ph-steps');
      R.steps.forEach(function (/** @type {{words: string, state: string}} */ s) {
        var li = el('li', 'ph-step ' + s.state);
        var mark = el('span', 'ph-mark');
        mark.innerHTML = s.state === 'done' ? MARKS.ok : s.state === 'failed' ? MARKS.bad : s.state === 'working' ? MARKS.wait : MARKS.dot;
        li.appendChild(mark);
        li.appendChild(el('span', '', s.words));
        li.appendChild(el('span', 'ph-sr', s.state === 'done' ? ', done' : s.state === 'working' ? ', on its way' : ', waiting'));
        list.appendChild(li);
      });
      box.appendChild(list);
      // What the move will cost, said while it moves: only a name that works is counted (21 December 2026).
      var c = d.changes || { left: 2, limit: 2 };
      var after = Math.max(0, (c.left || 0) - 1);
      box.appendChild(el('p', 'hb-note', 'Usually under a minute. If it is not working by ' + clock(R.until) + ', '
        + (R.back_to || d.hostname) + ' is put back by itself, so you always have an address that works. '
        + 'It counts as one of your ' + c.limit + ' changes only once it works, which leaves '
        + (after === 0 ? 'none' : after === 1 ? 'one' : String(after)) + '.'));
      if (R.detail) {
        var more = el('details', 'info ph-info');
        more.appendChild(el('summary', '', 'Show details'));
        more.appendChild(el('p', 'hb-note', R.detail));
        box.appendChild(more);
      }
      return box;
    }
    var said = el('p', 'hb-say' + (R.state === 'done' ? ' ph-done' : ' bad'));
    said.appendChild(el('span', 'ph-mark', '')).innerHTML = R.state === 'done' ? MARKS.ok : MARKS.bad;
    said.appendChild(el('span', '', R.said));
    box.appendChild(said);
    if (R.state === 'done') box.appendChild(changesLine(d));
    if (R.state === 'done' && R.from && (d.addresses || []).indexOf(R.from) < 0) {
      box.appendChild(el('p', 'hb-note', R.from + ' no longer works, and nothing forwards from it. Send the links you shared on it again, '
        + 'with ' + R.from + ' changed to ' + R.to + ' in each. Show sign-in code signs a phone in on the new address.'));
    }
    var acts = el('div', 'hb-actions');
    var to = d.share || d.preferred;
    if (R.state === 'done' && to && bare(to) !== location.host) {
      // This browser is still on the backup address: one press, signed in, to the new one.
      acts.appendChild(button('Open ' + bare(to), 'primary', moveTo));
    }
    acts.appendChild(button('OK', 'yr-quiet', function () { call('POST', '/api/settings/phone/name', { do: 'seen' }); }));
    box.appendChild(acts);
    return box;
  }

  /** This browser, signed in, to the Rouh's address, back on this card (`/phone/in` with a code). */
  function moveTo() {
    fetch('/api/settings/phone/signin', { method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
      body: JSON.stringify({ purpose: 'open' }) })
      .then(function (r) { return r.json().catch(function () { return {}; }); })
      .then(function (j) {
        if (j && j.link) location.href = j.link + '&next=' + encodeURIComponent('/anatomy/your-rouh');
        else { P.error = (j && j.error) || 'Could not open the new address.'; draw(); }
      })
      .catch(function () { P.error = 'Rouh could not be reached.'; draw(); });
  }

  /* Your Rouh's headline and URL tile follow this card. */
  function tell() { if (window.RouhBirth && window.RouhBirth.phone) window.RouhBirth.phone(P.data); }

  /* The (i) beside "Your Rouh's URL" (Correction 1 of 141-17): a small popover that says what kind
     of URL this is and what the relay is. It closes on Escape (focus back on the (i)), a click or
     tap outside it, or the (i) again. */
  (function info() {
    var ib = $('yrUrlInfoBtn'), pop = $('yrUrlInfo');
    if (!ib || !pop) return;
    function setOpen(o) {
      pop.hidden = !o;
      ib.setAttribute('aria-expanded', o ? 'true' : 'false');
      // Opened low on a phone's screen, it is brought up whole rather than left under the fold.
      if (o && pop.scrollIntoView) pop.scrollIntoView({ block: 'nearest' });
    }
    ib.addEventListener('click', function (e) { e.stopPropagation(); setOpen(pop.hidden); });
    document.addEventListener('click', function (e) {
      var t = /** @type {Node} */ (e.target);
      if (!pop.hidden && !pop.contains(t) && !ib.contains(t)) setOpen(false);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !pop.hidden) { e.stopPropagation(); setOpen(false); ib.focus(); }
    }, true);
  }());

  function qrCard(link) {
    var box = el('div', 'ph-qr');
    var pic = el('div', 'ph-qr-pic');
    pic.setAttribute('role', 'img');
    pic.setAttribute('aria-label', 'QR code that signs you in on your phone');
    pic.innerHTML = link.qr;
    box.appendChild(pic);
    var words = el('div', 'ph-qr-words');
    words.appendChild(el('p', '', 'Scan it with your phone\'s camera. It signs you in once, for ten minutes, until '
      + clock(link.until) + '.'));
    words.appendChild(el('p', 'hb-note', 'Then use Share, Add to Home Screen, to keep it like an app.'));
    box.appendChild(words);
    return box;
  }

  function tick() {
    clearTimeout(P.timer);
    if (!P.open) return;
    P.timer = setTimeout(function () {
      if (!P.open) return;
      var on = P.data && P.data.on;
      (on ? load() : Promise.resolve()).then(tick);
    }, EVERY);
  }

  function shownNow() {
    if (P.open) return;
    P.open = true;
    P.error = '';
    P.seen = '';
    draw();
    load().then(tick);
  }

  function hiddenNow() {
    P.open = false;
    P.link = null;
    clearTimeout(P.timer);
    var pop = $('yrUrlInfo'), ib = $('yrUrlInfoBtn');
    if (pop) pop.hidden = true;
    if (ib) ib.setAttribute('aria-expanded', 'false');
  }

  /** Your Rouh's connection, as birthpage.js reads it. @param {{kind: string, admin: boolean, owner: string}} L */
  function landNow(L) {
    var before = JSON.stringify(P.land);
    P.land = L;
    if (before !== JSON.stringify(L)) draw();
  }

  window.RouhPhone = { shown: shownNow, hidden: hiddenNow, reload: load, land: landNow };
}());
