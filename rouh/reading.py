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
"""
from __future__ import annotations

import copy
import html
import json
import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("rouh.reading")

#: The defaults. How Rouh works (Chat Options, beside the box): Full Rouh Capabilities, everything on.
#: What the chat is about (the strip under its title, since 17 November 2026): the task whole, its other
#: files, subtasks and their chats left out; a subtask's chat reads its parent task as background and not the
#: parent's chats; a fork carries the conversation it came off, as it always has (`memory.Memory._window`).
DEFAULTS = {"mode": "full", "memory": True, "save": True, "rules": True, "rouh_tools": True, "llm_tools": True, "off": [],
            "task": True, "others": False, "subtasks": "none", "picked": [], "steps_what": "all",
            "step_histories": False, "parent_task": True, "parent_task_history": False, "fork_history": True,
            "parents": {}, "history": True, "history_form": "summary"}
#: The three modes, as the selector at the top of Chat Options names them.
MODES = ("full", "simple", "custom")
MODE_NAMES = {"simple": "Simple chat", "full": "Full Rouh Capabilities", "custom": "Custom"}
#: Whether Simple chat keeps the model's own tools (web search and fetch, code, pictures), as a plain chat
#: with a model usually does (Petar, 18 November 2026). The one setting to flip for a Simple chat with none.
SIMPLE_LLM_TOOLS = True
#: What Simple chat and Full Rouh Capabilities set; Custom is whatever the switches say. A mode is how Rouh
#: works and nothing about what the chat is about (Petar, 16 November 2026: "while bottom includes rules,
#: tools, memory, this should control the other content"). Simple chat is plain talk with the model (Petar,
#: 18 November 2026: "we are gearing for simple chat to be plain LLM direct talking"): no memory, no rules,
#: none of Rouh's tools, and a system prompt of one line, the person's name and the clock (`plain`,
#: `brain.Brain._plain_system`).
SIMPLE = {"memory": False, "save": False, "rules": False, "rouh_tools": False, "llm_tools": SIMPLE_LLM_TOOLS, "off": []}
FULL = {"memory": True, "save": True, "rules": True, "rouh_tools": True, "llm_tools": True, "off": []}
#: The switches a mode sets, and which Custom leaves to the person one by one. One "tools" switch until 18
#: November 2026; a chat that kept it reads as both set the same (`_migrated`). Memory is two since 1 December
#: 2026 (Petar: "sometimes I don't need the remembering from old conversations but I do need to store new
#: things"): "memory" is Recall from memory, what is already saved read for the chat, and "save" is Save to
#: memory, what the chat keeps. A chat kept with the one Memory switch reads as both set the way it was.
SWITCH_KEYS = ("memory", "save", "rules", "rouh_tools", "llm_tools", "off")
TOOL_KEYS = ("rouh_tools", "llm_tools")
#: What the chat is about: set in the strip's panel, never by a mode, kept with the chat.
CONTENT_KEYS = ("task", "others", "subtasks", "picked", "steps_what", "step_histories", "parent_task",
                "parent_task_history", "fork_history", "parents", "history", "history_form")
#: How the chat's own history is sent when it is on (`rouh/chat_window.py`, Petar, 25 November 2026): its
#: newest messages whole and a running summary of the rest, the default for every chat, or every message.
HISTORY_FORMS = ("summary", "full")
SUBTASKS = ("none", "all", "some")
#: Of each subtask that is read: everything, its notes (.md) only, or its pages (.html) only.
STEPS_WHAT = ("all", "md", "html")
#: What the included items may take of a turn, in tokens, before the largest are read as outlines.
BUDGET = 60_000
#: Short, long and very long: under 2,000 tokens, under 20,000, and the rest.
SHORT, LONG = 2_000, 20_000
#: The most of one outline, in characters, and of one file read at all (a file larger is an outline at once).
OUTLINE_CHARS = 2_400
READ_MOST = 4_000_000
#: The most files of a kind read from one folder, and the most rows of one chat history.
MOST_FILES = 60
HISTORY_ROWS = 200


def _chat_row(chat_id: str):
    """The chat's row: once for each chat inside an `objects.holding` (`view`)."""
    from . import objects
    from .models.objects import Chat

    return objects.held(("chat", chat_id), lambda: Chat.objects.filter(id=chat_id).first())


def marks(chat_id: str) -> dict:
    """{"last": the id of the chat's newest message, "live": how many of its messages are live}: what every
    size the panel keeps is kept by, so it is worked out again once something is said or tried again.
    Once for each chat inside an `objects.holding`."""
    from django.db.models import Count, Max, Q

    from . import objects
    from .models.memory import TranscriptMessage

    return objects.held(("marks", chat_id), lambda: TranscriptMessage.objects.filter(session_id=chat_id).aggregate(
        last=Max("id"), live=Count("id", filter=Q(live=True))))


def _migrated(stored: dict) -> dict:
    """A chat's stored choices with the one "tools" switch kept until 18 November 2026 read as both tool
    switches, set the way it was, and the one Memory switch kept until 1 December 2026 read as Recall and
    Save both set the way it was. A choice made of either since wins."""
    if not isinstance(stored, dict):
        return {}
    if "tools" not in stored and ("memory" not in stored or "save" in stored):
        return stored
    out = dict(stored)
    if "tools" in out:
        was = bool(out.pop("tools"))
        for k in TOOL_KEYS:
            out.setdefault(k, was)
    if "memory" in out:
        out.setdefault("save", bool(out["memory"]))
    return out


def mode_of(stored: dict) -> str:
    """The mode a stored set of choices is on. One kept before the modes (16 November 2026) has none: it is
    Full when it changed nothing from the defaults, else Custom, so no switch the person set is lost."""
    stored = _migrated(stored)
    mode = stored.get("mode")
    if mode in MODES:
        return mode
    differs = any(k in stored and stored[k] != DEFAULTS[k] for k in SWITCH_KEYS)
    return "custom" if differs else "full"


def _on_mode(got: dict) -> dict:
    """The settings with what their mode sets put in: Simple and Full set every switch, Custom none."""
    if got["mode"] == "simple":
        got.update({k: (list(v) if isinstance(v, list) else v) for k, v in SIMPLE.items()})
    elif got["mode"] == "full":
        got.update({k: (list(v) if isinstance(v, list) else v) for k, v in FULL.items()})
    return got


def settings(chat_id: str, who=None) -> dict:
    """This chat's settings: Rouh's defaults under what this chat set, with what its mode sets on top
    (`_on_mode`). `who` is kept for the callers; the settings are the chat's alone."""
    row = _chat_row(chat_id) if chat_id else None
    got = dict(DEFAULTS)
    own = _migrated(row.reading if row is not None and isinstance(row.reading, dict) else {})
    got.update({k: v for k, v in own.items() if k in DEFAULTS})
    if own:
        got["mode"] = mode_of(own) if "mode" in own or any(k in own for k in SWITCH_KEYS) else got["mode"]
    if got["mode"] not in MODES:
        got["mode"] = "full"
    if got["subtasks"] not in SUBTASKS:
        got["subtasks"] = "none"
    if got["steps_what"] not in STEPS_WHAT:
        got["steps_what"] = "all"
    if got["history_form"] not in HISTORY_FORMS:
        got["history_form"] = "summary"
    got["picked"] = [str(x) for x in got.get("picked") or []][:200]
    got["parents"] = _parents_of(got.get("parents"))
    got["off"] = sorted({str(x) for x in got.get("off") or []})[:500]
    return _on_mode(got)


def _parents_of(v) -> dict[str, bool]:
    """Each parent chat this chat chose on or off, by its id: {} when none was chosen one by one."""
    if not isinstance(v, dict):
        return {}
    return {str(k): bool(x) for k, x in list(v.items())[:64] if str(k)}


def parent_on(s: dict, parent_id: str) -> bool:
    """Whether this chat is sent the part it carries of that parent chat. Each parent chat is its own
    choice since 18 November 2026 (Petar: "with a separate toggle for each"); one never chosen by itself
    follows the one switch every parent chat had before (`fork_history`), so a chat that had turned it off
    has every parent chat off, and one that had it on has every one on."""
    got = _parents_of(s.get("parents"))
    return got[parent_id] if parent_id in got else bool(s.get("fork_history", True))


def parents_off(chat_id: str) -> frozenset:
    """The parent chats this chat leaves out (`memory.Memory._window`, `recall.chain`). None when it cannot
    be read: a turn is never lost to its settings, and carries what it always has."""
    from . import forks

    try:
        row = _chat_row(chat_id) if chat_id else None
        own = row.reading if row is not None and isinstance(row.reading, dict) else {}
        if not own or ("parents" not in own and own.get("fork_history", True)):
            return frozenset()
        return frozenset(p for p, _at in forks.carried_chain(chat_id) if not parent_on(own, p))
    except Exception:  # noqa: BLE001
        log.exception("which parent chats chat %s leaves out could not be read", chat_id)
        return frozenset()


def put(chat_id: str, change: dict, who=None) -> dict:
    """Change some of this chat's settings; what it is now. Unknown keys are ignored.

    `reset` puts how Rouh works back on Rouh's defaults (Chat Options' Reset to defaults) and leaves what the
    chat is about as it was. Every choice is this chat's own: none is kept for new chats (the model beside it
    works the same way). A choice of what the chat is about never moves the mode."""
    from .models.objects import Chat

    row = _chat_row(chat_id)
    if row is None:
        from . import conversations

        # A draft becomes the chat when the person sets what it reads, as when they first say something.
        if conversations.draft(chat_id):
            conversations.make(chat_id)
            row = _chat_row(chat_id)
    if row is None:
        raise LookupError("There is no such chat.")
    now = _migrated(dict(row.reading or {}) if isinstance(row.reading, dict) else {})
    change = dict(change or {})
    if "tools" in change:
        # The one switch of before 18 November 2026, from a page not yet reloaded: both sides at once.
        was = bool(change.pop("tools"))
        for k in TOOL_KEYS:
            change.setdefault(k, was)
    if change.pop("reset", False):
        # Rouh's defaults: Full capabilities, nothing left out. An incognito chat goes back to Simple chat,
        # as it started (`incognito.start`).
        content = {k: v for k, v in now.items() if k in CONTENT_KEYS}
        now = {"mode": "simple"} if row.incognito else {"mode": "full"}
        now.update(content)
        Chat.objects.filter(id=chat_id).update(reading=now)
        return settings(chat_id, who)
    before = settings(chat_id, who)
    mode = change.pop("mode", None)
    if mode in MODES:
        now["mode"] = mode
        if mode == "custom":
            # Custom starts from where the chat was, so its switches show what it was using.
            now.update({k: before[k] for k in SWITCH_KEYS})
    elif any(k in change for k in SWITCH_KEYS):
        # A switch changed by hand puts the chat on Custom, starting from what its mode had set.
        if before["mode"] != "custom":
            now.update({k: before[k] for k in SWITCH_KEYS})
        now["mode"] = "custom"
    if "parents" in change or "fork_history" in change:
        # One choice for each parent chat, kept by its id. The first one made by itself writes every parent
        # chat down as it was, from the one switch they all had until 18 November 2026 (`fork_history`), so
        # pressing one never moves another; Parent chat history sent as one still sets them all.
        from . import forks

        chain = [p for p, _at in forks.carried_chain(chat_id)]
        if "fork_history" in change:
            whole = bool(change.pop("fork_history"))
            mine = {p: whole for p in chain}
        else:
            mine = {p: parent_on(now, p) for p in chain}
        asked = _parents_of(change.pop("parents", None))
        mine.update({p: v for p, v in asked.items() if p in chain})
        now["parents"] = mine
        now.pop("fork_history", None)
    for k, v in change.items():
        if k not in DEFAULTS or k in ("mode", "parents"):
            continue
        if k == "subtasks":
            if v in SUBTASKS:
                now[k] = v
        elif k == "steps_what":
            if v in STEPS_WHAT:
                now[k] = v
        elif k == "history_form":
            if v in HISTORY_FORMS:
                now[k] = v
        elif k == "picked":
            now[k] = [str(x) for x in (v or [])][:200]
        elif k == "off":
            now[k] = sorted({str(x) for x in (v or []) if str(x)})[:500]
        else:
            now[k] = bool(v)
    now.pop("keep", None)   # the old "Start new chats like this", gone since 16 November 2026
    for old in ("md", "html", "histories"):   # the task's switches in Chat Options until 17 November 2026
        now.pop(old, None)
    Chat.objects.filter(id=chat_id).update(reading=now)
    return settings(chat_id, who)


