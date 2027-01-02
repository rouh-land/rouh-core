"""Move this chat: one place to send a chat that was started in the wrong place.

Petar, 20 December 2026: "when I press unlink, I get a popup that allows me to select a task, but not
NONE. there is a different option that is file in a task, which does have some tasks (I don't understand
why some are without numbers) but also doesn't have a search. so it is confusing. basically a wrongly
started chat should be able to get to the root chat list and also to any other place - chat or task."

So a chat, a side chat (a fork) or not, goes to exactly one of three kinds of place, from one box with a
search (`moveAsk` in app/search.js):

- **Your Chats**, on its own: no task, and hanging off no other chat. This replaces 6 October 2026's "a
  fork is detached into a task or not at all" (fr_efa418fa7e82): his newer words win.
- **A task or a step**: it is that task's chat. A side chat is cut from the chat it came off on the way.
- **Under another chat**, as a side chat of it: it is laid out beside that chat, marked in it at its
  newest message, and the model reads that chat above its own first words, as a fork made there would
  (`forks.adopt`). It belongs to no task of its own then; it is with the task of the chat it is under.

`places` is what the box lists: a handful of tasks, steps and chats before anything is typed, the search
over tasks, steps and chats after, every row with its number. Never every task: the page asks for at
most a screenful, so the box opens in milliseconds however many tasks there are (Petar's rule that every
page loads in under a second).
"""
from __future__ import annotations

import logging

from . import forks, objects, owning
from .wording import w

log = logging.getLogger("rouh.chatmove")

#: How many tasks and chats the box lists before anything is typed.
LATEST_TASKS = 8
LATEST_CHATS = 6

#: How many recent chats are looked at to find the tasks last talked about.
RECENT_CHATS = 300


def _hidden_chats() -> set[str]:
    """Chats no box lists: incognito ones and free chats (`searching.search` leaves them out too)."""
    from . import freechat, incognito

    return incognito.ids() | freechat.ids()


def _task_row(task, label: str = "") -> dict:
    from . import searching

    number = getattr(task, "number", None)
    own = str(number) if number is not None else ""
    label = label or own or searching.number_of_folder(getattr(task, "folder", "") or "")
    return {
        "type": "task",
        "id": task.id,
        "title": task.title or task.id,
        "label": label,
        # A task with neither a number nor a folder is one made with New task: it is real, and it gets
        # its number when it gets its folder. Said on its row, so a row without a number is not a puzzle.
        "loose": not label,
        "step": number is None and bool(label and "-" in label),
        "state": getattr(task, "state", "") or "",
    }


def _chat_row(row: dict, label: str = "") -> dict:
    from . import conversations

    title = str(row.get("title") or "").strip()
    if conversations.is_untitled(title):
        title = ""
    return {"type": "chat", "id": row["id"], "title": title or conversations.UNTITLED,
            "label": label, "at": row.get("last_activity") or row.get("at")}


def _latest_tasks(chat_id: str) -> list[dict]:
    """The tasks and steps last talked about, then the newest made: a few rows, never the whole list."""
    from .models.objects import Chat, Link, Task

    recent = list(Chat.objects.order_by("-last_activity").values_list("id", flat=True)[:RECENT_CHATS])
    order = {cid: i for i, cid in enumerate(recent)}
    links = Link.objects.filter(rel=objects.OWNS, src_type="task", dst_type="chat",
                                dst_id__in=recent).values_list("src_id", "dst_id")
    best: dict[str, int] = {}
    for task_id, cid in links:
        if cid == chat_id:
            continue
        at = order.get(cid, RECENT_CHATS)
        if task_id not in best or at < best[task_id]:
            best[task_id] = at
    ids = sorted(best, key=lambda t: best[t])
    rows = {t.id: t for t in Task.objects.filter(id__in=ids[:LATEST_TASKS * 2], archived_at__isnull=True)}
    picked = [rows[t] for t in ids if t in rows][:LATEST_TASKS]
    if len(picked) < LATEST_TASKS:
        have = {t.id for t in picked}
        for t in Task.objects.filter(archived_at__isnull=True).order_by("-created_at")[:LATEST_TASKS * 2]:
            if t.id not in have:
                picked.append(t)
                have.add(t.id)
            if len(picked) >= LATEST_TASKS:
                break
    return [_task_row(t) for t in picked]


def _latest_chats(chat_id: str) -> list[dict]:
    from .models.objects import Chat

    hidden = _hidden_chats() | forks.ids() | {chat_id}
    out = []
    for row in Chat.objects.order_by("-last_activity").values("id", "title", "last_activity")[:LATEST_CHATS * 4]:
        if row["id"] in hidden:
            continue
        out.append(_chat_row(row))
        if len(out) >= LATEST_CHATS:
            break
    return out


