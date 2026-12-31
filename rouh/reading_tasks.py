"""What a task gives a chat to read (`rouh/reading.py`), each thing as one `Item`.

Its record, goal, AGENTS.md, notes and pages (`_task_items`), its other files (`_others`) and the words of
its chats (`_histories`); and which task a chat is about, its subtasks and the task above it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .reading_files import OTHER_SUFFIXES, _files, _has, _look
from .reading_sizes import _sized, _text_of
from .reading_words import HISTORY_ROWS, outline, size_word, tokens


@dataclass
class Item:
    """One thing a chat may read about what it is about."""

    id: str
    kind: str            # task, goal, agents, md, html, other, history, parent, fork
    label: str
    owner: str = ""      # the task it is part of, as "68" or "68-01"
    path: str = ""       # in the workspace, for a file
    tokens: int = 0
    on: bool = True
    how: str = "whole"   # whole, outline, or off
    text: str = field(default="", repr=False)
    #: Which choice in the strip's panel brings it in (`GROUPS`).
    group: str = "task"
    #: Told by another part of the prompt (the parent task's background, a fork's carried conversation), so
    #: never in `block` and never counted against `BUDGET`: listed only for its size.
    elsewhere: bool = False
    #: What its row in the strip's panel says under its title, when the group's own words are not enough.
    words: str = ""
    #: The tokens of its outline, worked out the first time they are asked for (`short`).
    _short: int | None = field(default=None, repr=False, compare=False)

    @property
    def short(self) -> int:
        """The tokens of its outline. Worked out once: one look at the panel asks it of each item several times,
        and a task with every subtask on has hundreds of items read as outlines."""
        if self._short is None:
            self._short = tokens(outline(self.text))
        return self._short

    @property
    def sent(self) -> int:
        """The tokens of what is sent of it: its outline when it is read as one, else all of it. A choice
        left out is sized as what it would send."""
        return self.short if self.how == "outline" and self.text else self.tokens

    def public(self) -> dict:
        return {"id": self.id, "kind": self.kind, "label": self.label, "owner": self.owner, "path": self.path,
                "size": size_word(self.sent), "tokens": self.sent, "on": self.on, "how": self.how,
                "group": self.group}


def _root() -> Path | None:
    from . import conversations

    root = conversations._root()
    return Path(root) if root else None


def _label(task) -> str:
    from . import subtasknotes

    return subtasknotes.label(task)


_RECORD_FIELDS = ("id", "status", "summary", "meta", "state")


def _records(ids: list[str]) -> dict[str, dict]:
    """The rows `_record` reads, for many tasks in one query: a task's subtasks are one query, not one each."""
    from .models.objects import Task

    return {r["id"]: r for r in Task.objects.filter(id__in=ids).values(*_RECORD_FIELDS)} if ids else {}


def _record(task, row: dict | None = None) -> str:
    """A task's own record: number, name, status, summary and meta, from its row (read here unless given)."""
    from .models.objects import Task

    if row is None:
        row = Task.objects.filter(id=task.id).values(*_RECORD_FIELDS).first() or {}
    lines = [f"Task {_label(task)}", f"Folder: {task.folder or '(none)'}",
             f"Status: {row.get('status') or row.get('state') or 'unknown'}"]
    if row.get("summary"):
        lines.append("Summary: " + " ".join(str(row["summary"]).split()))
    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
    if meta:
        keep = {k: v for k, v in meta.items() if k not in ("history",)}
        lines.append("Meta: " + json.dumps(keep, ensure_ascii=False, default=str)[:6000])
    return "\n".join(lines)


def _under(p: Path, folder: Path) -> str:
    """Where a file is from a folder it is in, by its words: pathlib's own `relative_to` was most of a panel of
    700 files behind a busy chat turn (3 December 2026)."""
    whole, top = str(p), str(folder)
    return whole[len(top) + 1:] if whole.startswith(top + "/") else str(p.relative_to(folder))


def _file(kind: str, p: Path, folder: Path, root: Path, owner: str, group: str, read: bool) -> Item:
    rel = _under(p, root)
    it = Item(id=f"{kind}:{rel}", kind=kind, label=_under(p, folder), owner=owner, path=rel,
              group=group, on=read)
    if read:
        it.text, it.tokens = _text_of(p, kind == "html")
    else:
        it.tokens = _sized(p, page=kind == "html")
    return it


