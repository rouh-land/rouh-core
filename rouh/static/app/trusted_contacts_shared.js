/* Rouh's page, Settings: Trusted contacts. What its parts share: `TC`, what the page
 * holds, one person looked up in it, one press posted and what it said, and a tick box.
 *
 * Part of app/trusted_contacts.js until 1 January 2027, and run from there still: this
 * module runs just before it, after app/tasks.js, and at its top level only makes its own
 * variables. What it does to the page as the page loads is in `trustedTreeStart` and
 * `trustedStart` there.
 */
import 'app/tasks.js';
import { el } from 'app/helpers.js';
import { settingsSay } from 'app/runs.js';
import { tcDraw } from 'app/trusted_contacts.js';

/* ---------- Settings: Trusted contacts ----------
 *
 * Who Rouh may deal with by email, by exact address, and for what, from
 * GET /api/settings/trusted (`rouh/web/trusted.py`). A group of Settings of
 * its own since 2 October 2026 (fr_ce3a4480d9b4): it opens on a list of
 * people, a row each with only who they are, and nothing to change there;
 * a row opens that one person at /anatomy/behaviour/trusted-contacts/<id>, the only
 * place they are seen whole and changed. Saving goes back to the list with
 * the row just saved marked, so the change is seen where it landed.
 *
 * Every press answers with the whole group again, so what is drawn is
 * always what the server holds now.
 */
var TC = { data: null, open: '', marked: '', found: null, asked: '', addAsked: '', busy: false,
  /** @type {{address: string, name: string} | null} */ addWant: null,
  /** @type {Object<string, any>} */ levels: {},
  /** @type {Object<string, any>} */ nodes: {},
  /** @type {Object<string, string>} */ parent: {},
  /** @type {Object<string, HTMLElement>} */ rows: {} };

/* One press, posted; the answer is the whole group again. */
function tcPost(body) {
  return fetch('/api/settings/trusted', {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then(function (r) {
    return r.json().then(function (out) { return { ok: r.ok, out: out }; },
      function () { return { ok: false, out: {} }; });
  }).then(function (a) {
    if (a.ok) TC.data = a.out;
    return a;
  });
}

function tcPerson(id) {
  var rows = (TC.data && TC.data.rows) || [];
  for (var i = 0; i < rows.length; i++) if (String(rows[i].id) === String(id)) return rows[i];
  return null;
}

function tcCheck(name, value, checked, title, said) {
  var label = el('label', 'tc-check', null);
  var box = el('input', '', null);
  box.type = 'checkbox';
  box.name = name;
  box.value = value;
  box.checked = !!checked;
  label.appendChild(box);
  var words = el('span', '', null);
  words.appendChild(title);
  if (said) words.appendChild(el('span', 'tc-said', said));
  label.appendChild(words);
  return label;
}

function tcTicked(box, name) {
  return Array.prototype.slice.call(box.querySelectorAll('input[name=' + name + ']'))
    .filter(function (x) { return x.checked && !x.disabled; })
    .map(function (x) { return x.value; });
}

/* What a press said, and the list or the person drawn again. */
function tcAnswered(a) {
  if (!a.ok) {
    settingsSay((a.out && a.out.error) || 'That was not accepted.', 'bad');
    return a;
  }
  settingsSay(a.out.said || '', 'good');
  tcDraw();
  return a;
}

export { TC, tcPost, tcPerson, tcCheck, tcTicked, tcAnswered };
