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
     still Rouh's, and of which choice. Untouched it is not their words yet: not kept as unsent, not a chat with a draft in the list
     (`boxHis`). Changed, it is. Cleared, or deleted by hand, it comes back only when they ask for it: Bring back stands
     where Clear stood (Petar, 26 December 2026: "After clearing I see no button to bring it back. Should have one") until
     a message is sent or a newer draft comes, and gives back just what was taken, before whatever they wrote since.
   - Nothing for them to do is no draft: no text in the box, a label over it with Correct and Feedback, and nothing that
     sends (the same day: "when there is nothing to do, don't make it text to submission. Just put a label above the
     input"). The server says so (`ChiefDraft.nothing`); it is never read out of the words here.
   - The strip over the box (`row`) has fixed places, and is there only while the draft or what is left of it is. What is
     always there stands at the left: two circles, Feedback, then Clear or the status. The owner, 26 December 2026: "when I clear,
     the feedback stays but the love it button disappears and the feedback hangs awkwardly ... maybe it should be after the
     two rings, before the clear/putback". What comes and goes is alone at the right end, one thing at a time (Love it,
     Correct, or the countdown), so nothing beside it moves. All of them are round as the box's own (`.tog`). The circles never go: "clearing does
     not remove the circle with percentages. just makes it colorless and faded". Bring back takes Clear's place. The dashed
     line round the box says it is Rouh's words and not sent.
   - The first circle is how good past drafts were, the second how likely they are to send this one as it stands
     (`rouh/chief_sure.py`): green from their bar up, yellow from 50, red below.
   - Where they let Rouh send what it is sure enough of, the draft says so for ten seconds first, with Stop. Any press on it,
     any letter, a file, speaking, or words of theirs in the box stop it as well (`hold`); the server sends it, never this page
     (`rouh/chief_drafter.py`), and knows of words left in the box (`ownWords`).
   - What else they could say comes with the draft, from the same drafter (`draft.others`), and stands at the end of the
     conversation (`choices`), in the rows the old suggested replies had: round marks for one or the other, the draft first
     among them, square ones for what can be added. The same day: "pressing the other suggestions does not automatically
     submit them. if I press different radio, the message edits. if I press different checkboxes, they stack in the input.
     I can also freely edit them after checking them. also I need to have the ability to return to original draft." So a
     press changes only Rouh's own part of the box (`press`), what they had changed in it comes back when that choice is
     pressed again (`mine`), and Original draft gives the draft as it came, with one press back to their own version
     (`own`). No press moves the strip: the box keeps the most room it has had (`ROOM`) until they type.
   - Feedback says what they thought of the draft. It goes by its own road (`/api/chief-of-staff/feedback`) to the
     drafter alone and never into the chat, and a new draft comes. Their files and any words of theirs in the box stay.
     What they are writing there is never taken away by a newer report: that waits until they are done.
   - A message Rouh sent for them, which they allow in Settings, is marked so, and a run of them with the reports
     they answered folds into one line (`chiefFolds`). */
import { $, chatsListOn, el } from 'app/helpers.js';
import { boxAt, boxWhose, growInput, screenHeight } from 'app/controls.js';
import { keepEnd, transcriptEl, updateJump } from 'app/transcript.js';
import { CHATS, forkBtnPaint, touchTyping } from 'app/chats.js';
import { S, send } from 'app/socket.js';
import { A } from 'app/voice.js';
import { PICS } from 'app/attachments.js';
import { shared } from 'app/shared.js';

/** @typedef {import('./protocol').ChiefDraft} ChiefDraft */
/** Some of the box's words with whose each letter is (`KEYS`). @typedef {{ v: string, m: string }} Words */
/** What of a draft is in the box: which draft and chat, its texts (the draft itself first, then its other choices), the box
 *  as it was last seen, whose each letter of it is, whether Love it was pressed, and when it came by itself. `mine` are the
 *  choices as they had changed them, by place, `own` the whole box before Original draft, `whole` the box when they had last
 *  touched nothing in it, `seen` the box before and after each press, for the browser's own undo.
 *  @typedef {{ id: number, chat: string, texts: string[], was: string, mask: string, loved: boolean, at: number, draft: ChiefDraft,
 *  mine: Record<string, Words>, own: Words | null, whole: Words | null, seen: Words[],
 *  late?: boolean, his?: string, back?: Did }} InBox `late`: it came while they were writing and they added it, before `his`.
 *  `back`: brought back after it was cleared, into a box that held `his`. */

/** Whose a letter in the box is: `0` theirs, `1` the draft's, then one letter for each other choice. */
var KEYS = '1abcdefghijklmnop';

var FEEDBACK = '/api/chief-of-staff/feedback', CORRECT = '/api/chief-of-staff/correct',
    HOLD = '/api/chief-of-staff/hold';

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
/** The most room the box has had since they last typed, so no press moves what stands over it. */
var ROOM = 0;
/** The feedback being written over the box, and what came meanwhile. */
var F = { node: /** @type {HTMLElement | null} */ (null), draft: /** @type {ChiefDraft | null} */ (null), given: false,
          next: /** @type {ChiefDraft | null | undefined} */ (undefined) };
/** How long after a draft came by itself a press of Send or Enter is taken for one meant for something else. */
var JUST = 900;

var CHEVRON = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"' +
  ' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';

/** What stands for a draft at the end of the conversation in `host`: its choices, or the line saying one is written again. Whatever is said goes above it. Read off the screen and never remembered, because a chat of the strip is put
 *  back as it was with its own.
 *  @param {HTMLElement | null} host */
