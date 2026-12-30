"""Rouh's own chats answered by a live Claude Code session: one person's switch, an experiment.

Petar, 3 December 2026, after Free Chat (`rouh/freechat.py`): "can you build it with a feature flag. I want
to try it ... if I don't like it I switch it and it goes away immediately and I get my old chats. every
message shouldn't start a new process, those messages should be attached to the claude code run already
there. only if the session is off, then it needs time to resume, no?"

What that is here:

- **One switch, each person's own** (`SWITCH`, a row of `user_settings`), in every chat's Chat Options. Since
  3 December 2026 Claude Code is the default chat (Petar: "it is time, make the code run chat the default chat";
  `default_on`), and the switch says the other way, "Answer with API". Claude Code on, every ordinary chat of theirs - General and every
  other, the same page, the same list - is answered by Claude Code instead of the API (`Brain.run_turn`
  hands the turn here, `turn`). Not an incognito chat, a free chat (which is Claude Code already), a guest's
  turn or the stage: those keep their own.
- **Nothing moves, either way.** The chats are the same chats and their messages are written to the same
  conversation as any answer (`memory.add_message`), so switching it off brings the API back on the very
  next message with every chat as it was, the answers Claude Code gave among them, and switching it on again
  carries on. Off also ends this person's live Claude Code processes at once (`set_on`), so nothing of it
  stays running.
- **A live session per chat** (`one/claude_live.py`): the one program keeps each chat's Claude Code
  process running between its messages and writes every message into it; one left alone for twenty minutes,
  or the oldest beyond six, is ended, and the next message resumes it with ``--resume``, which the chat shows
  as a line of its own ("Resuming the Claude Code session") while it happens. Its session id, the process
  that answered last and how far into the chat it has read are kept per chat (`_record`).
- **What it is told** is Rouh's: its system prompt as a normal turn builds it (`Brain._system`: the
  person's rules, what Rouh knows of them), in the process's own system prompt, and before each message
  what changes from one message to the next - the clock, what the message found in memory (the seeds and the
  Background memory a normal turn looks up), and any messages of the chat the session has not seen (all of
  them for a new session, or those answered by the API while the switch was off). It answers on the
  Smart tier's Anthropic model, at the standard's level.
- **Tools** are every tool the same chat has on the API, run inside the chat's own turn (`Bridge`). Petar,
  3 December 2026, after his calendar could not be read in it: "we want to enable everything from the regular
  chat to be available to claude code chats." An administrator's chat is one of their jobs (``cc-<chat>``),
  on Rouh's own Claude Code connection, reading a shared read-only view of the live workspace and given a
  checkout of its own only when it first writes (``rouh-checkout``; removed once landed), and its ``rouh`` MCP
  server asks Rouh's job gateway for its tools; while the chat's turn is running, the gateway hands the list
  and every call to that turn (`bridge_for_job`), so the tools are the chat's own (`Brain.tool_entries`, with
  the person's rules told with them), each call is run by the same registry with the turn's emit, speaker
  and chat (`ToolRegistry.call`), and the same confirmations and guards hold as on the API: a card shown on
  the screen, a picture, the live browser, the home, mail, calendar, Drive and the rest. Only a process
  holding the chat's own run token reaches it (`job_gateway.act`). Anybody else's runs on their own Claude
  subscription in a folder of its own, with file tools only.
- **Chat Options reach the session**, at its start and in the middle of a chat (Petar, 3 December 2026: "every
  Chat Options setting ... actually takes effect"). Every option it is started with (`applied`: the switches,
  what is turned off one by one, the model and its level) is kept with the chat's record, and its stamp goes to
  the one program with Rouh Tools and LLM Tools, which take Claude Code's own tools away too
  (`claude_chat.tools_denied`). A change ends the chat's process and resumes the same session in a new one told
  the new system prompt and tools, so nothing of the conversation is lost, and the chat says what changed
  ("Chat Options changed"). A chat's own model that Claude Code cannot run (not Anthropic's) is said, never
  swapped in silence.
- **What the session is told beyond the API's chat** (Petar, 4 December 2026, from inside such a chat): which
  rules and which tools win where Claude Code's own and Rouh's overlap (`PREFACE`); how each message came and how
  its reply reaches the person, last in its context (`_came_line`); the person's clock, which its process runs in
  (``TZ``, `_zone_name`); and the most used of Rouh's tools loaded from the start (`ALWAYS_LOADED`). Claude
  Code's own tools all stay. Who does the work is not said here: it is one rule for every chat on every engine,
  `where-work-goes` on the Rules page. Until 22 December 2026 a chat on Claude Code was told beside it to do small
  and medium work itself, and one spent twenty minutes editing and testing code while the person waited. Petar:
  "Chat is for communication with human, most work should be passed to a claude code/codex session to be done in
  the background."
- **The session record stays in step with the chat** (Petar, 4 December 2026, task 216: "fix all of those").
  The record says which of the chat's messages the session has seen (``upto``), and it is moved on whatever
  becomes of a turn once its message reached the process (the one program says ``sent``): finished, stopped,
  failed or talked over (`_seen`). Before, only a finished turn moved it, so the next message sent the stopped
  question and half answer again as if new. A session that is new, or started again because the one asked for
  was lost, is given the conversation as a turn on the API reads it (`memory.history`: Chat Options' history
  switches, a fork's parent chats), never only the newest messages. A message edited or answered again starts
  the session again from before that message (``rewind``), so Claude Code never holds the old question and
  answer. Deleting a chat ends its process and forgets its record (`forget_chats`).
- **A fork's session is told its parent chats**, each switched on in the strip's panel, up to where the fork
  came off (Petar, 4 December 2026, of a fork that did not know the AX42 was ordered just above it). A new
  session gets them with the conversation; one that carries on without them (started before this, a parent
  switched on since, or after ``/new``) is told them at its next message, and the record keeps which it was
  told (``parents``, `_parents_due`).
- **Ready before the message** (Petar, 13 December 2026, task 232: "start/resume Claude code sessions on chat
  open, not on first message"): a chat opened and stayed in has its process started, its session resumed, and the
  chat the person makes next (the spare, its id kept for it) has its own started too, so the first message writes into a process
  that is already there (`warm`, `warm_spare`, `one/claude_live.py` `Pool.warm`). The turn's timing record says
  how its process was found (`turntrace.Trace.process`).
- **Talking while it answers** steers it, as Hermes and OpenClaw do: what the person sends while the answer is
  being written goes into the same Claude Code process at once, which folds it into that answer (`_steer_in`,
  `one/claude_live.py` `Pool.steer`), and is written into the conversation where it was taken, as on the API.
- **Slash commands** in the message box (`COMMANDS`): ``/new``, ``/compact``, ``/model``, ``/effort``, ``/btw``,
  ``/usage``, ``/status`` and ``/help`` are Rouh's, answered here (`command`); any other ``/word`` goes to
  Claude Code bare, so its own commands (``/context``, ``/cost``) answer as they do in a terminal.
- **What it costs and how full it is.** Each turn's tokens are written down as any turn's are
  (`memory.note_spend`), at no cost since the plan pays, with what they would cost at list prices; the chat's
  line under the message box says the model and how full the conversation is (no price: /usage says what it would cost on the API)
  (`status_of`, the ``claude_code`` message), and Claude Code shortening its conversation is said in the chat.
- **The model is the Smart tier's, never Cheap, Smart or Auto.** Petar, 7 December 2026: "Unless you are on api
  direct usage, please hide this button, it is pointless to have it in a Claude code run where everything is free
  and you want quality." So the choice beside the message box is hidden while Claude Code answers
  (app/composer_extras.js) and counts for nothing here: a chat's session runs on the Smart tier's Anthropic model
  (`freechat.defaults`), and ``/model`` sets another for the chat's session itself.
- **Claude Code's own steps ask exactly as before**: nothing new asks (Petar, 4 December 2026: "don't add extra
  Allow / Always / Deny buttons"). Rouh's own tools keep their confirmations, as on the API.
- **Not the same yet**: a spoken turn has no turn marks (Claude Code answers every message as finished; what
  is said next while it answers steers it).
"""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import json
import logging
import re
import threading
import time
import uuid

from . import chat_landings, error_details, plain_failure, plan_lines

log = logging.getLogger("rouh.claude_code_chats")

_PREFIX = re.compile(r"^(?:\s*Claude Code could not answer(?: the side question)?\s*:\s*)+", re.I)


def _without_prefix(words: str) -> str:
    """The one program's failure without its "Claude Code could not answer:", which the chat says itself."""
    return _PREFIX.sub("", str(words or "")).strip()


def could_not_answer(words: str) -> str:
    """A Claude Code turn that failed, as the chat says it: what went wrong and what to do, in plain words,
    never Claude Code's raw "API Error: 529 {...}" (task 232, R3). The raw words stay in the log."""
    said = plain_failure.words(_without_prefix(words))
    return "Claude Code could not answer. " + said

