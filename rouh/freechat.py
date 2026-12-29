"""Free Chat: a chat that looks like any other and is answered by a Claude Code session.

Petar, 3 December 2026: "I want to try something new. Can I have an experimental chat that doesn't use
API for messages but uses claude code run. i want users though to have the same interface as normal
chat, but behind it should run as a claude code session. we need a separate section for that. a link
should say "Free Chat" and we can put it all the way up next to the eye, demo feature in the navigation
until we confirm it works or not. basically we should be able to pass context, options etc."

What that is here:

- **A free chat is a chat.** Its messages, its tool lines, the composer, Stop and Escape, a reload in
  the middle of an answer: all of it is the ordinary chat's (`runtime.Turn`, `memory`), because only
  the turn is different. `Brain.run_turn` hands a free chat's turn here before it looks anything up
  or asks any model (`turn`), and `runtime.Turn.start` gives it its own model, so no router is asked.
- **Its turn is a Claude Code session.** The one program runs Claude Code in print mode on the
  worker's own Claude sign-in (`one/claude_chat.py`, the message ``claude_chat``), streaming every
  word and tool call back here, where they become the same ``assistant_delta``, ``tool_start`` and
  ``tool_end`` messages a normal turn sends. The first turn starts a session; its id is kept on the
  chat (`FreeChat.session`) and every later turn carries it on with ``--resume``, so it remembers,
  after a reload and on another device too. A session that cannot be carried on is started again
  once, and the chat says so.
- **Its options** (`OPTIONS`, the Options panel beside the box): the model and how hard it thinks
  (the person's Smart tier's Anthropic model and its standard level to begin with, as a chat on Smart),
  where it works (a folder of the chat's own, or the workspace), what it may do (read only, edit
  files, everything), a headless browser, whether it is told who the person is and Rouh's rules for
  agents (`context`), and the chat's own extra instructions. A change applies from the next message.
- **Kept apart.** Free chats are in no list of chats and no search (`hidden`, as an incognito chat is);
  they are listed only in their own section (`listing`, the strip's Free chats). Nothing of them is
  sent to the API: not titled by a model (titled from the first message instead), never summarised,
  no memory looked up.
- **Each person's own Claude subscription** (Petar, the same day: "I want other people to put their own
  subscriptions to use it for their purposes"). Every Rouh user's free chats run on their own Claude
  Code, signed in by them to their own subscription, in a folder of their own on the worker
  (`one/claude_chat.py`: ``CLAUDE_CONFIG_DIR``, no Anthropic key or token in its environment, no
  fallback to anybody else's sign-in). Signing in is Claude Code's own ``claude auth login``, shown to
  the person as Claude Code prints it (`account`, the strip's Connect); Rouh only asks it whether it is
  signed in, and never sees, keeps or passes on a Claude credential. A usage limit or "Third-party apps
  now draw from your extra usage" is said in the chat as Claude Code said it, and never tried again on
  another account. Only an administrator's free chats may work in the workspace (`may_use_workspace`):
  it is the organisation's, not each person's.
- **Rouh's own connection for its administrators** (Petar, the same afternoon: "I already have put my key and
  signed in. we are using the claude code for the code runs, that should be connected through the same
  thing"). An administrator signs Rouh's Claude Code in under Anatomy, Connections, for every code run
  (`improve_myself`, `delegate_task`, the one program's runs) and the Trials; their free chats run on that
  very connection, as the runs do (`connection_for`), and are never asked to connect again. Everybody
  else's run on their own subscription, as above.
- **An administrator's free chat is one of their jobs** (Petar, the same evening: "the free chat doesn't
  have access to everything. is it in another workspace? should have access to the same things, no?").
  It works in a checkout of the live workspace of its own, brought up to main before every message and
  landed after every answer through `land.sh`, as a run's is (`one/claude_chat.py`, `Checkout`), never in
  the worker's shared copy, which was eleven days behind; it starts with what a run starts with (the
  machine's MCP servers, Rouh's own tools among them, the workspace's settings, CLAUDE.md and skills,
  and the runs' permission mode); and Rouh knows it as a job of the owner's (`job_of`, `scope`), with
  the person's messages kept as their words for it (`his_word`), so `rouh-task`, `read_rouh_link` and
  every other tool of Rouh's answer it as they answer a run, Unrestricted when the owner's switch is.
  A new chat of theirs starts in the workspace allowed everything; one made before keeps its choices
  unless they were the old defaults (`options_of`).
- **A demo, behind one switch.** `ROUH_FREE_CHAT=0` in the installation's settings takes the link off
  and refuses the routes (`enabled`), until Petar says whether it stays.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import threading
import time

log = logging.getLogger("rouh.freechat")

TITLE = "New free chat"
#: How long one turn may take at most, in seconds.
TURN_SECONDS = 1800

#: The levels Claude Code's ``--effort`` takes, with the words the panel says.
EFFORTS = (("low", "Low"), ("medium", "Medium"), ("high", "High"), ("xhigh", "Extra high"), ("max", "Max"))
WHERE = (("own", "Its own folder", "An empty folder kept for this chat."),
         ("workspace", "The workspace", "Your tasks and notes, read and written."))
MAY = (("read", "Read only", "Reads and searches; changes nothing."),
       ("edit", "Edit files", "Also writes files in its folder."),
       ("all", "Everything", "Also runs commands, with no asking."))
#: The options a free chat keeps, and what each may be.
OPTIONS = ("model", "effort", "where", "may", "context", "browser", "extra")
#: Which version of the defaults a chat's options were made on: 2 since an administrator's free chat
#: starts in the workspace allowed everything (`options_of`).
VERSION = 2
#: What a free chat's id is prefixed with to be the id of the job its Claude Code session is
#: (`job_of`): what `ONE_RUN` says in its environment, and what Rouh's tools are asked for.
JOB_PREFIX = "free-"
EXTRA_MOST = 4000

_LOCK = threading.Lock()
_IDS: set[str] = set()
_LOADED = False


def enabled() -> bool:
    """Whether Free Chat is on in this installation (`ROUH_FREE_CHAT`, on unless it says 0)."""
    return os.environ.get("ROUH_FREE_CHAT", "1").strip().lower() not in ("0", "off", "false", "no")


# ---------------------------------------------------------------------------------------------
# Which chats are free chats
# ---------------------------------------------------------------------------------------------

def _load() -> None:
    """The free chats, read once. Never from the event loop, where Django refuses a query: there the
    set is whatever was read already (at the first look off the loop, and on every `start`)."""
    global _LOADED
    if _LOADED:
        return
    try:
        asyncio.get_running_loop()
        return
    except RuntimeError:
        pass
    from .models.freechat import FreeChat

    with _LOCK:
        if not _LOADED:
            try:
                _IDS.update(FreeChat.objects.values_list("chat_id", flat=True))
            except Exception:  # noqa: BLE001 - asked again next time
                log.debug("the free chats could not be read", exc_info=True)
                return
            _LOADED = True


def ids() -> set[str]:
    _load()
    return set(_IDS)


def is_free(chat_id: str | None) -> bool:
    """Whether this chat is a free chat, answered by Claude Code."""
    if not chat_id:
        return False
    _load()
    return chat_id in _IDS


def forget(chat_id: str) -> None:
    with _LOCK:
        _IDS.discard(chat_id)


# ---------------------------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------------------------

def models() -> list[dict]:
    """The models a free chat may be answered by: Anthropic's, which are the ones Claude Code runs."""
    from .config import ANTHROPIC_CHOICES

    return [{"id": mid, "name": name} for mid, name in ANTHROPIC_CHOICES]


