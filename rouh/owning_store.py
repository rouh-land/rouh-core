"""What every part of `rouh/owning.py` stands on: the one open store, the workspace, and the rows brought up to date.

`store` is the run register's own, or None when the object model is off. `_workspace` is the person's
workspace, or "" when there is none on this machine. `sync` takes what is on the disk into the rows.
"""
from __future__ import annotations

import logging
import os
from typing import Any

from . import conversations, objects, runs

log = logging.getLogger("rouh.owning")


def store() -> objects.ObjectStore | None:
    """The one open store, which is the run register's. None when it is off."""
    return runs.store()


# ---------------------------------------------------------------------------
# Bringing the rows up to date from their one writer
# ---------------------------------------------------------------------------


def sync(*, tasks: bool = True) -> None:
    """Make sure every numbered task has its row. Never raises.

    Called wherever the page is about to be told about the objects. It is only
    the tasks: a project and a chat have been rows of their own since step
    three, written by `conversations.py` and not mirrored from anywhere, and a
    sync that copied them from themselves would have nothing to say - except
    the one thing it did say, which was to give an untitled chat a title and
    stop the automatic naming ever reaching it.

    The tasks are read off the person's workspace, which is a walk of a
    directory, so `tasks` is False where only the chats are being sent.
    Everything the walk finds is an inbound change taken into the rows, and a
    row whose folder has gone has it written out again: the database is the
    truth and the folders are the derived half (`conversations.reconcile`).
    """
    if store() is None:
        return
    try:
        if tasks:
            conversations.reconcile()
    except Exception:
        log.exception("could not bring the task rows up to date")


def _epoch(value: Any) -> float | None:
    return runs._epoch(value)


def _workspace() -> str:
    """The person's workspace, if there is one on this machine to write into."""
    from .config import config

    root = config.assistant_repo or ""
    return root if root and os.path.isdir(root) else ""


#: How far the steps of a task are followed. A step may hold steps of its own -
#: a task nests in a task, which is what makes it a step - and in this
#: workspace they go two deep at the most. The stop is here so that a link put
#: in the wrong place can never turn this walk into a spin.
MAX_STEPS_DEEP = 6
