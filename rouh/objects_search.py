"""The search over all five, and how words are looked for and shown.

- a search result's shape per type (`_SEARCH_ROW`) and its order (`ranked`);
- the words asked of the names and short texts (`_every`), and of the full-text index (`asked_as`,
  `near_matches`), with the few words shown round a match (`snippet_of`);
- `Searching`, one part of `objects.ObjectStore`: its other methods are that class's. The question itself is
  `rouh/finding.py`.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from functools import reduce
from operator import and_, or_

from django.db.models import Q

from .models.objects import WORD_BREAKS
from .objects_rows import _TABLE, _limit, _rows
from .objects_types import _kind


def _at(*values) -> float | None:
    """When something was last worked on: the first of these that is set.

    Every one of the five has a different column for it - a chat was last
    spoken in, a run was last heard from, an artifact was made - and a search
    result has one date on every row, so this is where the five become one.
    """
    for value in values:
        if value is not None:
            return float(value)
    return None


#: What a search result needs off a row, per type. The name, the date the row
#: is sorted and drawn by, the pin, and whichever of `folder` and `path` says
#: where the thing is. `find` fills the rest in.
_SEARCH_ROW: dict[str, Callable] = {
    "project": lambda r: {"title": r["title"], "number": r["number"],
                          "state": r["status"], "folder": r["folder"] or "",
                          "pinned": bool(r["pinned"]),
                          "at": _at(r["updated_at"], r["created_at"])},
    "task": lambda r: {"title": r["title"], "number": r["number"],
                       "state": r["state"], "folder": r["folder"] or "",
                       "archived": r.get("archived_at") is not None,
                       "pinned": bool(r["pinned"]),
                       "at": _at(r["updated_at"], r["created_at"])},
    "chat": lambda r: {"title": r["title"] or "", "state": r["state"],
                       "pinned": bool(r["pinned"]),
                       "at": _at(r["last_spoke"], r["created_at"])},
    "run": lambda r: {"title": r["title"], "state": r["state"],
                      "archived": bool(r["archived"]),
                      "pinned": bool(r["pinned"]),
                      "at": _at(r["updated_at"], r["ended_at"], r["started_at"])},
    "artifact": lambda r: {"title": r["title"], "kind": r["kind"],
                           "path": r["path"] or "", "pinned": bool(r["pinned"]),
                           "at": _at(r["created_at"])},
}


#: Artifacts the search box never lists. A `diff` is the "What it changed" every
#: run keeps (`owning.record_diff`): the same title on every one of them, a body
#: that is a list of file paths, and nothing it can be drawn as. So a search for
#: "what", for a file's name or for a task's number turned up a page of rows
#: that all said "What it changed" and opened to nothing. Petar, 30 September
#: 2026 (fr_7d5e5a358d70): "They are useless if I click on them, there is no
#: content. If there is nothing valuable, they should be removed". The run they
#: belong to is a result in its own right, and its screen is where what it
#: changed is read.
UNSEARCHED: tuple[str, ...] = ("diff",)


def _every(words: Sequence[str], *columns: str) -> Q:
    """Every word somewhere in one of these columns, whatever its case.

    The search box's question, asked of the names and the short texts. It was
    SQLite's LIKE until 23 September 2026, which ignored case for the English
    alphabet only; PostgreSQL's ignores it for every alphabet, so a Cyrillic
    title is found whichever way it was typed, which is the one way the answer
    is wider than it was. The words are matched as they are, never as a
    pattern: `%` and `_` in a word are the characters themselves.
    """
    per = [reduce(and_, [Q(**{f"{column}__icontains": word}) for word in words])
           for column in columns]
    return reduce(or_, per)


#: One word of a search, as the content index cuts words: a run of letters and
#: digits. Python's `[^\W_]` is the same class as the index's `[:alnum:]`.
_WORD = re.compile(r"[^\W_]+")


def indexable(words: Sequence[str]) -> bool:
    """Whether the full-text index can be asked for these words.

    Every one of them needs a letter or a digit in it: a word that is nothing
    but punctuation is not a word the index holds, and is looked for by
    reading the text instead.
    """
    return bool(words) and all(_WORD.search(w) for w in words)


#: How many words a snippet of a file holds, and what goes either side of one
#: that stops short of the start or the end of the file. Twelve and the spaced
#: ellipsis are what SQLite's `snippet()` was asked for until 23 September 2026.
SNIPPET_WORDS = 12
SNIPPET_ELLIPSIS = " \u2026 "

#: How much text either side of the first match is fetched to cut a snippet
#: from: enough for twelve words of any length anybody writes, and never the
#: whole of a file that may be a megabyte long.
_NEAR_BEFORE = 400
_NEAR_LENGTH = 1000


class Searching:
    """Every object that holds the words, and any object as a search hit."""

    def find(self, words: Sequence[str], *, limit: int = 200,
             dropped: Callable[[], bool] | None = None) -> list[dict]:
        """Every object whose name or whose own words hold all of these words.

        The one question behind the search box. It is one method rather than five
        because the answer is one list: a person looking for "laptop" wants the
        chat, the task and the run called that, ranked together, and five
        callers each asking their own table would have to be merged by whoever
        called them anyway.

        What "its own words" means is different for each of the five, and each
        of them is the text that already exists rather than a copy made for
        searching:

        * a **chat** is what was said in it, in `message`;
        * a **project** and a **task** are the files in their folders, through
          the derived content index (`content_file` and the search vector the
          database keeps of it) - the same index `search_content` reads;
        * a **run** is its brief and the line it is showing;
        * an **artifact** is the body of its head version.

        Every row comes back in the same shape, with `matched` saying whether
        it was the name or the words, because the name is the better hit and
        the caller ranks on it. `body` is empty until `fill` is asked for the
        few rows that are actually going to be drawn. `dropped`, when given, is
        asked between one table and the next, and `finding.Dropped` raised once
        it says yes: a letter typed since has made this answer nobody's.
        """
        from . import finding

        words = [w for w in (words or []) if w]
        return finding.find(words, limit, dropped or finding._never) if words else []

    def fill(self, hits: Sequence[dict], words: Sequence[str], chars: int = 4000) -> None:
        """Put on these hits, the ones about to be drawn, the text each one's snippet is cut from."""
        from . import finding

        finding.fill(hits, [w for w in (words or []) if w], chars)

    def _describe_found(self, found: dict[tuple[str, str], dict],
                        limit: int) -> list[dict]:
        """Put the row on each hit: its name, its clock, its pin, where it is.

        One query per type rather than one per hit, for the reason `decorate`
        in `owning.py` gives: a list is not a place to ask the same table three
        hundred separate questions.
        """
        from . import finding

        want: dict[str, list[str]] = {}
        for kind, ident in found:
            want.setdefault(kind, []).append(ident)
        out: list[dict] = []
        for kind, idents in want.items():
            for row in (_TABLE[_kind(kind)].objects.filter(id__in=idents)
                        .order_by("id").values(*finding.COLUMNS[kind])):
                hit = dict(found[(kind, row["id"])])
                hit.update(_SEARCH_ROW[kind](row))
                out.append(hit)
        return ranked(out)[:limit]

    def task_names(self) -> list[tuple[str, int | None, str, str]]:
        """Every task, as (id, number, folder, title): what `searching` reads names from."""
        rows = _TABLE["task"].objects.values_list("id", "number", "folder", "title")
        return list(rows)  # bounded: four short columns of the tasks alone, 2 ms for 1,652 of them

    def rows_of(self, keys: Iterable[tuple[str, str]]) -> list[dict]:
        """These objects, each as a search hit that matched by its name.

        For what a search puts in front of the words it found, by what it is
        rather than by what it says (`searching.search` for a task's number).
        """
        return self._describe_found(
            {(kind, ident): {"type": kind, "id": ident, "matched": "title", "body": ""}
             for kind, ident in keys}, limit=None)


