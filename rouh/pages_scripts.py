"""What a workspace page and Rouh say to each other, and the short scripts a page is given to say it.

The messages first: the name of each one a framed page sends up and Rouh sends
down, with what it is for. Then the scripts themselves, each a function that
gives back the bytes put into the page: the storage stand-in, where the page
is, the way back from a reference, the keyboard, whether a field is being typed
in, and Rouh's find bar. The two with a file of their own are the link followed
inside the frame (`pages_script_follow.py`) and the Ask AI drawer's questions
(`pages_script_ask.py`); `pages_frames.py` puts them all together.
"""
from __future__ import annotations

import json

#: The message a framed page sends back, saying which address it is at and what
#: it is called. A page is sandboxed, so the page around it cannot read either
#: from the frame; without this the canvas's breadcrumb could not say where the
#: reader is or take them back a level (``objectindex.py``, and the tasks
#: section of app.js).
ADDRESS_MESSAGE = "rouh-page-address"

#: The message a framed page sends when the reader follows a link inside it.
#: The browser does not send Rouh's sign-in cookie with a request a sandboxed
#: frame starts for itself, so such a page never navigates itself: it names the
#: address, and the page around it - which is signed in - loads it instead.
FOLLOW_MESSAGE = "rouh-page-follow"

#: The message Rouh sends a framed page it has just loaded, when the link that
#: led there named a place in it (``other.html#part``). A fetch carries no
#: fragment, so the page arrives at its top, and this takes it the rest of the
#: way, the same way a link inside the page does (``follow_script``).
HASH_MESSAGE = "rouh-frame-hash"

#: Where the reader is in the page, both ways (``place_script``). Up: how far down it
#: they are, that a reference took them somewhere else in it, or that they pressed Back
#: to where you were. Down: go back to there. Until 25 December 2026 a footnote pressed
#: left no way back, and Back opened the page from its top ("I had to start reading from
#: top again", feedback 5742d054021f4dcd).
PLACE_MESSAGE = "rouh-page-place"
PLACED_MESSAGE = "rouh-frame-place"

#: The message a framed page sends when a key Rouh owns is pressed inside it:
#: Escape, and the two ways of saying "back". Keys pressed inside a frame never
#: reach the page around it on their own.
KEY_MESSAGE = "rouh-page-key"

#: Whether a field of the framed page is being typed in (``typing_script``). A phone's
#: keyboard slides the window over the whole of Rouh, and only Rouh's own page can put
#: itself back under it, which it does while somebody types and at no other time.
TYPING_MESSAGE = "rouh-page-typing"

#: The message Rouh sends the other way, when a key was pressed while the
#: page around the frame had the keyboard and the page inside it owns that key
#: - the arrows, Enter, Space and "/" of the workspace's own index.
TYPE_MESSAGE = "rouh-frame-key"

#: Find, across the frame's edge (Petar, 20 December 2026: "CMD +F to search on all
#: content panes ... follow chrome's search concept"). Rouh's own find bar sends
#: the words, and which of them is the current one, down to the page on the
#: canvas (``FIND_MESSAGE``); the page marks them itself and says how many there
#: are (``FOUND_MESSAGE``), again whenever its words change. Cmd+F and Cmd+G
#: pressed inside the page go up as ``FIND_KEY_MESSAGE``, so the bar opens there too.
FIND_MESSAGE = "rouh-frame-find"
FOUND_MESSAGE = "rouh-page-found"
FIND_KEY_MESSAGE = "rouh-page-findkey"
#: Ask Rouh's key (Option+Command+R; off a Mac Alt+R, or Ctrl+Alt+R) pressed inside the page: the bar is Rouh's own,
#: around the frame (app/ask_box.js).
ASK_KEY_MESSAGE = "rouh-page-askkey"

#: The message a framed page sends when the Ask AI drawer on it wants to ask
#: Rouh something. A sandboxed page cannot call out at all - ``connect-src
#: 'none'``, and an origin of its own, so no sign-in would go with the request
#: either - so the request is handed to the page around the frame, which is
#: signed in and makes it (``ask_script``, and ``askRelay`` in app.js).
ASK_MESSAGE = "rouh-page-ask"

