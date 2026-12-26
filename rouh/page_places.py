"""What a place inside a page is called: the `#` part of an address, as the words over that place.

Petar, 26 December 2026, of a link to one item of a long page: "it is amazing that it can dig
further inside. deep links. perfect. but if it is a deep link of a task, can it also has its icon
and name?" A bare address of a task in a message is drawn as the task's number, icon and name
(`searching.links`), and when its `#` part names a place this finds what the page calls it:
`#item-23-v5` is "LinkedIn post".

A page is read once for all its places, away from the drawing of any chat, and what was found is
kept until the file changes: a page can be megabytes, and a chat never waits for one. What a place
is called is only ever words the page itself puts over it (`_named`); a place it gives no name is "",
and the link then says the task and nothing more, never the code after the `#`.
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import threading
from collections import OrderedDict
from pathlib import Path
from urllib.parse import unquote

from . import pages

log = logging.getLogger("rouh.page_places")

#: The largest page read for its places, and how many pages' places are kept.
MOST_BYTES = 24_000_000
MOST_PAGES = 48
#: The longest a place's name is said.
LONGEST = 70

_VOID = frozenset("area base br col embed hr img input link meta source track wbr".split())
_HEADINGS = frozenset(("h1", "h2", "h3", "h4", "h5", "h6"))
#: What a heading belongs to: the nearest of these around it, or anything with an id of its own.
_SECTIONS = frozenset("section article aside nav main dialog details figure table fieldset".split())
#: The words an element of this kind is called by, in an element of its own.
_CAPTIONS = {"details": "summary", "figure": "figcaption", "table": "caption", "fieldset": "legend"}
#: What closes by itself when another of its kind opens.
_CLOSES = {"li": ("li",), "dt": ("dt", "dd"), "dd": ("dt", "dd"), "tr": ("tr", "td", "th"),
           "td": ("td", "th"), "th": ("td", "th"), "option": ("option",), "p": ("p",)}

# One tag, a comment, or the whole of a script, a style or a drawing, whose insides are not the page's.
_TAG = re.compile(r"<!--.*?-->|<(script|style|svg|textarea)\b[^>]*>.*?</\1\s*>|"
                  r"<(/?)([a-zA-Z][a-zA-Z0-9-]*)((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>", re.DOTALL | re.IGNORECASE)
_ATTR = re.compile(r"(?<![\w-])(id|data-title|aria-label|aria-labelledby|role)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", re.IGNORECASE)
_UNSAID = re.compile(r"<!--.*?-->|<(script|style|svg|button)\b[^>]*>.*?</\1\s*>|"
                     r"<(\w+)\b[^>]*\baria-hidden=[\"']true[\"'][^>]*>[^<]*</\2\s*>", re.DOTALL | re.IGNORECASE)
_NUMBER_FIRST = re.compile(r"^\s*<(\w+)\b[^>]*>\s*[\d.]+\s*</\1\s*>(?=\s*\S)")
_BUILT = re.compile(r"<script\b[^>]*\bid=[\"']explainerPages[\"'][^>]*>(.*?)</script\s*>", re.DOTALL | re.IGNORECASE)


class _Node:
    __slots__ = ("tag", "id", "title", "label", "by", "panel", "heading", "lead", "parent")

    def __init__(self, tag: str, attrs: dict, parent):
        self.tag, self.parent = tag, parent
        self.id = attrs.get("id", "")
        self.title = _words(attrs.get("data-title", ""))
        self.label = _words(attrs.get("aria-label", ""))
        self.by = attrs.get("aria-labelledby", "").split()
        self.panel = attrs.get("role", "").lower() == "tabpanel"
        self.heading = ""
        #: The heading's own tag, while another like it would show it names a part and not the whole.
        self.lead = ""


def _words(markup: str) -> str:
    """A piece of a page as the words it says, on one line. A number standing alone in front, as an
    item's in a list, and anything there to be pressed are not its name."""
    said = _NUMBER_FIRST.sub("", _UNSAID.sub(" ", markup))
    said = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", said)).split())
    if len(said) > LONGEST:
        said = said[:LONGEST].rsplit(" ", 1)[0].rstrip(" ,.;:-") + "…"
    return said


