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
    /** The plan (`notion_plan.plan`); the group in hand, the page opened in it, the ticked pages, the look over, and the way in, for the way back. */
    plan: null, group: '', page: null, ticked: new Map(), what: '', over: null, trail: [], show: null, desk: null
  };

  // Opened by itself, not on Rouh's page: go to its own address there.
  if (window.parent === window) { location.replace('/notion'); return; }

  const sheet = /** @type {HTMLLinkElement} */ (document.querySelector('link[rel="stylesheet"]'));
  const ROOT = document.getElementById('notion').attachShadow({ mode: 'closed' });

  //: Everything this page ever says to the page around it, whole.
  const SAYS = Object.freeze({
    ready: { type: 'rouh-notion', word: 'ready' }, signin: { type: 'rouh-notion', word: 'signin' }, journal: { type: 'rouh-notion', word: 'journal' },
    busy: { type: 'rouh-notion', word: 'busy' }, idle: { type: 'rouh-notion', word: 'idle' },
    find: { type: 'rouh-page-key', key: 'k', meta: true },
    at0: { type: 'rouh-notion', word: 'at0' }, at1: { type: 'rouh-notion', word: 'at1' }, at2: { type: 'rouh-notion', word: 'at2' }, at3: { type: 'rouh-notion', word: 'at3' }, at4: { type: 'rouh-notion', word: 'at4' },
    at5: { type: 'rouh-notion', word: 'at5' }, at6: { type: 'rouh-notion', word: 'at6' }, at7: { type: 'rouh-notion', word: 'at7' }, at8: { type: 'rouh-notion', word: 'at8' }, at9: { type: 'rouh-notion', word: 'at9' }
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
  const many = (n, one, more) => Number(n).toLocaleString('en-GB') + ' ' + (n === 1 ? one : more || one + 's');
  const day = (at) => new Date(at * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });
  const big = (b) => b >= 1e9 ? (b / 1e9).toFixed(1) + ' GB' : b >= 1e6 ? Math.round(b / 1e6) + ' MB' : Math.max(1, Math.round(b / 1e3)) + ' KB';

  const M = h('main', { id: 'main' }), TOAST = h('div', { class: 'toast', role: 'status', hidden: true });
  const P = h('div', { class: 'page' }, M, TOAST);
  ROOT.append(P);
  let toastGone = 0;
  /** `low`: above what stands at the foot, where the top is somebody else's. `more`: another button, {words, run}. */
  function toast(words, undo, low, more) {
    TOAST.classList.toggle('low', !!low);
    TOAST.replaceChildren(h('span', { text: words }), more ? button('', more.words, () => { TOAST.hidden = true; more.run(); }) : '', undo ? button('', 'Undo', () => { TOAST.hidden = true; undo(); }) : '');
    TOAST.hidden = false;
    clearTimeout(toastGone);
    toastGone = setTimeout(() => { TOAST.hidden = true; }, undo ? 12000 : 2600);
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
      now = S.state ? await say('state') : await get('state', { first: '1' });
      if (now.plan) { S.plan = now.plan; if (working(S.plan)) later(now.imports[0].uid, 1200); }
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
    if (S.group === 'locked') { S.page = null; S.trail = []; draw(); }
  }
  setInterval(() => { if (S.open && (Date.now() - S.touched > IDLE || (document.hidden && Date.now() - S.hiddenAt > AWAY))) { shut(); toast('Locked again.'); } }, 5000);
  ['pointerdown', 'keydown', 'wheel', 'touchmove'].forEach((ev) => window.addEventListener(ev, () => { S.touched = Date.now(); }, { passive: true, capture: true }));
  document.addEventListener('visibilitychange', () => { P.classList.toggle('covered', document.hidden); if (document.hidden) S.hiddenAt = Date.now(); else if (S.open && Date.now() - S.hiddenAt > AWAY) shut(); });
  window.addEventListener('message', (e) => { if (e.source !== window.parent || e.origin !== location.origin || !e.data) return; if (e.data.type === 'rouh-notion-lock') shut(); else if (e.data.type === 'rouh-notion-back' && READ) READ.to(Number(e.data.at) || 0); });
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
    const view = S.asking || !imp ? empty() : S.deleting === imp.uid ? deleting(imp) : imp.state === 'ready' ? (READ && S.state.understands ? READ.here(imp.uid, given(imp)) : here(imp)) : imp.state === 'failed' ? failed(imp) : going(imp);
    const typing = /** @type {HTMLElement | null} */ (ROOT.activeElement);
    M.replaceChildren(...[].concat(view).filter(Boolean));
    if (S.pin && typing && S.pin.contains(typing) && M.contains(typing)) typing.focus();   // the upload got on while the PIN was typed
  }

  function picker(words) {
    const box = h('input', { type: 'file', id: 'file', accept: '.zip,application/zip', multiple: true, 'aria-label': 'The zip file from Notion', on: { change: () => { if (box.files.length) take(box.files); } } });
    return [box, button('main', words, () => box.click(), { tabindex: '-1' })];
  }
  const fold = (name, body) => h('details', { class: 'fold_' }, h('summary', null, name, icon('down', 'fold')), h('div', null, body));
  const limits = () => h('ul', null, [
    'While Rouh goes through the file, its server reads all of it once, and sorts it by titles alone. No AI model sees any of it.',
    'When you press for it, Claude reads the pages of the group you pressed for, on your own Claude plan. Never the locked ones, and nobody keeps what it read but this page.',
    'Locked pages are then encrypted: their titles, text and pictures, and the original zip with them. Only your PIN, or your face or fingerprint if you use it in the dream journal, opens them. It is the same lock.',
    'The other pages are encrypted on the server’s disk, but not locked: anybody at a screen where you are signed in can see their titles here.',
    'An open page can still mention a locked one, for example in a link.',
    'Somebody who took over the whole server could read the open pages, and work out a short PIN. More digits are safer.',
    'None of it is in Rouh’s backups, but for what you put into Rouh. Keep the zip on your computer.'].map((t) => h('li', { text: t })));

  function empty() {
    const more = S.state.imports.length > 0;
    const drop = h('div', { class: 'drop' }, h('div', null, picker('Choose the zip file'), h('p', null, h('span', { class: 'mouse', text: 'or drop it here. ' }), 'Up to 60 GB.'), S.bad && h('p', { class: 'wrong', role: 'alert', text: S.bad })));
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
    return [scene('van', null, more && button('back', [icon('back'), h('span', { text: 'All groups' })], () => { S.asking = false; S.bad = ''; draw(); }), h('h1', { tabindex: '-1', text: more ? 'Add another export' : 'Move your Notion in' }),
      h('p', { class: 'lede', text: more ? 'A second workspace, or the same one again: pages you imported before are known, and do not go in twice.' : 'Upload the export and see that all of it came. Then you decide, group by group, what goes where in Rouh.' })),
      drop, byLink,
      !S.bad && h('div', { class: 'keeps' }, h('p', null, h('b', { text: 'Only in your account' }), 'Not in a chat, in Rouh’s memory or in its search.'),
        h('p', null, h('b', { text: 'Therapy is locked from the start' }), 'So are health, relationships, diaries and passwords, going by their titles.')),
      fold('How to get the file from Notion', h('ol', null, ['On a computer, open Notion, then Settings, then General.', 'Press Export all workspace content.', 'Choose Markdown & CSV, and turn on Include private pages. Notion shows that only when nobody else is active in the workspace.', 'Notion emails you a link. Open it in a browser signed in to Notion, and do not unpack the zip.'].map((t) => h('li', { text: t })))),
      fold('What the lock does, and what it does not', limits()),
    ];
  }
  ['dragover', 'dragleave', 'drop'].forEach((ev) => P.addEventListener(ev, (e) => {
    e.preventDefault();
    const box = ROOT.querySelector('.drop');
    if (box) box.classList.toggle('over', ev === 'dragover');
    if (ev === 'drop' && box && e.dataTransfer.files.length) take(e.dataTransfer.files);
  }));

  function which() {
    if (S.state.imports.length < 2) return null;
    return h('div', { class: 'which', role: 'group', 'aria-label': 'Your uploads' }, S.state.imports.map((i) => button('', i.state === 'ready' ? many(i.pages, 'page') + ', ' + day(i.made_at) + (S.state.imports.filter((x) => day(x.made_at) === day(i.made_at)).length > 1 ? ', ' + new Date(i.made_at * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }) : '') : i.name, () => { S.uid = i.uid; fresh(); draw(); }, { 'aria-pressed': String(i.uid === S.uid) })));
  }
  function dots(imp) {
    const menu = h('div', { class: 'menu', hidden: true }, button('', 'Add another export', () => { S.asking = true; draw(); }),
      button('danger', 'Delete this upload', () => { S.deleting = imp.uid; draw(); }));
    const b = button('dots', icon('dots'), () => { menu.hidden = !menu.hidden; b.setAttribute('aria-expanded', String(!menu.hidden)); }, { 'aria-label': 'More', 'aria-expanded': 'false' });
    return h('div', { class: 'more' }, b, menu);
  }
  window.addEventListener('pointerdown', (e) => { const m = ROOT.querySelector('.menu:not([hidden])'); if (m && !e.composedPath().some((n) => n === m.parentNode) && !(ROOT.activeElement && m.contains(ROOT.activeElement))) m.hidden = true; });
  window.addEventListener('keydown', (e) => { const m = ROOT.querySelector('.menu:not([hidden])'); if (e.key === 'Escape' && m) m.hidden = true; });

  const head = (imp, title, words) => [scene('van', h('div', { class: 'tools' }, dots(imp)), h('h1', { tabindex: '-1', text: title }), words && h('p', { class: 'lede', text: words })), which()];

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
    return [scene('van', null, which(), h('h1', { tabindex: '-1', text: imp.parts ? 'This file could not be used' : 'Notion did not give Rouh the file' }), h('p', { class: 'lede', text: imp.error })),
      h('div', { class: 'acts' }, button('main', imp.parts ? 'Delete it and choose another' : 'Upload the file', (e) => work(e.currentTarget, 'Deleting', null, () => gone(imp)))) ];
  }
  async function gone(imp) { await say('delete', { uid: imp.uid }); S.deleting = ''; S.uid = ''; await read(); draw(); }
  function deleting(imp) {
    const line = errorLine(), go = button('main ends', 'Delete it all', () => work(go, 'Deleting', line, () => gone(imp).then(() => toast('The upload is deleted.'))));
    return [scene('van', null, h('h1', { tabindex: '-1', text: 'Delete this upload?' }), h('p', { class: 'lede', text: imp.name + ', every page and file out of it, the locked ones too, and your choices. It cannot be brought back. What you have put into Rouh stays there, without its Undo here, and Rouh still knows those pages if you upload them again. Your Notion and the file on your computer stay as they are.' })), line,
      h('div', { class: 'acts' }, go, button('second', 'Keep it', () => { S.deleting = ''; draw(); }))];
  }

  /* ---- here: what it all is (`notionread.js`), where this Rouh has that ---- */

  /** The newest upload's came with the first answer, and is used once. */
  function given(imp) { const g = S.state.imports[0] === imp ? S.state.tree : null; S.state.tree = null; return g; }
  /** How deep one is in it, for the browser's own Back: Rouh's page keeps that many steps, and says to which one went. */
  const AT = /** @type {(keyof typeof SAYS)[]} */ (['at0', 'at1', 'at2', 'at3', 'at4', 'at5', 'at6', 'at7', 'at8', 'at9']);
  /** Which pages stand open, for the page loaded again: numbers and nothing else, in this tab alone. */
  const PLACE = 'rouh-notion-place', numbers = (some) => [].concat(some || []).slice(0, 400).map(Number).filter(Number.isInteger);
  const keepPlace = (some) => { try { sessionStorage.setItem(PLACE, JSON.stringify(numbers([S.at, ...some]))); } catch (e) { /* not kept */ } };
  const keptPlace = () => { try { const got = numbers(JSON.parse(sessionStorage.getItem(PLACE))); return got[0] === S.at ? got.slice(1) : []; } catch (e) { return []; } };
  const READ = window.RouhNotionRead && window.RouhNotionRead({
    keep: keepPlace, kept: () => { S.at = current().made_at | 0; return keptPlace(); },
    h: h, button: button, icon: icon, many: many, num: (n) => Number(n).toLocaleString('en-GB'), put: put, get: get, say: say, work: work, toast: toast, svg: (tag) => document.createElementNS('http://www.w3.org/2000/svg', tag), hush: () => { TOAST.hidden = true; }, errorLine: errorLine, fold: fold,
    scene: (...all) => scene(...all), sheetOf: (rows) => sheetOf(rows), marked: (text, go) => marked(text, current(), go), dots: () => dots(current()), which: () => which(),
    active: () => /** @type {HTMLElement | null} */ (ROOT.activeElement), at: (n) => { tell(AT[n]); }, back: (n) => { READ.to(n); tell(AT[n]); },
    check: () => { const imp = current(); return check(imp, imp.counts.faults + imp.counts.parts_gone); }, lockedPart: lockedPart
  });
  /** What is behind the PIN, in a place of its own: its list, and a page of it. Nothing comes out of the lock from here. */
  function lockedPart(back) {
    const imp = current(), box = h('div', { class: 'desk' });
    S.desk = box; S.trail = []; S.group = 'locked'; S.page = null; S.what = ''; S.over = null; S.plan = { groups: [], locked: imp.locked, can: {} };
    S.show = () => {
      if (S.page) { box.replaceChildren(onePage(imp, S.show)); return; }
      box.replaceChildren(h('div', { class: 'group' }, h('header', { class: 'lid g-locked' }, art('locked'), h('div', null, back, h('h1', { tabindex: '-1', text: 'Behind your PIN' }), h('p', { class: 'lede', text: 'Locked when the file came, because their names speak of therapy, health, relationships, diaries or passwords. I have not read them.' }))), lockedList(imp, S.show)));
    };
    S.show();
    return [box];
  }

  /* ---- here: the plan ---- */

  const ROUH = ['app', 'copy', 'task', 'people', 'memory'], HERE = ['keep', 'out'];
  const fresh = () => { S.plan = null; S.group = ''; S.page = null; S.over = null; S.what = ''; S.ticked.clear(); S.trail = []; };
  const num = (n) => Number(n).toLocaleString('en-GB');
  const c0 = (c) => c.name + ' from Notion';
  /** What can happen to some pages: its name, in a line, where in Rouh that is, what it makes, what stays as it is,
      what undoes it, which AI reads them. `c` is {pages, name}. Everything said here is what `notion_doing.py` does. */
  const WAYS = {
    app: { icon: 'app', name: 'Turn into an app', line: 'One app you can use, made from all of it', past: 'An app is being built', chosen: 'to become an app', place: 'Apps', short: 'an app',
      makes: (c) => 'The pages are copied into a new task, and Rouh builds one app from them. It takes a while and goes on without you.', ends: (c) => 'The app opens in Apps. The pages are in the task browser, in the project From Notion, as the task “' + c0(c) + '”.',
      undo: 'Deletes the task with the copies and stops the building. An app that is already running is deleted in Apps. The copies are then only in Rouh’s backups.', ai: 'The one that builds the app reads every page, and so does Rouh’s memory.' },
    copy: { icon: 'copy', name: 'Copy into Rouh', line: 'The pages as they are, where you and Rouh can use them', past: 'Copied into Rouh', chosen: 'to be copied into Rouh', place: 'Task browser', short: 'pages in Rouh',
      makes: (c) => 'Copies ' + (c.pages === 1 ? 'the page' : many(c.pages, 'page')) + ' with the pictures. Nothing is rewritten.', ends: (c) => 'In the task browser, in the project From Notion, as one new task, “' + c0(c) + '”. What you have there already is not touched.',
      undo: 'Deletes the task and the copies in it. They are then only in Rouh’s backups.', ai: 'Rouh’s memory reads each copy, so that you can ask about it in a chat.' },
    task: { icon: 'task', name: 'Make tasks of them', line: 'A task for each thing that is not done', past: 'Made into tasks', chosen: 'to become tasks', place: 'Task browser', short: 'tasks',
      makes: () => 'One task for each row of a table, each box not ticked, and each page that has neither. What is done in Notion is left out.', ends: 'In the task browser, in the project From Notion, beside the tasks you have.',
      undo: 'Deletes the tasks it made, with anything you added to them. They are then only in Rouh’s backups.', ai: 'Rouh’s memory reads each task, as it reads all your tasks.' },
    people: { icon: 'people', name: 'Add to contacts', line: 'Everybody with a phone, an email or a birthday', past: 'Added to contacts', chosen: 'for your contacts', place: 'Contacts', short: 'contacts',
      makes: () => 'One contact for each page with a phone number, an email address or a birthday. The rest of the page does not go along.', ends: 'In your iCloud contacts, so on your phone too. Whoever is there already is left alone.',
      undo: 'Takes out the contacts it added.', ai: 'It can look up the contacts. It does not read the rest of the pages.' },
    memory: { icon: 'memory', name: 'Add to Rouh’s memory', line: 'So that Rouh knows it when you ask', past: 'Added to memory', chosen: 'for Rouh’s memory', place: 'Memory', short: 'notes in memory',
      makes: () => 'One note from each page with words on it, without the pictures.', ends: 'In Rouh’s memory, beside what it knows already. There is no page or task for it.',
      undo: 'Takes the notes out of its memory again. They are then only in Rouh’s backups, for a while.', ai: 'Rouh’s memory reads each page, and every chat can use it.' },
    keep: { icon: 'keep', name: 'Keep here', line: 'They stay on this page', past: 'Stays here', chosen: 'stays here', place: 'Stays here', short: 'nothing, they stay here',
      makes: () => 'Nothing. You read them here whenever you want.', ends: 'This page.', undo: 'Choose something else at any time.', ai: 'None.' },
    out: { icon: 'out', name: 'Leave out', line: 'At the very end of the list, out of your way. Not deleted', past: 'Left out', chosen: 'left out', place: 'Left out', short: 'nothing',
      makes: () => 'Puts it at the end of the list, under Left out.', ends: 'This page, under Left out.', undo: 'Choose something else at any time.', ai: 'None.' }
  };

  Object.assign(ICONS, {
    back: 'M14.500 5L8 12l6.500 7', check: 'M5 12.500l4.500 4.500L19 7.500', app: 'M4.500 4.500h6v6h-6zM13.500 4.500h6v6h-6zM4.500 13.500h6v6h-6zM13.500 16.500h6M16.500 13.500v6', undo: 'M8.500 5L4.500 9l4 4M4.500 9h9a5.500 5.500 0 0 1 0 11H9',
    copy: 'M8.500 8.500h11v11h-11zM5 15.500h-.500v-11h11V5', task: 'M4.500 4.500h15v15h-15zM8.500 12l2.500 2.500 4.500-5', people: 'M12 11.500a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7zM5 20c.500-3.500 3-5.500 7-5.500s6.500 2 7 5.500',
    memory: 'M12 4v16M12 6.500C10 3.500 5.500 5 6.500 8.500 3.500 9.500 3.500 14 6.500 15c-.500 4 4 5.500 5.500 3M12 6.500c2-3 6.500-1.500 5.500 2 3 1 3 5.500 0 6.500.500 4-4 5.500-5.500 3',
    keep: 'M4 5h16v5H4zM5.500 10v9h13v-9M10 13.500h4', out: 'M4.500 12h15M4.500 6.500h15M4.500 17.500h7'
  });
  /** Each group's own painted box; one of Notion's own pages has the plain one. */
  const ART = ['travel', 'habits', 'training', 'cooking', 'watch', 'goals', 'people', 'tasks', 'meetings', 'lookup', 'freed', 'research', 'few', 'locked'];
  const boxOf = (id) => ART.includes(id) ? id : 'other' + (1 + Math.max(0, S.plan ? S.plan.groups.filter((g) => !ART.includes(g.id)).findIndex((g) => g.id === id) : 0) % 4);
  const art = (id) => h('span', { class: 'art a-' + boxOf(id), 'aria-hidden': 'true' }), lidOf = (id) => 'g-' + boxOf(id);

  /** Where a group stands. */
  function standing(g) {
    if (g.runs.some((r) => ['waiting', 'doing', 'undoing'].includes(r.state))) return 'doing';
    if (g.runs.some((r) => r.state === 'failed')) return 'failed';
    if (g.undecided) return 'decide';
    if (g.ready) return 'ready';
    if (g.runs.length || !g.left) return 'done';
    return g.want === 'out' ? 'out' : 'stays';
  }
  const reading = (g) => !!g.reading && ['waiting', 'doing'].includes(g.reading.state);
  const groupOf = (id) => S.plan && S.plan.groups.find((g) => g.id === id);
  const toDecide = () => S.plan.groups.filter((g) => standing(g) === 'decide');
  const working = (p) => p.groups.some((g) => standing(g) === 'doing' || reading(g));
  const way = (w) => w in WAYS && (HERE.includes(w) || S.plan.can[w]) ? w : S.plan.can.copy ? 'copy' : 'keep';

  let planning = 0, held = false;
  addEventListener('pointerdown', () => { held = true; }, true);
  ['pointerup', 'pointercancel', 'blur'].forEach((k) => addEventListener(k, () => { setTimeout(() => { held = false; }, 60); }, true));
  const later = (uid, ms) => { clearTimeout(planning); planning = setTimeout(() => planRead(uid).catch(() => later(uid, 5000)), ms); };
  async function planRead(uid) {
    clearTimeout(planning);
    const was = S.plan, now = await get('plan', { uid: uid });
    while (held) await new Promise((ok) => setTimeout(ok, 120));   // a button under a finger is not drawn again before it is let go
    if (S.uid !== uid || S.plan !== was) return;
    S.plan = now;
    if (was && S.reshow && JSON.stringify(was) !== JSON.stringify(now)) S.reshow(was);
    const back = was && was.groups.find((g) => g.runs.some((r) => r.state === 'undoing' && !now.groups.some((x) => x.runs.some((y) => y.id === r.id))));
    if (back) toast(back.name + ': undone. You decide on it again.');
    if (working(now)) later(uid, 1200);
  }
  /** What was kept for the way back is not how things are any more. */
  const aged = () => S.trail.forEach((t) => { t.old = true; });
  /** After a choice: the answer is the whole plan again, so nothing on the page has to be worked out twice. */
  async function told(path, body) {
    S.plan = await say(path, Object.assign({ uid: S.uid }, body));
    aged();
    if (working(S.plan)) later(S.uid, 1000);
  }

  function here(imp) {
    const box = h('div', { class: 'desk' });
    const show = () => {
      if (!S.plan) return;
      box.classList.remove('still');   // things settle into place when a page is opened, not each time a number on it changes
      if (S.group && S.group !== 'locked' && !groupOf(S.group)) { S.group = ''; S.page = null; S.trail = []; }
      box.replaceChildren(...(S.over ? over(show) : S.page ? [onePage(imp, show), foot(show)] : S.what ? [forTicked(show)] : S.group === 'locked' ? [lockedGroup(imp, show)] : S.group ? [oneGroup(imp, show), foot(show)] : overview(imp, show)).filter(Boolean));
    };
    S.show = show; S.desk = box;
    S.reshow = (was) => {
      // While Rouh works, only what it says changes: what is being read, ticked or typed stays.
      if (S.page && !S.page.locked) {
        const now = groupOf(S.group), then = was.groups.find((x) => x.id === S.group), part = box.querySelector('.reads');
        if (now && then && reading(then)) { if (!reading(now)) show(); else if (part && S.page.p) part.replaceWith(reader(now, S.page.n, S.page.p.unread, show, S.page.p)); }
        return;
      }
      if (S.over || S.page || S.what || S.group === 'locked') return;
      if (!S.group) { const open = [...box.querySelectorAll('details')].map((d) => d.open); show(); box.classList.add('still'); box.querySelectorAll('details').forEach((d, i) => { if (open[i]) d.open = true; }); return; }
      const g = groupOf(S.group), before = was.groups.find((x) => x.id === S.group), part = box.querySelector('.decide');
      if (!g || !before || !part || JSON.stringify(g) === JSON.stringify(before)) return;
      if (standing(g) !== standing(before) || reading(g) !== reading(before)) show(); else part.replaceWith(decide(imp, g, show));
    };
    if (S.plan) show(); else {
      box.replaceChildren(scene('hall', null, h('h1', { tabindex: '-1', text: many(imp.pages, 'page') + ' from Notion' })));
      planRead(imp.uid).then(show).catch((e) => box.append(h('p', { class: 'wrong', role: 'alert', text: e.message })));
    }
    return box;
  }

  /* ---- going in, and back to the same place ---- */

  /** Go one step in. What was on the screen is kept as it stood, for the way back. */
  function into(change) {
    S.trail.push({ nodes: [...S.desk.childNodes], at: scrollY, group: S.group, page: S.page, what: S.what });
    change(); S.show(); scrollTo(0, 0);
    const head = S.desk.querySelector('h1'); if (head) head.focus({ preventScroll: true });
  }
  function out(steps) {
    let last = null;
    for (let i = 0; i < (steps || 1); i++) last = S.trail.pop() || last;
    if (!last) { S.group = ''; S.page = null; S.what = ''; S.show(); scrollTo(0, 0); return; }
    Object.assign(S, { group: last.group, page: last.page, what: last.what, over: null });
    if (last.old) S.show(); else S.desk.replaceChildren(...last.nodes);
    // A list drawn anew fills a moment later: the place is taken up as soon as it is there.
    const until = Date.now() + 1500, back = () => { scrollTo(0, last.at); if (last.old && Math.abs(scrollY - last.at) > 2 && Date.now() < until) requestAnimationFrame(back); };
    back();
  }
  const backTo = (words, steps) => button('back', [icon('back'), h('span', { text: words })], () => out(steps));

  /* ---- all of it ---- */

  /** The picture every page begins with, and what is written on its wall. */
  const scene = (pic, tools, ...words) => h('header', { class: 'scene s-' + pic }, h('div', { class: 'wall' }, h('div', { class: 'says' }, words), tools));

  function tape(parts) {
    const some = parts.filter(([, n]) => n > 0);
    return h('div', { class: 'tape t' + some.length, role: 'img', 'aria-label': 'Your pages: ' + some.map(([, n, t]) => many(n, 'page') + ' ' + t.toLowerCase()).join(', ') }, some.map(([k, n, t]) => h('div', { class: 'b-' + k, share: n }, h('b', { text: num(n) }), h('span', { text: t }))));
  }

  function overview(imp, show) {
    const gs = S.plan.groups, left = toDecide().length, by = { done: 0, stopped: 0, going: 0, ready: 0, decide: 0, stays: 0 };
    gs.forEach((g) => { by.done += g.there + g.before; by.stopped += g.stopped; by.going += g.ran - g.there - g.stopped; by.ready += g.ready; by.decide += g.undecided; by.stays += g.left - g.ready - g.undecided; });
    const broke = gs.filter((g) => standing(g) === 'failed').length, busy = gs.some((g) => standing(g) === 'doing'), look = imp.counts.faults + imp.counts.parts_gone, begun = gs.some((g) => g.chosen || g.ran);
    const title = broke ? many(broke, 'group') + ' stopped half way' : left ? (begun ? many(left, 'group') + ' left to decide' : 'Decide where ' + many(left, 'group') + (left === 1 ? ' goes' : ' go'))
      : busy ? 'Rouh is putting it in its place' : by.ready ? 'All decided. Look it over, then start' : 'Everything has its place';
    const words = (begun || !left ? '' : many(imp.pages, 'page') + ' came from Notion. ') + (broke ? 'What is done is kept, and it can go on from there.' : busy && !left ? 'You can leave this page, it goes on by itself.'
      : left ? 'Nothing ' + (by.done || by.going ? 'more ' : '') + 'goes into Rouh until you press Start.' : by.ready ? 'Nothing goes into Rouh until you press Start.' : 'You can still choose again for anything that stayed here.');
    const card = (g) => {
      const at = standing(g), now = g.runs.find((r) => r.state !== 'done') || g.runs[0], w = g.want && at !== 'decide' ? g.want : way(g.suggest);
      const line = at === 'doing' ? (now.state === 'undoing' ? 'Undoing it' : now.total ? num(now.done) + ' of ' + num(now.total) : 'Starting') : at === 'failed' ? 'Stopped at ' + num(now.done) + ' of ' + num(now.total)
        : reading(g) ? 'Claude is reading it' : at === 'decide' ? 'Rouh suggests ' + WAYS[w].short : at === 'ready' ? WAYS[w].chosen.replace(/^./, (c) => c.toUpperCase()) : at === 'done' ? [...new Set(g.runs.map((r) => r.title || WAYS[r.want].past))].join(', ') || 'Imported before' : '';
      return h('li', null, button('box c-' + at, [art(g.id), h('span', { class: 'words' }, h('b', { text: g.name }), h('span', { class: 'n', text: at === 'doing' || at === 'failed' ? '' : at === 'done' ? many(g.there + g.before, 'page') : many(g.left || g.pages, 'page') }), line && h('i', { text: line }))], () => into(() => { S.group = g.id; })));
    };
    const lock = h('li', null, button('box c-stays', [art('locked'), h('span', { class: 'words' }, h('b', { text: 'Locked pages' }), h('span', { class: 'n', text: S.plan.locked ? many(S.plan.locked, 'page') : 'None' }))], () => into(() => { S.group = 'locked'; })));
    const list = (at, name, small, more) => { const some = gs.filter((g) => at.includes(standing(g))); return some.length || more ? h('section', null, h('h2', { text: name }), h('ul', { class: small ? 'boxes few' : 'boxes' }, some.map(card), more)) : null; };
    const done = gs.filter((g) => standing(g) === 'done'), whole = h('div', { class: 'after' }, h('p', null, look ? check(imp, look) : h('span', { text: 'All ' + many(imp.counts.files, 'file') + ' of the export arrived.' })), fold('What the lock does, and what it does not', limits()));
    return [scene(!left && !busy && !broke && !by.ready ? 'shelf' : 'hall', h('div', { class: 'tools' }, dots(imp)), h('h1', { tabindex: '-1', text: title }), h('p', { class: 'lede wide_', text: words })),
      tape([['done', by.done, 'In Rouh'], ['stopped', by.stopped, 'Stopped'], ['going', by.going, 'On the way'], ['ready', by.ready, 'Ready'], ['decide', by.decide, 'To decide'], ['stays', by.stays, 'Not in Rouh'], ['locked', S.plan.locked, 'Private']]),
      which(),
      imp.lock_gone && h('p', { class: 'wrong pad', text: 'The lock these pages were put behind was erased in the dream journal, so the locked ones cannot be opened any more. Delete this upload and upload the file again.' }),
      list(['failed'], 'Stopped half way'), list(['doing'], 'Rouh is at work'), list(['decide'], 'To decide'), list(['ready'], 'Ready to start'), list(['stays'], 'Not in Rouh, only on this page', true, lock), list(['out'], 'Left out', true),
      done.length ? h('details', { class: 'finished' }, h('summary', null, h('span', null, h('b', { text: 'In Rouh' }), many(done.reduce((n, g) => n + g.there + g.before, 0), 'page') + ' from ' + many(done.length, 'group')), icon('down', 'fold')), h('ul', { class: 'boxes few' }, done.map(card))) : null,
      whole, foot(show)];
  }

  /** What waits at the foot: the ticked pages, or what is ready to be looked over. */
  function foot(show) {
    S.desk.classList.toggle('ticking', S.ticked.size > 0);
    const n = S.ticked.size, ready = S.plan.groups.reduce((a, g) => a + g.ready, 0);
    if (n) return h('div', { class: 'bar' }, h('b', { text: num(n) + ' ticked' }), button('second', 'Clear', () => { S.ticked.clear(); show(); }), button('main', 'Choose for ' + (n === 1 ? 'it' : 'these'), () => into(() => { S.what = 'ticked'; })));
    if (!ready || S.page) return null;
    return h('div', { class: 'bar' }, h('b', { text: many(ready, 'page') + ' ready' }), button(toDecide().length ? 'second' : 'main', 'Look it over', (e) => work(e.currentTarget, 'Counting', null, async () => { const o = await get('look', { uid: S.uid }); into(() => { S.over = o; }); })));
  }

  /* ---- one group ---- */

  function oneGroup(imp, show) {
    const g = groupOf(S.group), box = h('div', { class: 'group' });
    box.append(h('header', { class: 'lid ' + lidOf(g.id) + (g.pics ? ' more_' : '') }, art(g.id), h('div', null, backTo('All groups'), h('h1', { tabindex: '-1', text: g.name }),
      h('p', { class: 'lede', text: [many(g.pages, 'page'), g.files && many(g.files, 'picture or file', 'pictures and files')].filter(Boolean).join(', ') + (g.why && g.left ? '. ' + g.why : '.') }), g.left ? button('link down_', 'See the pages', () => { const at = box.querySelector('#pages'); if (at) at.scrollIntoView({ block: 'start', behavior: 'smooth' }); }) : '')));
    const prints = h('div', { class: 'prints', 'aria-hidden': 'true' });
    if (g.pics) get('pictures', { uid: imp.uid, topic: g.id }).then((got) => prints.append(...got.ns.map((n) => { const i = h('img', { src: picture(imp, n, true), alt: '', on: { error: () => i.remove() } }); return i; }))).catch(() => {});
    box.append(prints);
    const side = h('div', { class: 'two' }, decide(imp, g, show), h('section', { class: 'pages' }));
    const pages = side.lastChild, there = g.there + g.before, half = g.ran - g.there;
    if (g.left) pages.append(h('h2', { id: 'pages', text: there ? 'Left to place' : 'The pages' }), h('p', { class: 'small', text: (HERE.includes(way(g.want || g.suggest)) ? 'They stay here' : (g.chosen ? 'They go to ' : 'They could go to ') + { Apps: 'Apps', 'Task browser': 'the task browser', Contacts: 'your contacts', Memory: 'Rouh’s memory' }[WAYS[way(g.want || g.suggest)].place]) + ', unless a page says otherwise. Tick the ones you want to send another way.' }), pageList(imp, g, ''));
    if (there) {
      const list = h('div'), d = h('details', { class: 'finished' }, h('summary', null, h('span', null, h('b', { text: 'In Rouh' }), many(there, 'page')), icon('down', 'fold')), list);
      d.addEventListener('toggle', () => { if (d.open && !list.childNodes.length) list.append(pageList(imp, g, '', true)); });
      if (!g.left) d.open = true;
      pages.append(d);
    }
    if (half) pages.append(h('h2', { text: standing(g) === 'failed' ? 'Not finished' : 'On the way' }), pageList(imp, g, '', 'half'));
    box.append(side);
    return box;
  }

  /** What happens to the group, why Rouh thinks so, and the button that decides it. */
  function decide(imp, g, show) {
    const box = h('section', { class: 'decide' });
    g.runs.forEach((r) => box.append(result(g, r, show)));
    if (!g.left) return box;
    const chosen = g.chosen || (g.auto && !g.seen), w = way(g.want || g.suggest), t = WAYS[w], line = errorLine(), c = { pages: g.left - g.own, name: g.name }, rest = g.runs.length ? 'The ' + many(g.left, 'page') + ' left' : '';
    const other = Object.entries(g.fits).map(([f, n]) => [f === 'copy' && g.suggest === 'app' ? 'app' : f, n]).filter(([f]) => f !== w);
    const many_ = other.reduce((n, [, k]) => n + k, 0), takes = g.seen > 0 && !g.chosen && many_ > 0;
    const act = (words, body, path) => { const b = button('main', words, () => work(b, 'Choosing', line, async () => { await told(path || 'choose', body); show(); const at = S.desk.querySelector('.bar'); if (at) at.classList.add('new'); })); return b; };
    const consent = (x) => HERE.includes(x) ? WAYS[x].name : 'Choose this';
    box.append(h('div', { class: 'plan' }, h('p', { class: 'by', text: rest ? rest : chosen ? (g.auto && !g.chosen ? 'For now' : 'You chose') : 'Rouh suggests' }), h('h2', null, icon(t.icon), t.name),
      h('p', { class: 'why' }, g.found && g.found.y && !chosen ? g.found.y : chosen && !g.auto ? t.line + '.' : g.suggest === w && !g.seen ? g.why_way : t.line + '.'),
      takes && h('ul', { class: 'mix', 'aria-label': 'What the pages fit' }, [[w, g.seen - many_], ...other].filter(([, n]) => n > 0).map(([f, n]) => h('li', null, icon(WAYS[f].icon), h('b', { text: num(n) }), WAYS[f].name))),
      g.own ? h('p', { class: 'small', text: many(g.own, 'page') + ' of it ' + (g.own === 1 ? 'goes' : 'go') + ' another way, as you chose. You see ' + (g.own === 1 ? 'it' : 'them') + ' in the list.' }) : '', line,
      h('div', { class: 'acts' }, takes ? [act('Send each page where it fits', { topic: g.id }, 'take'), h('button', { type: 'button', class: 'second', on: { click: (e) => work(e.currentTarget, 'Choosing', line, async () => { await told('choose', { topic: g.id, want: w }); show(); }) } }, 'All of it: ' + t.name.replace(/^./, (x) => x.toLowerCase()))]
        : !chosen ? act(consent(w), { topic: g.id, want: w }) : g.chosen ? button('second', 'Take this choice back', (e) => work(e.currentTarget, 'Changing', line, async () => { await told('choose', { topic: g.id, want: '' }); show(); })) : ''),
      !chosen && !HERE.includes(w) && h('p', { class: 'small', text: ai(w, c.pages) }),
      w === 'keep' && !takes ? '' : h('details', { class: 'exact', open: matchMedia('(min-width: 901px)').matches && !takes }, h('summary', null, takes ? 'What each of these means' : 'Exactly what happens, and where', icon('down', 'fold')),
        takes ? h('div', null, [[w, g.seen - many_], ...other].filter(([, n]) => n > 0).map(([f, n]) => h('div', null, h('h3', null, icon(WAYS[f].icon), WAYS[f].name), facts(f, { pages: n, name: g.name })))) : facts(w, c))));
    const read_ = reader(g, -1, g.unread, show), first = reading(g) || (g.seen && g.found);
    if (read_ && first) box.insertBefore(read_, box.lastChild); else if (read_) box.append(read_);
    const d = h('details', { class: 'others' }, h('summary', null, chosen ? 'Choose something else' : 'Or something else', icon('down', 'fold')));
    d.append(waysOf(w, c, async (x) => { await told('choose', { topic: g.id, want: x }); show(); scrollTo(0, 0); }));
    box.append(d);
    return box;
  }
  /** Said beside every button that puts something where an AI can read it. */
  const ai = (w, n) => 'Nothing happens until you press Start. From then on, Rouh’s AI can ' + (w === 'people' ? 'look these contacts up.' : 'read ' + (n === 1 ? 'this page.' : 'these pages.'));
  const facts = (w, c) => {
    const t = WAYS[w], list = (some) => h('dl', null, some.map(([k, v]) => h('div', null, h('dt', { text: k }), h('dd', { text: v }))));
    return h('div', null, list([['What happens', t.makes(c)], ['Where', typeof t.ends === 'string' ? t.ends : t.ends(c)], ]),
      HERE.includes(w) ? '' : h('details', { class: 'also' }, h('summary', null, 'What stays, how to undo it, and which AI reads it', icon('down', 'fold')), list([['What stays', 'Your pages here, as they are.'], ['To undo it', t.undo], ['Which AI reads it', t.ai]])));
  };

  /** The other ways, each opening to what it means. */
  function waysOf(now, c, choose, would) {
    const ul = h('ul', { class: 'ways' }), line = errorLine();
    ul.append(...[...ROUH.filter((w) => S.plan.can[w]), ...HERE].filter((w) => w !== now).map((w) => {
      const t = WAYS[w], d = h('details', null, h('summary', null, icon(t.icon), h('span', null, h('b', { text: t.name }), h('i', { text: w === would ? 'It would go this way now' : t.line })), icon('down', 'fold')));
      const go = button('main', HERE.includes(w) ? t.name : 'Choose this', () => work(go, 'Choosing', line, () => choose(w)));
      d.append(h('div', null, facts(w, c), h('div', { class: 'acts' }, go), !HERE.includes(w) && h('p', { class: 'small', text: ai(w, c.pages) })));
      return h('li', null, d);
    }));
    return h('div', null, ul, line);
  }

  /** Having the content read by Claude: what was read, what it found, and the press that lets it. */
  function reader(g, under, left, show, page) {
    const box = h('div', { class: 'reads' }), line = errorLine(), r = g.reading, all = under < 0, what = all ? 'these pages' : left === 1 ? 'this page' : 'it and what is inside it';
    if (S.plan.reads === 'no') return '';
    if (reading(g)) {
      box.append(h('span', { class: 'lamp on', 'aria-hidden': 'true' }), h('div', null, h('b', { role: 'status', text: 'Claude is reading. ' + num(r.done) + ' of ' + many(r.total, 'page') }), h('p', { class: 'small', text: 'You can leave, it goes on by itself.' }), h('progress', { max: r.total || 1, value: r.done, 'aria-label': 'Read so far' }),
        button('link', 'Stop', (e) => work(e.currentTarget, 'Stopping', null, async () => { await told('claude-stop', { topic: g.id }); show(); }))));
      return box;
    }
    const told_ = h('div');
    box.append(h('span', { class: 'lamp', 'aria-hidden': 'true' }), told_);
    const ask = (words) => button('second', words, () => {
      const go = button('main', left === 1 ? 'Let Claude read it' : 'Let Claude read ' + num(left) + ' pages', () => work(go, 'Starting', line, async () => { await told('claude', { topic: g.id, under: under }); show(); }));
      const at = box.closest('.decide'); if (at) at.classList.add('asking');
      told_.replaceChildren(h('b', { text: left === 1 ? 'Claude reads this page' : 'Claude reads ' + many(left, 'page') }), h('p', { text: 'Claude is the AI your Rouh works with, on the plan you signed in with, so it costs nothing more. It reads only ' + (left === 1 ? 'this page' : 'these, never the private ones') + ', and what it says stands here and nowhere else.' }), line, h('div', { class: 'acts' }, go, button('second', 'Not now', show)));
    });
    const stopped = r && r.error && (all || r.under === under);
    if (stopped) put(told_, h('b', { text: 'Claude stopped' + (r.done ? ' at ' + num(r.done) + ' of ' + many(r.total, 'page') : ' before it began') }), h('p', { text: r.error }));
    else if (all && g.seen && g.found) put(told_, h('b', { text: left ? 'Claude read ' + num(g.seen) + ' of ' + many(g.seen + left, 'page') : 'Claude read ' + (g.seen === 1 ? 'this page' : 'all ' + many(g.seen, 'page')) }), h('p', { text: g.found.s }));
    else if (all && g.seen) put(told_, h('b', { text: 'Claude read ' + num(g.seen) + ' of ' + many(g.seen + left, 'page') }));
    else if (left) put(told_, h('b', { text: all ? 'Nobody has read these yet' : page && page.read ? 'Nobody has read what is inside it' : 'Nobody has read this yet' }), h('p', { text: 'All of this goes by the titles. Claude can read ' + what + ' and say what ' + (left === 1 ? 'it is' : 'they are') + ' about.' }));
    if (left) put(told_, S.plan.reads === 'yes' ? ask(stopped ? 'Go on reading' : g.seen && all ? 'Have the other ' + num(left) + ' read' : left === 1 ? 'Have it read' : all ? 'Have them read' : 'Have ' + num(left) + ' pages read') : h('p', { class: 'small', text: 'For that, sign in with Claude in Connections. It runs on your own plan.' }));
    return told_.childNodes.length ? box : '';
  }

  /** What came of a run, or how far it is. */
  function result(g, r, show) {
    const t = WAYS[r.want], line = errorLine(), box = h('div', { class: 'result r-' + r.state });
    if (['waiting', 'doing', 'undoing'].includes(r.state)) {
      box.append(h('b', { role: 'status', text: r.state === 'undoing' ? 'Undoing it' : r.total ? num(r.done) + ' of ' + num(r.total) : 'Starting' }), h('progress', { max: r.total || 1, value: r.done, 'aria-label': 'How far it is' }), h('p', { text: r.state === 'undoing' ? t.undo : t.name + '. You can leave, it goes on by itself.' }));
      return box;
    }
    const undo = button('second', 'Undo', () => {
      const go = button('main ends', 'Undo it', () => work(go, 'Undoing', line, async () => { await told('undo', { run: r.id }); show(); }));
      box.replaceChildren(h('b', { text: 'Undo this?' }), h('p', { text: r.undo + ' Your pages here stay, and you decide on them again.' }), line, h('div', { class: 'acts' }, go, button('second', 'Leave it', show)));
    });
    put(box, h('b', null, r.state === 'failed' || (r.want === 'app' && r.title !== 'The app is built') ? '' : icon('check'), r.state === 'failed' ? 'It stopped before the end' : r.title || t.past), h('p', { text: r.state === 'failed' ? r.error : r.said }), r.note && h('p', { class: 'small', text: r.note }), line,
      h('div', { class: 'acts' }, r.state === 'failed' && button('main', 'Go on with it', (e) => work(e.currentTarget, 'Starting', line, async () => { await told('again', { run: r.id }); show(); })),
        r.link && h('a', { class: 'second', href: r.link, target: '_top' }, r.link_name), undo));
    return box;
  }

  /** For some pages alone. */
  function forTicked(show) {
    const ns = [...S.ticked.keys()], all = [...S.ticked.values()], g = groupOf(S.group), pages = all.reduce((a, r) => a + 1 + r.pages, 0), own = all.some((r) => r.want && g && r.want !== g.want);
    const line = errorLine(), choose = async (x) => { await told('choose', { ns: ns, want: x }); S.ticked.clear(); out(); toast(x ? many(pages, 'page') + ' ' + (pages === 1 ? WAYS[x].chosen : WAYS[x].chosen.replace('stays', 'stay')) + '.' : 'With the rest of the group again.'); };
    return h('div', { class: 'some' }, h('header', { class: 'lid ' + lidOf(g.id) }, art(g.id), h('div', null, backTo(S.trail.length && S.trail[S.trail.length - 1].page ? 'Back' : g.name), h('h1', { tabindex: '-1', text: ns.length === 1 ? all[0].title : 'Where do these ' + num(ns.length) + ' go?' }),
      h('p', { class: 'lede', text: 'Only ' + (ns.length === 1 ? 'this one' : 'these') + (pages > ns.length ? ', with the ' + many(pages - ns.length, 'page') + ' inside' : '') + '. The rest of ' + g.name + ' does not change.' }))),
      waysOf('', { pages: pages, name: g.name }, choose, all.length === 1 ? all[0].way : ''), line, own && button('link', 'Do the same as the rest of the group', (e) => work(e.currentTarget, 'Changing', line, () => choose(''))));
  }

  /* ---- its pages ---- */

  function pageList(imp, g, under, taken) {
    const ul = h('ul', { class: 'rows' });
    fillPages(imp, g, ul, { topic: g.id, under: under, taken: taken === 'half' ? 'half' : taken ? '1' : '' }).catch((e) => ul.replaceChildren(h('li', { class: 'none wrong', text: e.message })));
    return ul;
  }
  async function fillPages(imp, g, ul, q, after) {
    const got = await get('pages', Object.assign({ uid: imp.uid, after: after == null ? '' : after }, q));
    if (!got.items.length && after == null) ul.append(h('li', { class: 'none', text: 'No open pages in it.' }));
    let before = '';
    got.items.forEach((r) => { const same = r.before ? r.went + day(r.at) : ''; ul.append(pageRow(imp, g, same && same === before ? Object.assign({}, r, { before: false }) : r, q)); before = same; });
    if (got.next != null) { const li = h('li', { class: 'more-row' }), b = button('second', 'Show more', () => work(b, 'Fetching', null, () => fillPages(imp, g, ul, q, got.next).then(() => li.remove()))); li.append(b); ul.append(li); }
    // One page around everything is opened at once: the group is what is in it.
    if (after == null && got.items.length === 1 && got.items[0].opens && q.under === '') { const inside = h('ul', { class: 'rows in' }); ul.append(h('li', null, inside)); await fillPages(imp, g, inside, Object.assign({}, q, { under: got.items[0].n })); }
  }
  /** What is special about a page there: a contact's or several tasks' own words, and nothing that every row would say. */
  const said = (r) => ['task', 'people'].includes(r.way) && r.gives;
  /** Where a page goes, and what it is there. */
  const goes = (r) => r.went !== undefined ? h('span', { class: 'goes in' }, icon('check'), h('span', null, h('b', { text: (r.went ? WAYS[r.went].place : 'In Rouh') + (r.known || r.before ? ': ' : '') }), r.known ? 'they were there already' : r.before ? 'imported on ' + day(r.at) : ''))
    : h('span', { class: 'goes' + (r.none || HERE.includes(r.way) ? ' stays' : '') }, icon(r.none ? 'keep' : WAYS[r.way].icon), h('span', null, h('b', { text: (r.none ? 'Stays here' : WAYS[r.way].place) + (r.gives ? ': ' : '') }), r.gives ? r.gives.replace(/^(?:A|An|As|It|Somebody|What|Each|Everything|There)\b/, (c) => c.toLowerCase()) : ''));
  function pageRow(imp, g, r, q) {
    const inside = [r.pages && many(r.pages, 'page'), r.files && many(r.files, 'file')].filter(Boolean).join(' and ');
    const tick = h('input', { type: 'checkbox', 'aria-label': 'Tick ' + r.title, on: { change: () => { if (tick.checked) S.ticked.set(r.n, r); else S.ticked.delete(r.n); const f = S.desk.querySelector('.bar'), now = foot(S.show); if (f) f.remove(); if (now) S.desk.append(now); } } });
    tick.checked = S.ticked.has(r.n);
    const words = h('span', { class: 'words' }, h('b', { text: r.title }), r.private ? h('i', { class: 'quiet', text: 'It reads like something private. You can lock it.' }) : r.about ? h('i', { text: r.about }) : '', inside && h('i', { text: inside + ' inside' + (r.where && q.under === '' ? ', in ' + r.where : '') }),
      r.changed && h('i', { text: 'You imported it before. It was changed in Notion since.' }), r.kind === 'folder' || (q.taken ? q.taken === 'half' || (!r.before && !r.known) : r.way === way(g.want || g.suggest) && !r.none && !said(r)) ? '' : goes(r), r.by === 'you' && g.want !== r.want ? h('i', { class: 'mine', text: 'Your choice for this page' }) : '');
    const open = r.kind === 'file' ? h('div', { class: 'open' }, icon('file', 'kind'), words) : button('open', [words, icon('next', 'next')], () => into(() => { S.page = { n: r.n }; }));
    return h('li', { class: 'row' }, q.taken ? '' : h('label', { class: 'tick' }, tick), open);
  }

  /* ---- reading one ---- */

  function onePage(imp, show) {
    const at = S.page, g = groupOf(S.group), box = h('article', { class: 'read' }), last = S.trail[S.trail.length - 1];
    const body = h('div', { class: 'sheet' }, h('p', { class: 'small', text: 'Opening it' }));
    box.append(h('div', { class: 'perch p' + at.n % 3 }, backTo(last && last.page ? last.page.called || 'Back' : g ? g.name : 'Locked pages')), body);
    const go = (n) => into(() => { S.page = { n: n }; });
    const open = async () => {
      const p = at.locked ? await readLocked(imp, at) : await get('read', { uid: imp.uid, n: at.n });
      if (S.page !== at) return;
      at.called = p.title; at.p = p;
      const line = errorLine(), acts = h('div', { class: 'acts' });
      const lockIt = (e) => work(e.currentTarget, 'Locking', line, async () => { await say('lock', { uid: imp.uid, n: p.n }); aged(); await planRead(imp.uid); out(); toast('Locked' + (p.pages ? ', with all inside it' : '') + '.'); });
      if (at.locked && S.state.understands) { /* this round plans, and what is locked stays so */ } else if (at.locked) {
        const b = button('second', 'Take it out of the lock', () => b.replaceWith(h('div', { class: 'sure' }, h('p', { text: 'It and everything inside it come out of the lock. Anybody at a screen where you are signed in can then read them here. Still no AI does, until you press for it.' }), h('div', { class: 'acts' }, sure(), button('second', 'Leave it locked', show)))));
        acts.append(b);
      } else {
        if (!p.ran) put(acts, p.private && button('main', 'Lock it behind your PIN', lockIt), button('second', p.pages ? 'Choose for it and the ' + num(p.pages) + ' inside' : 'Choose for this page', () => { S.ticked.clear(); S.ticked.set(p.n, p); into(() => { S.what = 'ticked'; S.page = null; }); }), !p.private && more_());
        else if (p.link) put(acts, h('a', { class: 'second', href: p.link, target: '_top' }, 'Open it in Rouh'));
        if (p.before) put(acts, button('second', 'Import it again', (e) => work(e.currentTarget, 'Changing', line, async () => { await told('put-back', { ns: [p.n] }); out(); toast('It is with the rest again.'); })));
      }
      function more_() {
        const menu = h('div', { class: 'menu', hidden: true }, button('', 'Lock it behind your PIN', lockIt)), b = button('dots', icon('dots'), () => { menu.hidden = !menu.hidden; b.setAttribute('aria-expanded', String(!menu.hidden)); }, { 'aria-label': 'More for this page', 'aria-expanded': 'false' });
        return h('div', { class: 'more' }, b, menu);
      }
      function sure() { const b = button('main', 'Take it out', () => work(b, 'Opening it', line, async () => { await outOfLock(imp, at.n); aged(); await planRead(imp.uid); out(); toast('Out of the lock. It is in the group Out of the lock.'); })); return b; }
      const text = h('div', { class: 'text' }, p.kind === 'image' ? h('img', { src: picture(imp, p.n), alt: p.title }) : p.table ? sheetOf(p.table) : p.text ? marked(p.text, imp, at.locked ? null : go) : h('p', { class: 'small', text: p.pages ? 'There are no words on it, only the pages inside.' : 'There are no words on it.' }),
        p.more && h('p', { class: 'small', text: 'The rest of it is too long to show here. Nothing of it is lost.' }));
      const whole = button('second', 'Show all of it', () => { text.classList.remove('short'); whole.remove(); });
      body.replaceChildren(h('h1', { tabindex: '-1', text: p.title }), at.locked ? '' : h('div', { class: 'to' }, p.ran ? '' : HERE.includes(p.way) || p.none ? '' : h('span', { text: p.by === 'you' ? 'Goes to' : 'Could go to' }), goes(p), h('p', { text: p.ran ? 'It went there on ' + day(p.at) + '.' : p.by === 'you' ? 'You chose that.' : p.private ? 'It reads like something private, such as health or a diary. You can lock it.' : p.by === 'read' ? p.why_fits + ' That is from reading it' + (p.cut ? ', its beginning only.' : '.') : (p.why_here ? p.why_here + ' ' : '') + 'That is from the titles alone.' })), text);
      // A long page is folded, so that what can be done with it is not screens away.
      const fit = () => { if (text.isConnected && text.scrollHeight > innerHeight * 1.1) { text.classList.add('short'); body.append(whole); } };
      requestAnimationFrame(fit);
      const inside = !at.locked && (p.pages || p.kind === 'folder') ? h('section', { class: 'pages' }, h('h2', { text: 'Inside it' }), pageList(imp, g, p.n, p.ran)) : '';
      box.replaceChildren(h('div', { class: 'two' }, h('div', null, h('div', { class: 'perch p' + p.n % 3 }, box.querySelector('.back')), body), h('div', { class: 'side' }, acts, line, !at.locked && !p.ran && p.unread ? reader(g, p.n, p.unread, show, p) : ''), inside));
    };
    open().catch((e) => body.replaceChildren(h('p', { class: 'wrong', text: e.message })));
    return box;
  }
  const picture = (imp, n, small) => API + 'picture?' + new URLSearchParams(Object.assign({ uid: imp.uid, n: String(n) }, small ? { small: '1' } : {}));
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
      else if ((m = /^(\s*)(?:[-*+]|(\d+)[.)])\s+(?:\[([ xX])\]\s*)?(.*)$/.exec(s))) out.append(inline(h('p', { class: 'li in' + Math.min(4, Math.floor(m[1].replace(/\t/g, '    ').length / 2 / 2)) }, h('span', { class: m[3] == null ? 'dot' : m[3] === ' ' ? 'cb' : 'cb full', 'aria-hidden': 'true' }, m[2] ? m[2] + '.' : m[3] && m[3] !== ' ' ? icon('check') : ''), m[3] && m[3] !== ' ' ? h('span', { class: 'offscreen', text: 'Done: ' }) : ''), m[4]));
      else if ((m = /^>\s?(.*)$/.exec(t))) out.append(inline(h('blockquote'), m[1]));
      else if (/^<\/?(aside|details|summary|br|div)[^>]*>$/i.test(t)) continue;
      else out.append(inline(h('p'), t));
    }
    return out;
  }

  /* ---- the locked ones ---- */

  function lockedGroup(imp, show) {
    return h('div', { class: 'group' }, h('header', { class: 'lid g-locked' }, art('locked'), h('div', null, backTo('All groups'), h('h1', { tabindex: '-1', text: 'Locked pages' }),
      h('p', { class: 'lede', text: 'Their titles speak of therapy, health, relationships, diaries or passwords. No AI reads them. To decide on one, take it out of the lock.' }))), lockedList(imp, show));
  }
  function lockedList(imp, show) {
    const box = h('div', { class: 'pages pad' });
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
      li.append(h('div', { class: 'row' }, button('name_', [r.kind === 'page' || r.kind === 'row' ? '' : icon(r.kind, 'kind'), h('span', null, h('b', { text: r.title }))], () => into(() => { S.page = { n: r.n, locked: r }; })), turn), inside);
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
      S.over = null; S.group = ''; S.page = null; S.trail = []; show(); scrollTo(0, 0);
    }));
    const says = () => { go.replaceChildren(on.size ? 'Start' : 'Nothing is ticked'); go.disabled = !on.size; const n = o.parts.filter((p) => on.has(p.topic + ' ' + p.want)).reduce((a, p) => a + p.goes, 0); total.textContent = many(n, 'page'); does.textContent = n === 1 ? ' goes into Rouh, and also stays here.' : ' go into Rouh, and also stay here as they are.'; };
    const total = h('b'), does = h('span');
    says();
    const rows = o.parts.map((p) => {
      const g = groupOf(p.topic), but = g && g.own && g.want === p.want ? many(g.own, 'page') + ' of this group ' + (g.own === 1 ? 'is' : 'are') + ' not in this, as you chose.' : '';
      const id = p.topic + ' ' + p.want, box = h('input', { type: 'checkbox', 'aria-label': p.name, on: { change: () => { if (box.checked) on.add(id); else on.delete(id); says(); } } });
      box.checked = on.has(id); box.disabled = !p.makes;
      return h('li', null, h('label', { class: 'part' }, box, art(p.topic), h('span', null, h('b', { text: p.name }), h('span', { text: p.said }), (but || p.note) && h('i', { text: [p.note, but].filter(Boolean).join(' ') }))));
    });
    return [scene('van', h('div', { class: 'tools' }), backTo('All groups'), h('h1', { tabindex: '-1', text: 'This happens when you press Start' }), h('p', { class: 'lede' }, total, does)),
      h('div', { class: 'two over' }, h('ul', { class: 'parts' }, rows), h('div', { class: 'side after_' }, h('ul', { class: 'truths' }, [['', 'Rouh’s AI can read what goes in, from then on.'], ['', 'Each one has its own Undo afterwards.'], S.plan.locked && ['', 'The ' + many(S.plan.locked, 'locked page') + ' ' + (S.plan.locked === 1 ? 'is' : 'are') + ' not touched.']].filter(Boolean).map(([i, t]) => h('li', null, i, t))), line)),
      h('div', { class: 'bar go' }, go)];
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
