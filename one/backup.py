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

But not the work in them that was never saved anywhere else (task 225, gap G4, 9 December 2026): a
run's commits that never landed, its changes never committed, a file it made and never added. For
every git checkout in the home (`checkouts`), what is only there goes in under ``unsaved-work/``,
named by where it was (``runs--b25cc1e3``): ``commits.mbox`` (``git am``), ``uncommitted.patch``
(``git apply``), ``untracked/`` the new files themselves, ``everything.bundle`` for a repository with
nowhere else to be (no remote), and ``about.json`` saying what each is. A checkout whose work all
landed adds nothing, so the part stays a few megabytes, not the 17 GB of checkouts. Brought back, it
is ``~/unsaved-work/`` in the worker's home, to take back by hand: no checkout is made again.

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
#: Where a checkout's unsaved work goes in the part, and how deep in the home a checkout is looked for.
UNSAVED, DEPTH = "unsaved-work", 3
#: Not looked into for checkouts: what is kept whole already, and what holds only programs and caches.
NOT_CHECKOUTS = ("runs/free-chat", "node_modules", ".venv", "venv", "__pycache__", "unsaved-work")
#: A new file larger than this, or a checkout's unsaved work past the second, is named, not carried.
UNTRACKED_FILE_MAX, PER_CHECKOUT_MAX = 20 << 20, 200 << 20
GIT_TIMEOUT = 120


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
        unsaved = _unsaved_into(t, home)
        counts["bytes"] += unsaved["bytes"]
        per[UNSAVED] = unsaved["bytes"]
        about = {"made_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "home": home, "keep": list(KEEP),
                 **counts, "unreadable_first": unreadable[:20], "bytes_by_part": per,
                 "claude_sessions": _sessions(home), "unsaved": unsaved}
        raw = (json.dumps(about, indent=1) + "\n").encode()
        ti = _plain(tarfile.TarInfo(ABOUT))
        ti.size, ti.mode, ti.mtime = len(raw), 0o644, int(time.time())
        import io

        t.addfile(ti, io.BytesIO(raw))
    return about


def checkouts(home: str):
    """Every git checkout in the home, relative to it, up to DEPTH folders down: a folder holding .git
    (a clone's folder, or a worktree's file). Not looked into: hidden folders at the top (sessions,
    caches, programs: kept or made again), NOT_CHECKOUTS, and the inside of a checkout."""
    def walk(rel: str, depth: int):
        full = os.path.join(home, rel) if rel else home
        try:
            entries = sorted(os.scandir(full), key=lambda e: e.name)
        except OSError:
            return
        for e in entries:
            sub = os.path.join(rel, e.name) if rel else e.name
            if not e.is_dir(follow_symlinks=False) or (not rel and e.name.startswith(".")) or e.name == ".git":
                continue
            if any(sub == n or sub.endswith("/" + n) for n in NOT_CHECKOUTS):
                continue
            if os.path.lexists(os.path.join(e.path, ".git")):
                yield sub
            elif depth < DEPTH:
                yield from walk(sub, depth + 1)
    yield from walk("", 1)


def _git(where: str, *args: str, raw: bool = False):
    import subprocess

    r = subprocess.run(["git", "-c", "safe.directory=*", "-c", "core.quotePath=off", "-C", where, *args],
                       capture_output=True, timeout=GIT_TIMEOUT, env={**os.environ, "GIT_TERMINAL_PROMPT": "0",
                                                                      "GIT_OPTIONAL_LOCKS": "0"})
    if r.returncode:
        raise OSError((r.stderr or r.stdout).decode(errors="replace").strip()[-300:] or f"git {args[0]} failed")
    return r.stdout if raw else r.stdout.decode(errors="replace")


def _origin_repo(where: str) -> str:
    """The repository the checkout came from, when it is a folder here (a run's clone of /code): a commit
    that is there by its id is saved, however stale this checkout's idea of it is."""
    try:
        url = _git(where, "remote", "get-url", "origin").strip()
    except OSError:
        return ""
    url = url[len("file://"):] if url.startswith("file://") else url
    return url if url.startswith("/") and os.path.isdir(url) else ""


