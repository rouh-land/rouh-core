"""What Rouh is changing while it evolves: the lines under the yellow Evolving tag.

‹owner›, 30 December 2026: "When you are evolving, I would love to be able to see what is evolving. In mobile
it can be behind a tap of the evolving yellow tag. In tablet and computer, it can be directly a few lines
underneath In yellow again. Chat from where this comes and what is being changed".

The tag shows while Rouh is down (`rouh/restarts.py`), when nothing can be asked of it. So the answer goes ahead
of it, on the ``evolving`` message every open page is sent as Rouh is about to be stopped, and the page draws it
once the connection goes (`app/offline.js`).

**What is changing** is every commit between the code this process runs and the code now in its place: whoever
puts a change live moves the code first and restarts Rouh after (`guard/rouh_guard/changes.py`, `update-all.sh`).
Those of one run are one line, in the sentence written when the run started (`rouh/runsummary.py`). It is worked
out the second the code moves (`look`, from `answers_now.watch`), and Rouh says it is ready only once it is, or
after five seconds, because the restart comes within a second of that.

**Where it comes from** is the chat the run was asked in (`runs.chat_of`), else what started it: a nightly run, a
repair, a Rouh update.

**Who is told what.** A tab is told a chat's name, and the sentence written from what was asked in it, only when
the person on it may open that chat (`may_open`). Anybody else reads what the change itself says and "A chat you
cannot open". A device (the robot) draws no tag and is told nothing of it.

**Kept for whoever was not told** (``FILE``, in the data folder). A phone asleep as Rouh went heard nothing, and nor
did a browser opened meanwhile. So what is changing is also written down, as the owner may read it and as anybody
else may: the rescue service gives the first to the owner's own signed-in browser and to nobody else
(`guard/rescue/service.py`), and the Rouh that starts next says it on its handshake (`last`), to a page that comes
back having slept through it all. The next Rouh takes the file away once it is up.

**The release's own bookkeeping** (its changelog and its number) is no change to name beside others, but on the
Creator Rouh it comes as a restart of its own. On 31 December 2026 one did, Rouh said nothing of what it was, and
‹owner› got a paragraph in its place: "I am not supposed to get a block of text with useless info. The main things
are the things I had before- what feature is coming up and from which plan". So alone it is said for what it is.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import threading
import time
from pathlib import Path

log = logging.getLogger("rouh.evolving")

#: How many changes the tag names; the rest are counted.
MOST = 3
#: How many commits are read: more than this is a release that has been waiting for days.
READ = 300
#: How much of a change is said.
WORDS = 200

#: What a chat that may not be named is called, and an incognito one, whose name is kept nowhere.
CLOSED = "A chat you cannot open"
INCOGNITO = "An incognito chat"
#: A job nobody asked for in a chat, and a change no job made.
NO_CHAT = "A job started outside any chat"
BY_HAND = "Made by hand"
#: What Rouh starts by itself, where the name it has elsewhere is a builder's word (a tester, 30 December 2026: "I
#: don't know what refactoring is").
SOURCES = {"nightly-refactor": "Rouh's nightly tidy-up"}

#: The release's own bookkeeping, which changes nothing in Rouh.
_BOOKKEEPING = re.compile(r"\[skip ci\]")
#: Its changelog's commit, by the number it writes down (`.github/workflows/code-release.yml`).
_CHANGELOG = re.compile(r"^Changelog: Rouh (\d+\.\d+\.\d+)\b")
#: The nightly patch job's commits, whose words are a list of libraries (`deploy/container/base_patch.py`).
_BASE = re.compile(r"^base \d+\.\d+\.\d+\b", re.I)

#: What is changing, kept over the restart, and how long it is about the start that follows.
FILE, FILE_FOR = "evolving.json", 20 * 60
#: How long a Rouh that is back says what the restart before it changed.
BACK_FOR = 10 * 60

_lock = threading.Lock()
_known: dict = {"head": None, "changes": []}
#: The run each commit on its way in is from, by commit: the landings' own file is written only once the
#: protected core has answered, and by then the code may have moved (`codechanges.take`).
_handed: dict[str, str] = {}
#: What the restart that started this Rouh changed, from FILE: None until it was read.
_before: dict | None = None


def handed(run_id: str, commits: list[str]) -> None:
    """These commits, about to be put live, are this run's."""
    if run_id:
        _handed.update(dict.fromkeys(commits, run_id))


