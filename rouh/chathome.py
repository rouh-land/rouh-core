"""Chats, the home of Rouh: every conversation in one plain list, and what waits on the person.

Petar, 17 December 2026, after Maria, the first person other than him with a Rouh of her own, got lost
in one General chat that forked by itself and in chats that moved into tasks without her seeing it:
the first screen on a phone and at a desk is the list of chats, newest first, one topic per chat,
nothing hidden and nothing moving (designs/chats-first/).

`read(who)` is one page of what that screen draws, read when the screen is open (`GET /api/chathome`,
`app/chathome.js`), again when the chats change, and for the next page as the person scrolls:

- `chats`: the 50 chats at the top of the list (`PAGE`), most recently used first, General among them
  as an ordinary chat, and every sub-chat under them (a fork, `rouh/forks.py`) with `parent`, the chat
  it came off, so the list can draw it under that chat. `more` and `after` say whether there are more
  and how to ask for them (Petar, 17 December 2026: "we shouldn't list all chats. Load 50 root level
  chats. And their children").
- Each carries only what its row draws (Petar, the same day: "don't load the full chat, load just the
  minimum we need"): its id, title (its emoji is in it), when it was made and last used, `color` (its
  project's colour, a sub-chat's parent's when it has none), the task it is filed in (`task`, `number`,
  `task_title`), `jobs`, the jobs started from it still going (how many, and since when), and `state`:
  `needs` when something of it waits on the person, `working` while a job of it runs, `done` when its
  last job finished in the last day, or "". The page adds the chats being answered this instant
  (`answering` on `chats`), which are working too. No message is read: the line that said how its last
  message began is gone ("Does not give me any meaningful information").

What waits on the person is no section of its own (Petar, 17 December 2026: "Needs you definitely
shouldn't exist as a section ... a chat that needs me, can have a yellow tag"): it is only each chat's
`needs` state.

It is read by every screen, beside whatever Rouh is answering, so it asks the database few questions and
only for what a row draws: each question costs some 20 ms of waiting for Python's lock behind a busy chat
turn, and it took up to 14 s while it read every task, link and job whole (30 December 2026).

Read only: nothing here writes, and a part that fails leaves its field empty rather than the screen.
"""
from __future__ import annotations

import logging
import time

from django.db.models import Exists, F, OuterRef, Subquery

log = logging.getLogger("rouh.chathome")

#: How many chats at the top of the list one read carries, with all their sub-chats (Petar, 17 December
#: 2026: "we shouldn't list all chats. Load 50 root level chats. And their children"). The page asks for
#: the next ones as the person scrolls; Search finds every chat whatever is loaded.
PAGE = 50

#: The most a page may ask for at once: what it already shows, read again when the chats change.
MOST = 500

#: How long a chat whose last job finished says done.
DONE_FOR = 24 * 3600.0

_RUNNING = frozenset({"starting", "running", "queued", "saving"})


def _chat_of(run_id: str):
    """The chat a run was started from (`runs.chats_of`), as part of the query whose column `run_id` names
    the run: whoever asks keeps only the chats of the list, which are known to be there."""
    from .models.objects import Link

    return Subquery(Link.objects.filter(rel="from", src_type="run", dst_type="chat", src_id=OuterRef(run_id))
                    .order_by("-created_at", "-id").values("dst_id")[:1])


def _jobs(chat_ids: set[str]) -> dict[str, dict]:
    """The jobs of each chat, of the newest `runs.LIMIT`: running ones counted, the oldest start kept,
    whether one waits on the person, and when the last one finished.

    Only the columns a job's state is worked out from: its brief and the rest of it are some thousands of
    letters a job, and this is read every time the chats change (30 December 2026)."""
    from . import heartbeat, runs
    from .models.objects import Run

    now = time.time()
    out: dict[str, dict] = {}
    for row in (Run.objects.filter(parent_run__isnull=True).order_by("-started_at", "-id")
                .annotate(chat=_chat_of("id"))
                .values_list("state", "phase", "policy", "exit_code", "started_at", "ended_at", "chat",
                             named=True)[:runs.LIMIT]):
        chat = row.chat
        if not chat or chat not in chat_ids or chat in heartbeat.CHATS:
            continue
        word = runs.status_of(row)
        if word not in _RUNNING and word != "waiting" and not (word == "done" and row.ended_at):
            continue
        mine = out.setdefault(chat, {"n": 0, "since": None, "waiting": False, "done_at": None})
        if word in _RUNNING:
            mine["n"] += 1
            start = row.started_at or now
            mine["since"] = start if mine["since"] is None else min(mine["since"], start)
        elif word == "waiting":
            mine["waiting"] = True
        else:
            mine["done_at"] = max(mine["done_at"] or 0.0, float(row.ended_at))
    return out


