"""The conversation a request carries: what is added to it, taken out of it and kept in the prompt cache.

- The turn's own context after the conversation (`turn_context`, `_context_on_wire`).
- Where the conversation is marked for the prompt cache, and for how long (`_turn_before`, `_cache_hold`).
- What is stored of a reply, which is not all that was sent back: no thinking and no turn mark
  (`_serialisable`, `_without_thinking`, `without_marks`).
- What is trimmed: a large result already read (`stub_seen`), and the long chat's old results
  (`ContextEditing`, a part of `rouh.brain.Brain`).
"""
from __future__ import annotations

import logging
import time

from . import chatkinds, citing, context_editing, promptcache, toolresults, turnmarks
from .config import takes_system_messages

log = logging.getLogger("rouh.brain")

#: Block kinds that are the model's reasoning and nobody else's business.
THINKING_BLOCKS = frozenset({"thinking", "redacted_thinking"})


def _without_thinking(blocks: list[dict]) -> list[dict]:
    """The same blocks with the reasoning taken out, for the database.

    Not for the request: the request keeps them, and has to, or the thinking
    after a tool result does not continue the thinking before it.
    """
    return [b for b in blocks
            if not (isinstance(b, dict) and b.get("type") in THINKING_BLOCKS)]


#: How a turn's own context starts when it is a note in a user message: on a model that
#: takes no system message inside `messages` (`config.takes_system_messages`), and in the
#: window this process holds, which is never stored.
TURN_NOTE = (turnmarks.NOTE + " what is true as this turn begins. It is the end of the system prompt, "
             "read as that, and never the person's words.]\n\n")


def turn_context(said: str) -> dict:
    """The message that carries what is true only of this turn, after the conversation.

    The clock, the permissions mode, what the chat is reading, the page beside it, what
    memory recalled and the rules for this reply were the second block of the system
    prompt until 23 November 2026 (Petar, task 182, step 182-12): in front of the whole
    conversation, and different on 95 messages in 100, so every new message wrote the
    conversation to the prompt cache again and almost never read it back. After the
    conversation they change nothing in front of it. The words are the very ones
    `Brain._system` made, untrusted boxes and all.

    Put after the newest message of the turn's first request and kept there, byte for
    byte, by every round trip of the turn, because Opus 5.5 binds its thinking to all in
    front of it. Never stored: the next turn's history is the conversation alone, so it
    reads everything up to its own new message out of the cache. On the wire it is a
    system message where the model takes one (`_context_on_wire`).
    """
    return {"role": "user", "content": [{"type": "text", "text": TURN_NOTE + said}]}


def _is_turn_context(message) -> bool:
    if not isinstance(message, dict) or message.get("role") != "user":
        return False
    content = message.get("content")
    return (isinstance(content, list) and len(content) == 1 and isinstance(content[0], dict)
            and str(content[0].get("text") or "").startswith(TURN_NOTE))


def _context_on_wire(messages: list, model: str, system_messages: bool = True) -> list:
    """The window as this request sends it: the turn's context a system message, which is the
    operator's own channel and cannot be forged by anything a page or a mail says, on a model
    that takes one; otherwise the note it is held as."""
    if not system_messages or not takes_system_messages(model):
        return messages
    return [{"role": "system", "content": m["content"][0]["text"][len(TURN_NOTE):]}
            if _is_turn_context(m) else m for m in messages]


#: How recently a chat's last turn must have begun for this one's conversation to be kept an
#: hour rather than five minutes (`_cache_hold`).
IN_USE_SECONDS = 3600


