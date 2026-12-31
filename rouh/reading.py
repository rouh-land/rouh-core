"""What Rouh reads in a chat, and the one place the person sets it: Chat Options (until 16 November 2026 "What I'm reading").

Petar, 15 November 2026, in the chat "Chat Change Planning":

    "by default we are including the task, the goal, the agent the mds the html. no subtasks. I should be able
    to manage those - include subtasks, all, some, mds only, htmls only, chat histories..."

    "context controls should be unified everywhere. same icon, same location, same interface."

So every chat has the same settings, kept on the chat (`Chat.reading`), and the same panel beside the composer
draws them (`readingPaint` in app/reading.js):

- **In every chat**: memory (Synapse's background memory and what the message found in it), the person's own
  rules, and two sides of tools (18 November 2026, `rouh/toolsides.py`): Rouh Tools, Rouh's own (mail,
  calendar, Drive, contacts, tasks, the screen, jobs, Synapse, the home, Slack), and LLM Tools, the model's
  own (web search and fetch, code, pictures). Each on unless the person turns it off for this chat; a side
  that is off is not offered to the model at all. Rules about permission, privacy and safety are never
  turned off with the rest (`locked`): turning "Your rules" off leaves them, and Rouh's own built-in rules,
  as they are.
- **In a task's chat** (or a subtask's, which is a task inside a task), what the task is: its record (number,
  name, status, summary, meta), the goal when the task is one (`goal.md`), its `AGENTS.md`, and its notes
  (`.md`) and pages (`.html`), read from its folder in the workspace. No subtask by default. The person can
  add every subtask or chosen ones, of each everything, its notes only or its pages only, the subtasks'
  chat histories, and the folder's other files, in the strip's panel (below). The panel says "subtasks"
  since 17 November 2026 (Petar: "rename steps to subtasks"); the keys kept on a chat still say steps.
- **Sizes**: each item is labelled short, long or very long from its tokens (`size_word`). What is included
  is read whole up to `BUDGET` tokens; past it, the largest items are read as an outline (their headings and
  first lines) and the panel and the model are both told which (`plan`). Nothing is blown into the prompt
  blindly: a subtask of a million tokens is an outline.

- **Modes** (Petar, 16 November 2026: "we still don't have quick chat mode, which we should, because most of
  the times people will not know what to choose"): a chat is on one of three, picked at the top of Chat
  Options like the model. *Simple chat* (`SIMPLE`) is plain talk with the model since 18 November 2026
  (Petar: "we are gearing for simple chat to be plain LLM direct talking"): Memory, Your rules and Rouh Tools
  off, LLM Tools on (`SIMPLE_LLM_TOOLS`), and a system prompt of the person's name and the clock and nothing
  of Rouh's (`plain`, `brain.Brain._plain_system`); until then it was the all-off prompt with tools on demand.
  It is not incognito: the chat is kept, and what it reads in the strip is the person's, as in any mode.
  *Full Rouh Capabilities* (until 18 November 2026 "Full capabilities") is everything on, and in a task's chat
  the task's default content. *Custom* is the switches one by one; changing any of them puts the chat on
  Custom by itself, and a fork of a Custom chat starts with its parent's switches (`forks.fork`). The mode is the chat's own, the way the model beside it is
  (`chatkinds.choice_of`; Petar, 16 November 2026: "behavior should be like smart/cheap selection"): a choice
  stays with its chat, a fork carries on with its parent's (`forks.fork`), and every new chat starts on
  Rouh's default, Full for General, forks and task chats, Simple for an incognito chat (`incognito.start`).
  Nothing is saved for new chats any more: "Start new chats like this" is gone, and the choices it saved
  were forgotten (`0256_forget_saved_chat_options`).

**Two controls, one job each** (Petar, 16 November 2026: "I hate duplicate stuff ... the bar on the top we can
use to control the contents ... while bottom includes rules, tools, memory, this should control the other
content"). Chat Options, by the box, is how Rouh works: the mode, memory, rules and tools (`SWITCH_KEYS`). The
Context, the third row of Settings, is what the chat is about (`CONTENT_KEYS`), with a panel of its own: This task
(on), Other files in the folder (off), Subtasks (off; all or chosen; everything, notes only or pages only),
Subtasks' chat histories (off); in a subtask's chat Parent task (on, `subtasknotes.background`) and Parent task's
chat history (off); in a fork one row for each parent chat, each with its own switch (on, `parent_on`, read by
`memory.Memory._window` through `parents_off`), and the chat itself under them.
A mode never changes what the chat is about, and Reset to defaults leaves it. Each choice is listed with its
size whether it is on or not; what is left out is sized from the file or the database and never read
(`items`, `GROUPS`, `content`).

`block` is what a turn of a task's chat is told (`brain.Brain._system`), `switches` what the turn does with
memory, rules and tools, `view` what the panels draw, and `strip` the few words on Context's row that
says in plain words what the chat is about.

This file is the entry: `view` is here, and what others read of the rest is reached through it. Each subject is in
a file beside it: the settings and switches (`reading_settings.py`), words, sizes and outlines (`reading_words.py`),
a task's folder (`reading_files.py`) and the size of each file (`reading_sizes.py`), what a task gives to read
(`reading_tasks.py`), the parent chats and the cases (`reading_chats.py`), all of it together and `block`
(`reading_items.py`), which switch each thing follows (`reading_rules.py`), the full list of rules and live context
(`reading_listing.py`), the row and its panel (`reading_strip.py`), and what the next message sends: the logged
request (`reading_request.py`), the history by kind (`reading_history.py`) and the total (`reading_sent.py`).
"""
from __future__ import annotations

