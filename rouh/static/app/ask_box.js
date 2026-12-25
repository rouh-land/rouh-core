/* Ask Rouh: one bar over whatever is on the screen, like Spotlight (designs/ask-rouh/).
 *
 * The owner, 25 December 2026, of the Mac's Ask Rouh: "can you use the same keyboard shortcut within the app and
 * web? I feel like this is great addition instead of me going to chats every time", and of its first look: "a nice
 * and beautiful Spotlight-like Design", with no Send, no answer in it and files beside the words: "The only goal
 * here is to get a quick chat going. Immediately after submitting this, it has to switch to that chat."
 *
 * Option+Command+R here (Alt+R off a Mac, or Ctrl+Alt+R) opens the bar. Enter starts a new chat in Chats with the words and
 * the files (`POST /api/ask`, `rouh/mac_ask.py`), and the page goes to it.
 *
 * Outside the chain, like app/newcomer.js, and imported by app.js after it.
 *
 * - **One press, one bar.** While Rouh for Mac runs, macOS gives the key to it and never to this page. In
 *   front of its own Rouh window the app hands the press on, with `RouhAsk.toggle()`; anywhere else its own
 *   bar comes up, and what it sent is gone to here with `RouhAsk.go()`. Cmd+R and Ctrl+R are the reload's
 *   (app/notices.js), which takes no Option or Alt.
 * - **Nothing is lost.** What did not go stays in the bar with why; the bar put away keeps its words and files,
 *   and a reload of the page brings them back (this tab's `sessionStorage`).
 */
import { $ } from 'app/helpers.js';
import { S } from 'app/socket.js';
import { goToAddress, newChatSaying } from 'app/cards.js';
import { dragHasFiles, droppedFiles, pastedName } from 'app/attachments.js';
import { gtFiles } from 'app/feedback.js';
import { notify } from 'app/notices.js';

var MAC = /Mac|iPhone|iPad|iPod/.test(navigator.platform || navigator.userAgent || '');
var KEPT = 'rouh.ask';
var MOST_FILES = 20;
/** The message being sent, or the last one that did not go: the same words and files again are the same message,
 *  so Rouh never has it twice. */
var tried = { id: '', text: '', files: '' };
var sending = false;

/** @param {string} id @returns {any} */
function at(id) { return $(id); }

var dlg = /** @type {HTMLDialogElement} */ (at('rabBar'));
var q = /** @type {HTMLTextAreaElement} */ (at('rabWords'));
var files = gtFiles(at('rabFiles'), { most: MOST_FILES, bare: true, changed: function () { say(''); keep(); requestAnimationFrame(edge); } });

function keep() {
  try { sessionStorage.setItem(KEPT, JSON.stringify({ text: q.value, files: files.kept(), tried: tried })); } catch (err) {}
}

/** One to five lines, then it scrolls. */
function grow() {
  var line = parseFloat(getComputedStyle(q).lineHeight) || 30;
  q.style.height = '0';
  q.style.height = Math.max(line, Math.min(q.scrollHeight, line * 5)) + 'px';
  edge();
}

/** Fades what goes on past an edge: words above, files below. */
function edge() {
  var f = at('rabFiles');
  dlg.classList.toggle('filled', !!q.value || !!files.count());
  q.classList.toggle('more', q.scrollTop > 4);
  f.classList.toggle('more', f.scrollHeight - f.clientHeight - f.scrollTop > 4);
}

/** @param {string} words @param {boolean} [bad] */
function say(words, bad) {
  var p = at('rabSay');
  p.hidden = !words;
  p.className = 'rab-say' + (bad ? ' bad' : '');
  if (p.textContent !== words) p.textContent = words;
}

/** The height a phone's or a tablet's keyboard leaves. */
function room() {
  var v = window.visualViewport;
  if (v) dlg.style.setProperty('--rab-room', Math.round(v.height) + 'px');
}

/* ---------- opening and closing ---------- */

function open() {
  if (dlg.open) return;
  room();
  dlg.showModal();
  grow();
  q.focus();
  q.select();
}

function close() {
  if (!dlg.open) return;
  dlg.classList.remove('over');
  keep();
  dlg.close();
}

function toggle() {
  if (dlg.open) close(); else open();
  return true;
}

/* ---------- sending ---------- */

/** @param {any} body @returns {Promise<{status: number, body: any}>} */
function post(body) {
  var stop = new AbortController(), timer = setTimeout(function () { stop.abort(); }, 45000);
  return fetch('/api/ask', { method: 'POST', credentials: 'same-origin', cache: 'no-store', signal: stop.signal,
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, body: j || {} }; });
    }).finally(function () { clearTimeout(timer); });
}

/** @param {boolean} on */
function busy(on) {
  sending = on;
  dlg.classList.toggle('busy', on);
  q.readOnly = on;
  at('rabTalk').disabled = at('rabAttach').disabled = at('rabPictures').disabled = on;
}

