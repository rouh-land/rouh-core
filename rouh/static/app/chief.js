/* The person's next message, drafted for them, in the box they write in (`rouh/chief_of_staff.py`).

   Petar, 25 December 2026: "every time a tasks stops working - either completes or stops or struggles or
   something else, I have to decide what to do and act on it." And the same day: "I would like the option to always
   have a drafted message." Until that evening it stood above the box with its own Send and Edit, and a file could not
   go with it. Then: "wouldn't it be simpler to have just one box? the draft appears in the standard input, I edit it
   or add to it, attach whatever I want and send it all as one message", and "it's just text in the box, and if I want
   to write something else I clear it with one press". So:

   - The draft is ordinary text in the box (`place`, `put`), sent by the box's own Send with the box's own files
     (`sendTyped`, which asks `chiefPick` what became of the draft). Typing and dictating add to it.
   - It never arrives in a box that holds words of theirs, in one that is asking for a picture, or while they dictate.
     Petar, the same evening: "what if I'm already writing when the draft is ready? I still want to see it and be able
     to add it to what I wrote, not lose it. maybe one press puts it in the box, before my text." So then it stands
     over the box to be read (`lateShow`), and one press puts it before their words (`add`). A box they empty themselves
     takes it as always. Arriving, it neither takes the focus nor can be sent by a press
     that was already on its way (`JUST`).
   - What they did with it is followed as they do it (`follow`): `mask` marks, letter by letter, what in the box is
     still the draft's. Untouched it is not their words yet: not kept as unsent, not a chat with a draft in the list
     (`boxHis`). Changed, it is. Cleared, or deleted by hand, it comes back only when they ask for it: Bring back stands
     where Clear stood (Petar, 26 December 2026: "After clearing I see no button to bring it back. Should have one") until
     a message is sent or a newer draft comes, and gives back just what was taken, before whatever they wrote since.
   - Nothing for them to do is no draft: no text in the box, a label over it with Correct and Feedback, and nothing that
     sends (the same day: "when there is nothing to do, don't make it text to submission. Just put a label above the
     input"). The server says so (`ChiefDraft.nothing`); it is never read out of the words here.
   - The strip over the box (`bar`) is there only while the draft or what is left of it is: Clear and Feedback,
     with the ring and Love it, send while it is untouched. The dashed line round the box says it is drafted and not sent.
   - The other replies the answer offered stand small at the end of the conversation, in the draft's own node there
     (`chiefNode`), which is always the last thing in it. While a draft is on its way, one quiet line stands there.
     Pressed, one goes into the box in the draft's place, or after words of theirs.
   - The ring is how much of what they really said the last hundred drafts held (`ring`, `rouh/chief_score.py`).
     Only its colour and its arc speak; the number stays white and still.
   - Feedback says what they thought of the draft. It goes by its own road (`/api/chief-of-staff/feedback`) to the
     drafter alone and never into the chat, and a new draft comes. Their files and any words of theirs in the box stay.
     What they are writing there is never taken away by a newer report: that waits until they are done.
   - A message Rouh sent for them, which they allow in Settings, is marked so, and a run of them with the reports
     they answered folds into one line (`chiefFolds`). */
import { $, chatsListOn, el } from 'app/helpers.js';
import { boxAt, boxWhose, growInput, screenHeight } from 'app/controls.js';
import { choicesIn } from 'app/new_here.js';
import { keepEnd, transcriptEl, updateJump } from 'app/transcript.js';
import { CHATS, forkBtnPaint, touchTyping } from 'app/chats.js';
import { S } from 'app/socket.js';
import { A } from 'app/voice.js';
import { PICS } from 'app/attachments.js';
import { shared } from 'app/shared.js';

/** @typedef {import('./protocol').ChiefDraft} ChiefDraft */
/** What of a draft is in the box: which draft and chat, the words as they were put there, the reply of the offer they
 *  are or -1 for the draft itself, the box as it was last seen, whose each letter of it is (`1` the draft's), whether
 *  Love it was pressed, and when it came by itself.
 *  @typedef {{ id: number, chat: string, text: string, option: number, was: string, mask: string, loved: boolean, at: number, draft: ChiefDraft,
 *  late?: boolean, his?: string, back?: Did }} InBox `late`: it came while they were writing and they added it, before `his`.
 *  `back`: brought back after it was cleared, into a box that held `his`. */

var FEEDBACK = '/api/chief-of-staff/feedback', CORRECT = '/api/chief-of-staff/correct';

/** What they were writing about a draft, by its number, and which folds they opened. */
var C = { said: /** @type {Record<string, string>} */ ({}), open: /** @type {Record<string, boolean>} */ ({}) };
/** @type {InBox | null} */
var B = null;
/** What stands over the box when no draft is in it: the one they cleared, to bring back, or that there is nothing for them
 *  to do. `did` is what was cleared, `right` that they pressed Correct.
 *  @type {{ draft: ChiefDraft, chat: string, did: Did | null, right?: boolean } | null} */
var OVER = null;
/** What Clear took, for the browser's own undo. @type {InBox | null} */
var UNDO = null;
/** The draft that came while words of theirs were in the box, by its number, and whether it is being put in or taken
 *  out by a press right now. */
var LATE = { id: 0, moving: false };
/** The feedback being written over the box, and what came meanwhile. */
var F = { node: /** @type {HTMLElement | null} */ (null), draft: /** @type {ChiefDraft | null} */ (null), given: false,
          next: /** @type {ChiefDraft | null | undefined} */ (undefined) };
/** How long after a draft came by itself a press of Send or Enter is taken for one meant for something else. */
var JUST = 900;

var CHEVRON = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"' +
  ' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';

/** What stands for a draft at the end of the conversation in `host`: the other replies, or the line saying one is on its
 *  way. Whatever is said goes above it. Read off the screen and never remembered, because a chat of the strip is put
 *  back as it was with its own.
 *  @param {HTMLElement | null} host */
export function chiefNode(host) {
  return /** @type {HTMLElement | null} */ (host ? host.querySelector(':scope > .cos-alts, :scope > .cos-wait') : null);
}

/** The draft ready in the conversation on the screen, or null. @returns {ChiefDraft | null} */
function readyHere() {
  var node = /** @type {any} */ (chiefNode($('transcript')));
  return node && node.__draft && node.__draft.state === 'ready' ? node.__draft : null;
}

/** The server's word on what stands on their side of the chat on screen: a draft, one on its way, or nothing.
 *  @param {ChiefDraft | null | undefined} draft @param {boolean} [quiet] drawn with the chat: nothing is scrolled */
