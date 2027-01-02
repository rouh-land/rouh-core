"""What was typed on a page, carried into whatever the page is built from, so that building it again keeps it.

‹owner›, 2 January 2027: the page is the only original, and no edit may be lost. Hundreds of pages were made before
that from something beside them: an `index.src.html` with its style and script left out, a text a script turns into
the page. A job that builds such a page again would write over every word typed on it since.

So a few seconds after the typing stops, each block that changed is looked for, as it was, in the files of the same
item that are not pages, and changed there too, when it stands there exactly once. What cannot be found is left:
the page and its history have it, and the jobs' own instructions say to change a page where it stands
(`Visual explainer for each step`, in the agents' rules).
"""
from __future__ import annotations

import difflib
import logging
import re
import threading
from pathlib import Path

from . import pages

log = logging.getLogger("rouh.handkept")

WAIT = 4.0
KINDS = (".src.html", ".md", ".txt", ".json", ".py", ".js", ".mjs", ".tmpl", ".jinja", ".j2")
MOST_FILES, MOST_BYTES = 400, 3_000_000
_BLOCK = frozenset({"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "td", "th", "dt", "dd", "blockquote", "pre",
                    "figcaption", "caption", "summary"})
_SKIP = {".git", ".deleted", "node_modules", "temp", "images"}
#: A piece of text shorter than this stands in too many places to be told apart.
SHORTEST = 12

_waiting: dict[str, tuple] = {}
_lock = threading.Lock()


def typed(root, doc: str, before: str) -> None:
    """A page was typed on: what it was before the first save since the last carrying is what is compared."""
    with _lock:
        had = _waiting.pop(doc, None)
        if had:
            had[1].cancel()
            before = had[0]
        timer = threading.Timer(WAIT, _go, (root, doc))
        timer.daemon = True
        _waiting[doc] = (before, timer)
        timer.start()


def _go(root, doc: str) -> None:
    with _lock:
        had = _waiting.pop(doc, None)
    if had is None:
        return
    try:
        if carry(root, doc, had[0]):
            from .askai import _saved_soon

            _saved_soon()
    except Exception:  # noqa: BLE001 - the page itself has it
        log.exception("what was typed on %s could not be carried into what it is built from", doc)


def _blocks(source: str) -> list[tuple[str, str]]:
    """Each block of text of a page that holds no other: (whole, insides), as the file has them."""
    spans = [s for s in pages.element_spans(source) if s[2] in _BLOCK]
    out = []
    for n, (start, end, _) in enumerate(spans):
        if n + 1 < len(spans) and spans[n + 1][0] < end:
            continue
        whole = source[start:end]
        out.append((whole, re.sub(r"\A<[^>]*>|</[^<>]*>\Z", "", whole)))
    return out


def changes(before: str, after: str) -> list[tuple[str, str, str, str]]:
    """What the typing changed: (whole before, whole after, insides before, insides after)."""
    old, new = _blocks(before), _blocks(after)
    out = []
    for how, a, b, c, d in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if how == "equal":
            continue
        if how == "insert":
            if a:
                out.append((old[a - 1][0], "\n".join([old[a - 1][0]] + [n[0] for n in new[c:d]]), "", ""))
            continue
        rows = new[c:d]
        for n, one in enumerate(old[a:b]):
            last = n == b - a - 1
            mine = rows[n:] if last else rows[n:n + 1]
            out.append((one[0], "\n".join(x[0] for x in mine), one[1], mine[0][1] if len(mine) == 1 else ""))
    return out


def _sources(root, doc: str) -> list[Path]:
    """The files of the page's own item that a page may be built from, never a page and never another item's."""
    from . import content_page, objecttree

    page = Path(str(root)) / doc
    top = page.parent
    made = content_page._made_from(page.read_text(encoding="utf-8", errors="replace"))
    found: list[Path] = []
    todo = [top]
    while todo and len(found) < MOST_FILES:
        here = todo.pop()
        for one in sorted(here.iterdir()):
            if one.is_symlink() or one.name.startswith(".") or one.name in _SKIP:
                continue
            if one.is_dir():
                if not objecttree.is_a_task(one.name, inside_a_task=True):
                    todo.append(one)
            elif one.name.lower().endswith(KINDS) and not (made and one.name == made[0]):
                # A document the page was made from is followed the other way (`content_page.follow`).
                if one.name not in ("AGENTS.md", "CLAUDE.md") and one.stat().st_size <= MOST_BYTES:
                    found.append(one)
    return found


def carry(root, doc: str, before: str) -> int:
    """Put what was typed into what the page is built from. How many blocks were changed there."""
    page = Path(str(root)) / doc
    after = page.read_text(encoding="utf-8", errors="surrogateescape")
    done = changes(before, after)
    if not done:
        return 0
    count = 0
    for file in _sources(root, doc):
        text = was = file.read_bytes().decode("utf-8", "surrogateescape")
        for whole, whole_new, inner, inner_new in done:
            if len(re.sub(r"<[^>]*>", "", whole).strip()) < SHORTEST:
                continue
            if text.count(whole) == 1:
                text = text.replace(whole, whole_new)
            elif inner and inner_new and len(inner) >= SHORTEST and text.count(inner) == 1:
                text = text.replace(inner, inner_new)
            else:
                continue
            count += 1
        if text != was:
            file.write_bytes(text.encode("utf-8", "surrogateescape"))
    return count
