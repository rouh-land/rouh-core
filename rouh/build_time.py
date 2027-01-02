"""How long a build is expected to take, said as it starts (task 232, problem S6).

A change to Rouh's own code (an `improve_myself` run, a gene build, a fix, the nightly run) took 17
to 52 minutes, and nothing said so: a tester called the wait "dead air for a demo". Petar, 16
December 2026: "saying expected time might be nice. Do it, let's see how it feels." Then, the same
day: "Let's start with small/medium/large task ... Then predict exact minute, save predictions and
save how long it took. ... we have one month of data, we can backtrack this."

**The month, read back (step 232-16).** The 625 builds of the 30 days before 16 December 2026, each
request labelled afterwards from its words alone: small builds took a middle 17 minutes, medium 22,
large 45, all of them 28. A model's own guess in minutes was too long (its middle 38) but ranked the
builds well; multiplied by 0.73, the middle of how long each build took over its guess, it came within
10 minutes for 50% of builds, against 44% for its size's middle and 37% for one number for all.

**So, as a build starts:**
1. the model the Models page has for "build_estimate" reads the request and gives a size and its
   guess in minutes (`ask`), within `ASK_WAIT` seconds;
2. Rouh says the guess times the scale (`scale`: the middle of real over guessed of the builds that
   finished in the last `DAYS` days, or `SCALE` until `AT_LEAST_SCALED` have), rounded the way a
   person says it; with no guess, the middle of its size's builds, and with no size, of all builds;
3. the estimate is kept (`BuildEstimate`), beside the run whose record says how long it really took,
   so the next prediction learns from this one by itself.

It is said in Rouh's sentence as it starts the build (`starting.start`'s note), on the card under the
chat's line that started it (`app/build_wait.js`) and on the run's own page (`oneRenderHead` in
`app/runs.js`), from `expected_min` on the run's row (`runs.task_row`). Nothing ever holds a build
back: a model that is slow, off or wrong leaves the month's middle, or nothing.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import statistics
import threading
import time

log = logging.getLogger(__name__)

#: How far back the builds it learns from go.
DAYS = 30
#: The fewest finished builds a middle is said from: below it, nothing is said rather than a guess.
AT_LEAST = 5
#: The fewest finished builds with a guess before their own scale replaces `SCALE`.
AT_LEAST_SCALED = 20
#: The scale the month before 16 December 2026 gave (625 builds, real over guessed, the middle).
SCALE = 0.73
#: How long one reading of the register is kept, in seconds.
KEEP = 600.0
#: A build that ended in under a minute did nothing worth timing (it was refused, or had nothing to do).
SHORTEST = 60.0
#: The most builds read: plenty for a middle, and a ceiling on the read.
MOST = 3000
#: How long a build's start waits for the model's estimate before saying the month's middle instead.
ASK_WAIT = 8.0
#: The use on the Models page (`modeldefaults.USES`).
USE = "build_estimate"
SIZES = ("small", "medium", "large")

#: Rouh's own code: the one program's space for it, or the path its checkout is at
#: (`/home/rouh/spaces/rouh` in the containers, `rouh/app` under the old server's deployment).
_ROUH_WORKSPACE = re.compile(r"(?:^|/)(?:rouh|jarvis)(?:/app)?/?$")

_lock = threading.Lock()
_kept: dict = {"at": 0.0, "got": None}


def is_build(kind: str, workspace: str) -> bool:
    """Whether a run with this kind and workspace is a build: it changes Rouh, in Rouh's own code.

    A run for one of Rouh's tasks in the person's workspace (`/home/rouh/workspace`) is a mutation
    too, and is not a build: it writes pages, not code."""
    from .runs import MUTATION

    return kind == MUTATION and bool(_ROUH_WORKSPACE.search(str(workspace or "").strip().lower()))


def _finished(now: float) -> list[tuple[str, float]]:
    """(run id, minutes it took) for each build that finished well in the last `DAYS` days."""
    from .models import Run as RunRow
    from .runs import MUTATION

    rows = (RunRow.objects
            .filter(kind=MUTATION, parent_run__isnull=True, state="done",
                    started_at__gte=now - DAYS * 86400, ended_at__isnull=False,
                    workspace__iregex=_ROUH_WORKSPACE.pattern)
            .exclude(phase="stopped")
            .order_by("-started_at")
            .values_list("id", "started_at", "ended_at")[:MOST])
    return [(rid, (e - s) / 60.0) for rid, s, e in rows if e and s and e - s >= SHORTEST]


def _measure(now: float) -> dict | None:
    """The month read from the register: {"minutes", "count", "sizes": {size: minutes}, "scale"}."""
    from .models import BuildEstimate

    took = _finished(now)
    if len(took) < AT_LEAST:
        return None
    marks = {r.run_id: r for r in BuildEstimate.objects.filter(run_id__in=[rid for rid, _ in took])}
    sizes: dict[str, int] = {}
    for size in SIZES:
        of = [m for rid, m in took if rid in marks and marks[rid].size == size]
        if len(of) >= AT_LEAST:
            sizes[size] = rounded(statistics.median(of))
    ratios = [m / marks[rid].guess_min for rid, m in took
              if rid in marks and (marks[rid].guess_min or 0) > 0]
    scale = statistics.median(ratios) if len(ratios) >= AT_LEAST_SCALED else SCALE
    return {"minutes": rounded(statistics.median(m for _, m in took)), "count": len(took),
            "sizes": sizes, "scale": round(min(max(scale, 0.3), 2.0), 3)}


def rounded(minutes: float) -> int:
    """Minutes as a person says them: the minute under ten, the nearest five from there."""
    if minutes < 10:
        return max(1, round(minutes))
    return int(5 * round(minutes / 5))


def usual(now: float | None = None) -> dict | None:
    """The month's builds: {"minutes", "count", "sizes", "scale"}, or None when too few finished.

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