export function chiefState(draft, quiet) {
  var host = transcriptEl();
  if (!host) return;
  // A chat beside this one, drawn for its card: the box is not that chat's.
  var live = host === $('transcript');
  var had = chiefNode(host);
  var mark = draft ? draft.id + ':' + draft.state : '';
  // Told again what is already there, by a socket opened again or another tab.
  if (had && had.getAttribute('data-draft') === mark) { if (live) place(); return; }
  if (live && F.node && !F.given && halfSaid()) {
    F.next = draft || null;
    var hint = F.node.querySelector('.cos-hint');
    if (hint) hint.textContent = HINT_LATE;
    return;
  }
  if (live && B && (!draft || draft.id !== B.id || draft.state !== 'ready')) letGo();
  if (live && F.node) tellShut();
  if (live) {
    lateGone();
    // Pressed Correct: the server's word that it is over comes at once, and "Noted" is still to be read.
    if (draft || quiet || !OVER || !OVER.right) overGone();
  }
  if (had) had.remove();
  host.querySelectorAll('.cos-replaced').forEach(function (t) { t.classList.remove('cos-replaced'); });
  if (!draft) return;
  var node = /** @type {any} */ (draft.state === 'ready' ? el('div', 'cos-alts') : wait(draft));
  node.__draft = draft;
  node.setAttribute('data-draft', mark);
  host.appendChild(node);
  if (draft.state !== 'ready') { if (draft.again && draft.state === 'writing') instead(host, draft); }
  else if (live) placeSoon();
  else if (!draft.nothing) rest(node, draft);
  if (quiet) return;
  // Following the end goes on as it was; somebody reading further up is not moved.
  keepEnd();
  updateJump();
}

/** The answer's own suggested replies give way to the draft. @param {HTMLElement} host @param {ChiefDraft} draft */
function instead(host, draft) {
  var turn = host.querySelector('.turn.assistant[data-msg="' + Number(draft.report) + '"]');
  var offer = draft.offer ? host.querySelector('.rp[data-offer="' + Number(draft.offer.id) + '"]') : null;
  [turn, offer && offer.parentElement].forEach(function (t) { if (t) t.classList.add('cos-replaced'); });
}

/** The same, from a chat as it was read back: the report it answers carries it.
 *  @param {any[]} entries @param {boolean} [quiet] */
export function chiefFrom(entries, quiet) {
  var found = null;
  (entries || []).forEach(function (e) { if (e && e.chief) found = e.chief; });
  chiefState(found, quiet);
}

/* ---------- in the box ---------- */

function box() { return /** @type {HTMLTextAreaElement | null} */ ($('input')); }

/* What they did with the draft waiting in each chat, kept in this browser so a page loaded again still knows: the words
   they changed it to with whose each letter is, or that they cleared it. One per chat, the newest thirty. */
var KEPT = 'rouh.cos';
/** `v` and `m` are the words and whose each letter is: of `edited` the whole box, of `cleared` what was taken out, which
 *  stood at `at` in a box that then held `left`, not said when they took it out by hand. `cleared` without them is over, and is not brought back.
 *  @typedef {{ id: number, did: 'edited' | 'cleared', v?: string, m?: string, text?: string, option?: number, late?: boolean,
 *  at?: number, left?: string }} Did */
/** @returns {Record<string, Did>} */
function keptAll() {
  try { return JSON.parse(window.localStorage.getItem(KEPT) || '{}') || {}; } catch (err) { return {}; }
}
/** @param {string} chat @param {number} id @returns {Did | null} */
function keptOf(chat, id) { var k = keptAll()[chat]; return k && k.id === id ? k : null; }
/** @param {string} chat @param {Did} did */
function keepDid(chat, did) {
  var all = keptAll();
  delete all[chat];
  all[chat] = did;
  Object.keys(all).slice(0, -30).forEach(function (c) { delete all[c]; });
  try { window.localStorage.setItem(KEPT, JSON.stringify(all)); } catch (err) { /* this page still knows */ }
}

/** @param {string} chat */
function forgetDid(chat) {
  var all = keptAll();
  delete all[chat];
  try { window.localStorage.setItem(KEPT, JSON.stringify(all)); } catch (err) { /* this page still knows */ }
}

/** Whether words left unsent in this chat are kept and not back in the box yet (app/first_week.js). @param {string} chat */
function keptWords(chat) {
  try { return (window.localStorage.getItem('rouh.fw.unsent.' + chat) || '').trim(); } catch (err) { return ''; }
}

/** Put the draft into the box, when there is one, the box is this chat's and nothing of theirs is in it. Says whether
 *  to look again shortly: what stands in the way passes by itself. */
function place() {
  var input = box(), host = $('transcript'), node = /** @type {any} */ (chiefNode(host)), draft = readyHere();
  if (!input || !host || !node || !draft) return false;
  var chat = String(CHATS.active || '');
  var whose = boxWhose();
  // Looked at after `boxWhose`: settling whose the box is may have put the draft in it just now.
  if (B && B.id === draft.id && B.chat === chat) return false;
  if (!chat || S.switching || chatsListOn() || String(S.sessionId || '') !== chat || whose !== chat) return true;
  if (PICS.on || F.node) return true;
  var did = keptOf(chat, draft.id);
  if (draft.nothing) {
    // Answered already in this browser, and the server has not said so yet.
    if (!did) over(draft, chat, null);
    return false;
  }
  if (did && did.did === 'cleared') {
    instead(host, draft);
    rest(node, draft);
    if (did.v) over(draft, chat, did);
    return false;
  }
  if (input.value.trim()) {
    // Their own words. Or the draft as they had changed it, back in the box.
    if (did && did.v === input.value && did.m) {
      B = { id: draft.id, chat: chat, text: did.text || String(draft.text || ''), option: Number(did.option), was: input.value, mask: did.m,
            loved: false, at: 0, draft: draft, late: !!did.late };
      lateGone();
      instead(host, draft);
      rest(node, draft);
      paint();
    } else if (!did) lateShow(host, node, draft);
    return false;
  }
  // Speaking is writing: what they say comes into the box when they stop, and the draft waits over it till then.
  if (S.dictating || A.boxWaiting) { if (!did) lateShow(host, node, draft); return true; }
  if (keptWords(chat)) return true;
  put(draft, String(draft.text || ''), -1, Date.now());
  instead(host, draft);
  rest(node, draft);
  keepEnd();
  updateJump();
  return false;
}

