"""A free chat's turn, answered by a Claude Code session on the Claude subscription of the person asking.

Petar, 3 December 2026: "Can I have an experimental chat that doesn't use API for messages but uses
claude code run. i want users though to have the same interface as normal chat, but behind it should
run as a claude code session ... basically we should be able to pass context, options etc."

So Rouh's core sends ``claude_chat`` (only its own connection may, `one/rules.py`) with the person's
message and the chat's options (`rouh/freechat.py`), and this asks Claude Code in print mode, as
`one/claude_ask.py` does for the Trials, with three differences:

* **it is a session**: the first turn starts one, and every later turn carries it on with
  ``--resume`` and the id the last one ended with, in the same folder (Claude Code keeps a session
  under the folder it ran in). A session that cannot be carried on any more (its file gone) is
  started again once, fresh, and the answer says so (``lost``);
* **it streams**: every word, every tool call and every tool's end is pushed to the core as it
  happens (``claude_chat_event``, with ``for`` the message's id), so the chat draws the answer as it
  comes, and the ``ok`` at the end carries the whole of it;
* **it has the chat's options**: the model and how hard it thinks, the folder it works in (a folder
  of its own, kept for the chat, or the workspace), what it may do (read only, edit files, or
  everything), a headless browser, and words added to its system prompt (who the person is, Rouh's
  rules for agents, and the chat's own instructions).

Stopping is the core closing its connection: the connection's free chats are cancelled
(`protocol.Client.close`), and the process is killed here on the way out.

**Each person's own subscription** (Petar, the same day: "I want other people to put their own
subscriptions to use it for their purposes"), kept to Anthropic's rules for Claude Code
(code.claude.com/docs/en/legal-and-compliance): only the person signs in, with their own subscription,
to the unmodified Claude Code program, and nothing here collects, keeps or passes on a Claude
credential.

* Every Rouh user has a Claude Code folder of their own (`config_dir`, ``CLAUDE_CONFIG_DIR``), private
  to this program's user, and their free chats run under it and nowhere else. There is no fallback to
  the worker's own sign-in, the owner's, or anybody else's, and no folder is shared between users.
* A session's environment (`session_env`) has no ``ANTHROPIC_*`` variable, no
  ``CLAUDE_CODE_OAUTH_TOKEN`` and nothing of the Claude Code that may have started this program, so it
  can only be the person's own sign-in, and it says nothing about who is calling that is not true.
* Signing in (`Account`, the message ``claude_account``) is Claude Code's own ``claude auth login``,
  run in that folder: what it prints is shown to the person as it is, a small terminal, and what they
  type there goes to its prompt, as a terminal's keys do. Nothing of it is written down or logged. Rouh
  only asks ``claude auth status`` whether that folder is signed in.
* A usage limit, a 429 or "Third-party apps now draw from your extra usage" is said in the chat as
  Claude Code said it, with when it resets (`limit_words`), and nothing is tried again on another
  account.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from . import rules
from .claude_ask import EFFORTS, find_claude

#: A Rouh user's id, as the core sends it: what may name their Claude Code folder.
USER_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
#: Variables a free chat's session never has: any of them could bill or sign in as somebody else, or say
#: something untrue about who is calling.
NEVER = ("CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR", "CLAUDECODE")
NEVER_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_", "AWS_BEARER_TOKEN_BEDROCK")
#: Words in Claude Code's own notices that are about usage or billing, which are always shown.
USAGE_WORDS = re.compile(r"extra usage|usage limit|rate.?limit|\b429\b|third-party apps|overage", re.I)
#: Said when the person's own Claude Code is not signed in; the core reads the start of it.
NOT_CONNECTED = "not-connected: Connect your Claude subscription to use Free Chat."
#: Said when Rouh's own Claude Code connection (Anatomy, Connections) is not signed in.
ROUH_NOT_CONNECTED = "not-connected-rouh: Rouh's Claude Code connection is not signed in."
#: The two connections a free chat can run on: Rouh's own, the one its code runs use and its administrator
#: signs in under Anatomy, Connections; or the person's own, in a folder of their own.
CONNECTIONS = ("rouh", "own")
#: What another Claude Code leaves in the environment of what it starts, which would say something untrue about
#: who is calling: taken off on either connection. A credential is not among them.
MARKERS = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_CHILD_SESSION",
           "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_EXECPATH", "CLAUDE_CODE_MESSAGING_SOCKET",
           "CLAUDE_CODE_MESSAGING_TOKEN", "CLAUDE_PID", "CLAUDE_EFFORT")


def config_dir(settings, user: str) -> Path:
    """This Rouh user's own Claude Code folder, made private on first use."""
    if not USER_ID.match(user or ""):
        raise rules.Refused("a free chat needs the Rouh user it belongs to")
    folder = Path(settings.data) / "free-chat" / "users" / user / "claude"
    folder.mkdir(parents=True, exist_ok=True)
    for f in (folder, folder.parent):
        with contextlib.suppress(OSError):
            os.chmod(f, 0o700)
    return folder


def session_env(settings, user: str, connection: str = "own") -> dict[str, str]:
    """The environment a free chat's Claude Code runs with.

    On Rouh's own connection, exactly what the program's runs and Claude questions have (`claude_ask`): this
    program's environment and the worker's own Claude Code folder, where the administrator signed it in
    under Connections, less only what another Claude Code left that would misname the caller. On the
    person's own: less every Anthropic key and token too, with their own folder as its configuration."""
    if connection == "rouh":
        env = {k: v for k, v in os.environ.items() if k not in MARKERS and k != "CLAUDE_CONFIG_DIR"}
        env["DISABLE_AUTOUPDATER"] = "1"
        return env
    env = {k: v for k, v in os.environ.items()
           if k not in NEVER and not k.startswith(NEVER_PREFIXES)}
    env["CLAUDE_CONFIG_DIR"] = str(config_dir(settings, user))
    env["DISABLE_AUTOUPDATER"] = "1"
    return env


#: Claude Code's own failure, which it writes as the model's words: "API Error: 529 {...}".
API_ERROR = re.compile(r"\s*API Error\b", re.I)


def retry_words(event: dict) -> str:
    """Claude Code trying a request again by itself, in one plain sentence (`rouh/plain_failure.py`)."""
    from rouh import plain_failure

    raw = " ".join(str(event.get(k) or "") for k in ("error_status", "error", "message"))
    why = plain_failure.reason(raw) or "Anthropic did not answer the first time"
    tries = ""
    with contextlib.suppress(TypeError, ValueError):
        most = int(event.get("max_retries") or 0)
        if most:
            tries = f" (it tries up to {most} times)"
    return f"{why[0].upper()}{why[1:]}, so Claude Code is trying again by itself{tries}. Nothing is wrong on your side."


def limit_words(text: str) -> str:
    """Claude Code's usage-limit words, with a reset time written as one a person reads."""
    def when(m):
        with contextlib.suppress(ValueError, OverflowError, OSError):
            return f"{m.group(1)} (resets {time.strftime('%a %d %b, %H:%M UTC', time.gmtime(int(m.group(2))))})"
        return m.group(0)
    return re.sub(r"(usage limit reached)\|(\d{9,11})", when, text, flags=re.I)


