"""Where a chat's Claude Code session works, and the record Claude Code keeps of it.

Part of `one/claude_chat.py`: what a chat's and a session's id may be, the folder a chat's session works in
(`folder_for`), a session's own file carried to another folder (`_carry_session`), and one tool call read
back from it, whole (`call_kept`).
"""
from __future__ import annotations

import contextlib
import json
import re
from pathlib import Path
from typing import Any

from . import rules
from .claude_chat_account import USER_ID, session_env
from .claude_chat_reading import _said

#: The most of one call's result `call_kept` hands over, in characters.
CALL_MOST = 200_000
#: A chat id, as Rouh makes them: what may name a folder.
CHAT_ID = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
#: A session id, as Claude Code makes them.
SESSION_ID = re.compile(r"^[0-9a-fA-F-]{8,64}$")


def folder_for(settings, chat: str, where: str, user: str) -> Path:
    """Where a free chat's session works: the workspace (the core allows it only to the owner), or a
    folder of the chat's own, among its person's own."""
    if where == "workspace" and settings.workspace and Path(settings.workspace).is_dir():
        return Path(settings.workspace)
    if not CHAT_ID.match(chat or "") or not USER_ID.match(user or ""):
        raise rules.Refused("claude_chat needs a chat id and its user")
    for base in (Path(settings.runs_dir) / "free-chat", Path.home() / ".local/share/rouh-free-chat"):
        try:
            folder = base / user / chat
            folder.mkdir(parents=True, exist_ok=True)
            return folder
        except OSError:
            continue
    raise rules.Refused("there is no folder this program may write a free chat's session in")


def _carry_session(env: dict[str, str], session: str, cwd: Path) -> None:
    """A session carried on in another folder than the one it was started in (a chat moved from its own
    folder into the workspace): its file copied to where Claude Code looks for it now, so it remembers."""
    if not session:
        return
    home = Path(env.get("CLAUDE_CONFIG_DIR") or Path(env.get("HOME") or Path.home()) / ".claude")
    projects = home / "projects"
    here = projects / "".join(c if c.isalnum() else "-" for c in str(cwd)) / f"{session}.jsonl"
    if here.exists():
        return
    with contextlib.suppress(OSError, StopIteration):
        found = next(projects.glob(f"*/{session}.jsonl"))
        here.parent.mkdir(parents=True, exist_ok=True)
        here.write_bytes(found.read_bytes())


def call_kept(settings, *, chat_id: str, user: str, connection: str = "own", session: str = "",
              call: str = "") -> dict[str, Any]:
    """One tool call of a chat, whole, as Claude Code's own record of the session keeps it: what it was given,
    what came back, when each was, and the words of the thinking before it (Claude Code often keeps none).
    ``{}`` when no record of this chat holds it. Only the session's own file is read, or, for a chat that has
    since begun another session, the files of folders named after the chat."""
    if not CHAT_ID.match(chat_id or "") or not re.fullmatch(r"[A-Za-z0-9_.:-]{4,160}", call or ""):
        return {}
    env = session_env(settings, user, connection)
    projects = Path(env.get("CLAUDE_CONFIG_DIR") or Path(env.get("HOME") or Path.home()) / ".claude") / "projects"
    files = list(projects.glob(f"*/{session}.jsonl")) if session and SESSION_ID.match(session) else []
    named = "".join(c if c.isalnum() else "-" for c in chat_id)
    files += [p for p in projects.glob(f"*{named}/*.jsonl") if p not in files]
    needle = call.encode()
    for path in files:
        thinking, asked, made = [], {}, []
        mid = ""
        try:
            with path.open("rb") as f:
                for raw in f:
                    # A long session is tens of megabytes: only the lines that can matter are read as JSON.
                    if needle not in raw and b'"thinking"' not in raw:
                        continue
                    with contextlib.suppress(ValueError, AttributeError, TypeError):
                        event = json.loads(raw)
                        message = event.get("message") or {}
                        content = message.get("content")
                        for b in content if isinstance(content, list) else []:
                            kind = b.get("type")
                            if kind == "thinking" and not asked:
                                if message.get("id") != mid:
                                    mid, thinking = str(message.get("id") or ""), []
                                thinking.append(str(b.get("thinking") or ""))
                            elif kind == "tool_use" and b.get("id") == call:
                                asked = {"name": str(b.get("name") or ""), "input": b.get("input"),
                                         "at": str(event.get("timestamp") or "")}
                                made = thinking if message.get("id") == mid else []
                            elif kind == "tool_result" and b.get("tool_use_id") == call and asked:
                                return {**asked, "output": _said(b.get("content"))[:CALL_MOST],
                                        "cut": len(_said(b.get("content"))) > CALL_MOST,
                                        "ok": not b.get("is_error"), "ended": str(event.get("timestamp") or ""),
                                        "thought": bool(made), "thinking": "\n\n".join(t for t in made if t.strip())}
        except OSError:
            continue
        if asked:
            return {**asked, "thought": bool(made), "thinking": "\n\n".join(t for t in made if t.strip())}
    return {}