def defaults(user_id: str | None = None) -> dict:
    """What a new free chat starts on: as a chat set to Smart, on the Smart tier's Anthropic model at
    its standard level, told who the person is; an administrator's in the workspace, allowed everything,
    as their runs are, and anybody else's in a folder of its own, allowed to edit files there. Where Claude
    Code is on an API key, the model is the one the Models page says (`rouh/claude_code_paid.py`)."""
    model = ""
    try:
        from . import chatkinds, claude_code_paid
        from .config import config, provider_of, ANTHROPIC

        if user_id and claude_code_paid.pays(connection_for(str(user_id))):
            # On an API key, paid per use: the model the Models page says (`claude_code_paid.model_for`).
            model = claude_code_paid.model_for(chatkinds.GENERAL, config)[0]
        model = model or chatkinds.tier_model(chatkinds.GENERAL, "smart", config) or ""
        if provider_of(model) != ANTHROPIC:
            model = ""
    except Exception:  # noqa: BLE001 - the first of the list then
        log.debug("the Smart tier's model could not be read", exc_info=True)
    known = [m["id"] for m in models()]
    if model not in known:
        model = known[0]
    effort = ""
    with contextlib.suppress(Exception):
        from . import modelstandard

        effort = modelstandard.effort(model) or ""
    if effort not in dict(EFFORTS):
        effort = "high"
    admin = bool(user_id) and may_use_workspace(str(user_id))
    return {"model": model, "effort": effort, "where": "workspace" if admin else "own",
            "may": "all" if admin else "edit", "context": True, "browser": False, "extra": "", "v": VERSION}


