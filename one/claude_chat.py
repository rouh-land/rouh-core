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

This file is the turn itself: the message and the command line Claude Code is given, and `chat`, which asks
it. The rest is in files of its own beside it, by subject, and found here too: whose Claude Code it is and the
sign-in (`one/claude_chat_account.py`), reading what it prints (`one/claude_chat_reading.py`), a chat's own
checkout of the workspace (`one/claude_chat_checkout.py`) and the read-only view of it
(`one/claude_chat_view.py`), and a session's folder and record (`one/claude_chat_sessions.py`).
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
from typing import Any, Callable

from . import rules
from .claude_ask import EFFORTS, find_claude
from .claude_chat_account import (CONNECTIONS, NOT_CONNECTED, ROUH_NOT_CONNECTED, Account,  # noqa: F401 - found here
                                  config_dir, session_env, status)
from .claude_chat_checkout import MERGES, Checkout, clashed
from .claude_chat_reading import Reading
from .claude_chat_sessions import (CHAT_ID, SESSION_ID, _carry_session, call_kept,  # noqa: F401 - found here
                                   folder_for)

log = logging.getLogger("one.claude_chat")

#: The longest one turn may take, whatever the caller asks for.
MOST_SECONDS = 3600
#: What each "may" lets Claude Code do (`rouh/freechat.py`, MAY).
READ_TOOLS = ["Read", "Grep", "Glob", "LS", "WebSearch", "WebFetch", "TodoWrite", "Task"]
EDIT_TOOLS = READ_TOOLS + ["Edit", "MultiEdit", "Write", "NotebookEdit"]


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


#: A free chat's job id, as the core makes it (`rouh/freechat.py` `job_of`).
JOB_ID = re.compile(r"^free-chat-[A-Za-z0-9_.-]{1,70}$")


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
