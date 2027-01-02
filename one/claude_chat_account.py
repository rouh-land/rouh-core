"""Whose Claude Code a chat runs on: the connection, its environment, and a person's own sign-in.

Part of `one/claude_chat.py`, whose own words say the rules this keeps (**Each person's own
subscription**): a Rouh user's Claude Code folder (`config_dir`), what a session's environment has and
never has on either connection (`session_env`), whether a folder is signed in (`status`), and a person
signing in and out of their own (`Account`).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from . import rules
from .claude_ask import find_claude

#: A Rouh user's id, as the core sends it: what may name their Claude Code folder.
USER_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
#: Variables a free chat's session never has: any of them could bill or sign in as somebody else, or say
#: something untrue about who is calling.
NEVER = ("CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR", "CLAUDECODE")
NEVER_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_", "AWS_BEARER_TOKEN_BEDROCK")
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