var LOOK = { timer: 0, tries: 0 };
/** Now, and for a while after if something passing stands in the way: a chat still opening, a dictation. */
function placeSoon() {
  window.clearTimeout(LOOK.timer);
  LOOK.tries = 0;
  var look = function () { if (place()) LOOK.timer = window.setTimeout(look, ++LOOK.tries < 20 ? 250 : 2000); };
  look();
}
document.addEventListener('rouh:box-moved', function () {
  if (F.node) tellShut();
  lateGone();
  overGone();
  if (B && B.chat !== boxAt()) { B = null; UNDO = null; paint(); }
  placeSoon();
});
document.addEventListener('rouh:chats-list', placeSoon);

/** What more they write goes after it: a new line after a list, a space after anything else. @param {string} text */
function tail(text) { return /(^|\n)[ \t]*([-*\u2022]|\d+[.)])[ \t][^\n]*$/.test(text) ? '\n' : ' '; }

/** @param {ChiefDraft} draft @param {string} text @param {number} option @param {number} at when it came by itself, or 0 */
function put(draft, text, option, at) {
  var input = box();
  if (!input) return;
  text = text.trim();
  var v = text + tail(text);
  // No `input` event: nobody typed it, so nothing that answers their typing is asked.
  input.value = v;
  try { input.setSelectionRange(v.length, v.length); } catch (err) { /* a box may refuse */ }
  B = { id: draft.id, chat: String(CHATS.active || ''), text: text, option: option, was: v, mask: text.replace(/[^]/g, '1') + '0',
        loved: false, at: at, draft: draft };
  OVER = null;
  lateGone();
  LATE.id = 0;
  UNDO = null;
  forkBtnPaint();
  paint();
  // A long one is read from its first word.
  if (document.activeElement !== input) input.scrollTop = 0;
}

/* ---------- one that came while they were writing ---------- */

/** The draft over the box, to be read, while their own words are in it. Nothing in the box moves: it takes its room from
 *  the conversation, and the cursor stays where it is.
 *  @param {HTMLElement} host @param {HTMLElement} node @param {ChiefDraft} draft */
function lateShow(host, node, draft) {
  var form = $('composer'), frame = $('composerBox'), had = $('cosLate');
  if (!form || !frame || (had && had.getAttribute('data-of') === String(draft.id))) return;
  lateGone();
  LATE.id = draft.id;
  var it = el('div', 'cos-late'), words = el('div', 'cos-late-words', String(draft.text || '').trim());
  it.id = 'cosLate';
  it.setAttribute('data-of', String(draft.id));
  it.setAttribute('role', 'group');
  it.setAttribute('aria-label', 'A message drafted for you, not in your text yet');
  var put = button('Add', 'cos-add', add);
  put.setAttribute('aria-label', 'Add the draft before your text');
  var whole = button('', 'cos-whole', function () {
    var open = !it.classList.contains('cos-open');
    it.classList.toggle('cos-open', open);
    lateSays(whole, open);
    lateRoom();
    words.scrollTop = 0;
  });
  whole.innerHTML = CHEVRON;
  lateSays(whole, false);
  // The words are as good to press as the button, unless some of them were being marked to copy.
  words.addEventListener('click', function () { if (!String(window.getSelection() || '')) add(); });
  // No press here takes the cursor out of what they are writing, or the keyboard away on a phone.
  it.addEventListener('mousedown', function (e) { if (e.target !== words) e.preventDefault(); });
  [words, whole, put].forEach(function (n) { it.appendChild(n); });
  form.insertBefore(it, frame);
  whole.hidden = words.scrollHeight <= words.clientHeight + 1;
  instead(host, draft);
  rest(node, draft);
  growInput();
  keepEnd();
  updateJump();
}

/** @param {HTMLElement} whole @param {boolean} open */
function lateSays(whole, open) {
  whole.setAttribute('aria-expanded', String(open));
  whole.setAttribute('aria-label', open ? 'Show less of the draft' : 'Show the whole draft');
}

/** Opened whole it takes at most a quarter of what is seen of the window, the keyboard taken off, and scrolls in that,
 *  its last line cut in half so it is seen that there is more. */
function lateRoom() {
  var it = $('cosLate');
  if (it) it.style.setProperty('--cos-room', (Math.round(screenHeight() * 0.25 / 20) * 20 + 10) + 'px');
}
if (window.visualViewport) window.visualViewport.addEventListener('resize', lateRoom);

function lateGone() {
  var it = $('cosLate');
  if (it) { it.remove(); growInput(); }
}

/** Pressed: the draft goes before their words, on a line of its own, and their cursor stays where it was in them. Done as
 *  typing of theirs where the cursor is in the box, so the browser's own undo takes it out again. */
function add() {
  var input = box(), host = $('transcript'), node = chiefNode(host), draft = readyHere();
  if (!input || !host || !node || !draft || B || F.node) return;
  var text = String(draft.text || '').trim(), his = input.value;
  if (!his.trim()) {
    // They are dictating into an empty box: what they say goes after it.
    put(draft, text, -1, 0);
    if (B) B.late = true;
  } else {
    var head = text + '\n', from = input.selectionStart, to = input.selectionEnd, tall = input.scrollHeight, top = input.scrollTop;
    LATE.moving = true;
    if (document.activeElement === input) {
      input.setSelectionRange(0, 0);
      try { document.execCommand('insertText', false, head); } catch (err) { /* put in below */ }
    }
    if (input.value !== head + his) {
      input.value = head + his;
      input.dispatchEvent(new Event('input', { bubbles: true }));
    }
    LATE.moving = false;
    B = { id: draft.id, chat: String(CHATS.active || ''), text: text, option: -1, was: input.value,
          mask: text.replace(/[^]/g, '1') + '0'.repeat(his.length + 1), loved: false, at: 0, draft: draft, late: true, his: his };
    UNDO = null;
    lateGone();
    follow();
    if (document.activeElement !== input && !touchTyping()) input.focus({ preventScroll: true });
    input.setSelectionRange(from + head.length, to + head.length);
    input.scrollTop = top + input.scrollHeight - tall;
  }
  rest(node, draft);
  keepEnd();
}

/** Stands over the box, the box and the cursor left as they are. @param {ChiefDraft} draft @param {string} chat @param {Did | null} did */
function over(draft, chat, did) {
  if (OVER && OVER.draft.id === draft.id && OVER.did === did) return;
  var here = !!$('cosBar');
  OVER = { draft: draft, chat: chat, did: did };
  paint();
  // Its room comes from the conversation: whoever was at the end stays there.
  if (!here) { keepEnd(); updateJump(); }
}