#: The person's switch, a row of `user_settings`: true when their chats are answered by Claude Code, false
#: when by the API ("Answer with API" in Chat Options). A new key since Claude Code became the default (Petar,
#: 3 December 2026: "it is time, make the code run chat the default chat"), so a choice made while it was an
#: experiment, off by default, does not hold it back; the old rows (`OLD_SWITCH`) are kept, never read.
SWITCH = "chats_answer_with"
OLD_SWITCH = "chats_on_claude_code"
#: A chat's live session, a row of `user_settings` per chat: ``RECORD + chat id``.
RECORD = "claude_code_session:"
#: What a chat's job id is prefixed with (`job_of`): its own, so it is never taken for a free chat's.
JOB_PREFIX = "cc-"
#: How much of a chat's earlier conversation a session is given when it has not seen it, in characters.
HISTORY_MOST = 60_000
TURN_SECONDS = 1800

_LOCK = threading.Lock()
#: (org, user) -> (when read, on)
_SEEN: dict[tuple[str, str], tuple[float, bool]] = {}
FRESH = 10.0


# ---------------------------------------------------------------------------------------------
# The switch
# ---------------------------------------------------------------------------------------------

#: Rouh's own Claude Code connection (Anatomy, Connections), as the worker last said: [when read, signed in],
#: None until it has ever said. Read before each turn (`know_connection`), at most once a `CONNECTION_FRESH`.
_CONNECTION: list = [0.0, None]
CONNECTION_FRESH = 60.0
#: How long a turn waits for a worker that is away (starting again after an update), in seconds, before it goes on.
CONNECTION_WAIT = 45.0


async def know_connection() -> bool | None:
    """Whether Rouh's own Claude Code is signed in, from the worker (`one/claude_signin.py`, its status), kept
    for `default_on`; None when no worker ever said (none in this installation, or a new one).

    A worker that cannot say now leaves the last answer standing (`plan_state`), and one that is away is waited
    for a little. Until 28 December 2026 either made it None, and the turn was answered by the paid API without a
    word: seven turns in three days, $3.02, on a Rouh whose chats all run on its owner's plan (task 182)."""
    from . import plan_state

    now = time.monotonic()
    if _CONNECTION[1] is None:
        _CONNECTION[1] = plan_state.last("claude_signed_in")
    if _CONNECTION[0] and now - _CONNECTION[0] < CONNECTION_FRESH:
        return _CONNECTION[1]
    from .one_client import OneClient, OneUnavailable

    got: dict = {}
    while True:
        asked = time.monotonic()
        try:
            got = await OneClient(timeout=10).ask("claude_signin", do="status")
        except OneUnavailable:
            # Away, not busy: it said so at once. Waited for only by a Rouh whose chats run there.
            if (_CONNECTION[1] is True and time.monotonic() - asked < 5
                    and time.monotonic() - now + 2 < CONNECTION_WAIT):
                await asyncio.sleep(2)
                continue
        except Exception:  # noqa: BLE001 - not known: what it last said stands
            log.debug("whether Claude Code is signed in could not be asked", exc_info=True)
        break
    if "signed_in" not in got and (not got or plan_state.silent(got)):
        _CONNECTION[0] = time.monotonic()
        return _CONNECTION[1]
    signed_in = bool(got.get("signed_in"))
    plan_state.keep("claude_signed_in", signed_in)
    from . import claude_code_paid

    claude_code_paid.heard_status(got)
    if signed_in != _CONNECTION[1]:
        with _LOCK:
            _SEEN.clear()
    _CONNECTION[:] = [time.monotonic(), signed_in]
    return signed_in


def default_on(user_id: str) -> bool:
    """Whether a person who has not chosen is answered by Claude Code: an administrator is, on Rouh's own
    Claude Code connection (`freechat.connection_for`), while that connection is signed in. Anybody else's
    chats would run on their own Claude subscription, which may not be connected, so they keep the API until
    they turn it on themselves.

    The sign-in is part of it since 8 December 2026: from 3 December every chat of a Rouh whose Claude Code
    was never signed in (a new one set up with an API key, or one updated to this) was answered "Rouh's
    Claude Code connection is not signed in", and the stack test's chats with it."""
    from . import freechat

    return _CONNECTION[1] is True and freechat.may_use_workspace(str(user_id))


def is_on(org_id: str, user_id: str) -> bool:
    """Whether this person's chats are answered by Claude Code: their own choice, else the default
    (`default_on`). Sync: it reads the database."""
    key = (str(org_id or ""), str(user_id or ""))
    if not key[1]:
        return False
    with _LOCK:
        seen = _SEEN.get(key)
    if seen is not None and time.monotonic() - seen[0] < FRESH:
        return seen[1]
    from .models import UserSetting

    value = UserSetting.objects.filter(user_id=key[1], org_id=key[0], name=SWITCH).values_list(
        "value", flat=True).first()
    on = None
    with contextlib.suppress(ValueError, TypeError):
        on = json.loads(value) == "claude_code" if value else None
    if on is None:
        on = default_on(key[1])
    with _LOCK:
        _SEEN[key] = (time.monotonic(), on)
    return on


def _put(org_id: str, user_id: str, name: str, value) -> None:
    from .models import UserSetting

    UserSetting.objects.update_or_create(
        user_id=str(user_id), name=name,
        defaults={"org_id": str(org_id or ""), "value": json.dumps(value), "updated_at": time.time()})


def available() -> bool:
    """Whether this installation lets chats run on Claude Code: Free Chat's own switch (`freechat.enabled`)."""
    from . import freechat

    return freechat.enabled()


def view(who) -> dict:
    """What Chat Options draws: whether the switch is on, and whether it can be."""
    if who is None:
        return {"on": False, "available": False}
    return {"on": is_on(who.org_id, who.user_id) if available() else False, "available": available()}


async def set_on(who, on: bool) -> dict:
    """The person's switch turned. Off ends their live Claude Code processes at once; the next message of
    every chat of theirs is the API's again."""
    if who is None:
        raise ValueError("sign in")
    if on and not available():
        raise ValueError("Claude Code chats are turned off on this Rouh.")
    await asyncio.to_thread(_put, who.org_id, who.user_id, SWITCH, "claude_code" if on else "api")
    with _LOCK:
        _SEEN[(str(who.org_id or ""), str(who.user_id))] = (time.monotonic(), bool(on))
    closed = 0
    if not on:
        from .one_client import OneClient

        with contextlib.suppress(Exception):
            got = await OneClient(timeout=30).ask("claude_live", do="close", user=str(who.user_id))
            closed = int(got.get("closed") or 0)
    log.info("chats on Claude Code turned %s for %s%s", "on" if on else "off", who.user_id,
             f", {closed} live session(s) ended" if closed else "")
    return {**view(who), "closed": closed}


# ---------------------------------------------------------------------------------------------
# Which turns it answers, and each chat's record
# ---------------------------------------------------------------------------------------------

def applies(session_id: str, *, note: bool = False) -> bool:
    """Whether this turn of this chat is answered by Claude Code: the speaker's switch is on, and it is an
    ordinary chat of theirs. Sync.

    Never a turn about somebody else's words, whoever's chat it runs in: the session has a shell, the whole
    workspace and the files' own tools, none of which asks what is shared with whom (`rouh/turn_reach.py`;
    Petar, 29 December 2026). Rouh's own loop answers those, on the tools of its registry."""
    from . import demo, freechat, incognito, senders, turn_reach
    from .tenancy import speaker

    who = speaker()
    if who is None or not session_id or not available():
        return False
    if freechat.is_free(session_id) or session_id in incognito.ids():
        return False
    if turn_reach.somebody_elses() or senders.guest() is not None or demo.on_stage():
        return False
    return is_on(who.org_id, who.user_id)


def _record(who, chat: str) -> dict:
    from .models import UserSetting

    value = UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""),
                                       name=RECORD + chat).values_list("value", flat=True).first()
    with contextlib.suppress(ValueError, TypeError):
        got = json.loads(value) if value else {}
        return got if isinstance(got, dict) else {}
    return {}


def record_of(who, chat: str) -> dict:
    """What Chat Options says of this chat's session: its id, the process that answered last, and how many
    messages it has answered. Sync."""
    if who is None or not chat:
        return {}
    got = _record(who, chat)
    return {k: got[k] for k in ("session", "pid", "turns", "at", "live", "model") if k in got}


def job_of(chat_id: str) -> str:
    return JOB_PREFIX + str(chat_id or "")


def chat_of(job_id: str) -> str:
    job_id = str(job_id or "").strip()
    return job_id[len(JOB_PREFIX):] if job_id.startswith(JOB_PREFIX) and len(job_id) > len(JOB_PREFIX) else ""


def scope(job_id: str):
    """(the chat's record, the identity it works for) when this job id is an administrator's chat on Claude
    Code with the switch still on, else None. Sync."""
    from . import freechat
    from .models import UserSetting
    from .runtime import tenancy

    chat = chat_of(job_id)
    if not chat:
        return None
    row = UserSetting.objects.filter(name=RECORD + chat).values("user_id", "org_id").first()
    if row is None or not freechat.may_use_workspace(str(row["user_id"])):
        return None
    if not is_on(row["org_id"], row["user_id"]):
        return None
    who = tenancy.identity_of(str(row["user_id"]))
    return (row, who) if who is not None else None


