"""Where each element of a page is in its file, for a reader who points at one.

A page is marked as it is sent (`with_marks`), an element's own source is read
back out of the file (`element_at`), and `element_spans` and `enclosing` say
which element holds a stretch of the page.

`pages` imports this module at its top, so what another module reads of it is
reached as `pages.<name>`.
"""
from __future__ import annotations

import re

from .pages_inliner import _RAW_END, _TAG

# Petar, 24 September 2026: "for editing, pointing to a section might be a
# better approach. If I point to a headline or a div, it knows exactly which
# HTML element to edit. Who knows, maybe it would make sense that, whatever
# HTML we build, every element needs to have a unique ID."
#
# Not an id written into every page, which would be a rewrite of every page in
# the workspace and a rule every page built later would have to keep. The
# page is marked as it is sent instead: every element that can be pointed at
# carries where its start tag begins in the file (`MARK`), and the page on
# disk is never changed. A reader pointing at a heading hands back that
# number, and the heading's own source is read out of the file at it
# (`element_at`). Nothing about the page has to be unique, and a page built a
# year ago can be pointed at exactly as well as one built today.
#
# Only for a page served to somebody who may change it (`read(mark=True)`):
# nobody else has anything to point with.

#: The attribute each element is marked with.
MARK = "data-rouh-at"

#: What is never marked: nothing in the head is on the screen to point at.
_UNMARKED = frozenset({"html", "head", "meta", "link", "title", "style", "script", "base",
                       "noscript", "template"})

#: Elements with no end tag, whose source is the start tag alone.
_VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                   "meta", "param", "source", "track", "wbr"})

#: Elements HTML lets a page leave unclosed: one ends where the next of its
#: kind begins.
_OPTIONAL_END = frozenset({"li", "p", "dt", "dd", "tr", "td", "th", "option", "thead",
                           "tbody", "tfoot"})

#: The most of one element's source handed on. A `<main>` is the whole page;
#: past this the start of it and its end are what say where it is.
ELEMENT_MAX = 12_000

_TAG_OR_END = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|<(?P<end>/)?(?P<name>[A-Za-z][A-Za-z0-9:-]*)"
    r"(?P<attrs>(?:[^>\"']|\"[^\"]*\"|'[^']*')*)>",
    re.DOTALL)


def with_marks(text: str) -> str:
    """The page's markup with every element that can be pointed at marked
    with where it starts in ``text`` (`MARK`)."""
    out: list[str] = []
    pos = 0
    while True:
        found = _TAG.search(text, pos)
        if found is None:
            out.append(text[pos:])
            return "".join(out)
        name = found.group("name")
        if name is None:
            out.append(text[pos: found.end()])
            pos = found.end()
            continue
        low = name.lower()
        out.append(text[pos: found.start("attrs")])
        if low not in _UNMARKED:
            out.append(f' {MARK}="{found.start()}"')
        out.append(text[found.start("attrs"): found.end()])
        pos = found.end()
        if low in _RAW_END:
            close = _RAW_END[low].search(text, pos)
            stop = close.start() if close else len(text)
            out.append(text[pos:stop])
            pos = stop


def element_at(text: str, at: int, tag: str) -> tuple[str, int] | None:
    """The source of the element whose start tag begins at ``at``, and its line.

    None when what is at ``at`` is not a ``tag`` start tag, which is what a
    page changed since it was marked looks like. The end is found by counting
    the same name in and out, skipping comments and the insides of scripts and
    styles; an element whose end cannot be found is given as far as
    `ELEMENT_MAX` goes, which is still where it is.
    """
    tag = str(tag or "").lower()
    if not re.fullmatch(r"[a-z][a-z0-9:-]*", tag) or not 0 <= at < len(text):
        return None
    first = _TAG_OR_END.match(text, at)
    if first is None or first.group("end") or (first.group("name") or "").lower() != tag:
        return None
    line = text.count("\n", 0, at) + 1
    if tag in _VOID or first.group("attrs").rstrip().endswith("/"):
        return text[at: first.end()], line
    # What has been opened inside it and not yet closed. An end tag for
    # something that is not in here, and is not this element's own, belongs to
    # its parent: the element ended before it, which is how a `<li>` or a `<p>`
    # written without its end tag ends.
    opened: list[str] = []
    pos, limit = first.end(), min(len(text), at + 2_000_000)
    end = None
    while pos < limit:
        found = _TAG_OR_END.search(text, pos, limit)
        if found is None:
            break
        pos = found.end()
        name = (found.group("name") or "").lower()
        if not name:
            continue
        if not found.group("end"):
            if name in _RAW_END:
                close = _RAW_END[name].search(text, pos)
                pos = close.start() if close else limit
                continue
            if name == tag and not opened and tag in _OPTIONAL_END:
                end = found.start()                  # the next one of its kind
                break
            if name not in _VOID and not found.group("attrs").rstrip().endswith("/"):
                opened.append(name)
            continue
        if name in opened:
            while opened and opened.pop() != name:
                pass
            continue
        end = found.end() if name == tag else found.start()
        break
    whole = text[at: end if end is not None else min(len(text), at + ELEMENT_MAX)]
    if len(whole) > ELEMENT_MAX:
        half = ELEMENT_MAX // 2
        whole = whole[:half] + "\n[... the middle of this element is left out here ...]\n" \
            + whole[-half:]
    return whole, line


