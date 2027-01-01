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
    state: null, uid: '', asking: false, touched: Date.now(), hiddenAt: 0,
    /** Files on their way: uid -> {name, sent, parts, why}; and the ones that wait their turn. */
    up: new Map(), queue: [], working: false, bad: '',
    /** The lock's ways in (`dream_journal.state`), and once opened {key, pub, proof}. */
    lock: null, open: null,
    /** The plan (`notion_plan.plan`); the group in hand, the tab and the page opened in it, the ticked pages, and the look over. */
    plan: null, group: '', tab: 'what', page: null, ticked: new Map(), what: '', over: null, wide: true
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
    toastGone = setTimeout(() => { TOAST.hidden = true; }, undo ? 9000 : 2600);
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
  /** Into a node, without the gaps: append() writes a null out as the word. */
  const put = (into, ...all) => { into.append(...all.filter((c) => c != null && c !== false && c !== '')); return into; };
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
    S.up.set(b.uid, u); S.uid = b.uid;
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
    if (S.group === 'locked') { S.page = null; draw(); }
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
    'Locked pages are then encrypted: their titles, text and pictures, and the original zip with them. Only your PIN, or your face or fingerprint if you use it in the dream journal, opens them. It is the same lock.',
    'The other pages are encrypted on the server’s disk, but not locked: anybody at a screen where you are signed in can see their titles here.',
    'An open page can still mention a locked one, for example in a link.',
    'Somebody who took over the whole server could read the open pages, and work out a short PIN. More digits are safer.',
    'None of it is in Rouh’s backups, but for what you put into Rouh. Keep the zip on your computer.'].map((t) => h('li', { text: t })));

  function empty() {
    const more = S.state.imports.length > 0;
    const drop = h('div', { class: 'drop' }, h('div', null, picker('Choose the zip file'), h('p', null, h('span', { class: 'mouse', text: 'or drop it here. ' }), 'Up to 60 GB.'), S.bad && h('p', { class: 'wrong', role: 'alert', text: S.bad })), sheets());
    const url = h('input', { type: 'text', id: 'link', class: 'field', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', inputmode: 'url' }), line = errorLine(), fetch_ = h('button', { class: 'second', type: 'submit' }, 'Fetch it');
    const byLink = h('form', { class: 'by-link', on: { submit: (e) => {
      e.preventDefault();
      if (!url.value.trim()) { line.textContent = 'Paste the link first.'; return; }
      work(fetch_, 'Starting', line, async () => {
        S.uid = (await say('link', { url: url.value })).uid; url.value = '';
        S.bad = ''; S.asking = false;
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
    return h('div', { class: 'which', role: 'group', 'aria-label': 'Your uploads' }, S.state.imports.map((i) => button('', i.state === 'ready' ? many(i.pages, 'page') + ', ' + day(i.made_at) : i.name, () => { S.uid = i.uid; fresh(); draw(); }, { 'aria-pressed': String(i.uid === S.uid) })));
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
  async function gone(imp) { await say('delete', { uid: imp.uid }); S.deleting = ''; S.uid = ''; await read(); draw(); }
  function deleting(imp) {
    const line = errorLine(), go = button('main ends', 'Delete it all', () => work(go, 'Deleting', line, () => gone(imp).then(() => toast('The upload is deleted.'))));
    return [h('h1', { tabindex: '-1', text: 'Delete this upload?' }), h('p', { class: 'lede', text: imp.name + ', every page and file out of it, the locked ones too, and your choices. It cannot be brought back. What you have put into Rouh stays there, without its Undo here. Your Notion and the file on your computer stay as they are.' }), line,
      h('div', { class: 'acts' }, go, button('second', 'Keep it', () => { S.deleting = ''; draw(); }))];
  }

  /* ---- here: the plan ---- */

  const ROUH = ['app', 'copy', 'task', 'people', 'memory'], HERE = ['keep', 'out'];
  const fresh = () => { S.plan = null; S.group = ''; S.page = null; S.over = null; S.ticked.clear(); };
  const pagesOf = (n) => n === 1 ? 'the page' : 'all ' + many(n, 'page');
  const c0 = (c) => c.name + ' from Notion';
  /** What can happen to some pages: its name, in a line, what it makes, where that ends up, what undoes it, which AI reads them.
      `c` is {pages, name}. Everything said here is what `notion_doing.py` does. */
  const WAYS = {
    app: { icon: 'app', name: 'Turn into an app', line: 'One app you can use, out of all of it', past: 'Turned into an app', chosen: 'to become an app',
      makes: (c) => 'The pages are copied into a new task, and Rouh builds one app from them. It takes a while, and goes on without you.', ends: (c) => 'The app in Apps, and the pages in the task “' + c0(c) + '”.',
      undo: 'Deletes the task with the copies and stops the building. An app that is already running is deleted in Apps. The copies are then only in Rouh’s backups.', ai: 'The one that builds the app reads every page, and so does Rouh’s memory.' },
    copy: { icon: 'copy', name: 'Copy into Rouh', line: 'The pages as they are, where you and Rouh can use them', past: 'Copied into Rouh', chosen: 'to be copied into Rouh',
      makes: (c) => 'Copies ' + pagesOf(c.pages) + ' with the pictures. Nothing is rewritten.', ends: (c) => 'One new task, “' + c0(c) + '”, in the project From Notion.',
      undo: 'Deletes the task and the copies in it. They are then only in Rouh’s backups.', ai: 'Rouh’s memory reads each copy, so that you can ask about it in a chat.' },
    task: { icon: 'task', name: 'Make tasks of them', line: 'A task for each thing that is not done', past: 'Made into tasks', chosen: 'to become tasks',
      makes: () => 'One task for each row of a table, each box not ticked, and each page that has neither. What is done in Notion is left out.', ends: 'Your task list, in the project From Notion.',
      undo: 'Deletes the tasks it made, with anything you added to them. They are then only in Rouh’s backups.', ai: 'Rouh’s memory reads each task, as it reads all your tasks.' },
    people: { icon: 'people', name: 'Add to contacts', line: 'Everybody with a phone, an email or a birthday', past: 'Added to contacts', chosen: 'for your contacts',
      makes: () => 'One contact for each page or row with a phone number, an email address or a birthday. The rest of the page does not go along.', ends: 'Your iCloud contacts, so your phone too. Whoever is there already is left alone.',
      undo: 'Takes out the contacts it added.', ai: 'It can look up the contacts. It does not read the rest of the pages.' },
    memory: { icon: 'memory', name: 'Add to Rouh’s memory', line: 'So that Rouh knows it when you ask', past: 'Added to memory', chosen: 'for Rouh’s memory',
      makes: (c) => 'One note in Rouh’s memory from each page with words on it, without the pictures.', ends: 'Rouh’s memory. There is no page or task for it.',
      undo: 'Takes the notes out of its memory again. They are then only in Rouh’s backups, for a while.', ai: 'Rouh’s memory reads each page, and every chat can use it.' },
    keep: { icon: 'keep', name: 'Keep here', line: 'They stay on this page', past: 'Stays here', chosen: 'stays here',
      makes: () => 'Nothing. You read them here whenever you want.', ends: 'This page.', undo: 'Choose something else at any time.', ai: 'None.' },
    out: { icon: 'out', name: 'Leave out', line: 'Out of your way, and not deleted', past: 'Left out', chosen: 'left out',
      makes: () => 'Puts it at the end of the list, under Left out.', ends: 'This page, under Left out.', undo: 'Choose something else at any time.', ai: 'None.' }
  };

  Object.assign(ICONS, {
    back: 'M14.500 5L8 12l6.500 7', undo: 'M8.500 5L4.500 9l4 4M4.500 9h9a5.500 5.500 0 0 1 0 11H9', check: 'M5 12.500l4.500 4.500L19 7.500', app: 'M4.500 4.500h6v6h-6zM13.500 4.500h6v6h-6zM4.500 13.500h6v6h-6zM13.500 16.500h6M16.500 13.500v6',
    copy: 'M8.500 8.500h11v11h-11zM5 15.500h-.500v-11h11V5', task: 'M4.500 4.500h15v15h-15zM8.500 12l2.500 2.500 4.500-5', people: 'M12 11.500a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7zM5 20c.500-3.500 3-5.500 7-5.500s6.500 2 7 5.500',
    memory: 'M12 4v16M12 6.500C10 3.500 5.500 5 6.500 8.500 3.500 9.500 3.500 14 6.500 15c-.500 4 4 5.500 5.500 3M12 6.500c2-3 6.500-1.500 5.500 2 3 1 3 5.500 0 6.500.500 4-4 5.500-5.500 3',
    keep: 'M4 5h16v5H4zM5.500 10v9h13v-9M10 13.500h4', out: 'M4.500 12h15M4.500 6.500h15M4.500 17.500h7'
  });

  /** Each group's own picture: in colour where Rouh has something to suggest, quiet where the pages just stay. */
  const TILES = {
    travel: ['#6fd3c7', 'M5 8.500h14v11H5zM9 8.500V5h6v3.500M9 8.500v11M15 8.500v11'], habits: ['#ffd166', 'M19.700 10.500A8 8 0 1 1 15 4.600M8.500 11l3 3L20 5.500'],
    training: ['#ff9f6b', 'M7 7v10M4 9.500v5M17 7v10M20 9.500v5M7 12h10'], cooking: ['#ff8f86', 'M5 10.500h14V16a3.500 3.500 0 0 1-3.500 3.500h-7A3.500 3.500 0 0 1 5 16zM2.500 10.500h19M8.500 7V5M12 7V4M15.500 7V5'],
    watch: ['#c3a6ff', 'M3.500 5.500h17v13h-17zM10 9l5 3-5 3z'], goals: ['#8fd694', 'M6 20.500v-16M6 5h12.500l-3 4 3 4H6'], people: ['#ffb3d1', ICONS.people], tasks: ['#9db8ff', ICONS.task],
    meetings: ['#f0c79a', 'M4 5h16v11h-8l-4.500 4v-4H4zM8 9h8M8 12h5'], lookup: ['#b9e36c', 'M10.500 17a6.500 6.500 0 1 0 0-13 6.500 6.500 0 0 0 0 13zM15.300 15.300L20 20'],
    freed: ['', 'M6 11h12v9H6zM9 11V8a3.500 3.500 0 0 1 6.800-1'], research: ['', 'M12 7c-2-1.500-5-2-8-1.500v12c3-.500 6 0 8 1.500 2-1.500 5-2 8-1.500v-12c-3-.500-6 0-8 1.500zM12 7v12'],
    few: ['', 'M7 3.500h7l4 4v13H7zM14 3.500v4h4'], locked: ['', ICONS.lock], other: ['', 'M3.500 6h6l2 2.500h9V19h-17z']
  };
  Object.keys(TILES).forEach((k) => { ICONS['t-' + k] = TILES[k][1]; });
  function tile(id) {
    const k = TILES[id] ? id : 'other', box = h('span', { class: 'tile' }, icon('t-' + k));
    if (TILES[k][0]) { box.style.background = TILES[k][0]; box.style.color = 'var(--ink)'; }
    return box;
  }

  /** Where a group stands: what its place in the list, its line and the band are made from. */
  function standing(g) {
    if (g.runs.some((r) => r.state === 'waiting' || r.state === 'doing' || r.state === 'undoing')) return 'doing';
    if (g.runs.some((r) => r.state === 'failed')) return 'failed';
    if (g.undecided) return 'decide';
    if (g.ready) return 'ready';
    if (g.runs.length) return 'done';
    return g.want === 'out' ? 'out' : 'stays';
  }
  const groupOf = (id) => S.plan && S.plan.groups.find((g) => g.id === id);
  const toDecide = () => S.plan.groups.filter((g) => standing(g) === 'decide');
  const cOf = (g, pages) => ({ pages: pages == null ? g.left : pages, name: g.name });

  /** A page or a group that was just opened is read from its top. */
  const toTop = () => { const d = S.wide && M.querySelector('.detail'); if (!d) return scrollTo(0, 0); d.scrollTop = 0; if (d.getBoundingClientRect().top < 0) d.scrollIntoView({ block: 'start' }); };
  let planning = 0, held = false;
  addEventListener('pointerdown', () => { held = true; }, true);
  ['pointerup', 'pointercancel', 'blur'].forEach((k) => addEventListener(k, () => { setTimeout(() => { held = false; }, 60); }, true));
  async function planRead(uid) {
    clearTimeout(planning);
    const was = S.plan, now = await get('plan', { uid: uid });
    if (S.uid !== uid) return;
    while (held) await new Promise((ok) => setTimeout(ok, 120));   // a button under a finger is not drawn again before it is let go
    if (S.uid !== uid || S.plan !== was) return;
    S.plan = now;
    if (was && S.reshow && JSON.stringify(was) !== JSON.stringify(now)) S.reshow(was);
    const back = was && was.groups.find((g) => g.runs.some((r) => r.state === 'undoing' && !now.groups.some((x) => x.runs.some((y) => y.id === r.id))));
    if (back) toast(back.name + ': undone. You decide on it again.');
    if (now.groups.some((g) => standing(g) === 'doing')) planning = setTimeout(() => planRead(uid).catch(() => { planning = setTimeout(() => planRead(uid).catch(() => {}), 5000); }), 1200);
  }
  /** After a choice: the answer is the whole plan again, so nothing on the page has to be worked out twice. */
  async function told(path, body) {
    const now = await say(path, Object.assign({ uid: S.uid }, body));
    S.plan = now;
    if (now.groups.some((g) => standing(g) === 'doing')) { clearTimeout(planning); planning = setTimeout(() => planRead(S.uid).catch(() => {}), 1000); }
  }

  function here(imp) {
    const box = h('div', { class: 'desk' });
    const show = () => {
      if (!S.plan) return;
      if (S.over) { box.replaceChildren(...over(show).filter(Boolean)); return; }
      if (!S.group || (S.group !== 'locked' && !groupOf(S.group))) { const first = S.plan.groups.find((g) => standing(g) === 'failed') || toDecide()[0] || S.plan.groups[0]; S.group = first && S.wide ? first.id : ''; }
      box.replaceChildren(...plan(imp, show).filter(Boolean));
    };
    S.reshow = (was) => {
      // While Rouh works, only what it says changes: what is being read or typed stays.
      const on = groupOf(S.group), before = was.groups.find((g) => g.id === S.group);
      if (!S.group || S.over || S.page || S.what || S.tab === 'pages' || (on && before && standing(on) === standing(before) && standing(on) !== 'doing')) { const l = box.querySelector('.groups'); if (l) l.replaceWith(groups(show)); const t = box.querySelector('.plan-top'); if (t) { const open = t.querySelector('details[open]'), top = planTop(imp); if (open && top.querySelector('details')) top.querySelector('details').open = true; t.replaceWith(top); } return; }
      show();
    };
    const wide = matchMedia('(min-width: 860px)');
    S.wide = wide.matches;
    wide.onchange = () => { S.wide = wide.matches; if (M.contains(box)) show(); };
    if (S.plan) show(); else {
      box.replaceChildren(h('div', { class: 'plan-top' }, h('h1', { tabindex: '-1', text: many(imp.pages, 'page') + ' from Notion' })));
      planRead(imp.uid).then(show).catch((e) => box.append(h('p', { class: 'wrong', role: 'alert', text: e.message })));
    }
    return box;
  }

  function planTop(imp) {
    const gs = S.plan.groups, left = toDecide().length, by = { done: 0, stopped: 0, going: 0, ready: 0, decide: 0, stays: 0 };
    gs.forEach((g) => { by.done += g.there; by.stopped += g.stopped; by.going += g.ran - g.there - g.stopped; by.ready += g.ready; by.decide += g.undecided; by.stays += g.pages - g.ran - g.ready - g.undecided; });
    const broke = gs.filter((g) => standing(g) === 'failed').length, busy = gs.some((g) => standing(g) === 'doing'), look = imp.counts.faults + imp.counts.parts_gone;
    const title = broke ? many(broke, 'group') + ' stopped half way' : left ? (gs.some((g) => g.chosen || g.ran) ? many(left, 'group') + ' left to decide' : 'Decide what happens to ' + many(left, 'group'))
      : busy ? 'Rouh is at work on it' : by.ready ? 'All decided. Look it over, then start' : 'Every group has its place';
    const words = many(imp.pages, 'page') + ' from Notion. ' + (broke ? 'Open it below: what is done is kept, and it can go on from there.' : busy && !left ? 'You can leave this page, it goes on by itself.' : left || by.ready ? (left ? 'Nothing ' + (by.done || by.going ? 'more ' : '') + 'goes into Rouh until you choose for a group and press Start. What you leave stays on this page.' : 'Nothing ' + (by.done || by.going ? 'more ' : '') + 'goes into Rouh until you press Start.') : 'You can still choose again for anything that stayed here.');
    const PARTS = [['done', 'Done'], ['stopped', 'Stopped'], ['going', 'On the way'], ['ready', 'Ready'], ['decide', 'To decide'], ['stays', 'Only on this page'], ['locked', 'Private']];
    by.locked = S.plan.locked;
    const band = h('div', { class: 'band', role: 'img', 'aria-label': 'Your pages: ' + PARTS.filter(([k]) => by[k]).map(([k, n]) => many(by[k], 'page') + ' ' + n.toLowerCase()).join(', ') },
      PARTS.filter(([k]) => by[k]).map(([k, name]) => h('div', { class: 'b-' + k, share: by[k] }, h('b', { text: by[k].toLocaleString('en-GB') }), h('span', { text: name }))));
    return h('div', { class: 'plan-top' }, which(), h('div', { class: 'top' }, h('div', null, h('h1', { tabindex: '-1', text: title }), h('p', { class: 'lede', text: words })), dots(imp)),
      imp.lock_gone && h('p', { class: 'wrong lede', text: 'The lock these pages were put behind was erased in the dream journal, so the locked ones cannot be opened any more. Delete this upload and upload the file again.' }), band, look ? check(imp, look) : null);
  }

  function plan(imp, show) {
    const narrow = !S.wide && (S.group || S.what);
    const side = S.group || S.what ? detail(imp, show) : null;
    if (narrow) return [side, foot(show)];
    return [planTop(imp), h('div', { class: 'two' }, groups(show), side), h('div', { class: 'foot' }, !(imp.counts.faults + imp.counts.parts_gone) && fold('Everything arrived', check(imp, 0)), fold('What the lock does, and what it does not', limits())), !S.wide || S.ticked.size ? foot(show) : null];
  }

  const SECTIONS = [['failed', 'Stopped half way'], ['doing', 'Rouh is at work'], ['decide', 'To decide'], ['ready', 'Ready to start'], ['done', 'Done'], ['stays', 'Only on this page'], ['out', 'Left out']];
  function groups(show) {
    const pick = (id) => { S.group = id; S.page = null; S.what = ''; S.ticked.clear(); S.tab = 'what'; show(); toTop(); };
    const line = (g, at) => {
      const now = g.runs.find((r) => r.state !== 'done') || g.runs[0], few = g.own ? ', ' + g.own.toLocaleString('en-GB') + ' of them another way' : '';
      if (at === 'doing') return now.state === 'undoing' ? 'Undoing it' : now.total ? now.done.toLocaleString('en-GB') + ' of ' + now.total.toLocaleString('en-GB') : 'Starting';
      if (at === 'failed') return now.total ? now.done.toLocaleString('en-GB') + ' of ' + now.total.toLocaleString('en-GB') + ' done' : 'Not begun';
      const could = { app: 'Rouh could build an app', copy: 'Could be copied into Rouh, as one task', task: 'Could become tasks', people: 'Could go to contacts', memory: 'Could go to memory' };
      if (at === 'decide') return S.plan.can[g.suggest] ? could[g.suggest] : S.plan.can.copy ? could.copy : 'To decide';
      if (at === 'ready') return (ROUH.includes(g.want) ? WAYS[g.want].chosen.replace(/^./, (c) => c.toUpperCase()) : g.want ? 'Stays on this page' : 'Some to decide') + few;
      if (at === 'done') return g.runs.map((r) => r.title || WAYS[r.want].past).filter((w, i, all) => all.indexOf(w) === i).join(', ') + (g.left ? ', ' + g.left.toLocaleString('en-GB') + ' of them another way' : '');
      return few.slice(2);
    };
    const row = (id, name, sub, count) => h('li', null, button('group', [tile(id), h('span', { class: 'words' }, h('b', { text: name }), sub && h('i', { text: sub })), count ? h('span', { class: 'many', 'aria-label': many(count, 'page'), text: count.toLocaleString('en-GB') }) : '', icon('next')], () => pick(id), { 'aria-current': S.group === id && S.wide ? 'true' : null }));
    const blocks = SECTIONS.map(([at, name]) => {
      const some = S.plan.groups.filter((g) => standing(g) === at);
      const lock = at === 'stays' && row('locked', 'Locked pages', S.plan.locked ? 'Private ones, opened with your PIN' : 'Nothing is locked', S.plan.locked);
      return some.length || lock ? [h('h2', { text: name }), h('ul', null, some.map((g) => row(g.id, g.name, line(g, at), at === 'doing' || at === 'failed' ? 0 : g.pages)), lock)] : null;
    });
    return h('nav', { class: 'groups', 'aria-label': 'Your groups' }, S.wide && !S.ticked.size ? foot(show) : null, blocks.filter(Boolean).flat());
  }

  /** What waits at the foot: the ticked pages, or what is ready to be looked over. */
  function foot(show) {
    const n = S.ticked.size, ready = S.plan.groups.filter((g) => g.ready);
    if (S.what) return null;
    if (n) return h('div', { class: 'bar' }, h('span', null, h('b', { text: n.toLocaleString('en-GB') + ' ticked' })), button('second', 'Clear', () => { S.ticked.clear(); show(); }), button('main', 'Choose for ' + (n === 1 ? 'it' : 'these'), () => { S.what = 'ticked'; show(); toTop(); }));
    if (!ready.length) return null;
    const asks = toDecide().length > 0;   // one loud button at a time: the next choice, until there is none
    return h('div', { class: 'bar' }, h('span', null, h('b', { text: many(ready.reduce((a, g) => a + g.ready, 0), 'page') + ' ready' })),
      button(asks ? 'second' : 'main', 'Look it over', (e) => work(e.currentTarget, 'Counting', null, async () => { S.over = await get('look', { uid: S.uid }); show(); scrollTo(0, 0); })));
  }

  /* ---- one group ---- */

  function detail(imp, show) {
    const g = groupOf(S.group), back = (words, run) => button('back', [icon('back'), words], run);
    const box = h('section', { class: 'detail', 'aria-label': g ? g.name : 'Locked pages' });
    const away = S.page ? back(g ? g.name : 'Locked pages', () => { S.page = null; show(); }) : S.what ? back(g.name, () => { S.what = ''; show(); }) : !S.wide && back('All groups', () => { S.group = ''; S.ticked.clear(); show(); });
    if (away) box.append(away);
    if (S.page) { box.append(reader(imp, g, show)); return box; }
    if (S.group === 'locked') { box.append(lockedList(imp, show)); return box; }
    if (S.what) {
      const ns = [...S.ticked.keys()], all = [...S.ticked.values()], pages = all.reduce((a, r) => a + 1 + r.pages, 0);
      box.append(h('h2', { class: 'name', text: ns.length === 1 ? all[0].title : many(ns.length, 'page') }), h('p', { class: 'small', text: 'Only ' + (ns.length === 1 ? 'this one' : 'these') + (pages > ns.length ? ', with the ' + many(pages - ns.length, 'page') + ' inside' : '') + '. The rest of ' + g.name + ' does not change.' }),
        waysOf(g, cOf(g, pages), all.length === 1 ? all[0].want : '', '', async (want) => { await told('choose', { ns: ns, want: want }); S.ticked.clear(); S.what = ''; show(); toast(want ? many(pages, 'page') + ' ' + (pages === 1 ? WAYS[want].chosen : WAYS[want].chosen.replace('stays', 'stay')) + '.' : 'Back with the group.'); }, all.some((r) => r.want)));
      return box;
    }
    box.append(h('div', { class: 'head' }, tile(g.id), h('div', null, h('h2', { class: 'name', text: g.name }), h('p', { class: 'small', text: [many(g.pages, 'page'), g.files && many(g.files, 'picture or file', 'pictures and files')].filter(Boolean).join(', ') + (g.why ? '. ' + g.why : '') }))));
    g.runs.forEach((r) => box.append(result(g, r, show)));
    if (!g.left) { box.append(h('h3', { text: 'The pages' }), pageList(imp, g, show)); return box; }
    const tab = (id, words) => button('', words, () => { S.tab = id; show(); }, { 'aria-pressed': String(S.tab === id) });
    box.append(h('div', { class: 'tabs', role: 'group', 'aria-label': g.name }, tab('what', 'What happens'), tab('pages', 'Page by page')));
    if (S.tab === 'pages') { if (g.left) box.append(h('p', { class: 'small hint', text: 'Tick the ones that should go another way than the rest.' })); box.append(pageList(imp, g, show)); return box; }
    if (g.runs.length) box.append(h('p', { class: 'small hint', text: 'For the ' + many(g.left, 'page') + ' of it that are still only here:' }));
    else if (g.own) box.append(h('p', { class: 'small hint', text: many(g.own, 'page') + ' of it ' + (g.own === 1 ? 'goes' : 'go') + ' another way, as you chose. This is for the rest.' }));
    box.append(waysOf(g, cOf(g), g.runs.length && g.left === g.own ? '' : g.want, g.runs.length ? '' : g.suggest, async (want) => { await told('choose', { topic: g.id, want: want }); show(); const next = M.querySelector('.way-go'); if (next) next.scrollIntoView({ block: 'nearest' }); }));
    return box;
  }

  /** The ways, one of them open with everything it means, and the button that chooses it. */
  function waysOf(g, c, want, suggest, choose, own) {
    const box = h('div', { class: 'ways' }), next = !S.what && want && !g.auto && toDecide().filter((x) => x.id !== g.id)[0];
    let open = want || suggest || '';
    const draw_ = () => {
      const one = (w) => {
        const t = WAYS[w], is = open === w, line = errorLine();
        const headed = button('way-head', [icon(t.icon), h('span', null, h('b', { text: t.name }), (!is || (w === suggest && !want)) && h('i', { text: w === suggest && !want ? 'Rouh suggests this' : t.line })), want === w ? icon('check', 'ticked') : icon('down', 'fold')], () => { open = is ? '' : w; draw_(); }, { 'aria-expanded': String(is), 'aria-label': t.name + (want === w ? ', chosen' : '') });
        if (!is) return h('li', null, headed);
        const list = (cls, some) => h('dl', { class: cls }, some.filter(Boolean).map(([k, v]) => h('div', null, h('dt', { text: k }), h('dd', { text: v }))));
        const facts = [['What happens', t.makes(c)], ['Where it ends up', typeof t.ends === 'string' ? t.ends : t.ends(c)]], more = [HERE.includes(w) ? null : ['What stays', 'Your pages here, as they are.'], ['To undo it', t.undo], ['Which AI reads it', t.ai]];
        const go = want === w ? w === 'keep' && !g.chosen && !S.what ? '' : button('second', 'Take this choice back', () => work(go, 'Changing', line, () => choose('')))
          : button('main', HERE.includes(w) ? t.name : 'Choose this, and let AI ' + (w === 'people' ? 'look them up' : c.pages === 1 ? 'read it' : 'read them'), () => work(go, 'Choosing', line, () => choose(w)));
        const on = want === w && next && button('main', ['Next: ' + next.name, icon('next')], () => { S.group = next.id; show(); toTop(); });
        return h('li', { class: 'on' }, headed, list('', facts), line, h('div', { class: 'way-go' }, on, go), list('quiet', more));
      };
      box.replaceChildren(h('h3', { text: 'Into Rouh, where its AI can read them' }), h('ul', null, ROUH.filter((w) => S.plan.can[w]).map(one)), h('h3', { text: 'Only on this page, where no AI reads them' }), h('ul', null, HERE.map(one)),
        own ? button('link', 'Do the same as the rest of the group', (e) => work(e.currentTarget, 'Changing', null, () => choose(''))) : '');
    };
    draw_();
    return box;
  }

  /** What came of a run, or how far it is. */
  function result(g, r, show) {
    const t = WAYS[r.want], line = errorLine(), box = h('div', { class: 'result r-' + r.state });
    if (r.state === 'waiting' || r.state === 'doing' || r.state === 'undoing') {
      const part = r.total ? r.done / r.total : 0;
      box.append(h('div', { class: 'fill', share: String(part) }), h('b', { class: 'num', text: r.state === 'undoing' ? 'Undoing' : Math.floor(part * 100) + '%' }), h('p', { role: 'status', text: r.state === 'undoing' ? t.undo : (r.total && r.done ? r.done.toLocaleString('en-GB') + ' of ' + r.total.toLocaleString('en-GB') + '.' : 'Starting.') }));
      return box;
    }
    const undo = button('second', 'Undo', () => {
      const go = button('main ends', 'Undo it', () => work(go, 'Undoing', line, async () => { await told('undo', { run: r.id }); show(); }));
      box.replaceChildren(h('b', { text: 'Undo this?' }), h('p', { text: r.undo + ' Your pages here stay, and you decide on them again.' }), line, h('div', { class: 'acts' }, go, button('second', 'Leave it', show)));
    });
    put(box, h('b', { text: r.state === 'failed' ? 'It stopped before the end' : r.title || t.past }), h('p', { text: r.state === 'failed' ? r.error : r.said }), r.note && h('p', { class: 'small', text: r.note }), line,
      h('div', { class: 'acts' }, r.state === 'failed' && button('main', 'Go on with it', (e) => work(e.currentTarget, 'Starting', line, async () => { await told('again', { run: r.id }); show(); })),
        r.link && h('a', { class: 'second', href: r.link, target: '_top' }, r.link_name), undo));
    return box;
  }

  /* ---- its pages ---- */

  function pageList(imp, g, show) {
    const ul = h('ul', { class: 'rows' });
    fillPages(imp, g, show, ul, { topic: g.id, under: '' }).then(() => { const one = ul.querySelectorAll('.turn'); if (ul.childNodes.length === 1 && one.length === 1) one[0].click(); }).catch((e) => ul.replaceChildren(h('li', { class: 'none wrong', text: e.message })));
    return ul;
  }
  async function fillPages(imp, g, show, ul, q, after) {
    const got = await get('pages', { uid: imp.uid, topic: q.topic, under: q.under, after: after == null ? '' : after });
    if (!got.items.length && after == null) ul.append(h('li', { class: 'none', text: 'No open pages in it.' }));
    got.items.forEach((r) => ul.append(pageRow(imp, g, show, r, q)));
    if (got.next != null) { const li = h('li'), b = button('again', 'Show more', () => work(b, 'Reading', null, () => fillPages(imp, g, show, ul, q, got.next).then(() => li.remove()))); li.append(b); ul.append(li); }
  }
  function insideOf(r) { return [r.pages && many(r.pages, 'page'), r.files && many(r.files, 'file')].filter(Boolean).join(' and '); }
  function pageRow(imp, g, show, r, q) {
    const li = h('li'), inside = h('ul', { hidden: true }), way = r.want && r.want !== g.want ? WAYS[r.want].chosen : '';
    const sub = [r.where && 'in ' + r.where, insideOf(r) && insideOf(r) + ' inside', way && 'this one ' + way].filter(Boolean).join(', ');
    const tick = h('input', { type: 'checkbox', 'aria-label': 'Tick ' + r.title, on: { change: () => { if (tick.checked) S.ticked.set(r.n, r); else S.ticked.delete(r.n); const f = M.querySelector('.bar'), now = foot(show); if (f) f.remove(); if (!now) return; const nav = S.wide && !S.ticked.size && M.querySelector('.groups'); if (nav) nav.prepend(now); else M.querySelector('.desk').append(now); } } });
    tick.checked = S.ticked.has(r.n);
    const turn = r.opens && button('turn', icon('down', 'fold'), () => work(turn, icon('down', 'fold'), null, async () => {
      if (inside.hidden && !inside.childNodes.length) await fillPages(imp, g, show, inside, { topic: g.id, under: r.n });
      inside.hidden = !inside.hidden; turn.setAttribute('aria-expanded', String(!inside.hidden));
    }), { 'aria-expanded': 'false', 'aria-label': 'What is inside ' + r.title });
    const words = [r.kind === 'page' || r.kind === 'row' ? '' : icon(r.kind, 'kind'), h('span', null, h('b', { text: r.title }), sub && h('i', { text: sub }))];
    li.append(h('div', { class: 'row' }, g.left && !r.ran ? h('label', { class: 'tick' }, tick) : '', r.kind === 'folder' || r.kind === 'file' ? h('div', { class: 'name_' }, words) : button('name_', words, () => { S.page = { n: r.n, row: r }; show(); toTop(); }), turn), inside);
    return li;
  }

  /* ---- reading one ---- */

  function reader(imp, g, show) {
    const at = S.page, box = h('article', { class: 'read' }), body = h('div', { class: 'text' }, h('p', { class: 'small', text: 'Opening it' }));
    const go = (n) => { S.page = { n: n, locked: at.locked }; show(); toTop(); };
    const open = async () => {
      const p = at.locked ? await readLocked(imp, at) : await get('read', { uid: imp.uid, n: at.n });
      if (S.page !== at) return;
      const line = errorLine(), acts = h('div', { class: 'acts' });
      if (at.locked) acts.append(button('second', 'Take it out of the lock', (e) => { const b = e.currentTarget; b.replaceWith(h('div', { class: 'sure' }, h('p', { text: 'It and everything inside it come out of the lock. Anybody at a screen where you are signed in can then read them here. Still no AI does, until you choose so.' }), h('div', { class: 'acts' }, sure(), button('second', 'Leave it locked', () => show())))); }));
      else if (!p.ran) acts.append(button('second', 'Choose for this page alone', () => { S.ticked.clear(); S.ticked.set(p.n, p); S.page = null; S.what = 'ticked'; show(); }), rowDots(p));
      function sure() { const b = button('main', 'Take it out', () => work(b, 'Opening it', line, async () => { await outOfLock(imp, at.n); S.page = null; await planRead(imp.uid); show(); toast('Out of the lock. It is in the group Out of the lock.'); })); return b; }
      function rowDots(r) {
        const menu = h('div', { class: 'menu', hidden: true }, button('', 'Lock it behind your PIN', (e) => work(e.currentTarget, 'Locking', line, async () => { await say('lock', { uid: imp.uid, n: r.n }); S.page = null; await planRead(imp.uid); show(); toast('Locked' + (r.pages ? ', with all inside it' : '') + '.'); })));
        const b = button('dots', icon('dots'), () => { menu.hidden = !menu.hidden; b.setAttribute('aria-expanded', String(!menu.hidden)); }, { 'aria-label': 'More for this page', 'aria-expanded': 'false' });
        return h('div', { class: 'more' }, b, menu);
      }
      box.replaceChildren(h('h2', { class: 'name', text: p.title }), p.where && p.where !== (g && g.name) ? h('p', { class: 'small', text: 'In ' + p.where }) : '', acts, line,
        h('div', { class: 'text' }, p.kind === 'image' ? h('img', { src: picture(imp, p.n), alt: p.title }) : p.table ? sheetOf(p.table) : p.text ? marked(p.text, imp, at.locked ? null : go) : h('p', { class: 'small', text: p.pages ? 'Only other pages are inside it.' : 'There are no words on it.' }),
          p.more && h('p', { class: 'small', text: 'The rest of it is too long to show here. Nothing of it is lost.' })));
    };
    open().catch((e) => body.replaceChildren(h('p', { class: 'wrong', text: e.message })));
    box.append(body);
    return box;
  }
  const picture = (imp, n) => API + 'picture?' + new URLSearchParams({ uid: imp.uid, n: String(n) });
  const sheetOf = (rows) => h('div', { class: 'wide' }, h('table', null, h('thead', null, h('tr', null, rows[0].map((c) => h('th', { text: c })))), h('tbody', null, rows.slice(1).map((r) => h('tr', null, r.map((c) => h('td', { text: c })))))));

  /** Notion's Markdown as nodes, never as HTML: what is not one of these few things stays the words it is. */
  function marked(text, imp, go) {
    const out = h('div'), lines = text.split('\n');
    const inline = (into, s) => {
      const re = /!\[([^\]]*)\]\(([^)\s]+)\)|\[([^\]]+)\]\(([^)\s]+)\)|\*\*([^*]+)\*\*|`([^`]+)`|\*([^*\s][^*]*)\*/g;
      let at = 0, m;
      while ((m = re.exec(s))) {
        into.append(s.slice(at, m.index)); at = re.lastIndex;
        if (m[2] != null) { const pic = /^pic:(\d+)$/.exec(m[2]); into.append(pic && go ? h('img', { src: picture(imp, pic[1]), alt: m[1], loading: 'lazy' }) : h('em', { text: m[1] || 'A picture' })); }
        else if (m[4] != null) { const pg = /^page:(\d+)$/.exec(m[4]); into.append(pg && go ? button('link', m[3], () => go(Number(pg[1]))) : /^(https?:|mailto:)/i.test(m[4]) ? h('a', { href: m[4], target: '_blank', rel: 'noopener noreferrer', text: m[3] }) : m[3]); }
        else if (m[5] != null) inline(into.appendChild(h('b')), m[5]);
        else if (m[6] != null) into.append(h('code', { text: m[6] })); else inline(into.appendChild(h('em')), m[7]);
      }
      into.append(s.slice(at));
      return into;
    };
    for (let i = 0; i < lines.length; i++) {
      const s = lines[i], t = s.trim();
      let m;
      if (!t) continue;
      if (/^```/.test(t)) { const code = []; while (++i < lines.length && !/^\s*```/.test(lines[i])) code.push(lines[i]); out.append(h('pre', { text: code.join('\n') })); }
      else if ((m = /^(#{1,6})\s+(.*)$/.exec(t))) out.append(inline(h(m[1].length < 3 ? 'h3' : 'h4'), m[2]));
      else if (/^(-{3,}|\*{3,})$/.test(t)) out.append(h('hr'));
      else if (/^\|.*\|$/.test(t)) { const rows = []; for (; i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i]); i++) if (!/^\s*\|[\s:|-]+\|\s*$/.test(lines[i])) rows.push(lines[i].trim().slice(1, -1).split('|').map((c) => c.trim())); i--; if (rows.length) out.append(sheetOf(rows)); }
      else if ((m = /^(\s*)(?:[-*+]|(\d+)[.)])\s+(?:\[([ xX])\]\s*)?(.*)$/.exec(s))) out.append(inline(h('p', { class: 'li in' + Math.min(4, Math.floor(m[1].replace(/\t/g, '    ').length / 2 / 2)) }, h('span', { class: m[3] == null ? 'dot' : m[3] === ' ' ? 'box' : 'box full', 'aria-hidden': 'true' }, m[2] ? m[2] + '.' : m[3] && m[3] !== ' ' ? icon('check') : ''), m[3] && m[3] !== ' ' ? h('span', { class: 'offscreen', text: 'Done: ' }) : ''), m[4]));
      else if ((m = /^>\s?(.*)$/.exec(t))) out.append(inline(h('blockquote'), m[1]));
      else if (/^<\/?(aside|details|summary|br|div)[^>]*>$/i.test(t)) continue;
      else out.append(inline(h('p'), t));
    }
    return out;
  }

  /* ---- the locked ones ---- */

  function lockedList(imp, show) {
    const box = h('div', null, h('h2', { class: 'name', text: 'Locked pages' }), h('p', { class: 'small', text: 'They read like therapy, health, relationships, diaries or passwords. No AI reads them. To decide on one, take it out of the lock.' }));
    if (!S.plan.locked && !imp.locked_files) return box;
    if (!S.open) { box.append(unlock(show)); return box; }
    const ul = h('ul', { class: 'rows' });
    box.append(ul);
    fillLocked(imp, show, ul, '').catch((e) => ul.replaceChildren(h('li', { class: 'none wrong', text: e.message })));
    return box;
  }
  const aboutOf = async (uid, r) => { const key = await keyOf(uid, r.n, r.key); return Object.assign(r, { raw: key, title: JSON.parse(await openSealed(key, uid + ':' + r.n, r.about)).t }); };
  async function fillLocked(imp, show, ul, under, after) {
    const got = await get('locked', { uid: imp.uid, under: under, after: after == null ? '' : after });
    (await Promise.all(got.items.map((r) => aboutOf(imp.uid, r)))).forEach((r) => {
      const li = h('li'), inside = h('ul', { hidden: true });
      const turn = r.opens && button('turn', icon('down', 'fold'), () => work(turn, icon('down', 'fold'), null, async () => {
        if (inside.hidden && !inside.childNodes.length) await fillLocked(imp, show, inside, r.n);
        inside.hidden = !inside.hidden; turn.setAttribute('aria-expanded', String(!inside.hidden));
      }), { 'aria-expanded': 'false', 'aria-label': 'What is inside ' + r.title });
      li.append(h('div', { class: 'row' }, button('name_', [r.kind === 'page' || r.kind === 'row' ? '' : icon(r.kind, 'kind'), h('span', null, h('b', { text: r.title }))], () => { S.page = { n: r.n, locked: r }; show(); toTop(); }), turn), inside);
      ul.append(li);
    });
    if (got.next != null) { const li = h('li'), b = button('again', 'Show more', () => work(b, 'Reading', null, () => fillLocked(imp, show, ul, under, got.next).then(() => li.remove()))); li.append(b); ul.append(li); }
  }
  /** A locked page's words, which come sealed and are opened here. */
  async function readLocked(imp, at) {
    const r = at.locked;
    if (!['page', 'row'].includes(r.kind)) return { n: r.n, title: r.title, kind: r.kind === 'image' ? 'file' : r.kind, pages: r.opens };
    const got = await get('sealed', { uid: imp.uid, n: r.n }), all = [];
    for (let i = 0; i < got.pieces.length; i++) all.push(await openSealed(r.raw, imp.uid + ':' + r.n + ':' + i + ':' + (i === got.pieces.length - 1 && !got.more ? 1 : 0), got.pieces[i]));
    return { n: r.n, title: r.title, kind: r.kind, text: all.join('').replace(/^\s*# .*\n/, ''), pages: r.opens, more: got.more };
  }
  async function outOfLock(imp, n) {
    const uid = imp.uid;
    for (let after = null; ;) {
      const got = await get('keys', { uid: uid, n: n, after: after == null ? '' : after }), keys = {};
      for (const [k, sealed] of got.keys) keys[k] = await keyOf(uid, k, sealed);
      await say('free', { uid: uid, keys: keys });
      if (got.next == null) break;
      after = got.next;
    }
  }

  /* ---- looking it over ---- */

  function over(show) {
    const o = S.over, line = errorLine(), on = new Set(o.parts.filter((p) => p.makes).map((p) => p.topic + ' ' + p.want)), go = button('main', '', () => work(go, 'Starting', line, async () => {
      await told('start', { parts: o.parts.filter((p) => on.has(p.topic + ' ' + p.want)).map((p) => [p.topic, p.want]) });
      S.over = null; S.group = (S.plan.groups.find((g) => standing(g) === 'doing') || {}).id || S.group; S.tab = 'what'; if (!S.wide) S.group = ''; show(); scrollTo(0, 0);
    }));
    const band = h('div', { class: 'band', role: 'status' });
    const says = () => {
      const into = o.parts.filter((p) => on.has(p.topic + ' ' + p.want)).reduce((n, p) => n + p.pages, 0), all = S.plan.groups.reduce((n, g) => n + g.pages - g.ran, 0) + S.plan.locked;
      band.replaceChildren(...[['b-done', into, 'Chosen'], ['b-stays', all - into, 'Only here, as now']].filter((x) => x[1] > 0).map(([c, n, t]) => h('div', { class: c, share: n }, h('b', { text: n.toLocaleString('en-GB') }), h('span', { text: t }))));
      go.replaceChildren(on.size ? 'Start' : 'Nothing is ticked'); go.disabled = !on.size; };
    says();
    const rows = o.parts.map((p) => {
      const g = groupOf(p.topic), but = g && g.own && g.want === p.want ? many(g.own, 'page') + ' of this group ' + (g.own === 1 ? 'goes' : 'go') + ' another way, as you chose.' : '';
      const id = p.topic + ' ' + p.want, box = h('input', { type: 'checkbox', 'aria-label': p.name, on: { change: () => { if (box.checked) on.add(id); else on.delete(id); says(); } } });
      box.checked = on.has(id); box.disabled = !p.makes;
      return h('li', null, h('label', { class: 'part' }, box, h('span', null, h('b', { text: p.name }), h('span', { text: p.said }), (but || p.note) && h('i', { text: [p.note, but].filter(Boolean).join(' ') }))));
    });
    return [h('div', { class: 'over' }, button('back', [icon('back'), 'Back to the groups'], () => { S.over = null; show(); }), h('h1', { tabindex: '-1', text: 'This happens when you press Start' }), band, h('div', { class: 'sides' }, h('ul', { class: 'parts' }, rows), h('div', null, h('ul', { class: 'truths' }, [[icon('memory'), 'Rouh’s AI can read what goes in, from then on.'], [icon('keep'), 'Every page also stays here, as it is.'], [icon('undo'), 'Each one has its own Undo afterwards.'], S.plan.locked && [icon('lock'), 'The ' + many(S.plan.locked, 'locked page') + ' ' + (S.plan.locked === 1 ? 'is' : 'are') + ' not touched.']].filter(Boolean).map(([i, t]) => h('li', null, i, t))),
      line, h('div', { class: 'acts' }, go))))];
  }

  const WRONG = { damaged: 'Damaged in the zip, so it could not be read.', password: 'Behind a password, so it could not be read.', unknown: 'Packed in a way Rouh cannot open.',
    part: 'A whole part of the export that could not be opened. Export again from Notion.', words: 'Its text is not readable.', empty: 'Empty in the export. Compare it with Notion.' };
  const wrongOf = (p) => p.problem === 'missing' ? 'Points at ' + (p.said.length === 1 ? 'a file that is' : 'files that are') + ' not in the export: ' + p.said.join(', ') : WRONG[p.problem];
  function check(imp, look) {
    const c = imp.counts, same = c.twice ? ' ' + many(c.twice, 'file') + ' came twice and ' + (c.twice === 1 ? 'is' : 'are') + ' kept once.' : '';
    const whole = 'All ' + many(c.files, 'file') + ' in the zip came whole.' + same;
    if (!look) return h('div', { class: 'check' }, h('p', null, whole));
    const rows = h('ul'), body = h('div', null, rows), d = h('details', null, h('summary', null, look === 1 ? 'See the 1 thing that did not arrive whole' : 'See the ' + many(look, 'thing') + ' that did not arrive whole', icon('down', 'fold')), body);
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
      put(links, button('link', 'Forgot it?', () => tell('journal')));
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