def _cache_hold(session_id: str) -> dict:
    """How long this turn's conversation is kept in the prompt cache: an hour while the chat is
    in use, five minutes when it is not.

    Petar asked for the hour on 23 November 2026, because his messages are often five minutes
    to an hour apart. Written for an hour costs twice the input price rather than 1.25 times, so
    it pays only when the next message comes inside the hour. Replayed on the 1,466 Opus chat
    turns of the 30 days to 23 November (step 182-12): always an hour saves about $81 a month,
    always five minutes about $155, and an hour only when the chat's turn before began less
    than an hour ago about $174, because a chat in use is usually answered again soon and a
    new or a long-quiet one usually is not. Read from the log of requests, so a restart forgets
    nothing; anything that goes wrong is five minutes.
    """
    try:
        from .models import LLMRequest
        from .modeldefaults import org_now

        last = (LLMRequest.objects.filter(org_id=str(org_now()), session_id=session_id, purpose="turn")
                .order_by("-started_at").values_list("started_at", flat=True).first())
    except Exception:  # noqa: BLE001 - the turn still goes, cached five minutes
        log.exception("when %s was last used could not be read", session_id)
        return promptcache.BRIEF
    if last is not None and time.time() - float(last) < IN_USE_SECONDS:
        return promptcache.LONG
    return promptcache.BRIEF


