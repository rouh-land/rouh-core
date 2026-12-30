"""Taking in what was there before: the old chat folders and threads, as projects and chats.

`memory.py` owns the tables the conversations used to live in and hands their
rows over here one at a time, so this module never has to know what a
`sessions` row looked like and that module never has to know what a link is.

Part of `conversations`; callers reach every name they use as
`conversations.<name>`.
"""
from __future__ import annotations

import logging

from .conversations_chats import chat, task_by_folder
from .conversations_rows import MAX_PROJECT_NAME, _as_row, store

log = logging.getLogger("rouh.conversations")


def take_in_project(project_id: str, name: str, created_at: float) -> None:
    """One of the old chat folders, as a project."""
    st = store()
    if st.get_project(project_id) is None:
        st.create_project(" ".join((name or "").split())[:MAX_PROJECT_NAME]
                          or "Project", id=project_id, created_at=created_at)


def take_in_chat(chat_id: str, *, title: str | None, created_at: float,
                 last_spoke: float, unread: bool, pinned: bool,
                 task: str = "", project_id: str = "",
                 said: list[tuple[str, str]] = ()) -> dict:
    """One thread as it was, as a chat row, with its turns and its links.

    Everything the person could open before must open afterwards, so the chat
    keeps the id it already had: the id in a tab's markup, the folder anything
    attached in it was stored under, the id every turn of it was written
    against. Nothing is renumbered and nothing is copied.

    `task` is the folder string the thread used to be matched to a task by. It
    is used exactly once, here, to find the task row that folder belongs to and
    write the `owns` link that replaces it, and then it is gone for good.

    A thread whose folder is not there any more - somebody renamed it, or the
    workspace on this machine is not the one it was written against - is
    marked as one to keep: it was numbered work once, so it is pinned and said
    so in the log.
    """
    st = store()
    row = st.get_chat(chat_id)
    if row is None:
        # `last_activity` is left to follow `last_spoke`, which is what a
        # thread moved from the old model has instead of a record of when it
        # was last used: it lands in the list where its own history puts it.
        row = st.create_chat(id=chat_id, title=title, created_at=created_at,
                             last_spoke=last_spoke, unread=unread, pinned=pinned)
    elif not st.messages(chat_id):
        # The row is already here because something else needed one to point at
        # - `artifacts.ensure_chat` makes one the moment a card is drawn in a
        # conversation - and it carries an id and a title and nothing else. The
        # move is what fills it in, so the chat has the times it really had and
        # the one that is always there carries its mark.
        st.update_chat(chat_id, title=title or row.title, created_at=created_at,
                       last_spoke=last_spoke, last_activity=last_spoke,
                       unread=unread, pinned=pinned or row.pinned)
        row = st.get_chat(chat_id) or row
    if not st.messages(chat_id):
        for seq, (role, text) in enumerate(said, start=1):
            words = " ".join((text or "").split())
            if words:
                st.add_message(chat_id, role, words, seq=seq)
    owner = st.owner_of("chat", chat_id)
    found = task_by_folder(task) if task else None
    if found is not None and (owner is None or owner[0] == "project"):
        # The thread **is** that task, which is a stronger fact than the folder
        # it was filed in, and an object has one owner: being a task's is what
        # takes a chat out of a project. The project keeps it one level up, by
        # holding the task instead.
        #
        # A chat already put under a project is the live database exactly: by
        # the time this ran there, every chat had been given its folder's
        # project by the step that landed before this one, and the nine threads
        # that were numbered work would have stayed filed as loose chats.
        st.attach("task", found.id, "chat", chat_id)
        if project_id and st.get_project(project_id) is not None \
                and st.owner_of("task", found.id) is None:
            st.attach("project", project_id, "task", found.id)
    elif owner is None:
        if task:
            st.update_chat(chat_id, pinned=True)
            log.warning("the thread %s was %s, which is not in the workspace any"
                        " more; it is kept and marked so",
                        chat_id, task)
        if project_id and st.get_project(project_id) is not None:
            st.attach("project", project_id, "chat", chat_id)
    return chat(chat_id) or _as_row(row)
