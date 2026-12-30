"""The derived content index: the words of the files in a project's or a task's folder, and searching them.

A copy of what is on disk and never the truth (`rouh/objects.py`, "The files own the words, and this holds a
copy").

`Content` is one part of `objects.ObjectStore`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import logging
import time
from functools import reduce
from operator import and_

from django.db import DatabaseError, connection, transaction
from django.db.models import Count, Q
from django.db.models.functions import Substr

from .models import objects as tables
from .objects_rows import _CONTENT_COLUMNS, _cut
from .objects_search import indexable, near_matches, snippet_of

log = logging.getLogger("rouh.objects")


class Content:
    """What is indexed for each object, written and read back."""

    def put_content(self, object_id: str, files: list[dict]) -> int:
        """Replace everything indexed for one object, in one transaction.

        Each file is a dict of `path`, `sha256`, `bytes`, `modified` and
        `body`. Replacing rather than merging is what makes this derived: a
        file that was deleted on disk leaves no row behind, because the rows
        for that object are all written afresh from what is there now.

        The search vector is the database's, worked out from the body as each
        row goes in (`rouh/models/objects.py`), so there is no second table to
        keep in step. Two things PostgreSQL will not take are put right here
        rather than let one file stop a whole object being indexed:

        - **A NUL character.** PostgreSQL refuses one anywhere in text, and a
          file that is half binary has them; each becomes a space in the words,
          which are only ever a copy of the file for searching, so the words
          either side of it stay two words.
        - **A vector too big to keep.** PostgreSQL caps one at a megabyte, and
          a file of nothing but distinct tokens could pass it. That file keeps
          its row, its hash and as much of its text as fits.
        """
        now = time.time()
        rows = [(object_id, file["path"], file["sha256"], file["bytes"], file["modified"],
                 str(file["body"] or "").replace("\x00", " "), now) for file in files]
        insert = ("INSERT INTO content_file (object_id, path, sha256, bytes, modified,"
                  " body, indexed_at) VALUES (%s, %s, %s, %s, %s, %s, %s)")
        with self._writing():
            tables.ContentFile.objects.filter(object_id=object_id).delete()
            try:
                # Raw rather than the ORM, so the vector the database has just
                # made is not handed back to Python row by row for nothing.
                with transaction.atomic(), connection.cursor() as cur:
                    cur.executemany(insert, rows)
            except DatabaseError:
                for row in rows:
                    self._put_one_content_file(insert, row)
        return len(files)

    @staticmethod
    def _put_one_content_file(insert: str, row: tuple) -> None:
        """One file of the content index, as much of it as PostgreSQL will index.

        Only reached when a batch was refused. The whole body first; then the
        first tenth of it, and the first hundredth; then no words at all, so
        the file is still there with its hash, which is what `drifted` reads.
        A row that is refused for any other reason is refused, as it would
        have been before.
        """
        body = row[5]
        for keep in (len(body), len(body) // 10, len(body) // 100, 0):
            try:
                with transaction.atomic(), connection.cursor() as cur:
                    cur.execute(insert, (*row[:5], body[:keep], row[6]))
            except DatabaseError:
                if keep == 0:
                    raise
                continue
            if keep < len(body):
                log.warning("%s is indexed with only the first %d of its %d characters:"
                            " PostgreSQL would not make a search vector of more",
                            row[1], keep, len(body))
            return

    def content_of(self, object_id: str, path: str | None = None) -> list[dict]:
        """What is indexed for one object, by path, or one file of it."""
        rows = tables.ContentFile.objects.filter(object_id=object_id)
        if path is not None:
            rows = rows.filter(path=path)
        return list(rows.order_by("path").values(*_CONTENT_COLUMNS))

    def content_paths_named(self, name: str, limit: int = 500) -> list[str]:
        """Paths in the content index whose file is called `name`, at most `limit`."""
        return list(tables.ContentFile.objects.filter(path__endswith="/" + name)
                    .values_list("path", flat=True)[:limit])

    def content_counts(self) -> tuple[int, int]:
        """How many files are indexed, and how many objects they belong to."""
        got = tables.ContentFile.objects.aggregate(
            files=Count("*"), objects=Count("object_id", distinct=True))
        return int(got["files"]), int(got["objects"])

    def search_content(self, query: str, *, limit: int = 40,
                       marks: tuple[str, str] = ("[", "]")) -> list[dict]:
        """Files whose words match, best match first.

        PostgreSQL's full-text search over the vector the database keeps of
        every body. Every word of the query has to be in the file, and a word
        with punctuation inside it - `rouh.example.com`, `app.js` - is those
        words one after the other, which is how SQLite's FTS5 read one until
        23 September 2026 and how the vector is cut (`rouh/models/objects.py`).
        Ranked by `ts_rank`, which is not FTS5's bm25, so two files that both
        match may come back in a different order than they did.

        A query that has no letters or digits in it at all is not something
        the index can be asked, and a query the database refuses for any other
        reason is no reason to answer nothing, so both are answered by reading
        every file for the words instead - the question FTS5's own fallback
        asked: each word somewhere in the file, whatever its case.

        `hit` is a few words of the file around the first match, with `marks`
        either side of each word that matched and an ellipsis on whichever end
        was cut, the way FTS5's `snippet()` made one. The square brackets are
        for a person reading the answer in a terminal (`objecttree search`);
        the search box asks for none, because the page marks the words itself
        and would otherwise draw both.
        """
        words = [w for w in (query or "").split() if w]
        if not words:
            return []
        if self.searchable and indexable(words):
            try:
                with transaction.atomic():
                    return self._search_index(words, limit, marks)
            except DatabaseError:
                log.debug("the full-text index would not take %r; scanning instead", query)
        rows = tables.ContentFile.objects.filter(
            reduce(and_, [Q(body__icontains=w) for w in words]))
        rows = rows.order_by("object_id", "path").annotate(hit=Substr("body", 1, 200))
        return list(_cut(rows.values("object_id", "path", "hit"), limit))

    def _search_index(self, words: list[str], limit, marks: tuple[str, str]) -> list[dict]:
        """The indexed half of `search_content`."""
        rows = near_matches(words, table="content_file", keys=("object_id", "path"),
                            limit=limit)
        return [{"object_id": row["object_id"], "path": row["path"],
                 "hit": snippet_of(row, words, marks)}
                for row in rows]