#: The pair a framed page and Rouh exchange about the conversation Rouh is
#: drawing beside it, since the Ask AI drawer and the chat column were made one
#: surface on 23 September 2026.
#:
#: Up: a passage was selected and Ask or Change pressed on the bar over it, a
#: mark was pressed, the star in the corner was pressed, or the page is handing
#: back its own words. Down: hand back the words, or draw the marks again.
#:
#: It is shaped like ``FILE_MESSAGE`` and not like ``ASK_MESSAGE``: it carries
#: a passage, a topic number and the page's own text, and no address at all, so
#: there is nothing in it to point anywhere. Which page it is all about is
#: Rouh's own answer, read off the frame it loaded, and only the canvas's own
#: frame is listened to (``askFromPage`` in app.js, ``ASKAI_HOSTED`` in
#: askai.js, and the head of ``askai.py`` for why the surface is one).
ASKAI_MESSAGE = "rouh-askai"
ASKAI_ASK = "rouh-askai-do"

#: The message the task browser sends when the person has moved a task onto
#: another project, or renamed, added or deleted one. A sandboxed page cannot
#: write any more than it can read, so the change is handed to the page around
#: the frame, which is signed in and makes the request (``fileRelay`` in
#: app.js, and ``POST /api/workspace/filing``).
#:
#: It is not shaped like ``ASK_MESSAGE`` and the difference is the point: that
#: one carries an address, and is allowlisted against three of them; this one
#: carries an action name and object ids and no address at all, so there is
#: nothing in it for a page to point somewhere it was not meant to go. The
#: server decides what each action is allowed to do (``objectindex.change``).
FILE_MESSAGE = "rouh-page-file"

#: The message back: whether it was saved, why not when it was not, and the
#: whole index as it is now, so the page draws what is really on disk rather
#: than what it hoped it had done.
FILED_MESSAGE = "rouh-frame-filed"

#: The message the task browser sends when the list it shows changes - a
#: project or a column pressed, words typed into its search box - and, with
#: ``ask`` on it and nothing else, when it has just been drawn. Rouh keeps the
#: last one for the tab (``TASKS_VIEW`` in app.js) and answers the ask with it,
#: as ``VIEWED_MESSAGE``, so the browser opened again - by Back from a task or
#: a page opened out of it, above all - shows the list the person left.
#:
#: It is kept by Rouh because the frame cannot keep it: the frame is thrown
#: away every time something is opened out of it, and a sandboxed page has no
#: storage. It used to be a step in the tab's history, pushed from inside the
#: frame, and a step a frame leaves behind is one Back lands on once the frame
#: is gone - a press that does nothing in Chromium, and a blank white page in
#: Safari (fr_08e89370f7c7, and ``frameWrite`` in app.js). It carries a view
#: and some words, and no address.
VIEW_MESSAGE = "rouh-page-view"
VIEWED_MESSAGE = "rouh-frame-view"

#: The message a project's own page sends when the box at the top of it has
#: been typed into and Enter pressed, or the floating button pressed: start a
#: chat in this project, and take me to it.
#:
#: A task's or a step's own page sends it too, with ``task`` on it instead of
#: ``project``, when its Start chat is pressed: start a new conversation about
#: the task and put it on the screen, beside the page, with the cursor in it.
#: It is the task's own while nothing has been said about the task, and a new
#: chat under the task once something has (`conversations.start_for_task`).
#: Which task is Rouh's answer, read off the page it framed (``taskChat`` in
#: app.js), not the id the page sent.
#:
#: An answer from the question box on a waiting task's page sends the same
#: message with ``say`` and ``answers`` on it: which task, what it asked and
#: what the person pressed or wrote in that box, which Rouh sends in the new
#: chat as if typed (``taskSaidIt`` in app.js). The press in that box is the
#: person's Send. Only Rouh's own pages of an object may carry words to send
#: (``ownPage`` in app.js, by the address Rouh itself loaded into the frame):
#: a page a job built is shown in the same frame and runs its own scripts, and
#: it can start a chat but never speak in it.
#:
#: It is not a filing action and could not be one. Making a conversation and
#: moving the person into it is the socket's work, not a route's
#: (`new_chat` in PROTOCOL.md), and every tab follows the switch. Like
#: ``FILE_MESSAGE`` it carries an object id and words, and no address at all:
#: which project is named by the id the page was drawn from, and Rouh looks it
#: up rather than believing anything about it.
CHAT_MESSAGE = "rouh-page-chat"