def ranked(hits: list[dict]) -> list[dict]:
    """Search hits in the order the search box shows them.

    A name that matched before words that matched, because the name is the
    better hit; among each, the one worked on most recently first. One order
    for every kind of hit, so that a file the person uploaded ranks against a
    chat exactly as a task does (`rouh/searching.py`).
    """
    return sorted(hits, key=lambda h: (0 if h.get("matched") == "title" else 1,
                                       -(h.get("at") or 0.0)))


def asked_as(words: Sequence[str]) -> tuple[str, list]:
    """These words as a full-text query, and its parameters: every word, cut the way the index is."""
    query = " && ".join(
        ["phraseto_tsquery('simple', regexp_replace(%s, %s, ' ', 'g'))"] * len(words))
    return query, [one for word in words for one in (word, WORD_BREAKS)]


def near_matches(words: Sequence[str], *, table: str, keys: Sequence[str],
                 columns: Sequence[str] = (), where: str = "", params: Sequence = (),
                 limit=None, one_each: str = "") -> list[dict]:
    """Rows whose words match, best first, with the stretch of each round the match.

    For a table with a `body` and the `search` vector the database keeps of
    it: `content_file`, and `uploaded_file` (`rouh/uploads.py`). Every word of
    the query has to be in the body, cut into words the way the vector is.
    `keys` and `columns` are carried through to each row; `where` narrows the
    rows asked, with `params` for it. `one_each` names a column to give one row for
    each value of, its best. Every name here is one of this code's own and never
    anything a person typed.

    The match and the rank are one query. The snippet is not `ts_headline`,
    which reads the whole of every file it is asked about and took two seconds
    over a common word on this workspace: the query finds where the first word
    is and fetches a thousand characters around it (`near`, starting at
    character `near_from` of a body `size` long), and `snippet_of` cuts the
    words out of those.

    Every word has to have a letter or a digit in it (`indexable`), which is
    the caller's to check: a query of nothing but punctuation is not something
    the index can be asked.
    """
    query, query_params = asked_as(words)
    # Where the first of the words is, as a word: not in the middle of a
    # longer one. Each word's first run of letters and digits is enough to
    # find the place, and has nothing in it a pattern would read as more.
    firsts = [_WORD.search(w).group(0) for w in words]
    at = ", ".join(
        ["NULLIF(regexp_instr(body, %s, 1, 1, 0, 'i', 1), 0)"] * len(firsts))
    at_params = [f"(?:^|[^[:alnum:]])({first})(?:[^[:alnum:]]|$)" for first in firsts]
    carried = ", ".join([*keys, *columns])
    order = ", ".join(keys)
    top = _limit(limit)
    return _rows(
        f"SELECT {carried}, rank, size, GREATEST(at - %s, 1) AS near_from,"
        " substr(body, GREATEST(at - %s, 1), %s) AS near"
        f" FROM (SELECT {carried}, body, rank, length(body) AS size,"
        f"             LEAST({at}) AS at"
        f"       FROM (SELECT {f'DISTINCT ON ({one_each}) ' if one_each else ''}{carried}, body,"
        "                     ts_rank(search, q) AS rank"
        f"             FROM {table}"
        f"            CROSS JOIN (SELECT {query} AS q) AS asked"
        "             WHERE search @@ q" + (f" AND ({where})" if where else "") +
        f"             ORDER BY {f'{one_each}, ' if one_each else ''}rank DESC, {order}"
        + (" LIMIT %s" if top is not None else "") +
        "            ) AS matched) AS placed"
        f" ORDER BY rank DESC, {order}",
        (_NEAR_BEFORE, _NEAR_BEFORE, _NEAR_LENGTH, *at_params, *query_params, *params,
         *([top] if top is not None else [])))