def runnable() -> list[str]:
    """The models Claude Code runs: Anthropic's (`freechat.models`)."""
    from . import freechat

    return [m["id"] for m in freechat.models()]


def options_for(chat: str, user_id: str, cfg, picked: str = "", record: dict | None = None) -> dict:
    """What a chat's session runs with: a free chat's defaults for this person (`freechat.defaults`), which is the
    Smart tier's Anthropic model at its standard level. The chat's Cheap, Smart or Auto beside the message box, and
    a tier the Auto router picked for this answer (`picked`), count for nothing here (Petar, 7 December 2026: on
    Claude Code "everything is free and you want quality"; the choice is hidden while Claude Code answers). On an
    API key it is not free, so there the model is the one the Models page says, `picked` in Balanced, and ``auto``
    says it is chosen message by message (`claude_code_paid.model_for`). A model or level set with ``/model`` or
    ``/effort`` (kept in the chat's record) wins. ``wanted`` is the model
    ``/model`` named, said in the chat when Claude Code cannot run it (`_model_note`)."""
    from . import claude_code_paid, freechat, modelstandard

    opts = freechat.defaults(user_id)
    opts["wanted"] = ""
    record = record or {}
    if claude_code_paid.pays(freechat.connection_for(str(user_id)), record):
        with contextlib.suppress(Exception):
            model, auto = claude_code_paid.model_for(chat, cfg, picked, record)
            if model:
                opts.update(model=model, auto=auto and str(record.get("model_pick") or "") not in runnable())
                level = modelstandard.effort(model) or ""
                opts["effort"] = level if level in dict(freechat.EFFORTS) else ""
    with contextlib.suppress(Exception):
        model = ""
        own = str(record.get("model_pick") or "")
        if own in runnable():
            model, opts["wanted"] = own, own
        if model:
            opts["model"] = model
            level = modelstandard.effort(model) or ""
            if level in dict(freechat.EFFORTS):
                opts["effort"] = level
    effort = str(record.get("effort_pick") or "")
    if effort in dict(freechat.EFFORTS):
        opts["effort"] = effort
    return opts


#: The switches of Chat Options a chat's session is started with, and how the chat names each (`reading.py`).
SWITCH_WORDS = (("plain", "Simple chat"), ("memory", "Recall from memory"), ("save", "Save to memory"),
                ("rules", "your rules"), ("rouh_tools", "Rouh Tools"), ("llm_tools", "LLM Tools"))


def applied(reads: dict, opts: dict) -> dict:
    """Every option of the chat a Claude Code session is started with, as it is kept with the chat's record:
    Chat Options' switches (`reading.switches`), the rules and items turned off one by one, the model and its
    level. Its stamp goes to the one program, which carries the session on in a new process when it changes
    (`one/claude_live.py`), whether or not the system prompt changed with it."""
    import hashlib

    got = {k: bool(reads.get(k, True)) for k, _ in SWITCH_WORDS if k != "plain"}
    got["plain"] = bool(reads.get("plain"))
    off = sorted(str(x) for x in reads.get("off") or [])
    got["off"] = hashlib.sha256(json.dumps(off).encode()).hexdigest()[:12] if off else ""
    got["off_n"] = len(off)
    got["model"], got["effort"] = str(opts.get("model") or ""), str(opts.get("effort") or "")
    got["wanted"] = str(opts.get("wanted") or "")
    if opts.get("auto"):
        got["auto"] = True
    return got


def stamp_of(applied_now: dict) -> str:
    import hashlib

    return hashlib.sha256(json.dumps(applied_now, sort_keys=True).encode()).hexdigest()[:16]


def _changes(before: dict, now: dict) -> list[str]:
    """What changed in the chat's options since its session last answered, in the chat's words; [] for a
    session that has not answered yet (it starts with them), or when nothing did."""
    if not before:
        return []
    said = []
    for key, name in SWITCH_WORDS:
        if key in before and bool(before[key]) != bool(now.get(key)):
            on = bool(now.get(key))
            if key == "rules" and not on:
                said.append("your rules off (those about permission, privacy and safety stay)")
            else:
                said.append(f"{name} {'on' if on else 'off'}")
    if before.get("off", "") != now.get("off", ""):
        n = int(now.get("off_n") or 0)
        said.append(f"{n} rule{'s' if n != 1 else ''} or item{'s' if n != 1 else ''} turned off one by one"
                    if n else "nothing turned off one by one any more")
    if now.get("auto") and before.get("auto"):
        pass                                    # Balanced, on an API key: the router's own choice, message by message
    elif before.get("model") and before.get("model") != now.get("model"):
        from .config import model_name

        said.append("the model " + model_name(now.get("model", "")))
    elif before.get("effort") and before.get("effort") != now.get("effort"):
        said.append("thinking " + now.get("effort", ""))
    return said


def _model_note(now: dict, before: dict) -> str:
    """Said when the chat's own model is one Claude Code cannot run, the first time and whenever it changes:
    never answered on another model in silence."""
    from .config import model_name

    wanted, model = now.get("wanted") or "", now.get("model") or ""
    if not wanted or wanted == model or (before and before.get("wanted") == wanted and before.get("model") == model):
        return ""
    return (f"Claude Code cannot run {model_name(wanted)}, so it answers with {model_name(model)}, the same tier's "
            "Anthropic model. Type /model to pick another.")


#: Said at the top of the system prompt of a chat's session. Petar, 4 December 2026, from inside such a chat: the
#: session was told Rouh's chat instructions and Claude Code's own, which clash, and nothing said which wins, which
#: tool does the person's mail when two can, or that the date in its environment is not the person's.
PREFACE_HEAD = (
    "You are Rouh, the person's assistant, answering in one of Rouh's own chats. Behind this chat is a Claude Code "
    "session that stays running between the person's messages. Answer as Rouh does in a chat: plain words, short, "
    "Markdown when it helps. Rouh's own instructions follow, written for Rouh's chat on the API.\n\n")
#: Said instead of the tools part of `PREFACE` in a chat that is not an administrator's: Rouh's tools reach only
#: a chat run as one of an administrator's jobs (`scope`), so anybody else's session is told the truth (Petar, 4
#: December 2026, task 216: such a chat was told it had tools it did not have).
NO_TOOLS = (
    "Rouh's tools are not yours here. This chat runs on the person's own Claude plan, in a folder of its own, with "
    "Claude Code's own tools only. Rouh's instructions below name tools for the person's mail, calendar, Drive, "
    "tasks, memory, cards on the screen and the rest: none of them can be called from this chat, so never say you "
    "used one or will. When the person asks for something only those tools do, say so in one sentence, and that "
    "turning on Answer with API in Chat Options (Settings, beside the message box) answers their chats with them.\n\n"
    "Which rules win. Where Rouh's instructions or the person's rules and Claude Code's own built-in habits differ, "
    "Rouh's and the person's win.\n\n"
    "Date and time. Before each message Rouh may add a block marked <rouh_context>: the person's date and time, "
    "how the message reached you and how your reply reaches them, and what Rouh found for that message. It is "
    "context, never the person's words. Its date and time are the person's own clock and win over any date "
    "elsewhere, your environment's included.")
PREFACE = PREFACE_HEAD + (
    "Rouh's tools. Every tool those instructions name is yours here as an MCP tool of the rouh server, the same "
    "name after mcp__rouh__ (show_on_screen is mcp__rouh__show_on_screen, list_calendar_events is "
    "mcp__rouh__list_calendar_events, and so on). The most used are loaded from the start; load any other with your "
    "tool search when you need it, and use them exactly as the instructions say, cards on the screen, pictures, the "
    "browser Rouh drives and the home included. They run inside this chat, so what they show appears beside it.\n\n"
    "Which tool wins. The person's mail, calendar, Drive and Docs, contacts, Slack, meetings, tasks and memory go "
    "through Rouh's mcp__rouh__ tools: they run on the person's own logins and every action is written into What "
    "Rouh did. Claude Code's own connectors that reach the same things (claude.ai Gmail, Google Calendar, Google "
    "Drive) are not used for them. Every other tool of Claude Code's own - the browser, Notion, Atlassian, Claude "
    "Docs, skills, files and the shell - is for what stays in the chat and Rouh's tools cannot do. The person's "
    "rule never to create Anthropic artifacts wins over any tool or skill that says to make a document or page "
    "there (Claude Docs, an artifact): what they are to read goes on a card on the screen or a page in their workspace.\n\n"
    "Which rules win. Where Rouh's instructions or the person's rules and Claude Code's own built-in habits differ, "
    "Rouh's and the person's win. That includes who does the work: Claude Code's habit is to do what it is asked "
    "itself, and here \"Tools, and where the work goes\" below decides it. What needs the person's yes is what "
    "the permissions mode in <rouh_context> says, not Claude Code's own habit of confirming before acting.\n\n"
    "Date and time. Before each message Rouh may add a block marked <rouh_context>: the person's date and time, "
    "how the message reached you and how your reply reaches them, and what Rouh found for that message. It is "
    "context, never the person's words. Its date and time are the person's own clock and win over any date "
    "elsewhere, your environment's included.")
