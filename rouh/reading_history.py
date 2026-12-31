"""A chat's own history, by what it is made of, as its next message sends it (`rouh/reading.py`).

The person's words, Rouh's replies, tool calls and their results, and the notes of Rouh's own software in
their kinds, each with its tokens and its heaviest items (`_history_split`, `_history`).
"""
from __future__ import annotations

import re

from .reading_chats import _runtime
from .reading_settings import marks, parents_off
from .reading_words import _short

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

#: The whole history a chat sends, by what it is made of (`_history_split`), worked out once per state of it.
_SENT: dict[tuple, dict] = {}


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
