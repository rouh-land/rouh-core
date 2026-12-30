"""The phone address's state, kept in the data folder: one JSON file, ``relay/state.json``.

`read` gives it, read again only when the file changed, and `_change` writes some of it, under the one
lock (`_LOCK`) everything of the relay's shares. The passes in it are sealed (`_box`, `_open`).
`rouh/relay.py` says what the phone address is.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading

_LOCK = threading.RLock()


def folder() -> str:
    from .config import config

    path = os.path.join(config.data_dir, "relay")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def _state_file() -> str:
    return os.path.join(relay.folder(), "state.json")


_READ: dict = {"at": None, "held": {}}


def _stamp(st: os.stat_result) -> tuple:
    return st.st_ino, st.st_mtime_ns, st.st_size


def read() -> dict:
    """The state, read again only when the file changed: every request asks `through`.

    The time alone does not say so. Before Linux 6.13 (Rouh for Mac's own Linux is 6.8) two writes
    a few milliseconds apart get the same time, so the second was not seen here, and the next
    `_change` wrote the older state back over it. On 23 December 2026 that lost a Mac's name just
    chosen: rouh.land had given it, and the Rouh waited for nothing. So this process keeps what it
    wrote itself (`_write`), and tells files apart by their inode and size too."""
    path = relay._state_file()
    try:
        if relay._READ["at"] == relay._stamp(os.stat(path)):
            return dict(relay._READ["held"])
        # Under the lock, so an older state is never kept here over one just written.
        with relay._LOCK:
            with open(path, encoding="utf-8") as fh:
                at = relay._stamp(os.fstat(fh.fileno()))
                held = json.load(fh)
            held = held if isinstance(held, dict) else {}
            relay._READ.update(at=at, held=held)
            return dict(held)
    except (OSError, ValueError):
        return {}


def _write(held: dict) -> None:
    path = relay._state_file()
    fd, tmp = tempfile.mkstemp(prefix=".state.", dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(held, fh, indent=1, sort_keys=True)
    os.chmod(tmp, 0o600)
    at = relay._stamp(os.stat(tmp))
    os.replace(tmp, path)
    relay._READ.update(at=at, held=dict(held))


def _change(**changes) -> dict:
    with relay._LOCK:
        held = relay.read()
        for k, v in changes.items():
            if v is None:
                held.pop(k, None)
            else:
                held[k] = v
        relay._write(held)
        return held


def _box():
    from .encryption import box

    return box()


def _open(held: dict, key: str) -> str:
    sealed = held.get(key) or ""
    return relay._box().open_(sealed) if sealed else ""


# Imported last: `relay` imports this module at its own bottom, so either loads first. Every name of the
# relay's is read there at the moment of use, so one set on `relay` is the one used here.
from . import relay  # noqa: E402
