"""The worker's part of a copy of Rouh: what lives only in the worker and a restored Rouh needs to
carry its chats and runs on.

Petar, 9 December 2026 (chat "M.2 Drive Migration"): "we have to modify the backup to include those
things", his chat histories and his files. The copy of a Rouh (`rouh/bundle.py`) is made by the
core, which holds the database, the keys and the data, but in the containers (deploy/stack/
compose.yml) the worker's home is a volume of the worker's own that the core never mounts. Until
that day a copy carried none of it, so a Rouh brought back from one had every chat's words in its
database but none of the Claude Code sessions behind them, and could not carry one on.

So the core asks the one program for this part, as a tar stream, at ``/one/backup``
(`one.web.backup`), and puts it in the bundle under ``rouh-bundle/worker/``. Only Rouh's own page's
device (``/run/one/browser.json``), from outside every run, may ask, and Rouh never passes the
address on to a browser (`rouh/onebridge.py`).

What goes in is a list of what to keep, never the whole home, so a cache or a checkout added one
day does not make every copy bigger by itself. Each entry is a path under the home; `LEAVE` is
what is left out inside one:

- ``.claude/`` with ``.claude.json``: Claude Code's sessions (``projects/``, every chat's and run's
  transcript, and the runs' memory), its history, settings, skills and its sign-in;
- ``.codex/``: Codex's sessions, its state and its sign-in;
- ``one-data/``: the one program's list, its runs' screens, the free chats' prompts and every
  person's own Claude Code folder (``free-chat/users``);
- ``runs/free-chat/``: each free chat's own folder, what its session made;
- ``.ssh/`` and ``.gitconfig``: the worker's own keys to the machines it reaches, and who it commits as.

Left out: caches, logs and telemetry, the programs themselves (``.local``), run checkouts
(``runs/`` but free chats), the workspace's clones and worktrees (``workspace``, ``spaces``), all of
which are made again. Sockets and other special files are never in a tar.

Only the standard library: it runs in the one program's own process.
"""
from __future__ import annotations

import fnmatch
import json
import os
import tarfile
import time
from typing import BinaryIO

#: The tar's own top folder; the core files it under rouh-bundle/worker/.
TOP = "home"
#: What is kept, each a path under the worker's home.
KEEP = (".claude", ".claude.json", ".codex", "one-data", "runs/free-chat", ".ssh", ".gitconfig")
#: Left out inside what is kept: patterns on the path under the home.
LEAVE = (
    ".claude/cache", ".claude/telemetry", ".claude/shell-snapshots", ".claude/session-env",
    ".claude/sessions", ".claude/statsig", ".claude/debug", ".claude/downloads", ".claude/plugins",
    ".claude/ide", ".claude/local",
    ".codex/cache", ".codex/log", ".codex/tmp", ".codex/plugins", ".codex/shell_snapshots",
    ".codex/models_cache.json", ".codex/logs_*.sqlite*",
    "one-data/free-chat/users/*/claude/cache", "one-data/free-chat/users/*/claude/telemetry",
    "one-data/free-chat/users/*/claude/shell-snapshots", "one-data/free-chat/users/*/claude/session-env",
    "one-data/free-chat/users/*/claude/statsig", "one-data/free-chat/users/*/claude/plugins",
    "runs/free-chat/*/*/node_modules", "runs/free-chat/*/*/.venv",
)
#: Written last in the tar: what is in it.
ABOUT = f"{TOP}/worker.json"


def _left(rel: str) -> bool:
    return any(fnmatch.fnmatch(rel, pat) for pat in LEAVE)


def _plain(ti: tarfile.TarInfo) -> tarfile.TarInfo:
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = ""
    return ti