import logging

# Not all are used below: other modules, and changes other Rouhs have made of their own, read them here.
from .reading_chats import ROBOT_NAME, THIS_CHAT, chat_name  # noqa: F401
from .reading_files import OTHER_SUFFIXES  # noqa: F401
from .reading_history import HEAVIEST, HISTORY_PARTS  # noqa: F401
from .reading_items import block, items, plan  # noqa: F401
from .reading_listing import NOW_FRESH, context_listing, rules_listing, tool_sides  # noqa: F401
from .reading_rules import (  # noqa: F401
    CONTEXT, CORE, KEEPING_RULES, MEMORY_OFF, MEMORY_RULES, MEMORY_TOOLS, PLAIN_RULES, RECALL_OFF,
    RECALL_TOOLS, SAVE_OFF, SAVE_TOOLS, SOURCES, SYNAPSE_LINE, anonymous, any_tools, context_told,
    keeping_text, locked, memory_tools_off, rouh_tools, rule_item, rule_told, source_of)
from .reading_sent import SENT_PARTS, history_forms, last_turn, sent_now  # noqa: F401
from .reading_settings import (  # noqa: F401
    CONTENT_KEYS, DEFAULTS, FULL, HISTORY_FORMS, MODE_NAMES, MODES, SIMPLE, SIMPLE_LLM_TOOLS, STEPS_WHAT,
    SUBTASKS, SWITCH_KEYS, TOOL_KEYS, _chat_row, _migrated, _reads_of, history_on, marks, mode_of, parent_on,
    parent_told, parents_off, put, settings, switches)
from .reading_sizes import PRESIZE_FROM, PRESIZE_THREADS, SIZES_FILE, save_sizes  # noqa: F401
from .reading_strip import GROUPS, content, kind_of, strip, tree  # noqa: F401
from .reading_tasks import _label, Item, subtasks, task_of  # noqa: F401
from .reading_words import (  # noqa: F401
    BUDGET, HISTORY_ROWS, LONG, MOST_FILES, OUTLINE_CHARS, READ_MOST, SHORT, html_text, outline, size_word,
    tokens)

log = logging.getLogger("rouh.reading")


def view(chat_id: str, who=None) -> dict:
    """Everything the panel draws for this chat. Every small read it asks for again and again (the chat's
    row, the forks above it, how far each has got, its task) is read once (`objects.holding`)."""
    from . import objects

    try:
        with objects.holding():
            return _view(chat_id, who)
    finally:
        save_sizes()


def _view(chat_id: str, who=None) -> dict:
    row = _chat_row(chat_id)
    is_incognito = bool(row is not None and row.incognito)
    s = settings(chat_id, who)
    task, got, subs = items(chat_id, s)
    read = [i for i in got if i.on and not i.elsewhere]
    total = sum(i.sent for i in read)
    told = content(chat_id, s, got, task, subs)
    out = {"chat": chat_id, "kind": kind_of(chat_id), "settings": s, "incognito": is_incognito,
           "mode": s["mode"], "modes": [{"id": m, "name": MODE_NAMES[m]} for m in MODES],
           # What is read now, of what the chat is about: what its choices bring in, with how.
           "items": [i.public() for i in got if i.on], "budget": BUDGET, "reads": total,
           "outlined": sum(1 for i in read if i.how == "outline"),
           "content": told["groups"], "tree": told["tree"], "strip": told["summary"]}
    try:
        out["sent"] = sent_now(chat_id, got, who, s)
    except Exception:  # noqa: BLE001 - the rest of the panel is still worth having
        log.exception("what chat %s sends with each message could not be worked out", chat_id)
    try:
        out["last"] = last_turn(chat_id)
    except Exception:  # noqa: BLE001 - a number on a panel
        log.exception("chat %s's last turn could not be read", chat_id)
    if task is not None:
        from . import subtasknotes

        out["task"] = {"id": task.id, "label": _label(task)}
        picked = set(s["picked"])
        sizes: dict[str, int] = {}
        for i in got:
            if i.group in ("steps", "steps_not_chosen"):
                sizes[i.owner] = sizes.get(i.owner, 0) + i.sent
        out["subtasks"] = []
        for sub in subs:
            n = sizes.get(subtasknotes.step_number(sub) or str(sub.number or ""), 0)
            out["subtasks"].append({"id": sub.id, "label": subtasknotes.label(sub), "size": size_word(n), "tokens": n,
                                    "on": s["subtasks"] == "all" or (s["subtasks"] == "some" and sub.id in picked)})
    if is_incognito:
        from . import incognito

        out["kept"] = incognito.KEPT
    # Everything this chat can be told, for the full list: the rules, each with the switch it follows, the
    # live context, and the one line for Synapse.
    out["rules"] = rules_listing(chat_id, who, s)
    out["context"] = context_listing(chat_id, who, s, told["summary"])
    out["synapse"] = {"text": SYNAPSE_LINE, "on": bool(s["memory"])}
    # Every tool on each side, with a few words each, for the two switches' tooltips (`rouh/toolsides.py`).
    out["tools"] = tool_sides()
    out["sources"] = SOURCES
    return out
