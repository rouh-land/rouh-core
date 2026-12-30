"""What the crew writes down: a job's row, its event log, and its place in the run register.

`RowWriter` is one of the parts `CrewManager` (`rouh/crew.py`) is made of. Every write of a ``crewmates`` row goes
through `_insert` and `_update`, which put the job into the register (`rouh/runs.py`) as well and tell whoever draws
the work tree. Reading the rows back is in `rouh/crew.py`. `_scrub` keeps credentials out of anything stored.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Mapping

from . import clock
from .crew_model import Crewmate

LOG = logging.getLogger("rouh.crew")

# The three tables are `rouh.models.Crewmate`, `CrewEvent` and `CrewTreeEvent`
# (`rouh/models/crew.py`). `crew_tree_events` is every telemetry hook, raw,
# exactly as Claude Code sent it: the source of truth, with the work tree
# derived from it on every read and never accumulated in memory. That is what
# makes a close that never arrived a bug someone can fix and replay, rather than
# a structure on screen that nothing will ever correct. Its `at` is unix
# seconds as a float because tool calls last milliseconds and the crewmates
# table's ISO strings only go to the second.


_SENSITIVE = re.compile(r"(token|secret|password|api[_-]?key|authorization)", re.I)


def _scrub(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Keep obvious credentials out of the event log."""
    out: dict[str, Any] = {}
    for key, value in payload.items():
        if _SENSITIVE.search(str(key)):
            out[key] = "[redacted]"
        elif isinstance(value, str) and len(value) > 4000:
            out[key] = value[:4000] + f"... [{len(value) - 4000} more chars]"
        elif isinstance(value, Mapping):
            out[key] = _scrub(value)
        else:
            out[key] = value
    return out


class RowWriter:
    """Every write of the crew's own tables."""

    def set_meta(self, id: str, **values: Any) -> None:
        """Record something about a job after the fact, such as the page it made."""
        mate = self.get(id)
        if mate is None:
            return
        meta = dict(mate.meta or {}, **values)
        # Recording something about a job is not news of the job itself. The
        # orb reads updated_at as when a job last moved, so a page landing after
        # the job finished must not bring it back on the orb or lengthen its
        # "Took" (found by the session working on the orb, 12 September 2026).
        self._update(mate, meta=json.dumps(meta), updated_at=mate.updated_at)
        mate.meta = meta

    def _insert(self, mate: Crewmate) -> None:
        from .models import Crewmate as Row

        row = mate.as_dict()
        row["is_worktree"] = bool(mate.is_worktree)
        row["archived"] = bool(mate.archived)
        row["meta"] = json.dumps(mate.meta)
        with self._db_lock:
            Row.objects.create(**row)
        self._register(mate)
        self._tree_changed()

    def _update(self, mate: Crewmate, **fields: Any) -> None:
        from .models import Crewmate as Row

        if not fields:
            return
        fields.setdefault("updated_at", clock.utc_iso(timespec="seconds"))
        with self._db_lock:
            Row.objects.filter(id=mate.id).update(**fields)
        for key, value in fields.items():
            if key == "meta" and isinstance(value, str):
                # Written as JSON and read as a dict everywhere else, including
                # by the register right below.
                value = json.loads(value or "{}")
            if hasattr(mate, key):
                setattr(mate, key, value)
        self._register(mate)
        self._tree_changed()

    def register_all(self) -> int:
        """Put every worker on record into the run register. Returns how many.

        Run once at start-up. The register is what the task list, `check_tasks`
        and the orb are answered from now, and it is written when a `crewmates`
        row changes - so without this, the first Rouh to come up with the
        object model on would show an empty list until every job happened to
        change. A job that has been sitting finished for a week never changes
        again, and it would have vanished for good.
        """
        try:
            from . import runs

            mates = self._select_all()
            for mate in mates:
                runs.crew_run(mate)
            return len(mates)
        except Exception:
            LOG.exception("could not put the workers on record into the run register")
            return 0

    def _register(self, mate: Crewmate) -> None:
        """Write this worker into the run register, which is one kind of thing now.

        Both writes of a `crewmates` row come through here, so the register
        cannot fall behind this table: a background worker, a run of the one
        program and a sub-agent inside either are all one row in `run`, and
        that row is what the task list, `check_tasks`, the orb and
        `what_is_running` are answered from (`rouh/runs.py`). With the object
        model turned off this does nothing at all, and nothing else answers
        instead: the second way went in step five.

        Imported here rather than at the top: `runs.py` reads the
        configuration and opens a database, and this module is imported by
        things that want neither.
        """
        try:
            from . import runs

            runs.crew_run(mate)
        except Exception:  # the register must never be the reason a job fails
            LOG.exception("could not write crewmate %s to the run register", mate.id)

    def _log_event(self, crew_id: str, kind: str, status: str | None,
                   payload: Mapping[str, Any]) -> None:
        from .models import CrewEvent

        with self._db_lock:
            CrewEvent.objects.create(crew_id=crew_id, kind=kind, at=clock.utc_iso(timespec="seconds"), status=status,
                                     payload=json.dumps(_scrub(payload)))

    def _delete_rows(self, crew_id: str) -> None:
        """Every row this crew keeps about one job, gone in one transaction."""
        from django.db import transaction

        from .models import Crewmate as Row
        from .models import CrewEvent, CrewTreeEvent

        with self._db_lock, transaction.atomic():
            CrewTreeEvent.objects.filter(crew_id=crew_id).delete()
            CrewEvent.objects.filter(crew_id=crew_id).delete()
            Row.objects.filter(id=crew_id).delete()
