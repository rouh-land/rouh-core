/* The dream journal, at /dream-journal (`rouh/dream_journal.py`, `rouh/web/dream_journal.py`).

   It is drawn on Rouh's own page, in a frame with a document of its own, and that is part of the
   lock: Rouh's page has features that read what is on the screen, count presses or hand words to a
   model. None of that is here. This file, dreamcrypt.js, dreamvoice.js and a style sheet are all that runs, and the
   document's own policy (its Content-Security-Policy) lets it talk to `/api/dream-journal/` and
   nowhere else. All of it is drawn in a closed shadow root (`ROOT`), so a script of the page around
   it finds an empty document here. The two say only fixed words to each other (`SAYS`).

   A dream is open or locked, as its owner chose. An open one is sent as words over the connection, and a
   draft of it waits in this browser as words. A locked one leaves this device only sealed, but when its owner
   asks for its picture or to explore it, and says yes to who then reads it (`VIEWS.consent`); in this browser
   it is kept only sealed (`KEEP`), except in the minute before the very first one, when there is no lock yet to
   seal it with. The opened key lives in this page's memory and goes when it locks: when another screen of Rouh
   takes its place (the page around it says so, and takes the frame away), when the page is left, after a minute
   out of sight, or after three minutes with nobody touching it. The open dreams stay on the screen.

   Locking a dream needs nothing unlocked, because sealing one needs only the public key. */