# --- what is in a task --------------------------------------------------------------------------


def tokens(text: str) -> int:
    """How many tokens these words are when they are sent (`tokencount.text`, fitted on the model's own
    count; until 17 November 2026 a quarter of the characters, which was a third out)."""
    from . import tokencount

    return tokencount.text(text or "")


def size_word(n: int) -> str:
    return "short" if n < SHORT else "long" if n < LONG else "very long"


#: The words of a page, found by searches that run in C (`html_text`). Python's own HTML parser calls back into
#: Python for every tag: 5.9 s of the panel for a task of 580 pages (25 MB) whenever they had not been sized
#: since the server started, and several times that behind a busy chat turn (3 December 2026). These give the
#: very same words, line for line, on every page of that task and 400 more.
_ATTRS = r"""(?:[^>"']|"[^"]*"|'[^']*')*"""
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
#: What is never words: scripts, styles, templates, drawings. One left open runs to the end of the page.
_HIDDEN = re.compile(r"<(script|style|template|svg|noscript)\b" + _ATTRS + r"(?<!/)>.*?(?:</\1\s*>|\Z)",
                     re.S | re.I)
_HEADING = re.compile(r"<h([1-4])\b" + _ATTRS + r">", re.I)
#: The tags that start a line of their own, opening or closing.
_BLOCKS = ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "br", "td", "th",
           "header", "footer", "nav", "main", "aside", "blockquote", "pre", "dt", "dd", "figcaption")
_BLOCK = re.compile(r"</?(?:" + "|".join(_BLOCKS) + r")\b" + _ATTRS + r">", re.I)
_TAG = re.compile(r"</?[A-Za-z]" + _ATTRS + r">|<![^>]*>|<\?[^>]*>")


def _heading(m: re.Match) -> str:
    return "\n" + "#" * int(m.group(1)) + " "


def html_text(source: str) -> str:
    """The words of a page: no script, no style, a line for each block, "#" before each heading."""
    text = _COMMENT.sub("", source)
    text = _HIDDEN.sub("", text)
    text = _HEADING.sub(_heading, text)
    text = _BLOCK.sub("\n", text)
    text = html.unescape(_TAG.sub("", text))
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def outline(text: str) -> str:
    """The headings and the first line under each, to `OUTLINE_CHARS`."""
    out: list[str] = []
    take_next = True
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            out.append(line)
            take_next = True
        elif take_next:
            out.append(line[:240])
            take_next = False
        if sum(len(x) + 1 for x in out) > OUTLINE_CHARS:
            break
    got = "\n".join(out)[:OUTLINE_CHARS]
    return got or (text or "")[:OUTLINE_CHARS]


@dataclass
class Item:
    """One thing a chat may read about what it is about."""

    id: str
    kind: str            # task, goal, agents, md, html, other, history, parent, fork
    label: str
    owner: str = ""      # the task it is part of, as "68" or "68-01"
    path: str = ""       # in the workspace, for a file
    tokens: int = 0
    on: bool = True
    how: str = "whole"   # whole, outline, or off
    text: str = field(default="", repr=False)
    #: Which choice in the strip's panel brings it in (`GROUPS`).
    group: str = "task"
    #: Told by another part of the prompt (the parent task's background, a fork's carried conversation), so
    #: never in `block` and never counted against `BUDGET`: listed only for its size.
    elsewhere: bool = False
    #: What its row in the strip's panel says under its title, when the group's own words are not enough.
    words: str = ""
    #: The tokens of its outline, worked out the first time they are asked for (`short`).
    _short: int | None = field(default=None, repr=False, compare=False)

    @property
    def short(self) -> int:
        """The tokens of its outline. Worked out once: one look at the panel asks it of each item several times,
        and a task with every subtask on has hundreds of items read as outlines."""
        if self._short is None:
            self._short = tokens(outline(self.text))
        return self._short

    @property
    def sent(self) -> int:
        """The tokens of what is sent of it: its outline when it is read as one, else all of it. A choice
        left out is sized as what it would send."""
        return self.short if self.how == "outline" and self.text else self.tokens

    def public(self) -> dict:
        return {"id": self.id, "kind": self.kind, "label": self.label, "owner": self.owner, "path": self.path,
                "size": size_word(self.sent), "tokens": self.sent, "on": self.on, "how": self.how,
                "group": self.group}


def _root() -> Path | None:
    from . import conversations

    root = conversations._root()
    return Path(root) if root else None


def _label(task) -> str:
    from . import subtasknotes

    return subtasknotes.label(task)


_RECORD_FIELDS = ("id", "status", "summary", "meta", "state")


def _records(ids: list[str]) -> dict[str, dict]:
    """The rows `_record` reads, for many tasks in one query: a task's subtasks are one query, not one each."""
    from .models.objects import Task

    return {r["id"]: r for r in Task.objects.filter(id__in=ids).values(*_RECORD_FIELDS)} if ids else {}


def _record(task, row: dict | None = None) -> str:
    """A task's own record: number, name, status, summary and meta, from its row (read here unless given)."""
    from .models.objects import Task

    if row is None:
        row = Task.objects.filter(id=task.id).values(*_RECORD_FIELDS).first() or {}
    lines = [f"Task {_label(task)}", f"Folder: {task.folder or '(none)'}",
             f"Status: {row.get('status') or row.get('state') or 'unknown'}"]
    if row.get("summary"):
        lines.append("Summary: " + " ".join(str(row["summary"]).split()))
    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
    if meta:
        keep = {k: v for k, v in meta.items() if k not in ("history",)}
        lines.append("Meta: " + json.dumps(keep, ensure_ascii=False, default=str)[:6000])
    return "\n".join(lines)


#: "Other files in the folder": the text files of a task's folder that are neither notes nor pages.
OTHER_SUFFIXES = (".txt", ".csv", ".tsv", ".json", ".yml", ".yaml", ".toml", ".ini", ".xml", ".py", ".js",
                  ".mjs", ".ts", ".css", ".sql", ".sh", ".log", ".tex", ".rst")


#: Folders never read, wherever they are: scratch, pictures and libraries (a step's own folder is a subtask's).
_NEVER = frozenset({"temp", "node_modules", "images"})

#: How long one look at a task's folder is trusted, in seconds: the passes of one panel (notes, pages, other
#: files, every subtask) share it, and the next panel looks again.
_FRESH = 2.0


@dataclass
class _Scan:
    """One look at a task's folder and every folder under it but the ones never read (`_NEVER`, hidden)."""

    root: str
    #: Every file found, by its whole path: (its size, when it changed), the key a file's size is kept by.
    files: dict[str, tuple]
    #: Each folder found that is a task's own, the top one or a step's, and its own files by name: those
    #: not inside a step's folder below it.
    homes: dict[str, list[Path]]
    #: Every folder found, the top one included.
    dirs: set[str]


#: The latest look at each task's folder, by the folder: (when, what was found).
_SCANS: dict[str, tuple[float, _Scan]] = {}


def _find(folder: str) -> list[tuple[str, str, int, str]] | None:
    """Everything under a folder but what is never read, as (kind "d", "f" or "l", its path from the folder, its
    size, when it changed), in one call to `find`; None when `find` cannot be used here.

    One call and not a walk in Python, because each call to the disk gives Python's one lock away: on 29
    November 2026 the panel for task 122 (45 folders, 600 files) made about 1,250 of them, and while a chat
    turn was running each one waited about 5 ms to get the lock back, which was the 11.4 s the screen
    reported."""
    import subprocess

    never = []
    for name in sorted(_NEVER) + [".*"]:
        never += ["-name", name, "-o"]
    cmd = ["find", folder, "-mindepth", "1", "(", "-type", "d", "(", *never[:-1], ")", "-prune", ")",
           "-o", "-type", "d", "-printf", "d 0 0 %P\\0", "-o", "-printf", "%y %s %T@ %P\\0"]
    try:
        done = subprocess.run(cmd, capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode not in (0, 1) or (done.returncode and not done.stdout):
        return None
    out = []
    for row in done.stdout.split(b"\0"):
        if not row:
            continue
        bits = row.decode("utf-8", "surrogateescape").split(" ", 3)
        if len(bits) != 4:
            return None
        try:
            out.append((bits[0], bits[3], int(bits[1]), _ns(bits[2])))
        except ValueError:
            return None
    return out


def _ns(seconds: str) -> str:
    """When a file changed, as `find` says it ("1796340300.1322885000", seconds), in the nanoseconds the disk's
    own `st_mtime_ns` says, so a file's key is the same whichever of the two looked. Written two ways, a file
    looked at once by each was read and counted again, every time (3 December 2026)."""
    whole, _dot, part = seconds.partition(".")
    if not whole.lstrip("-").isdigit() or (part and not part.isdigit()):
        raise ValueError(seconds)
    return str(int(whole) * 1_000_000_000 + int((part + "000000000")[:9]))


def _walked(folder: str) -> list[tuple[str, str, int, str]]:
    """What `_find` says, from a walk in Python, for a machine without `find`."""
    import os

    out = []
    for here, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not (d.startswith(".") or d in _NEVER)]
        rel = os.path.relpath(here, folder)
        rel = "" if rel == "." else rel + "/"
        for d in dirs:
            out.append(("d", rel + d, 0, "0"))
        for name in files:
            try:
                st = os.lstat(os.path.join(here, name))
            except OSError:
                continue
            import stat as stat_mod

            kind = "l" if stat_mod.S_ISLNK(st.st_mode) else "f" if stat_mod.S_ISREG(st.st_mode) else "?"
            out.append((kind, rel + name, st.st_size, str(st.st_mtime_ns)))
    return out


def _scan(folder: Path) -> _Scan | None:
    """A look at a task's folder (`_Scan`), kept `_FRESH` seconds; None when there is no such folder."""
    import os
    import time

    from . import subtasknotes

    key = str(folder)
    panel = _panel_scans()
    if panel is not None and key in panel:
        return panel[key]
    held = _SCANS.get(key)
    if held and time.monotonic() - held[0] < _FRESH:
        if panel is not None:
            panel[key] = held[1]
        return held[1]
    if not os.path.isdir(key):
        return None
    found = _find(key)
    if found is None:
        found = _walked(key)
    files: dict[str, tuple] = {}
    homes: dict[str, list[Path]] = {key: []}
    dirs = {key}
    for kind, rel, size, changed in found:
        parts = rel.split("/")
        if kind == "d":
            dirs.add(os.path.join(key, rel))
            if subtasknotes.step_of_folder(parts[-1]):
                homes.setdefault(os.path.join(key, rel), [])
            continue
        whole = os.path.join(key, rel)
        if kind == "l":
            # A link is a file when what it points at is one, and it is sized by that.
            try:
                st = os.stat(whole)
            except OSError:
                continue
            import stat as stat_mod

            if not stat_mod.S_ISREG(st.st_mode):
                continue
            size, changed = st.st_size, str(st.st_mtime_ns)
        elif kind != "f":
            continue
        files[whole] = (size, changed)
        # Its home is the nearest step folder above it, else the task's own.
        home = key
        for i in range(len(parts) - 1, 0, -1):
            if subtasknotes.step_of_folder(parts[i - 1]):
                home = os.path.join(key, *parts[:i])
                break
        homes.setdefault(home, []).append(Path(whole))
    for got in homes.values():
        got.sort()
    scan = _Scan(root=key, files=files, homes=homes, dirs=dirs)
    if len(_SCANS) > 200:
        _SCANS.clear()
    _SCANS[key] = (time.monotonic(), scan)
    if panel is not None:
        panel[key] = scan
    return scan


