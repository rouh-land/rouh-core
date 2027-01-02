"""Ending processes, by a signal or by a box, and which boxes are there to end.

A box is a cgroup: one run's own, ``run-<id>``, or the one a sweep makes for
the strays it ends. Here is how processes are stopped (``_stop`` by signal,
``stop_by_box`` across users), which cgroup is the service's own and may be
swept at all (``the_service_or_none``), which run boxes are in it, and how one
is emptied. What is to be ended is never decided here: ``reaper.py`` decides it
and says why there is no memory ceiling on a run's box.
"""
from __future__ import annotations

import contextlib
import os
import signal
import time
from pathlib import Path

from .reaper_processes import _cgroup

#: Where cgroup v2 is mounted.
CGROUP_ROOT = Path("/sys/fs/cgroup")

#: Seconds between the polite signal and the one that cannot be refused.
GRACE = 5.0


# ---------------------------------------------------------------------------
# Stopping things
# ---------------------------------------------------------------------------

def _signal(pids, sig: int) -> int:
    sent = 0
    for pid in pids:
        try:
            os.kill(pid, sig)
            sent += 1
        except (ProcessLookupError, PermissionError):
            continue
    return sent


def _stop(pids: list[int], *, grace: float = GRACE) -> int:
    """SIGTERM, a moment, then SIGKILL to whatever is left. How many were there.

    Only works on processes this user is allowed to signal, which on the server
    is not the ones that matter: the program runs as ``one`` and everything a
    run starts belongs to the run's own user. ``stop_by_box`` is what is really
    used there, and this is the fallback for a machine where both are the same
    user - a laptop - and for anything a box cannot be made for.
    """
    if not pids:
        return 0
    _signal(pids, signal.SIGTERM)
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        if not any(os.path.exists(f"/proc/{pid}") for pid in pids):
            return len(pids)
        time.sleep(0.1)
    _signal([pid for pid in pids if os.path.exists(f"/proc/{pid}")], signal.SIGKILL)
    return len(pids)


def stop_by_box(service: Path, pids: list[int], *, grace: float = GRACE) -> int:
    """Stop processes by putting them in a cgroup and emptying it. How many went.

    A signal is refused across users: the program runs as ``one``, a run's
    processes belong to the run's own user, and ``kill`` from one to the other
    is EPERM. That is why the leak this file was written for could be found and
    not swept.

    A cgroup does not work that way. The service's tree is delegated to this
    user, so it may make a cgroup and move any process into it that it can
    reach by path, whatever that process's owner; and ``cgroup.kill`` ends
    everything inside at once without a signal being sent to anything.
    Measured on this machine on 22 September 2026, as user ``one`` against a
    process owned by ``assistant``:

        os.kill(pid, 0)                  ->  PermissionError, operation not permitted
        write pid to <box>/cgroup.procs  ->  moved
        write 1 to <box>/cgroup.kill     ->  dead

    So this is how a stray is stopped, and it is the same mechanism that ends a
    run: ``holder._empty_the_box`` and ``empty_box`` above. One box for the
    whole sweep, taken away afterwards.

    A process is moved one at a time and one that will not move is left where
    it is rather than taken for stopped: what is reported is what really went
    into the box, so a sweep that could do nothing says nothing rather than
    claiming a gigabyte it never freed.
    """
    if not pids:
        return 0
    box = service / ("swept-" + str(os.getpid()))
    try:
        box.mkdir(exist_ok=True)
    except OSError:
        return _stop(pids, grace=grace)          # no box to be had: try signals
    moved = 0
    try:
        for pid in pids:
            try:
                (box / "cgroup.procs").write_text(str(pid))
                moved += 1
            except OSError:
                continue          # gone, or not ours to move: left where it is
        if moved:
            empty_box(box)
        return moved
    finally:
        with contextlib.suppress(OSError):
            box.rmdir()


# ---------------------------------------------------------------------------
# The boxes
# ---------------------------------------------------------------------------

def own_cgroup() -> Path | None:
    """The cgroup this process is in, or None where there is none to read."""
    path = _cgroup("self")
    if not path:
        return None
    here = CGROUP_ROOT / path.lstrip("/")
    return here if here.is_dir() else None