#: The message a waiting task's page sends when its question is dismissed:
#: what the box asked, and nothing else. Rouh writes it down against the task
#: it read off the canvas (``taskDismiss`` in app.js, `dismiss_question` in
#: PROTOCOL.md), and only from its own page of that task (``ownPage``).
DISMISS_MESSAGE = "rouh-page-dismiss"

#: The message a project's own page sends when a file has been chosen on it:
#: the project's id, the name the browser gave the file, and its bytes as an
#: ArrayBuffer, **transferred** rather than copied. Rouh makes the request
#: (`POST /api/workspace/file`).
#:
#: The bytes and not the `File`, and the difference is not a preference. A
#: framed page is sandboxed and has an origin of its own, so a file the browser
#: hands it belongs to that origin; a `File` cloned up to Rouh and put in a
#: request from there is refused inside the browser before it goes anywhere -
#: `net::ERR_ALPN_NEGOTIATION_FAILED`, and not one line in the server's log to
#: say so. An ArrayBuffer has no origin and crosses, and transferring it means
#: a sixty-four megabyte file is moved rather than copied, and never becomes an
#: eighty-five megabyte string the way base64 would.
UPLOAD_MESSAGE = "rouh-page-upload"

#: The message back for both of those: whether it worked, why not when it did
#: not, and the project as it now stands.
PROJECT_MESSAGE = "rouh-frame-project"

#: The message a page in the workspace sends to put a report in Rouh's
#: Gene therapy drawer: ``body``, the words, ``shots``, up to four screenshots as
#: addresses beside the page, and ``edit``, whether the cursor goes in the
#: words or on Send. The bug reports a job writes after using Rouh as a
#: customer are the first such page (task 30, step 44).
#:
#: It fills the drawer and never sends it. A page a job built never speaks for
#: the person (``ownPage`` in app.js), and a feedback is read and built by
#: itself the moment it lands, so the press that sends it is the person's own
#: Mutate (``gtFromPage``). Only the canvas's own frame, only a page of
#: the workspace, and only screenshots under ``/workspace/``, which Rouh
#: fetches itself, signed in. The drawer was Feedback until 12 October 2026, and the
#: two messages keep that name, because pages already written send and read them.
FEEDBACK_MESSAGE = "rouh-page-feedback"

#: The message back: whether the drawer took it, how many screenshots went
#: with it, and why not when it did not.
FEEDBACK_TAKEN_MESSAGE = "rouh-frame-feedback"

#: The message back: one part of one answer. ``part`` is "open" with the status,
#: then "chunk" for each piece of the body as it arrives, then "end". Three
#: parts rather than one because the answer is streamed and the drawer draws it
#: as it comes.
ANSWER_MESSAGE = "rouh-page-answer"

#: What a framed page's own request has to start with before it is handed up at
#: all. The drawer is the workspace's own code, so it asks for the laptop
#: proxy's addresses - ``/api/ask``, ``/api/threads`` - and app.js maps those
#: three onto Rouh's own routes and refuses every other one. Anything a page
#: fetches that does not start with this is left to the browser, which refuses
#: it as it always did.
ASK_PREFIX = "/api/"

#: The keys a framed page hands up to Rouh. The first three climb one level
#: of the canvas's breadcrumb - a page to its task, a task to the index, the
#: index out - which is what a reader means by Escape and by back. Everything
#: else belongs to the page.
#:
#: `k` is the exception and it is not a plain `k`: Cmd+K, or Ctrl+K, opens
#: search, and a task page loaded on the canvas takes the whole window with the
#: keyboard inside the frame, so without this the one shortcut that is supposed
#: to work from anywhere is the one that stops working the moment you open a
#: task. A `k` with neither of those held is the page's, like every other
#: letter, and is dropped below before it is handed up.
FRAME_KEYS = ("Escape", "Backspace", "ArrowLeft", "ArrowRight", "k", "K")

#: What the stand-in answers when a page asks how it should be drawn. Rouh
#: is dark, and only dark, so a page framed inside it is too.
DARK = "dark"


