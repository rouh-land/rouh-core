"""The stretches of live context a turn's system prompt is put together from, each worked out by itself.

One function a stretch: the goals, the inboxes, the task's family, decisions and files, the page beside the chat,
the person's rules, the genes on offer, plain words, this Rouh's own name and the rest. Each gives its words, or ""
when it has nothing to say. `brain_system.SystemPrompt._system` puts them in their places, and Chat Options reads
some of them to say what a chat is told (`rouh/reading.py`).

And `chat_reads`, what this chat may use as the person set it, which decides which of them are told at all.
"""
from __future__ import annotations

import contextvars
import logging

from . import clock, heartbeat, keeping
from .config import PROVIDER_NAMES, provider_of

log = logging.getLogger("rouh.brain")

#: The goals part of this turn's first system prompt, worked out at the start of the turn beside
#: the router rather than after it (`Brain.run_turn`): {"chat": ..., "text": ...}, used once.
GOALS_EARLY: contextvars.ContextVar[dict | None] = contextvars.ContextVar("rouh_goals_early", default=None)


def _goals_block(chat_id: str = "") -> str:
    """The goals in a few lines, and the whole of this chat's own, or ""."""
    early = GOALS_EARLY.get()
    if early is not None and early.get("chat") == chat_id and "text" in early:
        # Once: a later round of the same turn reads them again, since a step
        # marked done in it changes them.
        return early.pop("text")
    try:
        from . import goals

        return goals.block(chat_id)
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("the goals could not be read for the prompt")
        return ""


def _inboxes_line() -> str:
    """Which inbox is whose, or "" where no Google connection is wired in."""
    from . import inboxes

    if not inboxes.ready():
        return ""
    return inboxes.prompt_line()


def _subtask_block(chat_id: str = "") -> str:
    """A subtask's parent as background, or a task's notes from its subtasks."""
    if not chat_id:
        return ""
    from . import subtasknotes

    return subtasknotes.prompt_block(chat_id)


def _decisions_block(chat_id: str = "", memory: bool = True) -> str:
    """A task's chat, a fork's included: the task's current decisions, whatever the message says
    (`rouh/task_decisions.py`). With Recall from memory off, from the task's record alone."""
    if not chat_id:
        return ""
    from . import task_decisions

    return task_decisions.block(chat_id, memory=memory)


def _fork_task_block(chat_id: str = "") -> str:
    """Which task a fork of a task's chat is part of, or ""."""
    if not chat_id:
        return ""
    from . import forks

    return forks.task_block(chat_id)


def chat_reads(chat_id: str) -> dict:
    """What this chat may use, as the person set it (`reading.switches`); everything on if it cannot be read."""
    try:
        from . import reading

        return reading.switches(chat_id)
    except Exception:  # noqa: BLE001 - a turn is never lost to its settings
        log.exception("what chat %s reads could not be read; everything is on", chat_id)
        return {"memory": True, "save": True, "rules": True, "tools": True, "rouh_tools": True, "llm_tools": True,
                "any_tools": True, "off": []}


def _reads_off_line(reads: dict) -> str:
    tools_off = not reads.get("any_tools", reads.get("tools", True))
    from . import reading

    # Memory is two switches since 1 December 2026 (`reading.SWITCH_KEYS`): Recall from memory and Save to
    # memory, each said by itself, so a chat that saves but does not recall is never told it cannot keep.
    off = [w for k, w in (("memory", reading.RECALL_OFF), ("save", "save to memory: " + reading.SAVE_OFF),
           ("rules", "the person's own rules, except those about permission, privacy and safety"))
           if not reads.get(k, reads.get("memory", True))]
    if tools_off:
        off.append("tools: you cannot call any in this chat, so answer from what you know and say so when a "
                   "tool would be needed")
    else:
        if not reads.get("rouh_tools", True):
            off.append("Rouh's own tools (mail, calendar, Drive, contacts, tasks, the screen, jobs and the rest): "
                       "you cannot call them here, so say so when one would be needed")
        if not reads.get("llm_tools", True):
            off.append("the web, code and pictures: you cannot search or read the web, run code or draw here")
    if not off:
        return ""
    return "The person has turned these off for this chat in Chat Options: " + "; ".join(off) + "."


def _reading_block(chat_id: str = "") -> str:
    """A task's chat: what it reads, as the person set it (`rouh/reading.py`)."""
    if not chat_id:
        return ""
    from . import reading

    return reading.block(chat_id)


def _page_block() -> str:
    """The page open beside the chat, for this turn (`rouh/page_in_chat.py`)."""
    from . import page_in_chat

    return page_in_chat.block()


