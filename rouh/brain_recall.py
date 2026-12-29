"""What a turn keeps of the person's message and what it looks up for it in Synapse Master.

The seed look-up (`start_seeds`, `seeds_for_turn`, `late_seeds`) and automatic recall (`start_recall`) both start
the moment the turn does; `memory_for_turn` is what of them the first request carries, and `late_memory`
what came back after it. `_said_now` keeps the message itself at once.
"""
from __future__ import annotations

import asyncio
import logging
import time

from . import turntrace
from .brain_blocks import _plain, chat_reads

log = logging.getLogger("rouh.brain")


def _said_now(session_id: str, user_content) -> None:
    """The person's own message, the moment the turn starts: kept in Synapse Master at once
    (`synapse/said.py`), and how its task's record stands, when it decides something, so the turn can be
    checked against it when it ends (`task_decisions.turn_started`). On a thread, never waited for."""
    words = _plain(user_content).strip()
    if not words:
        return

    def run() -> None:
        from . import task_decisions
        from .synapse import chat as synapse_chat, said

        try:
            task_decisions.turn_started(session_id, words)
        except Exception:  # noqa: BLE001 - a check is never worth a turn
            log.exception("how the task record of %s stood could not be read", session_id)
        try:
            if chat_reads(session_id).get("save", True):
                said.keep_soon(synapse_chat.master_for_turn(), session_id, words)
        except Exception:  # noqa: BLE001 - the chat's batch keeps it all the same
            log.exception("the person's message in %s could not be kept now", session_id)

    task = asyncio.ensure_future(asyncio.to_thread(run))
    _SAID_NOW.add(task)
    task.add_done_callback(_SAID_NOW.discard)


#: The look-ups `_said_now` started, held until they end.
_SAID_NOW: set = set()


def start_seeds(session_id: str, user_content):
    """The seed lookup on the person's message (D84), on a thread of its own, as a `messageseeds.Pending`, or
    None when there are no words."""
    text = _plain(user_content).strip()
    if not text:
        return None
    from . import incognito

    # Memory off, or an incognito chat: Synapse is not read for this message at all, so its words go to no
    # search (`rouh/reading.py`).
    if incognito.quiet(session_id) or not chat_reads(session_id)["memory"]:
        return None
    import contextvars
    import functools

    from .synapse import messageseeds

    # Handed to a thread now, not when the loop next gets round to a coroutine: the first message of a new
    # chat keeps the loop busy for about 300 ms (measured in a world), and `asyncio.to_thread` would only
    # start the lookup after that. The context goes with it, so it knows whose turn it is.
    early: dict = {}
    run = functools.partial(contextvars.copy_context().run, messageseeds.for_turn, session_id, text,
                            time.monotonic(), early)
    return messageseeds.Pending(asyncio.get_running_loop().run_in_executor(None, run), early)


async def seeds_for_turn(session_id: str, seeds, began: float) -> str:
    """What the lookup found, if it is back by now or within `message_seed_wait_ms` more; never longer.
    A lookup still running is left to finish on its thread, and its result waits for the turn's next
    request (`late_seeds`); the tasks the message names by number, which it finds first and without a
    vector, go now if it has them (attempt 22)."""
    if seeds is None:
        return ""
    from .synapse import messageseeds

    ready = seeds.done()
    waited = time.monotonic()
    named = None
    try:
        got = await asyncio.wait_for(asyncio.shield(seeds.future), messageseeds.wait_seconds())
    except asyncio.TimeoutError:
        got = "late"
        seeds.future.add_done_callback(lambda done: messageseeds.note_after(session_id, done))
        if seeds.early.get("block"):
            named = seeds.early.get("named")
    waited_ms = int((time.monotonic() - waited) * 1000)
    messageseeds.note(session_id, got, ready=ready, waited_ms=waited_ms,
                      prep_ms=int((waited - began) * 1000), named=named)
    if isinstance(got, dict):
        seeds.sent = "all"
        return got.get("block", "")
    if named:
        seeds.sent = "named"
        return seeds.early["block"]
    return ""


def late_seeds(session_id: str, seeds) -> str:
    """What a lookup that missed the first request found, once it is back: for the turn's next request.
    Only what the first request did not already carry: after the named tasks alone, only the matches."""
    from .synapse import messageseeds

    if seeds.sent == "all":
        return ""
    try:
        got = seeds.result()
    except Exception:  # noqa: BLE001 - `for_turn` never raises; this is only belt and braces
        return ""
    block = (got.get("match_block") if seeds.sent == "named" else got.get("block")) \
        if isinstance(got, dict) else ""
    seeds.sent = "all"
    if not block:
        return ""
    messageseeds.note_late(session_id, got)
    return "(Rouh's software, not the person:) " + block


def _seed_ids(seeds) -> list[str]:
    """The items a seed look-up that is back found, which recall's block need not say again."""
    if seeds is None or not seeds.done():
        return []
    try:
        back = seeds.result()
    except Exception:  # noqa: BLE001
        return []
    if not isinstance(back, dict):
        return []
    return [x["id"] for x in (back.get("named") or []) + (back.get("strong") or [])]