def storage_script() -> bytes:
    """The storage stand-in, answering a colour lookup with ``DARK``.

    A lookup under any key holding "theme" gets "dark" until the page sets that
    key itself; the pages in the workspace keep theirs under names such as
    ``t38-theme`` and ``bb-theme``. Without this a sandboxed page, which has no
    storage to read, would fall back to the reader's own machine and come out
    light inside a dark screen.
    """
    told = json.dumps(DARK).encode("ascii")
    return (
        b"<script>/* Put in by Rouh. This page is sandboxed, so the browser gives it"
        b" no storage and throws when a script touches it. This stand-in lives in"
        b" memory and is forgotten when the page closes. Asked how it should be"
        b" drawn, it answers dark, which is how Rouh is drawn. */\n"
        b"(function(){var T=" + told + b";"
        b"function m(){var d=Object.create(null);return{"
        b"getItem:function(k){k=String(k);return k in d?d[k]:(/theme/i.test(k)?T:null)},"
        b"setItem:function(k,v){d[String(k)]=String(v)},"
        b"removeItem:function(k){delete d[String(k)]},"
        b"clear:function(){for(var k in d)delete d[k]},"
        b"key:function(i){var s=Object.keys(d);return i>=0&&i<s.length?s[i]:null},"
        b"get length(){return Object.keys(d).length}}}"
        b"['localStorage','sessionStorage'].forEach(function(n){"
        b"try{if(window[n])return}catch(e){}"
        b"try{Object.defineProperty(window,n,{value:m(),configurable:true})}catch(e){}"
        b"});"
        b"})();</script>\n"
    )


def address_script() -> bytes:
    """The page telling the page that frames it where it is and what it is called.

    A framed page is sandboxed and has an origin of its own, so nothing around
    it can read its address, its title or its history. The canvas's breadcrumb
    needs all three: to say where the reader is, and to take them back a level
    when they have followed a link inside the frame. So the page says so itself, in
    a message to its parent and to nobody else, once as soon as this runs and
    again when the page's own ``<title>`` has been read.

    It carries the address and the title and nothing else, and it is sent only
    when there is a parent to send it to.
    """
    kind = ADDRESS_MESSAGE.encode("ascii")
    return (
        b"<script>/* Also put in by Rouh. This page is sandboxed, so the page that"
        b" frames it cannot read where it is. It says so itself, to that page and to"
        b" nobody else. */\n"
        b"(function(){var p;try{p=window.parent}catch(e){return}"
        b"if(!p||p===window)return;"
        b"function tell(){try{p.postMessage({type:'" + kind + b"',"
        b"href:String(location.href),title:String(document.title||'')},'*')}catch(e){}}"
        b"tell();"
        b"if(document.readyState==='loading')"
        b"document.addEventListener('DOMContentLoaded',tell);else tell();"
        b"})();</script>\n"
    )


