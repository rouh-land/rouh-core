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

Where it is: here are the switch as Chat Options draws it, which turns Claude Code answers (`applies`, `scope`), the
chat's line as a page opens it and a deleted chat forgotten. The rest is a module for each subject beside this one,
each `claude_code_chats_<subject>.py`, and what others use of them is reached here: the choice itself (`_switch`), each
chat's record (`_records`), what a session runs with (`_options`), what it is told (`_words`) and has not seen
(`_history`), its tools (`_bridge`), the turn (`_turn`) and its end (`_done`), a process ready before the message
(`_warm`), and the slash commands (`_commands`).
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from . import chat_landings
from .claude_code_chats_bridge import ALWAYS_LOADED, MCP_PREFIX, Bridge, pictures_of, run_of_call  # noqa: F401
from .claude_code_chats_done import COMMANDS, _done, bare_of, command_of, line_of  # noqa: F401
from .claude_code_chats_history import _missed, _parents_due  # noqa: F401
from .claude_code_chats_options import applied, options_for  # noqa: F401
from .claude_code_chats_records import (  # noqa: F401
    JOB_PREFIX, RECORD, _after_command, _put, _record, _seen, chat_of, job_of, record_of)
from .claude_code_chats_switch import _LOCK, _SEEN, SWITCH, is_on, know_connection  # noqa: F401
from .claude_code_chats_words import (  # noqa: F401
    NO_TOOLS, could_not_answer, merging_line, system_for)

log = logging.getLogger("rouh.claude_code_chats")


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


# These three ask this module, or each other, for what it has above, so they are imported last, once it is there.
from .claude_code_chats_turn import turn  # noqa: E402, F401
from .claude_code_chats_warm import (  # noqa: E402, F401
    WARM_AFTER, bridge_for_job, land_again, listing_bridge, take_spare, warm, warm_spare)
from .claude_code_chats_commands import command  # noqa: E402, F401