function overGone() {
  if (!OVER) return;
  OVER = null;
  paint();
}

/** Bring back: what was cleared, letter for letter with what they had changed in it, where it stood. Before whatever they
 *  wrote since, on a line of its own, as Add does. Their files are not touched. */
function bringBack() {
  var input = box(), o = OVER, did = o && o.did;
  if (!input || !o || !did || !did.v || B) return;
  var his = input.value, v = String(did.v), m = String(did.m || ''), at = 0;
  if (his === did.left) at = Math.min(Number(did.at) || 0, his.length);
  else if (his.trim()) { v = v.replace(/\s+$/, ''); m = m.slice(0, v.length) + '0'; v += '\n'; }
  else his = '';
  var now = his.slice(0, at) + v + his.slice(at), here = document.activeElement === input;
  var from = input.selectionStart, to = input.selectionEnd;
  // Known before the words are in it: an untouched draft is not theirs, so nobody keeps it as unsent.
  B = { id: o.draft.id, chat: o.chat, text: String(did.text || ''), option: Number(did.option), was: now,
        mask: '0'.repeat(at) + m + '0'.repeat(his.length - at), loved: false, at: 0, draft: o.draft, late: !!did.late, his: input.value, back: did };
  OVER = null;
  UNDO = null;
  LATE.moving = true;
  if (here) {
    // As typing of theirs, so the browser's own undo takes it out again.
    if (his) input.setSelectionRange(at, at); else input.select();
    try { document.execCommand('insertText', false, v); } catch (err) { /* put in below */ }
  }
  if (input.value !== now) {
    input.value = now;
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }
  LATE.moving = false;
  if (drafted()) forgetDid(B.chat);
  follow();
  if (!here && !touchTyping()) input.focus({ preventScroll: true });
  if (his) input.setSelectionRange(from + (from >= at ? v.length : 0), to + (to >= at ? v.length : 0));
  else input.setSelectionRange(now.length, now.length);
  var node = chiefNode($('transcript'));
  if (node) rest(node, o.draft);
  forkBtnPaint();
  keepEnd();
}

/** Correct: there was nothing for them to do. Kept with the drafter; nothing is sent and nothing starts.
 *  @param {ChiefDraft} draft @param {HTMLElement} label */
function correct(draft, label) {
  var o = OVER, bar = label.parentElement, held = !!bar && bar.contains(document.activeElement);
  if (!o || !bar) return;
  var off = function (/** @type {boolean} */ on) {
    bar.querySelectorAll('button').forEach(function (b) { b.disabled = on; });
  };
  off(true);
  o.right = true;
  fetch(CORRECT, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                   body: JSON.stringify({ draft: draft.id }) }).then(function (r) {
    // 404: answered already, on another device.
    if (!r.ok && r.status !== 404) throw new Error('');
    keepDid(o.chat, { id: draft.id, did: 'cleared' });
    // Said for a moment in the label's own place, so the press is seen to have been taken.
    label.textContent = 'Noted';
    bar.classList.add('cos-noted');
    setTimeout(function () { if (OVER === o) overGone(); }, 2500);
    var input = box();
    if (held && input && !touchTyping()) input.focus({ preventScroll: true });
  }).catch(function () {
    o.right = false;
    off(false);
    label.textContent = 'Not saved';
  });
}

/** What of a draft was there to see as this message went: which one, and whether they were already writing when it came.
 *  Null when there was none. @returns {{ draft: number, late: boolean } | null} */
function chiefSaw() {
  var draft = readyHere(), did = draft && keptOf(boxAt(), draft.id);
  if (!draft || draft.nothing || !(B || did || LATE.id === draft.id)) return null;
  return { draft: draft.id, late: B ? !!B.late : LATE.id === draft.id || !!(did && did.late) };
}

/** Whether the box holds the draft just as it was put there. */
function drafted() {
  var input = box();
  return !!B && !!input && input.value.trim() === B.text;
}

/** The words of theirs in the box: all of it, but nothing while it holds a draft nobody touched. */
function boxHis() {
  var input = box();
  return !input || drafted() ? '' : input.value;
}

/** The box as it is now against the box as it was last seen: which letters of the draft are still there.
 *  @param {boolean} [theirs] they did it with their own hands
 *  @param {{ v: string, m: string, at: number }} [out] it was just taken out whole: the words that went, and where from */
function follow(theirs, out) {
  var input = box();
  if (!B || !input) return;
  var v = input.value, was = B.was;
  if (v !== was) {
    var a = 0, z = 0, most = Math.min(v.length, was.length);
    while (a < most && v[a] === was[a]) a++;
    while (z < most - a && v[v.length - 1 - z] === was[was.length - 1 - z]) z++;
    var mask = B.mask.slice(0, a) + '0'.repeat(v.length - a - z) + B.mask.slice(was.length - z);
    var left = 0;
    for (var i = 0; i < v.length; i++) if (mask[i] === '1' && v[i].trim()) left++;
    if (out || left < Math.min(4, B.text.replace(/\s+/g, '').length)) {
      // Cleared, or deleted by hand: what they write now is their own, and it does not come back. Words the page itself
      // put there instead are theirs too, and the draft may come once the box is empty again.
      var gone = UNDO = B;
      B = null;
      if (theirs || !v.trim()) {
        var took = out || tookOf(gone, was.length - a - z);
        var did = /** @type {Did} */ ({ id: gone.id, did: 'cleared', late: gone.late, v: took.v, m: took.m, at: took.at, left: out ? v : undefined,
                                        text: gone.text, option: gone.option });
        keepDid(gone.chat, did);
        OVER = { draft: gone.draft, chat: gone.chat, did: did };
      }
      paint();
      return;
    }
    B.was = v;
    B.mask = mask;
    if (!drafted()) B.loved = false;
  }
  if (!drafted()) keepDid(B.chat, { id: B.id, did: 'edited', v: v, m: B.mask, text: B.text, option: B.option, late: B.late });
  paint();
}

/** What went when they deleted the draft by hand: the draft alone when it stood whole beside words of theirs, all of the
 *  text when most of it went at once, and the draft as it was written when they took it out letter by letter.
 *  @param {InBox} b the box before it @param {number} many how many letters went at once */