function send() {
  var text = q.value.trim();
  if (sending || (!text && !files.count())) return;
  var broken = files.broken();
  if (broken) { say('Take out ' + broken + ' first.', true); return; }
  busy(true);
  say('');
  // Said only when it takes longer than a moment.
  setTimeout(function () { if (sending) say('Sending…'); }, 600);
  if (files.uploading()) files.whenSettled(go); else go();

  function go() {
    // A file that failed on its way up, or was taken out until nothing was left.
    if (files.broken() || (!text && !files.count())) { busy(false); say(''); if (files.broken()) send(); return; }
    var theirs = files.sent().map(function (/** @type {any} */ f) { return { id: f.id, session_id: f.session }; });
    var names = theirs.map(function (/** @type {any} */ f) { return f.id; }).join(' ');
    if (!tried.id || tried.text !== text || tried.files !== names) {
      var raw = crypto.getRandomValues(new Uint8Array(12));
      tried = { id: 'web-' + Array.from(raw, function (b) { return b.toString(16).padStart(2, '0'); }).join(''), text: text, files: names };
    }
    keep();
    post({ id: tried.id, text: text, files: theirs }).then(function (got) {
      if (got.status === 200 && got.body.path) { went(String(got.body.path), text); return; }
      stayed(String(got.body.error || (got.status === 401 ? 'Your sign-in has run out: reload Rouh.' : 'Rouh is not answering right now.')));
    }, function () {
      stayed(navigator.onLine === false ? 'This device has no internet connection.' : 'Rouh could not be reached.');
    });
  }
}

/** Rouh has it: the bar is empty for the next one, and the page is on the chat. @param {string} path @param {string} text */
function went(path, text) {
  var shown = dlg.open;
  busy(false);
  say('');
  q.value = '';
  files.clear();
  tried = { id: '', text: '', files: '' };
  close();
  keep();
  if (shown) { goToAddress(path); return; }
  // Put away before it went: the page stays where the person is.
  notify('Sent to Rouh', { body: text.slice(0, 120), action: { label: 'Open the chat', run: function () { goToAddress(path); } } });
}

/** @param {string} why */
function stayed(why) {
  busy(false);
  say('Not sent. ' + why + ' Press Enter to try again.', true);
  keep();
  if (!dlg.open) notify('Not sent to Rouh', { tone: 'error', body: why, action: { label: 'Try again', run: open } });
  else q.focus();
}

/** @param {any} list */
function attach(list) {
  if (!sending && list && list.length) files.add(list);
  q.focus();
}

/** A voice conversation in a new chat, once Rouh is connected (a page just opened is not yet). @param {number} [tries] */
function talk(tries) {
  if (newChatSaying('', true)) { setTimeout(function () { at('micBtn').click(); }, 500); return; }
  if ((tries || 0) < 40) setTimeout(function () { talk((tries || 0) + 1); }, 500);
}

/* ---------- the keys ---------- */

/** Option+Command+R on a Mac; elsewhere Alt+R, and Ctrl+Alt+R for when another program has taken Alt+R (the owner,
 *  25 December 2026: "let's use Alt R and Control Alt R as backup"). By the key's place, as Rouh for Mac reads it. Alt Gr says
 *  Ctrl and Alt too on Windows, and writes a letter there: never this, nor where R has no such letter and the
 *  browser says only Ctrl and Alt (a German keyboard). @param {KeyboardEvent} e */
function isKey(e) {
  if (e.code !== 'KeyR' || !e.altKey || e.shiftKey) return false;
  if ((e.getModifierState && e.getModifierState('AltGraph')) || (rightAlt && e.ctrlKey)) return false;
  return MAC ? e.metaKey && !e.ctrlKey : !e.metaKey;
}

/** The right Alt key is down, which is Alt Gr on most of Europe's keyboards. */
var rightAlt = false;
window.addEventListener('keyup', function (e) { if (e.code === 'AltRight') rightAlt = false; }, true);
window.addEventListener('blur', function () { rightAlt = false; });

window.addEventListener('keydown', function (e) {
  if (e.code === 'AltRight') rightAlt = true;
  if (isKey(e)) {
    e.preventDefault();
    e.stopImmediatePropagation();
    if (!e.repeat) toggle();
    return;
  }
  if (!dlg.open || e.isComposing) return;
  if (e.key === 'Escape') {
    // Only the bar: the same key would stop an answer in the chat behind it.
    e.preventDefault();
    e.stopImmediatePropagation();
    close();
  }
}, true);

// The key pressed inside a page on the canvas, which is a frame of its own (`rouh/pages.py`, ASK_KEY_MESSAGE).
window.addEventListener('message', function (e) {
  if (!e.data || e.data.type !== 'rouh-page-askkey') return;
  var ours = Array.from(document.querySelectorAll('iframe')).some(function (f) { return f.contentWindow === e.source; });
  if (ours) toggle();
});

