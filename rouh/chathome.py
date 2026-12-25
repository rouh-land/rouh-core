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

Read only: nothing here writes, and a part that fails leaves its field empty rather than the screen.
"""
from __future__ import annotations

import logging
import time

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


def _jobs(chat_ids: set[str]) -> tuple[dict[str, dict], list[dict]]:
    """The jobs of each chat (running ones counted, the oldest start kept, whether one waits on the person,
    and when the last one finished), and every job that waits on the person."""
    from . import runs

    out: dict[str, dict] = {}
    waiting: list[dict] = []
    rows = runs.all_runs(limit=runs.LIMIT, parent=None)
    chats = runs.chats_of([r.id for r in rows])
    now = time.time()
    for row in rows:
        word = runs.status_of(row)
        chat = chats.get(row.id, "")
        if word == "waiting":
            waiting.append({"run": row.id, "name": row.title or "A job", "chat": chat,
                            "at": row.updated_at or row.started_at})
        if not chat or chat not in chat_ids:
            continue
        mine = out.setdefault(chat, {"n": 0, "since": None, "waiting": False, "done_at": None})
        if word in _RUNNING:
            mine["n"] += 1
            start = row.started_at or now
            mine["since"] = start if mine["since"] is None else min(mine["since"], start)
        elif word == "waiting":
            mine["waiting"] = True
        elif word == "done" and row.ended_at:
            mine["done_at"] = max(mine["done_at"] or 0.0, float(row.ended_at))
    return out, waiting


def _needs(who, rows: list[dict]) -> set[str]:
    """Waiting tasks/questions and pending decisions take precedence over a finished run.

    Resolve the displayed chats through ownership and decision sources, never their titles.
    A decision may outlive its run; actions and chat/task links count too.
    """
    from urllib.parse import parse_qs, unquote, urlsplit

    from . import answering, decisions, owning, runs
    from .models.objects import Task
    from .models.rest import Decision

    by_task: dict[str, set[str]] = {}
    for r in rows:
        if r.get("task"):
            by_task.setdefault(r["task"], set()).add(r["id"])
    tasks = list(Task.objects.filter(folder__in=by_task).values("id", "folder", "state", "meta"))
    asked = {}
    for task in tasks:
        question = (task["meta"] or {}).get("question") or {}
        line = str(question.get("ask") or "").strip() if isinstance(question, dict) else ""
        if task["state"] == "waiting" or line:
            if not line and task["folder"]:
                root = owning._workspace()
                if root:
                    _question, _notes, line = answering.asked_of(root, task["folder"])
            asked[task["id"]] = line
    answered = answering.answers_to(asked) if asked else {}
    needs = set()
    for task in tasks:
        if task["id"] in asked and task["id"] not in answered:
            needs.update(by_task[task["folder"]])
        by_task[task["id"]] = by_task[task["folder"]]
    if who is None:
        return needs
    pending = list(Decision.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id),
                                           status__in=decisions.ANSWERABLE)
                   .values("id", "source", "source_id", "link", "status", "snoozed_until"))
    chat_of_run = runs.chats_of([str(d["source_id"]) for d in pending if d["source"] == "run"])
    delegated = decisions.delegated(who)
    now = time.time()
    for d in pending:
        if d["id"] in delegated or (d["status"] == decisions.SNOOZED and (d["snoozed_until"] or 0) > now):
            continue
        source_id = str(d["source_id"] or "")
        if d["source"] == "run" and chat_of_run.get(source_id):
            needs.add(chat_of_run[source_id])
        if d["source"] in ("task", "goal"):
            needs.update(by_task.get(source_id, ()))
        if d["source"] == "chat":
            needs.add(source_id)
        link = urlsplit(d["link"] or "")
        path = unquote(link.path)
        if path.startswith("/chat/"):
            needs.add(path.removeprefix("/chat/").split("/")[0])
        needs.update(parse_qs(link.query).get("chat", ()))
        if path.startswith("/task/"):
            folder = path.removeprefix("/task/").strip("/")
            for task in sorted(tasks, key=lambda t: len(t["folder"]), reverse=True):
                if folder == task["folder"] or folder.startswith(task["folder"] + "/"):
                    needs.update(by_task[task["folder"]])
                    break
    return needs


def _hidden() -> set[str]:
    """The chats no list shows: an incognito chat, a free chat (Free Chat's own list has those) and an
    archived one."""
    from . import freechat, incognito
    from .models.objects import Chat as ChatTable

    out = incognito.ids() | freechat.ids()
    out |= set(ChatTable.objects.filter(state="archived").values_list("id", flat=True))
    return out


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

    rows = ChatTable.objects.exclude(id__in=hidden | laid).exclude(incognito=True)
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


def _filed(rows: list[dict]) -> None:
    """Each chat's task (its folder, number and name) and colour, as its task's or project's mark has it
    everywhere else: the colour of the nearest project above the task it is filed in, or above the project
    it sits in (`project_colors`), a name of the palette or a hex; a sub-chat with none of its own takes
    its parent's (Petar, 17 December 2026: "consider using the color of the chat, which I believe usually
    comes from the project color"). "" for a chat in nothing coloured. One read of the tree for them all."""
    from . import conversations, objects
    from .models.objects import Link
    from .objectindex import _Tree, project_colors

    ids = [r["id"] for r in rows]
    owner = dict((d, (t, s)) for d, t, s in Link.objects.filter(rel=objects.OWNS, dst_type="chat", dst_id__in=ids)
                 .values_list("dst_id", "src_type", "src_id"))
    st = conversations.store()
    tasks = st.get_tasks(sorted({s for t, s in owner.values() if t == "task"}))
    tree = _Tree(st)
    colours = project_colors(tree, st.colors())
    for r in rows:
        kind, src = owner.get(r["id"], ("", ""))
        task = tasks.get(src) if kind == "task" else None
        r["task"] = task.folder if task else ""
        r["number"] = task.number if task else None
        r["task_title"] = task.title if task else ""
        if task is not None:
            r["title"] = conversations._unnumbered(r["title"], task.number)
        colour, up, depth = "", src, 0
        while up and depth < 24:
            if up in colours:
                colour = colours[up]
                break
            up, depth = tree.owner.get(up), depth + 1
        r["color"] = colour
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        if not r["color"] and r.get("parent") in by_id:
            r["color"] = by_id[r["parent"]].get("color", "")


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
    parents = dict(ChatFork.objects.filter(cut_at__isnull=True).values_list("chat_id", "parent_id"))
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
    try:
        _filed(rows)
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
    now = _stated(who, rows)
    last = top[-1] if top else None
    # There is no General since 17 December 2026 (`conversations.GENERAL`): "" says so to the page.
    return {"chats": rows, "general": "", "now": now, "more": more,
            "after": f"{last['updated_at']!r} {last['id']}" if (more and last) else ""}


def _stated(who, rows: list[dict]) -> float:
    """Each row's jobs and state, "needs" (a task, question, job or decision waits on the person), "working", "done" (a
    job finished in the last `DONE_FOR`) or "". `who` None reads no decisions, only the tasks and jobs. The time now."""
    ids = [r["id"] for r in rows]
    try:
        jobs, waiting_runs = _jobs(set(ids))
    except Exception:  # noqa: BLE001
        log.exception("the jobs could not be read for the home")
        jobs, waiting_runs = {}, []
    waits = {w["chat"] for w in waiting_runs if w["chat"]}
    try:
        waits |= _needs(who, rows)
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
    try:
        _filed(rows)
    except Exception:  # noqa: BLE001
        log.exception("the tasks and colours of the sub-chats could not be read")
    try:
        _stated(None, rows)
    except Exception:  # noqa: BLE001
        log.exception("the state of the sub-chats could not be read")


__all__ = ["faces", "read"]
