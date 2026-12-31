"""What a chat's Claude Code session is told besides the conversation, and the sentences the chat says of it.

The top of its system prompt (`PREFACE`, `NO_TOOLS`, `system_for`) and the rest of it (`_system_now`), how a message
came (`_came_line`) and what was asked before (`_asked`); and, in the chat, a failure (`could_not_answer`), a merge
(`merging_line`) and a shortening (`compacted_words`).
"""
from __future__ import annotations

import asyncio
import logging
import re
import time

from . import plain_failure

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


def system_for(connection: str, opts: dict) -> str:
    """The top of a chat's session's system prompt: Rouh's tools and which tool wins, for an administrator's
    chat, which reaches them; for anybody else's, that they are not there (`NO_TOOLS`)."""
    from . import freechat

    if connection != "rouh":
        return PREFACE_HEAD + NO_TOOLS
    return PREFACE + "\n\n" + (LIVE_WORKSPACE_WHERE if opts.get("where") == "workspace" else "") + freechat.REACHES
