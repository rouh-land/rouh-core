"""What a Codex tool call ran and gave back, out of Codex's own transcript records.

The commands inside one of its scripts, and a result as the terminal showed it: the JSON a
script's output holds read back into what the command printed, also when Codex cut it short.

Pure reading, used by :class:`one.transcripts_reading.Reading`.
"""
from __future__ import annotations

import contextlib
import json
import re
from typing import Any

from .transcripts_lines import _result_text

#: A command inside a Codex script: ``exec_command({"cmd": "..."})``, with or
#: without quotes round the key.
_CODEX_CMD = re.compile(r'exec_command\(\{\s*"?cmd"?\s*:\s*"((?:[^"\\]|\\.)*)"')


def _json_string(body: str) -> str:
    """The inside of a JSON string, read; one cut off mid-escape is read up to it."""
    for end in range(len(body), max(len(body) - 6, 0) - 1, -1):
        try:
            return str(json.loads('"' + body[:end] + '"'))
        except ValueError:
            continue
    return body


#: What Codex puts before a result it cut short for the model.
_CODEX_CUT = re.compile(r"Warning: truncated output \([^)]*\)\nTotal output lines: \d+\n\n")
#: A command's output inside a Codex result, whose end may have been cut off.
_CODEX_OUTPUT = re.compile(r'"output":"((?:[^"\\]|\\.)*)("?)')


def _codex_output(out: Any) -> str:
    """What a Codex tool call gave back, as the terminal showed it.

    A command's result inside a script's output is JSON, and here it is what
    the command printed instead, with its exit code when that was not 0. When
    Codex cut a result short, the JSON is cut too, so what can be read of it
    is read.
    """
    if isinstance(out, dict):
        out = out.get("content") or out.get("output") or ""
    blocks = [{"type": "text", "text": out}] if isinstance(out, str) else out
    shown = []
    for block in blocks if isinstance(blocks, list) else []:
        if not isinstance(block, dict):
            continue
        if block.get("type") in ("image", "input_image"):
            shown.append("[a picture]")
            continue
        if block.get("type") not in ("text", "input_text", "output_text"):
            continue
        text = str(block.get("text") or "")
        if re.match(r"Script completed\nWall time [^\n]*\nOutput:\n?$", text):
            continue
        body = _CODEX_CUT.sub("", text, count=1)
        parsed: Any = None
        with contextlib.suppress(ValueError):
            parsed = json.loads(body)
        if isinstance(parsed, dict):
            text = _codex_value(parsed)
        elif body.lstrip().startswith("{") and _CODEX_OUTPUT.search(body):
            text = "\n\n".join(_json_string(m.group(1)) + ("" if m.group(2) else "\n[cut short]")
                                for m in _CODEX_OUTPUT.finditer(body))
        if text.strip():
            shown.append(text.strip())
    return "\n\n".join(shown)


def _codex_value(value: dict[str, Any]) -> str:
    """A result inside a Codex script's output: what the command printed."""
    if isinstance(value.get("result"), dict):
        value = value["result"]
    if isinstance(value.get("value"), dict):
        value = value["value"]
    if isinstance(value.get("output"), str):
        text = value["output"].rstrip()
        code = value.get("exit_code")
        if code not in (0, None):
            text = (text + f"\n[exit code {code}]").strip()
        elif not text and value.get("session_id") and "exit_code" not in value:
            text = "[still running]"
        return text
    if isinstance(value.get("content"), list):
        # An MCP tool's answer.
        return _result_text(value["content"])
    if value.get("status") == "rejected":
        return str(value.get("reason") or "It failed.")
    return json.dumps(value, indent=1, ensure_ascii=False)
