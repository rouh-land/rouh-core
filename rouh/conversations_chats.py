"""The chats themselves: reading one or all of them, making one, and every edit to one.

One conversation (`chat`) and the list of them (`all_chats`); the ways a chat
comes to be (`new_chat`, `fresh`, `standing`, `ensure_chat`, and `make`, which
writes a draft down); its title, its project, its marks and its two clocks;
the turns said in it; and the task that owns it (`task_of`, `folder_of`,
`task_by_folder`).

Part of `conversations`; callers reach every name they use as
`conversations.<name>`.
"""
from __future__ import annotations

import logging
import time

from django.db import IntegrityError

from . import chats as chat_titles
from . import objects
from .conversations_drafts import (
    _MAKING, _drafted_title, _keep_drafts, _read_drafts, _talked_about, draft, fresh_id)
from .conversations_rows import MAX_TITLE, _as_row, _project_over, is_untitled, store
from .models.objects import Chat, ChatFork, Link

log = logging.getLogger("rouh.conversations")


def chat(chat_id: str) -> dict | None:
    """One conversation, or None when there is no such conversation."""
    st = store()
    row = st.get_chat(chat_id)
    if row is None:
        return None
    task = task_of(chat_id)
    first = (next(iter(st.children_of("task", task.id, "chat")), None)
             if task is not None else None)
    filed = (Link.objects.filter(rel=objects.OWNS, src_type="task", src_id=task.id, dst_type="chat",
                                 dst_id=chat_id).values_list("created_at", flat=True).first()
             if task is not None else None)
    out = _as_row(row, task=task,
                  project=_project_over(st, "chat", chat_id),
                  said=int(st.message_counts([chat_id]).get(chat_id, 0)),
                  thread=first == ("chat", chat_id), filed_at=filed)
    # The chat this one was forked from, or "" for a chat that is nobody's
    # fork (`rouh/forks.py`). Only on the one row: a fork is never in the list
    # `all_chats` draws, so nothing there has one to say. A fork that became
    # a task's chat was cut from where it came off, and says nothing of it: its
    # parent is the task (`forks.cut`).
    out["fork_of"] = (ChatFork.objects.filter(chat_id=chat_id, cut_at__isnull=True)
                      .values_list("parent_id", flat=True).first() or "")
    out["of_general"] = False
    # Where it came from, for the line at the top of its conversation, "From your conversation on ..."
    # (`forks.came_off`): a fork, or a fork since made a task's chat, and never one that started fresh.
    from . import forks as _forks

    out["came_from"] = _forks.came_off(chat_id)
    return out


