"""One scheduler: what may start, and when.

Step 07, section 6: "What it decides, in order: may it start, what may it
touch, what does it cost, what if it dies, who is watching it." What a run may
touch is ``rules.py``; what happens when it dies is ``runs.py``. This file is
whether it may start now, and, when memory runs short, closing the run left
unwatched the longest, and the one loop that everything done now and then hangs
off. What the service is using is read in ``cgroup_readings.py``; which runs are
closed, put away and forgotten is ``run_retirement.py``.

**The processor.** On 14 September Rouh's live site stopped answering for
about 11 minutes while ten threads each held a whole processor, and nothing
refused the work that caused it. The program runs under a processor limit set
on its own service (``CPUQuota`` in ``one.service``), which the kernel
enforces for every run it starts; the scheduler also reads how much of that
limit is in use and makes new runs wait while it is nearly all used, so the
limit is met by waiting rather than by everything slowing down.

**Waiting is visible.** A run that cannot start yet is in the list as
``run.queued`` with the reason, and that reason is what every screen shows
next to the word "queued": "6 runs are already working; it starts when one
finishes", not "waiting to start" on its own.

**How many at once.** Thirty runs of Claude Code may work at the same time.
That number is set in one place only, ``ONE_MAX_RUNS`` in the stack's
settings file (the machine's ``.env``, ``deploy/stack/settings.env.example``),
which ``deploy/stack/compose.yml`` hands to the worker, 30 when the settings
file says nothing; before the containers (31 October 2026) it was the systemd
drop-in ``one.service.d/limits.conf``. The 4 in ``config.py`` is the fallback
for a machine with neither and is not tuned by hand. A run sitting at its
prompt costs almost nothing, so the count is no longer what protects the
machine: the processor share (``ONE_CPU_BUDGET``) and the memory share below
are, read from the worker container's own limits (``ROUH_WORKER_MEMORY``).

**Memory.** Every run stays open until the person closes it, their decision of
15 September (D49): a run that has finished its turn waits at its prompt, with
its terminal, however long nobody looks. Each holds about 300 MB, and the
service may use a fixed amount in all (``MemoryMax`` in ``one.service``). When
the program's processes use more than ``MEMORY_ROOM`` of it, the run left
unwatched the longest is closed, and the list says so (``closed-for-room``);
a run somebody is watching or typing into is never closed for room. New runs
wait while memory is that full.
**What "used" means.** Not ``memory.current``, most of which is page cache the
kernel drops when anything wants the room: ``cgroup_readings.py`` says what is
counted instead, and why. Both gates read the same number, so a run is neither
made to wait nor closed for room because the program once read a large file.
"""
from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path
from typing import TYPE_CHECKING

# Some of these are only passed on: they were this module's own, and are still found here.
from .cgroup_readings import (  # noqa: F401
    FIELD_ALIASES, IN_USE_FIELDS, CpuMeter, _memory_dir, _own_cgroup, _swapped, memory_in_use,
)
from .costcap import CostCap
from .listfile import epoch
from .reaper import Reaper
from .run_retirement import RunRetirement

if TYPE_CHECKING:  # pragma: no cover
    from .program import Program

log = logging.getLogger("one.scheduler")

#: States in which a run of Claude Code is doing work, as opposed to sitting at its prompt.
BUSY = frozenset({"starting", "working", "asking", "saving"})
ALIVE = BUSY | {"idle"}


def at_work(run: dict) -> bool:
    """Whether a run holds one of the places for runs at work: not one resting at its prompt while
    it waits for something outside (``Runs.say_waiting``), which costs almost nothing."""
    return run["state"] in BUSY and not run.get("resting")
#: Above this share of the memory the service may use, the run left unwatched
#: the longest is closed to make room, and new runs wait (D49).
MEMORY_ROOM = 0.85
#: Seconds after closing a run for room before another is closed, so the first
#: has time to give its memory back.
ROOM_PAUSE = 10.0
#: Where cgroup v2 is mounted. Named once so the walk up in ``_memory_dir``
#: and the derivation in ``_own_cgroup`` cannot drift apart; both are in
#: ``cgroup_readings.py`` and read it from here.
CGROUP_ROOT = Path("/sys/fs/cgroup")


def _paths(given) -> set[str]:
    """One run's declared files as a set of plain relative paths."""
    return {str(p).strip().strip("/") for p in (given or []) if str(p).strip()}


def _overlap(mine: set[str], theirs: set[str]) -> set[str]:
    """What two declarations have in common, a folder counting as everything in it.

    A job that says it will touch `rouh/static/` and a job that says it will
    touch `rouh/static/app.js` are working on the same thing, and the point of
    declaring is to catch exactly that. Matching on the string alone would miss
    it and then both would start.
    """
    shared: set[str] = set()
    for a in mine:
        for b in theirs:
            if a == b or a.startswith(b + "/") or b.startswith(a + "/"):
                shared.add(a if len(a) >= len(b) else b)
    return shared


