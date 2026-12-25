"""Download links for a task's working files, pressed inside the task frame.

Petar, 29 September 2026, on a bank's PDF under task 18-03: "I have no way to
download it. Make a download button". Then, once it worked from Rouh's top
bar: "I like the old place of the button", which was under the file's name,
and a button on the file's own line on the task's page as well.

Both of those are inside the frame, and the frame is sandboxed with an origin
of its own, so the browser sends no sign-in with a request the frame makes
(`pages.follow_script`). Handing the press up and starting the download from
Rouh's page by script was tried first, and Petar's browser did nothing with
it, though the server sent the file every time. A browser saves what the
person pressed a link for, so the link has to work from inside the frame.

So the link carries its own credential: a token Django signs with the
server's secret, naming the account it was drawn for, its organisation, the
object's folder and the file inside it, good for `LASTS` seconds. It is drawn
only into a page a signed-in person asked for, and it is checked again when it
is used: the account must still be a whole, active one of the same
organisation, and the file must pass every rule the reading view opens it by
(`objectindex.doc_download`). The task frame is given `allow-downloads` and
nothing else new (`canvasLoad` in app.js).
"""
from __future__ import annotations

from pathlib import PurePosixPath
from urllib.parse import quote

from django.core import signing

#: Where a download link is answered (`rouh/web/views.py`, `file_link`). Open
#: at the gate, because the token is the credential (`rouh/web/gate.py`).
ROUTE = "/files/"

#: How long a link drawn into a page works. A task's page is read again every
#: time it is opened, so a link is never older than the page it is on; half a
#: day covers a page left open all day.
LASTS = 12 * 3600

_SALT = "rouh.filelinks"


class Refused(Exception):
    """A link that is not one Rouh drew, or one that has run out."""


def link(who, rel: str, doc: str) -> str:
    """The address that downloads ``doc`` of the object at ``rel``, for ``who``.

    The file's name is on the end so the address reads as the file; the token
    decides everything and the name is never read back.
    """
    token = signing.dumps({"u": str(who.user_id), "o": str(who.org_id),
                           "r": str(rel), "d": str(doc)}, salt=_SALT, compress=True)
    return ROUTE + token + "/" + quote(PurePosixPath(str(doc)).name, safe="")


def read(token: str) -> dict:
    """What a link says: its account ``u``, organisation ``o``, folder ``r``
    and file ``d``. Refused when it was not signed here or has run out."""
    try:
        said = signing.loads(str(token or ""), salt=_SALT, max_age=LASTS)
    except signing.SignatureExpired:
        raise Refused("That download link has run out. Open the file again.") from None
    except signing.BadSignature:
        raise Refused("That is not a download link Rouh made.") from None
    if not isinstance(said, dict) or not all(isinstance(said.get(k), str) and said.get(k)
                                             for k in ("u", "o", "r", "d")):
        raise Refused("That is not a download link Rouh made.")
    return said


def for_page(who, root, page: str):
    """For `pages.read`: the download link of each working file a link in the page at
    ``page`` names, for ``who``, or None for one the workspace already serves or reads.

    Petar, 26 November 2026, on step 169-15's `design-recipe.zip`: the link in the page
    answered "That page is not here any more", because a file beside a page that is not a
    page, a picture or a note had no address at all. Now it has the same link a task's
    Download button carries, for the task the page is in, checked by the same rules
    (`objectindex.doc_download`), and the task frame saves it (`allow-downloads`).
    """
    import os

    from . import objectindex, pages
    from .steps import task_part

    folder = str(page).strip("/").rsplit("/", 1)[0] if "/" in str(page).strip("/") else ""
    task = task_part(folder)
    if not task:
        return None

    def address(rel: str) -> str | None:
        suffix = os.path.splitext(str(rel).lower())[1]
        if suffix in pages.TYPES or suffix == ".md" or not str(rel).startswith(task + "/"):
            return None
        doc = str(rel)[len(task) + 1:]
        try:
            objectindex.doc_download(root, task, doc)
        except (pages.Refused, OSError):
            return None
        return link(who, task, doc)

    return address


# --- a file handed to the person's own browser by an app that cannot save one

#: Where such a copy is answered (`rouh/web/app_file.py`), under `ROUTE`, so open at the gate.
KEPT_ROUTE = ROUTE + "kept/"

#: How long the copy and its link last. It is pressed for the person the moment it is made.
KEPT_LASTS = 600

#: The most one may hold, as a chat's zip of files may (`first_handy.zip_of`).
KEPT_MOST = 300 * 1024 * 1024

_KEPT_SALT = "rouh.filelinks.kept"


def kept_folder():
    from pathlib import Path

    from .config import config

    return Path(config.data_dir) / "app-files"


def kept_tidy(now: float | None = None) -> None:
    """Take away every copy whose link has run out."""
    import time

    now = time.time() if now is None else now
    for one in kept_folder().glob("*"):
        try:
            if now - one.stat().st_mtime > KEPT_LASTS:
                one.unlink()
        except OSError:
            continue


def kept_link(who, key: str, name: str) -> str:
    token = signing.dumps({"u": str(who.user_id), "o": str(who.org_id), "k": key, "n": name},
                          salt=_KEPT_SALT, compress=True)
    return KEPT_ROUTE + token + "/" + quote(name, safe="")


def kept_read(token: str) -> dict:
    """What such a link says: its account ``u``, organisation ``o``, copy ``k`` and name ``n``."""
    try:
        said = signing.loads(str(token or ""), salt=_KEPT_SALT, max_age=KEPT_LASTS)
    except signing.SignatureExpired:
        raise Refused("That download link has run out. Press the file in Rouh again.") from None
    except signing.BadSignature:
        raise Refused("That is not a download link Rouh made.") from None
    if not isinstance(said, dict) or not all(isinstance(said.get(k), str) and said.get(k) for k in "uokn") \
            or not said["k"].isalnum():
        raise Refused("That is not a download link Rouh made.")
    return said