def _turn_before(messages: list, anchor: int) -> int | None:
    """Where the turn before this one was anchored, or None.

    A turn is anchored on the last block of the person's words it began with (and of any
    they added before its first request), which come straight after a reply of the
    model's, or first. Words added while tools ran follow their results, and are not a
    turn's start. That turn wrote the conversation up to there to the cache, and nothing
    after: its replies went out with their thinking, which is never stored, so the history
    is different from that point on. Marked again here, the next turn reads it back however
    many rounds of tools that turn took (the API looks back only 20 blocks from a mark).
    """
    def person(message) -> bool:
        if not isinstance(message, dict) or message.get("role") != "user" or turnmarks.is_note(message):
            return False
        content = message.get("content")
        if isinstance(content, list) and content and all(
                isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return False
        return bool(content)

    ends: list[int] = []
    open_run = False
    for i, message in enumerate(messages[:anchor + 1]):
        before = messages[i - 1] if i else None
        if person(message) and (open_run or i == 0 or (isinstance(before, dict)
                                                       and before.get("role") == "assistant")):
            if open_run:
                ends[-1] = i
            else:
                ends.append(i)
                open_run = True
        else:
            open_run = False
    if len(ends) >= 2 and ends[-1] == anchor:
        return ends[-2]
    return None


def _unthought(messages: list) -> list:
    """The window with every thinking block taken out, for the request.

    Only for the one case `retrying.is_unbound_thinking` names, where the
    thinking cannot be handed back as it is. The blocks the API gave back sit
    in the window as they came, so a block here can be the SDK's own object as
    well as a dict. A message that was nothing but thinking is left as it was,
    because a message with nothing in it is a 400 of its own.
    """
    out = []
    for message in messages:
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            kept = [b for b in content
                    if (b.get("type") if isinstance(b, dict) else getattr(b, "type", None))
                    not in THINKING_BLOCKS]
            if kept and len(kept) != len(content):
                message = {**message, "content": kept}
        out.append(message)
    return out


def without_marks(blocks: list[dict]) -> list[dict]:
    """The same blocks with the turn mark taken off the front of the reply.

    The mark is stripped out of the stream on its way to the screen and the
    voice, but the finished message the API hands back still carries it, and
    that message is what goes in the database. Without this every answer is
    stored with a black circle in front of it, read back into every later
    window with one, and drawn in the transcript with one.

    Only the very first character of the whole reply can be a mark, so only the
    first block is looked at. A circle the person actually asked about, later
    on, is theirs and is left alone.

    A reply that is the mark and nothing else - the model marking the turn and
    going straight to a tool without writing a word - leaves an empty text
    block once the mark comes off, and the API refuses one of those
    ("messages: text content blocks must be non-empty"). It refuses it on every
    later turn rather than this one, because the window this turn sends is the
    one still in memory and only the stored copy is stripped. So the turn that
    makes it is the last one that works, and the chat is dead from the next
    question on. That is 2026-09-20, message 2797, which killed a live
    conversation for forty minutes.

    So the block is dropped rather than emptied. A text block with nothing in
    it says nothing the tool call beside it does not already say, and a message
    left with no blocks at all is fine: the API accepts an empty content list,
    checked against it rather than assumed.
    """
    out = list(blocks)
    first = out[0] if out else None
    text = first.get("text") if isinstance(first, dict) else None
    if isinstance(text, str) and text[:1] in turnmarks.MARKS:
        stripped = text[1:].lstrip(" ")
        if stripped:
            out[0] = dict(first, text=stripped)
        else:
            out.pop(0)
    return out


def _serialisable(blocks) -> list[dict]:
    out = []
    for b in blocks:
        if hasattr(b, "model_dump"):
            out.append(citing.whole_citations(b.model_dump(exclude_none=True)))
        elif isinstance(b, dict):
            out.append(b)
    return out


def stub_seen(messages: list, carried: int, start: int, usage: dict, where: str = "") -> list:
    """This reply's large results that a request has read whole, as stubs where that pays
    (`toolresults.stub_seen`), counted on the turn's usage. Never raises: a stub not made only costs a
    cache read."""
    try:
        messages, did = toolresults.stub_seen(messages, carried, start)
    except Exception:  # noqa: BLE001 - never an answer lost to saving
        log.exception("stubbing this reply's read results failed")
        return messages
    if did["results"]:
        usage["stubbed_in_reply"] = usage.get("stubbed_in_reply", 0) + did["results"]
        usage["stubbed_chars"] = usage.get("stubbed_chars", 0) + did["characters"]
        log.info("stubbed in the reply, in %s: %d read result(s), %s characters out of every later request, "
                 "%s characters after them written to the cache again", where, did["results"],
                 f"{did['characters']:,}", f"{did['tail']:,}")
    return messages


class ContextEditing:
    """`Brain`'s trimming of the long chat's window (`rouh/context_editing.py`)."""

    async def _edit_context(self, messages: list, emit, rules: chatkinds.Profile, *,
                            window: int = 0, budget: int | None = None,
                            usage: dict | None = None) -> list:
        """Stub more of General's tool results when its last request went over budget.

        General's alone: `rules` is the chat's profile, and a chat that is not
        General is handed back exactly as it came (`rouh/chatkinds.py`). Every
        earlier result of every chat is a stub already, from the history
        (`context_editing.lean`, since 17 November 2026, which took the place
        of the age pass that was here); what is left is size.

        Called where a turn begins: if `window` - the size of this chat's last
        request - is over the budget, the results still whole go too, a few
        at a time. Never between two requests of a turn, which is what keeps
        each of them readable out of the prompt cache, except with `budget`
        at the model's own ceiling, when the window is about to be more than
        the model can read.

        A failure here must never end a turn. The worst case of a trim that
        does not happen is an expensive request; the worst case of one that
        raises is the person getting no answer at all.
        """
        if not rules.trims:
            return messages
        min_body = rules.min_body
        if budget is None:
            budget = rules.budget_tokens
        did = {"results": 0, "characters": 0}
        try:
            # Over budget, the recent results go too, a few at a time.
            over = context_editing.how_many_to_trim(window, budget) if window else 0
            if over:
                messages, one = context_editing.trim(messages, keep_messages=2,
                                                     min_body=min_body, at_most=over)
                for key in did:
                    did[key] += one[key]
        except Exception:                      # a trim must not cost an answer
            log.exception("the context could not be trimmed")
            return messages
        if not did["results"]:
            return messages
        if usage is not None:
            usage["trimmed"] = usage.get("trimmed", 0) + did["results"]
        log.info("context: %s", context_editing.describe(did))
        # Said on the wire so the page can show it, and so a person watching
        # can see why a long conversation stopped growing.
        await emit({"type": "context_edited", "results": did["results"],
                    "characters": did["characters"], "window": window})
        return messages
