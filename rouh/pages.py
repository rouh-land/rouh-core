"""Pages from the person's workspace, shown whole on Rouh's canvas.

The person's own assistant delivers its work as pages: one self-contained
``index.html`` per step, under the task that owns it. Until this module a
finished page reached the canvas only as a link to the laptop's own Ask AI
server, which opened on the laptop and nowhere else. Rouh serves the pages
itself, from the workspace in its own checkout (``config.assistant_repo``,
which since 21 September 2026 is ``workspace/`` beside this file), to a
signed-in session only, and the canvas shows them in a frame.

What may be served. Every rule is checked on the path as asked, and again after
every link in it has been followed:

- only files under one of the top folders in ``TOPS``
- only the kinds of file a page is made of (``TYPES``). This is a list of what
  is allowed, not of what is refused: the laptop's proxy once refused by
  suffix, and a file named just ``.env`` has no suffix, so it handed out the
  key (workspace commit 5376061)
- never a name starting with a dot, at any depth: ``.env``, ``.git``,
  ``.claude``, and ``..``
- never a database (any name holding ``.sqlite3``, which covers its ``-wal``
  and ``-shm`` files), never a ``.md`` file (a task's ``AGENTS.md`` is its
  whole internal record), and never a folder, so there are no listings
- never an encoded slash, backslash, percent sign, dot or NUL in the address as
  it arrived, so nothing is decoded twice
- and never anything ``read_workspace`` refuses: its own checks run as well
  (``workspace.resolve``), rather than a second list kept here

One page at a time can be let out from behind that sign-in, and only by the
person who owns it: **Share** in the top bar makes it public and gives it an
address of its own under ``/p/<token>``. That route is in ``rouh/web/views.py`` and
the store is ``sharing.py``; what it serves is this module's own ``read``,
with no ``at``, so a public page is checked, sandboxed and assembled exactly
as a page opened at its own address always was - and gets no Ask AI drawer,
because there is no signed-in page around it to carry a question. A link the
owner said may be changed, and a page shared with a person by email, are the
exception: Rouh serves a page of its own around them, which frames this
module's page exactly as the canvas does and carries the drawer's questions
(``rouh/web/guests.py``). Nothing here needed relaxing for any of it.

A page runs its own scripts, so it is kept apart from Rouh. Every file goes
out with ``HEADERS``, whose Content-Security-Policy sandboxes it: the browser
gives it an origin of its own that matches nothing. It then cannot read
Rouh's cookies or reach into the page around it, and it cannot send anything
with fetch, a WebSocket or a form. Without that last part a page could open
Rouh's own socket and talk to Rouh as the person. The frame on the canvas
carries the same sandbox (``FRAME_SANDBOX``, in app.js), so a page stays apart
even if a header were ever lost on the way.

A sandboxed page gets no storage either: the browser throws the moment a script
touches ``localStorage``. A page that does not guard that line stops dead. So
every page is given a stand-in, a store in memory that is forgotten when the
frame closes, put in at serve time the way the laptop's Ask AI server puts in
its drawer. The page on disk is never changed.

A framed page also says where it is. Nothing around a sandboxed page can read
its address or its title, and the task browser needs both: to say where the
reader has got to, and to take them back a step after they have followed a link
inside the frame. So the page tells the page that frames it, and nobody else
(``address_script``).

Who fetches a framed page. Not the frame. The browser sends Rouh's sign-in
with a request the page around the frame starts, and does not send it with a
request the frame starts for itself, because a sandboxed frame has an origin of
its own. The first load was the page's and worked; every page the reader
reached from inside the frame was the frame's own request, and Rouh answered
it "Sign in to Rouh first." That is what the task browser showed on the live
server. So Rouh's own page fetches the markup, with its own sign-in, and
hands it to the frame as text. It is the same page, sandboxed by the frame's
own ``sandbox`` attribute, with a few lines more in its head (``frame_head``,
``frame_script``):

- where it is, in a ``<base>``, because a page handed over as text has no
  address of its own and every relative link and picture in it has to go on
  resolving as it did
- the half of ``CSP`` the frame's attribute does not carry, said where the page
  can read it (``FRAME_CSP``)
- a link clicked inside the frame, handed to the page around it rather than
  followed by the frame (``follow_script``)
- the few keys that have to cross the frame's edge, both ways (``keys_script``)
- the Ask AI drawer's questions, and the index's own category changes, handed
  out through the page around the frame for the same reason a link is
  (``ask_script``, and ``askai.py``)

There was a fourth until 21 September 2026: a drag anywhere on the page moved
the page under your hand, the way a map moves. It had to go. It took the
pointer on ``pointerdown`` and put ``user-select: none`` on everything as soon
as the hand moved three pixels, so **nothing on a workspace page could be
selected** - and selecting a passage is the whole way in to Ask AI. It also
took the pointer off the index's own drag, which is how a task is filed into
another category. Two of the three things a person does on these pages were
dead so that the third could scroll without a wheel. The frame scrolls.

Nothing can catch a page sending *itself* somewhere, which the workspace's own
index does every time Enter is pressed on a task. So the refusal is a page too
(``signed_out_page``): it hands its own address back to the page around the
frame, which is signed in, fetches it and puts it back.

Files kept beside a page. The browser sends no sign-in with the requests a
sandboxed page makes by itself, so a picture, style sheet, script or font kept
beside a page would be refused, and the page would show without it. So when a
page is sent, every such file its markup names is put into it, each as a
``data:`` address holding the whole file (``with_files``). A file goes in only
if it passes exactly the rules above, through ``check``, as if the browser had
asked for it from the page's own address, and only as what the browser would
have used it as: a picture as a picture, a style sheet as a style sheet, a
script as a script. A reference that fails is left as it was, and so are
absolute addresses and other sites' addresses. Modules are put in the same
way, with their own imports: a page's import map has each exact name it maps
put in (the one copy of a library), and every relative import, or import
through one of the map's folder prefixes, becomes the data: address of the
file it names, because a data: module has no folder to resolve one from.
Before 9 November 2026 a page built on modules - the three.js viewer of task
178 - stopped at its first import, refused by CORS, and said "Loading the
model…" for ever. A file a page's script reads for itself cannot be fetched
either (``connect-src 'none'``), so a page names it in a data block,
``<script type="model/gltf-binary" src=...>`` (``DATA_BLOCKS``), which is put
in like a picture and read out of the element. So are a file over
``INLINE_FILE_MAX`` and any file that would take the page past
``INLINE_PAGE_MAX``, each with a line in the log. Pictures a script loads by
itself, and style sheets a style sheet imports, are not covered.

Except a page Rouh frames on the canvas for a signed-in person: there a
picture an ``<img>``, ``<source>`` or SVG ``<image>`` names is given an address
of its own that carries its own credential, and is fetched by the browser as it
comes into view (``read(pictures=...)``, `rouh/picturelinks.py`). Put in, the
211 screenshots of one step's page made it 16.9 MB, and it took more than 30
seconds to arrive (7 November 2026). A picture a style names is still put in.

Ask AI. A page of work has a drawer on it: select a passage and ask about it.
It is the workspace's own drawer, put into the page as it is sent the way the
laptop's own proxy puts it in, and the only thing changed about it is how its
questions leave the page - they cannot, so they go out through the page that
frames it, which is signed in. ``askai.py`` is the whole of it. A page opened
at its own address gets no drawer, because there is no signed-in page around it
to carry a question, and a drawer that cannot ask anything is worse than none.

How a page is drawn. Rouh is dark, and only dark. A workspace page that has
no storage would otherwise fall back to the reader's own machine and come out
light inside a dark screen, so the storage stand-in answers the page's own
colour lookup with "dark" until the page sets one itself (``storage_script``).
app.css says the same thing to the frame, which Chromium passes on to the page
inside; Safari does not, which is why the stand-in answers as well.

Where the rest of it is. This module is the way in: the headers, the limits and
`read`, which serves one file. Which file an address names, and whether it may
be served, is `pages_reading.py`. The scripts and the messages between a page and
Rouh are `pages_scripts.py`, with `pages_script_follow.py` and `pages_script_ask.py`,
and `pages_frames.py` puts them into the page. The files beside a page are put
into it by `pages_inliner.py`. Where each element is in the file is
`pages_places.py`, and a page's address, tile and title are `pages_listing.py`.
What another module reads of theirs is reached here, as ``pages.<name>``.
"""
from __future__ import annotations

