"""An exchange asked again: its tries, and the branch of the conversation each one is.

The conversation is a tree of tries, and the one being read is the path the person's choices pick through it:
`_relive` puts `live` on that path. On top of it, what the page asks for: another try of an exchange
(`another_try`), stepping between them (`pick_version`), where a fork comes off (`fork_point`), and whole
exchanges moved to another chat (`move_exchanges`).

A whole chat copied into a new one is `memory_branches`.

`Tries` is one part of `memory.Memory`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import json

from django.contrib.postgres.aggregates import BoolOr
from django.db import transaction
from django.db.models import Case, Max, Min, Q, Value, When

from . import attachments, conversations, plan_lines
from .memory_rows import _drawn, _exchange, _in_exchange, _row_id
from .memory_text import _begins_a_question, _plain, _words
from .models.memory import TranscriptMessage


class Tries:
    """The tries of each exchange, and the path through them that is the conversation."""

    # --- branches ------------------------------------------------------------
    #
    # Petar, 4 November 2026: "I wanted a second answer by pressing the smart
    # model. but it kept the message below instead of forking the conversation
    # from that point on." An exchange answered again - retry, Smart or Cheaper,
    # an edited question - is a branch of the conversation at that point. Each
    # try's first row says which try of the exchange before it it was asked
    # after (`follows`), so the conversation is a tree of tries, and the one
    # being read is the path through it that the person's choices pick
    # (`picked`): `live` is that path, kept on the rows so that every reader of
    # the conversation - the model's window, the page, search - reads it
    # without knowing there is a tree at all. Nothing is ever deleted: going
    # back to the first answer with the arrows under it brings back everything
    # that followed it.

    def _tries(self, session_id: str) -> list[list[dict]]:
        """This chat's exchanges in the order of the conversation, each a list of its
        tries: their rows, their first row, what the first row follows and whether it
        was the try picked. Under the caller's lock."""
        rows = (TranscriptMessage.objects.filter(session_id=session_id)
                .annotate(exchange=_exchange())
                .values("id", "exchange", "version", "follows", "picked", "live", "notice")
                .order_by("exchange", "id"))
        out: list[list[dict]] = []
        at: dict[tuple, dict] = {}
        last = None
        for r in rows:
            key = (int(r["exchange"]), int(r["version"]))
            if r["exchange"] != last:
                out.append([])
                last = r["exchange"]
            node = at.get(key)
            if node is None:
                node = {"key": key, "first": int(r["id"]), "follows": r["follows"],
                        "picked": bool(r["picked"]), "notice": bool(r["notice"]), "rows": []}
                at[key] = node
                out[-1].append(node)
            node["rows"].append((int(r["id"]), bool(r["live"])))
        return out

    @staticmethod
    def _chosen(tries: list[dict], seen: set) -> dict | None:
        """Which try of one exchange is on the branch being read: of the tries asked
        after something on it (or after nothing written down, which is every row
        from before branches), the one picked, else the newest of them."""
        fits = [t for t in tries if t["follows"] is None or t["follows"] in seen]
        if not fits:
            return None
        return next((t for t in reversed(fits) if t["picked"]), fits[-1])

    def _relive(self, session_id: str) -> set:
        """Put `live` on the rows of the branch being read and take it off every
        other, and say which tries changed. Under the caller's lock and transaction."""
        seen: set = set()
        on, off, changed = [], [], set()
        for tries in self._tries(session_id):
            chosen = self._chosen(tries, seen)
            for t in tries:
                want = t is chosen
                moved = [i for i, live in t["rows"] if live != want]
                if moved:
                    changed.add(t["key"])
                    (on if want else off).extend(moved)
            if chosen is not None and not chosen["notice"]:
                seen.add(chosen["first"])
        if on:
            TranscriptMessage.objects.filter(id__in=on).update(live=True)
        if off:
            TranscriptMessage.objects.filter(id__in=off).update(live=False)
        return changed

    def _materialize(self, session_id: str) -> None:
        """Write down what each try follows where nothing says it yet, which is a
        chat from before branches: the line it was read as. Done the first time one
        of its exchanges is answered again, so the branch starts from the line on the
        screen. Under the caller's lock and transaction."""
        seen: set = set()
        tail = None
        fill: dict = {}
        for tries in self._tries(session_id):
            for t in tries:
                if t["follows"] is None and not t["notice"] and tail is not None:
                    t["follows"] = tail
                    fill.setdefault(tail, []).append(t["first"])
            chosen = self._chosen(tries, seen)
            if chosen is not None and not chosen["notice"]:
                seen.add(chosen["first"])
                tail = chosen["first"]
        for follows, firsts in fill.items():
            TranscriptMessage.objects.filter(id__in=firsts).update(follows=follows)

    def _tail(self, session_id: str) -> int | None:
        """The first row of the try the conversation being read ends on: what a new
        exchange follows. Notices are on every branch and are never followed."""
        last = (TranscriptMessage.objects.filter(session_id=session_id, live=True, notice=False)
                .annotate(exchange=_exchange()).order_by("-exchange", "-id")
                .values("exchange", "version").first())
        if last is None:
            return None
        return (TranscriptMessage.objects.filter(_in_exchange(last["exchange"]),
                                                 version=last["version"])
                .aggregate(first=Min("id"))["first"])

    def _follows_of(self, root: int):
        """What the try of an exchange being answered again follows: what the try it
        replaces did, the one picked, so the new one is its sibling."""
        rows = TranscriptMessage.objects.filter(_in_exchange(root))
        row = (rows.order_by("-picked", "-live", "id").values("follows").first())
        return row["follows"] if row else None

    def current_try(self, session_id: str) -> int | None:
        """The first row of the try of the exchange a chat's conversation ends on: the
        one a turn running in it is writing, once its question is written down."""
        if not session_id:
            return None
        with self._lock:
            return self._tail(session_id)

    def took_branch(self, session_id: str, root: int) -> set | None:
        """Which tries came on or off the screen when this exchange was last answered
        again, once: None when nothing has been written since it was asked about."""
        return self._branched.pop((session_id, int(root)), None)

    def tries_of(self, session_id: str, keys) -> list[int]:
        """The first row of each of these tries, by (exchange, version)."""
        keys = list(keys or [])
        if not keys:
            return []
        q = Q()
        for ex, version in keys:
            q |= (_in_exchange(int(ex)) & Q(version=int(version)))
        with self._lock:
            got = (TranscriptMessage.objects.filter(q, session_id=session_id)
                   .annotate(exchange=_exchange()).values("exchange", "version")
                   .annotate(first=Min("id")))
            return [int(g["first"]) for g in got]

    # --- asking the same thing again ----------------------------------------
    #
    # Re-asking used to mean sending the same words a second time, which left
    # the conversation holding two identical questions one above the other and
    # the answer to the first still in between them. An exchange is now a thing
    # with tries: the new answer takes the old one's place, the old one is kept,
    # and the arrows under the message step between them.

    def adopt(self, session_id: str, message_id: int) -> int | None:
        """Give an exchange written before there were exchanges a root.

        Everything from `message_id` up to the next question is one exchange,
        and this is what says so, once, the first time somebody retries one of
        them. The walk forward stops at the next row that begins a question of
        its own: a `user` row that is not a tool result and is not the note
        written when a turn is stopped.

        Returns the root, or None when there is no such message in this chat.
        """
        message_id = _row_id(message_id)
        if message_id is None:
            return None
        with self._lock, transaction.atomic():
            row = (TranscriptMessage.objects.filter(id=message_id, session_id=session_id)
                   .values("id", "role", "root").first())
            if row is None or row["role"] != "user":
                return None
            if row["root"] is not None:
                return int(row["root"])
            after = (TranscriptMessage.objects
                     .filter(session_id=session_id, id__gte=message_id)
                     .order_by("id").values("id", "role", "content", "root"))
            mine = []
            for i, r in enumerate(after):
                if r["root"] is not None:
                    break
                if i and _begins_a_question(r["role"], r["content"]):
                    break
                mine.append(int(r["id"]))
            TranscriptMessage.objects.filter(id__in=mine).update(
                root=message_id, version=1, live=True)
        return int(message_id)

    def _question_row(self, session_id: str, message_id: int) -> int | None:
        """Which question begins the exchange this message is part of.

        A message written since exchanges existed carries its root and says so
        outright. One written before them does not, and the answer is found by
        walking back to the nearest thing the person actually asked - which is
        what the retry button on an old reply needs, because the id it sends is
        the reply's own.
        """
        message_id = _row_id(message_id)
        if message_id is None:
            return None
        with self._lock:
            row = (TranscriptMessage.objects.filter(id=message_id, session_id=session_id)
                   .values("id", "role", "content", "root").first())
            if row is None:
                return None
            if row["root"] is not None:
                return int(row["root"])
            if _begins_a_question(row["role"], row["content"]):
                return int(row["id"])
            # bounded: only rows from before exchanges, which nothing adds to
            back = list(TranscriptMessage.objects
                        .filter(session_id=session_id, id__lt=message_id)
                        .order_by("-id").values("id", "role", "content", "root"))
        for r in back:
            if r["root"] is not None:
                return int(r["root"])
            if _begins_a_question(r["role"], r["content"]):
                return int(r["id"])
        return None

    def _question_of(self, root: int, version: int | None = None):
        """The words an exchange was asked with, as they were stored, and
        whether they were a note of Rouh's own rather than the person's
        (`add_message`)."""
        with self._lock:
            rows = TranscriptMessage.objects.filter(_in_exchange(root))
            rows = rows.filter(live=True) if version is None else rows.filter(version=version)
            row = rows.order_by("id").values("content", "note").first()
        if row is None:
            return None, False
        return json.loads(row["content"]), bool(row["note"])

    def another_try(self, session_id: str, message_id: int,
                    text: str | None = None) -> dict | None:
        """Get an exchange ready to be answered again, and say how to do it.

        `message_id` is any message of the exchange - the question itself, or
        the answer under it, which is what the retry button on Rouh's own
        reply sends. `text` is the person's edited wording, or None to ask the
        same thing again.

        Nothing is superseded here: the old version stays live until the new
        question is actually written down, so a retry that is cancelled before
        the model answers leaves the conversation exactly as it was.

        Returns `{"root", "version", "content", "note"}`, or None when there is
        no such exchange. `note` is an answer to one of Rouh's own notes being
        asked for again, whose question is that note again and still not the
        person's words.
        """
        root = self._question_row(session_id, message_id)
        if root is None:
            return None
        with self._lock:
            # A notice kept in the chat was asked by nobody (`add_notice`).
            if TranscriptMessage.objects.filter(id=root, notice=True).exists():
                return None
        if self.adopt(session_id, root) is None:
            return None
        with self._lock:
            top = (TranscriptMessage.objects.filter(_in_exchange(root))
                   .aggregate(v=Max("version"))["v"])
        version = int(top or 1) + 1
        was, note = self._question_of(root)
        if text is None:
            if was is None:
                return None
            content = was
        elif isinstance(was, list) and any(
                isinstance(b, dict) and b.get("type") != "text" for b in was):
            # The words change; what they attached does not. A question edited
            # into one that had lost the screenshot it was asked about would be
            # a different question, about nothing.
            kept = [b for b in was if not (isinstance(b, dict) and b.get("type") == "text")]
            content = kept + [{"type": "text", "text": text}]
        else:
            content = text
        return {"root": root, "version": version, "content": content,
                "note": note and text is None}

    def fork_point(self, session_id: str, message_id: int) -> dict | None:
        """Where a fork taken from a message being edited comes off, and its files.

        Fork on the box a message is edited in asks the new words in a fork
        rather than here (`rouh/forks.py`). As with an edit asked again in
        place (`another_try`), the words change and the files do not: `root`
        is the exchange the fork comes off just above, `files` what the question
        was asked with, each with the key it is kept under (two files of one
        message can be under two), and `uploaded_in` the first of those keys. None when there is no such message in this chat.
        """
        root = self._question_row(session_id, message_id)
        if root is None:
            return None
        was, _note = self._question_of(root)
        marks = attachments.markers_in(was)
        return {"root": root, "files": [{"id": m["id"], "session_id": m.get("session_id") or ""}
                                        for m in marks if m.get("id")],
                "uploaded_in": next((m["session_id"] for m in marks if m.get("session_id")), "")}

    def versions(self, root: int) -> list[dict]:
        """Every try of this exchange, oldest first: its number and its question."""
        root = _row_id(root)
        if root is None:
            return []
        with self._lock:
            # One row per try: its number, the first row it wrote (which is the
            # question it was asked with), and whether any of it is live.
            rows = list(TranscriptMessage.objects.filter(_in_exchange(root))
                        .values("version").annotate(first=Min("id"), live=BoolOr("live"))
                        .order_by("version"))
            asked = {}
            for r in rows:
                one = (TranscriptMessage.objects.filter(id=r["first"])
                       .values_list("content", flat=True).first())
                asked[int(r["version"])] = _plain(json.loads(one)) if one is not None else ""
        return [{"version": int(r["version"]), "ask": asked[int(r["version"])],
                 "live": bool(r["live"])} for r in rows]

    def exchange(self, root: int) -> dict:
        """What the arrows under a message have to say: which try, of how many.

        `edited` is true when the tries were not all asked with the same words,
        which is the difference between retrying an answer and rewriting the
        question. The page draws the counter under the question only when it is
        true, because a counter under words that never changed says nothing.
        """
        tries = self.versions(root)
        live = next((t["version"] for t in tries if t["live"]), 1)
        asks = {t["ask"] for t in tries}
        return {"root": int(root), "version": live, "versions": len(tries),
                "edited": len(asks) > 1}

    def pick_version(self, session_id: str, root: int, version: int) -> dict | None:
        """Step the conversation to one of an exchange's tries.

        What this changes is the conversation itself, not just the picture of
        it: the version chosen is what the page draws and what the model is
        sent from here on. Nothing is deleted either way.
        """
        root, version = _row_id(root), _row_id(version)
        if root is None or version is None:
            return None
        with self._lock, transaction.atomic():
            has = TranscriptMessage.objects.filter(
                _in_exchange(root), session_id=session_id, version=version).exists()
            if not has:
                return None
            # The try chosen, and with it the branch it is on: what followed that
            # try, the last time it was the one being read, comes back with it.
            self._materialize(session_id)
            TranscriptMessage.objects.filter(_in_exchange(root)).update(
                picked=Case(When(version=int(version), then=Value(True)), default=Value(False)))
            changed = self._relive(session_id)
        out = self.exchange(root)
        out["messages"] = self.exchange_transcript(session_id, root)
        # Whether anything but this exchange came on or off the screen, which the
        # page answers by drawing the conversation again rather than one exchange.
        out["branched"] = any(key[0] != int(root) for key in changed)
        out["changed"] = sorted(changed)
        return out

    def move_exchanges(self, from_session: str, to_session: str, roots) -> int:
        """Move whole exchanges, every try and every row of each, from one chat to another. How many rows.

        Petar, 7 December 2026: a weekly Clockwork check had answered straight into General, "We were
        supposed to have only forks here, not chat messages", so its turns are moved into its own fork of
        General (`timekeeper.Timekeeper._settle_strays`). Nothing is deleted. In the chat they leave, a try
        that followed one of them follows what that one followed, so the branch being read is the same
        line with them taken out; in the chat they go to, they are read as one line, oldest first."""
        roots = sorted({int(r) for r in roots or () if _row_id(r) is not None})
        if not roots or not from_session or not to_session or from_session == to_session:
            return 0
        with self._lock, transaction.atomic():
            # bounded: the exchanges named, and no others
            rows = list(TranscriptMessage.objects.filter(session_id=from_session)
                        .annotate(exchange=_exchange()).filter(exchange__in=roots)
                        .values("id", "follows", "role", "content", "note", "live"))
            if not rows:
                return 0
            ids = {int(r["id"]) for r in rows}
            above = {int(r["id"]): r["follows"] for r in rows if r["follows"] is not None}
            # What each moved try followed, followed through a run of moved ones to the first that stays.
            followed = set(TranscriptMessage.objects.filter(session_id=from_session, follows__in=ids)
                           .exclude(id__in=ids).values_list("follows", flat=True))
            for moved in sorted(followed):
                before = above.get(moved)
                for _ in range(len(ids) + 1):
                    if before not in ids:
                        break
                    before = above.get(before)
                TranscriptMessage.objects.filter(session_id=from_session, follows=moved).exclude(
                    id__in=ids).update(follows=before)
            TranscriptMessage.objects.filter(id__in=ids).update(session_id=to_session, follows=None)
            self._relive(from_session)
            self._relive(to_session)
        # The chats' own records of the words (`_record_chat_turn`), which the lists count and search: each
        # moved turn's words go with it, the newest of the same words in the chat they leave.
        from .models import ChatMessage

        for row in sorted(rows, key=lambda r: int(r["id"])):
            if row["note"] or not row["live"]:
                continue
            try:
                content = json.loads(row["content"])
            except (TypeError, ValueError):
                content = row["content"]
            whole = " ".join((_words(row["role"], content) or "").split())
            said = " ".join((_words(row["role"], plan_lines.split(content)[0]) or "").split()) \
                if row["role"] == "assistant" else whole
            if not said:
                continue
            # One kept before 25 December 2026 has the lines of plan in it too.
            kept = (ChatMessage.objects.filter(chat_id=from_session, role=row["role"], body__in=[said, whole])
                    .order_by("-seq").values_list("id", flat=True).first())
            if kept is not None:
                ChatMessage.objects.filter(id=kept).delete()
            conversations.add_turn(to_session, row["role"], said)
        return len(ids)

    def exchange_transcript(self, session_id: str, root: int) -> list[dict]:
        """The live rows of one exchange, drawn the way the transcript is."""
        with self._lock:
            rows = _drawn(TranscriptMessage.objects
                          .filter(_in_exchange(root), session_id=session_id, live=True)
                          .order_by("id"))
        return self._told(session_id, rows)