def all_chats(*, limit: int = 300) -> list[dict]:
    """Every conversation, the one used most recently first.

    One read of each table rather than a query per row: the list is drawn again
    every time anything about any chat changes, which on a busy afternoon is
    several times a minute.
    """
    st = store()
    # A fork is laid out beside the chat it came off and is in no list: "I
    # don't think I want those subchats in the list anywhere. They're just
    # attachments to the main chat" (`rouh/forks.py`). Left out before the
    # limit is counted, so a busy afternoon of forks never pushes a real chat
    # off the end.
    # bounded: one id for each sub-chat a person opened by hand; 20,000 of them read in about 10 ms
    forked = set(ChatFork.objects.filter(cut_at__isnull=True)
                 .values_list("chat_id", flat=True))
    # And a chat archived, which is kept and read where it belongs and is in
    # no list: the chats a goal's streams were worked in for an afternoon on
    # 27 September 2026, before a goal had exactly one chat
    # (`goals.retire_stream_chats`). Nothing archives a chat on a clock.
    forked |= {row.id for row in st.list_chats(state="archived", limit=None)}
    # And an incognito chat, which no list shows and which goes when it ends (`rouh/incognito.py`).
    from . import incognito

    forked |= incognito.ids()
    # And a free chat, which is listed only in Free Chat's own list (`rouh/freechat.py`).
    from . import freechat

    forked |= freechat.ids()
    counted = bool(limit) and limit > 0
    wanted = limit + len(forked) if counted else limit
    rows = [row for row in st.list_chats(limit=wanted) if row.id not in forked]
    if counted:
        rows = rows[:limit]
    said = st.message_counts()
    links = st.refs(objects.OWNS)
    owners = {(link.dst_type, link.dst_id): (link.src_type, link.src_id)
              for link in links}
    # The tasks that own these chats, read by id: the most recent few hundred tasks once stood in for
    # them, and a chat filed in an older task then said it was filed in nothing.
    owning_tasks = {owners[("chat", row.id)][1] for row in rows
                    if owners.get(("chat", row.id), ("", ""))[0] == "task"}
    tasks = st.get_tasks(sorted(owning_tasks)) if owning_tasks else {}
    # Each task's own conversation: the oldest chat it owns, which is the one
    # `_chat_of` answers with. The links come oldest first.
    threads: dict[str, str] = {}
    filed = {link.dst_id: link.created_at for link in links
             if link.src_type == "task" and link.dst_type == "chat"}
    for link in links:
        if link.src_type == "task" and link.dst_type == "chat":
            threads.setdefault(link.src_id, link.dst_id)
    # Where each came off, for the line at the top of its conversation (`forks.came_off`), read for
    # them all at once: a fork made a task's chat is in this list, and says where it started.
    from . import forks as _forks

    came = _forks.came_off_many([row.id for row in rows])
    out = []
    for row in rows:
        owner = owners.get(("chat", row.id))
        task = tasks.get(owner[1]) if owner and owner[0] == "task" else None
        project = None
        walk = owner
        while walk is not None:
            if walk[0] == "project":
                project = walk[1]
                break
            walk = owners.get(walk)
        out.append(_as_row(row, task=task, project=project,
                           said=int(said.get(row.id, 0)),
                           thread=task is not None and threads.get(task.id) == row.id,
                           filed_at=filed.get(row.id)))
        out[-1]["of_general"] = False
        out[-1]["came_from"] = came.get(row.id)
    return out


def ensure_chat(chat_id: str, *, title: str | None = None,
                pinned: bool = False) -> dict:
    """The chat with that id, made if it is not there yet.

    How the one thread that is always there comes into being, and how a chat
    that something still points at - an active chat in `app_state`, an id in a
    tab that has been open since yesterday - is never allowed to be a dangling
    id.
    """
    st = store()
    row = st.get_chat(chat_id)
    if row is None:
        row = st.create_chat(id=chat_id, title=title, pinned=pinned)
    return chat(chat_id) or _as_row(row)


def new_chat(title: str | None = None, project_id: str | None = None, *, fork: bool = False) -> str:
    """An empty conversation, and its id.

    Nothing has said it is a piece of numbered work, so it takes no number and
    no folder; `promote` is what changes that. Since 17 December 2026 there is no General for it to
    belong to (`GENERAL`): it is a chat at the top of the list, and a fork of
    another chat (`fork`, `forks.make`) writes its own row.
    """
    st = store()
    named = ("" if is_untitled(title)
             else chat_titles.ensure_emoji(title or "")[:MAX_TITLE].strip())
    row = st.create_chat(id=fresh_id(), title=named or None)
    if project_id and st.get_project(project_id) is not None:
        st.attach("project", project_id, "chat", row.id)
    return row.id


def fresh(title: str | None = None) -> str:
    """A new chat for something said with no chat of its own: what used to be said in General (`GENERAL`).
    Its title is the one given, or the one Rouh writes after its first exchange, as every chat's is."""
    return new_chat(title)


#: Where each standing chat's id is kept, in `app_state`, by its key (`standing`).
STANDING = "standing_chat."