def clean(changes: dict, now: dict | None = None) -> dict:
    """These changes put onto these options, each checked. Anything unknown is left as it was."""
    out = dict(now or defaults())
    if not isinstance(changes, dict):
        return out
    if changes.get("model") in [m["id"] for m in models()]:
        out["model"] = changes["model"]
    if changes.get("effort") in dict(EFFORTS):
        out["effort"] = changes["effort"]
    if changes.get("where") in [w[0] for w in WHERE]:
        out["where"] = changes["where"]
    if changes.get("may") in [m[0] for m in MAY]:
        out["may"] = changes["may"]
    for key in ("context", "browser"):
        if isinstance(changes.get(key), bool):
            out[key] = changes[key]
    if isinstance(changes.get("extra"), str):
        out["extra"] = changes["extra"][:EXTRA_MOST]
    out["v"] = VERSION
    return out


def options_of(row) -> dict:
    """A chat's options, each checked. An administrator's chat made before `VERSION` 2 that was still on
    the old defaults (its own folder, editing files) is on the new ones: the workspace, allowed everything."""
    raw = row.options if row is not None and isinstance(row.options, dict) else {}
    user = str(row.user_id) if row is not None else None
    out = clean(raw, defaults(user))
    if row is not None and int(raw.get("v") or 1) < VERSION and raw.get("where", "own") == "own" \
            and raw.get("may", "edit") == "edit" and may_use_workspace(user or ""):
        out["where"], out["may"] = "workspace", "all"
    return out


# ---------------------------------------------------------------------------------------------
# The rows
# ---------------------------------------------------------------------------------------------

def _row(chat_id: str):
    from .models.freechat import FreeChat

    return FreeChat.objects.filter(chat_id=chat_id).first()


def start(org_id: str, user_id: str) -> str:
    """A new free chat for this person, and its id."""
    from . import conversations
    from .models.freechat import FreeChat

    # Made loose, not as one of General's (`conversations.new_chat`, `fork`): a free chat belongs to
    # its own section and to no other chat.
    chat_id = conversations.new_chat(TITLE, fork=True)
    now = time.time()
    FreeChat.objects.create(chat_id=chat_id, org_id=org_id, user_id=user_id, options=defaults(user_id),
                            created_at=now, last_at=now)
    _load()
    with _LOCK:
        _IDS.add(chat_id)
    log.info("a free chat was started: %s", chat_id)
    return chat_id


def listing(org_id: str, user_id: str, limit: int = 200) -> list[dict]:
    """This person's free chats, newest first: id, title, when last used, and whether it has a session.

    With what Metabolism's Chats tab draws of each (Petar, 3 December 2026: "I don't see this claude code in
    metabolism ... add another category "Chats""): the Claude Code session's id, the model it answers with
    (the one Claude Code last named, else the chat's option), how hard it thinks, how many turns it has
    answered, and when it was started. Whether one is answering this instant is the page's own, from the
    chats it is told are being answered (`runtime._answering`)."""
    from .models.freechat import FreeChat
    from .models.objects import Chat

    rows = list(FreeChat.objects.filter(org_id=org_id, user_id=user_id).order_by("-last_at")[:limit])
    titles = dict(Chat.objects.filter(id__in=[r.chat_id for r in rows]).values_list("id", "title"))
    names = {m["id"]: m["name"] for m in models()}
    base = defaults(user_id) if rows else {}
    out = []
    for r in rows:
        if r.chat_id not in titles:
            continue        # its chat was deleted
        opts = clean(r.options if isinstance(r.options, dict) else {}, base)
        model = r.model or opts["model"]
        out.append({"id": r.chat_id, "title": titles.get(r.chat_id) or TITLE, "at": r.last_at,
                    "session": bool(r.session), "session_id": r.session or "", "model": model,
                    "model_name": names.get(model) or names.get(opts["model"]) or model,
                    "effort": opts["effort"], "turns": r.turns, "created": r.created_at})
    return out


def latest(org_id: str, user_id: str) -> str:
    got = listing(org_id, user_id, limit=1)
    return got[0]["id"] if got else ""


def view(org_id: str, user_id: str, chat_id: str) -> dict | None:
    """What the page draws for one free chat: its options, its session, and the choices there are."""
    from .models.freechat import FreeChat

    row = FreeChat.objects.filter(chat_id=chat_id, org_id=org_id, user_id=user_id).first()
    if row is None:
        return None
    from .models.objects import Chat

    title = Chat.objects.filter(id=chat_id).values_list("title", flat=True).first() or TITLE
    opts = options_of(row)
    workspace = may_use_workspace(user_id)
    if not workspace:
        opts["where"] = "own"
    return {"chat": chat_id, "title": title, "options": opts, "session": row.session or "",
            "model_used": row.model or "", "turns": row.turns,
            "choices": {"models": models(), "efforts": [{"id": k, "name": n} for k, n in EFFORTS],
                        "where": [{"id": k, "name": n, "hint": h} for k, n, h in WHERE if workspace or k == "own"],
                        "may": [{"id": k, "name": n, "hint": h} for k, n, h in MAY]},
            "defaults": defaults(user_id)}


