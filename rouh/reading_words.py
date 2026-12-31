"""Words and their size: what every part of what a chat reads (`rouh/reading.py`) is measured and cut with.

How much is read at most, how many tokens some words are and what that is called (`tokens`, `size_word`),
the words of a page without its markup (`html_text`), and a long text as its headings and first lines
(`outline`).
"""
from __future__ import annotations

import html
import re

#: What the included items may take of a turn, in tokens, before the largest are read as outlines.
BUDGET = 60_000
#: Short, long and very long: under 2,000 tokens, under 20,000, and the rest.
SHORT, LONG = 2_000, 20_000
#: The most of one outline, in characters, and of one file read at all (a file larger is an outline at once).
OUTLINE_CHARS = 2_400
READ_MOST = 4_000_000
#: The most files of a kind read from one folder, and the most rows of one chat history.
MOST_FILES = 60
HISTORY_ROWS = 200


# --- what is in a task --------------------------------------------------------------------------


def tokens(text: str) -> int:
    """How many tokens these words are when they are sent (`tokencount.text`, fitted on the model's own
    count; until 17 November 2026 a quarter of the characters, which was a third out)."""
    from . import tokencount

    return tokencount.text(text or "")


def size_word(n: int) -> str:
    return "short" if n < SHORT else "long" if n < LONG else "very long"


#: The words of a page, found by searches that run in C (`html_text`). Python's own HTML parser calls back into
#: Python for every tag: 5.9 s of the panel for a task of 580 pages (25 MB) whenever they had not been sized
#: since the server started, and several times that behind a busy chat turn (3 December 2026). These give the
#: very same words, line for line, on every page of that task and 400 more.
_ATTRS = r"""(?:[^>"']|"[^"]*"|'[^']*')*"""
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
#: What is never words: scripts, styles, templates, drawings. One left open runs to the end of the page.
_HIDDEN = re.compile(r"<(script|style|template|svg|noscript)\b" + _ATTRS + r"(?<!/)>.*?(?:</\1\s*>|\Z)",
                     re.S | re.I)
_HEADING = re.compile(r"<h([1-4])\b" + _ATTRS + r">", re.I)
#: The tags that start a line of their own, opening or closing.
_BLOCKS = ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "br", "td", "th",
           "header", "footer", "nav", "main", "aside", "blockquote", "pre", "dt", "dd", "figcaption")
_BLOCK = re.compile(r"</?(?:" + "|".join(_BLOCKS) + r")\b" + _ATTRS + r">", re.I)
_TAG = re.compile(r"</?[A-Za-z]" + _ATTRS + r">|<![^>]*>|<\?[^>]*>")


def _heading(m: re.Match) -> str:
    return "\n" + "#" * int(m.group(1)) + " "


def html_text(source: str) -> str:
    """The words of a page: no script, no style, a line for each block, "#" before each heading."""
    text = _COMMENT.sub("", source)
    text = _HIDDEN.sub("", text)
    text = _HEADING.sub(_heading, text)
    text = _BLOCK.sub("\n", text)
    text = html.unescape(_TAG.sub("", text))
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def outline(text: str) -> str:
    """The headings and the first line under each, to `OUTLINE_CHARS`."""
    out: list[str] = []
    take_next = True
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            out.append(line)
            take_next = True
        elif take_next:
            out.append(line[:240])
            take_next = False
        if sum(len(x) + 1 for x in out) > OUTLINE_CHARS:
            break
    got = "\n".join(out)[:OUTLINE_CHARS]
    return got or (text or "")[:OUTLINE_CHARS]

def _plural(n: int, one: str, many: str = "") -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _short(text: str, most: int = 70) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "\u2026"
