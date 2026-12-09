"""The disk Rouh runs on, watched, and the owner told well before it is full.

Petar, 5 December 2026: Rouh looked dead on his phone, a "Hi" sat on "Sending...", and the
machine's disk had 147 KB left of 454 GB. Nothing had said it was filling. From 17:00 UTC every
write failed ("No space left on device") and the chats he started were kept but never answered.
What filled it was the copies runs made beside their checkouts and never removed, which the one
program now clears by itself (`one/leftovers.py`); this is the other half: the core reads the
disk every few minutes and says it, in plain words, the moment it crosses a line.

- **Low**: less than 15% of the space Rouh can write to is free, or less than 40 GB. One notice,
  on the screen and later the phone, once a day while it stays low.
- **Critical**: less than 5% free, or less than 10 GB. One notice, to the phone at once, every six
  hours while it stays so, because at zero Rouh stops answering.

The reading is the one the orb's ring and server_health use (`machine_load.disk_reading`), so the
three never disagree. The last level said is kept in the data directory, so a restart does not
say it again.
"""
from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

log = logging.getLogger("rouh.disk_watch")

GB = 1024 ** 3
#: Below either of these the disk is low.
LOW_SHARE, LOW_BYTES = 0.15, 40 * GB
#: Below either of these it is critical: at zero every write fails.
CRITICAL_SHARE, CRITICAL_BYTES = 0.05, 10 * GB
#: How long a level stays said before it is said again while it lasts.
AGAIN_S = {"low": 24 * 3600, "critical": 6 * 3600}
#: How often the core reads the disk (`runtime._disk_watch_loop`).
EVERY_S = 5 * 60

ORDER = {"ok": 0, "low": 1, "critical": 2}


def level(reading: dict) -> str:
    """ok, low or critical, for one reading."""
    free = int(reading.get("free_bytes") or 0)
    usable = int(reading.get("used_bytes") or 0) + free
    if usable <= 0:
        return "ok"
    share = free / usable
    if share < CRITICAL_SHARE or free < CRITICAL_BYTES:
        return "critical"
    if share < LOW_SHARE or free < LOW_BYTES:
        return "low"
    return "ok"


def _gb(n: int) -> str:
    return f"{n / GB:.0f} GB" if n >= 10 * GB else f"{n / GB:.1f} GB"


def words(reading: dict, lvl: str) -> tuple[str, str]:
    """The notice's title and body: what to do first, so a card cut short still says it (trial 1140)."""
    free = int(reading.get("free_bytes") or 0)
    usable = int(reading.get("used_bytes") or 0) + free
    left = f"{_gb(free)} of {_gb(usable)} is free"
    tidy = "Your files and chats are never touched."
    if lvl == "critical":
        title = "The server's disk is full" if free < GB else "The server's disk is nearly full"
        return (title, f"Rouh is clearing space by itself now, from old copies of work it has finished. "
                       f"{left}; at zero Rouh stops answering and messages are not sent. {tidy} If this "
                       "warning comes back within the hour, ask Rouh in a chat to free space on the server.")
    return ("The server's disk is filling up",
            f"Nothing is failing yet: {left}. Rouh clears old copies of work it has finished by itself. "
            f"{tidy} If this comes back, ask Rouh in a chat what is taking the space.")


def _path() -> str:
    from .config import config

    return os.path.join(config.data_dir, "disk-watch.json")


def kept() -> dict:
    try:
        with open(_path(), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def keep(state: dict) -> None:
    """Best effort: on a full disk this is exactly what fails, and the notice matters more."""
    try:
        with open(_path() + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(state, fh)
        os.replace(_path() + ".tmp", _path())
    except OSError as exc:
        log.warning("could not keep the disk watch's state: %s", exc)


def due(lvl: str, last: dict, now: float) -> bool:
    """Whether this level is to be said now: worse than the last said, or said long enough ago."""
    if lvl == "ok":
        return False
    was = str(last.get("level") or "ok")
    if ORDER[lvl] > ORDER.get(was, 0):
        return True
    return now - float(last.get("said_at") or 0) >= AGAIN_S[lvl]


async def tick(who, reading: dict | None = None, now: float | None = None) -> dict:
    """Read the disk, and say it when a line is crossed. Returns what was read and done."""
    import asyncio

    from . import machine_load, notices

    now = time.time() if now is None else now
    reading = reading or await asyncio.to_thread(machine_load.disk_reading, "/")
    lvl = level(reading)
    last = await asyncio.to_thread(kept)
    said = False
    if due(lvl, last, now):
        title, body = words(reading, lvl)
        stamp = time.strftime("%Y-%m-%dT%H", time.gmtime(now))
        await notices.phone(f"{title}. {body}", kind="alarm", key=f"disk:{lvl}:{stamp}", who=who,
                            title=title, summary=body, details="", at_once=lvl == "critical")
        log.warning("disk %s: %s", lvl, body)
        said = True
        last = {"level": lvl, "said_at": now}
    elif lvl == "ok" and last.get("level") not in (None, "ok"):
        last = {"level": "ok", "said_at": 0}
    else:
        last = {**last, "level": last.get("level") or "ok"}
    await asyncio.to_thread(keep, {**last, "read_at": now, "free_bytes": reading.get("free_bytes"),
                                   "now": lvl})
    return {"level": lvl, "said": said, "reading": reading}
