/* The dream journal, at /dream-journal (`rouh/dream_journal.py`, `rouh/web/dream_journal.py`).

   It is drawn on Rouh's own page, in a frame with a document of its own, and that is part of the
   lock: Rouh's page has features that read what is on the screen, count presses or hand words to a
   model. None of that is here. This file, dreamcrypt.js and a style sheet are all that runs, and the
   document's own policy (its Content-Security-Policy) lets it talk to `/api/dream-journal/` and
   nowhere else. All of it is drawn in a closed shadow root (`ROOT`), so a script of the page around
   it finds an empty document here. The two say only fixed words to each other (`SAYS`).

   What leaves this device is sealed text only. What is kept in this browser is sealed text only
   (`KEEP`): a dream begun and not yet saved, and dreams waiting for a connection. The opened key
   lives in this page's memory and goes when it locks: when another screen of Rouh takes its place
   (the page around it says so, and takes the frame away), when the page is left, after a minute out of sight, or after three minutes with nobody touching it.

   A dream is written with nothing unlocked, because sealing one needs only the public key. */
(function () {
  'use strict';

  const L = window.RouhDreamLock;
  const API = '/api/dream-journal/';
  const AWAY = 60 * 1000, IDLE = 3 * 60 * 1000, HALF = 5 * 60 * 1000;
  const PIN_LEAST = 4;

  const S = {
    /** What Rouh says of the journal: {exists, count, public_key, ways, erase_at}. */
    state: null,
    /** The opened journal {key, pub, proof}, or null. */
    open: null,
    /** The private half itself, only while a way in is being made. */
    raw: null,
    view: '', arg: null,
    /** The opened dreams by uid: {uid, rev, date, words, savedAt, sealed}. */
    dreams: new Map(),
    /** Whether every dream has been read, and where the next page starts. */
    all: false, next: 0, total: 0, reading: null,
    month: '', night: '', find: '',
    draft: null, busy: false, gone: false, touched: Date.now(), hiddenAt: 0, note: ''
  };

  /* ---- small things ---- */

  // Opened by itself, not on Rouh's page: go to the journal's own address there.
  if (window.parent === window) { location.replace('/dream-journal'); return; }

  const sheet = /** @type {HTMLLinkElement} */ (document.querySelector('link[rel="stylesheet"]'));
  const ROOT = document.getElementById('journal').attachShadow({ mode: 'closed' });
  const $ = (id) => ROOT.getElementById(id);

  //: Everything this page ever says to the page around it, whole: which key was pressed that is Rouh's, whether a
  //: phone's keyboard is up, and that it has begun, wants to close or needs a sign-in. Never a word of anybody's.
  const SAYS = Object.freeze({
    ready: { type: 'rouh-dream', word: 'ready' }, close: { type: 'rouh-dream', word: 'close' }, signin: { type: 'rouh-dream', word: 'signin' },
    typing: { type: 'rouh-page-typing', on: true }, still: { type: 'rouh-page-typing', on: false },
    find: { type: 'rouh-page-key', key: 'k', meta: true },
    before: { type: 'rouh-page-key', key: 'ArrowLeft', alt: true }, after: { type: 'rouh-page-key', key: 'ArrowRight', alt: true }
  });
  /** @param {keyof typeof SAYS} which */
  const tell = (which) => window.parent.postMessage(SAYS[which], location.origin);
  function h(tag, attrs) {
    const n = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (v == null || v === false) return;
      if (k === 'on') Object.entries(v).forEach(([e, f]) => n.addEventListener(e, f));
      else if (k === 'text') n.textContent = v;
      else if (k === 'value') n.value = v;
      else n.setAttribute(k, v === true ? '' : v);
    });
    for (let i = 2; i < arguments.length; i++) {
      [].concat(arguments[i]).forEach((c) => { if (c != null && c !== false) n.append(c); });
    }
    return n;
  }
  /** The whole page, in `ROOT`: its views are told apart by its data-view and its classes. */
  const P = h('div', { class: 'page', hidden: true }, h('header', { class: 'top', id: 'topRight' }), h('main', { id: 'main' }),
    h('div', { class: 'toast', id: 'toast', role: 'status', hidden: true }), h('div', { class: 'paper', id: 'paper', 'aria-hidden': 'true' }));
  ROOT.append(P);
  const button = (cls, words, run, more) => h('button', Object.assign({ type: 'button', class: cls, on: { click: run } }, more), words);
  const ICONS = {
    down: 'M6 9.500 12 15.500l6-6',
    lock: 'M7 10.5V8a5 5 0 0 1 10 0v2.5M5.5 10.5h13v9.5h-13z',
    back: 'M14.5 5 8 12l6.5 7',
    on: 'M9.5 5 16 12l-6.5 7',
    find: 'M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.3 15.3 20 20',
    face: 'M4 8.5V6a2 2 0 0 1 2-2h2.5M15.5 4H18a2 2 0 0 1 2 2v2.5M20 15.5V18a2 2 0 0 1-2 2h-2.5M8.5 20H6a2 2 0 0 1-2-2v-2.5M9 9v1.5M15 9v1.5M12 9v4h-1M9 15.6c1.8 1.4 4.2 1.4 6 0',
    words: 'M4 7.5h16v9H4zM7.5 12h.01M11 12h.01M14.5 12h.01',
    paper: 'M6.5 3.5h8l3.5 3.5v13.500h-11.500zM9.500 11h5.500M9.500 14.500h5.500'
  };
  function icon(name) {
    const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); s.setAttribute('class', 'ico');
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p.setAttribute('d', ICONS[name]); s.append(p);
    return s;
  }

  const pad = (n) => String(n).padStart(2, '0');
  const dayOf = (d) => d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  const today = () => dayOf(new Date());
  const dateOf = (day) => { const p = day.split('-').map(Number); return new Date(p[0], p[1] - 1, p[2], 12); };
  const said = (day, how) => dateOf(day).toLocaleDateString('en-GB', how);
  function longDay(day) {
    return said(day, { weekday: 'long', day: 'numeric', month: 'long', year: day.slice(0, 4) === today().slice(0, 4) ? undefined : 'numeric' });
  }
  const monthName = (m) => said(m + '-01', { month: 'long', year: 'numeric' });
  function monthStep(m, by) {
    const d = dateOf(m + '-01');
    d.setMonth(d.getMonth() + by);
    return dayOf(d).slice(0, 7);
  }
  const counted = (n, one, many) => n.toLocaleString('en-GB') + ' ' + (n === 1 ? one : many);

  /* ---- what this device can do ---- */

  const UA = navigator.userAgent || '';
  const phoneApp = /RouhMobile\//.test(UA);
  const alone = navigator.standalone === true || (window.matchMedia && matchMedia('(display-mode: standalone)').matches);
  // Inside an app's own web view (Rouh for iPhone, Rouh for Mac) a page may use passkeys only when the
  // app was built with Apple's leave to. An app that has it says so with `passkeys/1` in its name.
  const inApp = (phoneApp || (/AppleWebKit\//.test(UA) && !/Safari\//.test(UA) && !alone)) && !/ passkeys\/[1-9]/.test(UA);
  let canPasskey = !inApp && !!window.PublicKeyCredential && !!(navigator.credentials && navigator.credentials.create)
    && !/^[\d.]+$|:/.test(location.hostname);
  const device = /iPhone/.test(UA) ? 'iPhone' : /iPad/.test(UA) || (/Macintosh/.test(UA) && navigator.maxTouchPoints > 1) ? 'iPad'
    : /Macintosh/.test(UA) ? 'Mac' : /Android/.test(UA) ? 'Android phone' : /Windows/.test(UA) ? 'Windows PC' : 'computer';
  const checkName = device === 'iPhone' ? (Math.max(screen.width, screen.height) <= 736 ? 'Touch ID' : 'Face ID')
    : device === 'iPad' ? 'Face ID or Touch ID' : device === 'Mac' ? 'Touch ID' : device === 'Windows PC' ? 'Windows Hello'
      : device === 'Android phone' ? 'fingerprint or face' : 'a passkey';
  // Touch ID in Rouh for Mac, which the app answers for: {can, ids} of the keys this Mac holds (`dead` once macOS has ended one), or null (`L.macState`).
  let mac = null;
  const byMac = (w) => (w.transports || []).indexOf(L.MAC) >= 0;
  const passkeysHere = () => (S.state.ways || []).filter((w) => w.kind === 'passkey' && w.host === location.hostname
    && (mac ? byMac(w) && mac.ids.indexOf(w.credential) >= 0 : !byMac(w)));
  const envelopeOf = (kind) => (S.state.ways || []).find((w) => w.kind === kind);

  /* ---- Rouh's side ---- */

  function csrf() {
    const got = /(?:^|;\s*)rouh_csrftoken=([^;]+)/.exec(document.cookie || '');
    return got ? decodeURIComponent(got[1]) : '';
  }
  class Offline extends Error {}
  async function ask(path, body, more) {
    const init = { credentials: 'same-origin', cache: 'no-store', headers: {}, keepalive: !!(more && more.leaving) };
    if (S.open) init.headers['X-Dream-Proof'] = S.open.proof;
    if (more && more.proof) init.headers['X-Dream-Proof'] = more.proof;
    if (body) {
      init.method = 'POST';
      init.headers['Content-Type'] = 'application/json';
      init.headers['X-CSRFToken'] = csrf();
      init.body = JSON.stringify(body);
    }
    let r;
    try { r = await fetch(API + path, init); } catch (e) { throw new Offline('No connection to Rouh.'); }
    if (r.status >= 502 && r.status <= 504) throw new Offline('Rouh is not answering.');
    if (r.status === 401) { await holdDraft(); tell('signin'); }
    const j = await r.json().catch(() => null);
    if (!r.ok || !j) {
      const err = new Error((j && j.error) || 'Rouh could not do that. Try again in a moment.');
      err.status = r.status;
      throw err;
    }
    return j;
  }

  /* ---- what this browser keeps: sealed text only ---- */

  const KEEP = { draft: 'rouh-dream-draft', out: 'rouh-dream-waiting', pin: 'rouh-dream-lock' };
  function kept(key) { try { return JSON.parse(localStorage.getItem(key) || 'null'); } catch (e) { return null; } }
  function keep(key, value) {
    try {
      if (value == null || (Array.isArray(value) && !value.length)) localStorage.removeItem(key);
      else localStorage.setItem(key, JSON.stringify(value));
      return true;
    } catch (e) { return false; }
  }
  // The journal's public half, remembered here, so nobody can quietly put another one in its place.
  function pinHolds() {
    const was = kept(KEEP.pin);
    return !was || was === S.state.public_key;
  }

  const waiting = () => kept(KEEP.out) || [];
  function wait(item) {
    return keep(KEEP.out, waiting().filter((w) => w.uid !== item.uid).concat([item]));
  }
  /** Sent, or not wanted any more. A newer change to the same dream, made meanwhile, still waits. */
  const unwait = (item) => keep(KEEP.out, waiting().filter((w) => w.uid !== item.uid || w.sealed !== item.sealed));

  let sending = false;
  /** Send what waits. A change to a dream waits until the journal is open. */
  async function sendWaiting() {
    if (sending || !S.state || !S.state.exists) return;
    sending = true;
    let sent = false;
    try {
      for (const w of waiting()) {
        if (w.pub !== S.state.public_key || (w.rev && !S.open)) continue;
        try {
          const j = await ask(w.rev ? 'change' : 'add', { uid: w.uid, sealed: w.sealed, rev: w.rev });
          unwait(w); sent = true;
          if (!w.rev) S.state.count++;
          const here = S.dreams.get(w.uid);
          if (here) Object.assign(here, { waiting: false, rev: j.rev || 1 });
        } catch (e) {
          if (e instanceof Offline) break;
          // Changed on another device meanwhile: both are kept, this one as a dream of its own.
          if (e.status === 409 && w.rev && S.open) {
            const d = await L.unseal(S.open, w.uid, w.sealed), uid = newUid();
            wait({ uid: uid, sealed: await L.seal(S.open.pub, uid, d), pub: w.pub });
            unwait(w);
          } else if (e.status === 409 || e.status === 404) unwait(w);
        }
      }
    } finally { sending = false; }
    if (sent && S.view === 'mine' && S.show) S.show();
  }

  const newUid = () => L.b64(L.random(16));

  /* ---- the words being typed: sealed here a moment after every pause ---- */

  let draftSoon = 0;
  function typing(d) {
    S.draft = d;
    clearTimeout(draftSoon);
    draftSoon = setTimeout(holdDraft, 1200);
  }
  async function holdDraft() {
    clearTimeout(draftSoon);
    const d = S.draft;
    if (!d || !S.state || !S.state.exists || !pinHolds()) return;
    if (!d.words.trim()) { keep(KEEP.draft, null); return; }
    const sealed = await L.seal(S.state.public_key, d.uid, d);
    if (S.draft === d) keep(KEEP.draft, { uid: d.uid, sealed: sealed, rev: d.rev, pub: S.state.public_key });
  }
  function dropDraft() { S.draft = null; clearTimeout(draftSoon); keep(KEEP.draft, null); }
  /** Words left behind by a page that was closed go in with the other dreams. */
  function takeDraft() {
    const left = kept(KEEP.draft);
    if (!left) return false;
    if (!wait(left)) return false;
    keep(KEEP.draft, null);
    S.draft = null;
    return true;
  }

  /* ---- opening and locking ---- */

  async function opened(raw) {
    if (S.gone) throw new Error('The journal is locked.');
    S.open = await L.open(raw, S.state.public_key);
    keep(KEEP.pin, S.state.public_key);
    S.touched = Date.now();
    S.dreams.clear(); S.all = false; S.next = 0; S.find = ''; S.night = '';
    S.month = today().slice(0, 7);
    try { await sendWaiting(); await more(); } catch (e) { S.open = null; S.dreams.clear(); throw e; }
    if (S.state.erase_at) S.state.erase_at = 0;
  }

  /** Forget everything opened. What was half written is kept, sealed. */
  async function lock(why) {
    const changed = !!(S.draft && S.draft.rev), half = S.draft && S.draft.words.trim() && (S.draft.rev || why === 'half');
    if (half) { await holdDraft(); takeDraft(); }
    const was = S.open || S.raw;
    $('toast').hidden = true;
    if (was && waiting().some((w) => w.rev)) await sendWaiting();
    if (S.raw) S.raw.fill(0);
    S.open = null; S.raw = null;
    S.dreams.clear(); S.find = ''; S.night = '';
    if (was || half) {
      S.note = why === 'idle' ? 'It locked itself, after three quiet minutes.' + (half ? ' The change you were making is saved.' : '') : half && changed ? 'It is locked. The change you were making is saved.' : why === 'half' ? 'What you had begun is kept.' : '';
      go('tonight');
      sendWaiting();
    }
  }

  /** Another screen of Rouh is in front: everything opened goes at once, and this document in a moment. */
  function gone() {
    S.gone = true;
    P.classList.add('covered');
    $('main').textContent = '';
    if (S.raw) S.raw.fill(0);
    S.open = null; S.raw = null; S.dreams.clear();
    NEW.pass = ''; NEW.key = null;
    holdDraft();
    tell('still');
  }
  window.addEventListener('message', (e) => {
    if (e.source === window.parent && e.origin === location.origin && e.data && e.data.type === 'rouh-dream-lock') gone();
  });

  document.addEventListener('visibilitychange', () => {
    const root = P;
    if (document.hidden) {
      // Covered at once, so the picture a phone keeps of the page shows nothing.
      root.classList.add('covered');
      S.hiddenAt = Date.now();
      holdDraft();
      return;
    }
    const gone = Date.now() - S.hiddenAt;
    if ((S.open || S.raw) && gone > AWAY) lock('away');
    else if (S.view === 'tonight' && S.draft && gone > HALF) lock('half');
    root.classList.remove('covered');
    sendWaiting();
  });
  // The page is left: nothing of it may come back with the Back button.
  window.addEventListener('pagehide', () => {
    holdDraft();
    S.open = null; S.raw = null; S.dreams.clear();
    $('main').textContent = '';
  });
  window.addEventListener('pageshow', (e) => { if (e.persisted) location.reload(); });
  window.addEventListener('online', sendWaiting);
  ['pointerdown', 'keydown', 'wheel', 'touchmove'].forEach((ev) =>
    window.addEventListener(ev, () => { S.touched = Date.now(); }, { passive: true, capture: true }));
  setInterval(() => {
    if (document.hidden) { if ((S.open || S.raw) && Date.now() - S.hiddenAt > AWAY) lock('away'); return; }
    if ((S.open || S.raw) && !S.busy && Date.now() - S.touched > IDLE) lock('idle');
  }, 5000);

  /* ---- reading ---- */

  /** The next 40 dreams, newest kept first, opened here. */
  function more() {
    if (S.all) return Promise.resolve();
    if (S.reading) return S.reading;
    const journal = S.open;
    S.reading = (async () => {
      const j = await ask('dreams?before=' + S.next);
      for (const d of j.dreams) {
        let one;
        try { one = await L.unseal(journal, d.uid, d.sealed); }
        catch (e) { one = { date: dayOf(new Date(d.saved_at * 1000)), words: '', broken: true }; }
        if (S.open !== journal) return;
        S.dreams.set(d.uid, { uid: d.uid, rev: d.rev, date: one.date, words: one.words, broken: one.broken, savedAt: d.saved_at, sealed: d.sealed });
      }
      S.next = j.next; S.all = !j.next; S.total = j.total;
    })().finally(() => { S.reading = null; });
    return S.reading;
  }
  async function everything() { while (S.open && !S.all) await more(); }
  /** A dream is never dated after the day it was kept, so once one kept before the month is read, the month is whole. */
  async function monthWhole(m) {
    const from = dateOf(m + '-01').getTime() / 1000 - 12 * 3600;
    const oldest = () => [...S.dreams.values()].reduce((a, d) => Math.min(a, d.savedAt), Infinity);
    while (S.open && !S.all && oldest() >= from) await more();
  }
  const newestFirst = (a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : b.savedAt - a.savedAt);
  const dreamsOf = (test) => [...S.dreams.values()].filter(test).sort(newestFirst);

  /* ---- the moon ---- */

  /** 0 new, 0.5 full, from the new moon of 6 January 2000. */
  function phase(d) {
    const days = (d.getTime() - Date.UTC(2000, 0, 6, 18, 14)) / 86400000;
    return ((days / 29.530588853) % 1 + 1) % 1;
  }
  function phaseSaid(p) {
    return ['a new moon', 'a waxing crescent', 'a half moon, growing', 'a waxing moon, nearly full', 'a full moon', 'a waning moon, just past full',
      'a half moon, shrinking', 'a waning crescent'][Math.round(p * 8) % 8];
  }
  /** The lit part of a moon of radius `r`, as a path. */
  function litPart(p, r) {
    // The lit part: the bright limb's half circle, and the edge of the dark across it.
    const bend = Math.cos(2 * Math.PI * p) * r, right = p < 0.5;
    return 'M0 ' + -r + 'A' + r + ' ' + r + ' 0 0 ' + (right ? 1 : 0) + ' 0 ' + r +
      'A' + Math.abs(bend).toFixed(2) + ' ' + r + ' 0 0 ' + ((bend > 0) === right ? 0 : 1) + ' 0 ' + -r + 'Z';
  }
  /** `day`: that night's moon, or tonight's. */
  function moon(day) {
    const p = phase(day ? dateOf(day) : new Date());
    // The dark seas of the near side, roughly where they are, and their edges roughened by the filter.
    const seas = [[-34, -46, 25, 19], [-66, -8, 17, 30], [-24, 20, 19, 13], [-44, 44, 11, 9], [16, -42, 18, 16], [38, -18, 19, 15], [60, 4, 11, 16], [44, 22, 8, 11], [70, -34, 7, 10], [-14, -12, 9, 6]];
    const box = h('div', { class: 'moon', role: 'img', 'aria-label': (day ? 'The moon that night, ' : 'Tonight’s moon, ') + phaseSaid(p) });
    // Markup of this file's own, from numbers alone.
    box.innerHTML = '<svg viewBox="-110 -110 220 220" aria-hidden="true"><defs>' +
      '<filter id="edge" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="1.500"/></filter>' +
      '<filter id="rough" x="-30%" y="-30%" width="160%" height="160%"><feTurbulence type="fractalNoise" baseFrequency=".028" numOctaves="4" seed="11"/>' +
      '<feDisplacementMap in="SourceGraphic" scale="38" xChannelSelector="R" yChannelSelector="G"/><feGaussianBlur stdDeviation="2.200"/></filter>' +
      '<filter id="dust" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".07" numOctaves="4" seed="4"/>' +
      '<feColorMatrix values="0 0 0 0 .38  0 0 0 0 .35  0 0 0 0 .28  0 0 0 2.600 -1.150"/><feComposite in2="SourceGraphic" operator="in"/></filter>' +
      '<radialGradient id="round" cx="50%" cy="50%" r="50%"><stop offset=".7" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".34"/></radialGradient>' +
      '<mask id="litMask"><path d="' + litPart(p, 100) + '" fill="#fff" filter="url(#edge)"/></mask><clipPath id="disc"><circle r="100"/></clipPath></defs>' +
      '<g clip-path="url(#disc)"><circle class="moon-dark" r="100"/><g mask="url(#litMask)"><circle class="moon-lit" r="100"/><g filter="url(#rough)">' +
      seas.map((s) => '<ellipse class="moon-sea" cx="' + s[0] + '" cy="' + s[1] + '" rx="' + s[2] + '" ry="' + s[3] + '"/>').join('') +
      '</g><circle r="100" filter="url(#dust)" opacity=".5"/><circle r="100" fill="url(#round)"/></g></g></svg>';
    return box;
  }
  /** That night's moon, small, behind its number: the shaded side stays pale enough to read the number on. */
  function nightMoon(day) {
    const s = h('span', { class: 'disc', 'aria-hidden': 'true' });
    s.innerHTML = '<svg viewBox="-51 -51 102 102"><circle class="moon-shade" r="50"/><path class="moon-lit" d="' + litPart(phase(dateOf(day)), 50) + '"/></svg>';
    return s;
  }

  /* ---- the frame ---- */

  const VIEWS = {};
  //: The views a way in is made on: the only ones the private half itself is kept for.
  const MAKING = ['unlock', 'passphrase', 'recovery', 'face'];
  function go(view, arg) {
    if (S.gone) return;
    if (S.raw && MAKING.indexOf(view) < 0) { S.raw.fill(0); S.raw = null; }   // reading needs only the key that cannot be taken out
    if (!$('toast').querySelector('button')) $('toast').hidden = true;
    S.view = view; S.arg = arg === undefined ? null : arg;
    draw();
    window.scrollTo(0, 0);
    const first = $('main').querySelector('[data-first]') || $('main').querySelector('h1');
    if (first) { if (first.tagName === 'H1') first.tabIndex = -1; first.focus({ preventScroll: true }); }
  }
  function draw() {
    P.dataset.view = S.view;
    P.classList.toggle('with-moon', ['passphrase', 'recovery', 'remove', 'lost', 'ways', 'dream', 'edit'].indexOf(S.view) >= 0);
    P.classList.remove('typing', 'finding');
    drawTop();
    $('main').replaceChildren(...[].concat(VIEWS[S.view](S.arg)));
  }
  function drawTop() {
    const right = [];
    if (S.open && S.view === 'tonight') right.push(button('quiet', 'My dreams', () => go('mine')));
    // While a dream is being changed the only way out is Save, Cancel or Lock, which each say what becomes of the words.
    else if (S.open && (S.view === 'mine' || S.view === 'dream')) right.push(button('quiet', 'Lock settings', () => go('ways')));
    if (S.open) right.push(button('quiet', 'Lock', () => lock('asked')));
    else if ((S.view === 'tonight' || S.view === 'saved') && S.state.exists) {
      right.push(button('quiet', [icon('lock'), 'Open my dreams'], openMine, { id: 'openMine' }));
    }
    $('topRight').replaceChildren(...right);
  }
  function toast(words, undo) {
    const t = $('toast');
    clearTimeout(toast.off);
    t.replaceChildren(h('span', { text: words }), undo ? button('quiet', 'Undo', () => { t.hidden = true; undo(); }) : '');
    t.hidden = false;
    toast.off = setTimeout(() => { t.hidden = true; }, undo ? 9000 : 4500);
  }
  function errorLine() { return h('p', { class: 'wrong', role: 'alert', hidden: true }); }
  function fail(line, words) { line.textContent = words; line.hidden = !words; }
  /** Run one thing at a time, with its button saying so. */
  async function work(btn, busyWords, line, run) {
    if (S.busy) return;
    S.busy = true;
    const was = [...btn.childNodes];
    btn.disabled = true;
    if (busyWords) btn.replaceChildren(busyWords);
    if (line) fail(line, '');
    try { await run(); } catch (e) {
      if (line && line.isConnected) fail(line, wordsFor(e)); else toast(wordsFor(e));
    } finally {
      S.busy = false; S.touched = Date.now();
      if (btn.isConnected) { btn.replaceChildren(...was); btn.disabled = false; }
    }
  }
  function wordsFor(e) {
    if (e instanceof Offline) return e.message + ' Try again when there is one.';
    if (e && e.name === 'NotAllowedError') return checkSaid() + ' was not used.';
    if (e && e.name === 'InvalidStateError') return 'This device can open the journal already.';
    if (e && e.name === 'SecurityError') return 'Passkeys need Rouh opened at its own name.';
    return (e && e.message) || 'That did not work. Try again.';
  }
  const checkSaid = () => checkName.charAt(0).toUpperCase() + checkName.slice(1);

  /* ---- Tonight: write a dream ---- */

  function dayPicker(day, changed) {
    const pick = h('input', { type: 'date', value: day, max: today(), 'aria-label': 'The day you woke from it', class: 'day-in' });
    const shown = h('span', { text: longDay(day) });
    pick.addEventListener('change', () => {
      if (!pick.value || pick.value > today()) pick.value = today();
      shown.textContent = longDay(pick.value);
      changed(pick.value);
    });
    pick.addEventListener('click', () => { try { pick.showPicker(); } catch (e) { /* the field opens by itself */ } });
    return h('label', { class: 'day' }, shown, icon('down'), pick);
  }
  function wordsBox(value, hint, changed) {
    // Nothing of it to a spelling service, a writing assistant or a password manager.
    const box = h('textarea', { class: 'words', 'aria-label': 'The dream', placeholder: hint, rows: 6, spellcheck: 'false', autocomplete: 'off',
      autocapitalize: 'sentences', writingsuggestions: 'false', 'data-gramm': 'false', 'data-enable-grammarly': 'false', 'data-lpignore': 'true', 'data-1p-ignore': true, value: value });
    const fit = () => { box.style.height = 'auto'; box.style.height = box.scrollHeight + 'px'; };
    box.addEventListener('input', () => { fit(); changed(box.value); });
    box.addEventListener('focus', () => P.classList.add('typing'));
    box.addEventListener('blur', () => setTimeout(() => { if (ROOT.activeElement !== box) P.classList.remove('typing'); }, 300));
    requestAnimationFrame(fit);
    return box;
  }

  VIEWS.tonight = function () {
    if (!S.state.exists) return VIEWS.welcome();
    let d = S.draft && !S.draft.rev ? S.draft : { uid: newUid(), date: today(), words: '' };
    const line = errorLine();
    const save = button('main', 'Save', () => work(save, 'Saving', line, async () => {
      if (!pinHolds()) throw new Error('This journal’s lock is not the one this device knows. Open it once here, then save.');
      clearTimeout(draftSoon);
      const item = { uid: d.uid, pub: S.state.public_key, sealed: await L.seal(S.state.public_key, d.uid, d) };
      let later = false;
      try { await ask('add', { uid: item.uid, sealed: item.sealed }); } catch (e) {
        if (e.status === 409) {   // begun in another tab, and kept from there: this is a dream of its own
          item.uid = newUid(); item.sealed = await L.seal(S.state.public_key, item.uid, d);
          await ask('add', { uid: item.uid, sealed: item.sealed });
        } else if (e instanceof Offline && wait(item)) later = true;
        else throw e;
      }
      dropDraft();
      if (!later) S.state.count++;
      if (S.open) {
        S.dreams.set(item.uid, { uid: item.uid, rev: 1, waiting: later, date: d.date, words: d.words, savedAt: Date.now() / 1000, sealed: item.sealed });
        S.total++;
      }
      go('saved', { later: later, date: d.date });
    }), { disabled: !d.words.trim() });
    const box = wordsBox(d.words, 'A few words are enough', (v) => {
      d = { uid: d.uid, date: d.date, words: v };
      save.disabled = !v.trim();
      typing(d);
    });
    const note = S.note; S.note = '';
    return [moon(), h('section', { class: 'write' },
      h('h1', { text: 'What did you dream?' }),
      note && h('p', { class: 'note', role: 'status', text: note }),
      dayPicker(d.date, (day) => { d = { uid: d.uid, date: day, words: d.words }; if (d.words.trim()) typing(d); }),
      box, line,
      h('div', { class: 'foot' }, save, !S.state.count && h('p', { class: 'small', text: 'Nothing to unlock now. Reading it later takes ' + (canPasskey && passkeysHere().length ? checkName + ' or ' : '') + 'your ' + passName() + '.' })))];
  };

  VIEWS.saved = function (was) {
    const later = was.later;
    return [moon(), h('section', { class: 'write' },
      h('h1', { text: later ? 'Kept on this device' : new Date().getHours() < 6 ? 'Kept. Sleep well.' : 'Kept.', role: 'status' }),
      later && h('p', { class: 'lede', text: 'There is no connection. It is sealed here, and goes to your journal by itself when Rouh is back.' }),
      !later && h('p', { class: 'lede', text: longDay(was.date) }),
      h('div', { class: 'foot' }, S.open && button('main', 'Read my dreams', () => go('mine')), button(S.open ? 'link' : 'second', 'Write another', () => go('tonight'))))];
  };

  /* ---- Unlock ---- */

  async function openMine() {
    if (canPasskey && passkeysHere().length) {
      let why = '';
      await work($('openMine'), 'Opening', null, () => withPasskey().catch((e) => { if (e.name !== 'NotAllowedError') why = wordsFor(e); }));
      if (S.open) { go('mine'); return; }
      go('unlock', { why: why });
      return;
    }
    go('unlock');
  }
  async function withPasskey() {
    const ways = passkeysHere();
    let got;
    try { got = await (mac ? L.askMac(ways) : L.askPasskey(ways)); } catch (e) { if (mac && e.name === 'KeyGone') mac.dead = true; throw e; }
    const w = ways.find((x) => x.credential === got.credential);
    const raw = w && await L.unwrap('passkey', got.secret, w.envelope, S.state.public_key);
    if (!raw) throw new Error('That passkey does not open this journal.');
    await came(raw);
  }
  /** Opened with `raw`: for reading, or (from Ways in) for making another way in. */
  async function came(raw) {
    await opened(raw);
    S.raw = raw;
  }

  //: What the person made up is called: PIN, or passphrase when it has letters in it.
  const passName = () => { const w = envelopeOf('passphrase'); return w && !w.pin && !w.elsewhere ? 'passphrase' : 'PIN'; };
  /** The private half, for the right PIN or passphrase; null for a wrong one from before PINs. */
  async function byWords(words) {
    // Read again first: a PIN changed on another device would make the right one a wrong try.
    S.state = Object.assign(S.state, await ask('state'));
    const w = envelopeOf('passphrase');
    if (!w || !w.held) return w && L.unwrap('passphrase', words, w.envelope, S.state.public_key);
    const h1 = await L.held(words, w);
    return L.unwrapHeld(h1.key, (await ask('pin', { check: h1.check })).envelope, S.state.public_key);
  }

  /** `next`: where to go once open. Without one, the dreams. */
  VIEWS.unlock = function (arg) {
    const a = Object.assign({}, arg), line = errorLine(), pass = envelopeOf('passphrase'), here = !!pass && !pass.elsewhere;
    if (!here && a.way !== 'recovery') {
      a.way = 'recovery';
      a.why = 'This journal was brought here from another machine, and its PIN stayed there. The recovery key opens it, and then you set a PIN again.';
    }
    const key = a.way === 'recovery', name = passName();
    const quicker = !!(a.next && a.next.arg && a.next.arg.read);
    const box = h('input', key ? { type: 'text', id: 'secret', class: 'field key-in', autocomplete: 'off', autocapitalize: 'characters', spellcheck: 'false',
      placeholder: 'XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX', 'data-first': true }
      : { type: 'password', id: 'secret', class: 'field', autocomplete: 'current-password', inputmode: name === 'PIN' ? 'numeric' : 'text', 'data-first': true });
    const go2 = h('button', { class: 'main', type: 'submit' }, quicker ? 'Next' : 'Open');
    const form = h('form', { class: 'stack', on: { submit: (e) => {
      e.preventDefault();
      if ($('why')) $('why').remove();
      if (!box.value.trim()) { fail(line, key ? 'Type the recovery key first.' : 'Type the ' + name + ' first.'); return; }
      work(go2, 'Opening', line, async () => {
        let raw = null;
        if (key) {
          const secret = await L.readRecoveryKey(box.value), w = envelopeOf('recovery');
          raw = w && await L.unwrap('recovery', secret, w.envelope, S.state.public_key);
        } else try { raw = await byWords(box.value); } catch (e) { box.select(); throw e; }
        if (!raw) { box.select(); throw new Error(key ? 'That is not this journal’s recovery key. It may be an older one.' : 'That is not the passphrase.'); }
        await came(raw);
      }).then(() => { if (S.raw) { if (key && !a.next) go('passphrase', { forgot: true }); else done(a.next); } });
    } } },
      h('label', { for: 'secret', text: key ? 'Recovery key' : name === 'PIN' ? 'PIN' : 'Passphrase' }),
      // Tells a password manager that this is not the password that signs the person in to Rouh.
      !key && h('input', { type: 'text', name: 'username', autocomplete: 'username', value: 'Dream journal', class: 'offscreen', tabindex: '-1', 'aria-hidden': 'true', readonly: true }),
      box, line, go2);
    const other = [];
    if (canPasskey && passkeysHere().length && !(mac && mac.dead)) other.push(button('link', 'Use ' + checkName, (e) => work(e.currentTarget, 'Asking', line, withPasskey).then(() => { if (S.raw) done(a.next); })));
    // The first time on a device is typed, so the way to the quicker one is here until it is made.
    if (canPasskey && !passkeysHere().length && !a.next) other.push(button('link', 'Use ' + checkName + ' from now on', () => go('unlock', { way: a.way, next: { view: 'face', arg: { read: true } } })));
    if (!key || here) other.push(key ? button('link', 'Use the ' + name, () => go('unlock', { next: a.next })) : button('link', 'I forgot it: use the recovery key', () => go('unlock', { way: 'recovery', next: a.next })));
    if (key) other.push(button('link', 'I have lost every way in', () => go('lost')));
    return [moon(), h('section', { class: 'narrow' },
      h('h1', { text: quicker ? 'Turn on ' + checkName : a.next ? 'First, show it is you' : 'Open your dreams' }),
      quicker && h('p', { class: 'lede', text: 'Open it the usual way once more. Then ' + checkName + ' does it.' }), a.why && h('p', { class: 'small', id: 'why', role: 'status', text: a.why }), form, h('div', { class: 'links' }, other),
      button('link dimmer', 'Back', () => go(a.next ? 'ways' : 'tonight')))];
  };
  function done(next) { if (next) go(next.view, next.arg); else go('mine'); }

  /* ---- My dreams ---- */

  VIEWS.mine = function () {
    const cal = h('div', { class: 'cal' }), list = h('div', { class: 'list' });
    const find = h('input', { type: 'search', id: 'find', class: 'field find', placeholder: 'Find a dream', 'aria-label': 'Find a dream', autocomplete: 'off', spellcheck: 'false', value: S.find });
    let turn = 0, sought = '';
    async function show() {
      const mine = ++turn, find1 = S.find.trim().toLowerCase();
      P.classList.toggle('finding', !!find1);
      const paint = (busy) => { cal.replaceChildren(...calendar(busy, find1, show)); list.replaceChildren(...rows(busy, find1, show)); };
      paint(true);
      try { if (find1) await everything(); else await monthWhole(S.month); } catch (e) { toast(wordsFor(e)); }
      if (mine !== turn || !S.open || !cal.isConnected) return;
      // A search shows the month of the newest dream it finds.
      const got = find1 && find1 !== sought ? dreamsOf((d) => matches(d, find1))[0] : null;
      if (got) S.month = got.date.slice(0, 7);
      sought = find1;
      paint(false);
    }
    find.addEventListener('input', () => { S.find = find.value; S.night = ''; show(); });
    S.show = show;
    setTimeout(show, 0);
    return [h('div', { class: 'opened' }, cal,
      h('div', { class: 'side' }, h('div', { class: 'bar' }, h('span', { class: 'find-wrap' }, icon('find'), find), button('main', 'Write a dream', () => go('tonight'))), list))];
  };

  function calendar(busy, find, show) {
    const m = S.month, here = dreamsOf((d) => d.date.slice(0, 7) === m && (!find || matches(d, find))), by = new Map();
    here.forEach((d) => by.set(d.date, (by.get(d.date) || []).concat([d])));
    const first = dateOf(m + '-01'), days = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate(), lead = (first.getDay() + 6) % 7;
    const older = !S.all || dreamsOf((d) => d.date < m).length > 0;
    const step = (by1) => () => { S.month = monthStep(m, by1); S.night = ''; show(); };
    const cells = [];
    for (let i = 0; i < lead; i++) cells.push(h('span', { class: 'night none' }));
    for (let n = 1; n <= days; n++) {
      const day = m + '-' + pad(n), had = by.get(day), now = day === today() ? ' now' : '';
      cells.push(had ? button('night lit' + now + (had.length > 1 ? ' two' : '') + (S.night === day ? ' on' : ''), [nightMoon(day), h('span', { class: 'num', text: String(n) })], () => {
        if (had.length === 1) { go('dream', had[0].uid); return; }
        S.night = S.night === day ? '' : day; show();
      }, { 'aria-label': longDay(day) + ', ' + counted(had.length, 'dream', 'dreams') })
        : h('span', { class: 'night' + now + (day > today() ? ' later' : ''), text: String(n) }));
    }
    const all = find ? dreamsOf((d) => matches(d, find)).length : 0;
    const head = find ? h('h1', null, all ? counted(all, 'dream', 'dreams') : busy ? 'Looking' : 'Nothing found') : null;
    const words = here.length ? counted(here.length, 'dream', 'dreams') : busy ? 'Reading' : 'No dreams';
    return [h('div', { class: find ? 'cal-top found' : 'cal-top', 'aria-live': 'polite' }, head || h('h1', null, words, ' ', h('span', { class: 'in', text: 'in ' + monthName(m) })),
      (!find || all > 0) && h('div', { class: 'turn' }, find && h('span', { text: monthName(m) }), button('round', icon('back'), step(-1), { 'aria-label': 'The month before', disabled: !older }),
        m < today().slice(0, 7) ? button('round', icon('on'), step(1), { 'aria-label': 'The month after' }) : h('span', { class: 'round gone' }))),
      (!find || all > 0) && h('div', { class: 'nights' }, ['M', 'T', 'W', 'T', 'F', 'S', 'S'].map((x) => h('span', { class: 'week', 'aria-hidden': 'true', text: x })), cells)].filter(Boolean);
  }

  const matches = (d, find) => d.words.toLowerCase().includes(find) || longDay(d.date).toLowerCase().includes(find);
  function rows(busy, find, show) {
    const test = find ? (d) => matches(d, find)
      : S.night ? (d) => d.date === S.night : (d) => d.date.slice(0, 7) === S.month;
    const got = dreamsOf(test), out = [];
    if (S.night && !find) out.push(button('link', 'All of ' + monthName(S.month), () => { S.night = ''; show(); }));
    // The day once for each night, however many dreams it had; the month only where dreams of several are listed.
    got.slice(0, 60).forEach((d, i) => out.push(h('button', { type: 'button', class: 'row', 'aria-label': longDay(d.date) + ': ' + d.words.slice(0, 200), on: { click: () => go('dream', d.uid) } },
      h('span', { class: 'row-day' }, (!i || got[i - 1].date !== d.date) && [h('b', { text: String(Number(d.date.slice(8))) }), find && h('span', { text: said(d.date, { month: 'short', year: 'numeric' }) })].filter(Boolean)),
      h('span', { class: 'row-words', text: d.broken ? 'This one does not open. It may have been damaged where it is kept.' : d.words }),
      d.waiting && h('span', { class: 'row-wait', text: 'On this device until Rouh is back' }))));
    if (got.length > 60) out.push(h('p', { class: 'small', text: 'The newest 60 are shown. Another word finds fewer.' }));
    if (!got.length && !find && !busy) {
      out.push(h('p', { class: 'lede', text: S.total ? 'Nothing was written down this month.' : 'The first one lights its night.' }));
    }
    return out;
  }

  /* ---- One dream ---- */

  VIEWS.dream = function (uid) {
    const d = S.dreams.get(uid);
    if (!d) return VIEWS.mine();
    const line = errorLine();
    return [moon(d.date), h('article', { class: 'one' },
      button('link back', [icon('back'), 'My dreams'], () => go('mine')),
      h('h1', { text: longDay(d.date) }),
      h('p', { class: 'dream', text: d.broken ? 'This one does not open. It may have been damaged where it is kept.' : d.words }), line,
      h('div', { class: 'acts' }, !d.broken && button('second', 'Edit', () => go('edit', uid)),
        button('second', 'Delete', (e) => work(e.currentTarget, 'Deleting', line, async () => {
          if (!d.waiting) await ask('delete', { uid: uid });
          keep(KEEP.out, waiting().filter((w) => w.uid !== uid));
          S.dreams.delete(uid); S.total--; if (!d.waiting) S.state.count--;
          go('mine');
          toast('Deleted.', async () => {
            if (!S.open) { toast('The journal locked before Undo was pressed.'); return; }
            try {
              await ask('add', { uid: uid, sealed: d.sealed });
              S.dreams.set(uid, Object.assign({}, d, { rev: 1, waiting: false })); S.total++; S.state.count++;
              if (S.view === 'mine') go('mine');
            } catch (err) { toast(wordsFor(err)); }
          });
        }))))];
  };

  VIEWS.edit = function (uid) {
    const was = S.dreams.get(uid), line = errorLine();
    let d = { uid: uid, rev: was.rev, date: was.date, words: was.words };
    const save = button('main', 'Save', () => work(save, 'Saving', line, async () => {
      clearTimeout(draftSoon);
      const sealed = await L.seal(S.open.pub, uid, d);
      let rev = d.rev, later = false;
      if (was.waiting) later = wait({ uid: uid, sealed: sealed, pub: S.open.pub });   // not sent yet: it goes as it is now
      else try { rev = (await ask('change', { uid: uid, sealed: sealed, rev: d.rev })).rev; } catch (e) {
        if (e instanceof Offline && wait({ uid: uid, sealed: sealed, rev: d.rev, pub: S.open.pub })) later = true;
        else if (e.status === 409) throw new Error('This dream was changed on another device. Copy your words, go back and open it again.');
        else throw e;
      }
      dropDraft();
      S.dreams.set(uid, Object.assign({}, was, { date: d.date, words: d.words, rev: rev, sealed: sealed, waiting: !!was.waiting }));
      go('dream', uid);
      if (later) toast('No connection. The change is sealed on this device, and goes by itself when Rouh is back.');
    }));
    const box = wordsBox(d.words, '', (v) => { d = Object.assign({}, d, { words: v }); save.disabled = !v.trim(); typing(d); });
    return [moon(d.date), h('article', { class: 'one write' },
      h('h1', { text: 'Change this dream' }),
      dayPicker(d.date, (day) => { d = Object.assign({}, d, { date: day }); typing(d); }), box, line,
      h('div', { class: 'foot' }, save, button('second', 'Cancel', () => { dropDraft(); go('dream', uid); })))];
  };

  /* ---- Ways in ---- */

  VIEWS.ways = function () {
    const ways = S.state.ways, line = errorLine();
    const when = (at) => 'Since ' + said(dayOf(new Date(at * 1000)), { day: 'numeric', month: 'long', year: 'numeric' });
    const again = (view, arg) => () => go('unlock', { next: { view: view, arg: arg } });
    const row = (ico, name, words, act) => h('li', { class: 'way' }, icon(ico), h('div', null, h('b', { text: name }), words && h('p', { text: words })), act);
    const keys = ways.filter((w) => w.kind === 'passkey'), pass = envelopeOf('passphrase'), rec = envelopeOf('recovery');
    const list = keys.map((w) => row('face', w.name, when(w.made_at) + (w.host !== location.hostname ? ', at ' + w.host + ' only' : ''), button('second small-b', 'Remove', () => go('remove', w.id), { 'aria-label': 'Remove ' + w.name })));
    if (pass) list.push(row('words', pass.pin || pass.elsewhere ? 'PIN' : 'Passphrase', pass.elsewhere ? 'Works only on the machine it was set on' : '',
      button('second small-b', pass.elsewhere ? 'Set again' : pass.pin ? 'Change' : 'Change to a PIN', again('passphrase'), { 'aria-label': pass.pin ? 'Change the PIN' : 'Set a new PIN' })));
    if (rec) list.push(row('paper', 'Recovery key', '', button('second small-b', 'Replace', again('recovery', { replace: true }), { 'aria-label': 'Replace the recovery key' })));
    return [moon(), h('section', { class: 'middle' },
      button('link back', [icon('back'), 'My dreams'], () => go('mine')),
      h('h1', { text: counted(ways.length, 'way', 'ways') + ' to open it' }),
      ways.length > 1 && h('p', { class: 'lede', text: 'Any one of them is enough.' + (keys.length ? ' Lost a phone? Remove it here, and your dreams stay.' : '') }),
      h('ul', { class: 'ways' }, list), line,
      canPasskey && mac && passkeysHere().length ? mac.dead && button('second', 'Set up Touch ID again', again('face'))
        : canPasskey ? button(passkeysHere().length ? 'second' : 'main', 'Add ' + checkName + ' on this ' + device, again('face')) : inApp && h('p', { class: 'small', text: appWords() }))];
  };
  /** In Rouh for Mac's window, whose app says so to the window's own page. */
  function macApp() { try { return !!(/** @type {any} */ (window.top).rouhForMac); } catch (e) { return false; } }
  function appWords() {
    if (device === 'Mac' && mac) return 'Touch ID cannot be used on this Mac right now.';
    if (device === 'Mac' && macApp()) return 'Touch ID works here in the newest Rouh for Mac. Update it from its menu, the R at the top of the screen.';
    return 'This app cannot use ' + checkName + ' here yet. Open your Rouh in ' + (device === 'Mac' ? 'Safari or Chrome' : 'Safari') + ' to add it.';
  }

  VIEWS.remove = function (id) {
    const w = S.state.ways.find((x) => x.id === id), line = errorLine();
    const go2 = button('second danger', 'Remove it', () => work(go2, 'Removing', line, async () => {
      S.state = Object.assign(S.state, await ask('ways/remove', { id: id }));
      if (!byMac(w)) L.forgetPasskey(w.credential); else if (mac) L.forgetMac(w.credential);
      go('ways');
    }));
    return [moon(), h('section', { class: 'narrow' }, h('h1', { text: 'Remove ' + w.name + '?' }),
      h('p', { class: 'lede', text: (w.synced ? 'This passkey is shared by every device on the same keychain, so none of them will open the journal with it. ' : '')
        + 'Your dreams stay, and the other ways in still work.' }), line,
      h('div', { class: 'acts' }, go2, button('second', 'Keep it', () => go('ways'))))];
  };

  /* ---- making a way in: at setup, and later ---- */

  const NEW = { pass: '', raw: null, pub: '', key: null, setup: false };

  VIEWS.welcome = function () {
    return [moon(), h('section', { class: 'write' },
      h('h1', { text: 'A dream journal with a lock of its own' }),
      h('p', { class: 'lede', text: 'Write a dream half awake, with nothing to unlock. Reading them takes your face, your fingerprint or a PIN. Rouh’s memory, jobs and AI never see a word.' }),
      L.able ? h('div', { class: 'foot' }, button('main', 'Set it up', () => { NEW.setup = true; go('passphrase', {}); }), h('p', { class: 'small', text: (STEPS === 3 ? 'Three' : 'Two') + ' short steps, about two minutes.' }))
        : h('p', { class: 'wrong', text: 'This page needs a secure address (https) to lock anything. Open Rouh at its own name.' }))];
  };

  const STEPS = canPasskey || inApp ? 3 : 2;
  const stepLine = (n) => NEW.setup && h('p', { class: 'step', text: 'Step ' + n + ' of ' + STEPS });

  function pinProblem(p) {
    const n = p.normalize('NFKC').trim().length;
    return n < PIN_LEAST ? 'At least ' + PIN_LEAST + ' digits. This has ' + n + '.' : '';
  }

  /** `forgot`: opened with the recovery key a moment ago. */
  VIEWS.passphrase = function (arg) {
    const a = arg || {}, line = errorLine();
    const one = h('input', { type: 'password', id: 'pass1', class: 'field', autocomplete: 'new-password', inputmode: 'numeric', 'data-first': true });
    const two = h('input', { type: 'password', id: 'pass2', class: 'field', autocomplete: 'new-password', inputmode: 'numeric' });
    // A phone shows its number keys, and its letters for whoever wants words. A computer's keyboard has both already.
    const letters = button('link', 'Use letters', () => {
      const now = one.inputMode === 'numeric' ? 'text' : 'numeric';
      one.inputMode = two.inputMode = now;
      letters.textContent = now === 'text' ? 'Use numbers' : 'Use letters';
      one.focus();
    }, { hidden: !matchMedia('(pointer: coarse)').matches });
    const show = h('input', { type: 'checkbox', id: 'showPass', on: { change: () => { one.type = two.type = show.checked ? 'text' : 'password'; } } });
    const next = h('button', { class: 'main', type: 'submit' }, NEW.setup ? 'Next' : 'Save the PIN');
    const form = h('form', { class: 'stack', on: { submit: (e) => {
      e.preventDefault();
      const bad = pinProblem(one.value) || (one.value !== two.value ? 'The two are not the same.' : '');
      if (bad) { fail(line, bad); return; }
      if (NEW.setup) { NEW.pass = one.value; go('recovery', {}); return; }
      work(next, 'Saving', line, async () => {
        S.state = Object.assign(S.state, await ask('ways/add', { way: await L.wrapHeld(one.value, S.raw, S.open.pub) }));
        go(a.forgot ? 'mine' : 'ways');
        toast('The new ' + passName() + ' is saved.');
      });
    } } },
      h('input', { type: 'text', name: 'username', autocomplete: 'username', value: 'Dream journal', class: 'offscreen', tabindex: '-1', 'aria-hidden': 'true', readonly: true }),
      h('label', { for: 'pass1', text: 'PIN' }), one, letters, h('label', { for: 'pass2', text: 'The same again' }), two,
      h('label', { class: 'tick', for: 'showPass' }, show, 'Show what I type'), line, next);
    return [moon(), h('section', { class: 'narrow' }, stepLine(1),
      h('h1', { text: NEW.setup ? 'Choose a PIN' : 'A new PIN' }),
      h('p', { class: 'lede', text: '4 digits or more.' }),
      form, h('p', { class: 'small', text: 'A short PIN keeps out anybody who picks up your phone. Somebody who took over the computer Rouh itself runs on could work it out. A longer one, or a few words, is much harder.' }), button('link dimmer', a.forgot ? 'Not now' : NEW.setup ? 'Back' : 'Cancel', () => { if (NEW.setup) { NEW.setup = false; go('tonight'); } else go(a.forgot ? 'mine' : 'ways'); }))];
  };

  /** Copy, the new way and then the old one, for a browser that refuses the first. */
  async function copied(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch (e) { /* the old way, then */ }
    const box = h('textarea', { class: 'off', readonly: true, 'aria-hidden': 'true' });
    box.value = text; P.append(box); box.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { /* neither */ }
    box.remove();
    return ok;
  }

  VIEWS.recovery = function (arg) {
    const a = arg || {}, line = errorLine(), slot = h('div', { class: 'stack' });
    let about, title, back;
    const plainly = h('p', { class: 'plainly', text: 'Lose the PIN, every device and this key, and your dreams stay locked for good. Rouh has no spare key.' });
    (async () => {
      await null;   // the rest of the view is made first
      if (!NEW.key) NEW.key = await L.recoveryKey();
      if (a.check) check(); else paper();
    })();
    function paper() {
      const said1 = NEW.key.said;
      about.hidden = plainly.hidden = back.hidden = false;
      title.textContent = 'Save your recovery key'; line.textContent = '';
      const copy = button('second', 'Copy', async () => {
        if (await copied(said1)) { copy.textContent = 'Copied. Now paste it somewhere safe'; line.textContent = ''; }
        else fail(line, 'The browser would not copy it. Write it down or print it.');
      });
      slot.replaceChildren(h('p', { class: 'key', 'aria-label': 'Recovery key', translate: 'no' }, said1.split('-').map((g) => h('span', { text: g }))),
        h('div', { class: 'acts' }, copy, button('second', 'Print', () => {
          $('paper').replaceChildren(h('h1', { text: 'Dream journal: recovery key' }), h('p', { class: 'key' }, said1),
            h('p', { text: 'Made on ' + longDay(today()) + ' at ' + location.hostname + '. It opens the journal when the PIN and every device are lost. Anybody who has it, and can sign in to this Rouh, can read the dreams.' }));
          window.print();
        })), line, plainly,
        button('main', 'I have saved it', check));
    }
    function check() {
      about.hidden = plainly.hidden = back.hidden = true;
      title.textContent = 'Check your copy'; line.textContent = '';
      const box = h('input', { type: 'text', id: 'last4', class: 'field key-in short', maxlength: 9, autocomplete: 'off', autocapitalize: 'characters', spellcheck: 'false' });
      const next = h('button', { class: 'main', type: 'submit' }, !NEW.setup ? 'Use this key' : STEPS === 2 ? 'Open my journal' : 'Next');
      slot.replaceChildren(h('form', { class: 'stack', on: { submit: (e) => {
        e.preventDefault();
        const typed = box.value.toUpperCase().replace(/[\s-]/g, '').replace(/O/g, '0').replace(/[IL]/g, '1');
        if (typed !== NEW.key.said.slice(-4)) { fail(line, 'Those are not its last four.'); box.select(); return; }
        work(next, 'Locking', line, a.replace ? replace : create);
      } } }, h('label', { for: 'last4', text: 'Type the last four characters of the recovery key, from the copy you saved' }), box, line, next),
        button('link', 'Show it again', paper));
      box.focus();
    }
    async function replace() {
      S.state = Object.assign(S.state, await ask('ways/add', { way: { kind: 'recovery', envelope: await L.wrap('recovery', NEW.key.raw, S.raw, S.open.pub) } }));
      NEW.key = null;
      go('ways');
      toast('The new recovery key works. The old one no longer does.');
    }
    return [moon(), h('section', { class: 'narrow' }, stepLine(2),
      title = h('h1', { text: 'Save your recovery key' }),
      about = h('p', { class: 'lede' }, 'It opens the journal if you forget the PIN. Print it, or put it in your password manager.'),
      slot, back = button('link dimmer', NEW.setup ? 'Back' : 'Cancel', () => { if (NEW.setup) go('passphrase', {}); else { NEW.key = null; go('ways'); } }))];
  };

  /** The journal is made: only now, with the recovery key proved. */
  async function create() {
    const b = await L.born(), proof = await L.proofOf(b.raw);
    const ways = [await L.wrapHeld(NEW.pass, b.raw, b.pub),
      { kind: 'recovery', envelope: await L.wrap('recovery', NEW.key.raw, b.raw, b.pub) }];
    S.state = await ask('start', { public_key: b.pub, proof_hash: await L.proofHash(proof), ways: ways });
    NEW.pass = ''; NEW.key = null;
    await came(b.raw);
    if (canPasskey || inApp) go('face'); else { NEW.setup = false; go('tonight'); toast('Your journal is ready.'); }
  }

  /** `read`: come to on the way to the dreams, and going on to them. */
  VIEWS.face = function (arg) {
    const line = errorLine(), read = !!(arg && arg.read);
    let made = null;
    const leave = () => {
      const first = NEW.setup;
      NEW.setup = false;
      go(first ? 'tonight' : read ? 'mine' : 'ways');
      if (first && canPasskey) toast('Your journal is ready.');
    };
    if (!canPasskey) {
      return [moon(), h('section', { class: 'narrow' }, stepLine(3), h('h1', { text: 'Your journal is ready' }), h('p', { class: 'lede', text: appWords() }), button('main', 'Write a dream', leave))];
    }
    const act = button('main', 'Use ' + checkName, () => work(act, 'Asking', line, async () => {
      const old = mac ? passkeysHere() : [];
      if (!made) made = await (mac ? L.makeMac() : L.makePasskey('Dream journal', passkeysHere()));
      if (!made.secret) {
        // Some devices give the secret only when a passkey is used, not as it is made: used once, then.
        try {
          made.secret = (await L.askPasskey([{ credential: made.credential, transports: made.transports }])).secret;
        } catch (e) {
          if (e instanceof L.NoSecret) { L.forgetPasskey(made.credential); made = null; throw new Error(checkSaid() + ' on this device cannot lock a journal. Use the ' + passName() + ' here.'); }
          throw new Error('Nearly there. Press it once more.');
        }
      }
      const way = { kind: 'passkey', name: mac ? 'Touch ID in the Mac app' : device, credential: made.credential, transports: made.transports, synced: made.synced, host: location.hostname,
        envelope: await L.wrap('passkey', made.secret, S.raw, S.open.pub) };
      S.state = Object.assign(S.state, await ask('ways/add', { way: way }));
      if (mac) {
        mac.ids.push(made.credential); mac.dead = false;
        // Set up again: the new one works, so the one it replaces goes.
        for (const w of old) { S.state = Object.assign(S.state, await ask('ways/remove', { id: w.id })); L.forgetMac(w.credential); }
      }
      leave();
      if (S.view !== 'tonight') toast(checkSaid() + ' opens the journal on this ' + device + ' now.');
    }));
    return [moon(), h('section', { class: 'narrow' }, stepLine(3),
      h('h1', { text: 'Open it with ' + checkName }),
      h('p', { class: 'lede', text: read ? 'It opens your dreams now, and every time after.' : (checkName === 'Face ID' ? 'One look at this ' : checkName === 'Touch ID' ? 'One touch on this ' : 'Your face, finger or PIN on this ') + device + ' opens it. The ' + passName() + ' still does too.' }), line, act,
      button('link dimmer', 'Not now', leave))];
  };

  /* ---- every way in lost ---- */

  VIEWS.lost = function () {
    const line = errorLine();
    const go2 = button('second', 'Erase it in seven days', () => work(go2, 'Asking', line, async () => {
      S.state = Object.assign(S.state, await ask('erase', { sure: true }));
      S.note = eraseNote();
      go('tonight');
    }));
    return [moon(), h('section', { class: 'narrow' }, h('h1', { text: 'Rouh cannot open it for you' }),
      h('p', { class: 'lede', text: 'The dreams are locked with keys that were yours, and Rouh has no spare one. Look for the recovery key once more: a printed page, or your password manager.' }),
      h('p', { class: 'lede', text: 'If it is truly gone, you can erase the journal and begin a new one. It waits seven days first, and opening it in that time stops it.' }), line,
      h('div', { class: 'acts' }, button('main', 'Try a key again', () => go('unlock', { way: 'recovery' })), go2))];
  };

  /* ---- beginning ---- */

  // A phone's keyboard covers the page rather than making it shorter. While a dream is typed the page is as tall
  // as what is left to see, so the box scrolls inside itself, its last line and Save always in view.
  if (window.visualViewport) {
    const fit = () => {
      document.documentElement.style.setProperty('--seen', visualViewport.height + 'px');
      document.documentElement.style.setProperty('--off', visualViewport.offsetTop + 'px');
    };
    visualViewport.addEventListener('resize', fit); visualViewport.addEventListener('scroll', fit); fit();
  }
  // Pressing Save must not first close the keyboard, which would move Save away from under the finger.
  $('main').addEventListener('mousedown', (e) => {
    if (P.classList.contains('typing') && /** @type {Element} */ (e.target).closest('button')) e.preventDefault();
  });

  const eraseNote = () => 'This journal will be erased on ' + longDay(dayOf(new Date(S.state.erase_at * 1000))) + '. Opening it before then stops that.';
  async function begin() {
    mac = await L.macState();
    if (mac && mac.can) canPasskey = true;
    try { S.state = await ask('state'); } catch (e) {
      $('main').replaceChildren(h('section', { class: 'middle' }, h('h1', { text: 'Rouh is not answering' }), h('p', { class: 'lede', text: wordsFor(e) }),
        button('main', 'Try again', begin)));
      tell('ready');
      return;
    }
    if (S.state.exists) {
      if (takeDraft()) S.note = 'The dream you had begun is kept with the others.';
      if (S.state.erase_at) S.note = eraseNote();
      sendWaiting();
    }
    go('tonight');
    tell('ready');
  }

  // Rouh's own keys, handed on; and Escape, which first leaves a field and then the journal.
  const typingIn = () => { const n = ROOT.activeElement; return n && n.matches('textarea, input:not([type="checkbox"])') ? /** @type {HTMLElement} */ (n) : null; };
  window.addEventListener('keydown', (e) => {
    const key = e.key.toLowerCase(), at = typingIn();
    if (e.isComposing) return;
    if (key === 'escape') { if (at) at.blur(); else tell('close'); }
    else if (key === 'k' && (e.metaKey || e.ctrlKey)) tell('find');
    else if (e.altKey && !e.metaKey && !e.ctrlKey && (key === 'arrowleft' || key === 'arrowright') && !(at && /** @type {any} */ (at).value)) tell(key === 'arrowleft' ? 'before' : 'after');
    else return;
    e.preventDefault();
  });
  // What was wrong with the last try is not said of the next one.
  ROOT.addEventListener('input', () => ROOT.querySelectorAll('.wrong').forEach((n) => { /** @type {HTMLElement} */ (n).hidden = true; }));
  ROOT.addEventListener('focusin', () => { if (typingIn()) tell('typing'); });
  ROOT.addEventListener('focusout', () => setTimeout(() => { if (!typingIn()) tell('still'); }, 60));

  // The sheet once more inside the root, where the one in the head does not reach. Nothing is drawn without it.
  const dress = h('link', { rel: 'stylesheet', nonce: sheet.nonce, href: sheet.href });
  ['load', 'error'].forEach((ev) => dress.addEventListener(ev, () => { P.hidden = false; begin(); }, { once: true }));
  ROOT.prepend(dress);
})();
