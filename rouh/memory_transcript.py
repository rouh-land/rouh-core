"""A chat as the page draws it: each message's words, files and marks, a page at a time.

`transcript_page` is what the page reads; `_said` is one stored row of it. The lines tool calls drew go among
the words in `memory_tool_lines`, and the same rows as the model is sent them are `memory_messages`.

`Transcript` is one part of `memory.Memory`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import json
import logging

from django.contrib.postgres.aggregates import BoolOr
from django.db.models import Min, Q

from . import attachments
from .memory_rows import _drawn, _exchange
from .memory_text import _plain, _words, askai_of
from .models.memory import TranscriptMessage
from .stopping import STOP_NOTE

log = logging.getLogger("rouh.memory")


def _askai_answer(before: dict | None, row: dict) -> None:
    """Mark an answer as Ask AI's when the question it answers was asked there."""
    if (row["role"] == "assistant" and before is not None and before.get("askai")
            and before.get("root") == row.get("root")):
        row["askai"] = {"answer": True}


class Transcript:
    """What the page reads of a chat."""

    @staticmethod
    def _said(r) -> dict | None:
        """One stored row as the page draws it, or None when it draws nothing."""
        # A note Rouh's own software handed the model in the person's place
        # (`add_message`). It was never on the screen while it was being
        # answered, and reading the chat back must not put it there either,
        # under their name: "There is a message under my name that I never
        # wrote - instructions to the robot" (feedback fr_2f27e92125ba).
        if r.get("note"):
            # But a message sent for the person, as they allow, is one they can read: on their
            # side, marked as sent for them (`rouh/chief_of_staff.py`).
            from . import chief_of_staff

            sent = chief_of_staff.sent_for(_plain(json.loads(r["content"])))
            return {"id": r["id"], "ts": r["ts"], "role": "user", "text": sent, "sent_for": True,
                    **({"root": int(r["root"])} if r.get("root") is not None else {})} if sent else None
        content = json.loads(r["content"])
        text = _words(r["role"], content)
        files = attachments.markers_in(content)
        if not text and not files:
            return None
        # The id goes with it because a card says which message it came
        # after, and the page cannot put the two in one stream without
        # being able to match the two numbers up.
        row = {"id": r["id"], "ts": r["ts"], "role": r["role"], "text": text}
        # A question asked in Ask AI, or the answer it had there: drawn with
        # the page it was about, and never offered to be asked again here.
        asked = askai_of(content) if r["role"] == "user" else None
        if asked is not None:
            row["askai"] = {k: asked[k] for k in ("title", "doc", "passage")}
        # A message somebody else said in a shared page's room: drawn under their name (`rouh/rooms.py`).
        from . import rooms

        said_by = rooms.room_of(content) if r["role"] == "user" else None
        if said_by is not None:
            row["room"] = {k: said_by[k] for k in ("name", "label", "kind", "quote", "may")}
        if r.get("root") is not None:
            row["root"] = int(r["root"])
        if files:
            row["attachments"] = files
        # The note written in the person's place when they pressed Stop
        # (`stopping.STOP_NOTE`). It is stored as one of their messages
        # because that is what the model has to read, and it is marked
        # here because on screen it is not a message at all: it is the
        # line under a half-finished answer saying why it stops there.
        if text == STOP_NOTE:
            row["stopped"] = True
        # A notice's words kept in its chat (`add_notice`): drawn as Rouh's,
        # with nothing under it that would ask it again.
        if r.get("notice"):
            row["notice"] = True
        return row

    def transcript(self, session_id: str, limit: int = 200) -> list[dict]:
        """Plain text for the UI, not for the model.

        Files the person attached come back beside the words rather than inside
        them, so a reloaded page can draw the same chips and thumbnails it drew
        when they were sent. A message that is nothing but a screenshot has no
        text at all and still has to appear, or reloading loses it.

        Only the live version of each exchange is here. The tries behind it are
        kept and are reached with the arrows under the message, which ask for
        one by number (`pick_version`); reading them all back would draw the
        same question four times.
        """
        return self.transcript_page(session_id, limit)[0]

    def transcript_page(self, session_id: str, limit: int = 200,
                        before: tuple[int, int] | None = None) -> tuple[list[dict], str]:
        """`transcript`, a page at a time: the `limit` rows before `before`, and where the
        page before this one ends, or "" when there is nothing older.

        `before` is that mark as it was handed out, (exchange, id) of the oldest row read:
        the rows are read newest exchange first, so the next page is every row that comes
        after it in that order. The page reads the last page of a chat with the handshake and
        each page before it as the person scrolls up to it (`/api/transcript`); until 23
        October 2026 it had the last forty rows and nothing older could be read back at all.
        """
        found = TranscriptMessage.objects.filter(session_id=session_id, live=True)
        if before is not None:
            exchange, row = before
            found = found.alias(ex=_exchange()).filter(Q(ex__lt=exchange) | Q(ex=exchange, id__lt=row))
        with self._lock:
            rows = _drawn(found.order_by(_exchange().desc(), "-id"), limit)
        older = f"{rows[-1]['root']}.{rows[-1]['id']}" if rows and limit and len(rows) >= limit else ""
        out = []
        for said in self._told(session_id, list(reversed(rows)), before[0] if before is not None else None):
            _askai_answer(out[-1] if out else None, said)
            out.append(said)
        # And how many tries each of those exchanges has behind it, which is
        # what the counter under a message says. Only the ones with more than
        # one are looked up: most exchanges were asked once and have nothing to
        # step through.
        oldest = min((row["root"] for row in out if row.get("root")), default=None)
        if oldest is not None:
            more = self._many_tries(session_id, oldest)
            for row in out:
                spread = more.get(row.get("root"))
                if spread:
                    row.update(spread)
        # The replies each answer offered, on the answer's last row, drawn under it as they now stand: the
        # chosen one ticked, the rest as they were left (`rouh/suggested_replies.py`).
        from . import suggested_replies

        try:
            offers = suggested_replies.of_chat(session_id, {row.get("root") for row in out
                                                            if row.get("role") == "assistant"})
        except Exception:  # noqa: BLE001 - the words read back without their buttons
            log.exception("the replies offered in %s could not be read", session_id)
            offers = {}
        if offers:
            last_of: dict[int, dict] = {}
            for row in out:
                if row.get("role") == "assistant" and row.get("root") in offers:
                    last_of[row["root"]] = row
            from . import chief_of_staff

            # Where the person answered with the message drafted for them, the replies under it are over.
            taken = chief_of_staff.drafted_under(session_id, [row["id"] for row in last_of.values() if row.get("id")])
            for r, row in last_of.items():
                if row.get("id") not in taken:
                    row["replies"] = offers[r]
        # What the person can say about a message sent for them needs the draft it was (`rouh/chief_of_staff.py`).
        if any(row.get("sent_for") for row in out):
            from . import chief_of_staff

            try:
                chief_of_staff.sent_drafts(session_id, out)
            except Exception:  # noqa: BLE001 - the words read back without their Feedback button
                log.exception("the messages sent for the person in %s could not be matched to their drafts", session_id)
        # And the message drafted for the person under the report it answers (`rouh/chief_of_staff.py`).
        if out and before is None:
            from . import chief_of_staff

            try:
                draft = chief_of_staff.waiting(session_id)
            except Exception:  # noqa: BLE001 - the words read back without it
                log.exception("the draft waiting in %s could not be read", session_id)
                draft = None
            for row in out if draft else ():
                if row.get("id") == draft["report"]:
                    row["chief"] = draft
        return out, older

    def _many_tries(self, session_id: str, since_root: int) -> dict[int, dict]:
        """The exchanges of this chat that were asked more than once.

        `{root: {"version", "versions", "edited"}}`, and nothing at all for the
        exchanges with one try, which is nearly all of them.
        """
        with self._lock:
            # `id>=?` as well as the exchange, and it is not redundant: an
            # exchange's root is the id of the row that began it, so a row can
            # never belong to an exchange newer than itself. That makes the
            # extra condition true wherever the first one is, and it is the one
            # of the two an index can be read with.
            rows = (TranscriptMessage.objects
                    .filter(session_id=session_id, id__gte=since_root)
                    .annotate(exchange=_exchange()).filter(exchange__gte=since_root)
                    .values("exchange", "version")
                    .annotate(first=Min("id"), live=BoolOr("live"))
                    .order_by("exchange", "version"))
            by_root: dict[int, list] = {}
            for r in rows:
                by_root.setdefault(int(r["exchange"]), []).append(r)
            out: dict[int, dict] = {}
            for root, tries in by_root.items():
                if len(tries) < 2:
                    continue
                asks = set()
                for t in tries:
                    one = (TranscriptMessage.objects.filter(id=t["first"])
                           .values_list("content", flat=True).first())
                    asks.add(_plain(json.loads(one)) if one is not None else "")
                live = next((int(t["version"]) for t in tries if t["live"]),
                            int(tries[-1]["version"]))
                out[root] = {"version": live, "versions": len(tries),
                             "edited": len(asks) > 1}
        return out