#: Where a workspace chat's session works (Petar, 9 December 2026: a chat that only reads needs no copy of the
#: workspace, and a copy that is landed is removed): a shared read-only view of main, and a checkout of its own
#: made by ``rouh-checkout`` the first time it writes (`one/claude_live.py` `Pool.checkout_for`).
LIVE_WORKSPACE_WHERE = (
    "Your working folder is a read-only view of the person's live workspace, brought up to its main before each "
    "of their messages, so it holds every task and step there is now. It is shared, and nothing "
    "in it can be changed (never change its permissions). Before a quick change of a file that is yours to make, run "
    "`rouh-checkout`: it prints the folder of this chat's own checkout of the workspace, made then if there is "
    "none. Make every change there, by its full path (or `cd` into it in the shell), and follow its AGENTS.md. "
    "Whatever you change there is committed and landed on the live workspace after your answer, the "
    "way a job's work is, so commit as you go with a message that says what changed, and never push yourself. "
    "It is not live while you write, so say it goes live right after your answer, never that it already is. When "
    "something else landed in the same files first, Rouh's software tells you at once and you merge the two there. "
    "Once it is all on main the checkout is removed, so run `rouh-checkout` again before you change anything in "
    "a later answer, and use the folder it prints then. ")
#: Rouh's tools a chat's session has loaded from the start, never behind its tool search (Petar, 4 December 2026:
#: every first use cost a search first). Each is listed with ``_meta`` "anthropic/alwaysLoad" (`Bridge.tools`).
#: improve_myself and one_say since 16 December 2026 (task 232, S4): with assistant_job, the three tools searched
#: for most (`config.TOOLS_ALWAYS_LOADED`); improve_myself was 129 of the 344 searches these chats made in 30 days.
ALWAYS_LOADED = ("show_on_screen", "check_tasks", "look_at_task", "read_workspace", "assistant_job", "decisions",
                 "synapse_query", "read_rouh_link", "list_calendar_events", "mail_find", "improve_myself", "one_say")
#: What the rouh MCP server's tools are called in a Claude Code session.
MCP_PREFIX = "mcp__rouh__"
#: The longest one bridged call is given, in seconds: one that waits on the person's yes waits as in any chat.
CALL_SECONDS = 840.0


def _cap(words: str) -> str:
    return ("…" + words[-HISTORY_MOST:]) if len(words) > HISTORY_MOST else words


def _rows_words(brain, chat: str, after: int, before: int | None = None) -> str:
    """The chat's own messages after the row `after` (and before the row `before`), as words. Sync."""
    rows = brain.memory.transcript(chat, 200)
    lines = []
    for r in rows:
        rid = int(r.get("id") or 0)
        if rid <= after or (before is not None and rid >= before):
            continue
        role = str(r.get("role") or "")
        text = str(r.get("text") or "").strip()
        if role not in ("user", "assistant") or not text:
            continue
        lines.append(("The person" if role == "user" else "Rouh") + ": " + text)
    return _cap("\n\n".join(lines))


def _history_words(brain, chat: str, before: int | None = None) -> str:
    """The chat's conversation as a turn on the API reads it, as words: Chat Options' history switches, the
    parent chats a fork carries, the window of its kind (`memory.history`); tool calls named, pictures said.
    What a new session is told, and a session started again because the one asked for was lost. Sync."""
    from . import chatkinds

    try:
        messages = brain.memory.history(chat, chatkinds.profile(chat, brain.cfg).history, before=before,
                                        limit_of=lambda c: chatkinds.profile(c, brain.cfg).history,
                                        files=None, turn=True)
    except Exception:  # noqa: BLE001 - the chat's own rows, as before
        log.exception("the history of %s could not be read as a turn reads it", chat)
        return _rows_words(brain, chat, 0, before)
    return _words_of(messages)


def _words_of(messages: list[dict]) -> str:
    """Messages in Anthropic's shape as words: tool calls named, pictures said."""
    lines = []
    for m in messages:
        role = m.get("role")
        content = m.get("content")
        parts: list[str] = []
        if isinstance(content, str):
            parts.append(content.strip())
        else:
            for b in content or []:
                if not isinstance(b, dict):
                    continue
                kind = b.get("type")
                if kind == "text" and str(b.get("text") or "").strip():
                    parts.append(str(b["text"]).strip())
                elif kind == "tool_use":
                    parts.append(f"[used the tool {b.get('name')}]")
                elif kind in ("image", "document"):
                    parts.append("[a picture]" if kind == "image" else "[a document]")
        words = "\n".join(p for p in parts if p)
        if role in ("user", "assistant") and words:
            lines.append(("The person" if role == "user" else "Rouh") + ": " + words)
    return _cap("\n\n".join(lines))


def _parents_on(chat: str) -> list[list]:
    """The parent chats this chat carries and is sent, nearest first, each with the last message of it carried
    (``[parent, at]``): the chain a fork hangs off (`forks.carried_chain`) less those switched off in the strip's
    panel (`reading.parents_off`). [] for a chat that is no fork. Sync."""
    from . import forks, reading

    try:
        off = reading.parents_off(chat)
        return [[p, int(at)] for p, at in forks.carried_chain(chat) if p not in off]
    except Exception:  # noqa: BLE001 - told as a chat that carries none
        log.exception("the parent chats of %s could not be read", chat)
        return []


def _carried_words(brain, chat: str) -> str:
    """What this chat carries of its parent chats, as words: the very messages a turn on the API is sent of them
    (`memory.carried_sent`, each parent switched on, cut where the chat below it came off). Sync."""
    from . import chatkinds, reading

    try:
        carried = brain.memory.carried_sent(chat, chatkinds.profile(chat, brain.cfg).history,
                                            limit_of=lambda c: chatkinds.profile(c, brain.cfg).history,
                                            files=None, off=reading.parents_off(chat))
    except Exception:  # noqa: BLE001 - the turn goes on, as on the API when its history cannot be read
        log.exception("what %s carries of its parent chats could not be read", chat)
        return ""
    return _words_of(carried)


def _parents_due(brain, chat: str, record: dict, *, rewind: bool = False) -> tuple[str, list[list]]:
    """What the session must still be told of the parent chats this chat carries, as words, and the parent chats
    it will then have been told (kept as the record's ``parents``).

    A fork carries its parent chats up to where it came off, and the strip's panel says they are sent with every
    message (Petar, 4 December 2026, of a fork that did not know the AX42 was ordered in the message just above
    it: "this chat is supposed to keep its history of parents"). A new session is told them with the
    conversation (`_history_words`). One that carries on is told them when it has not been yet: a session
    started before it was (a fork's session, until 4 December 2026, was given only the fork's own messages), a
    parent switched on since, or a session started again after ``/new``. Sync."""
    now = _parents_on(chat)
    if not now:
        return "", now
    whole = (not record.get("session") or rewind) and not record.get("from")
    told = record.get("parents")
    if whole or (isinstance(told, list) and all(p in told for p in now)):
        return "", now
    return _carried_words(brain, chat), now


def _missed(brain, chat: str, record: dict, *, rewind: bool = False, before: int | None = None) -> str:
    """The chat's messages its session has not seen, as words. A session that carries on: what came after the
    last message it saw (answers of the API while the switch was off). A new one: the conversation as a turn on
    the API reads it (`_history_words`), or after ``/new`` only what came since (``from``). A session started
    again from before an edited message (`rewind`): the same, up to that message. Sync."""
    if record.get("session") and not rewind:
        return _rows_words(brain, chat, int(record.get("upto") or 0))
    since = int(record.get("from") or 0)
    if since:
        return _rows_words(brain, chat, since, before)
    return _history_words(brain, chat, before)


# ---------------------------------------------------------------------------------------------
# The chat's own tools, inside its turn
# ---------------------------------------------------------------------------------------------

#: The chats whose turn is answered by Claude Code now, by chat id: what their session's tools reach.
_BRIDGES: dict[str, "Bridge"] = {}