function tookOf(b, many) {
  var it = wholeIn(b.was, b.mask, b.text);
  if (it) return { v: b.was.slice(it[0], it[1]), m: b.mask.slice(it[0], it[1]), at: it[0] };
  if (many * 2 >= b.text.length) return { v: b.was, m: b.mask, at: 0 };
  return { v: b.text, m: b.text.replace(/[^]/g, '1'), at: 0 };
}

document.addEventListener('input', function (e) {
  var input = box();
  if (!input || e.target !== input || LATE.moving) return;
  if (B && (B.late || B.back) && input.value === B.his && /** @type {InputEvent} */ (e).inputType === 'historyUndo') {
    // Added or brought back, and that undone: it stands over the box again.
    UNDO = B;
    B = null;
    if (UNDO.back) keepDid(UNDO.chat, UNDO.back); else forgetDid(UNDO.chat);
    paint();
  }
  if (B) { follow(e.isTrusted); return; }
  // Undone: it is as it was before Clear.
  if (UNDO && input.value === UNDO.was && UNDO.chat === boxAt() && (readyHere() || { id: 0 }).id === UNDO.id) {
    B = UNDO;
    UNDO = null;
    OVER = null;
    lateGone();
    if (drafted()) forgetDid(B.chat);
    follow();
    return;
  }
  // They emptied a box the draft had been waiting for, or words they had changed it to are back in it.
  if (readyHere()) placeSoon();
}, true);

document.addEventListener('beforeinput', function (e) {
  var ev = /** @type {InputEvent} */ (e), input = box();
  if (!B || !input || ev.target !== input) return;
  // The space after the draft is there already.
  if (ev.data === ' ' && drafted() && input.value.slice(-1) === ' ' && input.selectionStart === input.value.length) ev.preventDefault();
}, true);

/* The first press into a draft nobody touched puts the cursor at its end, wherever in it the press landed: what they add
   goes after it and never into the middle of a word. The next press puts the cursor where it lands, as in any text. */
var ENTERS = false, PRESSED = 0;
document.addEventListener('pointerdown', function (e) {
  // On a phone the box is often still open from the message just sent: the first touch of a new draft counts there too.
  ENTERS = !!e.target && e.target === box() && drafted() && !!B &&
    (document.activeElement !== box() || (/** @type {PointerEvent} */ (e).pointerType === 'touch' && PRESSED !== B.id));
  if (B && e.target === box()) PRESSED = B.id;
}, true);
// A finger's press ends as `touchend` where the page places the cursor itself (app/controls.js), a mouse's as `click`.
['touchend', 'click'].forEach(function (kind) {
  document.addEventListener(kind, function () {
    if (!ENTERS) return;
    window.setTimeout(function () {
      var input = box();
      if (!ENTERS || !input || document.activeElement !== input) return;
      ENTERS = false;
      if (drafted() && input.selectionStart === input.selectionEnd) input.setSelectionRange(input.value.length, input.value.length);
    }, 0);
  }, true);
});

/** A press meant for something else, on its way as the draft came: it does not send it. @param {Event} e */
function tooSoon(e) {
  if (!B || !B.at || !drafted()) return;
  if (Date.now() - B.at > JUST && !/** @type {KeyboardEvent} */ (e).repeat) return;
  e.preventDefault();
  e.stopImmediatePropagation();
}
document.addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.target === box()) tooSoon(e); }, true);
document.addEventListener('submit', function (e) { if (/** @type {HTMLElement} */ (e.target).id === 'composer') tooSoon(e); }, true);

/** Asked as a message goes: what they did with the draft in it, or null when nothing of it is.
 *  @param {string} text @returns {{ pick: import('./protocol').ChiefPick, reply: {offer: number, option: number} | null } | null} */
function chiefPick(text) {
  follow();
  if (!B || B.chat !== boxAt()) return null;
  var same = text === B.text, offer = B.draft.offer;
  if (B.option >= 0) return { pick: { draft: B.id, choice: 'picked' }, reply: same && offer ? { offer: offer.id, option: B.option } : null };
  return { pick: { draft: B.id, choice: !same ? 'edited' : B.loved ? 'loved' : 'sent' }, reply: null };
}

/** The draft is over: what nobody touched leaves the box, and what they changed stays as their own words. */
function letGo() {
  var input = box(), out = drafted(), it = F.given ? apart() : null;
  // They gave feedback on it: it goes from beside their own words as well. What they changed inside it is theirs by now.
  if (it && input) input.value = input.value.slice(0, it[0]) + input.value.slice(it[1]);
  B = null;
  UNDO = null;
  if (out && input) {
    input.value = '';
    growInput();
    forkBtnPaint();
  } else if (it && input) input.dispatchEvent(new Event('input', { bubbles: true }));
  paint();
}

/** The box is to ask for a picture, or is done with it: a draft is no description of one. @param {boolean} on */
function chiefAside(on) {
  if (on) { lateGone(); overGone(); }
  if (on && drafted()) letGo(); else placeSoon();
}

/* For the modules that run before this one (app/shared.js). */
shared.boxHis = boxHis;
shared.chiefPick = chiefPick;
shared.chiefAside = chiefAside;
shared.chiefSaw = chiefSaw;

/** Sent, in whatever way: the draft is over in this browser before the server has said so. */
document.addEventListener('rouh:box-sent', function () {
  var chat = B ? B.chat : OVER ? OVER.chat : '', id = B ? B.id : OVER ? OVER.draft.id : 0;
  if (!id) return;
  keepDid(chat, { id: id, did: 'cleared' });
  B = OVER = null;
  paint();
});
document.addEventListener('rouh:said', function () {
  lateGone();
  overGone();
  if (B) letGo();
  UNDO = null;
  if (F.node && halfSaid()) { F.next = null; return; }
  if (F.node) tellShut();
  var had = chiefNode($('transcript'));
  if (had) had.remove();
});

/** The strip over the box, and the line round it. */
function paint() {
  var form = $('composer'), frame = $('composerBox'), input = box();
  if (!form || !frame || !input) return;
  var on = B && !F.node ? B : null, same = drafted(), o = !B && !F.node ? OVER : null;
  frame.classList.toggle('cos-drafted', !!B && same);
  var strip = $('cosBar');
  var of = on ? on.id + ':' + on.option : o ? o.draft.id + (o.did ? ':back' : ':nothing') : '';
  if (strip && strip.getAttribute('data-of') !== of) { strip.remove(); strip = null; }
  if ((on || o) && !strip) {
    strip = on ? bar(on) : o && o.did ? backBar() : nothingBar(/** @type {NonNullable<typeof o>} */ (o).draft);
    strip.setAttribute('data-of', of);
    form.insertBefore(strip, frame);
  }
  if (strip && on) {
    strip.querySelectorAll('.cos-ring, .cos-love').forEach(function (n) { /** @type {HTMLElement} */ (n).hidden = !same; });
    // Beside words of theirs it takes only the draft, and says so.
    var off = strip.querySelector('.cos-clear'), does = apart() ? 'Clear draft' : 'Clear';
    if (off && off.textContent !== does) off.textContent = does;
    var says = $('cosSays'), words = same ? 'Drafted for you, not sent.' : '';
    if (says && says.textContent !== words) says.textContent = words;
  }
  growInput();
}