# --- working it out ----------------------------------------------------------------------------------


def look() -> list[dict]:
    """What the code in place would change in the Rouh that runs: [] while they are the same.

    Worked out once for each commit the code moves to; between those it reads one small file of git's."""
    from . import version

    head = version.full_revision()
    with _lock:
        if head != _known["head"]:
            try:
                changes = _changes(head)
            except Exception:  # noqa: BLE001 - the tag then says Evolving alone, as it always did
                log.exception("what Rouh is about to change could not be told")
                changes = []
            _before_this()      # read before it is written over, or taken away
            _keep(head, changes)
            _known.update(head=head, changes=changes)
        return _known["changes"]


def known() -> bool:
    """Whether what the code in place would change has been worked out."""
    from . import version

    return _known["head"] == version.full_revision()


def _path() -> Path:
    from .config import config

    return Path(config.data_dir) / FILE


def _keep(head: str, changes: list[dict]) -> None:
    """What is changing written down for the time Rouh is away, or taken away when nothing is."""
    from .tenancy import DEFAULT_ORG_ID

    path = _path()
    try:
        if not changes:
            path.unlink(missing_ok=True)
            return
        tmp = path.with_name(f".{FILE}.{os.getpid()}.tmp")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as fh:
            json.dump({"at": time.time(), "head": head, "org": str(DEFAULT_ORG_ID), "own": _told(changes, lambda _c: True),
                       "others": _told(changes, lambda _c: False)}, fh)
        tmp.replace(path)
    except OSError:
        log.warning("what Rouh is about to change could not be kept", exc_info=True)


def _before_this() -> dict:
    """What the restart that started this Rouh changed, {} when that is not known."""
    global _before
    if _before is None:
        from . import version

        try:
            kept = json.loads(_path().read_text())
            running = version.REVISION
            fits = bool(running) and str(kept["head"]).startswith(running) and time.time() - kept["at"] < FILE_FOR
            _before = kept if fits else {}
        except (OSError, ValueError, KeyError, TypeError):
            _before = {}
    return _before


def last(me) -> dict | None:
    """What the restart that started this Rouh changed, as this person may read it: for a page that comes back
    from it and was never told. None once that is a while ago, or when it is not known."""
    from . import restarts

    if time.time() * 1000 - restarts.STARTED > BACK_FOR * 1000:
        return None
    kept = _before_this()
    return (kept.get("own") if me is not None and str(me.org_id) == kept.get("org") else kept.get("others")) or None


def _changes(head: str) -> list[dict]:
    from . import genelog, version

    running = version.REVISION
    if not head or not running or head.startswith(running):
        return []
    if not genelog.gitutil_ancestor(running, head):
        return [_entry("Rouh goes back to an earlier version of itself", "An undo of the newest changes")]
    every = genelog.history(running, READ)
    commits = [c for c in every if not _BOOKKEEPING.search(c["subject"])]
    marks = genelog.release_marks()
    landed = {**genelog.landings(), **_handed}
    runs_of: dict[str, list[dict]] = {}
    out: list[dict] = []
    for c in reversed(commits):
        run = "" if genelog.is_release(c, marks) else landed.get(c["sha"], "")
        if run:
            runs_of.setdefault(run, []).append(c)
        elif genelog.is_release(c, marks):
            out.append(_entry(_said(c), "A Rouh update"))
        elif _BASE.match(c["subject"]):
            out.append(_entry("The software Rouh runs on is brought up to date", "Rouh's nightly update"))
        else:
            out.append(_entry(_said(c), BY_HAND))
    # What says the same twice (two nights' updates of the same kind) is said once.
    out = [_of_run(run, rows) for run, rows in runs_of.items()] + out
    out = list({(e["chat"], e["from"], e["what"]): e for e in out}.values())
    numbers = [m.group(1) for m in (_CHANGELOG.match(c["subject"]) for c in every) if m]
    if not out and numbers:
        out = [_entry(f"Only the version number changes, to {numbers[-1]}", "Rouh's release notes")]
    # The person's own first, and what shares a source together, so the page says that source once.
    first = {source: n for n, source in reversed(list(enumerate((e["chat"], e["from"]) for e in out)))}
    out.sort(key=lambda e: (not e["chat"], first[(e["chat"], e["from"])]))
    return out