def _panel_scans() -> dict | None:
    """The looks taken by the panel being worked out now (`objects.holding`, which `view` is inside), by folder:
    one look serves the whole of one panel, however long it takes. Behind a busy chat turn a panel can take
    longer than `_FRESH`, and a look that went stale half way through was taken again, and every file under it
    looked at again, one call to the disk each (3 December 2026). None outside a panel."""
    from . import objects

    return objects.held(("reading", "scans"), dict) if objects.holding_now() else None


def _fresh_scans() -> list[_Scan]:
    import time

    now = time.monotonic()
    got = [scan for at, scan in _SCANS.values() if now - at < _FRESH]
    panel = _panel_scans()
    if panel:
        got += [scan for scan in panel.values() if not any(scan is g for g in got)]
    return got


def _look(folder: Path) -> tuple[_Scan, list[Path]] | None:
    """(the look that covers this task's folder, the folder's own files by name), or None when there is no such
    folder. A step's folder inside a task's just looked at is answered from that look."""
    key = str(folder)
    for scan in _fresh_scans():
        if key != scan.root and key in scan.homes and key.startswith(scan.root + "/"):
            return scan, scan.homes[key]
    scan = _scan(folder)
    return (scan, scan.homes[scan.root]) if scan is not None else None


def _stat(path: Path) -> tuple | None:
    """(size, when it changed) of a file, from a look just taken when there is one, else from the disk."""
    key = str(path)
    for scan in _fresh_scans():
        if key in scan.files:
            return scan.files[key]
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_size, str(st.st_mtime_ns)


def _files(folder: Path, suffixes) -> list[Path]:
    """The files of these kinds in a task's own folder and its own subfolders that are not steps, by name."""
    if isinstance(suffixes, str):
        suffixes = (suffixes,)
    seen = _look(folder)
    if seen is None:
        return []
    out: list[Path] = []
    top = str(folder)
    for p in seen[1]:
        if p.suffix.lower() not in suffixes or p.name.startswith("."):
            continue
        if p.name.upper() == "AGENTS.MD" and str(p.parent) == top:
            continue
        out.append(p)
        if len(out) >= MOST_FILES:
            break
    return out


def _has(folder: Path, name: str) -> bool:
    """Whether a task's folder has this file of its own, from the look at it."""
    seen = _look(folder)
    return seen is not None and str(folder / name) in seen[0].files


def _read(path: Path, size: int | None = None) -> str:
    try:
        if (path.stat().st_size if size is None else size) > READ_MOST:
            with path.open("r", encoding="utf-8", errors="replace") as f:
                return f.read(READ_MOST)
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


#: The tokens of a file left out, by (path, its size, when it changed): what a choice would bring in is sized
#: the same whether it is on or off, and a file is read for it once until it changes. Kept on disk too
#: (`SIZES_FILE`), so a restart does not size every file again.
_SIZED: dict[tuple, int] = {}
_SIZED_MOST = 20_000
#: Whether `_SIZED` has been read from disk in this process, and whether it holds anything not written back.
_sized_state = {"loaded": False, "new": False}
_SIZED_LOCK = threading.Lock()

#: Where the sizes are kept between restarts, in Rouh's data folder. Every deploy starts the server again, and
#: a task of 580 pages was read and counted whole again by the first panel after each one: 9.1 s on 3 December
#: 2026, because each file read gives Python's one lock away while a chat turn runs.
SIZES_FILE = "reading-sizes.json"


def _sizes_path() -> Path | None:
    try:
        from .config import config

        return Path(config.data_dir) / SIZES_FILE
    except Exception:  # noqa: BLE001 - kept in memory only
        return None


def _load_sizes() -> None:
    """The sizes kept on disk, into `_SIZED`, once a process. A missing or broken file is no sizes."""
    with _SIZED_LOCK:
        if _sized_state["loaded"]:
            return
        _sized_state["loaded"] = True
        where = _sizes_path()
        if where is None:
            return
        try:
            rows = json.loads(where.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, list) and len(row) == 4 and isinstance(row[3], int):
                _SIZED.setdefault((str(row[0]), row[1], str(row[2])), row[3])


def save_sizes() -> None:
    """Writes the sizes worked out since the last write to disk, one row a file (its newest), when there are any."""
    with _SIZED_LOCK:
        if not _sized_state["new"]:
            return
        _sized_state["new"] = False
        newest: dict[str, list] = {}
        for (path, size, changed), n in _SIZED.items():
            newest.pop(path, None)
            newest[path] = [path, size, changed, n]
        rows = list(newest.values())[-_SIZED_MOST:]
    where = _sizes_path()
    if where is None:
        return
    try:
        from .fileutil import write_atomic

        # Made whole first and written in one piece: a write in many small pieces gives the lock away for each.
        write_atomic(where, json.dumps(rows, separators=(",", ":")))
    except OSError:
        log.warning("the sizes of the task files could not be kept in %s", where, exc_info=True)


def _presize(folders: list[Path]) -> int:
    """Sizes together, on a few threads, the notes and pages of these task folders that have not been sized
    since they last changed, so `_sized` finds them ready; how many it sized.

    One by one, each file read gives Python's one lock away and waits to get it back, several times: behind a
    busy chat turn a task of 560 pages took 15 s to size the first time it was ever looked at (3 December
    2026). On several threads those waits overlap; the words and the count run in C either way."""
    from concurrent.futures import ThreadPoolExecutor

    if not _sized_state["loaded"]:
        _load_sizes()
    todo: list[tuple[tuple, Path, bool]] = []
    for folder in folders:
        if _look(folder) is None:
            continue
        for suffix in (".md", ".html"):
            for p in _files(folder, suffix):
                st = _stat(p)
                key = (str(p), *st) if st is not None else None
                if key is not None and key not in _SIZED:
                    todo.append((key, p, suffix == ".html"))
    if len(todo) < PRESIZE_FROM:
        return 0

    def size(job: tuple[tuple, Path, bool]) -> tuple[tuple, int]:
        key, p, page = job
        raw = _read(p, key[1])
        return key, tokens(html_text(raw) if page else raw)

    with ThreadPoolExecutor(max_workers=PRESIZE_THREADS, thread_name_prefix="reading-size") as pool:
        done = list(pool.map(size, todo))
    with _SIZED_LOCK:
        if len(_SIZED) + len(done) > _SIZED_MOST:
            _SIZED.clear()
        for key, n in done:
            _SIZED[key] = n
        _sized_state["new"] = True
    return len(done)


#: Sized together (`_presize`) from this many files not sized yet, on this many threads.
PRESIZE_FROM = 8
PRESIZE_THREADS = 8


def _sized(path: Path, page: bool = False) -> int:
    """How many tokens a file left out comes to: the same count as when it is read (a page's words, not its
    markup), kept until the file changes, so it is worked out once."""
    st = _stat(path)
    if st is None:
        return 0
    if not _sized_state["loaded"]:
        _load_sizes()
    key = (str(path), *st)
    got = _SIZED.get(key)
    if got is None:
        raw = _read(path, st[0])
        got = tokens(html_text(raw) if page else raw)
        with _SIZED_LOCK:
            if len(_SIZED) > _SIZED_MOST:
                _SIZED.clear()
            _SIZED[key] = got
            _sized_state["new"] = True
    return got


#: A file read whole, as its text and its tokens, by (path, its size, when it changed): read again only once it
#: changes, so a panel looked at twice does not read and count every note and page twice.
_TEXTS: dict[tuple, tuple[str, int]] = {}


def _text_of(path: Path, page: bool) -> tuple[str, int]:
    st = _stat(path)
    if st is None:
        return "", 0
    key = (str(path), *st, page)
    got = _TEXTS.get(key)
    if got is None:
        raw = _read(path, st[0])
        text = html_text(raw) if page else raw
        got = (text, tokens(text))
        if len(_TEXTS) > 400:
            _TEXTS.clear()
        _TEXTS[key] = got
    return got


def _under(p: Path, folder: Path) -> str:
    """Where a file is from a folder it is in, by its words: pathlib's own `relative_to` was most of a panel of
    700 files behind a busy chat turn (3 December 2026)."""
    whole, top = str(p), str(folder)
    return whole[len(top) + 1:] if whole.startswith(top + "/") else str(p.relative_to(folder))


def _file(kind: str, p: Path, folder: Path, root: Path, owner: str, group: str, read: bool) -> Item:
    rel = _under(p, root)
    it = Item(id=f"{kind}:{rel}", kind=kind, label=_under(p, folder), owner=owner, path=rel,
              group=group, on=read)
    if read:
        it.text, it.tokens = _text_of(p, kind == "html")
    else:
        it.tokens = _sized(p, page=kind == "html")
    return it


def _task_items(task, owner: str, root: Path | None, *, main: bool, group: str, read: bool,
                what: str = "all", row: dict | None = None) -> list[Item]:
    """A task's record, goal, AGENTS.md, notes and pages, as one choice brings them in: everything, or (of a
    step) its notes only or its pages only. Read when `read`, else only sized."""
    from . import goals, instructions

    record = _record(task, row)
    items = [Item(id=f"task:{task.id}", kind="task", label=("The task's record" if main else f"Task {owner}"),
                  owner=owner, text=record if read else "", tokens=tokens(record), group=group, on=read)]
    folder = (root / task.folder) if (root and task.folder) else None
    # Everything below is answered from one look at the folder (`_look`), never a call to the disk each.
    if folder is None or _look(folder) is None:
        return items
    notes, pages = what in ("all", "md"), what in ("all", "html")
    goal = folder / goals.ABOUT_FILE
    if what == "all" and _has(folder, goals.ABOUT_FILE):
        items.append(_file("goal", goal, folder, root, owner, group, read))
        items[-1].label = "The goal"
    # The folder's instruction file as `instructions.in_folder` finds it: AGENTS.md, else CLAUDE.md.
    agents = next((folder / n for n in instructions.NAMES if _has(folder, n)), None)
    if notes and agents is not None:
        items.append(_file("agents", agents, folder, root, owner, group, read))
        items[-1].label = agents.name
    if notes:
        for p in _files(folder, ".md"):
            if p.name == goals.ABOUT_FILE and p.parent == folder:
                continue
            items.append(_file("md", p, folder, root, owner, group, read))
    if pages:
        for p in _files(folder, ".html"):
            items.append(_file("html", p, folder, root, owner, group, read))
    return items


def _others(task, owner: str, root: Path | None, read: bool) -> list[Item]:
    """The task's other text files: data, scripts, lists, neither notes nor pages."""
    folder = (root / task.folder) if (root and task.folder) else None
    if folder is None or _look(folder) is None:
        return []
    return [_file("other", p, folder, root, owner, "others", read) for p in _files(folder, OTHER_SUFFIXES)]


#: The words of a chat as a task's chat is told them, by (chat, its newest message, how many): read once until
#: something is said in it, so a history is sized by the very words it would send, on or off.
_SAID: dict[tuple, str] = {}


def _said(chat_id: str) -> str:
    """The newest `HISTORY_ROWS` messages of a chat as a turn is told them: "Person: ..." and "Rouh: ...", one a
    line. "" when nothing is said in it."""
    from django.db.models import Count, Max

    from .models.objects import ChatMessage

    mark = ChatMessage.objects.filter(chat_id=chat_id).aggregate(n=Count("id"), last=Max("seq"))
    if not mark["n"]:
        return ""
    key = (chat_id, mark["last"], mark["n"])
    got = _SAID.get(key)
    if got is None:
        rows = list(ChatMessage.objects.filter(chat_id=chat_id).order_by("-seq")
                    .values_list("role", "body")[:HISTORY_ROWS])
        rows.reverse()
        got = "\n".join(f"{'Person' if r == 'user' else 'Rouh'}: {' '.join(str(b or '').split())}"
                        for r, b in rows)
        if len(_SAID) > 2_000:
            _SAID.clear()
        _SAID[key] = got
    return got


