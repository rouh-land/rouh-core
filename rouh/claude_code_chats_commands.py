"""Rouh's own slash commands in a chat answered by Claude Code, answered (`command`; the list is
`claude_code_chats_done.COMMANDS`).

``/model`` and ``/effort`` keep a pick (`_set_pick`), ``/usage`` and ``/status`` say the session (`_usage_words`,
`_status_words`), and ``/btw`` asks a side question on a fork of it (`_btw`).
"""
from __future__ import annotations

import asyncio
import contextlib
import time

from . import plain_failure, plan_lines
from .claude_code_chats_done import COMMANDS, _done, line_of
from .claude_code_chats_options import _zone_name, options_for
from .claude_code_chats_records import RECORD, _after_command, _last_id, _put, _record
from .claude_code_chats_words import _k, _without_prefix


async def command(brain, session_id: str, question, cmd: tuple[str, str], emit, stop, on_sentence=None) -> str:
    """One of Rouh's own commands (`COMMANDS`), answered in the chat. Its question and answer are written as any
    exchange is, and the session never sees them: the record moves past them when it had seen everything before
    them. ``/compact`` and ``/btw`` ask Claude Code; the rest are answered here."""
    from . import freechat
    from .config import model_name
    from .one_client import OneClient, OneRefused, OneUnavailable
    from .tenancy import speaker

    word, rest = cmd
    who = speaker()
    record = await asyncio.to_thread(_record, who, session_id)
    if word == "/compact":
        if not record.get("session"):
            return await brain._fixed(session_id, question, ("There is no Claude Code session in this chat yet, so "
                                                             "there is nothing to shorten.",) * 2, emit, on_sentence)
        return await turn(brain, session_id, question, [{"type": "text", "text": "/compact"}], emit, stop,
                          on_sentence, bare=True)
    caught_up = int(record.get("upto") or 0) >= int(await asyncio.to_thread(_last_id, session_id) or 0)
    opts = await asyncio.to_thread(options_for, session_id, str(who.user_id), brain.cfg, "", record)
    said = ""
    if word == "/help":
        said = "Commands in this chat:\n\n" + "\n".join(
            f"- **{c}**{(' ' + a) if a else ''}: {w}" for c, a, w in COMMANDS) + (
            "\n\nAny other /word goes to Claude Code as it is, so its own commands, such as /context, work too.")
    elif word == "/new":
        with contextlib.suppress(Exception):
            await OneClient(timeout=30).ask("claude_live", do="close", user=str(who.user_id), chats=[session_id],
                                            why="a fresh session was asked for")
        said = ("Started a fresh Claude Code session for this chat. It begins with your next message and does not "
                "carry the conversation above, which stays here for you to read.")
    elif word in ("/model", "/effort"):
        said = await asyncio.to_thread(_set_pick, who, session_id, record, word, rest, opts)
    elif word == "/usage":
        said = _usage_words(record)
    elif word == "/status":
        live = {}
        with contextlib.suppress(Exception):
            live = await OneClient(timeout=10).ask("claude_live", do="status", user=str(who.user_id), chat=session_id)
        said = await asyncio.to_thread(_status_words, who, session_id, record, opts, live)
    elif word == "/btw":
        if not rest:
            said = "Type your side question after /btw, such as: /btw what was the name of that file?"
        else:
            return await _btw(brain, session_id, question, rest, emit, who, record, opts, caught_up, on_sentence)
    got = await brain._fixed(session_id, question, (said, said), emit, on_sentence)
    await asyncio.to_thread(_after_command, who, session_id, word, caught_up)
    with contextlib.suppress(Exception):
        record = await asyncio.to_thread(_record, who, session_id)
        opts = await asyncio.to_thread(options_for, session_id, str(who.user_id), brain.cfg, "", record)
        await emit({"type": "claude_code", "chat": session_id, **line_of(record, opts)})
    return got


