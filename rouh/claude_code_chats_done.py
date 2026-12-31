"""How an answer of a chat's Claude Code session ends, and the chat's line under the message box that it updates.

The answer's tokens and cost written down and the page told (`_done`), fixed words said as an answer (`_say`), what the
line is drawn from (`line_of`), and the commands that line offers, told apart from words, from paths and from Claude
Code's own (`COMMANDS`, `command_of`, `bare_of`). Answering one is `claude_code_chats_commands.command`.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

log = logging.getLogger("rouh.claude_code_chats")


async def _say(brain, session_id, question, emit, note: str) -> str:
    if not question.written:
        question.write()
    brain.memory.add_message(session_id, "assistant", [{"type": "text", "text": note}],
                             root=question.slot.root, version=question.slot.version)
    await emit({"type": "assistant_delta", "text": note})
    return await _done(brain, session_id, emit, note, {}, {"model": ""})


async def _done(brain, session_id: str, emit, text: str, got: dict, opts: dict, record: dict | None = None) -> str:
    """A turn's end, as the API's: its tokens written down as any turn's (`memory.note_spend`), at no cost on a
    subscription, which bills nothing per use, and at the list price on an API key, which pays it (``billing``,
    from what Claude Code said it answers with; only then is the cost in the answer's line, `turntrace`); ``assistant_done``; and the chat's line under the
    message box told how full the session is now and what it has cost (``claude_code``)."""
    from . import costs

    tokens = got.get("usage") or {}
    model = str(got.get("model") or opts.get("model") or "")
    fresh = int(tokens.get("fresh_input") if tokens.get("fresh_input") is not None else tokens.get("input_tokens") or 0)
    one = {"input": fresh, "output": int(tokens.get("output_tokens") or 0),
           "cache_read": int(tokens.get("cache_read") or 0), "cache_write": int(tokens.get("cache_write") or 0)}
    usage = {**one, "cache_write_1h": 0, "calls": [dict(one)] if got else [], "model": model,
             "plan": "claude_code", "list_usd": float(got.get("list_usd") or 0)}
    spent = costs.summarise(usage, model)
    billing = str(got.get("billing") or "")
    paid = billing == "api"
    if paid:
        # Claude Code on an API key: the list price is what is really paid, so it is the turn's cost.
        usage.pop("plan", None)
        for call in spent.get("calls") or []:
            call["cost"] = usage["list_usd"]
        spent.update(cost=usage["list_usd"], priced=True, money=costs.money(usage["list_usd"]),
                     list_usd=usage["list_usd"])
    else:
        for call in spent.get("calls") or []:
            call["cost"] = 0.0
        spent.update(cost=0.0, priced=True, money=costs.money(0.0), plan="claude_code",
                     list_usd=usage["list_usd"])
    from . import turntrace

    trace = turntrace.current()
    if trace is not None and got:
        trace.billing = billing or trace.billing or ""
        if paid:
            # Its answer, as one step of the turn with its tokens and what it cost: in the answer's line,
            # "51 s · $0.0030 total" (never on the session line over the box).
            lane = trace.start("model", "Claude Code", model=model,
                               at=time.time() - float(got.get("ms") or 0) / 1000)
            trace.end(lane, tokens_in=one["input"] + one["cache_read"] + one["cache_write"],
                      tokens_out=one["output"], cache_read=one["cache_read"], cache_write=one["cache_write"],
                      cost=usage["list_usd"])
    if got and (one["input"] or one["output"] or one["cache_read"]):
        with contextlib.suppress(Exception):
            await asyncio.to_thread(brain.memory.note_spend, session_id, spent)
    if got:
        log.info("a chat's turn on Claude Code: %s, %s ms, process %s (%s), %s tool calls, $%.4f at list prices",
                 model, got.get("ms"), got.get("pid"), "live" if got.get("live") else
                 "resumed" if got.get("resumed") else "new", got.get("tools"), usage["list_usd"])
    await emit({"type": "assistant_done", "text": text, "usage": usage, "spent": spent})
    if record is not None:
        with contextlib.suppress(Exception):
            await emit({"type": "claude_code", "chat": session_id, **line_of(record, opts)})
    return text


# ---------------------------------------------------------------------------------------------
# The chat's line under the message box, and its slash commands
# ---------------------------------------------------------------------------------------------

#: Rouh's own commands in a chat answered by Claude Code, in the order the message box offers them, each with
#: what it does in the person's words (Petar, 4 December 2026, task 216: Hermes and OpenClaw both have them).
COMMANDS = (
    ("/new", "", "Start a fresh Claude Code session. The chat stays; the session forgets it"),
    ("/compact", "", "Shorten the conversation Claude Code holds, keeping a summary"),
    ("/model", "name", "Pick the model for this chat's session: opus, sonnet or haiku"),
    ("/effort", "level", "How hard it thinks: low, medium, high, xhigh or max"),
    ("/btw", "question", "A side question; the session does not keep it"),
    ("/usage", "", "What this session has used, and how full it is"),
    ("/status", "", "The session: model, process, folder and tools"),
    ("/help", "", "These commands"),
)
NAMES = tuple(c for c, _, _ in COMMANDS)


def command_of(user_content) -> tuple[str, str] | None:
    """(command, what follows it) when the message is one of Rouh's own commands (`COMMANDS`), alone and typed
    first; None for anything else, a command of Claude Code's own included (`bare_of`)."""
    text = _plain_words(user_content)
    if not text.startswith("/") or "\n" in text.strip():
        return None
    word, _, rest = text.strip().partition(" ")
    word = word.lower()
    return (word, rest.strip()) if word in NAMES else None


def bare_of(user_content) -> bool:
    """Whether the message is one ``/word`` that is not Rouh's: sent to Claude Code as it is, so its own commands
    (``/context``, ``/cost``) work as in a terminal. A path such as ``/home/x`` is a path."""
    text = _plain_words(user_content).strip()
    import re

    return bool(re.fullmatch(r"/[a-z][a-z0-9-]{1,30}( [^\n]{0,200})?", text)) and command_of(user_content) is None


def _plain_words(user_content) -> str:
    if isinstance(user_content, str):
        return user_content.strip()
    parts = [str(b.get("text") or "") for b in user_content or [] if isinstance(b, dict) and b.get("type") == "text"]
    others = [b for b in user_content or [] if isinstance(b, dict) and b.get("type") != "text"]
    return "" if others else " ".join(parts).strip()


def _model_label(model: str) -> str:
    from .config import model_name

    return model_name(model) if model else "the default model"


def line_of(record: dict, opts: dict | None = None) -> dict:
    """What the line under the message box says of a chat's session: its model and level, how full its
    conversation is, and what it has cost at list prices so far (the plan pays)."""
    from .config import model_name

    context = record.get("context") or {}
    spent = record.get("spent") or {}
    model = str((opts or {}).get("model") or record.get("model") or "")
    effort = str((opts or {}).get("effort") or record.get("effort_pick") or "")
    return {"on": True, "model": model, "model_name": model_name(model) if model else "",
            "effort": effort, "session": str(record.get("session") or "")[:8],
            "used": int(context.get("used") or 0), "window": int(context.get("window") or 0),
            "usd": round(float(spent.get("usd") or 0), 4), "answers": int(record.get("turns") or 0),
            "commands": [{"name": c, "arg": a, "says": w} for c, a, w in COMMANDS]}
