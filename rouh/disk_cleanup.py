"""One clean-up every night, by fixed limits, and what it removed written into What Rouh did.

The owner, 9 December 2026, after the machine's old drive filled up (chat "Backup size and disk usage",
card 3006, "Keeping Mozart's disk from filling up again"): "do 1 and 3. do not make a 60% alarm." The
space had not filled all at once: a handful of things grew with no limit. These are the limits, each
applied where the thing lives:

1. **Backups that were never deleted.**
   - The databases saved before each update: the newest two kept. The machine's updater does it as it
     saves one (`deploy/container/linux_stack.py`, `Machine.trim_backups`), and hands what it removed to
     this clean-up (``host-cleanup.json`` in the data folder) to be written down with the rest.
   - The nightly copies in the backups volume: two kept. The protected core's copy part keeps the number
     confirmed on Anatomy, Meta, What Rouh keeps and runs (`rouh/lean.py`, ``nightly_copies``); the
     owner's own two was set there that day. The weekly copy off the machine covers the older days.
   - The off-site copy's staging bundle: deleted after every upload attempt, failed or not
     (`offsite._drop_attempt`), and here every night any an earlier try left (`offsite.clear_leftovers`).
2. **Leftovers from finished work.**
   - Old copies of the workspace's save checkout (``workspace-saves.before-*``) and landing clones
     (``landing-*``) in the data folder: deleted seven days on (`OLD_COPY_DAYS`).
   - Run folders in the worker's home whose work has landed: three days on; caches and downloaded
     models there: when unused for two weeks. The worker's home is the worker's volume, so the one
     program does that part and says what went (`one/disk_cleanup.py`). Never a run still going or one
     whose work has not landed, and never Claude Code's own folder, where every job's record and the
     memory notes are.
   - Old Docker images: removed by the updater after a successful update, the release in use and the
     one before kept (`Machine.prune_images`), and written down here with the rest.

What it does not do, on purpose: no alarm and no notice when the disk fills (the owner's own words), and
nothing in the database itself, which is a separate discussion. The one row it writes, when something
went, is in What Rouh did (`unrestricted.record`, via ``nightly``): how much it freed, then each thing.

It is a row of Rouh's own jobs on Clockwork, "Nightly clean-up", every day at 06:00 in the owner's own
time (after the nightly copy and the nightly update), paused, moved or tried now like any other; its row
says what the night freed, and the job watch checks it ran (`rouh/job_watch.py`). The last night is kept
in the data folder (``disk-cleanup.json``). `python manage.py disk_cleanup` runs it now (``--dry`` only
counts).
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
from typing import Any

log = logging.getLogger("rouh.disk_cleanup")

DAY = 86400
#: Old workspace copies and landing clones in the data folder go this many days on.
OLD_COPY_DAYS = 7
#: The nightly database copies kept in the backups volume (set as the owner's choice in `lean`).
NIGHTLY_COPIES = 2
#: Its row on Clockwork, among Rouh's own jobs: after the nightly copy and the nightly update.
JOB, AT = "disk_cleanup", "06:00"
JOB_TITLE = "Nightly clean-up"
JOB_WHAT = ("Remove old copies and leftovers of finished work over their limits, and write what went into "
            "What Rouh did")
#: How long the one program may take over its part.
WORKER_TIMEOUT = 1800
STATE = "disk-cleanup.json"
HOST_NOTE = "host-cleanup.json"
BEFORE = re.compile(r"^workspace-saves\.before-(\d+)$")
WHY = ("Your limits of 9 December 2026: old copies and leftovers of finished work are removed every night, "
       "so the disk does not fill up again. Your files, the database and every job's record are never touched.")


def _data_dir() -> str:
    from .config import config

    return config.data_dir


def _size(path: str) -> int:
    if os.path.islink(path) or not os.path.isdir(path):
        try:
            return os.lstat(path).st_size
        except OSError:
            return 0
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
    return total


#: What each kind of thing removed is called, one and many.
NOUNS = {
    "backup": ("older backup made before an update", "older backups made before an update"),
    "image": ("old image", "old images"),
    "run": ("finished run folder", "finished run folders"),
    "cache": ("unused cache", "unused caches"),
    "staging": ("leftover off-site backup file", "leftover off-site backup files"),
    "workspace_copy": ("old workspace copy", "old workspace copies"),
    "landing": ("leftover copy from saving work", "leftover copies from saving work"),
    "worker": ("leftover in the worker", "leftovers in the worker"),
    "update": ("leftover of an update", "leftovers of an update"),
}


def noun(what: str, n: int = 1) -> str:
    one, many = NOUNS.get(what, (what, what))
    return one if n == 1 else many


def said_bytes(n: float) -> str:
    gb = n / 1024 ** 3
    if gb >= 10:
        return f"{gb:.0f} GB"
    if gb >= 0.1:
        return f"{gb:.1f} GB"
    return f"{n / 1024 ** 2:.0f} MB" if n >= 1024 ** 2 else "under 1 MB"


# ------------------------------------------------------------ the core's own part


def old_copies(data_dir: str, *, now: float, dry: bool) -> list[dict]:
    """``workspace-saves.before-*`` and ``landing-*`` in the data folder, older than OLD_COPY_DAYS."""
    from .config import config

    cut = now - OLD_COPY_DAYS * DAY
    places = {data_dir}
    if config.save_dir:
        places.add(os.path.dirname(os.path.abspath(config.save_dir)))
    gone: list[dict] = []
    for place in sorted(places):
        try:
            names = sorted(os.listdir(place))
        except OSError:
            continue
        for n in names:
            path = os.path.join(place, n)
            m = BEFORE.match(n)
            if m:
                when, what = float(m.group(1)), "workspace_copy"
            elif n.startswith("landing-"):
                try:
                    when = os.lstat(path).st_mtime
                except OSError:
                    continue
                what = "landing"
            else:
                continue
            if when > cut or os.path.islink(path) or not os.path.isdir(path):
                continue
            size = _size(path)
            if not dry:
                try:
                    shutil.rmtree(path)
                except OSError as exc:
                    log.warning("could not remove %s: %s", path, exc)
                    continue
            gone.append({"what": what, "name": n, "bytes": size})
    return gone


def offsite_leftovers(*, dry: bool) -> list[dict]:
    from . import offsite

    if dry:
        work = offsite.work_dir()
        try:
            names = os.listdir(work)
        except OSError:
            return []
        return [{"what": "staging", "name": n, "bytes": _size(os.path.join(work, n))}
                for n in sorted(names) if n.endswith(offsite.SUFFIX) or n.startswith("rouh-bundle-")]
    return [{"what": "staging", **g} for g in offsite.clear_leftovers()]


def host_cleared(data_dir: str, *, dry: bool) -> list[dict]:
    """What the machine's updater cleared since the last clean-up (`linux_stack.py`), read once."""
    path = os.path.join(data_dir, HOST_NOTE)
    try:
        with open(path, encoding="utf-8") as fh:
            note = json.load(fh)
    except (OSError, ValueError):
        return []
    out = [{"what": str(c.get("what") or "update")[:80], "name": str(c.get("name") or "")[:200],
            "bytes": int(c.get("bytes") or 0)} for c in (note.get("cleared") or []) if isinstance(c, dict)]
    if not dry:
        try:
            os.unlink(path)
        except OSError:
            pass
    return out


