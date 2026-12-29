"""The facts Rouh was told to remember, each in a project or in the general memory, and as the prompt has them.

`Facts` is one part of `memory.Memory`: its lock is that class's.
"""
from __future__ import annotations

import time

from django.db import transaction
from django.db.models import Subquery

from . import turnmarks
from .models.memory import Fact

MAX_FACTS = 120
MAX_FACT_CHARS = 400


class Facts:
    """The `facts` table."""

    # --- facts --------------------------------------------------------------
    #
    # A fact belongs to a project or to the general memory, and the `facts`
    # table says which (`project_id`, "" for the general one). Petar asked for
    # exactly that on 24 September 2026, after Rouh said "Kept" and the note
    # was not in the project he opened: "that should be either different than
    # projects memory or the setup should be such that a column in the
    # database says for which project that is."
    #
    # Nothing here knows what a project is called or which one a conversation
    # is in: that is `rouh/keeping.py`, which is the one place those two
    # questions are answered and the one caller that passes a project in here.

    #: The marks the model starts its replies with, saying whether the person
    #: had finished asking (`rouh/turnmarks.py`). Never kept.
    TURN_MARKS = turnmarks.MARKS

    def remember(self, key: str, value: str, project_id: str = "") -> str:
        """Keep one fact, in a project or in the general memory.

        The same label in two projects is two facts, which is why the label is
        no longer this table's primary key: it is unique inside a project and
        nowhere else, so keeping "deposit" under Kvadrat cannot rewrite
        "deposit" under Vitosha.
        """
        for mark in self.TURN_MARKS:
            key, value = key.replace(mark, ""), value.replace(mark, "")
        key = key.strip().lower()[:80]
        value = value.strip()[:MAX_FACT_CHARS]
        project_id = (project_id or "").strip()
        if not key or not value:
            return "Nothing to remember - the key or the value was empty."
        now = time.time()
        with self._lock, transaction.atomic():
            # A fact said again keeps when it was first said and moves its
            # value and its time on: INSERT ... ON CONFLICT DO UPDATE.
            Fact.objects.bulk_create(
                [Fact(key=key, project_id=project_id, value=value,
                      created_at=now, updated_at=now)],
                update_conflicts=True, unique_fields=["project_id", "key"],
                update_fields=["value", "updated_at"])
            # Keep the prompt bounded: drop the least recently updated beyond
            # the cap. The cap is over every fact there is, a project's
            # included, because the prompt holds every fact there is.
            keep = Fact.objects.order_by("-updated_at").values("id")[:MAX_FACTS]
            Fact.objects.exclude(id__in=Subquery(keep)).delete()
        return f"Remembered {key}."

    def forget(self, key: str, project_id: str = "") -> str:
        """Forget one fact of one project. "" is the general memory."""
        with self._lock:
            gone, _ = Fact.objects.filter(key=key.strip().lower(),
                                          project_id=(project_id or "").strip()).delete()
        return "Forgotten." if gone else "There was nothing stored under that."

    def facts(self, project_id: str | None = None) -> list[tuple[str, str]]:
        """Key and value, newest change first. None is every fact there is.

        `project_id` of "" is the general memory alone, which is what it meant
        before there were projects.
        """
        rows = Fact.objects.all()
        if project_id is not None:
            rows = rows.filter(project_id=project_id.strip())
        with self._lock:
            found = list(rows.order_by("-updated_at").values_list("key", "value"))
        return [(k, v) for k, v in found]

    # The Rules page, under the person's name (`rouh/web/rules.py`), reads
    # and changes the same rows the three tools above do, so what the page
    # says and what Rouh answers to "what do you remember" are never two lists.
    # It works on a row's id rather than on its label, because a label is only
    # unique inside one project now and the page shows every project at once.

    def fact_rows(self, project_id: str | None = None) -> list[dict]:
        """Every fact, with its id, its project, and its two times.

        Newest first by when it was first remembered rather than by when it was
        last changed, which is what the model is given: an edit made on the
        page moves the time it was changed on, and a row that jumped to the top
        of the list the moment it was saved would leave the person looking at
        a different memory from the one they had just corrected.
        """
        rows = Fact.objects.all()
        if project_id is not None:
            rows = rows.filter(project_id=project_id.strip())
        with self._lock:
            return list(rows.order_by("-created_at", "key")
                        .values("id", "key", "project_id", "value",
                                "created_at", "updated_at"))

    def unfile_facts(self, project_id: str, label: str = "") -> int:
        """Give a project's notes back to the general memory. How many moved.

        What a deleted project leaves behind. Nothing Rouh was told is thrown
        away because a project went: the note is still there, and the Memory
        page has it under the general memory the next time it is read.

        A label already taken in the general memory keeps its project's note
        beside that one rather than over it, by putting the project's name
        after it: "deposit" coming out of Acme becomes "deposit (Acme)". The
        name is passed in because by now there is no project row to read it
        from, and a number is used when nobody said what it was called.
        """
        project_id = (project_id or "").strip()
        if not project_id:
            return 0
        with self._lock, transaction.atomic():
            # bounded: never more than `MAX_FACTS` facts are kept
            taken = set(Fact.objects.filter(project_id="").values_list("key", flat=True))
            moved = 0
            # bounded: never more than `MAX_FACTS` facts are kept
            for row in Fact.objects.filter(project_id=project_id).order_by("id"):
                key, at = row.key, 1
                while key in taken:
                    key = f"{row.key} ({label})" if label and at == 1 else f"{row.key} ({at})"
                    at += 1
                taken.add(key)
                Fact.objects.filter(id=row.id).update(key=key[:80], project_id="")
                moved += 1
        return moved

    def facts_block(self, titles=None) -> str:
        """Every fact, for the system prompt, with each project's own together.

        `titles` maps a project's id to its name (`keeping.project_names`).
        The general memory comes first and is named as what it is, and each
        project's notes follow under that project's name, so the model can
        always say where something it repeats was kept. A fact whose project is
        gone reads as a general one.
        """
        titles = dict(titles or {})
        general: list[str] = []
        grouped: dict[str, list[str]] = {}
        for row in self.fact_rows():
            line = f"- {row['key']}: {row['value']}"
            name = titles.get(row["project_id"] or "", "")
            if not row["project_id"] or not name:
                general.append(line)
            else:
                grouped.setdefault(name, []).append(line)
        if not general and not grouped:
            return ""
        if not grouped:
            # Nothing is filed under a project, so there is nothing to tell
            # apart and no heading worth the words.
            return "\n\nWhat you have been told to remember:\n" + "\n".join(general)
        out = ["\n\nWhat you have been told to remember, and where each of it is kept.",
               "In the general memory, which is what belongs to no one project:",
               "\n".join(general) if general else "- nothing"]
        for name in sorted(grouped):
            out.append(f"In the project {name}:")
            out.append("\n".join(grouped[name]))
        return "\n".join(out)