def paths(home: str):
    """Each path to put in, relative to home, parents before what is in them; regular files,
    folders and links only."""
    for keep in KEEP:
        full = os.path.join(home, keep)
        if not os.path.lexists(full) or _left(keep):
            continue
        if os.path.islink(full) or not os.path.isdir(full):
            yield keep
            continue
        yield keep
        for here, dirs, names in os.walk(full):
            rel_here = os.path.relpath(here, home)
            keep_dirs = []
            for d in sorted(dirs):
                rel = os.path.join(rel_here, d)
                if _left(rel):
                    continue
                yield rel
                if not os.path.islink(os.path.join(here, d)):
                    keep_dirs.append(d)
            dirs[:] = keep_dirs
            for n in sorted(names):
                rel = os.path.join(rel_here, n)
                if not _left(rel):
                    yield rel


def write(out: BinaryIO, home: str | None = None) -> dict:
    """The worker's part as a tar stream into out; gives back what its worker.json says."""
    home = home or os.path.expanduser("~")
    counts = {"files": 0, "folders": 0, "links": 0, "bytes": 0, "unreadable": 0}
    unreadable: list[str] = []
    per: dict[str, int] = {}
    with tarfile.open(fileobj=out, mode="w|", format=tarfile.PAX_FORMAT) as t:
        for rel in paths(home):
            full = os.path.join(home, rel)
            try:
                ti = t.gettarinfo(full, arcname=f"{TOP}/{rel}")
            except OSError:
                continue  # gone while the copy was made
            if ti is None or not (ti.isfile() or ti.isdir() or ti.issym() or ti.islnk()):
                continue  # a socket, a pipe: nothing to carry
            _plain(ti)
            if ti.isfile():
                try:
                    with open(full, "rb") as fh:
                        # The size as it is now: a file still being written (a session's
                        # transcript) is copied as far as it had got.
                        ti.size = os.fstat(fh.fileno()).st_size
                        t.addfile(ti, _Exact(fh, ti.size))
                except PermissionError:
                    counts["unreadable"] += 1
                    unreadable.append(rel)
                    continue
                except FileNotFoundError:
                    continue
                counts["files"] += 1
                counts["bytes"] += ti.size
                top = rel.split("/", 1)[0] if not rel.startswith("runs/") else "runs/free-chat"
                per[top] = per.get(top, 0) + ti.size
            else:
                if ti.islnk():
                    ti.linkname = f"{TOP}/{ti.linkname}" if not ti.linkname.startswith(TOP + "/") else ti.linkname
                t.addfile(ti)
                counts["folders" if ti.isdir() else "links"] += 1
        about = {"made_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "home": home, "keep": list(KEEP),
                 **counts, "unreadable_first": unreadable[:20], "bytes_by_part": per,
                 "claude_sessions": _sessions(home)}
        raw = (json.dumps(about, indent=1) + "\n").encode()
        ti = _plain(tarfile.TarInfo(ABOUT))
        ti.size, ti.mode, ti.mtime = len(raw), 0o644, int(time.time())
        import io

        t.addfile(ti, io.BytesIO(raw))
    return about


def _sessions(home: str) -> int:
    """How many Claude Code sessions are in the part: what a person reads as "chat histories"."""
    root = os.path.join(home, ".claude", "projects")
    n = 0
    try:
        for d in os.scandir(root):
            if d.is_dir(follow_symlinks=False):
                n += sum(1 for f in os.scandir(d.path) if f.name.endswith(".jsonl"))
    except OSError:
        pass
    return n


class _Exact:
    """A file read as exactly `size` bytes: cut at the size taken, padded with nothing if it
    shrank (tarfile would otherwise refuse a file that changed under it)."""

    def __init__(self, fh, size: int):
        self.fh, self.left = fh, size

    def read(self, n: int = -1) -> bytes:
        if self.left <= 0:
            return b""
        n = self.left if n is None or n < 0 else min(n, self.left)
        got = self.fh.read(n)
        if len(got) < n:
            got += b"\0" * (n - len(got))
        self.left -= len(got)
        return got