def limit_event(info: dict) -> str:
    """A rate-limit event Claude Code streams, in words, when it says the person is limited."""
    status = str(info.get("status") or "")
    if status in ("", "allowed", "allowed_warning"):
        return ""
    reset = info.get("resetsAt")
    at = ""
    with contextlib.suppress(TypeError, ValueError, OverflowError, OSError):
        at = " It resets " + time.strftime("%a %d %b, %H:%M UTC", time.gmtime(int(reset))) + "."
    window = str(info.get("rateLimitType") or "").replace("_", " ")
    if info.get("isUsingOverage") or str(info.get("overageStatus") or "") == "allowed":
        # The plan's own limit is reached and the answer goes on out of extra usage, which the person's own
        # account is billed for: said as exactly that.
        return (f"The plan's {window + ' ' if window else ''}limit is reached ({status}), so this answer draws from "
                f"extra usage, which Anthropic bills to the account Claude Code is signed in with.{at}")
    return f"Your Claude subscription is rate limited ({status}{', ' + window if window else ''}).{at}"

log = logging.getLogger("one.claude_chat")

#: The longest one turn may take, whatever the caller asks for.
MOST_SECONDS = 3600
#: What each "may" lets Claude Code do (`rouh/freechat.py`, MAY).
READ_TOOLS = ["Read", "Grep", "Glob", "LS", "WebSearch", "WebFetch", "TodoWrite", "Task"]
EDIT_TOOLS = READ_TOOLS + ["Edit", "MultiEdit", "Write", "NotebookEdit"]
#: How much of a tool's input and output is pushed with its line.
SHOWN = 400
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


def content_of(message: Any) -> list[dict]:
    """The person's message as Claude Code's stream-json user content: words and pictures. Anything
    else becomes a line of words naming it, since print mode takes nothing more."""
    if isinstance(message, str):
        message = [{"type": "text", "text": message}]
    out: list[dict] = []
    for block in message if isinstance(message, list) else []:
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind == "text" and str(block.get("text") or "").strip():
            out.append({"type": "text", "text": str(block["text"])})
        elif kind == "image" and isinstance(block.get("source"), dict):
            out.append({"type": "image", "source": block["source"]})
        elif kind == "document" and isinstance(block.get("source"), dict):
            out.append({"type": "document", "source": block["source"]})
    if not out:
        raise rules.Refused("claude_chat needs a message")
    return out


#: What "LLM Tools" off takes from Claude Code: the model's own web, code and browser (Chat Options, `rouh/reading.py`).
LLM_TOOLS = ("WebSearch", "WebFetch", "Bash", "mcp__playwright")


def tools_denied(tools: dict | None) -> tuple[bool, list[str]]:
    """What a chat's Chat Options take away from Claude Code (`rouh/claude_code_chats.py` sends ``tools``:
    ``rouh`` Rouh Tools, ``llm`` LLM Tools, each True unless turned off): (no tool at all, the tools denied).
    Nothing is taken when nothing is said, as a free chat's turn says nothing."""
    tools = tools if isinstance(tools, dict) else {}
    rouh, llm = tools.get("rouh", True) is not False, tools.get("llm", True) is not False
    if not rouh and not llm:
        return True, ["mcp__rouh", *LLM_TOOLS]
    return False, ([] if llm else list(LLM_TOOLS)) + ([] if rouh else ["mcp__rouh"])