def change(org_id: str, user_id: str, chat_id: str, changes: dict) -> dict | None:
    """Options changed from the panel, or the session started again (``fresh``)."""
    from .models.freechat import FreeChat

    row = FreeChat.objects.filter(chat_id=chat_id, org_id=org_id, user_id=user_id).first()
    if row is None:
        return None
    if changes.get("fresh"):
        row.session = ""
    if changes.get("reset"):
        row.options = defaults(user_id)
    else:
        row.options = clean(changes, options_of(row))
    row.save(update_fields=["session", "options"])
    return view(org_id, user_id, chat_id)


def may_use_workspace(user_id: str) -> bool:
    """Whether this person's free chats may work in the workspace: only an administrator's."""
    with contextlib.suppress(Exception):
        from .runtime import tenancy

        who = tenancy.identity_of(str(user_id))
        return bool(who is not None and who.is_admin)
    return False


def connection_for(user_id: str) -> str:
    """Which Claude Code connection this person's free chats run on: Rouh's own (Anatomy, Connections, which
    only an administrator signs in and which the code runs use) for an administrator, their own otherwise."""
    return "rouh" if may_use_workspace(user_id) else "own"


# ---------------------------------------------------------------------------------------------
# An administrator's free chat as one of their jobs
# ---------------------------------------------------------------------------------------------

#: The free chats whose turn is being answered now, by chat id: their job is live only then
#: (`unrestricted._live`).
_ANSWERING: set[str] = set()


def job_of(chat_id: str) -> str:
    """The job a free chat's Claude Code session is, as Rouh's tools know it (`ONE_RUN`)."""
    return JOB_PREFIX + str(chat_id or "")


def chat_of(job_id: str) -> str:
    """The free chat a job id names, or an ordinary chat answered by Claude Code (`rouh/claude_code_chats.py`,
    whose job ids are its own), or "" when it names none."""
    job_id = str(job_id or "").strip()
    if job_id.startswith(JOB_PREFIX + "chat-"):
        return job_id[len(JOB_PREFIX):]
    from . import claude_code_chats

    return claude_code_chats.chat_of(job_id)


def answering(chat_id: str) -> bool:
    return chat_id in _ANSWERING


def scope(job_id: str):
    """(the free chat's row, the identity it works for) when this job id is an administrator's free chat,
    else None: only those run on Rouh's own connection with Rouh's tools, as a job of theirs. Sync."""
    chat = chat_of(job_id)
    if not chat:
        return None
    if not str(job_id).startswith(JOB_PREFIX):
        from . import claude_code_chats

        return claude_code_chats.scope(job_id)
    row = _row(chat)
    if row is None or not may_use_workspace(str(row.user_id)):
        return None
    from .runtime import tenancy

    who = tenancy.identity_of(str(row.user_id))
    return (row, who) if who is not None else None


def _keep_words(job: str, row, content) -> None:
    """The person's message, kept as their own words for this chat's job (`his_word.SAID`), so what it
    does for them is judged on what they asked, as a run's calls are. Sync."""
    from . import his_word
    from .runtime import tenancy

    words = _all_words(content)
    if words:
        his_word.keep(job, [(words, his_word.SAID, "")], tenancy.identity_of(str(row.user_id)))


def _all_words(content) -> str:
    if isinstance(content, str):
        return content.strip()
    return "\n".join(str(b.get("text") or "") for b in content or []
                     if isinstance(b, dict) and b.get("type") == "text").strip()


async def account(user_id: str, do: str = "status", line: str = "") -> dict:
    """This person's own Claude subscription, through the one program (`one/claude_chat.py` `Account`).
    `line` is what they typed at Claude Code's prompt: passed on to it and to nothing else, never kept or
    logged here."""
    from .one_client import OneClient, OneRefused, OneUnavailable

    try:
        connection = await asyncio.to_thread(connection_for, str(user_id))
        got = await OneClient(timeout=150).ask("claude_account", user=str(user_id), do=do, line=line,
                                               connection=connection)
        if do == "logout" and connection == "own":
            # Signed out: their chats' live Claude Code sessions end now, never answering on for twenty minutes
            # (gap 14 of task 216). The next message finds the sign-in gone and says how to connect again.
            with contextlib.suppress(Exception):
                await OneClient(timeout=30).ask("claude_live", do="close", user=str(user_id), now=True,
                                                why="the person signed out")
        return got
    except OneUnavailable as exc:
        return {"connected": False, "unavailable": True, "why": str(exc)}
    except OneRefused as exc:
        return {"connected": False, "why": str(exc)}