def standing(key: str, title: str) -> str:
    """The chat one recurring channel is said in, made the first time and kept: the private Telegram chat,
    each messaging app. What was General's for them (`GENERAL`), the way a Clockwork item keeps the chat it
    was first said in (`timekeeper`). A chat the person deleted is made again, with this title, the next
    time; one they renamed keeps its name."""
    from .models.memory import AppState

    name = STANDING + (key or "other")
    held = AppState.objects.filter(key=name).values_list("value", flat=True).first() or ""
    if held and chat(held) is not None:
        return held
    made = new_chat(title)
    AppState.objects.update_or_create(key=name, defaults={"value": made})
    log.info("the standing chat %s is %s", key, made)
    return made


def make(chat_id: str) -> dict | None:
    """Write a draft down, because something is being put in it.

    The chat keeps the draft's id, takes the title the draft showed, and
    belongs to what the draft was for: its task, or the project a chat was
    started in. None when there was nothing to make - the id was never a draft,
    or it has already been made - which is every call after the first, so the
    doorways that call this on every turn cost one small read and nothing else.
    """
    chat_id = (chat_id or "").strip()
    if not chat_id:
        return None
    with _MAKING:
        held = draft(chat_id)
        if held is None:
            return None
        st = store()
        task = st.get_task(held["task"]) if held.get("task") else None
        # Titled by its task only when it is the task's own conversation: a
        # second one called "Jarvis" beside the first could not be told
        # apart from it, so it is left untitled and named from its first
        # exchange (`ChatNames`).
        own = task is not None and not _talked_about(st, task.id)
        title = _drafted_title(task) if own else ""
        try:
            st.create_chat(id=chat_id, title=title or None)
        except IntegrityError:
            # Made by another process in the same instant. It is there, and
            # that is all this was for.
            return None
        if held.get("model_choice"):
            # Cheap, Smart or Auto, set beside the composer before anything was said here.
            Chat.objects.filter(id=chat_id).update(model_choice=str(held["model_choice"]))
        if task is not None:
            st.attach("task", task.id, "chat", chat_id)
        elif held.get("project") and st.get_project(held["project"]) is not None:
            st.attach("project", held["project"], "chat", chat_id)
        _keep_drafts([d for d in _read_drafts() if d.get("id") != chat_id])
    if task is not None:
        log.info("made the conversation for task %s (%s), on the first thing"
                 " put in it", task.number, task.folder)
    else:
        log.info("made the chat %s, on the first thing put in it", chat_id)
    return chat(chat_id)


def rename(chat_id: str, title: str) -> dict | None:
    """Give a conversation a title, by hand or from the model.

    Every title starts with an emoji, the person's own as much as the model's,
    for the reason `rouh/chats.py` gives. An empty title puts the chat back
    to untitled, which also puts it back in the way of the automatic one, and
    so does the standing title's own "New chat" (`is_untitled`).

    Naming a chat is editing it, so it goes to the top of the list. The model's
    own naming lands there too and costs nothing: it runs in the breath after
    the first exchange, which had already put the chat at the top.
    """
    st = store()
    if st.get_chat(chat_id) is None:
        return None
    named = ("" if is_untitled(title)
             else chat_titles.ensure_emoji(title)[:MAX_TITLE].strip())
    st.update_chat(chat_id, title=named or None)
    touched(chat_id)
    return chat(chat_id)


def retitle(chat_id: str, old: str, new: str) -> None:
    """Give a chat Rouh made with a standing title its new one, while it still has the old one.

    A title the person gave it is kept. Unlike `rename`, it does not move the chat up the list:
    nothing in it was edited. Petar, 13 December 2026 (task 232): an organic name on a screen
    says its plain one after it, so "Synapse" chats became "Synapse (Memory)".
    """
    try:
        st = store()
        row = st.get_chat(chat_id)
        title = str(getattr(row, "title", "") or "") if row is not None else ""
        if title.startswith(old) and not title.startswith(new):
            st.update_chat(chat_id, title=(new + title[len(old):])[:MAX_TITLE])
    except Exception:  # noqa: BLE001 - an old title is never a reason to fail the chat
        log.exception("chat %s could not be given its new title", chat_id)


