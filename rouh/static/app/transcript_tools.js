/* Rouh's page, the conversation: the calls of an answer - a call starting, changing and ending, one read back from
 * the history, a card in its place under the call that drew it - and the question a call stops to ask.
 *
 * Part of app/transcript.js until 2 January 2027, which takes what it needs from here and hands on to the other
 * modules the names they take from it. This module runs just before it, and at its top level only makes its own
 * variables: what attaches to the page as it loads is still in app/transcript.js.
 */
import { el } from 'app/helpers.js';
import { S, send } from 'app/socket.js';
import { callSay, liveAsked, stepsCalled, stepsFit } from 'app/steps.js';
import { addPart, deltasNow, ensureAssistant, heldSettle, placeSign, scrollDown, segOver, T, transcriptEl } from 'app/transcript.js';

var toolEls = {};

function toolsRow(turnId) {
  var a = ensureAssistant(turnId);
  if (!a.tools) {
    a.tools = el('div', 'tools');
    addPart(a, a.tools);
    // Words written after this go below it, not into the words above.
    segOver(a);
  }
  return a.tools;
}

/* A card in the answer that drew it.

   Petar, 5 October 2026 (fr_6b1852e8f32e): "when I chat, I first get a card
   then the explanation streams but it streams above the card", and "when I
   refresh the chat, somehow the card goes above the text answer". The card
   was put after the whole of Rouh's bubble, and the words written after it
   went on growing inside that bubble, above it; read back, it was placed by
   the message it came after, which the words could be either side of. His
   rule since: everything in the order it came, and the same after a reload.

   So a card drawn while an answer is being written is a part of that answer,
   like a row of tool lines: under the line of the call that drew it, with
   whatever is written or called after it below it. Read back it is put in
   the same place by the same means: `call` is the call it sits under, and
   `row` the stored message it came after, for a card with no call to go by.
   Says whether it found a place in an answer; when it did not, the card goes
   where it always went, between messages. */
function cardInAnswer(slot, call, row, at) {
  var host = transcriptEl();
  if (!host) return false;
  var after = null, turn = null;
  if (call) {
    var chips = host.querySelectorAll('.turn.assistant .tool[data-call="' + CSS.escape(String(call)) + '"]');
    after = chips.length ? chips[chips.length - 1] : null;
  }
  if (!after && row != null) {
    turn = host.querySelector('.turn.assistant[data-msg="' + Number(row) + '"], ' +
                              '.turn.assistant[data-msgs~="' + Number(row) + '"]');
    // The last thing that row drew: its words or a line of its calls.
    var kids = turn ? turn.children : [];
    for (var i = 0; i < kids.length; i++) {
      var kid = kids[i];
      if (kid.classList.contains('tools')) {
        for (var k = 0; k < kid.children.length; k++) {
          var r = kid.children[k].__row;
          if (r != null && Number(r) <= Number(row)) after = kid.children[k];
        }
      } else if (kid.__row != null && Number(kid.__row) <= Number(row)) {
        after = kid;
      }
    }
  }
  if (!after) return false;
  slot.__place = { call: call || null, row: row, at: at };
  slot.__at = at;
  if (after.classList.contains('tool')) {
    // Lines started after the card are below it, in a row of their own.
    var line = after.parentNode;
    if (after.nextSibling) {
      var rest = el('div', 'tools');
      while (after.nextSibling) rest.appendChild(after.nextSibling);
      line.parentNode.insertBefore(rest, line.nextSibling);
    }
    after = line;
  }
  // After any card already under the same place that was put there first.
  var at_ = after.nextSibling;
  while (at_ && at_.nodeType === 1 && at_.classList.contains('card-slot') &&
         !(at != null && at_.__at != null && Number(at_.__at) > Number(at))) {
    at_ = at_.nextSibling;
  }
  after.parentNode.insertBefore(slot, at_);
  return true;
}

/* The same, for a card arriving now, while the answer it belongs to is
   being written: at the end of it, under the call that drew it, and the
   next words and the next lines start again below it. */
function cardInLiveAnswer(slot, call) {
  var a = T.assistant, host = transcriptEl();
  if (!a || !host || a.turn.parentNode !== host) return false;
  var at = Date.now() / 1000;
  if (!(call && a.turn.querySelector('.tool[data-call="' + CSS.escape(String(call)) + '"]') &&
        cardInAnswer(slot, call, null, at))) {
    slot.__place = { call: null, row: null, at: at };
    slot.__at = at;
    addPart(a, slot);
  }
  segOver(a);
  a.tools = null;
  return true;
}

/** @param {import('./protocol').FromServer<'tool_start'>} m */
function onToolStart(m) {
  deltasNow();
  // The words before it are settled by it: the lines said for this step go with its calls, the rest is the reply.
  var seg = T.assistant && T.assistant.seg;
  if (seg) heldSettle(seg, m.plan || []);
  var row = toolsRow(m.turn_id);
  var rec = toolChip(m);
  row.appendChild(rec.chip);
  toolEls[m.id || m.name] = rec;
  if (!m.setup) stepsCalled(T.assistant.turn, m.plan || [], rec);
  // One more of Rouh's own calls open. A turn with one of these running
  // can go a long time with nothing else arriving, and it is still running.
  S.tools++;
  // Rouh is still at work while the tool runs: the sign goes after it.
  placeSign(S.busy ? 'thinking' : null);
}

/* A call read back out of the chat's history, as it was left live
   (`memory.Memory.note_tool`): what `tool_start` made it, what
   `tool_update` gave it and what `tool_end` said. One whose call never
   ended - the turn was stopped, or the server went away under it - is not
   running, because nothing is: it says it did not finish. */