def start_recall(session_id: str, user_content, emit, *, note: bool = False, seeds=None, root=None,
                 keep=None):
    """Automatic recall on the person's own words, started the moment the turn is, as a
    `recalling.MessageMemory` (which also follows the message's seed look-up, `seeds`), or None.

    Whose words count (`rouh/synapse/autorecall.py`, Petar, 6 and 10 October 2026): a message the person wrote
    or said themselves (`signups.PERSON_TURN`, their own Telegram included); and, in a turn a note started,
    only a Clockwork reminder or scheduled work of theirs coming due (`autorecall.WORDS`) or an email from
    one of their own addresses that Gmail authenticated (`mail_turn.MailTurn.recall_words`), on those words
    and not the note's. Never a job's report, the heartbeat or anybody else's email, and never in Synapse's
    own chats. Its look-ups are twigs on the turn's line on the orb (`orb_only`) and bars on the message's
    timeline in the chat (`recall` on the socket); `keep` keeps that timeline with the message."""
    from . import incognito, mail_turn, recalling, signups
    from .synapse import autorecall

    # Memory off for this chat, or an incognito chat, whose words automatic recall would write into its trace
    # (`rouh/reading.py`, `rouh/incognito.py`).
    if incognito.quiet(session_id) or not chat_reads(session_id)["memory"]:
        return None
    words, source = "", "message"
    if not note:
        if signups.PERSON_TURN.get():
            words = _plain(user_content).strip()
    else:
        words, source = autorecall.WORDS.get().strip(), "clockwork"
        mail = mail_turn.CURRENT.get()
        if not words and mail is not None and mail.from_owner:
            words, source = (mail.recall_words or "").strip(), "email"
    if not words:
        return None
    memory = recalling.MessageMemory(session_id, words, emit, asyncio.get_running_loop(), seeds=seeds,
                                     root=root, source=source, keep=keep)
    memory.start(words)
    return memory


async def memory_for_turn(session_id: str, seeds, recall, began: float) -> tuple[str, str]:
    """What the turn's first request carries from Synapse Master: the seeds' block and recall's.

    Petar, by voice, 10 October 2026: "I definitely don't want answers to be limited to 2.5 seconds. At the
    very least, we can do better than that." Until then recall was cut off 2.5 s into the turn and whatever
    was not back was thrown away.

    The seeds are waited for as they always were (`seeds_for_turn`); recall up to `recall_wait_ms` from the
    moment the message came (`recalling.MessageMemory.first`). Seeds that came back while recall was being
    waited for go in too, and what recall says is not what the seeds already said.

    How long the turn waited here is a bar of its own on its timeline, and from here to the first
    request another (`turntrace.Trace.waited`, `ready`), so no time before the answer is unexplained."""
    trace = turntrace.current()
    since = time.time()
    try:
        return await _memory_for_turn(session_id, seeds, recall, began)
    finally:
        if trace is not None:
            trace.waited("Waiting for memory", since)
            trace.ready()


async def _memory_for_turn(session_id: str, seeds, recall, began: float) -> tuple[str, str]:
    found = await seeds_for_turn(session_id, seeds, began)
    if recall is None:
        return found, ""
    await recall.wait_first()
    if seeds is not None and seeds.sent != "all" and seeds.done():
        try:
            got = seeds.result()
        except Exception:  # noqa: BLE001
            got = None
        rest = (got.get("match_block") if seeds.sent == "named" else got.get("block")) \
            if isinstance(got, dict) else ""
        seeds.sent = "all"
        if rest:
            found = "\n\n".join(b for b in (found, rest) if b)
            log.info("seeds for %s: back while recall was waited for, so in the first request after all",
                     session_id)
    if seeds is not None and seeds.sent == "all":
        recall.seeds_given("in_time")
    return found, await recall.first(_seed_ids(seeds))


async def late_memory(session_id: str, seeds, recall) -> str:
    """What came back after the turn's first request, for the request after a round of tools: the seeds that
    missed it, and whatever recall's look-ups found since (`recalling.MessageMemory.late`). "" for nothing."""
    parts = []
    if seeds is not None and seeds.done() and seeds.sent != "all":
        block = late_seeds(session_id, seeds)
        if block:
            parts.append(block)
            if recall is not None:
                recall.seeds_given("late")
    if recall is not None:
        try:
            more = await asyncio.to_thread(recall.late)
        except Exception:  # noqa: BLE001 - more memory is never worth a turn
            log.exception("automatic recall's late block could not be made")
            more = ""
        if more:
            parts.append(more)
    return "\n\n".join(parts)


def _recall_on() -> bool:
    """Whether automatic recall is on, so the built-in rule about its block is told."""
    try:
        from .synapse import autorecall
        from .synapse import chat as synapse_chat

        ds = synapse_chat.master_for_turn()
        return bool(ds and autorecall.on(ds["org_id"]))
    except Exception:  # noqa: BLE001 - a paragraph is never worth a turn
        log.exception("whether recall is on could not be decided")
        return False