def argv_for(binary: str, *, model: str, effort: str, may: str, system: str, session: str,
             browser: dict | None, mcp_file: str = "", as_job: bool = False,
             tools: dict | None = None) -> list[str]:
    """Claude Code's command line for one turn.

    ``as_job`` is an administrator's chat on Rouh's own connection, which starts as a run of theirs does
    (`runs.py` `_launch_agent`): every setting of the folder it works in (the workspace's CLAUDE.md, its
    skills and settings), and the machine's MCP servers merged with the folder's own (``mcp_file``,
    `Documents.seed_trust`), Rouh's tools among them.

    ``tools`` is what the chat's Chat Options leave it (`tools_denied`): a side turned off is denied to
    Claude Code whatever its permission mode, and with both off it has no built-in tool at all."""
    argv = [binary, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--include-partial-messages"]
    if not as_job:
        # Only the person's own settings (their folder's): a project's or the workspace's settings could
        # otherwise bring in an API key, a key helper or ANTHROPIC_* variables of somebody else's.
        argv += ["--strict-mcp-config", "--setting-sources", "user"]
    if model:
        argv += ["--model", model]
    if effort in EFFORTS:
        argv += ["--effort", effort]
    none, deny = tools_denied(tools)
    if may == "all":
        argv += ["--permission-mode", "bypassPermissions"]
    else:
        allowed = list(EDIT_TOOLS if may == "edit" else READ_TOOLS)
        if browser:
            allowed.append("mcp__playwright")
        if as_job:
            # Rouh's own tools, which Rouh rules on itself, call by call.
            allowed.append("mcp__rouh")
        allowed = [t for t in allowed if t not in deny]
        argv += ["--permission-mode", "acceptEdits" if may == "edit" else "default"]
        if allowed:
            argv += ["--allowedTools", ",".join(allowed)]
    if none:
        argv += ["--tools", ""]
    if deny:
        argv += ["--disallowedTools", ",".join(deny)]
    if mcp_file and (browser or as_job):
        argv += ["--mcp-config", mcp_file]
    if system.strip():
        argv += ["--append-system-prompt", system]
    if session:
        argv += ["--resume", session]
    return argv


def _short(value: Any) -> str:
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(value)
    return text if len(text) <= SHOWN else text[:SHOWN - 1] + "…"


def _said(content: Any) -> str:
    """What a tool result said, as words."""
    if isinstance(content, str):
        return content
    parts = []
    for p in content or []:
        if isinstance(p, dict) and p.get("type") == "text":
            parts.append(str(p.get("text") or ""))
        elif isinstance(p, dict) and p.get("type") == "image":
            parts.append("[a picture]")
    return "\n".join(parts)


class Reading:
    """Claude Code's stream-json output, line by line, as the events the core draws."""

    def __init__(self, push: Callable[[dict], Awaitable[None] | None], own: bool = True) -> None:
        self.push = push
        #: On the person's own connection, anything but their subscription stops the turn (`line`).
        self.own = own
        self.session = ""
        self.model = ""
        self.result: dict[str, Any] = {}
        #: Message ids whose words came as deltas, so the whole message does not draw them again.
        self.streamed: set[str] = set()
        self.current = ""
        self.text: list[str] = []
        self.tools = 0
        self.limited = False
        self.overage = False
        #: What Claude Code said it is signed in with, when it is not the person's own subscription.
        self.foreign = ""
        #: Whether Claude Code has said this turn that it is trying a request again (`retry_words`).
        self.retrying = False
        #: Claude Code's own "API Error: ..." line, held back from the answer's words (`line`).
        self.api_error = ""
        #: What Claude Code said it answers with (``apiKeySource`` of its ``init``): "none" for a subscription's
        #: sign-in, anything else an API key paid per use; "" until it has said.
        self.source = ""
        #: The usage of the call being answered now, as its stream says it (`_cost`).
        self.used: dict[str, Any] = {}

    def billing(self) -> str:
        """"plan" on a subscription's sign-in, "api" on an API key, "" until Claude Code has said."""
        return "" if not self.source else "plan" if self.source == "none" else "api"

    async def _cost(self, mid: str, model: str, usage: dict, more: bool) -> None:
        """On an API key, what one call has used so far, for the core to price as the answer goes on
        (`rouh/claude_code_paid.py` `Meter`); ``more`` when another call follows it. On a plan nothing is sent."""
        if self.billing() == "api" and mid and usage:
            await self._send({"k": "cost", "id": mid, "model": model or self.model, "usage": usage, "more": more})

    async def _send(self, event: dict) -> None:
        got = self.push(event)
        if asyncio.iscoroutine(got):
            await got

    async def line(self, raw: str) -> None:
        raw = raw.strip()
        if not raw.startswith("{"):
            return
        try:
            event = json.loads(raw)
        except ValueError:
            return
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            # Claude Code says what it is signed in with. Anything but the person's own subscription
            # ("none": no API key) and the turn stops here, before a word is asked.
            source = str(event.get("apiKeySource") or "none")
            self.source = source
            if self.own and source != "none":
                self.foreign = source
                return
            self.session = str(event.get("session_id") or self.session)
            self.model = str(event.get("model") or self.model)
            await self._send({"k": "session", "session": self.session, "model": self.model})
        elif kind == "stream_event":
            inner = event.get("event") or {}
            if inner.get("type") == "message_start":
                self.current = str((inner.get("message") or {}).get("id") or "")
                self.used = dict((inner.get("message") or {}).get("usage") or {})
                await self._cost(self.current, str((inner.get("message") or {}).get("model") or ""), self.used, False)
                if self.text and not self.text[-1].endswith("\n\n"):
                    # A new message after tools: its words start a paragraph of their own.
                    self.text.append("\n\n")
                    await self._send({"k": "text", "text": "\n\n"})
            elif inner.get("type") == "content_block_delta":
                delta = inner.get("delta") or {}
                if delta.get("type") == "text_delta" and delta.get("text"):
                    self.streamed.add(self.current)
                    self.text.append(str(delta["text"]))
                    await self._send({"k": "text", "text": str(delta["text"])})
            elif inner.get("type") == "message_delta":
                # The call's end: its last usage, and whether it asked for a tool, so another call follows.
                self.used.update({k: v for k, v in (inner.get("usage") or {}).items() if v is not None})
                await self._cost(self.current, "", self.used,
                                 (inner.get("delta") or {}).get("stop_reason") == "tool_use")
        elif kind == "assistant":
            message = event.get("message") or {}
            mid = str(message.get("id") or "")
            if event.get("parent_tool_use_id"):
                # A helper of Claude Code's own, whose calls are not streamed: counted from its messages.
                await self._cost(mid, str(message.get("model") or ""), message.get("usage") or {}, True)
            self.model = str(message.get("model") or self.model)
            for block in message.get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and API_ERROR.match(str(block.get("text") or "")):
                    # Claude Code's own failure, written as if the model had said it ("API Error: 529
                    # {...overloaded_error...}"): never the answer. Kept for `answer`, which says it plainly.
                    self.api_error = str(block["text"])
                    continue
                if block.get("type") == "text" and mid not in self.streamed and block.get("text"):
                    # No deltas came for this message (an older Claude Code): its words whole.
                    words = limit_words(str(block["text"]))
                    if self.text and not self.text[-1].endswith("\n\n"):
                        words = "\n\n" + words
                    self.text.append(words)
                    await self._send({"k": "text", "text": words})
                elif block.get("type") == "tool_use":
                    self.tools += 1
                    await self._send({"k": "tool", "id": str(block.get("id") or ""),
                                      "name": str(block.get("name") or "tool"),
                                      "input": _short(block.get("input") or {})})
        elif kind == "user":
            for block in (event.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    await self._send({"k": "tool_done", "id": str(block.get("tool_use_id") or ""),
                                      "ok": not block.get("is_error"),
                                      "out": _short(_said(block.get("content")))})
        elif kind == "rate_limit_event":
            # The person's subscription says it is limited: said in the chat, once a turn, as it is.
            info = event.get("rate_limit_info") or {}
            said = limit_event(info)
            if not said and info.get("isUsingOverage") and not self.overage:
                # Drawing from extra usage, which the person pays for: said, not hidden.
                self.overage = True
                reset = info.get("resetsAt")
                at = ""
                with contextlib.suppress(TypeError, ValueError, OverflowError, OSError):
                    at = " Your plan's own usage resets " + time.strftime("%a %d %b, %H:%M UTC", time.gmtime(int(reset))) + "."
                await self._send({"k": "limit", "text": "This answer draws from your extra usage, which Anthropic bills "
                                  "to your own account." + at})
            if said and not self.limited:
                self.limited = True
                await self._send({"k": "limit", "text": said})
        elif kind == "system" and USAGE_WORDS.search(json.dumps(event)) and event.get("subtype") != "init":
            # Anything else Claude Code says about usage or billing ("Third-party apps now draw from your extra
            # usage", a limit): shown as it said it.
            words = str(event.get("message") or event.get("text") or event.get("content") or event.get("subtype") or "")
            await self._send({"k": "limit", "text": limit_words(_short(words))})
        elif kind == "system" and "retry" in str(event.get("subtype") or ""):
            # Claude Code trying a request again by itself (a 429, an overloaded API): shown, never hidden,
            # in plain words and once a turn (task 232, R3): its first try again comes within seconds, so
            # a busy model is said within a minute, never as the raw "overloaded_error" once a try.
            if not self.retrying:
                self.retrying = True
                await self._send({"k": "busy", "text": retry_words(event)})
        elif kind == "result":
            self.result = event
            self.session = str(event.get("session_id") or self.session)

    def answer(self) -> dict[str, Any]:
        r = self.result
        used = r.get("modelUsage") or {}
        tokens = {"input_tokens": 0, "output_tokens": 0}
        for name, u in used.items():
            self.model = self.model or name
            tokens["input_tokens"] += int(u.get("inputTokens") or 0) + int(u.get("cacheReadInputTokens") or 0) \
                + int(u.get("cacheCreationInputTokens") or 0)
            tokens["output_tokens"] += int(u.get("outputTokens") or 0)
        said = limit_words("".join(self.text).strip())
        error = bool(r.get("is_error")) or (bool(self.api_error) and not said)
        if self.billing() == "api":
            # Paid by the token: the parts priced apart are said apart.
            for name, key in (("fresh_input", "inputTokens"), ("cache_read", "cacheReadInputTokens"),
                              ("cache_write", "cacheCreationInputTokens")):
                tokens[name] = sum(int(u.get(key) or 0) for u in used.values())
        return {"billing": self.billing(), "session": self.session, "model": self.model, "text": said or ("" if error else str(r.get("result") or "")),
                "error": limit_words(str(r.get("result") or self.api_error or r.get("subtype") or "an error"))[:600]
                if error else "",
                "usage": tokens, "list_usd": float(r.get("total_cost_usd") or 0), "turns": int(r.get("num_turns") or 0),
                "tools": self.tools}


async def _one_try(argv: list[str], cwd: Path, content: list[dict], push, timeout: float,
                   env: dict[str, str], own: bool = True, job: str = "",
                   holders: dict | None = None) -> tuple[Reading, int, str]:
    reading = Reading(push, own=own)
    proc = await asyncio.create_subprocess_exec(
        *argv, cwd=str(cwd), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE, env=env, limit=32 << 20)
    if job and holders is not None:
        # The session is its job's while it runs, as a run's holder is its run's: the run door and the
        # control socket know its every process by this (`Program.door_holders`), so Rouh's tools get the
        # job's own token and its way out is the job's.
        from . import peers

        holders[proc.pid] = (job, peers.started(proc.pid))
    err_lines: list[str] = []

    async def errors() -> None:
        assert proc.stderr is not None
        async for raw in proc.stderr:
            err_lines.append(raw.decode("utf-8", "replace").rstrip())
            del err_lines[:-20]

    async def talk() -> None:
        assert proc.stdin is not None and proc.stdout is not None
        message = {"type": "user", "message": {"role": "user", "content": content}}
        proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        await proc.stdin.drain()
        proc.stdin.close()
        async for raw in proc.stdout:
            await reading.line(raw.decode("utf-8", "replace"))
            if reading.foreign:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                break
        await proc.wait()

    eating = asyncio.ensure_future(errors())
    try:
        await asyncio.wait_for(talk(), timeout)
    except BaseException:
        # Stopped (the core closed its connection), or out of time: the session ends here.
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(proc.wait(), 10)
        raise
    finally:
        if holders is not None:
            holders.pop(proc.pid, None)
        with contextlib.suppress(Exception):
            await asyncio.wait_for(eating, 2)
    return reading, int(proc.returncode or 0), "\n".join(err_lines)


def _browser_config(folder: Path) -> str:
    """A config with the machine's headless browser and nothing else (mcp-servers.json)."""
    from . import agent_mcp

    servers = agent_mcp._mcp_servers(agent_mcp.MACHINE_MCP_SERVERS)
    browser = servers.get("playwright")
    if not browser:
        return ""
    path = folder / ".free-chat-mcp.json"
    path.write_text(json.dumps({"mcpServers": {"playwright": browser}}), encoding="utf-8")
    return str(path)


#: What a chat is told when its own copy of the workspace cannot be made because the disk is full.
DISK_FULL = ("the machine's disk is full. This chat's own copy of the workspace could not be made (No space left "
             "on device): free some space on the machine Rouh runs on, then send the message again")


def checkout_full(words: str) -> bool:
    """Whether a checkout failed because the disk (or its inodes, or a quota) ran out."""
    low = words.lower()
    return any(s in low for s in ("no space left on device", "disk quota exceeded", "enospc"))


def checkout_failed(words: str) -> str:
    """A failed checkout in words a person can read: git's first line of complaint, without the noise."""
    words = re.sub(r"^could not make the run's checkout:\s*", "", words.strip())
    lines = [ln.strip() for ln in words.splitlines() if ln.strip()]
    first = next((ln for ln in lines if ln.startswith("fatal:")), lines[0] if lines else "no reason was given")
    first = re.sub(r"^(fatal|error):\s*", "", first)
    return "this chat's own copy of the workspace could not be made: " + first[:240]


#: A free chat's job id, as the core makes it (`rouh/freechat.py` `job_of`).
JOB_ID = re.compile(r"^free-chat-[A-Za-z0-9_.-]{1,70}$")


#: How many times one answer's work goes back to its session to be merged before the person is told it waits.
MERGES = 2


def clashed(got) -> bool:
    """Whether a landing did not go through because the work collides with main, which its session can merge."""
    return isinstance(got, dict) and got.get("landed") is False and bool(got.get("clash")) \
        and not got.get("needs_person")


class Checkout:
    """An administrator's free chat's own checkout of the live workspace, as a run's is (Petar, 3 December
    2026: "the free chat doesn't have access to everything. is it in another workspace?").

    Until then a chat "in the workspace" worked in the worker's shared copy, ``settings.workspace``, which
    was on another run's branch and eleven days behind main, so a step made that day was not there, and
    nothing it changed reached the live workspace. Now it is a worktree of its own, made the way a run's
    is (`Documents.make_checkout`), at ``<runs>/<job>`` so its Claude Code session is found there turn
    after turn; brought up to main before every turn (`sync`); and landed after every turn through
    ``land.sh`` (`land`), which moves the live workspace Rouh serves.

    A landing that collides with what reached main meanwhile goes back to the chat's own session, which wrote
    the work and knows what it is for: it is told (`merge_words`), merges in this checkout, and the landing is
    tried again, in the same turn (`one/claude_live.py` `Pool._land`). Until 21 December 2026 it was asked of
    Rouh's merge pass, which runs where the landing does, the core, which has no Claude Code: every collision
    of a chat came back "not on this machine", its session was never told, and a page the person had been told
    was restored stayed off the live workspace for five hours."""

    def __init__(self, settings, docs, job: str, title: str = "") -> None:
        self.s, self.docs, self.job = settings, docs, job
        self.title = title or "Free Chat"
        self.path = Path(settings.runs_dir) / job
        self.base = ""
        #: The checkout's head and main's when a landing last did not go through, and what it said: the same
        #: two again are not handed to ``land.sh`` again (a turn that settles first and lands after, `sync`).
        self.refused: tuple[str, str, dict] | None = None
        #: What the session is told when what it holds could not be brought up to main (`sync`), or "".
        self.unmerged = ""

    #: The checkout's own commit its last landing took, so only what came after it can be unsaved (`tidy`,
    #: `unlanded`): kept beside the checkout, in its ``.one`` folder, since a landing that merged a file changes
    #: its patch, and a program started again since would otherwise take landed work for unlanded.
    @property
    def landed_head(self) -> str:
        with contextlib.suppress(OSError):
            return (self.path / ".one" / "landed-head").read_text(encoding="utf-8").strip()
        return ""

    @landed_head.setter
    def landed_head(self, sha: str) -> None:
        with contextlib.suppress(OSError):
            folder = self.path / ".one"
            folder.mkdir(exist_ok=True)
            (folder / "landed-head").write_text(sha, encoding="utf-8")

    def _target(self) -> str:
        sp = self.s.space("assistant")
        return sp.target if sp.target not in ("", "auto") else "main"

    async def _git(self, *args: str, timeout: float = 120) -> tuple[int, str]:
        proc = await asyncio.create_subprocess_exec(
            "git", *args, cwd=str(self.path), stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            return 124, "git took too long"
        return int(proc.returncode or 0), out.decode("utf-8", "replace").strip()

    async def ready(self) -> Path:
        """The checkout, made if it is not there yet, and brought up to main.

        A checkout that cannot be made is tried once more after a moment (a lock another run held, a
        fetch cut short), and then refused in plain words: on 5 December 2026 the machine's disk filled for
        a few minutes, every new Claude Code chat's checkout failed half-written, and the person was told
        only "something went wrong inside the program" (`one/protocol.py`, which says that of any error it
        does not know). The words now say what went wrong, the full disk first of all."""
        if not (self.path / ".git").exists():
            from .documents import DocumentsError

            try:
                got = await self.docs.make_checkout(self.job, "free chat", "assistant")
            except DocumentsError as exc:
                if checkout_full(str(exc)):
                    log.warning("free chat %s: its checkout could not be made, the disk is full: %s",
                                self.job, str(exc)[:300])
                    raise rules.Refused(DISK_FULL) from None
                log.warning("free chat %s: its checkout could not be made, trying once more: %s",
                            self.job, str(exc)[:300])
                await asyncio.sleep(2)
                try:
                    got = await self.docs.make_checkout(self.job, "free chat", "assistant")
                except DocumentsError as again:
                    log.warning("free chat %s: its checkout could not be made again: %s", self.job,
                                str(again)[:300])
                    raise rules.Refused(DISK_FULL if checkout_full(str(again))
                                        else checkout_failed(str(again))) from None
            self.path = Path(got["cwd"])
            self.base = str(got.get("base_sha") or "")
            if self.base:
                return self.path
        await self.sync()
        return self.path

    async def sync(self) -> None:
        """Main as it is now, under whatever this chat has not landed yet: a replay, never a merge, and
        nothing lost. A replay that collides is put back as it was, and said in the log."""
        target = self._target()
        code, said = await self._git("fetch", "-q", "origin", target)
        if code:
            log.warning("free chat %s: main could not be fetched: %s", self.job, said[:200])
        gitdir = (await self._git("rev-parse", "--absolute-git-dir"))[1]
        if any(os.path.isdir(os.path.join(gitdir, n)) for n in ("rebase-merge", "rebase-apply")):
            await self._git("rebase", "--abort")
        code, said = await self._git("rebase", "-q", "--autostash", f"origin/{target}")
        if code:
            await self._git("rebase", "--abort")
            # What an earlier answer left unlanded collides with what reached main since (another chat or a
            # job changed the same task). A landing settles some of it by itself (notes, a clash merged before);
            # what is left is the session's to merge, told to it with this message (`unmerged`).
            log.warning("free chat %s collides with main (%s); landing it first", self.job, said[:300])
            got = await self.land("", commits_only=True)
            log.info("free chat %s: its unlanded work settled before the turn: %s", self.job,
                     {k: got.get(k) for k in ("landed", "sha", "reason") if k in got})
            await self._git("fetch", "-q", "origin", target)
            code, said = await self._git("rebase", "-q", "--autostash", f"origin/{target}")
            if code:
                await self._git("rebase", "--abort")
                log.warning("free chat %s could not be brought up to main: %s", self.job, said[:300])
        self.unmerged = await self.merge_words(before=True) if code else ""
        self.base = (await self._git("rev-parse", f"origin/{target}"))[1]

    async def half_merged(self) -> bool:
        """Whether a replay is half done here, or a file still holds both sides: never committed or landed."""
        gitdir = (await self._git("rev-parse", "--absolute-git-dir"))[1]
        if any(os.path.exists(os.path.join(gitdir, n)) for n in ("rebase-merge", "rebase-apply", "MERGE_HEAD")):
            return True
        return bool((await self._git("ls-files", "-u"))[1].strip())

    async def marked(self) -> list[str]:
        """The files whose committed text still opens a conflict that main's does not: a merge not finished."""
        _, said = await self._git("diff", "--name-only", "-G", "^<<<<<<< ", f"origin/{self._target()}...HEAD")
        return [f for f in said.splitlines() if f.strip()]

    async def unlanded(self) -> list[str]:
        """The commits here that main does not have: by patch, and none a landing took already."""
        target = self._target()
        code, said = await self._git("cherry", f"origin/{target}", "HEAD", *([self.landed_head] if self.landed_head
                                                                               else []))
        return [] if code else [line[2:].strip() for line in said.splitlines() if line.startswith("+ ")]

    async def clashing(self) -> tuple[list[str], list[str]]:
        """The files that collide with main as it is now, and what landed there in them (newest first)."""
        there = f"origin/{self._target()}"
        await self._git("fetch", "-q", "origin", self._target())
        _, said = await self._git("merge-tree", "--write-tree", "--name-only", "--no-messages", there, "HEAD")
        files = [f for f in said.splitlines()[1:] if f.strip()]
        base = (await self._git("merge-base", there, "HEAD"))[1]
        code, log_ = await self._git("log", "--format=%h %s", "-6", f"{base}..{there}", "--", *files) if files else (1, "")
        return files, [] if code else [line for line in log_.splitlines() if line.strip()]

    async def merge_words(self, *, before: bool = False) -> str:
        """What the chat's session is told so it merges its own work: what collided, with what, and what to do.
        ``before`` is said with the person's next message, for work an earlier answer left."""
        there = f"origin/{self._target()}"
        marked = [] if before else await self.marked()
        if marked:
            return (f"[Rouh's software, not the person] Your merge in {self.path} still holds conflict markers, so it "
                    "was not landed, in:\n" + "\n".join(f"- {f}" for f in marked[:20]) + "\n\nWrite what both sides "
                    "meant in their place and commit it. Never push. Then say one short sentence for the person.")
        files, landed = await self.clashing()
        some = "\n".join(f"- {f}" for f in files[:20]) or "- (git names none; the rebase will)"
        if len(files) > 20:
            some += f"\n- and {len(files) - 20} more"
        since = "\n".join(f"- {line[:200]}" for line in landed) or "- (see the log)"
        return (
            "[Rouh's software, not the person] " +
            ("What an earlier answer of yours committed" if before else "What you just committed") +
            f" in {self.path} is NOT on the live workspace: something else landed on main first and changed the "
            f"same files, so the person cannot see your change yet.\n\nThese files collide:\n{some}\n\n"
            f"This landed in them meanwhile:\n{since}\n\n"
            + ("Settle this first, then answer the message. " if before else "") +
            f"In that folder run `git fetch origin && git rebase --autostash {there}`. Where it stops, keep what both sides meant to do, not "
            "one side's text; a file a script builds is built again from the merged sources, never merged by hand; "
            "a commit main already holds in substance is skipped (`git rebase --skip`). `git add` each file and "
            "`git rebase --continue` until it is finished, then check that no conflict marker is left and that both "
            "changes are really there. Never push: it is landed again by itself as soon as you finish. "
            + ("Say in one short sentence that the earlier change had not gone live and is merged now."
               if before else
               "Then say one short sentence for the person: what you merged it with. Do not repeat your answer, do "
               "not say it is live, and offer no replies."))

    async def land(self, words: str, *, commits_only: bool = False, merged: bool = False) -> dict[str, Any]:
        """What the turn changed, committed with the person's words as its title and landed through
        ``land.sh``, which moves the live workspace: its answer as a run's landing gives it. With
        ``commits_only`` what is not committed is left as it is: work of a turn that never ended. ``merged`` is
        said of a landing after its session merged a clash: one that left a conflict marker is not landed."""
        if await self.half_merged():
            return {"landed": False, "clash": True, "reason": "the merge with what landed first is half done"}
        code, changed = await self._git("status", "--porcelain")
        if code == 0 and changed.strip() and not commits_only:
            first = " ".join(words.split())[:72] or "an answer"
            await self._git("add", "-A")
            await self._git("commit", "-q", "-m", f"{self.title}: {first}\n\nWhat the answer to this message "
                            f"changed, in {self.title.lower()} {self.job}.")
        if merged and await self.marked():
            return {"landed": False, "clash": True, "reason": "its merge still holds conflict markers"}
        target = self._target()
        code, ahead = await self._git("rev-list", "--count", f"origin/{target}..HEAD")
        if code or ahead.strip() in ("", "0"):
            return {}
        both = ((await self._git("rev-parse", "HEAD"))[1], (await self._git("rev-parse", f"origin/{target}"))[1])
        if self.refused is not None and self.refused[:2] == both:
            return dict(self.refused[2])
        try:
            got = await self.docs.land(str(self.path), run_id=self.job, space="assistant", target=target,
                                       title=self.title, base=self.base, commits_only=commits_only)
        except Exception as exc:  # noqa: BLE001 - said in the chat, never lost: it stays in the checkout
            log.exception("free chat %s could not be landed", self.job)
            got = {"landed": False, "reason": f"the landing could not run: {exc}"}
        # Only a collision is not asked again of the same two commits; a landing that failed for another reason
        # (Rouh starting again, a full disk) may well go through the next time.
        if clashed(got) and not got.get("files"):
            # What the person is told is not live yet, by name (`rouh/freechat.py` `landed_words`).
            got["files"] = (await self.clashing())[0]
        self.refused = (both[0], both[1], dict(got)) if clashed(got) else None
        if isinstance(got, dict) and got.get("landed_head"):
            self.landed_head = str(got["landed_head"])
        return got

    async def tidy(self) -> bool:
        """The checkout taken away once everything in it is on main: True when it is gone.

        Petar, 9 December 2026: "once the chat completes work and merges the changes, the cloned work tree is not
        deleted". Each held a whole copy of the workspace (1.5 GB); 43 of them were 61 GB on 7 December. Removed
        only when its files are as committed (nothing changed, nothing new) and no commit of it is missing from
        main (`Documents.status`, the test a run's own checkout is removed by); the next message that writes makes
        a fresh one from main. Anything else keeps it, and the next turn lands it again."""
        if not (self.path / ".git").exists():
            return True
        try:
            got = await self.docs.status(str(self.path), space="assistant", target=self._target(),
                                         landed_head=self.landed_head or None)
        except Exception as exc:  # noqa: BLE001 - not knowing is never nothing to lose
            log.warning("chat checkout %s: whether it holds anything unsaved could not be read: %s", self.job, exc)
            return False
        if not got.get("ok") or got.get("dirty") or got.get("unsaved") != 0:
            return False
        branch = (await self._git("rev-parse", "--abbrev-ref", "HEAD"))[1].strip()
        try:
            gone = await self.docs.remove(str(self.path), branch if branch and branch != "HEAD" else None,
                                          space="assistant")
        except Exception as exc:  # noqa: BLE001 - kept, tried again after the next turn or by the sweep
            log.warning("chat checkout %s could not be removed: %s", self.job, exc)
            return False
        if gone.get("removed"):
            log.info("chat checkout %s removed: everything in it is on main", self.job)
            self.base, self.refused, self.unmerged = "", None, ""
            return True
        return False


#: The shared view's folder name in the runs folder: never a run's (`leftovers.NAME`) nor a chat's (``cc-``).
READING_NAME = "workspace-reading"


class ReadingView:
    """One read-only checkout of the workspace's main, shared by every Claude Code chat that has not written.

    Petar, 9 December 2026: chats that only read "copy a new worktree even if that is not needed". Until then
    every chat on Claude Code got its own whole checkout (`Checkout`, 1.5 GB) at its first message. Now a chat
    starts here, in ``<runs>/workspace-reading``, and gets its own checkout only when it first needs to write
    (``rouh-checkout``, `claude_live.Pool.checkout_for`).

    It is detached at main, brought up to main before each message (`ready`), and its files and folders have no
    write permission, so a chat that tries to change it is refused at once rather than changing what every
    other chat reads. Only its ``.one`` folder (the MCP servers a session is given) stays writable. Updating it
    gives write back to its folders alone (git replaces a file by removing it), so files that did not change keep
    their times and git's cached view of them."""

    def __init__(self, settings) -> None:
        self.s = settings
        self.path = Path(settings.runs_dir) / READING_NAME
        self._lock = asyncio.Lock()

    def _target(self) -> str:
        sp = self.s.space("assistant")
        return sp.target if sp.target not in ("", "auto") else "main"

    def _own_folder(self) -> None:
        """The view's ``.one`` folder, the one place in it that stays writable: where a session's MCP servers are
        written (`Documents.seed_trust`), ignored by git as a run's is (`Documents._hide_own_files`)."""
        own = self.path / ".one"
        own.mkdir(exist_ok=True)
        ignore = own / ".gitignore"
        if not ignore.exists():
            ignore.write_text("*\n")

    async def _git(self, *args: str, cwd: str | None = None, timeout: float = 300) -> tuple[int, str]:
        proc = await asyncio.create_subprocess_exec(
            "git", *args, cwd=cwd or str(self.path), stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            return 124, "git took too long"
        return int(proc.returncode or 0), out.decode("utf-8", "replace").strip()

    async def ready(self) -> Path:
        """The view, made if it is not there, at main as it is now."""
        async with self._lock:
            repo = self.s.space("assistant").repo
            if not repo:
                raise rules.Refused("there is no workspace repository to read here")
            target = self._target()
            if not (self.path / ".git").exists():
                await self._git("fetch", "-q", "origin", target, cwd=repo)
                if self.path.exists():
                    await asyncio.to_thread(set_writable, self.path, True)
                    await asyncio.to_thread(_rmtree, self.path)
                await self._git("worktree", "prune", cwd=repo)
                code, said = await self._git("worktree", "add", "-q", "--detach", str(self.path),
                                             f"origin/{target}", cwd=repo, timeout=900)
                if code:
                    with contextlib.suppress(Exception):
                        await self._git("worktree", "remove", "--force", str(self.path), cwd=repo)
                    raise rules.Refused(DISK_FULL if checkout_full(said) else checkout_failed(said))
                await asyncio.to_thread(self._own_folder)
                await asyncio.to_thread(set_writable, self.path, False)
                await self._git("update-index", "-q", "--refresh")
                return self.path
            code, said = await self._git("fetch", "-q", "origin", target)
            if code:
                log.warning("the chats' reading view: main could not be fetched: %s", said[:200])
            head = (await self._git("rev-parse", "HEAD"))[1]
            main = (await self._git("rev-parse", f"origin/{target}"))[1]
            # Untracked files, ignored ones included: nothing may be added to it either.
            changed = (await self._git("status", "--porcelain", "--ignored", "--", ".", ":(exclude).one"))[1]
            if head == main and not changed.strip() and (self.path / ".one").is_dir():
                return self.path
            if changed.strip():
                log.warning("the chats' reading view had changes in it; put back to main: %s", changed[:300])
            await asyncio.to_thread(set_writable, self.path, True, dirs_only=True)
            try:
                code, said = await self._git("checkout", "-q", "--force", "--detach", f"origin/{target}")
                if not code:
                    await self._git("clean", "-q", "-f", "-d", "-x", "-e", "/.one")
                await asyncio.to_thread(self._own_folder)
            finally:
                await asyncio.to_thread(set_writable, self.path, False)
            if code:
                log.warning("the chats' reading view could not be brought up to main: %s", said[:300])
            await self._git("update-index", "-q", "--refresh")
            return self.path


def _rmtree(path: Path) -> None:
    import shutil

    shutil.rmtree(path, ignore_errors=True)


def set_writable(root: Path, on: bool, *, dirs_only: bool = False) -> None:
    """Write permission given to (``on``) or taken from everything under ``root`` but its ``.one`` folder and
    ``.git``. Symbolic links are never followed: a link may lead out of the view (``node_modules``). Taking it
    away changes only what still has it, so an unchanged file keeps its times."""
    strip = ~0o222

    def one(path: str, is_dir: bool) -> None:
        try:
            st = os.lstat(path)
        except OSError:
            return
        if (st.st_mode & 0o170000) == 0o120000:
            return
        mode = st.st_mode & 0o7777
        new = (mode | 0o200) if on else (mode & strip)
        if on and dirs_only and not is_dir:
            return
        if new != mode:
            with contextlib.suppress(OSError):
                os.chmod(path, new)

    one(str(root), True)
    for here, dirs, files in os.walk(root):
        if here == str(root):
            dirs[:] = [d for d in dirs if d not in (".one", ".git")]
            files = [f for f in files if f != ".git"]
        for d in dirs:
            one(os.path.join(here, d), True)
        for f in files:
            one(os.path.join(here, f), False)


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


async def chat(settings, *, chat_id: str, user: str, message: Any, connection: str = "own", session: str = "",
               options: dict | None = None, job: str = "", docs=None, holders: dict | None = None,
               system: str = "", push: Callable[[dict], Any], timeout: float = 1800) -> dict[str, Any]:
    """One turn of a free chat: Claude Code asked with the person's message, its session carried on.
    Pushes every event as it comes; answers the whole turn (`Reading.answer`), with ``fresh`` when a
    session was started and ``lost`` when the one asked for could not be carried on.

    ``job`` is given for an administrator's chat on Rouh's own connection, which then runs as one of
    their jobs: in its own checkout of the live workspace (`Checkout`), landed after the turn
    (``landed`` in the answer), with the machine's MCP servers and the folder's own settings
    (`argv_for`), ``ONE_RUN`` naming the job, and its processes known as the job's (``holders``)."""
    options = options or {}
    binary = find_claude(settings.claude)
    if not binary:
        raise rules.Refused("Claude Code is not on this machine for the worker's user")
    content = content_of(message)
    if connection not in CONNECTIONS:
        raise rules.Refused("a free chat runs on Rouh's connection or the person's own")
    if job and (connection != "rouh" or not JOB_ID.match(job) or job != f"free-{chat_id}"):
        raise rules.Refused("only a free chat on Rouh's own connection runs as a job, under its own id")
    env = session_env(settings, user, connection)
    # Rouh's own connection, as its runs use it; or the person's own Claude Code, signed in by them, and
    # then never the worker's or anybody else's.
    if not (await status(binary, env, connection)).get("connected"):
        raise rules.Refused(ROUH_NOT_CONNECTED if connection == "rouh" else NOT_CONNECTED)
    where = str(options.get("where") or "own")
    checkout = None
    if job and where == "workspace" and docs is not None:
        checkout = Checkout(settings, docs, job)
        folder = await checkout.ready()
        if checkout.unmerged:
            content = content_of(checkout.unmerged) + content
    else:
        folder = folder_for(settings, chat_id, "own" if job else where, user)
    session = session if SESSION_ID.match(session or "") else ""
    browser = bool(options.get("browser"))
    if job:
        # Its job, and this program's own socket, which is where Rouh's tools and commands ask for the
        # job's token (`rouh/worker_mcp.py` `run_token`), as a run's do.
        env["ONE_RUN"] = job
        env["ONE_SOCKET"] = str(settings.socket)
        # Rouh's commands for a workspace (`rouh-task`, `rouh-files`, `rouh`) and the protected core's, on
        # its PATH as on a run's (`agent_environment._clean_env`): the program's own PATH has neither.
        from . import agent_environment as ae

        path = [p for p in env.get("PATH", ae.SAFE_PATH).split(":") if p]
        if os.path.isdir(ae.OWN_BIN) and ae.OWN_BIN not in path:
            path.insert(0, ae.OWN_BIN)
        if os.path.isdir(ae.GUARD_BIN) and ae.GUARD_BIN not in path:
            path.append(ae.GUARD_BIN)
        env["PATH"] = ":".join(path)
        _carry_session(env, session, folder)
        # The machine's MCP servers with the folder's own, as a run gets them (`Documents.seed_trust`).
        mcp_file = await docs.seed_trust(str(folder), space="assistant", bypass=settings.access == "full") \
            if docs is not None else ""
    else:
        mcp_file = _browser_config(folder_for(settings, chat_id, "own", user)) if browser else ""
    may = str(options.get("may") or "edit")
    if may not in ("read", "edit", "all"):
        may = "edit"
    effort = str(options.get("effort") or "")
    model = str(options.get("model") or "")
    wait = min(max(float(timeout or 1800), 30), MOST_SECONDS)
    began = time.monotonic()
    lost = False
    for attempt in (1, 2):
        argv = argv_for(binary, model=model, effort=effort, may=may, system=system, session=session,
                        browser={"on": True} if browser else None, mcp_file=mcp_file, as_job=bool(job))
        reading, code, said = await _one_try(argv, folder, content, push, wait, env, own=connection == "own",
                                             job=job, holders=holders)
        if reading.foreign:
            raise rules.Refused(f"{NOT_CONNECTED} Claude Code was signed in with {reading.foreign}, not your own "
                                "subscription, so nothing was asked.")
        if reading.result or reading.text:
            break
        # Started again only when Claude Code said the session is gone: a limit, a 429 or any other failure
        # is said as it is and never tried again.
        if session and attempt == 1 and "no conversation found" in said.lower():
            # The session could not be carried on (its file gone, or another folder): once, fresh.
            log.warning("a free chat's session %s could not be carried on (%s); starting a fresh one",
                        session, (said.splitlines() or ["no words"])[-1][:200])
            session, lost = "", True
            await _maybe(push({"k": "lost"}))
            continue
        last = (said.strip().splitlines() or [f"it stopped with code {code}"])[-1]
        raise rules.Refused(f"Claude Code could not answer: {last[:300]}")
    got = reading.answer()
    got.update(fresh=not session, lost=lost, ms=int((time.monotonic() - began) * 1000), folder=str(folder))
    if checkout is not None:
        words = " ".join(str(b.get("text") or "") for b in content if b.get("type") == "text")
        got["landed"] = await checkout.land(words)
        for _ in range(MERGES):
            if not clashed(got["landed"]):
                break
            # The session merges its own work, as a live chat's does (`claude_live.Pool._land`).
            await _maybe(push({"k": "merging"}))
            told = content_of(await checkout.merge_words())
            argv = argv_for(binary, model=model, effort=effort, may=may, system=system, session=reading.session,
                            browser={"on": True} if browser else None, mcp_file=mcp_file, as_job=bool(job))
            reading, _, _ = await _one_try(argv, folder, told, push, wait, env, own=connection == "own", job=job,
                                           holders=holders)
            more = reading.answer()
            got["text"] = "\n\n".join(t for t in (got["text"], more["text"]) if t)
            got["list_usd"] = float(got.get("list_usd") or 0) + more["list_usd"]
            for k in got["usage"]:
                got["usage"][k] += int(more["usage"].get(k) or 0)
            got["session"] = more["session"] or got["session"]
            got["landed"] = await checkout.land(words, merged=True)
            if more["error"]:
                break
    return got


async def _maybe(value) -> None:
    if asyncio.iscoroutine(value):
        await value


# ---------------------------------------------------------------------------------------------
# The person's own Claude subscription
# ---------------------------------------------------------------------------------------------

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\r")
#: The longest a sign-in waits for the person before it is dropped.
SIGN_IN_WAITS = 15 * 60


async def status(binary: str, env: dict[str, str], connection: str = "own") -> dict[str, Any]:
    """Whether this folder's Claude Code is signed in, from ``claude auth status``: how, and to which
    plan. Never a credential: Claude Code's own status has none. On Rouh's own connection any way it was
    signed in under Connections counts (a subscription, its token, or the installation's key), as it does
    for the runs."""
    proc = await asyncio.create_subprocess_exec(binary, "auth", "status", "--json", env=env,
                                                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.DEVNULL)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), 30)
    except asyncio.TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        return {"connected": False, "why": "Claude Code did not say whether it is signed in"}
    got: dict[str, Any] = {}
    with contextlib.suppress(ValueError):
        got = json.loads(out.decode("utf-8", "replace") or "{}")
    method = str(got.get("authMethod") or "none")
    # Only a person's own sign-in counts: an API key in this folder is not a subscription.
    connected = bool(got.get("loggedIn")) and (connection == "rouh" or method not in ("none", "api_key", "apiKey"))
    return {"connected": connected, "method": method, "connection": connection,
            **{k: str(got[k]) for k in ("subscriptionType",) if got.get(k)}}


class Account:
    """Each person's own Claude Code sign-in, as Claude Code itself does it: ``claude auth login`` in their
    own folder, its words shown to them as they are and their typing sent to its prompt. Nothing of what
    passes through is written down, logged or kept once it is over."""

    def __init__(self, settings) -> None:
        self.settings = settings
        #: user -> {"proc", "screen", "timer"}
        self.open: dict[str, dict[str, Any]] = {}

    async def handle(self, user: str, do: str, line: str = "", connection: str = "own") -> dict[str, Any]:
        binary = find_claude(self.settings.claude)
        if not binary:
            raise rules.Refused("Claude Code is not on this machine for the worker's user")
        if connection == "rouh":
            # Rouh's own connection is signed in and out under Anatomy, Connections, and only said here.
            if do != "status":
                raise rules.Refused("Rouh's Claude Code connection is managed under Anatomy, Connections")
            return await status(binary, session_env(self.settings, user, "rouh"), "rouh")
        env = session_env(self.settings, user)
        if do == "status":
            return await self._said(user, binary, env)
        if do == "start":
            await self._drop(user)
            proc = await asyncio.create_subprocess_exec(
                binary, "auth", "login", "--claudeai", env={**env, "BROWSER": "/bin/false"},
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                start_new_session=True)
            held = {"proc": proc, "screen": ""}
            held["timer"] = asyncio.get_running_loop().call_later(
                SIGN_IN_WAITS, lambda: asyncio.ensure_future(self._drop(user)))
            self.open[user] = held
            await self._read(held, until=lambda t: "http" in t and ("code" in t.lower() or "paste" in t.lower()), most=45)
            return await self._said(user, binary, env)
        if do == "send":
            held = self.open.get(user)
            proc = held["proc"] if held else None
            if proc is None or proc.returncode is not None or proc.stdin is None:
                raise rules.Refused("Claude Code's sign-in is not waiting any more: start it again")
            if len(line) > 2000 or "\n" in line:
                raise rules.Refused("type one line")
            proc.stdin.write(line.encode("utf-8") + b"\n")
            with contextlib.suppress(OSError):
                await proc.stdin.drain()
            await self._read(held, until=None, most=90)
            return await self._said(user, binary, env)
        if do == "cancel":
            await self._drop(user)
            return await self._said(user, binary, env)
        if do == "logout":
            await self._drop(user)
            proc = await asyncio.create_subprocess_exec(binary, "auth", "logout", env=env,
                                                        stdin=asyncio.subprocess.DEVNULL,
                                                        stdout=asyncio.subprocess.DEVNULL,
                                                        stderr=asyncio.subprocess.DEVNULL)
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(proc.wait(), 30)
            return await self._said(user, binary, env)
        raise rules.Refused(f"there is no account step called {do!r}")

    async def _read(self, held: dict, *, until, most: float) -> None:
        """What Claude Code prints, until it waits for the person, ends, or the time is up."""
        proc = held["proc"]
        end = time.monotonic() + most
        while time.monotonic() < end:
            try:
                chunk = await asyncio.wait_for(proc.stdout.read(4096), max(0.1, min(2.0, end - time.monotonic())))
            except asyncio.TimeoutError:
                if until is None and held["screen"] and proc.returncode is None:
                    # Quiet for two seconds after a line was typed: it is waiting again, or working.
                    with contextlib.suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(proc.wait(), 1)
                    if proc.returncode is not None:
                        break
                continue
            if not chunk:
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(proc.wait(), 5)
                break
            held["screen"] = (held["screen"] + ANSI.sub("", chunk.decode("utf-8", "replace")))[-6000:]
            if until is not None and until(held["screen"]):
                break

    async def _said(self, user: str, binary: str, env: dict[str, str]) -> dict[str, Any]:
        held = self.open.get(user)
        out = await status(binary, env)
        if held is not None:
            proc = held["proc"]
            out["screen"] = held["screen"]
            out["waiting"] = proc.returncode is None
            if proc.returncode is not None or out.get("connected"):
                out["finished"] = proc.returncode == 0 or bool(out.get("connected"))
                await self._drop(user, keep_screen=True)
        return out

    async def _drop(self, user: str, keep_screen: bool = False) -> None:
        held = self.open.pop(user, None)
        if not held:
            return
        timer = held.get("timer")
        if timer is not None:
            timer.cancel()
        proc = held["proc"]
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(proc.wait(), 5)