def _arranged_in_the_workspace(st: objects.ObjectStore, task: objects.Task) -> bool:
    """Whether this task sits inside the workspace tree rather than loose.

    A task whose owner is one of the person's own projects, or nothing at all,
    has its folder in `unfiled/` - that is the rule `_new_numbered_task` keeps
    - so giving it to another such project is a link and nothing else, and the
    disk is right either way.

    A task inside a folder of the workspace, or inside another task, is a
    directory in a git repository with the person's work in it. Moving that is
    `objecttree.move`, which writes the link and then moves the folder with
    `git mv` so `git log --follow` goes on working. Writing the link here and
    leaving the folder where it was is the state stage four exists to make
    impossible: measured on 22 September 2026, filing the chat of task 49 into
    a project of the person's own left the row saying the task was in that
    project while `work/acme/49.vendor-proposal` sat untouched on disk, and
    nothing anywhere said so.
    """
    owner = st.owner_of("task", task.id)
    if owner is None:
        return False
    if owner[0] == "task":
        return True
    holder = st.get_project(owner[1]) if owner[0] == "project" else None
    return bool(holder is not None and holder.folder)


def set_project(chat_id: str, project_id: str | None) -> dict | None:
    """File a conversation under a project, or take it out of every project.

    A chat a task owns is filed by filing its task: ownership points down
    `project > task > chat` and a chat has one owner at most, so putting the
    chat itself under the project would be taking it away from its task.

    A task that is arranged in the workspace is refused, because moving one is
    moving a folder and this is not the path that moves folders
    (`_arranged_in_the_workspace`). The chat comes back unchanged, so the list
    redraws it where it really is; the page does not offer the move at all.

    Filing a chat is using it, so it goes to the top of the list.
    """
    st = store()
    if st.get_chat(chat_id) is None:
        return None
    task = task_of(chat_id)
    if task is not None and _arranged_in_the_workspace(st, task):
        log.info("chat %s is task %s, which is arranged in the workspace at %s,"
                 " so it is not filed from the chat list", chat_id,
                 task.number, task.folder)
        return chat(chat_id)
    kind, obj_id = ("task", task.id) if task is not None else ("chat", chat_id)
    if project_id:
        holder = st.get_project(project_id)
        if holder is None:
            return chat(chat_id)
        if task is not None and holder.folder:
            # The other way into the same fault: a task with a folder in
            # `unfiled/` given to a project that is a folder of the workspace
            # would be a row inside Work with its directory outside it.
            log.info("task %s is not put inside the workspace folder %s from"
                     " the chat list", task.number, holder.folder)
            return chat(chat_id)
        st.attach("project", project_id, kind, obj_id)
    else:
        owner = st.owner_of(kind, obj_id)
        if owner is not None and owner[0] == "project":
            st.detach(kind, obj_id)
    touched(chat_id)
    return chat(chat_id)


def pin(chat_id: str, on: bool = True) -> dict | None:
    """Mark a conversation as one to keep in view, or take the mark off.

    A mark and nothing more since the clock went: no chat is deleted or
    archived by anything but a person, so keeping one is the person saying
    "this one matters" rather than buying it a stay of execution. The rail
    draws it, and a chat a task owns carries no mark because its number is one.

    Keeping a chat is using it, so it goes to the top of the list.
    """
    st = store()
    if st.get_chat(chat_id) is None:
        return None
    st.update_chat(chat_id, pinned=bool(on))
    touched(chat_id)
    return chat(chat_id)


def mark_unread(chat_id: str, unread: bool = True) -> None:
    """Say whether this conversation has something in it nobody has seen.

    Set when a turn finishes in a chat that is not the one on screen, and
    cleared the moment that chat is opened. A flag rather than a count, for the
    reason it has always been one: the question is "is there anything new in
    here", which is what a dot answers.
    """
    st = store()
    if st.get_chat(chat_id) is not None:
        st.update_chat(chat_id, unread=bool(unread))


