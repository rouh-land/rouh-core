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
  Anthropic model the chat's tier has, or the Smart tier's, at the standard's level.
- **Tools** are every tool the same chat has on the API, run inside the chat's own turn (`Bridge`). Petar,
  3 December 2026, after his calendar could not be read in it: "we want to enable everything from the regular
  chat to be available to claude code chats." An administrator's chat is one of their jobs (``cc-<chat>``),
  on Rouh's own Claude Code connection, in a checkout of the live workspace of its own, and its ``rouh`` MCP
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
  rules and which tools win where Claude Code's own and Rouh's overlap (`PREFACE`, and `AS_A_JOB_RULES` for a chat
  that is a job: small and medium work is done here, not handed to assistant_job); how each message came and how
  its reply reaches the person, last in its context (`_came_line`); the person's clock, which its process runs in
  (``TZ``, `_zone_name`); and the most used of Rouh's tools loaded from the start (`ALWAYS_LOADED`). Claude
  Code's own tools all stay.
- **Not the same yet**: a message sent while Claude Code is answering is answered after it rather than folded
  in, and a spoken turn has no turn marks (Claude Code answers every message as finished).
"""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import json
import logging
import threading
import time

log = logging.getLogger("rouh.claude_code_chats")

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

def default_on(user_id: str) -> bool:
    """Whether a person who has not chosen is answered by Claude Code: an administrator is, on Rouh's own
    Claude Code connection (`freechat.connection_for`). Anybody else's chats would run on their own Claude
    subscription, which may not be connected, so they keep the API until they turn it on themselves."""
    from . import freechat

    return freechat.may_use_workspace(str(user_id))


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
    ordinary chat of theirs. Sync."""
    from . import demo, freechat, incognito, senders
    from .tenancy import speaker

    who = speaker()
    if who is None or not session_id or not available():
        return False
    if freechat.is_free(session_id) or session_id in incognito.ids():
        return False
    if senders.guest() is not None or demo.on_stage():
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


def options_for(chat: str, user_id: str, cfg) -> dict:
    """What a chat's session runs with: a free chat's defaults for this person (`freechat.defaults`), on the
    chat's own Anthropic model when its tier has one; ``wanted`` is the chat's own model, which Claude Code
    cannot run when it is not Anthropic's (said in the chat, `_changes`)."""
    from . import chatkinds, freechat, modelstandard

    opts = freechat.defaults(user_id)
    opts["wanted"] = ""
    with contextlib.suppress(Exception):
        model = chatkinds.model_for(chat, cfg)
        opts["wanted"] = str(model or "")
        if model in [m["id"] for m in freechat.models()]:
            opts["model"] = model
            level = modelstandard.effort(model) or ""
            if level in dict(freechat.EFFORTS):
                opts["effort"] = level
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
    if before.get("model") and before.get("model") != now.get("model"):
        said.append("the model " + now.get("model", ""))
    elif before.get("effort") and before.get("effort") != now.get("effort"):
        said.append("thinking " + now.get("effort", ""))
    return said


def _model_note(now: dict, before: dict) -> str:
    """Said when the chat's own model is one Claude Code cannot run, the first time and whenever it changes:
    never answered on another model in silence."""
    wanted, model = now.get("wanted") or "", now.get("model") or ""
    if not wanted or wanted == model or (before and before.get("wanted") == wanted and before.get("model") == model):
        return ""
    return (f"This chat's model, {wanted}, is not one Claude Code can run, so Claude Code answers with {model}. "
            "Pick an Anthropic model for the chat to choose which.")