(function () {
  'use strict';

  const L = window.RouhDreamLock, V = window.RouhDreamVoice;
  const WORKLET = document.getElementById('journal').dataset.worklet;
  /** The night land's artwork, by name (`dreamart/`, `rouh/web/dream_journal.py`). */
  const ART = JSON.parse(document.getElementById('journal').dataset.art);
  const API = '/api/dream-journal/';
  const AWAY = 60 * 1000, IDLE = 3 * 60 * 1000, HALF = 5 * 60 * 1000;
  const PIN_LEAST = 4;

  const S = {
    /** What Rouh says of the journal (`dream_journal.state`); `exists` says whether it has a lock. */
    state: null,
    /** The opened journal {key, pub, proof}, or null. */
    open: null,
    /** The private half itself, only while a way in is being made. */
    raw: null,
    view: '', arg: null,
    /** The dreams read so far, by uid (`opened1`), and the chats about them. */
    dreams: new Map(), talks: new Map(),
    /** Whether every dream has been read, and where the next page starts. */
    all: false, next: '', total: 0, reading: null,
    find: '', finding: false,
    /** An answer being typed while a dream is explored: {uid, words}. */
    answer: null,
    draft: null, busy: false, gone: false, touched: Date.now(), hiddenAt: 0, note: ''
  };

  /* ---- small things ---- */

  // Opened by itself, not on Rouh's page: go to the journal's own address there.
  if (window.parent === window) { location.replace('/dream-journal'); return; }

  const sheet = /** @type {HTMLLinkElement} */ (document.querySelector('link[rel="stylesheet"]'));
  const ROOT = document.getElementById('journal').attachShadow({ mode: 'closed' });
  const $ = (id) => ROOT.getElementById(id);

  //: Everything this page ever says to the page around it, whole: which key was pressed that is Rouh's, whether a
  //: phone's keyboard is up, that it has begun, wants to close or needs a sign-in, and how many levels under its list the
  //: page in front is, so that the phone's back gesture and Rouh's own arrow go one of them up. Never a word of anybody's.
  const SAYS = Object.freeze({
    ready: { type: 'rouh-dream', word: 'ready' }, close: { type: 'rouh-dream', word: 'close' }, signin: { type: 'rouh-dream', word: 'signin' },
    at0: { type: 'rouh-dream', word: 'at0' }, at1: { type: 'rouh-dream', word: 'at1' }, at2: { type: 'rouh-dream', word: 'at2' }, at3: { type: 'rouh-dream', word: 'at3' }, paper: { type: 'rouh-dream', word: 'paper' },
    typing: { type: 'rouh-page-typing', on: true }, still: { type: 'rouh-page-typing', on: false },
    find: { type: 'rouh-page-key', key: 'k', meta: true },
    before: { type: 'rouh-page-key', key: 'ArrowLeft', alt: true }, after: { type: 'rouh-page-key', key: 'ArrowRight', alt: true }
  });
  // In braces, for Safari: as the last thing a function gives back, the call would seem to come from the page around.
  /** @param {keyof typeof SAYS} which */
  const tell = (which) => { window.parent.postMessage(SAYS[which], location.origin); };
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
    h('div', { class: 'toast', id: 'toast', role: 'status', hidden: true }));
  ROOT.append(P);
  // Beside the chat on a wide screen: Rouh's own two buttons stand over the corners of this page.
  if (window.name === 'beside') P.classList.add('beside');
  const button = (cls, words, run, more) => h('button', Object.assign({ type: 'button', class: cls, on: { click: run } }, more), words);
  const ICONS = {
    down: 'M6 9.500 12 15.500l6-6',
    lock: 'M7 10.5V8a5 5 0 0 1 10 0v2.5M5.5 10.5h13v9.5h-13z',
    back: 'M14.5 5 8 12l6.5 7',
    mic: 'M12 3.500a3 3 0 0 0-3 3V11a3 3 0 0 0 6 0V6.500a3 3 0 0 0-3-3zM5.500 11.500a6.500 6.500 0 0 0 13 0M12 18v3',
    up: 'M12 19V5.500M6 11.500l6-6 6 6',
    set: 'M4 8h8.500M17 8h3M14.750 10.250a2.250 2.250 0 1 0 0-4.500 2.250 2.250 0 0 0 0 4.500zM4 16h3M11.500 16H20M9.250 18.250a2.250 2.250 0 1 0 0-4.500 2.250 2.250 0 0 0 0 4.500z',
    dots: 'M5.500 12h.01M12 12h.01M18.500 12h.01',
    mail: 'M3.500 6h17v12.500h-17zM4 7l8 6.500L20 7',
    find: 'M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.3 15.3 20 20',
    face: 'M4 8.5V6a2 2 0 0 1 2-2h2.5M15.5 4H18a2 2 0 0 1 2 2v2.5M20 15.5V18a2 2 0 0 1-2 2h-2.5M8.5 20H6a2 2 0 0 1-2-2v-2.5M9 9v1.5M15 9v1.5M12 9v4h-1M9 15.6c1.8 1.4 4.2 1.4 6 0',
    pen: 'M4 20l1-4.500L16.500 4l3.500 3.500L8.500 19zM14.500 6l3.500 3.500',
    brush: 'M20 4c-4 1.500-8.500 5.500-10.500 9l1.800 1.800C15 12.800 18.700 8.200 20 4zM9 13.800c-2.200-.2-3.300 1.300-3.500 3-.1 1-.6 1.700-1.500 2.200 3 .8 6.300.2 6.800-3',
    x: 'M7 7l10 10M17 7L7 17',
    plus: 'M12 5.500v13M5.500 12h13',
    tick: 'M5 12.500l4.500 4.500L19 7.500',
    next: 'M9.500 5l6.500 7-6.500 7',
    words: 'M4 7.5h16v9H4zM7.5 12h.01M11 12h.01M14.5 12h.01',
    share: 'M12 14.500V4M8 7.500l4-4 4 4M7 11H5v9.500h14V11h-2',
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
    if (more && more.sound) { init.method = 'POST'; init.headers['Content-Type'] = 'application/octet-stream'; init.headers['X-CSRFToken'] = csrf(); init.body = more.sound; }
    if (body) {
      init.method = 'POST';
      init.headers['Content-Type'] = 'application/json';
      init.headers['X-CSRFToken'] = csrf();
      init.body = JSON.stringify(body);
    }
    let r;
    try { r = await fetch(API + path, init); } catch (e) { throw new Offline('No connection to Rouh.'); }
    if (r.status === 401) { await holdDraft(); await holdAnswer(); tell('signin'); }
    const j = await r.json().catch(() => null);
    // A gateway's own page says nothing; what Rouh says itself with such a number is for the person.
    if (r.status >= 502 && r.status <= 504 && !(j && j.error)) throw new Offline('Rouh is not answering.');
    if (!r.ok || !j) {
      const err = new Error((j && j.error) || 'Rouh could not do that. Try again in a moment.');
      err.status = r.status;
      throw err;
    }
    return j;
  }

  /* ---- what this browser keeps until Rouh has it: a locked dream only sealed ---- */

  const KEEP = { draft: 'rouh-dream-draft', answer: 'rouh-dream-answer', out: 'rouh-dream-waiting', pin: 'rouh-dream-lock', at: 'rouh-dream-at' };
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
  const unwait = (item) => keep(KEEP.out, waiting().filter((w) => w.uid !== item.uid || w.sealed !== item.sealed || JSON.stringify(w.dream) !== JSON.stringify(item.dream)));

  let sending = false;
  /** Send what waits. A change to a dream waits until the journal is open. */
  async function sendWaiting() {
    if (sending || !S.state) return;
    sending = true;
    let sent = false;
    try {
      for (const w of waiting()) {
        if (!w.dream && (w.pub !== S.state.public_key || (w.rev && !S.open))) continue;
        try {
          const j = w.dream ? await ask('write', { uid: w.uid, dream: w.dream, rev: w.rev || 0 }) : await ask(w.rev ? 'change' : 'add', { uid: w.uid, sealed: w.sealed, rev: w.rev, day: w.day });
          unwait(w); sent = true;
          const here = S.dreams.get(w.uid);
          if (here) Object.assign(here, { waiting: false, rev: j.rev || 1 }, w.dream ? { picture: j.picture } : {});
        } catch (e) {
          if (e instanceof Offline) break;
          // Changed on another device meanwhile: both are kept, this one as a dream of its own.
          if (e.status === 409 && w.dream && w.rev) {
            if (wait({ uid: newUid(), dream: w.dream })) unwait(w);
          } else if (e.status === 409 && w.rev && S.open) {
            const d = await L.unseal(S.open, w.uid, w.sealed), uid = newUid();
            wait({ uid: uid, sealed: await L.seal(S.open.pub, uid, d), pub: w.pub });
            unwait(w);
          } else if (e.status === 409 || e.status === 404) unwait(w);
        }
      }
    } finally { sending = false; }
    if (sent && S.view === 'stories' && S.show) S.show();
  }

  const newUid = () => L.b64(L.random(16));

  /* ---- the words being typed: kept here a moment after every pause, a locked dream's sealed ---- */

  let draftSoon = 0;
  function typing(d) {
    S.draft = d;
    clearTimeout(draftSoon);
    draftSoon = setTimeout(holdDraft, 1200);
  }
  const keptWords = (d) => ({ date: d.date, words: d.words, title: d.title || '', emoji: d.emoji || '' });
  async function holdDraft() {
    clearTimeout(draftSoon);
    const d = S.draft;
    if (!d || !S.state) return;
    if (!d.words.trim()) { keep(KEEP.draft, null); return; }
    if (!d.locked || !S.state.exists) { keep(KEEP.draft, { uid: d.uid, dream: keptWords(d), rev: d.rev, locked: d.locked }); return; }
    if (!pinHolds()) return;
    const sealed = await L.seal(S.state.public_key, d.uid, keptWords(d));
    if (S.draft === d) keep(KEEP.draft, { uid: d.uid, day: d.date, sealed: sealed, rev: d.rev, pub: S.state.public_key });
  }
  /** An answer to the therapist that is being typed, or was sent and is not known to be kept: here until it is. One for each
      dream; what belongs behind the lock only sealed. */
  let answerSoon = 0;
  function answering(a) {
    S.answer = a;
    clearTimeout(answerSoon);
    answerSoon = setTimeout(holdAnswer, 500);
  }
  async function holdAnswer() {
    clearTimeout(answerSoon);
    const a = S.answer;
    if (!a || !S.state) return;
    const put1 = (v) => { const all = kept(KEEP.answer) || {}; delete all[a.uid]; if (v) all[a.uid] = v; keep(KEEP.answer, Object.keys(all).length ? all : null); };
    if (!a.words.trim()) { put1(null); return; }
    if (!a.locked) { put1({ words: a.words }); return; }
    if (!S.state.exists || !pinHolds()) return;
    const sealed = await L.seal(S.state.public_key, a.uid + ' answer', { words: a.words });
    if (S.answer === a) put1({ sealed: sealed });
  }
  /** A talk that was left in the middle, by a reload or for another screen, is come back to for ten minutes. Never a
      locked dream's: it needs the lock first. */
  function holdPlace() {
    const d = S.view === 'explore' && S.dreams.get(S.arg.uid);
    keep(KEEP.at, d && !d.locked ? { uid: d.uid, at: Date.now() } : null);
  }
  /** What was left in the box about this dream, or ''. */
  async function answerLeft(uid) {
    if (S.answer && S.answer.uid === uid) return S.answer.words;
    const left = (kept(KEEP.answer) || {})[uid];
    if (!left) return '';
    if (left.words) return left.words;
    try { return S.open ? JSON.parse(await L.unsealText(S.open, uid + ' answer', left.sealed)).words : ''; } catch (e) { return ''; }
  }
  function dropDraft() { S.draft = null; clearTimeout(draftSoon); keep(KEEP.draft, null); }
  /** Words left behind by a page that was closed: a sealed dream goes in with the others, an open one is back in its box. */
  function takeDraft() {
    const left = kept(KEEP.draft);
    if (!left) return false;
    if (left.dream && !left.rev) { S.draft = Object.assign({ uid: left.uid, locked: !!left.locked }, left.dream); return false; }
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
    again();
    try { await sendWaiting(); await more(); } catch (e) { S.open = null; again(); throw e; }
    if (S.state.erase_at) S.state.erase_at = 0;
  }
  /** Read from the beginning: what may be read has changed. */
  function again() { S.dreams.clear(); S.talks.clear(); PICS.clear(); S.all = false; S.next = ''; S.reading = null; }

  /** Forget everything that was locked. What was half written of a locked dream is kept, sealed; the open ones stay. */
  async function lock(why) {
    const d = S.draft, half = d && d.locked && S.state.exists && d.words.trim() && (d.rev || why === 'half');
    if (half) { await holdDraft(); takeDraft(); }
    const was = S.open || S.raw, at = S.arg && S.arg.uid && S.dreams.get(S.arg.uid);
    if (was && waiting().some((w) => w.rev && !w.dream)) await sendWaiting();
    if (S.raw) S.raw.fill(0);
    const inside = MAKING.indexOf(S.view) >= 0 || S.view === 'settings' || S.view === 'stories' || !!(at && (at.locked || (S.talks.get(at.uid) || {}).private));
    if (was && was.earlier) ask('private/close', {}).catch(() => {});   // what was lent to Rouh is taken back
    S.open = null; S.raw = null; PICS.clear();
    [...S.dreams.values()].filter((x) => x.locked).forEach((x) => { put(shutRow(x.uid, x.date, x.savedAt)); S.talks.delete(x.uid); });
    [...S.talks].filter(([, t]) => t.private).forEach(([uid]) => S.talks.delete(uid));
    if (S.answer && S.answer.locked) { await holdAnswer(); S.answer = null; }
    if (!was && !half) return;
    if (why === 'half') { S.note = 'What you had begun is kept, locked.'; go('tonight'); }
    else if (inside) {
      V.shut(true);
      go('stories');
      toast((why === 'idle' ? 'Locked again, after three quiet minutes.' : 'Locked.') + (half ? ' The change you were making is saved.' : ''));
    }
    sendWaiting();
  }

  /** Another screen of Rouh is in front: everything opened goes at once, and this document in a moment. */
  function gone() {
    S.gone = true;
    P.classList.add('covered');
    $('main').textContent = '';
    if (S.raw) S.raw.fill(0);
    V.shut(true); letGo(); clearTimeout(looking);
    S.open = null; S.raw = null; again();
    holdDraft(); holdAnswer(); holdPlace();
    tell('still');
  }
  window.addEventListener('message', (e) => {
    if (e.source !== window.parent || e.origin !== location.origin || !e.data) return;
    if (e.data.type === 'rouh-dream-lock') gone();
    else if (e.data.type === 'rouh-dream-back') toLevel(Number(e.data.at) || 0);
    else if (e.data.type === 'rouh-dream-side') P.classList.toggle('beside', e.data.on === true);
  });

  document.addEventListener('visibilitychange', () => {
    const root = P;
    if (document.hidden) {
      // Covered at once, so the picture a phone keeps of the page shows nothing.
      root.classList.add('covered');
      S.hiddenAt = Date.now();
      V.shut();
      holdDraft(); holdAnswer();
      return;
    }
    const gone = Date.now() - S.hiddenAt;
    if ((S.open || S.raw) && gone > AWAY) lock('away');
    else if (S.view === 'tonight' && S.draft && S.draft.locked && gone > HALF) lock('half');
    root.classList.remove('covered');
    sendWaiting();
  });
  // The page is left: nothing of it may come back with the Back button.
  window.addEventListener('pagehide', () => {
    holdDraft(); holdAnswer(); holdPlace(); letGo(); V.shut(true);
    S.open = null; S.raw = null; again();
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

  /** A locked dream while nothing is opened: only its day. */
  const shutRow = (uid, day, at) => ({ uid: uid, locked: true, shut: true, date: day, savedAt: at, words: '', title: '', emoji: '', picture: '', pic: 0 });
  /** A dream as Rouh gave it, opened here when it is a locked one: {uid, rev, locked, date, words, title, emoji, picture ...}. */
  async function opened1(d) {
    let one = d, said = null;
    if (d.shut) return shutRow(d.uid, d.day || dayOf(new Date(d.saved_at * 1000)), d.saved_at);
    if (d.locked) {
      try {
        one = await L.unseal(S.open, d.uid, d.sealed);
        if (d.said) said = JSON.parse(await L.unsealText(S.open, d.uid + ' said', d.said));   // what its picture's reading called it
      } catch (e) { one = one === d ? { date: dayOf(new Date(d.saved_at * 1000)), words: '', broken: true } : one; }
    }
    return { uid: d.uid, rev: d.rev, locked: d.locked, date: one.date, words: one.words, broken: one.broken, title: one.title || (said && said.title) || '', emoji: (said && said.emoji) || one.emoji || '',
      picture: d.picture, pic: d.pic, why: d.why, talked: d.talked, savedAt: d.saved_at, sealed: d.sealed };
  }
  const put = (d) => S.dreams.set(d.uid, d);
  /** The next 40 dreams, the last dreamt first: the open ones, and the locked ones too while the journal is open. */
  function more() {
    if (S.all) return Promise.resolve();
    if (S.reading) return S.reading;
    const journal = S.open;
    const mine = S.reading = (async () => {
      const j = await ask('dreams?before=' + encodeURIComponent(S.next));
      for (const d of j.dreams) {
        const one = await opened1(d);
        if (S.open !== journal) return;
        if (!going || going.d.uid !== d.uid) put(one);
      }
      if (S.open !== journal) return;
      S.next = j.next; S.all = !j.next; S.total = j.total;
      sweep();
    })().finally(() => { if (S.reading === mine) S.reading = null; });
    return S.reading;
  }
  /** A locked dream that has no picture yet gets one now that its words can be read: every dream has one. */
  async function sweep() {
    if (sweep.on || !S.open || !S.state.draws.draws) return;
    sweep.on = true;
    const journal = S.open;
    try {
      for (const d of dreamsOf((x) => x.locked && !x.shut && !x.broken && !x.pic && x.picture !== 'drawing' && x.picture !== 'none' && !x.swept)) {
        d.swept = true;
        const got = await opened1(await ask('draw', { uid: d.uid, words: d.words, by_itself: true }));
        if (S.open !== journal) return;
        Object.assign(d, { picture: got.picture, why: got.why });
      }
    } catch (e) { /* the next time it is opened */ } finally { sweep.on = false; }
    watch();
  }
  async function everything() { while (!S.gone && !S.all) await more(); }
  const newestFirst = (a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : b.savedAt - a.savedAt);
  const dreamsOf = (test) => [...S.dreams.values()].filter(test).sort(newestFirst);

  /* ---- the moon ---- */

  /** 0 new, 0.5 full, from the new moon of 6 January 2000. */
  function phase(d) {
    const days = (d.getTime() - Date.UTC(2000, 0, 6, 18, 14)) / 86400000;
    return ((days / 29.530588853) % 1 + 1) % 1;
  }
  function phaseSaid(p) {
    return ['a new moon', 'a thin young moon', 'a growing half moon', 'a nearly full moon', 'a full moon', 'a shrinking moon',
      'a shrinking half moon', 'a thin old moon'][Math.round(p * 8) % 8];
  }
  /** The lit part of a moon of radius `r`, as a path. */
  function litPart(p, r) {
    // The lit part: the bright limb's half circle, and the edge of the dark across it.
    const bend = Math.cos(2 * Math.PI * p) * r, right = p < 0.5;
    return 'M0 ' + -r + 'A' + r + ' ' + r + ' 0 0 ' + (right ? 1 : 0) + ' 0 ' + r +
      'A' + Math.abs(bend).toFixed(2) + ' ' + r + ' 0 0 ' + ((bend > 0) === right ? 0 : 1) + ' 0 ' + -r + 'Z';
  }
  let moons = 0;
  /** The moon of `day`'s night, or tonight's: the painted one, lit as far as the real one was. `quiet`: its words stand beside it. */
  function moon(day, quiet) {
    const p = phase(day ? dateOf(day) : new Date()), id = 'moon' + (++moons);
    const box = h('span', Object.assign({ class: 'moon' }, quiet ? { 'aria-hidden': 'true' } : { role: 'img', 'aria-label': (day ? 'The moon that night: ' : 'Tonight’s moon: ') + phaseSaid(p) }));
    // Markup of this file's own, from numbers and the artwork's own address.
    box.innerHTML = '<svg viewBox="-102 -102 204 204" aria-hidden="true"><defs><filter id="' + id + 'f" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="2.500"/></filter>' +
      '<mask id="' + id + '"><path d="' + litPart(p, 101) + '" fill="#fff" filter="url(#' + id + 'f)"/></mask></defs>' +
      '<circle r="100" fill="#2d2650" stroke="#8f83b8" stroke-width="3"/><image href="' + ART.moon + '" x="-101" y="-101" width="202" height="202" opacity=".2"/>' +
      '<image href="' + ART.moon + '" x="-101" y="-101" width="202" height="202" mask="url(#' + id + ')"/></svg>';
    return box;
  }

  /* ---- the night land ---- */

  /** A number that is always the same for the same words, so that a dream keeps its place. */
  const numberOf = (words) => { let n = 7; for (let i = 0; i < words.length; i++) n = (n * 31 + words.charCodeAt(i)) >>> 0; return n; };
  const PLACES = Object.keys(ART).filter((k) => k.startsWith('place'));
  /** A painting that is not on this device yet, with no line to fetch it: one that is, or the plain night, never a broken mark. */
  function painted(img, src) {
    const other = [ART.bedside, ART.openwide].filter((a) => a !== src);
    img.addEventListener('error', () => { const next = other.shift(); if (next) img.src = next; else img.remove(); });
    img.src = src;
    return img;
  }
  /** A painting of the land, hung up. */
  function art(name, cls, look) {
    const box = h('div', { class: 'pic ' + (cls || '') }, painted(h('img', { class: 'still', alt: '', decoding: 'async' }), ART[name]));
    box.style.setProperty('--at', -(numberOf(name) % 420) + 'px');
    if (look) box.style.setProperty('--look', look);
    return box;
  }
  const wide = () => matchMedia('(min-width: 540px)').matches;
  //: At most so many stars hang on threads; the rest are small ones, further away.
  const NEAR = 14;
  /** A star for every dream: amber, or dark for a locked one while the lock is shut. */
  function threads(total, dark) {
    const W = Math.max(320, innerWidth), big = wide(), low = !big && innerHeight <= 700, H = big ? Math.min(780, Math.max(480, innerHeight * .82)) : low ? 560 : 620;
    const from = big ? W * .63 : 26, to = W - (big ? 70 : 118), near = Math.min(total, NEAR), top = 0, hang = big ? 84 : low ? 158 : 184;
    let out = '';
    for (let i = 0; i < Math.min(total, 400) - near; i++) {
      const a = numberOf('far' + i), x = (a % 997) / 997 * W, y = (a >> 10) % 991 / 991 * H * .42;
      out += '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="' + (1 + a % 3 * .5) + '" fill="#ffe1a3" opacity=".75"/>';
    }
    for (let i = 0; i < near; i++) {
      // The newest is the lowest and the largest; the places are spread so that no two touch.
      const slot = near === 1 ? .34 : ((i * 5) % near + .5) / near, a = numberOf('near' + i);
      const x = from + (to - from) * slot, y = hang + (i ? a % (big ? 44 : low ? 12 : 42) : near < 3 ? 26 : low ? 26 : 70), r = i ? 9 + a % 4 : 15;
      const star = Array.from({ length: 10 }, (_, k) => { const t = Math.PI * k / 5 - Math.PI / 2 + .12, l = k % 2 ? r * .5 : r; return (x + l * Math.cos(t)).toFixed(1) + ' ' + (y + r + l * Math.sin(t)).toFixed(1); }).join('L');
      out += '<g><line x1="' + x.toFixed(1) + '" y1="' + top + '" x2="' + x.toFixed(1) + '" y2="' + (y + 2).toFixed(1) + '"/><path class="star' + (i >= near - Math.min(near - (dark < total ? 1 : 0), dark) ? ' shut' : '') + '" d="M' + star + 'Z"/></g>';
    }
    const s = h('span', { 'aria-hidden': 'true' });
    s.innerHTML = '<svg class="threads" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none"><defs><linearGradient id="thread" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="' + (big ? 62 : low ? 142 : 154) + '" y2="' + hang + '"><stop stop-color="#cfc3e6" stop-opacity="0"/><stop offset="1" stop-color="#cfc3e6" stop-opacity=".6"/></linearGradient></defs>' + out + '</svg>';
    s.querySelectorAll('g').forEach((g, i) => { g.style.setProperty('--n', String(i)); g.style.transformOrigin = g.firstChild.getAttribute('x1') + 'px ' + top + 'px'; });
    return s.firstChild;
  }
  /* ---- the frame ---- */

  const VIEWS = {};
  //: The views a way in is made on: the only ones the private half itself is kept for.
  const MAKING = ['unlock', 'forgot', 'passphrase', 'face'];
  function go(view, arg) {
    if (S.gone) return;
    if (S.raw && MAKING.indexOf(view) < 0) { S.raw.fill(0); S.raw = null; }   // reading needs only the key that cannot be taken out
    if (!$('toast').querySelector('button')) $('toast').hidden = true;
    if (V.isOpen()) V.shut(true);
    S.view = view; S.arg = arg === undefined ? null : arg; S.leave = null; S.pics = null; holdPlace();
    // Titles settle and pictures come nearer once, as a page opens, and not when a part of it is drawn again.
    P.classList.add('opens'); clearTimeout(settled); settled = setTimeout(() => P.classList.remove('opens'), 2600);
    draw();
    window.scrollTo(0, 0);
    const first = $('main').querySelector('[data-first]') || $('main').querySelector('h1');
    if (first) { if (first.tagName === 'H1') first.tabIndex = -1; first.focus({ preventScroll: true }); }
  }
  //: The short pages, each with its painting beside what there is to do.
  const SCENES = { unlock: 'lock', forgot: 'lock', passphrase: 'lock', face: 'lock', remove: 'lock', lost: 'lampout', saved: 'kept', settings: 'painter',
    earlier: () => (S.open ? 'kept' : 'lock'), therapist: () => 'with-' + WHO().portrait, consent: () => (S.arg.what === 'lock' ? 'lock' : 'with-' + WHO().portrait) };
  const LOOK = { lock: '62%', lampout: '60%', kept: '50%', painter: '40%' };
  /** Your therapist (`rouh/therapist.py`). */
  const WHO = () => S.state.therapist;
  function scene(name, got) { return h('div', { class: 'scene' }, art(name, '', LOOK[name] || '66%'), got); }
  let settled = 0;
  function draw() {
    P.dataset.view = S.view;
    P.classList.remove('typing');
    drawTop();
    const got = [].concat(VIEWS[S.view](S.arg)), of = SCENES[S.view];
    $('main').replaceChildren(...(of ? [scene(typeof of === 'string' ? of : of(), got)] : got));
  }
  /** One level up from a page: what the way back is called, and where it goes. The whole map is in
      designs/dream-land/ia.md. The list is the top, and has none. */
  function upFrom(v, a) {
    const list = ['My dreams', 'stories', null], dream = ['The dream', 'dream', a && { uid: a.uid }], set = ['Settings', 'settings', null];
    if (v === 'stories') return S.finding ? list : null;
    if (v === 'edit' || v === 'explore' || v === 'consent') return dream;
    if (v === 'reading' || v === 'bringing') return ['The talk', 'explore', { uid: a.uid }];
    if (v === 'share') return ['The reading', 'reading', { uid: a.uid }];
    if (v === 'earlier') return ['Your therapist', 'therapist', null];
    if (v === 'therapist') return a && a.uid ? ['The talk', 'explore', { uid: a.uid }] : set;
    if (v === 'look') return ['Edit', 'edit', { uid: a.uid }];
    if (v === 'remove') return set;
    if (v === 'forgot') return envelopeOf('passphrase') && !envelopeOf('passphrase').elsewhere ? ['Back', 'unlock', a && a.next ? { next: a.next } : null] : list;
    if (v === 'lost') return ['Back', 'unlock', null];
    if (v === 'passphrase' && a && a.plain) return ['Earlier therapy', 'earlier', null];
    if (v === 'passphrase' && a && a.first) return a.back ? ['The dream', a.back.view, a.back.arg] : ['Your words', 'tonight', null];
    if (v === 'passphrase' || v === 'face') { const n = (a && a.next) || { view: a && a.forgot ? 'stories' : 'settings' }; return n.view === 'settings' ? set : ['Not now', n.view, n.arg]; }
    if (v === 'unlock' && a && a.again) return set;
    if (v === 'unlock' && a && a.next && a.next.view === 'earlier') return ['Earlier therapy', 'earlier', null];
    return list;
  }
  /** How deep a page is under the list. */
  function level() {
    let n = 0;
    for (let at = upFrom(S.view, S.arg); at && n < 3; at = at[1] === 'stories' ? null : upFrom(at[1], at[2])) n++;
    return n;
  }
  /** Go one level up, whoever asked: the header, Escape, the phone's back gesture or Rouh's arrow. */
  async function up() {
    const to = upFrom(S.view, S.arg);
    if (!to) return false;
    if (S.leave && !(await S.leave())) { tellLevel(); return true; }   // it could not be kept: it stays in front, and says why
    if (S.view === 'stories') { S.find = ''; S.finding = false; }
    if (S.view === 'passphrase' && S.arg && S.arg.first) {
      NEW.then = null;
      if (S.draft && !S.arg.back) { S.draft = Object.assign({}, S.draft, { locked: false }); holdDraft(); }
      go(to[1], to[2]);
      toast(S.view === 'dream' ? 'This dream is not locked.' : 'Not locked, and not saved yet. Your words are here.');
      return true;
    }
    go(to[1], to[2]);
    return true;
  }
  /** Rouh's history moved to an entry of the journal's, `n` levels under the list. */
  async function toLevel(n) {
    if (S.gone || S.busy) { tellLevel(); return; }
    if ($('menu')) $('menu').remove();
    const now = level();
    if (n === now) return;
    if (n > now) { tellLevel(); return; }   // forward, to a page that was left: there is nothing to go forward to
    if (n === 0 && now > 1) { if (S.leave && !(await S.leave())) { tellLevel(); return; } S.finding = false; S.find = ''; go('stories'); return; }
    await up();
  }
  const tellLevel = () => tell(/** @type {keyof typeof SAYS} */ ('at' + level()));
  function drawTop() {
    const v = S.view, to = [], back = v === 'face' ? null : upFrom(v, S.arg);
    if (back) to.push(button('quiet to-back', [icon('back'), back[0]], up));
    else if (v === 'stories') {
      to.push(h('span', { class: 'to-back' }));
      if (S.state.count > 1) to.push(button('quiet', [icon('find'), 'Find'], () => { S.finding = true; go('stories'); }));
      to.push(button('quiet round', [icon('set')], () => go('settings'), { 'aria-label': 'Settings' }));
    }
    if (v === 'dream') to.push(...toTalk(S.dreams.get(S.arg.uid)));
    if (v === 'reading') to.push(button('quiet', [icon('share'), 'Share'], () => go('share', { uid: S.arg.uid })));
    if (v === 'explore') to.push(h('span', { id: 'sky', class: 'sky-pill' }));
    $('topRight').replaceChildren(...to);
    tellLevel();
  }
  /** The row at the foot of a page: what there is to do on it. */
  const footOf = (...things) => h('div', { class: 'foot' }, things);
  function toast(words, undo, long) {
    const t = $('toast');
    clearTimeout(toast.off);
    t.replaceChildren(h('span', { text: words }), undo ? button('quiet', 'Undo', () => { t.hidden = true; undo(); }) : '');
    t.hidden = false;
    toast.off = setTimeout(() => { t.hidden = true; }, long || (undo ? 9000 : 4500));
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
    if (e instanceof Offline) return e.message + (e.message.startsWith('No') ? ' Try again when there is one.' : ' Try again in a moment.');
    if (e && e.name === 'NotAllowedError') return checkSaid() + ' was not used.';
    if (e && e.name === 'InvalidStateError') return 'This device can open the journal already.';
    if (e && e.name === 'SecurityError') return 'Passkeys need Rouh opened at its own name.';
    return (e && e.message) || 'That did not work. Try again.';
  }
  const checkSaid = () => checkName.charAt(0).toUpperCase() + checkName.slice(1);

  /* ---- Tonight: write a dream, or say it ---- */

  /** The day it was dreamt: any day up to today, and one press back to today. */
  function dayPicker(day, changed) {
    const pick = h('input', { type: 'date', value: day, max: today(), 'aria-label': 'The day you woke from it', class: 'day-in' });
    const shown = h('span'), now = button('today', 'Set to today', () => { pick.value = today(); set(); });
    const show = () => { shown.textContent = said(pick.value, { weekday: 'short', day: 'numeric', month: 'short', year: pick.value.slice(0, 4) === today().slice(0, 4) ? undefined : 'numeric' }); now.hidden = pick.value === today(); };
    const set = () => { if (!pick.value || pick.value > today()) pick.value = today(); show(); changed(pick.value); };
    pick.addEventListener('change', set);
    pick.addEventListener('click', () => { try { pick.showPicker(); } catch (e) { /* the field opens by itself */ } });
    show();
    return h('span', { class: 'when-in' }, h('label', { class: 'day' }, shown, icon('down'), pick), now);
  }
  // Nothing of it to a spelling service, a writing assistant or a password manager.
  const QUIET = { spellcheck: 'false', autocomplete: 'off', writingsuggestions: 'false', 'data-gramm': 'false', 'data-enable-grammarly': 'false', 'data-lpignore': 'true', 'data-1p-ignore': true };
  function wordsBox(value, hint, changed) {
    const box = h('textarea', Object.assign({ class: 'words', 'aria-label': 'The dream', placeholder: hint, rows: 6, autocapitalize: 'sentences', value: value }, QUIET));
    const fit = () => { box.style.height = 'auto'; box.style.height = box.scrollHeight + 'px'; };
    box.addEventListener('input', () => { fit(); changed(box.value); });
    box.addEventListener('focus', () => P.classList.add('typing'));
    box.addEventListener('blur', () => setTimeout(() => { if (!ROOT.activeElement || !ROOT.activeElement.matches('textarea:not(.what)')) P.classList.remove('typing'); }, 300));
    requestAnimationFrame(fit);
    return box;
  }

  /** The title, on as many lines as it takes. */
  function titleBox(value, hint, changed) {
    const box = h('textarea', Object.assign({ class: 'field title-in', id: 'title', rows: 1, maxlength: 160, 'aria-label': 'Title', placeholder: hint, value: value }, QUIET));
    const tall = () => { box.style.height = 'auto'; box.style.height = box.scrollHeight + 'px'; };
    box.addEventListener('input', () => { if (/\n/.test(box.value)) box.value = box.value.replace(/\s*\n\s*/g, ' '); tall(); changed(box.value); });
    box.addEventListener('fit', tall);
    box.addEventListener('focus', () => P.classList.add('typing'));
    box.addEventListener('blur', () => setTimeout(() => { if (!ROOT.activeElement || !ROOT.activeElement.matches('textarea:not(.what)')) P.classList.remove('typing'); }, 300));
    requestAnimationFrame(tall);
    return box;
  }

  /** Listen, and put what is said into `box` where the words end. `turn(state)`: on, last (the last words are on their way) or off. */
  function listen(box, line, turn, level) {
    fail(line, '');
    box.blur();
    turn('on');
    V.open(WORKLET, (sound) => ask('hear', null, { sound: sound }).then((j) => j.words), {
      words: (w) => {
        S.touched = Date.now();
        if (!box.isConnected) return;
        box.value = (box.value.trim() ? box.value.trimEnd() + ' ' : '') + w.trim();
        box.dispatchEvent(new Event('input'));
        box.scrollTop = box.scrollHeight;
      },
      level: (n) => { S.touched = Date.now(); level(n); },
      wrong: (words) => fail(line, words),
      ended: () => turn('off')
    });
  }
  const hush = (turn) => { turn('last'); V.shut(); };
  const canHear = () => S.state.hears && V.can();
  /** Five bars that move with the voice. */
  function bars() {
    const n = h('span', { class: 'bars', 'aria-hidden': 'true' }, [0.45, 0.8, 1, 0.7, 0.4].map((k) => h('i', { 'data-k': k })));
    return { box: n, level: (v) => n.querySelectorAll('i').forEach((i) => { /** @type {HTMLElement} */ (i).style.height = Math.round(5 + 25 * v * Number(i.dataset.k)) + 'px'; }) };
  }

  VIEWS.tonight = function () {
    let d = S.draft && !S.draft.rev ? S.draft : { uid: newUid(), date: today(), words: '', title: '', locked: false };
    const line = errorLine(), foot = footOf();
    let hearing = 'off';
    const lockIt = button('lock-it', '', () => { d = Object.assign({}, d, { locked: !d.locked }); showLock(); if (d.words.trim()) typing(d); });
    const who = h('p', { class: 'small', hidden: true, text: S.state.told ? 'It stays out of Rouh’s memory.' : whoDraws() });
    const showLock = () => { lockIt.setAttribute('aria-pressed', String(d.locked)); lockIt.replaceChildren(icon('lock'), d.locked ? 'Locked' : 'PIN lock'); who.hidden = !d.locked; };
    showLock();
    const save = button('main', 'Save', () => work(save, 'Saving', line, () => keepNew(d)));
    const turn = (state) => { hearing = state; dress1(); if (state === 'off' && d.words.trim()) save.focus({ preventScroll: true }); };
    const mic = button('mic', '', () => {
      if (hearing === 'off') listen(box, line, turn, wave.level); else if (hearing === 'on') hush(turn);
    });
    const wave = bars();
    let was = '';
    function dress1() {
      const has = !!d.words.trim(), now = hearing + has;
      save.disabled = !has;
      if (now === was) return;
      was = now;
      mic.className = 'mic' + (hearing === 'on' ? ' on' : has && hearing === 'off' ? ' side' : '');
      mic.disabled = hearing === 'last';
      mic.setAttribute('aria-label', hearing === 'on' ? 'I have said it' : has ? 'Say more' : 'Say it');
      mic.replaceChildren(...(hearing === 'on' ? [wave.box, 'I have said it'] : hearing === 'last' ? ['Writing it down'] : has ? [icon('mic')] : [icon('mic'), 'Say it']));
      foot.replaceChildren(...(!canHear() ? [save] : hearing !== 'off' || !has ? [mic] : [mic, save]));
      box.placeholder = hearing === 'on' ? 'Listening' : canHear() ? 'Type it here' : 'A few words are enough';
    }
    const box = wordsBox(d.words, '', (v) => { d = Object.assign({}, d, { words: v }); typing(d); dress1(); });
    const title = titleBox(d.title || '', 'Title, if you like', (v) => { d = Object.assign({}, d, { title: v }); if (d.words.trim()) typing(d); });
    dress1();
    const note = S.note; S.note = '';
    return [h('section', { class: 'write' }, art('bedside', 'bedside'), h('div', { class: 'wrap desk' },
      h('h1', { text: 'What did you dream?' }),
      note && h('p', { class: 'note', role: 'status', text: note }),
      h('div', { class: 'row1' }, dayPicker(d.date, (day) => { d = Object.assign({}, d, { date: day }); if (d.words.trim()) typing(d); }), L.able && lockIt), who,
      title, box, line, foot))];
  };

  /** Keep a new dream: open, or sealed here when it is a locked one. A first locked one asks for a PIN before that. */
  async function keepNew(d) {
    clearTimeout(draftSoon);
    if (d.locked && !S.state.exists) { S.draft = d; NEW.then = () => keepNew(d); go('passphrase', { first: true }); return; }
    if (d.locked && !pinHolds()) throw new Error('This journal’s lock is not the one this device knows. Open it once here, then save.');
    const it = { date: d.date, words: d.words.trim(), title: (d.title || '').trim(), emoji: emojiFor(d.words) };
    let uid = d.uid, item = null, got = null, later = false;
    const make = async () => { item = d.locked ? { uid: uid, day: d.date, pub: S.state.public_key, sealed: await L.seal(S.state.public_key, uid, it) } : { uid: uid, dream: it }; };
    const send = () => ask(d.locked ? 'add' : 'write', d.locked ? { uid: uid, sealed: item.sealed, day: d.date, words: it.words } : { uid: uid, dream: it });
    if (d.locked) told();
    await make();
    try { got = await send(); } catch (e) {
      if (e.status === 409) { uid = newUid(); await make(); got = await send(); }   // begun in another tab, and kept from there: a dream of its own
      else if (e instanceof Offline && wait(item)) later = true;
      else throw e;
    }
    dropDraft();
    S.state.count++;
    if (d.locked) S.state.locked++;
    if (!d.locked || S.open) {
      put(Object.assign({ uid: uid, rev: 1, locked: d.locked, savedAt: Date.now() / 1000, waiting: later, sealed: item.sealed, pic: 0, picture: '' }, it,
        got && !d.locked ? { picture: got.picture, rev: got.rev, title: got.title, emoji: got.emoji || it.emoji } : got && S.state.draws.draws ? { picture: 'drawing' } : {}));
      go('dream', { uid: uid, kept: true });
    } else {
      put(shutRow(uid, d.date, Date.now() / 1000));
      go('saved', { later: later, date: d.date });
    }
  }

  /** Who reads a locked dream for its picture: said once, where the first one is locked, and in the settings. */
  function whoDraws() {
    const by = S.state.draws;
    return !by.draws ? 'Nobody reads a locked dream unless you ask, and nothing of it is in Rouh’s memory.' : 'Claude (Anthropic) reads a locked dream once to plan its picture, and '
      + (by.server ? 'your own server draws it' : by.name === 'ChatGPT' ? 'ChatGPT (OpenAI) draws from that plan' : by.name + ' draws from that plan') + '. Rouh keeps no readable copy, and nothing of it in its memory.';
  }
  function told() { if (S.state.told) return; S.state.told = true; ask('settings', { told: true }).catch(() => { S.state.told = false; }); }

  VIEWS.saved = function (was) {
    return [h('section', { class: 'wrap told-to' },
      h('h1', { text: was.later ? 'Kept on this device' : new Date().getHours() < 6 ? 'Kept. Sleep well.' : 'Kept.', role: 'status' }),
      h('p', { class: 'lede', text: was.later ? 'There is no connection. It goes to your journal by itself when Rouh is back.' : longDay(was.date) + ', locked.' + (S.state.draws.draws ? ' Its picture is on the way.' : '') }),
      h('div', { class: 'acts' }, button('second', 'Write another', () => go('tonight'))))];
  };

  /* ---- a fitting emoji, found here so that no dream has to leave the device for it ---- */

  const EMOJI = [['🕷️', 'spider|паяк'], ['🐍', 'snake|serpent|змия'], ['🐕', 'dog|puppy|куче'], ['🐈', 'cat|kitten|котка'], ['🐎', 'horse|кон'], ['🐺', 'wolf|wolves|вълк'], ['🐻', 'bear|мечка'], ['🐋', 'whale|кит'],
    ['🐟', 'fish|риба'], ['🐦', 'bird|crow|птица'], ['🦋', 'butterfly|пеперуда'], ['🦷', 'teeth|tooth|зъб'], ['👶', 'baby|babies|бебе'], ['💍', 'wedding|married|сватба'], ['🎹', 'piano|пиано'], ['🎻', 'violin|orchestra|оркестър'],
    ['✈️', 'plane|airport|самолет|летище'], ['🚂', 'train|station|влак|гара'], ['🚗', 'car|driving|кола'], ['🚢', 'ship|boat|кораб|лодка'], ['🚲', 'bicycle|bike|колело'], ['🛗', 'lift|elevator|асансьор'], ['🪜', 'stairs|staircase|ladder|стълб'],
    ['🏫', 'school|exam|teacher|класн|училище|изпит'], ['🏥', 'hospital|doctor|болница|лекар'], ['⛪', 'church|църква'], ['🏰', 'castle|замък'], ['🏠', 'house|къща'], ['🚪', 'door|врата'], ['🪞', 'mirror|огледало'], ['🗝️', 'key|keys|ключ'], ['🕰️', 'clock|clocks|часовник'], ['📞', 'phone|телефон'],
    ['🌊', 'sea|ocean|wave|waves|swimming|море|вълн|океан'], ['🏞️', 'river|река'], ['⛰️', 'mountain|планина'], ['🌲', 'forest|woods|гора'], ['❄️', 'snow|ice|сняг'], ['🌧️', 'rain|storm|дъжд|буря'], ['🔥', 'fire|burning|огън|пожар'], ['🌸', 'garden|flowers|градина|цвет'],
    ['💰', 'money|bank|пари|банка'], ['🍞', 'bread|хляб'], ['🍎', 'apple|ябълк'], ['🎂', 'cake|birthday|торта'], ['🎭', 'theatre|stage|сцена|театър'], ['👻', 'ghost|призрак'], ['🏃', 'chase|chased|chasing|running|гони|бяга'], ['🪂', 'falling|fell|падах|падам'], ['🕊️', 'fly|flying|летя|летях'], ['🌕', 'moon|луна'], ['⭐', 'star|stars|звезд']];
  function emojiFor(words) {
    const w = words.toLowerCase();
    let best = '🌙', at = Infinity;
    EMOJI.forEach(([e, any]) => {
      const m = new RegExp('(?<![\\p{L}])(?:' + any.replace(/[а-я]+/g, '$&\\p{L}{0,3}') + ')(?![\\p{L}])', 'u').exec(w);
      if (m && m.index < at) { best = e; at = m.index; }
    });
    return best;
  }

  /* ---- a dream's picture, or a place in the night land until there is one ---- */

  const PICS = new Map();   // the opened pictures of locked dreams, in memory only
  //: What a dream speaks of, and the painting it then gets: the words themselves, in English and in Bulgarian.
const ABOUT = [
    ['boat', /\b(sea|ocean|river|lake|water|boats?|ships?|waves?|beach|swim\w*)\b|(?:^|[^а-я])(?:мор[ея]|вода|река|езеро|лодк|кораб|плаж|плува)/i],
    ['train', /\b(trains?|trams?|bus|station|rails?|journey|travel\w*)\b|(?:^|[^а-я])(?:влак|трамва|автобус|гара|пътува)/i],
    ['stairs', /\b(stairs?|steps|ladder|lift|elevator|climb\w*|falling)\b|(?:^|[^а-я])(?:стълб|асансьор|падам|падах)/i],
    ['piano', /\b(pianos?|music|songs?|singing|concert)\b|(?:^|[^а-я])(?:пиано|музик|песен|пеех)/i],
    ['clock', /\b(clocks?|exams?)\b|(?:^|[^а-я])(?:часовни|закъсн|изпит)/i],
    ['phone', /\b(phones?|telephone)\b|(?:^|[^а-я])(?:телефон)/i],
    ['bath', /\b(bath\w*|shower|naked)\b|(?:^|[^а-я])(?:баня|вана|гол )/i],
    ['tree', /\b(trees?|forest|woods|garden)\b|(?:^|[^а-я])(?:дърв|гора|градин)/i],
    ['whale', /\b(whales?|fish|flying|flew|sky|birds?|wings?)\b|(?:^|[^а-я])(?:кит |риба|летя|летях|небе|птиц)/i],
    ['kettle', /\b(kitchen|tea|coffee|cooking|dinner)\b|(?:^|[^а-я])(?:кухн|чай |кафе|вечеря)/i],
    ['house', /\b(houses?|home|rooms?|doors?|windows?)\b|(?:^|[^а-я])(?:къща|дома|стая|врата|прозор)/i]];
  /** The painting of a dream with no picture: the one its words speak of, else always the same one for the same dream,
      and never the same two nights running. */
  function placeOf(d) {
    const said1 = ABOUT.find(([name, words]) => ART['place-' + name] && words.test(d.title + ' ' + d.words + ' '));
    return said1 ? 'place-' + said1[0] : PLACES[(Math.round(dateOf(d.date).getTime() / 86400000) + numberOf(d.uid) % 4 * 3) % PLACES.length];
  }
  /** `ver`: a version of its picture, when it is not the one at its head. */
  function picture(d, big, ver) {
    const pic = ver || d.pic, waits = !pic && d.picture === 'drawing';
    const box = h('span', { class: 'pic' + (waits ? ' drawing' : pic ? ' own' : '') }), n = numberOf(d.uid);
    box.style.setProperty('--at', -(n % 420) + 'px');
    const place = () => painted(h('img', { class: 'still', alt: '', decoding: 'async', loading: big ? 'eager' : 'lazy' }), ART[waits ? 'painter' : placeOf(d)]);
    if (!pic) { box.append(place()); if (!waits) box.classList.add('place'); return box; }
    const img = h('img', { alt: '', decoding: 'async', loading: big ? 'eager' : 'lazy' }), kind = big ? 'big' : 'small';
    img.addEventListener('error', () => { box.classList.replace('own', 'place'); box.replaceChildren(place()); });
    if (!d.locked) { img.src = API + 'drawn/' + d.uid + '/' + kind + '?pic=' + pic; box.append(img); return box; }
    const journal = S.open;
    bytesOf(d, kind, pic).then((b) => { if (S.open !== journal) return; img.src = 'data:image/webp;base64,' + b; box.replaceChildren(img); })
      .catch(() => { if (S.open === journal) { box.classList.replace('own', 'place'); box.replaceChildren(place()); } });
    return box;
  }
  /** A version of a dream's picture, as it is kept: a locked one's opened here, and held only while the lock is open. */
  async function bytesOf(d, kind, pic) {
    const key = d.uid + kind + pic, journal = S.open;
    if (PICS.has(key)) return PICS.get(key);
    const j = await ask('part?uid=' + d.uid + '&kind=' + kind + '&pic=' + pic);
    const b = (j.sealed ? await L.unsealText(journal, d.uid + ' ' + kind, j.body) : j.body).trim();
    if (d.locked && S.open === journal) PICS.set(key, b);
    return b;
  }

  const titleOf = (d) => d.title || (d.broken ? 'A dream that does not open' : d.words.split(/\s+/).slice(0, 6).join(' ').replace(/[.,;:!?]+$/, '') + (d.words.split(/\s+/).length > 6 ? '…' : ''));

  /** How large a title may stand, by its length and its longest word: the letters are wide. */
  const sizeOf = (t) => { const most = Math.max(...t.split(/\s+/).map((w) => w.length)); return t.length > 56 || most > 12 ? 'longer' : t.length > 30 || most > 10 ? 'long' : null; };
  /** A title he gave melts; a whole sentence that stands for one is his own voice, in the reading face, and so is one with a word too long for the wide letters. */
  const faceOf = (d) => ((!d.title && !d.broken && begins(d).head.length > 34) || Math.max(...begins(d).head.split(/\s+/).map((w) => w.length)) > 12 ? 'spoken' : null);
  /** Bulgarian words get the Bulgarian shapes of their letters. */
  const langOf = (t) => (/[а-я]/i.test(t) ? 'bg' : null);

  let looking = 0;
  /** While a picture is being drawn, ask after it, and show it where it stands. */
  function watch() {
    clearTimeout(looking);
    const now = [...S.dreams.values()].filter((d) => d.picture === 'drawing');
    if ((!now.length && !S.state.leaving) || S.gone) return;
    looking = setTimeout(async () => {
      if (!document.hidden && S.state.leaving) {
        try { S.state.leaving = (await ask('state')).leaving; if (!S.state.leaving && S.view === 'stories' && S.show) S.show(); } catch (e) { /* asked again in a moment */ }
      }
      if (!document.hidden) for (const d of now.slice(0, 6)) {
        try {
          const got = await opened1(await ask('dream?uid=' + d.uid)), was = S.dreams.get(d.uid);
          if (!was || S.busy) continue;
          const news = was.picture !== got.picture || was.pic !== got.pic || was.title !== got.title || was.emoji !== got.emoji;
          if (S.view === 'edit' && S.arg.uid === d.uid) Object.assign(was, { picture: got.picture, pic: got.pic, why: got.why, title: was.title || got.title, emoji: got.emoji || was.emoji });
          else Object.assign(was, got);
          if (!news) continue;
          if (S.pics && S.arg.uid === d.uid) { S.pics(); continue; }
          if (S.view === 'dream' && S.arg.uid === d.uid && !$('menu')) draw(); else if (S.view === 'stories' && S.show) S.show();
        } catch (e) { if (e.status === 404 || e.status === 403) d.picture = ''; }
      }
      watch();
    }, 4000);
  }

  /* ---- Stories: every dream, the newest large ---- */

  const matches = (d, find) => !d.shut && (d.title + ' ' + d.words + ' ' + longDay(d.date)).toLowerCase().includes(find);
  /** `under` a month's own heading the day alone says it. */
  const when = (d, under) => h('span', { class: 'when' }, moon(d.date, true), h('span', { text: under ? said(d.date, { weekday: 'long', day: 'numeric' }) : longDay(d.date) }), d.locked && icon('lock'), d.locked && h('span', { class: 'offscreen', text: ', locked' }));

  VIEWS.stories = function () {
    const list = h('div', { class: 'stories wrap' }), front = h('div');
    const find = h('input', Object.assign({ type: 'search', id: 'find', class: 'find', placeholder: 'A word, or a day', 'aria-label': 'Find a dream', value: S.find, 'data-first': true }, QUIET));
    let turn = 0;
    async function show() {
      const mine = ++turn, find1 = S.find.trim().toLowerCase();
      if (S.dreams.size) paint(find1, true);
      try { if (find1) await everything(); else if (!S.dreams.size) await more(); } catch (e) { if (mine === turn) toast(wordsFor(e)); }
      if (mine === turn && list.isConnected && !S.gone) { paint(find1, false); watch(); }
    }
    let sky = '';
    /** The opening: tonight's own moon over the night land, and a star for every dream. */
    function opening() {
      const n = S.state.count, dark = S.open ? 0 : S.state.locked, now = n + ' ' + dark + ' ' + innerWidth;
      if (S.finding || sky === now) return;
      sky = now;
      const paint1 = h('img', { src: ART[n ? 'openwide' : 'emptywide'], alt: '' });
      front.replaceChildren(h('header', { class: 'sky pic' + (n ? '' : ' bare') }, h('div', { class: 'land' }, paint1, n > 0 && h('span', { class: 'lamp' })), n > 0 && threads(n, dark), n > 0 && moon(),
        h('div', { class: 'say' }, h('h1', { text: n ? 'My dreams' : 'Your sky is still empty' }),
          h('p', { class: 'many', text: !n ? 'Say a dream or write it when you wake. It becomes a story' + (S.state.draws.draws ? ' with a picture of its own' : '') + ', and hangs one star here.' : n === 1 ? 'The first star hangs in your sky.' : n.toLocaleString('en-GB') + ' dreams, ' + (dark ? dark === n ? 'all locked' : dark.toLocaleString('en-GB') + ' locked' : 'a star for each') }), matchMedia('(min-width: 700px)').matches && write())));
    }
    const write = (cls) => h('div', { class: cls || 'do' }, button('main', S.state.count ? 'Write a dream' : 'Write the first one', () => go('tonight')));
    /** From its place in the list the picture goes to the top of the dream's own page. */
    const into = (d) => ({ click: (e) => { S.from = e.currentTarget.querySelector('.pic').getBoundingClientRect(); go('dream', { uid: d.uid }); } });
    function paint(find1, busy) {
      opening();
      const got = S.finding && !find1 ? [] : dreamsOf((d) => !find1 || matches(d, find1)), out = [];
      if (S.state.leaving && !S.finding) out.push(h('p', { class: 'small leaving', role: 'status', text: counted(S.state.leaving, 'dream', 'dreams') + ' you locked or deleted ' + (S.state.leaving === 1 ? 'is' : 'are') + ' still being taken out of Rouh’s memory.' }));
      if (find1 && !got.length && !busy) out.push(art('lampout', 'none'));
      if (find1) out.push(h('h1', { class: got.length ? 'offscreen' : 'found', 'aria-live': 'polite', text: got.length ? counted(got.length, 'dream', 'dreams') : busy ? 'Looking' : 'Nothing found' }));
      if (find1 && !S.open && S.state.locked) out.push(behind());
      const lead = S.finding ? null : got.find((d) => !d.shut);
      if (!S.finding && S.open && S.state.locked) out.push(behind());
      const card = (d, under) => h('button', { type: 'button', class: 'card' + (d === lead ? ' lead' : ''), on: into(d) },
        picture(d, d === lead), h('span', null, when(d, under), h('span', { class: 't ' + (faceOf(d) || ''), lang: langOf(titleOf(d)), text: begins(d).head }), d === lead && !same(d) && !whole(d) && h('span', { class: 'w', lang: langOf(d.words), text: begins(d).rest }),
          (d.picture === 'drawing' && !d.pic ? h('span', { class: 'small', text: 'Its picture is being drawn' }) : !d.pic && !d.waiting && !d.broken && h('span', { class: 'small', text: 'Not drawn yet' })), d.waiting && h('span', { class: 'small', text: 'On this device until Rouh is back' })));
      // One shelf for each month, once there is more than one; the last of a month with nobody beside it takes the whole row.
      const months = new Map();
      for (const d of got) { const m = d.date.slice(0, 7); months.set(m, (months.get(m) || []).concat(d)); }
      for (const [m, those] of months) {
        if (months.size > 1 && !S.finding) out.push(h('h2', { class: 'month', text: said(m + '-15', { month: 'long', year: m.slice(0, 4) === today().slice(0, 4) ? undefined : 'numeric' }) }));
        const shelf = h('div', { class: 'shelf' }, runs(those).map((d) => Array.isArray(d) ? shutRun(d) : card(d, months.size > 1 && !S.finding)));
        let beside = 0;
        for (const one of shelf.children) { if (!one.matches('.card') || one.matches('.lead')) { beside = 0; continue; } beside++; const next = one.nextElementSibling; if (beside % 2 && (!next || next.matches('.shut')) && !S.finding) one.classList.add('alone'); }
        out.push(shelf);
      }
      if (!S.finding && !S.all && S.state.count) {
        const next = button('second more', 'Show more', () => work(next, 'Reading', null, async () => { await more(); paint(find1, false); }));
        out.push(next);
      }
      list.replaceChildren(...(S.finding ? [bar] : []), ...out);
      if (S.finding && ROOT.activeElement !== find) find.focus({ preventScroll: true });
    }
    /** Locked dreams that stand next to each other are one line, with the day of each. */
    const runs = (all) => all.reduce((out, d) => { const last = out[out.length - 1]; if (!d.shut) out.push(d); else if (Array.isArray(last)) last.push(d); else out.push([d]); return out; }, []);
    const shutRun = (some) => {
      const days = new Map();
      for (const d of some) days.set(d.date, (days.get(d.date) || []).concat(d));
      return h('div', { class: 'shut' }, h('img', { class: 'guard', src: ART.lock, alt: '' }), h('div', null, h('b', { text: some.length === 1 ? 'A locked dream' : counted(some.length, 'locked dream', 'locked dreams') }),
        h('div', { class: 'days' }, [...days].map(([day, those]) => shutDay(day, those))),
        button('link go', 'Open', (e) => openThen(e.currentTarget, 'stories'), { 'aria-label': 'Open your locked dreams' })));
    };
    /** One dream opens itself; several of the same day open the list. */
    const shutDay = (day, those) => button('day-b', said(day, { day: 'numeric', month: 'long', year: day.slice(0, 4) === today().slice(0, 4) ? undefined : 'numeric' }) + (those.length > 1 ? ', ' + counted(those.length, 'dream', 'dreams') : ''),
      (e) => { if (those.length > 1) openThen(e.currentTarget, 'stories'); else openThen(e.currentTarget, 'dream', { uid: those[0].uid }); }, { 'aria-label': (those.length > 1 ? counted(those.length, 'locked dream', 'locked dreams') : 'Locked dream') + ', ' + longDay(day) });
    /** The locked ones: that they are open, or that a search does not see them. */
    function behind() {
      const n = S.state.locked;
      const b = button('behind', '', () => { if (S.open) lock('asked'); else openThen(b, 'stories'); });
      b.append(h('b', { text: S.open ? counted(n, 'locked dream open', 'locked dreams open') : counted(n, 'locked dream not searched', 'locked dreams not searched') }), h('span', { class: 'go', text: S.open ? 'Lock now' : 'Open' }));
      return b;
    }
    find.addEventListener('input', () => { S.find = find.value; clear.hidden = !S.find; show(); });
    const clear = button('clear', [icon('x')], () => { find.value = S.find = ''; show(); find.focus(); }, { 'aria-label': 'Clear' });
    const bar = h('div', { class: 'find-wrap' }, icon('find'), find, clear);
    clear.hidden = !S.find;
    S.show = show;
    if (S.state.count) opening();
    setTimeout(show, 0);
    return S.finding ? [h('div', { class: 'finding-top' }), list] : [front, list, write('foot only-phone')];
  };

  /* ---- One dream, as a story ---- */

  VIEWS.dream = function (arg) {
    const d = S.dreams.get(arg.uid);
    if (!d || d.shut) {
      const line1 = errorLine();
      ask('dream?uid=' + arg.uid).then(opened1).then((got) => { put(got); if (S.view === 'dream' && S.arg.uid === arg.uid) draw(); }).catch((e) => fail(line1, wordsFor(e)));
      return [line1];
    }
    const line = errorLine(), pic = picture(d, true), t = S.talks.get(d.uid), title = begins(d).head;
    pic.classList.add('hero');
    if (S.from) { const was = S.from; S.from = null; rise(pic, was); }
    watch();
    if (d.talked && !t && (!d.locked || S.open)) readTalk(d).then(() => { if (S.view === 'dream' && S.arg.uid === d.uid) draw(); }, () => { if (S.view === 'dream' && $('topRight').querySelector('.to-talk')) $('topRight').querySelector('.to-talk').style.visibility = ''; });
    const last = t && t.conclusions[t.conclusions.length - 1], can = !d.broken && !d.waiting;
    const make = S.state.draws.draws && can && !d.pic && d.picture !== 'drawing' && button('second small-b draw', [icon('brush'), d.picture === 'failed' ? 'Draw it again' : 'Draw this dream'], (e) => drawIt(e.currentTarget, d, line));
    const words = d.broken ? 'This one does not open. It may have been damaged where it is kept.' : begins(d).rest, few = words.length <= 150;
    const now = d.waiting ? 'Kept on this device until Rouh is back.' : d.picture === 'drawing' ? (d.pic ? 'A new picture is being drawn. This one stays until then.' : 'A few minutes. You can leave.')
      : d.picture === 'failed' ? (d.why || 'The picture did not come out.').replace(/ Try again\.$/, '') : arg.kept && !d.picture ? 'Kept.' : '';
    return [h('article', { class: 'story' }, h('div', { class: 'hero-in' }, pic, make, !d.pic && d.picture === 'drawing' && h('span', { class: 'draw waits' }, icon('brush'), 'Being painted')), h('div', { class: 'wrap opening' },
      h('div', { class: 'night' }, moon(d.date, true), h('div', null, h('b', null, longDay(d.date)), h('span', null, d.locked && icon('lock'), (d.locked ? 'Locked, under ' : 'Under ') + phaseSaid(phase(dateOf(d.date)))))),
      h('h1', { class: faceOf(d) || sizeOf(title), lang: langOf(title), text: title }), line,
      !same(d) && !whole(d) && h('div', { class: 'dream' + (few ? ' brief' : /^\p{L}{2}/u.test(words) && words.length > 220 && d.title ? ' first' : ''), lang: langOf(words), text: words }),
      h('div', { class: 'asides' }, now && h('p', { class: 'small told', role: 'status', text: now }), can && !d.locked && L.able && h('p', { class: 'small told', text: 'Rouh remembers this dream. Lock it to take it out of its memory.' }))),
      can && chapter(d, t, last)), footOf(
      !d.broken && button('second', [icon('pen'), 'Edit'], () => go('edit', { uid: d.uid })),
      !d.locked && !d.waiting && !d.broken && L.able && button('second', [icon('lock'), 'Lock'], (e) => lockIt1(e.currentTarget, d)),
      button('second dots', [icon('dots')], (e) => menu(e.currentTarget), { id: 'dots', 'aria-label': 'More for this dream', 'aria-haspopup': 'true' }))];
  };
  /** A dream of a few words: there is more to remember before there is anything to explore. */
  const bare = (d, last) => !last && !d.talked && !d.broken && d.words.trim().length <= 34;
  /** Whether a dream is no more than its own title: it is not said twice. */
  const same = (d) => { const plain = (w) => w.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim(); return !d.broken && plain(d.words) === plain(titleOf(d)); };
  /** A sentence that has no title yet is its own title, all of it. */
  const whole = (d) => !d.title && !d.broken && !!begins(d).head && !begins(d).rest;
  /** A dream nobody has given a title opens with its own first words, set large, and the story goes on from there: nothing is said twice. */
  function begins(d) {
    if (d.title || d.broken) return { head: titleOf(d), rest: d.words };
    const all = d.words.trim(), found = all.match(/^[^\n]{1,90}?[.!?…]+(?=\s|$)/) || all.match(/^[^\n]{1,90}(?=\n|$)/) || all.match(/^[^\n]{20,90}[,;:](?=\s)/) || all.match(/^(?:\S+\s+){0,8}\S+/);
    const head = found ? found[0].slice(0, 160) : '';
    return { head: head, rest: all.slice(head.length).trim() };
  }
  /** The picture comes from where it stood in the list. */
  function rise(pic, was) {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    requestAnimationFrame(() => {
      const now = pic.getBoundingClientRect(), k = was.width / now.width;
      if (now.width) pic.animate([{ transformOrigin: '0 0', transform: 'translate(' + (was.left - now.left) + 'px,' + (was.top - now.top) + 'px) scale(' + k + ')' }, { transformOrigin: '0 0', transform: 'none' }], { duration: 620, easing: 'cubic-bezier(.2,.7,.2,1)' });
    });
  }
  /** The next chapter: what the dream stands for, asked or already found. */
  function chapter(d, t, last) {
    const door = h('div', { class: 'foot-land', 'aria-hidden': 'true' }, h('img', { src: ART.door, alt: '', loading: 'lazy' })), name = WHO().name;
    const r = t && t.readings && t.readings[t.readings.length - 1], inside = (...of) => h('section', { class: 'chapter' }, h('div', { class: 'wrap' }, of), door);
    if (r) return inside(h('p', { class: 'small', text: 'What ' + r.with + ' sees in it' }), h('h2', { class: 'spoken heart', lang: langOf(r.head), text: r.head }),
      button('main', 'Read it', () => go('reading', { uid: d.uid })), button('second', 'Talk more', () => explore(d)));
    if (last) return h('section', { class: 'chapter' }, h('div', { class: 'wrap' }, conclusion(t), h('div', { class: 'more-talk' }, button('main', 'Go deeper with ' + name, () => explore(d)))), door);
    if (bare(d, last)) return inside(h('h2', { class: 'asks', text: 'What else was there?' }),
      h('p', { class: 'lede', text: 'A place, a face, a colour, how it felt.' }),
      button('main', 'Write more of it', () => go('edit', { uid: d.uid, more: true })), button('second', 'Explore this dream', () => explore(d)));
    if (d.talked) return inside(h('h2', { text: 'You began to explore it' }), t && t.themes && skyOf(t, 'on'),
      button('main', 'Go on with ' + name, () => explore(d)));
    return inside(h('h2', { text: 'What does it stand for?' }),
      h('p', { class: 'lede', text: name + ' reads it, names what is in it, and asks about one thing at a time. At the end you hear what ' + name + ' sees.' }),
      button('main', 'Explore this dream', () => explore(d)));
  }

  /** The way to what the dream stands for, in the header of its page: the same press as at the end of the story, with no
      need to go there. Its words wait until the talk was read, so they are not first one thing and then another. */
  function toTalk(d) {
    if (!d || d.shut || d.broken || d.waiting) return [];
    const t = S.talks.get(d.uid), r = t && t.readings && t.readings.length, name = WHO().name;
    const b = button('quiet to-talk', r ? 'What ' + name + ' sees' : d.talked ? 'Go on with ' + name : 'Explore with ' + name,
      () => (r ? go('reading', { uid: d.uid }) : explore(d)));
    if (d.talked && !t && (!d.locked || S.open)) b.style.visibility = 'hidden';
    return [b];
  }
  /** What an exploration from before there was a plan had come to. */
  function conclusion(t, here) {
    const last = t.conclusions[t.conclusions.length - 1], before = t.conclusions.slice(0, -1).reverse();
    return h('section', { class: 'concl' }, h('h2', { text: 'What it means to me' }), h('p', { lang: langOf(last.said), text: last.said }), h('span', { class: 'by', text: 'Rouh wrote this from your answers.' }),
      !here && before.length > 0 && h('details', null, h('summary', null, counted(before.length, 'earlier conclusion', 'earlier conclusions'), icon('down')),
        before.map((c) => h('div', { class: 'old' }, h('span', { class: 'small', text: longDay(dayOf(new Date(c.at * 1000))) }), h('p', { text: c.said })))));
  }

  /** The first picture of a dream that has none. */
  function drawIt(btn, d, line) {
    work(btn, 'Starting', line, async () => { Object.assign(d, await opened1(await ask('draw', { uid: d.uid, words: d.locked ? d.words : '' }))); S.busy = false; go('dream', { uid: d.uid }); });
  }

  /** What may be done to this dream, behind the three dots. */
  function menu(at) {
    if ($('menu')) { $('menu').remove(); return; }
    const d = S.dreams.get(S.arg.uid);
    if (!d) return;
    const item = (words, run, then) => button('item', [h('span', { text: words }), then && h('span', { class: 'small', text: then })], (e) => { const b = e.currentTarget; run(b); if ($('menu') && !S.busy) $('menu').remove(); });
    const m = h('div', { class: 'menu', id: 'menu' },
      !d.waiting && !d.broken && L.able && d.locked && item('Keep it unlocked', (b) => unlockIt(b, d), 'It goes into Rouh’s memory.'),
      item('Delete this dream', () => deleteIt(d)));
    m.lastElementChild.classList.add('danger');
    at.after(m);
    if (matchMedia('(min-width: 700px)').matches) { m.style.left = at.offsetLeft + 'px'; m.style.right = 'auto'; }
    /** @type {HTMLElement} */ (m.firstChild).focus();
  }
  ROOT.addEventListener('pointerdown', (e) => { const t = /** @type {Element} */ (e.target); if ($('menu') && !t.closest('#menu, #dots')) $('menu').remove(); });

  async function lockIt1(b, d) {
    if (S.state.exists && !S.state.told && S.state.draws.draws) { go('consent', { uid: d.uid, what: 'lock' }); return; }
    if (!S.state.exists) { NEW.then = () => { told(); return lockNow(d); }; go('passphrase', { first: true, back: { view: 'dream', arg: { uid: d.uid } } }); return; }
    work(b, 'Locking', null, () => lockNow(d));
  }
  async function lockNow(d) {
    const got = await ask('lock', { uid: d.uid });
    d = S.dreams.get(d.uid) || d;   // making the lock read them all again
    S.state.locked++; S.talks.delete(d.uid);
    if (S.open) { PICS.clear(); Object.assign(d, { locked: true, sealed: got.sealed, rev: got.rev }); go('dream', { uid: d.uid }); }
    else { put(shutRow(d.uid, d.date, d.savedAt)); go('stories'); }
    if (!got.left_memory) S.state.leaving++;
    toast((got.shared ? 'Locked, and not shared any more. ' : got.left_memory ? 'Out of Rouh’s memory. ' : 'Rouh is still taking it out of its memory. ') + (got.copies ? 'Older backups keep a readable copy for about ' + got.copies + '.' : 'Older backups may keep a readable copy.'), null, 9000);
    watch();
  }
  async function unlockIt(b, d) {
    work(b, 'Opening', null, async () => {
      // Everything it has is read here and brought back whole: its chat, and every version of its picture.
      const bring = (name, body) => ask('bring', { uid: d.uid, name: name, body: body });
      const t = (await ask('talk?uid=' + d.uid)).sealed;
      if (t) await bring('0.talk', (await L.unsealText(S.open, d.uid + ' talk', t)).trim());
      for (const v of (await ask('pictures?uid=' + d.uid)).versions) {
        for (const kind of ['big', 'small']) await bring(v.id + '.' + kind, await bytesOf(d, kind, v.id));
        if (v.ask) await bring(v.id + '.ask', (await L.unsealText(S.open, d.uid + ' ask', v.ask)).trim());
      }
      const got = await ask('unlock', { uid: d.uid, rev: d.rev, dream: { date: d.date, words: d.words, title: d.title, emoji: d.emoji } });
      Object.assign(d, await opened1(got)); S.state.locked--;
      go('dream', { uid: d.uid });
      toast('Rouh is reading it into its memory.', null, 7000);
    });
  }

  //: The dream just deleted: it goes for good when nobody has pressed Undo, or the page is left.
  let going = null;
  function deleteIt(d) {
    letGo();
    S.dreams.delete(d.uid);
    const count = (by) => { S.total += by; S.state.count += by; if (d.locked) S.state.locked += by; };
    count(-1);
    const proof = S.open && S.open.proof;
    going = { d: d, timer: setTimeout(letGo, 9000), send: () => {
      keep(KEEP.out, waiting().filter((w) => w.uid !== d.uid));
      if (!d.waiting) return ask('delete', { uid: d.uid }, { proof: proof, leaving: true }).then((got) => { if (got && got.left_memory === false) { S.state.leaving++; if (S.view === 'stories' && S.show) S.show(); } });
      return Promise.resolve();
    } };
    go('stories');
    toast('Deleted.', () => {
      if (!going || going.d !== d) return;
      clearTimeout(going.timer); going = null;
      if (d.locked && !S.open) { count(1); toast('It is back, with the locked ones.'); if (S.show) S.show(); return; }
      put(d); count(1); if (S.view === 'stories') go('stories');
    });
  }
  function letGo() {
    if (!going) return;
    const was = going;
    clearTimeout(was.timer); going = null;
    was.send().catch((e) => { if (S.gone) return; toast('It was not deleted. ' + wordsFor(e)); if (!was.d.locked || S.open) { put(was.d); S.state.count++; S.total++; if (was.d.locked) S.state.locked++; if (S.view === 'stories') S.show(); } });
  }

  VIEWS.edit = function (arg) {
    const uid = arg.uid, was = S.dreams.get(uid), line = errorLine();
    if (!was || was.shut) return VIEWS.stories();
    let d = { uid: uid, rev: was.rev, date: was.date, words: was.words, title: was.title || '', emoji: was.emoji, locked: was.locked }, changed = false;
    /** Keep what was changed, and say whether it is kept. */
    async function keepIt() {
      clearTimeout(draftSoon);
      if (!d.words.trim()) { fail(line, 'There are no words in it. Write some, or press Cancel.'); return false; }
      const it = { date: d.date, words: d.words, title: d.title.trim(), emoji: d.emoji || emojiFor(d.words) };
      const sealed = d.locked ? await L.seal(S.open.pub, uid, it) : '';
      const item = Object.assign({ uid: uid, rev: was.waiting ? 0 : was.rev }, d.locked ? { sealed: sealed, day: d.date, pub: S.open.pub } : { dream: it });
      let rev = was.rev, later = false;
      if (was.waiting) later = wait(item);   // not sent yet: it goes as it is now
      else try { rev = (await ask(d.locked ? 'change' : 'write', d.locked ? { uid: uid, sealed: sealed, rev: rev, day: d.date } : { uid: uid, dream: it, rev: rev })).rev; } catch (e) {
        if (e instanceof Offline && wait(item)) later = true;
        else if (e.status === 409) throw new Error('This dream was changed on another device. Copy your words, press Cancel and open it again.');
        else throw e;
      }
      dropDraft();
      Object.assign(was, it, { rev: rev, sealed: sealed || was.sealed, said: null });
      // A title left empty is suggested, as for a new dream.
      if (!it.title && !later) ask('name', { uid: uid, words: d.locked ? it.words : '' }).then(opened1).then((got) => { if (was.title) return; Object.assign(was, { title: got.title }); if (S.view === 'dream' && S.arg.uid === uid && !$('menu')) draw(); }).catch(() => {});
      changed = false;
      return later ? 'later' : 'kept';
    }
    const waits = 'No connection. The change is on this device, and goes by itself when Rouh is back.';
    const save = button('main', 'Save', () => work(save, 'Saving', line, async () => {
      const kept1 = changed ? await keepIt() : 'kept';
      if (!kept1) return;
      go('dream', { uid: uid });
      if (kept1 === 'later') toast(waits);
    }));
    // Every way out but Cancel keeps what was changed: nothing typed is ever lost by going back.
    S.leave = async () => {
      if (!changed) return true;
      const before = { date: was.date, words: was.words, title: was.title };
      try {
        const kept1 = await keepIt();
        if (kept1 && !S.gone) setTimeout(() => toast(kept1 === 'later' ? waits : 'Your changes are saved.', kept1 === 'later' ? null : () => { d = Object.assign({}, d, before); keepIt().then(() => { if (S.view === 'dream' && S.arg.uid === uid) draw(); }, (e) => toast(wordsFor(e))); }), 0);
        return !!kept1;
      } catch (e) { fail(line, wordsFor(e)); return false; }
    };
    // Until something is typed there is nothing to save or to cancel: a picture picked below counts at once.
    const foot = footOf(button('second', 'Done', () => go('dream', { uid: uid })));
    const change = (more1) => { if (!changed) foot.replaceChildren(save, button('second', 'Cancel', () => { changed = false; dropDraft(); go('dream', { uid: uid }); }));
      d = Object.assign({}, d, more1); changed = true; save.disabled = !d.words.trim(); typing(d); };
    const title = titleBox(d.title, 'Title, if you like', (v) => change({ title: v }));
    const words = wordsBox(d.words, '', (v) => change({ words: v }));
    words.classList.add('whole');
    if (arg.more) requestAnimationFrame(() => { words.focus(); words.setSelectionRange(words.value.length, words.value.length); });
    const pic = picture(was, true), down = button('second small-b draw', [icon('brush'), 'Its picture'], () => $('pictures').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }));
    pic.classList.add('over');
    return [h('div', { class: 'edit-land' }, pic, !was.waiting && !was.broken && down), h('article', { class: 'wrap edit' }, h('h1', { class: 'offscreen', text: 'Edit' }), title,
      dayPicker(d.date, (day) => change({ date: day })), words, line,
      !was.waiting && !was.broken && pictures(was, () => d.words, (t) => { if (!d.title && !title.value) { title.value = t; d = Object.assign({}, d, { title: t }); title.dispatchEvent(new Event('fit')); } })),
    foot];
  };

  /** Every version of a dream's picture side by side, and what to change in one. He goes on writing while it draws. */
  function pictures(d, words, named) {
    const box = h('div', { class: 'versions' }), line = errorLine(), state = h('p', { class: 'small', role: 'status', hidden: true });
    const scratch = h('input', { type: 'checkbox', id: 'scratch' }), can = S.state.draws.draws;
    const ask1 = h('textarea', Object.assign({ class: 'words whole what', id: 'what', rows: 2, maxlength: 1500, autocapitalize: 'sentences' }, QUIET));
    const tall = () => { ask1.style.height = 'auto'; ask1.style.height = Math.max(96, ask1.scrollHeight) + 'px'; };
    ask1.addEventListener('focus', () => { P.classList.remove('typing'); P.classList.add('asking'); }); ask1.addEventListener('blur', () => setTimeout(() => P.classList.remove('asking'), 300));
    const other = button('link', 'Let another one draw', () => up2(), { hidden: true }), up2 = async () => { if (!S.leave || await S.leave()) go('settings'); };
    const stays = h('p', { class: 'small', text: 'Everything you do not name stays. The picture you have is kept too.' });
    const label = h('label', { for: 'what', class: 'what-l' }), go1 = button('second', '', () => work(go1, 'Starting', line, start));
    const form = h('div', { class: 'ask-for' });
    let list = null, asked = '';
    function dress2() {
      const none = list && !list.versions.length, on = scratch.checked || none, busy = d.picture === 'drawing';
      label.textContent = on ? 'What should it show?' : 'What should change?';
      ask1.placeholder = on ? 'Leave it empty, and the dream decides' : ''; stays.hidden = on;
      go1.replaceChildren(icon('brush'), on ? 'Draw a new one' : 'Change the picture');
      go1.disabled = !on && !ask1.value.trim(); go1.className = go1.disabled ? 'second' : 'main'; form.hidden = busy;
      state.hidden = !busy && d.picture !== 'failed';
      state.textContent = busy ? (asked ? 'Being drawn: “' + asked + '”. ' : 'The new picture is being drawn. ') + 'A few minutes. You can leave.' : d.picture === 'failed' ? (d.why || 'The picture did not come out.') : '';
      tick.hidden = !!none; other.hidden = busy || d.picture !== 'failed' || S.state.draws.models.length < 2;
    }
    const tick = h('label', { class: 'tick', for: 'scratch' }, scratch, 'Start the picture from scratch');
    ask1.addEventListener('input', () => { tall(); dress2(); }); scratch.addEventListener('change', dress2);
    async function start() {
      const on = scratch.checked || !list.versions.length, from = list.chosen;
      const more1 = on ? { how: list.versions.length ? 'scratch' : 'first', words: words() } : { how: 'change', from: from, words: d.locked ? words() : '', source: d.locked ? await bytesOf(d, 'big', from) : '' };
      const got = await opened1(await ask('draw', Object.assign({ uid: d.uid, ask: ask1.value.trim() }, more1)));
      Object.assign(d, { picture: got.picture, why: got.why });
      asked = ask1.value.trim(); ask1.value = ''; scratch.checked = false; tall(); S.busy = false; setTimeout(dress2, 0); watch();
    }
    const use = (v, b) => work(b, null, line, async () => { list = await ask('pictures/choose', { uid: d.uid, pic: v.id }); d.pic = list.chosen; paint(); });
    function paint() {
      const n = list.versions.length;
      box.classList.toggle('one', n === 1); box.classList.toggle('two', n === 2 || n === 4);
      box.replaceChildren(...list.versions.map((v, i) => {
        const on = v.id === list.chosen, pic = picture(d, n === 1, v.id);
        return h('figure', { class: on ? 'on' : null }, button('see', [pic], () => go('look', { uid: d.uid, pic: v.id }), { 'aria-label': 'Picture ' + (i + 1) + ' of ' + n + ', open it large' }),
          n > 1 && (on ? h('span', { class: 'is-on' }, icon('tick'), 'On the dream') : button('use', 'Use this one', (e) => use(v, e.currentTarget), { 'aria-label': 'Use picture ' + (i + 1) })));
      }));
      dress2();
    }
    /** What came while he was writing: a picture, or the title it was given. */
    S.pics = async () => {
      if (d.title) named(d.title);
      try { list = await ask('pictures?uid=' + d.uid); Object.assign(d, { pic: list.chosen, picture: list.picture, why: list.why }); if (box.isConnected || !box.childNodes.length) paint(); } catch (e) { fail(line, wordsFor(e)); }
    };
    form.append(label, ask1, stays, tick, go1);
    dress2(); S.pics(); watch(); requestAnimationFrame(tall);
    return h('section', { class: 'part pictures', id: 'pictures' }, h('h2', { text: 'Its picture' }), box, state, other, can && form, line);
  }

  /** One version, large: to look at, to pick, or to delete. */
  VIEWS.look = function (arg) {
    const d = S.dreams.get(arg.uid), line = errorLine();
    if (!d || d.shut) return VIEWS.stories();
    const hold = h('div', { class: 'large' }), about = h('div', { class: 'wrap told-of' }), foot = footOf();
    const HOW = { first: 'The first picture', change: 'You asked', scratch: 'Drawn anew', redraw: 'Drawn anew by a better painter' };
    const at = (list, id) => list.versions.findIndex((v) => v.id === id);
    async function paint(list) {
      const i = at(list, arg.pic), v = list.versions[i];
      if (!v) { go('edit', { uid: d.uid }); return; }
      const said1 = !v.ask ? '' : d.locked ? (await L.unsealText(S.open, d.uid + ' ask', v.ask)).trim() : v.ask;
      if (S.view !== 'look' || S.arg !== arg) return;
      const step = (by, words) => { const to = list.versions[i + by]; return button('round-b', [icon(by < 0 ? 'back' : 'next')], () => { arg.pic = to.id; paint(list); }, { 'aria-label': words, disabled: !to }); };
      hold.replaceChildren(picture(d, true, v.id));
      about.replaceChildren(h('div', { class: 'steps' }, h('h1', { class: 'few', text: list.versions.length > 1 ? 'Picture ' + (i + 1) + ' of ' + list.versions.length : 'Its picture' }),
          ...(list.versions.length > 1 ? [step(-1, 'The one before'), step(1, 'The next one')] : [])),
        h('p', { class: 'lede', lang: langOf(said1), text: HOW[v.how] + (v.by && !said1 ? ', by ' + v.by : '') + (said1 ? ': ' + said1 : '.') }), line);
      const on = v.id === list.chosen, drop = button('second danger', 'Delete', () => {
        foot.replaceChildren(button('second danger', 'Delete for good', (e) => work(e.currentTarget, 'Deleting', line, async () => {
          const left = await ask('pictures/delete', { uid: d.uid, pic: v.id });
          Object.assign(d, { pic: left.chosen, picture: left.picture });
          S.busy = false; go('edit', { uid: d.uid }); toast('That picture is deleted.');
        })), button('second', 'Keep it', () => paint(list)));
      });
      foot.replaceChildren(on ? h('span', { class: 'is-on' }, icon('tick'), 'On the dream') : button('main', 'Use this one', (e) => work(e.currentTarget, null, line, async () => {
        const now = await ask('pictures/choose', { uid: d.uid, pic: v.id }); d.pic = now.chosen; S.busy = false; paint(now); })), drop);
    }
    ask('pictures?uid=' + d.uid).then(paint).catch((e) => { about.replaceChildren(line); fail(line, wordsFor(e)); });
    return [hold, about, foot];
  };

  /* ---- who reads a locked dream, before anybody does ---- */

  VIEWS.consent = function (arg) {
    const d = S.dreams.get(arg.uid), line = errorLine(), locks = arg.what === 'lock';
    if (!d) return VIEWS.stories();
    const yes = button('main', locks ? 'Lock it' : 'Explore it', () => work(yes, 'Starting', line, async () => {
      if (locks) { told(); await lockNow(d); return; }
      S.busy = false; go('explore', { uid: d.uid });
    }));
    return [h('section', { class: 'wrap told-to' }, h('h1', { text: locks ? 'Who sees a locked dream' : 'Claude will read this dream to ask you about it' }),
      h('p', { class: 'lede', text: locks ? whoDraws() + ' It says this only once; you find it again in Settings.' : 'Its words, your answers and what Rouh knows of your life go to Anthropic, the company behind Claude, which may keep them for a while. '
        + (canHear() ? 'What you say aloud also goes to ElevenLabs. ' : '') + 'Rouh locks the conversation with the dream.' }), line,
      h('div', { class: 'acts' }, yes))];
  };

  /* ---- The therapist, and the themes of a dream ---- */

  const face = (id) => h('img', { class: 'face', src: ART['face-' + id], alt: '', decoding: 'async' });
  const oneOf = (all, id) => all.find((x) => x.id === id) || all[0];
  const SVG = 'http://www.w3.org/2000/svg';
  const svg = (tag, attrs, ...kids) => { const n = document.createElementNS(SVG, tag); Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, v)); n.append(...kids); return n; };
  const starPath = (x, y, r) => 'M' + Array.from({ length: 10 }, (_, k) => { const a = Math.PI * k / 5 - Math.PI / 2 + .12, l = k % 2 ? r * .5 : r; return (x + l * Math.cos(a)).toFixed(1) + ' ' + (y + l * Math.sin(a)).toFixed(1); }).join('L') + 'Z';
  //: A theme is a star: lit once it was talked about, ringed while it is, an outline while it waits, with a light in it when
  //: it was begun and is to be come back to, a speck when left out.
  const HOW = { done: 'explored', now: 'being talked about', part: 'begun, to come back to', ahead: 'still to come', out: 'left out' };
  const stands = (x) => (x.state === 'ahead' && x.found ? 'part' : x.state);
  /** How its star is drawn: lit only once something was said about it. */
  const lit = (x) => (x.state === 'now' && !x.found ? 'now bare' : stands(x) === 'part' ? 'done' : x.state);
  function starOf(state, x, y, r) {
    const g = svg('g', { class: 'st ' + state });
    if (state.startsWith('now')) g.append(svg('circle', { class: 'ring', cx: x, cy: y, r: r * 1.55 }));
    g.append(state === 'out' ? svg('circle', { class: 'speck', cx: x, cy: y, r: r * .28 }) : svg('path', { d: starPath(x, y, r) }));
    return g;
  }
  const star = (state) => svg('svg', { viewBox: '0 0 32 32', class: 'one-star', 'aria-hidden': 'true' }, starOf(state, 16, 16.500, 10));
  /** Every theme on one thread, small. */
  function skyOf(t, cls) {
    const n = t.themes.length, step = n > 7 ? 15 : n > 6 ? 18 : 21, r = n > 7 ? 5 : 7;
    return svg('svg', { viewBox: '0 0 ' + (n * step + 4) + ' 28', class: 'thread ' + (cls || ''), 'aria-hidden': 'true' },
      svg('path', { class: 'line', d: 'M0 14H' + (n * step + 4) }), ...t.themes.map((x, i) => starOf(lit(x), i * step + 12.500, 14, r)));
  }
  /** The themes as a constellation with their names, joined: on a phone from top to bottom, on a wide page across. */
  function joined(t, pic) {
    const all = t.themes.filter((x) => x.state !== 'out'), n = all.length, down = all.map((_, i) => [i % 2 ? 70 : 24, (i + .5) / n * 100]), over = all.map((_, i) => [(i + .5) / n * 100, [34, 62, 26, 54][i % 4]]);
    const line = (at, cls) => svg('svg', { viewBox: '0 0 100 100', preserveAspectRatio: 'none', class: 'joins ' + cls }, svg('path', { pathLength: 1, d: 'M' + at.map((p) => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('L') }));
    const box = h('div', { class: 'sky-of' + (pic ? ' pic' : ''), 'aria-hidden': 'true' }, pic && h('div', { class: 'behind-it' }, pic), h('div', { class: 'field-of' }, line(down, 'tall'), line(over, 'flat'),
      all.map((x, i) => { const s = h('span', { class: 'named' + (i % 2 ? ' odd' : ''), lang: langOf(x.name) }, star(x.state === 'now' ? (x.found ? 'done' : 'ahead') : lit(x)), h('b', { text: x.name })); [['--x', down[i][0]], ['--y', down[i][1]], ['--wx', over[i][0]], ['--wy', over[i][1]]].forEach((v) => s.style.setProperty(String(v[0]), v[1] + '%')); return s; })));
    box.style.setProperty('--many', String(n));
    return box;
  }

  /* ---- Exploring a dream: a plan, and one question at a time ---- */

  const fresh = () => ({ turns: [], conclusions: [], rev: 0 });
  /** The chat about a dream, opened here when it is a locked one's. */
  async function readTalk(d) {
    const journal = S.open, j = await ask('talk?uid=' + d.uid);
    const t = !d.locked ? j : j.sealed ? Object.assign(JSON.parse(await L.unsealText(journal, d.uid + ' talk', j.sealed)), { rev: j.rev }) : fresh();
    if (d.locked && S.open !== journal) throw new Error('The journal is locked.');
    S.talks.set(d.uid, t);
    return t;
  }
  /** An open dream's talk that earlier therapy went into is read with the lock open: the lock first, then here again. */
  function lockFirst(d, e) {
    if (d.locked || S.open || e.status !== 403) return false;
    go('unlock', { next: { view: S.view, arg: S.arg } });
    return true;
  }
  /** What a message says, in its order, with what it asks set apart: the question, and two when they stand together. */
  function asked(words) {
    const all = words.match(/[^.!?…]*[.!?…]+[”"“»)\]]*\s*|[^.!?…]+$/g) || [words], asks = (x) => /\?[”"“»)\]]*\s*$/.test(x);
    let to = all.length - 1;
    while (to >= 0 && !asks(all[to])) to--;
    if (to < 0) return [['leads', words]];
    let from = to;
    while (from > 0 && asks(all[from - 1])) from--;
    return [['leads', all.slice(0, from).join('').trim()], ['q', all.slice(from, to + 1).join('').trim()], ['leads', all.slice(to + 1).join('').trim()]].filter((x) => x[1]);
  }
  const bareTalk = (t) => { const c = Object.assign({}, t); delete c.rev; return c; };
  async function keepTalk(d, t) {
    const sealed = await L.seal(S.open.pub, d.uid + ' talk', bareTalk(t));
    t.rev = (await ask('keep', { uid: d.uid, sealed: sealed, rev: t.rev })).rev;
    d.talked = true;
  }
  /** What was said, or what was pressed, and the talk as it stands after it. A locked dream's is sealed here. */
  async function tellThem(d, t, words, act) {
    const journal = S.open;
    await openEarlier();
    if (!d.locked) { t = await until(d, await ask('say', { uid: d.uid, said: words || '', act: act || null })); d.talked = true; }
    else {
      if (words) await keepTalk(d, t);   // kept before it is answered, so nothing said is lost
      const got = await until(d, await ask('ask', { uid: d.uid, dream: { date: d.date, words: d.words, title: d.title }, talk: bareTalk(t), act: act || null, notes: await lockedNotes(d) }));
      if (S.open !== journal) throw new Error('The journal is locked.');
      t = Object.assign(got, { rev: t.rev });
      await keepTalk(d, t);
    }
    if (words) WHO().met = true;
    S.talks.set(d.uid, t);
    return t;
  }
  /** An answer that takes longer than one request may: asked after until it is there. */
  async function until(d, j) {
    let lost = 0;
    while (j.working) {
      S.touched = Date.now();
      try { j = await ask('later', { uid: d.uid, working: j.working }); lost = 0; } catch (e) {
        if (!(e instanceof Offline) || ++lost > 20) throw e;
        await new Promise((r) => setTimeout(r, 3000));
      }
    }
    return j;
  }
  /** Earlier therapy is a section of memory of its own, and opens with the journal (`rouh/private_memory.py`): the
      key is unsealed here and lent to Rouh until the journal is locked. Gives back how it stands. */
  async function openEarlier() {
    const journal = S.open;
    if (!journal || journal.earlier) return journal && journal.earlier;
    try {
      let e = await ask('private/state');
      if (!e.empty && !e.open && e.sealed_key) e = Object.assign(e, await ask('private/open', { key: (await L.unsealText(journal, e.about, e.sealed_key)).trim() }));
      if (S.open === journal) journal.earlier = e;
      return e;
    } catch (e) { return null; }   // a talk goes on without it
  }
  /** What was found in the other locked dreams. It goes with a locked dream's talk only, and is kept by nobody. */
  async function lockedNotes(d) {
    const out = [];
    for (const o of dreamsOf((x) => x.locked && !x.shut && x.talked && x.uid !== d.uid).slice(0, 6)) {
      try { const t = S.talks.get(o.uid) || await readTalk(o); if (t.themes) out.push({ date: o.date, title: o.title, talk: bareTalk(t) }); } catch (e) { /* this one is left out */ }
    }
    return out;
  }
  function explore(d) {
    const begun = S.talks.has(d.uid) ? S.talks.get(d.uid).turns.length : d.talked;
    go(d.locked && !begun ? 'consent' : 'explore', { uid: d.uid, what: 'talk' });
  }

  VIEWS.explore = function (arg) {
    const d = S.dreams.get(arg.uid), who = WHO();
    if (!d) return VIEWS.stories();
    let last = null;
    const said = h('div', { class: 'said', 'aria-live': 'polite' }), line = errorLine(), again = button('second small-b', 'Try again', () => step('', last));
    const box = h('textarea', Object.assign({ class: 'answer', rows: 1, 'aria-label': 'Your answer', placeholder: 'Your answer', autocapitalize: 'sentences', value: S.answer && S.answer.uid === d.uid && !S.answer.sent ? S.answer.words : '' }, QUIET));
    /* The talk scrolls in one place, `reel`, and only these move it: `show`, when something was said, and `keep1`, when the
       room for it changed. A scroll of the person's own is never answered with another. */
    const tail = h('div', { 'aria-hidden': 'true' }), reel = h('div', { class: 'reel' });
    const room = () => reel.clientHeight, head = () => $('topRight').offsetHeight + 14;
    const spot = (n) => n.getBoundingClientRect().top - reel.getBoundingClientRect().top + reel.scrollTop;
    const calm = matchMedia('(prefers-reduced-motion: reduce)');
    let top = 0, tall = 0, pushed = 0, byHand = false, aim = null, since = 0;
    const move = (to, smooth) => {
      to = Math.max(0, Math.round(to));
      smooth = smooth && !calm.matches;
      if (Math.abs(to - reel.scrollTop) < 2) { aim = null; return; }
      reel.scrollTo({ top: to, behavior: smooth ? 'smooth' : 'auto' });
      if (smooth) { const on = aim; clearTimeout(on && on.end); aim = { end: setTimeout(() => { aim = null; }, 900) }; } else { aim = null; top = reel.scrollTop; }
    };
    const newest = () => said.lastElementChild;
    /** Empty room under the talk, so that its newest words can stand where they are wanted. */
    const stretch = (to) => { tail.style.height = Math.max(44, Math.ceil(to + room() - spot(tail))) + 'px'; };
    /** What was just said, with room under it for what comes: `mine` at most two fifths down, and an answer whole, or
        from its first word when it is longer than the room. What is in place already is left there. */
    function show(n, mine, smooth) {
      if (!n) return;
      tall = room();
      const from = spot(n), end = from + n.offsetHeight, was = reel.scrollTop;
      let to = mine ? Math.max(was, end - room() * .42) : Math.max(was, Math.min(end + 44 - room(), from - head()));
      if (mine && end - from > room() * .42 - head()) to = Math.max(was, end - room() * .5);   // a long answer of one's own: its end
      pushed = 0;
      stretch(Math.max(to, was));
      move(to, smooth);
      if (aim) aim.again = () => show(n, mine, smooth);
    }
    /** The room became smaller or larger, by the keyboard or a longer answer: the newest words stay in sight, and go back
        by as much when it is over. */
    function keep1() {
      const now = room(), by = tall - now, n = newest(), was = top;
      tall = now;
      if (!by || !n || !n.isConnected) return;
      if (aim) { aim.again(); return; }   // on its way to what was just said: it goes on, to where that stands now
      let to = was;
      if (by > 0) {
        const end = spot(n) + n.offsetHeight, hid = end + 44 - (was + now);
        // Only what was in sight before is kept in sight, and never by so much that its first word goes.
        if (hid > 0 && end <= was + now + by + 44) { const go1 = Math.min(hid, by); pushed += go1; to += go1; }
      } else { const back = Math.min(pushed, -by); pushed -= back; to -= back; }
      stretch(to);
      move(to);
    }
    new ResizeObserver(keep1).observe(reel);
    reel.addEventListener('scroll', () => { if (room() === tall) top = reel.scrollTop; P.classList.toggle('past', reel.scrollTop > 90); }, { passive: true });
    ['wheel', 'touchmove'].forEach((ev) => reel.addEventListener(ev, () => { byHand = true; pushed = 0; aim = null; }, { passive: true }));
    // It grows with the answer, to a third of what is left to see, so the question stays over it.
    const fit = () => {
      const was = reel.scrollTop;
      tail.style.height = tail.offsetHeight + innerHeight + 'px';   // measuring it gives the talk more room for a moment
      if (!box.value) row.classList.remove('tall'); else if (box.scrollHeight > 90) row.classList.add('tall');
      box.style.height = 'auto'; box.style.height = Math.min(box.scrollHeight, Math.max(112, Math.round((window.visualViewport ? visualViewport.height : innerHeight) * .32))) + 'px';
      stretch(was);
    };
    const dress2 = () => { fit(); send.disabled = busy || !box.value.trim(); };
    const wave = bars(), row = h('div', { class: 'ans' });
    let hearing = 'off', busy = false;
    const turn = (state) => {
      hearing = state;
      mic.classList.toggle('on', state === 'on'); mic.disabled = state === 'last';
      mic.setAttribute('aria-label', state === 'on' ? 'I have said it' : 'Say your answer');
      mic.replaceChildren(state === 'on' ? wave.box : icon('mic'));
      if (state === 'off') box.focus({ preventScroll: true });
    };
    const sealed1 = () => d.locked || !!(t && t.private);
    const mic = button('round-b', [icon('mic')], () => { if (hearing === 'off') listen(box, line, turn, wave.level); else hush(turn); }, { 'aria-label': 'Say your answer' });
    const send = button('round-b go', [icon('up')], () => { const w = box.value.trim(); if (!w || busy) return; answering({ uid: d.uid, words: w, locked: sealed1(), sent: true }); holdAnswer(); box.value = ''; dress2(); step(w); }, { 'aria-label': 'Send', disabled: true });
    box.addEventListener('input', () => { dress2(); answering({ uid: d.uid, words: box.value, locked: sealed1() }); });
    box.addEventListener('blur', () => setTimeout(() => { if (box.isConnected) fit(); }, 350));   // once the keyboard is down there is room for more of it
    // A computer's Enter sends, with Shift a new line; a phone's makes a new line.
    box.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !matchMedia('(pointer: coarse)').matches) { e.preventDefault(); send.click(); } });
    row.append(...[box, canHear() && mic, send].filter(Boolean));
    let t = S.talks.get(d.uid) || null;
    const about = h('div', { class: 'about' });

    /** The themes as rows: press one to talk about it now, leave one out, or name one more. */
    function themes(inside) {
      const more = h('input', Object.assign({ class: 'field', id: inside ? 'more-in' : 'more', placeholder: 'Something else in it', 'aria-label': 'Something else in the dream to talk about', maxlength: 60 }, QUIET));
      const act = (a, quick) => () => { if (busy) return; closeSheet(); if (quick) mark(a); else step('', a); };
      const rows = t.themes.map((x) => h('li', { class: 'theme ' + x.state }, h('button', { type: 'button', class: 'to-it', disabled: x.state === 'now' || x.state === 'out', on: { click: act({ do: 'go', theme: x.id }) } }, star(lit(x)),
        h('span', null, h('b', { lang: langOf(x.name), text: x.name }), h('span', { class: 'offscreen', text: ', ' + HOW[stands(x)] + '. ' }), x.state !== 'out' && (x.found || !inside) && h('span', { class: 'small', lang: langOf(x.found || x.about), text: x.found || x.about }), stands(x) === 'part' && h('span', { class: 'small again', text: who.name + ' comes back to this.' }))),
        x.state === 'out' ? button('round', [icon('plus')], act({ do: 'back', theme: x.id }, true), { 'aria-label': 'Bring back ' + x.name }) : !x.found && button('round', [icon('x')], act({ do: 'leave', theme: x.id }, x.state !== 'now'), { 'aria-label': 'Leave out ' + x.name })));
      const add = h('form', { class: 'add', on: { submit: (e) => { e.preventDefault(); const w = more.value.trim(); if (w && !busy) { closeSheet(); step('', { do: 'add', name: w }); } } } }, more, h('button', { type: 'submit', class: 'round-b', 'aria-label': 'Talk about it' }, icon('plus')));
      return [h('ul', { class: 'themes' }, rows), t.themes.length < 9 && add];
    }
    function closeSheet() { if ($('sheet')) { $('sheet').remove(); $('themes').setAttribute('aria-expanded', 'false'); } }
    function sheetOf() {
      if ($('sheet')) { closeSheet(); return; }
      $('themes').setAttribute('aria-expanded', 'true');
      $('topRight').append(h('div', { class: 'sheet', id: 'sheet' }, h('div', { class: 'scrolls' }, themes(true)), mine() > 2 && !t.ready && !t.turns[t.turns.length - 1].read && button('second', 'Bring it together now', () => { closeSheet(); go('bringing', { uid: d.uid }); })));
    }
    const mine = () => (t ? t.turns.filter((x) => x.by === 'me').length : 0);
    const first = () => t && t.themes && t.turns.filter((x) => x.theme).length === 1 && t.turns[t.turns.length - 1].by === 'rouh';

    const drawn = [];
    /** One thing said, as it is now and stays: nothing in it depends on what comes after it. */
    function turnOf(x, i, th, ends) {
      if (x.by === 'me') return [h('p', { class: 'a', text: x.said })];
      return [th && h('p', { class: 'turn-to', lang: langOf(th.name), text: th.name }),
        !(x.read && t.readings) && (x.help ? [['leads', x.said]] : asked(x.said)).map((p) => h('p', { class: p[0], lang: langOf(x.said), text: p[1] })),
        x.recalls && x.recalls.length && h('details', { class: 'from-memory', on: { toggle: (e) => { if (e.target.open && !busy) show(e.target, false, true); } }, open: drawn[i] && !!drawn[i].node.querySelector('details[open]') }, h('summary', { text: 'From what Rouh remembers' }),
          x.recalls.map((r, k) => h('div', { class: 'recall' + (r.wrong ? ' wrong-one' : '') }, h('p', { class: 'small' }, h('span', { text: r.what })),
            button('link dimmer', r.wrong ? 'It is right' : 'Not right', () => mark({ do: 'wrong', turn: i, recall: k, wrong: !r.wrong }))))),
        x.help && h('div', { class: 'help' }, x.help.map((l) => h('a', { href: l.href, target: l.href.startsWith('https:') ? '_blank' : null, rel: 'noreferrer' }, h('b', { class: l.name.includes('.') ? 'site' : null, text: l.name }), h('span', { text: l.what })))),
        ends && conclusion(t, true),
        x.read && t.readings && h('div', { class: 'acts' }, button('main', 'What ' + who.name + ' sees in it', () => go('reading', { uid: d.uid })))].flat();
    }
    /** The talk as it stands. What was drawn and has not changed is not touched, so nothing of it can move. */
    function paint(waits) {
      const turns = t ? t.turns : [], end = turns.length - 1, now = turns[end] || {}, planned = !!(t && t.themes);
      const ends = turns.map((x) => !!x.conclusion).lastIndexOf(true), from = turns.findIndex((x) => x.theme);
      let of = '', n = 0;
      const stood = reel.scrollTop;
      tail.style.height = 2 * room() + 'px';   // what goes from under the newest words never pulls the rest down
      turns.forEach((x, i) => {
        const th = planned && x.by !== 'me' && x.theme && x.theme !== of && i > from && t.themes.find((y) => y.id === x.theme);
        if (x.theme) of = x.theme;
        const sign = JSON.stringify([x.by, x.said, x.recalls, x.help && 1, x.read && !!t.readings, th && th.name, i === ends]), was = drawn[i];
        if (!was || was.sign !== sign) {
          const node = h('div', { class: 'turn ' + (x.by === 'me' ? 'me' : 'them') }, turnOf(x, i, th, i === ends));
          if (was) was.node.replaceWith(node); else said.insertBefore(node, said.children[i] || null);
          drawn[i] = { sign: sign, node: node };
        }
        n = i + 1;
      });
      drawn.splice(n).forEach((x) => x.node.remove());
      while (said.children.length > n) said.lastElementChild.remove();   // what only ever stands under the newest words
      box.placeholder = waits && !planned ? 'Write here' : 'Your answer';
      since = waits ? since || Date.now() : 0;
      if (waits) said.append(waiting(planned, turns.length));
      else if (first()) said.append(h('div', { class: 'laid' }, themes(false)));
      else if (now.ready && t.ready) said.append(h('div', { class: 'acts' }, button('main', 'Bring it together', () => go('bringing', { uid: d.uid }))));
      if (!about.firstChild) {
        about.append(h('h1', { lang: langOf(titleOf(d)), text: titleOf(d) }),
          ...(who.met ? [] : [h('p', { class: 'small', text: who.name + ' is an AI, not a licensed therapist. Everything is kept. Stop whenever you like, or ask what ' + who.name + ' sees in it.' })]));
      }
      if ($('sky') && !$('sheet')) $('sky').replaceChildren(...(planned && !now.help ? [button('quiet', [h('span', { class: 'sky-said' }, skyOf(t), h('span', { text: t.themes.filter((x) => x.state !== 'out' && (x.found || x.state === 'done')).length + ' of ' + counted(t.themes.filter((x) => x.state !== 'out').length, 'theme', 'themes') })), icon('down')], sheetOf, { id: 'themes', 'aria-label': 'The themes: ' + ['done', 'now', 'part', 'ahead'].map((k) => t.themes.filter((x) => stands(x) === k).length + ' ' + HOW[k]).join(', '), 'aria-expanded': 'false' })] : []));
      stretch(stood);
    }
    /** The dots, with words that change as the wait goes on, so that a long one does not look stuck. */
    function waiting(planned, before) {
      const words = h('span', { class: 'small' }), began = since;
      const say = () => {
        const late = Date.now() - began > (planned ? 12000 : 20000);
        words.className = planned && !late ? 'offscreen' : 'small';
        words.textContent = planned ? who.name + (late ? ' is still thinking, and will answer' : ' is thinking about what you said')
          : late ? 'Still reading. ' + who.name + ' is choosing where to begin' : who.name + ' is reading ' + (before ? 'the dream, and what you said before' : 'your dream. It can take a minute');
        if (!late) setTimeout(() => { if (words.isConnected) say(); }, 1000);
      };
      say();
      return h('p', { class: 'thinking', role: 'status' }, h('i'), h('i'), h('i'), words);
    }
    /** The newest thing said, and what stands under it, in sight: after it came, or as the page opens (`at once`). */
    function reveal(atOnce) {
      const turns = t ? t.turns : [], end = turns.length - 1, x = end < 0 ? null : drawn[end];
      if (!x) return;
      if (!atOnce) { x.node.classList.add('new'); if (byHand) { stretch(reel.scrollTop); return; } }
      const under = said.lastElementChild;
      if (first() && !busy) { const to = Math.max(0, spot(x.node) - head()); stretch(to); move(to, !atOnce); return; }   // with the themes under it
      show(x.node, turns[end].by === 'me', !atOnce);
      if (under !== x.node && !busy) show(under, false, !atOnce);
    }
    /** A press that needs no answer. */
    async function mark(act) {
      try { t = await tellThem(d, t, '', act); paint(false); } catch (e) { fail(line, wordsFor(e)); }
    }
    const holds = (x, words) => !!x && x.turns.slice(-2).some((y) => y.by === 'me' && y.said.trim() === words.replace(/—/g, '-').trim());
    const broke = (e) => e instanceof Offline || e.status === 404 && /started again/.test(e.message);
    /** What was said, answered. A line that breaks, or a Rouh that starts again in the middle, is waited for: what was
        said is looked for in the talk first, so it is never said twice. */
    async function reach(words, act) {
      const had = t.turns.length;
      for (let n = 0; ; n++) {
        try { return await tellThem(d, t, words, act); } catch (e) {
          if (!broke(e) || n > 40 || !said.isConnected) throw e;
          if (n === 2) { const w = said.querySelector('.thinking span'); if (w) { w.className = 'small'; w.textContent = 'Waiting for Rouh. What you wrote is kept.'; } }
          await new Promise((r) => setTimeout(r, n < 3 ? 1500 : 4000));
          if (!said.isConnected) throw e;
          try {
            let now = await readTalk(d);
            if (now.working) { await until(d, now); now = await readTalk(d); }
            if (words ? holds(now, words) : now.turns.length > had) {
              t = now; words = ''; act = null;
              if (now.turns[now.turns.length - 1].by !== 'me') return now;
            } else if (words && d.locked) { now.turns.push({ by: 'me', said: words, at: Date.now() / 1000 }); t = now; }
          } catch (e2) { if (!broke(e2)) throw e2; }
        }
      }
    }
    async function step(words, act) {
      last = act || null;
      busy = true; byHand = false; again.remove(); fail(line, '');
      try {
        if (!t) t = await readTalk(d);
        if (words) t.turns.push({ by: 'me', said: words, at: Date.now() / 1000 });
        paint(true);
        if (t.turns.length) reveal(!words && !act);
        t = await reach(words, act);
        if (words) { if (S.answer && S.answer.sent) S.answer = null; forgetAnswer(words); }
        if (!said.isConnected) return;
        if (t.turns[t.turns.length - 1].bring) { go('bringing', { uid: d.uid }); return; }
        busy = false; paint(false); reveal();
      } catch (e) {
        if (!said.isConnected) return;
        // What was said is in the talk, and one press asks for the answer again; or it never got there, and is back in the box.
        let there = !words;
        if (words) { try { const now = await readTalk(d); there = holds(now, words); if (there) t = now; } catch (e2) { /* it is not known: it stays in the box */ } }
        if (!said.isConnected) return;
        busy = false;
        if (!there) { if (holds(t, words)) t.turns.pop(); S.talks.set(d.uid, t); box.value = [words, box.value.trim()].filter(Boolean).join('\n\n'); answering({ uid: d.uid, words: box.value, locked: sealed1() }); }
        paint(false); fail(line, wordsFor(e).replace(/ Try again.*$/, ''));
        if (there) { line.after(again); show(again, false, true); } else show(line, false, true);
      } finally { busy = false; if (said.isConnected) dress2(); S.touched = Date.now(); }
    }
    /** It is in the talk now, so it is not kept here any more; what was begun since stays. */
    function forgetAnswer() {
      if (S.answer && S.answer.uid === d.uid && S.answer.words.trim()) { holdAnswer(); return; }
      const all = kept(KEEP.answer) || {}; delete all[d.uid]; keep(KEEP.answer, Object.keys(all).length ? all : null);
    }
    setTimeout(async () => {
      fit(); tall = room();
      if (t) { paint(false); reveal(true); }   // what is known already is there at once
      if (d.talked && (!t || !d.locked)) { try { t = await readTalk(d); } catch (e) { if (lockFirst(d, e)) return; if (!t) { fail(line, wordsFor(e)); return; } } }
      const left = await answerLeft(d.uid);
      if (!said.isConnected) return;
      if (left && !box.value) {
        // Sent before the page was left, and there: it is not put back into the box.
        if (t && holds(t, left)) { S.answer = null; forgetAnswer(); }
        else { box.value = left; answering({ uid: d.uid, words: left, locked: sealed1() }); }
      }
      if (t && t.working) {
        if (t.bring) { go('bringing', { uid: d.uid, working: t.working }); return; }
        busy = true; paint(true); reveal(true);
        try { await until(d, t); t = await readTalk(d); } catch (e) { if (!broke(e)) fail(line, wordsFor(e)); } finally { busy = false; }
        if (!said.isConnected) return;
        if (t.turns.length && t.turns[t.turns.length - 1].by !== 'me') { delete t.working; paint(false); reveal(); dress2(); return; }
      }
      if (!t || !t.themes || !t.turns.length || t.turns[t.turns.length - 1].by === 'me') step(''); else { paint(false); reveal(true); }
      dress2();
    }, 0);
    const chairs = art('with-' + who.portrait, 'chairs');
    chairs.append(button('their-name', [who.name], () => go('therapist', { uid: d.uid }), { 'aria-label': who.name + ', your therapist. Change who it is' }));
    chairs.addEventListener('wheel', (e) => { if (getComputedStyle(chairs).position === 'absolute') reel.scrollTop += e.deltaY; }, { passive: true });
    P.classList.remove('past');
    reel.append(chairs, about, said, line, tail);
    return [h('div', { class: 'scene session' }, h('div', { class: 'talk' }, reel, row))];
  };

  /* ---- Bringing it together ---- */

  VIEWS.bringing = function (arg) {
    const d = S.dreams.get(arg.uid), line = errorLine(), who = WHO(), t = d && S.talks.get(d.uid);
    if (!d || !t || !t.themes) return VIEWS.stories();
    const word = h('p', { class: 'lede', role: 'status', text: 'It takes a minute or two. You can leave, and it is here when you come back.' }), again = button('main', 'Try again', () => run(), { hidden: true });
    async function run() {
      const had = (t.readings || []).length;
      again.hidden = true; word.hidden = false; fail(line, '');
      try {
        const at = arg.working; arg.working = null;
        const got = at ? await until(d, { working: at }) : await tellThem(d, t, '', { do: 'bring' });
        if (at) S.talks.set(d.uid, got);
        if (S.view !== 'bringing' || S.arg.uid !== d.uid) return;
        go((got.readings || []).length > had || got.readings && got.readings[got.readings.length - 1].at !== (t.readings || [{}])[had - 1]?.at ? 'reading' : 'explore', { uid: d.uid });
      } catch (e) { if (line.isConnected) { word.hidden = true; fail(line, wordsFor(e).replace(/ Try again.*$/, '')); again.hidden = false; } }
    }
    setTimeout(run, 0);
    if (d.locked) word.textContent = 'It takes a minute or two. Stay here until it is done.';
    return [h('section', { class: 'bringing' }, joined(t, d.pic ? picture(d, true).querySelector('img') : painted(h('img', { alt: '' }), ART.openwide)), h('div', { class: 'wrap' }, h('h1', { text: who.name + ' is bringing it together' }), word, line, h('div', { class: 'acts' }, again)))];
  };

  //: How sure a thing is, as a moon: full, half, or a thin one.
  const SURE = { strong: [() => 'Much points to it', .5], likely: [(name) => name + ' finds this likely', .25], guess: [(name) => name + ' has a hunch', .11] };
  const sureMoon = (p) => svg('svg', { viewBox: '-11 -11 22 22', class: 'sure-moon', 'aria-hidden': 'true' }, svg('circle', { r: 10 }), svg('path', { d: p === .5 ? 'M0 -10A10 10 0 1 1 0 10A10 10 0 1 1 0 -10Z' : litPart(p, 10) }));
  const FROM = { dream: 'In the dream: ', memory: 'Rouh remembers: ', earlier: 'Before: ', said: '' };

  VIEWS.reading = function (arg) {
    const d = S.dreams.get(arg.uid), line = errorLine(), t = d && S.talks.get(d.uid);
    if (!d) return VIEWS.stories();
    if (!t) { readTalk(d).then(() => { if (S.view === 'reading') draw(); }, (e) => { if (!lockFirst(d, e)) fail(line, wordsFor(e)); }); return [line]; }
    const r = t.readings && t.readings[t.readings.length - 1], older = (t.readings || []).slice(0, -1).reverse();
    if (!r) return VIEWS.dream({ uid: d.uid });
    const foot = footOf(), feet = () => {
      const more = r.stale || r.claims.some((c) => c.fits === false || c.his);
      foot.replaceChildren(button(more ? 'second' : 'main', 'Talk more', () => explore(d)), ...(more ? [button('main', 'New version', () => go('bringing', { uid: d.uid }))] : []));
    };
    async function mark(c, i, fits, his) { const was = [c.fits, c.his]; c.fits = fits; if (his !== undefined) c.his = his; feet(); try { await tellThem(d, t, '', Object.assign({ do: 'mark', claim: i, fits: fits }, his === undefined ? {} : { his: his })); S.talks.set(d.uid, t); } catch (e) { c.fits = was[0]; c.his = was[1]; fail(line, wordsFor(e)); line.scrollIntoView({ block: 'center' }); } }
    const rests = (c) => h('ul', { class: 'rests' }, c.rests.map((q) => h('li', { class: q.from }, FROM[q.from] && h('span', { text: FROM[q.from] }), h('q', { lang: langOf(q.q), text: q.q }))));
    const claim = (c, i) => {
      const own = h('div', { class: 'own-words' }), yes = button('second small-b', 'It fits', () => press(true)), no = button('second small-b', 'It does not', () => press(false));
      const show = () => {
        yes.setAttribute('aria-pressed', String(c.fits === true)); no.setAttribute('aria-pressed', String(c.fits === false));
        if (c.fits === null) { own.replaceChildren(); return; }
        const box = h('textarea', Object.assign({ class: 'words what', rows: 1, 'aria-label': 'In your words', placeholder: c.fits ? 'Anything to add?' : 'What is it instead?', value: c.his }, QUIET)), keep = button('second small-b', 'Keep it', () => { mark(c, i, c.fits, box.value.trim()); keep.hidden = true; toast('Kept. A new version will count it in.'); }, { hidden: true });
        const tall = () => { box.style.height = 'auto'; box.style.height = box.scrollHeight + 'px'; };
        box.addEventListener('input', () => { keep.hidden = box.value.trim() === c.his; tall(); }); requestAnimationFrame(tall);
        own.replaceChildren(box, keep);
      };
      const press = (v) => { mark(c, i, c.fits === v ? null : v); show(); };
      show();
      return h('article', { class: 'claim' }, h('p', { class: 'sure' }, sureMoon(SURE[c.sure][1]), SURE[c.sure][0](r.with)), h('p', { class: 'see', lang: langOf(c.said), text: c.said }), rests(c), h('div', { class: 'acts fit' }, yes, no), own);
    };
    const all = r.claims.map((c, i) => [c, i]), part = (test) => all.filter((x) => test(x[0])).map((x) => claim(x[0], x[1])), other = part((c) => c.kind === 'second'), pic = d.pic ? picture(d, true).querySelector('img') : painted(h('img', { alt: '' }), ART.openwide);
    feet();
    const copy = button('second small-b', 'Copy', () => navigator.clipboard.writeText(r.short).then(() => toast('Copied.'), () => toast('This browser did not let it be copied. Select the words instead.')));
    return [joined(t, pic), h('section', { class: 'wrap reading' }, h('h1', { class: 'spoken', lang: langOf(r.head), text: r.head }), h('p', { class: 'small', text: 'How ' + r.with + ' sees it. Only you can say what fits.' }), line,
      part((c) => c.kind !== 'second'), other.length > 0 && h('h2', { text: 'Or it could be this' }), other,
      r.open && h('section', { class: 'left-open' }, h('h2', { text: 'Left open' }), h('p', { class: 'see', lang: langOf(r.open), text: r.open })),
      r.short && h('section', { class: 'concl' }, h('h2', { text: 'For your own therapist' }), h('p', { lang: langOf(r.short), text: r.short }), copy),
      older.length > 0 && h('details', { class: 'fold' }, h('summary', null, counted(older.length, 'earlier version', 'earlier versions'), icon('down')), older.map((o) => h('div', { class: 'older' }, h('p', { class: 'small', text: longDay(dayOf(new Date(o.at * 1000))) }), h('p', { class: 'see', text: o.head }), h('ul', null, o.claims.map((c) => h('li', { class: c.fits === false ? 'no' : null }, c.said))))))), foot];
  };

  /* ---- Sharing a reading, and keeping it (`rouh/dreamshare.py`) ---- */

  //: What may be put with the reading. Nothing of the dream goes out unless one of these is on.
  const PIECES = [['dream', 'The dream'], ['picture', 'Its picture'], ['quotes', 'Your quotes'], ['short', 'In short']];

  VIEWS.share = function (arg) {
    const d = S.dreams.get(arg.uid), line = errorLine(), wrong = errorLine(), amiss = errorLine(), t = d && S.talks.get(d.uid);
    if (!d) return VIEWS.stories();
    if (!t) { readTalk(d).then(() => { if (S.view === 'share') draw(); }, (e) => { if (!lockFirst(d, e)) fail(line, wordsFor(e)); }); return [line]; }
    const r = t.readings && t.readings[t.readings.length - 1];
    if (!r) return VIEWS.dream({ uid: d.uid });
    /** Who can read it, as Rouh last said; what is chosen; and the page as it would go out now. */
    let now = null, chosen = [], page = null, turn = 0;
    const has = { dream: !!d.words, picture: !!d.pic, quotes: r.claims.some((c) => c.rests.length), short: !!r.short };

    // The page they get: the very markup, in a root of its own, with its own sheet.
    const inside = h('div'), seen = inside.attachShadow({ mode: 'closed' }), frame = h('div', { class: 'window', role: 'group', 'aria-label': 'The page they get', 'aria-busy': 'true', tabindex: wideNow() ? 0 : null }, inside);
    const all = button('second small-b draw', 'See all of it', () => { const on = gets.classList.toggle('all'); all.textContent = on ? 'Show less' : 'See all of it'; if (!on) gets.scrollIntoView({ block: 'start' }); });
    const gets = h('section', { class: 'gets' }, h('div', { class: 'leaf' }, frame), all);
    // The way back stands over it: what scrolls under that fades first.
    frame.addEventListener('scroll', () => gets.classList.toggle('past', frame.scrollTop > 12), { passive: true });

    /** A locked dream is read on this device alone: what is asked for goes along from here. */
    async function sends(more) {
      $('toast').hidden = true; // what was said of the last press is no longer so
      const body = Object.assign({ uid: d.uid, with: chosen }, more);
      if (d.locked) body.of = { reading: r, dream: { title: d.title, words: chosen.includes('dream') ? d.words : '' }, picture: chosen.includes('picture') && d.pic ? await bytesOf(d, 'big', d.pic) : '' };
      return body;
    }
    /** @param {string} [at] what was just put with it: the page is shown there */
    async function look(at) {
      const mine = ++turn;
      frame.setAttribute('aria-busy', 'true');
      try {
        const got = await ask('share/look', await sends());
        if (mine !== turn || !frame.isConnected) return;
        page = got;
        const put1 = h('div', { class: 'dream-page first' });
        // Markup of Rouh's own, every word in it escaped, and this page's policy lets no script in it run.
        put1.innerHTML = got.html;
        seen.replaceChildren(h('style', { nonce: sheet.nonce, text: got.css }), put1);
        frame.setAttribute('aria-busy', 'false');
        const part = at && at !== 'picture' && chosen.includes(at) && put1.querySelector({ dream: '.dreamt', quotes: '.rests', short: '.paper' }[at]);
        if (!gets.classList.contains('all')) frame.scrollTop = part ? frame.scrollTop + part.getBoundingClientRect().top - frame.getBoundingClientRect().top - (wideNow() ? 100 : 84) : 0;
        says();
      } catch (e) { if (mine === turn) fail(line, wordsFor(e)); }
    }

    const head = h('h1', { role: 'status' }), not = h('p', { class: 'small', hidden: true });
    const adds = h('div', { class: 'adds', role: 'group', 'aria-label': 'Put with it' }), late = h('section', { class: 'behind-now', hidden: true });
    const mail = h('input', Object.assign({ class: 'field', id: 'to-mail', type: 'email', inputmode: 'email', placeholder: 'Their email', 'aria-label': 'Their email', on: { keydown: (e) => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); share.click(); } } } }, QUIET));
    const share = button('main', 'Share', async () => {
      await work(share, 'Sharing', line, async () => {
        const to = mail.value.trim();
        if (!to) { mail.focus(); throw new Error('Whose email is it?'); }
        await give({ what: 'person', email: to });
        mail.value = '';
        if (now.said) fail(line, now.said); else toast('Shared. An email is on its way to them.');
      });
      if (!line.hidden) line.scrollIntoView({ block: 'center' }); // under the field, never under the foot of the window
    });
    const how = h('p', { class: 'small', text: (d.locked ? 'This dream stays locked. ' : '') + (d.locked ? 'They get an email that opens a readable copy, outside the lock, until you stop it.' : 'They get an email that opens a readable copy, until you stop it or lock the dream.') });
    const people = h('ul', { class: 'readers-now' }), person = h('div'), link = h('div');
    const give = async (what) => { now = await ask('share/give', await sends(what)); says(); };
    const stop = (btn, token) => work(btn, 'Stopping', token ? line : wrong, async () => { $('toast').hidden = true; now = await ask('share/give', Object.assign({ uid: d.uid, what: 'stop' }, token ? { token: token } : {})); says(); });

    const names = { dream: 'the dream', picture: 'its picture', quotes: 'the quotes', short: 'the short version' };
    /** What they have that is not shown here now, or the other way round. */
    function behind() {
      const list = (a, b) => a.filter((k) => !b.includes(k)).map((k) => names[k]).join(', ').replace(/, ([^,]*)$/, ' and $1'), yet = list(chosen, now.with), still = list(now.with, chosen);
      return yet ? 'They do not see ' + yet + ' yet' + (still ? ', and still see ' + still : '') + '.' : still ? 'They still see ' + still + '.' : 'They still see this reading as it was before it changed.';
    }
    function says() {
      if (!now) return;
      const n = now.people.length;
      if (page) { not.hidden = false; not.textContent = 'Not on it: the full talk, other dreams' + (page.left ? ', earlier therapy, and ' : ' and earlier therapy') + page.left + '.'; }
      head.textContent = !now.link && !n ? 'Not shared yet' : !n ? 'Anyone with the link can read this' : 'Shared with ' + counted(n, 'person', 'people') + (now.link ? ' and by a link' : '');
      adds.replaceChildren(...PIECES.filter(([k]) => has[k]).map(([k, words]) => { const on = chosen.includes(k); return button('add-it', [icon(on ? 'tick' : 'plus'), words], () => { chosen = PIECES.map((p) => p[0]).filter((p) => (p === k ? !on : chosen.includes(p))); says(); const b = adds.querySelector('[data-piece="' + k + '"]'); if (b) b.focus({ preventScroll: true }); look(k); }, { 'aria-pressed': String(on), 'data-piece': k }); }));
      // What they have is the copy made when it was shared: it changes only when its owner says so.
      late.hidden = !(now.mark && page && page.mark !== now.mark);
      const again = button('main', 'Show them this', () => work(again, 'Changing', line, async () => { await give({ what: 'again' }); toast('They see this one now.'); }));
      late.replaceChildren(h('p', { text: behind() }), again);
      share.className = late.hidden ? 'main' : 'second';
      person.replaceChildren(now.why ? h('p', { class: 'small', text: now.why }) : h('div', { class: 'mail' }, mail, share), line, people);
      people.replaceChildren(...now.people.map((p) => { const b = button('second small-b', 'Stop', () => stop(b, p.token), { 'aria-label': 'Stop sharing with ' + p.email }); return h('li', null, h('div', null, h('b', { text: p.email }), h('span', { class: 'small', text: p.opened ? 'Opened ' + shortDay(new Date(p.opened * 1000)) : 'Not opened yet' })), b); }));
      people.hidden = !n; how.hidden = !!n; // said before the first time; after it, Stop says it
      const at = now.link && (now.link.startsWith('/') ? location.origin + now.link : now.link);
      const make = button('second', 'Make a link', () => work(make, 'Making it', wrong, () => give({ what: 'link' }).then(() => link.scrollIntoView({ block: 'center' })))), off = button('second', 'Turn off', () => stop(off, ''));
      link.replaceChildren(...(at ? [h('p', { class: 'the-link', text: at }), h('div', { class: 'acts' }, button('second', 'Copy link', () => copyOut(at, 'the link')), off)] : [h('p', { class: 'small', text: 'It opens the same page, until you turn it off.' }), h('div', { class: 'acts' }, make)]));
    }
    /** @param {string} [what] */
    const copyOut = (words, what) => navigator.clipboard.writeText(words).then(() => toast('Copied.'), () => toast('This browser did not let it be copied. Select ' + (what || 'the words') + ' instead.'));
    const paper = button('second', 'Save as PDF', () => work(paper, 'Making it', amiss, async () => { await ask('share/paper', await sends()); tell('paper'); }));
    const copy = button('second', 'Copy the words', () => { if (page) copyOut(page.text); });

    ask('share?uid=' + d.uid).then((got) => { now = got; chosen = got.with; says(); return look(); }).catch((e) => { if (!lockFirst(d, e)) fail(line, wordsFor(e)); });
    return [h('div', { class: 'gives' }, gets, h('div', { class: 'wrap to-whom' },
      h('section', { class: 'on-it' }, adds, not, late),
      h('section', { class: 'who-now' }, head, person,
        how,
        t.private && h('p', { class: 'small', text: 'This reading was written with earlier therapy in mind, so read it through first.' })),
      h('section', { class: 'whom' }, h('h2', { text: 'Anyone with a link' }), link, wrong),
      h('section', { class: 'whom' }, h('h2', { text: 'For yourself' }), h('div', { class: 'acts' }, paper, copy), amiss)))];
  };
  const shortDay = (at) => at.toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });
  const wideNow = () => matchMedia('(min-width: 760px)').matches;

  /* ---- Your therapist: who it is ---- */

  VIEWS.therapist = function () {
    const w = WHO(), line = errorLine();
    const put1 = async (what) => { S.state.therapist = Object.assign(w, await ask('therapist', what)); back.hidden = !w.changed; };
    const name = h('input', Object.assign({ class: 'field', id: 'their', value: w.name, maxlength: 40 }, QUIET)), own = h('textarea', Object.assign({ class: 'words style', id: 'own', maxlength: 3000, rows: 3, value: w.own, placeholder: 'What should they know about how you want to work?' }, QUIET));
    const back = button('second', 'Back to the original', () => work(back, 'Changing', line, async () => { await put1({ original: true }); S.busy = false; go('therapist', S.arg); }), { hidden: !w.changed });
    const tall = () => { own.style.height = 'auto'; own.style.height = own.scrollHeight + 'px'; };
    // Kept as it is left, like every other choice on this page.
    const keepIt = (box, k) => box.addEventListener('change', () => { if (!box.value.trim() && k === 'name') { box.value = w.name; return; } put1({ [k]: box.value.trim() }).then(() => toast('Saved.'), (e) => fail(line, wordsFor(e))); });
    keepIt(name, 'name'); keepIt(own, 'own'); own.addEventListener('input', tall); requestAnimationFrame(tall);
    const pick = (kind, all, draws) => all.map((m) => {
      const one = h('input', { type: 'radio', name: kind, id: kind + '-' + m.id, 'aria-label': draws ? m.what : null, on: { change: () => put1({ [kind]: m.id }).then(() => { if (draws) $('main').querySelector('.pic img').src = ART['with-' + m.id]; }, (e) => { fail(line, wordsFor(e)); }) } });
      one.checked = m.id === w[kind];
      return draws ? h('label', { class: 'face-pick', for: kind + '-' + m.id }, one, face(m.id)) : h('label', { class: 'pick', for: kind + '-' + m.id }, one, h('span', null, h('b', { text: m.name }), h('span', { class: 'small', text: m.said })));
    });
    const notes = h('div', { class: 'notes' }), mind = h('details', { class: 'fold', on: { toggle: async () => { if (mind.open) try { drawNotes((await ask('therapist/notes')).notes); } catch (e) { fail(line, wordsFor(e)); } } } }, h('summary', null, 'Kept in mind', icon('down')), notes);
    function drawNotes(all) {
      notes.replaceChildren(...(all.length ? all.map((n) => { const one = h('article', null, h('h3', { lang: langOf(n.title), text: n.title || longDay(n.date) }), h('ul', null, n.lines.map((x) => h('li', { text: x }))), button('second small-b', 'Forget this', (e) => work(e.currentTarget, 'Forgetting', line, async () => { await ask('therapist/forget', { uid: n.uid }); S.talks.delete(n.uid); one.remove(); }), { 'aria-label': 'Forget what was found in ' + n.title })); return one; })
        : [h('p', { class: 'small', text: 'Nothing yet. After a talk, what was found and what was left open is kept here for the next one.' })]), ...(S.state.locked ? [h('p', { class: 'small', text: 'What was found in a locked dream stays locked with it.' })] : []));
    }
    return [h('section', { class: 'wrap set' }, h('h1', { text: 'Your therapist' }), line,
      h('section', { class: 'part' }, h('label', { for: 'their', class: 'offscreen', text: 'Name' }), name), h('section', { class: 'part' }, h('h2', { text: 'Face' }), h('div', { class: 'faces', role: 'radiogroup', 'aria-label': 'Portrait' }, pick('portrait', w.portraits, true))),
      h('section', { class: 'part' }, h('h2', { text: 'Manner' }), h('div', { class: 'picks', role: 'radiogroup', 'aria-label': 'Manner' }, pick('manner', w.manners))),
      h('section', { class: 'part' }, h('h2', { text: 'Way of working' }), h('div', { class: 'picks', role: 'radiogroup', 'aria-label': 'Way of working' }, pick('approach', w.approaches))),
      h('section', { class: 'part' }, h('h2', null, h('label', { for: 'own', text: 'In your own words' })), own), h('section', { class: 'part' }, h('h2', { text: 'Earlier therapy' }), h('div', { class: 'acts' }, button('second', 'See what ' + w.name + ' knows', () => go('earlier')))), mind, h('div', { class: 'acts' }, back))];
  };

  /* ---- Earlier therapy: what Rouh's memory keeps for the therapist alone (`rouh/private_memory.py`) ---- */

  const WHERE = { 'rouh-chat': 'Chat', 'meeting-library': 'Meeting', gmail: 'Email', slack: 'Slack', 'rouh-thoughts': 'Note', 'rouh-memory': 'Note', jobs: 'Job', 'rouh-file': 'File', 'rouh-card': 'Card', 'rouh-task': 'Task' };
  VIEWS.earlier = function () {
    const name = WHO().name, line = errorLine(), state = h('p', { class: 'lede' }), act = h('div', { class: 'acts' }), room = h('div', { class: 'kept-for' });
    const page = h('section', { class: 'wrap set' }, h('div', { class: 'part how' }, h('h1', { text: 'Earlier therapy' }), state, line, act), room);
    const say1 = (words, ...btn) => { state.textContent = words; act.replaceChildren(...btn); act.hidden = !btn.length; };
    const here = () => page.isConnected && S.view === 'earlier' && S.open;
    say1('');
    if (!S.state.exists) {
      say1('Only ' + name + ' can read what is kept here, and your other chats cannot. To read it yourself, choose a PIN first.',
        button('main', 'Choose a PIN', () => { NEW.then = () => { go('earlier'); toast('Your PIN is saved.'); }; go('passphrase', { first: true, plain: true, back: { view: 'earlier' } }); }));
      return [page];
    }
    if (!S.open) { say1('It opens and shuts with your locked dreams.', button('main', 'Open', (e) => openThen(e.currentTarget, 'earlier'))); return [page]; }

    /** One thing: pressed, it opens in its place with all its words. */
    function thing(x, sure) {
      const body = h('div', { class: 'whole' }), box = h('details', { class: 'kept' }, h('summary', null, h('span', null, h('b', { lang: langOf(x.title || x.what), text: x.title || x.what.slice(0, 80) }),
        h('span', { class: 'small', text: [WHERE[x.from], x.when && said(x.when, { day: 'numeric', month: 'long', year: 'numeric' })].filter(Boolean).join(', ') })), icon('down')), body);
      const undo1 = async (again) => {
        try { await ask('private/back', { id: x.id }); if (again) await ask('private/sort', { id: x.id, private: true }); } catch (e) { toast(wordsFor(e)); }
        if (here()) await draw1(true);
      };
      // It leaves the list, and the next one takes its place: of the unsure ones opened, so that each takes one press.
      const gone1 = async (words, undo) => {
        const next = box.nextElementSibling || box.previousElementSibling;
        S.busy = false; box.remove();
        if (next && !sure) next.open = true;
        if (next) next.querySelector('summary').focus({ preventScroll: true });
        toast(words, undo);
        await draw1();
      };
      box.addEventListener('toggle', async () => {
        if (!box.open || body.firstChild) return;
        try {
          const w = await ask('private/one', { id: x.id }), long = w.what.length > 2400, words = h('p', { lang: langOf(w.what), text: long ? w.what.slice(0, 2000) + '…' : w.what });
          const all = long && button('link', 'Read all of it', () => { words.textContent = w.what; all.remove(); });
          const back = w.can_go_back && button('second small-b', 'Put it back in everyday memory', () => work(back, 'Putting it back', line, async () => { await ask('private/back', { id: x.id }); await gone1('Back in everyday memory.', () => undo1(true)); }));
          const sort = (yes, label, busy, done) => { const b = button('second small-b', label, () => work(b, busy, line, async () => { await ask('private/sort', { id: x.id, private: yes }); await gone1(done, yes ? null : () => undo1(false)); })); return b; };
          if (sure && innerWidth < 1000) box.scrollIntoView({ block: 'start' });
          body.replaceChildren(words, all || '', h('div', { class: 'acts' }, sure ? back : [sort(true, 'It is therapy', 'Moving', 'Kept here now.'), sort(false, 'It is not', 'Leaving it', 'It stays in everyday memory.')]));
        } catch (e) { box.open = false; fail(line, wordsFor(e)); }
      });
      return box;
    }

    const kept1 = h('div', { class: 'keeps' }), more1 = h('div'), find = h('input', Object.assign({ class: 'field', type: 'search', 'aria-label': 'Find in earlier therapy', placeholder: 'Find' }, QUIET));
    const shelf = h('section', { class: 'part' }, find, kept1, more1), many = h('span'), unsure1 = h('div', { class: 'keeps' }), unsure = h('details', { class: 'fold calm' }, h('summary', null, many, icon('down')),
      h('p', { class: 'small', text: 'They stay in everyday memory unless you choose.' }), unsure1);
    const readers = h('details', { class: 'fold calm' }, h('summary', null, 'Who could still read it?', icon('down')),
      h('p', { text: 'Nobody in everyday use: no chat, search, brief, job or other person. What was moved here also stays where you first wrote it, and whoever can read it there still can.' }),
      h('p', { text: 'In a session, Anthropic, the company behind Claude, is sent what ' + name + ' looks up here, and may keep it for a while.' }),
      h('p', { text: 'Somebody who took over the whole machine Rouh runs on could open it. Older backups hold what was moved until they run out.' }));
    let asked = 0, again = 0;
    /** `fresh`: drawn again even where something is being read. */
    async function draw1(fresh) {
      const turn = ++asked, about = find.value.trim();
      const e = await openEarlier();
      if (!here() || turn !== asked) return;
      if (!e) { say1('It could not be opened now. Try again in a moment.'); return; }
      let got = { items: [], total: 0, doubtful: [], unsorted: 0 };
      if (!e.empty) try { got = await ask('private/list', {}); if (about) got.found = (await ask('private/list', { about: about })).items; } catch (x) { fail(line, wordsFor(x)); return; }
      if (!here() || turn !== asked) return;
      if (!e.asked) say1('Rouh can look through its memory for what you said in therapy. Only what is clearly therapy moves here, where ' + name + ' can read it and your other chats cannot. Each thing can be put back.',
        button('main', 'Look for it', (ev) => work(ev.currentTarget, 'Starting', line, async () => { await ask('private/gather', {}); S.open.earlier = null; await draw1(); })));
      else say1(e.looking ? 'Rouh is looking through its memory. It takes a while, and you can leave.'
        : got.total ? counted(got.total, 'thing', 'things') + ' that ' + name + ' can read while your locked dreams are open.'
          : 'Rouh looked, and found nothing that is clearly therapy. It keeps looking at what is new.');
      // A thing that is being read stays open, and the rest is drawn again round it the next time.
      const free = (list) => fresh || !list.querySelector('details[open]');
      const show = got.found || got.items;
      if (free(kept1)) { kept1.replaceChildren(...(show.length ? show.map((x) => thing(x, true)) : [h('p', { class: 'small', text: 'Nothing here about that.' })])); next1(got.found ? {} : got); }
      unsure.hidden = readers.hidden = !!about;
      many.textContent = counted(got.unsorted, 'thing', 'things') + ' Rouh is not sure of';
      if (free(unsure1)) unsure1.replaceChildren(...got.doubtful.map((x) => thing(x, false)));
      find.hidden = got.total <= 8 && !about;
      const parts = [(got.total > 0 || got.unsorted > 0 || !e.asked) && readers, got.total > 0 && shelf, got.unsorted > 0 && unsure].filter(Boolean);
      if (parts.some((x) => !x.isConnected) || parts.length !== room.children.length) room.replaceChildren(...parts);
      clearTimeout(again);
      if (e.looking) again = setTimeout(() => { if (here()) { S.open.earlier = null; draw1(); } }, 8000);
    }
    function next1(got) {
      const b = got.next && button('second', 'Show more', () => work(b, 'Reading', line, async () => { const g = await ask('private/list', { before: got.next }); kept1.append(...g.items.map((x) => thing(x, true))); next1(g); }));
      more1.replaceChildren(b || '');
    }
    let soon = 0;
    find.addEventListener('input', () => { clearTimeout(soon); soon = setTimeout(() => draw1(true), 300); });
    draw1();
    return [page];
  };

  /* ---- Opening the locked ones ---- */

  /** Open, by face or finger where this device can, else by asking; then on to `view`. */
  async function openThen(btn, view, arg) {
    const next = { view: view, arg: arg };
    if (canPasskey && passkeysHere().length && !(mac && mac.dead)) {
      let why = '';
      await work(btn, null, null, () => withPasskey().catch((e) => { if (e.name !== 'NotAllowedError') why = wordsFor(e); }));
      if (S.open) { go(view, arg); return; }
      go('unlock', { why: why, next: next });
      return;
    }
    go('unlock', { next: next });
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
    await mendBack(raw);
  }
  /** The way back in, made where there is none that works here: in a journal with a recovery key, whose place it takes,
      or on a machine Rouh was moved to. Rouh first sees that it opens this journal (`dream_recovery.hold`). */
  async function mendBack(raw) {
    const w = envelopeOf('account'), old = !!envelopeOf('recovery');
    if (w && !w.elsewhere && !old) return;
    try {
      Object.assign(S.state, await ask('ways/add', { way: await accountWay(raw, S.open.pub) }));
      // A moment later, because going on to the dreams puts away what the last screen said.
      if (old && !envelopeOf('recovery')) setTimeout(() => { if (S.open) toast('Your recovery key is no longer needed. Throw it away.'); }, 400);
    } catch (e) { /* the old way still works, and this is tried again the next time it is opened */ }
  }
  /** What gets the person back in, said wherever a PIN is chosen. */
  function backSaid() {
    const b = S.state.back, by = b.password ? 'your Rouh password' : b.passkey ? 'the passkey you sign in to Rouh with' : '';
    if (!by) return 'If you forget the ' + passName() + ', you need a Rouh password to get back in. You have none yet: set one in Rouh, under You, Account.';
    return 'If you forget the ' + passName() + ', ' + by + (b.mail ? ' and a code sent to ' + b.mail + ' let you back in.' : ' lets you back in after three days.');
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

  /** `next`: where to go once open. `again`: it is open, and a way in is about to be changed. */
  VIEWS.unlock = function (arg) {
    const a = Object.assign({}, arg), line = errorLine(), pass = envelopeOf('passphrase'), here = !!pass && !pass.elsewhere;
    const next = a.next || { view: 'stories' }, account = !!envelopeOf('account'), old = !!envelopeOf('recovery');
    if (!here && a.way !== 'recovery') {
      if (account) return VIEWS.forgot(a);
      a.way = 'recovery';
      a.why = 'Rouh was moved to another machine, and your PIN stayed there. The recovery key opens your dreams, and then you set a PIN again.';
    }
    const key = a.way === 'recovery', name = passName();
    const box = h('input', key ? { type: 'text', id: 'secret', class: 'field key-in', autocomplete: 'off', autocapitalize: 'characters', spellcheck: 'false',
      placeholder: 'XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX', 'data-first': true }
      : { type: 'password', id: 'secret', class: 'field', autocomplete: 'current-password', inputmode: name === 'PIN' ? 'numeric' : 'text', 'data-first': true });
    const go2 = h('button', { class: 'main', type: 'submit' }, a.again ? 'Next' : 'Open');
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
      }).then(() => { if (S.raw) { if (key && !a.again) go('passphrase', { forgot: true, next: next }); else go(next.view, next.arg); } });
    } } },
      h('label', { for: 'secret', text: key ? 'Recovery key' : name === 'PIN' ? 'PIN' : 'Passphrase' }),
      // Tells a password manager that this is not the password that signs the person in to Rouh.
      !key && h('input', { type: 'text', name: 'username', autocomplete: 'username', value: 'Dream journal', class: 'offscreen', tabindex: '-1', 'aria-hidden': 'true', readonly: true }),
      box, line, go2);
    const other = [];
    if (canPasskey && passkeysHere().length && !(mac && mac.dead)) other.push(button('link', 'Use ' + checkName, (e) => work(e.currentTarget, 'Asking', line, withPasskey).then(() => { if (S.raw) go(next.view, next.arg); })));
    // The first time on a device is typed, so the way to the quicker one is here until it is made.
    if (canPasskey && !passkeysHere().length && !a.again) other.push(button('link', 'Use ' + checkName + ' from now on', () => go('unlock', { way: a.way, again: true, quicker: true, next: { view: 'face', arg: { next: next } } })));
    if (!key && account) other.push(button('link', 'Forgot your ' + name + '?', () => go('forgot', { next: next })));
    if (old && (key || !account)) other.push(key ? here && button('link', 'Use the ' + name, () => go('unlock', Object.assign({}, a, { way: '' }))) : button('link', 'I forgot it: use the recovery key', () => go('unlock', Object.assign({}, a, { way: 'recovery' }))));
    if (key) other.push(button('link', 'I have lost every way in', () => go('lost')));
    return [h('section', { class: 'wrap told-to' },
      h('h1', { text: a.quicker ? 'Turn on ' + checkName : a.again ? 'Show it is you' : 'Open your locked dreams' }),
      a.quicker && h('p', { class: 'lede', text: 'Open them the usual way once more. Then ' + checkName + ' does it.' }), a.why && h('p', { class: 'small', id: 'why', role: 'status', text: a.why }), form, h('div', { class: 'links' }, other))];
  };

  /** Forgot the PIN: who you are, shown now, and then the code from your email. Then a new PIN. */
  VIEWS.forgot = function (arg) {
    const a = Object.assign({}, arg), line = errorLine(), back = S.state.back, next = a.next || { view: 'stories' };
    const w = envelopeOf('account'), key = back.passkey && canPasskey && !mac;
    const whole = (title, lede, ...rest) => [h('section', { class: 'wrap told-to' }, h('h1', { text: title }), h('p', { class: 'lede', text: lede }), rest)];
    if (w && w.elsewhere) {
      const mine = canPasskey && passkeysHere().length > 0;
      return whole('Rouh was moved to another machine', 'What opens your locked dreams stayed on the old one. ' + (mine ? checkSaid() + ' still opens them here.' : 'Open them on a phone or computer where Face ID, Touch ID or a fingerprint is set up for this journal. Then you set a new PIN.'),
        line, mine && button('main', 'Use ' + checkName, (e) => work(e.currentTarget, 'Asking', line, withPasskey).then(() => { if (S.raw) go('passphrase', { forgot: true, next: next }); })),
        button('link', 'None of my devices can open them', () => go('lost')));
    }
    if (a.opensAt) {
      return whole('Come back on ' + said(dayOf(new Date(a.opensAt * 1000)), { weekday: 'long', day: 'numeric', month: 'long' }),
        (a.fresh ? 'Your Rouh password or passkey is newer than the lock on your dreams, so Rouh waits three days before it is enough. '
          : 'Rouh cannot send you a code by email, so it waits three days instead. ') + 'From ' + new Date(a.opensAt * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
          + ' that day you can choose a new PIN here. Your dreams stay as they are, and if you remember the PIN before then, it still works.',
        button('main', 'Back to my dreams', () => go('stories')));
    }
    if (!back.password && !back.passkey) {
      return whole('You need a Rouh password first', 'It shows Rouh that it is you. Set one in Rouh, under You, Account, then come back here. Your dreams stay as they are.', button('main', 'Back to my dreams', () => go('stories')));
    }
    /** What the first step said: the wait, the code, or, on a Rouh with no email, what opens the journal. */
    const proven = async (got) => {
      if (got.opens_at) { go('forgot', { next: next, opensAt: got.opens_at, fresh: got.new }); return; }
      if (!got.code) { await finish(''); return; }
      await ask('code', {});
      go('forgot', { next: next, sent: true });
    };
    const finish = async (code) => {
      const got = await ask('back', { code: code });
      const raw = await L.unwrap('account', L.unb64(got.secret), got.envelope, S.state.public_key);
      if (!raw) throw new Error('That did not open your dreams. Try again.');
      await came(raw);
      go('passphrase', { forgot: true, next: next });
    };
    const box = h('input', a.sent ? { type: 'text', id: 'secret', class: 'field key-in', inputmode: 'numeric', autocomplete: 'one-time-code', 'data-first': true }
      : { type: 'password', id: 'secret', class: 'field', autocomplete: 'current-password', 'data-first': true });
    const go2 = h('button', { class: 'main', type: 'submit' }, a.sent ? 'Open' : 'Next');
    const form = h('form', { class: 'stack', on: { submit: (e) => {
      e.preventDefault();
      if (!box.value.trim()) { fail(line, a.sent ? 'Type the code first.' : 'Type your Rouh password first.'); return; }
      work(go2, a.sent ? 'Opening' : 'Checking', line, async () => {
        try { if (a.sent) await finish(box.value); else await proven(await ask('back/prove', { password: box.value })); }
        catch (e1) { box.select(); throw e1; }
      });
    } } }, h('label', { for: 'secret', text: a.sent ? 'The code' : 'Your Rouh password' }), box, line, go2);
    if (a.sent) {
      const send = button('link', 'Send it again', () => work(send, 'Sending', line, async () => { await ask('code', {}); toast('Sent again. Use the newest one.'); }));
      return whole('Type the code from your email', 'It went to ' + back.mail + ' and works for 15 minutes.', form, h('div', { class: 'links' }, send));
    }
    const useKey = (cls) => button(cls, 'Use the passkey you sign in with', (e) => work(e.currentTarget, 'Asking', line, async () => proven(await ask('back/prove', { passkey: await L.signIn(await ask('back/challenge', {})) }))));
    return whole('Show that it is you', back.mail ? 'Then a code goes to ' + back.mail + ', and you choose a new PIN. Your dreams stay as they are.' : (w && w.opens_at && w.opens_at * 1000 < Date.now() ? 'Then you choose a new PIN.' : 'Rouh cannot send you a code by email here, so it waits three days before you choose a new PIN.') + ' Your dreams stay as they are.',
      back.password ? form : line, !back.password && (key ? useKey('main') : h('p', { class: 'lede', text: 'Open this page in the browser where you sign in to Rouh with a passkey.' })),
      back.password && key && h('div', { class: 'links' }, useKey('link')));
  };

  /* ---- Settings ---- */

  VIEWS.settings = function () {
    const st = S.state, line = errorLine(), had = dreamsOf((d) => !!d.pic).slice(0, 2), draws = st.draws.draws;
    const box = h('textarea', { class: 'words style', id: 'style', 'aria-label': 'The picture style', value: st.style, maxlength: 1200, spellcheck: 'false' });
    const save = button('main', 'Save the style', () => work(save, 'Saving', line, () => put1({ style: box.value }, 'Saved. The next picture is drawn like this.')));
    const first = button('second', 'Back to the original', () => { box.value = st.original_style; box.dispatchEvent(new Event('input')); });
    async function put1(what, words) { Object.assign(S.state, await ask('settings', what)); S.busy = false; go('settings'); toast(words); }
    const change = () => { save.hidden = box.value.trim() === st.style || !box.value.trim(); first.hidden = box.value.trim() === st.original_style; };
    const tall = () => { box.style.height = 'auto'; box.style.height = box.scrollHeight + 'px'; };
    box.addEventListener('input', () => { change(); tall(); }); change(); requestAnimationFrame(tall);
    const by = st.draws, pickBy = (m) => {
      const one = h('input', { type: 'radio', name: 'by', id: 'by-' + m.id, on: { change: () => ask('settings', { model: m.id }).then((j) => { Object.assign(S.state, j); go('settings'); toast('The next picture is drawn by ' + m.name + '.'); }, (e) => { toast(wordsFor(e)); go('settings'); }) } });
      one.checked = m.id === by.model; one.disabled = !by.may_pick;
      return h('label', { class: 'pick', for: 'by-' + m.id }, one, h('span', null, h('b', { text: m.name }), h('span', { class: 'small', text: m.said })));
    };
    return [h('section', { class: 'wrap set' }, h('h1', { text: 'Settings' }),
      h('section', { class: 'part' }, h('h2', { text: 'Your therapist' }), h('div', { class: 'who' }, face(WHO().portrait), h('div', null, h('b', { text: WHO().name }), h('p', { class: 'small', text: oneOf(WHO().manners, WHO().manner).name + '. ' + oneOf(WHO().approaches, WHO().approach).name + '.' })),
        button('second small-b', 'Change', () => go('therapist', {}), { 'aria-label': 'Change your therapist' }))),
      h('section', { class: 'part' }, h('h2', { text: 'Picture style' }), draws ? [had.length > 1 && h('div', { class: 'strip', 'aria-hidden': 'true' }, had.map((d) => { const p = picture(d); p.classList.add('tiny'); return p; })),
         h('details', { class: 'fold', on: { toggle: tall } }, h('summary', null, 'Change the style', icon('down')), box, h('div', { class: 'acts' }, save, first)), line]
        : h('p', { class: 'lede', text: 'Nothing here can draw yet, so each dream keeps a painted place of the night land. Sign Codex in with a ChatGPT plan in Rouh, under Connections, or add a picture server under Models.' })),
      by.models.length > 0 && h('section', { class: 'part' }, h('h2', { text: 'Who draws' }), h('div', { class: 'picks', role: 'radiogroup', 'aria-label': 'Who draws' }, by.models.map(pickBy))),
      (st.exists || !L.able) && h('section', { class: 'part' }, h('h2', { text: 'Locked dreams' }), lockPart()),
      h('section', { class: 'part' }, h('h2', { text: 'Who reads a dream' }), h('dl', { class: 'readers' }, [
        ['Claude, from Anthropic', 'Its words once, to plan the picture; then the picture, to see that nobody has two heads. When you explore it: your answers, and what Rouh remembers of your life that may belong to it.'],
        draws && (by.server ? ['Your own server', 'Draws from Claude’s plan, never from your words.'] : [by.name === 'ChatGPT' ? 'ChatGPT, from OpenAI' : by.name, 'Draws from Claude’s plan, never from your words. When you ask for a change it gets the picture and what you ask.']),
        st.hears && ['ElevenLabs', 'Hears it when you say it. The sound is not kept here.'],
        ['Rouh’s memory', 'Your open dreams, read once more by the model that reads the rest of your memory, and kept as dreams, never as facts. Only you can ask about them, and a chat is told the night, not the words. Locking a dream takes it out, with all that was made of it.']].filter(Boolean).map((x) => h('div', null, h('dt', { text: x[0] }), h('dd', { text: x[1] })))),
        h('p', { class: 'small', text: 'A locked dream is read the same way, once, for its picture. It is explored only when you ask.' })))];
  };

  /** What opens the locked dreams, and changing it. */
  function lockPart() {
    const st = S.state, ways = st.ways;
    if (!L.able) return h('p', { class: 'wrong', text: 'Locking needs a secure address (https). Open Rouh at its own name.' });
    if (!S.open) return h('div', { class: 'acts' }, button('second', 'Change how they open', (e) => openThen(e.currentTarget, 'settings')));
    const since = (at) => 'Since ' + said(dayOf(new Date(at * 1000)), { day: 'numeric', month: 'long', year: 'numeric' });
    const again = (view, arg) => () => go('unlock', { again: true, next: { view: view, arg: arg } });
    const row = (ico, name, words, act) => h('li', { class: 'way' }, icon(ico), h('div', null, h('b', { text: name }), words && h('p', { text: words })), act);
    const keys = ways.filter((w) => w.kind === 'passkey'), pass = envelopeOf('passphrase');
    const list = keys.map((w) => row('face', w.name, since(w.made_at) + (w.host !== location.hostname ? ', at ' + w.host + ' only' : ''), button('second small-b', 'Remove', () => go('remove', w.id), { 'aria-label': 'Remove ' + w.name })));
    if (pass) list.push(row('words', pass.pin || pass.elsewhere ? 'PIN' : 'Passphrase', pass.elsewhere ? 'Works only on the machine it was set on' : '',
      button('second small-b', pass.elsewhere ? 'Set again' : pass.pin ? 'Change' : 'Change to a PIN', again('passphrase'), { 'aria-label': pass.pin ? 'Change the PIN' : 'Set a new PIN' })));
    list.push(row('mail', 'If you forget the ' + passName(), backSaid().replace(/^If you forget the \w+, /, '').replace(/^./, (c) => c.toUpperCase()), null));
    return [h('ul', { class: 'ways' }, list),
      canPasskey && mac && passkeysHere().length ? mac.dead && button('second', 'Set up Touch ID again', again('face'))
        : canPasskey ? !passkeysHere().length && button('second', 'Use ' + checkName + ' on this ' + device, again('face')) : inApp && h('p', { class: 'small', text: appWords() })];
  }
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
      go('settings');
    }));
    return [h('section', { class: 'wrap told-to' }, h('h1', { text: 'Remove ' + w.name + '?' }),
      h('p', { class: 'lede', text: (w.synced ? 'This passkey is shared by every device on the same keychain, so none of them will open them with it. ' : '')
        + 'Your dreams stay, and the other ways in still work.' }), line,
      h('div', { class: 'acts' }, go2, button('second', 'Keep it', () => go('settings'))))];
  };

  /* ---- making a way in: with the first locked dream, and later ---- */

  const NEW = { then: null };

  async function accountWay(raw, pub) {
    const secret = L.random(32);
    return { kind: 'account', envelope: await L.wrap('account', secret, raw, pub), secret: L.b64(secret) };
  }

  function pinProblem(p) {
    const n = p.normalize('NFKC').trim().length;
    return n < PIN_LEAST ? 'At least ' + PIN_LEAST + ' digits. This has ' + n + '.' : '';
  }

  /** `first`: the first locked dream needs a lock. `forgot`: opened another way a moment ago. */
  VIEWS.passphrase = function (arg) {
    const a = arg || {}, line = errorLine(), next = a.next || { view: a.forgot ? 'stories' : 'settings' };
    const one = h('input', { type: 'password', id: 'pass1', class: 'field', autocomplete: 'new-password', inputmode: 'numeric', 'data-first': true });
    const two = h('input', { type: 'password', id: 'pass2', class: 'field', autocomplete: 'new-password', inputmode: 'numeric' });
    // A phone shows its number keys, and its letters for whoever wants words. A computer's keyboard has both already.
    const letters = button('link', 'Use letters', () => {
      const now = one.inputMode === 'numeric' ? 'text' : 'numeric';
      one.inputMode = two.inputMode = now;
      letters.textContent = now === 'text' ? 'Use numbers' : 'Use letters';
      one.focus();
    }, { hidden: !matchMedia('(pointer: coarse)').matches });
    const go2 = h('button', { class: 'main', type: 'submit' }, a.first && !a.plain ? 'Lock this dream' : 'Save the PIN');
    const form = h('form', { class: 'stack', on: { submit: (e) => {
      e.preventDefault();
      const bad = pinProblem(one.value) || (one.value !== two.value ? 'The two are not the same.' : '');
      if (bad) { fail(line, bad); return; }
      work(go2, 'Locking', line, async () => {
        if (a.first) { await create(one.value); return; }
        S.state = Object.assign(S.state, await ask('ways/add', { way: await L.wrapHeld(one.value, S.raw, S.open.pub) }));
        go(next.view, next.arg);
        toast('The new ' + passName() + ' is saved.');
      });
    } } },
      h('input', { type: 'text', name: 'username', autocomplete: 'username', value: 'Dream journal', class: 'offscreen', tabindex: '-1', 'aria-hidden': 'true', readonly: true }),
      h('label', { for: 'pass1', text: 'PIN' }), one, letters, h('label', { for: 'pass2', text: 'Type it again' }), two, line, go2);
    return [h('section', { class: 'wrap told-to' }, h('h1', { text: a.plain ? 'Choose a PIN' : a.first ? 'Choose a PIN for your locked dreams' : 'Choose a new PIN' }),
      h('p', { class: 'lede', text: '4 digits or more. ' + (a.first ? backSaid() : 'Longer is safer.') }), a.first && a.back && !a.plain && !S.state.told && h('p', { class: 'small', text: whoDraws() }), form, a.first && h('details', { class: 'fold' }, h('summary', null, 'Who else could open them?', icon('down')), h('p', { class: 'small', text: 'To let you back in, Rouh keeps a spare key on its own machine, apart from your dreams and their backups. Only somebody who took over that whole machine could use it, or work out a short PIN.' })))];
  };

  /** The lock is made, and what waited for it is done at once. Face or finger is offered after that. */
  async function create(pin) {
    if (!S.state.exists) {
      const b = await L.born(), proof = await L.proofOf(b.raw);
      Object.assign(S.state, await ask('start', { public_key: b.pub, proof_hash: await L.proofHash(proof), ways: [await L.wrapHeld(pin, b.raw, b.pub), await accountWay(b.raw, b.pub)] }));
      await came(b.raw);
    }
    const raw = S.raw && S.raw.slice(), then = NEW.then;
    NEW.then = null;
    try { if (then) await then(); } catch (e) { NEW.then = then; throw e; }
    if (canPasskey && raw) { S.raw = raw; go('face', { next: { view: S.view, arg: S.arg } }); }
  }

  /** `next`: where to go on to. */
  VIEWS.face = function (arg) {
    const line = errorLine(), next = (arg && arg.next) || { view: 'settings' };
    let made = null;
    const leave = () => go(next.view, next.arg);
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
      toast(checkSaid() + ' opens them on this ' + device + ' now.');
    }));
    return [h('section', { class: 'wrap told-to' },
      h('h1', { text: 'Open them with ' + checkName }),
      h('p', { class: 'lede', text: (checkName === 'Face ID' ? 'One look at this ' : checkName === 'Touch ID' ? 'One touch on this ' : 'Your face, finger or PIN on this ') + device + ' opens your locked dreams. The ' + passName() + ' still does too.' }), line,
      h('div', { class: 'acts' }, act, button('second', 'Not now', leave)))];
  };

  /* ---- every way in lost ---- */

  VIEWS.lost = function () {
    const line = errorLine();
    const go2 = button('second', 'Erase them in seven days', () => work(go2, 'Asking', line, async () => {
      S.state = Object.assign(S.state, await ask('erase', { sure: true }));
      S.note = eraseNote();
      go('tonight');
    }));
    return [h('section', { class: 'wrap told-to' }, h('h1', { text: 'Rouh cannot open them for you' }),
      h('p', { class: 'lede', text: envelopeOf('recovery') ? 'Look for the recovery key once more: a printed page, or your password manager.' : 'What opens them stayed on the machine Rouh was moved from. If you still have that machine, open them there.' }),
      h('p', { class: 'lede', text: 'If there is truly nothing left, you can erase the locked dreams and start with a new lock. It waits seven days first, and opening them in that time stops it. The dreams that are not locked stay.' }), line,
      h('div', { class: 'acts' }, go2))];
  };

  /* ---- beginning ---- */

  // A phone's keyboard covers the page rather than making it shorter. While a dream is typed the page is as tall
  // as what is left to see, so the box scrolls inside itself, its last line and Save always in view.
  if (window.visualViewport) {
    const fit = () => {
      if (visualViewport.scale > 1.01) return;   // two fingers brought it nearer: nothing of the page moves for that
      document.documentElement.style.setProperty('--seen', visualViewport.height + 'px');
      document.documentElement.style.setProperty('--off', visualViewport.offsetTop + 'px');
    };
    visualViewport.addEventListener('resize', fit); visualViewport.addEventListener('scroll', fit); fit();
  }
  // With the keyboard up the page around this one is shorter, and Rouh's round button is not over the foot.
  let tallest = innerHeight, across = innerWidth;
  window.addEventListener('resize', () => {
    const wider = innerWidth !== across;
    if (wider) { across = innerWidth; tallest = 0; }
    tallest = Math.max(tallest, innerHeight);
    P.classList.toggle('keys', innerHeight < tallest - 140);
    if (wider && S.view === 'stories' && S.show && !S.finding) S.show();   // the threads are as wide as the sky
  });
  // Pressing Save must not first close the keyboard, which would move Save away from under the finger.
  $('main').addEventListener('mousedown', (e) => {
    if ((P.classList.contains('typing') || S.view === 'explore' && typingIn()) && /** @type {Element} */ (e.target).closest('button')) e.preventDefault();
  });

  const eraseNote = () => 'The locked dreams will be erased on ' + longDay(dayOf(new Date(S.state.erase_at * 1000))) + '. Opening them before then stops that.';
  async function begin() {
    mac = await L.macState();
    if (mac && mac.can) canPasskey = true;
    try { S.state = await ask('state'); } catch (e) {
      $('main').replaceChildren(scene('lampout', h('section', { class: 'wrap told-to' }, h('h1', { text: 'Rouh is not answering' }), h('p', { class: 'lede', text: e instanceof Offline ? 'Your dreams are kept there. Try again in a moment.' : wordsFor(e) }),
        h('div', { class: 'acts' }, button('main', 'Try again', begin)))));
      tell('ready');
      return;
    }
    if (takeDraft()) S.note = 'The dream you had begun is kept with the others.';
    if (S.state.erase_at) S.note = eraseNote();
    sendWaiting();
    const at = kept(KEEP.at);
    if (at && Date.now() - at.at < 600000 && !S.draft && !S.note) {
      try { await more(); } catch (e) { /* the list says it */ }
      const d = S.dreams.get(at.uid);
      if (d && !d.locked && d.talked) { go('explore', { uid: d.uid, what: 'talk' }); tell('ready'); return; }
    }
    // The list, or, with a dream left half written, the page to write on.
    go(!S.draft && !S.note ? 'stories' : 'tonight');
    tell('ready');
  }

  // Rouh's own keys, handed on; and Escape, which first leaves a field and then the journal.
  const typingIn = () => { const n = ROOT.activeElement; return n && n.matches('textarea, input:not([type="checkbox"])') ? /** @type {HTMLElement} */ (n) : null; };
  window.addEventListener('keydown', (e) => {
    const key = e.key.toLowerCase(), at = typingIn();
    if (e.isComposing) return;
    if (key === 'escape') { if ($('menu')) $('menu').remove(); else if ($('sheet')) $('themes').click(); else if (at) at.blur(); else up().then((went) => { if (!went) tell('close'); }); }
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