def place_script() -> bytes:
    """Back to where the reader was, after a reference took them away from it.

    A reference is a link in the page's words to a place: a footnote's number, "see
    below". Pressed, it leaves the reader somewhere else, in this page or in another
    page of the same explainer, with nothing on the screen that leads back. So a button
    stands at the foot of the page then, and goes the moment they are back or have
    chosen another section themselves. A link in the page's own menu is a choice of
    section and offers nothing.

    Where they were is said to Rouh too, which makes the reference a step in the tab's
    history, so its Back, the phone's swipe and the browser's Back go to the same place,
    and a page left and come back to opens where it was read to (``placeFrom`` in
    app/address.js). In a page that shows one section at a time the section is brought
    back first: the place carries the ids around it, and the one that the page answers
    to by its ``#`` is asked for.

    A page shared by a link that only reads has nothing around it: the button is the same.
    """
    up = PLACE_MESSAGE.encode("ascii")
    down = PLACED_MESSAGE.encode("ascii")
    hashed = HASH_MESSAGE.encode("ascii")
    return b"""<script>/* Also put in by Rouh: the way back from a reference to where it was pressed. */
(function(){var p=null;try{if(window.parent!==window)p=window.parent}catch(e){}
var gone=null,used=false,timer=0,pill=null,was=null,run=0;
function say(m){if(!p)return;m.type='UP';try{p.postMessage(m,'*')}catch(err){}}
function shown(e){return !!(e&&e.getClientRects().length)}
function root(){return document.scrollingElement||document.documentElement}
function scroller(e){for(;e&&e!==document.body&&e!==document.documentElement;e=e.parentElement){
var o=getComputedStyle(e).overflowY;if((o==='auto'||o==='scroll')&&e.scrollHeight>e.clientHeight+1)return e}return root()}
function spot(el){el=el||document.elementFromPoint(innerWidth/2,innerHeight/3)||document.body;
var s=scroller(el),ids=[],k='',e=el;
for(;e&&ids.length<8;e=e.parentElement)if(e.id&&e.id.length<=200)ids.push(e.id);
if(s!==root())k=s.id?'#'+CSS.escape(s.id):s.tagName.toLowerCase()+(s.classList[0]?'.'+CSS.escape(s.classList[0]):'');
return{y:Math.round(s.scrollTop),k:k,ids:ids}}
function visible(e){if(!shown(e))return false;var r=e.getBoundingClientRect();return r.bottom>0&&r.top<innerHeight}
function hash(id){var h='#'+encodeURIComponent(id);
if(location.hash===h)window.dispatchEvent(new HashChangeEvent('hashchange'));
else try{location.replace(String(location.href).split('#')[0]+h)}catch(err){}}
function hide(){was=gone=null;if(pill){pill.remove();pill=null}}
function back(to){hide();clearTimeout(timer);var mine=++run,ids=to.ids||[],left=ids.slice().reverse(),until=Date.now()+2500;
var inner=ids.length?document.getElementById(ids[0]):null;
function find(){if(mine!==run)return;if(inner&&!shown(inner)&&left.length){hash(left.shift());setTimeout(find,40);return}hold()}
function hold(){if(mine!==run)return;var s=null;try{s=to.k?document.querySelector(to.k):root()}catch(err){}
if(s&&Math.abs(s.scrollTop-to.y)>2)s.scrollTo({top:to.y,behavior:'instant'});
if(Date.now()<until)setTimeout(hold,100)}find()}
function offer(press){hide();var b=document.createElement('button');b.type='button';b.setAttribute('data-rouh-back','');
b.style.cssText='all:initial;box-sizing:border-box;position:fixed;left:50%;bottom:calc(16px + env(safe-area-inset-bottom));transform:translateX(-50%);z-index:2147483000;min-height:44px;padding:0 20px;border-radius:22px;border:1px solid #6b7687;background:#1b2029;color:#fff;font:600 15px/1.2 -apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;white-space:nowrap;cursor:pointer;box-shadow:0 4px 16px rgba(0,0,0,.35)';
b.textContent='Back to where you were';
b.addEventListener('focus',function(){b.style.outline=b.matches(':focus-visible')?'3px solid #7db4ff':'none';b.style.outlineOffset='2px'});
b.addEventListener('blur',function(){b.style.outline='none'});
b.addEventListener('click',function(e){e.preventDefault();e.stopPropagation();press()});
(document.body||document.documentElement).appendChild(b);pill=b}
function report(){timer=0;if(was&&visible(was))hide();say({spot:spot()})}
window.addEventListener('scroll',function(){if(used&&!timer)timer=setTimeout(report,250)},{capture:true,passive:true});
['wheel','touchstart','pointerdown','keydown'].forEach(function(n){
window.addEventListener(n,function(){used=true;run++},{capture:true,passive:true})});
window.addEventListener('click',function(e){
if(e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey||!e.target||!e.target.closest)return;
if(pill&&pill.contains(e.target))return;
var menu=e.target.closest('nav,aside,[role=navigation],[role=tablist],[role=menu]');
if(menu){if(e.target.closest('a,button'))hide();return}
var a=e.target.closest('a[href]'),u,home;if(!a||(a.target&&a.target!=='_self'))return;
try{u=new URL(a.href);home=new URL(document.baseURI)}catch(err){return}
if(u.origin!==home.origin||u.hash.length<2)return;
var at=spot(a),old=location.hash,raw=a.getAttribute('href')||'';clearTimeout(timer);timer=0;
if(raw.charAt(0)!=='#'&&u.href.split('#')[0]!==home.href.split('#')[0]){say({spot:at,ref:true});return}
var from=was,tries=0;
(function look(){if(from&&visible(from)&&!visible(a)){hide();report();return}
if(visible(a)){if(++tries<25)setTimeout(look,80);return}
offer(function(){back(at);say({back:true})});was=a;gone=p?null:{h:old,s:at};say({spot:at,jump:true});timer=setTimeout(report,300)
})()},true);
window.addEventListener('message',function(e){if(!p||e.source!==p||!e.data)return;var m=e.data;
if(m.type==='HASH'&&m.back)offer(function(){hide();say({back:true})});
if(m.type==='DOWN'&&m.spot&&typeof m.spot.y==='number')back(m.spot)});
window.addEventListener('hashchange',function(){if(gone&&location.hash===gone.h)back(gone.s)});
function ready(){say({ready:true})}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',ready);else ready();
})();</script>
""".replace(b"'UP'", b"'" + up + b"'").replace(b"'DOWN'", b"'" + down + b"'").replace(b"'HASH'", b"'" + hashed + b"'")


