"""Content: what was the task browser, and how an item opens (‹owner›'s plan of 2 January 2027).

‹owner›: "We need content management. Pages, folders, files, docs. Ironically, we have all of that and we can
structure it just like Notion. It is simply called tasks and this is confusing." So: **Content, project, item,
subitem**. An item opens on its main page, with its other pages, files, links, chats and subitems around it;
there is one kind of page, and its words are typed over where they stand.

**One switch, `content_items`**, the Creator Rouh's alone (`switches.CREATOR_OWN`) until he says it may go to
every Rouh. With it off nothing here does anything, and every word and every page is what it was.

- the words: `rouh/wording.py`

Named for the screen only: the tables, `rouh-task`, the folders and the addresses keep the word task.
"""
from __future__ import annotations

import logging
import sys
import threading
import time

from . import dbwork

log = logging.getLogger("rouh.content")

SWITCH = "content_items"
#: How long the answer is kept, as a switch's own is (`switches.FRESH`).
FRESH = 5.0

_POOL = dbwork.Executor(max_workers=1, thread_name_prefix="rouh-content")
_lock = threading.Lock()
_held: tuple[float, bool] | None = None
_asking = False


def _read() -> bool:
    from . import creator_marks, switches
    from .modeldefaults import org_now

    org = org_now()
    if not creator_marks.here(org):
        return False
    switches.register(SWITCH, switches.CREATOR_OWN[SWITCH], org_id=org)
    return switches.on(SWITCH, org)


def _ask() -> bool:
    global _held, _asking
    try:
        got = _read()
    except Exception:  # noqa: BLE001 - a word is never worth a broken page: as it was last known, else as before
        log.exception("whether Content is on could not be read")
        got = _held[1] if _held else False
    with _lock:
        _held, _asking = (time.monotonic(), got), False
    return got


def on() -> bool:
    """Whether this Rouh has Content. Asked many times a page and from inside the event loop, so it is read on a
    thread of its own, and while a known answer is being read again the known one is given. Never raises."""
    global _asking
    if "django" not in sys.modules:
        return False  # a check of Rouh's own that needs nothing but Python, such as the mail replay
    with _lock:
        held, asking = _held, _asking
        if held is not None and (asking or time.monotonic() - held[0] < FRESH):
            return held[1]
        _asking = True
    asked = _POOL.submit(_ask)
    if held is not None:
        return held[1]
    try:
        return asked.result(timeout=10)
    except Exception:  # noqa: BLE001
        with _lock:
            _asking = False
        return False


def forget() -> None:
    """Read it again next time: its switch was turned."""
    global _held
    with _lock:
        _held = None
