/* Ask Rouh: one bar over whatever is on the screen (designs/ask-rouh/).
 *
 * The owner, 25 December 2026, of the Mac's Ask Rouh: "can you use the same keyboard shortcut within the
 * app and web? I feel like this is great addition instead of me going to chats every time". Option+Command+R
 * here (Ctrl+Alt+R off a Mac) opens the bar; what is typed starts a new chat in Chats (`POST /api/ask`,
 * `rouh/mac_ask.py`), its answer is written under the bar, and Return again opens the chat.
 *
 * Outside the chain, like app/newcomer.js, and imported by app.js after it.
 *
 * - **One press, one bar.** While Rouh for Mac runs, macOS gives the key to it and never to this page. In
 *   front of its own Rouh window the app hands the press on, with `RouhAsk.toggle()`; anywhere else its own
 *   bar comes up. Cmd+R and Ctrl+R are the reload's (app/notices.js), which takes no Option or Alt.
 * - **No words are lost.** What did not go stays in the bar with why; the bar put away keeps what it held,
 *   and a reload of the page brings it back (this tab's `sessionStorage`).
 * - **Put away early,** the answer comes as a notice with the way to the chat.
 */
import { $ } from 'app/helpers.js';
import { goToAddress, newChatSaying } from 'app/cards.js';
import { notify } from 'app/notices.js';
import { chShow } from 'app/chathome.js';

/** @typedef {{ id: string, text: string, stage: 'draft'|'sending'|'answering'|'needs'|'answered'|'failed',
 *              answer: string, more: boolean, why: string, path: string }} Ask */

var MAC = /Mac|iPhone|iPad|iPod/.test(navigator.platform || navigator.userAgent || '');
var KEPT = 'rouh.ask';
/** @type {Ask} */
var now = blank();
/** The one before, for Last question. @type {Ask | null} */
var last = null;
/** The asks being followed, by id. @type {Record<string, boolean>} */
var following = {};
var sentAt = 0;

/** @param {string} [text] @returns {Ask} */
function blank(text) {
  var raw = crypto.getRandomValues(new Uint8Array(12));
  return { id: 'web-' + Array.from(raw, function (b) { return b.toString(16).padStart(2, '0'); }).join(''),
    text: text || '', stage: 'draft', answer: '', more: false, why: '', path: '' };
}

function keep() {
  try { sessionStorage.setItem(KEPT, JSON.stringify({ now: now, last: last })); } catch (err) {}
}

/** @param {string} id @returns {any} */
function at(id) { return $(id); }

function box() { return /** @type {HTMLDialogElement} */ (at('rabBar')); }

/* ---------- drawing ---------- */

function grow() {
  var q = at('rabWords'), line = parseFloat(getComputedStyle(q).lineHeight) || 28;
  q.style.height = '0';
  q.style.height = Math.max(line, Math.min(q.scrollHeight, line * 5)) + 'px';
}

/** Whether the bar still says what was sent, so Return is about that and not a new question. */
function same() { return now.stage !== 'draft' && at('rabWords').value.trim() === now.text; }

/** What the one main button does now: '' while there is nothing for it to do. */
function mainSays() {
  if (now.stage === 'draft') return now.why ? 'Try again' : '';
  return now.path ? 'Open the chat' : '';
}

function draw() {
  var dlg = box(), words = at('rabWords').value.trim();
  var said = same() || (now.stage === 'draft' && !!now.why && words === now.text);
  var busy = !!now.id && (now.stage === 'sending' || now.stage === 'answering');
  dlg.classList.toggle('typed', !!words);
  dlg.classList.toggle('busy', busy);
  // What was sent stays under other words typed over it, until those are sent.
  var card = now.stage !== 'draft' || said;
  dlg.classList.toggle('changed', card && !said && !!words);
  at('rabSend').hidden = !words;
  at('rabSend').classList.toggle('away', said);
  at('rabLast').hidden = !last;
  at('rabCard').hidden = !card;
  if (!card) return;
  var say = now.stage === 'sending' ? 'Sending…' : now.stage === 'answering' ? 'Rouh is answering'
    : now.stage === 'needs' ? 'Rouh needs an answer from you.'
      : now.stage === 'failed' ? 'Rouh could not answer. ' + now.why
        : now.stage === 'draft' ? 'Not sent. ' + now.why : now.more ? 'There is more.' : '';
  var state = at('rabState');
  if (state.textContent !== say) state.textContent = say;
  state.className = 'rab-state' + (now.stage === 'failed' || now.stage === 'draft' ? ' bad' : now.stage === 'needs' ? ' needs' : '');
  var answer = at('rabAnswer');
  if (answer.textContent !== now.answer) answer.textContent = now.answer;
  answer.hidden = !now.answer;
  at('rabMainSays').textContent = mainSays();
  at('rabMain').hidden = !mainSays();
  // A line of answer and its button share one row; anything longer has the row above to itself.
  at('rabCard').classList.toggle('short', !!now.answer && !say && now.answer.length < 70 && now.answer.indexOf('\n') < 0);
  edges();
}

