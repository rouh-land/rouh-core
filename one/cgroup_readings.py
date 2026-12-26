"""What the program's service is using: the processor and the memory, from its cgroup.

Read by ``scheduler.py``, which decides what the numbers mean for a run and
passes these names on to whoever asks it for them. Nothing here knows about
runs, and nothing here writes anything.

**What "used" means.** Not ``memory.current``. That is everything the cgroup
is charged for, and most of it is page cache: file pages the kernel keeps
because it has the room and drops the instant anything wants it back. On 20
September 2026 the service read 18.8 GB of its 20 GB cap and queued a run for
want of memory while the machine had 22.8 GB free; 15.4 GB of that 18.8 was
file cache and the program and its runs were holding 2.6 GB between them. What
is counted instead is what the kernel cannot take back on its own, out of
``memory.stat``: ``anon``, ``shmem`` and ``swap``, plus the small kernel
allocations (``kernel_stack``, ``slab``, ``sock``, ``percpu``). Both gates read
the same number, so a run is neither made to wait nor closed for room because
the program once read a large file.

``shmem`` is shared memory: a page of a tmpfs, which is a filesystem that
lives in memory and nowhere else. On the server ``/tmp`` is one of those, 16 GB of
it, and the 3.1 GB of working files the runs have left in there is charged to
this service as 3.26 GB of ``shmem``. It looks like page cache and is nothing
like it. The kernel charges a tmpfs page to ``file``, because a filesystem is
what it belongs to, and then keeps it on the anonymous list, because there is
no disk behind it to write it back to: dropping the page would lose the file.
So none of it is reclaimable, and counting it is not the same mistake as
counting page cache. The reclaimable part of ``file`` is exactly the two file
lists, ``inactive_file`` and ``active_file``; whatever is left of ``file``
after those two is ``shmem``, to within a few kilobytes of the reading not
being taken all at once. Leaving it out understated the service by 3.26 GB on
20 September, 15% of the 20 GB cap read as free. What it costs to be wrong this
way round is worse than the other: the cgroup had already been pushed against
its ceiling 1,748 times and had written nothing to swap, so the kernel was
holding the line by dropping page cache, and once there is no page cache left
to drop it kills a process instead of making anybody wait.

One thing follows from this and is not handled here: memory held as files in
``/tmp`` is not given back by closing a run, and the sentence a queued run
carries says a run being closed is what ends the wait. A tmpfs that is filling
up is emptied by deleting files, not by closing runs.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

#: The lines of ``memory.stat`` that are memory really in use: pages the kernel
#: cannot take back on its own. ``anon`` is the program's and its runs' own
#: heaps and stacks, ``shmem`` is their shared memory, and between them they
#: are nearly all of it; the rest are small and are added when the kernel
#: reports them. Everything left out is reclaimable, which is the whole point;
#: the paragraph on what "used" means, at the top of this file, says why. The
#: half of ``slab`` that is reclaimable is counted here too, which overstates
#: by about 2% of the cap on the server; that is noise beside the 77% ``file``
#: was adding, and not worth a second reading of the same file to take out.
#: ``pagetables`` is left out and is the only thing that keeps this sum from
#: agreeing exactly with ``memory.current`` less the two file lists: 17 MB of
#: the 21 GB cap on the server, which is noise of the same kind.
IN_USE_FIELDS = ("anon", "shmem", "swap", "kernel_stack", "slab", "sock", "percpu")
#: Where a kernel or a cgroup version calls the same field something else.
#: cgroup v2 says ``shmem``; ``shm`` is read as the same thing rather than
#: silently as nothing, because reading shared memory as zero is the fault
#: being fixed here.
FIELD_ALIASES = {"shmem": "shm"}


class CpuMeter:
    """How much of the processor the program's service uses, as a share of its limit."""

    def __init__(self, cgroup: Path | None = None, *, named: str = "") -> None:
        self.dir = cgroup if cgroup is not None else _own_cgroup(named)
        self._last: tuple[float, int] | None = None
        self.value: float | None = None

    def limit(self) -> float:
        """How many processors' worth the service may use."""
        try:
            quota, period = (self.dir / "cpu.max").read_text().split()
            if quota != "max":
                return int(quota) / int(period)
        except (OSError, ValueError, AttributeError):
            pass
        return float(os.cpu_count() or 1)

    def sample(self) -> float | None:
        if self.dir is None:
            return None
        try:
            stat = (self.dir / "cpu.stat").read_text()
            usage = int(next(line.split()[1] for line in stat.splitlines()
                             if line.startswith("usage_usec")))
        except (OSError, StopIteration, ValueError, IndexError):
            return None
        now = time.monotonic()
        if self._last is not None and now > self._last[0]:
            used = (usage - self._last[1]) / 1e6 / (now - self._last[0])
            self.value = used / self.limit()
        self._last = (now, usage)
        return self.value


