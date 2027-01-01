/* Import from Notion, at /notion (`rouh/notion_import.py`, `rouh/web/notion_import.py`).

   Drawn as the dream journal is, and for the same reason: in a frame with a document of its own, in a closed shadow
   root (`ROOT`), because Rouh's page has features that read what is on the screen, count presses or hand words to a
   model, and here are the titles of a life. This file, dreamcrypt.js and a style sheet are all that runs, and the
   document's policy lets it talk to its own addresses and the dream journal's lock, and nowhere else. The page around
   it hears only a few fixed words (`SAYS`).

   The lock is the dream journal's own: the same PIN, the same Face ID. Its opened key lives in this page's memory and
   goes when another screen takes its place, after a minute out of sight or three minutes with nobody touching it. An
   upload goes on meanwhile: the page around keeps the frame, out of sight, for as long as it says `busy`. */
(function () {
  'use strict';

  const L = window.RouhDreamLock;
  const API = '/api/notion-import/', LOCK = '/api/dream-journal/';
  const AWAY = 60 * 1000, IDLE = 3 * 60 * 1000, AT_ONCE = 3, PIN_LEAST = 4;
  const S = {
    state: null, uid: '', grp: '', asking: false, touched: Date.now(), hiddenAt: 0,
    /** Files on their way: uid -> {name, sent, parts, why}; and the ones that wait their turn. */
    up: new Map(), queue: [], working: false, bad: '',
    /** The lock's ways in (`dream_journal.state`), and once opened {key, pub, proof}. */
    lock: null, open: null
  };
  const GROUPS = {
    app: ['Becomes an app', 'You keep coming back to it', 'App'], joins: ['Joins what Rouh has', 'Contacts, tasks or goals', 'Joins Rouh'],
    page: ['Stays a page', 'You look it up now and then', 'Page'], archive: ['Archive', 'Kept, for when you look for something', 'Archive'],
    locked: ['Locked', 'Opens only with your PIN', 'Locked']
  };

  // Opened by itself, not on Rouh's page: go to its own address there.
  if (window.parent === window) { location.replace('/notion'); return; }

  const sheet = /** @type {HTMLLinkElement} */ (document.querySelector('link[rel="stylesheet"]'));
  const ROOT = document.getElementById('notion').attachShadow({ mode: 'closed' });

  //: Everything this page ever says to the page around it, whole.
  const SAYS = Object.freeze({
    ready: { type: 'rouh-notion', word: 'ready' }, signin: { type: 'rouh-notion', word: 'signin' }, journal: { type: 'rouh-notion', word: 'journal' },
    busy: { type: 'rouh-notion', word: 'busy' }, idle: { type: 'rouh-notion', word: 'idle' },
    find: { type: 'rouh-page-key', key: 'k', meta: true }
  });
  // In braces, for Safari: as the last thing a function gives back, the call would seem to come from the page around.
  /** @param {keyof typeof SAYS} which */
  const tell = (which) => { window.parent.postMessage(SAYS[which], location.origin); };

  /* ---- small things ---- */

  function h(tag, attrs) {
    const n = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (v == null || v === false) return;
      if (k === 'on') Object.entries(v).forEach(([e, f]) => n.addEventListener(e, f));
      else if (k === 'text') n.textContent = v;
      else if (k === 'share') n.style.setProperty('--share', v);   // a style attribute is not allowed by the page's policy
      else n.setAttribute(k, v === true ? '' : v);
    });
    for (let i = 2; i < arguments.length; i++) [].concat(arguments[i]).forEach((c) => { if (c != null && c !== false) n.append(c); });
    return n;
  }
  const button = (cls, words, run, more) => h('button', Object.assign({ type: 'button', class: cls, on: { click: run } }, more), words);
  const ICONS = {
    lock: 'M7 10.5V8a5 5 0 0 1 10 0v2.5M5.5 10.5h13v9.5h-13z', dots: 'M5.500 12h.01M12 12h.01M18.500 12h.01', down: 'M6 9.500 12 15.500l6-6',
    next: 'M9.500 5l6.500 7-6.500 7', 
    page: 'M6.500 3.500h8l3.500 3.500v13.500H6.500zM9.500 11h5.500M9.500 14.500h5.500', database: 'M4 5h16v14H4zM4 10h16M10 10v9',
    folder: 'M3.500 6.500h6l2 2.500h9v10h-17z', image: 'M4 5h16v14H4zM4 16l4.500-4.500 4 4 3-3L20 17M15 9h.01', file: 'M6.500 3.500h8l3.500 3.500v13.500H6.500zM14 3.500v4h4'
  };
  ICONS.row = ICONS.page; ICONS.table = ICONS.database;
  function icon(name, cls) {
    const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); s.setAttribute('class', 'ico ' + (cls || ''));
    p.setAttribute('d', ICONS[name]); s.append(p);
    return s;
  }
  /** Sheets falling into a box: the one picture of the empty page. */
  function sheets() {
    const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    s.setAttribute('viewBox', '0 0 380 270'); s.setAttribute('class', 'sheets'); s.setAttribute('aria-hidden', 'true');
    const put = (tag, at) => { const n = document.createElementNS('http://www.w3.org/2000/svg', tag); Object.entries(at).forEach(([k, v]) => n.setAttribute(k, v)); s.append(n); };
    [[70, 46, -14, '#2b7fb4'], [224, 30, 12, '#7fd0ff'], [146, 8, -3, '#e7ecf3'], [104, 92, 7, '#5ec2ff'], [196, 96, -8, '#256f9e']].forEach(([x, y, turn, fill]) => {
      const at = `rotate(${turn} ${x + 42} ${y + 55})`;
      put('rect', { x: x, y: y, width: 84, height: 110, rx: 10, fill: fill, transform: at });
      [24, 42, 60].forEach((d, i) => put('rect', { x: x + 16, y: y + d, width: i === 2 ? 30 : 52, height: 6, rx: 3, fill: '#04121c', opacity: .32, transform: at }));
    });
    put('path', { d: 'M40 158h300l-22 92a16 16 0 0 1-16 12H78a16 16 0 0 1-16-12z', fill: '#0a0c10' });
    put('path', { d: 'M172 212v-7a18 18 0 0 1 36 0v7M164 212h52v32h-52z', fill: 'none', stroke: '#5ec2ff', 'stroke-width': 6, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' });
    return s;
  }
  const many = (n, one, more) => Number(n).toLocaleString('en-GB') + ' ' + (n === 1 ? one : more || one + 's');
  const day = (at) => new Date(at * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });
  const big = (b) => b >= 1e9 ? (b / 1e9).toFixed(1) + ' GB' : b >= 1e6 ? Math.round(b / 1e6) + ' MB' : Math.max(1, Math.round(b / 1e3)) + ' KB';

  const M = h('main', { id: 'main' }), TOAST = h('div', { class: 'toast', role: 'status', hidden: true });
  const P = h('div', { class: 'page' }, M, TOAST);
  ROOT.append(P);
  let toastGone = 0;
  function toast(words, undo) {
    TOAST.replaceChildren(h('span', { text: words }), undo ? button('', 'Undo', () => { TOAST.hidden = true; undo(); }) : '');
    TOAST.hidden = false;
    clearTimeout(toastGone);
    toastGone = setTimeout(() => { TOAST.hidden = true; }, undo ? 9000 : 5000);
  }

  /* ---- Rouh's side ---- */

  class Offline extends Error {}
  function csrf() {
    const got = /(?:^|;\s*)rouh_csrftoken=([^;]+)/.exec(document.cookie || '');
    return got ? decodeURIComponent(got[1]) : '';
  }
  async function ask(path, body, raw) {
    const init = { credentials: 'same-origin', cache: 'no-store', headers: {} };
    if (S.open) init.headers['X-Dream-Proof'] = S.open.proof;
    if (body) {
      init.method = 'POST';
      init.headers['Content-Type'] = raw ? 'application/octet-stream' : 'application/json';
      init.headers['X-CSRFToken'] = csrf();
      init.body = raw ? body : JSON.stringify(body);
    }
    let r;
    try { r = await fetch(path, init); } catch (e) { throw new Offline('No connection to Rouh. Try again in a moment.'); }
    if (r.status >= 502 && r.status <= 504) throw new Offline('Rouh is not answering. Try again in a moment.');
    if (r.status === 401) tell('signin');
    const j = await r.json().catch(() => null);
    if (!r.ok || !j) { const err = new Error((j && j.error) || 'Rouh could not do that. Try again in a moment.'); err.status = r.status; throw err; }
    return j;
  }
  const say = (path, body) => ask(API + path, body);
  const get = (path, q) => ask(API + path + '?' + new URLSearchParams(q));
  /** One thing at a time on one button, with what went wrong said in `line`. */
  async function work(btn, words, line, run) {
    if (btn.disabled) return;
    const was = [...btn.childNodes];
    btn.disabled = true; btn.replaceChildren(words);
    if (line) line.textContent = '';
    try { await run(); } catch (e) {
      if (e.name !== 'NotAllowedError') { if (line) line.textContent = e.message; else toast(e.message); }
    } finally { btn.disabled = false; btn.replaceChildren(...was); }
  }
  const errorLine = () => h('p', { class: 'wrong', role: 'alert' });

  const current = () => (S.state.imports.find((i) => i.uid === S.uid) || S.state.imports[0]);
  let looking = 0;
  /** Read what there is, and again soon while something is on its way. */
  async function read() {
    clearTimeout(looking);
    const was = S.state && S.state.imports.map((i) => i.uid + i.state).join();
    let now = null;
    try {
      now = await say('state');
      // All there and there is a lock now, whichever of the two came last, here or on another screen: it goes on.
      const held = now.lock ? now.imports.filter((i) => i.state === 'waiting') : [];
      for (const i of held) await say('finish', { uid: i.uid });
      if (held.length) now = await say('state');
    } catch (e) { if (!S.state) throw e; }
    if (now) {
      S.state = now;
      if (was == null || was !== now.imports.map((i) => i.uid + i.state).join()) draw();
      else if (S.showing && current() && (current().state === 'opening' || current().state === 'fetching')) S.showing();
    }
    if (S.state.imports.some((i) => i.state === 'opening' || i.state === 'fetching')) looking = setTimeout(read, 1000);
  }

  /* ---- sending a file, in pieces, for as long as it takes ---- */

  async function take(files) {
    S.bad = '';
    const zips = [...files].filter((f) => /\.zip$/i.test(f.name));
    if (!zips.length) { S.bad = 'That is not a zip file. Notion gives its export as one zip: choose that, without opening it first.'; S.asking = S.asking || !S.state.imports.length; draw(); return; }
    S.queue.push(...zips);
    S.asking = false;
    if (S.working) { draw(); return; }
    S.working = true;
    tell('busy');
    try { while (S.queue.length) await send(S.queue.shift()); } finally { S.working = false; tell('idle'); }
  }
  async function send(file) {
    let b;
    try { b = await again(() => say('begin', { name: file.name, size: file.size })); } catch (e) { S.bad = file.name + ': ' + e.message; draw(); return; }
    const parts = Math.ceil(file.size / b.part), have = new Set(b.have), left = [];
    for (let n = 0; n < parts; n++) if (!have.has(n)) left.push(n);
    const u = { name: file.name, sent: parts - left.length, parts: parts, why: '' };
    S.up.set(b.uid, u); S.uid = b.uid; S.grp = '';
    await read(); draw();
    const one = async () => {
      while (left.length) {
        const n = left.shift();
        const body = await file.slice(n * b.part, (n + 1) * b.part).arrayBuffer().catch(() => { throw new Error('This file cannot be read any more. Was it moved or renamed? Choose it again, and it goes on from here.'); });
        await again(() => ask(API + 'part?' + new URLSearchParams({ uid: b.uid, n: String(n) }), body, true), u);
        u.sent++;
        if (S.showing) S.showing();
      }
    };
    try {
      if (left[0] === 0) { const rest = left.splice(1); await one(); left.push(...rest); }   // whether it is a zip at all shows in the first piece
      await Promise.all(Array.from({ length: AT_ONCE }, one));
      await again(() => say('finish', { uid: b.uid }), u);
    } catch (e) { left.length = 0; S.bad = e.status === 404 ? '' : e.message; }
    S.up.delete(b.uid);
    await read().catch(() => {});
    draw();
  }
  /** Until Rouh answers: a connection that is gone for a while, or a restart, only makes it wait. */
  async function again(run, u) {
    for (let wait = 1000; ; wait = Math.min(wait * 2, 15000)) {
      try { const got = await run(); if (u && u.why) { u.why = ''; if (S.showing) S.showing(); } return got; } catch (e) {
        if (!(e instanceof Offline)) throw e;
        if (u) { u.why = 'No connection to Rouh. It goes on by itself when there is one.'; if (S.showing) S.showing(); }
        await new Promise((ok) => setTimeout(ok, wait));
      }
    }
  }
  window.addEventListener('beforeunload', (e) => { if (S.working) e.preventDefault(); });

  /* ---- the lock ---- */

  const ways = (kind) => ((S.lock && S.lock.ways) || []).filter((w) => w.kind === kind);
  const byMac = (w) => (w.transports || []).indexOf(L.MAC) >= 0;
  let mac = null;
  async function lockRead() { S.lock = await ask(LOCK + 'state'); mac = await L.macState(); return S.lock; }
  const passkeysHere = () => ways('passkey').filter((w) => w.host === location.hostname && (mac ? byMac(w) && mac.ids.indexOf(w.credential) >= 0 : !byMac(w) && !!window.PublicKeyCredential));
  async function opened(raw) { S.open = await L.open(raw, S.lock.public_key); raw.fill(0); S.touched = Date.now(); }
  async function byPasskey() {
    const here = passkeysHere(), got = await (mac ? L.askMac(here) : L.askPasskey(here)), w = here.find((x) => x.credential === got.credential);
    const raw = w && await L.unwrap('passkey', got.secret, w.envelope, S.lock.public_key);
    if (!raw) throw new Error('That passkey does not open this lock.');
    await opened(raw);
  }
  async function byPin(words) {
    await lockRead();   // a PIN changed on another device would make the right one a wrong try
    const w = ways('passphrase')[0];
    if (!w || w.elsewhere) throw new Error('The PIN was set on another machine. Open the dream journal once and set it again.');
    let raw;
    if (!w.held) raw = await L.unwrap('passphrase', words, w.envelope, S.lock.public_key);
    else { const k = await L.held(words, w); raw = await L.unwrapHeld(k.key, (await ask(LOCK + 'pin', { check: k.check })).envelope, S.lock.public_key); }
    if (!raw) throw new Error('That is not the passphrase.');
    await opened(raw);
  }
  /** The first lock, made as the dream journal makes it: a PIN, and the way back in through the account. */
  async function makeLock(pin) {
    const b = await L.born(), proof = await L.proofOf(b.raw), secret = L.random(32);
    await ask(LOCK + 'start', { public_key: b.pub, proof_hash: await L.proofHash(proof), ways: [await L.wrapHeld(pin, b.raw, b.pub),
      { kind: 'account', envelope: await L.wrap('account', secret, b.raw, b.pub), secret: L.b64(secret) }] });
    b.raw.fill(0);
    S.pin = null;
    await read(); draw();
  }
  function shut() {
    if (!S.open) return;
    S.open = null;
    if (S.grp === 'locked') draw();
  }
  setInterval(() => { if (S.open && (Date.now() - S.touched > IDLE || (document.hidden && Date.now() - S.hiddenAt > AWAY))) { shut(); toast('Locked again.'); } }, 5000);
  ['pointerdown', 'keydown', 'wheel', 'touchmove'].forEach((ev) => window.addEventListener(ev, () => { S.touched = Date.now(); }, { passive: true, capture: true }));
  document.addEventListener('visibilitychange', () => { P.classList.toggle('covered', document.hidden); if (document.hidden) S.hiddenAt = Date.now(); else if (S.open && Date.now() - S.hiddenAt > AWAY) shut(); });
  window.addEventListener('message', (e) => { if (e.source === window.parent && e.origin === location.origin && e.data && e.data.type === 'rouh-notion-lock') shut(); });
  window.addEventListener('keydown', (e) => { if ((e.metaKey || e.ctrlKey) && e.key === 'k') { e.preventDefault(); tell('find'); } });

  const un64 = (t) => L.unb64(t);
  async function openSealed(key, about, kept) {
    const raw = un64(kept), k = await crypto.subtle.importKey('raw', un64(key), 'AES-GCM', false, ['decrypt']);
    return new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: raw.slice(0, 12), additionalData: new TextEncoder().encode(about) }, k, raw.slice(12)));
  }
  const keyOf = async (uid, n, sealed) => (await L.unsealText(S.open, 'notion ' + uid + ' ' + n, sealed)).trim();

  /* ---- the page, by where the upload has got to ---- */

  function draw() {
    S.showing = null;
    if (!S.state) return;
    const imp = S.state.imports.length ? current() : null;
    if (imp) S.uid = imp.uid;
    const view = S.asking || !imp ? empty() : S.deleting === imp.uid ? deleting(imp) : imp.state === 'ready' ? here(imp) : imp.state === 'failed' ? failed(imp) : going(imp);
    const typing = /** @type {HTMLElement | null} */ (ROOT.activeElement);
    M.replaceChildren(...[].concat(view).filter(Boolean));
    if (S.pin && typing && S.pin.contains(typing) && M.contains(typing)) typing.focus();   // the upload got on while the PIN was typed
  }

  function picker(words) {
    const box = h('input', { type: 'file', id: 'file', accept: '.zip,application/zip', multiple: true, 'aria-label': 'The zip file from Notion', on: { change: () => { if (box.files.length) take(box.files); } } });
    return [box, button('main', words, () => box.click(), { tabindex: '-1' })];
  }
  const fold = (name, body) => h('details', null, h('summary', null, name, icon('down', 'fold')), h('div', null, body));
  const limits = () => h('ul', null, [
    'While Rouh goes through the file, its server reads all of it once, and sorts it by titles alone. No AI model sees any of it.',
    'Locked pages are then sealed: their titles, text and pictures, and the original zip with them. Only your PIN, or your face or fingerprint if you use it in the dream journal, opens them. It is the same lock.',
    'The other pages are encrypted on the server’s disk, but not locked: anybody at a screen where you are signed in can see their titles here.',
    'An open page can still mention a locked one, for example in a link.',
    'Somebody who took over the whole server could read the open pages, and work out a short PIN. More digits are safer.',
    'None of it is in Rouh’s backups. Keep the zip on your computer.'].map((t) => h('li', { text: t })));

  function empty() {
    const more = S.state.imports.length > 0;
    const drop = h('div', { class: 'drop' }, h('div', null, picker('Choose the zip file'), h('p', null, h('span', { class: 'mouse', text: 'or drop it here. ' }), 'Up to 60 GB.'), S.bad && h('p', { class: 'wrong', role: 'alert', text: S.bad })), sheets());
    const url = h('input', { type: 'text', id: 'link', class: 'field', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', inputmode: 'url' }), line = errorLine(), fetch_ = h('button', { class: 'second', type: 'submit' }, 'Fetch it');
    const byLink = h('form', { class: 'by-link', on: { submit: (e) => {
      e.preventDefault();
      if (!url.value.trim()) { line.textContent = 'Paste the link first.'; return; }
      work(fetch_, 'Starting', line, async () => {
        S.uid = (await say('link', { url: url.value })).uid; url.value = '';
        S.bad = ''; S.grp = ''; S.asking = false;
        await read(); draw();
      });
    } } }, h('label', { for: 'link', text: 'Or paste the download link from Notion’s email' }), h('div', null, url, fetch_), h('p', { class: 'small', text: 'Now Notion gives the file only to a browser signed in to Notion, so the zip is the surer way.' }), line);
    return [h('h1', { tabindex: '-1', text: more ? 'Add another export' : 'Bring your Notion here' }),
      h('p', { class: 'lede', text: more ? 'For a second workspace. Each export is kept and sorted on its own.' : 'Upload the export, see that all of it came, and correct how Rouh sorted it. Nothing goes anywhere else yet.' }),
      drop, byLink,
      !S.bad && h('div', { class: 'keeps' }, h('p', null, h('b', { text: 'Only in your account' }), 'Not in a chat, in Rouh’s memory or in its search.'),
        h('p', null, h('b', { text: 'Therapy is locked from the start' }), 'So are health, relationships, diaries and passwords, going by their titles.')),
      fold('How to get the file from Notion', h('ol', null, ['On a computer, open Notion, then Settings, then General.', 'Press Export all workspace content.', 'Choose Markdown & CSV, and turn on Include private pages. Notion shows that only when nobody else is active in the workspace.', 'Notion emails you a link. Open it in a browser signed in to Notion, and do not unpack the zip.'].map((t) => h('li', { text: t })))),
      fold('What the lock does, and what it does not', limits()),
      more && h('div', { class: 'acts' }, button('second', 'Back', () => { S.asking = false; S.bad = ''; draw(); }))];
  }
  ['dragover', 'dragleave', 'drop'].forEach((ev) => P.addEventListener(ev, (e) => {
    e.preventDefault();
    const box = ROOT.querySelector('.drop');
    if (box) box.classList.toggle('over', ev === 'dragover');
    if (ev === 'drop' && box && e.dataTransfer.files.length) take(e.dataTransfer.files);
  }));

  function which() {
    if (S.state.imports.length < 2) return null;
    return h('div', { class: 'which', role: 'group', 'aria-label': 'Your uploads' }, S.state.imports.map((i) => button('', i.state === 'ready' ? many(i.pages, 'page') + ', ' + day(i.made_at) : i.name, () => { S.uid = i.uid; S.grp = ''; draw(); }, { 'aria-pressed': String(i.uid === S.uid) })));
  }
  function dots(imp) {
    const menu = h('div', { class: 'menu', hidden: true }, button('', 'Add another export', () => { S.asking = true; draw(); }),
      button('danger', 'Delete this upload', () => { S.deleting = imp.uid; draw(); }));
    const b = button('dots', icon('dots'), () => { menu.hidden = !menu.hidden; b.setAttribute('aria-expanded', String(!menu.hidden)); }, { 'aria-label': 'More', 'aria-expanded': 'false' });
    return h('div', { class: 'more' }, b, menu);
  }
  window.addEventListener('pointerdown', (e) => { const m = ROOT.querySelector('.menu:not([hidden])'); if (m && !e.composedPath().some((n) => n === m.parentNode) && !(ROOT.activeElement && m.contains(ROOT.activeElement))) m.hidden = true; });
  window.addEventListener('keydown', (e) => { const m = ROOT.querySelector('.menu:not([hidden])'); if (e.key === 'Escape' && m) m.hidden = true; });

  const head = (imp, title, words) => [which(), h('div', { class: 'top' }, h('div', null, h('h1', { tabindex: '-1', text: title }), words && h('p', { class: 'lede', text: words })), dots(imp))];

  function going(imp) {
    const fill = h('div', { class: 'fill' }), num = h('div', { class: 'big' }), line = h('p', { role: 'status' });
    const opening = imp.state === 'opening', waiting = imp.state === 'waiting', up = S.up.get(imp.uid), left = imp.state === 'uploading' && !up, fetching = imp.state === 'fetching';
    S.showing = () => {
      const now = current(), u = S.up.get(now.uid);
      const part = now.state === 'opening' ? (now.total ? now.done / now.total : 0) : now.state === 'waiting' ? 1 : u ? u.sent / u.parts : now.parts ? now.have / now.parts : 0;
      const pc = Math.floor(part * 100) + '%';
      fill.style.width = pc; num.textContent = pc;
      line.textContent = now.state === 'opening' ? (now.total ? now.done.toLocaleString('en-GB') + ' of ' + many(now.total, 'file') : 'Looking inside the zip')
        : now.state === 'waiting' ? big(now.size) + ', all uploaded' : u && u.why ? u.why : now.size ? 'of ' + big(now.size) : 'Asking Notion for the file';
    };
    S.showing();
    const title = fetching ? 'Fetching it from Notion' : opening ? 'Going through it' : waiting ? 'One thing left: a PIN' : left ? 'This upload stopped half way' : 'Uploading your Notion';
    const words = fetching ? 'You can close this page, it goes on by itself.' : opening ? 'This takes a few minutes for a large export. You can leave, it goes on by itself.' : waiting ? 'Rouh goes through the file once your private pages have a lock to go behind.'
      : left ? 'Choose the same file again, ' + imp.name + ', and it goes on from here.' : up && up.why ? '' : 'You can use the rest of Rouh meanwhile. Keep this tab open and the computer awake.';
    return [...head(imp, title, words), S.bad && h('p', { class: 'wrong', role: 'alert', text: S.bad }),
      h('div', { class: 'way' }, h('div', { class: 'going' }, fill, num, line, left && h('div', { class: 'drop-in' }, h('div', { class: 'acts' }, picker('Choose the file')))), !S.state.lock && !left && (S.pin = S.pin || pinForm()))];
  }
  function pinForm() {
    const line = errorLine(), field = (id) => h('input', { type: 'password', id: id, class: 'field', autocomplete: 'new-password', inputmode: 'numeric' }), one = field('pin1'), two = field('pin2');
    const go = h('button', { class: 'main', type: 'submit' }, 'Set the PIN');
    return h('div', { class: 'pin' }, h('h2', { text: 'Choose a PIN' }),
      h('p', { class: 'small', text: 'It locks your private pages. 4 digits or more, and longer is safer. It is also the PIN of your dream journal, where you can change it and add your face or fingerprint.' }),
      h('form', { on: { submit: (e) => {
        e.preventDefault();
        const n = one.value.normalize('NFKC').trim().length;
        if (n < PIN_LEAST) { line.textContent = 'At least 4 digits. This has ' + n + '.'; return; }
        if (one.value !== two.value) { line.textContent = 'The two are not the same.'; return; }
        work(go, 'Setting it', line, () => makeLock(one.value).then(() => toast('The PIN is set.')));
      } } }, h('input', { type: 'text', name: 'username', autocomplete: 'username', value: 'Dream journal', class: 'offscreen', tabindex: '-1', 'aria-hidden': 'true', readonly: true }),
        h('label', { for: 'pin1', text: 'PIN' }), one, h('label', { for: 'pin2', text: 'Type it again' }), two, line, go));
  }
  function failed(imp) {
    return [which(), h('h1', { tabindex: '-1', text: imp.parts ? 'This file could not be used' : 'Notion did not give Rouh the file' }), h('p', { class: 'lede', text: imp.error }),
      h('div', { class: 'acts' }, button('main', imp.parts ? 'Delete it and choose another' : 'Upload the file', (e) => work(e.currentTarget, 'Deleting', null, () => gone(imp)))) ];
  }
  async function gone(imp) { await say('delete', { uid: imp.uid }); S.deleting = ''; S.uid = ''; S.grp = ''; await read(); draw(); }
  function deleting(imp) {
    const line = errorLine(), go = button('main ends', 'Delete it all', () => work(go, 'Deleting', line, () => gone(imp).then(() => toast('The upload is deleted.'))));
    return [h('h1', { tabindex: '-1', text: 'Delete this upload?' }), h('p', { class: 'lede', text: imp.name + ', every page and file out of it, the locked ones too, and your sorting. It cannot be brought back. Your Notion and the file on your computer stay as they are.' }), line,
      h('div', { class: 'acts' }, go, button('second', 'Keep it', () => { S.deleting = ''; draw(); }))];
  }

  /* ---- here: the band, the check, the list ---- */

  function here(imp) {
    const c = imp.counts, look = c.faults + c.parts_gone;
    const band = h('div', { class: 'band' }), list = h('section', { class: 'list', 'aria-live': 'off' });
    const bands = () => {
      const now = current(), all = Object.assign({}, now.groups, { locked: now.locked });
      band.classList.toggle('picked', !!S.grp);
      band.replaceChildren(...Object.keys(GROUPS).map((g) => button('g-' + g, [g === 'locked' ? icon('lock') : '', h('b', { text: all[g].toLocaleString('en-GB') }), h('span', { text: GROUPS[g][0] })],
        () => {
          S.grp = S.grp === g ? '' : g; bands(); show();
          if (S.grp && list.getBoundingClientRect().top > innerHeight * .7) band.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });   // on a phone the list begins under the screen
        }, { 'aria-pressed': String(S.grp === g), share: Math.max(all[g], .001), 'aria-label': GROUPS[g][0] + ', ' + many(all[g], 'page') })));
    };
    const show = () => listed(imp, list, (sums) => { Object.assign(current(), sums); bands(); }, () => { bands(); show(); });
    bands(); show();
    return [...head(imp, look ? many(imp.pages, 'page') + ' arrived, and ' + (look === 1 ? '1 thing needs' : look.toLocaleString('en-GB') + ' things need') + ' a look' : many(imp.pages, 'page') + ' arrived, and nothing is missing',
      'Rouh sorted them by their titles, as a first guess. Press a group to see what is in it, and move what is wrong.'),
    imp.lock_gone && h('p', { class: 'wrong lede', text: 'The lock these pages were put behind was erased in the dream journal, so the locked ones cannot be opened any more. Delete this upload and upload the file again.' }),
    band, check(imp, look), list, h('div', { class: 'foot' }, fold('What the lock does, and what it does not', limits()))];
  }

  const WRONG = { damaged: 'Damaged in the zip, so it could not be read.', password: 'Behind a password, so it could not be read.', unknown: 'Packed in a way Rouh cannot open.',
    part: 'A whole part of the export that could not be opened. Export again from Notion.', words: 'Its text is not readable.', empty: 'Empty in the export. Compare it with Notion.' };
  const wrongOf = (p) => p.problem === 'missing' ? 'Points at ' + (p.said.length === 1 ? 'a file that is' : 'files that are') + ' not in the export: ' + p.said.join(', ') : WRONG[p.problem];
  function check(imp, look) {
    const c = imp.counts, same = c.twice ? ' ' + many(c.twice, 'file') + ' came twice and ' + (c.twice === 1 ? 'is' : 'are') + ' kept once.' : '';
    const whole = 'All ' + many(c.files, 'file') + ' in the zip came whole.' + same;
    if (!look) return h('div', { class: 'check' }, h('p', null, whole));
    const rows = h('ul'), body = h('div', null, rows), d = h('details', null, h('summary', null, look === 1 ? 'See the 1 thing' : 'See the ' + many(look, 'thing'), icon('down', 'fold')), body);
    const fill = async (after) => {
      const got = await get('problems', { uid: imp.uid, after: after });
      if (after < 0) {
        if (c.parts_gone) rows.append(h('li', null, h('b', { text: many(c.parts_gone, 'part') + ' of the export ' }), (c.parts_gone === 1 ? 'is' : 'are') + ' not in this zip. Export again from Notion.'));
        if (got.locked) rows.append(h('li', null, h('b', { text: many(got.locked, 'locked page') + ' ' }), 'among them. Open the lock to see which.'));
      }
      got.items.forEach((p) => rows.append(h('li', null, h('b', { text: p.title }), h('br'), wrongOf(p))));
      if (got.next != null) { const b = button('again', 'Show more', () => work(b, 'Reading', null, () => fill(got.next).then(() => b.remove()))); body.append(b); }
    };
    d.addEventListener('toggle', () => { if (d.open && !d.dataset.read) { d.dataset.read = '1'; fill(-1).then(() => body.append(h('p', { class: 'small', text: 'Every other file in the zip came whole, ' + Math.max(0, c.files - c.faults).toLocaleString('en-GB') + ' of them.' + same }))).catch((e) => { delete d.dataset.read; rows.replaceChildren(h('li', { class: 'wrong', text: e.message })); }); } });
    return h('div', { class: 'check' }, d);
  }

  const INTRO = { joins: 'These could go into your contacts, tasks and goals. Nothing has been added to them yet.' };
  function listed(imp, list, sums, redraw) {
    const g = S.grp, rows = h('ul', { class: 'rows' });
    const count = h('span', { class: 'small' });
    const all = g && button('link', 'Show all groups', () => { S.grp = ''; redraw(); });
    list.replaceChildren(h('div', { class: 'list-head' }, h('h2', { text: g ? GROUPS[g][0] : 'Everything, as it was in Notion' }), all, count, INTRO[g] && h('p', { text: INTRO[g] })));
    if (g === 'locked' && !S.open && imp.locked + imp.locked_files) { list.append(unlock(redraw)); return; }
    list.append(rows);
    const ctx = { count: count, imp: imp, sums: sums, redraw: redraw };
    fill(ctx, rows, g === 'locked' ? { locked: true, under: '' } : { grp: g, under: '' }, 0).catch((e) => rows.replaceChildren(h('li', { class: 'none wrong', text: e.message })));
  }

  /** A page of rows into `ul`: what is inside one, the first of a group, or the locked ones, opened here. */
  async function fill(ctx, ul, q, deep, after) {
    const uid = ctx.imp.uid, ask_ = { uid: uid, under: q.under, after: after == null ? '' : after };
    let got;
    if (q.locked) {
      got = await get('locked', ask_);
      got.items = await Promise.all(got.items.map(async (r) => {
        const about = JSON.parse(await openSealed(await keyOf(uid, r.n, r.key), uid + ':' + r.n, r.about));
        return Object.assign(r, { title: about.t, why: about.w, said: about.d || [], grp: 'locked' });
      }));
    } else got = await get('items', Object.assign(ask_, { grp: q.grp || '' }));
    if (!got.items.length && after == null) ul.append(h('li', { class: 'none', text: q.locked ? 'Nothing is locked. To lock a page, press its group and choose Locked.' : 'Nothing is in this group.' }));
    got.items.forEach((r) => { if (r.kind === 'table') r.title += ', the whole table'; ul.append(row(ctx, r, q, deep)); });
    if (q.grp && ctx.count) { const sum = current().groups[q.grp]; ctx.count.textContent = sum > got.total && after == null ? many(got.total, 'place') + ', ' + many(sum, 'page') + ' in all' : ctx.count.textContent; }
    if (got.next != null) { const li = h('li'), b = button('again', 'Show more', () => work(b, 'Reading', null, () => fill(ctx, ul, q, deep, got.next).then(() => li.remove()))); li.append(b); ul.append(li); }
  }

  function row(ctx, r, q, deep) {
    const inside = h('ul', { hidden: true }), li = h('li'), choose = h('div', { class: 'choose', hidden: true });
    const counts = [r.pages && many(r.pages, 'page'), r.files && many(r.files, 'file')].filter(Boolean).join(' and ');
    const about = [r.where && 'In ' + r.where, counts && counts + ' inside'].filter(Boolean).join(', ');
    const words = h('span', null, h('b', { text: r.title }), about && h('i', { text: about }));
    const kind = r.kind === 'page' || r.kind === 'row' ? '' : icon(r.kind, 'kind');   // nearly everything is a page
    const name = r.opens ? button('name', [icon('next', 'turn'), kind, words], async () => {
      const open = inside.hidden;
      if (open && !inside.childNodes.length) {
        try { await fill(ctx, inside, q.locked ? { locked: true, under: r.n } : { under: r.n, of: r.grp }, deep + 1); } catch (e) { inside.replaceChildren(); toast(e.message); return; }
      }
      inside.hidden = !open;
      name.setAttribute('aria-expanded', String(open));
    }, { 'aria-expanded': 'false' }) : h('div', { class: 'name' }, icon('next', 'turn none'), kind, words);
    const put = button('put', q.grp || q.locked || r.grp === q.of ? 'Move' : [GROUPS[r.grp][2], icon('down')], () => {
      const open = choose.hidden;
      ROOT.querySelectorAll('.choose').forEach((c) => { c.hidden = true; });
      if (open) choose.replaceChildren(...choices(ctx, r, (g) => {
        // It leaves this list, or stays with its new group; nothing else on the page moves.
        if (q.grp || q.locked || g === 'locked') { const ul = li.parentElement; li.remove(); if (!ul.childNodes.length) ctx.redraw(); } else li.replaceWith(row(ctx, Object.assign({}, r, { grp: g }), q, deep));
      }));
      choose.hidden = !open;
    }, { 'aria-label': r.title + ': ' + GROUPS[r.grp][0] + '. Change' });
    li.append(h('div', { class: 'row' }, name, put), choose, inside);
    return li;
  }
  function choices(ctx, r, done_) {
    const line = errorLine(), uid = ctx.imp.uid, from = r.grp === 'locked', hint = r.opens ? ', with all inside it' : '';
    return Object.keys(GROUPS).map((g) => {
      const b = button('', [h('b', null, GROUPS[g][0]), h('span', { text: GROUPS[g][1] })], () => {
        if (g === r.grp) { b.parentElement.hidden = true; return; }
        work(b, from ? 'Opening it' : g === 'locked' ? 'Locking' : 'Moving', line, async () => {
          if (from) await outOfLock(ctx, r, g);
          else if (g === 'locked') { ctx.sums((await say('lock', { uid: uid, n: r.n })).sums); toast('Locked' + hint + '.'); }
          else {
            const done = await say('move', { uid: uid, n: r.n, grp: g });
            ctx.sums(done.sums);
            toast('Moved to ' + GROUPS[g][0] + hint + '.', done.undo && (() => say('undo', { uid: uid, runs: done.undo }).then((u) => { ctx.sums(u.sums); ctx.redraw(); }).catch((e) => toast(e.message))));
          }
          done_(g);
        });
      }, { 'aria-pressed': String(g === r.grp) });
      return b;
    }).concat(line, r.why ? h('p', { class: 'small', text: /^the /.test(r.why) ? 'It is ' + r.why + '.' : 'Its title suggests ' + r.why + '.' }) : []);
  }
  async function outOfLock(ctx, r, g) {
    const uid = ctx.imp.uid;
    for (let after = null; ;) {
      const got = await get('keys', { uid: uid, n: r.n, after: after == null ? '' : after }), keys = {};
      for (const [n, sealed] of got.keys) keys[n] = await keyOf(uid, n, sealed);
      ctx.sums((await say('free', { uid: uid, grp: g, keys: keys })).sums);
      if (got.next == null) break;
      after = got.next;
    }
    toast('Out of the lock, and in ' + GROUPS[g][0] + '.');
  }

  function unlock(redraw) {
    const line = errorLine(), box = h('div', { class: 'unlock' }), name = () => { const w = ways('passphrase')[0]; return w && !w.pin && !w.elsewhere ? 'passphrase' : 'PIN'; };
    const field = h('input', { type: 'password', id: 'pin', class: 'field', autocomplete: 'current-password', inputmode: 'numeric' });
    const go = h('button', { class: 'main', type: 'submit' }, 'Open');
    const links = h('div', { class: 'links' }), label = h('label', { for: 'pin', text: 'The PIN of your dream journal' });
    box.append(h('form', { on: { submit: (e) => {
      e.preventDefault();
      if (!field.value.trim()) { line.textContent = 'Type the ' + name() + ' first.'; return; }
      work(go, 'Opening', line, () => byPin(field.value).catch((x) => { field.select(); throw x; }).then(redraw));
    } } }, h('input', { type: 'text', name: 'username', autocomplete: 'username', value: 'Dream journal', class: 'offscreen', tabindex: '-1', 'aria-hidden': 'true', readonly: true }), label, field, line, go), links);
    lockRead().then(() => {
      if (name() !== 'PIN') { field.inputMode = 'text'; label.textContent = 'The passphrase of your dream journal'; }
      if (passkeysHere().length) { const b = button('link', mac ? 'Use Touch ID' : 'Use your face or fingerprint', () => work(b, 'Asking', line, () => byPasskey().then(redraw))); links.append(b); }
      links.append(button('link', 'Forgot it?', () => tell('journal')));
    }).catch((e) => { line.textContent = e.message; });
    return box;
  }

  /* ---- begin ---- */

  // The sheet once more inside the root, where the one in the head does not reach. Nothing is drawn without it.
  ROOT.prepend(h('link', { rel: 'stylesheet', nonce: sheet.nonce, href: sheet.href, on: { load: () => tell('ready') } }));
  read().catch((e) => {
    M.replaceChildren(h('h1', { text: 'Rouh did not answer' }), h('p', { class: 'lede', text: e.message }), h('div', { class: 'acts' }, button('main', 'Try again', () => location.reload())));
  });
})();