export function chiefNode(host) {
  return /** @type {HTMLElement | null} */ (host ? host.querySelector(':scope > .cos-opts, :scope > .cos-wait') : null);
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
  if (had && had.getAttribute('data-draft') === mark) {
    if (live && draft) { news(had, draft); place(); }
    return;
  }
  if (live && F.node && !F.given && halfSaid()) {
    F.next = draft || null;
    var hint = F.node.querySelector('.cos-hint');
    if (hint) hint.textContent = HINT;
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
  if (!draft) return;
  var node = /** @type {any} */ (draft.state === 'ready' ? choices(draft) : wait(draft));
  node.__draft = draft;
  if (draft.state === 'ready') goes(draft);
  node.setAttribute('data-draft', mark);
  host.appendChild(node);
  if (draft.state === 'ready' && live) { placeSoon(); settled(); }
  if (quiet) return;
  // Following the end goes on as it was; somebody reading further up is not moved.
  keepEnd();
  updateJump();
}

/** The same, from a chat as it was read back: the report it answers carries it.
 *  @param {any[]} entries @param {boolean} [quiet] */
export function chiefFrom(entries, quiet) {
  var found = null;
  (entries || []).forEach(function (e) { if (e && e.chief) found = e.chief; });
  chiefState(found, quiet);
}

/* ---------- going by itself ---------- */

/** When a draft is to go, on this page's own clock. @param {ChiefDraft} draft */
function goes(draft) {
  draft.goes = draft.sends_in ? Date.now() + draft.sends_in * 1000 : 0;
}

/** The same draft, told again: it is to go by itself now, or not any more. @param {any} node @param {ChiefDraft} draft */
function news(node, draft) {
  var d = /** @type {ChiefDraft} */ (node.__draft);
  if (!d || draft.state !== 'ready') return;
  d.sends_in = draft.sends_in;
  d.waits = draft.waits;
  goes(d);
  settled();
  paint();
}

/** On its way while something here says it is theirs: it stops. */
function settled() {
  var d = readyHere();
  if (d && d.goes && (F.node || PICS.on || S.dictating || A.boxWaiting || ownNow() || (B && B.id === d.id && !drafted()))) halt();
}

/** They touched it: it is theirs to send now, whatever the bar. @param {boolean} [stop] by Stop: the place under the finger
 *  stays empty for a moment, so a second press on it is not Love it. */
function halt(stop) {
  var d = readyHere();
  if (!d || !d.goes) return;
  d.goes = 0;
  d.sends_in = undefined;
  if (stop) {
    REST = Date.now() + 1500;
    window.setTimeout(paint, 1520);
  }
  paint();
  var id = d.id, tries = 0;
  /** Said until it is heard: the server is who sends it. */
  var say = function () {
    fetch(HOLD, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ draft: id }) }).then(function (r) { if (r.status >= 500) throw new Error(''); })
      .catch(function () { if (++tries < 8) window.setTimeout(say, 700); });
  };
  say();
}

/** Until when the right end of the strip stays empty after Stop, and the clock that counts down. */
var REST = 0, CLOCK = 0;

/** The seconds left, in the one place they stand; nothing else is drawn again, so a press on Stop is never lost. */
function count() {
  var d = readyHere(), n = document.querySelector('#cosBar .cos-secs');
  if (!d || !d.goes || !n) { window.clearInterval(CLOCK); CLOCK = 0; return; }
  var words = 'Sends in ' + Math.max(1, Math.ceil((d.goes - Date.now()) / 1000));
  if (n.textContent !== words) n.textContent = words;
}

/** Whether words or files of their own are in this chat's box. */
function ownNow() { return !!boxHis().trim() || shared.attached.length > 0; }

/** What the server was last told of it, by chat. @type {Record<string, boolean>} */
var OWN = {};
/** The server is told when words or files of theirs come into the box and when they are gone: nothing is sent over them. */
function ownWords() {
  var chat = String(CHATS.active || '');
  if (!chat || S.switching || String(S.sessionId || '') !== chat || boxAt() !== chat) return;
  var on = ownNow();
  if (on === !!OWN[chat]) return;
  if (send({ type: 'chief_writing', on: on }) !== false) OWN[chat] = on;
}
document.addEventListener('rouh:files', function () { settled(); ownWords(); });
// A press on the draft, or into its text, and the first letter: before anything else is done with it.
document.addEventListener('pointerdown', function (e) {
  var t = /** @type {Element | null} */ (e.target), d = readyHere();
  if (d && d.goes && t && t.closest && !t.closest('.cos-stop') && t.closest('#cosBar, #cosLate, #input, .cos-opts, #dictateBtn, #micBtn')) halt();
}, true);
document.addEventListener('keydown', function (e) {
  if (e.target === box() && !e.metaKey && !e.ctrlKey && !e.altKey) halt();
}, true);

/* ---------- in the box ---------- */

function box() { return /** @type {HTMLTextAreaElement | null} */ ($('input')); }

/* What they did with the draft waiting in each chat, kept in this browser so a page loaded again still knows: the words
   they changed it to with whose each letter is, or that they cleared it. One per chat, the newest thirty. */
var KEPT = 'rouh.cos';
/** `v` and `m` are the words and whose each letter is: of `edited` the whole box, of `cleared` what was taken out, which
 *  stood at `at` in a box that then held `left`, not said when they took it out by hand. `cleared` without them is over, and is not brought back.
 *  `took` is another choice nobody touched, in the box in the draft's place.
 *  @typedef {{ id: number, did: 'edited' | 'took' | 'cleared', v?: string, m?: string, late?: boolean, at?: number, left?: string,
 *  mine?: Record<string, Words>, own?: Words | null }} Did */
/** @returns {Record<string, Did>} */
function keptAll() {
  try { return JSON.parse(window.localStorage.getItem(KEPT) || '{}') || {}; } catch (err) { return {}; }
}
/** @param {string} chat @param {number} id @returns {Did | null} */
function keptOf(chat, id) {
  var k = /** @type {any} */ (keptAll()[chat]);
  if (!k || k.id !== id) return null;
  // Kept before the choices had letters of their own: what was in the box is only known to be over.
  return 'option' in k && k.option >= 0 ? { id: id, did: 'cleared' } : k;
}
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
    if (did.v) over(draft, chat, did);
    show();
    return false;
  }
  if (input.value.trim()) {
    // Their own words. Or the draft as they had changed it, back in the box.
    if (did && did.v === input.value && did.m) {
      B = made(draft, input.value, did.m, did);
      lateGone();
      paint();
    } else if (!did || did.did === 'took') lateShow(node, draft);
    return false;
  }
  // Speaking is writing: what they say comes into the box when they stop, and the draft waits over it till then.
  if (S.dictating || A.boxWaiting) { if (!did) lateShow(node, draft); return true; }
  if (keptWords(chat)) return true;
  if (did && did.did === 'took' && did.v && did.m) put(draft, did.v, did.m, 0, did);
  else fresh(draft, Date.now());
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
  window.setTimeout(ownWords, 400);
});
document.addEventListener('rouh:chats-list', placeSoon);

