"""A chat's Claude Code process ready before its message, and its held work landed again with no message.

The process of a chat the person opened (`warm`) and of the chat they make next, whose id is kept for it (`spare_id`,
`take_spare`, `warm_spare`); its tools, listed and never run (`WarmBridge`), and which bridge a chat's job reaches
(`bridge_for_job`, `listing_bridge`); and a session started to land what its checkout still holds (`land_again`).
"""
from __future__ import annotations

import asyncio
import contextvars
import logging
import time

from .claude_code_chats_bridge import _BRIDGES, Bridge
from .claude_code_chats_options import TURN_SECONDS, _process_options, applied, options_for
from .claude_code_chats_records import _record, chat_of, job_of
from .claude_code_chats_switch import _CONNECTION, _LOCK
from .claude_code_chats_words import _system_now

log = logging.getLogger("rouh.claude_code_chats")


def bridge_for_job(job_id: str) -> "Bridge | None":
    """The running turn a chat's job id reaches, or None when its chat is answering nothing now. A process
    started ahead of its first message (`warm`) reaches the chat's tools to list them, as that message's
    turn would have them listed, and runs none (`WarmBridge`)."""
    chat = chat_of(job_id)
    if not chat:
        return None
    running = _BRIDGES.get(chat)
    if running is not None:
        return running
    held = _WARM.get(chat)
    if held is not None and time.monotonic() - held[0] < WARM_BRIDGE_SECONDS:
        return held[1]
    return None


async def listing_bridge(job_id: str) -> "WarmBridge | None":
    """The chat's tools for its process to list when no turn is running and no start ahead of a message is on
    record here: a Rouh that has just started again has neither, while the chat's Claude Code process, started
    by the Rouh before it, asks its list now (17 December 2026: a deploy at 22:05 stopped Rouh while chat
    "Scroll clipping bug" had its process started; `rouh/worker_mcp.py` asks again once Rouh answers). Listed
    in the chat's own context, as `warm` would list them, and runs none. None when the job is no chat on Claude
    Code of an administrator with the switch on."""
    from . import memory as memory_mod, replymode, rules as rules_mod
    from .tenancy import speaking

    chat = chat_of(job_id)
    if not chat:
        return None
    found = await asyncio.to_thread(scope, job_id)
    if found is None:
        return None
    from . import runtime

    brain = getattr(runtime, "brain", None)
    if brain is None:
        return None
    who = found[1]

    def made() -> "WarmBridge":
        with speaking(who):
            memory_mod.ANSWERING.set(chat)
            replymode.NOW.set(replymode.of(replymode.heard_as("typed", note=False), spoken_reply=False,
                                           answer_now=False))
            rules_mod.TURN_WORDS.set("")
            return WarmBridge(brain, chat, _noop, None)

    # In a context of its own, so nothing set for the listing reaches the gateway's caller.
    return contextvars.copy_context().run(made)


# ---------------------------------------------------------------------------------------------
# Ready before the message
# ---------------------------------------------------------------------------------------------
#
# Petar, 13 December 2026, task 232, after timing the chats: "we have to start/resume Claude code sessions on chat
# open, not on first message ... having a Claude code session always ready and live for whoever makes a new
# message ... As for resuming - you open a chat to read and it resumes the terminal to be ready to answer."
#
# - **On open**: a chat the person opens and stays in for `WARM_AFTER` seconds (`runtime.switch_chat`, and a tab
#   connecting) has its process started, its session resumed, so it is ready before they type. Scrolling through
#   chats wakes none of them.
# - **The spare**: the id the person's next new chat will take is kept (`spare_id`), and that chat's process is
#   started under it while they are on Rouh. Whatever makes their next new chat - the side chat box, a fork,
#   New chat's draft - makes it with that id (`conversations.fresh_id`, `take_spare`), so the process is ready
#   when they send; once it has answered, the next one is started. It is that chat's own process from the first
#   moment (its job, its prompt, its tools), never one shared and handed over, so nothing of one chat can reach
#   another. A new chat whose options or rules differ from a plain new chat's has its process started again
#   at its message, as always.
# - **The same start as the message**: `_system_now` and `_process_options` build what both send, and the one
#   program starts a process only once for the same signature (`Pool.warm`); a message whose prompt or options
#   differ (its words named a person a rule is about, Chat Options changed) has its process started again,
#   exactly as before this.
# - **Its tools** are listed by the process as it starts, once: `WarmBridge` lists the chat's own, built in the
#   chat's context as its first turn would build them, and runs none until a turn is there.
# - **Bounded**: at most `one/claude_live.py` `MOST_WARMING` starting at once, one never asked anything ended
#   after the same idle time as any other, a spare never ends a chat that has answered, and the same chat is
#   not asked again within `WARM_AGAIN` seconds.
# - **Seen in the timing record**: a turn that found its process ready says so (`turntrace.Trace.process`).

