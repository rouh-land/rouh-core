"""A whole chat's transcript copied into a new chat, or thrown away with the chat.

A branch carries the live messages, the cards drawn with them and the lines among the words (`fork_chat`);
`forget_chat` takes all of those away once their chat is deleted.

An exchange answered again inside one chat is `memory_tries`, and a fork beside a chat is `rouh/forks.py`.

`Branches` is one part of `memory.Memory`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import json
import logging

from django.db import transaction

from . import conversations, plan_lines
from .memory_chats import MAX_TITLE, UNTITLED
from .memory_rows import _exchange
from .memory_text import _words
from .models.memory import OpenTurn, RecallTimeline, RouteTimeline, ScreenCard, ToolLine, TranscriptMessage
from .stopping import STOP_NOTE

log = logging.getLogger("rouh.memory")


class Branches:
    """A chat's transcript copied, or thrown away."""

    # --- forking, and turns cut short ---------------------------------------
    #
    # Two halves of one idea: a conversation is a thing with a history, so it
    # can be copied from a point and it can be interrupted. Neither was true
    # before. A restart mid-turn left no trace at all, and there was no way to
    # try a conversation two ways from where it got interesting. The copy is here;
    # the turns cut short are `memory_turns`.

    #: What a branched chat is called: the original's name with this after it.
    BRANCH_SUFFIX = " (branch)"

    def fork_chat(self, chat_id: str, *, upto: int | None = None,
                  title: str | None = None) -> dict | None:
        """Copy a chat into a new one, up to a point, and make the copy active.

        `upto` is the id of the last message to carry over; leaving it out
        copies the whole thing. What is copied is the messages and the cards
        that were drawn with them, so the branch opens looking exactly like
        the moment it was taken from.

        The original is untouched, which is the whole point: a branch is for
        trying the other way without losing this one. Returns the new chat, or
        None if there was no such chat to copy.
        """
        source = self.chat(chat_id)
        if source is None:
            return None
        named = (title or "").strip()
        if not named:
            was = (source.get("title") or "").strip()
            named = (was + self.BRANCH_SUFFIX) if was and was != UNTITLED else "Branch"
        new_id = self.new_chat(named[:MAX_TITLE], folder_id=source.get("folder_id"))
        with self._lock, transaction.atomic():
            rows, became = self._copy_branch_messages(chat_id, new_id, upto=upto)
            until = rows[-1]["ts"] if rows else 0.0
            self._copy_branch_context(chat_id, new_id, became, until)
        self._record_branch_turns(new_id, rows)
        log.info("chat %s branched into %s at message %s",
                 chat_id, new_id, upto if upto is not None else "the end")
        made = self.chat(new_id)
        if made is not None:
            made["branched_from"] = chat_id
            made["branched_at"] = upto
            # Which copy each message became. The canvas is copied from the
            # artifact rows now (`rouh/artifacts.fork`), and a card's anchor
            # has to be translated the same way the messages above were or the
            # branch's transcript puts it nowhere.
            made["became"] = became
            # How far the copy goes, in time. The canvas is carried over up to
            # the same moment, which is what `until` above means for the cards
            # this method used to copy itself.
            made["branched_ts"] = until
        return made

    def _copy_branch_messages(self, chat_id: str, new_id: str, *,
                              upto: int | None) -> tuple[list[dict], dict[int, int]]:
        """Copy the live rows and map their ids, under the caller's lock and transaction."""
        # The live conversation and not the tries behind it: a branch is
        # this conversation carried on another way, and the ways it was
        # already tried belong to the chat they were tried in.
        rows = TranscriptMessage.objects.filter(session_id=chat_id, live=True)
        if upto is not None:
            rows = rows.filter(id__lte=upto)
        rows = [dict(r, root=r.pop("exchange")) for r in
                rows.annotate(exchange=_exchange()).order_by("id")
                .values("id", "ts", "role", "content", "spoken", "exchange", "note",
                        "notice")]
        became: dict[int, int] = {}
        for row in rows:
            copy = TranscriptMessage.objects.create(
                session_id=new_id, ts=row["ts"], role=row["role"],
                content=row["content"], spoken=row["spoken"],
                root=(became.get(int(row["root"])) if row["root"] is not None
                      else None),
                version=1, live=True, note=row["note"], notice=row["notice"])
            became[int(row["id"])] = int(copy.id)
            if row["root"] is None or int(row["root"]) == int(row["id"]):
                TranscriptMessage.objects.filter(id=copy.id).update(root=copy.id)
        return rows, became

    def _copy_branch_context(self, chat_id: str, new_id: str, became: dict[int, int],
                             until: float) -> None:
        """Copy the canvas and timelines, under the caller's lock and transaction."""
        # The canvas too, up to the same moment. A branch whose screen is
        # empty is not the same conversation seen again, it is a new one
        # with somebody else's words in it.
        #
        # Each card's anchor is translated to the copy of the message it
        # pointed at. Carried over untranslated it would name a row in the
        # chat this was branched from, and the branch's own transcript
        # would put the card nowhere; a card whose message was not carried
        # over keeps no anchor at all and falls back to its timestamp.
        drawn = (ScreenCard.objects.filter(session_id=chat_id, ts__lte=until)
                 .order_by("id")
                 .values("ts", "title", "description", "spec", "after_message_id"))
        for card in drawn:
            was = card["after_message_id"]
            ScreenCard.objects.create(
                ts=card["ts"], session_id=new_id, title=card["title"],
                description=card["description"], spec=card["spec"],
                after_message_id=became.get(int(was)) if was is not None else None)
        # And the lines its tool calls drew, under the copies of the
        # messages they were drawn among. A call keeps its id, which is
        # also the id of its block in the copied row.
        # bounded: the lines of the messages just copied, all of them the copy's
        for line in (ToolLine.objects.filter(session_id=chat_id,
                                             after_message_id__in=list(became))
                     .order_by("id").values()):
            line.pop("id")
            line.update(session_id=new_id,
                        after_message_id=became[int(line["after_message_id"])])
            ToolLine.objects.create(**line)
        # And what Master's look-ups did for each of the person's messages.
        # bounded: one row at most for each message just copied
        for kept in RecallTimeline.objects.filter(session_id=chat_id, message_id__in=list(became)):
            RecallTimeline.objects.create(message_id=became[int(kept.message_id)], session_id=new_id,
                                          ts=kept.ts, data={**kept.data, "msg": became[int(kept.message_id)]})
        # And how the model of each answer was decided, under the copy of its exchange.
        # bounded: the decisions of the exchanges just copied
        for kept in RouteTimeline.objects.filter(session_id=chat_id, root__in=list(became)):
            RouteTimeline.objects.create(call=f"{kept.call}@{new_id}", session_id=new_id,
                                         root=became[int(kept.root)], ts=kept.ts, data=kept.data)

    def _record_branch_turns(self, new_id: str, rows: list[dict]) -> None:
        """Write the branch's spoken record after the transcript transaction has ended."""
        # The branch's own record of what was said, the same words in the same
        # order. A branch is this conversation carried on another way, so it
        # opens holding what this one held; without this the copy would show
        # every turn on screen and say it had none.
        for row in rows:
            if row["note"]:
                continue
            try:
                content = json.loads(row["content"])
                said = _words(row["role"], plan_lines.split(content)[0] if row["role"] == "assistant" else content)
            except (TypeError, ValueError):
                said = ""
            if said and said != STOP_NOTE:
                conversations.add_turn(new_id, row["role"], said)

    def forget_chat(self, chat_id: str) -> int:
        """Throw away the transcript of a chat that has been deleted.

        The chat itself and its record of what was said are the object store's,
        and deleting one takes the other with it. What is here is the model's
        own tape and the cards drawn on the way past, and neither has anything
        to belong to once the chat is gone, so whoever deletes a chat hands the
        id here in the same breath. Only a person ever does: nothing deletes a
        chat on a clock.

        Never call this for a chat that still exists.
        """
        with self._lock, transaction.atomic():
            gone, _ = TranscriptMessage.objects.filter(session_id=chat_id).delete()
            ScreenCard.objects.filter(session_id=chat_id).delete()
            ToolLine.objects.filter(session_id=chat_id).delete()
            RecallTimeline.objects.filter(session_id=chat_id).delete()
            RouteTimeline.objects.filter(session_id=chat_id).delete()
            OpenTurn.objects.filter(session_id=chat_id).delete()
        return gone
