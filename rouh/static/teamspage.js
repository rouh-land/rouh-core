/* Settings, Connections, Microsoft Teams, at /anatomy/connections/teams (`rouh/teams.py`, `rouh/web/teams.py`).

   Petar, 5 December 2026: "can you integrate microsoft teams? I hear other agents have official
   integrations/plugins. I want rouh to be able to connect too".

   Two cards (designs/teams/). Your connection first: a headline sentence that says whether Teams is
   connected and as whom, what it reaches, a permission still waiting for an administrator's
   consent with the way to give it, what Rouh does with Teams, and one primary button (Connect,
   Connect again or Check now) with Disconnect beside it. Then the Microsoft app: until it is set,
   the four steps in the Microsoft Entra admin center with every value to paste and a Copy beside
   each, and the three fields Microsoft names the same way; once set, what is kept, with Change and
   Remove, and the steps folded. The client secret leaves the page in the one request that saves it.

   A section of Anatomy, drawn into `#teamsBody` from `/api/settings/teams`. Anatomy tells it when
   it shows and when it is left (`settingsPages` in app/runs.js). */
(function () {
  'use strict';

  var S = { open: false, data: null, busy: false, busyText: '', error: '', said: '', seq: 0, editing: false,
            changing: false, fromMs: false, typed: null };

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  /* Each kind of button its own hold-for-help entry (`rouh/hold_help.json`). */
  var HELP = /** @type {Record<string, string>} */ ({ 'Check now': 'd-teams-check', 'Disconnect': 'd-teams-disconnect',
    'Change': 'd-teams-change', 'Remove': 'd-teams-remove', 'Cancel': 'd-teams-cancel' });
  function button(text, cls, act, title) {
    var b = el('button', 'tms-btn' + (cls ? ' ' + cls : ''), text);
    b.type = 'button';
    if (title) b.title = title;
    if (HELP[text]) b.dataset.help = HELP[text];
    b.disabled = S.busy;
    b.addEventListener('click', act);
    return b;
  }
  function csrfToken() {
    var found = /(?:^|;\s*)rouh_csrftoken=([^;]+)/.exec(document.cookie || '');
    return found ? decodeURIComponent(found[1]) : '';
  }
  function deviceZone() {
    try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (err) { return ''; }
  }
  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }

  function call(method, url, body) {
    var seq = ++S.seq;
    if (method === 'POST') { S.busy = true; draw(); }
    return fetch(url, { method: method, credentials: 'same-origin', cache: 'no-store',
                        headers: { 'Content-Type': 'application/json', 'X-Time-Zone': deviceZone(),
                                   'X-CSRFToken': csrfToken() },
                        body: method === 'POST' ? JSON.stringify(body || {}) : undefined })
      .then(function (r) {
        if (r.status === 401) { location.href = '/login'; return null; }
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (method === 'POST') S.busy = false;
          if (seq !== S.seq && method === 'GET') return j;
          var same = method === 'GET' && r.ok && S.data && !S.error && JSON.stringify(S.data) === JSON.stringify(j);
          if (j && 'connected' in j) S.data = j;
          if (same) return j;
          if (r.ok) {
            // What the way back from Microsoft said stays until something is pressed here.
            if (method === 'POST' || !S.fromMs) S.error = '';
            if (j && j.said) S.said = j.said;
            if (method === 'POST') { S.editing = false; S.changing = false; S.typed = null; }
          } else {
            S.error = (j && j.error) || 'The server said ' + r.status + '.';
          }
          draw();
          return j;
        });
      })
      .catch(function () {
        if (method === 'POST') S.busy = false;
        S.error = 'Rouh could not be reached. Check the connection and try again.';
        draw();
      });
  }
  function load() { return call('GET', '/api/settings/teams'); }
  function post(url, body, busyText) {
    S.said = ''; S.error = ''; S.fromMs = false; S.busyText = busyText || '';
    return call('POST', url, body);
  }

  /* What the way back from Microsoft said (`?teams=said|error&say=...`), shown once and taken out
     of the address, so a reload does not say it again. */
  function takeReturn() {
    var q;
    try { q = new URLSearchParams(location.search); } catch (err) { return; }
    var kind = q.get('teams');
    if (!kind) return;
    var say = q.get('say') || '';
    if (kind === 'error') { S.error = say; S.said = ''; } else { S.said = say; S.error = ''; }
    S.fromMs = true;
    q.delete('teams'); q.delete('say');
    var rest = q.toString();
    try { history.replaceState(history.state, '', location.pathname + (rest ? '?' + rest : '') + location.hash); }
    catch (err) { /* the address keeps it; nothing else depends on it */ }
  }

  /* ---- copying a value ---- */

  function copyButton(value, label) {
    var b = el('button', 'tms-btn tms-copy', 'Copy');
    b.type = 'button';
    b.setAttribute('aria-label', 'Copy ' + label);
    b.addEventListener('click', function () {
      var done = function () {
        b.textContent = 'Copied';
        setTimeout(function () { b.textContent = 'Copy'; }, 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(value).then(done, function () { S.error = 'This browser would not copy it. Select it and copy it by hand.'; draw(); });
      } else { S.error = 'This browser would not copy it. Select it and copy it by hand.'; draw(); }
    });
    return b;
  }

  function valueRow(label, value, copyLabel) {
    var row = el('div', 'tms-val');
    row.appendChild(el('span', 'tms-val-k', label));
    var v = el('code', 'tms-val-v', value);
    row.appendChild(v);
    row.appendChild(copyButton(value, copyLabel || label));
    return row;
  }

  /* ---- drawing ---- */

  function draw() {
    var body = $('teamsBody');
    if (!body || !S.open) return;
    body.setAttribute('aria-busy', S.busy ? 'true' : 'false');
    if (S.editing && S.data && !S.busy) {
      // Something is being typed: only the line that says how it went changes.
      var say = body.querySelector('.tms-say');
      if (say) {
        say.textContent = S.error || S.said;
        say.className = 'tms-say' + (S.error ? ' bad' : '');
        say.hidden = !(S.error || S.said);
      }
      return;
    }
    body.textContent = '';
    var page = el('div', 'tms-page');
    body.appendChild(page);
    var say2 = el('p', 'tms-say' + (S.error ? ' bad' : ''), S.busy ? (S.busyText || 'Asking Microsoft…') : (S.error || S.said));
    say2.setAttribute('role', 'status');
    say2.hidden = !(S.busy || S.error || S.said);
    page.appendChild(say2);
    if (!S.data) {
      if (!S.error) page.appendChild(el('p', 'tms-empty', 'Reading the connection…'));
      return;
    }
    page.appendChild(connectionCard(S.data));
    page.appendChild(appCard(S.data));
  }

  function stateOf(d) {
    if (d.lapsed) return ['Signed out', 'bad'];
    if (d.connected && (d.missing || []).length) return ['Partly connected', 'warn'];
    if (d.connected) return ['Connected', 'good'];
    return ['Not connected', ''];
  }

  function reachLine(r) {
    if (!r) return '';
    var parts = [];
    if (r.teams != null) parts.push(plural(r.teams, 'team', 'teams'));
    if (r.channels != null) parts.push(plural(r.channels, 'channel', 'channels'));
    if (r.chats != null) parts.push(plural(r.chats, 'chat', 'chats'));
    if (!parts.length) return '';
    return parts.length > 1 ? parts.slice(0, -1).join(', ') + ' and ' + parts[parts.length - 1] : parts[0];
  }

  function headline(d) {
    var ready = d.app && d.app.ready;
    if (d.lapsed) return 'Teams needs connecting again.';
    if (d.connected) {
      var who = (d.account && (d.account.name || d.account.email)) || 'your Microsoft account';
      var reach = reachLine(d.reach);
      return 'Connected as ' + who + '.' + (reach ? ' Rouh can reach ' + reach + '.' : '');
    }
    if (!ready) return d.admin ? 'Set up the Microsoft app below, then connect your account.'
      : 'Waiting for an administrator to set up the Microsoft app.';
    return 'Connect your Microsoft 365 account to let Rouh read and post in Teams.';
  }

  function connectionCard(d) {
    var s = el('section', 'tms-card tms-conn');
    s.setAttribute('aria-labelledby', 'tmsConnHead');
    var top = el('div', 'tms-top');
    var h = el('h4', 'tms-h', 'Your connection');
    h.id = 'tmsConnHead';
    top.appendChild(h);
    var st = stateOf(d);
    var pill = el('span', 'tms-pill' + (st[1] ? ' ' + st[1] : ''));
    pill.appendChild(el('span', 'tms-dot'));
    pill.appendChild(document.createTextNode(st[0]));
    top.appendChild(pill);
    s.appendChild(top);
    s.appendChild(el('p', 'tms-lead', headline(d)));

    if (d.lapsed) s.appendChild(el('p', 'tms-why', d.lapsed_said || 'Microsoft would no longer renew Rouh’s sign-in.'));

    var rows = [];
    if (d.connected || d.lapsed) {
      if (d.account && d.account.email) rows.push(['Account', d.account.email]);
      if (d.account && d.account.org) rows.push(['Organisation', d.account.org]);
      if (d.since) rows.push(['Connected', d.since]);
      if (d.reached) rows.push(['Last reached', d.reached]);
    }
    if (rows.length) {
      var dl = el('dl', 'tms-facts');
      rows.forEach(function (r) {
        var pair = el('div', 'tms-fact');
        pair.appendChild(el('dt', '', r[0]));
        pair.appendChild(el('dd', '', r[1]));
        dl.appendChild(pair);
      });
      s.appendChild(dl);
    }

    if (d.connected && (d.missing || []).length) s.appendChild(waiting(d));

    var does = el('ul', 'tms-does');
    does.setAttribute('aria-label', 'What Rouh does with Teams');
    ['Reads your teams, channels and chats when you ask.',
     'Finds messages by their words, and opens a Teams link you paste.',
     'Sends a message or a reply only after you say yes. It goes in your name, as Microsoft posts for you.']
      .forEach(function (t) { does.appendChild(el('li', '', t)); });
    s.appendChild(does);

    var acts = el('div', 'tms-actions');
    var ready = d.app && d.app.ready;
    if (!d.connected && ready) {
      var go = el('a', 'tms-btn primary', d.lapsed ? 'Connect again' : 'Connect');
      go.href = '/auth/teams/start';
      go.title = 'Sign in to your Microsoft 365 account, on Microsoft’s own page';
      if (S.busy) {
        go.setAttribute('aria-disabled', 'true');
        go.classList.add('off');
        go.addEventListener('click', function (e) { e.preventDefault(); });
      }
      acts.appendChild(go);
    } else if (d.connected) {
      // While a permission waits for an administrator, agreeing is the one thing to do (`waiting`).
      var waits = (d.missing || []).length && d.admin && d.consent_url;
      acts.appendChild(button('Check now', waits ? '' : 'primary', function () { post('/api/settings/teams/check', {}, 'Asking Microsoft…'); },
        'Ask Microsoft Teams now what Rouh can reach'));
    }
    if (d.connected || d.lapsed) {
      acts.appendChild(button('Disconnect', 'danger', function () {
        if (!window.confirm('Disconnect Microsoft Teams? Rouh forgets your Microsoft sign-in.')) return;
        post('/api/settings/teams/disconnect', {});
      }, 'Forget your Microsoft sign-in'));
    }
    if (acts.childNodes.length) s.appendChild(acts);
    return s;
  }

  function waiting(d) {
    var box = el('div', 'tms-wait');
    box.setAttribute('role', 'group');
    box.setAttribute('aria-label', 'Waiting for an administrator');
    var names = (d.missing || []).map(function (m) { return m.scope; }).join(', ');
    var why = (d.missing || []).map(function (m) { return m.why; }).filter(Boolean)[0] || '';
    var p = el('p', 'tms-wait-line');
    p.appendChild(el('strong', '', 'Waiting for an administrator: '));
    p.appendChild(document.createTextNode(names + (why ? '. Until then Rouh cannot ' + why + '.' : '.')));
    box.appendChild(p);
    if (d.consent_url) {
      var acts = el('div', 'tms-actions');
      if (d.admin) {
        var a = el('a', 'tms-btn primary', 'Agree for the organisation');
        a.href = d.consent_url;
        a.title = 'Microsoft asks a tenant administrator to agree, for everybody in the organisation';
        acts.appendChild(a);
      }
      acts.appendChild(copyButtonLabelled(d.consent_url, 'Copy the consent link', 'the consent link'));
      box.appendChild(acts);
    }
    return box;
  }

  function copyButtonLabelled(value, text, label) {
    var b = copyButton(value, label);
    b.textContent = text;
    b.addEventListener('click', function () { setTimeout(function () { b.textContent = text; }, 1700); });
    return b;
  }

  /* ---- the Microsoft app ---- */

  function steps(d) {
    var ol = el('ol', 'tms-steps');
    var perms = (d.permissions || []).map(function (p) { return p.scope; });

    var one = el('li', 'tms-step');
    var p1 = el('p', '');
    p1.appendChild(document.createTextNode('In the '));
    var link = el('a', '', 'Microsoft Entra admin center');
    link.href = 'https://entra.microsoft.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade';
    link.target = '_blank';
    link.rel = 'noopener';
    p1.appendChild(link);
    p1.appendChild(document.createTextNode(', open App registrations and press New registration. Choose “Accounts in this organizational directory only”, and under Redirect URI pick Web.'));
    one.appendChild(p1);
    one.appendChild(valueRow('Name', 'Rouh', 'the name'));
    one.appendChild(valueRow('Redirect URI', d.callback || '', 'the redirect URI'));
    ol.appendChild(one);

    var two = el('li', 'tms-step');
    two.appendChild(el('p', '', 'Under API permissions, add Microsoft Graph, Delegated permissions, these ' + perms.length + '. Then press “Grant admin consent” for your organisation.'));
    var list = el('ul', 'tms-perms');
    (d.permissions || []).forEach(function (pm) {
      var li = el('li', '');
      li.appendChild(el('code', '', pm.scope));
      li.appendChild(el('span', 'tms-perm-why', pm.what + (pm.admin ? ' (needs admin consent)' : '')));
      list.appendChild(li);
    });
    two.appendChild(list);
    var copyAll = el('div', 'tms-actions');
    copyAll.appendChild(copyButtonLabelled(perms.join(' '), 'Copy all ' + perms.length + ' names', 'the permission names'));
    two.appendChild(copyAll);
    ol.appendChild(two);

    var three = el('li', 'tms-step');
    three.appendChild(el('p', '', 'Under Certificates & secrets, press New client secret and copy its Value straight away: Microsoft shows it only once.'));
    ol.appendChild(three);

    var four = el('li', 'tms-step');
    four.appendChild(el('p', '', 'From the app’s Overview, paste the Application (client) ID and the Directory (tenant) ID below, with the secret’s Value, and press Save.'));
    ol.appendChild(four);
    return ol;
  }

  function appCard(d) {
    var s = el('section', 'tms-card tms-app');
    s.setAttribute('aria-labelledby', 'tmsAppHead');
    var h = el('h4', 'tms-h', 'Microsoft app');
    h.id = 'tmsAppHead';
    s.appendChild(h);
    var ready = d.app && d.app.ready;
    if (!d.admin) {
      s.appendChild(el('p', 'tms-help', ready ? 'Set up by an administrator of this organisation.'
        : 'An administrator of this organisation sets up the Microsoft app first. Then Connect appears above.'));
      return s;
    }
    if (ready && !S.changing) {
      var dl = el('dl', 'tms-facts');
      [['Application (client) ID', d.app.client_id], ['Directory (tenant) ID', d.app.tenant_id],
       ['Client secret', 'Set, ending …' + d.app.secret_last4]].forEach(function (r) {
        var pair = el('div', 'tms-fact wide');
        pair.appendChild(el('dt', '', r[0]));
        pair.appendChild(el('dd', 'tms-mono', r[1]));
        dl.appendChild(pair);
      });
      s.appendChild(dl);
      var acts = el('div', 'tms-actions');
      acts.appendChild(button('Change', '', function () {
        S.changing = true; S.said = ''; S.error = '';
        draw();
        var first = $('tmsClientId');
        if (first) first.focus();
      }, 'Type a new client ID, tenant ID or secret'));
      acts.appendChild(button('Remove', 'danger', function () {
        if (!window.confirm('Remove the Microsoft app? Nobody here can connect Teams until it is set again.')) return;
        post('/api/settings/teams/app/remove', {});
      }, 'Forget the Microsoft app'));
      s.appendChild(acts);
      var fold = el('details', 'tms-fold');
      // Back from Microsoft with an error, the values to check are shown at once.
      if (S.error && S.fromMs) fold.open = true;
      fold.appendChild(el('summary', '', 'How it is set up in Microsoft Entra'));
      fold.appendChild(steps(d));
      s.appendChild(fold);
      return s;
    }
    s.appendChild(el('p', 'tms-help', 'Once, by an administrator of your Microsoft 365 organisation. About five minutes.'));
    s.appendChild(steps(d));
    s.appendChild(form(d));
    return s;
  }

  function form(d) {
    var f = el('form', 'tms-form');
    f.setAttribute('aria-label', 'Microsoft app');
    f.setAttribute('autocomplete', 'off');
    f.addEventListener('input', function () { S.editing = true; });
    var kept = d.app || {};
    // What was typed and refused stays in the fields, but never the secret.
    var typed = S.typed || {};
    var fields = [
      ['client_id', 'tmsClientId', 'Application (client) ID', 'text', typed.client_id != null ? typed.client_id : (kept.client_id || '')],
      ['tenant_id', 'tmsTenantId', 'Directory (tenant) ID', 'text', typed.tenant_id != null ? typed.tenant_id : (kept.tenant_id || '')],
      ['client_secret', 'tmsSecret', 'Client secret value', 'password', '']
    ];
    var inputs = {};
    fields.forEach(function (k) {
      var label = el('label', 'tms-field');
      label.setAttribute('for', k[1]);
      label.appendChild(el('span', '', k[2]));
      var input = el('input');
      input.type = k[3];
      input.id = k[1];
      input.name = k[0];
      input.setAttribute('autocomplete', 'off');
      input.spellcheck = false;
      input.maxLength = 300;
      input.value = k[4];
      if (k[0] !== 'client_secret') input.placeholder = '00000000-0000-0000-0000-000000000000';
      if (k[0] === 'client_secret' && kept.secret_last4) input.placeholder = 'Kept, ending …' + kept.secret_last4;
      label.appendChild(input);
      f.appendChild(label);
      inputs[k[0]] = input;
    });
    var acts = el('div', 'tms-actions');
    var save = el('button', 'tms-btn primary', 'Save');
    save.type = 'submit';
    save.disabled = S.busy;
    acts.appendChild(save);
    if (S.changing) {
      acts.appendChild(button('Cancel', '', function () {
        inputs.client_secret.value = '';
        S.changing = false; S.editing = false; S.typed = null;
        draw();
      }));
    }
    f.appendChild(acts);
    f.addEventListener('submit', function (e) {
      e.preventDefault();
      if (S.busy) return;
      var body = { client_id: inputs.client_id.value, tenant_id: inputs.tenant_id.value,
                   client_secret: inputs.client_secret.value };
      // The secret leaves the page with this one request and is not kept in it.
      inputs.client_secret.value = '';
      S.editing = false;
      S.typed = { client_id: body.client_id, tenant_id: body.tenant_id };
      post('/api/settings/teams/app', body, 'Saving…');
      body = {};
    });
    return f;
  }

  /* ---- shown and left ---- */

  function shownNow() {
    if (S.open) return;
    S.open = true;
    S.said = ''; S.error = ''; S.editing = false; S.changing = false; S.fromMs = false;
    takeReturn();
    draw();
    load();
  }

  function hiddenNow() {
    S.open = false;
    S.editing = false;
    S.changing = false;
    // Nothing typed into the secret's field stays in the page once it is left.
    var body = $('teamsBody');
    if (body) body.querySelectorAll('input[type="password"]').forEach(function (i) { i.value = ''; });
  }

  window.RouhTeams = { shown: shownNow, hidden: hiddenNow, reload: load };
})();
