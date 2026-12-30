/* Rouh's page: asked once more after setup, Ask first or Unrestricted (`rouh/mode_intro.py`, task 232, T1).
 *
 * The owner, 16 December 2026: "I would love to sit if you could ask on like day 2 or day 3 or at 3rd
 * chat again, besides setup. Tell that it is an important decision and give link to guide for longer
 * explanation." The setup asks first (`/setup/mode`); this is the second time, once: one card just over
 * the chat's box, under the conversation, in the panel's own flow, never a window over the page (problem R2).
 *
 * The page is told in `#rouhModeIntro` whether to ask, whether it is due already, and if not when
 * (`due_at`) or at how many chats (`chats`, `need`); it counts the chats on as the owner writes in
 * new ones (`rouh:said`, from app/controls.js). It shows once Rouh has finished answering. The answer
 * goes to POST /api/permissions/intro, where a switch is the Permissions page's own press.
 */
import { $, el } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { goToAddress } from 'app/cards.js';
import { CHATS } from 'app/chats.js';
import { S } from 'app/socket.js';

/** @typedef {{head: string, now: Record<string, string>, ask: string, free: string, once: string, guide: string,
 *   to_restricted: string, to_unrestricted: string, keep: Record<string, string>}} AskWords */

/** @type {{show: boolean, due?: boolean, due_at?: number, chats?: string[], need?: number, mode?: string,
 *   words?: AskWords, guide?: string, permissions?: string}} */
var ASK = (function () {
  try {
    var node = document.getElementById('rouhModeIntro');
    var got = node ? JSON.parse(node.textContent || '{}') : {};
    return got && typeof got === 'object' ? got : { show: false };
  } catch (err) { return { show: false }; }
}());

var LOCAL = 'rouh.modeAsk.answered';
var seen = (ASK.chats || []).slice();
var due = !!ASK.due;
var shown = false;
var sent = false;
var timer = 0;

function csrfToken() {
  var found = /(?:^|;\s*)rouh_csrftoken=([^;]+)/.exec(document.cookie || '');
  return found ? decodeURIComponent(found[1]) : '';
}

/** @param {string} act @param {HTMLElement} card @param {HTMLElement} said */
function answer(act, card, said) {
  sent = true;
  // Kept in this browser too, so a page drawn before the server had it does not ask again.
  try { localStorage.setItem(LOCAL, act); } catch (err) {}
  var buttons = /** @type {NodeListOf<HTMLButtonElement>} */ (card.querySelectorAll('button'));
  buttons.forEach(function (b) { b.disabled = true; });
  return fetch('/api/permissions/intro', {
    method: 'POST', credentials: 'same-origin', cache: 'no-store', keepalive: true,
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
    body: JSON.stringify({ act: act })
  }).then(function (r) {
    return r.json().catch(function () { return {}; }).then(function (j) {
      if (!r.ok) {
        sent = false;
        try { localStorage.removeItem(LOCAL); } catch (err) {}
        buttons.forEach(function (b) { b.disabled = false; });
        said.textContent = (j && j.error) || 'That could not be saved. Try again, or change it in Permissions.';
        said.hidden = false;
        return;
      }
      if (card.querySelector('.mode-ask-means') && window.RouhHeed) window.RouhHeed.used('perm_short', 'answered', act);
      card.remove();
      // A switch offers the way to Permissions; a kept choice only says what was kept (trial 1606: a
      // bright Open Permissions after Keep undercut the choice just made).
      if (j && j.said) notify(j.said, act === 'kept' ? { tone: 'success', for: 12000, now: true } : { tone: 'success', for: 15000, now: true,
        action: { label: 'Open Permissions', run: function () { var to = String(ASK.permissions || '/anatomy/behaviour/permissions'); if (!goToAddress(to)) location.assign(to); } } });
    });
  }).catch(function () {
    sent = false;
    try { localStorage.removeItem(LOCAL); } catch (err) {}
    buttons.forEach(function (b) { b.disabled = false; });
    said.textContent = 'Rouh could not be reached. Check the connection and try again.';
    said.hidden = false;
  });
}

