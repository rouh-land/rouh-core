"""How long a build usually takes, said as it starts (task 232, problem S6).

A change to Rouh's own code (an `improve_myself` run, a gene build, a fix, the nightly run) took
17 to 52 minutes over the 30 days before 12 December 2026, the middle 29.6, and nothing said so:
a tester called the wait "dead air for a demo". Petar, 16 December 2026: "Okay, saying expected
time might be nice. Do it, let's see how it feels."

So a build says, as it starts, how long the builds before it took: in the sentence Rouh says when
it starts one (`starting.start`'s note), on the card under the chat's line that started it
(`app/build_wait.js`) and on the run's own page (`oneHeadPaint` in `app/runs.js`), from
`expected_min` on the run's row (`runs.task_row`).

Nothing is guessed. It is the middle (median) of the builds of the last `DAYS` days that finished
well, read from the register of runs: runs that change Rouh (`kind` "mutation") working in Rouh's
own code, top-level, done. With fewer than `AT_LEAST` of them nothing is said. Rounded to what a
person would say: the minute under ten, five minutes above it. Read at most once every `KEEP`
seconds, since every row of the task list asks.
"""

from __future__ import annotations

import logging
import re
import statistics
import threading
import time

log = logging.getLogger(__name__)

#: How far back the builds it learns from go.
DAYS = 30
#: The fewest finished builds that say anything: below it, nothing is said rather than a guess.
AT_LEAST = 5
#: How long one reading is kept, in seconds.
KEEP = 600.0
#: A build that ended in under a minute did nothing worth timing (it was refused, or had nothing to do).
SHORTEST = 60.0
#: The most builds read: plenty for a middle, and a ceiling on the read.
MOST = 3000

#: Rouh's own code: the one program's space for it, or the path a worker used.
_ROUH_PATH = re.compile(r"/(?:(?:rouh|jarvis)/app|spaces/jarvis)/?$")

_lock = threading.Lock()
_kept: dict = {"at": 0.0, "got": None}


def is_build(kind: str, workspace: str) -> bool:
    """Whether a run with this kind and workspace is a build: it changes Rouh, in Rouh's own code."""
    from .runs import MUTATION, ROUH_SPACES

    space = str(workspace or "").strip()
    return kind == MUTATION and (space.lower() in ROUH_SPACES or bool(_ROUH_PATH.search(space)))


def _measure(now: float) -> dict | None:
    """{"minutes": the middle, rounded, "count": how many builds} read from the register now, or None."""
    from django.db.models import Q

    from .models import Run as RunRow
    from .runs import MUTATION, ROUH_SPACES

    rows = (RunRow.objects
            .filter(kind=MUTATION, parent_run__isnull=True, state="done",
                    started_at__gte=now - DAYS * 86400, ended_at__isnull=False)
            .filter(Q(workspace__in=sorted(ROUH_SPACES)) | Q(workspace__regex=_ROUH_PATH.pattern))
            .order_by("-started_at")
            .values_list("started_at", "ended_at")[:MOST])
    took = [e - s for s, e in rows if e and s and e - s >= SHORTEST]
    if len(took) < AT_LEAST:
        return None
    return {"minutes": rounded(statistics.median(took) / 60.0), "count": len(took)}


def rounded(minutes: float) -> int:
    """Minutes as a person says them: the minute under ten, the nearest five from there."""
    if minutes < 10:
        return max(1, round(minutes))
    return int(5 * round(minutes / 5))


def usual(now: float | None = None) -> dict | None:
    """How long a build usually takes: {"minutes", "count"}, or None when too few have finished.

    Never raises: a register that cannot be read says nothing, and the build starts as before.
    """
    now = time.time() if now is None else now
    with _lock:
        # Too few builds yet is read again sooner: the next one to finish may be the fifth.
        if now - _kept["at"] < (KEEP if _kept["got"] else KEEP / 10):
            return _kept["got"]
    try:
        got = _measure(now)
    except Exception:  # noqa: BLE001 - a build is never held back for its estimate
        log.debug("how long builds take could not be read", exc_info=True)
        got = None
    with _lock:
        _kept.update(at=now, got=got)
    return got


def words(minutes: int) -> str:
    """"about 30 minutes", "about 1 hour 15 minutes"."""
    if minutes < 60:
        return f"about {minutes} minute{'s' if minutes != 1 else ''}"
    h, m = divmod(minutes, 60)
    hours = f"{h} hour{'s' if h != 1 else ''}"
    return f"about {hours}" + (f" {m} minutes" if m else "")


def sentence(got: dict | None) -> str:
    """The one short sentence a build starts with, or "" when there is nothing honest to say."""
    if not got:
        return ""
    return f"Builds like this usually take {words(int(got['minutes']))}."


def for_model(got: dict | None) -> str:
    """What the model that started a build is told to say about its time, or ""."""
    said = sentence(got)
    if not said:
        return ""
    return (f"{said[:-1]} (the middle of the last {got['count']} builds that finished). Say that in "
            "one short sentence when you say it started, and promise nothing more exact.")