def _general_summary_block(chat_id: str = "") -> str:
    """The running summary of the long chat that was General (`rouh/general_summary.py`), in every chat but
    an incognito one. Until 17 December 2026 it was told in General alone; General went that day
    (`conversations.GENERAL`) and every message started a chat of its own, so this is what keeps a new chat
    knowing the person and their recent work, as General did."""
    from . import general_summary, incognito
    from .conversations import GENERAL

    if chat_id and incognito.quiet(chat_id):
        return ""
    return general_summary.block(here=chat_id == GENERAL)


def _task_files_block(chat_id: str = "") -> str:
    """The files uploaded to this chat's task, or ""."""
    if not chat_id:
        return ""
    from . import objectindex

    return objectindex.files_block(chat_id)


def _rules_parts(memory, situation=None, *, locked_only: bool = False, off=frozenset(),
                 remembers: bool = True) -> list[tuple[str, dict]]:
    """The person's rules and words, each section with which rules it holds (`rules.prompt_parts`); the old
    facts when that fails. `locked_only`: only those about permission, privacy and safety (`reading.locked`);
    `off`, the rules turned off one by one in this chat; `remembers`, whether Memory is on."""
    try:
        from . import rules

        return rules.prompt_parts(memory.answering_chat() or "", situation, locked_only=locked_only,
                                  off=off, memory=remembers)
    except Exception:
        log.exception("the rules could not be read for the prompt; the old memory is said instead")
        if locked_only or not remembers:
            return []
        old = memory.facts_block(keeping.project_names()).strip("\n")
        return [(old, {"key": "rules:old-memory", "title": "The old memory",
                       "why": "the Rules page could not be read"})] if old else []


def _reply_parts(mode: str, situation=None, *, locked_only: bool = False, off=frozenset()) -> list[tuple[str, dict]]:
    """The person's rules for this turn's reply, written or spoken (`rules.reply_parts`)."""
    from . import rules

    return rules.reply_parts(mode, situation, locked_only=locked_only, off=off)


def _say_for(reads: dict):
    """How the owner's marks are filled in for a turn: their name, or with Memory off "the person", their
    name written out in a rule taken out too (`reading.anonymous`)."""
    from . import owner

    if reads.get("memory", True):
        return owner.say
    from . import reading

    return reading.anonymous


def _master_now():
    """The person's Master for this turn, with the defaults every Rouh starts with taken in
    (`ruledefaults.ensure`); None when it cannot be read, and the prompt is put together without rules."""
    try:
        from . import ruledefaults, rules

        ds = rules.master()
        ruledefaults.ensure(ds)
        return ds
    except Exception:  # noqa: BLE001 - a turn is never lost to its rules
        log.exception("Synapse Master could not be read for the rules")
        return None


def _plain(user_content) -> str:
    """The words of what the person said, whether a string or blocks."""
    if isinstance(user_content, str):
        return user_content
    return " ".join(str(b.get("text") or "") for b in user_content or []
                    if isinstance(b, dict) and b.get("type") == "text")


def _synapse_block(chat_id: str = "") -> str:
    """The open Synapse dataset, in its own chat, or ""."""
    if not chat_id:
        return ""
    try:
        from .synapse import chat as synapse_chat

        return synapse_chat.prompt_block(chat_id)
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("the Synapse dataset could not be read for the prompt")
        return ""


def _incubator_block(chat_id: str = "") -> str:
    """In the Incubator's own chat, what it is and what the list holds; "" in any other."""
    if not str(chat_id or "").startswith("incubator-"):
        return ""
    from . import incubator

    return incubator.prompt_block(chat_id)


def _robot_block(chat_id: str = "") -> str:
    """In the Robot chat, its rules: speak, and who may be speaking; "" in any other (`rouh/robotchat.py`)."""
    from . import robotchat

    return robotchat.prompt_block(chat_id)


def _gene_offers_block(chat: str) -> str:
    """Mutations' kept genes on offer (`rouh/evolution.py`), for a turn the person
    started: never a note of Rouh's own, an unattended turn, the heartbeat's or a mail's."""
    try:
        from . import evolution, mail_turn, protected
        from .tenancy import speaker

        if (heartbeat.held() or heartbeat.TURN_NOTE.get() or protected.UNATTENDED.get()
                or chat in heartbeat.CHATS or mail_turn.now() is not None):
            return ""
        who = speaker()
        return evolution.offers_block(who) if who is not None else ""
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("the genes on offer could not be put in the prompt")
        return ""


def _gene_drafts_line(chat: str) -> str:
    """May Rouh offer to draft a gene (`rouh/genedraft.py`): only when the person said so, and only in a
    turn they started."""
    try:
        from . import genedraft, mail_turn, protected
        from .tenancy import speaker

        if (heartbeat.held() or heartbeat.TURN_NOTE.get() or protected.UNATTENDED.get()
                or chat in heartbeat.CHATS or mail_turn.now() is not None):
            return ""
        return genedraft.prompt_line(speaker())
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("the genes on the fly line could not be put in the prompt")
        return ""