def _set_pick(who, chat: str, record: dict, word: str, rest: str, opts: dict) -> str:
    """``/model`` and ``/effort``: alone, what it is now and what may be picked; with a name, kept with the chat's
    record for its session, which goes on in a new process with it from the next message. Sync."""
    from . import freechat
    from .config import model_name

    from . import claude_code_paid

    want = rest.strip().lower()
    usual = "the model your Models page says" if claude_code_paid.pays(
        freechat.connection_for(str(who.user_id)), record) else "the Smart model"
    if word == "/model":
        models = freechat.models()
        now = opts.get("model") or ""
        if not want:
            return (f"This chat's session runs on **{model_name(now)}**." if now else "") + " Pick another with /model " \
                "and its name: " + ", ".join(m["name"] for m in models) + f". /model default goes back to {usual}."
        if want in ("default", "auto", "reset", "off"):
            record.pop("model_pick", None)
            _put(who.org_id, who.user_id, RECORD + chat, record)
            return f"Back to {usual}, from your next message."
        found = [m for m in models if want == m["id"].lower() or want == m["name"].lower()] or \
            [m for m in models if want in m["id"].lower() or want in m["name"].lower()]
        if not found:
            return f"There is no model called {rest.strip()} that Claude Code runs. It runs: " + \
                ", ".join(m["name"] for m in models) + "."
        record["model_pick"] = found[0]["id"]
        _put(who.org_id, who.user_id, RECORD + chat, record)
        return f"This chat's session runs on **{found[0]['name']}** from your next message, keeping the conversation."
    levels = dict(freechat.EFFORTS)
    if not want:
        return (f"It thinks at **{levels.get(opts.get('effort') or '', opts.get('effort') or 'the model default')}**. "
                "Pick with /effort and one of: " + ", ".join(levels) + ". /effort default goes back to the model's own.")
    if want in ("default", "auto", "reset", "off"):
        record.pop("effort_pick", None)
        _put(who.org_id, who.user_id, RECORD + chat, record)
        return "Back to the model's own level, from your next message."
    if want not in levels:
        return f"The levels are " + ", ".join(levels) + "."
    record["effort_pick"] = want
    _put(who.org_id, who.user_id, RECORD + chat, record)
    return f"It thinks at **{levels[want]}** from your next message, keeping the conversation."


def _usage_words(record: dict) -> str:
    spent = record.get("spent") or {}
    context = record.get("context") or {}
    if not record.get("session"):
        return "There is no Claude Code session in this chat yet: it starts with your next message."
    usd = float(spent.get("usd") or 0)
    lines = [f"This session has answered {int(record.get('turns') or 0)} message"
             f"{'s' if int(record.get('turns') or 0) != 1 else ''}: {_k(int(spent.get('in') or 0))} tokens in and "
             f"{_k(int(spent.get('out') or 0))} out.",
             f"Claude Code here runs on an API key, paid per use: this session has cost ${usd:.2f}."
             if record.get("billing") == "api" else
             f"On your key, paid per use, the same use would cost about ${usd:.2f}. "
             "That is not a charge: this chat runs on your Claude plan and uses its allowance, "
             "as Anthropic allows today."]
    if context.get("used") and context.get("window"):
        share = 100 * int(context["used"]) / int(context["window"])
        lines.append(f"The conversation it holds is {_k(int(context['used']))} of {_k(int(context['window']))} tokens "
                     f"({share:.0f}% full). /compact shortens it; /new starts afresh.")
    return "\n\n".join(lines)


