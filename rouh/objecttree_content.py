"""The derived content index: for each object, the words in its own files and a
sha256 of each, rebuilt from the disk.

`reindex` builds it, `refresh` builds it again for the objects that have just
changed, `ensure_indexed` builds it the first time, and `drifted` says which
files have changed since.

Part of `objecttree`, which says why the files own the words and this is
throwaway; callers reach every name they use as `objecttree.<name>`.
"""
from __future__ import annotations

import hashlib
import html
import logging
import re
from pathlib import Path

from django.db import DatabaseError

from . import instructions, objects, workspace
from .objecttree_disk import Node, another_repo, read_tree
from .objecttree_map import has_map

log = logging.getLogger("rouh.objecttree")

#: Folders the content index does not read at all. Narrower than
#: `NOT_OBJECTS` (`objecttree_disk`) on purpose: `source-code` holds the
#: scripts that built a page and is worth searching, while `temp` is scratch by definition and `node_modules`
#: is somebody else's code.
NOT_INDEXED = {
    "temp", "node_modules", ".git", ".venv", "venv", "__pycache__",
    ".playwright-mcp",
}

#: What the content index reads. Anything else in a folder - a picture, a PDF,
#: a database - is a file the object has and not words anybody can search.
TEXT_SUFFIXES = {
    ".md", ".markdown", ".txt", ".html", ".htm", ".css", ".js", ".mjs", ".json",
    ".py", ".sh", ".yml", ".yaml", ".toml", ".csv", ".sql", ".svg",
}

#: A file bigger than this is indexed by its hash and the first of its words,
#: rather than whole. A built page with a picture inlined can be megabytes.
TEXT_MAX_BYTES = 1_200_000

#: The markup that is never words anybody searches for.
MARKUP = {".html", ".htm", ".svg"}
_SCRIPTS = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.I | re.S)
_COMMENTS = re.compile(r"<!--.*?-->", re.S)
_TAGS = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s+")


def sha256_of(path: Path) -> tuple[str, int]:
    """The sha256 of a file's bytes, and how many there were."""
    digest = hashlib.sha256()
    size = 0
    with open(path, "rb") as fh:
        while True:
            block = fh.read(1 << 16)
            if not block:
                break
            size += len(block)
            digest.update(block)
    return digest.hexdigest(), size


def words_of(path: Path) -> str:
    """The words in a file, as a person would read them.

    A built page is markup, a style sheet, a script and often a picture
    inlined as base64, and none of that is anything anybody searches for. What
    goes into the index is what the page says: the scripts and styles taken
    out, the tags taken out, the entities turned back into characters. A Markdown
    note or a piece of source goes in as it is, because there every character
    is already something somebody wrote.
    """
    try:
        with open(path, "rb") as fh:
            raw = fh.read(TEXT_MAX_BYTES).decode("utf-8", "replace")
    except OSError:
        return ""
    if path.suffix.lower() not in MARKUP:
        return raw
    text = _COMMENTS.sub(" ", _SCRIPTS.sub(" ", raw))
    return _SPACES.sub(" ", html.unescape(_TAGS.sub(" ", text))).strip()


def files_of(root: Path, node: Node, others: set[str]) -> list[Path]:
    """The files that belong to one object and to no object inside it.

    A task's own notes and its built page are the task's. Its steps' files are
    its steps', and are indexed under them, which is what `others` keeps out.
    """
    folder = root / node.rel
    out: list[Path] = []

    def walk(at: Path) -> None:
        for child in sorted(at.iterdir()):
            if child.is_symlink():
                continue
            if child.is_dir():
                if child.name.startswith(".") or child.name in NOT_INDEXED:
                    continue
                if str(child.relative_to(root)) in others:
                    continue
                walk(child)
            elif child.is_file() and not child.name.startswith("."):
                out.append(child)

    if folder.is_dir() and not another_repo(folder, root):
        walk(folder)
    return out


