"""Which file an address under the workspace names, and whether it may be served.

The top folders anything is served from, the kinds of file a page is made of,
and `check`, which holds a path to every rule the head of `pages.py` lists,
as it was asked and again where its links led. Every file goes through it: one
asked for by its address, one put into a page (`pages_inliner.py`), and one
looked for near a page that is not there (`pages_listing.py`).

`pages` imports this module at its top, so what another module reads of it is
reached as `pages.<name>`.
"""
from __future__ import annotations

import os
from pathlib import Path

from .workspace import Refused, resolve

#: The address pages are served under. The page's own path follows it, so its
#: relative links to its pictures, styles and scripts resolve under it too.
ROUTE = "/workspace/"

#: The only top folders anything is served from.
#:
#: `work`, `private` and `unfiled` arrived on 21 September 2026, when the flat
#: `tasks/NN.name` became a tree of projects and a task moved under the project
#: that owns it. `tasks` stays for a workspace that has not been reshaped -
#: there is none here now, and the rule costs nothing to keep true. The rule
#: this enforces is unchanged and is the one that matters: a named top folder
#: and nothing else, so the workspace root, `_context/`, `bin/` and `.git/` are
#: unreachable however the address is written - as `_askai/` was, before it was
#: deleted along with the rest of the retired proxy.
#:
#: `rouh` is the Rouh column's folder, beside Work and Personal since 29
#: September 2026 (`objecttree.columns_are_folders`). Left out of this, every
#: page in it answered "Not found." and a task folder made in it by hand - task
#: 69, the Rouh logo - was never walked, so never became a row. A column made
#: later needs its folder named here too.
TOPS = ("tasks", "archive", "examples", "work", "private", "rouh", "unfiled")

#: The only kinds of file served, each with the type it is sent as.
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    # A 3D model in one file (glTF's binary form). A page reads it out of a
    # data block it names, `<script type="model/gltf-binary" src=...>`, which
    # is put in like a picture (`_Inliner`): the page is sandboxed with no
    # connect-src, so it could never fetch the file itself.
    ".glb": "model/gltf-binary",
    # A video or a sound beside its page, and the subtitles that go with it.
    # A framed page names them by addresses of their own, as it does its
    # pictures (`MEDIA`, `rouh/picturelinks.py`): a video is far too large to
    # put into a page. Until 25 November 2026 none of these was served, and
    # the two-minute demo of step 197-02 sat in the workspace and answered
    # "Not found." to its own page's player and to its own link.
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".mp3": "audio/mpeg",
    ".vtt": "text/vtt; charset=utf-8",
    # No browser shows a subtitle file of this kind as anything but a
    # download, so it is sent as the plain text it is.
    ".srt": "text/plain; charset=utf-8",
}

#: Encoded forms never followed, looked for in the address as it arrived.
ENCODED = ("%2f", "%5c", "%25", "%2e", "%00")


class Missing(Refused):
    """A path that passes every rule but names no file."""


def _check_parts(parts, asked: str) -> None:
    parts = list(parts)
    for part in parts:
        if not part:
            raise Refused(f"{asked} has an empty part in it.")
        if part.startswith("."):
            raise Refused(
                f"{asked} goes through {part}, and nothing whose name starts with a dot "
                "is ever served."
            )
    if not parts or parts[0] not in TOPS:
        raise Refused(
            f"{asked} is not under one of {', '.join(t + '/' for t in TOPS)}, and "
            "only pages there are shown."
        )


def _check_kind(name: str, asked: str) -> None:
    low = name.lower()
    if ".sqlite3" in low:
        raise Refused(f"{asked} is a database, and databases are never served.")
    suffix = os.path.splitext(low)[1]
    if suffix == ".md":
        raise Refused(
            f"{asked} is a notes file. No .md file is served, a task's AGENTS.md "
            "included."
        )
    if suffix not in TYPES:
        raise Refused(
            f"{asked} is not a kind of file a page is made of "
            f"({', '.join(sorted(TYPES))})."
        )


def clean_file(root, rel: str) -> str:
    """The file a page's clean address names, or ``rel`` as it is.

    An explainer's pages link to each other without ``.html`` (Petar, 28 November 2026, step
    169-18: "do we need that ... aren't we doing anything with python behind?"), so
    ``.../169-18.x/how-it-is-made`` is ``how-it-is-made.html`` beside it, and a step's folder
    asked for with its slash, ``.../169-18.x/``, is its ``index.html``. Only where that file is
    there: a name that is a file of its own, or a folder with no ``index.html``, is left alone for
    ``check`` to answer as it always has. The old ``.html`` addresses are unchanged.
    """
    rel = str(rel or "")
    if not root or not rel or "\\" in rel or "\x00" in rel or "%" in rel or rel.startswith("/"):
        return rel
    parts = rel.rstrip("/").split("/")
    if not parts or any(not p or p.startswith(".") for p in parts) or parts[0] not in TOPS:
        return rel
    if rel.endswith("/"):
        want = rel.rstrip("/") + "/index.html"
    elif "." not in parts[-1]:
        want = rel + ".html"
    else:
        return rel
    try:
        return want if (Path(root) / want).is_file() else rel
    except OSError:
        return rel


def check(root, asked: str, raw: str = "", *, base: Path | None = None) -> Path:
    """The file ``asked`` names, if it may be served, or Refused saying why.

    ``asked`` is relative to the workspace and decoded once, as the route
    receives it. ``raw`` is the address as it arrived, still encoded.
    """
    if not root:
        raise Refused("There is no workspace on this machine.")
    low = (raw or "").lower()
    if any(token in low for token in ENCODED):
        raise Refused(
            "The address holds an encoded slash, backslash, percent sign, dot or NUL, "
            "which is never followed."
        )
    rel = clean_file(root, str(asked or ""))
    if not rel:
        raise Refused("No path was given.")
    if rel.startswith("/") or "\\" in rel or "\x00" in rel or "%" in rel:
        raise Refused(f"{rel} is not a plain path inside the workspace.")
    parts = rel.split("/")
    _check_parts(parts, rel)
    _check_kind(parts[-1], rel)

    # read_workspace's own checks: git's files, names secrets are kept under,
    # and anything a link leads to outside the folder.
    base = base if base is not None else Path(root).resolve()
    target = resolve(base, rel, base=base)
    # And this module's rules again, on where the links actually led.
    inside = target.relative_to(base).parts
    _check_parts(inside, rel)
    _check_kind(inside[-1], rel)
    if not target.is_file():
        raise Missing(f"There is no file at {rel} in the workspace.")
    return target


def _read_upto(target: Path, limit: int) -> bytes:
    """Up to ``limit`` + 1 bytes of a file that has passed ``check``.

    The path is already resolved, so a link appearing at its end since the
    check is refused rather than followed.
    """
    fd = os.open(target, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as fh:
        return fh.read(limit + 1)