def service_root(here: Path | None) -> Path | None:
    """The service's own cgroup, from anywhere inside it.

    ``main`` and ``runs`` are the two rooms ``settle`` makes, and ``run-<id>``
    is one run's box in either layout. Anything else is the service itself, and
    the walk stops there rather than climbing out into ``system.slice``, which
    is somebody else's.
    """
    while here is not None and (here.name in ("main", "runs")
                                or here.name.startswith("run-")):
        here = here.parent
    return here


def the_service_or_none(named: str = "") -> Path | None:
    """The cgroup this reaper may sweep, or None, which means it sweeps nothing.

    Getting this wrong is the one way this file could do real harm, so it says
    no in every case it is not certain.

    **A world in a test is never the machine.** ``one/tests/dev_server.py``
    stands a whole program up in a throwaway folder and points its ``cgroup``
    setting at that folder, which has no ``cpu.stat`` in it, so the processor
    and memory gates read nothing and the program is not told what the rest of
    the machine is doing. The reaper reads the same setting the same way: a
    ``cgroup`` that is said by hand and is not a cgroup means there is nothing
    here to sweep.

    Measured on 22 September 2026, and the reason this function exists: a
    program stood up by ``./e2e.sh serve one_app`` inside a run's own box
    walked up from its own cgroup and found ``/system.slice/one.service``, the
    real one, with thirteen real runs in it and an empty run list of its own.
    A sweep from there would have emptied every one of their boxes. What it
    did instead was print ``<- run is over`` beside all of them in
    ``one processes``, which is how it was caught.

    **A program inside a run's box is never the service either.** The real
    program is started by systemd and is in the service's own cgroup or in the
    ``main`` room of it; it is never underneath a ``run-<id>``. Anything that
    is, is a copy of the program being driven by hand inside somebody else's
    run, and it owns nothing on this machine.
    """
    if named:
        path = Path(named)
        return path if (path / "cpu.stat").exists() else None
    here = own_cgroup()
    if here is None:
        return None
    # **A container's own cgroup is never the service.** In a container with
    # a cgroup namespace of its own - the worker of every Rouh instance's stack
    # - the program sees itself in the root, ``0::/``. That root is read-only
    # there, so no box can be made or emptied, and its pid 1 is the container's
    # init, so being orphaned says nothing: the worker's own start script is an
    # orphan by that test. On a machine run by systemd nothing is ever in the
    # root. The runs there are kept by their holders instead (runprocs.py), and
    # what an ended run left behind by ``sweep_marked``.
    if here == CGROUP_ROOT:
        return None
    for part in here.parts:
        if part.startswith("run-"):
            return None
    return service_root(here)


def boxes(service: Path | None) -> list[Path]:
    """Every run's box, whether or not its run is alive.

    Both places one can be. A box normally sits in the service's own cgroup,
    beside the holder that made it. For about ninety minutes on 22 September
    2026 the service was laid out with the boxes under ``runs/`` instead; that
    layout is gone (see "Why there is no per-run memory ceiling" in ``reaper.py``), and
    this still looks there so that anything left in it is swept rather than
    stranded.
    """
    found: list[Path] = []
    if service is None:
        return found
    root = service.parent if service.name == "main" else service
    for where in (root, root / "runs"):
        try:
            found += [p for p in where.iterdir()
                      if p.is_dir() and p.name.startswith("run-")]
        except OSError:
            continue
    return sorted(found)


def empty_box(box: Path) -> bool:
    """Kill everything in one box and take the folder away. Whether it was there.

    The same two steps as ``holder.Holder._empty_the_box``, from the outside,
    for a box whose holder is not around to empty it.
    """
    try:
        (box / "cgroup.kill").write_text("1")
    except OSError:
        return False
    deadline = time.monotonic() + 1.0
    while True:
        try:
            box.rmdir()
            return True
        except OSError:
            if time.monotonic() >= deadline:
                return True         # killed, even if the folder will not go yet
            time.sleep(0.02)