def _histories(task, owner: str, *, group: str, read: bool, skip: str = "",
               chats: list | None = None) -> list[Item]:
    """The words of the chats a task owns, but `skip`: the chat being read in already sends its own. Sized by
    the words they would send, whether they are read or left out (`_said`). `chats` is what the task owns,
    when the caller asked for many tasks' at once (`children_of_each`)."""
    from . import conversations

    st = conversations.store()
    out = []
    for _kind, chat_id in (st.children_of("task", task.id, "chat") if chats is None else chats):
        if skip and chat_id == skip:
            continue
        said = _said(chat_id)
        if not said:
            continue
        chat = st.get_chat(chat_id)
        name = (chat.title if chat and chat.title else "a chat").strip()
        it = Item(id=f"history:{chat_id}", kind="history", label=f"Chat: {name}", owner=owner, group=group,
                  on=read, tokens=tokens(said))
        if read:
            it.text = said
        out.append(it)
    return out


def task_of(chat_id: str):
    """The task a chat reads: the one that owns it, or the one a fork of its chat hangs off."""
    from . import conversations, forks

    task = conversations.task_of(chat_id)
    if task is None:
        task = forks.task_above(chat_id)
    if task is None:
        # A task's chat before anything is said in it is a draft, not a row yet (`conversations.draft`).
        held = conversations.draft(chat_id) or {}
        if held.get("task"):
            task = conversations.store().get_task(held["task"])
    return task


def subtasks(task) -> list:
    """The task's own subtasks (its steps), oldest first."""
    from . import conversations

    st = conversations.store()
    ids = [sid for _kind, sid in st.children_of("task", task.id, "task")]
    got = st.get_tasks(ids)
    return [got[sid] for sid in ids if sid in got]


def _step_parent(chat_id: str):
    """(the step, its parent task) when this is a step's own chat, else (None, None). A fork of a step's chat
    is told the step's task, not its parent's background (`subtasknotes.prompt_block` asks the same)."""
    from . import conversations, subtasknotes

    task = conversations.task_of(chat_id)
    if task is None:
        held = conversations.draft(chat_id) or {}
        if held.get("task"):
            task = conversations.store().get_task(held["task"])
    if task is None:
        return None, None
    parent = subtasknotes.parent_of(task.id)
    return (task, parent) if parent is not None else (None, None)


#: What a fork's carried conversation comes to, in tokens, by what it is made of (`_carried_tokens`): worked out
#: once, and again only when something is said or tried again in the fork or in what it carries.
_CARRIED: dict[tuple, int] = {}


def _runtime():
    """(the server's memory, its attachment store), or a memory of its own and no store outside the server."""
    try:
        from . import runtime

        return runtime.memory, getattr(runtime, "files", None)
    except Exception:  # noqa: BLE001 - sized without the files' places rather than not at all
        from .memory import Memory

        return Memory(), None


def _carried_tokens(chat_id: str, chain: list[tuple[str, int]]) -> dict[str, int]:
    """The tokens each parent chat comes to in what this fork is sent, and its own words under "": the
    very messages a turn sends (`memory.Memory.carried_sent`: for a fork of General its window of
    `history_turns` up to the fork, for any other chat all of it, each cut where the one below it was forked
    from it; repaired, earlier tool results as stubs and older pictures as lines), with the files that go
    whole read as they are sent, counted by `tokencount`. A parent chat is sized by itself, with every
    other left out, so its size is the same whether it is on or off. The running summary of earlier messages
    is told on its own (`brain._general_summary_block`), so it is not part of it."""
    from django.db.models import Count, Q

    from . import attachments, case_lines, chatkinds, context_editing, forks, objects, tokencount
    from .memory import repair_history
    from .models.memory import TranscriptMessage

    limit = chatkinds.profile(chat_id).history
    own = marks(chat_id)
    above = []
    for parent, at in chain:
        n = objects.held(("carried_live", parent, at), lambda p=parent, a=at: TranscriptMessage.objects.filter(
            session_id=p, id__lte=a).aggregate(live=Count("id", filter=Q(live=True))))
        above.append((parent, at, n["live"], chatkinds.profile(parent).history))
    key = (chat_id, own["last"], own["live"], limit, tuple(above), _tools_hash(chat_id))
    got = _CARRIED.get(key)
    if got is None:
        memory, store = _runtime()
        ids = [p for p, _at in chain]

        defs = _defs(chat_id)

        def counted(msgs: list) -> int:
            if store is not None:
                msgs = attachments.hydrate(msgs, store)
            # And the tools a search found in it, sent again whole each time it names them.
            return tokencount.messages(msgs) + tokencount.found(msgs, defs)

        got = {}
        for parent in ids:
            sent = memory.carried_sent(chat_id, limit, limit_of=lambda c: chatkinds.profile(c).history,
                                       files=store, off=frozenset(p for p in ids if p != parent))
            got[parent] = counted(sent)
        mine, _did = context_editing.lean(repair_history(memory._window(chat_id, limit, depth=forks.DEEP)),
                                          store=store)
        mine, _cases = case_lines.shorten(mine)
        mine, _calls = context_editing.short_calls(mine)
        got[""] = counted(mine)
        if len(_CARRIED) > 500:
            _CARRIED.clear()
        _CARRIED[key] = got
    return got


#: The chat's own messages as they are sent, by the chat and how far it has got: the cases are found in them.
_SENT_OWN: dict = {}


def _case_items(chat_id: str) -> list[Item]:
    """The cases that were handled in this chat, as one row sized as they are sent (`case_lines`): a finished
    case's entry as its one line, an open one's whole (Petar, 25 November 2026: count them "in their shortened
    size, from now on, so nothing large in a chat is left uncounted"). [] when no case was handled here. Told
    by the chat's own history, so never in `block` and never against `BUDGET`."""
    from . import case_lines, chat_window, chatkinds, context_editing, forks
    from .memory import repair_history

    limit = chatkinds.profile(chat_id).history
    own = marks(chat_id)
    if not own["live"]:
        return []
    # On "Chat history: summary", only the cases still in the window are sent as cases; the rest are in the
    # summary (`chat_window`).
    win = chat_window.now(chat_id) if limit < 0 else None
    since = win.since if win else None
    key = (chat_id, own["last"], own["live"], limit, since)
    msgs = _SENT_OWN.get(key)
    if msgs is None:
        memory, store = _runtime()
        msgs, _did = context_editing.lean(repair_history(memory._window(chat_id, limit, depth=forks.DEEP,
                                                                        since=since)), store=store)
        if len(_SENT_OWN) > 50:
            _SENT_OWN.clear()
        _SENT_OWN[key] = msgs
    got = case_lines.sized(msgs)
    n = got["short"] + got["whole"]
    if not n:
        return []
    label = _plural(n, "case") + (", one line each" if not got["whole"] else
                                  f", {got['whole']} still being handled")
    # What the row says under its title: how each kind is sent.
    said = []
    if got["short"]:
        said.append(f"{got['short']} finished, each one line with a link to its whole record")
    if got["whole"]:
        said.append(f"{got['whole']} still being handled, sent whole")
    return [Item(id=f"cases:{chat_id}", kind="cases", label=label, group="cases", on=True, elsewhere=True,
                 words="; ".join(said).capitalize(),
                 tokens=max(1, got["short_tokens"] + got["whole_tokens"]))]


#: What the chat with a fixed place is called, whatever its own title says: the same words the page puts
#: on it (`threadName` in rouh/static/app/runs.js).
ROBOT_NAME = "\N{ROBOT FACE} Robot Chat"


def chat_name(chat_id: str) -> str:
    """A chat's name as the strip's panel says it: its title, with the chat mark when it has none.

    General is always General Chat and the Robot chat always Robot Chat, never their stored titles. Those are
    the model's own summary of the latest talk in them (`ChatNames`), and on 2 December 2026 a fork of General
    said "Forked from \N{ROCKET} Deploy service restart issue", General's title that week, and Petar read it
    as the fork having come off another chat."""
    from . import conversations, robotchat

    if robotchat.is_robot(chat_id):
        return ROBOT_NAME
    chat = conversations.store().get_chat(chat_id)
    name = (chat.title if chat and chat.title else "").strip()
    if not name or conversations.is_untitled(name):
        name = "Untitled chat"
    return name if not name[:1].isalnum() else f"\N{SPEECH BALLOON} {name}"


#: The words of the row for the chat itself, at the foot of the tree (Petar, 18 November 2026).
THIS_CHAT = "This chat - \N{SPOOL OF THREAD} Chat fork history"


def _fork_items(chat_id: str, s: dict) -> list[Item]:
    """The parent chats a fork carries above its own words (`memory.Memory._window`), nearest first, each
    with its own switch (`parent_on`) and sized as it is sent (`_carried_tokens`); [] when it carries none."""
    from . import forks

    chain = forks.carried_chain(chat_id)
    if not chain:
        return []
    try:
        sizes = _carried_tokens(chat_id, chain)
    except Exception:  # noqa: BLE001 - a size is never worth the panel
        log.exception("what chat %s carries could not be sized", chat_id)
        sizes = {}
    got = []
    for depth, (parent, _at) in enumerate(chain):
        got.append(Item(id=f"fork:{parent}", kind="fork", label=chat_name(parent),
                        tokens=max(1, sizes.get(parent, 0)), group="fork_history", owner=str(depth + 1),
                        on=parent_on(s, parent), elsewhere=True))
    got.append(Item(id=f"self:{chat_id}", kind="self", label=THIS_CHAT, tokens=sizes.get("", 0),
                    group="fork_self", on=True, elsewhere=True))
    return got


def items(chat_id: str, s: dict | None = None) -> tuple[object, list[Item], list]:
    """(the task, every item this chat may read about what it is about with whether it does and how, the
    task's subtasks). What a choice leaves out is listed with its size and never read. The task is None for
    a chat that is no task's, whose only item can be a fork's carried conversation."""
    from . import conversations, subtasknotes

    s = s or settings(chat_id)
    task = task_of(chat_id)
    got: list[Item] = []
    subs: list = []
    root = _root()
    if task is not None:
        number = str(task.number) if task.number is not None else subtasknotes.step_number(task)
        got += _task_items(task, number, root, main=True, group="task", read=bool(s["task"]))
        got += _others(task, number, root, read=bool(s["others"]))
        subs = subtasks(task)
        if root is not None:
            # Every subtask's notes and pages are sized, chosen or not: the ones not sized yet, all at once.
            _presize([root / t.folder for t in [task, *subs] if t.folder])
        rows = _records([sub.id for sub in subs])
        picked = set(s["picked"])
        steps_on = s["subtasks"] != "none"
        for sub in subs:
            # Every subtask is listed, with its size; one not chosen is in a group of its own, so Subtasks
            # says the size of what it brings in.
            chosen = s["subtasks"] != "some" or sub.id in picked
            label = subtasknotes.step_number(sub) or str(sub.number or "")
            got += _task_items(sub, label, root, main=False, group="steps" if chosen else "steps_not_chosen",
                               read=steps_on and chosen, what=s["steps_what"], row=rows.get(sub.id, {}))
        shown = [sub for sub in subs if not (s["subtasks"] == "some" and sub.id not in picked)]
        # Every subtask's chats in one query, not one each.
        owned = conversations.store().children_of_each("task", [sub.id for sub in shown], "chat")
        for sub in shown:
            label = subtasknotes.step_number(sub) or str(sub.number or "")
            got += _histories(sub, label, group="step_histories", read=bool(s["step_histories"]),
                              chats=owned.get(sub.id, []))
        step, parent = _step_parent(chat_id)
        if parent is not None:
            background = subtasknotes.background(parent, step, root)
            got.append(Item(id=f"parent:{parent.id}", kind="parent", label=f"Task {_label(parent)}",
                            owner=str(parent.number or ""), tokens=tokens(background), group="parent_task",
                            on=bool(s["parent_task"]), elsewhere=True))
            got += _histories(parent, str(parent.number or ""), group="parent_task_history",
                              read=bool(s["parent_task_history"]))
    got += _fork_items(chat_id, s)
    try:
        got += _case_items(chat_id)
    except Exception:  # noqa: BLE001 - a size is never worth the panel
        log.exception("the cases handled in chat %s could not be sized", chat_id)
    for it in got:
        if not it.on:
            it.how = "off"
    plan([i for i in got if i.on and not i.elsewhere])
    return task, got, subs


