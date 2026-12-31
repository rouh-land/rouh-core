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
"""
from __future__ import annotations

import asyncio
import logging
import re
import threading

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
#: The nightly patch job's commits, whose words are a list of libraries (`deploy/container/base_patch.py`).
_BASE = re.compile(r"^base \d+\.\d+\.\d+\b", re.I)

_lock = threading.Lock()
_known: dict = {"head": None, "changes": []}
#: The run each commit on its way in is from, by commit: the landings' own file is written only once the
#: protected core has answered, and by then the code may have moved (`codechanges.take`).
_handed: dict[str, str] = {}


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
            _known.update(head=head, changes=changes)
        return _known["changes"]


def known() -> bool:
    """Whether what the code in place would change has been worked out."""
    from . import version

    return _known["head"] == version.full_revision()


def _changes(head: str) -> list[dict]:
    from . import genelog, version

    running = version.REVISION
    if not head or not running or head.startswith(running):
        return []
    if not genelog.gitutil_ancestor(running, head):
        return [_entry("Rouh goes back to an earlier version of itself", "An undo of the newest changes")]
    commits = [c for c in genelog.history(running, READ) if not _BOOKKEEPING.search(c["subject"])]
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
    # The person's own first, and what shares a source together, so the page says that source once.
    first = {source: n for n, source in reversed(list(enumerate((e["chat"], e["from"]) for e in out)))}
    out.sort(key=lambda e: (not e["chat"], first[(e["chat"], e["from"])]))
    return out


def _entry(what: str, source: str, *, chat: str = "", plain: str = "") -> dict:
    """`what` and `from` as whoever may open `chat` reads them; `plain` is what the change says of itself."""
    return {"what": what, "from": source, "chat": chat, "plain": plain or what}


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
        name = str(words.get("run_name") or "")
        if name in ("", "This chat"):
            name = str(words.get("task_name") or "") or "A chat with no name"
        return _entry(what, name, chat=chat, plain=plain)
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
    """The `evolving` message for one person: `changes`, each {"what", "from"} and `chat` when it opens one,
    and `more`, how many are not named."""
    said = []
    for e in changes[:MOST]:
        if not e["chat"]:
            said.append({"what": e["what"], "from": e["from"]})
        elif may_open(me, e["chat"]):
            said.append({"what": e["what"], "from": e["from"], "chat": e["chat"]})
        else:
            said.append({"what": e["plain"], "from": CLOSED})
    return {"type": "evolving", "changes": said, "more": max(0, len(changes) - MOST)}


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
