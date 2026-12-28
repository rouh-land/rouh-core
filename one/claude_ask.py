"""One question asked of Claude Code, on the worker's own Claude sign-in, for Rouh's core.

Petar, 1 December 2026: "it seems that all trials are based on the API and chat and they ramp up
quite a lot of cost. can you move testing trials to claude code please?" A use on the Models page
marked to ask Claude Code (`Use.claude_code`, `rouh/modeldefaults.py`: the Trials tester, its
matcher, writer, discussion and step names) is not sent to Anthropic's per-use API by the LLM
service (`rouh/llm.py`). The core asks this program instead (``claude_ask``, which only Rouh's own
connection may send, `one/rules.py`), and this program, which runs as the worker's user, asks
Claude Code in print mode with nothing but the question:

* the question goes in as Claude Code's own stream-json input, so a screenshot reaches the model
  as a picture, exactly as it did through the API;
* ``--system-prompt-file`` replaces Claude Code's own system prompt with the caller's, ``--tools ""``
  gives it no tools, ``--strict-mcp-config`` no MCP servers, ``--setting-sources user`` only the
  user's settings (which is where the subscription's sign-in is, `one/claude_signin.py`), and it
  runs in an empty folder of its own, so no repository's instructions are read;
* ``--no-session-persistence`` keeps no transcript of it.

What comes back is the words, the model that said them, why it stopped (a refusal is said as
``stop_reason`` "refusal" with no words, not as an error, so the core can ask another model), the
tokens, and what the same call would have cost at list prices (Claude Code's own
``total_cost_usd``), which is what a subscription does not charge.

A refusal also hands back what the model had written before its safeguards stopped it, each time it
was asked, and why it was stopped (``refusal``: the category, such as "reasoning_extraction", the
provider's explanation and its request id). Petar, 2 December 2026: "find out why opus refuses ...
see what it responded". Until then the words were thrown away with the transcript, and nobody could
say why Opus 5.5 stopped 25 of Helia's 27 steps on rouh.land (task 212).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

from . import rules
from .claude_signin import claude_binary

#: The longest one question may take, whatever the caller asks for.
MOST_SECONDS = 600
#: The levels Claude Code's ``--effort`` takes.
EFFORTS = ("low", "medium", "high", "xhigh", "max")
#: How much of what a refused model wrote is kept, each time it was asked.
WRITTEN_KEPT = 12000


def find_claude(configured: str = "") -> str:
    """Claude Code for this user: the program's own setting, else the sign-in's, else the PATH."""
    for place in (configured, claude_binary(), shutil.which("claude") or ""):
        if place and os.path.isfile(place) and os.access(place, os.X_OK):
            return place
    return ""


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(str(p.get("text") or "") for p in content or [] if isinstance(p, dict) and p.get("type") == "text")


def one_message(messages: Any) -> dict[str, Any]:
    """The question as one user message of Claude Code's stream-json input. Print mode takes the
    person's side only, so earlier turns, if there are any, are put before the last one as words."""
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    if not isinstance(messages, list) or not messages:
        raise rules.Refused("claude_ask needs a question")
    last = messages[-1]
    content = last.get("content") if isinstance(last, dict) else None
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    if not isinstance(content, list) or not content:
        raise rules.Refused("claude_ask needs a question")
    earlier = [m for m in messages[:-1] if isinstance(m, dict)]
    if earlier:
        said = "\n\n".join(f"{'You' if m.get('role') == 'assistant' else 'They'} said:\n{_text_of(m.get('content'))}"
                           for m in earlier)
        content = [{"type": "text", "text": f"Earlier in this conversation:\n\n{said}\n\nNow:"}, *content]
    return {"type": "user", "message": {"role": "user", "content": content}}


