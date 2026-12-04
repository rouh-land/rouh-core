"""A task's current decisions, told to every turn of its chats, and a check that a decision reached its record.

Petar, 4 December 2026. A side chat forked off task 214 answered "On the rented server (the Hetzner AX102 ...)"
from the task's files, twenty minutes after he had said in another chat "we are ordering the ax42, not the
ax102", and then wrote into the task's AGENTS.md that the server choice was reopened. Automatic recall searches
on a message's own words ("would each rouh get its own linux?"), so nothing about the server came up, and the
task's record still said AX102. Of the six fixes he agreed to that morning, two are here:

- **Every turn of a task's chat is told the task's current decisions** (`block`), whatever the message says:
  the "Where this stands" section of the task's AGENTS.md as it is on disk this moment; the decisions memory
  holds for the task and its steps that nothing replaced; the ones replaced lately, with the person's words
  that replaced them (`rouh/synapse/said.py`); and the person's own words that decided something in the task's
  chats. A fork of a task's chat is the task's too, whether or not anything carries the parent's words to it.
  It is kept to `MOST_CHARS` (a few hundred tokens), told with the turn's other live context
  (`Brain._system`), which a Claude Code chat is given with each message as well.
- **A check, not a writer** (`turn_started`, `turn_ended`): when the person's message in a task's chat decides
  or corrects something (`decision_words.decides`) and the task's AGENTS.md is the same `GRACE_S` after the
  turn ended as before it began, the decision is flagged: said in Rouh's log, and told to every later turn of
  that task's chats under "Not yet in the task's record", with the person's words, until the file changes.
  Nothing here writes the record: the rule "When the person decides or corrects something about a task"
  on the Rules page says the record is updated in the same turn, quoting the person's own words, and the
  turn does it.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from pathlib import Path

log = logging.getLogger("rouh.task_decisions")

#: The most the block comes to (about 450 tokens), and the most of it "Where this stands" may take.
MOST_CHARS = 1800
STANDS_CHARS = 900
#: How many lines each list of the block shows at most, and how long one line may be.
MOST_LINES = 4
LINE_CHARS = 240
#: Replaced decisions are shown this long after they were replaced.
REPLACED_DAYS = 60
#: How long after a turn the task's AGENTS.md may still change before a decision is flagged: a Claude Code
#: chat's checkout reaches the workspace when it lands, just after its answer.
GRACE_S = 90.0
#: Where the flags are kept (`AppState`), by task id: [{"quote", "chat", "at", "digest"}].
FLAGS = "task_record_flags"
MOST_FLAGS = 5


# --- the task and its record ----------------------------------------------------------------------

def task_of_chat(chat_id: str):
    """The chat's task: its own, or, for a fork, the first chat above it that a task owns; None for neither."""
    if not chat_id:
        return None
    from .synapse import said

    try:
        return said._task_of(chat_id)
    except Exception:  # noqa: BLE001 - a chat whose task cannot be read is told nothing more
        log.exception("the task of chat %s could not be read", chat_id)
        return None


def record_path(task) -> Path | None:
    """The task's AGENTS.md (or CLAUDE.md) in the workspace, or None when this machine has no copy of it."""
    from . import conversations, instructions

    root = conversations._root()
    if task is None or not root or not task.folder:
        return None
    folder = Path(root) / task.folder
    if not folder.is_dir():
        return None
    return instructions.in_folder(folder)


def _read(path: Path | None) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace") if path is not None and path.is_file() else ""
    except OSError:
        return ""


def digest(path: Path | None) -> str:
    return hashlib.sha256(_read(path).encode()).hexdigest()[:16]


_STANDS = re.compile(r"^(#{1,6})\s*\**\s*where (?:this|it|the task) stands\b.*$|^\s*\*\*where (?:this|it|the task) "
                     r"stands\b[^\n]*\*\*.*$", re.I | re.M)


def where_this_stands(text: str, most: int = STANDS_CHARS) -> str:
    """The "Where this stands" section of a task's AGENTS.md, without its heading, cut to `most`; "" when it has
    none. The section ends at the next heading of its level or higher."""
    m = _STANDS.search(text or "")
    if m is None:
        return ""
    level = len(m.group(1)) if m.group(1) else 6
    body = text[m.end():]
    # A bold-line section ends at the next heading of any level.
    end = re.search(r"^#{1," + str(level) + r"}\s", body, re.M)
    section = body[:end.start()] if end else body
    section = re.sub(r"\n{3,}", "\n\n", section).strip()
    if len(section) > most:
        cut = section[:most].rsplit("\n", 1)[0] if "\n" in section[:most] else section[:most]
        section = cut.rstrip() + "\n(cut here; the rest is in the task's AGENTS.md)"
    return section


# --- what memory holds about the task's decisions -------------------------------------------------

def _day(value) -> str:
    try:
        return value.strftime("%-d %b")
    except Exception:  # noqa: BLE001
        return ""


def _line(text: str) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= LINE_CHARS else t[:LINE_CHARS - 3].rstrip() + "..."


