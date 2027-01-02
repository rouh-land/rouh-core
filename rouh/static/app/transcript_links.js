/* Rouh's page, the conversation: a chat's link, a task's number and a task's address in the words, each drawn as
 * its name, the number and icon in front of a link with words of its own, and the mark of a link that leaves Rouh.
 *
 * The making of such a link (`chatRefLink`, `refLink`, `linkPlace`, `linkMark`) and Rouh's answer about an address
 * (`onLinkRefs`) are still in app/transcript.js.
 *
 * Part of app/transcript.js until 2 January 2027, which takes what it needs from here and hands on to the other
 * modules the names they take from it. This module runs just before it, and at its top level only makes its own
 * variables: what attaches to the page as it loads is still in app/transcript.js.
 */
import { send } from 'app/socket.js';
import { addrBesideChat } from 'app/address.js';
import { intoRouh, ownNames } from 'app/cardblocks.js';
import { goToAddress } from 'app/cards.js';
import { chatById, CHATS } from 'app/chats.js';
import { chatRefLink, linkMark, linkPlace, refLink, stillTyped } from 'app/transcript.js';

/* ---------- a chat's link, as its name ------------------------------------

   Petar, 9 December 2026: every chat's dots copy its link, to paste into
   another chat and say "look at that chat" (`copyChatLink`). Pasted, the long
   address is drawn as the chat's icon and its name, one link that opens it;
   Rouh reads that chat before it answers (`rouh/chat_refs.py`). Only an
   address on the name this page is on, and only a chat this page knows: any
   other stays as it was written. */
