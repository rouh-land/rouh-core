"""Synapse Master: the one dataset Rouh itself reads and writes, for each person.

Petar, 4 October 2026, by voice: "Let's duplicate the people set, call it Synapse Master and let's
ingest all tasks into it. And hook it up to Rouh. Rouh needs to have the tools to operate it and
use it." So:

- **Its own people.** The first Master was a copy of the person's people set, made that night; the
  people set is gone since, and `make` now makes an empty one with only its owner in it. It is marked
  the person's master (`synapse.dataset.master`, one per person, migration 0079) and keeps its own
  people, who are Rouh's contacts (`contacts.py`).
- **Every task in it.** `sync_tasks` stores each of Rouh's tasks (the `task` rows, archived and done
  ones too) as one item of kind task: its number, title, status, project, its summary (both the
  row's, which is the only place they are kept, and what `_tasks.md` is generated from), the
  step's ask and outcome from its meta, keyed by the task's id, readable by its owner. Its notes are not in it:
  they are the task's own files, each an item attached to it (Petar, 23 November 2026, step 182-15: a task's
  item held all its notes again, so every change to a note was read twice).
  A task whose text has not changed is left alone; one that changed is stored again, which is an
  edit (its old version is kept and its links checked again). The worker runs it every ten minutes
  (`worker`), so new tasks and new notes reach Master by themselves.
- **Whatever is inside a task** (Petar, the same night: "By all tasks I mean all md files, chats and
  html files and whatever is inside"). `sync_files` stores every file in the workspace as an item of
  its own, attached to the task whose folder holds it (the deepest task folder): text
  files as they are, pages, PDFs and office files read by Rouh's own extractor, pictures and other
  binaries as a file described by its name, type and size, filed by that name and path with no model call
  (`ingest.filed_by_name`). Print copies, page sources and code are filed by name the same way (`by_name_only`,
  step 182-35); a picture is then described by Synapse's eyes and found by that description. Logs, data files, the nightly runs' ledgers and `_tasks.md` are left out
  (`left_out`): they change every night and say nothing a task, its notes or its pages do not. `sync_chats`
  stores every chat attached to the task that owns it (or the one the chat it was forked from belongs to),
  and only its new part as it grows (`_chat_new_part`), and `sync_cards` every card a task or a chat owns.
  A file is read again only when its size or time changed, and then only once it has been left alone for
  `QUIET_HOURS` (task 182, step 182-36), so a file being written over and over is read once it rests, not on
  every sync; one that is gone, or left out, is deleted from Master.
- **And every chat that is in no task** (Petar, 5 October 2026: "Include chats that don't belong to
  tasks please"): General, each email's chat, a chat started on its own, and their cards. A chat longer
  than `SPLIT_AT` is kept one item a day (the installation's own day), so General's thousands of messages are each found
  by their date and nothing in the middle is cut out; a day is stored again only when it grew.
- **iCloud's contacts are its people** (Petar, the same night: "Since all of the contacts are in the
  synapse, can you make sure that the iCloud sync syncs with them instead now", and then "I need it to be
  both ways ... Rouh's contacts should not exist"). The iCloud sync writes each card onto its person here,
  and an edit of a contact here is written to iCloud (`contacts.py`). Rouh keeps no copy of its own.
- **Rouh's tools.** The Synapse chat's tools work in every chat of Rouh's, on Master unless a
  dataset is named (`chat.py`); in the Synapse chat they still act on the dataset on the screen.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time

from . import datasets, db, people

log = logging.getLogger("rouh.synapse.master")

NAME = "Synapse Master"
SOURCE = "rouh-task"
#: How often the worker brings tasks in again (seconds).
SYNC_EVERY = 600.0


class NotOwner(ValueError):
    """Asked for a Synapse Master for somebody who is not this Rouh's owner: there is never one."""


def owner_id() -> str:
    """This installation's owner's account id, as text; "" while there is none.

    Petar, 18 November 2026 (task 182, step 182-07): "Sharing is now done through the rouh.land accounts. so
    other people should not have accounts in my rouh. this feature should be deleted, along with the accounts
    and the synapse for them." Five copies of his workspace, one for each login shared with, had cost about
    $590 in 30 days. So a Rouh has one Synapse Master, its owner's (`rouh/web/firstrun.the_owner`: the first
    active account that is not a guest), and nobody else is ever given one."""
    global _owner
    if _owner and time.time() - _owner[1] < OWNER_SECONDS:
        return _owner[0]
    try:
        from rouh.web import firstrun

        got = firstrun.the_owner()
    except Exception:  # noqa: BLE001 - no accounts table yet: nobody is the owner
        return ""
    mine = str(got.pk) if got is not None else ""
    if mine:
        _owner = (mine, time.time())
    return mine


#: The owner's id, and when it was read; read again after `OWNER_SECONDS` (the worker asks on every claim).
_owner: tuple[str, float] | None = None
OWNER_SECONDS = 60.0


def is_owner(user_id) -> bool:
    """Whether this account is the installation's owner, the one person a Synapse Master is kept for."""
    mine = owner_id()
    return bool(mine) and str(user_id or "") == mine


def of(org_id: str, user_id: str) -> dict | None:
    """The person's master dataset, or None. Only the owner has one (`owner_id`)."""
    if not is_owner(user_id):
        return None
    if not db.value("SELECT to_regclass('synapse.dataset') IS NOT NULL"):
        return None
    if not db.value("SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'synapse' "
                    "AND table_name = 'dataset' AND column_name = 'master')"):
        return None
    return db.row("SELECT * FROM synapse.dataset WHERE org_id = %s AND user_id = %s AND master",
                  (str(org_id), str(user_id)))


