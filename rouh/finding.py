"""The search box's one question, asked of the database so that it is answered while a person types.

`‹owner›`, 28 December 2026: "You know what is very slow and needs significant improvement? Search!
... Can you make it blazing fast, immediate?" On his own data one letter was a search of half a
second to three seconds and about a hundred queries, and every letter typed waited for the ones
before it, so a word took up to seventeen seconds to find anything. What was slow, and what is done
instead, is all here and in `rouh/searching.py`:

* **every body was read to look for a word in it.** The messages, the runs' briefs and the cards'
  bodies each have a trigram index now (`rouh/models/objects.py`, `Upper(...)` under
  `gin_trgm_ops`), so a word of three letters or more is looked up rather than read for;
* **every row that matched was read whole**, to rank it by its date and then throw most of it
  away. `find` reads the few columns a row is ranked and drawn by, and the database does the
  ranking and the cutting;
* **the words round the match were cut for every file that matched**, up to a thousand, when
  thirty rows are drawn. `fill` reads the words of the rows that are drawn and of no other, one
  query for each kind of row.

`ObjectStore.find` and `ObjectStore.fill` in `rouh/objects.py` are the way in; what a hit looks like
is said there.
"""
from __future__ import annotations

import contextlib
import logging
from collections.abc import Callable, Sequence
from functools import reduce
from operator import and_

from django.db import DatabaseError, connection, transaction
from django.db.models import Case, F, IntegerField, Q, Value, When
from django.db.models.expressions import RawSQL
from django.db.models.functions import Coalesce, Length, Substr

from . import objects
from .models import objects as tables

log = logging.getLogger("rouh.finding")


class Dropped(Exception):
    """Nobody wants this answer any more: another letter was typed while it was being found."""


def _never() -> bool:
    return False


def _alone():
    """Round a query that may be refused: a savepoint inside a transaction, so that the refusal
    does not take the transaction with it, and nothing outside one, which is two fewer trips to
    the database for a question asked with every letter."""
    return transaction.atomic() if connection.in_atomic_block else contextlib.nullcontext()


#: The columns a search row is ranked and drawn by, per kind (`objects._SEARCH_ROW`).
COLUMNS: dict[str, tuple[str, ...]] = {
    "project": ("id", "title", "number", "status", "folder", "pinned", "updated_at", "created_at"),
    "task": ("id", "title", "number", "state", "folder", "archived_at", "pinned", "updated_at",
             "created_at"),
    "chat": ("id", "title", "state", "pinned", "last_spoke", "created_at"),
    "run": ("id", "title", "state", "archived", "pinned", "updated_at", "ended_at", "started_at"),
    "artifact": ("id", "title", "kind", "path", "pinned", "created_at"),
}

#: When each kind was last worked on, in the order `objects._SEARCH_ROW` asks its columns.
_AT = {
    "project": Coalesce("updated_at", "created_at"),
    "task": Coalesce("updated_at", "created_at"),
    "chat": Coalesce("last_spoke", "created_at"),
    "run": Coalesce("updated_at", "ended_at", "started_at"),
    "artifact": F("created_at"),
}

_TABLE = {"project": tables.Project, "task": tables.Task, "chat": tables.Chat,
          "run": tables.Run, "artifact": tables.Artifact}


def _files_with(words: Sequence[str]) -> Q:
    """The projects and tasks with a file that says every one of these words, through the full-text
    index. A word that is nothing but punctuation is not in it, and is read for: among the files the
    other words are in, or among them all when there is no other."""
    asked = [w for w in words if objects.indexable([w])]
    marks = [w for w in words if w not in asked]
    if not asked:
        return Q(id__in=tables.ContentFile.objects.filter(objects._every(marks, "body"))
                 .values("object_id"))
    query, params = objects.asked_as(asked)
    also = "".join(" AND strpos(lower(body), lower(%s)) > 0" for _ in marks)
    return Q(id__in=RawSQL(f"SELECT object_id FROM content_file WHERE search @@ ({query}){also}",
                           [*params, *marks]))


def _named(kind: str, words: Sequence[str]) -> Q:
    # `slug` is in with the title for a project and a task because the folder's name is what a
    # person half-remembers.
    return objects._every(words, *(("title", "slug") if kind in ("project", "task") else ("title",)))


def _says(kind: str, words: Sequence[str]) -> Q:
    """Its own words: what was said in a chat, a run's brief or the line it is showing, a card's
    head version, the files of a project or a task."""
    if kind == "chat":
        return Q(id__in=tables.ChatMessage.objects.filter(objects._every(words, "body"))
                 .values("chat_id"))
    if kind == "run":
        # The brief through its index and the line by reading it, which is short: asked as one
        # condition the database would read every brief as well.
        return (Q(id__in=tables.Run.objects.filter(objects._every(words, "brief")).values("id"))
                | objects._every(words, "detail"))
    if kind == "artifact":
        # Its head version and never an older one: an older body is not what opening it would show.
        return Q(id__in=tables.ArtifactVersion.objects.filter(objects._every(words, "body"))
                 .filter(version=F("artifact__head_version")).values("artifact_id"))
    return _files_with(words)


