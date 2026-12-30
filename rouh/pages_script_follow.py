"""The script that hands a link pressed inside a framed page to the page around it.

`pages_scripts.py` has the other scripts and the messages this one sends and is
sent, and `pages_frames.py` puts it into the page.
"""
from __future__ import annotations

import json

from . import addressing
from .pages_reading import ROUTE
from .pages_scripts import FOLLOW_MESSAGE, HASH_MESSAGE

#: The address prefixes that name an object rather than a file, which is the
#: other half of what a link inside a framed page may point at. One segment for
#: what it is - `/chat/`, `/run/`, `/artifact/`, `/task/`, `/project/` - and
#: then the name the object already has. `rouh/addressing.py` owns the scheme
#: and this reads it, so a sixth kind is a line there and nothing here.
OBJECT_ROUTES = addressing.KINDS


def picturelinks_route() -> str:
    """Where a picture, video or subtitles of a framed page is fetched by its own address."""
    from .picturelinks import ROUTE as route

    return route


def follow_script() -> bytes:
    """A link followed inside the frame, handed to the page around it.

    A sandboxed frame has an origin of its own, and the browser will not send
    Rouh's sign-in cookie with a request such a frame starts for itself. The
    first load is fine, because the page around the frame starts it; a link
    clicked inside the frame is not, and Rouh answered it with "Sign in to
    Rouh first." That is what a reader saw when they clicked a task.

    So a framed page never navigates itself. A left click on a link into the
    workspace, **or onto any object's own address**, is stopped here and the
    address is handed to the page around the frame. A link of this site's that
    is neither is left exactly as it was; another site, a place in the page
    itself, and a click meant for a new tab, are below.

    The second half of that is what makes an object page's rows work. A project
    lists its chats, its runs and what it has drawn, and each of those is a
    plain link to the address that object already has (`rouh/addressing.py`);
    a chat is a conversation and a run is a terminal, so neither is a page to
    load into a frame, and app.js opens them where they live instead
    (`frameGo`). Only the prefixes below are carried, and they are written here
    rather than taken from the page: the worst a page can say is the name of
    something to open, and Rouh decides whether there is anything there.

    A left click on an http or https address of another site opens it in a
    tab of its own, with no opener and no referrer, from here, inside the
    press. Left to the browser it would take the frame itself there. It was
    handed up to Rouh to open from 27 September 2026, when the frame could not
    open a tab at all (fr_e2dde690a576); the frame on the canvas may since
    2 October 2026 (`allow-popups` in app.js), and a tab opened from inside
    the press needs no browser to carry the press across the frame's edge,
    which Safari does not. ``frameOut`` in app.js still opens one for a frame
    that hands it up.

    A link to a place in the page itself - ``#part``, or the page's own name
    with ``#part`` on it - is moved to here, and is not left to the browser.
    The page is handed to the frame as text, so the browser has it at
    ``about:srcdoc``, and every relative address in it is read against the
    ``<base>`` Rouh put in (``frame_head``). The browser read ``#p-email``
    the same way, as the page's real address with ``#p-email`` on it, and took
    the frame there: out of ``about:srcdoc``, to an address the frame is not
    signed in at, which Rouh then loaded again from the top. Every section
    menu and every footnote on a workspace page did it. Petar, 1 October 2026,
    on a client's GDPR explainer: clicking "Her email, point by point" did
    not go there, "the whole thing refreshes". So the fragment is put onto the
    address the frame really has, with ``location.replace``: the same page,
    scrolled, with ``hashchange`` fired for a page that routes on it, and no
    step left in the tab's history (``frameWrite`` in app.js says why a step
    a frame leaves is one Back lands on with nothing to show).

    The same move is made when Rouh asks for it (``HASH_MESSAGE``), after it
    has loaded another page of the task for a link that named a place in it.

    A link pressed to open somewhere else - Cmd or Ctrl held for a new tab,
    Shift for a new window, the middle button - is the browser's, exactly as
    on any page, and nothing of the page's own sees the press. Before
    2 October 2026 the page's own script could: the "source 1" links of a
    playbook switch its section by script, and Cmd on one switched the section
    in this tab with nothing opened anywhere (Petar, "even if I hold CMD the
    page loads in the same tab", fr_2d5208267e36). So it is caught first, on
    the way down, and stopped there without being prevented: the browser opens
    the link's own address in a new tab, and the tab the person is in stays
    exactly where it was. That address is the file, `/workspace/...`, and a
    tab opened straight onto one is sent on to Rouh's own address for it by
    the server (`_rouh_address` in views.py), so the new tab is Rouh with the
    page in it. A bare ``#`` is a button dressed as a link and is left alone.
    """
    kind = FOLLOW_MESSAGE.encode("ascii")
    hashed = HASH_MESSAGE.encode("ascii")
    route = ROUTE.encode("ascii")
    # A link to a page's video, sound or subtitles carries an address of its
    # own (`LINKED_FILES`, `rouh/picturelinks.py`), which needs no sign-in, so
    # it is opened in a tab of its own from inside the press, as another
    # site's is: followed in the frame it would put a bare video where the
    # page was, and handed up it would be read as a page.
    own = picturelinks_route().encode("ascii")
    # And a task's Sources (`objectindex._sources_section`), which is a place in Rouh, not a page.
    mine = json.dumps([f"/{one}/" for one in OBJECT_ROUTES] + [addressing.SOURCES + "/"],
                      separators=(",", ":")).encode("ascii")
    return (
        b"<script>/* Put in by Rouh. This page is sandboxed, so the browser sends no"
        b" sign-in with a request it starts for itself. It asks the page that frames"
        b" it to load the address instead. */\n"
        b"(function(){var p;try{p=window.parent}catch(e){return}"
        b"if(!p||p===window)return;var mine=" + mine + b";"
        b"function jump(h){try{location.replace(String(location.href).split('#')[0]+(h||'#'))}catch(err){}}"
        b"function ours(at){if(at.indexOf('" + route + b"')===0)return true;"
        b"for(var i=0;i<mine.length;i++)if(at.indexOf(mine[i])===0)return true;"
        b"return false}"
        b"document.addEventListener('click',function(e){"
        b"if(e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;"
        b"var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;"
        b"if(!a)return;"
        b"var raw=a.getAttribute('href')||'';"
        b"if(!raw)return;"
        # The frame's own origin is "null", so what "this site" means here is
        # the address the page was told it is at, in its <base>.
        b"var u,home;try{u=new URL(a.href);home=new URL(document.baseURI)}catch(err){return}"
        # A place in this very page: moved to here, never followed (above).
        b"if(raw.charAt(0)==='#'||(raw.indexOf('#')>=0&&u.href.split('#')[0]===home.href.split('#')[0])){"
        b"if(a.target&&a.target!=='_self')return;"
        b"e.preventDefault();jump(u.hash);return}"
        b"if(u.origin!==home.origin&&/^https?:$/.test(u.protocol)){e.preventDefault();"
        b"try{window.open(u.href,'_blank','noopener,noreferrer')}catch(err){}"
        b"return}"
        b"if(u.origin===home.origin&&u.pathname.indexOf('" + own + b"')===0){e.preventDefault();"
        b"try{window.open(u.href,'_blank','noopener,noreferrer')}catch(err){}"
        b"return}"
        # A task's file, in Rouh's phone app or in Rouh for Mac's window (a Mac's WebKit that is not
        # Safari): neither can save one from here, a phone would open it in the page's place and a Mac
        # did nothing at all, so the page around saves it (`RouhPaper`, app/new_here.js).
        b"if(u.origin===home.origin&&u.pathname.indexOf('/files/')===0&&a.hasAttribute('download')"
        b"&&/RouhMobile\\/|^(?!.*Safari\\/).*Macintosh.*AppleWebKit\\//.test(navigator.userAgent)){e.preventDefault();"
        b"try{p.postMessage({type:'" + kind + b"',href:u.href,"
        b"save:a.getAttribute('download')||decodeURIComponent(u.pathname.split('/').pop())||'file'},'*')}catch(err){}"
        b"return}"
        # A file attached to the task (`objectindex._file_row`), in the same two apps: a new tab there is no
        # tab, so the page around opens it over itself, or saves what cannot be shown (`RouhPaper.open`).
        b"if(u.origin===home.origin&&u.pathname.indexOf('/attachments/')===0"
        b"&&/RouhMobile\\/|^(?!.*Safari\\/).*Macintosh.*AppleWebKit\\//.test(navigator.userAgent)){e.preventDefault();"
        b"try{p.postMessage({type:'" + kind + b"',href:u.href,"
        b"open:(a.getAttribute('download')||a.textContent||'').trim()||'file'},'*')}catch(err){}"
        b"return}"
        # A file a page in a shared task links to (`taskshare.file_link`): its
        # place under the share, which the reader's page opens in a tab of its
        # own, where the browser sends the sign-in and may save a download.
        b"if(u.origin===home.origin&&/^\\/(shared|p)\\//.test(u.pathname)&&/[?&]file=/.test(u.search)){"
        b"e.preventDefault();"
        b"try{p.postMessage({type:'" + kind + b"',href:u.href,out:true},'*')}catch(err){}"
        b"return}"
        b"if(a.target&&a.target!=='_self')return;"
        # Another page of an explainer shared as its index.html (`explainer_parts`): its
        # address is a name beside the share's, which the reader's page loads as a part.
        b"if(u.origin===home.origin&&/^\\/(shared|p)\\/[^/]+\\/[^/]*$/.test(u.pathname)"
        b"&&u.pathname.split('/')[2]===home.pathname.split('/')[2]&&/^\\/(shared|p)\\//.test(home.pathname)){"
        b"e.preventDefault();"
        b"try{p.postMessage({type:'" + kind + b"',href:u.pathname+u.search+u.hash,part:true},'*')}catch(err){}"
        b"return}"
        b"if(u.origin!==home.origin||!ours(u.pathname))return;"
        b"e.preventDefault();"
        b"try{p.postMessage({type:'" + kind + b"',href:u.pathname+u.search+u.hash},'*')}catch(err){}"
        b"},false);"
        # Cmd, Ctrl or Shift held, or the middle button: the browser's own, and
        # nothing of the page's sees it (above).
        b"function tab(e){"
        b"if(e.defaultPrevented||e.altKey)return;"
        b"if(e.type==='click'?(e.button!==0||!(e.metaKey||e.ctrlKey||e.shiftKey)):e.button!==1)return;"
        b"var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;"
        b"if(!a)return;var raw=a.getAttribute('href')||'';"
        b"if(!raw||raw==='#'||/^javascript:/i.test(raw))return;"
        b"e.stopImmediatePropagation()}"
        b"window.addEventListener('click',tab,true);window.addEventListener('auxclick',tab,true);"
        b"window.addEventListener('message',function(e){"
        b"var m=e.data;if(e.source!==p||!m||m.type!=='" + hashed + b"'"
        b"||typeof m.hash!=='string'||m.hash.charAt(0)!=='#')return;jump(m.hash)})"
        b"})();</script>\n"
    )
