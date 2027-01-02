"""``python manage.py content_status``: take "not started" off what nobody ever gave a status.

‹owner›, 2 January 2027: "Status is optional." Until Content (`rouh/content.py`) everything was made "not
started", a note and a page of research too, so they all read as unfinished work. This finds the ones that
have said that since they were made, with no status ever given, and that are no step of a goal or a quest:

    python manage.py content_status            # how many, and changes nothing
    python manage.py content_status --apply    # they have no status now
    python manage.py content_status --undo     # every one of those not changed since is "not started" again

Each change is a line in the history of its item, made by `BY`, which is what --undo reads.
"""
from __future__ import annotations

from django.core.management.base import BaseCommand

#: Who the change is by, in the history.
BY = "Content: never given a status"


def never_given(store) -> list:
    """The rows that were made "not started" and have been nothing else, no step of a goal or a quest."""
    from rouh import taskmeta
    from rouh.models import objects as tables

    touched = set(tables.TaskChange.objects.filter(field="status").exclude(by=BY).values_list("task_id", flat=True))
    rows = {r.id: r for r in store.list_tasks(limit=1_000_000)}
    planned = {ident for ident, meta in taskmeta.every().items()
               if meta.get("goal_step") or meta.get("goal") or meta.get("quest")
               or {"goal", "quest"} & {str(t).lower() for t in meta.get("tags") or []}}
    under = {r.folder for r in rows.values() if r.id in planned and r.folder}
    return [r for r in rows.values() if r.status == "not-started" and r.id not in touched and r.id not in planned
            and not any((r.folder or "").startswith(f + "/") for f in under)]


class Command(BaseCommand):
    help = "Take \"not started\" off what nobody ever gave a status (rouh/content.py)."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--undo", action="store_true")

    def handle(self, *args, apply=False, undo=False, **options):
        from rouh import content, objects
        from rouh.models import objects as tables

        store = objects.shared_store(even_when_off=True)
        if undo:
            mine = set(tables.TaskChange.objects.filter(field="status", by=BY, new="none").values_list("task_id", flat=True))
            later = set(tables.TaskChange.objects.filter(field="status", task_id__in=mine).exclude(by=BY)
                        .values_list("task_id", flat=True))
            back = 0
            for ident in mine - later:
                row = store.get_task(ident)
                if row is not None and row.status == "none":
                    store.update_task(ident, by=BY, status="not-started")
                    back += 1
            self.stdout.write(f"{back} say not started again; {len(mine & later)} were given a status since and keep it.")
            return
        rows = never_given(store)
        if not apply:
            self.stdout.write(f"{len(rows)} were never given a status. --apply takes \"not started\" off them.")
            return
        if not content.on():
            self.stdout.write("Content is off here, so nothing was changed.")
            return
        for row in rows:
            store.update_task(row.id, by=BY, status="none")
        self.stdout.write(f"{len(rows)} have no status now.")