def _where(item: dict) -> str:
    """Where an item came from, in a few words: the person in a chat, a chat, or a file of the task."""
    from .synapse import said

    key = str(item.get("source_key") or "")
    if said.SAID in key:
        return "the person, in a chat"
    if key.startswith("chat:"):
        return "a chat"
    title = str(item.get("title") or "")
    return title.split(": ", 1)[-1][:60] if title else "a file"


def _person_words(item: dict) -> str:
    """The person's own words of an item kept by `said.keep` (its text after the line saying who and where)."""
    raw = str(item.get("raw") or "")
    return raw.split("\n\n", 1)[1] if "\n\n" in raw else raw


def from_memory(ds: dict | None, task) -> dict:
    """{"current": [...], "replaced": [...], "said": [...]}, lines about the task's decisions in Synapse Master:
    decisions nothing replaced, newest first; decisions replaced lately, with what replaced them; and the
    person's own words that decided something in the task's chats."""
    from . import decision_words
    from .synapse import db, said

    out = {"current": [], "replaced": [], "said": []}
    if ds is None or task is None:
        return out
    ids = said.family_of(task)
    rows = db.rows(
        "SELECT i.id, i.title, i.raw, i.source_key, i.said_at, i.stored_at, i.xray FROM synapse.item i "
        "WHERE i.dataset_id = %s AND i.meta->>'task' = ANY(%s) AND i.deleted_at IS NULL AND i.alias_of IS NULL "
        "AND (i.xray IS NOT NULL OR i.source_key LIKE %s) "
        "ORDER BY coalesce(i.said_at, i.stored_at) DESC LIMIT 300", (ds["id"], ids, "%" + said.SAID + "%"))
    if not rows:
        return out
    notes = {}
    for n in db.rows("SELECT item_id, claim_idx, note, by_item, changed_on, made_at FROM synapse.claim_note "
                     "WHERE dataset_id = %s AND item_id = ANY(%s::uuid[])", (ds["id"], [r["id"] for r in rows])):
        notes[(str(n["item_id"]), int(n["claim_idx"]))] = n
    by_ids = {str(n["by_item"]) for n in notes.values() if n.get("by_item")}
    by = {str(r["id"]): r for r in db.rows(
        "SELECT id, title, raw, source_key FROM synapse.item WHERE dataset_id = %s AND id = ANY(%s::uuid[])",
        (ds["id"], sorted(by_ids) or [rows[0]["id"]]))}
    seen: set[str] = set()
    for r in rows:
        if said.SAID in str(r.get("source_key") or ""):
            words = _person_words(r)
            key = " ".join(words.lower().split())
            if decision_words.decides(words) and len(out["said"]) < MOST_LINES and key not in seen:
                seen.add(key)
                out["said"].append(_line(f"{_day(r.get('said_at'))}: \"{decision_words.quote(words, LINE_CHARS)}\""))
        for i, c in enumerate(((r.get("xray") or {}).get("claims")) or []):
            if c.get("k") != "decision":
                continue
            text = " ".join(str(c.get("c") or "").split())
            if not text or text.lower() in seen:
                continue
            seen.add(text.lower())
            note = notes.get((str(r["id"]), i))
            if note is None:
                if len(out["current"]) < MOST_LINES:
                    out["current"].append(_line(f"{text} ({_where(r)}, {_day(r.get('said_at') or r.get('stored_at'))})"))
                continue
            if note.get("note") != "replaced" or len(out["replaced"]) >= MOST_LINES:
                continue
            made = note.get("made_at")
            if made is not None and time.time() - made.timestamp() > REPLACED_DAYS * 86400:
                continue
            newer = by.get(str(note.get("by_item") or ""))
            said_now = ""
            if newer is not None:
                said_now = (f" by the person's words \"{_line(_person_words(newer))[:160]}\""
                            if said.SAID in str(newer.get("source_key") or "") else f" by {_where(newer)}")
            out["replaced"].append(_line(f"{text} ({_where(r)}): replaced {note.get('changed_on') or ''}{said_now}"))
    return out


# --- the flags: a decision said in a task's chat that its record does not hold yet ----------------------

_LOCK = threading.Lock()


def _flags() -> dict:
    try:
        from .models.memory import AppState

        raw = AppState.objects.filter(key=FLAGS).values_list("value", flat=True).first()
        got = json.loads(raw) if raw else {}
        return got if isinstance(got, dict) else {}
    except Exception:  # noqa: BLE001 - nothing kept is read as nothing kept
        log.exception("the task record flags could not be read")
        return {}


def _keep_flags(value: dict) -> None:
    from .models.memory import AppState

    AppState.objects.update_or_create(key=FLAGS, defaults={"value": json.dumps(value)})


def flags_for(task, path: Path | None = None) -> list[dict]:
    """The decisions said in this task's chats that its record does not hold yet. A flag whose record changed
    since it was made is taken off: the record was updated."""
    if task is None:
        return []
    with _LOCK:
        every = _flags()
        mine = every.get(str(task.id)) or []
        if not mine:
            return []
        now = digest(path if path is not None else record_path(task))
        left = [f for f in mine if f.get("digest") == now]
        if len(left) != len(mine):
            if left:
                every[str(task.id)] = left
            else:
                every.pop(str(task.id), None)
            try:
                _keep_flags(every)
            except Exception:  # noqa: BLE001
                log.exception("the task record flags could not be kept")
        return left


