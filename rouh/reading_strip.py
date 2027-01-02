"""What Context's row and its panel say of what a chat is about (`rouh/reading.py`).

The panel's choices with their sizes (`GROUPS`, `content`), the chain of chats a fork carries (`tree`),
and the few words on the row itself (`strip`).
"""
from __future__ import annotations

from .reading_chats import THIS_CHAT
from .reading_items import items
from .reading_settings import settings
from .reading_tasks import _label, Item, task_of
from .reading_words import _plural, size_word
from .wording import w


# --- the panel and the strip --------------------------------------------------------------------


def kind_of(chat_id: str) -> str:
    # There is no General since 17 December 2026 (`conversations.GENERAL`): a chat is a task's or a chat.
    if task_of(chat_id) is not None:
        return "task"
    return "chat"


#: The choices of the strip's panel, in its order: (key, title, what it brings in, the chats it is for).
GROUPS = (
    ("task", "This task", "The task, its goal, AGENTS.md, its notes (.md) and its pages (.html)"),
    ("others", "Other files in the folder", "The task's other text files: lists, data, scripts"),
    ("steps", "Subtasks", "What the task's subtasks hold"),
    ("step_histories", "Subtasks' chat histories", "What was said in the subtasks' own chats"),
    ("parent_task", "Parent task", "Its AGENTS.md, what it says this subtask is, and what its other subtasks sent up"),
    ("parent_task_history", "Parent task's chat history", "What was said in the parent task's chats"),
    ("cases", "Cases handled in this chat", "Messages from your contacts and what Rouh did with each"),
)


def content(chat_id: str, s: dict, got: list[Item], task, subs: list) -> dict:
    """What the strip's panel draws: each choice this chat has, with whether it is on, its size, and how many
    things it brings in. A choice with nothing to bring in is not drawn (no Subtasks in a task without subtasks);
    a chat with no choice at all (General, a chat of its own) has an empty list, and no panel."""
    groups = []
    for key, title, sub in GROUPS:
        title, sub = w(title), w(sub)
        of = [i for i in got if i.group == key]
        # A history choice is drawn wherever it belongs, even before there is anything said to bring in.
        belongs = {"steps": bool(subs), "step_histories": bool(subs),
                   "parent_task_history": any(i.group == "parent_task" for i in got)}
        if key in belongs:
            if not belongs[key]:
                continue
        elif not of:
            continue
        # The cases are always sent: a row that says their size, with no switch (`_case_items`).
        on = True if key == "cases" else bool(s[key]) if key != "steps" else s["subtasks"] != "none"
        n = sum(i.sent for i in of)
        if not of and key != "steps":
            sub = "Nothing said in them yet"
        elif key == "cases":
            sub = of[0].words or sub
        g = {"key": key, "title": title, "sub": sub, "on": on, "tokens": n, "size": size_word(n) if of else "",
             "count": len(of), "outlined": sum(1 for i in of if i.how == "outline"),
             # What it is made of, biggest first, for the row that opens (Petar, 25 November 2026).
             "parts": [{"label": (f"{i.owner} · {i.label}" if key in ("steps", "step_histories") and i.owner
                                  else i.label), "tokens": i.sent}
                       for i in sorted(of, key=lambda i: -i.sent)[:40]] if key != "cases" else []}
        if key == "cases":
            g["locked"] = True
        if key == "parent_task" and of:
            g["title"] = f"Parent task: {of[0].label.removeprefix(w('Task '))}"
        groups.append(g)
    return {"groups": groups, "tree": tree(got), "summary": strip(chat_id, s, got, task, subs=subs)}


def tree(got: list[Item]) -> list[dict]:
    """The chain of chats a fork carries, as the strip's panel draws it (Petar, 18 November 2026: "show the
    entire tree of conversations"): the chat it all started in at the top and least set in, each one forked
    from it under it and set in one more, and this chat at the foot, set in the most, with no switch of its
    own because its own words are always sent. [] for a chat that is no fork."""
    chats = [i for i in got if i.kind == "fork"]
    if not chats:
        return []
    out = [{"id": i.id.removeprefix("fork:"), "label": i.label, "tokens": i.tokens, "on": i.on}
           for i in reversed(chats)]
    for depth, row in enumerate(out):
        row["depth"] = depth
    me = next((i for i in got if i.kind == "self"), None)
    out.append({"id": "", "label": THIS_CHAT, "tokens": me.tokens if me else 0, "on": True,
                "depth": len(chats), "self": True})
    return out


def strip(chat_id: str, s: dict | None = None, got: list[Item] | None = None, task=None,
          incognito: bool = False, subs: list | None = None) -> str:
    """The words on Context's row in Settings: what this chat is about, in a few plain words: "Task 130 · 2 notes ·
    3 pages · subtasks left out", "Subtask 130-02 · 1 note · parent task", "Forked from General · history included".
    "" when the chat has nothing to choose (General, or a chat of its own), and the row says so in its own words. How Rouh
    works (the mode) is said on the Chat Options button, never here."""
    from . import forks, subtasknotes

    s = s or settings(chat_id)
    if got is None:
        task, got, subs = items(chat_id, s)
    on = [i for i in got if i.on]
    bits = []
    chain = [i for i in got if i.kind == "fork"]
    if task is not None:
        step = subtasknotes.parent_of(task.id) is not None
        name = (f"Sub-task {subtasknotes.step_number(task)}" if step and subtasknotes.step_number(task)
                else f"{w("Task ")}{_label(task).split(' · ')[0]}")
        if not s["task"]:
            bits.append(f"{name} left out")
        else:
            bits.append(name)
            mine = [i for i in on if i.group == "task"]
            notes = sum(1 for i in mine if i.kind == "md")
            pages = sum(1 for i in mine if i.kind == "html")
            if notes:
                bits.append(_plural(notes, "note"))
            if pages:
                bits.append(_plural(pages, "page"))
        others = sum(1 for i in on if i.group == "others")
        if others:
            bits.append(_plural(others, "other file"))
        if subs:
            if s["subtasks"] == "none":
                bits.append(w("sub-tasks left out"))
            else:
                n = len({i.owner for i in on if i.group == "steps" and i.kind == "task"})
                what = {"md": " (notes)", "html": " (pages)"}.get(s["steps_what"], "")
                bits.append(_plural(n, w("sub-task")) + what)
        if any(i.group == "step_histories" for i in on):
            bits.append(w("sub-tasks' chats"))
        if any(i.group == "parent_task" for i in on):
            bits.append(w("the parent task")[4:])
        if any(i.group == "parent_task_history" for i in on):
            bits.append("parent's chats")
        cut = sum(1 for i in on if i.how == "outline")
        if cut:
            bits.append(f"{cut} as outlines")
    cases = next((i for i in on if i.kind == "cases"), None)
    if cases is not None:
        bits.append(cases.label.split(",")[0])
    if chain:
        n, k = len(chain), sum(1 for i in chain if i.on)
        if not k:
            said = "parent chat left out" if n == 1 else "parent chats left out"
        elif n == 1:
            said = "parent chat included"
        else:
            said = f"{k} of {n} parent chats"
        # A chat moved out from under the chat it came off (Move this chat, `rouh/chatmove.py`) still
        # carries it, but is no sub-chat of it any more: it says where it started instead.
        if not forks.parent_of(chat_id):
            bits.append(f"Started from {chain[0].label} · {said}")
        else:
            bits.append(f"Sub-chat of {chain[0].label} · {said}" if task is None else f"a sub-chat, {said}")
    if not s.get("history", True):
        bits.append("this chat's history left out")
    return " · ".join(bits)