def plan(got: list[Item]) -> int:
    """Read whole what fits `BUDGET`, the rest as outlines: a subtask's items first, then the task's own
    notes, pages and chat histories, and its goal and AGENTS.md last, the largest first within each. The
    tokens it comes to."""
    main = got[0].owner if got and got[0].group == "task" else ""

    def order(i: Item):
        rank = 0 if i.owner != main or i.group != "task" else (2 if i.kind in ("agents", "goal") else 1)
        return (rank, -i.tokens)

    total = sum(i.tokens for i in got)
    for it in sorted(got, key=order):
        if total <= BUDGET:
            break
        if it.kind == "task":
            continue
        total -= it.tokens - it.short
        it.how = "outline"
    return total


def block(chat_id: str) -> str:
    """What a turn of a task's chat is told about the task, as the person set it, or ""."""
    try:
        task, every, _subs = items(chat_id)
    except Exception:  # noqa: BLE001 - a line of context is never worth a turn
        log.exception("what chat %s reads could not be put together", chat_id)
        return ""
    got = [i for i in every if i.on and not i.elsewhere]
    if task is None or not got:
        return ""
    head = (f"What the person has this chat reading, as they set it in Context, in the chat's Settings "
            f"(task {_label(task)}). It is the task's own material, read from its folder in the workspace just "
            "now; a page's words are its text without its markup.")
    outlined = [i for i in got if i.how == "outline"]
    if outlined:
        head += (f" {len(outlined)} item(s) were too long to read whole together and are given as an outline "
                 "(headings and first lines): read the file itself with read_workspace when you need more.")
    parts = [head]
    for it in got:
        where = f" ({it.path})" if it.path else ""
        body = it.text if it.how == "whole" else outline(it.text)
        tag = "" if it.how == "whole" else " [outline]"
        parts.append(f"=== {it.label}{where}{tag} ===\n{body.strip()}")
    return "\n\n".join(parts)


def history_on(chat_id: str) -> bool:
    """Whether a turn of this chat is sent what was said in it before (the history row's switch in the strip's
    panel; Petar, 25 November 2026: "you should be able to switch it off"). On unless turned off; a parent
    chat a fork carries has its own switch (`parent_on`)."""
    try:
        row = _chat_row(chat_id) if chat_id else None
    except Exception:  # noqa: BLE001 - sent as it always was
        return True
    own = row.reading if row is not None and isinstance(row.reading, dict) else {}
    return bool(own.get("history", True))


def parent_told(chat_id: str) -> bool:
    """Whether a step's chat is told its parent task as background (`subtasknotes.prompt_block`)."""
    try:
        row = _chat_row(chat_id) if chat_id else None
    except Exception:  # noqa: BLE001
        return True
    own = row.reading if row is not None and isinstance(row.reading, dict) else {}
    return bool(own.get("parent_task", True))


# --- memory, rules and tools: where everything a chat is told comes from --------------------------
#
# Petar, 16 November 2026, of an incognito chat with Memory, Your rules and Tools all off that still knew his
# name, his city, his goals and how his Rouh is set up: every stretch of a turn's system prompt follows one of
# the switches, and only who Rouh is, the clock and the rules about permission, privacy and safety are left
# when all three are off. `source_of` says which switch a rule follows, `CONTEXT` which switch each piece of
# live context follows, and `brain.Brain._system` asks `rule_told` and `context_told` for every one of them.

#: Each source, as Chat Options and its full list name it.
SOURCES = {"memory": "Recall from memory", "rules": "Your rules", "tools": "Rouh Tools",
           "safety": "Permission, privacy and safety", "builtin": "Built in", "chat": "This chat"}

#: Rouh's own built-in rules told whatever the switches say: who it is, which model answers, the clock, how
#: this turn came and how its reply goes out, and how the rules rank. Every other built-in rule says how the
#: screen, the orb, jobs, mail, the workspace and the rest work, and goes with Tools.
CORE = frozenset({"identity", "model-luna", "model-other", "order", "clock", "this-turn-written",
                  "this-turn-spoken", "turn-marks", "from-telegram"})
#: The only built-in rules Simple chat is told: how a turn spoken into the microphone is marked finished or not,
#: and that a spoken reply is heard, both told only in a spoken turn (their `when`). Without the marks a voice
#: turn would never know the person had finished; neither is about Rouh.
PLAIN_RULES = frozenset({"turn-marks", "this-turn-spoken"})
#: Built-in rules that hold what this Rouh knows of its setting up: the name it was born with and the
#: nickname the person gave it. They go with Memory.
MEMORY_RULES = frozenset({"born-name", "nickname"})
#: Built-in rules about keeping a rule, a note or a thought (26 November 2026): they go with Rouh Tools like
#: any rule about a tool, and are not told with Save to memory off either, because they name remember and
#: capture_thought, which Save off does not declare (`SAVE_TOOLS`); such a chat is told `SAVE_OFF`.
KEEPING_RULES = frozenset({"remember", "thoughts"})
#: The tools that read what is already kept of the person: not declared while Recall from memory is off.
#: Synapse's own look-ups are among them (16 November 2026): with them a chat that does not recall could
#: still look the person up. Since 1 December 2026 Memory is two switches (`SWITCH_KEYS`), and its tools are
#: split by which way they go; a tool that does both (agent_instructions lists and changes the agents' rules)
#: is in both lists and needs both switches on.
RECALL_TOOLS = frozenset({"list_memory", "thoughts", "goals", "synapse_find", "synapse_query",
                          "agent_instructions"})
#: The tools that keep something new, or change what is kept: not declared while Save to memory is off.
SAVE_TOOLS = frozenset({"remember", "forget", "capture_thought", "synapse_add", "synapse_edit", "set_goal",
                        "plan_goal", "goal_step", "goal_control", "agent_instructions"})
#: Every tool of either side, for whoever asks about memory as one thing.
MEMORY_TOOLS = RECALL_TOOLS | SAVE_TOOLS


def memory_tools_off(reads: dict) -> frozenset:
    """The memory tools a turn with these switches does not declare: Recall's while it is off, Save's while
    that is off."""
    out: set = set()
    if not reads.get("memory", True):
        out |= RECALL_TOOLS
    if not reads.get("save", reads.get("memory", True)):
        out |= SAVE_TOOLS
    return frozenset(out)


#: What a chat with Save to memory off is told in place of the rules about keeping things (26 November 2026,
#: split from Memory on 1 December 2026), in the line that says what is turned off (`brain._reads_off_line`).
#: In such a chat a thought was said, the tool search found no capture_thought, and Rouh told the person "the
#: tool I use to keep thoughts isn't available in this chat" and handed it to a job: the tool was left out on
#: purpose, and the person was never told why.
SAVE_OFF = ("nothing can be kept from here: a thought, a note, a rule or a word they want kept is not kept, "
            "because the tools that keep them (capture_thought, remember) are left out of this chat on purpose. "
            "When they ask to keep one, say so plainly in one short line: Save to memory is off in this chat, so "
            "it is not kept; turning Save to memory on in Chat Options, or saying it in a chat where it is on, "
            "keeps it. Never say a tool is missing or unavailable, never search for one, and never hand it to a "
            "job to keep instead")
#: The name it had while Memory was one switch.
MEMORY_OFF = SAVE_OFF
#: What a chat with Recall from memory off is told: nothing already kept reaches it.
RECALL_OFF = ("recall from memory: you are told nothing of who the person is, where they are or what they have "
              "told you before, and you cannot look any of it up, so do not guess it")


def keeping_text(text: str, tools) -> str:
    """A rule about keeping things (`KEEPING_RULES`) as a turn with these tools is told it: without the words
    that name a memory tool the turn does not have (Recall from memory off leaves out `RECALL_TOOLS`), so it
    names only tools the chat has (26 November 2026, as `rule_tiers.index_for` does for the index). A clause
    naming one goes, after a comma or a semicolon; a sentence that is about one goes whole."""
    if not isinstance(text, str):
        return text
    gone = MEMORY_TOOLS - set(tools or ())
    if not gone:
        return text

    def names_gone(part: str) -> bool:
        return any(re.search(r"(?<![\w])" + re.escape(t) + r"(?![\w])", part) for t in gone)

    out = []
    for sentence in re.split(r"(?<=[.!?])(\s+)", text):
        if not sentence.strip() or not names_gone(sentence):
            out.append(sentence)
            continue
        # Its clauses. What follows a semicolon runs to the next one, and goes whole when it names one; in
        # the sentence's own first part, a clause after a comma goes by itself, and the sentence goes whole
        # only when it is about one from its start.
        semis = re.split(r"(;\s+)", sentence)
        commas = re.split(r"(,\s+)", semis[0])
        if names_gone(commas[0]):
            continue
        kept = commas[0] + "".join(commas[i] + commas[i + 1] for i in range(1, len(commas) - 1, 2)
                                   if not names_gone(commas[i + 1]))
        kept += "".join(semis[i] + semis[i + 1] for i in range(1, len(semis) - 1, 2) if not names_gone(semis[i + 1]))
        tail = sentence.rstrip()[-1:]
        out.append(kept.rstrip(" .!?\n") + (tail if tail in ".!?" else ""))
    return re.sub(r"[ \t]+\n", "\n", "".join(out)).strip()


#: The live context a turn may be told beside the rules: (key, title, source, what it holds).
CONTEXT = (
    ("location", "Where you are", "memory",
     "Where you are, from your browser's location or the place you typed in Settings, and your time zone's "
     "name with the clock."),
    ("inboxes", "Which inbox is whose", "memory", "Which connected mailbox is yours and which is shared."),
    ("own-mail", "Rouh's own email address", "tools", "The address Rouh sends from."),
    ("goals", "Your goals", "memory", "Your goals in a few lines, and the whole of this chat's own goal."),
    ("terms", "Plain words, and the terms you asked about", "memory",
     "The terms you asked the meaning of, to be explained whenever they come up, and a request you keep "
     "typing by hand, offered once as scheduled work."),
    ("synapse", "Synapse Master, and how to read it", "memory",
     "What Synapse Master holds and the tools that read and change it (in a Synapse dataset's own chat, which "
     "dataset is open)."),
    ("phone", "What was sent to your phone", "memory", "What Rouh lately sent you on Telegram."),
    ("heartbeat", "What the heartbeat noted", "memory", "What Rouh noted on its own since you last talked."),
    ("genes", "Genes on offer", "memory", "Kept genes Rouh may offer you."),
    ("gene-drafts", "Genes on the fly", "tools", "Whether Rouh may offer to draft a gene."),
    ("meetings", "The meeting library", "tools", "When to read a meeting with the meeting tools."),
    ("catalogue", "The list of tools", "tools", "One line for each tool this chat can use."),
    ("general-summary", "Earlier messages, summed up", "chat",
     "The running summary of the long chat that was General, so every chat knows what was said before."),
    ("task", "This chat's task", "chat",
     "In a task's chat: the task, its goal, AGENTS.md, notes and pages, as set in the strip under the chat's "
     "title."),
    ("page", "The page beside the chat", "chat", "The page open on the canvas, and what you selected on it."),
)
_CONTEXT_SOURCE = {k: src for k, _t, src, _w in CONTEXT}

