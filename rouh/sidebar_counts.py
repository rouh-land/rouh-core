"""The sidebar's numbers, from one cheap reading, and the whole lists no screen reads behind it.

Petar, 29 November 2026: "I didn't load the reminders ... do a blanket search for other things
that load unexpectedly without me going to those pages. You have to get to the root of the
cause."

The root of it was one habit, repeated by section after section: to draw one small number on
the sidebar, a section read its whole list - every goal with its plan, every reminder, every
decision, every action, every quest - when the page opened, again on every reconnect, and again
whenever anything changed anywhere. Nothing said which of these readings the person was
waiting for, so all of them queued in the same server as the one they were, and the
slow-screen notice blamed whichever came back last, on a screen that showed none of it.

So there is one way to get a sidebar number, and one list of the readings that are a whole
page's data:

- `COUNTS`: every row's number, each worked out cheaply from its rows (a count, never a page
  drawn). `GET /api/counts` answers all of them at once (`read`); the page reads it once when
  its socket comes up, and the server's own messages ('clock', 'decisions', 'thoughts') keep
  the numbers after that. A new row with a number adds its count here, never a reading of its
  list.
- `WHOLE_LISTS`: every address that answers a page's whole data, with the one file of the page
  that may read it (and the offline copy, which keeps them on purpose, with its own budget).
  The build check `background` (`rouh/buildchecks.py`) refuses a change that reads one from
  anywhere else, or that adds work to the start of the page (`rouhLater`) outside `STARTUP`.
- `noticed`: a whole list asked for with `X-Rouh-Later: now`, which says "for something not on
  the screen", is the habit coming back by some other door, and is logged as a fault, once an
  hour for each address, where Rouh's own errors are read.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable

log = logging.getLogger("rouh.sidebar_counts")


def _clock(who) -> dict:
    """The Clockwork and Goals rows: the next reminder, and how many goals (`timekeeper`)."""
    from . import runtime

    keeper = runtime.timekeeper
    if keeper is None:
        return {}
    return keeper.summary(who)


def _quests(who) -> dict:
    """The Quests row: how many are being worked on now, from their rows alone."""
    from . import quests

    now = time.time()
    rows = quests.all_of(who)
    return {"quests": {"count": len(rows),
                       "on": sum(1 for r in rows if quests.state_of(r, now) == "on")}}


def _rmail(who) -> dict:
    """The Rmail row: what is new, what came back, and who waits to be let in, for the owner."""
    from . import rmail

    return rmail.sidebar(who)


#: Every sidebar row's number, by what it is called in the answer. Each is cheap: its rows
#: counted, no page drawn. One that fails leaves its row as it was, and the others still come.
COUNTS: dict[str, Callable] = {
    "clock": _clock,
    "quests": _quests,
    "rmail": _rmail,
}


def read(who) -> dict:
    """Every sidebar number at once, for `GET /api/counts`."""
    out: dict = {}
    for name, count in COUNTS.items():
        try:
            out.update(count(who) or {})
        except Exception:  # noqa: BLE001 - one row's number is not worth the others
            log.exception("the sidebar's %s count could not be worked out", name)
    return out


#: The addresses that answer a page's whole data, and the files that may read them: the page's
#: own module, which reads it only while it is open, and the offline copy (`static/app/offline.js`),
#: which keeps them for when there is no connection. Measured on the first Rouh on
#: 29 November 2026, when each was read on every connect for a number, or never:
#: /api/goals 340 ms and 145 queries, /api/decisions 360 ms and 246, /api/actions,
#: /api/quests 30 ms and 25, /api/reminders 10 ms but queued behind the rest.
WHOLE_LISTS: dict[str, tuple[str, ...]] = {
    "/api/reminders": ("app/runs.js",),
    "/api/goals": ("app/runs.js",),
    "/api/decisions": ("decisionspage.js",),
    "/api/actions": ("actionspage.js",),
    "/api/quests": ("questspage.js",),
    "/api/thoughts": ("thoughtspage.js",),
    "/api/incubator": ("incubatorpage.js",),
    "/api/settings/genes": ("genespage.js",),
    "/api/watch": ("watchlistpage.js",),
    "/api/notifications": ("noticespage.js",),
    "/api/rmail": ("rmailpage.js",),
    # The Chats screen, the home: read while it is on the screen (Petar, 17 December 2026).
    "/api/chathome": ("app/chathome.js",),
}

#: The files that may read every whole list, on purpose.
EVERY_LIST = ("app/offline.js",)

#: The files that may add work to the start of the page (`rouhLater`, index.html), and why. The
#: start is when the person waits for the conversation they opened, and nothing else.
STARTUP: dict[str, str] = {
    "app/socket.js": "the sidebar's numbers, from GET /api/counts, once the conversation is drawn",
    "app/offline.js": "the offline copy, once the conversation is drawn, at most every 15 minutes",
}

_said: dict[str, float] = {}
_said_lock = threading.Lock()

#: How often one address is said as a fault.
SAY_EVERY = 3600.0


def whole_list(path: str) -> str:
    """The whole list this address is, or "" when it is not one (a single item is not)."""
    path = str(path or "").split("?")[0].rstrip("/")
    return path if path in WHOLE_LISTS else ""


def noticed(path: str, later: str) -> bool:
    """A whole list read for something not on the screen is logged as a fault, once an hour for
    each address. True when it was one. Never raises."""
    try:
        found = whole_list(path)
        if not found or later != "now":
            return False
        now = time.monotonic()
        with _said_lock:
            if now - _said.get(found, -SAY_EVERY) < SAY_EVERY:
                return True
            _said[found] = now
        log.error("fault: GET %s, a page's whole list, was read for something not on the screen "
                  "(X-Rouh-Later: now). A sidebar number comes from GET /api/counts "
                  "(rouh/sidebar_counts.py, COUNTS), and a page's list is read only while the "
                  "page is open", found)
        return True
    except Exception:  # noqa: BLE001 - a watch is never worth a request
        return False


__all__ = ["COUNTS", "EVERY_LIST", "STARTUP", "WHOLE_LISTS", "noticed", "read", "whole_list"]