import os

from .pages_frames import SIGNED_OUT, signed_out_page, with_storage  # noqa: F401
from .pages_inliner import (  # noqa: F401
    BY_ADDRESS, MEDIA, SCRIPTS, STYLESHEETS, _ATTR, _BASE, _RAW_END, _TAG, _Inliner, _script_type,
    _value, with_files)
from .pages_listing import (  # noqa: F401
    _TITLE, _step_key, blocks_for, explainer_parts, pages_near, title_of, url_for)
from .pages_places import (  # noqa: F401
    _TAG_OR_END, _UNMARKED, MARK, element_at, element_spans, enclosing, with_marks)
from .pages_reading import (  # noqa: F401
    ENCODED, ROUTE, TOPS, TYPES, Missing, _check_parts, _read_upto, check, clean_file)
from .workspace import Refused, resolve  # noqa: F401

#: Scripts run, and the page is given an origin of its own; it may be framed
#: only by Rouh's own page; and it cannot send anything by fetch, WebSocket,
#: EventSource, beacon or form.
CSP = ("sandbox allow-scripts; frame-ancestors 'self'; "
       "connect-src 'none'; form-action 'none'")

#: Sent with every file served, and with every refusal.
HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    # Cloudflare sits in front and keeps some files by their extension. A
    # private page kept there would go to the next person who asks for it,
    # signed in or not.
    "Cache-Control": "no-store, private",
}

