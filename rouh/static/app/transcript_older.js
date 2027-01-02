/* Rouh's page, the conversation: what was said before the page of it a chat opened on, read back as the reader
 * nears the top, and the line there that says there is more.
 *
 * Part of app/transcript.js until 2 January 2027, which takes what it needs from here and hands on to the other
 * modules the names they take from it. This module runs just before it, and at its top level only makes its own
 * variables: what attaches to the page as it loads is still in app/transcript.js.
 */
import { $, el, scrollerUnsettled } from 'app/helpers.js';
import { cardsUnpark } from 'app/cards.js';
import { findShow } from 'app/search.js';
import { CHATS, forkMarksDraw } from 'app/chats.js';
import { chiefFolds } from 'app/chief.js';
import { drawStored, HOST, keepEnd, transcriptEl } from 'app/transcript.js';
import { mineCame, mineWaits } from 'app/transcript_mine.js';

/* What was said before the page the conversation opened on (23 October 2026).

   The handshake and each switch hand the page the last rows of a chat
   (`TRANSCRIPT_PAGE` in rouh/runtime.py) and a mark for where the rows
   before them end (`older`). Until then nothing older than those forty rows
   could be read back at all. Now, as the reader nears the top, the page
   before is asked for and drawn above what is there, and the reader stays on
   exactly the line they were reading: nothing moves under them. The cards
   come back the way they always did, a page at a time, and one that was
   waiting at the top for its message goes under it once the message is
   drawn (`cardsUnpark`). */
var OLDER = { chat: '', before: '', loading: false, gen: 0,
              //: Each chat's mark as this page last had it, for a chat slid back into view
              //: along a strip of forks with its conversation as it was (`forkResume`).
              marks: /** @type {Record<string, string>} */ ({}) };
//: How near the top, in pixels, the reader is when the page before is asked for.
var OLDER_NEAR = 600;
var OLDER_PAGE = 40;
//: How long after a page of them failed to come it is asked for again, if the reader is still near the top.
var OLDER_AGAIN = 2000;

/** @param {string} chat @param {string} [mark] */
function olderFrom(chat, mark) {
  OLDER.gen++;
  OLDER.chat = chat || '';
  OLDER.before = mark || '';
  OLDER.loading = false;
  if (chat) OLDER.marks[chat] = OLDER.before;
  olderHintSay();
}

/* The line at the top of what is on the screen, while there is more above
   it. Petar, 28 November 2026, of General: it "shouldn't be loaded on screen
   in full. Just the last 40 exchanges, the same ones we load for context.
   Anything more you want to see backwards you can do with continuous scroll
   backwards and a short note 'you can search with cmd+k'". The last forty
   are what a chat opens on (`TRANSCRIPT_PAGE` in rouh/runtime.py, the same
   forty General is sent with, `history_turns`), each page before them comes
   as the reader scrolls up (`olderNear`), and this says so, with search one
   press away. It goes once the beginning of the chat is on the screen. */
function olderHintSay() {
  var t = $('transcript');
  if (!t) return;
  var hint = $('streamHint');
  var on = !!OLDER.before && OLDER.chat === CHATS.active;
  if (!hint) {
    if (!on) return;
    hint = el('p', 'stream-hint', '');
    hint.id = 'streamHint';
    hint.hidden = true;
    hint.appendChild(document.createTextNode('Scroll up for more, or '));
    var go = /** @type {HTMLButtonElement} */ (el('button', 'stream-hint-find', 'search'));
    go.type = 'button';
    go.addEventListener('click', function () { findShow(true); });
    hint.appendChild(go);
    // The keys only where there is a keyboard to press them on.
    if (window.matchMedia && window.matchMedia('(pointer: fine)').matches) {
      var mac = /Mac|iPhone|iPad|iPod/.test(navigator.platform || navigator.userAgent || '');
      hint.appendChild(document.createTextNode(' '));
      hint.appendChild(el('kbd', '', mac ? '\u2318K' : 'Ctrl+K'));
    }
    hint.appendChild(document.createTextNode(' for anything older.'));
    // Above the note that says older messages are coming, which is what
    // everything read back is placed under, so it stays at the very top.
    var older = $('streamOlder');
    t.insertBefore(hint, older && older.parentNode === t ? older : t.firstChild);
  }
  if (hint.hidden === !on) return;
  // Going up or down above the reader: nothing moves under them.
  hint.hidden = !on;
  if (!scrollerUnsettled(t)) keepEnd();
}

// A chat back on the screen as it was left: it goes on from where it had got to.
/** @param {string} chat */
function olderBack(chat) { olderFrom(chat, OLDER.marks[chat] || ''); }

/* A chat the page moved to itself, along a strip of forks, before the server
   has said where what came before it begins (`stripGo` in app/chats.js): it
   goes on from the mark this page had, and a chat it has no mark for yet
   learns it from the server's answer (`olderLearn`), not taking "none" from
   the move. */
/** @param {string} chat */
function olderMoved(chat) {
  OLDER.gen++;
  OLDER.chat = chat || '';
  OLDER.before = (chat && OLDER.marks[chat]) || '';
  OLDER.loading = false;
  olderHintSay();
}

/** @param {string} chat @param {string} [mark] */
function olderLearn(chat, mark) {
  if (chat && mark && OLDER.marks[chat] === undefined && OLDER.chat === chat) olderFrom(chat, mark);
}

function olderNear() {
  var t = transcriptEl();
  if (!t || HOST.el || !OLDER.before || OLDER.loading || scrollerUnsettled(t)) return;
  if (t.scrollTop < OLDER_NEAR) olderLoad();
}

function olderLoad() {
  var chat = OLDER.chat, mark = OLDER.before, gen = OLDER.gen;
  if (!chat || !mark) return;
  OLDER.loading = true;
  fetch('/api/transcript?chat=' + encodeURIComponent(chat) + '&before=' + encodeURIComponent(mark)
        + '&limit=' + OLDER_PAGE, { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) {
      if (!r.ok) throw new Error('the conversation before this answered ' + r.status);
      return r.json();
    })
    .then(function (data) {
      if (gen !== OLDER.gen) return;
      if (chat !== CHATS.active) { OLDER.loading = false; return; }
      var t = transcriptEl();
      if (!t || HOST.el) { OLDER.loading = false; return; }
      var first = /** @type {HTMLElement | null} */ (t.querySelector('.turn'));
      var entries = (data && data.transcript) || [];
      var last = null;
      for (var i = 0; i < entries.length; i++) {
        var drew = drawStored(entries[i], first, last);
        if (drew) last = drew;
      }
      cardsUnpark();
      forkMarksDraw();
      chiefFolds();
      // The reader stays on exactly the line they were reading.
      keepEnd();
      OLDER.before = (data && data.older) || '';
      OLDER.marks[chat] = OLDER.before;
      OLDER.loading = false;
      olderHintSay();
      // A short page that leaves the reader still at the top asks for the one before it.
      olderNear();
      mineCame();
    })
    .catch(function (err) {
      console.warn('rouh:', err && err.message);
      if (gen !== OLDER.gen) return;
      OLDER.loading = false;
      mineWaits('');
      // A reader already at the top makes no more scrolling to ask again with.
      setTimeout(function () { if (gen === OLDER.gen) olderNear(); }, OLDER_AGAIN);
    });
}

export { OLDER, olderBack, olderFrom, olderLearn, olderLoad, olderMoved, olderNear };