def make(org_id: str, user_id: str, name: str = NAME) -> dict:
    """The person's master dataset, made empty with its owner in it the first time (the iCloud sync and the
    task sync fill it); the existing one after that. Returns `{"dataset": row, "made": bool, "people": n}`.
    The first one, on 4 October 2026, was a copy of the people set, which is gone since.

    Refuses anybody but the owner with `NotOwner` (Petar, 18 November 2026, `owner_id`)."""
    if not is_owner(user_id):
        raise NotOwner(f"Synapse Master is kept for this Rouh's owner only, not for account {user_id}.")
    got = of(org_id, user_id)
    if got:
        return {"dataset": got, "made": False, "people": int(db.value(
            "SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND kind = 'person'", (got["id"],)) or 0)}
    ds = db.row(
        "INSERT INTO synapse.dataset (org_id, user_id, name, about, owner_name, role, master) "
        "VALUES (%s, %s, %s, %s, %s, 'data', true) RETURNING *",
        (str(org_id), str(user_id), name, "The memory Rouh reads and writes: the person's contacts, kept two ways "
         "with iCloud, and every task, kept in step with them.", _owner_name(user_id)))
    people.me(ds)
    log.info("Synapse Master made for %s/%s", org_id, user_id)
    return {"dataset": datasets.by_id(ds["id"]), "made": True, "people": 1}


def _owner_name(user_id: str) -> str:
    try:
        from rouh.models.accounts import User

        user = User.objects.filter(id=user_id).first()
        return (getattr(user, "first_name", "") or getattr(user, "username", "") or "").strip() or "the owner"
    except Exception:  # noqa: BLE001 - a name is only how the owner is shown
        return "the owner"


# ---------------------------------------------------------------------------------------------
# tasks
# ---------------------------------------------------------------------------------------------

def _workspace() -> str:
    from ..config import config

    return getattr(config, "assistant_repo", "") or ""


def _read(path: str, most: int) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(most)
    except OSError:
        return ""


def _when(ts) -> str | None:
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(ts))) if ts else None
    except (TypeError, ValueError):
        return None


def _is_task(path: str) -> bool:
    """Whether the folder is a task's, as its `.object.json` says."""
    try:
        said = json.loads(_read(os.path.join(path, ".object.json"), 20_000) or "{}")
    except ValueError:
        return False
    return isinstance(said, dict) and said.get("type") == "task"


def task_payload(row: dict, root: str, me: str = "the owner") -> dict:
    """One task as a Synapse item: its own words, nothing guessed. `me` is what the owner is called."""
    folder = str(row.get("folder") or "").strip("/")
    # What was its meta, kept in its row since 22 October 2026 (`rouh/taskmeta.py`).
    from .. import taskmeta

    info: dict = taskmeta.of(str(row.get("id") or "")) or {}
    parts = folder.split("/")
    project = " / ".join(parts[:-1]) if len(parts) > 1 else ""
    # The row's own five words, never the file's: a task's status and summary are kept
    # in the database and nowhere else since 6 October 2026 (`rouh/taskrecord.py`).
    state = str(row.get("status") or row.get("state") or "")
    if row.get("archived_at"):
        state += ", archived"
    head = [f"Task {row['number']}: {row['title']}" if row.get("number") else f"Task: {row['title']}",
            f"State: {state}"]
    if project:
        head.append(f"Project: {project}")
    if folder:
        head.append(f"Folder: {folder}")
    summary = " ".join(str(row.get("summary") or "").split())
    if summary:
        head.append(f"Summary: {summary}")
    step = info.get("goal_step") if isinstance(info.get("goal_step"), dict) else {}
    for key, label in (("ask", f"Asked of {me}"), ("prep", "Prepared"), ("outcome", "Outcome"),
                       ("challenge", "Challenge"), ("solution", "Solution")):
        if str(step.get(key) or "").strip():
            head.append(f"{label}: {str(step[key]).strip()}")
    if str(info.get("question") or "").strip():
        head.append(f"Waiting on: {str(info['question']).strip()}")
    # Its notes are its own files, each stored and attached to it (`sync_files`), so they are not stored
    # again here (Petar, 23 November 2026, step 182-15).
    text = "\n".join(head)
    meta = {"status": str(row.get("state") or ""), "task": str(row["id"])}
    if project:
        meta["project"] = project
    if folder:
        # A task and its steps are one thread, so link candidates find them first: a step's thread is
        # the task folder it sits in, a task's its own.
        parent = "/".join(parts[:-1])
        is_step = bool(parent and root and _is_task(os.path.join(root, parent)))
        meta["thread"] = "task:" + (parent if is_step else folder)
    return {"kind": "task", "title": str(row["title"])[:300], "text": text, "source": SOURCE,
            "source_key": f"task:{row['id']}", "said_at": _when(row.get("created_at")), **meta}


#: Read as text, as they are.
TEXT_EXT = {".md", ".markdown", ".txt", ".json", ".jsonl", ".csv", ".tsv", ".py", ".mjs", ".js", ".ts", ".sh",
            ".css", ".lua", ".conf", ".service", ".yml", ".yaml", ".toml", ".ini", ".log", ".sql", ".xml", ".eml"}
