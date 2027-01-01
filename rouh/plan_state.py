"""What this Rouh last knew of its owner's own Claude and ChatGPT plans, kept over a restart, and how much of each
is left for work nobody waits for.

Petar, 28 December 2026 (task 182), of `code_adapt` leaving the per-use API: "And check if there is anything else
still running on API calls that should be on the subscription." Two things were found.

**Not known was taken for not signed in.** Whether Claude Code is on a plan is asked of the worker, and right after
Rouh starts, or while the worker is busy or starting again itself, nothing answers. Every reader of that answer then
fell back to the per-use API: seven turns of chats that run on Claude Code were paid for between 24 and 26 December
($3.02), the owner's own messages among them, each starting 10 to 17 seconds late, which is that question's own time
limit. So the last answer is kept here (`keep`, `last`) in a small file of the data folder, and an answer that cannot
be had is the last one there was. Only a worker that never answered at all is still "not known".

**Memory's reading holds off before the owner feels it.** Reading what comes in is the most calls Rouh makes, so it
goes on a plan only while there is room (`room`): the share of each window already used, as the provider says it, asked
at most every `FRESH` seconds, and past `HOLD` it waits until the window is new again. A Claude sign-in that lasts a
year may not read its limits, but every answer Claude Code gives says how full the plan is (`heard`).
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path

log = logging.getLogger("rouh.plan_state")

CLAUDE, CODEX = "claude", "codex"
#: How full a plan's window may be, in percent, before memory's reading leaves the rest to its owner. Lower on the
#: Claude plan: chats and jobs run there, and a reading on it is a larger share than one of Luna's on ChatGPT.
HOLD = {CLAUDE: 60.0, CODEX: 75.0}
#: How long one reading of a plan's limits holds, in seconds.
FRESH = 600.0

_LOCK = threading.RLock()
#: What the file says, read once: {name: bool}
_LAST: dict | None = None
#: provider -> {"at": monotonic, "windows": [(percent used, when it is new again)], "asked": monotonic}
_ROOM: dict[str, dict] = {}


def _path() -> Path:
    from .config import config

    return Path(config.data_dir) / "plan_state.json"


def _read() -> dict:
    global _LAST
    with _LOCK:
        if _LAST is None:
            try:
                got = json.loads(_path().read_text(encoding="utf-8"))
                _LAST = got if isinstance(got, dict) else {}
            except (OSError, ValueError):
                _LAST = {}
        return _LAST


def last(name: str) -> bool | None:
    """The last answer there was, before this start of Rouh too; None when there never was one."""
    got = _read().get(name)
    return got if isinstance(got, bool) else None


def keep(name: str, value: bool | None) -> None:
    """Writes an answer down. Never raises, and never a "not known"."""
    if not isinstance(value, bool):
        return
    with _LOCK:
        known = _read()
        if known.get(name) is value:
            return
        known[name] = value
        try:
            path = _path()
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(known), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            log.warning("what is known of the plans could not be kept", exc_info=True)


def silent(status: dict) -> bool:
    """Whether a status of Claude Code's sign-in is no answer: it is installed, and said nothing of a sign-in
    (`claude auth status` took too long on a busy worker). That is not known, never "not signed in"."""
    return bool(status.get("installed")) and "signed_in" not in status


# --- how much of a plan is left --------------------------------------------------------------------

def heard(provider: str, used_percent, resets_at=0) -> None:
    """How full a plan is, as one of its answers just said (`one/claude_ask.py`)."""
    try:
        used, resets = float(used_percent), float(resets_at or 0)
    except (TypeError, ValueError):
        return
    with _LOCK:
        _ROOM[provider] = {**_ROOM.get(provider, {}), "at": time.monotonic(), "windows": [(used, resets)]}


async def look(provider: str) -> None:
    """Asks the worker how full a plan is, at most once every `FRESH` seconds. Never raises: not known changes
    nothing."""
    now = time.monotonic()
    with _LOCK:
        got = _ROOM.setdefault(provider, {})
        if (got.get("asked") and now - got["asked"] < FRESH) or (got.get("at") and now - got["at"] < FRESH):
            return
        got["asked"] = now
    from .one_client import OneClient

    try:
        said = await OneClient(timeout=30).ask(f"{provider}_signin", do="limits")
    except Exception as exc:  # noqa: BLE001 - not known
        log.debug("how full the %s plan is could not be asked: %s", provider, exc)
        return
    windows = [(float(w["used_percent"]), float(w.get("resets_at") or 0))
               for w in (said.get("primary"), said.get("secondary"))
               if isinstance(w, dict) and isinstance(w.get("used_percent"), (int, float))]
    if windows:
        with _LOCK:
            _ROOM[provider].update(at=time.monotonic(), windows=windows)


def room(provider: str, spare: float = 0.0) -> str:
    """"" while work nobody waits for may use this plan, else why it holds off. A window that is new again since
    counts for nothing, and a plan that says nothing of its limits has room (`ai._plan_room` still counts). `spare`
    holds off that many points earlier, for work that waits behind the rest of it (`synapse/reread.py`)."""
    with _LOCK:
        windows = list(_ROOM.get(provider, {}).get("windows") or [])
    now, most = time.time(), HOLD[provider] - spare
    for used, resets in windows:
        if used >= most and (not resets or resets > now):
            name = "Claude" if provider == CLAUDE else "ChatGPT"
            return f"{used:.0f}% of your {name} plan is used, and memory stops at {most:.0f}% to leave the rest to you"
    return ""


def full_until(provider: str) -> float:
    """Until when a plan is used up, as its last answer said, or 0: for work that is never paid for on top of it. A
    plan that did not say when it is new again is asked once more after an hour."""
    with _LOCK:
        got = dict(_ROOM.get(provider, {}))
    now, heard_ago = time.time(), time.monotonic() - float(got.get("at") or 0)
    return max([resets or now - heard_ago + 3600 for used, resets in got.get("windows") or []
                if used >= 100 and (resets > now or (not resets and heard_ago < 3600))], default=0.0)


def room_again(provider: str) -> float:
    """When the windows that hold memory off are all new again, or 0 when nothing holds it off or one does not say."""
    with _LOCK:
        windows = list(_ROOM.get(provider, {}).get("windows") or [])
    now = time.time()
    held = [resets for used, resets in windows if used >= HOLD[provider] and (not resets or resets > now)]
    return max(held) if held and all(held) else 0.0


__all__ = ["CLAUDE", "CODEX", "FRESH", "HOLD", "full_until", "heard", "keep", "last", "look", "room", "room_again", "silent"]