def _asking(tasks: list) -> set[str]:
    """Which of these tasks (`_filed`) wait on the person, by id: waiting, or with a question, and
    the question as it is asked now not answered. A task's notes are opened only when its meta has no
    question and something was answered on it, which is when the words matter."""
    from . import answering, owning, waiting

    asked: dict[str, str] = {}
    said: set[str] = set()
    root = ""
    for task in tasks:
        line = str(task.question.get("ask") or "").strip() if isinstance(task.question, dict) else ""
        if task.state != "waiting" and not line:
            continue
        if task.said:
            said.add(task.id)
            root = root or owning._workspace()
            if not line and task.folder and root:
                notes = waiting.ask_of(root, task.folder)
                line = notes.line if notes else ""
        asked[task.id] = line
    return set(asked) - (set(answering.answers_to({i: asked[i] for i in said})) if said else set())


def _needs(who, rows: list[dict], tasks: list) -> set[str]:
    """The chats of the list something waits on the person in: waiting tasks/questions and pending decisions
    take precedence over a finished run. `tasks` are the ones those chats are filed in (`_filed`).

    Resolve the displayed chats through ownership and decision sources, never their titles.
    A decision may outlive its run; actions and chat/task links count too.
    """
    from urllib.parse import parse_qs, unquote, urlsplit

    from . import decisions, heartbeat
    from .models import Decision

    shown = {r["id"] for r in rows}
    by_task: dict[str, set[str]] = {}
    for r in rows:
        if r.get("task"):
            by_task.setdefault(r["task"], set()).add(r["id"])
    asking = _asking(tasks)
    needs: set[str] = set()
    for task in tasks:
        if task.id in asking:
            needs.update(by_task.get(task.folder, ()))
        by_task[task.id] = by_task.get(task.folder, set())
    if who is None:
        return needs
    now = time.time()
    # bounded: only what waits on the person's answer, and only what says where it belongs
    pending = [d for d in Decision.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id),
                                                  status__in=decisions.ANSWERABLE)
               .annotate(chat=_chat_of("source_id"))
               .values_list("source", "source_id", "link", "status", "snoozed_until", "risk", "batch", "chat",
                            named=True)
               if not (d.status == decisions.SNOOZED and (d.snoozed_until or 0) > now)]
    longest = sorted((t for t in tasks if t.folder), key=lambda t: len(t.folder), reverse=True)
    theirs: list[tuple] = []
    for d in pending:
        source_id = str(d.source_id or "")
        at: set[str] = set()
        if d.source == "run":
            if d.chat not in heartbeat.CHATS:
                at.add(d.chat)
        elif d.source in ("task", "goal"):
            at.update(by_task.get(source_id, ()))
        elif d.source == "chat":
            at.add(source_id)
        link = urlsplit(d.link or "")
        path = unquote(link.path)
        if path.startswith("/chat/"):
            at.add(path.removeprefix("/chat/").split("/")[0])
        at.update(parse_qs(link.query).get("chat", ()))
        if path.startswith("/task/"):
            folder = path.removeprefix("/task/").strip("/")
            for task in longest:
                if folder == task.folder or folder.startswith(task.folder + "/"):
                    at.update(by_task[task.folder])
                    break
        at &= shown
        if at:
            theirs.append((d, at))
    return needs | _not_delegated(who, theirs, needs, {t.folder: t.id for t in longest})


def _not_delegated(who, found: list[tuple], needs: set[str], known: dict[str, str]) -> set[str]:
    """The chats of these decisions, but for a decision a trusted contact makes by the owner's grant
    (`decisions.delegated`), which waits on them and not on the owner.

    Who decides what is worked out from every task's access, so it is asked only about a decision a
    contact could make at all and whose chat is not marked by something else already. `known` is the id
    of each task of the list by its folder, which a goal step's decision names."""
    from . import delegation

    out: set[str] = set()
    maybe: list[tuple] = []
    for d, chats in found:
        if d.source in delegation.DECISION_SOURCES and not delegation.never_for_decision(d):
            maybe.append((d, chats))
        else:
            out |= chats
    maybe = [(d, chats) for d, chats in maybe if chats - out - needs]

    def theirs(d, scopes) -> bool:
        ident = known.get(d.source_id) if d.source == "goal" else None
        if ident:
            return any(s.covers_task(ident) for s in scopes)
        return delegation.decider_of(d, scopes) is not None

    if not maybe:
        return out
    try:
        scopes = delegation.deciders_lately(who.user_id, who.org_id)
        return out.union(*(chats for d, chats in maybe if not theirs(d, scopes)))
    except Exception:  # noqa: BLE001 - as `decisions.delegated`: the owner's until it can be read
        log.exception("who decides the decisions could not be read for the home")
        return out.union(*(chats for _d, chats in maybe))