# ---------------------------------------------------------------------------
# The model's reading of one request
# ---------------------------------------------------------------------------

SYSTEM = (
    "You estimate how long an AI coding agent will take to build a change to an app's own code, "
    "from the request alone. The agent reads the code, changes it, tests it in a real browser, runs "
    "a usability trial when a screen changes, and lands and deploys it.\n\n"
    "Sizes:\n"
    "- small: one label, word, colour, setting or a single fix in one place.\n"
    "- medium: a feature or a fix touching a few places, usually one screen or one part.\n"
    "- large: a new screen or page, several parts or screens, a new ability, research plus build, "
    "a nightly run, or a long list of changes.\n\n"
    'Answer with one JSON object and nothing else: {"size": "small"|"medium"|"large", '
    '"minutes": <your best single guess of the wall-clock minutes>}')


def parse(text: str) -> tuple[str, float | None]:
    """(size, minutes) out of the model's answer; ("", None) for anything else."""
    m = re.search(r"\{.*?\}", str(text or ""), re.S)
    if not m:
        return "", None
    try:
        got = json.loads(m.group(0))
    except ValueError:
        return "", None
    size = str(got.get("size") or "").strip().lower()
    try:
        minutes = float(got.get("minutes"))
    except (TypeError, ValueError):
        minutes = None
    if minutes is not None and not 1 <= minutes <= 24 * 60:
        minutes = None
    return (size if size in SIZES else ""), minutes


async def ask(title: str, asked: str, org_id: str | None = None) -> dict:
    """{"size", "guess", "model"} from the model's reading of a request; {} when it gave nothing."""
    from . import llm

    words = f"{title}\n\n{asked}".strip()[:4000]
    if not words:
        return {}
    try:
        got = await llm.ask(USE, system=SYSTEM, messages=words, max_tokens=60, org_id=org_id,
                            subject=title[:80], read_only=True, timeout=90)
    except Exception as exc:  # noqa: BLE001 - never worth an error
        log.info("no estimate was made for a build (%s)", exc)
        return {}
    size, guess = parse(got.text)
    return {"size": size, "guess": guess, "model": got.model} if size or guess else {}


