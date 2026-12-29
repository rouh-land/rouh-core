"""The cards put on the screen before the object model: kept, found again and read back.

The table is `screen_cards`, which `rouh/artifacts.py` took over from.

`Cards` is one part of `memory.Memory`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import json
import time

from django.db.models import OuterRef, Q, Subquery, TextField, Value
from django.db.models.functions import Coalesce

from .memory_rows import _limited, _row_id
from .models.memory import LegacySession, ScreenCard


class Cards:
    """The `screen_cards` table."""

    # --- what has been on the screen ----------------------------------------
    #
    # Everything put on the screen is kept, with a sentence saying what it was.
    # This is a voice-first tool: the screen scrolls away and cannot be pointed
    # at, so "show me that table of jobs again" has to be answerable. Without a
    # description there is nothing to match those words against, which is why
    # the description is stored beside the card rather than derived from it.

    def add_card(self, title: str, description: str, spec, session_id: str | None = None,
                 after_message_id: int | None = None) -> int:
        """Keep a card, against the chat it was drawn in and the turn that drew it.

        Cards belong to a chat for the same reason messages do: the canvas is
        what was shown while that conversation was being had, and switching to
        another one has to show that one's screen rather than everything ever
        drawn. A caller that does not say which chat means the one the turn
        now running is answering into (`ANSWERING`), and the active chat when
        nothing is being answered. Not simply the active chat: a turn runs to
        the end in the thread it was asked in even after the person has gone
        off to look at another one, and a card it draws on the way belongs
        under that question rather than wherever they happen to be standing.

        `after_message_id` is the message this card came after. A caller that
        does not say means the newest message in that chat, which during a turn
        is the assistant turn whose tool call is drawing this card: it asked
        for the card, so the card belongs under it. That is an ordering fact
        and nothing else - what the card holds stays in `spec` and is never
        copied into `messages` - and it is what lets the transcript put
        messages and cards back in the order they happened.

        Null is a real answer and always has been: a chat with nothing said in
        it yet has no message to come after, and every card drawn before this
        column existed has none either. Both fall back to ordering by `ts`.
        """
        session_id = session_id or self.answering_chat()
        if after_message_id is None:
            after_message_id = self.last_message_id(session_id)
        with self._lock:
            made = ScreenCard.objects.create(
                ts=time.time(), session_id=session_id, title=title[:200],
                description=(description or "")[:400], spec=json.dumps(spec),
                after_message_id=after_message_id)
        return int(made.id)

    def cards(self, limit: int = 20, query: str = "") -> list[dict]:
        """Newest first. `query` matches the title and the description.

        Matched without regard to case, as SQLite's LIKE did. What is typed is
        matched as it is: a per-cent sign or an underscore in it is that
        character and not a wildcard, which is the one way this is stricter
        than the LIKE it replaced.
        """
        rows = ScreenCard.objects.all()
        said = query.strip()
        if said:
            rows = rows.filter(Q(title__icontains=said) | Q(description__icontains=said))
        with self._lock:
            return list(_limited(rows.order_by("-id")
                                 .values("id", "ts", "title", "description"), limit))

    def card_history(self, before: int | None = None, limit: int = 10,
                     session_id: str | None = None) -> list[dict]:
        """A page of the canvas, newest first, each card whole.

        This is what the page draws when it opens, and again each time the
        reader scrolls back past the oldest card it holds. `before` is the
        number of the oldest card already on the page, so a page asks for what
        comes before what it has rather than for "page 3": cards are only ever
        added at the top, so a numbered page would shift under the reader
        every time the assistant drew something new.
        """
        rows = ScreenCard.objects.all()
        if before is not None:
            rows = rows.filter(id__lt=int(before))
        # None means every card there has ever been, which is what the tools
        # that search the whole history want. A chat id means that chat's
        # canvas, which is what the page wants.
        if session_id is not None:
            rows = rows.filter(session_id=session_id)
        with self._lock:
            rows = list(rows.order_by("-id").values(
                "id", "ts", "title", "description", "spec", "after_message_id")
                [:max(1, int(limit))])
        out = []
        for row in rows:
            card = dict(row)
            try:
                card["spec"] = json.loads(card["spec"])
            except (TypeError, ValueError):
                # One unreadable row must not take the whole history with it.
                card["spec"] = {"blocks": []}
            out.append(card)
        return out

    def all_cards(self) -> list[dict]:
        """Every card there has ever been, oldest first, with where it was drawn.

        The one read the artifact model's migration does. It carries the chat
        each card was drawn in and that chat's task, because who owns a card is
        decided from those two and asking again per card would be a query a
        card. Oldest first so the numbers go into the new table in the order
        they were handed out.
        """
        # The legacy `sessions` row a card was drawn in, if it is still there:
        # the LEFT JOIN this read always was, said as two small subqueries
        # because nothing in the database ties a card to a session.
        session = LegacySession.objects.filter(id=OuterRef("session_id"))
        with self._lock:
            # bounded: an old table, read once as Rouh starts and never by a page
            rows = list(ScreenCard.objects.order_by("id").annotate(
                task=Coalesce(Subquery(session.values("task")[:1]), Value(""),
                              output_field=TextField()),
                chat_title=Subquery(session.values("title")[:1]),
            ).values("id", "ts", "session_id", "title", "description", "spec",
                     "after_message_id", "task", "chat_title"))
        out = []
        for row in rows:
            card = dict(row)
            try:
                card["spec"] = json.loads(card["spec"])
            except (TypeError, ValueError):
                card["spec"] = {"blocks": []}
            out.append(card)
        return out

    def card(self, card_id: int) -> dict | None:
        card_id = _row_id(card_id)
        if card_id is None:
            return None
        with self._lock:
            row = (ScreenCard.objects.filter(id=card_id)
                   .values("id", "ts", "title", "description", "spec", "after_message_id")
                   .first())
        if row is None:
            return None
        out = dict(row)
        out["spec"] = json.loads(out["spec"])
        return out
