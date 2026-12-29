"""The chats and the projects, as the rest of Rouh asks memory for them.

Which chat is the active one is kept here (`app_state`); everything else about a chat is
`rouh/conversations.py`, and these methods are the face of it that Rouh already called: opening, naming and
pinning a chat, making it a task, and the projects chats are filed under. What was said in a chat is not here:
`memory_turns` writes it, `memory_transcript` and `memory_messages` read it.

`Chats` is one part of `memory.Memory`: its lock and its other methods are that class's.
"""
from __future__ import annotations

from . import conversations
from .models.memory import AppState

#: Where the active chat is remembered, in `app_state`.
ACTIVE_CHAT = "active_chat"

#: What a chat is called before the model has read its first exchange, how long
#: a title may be, and how long a project's name may be. All three belong to
#: the module that keeps the chats now, and are named here because the rest of
#: Rouh has always asked `memory` for them.
UNTITLED = conversations.UNTITLED
MAX_TITLE = conversations.MAX_TITLE
MAX_FOLDER_NAME = conversations.MAX_PROJECT_NAME


class Chats:
    """The chats, the task a chat is, and the projects."""

    def ensure_session(self, session_id: str | None = None) -> str:
        """The chat a page that names none of its own opens on.

        `session_id` is ignored: a chat a page names is checked and taken by
        the socket's `hello`, and this is only the fallback: the chat the
        person opened last (:meth:`active_chat`).
        """
        return self.active_chat()

    # --- chats ---------------------------------------------------------------
    #
    # One endless conversation is one context window, and a context window that
    # only grows is one that eventually has to be cut. So what the person says
    # is split into chats: each has its own history, its own title and its own
    # cards, and exactly one of them is active. The voice answers into the
    # active one, whichever device switched it, for the same reason there was
    # one conversation before - the phone and the desktop are the same person.
    #
    # **A chat is not a row here any more.** It is a row of `objects.chat`,
    # with the task that owns it and the project it is filed under, and
    # `rouh/conversations.py` is the whole of that. These methods are the
    # face the rest of Rouh already calls, kept exactly as it
    # was, so moving the conversations onto the object model changed one module
    # rather than twenty call sites. What is still memory's own is the
    # transcript: the blocks, the tool calls and the tries behind a question
    # that was asked four times, which a record of what was said has no
    # business holding.

    def _state(self, key: str) -> str:
        with self._lock:
            value = AppState.objects.filter(key=key).values_list("value", flat=True).first()
        return value if value is not None else ""

    def _set_state(self, key: str, value: str) -> None:
        with self._lock:
            # One statement, INSERT ... ON CONFLICT DO UPDATE, as it always was.
            AppState.objects.bulk_create(
                [AppState(key=key, value=value)], update_conflicts=True,
                unique_fields=["key"], update_fields=["value"])

    def active_chat(self) -> str:
        """The chat the person opened last, in any tab.

        Each tab is in a chat of its own (`runtime.switch_chat`), since 29
        September 2026, so this is no longer the chat every screen shows. It
        is where a tab that names no chat opens, and what code with no tab and
        no turn in hand falls back to.

        It answers with a chat that exists, or with a draft of one: a task
        opened and not yet talked about, or New chat pressed and nothing said
        yet (`conversations.open_draft`). A pointer at a chat that has been
        deleted, and a first run with nothing in the database at all, both come
        back as a new chat not written down yet, which the page shows as Chats
        with its New chat box: there is no General to fall back to since
        17 December 2026 (`conversations.GENERAL`).
        """
        wanted = self._state(ACTIVE_CHAT)
        if wanted and (conversations.chat(wanted) is not None
                       or conversations.draft(wanted) is not None):
            return wanted
        made = conversations.open_draft()
        self._set_state(ACTIVE_CHAT, made)
        return made

    def set_active_chat(self, chat_id: str) -> str:
        """Make this the chat everything said next belongs to.

        A chat that is not there leaves the active one where it was: a stale
        button in a tab that has been open for a day must not be able to move
        the person into a conversation that does not exist. A draft is let in,
        because a draft is exactly a conversation the person is in before it is
        written down.
        """
        if conversations.chat(chat_id) is None:
            if conversations.draft(chat_id) is None:
                return self.active_chat()
            self._set_state(ACTIVE_CHAT, chat_id)
            return chat_id
        self._set_state(ACTIVE_CHAT, chat_id)
        # Opening a thread is reading it, so the dot in the rail goes.
        self.mark_unread(chat_id, False)
        return chat_id

    def mark_unread(self, chat_id: str, unread: bool = True) -> None:
        """Say whether this thread has something in it nobody has seen yet.

        Set when a turn finishes in a thread that is not the one on screen: a
        turn belongs to the thread it was asked in and runs to the end whatever
        the person went off to look at, so its answer can land somewhere nobody
        is looking. Cleared by `set_active_chat`, which is the only way a
        thread gets looked at.

        Deliberately a flag and not a count. The question it answers is "is
        there anything new in here", which is the question a dot in a list
        answers; a number invites a badge, and a badge invites being cleared by
        something other than reading it.
        """
        conversations.mark_unread(chat_id, unread)

    def new_chat(self, title: str | None = None, folder_id: str | None = None) -> str:
        """An empty chat, made active, and its id.

        Loose, because that is the only thing a new conversation can be: no
        number, no owner and no folder on disk until something says otherwise.
        Most chats are one question and stay that way, and a new numbered task
        for each of them is exactly the pollution this model exists to stop.

        The id is random rather than counted: it becomes a directory name for
        anything attached in it (`attachments.py`), and it is in the open in a
        page's markup, so it says nothing about how many chats there are.
        """
        chat_id = conversations.new_chat(title, folder_id or None)
        self._set_state(ACTIVE_CHAT, chat_id)
        return chat_id

    def draft_chat(self, folder_id: str | None = None) -> str:
        """A new chat to talk in, made active, and not written down yet.

        What New chat is, since 23 September 2026: the person is put in a
        conversation of their own at once, and the row is written by the first
        thing said in it (`conversations.make`). Pressing New chat and walking
        away leaves nothing behind, where it used to leave an empty chat at the
        top of the list. `folder_id` is the project it was started in, from a
        project's own page, and is where the chat goes once it is made.

        `new_chat` above is still the one that writes a row at once, for a
        branch, which carries its messages with it from the start.
        """
        chat_id = conversations.open_draft(project_id=folder_id or "")
        self._set_state(ACTIVE_CHAT, chat_id)
        return chat_id

    def chat(self, chat_id: str) -> dict | None:
        """One chat, with its message count and what it was last called.

        Or a draft of one, marked `draft`, which is what the page is standing in
        until something is said there. Nothing may write to what this hands
        back for a draft: there is no row under it yet.
        """
        return conversations.chat(chat_id) or conversations.draft_row(chat_id)

    def chats(self) -> list[dict]:
        """Every chat, the one with the newest activity first.

        Newest first because that is the order they are looked for in: the chat
        somebody was in a minute ago is the one they want back, and the one
        from last month is the one they are willing to scroll for.
        """
        return conversations.all_chats()

    def rename_chat(self, chat_id: str, title: str) -> dict | None:
        """Give a chat a title, by hand or from the model.

        Every title starts with an emoji, the person's own as much as the
        model's: the list is scanned rather than read, and the picture is what
        the eye lands on before any of the words (`chats.ensure_emoji`).
        Somebody who wants a particular one types it and it is kept.

        An empty title puts the chat back to untitled, which is also what puts
        it back in the way of the automatic one.
        """
        return conversations.rename(chat_id, title)

    def pin_chat(self, chat_id: str, on: bool = True) -> dict | None:
        """Mark this conversation as one to keep in view, or take the mark off.

        What a person does to a loose chat to say "this one matters". It is a
        mark and nothing more: no chat is archived or deleted on a clock, so
        there is nothing for it to be kept from.
        """
        return conversations.pin(chat_id, on)

    # --- a chat that is a workspace task -------------------------------------
    #
    # A thread whose subject is a numbered task of the person's workspace is
    # that task. Not a chat about it and not a copy of it: one object, so there
    # is nothing for the two to drift apart about.
    #
    # What says so is a row in the link table - the task owns the chat - and
    # not, as it was until 21 September 2026, a folder name written into the
    # chat and matched against the workspace. That matching is deleted. The
    # three methods below all ask the link.

    def promote_chat(self, chat_id: str, *, title: str = "",
                     project: str = "") -> dict | None:
        """Make a loose chat a numbered task, and hand back the task.

        It takes the next free number, keeps every message it already has -
        it is the same chat, nothing is copied - and carries what it owns with
        it. A chat that is already a task is handed back its own. `project` is
        the id of the project the person said it belongs in, which it is then
        made inside.
        """
        return conversations.promote(chat_id, title=title, project=project)

    def task_of(self, chat_id: str) -> str:
        """Which workspace task a chat is, as its folder, or an empty string."""
        return conversations.folder_of(chat_id)

    def move_chat(self, chat_id: str, folder_id: str | None) -> dict | None:
        """Into a project, or out of every project when `folder_id` is empty."""
        return conversations.set_project(chat_id, folder_id or None)

    # --- projects ------------------------------------------------------------
    #
    # A project is the thing that holds chats together, and it is a row of
    # `objects.project` which owns whatever is filed under it. The wire still
    # says `folder`, which is what these methods are still called: that is a
    # wire and not an interface, and renaming it would move rows for nothing.

    def folders(self) -> list[dict]:
        """Every project, by name. Alphabetical, because a project is looked
        for by what it is called and not by when it was made."""
        return conversations.projects()

    def folder(self, folder_id: str) -> dict | None:
        return conversations.project(folder_id)

    def new_folder(self, name: str, owner_id: str = "") -> dict:
        """A project, on its own or inside another project.

        A project may own a project, so one can be made where it belongs
        rather than made loose and moved afterwards.
        """
        return conversations.new_project(name, owner_id=owner_id or None)

    def rename_folder(self, folder_id: str, name: str) -> dict | None:
        return conversations.rename_project(folder_id, name)

    # Deleting a chat or a project is not here and must not come back here.
    # There is one delete for all five types, it cascades, and it is
    # `owning.remove`: a chat deleted through a second path would take its
    # messages and leave its cards, its runs and its steps in the database
    # with nothing above them, and a project deleted through a second one
    # would walk the tree a second way and get a different amount of it right.
    # What is still memory's is `forget_chat` (`memory_branches`), the model's own
    # tape, which the one path calls once the rows have gone.