/** What more they write goes after it: a new line after a list, a space after anything else. @param {string} text */
function tail(text) { return /(^|\n)[ \t]*([-*\u2022]|\d+[.)])[ \t][^\n]*$/.test(text) ? '\n' : ' '; }

/** Everything a draft can put in the box, by place: the draft itself, then its other choices. @param {ChiefDraft} draft */
function textsOf(draft) {
  return [String(draft.text || '')].concat((draft.others && draft.others.options) || []).map(function (t) { return String(t).trim(); });
}

/** @param {ChiefDraft} draft */
function many(draft) { return !!draft.others && draft.others.mode === 'many'; }

/** @param {ChiefDraft} draft @param {string} v @param {string} m @param {Did | null} [did] what was kept of it @returns {InBox} */
function made(draft, v, m, did) {
  return { id: draft.id, chat: String(CHATS.active || ''), texts: textsOf(draft), was: v, mask: m, loved: false, at: 0, draft: draft,
           mine: Object.assign({}, did && did.mine), own: (did && did.own) || null, whole: null, seen: [], late: !!(did && did.late) };
}

/** One of its texts, untouched. @param {string} text @param {number} k @returns {Words} */
function plain(text, k) { return { v: text, m: KEYS[k].repeat(text.length) }; }

/** The draft itself, as it came. @param {ChiefDraft} draft @param {number} at when it came by itself, or 0 */
function fresh(draft, at) {
  var text = textsOf(draft)[0], more = tail(text);
  put(draft, text + more, plain(text, 0).m + '0', at);
}

/** @param {ChiefDraft} draft @param {string} v @param {string} m @param {number} at @param {Did | null} [did] */
function put(draft, v, m, at, did) {
  var input = box();
  if (!input) return;
  // No `input` event: nobody typed it, so nothing that answers their typing is asked.
  input.value = v;
  try { input.setSelectionRange(v.length, v.length); } catch (err) { /* a box may refuse */ }
  B = made(draft, v, m, did);
  B.at = at;
  OVER = null;
  lateGone();
  LATE.id = 0;
  UNDO = null;
  ROOM = 0;
  forkBtnPaint();
  paint();
  // A long one is read from its first word.
  if (document.activeElement !== input || input.classList.contains('folded')) input.scrollTop = 0;
}

/* ---------- one that came while they were writing ---------- */

/** The draft over the box, to be read, while their own words are in it. Nothing in the box moves: it takes its room from
 *  the conversation, and the cursor stays where it is.
 *  @param {HTMLElement} node @param {ChiefDraft} draft */
function lateShow(node, draft) {
  var form = $('composer'), frame = $('composerBox'), had = $('cosLate');
  if (!form || !frame || (had && had.getAttribute('data-of') === String(draft.id))) return;
  lateGone();
  LATE.id = draft.id;
  halt();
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
  node.hidden = true;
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
    fresh(draft, 0);
    if (B) /** @type {InBox} */ (B).late = true;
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
    B = made(draft, input.value, plain(text, 0).m + '0'.repeat(his.length + 1));
    B.late = true;
    B.his = his;
    UNDO = null;
    lateGone();
    follow();
    if (document.activeElement !== input && !touchTyping()) input.focus({ preventScroll: true });
    input.setSelectionRange(from + head.length, to + head.length);
    input.scrollTop = top + input.scrollHeight - tall;
  }
  show();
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
  B = made(o.draft, now, '0'.repeat(at) + m + '0'.repeat(his.length - at), did);
  B.his = input.value;
  B.back = did;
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
  show();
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

/** Whether the box holds nothing but Rouh's own words, each choice in it whole. */
function drafted() {
  var input = box();
  return !!B && !!input && untouched(B, input.value);
}

/** @param {InBox} b @param {string} v */
function untouched(b, v) {
  if (!v.trim() || v.length !== b.mask.length) return false;
  for (var i = 0; i < v.length; i++) if (b.mask[i] === '0' && v[i].trim()) return false;
  return b.texts.every(function (_t, k) { return b.mask.indexOf(KEYS[k]) < 0 || wholeAt(b, k, v) >= 0; });
}

/** Where a choice stands in the box letter for letter, or -1. @param {InBox} b @param {number} k @param {string} v */
function wholeAt(b, k, v) {
  var a = b.mask.indexOf(KEYS[k]), n = b.texts[k].length;
  return a >= 0 && v.slice(a, a + n) === b.texts[k] && b.mask.slice(a, a + n) === KEYS[k].repeat(n) ? a : -1;
}

/** Whether a choice is in the box, whatever of it they changed. @param {number} k */
function inBox(k) { return !!B && B.mask.indexOf(KEYS[k]) >= 0; }

/** Where a choice stands in the box, and whether it is whole. What they wrote inside it is part of it, and so is what they
 *  put in place of its first or its last words, up to the end of that line.
 *  @param {InBox} b @param {number} k @returns {{ a: number, z: number, whole: boolean }} */
function rangeOf(b, k) {
  var m = b.mask, v = b.was, t = b.texts[k], c = KEYS[k], a = m.indexOf(c), z = m.lastIndexOf(c) + 1;
  if (wholeAt(b, k, v) === a) return { a: a, z: z, whole: true };
  var left = '';
  for (var i = a; i < z; i++) if (m[i] === c) left += v[i];
  if (left.slice(0, 3) !== t.slice(0, 3)) while (a > 0 && m[a - 1] === '0' && v[a - 1] !== '\n') a--;
  if (left.slice(-3) !== t.slice(-3)) while (z < v.length && m[z] === '0' && v[z] !== '\n') z++;
  return { a: a, z: z, whole: false };
}