def _hidden() -> set[str]:
    """The chats no list shows: an incognito chat and a free chat (Free Chat's own list has those). An
    archived one is not shown either; the queries that read the chats leave it out."""
    from . import freechat, incognito

    return incognito.ids() | freechat.ids()


#: The columns of `chat` a row is made of, and nothing else: no message, no setting of the chat.
_COLS = ("id", "title", "last_activity", "created_at")


def _row(r: dict) -> dict:
    from . import conversations

    title = (r["title"] or "").strip()
    if conversations.is_untitled(title):
        title = ""
    return {"id": r["id"], "title": title or conversations.UNTITLED, "updated_at": r["last_activity"],
            "created_at": r["created_at"], "parent": ""}


def _roots(limit: int, after: tuple[float, str] | None, hidden: set[str], laid: set[str]) -> tuple[list[dict], bool]:
    """The chats at the top of the list, most recently used first, from just after `after` (the last one
    the page has: when it was used, and its id): every chat but a sub-chat still under the chat it came
    off. Whether there are more after them."""
    from django.db.models import Q

    from .models.objects import Chat as ChatTable

    rows = ChatTable.objects.exclude(id__in=hidden | laid).exclude(incognito=True).exclude(state="archived")
    if after is not None:
        at, ident = after
        rows = rows.filter(Q(last_activity__lt=at) | Q(last_activity=at, id__gt=ident))
    got = list(rows.order_by("-last_activity", "id").values(*_COLS)[: limit + 1])
    return [_row(r) for r in got[:limit]], len(got) > limit


def _subs(top: list[str], parents: dict[str, str], hidden: set[str]) -> list[dict]:
    """Every sub-chat under these chats, at any depth, each with `parent`, the chat it came off."""
    from .models.objects import Chat as ChatTable

    kids: dict[str, list[str]] = {}
    for chat, parent in parents.items():
        kids.setdefault(parent, []).append(chat)
    wanted: dict[str, str] = {}
    todo = list(top)
    while todo:
        here = todo.pop()
        for k in kids.get(here, ()):
            if k not in wanted and k not in hidden and k not in top:
                wanted[k] = here
                todo.append(k)
    if not wanted:
        return []
    out = []
    for r in (ChatTable.objects.filter(id__in=list(wanted)).exclude(incognito=True)
              .order_by("-last_activity", "id").values(*_COLS)):
        row = _row(r)
        row["parent"] = wanted[r["id"]]
        out.append(row)
    return out


def _filed(rows: list[dict]) -> list:
    """Each chat's task (its folder, number and name) and colour, as its task's or project's mark has it
    everywhere else: the colour of the nearest project above the task it is filed in, or above the project
    it sits in (`project_colors`), a name of the palette or a hex; a sub-chat with none of its own takes
    its parent's (Petar, 17 December 2026: "consider using the color of the chat, which I believe usually
    comes from the project color"). "" for a chat in nothing coloured. Only the projects and what these chats
    are under are read, never the whole tree. Gives back those tasks, with what `_needs` asks of them: the
    state, the question of the meta and whether anything was ever answered (`said`)."""
    from . import conversations
    from .models import TaskAnswer
    from .models.objects import Task
    from .objectindex_shared import colours_over

    owner, colour_of = colours_over("chat", [r["id"] for r in rows])
    # bounded: the tasks these chats are filed in, and of a task's meta its question alone
    tasks = {t.id: t for t in Task.objects.filter(id__in={s for t, s in owner.values() if t == "task"})
             .annotate(question=F("meta__question"), said=Exists(TaskAnswer.objects.filter(task_id=OuterRef("id"))))
             .values_list("id", "folder", "number", "title", "state", "question", "said", named=True)}
    for r in rows:
        kind, src = owner.get(r["id"], ("", ""))
        task = tasks.get(src) if kind == "task" else None
        r["task"] = task.folder if task else ""
        r["number"] = task.number if task else None
        r["task_title"] = task.title if task else ""
        if task is not None:
            r["title"] = conversations._unnumbered(r["title"], task.number)
        r["color"] = colour_of(src)
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        if not r["color"] and r.get("parent") in by_id:
            r["color"] = by_id[r["parent"]].get("color", "")
    return list(tasks.values())