def snippet_of(row: dict, words: Sequence[str], marks: tuple[str, str] = ("", ""),
               near: str | None = None) -> str:
    """A few words round the match, out of one row `near_matches` gave back.

    `near` is that row's stretch of text again when the caller has tidied it
    first; it has to be the same length, so the ellipses still fall where the
    body was really cut.
    """
    wanted = {token.lower() for w in words for token in _WORD.findall(w)}
    text = (row["near"] or "") if near is None else near
    return _snippet(text, int(row["near_from"] or 1), int(row["size"] or 0), wanted, marks)


def _snippet(near: str, near_from: int, size: int, wanted: set[str],
             marks: tuple[str, str]) -> str:
    """A few words of a file around the first match, as FTS5's `snippet()` cut one.

    `near` is the stretch of the file the query fetched, starting at character
    `near_from` (counted from 1) of a file `size` characters long. The words
    are runs of letters and digits, the same words the index holds; the text
    between them is kept as it is. Twelve words, starting a little before the
    first one that matched, with `marks` round every word that matched and an
    ellipsis on whichever end stops short of the file's.
    """
    tokens = list(_WORD.finditer(near))
    if not tokens:
        return near[:200]
    first = next((i for i, token in enumerate(tokens)
                  if token.group(0).lower() in wanted), 0)
    start = max(0, first - 3)
    end = min(len(tokens), start + SNIPPET_WORDS)
    out: list[str] = []
    at = tokens[start].start()
    for token in tokens[start:end]:
        out.append(near[at:token.start()])
        word = token.group(0)
        if word.lower() in wanted:
            out.append(f"{marks[0]}{word}{marks[1]}")
        else:
            out.append(word)
        at = token.end()
    cut_before = start > 0 or near_from > 1
    cut_after = end < len(tokens) or near_from - 1 + len(near) < size
    return ((SNIPPET_ELLIPSIS if cut_before else "") + "".join(out)
            + (SNIPPET_ELLIPSIS if cut_after else ""))
