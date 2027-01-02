"""The views' saved position: written now and then, read back when the program starts.

It exists only so a restart does not have to read a year of list. What is in it
belongs to :class:`one.views.Views`, whose own dictionaries are handed out by
:meth:`SavedPosition.snapshot` and taken in by :meth:`SavedPosition.restore`.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .view_events import OPEN

if TYPE_CHECKING:
    from .views import Views

#: Which way of working the views out a saved position was made with. Raise it
#: whenever what an entry does to the views changes: a saved position from
#: another way is thrown away, and everything is worked out again from the
#: list. Found on 14 September, when a fix to how a question clears did not
#: reach a run whose state had been saved before the fix.
#: 6: a run that ended is called done or failed by :func:`ended_state`, so the
#: runs already saved as failed on a 143 are worked out again and come back done.
#: 7: a run that ended with work never committed, or with commits that never
#: reached main, is called unfinished rather than done (:func:`work_left`).
#: 8: a delivered run stopped by any stopping signal is done, not only one
#: stopped by SIGTERM, so the runs a reboot hung up and left saved as failed
#: on a 129 are worked out again and come back done (:func:`stopped`).
#: 9: a run carries when its process was last started (``launched_at``), when
#: its last turn ended well (``succeeded_at``) and whether the program may still
#: archive it (``archive_settled``), for the garbage collection in scheduler.py.
#: 10: a run started again because its process went down with the program
#: (``with_program``, a deploy restarting the worker container) counts in
#: ``carried``, not in the ``restarts`` a crash gets.
#: 11: a turn an API error cut off (``agent.api-error``) is never a success,
#: and a run that ends with one standing is failed, with the error on it.
#: 12: a run somebody stopped before its turn was over is stopped, not done
#: (:func:`stopped_short`), so the ones already saved as done say so too.
LOGIC = 12


class SavedPosition:
    """The part of :class:`one.views.Views` that is saved and read back."""

    def snapshot(self) -> dict[str, Any]:
        live = {rid: list(ev) for rid, ev in self._tree.items()
                if self.runs.get(rid, {}).get("state") in OPEN}
        return {"format": 1, "logic": LOGIC, "n": self.n, "runs": self.runs,
                "questions": self.questions, "devices": self.devices, "tree": live}

    @classmethod
    def restore(cls, data: dict[str, Any]) -> "Views":
        """Views from a saved position, or empty ones to be worked out from the whole list."""
        views = cls()
        if data.get("format") != 1 or data.get("logic") != LOGIC:
            return views
        views.n = int(data.get("n") or 0)
        views.runs = data.get("runs") or {}
        views.questions = data.get("questions") or {}
        views.devices = data.get("devices") or {}
        views._tree = data.get("tree") or {}
        return views