def find(words: Sequence[str], limit: int, dropped: Callable[[], bool] = _never) -> list[dict]:
    """Every object whose name or whose own words hold all of these words, best first, `limit` at
    most: a name before words, and among each the one worked on most recently (`objects.ranked`)."""
    out: list[dict] = []
    for kind in ("chat", "task", "project", "artifact", "run"):
        if dropped():
            raise Dropped
        rows = _TABLE[kind].objects.all()
        if kind == "artifact":
            rows = rows.exclude(kind__in=objects.UNSEARCHED)
        for says in ((lambda: _says(kind, words)), None):
            # An index that would not take the words is no reason to find nothing: the names are
            # still asked for.
            named = _named(kind, words)
            asked = named if says is None else named | says()
            found = (rows.filter(asked)
                     .annotate(by_name=Case(When(named, then=Value(0)), default=Value(1),
                                            output_field=IntegerField()), worked=_AT[kind])
                     .order_by("by_name", F("worked").desc(nulls_last=True), "id")
                     .values(*COLUMNS[kind], "by_name")[:limit])
            try:
                with _alone():
                    found = list(found)
            except DatabaseError:
                if says is None:
                    raise
                log.warning("the words inside each %s could not be searched", kind, exc_info=True)
                continue
            break
        for row in found:
            out.append({"type": kind, "id": row["id"], "body": "",
                        "matched": "body" if row["by_name"] else "title",
                        **objects._SEARCH_ROW[kind](row)})
    return objects.ranked(out)[:limit]


def fill(hits: Sequence[dict], words: Sequence[str], chars: int) -> None:
    """Put on each of these hits the text its snippet is cut from, one or two queries for each
    kind: round the match for one its words found, and the start of what it says for one its name
    did. A hit that already has its text, and one that is a file, is left alone."""
    want: dict[tuple[str, bool], dict[str, dict]] = {}
    for hit in hits:
        if hit.get("body") or hit.get("doc") or hit.get("type") not in _TABLE:
            continue
        group = "files" if hit["type"] in ("project", "task") else hit["type"]
        want.setdefault((group, hit.get("matched") == "body"), {})[hit["id"]] = hit
    for (group, by_words), mine in want.items():
        try:
            said = _READ[group](list(mine), list(words) if by_words else [], chars)
        except DatabaseError:
            log.warning("the words of the %s found could not be read", group, exc_info=True)
            continue
        for ident, body in said.items():
            mine[ident]["body"] = body or ""


def _of_chats(ids: list[str], words: list[str], chars: int) -> dict[str, str]:
    """The newest turn that matches, because a conversation is read from where it got to; or the
    first thing said in it."""
    rows = tables.ChatMessage.objects.filter(chat_id__in=ids)
    rows = (rows.filter(objects._every(words, "body")).order_by("chat_id", "-seq") if words
            else rows.exclude(body="").order_by("chat_id", "seq"))
    return dict(rows.distinct("chat_id").values_list("chat_id", Substr("body", 1, chars)))


def _of_runs(ids: list[str], words: list[str], chars: int) -> dict[str, str]:
    return {ident: f"{brief} {detail}" if words else brief for ident, brief, detail in
            tables.Run.objects.filter(id__in=ids)
            .values_list("id", Substr("brief", 1, chars), Substr("detail", 1, chars))}


def _of_artifacts(ids: list[str], words: list[str], chars: int) -> dict[str, str]:
    return dict(tables.ArtifactVersion.objects  # bounded: one version of each card drawn
                .filter(artifact_id__in=ids, version=F("artifact__head_version"))
                .values_list("artifact_id", Substr("body", 1, chars)))


def _of_files(ids: list[str], words: list[str], chars: int) -> dict[str, str]:
    """A few words round the match, out of the best file of each; or what the object says about
    itself, in preference to what it built: a task's AGENTS.md or its step.md is a sentence about
    the work, and the index.html beside it starts with the page's own menu."""
    if words and objects.indexable(words):
        with _alone():
            rows = objects.near_matches(words, table="content_file", keys=("object_id", "path"),
                                        where="object_id = ANY(%s)", params=[ids],
                                        one_each="object_id")
        return {row["object_id"]: objects.snippet_of(row, words) for row in rows}
    rows = tables.ContentFile.objects.filter(object_id__in=ids)
    if words:
        rows = rows.filter(reduce(and_, [Q(body__icontains=w) for w in words]))
    return dict(rows.annotate(note=Case(When(path__iendswith=".md", then=Value(1)),
                                        default=Value(0), output_field=IntegerField()),
                              path_length=Length("path"))
                .order_by("object_id", "-note", "path_length", "path").distinct("object_id")
                .values_list("object_id", Substr("body", 1, chars)))


_READ = {"chat": _of_chats, "run": _of_runs, "artifact": _of_artifacts, "files": _of_files}