def touched(chat_id: str, at: float | None = None) -> None:
    """This chat was used just now: move the clock the list is ordered by.

    The one doorway for "the person did something to this chat". Speaking in it
    comes through `spoke`, which moves `last_spoke` as well as this one;
    everything else that is an edit - giving it a title, filing it under a
    project, keeping it, making it a task - calls this and nothing else.

    What is deliberately not here: opening a chat, reading it, and the unread
    dot being cleared because it was opened. That is the whole of the rule the
    person asked for - "the last time I used (not just opened) should be on
    top" - and the reason it is a clock of its own rather than `last_spoke`.
    """
    st = store()
    if st.get_chat(chat_id) is None:
        return
    st.update_chat(chat_id, last_activity=at if at is not None else time.time())


def spoke(chat_id: str, at: float | None = None) -> None:
    """Something was said here just now: move both clocks.

    `last_spoke` because a turn is the only thing that counts as speaking, and
    `last_activity` because speaking in a chat is the plainest way of using
    one.
    """
    st = store()
    row = st.get_chat(chat_id)
    if row is None:
        return
    now = at if at is not None else time.time()
    st.update_chat(chat_id, last_spoke=now, last_activity=now)


def add_turn(chat_id: str, role: str, text: str, *, at: float | None = None) -> None:
    """Write one turn into the chat's own record, and move its clock.

    The record is the words. A row with nothing to say in it - a tool result, a
    message that is only a screenshot - is not a turn and is not written here;
    it is in the transcript, which is where the model reads from.
    """
    said = " ".join((text or "").split())
    st = store()
    if st.get_chat(chat_id) is None:
        return
    if said:
        try:
            st.add_message(chat_id, role, said)
        except objects.Refused:
            log.exception("the chat %s would not take a turn", chat_id)
    spoke(chat_id, at)


def opening(chat_id: str, turns: int) -> list[dict]:
    """How a chat began: its first turns, oldest first, as `{role, text}`.

    Read from the chat's own record rather than from the transcript, because
    the record is the words and nothing else. The transcript is the model's
    tape, and a turn that called three tools is eight rows of it with the
    question at the top: asked for "four rows", the transcript hands back the
    newest four, which is the end of whatever was said last. That is what a
    chat was named from until 24 September 2026, so a busy first turn left the
    question out of it and the chat stayed "New chat", and a later quiet one
    named it after itself ("Send").
    """
    return [{"role": m.role, "text": m.body}
            for m in store().messages(chat_id, limit=max(1, int(turns)))]


def task_of(chat_id: str) -> objects.Task | None:
    """The task that owns this conversation, or None when it is loose.

    A draft of a task's conversation has no owner yet, and is still that task's:
    a card drawn in it is the task's, and where it would be filed is the task's
    folder.
    """
    return objects.held(("task_of", chat_id), lambda: _task_of(chat_id))


def _task_of(chat_id: str) -> objects.Task | None:
    st = store()
    owner = st.owner_of("chat", chat_id)
    if owner is None:
        held = draft(chat_id)
        return st.get_task(held["task"]) if held and held.get("task") else None
    if owner[0] != "task":
        return None
    return st.get_task(owner[1])


def folder_of(chat_id: str) -> str:
    """The workspace folder this chat **is**, or "" when it is loose.

    Where a card of this chat goes when the person asks for it to be filed. It
    comes from the task row that owns the chat, so a folder somebody renamed is
    followed by the next read rather than leaving cards filed into a folder
    that is not there.
    """
    task = task_of(chat_id)
    return task.folder if task else ""


def task_by_folder(rel: str) -> objects.Task | None:
    """The task whose folder is `tasks/30.jarvis`, or None.

    A lookup on the task's own column, which is a different thing from the name
    matching this step deleted: the row owns the folder name and the folder is
    written out from it, so this asks the database what it called something
    rather than guessing from what a thread happens to be titled.
    """
    rel = (rel or "").strip().strip("/")
    if not rel:
        return None
    for row in store().list_tasks(folder=rel, limit=None):
        if row.folder == rel:
            return row
    return None