#: Said at the top of the system prompt of a chat's session. Petar, 4 December 2026, from inside such a chat: the
#: session was told Rouh's chat instructions and Claude Code's own, which clash, and nothing said which wins, which
#: tool does the person's mail when two can, or that the date in its environment is not the person's.
PREFACE = (
    "You are Rouh, the person's assistant, answering in one of Rouh's own chats. Behind this chat is a Claude Code "
    "session that stays running between the person's messages. Answer as Rouh does in a chat: plain words, short, "
    "Markdown when it helps. Rouh's own instructions follow, written for Rouh's chat on the API.\n\n"
    "Rouh's tools. Every tool those instructions name is yours here as an MCP tool of the rouh server, the same "
    "name after mcp__rouh__ (show_on_screen is mcp__rouh__show_on_screen, list_calendar_events is "
    "mcp__rouh__list_calendar_events, and so on). The most used are loaded from the start; load any other with your "
    "tool search when you need it, and use them exactly as the instructions say, cards on the screen, pictures, the "
    "browser Rouh drives and the home included. They run inside this chat, so what they show appears beside it.\n\n"
    "Which tool wins. The person's mail, calendar, Drive and Docs, contacts, Slack, meetings, tasks and memory go "
    "through Rouh's mcp__rouh__ tools: they run on the person's own logins and every action is written into What "
    "Rouh did. Claude Code's own connectors that reach the same things (claude.ai Gmail, Google Calendar, Google "
    "Drive) are not used for them. Every other tool of Claude Code's own - the browser, Notion, Atlassian, Claude "
    "Docs, skills, files and the shell - is yours for what Rouh's tools cannot do. The person's rule never to create "
    "Anthropic artifacts wins over any tool or skill that says to make a document or page there (Claude Docs, an "
    "artifact): what they are to read goes on a card on the screen or a page in their workspace.\n\n"
    "Which rules win. Where Rouh's instructions or the person's rules and Claude Code's own built-in habits differ, "
    "Rouh's and the person's win. What needs the person's yes is what the permissions mode in <rouh_context> says, "
    "not Claude Code's own habit of confirming before acting.\n\n"
    "Date and time. Before each message Rouh may add a block marked <rouh_context>: the person's date and time, "
    "how the message reached you and how your reply reaches them, and what Rouh found for that message. It is "
    "context, never the person's words. Its date and time are the person's own clock and win over any date "
    "elsewhere, your environment's included.")
#: Added to the preface for a chat that runs as one of the person's jobs (Rouh's own connection): Rouh's chat
#: instructions say to hand most work to assistant_job, which from here is an extra hop to the same kind of job.
AS_A_JOB_RULES = (
    "This chat is already one of the person's jobs, in its own checkout of their workspace, so do small and "
    "medium work yourself here: read, write, run commands, and commit as you go, without waiting to be asked "
    "(what you commit is landed on the live workspace after your answer; never push). Hand work to "
    "assistant_job only when it is long (more than about fifteen minutes), should run while the chat goes on, "
    "or is several pieces to run side by side; a change to Rouh's own code goes to improve_myself. Where Rouh's "
    "instructions say to hand work to assistant_job, read them with this.")
#: Rouh's tools a chat's session has loaded from the start, never behind its tool search (Petar, 4 December 2026:
#: every first use cost a search first). Each is listed with ``_meta`` "anthropic/alwaysLoad" (`Bridge.tools`).
ALWAYS_LOADED = ("show_on_screen", "check_tasks", "look_at_task", "read_workspace", "assistant_job", "decisions",
                 "synapse_query", "read_rouh_link", "list_calendar_events", "mail_find")
#: What the rouh MCP server's tools are called in a Claude Code session.
MCP_PREFIX = "mcp__rouh__"
#: The longest one bridged call is given, in seconds: one that waits on the person's yes waits as in any chat.
CALL_SECONDS = 840.0


def _missed(brain, chat: str, record: dict) -> str:
    """The chat's messages its session has not seen, as words: all of it for a new session, or what came
    after the last message the session answered (answers of the API while the switch was off). Sync."""
    rows = brain.memory.transcript(chat, 120)
    upto = int(record.get("upto") or 0) if record.get("session") else 0
    lines = []
    for r in rows:
        if int(r.get("id") or 0) <= upto:
            continue
        role = str(r.get("role") or "")
        text = str(r.get("text") or "").strip()
        if role not in ("user", "assistant") or not text:
            continue
        lines.append(("The person" if role == "user" else "Rouh") + ": " + text)
    words = "\n\n".join(lines)
    if len(words) > HISTORY_MOST:
        words = "…" + words[-HISTORY_MOST:]
    return words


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
        return {"ok": True, "text": toolresults.compact(name, job_gateway._text(out))}