/** Files pasted into the bar, or null when it is words. A picture copied from a web page brings its address
 *  along, a file copied in the Mac's Finder its name or its path; a spreadsheet's cells bring a picture of
 *  themselves. @param {DataTransfer | null} dt */
function pasted(dt) {
  if (!dt) return null;
  var got = Array.from(dt.items || []).filter(function (i) { return i.kind === 'file'; })
    .map(function (i) { return i.getAsFile(); }).filter(Boolean);
  var text = dt.getData('text/plain').trim();
  var named = got.map(function (f) { return /** @type {File} */ (f).name.normalize(); });
  // The words are only what the files are called.
  var names = text.split(/[\r\n]+/).every(function (l) { return named.indexOf(l.trim().normalize().replace(/^.*[/\\]/, '')) >= 0; });
  return got.length && (!text || names || /^https?:\S+$/.test(text)) ? got.map(function (f) { return pastedName(/** @type {File} */ (f)); }) : null;
}

(function wire() {
  q.addEventListener('input', function () { grow(); say(''); keep(); });
  q.addEventListener('scroll', edge);
  at('rabFiles').addEventListener('scroll', edge);
  q.addEventListener('keydown', function (/** @type {KeyboardEvent} */ e) {
    if (e.key !== 'Enter' || e.shiftKey || e.isComposing) return;
    e.preventDefault();
    if (!e.repeat) send();
  });
  // Neither the paste nor the drop goes on to the chat behind the bar (app/attachments.js).
  dlg.addEventListener('paste', function (e) {
    e.stopPropagation();
    var got = pasted(e.clipboardData);
    if (got) { e.preventDefault(); attach(got); }
  });
  dlg.addEventListener('dragenter', function (e) { e.stopPropagation(); });
  dlg.addEventListener('dragover', function (e) {
    if (!dragHasFiles(e)) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
    dlg.classList.add('over');
  });
  dlg.addEventListener('dragleave', function (e) {
    if (!e.relatedTarget || !dlg.contains(/** @type {Node} */ (e.relatedTarget))) dlg.classList.remove('over');
  });
  dlg.addEventListener('drop', function (e) {
    dlg.classList.remove('over');
    if (!dragHasFiles(e)) return;
    e.preventDefault();
    e.stopPropagation();
    attach(droppedFiles(e.dataTransfer));
  });
  [['rabAttach', 'rabPickFiles'], ['rabPictures', 'rabPickPictures']].forEach(function (pair) {
    var input = at(pair[1]);
    at(pair[0]).addEventListener('click', function () { input.click(); });
    input.addEventListener('change', function () { attach(Array.from(input.files)); input.value = ''; });
    // Closing the window for choosing is not Escape in the bar.
    input.addEventListener('cancel', function (/** @type {Event} */ e) { e.stopPropagation(); q.focus(); });
  });
  at('rabTalk').addEventListener('click', function () { close(); talk(); });
  if (window.visualViewport) window.visualViewport.addEventListener('resize', room);
  dlg.addEventListener('cancel', function (e) { if (e.target === dlg) { e.preventDefault(); close(); } });
  dlg.addEventListener('mousedown', function (e) { if (e.target === dlg) { e.preventDefault(); close(); } });

  try {
    var had = JSON.parse(sessionStorage.getItem(KEPT) || 'null');
    if (had && typeof had.text === 'string') {
      q.value = had.text;
      files.restore(had.files || []);
      if (had.tried) tried = had.tried;
    }
  } catch (err) {}
  window.RouhAsk = {
    toggle: toggle,
    // Rouh for Mac's own bar sent it: this page goes to the chat, or says it cannot yet and is opened on it.
    go: function (path) { return !!S.ws && S.ws.readyState === 1 && goToAddress(path); }
  };
  // Rouh for Mac's microphone in its menu opens Rouh here to talk. Until 25 December 2026 nothing read this, so
  // it only opened Rouh.
  var asked = new URLSearchParams(location.search);
  if (asked.get('voice') === '1') {
    asked.delete('voice');
    history.replaceState(history.state, '', location.pathname + (asked.toString() ? '?' + asked : '') + location.hash);
    talk();
  }
  // Words ready to send, from another page of the person's own, such as an item of rouh.land's launch room
  // ("Talk to Rouh about this"): put in the bar for them to read, change and send. Never sent from here.
  var ready = (asked.get('ask') || '').trim().slice(0, 600);
  if (ready) {
    asked.delete('ask');
    history.replaceState(history.state, '', location.pathname + (asked.toString() ? '?' + asked : '') + location.hash);
    q.value = ready;
    keep();
    open();
  }
}());