def flag(task, chat_id: str, quote: str, now_digest: str) -> None:
    with _LOCK:
        every = _flags()
        mine = [f for f in (every.get(str(task.id)) or []) if f.get("quote") != quote]
        mine.append({"quote": quote, "chat": chat_id, "at": time.time(), "digest": now_digest})
        every[str(task.id)] = mine[-MOST_FLAGS:]
        _keep_flags(every)


_OPEN: dict[str, dict] = {}


def turn_started(chat_id: str, words: str) -> dict | None:
    """When the person's message in a task's chat decides or corrects something, how the task's record stood
    as the turn began (kept until `turn_ended`). None for any other message."""
    from . import decision_words

    if not chat_id or not decision_words.decides(words):
        return None
    task = task_of_chat(chat_id)
    if task is None:
        return None
    path = record_path(task)
    snap = {"task": task, "path": path, "digest": digest(path), "quote": decision_words.quote(words),
            "at": time.time()}
    _OPEN[chat_id] = snap
    return snap


def turn_ended(chat_id: str, *, grace: float | None = None) -> None:
    """After the turn: the record is looked at again `GRACE_S` later, and a decision it does not hold is flagged."""
    snap = _OPEN.pop(chat_id, None)
    if snap is None:
        return
    wait = GRACE_S if grace is None else grace
    if wait <= 0:
        check(chat_id, snap)
        return
    timer = threading.Timer(wait, check, args=(chat_id, snap))
    timer.daemon = True
    timer.start()


def check(chat_id: str, snap: dict) -> bool:
    """True when the record changed since the turn began; else the decision is flagged and False."""
    try:
        now = digest(snap["path"])
        if now != snap["digest"]:
            return True
        task = snap["task"]
        flag(task, chat_id, snap["quote"], now)
        log.warning("task %s: the person decided something in chat %s (\"%s\") and the task's AGENTS.md was not "
                    "updated; flagged for the task's next turn", task.number or task.id, chat_id, snap["quote"][:120])
        return False
    except Exception:  # noqa: BLE001 - a check is never worth a turn
        log.exception("the task record check of chat %s failed", chat_id)
        return True


# --- the block ---------------------------------------------------------------------------------------

def block(chat_id: str, ds: dict | None = None, *, memory: bool = True) -> str:
    """What a turn of a task's chat (a fork's included) is told about the task's current decisions, or "".
    `ds` is the person's Synapse Master, the turn's own when not given; with `memory` False (Recall from memory
    off in the chat), the task's record alone."""
    task = task_of_chat(chat_id)
    if task is None:
        return ""
    if not memory:
        ds = None
    elif ds is None:
        try:
            from .synapse import chat as synapse_chat

            ds = synapse_chat.master_for_turn()
        except Exception:  # noqa: BLE001 - the record alone, then
            ds = None
    path = record_path(task)
    stands = where_this_stands(_read(path))
    try:
        mem = from_memory(ds, task)
    except Exception:  # noqa: BLE001 - the record alone, then
        log.exception("the decisions memory holds for task %s could not be read", task.id)
        mem = {"current": [], "replaced": [], "said": []}
    flags = flags_for(task, path)
    if not (stands or mem["current"] or mem["replaced"] or mem["said"] or flags):
        return ""
    name = f"task {task.number}, {task.title}" if task.number is not None else f"the task {task.title}"
    parts = [(f"The current decisions of {name}, read just now for this message whatever it is about. Where the "
              "task's other files, an older chat or memory say otherwise, these win, and a choice marked replaced "
              "is not the current one. A question or a \"maybe\" from the person decides nothing.")]
    if flags:
        parts.append("NOT YET IN THE TASK'S RECORD: the person said this in the task's chats and its AGENTS.md "
                     "was not updated. If it decides something about the task, write it under \"Where this "
                     "stands\" in this turn, quoting their words:\n" +
                     "\n".join(f"- \"{_line(f['quote'])}\"" for f in flags[-MOST_LINES:]))
    if mem["replaced"]:
        parts.append("REPLACED, NOT CURRENT:\n" + "\n".join("- " + x for x in mem["replaced"]))
    if mem["said"]:
        parts.append("THE PERSON'S OWN WORDS THAT DECIDED SOMETHING (newest first):\n" +
                     "\n".join("- " + x for x in mem["said"]))
    if stands:
        parts.append("WHERE THIS STANDS (from the task's AGENTS.md):\n" + stands)
    if mem["current"]:
        parts.append("DECISIONS IN MEMORY NOTHING HAS REPLACED (newest first):\n" +
                     "\n".join("- " + x for x in mem["current"]))
    text = "\n\n".join(parts)
    if len(text) > MOST_CHARS:
        text = text[:MOST_CHARS].rsplit("\n", 1)[0].rstrip() + "\n(cut to stay short)"
    return text