def _entry(what: str, source: str, *, chat: str = "", plain: str = "", icon: str = "", task: str = "") -> dict:
    """`what` and `from` as whoever may open `chat` reads them, with the chat's own icon and the task it is part of;
    `plain` is what the change says of itself."""
    return {"what": what, "from": source, "chat": chat, "plain": plain or what, "icon": icon, "task": task}


def _icon(chat: str) -> str:
    """The icon in front of a chat's title, as the list of chats shows it."""
    from . import conversations, runs

    got = runs._ICON_IN_FRONT.match(str((conversations.chat(chat) or {}).get("title") or ""))
    return got.group(0).strip() if got else ""


def _task(words: dict) -> str:
    """The task a chat is part of, by its number and its name."""
    name, number = str(words.get("task_name") or ""), words.get("step_number") or words.get("task_number")
    return f"{number} {name}" if name and number else name


def _said(c: dict) -> str:
    """A commit's own first line, in the words Built for you says it in."""
    from . import builtforyou

    return builtforyou._cut(builtforyou._plain(builtforyou.what_built(c["subject"])), WORDS) or "A change to Rouh"


def _of_run(run_id: str, commits: list[dict]) -> dict:
    from . import genelog, incognito, runs, task_origin
    from .models import Run

    plain = _said(commits[-1])
    row = Run.objects.filter(id=run_id).values("summary", "title", "made_by").first()
    if row is None:
        return _entry(plain, NO_CHAT)
    what = str(row["summary"] or row["title"] or "").strip() or plain
    chat = runs.chat_of(run_id)
    if chat and incognito.quiet(chat):
        return _entry(plain, INCOGNITO)
    if chat:
        words = runs.chat_words(chat)
        name, task = str(words.get("run_name") or ""), _task(words)
        if name in ("", "This chat"):
            name, task = task or "A chat with no name", ""
        return _entry(what, name, chat=chat, plain=plain, icon=_icon(chat), task=task)
    if str(row["made_by"]).startswith(task_origin.PROCESS):
        name = str(row["made_by"])[len(task_origin.PROCESS):]
        return _entry(what, SOURCES.get(name) or task_origin.process_words(name))
    kind = genelog.source_of(commits[-1])["from"]
    return _entry(what, genelog.SOURCES[kind] if kind in ("feedback", "mutation") else NO_CHAT)


# --- telling it --------------------------------------------------------------------------------------


def may_open(me, chat: str) -> bool:
    """Whether the person on a tab may open this chat. The chats are the installation's own organisation's,
    and nobody a page was only shared with opens any (`rouh/web/consumers.py` gives them no socket)."""
    from .tenancy import DEFAULT_ORG_ID

    return bool(chat) and me is not None and me.org_id == DEFAULT_ORG_ID


def for_person(changes: list[dict], me) -> dict:
    """The `evolving` message for one person: `changes`, each {"what", "from"} and, when it comes from a chat they
    may open, `chat`, its `icon` and its `task`; and `more`, how many are not named."""
    return {"type": "evolving", **_told(changes, lambda chat: may_open(me, chat))}


def _told(changes: list[dict], opens) -> dict:
    said = []
    for e in changes[:MOST]:
        if not e["chat"]:
            said.append({"what": e["what"], "from": e["from"]})
        elif opens(e["chat"]):
            said.append({k: e[k] for k in ("what", "from", "chat", "icon", "task") if e.get(k)})
        else:
            said.append({"what": e["plain"], "from": CLOSED})
    return {"changes": said, "more": max(0, len(changes) - MOST)}


async def tell(tabs) -> None:
    """Every open page told that Rouh is about to start again, and what for.

    The word itself never waits: when what is changing is not worked out yet, the pages hear that Rouh is going
    first and what is changing after it."""
    from . import version

    tabs = [t for t in list(tabs) if not t.closed]
    if _known["head"] != await asyncio.to_thread(version.full_revision):
        await _send(tabs, lambda _tab: {"type": "evolving"})
        await asyncio.to_thread(look)
    await _send(tabs, lambda tab: {"type": "evolving"} if tab.device is not None or not _known["changes"]
                else for_person(_known["changes"], tab.me))


async def _send(tabs, message) -> None:
    for tab in tabs:
        try:
            await tab.emit(message(tab))
        except Exception:  # noqa: BLE001 - one tab on a dead line never keeps the word from the next
            log.debug("a page could not be told that Rouh is evolving", exc_info=True)