def keys_script() -> bytes:
    """The keyboard, both ways across the frame's edge.

    Keys pressed inside a frame stay inside it, and keys pressed outside it
    stay outside. Both halves of the tasks view's keyboard need to cross.

    Up: Escape, Backspace and Cmd + Left are Rouh's - they climb one
    level of the canvas's breadcrumb - so the page hands them up, and so are
    Alt + Left and Alt + Right, Back and Forward through Rouh's history
    (17 December 2026), which the page stops so the browser's own Back does
    not move the frame as well. Escape goes
    up even where the page has a use of its own for it: backing out of what is
    loaded is what a reader means by Escape, and it is the one key they cannot
    get wrong. Cmd+K, or Ctrl+K, goes up too: it opens search, which is
    supposed to work from anywhere, and a task page on the canvas holds the
    whole window.

    Down: every other key is the page's - the arrows that walk its tasks, Enter
    that opens one, Space that unfolds one, "/" that goes to its search box. A
    reader who has not yet clicked into the frame has the keyboard on Rouh's
    own page, so Rouh sends those keys down and they are pressed here.
    """
    up = KEY_MESSAGE.encode("ascii")
    down = TYPE_MESSAGE.encode("ascii")
    mine = json.dumps(list(FRAME_KEYS), separators=(",", ":")).encode("ascii")
    return (
        b"<script>/* Also put in by Rouh. A key pressed in a frame never reaches the"
        b" page around it, and the other way about. These two carry the few that have"
        b" to cross. */\n"
        b"(function(){var p;try{p=window.parent}catch(e){return}"
        b"if(!p||p===window)return;var M=" + mine + b";"
        b"window.addEventListener('keydown',function(e){"
        b"if(e.defaultPrevented||M.indexOf(e.key)<0)return;"
        b"var a=document.activeElement,typing=a&&/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName);"
        b"if(e.key==='Backspace'&&typing)return;"
        b"if((e.key==='ArrowLeft'||e.key==='ArrowRight')&&!e.altKey&&!e.metaKey)return;"
        b"if(e.key==='ArrowRight'&&!e.altKey)return;"
        b"if(e.altKey&&typing&&a.value)return;"
        # Alt+Left and Alt+Right are Rouh's Back and Forward: the browser's own would move only
        # this frame's history, so they are stopped here and handed up.
        b"if((e.key==='ArrowLeft'||e.key==='ArrowRight')&&e.altKey)e.preventDefault();"
        b"if((e.key==='k'||e.key==='K')&&!e.metaKey&&!e.ctrlKey)return;"
        b"try{p.postMessage({type:'" + up + b"',key:e.key,alt:!!e.altKey,meta:!!e.metaKey,"
        b"ctrl:!!e.ctrlKey},'*')}catch(err){}"
        b"},false);"
        b"window.addEventListener('message',function(e){"
        b"if(e.source!==p)return;var m=e.data;"
        b"if(!m||m.type!=='" + down + b"'||typeof m.key!=='string')return;"
        b"var a=document.activeElement,t=a&&a!==document.body?a:(document.body||document);"
        b"try{t.dispatchEvent(new KeyboardEvent('keydown',{key:m.key,bubbles:true,cancelable:true,"
        b"altKey:!!m.alt,ctrlKey:!!m.ctrl,metaKey:!!m.meta,shiftKey:!!m.shift}))}catch(err){}"
        b"},false);"
        # That somebody is at this page, said at most every 20 seconds: a hand moving in a frame is
        # never seen by the page around it, which sent a notice to the phone of a person reading here.
        b"var h=0,at='';['pointermove','pointerdown','wheel','touchmove','keydown'].forEach(function(n){"
        # A browser says the pointer moved when only the page under it did.
        b"window.addEventListener(n,function(e){if(n==='pointermove'){var w=e.screenX+','+e.screenY,s=!at||at===w;"
        b"at=w;if(s)return}var t=Date.now();if(t-h<20000)return;h=t;"
        b"try{p.postMessage({type:'rouh-page-here'},'*')}catch(err){}},{passive:true,capture:true})})"
        b"})();</script>\n"
    )