/** @returns {HTMLElement|null} */
function build() {
  var w = /** @type {AskWords} */ (ASK.words);
  // Under the conversation and just over the chat's box, in the panel's own flow: never over the
  // chat's header on a phone, and never a window over the page.
  var talk = $('transcript');
  if (!talk || !talk.parentNode) return null;
  var mode = ASK.mode === 'restricted' ? 'restricted' : 'unrestricted';
  var card = el('section', 'mode-ask');
  card.id = 'modeAskCard';
  card.setAttribute('aria-labelledby', 'modeAskHead');
  var head = el('p', 'mode-ask-head', w.head);
  head.id = 'modeAskHead';
  card.appendChild(head);
  card.appendChild(el('p', 'mode-ask-now', w.now[mode] || ''));
  var ul = el('ul');
  [w.ask, w.free].forEach(function (line) {
    var cut = line.indexOf(':');
    var li = el('li');
    li.appendChild(el('b', null, line.slice(0, cut + 1)));
    li.appendChild(document.createTextNode(line.slice(cut + 1)));
    ul.appendChild(li);
  });
  // On a phone what each one means is behind a press, so the card does not push the answer over it out of sight
  // (`rouh/first_heed.py`, perm_short; seen in trials 7 times).
  var brief = window.innerWidth < 760 && !!window.RouhHeed && window.RouhHeed.on('perm_short');
  var fold = brief ? el('details', 'mode-ask-means') : null;
  if (fold) {
    fold.appendChild(el('summary', null, 'What each one means'));
    fold.appendChild(ul);
    card.appendChild(fold);
  } else card.appendChild(ul);
  var said = el('p', 'mode-ask-said');
  said.setAttribute('role', 'alert');
  said.hidden = true;
  card.appendChild(said);
  var acts = el('div', 'mode-ask-acts');
  var guide = /** @type {HTMLAnchorElement} */ (el('a', 'mode-ask-guide', w.guide));
  guide.href = String(ASK.guide || '/guide');
  guide.id = 'modeAskGuide';
  // Rouh's own address: it opens in this tab as Rouh's links do, and the card stays until answered.
  guide.addEventListener('click', function (e) {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    if (goToAddress(guide.getAttribute('href') || '')) e.preventDefault();
  });
  var other = mode === 'restricted' ? 'unrestricted' : 'restricted';
  var sw = /** @type {HTMLButtonElement} */ (el('button', 'ctl small', other === 'restricted' ? w.to_restricted : w.to_unrestricted));
  sw.type = 'button';
  sw.id = 'modeAskSwitch';
  sw.addEventListener('click', function () { answer(other, card, said); });
  acts.appendChild(sw);
  var keep = /** @type {HTMLButtonElement} */ (el('button', 'ctl small', w.keep[mode] || 'Keep it'));
  keep.type = 'button';
  keep.id = 'modeAskKeep';
  keep.addEventListener('click', function () { answer('kept', card, said); });
  acts.appendChild(keep);
  card.appendChild(acts);
  // Under the two answers: the long form in the Guide, and that it changes any time.
  var more = el('p', 'mode-ask-more');
  more.appendChild(guide);
  card.appendChild(more);
  (fold || card).appendChild(el('p', 'mode-ask-once', w.once));
  talk.parentNode.insertBefore(card, talk.nextSibling);
  return card;
}

/** Shown once Rouh is not answering and the page is in front. */
function tryShow() {
  timer = 0;
  if (shown || !due || sent) return;
  if (S.busy || document.hidden) {
    timer = window.setTimeout(tryShow, 1500);
    return;
  }
  if (build()) shown = true;
}

function check() {
  if (shown || !due) return;
  if (!timer) timer = window.setTimeout(tryShow, 1500);
}

/** @returns {boolean} */
function answeredHere() {
  try { return !!localStorage.getItem(LOCAL); } catch (err) { return false; }
}

if (ASK.show && ASK.words && !answeredHere()) {
  // At the owner's third chat: a message sent in a chat not yet counted.
  // Read once the message has landed: a message sent from General opens its own side chat, which is
  // the active chat only after the server's answer, and General itself is never counted here (the
  // server counts the chats a message of the owner's is really in, on the next page load).
  document.addEventListener('rouh:said', function () {
    window.setTimeout(function () {
      var id = String(CHATS.active || '');
      if (id && id !== String(CHATS.general || '') && seen.indexOf(id) < 0) seen.push(id);
      if (seen.length >= Number(ASK.need || 3)) due = true;
      check();
    }, 4000);
  });
  // On the second day, if the page is still open then.
  var wait = Number(ASK.due_at || 0) * 1000 - Date.now();
  if (!due && wait > 0 && wait < 2147483000) window.setTimeout(function () { due = true; check(); }, wait);
  check();
}

export { };
