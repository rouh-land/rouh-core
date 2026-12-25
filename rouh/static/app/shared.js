/* Rouh's page: the state more than one module writes.
 *
 * A module may read another's variables through its exports, which stay live,
 * but may not assign to them: an imported binding is read-only. These are the
 * variables that more than one module assigns, so they are fields of one
 * object here instead, written as `shared.<name>`. Each module that declared one
 * still sets it to its starting value at the moment it always did, where the
 * variable used to be declared; the values below are the same ones.
 */
export const shared = {
  /** A phone opening at the front door on Chats, until the person first touches the page (app/chathome.js). */
  chatsBoot: false,
  askedTreeAt: 0, // orb.js
  orbSizedAt: -1e9, // orb.js: when the orb's canvas was last measured
  stick: true, // transcript.js
  foldMoved: 0, // transcript.js
  VERSIONS: {}, // transcript.js
  RETRY: null, // transcript.js
  /** @type {any} Ask again pressed on a message that had no number yet (`askWhenStored`). */
  ASK_WHEN_STORED: null, // transcript.js
  TYPED_ANSWER: null, // cards.js
  /** @type {{offer: number, option: number, text: string} | null} A suggested reply being sent (controls.js `replyPickSend`). */
  REPLY_PICK: null, // controls.js
  THREAD_ASKED: '', // runs.js
  TASK_CHAT_ASKED: '', // runs.js
  LEFT_UP: 0, // runs.js
  attached: [], // attachments.js
  /** @type {boolean | 'fork'} Send pressed while an upload was going: true, or 'fork' for Fork. */
  sendWhenUploaded: false, // attachments.js
  /** @type {(chat: string) => Record<string, any> | null} A chat's Chat Options as the panel draws them, for a
      fork of it to start with; app/reading.js sets it, outside the chain. */
  forkOptions: function (/** @type {string} */ _chat) { return null; }, // reading.js
  /** @type {null | ((c: any, up?: any, open?: () => void) => HTMLElement)} A chat as a card of the Chats list,
      for a sub-chat's mark in a conversation; app/chathome.js sets it (it imports app/chats.js, which draws
      the marks, so the two cannot import each other). */
  chCard: null, // chathome.js
  /** @type {null | ((id: string) => {state: string, color: string} | null)} What the Chats list last said of a
      chat, for Back's list (`navFace`, app/address.js); app/chathome.js sets it, as it imports app/address.js. */
  chSays: null, // chathome.js
  /** @type {null | ((rel: string) => string)} The colour of a task's project, as the Chats list draws it. */
  chTaskColour: null, // chathome.js
  /** @type {null | ((cc: string) => string)} A project's colour as a card's bar draws it (`chColour`). */
  chColour: null, // chathome.js
  /** The words of the person's own in the box: '' while it holds a message Rouh drafted that nobody touched
      (app/chief.js sets this and the two under it, as it runs after the modules that ask). @returns {string} */
  boxHis: function () { var box = /** @type {HTMLTextAreaElement | null} */ (document.getElementById('input')); return box ? box.value : ''; },
  /** @type {(text: string) => {pick: import('./protocol').ChiefPick, reply: {offer: number, option: number} | null} | null}
      What they did with the draft in the message going out now, or null when nothing of one is in it. */
  chiefPick: function (/** @type {string} */ _text) { return null; }, // chief.js
  /** @type {() => import('./protocol').ChiefSaw | null} The draft that was there to see as this message goes. */
  chiefSaw: function () { return null; }, // chief.js
  /** @type {(on: boolean) => void} The box asks for a picture now, or no longer does. */
  chiefAside: function (/** @type {boolean} */ _on) {}, // chief.js
};
