"""A page named from the outside: its address, its tile on a card, its title, and what is beside it.

The address Rouh serves it at, the block that opens it on the canvas, the title
it gives itself, which files of a folder are parts of one explainer rather than
pages of their own, the pages near one that is not there, and the order a
task's steps come in.

`pages` imports this module at its top, so what another module reads of it is
reached as `pages.<name>`.
"""
from __future__ import annotations

import html
import re
from pathlib import Path
from urllib.parse import quote

from .pages_reading import ROUTE, TOPS, check
from .workspace import Refused, resolve

#: The link under every frame, drawn by app.js.
FULL_SCREEN = "Open full screen"

#: A second place the same page can be opened, named by
#: `config.assistant_review_url`. That was the laptop's own Ask AI server until
#: it was retired on 21 September 2026, and nothing names one now, so no card
#: carries this link; it is kept for a machine that really has somewhere else
#: to send a reader.
MAC_LINK = "Open on your Mac, with Ask AI"

_TITLE = re.compile(r"<title[^>]*>(.*?)</title\s*>", re.IGNORECASE | re.DOTALL)


def url_for(rel: str) -> str:
    """Rouh's own address for a page in the workspace."""
    return ROUTE + "/".join(quote(part, safe="") for part in str(rel).split("/"))


def frame_block(rel: str, title: str = "") -> dict:
    """The block that puts a page on a card: a tile that opens it on the canvas.

    Named for what it drew until 23 September 2026, the whole page in a frame
    inside the card. It draws a tile now (``frame`` in app.js): a page is only
    ever seen as itself, and the card says what it is and takes you there.
    """
    return {"block": "frame", "href": url_for(rel), "title": title or rel}


def blocks_for(rel: str, title: str = "", review_url: str = "") -> list[dict]:
    """A page's tile, and the same page on the laptop where there is one."""
    blocks = [frame_block(rel, title)]
    if review_url:
        blocks.append({"block": "link", "text": MAC_LINK, "href": review_url + rel})
    return blocks


def title_of(path) -> str:
    """The page's own title, from its <title>, or nothing."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(32768).decode("utf-8", "replace")
    except OSError:
        return ""
    found = _TITLE.search(head)
    if not found:
        return ""
    return " ".join(html.unescape(found.group(1)).split())[:120]


#: How a visual explainer built as one file per page says which files are one
#: page (`.claude/skills/bb-visual-explainer/build-pages.mjs` in the workspace).
#: Its `index.html` names its other files, and each of those names `index.html`.
_PARTS = re.compile(r'<meta\s+name="rouh-parts"\s+content="([^"]*)"', re.IGNORECASE)
_PART_OF = re.compile(r'<meta\s+name="rouh-part-of"\s+content="([^"]*)"', re.IGNORECASE)


def _head_of(path: Path, limit: int = 4096) -> str:
    try:
        with open(path, "rb") as fh:
            return fh.read(limit).decode("utf-8", "replace")
    except OSError:
        return ""


def explainer_parts(folder) -> frozenset[str]:
    """The files in a folder that are parts of its `index.html`, not pages of their own.

    Petar, 29 November 2026, on a step whose explainer listed seven pages: "they
    all make up one website so we should be seeing one page for the task. but
    once you open it, you have multiple sub pages inside." So an explainer is
    listed, counted, searched and shared as its `index.html`, and its parts
    stay reachable wherever it is. A file is a part only when both sides say
    so: `index.html` names it in `rouh-parts`, and it names `index.html` in
    `rouh-part-of`. A plain name in the same folder, never a path.
    """
    base = Path(str(folder))
    found = _PARTS.search(_head_of(base / "index.html"))
    if not found:
        return frozenset()
    out = set()
    for name in found.group(1).split():
        if "/" in name or "\\" in name or name.startswith(".") or name.lower() == "index.html" \
                or not name.lower().endswith((".html", ".htm")):
            continue
        claim = _PART_OF.search(_head_of(base / name))
        if claim and claim.group(1).strip() == "index.html":
            out.add(name)
    return frozenset(out)


def pages_near(root, asked: str, limit: int = 12) -> list[str]:
    """Pages that do exist in the task a path points into, for when it named none."""
    parts = [p for p in str(asked or "").split("/") if p]
    if len(parts) < 2 or parts[0] not in TOPS:
        return []
    base = Path(root).resolve()
    try:
        folder = resolve(base, f"{parts[0]}/{parts[1]}")
    except Refused:
        return []
    if not folder.is_dir():
        return []
    found: list[str] = []
    for candidate in sorted([*folder.glob("*.html"), *folder.glob("*/*.html")]):
        rel = f"{parts[0]}/{parts[1]}/{candidate.relative_to(folder).as_posix()}"
        try:
            check(base, rel)
        except Refused:
            continue
        found.append(rel)
        if len(found) >= limit:
            break
    return found


#: A step folder's numbers: "30-10.one-system-build" is (30, 10). A folder with
#: one number, "02.parts-manuals", comes before any with two.
_STEP = re.compile(r"^(\d+)(?:[-.](\d+))?(?=[-.])")


def _step_key(name: str) -> tuple[int, int]:
    found = _STEP.match(name)
    if not found:
        return (-1, -1)
    if found.group(2) is None:
        return (0, int(found.group(1)))
    return (int(found.group(1)), int(found.group(2)))