#: How long a chat must stay open before its process is started, in seconds.
WARM_AFTER = 1.5
#: The same chat is not warmed again within this, in seconds (the program answers "already" anyway).
WARM_AGAIN = 10.0
#: How long a warm process's tool listing is answered for the chat, in seconds: past the program's idle time.
WARM_BRIDGE_SECONDS = 25 * 60
#: chat id -> (when, its listing bridge); and (user, chat) -> when it was last warmed.
_WARM: dict[str, tuple[float, "WarmBridge"]] = {}
_WARMED: dict[tuple[str, str], float] = {}


class WarmBridge(Bridge):
    """A chat's tools for its process started ahead of a message: listed as its first turn would list them
    (in the chat's own context, `Bridge.tools`), and none of them run, since nothing is being answered."""

    async def tools(self) -> list[dict]:
        listed = await super().tools()
        log.info("chat %s: its Claude Code process, started ahead of its message, listed the chat's %d tools",
                 self.chat, len(listed))
        return listed

    async def call(self, name: str, args) -> dict:
        return {"ok": False, "text": "No message of this chat is being answered now, so nothing is run."}


async def _noop(_message) -> None:
    return None


def _prune_warm() -> None:
    now = time.monotonic()
    for chat, (at, _) in list(_WARM.items()):
        if now - at > WARM_BRIDGE_SECONDS:
            _WARM.pop(chat, None)
    for key, at in list(_WARMED.items()):
        if now - at > WARM_AGAIN:
            _WARMED.pop(key, None)


async def _process_for(brain, chat: str, who) -> dict:
    """What the chat's process is started with when no message of the person's starts it: opened (`warm`), or its
    work landed again (`land_again`). The same as its next message would send. Called as the chat, by its speaker."""
    from . import freechat
    from .brain import _reads

    record = await asyncio.to_thread(_record, who, chat)
    opts = await asyncio.to_thread(options_for, chat, str(who.user_id), brain.cfg, "", record)
    if opts["where"] == "workspace" and not await asyncio.to_thread(freechat.may_use_workspace, str(who.user_id)):
        opts["where"] = "own"
    connection = await asyncio.to_thread(freechat.connection_for, str(who.user_id))
    reads = await asyncio.to_thread(_reads, chat)
    system, _ = await _system_now(brain, connection, opts)
    return {"connection": connection, "session": str(record.get("session") or ""),
            "job": job_of(chat) if connection == "rouh" else "",
            "options": _process_options(opts, reads, applied(reads, opts)), "system": system}


async def land_again(brain, chat: str, who) -> dict:
    """What this chat's checkout holds landed now, with no message of the person's (`rouh/chat_landings.py`): its
    own session is started to merge it when it collides (`one/claude_live.py` `Pool.land_held`)."""
    from . import memory as memory_mod, replymode, rules as rules_mod
    from .one_client import OneClient
    from .tenancy import speaking

    with speaking(who):
        memory_mod.ANSWERING.set(chat)
        replymode.NOW.set(replymode.of(replymode.heard_as("typed", note=False), spoken_reply=False, answer_now=False))
        rules_mod.TURN_WORDS.set("")
        asking = await _process_for(brain, chat, who)
        if not asking["job"] or asking["options"].get("where") != "workspace":
            return {"skipped": "it does not work in the workspace"}
        from . import claude_code_paid

        meter = claude_code_paid.Meter(who, asking["options"].get("model") or "", chat)
        if claude_code_paid.pays(asking.pop("connection")) and await claude_code_paid.refusal(who):
            return {"skipped": "the spending limit is reached"}

        async def on_event(m: dict) -> None:
            if m.get("k") == "cost":
                await meter.heard(m)

        got: dict = {}
        _WARM[chat] = (time.monotonic(), WarmBridge(brain, chat, _noop, None))
        try:
            got = await OneClient(timeout=TURN_SECONDS + 120).stream(
                "claude_live", on_event, do="land", chat=chat, user=str(who.user_id), timeout=TURN_SECONDS, **asking)
        finally:
            # A merge its session made is paid like an answer; a landing that asked nothing costs nothing.
            await asyncio.shield(meter.write(got=got, effort=asking["options"].get("effort") or ""))
        return got


