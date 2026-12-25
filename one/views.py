"""What anyone can look at, worked out from the list and never stored as the truth.

Step 07: "the list, and the documents" are true by themselves; everything else
is worked out from the list. Here that is: the runs and their states, the open
questions, the paired devices, and the work tree the orb draws.

:class:`Views` takes entries one at a time with :meth:`Views.apply`. Given the
same entries in the same order it always ends up the same, and the tests check
that applying the whole list at once and applying it in pieces across a saved
position agree. The saved position (:meth:`snapshot`, :meth:`restore`) exists
only so a restart does not have to read a year of list; delete it and the
program rebuilds everything from the list.

The work tree is built by Rouh's own ``rouh.tree.build_tree``, fed the
list's entries in the shape that function reads. One definition of the tree,
so the orb can draw the program's runs exactly as it draws Rouh's jobs.

:class:`Views` owns all of it and is the one name the rest of the program uses.
What it does is in three modules: :mod:`one.view_events` is what each kind of
entry does to a run, a question or a device, :mod:`one.view_tree` the work tree,
and :mod:`one.view_snapshot` the saved position.
"""
from __future__ import annotations

from typing import Any, Iterable

# The states and the judgements the rest of the program imports from here.
from .view_events import (API_ERROR, BY_ITSELF, ENDED, OPEN, OVER_COST, OVER_MEMORY,  # noqa: F401
                          REAPED, SESSION_TITLE, STATES, STOPPING, EventHandlers, between_turns, still_waiting,
                          cut_off, delivered, ended_state, signalled, stopped, work_left)
from .view_snapshot import LOGIC, SavedPosition  # noqa: F401
from .view_tree import TREE_AFTER_END, TREE_KEEP, TREE_KINDS, WorkTree  # noqa: F401


class Views(EventHandlers, WorkTree, SavedPosition):
    def __init__(self) -> None:
        #: The number of the last entry applied.
        self.n = 0
        self.runs: dict[str, dict[str, Any]] = {}
        self.questions: dict[str, dict[str, Any]] = {}
        self.devices: dict[str, dict[str, Any]] = {}
        self._tree: dict[str, list[dict[str, Any]]] = {}

    # -- applying ------------------------------------------------------------

    def apply_all(self, entries: Iterable[dict[str, Any]]) -> "Views":
        for entry in entries:
            self.apply(entry)
        return self

    def apply(self, entry: dict[str, Any]) -> None:
        n = int(entry.get("n") or 0)
        if n and n <= self.n:
            return  # already in: a saved position and the list overlap by design
        if n:
            self.n = n
        kind = str(entry.get("kind") or "")
        body = entry.get("body") or {}
        handler = getattr(self, "_on_" + kind.replace(".", "_").replace("-", "_"), None)
        if handler is not None:
            handler(entry, body)
            run = self.runs.get(entry.get("run") or "")
            if run and run.get("succeeded_at") and (
                    run["state"] not in ("idle", "done") or run.get("api_error")):
                # A turn that ended well is only the run's last word while
                # nothing has happened since: working again, asking, saving
                # another turn or ending any other way, and it is not. Nor is
                # a turn an API error cut off, whatever said it ended well.
                run["succeeded_at"] = None
        if kind in TREE_KINDS and entry.get("run") in self.runs:
            self._keep_for_tree(entry)

    # -- lists to show ---------------------------------------------------------

    def run_list(self, *, limit: int = 200, open_only: bool = False) -> list[dict[str, Any]]:
        """Every run, the one that started most recently first.

        Ordered by when a run was asked for and by nothing else, so a list
        someone is reading never rearranges itself because a run spoke, changed
        state or ended. The id breaks a tie between two runs asked for in the
        same millisecond, so that pair keeps one order for ever too.
        """
        runs = [r for r in self.runs.values() if not open_only or r["state"] in OPEN]
        runs.sort(key=lambda r: (r["requested_at"], r["id"]), reverse=True)
        return [dict(r) for r in runs[:limit]]

    def open_runs(self) -> list[dict[str, Any]]:
        return [r for r in self.runs.values() if r["state"] in OPEN]

    # -- questions and devices -------------------------------------------------

    def open_questions(self) -> list[dict[str, Any]]:
        return sorted((q for q in self.questions.values() if q["open"]),
                      key=lambda q: q["asked_at"])

    def device_for_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        for dev in self.devices.values():
            if dev["token_hash"] == token_hash and not dev["revoked_at"]:
                return dev
        return None
