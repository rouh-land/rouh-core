"""The process table, read once and asked many times.

Everything ``reaper.py`` knows about a process comes out of Linux's ``/proc``
here: its parent, what it holds, the cgroup it is in, how old it is and what it
was started as. :class:`Table` is all of that for every process at one moment,
with the tree below any of them. Nothing here signals, moves or ends anything.
"""
from __future__ import annotations

import os
import time


def _pids() -> list[str]:
    try:
        return [name for name in os.listdir("/proc") if name.isdigit()]
    except OSError:
        return []


def _status(pid: str) -> tuple[int, int]:
    """(parent, resident bytes) for one process, out of /proc/<pid>/status.

    One file for both, so a process that exits between two reads is a process
    left out rather than one counted with somebody else's parent.
    """
    parent = resident = 0
    with open(f"/proc/{pid}/status") as fh:
        for line in fh:
            if line.startswith("PPid:"):
                parent = int(line.split()[1])
            elif line.startswith("VmRSS:"):
                resident = int(line.split()[1]) * 1024      # the file is in kB
                break
    return parent, resident


def _cgroup(pid: str) -> str:
    """The cgroup path one process is in, or "" if it cannot be read."""
    try:
        with open(f"/proc/{pid}/cgroup") as fh:
            for line in fh:
                if line.startswith("0::"):
                    return line.strip()[3:]
    except OSError:
        pass
    return ""


def _age(pid: str, boot: float) -> float:
    """How many seconds ago this process started.

    Field 22 of /proc/<pid>/stat is when it started, in clock ticks since the
    machine came up. The command name is field 2 and may itself hold spaces
    and brackets, so the line is cut after its last ``)`` before it is split.
    """
    try:
        with open(f"/proc/{pid}/stat") as fh:
            rest = fh.read().rpartition(")")[2].split()
        return max(0.0, time.time() - (boot + int(rest[19]) / os.sysconf("SC_CLK_TCK")))
    except (OSError, ValueError, IndexError):
        return 0.0


def _boot_time() -> float:
    try:
        with open("/proc/stat") as fh:
            for line in fh:
                if line.startswith("btime "):
                    return float(line.split()[1])
    except OSError:
        pass
    return time.time()


def _command(pid: str, limit: int = 120) -> str:
    """What a process is, for the log and the picture. Never for deciding."""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as fh:
            argv = [a for a in fh.read().decode("utf-8", "replace").split("\0") if a]
    except OSError:
        return ""
    text = " ".join(argv)
    return text if len(text) <= limit else text[:limit - 1] + "…"


class Table:
    """One photograph of the process table, read once and asked many times.

    Every sweep and the picture want the same four things about the same
    processes, and reading /proc four times would be four different machines.
    A process that exits while this is being taken is left out rather than
    raised over.
    """

    def __init__(self) -> None:
        boot = _boot_time()
        self.parent: dict[int, int] = {}
        self.resident: dict[int, int] = {}
        self.cgroup: dict[int, str] = {}
        self.age: dict[int, float] = {}
        self.children: dict[int, list[int]] = {}
        for name in _pids():
            try:
                parent, resident = _status(name)
            except (OSError, ValueError, IndexError):
                continue                  # gone between the listing and the read
            pid = int(name)
            self.parent[pid] = parent
            self.resident[pid] = resident
            self.cgroup[pid] = _cgroup(name)
            self.age[pid] = _age(name, boot)
            self.children.setdefault(parent, []).append(pid)

    def tree(self, *roots: int) -> list[int]:
        """Every root and everything below it, each pid once.

        Walked rather than recursed, and every pid visited once: a process
        table read a row at a time off a live machine can name a parent that
        has already been reused, and a walk that trusted it would go round for
        ever.
        """
        found: list[int] = []
        seen: set[int] = set()
        stack = list(roots)
        while stack:
            pid = stack.pop()
            if pid in seen or pid not in self.parent:
                continue
            seen.add(pid)
            found.append(pid)
            stack.extend(self.children.get(pid, ()))
        return found

    def held(self, pids) -> int:
        """Resident bytes across a set of processes."""
        return sum(self.resident.get(pid, 0) for pid in pids)
