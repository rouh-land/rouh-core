"""The old `sessions` table, and the two moves off it, each done once, ever, as Rouh starts.

`_fold_into_one_conversation` put everything ever said into the first chat, before there were chats;
`_move_the_chats_onto_the_object_model` took every thread onto `objects.chat`. Each leaves a mark in
`app_state` that it is done (`FOLDED`, `MOVED`), and `Memory.__init__` asks for both.

`OldSessions` is one part of `memory.Memory`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import contextlib
import json
import logging
import time

from django.db import transaction
from django.db.models import Min, Q

from . import conversations
from .memory_rows import _exchange
from .memory_text import _plain
from .models.memory import ChatFolder, LegacySession, ScreenCard, TranscriptMessage
from .stopping import STOP_NOTE

log = logging.getLogger("rouh.memory")

#: The first chat, and the one every device was in before there were chats.
#:
#: Until 16 September 2026 each browser made up an id of its own and kept it in
#: its local storage, which meant the phone and the desktop each had a
#: transcript of their own and neither could see what had been said to the
#: other. Everything was then folded into this one row, and for a while it was
#: the only conversation there was.
#:
#: It is now the first of many. A chat is a row of `objects.chat`, with its own
#: messages, its own cards and its own title; this one is the chat every
#: earlier turn was migrated into, so nothing that was ever said is lost. What
#: has not changed is that a page does not decide which chat it is in: the
#: server holds one active chat for the person, so the phone, the desktop and a
#: browser opened for the first time are all looking at the same one.
#:
#: Named by `conversations.GENERAL`, because which chat that is decides what
#: is never numbered, and two of that constant is one too many.
CONVERSATION = conversations.GENERAL

#: Set once the chats have been moved onto `objects.chat`, so the move never
#: runs a second time. It does nothing the second time in any case - every part
#: of it asks whether the row is already there - and the mark is what says
#: plainly that the move is behind us.
#:
#: The number on the end is how a fixed move is run again over a database that
#: has already been through the old one. It went to 2 the same evening: the
#: first move gave a thread to its task only where nothing owned the chat yet,
#: and on the live database every chat had been put under its folder's project
#: an hour earlier, so the nine threads that were numbered work stayed filed as
#: loose chats. Running it again is what repairs them, and it costs nothing
#: where there is nothing to repair.
MOVED = "chats_onto_the_object_model_2"

#: Set once the fold below has run, so it never runs again. Without it, the
#: fold's "delete every session that is not the one conversation" would throw
#: away every chat made since, on the next restart.
FOLDED = "folded_into_one_conversation"


class OldSessions:
    """The fold and the move off `sessions`, each done once."""

    def _fold_into_one_conversation(self) -> None:
        """Move everything that was ever said into the first chat. Once, ever.

        Nothing is dropped and nothing is reordered. `messages` is one table
        with one autoincrementing id, so its id order is the order the rows
        were written whatever session they were written under, and that is the
        order they are read back in - moving them all under one id leaves them
        in the order they were said, the phone's turns and the desktop's turns
        interleaved as they happened.

        Attachments are untouched on purpose: a stored file is found by the
        session id written into the marker beside it in the message, not by the
        conversation's id, so a picture sent from a browser that had its own id
        still opens from its own folder.

        **It runs once and is then marked done.** This used to run on every
        start, because there was one conversation and any other row was a
        leftover. There are chats now, and every one of them is a row in
        `sessions`: running this a second time would delete every chat the
        person had made and move its messages into the first one. The mark in
        `app_state` is what stops that, and it is why a database that has
        already been folded is left alone.
        """
        if self._state(FOLDED):
            return
        # A Rouh with nothing said yet has nothing to fold, and makes no chat for it: there is no General to
        # make since 17 December 2026 (`conversations.GENERAL`).
        if not TranscriptMessage.objects.exists() and not LegacySession.objects.exists():
            self._set_state(FOLDED, "1")
            return
        now = time.time()
        with self._lock, transaction.atomic():
            first = LegacySession.objects.aggregate(first=Min("created_at"))["first"] or now
            LegacySession.objects.bulk_create(
                [LegacySession(id=CONVERSATION, created_at=first, updated_at=now, title=None)],
                ignore_conflicts=True)
            moved = (TranscriptMessage.objects.exclude(session_id=CONVERSATION)
                     .update(session_id=CONVERSATION))
            # Every card drawn before there were chats belongs to the chat every
            # turn before there were chats belongs to, whether it was written
            # with a session id or without one. A card with no chat would show
            # on no canvas at all.
            (ScreenCard.objects.filter(Q(session_id__isnull=True) | ~Q(session_id=CONVERSATION))
             .update(session_id=CONVERSATION))
            folded, _ = LegacySession.objects.exclude(id=CONVERSATION).delete()
        self._set_state(FOLDED, "1")
        if folded:
            log.info("folded %d earlier session(s), %d message(s), into the first chat",
                     folded, moved)

    def _move_the_chats_onto_the_object_model(self) -> None:
        """Take every thread there is onto `objects.chat`. Once, ever.

        A chat was a row of `sessions` with a folder name written into it, and
        the thread called "30 Rouh" was the task `tasks/30.jarvis` because
        the two names happened to line up. This is the move off that, and it is
        the reason nothing the person can open breaks:

        - every thread becomes a chat row **with the id it already had**, so
          every turn already written against it, every attachment stored under
          it and every tab holding it still finds it;
        - its turns become that chat's own record, in the order they were said;
        - a thread that was matched to a numbered task is given to that task to
          own, which is the link that replaces the matching;
        - every other thread is loose, which is what most of them were: no
          number, no owner, and nothing written out to disk for it;
        - a chat folder becomes a project, and what was filed under one stays
          filed under it.

        The workspace is read first, so the tasks exist as rows before anything
        is handed to one (`conversations.reconcile`).

        It runs once and is then marked done, the way the fold above is. Run
        again it would do nothing anyway - every step of it asks whether the
        row is already there - but the mark says plainly that the move is
        behind us and makes the second start cost nothing.
        """
        if self._state(MOVED):
            return
        try:
            conversations.reconcile()
        except Exception:
            log.exception("the workspace could not be read while moving the chats")
        with self._lock:
            # bounded: an old table nothing writes, read once ever
            rows = list(LegacySession.objects.order_by("created_at").values(
                "id", "created_at", "updated_at", "title", "folder_id", "task", "unread"))
            # bounded: an old table nothing writes, read once ever
            folders = list(ChatFolder.objects.values("id", "name", "created_at"))
        for folder in folders:
            with contextlib.suppress(Exception):
                conversations.take_in_project(folder["id"], folder["name"],
                                              folder["created_at"])
        moved = turns = 0
        for row in rows:
            with self._lock:
                # bounded: one old thread, read once ever
                said = list(TranscriptMessage.objects
                            .filter(session_id=row["id"], live=True, note=False)
                            .order_by(_exchange(), "id").values("role", "content"))
            spoken: list[tuple[str, str]] = []
            for one in said:
                try:
                    words = _plain(json.loads(one["content"]))
                except (TypeError, ValueError):
                    words = ""
                if words and words != STOP_NOTE:
                    spoken.append((one["role"], words))
            try:
                conversations.take_in_chat(
                    row["id"], title=row["title"], created_at=row["created_at"],
                    last_spoke=row["updated_at"], unread=bool(row["unread"]),
                    pinned=False,
                    task=(row["task"] or ""), project_id=(row["folder_id"] or ""),
                    said=spoken)
            except Exception:
                log.exception("the thread %s could not be moved", row["id"])
                continue
            moved += 1
            turns += len(spoken)
        self._set_state(MOVED, "1")
        if moved:
            log.info("moved %d thread(s) and %d turn(s) onto the object model",
                     moved, turns)