def model_of(chat_id: str) -> str:
    """The model this free chat answers with, or "" when it is not a free chat. Its turn's model, so
    the turn needs no router (`runtime.Turn.start`)."""
    if not is_free(chat_id):
        return ""
    row = _row(chat_id)
    return options_of(row)["model"] if row is not None else ""


#: What a session run on Rouh's own connection reaches, said to a free chat and to a chat answered by
#: Claude Code (`claude_code_chats.system_for`).
REACHES = (
    "Rouh's commands are on your PATH and answer without asking: `rouh-task` (a task's status, summary and "
    "meta), `rouh-files`, and `rouh objecttree` to make or move a task or a step. Rouh's own tools are your "
    "`mcp__rouh__*` tools, run by Rouh with its own logins: mail, calendar, Drive, contacts, Slack, meetings, "
    "memory, and `read_rouh_link`, which reads any of Rouh's own pages (a rouh.is task, step, chat or card "
    "link) as the signed-in person, so never open those in a browser, where they ask for a login. "
    "A call that sends, shares, pays or deletes is ruled on by Rouh against what the person asked here; "
    "anything waiting for their yes comes back pending, and you carry on.")
#: What an administrator's free chat is told about where it works and what it has, as a run is told its
#: brief's "How this run works" (`one/agents.py`): kept short, because the chat's own words come first.
AS_A_JOB = "You work as one of the person's own jobs, with everything a job of theirs has. {where}" + REACHES
WORKSPACE_WHERE = (
    "Your working folder is your own checkout of the person's live workspace, brought up to its main "
    "before each of their messages, so it holds every task and step there is now. Read and change it as a "
    "job does, following its AGENTS.md. Whatever you change in it is committed and landed on the live "
    "workspace after your answer, the way a job's work is, so commit as you go with a message that says "
    "what changed, and never push yourself. ")


def context(row, opts: dict) -> str:
    """What is added to Claude Code's system prompt for this chat."""
    parts = ["You are answering in Rouh's Free Chat: a chat in Rouh, the person's assistant, whose answers come "
             "from this Claude Code session. Write as you would in a chat: plain words, Markdown when it helps."]
    # The chat's own instructions first, where nothing long can bury them: they are what the person set for
    # this chat, and they win over everything after them.
    if str(opts.get("extra") or "").strip():
        parts.append("The person's own instructions for this chat, which come before anything below:\n"
                     + str(opts["extra"]).strip())
    if row is not None and connection_for(str(row.user_id)) == "rouh":
        parts.append(AS_A_JOB.format(where=WORKSPACE_WHERE if opts.get("where") == "workspace" else
                                     "Your working folder is this chat's own; the workspace is the person's "
                                     "other choice under Options. "))
    if opts.get("context"):
        with contextlib.suppress(Exception):
            from . import clock, owner

            who = owner.of(row.user_id) if row is not None else None
            if who is not None:
                name = who.full_name or who.name
                parts.append(f"The person you are talking to is {name}" + (f", of {who.company}" if who.company else "")
                             + ".")
            now = clock.now()
            parts.append(f"It is {now.strftime('%A %d %B %Y, %H:%M')} ({now.tzname() or 'local time'}) for them.")
        with contextlib.suppress(Exception):
            from . import agent_instructions

            rules = agent_instructions.assemble(row.org_id if row is not None else "")
            if rules.strip():
                parts.append("Rouh's standing rules for the agents it starts follow. In this chat they apply where the "
                             "person asks for the kind of work they cover; a question or a conversation is answered as one.\n\n"
                             + rules.strip())
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------------------------
# A turn
# ---------------------------------------------------------------------------------------------