def read_answer(out: str) -> dict[str, Any]:
    """Claude Code's stream-json output, as what the core is handed back."""
    result: dict[str, Any] = {}
    stop = ""
    model = ""
    #: What the model itself wrote in each message, by the message's id, in order: on a refusal, the words it
    #: had written before it was stopped, once for each time Claude Code asked it.
    written: dict[str, str] = {}
    why: dict[str, Any] = {}
    billed: dict[str, Any] = {}
    full: dict[str, Any] = {}
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "assistant":
            message = event.get("message") or {}
            said_by = str(message.get("model") or "")
            if said_by and not said_by.startswith("<"):
                model = said_by or model
                mid = str(message.get("id") or len(written))
                written[mid] = written.get(mid, "") + _text_of(message.get("content"))
            stop = str(message.get("stop_reason") or stop)
            details = message.get("stop_details") or {}
            if isinstance(details, dict) and details.get("type") == "refusal":
                why.setdefault("category", str(details.get("category") or ""))
                why.setdefault("explanation", str(details.get("explanation") or ""))
        elif event.get("type") == "system" and event.get("subtype") == "model_refusal_no_fallback":
            why["category"] = str(event.get("api_refusal_category") or why.get("category") or "")
            why["explanation"] = str(event.get("api_refusal_explanation") or why.get("explanation") or "")
            why["request_id"] = str(event.get("request_id") or "")
        elif event.get("type") == "result":
            result = event
        elif event.get("type") == "rate_limit_event":
            info = event.get("rate_limit_info") or {}
            # How full the plan is, in its fullest window: memory's reading leaves the rest to the owner
            # (`rouh/plan_state.py`), and a sign-in that lasts a year can learn it nowhere else.
            for w in (info.get("unifiedWindows") or {}).values():
                share = w.get("utilization") if isinstance(w, dict) else None
                if isinstance(share, (int, float)) and share * 100 >= full.get("plan_used", 0):
                    full = {"plan_used": round(share * 100, 1), "plan_resets_at": int(w.get("resetsAt") or 0)}
            if info.get("isUsingOverage"):
                # The plan is used up and this answer is billed on top of it: the core is told, with when it is full again.
                billed = {"overage": True, "resets_at": int(info.get("resetsAt") or 0)}
    if not result:
        raise rules.Refused("Claude Code gave no answer")
    refused = str(result.get("stop_reason") or stop) == "refusal"
    if result.get("is_error") and not refused:
        raise rules.Refused(f"Claude Code could not answer: {str(result.get('result') or result.get('terminal_reason') or 'an error')[:300]}")
    used = result.get("modelUsage") or {}
    tokens = {"input_tokens": 0, "output_tokens": 0}
    for name, u in used.items():
        model = model or name
        tokens["input_tokens"] += int(u.get("inputTokens") or 0) + int(u.get("cacheReadInputTokens") or 0) \
            + int(u.get("cacheCreationInputTokens") or 0)
        tokens["output_tokens"] += int(u.get("outputTokens") or 0)
    stop = str(result.get("stop_reason") or stop or "")
    if stop and stop not in ("end_turn", "stop_sequence"):
        tokens["stop_reason"] = stop
    if refused:
        # The model's own safeguards stopped it (Opus 5.5 on a trial's tester, 1 December 2026), after
        # Claude Code had already tried again by itself (`safety_stops`): said as a refusal with no
        # words, as the API says it, so the caller can ask another model. What it had written before
        # each stop, and why it was stopped, go with it (`refusal`).
        tokens["stop_reason"] = "refusal"
        tokens["safety_stops"] = int(result.get("safety_stops") or 0)
        said = str(result.get("result") or "")
        if not why.get("category"):
            found = re.search(r"Details: `\[([^\]]+)\]`", said)
            why["category"] = found.group(1) if found else ""
        if not why.get("request_id"):
            found = re.search(r"Request ID: (\S+)", said)
            why["request_id"] = found.group(1) if found else ""
        refusal = {"model": model, "safety_stops": tokens["safety_stops"], "category": why.get("category") or "",
                   "explanation": (why.get("explanation") or "")[:600], "request_id": why.get("request_id") or "",
                   "said": said.strip().splitlines()[0][:300] if said.strip() else "",
                   "written": [w[:WRITTEN_KEPT] for w in written.values()]}
        return {"text": "", "model": model, "usage": tokens, "list_usd": float(result.get("total_cost_usd") or 0),
                "ms": int(result.get("duration_ms") or 0), "refusal": refusal, **billed, **full}
    return {"text": str(result.get("result") or ""), "model": model, "usage": tokens,
            "list_usd": float(result.get("total_cost_usd") or 0), "ms": int(result.get("duration_ms") or 0), **billed,
            **full}


async def ask(*, system: str, messages: Any, model: str, effort: str = "", timeout: float = 300,
              claude: str = "") -> dict[str, Any]:
    """Ask Claude Code one question and hand back its answer (`read_answer`). Raises `rules.Refused`
    with a sentence when it cannot."""
    binary = find_claude(claude)
    if not binary:
        raise rules.Refused("Claude Code is not on this machine for the worker's user")
    question = json.dumps(one_message(messages))
    folder = tempfile.mkdtemp(prefix="claude-ask-")
    began = time.monotonic()
    try:
        prompt = Path(folder) / "system.md"
        prompt.write_text(system or "You answer the question you are asked.", encoding="utf-8")
        argv = [binary, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                "--no-session-persistence", "--strict-mcp-config", "--setting-sources", "user",
                "--tools", "", "--disable-slash-commands", "--system-prompt-file", str(prompt)]
        if model:
            argv += ["--model", model]
        if effort in EFFORTS:
            argv += ["--effort", effort]
        work = Path(folder) / "here"
        work.mkdir()
        proc = await asyncio.create_subprocess_exec(
            *argv, cwd=str(work), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, env={**os.environ, "DISABLE_AUTOUPDATER": "1"},
            limit=16 << 20)
        try:
            out, err = await asyncio.wait_for(proc.communicate(question.encode("utf-8") + b"\n"),
                                              min(max(float(timeout or 300), 10), MOST_SECONDS))
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(Exception):
                await proc.wait()
            raise rules.Refused(f"Claude Code took longer than {int(timeout)} seconds")
        try:
            got = read_answer(out.decode("utf-8", "replace"))
        except rules.Refused:
            said = err.decode("utf-8", "replace").strip().splitlines()
            if proc.returncode and said:
                raise rules.Refused(f"Claude Code could not answer: {said[-1][:300]}")
            raise
        got["ms"] = int((time.monotonic() - began) * 1000)
        return got
    finally:
        shutil.rmtree(folder, ignore_errors=True)
