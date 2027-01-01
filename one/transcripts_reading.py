"""A transcript's records as the items a person reads: Claude Code's and Codex's.

:class:`Reading` takes one record at a time and keeps the conversation it makes: what was
asked, what was answered, each tool call with its result, and what happened to it. It opens
no file and sends nothing: ``one/transcripts_follow.py`` feeds it a live file, and
``one/transcripts.py`` a whole one (``_calls_of``).
"""
from __future__ import annotations

import contextlib
import json
import re
from typing import Any

from .transcripts_codex import _CODEX_CMD, _codex_output, _json_string
from .transcripts_lines import (_ANSI, _REMINDER, _clean, _relative, _result_text, _short, _tag,
                                sent, tool_line, tool_name)


class Reading:
    """One transcript, record by record, as the items a person reads.

    An item is a dict with an ``id`` and a ``kind``:

    ``prompt``    what the run was asked: ``text``, and ``queued`` for a message
                  typed while it was working
    ``reply``     what it said, as Markdown: ``text``
    ``thinking``  what it thought, when the transcript has the words: ``text``
    ``tool``      one tool call: ``name``, ``line``, ``detail``, ``diff``, and
                  once it is back ``done``, ``error`` and ``result``
    ``note``      something that happened to the conversation: ``text``, and
                  ``error`` when it is the agent saying it could not go on

    A command the person typed into the terminal itself, a ``!`` command or a
    slash command, is a tool call too, with what it printed as its result, so
    everything the terminal showed is here.

    ``feed`` takes one record and hands back the items it added or changed.
    Items are kept whole; ``sent`` cuts them for sending.
    """

    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self._by_id: dict[str, dict[str, Any]] = {}
        self.cwd: str | None = None
        #: The command typed into the terminal whose output comes next.
        self._typed: dict[str, Any] | None = None

    def snapshot(self) -> list[dict[str, Any]]:
        return [sent(item) for item in self.items]

    def whole(self, item_id: str) -> dict[str, Any] | None:
        """One item with nothing cut from it, for a reader who asked for all of it."""
        item = self._by_id.get(item_id)
        return dict(item) if item is not None else None

    def _add(self, item: dict[str, Any], changed: list[dict[str, Any]]) -> None:
        if item["id"] in self._by_id:
            return
        self._by_id[item["id"]] = item
        self.items.append(item)
        changed.append(item)

    def feed(self, record: dict[str, Any]) -> list[dict[str, Any]]:
        changed: list[dict[str, Any]] = []
        if not isinstance(record, dict):
            return changed
        if "payload" in record and record.get("type") in (
                "response_item", "session_meta", "event_msg", "turn_context"):
            self._codex(record, changed)
            return changed
        if record.get("isSidechain"):
            return changed
        if record.get("cwd"):
            self.cwd = str(record["cwd"])
        kind = record.get("type")
        if kind == "user":
            self._user(record, changed)
        elif kind == "assistant":
            self._assistant(record, changed)
        elif kind == "attachment":
            self._attachment(record, changed)
        return changed

    # -- Claude Code ---------------------------------------------------------------

    def _user(self, r: dict[str, Any], changed: list) -> None:
        uid = str(r.get("uuid") or len(self.items))
        at = r.get("timestamp")
        content = (r.get("message") or {}).get("content")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    self._result(block, r, changed)
            texts = [str(b.get("text") or "") for b in content
                     if isinstance(b, dict) and b.get("type") == "text"]
            pictures = sum(1 for b in content if isinstance(b, dict) and b.get("type") == "image")
        else:
            texts, pictures = [str(content or "")], 0
        text = _clean("\n\n".join(t for t in texts if not t.lstrip().startswith("<system-reminder>")))
        if r.get("isCompactSummary"):
            self._add({"id": uid, "kind": "note", "at": at,
                       "text": "The conversation was summarised here, to make room."}, changed)
            return
        if text.startswith("Stop hook feedback:"):
            # The program's own words at the end of a turn: carry on, or commit.
            self._add({"id": uid, "kind": "prompt", "at": at, "from": "program",
                       "text": text[len("Stop hook feedback:"):].strip()}, changed)
            return
        if r.get("isMeta") or (not text and not pictures):
            return
        if text.startswith("<task-notification>"):
            said = _tag(text, "summary") or "A background task finished."
            self._add({"id": uid, "kind": "note", "at": at, "text": said}, changed)
            return
        if text.startswith("<command-name>"):
            # A slash command typed into the terminal: what it printed follows.
            name = _tag(text, "command-name") or "a command"
            args = _tag(text, "command-args")
            self._typed = {"id": uid, "kind": "tool", "at": at, "name": name,
                           "line": _short(args), "detail": args if "\n" in args else "",
                           "diff": False, "done": True, "error": False, "result": ""}
            self._add(self._typed, changed)
            return
        if text.startswith("<bash-input>"):
            # A `!` command typed into the terminal, run as it is.
            command = _tag(text, "bash-input")
            self._typed = {"id": uid, "kind": "tool", "at": at, "name": "Shell",
                           "line": _short(command), "detail": command if "\n" in command else "",
                           "diff": False, "done": False}
            self._add(self._typed, changed)
            return
        if text.startswith(("<bash-stdout>", "<bash-stderr>",
                            "<local-command-stdout>", "<local-command-stderr>")):
            # Unclean: the colours are taken out, not left as stray letters.
            self._printed(uid, at, _REMINDER.sub("", "\n\n".join(texts)), changed)
            return
        if text.startswith("<command-message>"):
            return
        if text.startswith("[Request interrupted"):
            self._add({"id": uid, "kind": "note", "at": at, "text": "Interrupted."}, changed)
            return
        if pictures:
            mark = "[a picture]" if pictures == 1 else f"[{pictures} pictures]"
            text = (text + "\n\n" + mark).strip()
        self._add({"id": uid, "kind": "prompt", "at": at, "text": text}, changed)

    def _printed(self, uid: str, at: Any, text: str, changed: list) -> None:
        """What a command typed into the terminal printed there, as its result."""
        out = "\n".join(part for part in (
            _ANSI.sub("", _tag(text, name)).strip() for name in
            ("bash-stdout", "local-command-stdout", "bash-stderr", "local-command-stderr")) if part)
        failed = not (_tag(text, "bash-stdout") or _tag(text, "local-command-stdout")) and bool(out)
        item = self._typed
        self._typed = None
        if item is None:
            if out:
                self._add({"id": uid, "kind": "note", "at": at, "error": failed, "text": out}, changed)
            return
        item.update(done=True, error=failed, result=out)
        if item not in changed:
            changed.append(item)

    def _assistant(self, r: dict[str, Any], changed: list) -> None:
        uid = str(r.get("uuid") or len(self.items))
        at = r.get("timestamp")
        message = r.get("message") or {}
        content = message.get("content")
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        for i, block in enumerate(content if isinstance(content, list) else []):
            if not isinstance(block, dict):
                continue
            kind = block.get("type")
            if kind == "text":
                text = str(block.get("text") or "").strip()
                if not text or text == "(no content)":
                    continue
                if r.get("isApiErrorMessage") or message.get("model") == "<synthetic>":
                    if r.get("isApiErrorMessage"):
                        self._add({"id": f"{uid}:{i}", "kind": "note", "at": at, "error": True,
                                   "text": _short(text, 400)}, changed)
                    continue
                self._add({"id": f"{uid}:{i}", "kind": "reply", "at": at,
                           "text": text}, changed)
            elif kind == "thinking" and str(block.get("thinking") or "").strip():
                self._add({"id": f"{uid}:{i}", "kind": "thinking", "at": at,
                           "text": str(block["thinking"]).strip()}, changed)
            elif kind in ("tool_use", "server_tool_use"):
                name = str(block.get("name") or "a tool")
                line, detail, diff = tool_line(name, block.get("input"), self.cwd)
                self._add({"id": str(block.get("id") or f"{uid}:{i}"), "kind": "tool", "at": at,
                           "name": tool_name(name), "line": line,
                           "detail": detail, "diff": diff,
                           "done": False}, changed)

    def _result(self, block: dict[str, Any], r: dict[str, Any], changed: list) -> None:
        item = self._by_id.get(str(block.get("tool_use_id") or ""))
        if item is None or item.get("kind") != "tool":
            return
        text = _result_text(block.get("content")).strip()
        item.update(done=True, error=bool(block.get("is_error")),
                    result=text)
        if item not in changed:
            changed.append(item)

    def _attachment(self, r: dict[str, Any], changed: list) -> None:
        a = r.get("attachment") or {}
        if a.get("type") != "queued_command":
            return
        uid = str(r.get("uuid") or len(self.items))
        text = _clean(a.get("prompt"))
        if a.get("commandMode") == "prompt" and text:
            self._add({"id": uid, "kind": "prompt", "at": r.get("timestamp"), "queued": True,
                       "text": text}, changed)
        elif text.startswith("<task-notification>"):
            self._add({"id": uid, "kind": "note", "at": r.get("timestamp"),
                       "text": _tag(text, "summary") or "A background task finished."}, changed)

    # -- Codex ---------------------------------------------------------------------

    def _codex(self, r: dict[str, Any], changed: list) -> None:
        p = r.get("payload") or {}
        at = r.get("timestamp")
        if r.get("type") == "session_meta" and p.get("cwd"):
            self.cwd = str(p["cwd"])
        if r.get("type") == "event_msg":
            self._codex_event(r, p, changed)
            return
        if r.get("type") != "response_item":
            return
        kind = p.get("type")
        uid = str(p.get("id") or p.get("call_id") or f"codex-{len(self.items)}")
        if kind == "message":
            texts = [str(b.get("text") or "") for b in p.get("content") or []
                     if isinstance(b, dict) and b.get("type") in ("input_text", "output_text")]
            text = _clean("\n\n".join(texts))
            if not text:
                return
            if p.get("role") == "assistant":
                self._add({"id": uid + f":{len(self.items)}", "kind": "reply", "at": at,
                           "text": text}, changed)
            elif p.get("role") == "user" and not text.startswith(("<", "# AGENTS.md instructions")):
                self._add({"id": uid + f":{len(self.items)}", "kind": "prompt", "at": at,
                           "text": text}, changed)
        elif kind == "reasoning":
            words = "\n\n".join(str(s.get("text") or "") for s in p.get("summary") or []
                                if isinstance(s, dict)).strip()
            if words:
                self._add({"id": uid + f":{len(self.items)}", "kind": "thinking", "at": at,
                           "text": words}, changed)
        elif kind in ("function_call", "custom_tool_call", "local_shell_call"):
            name = str(p.get("name") or "shell")
            raw = p.get("arguments") if kind == "function_call" else p.get("input")
            args: Any = raw
            if isinstance(raw, str):
                with contextlib.suppress(ValueError):
                    args = json.loads(raw)
            if kind == "local_shell_call":
                args = (p.get("action") or {})
            command = ""
            if isinstance(args, dict):
                command = args.get("command") or args.get("cmd") or ""
                if isinstance(command, list):
                    command = " ".join(str(c) for c in command[2:] if c) \
                        if command[:2] in (["bash", "-lc"], ["sh", "-c"]) else " ".join(map(str, command))
            if not command and isinstance(args, str):
                # Codex's own code mode: a script that calls its tools, whose
                # commands are what a person wants to see (Codex 0.154).
                found = [_json_string(c) for c in _CODEX_CMD.findall(args)]
                command = "\n".join(c for c in found if c)
            if command:
                line, detail = _short(command), str(command)
            elif isinstance(args, str):
                files = re.findall(r"\*\*\* (?:Update|Add|Delete) File: ([^\n\\\"]+)", args)
                line = ", ".join(_relative(f, self.cwd) for f in files) or _short(args)
                detail = args
            else:
                line, detail, _ = tool_line(name, args, self.cwd)
            self._add({"id": str(p.get("call_id") or uid), "kind": "tool", "at": at,
                       "name": name, "line": line, "detail": detail,
                       "diff": False, "done": False}, changed)
        elif kind in ("function_call_output", "custom_tool_call_output", "local_shell_call_output"):
            item = self._by_id.get(str(p.get("call_id") or ""))
            if item is None:
                return
            out = p.get("output")
            if isinstance(out, dict):
                out = out.get("content") or out.get("output") or ""
            if isinstance(out, str):
                with contextlib.suppress(ValueError):
                    parsed = json.loads(out)
                    if isinstance(parsed, dict):
                        out = parsed.get("output") or out
            item.update(done=True, error=False, result=_codex_output(out))
            if item not in changed:
                changed.append(item)


    def _codex_event(self, r: dict[str, Any], p: dict[str, Any], changed: list) -> None:
        """What Codex says on its screen and nowhere else: that a turn ended in
        an error, such as its account being out of credits."""
        kind = p.get("type")
        at = r.get("timestamp")
        uid = f"codex-{len(self.items)}"
        if kind == "task_complete" and isinstance(p.get("error"), dict):
            said = str(p["error"].get("message") or "").strip() or "It stopped with an error."
            self._add({"id": uid, "kind": "note", "at": at, "error": True, "text": said}, changed)
        elif kind in ("error", "stream_error") and p.get("message"):
            self._add({"id": uid, "kind": "note", "at": at, "error": True,
                       "text": str(p["message"]).strip()}, changed)
        elif kind == "turn_aborted":
            self._add({"id": uid, "kind": "note", "at": at, "text": "Interrupted."}, changed)


def _calls_of(records: list[dict[str, Any]], agent: str) -> list[dict[str, Any]]:
    """The tool calls in a transcript's records, whole, each marked with whose they are."""
    reading = Reading()
    for record in records:
        reading.feed(record)
    out = []
    for item in reading.items:
        if item.get("kind") != "tool":
            continue
        name = str(item.get("name") or "")
        out.append({"name": name, "line": str(item.get("line") or ""),
                    "detail": "" if name in ("Write", "NotebookEdit") else
                    str(item.get("detail") or ""), "agent": agent})
    return out