#: The one line that stands for Synapse in the list: it is too big to list, and is told whole or not at all.
SYNAPSE_LINE = ("All of Synapse, Rouh's memory: what it has learned about you and your people, read for "
                "each message and found by automatic recall.")


def locked(r: dict) -> bool:
    """A rule no switch takes away: permission, privacy and safety (its group is Asking and permissions, or
    it is marked so, `guard` in its row), and the few built-in rules a chat cannot work without (`CORE`)."""
    return source_of(r) in ("safety", "builtin")


def source_of(r: dict) -> str:
    """Which switch a rule follows: "safety" or "builtin" (none, always on), "memory", "tools" or "rules"."""
    if bool((r.get("when") or {}).get("guard")) or bool(r.get("guard")) or r.get("group") == "asking":
        return "safety"
    key = str(r.get("key") or "")
    if r.get("place"):
        if key in CORE:
            return "builtin"
        if key in MEMORY_RULES:
            return "memory"
        return "tools"
    return "rules"


def rule_item(r: dict) -> str:
    """A rule's id in a chat's list of items turned off one by one."""
    return "rule:" + str(r.get("id") or "")


def rule_told(r: dict, reads: dict) -> bool:
    """Whether a turn with these switches (`switches`) is told this rule."""
    if reads.get("plain"):
        # Simple chat: none of Rouh's rules, only how a spoken turn works mechanically (`PLAIN_RULES`).
        return str(r.get("key") or "") in PLAIN_RULES and bool(r.get("place"))
    src = source_of(r)
    if src in ("safety", "builtin"):
        return True
    if rule_item(r) in set(reads.get("off") or ()):
        return False
    if src == "tools" and not reads.get("save", reads["memory"]) and str(r.get("key") or "") in KEEPING_RULES:
        return False
    if src == "rules":
        from . import tool_rules

        # A rule of the person's told with its tools goes with them as well: with either side of tools on,
        # it is attached to its tools only if they are offered (`tool_rules.attach`).
        return bool(reads["rules"]) and (any_tools(reads) or not tool_rules.told_with_tools(r))
    if src == "tools" and reads.get("light"):
        from . import tool_rules

        # Simple chat: a built-in rule about a tool comes only with the tool, never in the prompt.
        return any_tools(reads) and tool_rules.told_with_tools(r)
    if src == "tools":
        from . import tool_rules

        # A built-in rule told with its tools goes with whichever side they are on; the rest of the built-in
        # rules about how the screen, the orb, mail, jobs and the workspace work go with Rouh Tools.
        if tool_rules.told_with_tools(r):
            return any_tools(reads)
        return rouh_tools(reads)
    return bool(reads[src])


def _told_with(r: dict) -> str:
    """What a rule told only on demand comes with, for its row in the strip's panel (`rouh/rule_tiers.py`):
    "the Calendar tools", "a message about the orb", or both; "" for a rule told every turn it applies."""
    from . import rule_tiers, tool_rules

    bits = []
    if tool_rules.told_with_tools(r):
        bits.append(tool_rules.said(tool_rules.targets(r)))
    names = [rule_tiers.TOPICS[t][0] for t in rule_tiers.topics_of(r)]
    if names:
        bits.append("a message about " + (names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]))
    return ", or ".join(bits)


def rouh_tools(reads: dict) -> bool:
    """Whether Rouh's own tools are on in a turn with these switches (`switches`)."""
    return bool(reads.get("rouh_tools", reads.get("tools", True)))


def any_tools(reads: dict) -> bool:
    """Whether any tool at all is on in a turn with these switches: Rouh's or the model's own."""
    return rouh_tools(reads) or bool(reads.get("llm_tools", reads.get("tools", True)))


def context_told(key: str, reads: dict) -> bool:
    """Whether a turn with these switches is told this piece of live context (`CONTEXT`)."""
    src = _CONTEXT_SOURCE.get(key, "chat")
    if reads.get("plain"):
        # Simple chat: only the list of the model's own tools, when they are on, so a picture can be found.
        return key == "catalogue" and any_tools(reads)
    if "ctx:" + key in set(reads.get("off") or ()):
        return False
    if key in ("inboxes", "synapse"):   # about the person, and about the tools that read it
        return bool(reads["memory"]) and rouh_tools(reads)
    if key == "general-summary":   # what was said in other chats is memory: off with Memory off
        return bool(reads["memory"])
    if key == "catalogue":   # the list of whichever tools are offered
        return any_tools(reads)
    if src == "tools" and reads.get("light"):
        return False
    if src == "tools":
        return rouh_tools(reads)
    return src == "chat" or bool(reads[src])


def anonymous(text: str, who=None, *, owner=...) -> str:
    """Text with the person's name taken out, for a turn with Memory off: the owner's marks are said as "the
    person", and their name written out in a rule of their own is too."""
    from . import owner as owners

    if not isinstance(text, str) or not text:
        return text
    table = {"‹owner›": "the person", "‹Owner›": "The person", "‹owner_full›": "the person",
             "‹company›": "their company", "‹he›": "they", "‹He›": "They", "‹him›": "them", "‹his›": "their",
             "‹His›": "Their", "‹himself›": "themself"}
    if owners.OPEN in text:
        text = owners._MARK.sub(lambda m: table[m.group(0)], text)
    if owner is ...:
        try:
            found = owners.resolve(who)
        except Exception:  # noqa: BLE001
            found = None
    else:
        found = owner
    names = []
    if found is not None:
        for n in (found.full_name, found.name):
            n = str(n or "").strip()
            if len(n) >= 2:
                names.append(n)
                names += [w for w in n.split() if len(w) >= 3]
    for n in sorted(set(names), key=len, reverse=True):
        text = re.sub(r"\b" + re.escape(n) + r"(?:'s)?\b",
                      lambda m: "the person's" if m.group(0).endswith("'s") else "the person", text)
    return text


def switches(chat_id: str) -> dict:
    """What a turn in this chat may use (`_reads_of`). An incognito chat's are its own."""
    s = settings(chat_id) if chat_id else dict(DEFAULTS)
    return _reads_of(s)


def _reads_of(s: dict) -> dict:
    """What a turn does with these settings: "memory" (Recall from memory), "save" (Save to memory), "rules", "rouh_tools" and "llm_tools" (each side of
    tools, `rouh/toolsides.py`), "tools" (Rouh Tools, which the built-in rules about how Rouh works follow),
    "any_tools", "off" (items turned off one by one), and "light" and "plain", both Simple chat: plain talk
    with the model, whose system prompt is the person's name and the clock (`brain.Brain._plain_system`)."""
    rouh, llm = bool(s.get("rouh_tools", True)), bool(s.get("llm_tools", True))
    simple = s.get("mode") == "simple"
    return {"memory": bool(s["memory"]), "save": bool(s.get("save", s["memory"])), "rules": bool(s["rules"]),
            "tools": rouh, "rouh_tools": rouh,
            "llm_tools": llm, "any_tools": rouh or llm, "off": list(s.get("off") or []),
            "light": simple, "plain": simple}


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


# --- the panel and the strip --------------------------------------------------------------------


def kind_of(chat_id: str) -> str:
    # There is no General since 17 December 2026 (`conversations.GENERAL`): a chat is a task's or a chat.
    if task_of(chat_id) is not None:
        return "task"
    return "chat"


#: The choices of the strip's panel, in its order: (key, title, what it brings in, the chats it is for).
GROUPS = (
    ("task", "This task", "The task, its goal, AGENTS.md, its notes (.md) and its pages (.html)"),
    ("others", "Other files in the folder", "The task's other text files: lists, data, scripts"),
    ("steps", "Subtasks", "What the task's subtasks hold"),
    ("step_histories", "Subtasks' chat histories", "What was said in the subtasks' own chats"),
    ("parent_task", "Parent task", "Its AGENTS.md, what it says this subtask is, and what its other subtasks sent up"),
    ("parent_task_history", "Parent task's chat history", "What was said in the parent task's chats"),
    ("cases", "Cases handled in this chat", "Messages from your contacts and what Rouh did with each"),
)

def _plural(n: int, one: str, many: str = "") -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def content(chat_id: str, s: dict, got: list[Item], task, subs: list) -> dict:
    """What the strip's panel draws: each choice this chat has, with whether it is on, its size, and how many
    things it brings in. A choice with nothing to bring in is not drawn (no Subtasks in a task without subtasks);
    a chat with no choice at all (General, a chat of its own) has an empty list, and no panel."""
    groups = []
    for key, title, sub in GROUPS:
        of = [i for i in got if i.group == key]
        # A history choice is drawn wherever it belongs, even before there is anything said to bring in.
        belongs = {"steps": bool(subs), "step_histories": bool(subs),
                   "parent_task_history": any(i.group == "parent_task" for i in got)}
        if key in belongs:
            if not belongs[key]:
                continue
        elif not of:
            continue
        # The cases are always sent: a row that says their size, with no switch (`_case_items`).
        on = True if key == "cases" else bool(s[key]) if key != "steps" else s["subtasks"] != "none"
        n = sum(i.sent for i in of)
        if not of and key != "steps":
            sub = "Nothing said in them yet"
        elif key == "cases":
            sub = of[0].words or sub
        g = {"key": key, "title": title, "sub": sub, "on": on, "tokens": n, "size": size_word(n) if of else "",
             "count": len(of), "outlined": sum(1 for i in of if i.how == "outline"),
             # What it is made of, biggest first, for the row that opens (Petar, 25 November 2026).
             "parts": [{"label": (f"{i.owner} · {i.label}" if key in ("steps", "step_histories") and i.owner
                                  else i.label), "tokens": i.sent}
                       for i in sorted(of, key=lambda i: -i.sent)[:40]] if key != "cases" else []}
        if key == "cases":
            g["locked"] = True
        if key == "parent_task" and of:
            g["title"] = f"Parent task: {of[0].label.removeprefix('Task ')}"
        groups.append(g)
    return {"groups": groups, "tree": tree(got), "summary": strip(chat_id, s, got, task, subs=subs)}


def tree(got: list[Item]) -> list[dict]:
    """The chain of chats a fork carries, as the strip's panel draws it (Petar, 18 November 2026: "show the
    entire tree of conversations"): the chat it all started in at the top and least set in, each one forked
    from it under it and set in one more, and this chat at the foot, set in the most, with no switch of its
    own because its own words are always sent. [] for a chat that is no fork."""
    chats = [i for i in got if i.kind == "fork"]
    if not chats:
        return []
    out = [{"id": i.id.removeprefix("fork:"), "label": i.label, "tokens": i.tokens, "on": i.on}
           for i in reversed(chats)]
    for depth, row in enumerate(out):
        row["depth"] = depth
    me = next((i for i in got if i.kind == "self"), None)
    out.append({"id": "", "label": THIS_CHAT, "tokens": me.tokens if me else 0, "on": True,
                "depth": len(chats), "self": True})
    return out