#: What the worker keeps besides the run that holds the most: the program itself and the runs left
#: open at their prompt (about 300 MB each, settings.env.example).
WORKER_KEEPS = 2 << 30


def run_memory_room(worker: int) -> int:
    """The most one run may hold in a worker of ``worker`` bytes: all of it but WORKER_KEEPS, and
    at least half of it on a small worker."""
    return max(worker - WORKER_KEEPS, worker // 2)


def _rounded(share: float) -> str:
    """A share as a percentage in steps of five: "90%", "95%".

    A run is told its reason again whenever the reason changes, and every run
    still waiting is told. Written to the nearest whole percent, a measurement
    that wobbles by a fraction would rewrite every waiting run's reason several
    times a minute and say nothing new; in steps of five it changes when the
    situation does.
    """
    return f"{round(share * 20) / 20:.0%}"


class Scheduler(RunRetirement):
    def __init__(self, program: "Program", *, meter: CpuMeter | None = None) -> None:
        self.p = program
        self.s = program.settings
        self.meter = meter or CpuMeter(named=self.s.cgroup)
        self._room_at = 0.0  # when a run was last closed to make room
        self._memory_from = ""  # which file memory was last read from, for the log
        #: What owns whatever a run leaves behind. The scheduler is where it
        #: lives because this is the one loop that is already running when
        #: nothing else is, and sweeping is exactly a thing to do between runs.
        self.reaper = Reaper(program)
        #: Each paying run's spend against its cap (`costcap.py`), checked once a minute.
        self.costcap = CostCap(program)
        #: When each paused run's checkout was last asked what it has not saved (`end_stale_pauses`).
        self._looked_left: dict[str, float] = {}
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None

    def wake(self) -> None:
        self._wake.set()

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop(), name="scheduler")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    #: How often ended runs' checkouts are looked at, in seconds.
    TIDY_EVERY = 600.0

    async def _loop(self) -> None:
        tidied = 0.0  # so the first pass, just after a start, tidies too
        reaped = 0.0  # and sweeps, which is when the last run's leavings are oldest
        # The server's copy of the workspace is brought up to main every so
        # often, so it follows main when no run lands too (Runs.follow_check).
        followed = time.monotonic()
        while True:
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                pass
            self._wake.clear()
            try:
                self.meter.sample()
                await self.make_room()
                await self.admit()
                await self.close_idle()
                await self.archive_succeeded()
                await self.forget_due()
                await self.close_overdue()
                await self.costcap.check()
                await self.end_stale_pauses()
                # A clash nobody is acting on, or a run that reads as working and shows nothing:
                # climbed or woken by the program itself, never left for a person (`Runs.unstick`).
                await self.p.runs.unstick()
                await self.p.runs.carry_on_api_errors()
                if time.monotonic() - tidied > self.TIDY_EVERY or not tidied:
                    tidied = time.monotonic()
                    await self.p.runs.tidy_sweep()
                # In a thread: a sweep reads every /proc entry on the machine
                # and walks a filesystem, and the loop that admits runs must
                # never be the thing waiting on either.
                if self.s.reap_every and (time.monotonic() - reaped > self.s.reap_every
                                          or not reaped):
                    reaped = time.monotonic()
                    await asyncio.to_thread(self.reaper.sweep)
                if self.s.follow_every and time.monotonic() - followed > self.s.follow_every:
                    followed = time.monotonic()
                    await self.p.runs.follow_check()
            except Exception:  # the scheduler must never stop
                log.exception("the scheduler hit a problem; carrying on")

    async def admit(self) -> None:
        """Start queued runs, oldest first, while there is room.

        Every run that cannot start is told why, not only the first one. Until
        16 September 2026 this stopped at the first run it could not start, so
        the second and the third waited with no reason on them at all and the
        page said "waiting to start" about them, which reads as stuck.
        """
        views = self.p.views
        queued = sorted((r for r in views.runs.values()
                         if r["state"] == "queued" and not self.p.runs.launching(r["id"])),
                        key=lambda r: r["requested_at"])
        blocked: str | None = None
        for run in queued:
            # A shell run is not a run of Claude Code and holds nothing back,
            # so it starts whatever the runs ahead of it are waiting for.
            if run["kind"] == "shell":
                asyncio.create_task(self.p.runs.launch(run["id"]))
                continue
            # Once one run cannot start, none behind it can either, and they
            # are all waiting for the same thing. Each of them says so.
            why = blocked or self.why_wait()
            if why:
                blocked = why
                self._queue(run, why)
                continue
            # And the one reason that is this run's own rather than the
            # machine's: it says it will touch files a run already working says
            # it will touch. That does not hold anything else back, because the
            # next run along may be nowhere near them.
            clash, behind = self.collision(run)
            if clash:
                self._queue(run, clash, behind)
                continue
            asyncio.create_task(self.p.runs.launch(run["id"]))

    def hold(self, run: dict) -> tuple[str, list[dict]] | None:
        """Why a run just asked for will wait, and the runs it waits behind, or None.

        What ``admit`` is about to decide, worked out without starting or writing
        anything, so the answer to a start can say at once that the run is queued and
        behind what (Petar, 29 November 2026: "tell me with a message if it is queued
        and queued behind what (name and number of run)").
        """
        why = self.why_wait()
        if why:
            return why, []
        clash, behind = self.collision(run)
        if clash:
            return clash, behind
        return None

    def why_wait(self) -> str | None:
        """Why a run cannot start this instant, in the person's words, or None.

        One sentence that says what is in the way and what ends the wait, so a
        queued run on any screen reads as waiting for something nameable.
        """
        agents = [r for r in self.p.views.runs.values() if r["kind"] == "agent"]
        busy = sum(1 for r in agents if at_work(r)) + sum(
            1 for r in agents if r["state"] == "queued" and self.p.runs.launching(r["id"]))
        if busy >= self.s.max_runs:
            if busy == 1:
                return "1 run is already working; it starts when that one finishes"
            return f"{busy} runs are already working; it starts when one finishes"
        # Runs at their prompts no longer hold new ones back (D49): memory does.
        full = self.memory_share()
        if full is not None and full > MEMORY_ROOM:
            return (f"the program is using {_rounded(full)} of its memory; it starts "
                    "when a run is closed")
        share = self.meter.value
        if share is not None and share > self.s.cpu_budget:
            return (f"the program is using {_rounded(share)} of the processor it is "
                    "allowed; it starts when that drops")
        return None

    def would_collide(self, run: dict) -> str | None:
        """Why this run must wait for another one working on the same files, or None."""
        return self.collision(run)[0]

    def collision(self, run: dict) -> tuple[str | None, list[dict]]:
        """Why this run must wait for others working on the same files, and those runs.

        The cheap prevention off card 488. A job declares up front the files it
        expects to touch, and a job whose declaration overlaps one already
        working waits for it rather than both starting and one of them finding
        out at the end that its work will not go onto main. Resolving a
        collision costs a whole extra turn of a model, or a person; waiting
        costs the minutes the run ahead was going to take anyway.

        Only ever a delay, never a refusal, and only between runs in the same
        space: two repositories cannot collide with each other. A run that
        declares nothing is not held back and holds nothing back, so this is
        worth nothing to a job that says nothing and free to everything else.

        Every run in the way is named, by its title and its number, because "another
        run" said nothing anybody could look up: on 29 November 2026 a run waited 26
        minutes behind two others and nothing said which (task 122). The list is
        ``[{"id", "title"}]``, oldest first.
        """
        mine = _paths(run.get("expects"))
        if not mine:
            return None, []
        shared: set[str] = set()
        behind: list[dict] = []
        for other in sorted(self.p.views.runs.values(), key=lambda r: str(r.get("requested_at") or "")):
            if other["id"] == run["id"] or other["kind"] != "agent":
                continue
            if not at_work(other) and not self.p.runs.launching(other["id"]):
                continue
            if (other.get("space") or "assistant") != (run.get("space") or "assistant"):
                continue
            both = _overlap(mine, _paths(other.get("expects")))
            if not both:
                continue
            shared |= both
            behind.append({"id": other["id"], "title": str(other.get("title") or "")[:120]})
        if not behind:
            return None, []
        what = ", ".join(sorted(shared)[:3])
        more = len(shared) - 3
        named = "; ".join(f'{b["id"]}, "{b["title"][:60] or "untitled"}"' for b in behind[:3])
        if len(behind) > 3:
            named += f" and {len(behind) - 3} more"
        one = len(behind) == 1
        return ((f"another run is already working on {what}" if one
                 else f"{len(behind)} runs are already working on {what}")
                + (f" and {more} more" if more > 0 else "")
                + f" ({named}); it starts when "
                + ("that one finishes" if one else "they finish")), behind

    def _queue(self, run: dict, why: str, behind: list[dict] | None = None) -> None:
        """Write the reason onto the run, once, and again whenever it changes.

        A run changes nothing by waiting for the same thing twice, so only a
        new reason is written down; a run with no reason on it yet always gets
        one, because ``queued_because`` starts as None and None is never a
        reason.
        """
        if run.get("queued_because") != why:
            body: dict = {"why": why}
            if behind:
                body["behind"] = behind
            self.p.list.append("run.queued", run=run["id"], body=body)

    # -- memory (D49) ------------------------------------------------------------------

    def memory(self) -> tuple[int | None, int | None]:
        """What the service's processes really use, and what they may, in bytes.

        Both the gate on starting a run (``why_wait``) and the one that closes
        the run left unwatched the longest (``make_room``) read this, so the
        two can never disagree about how full the program is.
        """
        cgroup = self.meter.dir
        if cgroup is None:
            return None, None
        cgroup = _memory_dir(cgroup)
        try:
            limit = (cgroup / "memory.max").read_text().strip()
            cap = None if limit == "max" else int(limit)
        except (OSError, ValueError):
            return None, None
        used = memory_in_use(cgroup)
        if used is not None:
            self._measured_by("memory.stat",
                              "anon, shared memory and swap, not reclaimable page cache")
            return used, cap
        # Neither blind nor broken: the old number, which overstates, so the
        # program waits rather than starting runs it has no room for.
        try:
            used = int((cgroup / "memory.current").read_text())
        except (OSError, ValueError):
            return None, None
        self._measured_by("memory.current",
                          "memory.stat could not be read, so page cache is counted too")
        return used, cap

    def _measured_by(self, how: str, why: str) -> None:
        """Say which of the two ways memory was read, at the first and at any change.

        Once, not every five seconds: which file is being read changes almost
        never, and a line a log has already got says nothing.
        """
        if self._memory_from != how:
            self._memory_from = how
            log.info("the memory gates read %s: %s", how, why)

    def run_memory_max(self) -> int:
        """The most memory one run may hold, in bytes, as its holder is told it: ONE_RUN_MEMORY_MAX,
        but never more than the worker leaves room for (``run_memory_room``), so a run on a small
        worker is ended by its own limit before it fills the worker and the runs beside it are
        killed with it. 0, no limit but the worker's, stays 0: the owner chose it.

        Petar, 17 December 2026: the default went from 4G to 8G for every Rouh, and a worker of
        6g, the settings file's own default, has no room for a run of 8G.
        """
        want = self.s.run_memory_max
        if want <= 0:
            return want
        _used, cap = self.memory()
        return min(want, run_memory_room(cap)) if cap else want

    def memory_share(self) -> float | None:
        used, limit = self.memory()
        return used / limit if used is not None and limit else None

    async def make_room(self) -> None:
        """Close the run left unwatched the longest while memory is nearly all used.

        "Nearly all used" is the same true figure the starting gate uses, so a
        run is no more evicted for page cache than another is made to wait for
        it (``memory``).
        """
        share = self.memory_share()
        if share is None or share <= MEMORY_ROOM or time.monotonic() - self._room_at < ROOM_PAUSE:
            return
        idle = [r for r in self.p.views.runs.values()
                if r["kind"] == "agent" and r["state"] == "idle" and not r.get("watchers")
                and not r.get("driver") and not self.p.runs.pending.get(r["id"])]
        if not idle:
            return
        # The one closed is the one that has nothing left to lose. On 17
        # September this took the oldest of them, which was 8109f4b5: it held
        # the whole of a fix to Rouh, uncommitted, and closing it left that
        # fix in a checkout nobody was going to look at. Memory is worth less
        # than a morning's work, so a run still holding work is passed over,
        # and if every one of them is, nothing is closed and the person is told.
        self._room_at = time.monotonic()
        for run in sorted(idle, key=lambda r: epoch(r["last_at"])):
            holding = await self.p.runs.holds_work(run)
            if holding:
                log.info("not closing run %s to make room: %s", run["id"], holding)
                continue
            # What was judged, and not only what was done about it. Working out
            # why f9c548c7 was closed on 19 September took reading the log, the
            # journal, the run's own list entries and its checkout, and the
            # answer was still a deduction: the line said a run had been closed
            # and never said what had been asked about it first.
            log.info("closing run %s to make room: the program uses %.0f%% of its memory, "
                     "and it holds nothing that is not on %s",
                     run["id"], share * 100, run.get("target") or "main")
            try:
                await self.p.runs.stop(run["id"], by="program", how="closed-for-room",
                                       source="the scheduler, near the memory limit")
            except Exception:
                log.exception("could not close run %s to make room", run["id"])
            return
        log.warning("the program uses %.0f%% of its memory and every finished run still holds "
                    "work that is not on main, so none was closed", share * 100)
        self.p.tell(None, f"The program is using {share * 100:.0f}% of its memory and every "
                          f"finished run still holds work that is not saved to main, so none "
                          f"was closed. Look at them before starting anything else.",
                    reason="no-room")