def _status_words(who, chat: str, record: dict, opts: dict, live: dict) -> str:
    from . import freechat
    from .config import model_name

    connection = freechat.connection_for(str(who.user_id))
    levels = dict(freechat.EFFORTS)
    rows = [f"- **Model**: {model_name(opts.get('model') or '') if opts.get('model') else 'the default'}"
            f"{' (set with /model)' if record.get('model_pick') else ''}, thinking "
            f"{levels.get(opts.get('effort') or '', 'at its own level')}{' (set with /effort)' if record.get('effort_pick') else ''}",
            "- **Session**: " + (str(record.get("session"))[:8] + f", {int(record.get('turns') or 0)} answer"
                                 f"{'' if int(record.get('turns') or 0) == 1 else 's'}"
                                 if record.get("session") else "none yet; your next message starts one"),
            "- **Process**: " + (("answering now" if live.get("busy") else "running, waiting for your next message")
                                 + (f" (process {live.get('pid')})" if live.get("pid") else "")
                                 if live.get("alive") else "not running; your next message resumes the session"),
            "- **Runs on**: " + ("Rouh's own Claude Code connection, as one of your jobs, reading your workspace and "
                                 "making its own copy only to change it" if connection == "rouh" and opts.get("where") == "workspace" else
                                 "Rouh's own Claude Code connection" if connection == "rouh" else
                                 "your own Claude plan, in a folder of its own"),
            "- **Tools**: " + ("Rouh's tools, with the same questions before anything is sent or bought, and Claude "
                               "Code's own" if connection == "rouh" else "Claude Code's own file tools only; Rouh's "
                               "tools need Answer with API")]
    context = record.get("context") or {}
    if context.get("used") and context.get("window"):
        rows.append(f"- **Conversation**: {_k(int(context['used']))} of {_k(int(context['window']))} tokens")
    return "\n".join(rows)


async def _btw(brain, session_id: str, question, words: str, emit, who, record: dict, opts: dict, caught_up: bool,
               on_sentence=None) -> str:
    """``/btw``: a side question on a fork of the session (`one/claude_live.py` `Pool.btw`), shown in the chat
    and never seen by the session itself."""
    from . import freechat
    from .one_client import OneClient, OneRefused, OneUnavailable

    connection = await asyncio.to_thread(freechat.connection_for, str(who.user_id))
    said: list[str] = []
    from . import claude_code_paid

    meter = claude_code_paid.Meter(who, str(opts.get("model") or ""), session_id)
    if claude_code_paid.pays(connection, record):
        refused = await claude_code_paid.refusal(who)
        if refused:
            question.write()
            await claude_code_paid.say_refused(emit, refused)
            return ""
    line = f"cc-btw-{int(time.time() * 1000)}"
    await emit({"type": "tool_start", "id": line, "name": "Claude Code", "input": "",
                "what": "A side question", "plain": "Answering a side question", "detail": "on a copy of the session",
                "where": "claude_code"})
    question.write()

    async def on_event(m: dict) -> None:
        if m.get("k") == "text":
            piece = str(m.get("text") or "")
            said.append(piece)
            await emit({"type": "assistant_delta", "text": piece})
        elif m.get("k") == "cost":
            await meter.heard(m)

    got: dict = {}
    try:
        got = await OneClient(timeout=420).stream(
            "claude_live", on_event, do="btw", chat=session_id, user=str(who.user_id), connection=connection,
            message=[{"type": "text", "text": words}], session=str(record.get("session") or ""),
            options={"model": opts.get("model") or "", "effort": opts.get("effort") or "", "tz": _zone_name()},
            timeout=360)
        ok = True
    except (OneUnavailable, OneRefused) as exc:
        ok = False
        note = ("Claude Code could not answer the side question. "
                + plain_failure.words(_without_prefix(str(exc)), who="Claude Code"))
        said.append(note)
        await emit({"type": "assistant_delta", "text": note})
    finally:
        await asyncio.shield(meter.write(got=got, effort=str(opts.get("effort") or "")))
    await emit({"type": "tool_end", "id": line, "name": "Claude Code", "ok": ok,
                "summary": "The session itself does not keep it" if ok else "could not answer", "where": "claude_code"})
    text = "".join(said).strip() or str(got.get("text") or "").strip()
    if text:
        brain.memory.add_message(session_id, "assistant", plan_lines.blocks(text),
                                 root=question.slot.root, version=question.slot.version)
    if on_sentence is not None and text:
        await on_sentence(text)
    await asyncio.to_thread(_after_command, who, session_id, "/btw", caught_up)
    return await _done(brain, session_id, emit, text, got if ok else {}, opts)


# Imported last: `claude_code_chats` imports this module at its own bottom, so either loads first.
from .claude_code_chats_turn import turn  # noqa: E402
