"""When the person last opened a page, and a page's words as lines: what is left of the gene Since you
last read it, for the genes that read with it.

The gene kept every visit to a page and put What changed on the canvas bar when the page's words had
changed since the last one. Petar rejected it on 22 December 2026 and it was taken out: its button,
its route, its switch and its keeping of visits. The visits it kept stay in `page_reads`
(`models.PageRead`), which nothing reads or writes now.

- `opens` and `last_read` read the person's opens of a page from the event log
  (`rouh/others_changed.py`, `rouh/task_docs.py`).
- `text_of` is a page's words, one block a line (`rouh/first_settled.py`).
"""
from __future__ import annotations

import html as html_module
import re
import time
from html.parser import HTMLParser

#: Opens closer together than this are one visit: the visit the reader is on now is not "last".
VISIT_GAP = 30 * 60
#: How far back an earlier read is looked for in the event log (`opens`).
LOOK_BACK_DAYS = 120


def _names_for(doc: str) -> list[str]:
    """The object ids an open of this page is logged under (`events.place_of`)."""
    doc = doc.strip("/")
    names = [doc]
    if doc.endswith("/index.html"):
        names.append(doc[: -len("/index.html")])
    return names


def opens(who, doc: str, *, now: float | None = None) -> list[float]:
    """When the reader opened this page, newest first, over the last `LOOK_BACK_DAYS`."""
    from django.db import connection

    now = now or time.time()
    with connection.cursor() as cur:
        cur.execute(
            "SELECT extract(epoch FROM occurred_at) FROM analytics.event "
            "WHERE org_id = %s AND user_id = %s AND name = 'ui.open' "
            "AND object_id = ANY(%s) AND occurred_at > to_timestamp(%s) "
            "ORDER BY occurred_at DESC LIMIT 500",
            [str(who.org_id), str(who.user_id), _names_for(doc),
             now - LOOK_BACK_DAYS * 86400])
        return [float(row[0]) for row in cur.fetchall()]


def last_read(times: list[float], now: float) -> float | None:
    """The last open before the visit going on now, from `opens`, or None.

    The visit now is every open that follows the one before it within `VISIT_GAP`, going back
    from `now`; the open before that visit is the last read.
    """
    edge = now
    for at in times:
        if edge - at <= VISIT_GAP:
            edge = at
            continue
        return at
    return None


class _Text(HTMLParser):
    """A page's words, one block (heading, paragraph, item, cell) a line."""

    BLOCKS = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "tr", "div",
              "section", "article", "blockquote", "pre", "dt", "dd", "figcaption", "br",
              "summary", "caption"}
    SKIP = {"script", "style", "noscript", "template", "svg", "head"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self._now: list[str] = []
        self._skip = 0

    def _flush(self):
        said = " ".join("".join(self._now).split())
        if said:
            self.lines.append(said)
        self._now = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCKS:
            self._flush()

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag in self.BLOCKS:
            self._flush()

    def handle_data(self, data):
        if not self._skip:
            self._now.append(data)


def text_of(markup: str) -> list[str]:
    """The page's words as lines, for comparing two versions of it."""
    if not re.search(r"<[a-zA-Z!/]", markup or ""):
        return [" ".join(line.split()) for line in (markup or "").splitlines() if line.strip()]
    parser = _Text()
    try:
        parser.feed(markup or "")
        parser.close()
    except Exception:  # noqa: BLE001 - a page that does not parse is compared as it reads
        return [html_module.unescape(markup or "")]
    parser._flush()
    return parser.lines


__all__ = ["last_read", "opens", "text_of"]