/** Fades the edge the answer or the question goes on past. */
function edges() {
  var a = at('rabAnswer'), q = at('rabWords');
  a.classList.toggle('more', a.scrollHeight - a.scrollTop - a.clientHeight > 4);
  q.classList.toggle('more', q.scrollTop > 4);
}

/** The height a phone's or a tablet's keyboard leaves. */
function room() {
  var v = window.visualViewport;
  if (v) box().style.setProperty('--rab-room', Math.round(v.height) + 'px');
}

/* ---------- opening and closing ---------- */

function open() {
  var dlg = box();
  if (dlg.open) return;
  at('rabWords').value = now.text;
  room();
  dlg.showModal();
  draw();
  grow();
  at('rabWords').focus();
  at('rabWords').select();
}

function close() {
  var dlg = box();
  if (!dlg.open) return;
  var words = at('rabWords').value;
  if (!same()) {
    // Typed and not sent: kept for the next time it opens.
    if (now.stage !== 'draft') { last = now; now = blank(words); }
    else if (words.trim() !== now.text) now = blank(words);
  } else if (now.stage === 'answered' || now.stage === 'failed') {
    // Read: the next time, the bar is ready for the next question.
    last = now;
    now = blank();
  }
  keep();
  dlg.close();
}

function toggle() {
  if (box().open) close(); else open();
  return true;
}

/* ---------- asking ---------- */

/** @param {string} method @param {string} path @param {any} [body] @returns {Promise<{status: number, body: any}>} */
function call(method, path, body) {
  var stop = new AbortController(), timer = setTimeout(function () { stop.abort(); }, 45000);
  return fetch(path, { method: method, credentials: 'same-origin', cache: 'no-store', signal: stop.signal,
    headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined })
    .then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, body: j || {} }; });
    }).finally(function () { clearTimeout(timer); });
}

function send() {
  var words = at('rabWords').value.trim();
  if (!words) return;
  if (now.stage !== 'draft') last = now;
  // The same words sent again are the same message, so Rouh never asks it twice.
  /** @type {Ask} */
  var r = now.stage === 'draft' && now.text === words ? now : blank(words);
  r.stage = 'sending';
  r.why = '';
  now = r;
  sentAt = Date.now();
  keep();
  draw();
  call('POST', '/api/ask', { id: r.id, text: words }).then(function (got) {
    if (got.status !== 200 || !got.body.path) {
      r.stage = 'draft';
      r.why = String(got.body.error || (got.status === 401 ? 'Your sign-in has run out: reload Rouh.'
        : 'Rouh is not answering right now.'));
    } else { r.stage = 'answering'; r.path = String(got.body.path); }
  }, function () {
    r.stage = 'draft';
    r.why = navigator.onLine === false ? 'This device has no internet connection.' : 'Rouh could not be reached.';
  }).then(function () {
    moved(r);
    if (r.stage === 'answering') follow(r); else over(r);
  });
}

/** @param {Ask} r */
function moved(r) {
  keep();
  if (r === now && box().open) draw();
}

/** Asks how the answer stands until it is over: quickly at first. @param {Ask} r */
function follow(r) {
  if (following[r.id]) return;
  following[r.id] = true;
  var began = Date.now();
  (function next() {
    var age = Date.now() - began;
    setTimeout(function () {
      call('GET', '/api/ask/' + r.id).then(function (got) {
        var b = got.body, was = r.stage;
        if (got.status === 404) { r.stage = 'failed'; r.why = String(b.error || 'Rouh no longer has this message.'); }
        else if (got.status === 200 && b.state) {
          r.stage = b.state === 'lost' ? 'draft' : b.state;
          r.answer = String(b.answer || '');
          r.more = !!b.more;
          r.why = String(b.why || '');
          r.path = String(b.path || r.path);
        }
        moved(r);
        if (r.stage !== was && r.stage !== 'answering') over(r);
      }, function () {}).then(function () {
        if (r.stage === 'answering' || r.stage === 'needs') next(); else delete following[r.id];
      });
    }, age < 90000 ? 1000 : age < 900000 ? 4000 : 20000);
  }());
}

