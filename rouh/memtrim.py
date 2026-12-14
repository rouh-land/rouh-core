"""Memory the server has finished with goes back to the machine.

On 14 December 2026 the owner found the server holding 9.9 GB after five idle
hours, with nothing running. Calling glibc's `malloc_trim(0)` in that very
process brought it down to 0.76 GB at once: it was not live data, it was memory
Python had freed and glibc kept. Every Python object bigger than 512 bytes (a
mail's text, a page, a model's answer, a JSON body) comes from glibc's malloc,
and glibc gives each thread that allocates its own pool of 64 MB heaps, up to
eight per core. The server hands its work to threads all day
(`asyncio.to_thread`, `rouh/dbwork.py`), so on a machine of 16 cores it held
about 110 such heaps, and a heap only shrinks from its top: one small object
left near the end keeps the whole of the freed space under it.

Two things stop that, and both are needed:

- `deploy/run-server.sh` starts the server with `MALLOC_ARENA_MAX=2`, so the
  threads share two pools instead of one each, and freed space is reused.
- `start` here gives back, every `EVERY` seconds, the free pages inside every
  pool (`malloc_trim(0)`, which hands back whole free pages anywhere in a heap,
  not only at its top), so an idle server comes back down after a busy hour.

Where there is no glibc (a Mac, musl) there is nothing to call and nothing is
done. `trim` says how much the resident size fell, for the log.
"""
from __future__ import annotations

import asyncio
import ctypes
import ctypes.util
import logging
import os

log = logging.getLogger(__name__)

#: How often the free pages are given back, in seconds. Each call takes a few
#: milliseconds on a small heap and about half a second on a swollen one, and is
#: made on a thread of its own, so the event loop never waits for it.
EVERY = float(os.environ.get("ROUH_MEMTRIM_EVERY", "120"))

#: A fall smaller than this is not worth a line in the log.
SAY_FROM = 64 * 1024 * 1024

_LIBC = None
_TASK: list[asyncio.Task] = []


def _libc():
    global _LIBC
    if _LIBC is None:
        try:
            lib = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6")
            lib.malloc_trim.argtypes = [ctypes.c_size_t]
            lib.malloc_trim.restype = ctypes.c_int
            _LIBC = lib
        except (OSError, AttributeError):
            _LIBC = False
    return _LIBC or None


def resident() -> int:
    """This process's resident memory, in bytes, or 0 where /proc cannot say."""
    try:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError):
        return 0


def trim() -> int:
    """Give glibc's free pages back to the machine; the bytes the resident size fell by."""
    lib = _libc()
    if lib is None:
        return 0
    before = resident()
    lib.malloc_trim(0)
    return max(0, before - resident())


async def _beat() -> None:
    while True:
        await asyncio.sleep(EVERY)
        try:
            fell = await asyncio.to_thread(trim)
        except Exception:  # noqa: BLE001 - the next beat tries again
            log.exception("free memory could not be given back")
            continue
        if fell >= SAY_FROM:
            log.info("gave %d MB of freed memory back; resident now %d MB",
                     fell >> 20, resident() >> 20)


def start() -> None:
    """Start the beat, once, on the running loop. Nothing where there is no glibc."""
    if _TASK or _libc() is None or EVERY <= 0:
        return
    _TASK.append(asyncio.get_running_loop().create_task(_beat()))