/** @param {InBox} b */
function bar(b) {
  var node = el('div', 'cos-bar');
  node.id = 'cosBar';
  node.setAttribute('role', 'group');
  node.setAttribute('aria-label', 'The drafted message in the box');
  // Feedback, the ring and Love it are about what Rouh drafted, so they are not beside another reply.
  node.appendChild(button('Clear', 'cos-clear', clear));
  if (b.option < 0) {
    node.appendChild(button('Feedback', 'cos-tell', feedback));
    // Last: these two go the moment a word is changed, and nothing else moves.
    node.appendChild(ringLink(b.draft));
    node.appendChild(button('Love it, send', 'cos-love', love));
  }
  var says = el('span', 'sr-only');
  says.id = 'cosSays';
  says.setAttribute('role', 'status');
  node.appendChild(says);
  return node;
}

/** One button, where Clear was. */
function backBar() {
  var node = el('div', 'cos-bar'), b = button('Bring back', 'cos-return', bringBack);
  node.id = 'cosBar';
  // The press leaves the cursor in what they are writing, and the keyboard up on a phone.
  b.addEventListener('mousedown', function (e) { e.preventDefault(); });
  node.appendChild(b);
  return node;
}

/** Nothing for them to do: said, and nothing to send. @param {ChiefDraft} draft */
function nothingBar(draft) {
  var node = el('div', 'cos-bar cos-nothing'), says = el('span', 'cos-says', 'Nothing to do here');
  node.id = 'cosBar';
  node.setAttribute('role', 'group');
  node.setAttribute('aria-label', 'Nothing to do here');
  says.setAttribute('role', 'status');
  node.appendChild(says);
  node.appendChild(button('Feedback', 'cos-tell', feedback));
  node.appendChild(ringLink(draft));
  node.appendChild(button('Correct', 'cos-right', function () { correct(draft, says); }));
  // Whatever is pressed here, what they are writing keeps the cursor.
  node.addEventListener('mousedown', function (e) { e.preventDefault(); });
  return node;
}

/** Where the draft stands whole among words of theirs, or null: changed inside, or alone in the box.
 *  @returns {[number, number] | null} */
function apart() {
  var input = box();
  return B && input ? wholeIn(input.value, B.mask, B.text) : null;
}

/** @param {string} v @param {string} mask @param {string} text @returns {[number, number] | null} */
function wholeIn(v, mask, text) {
  var from = mask.indexOf('1'), to = from + text.length;
  if (from < 0 || v.slice(from, to) !== text || mask.slice(from, to).indexOf('0') >= 0) return null;
  if (!(v.slice(0, from) + v.slice(to)).trim()) return null;
  // With the space or the new line that parted the two.
  return [from, /\s/.test(v.charAt(to)) ? to + 1 : to];
}

/** The draft goes and the files stay. What they wrote themselves stays too while the draft beside it is still whole; once
 *  they changed something in it the two are one text, and all of it goes. Bring back stands there then; done as a deletion
 *  of theirs, the browser's own undo brings the words back too. */
function clear() {
  var input = box();
  if (!input || !B) return;
  follow();
  var mask = B.mask, it = apart(), v = input.value, at = input.selectionStart;
  var left = it ? v.slice(0, it[0]) + v.slice(it[1]) : '';
  // Where they were in their own words; at the end of those when they were in the draft.
  if (it) at = at >= it[1] ? at - (it[1] - it[0]) : at < it[0] ? at : left.length;
  input.focus({ preventScroll: true });
  if (it) input.setSelectionRange(it[0], it[1]); else input.select();
  LATE.moving = true;
  try { document.execCommand('delete'); } catch (err) { /* cleared by hand below */ }
  if (input.value !== left) {
    input.value = left;
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }
  LATE.moving = false;
  if (it) input.setSelectionRange(at, at);
  follow(true, it ? { v: v.slice(it[0], it[1]), m: mask.slice(it[0], it[1]), at: it[0] } : { v: v, m: mask, at: 0 });
}

function love() {
  var form = /** @type {HTMLFormElement | null} */ ($('composer'));
  if (!B || !form || !drafted()) return;
  B.loved = true;
  form.requestSubmit();
  // Not gone, and not waiting for a file to go up either: Send is only Send again.
  if (B && !shared.sendWhenUploaded) B.loved = false;
}

/** The replies not in the box, the draft itself among them once another took its place.
 *  @param {HTMLElement} node @param {ChiefDraft} draft */
function rest(node, draft) {
  var others = draft.offer ? draft.offer.others : asked(draft);
  var taken = B && B.id === draft.id ? B.option : -1;
  // Asked again with every letter they type: drawn again only when it changed.
  var now = taken + '\n' + others.map(function (o) { return o.i + o.text; }).join('\n');
  if (/** @type {any} */ (node).__rest === now) return;
  /** @type {any} */ (node).__rest = now;
  node.textContent = '';
  /** @param {number} i @param {string} text */
  var one = function (i, text) {
    var b = /** @type {HTMLButtonElement} */ (el('button', 'cos-alt'));
    b.type = 'button';
    var first = text.trim().split('\n')[0];
    b.appendChild(el('span', '', first + (first.length < text.trim().length ? ' \u2026' : '')));
    b.addEventListener('click', function () { take(draft, i, text); });
    node.appendChild(b);
  };
  if (taken >= 0) one(-1, String(draft.text || ''));
  others.forEach(function (o) { if (o.i !== taken) one(o.i, String(o.text)); });
}