def reindex(root: str | Path, store: objects.ObjectStore,
            only: str | list[str] | set[str] = "", under: str = "") -> dict:
    """Rebuild the content index from the files on disk.

    Every object's rows are written afresh, so a file that was deleted leaves
    nothing behind and a file that changed moves its hash and its words in the
    same write. `only` narrows it to one object id, or to several: a check of
    somebody's own wants one, and a move that carried a task and its twenty-six
    steps to a different path wants all twenty-seven, because every one of them
    has a different path against every one of its files now. `under` is the
    folder all of those are in, where that is known: only it is read then.
    """
    root = Path(root)
    wanted = {only} if isinstance(only, str) and only else set(only or ())
    tree = read_tree(root, under)
    others = {node.rel for node in tree}
    files = 0
    objects_done = 0
    for node in tree:
        if wanted and node.id not in wanted:
            continue
        rows = []
        for path in files_of(root, node, others - {node.rel}):
            if workspace.is_secret_name(path.name):
                continue
            digest, size = sha256_of(path)
            body = words_of(path) if path.suffix.lower() in TEXT_SUFFIXES else ""
            rows.append({
                "path": str(path.relative_to(root)),
                "sha256": digest,
                "bytes": size,
                "modified": path.stat().st_mtime,
                "body": body,
            })
        store.put_content(node.id, rows)
        files += len(rows)
        objects_done += 1
    return {"objects": objects_done, "files": files}


def refresh(root: str | Path, store: objects.ObjectStore,
            which: list[str] | None = None, under: str = "") -> dict:
    """Rebuild the content index for the objects that have just changed.

    The index is derived and throwaway, and it is also the thing that goes
    stale first: a folder that moved has a different path against every one of
    its files. So a create and a move each end here, with the ids they touched,
    rather than leaving the whole workspace to be rebuilt by somebody later.

    Nothing to refresh is nothing done, and deliberately not the whole
    workspace: `reindex` takes an empty `only` to mean everything, which is
    right for the command and would be a thousand files read by a create that
    happened to touch nothing.
    """
    if not which:
        return {"objects": 0, "files": 0}
    return reindex(root, store, only=which, under=under)


def ensure_indexed(root: str | Path, store: objects.ObjectStore) -> dict | None:
    """Build the derived content index the first time, if nobody ever has.

    The rows and the links take themselves in (`ensure_imported`); the content
    index did not, and so on this server it was empty from the day stage four
    shipped until stage five looked at it: 241 object rows, 238 owner links,
    and **nought files indexed**, because `reindex` is a command and no command
    is run on a server. `drift` said every indexed file still hashed to what
    the index held, which is true of nothing and was the one answer that did
    not read like a gap.

    So it builds itself, once, on the same rule as the import: nothing there
    means it has not been read yet, and reading it is what this does. It is
    skipped in one query the moment any file is indexed, so the cost of asking
    is a `SELECT` on every later call.

    **It is not for a request to call.** Indexing the workspace reads every
    file of every object - thousands of them, hundreds of megabytes - which is
    seconds of work, so it belongs on a thread at start-up and nowhere near a
    page somebody is waiting for. `refresh` is the one a create and a move
    call, and it only ever touches what changed.
    """
    if not has_map(root):
        return None
    try:
        if store.content_counts()[0]:
            # Built, but perhaps before every CLAUDE.md became an AGENTS.md
            # (26 September 2026, `rouh/instructions.py`): then it names files
            # that are not there any more, and search opens nothing. Built
            # again once, the first time Rouh starts after the rename.
            gone = [p for p in store.content_paths_named(instructions.OLD_NAME)
                    if not (Path(root) / p).is_file()]
            if not gone:
                return None
            log.info("the content index names %d %s file(s) that are not there any "
                     "more, so it is being built again", len(gone), instructions.OLD_NAME)
            counts = reindex(root, store)
            log.info("the content index: %s file(s) under %s object(s)",
                     counts["files"], counts["objects"])
            return counts
    except DatabaseError:
        return None
    log.info("the content index is empty, so it is being built from %s", root)
    counts = reindex(root, store)
    log.info("the content index: %s file(s) under %s object(s)",
             counts["files"], counts["objects"])
    return counts


def drifted(root: str | Path, store: objects.ObjectStore) -> list[str]:
    """Files whose bytes no longer match the hash the index holds.

    Which is the whole reason the hash is there: the files own the words, so
    the index is always a moment behind them, and this says by how much.
    """
    root = Path(root)
    out = []
    for node in read_tree(root):
        for row in store.content_of(node.id):
            path = root / row["path"]
            if not path.is_file():
                out.append(f"{row['path']}: indexed, and no longer on disk")
                continue
            digest, _ = sha256_of(path)
            if digest != row["sha256"]:
                out.append(f"{row['path']}: the file has changed since it was indexed")
    return out