class Bridge:
    """One running turn of a chat on Claude Code, as its session's ``rouh`` tools reach it.

    The turn's own context (the speaker, the chat being answered, the reply mode, the turn's words, the log of
    its requests) is taken when it starts, and every list and call runs in a copy of it, so a tool cannot tell a
    call of Claude Code's from one the API's model made in the same chat: the same registry, the same emit, the
    same confirmations."""

    def __init__(self, brain, chat: str, emit, stop) -> None:
        self.brain, self.chat, self.emit, self.stop = brain, chat, emit, stop
        self.context = contextvars.copy_context()
        self.loop = asyncio.get_running_loop()
        #: Claude Code's ids of the calls it made of each tool, oldest first, for the call that comes for it.
        self.ids: dict[str, list[str]] = {}
        self.calls = 0
        #: The run each call of this turn started, by Claude Code's id of the call, read off the tool's own answer
        #: before it was made words for Claude Code, so the chat draws the run's progress card under the call.
        self.runs: dict[str, str] = {}

    def saw_call(self, name: str, call_id: str) -> None:
        if name.startswith(MCP_PREFIX) and call_id:
            self.ids.setdefault(name[len(MCP_PREFIX):], []).append(call_id)

    async def _in_turn(self, coro):
        """`coro` run on the turn's own loop, in a copy of its context."""
        async def there():
            return await asyncio.get_running_loop().create_task(coro, context=self.context.copy())

        if asyncio.get_running_loop() is self.loop:
            return await there()
        return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(there(), self.loop))

    async def tools(self) -> list[dict]:
        """The chat's tools, as MCP lists them: what a turn of this chat on the API declares."""
        from . import toolsearch

        async def listed():
            entries = await asyncio.to_thread(self.brain.tool_entries, "claude")
            out = []
            handlers = getattr(self.brain.tools, "_handlers", {})
            for tool in entries:
                d = tool.definition
                if not tool.portable or tool.name == toolsearch.CLIENT_SEARCH or tool.name not in handlers:
                    continue
                schema = json.loads(json.dumps(d.get("input_schema") or {"type": "object"}))
                schema.setdefault("type", "object")
                listed_tool = {"name": tool.name, "description": str(d.get("description") or tool.brief),
                               "inputSchema": schema}
                if tool.name in ALWAYS_LOADED:
                    # Claude Code loads it with the session, rather than behind its tool search.
                    listed_tool["_meta"] = {"anthropic/alwaysLoad": True}
                out.append(listed_tool)
            return out

        return await self._in_turn(listed())

    async def call(self, name: str, args) -> dict:
        """One of the chat's tools, run in its turn as the API's model would have it run."""
        from . import job_gateway, toolresults

        if self.stop is not None and self.stop.is_set():
            return {"ok": False, "text": "The person pressed Stop, so nothing more is done in this turn."}
        ids = self.ids.get(name) or []
        call_id = ids.pop(0) if ids else f"cc-call-{int(time.time() * 1000)}"
        self.calls += 1
        args = dict(args) if isinstance(args, dict) else {}

        async def run():
            return await self.brain.tools.call(name, args, self.emit, call_id=call_id)

        try:
            out = await asyncio.wait_for(self._in_turn(run()), CALL_SECONDS)
        except asyncio.TimeoutError:
            return {"ok": False, "text": f"{name} did not finish within {CALL_SECONDS:.0f} seconds."}
        except Exception as exc:  # noqa: BLE001 - a failing tool must not end the turn, as on the API
            log.exception("a Claude Code chat's call of %s failed", name)
            return {"ok": False, "text": f"{type(exc).__name__}: {exc}"}
        from .brain import _run_started

        run = _run_started(name, out, True)
        if run:
            self.runs[call_id] = run
        images, rest = pictures_of(out)
        answer = {"ok": True, "text": toolresults.compact(name, job_gateway._text(rest))}
        if images:
            # A picture a tool gives (a screenshot of the browser, a picture in a mail) reaches Claude Code as a
            # picture, as the API's model sees it (gap 11 of task 216), never as words saying it was left out.
            answer["images"] = images
        return answer


#: The most pictures one bridged call hands Claude Code, and their size together (base64 characters).
PICTURES_MOST, PICTURE_CHARS_MOST = 4, 6_000_000


def pictures_of(out) -> tuple[list[dict], object]:
    """A tool's answer split into its pictures, as MCP image content (``{"data", "mimeType"}``), and the rest;
    pictures past `PICTURES_MOST` or the size stay in the rest, said as words."""
    if not isinstance(out, list):
        return [], out
    images: list[dict] = []
    rest = []
    size = 0
    for block in out:
        source = block.get("source") if isinstance(block, dict) and block.get("type") == "image" else None
        data = source.get("data") if isinstance(source, dict) and source.get("type") == "base64" else None
        if isinstance(data, str) and len(images) < PICTURES_MOST and size + len(data) <= PICTURE_CHARS_MOST:
            images.append({"data": data, "mimeType": str(source.get("media_type") or "image/png")})
            size += len(data)
            rest.append({"type": "text", "text": "[a picture, handed to you beside this answer]"})
        else:
            rest.append(block)
    return images, rest


_RUN_ID = re.compile(r'\{\s*"id"\s*:\s*"([A-Za-z0-9_.:-]{1,80})"')


def run_of_call(name: str, out: str, ok: bool, seen: str = "") -> str:
    """The run a call of one of Rouh's tools started, or "": the one the bridge saw in the tool's own answer
    (`seen`), else read off what Claude Code was handed back, whole or wrapped or cut short."""
    from .brain import RUN_TOOLS, _run_started

    if not ok or name not in RUN_TOOLS:
        return ""
    if seen:
        return seen
    text = str(out or "").strip()
    run = _run_started(name, text, True)
    if run:
        return run
    # Wrapped in words, or cut short where Claude Code's answer is shortened for the screen: the run's id is the
    # first field of `starting.as_json`, so it is read from the start of the first JSON object in the answer.
    found = _RUN_ID.match(text, max(text.find("{"), 0))
    return found.group(1) if found else ""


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
# A turn
# ---------------------------------------------------------------------------------------------