/** One of them pressed: in the draft's place, or after words of theirs. @param {ChiefDraft} draft @param {number} i @param {string} text */
function take(draft, i, text) {
  var input = box(), node = chiefNode($('transcript'));
  if (!input || F.node) return;
  var his = boxHis().replace(/\s+$/, '');
  if (his) {
    input.value = his + tail(his) + text.trim() + ' ';
    input.dispatchEvent(new Event('input', { bubbles: true }));
  } else {
    put(draft, text, i, 0);
    if (node) rest(node, draft);
  }
  // Ready to add to at a desk; on a phone the keyboard stays down until they ask for it.
  if (!touchTyping()) {
    input.focus({ preventScroll: true });
    input.setSelectionRange(input.value.length, input.value.length);
  }
  keepEnd();
}

/* ---------- feedback on the draft in the box ---------- */

function halfSaid() {
  var said = /** @type {HTMLTextAreaElement | null} */ (F.node && F.node.querySelector('.cos-said'));
  return !!said && !!said.value.trim();
}

/** The form goes, whatever is in it (`C.said` keeps the words). */
function tellShut() {
  if (F.node) F.node.remove();
  F.node = F.draft = null;
  F.given = false;
  F.next = undefined;
  var form = $('composer');
  if (form) form.classList.remove('cos-telling');
  paint();
}

/** Feedback, over the box: about the draft alone, so the box, its words and its files stay as they are under it. */
function feedback() {
  var form = $('composer'), frame = $('composerBox');
  if (!(B || OVER) || !form || !frame) return;
  var draft = B ? B.draft : /** @type {NonNullable<typeof OVER>} */ (OVER).draft, chat = String(CHATS.active || ''), node = el('div', 'cos-about cos-over');
  F.node = node;
  F.draft = draft;
  F.given = false;
  F.next = undefined;
  form.classList.add('cos-telling');
  paint();
  form.insertBefore(node, frame);
  /** What came meanwhile stands now, when something did. */
  var after = function () {
    var next = F.next;
    tellShut();
    if (next === undefined) return false;
    chiefState(next);
    return true;
  };
  tell(node, draft.id, draft.nothing ? HINT_NOTHING : HINT, function () {
    if (after()) return;
    var first = /** @type {HTMLElement | null} */ (document.querySelector('#cosBar .cos-tell'));
    if (first) first.focus({ preventScroll: true });
  }, function (again) {
    // The server has usually told every tab by now, and the old draft went with it.
    if (F.node !== node) return;
    if (B || draft.nothing) keepDid(chat, { id: draft.id, did: 'cleared' });
    OVER = null;
    letGo();
    if (!after() && again && readyHere() && (readyHere() || draft).id === draft.id) {
      chiefState({ id: draft.id, report: draft.report, state: 'writing', again: true });
    }
  }, function () { F.given = true; }, function () { F.given = false; });
  var said = /** @type {HTMLTextAreaElement | null} */ (node.querySelector('.cos-said'));
  if (said && draft.nothing) {
    said.placeholder = 'What is there to do?';
    said.setAttribute('aria-label', 'What there is to do here, or what you thought of being told there is nothing');
  }
}

/** @param {ChiefDraft} draft */
function wait(draft) {
  var about = draft.about ? ', about ' + Number(draft.about) + ' min' : '';
  var node = el('div', 'cos-wait', draft.state === 'failed' ? 'Your feedback is kept, but a new draft could not be written'
    : (draft.state === 'trying' ? 'Trying the result to draft your reply'
      : draft.again ? 'Drafting again from your feedback' : 'Drafting your reply') + about);
  node.setAttribute('role', 'status');
  return node;
}

/** @param {string} text @param {string} cls @param {() => void} press */
function button(text, cls, press) {
  var b = /** @type {HTMLButtonElement} */ (el('button', 'cos-btn ' + cls, text));
  b.type = 'button';
  b.addEventListener('click', press);
  return b;
}

var HINT = 'Not sent to the chat. You get a new draft from it.';
var HINT_NOTHING = 'Not sent to the chat.';
var HINT_LATE = 'Not sent to the chat. Rouh uses it for the next drafts.';

/** As tall as its words, with the conversation left where it was while it is measured.
 *  @param {HTMLTextAreaElement} box */
function fit(box) {
  var t = transcriptEl(), top = t ? t.scrollTop : 0;
  box.style.height = 'auto';
  box.style.height = (box.scrollHeight + 3) + 'px';
  if (t && t.scrollTop !== top) t.scrollTop = top;
}

/** Where they write what they thought of a draft: put into `into`, over the box or under the message it is about.
 *  @param {HTMLElement} into @param {number} id @param {string} hint
 *  @param {() => void} back @param {(again: boolean) => void} given
 *  @param {() => void} [going] on its way @param {() => void} [not] and not taken after all */
function tell(into, id, hint, back, given, going, not) {
  var box = /** @type {HTMLTextAreaElement} */ (el('textarea', 'cos-words cos-said'));
  box.id = 'cosSaid' + id;
  box.rows = 2;
  box.value = C.said[id] || '';
  box.placeholder = 'What did you think of it?';
  box.setAttribute('aria-label', 'What you thought of this draft');
  var line = el('div', 'cos-hint', hint);
  line.id = box.id + 'Hint';
  box.setAttribute('aria-describedby', line.id);
  var grow = function () { fit(box); };
  var give = button('Give feedback', 'cos-give', function () {
    var words = box.value.trim();
    if (!words || give.disabled) return;
    give.disabled = box.readOnly = true;
    if (going) going();
    fetch(FEEDBACK, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                      body: JSON.stringify({ draft: id, words: words }) }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.error || 'The server said ' + r.status + '.');
        delete C.said[id];
        given(!!j.again);
      });
    }, function () { throw new Error('Rouh could not be reached.'); }).catch(function (e) {
      if (not) not();
      give.disabled = box.readOnly = false;
      line.textContent = e.message;
      line.classList.add('cos-bad');
      line.setAttribute('role', 'alert');
    });
  });
  give.disabled = !box.value.trim();
  box.addEventListener('input', function () {
    C.said[id] = box.value;
    give.disabled = !box.value.trim();
    grow();
  });
  box.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); give.click(); }
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); back(); }
  });
  var acts = el('div', 'cos-acts');
  acts.appendChild(button('Back', 'cos-leave', back));
  acts.appendChild(give);
  [box, line, acts].forEach(function (n) { into.appendChild(n); });
  grow();
  box.focus({ preventScroll: true });
  keepEnd();
}

