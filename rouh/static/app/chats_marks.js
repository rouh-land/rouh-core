/* Rouh's page, the chats: the marks sub-chats leave in the conversation they came off. Where
 * each stands, what pressing one opens, and finding one by its name. The mark itself is drawn in
 * app/chats.js (`forkMark`).
 *
 * Part of app/chats.js until 2 January 2027, and reached from there still: this module runs just
 * before it, and at its top level only makes its own variables.
 */
import { openTaskThread } from 'app/runs.js';
import { $ } from 'app/helpers.js';
import { T, transcriptEl } from 'app/transcript.js';
import { ADDR } from 'app/address.js';
import { CHATS, FORKS, openChat, forkName, forkIds, cameFromDraw, forkMark } from 'app/chats.js';
import { stripTo, forkAt, forkComeNow } from 'app/chats_strip.js';

/* The marks: one line in this conversation for each fork it has had, after
   the answer it came off. A mark whose place is further back than what is
   drawn waits there, unseen, like the messages around it. */
var MARKS_DRAWN = '';
function forkMarksDraw() {
  var t = transcriptEl();
  if (!t || !ADDR) return;
  if (t === $('transcript')) MARKS_DRAWN = JSON.stringify(FORKS.marks) + ' ' + forkIds().join(' ');
  var old = t.querySelectorAll('.fork-mark');
  for (var i = 0; i < old.length; i++) old[i].remove();
  cameFromDraw(t);
  if (ADDR.front || !FORKS.marks.length) return;
  // Placed by exchange, which is the order the conversation is drawn in,
  // and not by message number: a question edited after later ones were
  // asked writes its new try with the newest numbers in the chat, in its
  // old place. A message carries the number of the exchange it is part of,
  // which is the number of its question, or, read back from before there
  // were exchanges, its own number, which was its exchange's. A message
  // said on this page has only the first: a chat kept as it was along a
  // strip is never read back (`forkPark`), and a fork is only made from a
  // chat with no answer being written, so an exchange begun at or before
  // the point a fork came off was over before it.
  var turns = t.querySelectorAll('.turn[data-msg], .turn[data-root]');
  for (var k = 0; k < FORKS.marks.length; k++) {
    var mk = FORKS.marks[k], ex = Number(mk.ex || mk.at);
    // A fork of a Synapse chat made before anything was said in it came off
    // nothing (`bare`), and its mark is above the first exchange, once
    // that is drawn.
    if (!ex) {
      var older = $('streamOlder');
      if (older && !older.hidden) continue;
      var first = t.querySelector('.turn');
      if (first) t.insertBefore(forkMark(mk), first);
      else t.appendChild(forkMark(mk));
      continue;
    }
    // The message it came off: the last one drawn in its exchange or
    // before it. None means it came off further back than what is drawn.
    var prev = null;
    for (var j = 0; j < turns.length; j++) {
      var n = Number(turns[j].getAttribute('data-root') || turns[j].getAttribute('data-msg'));
      if (n && n <= ex) prev = turns[j];
    }
    if (!prev) continue;
    // Under it and under whatever belongs to it - its cards, the marks
    // before this one - and above whatever was said next, read back or
    // said just now, which has no number on the page yet.
    var next = prev.nextElementSibling;
    while (next && !next.classList.contains('turn') && next !== T.typing) {
      next = next.nextElementSibling;
    }
    var line = forkMark(mk);
    if (next) t.insertBefore(line, next);
    else t.appendChild(line);
  }
}

/* Opening what a mark stands for, the same from the mark and from Find: a task's chat with its page,
   a detached fork as a chat of its own, and any other fork on the right of this chat. */
/** @param {any} mk */
function forkMarkOpen(mk) {
  if (mk.task) { openTaskThread(mk.task); return; }
  if (mk.detached) { openChat(mk.id); return; }
  if (forkAt(mk.id) >= 0) { stripTo(mk.id); return; }
  forkComeNow({ mark: mk });
  openChat(mk.id, undefined, true);
}

/* The side chats around the chat on screen whose names hold these words, for Find in this chat. Petar,
   9 December 2026: "This search should also search in the titles of the forks". Every fork this chat
   has had (its marks), then the other chats of the strip, such as the chat a fork came off or a fork
   of a fork, each once; `open` goes to it as its mark or its strip would.
   @param {string} q @returns {{id: string, name: string, kind: string, open: function(): void}[]} */
function forksNamed(q) {
  var low = String(q || '').trim().toLowerCase();
  /** @type {{id: string, name: string, kind: string, open: function(): void}[]} */
  var out = [];
  if (!low || ADDR.front) return out;
  /** @type {Object<string, boolean>} */
  var seen = {};
  if (CHATS.active) seen[CHATS.active] = true;
  FORKS.marks.forEach(function (/** @type {any} */ mk) {
    if (!mk || !mk.id || seen[mk.id]) return;
    seen[mk.id] = true;
    var name = mk.task ? String(mk.task.number || '') + ' ' + String(mk.task.name || '')
      : (mk.titled || mk.detached) ? String(mk.title || '') : '';
    name = name.trim();
    if (!name || name.toLowerCase().indexOf(low) < 0) return;
    out.push({ id: mk.id, name: name, kind: mk.task ? 'task' : mk.detached ? 'detached' : 'fork',
      open: function () { forkMarkOpen(mk); } });
  });
  FORKS.strip.forEach(function (/** @type {any} */ c, /** @type {number} */ i) {
    if (!c || !c.id || seen[c.id]) return;
    seen[c.id] = true;
    var name = forkName(c.id);
    if (!name || name.toLowerCase().indexOf(low) < 0) return;
    out.push({ id: c.id, name: name, kind: i === 0 ? 'main' : 'fork', open: function () { stripTo(c.id); } });
  });
  return out;
}

export { MARKS_DRAWN, forkMarksDraw, forkMarkOpen, forksNamed };
