"""The files of a task's folder, for what a chat reads (`rouh/reading.py`): found in one look, then read.

One call to `find` sees a task's folder and every step's folder in it (`_scan`), kept a moment so one panel
looks once. Which files are notes, pages or others (`_files`), when each changed (`_stat`), and its words
(`_read`).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .reading_words import MOST_FILES, READ_MOST

#: "Other files in the folder": the text files of a task's folder that are neither notes nor pages.
OTHER_SUFFIXES = (".txt", ".csv", ".tsv", ".json", ".yml", ".yaml", ".toml", ".ini", ".xml", ".py", ".js",
                  ".mjs", ".ts", ".css", ".sql", ".sh", ".log", ".tex", ".rst")


#: Folders never read, wherever they are: scratch, pictures and libraries (a step's own folder is a subtask's).
_NEVER = frozenset({"temp", "node_modules", "images"})

#: How long one look at a task's folder is trusted, in seconds: the passes of one panel (notes, pages, other
#: files, every subtask) share it, and the next panel looks again.
_FRESH = 2.0


@dataclass
class _Scan:
    """One look at a task's folder and every folder under it but the ones never read (`_NEVER`, hidden)."""

    root: str
    #: Every file found, by its whole path: (its size, when it changed), the key a file's size is kept by.
    files: dict[str, tuple]
    #: Each folder found that is a task's own, the top one or a step's, and its own files by name: those
    #: not inside a step's folder below it.
    homes: dict[str, list[Path]]
    #: Every folder found, the top one included.
    dirs: set[str]


#: The latest look at each task's folder, by the folder: (when, what was found).
_SCANS: dict[str, tuple[float, _Scan]] = {}


def _find(folder: str) -> list[tuple[str, str, int, str]] | None:
    """Everything under a folder but what is never read, as (kind "d", "f" or "l", its path from the folder, its
    size, when it changed), in one call to `find`; None when `find` cannot be used here.

    One call and not a walk in Python, because each call to the disk gives Python's one lock away: on 29
    November 2026 the panel for task 122 (45 folders, 600 files) made about 1,250 of them, and while a chat
    turn was running each one waited about 5 ms to get the lock back, which was the 11.4 s the screen
    reported."""
    import subprocess

    never = []
    for name in sorted(_NEVER) + [".*"]:
        never += ["-name", name, "-o"]
    cmd = ["find", folder, "-mindepth", "1", "(", "-type", "d", "(", *never[:-1], ")", "-prune", ")",
           "-o", "-type", "d", "-printf", "d 0 0 %P\\0", "-o", "-printf", "%y %s %T@ %P\\0"]
    try:
        done = subprocess.run(cmd, capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode not in (0, 1) or (done.returncode and not done.stdout):
        return None
    out = []
    for row in done.stdout.split(b"\0"):
        if not row:
            continue
        bits = row.decode("utf-8", "surrogateescape").split(" ", 3)
        if len(bits) != 4:
            return None
        try:
            out.append((bits[0], bits[3], int(bits[1]), _ns(bits[2])))
        except ValueError:
            return None
    return out


def _ns(seconds: str) -> str:
    """When a file changed, as `find` says it ("1796340300.1322885000", seconds), in the nanoseconds the disk's
    own `st_mtime_ns` says, so a file's key is the same whichever of the two looked. Written two ways, a file
    looked at once by each was read and counted again, every time (3 December 2026)."""
    whole, _dot, part = seconds.partition(".")
    if not whole.lstrip("-").isdigit() or (part and not part.isdigit()):
        raise ValueError(seconds)
    return str(int(whole) * 1_000_000_000 + int((part + "000000000")[:9]))


def _walked(folder: str) -> list[tuple[str, str, int, str]]:
    """What `_find` says, from a walk in Python, for a machine without `find`."""
    import os

    out = []
    for here, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not (d.startswith(".") or d in _NEVER)]
        rel = os.path.relpath(here, folder)
        rel = "" if rel == "." else rel + "/"
        for d in dirs:
            out.append(("d", rel + d, 0, "0"))
        for name in files:
            try:
                st = os.lstat(os.path.join(here, name))
            except OSError:
                continue
            import stat as stat_mod

            kind = "l" if stat_mod.S_ISLNK(st.st_mode) else "f" if stat_mod.S_ISREG(st.st_mode) else "?"
            out.append((kind, rel + name, st.st_size, str(st.st_mtime_ns)))
    return out