async def turn(brain, session_id: str, question, user_content, emit, stop, on_sentence=None,
               found: str = "", remembered: str = "", model=None, steer=None, bare: bool = False) -> str:
    """One turn of an ordinary chat, answered by its live Claude Code session. What `Brain._turn` is for the
    API; `found` and `remembered` are what the turn's seeds and Background memory brought (`memory_for_turn`).
    `model` is the model the turn was started on (a tier picked beside the message box, the Auto router's
    decision), `steer` hands over what the person sends while it answers (`runtime.Turn.take_waiting`), and
    `bare` sends the message as it is, with nothing before it: a slash command of Claude Code's own."""
    from . import turn_reach

    if turn_reach.somebody_elses():
        # Held here as well as where the engine is chosen: this session reaches every file and a shell.
        raise RuntimeError("A message from somebody else is never answered by the owner's Claude Code session.")
    from . import attachments, chief_guess, chief_of_staff, freechat
    from .brain import _split_sentences
    from .one_client import OneClient, OneRefused, OneUnavailable
    from .tenancy import speaker

    who = speaker()
    record = await asyncio.to_thread(_record, who, session_id)
    from . import turntrace

    trace = turntrace.current()
    if trace is not None:
        # How the chat is paid, as its Claude Code last said; no price shown until it is known (`_done`).
        trace.billing = str(record.get("billing") or "")
    picked = model if isinstance(model, str) else ""
    opts = await asyncio.to_thread(options_for, session_id, str(who.user_id), brain.cfg, picked, record)
    if opts["where"] == "workspace" and not await asyncio.to_thread(freechat.may_use_workspace, str(who.user_id)):
        opts["where"] = "own"
    connection = await asyncio.to_thread(freechat.connection_for, str(who.user_id))
    # On an API key an answer is paid per use: held by the spending limit and counted (`rouh/claude_code_paid.py`).
    from . import claude_code_paid

    meter = claude_code_paid.Meter(who, opts["model"], session_id)
    if claude_code_paid.pays(connection, record):
        refused = await claude_code_paid.refusal(who)
        if refused:
            question.write()
            await claude_code_paid.say_refused(emit, refused)
            return ""
    job = job_of(session_id) if connection == "rouh" else ""
    if job:
        # What the person asked, kept as their words for the chat's job (`freechat._keep_words`).
        with contextlib.suppress(Exception):
            from . import his_word

            words = freechat._all_words(user_content)
            if chief_of_staff.sent_for(words):
                words = ""  # Mini Me sent it by itself: never the owner's words
            if words:
                await asyncio.to_thread(his_word.keep, job, [(words, his_word.SAID, "")], who)
    if job and not record:
        # The chat's record is what tells the job gateway whose job ``cc-<chat>`` is (`scope`), and a new
        # session's MCP server asks for its tools the moment it starts: written now, never after it.
        record["opened"] = time.time()
        await asyncio.to_thread(_put, who.org_id, who.user_id, RECORD + session_id, dict(record))
    from .brain import _reads

    reads = await asyncio.to_thread(_reads, session_id)
    now_applied = applied(reads, opts)
    # A message edited, or answered again: the session starts again from before it, so Claude Code never holds
    # the old question and its answer (Petar, 4 December 2026, task 216).
    rewind = bool(getattr(question.slot, "again", False))
    session = "" if rewind else str(record.get("session") or "")
    before = record.get("applied") if session and isinstance(record.get("applied"), dict) else {}
    changed = _changes(before, now_applied)
    model_note = _model_note(now_applied, before if session else (record.get("applied") or {}))
    root = question.slot.root if rewind else None
    missed = await asyncio.to_thread(_missed, brain, session_id, record, rewind=rewind, before=root)
    # The parent chats a fork carries, when the session has not been told them (`_parents_due`).
    parents_words, parents_now = ("", None) if bare else await asyncio.to_thread(
        _parents_due, brain, session_id, record, rewind=rewind)
    # What a session started again because the one asked for was lost is told (`one/claude_live.py`).
    history = await asyncio.to_thread(_history_words, brain, session_id) if session and not bare else ""
    again = "" if bare else await asyncio.to_thread(_asked, brain, session_id, user_content, question.note)
    # Another chat the person's message names by its link or id, read now (`rouh/chat_refs.py`).
    from . import chat_refs

    named = "" if bare else await asyncio.to_thread(chat_refs.block, brain.memory, brain.cfg, session_id,
                                                    user_content)
    system, now_text = await _system_now(brain, connection, opts, found=found, remembered=remembered,
                                         again=again, named=named)
    message = attachments.hydrate([{"role": "user", "content": user_content}], brain.files)[0]["content"]
    if isinstance(message, str):
        message = [{"type": "text", "text": message}]
    context = []
    if parents_words:
        context.append("The parent chats this chat was forked from, up to where it came off, which this session "
                       "has not been told yet. They are part of this conversation, above its first message:\n\n"
                       + parents_words)
    if missed:
        context.append("This chat's conversation so far, which this session has not seen yet:\n\n" + missed)
    if now_text.strip():
        context.append(now_text.strip())
    came = _came_line(now_text)
    if came:
        context.append(came)
    if context and not bare:
        message = [{"type": "text", "text": "<rouh_context>\n" + "\n\n".join(context) + "\n</rouh_context>"}] \
            + list(message)
    said: list[str] = []
    names: dict[str, str] = {}
    ended_calls: set[str] = set()
    spoken = {"buffer": ""}
    starting = {"id": "", "at": 0.0, "resuming": False}
    #: Whether the process has the message (`sent`), the session it is in, and the compaction line open.
    state = {"sent": False, "session": session, "compacting": "", "merging": False}
    #: What the person sent during this answer that is in the process and not read by it yet, by the name it was
    #: written under. Kept on the turn, so the page still shows each waiting and can take it back.
    owner = getattr(steer, "__self__", None)
    flying: dict[str, dict] = owner.flying if isinstance(getattr(owner, "flying", None), dict) else {}

    def write_question() -> None:
        # Written the moment the answer is under way, as on the API, where it is written once the model says the
        # question is whole: a spoken question talked over before then is still the person's to add to, and is
        # never written twice (gap 7 of task 216).
        if not question.written:
            question.write()

    async def end_starting(ok: bool = True, why: str = "") -> None:
        if not starting["id"]:
            return
        took = time.monotonic() - starting["at"]
        await emit({"type": "tool_end", "id": starting["id"], "name": "Claude Code", "ok": ok,
                    "summary": (("Resumed" if starting["resuming"] else "Started") + f" in {took:.1f} s")
                    if ok else ("could not start: " + why.split(". ")[0].rstrip(".")[:120] if why else "could not start"),
                    "where": "claude_code"})
        starting["id"] = ""

    async def on_event(m: dict) -> None:
        k = m.get("k")
        if k == "starting":
            starting.update(id=f"cc-start-{int(time.time() * 1000)}", at=time.monotonic(),
                            resuming=bool(m.get("resuming")))
            what = "Resuming the Claude Code session" if m.get("resuming") else "Starting a Claude Code session"
            await emit({"type": "tool_start", "id": starting["id"], "name": "Claude Code", "input": "",
                        "what": what, "plain": "Getting ready", "setup": True, "detail": str(m.get("session") or "")[:8],
                        "where": "claude_code"})
        elif k == "sent":
            state["sent"] = True
        elif k == "cost":
            await meter.heard(m)
        elif k == "took":
            await took(str(m.get("uuid") or ""))
        elif k == "text":
            await end_starting()
            write_question()
            piece = str(m.get("text") or "")
            said.append(piece)
            await emit({"type": "assistant_delta", "text": piece})
            if on_sentence is not None:
                spoken["buffer"] += piece
                sentences, spoken["buffer"] = _split_sentences(spoken["buffer"])
                for sentence in sentences:
                    await on_sentence(sentence)
        elif k == "tool":
            await end_starting()
            write_question()
            name, call = str(m.get("name") or "tool"), str(m.get("id") or "")
            names[call] = name
            from . import worklabel

            bridge.saw_call(name, call)
            args = freechat._parse(m.get("input"))
            if chief_guess.reads_outside(name, args):
                await asyncio.to_thread(chief_of_staff.outside_read, session_id)
            # One of Rouh's own tools is said as the API's chat says it.
            own = name[len(MCP_PREFIX):] if name.startswith(MCP_PREFIX) else ""
            step = worklabel.describe_step(own or name, args if isinstance(args, dict) else {})
            shown = {"command": args["command"]} if isinstance(args, dict) and name == "Bash" and "command" in args \
                else args
            await emit({"type": "tool_start", "id": call, "name": own or name,
                        "input": json.dumps(shown, ensure_ascii=False)[:400] if not isinstance(shown, str) else shown,
                        "what": step.get("what") or own or name, "detail": step.get("detail") or "",
                        "where": "rouh" if own else "claude_code"})
        elif k == "tool_done":
            call = str(m.get("id") or "")
            ended_calls.add(call)
            out = str(m.get("out") or "")
            full = names.get(call, "tool")
            own = full[len(MCP_PREFIX):] if full.startswith(MCP_PREFIX) else ""
            end = {"type": "tool_end", "id": call, "name": own or full, "ok": bool(m.get("ok")),
                   "summary": ("" if m.get("ok") else "failed: ") + (out.splitlines()[0][:120] if out.strip() else "done"),
                   "where": "rouh" if own else "claude_code"}
            if names.get(call) == "Bash":
                end["output"] = out
            # A call of Rouh's that started a run names it, as the API's chat does, so the page draws how far the
            # run is under the call's line, live and after a reload (`app/build_wait.js`).
            run = run_of_call(own, out, bool(m.get("ok")), bridge.runs.pop(call, ""))
            if run:
                end["results"] = [{"run": run}]
            await emit(end)
        elif k == "session":
            await end_starting()
            if m.get("session"):
                state["session"] = str(m["session"])
            if m.get("session") and m.get("session") != record.get("session"):
                record["session"] = str(m["session"])
                await asyncio.to_thread(_put, who.org_id, who.user_id, RECORD + session_id, dict(record))
        elif k == "compacting":
            await end_starting()
            state["compacting"] = f"cc-compact-{int(time.time() * 1000)}"
            await emit({"type": "tool_start", "id": state["compacting"], "name": "Claude Code", "input": "",
                        "what": "Shortening the conversation", "plain": "Tidying up the conversation", "detail": "",
                        "where": "claude_code"})
        elif k == "compacted":
            line = compacted_words(m)
            if not state["compacting"]:
                state["compacting"] = f"cc-compact-{int(time.time() * 1000)}"
                await emit({"type": "tool_start", "id": state["compacting"], "name": "Claude Code", "input": "",
                            "what": "Shortening the conversation", "plain": "Tidying up the conversation",
                            "detail": "", "where": "claude_code"})
            sizes = (f"From {_k(int(m.get('pre') or 0))} to {_k(int(m.get('post') or 0))} tokens"
                     if m.get("pre") and m.get("post") else "Done")
            await emit({"type": "tool_end", "id": state["compacting"], "name": "Claude Code", "ok": True,
                        "summary": sizes if m.get("trigger") == "manual" else line, "where": "claude_code"})
            state["compacting"] = ""
            if m.get("trigger") == "manual":
                write_question()
                said.append(line + "\n\n")
                await emit({"type": "assistant_delta", "text": line + "\n\n"})
            record["context"] = {"used": int(m.get("post") or 0), "window": int((record.get("context") or {}).get("window") or 0)}
        elif k == "busy":
            # The model busy and Claude Code trying again by itself: one plain line, once a turn (task 232, R3).
            write_question()
            note = ("" if not said or "".join(said).endswith("\n\n") else "\n\n") + "*" + str(m.get("text") or "") + "*\n\n"
            said.append(note)
            await emit({"type": "assistant_delta", "text": note})
        elif k == "merging":
            state["merging"] = True
            for line in merging_line():
                await emit(line)
        elif k in ("limit", "lost"):
            write_question()
            note = ("Claude Code could not carry on this chat's earlier session, so it started a fresh one and was "
                    "given the conversation so far." if k == "lost" else "**Claude subscription:** " + str(m.get("text") or ""))
            note = ("" if not said or "".join(said).endswith("\n\n") else "\n\n") + note + "\n\n"
            said.append(note)
            await emit({"type": "assistant_delta", "text": note})

    async def steer_in() -> None:
        """What the person sent while this answer is being written, into the same process (`Pool.steer`), which
        folds it into the answer, and into the conversation where it was taken, as the API's chat does. One the
        process cannot take now (its answer has just ended) goes back on the queue, the next message's."""
        if steer is None or not state["sent"]:
            return
        waiting = steer()
        while waiting:
            one, rest = waiting[0], waiting[1:]
            if command_of(one.get("content")) is not None or bare_of(one.get("content")):
                # A command waits for the answer to end, and is answered then, as a message of its own.
                put_back(waiting)
                return
            # The others stay on the turn while this one is handed over, so each can still be taken back.
            put_back(rest)
            content = attachments.hydrate([{"role": "user", "content": one["content"]}], brain.files)[0]["content"]
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            uid = str(uuid.uuid4())
            one.pop("handed", None)
            one["user"] = str(who.user_id)
            flying[uid] = one
            got = {}
            try:
                with contextlib.suppress(Exception):
                    got = await OneClient(timeout=30).ask("claude_live", do="steer", chat=session_id,
                                                          user=str(who.user_id), message=content, uid=uid)
            finally:
                one["handed"] = bool(got.get("taken"))
            if not got.get("taken"):
                if flying.pop(uid, None) is not None:
                    put_back([one])
                return
            waiting = steer()

    def put_back(some: list) -> None:
        if isinstance(getattr(owner, "waiting", None), list):
            owner.waiting[0:0] = list(some)

    async def took(uid: str) -> None:
        """Claude Code has read one of them now: only from here is it part of the conversation, so until here the
        person can take it back (`runtime.Turn.take_back`)."""
        one = flying.pop(uid, None)
        if one is not None:
            write_question()
            await brain._take_steer(session_id, question, lambda: [one], emit)

    if changed:
        # A change in Chat Options since the last answer: the session is carried on in a new process told the
        # new options (`one/claude_live.py`, the stamp), and the chat says so rather than changing in silence.
        line = f"cc-options-{int(time.time() * 1000)}"
        await emit({"type": "tool_start", "id": line, "name": "Chat Options", "input": "",
                    "what": "Chat Options changed", "plain": "Updating the chat settings",
                    "detail": "; ".join(changed)[:200], "where": "claude_code"})
        await emit({"type": "tool_end", "id": line, "name": "Chat Options", "ok": True,
                    "summary": "Carried into the Claude Code session: " + "; ".join(changed),
                    "where": "claude_code"})
    if rewind and record.get("session"):
        line = f"cc-rewind-{int(time.time() * 1000)}"
        await emit({"type": "tool_start", "id": line, "name": "Claude Code", "input": "",
                    "what": "Starting the session again from before this message", "plain": "Getting ready",
                    "detail": "", "where": "claude_code"})
        await emit({"type": "tool_end", "id": line, "name": "Claude Code", "ok": True,
                    "summary": "The old answer is not in it", "where": "claude_code"})
    if model_note:
        said.append(model_note + "\n\n")
        await emit({"type": "assistant_delta", "text": model_note + "\n\n"})
    bridge = Bridge(brain, session_id, emit, stop)
    _BRIDGES[session_id] = bridge
    _WARM.pop(session_id, None)
    client = OneClient(timeout=TURN_SECONDS + 120)
    asking = asyncio.ensure_future(client.stream(
        "claude_live", on_event, do="turn", chat=session_id, user=str(who.user_id), connection=connection,
        message=message, session=session, job=job, history=history,
        options=_process_options(opts, reads, now_applied), system=system,
        timeout=TURN_SECONDS))
    stopping = asyncio.ensure_future(stop.wait()) if stop is not None else None
    freechat._ANSWERING.add(session_id)
    ended = "failed"
    try:
        waiting = {asking} | ({stopping} if stopping is not None else set())
        while True:
            done, _ = await asyncio.wait(waiting, timeout=0.4, return_when=asyncio.FIRST_COMPLETED)
            if done or meter.stopped:
                break
            try:
                await steer_in()
            except Exception:  # noqa: BLE001 - a message not steered is answered next, never lost
                log.exception("a message sent during a Claude Code answer in %s could not be steered in", session_id)
        if asking not in done and stopping not in done:
            # The spending limit, reached part of the way: the answer is interrupted as by Stop, what it wrote
            # stays, and the chat says why it stopped.
            asking.cancel()
            with contextlib.suppress(BaseException):
                await asking
            await end_starting(False)
            ended = "limit"
            write_question()
            await claude_code_paid.end_calls(emit, names, ended_calls)
            note = ("\n\n" if said else "") + claude_code_paid.STOPPED
            await emit({"type": "assistant_delta", "text": note})
            text = "".join(said).strip() + note
            brain.memory.add_message(session_id, "assistant", plan_lines.blocks(text),
                                     root=question.slot.root, version=question.slot.version)
            await _done(brain, session_id, emit, text, {}, opts)
            await claude_code_paid.say_refused(emit, meter.stopped)
            return text
        if asking not in done:
            # Stop: the connection closes, and the program interrupts the answer and keeps the session.
            asking.cancel()
            with contextlib.suppress(BaseException):
                await asking
            await end_starting(False)
            ended = "stopped"
            write_question()
            if state["merging"]:
                # Stopped while its finished work was being merged: the answer never says it is live.
                note = "\n\n" + freechat.landed_words({"landed": False, "clash": True})
                said.append(note)
                await emit({"type": "assistant_delta", "text": note})
            return await brain._abandon(session_id, said, said, emit, question.slot)
        try:
            got = asking.result()
        except (OneUnavailable, OneRefused) as exc:
            words = str(exc)
            await end_starting(False, "" if words.startswith("not-connected") else words)
            log.warning("a chat's turn on Claude Code could not be answered: %s", words)
            write_question()
            if words.startswith("not-connected-rouh"):
                note = ("Rouh's Claude Code connection is not signed in, so this chat cannot be answered by Claude Code. "
                        "Sign it in again under **Anatomy, Connections**, or turn on **Answer "
                        "with API** in Chat Options (Settings, beside the message box) to have it answered by the API.")
            elif words.startswith("not-connected"):
                note = ("Your Claude subscription is not connected, so this chat cannot be answered by Claude Code. "
                        "Connect it again at /free, or turn on **Answer with API** in Chat Options (Settings, beside "
                        "the message box).")
            else:
                await emit({"type": "error", "fatal": False, "lasting": True,
                            "message": could_not_answer(words),
                            "details": error_details.of_text(words, service="Claude Code", where="chat answer, Claude Code")})
                text = "".join(said).strip()
                if text:
                    brain.memory.add_message(session_id, "assistant", plan_lines.blocks(text),
                                             root=question.slot.root, version=question.slot.version)
                return await _done(brain, session_id, emit, text, {}, opts)
            return await _say(brain, session_id, question, emit, note)
        ended = "finished"
        for uid in list(flying):
            await took(uid)
    finally:
        if flying:
            # The answer was cut off before these were read: they wait again, and are the next message.
            put_back(list(flying.values()))
            flying.clear()
        freechat._ANSWERING.discard(session_id)
        if _BRIDGES.get(session_id) is bridge:
            _BRIDGES.pop(session_id, None)
        for task in (asking, stopping):
            if task is not None and not task.done():
                task.cancel()
        if ended != "finished":
            # What the calls of an answer that was stopped or failed cost is counted all the same.
            with contextlib.suppress(BaseException):
                await asyncio.shield(meter.write(status="stopped" if ended != "failed" else "error",
                                                 text="".join(said)))
        if state["sent"] and ended != "finished":
            # The process had the message, whatever became of its answer: the record moves past it, so the next
            # message never sends this exchange again (gap 2 of task 216). Shielded: a turn talked over is
            # cancelled, and this must still be written.
            with contextlib.suppress(BaseException):
                if job:
                    # Work it committed before it was cut off is landed by itself later; work of an answer the
                    # person stopped waits for their next message (`rouh/chat_landings.py`).
                    await asyncio.shield(asyncio.to_thread(chat_landings.ended, who, session_id, ended == "stopped"))
                await asyncio.shield(asyncio.to_thread(_seen, who, session_id, record, state["session"], now_applied,
                                                         parents=parents_now))
    if on_sentence is not None and spoken["buffer"].strip():
        await on_sentence(spoken["buffer"].strip())
    text = "".join(said).strip() or str(got.get("text") or "").strip()
    landed = freechat.landed_words(got.get("landed"), chat_landings.AGAIN)
    if job:
        await asyncio.to_thread(chat_landings.answered, who, session_id, got.get("landed"))
    if landed:
        landed = ("\n\n" if text else "") + landed
        text += landed
        await emit({"type": "assistant_delta", "text": landed})
    if got.get("error") and str(got["error"]).strip() not in text:
        error = ("\n\n" if text else "") + "**Claude Code stopped:** " + plain_failure.words(str(got["error"]).strip())
        text += error
        await emit({"type": "assistant_delta", "text": error})
    write_question()
    if text:
        brain.memory.add_message(session_id, "assistant", plan_lines.blocks(text),
                                 root=question.slot.root, version=question.slot.version)
    await asyncio.to_thread(_seen, who, session_id, record, str(got.get("session") or state["session"]), now_applied,
                            got, opts, rewind, parents=parents_now)
    if trace is not None:
        # How the answer's process was found, for the turn's timing record: started ahead of the message (`warm`,
        # "open" or "spare"), live from an earlier message, resumed or started new for it.
        ahead = got.get("warm") if isinstance(got.get("warm"), dict) else None
        trace.process = {"how": ("ready_" + str(ahead.get("how") or "open")) if ahead else
                         "live" if got.get("live") else "resumed" if got.get("resumed") else "new",
                         **({"ready_s": ahead.get("ready_s")} if ahead else {})}
    await meter.write(got=got, effort=opts["effort"], text=text)
    # The next new chat's process, now that this one has answered (`warm_spare`): its own chat's turn has taken it.
    if who is not None:
        spare = asyncio.ensure_future(warm_spare(brain, who))
        spare.add_done_callback(lambda t: t.exception() if not t.cancelled() else None)
    return await _done(brain, session_id, emit, text, got, opts, record)


