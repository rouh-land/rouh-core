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


def argv_for(binary: str, *, model: str, effort: str, may: str, system: str, session: str,
             browser: dict | None, mcp_file: str = "") -> list[str]:
    """Claude Code's command line for one turn."""
    # Only the person's own settings (their folder's): a project's or the workspace's settings could
    # otherwise bring in an API key, a key helper or ANTHROPIC_* variables of somebody else's.
    argv = [binary, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--include-partial-messages", "--strict-mcp-config", "--setting-sources", "user"]
    if model:
        argv += ["--model", model]
    if effort in EFFORTS:
        argv += ["--effort", effort]
    if may == "all":
        argv += ["--permission-mode", "bypassPermissions"]
    else:
        tools = list(EDIT_TOOLS if may == "edit" else READ_TOOLS)
        if browser:
            tools.append("mcp__playwright")
        argv += ["--permission-mode", "acceptEdits" if may == "edit" else "default",
                 "--allowedTools", ",".join(tools)]
    if browser and mcp_file:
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
        elif kind == "assistant":
            message = event.get("message") or {}
            mid = str(message.get("id") or "")
            self.model = str(message.get("model") or self.model)
            for block in message.get("content") or []:
                if not isinstance(block, dict):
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
            # Claude Code trying a request again by itself (a 429, an overloaded API): shown, never hidden.
            await self._send({"k": "limit", "text": "Claude Code is trying again: "
                              + _short(event.get("error") or event.get("message") or event.get("subtype"))})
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
        error = bool(r.get("is_error"))
        return {"session": self.session, "model": self.model, "text": said or ("" if error else str(r.get("result") or "")),
                "error": limit_words(str(r.get("result") or r.get("subtype") or "an error"))[:600] if error else "",
                "usage": tokens, "list_usd": float(r.get("total_cost_usd") or 0), "turns": int(r.get("num_turns") or 0),
                "tools": self.tools}


async def _one_try(argv: list[str], cwd: Path, content: list[dict], push, timeout: float,
                   env: dict[str, str], own: bool = True) -> tuple[Reading, int, str]:
    reading = Reading(push, own=own)
    proc = await asyncio.create_subprocess_exec(
        *argv, cwd=str(cwd), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE, env=env, limit=32 << 20)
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


async def chat(settings, *, chat_id: str, user: str, message: Any, connection: str = "own", session: str = "",
               options: dict | None = None,
               system: str = "", push: Callable[[dict], Any], timeout: float = 1800) -> dict[str, Any]:
    """One turn of a free chat: Claude Code asked with the person's message, its session carried on.
    Pushes every event as it comes; answers the whole turn (`Reading.answer`), with ``fresh`` when a
    session was started and ``lost`` when the one asked for could not be carried on."""
    options = options or {}
    binary = find_claude(settings.claude)
    if not binary:
        raise rules.Refused("Claude Code is not on this machine for the worker's user")
    content = content_of(message)
    if connection not in CONNECTIONS:
        raise rules.Refused("a free chat runs on Rouh's connection or the person's own")
    env = session_env(settings, user, connection)
    # Rouh's own connection, as its runs use it; or the person's own Claude Code, signed in by them, and
    # then never the worker's or anybody else's.
    if not (await status(binary, env, connection)).get("connected"):
        raise rules.Refused(ROUH_NOT_CONNECTED if connection == "rouh" else NOT_CONNECTED)
    folder = folder_for(settings, chat_id, str(options.get("where") or "own"), user)
    session = session if SESSION_ID.match(session or "") else ""
    browser = bool(options.get("browser"))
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
                        browser={"on": True} if browser else None, mcp_file=mcp_file)
        reading, code, said = await _one_try(argv, folder, content, push, wait, env, own=connection == "own")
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
