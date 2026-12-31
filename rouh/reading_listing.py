"""The full list of what a chat can be told (`rouh/reading.py`): every rule, live context and tool, one by one.

Each rule with the switch it follows and whether it is told (`rules_listing`), each piece of live context
with what it says now (`context_listing`), and every tool by its side (`tool_sides`).
"""
from __future__ import annotations

import logging

from .reading_request import _kept
from .reading_rules import (
    CONTEXT, KEEPING_RULES, MEMORY_TOOLS, _told_with, anonymous, context_told, keeping_text, memory_tools_off,
    rule_item, rule_told, source_of)
from .reading_settings import _reads_of, settings
from .reading_strip import strip
from .reading_tasks import task_of

log = logging.getLogger("rouh.reading")


def _master_for(who=None):
    from . import rules as rules_mod

    uid, org = (str(getattr(who, "user_id", "") or ""), str(getattr(who, "org_id", "") or "")) if who else ("", "")
    ds = rules_mod.master(uid, org) if uid and org else rules_mod.master()
    if ds:
        from . import ruledefaults

        # The defaults every Rouh starts with, taken in as a turn or the Rules page would (`ensure`).
        ruledefaults.ensure(ds)
    return ds


def rules_listing(chat_id: str, who=None, s: dict | None = None) -> list[dict]:
    """Every rule a turn of this chat can be told, for Chat Options and its full list: each with its whole
    text as the model is told it, the switch it follows (`source`), whether it is locked on, whether it is
    told with these settings (`on`), whether the person turned it off by itself (`off`), the tools it goes
    with, and when it is told only in some turns."""
    from . import owner, prompting, rules as rules_mod

    try:
        ds = _master_for(who)
        every = [r for r in rules_mod.rules(ds) if rules_mod.in_chat(r)] if ds else []
    except Exception:  # noqa: BLE001 - the panel says nothing rather than break
        log.exception("the rules could not be listed for the panel")
        return []
    s = s or settings(chat_id, who)
    reads = _reads_of(s)
    off = set(s["off"])
    out = []
    for r in every:
        src = source_of(r)
        text = owner.say(r["text"], who) if reads["memory"] else anonymous(r["text"], who)
        if str(r.get("key") or "") in KEEPING_RULES and r.get("place"):
            # As the turn is told it: naming only the memory tools this chat has (`keeping_text`).
            text = keeping_text(text, MEMORY_TOOLS - memory_tools_off(reads))
        when = prompting.situation_words(r.get("when") or {})
        out.append({"id": rule_item(r), "title": r.get("title") or rules_mod._title_of(r["text"]), "text": text,
                    "source": src, "locked": src in ("safety", "builtin"), "own": src == "rules",
                    "on": rule_told(r, reads), "off": rule_item(r) in off,
                    "with": _told_with(r),
                    "when": ("only when " + "; ".join(when)) if when else "",
                    "fills": prompting.value_words(prompting.placeholders(r["text"])) if r.get("fills") else "",
                    "reply": r.get("mode") or ""})
    order = {"builtin": 0, "safety": 1, "memory": 2, "rules": 3, "tools": 4}
    out.sort(key=lambda x: (order.get(x["source"], 9), x["title"].lower()))
    return out


def context_listing(chat_id: str, who=None, s: dict | None = None, line: str | None = None) -> list[dict]:
    """The live context a turn of this chat can be told, beside the rules: each with what it says now when
    there is something to say, else what it holds. `line` is the strip's line when the caller has it, so the
    task's material is not read a second time for it."""
    s = s or settings(chat_id, who)
    reads = _reads_of(s)
    now = _context_now(chat_id, who, line)
    out = []
    for key, title, src, what in CONTEXT:
        said = now.get(key, "")
        if key in ("general-summary", "task", "page") and not said:
            continue   # not part of this chat at all
        out.append({"id": "ctx:" + key, "title": title, "source": src, "locked": src == "chat",
                    "on": context_told(key, reads), "off": ("ctx:" + key) in set(s["off"]),
                    "text": said or what, "live": bool(said), "what": what})
    return out


#: What each piece of live context said for Chat Options, by (its key, the chat, the person): (when, the words).
_NOW: dict[tuple, tuple[float, str]] = {}
#: How long it is trusted, in seconds.
NOW_FRESH = 20.0


def _context_now(chat_id: str, who=None, line: str | None = None) -> dict:
    """What each piece of live context says for this chat now, where it can be read without a turn."""
    from . import brain
    from .tenancy import speaking

    import time

    out: dict[str, str] = {}
    person = str(getattr(who, "user_id", "") or "")

    def take(key, fn, fresh: bool = True):
        # What it says is kept `NOW_FRESH` seconds: the goals line alone reads every task of the workspace,
        # and the panel is asked for again after every message (1 December 2026).
        held = _NOW.get((key, chat_id, person)) if fresh else None
        if held is not None and time.monotonic() - held[0] < NOW_FRESH:
            got = held[1]
        else:
            try:
                got = fn()
            except Exception:  # noqa: BLE001 - the list says what the item holds instead
                log.debug("%s could not be read for Chat Options", key, exc_info=True)
                got = ""
            if fresh:
                _kept(_NOW, (key, chat_id, person), (time.monotonic(), got), 500)
        if got:
            out[key] = str(got)

    with speaking(who) if who is not None else _nothing():
        from . import location

        take("location", location.prompt_line)
        take("inboxes", brain._inboxes_line)
        take("own-mail", brain._own_mail)
        take("goals", lambda: brain._goals_block(chat_id))
        take("synapse", lambda: brain._synapse_block(chat_id))
        take("general-summary", lambda: brain._general_summary_block(chat_id))
        take("task", lambda: "Read from the task's folder: " + (strip(chat_id) if line is None else line)
             if task_of(chat_id) else "", fresh=False)
    return out


class _nothing:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def tool_sides() -> dict:
    """{"rouh": [{"name", "words"}], "llm": [...]}: every tool this Rouh has, by side; empty sides when the
    server's registry cannot be read (a panel without its tooltips, never a panel that fails)."""
    from . import toolsides

    try:
        from . import runtime

        return toolsides.listing(runtime.tools.all_entries())
    except Exception:  # noqa: BLE001 - a tooltip
        log.exception("the tools could not be listed by side")
        return {toolsides.ROUH: [], toolsides.LLM: []}