def places_of(text: str) -> dict[str, str]:
    """Every id in a page with a name, and that name."""
    stack: list[_Node] = []
    nodes: list[_Node] = []
    said: dict[str, str] = {}   # an id's own words, for what names it as its label
    labels: set[str] = set(" ".join(a or b for a, b in re.findall(
        r"aria-labelledby\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", text, re.IGNORECASE)).split())
    for m in _TAG.finditer(text):
        tag = (m.group(3) or "").lower()
        if not tag:
            continue
        if m.group(2):
            for i in range(len(stack) - 1, -1, -1):
                if stack[i].tag == tag:
                    del stack[i:]
                    break
            continue
        while stack and stack[-1].tag in _CLOSES.get(tag, ()):
            stack.pop()
        attrs = {a.lower(): html.unescape(b or c) for a, b, c in _ATTR.findall(m.group(4) or "")}
        node = _Node(tag, attrs, stack[-1] if stack else None)
        caption = node.parent is not None and _CAPTIONS.get(node.parent.tag) == tag
        if tag in _HEADINGS or caption or node.id in labels:
            end = re.compile(rf"</{tag}\s*>", re.IGNORECASE).search(text, m.end(), m.end() + 6000)
            words = _words(text[m.end():end.start()]) if end else ""
            if node.id:
                said.setdefault(node.id, words)
            if tag in _HEADINGS or caption:
                if tag in _HEADINGS:
                    node.heading = words
                over, direct = node.parent, True
                while over is not None and not (over.id or over.tag in _SECTIONS):
                    direct = direct and over.tag in ("header", "hgroup")
                    over = over.parent
                if over is not None and not over.heading and over.lead != "many":
                    over.heading, over.lead = words, "" if direct else tag
                elif over is not None and over.lead == tag:
                    # One of several alike further down, as a list's groups have: none names the list.
                    over.heading, over.lead = "", "many"
        if node.id:
            nodes.append(node)
        if tag not in _VOID and not (m.group(4) or "").rstrip().endswith("/"):
            stack.append(node)
    out: dict[str, str] = {}
    for node in nodes:
        name = _named(node, said)
        if name:
            out.setdefault(node.id, name)
    return out


def _named(node: _Node, said: dict[str, str]) -> str:
    """What one place is called: its own title or heading, or that of the nearest thing around it that
    has one. A tab's panel is a view of what is around it ("Version 5 of item 23"), so that names it
    before a heading inside the panel does."""
    at = node
    while at is not None and at.tag not in ("body", "html"):
        name = at.title or " ".join(w for w in (said.get(i, "") for i in at.by) if w)
        if not name and not at.panel:
            name = at.heading or at.label
        if name:
            return name
        at = at.parent
    return node.heading or node.label


class _Page:
    __slots__ = ("stamp", "places", "pages", "ids", "here")

    def __init__(self, stamp, text: str):
        self.stamp = stamp
        self.places = places_of(text)
        self.pages: dict[str, str] = {}
        self.ids: dict[str, str] = {}
        self.here = ""
        # An explainer built as one file per page says in each file what its pages are called and which
        # file holds each place (`explainerPages`, bb-visual-explainer).
        built = _BUILT.search(text)
        try:
            got = json.loads(built.group(1)) if built else {}
            self.pages = {str(p.get("id") or ""): " ".join(str(p.get("title") or "").split())
                          for p in got.get("pages") or [] if isinstance(p, dict)}
            self.ids = {str(k): str(v) for k, v in (got.get("ids") or {}).items()}
            self.here = str(got.get("here") or "")
        except (ValueError, AttributeError, TypeError):
            pass


_KEPT: OrderedDict[str, _Page] = OrderedDict()
_LOCK = threading.Lock()


def _stamp(path: Path):
    st = os.stat(path)
    return st.st_mtime_ns, st.st_size, st.st_ino


def _page(path: Path, read: bool) -> _Page | None:
    """One page's places: kept, or read now when it may be. None when it is neither."""
    stamp, key = _stamp(path), str(path)
    with _LOCK:
        kept = _KEPT.get(key)
        if kept is not None and kept.stamp == stamp:
            _KEPT.move_to_end(key)
            return kept
    if not read or stamp[1] > MOST_BYTES:
        return None
    page = _Page(stamp, path.read_text("utf-8", "replace"))
    with _LOCK:
        _KEPT[key] = page
        while len(_KEPT) > MOST_PAGES:
            _KEPT.popitem(last=False)
    return page


def title_at(root, rel: str, fragment: str, read: bool = True) -> str | None:
    """What the page at `rel` in the workspace calls the place `#fragment`, "" when it gives it no name.

    None only with `read` off, when the page would have to be read to say: the asker then says what it
    knows and asks again with `read` on, away from what is being drawn.
    """
    want = unquote(str(fragment or "")).lstrip("#").strip()
    if not want or len(want) > 200:
        return ""
    try:
        path = pages.check(root, rel)
        if path.suffix.lower() not in (".html", ".htm"):
            return ""
        page = _page(path, read)
        if page is None:
            return "" if read else None
        if want in page.places:
            return page.places[want]
        # A place that went to another file of the same explainer when it was split into pages.
        other = page.ids.get(want, "")
        if other and "/" not in other and other != path.name:
            beside = pages.check(root, f"{rel.rsplit('/', 1)[0]}/{other}")
            there = _page(beside, read)
            if there is None:
                return "" if read else None
            if want in there.places:
                return there.places[want]
        return page.pages.get(want, "")
    except (pages.Refused, OSError):
        return ""
    except Exception:  # noqa: BLE001 - a place's name is never worth a link
        log.exception("could not read what %s calls #%s", rel, want)
        return ""