def typing_script() -> bytes:
    """Says when a field of this page is being typed in, and when it no longer is.

    Petar, 29 December 2026, writing a comment on a page on his iPhone: the page's row
    of tools stood under the phone's clock. The keyboard had slid the window down, and
    Rouh follows it only for a field it knows has the focus (``screenMetrics`` in
    app/controls.js), which one inside a frame is not. One bit, on or off, and only when
    it changes. A field taken off the page while it has the focus (a comment sent or
    given up) says nothing in some browsers, so it is looked at while it is on.
    """
    kind = TYPING_MESSAGE.encode("ascii")
    return (
        b"<script>/* Also put in by Rouh: whether a field here is being typed in, so the"
        b" page around this one makes room for a phone's keyboard. */\n"
        b"(function(){var p;try{p=window.parent}catch(e){return}if(!p||p===window)return;"
        b"var on=false,watch=0;"
        b"function typing(){var a=document.activeElement;"
        b"while(a&&a.shadowRoot&&a.shadowRoot.activeElement)a=a.shadowRoot.activeElement;"
        b"if(!a||a===document.body)return false;"
        b"if(a.tagName==='INPUT')return !/^(button|checkbox|color|file|hidden|image|radio|range|reset|submit)$/i.test(a.type);"
        b"return a.tagName==='TEXTAREA'||a.tagName==='SELECT'||!!a.isContentEditable}"
        b"function say(now){if(now===on)return;on=now;clearInterval(watch);"
        b"if(on)watch=setInterval(look,250);"
        b"try{p.postMessage({type:'" + kind + b"',on:on},'*')}catch(e){}}"
        b"function look(){say(typing())}"
        b"window.addEventListener('focusin',function(){say(typing())},true);"
        b"window.addEventListener('focusout',function(){setTimeout(look,0)},true);"
        b"window.addEventListener('pagehide',function(){say(false)});"
        b"})();</script>\n"
    )