def unsaved_of(where: str) -> tuple[dict, list[tuple[str, bytes | str]]]:
    """What only this checkout holds: what about.json says, and each file to carry as its name and
    either its bytes or, for a new file, its path. Nothing to carry is ({...}, [])."""
    try:
        head = _git(where, "rev-parse", "--verify", "-q", "HEAD").strip()
    except OSError:
        head = ""                           # a repository with no commit yet: only its files
    try:
        branch = _git(where, "symbolic-ref", "--short", "-q", "HEAD").strip() if head else ""
    except OSError:
        branch = ""                         # on a commit, not a branch (a run's detached checkout)
    about: dict = {"head": head, "branch": branch, "skipped": []}
    files: list[tuple[str, bytes | str]] = []
    room = PER_CHECKOUT_MAX
    remotes = [r for r in _git(where, "for-each-ref", "--format=%(refname:short)", "refs/remotes").split() if r]
    if not head:
        pass
    elif not remotes:
        # Nowhere else to be: the whole repository, while it is small enough.
        size = sum(int(x.split()[-1]) for x in _git(where, "count-objects", "-v").splitlines()
                   if x.startswith(("size:", "size-pack:"))) * 1024
        if size and size <= room:
            import tempfile

            with tempfile.NamedTemporaryFile(suffix=".bundle") as tmp:
                _git(where, "bundle", "create", "-q", tmp.name, "--all")
                files.append(("everything.bundle", open(tmp.name, "rb").read()))
            room -= len(files[-1][1])
            about["everything"] = True
        elif size:
            about["skipped"].append(f"the whole repository ({size >> 20} MB): it has no remote and is too big to carry")
    else:
        up = ""
        for want in ("@{upstream}", "origin/main", "origin/master", f"{remotes[0]}"):
            try:
                _git(where, "rev-parse", "--verify", "-q", want)
                up = want
                break
            except OSError:
                continue
        plus = [ln.split()[1] for ln in _git(where, "cherry", up, "HEAD").splitlines() if ln.startswith("+ ")]
        origin = _origin_repo(where)
        if origin and plus:
            plus = [c for c in plus if not _in_repo(origin, c)]
        about.update(upstream=up, origin=origin or "")
        if plus:
            mbox = b"".join(_git(where, "format-patch", "--stdout", "--binary", "-1", c, raw=True) for c in plus)
            if len(mbox) <= room:
                files.append(("commits.mbox", mbox))
                room -= len(mbox)
            else:
                about["skipped"].append(f"{len(plus)} commit(s), {len(mbox) >> 20} MB")
        about["commits"] = len(plus)
    if head:
        diff = _git(where, "diff", "--binary", "HEAD", raw=True)
        if diff and len(diff) <= room:
            files.append(("uncommitted.patch", diff))
            room -= len(diff)
        elif diff:
            about["skipped"].append(f"the uncommitted changes, {len(diff) >> 20} MB")
        about["uncommitted"] = len([x for x in _git(where, "diff", "--name-only", "HEAD").splitlines() if x])
    new = [x for x in _git(where, "ls-files", "--others", "--exclude-standard", "-z").split("\0") if x]
    about["untracked"] = 0
    for rel in new:
        full = os.path.join(where, rel)
        try:
            size = os.lstat(full).st_size
        except OSError:
            continue
        if not os.path.isfile(full) or os.path.islink(full):
            continue
        if size > UNTRACKED_FILE_MAX or size > room:
            about["skipped"].append(f"{rel} ({size >> 10} KB)")
            continue
        files.append((f"untracked/{rel}", full))
        room -= size
        about["untracked"] += 1
    about["skipped"] = about["skipped"][:50]
    return about, files


def _in_repo(repo: str, commit: str) -> bool:
    import subprocess

    git_dir = os.path.join(repo, ".git") if os.path.isdir(os.path.join(repo, ".git")) else repo
    return subprocess.run(["git", "-c", "safe.directory=*", "--git-dir", git_dir, "cat-file", "-e", commit + "^{commit}"],
                          capture_output=True, timeout=GIT_TIMEOUT).returncode == 0


def _unsaved_into(t: tarfile.TarFile, home: str) -> dict:
    """Each checkout's unsaved work into the part under UNSAVED; what was carried, said."""
    import io

    said: dict = {"checkouts": 0, "with_work": 0, "bytes": 0, "where": [], "failed": []}
    for rel in checkouts(home):
        said["checkouts"] += 1
        where = os.path.join(home, rel)
        try:
            about, files = unsaved_of(where)
        except (OSError, ValueError) as e:
            said["failed"].append(f"{rel}: {e}"[:200])
            continue
        except Exception as e:  # noqa: BLE001 - a git that timed out: said, and the copy goes on
            said["failed"].append(f"{rel}: {type(e).__name__}"[:200])
            continue
        if not files:
            continue
        slug = rel.replace("/", "--")
        about = {"path": rel, **about,
                 "how": "git am commits.mbox; git apply uncommitted.patch; untracked/ holds the new files as they were; "
                        "git clone everything.bundle for a repository with no remote"}
        n = 0
        for name, src in [("about.json", (json.dumps(about, indent=1) + "\n").encode()), *files]:
            arc = f"{TOP}/{UNSAVED}/{slug}/{name}"
            if isinstance(src, bytes):
                ti = _plain(tarfile.TarInfo(arc))
                ti.size, ti.mode, ti.mtime = len(src), 0o600, int(time.time())
                t.addfile(ti, io.BytesIO(src))
                n += len(src)
                continue
            try:
                with open(src, "rb") as fh:
                    ti = _plain(t.gettarinfo(arcname=arc, fileobj=fh))
                    ti.size = os.fstat(fh.fileno()).st_size
                    t.addfile(ti, _Exact(fh, ti.size))
                    n += ti.size
            except OSError:
                continue
        said["with_work"] += 1
        said["bytes"] += n
        said["where"].append(rel)
    said["where"], said["failed"] = said["where"][:200], said["failed"][:50]
    return said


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