/** @param {any} line @returns {any} */
function storedTool(line) {
  var rec = toolChip(line);
  var ended = !!line.done;
  rec.done = true;
  rec.ok = ended && line.ok !== false;
  rec.summary = ended ? (line.summary || '') : 'did not finish';
  rec.results = Array.isArray(line.results) ? line.results : [];
  rec.output = line.output == null ? null : String(line.output);
  callSay(rec);
  return rec;
}

/* One call: what its messages said, and its place among the answer's words. The place is empty: what the call did is
   in the answer's closed line (app/steps.js), and here stand only the card it drew, its question and the run it
   started. */
/** @param {any} m @returns {any} */
function toolChip(m) {
  var chip = el('div', 'tool');
  // Which call it is, which is what a card the call drew is placed under.
  if (m.id || m.name) chip.setAttribute('data-call', String(m.id || m.name));
  var rec = { id: String(m.id || m.name || ''), chip: chip, name: m.name || '', plain: m.plain || m.name || 'Using a tool', input: m.input, line: '',
              done: false, ok: true, summary: '', results: [], output: null };
  callSay(rec);
  return rec;
}

/* ---------- a tool that has to be asked about ----------

   A named tool stops before it runs and the person is asked (permissions.py
   on the server). It arrives as one message with the question and its two
   answers on it, and it is drawn under the turn it belongs to, where the
   tool chips are, because that is where the person is already looking.

   On the orb the same call goes red and dashed and says NEEDS YOU, which is
   the one thing on the orb that must never be left alone. Two pictures of
   one piece of work, not two pieces of work. */

var asks = {};

/** @param {import('./protocol').FromServer<'permission_ask'>} m */
function onPermissionAsk(m) {
  var row = toolsRow(m.turn_id);
  var box = el('div', 'ask');
  box.setAttribute('data-ask', m.id || '');
  box.appendChild(el('div', 'ask-q', m.question || 'May I do that?'));
  if (m.why) box.appendChild(el('p', 'ask-why', m.why));
  if (m.detail && m.name === 'run_command') {
    // The words above say what it does; the command itself is there for whoever wants it.
    var whole = el('details', 'ask-whole');
    whole.appendChild(el('summary', '', 'The command'));
    whole.appendChild(el('pre', '', m.detail));
    box.appendChild(whole);
  } else if (m.detail) {
    box.appendChild(el('div', 'ask-detail', m.detail));
  }

  var buttons = el('div', 'ask-buttons');
  var yes = el('button', 'ask-yes', 'Allow');
  var no = el('button', 'ask-no', 'Not now');
  yes.type = no.type = 'button';
  function answer(allow) {
    // Both buttons off at once: a second press while the first is in flight
    // is a second answer to a question that has already been answered.
    yes.disabled = no.disabled = true;
    send({ type: 'permission_answer', id: m.id, allow: allow });
  }
  yes.addEventListener('click', function () { answer(true); });
  no.addEventListener('click', function () { answer(false); });
  buttons.appendChild(yes);
  buttons.appendChild(no);
  box.appendChild(buttons);

  row.appendChild(box);
  asks[m.id] = { box: box, yes: yes, no: no };
  liveAsked(Object.keys(asks).length);
  scrollDown();
}

/** @param {Partial<import('./protocol').FromServer<'permission_done'>> & {gone?: boolean}} m a permission_done, or a permission_gone said as one */
function onPermissionDone(m) {
  var rec = asks[m.id];
  if (!rec) return;
  delete asks[m.id];
  liveAsked(Object.keys(asks).length);
  rec.yes.disabled = rec.no.disabled = true;
  var allowed = m.answer === 'allow';
  rec.box.classList.add(allowed ? 'ask-allowed' : 'ask-refused');
  // Answered, why it was asked is over, and the command is with the call, in the answer's closed line.
  var why = rec.box.querySelector('.ask-why');
  if (why) why.remove();
  var whole = rec.box.querySelector('.ask-whole');
  if (whole) whole.remove();
  var said = allowed ? 'Allowed.'
    : m.timed_out ? 'Nobody answered. ' + (m.undone || 'It was not done.')
      : m.gone ? 'Already answered.' : m.undone || 'Not done.';
  var note = el('div', 'ask-said', said);
  rec.box.replaceChild(note, rec.box.lastChild);
  scrollDown();
}

// One of Anthropic's own calls has been sent its whole input.
/** @param {import('./protocol').FromServer<'tool_update'>} m */
function onToolUpdate(m) {
  var rec = toolEls[m.id || m.name];
  if (!rec || m.input == null) return;
  rec.input = m.input;
  // A web call of Luna's is only known to have read a page rather than
  // searched once it is done, and its line takes the name it turned out to
  // have (PROTOCOL.md, tool_update). Claude's calls never change theirs.
  if (m.name && m.name !== rec.name) {
    rec.name = m.name;
  }
  callSay(rec);
  stepsAgain(rec);
}

/** The closed line, drawn again when it is open and one of its calls changed. @param {any} rec */
function stepsAgain(rec) {
  var turn = rec.chip.closest('.turn');
  if (turn && turn.querySelector(':scope > .did.open')) stepsFit(turn);
}

/** @param {import('./protocol').FromServer<'tool_end'>} m */
function onToolEnd(m) {
  if (S.tools > 0) S.tools--;
  var rec = toolEls[m.id || m.name];
  if (!rec) return;
  rec.done = true;
  rec.ok = m.ok !== false;
  rec.summary = m.summary || '';
  rec.results = Array.isArray(m.results) ? m.results : [];
  rec.output = m.output == null ? null : String(m.output);
  callSay(rec);
  stepsAgain(rec);
  scrollDown();
}

export { cardInAnswer, cardInLiveAnswer, onPermissionAsk, onPermissionDone, onToolEnd, onToolStart, onToolUpdate, storedTool,
  toolChip, toolEls };