async def worker_part(*, dry: bool) -> dict:
    """The one program's part (`one/disk_cleanup.py`), or why it could not be asked."""
    from .one_client import OneClient

    try:
        got = await OneClient(timeout=WORKER_TIMEOUT).ask("disk_cleanup", dry=bool(dry))
    except Exception as exc:  # noqa: BLE001 - not there, not paired, or it said no: said in the row
        return {"error": f"the worker did not answer ({type(exc).__name__}: {str(exc)[:160]})"}
    return got if isinstance(got, dict) else {"error": "the worker's answer could not be read"}


# ------------------------------------------------------------ one night


async def run(*, dry: bool = False) -> dict:
    """One clean-up now. What went, each {"what", "name", "bytes"}, the total and what could not be done."""
    import asyncio

    now = time.time()
    data_dir = _data_dir()
    removed: list[dict] = []
    problems: list[str] = []
    for name, part in (("old copies", lambda: old_copies(data_dir, now=now, dry=dry)),
                       ("off-site staging", lambda: offsite_leftovers(dry=dry)),
                       ("the update's", lambda: host_cleared(data_dir, dry=dry))):
        try:
            removed += await asyncio.to_thread(part)
        except Exception as exc:  # noqa: BLE001 - one part never stops the rest
            log.exception("the nightly clean-up's %s part failed", name)
            problems.append(f"{name}: {type(exc).__name__}")
    worker = await worker_part(dry=dry)
    if worker.get("error"):
        problems.append(worker["error"])
    for r in worker.get("removed") or []:
        removed.append({"what": {"run folder": "run", "cache": "cache"}.get(r.get("what"), "worker"), "name": str(r.get("path") or ""), "bytes": int(r.get("bytes") or 0)})
    for name, why in (worker.get("skipped") or {}).items():
        problems.append(f"{name.replace('_', ' ')}: {why}")
    for name, why in list((worker.get("left") or {}).items())[:5]:
        problems.append(f"{name} was left: {why}")
    total = sum(r["bytes"] for r in removed)
    return {"at": now, "dry": dry, "removed": removed, "bytes": total, "problems": problems}


