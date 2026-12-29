/* The AI companies in Settings, Connections (`rouh/ai_companies.py`): what each one's row says of its plan
 * and its key, and the plans' sign-ins on their own pages. No credentials reach this page. */
let loaded = false;
/** What Models says of each key (`MODELS.data.providers`), the last time it was drawn. */
let keys = /** @type {any[]|null} */ (null);
const states = {};
const busy = new Set();
const loading = new Set();
const generations = {};
/** What each card last drew, so a poll that brings nothing new leaves its buttons alone under a finger. */
const drawn = {};
const names = { claude: 'Claude Code', codex: 'Codex', google: 'Google Gemini' };
/** The cards that are sign-ins in the worker, polled; Google's is a key, read when the page opens and on Refresh. */
const WORKER = ['claude', 'codex'];
/** Cards answered 404: not on this installation, so not asked again until the page is loaded again. */
const absent = new Set();
const root = () => document.getElementById('subscriptions');
function el(tag, text, cls) {
  const n = document.createElement(tag);
  if (text != null) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
/** What is wrong, with the sign its row has on the list. */
function warns(text) {
  const n = el('p', null, 'subscription-warning');
  n.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4 2.8 20h18.4L12 4z"/><path d="M12 10v4M12 17v.01"/></svg>';
  n.append(el('span', text)); return n;
}
/** `help` names its hold-for-help entry (`rouh/hold_help.json`), read by app/hold_help.js. */
function button(text, action, primary = false, help = '') {
  const n = el('button', text, 'ctl small' + (primary ? ' primary' : ''));
  if (help) n.dataset.help = help;
  n.type = 'button'; n.addEventListener('click', action); return n;
}
function when(ts) {
  if (typeof ts !== 'number') return 'Reset time unavailable';
  // The account's named time zone includes daylight saving, unlike a fixed offset.
  const zone = states.zone || Intl.DateTimeFormat().resolvedOptions().timeZone;
  return new Intl.DateTimeFormat(undefined, {timeZone: zone, day: 'numeric', month: 'short',
    hour: '2-digit', minute: '2-digit', timeZoneName: 'short'}).format(new Date(ts * 1000)) + (zone === 'UTC' ? '' : ' (' + zone + ')');
}
/** A day a sign-in ends, as words: "today", "tomorrow" or the date. */
function day(ts) {
  const date = new Intl.DateTimeFormat(undefined, {day: 'numeric', month: 'long', year: 'numeric'}).format(new Date(ts * 1000));
  const days = Math.floor(ts / 86400) - Math.floor(Date.now() / 86400000);
  return days === 0 ? 'today (' + date + ')' : days === 1 ? 'tomorrow (' + date + ')' : date;
}
function field(text, input) { const n = el('label', text); n.append(input); return n; }
function fact(list, title, text) {
  const row = el('div'); row.append(el('dt', title), el('dd', text)); list.append(row);
}
/** Google's card: a key, not a plan. The same steps and the same check with Google as the first run's
 * (`/setup/brain/google`), and kept as the organisation's own Google key, the one the Models page shows. */
function showGoogle(card, s, pressed) {
  const body = card.querySelector('.subscription-body');
  // Refresh never wipes a key being typed; the card's own buttons always redraw it.
  if (!pressed && card.contains(document.activeElement) && document.activeElement.tagName === 'INPUT') return;
  const old = /** @type {HTMLInputElement|null} */ (card.querySelector('input[name="key"]'));
  const typed = pressed === 'kept' && old ? old.value : '';
  body.replaceChildren();
  if (!s.reached) { body.append(warns(s.problem || 'The Google key could not be read. Press Refresh to try again.')); return; }
  const state = el('p', s.reading ? 'Reading the Google key…' : s.has ? (s.last4 ? 'Key saved, ending ' + s.last4 : 'Key saved') : 'No Google key yet', 'subscription-state');
  state.setAttribute('role', 'status'); body.append(state);
  // The one place Gemini is then picked to answer (Models).
  if (s.has) {
    const what = el('p', 'Next step: to have Gemini answer your chats, pick a Gemini model on ', 'subscription-muted');
    const models = el('a', 'Models'); models.href = '/anatomy/behaviour/models';
    what.append(models, document.createTextNode('.'));
    body.append(what);
  }
  if (s.has && s.source === 'server') body.append(el('p', 'This key is this server\'s own. A key saved here is used instead.', 'subscription-muted'));
  const how = el('details', null, 'subscription-how'); how.open = !s.has;
  how.append(el('summary', 'How to get a Google key'));
  const steps = el('ol', null, 'subscription-steps');
  const first = el('li'); first.append(el('b', 'Sign in. '), document.createTextNode('Open Google AI Studio and sign in with your Google account. '));
  const open = el('a', 'Open Google AI Studio'); open.href = s.where || 'https://aistudio.google.com/apikey';
  open.target = '_blank'; open.rel = 'noopener noreferrer'; first.append(open); steps.append(first);
  [['Make the key. ', 'Press Create API key, and pick or make a project for it.'],
   ['Copy it. ', 'It starts with AIza. Paste it in the box below.']].forEach(([b, t]) => {
    const li = el('li'); li.append(el('b', b), document.createTextNode(t)); steps.append(li);
  });
  how.append(steps, el('p', 'A new key works free, with low daily limits. For more, press Set up billing beside the key in Google AI Studio: you then pay only for what Rouh uses.', 'subscription-muted'));
  body.append(how);
  const key = /** @type {HTMLInputElement} */ (el('input')); key.name = 'key'; key.type = 'password';
  key.autocomplete = 'off'; key.spellcheck = false; key.placeholder = 'AIza…';
  key.setAttribute('autocapitalize', 'none'); key.value = typed;
  body.append(field(s.has ? 'Paste another Google key' : 'Your Google key', key));
  const actions = el('div', null, 'subscription-actions');
  const save = button('Check and save', () => {
    if (!key.value.trim()) { key.focus(); return; }
    act('google', {do: 'key', key: key.value});
  }, true, 'b2-subs-google-save');
  key.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); save.click(); } });
  actions.append(save);
  if (s.has && s.source === 'settings') actions.append(button('Remove', () => {
    if (confirm('Remove the Google key? Rouh\'s chats stop using Gemini until a key is saved again.')) act('google', {do: 'remove', confirmed: true});
  }, false, 'b2-subs-google-remove'));
  body.append(actions);
}
function show(provider, s, pressed) {
  const card = root().querySelector('.subscription-card[data-provider="' + provider + '"]');
  if (provider === 'google') { showGoogle(card, s, pressed); return; }
  const body = card.querySelector('.subscription-body');
  const oldCode = /** @type {HTMLInputElement|null} */ (card.querySelector('input[name="code"]'));
  const typed = oldCode ? oldCode.value : '';
  // Polling must never replace a field while someone is typing.
  if (card.contains(document.activeElement) && /^(INPUT|SELECT)$/.test(document.activeElement.tagName)) return;
  // Nor a button about to be pressed, when the card would come out the same: a press that lands while its
  // button is swapped for a new one is lost, and nothing on the screen says so.
  const steady = Object.assign({}, s.limits || {}); delete steady.checked_at;
  const same = JSON.stringify(Object.assign({}, s, {limits: steady}));
  if (drawn[provider] === same && body.childElementCount) return;
  drawn[provider] = same;
  body.replaceChildren();
  // What the plan is for is said until there is one, and there is nothing to read again before that.
  const alone = s.reached && !s.signed_in;
  /** @type {HTMLElement} */ (card.querySelector('.ai-for')).hidden = s.reached && !!s.signed_in;
  /** @type {HTMLElement} */ (card.querySelector('.ai-refresh')).hidden = !!alone;
  if (!s.reached) {
    body.append(warns(s.problem || 'The worker is not answering. Press Refresh to try again.'));
    return;
  }
  const waiting = !!(s.waiting || s.waiting_for_code);
  const overridden = Array.isArray(s.overridden_by) && s.overridden_by.length > 0;
  const ends = typeof s.login_ends === 'number' && s.short_lived ? s.login_ends :
    typeof s.lasts_until === 'number' && s.long_lived ? s.lasts_until : null;
  const ended = ends !== null && ends * 1000 <= Date.now();
  const state = el('p', waiting ? 'Sign-in in progress' : overridden ? 'Signed in, but a token wins over it' :
    ended ? 'Sign-in ended' : s.on_plan ? (ends !== null ? 'Signed in until ' + day(ends) : 'Signed in') :
    'Not signed in to a plan', 'subscription-state');
  state.setAttribute('role', 'status'); body.append(state);
  if (s.signed_in) {
    const facts = el('dl', null, 'subscription-facts');
    // The account Claude Code really uses, in its own words: a long-lived token says no email.
    body.append(el('p', [s.email || (s.long_lived ? 'Your Claude account, signed in on this page' :
      s.method === 'oauth_token' ? 'A long-lived token; Claude Code does not say whose' : 'Email unavailable'), s.plan || (s.on_plan ? '' : 'API key'),
      s.workspace, s.workspace_name && s.workspace_name !== s.workspace ? s.workspace_name : ''].filter(Boolean).join(' · ')));
    if (s.signed_in_as && s.signed_in_as !== s.email) fact(facts, 'Signed in here', s.signed_in_as);
    if (s.account_id) fact(facts, 'Workspace ID', s.account_id);
    if (facts.childElementCount) body.append(facts);
    // Whatever is signed in here is what jobs use; there is no workspace to choose or wait for.
    const over = overridden ? s.overridden_by : [];
    if (over.length) body.append(warns('Jobs are not using this account: ' + over.join(', ') +
      ' in Claude Code\'s settings or environment is used instead. A new sign-in takes it out.'));
    else if ((s.short_lived || ended) && !waiting) body.append(warns((ended ? 'Jobs fail until you sign in again' :
      ends !== null ? 'Jobs fail after that' : 'This sign-in can end within a day, and jobs then fail') +
      '. A new sign-in lasts a year.'));
  }
  if (s.api_key_chosen) body.append(warns('Jobs are on your OpenAI key, paid per use. Sign in to use your ChatGPT plan instead.'));
  if (!s.on_plan && provider === 'claude') body.append(el('p', s.proxy ?
    'Without a Claude plan, jobs use your Anthropic key, paid per use.' :
    'Without a Claude plan, jobs need an Anthropic key.', 'subscription-muted'));
  const capacity = el('div', null, 'subscription-capacity');
  const limits = s.limits || {};
  [['primary', '5-hour window'], ['secondary', 'Weekly window']].forEach(([key, title]) => {
    const w = limits[key] || {};
    const line = el('div');
    const known = typeof w.used_percent === 'number';
    const label = w.window_minutes && w.window_minutes !== (key === 'primary' ? 300 : 10080) ?
      (w.window_minutes / 60) + '-hour window' : title;
    line.append(el('p', label + ': ' + (known ? w.used_percent + '% used' : 'Unavailable')));
    if (known) {
      const meter = el('meter', null, 'subscription-meter'); meter.min = 0; meter.max = 100;
      meter.value = w.used_percent; meter.setAttribute('aria-label', label + ' used'); line.append(meter);
    }
    if (known || w.resets_at) line.append(el('p', (typeof w.resets_at === 'number' ? 'Resets ' : '') + when(w.resets_at), 'subscription-muted'));
    capacity.append(line);
  });
  const c = limits.credits;
  const credits = c ? c.unlimited ? 'Unlimited' : typeof c.balance === 'number' ? String(c.balance) :
    c.has_credits === true ? 'Available; balance not supplied' : c.has_credits === false ? 'None available; balance not supplied' : 'Balance not supplied' : 'Unavailable';
  if (c) capacity.append(el('p', 'Credits: ' + credits));
  if (limits.why) capacity.append(el('p', limits.why, 'subscription-muted'));
  // With nobody signed in, or a sign-in that ended, there is no allowance to use.
  if (s.signed_in && !ended) body.append(capacity);
  if (s.last && !s.last.ok && s.last.said) body.append(warns(s.last.said));
  if (s.why) body.append(warns(s.why));
  const actions = el('div', null, 'subscription-actions');
  const signout = button('Sign out', () => {
    if (confirm('Sign out of ' + names[provider] + ' in the worker? New jobs will need a sign-in or key.')) {
      act(provider, {do: 'logout', confirmed: true});
    }
  }, false, 'b2-subs-sign-out');
  signout.disabled = waiting;
  if (!waiting) {
    const signin = button(s.on_plan ? 'Sign in again' : 'Sign in', () => act(provider, {do: 'start'}), !s.on_plan || !!s.short_lived || ended || overridden, 'b2-subs-sign-in');
    signin.disabled = !s.installed; actions.append(signin);
  }
  if (s.signed_in) actions.append(signout);
  body.append(actions);
  if (waiting) {
    const signin = el('div', null, 'subscription-signin');
    const url = String(s.address || '');
    if (url.startsWith('https://')) {
      const link = el('a', provider === 'codex' ? 'Open OpenAI sign-in' : 'Open Claude sign-in', 'ctl small' + (provider === 'codex' ? ' primary' : ''));
      link.href = url; link.target = '_blank'; link.rel = 'noopener noreferrer'; signin.append(link);
      if (provider === 'codex') signin.append(el('p', url, 'subscription-muted'));
    }
    if (provider === 'codex') {
      signin.append(el('p', 'Enter this one-time code on OpenAI’s page:'), el('code', s.code || '', 'subscription-code'));
      signin.append(button('Copy code', async () => {
        try { await navigator.clipboard.writeText(s.code || ''); }
        catch (_) { const note = el('p', 'Select the code above to copy it.', 'subscription-muted'); note.setAttribute('role','status'); signin.append(note); return; }
        const note = el('p', 'Code copied.', 'subscription-muted'); note.setAttribute('role','status'); signin.append(note);
      }, false, 'b2-subs-copy-code'));
      signin.append(el('p', 'On OpenAI’s page, pick the workspace jobs should use. Return here after approving. This code expires in 15 minutes.', 'subscription-muted'));
    } else {
      const code = el('input'); code.name = 'code'; code.autocomplete = 'off'; code.value = typed;
      signin.append(field('Code from Claude', code));
      signin.append(button('Finish sign-in', () => act(provider, {do:'code', code:code.value.trim()}), true, 'b2-subs-finish'));
    }
    signin.append(button('Cancel sign-in', () => act(provider, {do:'cancel'}), false, 'b2-subs-cancel'));
    body.append(signin);
  }
  if (s.adoption) body.append(el('p', s.adoption, 'subscription-muted'));
}
async function fetchCard(provider, action) {
  const csrf = /** @type {HTMLInputElement|null} */ (document.querySelector('input[name="csrfmiddlewaretoken"]'));
  const response = await fetch('/api/subscriptions/' + provider, {cache:'no-store',
    ...(action ? {method:'POST', headers:{'Content-Type':'application/json',
      'X-CSRFToken': csrf ? csrf.value : ''}, body:JSON.stringify(action)} : {})});
  if (response.status === 404) return null;
  const data = await response.json();
  if (!response.ok) throw new Error(data.problem || 'The worker could not finish. Press Refresh to try again.');
  return data;
}
async function load(provider) {
  if (busy.has(provider) || loading.has(provider) || absent.has(provider)) return;
  loading.add(provider);
  const generation = generations[provider] || 0;
  try {
    const s = await fetchCard(provider);
    if (generation !== (generations[provider] || 0)) return;
    // A card this installation does not have (no worker sign-in here) is left out, not left reading.
    const card = /** @type {HTMLElement|null} */ (root().querySelector('.subscription-card[data-provider="' + provider + '"]'));
    if (card) card.hidden = !s;
    if (!s) { absent.add(provider); return; }
    states[provider] = s; if (s.zone) states.zone = s.zone; show(provider, s);
  } catch (err) {
    states[provider] = {reached:false, problem:err.message}; show(provider, states[provider]);
  } finally { loading.delete(provider); rowsDraw(); }
}
async function act(provider, action) {
  if (busy.has(provider)) return;
  busy.add(provider);
  generations[provider] = (generations[provider] || 0) + 1;
  const card = root().querySelector('.subscription-card[data-provider="' + provider + '"]');
  card.querySelectorAll('button').forEach(b => {b.disabled = true;});
  drawn[provider] = '';  // what is drawn now is the pressed state, so whatever comes back is drawn again
  const status = card.querySelector('.subscription-state');
  if (status) status.textContent = {start:'Starting sign-in…',logout:'Signing out…',code:'Finishing sign-in…',cancel:'Cancelling sign-in…',
    key:'Checking with Google…',remove:'Removing the key…'}[action.do];
  try {
    const s = await fetchCard(provider, action);
    if (!s) return;
    states[provider] = s; show(provider, s, 'done'); rowsDraw();
    if (provider === 'google') window.dispatchEvent(new CustomEvent('rouh:ai-key'));
    if (action.do === 'key' && s.has) {
      const done = el('p', 'Done: Google accepted the key. Gemini is now there to pick on Models.', 'subscription-done');
      done.setAttribute('role', 'status'); card.querySelector('.subscription-body').prepend(done);
    }
    if (action.do === 'code' && s.signed_in) {
      // The end of the sign-in, said: the card alone changes too quietly to be sure it took.
      const done = el('p', s.long_lived ? 'Done: signed in for a year. Jobs use it from now on.' : 'Done: signed in. Jobs use it from now on.', 'subscription-done');
      done.setAttribute('role', 'status'); card.querySelector('.subscription-body').prepend(done);
    }
  } catch (err) {
    drawn[provider] = '';
    // A key Google refused stays in its box, to be corrected rather than pasted again.
    show(provider, states[provider] || {reached:false}, 'kept');
    const note = warns(err.message); note.setAttribute('role','alert');
    card.querySelector('.subscription-body').append(note);
  } finally { busy.delete(provider); }
}
/** The cards this installation has, as the page drew them (`SUBSCRIPTIONS` in `views.index`). */
function here() { return WORKER.filter(p => root().querySelector('.subscription-card[data-provider="' + p + '"]')); }
const WARN = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4 2.5 20h19zM12 10v4M12 17h.01"/></svg>';
/** What a company's row says: what works, or what needs the person; '' for nothing connected.
 * @param {any} s the plan's sign-in, null where the company has none here, undefined while it is read
 * @param {any[]} held the company's keys that are there @param {boolean} server */
