/* Anatomy, Meta, Copy off this machine, at /anatomy/meta/backups (`rouh/offsite_setup.py`, `rouh/web/backups.py`).

   Task 98, gap G18 (25 November 2026). Petar: "we should offer only s3, r2 backups" ... "We should have a
   sign in settings -> meta, no other nagging. one time ask at some point with a modal popup."

   Not set up: a headline sentence, then one card: Cloudflare R2 or Amazon S3, the chosen one's steps, its
   boxes, and Check and turn on. Checked: the password Rouh made, shown once, with Copy and I have saved it,
   until it is confirmed. Set up: the verdict, three tiles (where, the newest copy, what locks it), Send a copy
   now, what a copy holds, how to bring it back, and the quiet row (Make a new password, Change the bucket,
   Stop the copies), each of the two that change something asking first. `?kind=r2|s3`, from the one popup
   (`app/offsite_ask.js`), chooses the kind and puts the cursor in its first box. Drawn into `#backupsBody`. */
(function () {
  'use strict';

  /* data: the last answer. kind: the kind chosen. password: shown once, until saved. confirm: the change
     waiting for its second press. said / fail: what the last action did, or why it did not. */
  var S = { open: false, data: null, seq: 0, busy: '', kind: '', password: '', confirm: '', said: '', fail: '',
            changing: false, focus: '', poll: 0, copied: false, secret: '', copiedWhat: '', copyFailed: '' };

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  /** help: the key of its hold-for-help entry (`rouh/hold_help.json`). */
  function button(text, cls, act, help) {
    var b = el('button', 'ctl small bk-btn' + (cls ? ' ' + cls : ''), text);
    b.type = 'button';
    if (help) b.dataset.help = help;
    b.disabled = !!S.busy;
    b.addEventListener('click', act);
    return b;
  }
  function csrfToken() {
    var found = /(?:^|;\s*)rouh_csrftoken=([^;]+)/.exec(document.cookie || '');
    return found ? decodeURIComponent(found[1]) : '';
  }

  function call(method, url, body, busy) {
    var seq = ++S.seq;
    if (method === 'POST') { S.busy = busy || 'page'; S.fail = ''; S.said = ''; draw(); }
    return fetch(url, { method: method, credentials: 'same-origin', cache: 'no-store',
                        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
                        body: method === 'POST' ? JSON.stringify(body || {}) : undefined })
      .then(function (r) {
        if (r.status === 401) { location.href = '/login'; return null; }
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (method === 'POST') S.busy = '';
          if (method === 'GET' && seq !== S.seq) return j;
          if (j && j.kinds) S.data = j;
          if (j && j.password) { if (j.password !== S.password) S.copied = false; S.password = j.password; }
          if (!r.ok) S.fail = (j && j.error) || 'Rouh answered ' + r.status + '. Nothing changed.';
          draw();
          watch();
          return { ok: r.ok, body: j || {} };
        });
      })
      .catch(function () {
        S.busy = '';
        S.fail = 'Rouh could not be reached. Check the connection and try again.';
        draw();
        return { ok: false, body: {} };
      });
  }
  function load() { return call('GET', '/api/anatomy/backups'); }

  /* While a copy is being sent, look again every few seconds for how it went. */
  function watch() {
    clearTimeout(S.poll);
    if (S.open && S.data && S.data.sending) S.poll = window.setTimeout(load, 4000);
  }

  /* ---- the form ---- */

  function kindOf(id) {
    var ks = (S.data && S.data.kinds) || [];
    for (var i = 0; i < ks.length; i++) if (ks[i].id === id) return ks[i];
    return ks[0];
  }

  function field(id, label, opts) {
    var wrap = el('div', 'bk-field');
    var lab = el('label', null, label);
    lab.htmlFor = id;
    var input = /** @type {HTMLInputElement} */ (el('input', 'bk-input'));
    input.id = id;
    input.type = opts.secret ? 'password' : 'text';
    input.autocomplete = 'off';
    input.spellcheck = false;
    input.setAttribute('autocapitalize', 'off');
    if (opts.placeholder) input.placeholder = opts.placeholder;
    if (opts.value) input.value = opts.value;
    wrap.appendChild(lab);
    wrap.appendChild(input);
    if (opts.hint) {
      var hint = el('small', null, opts.hint);
      hint.id = id + 'Hint';
      input.setAttribute('aria-describedby', hint.id);
      wrap.appendChild(hint);
    }
    return wrap;
  }

  function setupCard(d) {
    var card = el('section', 'setting-card hb-card bk-card');
    card.setAttribute('aria-labelledby', 'bkKindH');
    var set = el('fieldset', 'bk-kinds');
    var leg = el('legend', 'bk-legend', 'Where should the copy go?');
    leg.id = 'bkKindH';
    set.appendChild(leg);
    var chosen = kindOf(S.kind || (d.kind === 's3' ? 's3' : 'r2'));
    (d.kinds || []).forEach(function (k) {
      var lab = el('label', 'bk-kind');
      var r = /** @type {HTMLInputElement} */ (el('input'));
      r.type = 'radio';
      r.name = 'bkKind';
      r.value = k.id;
      r.id = 'bkKind-' + k.id;
      r.checked = k.id === chosen.id;
      r.addEventListener('change', function () { keepTyped(); S.kind = k.id; S.fail = ''; draw(); });
      lab.appendChild(r);
      lab.appendChild(el('b', null, k.name));
      lab.appendChild(el('span', null, k.why));
      set.appendChild(lab);
    });
    card.appendChild(set);
    var steps = el('ol', 'settings-steps bk-steps');
    (chosen.steps || []).forEach(function (s) { steps.appendChild(el('li', null, s)); });
    card.appendChild(steps);
    if (chosen.policy) {
      var pol = el('div', 'bk-policy');
      var pre = el('pre', 'bk-pre', chosen.policy);
      pre.id = 'bkPolicy';
      pre.setAttribute('aria-label', 'The policy to paste in IAM');
      pre.tabIndex = 0;
      pol.appendChild(pre);
      var cp = button(S.policyCopied ? 'Policy copied' : 'Copy the policy', '', function () {
        try { navigator.clipboard.writeText(chosen.policy).then(function () { S.policyCopied = true; keepTyped(); draw(); }); }
        catch (err) {}
      }, 'd-bk-policy');
      pol.appendChild(cp);
      card.appendChild(pol);
    }
    var fields = el('div', 'bk-fields');
    var typed = S.typed || {};
    fields.appendChild(field('bkWhere', chosen.where.label, { placeholder: chosen.where.placeholder, hint: chosen.where.hint,
                                                              value: typed.where }));
    fields.appendChild(field('bkBucket', 'Bucket', { placeholder: 'for example rouh-backups', value: typed.bucket || (S.changing ? d.bucket : '') }));
    fields.appendChild(field('bkKeyId', 'Access key ID', { value: typed.key_id }));
    fields.appendChild(field('bkSecret', 'Secret access key', { secret: true,
      hint: S.changing ? 'Leave it empty to keep the one Rouh has.' : 'Kept locked on this machine, and never shown again.' }));
    card.appendChild(fields);
    if (S.fail) { var err = say(S.fail, 'bad', true); err.id = 'bkErr'; err.tabIndex = -1; card.appendChild(err); }
    var acts = el('div', 'hb-actions bk-acts');
    acts.appendChild(button(S.busy === 'save' ? 'Checking the bucket…' : 'Check and turn on', 'primary', save, 'd-bk-save'));
    if (S.changing) acts.appendChild(button('Cancel', 'bk-quiet', function () { S.changing = false; S.fail = ''; S.typed = null; draw(); }, 'd-bk-cancel'));
    card.appendChild(acts);
    return card;
  }

  function keepTyped() {
    var v = function (id) { var n = /** @type {HTMLInputElement | null} */ ($(id)); return n ? n.value : ''; };
    S.typed = { where: v('bkWhere'), bucket: v('bkBucket'), key_id: v('bkKeyId') };
  }

  function save() {
    keepTyped();
    var secret = /** @type {HTMLInputElement | null} */ ($('bkSecret'));
    var body = { kind: S.kind || 'r2', where: S.typed.where, bucket: S.typed.bucket, key_id: S.typed.key_id,
                 secret: secret ? secret.value : '' };
    if (secret) secret.value = '';
    call('POST', '/api/anatomy/backups', body, 'save').then(function (got) {
      if (got && got.ok) { S.changing = false; S.typed = null; S.focus = S.password ? 'bkPw' : 'bkSend'; }
      else S.focus = 'bkErr';
      draw();
    });
  }

  /* ---- the password, once ---- */

  function passwordCard() {
    var card = el('section', 'setting-card hb-card bk-card bk-pwcard');
    card.setAttribute('aria-labelledby', 'bkPwH');
    var h = el('h4', 'hb-h', 'Your copies’ password');
    h.id = 'bkPwH';
    card.appendChild(h);
    card.appendChild(el('p', 'settings-help', 'It is the only way to open a copy on another machine. Put it in your password '
      + 'manager now: once you press I have saved it, Rouh will not show it again.'));
    var pw = el('output', 'bk-pw', S.password);
    pw.id = 'bkPw';
    pw.tabIndex = -1;
    pw.setAttribute('aria-label', 'The password');
    card.appendChild(pw);
    var acts = el('div', 'hb-actions bk-acts');
    acts.appendChild(button(S.copied ? 'Copied' : 'Copy the password', 'primary', function () {
      var done = function () { S.copied = true; draw(); };
      try {
        navigator.clipboard.writeText(S.password).then(done, function () { selectPw(); });
      } catch (err) { selectPw(); }
    }, 'd-bk-copy-pw'));
    acts.appendChild(button('I have saved it', '', function () {
      call('POST', '/api/anatomy/backups/saved', {}, 'saved').then(function (got) {
        if (!got.ok) return;
        S.password = '';
        S.focus = 'bkSend';
        S.said = 'The password is put away. Rouh keeps it locked here only to lock each copy with.';
        draw();
      });
    }, 'd-bk-saved'));
    card.appendChild(acts);
    return card;
  }
  function selectPw() {
    var n = $('bkPw');
    if (!n) return;
    var r = document.createRange();
    r.selectNodeContents(n);
    var sel = window.getSelection();
    if (sel) { sel.removeAllRanges(); sel.addRange(r); }
    S.said = 'Selected: copy it with your keyboard.';
  }

  /* ---- set up ---- */

  function say(text, cls, alert) {
    text = String(text || '');
    if (text && !/[.!?)]$/.test(text)) text += '.';
    var p = el('p', 'bk-say' + (cls ? ' ' + cls : ''));
    p.appendChild(el('i', 'bk-mark'));
    p.appendChild(el('span', null, text));
    p.setAttribute('role', alert ? 'alert' : 'status');
    return p;
  }
  function mb(bytes) {
    var n = (bytes || 0) / 1e6;
    if (n < 0.1) return Math.max(1, Math.round((bytes || 0) / 1e3)) + ' KB';
    return n >= 1000 ? (n / 1000).toFixed(1) + ' GB' : n.toFixed(n < 10 ? 1 : 0) + ' MB';
  }
  /* Night 79 (`rouh/first_known.py`), through `window.RouhKnown`: password_named, the tile that says which
     password locks the copies; copy_works, Copy that works on a phone. */
  var KNOWN_PW_TOLD = false;
  function knownPasswordTile(tile, said) {
    if (!KNOWN_PW_TOLD && window.RouhKnown) { KNOWN_PW_TOLD = true; window.RouhKnown.used('password_named', 'opened', 'Copy off this machine'); }
    return tile('Locked with', said.value, said.sub);
  }
  function knownOn(name) { return !!(window.RouhKnown && window.RouhKnown.on(name)); }
  /* The browser's own copy, from a box selected for a moment, where the clipboard is refused (a phone's
     browser often refuses it to a page). True when it copied. */
  function knownCopyByHand(text) {
    var box = document.createElement('textarea');
    box.value = text;
    box.setAttribute('readonly', '');
    box.style.position = 'fixed'; box.style.top = '0'; box.style.left = '0'; box.style.opacity = '0';
    document.body.appendChild(box);
    box.select();
    try { box.setSelectionRange(0, text.length); } catch (err) { /* older browsers */ }
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
    box.remove();
    return ok;
  }
  function knownTouch() { return !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches); }

  function tile(label, main, small) {
    var t = el('div', 'bk-tile');
    t.appendChild(el('dt', null, label));
    var dd = el('dd', null, main);
    if (small) dd.appendChild(el('small', null, small));
    t.appendChild(dd);
    return t;
  }
  function headline(d) {
    var bucket = d.in_bucket || {};
    var where = 'A copy goes to ' + d.kind_name + ' every day.' + (d.last_failed ? ' The last try did not go.' : '');
    if (bucket.ok && bucket.count) return where + ' The newest arrived ' + bucket.arrived_at + '; ' + bucket.count
      + (bucket.count === 1 ? ' is' : ' are') + ' in the bucket.';
    if (d.last_good) return where + ' The newest was sent ' + d.last_good.at + '.';
    return where + ' None has been sent yet.';
  }

  function statusCard(d) {
    var card = el('section', 'setting-card hb-card bk-card');
    card.setAttribute('aria-label', 'The copies');
    var tiles = el('dl', 'bk-tiles');
    tiles.appendChild(tile('Where', d.kind_name, 'bucket ' + d.bucket + (d.region ? ', ' + d.region : '')));
    var b = d.in_bucket || {};
    var newest = b.ok && b.count ? b.arrived_at : d.last_good ? d.last_good.at : 'None yet';
    var size = b.ok && b.count ? mb(b.bytes) + '; ' + b.count + ' in the bucket' :
      d.last_good ? mb(d.last_good.bytes) : 'none in the bucket yet';
    tiles.appendChild(tile('Newest copy', newest, size));
    tiles.appendChild(d.lock === 'key' ? tile('Locked with', 'Your own age key', 'its private half kept off this machine')
      : d.password_said ? knownPasswordTile(tile, d.password_said)
      : tile('Locked with', 'A password', d.password_made ? 'made ' + d.password_made : ''));
    card.appendChild(tiles);
    if (d.admin) {
      var acts = el('div', 'hb-actions bk-acts');
      var send = button(d.sending ? 'Sending…' : 'Send a copy now', 'primary', function () {
        call('POST', '/api/anatomy/backups/send', {}, 'send');
      }, 'd-bk-send');
      send.id = 'bkSend';
      if (d.sending) { send.disabled = true; send.setAttribute('aria-busy', 'true'); }
      acts.appendChild(send);
      card.appendChild(acts);
    }
    var now = d.sent_now || {};
    if (d.sending) card.appendChild(say('Sending a copy now. It can take a few minutes; you can leave this page.', 'going'));
    else if (now.ok === false) card.appendChild(say('That copy did not go: ' + now.error, 'bad'));
    else if (now.ok) card.appendChild(say('The copy went: ' + mb(now.bytes) + ', sent ' + now.at + '.', ''));
    else if (d.last_failed) card.appendChild(say('The last try, ' + d.last_failed.at + ', did not go: ' + d.last_failed.error
      + '. Rouh tries again in ' + (d.retry_hours || 6) + ' hours.', 'bad'));
    else if (d.last_good) card.appendChild(say('The last copy went on ' + d.last_good.at + '.', ''));
    else if (b.ok && b.count) card.appendChild(say('The next copy goes after tonight’s copy of the database, or press Send a copy now.', 'note'));
    else card.appendChild(say('The first copy goes within the hour, or press Send a copy now.', 'note'));
    var chats = chatsLine(d);
    if (chats && !d.sending) card.appendChild(chats);
    if (b.ok === false && b.count === null && b.human) card.appendChild(say(b.human, 'bad'));
    return card;
  }

  /** Whether the newest copy holds the chat histories (one/backup.py), or null before any copy went. */
  function chatsLine(d) {
    if (!d.last_good) return null;
    var w = d.last_good.worker;
    var which = 'Your newest copy, sent ' + d.last_good.at + ', ';
    if (w && w.ok) return say(which + 'holds your chat histories: ' + w.claude_sessions + ' chat and job sessions, '
      + mb(w.bytes) + ' with the jobs’ data.', '');
    if (w && w.error) return say(which + 'has no chat histories in it: ' + w.error, 'bad');
    return say(which + 'has no chat histories in it: it was made before Rouh backed them up. '
      + 'Press Send a copy now to make one that has them.', 'bad');
  }

  /* What is kept where (`offsite.kept_where`): this machine, before an update, and the bucket by day,
     week and month. The owner, 10 December 2026: with a bucket, no copy stays on the machine. */
  function keptCard(d) {
    var k = d.kept || {};
    var m = k.machine || {}, bucket = k.bucket || {};
    var card = el('section', 'setting-card hb-card bk-card bk-kept');
    card.setAttribute('aria-labelledby', 'bkKeptH');
    var h = el('h4', 'hb-h', 'What is kept where');
    h.id = 'bkKeptH';
    card.appendChild(h);
    var n = bucket.numbers;
    if (bucket.on && n) {
      // The rule in one line, with what the bucket holds now (trial 1308).
      card.appendChild(el('p', 'bk-holds-lead', 'Keeping ' + n.daily + ' daily, ' + n.weekly + ' weekly and ' + n.monthly
        + ' monthly copies in your bucket' + (bucket.count != null ? ': ' + bucket.count + ' there now, ' + mb(bucket.bytes) + '.' : '.')));
    }
    var tiles = el('dl', 'bk-tiles');
    if (m.has) {
      // With a bucket, a copy here is one on its way: say which, so the count never reads as kept here.
      var why = !m.count ? (bucket.on ? 'each goes to the bucket' : '')
        : !bucket.on ? mb(m.bytes)
        : m.in_bucket_too ? mb(m.bytes) + ', already in the bucket, to be removed'
        : mb(m.bytes) + ', waiting to go to the bucket';
      tiles.appendChild(tile('On this machine', m.count ? m.count + (m.count === 1 ? ' copy' : ' copies') : 'None now', why));
    }
    if (bucket.on && n) {
      var held = bucket.held || {};
      [['Daily', 'daily', 'days'], ['Weekly', 'weekly', 'weeks'], ['Monthly', 'monthly', 'months']].forEach(function (t) {
        var has = held[t[1]];
        tiles.appendChild(tile(t[0] + ' in the bucket', n[t[1]] ? 'Keep ' + n[t[1]] + ' ' + t[2] : 'None',
          has ? 'holds ' + has.count + (has.count === 1 ? ' copy' : ' copies') + (has.count ? ', ' + mb(has.bytes) : '') : ''));
      });
    }
    if (tiles.children.length) card.appendChild(tiles);
    var p = el('p', 'settings-help bk-kept-change');
    var a = el('a', null, bucket.on ? 'Change how many are kept' : 'Change how many stay on this machine');
    a.href = k.change || '/anatomy/meta/keeps';
    p.appendChild(a);
    p.appendChild(document.createTextNode(' on What Rouh keeps and runs.'));
    card.appendChild(p);
    var ul = el('ul', 'bk-holds bk-kept-list');
    if (m.said) ul.appendChild(el('li', null, m.said));
    if (k.before_update) ul.appendChild(el('li', null, k.before_update));
    if (bucket.said) ul.appendChild(el('li', null, bucket.said));
    if (bucket.full) ul.appendChild(el('li', null, 'Once it fills up that is ' + bucket.full.copies + ' copies, about '
      + mb(bucket.full.bytes) + ' in the bucket at today’s size of a copy.'));
    if (ul.children.length) card.appendChild(ul);
    if (m.lagging) card.appendChild(say(m.lagging, 'note'));
    return card;
  }

  function holdsCard(d) {
    var card = el('section', 'setting-card hb-card bk-card');
    card.setAttribute('aria-labelledby', 'bkHoldsH');
    var h = el('h4', 'hb-h', 'What is in a copy');
    h.id = 'bkHoldsH';
    card.appendChild(h);
    card.appendChild(el('p', 'bk-holds-lead', 'Everything that makes your Rouh yours comes back with a copy:'));
    var ul = el('ul', 'bk-holds');
    ['The database: chats, tasks, contacts and memory',
     'Your chat histories: the sessions behind every chat and job, so a chat carries on where it was',
     'Your files: what you drop into chats and tasks, and your pages',
     'Your workspace, with its history',
     'The jobs list and each job’s screen',
     'The keys that open your saved logins',
     'Claude’s and Codex’s sign-ins, with one catch, below',
     'The settings Rouh runs with: your AI and service keys, its addresses and switches',
     'The access you gave Rouh’s jobs, and the logins to your own servers',
     'Work a job had started and not saved yet, so it can be picked up again',
     'Rouh’s own code, with its whole history, and which updates it took'].forEach(function (x) { ul.appendChild(el('li', null, x)); });
    card.appendChild(ul);
    card.appendChild(el('p', 'settings-help bk-holds-not', 'Not in a copy, because a new machine makes them again: '
      + 'caches, logs, the programs themselves, and the copies of code each job works in.'));
    // Task 225, gap G-17 (9 December 2026): Claude Code's sign-in came back from the copy already dead,
    // because the old machine renewed it after the copy was made, and a renewal ends the one before it.
    var signins = el('p', 'settings-help bk-signins', 'The catch with Claude’s and Codex’s sign-ins: they renew '
      + 'themselves every few hours, and each renewal ends the one before. So they come back working only from a copy '
      + 'made after this Rouh stopped. From any other copy, Claude Code says its sign-in expired: sign in again once'
      + (d.claude_signin ? ' on ' : ', and every chat then carries on where it was.'));
    if (d.claude_signin) {
      var signinLink = el('a', null, 'Claude Code’s sign-in page');
      signinLink.href = '/setup/claude';
      signins.appendChild(signinLink);
      signins.appendChild(document.createTextNode(', and every chat then carries on where it was.'));
    }
    card.appendChild(signins);
    return card;
  }

  /* What a restore needs besides the password, each as it is typed on the new machine (task 225, gaps
     G-8, G-9 and G-12: on swap day the account ID was only inside another project's address, the
     bucket's keys only on the old machine, and a guide named the wrong bucket). The secret only on a
     press, to the administrator. */
  function needRows(d) {
    var r = d.restore || {};
    var rows = [['Where', (r.kind_name || d.kind_name) + (r.jurisdiction === 'eu' ? ', in the EU jurisdiction'
      : r.jurisdiction === 'fedramp' ? ', in the FedRAMP jurisdiction' : r.region ? ', region ' + r.region : '')]];
    if (r.account_id) rows.push(['Account ID', r.account_id]);
    rows.push([r.kind === 'r2' ? 'S3 API address' : 'Address', r.endpoint || '']);
    rows.push(['Bucket', r.bucket || d.bucket]);
    rows.push(['Folder', r.prefix || d.prefix || '']);
    rows.push(['Access key ID', r.key_id || '']);
    return rows;
  }

  function needText(d) {
    var lines = ['Rouh: what bringing it back needs'];
    needRows(d).forEach(function (row) { lines.push(row[0] + ': ' + row[1]); });
    lines.push('Secret access key: ' + (S.secret || '(press Show the secret on Copy off this machine)'));
    lines.push(d.lock === 'key' ? 'Locked with: your age key file' : 'Password: the copies’ password, kept beside this');
    lines.push('On the new machine: curl -fsSL https://rouh.land/install.sh | ROUH_BRING_BACK=bucket sh');
    return lines.join('\n');
  }

  /* Copies text; says what was copied, or, when the browser will not let a page copy, shows it selected
     to copy by hand (trial 1283: a silent button left the tester unsure anything was copied). */
  function copyText(text, what) {
    var ok = function () { S.copiedWhat = what; S.copyFailed = ''; S.focus = 'bkCopySaid'; draw(); };
    var no = function () {
      // Copied the browser's own way when the clipboard was refused (copy_works, problem 13973).
      if (knownOn('copy_works') && knownCopyByHand(text)) { ok(); window.RouhKnown.used('copy_works', 'copied', String(what)); return; }
      S.copiedWhat = ''; S.copyFailed = text; S.copyFailedWhat = what; S.focus = 'bkCopyBlock'; draw();
    };
    try { navigator.clipboard.writeText(text).then(ok, no); } catch (err) { no(); }
  }

  function needCard(d) {
    var card = el('section', 'setting-card hb-card bk-card');
    card.setAttribute('aria-labelledby', 'bkNeedH');
    var h = el('h4', 'hb-h', 'What a restore needs');
    h.id = 'bkNeedH';
    card.appendChild(h);
    card.appendChild(el('p', 'settings-help', 'None of this is in the copy. Save it in your password manager, beside '
      + (d.lock === 'key' ? 'your age key file' : 'the copies’ password') + ': the new computer, which runs Linux, asks for each of these.'));
    var b = d.in_bucket || {};
    if (!(b.ok && b.count)) card.appendChild(say('The bucket holds no copy of this Rouh yet, so there is nothing to bring back '
      + 'until one arrives. Send a copy now, above, and save these meanwhile.', 'bad'));
    var dl = el('dl', 'bk-facts');
    var row = function (label, value, cls, copyable) {
      var item = el('div', 'bk-fact');
      item.appendChild(el('dt', null, label));
      var dd = el('dd', cls, value);
      item.appendChild(dd);
      var cell = el('div', 'bk-fact-act');
      if (copyable) {
        var c = button(S.copiedWhat === label ? 'Copied' : 'Copy', 'bk-quiet bk-copy', function () { copyText(value, label); }, 'd-bk-copy');
        c.setAttribute('aria-label', 'Copy the ' + label.toLowerCase());
        cell.appendChild(c);
      }
      item.appendChild(cell);
      dl.appendChild(item);
      return dd;
    };
    needRows(d).forEach(function (r) {
      row(r[0], r[1] || '—', r[0] === 'Where' ? 'bk-fact-plain' : 'bk-mono', r[0] !== 'Where' && !!r[1]);
    });
    var sec = row('Secret access key', S.secret || (d.admin ? 'Hidden. Press Show the secret.' : 'Shown only to this Rouh’s administrator.'),
                  S.secret ? 'bk-mono' : 'bk-fact-hidden', !!S.secret);
    sec.id = 'bkSecretVal';
    sec.tabIndex = -1;
    row(d.lock === 'key' ? 'Locked with' : 'Password', d.lock === 'key' ? 'Your age key file, kept off this machine.'
      : 'The copies’ password, never shown again after it was saved.', 'bk-fact-hidden', false);
    card.appendChild(dl);
    var acts = el('div', 'hb-actions bk-acts');
    var copy = button(S.copiedWhat === 'all' ? 'Copied, as one note' : 'Copy all, as one note', '', function () { copyText(needText(d), 'all'); }, 'd-bk-copy-all');
    copy.id = 'bkNeedCopy';
    acts.appendChild(copy);
    if (d.admin) {
      var show = button(S.secret ? 'Hide the secret' : S.busy === 'secret' ? 'Showing…' : 'Show the secret', 'bk-quiet', function () {
        if (S.secret) { S.secret = ''; S.copiedWhat = ''; S.copyFailed = ''; S.focus = 'bkShowSecret'; draw(); return; }
        call('POST', '/api/anatomy/backups/secret', {}, 'secret').then(function (got) {
          if (got && got.ok && got.body.secret) { S.secret = got.body.secret; S.copiedWhat = ''; S.focus = 'bkSecretVal'; draw(); }
        });
      }, 'd-bk-secret');
      show.id = 'bkShowSecret';
      acts.appendChild(show);
    }
    card.appendChild(acts);
    if (S.copiedWhat) {
      var said = say(S.copiedWhat === 'all' ? 'Copied as one note, with a label on each line'
        + (S.secret ? ', the secret included' : '; the secret is not in it until you press Show the secret')
        + '. Paste it into a secure note in your password manager.' : 'Copied the ' + S.copiedWhat.toLowerCase() + '.', '');
      said.id = 'bkCopySaid';
      said.tabIndex = -1;
      card.appendChild(said);
    }
    if (S.copyFailed) {
      card.appendChild(say('This browser did not let Rouh copy ' + (S.copyFailedWhat === 'all' ? 'the whole note' : 'the '
        + String(S.copyFailedWhat).toLowerCase()) + '. It is below, selected: '
        + (knownOn('copy_works') && knownTouch() ? 'press and hold it and choose Copy.'
          : 'on a phone press and hold it and choose Copy; on a computer press Ctrl+C (Cmd+C on a Mac).'), 'note'));
      var pre = el('pre', 'bk-pre bk-pre-wrap', S.copyFailed);
      pre.id = 'bkCopyBlock';
      pre.tabIndex = 0;
      pre.setAttribute('aria-label', 'What to save');
      card.appendChild(pre);
      window.setTimeout(function () {
        var n = $('bkCopyBlock');
        var sel = window.getSelection();
        if (n && sel) { var r = document.createRange(); r.selectNodeContents(n); sel.removeAllRanges(); sel.addRange(r); }
      }, 0);
    }
    return card;
  }

  function backCard(d) {
    var card = el('section', 'setting-card hb-card bk-card');
    card.setAttribute('aria-labelledby', 'bkBackH');
    var h = el('h4', 'hb-h', 'To bring it back');
    h.id = 'bkBackH';
    card.appendChild(h);
    var ol = el('ol', 'settings-steps bk-steps');
    var first = el('li', null, 'On the new computer, which must run Linux (Ubuntu 22.04 or newer, or Debian 12 or newer), open its terminal (the window you type commands into) and paste this one command: ');
    first.appendChild(el('code', 'bk-mono bk-cmd', 'curl -fsSL https://rouh.land/install.sh | ROUH_BRING_BACK=bucket sh'));
    var or = el('span', 'bk-or', 'If Rouh is installed there already and not set up yet, run rouh setup and choose Bring back, or: ');
    or.appendChild(el('code', 'bk-mono bk-cmd', 'rouh bring-back --from-bucket'));
    first.appendChild(or);
    ol.appendChild(first);
    var r = d.restore || {};
    ['It asks for what is under What a restore needs: where the bucket is, its name and keys. Then it lists the Rouhs in the bucket: yours is '
       + (r.prefix || d.prefix || 'the one in its own folder') + '. Then ' + (d.lock === 'key' ? 'your age key file.' : 'the password.')
       + ' A wrong answer is asked again; nothing changes until all of them work.',
     'It downloads the newest copy, opens it and brings your Rouh back as it was. Rouh checks its own code before it runs it.',
     'If Claude Code then says its sign-in expired, sign it in again once' + (d.claude_signin ? ', on Claude Code’s sign-in page.' : '.')
       + ' Your chats and their histories are back either way.'
    ].forEach(function (x) { ol.appendChild(el('li', null, x)); });
    card.appendChild(ol);
    return card;
  }

  function quietRow(d) {
    var row = el('div', 'hb-actions bk-quietrow');
    if (S.confirm) {
      var box = el('div', 'bk-confirm');
      box.setAttribute('role', 'group');
      box.setAttribute('aria-label', 'Confirm');
      var text = S.confirm !== 'password'
        ? 'Rouh stops sending copies and forgets the bucket’s keys. The copies already in the bucket stay there.'
        : d.lock === 'key'
          ? 'From now on the copies are locked with a password Rouh makes, not your age key. The copies already in the bucket still open only with your age key.'
          : 'A new password locks the copies from now on. The copies already in the bucket still open only with the old one.';
      box.appendChild(el('p', 'settings-help', text));
      var acts = el('div', 'hb-actions');
      var go = button(S.confirm === 'password' ? 'Make the new password' : 'Stop the copies', S.confirm === 'password' ? '' : 'bk-stop', function () {
        var which = S.confirm;
        S.confirm = '';
        call('POST', which === 'password' ? '/api/anatomy/backups/password' : '/api/anatomy/backups/stop', {}, which)
          .then(function (got) {
            if (!got.ok) return;
            S.focus = which === 'password' ? 'bkPw' : '';
            S.said = which === 'stop' ? 'The copies are stopped. Those already in the bucket are still there.' : '';
            draw();
          });
      }, 'd-bk-confirm');
      go.id = 'bkConfirmGo';
      acts.appendChild(go);
      acts.appendChild(button('Cancel', 'bk-quiet', function () { S.confirm = ''; draw(); }, 'd-bk-confirm-cancel'));
      box.appendChild(acts);
      row.appendChild(box);
      return row;
    }
    row.appendChild(button('Make a new password', 'bk-quiet', function () { S.confirm = 'password'; S.focus = 'bkConfirmGo'; draw(); }, 'd-bk-new-pw'));
    row.appendChild(button('Change the bucket', 'bk-quiet', function () {
      S.changing = true; S.kind = d.kind === 's3' ? 's3' : 'r2'; S.typed = null; S.focus = 'bkWhere'; draw();
    }, 'd-bk-change'));
    row.appendChild(button('Stop the copies', 'bk-quiet', function () { S.confirm = 'stop'; S.focus = 'bkConfirmGo'; draw(); }, 'd-bk-stop'));
    return row;
  }

  /* ---- the page ---- */

  function draw() {
    var host = $('backupsBody');
    if (!host) return;
    var active = document.activeElement;
    var keep = S.focus || (active && active.id && host.contains(active) ? active.id : '');
    if (keep === 'bkWhere' || keep === 'bkBucket' || keep === 'bkKeyId') keepTyped();
    host.textContent = '';
    host.setAttribute('aria-busy', S.data ? 'false' : 'true');
    var d = S.data;
    // A place for the cursor asked for before the page was read is kept until there is a page.
    if (!d) { host.appendChild(el('p', 'settings-help', S.fail || 'Reading…')); return; }
    S.focus = '';
    var page = el('div', 'bk-page');
    var lead = el('p', 'bk-lead');
    if (S.password) {
      lead.textContent = 'The bucket answered, and the copies are on. Now keep this password.';
      page.appendChild(lead);
      page.appendChild(passwordCard());
    } else if (!d.set_up || S.changing) {
      lead.textContent = S.changing ? 'Change where the copy goes. The copies already in the old bucket stay there.'
        : 'You have no backup: Rouh sends no copy off this machine.';
      page.appendChild(lead);
      if (!S.changing) page.appendChild(el('p', 'settings-help bk-why', 'If this machine is lost, stolen or its disk fails, '
        + 'everything on it goes too, all its mail included. A locked copy each day, to a bucket of yours, takes a few minutes to set up. '
        + 'Then this page shows what to keep, and how to bring it all back on a new computer.'));
      if (d.problem) page.appendChild(say(d.problem[0].toUpperCase() + d.problem.slice(1) + '.', 'bad'));
      if (d.admin) page.appendChild(setupCard(d));
      else page.appendChild(el('p', 'settings-help', 'Only this Rouh’s administrator sets up where the copy goes.'));
      if (!S.changing && d.kept && d.kept.machine) page.appendChild(keptCard(d));
    } else {
      lead.textContent = headline(d);
      page.appendChild(lead);
      page.appendChild(statusCard(d));
      if (d.kept && d.kept.machine) page.appendChild(keptCard(d));
      page.appendChild(holdsCard(d));
      page.appendChild(needCard(d));
      page.appendChild(backCard(d));
      if (d.admin) page.appendChild(quietRow(d));
    }
    if (S.said) page.insertBefore(say(S.said, ''), page.children[1] || null);
    if (S.fail && d.set_up && !S.changing) page.appendChild(say(S.fail, 'bad', true));
    host.appendChild(page);
    var target = keep && $(keep);
    if (target) {
      target.focus({ preventScroll: true });
      if (keep === 'bkWhere' || keep === 'bkPw' || keep === 'bkErr' || keep === 'bkConfirmGo' || keep === 'bkCopyBlock' || keep === 'bkSecretVal') target.scrollIntoView({ block: 'center' });
    }
  }

  function shownNow() {
    var asked = /[?&]kind=(r2|s3)\b/.exec(location.search || '');
    if (asked) { S.kind = asked[1]; S.focus = 'bkWhere'; }
    if (S.open) { draw(); return; }
    S.open = true;
    S.fail = '';
    S.said = '';
    S.confirm = '';
    draw();
    load().then(function () { if (asked) draw(); });
  }
  function hiddenNow() {
    S.open = false;
    S.secret = '';
    S.copiedWhat = '';
    S.copyFailed = '';
    S.confirm = '';
    clearTimeout(S.poll);
    // The password stays until "I have saved it" is pressed: the server shows it again until then.
  }

  window.RouhBackups = { shown: shownNow, hidden: hiddenNow, reload: load };
})();