#: Never stored: Rouh's own bookkeeping, tooling, fonts and databases.
SKIP_NAMES = {".gitkeep", ".gitignore", ".DS_Store", "_migration-map.json"}
SKIP_EXT = {".ttf", ".otf", ".woff", ".woff2", ".db", ".sqlite", ".pyc", ".lock"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", ".claude"}
#: Left out of Master, and taken out of it if they are in (Petar, 23 November 2026, task 182, step 182-15: "Leave
#: out nightly run logs and data files"). Each changes every night or every few minutes, and is read again whole
#: each time, while saying nothing the task's notes and pages do not: logs and data files, the nightly runs'
#: ledgers (`ledger.md`, `ledgers.html` of tasks 94 and 118, 300 KB and more), folders of logs and a step's
#: throwaway `temp/`, and `_tasks.md`, the list of every task made from the tasks themselves.
LEFT_OUT_EXT = {".log", ".jsonl", ".ndjson", ".json"}
LEFT_OUT_STEMS = {"ledger", "ledgers"}
LEFT_OUT_DIRS = {"logs", "log", "run-logs", "run-log", "temp", "tmp"}
LEFT_OUT_PATHS = {"_tasks.md"}


#: Filed by their name and path only, with no model call and no vectors, and taken out of Master's reading if they
#: were read before (Petar, 20 December 2026, task 182, step 182-35: "Build cut A, but keep picture descriptions").
#: A print copy (`print.html`) and a page's source (`*.src.html`, or the HTML in a step's `source-code/` folder that
#: a build script turns into the page) say again what the built page says, and code says nothing a task's notes do
#: not; together they were about $1.2 a day of memory's reading on 17 to 19 December. The built page is still read.
PRINT_NAMES = {"print.html"}
SOURCE_DIR = "source-code"
CODE_EXT = {".py", ".mjs", ".cjs", ".js", ".jsx", ".ts", ".tsx", ".sh", ".bash", ".zsh", ".css", ".scss", ".less",
            ".lua", ".sql", ".patch", ".diff", ".rb", ".go", ".rs", ".java", ".kt", ".swift", ".c", ".h", ".cc",
            ".cpp", ".hpp", ".php", ".pl"}
#: Items read before this rule, taken out and filed again by name, at most this many a sync (every ten minutes),
#: so the first syncs after it do not hold the worker for hours.
TAKE_OUT_PER_SYNC = 150


def by_name_only(rel: str) -> str:
    """Why a workspace file is filed by its name only, in a few words, or "" when its words are read."""
    parts = rel.split("/")
    name = parts[-1].lower()
    ext = os.path.splitext(name)[1]
    if name in PRINT_NAMES:
        return "a print copy of a page"
    if name.endswith(".src.html") or (ext in (".html", ".htm") and SOURCE_DIR in (p.lower() for p in parts[:-1])):
        return "a page's source"
    if ext in CODE_EXT:
        return "a code file"
    return ""


def left_out(rel: str) -> str:
    """Why a workspace file is left out of Master, in a few words, or "" when it is stored."""
    parts = rel.split("/")
    name = parts[-1]
    stem, ext = os.path.splitext(name)
    if rel in LEFT_OUT_PATHS:
        return "the list of every task"
    if ext.lower() in LEFT_OUT_EXT:
        return "a log or data file"
    if stem.lower() in LEFT_OUT_STEMS:
        return "a nightly run's ledger"
    if any(p.lower() in LEFT_OUT_DIRS for p in parts[:-1]):
        return "in a folder of logs or throwaway files"
    return ""


#: One file's words, at most this many characters (the extractor stops at 2,000,000 itself).
FILE_MAX = 300_000
FILE_SOURCE = "rouh-file"
CHAT_SOURCE = "rouh-chat"
CARD_SOURCE = "rouh-card"


def _task_folders() -> dict[str, dict]:
    """Each task's folder, with the task's key and thread, by folder."""
    out = {}
    for r in db.rows("SELECT id, folder, title FROM task WHERE folder <> ''"):
        out[str(r["folder"]).strip("/")] = {"key": f"task:{r['id']}", "id": str(r["id"]), "title": str(r["title"])}
    return out


def _owner_task(rel: str, folders: dict[str, dict]) -> tuple[str, dict | None]:
    """The deepest task folder holding a file, and its task."""
    parts = rel.split("/")[:-1]
    while parts:
        f = "/".join(parts)
        if f in folders:
            return f, folders[f]
        parts.pop()
    return "", None


def _file_words(path: str, name: str) -> tuple[str, str]:
    """(kind, text): a document's words, or a file described. Never raises."""
    import mimetypes

    ext = os.path.splitext(name)[1].lower()
    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
    try:
        size = os.path.getsize(path)
    except OSError:
        size = 0
    if ext in TEXT_EXT:
        text = _read(path, FILE_MAX + 1)
        return "doc", (text if len(text) <= FILE_MAX else text[:FILE_MAX] + f"\n(cut at {FILE_MAX:,} characters)")
    try:
        from .. import extracting, uploads

        if extracting.can_read(name, mime):
            words = uploads.words_in(path, mime, name)
            if words:
                return "doc", (words if len(words) <= FILE_MAX else words[:FILE_MAX] + f"\n(cut at {FILE_MAX:,} characters)")
    except Exception:  # noqa: BLE001 - described below instead
        log.exception("Synapse Master could not read %s", path)
    what = "A picture" if mime.startswith("image/") else "A file"
    return "file", f"{what}: {name} ({mime}, {size:,} bytes). Its contents are not read as words."


def _take_out(ds: dict, item_id: str, by: str, *, scrub: bool = True) -> None:
    """One item deleted from Master with all derived from it (D60), and its key freed, so the thing it was kept
    for is stored again under the same key if it comes back."""
    from . import ingest

    ingest.delete(ds, item_id, by=by, scrub=scrub)
    # Its key freed: the file is gone from the workspace, or filed again otherwise, not deleted by a person
    # (D60's kept key is for those), so if it comes back it is stored again.
    db.run("UPDATE synapse.item SET source_key = source_key || '#gone-' || floor(extract(epoch FROM now())) "
           "WHERE id = %s", (item_id,))


def _gone(ds: dict, source: str, keep: set[str], by: str, moved: set[str] | None = None) -> int:
    """Items of a source whose thing is gone, deleted from Master (with all derived from them). One whose key is
    in `moved` is still in Master under another key, or still in the workspace and only left out (`left_out`),
    so its words are not scrubbed out of the logs (`ingest.delete`)."""
    from . import ingest

    n = 0
    for r in db.rows("SELECT id, source_key FROM synapse.item WHERE dataset_id = %s AND source = %s "
                     "AND deleted_at IS NULL", (ds["id"], source)):
        if r["source_key"] not in keep:
            try:
                _take_out(ds, r["id"], by, scrub=r["source_key"] not in (moved or ()))
                n += 1
            except Exception:  # noqa: BLE001
                log.exception("Synapse Master could not delete %s", r["source_key"])
    return n


def _put(ds: dict, payload: dict, old: dict | None, out: dict, by: str, lane: str) -> None:
    """Stored new, or the item it already is edited (its old version kept); never stored over a deletion."""
    from . import ingest

    if old and old.get("deleted_at") is not None:
        out["deleted_kept_out"] += 1
        return
    me = datasets.me(ds)
    try:
        if old:
            # An edit, not `store`: a file attached to a task would be taken for the same file on another email.
            got = ingest.edit(ds, old["id"], {k: v for k, v in payload.items() if k not in ("kind", "source", "source_key")},
                              by=by)
        else:
            got = ingest.store(ds, {**payload, "readers": [me], "owner": me}, by=by, lane=lane)
    except Exception:  # noqa: BLE001 - one never stops the others
        log.exception("Synapse Master could not store %s", payload.get("source_key"))
        got = {"ok": False}
    if got.get("ok"):
        out["changed" if old else "stored"] += 1
    else:
        out["failed"] += 1


def _walk(root: str):
    """The workspace's folders, and through each task's `files` link its files in the one store
    (`rouh/filestore.py`), so they are read and attached to their task like every other file of
    it. No other link is followed."""
    from rouh import filestore

    for top, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        yield top, dirs, files
        for d in list(dirs):
            link = os.path.join(top, d)
            if filestore.is_files_link(link):
                for inner, inner_dirs, inner_files in os.walk(link):
                    inner_dirs[:] = sorted(x for x in inner_dirs if x not in SKIP_DIRS
                                           and not x.startswith("."))
                    yield inner, inner_dirs, inner_files


#: A changed file is read again once it has been left alone this long (Tune's `file_quiet_hours`). Petar, 20 December
#: 2026 (task 182, step 182-34, cut B): a long file was read again on every ten-minute sync while it was being
#: written, task 197's `AGENTS.md` 42 times in three days.
QUIET_HOURS = 3.0
#: A file that keeps changing is read again at least this often all the same, in seconds.
MOST_WAIT = 24 * 3600
#: When each changed file was first seen waiting, by its key (this process's memory: a restart starts it again).
_WAITING: dict[str, float] = {}


def rested(key: str, mtime: float, quiet: float, now: float | None = None) -> bool:
    """Whether a changed file is read again now: it has not changed for `quiet` seconds, or it has been waiting
    `MOST_WAIT`. A new file is read at once and never asks this."""
    now = time.time() if now is None else now
    if quiet <= 0 or now - float(mtime) >= quiet:
        _WAITING.pop(key, None)
        return True
    first = _WAITING.setdefault(key, now)
    if now - first >= MOST_WAIT:
        _WAITING.pop(key, None)
        return True
    return False


def sync_files(ds: dict, *, by: str = "worker", lane: str = "backfill", limit: int | None = None) -> dict:
    """Every file of the workspace, each attached to its task; read again only when it changed."""
    root = _workspace()
    out = {"files": 0, "stored": 0, "changed": 0, "same": 0, "failed": 0, "deleted_kept_out": 0, "gone": 0,
           "left_out": 0, "by_name": 0, "taken_out": 0, "take_out_later": 0, "waiting": 0}
    if not root or not os.path.isdir(root):
        return out
    folders = _task_folders()
    quiet = float(datasets.settings(ds).get("file_quiet_hours", QUIET_HOURS)) * 3600
    have = {r["source_key"]: r for r in db.rows(
        "SELECT id, source_key, deleted_at, meta->>'file_mtime' AS mtime, meta->>'file_size' AS size, "
        "meta->>'by_name' AS by_name FROM synapse.item "
        "WHERE dataset_id = %s AND source = %s", (ds["id"], FILE_SOURCE))}
    seen: set[str] = set()
    here: set[tuple[str, int]] = set()  # (file name, size) of every file there now, to tell a move from a deletion
    still_here: set[str] = set()  # left out, and still in the workspace: deleted from Master, its words kept
    done = 0
    for top, dirs, files in _walk(root):
        for name in sorted(files):
            if name in SKIP_NAMES or os.path.splitext(name)[1].lower() in SKIP_EXT:
                continue
            path = os.path.join(top, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            key = f"file:{rel}"
            if left_out(rel):
                out["left_out"] += 1
                still_here.add(key)
                continue
            seen.add(key)
            out["files"] += 1
            try:
                st = os.stat(path)
            except OSError:
                continue
            here.add((name, st.st_size))
            old = have.get(key)
            name_only = by_name_only(rel)
            if name_only and old and old.get("deleted_at") is None and old.get("by_name") != "true":
                # Read before the rule: its reading, vectors, links and named things taken out, and the file filed
                # again by its name (`by_name_only`). Its words stay in the logs: the file is still in Master.
                if out["taken_out"] >= TAKE_OUT_PER_SYNC:
                    out["take_out_later"] += 1
                    continue
                try:
                    _take_out(ds, old["id"], by, scrub=False)
                except Exception:  # noqa: BLE001 - one never stops the others
                    log.exception("Synapse Master could not take out %s", key)
                    out["failed"] += 1
                    continue
                out["taken_out"] += 1
                old = None
            if old and old.get("deleted_at") is None and old.get("mtime") == str(int(st.st_mtime)) \
                    and old.get("size") == str(st.st_size):
                out["same"] += 1
                continue
            if old and old.get("deleted_at") is None and not rested(key, st.st_mtime, quiet):
                out["waiting"] += 1
                continue
            if limit and done >= limit:
                continue
            done += 1
            if name_only:
                import mimetypes

                mime = mimetypes.guess_type(name)[0] or "text/plain"
                kind, text = "file", (f"A file: {name} ({mime}, {st.st_size:,} bytes), {name_only}. "
                                      "Its contents are not read as words.")
            else:
                kind, text = _file_words(path, name)
            folder, task = _owner_task(rel, folders)
            # Named with its task, since many files share a name (index.html, AGENTS.md).
            title = f"{task['title']}: {name}" if task else rel
            payload = {"kind": kind, "title": title[:300], "text": f"{rel}\n\n{text}", "source": FILE_SOURCE,
                       "source_key": key, "said_at": _when(st.st_mtime), "file_name": name,
                       "file_size": st.st_size, "file_type": os.path.splitext(name)[1].lower().lstrip("."),
                       "file_mtime": str(int(st.st_mtime))}
            from .dreaming import file_hash

            # What the file holds, so two files of one name in two folders are one only when this matches (85-05).
            digest = file_hash(path)
            if digest:
                payload["sha256"] = digest
            if kind == "file":
                # A picture, a file no model can read, or a print copy, page source or code file
                # (`by_name_only`): filed by its name and path, with no model call (Petar, 23 November 2026,
                # step 182-15; `ingest.filed_by_name`). A picture is then described by Synapse's eyes.
                payload["by_name"] = True
                out["by_name"] += 1
            if task:
                payload.update({"attached_to": [task["key"]], "task": task["id"],
                                "thread": "task:" + folder, "project": " / ".join(folder.split("/")[:-1])})
            _put(ds, payload, old, out, by, lane)
    if not limit:
        # A file with the same name and size elsewhere moved there with its task (13 October 2026: tasks 89 and
        # 98 moved project, 874 files), and its words are already stored again under the new key.
        moved = {k for k, r in have.items() if k not in seen and r.get("deleted_at") is None
                 and (k.removeprefix("file:").rsplit("/", 1)[-1], int(r.get("size") or -1)) in here}
        out["gone"] = _gone(ds, FILE_SOURCE, seen, by, moved | still_here)
    return out


#: A chat longer than this is stored a day at a time (General is thousands of messages), so nothing in its
#: middle is cut out and each day is found by its own date.
SPLIT_AT = 100_000


def _chats() -> list[dict]:
    """Every chat, with what owns it: a task, a project, or nothing (General, an email's chat, a chat started
    on its own; Petar, 5 October 2026: "Include chats that don't belong to tasks"). A chat forked from
    another belongs to whatever the one it came from belongs to. Synapse's own chats are among them (Petar,
    10 October 2026: "I have chats everywhere, and they all should be in the Synapse memory"): automatic recall
    skips them, but what was said in them is in Master like everything else (checked on the live database
    that day: all 12 with messages were there)."""
    rank = {"task": 0, "project": 1, "chat": 2}
    owner: dict[str, tuple[str, str]] = {}
    for r in db.rows("SELECT src_type, src_id, dst_id FROM link WHERE rel = 'owns' AND dst_type = 'chat' "
                     "AND src_type IN ('task', 'project', 'chat')"):
        had = owner.get(r["dst_id"])
        if had is None or rank[r["src_type"]] < rank[had[0]]:
            owner[r["dst_id"]] = (r["src_type"], str(r["src_id"]))
    out = []
    for c in db.rows("SELECT id, title, created_at FROM chat ORDER BY created_at"):
        kind, oid, hops = None, None, 0
        at = owner.get(c["id"])
        while at and at[0] == "chat" and hops < 10:
            at, hops = owner.get(at[1]), hops + 1
        if at and at[0] != "chat":
            kind, oid = at
        out.append({**c, "src_type": kind, "src_id": oid})
    return out


def _said(text) -> str:
    return " ".join(str(text or "").split())[:80]


def _times(chat_id: str, msgs: list[dict], start: float) -> list[float]:
    """When each message was said. `message` keeps no time, so each of Petar's turns is found among the
    model's own record of the chat (`messages`, which has one) by its first words, in order, and the
    replies after it take its time."""
    typed = []
    for r in db.rows("SELECT ts, content FROM messages WHERE session_id = %s AND role = 'user' ORDER BY ts, id",
                     (chat_id,)):
        try:
            v = json.loads(r["content"])
        except (TypeError, ValueError):
            v = r["content"]
        if isinstance(v, str) and v.strip():
            typed.append((float(r["ts"]), _said(v)))
    out, j, t = [], 0, float(start or 0)
    for m in msgs:
        if m["role"] == "user":
            want = _said(m["body"])
            for k in range(j, min(j + 40, len(typed))):
                if typed[k][1] == want:
                    t, j = typed[k][0], k + 1
                    break
        out.append(t)
    return out


def _chat_text(msgs: list[dict], me: str = "the owner") -> str:
    lines = [f"{me if m['role'] == 'user' else 'Rouh' if m['role'] == 'assistant' else m['role']}: "
             f"{str(m['body'] or '').strip()}" for m in msgs if str(m["body"] or "").strip()]
    text = "\n\n".join(lines)
    if len(text) > FILE_MAX:
        # The newest part, which a long chat is about now, and where it began.
        text = text[:FILE_MAX // 3] + "\n\n(... the middle of the chat is not included ...)\n\n" + text[-2 * FILE_MAX // 3:]
    return text


def _chat_units(c: dict, msgs: list[dict]) -> list[tuple[dict, list[dict]]]:
    """What a chat is kept as, each with its messages: the whole of it, or one a day when it is long."""
    from datetime import datetime

    from .. import clock

    from ..conversations import GENERAL

    # General's row carries whatever title it was once given; it is General to everybody.
    name = "General" if c["id"] == GENERAL else (c["title"] or c["id"])
    base = {"kind": "doc", "source": CHAT_SOURCE}
    if c["src_type"] == "task":
        base.update({"attached_to": [f"task:{c['src_id']}"], "task": str(c["src_id"])})
    elif c["src_type"] == "project":
        base["project"] = str(c["src_id"])
    if sum(len(str(m["body"] or "")) for m in msgs) <= SPLIT_AT:
        return [({**base, "title": f"Chat: {name}"[:300], "source_key": f"chat:{c['id']}",
                  "said_at": _when(c.get("created_at"))}, msgs)]
    # The installation's own day (`clock.DEFAULT`), never a person's clock of the moment, so a chat's
    # days do not move when they travel.
    zone = clock.DEFAULT
    days: dict[str, list] = {}
    for m, t in zip(msgs, _times(c["id"], msgs, c.get("created_at") or 0)):
        days.setdefault(datetime.fromtimestamp(t, zone).date().isoformat() if t else "undated", []).append((m, t))
    return [({**base, "title": f"Chat: {name}, {day}"[:300], "source_key": f"chat:{c['id']}:{day}",
              "said_at": _when(got[0][1] or c.get("created_at")), "chat_day": day}, [m for m, _ in got])
            for day, got in sorted(days.items())]


def _chat_parts(c: dict, msgs: list[dict], me: str = "the owner") -> list[dict]:
    """The items a chat is stored as the first time: the whole of it, or one a day when it is long. `me` is
    what the owner is called in it."""
    return [{**unit, "text": _chat_text(got, me), "messages": str(len(got))} for unit, got in _chat_units(c, msgs)]


#: A chat's new part is keyed by its first message's number after the item it grew from: `chat:<id>:part:<n>`.
PART = ":part:"


def _chat_new_part(unit: dict, got: list[dict], covered: int, me: str) -> dict:
    """The messages a chat gained since it was stored, as an item of their own beside the earlier ones (Petar,
    23 November 2026, step 182-15: "store only the new part as it grows, not the whole chat again"): attached to
    the same task, so the chat is found and linked as before, and what was read before is not read again."""
    new = got[covered:]
    first, last = covered + 1, len(got)
    said = f"messages {first} to {last}" if last > first else f"message {first}"
    return {**unit, "title": f"{unit['title']}, from message {first}"[:300],
            "text": f"(The same chat, continued: {said}. The earlier messages are kept as items of their own.)\n\n"
                    + _chat_text(new, me),
            "source_key": f"{unit['source_key']}{PART}{first}", "messages": str(len(new))}


def sync_chats(ds: dict, *, by: str = "worker", lane: str = "backfill", limit: int | None = None) -> dict:
    """Every chat, the conversation (a day at a time when it is long), and only its new part as it grows; a chat
    gone from Rouh is deleted from Master.

    A chat (or a day of a long one) is stored whole the first time. Each time it has grown since, the messages
    it gained are stored as an item of their own, `<its key>:part:<first message>`, so what was read before
    is never read again (until 23 November 2026 the whole chat was stored again and read again, every ten
    minutes while it was going on). A chat that lost messages (cut short, its messages taken back) is stored
    whole again, and its parts go. The person's own messages, kept one by one as they are sent (`said.py`), stay
    while their chat does and go with it."""
    out = {"chats": 0, "stored": 0, "changed": 0, "same": 0, "failed": 0, "deleted_kept_out": 0, "gone": 0,
           "parts": 0}
    have = {r["source_key"]: r for r in db.rows(
        "SELECT id, source_key, deleted_at, meta->>'messages' AS n FROM synapse.item WHERE dataset_id = %s AND source = %s",
        (ds["id"], CHAT_SOURCE))}
    parts_of: dict[str, list[str]] = {}
    # The person's own messages, each kept the moment it was sent (`said.py`): kept while their chat is.
    from . import said as said_mod

    said_keys = {k: said_mod.chat_of_key(k) for k in have if said_mod.SAID in k and "#gone-" not in k}
    for k in have:
        if PART in k and "#gone-" not in k:
            parts_of.setdefault(k.split(PART, 1)[0], []).append(k)
    keep: set[str] = set()
    done, cut_short = 0, False
    me = people.owner_name_of(ds) or "the owner"
    every = _chats()
    live_chats = {c["id"] for c in every}
    keep.update(k for k, chat in said_keys.items() if chat in live_chats)
    for c in every:
        out["chats"] += 1
        msgs = db.rows("SELECT seq, role, body FROM message WHERE chat_id = %s ORDER BY seq", (c["id"],))
        if not msgs:
            continue
        for unit, got in _chat_units(c, msgs):
            key = unit["source_key"]
            keep.add(key)
            old = have.get(key)
            parts = parts_of.get(key, [])
            # What is stored already: the item and every part after it (one deleted on purpose counts, so it is
            # never stored again, D60).
            covered = (int(old.get("n") or 0) if old else 0) + sum(int(have[k].get("n") or 0) for k in parts)
            live = bool(old) and old.get("deleted_at") is None
            if live and covered == len(got):
                keep.update(parts)
                out["same"] += 1
                continue
            if limit and done >= limit:
                keep.update(parts)
                cut_short = True
                continue
            done += 1
            if live and covered < len(got):
                keep.update(parts)
                payload = _chat_new_part(unit, got, covered, me)
                keep.add(payload["source_key"])
                out["parts"] += 1
                _put(ds, payload, have.get(payload["source_key"]), out, by, lane)
                continue
            # The first time, deleted on purpose (kept out by `_put`), or fewer messages than were stored: the
            # whole of it again, and its parts go.
            _put(ds, {**unit, "text": _chat_text(got, me), "messages": str(len(got))}, old, out, by, lane)
    if not cut_short:
        # A chat deleted from Rouh, and a long chat's whole item once it is kept a day at a time.
        out["gone"] = _gone(ds, CHAT_SOURCE, keep | {k for k, r in have.items() if r.get("deleted_at") is not None}, by)
    return out


#: When each Master's Slack members were last put on their contacts (`_tie_slack`), and how often.
_TIED: dict[str, float] = {}
TIE_EVERY = 3600.0


def _tie_slack(ds: dict, out: dict, *, now: bool = False) -> None:
    """Every Slack member on their contact (`slack.tie_all`), once an hour, and the people once made of a list
    of a Slack day's names taken away (`people.repair_list_people`) whenever there are any."""
    from rouh import slack

    try:
        conn = slack.connection(str(ds["org_id"]))
        if conn is not None and conn.team_id and str(conn.user_id) == str(ds["user_id"]) and \
                (now or time.time() - _TIED.get(str(ds["id"]), 0) > TIE_EVERY):
            out["members"] = slack.tie_all(conn)
            _TIED[str(ds["id"])] = time.time()
        if people.list_people(ds):
            out["list_people"] = people.repair_list_people(ds, by="slack sync")
    except Exception:  # noqa: BLE001 - the days are still kept
        log.exception("Synapse Master could not tie Slack's members to their contacts")


def sync_slack(ds: dict, *, by: str = "worker", lane: str = "backfill", limit: int | None = None) -> dict:
    """Every Slack conversation Rouh's app keeps, one item a day (`slack.master_items`), stored again when
    that day changed - a message added, edited or deleted - and deleted from Master when its day holds no
    message any more. Readable by the owner only; the owner's own direct messages are special."""
    from rouh import slack

    out = {"days": 0, "stored": 0, "changed": 0, "same": 0, "failed": 0, "deleted_kept_out": 0, "gone": 0}
    if not db.value("SELECT to_regclass('public.slack_messages') IS NOT NULL"):
        return out
    # Before the days, so a member already known is written into them with their address, never as a
    # bare name (`slack._senders`).
    _tie_slack(ds, out)
    try:
        items = slack.master_items(str(ds["user_id"]), str(ds["org_id"]))
    except Exception:  # noqa: BLE001 - next time
        log.exception("Synapse Master could not read what Slack keeps")
        out["failed"] += 1
        return out
    have = {r["source_key"]: r for r in db.rows(
        "SELECT id, source_key, deleted_at, meta->'slack'->>'digest' AS digest FROM synapse.item "
        "WHERE dataset_id = %s AND source = %s", (ds["id"], slack.SOURCE))}
    keep: set[str] = set()
    done, cut_short = 0, False
    for payload in items:
        out["days"] += 1
        key = payload["source_key"]
        keep.add(key)
        old = have.get(key)
        if old and old.get("deleted_at") is None and old.get("digest") == payload["slack"]["digest"]:
            out["same"] += 1
            continue
        if limit and done >= limit:
            cut_short = True
            continue
        done += 1
        _put(ds, payload, old, out, by, lane)
    if not cut_short:
        out["gone"] = _gone(ds, slack.SOURCE, keep | {k for k, r in have.items() if r.get("deleted_at") is not None},
                            by)
    # And after them, when one was stored, so somebody first met in one of them is tied too.
    if out["stored"] or out["changed"]:
        _tie_slack(ds, out, now=True)
    return out


def _card_text(body) -> str:
    """A card's words: its title, description and every block's text, pages' markup taken out."""
    import re

    try:
        d = json.loads(body) if isinstance(body, str) else (body or {})
    except ValueError:
        return str(body or "")
    out: list[str] = []

    def walk(v):
        if isinstance(v, str):
            t = re.sub(r"<style.*?</style>|<script.*?</script>", " ", v, flags=re.S | re.I)
            t = re.sub(r"<[^>]+>", " ", t)
            t = " ".join(t.split())
            if t:
                out.append(t)
        elif isinstance(v, dict):
            for k, x in v.items():
                if k not in ("block", "height", "after_message_id", "kind", "id"):
                    walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(d)
    return "\n".join(out)


def sync_cards(ds: dict, *, by: str = "worker", lane: str = "backfill", limit: int | None = None) -> dict:
    """Each card a task owns, or any chat (a task's, or one of its own), at its newest version; attached to the
    task when there is one."""
    out = {"cards": 0, "stored": 0, "changed": 0, "same": 0, "failed": 0, "deleted_kept_out": 0}
    task_of_chat = {c["id"]: c["src_id"] for c in _chats() if c["src_type"] == "task"}
    found = db.rows(
        "SELECT DISTINCT ON (a.id) a.id, a.title, a.head_version, a.created_at, l.src_type, l.src_id, v.body "
        "FROM link l JOIN artifact a ON a.id = l.dst_id AND a.kind = 'card' "
        "JOIN artifact_version v ON v.artifact_id = a.id AND v.version = a.head_version "
        "WHERE l.rel = 'owns' AND l.dst_type = 'artifact' AND l.src_type IN ('task', 'chat') "
        "ORDER BY a.id, l.src_type DESC")
    rows = [{**r, "task": r["src_id"] if r["src_type"] == "task" else task_of_chat.get(r["src_id"])} for r in found]
    have = {r["source_key"]: r for r in db.rows(
        "SELECT id, source_key, deleted_at, meta->>'card_version' AS v FROM synapse.item WHERE dataset_id = %s AND source = %s",
        (ds["id"], CARD_SOURCE))}
    done = 0
    for c in rows:
        out["cards"] += 1
        key = f"card:{c['id']}"
        old = have.get(key)
        if old and old.get("deleted_at") is None and old.get("v") == str(c["head_version"]):
            out["same"] += 1
            continue
        if limit and done >= limit:
            continue
        done += 1
        text = _card_text(c["body"])[:FILE_MAX]
        if not text.strip():
            out["same"] += 1
            continue
        _put(ds, {"kind": "doc", "title": f"Card: {c['title']}"[:300], "text": text, "source": CARD_SOURCE,
                  "source_key": key, "said_at": _when(c.get("created_at")), "card_version": str(c["head_version"]),
                  **({"attached_to": [f"task:{c['task']}"], "task": str(c["task"])} if c["task"] else {})},
             old, out, by, lane)
    return out


def sync_everything(ds: dict, *, by: str = "worker", lane: str = "backfill", limit: int | None = None) -> dict:
    """The person's thoughts first, each copied in the moment it is kept and here again for any copy that
    missed (`rouh/thoughts.py`): a handful, and never kept waiting behind a first import of the files. Then
    tasks, so files, chats and cards find the task they are attached to."""
    from rouh import thoughts

    from . import sleepdreams

    sleepdreams.kick()   # the dreams are compared on a thread of their own, by their own rule
    return {"thoughts": thoughts.sync_master(ds),
            "tasks": sync_tasks(ds, by=by, lane=lane, limit=limit),
            "files": sync_files(ds, by=by, lane=lane, limit=limit),
            "chats": sync_chats(ds, by=by, lane=lane, limit=limit),
            "cards": sync_cards(ds, by=by, lane=lane, limit=limit),
            "slack": sync_slack(ds, by=by, lane=lane, limit=limit)}


def sync_tasks(ds: dict, *, by: str = "worker", lane: str = "backfill", limit: int | None = None) -> dict:
    """Every task stored, or stored again where its text changed. Returns counts."""
    from . import ingest

    root = _workspace()
    rows = db.rows("SELECT id, number, title, state, status, folder, summary, created_at, updated_at, closed_at, "
                   "archived_at FROM task ORDER BY created_at, id")
    have = {r["source_key"]: r for r in db.rows(
        "SELECT source_key, raw, deleted_at FROM synapse.item WHERE dataset_id = %s AND source = %s",
        (ds["id"], SOURCE))}
    me = datasets.me(ds)
    out = {"tasks": len(rows), "stored": 0, "changed": 0, "same": 0, "failed": 0, "deleted_kept_out": 0}
    for row in rows[:limit] if limit else rows:
        p = task_payload(row, root, people.owner_name_of(ds) or "the owner")
        old = have.get(p["source_key"])
        if old and old.get("deleted_at") is not None:
            out["deleted_kept_out"] += 1   # deleted in Synapse on purpose: never brought back (D60)
            continue
        if old and old["raw"] == p["text"].replace("\x00", ""):
            out["same"] += 1
            continue
        try:
            got = ingest.store(ds, {**p, "readers": [me], "owner": me}, by=by, lane=lane)
        except Exception:  # noqa: BLE001 - one task never stops the others
            log.exception("Synapse Master could not store task %s", row["id"])
            got = {"ok": False}
        if got.get("ok"):
            out["changed" if old else "stored"] += 1
        else:
            out["failed"] += 1
    return out


_synced = 0.0


def sync_all() -> None:
    """The owner's master dataset brought up to date with the tasks; the worker calls this.

    Only the owner's: until 18 November 2026 every master was synced, and each login shared with had its own
    copy of the whole workspace read again and again (`owner_id`)."""
    global _synced
    _synced = time.time()
    try:
        if not db.value("SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'synapse' "
                        "AND table_name = 'dataset' AND column_name = 'master')"):
            return
        if not db.value("SELECT to_regclass('public.task') IS NOT NULL"):
            return
        from .. import silos

        mine = owner_id()
        if not mine:
            return
        for ds in db.rows("SELECT * FROM synapse.dataset WHERE master AND user_id = %s", (mine,)):
            got = sync_everything(ds)
            # The silos, wherever the source decides them (`rouh/silos.py`): each task's project, and what is
            # inside it, every event's calendar, the meetings, the contacts, the email, the layers.
            got["silos"] = {"labelled": silos.fill(ds)}
            if any(v.get("stored") or v.get("changed") or v.get("failed") or v.get("gone") or v.get("labelled")
                   for v in got.values()):
                log.info("Synapse Master %s: %s", ds["id"], got)
    except Exception:  # noqa: BLE001 - next time
        log.exception("Synapse Master could not bring the tasks in")


_running = threading.Lock()


def due() -> bool:
    return time.time() - _synced > SYNC_EVERY


def start_sync() -> None:
    """`sync_all` on a thread of its own, one at a time, so a big first import never holds the worker's loop."""
    global _synced
    _synced = time.time()
    if not _running.acquire(blocking=False):
        return

    def run():
        from django.db import connection

        try:
            sync_all()
        finally:
            connection.close()
            _running.release()

    threading.Thread(target=run, name="synapse-master-sync", daemon=True).start()