def said(read: dict, month: dict | None) -> tuple[int | None, float | None, str]:
    """(minutes to say, scale used, how) from the model's reading and the month's builds."""
    if not month:
        return None, None, ""
    if read.get("guess"):
        scale = float(month.get("scale") or SCALE)
        return rounded(read["guess"] * scale), scale, "guess"
    if read.get("size") in (month.get("sizes") or {}):
        return int(month["sizes"][read["size"]]), None, "size"
    return int(month["minutes"]), None, "usual"


def keep(run_id: str, read: dict, minutes: int | None, scale: float | None, how: str) -> None:
    """Write one build's estimate down, beside its run. Never raises."""
    if not run_id:
        return
    try:
        from .models import BuildEstimate

        BuildEstimate.objects.update_or_create(run_id=run_id, defaults={
            "size": read.get("size") or "", "guess_min": read.get("guess"), "said_min": minutes,
            "scale": scale, "how": how, "model": read.get("model") or "", "at": time.time()})
    except Exception:  # noqa: BLE001
        log.warning("the estimate of build %s could not be kept", run_id, exc_info=True)


def said_of(run_ids) -> dict[str, int]:
    """The minutes said for each of these builds, where one was said. Never raises."""
    ids = [str(r) for r in run_ids if r]
    if not ids:
        return {}
    try:
        from .models import BuildEstimate

        return {r: m for r, m in BuildEstimate.objects.filter(run_id__in=ids, said_min__isnull=False)
                .values_list("run_id", "said_min")}
    except Exception:  # noqa: BLE001
        log.debug("the estimates of builds could not be read", exc_info=True)
        return {}


class Pending:
    """One build's estimate, asked for as its start begins and waited for once its run has an id."""

    def __init__(self, title: str, asked: str, org_id: str | None = None):
        self.task = asyncio.ensure_future(ask(title, asked, org_id))

    async def settle(self, run_id: str) -> tuple[int | None, dict | None]:
        """(minutes to say, the month) for this build, writing its estimate down.

        Waits at most `ASK_WAIT` seconds for the model. A model slower than that still has its
        reading kept when it comes, so the record is whole; the build then says the month's middle.
        """
        month = await asyncio.to_thread(usual)
        try:
            read = await asyncio.wait_for(asyncio.shield(self.task), ASK_WAIT)
        except (asyncio.TimeoutError, Exception):  # noqa: BLE001
            read = None
        if read is None:
            minutes, scale, how = said({}, month)
            await asyncio.to_thread(keep, run_id, {}, minutes, scale, how)

            def late(task):
                if task.cancelled() or task.exception() is not None or not task.result():
                    return
                threading.Thread(target=keep, args=(run_id, task.result(), minutes, scale, how),
                                 daemon=True).start()

            self.task.add_done_callback(late)
            return minutes, month
        minutes, scale, how = said(read, month)
        await asyncio.to_thread(keep, run_id, read, minutes, scale, how)
        return minutes, month

    def drop(self) -> None:
        """Nothing was started: the question is not worth an answer."""
        self.task.cancel()


def words(minutes: int) -> str:
    """"about 30 minutes", "about 1 hour 15 minutes"."""
    if minutes < 60:
        return f"about {minutes} minute{'s' if minutes != 1 else ''}"
    h, m = divmod(minutes, 60)
    hours = f"{h} hour{'s' if h != 1 else ''}"
    return f"about {hours}" + (f" {m} minutes" if m else "")


def for_model(minutes: int | None, month: dict | None) -> str:
    """What the model that started a build is told to say about its time, or ""."""
    if not minutes or not month:
        return ""
    return (f"This build should take {words(minutes)}, judged from its request and how the last "
            f"{month['count']} builds went. Say that in one short sentence when you say how the job is, "
            "and promise nothing more exact.")