function rowSays(s, held, server) {
  // Said as every other connection says it, for who has just put a key in (`rouh/first_apt.py`, key_says).
  const plain = !!window.RouhApt && window.RouhApt.on('key_says');
  if (plain && !server && (s === null || s && s.reached)) {
    const words = rowSaysAs(s, held, server);
    return words[0] !== 'live' ? words : ['live', words[1] === 'A key' ? 'Connected with a key'
      : words[1] === 'Your plan' ? 'Connected with your plan' : 'Connected with your plan and a key'];
  }
  return rowSaysAs(s, held, server);
}
/** The same, in the words from before. @param {any} s @param {any[]} held @param {boolean} server */
function rowSaysAs(s, held, server) {
  const key = !held.length ? '' : server ? held.map(p => p.pictures ? 'Pictures' : 'Chat models').join(' and ') : 'A key';
  if (s === undefined) return ['reading', key ? key + '; reading your plan…' : 'Reading your plan…'];
  if (s) {
    const ends = typeof s.login_ends === 'number' && s.short_lived ? s.login_ends :
      typeof s.lasts_until === 'number' && s.long_lived ? s.lasts_until : null;
    if (!s.reached) return ['attention', key ? key + '; your plan could not be read' : 'Your plan could not be read'];
    if (s.waiting || s.waiting_for_code) return ['reading', 'Sign-in in progress'];
    if (Array.isArray(s.overridden_by) && s.overridden_by.length) return ['attention', 'A token wins over your plan'];
    if (ends !== null && ends * 1000 <= Date.now()) return ['attention', 'Your plan’s sign-in has ended'];
    if (s.on_plan) return ['live', key ? 'Your plan, and a key' : 'Your plan'];
  }
  return key ? ['live', key] : ['off', 'Not connected'];
}
function rowsDraw() {
  if (!root() || !keys) return;
  document.querySelectorAll('.anatomy-item[data-section="ai"]').forEach(n => {
    const row = /** @type {HTMLElement} */ (n), id = row.dataset.item || '';
    const page = root().querySelector('[data-company="' + id + '"]');
    if (!page) return;
    const box = /** @type {HTMLElement|null} */ (page.querySelector('[data-ai-keys]'));
    const ids = box ? String(box.dataset.aiKeys).split(' ') : ['google'];
    const plan = WORKER.find(p => page.querySelector('.subscription-card[data-provider="' + p + '"]'));
    const [kind, words] = rowSays(!plan || absent.has(plan) ? null : states[plan],
      keys.filter(p => ids.includes(p.id) && p.has), id === 'own-server');
    // One primary button a page: Save, while nothing is connected and there is no plan to sign in to first.
    const first = kind === 'off' && (!plan || absent.has(plan));
    if (box) box.querySelectorAll('.prov-save').forEach((b, i) => b.classList.toggle('primary', !i && first));
    const had = /** @type {HTMLElement|null} */ (row.querySelector('.hou-is'));
    if (had && had.textContent === words && had.dataset.kind === kind) return;
    if (had) had.remove();
    if (!words) return;
    const line = el('span', null, 'hou-is'); line.dataset.kind = kind; line.classList.toggle('ai-off', kind === 'off');
    if (kind === 'attention') line.innerHTML = WARN;
    line.append(el('span', words)); row.append(line);
  });
}
/** Each company's row, from what Models says of the keys. @param {any[]} providers */
export function aiRows(providers) { keys = providers; rowsDraw(); }
/** The plans, read for the rows when Connections opens. */
export function plansLoad() { if (root()) here().forEach(load); }
/** One company's page, alone; its plan is read again every few seconds while it shows. @param {string} company */
export function aiShow(company) {
  if (!root()) return;
  root().querySelectorAll('[data-company]').forEach(n => { /** @type {HTMLElement} */ (n).hidden = /** @type {HTMLElement} */ (n).dataset.company !== company; });
  const mine = () => Array.from(root().querySelectorAll('[data-company]:not([hidden]) [data-provider].subscription-card'))
    .map(n => /** @type {HTMLElement} */ (n).dataset.provider || '');
  if (!loaded) {
    loaded = true;
    root().querySelectorAll('.ai-refresh').forEach(b => b.addEventListener('click', () => mine().forEach(load)));
    setInterval(() => {
      if (!root().getClientRects().length || document.hidden) return;
      mine().filter(p => WORKER.includes(p)).forEach(load);
    }, 5000);
  }
  // Google's card is drawn whole at once, with or without a key as the page was told, so the screen does not jump when the answer comes.
  const google = root().querySelector('[data-provider="google"].subscription-card');
  if (company === 'gemini' && google && !states.google) showGoogle(google, {reached: true, has: !!(/** @type {HTMLElement} */ (google)).dataset.has, reading: true, source: 'settings'});
  mine().forEach(load);
}