/** What they changed in the choices in the box is kept, so pressing one of them again gives their version. @param {InBox} b */
function keepMine(b) {
  b.texts.forEach(function (_t, k) {
    if (b.mask.indexOf(KEYS[k]) < 0) return;
    var at = rangeOf(b, k);
    if (at.whole) delete b.mine[k]; else b.mine[k] = { v: b.was.slice(at.a, at.z), m: b.mask.slice(at.a, at.z) };
  });
}

/** The words of theirs in the box: all of it, but nothing while it holds a draft nobody touched. */
function boxHis() {
  var input = box();
  return !input || drafted() ? '' : input.value;
}

/** The box as it is now against the box as it was last seen: which of Rouh's letters are still there.
 *  @param {boolean} [theirs] they did it with their own hands
 *  @param {{ v: string, m: string, at: number }} [out] it was just taken out whole: the words that went, and where from */
function follow(theirs, out) {
  var input = box();
  if (!B || !input) return;
  var v = input.value, was = B.was;
  if (v !== was && !LATE.moving) halt();
  if (v !== was) {
    var a = 0, z = 0, most = Math.min(v.length, was.length);
    while (a < most && v[a] === was[a]) a++;
    while (z < most - a && v[v.length - 1 - z] === was[was.length - 1 - z]) z++;
    var mask = B.mask.slice(0, a) + '0'.repeat(v.length - a - z) + B.mask.slice(was.length - z);
    // A few letters left of a choice are not the choice any more.
    B.texts.forEach(function (t, k) {
      var left = 0;
      for (var i = 0; i < v.length; i++) if (mask[i] === KEYS[k] && v[i].trim()) left++;
      if (left < Math.min(4, t.replace(/\s+/g, '').length)) mask = mask.split(KEYS[k]).join('0');
    });
    if (out || !/[^0]/.test(mask)) {
      // Cleared, or deleted by hand: what they write now is their own, and it does not come back. Words the page itself
      // put there instead are theirs too, and the draft may come once the box is empty again.
      var gone = UNDO = B;
      keepMine(gone);
      B = null;
      if (theirs || !v.trim()) {
        var took = out || tookOf(gone, was.length - a - z);
        var did = /** @type {Did} */ ({ id: gone.id, did: 'cleared', late: gone.late, v: took.v, m: took.m, at: took.at, left: out ? v : undefined,
                                        mine: gone.mine, own: gone.own });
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
  if (drafted()) B.whole = { v: v, m: B.mask };
  remember();
  paint();
}

/** What is in the box, for a page loaded again: nothing when it is the draft as it came. */
function remember() {
  if (!B) return;
  var same = drafted();
  if (same && first() && !Object.keys(B.mine).length && !B.own) { forgetDid(B.chat); return; }
  keepDid(B.chat, { id: B.id, did: same ? 'took' : 'edited', v: B.was, m: B.mask, late: B.late, mine: B.mine, own: B.own });
}

/** Whether the box says just what the draft said. */
function first() {
  var input = box();
  return !!B && !!input && input.value.trim() === B.texts[0];
}

/** What went when they deleted the draft by hand: Rouh's words alone when they stood whole beside words of theirs, all of the
 *  text when most of it went at once, and the box as it was before they touched it when they took it out letter by letter.
 *  @param {InBox} b the box before it @param {number} many how many letters went at once @returns {Words & { at: number }} */
function tookOf(b, many) {
  var it = wholeIn(b);
  if (it) return { v: b.was.slice(it[0], it[1]), m: b.mask.slice(it[0], it[1]), at: it[0] };
  if (many * 2 >= b.was.trim().length) return { v: b.was, m: b.mask, at: 0 };
  return Object.assign({ at: 0 }, b.whole || plain(b.texts[0], 0));
}

document.addEventListener('input', function (e) {
  var input = box();
  if (!input || e.target !== input) return;
  window.setTimeout(ownWords, 0);
  if (LATE.moving) return;
  // Typed: the box is as tall as its words again.
  if (e.isTrusted) ROOM = 0;
  if (B && /^history/.test(/** @type {InputEvent} */ (e).inputType || '')) {
    // A press on a choice undone, or done again: whose each letter is comes back with it.
    var was = B.seen.filter(function (w) { return w.v === input.value; }).pop();
    if (was) { B.was = was.v; B.mask = was.m; }
  }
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
    // On a phone the first press opens the folded box, and the cursor goes to the word that was pressed (app/controls.js).
    !box().classList.contains('folded') && (document.activeElement !== box() || (/** @type {PointerEvent} */ (e).pointerType !== 'mouse' && PRESSED !== B.id));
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

/** Asked as a message goes: what they did with the draft in it, and which of its other choices are in the words, or null
 *  when nothing of it is. @param {string} text @returns {import('./protocol').ChiefPick | null} */
function chiefPick(text) {
  follow();
  if (!B || B.chat !== boxAt()) return null;
  var took = [];
  for (var k = 1; k < B.texts.length; k++) if (inBox(k)) took.push(k - 1);
  if (took.length) return { draft: B.id, choice: 'picked', took: took };
  return { draft: B.id, choice: text !== B.texts[0] ? 'edited' : B.loved ? 'loved' : 'sent' };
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
document.addEventListener('rouh:box-sent', function () { window.setTimeout(ownWords, 0); });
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

/* The strip's icons, drawn as the box's own are. */
var ICONS = {
  clear: '<path d="M6 6l12 12M18 6L6 18"/>',
  back: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
  first: '<path d="M7 3.500h7l4.500 4.500v12.500H7a1.500 1.500 0 0 1-1.500-1.500V5A1.500 1.500 0 0 1 7 3.500z"/><path d="M9 12h6M9 16h4"/>',
  mine: '<path d="M4.500 19.500l1-4.200L16 4.800a1.900 1.900 0 0 1 2.700 0l.5.5a1.900 1.900 0 0 1 0 2.700L8.700 18.500z"/><path d="M14 7l3 3"/>',
  tell: '<path d="M20.500 11.500a8 8 0 0 1-11.600 7.100L4 20l1.400-4.600a8 8 0 1 1 15.100-3.900z"/><path d="M8.500 11.500h.010M12.500 11.500h.010M16.500 11.500h.010" stroke-width="2.200"/>',
  love: '<path d="M12 20s-7.500-4.600-7.500-10A4.300 4.300 0 0 1 12 7.300 4.300 4.300 0 0 1 19.500 10c0 5.400-7.500 10-7.500 10z"/>',
  right: '<path d="M5 12.500l4.500 4.500L19 7"/>'
};

/** One of the box's round buttons, with a drawing on it and its name for a pointer and a screen reader.
 *  @param {string} name @param {keyof typeof ICONS} icon @param {string} cls @param {() => void} act */
function round(name, icon, cls, act) {
  var b = /** @type {HTMLButtonElement} */ (el('button', 'tog ' + cls));
  b.type = 'button';
  b.innerHTML = '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8"' +
    ' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICONS[icon] + '</svg>';
  named(b, name);
  b.addEventListener('click', act);
  return b;
}

/** @param {HTMLElement} b @param {string} name */
function named(b, name) {
  if (b.title === name) return;
  b.title = name;
  b.setAttribute('aria-label', name);
}

/** The strip over the box, and the line round it. */
function paint() {
  var form = $('composer'), frame = $('composerBox'), input = box();
  if (!form || !frame || !input) return;
  var on = B && !F.node ? B : null, same = drafted(), o = !B && !F.node ? OVER : null;
  frame.classList.toggle('cos-drafted', !!B && same);
  var strip = $('cosBar'), draft = on ? on.draft : o ? o.draft : null;
  var of = draft ? String(draft.id) : '';
  if (strip && strip.getAttribute('data-of') !== of) { strip.remove(); strip = null; }
  if (draft && !strip) {
    strip = draft.nothing ? nothingRow(draft) : row(draft);
    strip.setAttribute('data-of', of);
    form.insertBefore(strip, frame);
  }
  if (strip && draft && !draft.nothing) {
    /** @param {string} cls @param {boolean} show */
    var at = function (cls, show) {
      var n = /** @type {HTMLButtonElement} */ (/** @type {HTMLElement} */ (strip).querySelector(cls));
      n.hidden = !show;
      return n;
    };
    strip.classList.toggle('cos-off', !on);
    var going = !!on && same && !!draft.goes, rest = REST > Date.now();
    at('.cos-stop', going);
    if (going && !CLOCK) { count(); CLOCK = window.setInterval(count, 200); }
    var waits = /** @type {HTMLElement} */ (strip.querySelector('.cos-waits'));
    waits.hidden = !on || !same || !draft.waits;
    if (draft.waits) { waits.title = draft.waits; waits.setAttribute('data-hold-name', draft.waits); }
    // Beside words of theirs it takes only the draft, and says so.
    named(at('.cos-clear', !!on), apart() ? 'Clear draft' : 'Clear');
    at('.cos-return', !on);
    at('.cos-first', !!on && !first());
    at('.cos-mine', !!on && first() && !!on.own);
    at('.cos-love', !going).disabled = !same || rest;
    var says = $('cosSays'), words = going ? 'Drafted for you. It is sent in a few seconds unless you stop it.' : same ? 'Drafted for you, not sent.' : '';
    if (says && says.textContent !== words) says.textContent = words;
  }
  room(!!draft && !draft.nothing);
  show();
}

/** The box as tall as its words, and never less than it has been while the draft stands, until they type.
 *  @param {boolean} held */
function room(held) {
  var input = /** @type {HTMLTextAreaElement} */ (box());
  if (!held) ROOM = 0;
  input.style.marginBottom = '';
  growInput();
  if (!held) return;
  hold();
  // Bigger box, which only a long draft has, makes room for itself above the words after this.
  requestAnimationFrame(function () { if (ROOM) hold(); });
}

function hold() {
  var input = /** @type {HTMLTextAreaElement} */ (box());
  if (!$('cosBar') || !input.offsetHeight) return;
  // Under the words, not as their least height: how much they need is measured by others too (`growInput`).
  input.style.marginBottom = '';
  var css = getComputedStyle(input), under = parseFloat(css.marginBottom) || 0, tall = input.offsetHeight + (parseFloat(css.marginTop) || 0);
  ROOM = Math.max(ROOM, tall);
  if (ROOM > tall) input.style.marginBottom = (under + ROOM - tall) + 'px';
}
// Another width, or a phone's keyboard: what it had room for before says nothing now.
[window, window.visualViewport].forEach(function (w) {
  if (w) w.addEventListener('resize', function () { if (ROOM) { ROOM = 0; paint(); } });
});
document.addEventListener('rouh:box-folds', function () { if (ROOM) { ROOM = 0; paint(); } });

/** The places of the strip, always the same: the two circles, Feedback, Clear or Bring back, the way back to the draft as it
 *  came or to their own version of it, and at the right end Love it, or the seconds until it goes and Stop.
 *  @param {ChiefDraft} draft */
function row(draft) {
  var node = el('div', 'cos-bar');
  node.id = 'cosBar';
  node.setAttribute('role', 'group');
  node.setAttribute('aria-label', 'The drafted message in the box');
  node.appendChild(ringLink(draft));
  node.appendChild(sureLink(draft));
  var back = round('Bring back', 'back', 'cos-return', bringBack);
  // The press leaves the cursor in what they are writing, and the keyboard up on a phone.
  back.addEventListener('mousedown', function (e) { e.preventDefault(); });
  var waits = el('span', 'cos-waits', 'Waits for you'), end = el('div', 'cos-end');
  waits.setAttribute('data-holds', '');
  var stop = button('', 'cos-stop', function () { halt(true); });
  stop.setAttribute('aria-label', 'Stop, do not send this for me');
  stop.appendChild(el('span', 'cos-secs'));
  stop.appendChild(el('b', '', 'Stop'));
  // The box keeps the cursor and a phone its keyboard.
  stop.addEventListener('mousedown', function (e) { e.preventDefault(); });
  [waits, stop, round('Love it, send', 'love', 'cos-love', love)].forEach(function (n) { end.appendChild(n); });
  [round('Feedback', 'tell', 'cos-tell', feedback), round('Clear', 'clear', 'cos-clear', clear), back, round('Original draft', 'first', 'cos-first', original),
   round('Back to my version', 'mine', 'cos-mine', mine), end].forEach(function (b) { node.appendChild(b); });
  var says = el('span', 'sr-only');
  says.id = 'cosSays';
  says.setAttribute('role', 'status');
  node.appendChild(says);
  return node;
}

/** Nothing for them to do: said where Clear would stand, and nothing to send. @param {ChiefDraft} draft */
function nothingRow(draft) {
  var node = el('div', 'cos-bar cos-nothing'), says = el('span', 'cos-says', 'No answer needed');
  node.id = 'cosBar';
  node.setAttribute('role', 'group');
  node.setAttribute('aria-label', 'No answer needed');
  says.setAttribute('role', 'status');
  node.appendChild(ringLink(draft));
  node.appendChild(sureLink(draft));
  node.appendChild(round('Feedback', 'tell', 'cos-tell', feedback));
  node.appendChild(says);
  node.appendChild(within(el('div', 'cos-end'), round('Correct', 'right', 'cos-right', function () { correct(draft, says); })));
  // Whatever is pressed here, what they are writing keeps the cursor.
  node.addEventListener('mousedown', function (e) { e.preventDefault(); });
  return node;
}

/** Where Rouh's words stand whole among words of theirs, or null: changed inside, or alone in the box.
 *  @returns {[number, number] | null} */
function apart() {
  return B ? wholeIn(B) : null;
}

/** @param {InBox} b the box as it was last seen @returns {[number, number] | null} */
function wholeIn(b) {
  var v = b.was, m = b.mask, from = m.search(/[^0]/), to = m.length;
  while (to > 0 && m[to - 1] === '0') to--;
  if (from < 0) return null;
  for (var i = from; i < to; i++) if (m[i] === '0' && v[i].trim()) return null;
  if (!b.texts.every(function (_t, k) { return m.indexOf(KEYS[k]) < 0 || wholeAt(b, k, v) >= 0; })) return null;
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
  // On a phone the keyboard stays as it was: coming up, it would move everything the press was on.
  var here = document.activeElement === input || !touchTyping();
  LATE.moving = true;
  if (here) {
    input.focus({ preventScroll: true });
    if (it) input.setSelectionRange(it[0], it[1]); else input.select();
    try { document.execCommand('delete'); } catch (err) { /* cleared by hand below */ }
  }
  if (input.value !== left) {
    input.value = left;
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }
  LATE.moving = false;
  if (it && here) input.setSelectionRange(at, at);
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

/* ---------- what else they could say ---------- */

var TICK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  '<path d="M5 12.500l4.500 4.500L19 7"/></svg>';

/** The draft's choices, in the rows the suggested replies had: either/or with the draft itself first, or what can be added
 *  to it. Out of sight until the draft is in the box. @param {ChiefDraft} draft */
function choices(draft) {
  var add = many(draft), texts = textsOf(draft), node = el('div', 'rp cos-opts rp-' + (add ? 'many' : 'one'));
  node.hidden = true;
  if (texts.length < 2 || draft.nothing) return node;
  var list = el('div', 'rp-list');
  list.setAttribute('role', add ? 'group' : 'radiogroup');
  list.setAttribute('aria-label', add ? 'Add to the message' : 'What the message says');
  texts.forEach(function (text, k) {
    if (add && !k) return;
    var b = /** @type {HTMLButtonElement} */ (el('button', 'rp-opt cos-opt')), mark = el('span', 'rp-mark');
    b.type = 'button';
    b.setAttribute('role', add ? 'checkbox' : 'radio');
    b.setAttribute('aria-checked', 'false');
    b.setAttribute('data-k', String(k));
    mark.setAttribute('aria-hidden', 'true');
    b.appendChild(mark);
    b.appendChild(el('span', 'rp-words', text.replace(/\s+/g, ' ')));
    // The box keeps the cursor, and a phone its keyboard as it was.
    b.addEventListener('mousedown', function (e) { e.preventDefault(); });
    b.addEventListener('click', function (e) { press(draft, k, e.detail > 0); });
    list.appendChild(b);
  });
  node.appendChild(list);
  return node;
}

/** Which of them is in the box now, and whether they are to be seen at all. */
function show() {
  var node = /** @type {any} */ (chiefNode($('transcript'))), draft = node && node.__draft;
  if (!draft || draft.state !== 'ready' || !node.classList.contains('cos-opts')) return;
  var out = !node.firstChild || !!$('cosLate') || !((B && B.id === draft.id) || (OVER && OVER.draft.id === draft.id));
  if (node.hidden !== out) { node.hidden = out; node.classList.toggle('is-open', !out); keepEnd(); }
  node.querySelectorAll('.cos-opt').forEach(function (/** @type {HTMLElement} */ b) {
    var on = inBox(Number(b.getAttribute('data-k')));
    /** @type {HTMLButtonElement} */ (b).disabled = !!F.node;
    if (b.getAttribute('aria-checked') === String(on)) return;
    b.setAttribute('aria-checked', String(on));
    b.classList.toggle('is-chosen', on);
    /** @type {HTMLElement} */ (b.firstChild).innerHTML = on && many(draft) ? TICK : '';
  });
}

/** One of them pressed. Either/or: it goes where the one before it stood. To add: on a line of its own at the end, or out
 *  again. Nothing is sent, and no word of theirs is touched but inside the one that gives way, which comes back as they
 *  had it when it is pressed again. @param {ChiefDraft} draft @param {number} k @param {boolean} hand not by the keyboard */
function press(draft, k, hand) {
  var input = box();
  if (!input || F.node || $('cosLate') || !((B && B.id === draft.id) || (OVER && OVER.draft.id === draft.id))) return;
  if (B) follow();
  var b = B;
  if (!b) {
    // Cleared: it starts again from what they wrote since, if anything.
    var did = OVER && OVER.did;
    b = made(draft, input.value, '0'.repeat(input.value.length), did);
    if (did && did.v && did.m && /0/.test(did.m) && did.v.split('').some(function (c, i) { return did.m && did.m[i] === '0' && !!c.trim(); })) b.own = { v: did.v, m: did.m };
  }
  var add = many(draft), v = b.was, m = b.mask, here = -1;
  keepMine(b);
  if (add) here = m.indexOf(KEYS[k]) >= 0 ? k : -1;
  else b.texts.forEach(function (_t, i) { if (m.indexOf(KEYS[i]) >= 0) here = i; });
  if (!add && here === k) return;
  var w = b.mine[k] || plain(b.texts[k], k), a = 0, z = 0;
  if (here >= 0) {
    var at = rangeOf(b, here);
    a = at.a;
    z = at.z;
    if (add) {
      // Out again, with the line it stood on.
      w = { v: '', m: '' };
      if (a > 0 && v[a - 1] === '\n') a--; else if (v[z] === '\n') z++;
    }
  } else if (!v.trim()) {
    z = v.length;
    w = { v: w.v + tail(w.v), m: w.m + '0' };
  } else if (add) {
    a = v.replace(/\s+$/, '').length;
    z = v.length;
    w = { v: '\n' + w.v + ' ', m: '0' + w.m + '0' };
  } else w = { v: w.v + '\n', m: w.m + '0' };
  write(b, v.slice(0, a) + w.v + v.slice(z), m.slice(0, a) + w.m + m.slice(z), hand, add ? a + w.v.length : a + w.v.trim().length);
}

/** The draft as it came, alone in the box. What stood there stays one press away. */
function original() {
  if (!B) return;
  follow();
  if (!B) return;
  var b = /** @type {InBox} */ (B), t = b.texts[0];
  if (!drafted()) b.own = { v: b.was, m: b.mask };
  b.mine = {};
  write(b, t + tail(t), plain(t, 0).m + '0', true, t.length + 1);
}

/** And back to what they had made of it. */
function mine() {
  var b = B, own = b && b.own;
  if (!b || !own) return;
  b.own = null;
  write(b, own.v, own.m, true, own.v.length);
}

/** The box says this now, by a press of theirs: done as typing of theirs where the cursor is in it, so the browser's own undo
 *  works. @param {InBox} b @param {string} v @param {string} m @param {boolean} hand @param {number} to where the cursor goes */
function write(b, v, m, hand, to) {
  var input = /** @type {HTMLTextAreaElement} */ (box()), was = input.value, from = listTop(), a = 0, z = 0, most = Math.min(v.length, was.length);
  if (hand && !touchTyping()) input.focus({ preventScroll: true });
  while (a < most && v[a] === was[a]) a++;
  while (z < most - a && v[v.length - 1 - z] === was[was.length - 1 - z]) z++;
  if (/[^0]/.test(b.mask)) b.seen.push({ v: was, m: b.mask });
  // The last of Rouh's words taken out by hand: as after Clear, they can be brought back.
  var gone = !/[^0]/.test(m) ? /** @type {Did} */ ({ id: b.id, did: 'cleared', late: b.late, v: was, m: b.mask, at: 0, mine: b.mine, own: b.own }) : null;
  b.was = v;
  b.mask = m;
  b.loved = false;
  b.at = 0;
  b.seen.push({ v: v, m: m });
  b.seen = b.seen.slice(-40);
  // Known before the words are in it: what nobody touched is not theirs, so nobody keeps it as unsent.
  B = gone ? null : b;
  OVER = gone ? { draft: b.draft, chat: b.chat, did: gone } : null;
  UNDO = null;
  LATE.moving = true;
  if (document.activeElement === input) {
    input.setSelectionRange(a, was.length - z);
    try { document.execCommand(a < v.length - z ? 'insertText' : 'delete', false, v.slice(a, v.length - z)); } catch (err) { /* put in below */ }
  }
  if (input.value !== v) {
    input.value = v;
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }
  LATE.moving = false;
  if (document.activeElement === input) input.setSelectionRange(to, to);
  if (gone) { keepDid(b.chat, gone); paint(); show(); } else follow();
  forkBtnPaint();
  // What was put in is in sight: a line added stands at the end, anything else is read from its first word.
  input.scrollTop = m.length && many(b.draft) && to > b.texts[0].length + 2 ? input.scrollHeight : 0;
  keepEnd();
  if (from !== null) stay(from);
}

/** Where the choices stand on the screen, or null. */
function listTop() {
  var node = chiefNode($('transcript'));
  return node && !node.hidden && node.firstChild ? node.getBoundingClientRect().top : null;
}

/** The box grew by the line a press added: the choices stay under the finger, for as long as there is room under them, clear
 *  of what floats at the conversation's foot. @param {number} from */
function stay(from) {
  var t = transcriptEl(), node = chiefNode(t), top = listTop();
  if (!t || !node || top === null || top >= from) return;
  var by = Math.min(from - top, t.getBoundingClientRect().bottom - node.getBoundingClientRect().bottom - 36);
  if (by <= 0) return;
  node.style.marginBottom = ((parseFloat(node.style.marginBottom) || 0) - by) + 'px';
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
  halt();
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
  var node = el('div', 'cos-wait', !draft.again ? '' : draft.state === 'failed' ? 'Your feedback is kept, but a new draft could not be written'
    : 'Drafting again from your feedback');
  // Only what they asked for themselves is waited for in sight. Any other draft is not there until it is there.
  if (draft.again) node.setAttribute('role', 'status'); else node.hidden = true;
  return node;
}

/** @param {string} text @param {string} cls @param {() => void} press */
function button(text, cls, press) {
  var b = /** @type {HTMLButtonElement} */ (el('button', 'cos-btn ' + cls, text));
  b.type = 'button';
  b.addEventListener('click', press);
  return b;
}

var HINT = 'Not sent to the chat. Mini Me learns from it.';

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
  box.placeholder = 'What did you think of the draft?';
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

/** Under a message Mini Me sent by itself: Feedback, until they gave it, and beside it one press that ends the sending, for as
 *  long as it is on. @param {HTMLElement} turn @param {any} sent */
export function chiefSent(turn, sent) {
  if (!sent || !sent.draft || (sent.said && !sent.auto)) return;
  var foot = el('div', 'cos-about'), off = el('div', 'cos-about');
  var row = el('div', 'cos-under');
  if (!sent.said) row.appendChild(foot);
  row.appendChild(off);
  turn.appendChild(row);
  if (sent.auto) {
    var stop = button('Stop sending for me', 'cos-tell cos-never', function () {
      stop.disabled = true;
      fetch('/api/settings/chief-of-staff', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                                              body: JSON.stringify({ auto: false }) }).then(function (r) {
        if (!r.ok) throw new Error('');
        // Off everywhere, so the button is gone from every message, and said once, here.
        document.querySelectorAll('.cos-never').forEach(function (b) { if (b !== stop) b.remove(); });
        off.textContent = '';
        var kept = el('div', 'cos-hint', 'It sends nothing by itself now.');
        kept.setAttribute('role', 'status');
        off.appendChild(kept);
      }).catch(function () { stop.disabled = false; stop.textContent = 'Not saved. Try again'; });
    });
    off.appendChild(stop);
  }
  if (sent.said) return;
  /** @param {boolean} [focus] */
  function closed(focus) {
    foot.textContent = '';
    off.hidden = false;
    var open = button('Feedback', 'cos-tell', function () {
      // Writing about the last one: nothing more goes meanwhile.
      halt();
      foot.textContent = '';
      off.hidden = true;
      tell(foot, Number(sent.draft), HINT, function () { closed(true); }, function () {
        // Said once, now; read back later, the button is simply gone.
        off.hidden = false;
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

/** One of Mini Me's circles, its arc and colour the number inside: how good the drafts have been or, with `bar`, how sure it is
 *  of this one, green from the bar up. @param {number | null | undefined} score @param {'' | 'big' | 'small'} [size] @param {number} [bar] */
export function ring(score, size, bar) {
  var known = typeof score === 'number';
  var n = known ? Math.max(0, Math.min(100, Number(score))) : 0;
  var band = !known ? '' : bar ? (n < 50 ? ' mm-red' : n < bar ? ' mm-yellow' : ' mm-green') : n < 50 ? ' mm-red' : n < 70 ? ' mm-orange' : n < 90 ? ' mm-blue' : ' mm-green';
  var node = el('span', 'mm-ring' + band + (size ? ' mm-' + size : ''));
  var round = 2 * Math.PI * 23;
  node.innerHTML = '<svg viewBox="0 0 52 52" aria-hidden="true"' + (size === 'small' ? '' : ' class="mm-float"') + '>' +
    '<circle class="mm-track" cx="26" cy="26" r="23"/>' + (n > 0 ? '<circle class="mm-arc" cx="26" cy="26" r="23" stroke-dasharray="' +
    Math.max(0.01, round * n / 100).toFixed(2) + ' ' + round.toFixed(2) + '"/>' : '') + '</svg>';
  node.appendChild(el('span', 'mm-n', known ? n + '%' : '\u2013'));
  return node;
}
window.RouhRing = ring;

/** @param {HTMLElement} into @param {HTMLElement} node */
function within(into, node) { into.appendChild(node); return into; }

/** The first circle beside a draft: how good past ones were. Held, it says what the number is (`mini-ring` in
 *  `rouh/hold_help.json`). @param {ChiefDraft} draft */
function ringLink(draft) {
  var of = Number(draft.of) || 0;
  var said = typeof draft.score === 'number'
    ? draft.score + '% accurate over your last ' + (of === 1 ? 'reply' : of + ' replies')
    : 'No accuracy yet: it needs a reply of yours to compare with';
  return circle('cos-ring', ring(draft.score), said, typeof draft.score === 'number' ? said : 'No accuracy yet');
}

/** The second: how likely they are to send this one just as it stands, or that nothing is needed, being right.
 *  @param {ChiefDraft} draft */
function sureLink(draft) {
  var known = typeof draft.sure === 'number', n = draft.sure + '%';
  var said = !known ? 'No confidence yet' : draft.nothing ? n + ' sure that nothing is needed' : n + ' sure you would send this one as it is';
  return circle('cos-ring cos-sure', ring(draft.sure, '', draft.bar || 95), said, said, function () {
    // The page opens on this very number and what it comes from.
    if (known && window.RouhChief) window.RouhChief.about(said);
  });
}

/** A circle and nothing else, so it stands on one line with the round buttons (Petar, 26 December 2026: the words under them
 *  "break the vertical centering of everything"); held, it says which of the two it is, and what is behind it is a press away.
 *  @param {string} cls @param {HTMLElement} node @param {string} said @param {string} held
 *  @param {() => void} [first] what a press does before the page opens */
function circle(cls, node, said, held, first) {
  var a = /** @type {HTMLAnchorElement} */ (el('a', cls));
  a.href = PAGE;
  a.title = said;
  a.setAttribute('data-holds', '');
  a.setAttribute('data-hold-name', held);
  a.setAttribute('aria-label', said + '. Open Mini Me');
  a.appendChild(node);
  a.addEventListener('click', function (e) {
    var host = window.RouhHeartbeatHost;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button || !host || !host.go) return;
    e.preventDefault();
    if (first) first();
    host.go(PAGE);
  });
  return a;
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
  // Answers in a chat, with no report among them: three in a row at most, and all of them stay in sight.
  if (to < from) return;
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
