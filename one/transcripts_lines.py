"""The words of a transcript's items: a tool call as one line, and what is cut when sent.

Small pure helpers of the Read tab. What a tool call was for in one line, with what it
was given in full (``tool_line``); a tool's name as a person reads it; a result as text;
the terminal's own marks taken out of a message; and how much of a long text is sent at
first, with the rest said to be there (``trim``, ``sent``).

:class:`one.transcripts_reading.Reading` makes the items out of these, and
``one/transcripts_follow.py`` and ``one/transcripts.py`` send them.
"""
from __future__ import annotations

import html
import json
import re
from typing import Any

#: How much of a tool's input, and of what came back from it, is sent at first,
#: in characters. The rest is said to be there rather than sent: a run that
#: reads a long file would otherwise send megabytes to a phone that only asked
#: to read. The whole of it is kept, and sent when the reader asks for it
#: (``Reading.whole``): a Read tab that silently lost the middle of what the
#: terminal showed was fr_631835dca7bb, 27 September 2026.
INPUT_KEEP = 2400
RESULT_KEEP = 3200
#: A prompt or a reply is sent whole up to this, which no ordinary one reaches.
TEXT_KEEP = 60_000

#: Control characters, which a message pasted into Claude Code's box brings in
#: (the program clears the box with Ctrl-E Ctrl-U before it pastes).
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
#: A terminal's colours and cursor moves, which a ``!`` command's output keeps.
_ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")


def trim(text: str, keep: int) -> str:
    """The text, or its start and its end with how much is left out between."""
    text = str(text or "")
    if len(text) <= keep:
        return text
    head = keep * 3 // 4
    tail = keep - head
    gone = len(text) - keep
    return f"{text[:head].rstrip()}\n\n[{gone:,} more characters]\n\n{text[-tail:].lstrip()}"


#: Which text of an item is cut to how much when it is sent.
_KEEP = {"text": TEXT_KEEP, "detail": INPUT_KEEP, "result": RESULT_KEEP}


def sent(item: dict[str, Any]) -> dict[str, Any]:
    """An item as it is sent: each long text cut to its start and its end, and
    ``cut`` naming the ones that were, which ``Reading.whole`` sends whole."""
    out = dict(item)
    cut = []
    for field, keep in _KEEP.items():
        text = out.get(field)
        if isinstance(text, str) and len(text) > keep:
            out[field] = trim(text, keep)
            cut.append(field)
    if cut:
        out["cut"] = cut
    return out


def _clean(text: str) -> str:
    return _CONTROL.sub("", _REMINDER.sub("", str(text or ""))).strip()


def _tag(text: str, name: str) -> str:
    """What is inside the first ``<name>`` in the text."""
    found = re.search(f"<{re.escape(name)}>(.*?)</{re.escape(name)}>", text or "", re.S)
    return html.unescape(found.group(1)).strip() if found else ""


def _short(text: str, limit: int = 160) -> str:
    """One line of something, for a tool call's line."""
    line = next((part.strip() for part in str(text or "").splitlines() if part.strip()), "")
    return line if len(line) <= limit else line[:limit - 1].rstrip() + "…"


def _relative(path: str, cwd: str | None) -> str:
    path = str(path or "")
    if cwd and path.startswith(cwd.rstrip("/") + "/"):
        return path[len(cwd.rstrip("/")) + 1:]
    return path


def tool_name(name: str) -> str:
    """A tool's name as a person reads it: an MCP tool says whose it is."""
    if name.startswith("mcp__"):
        server, _, tool = name[5:].partition("__")
        return f"{server} {tool}".strip()
    return name


def tool_line(name: str, args: Any, cwd: str | None = None) -> tuple[str, str, bool]:
    """What a tool call was for, in one line, and what it was given, in full.

    The line is what the Read tab shows before anybody taps; the detail is
    what opens. ``diff`` says the detail is lines taken out and put in.
    """
    a = args if isinstance(args, dict) else {}
    path = _relative(a.get("file_path") or a.get("notebook_path") or a.get("path") or "", cwd)
    if name == "Bash":
        return (_short(a.get("description") or a.get("command")),
                str(a.get("command") or ""), False)
    if name == "Read":
        span = ""
        if a.get("offset") or a.get("limit"):
            start = int(a.get("offset") or 1)
            span = f", from line {start}" + (f", {a['limit']} lines" if a.get("limit") else "")
        return path + span, "", False
    if name == "Write":
        return path, str(a.get("content") or ""), False
    if name in ("Edit", "MultiEdit"):
        edits = a.get("edits") if isinstance(a.get("edits"), list) else [a]
        lines: list[str] = []
        for edit in edits:
            if not isinstance(edit, dict):
                continue
            if lines:
                lines.append("")
            lines += ["- " + line for line in str(edit.get("old_string") or "").splitlines()]
            lines += ["+ " + line for line in str(edit.get("new_string") or "").splitlines()]
        return path, "\n".join(lines), True
    if name == "NotebookEdit":
        return path, str(a.get("new_source") or ""), False
    if name == "Grep":
        where = _relative(a.get("path") or "", cwd)
        return _short(str(a.get("pattern") or "") + (f"  in {where}" if where else "")), "", False
    if name == "Glob":
        return _short(a.get("pattern")), "", False
    if name == "WebFetch":
        return _short(a.get("url")), str(a.get("prompt") or ""), False
    if name == "WebSearch":
        return _short(a.get("query")), "", False
    if name in ("Agent", "Task"):
        return (_short(a.get("description") or a.get("subagent_type")),
                str(a.get("prompt") or ""), False)
    if name == "TodoWrite":
        todos = [t for t in (a.get("todos") or []) if isinstance(t, dict)]
        marks = {"completed": "[x]", "in_progress": "[~]"}
        return (f"{len(todos)} to-do{'s' if len(todos) != 1 else ''}",
                "\n".join(f"{marks.get(t.get('status'), '[ ]')} {t.get('content') or ''}"
                          for t in todos), False)
    if name == "Skill":
        return _short(a.get("skill") or a.get("command")), "", False
    if name == "ToolSearch":
        return _short(a.get("query")), "", False
    # Anything else, an MCP tool among them: its first short string says what
    # it was for, and the whole input is the detail.
    first = next((v for k, v in a.items() if isinstance(v, str) and v.strip()
                  and k not in ("ref", "element_ref")), "")
    detail = json.dumps(a, indent=1, ensure_ascii=False) if a else ""
    return _short(first), detail if detail != "{}" else "", False


def _result_text(content: Any) -> str:
    """What a tool gave back, as text. A picture is said to be one."""
    if isinstance(content, str):
        return content
    parts = []
    for block in content if isinstance(content, list) else []:
        if not isinstance(block, dict):
            continue
        if block.get("type") in ("text", "input_text", "output_text"):
            parts.append(str(block.get("text") or ""))
        elif block.get("type") == "image":
            parts.append("[a picture]")
    return "\n".join(parts)
