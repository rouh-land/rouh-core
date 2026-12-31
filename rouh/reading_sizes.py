"""How many tokens each file of a task comes to, for what a chat reads (`rouh/reading.py`), worked out once.

A file left out is sized as if it were read, and the size kept until the file changes, in memory and on
disk (`_SIZED`, `SIZES_FILE`); many not sized yet are sized together on a few threads (`_presize`). A file
that is read keeps its words beside its size (`_text_of`).
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

from .reading_files import _files, _look, _read, _stat
from .reading_words import html_text, tokens

log = logging.getLogger("rouh.reading")

#: The tokens of a file left out, by (path, its size, when it changed): what a choice would bring in is sized
#: the same whether it is on or off, and a file is read for it once until it changes. Kept on disk too
#: (`SIZES_FILE`), so a restart does not size every file again.
_SIZED: dict[tuple, int] = {}
_SIZED_MOST = 20_000
#: Whether `_SIZED` has been read from disk in this process, and whether it holds anything not written back.
_sized_state = {"loaded": False, "new": False}
_SIZED_LOCK = threading.Lock()

#: Where the sizes are kept between restarts, in Rouh's data folder. Every deploy starts the server again, and
#: a task of 580 pages was read and counted whole again by the first panel after each one: 9.1 s on 3 December
#: 2026, because each file read gives Python's one lock away while a chat turn runs.
SIZES_FILE = "reading-sizes.json"


def _sizes_path() -> Path | None:
    try:
        from .config import config

        return Path(config.data_dir) / SIZES_FILE
    except Exception:  # noqa: BLE001 - kept in memory only
        return None


def _load_sizes() -> None:
    """The sizes kept on disk, into `_SIZED`, once a process. A missing or broken file is no sizes."""
    with _SIZED_LOCK:
        if _sized_state["loaded"]:
            return
        _sized_state["loaded"] = True
        where = _sizes_path()
        if where is None:
            return
        try:
            rows = json.loads(where.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, list) and len(row) == 4 and isinstance(row[3], int):
                _SIZED.setdefault((str(row[0]), row[1], str(row[2])), row[3])


def save_sizes() -> None:
    """Writes the sizes worked out since the last write to disk, one row a file (its newest), when there are any."""
    with _SIZED_LOCK:
        if not _sized_state["new"]:
            return
        _sized_state["new"] = False
        newest: dict[str, list] = {}
        for (path, size, changed), n in _SIZED.items():
            newest.pop(path, None)
            newest[path] = [path, size, changed, n]
        rows = list(newest.values())[-_SIZED_MOST:]
    where = _sizes_path()
    if where is None:
        return
    try:
        from .fileutil import write_atomic

        # Made whole first and written in one piece: a write in many small pieces gives the lock away for each.
        write_atomic(where, json.dumps(rows, separators=(",", ":")))
    except OSError:
        log.warning("the sizes of the task files could not be kept in %s", where, exc_info=True)


def _presize(folders: list[Path]) -> int:
    """Sizes together, on a few threads, the notes and pages of these task folders that have not been sized
    since they last changed, so `_sized` finds them ready; how many it sized.

    One by one, each file read gives Python's one lock away and waits to get it back, several times: behind a
    busy chat turn a task of 560 pages took 15 s to size the first time it was ever looked at (3 December
    2026). On several threads those waits overlap; the words and the count run in C either way."""
    from concurrent.futures import ThreadPoolExecutor

    if not _sized_state["loaded"]:
        _load_sizes()
    todo: list[tuple[tuple, Path, bool]] = []
    for folder in folders:
        if _look(folder) is None:
            continue
        for suffix in (".md", ".html"):
            for p in _files(folder, suffix):
                st = _stat(p)
                key = (str(p), *st) if st is not None else None
                if key is not None and key not in _SIZED:
                    todo.append((key, p, suffix == ".html"))
    if len(todo) < PRESIZE_FROM:
        return 0

    def size(job: tuple[tuple, Path, bool]) -> tuple[tuple, int]:
        key, p, page = job
        raw = _read(p, key[1])
        return key, tokens(html_text(raw) if page else raw)

    with ThreadPoolExecutor(max_workers=PRESIZE_THREADS, thread_name_prefix="reading-size") as pool:
        done = list(pool.map(size, todo))
    with _SIZED_LOCK:
        if len(_SIZED) + len(done) > _SIZED_MOST:
            _SIZED.clear()
        for key, n in done:
            _SIZED[key] = n
        _sized_state["new"] = True
    return len(done)


#: Sized together (`_presize`) from this many files not sized yet, on this many threads.
PRESIZE_FROM = 8
PRESIZE_THREADS = 8


def _sized(path: Path, page: bool = False) -> int:
    """How many tokens a file left out comes to: the same count as when it is read (a page's words, not its
    markup), kept until the file changes, so it is worked out once."""
    st = _stat(path)
    if st is None:
        return 0
    if not _sized_state["loaded"]:
        _load_sizes()
    key = (str(path), *st)
    got = _SIZED.get(key)
    if got is None:
        raw = _read(path, st[0])
        got = tokens(html_text(raw) if page else raw)
        with _SIZED_LOCK:
            if len(_SIZED) > _SIZED_MOST:
                _SIZED.clear()
            _SIZED[key] = got
            _sized_state["new"] = True
    return got


#: A file read whole, as its text and its tokens, by (path, its size, when it changed): read again only once it
#: changes, so a panel looked at twice does not read and count every note and page twice.
_TEXTS: dict[tuple, tuple[str, int]] = {}


def _text_of(path: Path, page: bool) -> tuple[str, int]:
    st = _stat(path)
    if st is None:
        return "", 0
    key = (str(path), *st, page)
    got = _TEXTS.get(key)
    if got is None:
        raw = _read(path, st[0])
        text = html_text(raw) if page else raw
        got = (text, tokens(text))
        if len(_TEXTS) > 400:
            _TEXTS.clear()
        _TEXTS[key] = got
    return got
