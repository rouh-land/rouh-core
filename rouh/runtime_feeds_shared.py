"""What more than one of the feeds, or more than one tab, asks for.

- a list built once for every tab that asks while it is being built (`_built_once`);
- what a run did to the files, written down when it ends, for a background job and for a run of the one
  program alike (`remember_what_it_changed`).

`rouh/runtime_feeds.py` gives the names here to `runtime`, and what this needs of the process is imported
from `runtime` inside the function that uses it, as it says.
"""
from __future__ import annotations

import asyncio
import logging

from . import owning, runs

log = logging.getLogger("rouh")


#: The lists after a handshake being built now, by what they are, for `_built_once`.
_BUILDING: dict[tuple, asyncio.Future] = {}


async def _built_once(key: tuple, make):
    """`await make()`, shared by every tab that asks for the same list while it is being built.

    Only while it is being built: a list asked for after it came back is built again, so no tab
    is handed one older than what it would have read itself. Each tab makes its own message
    of what comes back (`after_ready`'s `said`) and changes nothing inside it."""
    fut = _BUILDING.get(key)
    if fut is None:
        fut = asyncio.ensure_future(make())
        _BUILDING[key] = fut

        def gone(done, key=key):
            if _BUILDING.get(key) is done:
                _BUILDING.pop(key, None)

        fut.add_done_callback(gone)
    return await asyncio.shield(fut)


async def remember_what_it_changed(run_id: str) -> None:
    """A run's diff, written down as the artifact it is.

    What a run did to the files is the first thing anybody wants of a finished
    run, and until step five it was a question asked of git every time somebody
    wondered. It is an artifact: kind `diff`, owned by the run and made by the
    run. Owned is the word that matters - it travels with the run, so attaching
    a run to a task puts its diff under that task without anything being
    copied, and detaching takes it back.

    Asked of whichever half actually ran it, once, when it ends. Never a
    reason a job fails: a diff that cannot be read is a diff that is not
    written down.
    """
    from .runtime import crew, one

    try:
        if runs.is_one_run(run_id):
            got = await one.ask("run", run=run_id, entries=0)
            row = (got or {}).get("run") or {}
            changes = {"files": row.get("files") or [], "in_main": row.get("landed")}
        elif crew is not None:
            changes = await crew.changes(run_id)
        else:
            return
        await asyncio.to_thread(owning.record_diff, run_id, changes)
    except Exception:
        log.debug("could not write down what run %s changed", run_id, exc_info=True)