async def warm(brain, chat: str, who, why: str = "open") -> dict:
    """Start this chat's Claude Code process now, before its message: `why` "open" (the person opened it) or
    "spare" (the person's next new chat, `spare_id`). Answers what the one program did, or ``skipped`` with the reason.
    Never raises: a chat that cannot be warmed is answered at its message as it always was."""
    from . import freechat, memory as memory_mod, replymode, rules as rules_mod
    from .one_client import OneClient
    from .tenancy import speaking

    if who is None or not chat:
        return {"skipped": "nobody"}
    key = (str(who.user_id), chat)
    _prune_warm()
    if key in _WARMED:
        return {"skipped": "warmed just now"}
    if chat in freechat._ANSWERING or chat in _BRIDGES:
        return {"skipped": "answering"}
    with speaking(who):
        memory_mod.ANSWERING.set(chat)
        # What a typed message's turn is told (`Brain.run_turn`): its prompt is built the same way.
        replymode.NOW.set(replymode.of(replymode.heard_as("typed", note=False), spoken_reply=False, answer_now=False))
        rules_mod.TURN_WORDS.set("")
        try:
            if not await asyncio.to_thread(applies, chat):
                return {"skipped": "not on Claude Code"}
            if _CONNECTION[1] is False:
                return {"skipped": "not signed in"}
            _WARMED[key] = time.monotonic()
            asking = await _process_for(brain, chat, who)
            # Its tools, listed the moment its MCP server starts, as the chat's (`bridge_for_job`).
            _WARM[chat] = (time.monotonic(), WarmBridge(brain, chat, _noop, None))
            got = await OneClient(timeout=120).ask(
                "claude_live", do="warm", chat=chat, user=str(who.user_id), why=why, **asking)
        except Exception as exc:  # noqa: BLE001 - its message starts it, as it always did
            log.info("chat %s could not be started ahead of its message (%s): %s", chat, why, exc)
            return {"skipped": f"{type(exc).__name__}: {exc}"[:200]}
    if got.get("skipped"):
        log.info("chat %s not started ahead of its message (%s): %s", chat, why, got["skipped"])
    return got


#: user id -> the id that person's next new chat takes (`take_spare`), whose process is started ahead (`warm_spare`).
_SPARE: dict[str, str] = {}


def spare_id(who) -> str:
    """The id this person's next new chat will take, kept from now on (`take_spare`)."""
    import uuid

    key = str(who.user_id)
    with _LOCK:
        if key not in _SPARE:
            _SPARE[key] = "chat-" + uuid.uuid4().hex[:12]
        return _SPARE[key]


def take_spare() -> str:
    """The kept id for the speaker's new chat, taken: whatever makes their next new chat (New chat's draft, a
    fork, a side chat) makes it with this id, so the process started for it is that chat's from its first
    moment (`conversations.fresh_id`). "" when none is kept for them. Sync."""
    from .tenancy import speaker

    who = speaker()
    if who is None:
        return ""
    with _LOCK:
        return _SPARE.pop(str(who.user_id), "")


async def warm_spare(brain, who) -> dict:
    """The spare: the chat this person makes next, its id kept (`spare_id`) and its process started now (`warm`)."""
    if who is None:
        return {"skipped": "nobody"}
    return await warm(brain, spare_id(who), who, "spare")


# Imported last: `claude_code_chats` imports this module at its own bottom, so either loads first.
from .claude_code_chats import applies, scope  # noqa: E402