def _scan(folder: Path) -> _Scan | None:
    """A look at a task's folder (`_Scan`), kept `_FRESH` seconds; None when there is no such folder."""
    import os
    import time

    from . import subtasknotes

    key = str(folder)
    panel = _panel_scans()
    if panel is not None and key in panel:
        return panel[key]
    held = _SCANS.get(key)
    if held and time.monotonic() - held[0] < _FRESH:
        if panel is not None:
            panel[key] = held[1]
        return held[1]
    if not os.path.isdir(key):
        return None
    found = _find(key)
    if found is None:
        found = _walked(key)
    files: dict[str, tuple] = {}
    homes: dict[str, list[Path]] = {key: []}
    dirs = {key}
    for kind, rel, size, changed in found:
        parts = rel.split("/")
        if kind == "d":
            dirs.add(os.path.join(key, rel))
            if subtasknotes.step_of_folder(parts[-1]):
                homes.setdefault(os.path.join(key, rel), [])
            continue
        whole = os.path.join(key, rel)
        if kind == "l":
            # A link is a file when what it points at is one, and it is sized by that.
            try:
                st = os.stat(whole)
            except OSError:
                continue
            import stat as stat_mod

            if not stat_mod.S_ISREG(st.st_mode):
                continue
            size, changed = st.st_size, str(st.st_mtime_ns)
        elif kind != "f":
            continue
        files[whole] = (size, changed)
        # Its home is the nearest step folder above it, else the task's own.
        home = key
        for i in range(len(parts) - 1, 0, -1):
            if subtasknotes.step_of_folder(parts[i - 1]):
                home = os.path.join(key, *parts[:i])
                break
        homes.setdefault(home, []).append(Path(whole))
    for got in homes.values():
        got.sort()
    scan = _Scan(root=key, files=files, homes=homes, dirs=dirs)
    if len(_SCANS) > 200:
        _SCANS.clear()
    _SCANS[key] = (time.monotonic(), scan)
    if panel is not None:
        panel[key] = scan
    return scan


def _panel_scans() -> dict | None:
    """The looks taken by the panel being worked out now (`objects.holding`, which `view` is inside), by folder:
    one look serves the whole of one panel, however long it takes. Behind a busy chat turn a panel can take
    longer than `_FRESH`, and a look that went stale half way through was taken again, and every file under it
    looked at again, one call to the disk each (3 December 2026). None outside a panel."""
    from . import objects

    return objects.held(("reading", "scans"), dict) if objects.holding_now() else None


def _fresh_scans() -> list[_Scan]:
    import time

    now = time.monotonic()
    got = [scan for at, scan in _SCANS.values() if now - at < _FRESH]
    panel = _panel_scans()
    if panel:
        got += [scan for scan in panel.values() if not any(scan is g for g in got)]
    return got


def _look(folder: Path) -> tuple[_Scan, list[Path]] | None:
    """(the look that covers this task's folder, the folder's own files by name), or None when there is no such
    folder. A step's folder inside a task's just looked at is answered from that look."""
    key = str(folder)
    for scan in _fresh_scans():
        if key != scan.root and key in scan.homes and key.startswith(scan.root + "/"):
            return scan, scan.homes[key]
    scan = _scan(folder)
    return (scan, scan.homes[scan.root]) if scan is not None else None


def _stat(path: Path) -> tuple | None:
    """(size, when it changed) of a file, from a look just taken when there is one, else from the disk."""
    key = str(path)
    for scan in _fresh_scans():
        if key in scan.files:
            return scan.files[key]
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_size, str(st.st_mtime_ns)


def _files(folder: Path, suffixes) -> list[Path]:
    """The files of these kinds in a task's own folder and its own subfolders that are not steps, by name."""
    if isinstance(suffixes, str):
        suffixes = (suffixes,)
    seen = _look(folder)
    if seen is None:
        return []
    out: list[Path] = []
    top = str(folder)
    for p in seen[1]:
        if p.suffix.lower() not in suffixes or p.name.startswith("."):
            continue
        if p.name.upper() == "AGENTS.MD" and str(p.parent) == top:
            continue
        out.append(p)
        if len(out) >= MOST_FILES:
            break
    return out


def _has(folder: Path, name: str) -> bool:
    """Whether a task's folder has this file of its own, from the look at it."""
    seen = _look(folder)
    return seen is not None and str(folder / name) in seen[0].files


def _read(path: Path, size: int | None = None) -> str:
    try:
        if (path.stat().st_size if size is None else size) > READ_MOST:
            with path.open("r", encoding="utf-8", errors="replace") as f:
                return f.read(READ_MOST)
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
