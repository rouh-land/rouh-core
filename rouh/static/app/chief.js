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
     There it waits, unseen, until the box is empty. Arriving, it neither takes the focus nor can be sent by a press
     that was already on its way (`JUST`).
   - What they did with it is followed as they do it (`follow`): `mask` marks, letter by letter, what in the box is
     still the draft's. Untouched it is not their words yet: not kept as unsent, not a chat with a draft in the list
     (`boxHis`). Changed, it is. Cleared, or deleted by hand, it does not come back.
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
import { boxAt, boxWhose, growInput } from 'app/controls.js';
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
 *  @typedef {{ id: number, chat: string, text: string, option: number, was: string, mask: string, loved: boolean, at: number, draft: ChiefDraft }} InBox */

var FEEDBACK = '/api/chief-of-staff/feedback';

/** What they were writing about a draft, by its number, and which folds they opened. */
var C = { said: /** @type {Record<string, string>} */ ({}), open: /** @type {Record<string, boolean>} */ ({}) };
/** @type {InBox | null} */
var B = null;
/** What Clear took, for the browser's own undo. @type {InBox | null} */
var UNDO = null;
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
  if (live && F.node) tellShut();
  if (live && B && (!draft || draft.id !== B.id || draft.state !== 'ready')) letGo();
  if (had) had.remove();
  host.querySelectorAll('.cos-replaced').forEach(function (t) { t.classList.remove('cos-replaced'); });
  if (!draft) return;
  var node = /** @type {any} */ (draft.state === 'ready' ? el('div', 'cos-alts') : wait(draft));
  node.__draft = draft;
  node.setAttribute('data-draft', mark);
  host.appendChild(node);
  if (draft.state !== 'ready') { if (draft.again && draft.state === 'writing') instead(host, draft); }
  else if (live) placeSoon();
  else rest(node, draft);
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
/** @typedef {{ id: number, did: 'edited' | 'cleared', v?: string, m?: string, text?: string, option?: number }} Did */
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
  if (B && B.id === draft.id && B.chat === chat) return false;
  if (!chat || S.switching || chatsListOn() || String(S.sessionId || '') !== chat || boxWhose() !== chat) return true;
  if (S.dictating || A.boxWaiting || PICS.on || F.node) return true;
  var did = keptOf(chat, draft.id);
  if (did && did.did === 'cleared') { instead(host, draft); rest(node, draft); return false; }
  if (input.value.trim()) {
    // Their own words. Or the draft as they had changed it, back in the box.
    if (did && did.v === input.value && did.m) {
      B = { id: draft.id, chat: chat, text: did.text || String(draft.text || ''), option: Number(did.option), was: input.value, mask: did.m,
            loved: false, at: 0, draft: draft };
      instead(host, draft);
      rest(node, draft);
      paint();
    }
    return false;
  }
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
  UNDO = null;
  forkBtnPaint();
  paint();
  // A long one is read from its first word.
  if (document.activeElement !== input) input.scrollTop = 0;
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
 *  @param {boolean} [theirs] they did it with their own hands */
function follow(theirs) {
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
    if (left < Math.min(4, B.text.replace(/\s+/g, '').length)) {
      // Cleared, or deleted by hand: what they write now is their own, and it does not come back. Words the page itself
      // put there instead are theirs too, and the draft may come once the box is empty again.
      UNDO = B;
      B = null;
      if (theirs || !v.trim()) keepDid(UNDO.chat, { id: UNDO.id, did: 'cleared' });
      paint();
      return;
    }
    B.was = v;
    B.mask = mask;
    if (!drafted()) B.loved = false;
  }
  if (!drafted()) keepDid(B.chat, { id: B.id, did: 'edited', v: v, m: B.mask, text: B.text, option: B.option });
  paint();
}

document.addEventListener('input', function (e) {
  var input = box();
  if (!input || e.target !== input) return;
  if (B) { follow(e.isTrusted); return; }
  // Undone: it is as it was before Clear.
  if (UNDO && input.value === UNDO.was && UNDO.chat === boxAt() && (readyHere() || { id: 0 }).id === UNDO.id) {
    B = UNDO;
    UNDO = null;
    if (drafted()) {
      var all = keptAll();
      delete all[B.chat];
      try { window.localStorage.setItem(KEPT, JSON.stringify(all)); } catch (err) { /* this page still knows */ }
    }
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
var ENTERS = false;
document.addEventListener('pointerdown', function (e) {
  ENTERS = !!e.target && e.target === box() && document.activeElement !== box() && drafted();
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
  var input = box(), out = drafted();
  B = null;
  UNDO = null;
  if (out && input) {
    input.value = '';
    growInput();
    forkBtnPaint();
  }
  paint();
}

/** The box is to ask for a picture, or is done with it: a draft is no description of one. @param {boolean} on */
function chiefAside(on) {
  if (on && drafted()) letGo(); else placeSoon();
}

/* For the modules that run before this one (app/shared.js). */
shared.boxHis = boxHis;
shared.chiefPick = chiefPick;
shared.chiefAside = chiefAside;

/** Sent, in whatever way: the draft is over in this browser before the server has said so. */
document.addEventListener('rouh:box-sent', function () {
  if (!B) return;
  keepDid(B.chat, { id: B.id, did: 'cleared' });
  B = null;
  paint();
});
document.addEventListener('rouh:said', function () {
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
  var on = B && !F.node ? B : null, same = drafted();
  frame.classList.toggle('cos-drafted', !!B && same);
  var strip = $('cosBar');
  var of = on ? on.id + ':' + on.option : '';
  if (strip && strip.getAttribute('data-of') !== of) { strip.remove(); strip = null; }
  if (on && !strip) {
    strip = bar(on);
    strip.setAttribute('data-of', of);
    form.insertBefore(strip, frame);
  }
  if (strip) {
    strip.querySelectorAll('.cos-ring, .cos-love').forEach(function (n) { /** @type {HTMLElement} */ (n).hidden = !same; });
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

/** The words go, the files stay. Done as a deletion of theirs, so the browser's own undo brings the words back. */
function clear() {
  var input = box();
  if (!input) return;
  input.focus({ preventScroll: true });
  input.select();
  var gone = false;
  try { gone = document.execCommand('delete'); } catch (err) { /* cleared by hand below */ }
  if (!gone || input.value) {
    input.value = '';
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }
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
  if (!B || !form || !frame) return;
  var draft = B.draft, node = el('div', 'cos-about cos-over');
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
  tell(node, draft.id, HINT, function () {
    if (after()) return;
    var first = /** @type {HTMLElement | null} */ (document.querySelector('#cosBar .cos-tell'));
    if (first) first.focus({ preventScroll: true });
  }, function (again) {
    // The server has usually told every tab by now, and the old draft went with it.
    if (F.node !== node) return;
    if (B) keepDid(B.chat, { id: B.id, did: 'cleared' });
    letGo();
    if (!after() && again && readyHere() && (readyHere() || draft).id === draft.id) {
      chiefState({ id: draft.id, report: draft.report, state: 'writing', again: true });
    }
  }, function () { F.given = true; }, function () { F.given = false; });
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
