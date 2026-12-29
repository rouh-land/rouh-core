"""A chat as the model is sent it: Anthropic messages, oldest first, in a shape the API takes.

- a slice of a conversation made into one the API will accept (`repair_history`), and what a fork leaves
  behind of the chat it came off (`drop_carried_stops`): pure, and no table is read;
- the messages a turn sends (`history`), what a fork carries of the chats above it (`carried_sent`), and the
  rows both are made from (`_window`).

The same rows as the page draws them are `memory_transcript`.

`Messages` is one part of `memory.Memory`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import json
from typing import Callable

from . import case_lines, context_editing, forks, objects, servercalls
from .memory_rows import _exchange, _least, _limited, _limited_none, _on_stage, _room, live_rows
from .memory_text import _blocks_of_type, _plain
from .models.memory import TranscriptMessage
from .stopping import STOP_NOTE


def repair_history(msgs: list[dict]) -> list[dict]:
    """Make a slice of a conversation into one the API will accept.

    Pure and side-effect free so it can be tested without a database.
    """
    msgs = _history_from_user(msgs)
    msgs = _history_without_unanswered_tail(msgs)
    out = _history_without_broken_tool_pairs(msgs)

    # Dropping a pair in the middle can leave the front invalid again.
    out = _history_from_user(out)
    out = _history_without_empty_text(out)

    # 5. A call of Anthropic's own (web search, web fetch, the tool search,
    #    code execution) whose result is not where the API looks for it. A
    #    turn that failed after the model asked for one of those beside one of
    #    Rouh's tools left the reply holding it stored, waiting on a result
    #    the API never gave; the next question after it is refused, and so is
    #    every one after that (`rouh/servercalls.py`). Taken out on the way,
    #    like the empty text above, with nothing deleted from the database.
    out = servercalls.repair(out, where="a chat's history")
    return out


def drop_carried_stops(msgs: list[dict]) -> list[dict]:
    """What a fork carries of the chat it came off, without any turn stopped there.

    A stopped turn is stored with `stopping.STOP_NOTE` in the person's place,
    which tells the model to carry on from what they say next: right in the
    chat it was stopped in, and wrong in a fork, where what they say next is
    about something else. On 3 November 2026 forks of General read a request
    stopped there as still open and kept saying it was on hold, and a note of
    any kind in its place was asked away the same day (‹owner›: "Just remove
    the rule/note altogether"). Leaving only the note out was not enough: the
    stopped request then sat right above the fork's first words, read as one
    message with them, and on 4 November 2026 a fork about something else
    entirely started a job for the request stopped in General.

    So a fork carries no stopped exchange at all: the request the person
    stopped, whatever was said or called of it before the stop, and the note.
    It is still in the chat it was asked in, which reads it as before; in a
    fork it is asked again if it is wanted. Pure: the parent's rows, and the
    caller's list, are left as they were.
    """
    out: list[dict] = []
    for m in msgs:
        if m.get("role") == "user" and _plain(m.get("content")) == STOP_NOTE:
            # Back to the person's own words that began the stopped exchange,
            # and those words with it: what the model had said or called
            # after them was part of the turn that was stopped.
            while out:
                gone = out.pop()
                if gone.get("role") == "user" and not _blocks_of_type(gone.get("content"), "tool_result"):
                    break
            continue
        out.append(m)
    return out


def _history_from_user(msgs: list[dict]) -> list[dict]:
    """Drop the unusable prefix without changing the caller's list."""
    msgs = list(msgs)

    # Front: drop until a user message that is not a set of tool results.
    while msgs:
        first = msgs[0]
        if first.get("role") != "user":
            msgs.pop(0)
            continue
        if _blocks_of_type(first.get("content"), "tool_result"):
            msgs.pop(0)
            continue
        break
    return msgs


def _history_without_unanswered_tail(msgs: list[dict]) -> list[dict]:
    """Drop trailing unanswered tool calls from a copy of the list."""
    msgs = list(msgs)

    # Back: drop an assistant turn that asked for a tool nobody answered.
    while msgs:
        last = msgs[-1]
        if last.get("role") != "assistant":
            break
        asked = {b.get("id") for b in _blocks_of_type(last.get("content"), "tool_use")}
        if not asked:
            break
        msgs.pop()
        # Whatever came before it may now be dangling in the same way.
    return msgs


def _history_without_broken_tool_pairs(msgs: list[dict]) -> list[dict]:
    """Keep complete tool pairs and other messages in their original order."""
    # Middle: a tool call whose answer is missing breaks the pair, so drop both
    # sides rather than guess at a result that was never produced.
    out: list[dict] = []
    i = 0
    while i < len(msgs):
        msg = msgs[i]
        asked = {b.get("id") for b in _blocks_of_type(msg.get("content"), "tool_use")}
        if msg.get("role") == "assistant" and asked:
            nxt = msgs[i + 1] if i + 1 < len(msgs) else None
            answered = set()
            if nxt is not None and nxt.get("role") == "user":
                answered = {
                    b.get("tool_use_id")
                    for b in _blocks_of_type(nxt.get("content"), "tool_result")
                }
            if not asked.issubset(answered):
                i += 2 if nxt is not None and answered else 1
                continue
        out.append(msg)
        i += 1
    return out


def _history_without_empty_text(msgs: list[dict]) -> list[dict]:
    """Remove empty text blocks without dropping whole messages."""
    # 4. A text block with nothing in it is refused outright, with no index to
    #    say which message it came from ("messages: text content blocks must be
    #    non-empty"). One of those was stored on 2026-09-20 by the turn-mark
    #    stripping in brain.py, which is fixed now, and it killed the chat it
    #    was in for every later turn. This is the same fault as the three
    #    above and gets the same treatment, because the one that matters is
    #    whichever one nobody has thought of yet: a window is repaired on its
    #    way out, so a chat already holding a bad block answers again without
    #    anything being deleted from the database.
    return [_without_empty_text(m) for m in msgs]


def _without_empty_text(msg: dict) -> dict:
    """The message with any text block that holds no text taken out.

    Whitespace counts as empty: the API strips it and then refuses what is
    left. A message whose blocks all go is kept with none, which the API
    accepts, rather than dropped, because dropping it could break the
    tool_use/tool_result pairing the passes above have just settled.
    """
    blocks = msg.get("content")
    if not isinstance(blocks, list):
        return msg
    kept = [
        b for b in blocks
        if not (isinstance(b, dict) and b.get("type") == "text"
                and not str(b.get("text") or "").strip())
    ]
    return msg if len(kept) == len(blocks) else dict(msg, content=kept)


class Messages:
    """What the model is sent of a chat."""

    def history(self, session_id: str, limit: int = 40,
                before: int | None = None, *,
                limit_of: Callable[[str], int] | None = None,
                lean: bool = True, files=None, turn: bool = False, window: bool = False) -> list[dict]:
        """The last `limit` messages, oldest first, in Anthropic message shape.

        `window` sends it from where its window starts with its summary, as a turn does (`chat_window`), for
        the panel that sizes it. `turn` is a chat's turn asking (`brain`, `luna`, `compat`), which obeys the history row's switch in the
        strip's panel (`reading.history_on`; Petar, 25 November 2026): off, the chat's own earlier messages are
        left out and only the parent chats a fork carries, each by its own switch, are sent.

        A `limit` below zero is every message the chat has, which is how every
        chat but General is sent (`rouh/chatkinds.py`).

        Only the live version of each exchange, which is the conversation as it
        stands: a try the person has stepped away from is kept on disk and is
        not part of what the model is asked.

        `before` is the root of an exchange being answered again, and it cuts
        the history off in front of it. A retry is that question asked again
        from where it was asked, so the window it goes out in is the one it had
        the first time - not one with its own old answer in it.

        A tail slice of a conversation is not automatically a valid conversation,
        and an invalid one is rejected outright with a 400 that never mentions
        which turn caused it. Three things have to be true, and each was learned
        by breaking:

        1. It starts with a user message. A leading assistant turn is rejected.
        2. That first user message is not a set of tool results. Tool results
           must follow the tool call they answer, and the call is on the
           assistant turn just before - which a tail slice may have cut off.
           This is what a live session actually hit: "messages.0.content.0:
           unexpected tool_use_id found in tool_result blocks".
        3. It does not end on an assistant turn that asked for a tool and never
           got an answer. That happens whenever a turn is cancelled between the
           model asking and the tool replying, which barge-in does routinely.
           Appending the next question after it is rejected the same way.

        Once any of these is wrong the session stays broken for every later
        turn, because the same bad prefix is replayed each time.

        A fork is asked with what it came off in front of its own words: the
        chat it was forked from, up to the message it was forked after, and
        that chat's own parent before it if it is a fork too (`rouh/forks.py`).
        The fork's own turns come first out of the `limit`, because they are
        what is being talked about, and what is left of it is filled from the
        parent. `limit_of` says, of a chat a fork came off, the most of it the
        fork may carry: what that chat is sent with itself. A fork of General,
        which is sent its newest messages and never the months behind them,
        carries that much of General and no more, however whole the fork's own
        conversation is. The joins are repaired with the rest.

        `lean` (on unless a caller wants the stored words) sends every earlier
        tool result as a stub and every picture or PDF before the person's
        last message as a line, the way every chat is sent since 17 November
        2026 (`context_editing.lean`); `files` is the attachment store, which
        names where a file is saved in its line. With it, every finished case's entry
        (somebody else's message and Rouh's whole working record of it) is sent as one
        line with a link to the case, since 25 November 2026 (`case_lines.shorten`), and every long tool
        call before this turn shortened (`context_editing.short_calls`). A chat sent whole (`limit` below
        zero) on "Chat history: summary" is sent from where its window starts, with its running summary
        in front (`rouh/chat_window.py`).
        """
        # A chat set to "Chat history: summary" (the default; `rouh/chat_window.py`) is sent from where its
        # window starts, with its running summary in front: a turn's asking only, as the panel's switch is.
        # Never for an exchange answered again from in front of the window: that is asked whole, from where
        # it was asked.
        from . import turn_reach

        if turn and turn_reach.somebody_elses():
            # A turn for somebody else, in a chat the owner talks in too: their own messages and Rouh's answers
            # to them, never the owner's half, the running summary or the chats above it (`rouh/turn_reach.py`).
            msgs = turn_reach.their_entries(self._window(session_id, limit, before=before, depth=forks.DEEP))
            msgs, _did = context_editing.lean(repair_history(msgs), store=files)
            msgs, _cases = case_lines.shorten(msgs)
            return context_editing.short_calls(msgs)[0]
        win = None
        on = True
        if turn:
            from . import reading

            on = reading.history_on(session_id)
        if (turn or window) and on and lean and _limited_none(limit):
            from . import chat_window

            win = chat_window.now(session_id)
            if win is not None and before is not None and before <= win.since:
                win = None
        msgs = self._window(session_id, limit, before=before, limit_of=limit_of,
                            since=win.since if win else None)
        if not on:
            own = self._window(session_id, limit, before=before, depth=forks.DEEP)
            msgs = msgs[:max(0, len(msgs) - len(own))]
        msgs = repair_history(msgs)
        if lean:
            msgs, _did = context_editing.lean(msgs, store=files)
            msgs, _cases = case_lines.shorten(msgs)
            msgs, _calls = context_editing.short_calls(msgs)
        if win is not None:
            from . import chat_window

            msgs = chat_window.with_summary(msgs, win.text)
        return msgs

    def carried_sent(self, session_id: str, limit: int, *,
                     limit_of: Callable[[str], int] | None = None,
                     files=None, off: frozenset | set = frozenset()) -> list[dict]:
        """What a fork is sent of the chats above it, by the very path a
        turn sends it (`history`): the ancestors' messages `_window` carries,
        repaired and stubbed. Whatever the person chose for this chat in the
        strip's panel, because the panel sizes each parent chat on or off
        (`reading`): `off` is the ancestors to leave out instead, so one alone
        is sized by leaving out all the others. [] when nothing is carried."""
        whole = self._window(session_id, limit, limit_of=limit_of, carry=True, off=off)
        own = self._window(session_id, limit, depth=forks.DEEP)
        if len(whole) <= len(own):
            return []
        sent, _did = context_editing.lean(repair_history(whole), store=files)
        carried, _cases = case_lines.shorten(sent[:max(0, len(sent) - len(own))])
        carried, _calls = context_editing.short_calls(carried)
        return carried

    def _window(self, session_id: str, limit, *, before: int | None = None,
                upto: int | None = None, depth: int = 0,
                limit_of: Callable[[str], int] | None = None,
                carry: bool = False, off: frozenset | set | None = None,
                mute: bool = False, since: int | None = None) -> list[dict]:
        """`history` before it is repaired: this chat's turns, and what it carries.

        `upto` is a message of this chat, and cuts it off after the exchange
        that message is part of: how much of a parent a fork of it carries.
        The exchange and not the id, so a question the parent asked again
        after the fork was taken still reaches the fork with its live answer.

        `off` is the chats above that this one leaves out, each chosen on its
        own in the strip's panel (`reading.parents_off`; Petar, 18 November
        2026: "a separate toggle for each"). One left out gives nothing of its
        own (`mute`) and still hands on to the one above it, cut where it was
        forked from that one, so a parent off leaves its own parent on. The
        joins either side of the gap are repaired with the rest (`history`).
        """
        def read() -> list:
            # A notice kept in the chat is the page's alone (`add_notice`).
            q = (TranscriptMessage.objects.filter(session_id=session_id, live=True,
                                                  notice=False)
                 .annotate(exchange=_exchange()))
            if before is not None:
                q = q.filter(exchange__lt=before)
            if since:
                # Where this chat's window starts (`chat_window`): only ever this chat's own rows.
                q = q.filter(exchange__gte=since)
            q = _on_stage(q, session_id)
            if upto is not None:
                edge = (TranscriptMessage.objects.filter(id=upto).annotate(ex=_exchange())
                        .values_list("ex", flat=True).first())
                q = (q.filter(exchange__lte=edge) if edge is not None
                     else q.filter(id__lte=upto))
            return list(_limited(q.order_by("-exchange", "-id").values("role", "content"), limit))

        def kept() -> list:
            # The panel, asking of a whole chat: from what is kept of it (`live_rows`), filtered as `read`.
            got = objects.held(("live_rows", session_id), lambda: live_rows(session_id))
            edge = None
            if upto is not None:
                edge = (TranscriptMessage.objects.filter(id=upto).annotate(ex=_exchange())
                        .values_list("ex", flat=True).first())
            out = []
            for i, ex, role, raw in reversed(got):
                if (before is not None and ex >= before) or (since and ex < since):
                    continue
                if upto is not None and (ex > edge if edge is not None else i > upto):
                    continue
                out.append({"role": role, "content": raw})
            return out

        from . import demo

        with self._lock:
            # Inside an `objects.holding` (the strip's panel, which sizes the same chats four ways) each
            # stretch of a chat is read once, and a whole chat from what is kept of it; a turn holds nothing
            # and reads it every time.
            whole = objects.holding_now() and _limited_none(limit) and not demo.on_stage()
            rows = [] if mute else objects.held(("window", session_id, limit, before, since, upto),
                                                kept if whole else read)
            fork = forks._fork_row(session_id)
        msgs = [{"role": r["role"], "content": json.loads(r["content"])} for r in reversed(rows)]
        room = _room(limit, len(rows))
        if fork and limit_of is not None:
            room = _least(room, limit_of(fork["parent_id"]))
        if off is None:
            off = frozenset()
            if fork and fork["at"] is not None and depth == 0 and not carry:
                # The parent chats, in the strip's panel: each on unless the person turned it off for
                # this chat (`reading.parents_off`).
                from . import reading

                off = reading.parents_off(session_id)
        if fork and fork["at"] is not None and room != 0 and depth < forks.DEEP:
            parent = fork["parent_id"]
            msgs = drop_carried_stops(self._window(parent, room, upto=int(fork["at"]),
                                                   depth=depth + 1, limit_of=limit_of,
                                                   off=off, mute=parent in off)) + msgs
        return msgs