/** It is over, or needs the person: seen in the bar, or said as a notice when the bar is away. @param {Ask} r */
function over(r) {
  if (box().open && r === now) return;
  if (r.stage === 'draft') { notify('Not sent to Rouh', { tone: 'error', body: '“' + r.text.slice(0, 120) + '” ' + r.why, action: { label: 'Try again', run: function () { now = r; open(); } } }); return; }
  notify(r.stage === 'answered' ? 'Rouh answered “' + r.text.slice(0, 60) + '”' : r.stage === 'needs' ? 'Rouh needs an answer from you' : 'Rouh could not answer',
    { body: (r.stage === 'answered' ? r.answer : r.stage === 'needs' ? r.text : r.why).slice(0, 240), lasting: true,
      action: { label: 'Open the chat', run: function () { goToAddress(r.path); } } });
}

function main() {
  // The Return that sent it, pressed twice by a quick hand, is not a wish to leave.
  if (Date.now() - sentAt < 500) return;
  if (now.stage === 'draft') { send(); return; }
  if (!now.path) return;
  var path = now.path;
  if (now.stage !== 'answering' && now.stage !== 'needs') { last = now; now = blank(); } else { delete following[now.id]; last = now; now = blank(); }
  at('rabWords').value = now.text;
  keep();
  box().close();
  goToAddress(path);
}

/** A voice conversation in a new chat, once Rouh is connected (a page just opened is not yet). @param {number} [tries] */
function talk(tries) {
  if (newChatSaying('', true)) { setTimeout(function () { at('micBtn').click(); }, 500); return; }
  if ((tries || 0) < 40) setTimeout(function () { talk((tries || 0) + 1); }, 500);
}

/* ---------- the keys ---------- */

/** Option+Command+R on a Mac, Ctrl+Alt+R elsewhere, by the key's place, as Rouh for Mac reads it. Alt Gr says
 *  Ctrl and Alt too on Windows, and writes a letter there: never this. @param {KeyboardEvent} e */
function isKey(e) {
  if (e.code !== 'KeyR' || !e.altKey || e.shiftKey) return false;
  if (e.getModifierState && e.getModifierState('AltGraph')) return false;
  return MAC ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey;
}

window.addEventListener('keydown', function (e) {
  if (isKey(e)) {
    e.preventDefault();
    e.stopImmediatePropagation();
    if (!e.repeat) toggle();
    return;
  }
  if (!box().open || e.isComposing) return;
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

(function wire() {
  var dlg = box(), q = at('rabWords');
  q.addEventListener('input', function () { grow(); draw(); });
  q.addEventListener('keydown', function (/** @type {KeyboardEvent} */ e) {
    if (e.key !== 'Enter' || e.shiftKey || e.isComposing) return;
    e.preventDefault();
    if (e.repeat) return;
    if (same()) main(); else send();
  });
  at('rabSend').addEventListener('click', send);
  at('rabMain').addEventListener('click', main);
  at('rabLast').addEventListener('click', function () {
    if (!last) return;
    now = last;
    last = null;
    q.value = now.text;
    grow();
    draw();
    q.focus();
  });
  at('rabChats').addEventListener('click', function () { close(); chShow(); });
  at('rabTalk').addEventListener('click', function () { close(); talk(); });
  q.addEventListener('scroll', edges);
  at('rabAnswer').addEventListener('scroll', edges);
  if (window.visualViewport) window.visualViewport.addEventListener('resize', room);
  dlg.addEventListener('cancel', function (e) { e.preventDefault(); close(); });
  dlg.addEventListener('click', function (e) { if (e.target === dlg) close(); });

  try {
    var had = JSON.parse(sessionStorage.getItem(KEPT) || 'null');
    if (had && had.now) { now = had.now; last = had.last || null; }
  } catch (err) {}
  if (now.stage === 'sending') { now.stage = 'draft'; now.why = 'The page was reloaded before this was sent.'; }
  if (now.stage === 'answering' || now.stage === 'needs') follow(now);
  window.RouhAsk = { toggle: toggle };
  // Rouh for Mac's microphone (its menu, and its own bar) opens Rouh here to talk. Until 25 December 2026
  // nothing read this, so it only opened Rouh.
  var asked = new URLSearchParams(location.search);
  if (asked.get('voice') === '1') {
    asked.delete('voice');
    history.replaceState(history.state, '', location.pathname + (asked.toString() ? '?' + asked : '') + location.hash);
    talk();
  }
}());
