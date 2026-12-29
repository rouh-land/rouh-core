"""A turn written down: its messages as they are said, and the turn itself while it runs.

- which chat the turn now running answers into (`ANSWERING`, `answering_in`), and which exchange and try it is
  writing (`Slot`);
- a message written into the transcript and into the chat's own record (`add_message`), and a notice's words
  kept in the chat it leads to (`add_notice`);
- a turn begun, ended, cut short by a restart (`begin_turn`, `end_turn`, `mark_interrupted`), or talked over
  (`drop_what_was_written`).

Where a later try of an exchange goes in the conversation is `memory_tries`; the tool lines a turn drew are
`memory_tool_lines`.

`Turns` is one part of `memory.Memory`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import logging
import time

from django.db import transaction
from django.db.models import Max

from . import conversations, plan_lines
from .memory_rows import _exchange, _in_exchange
from .memory_text import _blocks_of_type, _words
from .models.memory import OpenTurn, TranscriptMessage
from .stopping import STOP_NOTE

log = logging.getLogger("rouh.memory")

#: Which chat the turn now running is answering into.
#:
#: A turn belongs to the thread it was asked in and goes on to the end whether
#: or not that thread is on the screen, so "the chat this belongs to" and "the
#: chat the person is looking at" are two different questions and the code that
#: writes something down must ask the first. Most of it is told which chat it
#: is writing into; a card is not, because it is drawn from inside a tool that
#: knows nothing about chats, and this is how it finds out (`add_card`, and
#: `tools._file_into_the_thread`).
#:
#: A context variable rather than a global: a task carries a copy of the
#: context it was created in, so a turn started in one thread cannot be read
#: back by a turn running beside it in another. Empty means nobody is
#: answering anything, and then the active chat is the right answer.
ANSWERING = contextvars.ContextVar("rouh_answering_in", default="")


@contextlib.contextmanager
def answering_in(chat_id: str):
    """Everything written inside this block belongs to that conversation.

    The other half of `ANSWERING`. A turn sets it once and runs to its end
    inside a task of its own; a job's report is not a turn and has no task to
    speak of, so it says where it belongs around the few lines that write
    something down - the card, the note handed to Rouh - and puts it back
    afterwards.

    An empty id says nothing, which is what it always meant: the chat the
    person is looking at is the right answer when nothing knows better. A
    run's report never passes one: a run nobody started from a conversation
    reports in General (`runs.reports_to`), because the chat on the screen is
    the one answer that is always wrong for it.
    """
    token = ANSWERING.set(chat_id or "")
    try:
        yield
    finally:
        ANSWERING.reset(token)


class Slot:
    """Which exchange a turn is writing into, and which try it is.

    A turn started by the person asking something new carries an empty one:
    the question becomes the exchange, and its own id becomes the root the
    moment it is written down. A turn started by retry or by an edited question
    carries the exchange it is answering again, and the number of the try, so
    everything it writes is a version of that exchange rather than a new one at
    the end of the conversation.
    """

    __slots__ = ("root", "version")

    def __init__(self, root: int | None = None, version: int = 1):
        self.root = root
        self.version = version

    @property
    def again(self) -> bool:
        """Whether this is an exchange being answered again."""
        return self.root is not None

    def __repr__(self) -> str:                              # pragma: no cover
        return f"Slot(root={self.root}, version={self.version})"


class Turns:
    """What a turn writes down, and the turns that are open."""

    #: What is written into a chat whose turn was cut short by a restart.
    #: Said in the first person, because it is Rouh's turn that was lost and
    #: the person is owed the sentence rather than a gap.
    INTERRUPTED = ("That answer was cut short: I was restarted while I was "
                   "writing it. Ask me again and I will pick it up.")

    #: Said instead under an answer a deploy cut after waiting the most it may for it to finish
    #: (`rouh/answers_now.py`, `guard/rouh_guard/deploywait.py`).
    CUT_BY_DEPLOY = ("That answer was cut short: I was updated after waiting {minutes} for it "
                     "to finish, the longest an update waits. Ask me again and I will pick it up.")

    def add_message(self, session_id: str, role: str, content, spoken: bool = False,
                    *, root: int | None = None, version: int = 1,
                    supersede: bool = False, note: bool = False,
                    notice: bool = False) -> int:
        """Write one turn down, and say which row it became.

        The id is what a card drawn during that turn is filed against, so the
        transcript can put the two back in the order they happened. See
        :meth:`add_card`.

        `root` and `version` are the exchange this row belongs to and the try
        it is part of. Left alone, the row is its own exchange, first try,
        which is every row written by a question asked for the first time.

        `supersede` is the one moment a version takes over: the question of a
        retry is written with it, and in the same breath every other version of
        that exchange stops being live. Both in one transaction on purpose - an
        exchange with no live version at all, even for an instant, is a
        question that has vanished from the conversation.

        `note` is a `user` row that Rouh's own software wrote rather than the
        person: a finished job's report, a run's question, a press on a card
        (`runtime.announce`). The model reads it like any other; the page is
        never sent it and the chat's own record never holds it, because
        whatever is drawn under the person's name has to be something they
        said (feedback fr_2f27e92125ba).

        `notice` is the other way round: an `assistant` row that is a notice's
        words, kept in the chat the notice leads to (`add_notice`). The page
        draws it; the model is never sent it (`_window`).

        A draft becomes a chat here if nothing has made it one yet. A turn has
        already done it on the way in (`Turns.start`); this is the same doorway
        for anything that writes a turn by another road, so no turn is ever
        written against an id with no chat behind it.
        """
        conversations.make(session_id)
        # The replies an answer offers as buttons under it are never its words: the block it wrote them in
        # is taken out here, whichever chat wrote the answer, and kept as an offer against its exchange
        # (`rouh/suggested_replies.py`).
        offer = None
        if role == "assistant":
            from . import suggested_replies

            # A notice's too (`add_notice`): a job's report that ended with replies offers them the same way.
            content, offer = suggested_replies.strip_blocks(content)
        new_id = self._write_transcript_message(
            session_id, role, content, spoken, root=root, version=version,
            supersede=supersede, note=note, notice=notice)
        self._record_chat_turn(session_id, role, content, note=note)
        if offer:
            from . import suggested_replies

            suggested_replies.record(session_id, root if root is not None else new_id, new_id, offer)
        return new_id

    def _write_transcript_message(self, session_id: str, role: str, content,
                                   spoken: bool, *, root: int | None,
                                   version: int, supersede: bool, note: bool,
                                   notice: bool) -> int:
        """Keep the message and its live version under one lock and transaction."""
        with self._lock, transaction.atomic():
            follows = None
            again = bool(supersede and root is not None)
            if again:
                # A later try of an exchange comes off where the try it replaces
                # did, and is a branch of the conversation from there: whatever was
                # said after the old try stays on the old branch (`_relive`).
                self._materialize(session_id)
                follows = self._follows_of(root)
                TranscriptMessage.objects.filter(_in_exchange(root)).exclude(
                    version=version).update(picked=False)
            elif root is None and not notice:
                # A new exchange follows whatever the conversation being read
                # ends on now. A notice follows nothing and is on every branch.
                follows = self._tail(session_id)
            made = TranscriptMessage.objects.create(
                session_id=session_id, ts=time.time(), role=role,
                content=json.dumps(content), spoken=bool(spoken), root=root,
                version=int(version), live=True, note=bool(note), notice=bool(notice),
                follows=follows, picked=True)
            new_id = int(made.id)
            if root is None:
                # Its own exchange: the row that began it is the root. Written
                # rather than left null so that a later try of this exchange
                # has something to point at.
                TranscriptMessage.objects.filter(id=new_id).update(root=new_id)
            if again:
                changed = self._relive(session_id)
                # Whether anything but this exchange came on or off the screen,
                # and which tries did: what the page is told once the turn is
                # over (`branched`), so it draws the branch it is on.
                self._branched[(session_id, int(root))] = changed
        return new_id

    def _record_chat_turn(self, session_id: str, role: str, content, *, note: bool) -> None:
        """Keep the spoken words after the transcript transaction has finished."""
        # The same turn into the chat's own record, which is what travels with
        # the chat and goes when it goes (`conversations.add_turn`). One call
        # writes both, so the record cannot drift from the transcript; what is
        # here and not there is everything a record has no business holding -
        # the tool calls, their results, the tries behind a question that was
        # asked four times, and Rouh's own notes, which nobody said.
        # Without the lines written before each step of tools, which are not the answer (`rouh/plan_lines.py`).
        said = "" if note else _words(role, plan_lines.split(content)[0] if role == "assistant" else content)
        said = "" if said == STOP_NOTE else said
        conversations.add_turn(session_id, role, said)
        if role == "user" and said:
            from . import owning

            try:
                owning.chat_passed_runs(session_id)
            except Exception:  # noqa: BLE001 - the message is kept whatever Active makes of it
                log.exception("the runs %s has moved past could not be marked", session_id)

    def add_notice(self, session_id: str, text: str, replies: dict | None = None) -> int | None:
        """Keep a notice's words in the chat it leads to, as one of Rouh's messages.

        Petar, 12 October 2026 (fr_c8fb46a5a132): "when a run completes and
        the notification pops, the is a link go to chat. And I go there but
        there is no message. That same content in the notification needs to be
        posted in the chat for permanence. Otherwise notifications disappear
        and I can never reread then". A notice is dismissed the moment it is
        followed, so the chat it opens is where its words stay.

        Its own exchange, so it is drawn after whatever turn is being answered
        in that chat as it is written, and never inside one. Not sent to the
        model, which was handed the same words in the note its report turn
        answered: twice would be a whole report said again in every request.
        Nor answered again, edited or forked from, because nobody asked it.
        The row's id, or None when there was nothing to keep.

        `replies` are the suggested replies its job ended with (`suggested_replies.split`), kept as buttons
        under it; a replies block still in `text` is taken out and kept the same way (`add_message`).
        """
        text = str(text or "").strip()
        if not session_id or not text:
            return None
        row = self.add_message(session_id, "assistant", [{"type": "text", "text": text}],
                               notice=True)
        if replies and replies.get("options") and row is not None:
            from . import suggested_replies

            if not suggested_replies.of_chat(session_id, [row]):
                suggested_replies.record(session_id, row, row, replies)
        return row

    def answering_chat(self) -> str:
        """The chat being written into right now: the turn's, or the active one.

        See `ANSWERING`. This is the answer to "which conversation does what I
        am about to store belong to" for code that was never told.
        """
        return ANSWERING.get() or self.active_chat()

    def last_message_id(self, session_id: str) -> int | None:
        """The newest message in a chat, or None when nothing has been said."""
        with self._lock:
            last = (TranscriptMessage.objects.filter(session_id=session_id, live=True)
                    .aggregate(last=Max("id"))["last"])
        return int(last) if last is not None else None

    def holds_message(self, session_id: str, message_id: int) -> bool:
        """Whether a message is one of this chat's."""
        with self._lock:
            return TranscriptMessage.objects.filter(session_id=session_id,
                                                    id=message_id).exists()

    def drop_what_was_written(self, session_id: str, since: float) -> int:
        """Take back the words of an answer the person talked over.

        Talking over an answer that has not finished is carrying the question
        on, not interrupting it (`rouh/turnmarks.py`). The words the model
        had written were written before the person had finished asking, so they
        are dropped rather than kept: left in, the next turn reads a half
        answer and treats what the person went on to say as a follow-up to it,
        which is the thing that made one request into six on 13 September 2026.

        What is NOT dropped, and the rules are exact:

        - Anything with a tool call or a tool result in it. The API requires
          every call to keep its result, and a call that reached a background
          worker really did happen. The walk back stops at the first of those.
        - Anything the person said. Their question stands; it is the question
          whatever they add to it next.
        - Anything older than `since`, which is when this turn started. The
          finished answer of the turn before is not this turn's to take back.

        Most of the time there is nothing to do at all, and that is by design:
        what is streaming is not written down until the response it belongs to
        has finished arriving, so an answer abandoned mid-sentence has left
        nothing behind. This is for the rest of it - a turn parked by a
        server-side tool and picked up again, which stores what it had written
        before it goes back for more.

        Returns how many messages were taken back.
        """
        with self._lock, transaction.atomic():
            rows = (TranscriptMessage.objects
                    .filter(session_id=session_id, ts__gte=since, live=True, notice=False)
                    .order_by("-id").values("id", "role", "content"))
            gone = []
            for row in rows:
                if row["role"] != "assistant":
                    break
                content = json.loads(row["content"])
                if _blocks_of_type(content, "tool_use"):
                    break
                gone.append(row["id"])
            if not gone:
                return 0
            TranscriptMessage.objects.filter(id__in=gone).delete()
        log.info("took back %d message(s) of an answer that was talked over", len(gone))
        return len(gone)

    def begin_turn(self, session_id: str, said=None, *, note: bool = False) -> None:
        """Write down that a turn has started in this chat, and what was asked.

        `said` is the person's own words. They are deliberately not in the
        conversation yet: a turn does not write them down until the model has
        read the mark and said the question was finished
        (`rouh/turnmarks.py`), because a question stored before that is a
        fragment stored for ever. So they are kept here instead, and
        `mark_interrupted` puts them in if the process goes away first - which
        is the very thing this row exists to prevent.

        `note` says `said` is not their words at all but a note of Rouh's own
        (`add_message`), so it goes back in as one.
        """
        with self._lock:
            # INSERT ... ON CONFLICT DO UPDATE: the whole row is this turn's,
            # which is what INSERT OR REPLACE said to SQLite.
            OpenTurn.objects.bulk_create(
                [OpenTurn(session_id=session_id, started_at=time.time(),
                          said=json.dumps(said) if said is not None else "",
                          note=bool(note))],
                update_conflicts=True, unique_fields=["session_id"],
                update_fields=["started_at", "said", "note"])

    def end_turn(self, session_id: str) -> None:
        """And that it has finished, however it finished.

        Called from a `finally`, so an abandoned turn, a failed turn and a
        finished one all clear the row. Only a turn whose process went away
        leaves one behind, which is exactly the case this is for.
        """
        with self._lock:
            OpenTurn.objects.filter(session_id=session_id).delete()

    def open_turns(self) -> list[dict]:
        with self._lock:
            # bounded: one row for each chat being answered now
            rows = list(OpenTurn.objects.order_by("started_at")
                        .values("session_id", "started_at", "said", "note"))
        out = []
        for r in rows:
            try:
                said = json.loads(r["said"]) if r["said"] else None
            except ValueError:                    # written before `said` was used
                said = None
            out.append({"session_id": r["session_id"],
                        "started_at": r["started_at"], "said": said,
                        "note": bool(r["note"])})
        return out

    def _asked_in_turn(self, session_id: str, asked, since: float):
        """The exchange and try a turn's question was written into, if it was.

        Looked for among what this turn wrote, not only at the last row: a
        turn that had called a tool before the restart has its results after
        the question, and on 19 October 2026 a check of the last row alone
        wrote the question a second time (chat-bd77233cdec5, feedback
        fr_433563836c27). Returns (root, version), or None.
        """
        with self._lock:
            rows = (TranscriptMessage.objects
                    .filter(session_id=session_id, role="user", live=True,
                            notice=False, ts__gte=since)
                    .annotate(exchange=_exchange()).order_by("-id")
                    .values("content", "exchange", "version"))
            for row in rows:
                try:
                    if json.loads(row["content"]) == asked:
                        return int(row["exchange"]), int(row["version"])
                except ValueError:
                    continue
        return None

    def mark_interrupted(self, cut_by_deploy: dict | None = None) -> list[str]:
        """Turn every turn left open by a restart into a sentence, and return
        the chats that had one.

        Written as an assistant message, because it is the assistant's own
        turn that was lost. `repair_history` then does the rest on the next
        read: the dangling tool call in front of it is dropped, because its
        answer never came, and the sentence stays.

        The question goes in first when it is not there already. A turn writes
        the person's words down only once the model has said they had finished
        asking, so one that died before that has a sentence about an answer and
        nothing above it saying what was asked; `begin_turn` kept the words for
        exactly this moment.

        Nothing here guesses at what the answer would have been.
        """
        marked = []
        for row in self.open_turns():
            session_id = row["session_id"]
            asked = row.get("said")
            root = None
            version = 1
            if asked is not None:
                written = self._asked_in_turn(session_id, asked, row["started_at"])
                if written is not None:
                    # The question reached the conversation before the process
                    # went away, so the sentence about the answer belongs to
                    # that same exchange rather than starting one of its own.
                    root, version = written
                else:
                    root = self.add_message(session_id, "user", asked,
                                            note=bool(row.get("note")))
            said = self.INTERRUPTED
            cut = (cut_by_deploy or {}).get(session_id)
            if cut is not None:
                mins = max(1, round(float(cut.get("waited") or 600) / 60))
                said = self.CUT_BY_DEPLOY.format(minutes=f"{mins} minute{'s' if mins != 1 else ''}")
            self.add_message(session_id, "assistant",
                             [{"type": "text", "text": said}], root=root,
                             version=version)
            marked.append(session_id)
        if marked:
            with self._lock:
                OpenTurn.objects.all().delete()
            log.warning("%d turn(s) were cut short by a restart: %s",
                        len(marked), ", ".join(marked))
        return marked