def summary(result: dict) -> tuple[str, str]:
    """The row's line and its detail: how much was freed, then each kind with its count and size."""
    removed = result.get("removed") or []
    kinds: dict[str, list[dict]] = {}
    for r in removed:
        kinds.setdefault(r["what"], []).append(r)
    if removed:
        line = f"Nightly clean-up freed {said_bytes(result['bytes'])}"
    else:
        line = "Nightly clean-up removed nothing"
    parts = [f"{len(rs)} {noun(what, len(rs))} ({said_bytes(sum(r['bytes'] for r in rs))})"
             for what, rs in sorted(kinds.items(), key=lambda kv: -sum(r["bytes"] for r in kv[1]))]
    line += (": " + ", ".join(parts) + ".") if parts else "."
    detail = [f"- {noun(r['what'])}: {r['name']} ({said_bytes(r['bytes'])})"
              for r in sorted(removed, key=lambda r: -r["bytes"])[:60]]
    if len(removed) > 60:
        detail.append(f"- and {len(removed) - 60} more")
    if result.get("problems"):
        detail.append("Not done this time: " + "; ".join(result["problems"])[:800])
    return line[:600], "\n".join(detail) or "Nothing was over its limit."


def record(who, result: dict) -> int:
    """The night's row in What Rouh did, when something went; a part that could not be done is said in it
    (and kept for `describe` either way), never as a notice of its own."""
    from . import unrestricted

    if not result.get("removed"):
        return 0
    line, detail = summary(result)
    return unrestricted.record(
        who, via="nightly", where="disk_cleanup", title="Nightly clean-up", tool="disk_cleanup",
        args={"freed_bytes": result["bytes"], "removed": len(result["removed"]),
              "limits": {"pre_update_backups": 2, "nightly_copies": NIGHTLY_COPIES, "offsite_staging": 0,
                         "old_copies_days": OLD_COPY_DAYS, "run_folders_days": 3, "caches_unused_days": 14}},
        what=line, why=WHY, result=detail, ok=True)


# ------------------------------------------------------------ each night, on Clockwork


def _state_path() -> str:
    return os.path.join(_data_dir(), STATE)


def kept() -> dict:
    try:
        with open(_state_path(), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(doc: dict) -> None:
    path = _state_path()
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    os.replace(tmp, path)


def ensure(who):
    """The nightly clean-up, a row of Rouh's own jobs on the owner's Clockwork, made once. A row they
    paused or moved stays as they left it, as the other nightly rows do."""
    from . import clock, reminders

    got = reminders.server_row(who, JOB)
    if got is not None:
        return got
    with clock.person(who):
        first = reminders.moment_of(AT)
    return reminders.add_server(who, job=JOB, title=JOB_TITLE, what=JOB_WHAT, first=first, repeat="daily")


def line(result: dict) -> str:
    """What the Clockwork row says the night did: what it freed, and where the list of it is."""
    freed, _ = summary(result)
    where = " Each one is in What Rouh did, on Permissions." if result.get("removed") else ""
    held = (" Not done this time: " + "; ".join(result["problems"])[:300] + ".") if result.get("problems") else ""
    return (freed + where + held)[:900]


async def nightly(who, trying: bool = False) -> str:
    """One night's clean-up, at its time on Clockwork: removed, its row written into What Rouh did, and
    the line the Clockwork row shows."""
    import asyncio

    result = await run()
    ident = await asyncio.to_thread(record, who, result)
    await asyncio.to_thread(_keep, {"at": result["at"], "bytes": result["bytes"], "removed": len(result["removed"]),
                                    "problems": result["problems"], "row": ident, "tried": bool(trying)})
    said = line(result)
    log.info("nightly clean-up: %s", said)
    return said


def describe() -> dict[str, Any]:
    """The last night's clean-up, as kept, for whoever asks how the disk is looked after."""
    got = kept()
    if not got.get("at"):
        return {"human": "The nightly clean-up has not run yet."}
    return {**got, "human": f"The last nightly clean-up freed {said_bytes(got.get('bytes') or 0)}"
                            + (f"; not done: {'; '.join(got['problems'])}" if got.get("problems") else ".")}