def find_script() -> bytes:
    """Rouh's find bar, inside the page on the canvas.

    A frame's words cannot be read from the page around it, so the page finds
    them itself: it is sent the words and which match is the current one, marks
    every match grey and the current one yellow with the browser's highlight
    layer (nothing in the page is rewritten), brings the current one into view,
    and says how many it found. It says so again when its own words change.
    Case is ignored and a run of spaces matches one space, as in Chrome.

    Cmd+F (Ctrl+F off a Mac) and Cmd+G pressed inside the page are stopped and
    handed up, so the bar opens, or moves on, wherever the reader's keyboard is.
    """
    ask = FIND_MESSAGE.encode("ascii")
    say = FOUND_MESSAGE.encode("ascii")
    key = FIND_KEY_MESSAGE.encode("ascii")
    ask_key = ASK_KEY_MESSAGE.encode("ascii")
    return (
        b"<script>/* Also put in by Rouh: its find bar, inside this page. */\n"
        b"(function(){var p;try{p=window.parent}catch(e){return}if(!p||p===window)return;"
        b"var mac=/Mac|iPhone|iPad/.test(navigator.platform||navigator.userAgent||'');"
        b"var ar=false;window.addEventListener('keyup',function(e){if(e.code==='AltRight')ar=false},true);"
        b"window.addEventListener('blur',function(){ar=false});"
        b"window.addEventListener('keydown',function(e){if(e.code==='AltRight')ar=true;"
        b"if(e.code==='KeyR'&&e.altKey&&!e.shiftKey&&!e.getModifierState('AltGraph')&&!(ar&&e.ctrlKey)&&(mac?e.metaKey&&!e.ctrlKey:"
        b"!e.metaKey)){e.preventDefault();if(!e.repeat)try{p.postMessage({type:'" + ask_key + b"'},'*')}"
        b"catch(err){}return}"
        b"if(e.defaultPrevented||e.altKey||(mac?!e.metaKey||e.ctrlKey:!e.ctrlKey||e.metaKey))return;"
        b"var k=e.key&&e.key.toLowerCase();if(k!=='f'&&k!=='g')return;e.preventDefault();"
        b"try{p.postMessage({type:'" + key + b"',key:k,shift:!!e.shiftKey},'*')}catch(err){}},true);"
        b"var H=window.CSS&&CSS.highlights&&typeof Highlight==='function'?CSS.highlights:null;"
        b"var q='',at=-1,gen=0,R=[],styled=false,timer=0,mo=null,told=-1;"
        b"function style(){if(styled||!H)return;styled=true;"
        b"var css='::highlight(rouh-find){background-color:rgba(128,128,128,.45);color:inherit}'"
        b"+'::highlight(rouh-find-now){background-color:#ffd60a;color:#141100}';"
        b"try{var sh=new CSSStyleSheet();sh.replaceSync(css);"
        b"document.adoptedStyleSheets=document.adoptedStyleSheets.concat([sh])}catch(err){"
        b"var st=document.createElement('style');st.textContent=css;(document.head||document.documentElement).appendChild(st)}}"
        b"function seen(n){var e=n.parentElement;if(!e)return false;"
        b"if(e.closest('script,style,noscript,textarea,template,svg title'))return false;"
        b"if(e.checkVisibility?e.checkVisibility({visibilityProperty:true}):e.getClientRects().length)return true;"
        b"for(;e;e=e.parentElement){var d=getComputedStyle(e).display;if(d==='none')return false;"
        b"if(d!=='contents')return !!(e.checkVisibility?e.checkVisibility({visibilityProperty:true}):e.getClientRects().length)}return false}"
        b"function all(){R=[];if(!q||!document.body)return;"
        b"var w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT),T=[],P=[],s='',sp=false,n;"
        b"while((n=w.nextNode())){if(!seen(n))continue;var v=n.nodeValue||'';"
        b"for(var i=0;i<v.length;i++){var c=v.charAt(i);if(/\\s/.test(c)){if(sp)continue;c=' ';sp=true}else sp=false;"
        b"s+=c.toLowerCase().length===1?c.toLowerCase():c;T.push(n);P.push(i)}"
        b"if(s.length>400000)break}"
        b"var t=q.toLowerCase().replace(/\\s+/g,' ');"
        b"for(var j=s.indexOf(t);j>=0&&R.length<2000;j=s.indexOf(t,j+t.length)){"
        b"var r=document.createRange();try{r.setStart(T[j],P[j]);r.setEnd(T[j+t.length-1],P[j+t.length-1]+1);R.push(r)}catch(err){}}}"
        b"function paint(go){if(!H)return;style();"
        b"H.set('rouh-find',new Highlight(...R));"
        b"H.set('rouh-find-now',at>=0&&R[at]?new Highlight(R[at]):new Highlight());"
        b"if(go&&at>=0&&R[at]){var b=R[at].getBoundingClientRect();"
        b"if(b.top<0||b.bottom>innerHeight||b.left<0||b.right>innerWidth){"
        b"var e=R[at].startContainer.parentElement;if(e)e.scrollIntoView({block:'center',inline:'nearest'})}}}"
        b"function tell(f){if(!f&&R.length===told)return;told=R.length;"
        b"try{p.postMessage({type:'" + say + b"',n:R.length,gen:gen},'*')}catch(err){}}"
        b"function watch(){if(mo||!window.MutationObserver||!document.body)return;"
        b"mo=new MutationObserver(function(){if(!q)return;clearTimeout(timer);"
        b"timer=setTimeout(function(){all();paint(false);tell()},300)});"
        b"mo.observe(document.body,{childList:true,subtree:true,characterData:true})}"
        b"window.addEventListener('message',function(e){if(e.source!==p)return;var m=e.data;"
        b"if(!m||m.type!=='" + ask + b"'||typeof m.q!=='string')return;"
        b"var nq=m.q.slice(0,500);gen=m.gen|0;"
        b"if(nq!==q||m.again){q=nq;all();told=-1}"
        b"at=typeof m.at==='number'?m.at:-1;"
        b"if(!q){R=[];at=-1;if(H){H.delete('rouh-find');H.delete('rouh-find-now')}tell(1);return}"
        b"watch();paint(!!m.go);tell(1)},false)})();</script>\n"
    )
