"""Everything Rouh puts into a page as it is sent, put together and put in.

The scripts are `pages_scripts.py`, `pages_script_follow.py` and
`pages_script_ask.py`. Here are the lines that go before them when Rouh frames
the page (`frame_head`), the order they all go in (`page_script`), and where in
the page they stand (`with_storage`). And the page a request with no sign-in is
answered with (`signed_out_page`), which hands its address to the page around it.
"""
from __future__ import annotations

import html
import logging
import re
from pathlib import Path

from .pages_script_ask import ask_script
from .pages_script_follow import follow_script
from .pages_scripts import (
    FOLLOW_MESSAGE, address_script, find_script, keys_script, place_script, storage_script,
    typing_script)

log = logging.getLogger("rouh.pages")

#: What a page is given in its own markup when Rouh puts it in a frame. The
#: page arrives there as text, so ``pages.HEADERS`` never reaches the browser
#: for it; the sandbox comes from the frame's own attribute, and this is the
#: rest of that header said where the page can read it.
FRAME_CSP = "connect-src 'none'; form-action 'none'"

#: What Rouh says to a request for the workspace that carries no sign-in.
SIGNED_OUT = "Sign in to Rouh first."


def signed_out_page() -> bytes:
    """The refusal, as a page, for a browser that navigated to it.

    A sandboxed frame that takes itself somewhere carries no sign-in - the
    browser sends Rouh's cookie with a request the page around the frame
    starts, and not with one the frame starts for itself - so Rouh refuses
    it. The workspace's own index takes itself somewhere every time Enter is
    pressed on a task, and the reader was left looking at these four words
    instead of at their task.

    A link clicked inside a frame is handed to the page around it before the
    frame can go anywhere (``follow_script``). Nothing can catch a page sending
    itself somewhere, so this catches it after the fact: the refusal names its
    own address to the page around the frame, which is signed in, fetches it
    and puts it back. A frame that goes anywhere by itself still lands where it
    meant to.

    Opened on its own, at its own address, it is four words and nothing else
    happens: there is no page around it to hand anything to.
    """
    kind = FOLLOW_MESSAGE.encode("ascii")
    words = SIGNED_OUT.encode("ascii")
    return (
        b'<!doctype html><meta charset="utf-8"><title>' + words + b"</title>\n"
        b'<body style="margin:0;padding:24px;color:#8b95a3;background:transparent;'
        b'font:15px/1.5 -apple-system,BlinkMacSystemFont,sans-serif">' + words + b"\n"
        b"<script>/* Put in by Rouh. A frame cannot be signed in, so it hands the"
        b" address back to the page that frames it, which is. */\n"
        b"(function(){var p;try{p=window.parent}catch(e){return}"
        b"if(!p||p===window)return;"
        b"try{p.postMessage({type:'" + kind + b"',"
        b"href:location.pathname+location.search},'*')}catch(e){}})();</script>\n"
    )


def frame_head(at: str, base: bool = True) -> bytes:
    """The two lines a page gets before anything else when Rouh frames it.

    ``at`` is the address the page is at. A framed page arrives as text rather
    than at an address of its own - that is what keeps Rouh's sign-in out of
    the browser's hands - so it is told where it is, in a ``<base>``, and every
    relative link and picture in it resolves as it always did. A page that
    already says where it is itself keeps its own answer (``base`` is False).

    The frame's own ``sandbox`` attribute keeps the page apart from Rouh, as
    ``CSP`` does when the page is opened at its own address. What the attribute
    does not carry is the promise that the page cannot call out, so that half
    is said again here, where the page itself can read it.
    """
    here = html.escape(at, quote=True).encode("utf-8", "surrogateescape")
    said = (b'<base href="' + here + b'">\n') if base else b""
    return b'<meta http-equiv="Content-Security-Policy" content="' \
           + FRAME_CSP.encode("ascii") + b'">\n' + said


#: A button tapped while a field has an on-screen keyboard is pressed on that
#: one tap. Rouh's own page loads the same file; a page on the canvas has the
#: same text boxes beside buttons (its Ask AI drawer, its comments, a task's
#: question), so it gets it too (fr_f180995a3a50). The same file takes away the browser's
#: tooltips and says their words on the card holding opens, on every page there is.
PRESS = Path(__file__).resolve().parent / "static" / "press.js"


def press_script() -> bytes:
    """`press.js`, put into the page, or nothing when it cannot be read."""
    try:
        code = PRESS.read_bytes()
    except OSError:
        log.warning("a framed page goes without press.js: it could not be read")
        return b""
    return b"<script>" + code + b"</script>\n"


def frame_script() -> bytes:
    """The six things a page can only do while Rouh is framing it: follow a
    link through the page around it, take the reader back to where a reference was
    pressed, share the keyboard with it, be searched by
    Rouh's find bar, reach Rouh's own routes through it, and take a tap on a
    button while a field has the keyboard, or a hold on anything that has more to say."""
    return follow_script() + place_script() + keys_script() + typing_script() + find_script() + ask_script() + press_script()


def page_script(at: str | None = None, base: bool = True,
                askai: bytes = b"") -> bytes:
    """Everything Rouh puts into a workspace page: the storage stand-in, the
    page saying where it is, and - when Rouh is the one framing it - where it
    is, its links, its keyboard and the Ask AI drawer.

    ``askai`` is the drawer, built by ``askai.py`` and handed in rather than
    built here: it comes off the workspace, and this module knows nothing about
    the workspace's own code. It goes in last, after the stand-in the drawer's
    script reads its width out of.
    """
    put = storage_script() + address_script()
    if at is None:
        # A page opened at its own address is on its own: the drawer could not
        # reach Rouh from there, because there is no signed-in page around it
        # to carry the request. So it is not offered rather than offered broken.
        # The way back from a reference needs nobody around it, nor does what holding a thing says.
        return put + place_script() + press_script()
    return frame_head(at, base) + put + frame_script() + askai


#: What is put into a page opened at its own address, rather than framed.
STORAGE = page_script()

#: A page that names a ``<base>`` of its own, in the bytes as they arrive. The
#: first ``<base href>`` in a page is the one the browser follows, so Rouh
#: puts none in over the top of one the page already has.
_HAS_BASE = re.compile(rb"<base\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*\bhref\s*=", re.IGNORECASE)

_HEAD = re.compile(rb"<head(?:\s[^>]*)?>", re.IGNORECASE)
_HTML = re.compile(rb"<html(?:\s[^>]*)?>", re.IGNORECASE)
_DOCTYPE = re.compile(rb"<!doctype[^>]*>", re.IGNORECASE)


def with_storage(page: bytes, at: str | None = None,
                 askai: bytes = b"") -> bytes:
    """The page with everything Rouh puts in first inside its head.

    It has to run before any of the page's own scripts, and a page reads how it
    should be drawn out of storage in the head. Never before the doctype, which
    would drop the page into the browser's old quirks mode.

    A page that already names a ``<base>`` of its own keeps it: the first one
    in a page is the one the browser follows, so Rouh's would silently take
    the page's own answer away.
    """
    script = page_script(at, base=at is not None and not _HAS_BASE.search(page),
                         askai=askai)
    for pattern in (_HEAD, _HTML, _DOCTYPE):
        found = pattern.search(page)
        if found:
            return page[: found.end()] + script + page[found.end():]
    return script + page
