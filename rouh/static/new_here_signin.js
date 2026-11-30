/* The pages in front of the sign-in: Caps Lock is on, and Show the password (`rouh/new_here.py`,
 * night 57). Loaded by `{% new_here_signin %}` in signin_base.html only while one of the two is on,
 * which it says in `#rouhNewHereSignin`.
 *
 * - caps_lock: under each password box, "Caps Lock is on" while it is, as the person types.
 * - show_password: a Show button inside each password box, which shows what was typed, and Hide.
 *
 * And night 58's two (`rouh/first_door.py`), told in the same list:
 * - email_typo: under each email box, "Did you mean name@gmail.com?" with Use it, while what was
 *   typed looks like a slip in a common address.
 * - signin_plain: the page's words are the template's; here only its use is kept, as the password
 *   form on it is sent.
 *
 * And night 59's one (`rouh/first_way.py`):
 * - ways_plain: Other ways in's words are the template's; here only its use is kept: the page in
 *   plain words was read in this tab, and a sign-in after it is counted by the main page.
 *
 * Nobody is signed in here yet, so a use is kept in this tab's session storage and the main page
 * (app/new_here.js) sends it once the person is in.
 */
(function () {
  'use strict';
  var on = [];
  try {
    var node = document.getElementById('rouhNewHereSignin');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    on = Array.isArray(got.on) ? got.on : [];
  } catch (err) { on = []; }
  var caps = on.indexOf('caps_lock') >= 0;
  var show = on.indexOf('show_password') >= 0;
  var typo = on.indexOf('email_typo') >= 0;
  var plain = on.indexOf('signin_plain') >= 0;
  var ways = on.indexOf('ways_plain') >= 0;
  if (!caps && !show && !typo && !plain && !ways) return;

  /** Kept for the main page to count once the person is in. */
  function keep(name) {
    try { sessionStorage.setItem('rouh.nh.' + name, '1'); } catch (err) { /* no storage: not counted */ }
  }

  var style = document.createElement('style');
  style.textContent =
    '.pw-wrap{position:relative;display:block}' +
    '.pw-wrap input{padding-right:76px}' +
    '.pw-show{position:absolute;top:50%;right:6px;transform:translateY(-50%);margin:0;display:inline-flex;' +
    'align-items:center;justify-content:center;min-width:60px;min-height:44px;padding:0 10px;' +
    'background:transparent;color:#8fb8ff;font-size:14px;font-weight:600;border-radius:8px}' +
    '.pw-show:hover{background:#171c22}' +
    '.pw-show:focus-visible{outline:2px solid #4c8dff;outline-offset:1px}' +
    '.pw-caps{display:flex;align-items:center;gap:6px;color:#ffc46b;font-size:13px;margin-top:2px}' +
    '.pw-caps svg{flex:none}' +
    '.em-typo{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;margin:4px 0 0;font-size:14px;color:#c9d3df}' +
    '.em-typo b{color:#e8eef6;font-weight:600;overflow-wrap:anywhere}' +
    '.em-typo button{margin:0;min-height:44px;padding:0 14px;font-size:14px;font-weight:600;background:transparent;' +
    'color:#8fb8ff;border:1px solid #2a3440;border-radius:8px}' +
    '.em-typo button:hover{background:#171c22}' +
    '.em-typo button:focus-visible{outline:2px solid #4c8dff;outline-offset:1px}';
  document.head.appendChild(style);

  var boxes = caps || show ? document.querySelectorAll('input[type="password"]') : [];
  Array.prototype.forEach.call(boxes, function (input, n) {
    var how = String(input.getAttribute('autocomplete') || '');
    // Only a password: a key pasted on a page in front of the sign-in is no place for these.
    if (how.indexOf('password') < 0) return;
    var wrap = document.createElement('span');
    wrap.className = 'pw-wrap';
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    if (show) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'pw-show';
      btn.textContent = 'Show';
      btn.setAttribute('aria-label', 'Show the password');
      btn.setAttribute('aria-pressed', 'false');
      if (input.id) btn.setAttribute('aria-controls', input.id);
      btn.addEventListener('click', function () {
        var shown = input.type === 'password';
        input.type = shown ? 'text' : 'password';
        btn.textContent = shown ? 'Hide' : 'Show';
        btn.setAttribute('aria-label', shown ? 'Hide the password' : 'Show the password');
        btn.setAttribute('aria-pressed', String(shown));
        if (shown) keep('show_password');
        input.focus();
      });
      wrap.appendChild(btn);
      // Whatever it is showing, the form sends it as a password box would, and the browser keeps it as one.
      if (input.form) input.form.addEventListener('submit', function () { input.type = 'password'; });
    }
    if (caps) {
      var said = document.createElement('p');
      said.className = 'pw-caps';
      said.id = 'pwCaps' + n;
      said.setAttribute('role', 'status');
      said.hidden = true;
      said.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        '<path d="M12 4l8 9h-4v6H8v-6H4z"/></svg><span>Caps Lock is on</span>';
      wrap.parentNode.insertBefore(said, wrap.nextSibling);
      var was = String(input.getAttribute('aria-describedby') || '');
      input.setAttribute('aria-describedby', (was ? was + ' ' : '') + said.id);
      var look = function (e) {
        if (!e.getModifierState) return;
        var lit = e.getModifierState('CapsLock');
        if (lit && said.hidden) keep('caps_lock');
        said.hidden = !lit;
      };
      input.addEventListener('keydown', look);
      input.addEventListener('keyup', look);
      input.addEventListener('mousedown', look);
      input.addEventListener('blur', function () { said.hidden = true; });
    }
  });

  /* ---------- signin_plain: its use, as the password form on the plain page is sent ---------- */

  if (plain && document.getElementById('signinPlain')) {
    var pwForm = document.querySelector('form.login input[name="step"][value="password"]');
    if (pwForm && pwForm.form) pwForm.form.addEventListener('submit', function () { keep('signin_plain'); });
  }

  /* ---------- ways_plain: the plain page was read in this tab ---------- */

  if (ways && document.getElementById('waysPlain')) keep('ways_plain');

  /* ---------- email_typo ---------- */

  //: The addresses most people have, which a slip of a letter or two makes into one nobody has.
  var COMMON = ['gmail.com', 'googlemail.com', 'outlook.com', 'hotmail.com', 'live.com', 'msn.com', 'yahoo.com',
    'icloud.com', 'me.com', 'mac.com', 'aol.com', 'proton.me', 'protonmail.com', 'gmx.com', 'gmx.net',
    'mail.com', 'yandex.com', 'zoho.com', 'abv.bg', 'mail.bg', 'web.de', 'yahoo.co.uk', 'hotmail.co.uk'];
  //: Endings that are a slip of a common one.
  var ENDS = { con: 'com', cmo: 'com', ocm: 'com', vom: 'com', xom: 'com', comm: 'com', cm: 'com', om: 'com', nte: 'net', ner: 'net' };

  /** How many letters apart, a swap of two side by side counting as one. @param {string} a @param {string} b */
  function apart(a, b) {
    var d = [];
    for (var i = 0; i <= a.length; i++) { d[i] = [i]; }
    for (var j = 0; j <= b.length; j++) { d[0][j] = j; }
    for (i = 1; i <= a.length; i++) {
      for (j = 1; j <= b.length; j++) {
        var cost = a[i - 1] === b[j - 1] ? 0 : 1;
        d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
      }
    }
    return d[a.length][b.length];
  }

  /** What the person most likely meant, or '' when it looks right or like nothing common. @param {string} typed */
  function meant(typed) {
    var at = typed.lastIndexOf('@');
    if (at < 1) return '';
    var name = typed.slice(0, at), dom = typed.slice(at + 1).toLowerCase();
    if (!dom || dom.indexOf('.') < 0 || COMMON.indexOf(dom) >= 0) return '';
    var best = '', most = dom.length > 7 ? 2 : 1;
    COMMON.forEach(function (c) {
      var n = apart(dom, c);
      if (n > 0 && n <= most && (!best || n < apart(dom, best))) best = c;
    });
    if (!best) {
      var dot = dom.lastIndexOf('.');
      var end = ENDS[dom.slice(dot + 1)];
      if (end) best = dom.slice(0, dot + 1) + end;
    }
    return best ? name + '@' + best : '';
  }

  if (typo) {
    var mails = document.querySelectorAll('input[autocomplete^="username"], input[type="email"]');
    Array.prototype.forEach.call(mails, function (input, n) {
      var row = document.createElement('p');
      row.className = 'em-typo';
      row.id = 'emTypo' + n;
      row.setAttribute('role', 'status');
      row.hidden = true;
      var said = document.createElement('span');
      var use = document.createElement('button');
      use.type = 'button';
      use.textContent = 'Use it';
      row.appendChild(said);
      row.appendChild(use);
      var holder = input.closest('.field') || input.parentNode;
      holder.appendChild(row);
      var was = String(input.getAttribute('aria-describedby') || '');
      input.setAttribute('aria-describedby', (was ? was + ' ' : '') + row.id);
      var fix = '';
      var look = function () {
        fix = meant(String(input.value || '').trim());
        row.hidden = !fix;
        if (!fix) return;
        said.textContent = '';
        said.appendChild(document.createTextNode('Did you mean '));
        var b = document.createElement('b');
        b.textContent = fix;
        said.appendChild(b);
        said.appendChild(document.createTextNode('?'));
        use.setAttribute('aria-label', 'Use ' + fix);
      };
      input.addEventListener('input', function () { if (!row.hidden) look(); });
      input.addEventListener('blur', look);
      use.addEventListener('click', function () {
        if (!fix) return;
        input.value = fix;
        keep('email_typo');
        row.hidden = true;
        input.focus();
      });
      // Typed and sent at once (Enter): said before it goes, once, so it can still be put right.
      if (input.form) input.form.addEventListener('submit', function (e) {
        if (row.dataset.asked || !meant(String(input.value || '').trim())) return;
        row.dataset.asked = '1';
        look();
        e.preventDefault();
        e.stopImmediatePropagation();
        use.focus();
      }, true);
      if (input.value) look();
    });
  }
}());