def _plain_words_block(chat: str, user_content, note: bool = False, keep: bool = True) -> str:
    """Plain words (`rouh/plain_words.py`): the rule for every turn, and the terms the person asked
    the meaning of. A term is kept only from a turn they started, never a note, the heartbeat's,
    an unattended turn or a mail's, and never from a chat with Save to memory off (`keep`)."""
    try:
        from . import mail_turn, plain_words, protected
        from .tenancy import speaker

        who = speaker()
        if keep and not (note or heartbeat.held() or heartbeat.TURN_NOTE.get() or protected.UNATTENDED.get()
                or chat in heartbeat.CHATS or mail_turn.now() is not None):
            plain_words.notice(who, _plain(user_content))
            # The owner's own confusions go on Trials' list of problems, from the same reading.
            from . import trials

            from . import lean

            if getattr(who, "is_admin", False) and lean.runs("tester_problems", str(getattr(who, "org_id", "") or "") or None):
                trials.owner_said(who, _plain(user_content), chat=chat)
        return plain_words.block(who)
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("plain words could not be put in the prompt")
        return ""


def _plain_words_rule() -> str:
    """Plain words' own rule, with none of the terms the person asked about (`plain_words.RULE`), or ""
    where plain words are off."""
    try:
        from . import plain_words
        from .tenancy import speaker

        who = speaker()
        return plain_words.RULE if who is not None and plain_words.on(getattr(who, "org_id", None)) else ""
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("plain words could not be put in the prompt")
        return ""


def _asked_again_block(chat: str, user_content) -> str:
    """A request the person keeps typing by hand, offered once as Clockwork work (`rouh/asked_again.py`):
    only in a turn they started, never a note, the heartbeat's, an unattended turn or a mail's."""
    try:
        from . import asked_again, mail_turn, protected
        from .tenancy import speaker

        if (heartbeat.held() or heartbeat.TURN_NOTE.get() or protected.UNATTENDED.get()
                or chat in heartbeat.CHATS or mail_turn.now() is not None):
            return ""
        return asked_again.for_turn(speaker(), _plain(user_content))
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("asked again could not be put in the prompt")
        return ""


def _meetings_block() -> str:
    """When to read a meeting with meeting_search and meeting_read, for a person who may read any, or ""."""
    try:
        from .synapse import meetings

        return meetings.prompt_line()
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("the meeting library's line could not be made for the prompt")
        return ""


def _own_mail() -> str:
    """This installation's own address, said in the prompt as a live value (`inbox.own`), and the others that
    reach the same inbox; "" when it has none."""
    from .inbox import own

    mine = own()
    if not mine:
        return ""
    others = mine[1:]
    return mine[0] + (f"; {', '.join(others)} {'reaches' if len(others) == 1 else 'reach'} the same inbox"
                      if others else "")


def _born_name(org: str) -> tuple[str, str] | None:
    """This Rouh's own name and the day it was born, for the rule that names it
    (`rouh/birth.py`), or None before its birth."""
    try:
        from datetime import datetime

        from . import birth

        row = birth.current(org)
        if row is None:
            return None
        day = datetime.fromtimestamp(row.born_at, clock.zone())
        return row.name, f"{day.day} {day.strftime('%B %Y')}"
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("the Rouh's own name could not be read for the prompt")
        return None


def _nickname_now(org: str) -> str:
    """The nickname the person this turn is for gave this Rouh, on top of "Rouh" (Rouh profile,
    `birth.set_human_names`), or "" when they gave none or the turn is nobody's."""
    try:
        from . import birth
        from .tenancy import speaker

        who = speaker()
        return birth.nickname(org, who.user_id) if who is not None and org else ""
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("the nickname this Rouh was given could not be read for the prompt")
        return ""


def _new_rouh(org: str) -> bool:
    """Whether the chat is to take the owner through the rest of setting up (`firstrun.guiding`)."""
    try:
        from .web import firstrun

        return firstrun.guiding(org)
    except Exception:  # noqa: BLE001
        log.exception("the first run could not be read for the prompt")
        return False


def _rouh_hosts() -> str:
    """This installation's own public addresses, for the built-in rule about links to Rouh
    (`config.public_host_list`)."""
    from .config import config

    hosts = config.public_host_list()
    return "".join(f"{h}, " for h in hosts[:-1]) + (f"{hosts[-1]} or " if hosts else "")


def _luna_names(model) -> dict:
    """The model answering when it is not Claude, for the built-in rule that says which: Luna, or
    any other of OpenAI's on the list (`config.OPENAI_CHOICES`), each of which answers through
    `rouh/luna.py`, or one of Google's or xAI's (`rouh/compat.py`), with whose it is."""
    from .config import LUNA, model_name

    model = model if isinstance(model, str) and model else LUNA
    name = model_name(model)
    return {"name": name, "model": "GPT-6 Luna" if model == LUNA else name,
            "company": PROVIDER_NAMES.get(provider_of(model), "")}
