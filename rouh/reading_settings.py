"""What a chat's own settings are, and changing them: Chat Options and Context (`rouh/reading.py`).

Rouh's defaults (`DEFAULTS`), the three modes and what each sets, the settings of one chat as they are kept
on it (`settings`, `put`), each parent chat of a fork on or off (`parent_on`, `parents_off`), whether its
history and its parent task are told, and what a turn may use with them (`switches`).
"""
from __future__ import annotations

import logging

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