def _own_cgroup(named: str = "") -> Path | None:
    """The cgroup the processor and memory gates read, or None for neither.

    ``named`` is the ``cgroup`` setting: a folder said by hand, for a program
    in a throwaway world that must not be told what the whole machine is
    doing. A folder with no ``cpu.stat`` in it is no cgroup, and both gates
    are off.
    """
    from .scheduler import CGROUP_ROOT  # its name there, read at each call
    if named:
        path = Path(named)
        return path if (path / "cpu.stat").exists() else None
    try:
        for line in Path("/proc/self/cgroup").read_text().splitlines():
            if line.startswith("0::"):
                path = CGROUP_ROOT / line[3:].lstrip("/")
                if (path / "cpu.stat").exists():
                    return path
    except OSError:
        pass
    return None


def _memory_dir(cgroup: Path) -> Path:
    """The nearest cgroup from here upwards that says anything about memory.

    The service has ``Delegate=yes`` and the holders make a ``run-<id>``
    cgroup under it for every run (``holder.Holder._make_box``). Those
    children get no memory controller of their own unless somebody turns one
    on, so a process sitting in one has no memory files beside it, while the
    service's - one level up, and hierarchical, so they cover every run at
    once - say exactly what is wanted. Walking up finds them either way.

    The walk stops at ``/sys/fs/cgroup``, and a folder said by hand that is
    not under it at all is left where it is: a throwaway world in a test must
    never end up reading the real service.
    """
    from .scheduler import CGROUP_ROOT  # its name there, read at each call
    here = cgroup
    while not (here / "memory.stat").exists() and not (here / "memory.current").exists():
        if here == CGROUP_ROOT or CGROUP_ROOT not in here.parents:
            return cgroup
        here = here.parent
    return here


def _swapped(cgroup: Path) -> int:
    """What the cgroup has pushed out to swap, in bytes, or 0 if it cannot say.

    cgroup v1 put a ``swap`` line in ``memory.stat``; v2 keeps the number in a
    file of its own, and a machine built without swap at all - which the server is
    - has neither. Nothing to read means nothing swapped.
    """
    try:
        return int((cgroup / "memory.swap.current").read_text())
    except (OSError, ValueError):
        return 0


def memory_in_use(cgroup: Path) -> int | None:
    """Bytes the cgroup really holds, from ``memory.stat``, or None if it cannot say.

    ``memory.current`` is the wrong number to gate on: it is everything the
    cgroup is charged for, page cache included, and page cache is reclaimable -
    the kernel drops those file pages the moment anything needs the room. On
    20 September 2026 that read 88% of the service's 20 GB cap and queued run
    52295e1b, "Fetch Telegram chat id", on a machine with 22.8 GB free; 15.4
    of the 18.8 GB was file cache and the program's own memory was 2.6 GB. So
    what is summed here is what the kernel cannot take back on its own.

    Shared memory is part of that, and was left out until 20 September: a
    tmpfs page is charged to ``file`` and so looked like page cache, while the
    kernel keeps it on the anonymous list and reclaims none of it. On the server
    that was 3.26 GB the gate could not see, 15% of the cap, and it is the
    runs' own working files in ``/tmp``, which is a filesystem in memory. What
    ``file`` holds beyond the two file lists, ``inactive_file`` and
    ``active_file``, is exactly this.

    None is the honest answer when ``memory.stat`` is missing or says nothing
    about ``anon``; the caller falls back to ``memory.current`` rather than
    guess, because overstating makes runs wait and waiting is the safe way to
    be wrong.
    """
    try:
        text = (cgroup / "memory.stat").read_text()
    except OSError:
        return None
    fields: dict[str, str] = {}
    for line in text.splitlines():
        name, _, value = line.partition(" ")
        fields[name] = value
    for name, other in FIELD_ALIASES.items():
        if name not in fields and other in fields:
            fields[name] = fields[other]
    if "anon" not in fields:
        return None
    total = 0
    try:
        for name in IN_USE_FIELDS:
            if name in fields:
                total += int(fields[name])
    except ValueError:
        return None
    return total if "swap" in fields else total + _swapped(cgroup)