var CHAT_LINK = /https?:\/\/[^\s<>()"'`\/]+\/chat\/([A-Za-z0-9_-]{1,80})(?![\w-])\/?/g;

/** @param {Element} root */
function chatRefs(root) {
  if (!root || !root.querySelectorAll || !CHATS) return;
  var walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
  var hits = [], node;
  while ((node = walk.nextNode())) {
    if ((node.nodeValue || '').indexOf('/chat/') < 0) continue;
    if (node.parentElement && node.parentElement.closest('a, code, pre, button, .tool')) continue;
    hits.push(node);
  }
  hits.forEach(function (text) {
    var said = text.nodeValue || '', parts = document.createDocumentFragment(), last = 0, any = false, m;
    CHAT_LINK.lastIndex = 0;
    while ((m = CHAT_LINK.exec(said))) {
      var url;
      try { url = new URL(m[0]); } catch (err) { continue; }
      if (url.host !== location.host) continue;
      var chat = chatById(decodeURIComponent(m[1]));
      if (!chat || stillTyped(text, m.index + m[0].length)) continue;
      parts.appendChild(document.createTextNode(said.slice(last, m.index)));
      parts.appendChild(chatRefLink(chat));
      last = m.index + m[0].length;
      any = true;
    }
    if (!any || !text.parentNode) return;
    parts.appendChild(document.createTextNode(said.slice(last)));
    text.parentNode.replaceChild(parts, text);
  });
}

/* ---------- a task's number, as its name ----------------------------------

   Petar, 24 October 2026 (fr_493a5928008e), of an answer that said "it's
   reading 98-23 and its deployment step, 98-23-01": "I have no idea what
   98-23 is. I would like all such references to be in their full name and
   also with their icon and a link, so I can click it and see."

   So every task number in an answer - 98-23, 98-23-01, or 140 after the word
   task - is drawn as the number, bold, then the task's icon and name,
   and the whole of it is a link to the task (number first: Petar, the same
   evening, fr_2b1188fc0c55). What each number is
   comes from Rouh (`task_refs`, `searching.refs`), asked once a number for as
   long as the page is open; a number no task is called stays plain text, and
   so does one that is an amount, "10-15 minutes". Spoken, the name is said
   instead (`searching.spoken`).

   A bare number is a task only after the word task. Petar, 28 October 2026
   (fr_2849579ed226): an answer walking him through "Step 1", "step 3" and
   "step 4" of a setup had each of them drawn as tasks 1, 3 and 4 - Lego
   wheels, Ipi group research, a Bricklink store. A step of a task always has
   a dash in its number (98-23), so "step 4" is the fourth step of what is
   being said and never a task. An item is what a task is called where Content is on (`rouh/wording.py`);
   "item 4" is the fourth of a list, so only two or three digits after it are one. */
var REF_MARK = /(?<![\w.:\/-])(\d{1,3}-\d{2}(?:-\d{2})*)(?![\w-])|\b((?:sub-?(?:task|item)|task|item|step)\s+)(\d{1,3}-\d{2}(?:-\d{2})*|(?<=(?<![\w-])task\s+)\d{1,3}|(?<=(?<![\w-])item\s+)\d{2,3})\b/gi;
var REF_AMOUNT = /^\s*(?:%|percent|min|mins|minutes?|hours?|hrs?|days?|weeks?|months?|years?|seconds?|secs?|people|persons?|euros?|eur|lev|leva|usd|dollars?|pages?|items?|times?|km|kg|m|cm)\b/i;
var REF_SKIP = 'a, code, pre, button, sup.cites, .sources-list, .turn-acts, .card-head, .tool, .task-ref';
//: What Rouh said each number is (`known`), the numbers it said no task is
//: called (`none`), when each still unanswered was asked, and the messages
//: waiting on an answer to be drawn again.
var REFS = { known: {}, none: {}, asked: {}, waiting: [], timer: 0 };
var REF_ASK_AGAIN = 15000;

function refNumbers(text) {
  var out = [], m;
  REF_MARK.lastIndex = 0;
  while ((m = REF_MARK.exec(text))) {
    if (REF_AMOUNT.test(text.slice(m.index + m[0].length))) continue;
    var said = m[1] || m[3];
    out.push({ said: said, start: m[1] ? m.index : m.index + m[2].length, end: m.index + m[0].length });
  }
  return out;
}

function refText(node, found) {
  var text = node.nodeValue || '', parts = document.createDocumentFragment(), last = 0, any = false;
  for (var i = 0; i < found.length; i++) {
    var info = REFS.known[found[i].said];
    if (!info) continue;
    parts.appendChild(document.createTextNode(text.slice(last, found[i].start)));
    parts.appendChild(refLink(info));
    last = found[i].end;
    any = true;
  }
  if (!any || !node.parentNode) return;
  parts.appendChild(document.createTextNode(text.slice(last)));
  node.parentNode.replaceChild(parts, node);
}

/** @param {Element} root */
function taskRefs(root) {
  if (!root || !root.querySelectorAll) return;
  var walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
  var hits = [], want = [], node, at = Date.now();
  while ((node = walk.nextNode())) {
    if (!/\d/.test(node.nodeValue || '')) continue;
    if (node.parentElement && node.parentElement.closest(REF_SKIP)) continue;
    var marks = refNumbers(node.nodeValue || '').filter(function (one) { return !stillTyped(/** @type {Node} */ (node), one.end); });
    if (marks.length) hits.push({ node: node, marks: marks });
  }
  for (var i = 0; i < hits.length; i++) {
    var found = hits[i].marks;
    for (var j = 0; j < found.length; j++) {
      var n = found[j].said;
      if (REFS.known[n] || REFS.none[n]) continue;
      if (REFS.asked[n] && at - REFS.asked[n] < REF_ASK_AGAIN) { want.push(''); continue; }
      REFS.asked[n] = at;
      want.push(n);
    }
    refText(hits[i].node, found);
  }
  if (!want.length) return;
  if (REFS.waiting.indexOf(root) < 0) REFS.waiting.push(root);
  var ask = want.filter(Boolean);
  if (ask.length) send({ type: 'task_refs', numbers: ask });
}

/** @param {import('./protocol').FromServer<'task_refs'>} m */
function onTaskRefs(m) {
  var refs = m.refs || {};
  (m.asked || []).forEach(function (n) {
    delete REFS.asked[n];
    if (refs[n] && refs[n].url) REFS.known[n] = refs[n];
    else REFS.none[n] = true;
  });
  var roots = REFS.waiting;
  REFS.waiting = [];
  roots.forEach(function (r) { if (r.isConnected) taskRefs(r); });
}

/* ---------- a task's address, as its name ----------------------------------

   Petar, 26 December 2026, of a link into one item of a step's page: "if it is
   a deep link of a task, can it also has its icon and name? ... maybe that
   should remain like that as long as just pasting the link gives me the task
   name". So a link with words of its own keeps them (`linkMarks` below puts the
   task's number and icon in front of them), and an address with none -
   pasted by the person, or written out by Rouh - is drawn as the task's number,
   icon and name, and after them what the page calls the place it goes on to:
   "197-09 [icon] Every place people meet Rouh > LinkedIn post". It opens what
   the address says, whole.

   Rouh says what each address is (`link_refs`, `searching.links`), all of a
   chat's asked together and each once for as long as the page is open. The
   place can come a moment after the name, when its page has to be read. An
   address that is no task of this Rouh's stays as it was written. */
var TASK_LINK = /(?:https?:\/\/[^\s<>()"'`\/]+|(?<![\w.:\/~-]))\/task\/[^\s<>"'`]+/g;
var LINKS = { known: {}, none: {}, asked: {}, waiting: [], ask: [], timer: 0 };

/** An address without what closes the sentence it is in. @param {string} said */
function linkAlone(said) {
  for (;;) {
    var cut = said.replace(/[.,;:!?*\]]+$/, '');
    if (/\)$/.test(cut) && cut.split('(').length < cut.split(')').length) cut = cut.slice(0, -1);
    if (cut === said) return said;
    said = cut;
  }
}

/** What Rouh is asked about an address: from its path on when it is on the name this page is on. @param {string} said */
function linkAsked(said) {
  if (said.charAt(0) === '/') return said;
  try {
    var u = new URL(said);
    return u.host === location.host ? u.pathname + u.search + u.hash : said;
  } catch (err) { return ''; }
}

/** @param {{title: string, number: string, url: string, icon: string, img: string, place: string}} info @param {string} said */
function linkLink(info, said) {
  var u = new URL(said, location.href), to = u.pathname + u.search + u.hash;
  var a = refLink(Object.assign({}, info, { url: to }), function () { goToAddress(addrBesideChat(new URL(to, location.href))); });
  a.dataset.address = linkAsked(said);
  linkPlace(a, info);
  return a;
}

/** @param {Element} root */
function linkRefs(root) {
  if (!root || !root.querySelectorAll || (root.textContent || '').indexOf('/task/') < 0) return;
  var walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
  var hits = [], node, waits = false, at = Date.now();
  while ((node = walk.nextNode())) {
    var up = node.parentElement;
    if ((node.nodeValue || '').indexOf('/task/') < 0 || !up || up.closest('code, pre, button, sup.cites, .sources-list, .turn-acts, .card-head, .tool, .task-ref')) continue;
    hits.push(node);
  }
  hits.forEach(function (text) {
    var said = text.nodeValue || '', parts = document.createDocumentFragment(), last = 0, m;
    // A link whose words are the address it goes to has no words of its own, so it is the whole of what is drawn over.
    var link = text.parentElement && /** @type {HTMLAnchorElement|null} */ (text.parentElement.closest('a'));
    if (link && (linkAlone(said.trim()) !== said.trim() || link.textContent !== said || linkAsked(said.trim()) !== linkAsked(link.getAttribute('href') || ''))) return;
    TASK_LINK.lastIndex = 0;
    while ((m = TASK_LINK.exec(said))) {
      var one = linkAlone(m[0]), ask = linkAsked(one);
      TASK_LINK.lastIndex = m.index + one.length;
      if (!ask || LINKS.none[ask] || stillTyped(text, m.index + one.length)) continue;
      var info = LINKS.known[ask];
      if (info) {
        parts.appendChild(document.createTextNode(said.slice(last, m.index)));
        parts.appendChild(linkLink(info, one));
        last = m.index + one.length;
        continue;
      }
      waits = true;
      if (LINKS.asked[ask] && at - LINKS.asked[ask] < REF_ASK_AGAIN) continue;
      LINKS.asked[ask] = at;
      LINKS.ask.push(ask);
    }
    if (!last) return;
    parts.appendChild(document.createTextNode(said.slice(last)));
    var old = link || text;
    if (old.parentNode) old.parentNode.replaceChild(parts, old);
  });
  if (waits && LINKS.waiting.indexOf(root) < 0) LINKS.waiting.push(root);
  // A chat's messages are drawn one after another, and ask together.
  if (LINKS.ask.length && !LINKS.timer) LINKS.timer = window.setTimeout(linksAsk, 0);
}

function linksAsk() {
  LINKS.timer = 0;
  while (LINKS.ask.length) {
    // Drawn before the socket was up, as a chat kept on this machine is: asked as soon as it is.
    if (!send({ type: 'link_refs', links: LINKS.ask.slice(0, 60) })) { LINKS.timer = window.setTimeout(linksAsk, 1000); return; }
    LINKS.ask.splice(0, 60);
  }
}

/* A link with words of its own, into anything of Rouh's: the number and the icon
   of the task or step it is part of, in front of its words.

   Petar, 30 December 2026, of a report's link to a page of step 197-81:
   "internal links are missing their tasks, their numbers, their icons ... Even
   if they are a page, they are associate with a number". Until then only an
   address with no words was drawn as its task, and every report links with
   words. "the draft story" is now "197-81 [icon] the draft story", in a chat,
   a notification, a card, a job's page: every place that draws such a link
   makes it in one function (`mdAnchor` in app/cardblocks.js), which says so
   here, and the marks are in before the screen is painted. The first link to a
   page of a task in a message says the task's name as well, "197-81 [icon]
   Five case studies > the draft story": two trials could not tell from the
   number which task it was, and once a message is enough. A job, a decision
   or a chat has those of the task it belongs to; what belongs to none, such
   as a page of Anatomy, stays as it is. */
var OWN_LINKS = document.getElementsByClassName('own-link');
var MARKS = { soon: false, late: 0 };

/** What Rouh is asked of a link's address: the thing it opens, without the place in it. @param {string} href */
function markAsked(href) { return linkAsked(href).replace(/[?#].*$/, ''); }

function linkMarksSoon() {
  // Once what is being drawn has been put on the page, and again for what is put there a moment later.
  if (!MARKS.soon) { MARKS.soon = true; queueMicrotask(function () { MARKS.soon = false; linkMarks(); }); }
  if (!MARKS.late) MARKS.late = window.setTimeout(function () { MARKS.late = 0; linkMarks(); }, 500);
}

function linkMarks() {
  var at = Date.now();
  // In the order they are read, so the first of a message has the name; a copy, because one drawn over leaves the list.
  var all = Array.from(OWN_LINKS);
  for (var i = 0; i < all.length; i++) {
    var a = /** @type {HTMLAnchorElement} */ (all[i]);
    if (a.dataset.marked || a.closest('sup.cites, .turn-acts, code')) continue;
    var href = a.getAttribute('href') || '', ask = markAsked(href), words = (a.textContent || '').trim();
    if (!ask || !words) { a.dataset.marked = 'none'; continue; }
    if (a.parentElement && /\/task\//.test(words) && linkAsked(words) === linkAsked(href) && !a.closest('.sources-list')) { linkRefs(a.parentElement); continue; }
    if (LINKS.none[ask]) { a.dataset.marked = 'none'; continue; }
    if (LINKS.known[ask]) { linkMark(a, LINKS.known[ask], words); continue; }
    if (LINKS.asked[ask] && at - LINKS.asked[ask] < REF_ASK_AGAIN) continue;
    LINKS.asked[ask] = at;
    LINKS.ask.push(ask);
  }
  if (LINKS.ask.length && !LINKS.timer) LINKS.timer = window.setTimeout(linksAsk, 0);
}

/** Whether this link is the first of its message to a page of the task, whose name nothing before it said.
 * @param {HTMLAnchorElement} a @param {{title: string}} info @param {string} words */
function nameFirst(a, info, words) {
  var box = a.closest('.turn, .nt-md, .rd-md, .b-text');
  if (!box || a.closest('.sources-list') || !/^\/task\//.test(markAsked(a.getAttribute('href') || ''))) return false;
  if (words.toLowerCase().indexOf(info.title.toLowerCase()) >= 0) return false;
  return !Array.from(box.querySelectorAll('.task-ref-name, .task-ref-in')).some(function (n) { return n.textContent === info.title; });
}

/** Every link into a task on the screen that is drawn without its task's number or icon although Rouh said what it
 * is, or that no place told `linkMarks` of: what the screen check asks (`tools/design/record.py`). @returns {string[]} */
function linksAudit() {
  /** @type {string[]} */
  var out = [];
  document.querySelectorAll('.b-text a[href], .nt-md a[href], .rd-md a[href], .memory-md a[href], a.own-link[href]').forEach(function (n) {
    var a = /** @type {HTMLAnchorElement} */ (n), path = markAsked(a.getAttribute('href') || '');
    if (!a.getClientRects().length || a.dataset.marked === 'none' || a.closest('sup.cites, code')) return;
    if (!/^\/(?:task|tasks|run|decisions|actions)\/./.test(path)) return;
    if (!a.querySelector('.task-ref-icon, .task-ref-num')) out.push((a.textContent || '').trim().slice(0, 60) + ' -> ' + path.slice(0, 80));
  });
  return out;
}

/* A link that leaves Rouh has the mark of a box and an arrow after its words, by one rule of app.css that asks only
   whether it goes to the web in a tab of its own. An address written whole, with one of this Rouh's own names,
   does that too and leaves nothing, so those names are taken out of it here: the one this page is on at once, the
   rest when Rouh says them (`ready`). */
var OUT_OWN = document.createElement('style');

/** @param {string[]} [names] */
function outMarks(names) {
  if (names) ownNames(names);
  var hosts = [location.host].concat(names || []).filter(function (h) { return /^[\w.:-]+$/.test(h); });
  OUT_OWN.textContent = hosts.map(function (h) {
    return ['http://', 'https://'].map(function (s) {
      return 'a[href="' + s + h + '"],a[href^="' + s + h + '/"],a[href^="' + s + h + ':"],a[href^="' + s + h + '?"],a[href^="' + s + h + '#"]';
    }).join(',');
  }).join(',') + '{--out-mark:none}';
  if (!OUT_OWN.parentNode) document.head.appendChild(OUT_OWN);
}

/** Every link on the screen that leaves Rouh with no mark saying so, or has the mark and stays in Rouh:
 * asked by the screen check, as `linksAudit` is. @returns {string[]} */
function outAudit() {
  /** @type {string[]} */
  var out = [];
  document.querySelectorAll('.b-text a[href], .b-link a[href], .nt-md a[href], .rd-md a[href], .memory-md a[href], .sources-list a[href], a.hd-link[href]').forEach(function (n) {
    var a = /** @type {HTMLAnchorElement} */ (n);
    if (!a.getClientRects().length || a.closest('sup') || a.querySelector('img, svg')) return;
    var at = getComputedStyle(a, '::after'), marked = at.content !== 'none' && at.display !== 'none' && /Rouh out/.test(at.fontFamily);
    var leaves = a.target === '_blank' && /^(?:https?|mailto):/.test(a.getAttribute('href') || '') && !intoRouh(a.getAttribute('href') || '');
    if (marked !== leaves) out.push((a.textContent || '').trim().slice(0, 60) + (leaves ? ' leaves Rouh with no mark' : ' stays in Rouh and has the mark'));
  });
  return out;
}

export { chatRefs, linkMarks, linkMarksSoon, linkRefs, LINKS, linksAudit, nameFirst, onTaskRefs, outAudit, outMarks, taskRefs };
