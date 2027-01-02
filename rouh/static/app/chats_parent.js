/* Rouh's page, the chats: a subtask's chat and the task above it. Going up to that task, and the
 * box that sends a decision or a note up to it. The chips and the button that lead here are drawn
 * in app/chats.js (`showParent`).
 *
 * Part of app/chats.js until 2 January 2027, and reached from there still: this module runs just
 * before it, and at its top level only makes its own variables.
 */
import { CANVAS, canvasTask, openUnder, ownerWords, tasksFrame, tasksViewing, taskUrl,
  taskWords } from 'app/runs.js';
import { $ } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { send } from 'app/socket.js';
import { transcriptEl } from 'app/transcript.js';
import { frameLoad } from 'app/cards.js';
import { chatIsWanted, narrow, setPane, sidebarDone } from 'app/controls.js';
import { CHATS, openChat } from 'app/chats.js';

/* The way up from a subtask's chat, and the way to send something up.

   Petar, 29 September 2026 (fr_3113364c29fa), asking for his own
   recommendation to be built: "make the new chat belong to the subtask,
   but give it the parent task's relevant context as background. Keep the
   conversation local by default, and provide a clear link or action to
   bring important decisions back to the parent." So a subtask's chat names
   the subtask on its chip, and in front of it the task it is part of,
   which opens that task's page; and Send to the task, beside New chat and
   in the dots, sends a decision up to it (`note_to_parent`), where it is
   listed on the task's page under From its subtasks. */
var PARENT = { up: null, chat: '', general: false };

function parentOpen() {
  if (PARENT.general) { openChat(CHATS.general); sidebarDone(); return; }
  var up = PARENT.up;
  if (!up) return;
  var rel = up.folder || '';
  if (!rel) { openUnder('task', up.id, ownerWords(up)); return; }
  var there = tasksViewing() && !CANVAS.step
    && String(CANVAS.at || '').split('?')[0] === taskUrl(rel);
  if (!there) canvasTask(rel);
  chatIsWanted();
  if (narrow()) setPane('canvas');
  sidebarDone();
}

// What the last answer in this chat said, as plain words: what the box
// starts with, because what is worth sending up is most often what Rouh
// has just said was decided. The person changes it before it goes.
function lastAnswerWords() {
  var all = transcriptEl().querySelectorAll('.turn.assistant');
  var last = all.length ? all[all.length - 1] : null;
  if (!last) return '';
  var body = last.querySelector('.turn-body') || last;
  return String(body.innerText || body.textContent || '').trim().slice(0, 4000);
}

function parentNoteOpen() {
  var up = PARENT.up, dlg = $('parentNoteDialog');
  if (!up || !dlg || !PARENT.chat) return;
  $('parentNoteHead').textContent = 'Send to ' + taskWords(up);
  $('parentNoteError').hidden = true;
  var box = $('parentNoteText');
  box.value = lastAnswerWords();
  $('parentNoteGo').disabled = false;
  dlg.showModal();
  box.focus();
  box.select();
}

function parentNoteSend() {
  var text = $('parentNoteText').value.trim();
  var err = $('parentNoteError');
  if (!text) {
    err.textContent = 'Write the decision or note to send first.';
    err.hidden = false;
    return;
  }
  if (!send({ type: 'note_to_parent', chat: PARENT.chat, text: text })) {
    err.textContent = 'Rouh is not connected, so it was not sent.';
    err.hidden = false;
    return;
  }
  $('parentNoteGo').disabled = true;
}

// The answer to `note_to_parent`.
/** @param {import('./protocol').FromServer<'note_sent'>} m */
function onNoteSent(m) {
  var dlg = $('parentNoteDialog');
  if (!m.ok) {
    if (dlg && dlg.open) {
      $('parentNoteError').textContent = m.why || 'That could not be sent.';
      $('parentNoteError').hidden = false;
      $('parentNoteGo').disabled = false;
    } else {
      notify(m.why || 'That could not be sent.', { tone: 'error' });
    }
    return;
  }
  if (dlg && dlg.open) dlg.close();
  var up = m.parent || PARENT.up;
  notify('Sent to ' + (up ? taskWords(up) : 'the task')
    + '. It is on the task’s page, under From its subtasks.', { tone: 'success', action: up && up.folder ? {
      label: 'Open the task',
      run: function () { PARENT.up = up; parentOpen(); }
    } : null });
  // The task's page, if it is the one on the canvas, lists it now.
  if (up && up.folder && tasksViewing()
      && String(CANVAS.at || '').split('?')[0] === taskUrl(up.folder)) {
    var frame = tasksFrame();
    if (frame) frameLoad(frame, CANVAS.at);
  }
}

export { PARENT, parentOpen, parentNoteOpen, parentNoteSend, onNoteSent };