/** Under a message sent for them: Feedback, until they gave it. @param {HTMLElement} turn @param {any} sent */
export function chiefSent(turn, sent) {
  if (!sent || !sent.draft || sent.said) return;
  var foot = el('div', 'cos-about');
  turn.appendChild(foot);
  /** @param {boolean} [focus] */
  function closed(focus) {
    foot.textContent = '';
    var open = button('Feedback', 'cos-tell', function () {
      foot.textContent = '';
      tell(foot, Number(sent.draft), HINT_LATE, function () { closed(true); }, function () {
        // Said once, now; read back later, the button is simply gone.
        foot.textContent = '';
        var kept = el('div', 'cos-hint', 'Feedback given');
        kept.setAttribute('role', 'status');
        foot.appendChild(kept);
      });
    });
    foot.appendChild(open);
    if (focus) open.focus({ preventScroll: true });
  }
  closed();
}

var PAGE = '/anatomy/behaviour/mini-me';

/** How good the drafts have been: one ring, its arc and colour the score, the number inside.
 *  @param {number | null | undefined} score @param {'' | 'big' | 'small'} [size] */
export function ring(score, size) {
  var known = typeof score === 'number';
  var n = known ? Math.max(0, Math.min(100, Number(score))) : 0;
  var band = !known ? '' : n < 50 ? ' mm-red' : n < 70 ? ' mm-orange' : n < 90 ? ' mm-blue' : ' mm-green';
  var node = el('span', 'mm-ring' + band + (size ? ' mm-' + size : ''));
  var round = 2 * Math.PI * 23;
  node.innerHTML = '<svg viewBox="0 0 52 52" aria-hidden="true"' + (size === 'small' ? '' : ' class="mm-float"') + '>' +
    '<circle class="mm-track" cx="26" cy="26" r="23"/>' + (n > 0 ? '<circle class="mm-arc" cx="26" cy="26" r="23" stroke-dasharray="' +
    Math.max(0.01, round * n / 100).toFixed(2) + ' ' + round.toFixed(2) + '"/>' : '') + '</svg>';
  node.appendChild(el('span', 'mm-n', known ? n + '%' : '\u2013'));
  return node;
}
window.RouhRing = ring;

/** The ring beside a draft: a link to what is behind the number, and held, it says what the number is
 *  (`mini-ring` in `rouh/hold_help.json`). @param {ChiefDraft} draft */
function ringLink(draft) {
  var a = /** @type {HTMLAnchorElement} */ (el('a', 'cos-ring'));
  a.href = PAGE;
  var of = Number(draft.of) || 0;
  var said = typeof draft.score === 'number'
    ? draft.score + '% accurate over your last ' + (of === 1 ? 'reply' : of + ' replies')
    : 'No accuracy yet: it needs a reply of yours to compare with';
  a.title = said;
  a.setAttribute('data-holds', '');
  a.setAttribute('data-hold-name', typeof draft.score === 'number' ? said : 'No accuracy yet');
  a.setAttribute('aria-label', said + '. Open Mini Me');
  a.appendChild(ring(draft.score));
  a.addEventListener('click', function (e) {
    var host = window.RouhHeartbeatHost;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button || !host || !host.go) return;
    e.preventDefault();
    host.go(PAGE);
  });
  return a;
}

/** The choices an answer asked them to pick from in its own words, when it offered no replies (app/new_here.js),
 *  without the one the draft already speaks of. @param {ChiefDraft} draft */
function asked(draft) {
  var host = transcriptEl();
  var bodies = host ? host.querySelectorAll('.turn.assistant[data-msg="' + Number(draft.report) + '"] > .turn-body:not(.dots)') : [];
  var said = String(draft.text || '').toLowerCase();
  return (bodies.length ? choicesIn(bodies[bodies.length - 1]) : []).map(function (text, i) { return { i: i, text: text }; })
    .filter(function (o) { return said.indexOf(o.text.toLowerCase()) < 0; });
}

/** The messages Rouh sent for them, folded: from the first report it answered up to the newest one, which stays in
 *  sight with whatever they said themselves. Only words are folded; a card or a question stays where it is.
 *  Drawn again from what is on the screen, so it holds however the messages came. @param {HTMLElement | null} [into] */
export function chiefFolds(into) {
  var host = into || transcriptEl();
  if (!host) return;
  host.querySelectorAll(':scope > .cos-fold').forEach(function (b) { b.remove(); });
  host.querySelectorAll(':scope > .cos-hid').forEach(function (n) { n.classList.remove('cos-hid'); });
  if (!host.querySelector(':scope > .cos-auto')) return;
  var turns = /** @type {HTMLElement[]} */ ([].slice.call(host.querySelectorAll(':scope > .turn')));
  var from = -1, count = 0, lastAuto = -1;
  var close = function (/** @type {number} */ end) {
    if (count) fold(/** @type {HTMLElement} */ (host), turns, from, lastAuto, end, count);
    from = -1; count = 0; lastAuto = -1;
  };
  turns.forEach(function (t, i) {
    if (t.classList.contains('cos-auto')) {
      if (!count) from = i > 0 && turns[i - 1].classList.contains('assistant') ? i - 1 : i;
      count += 1;
      lastAuto = i;
    } else if (t.classList.contains('user')) close(i);
  });
  close(turns.length);
}

/** @param {HTMLElement} host @param {HTMLElement[]} turns @param {number} from @param {number} lastAuto @param {number} end @param {number} count */
function fold(host, turns, from, lastAuto, end, count) {
  // Up to the newest report after the last of them. While there is none yet, the report just answered and the
  // answer to it are the newest thing here, so they stay in sight and only what came before them folds.
  var to = -1;
  for (var i = end - 1; i > lastAuto && to < 0; i--) if (turns[i].classList.contains('notice')) to = i - 1;
  if (to < 0) {
    if (count < 2) return;
    count -= 1;
    to = lastAuto - 1;
    while (to > from && !turns[to].classList.contains('notice')) to--;
    to -= 1;
  }
  var hid = turns.slice(from, to + 1);
  var key = hid[0].getAttribute('data-msg') || String(from);
  var b = /** @type {HTMLButtonElement} */ (el('button', 'cos-fold'));
  b.type = 'button';
  b.innerHTML = CHEVRON;
  b.appendChild(document.createTextNode('Rouh answered for you ' + (count === 1 ? 'once' : count + ' times')));
  var set = function (/** @type {boolean} */ open) {
    b.setAttribute('aria-expanded', String(open));
    hid.forEach(function (t) { t.classList.toggle('cos-hid', !open); });
  };
  b.addEventListener('click', function () { C.open[key] = b.getAttribute('aria-expanded') !== 'true'; set(C.open[key]); });
  host.insertBefore(b, hid[0]);
  set(!!C.open[key]);
}