#: A start tag that ends an element a page may leave open: which ones it ends,
#: and what it does not look past for one. A new `<li>` ends the list item
#: before it, but not one in the list around this list.
_ENDS = {
    "li": ({"li"}, {"ul", "ol", "menu"}),
    "dt": ({"dt", "dd"}, {"dl"}),
    "dd": ({"dt", "dd"}, {"dl"}),
    "td": ({"td", "th"}, {"tr", "table"}),
    "th": ({"td", "th"}, {"tr", "table"}),
    "tr": ({"tr"}, {"table", "thead", "tbody", "tfoot"}),
    "thead": ({"thead", "tbody", "tfoot"}, {"table"}),
    "tbody": ({"thead", "tbody", "tfoot"}, {"table"}),
    "tfoot": ({"thead", "tbody", "tfoot"}, {"table"}),
    "option": ({"option"}, {"select", "datalist", "optgroup"}),
    "optgroup": ({"optgroup", "option"}, {"select"}),
}
#: And the blocks that end a paragraph left open, as a browser ends it.
_ENDS_A_P = frozenset({
    "address", "article", "aside", "blockquote", "details", "dialog", "div", "dl",
    "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5",
    "h6", "header", "hgroup", "hr", "main", "menu", "nav", "ol", "p", "pre", "section",
    "table", "ul"})
_P_SCOPE = frozenset({"applet", "caption", "html", "table", "td", "th", "marquee",
                      "object", "template", "button"})


def element_spans(text: str) -> list[tuple[int, int, str]]:
    """Every element in ``text``, as (where its start tag begins, where it
    ends, its name), in the order they start.

    The same reading of the markup as `element_at`, for the whole page at once:
    comments and the insides of scripts and styles skipped, an element HTML
    lets a page leave open ended where a browser ends it (`_ENDS`,
    `_ENDS_A_P`) or by its parent's end, and an end tag for nothing open
    ignored, as a browser ignores it.
    """
    spans: list[tuple[int, int, str]] = []
    opened: list[tuple[str, int]] = []

    def end_open(kinds, stop, at: int) -> None:
        for n in range(len(opened) - 1, -1, -1):
            name = opened[n][0]
            if name in kinds:
                while len(opened) > n:
                    was, start = opened.pop()
                    spans.append((start, at, was))
                return
            if name in stop:
                return

    pos = 0
    while True:
        found = _TAG_OR_END.search(text, pos)
        if found is None:
            break
        pos = found.end()
        name = (found.group("name") or "").lower()
        if not name:
            continue
        if not found.group("end"):
            if name in _ENDS:
                end_open(*_ENDS[name], found.start())
            if name in _ENDS_A_P:
                end_open({"p"}, _P_SCOPE, found.start())
            if name in _VOID or found.group("attrs").rstrip().endswith("/"):
                spans.append((found.start(), found.end(), name))
                continue
            if name in _RAW_END:
                close = _RAW_END[name].search(text, pos)
                if close is None:
                    end = len(text)
                else:
                    shut = text.find(">", close.start())
                    end = shut + 1 if shut >= 0 else len(text)
                spans.append((found.start(), end, name))
                pos = end
                continue
            opened.append((name, found.start()))
            continue
        if not any(was == name for was, _ in opened):
            continue
        while opened:
            was, start = opened.pop()
            if was == name:
                spans.append((start, found.end(), was))
                break
            spans.append((start, found.start(), was))
    for was, start in opened:
        spans.append((start, len(text), was))
    spans.sort()
    return spans


def enclosing(spans, lo: int, hi: int) -> tuple[int, int, str] | None:
    """The smallest element that holds everything from ``lo`` to ``hi``.

    An element holds a change when its start tag begins before the change
    does - so a change to an attribute is held by the element it is on - and
    it ends where the change ends or after.
    """
    best = None
    for start, end, name in spans:
        if start >= lo:
            break
        if end >= hi and (best is None or end - start < best[1] - best[0]):
            best = (start, end, name)
    return best