#: The frame's own sandbox on the canvas, in app.js: scripts, and nothing else.
#: No same origin, no forms, no navigating Rouh's page. The task frame adds
#: downloads, for a task's files (`rouh/filelinks.py`), and new tabs, so a link
#: in a page is a link the browser opens in one (`follow_script`).
FRAME_SANDBOX = "allow-scripts"

#: The largest file served. A page and its pictures are far smaller.
MAX_BYTES = 50_000_000

#: The largest file put into a page, by its own size.
INLINE_FILE_MAX = 8_000_000

#: The most put into one page in all, counted by the files' own sizes, each time
#: one is put in. Past either limit a reference is left as it was. The largest
#: page in the workspace takes in 2.9 MB, and a phone is never sent more than
#: this.
INLINE_PAGE_MAX = 15_000_000


def read(root, asked: str, raw: str = "", at: str | None = None,
         askai: bytes = b"", mark: bool = False,
         source: str | None = None, pictures=None, files=None) -> tuple[bytes, str]:
    """A file's bytes and its type. A page comes with the files it names put
    into it, and with the storage stand-in.

    ``at`` is the address the page is at, and is given only when Rouh is the
    one framing it: a framed page is handed to the frame as text, so it has to
    be told where it is and given the few things it can only do in a frame.

    ``askai`` is the Ask AI drawer for this page, built by ``askai.py``, and is
    put in only where ``at`` is.

    ``mark`` marks every element with where it is in the file, for a reader
    who may change the page and points at part of it (`with_marks`). It is
    done first, on the file as it is on disk, so the numbers are the file's.

    ``source`` is the page as it was at some earlier moment, served in place of
    the file on disk (`rouh/pagehistory.py`). The path is still checked as it
    always is, so an old version is only ever of a page that may be served.

    ``pictures`` links the pictures the page names rather than putting them in
    (``with_files``), and is given only with ``at``.

    ``files`` is the address of a working file a link in the page names, by its
    path in the workspace, or None for one it may not have (`NOT_DOWNLOADS`):
    the owner's signed download link (`rouh/filelinks.py`), or a place inside
    the share that shows it (`rouh/taskshare.py`).
    """
    target = check(root, asked, raw)
    suffix = os.path.splitext(target.name.lower())[1]
    try:
        body = _read_upto(target, MAX_BYTES) if source is None \
            else source.encode("utf-8", "surrogateescape")
    except OSError:
        raise Missing(f"There is no file at {asked} in the workspace.") from None
    if len(body) > MAX_BYTES:
        raise Refused(f"{asked} is larger than {MAX_BYTES // 1_000_000} MB.")
    if suffix == ".html":
        if mark:
            body = with_marks(body.decode("utf-8", "surrogateescape")).encode(
                "utf-8", "surrogateescape")
        body = with_storage(with_files(root, asked, body,
                                       pictures if at is not None else None, files), at, askai)
    return body, TYPES[suffix]