def bridge_for_job(job_id: str) -> "Bridge | None":
    """The running turn a chat's job id reaches, or None when its chat is answering nothing now."""
    chat = chat_of(job_id)
    return _BRIDGES.get(chat) if chat else None


# ---------------------------------------------------------------------------------------------
# A turn
# ---------------------------------------------------------------------------------------------

async def turn(brain, session_id: str, question, user_content, emit, stop, on_sentence=None,
               found: str = "", remembered: str = "") -> str:
    """One turn of an ordinary chat, answered by its live Claude Code session. What `Brain._turn` is for the
    API; `found` and `remembered` are what the turn's seeds and Background memory brought (`memory_for_turn`)."""
    from . import attachments, freechat
    from .brain import _split_sentences
    from .one_client import OneClient, OneRefused, OneUnavailable
    from .tenancy import speaker

    who = speaker()
    record = await asyncio.to_thread(_record, who, session_id)
    opts = await asyncio.to_thread(options_for, session_id, str(who.user_id), brain.cfg)
    if opts["where"] == "workspace" and not await asyncio.to_thread(freechat.may_use_workspace, str(who.user_id)):
        opts["where"] = "own"
    connection = await asyncio.to_thread(freechat.connection_for, str(who.user_id))
    job = job_of(session_id) if connection == "rouh" else ""
    if job:
        # What the person asked, kept as their words for the chat's job (`freechat._keep_words`).
        with contextlib.suppress(Exception):
            from . import his_word

            words = freechat._all_words(user_content)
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
    before = record.get("applied") if record.get("session") and isinstance(record.get("applied"), dict) else {}
    changed = _changes(before, now_applied)
    model_note = _model_note(now_applied, before)
    missed = await asyncio.to_thread(_missed, brain, session_id, record)
    again = await asyncio.to_thread(_asked, brain, session_id, user_content, question.note)
    from . import rule_tiers

    rule_tiers.TURN.set({})
    blocks = await asyncio.to_thread(brain._system, None, seeds=found, recall=remembered, asked=again)
    rules_text = blocks[0]["text"] if blocks else ""
    now_text = "\n\n".join(b["text"] for b in blocks[1:]) if len(blocks) > 1 else ""
    system = PREFACE
    if connection == "rouh":
        system += "\n\n" + freechat.AS_A_JOB.format(
            where=freechat.WORKSPACE_WHERE if opts["where"] == "workspace" else "")
        if opts["where"] == "workspace":
            system += "\n\n" + AS_A_JOB_RULES
    system += "\n\n" + rules_text
    question.write()
    message = attachments.hydrate([{"role": "user", "content": user_content}], brain.files)[0]["content"]
    if isinstance(message, str):
        message = [{"type": "text", "text": message}]
    context = []
    if missed:
        context.append("This chat's conversation so far, which this session has not seen yet:\n\n" + missed)
    if now_text.strip():
        context.append(now_text.strip())
    came = _came_line(now_text)
    if came:
        context.append(came)
    if context:
        message = [{"type": "text", "text": "<rouh_context>\n" + "\n\n".join(context) + "\n</rouh_context>"}] \
            + list(message)
    said: list[str] = []
    names: dict[str, str] = {}
    spoken = {"buffer": ""}
    starting = {"id": "", "at": 0.0, "resuming": False}

    async def keep(got: dict, done: bool) -> None:
        last = await asyncio.to_thread(brain.memory.last_message_id, session_id) if done else None
        new = dict(record)
        if got.get("session"):
            new["session"] = str(got["session"])
        if done:
            new["applied"] = now_applied
            new.update(upto=int(last or 0), pid=int(got.get("pid") or 0), turns=int(record.get("turns") or 0) + 1,
                       at=time.time(), live=bool(got.get("live")), model=str(got.get("model") or opts["model"]))
        record.clear()
        record.update(new)
        await asyncio.to_thread(_put, who.org_id, who.user_id, RECORD + session_id, new)

    async def end_starting(ok: bool = True) -> None:
        if not starting["id"]:
            return
        took = time.monotonic() - starting["at"]
        await emit({"type": "tool_end", "id": starting["id"], "name": "Claude Code", "ok": ok,
                    "summary": (("Resumed" if starting["resuming"] else "Started") + f" in {took:.1f} s")
                    if ok else "could not start", "where": "claude_code"})
        starting["id"] = ""

    async def on_event(m: dict) -> None:
        k = m.get("k")
        if k == "starting":
            starting.update(id=f"cc-start-{int(time.time() * 1000)}", at=time.monotonic(),
                            resuming=bool(m.get("resuming")))
            what = "Resuming the Claude Code session" if m.get("resuming") else "Starting a Claude Code session"
            await emit({"type": "tool_start", "id": starting["id"], "name": "Claude Code", "input": "",
                        "what": what, "detail": str(m.get("session") or "")[:8], "where": "claude_code"})
        elif k == "text":
            await end_starting()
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
            name, call = str(m.get("name") or "tool"), str(m.get("id") or "")
            names[call] = name
            from . import worklabel

            bridge.saw_call(name, call)
            args = freechat._parse(m.get("input"))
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
            out = str(m.get("out") or "")
            full = names.get(call, "tool")
            own = full[len(MCP_PREFIX):] if full.startswith(MCP_PREFIX) else ""
            end = {"type": "tool_end", "id": call, "name": own or full, "ok": bool(m.get("ok")),
                   "summary": ("" if m.get("ok") else "failed: ") + (out.splitlines()[0][:120] if out.strip() else "done"),
                   "where": "rouh" if own else "claude_code"}
            if names.get(call) == "Bash":
                end["output"] = out
            await emit(end)
        elif k == "session":
            await end_starting()
            if m.get("session") and m.get("session") != record.get("session"):
                await keep({"session": m.get("session")}, False)
        elif k in ("limit", "lost"):
            note = ("Claude Code could not carry on this chat's earlier session, so this answer starts a fresh one."
                    if k == "lost" else "**Claude subscription:** " + str(m.get("text") or ""))
            note = ("" if not said or "".join(said).endswith("\n\n") else "\n\n") + note + "\n\n"
            said.append(note)
            await emit({"type": "assistant_delta", "text": note})

    if changed:
        # A change in Chat Options since the last answer: the session is carried on in a new process told the
        # new options (`one/claude_live.py`, the stamp), and the chat says so rather than changing in silence.
        line = f"cc-options-{int(time.time() * 1000)}"
        await emit({"type": "tool_start", "id": line, "name": "Chat Options", "input": "",
                    "what": "Chat Options changed", "detail": "; ".join(changed)[:200], "where": "claude_code"})
        await emit({"type": "tool_end", "id": line, "name": "Chat Options", "ok": True,
                    "summary": "Carried into the Claude Code session: " + "; ".join(changed),
                    "where": "claude_code"})
    if model_note:
        said.append(model_note + "\n\n")
        await emit({"type": "assistant_delta", "text": model_note + "\n\n"})
    bridge = Bridge(brain, session_id, emit, stop)
    _BRIDGES[session_id] = bridge
    client = OneClient(timeout=TURN_SECONDS + 120)
    asking = asyncio.ensure_future(client.stream(
        "claude_live", on_event, do="turn", chat=session_id, user=str(who.user_id), connection=connection,
        message=message, session=str(record.get("session") or ""), job=job,
        options={**{k: opts[k] for k in ("model", "effort", "where", "may", "browser")},
                 "tools": {"rouh": bool(reads.get("rouh_tools", True)), "llm": bool(reads.get("llm_tools", True))},
                 "stamp": stamp_of(now_applied), "tz": _zone_name()}, system=system,
        timeout=TURN_SECONDS))
    stopping = asyncio.ensure_future(stop.wait()) if stop is not None else None
    freechat._ANSWERING.add(session_id)
    try:
        waiting = {asking} | ({stopping} if stopping is not None else set())
        done, _ = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
        if asking not in done:
            # Stop: the connection closes, and the program interrupts the answer and keeps the session.
            asking.cancel()
            with contextlib.suppress(BaseException):
                await asking
            await end_starting(False)
            return await brain._abandon(session_id, said, said, emit, question.slot)
        try:
            got = asking.result()
        except (OneUnavailable, OneRefused) as exc:
            await end_starting(False)
            words = str(exc)
            log.warning("a chat's turn on Claude Code could not be answered: %s", words)
            if words.startswith("not-connected-rouh"):
                note = ("Rouh's Claude Code connection is not signed in, so this chat cannot be answered by Claude Code. "
                        "Sign it in under **Anatomy, Connections**, or turn on **Answer with API** in Chat Options "
                        "(Settings, beside the message box) to have it answered by the API.")
            elif words.startswith("not-connected"):
                note = ("Your Claude subscription is not connected, so this chat cannot be answered by Claude Code. "
                        "Connect it at /free, or turn on **Answer with API** in Chat Options (Settings, beside the "
                        "message box).")
            else:
                await emit({"type": "error", "fatal": False, "lasting": True,
                            "message": "Claude Code could not answer: " + words[:300]})
                text = "".join(said).strip()
                if text:
                    brain.memory.add_message(session_id, "assistant", [{"type": "text", "text": text}],
                                             root=question.slot.root, version=question.slot.version)
                return text
            return await _say(brain, session_id, question, emit, note)
    finally:
        freechat._ANSWERING.discard(session_id)
        if _BRIDGES.get(session_id) is bridge:
            _BRIDGES.pop(session_id, None)
        for task in (asking, stopping):
            if task is not None and not task.done():
                task.cancel()
    if on_sentence is not None and spoken["buffer"].strip():
        await on_sentence(spoken["buffer"].strip())
    text = "".join(said).strip() or str(got.get("text") or "").strip()
    landed = freechat.landed_words(got.get("landed"))
    if landed:
        landed = ("\n\n" if text else "") + landed
        text += landed
        await emit({"type": "assistant_delta", "text": landed})
    if got.get("error") and str(got["error"]).strip() not in text:
        error = ("\n\n" if text else "") + "**Claude Code stopped:** " + str(got["error"]).strip()
        text += error
        await emit({"type": "assistant_delta", "text": error})
    if text:
        brain.memory.add_message(session_id, "assistant", [{"type": "text", "text": text}],
                                 root=question.slot.root, version=question.slot.version)
    await keep(got, True)
    return await _done(emit, text, got, opts)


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
    brain.memory.add_message(session_id, "assistant", [{"type": "text", "text": note}],
                             root=question.slot.root, version=question.slot.version)
    await emit({"type": "assistant_delta", "text": note})
    return await _done(emit, note, {}, {"model": ""})


async def _done(emit, text: str, got: dict, opts: dict) -> str:
    from . import costs

    tokens = got.get("usage") or {}
    model = str(got.get("model") or opts.get("model") or "")
    usage = {"input": int(tokens.get("input_tokens") or 0), "output": int(tokens.get("output_tokens") or 0),
             "cache_read": 0, "cache_write": 0, "cache_write_1h": 0, "calls": [], "model": model,
             "plan": "claude_code", "list_usd": float(got.get("list_usd") or 0)}
    spent = costs.summarise(usage, "")
    spent.update(cost=0.0, priced=True, money=costs.money(0.0))
    if got:
        log.info("a chat's turn on Claude Code: %s, %s ms, process %s (%s), %s tool calls, $%.4f at list prices",
                 model, got.get("ms"), got.get("pid"), "live" if got.get("live") else
                 "resumed" if got.get("resumed") else "new", got.get("tools"), usage["list_usd"])
    await emit({"type": "assistant_done", "text": text, "usage": usage, "spent": spent})
    return text