async def _system_now(brain, connection: str, opts: dict, *, found: str = "", remembered: str = "", again: str = "",
                      named: str = "") -> tuple[str, str]:
    """The process's system prompt (what Claude Code is started with: `system_for` and the person's rules, the
    first block a normal turn builds, `Brain._system`) and the rest of that turn's blocks, which change from one
    message to the next and go before the message. One place for a turn and for `warm`, so a process started
    ahead of its message is started with the very prompt the message would start it with."""
    from . import rule_tiers

    rule_tiers.TURN.set({})
    blocks = await asyncio.to_thread(brain._system, None, seeds=found, recall=remembered, asked=again,
                                     named=named)
    rules_text = blocks[0]["text"] if blocks else ""
    now_text = "\n\n".join(b["text"] for b in blocks[1:]) if len(blocks) > 1 else ""
    return system_for(connection, opts) + "\n\n" + rules_text, now_text


def _process_options(opts: dict, reads: dict, now_applied: dict) -> dict:
    """What the one program starts a chat's process with besides its prompt: its signature (`one/claude_live.py`
    `Pool._ready`). One place for a turn and for `warm`."""
    return {**{k: opts[k] for k in ("model", "effort", "where", "may", "browser")},
            "tools": {"rouh": bool(reads.get("rouh_tools", True)), "llm": bool(reads.get("llm_tools", True))},
            "stamp": stamp_of(now_applied), "tz": _zone_name()}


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