def places(query: str, chat_id: str = "") -> dict:
    """What the box lists: `{"rows": [...], "searched": bool}`. Tasks and steps first, then chats."""
    from . import searching

    query = str(query or "").strip()[:400]
    if not query:
        try:
            rows = _latest_tasks(chat_id) + _latest_chats(chat_id)
        except Exception:
            log.exception("the latest places for a chat to move to could not be read")
            rows = []
        return {"rows": rows, "searched": False}
    got = searching.search(query, kind=searching.ALL, limit=30, only=("task", "chat"))
    hidden = {chat_id} | _hidden_chats()
    tasks, chats = [], []
    for line in got.get("results") or []:
        if line.get("archived"):
            continue
        if line.get("type") == "task":
            tasks.append({"type": "task", "id": line["id"], "title": line.get("title") or line["id"],
                          "label": line.get("label") or "", "loose": not line.get("label"),
                          "step": line.get("number") is None and "-" in (line.get("label") or ""),
                          "state": line.get("state") or ""})
        elif line.get("type") == "chat":
            if line["id"] not in hidden:
                chats.append(_chat_row(line, line.get("label") or ""))
            # A side chat found by its words is a place too: it is drawn under its chat in search.
            for fork in line.get("forks") or []:
                if fork.get("id") and fork["id"] not in hidden:
                    chats.append(dict(_chat_row(fork), side=True))
    return {"rows": tasks + chats, "searched": True}


def where(chat_id: str) -> dict:
    """Where the chat is now, as the box's first line says it: `{"kind": "root"|"task"|"chat", ...}`."""
    parent = forks.parent_of(chat_id)
    if parent:
        from . import conversations

        row = conversations.chat(parent) or {}
        return {"kind": "chat", "id": parent, "label": row.get("title") or "another chat"}
    owner = owning.owner_of("chat", chat_id)
    if owner and owner.get("type") == "task":
        said = owner.get("step") or (str(owner["number"]) if owner.get("number") is not None else "")
        return {"kind": "task", "id": owner["id"],
                "label": (said + " " if said else "") + (owner.get("label") or "")}
    return {"kind": "root"}


def move(chat_id: str, to: str, target: str = "") -> dict:
    """Move a chat to Your Chats (`to` "root"), a task or step ("task"), or under a chat ("chat").

    The answer `attach` gives, `{"ok", "owner"}` or `{"ok": False, "why"}`, with `under` when it went
    under a chat: `{"id", "label"}`. Nothing is copied or deleted; the chat keeps its id, every message
    and its own side chats.
    """
    from . import conversations

    st = owning.store()
    if st is None:
        return {"ok": False, "why": "The object model is not on."}
    if not chat_id or conversations.chat(chat_id) is None:
        return {"ok": False, "why": "That chat is not there any more."}
    if chat_id == conversations.GENERAL:
        return {"ok": False, "why": "General is every chat's beginning and stays where it is."}
    if to == "root":
        forks.detach(chat_id)
        if owning.owner_of("chat", chat_id):
            got = owning.detach("chat", chat_id)
            if not got.get("ok"):
                return got
        return {"ok": True, "owner": None}
    if to == "task":
        task = st.get_task(target) if target else None
        if task is None:
            return {"ok": False, "why": w("That task is not there any more.")}
        if task.archived_at is not None:
            return {"ok": False, "why": w("That task is archived. Pick one that is still open.")}
        got = owning.attach("chat", chat_id, "task", target)
        if got.get("ok"):
            forks.detach(chat_id)
        return got
    if to == "chat":
        if not target or target == chat_id:
            return {"ok": False, "why": "A chat cannot go under itself."}
        parent = conversations.chat(target)
        if parent is None:
            return {"ok": False, "why": "That chat is not there any more."}
        if chat_id in forks.lineage(target):
            return {"ok": False, "why": "That chat is one of this chat's own side chats, so this one "
                    "cannot go under it."}
        if target in _hidden_chats():
            return {"ok": False, "why": "That chat keeps nothing, so nothing can go under it."}
        # Out of its task first: a side chat has no task of its own, it is with its chat's.
        if owning.owner_of("chat", chat_id):
            got = owning.detach("chat", chat_id)
            if not got.get("ok"):
                return got
        forks.adopt(chat_id, target)
        return {"ok": True, "owner": None,
                "under": {"id": target, "label": parent.get("title") or "a chat"}}
    return {"ok": False, "why": w("Pick where it goes: your Chats, a task, or another chat.")}