def _task_items(task, owner: str, root: Path | None, *, main: bool, group: str, read: bool,
                what: str = "all", row: dict | None = None) -> list[Item]:
    """A task's record, goal, AGENTS.md, notes and pages, as one choice brings them in: everything, or (of a
    step) its notes only or its pages only. Read when `read`, else only sized."""
    from . import goals, instructions

    record = _record(task, row)
    items = [Item(id=f"task:{task.id}", kind="task", label=("The task's record" if main else f"Task {owner}"),
                  owner=owner, text=record if read else "", tokens=tokens(record), group=group, on=read)]
    folder = (root / task.folder) if (root and task.folder) else None
    # Everything below is answered from one look at the folder (`_look`), never a call to the disk each.
    if folder is None or _look(folder) is None:
        return items
    notes, pages = what in ("all", "md"), what in ("all", "html")
    goal = folder / goals.ABOUT_FILE
    if what == "all" and _has(folder, goals.ABOUT_FILE):
        items.append(_file("goal", goal, folder, root, owner, group, read))
        items[-1].label = "The goal"
    # The folder's instruction file as `instructions.in_folder` finds it: AGENTS.md, else CLAUDE.md.
    agents = next((folder / n for n in instructions.NAMES if _has(folder, n)), None)
    if notes and agents is not None:
        items.append(_file("agents", agents, folder, root, owner, group, read))
        items[-1].label = agents.name
    if notes:
        for p in _files(folder, ".md"):
            if p.name == goals.ABOUT_FILE and p.parent == folder:
                continue
            items.append(_file("md", p, folder, root, owner, group, read))
    if pages:
        for p in _files(folder, ".html"):
            items.append(_file("html", p, folder, root, owner, group, read))
    return items


def _others(task, owner: str, root: Path | None, read: bool) -> list[Item]:
    """The task's other text files: data, scripts, lists, neither notes nor pages."""
    folder = (root / task.folder) if (root and task.folder) else None
    if folder is None or _look(folder) is None:
        return []
    return [_file("other", p, folder, root, owner, "others", read) for p in _files(folder, OTHER_SUFFIXES)]


#: The words of a chat as a task's chat is told them, by (chat, its newest message, how many): read once until
#: something is said in it, so a history is sized by the very words it would send, on or off.
_SAID: dict[tuple, str] = {}


def _said(chat_id: str) -> str:
    """The newest `HISTORY_ROWS` messages of a chat as a turn is told them: "Person: ..." and "Rouh: ...", one a
    line. "" when nothing is said in it."""
    from django.db.models import Count, Max

    from .models.objects import ChatMessage

    mark = ChatMessage.objects.filter(chat_id=chat_id).aggregate(n=Count("id"), last=Max("seq"))
    if not mark["n"]:
        return ""
    key = (chat_id, mark["last"], mark["n"])
    got = _SAID.get(key)
    if got is None:
        rows = list(ChatMessage.objects.filter(chat_id=chat_id).order_by("-seq")
                    .values_list("role", "body")[:HISTORY_ROWS])
        rows.reverse()
        got = "\n".join(f"{'Person' if r == 'user' else 'Rouh'}: {' '.join(str(b or '').split())}"
                        for r, b in rows)
        if len(_SAID) > 2_000:
            _SAID.clear()
        _SAID[key] = got
    return got


def _histories(task, owner: str, *, group: str, read: bool, skip: str = "",
               chats: list | None = None) -> list[Item]:
    """The words of the chats a task owns, but `skip`: the chat being read in already sends its own. Sized by
    the words they would send, whether they are read or left out (`_said`). `chats` is what the task owns,
    when the caller asked for many tasks' at once (`children_of_each`)."""
    from . import conversations

    st = conversations.store()
    out = []
    for _kind, chat_id in (st.children_of("task", task.id, "chat") if chats is None else chats):
        if skip and chat_id == skip:
            continue
        said = _said(chat_id)
        if not said:
            continue
        chat = st.get_chat(chat_id)
        name = (chat.title if chat and chat.title else "a chat").strip()
        it = Item(id=f"history:{chat_id}", kind="history", label=f"Chat: {name}", owner=owner, group=group,
                  on=read, tokens=tokens(said))
        if read:
            it.text = said
        out.append(it)
    return out


def task_of(chat_id: str):
    """The task a chat reads: the one that owns it, or the one a fork of its chat hangs off."""
    from . import conversations, forks

    task = conversations.task_of(chat_id)
    if task is None:
        task = forks.task_above(chat_id)
    if task is None:
        # A task's chat before anything is said in it is a draft, not a row yet (`conversations.draft`).
        held = conversations.draft(chat_id) or {}
        if held.get("task"):
            task = conversations.store().get_task(held["task"])
    return task


def subtasks(task) -> list:
    """The task's own subtasks (its steps), oldest first."""
    from . import conversations

    st = conversations.store()
    ids = [sid for _kind, sid in st.children_of("task", task.id, "task")]
    got = st.get_tasks(ids)
    return [got[sid] for sid in ids if sid in got]


def _step_parent(chat_id: str):
    """(the step, its parent task) when this is a step's own chat, else (None, None). A fork of a step's chat
    is told the step's task, not its parent's background (`subtasknotes.prompt_block` asks the same)."""
    from . import conversations, subtasknotes

    task = conversations.task_of(chat_id)
    if task is None:
        held = conversations.draft(chat_id) or {}
        if held.get("task"):
            task = conversations.store().get_task(held["task"])
    if task is None:
        return None, None
    parent = subtasknotes.parent_of(task.id)
    return (task, parent) if parent is not None else (None, None)