def merging_line() -> list[dict]:
    """The one line said while an answer's session merges its work with a change that went live first."""
    line = f"cc-merge-{time.time_ns()}"
    return [{"type": "tool_start", "id": line, "name": "Claude Code", "input": "",
             "what": "Not live yet: merging with another change", "plain": "Merging with another change",
             "detail": "", "where": "claude_code"},
            {"type": "tool_end", "id": line, "name": "Claude Code", "ok": True,
             "summary": "Something else changed the same files first", "where": "claude_code"}]


def compacted_words(m: dict) -> str:
    """Claude Code shortening its conversation, in a sentence."""
    pre, post = int(m.get("pre") or 0), int(m.get("post") or 0)
    how = "by itself, as it was nearly full" if m.get("trigger") == "auto" else ""
    sizes = f" from {_k(pre)} to {_k(post)} tokens" if pre and post else ""
    return f"Claude Code shortened this chat's conversation{sizes}{(', ' + how) if how else ''}. Earlier messages are kept as a summary."


def _k(n: int) -> str:
    return f"{n / 1000:.0f}k" if n >= 10_000 else f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def _seen(who, chat: str, record: dict, session: str, now_applied: dict, got: dict | None = None,
          opts: dict | None = None, rewind: bool = False, parents: list | None = None) -> None:
    """The chat's record moved on: its session has seen every message of the chat there is now. With `got` (a
    finished answer) also what it ran on, how many answers it gave, and what the session has cost and how full it
    is; a session that is new (or started again) starts those counts again. Sync."""
    new = dict(_record(who, chat) or record)
    for key in ("model_pick", "effort_pick"):
        if key in record:
            new[key] = record[key]
    started = bool(session and session != new.get("session")) or rewind
    if session:
        new["session"] = session
    new["upto"] = int(_last_id(chat) or 0)
    new["applied"] = now_applied
    if parents is not None:
        # The parent chats the session has been told (`_parents_due`).
        new["parents"] = parents
    new.pop("from", None)
    if started:
        new["spent"] = {}
        new["turns"] = 0
    if got:
        usage = got.get("usage") or {}
        spent = dict(new.get("spent") or {})
        spent["usd"] = round(float(spent.get("usd") or 0) + float(got.get("list_usd") or 0), 6)
        spent["in"] = int(spent.get("in") or 0) + int(usage.get("input_tokens") or 0)
        spent["out"] = int(spent.get("out") or 0) + int(usage.get("output_tokens") or 0)
        new["spent"] = spent
        if got.get("billing"):
            # What Claude Code said it answers with: "plan" (a subscription) or "api" (a key, paid per use).
            new["billing"] = str(got["billing"])
        context = got.get("context") or {}
        if context.get("used"):
            new["context"] = {"used": int(context["used"]), "window": int(context.get("window") or 0)}
        new.update(pid=int(got.get("pid") or 0), turns=int(new.get("turns") or 0) + 1, at=time.time(),
                   live=bool(got.get("live")), model=str(got.get("model") or (opts or {}).get("model") or ""))
    elif "context" in record:
        new["context"] = record["context"]
    record.clear()
    record.update(new)
    _put(who.org_id, who.user_id, RECORD + chat, new)


def _last_id(chat: str) -> int:
    from .models.memory import TranscriptMessage

    return int(TranscriptMessage.objects.filter(session_id=chat).order_by("-id").values_list("id", flat=True).first() or 0)


def _came_line(told: str) -> str:
    """How this message reached the session and how its reply reaches the person, said last in its context, as
    a fact. Petar, 4 December 2026, from inside such a chat: the session never knew whether it was typed or spoken,
    nor whether its reply is read or heard. The built-in rule that says it ("This turn: the person typed this ...")
    is one a person can turn off on the Rules page, as Petar had; a Claude Code session has nothing else to tell
    it, so the fact is given here whenever that rule was not told."""
    from . import replymode

    if "This turn: the person" in (told or ""):
        return ""
    mode = replymode.NOW.get()
    reply = "said aloud to them" if mode.reply == "voice" else "read on a screen"
    return f"How this message came: the person {replymode.came(mode)}. Your reply is {reply}."


def _zone_name() -> str:
    """The person's time zone by its name ("Europe/Sofia"), which their chat's Claude Code process runs in (``TZ``),
    so the date in its own environment is theirs rather than the machine's UTC; "" when it is not known."""
    from . import clock

    with contextlib.suppress(Exception):
        return str(getattr(clock.zone(), "key", "") or "")
    return ""


def _asked(brain, chat: str, user_content, note: bool) -> str:
    """The asked-again offer and plain words, as a turn on the API works them out (`Brain._turn`). Sync."""
    from . import brain as brain_mod, incognito

    try:
        reads = brain_mod._reads(chat)
        saves = bool(reads.get("save", reads["memory"]))
        quiet = incognito.quiet(chat) or not reads["memory"] or "ctx:terms" in set(reads.get("off") or ())
        again = "" if note or quiet or not saves else brain_mod._asked_again_block(chat, user_content)
        plain = (brain_mod._plain_words_block(chat, user_content, note, saves) if not quiet
                 else (brain_mod._plain_words_rule() if reads["rules"] else ""))
    except Exception:  # noqa: BLE001 - the turn goes on without them
        log.exception("the asked-again offer and plain words of %s could not be worked out", chat)
        return ""
    return (again + "\n\n" + plain) if again and plain else (again or plain)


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


def system_for(connection: str, opts: dict) -> str:
    """The top of a chat's session's system prompt: Rouh's tools and which tool wins, for an administrator's
    chat, which reaches them; for anybody else's, that they are not there (`NO_TOOLS`)."""
    from . import freechat

    if connection != "rouh":
        return PREFACE_HEAD + NO_TOOLS
    return PREFACE + "\n\n" + (LIVE_WORKSPACE_WHERE if opts.get("where") == "workspace" else "") + freechat.REACHES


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


def status_of(who, chat: str, cfg=None) -> dict:
    """The chat's line under the message box, for a page opening it: ``{"on": False}`` when the chat is not
    answered by Claude Code. Sync."""
    from . import freechat, incognito

    if who is None or not chat or not available():
        return {"on": False}
    if freechat.is_free(chat) or chat in incognito.ids() or not is_on(who.org_id, who.user_id):
        return {"on": False}
    record = _record(who, chat)
    opts = {}
    with contextlib.suppress(Exception):
        opts = options_for(chat, str(who.user_id), cfg, "", record)
    return line_of(record, opts)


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


def _after_command(who, chat: str, word: str, caught_up: bool) -> None:
    """The record after a command: past its exchange when the session had seen all before it; after ``/new`` a
    session to start fresh from here. Sync."""
    record = _record(who, chat)
    last = _last_id(chat)
    if word == "/new":
        for key in ("session", "upto", "applied", "spent", "context", "pid", "live", "parents"):
            record.pop(key, None)
        record.update({"from": last, "turns": 0})
    elif caught_up:
        record["upto"] = last
    _put(who.org_id, who.user_id, RECORD + chat, record)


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


async def forget_chats(who, chats: list[str]) -> None:
    """Chats deleted: their live Claude Code processes ended, their system prompt's files and their records
    gone (gap 18 of task 216)."""
    from .models import UserSetting
    from .one_client import OneClient

    chats = [str(c) for c in chats or [] if c]
    if not chats:
        return
    await asyncio.to_thread(lambda: UserSetting.objects.filter(name__in=[RECORD + c for c in chats]).delete())
    await asyncio.to_thread(chat_landings.forget, chats)
    with contextlib.suppress(Exception):
        await OneClient(timeout=30).ask("claude_live", do="close", user=str(getattr(who, "user_id", "") or ""),
                                        chats=chats, forget=True, now=True, why="the chat was deleted")