def _first_words(content) -> str:
    if isinstance(content, str):
        text = content
    else:
        text = " ".join(str(b.get("text") or "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")
    words = " ".join(text.split())
    if len(words) > 52:
        words = words[:51].rsplit(" ", 1)[0] + "…"
    return words


def _name_it(chat_id: str, content) -> None:
    """A free chat is named after its first message, by nobody: no model is asked (`Namer` leaves it). Only
    while it still has the name it was made with, so a name the person gave it stays."""
    from . import conversations
    from .models.objects import Chat

    words = _first_words(content)
    if not words:
        return
    title = Chat.objects.filter(id=chat_id).values_list("title", flat=True).first() or ""
    if title.strip() and not title.strip().endswith(TITLE):
        return
    conversations.rename(chat_id, words)


def _parse(text):
    if not isinstance(text, str):
        return text
    with contextlib.suppress(ValueError):
        return json.loads(text)
    return text


def landed_words(got, again: str = "It is merged and tried again after your next message.") -> str:
    """One line on what a turn in the workspace changed there (`one/claude_chat.py` `Checkout.land`), or ""
    when it changed nothing. ``again`` says when work that is not live is tried again."""
    if not isinstance(got, dict) or not got:
        return ""
    if got.get("landed"):
        sha = str(got.get("sha") or "")[:8]
        files = got.get("files") or []
        what = f"{len(files)} file{'' if len(files) == 1 else 's'}" if files else "its changes"
        if got.get("deployed") is False:
            log.warning("a chat's work is on main and not live: %s", got.get("deploy_reason") or got.get("reason"))
            return (f"**Not live yet.** The change to {named(files)} is saved, but the last step, showing it on the live "
                    "workspace, did not work. You need do nothing: Rouh tries that step again by itself.")
        return f"_Saved {what} to the live workspace ({sha})._"
    if got.get("reason") in ("", None, "nothing new to land"):
        return ""
    # Bold and first, in plain words: until 21 December 2026 this was one grey line in the landing's own words
    # ("Claude Code is not on this machine for this user", "land/pre/..."), under an answer that said it was done.
    return (f"**Not live yet.** The change to {named(got.get('files'))} is safe in this chat, but {not_live_why(got)}. "
            f"You need do nothing. {again}")


def named(files) -> str:
    """Changed files as a person knows them: a page by its folder, at most two, then how many more."""
    out: list[str] = []
    for f in files or []:
        parts = str(f).split("/")
        name = f"the page in {parts[-2]}" if parts[-1] == "index.html" and len(parts) > 1 else parts[-1]
        if name not in out:
            out.append(name)
    if not out:
        return "the workspace"
    more = len(out) - 2
    return " and ".join(out[:2]) if more <= 0 else f"{', '.join(out[:2])} and {more} more"


def not_live_why(got: dict) -> str:
    """Why a chat's work is not on the live workspace, in the person's words."""
    if got.get("clash"):
        return ("something else changed the same place first, and the two could not be put together just now")
    why = str(got.get("reason") or "it did not say why").split(" This is a technical failure")[0].strip().rstrip(".")
    return f"it could not be put on the live workspace ({why[:200]})"


async def turn(brain, session_id: str, question, user_content, emit, stop) -> str:
    """One turn of a free chat, answered by its Claude Code session (module docstring). What
    `Brain._turn` is for a chat on the API."""
    from . import turn_reach

    if turn_reach.somebody_elses():
        # Held here as well as where the engine is chosen: this session reaches every file and a shell.
        raise RuntimeError("A message from somebody else is never answered by the owner's Claude Code session.")
    from . import attachments, costs, plan_lines, runtime, worklabel
    from .one_client import OneClient, OneRefused, OneUnavailable

    row = await asyncio.to_thread(_row, session_id)
    opts = options_of(row)
    if row is None:
        raise RuntimeError("This free chat has no owner any more.")
    if opts["where"] == "workspace" and not await asyncio.to_thread(may_use_workspace, row.user_id):
        opts["where"] = "own"
    connection = await asyncio.to_thread(connection_for, row.user_id)
    # On an API key an answer is paid per use: held by the spending limit and counted (`rouh/claude_code_paid.py`).
    from . import claude_code_chats, claude_code_paid

    await claude_code_chats.know_connection()
    meter = claude_code_paid.Meter(row, opts["model"], session_id)
    if claude_code_paid.pays(connection):
        refused = await claude_code_paid.refusal(row)
        if refused:
            question.write()
            await claude_code_paid.say_refused(emit, refused)
            return ""
    # An administrator's chat is one of their jobs (module docstring): its id is the job's, and what they
    # asked is kept as their words for it before anything is done for it.
    job = job_of(session_id) if connection == "rouh" else ""
    if job:
        with contextlib.suppress(Exception):
            await asyncio.to_thread(_keep_words, job, row, user_content)
    question.write()
    with contextlib.suppress(Exception):
        await asyncio.to_thread(_name_it, session_id, user_content)
        await runtime.announce_chats()
    message = attachments.hydrate([{"role": "user", "content": user_content}], brain.files)[0]["content"]
    system = await asyncio.to_thread(context, row, opts)
    said: list[str] = []
    names: dict[str, str] = {}
    ended_calls: set[str] = set()

    async def keep_session(session: str) -> None:
        if session and row is not None and session != row.session:
            row.session = session
            await asyncio.to_thread(row.save, update_fields=["session"])

    async def on_event(m: dict) -> None:
        k = m.get("k")
        if k == "text":
            said.append(str(m.get("text") or ""))
            await emit({"type": "assistant_delta", "text": str(m.get("text") or "")})
        elif k == "tool":
            name, call = str(m.get("name") or "tool"), str(m.get("id") or "")
            names[call] = name
            args = _parse(m.get("input"))
            step = worklabel.describe_step(name, args if isinstance(args, dict) else {})
            shown = {"command": args["command"]} if isinstance(args, dict) and name == "Bash" and "command" in args \
                else args
            await emit({"type": "tool_start", "id": call, "name": name,
                        "input": json.dumps(shown, ensure_ascii=False)[:400] if not isinstance(shown, str) else shown,
                        "what": step.get("what") or name, "detail": step.get("detail") or "", "where": "claude_code"})
        elif k == "tool_done":
            call = str(m.get("id") or "")
            ended_calls.add(call)
            out = str(m.get("out") or "")
            end = {"type": "tool_end", "id": call, "name": names.get(call, "tool"), "ok": bool(m.get("ok")),
                   "summary": ("" if m.get("ok") else "failed: ") + (out.splitlines()[0][:120] if out.strip() else "done"),
                   "where": "claude_code"}
            if names.get(call) == "Bash":
                end["output"] = out
            await emit(end)
        elif k == "cost":
            await meter.heard(m)
        elif k == "session":
            await keep_session(str(m.get("session") or ""))
        elif k == "limit":
            # The person's subscription is limited, or Claude Code is trying again: in the answer, plainly.
            note = ("" if not said or "".join(said).endswith("\n\n") else "\n\n") + "**Claude subscription:** " \
                + str(m.get("text") or "") + "\n\n"
            said.append(note)
            await emit({"type": "assistant_delta", "text": note})
        elif k == "busy":
            # The model busy and Claude Code trying again by itself: one plain line, once a turn (task 232, R3).
            note = ("" if not said or "".join(said).endswith("\n\n") else "\n\n") + "*" + str(m.get("text") or "") + "*\n\n"
            said.append(note)
            await emit({"type": "assistant_delta", "text": note})
        elif k == "merging":
            from .claude_code_chats import merging_line

            for line in merging_line():
                await emit(line)
        elif k == "lost":
            note = ("The earlier session could not be carried on, so this answer starts a fresh one: it does not "
                    "remember the messages above.\n\n")
            said.append(note)
            await emit({"type": "assistant_delta", "text": note})

    client = OneClient(timeout=TURN_SECONDS + 60)
    asking = asyncio.ensure_future(client.stream(
        "claude_chat", on_event, chat=session_id, user=row.user_id, connection=connection, message=message,
        session=(row.session if row else "") or "", job=job,
        options={k: opts[k] for k in ("model", "effort", "where", "may", "browser")}, system=system,
        timeout=TURN_SECONDS))
    stopping = asyncio.ensure_future(stop.wait()) if stop is not None else None
    full = asyncio.ensure_future(meter.limit.wait())
    _ANSWERING.add(session_id)
    try:
        waiting = {asking, full} | ({stopping} if stopping is not None else set())
        done, _ = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
        if asking not in done and full in done and (stopping is None or stopping not in done):
            # The spending limit, reached part of the way: what it wrote stays, and the chat says why it stopped.
            asking.cancel()
            with contextlib.suppress(BaseException):
                await asking
            await claude_code_paid.end_calls(emit, names, ended_calls)
            note = ("\n\n" if said else "") + claude_code_paid.STOPPED
            await emit({"type": "assistant_delta", "text": note})
            text = "".join(said).strip() + note
            brain.memory.add_message(session_id, "assistant", plan_lines.blocks(text),
                                     root=question.slot.root, version=question.slot.version)
            await claude_code_chats._done(brain, session_id, emit, text, {}, opts)
            await claude_code_paid.say_refused(emit, meter.stopped)
            return text
        if asking not in done:
            # Stopped: the connection closes, and the program ends the session's process with it.
            asking.cancel()
            with contextlib.suppress(BaseException):
                await asking
            return await brain._abandon(session_id, said, said, emit, question.slot)
        try:
            got = asking.result()
        except (OneUnavailable, OneRefused) as exc:
            words = str(exc)
            log.warning("a free chat's turn could not be answered: %s", words)
            if words.startswith("not-connected-rouh"):
                note = ("Rouh's Claude Code connection is not signed in, so neither Free Chat nor the code runs can "
                        "use it. Sign it in under **Anatomy, Connections**, then send this again.")
                said.append(note)
                await emit({"type": "assistant_delta", "text": note})
                brain.memory.add_message(session_id, "assistant", [{"type": "text", "text": note}],
                                         root=question.slot.root, version=question.slot.version)
                usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "cache_write_1h": 0,
                         "calls": [], "model": ""}
                spent = costs.summarise(usage, "")
                spent.update(cost=0.0, priced=True, money=costs.money(0.0))
                await emit({"type": "assistant_done", "text": note, "usage": usage, "spent": spent})
                return note
            if words.startswith("not-connected"):
                # Their own Claude Code is not signed in: said in the chat, with where to connect it.
                why = words.split("Free Chat.", 1)[1].strip() if "Free Chat." in words else ""
                note = ("Connect your Claude subscription to use Free Chat: press **Connect** beside Claude Code "
                        "at the top of this chat. Free Chat runs on your own Claude subscription, never anybody "
                        "else's." + (" " + why if why else ""))
                said.append(note)
                await emit({"type": "assistant_delta", "text": note})
                brain.memory.add_message(session_id, "assistant", [{"type": "text", "text": note}],
                                         root=question.slot.root, version=question.slot.version)
                usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "cache_write_1h": 0,
                         "calls": [], "model": ""}
                spent = costs.summarise(usage, "")
                spent.update(cost=0.0, priced=True, money=costs.money(0.0))
                await emit({"type": "assistant_done", "text": note, "usage": usage, "spent": spent})
                return note
            from .claude_code_chats import could_not_answer

            from . import error_details

            await emit({"type": "error", "fatal": False, "lasting": True, "message": could_not_answer(words),
                        "details": error_details.of_text(words, service="Claude Code", where="Free Chat answer")})
            text = "".join(said).strip()
            if text:
                brain.memory.add_message(session_id, "assistant", plan_lines.blocks(text),
                                         root=question.slot.root, version=question.slot.version)
            return text
    finally:
        _ANSWERING.discard(session_id)
        for task in (asking, stopping, full):
            if task is not None and not task.done():
                task.cancel()
        if not asking.done() or asking.cancelled() or asking.exception() is not None:
            # Stopped or failed: what its calls cost is counted all the same.
            with contextlib.suppress(BaseException):
                await asyncio.shield(meter.write(status="stopped", text="".join(said)))
    await keep_session(str(got.get("session") or ""))
    text = "".join(said).strip() or str(got.get("text") or "").strip()
    landed = landed_words(got.get("landed"))
    if landed:
        # What it changed in the workspace and whether that is live, as a job's report says it.
        landed = ("\n\n" if text else "") + landed
        text += landed
        await emit({"type": "assistant_delta", "text": landed})
    from . import plain_failure

    if got.get("error") and str(got["error"]).strip() not in text:
        # A usage limit, a 429, "Third-party apps now draw from your extra usage": as Claude Code said it,
        # after whatever was written before it, and never tried again on another account.
        error = ("\n\n" if text else "") + "**Claude Code stopped:** " + plain_failure.words(str(got["error"]).strip())
        text += error
        await emit({"type": "assistant_delta", "text": error})
    if text:
        brain.memory.add_message(session_id, "assistant", plan_lines.blocks(text),
                                 root=question.slot.root, version=question.slot.version)
    model = str(got.get("model") or opts["model"])
    with contextlib.suppress(Exception):
        from .models.freechat import FreeChat

        await asyncio.to_thread(lambda: FreeChat.objects.filter(chat_id=session_id).update(
            model=model, turns=(row.turns + 1) if row else 1, last_at=time.time()))
    tokens = got.get("usage") or {}
    usage = {"input": int(tokens.get("input_tokens") or 0), "output": int(tokens.get("output_tokens") or 0),
             "cache_read": 0, "cache_write": 0, "cache_write_1h": 0, "calls": [], "model": model,
             "plan": "claude_code", "list_usd": float(got.get("list_usd") or 0)}
    paid = await meter.write(got=got, effort=opts["effort"], text=text)
    if paid:
        usage.update(input=int(tokens.get("fresh_input") or 0), cache_read=int(tokens.get("cache_read") or 0),
                     cache_write=int(tokens.get("cache_write") or 0))
        usage.pop("plan", None)
    spent = costs.summarise(usage, "")
    spent.update(cost=paid, priced=True, money=costs.money(paid))
    if paid:
        with contextlib.suppress(Exception):
            await asyncio.to_thread(brain.memory.note_spend, session_id, spent)
    log.info("a free chat's turn on Claude Code: %s, %s ms, %s tool calls, $%.4f at list prices%s",
             model, got.get("ms"), got.get("tools"), usage["list_usd"], "" if paid else ", on the plan")
    await emit({"type": "assistant_done", "text": text, "usage": usage, "spent": spent})
    return text