def strip(chat_id: str, s: dict | None = None, got: list[Item] | None = None, task=None,
          incognito: bool = False, subs: list | None = None) -> str:
    """The words on Context's row in Settings: what this chat is about, in a few plain words: "Task 130 · 2 notes ·
    3 pages · subtasks left out", "Subtask 130-02 · 1 note · parent task", "Forked from General · history included".
    "" when the chat has nothing to choose (General, or a chat of its own), and the row says so in its own words. How Rouh
    works (the mode) is said on the Chat Options button, never here."""
    from . import forks, subtasknotes

    s = s or settings(chat_id)
    if got is None:
        task, got, subs = items(chat_id, s)
    on = [i for i in got if i.on]
    bits = []
    chain = [i for i in got if i.kind == "fork"]
    if task is not None:
        step = subtasknotes.parent_of(task.id) is not None
        name = (f"Sub-task {subtasknotes.step_number(task)}" if step and subtasknotes.step_number(task)
                else f"Task {_label(task).split(' · ')[0]}")
        if not s["task"]:
            bits.append(f"{name} left out")
        else:
            bits.append(name)
            mine = [i for i in on if i.group == "task"]
            notes = sum(1 for i in mine if i.kind == "md")
            pages = sum(1 for i in mine if i.kind == "html")
            if notes:
                bits.append(_plural(notes, "note"))
            if pages:
                bits.append(_plural(pages, "page"))
        others = sum(1 for i in on if i.group == "others")
        if others:
            bits.append(_plural(others, "other file"))
        if subs:
            if s["subtasks"] == "none":
                bits.append("sub-tasks left out")
            else:
                n = len({i.owner for i in on if i.group == "steps" and i.kind == "task"})
                what = {"md": " (notes)", "html": " (pages)"}.get(s["steps_what"], "")
                bits.append(_plural(n, "sub-task") + what)
        if any(i.group == "step_histories" for i in on):
            bits.append("sub-tasks' chats")
        if any(i.group == "parent_task" for i in on):
            bits.append("parent task")
        if any(i.group == "parent_task_history" for i in on):
            bits.append("parent's chats")
        cut = sum(1 for i in on if i.how == "outline")
        if cut:
            bits.append(f"{cut} as outlines")
    cases = next((i for i in on if i.kind == "cases"), None)
    if cases is not None:
        bits.append(cases.label.split(",")[0])
    if chain:
        n, k = len(chain), sum(1 for i in chain if i.on)
        if not k:
            said = "parent chat left out" if n == 1 else "parent chats left out"
        elif n == 1:
            said = "parent chat included"
        else:
            said = f"{k} of {n} parent chats"
        # A chat moved out from under the chat it came off (Move this chat, `rouh/chatmove.py`) still
        # carries it, but is no sub-chat of it any more: it says where it started instead.
        if not forks.parent_of(chat_id):
            bits.append(f"Started from {chain[0].label} · {said}")
        else:
            bits.append(f"Sub-chat of {chain[0].label} · {said}" if task is None else f"a sub-chat, {said}")
    if not s.get("history", True):
        bits.append("this chat's history left out")
    return " · ".join(bits)


def last_turn(chat_id: str) -> dict | None:
    """What this chat's last message really came to, from the provider's own numbers (`memory.note_spend`):
    the tokens its first request went out with (input, read from the cache and written to it; the window
    `context_editing.window_tokens` measures), the part of them read from the cache, and how many requests
    the turn took. None before anything was answered here."""
    from .models.memory import Spend

    row = (Spend.objects.filter(session_id=chat_id).order_by("-ts")
           .values("calls", "input_tokens", "cache_read", "cache_write", "ts").first())
    if row is None:
        return None
    calls = [c for c in (row["calls"] or []) if isinstance(c, dict)]
    first = calls[0] if calls else {"input": row["input_tokens"], "cache_read": row["cache_read"],
                                    "cache_write": row["cache_write"]}
    tokens_in = sum(int(first.get(k) or 0) for k in ("input", "cache_read", "cache_write"))
    if not tokens_in:
        return None
    out = {"tokens": tokens_in, "cached": int(first.get("cache_read") or 0), "requests": max(1, len(calls)),
           "ts": row["ts"]}
    # A web search inside a call makes the API read the whole request again for each pass, and the provider
    # counts (and bills) every pass: request 824484 sent 408,117 tokens and was counted 1,237,862. Said, so the
    # number is never taken for the size of what was sent.
    from .models import LLMRequest

    req = (LLMRequest.objects.filter(session_id=chat_id, purpose="turn", started_at__lte=float(row["ts"]) + 1)
           .order_by("-started_at").values("turn_id").first())
    if req and req["turn_id"]:
        head = (LLMRequest.objects.filter(session_id=chat_id, turn_id=req["turn_id"]).order_by("started_at")
                .values("usage").first())
        used = ((head or {}).get("usage") or {}).get("server_tool_use") or {}
        out["searched"] = sum(int(v or 0) for v in used.values() if isinstance(v, (int, float)))
    return out


# --- everything the next message sends ---------------------------------------------------------------
#
# Petar, 25 November 2026 (task 182, step 182-19), of a fork whose panel said about 31,000 tokens when its
# messages went out with about 64,000, and of a chat whose panel said 12,000 when one message sent 380,000:
# "it seems that the approval and maybe other things ARE part of the chat context, but are not calculated in
# the count". The panel counted only what the strip chooses. Now it also says, always, what else goes with
# every message: Rouh's instructions, the tool list, the context added for each message and the chat's own
# history, split by what it is made of, and at its foot the total.

def history_forms(chat_id: str, s: dict) -> dict:
    """How the chat's history is sent when it is on, for its row (Petar, 25 November 2026: "I should be able to
    select in the context options to send the full text or the summary, summary being default"): {"form":
    "summary" or "full", "forms": [{"id", "name", "tokens"}], "form_said": a line}, or {} for a chat the choice
    is not for (General, which has its own window and summary; a fork; an incognito chat; a shared room).
    Sized by `chat_window.sizes`: Summary as it is sent once the summary is written, Full text whole."""
    from . import chat_window

    try:
        got = chat_window.sizes(chat_id, _runtime()[1])
    except Exception:  # noqa: BLE001 - a size is never worth the panel
        log.exception("chat %s's history could not be sized each way", chat_id)
        return {}
    if not got.get("applies"):
        return {}
    form = s.get("history_form") if s.get("history_form") in HISTORY_FORMS else "summary"
    if form == "full":
        said = "Every message of this chat, whole."
    elif got.get("summary_now"):
        said = (f"The newest messages whole, and {_plural(int(got.get('covered') or 0), 'earlier exchange')} "
                "as a short summary.")
    elif int(got.get("summary") or 0) < int(got.get("full") or 0):
        said = ("The newest messages whole and the older ones as a short summary, written once this chat has "
                "been quiet for an hour. Until then it is sent whole.")
    else:
        said = "Short enough to send whole: a summary starts once it grows past about 24k tokens."
    return {"form": form, "form_said": said,
            "forms": [{"id": "summary", "name": "Summary", "tokens": int(got.get("summary") or 0)},
                      {"id": "full", "name": "Full text", "tokens": int(got.get("full") or 0)}]}


#: What goes with each message, by part, in the panel's order.
SENT_PARTS = (
    ("instructions", "Rouh's instructions", "How Rouh works, the list of every tool a line each, and your rules"),
    ("tools", "Tool list", "The tools sent in full, and what the API says about the rest"),
    ("context", "Context added for each message",
     "The clock, the page beside the chat, memory, genes on offer, the task's family, the heartbeat"),
    ("history", "This chat's history", "Everything said in this chat, sent again with every message. Off: Rouh "
                                       "won't see what was said earlier in this chat"),
)

#: The history's parts (`_history_split`), as the panel names them. Rouh's own notes in four kinds, which
#: Petar asked to see apart (25 November 2026: "Tools, chat messages, approval cases etc.").
HISTORY_PARTS = (
    ("words", "Your words"),
    ("replies", "Rouh's replies"),
    ("calls", "Tool calls"),
    ("results", "Tool results"),
    ("mail", "Mail and case notes"),
    ("asks", "Approvals and questions"),
    ("jobs", "Job reports"),
    ("notes", "Other notes from Rouh's software"),
    ("found", "Tools found by search"),
    ("files", "Pictures and files"),
)
#: How many of the heaviest single items each part lists.
HEAVIEST = 5

#: The context's stretches the strip already counts, row by row: the task's material (`block`).
_COUNTED_ABOVE = frozenset({"What this chat is reading"})

#: The whole history a chat sends, by what it is made of (`_history_split`), worked out once per state of it.
_SENT: dict[tuple, dict] = {}


def _last_request(chat_id: str, org: str = ""):
    """The latest request a message of this chat sent, with its words kept; else this Rouh's latest of any chat,
    for the instructions and the tools, which are the same in every chat. (row, whether it is this chat's)."""
    import time

    from .models import LLMRequest

    held = _LAST.get((chat_id, org))
    if held and time.monotonic() - held[0] < 3:
        return held[1]
    fields = ("id", "org_id", "session_id", "started_at", "system_piece", "tools_piece", "message_pieces",
              "provider", "usage")
    q = LLMRequest.objects.filter(purpose="turn").exclude(status="sent").exclude(system_piece="")
    if org:
        # Only this organisation's requests: another's instructions are never anybody else's to see.
        q = q.filter(org_id=org)
    row = q.filter(session_id=chat_id).order_by("-started_at").values(*fields).first()
    got = (row, True) if row is not None else (q.order_by("-started_at").values(*fields).first(), False)
    if len(_LAST) > 200:
        _LAST.clear()
    _LAST[(chat_id, org)] = (time.monotonic(), got)
    return got


#: The latest request of each chat, for the few seconds one panel asks for it several times.
_LAST: dict[tuple, tuple] = {}


#: A logged tool list, by the hash of its piece: (its definitions, its row in the panel). Every turn sends the
#: same list until a tool changes, and it is some 470 KB of JSON: read and counted again for each new request,
#: it was most of a panel behind a busy server, because the latest request changes with every turn anywhere
#: (1 December 2026).
_TOOLS: dict[str, tuple[list, dict]] = {}

#: Rouh's instructions as a logged request sent them, by (the hash of their piece, the organisation): (the
#: instructions' row, the texts after the first, which older requests carried their context in).
_INSTRUCTIONS: dict[tuple, tuple[dict, list[str]]] = {}

#: The context a logged request added for its message, by (its instructions' hash, its messages' hashes, the
#: organisation).
_CONTEXT: dict[tuple, dict] = {}


def _kept(cache: dict, key, value, most: int = 20):
    if len(cache) > most:
        cache.clear()
    cache[key] = value
    return value


def _tools_of(h: str) -> tuple[list, dict]:
    """(the tool definitions, the tool list's row) of a logged tool list, by its piece's hash, worked out once."""
    from . import call_makeup, tokencount

    got = _TOOLS.get(h)
    if got is None:
        defs = call_makeup._bodies([h]).get(h) if h else []
        defs = defs if isinstance(defs, list) else []
        loaded = sum(1 for d in defs if isinstance(d, dict) and not d.get("defer_loading"))
        got = _kept(_TOOLS, h, (defs, {"tokens": tokencount.tools(defs), "loaded": loaded,
                                        "named": len(defs) - loaded, "parts": _tool_parts(defs)}))
    return got


def _instructions_of(h: str, org: str) -> tuple[dict, list[str]]:
    from . import call_makeup, tokencount

    got = _INSTRUCTIONS.get((h, org))
    if got is None:
        texts = call_makeup._system_texts(call_makeup._bodies([h]).get(h)) if h else []
        got = _kept(_INSTRUCTIONS, (h, org), (
            {"tokens": tokencount.instructions(texts[0]) if texts else 0,
             "parts": _instruction_parts(org, texts[0]) if texts else []}, list(texts[1:])))
    return got


def _context_of(row: dict, org: str, rest: list[str]) -> dict:
    from . import call_makeup

    hashes = tuple(row.get("message_pieces") or [])
    key = (row.get("system_piece") or "", hashes, org)
    got = _CONTEXT.get(key)
    if got is None:
        bodies = call_makeup._bodies(list(hashes))
        context = _context_parts(org, [""] + rest, [bodies.get(h) or {} for h in hashes])
        got = _kept(_CONTEXT, key, {"tokens": sum(p["tokens"] for p in context), "parts": context, "known": True},
                    100)
    return got