def _after(text: str | None) -> tuple[float, str] | None:
    """The page's "after this one" (`<when it was used> <id>`), or None for the top of the list."""
    if not text:
        return None
    at, _, ident = str(text).partition(" ")
    try:
        return float(at), ident
    except ValueError:
        return None


def read(who, *, limit: int = PAGE, after: str | None = None) -> dict:
    """One page of the Chats screen: `limit` chats from the top of the list (or from just after `after`),
    each with every sub-chat under it, and only what a row draws (the module's own words say what each
    part is). `more` says whether there are chats after these, and `after` is what to ask for them with."""
    from . import conversations
    from .models.objects import ChatFork

    limit = max(1, min(int(limit or PAGE), MOST))
    try:
        conversations.store()
    except Exception:  # noqa: BLE001
        pass
    hidden = _hidden()
    parents: dict[str, str] = {}
    # bounded: three short columns a sub-chat, which say where each sits: 2 ms for the 700 there are
    for chat, parent, state in (ChatFork.objects.filter(cut_at__isnull=True)
                                .values_list("chat_id", "parent_id", "chat__state")):
        parents[chat] = parent
        if state == "archived":
            hidden.add(chat)
    try:
        top, more = _roots(limit, _after(after), hidden, set(parents))
    except Exception:  # noqa: BLE001
        log.exception("the chats could not be read for the home")
        top, more = [], False
    try:
        subs = _subs([r["id"] for r in top], parents, hidden)
    except Exception:  # noqa: BLE001
        log.exception("the sub-chats could not be read for the home")
        subs = []
    rows = top + subs
    tasks: list = []
    try:
        tasks = _filed(rows)
    except Exception:  # noqa: BLE001
        log.exception("the tasks and colours could not be read for the home")
        for r in rows:
            r.setdefault("task", "")
            r.setdefault("number", None)
            r.setdefault("task_title", "")
            r.setdefault("color", "")
    try:
        from . import first_true

        first_true.tell_apart(who, rows)
    except Exception:  # noqa: BLE001
        log.exception("the chats with one name could not be told apart")
    now = _stated(who, rows, tasks)
    last = top[-1] if top else None
    # There is no General since 17 December 2026 (`conversations.GENERAL`): "" says so to the page.
    return {"chats": rows, "general": "", "now": now, "more": more,
            "after": f"{last['updated_at']!r} {last['id']}" if (more and last) else ""}


def _stated(who, rows: list[dict], tasks: list) -> float:
    """Each row's jobs and state, "needs" (a task, question, job or decision waits on the person), "working", "done" (a
    job finished in the last `DONE_FOR`) or "". `who` None reads no decisions, only the tasks and jobs. The time now."""
    ids = [r["id"] for r in rows]
    try:
        jobs = _jobs(set(ids))
    except Exception:  # noqa: BLE001
        log.exception("the jobs could not be read for the home")
        jobs = {}
    waits: set[str] = set()
    try:
        waits = _needs(who, rows, tasks)
    except Exception:  # noqa: BLE001
        log.exception("the tasks and decisions waiting on the person could not be read")
    now = time.time()
    for r in rows:
        job = jobs.get(r["id"]) or {}
        r["jobs"] = {"n": job["n"], "since": job["since"]} if job.get("n") else None
        if r["id"] in waits or job.get("waiting"):
            r["state"] = "needs"
        elif job.get("n"):
            r["state"] = "working"
        elif job.get("done_at") and now - job["done_at"] < DONE_FOR:
            r["state"] = "done"
        else:
            r["state"] = ""
    return now


def faces(rows: list[dict]) -> None:
    """What a Chats card draws, put on rows that name a chat by `id`: its task, colour, jobs and state, as
    the list has them. For the sub-chat cards in a conversation (`forks.children`), which are the same
    cards (Petar, 17 December 2026: "you have a model - the new chats page"). A row with a `parent` in the
    same list takes its colour when it has none."""
    if not rows:
        return
    tasks: list = []
    try:
        tasks = _filed(rows)
    except Exception:  # noqa: BLE001
        log.exception("the tasks and colours of the sub-chats could not be read")
    try:
        _stated(None, rows, tasks)
    except Exception:  # noqa: BLE001
        log.exception("the state of the sub-chats could not be read")


__all__ = ["faces", "read"]