def _tools_hash(chat_id: str) -> str:
    """The hash of the tool list the next message of this chat declares, as its last message declared it."""
    row, _mine = _last_request(chat_id)
    return str((row or {}).get("tools_piece") or "")


def _defs(chat_id: str) -> list:
    """The tools the next message of this chat declares, as its last message declared them."""
    h = _tools_hash(chat_id)
    return _tools_of(h)[0] if h else []


def _context_parts(org: str, texts: list[str], msgs: list) -> list[dict]:
    """What the request added for its message alone, stretch by stretch, without what the strip counts above:
    the turn's context after the conversation (`brain.turn_context`), and on a request from before 23 November
    2026 the second block of the system prompt."""
    from . import call_makeup, tokencount

    said = [t for m in msgs if (t := call_makeup._turn_text(m)) is not None] + list(texts[1:])
    by: dict[str, int] = {}
    for words in said:
        for seg, part in call_makeup._segments(org, words):
            title = seg.get("title") or ""
            if title in _COUNTED_ABOVE:
                continue
            name = call_makeup.PARTS[call_makeup._turn_part(seg)][1]
            if name == "This message's context" and title:
                name = title
            by[name] = by.get(name, 0) + tokencount.text(part)
    return [{"label": k, "tokens": v} for k, v in sorted(by.items(), key=lambda kv: -kv[1]) if v]


def _note_kind(text: str) -> str:
    """Which kind of Rouh's own note this is: mail and cases, approvals and questions, job reports, or other."""
    head = text.lstrip()[:400].lower()
    if "needs the person to decide" in head or "waiting for the person" in head or "approv" in head \
            or "a decision" in head:
        return "asks"
    if head.startswith("[a job") or head.startswith("[a run"):
        return "jobs"
    if "email" in head or "case" in head or "telegram message" in head or "inbox" in head:
        return "mail"
    return "notes"


def _note_label(text: str) -> str:
    """A note of Rouh's own software as a person would name it: whose mail, what was approved, which case or job."""
    from . import call_makeup

    flat = " ".join(text.split())
    m = re.search(r"What Petar approved, which is the whole of what you do: (.{1,80})", flat) or \
        re.search(r"What (?:the person|‹owner›|\w+) approved[^:]{0,40}: (.{1,80})", flat)
    if m:
        return "Approved: " + _short(m.group(1), 60)
    m = re.search(r"^\[A note from Rouh's own software, not the person: Case (\d+), ([^,]{1,60}) on ([^,:]{1,30})", flat)
    if m:
        # A finished case, sent as one line (`case_lines`).
        return f"Case {m.group(1)}: {m.group(2).strip()} on {m.group(3).strip()}, one line"
    m = re.search(r"An email case, ([^<,]{1,60})[^,]*, about \"([^\"]{1,60})\"", flat)
    if m:
        return f"Case: {m.group(1).strip()}, \u201c{m.group(2)}\u201d"
    m = re.search(r"Who wrote it: ([^,.]{1,60})", flat)
    if m:
        return "Mail from " + m.group(1).strip()
    m = re.search(r"\[A (?:job|run)[^\]]{0,80}?: \"([^\"]{1,70})\"", flat)
    if m:
        return "Job: " + m.group(1)
    return call_makeup._note_label(text).removeprefix("Note: ")


def _short(text: str, most: int = 70) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "\u2026"


def _history_split(msgs: list, defs: list) -> dict:
    """The history's tokens by what they are, the way the API counts them (`tokencount`): {part: {"tokens",
    "count", "items": the heaviest single items}}."""
    from . import call_makeup, tokencount

    out: dict[str, dict] = {k: {"tokens": 0, "count": 0, "items": []} for k, _n in HISTORY_PARTS}
    names: dict[str, str] = {}
    by = {str(d.get("name")): d for d in defs or [] if isinstance(d, dict) and d.get("name")}
    for i, m in enumerate(msgs):
        role = m.get("role")
        content = m.get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else (
            content if isinstance(content, list) else [])
        mine: dict[tuple, int] = {}   # this message's blocks, one item per part and label
        first = None
        for b in blocks:
            if not isinstance(b, dict):
                continue
            kind = b.get("type")
            n = tokencount.content([b])
            if kind == "text":
                t = str(b.get("text") or "")
                if role != "user":
                    key, label = "replies", "Rouh: " + _short(t)
                elif call_makeup._is_note(t):
                    label = _note_label(t)
                    key = "asks" if label.startswith("Approved:") else _note_kind(t)
                else:
                    key, label = "words", "You: " + _short(t)
            elif kind in ("tool_use", "server_tool_use"):
                name = str(b.get("name") or "a tool")
                if b.get("id"):
                    names[str(b["id"])] = name
                key, label = "calls", f"Call: {name}"
            elif kind == "tool_result" or (kind or "").endswith("_tool_result"):
                key, label = "results", f"Result of {names.get(str(b.get('tool_use_id') or ''), 'a tool')}"
                if kind == "tool_search_tool_result":
                    body = b.get("content") if isinstance(b.get("content"), dict) else {}
                    for r in body.get("tool_references") or []:
                        tool = str((r or {}).get("tool_name") or "")
                        if tool in by:
                            f = tokencount.definition(by[tool])
                            out["found"]["tokens"] += f
                            out["found"]["count"] += 1
                            mine[("found", f"Tool found: {tool}")] = mine.get(("found", f"Tool found: {tool}"), 0) + f
            elif kind in ("image", "document"):
                key, label = "files", "A picture" if kind == "image" else "A file"
            else:
                key, label = ("replies", "Rouh") if role == "assistant" else ("words", "You")
            out[key]["tokens"] += n
            out[key]["count"] += 1
            mine[(key, label)] = mine.get((key, label), 0) + n
            first = first or key
        # The few tokens round every message go with what it mostly is.
        out[first or ("words" if role == "user" else "replies")]["tokens"] += tokencount.PER_MESSAGE
        for (key, label), n in mine.items():
            out[key]["items"].append({"label": label, "tokens": n, "at": i + 1})
    for part in out.values():
        part["items"] = sorted(part["items"], key=lambda x: -x["tokens"])[:HEAVIEST]
    return out


def _history(chat_id: str, defs: list) -> dict:
    """This chat's own history as the next message sends it with its history on (`memory.Memory.history`:
    earlier tool results as stubs, files as they go, after whatever parent chats it carries), by part. The
    parent chats are rows of their own (`_fork_items`)."""
    from . import attachments, chatkinds, citing, forks, toolsearch

    limit = chatkinds.profile(chat_id).history
    off = parents_off(chat_id)
    chain = forks.carried_chain(chat_id)
    seen = []
    for c in [chat_id, *(p for p, _at in chain)]:
        n = marks(c)
        seen.append((c, n["last"], n["live"]))
    names = frozenset(str(d.get("name")) for d in defs if isinstance(d, dict) and d.get("name"))
    from . import chat_window

    win = chat_window.now(chat_id)
    key = (chat_id, limit, tuple(seen), tuple(sorted(off)), hash(names), win)
    got = _SENT.get(key)
    if got is None:
        memory, store = _runtime()
        limit_of = (lambda c: chatkinds.profile(c).history)
        # As a turn sends it: from where its window starts, with its summary, on "summary" (`chat_window`).
        msgs = memory.history(chat_id, limit, limit_of=limit_of, files=store, window=True)
        carried = memory.carried_sent(chat_id, limit, limit_of=limit_of, files=store, off=off) if chain else []
        msgs = msgs[len(carried):]
        if store is not None:
            msgs = attachments.hydrate(msgs, store)
        msgs = citing.for_anthropic(msgs)
        if names:
            msgs = toolsearch.clean_references(msgs, set(names))
        got = {"parts": _history_split(msgs, defs), "messages": len(msgs)}
        if len(_SENT) > 200:
            _SENT.clear()
        _SENT[key] = got
    return got


def _instruction_parts(org: str, text: str) -> list[dict]:
    """Rouh's instructions stretch by stretch (`prompting`, as `call_makeup` names them)."""
    from . import call_makeup, tokencount

    by: dict[str, int] = {}
    for seg, words in call_makeup._segments(org, text):
        name = call_makeup.PARTS[call_makeup._sys_part(seg)][1]
        by[name] = by.get(name, 0) + tokencount.instructions(words)
    return [{"label": k, "tokens": v} for k, v in sorted(by.items(), key=lambda kv: -kv[1]) if v]


def _tool_parts(defs: list) -> list[dict]:
    """The tool list: each tool sent in full, the search tool, and the tools kept back to be searched for."""
    from . import tokencount

    out = []
    back = [d for d in defs if isinstance(d, dict) and d.get("defer_loading")]
    if back:
        out.append({"label": f"{len(back)} tools kept back until a search finds them", "tokens": tokencount.DEFERRED})
    for d in defs:
        if not isinstance(d, dict) or d.get("defer_loading"):
            continue
        if str(d.get("type") or "").startswith("tool_search_tool"):
            out.append({"label": "The tool search", "tokens": tokencount.TOOL_SEARCH})
        else:
            out.append({"label": str(d.get("name") or d.get("type") or "A tool"), "tokens": tokencount.definition(d)})
    if defs:
        out.append({"label": "What the model is told about using tools", "tokens": tokencount.TOOL_PREAMBLE})
    return sorted(out, key=lambda p: -p["tokens"])


def _org_of(who) -> str:
    """The organisation of whoever is asking, or of whoever this request speaks for (`tenancy.speaker`); "" for none."""
    if who is None:
        from .tenancy import speaker

        who = speaker()
    return str(getattr(who, "org_id", "") or "") if who is not None else ""


def sent_now(chat_id: str, got: list[Item], who=None, s: dict | None = None) -> dict:
    """Everything the next message of this chat sends, in tokens: Rouh's instructions, the tool list and the
    context added for each message as its last message sent them (this Rouh's latest message anywhere, for a
    chat with none yet), the task's material and the parent chats the strip has on (`items`), and the chat's
    own history as it stands now, split by what it is made of, with its own switch (`history`). The total is
    the sum of what is on, which is what the model is sent with the next message, to within a few percent
    (`tokencount`; measured against count_tokens on 25 November 2026)."""
    s = s or settings(chat_id, who)
    row, mine = _last_request(chat_id, _org_of(who))
    org = str((row or {}).get("org_id") or "")
    # What a logged piece says never changes, so each is counted once, by its hash (`_TOOLS`, `_INSTRUCTIONS`,
    # `_CONTEXT`): the instructions and the tools are the same pieces in request after request.
    fixed: dict[str, dict] = {}
    defs, fixed["tools"] = _tools_of(str((row or {}).get("tools_piece") or ""))
    fixed["instructions"], rest = _instructions_of(str((row or {}).get("system_piece") or ""), org)
    fixed["context"] = (_context_of(row, org, rest) if (row is not None and mine)
                        else {"tokens": 0, "parts": [], "known": bool(mine)})
    rows: dict[str, dict] = {k: copy.deepcopy(v) for k, v in fixed.items()}
    own = _history(chat_id, defs)
    parts = own["parts"]
    rows["history"] = {"tokens": sum(p["tokens"] for p in parts.values()), "messages": own["messages"],
                       "on": bool(s.get("history", True)), **history_forms(chat_id, s),
                       "parts": [{"key": k, "label": n, "tokens": parts[k]["tokens"], "count": parts[k]["count"],
                                  "items": parts[k]["items"]} for k, n in HISTORY_PARTS if parts[k]["tokens"]]}
    reads = sum(i.sent for i in got if i.on and not i.elsewhere)
    parents = sum(i.tokens for i in got if i.kind == "fork" and i.on)
    out = [{"key": key, "title": title, "sub": sub, **rows[key]} for key, title, sub in SENT_PARTS]
    total = reads + parents + sum(r["tokens"] for r in out if r.get("on", True))
    return {"rows": out, "reads": reads, "parents": parents, "total": total,
            "request": row.get("id") if row else None, "own": mine}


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
