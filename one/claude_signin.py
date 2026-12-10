"""Claude Code's sign-in, done for Rouh's page rather than in a terminal.

In the containers (`deploy/container/`) the person never opens a terminal:
Rouh's page has a "Sign in with Claude" button and a box for the code Claude
gives back (`rouh/web/claude_signin.py`). The page asks Rouh's core, the core
asks this program on its own connection (``claude_signin``, which only the
voice, Rouh's connection, may send), and this program, which runs as the
worker's user, does the signing in with Claude Code's own documented commands:

* ``claude setup-token`` prints the address of Claude's sign-in page and then
  waits at "Paste code here if prompted" for the code Claude shows when the
  browser cannot come back to it, which in a container it never can.
  :meth:`SignIn.start` runs it and hands back the address; :meth:`SignIn.code`
  types the code into it, reads the token it prints once, and keeps it as
  ``CLAUDE_CODE_OAUTH_TOKEN`` in Claude Code's own settings (mode 600), where
  every run, Free Chat on Rouh's connection and Claude question finds it.
* ``claude auth status`` says whether it is signed in, and how.

Why not ``claude auth login`` (10 December 2026). Until then the page ran it,
and Claude Code kept that sign-in in ``.credentials.json``. On a hosted Rouh
signed in on 9 December every job failed the next afternoon with "Login
reached its time limit · Please run /login": such a sign-in now has a time
limit of its own and "cannot be renewed", and Claude Code's own words for it
are to "use `claude setup-token` and set CLAUDE_CODE_OAUTH_TOKEN for unattended
jobs", which a worker's jobs all are. ``setup-token`` gives a sign-in that
lasts a year, with the same two presses: an address, then the code. It draws
its screen only in a terminal, so it runs in a pseudo-terminal of its own here.
Which token is this page's own is kept beside it (:func:`marker_file`, its
fingerprint and when it ends, never the token), so it is not mistaken for a
token put in by hand that wins over the sign-in.

The other way is the installation's Anthropic API key, which the worker never
holds: the core keeps it in the keys volume and the key proxy adds it to every
request on ``/anthropic``. :meth:`SignIn.use_api_key` points Claude Code there
in its user settings (``~/.claude/settings.json``): ``ANTHROPIC_BASE_URL`` is
the proxy's ``/anthropic`` and ``apiKeyHelper`` prints a stand-in, which the
proxy takes off. An ``apiKeyHelper`` comes before a subscription in Claude
Code's order of credentials, so signing in with Claude takes both out again.

A new credential replaces every old one (3 December 2026). Claude Code takes
``ANTHROPIC_AUTH_TOKEN``, ``ANTHROPIC_API_KEY``, an ``apiKeyHelper`` and a
long-lived ``CLAUDE_CODE_OAUTH_TOKEN`` before the sign-in it keeps in
``.credentials.json``, from its settings' ``env`` or from the environment. A
token once put into the settings by hand outlived a sign-in into another
account, and every run and Free Chat went on using the old account, whose week
was spent. So a sign-in, a sign-out and a switch to the API key each take all
of those out of the settings and out of this program's environment
(:func:`only`), and the status says which account Claude Code really uses and
what, if anything, still wins over the sign-in (:func:`overrides`).

Only where the machine says so (``ONE_CLAUDE_SIGNIN=1``, which the workers'
image sets): on the server Claude Code is signed in by the person who runs it,
and this program never touches it there.
"""
from __future__ import annotations

import asyncio
import contextlib
import fcntl
import hashlib
import json
import logging
import os
import re
import signal
import struct
import termios
import time
from pathlib import Path
from typing import Any

log = logging.getLogger("one.claude_signin")

#: The address Claude Code prints, on the line "If the browser didn't open, visit: ...".
SIGN_IN_ADDRESS = re.compile(r"https://\S+/oauth/authorize\?\S+")

#: The long-lived token ``claude setup-token`` prints once, and no other text.
LONG_LIVED_TOKEN = re.compile(r"sk-ant-oat\d+-[A-Za-z0-9_-]{20,}")

#: How long a token from ``claude setup-token`` lasts, as it says ("valid for 1 year").
LASTS = 365 * 24 * 3600

#: A terminal's control sequences: OSC (a link, a title) and CSI (colour, the cursor), taken out before reading.
_OSC = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_FORWARD = re.compile(r"\x1b\[(\d*)C")
_CSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|[@-Z\\-_])")

#: The stand-in the apiKeyHelper prints. It is not a key: the proxy takes it off.
STAND_IN = "via-keyproxy"

#: How long a sign-in that was started waits for its code before it is dropped.
WAITS_FOR_CODE = 15 * 60

#: What Claude Code takes before the sign-in in ``.credentials.json``, wherever it is set
#: (its settings' ``env`` or the environment): a bearer token, an API key, a long-lived token.
WINS_OVER_SIGN_IN = ("ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")


class Refused(ValueError):
    """Said back to Rouh in one sentence."""


def enabled() -> bool:
    return os.environ.get("ONE_CLAUDE_SIGNIN", "").strip() == "1"


def claude_binary() -> str:
    return os.environ.get("ONE_CLAUDE") or str(Path.home() / ".local/bin/claude")


def config_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def settings_file() -> Path:
    return config_dir() / "settings.json"


def account_file() -> Path:
    """Claude Code's own record of whom it signed in (``oauthAccount``): beside its folder, or in it."""
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        return config_dir() / ".claude.json"
    return Path.home() / ".claude.json"


def signed_in_as() -> str:
    """The email of the account the sign-in in ``.credentials.json`` belongs to, or "". Nothing while this
    page's long-lived token is in use: Claude Code says no account for one, and the email left from an older
    sign-in may be somebody else's."""
    if long_lived():
        return ""
    account = _read_json(account_file()).get("oauthAccount") or {}
    return str(account.get("emailAddress") or "") if isinstance(account, dict) else ""


def marker_file() -> Path:
    """Which token in the settings is this page's own, and when it ends: its fingerprint, never the token."""
    return config_dir() / "rouh-sign-in.json"


def _fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:24]


def long_lived() -> dict[str, Any]:
    """This page's long-lived token, while it is the one in Claude Code's settings: ``{"token", "made",
    "lasts_until"}``, or {} (none, or a token put there some other way)."""
    env = _read_json(settings_file()).get("env")
    token = env.get("CLAUDE_CODE_OAUTH_TOKEN") if isinstance(env, dict) else None
    mark = _read_json(marker_file())
    if not token or not isinstance(token, str) or mark.get("fingerprint") != _fingerprint(token):
        return {}
    return {"token": token, "made": mark.get("made"), "lasts_until": mark.get("lasts_until")}


def overrides() -> list[str]:
    """The names of what wins over the sign-in, never their values: each variable of
    :data:`WINS_OVER_SIGN_IN` set in the settings' ``env`` or in this program's environment, and an
    ``apiKeyHelper`` that is not the key proxy's (which is the API key way, chosen on purpose). This page's
    own long-lived token is the sign-in itself, never something that wins over it."""
    s = _read_json(settings_file())
    env = s.get("env") if isinstance(s.get("env"), dict) else {}
    own = bool(long_lived())
    found = [name for name in WINS_OVER_SIGN_IN
             if os.environ.get(name) or (env.get(name) and not (own and name == "CLAUDE_CODE_OAUTH_TOKEN"))]
    helper = s.get("apiKeyHelper")
    if helper and helper != f"echo {STAND_IN}":
        found.append("apiKeyHelper")
    return found


def only(api_key: bool, token: str = "") -> list[str]:
    """Leaves Claude Code one credential: with ``token`` that long-lived token, from ``claude setup-token``;
    with ``api_key`` the key proxy's; else the sign-in in ``.credentials.json``. Every other one is taken out
    of the settings and out of this program's environment, so nothing older wins over it. Says the names it
    took out; their values are never kept or logged."""
    path = settings_file()
    s = _read_json(path)
    env = dict(s.get("env") or {}) if isinstance(s.get("env"), dict) else {}
    own = long_lived()
    # This page's own token goes too, unless it is the one being kept, but is not named as having won over it.
    gone = [name for name in WINS_OVER_SIGN_IN
            if name in env and not (own and name == "CLAUDE_CODE_OAUTH_TOKEN")]
    for name in WINS_OVER_SIGN_IN:
        env.pop(name, None)
    helper = s.get("apiKeyHelper")
    if helper and (not api_key or helper != f"echo {STAND_IN}"):
        s.pop("apiKeyHelper")
        if helper != f"echo {STAND_IN}":
            gone.append("apiKeyHelper")
    if api_key:
        s["apiKeyHelper"] = f"echo {STAND_IN}"
        env["ANTHROPIC_BASE_URL"] = proxy_url()
    elif env.get("ANTHROPIC_BASE_URL") == proxy_url():
        env.pop("ANTHROPIC_BASE_URL")
    if token and not api_key:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    if env:
        s["env"] = env
    else:
        s.pop("env", None)
    _write_json(path, s)
    if token and not api_key:
        now = int(time.time())
        _write_json(marker_file(), {"fingerprint": _fingerprint(token), "made": now, "lasts_until": now + LASTS})
    else:
        with contextlib.suppress(FileNotFoundError):
            marker_file().unlink()
    for name in WINS_OVER_SIGN_IN:
        if os.environ.pop(name, None) is not None and name not in gone:
            gone.append(name)
    if gone:
        log.info("claude sign-in: took out what would have won over it: %s", ", ".join(gone))
    return gone


def proxy_url() -> str:
    base = os.environ.get("ROUH_MODEL_PROXY", "").strip().rstrip("/")
    return f"{base}/anthropic" if base else ""


class SignIn:
    """At most one sign-in at a time, held between the page's two presses."""

    def __init__(self) -> None:
        self._proc: asyncio.subprocess.Process | None = None
        self._master: int | None = None
        self._seen = ""
        self._address = ""
        self._expiry: asyncio.TimerHandle | None = None
        self._lock = asyncio.Lock()

    # -- what the page asks for -----------------------------------------------------

    async def handle(self, do: str, message: dict[str, Any]) -> dict[str, Any]:
        if not enabled():
            raise Refused("this program does not look after Claude Code's sign-in on this machine")
        async with self._lock:
            if do == "status":
                return await self.status()
            if do == "start":
                return await self.start()
            if do == "code":
                return await self.code(str(message.get("code") or ""))
            if do == "logout":
                return await self.logout()
            if do == "limits":
                from .subscriptions import capacity, claude_limits
                return await capacity("claude", claude_limits)
            if do == "cancel":
                await self._drop()
                return await self.status()
            if do == "api_key":
                return await self.use_api_key(bool(message.get("on", True)))
        raise Refused(f"there is no sign-in step called {do!r}")

    async def status(self) -> dict[str, Any]:
        """Whether Claude Code is installed and signed in, and how, in Claude Code's own words."""
        binary = claude_binary()
        out: dict[str, Any] = {"installed": os.access(binary, os.X_OK), "waiting_for_code": self._waiting(),
                               "proxy": bool(proxy_url())}
        if self._waiting():
            out["address"] = self._address
        if not out["installed"]:
            return out
        said = await _run(binary, "auth", "status", "--json", timeout=30)
        with contextlib.suppress(ValueError, TypeError):
            got = json.loads(said["stdout"])
            out["signed_in"] = bool(got.get("loggedIn"))
            out["method"] = str(got.get("authMethod") or "")
            for field in ("email", "orgName", "subscriptionType"):
                if got.get(field):
                    out[field] = str(got[field])
            # When `claude auth login`'s sign-in stops for good: it cannot be renewed past it.
            ends = got.get("loginExpiresAt")
            with contextlib.suppress(ValueError, TypeError, AttributeError, OverflowError):
                if ends:
                    from datetime import datetime
                    out["login_ends"] = int(datetime.fromisoformat(str(ends).replace("Z", "+00:00")).timestamp())
        out["api_key_through_proxy"] = self._api_mode()
        # Whom the sign-in here is for, and what Claude Code uses instead of it, if anything:
        # with a long-lived token it says no email at all, so the page must not guess one.
        out["signed_in_as"] = signed_in_as()
        out["overridden_by"] = overrides()
        own = long_lived()
        if own:
            out["long_lived"] = True
            out["lasts_until"] = own.get("lasts_until")
        elif out.get("signed_in") and out.get("method") == "claude.ai" and not out["overridden_by"]:
            # `claude auth login`'s sign-in, made before 10 December 2026: it stops by itself, and jobs with it.
            out["short_lived"] = True
        return out

    async def start(self) -> dict[str, Any]:
        """Starts ``claude setup-token`` in a terminal of its own and hands back the address it prints."""
        await self._drop()
        binary = claude_binary()
        if not os.access(binary, os.X_OK):
            raise Refused("Claude Code is not installed in the worker yet; it installs itself on the worker's first start")
        master, child = os.openpty()
        # Wide enough that neither the address nor the token is ever broken over two lines.
        fcntl.ioctl(child, termios.TIOCSWINSZ, struct.pack("HHHH", 60, 4000, 0, 0))
        try:
            self._proc = await asyncio.create_subprocess_exec(
                binary, "setup-token", stdin=child, stdout=child, stderr=child,
                env={**os.environ, "BROWSER": "/bin/false", "TERM": "xterm-256color", "COLUMNS": "4000"},
                start_new_session=True)
        except OSError:
            os.close(master)
            raise
        finally:
            os.close(child)
        os.set_blocking(master, False)
        self._master, self._seen = master, ""
        seen = await self._read_until(lambda text: SIGN_IN_ADDRESS.search(text), 45)
        found = SIGN_IN_ADDRESS.search(seen)
        if not found:
            await self._drop()
            raise Refused("Claude Code did not give a sign-in address; the worker may not reach the internet yet")
        self._address = found.group(0)
        self._expiry = asyncio.get_running_loop().call_later(
            WAITS_FOR_CODE, lambda: asyncio.ensure_future(self._drop()))
        log.info("claude sign-in started")
        return {"address": self._address}

    async def code(self, code: str) -> dict[str, Any]:
        """Types the code Claude showed into the waiting sign-in, reads the long-lived token it prints, and
        makes it the one credential Claude Code has."""
        code = code.strip()
        if not code or len(code) > 1000 or any(c.isspace() for c in code):
            raise Refused("paste the whole code Claude shows, in one piece")
        proc, master = self._proc, self._master
        if not self._waiting() or proc is None or master is None:
            raise Refused("that sign-in is no longer waiting; press Sign in with Claude again")
        before = len(_plain(self._seen))
        with contextlib.suppress(OSError):
            os.write(master, code.encode())
            await asyncio.sleep(0.3)
            os.write(master, b"\r")
        said = await self._read_until(lambda text: LONG_LIVED_TOKEN.search(text[before:]), 90, until_exit=True)
        rest = said[before:]
        found = LONG_LIVED_TOKEN.search(rest)
        await self._drop()
        if not found:
            log.info("claude sign-in refused: %s", _first_failure(rest))
            raise Refused("Claude did not accept that code. Press Sign in with Claude again, "
                          "and paste the new code Claude shows")
        log.info("claude sign-in finished: a long-lived token, kept in Claude Code's settings")
        # The one credential Claude Code has: an apiKeyHelper, an API key or a token put in some other way would
        # each win over it, so every one of them is taken out.
        only(api_key=False, token=found.group(0))
        return await self.status()

    async def _read_until(self, done, timeout: float, until_exit: bool = False) -> str:
        """Reads what the sign-in draws until ``done(text)`` holds, it ends, or ``timeout`` passes; the text
        with the terminal's control sequences taken out. With ``until_exit``, a moment more once it holds, so
        a process that ends by itself is not killed half way."""
        loop = asyncio.get_running_loop()
        master = self._master
        ends = loop.time() + timeout
        while master is not None and loop.time() < ends:
            text = _plain(self._seen)
            if done(text):
                break
            got = asyncio.Event()
            loop.add_reader(master, got.set)
            try:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(got.wait(), min(1.0, max(0.05, ends - loop.time())))
            finally:
                loop.remove_reader(master)
            try:
                chunk = os.read(master, 65536)
            except BlockingIOError:
                chunk = b""
                if self._proc is not None and self._proc.returncode is not None:
                    break
            except OSError:  # EIO: the terminal's other end closed, the process has ended
                break
            if chunk:
                self._seen += chunk.decode("utf-8", "replace")
            elif self._proc is not None and self._proc.returncode is not None:
                break
        if until_exit and self._proc is not None and self._proc.returncode is None:
            with contextlib.suppress(TimeoutError, asyncio.TimeoutError):
                await asyncio.wait_for(self._proc.wait(), 2)
        return _plain(self._seen)

    async def logout(self) -> dict[str, Any]:
        await self._drop()
        said = await _run(claude_binary(), "auth", "logout", timeout=30)
        if said["code"] != 0:
            raise Refused("Claude Code could not sign out. Press Sign out to try again")
        # Signed out means no account at all: a token left behind would go on being used.
        only(api_key=bool(proxy_url()))
        return await self.status()

    async def use_api_key(self, on: bool) -> dict[str, Any]:
        if on and not proxy_url():
            raise Refused("the worker has no key proxy to send Claude Code through (ROUH_MODEL_PROXY)")
        if on:
            only(api_key=True)
        else:
            self._set_api_mode(False)
        return await self.status()

    async def close(self) -> None:
        await self._drop()

    # -- the settings file -------------------------------------------------------------

    def _api_mode(self) -> bool:
        s = _read_json(settings_file())
        return bool(s.get("apiKeyHelper")) and (s.get("env") or {}).get("ANTHROPIC_BASE_URL") == proxy_url()

    def _set_api_mode(self, on: bool) -> None:
        path = settings_file()
        s = _read_json(path)
        env = dict(s.get("env") or {})
        if on:
            s["apiKeyHelper"] = f"echo {STAND_IN}"
            env["ANTHROPIC_BASE_URL"] = proxy_url()
        else:
            if s.get("apiKeyHelper") == f"echo {STAND_IN}":
                s.pop("apiKeyHelper")
            if env.get("ANTHROPIC_BASE_URL") == proxy_url():
                env.pop("ANTHROPIC_BASE_URL")
        if env:
            s["env"] = env
        else:
            s.pop("env", None)
        _write_json(path, s)

    # -- the waiting process -----------------------------------------------------------

    def _waiting(self) -> bool:
        return self._proc is not None and self._proc.returncode is None and bool(self._address)

    def _forget(self) -> None:
        if self._expiry is not None:
            self._expiry.cancel()
        if self._master is not None:
            with contextlib.suppress(OSError):
                os.close(self._master)
        # What it drew is dropped with it: after a code, it held the token.
        self._proc, self._master, self._seen, self._address, self._expiry = None, None, "", "", None

    async def _drop(self) -> None:
        proc = self._proc
        self._forget()
        if proc is not None and proc.returncode is None:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(proc.wait(), 5)


def _plain(drawn: str) -> str:
    """What a terminal shows, without its control sequences."""
    # Its screen spaces words by moving the cursor forward, which is a space to whoever reads it.
    drawn = _FORWARD.sub(lambda m: " " * min(int(m.group(1) or 1), 200), _OSC.sub("", drawn))
    return _CSI.sub("", drawn).replace("\r", "")


def _first_failure(said: str) -> str:
    for line in said.splitlines():
        line = LONG_LIVED_TOKEN.sub("[token]", line.strip())
        if line.lower().startswith(("login failed", "error", "oauth error")) or "failed" in line.lower():
            return line[:200]
    return "it gave no reason"


def _read_json(path: Path) -> dict[str, Any]:
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _write_json(path: Path, data: dict[str, Any]) -> None:
    """Written beside its place and moved in, readable by its owner only: it may hold a credential."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.new")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=2) + "\n")
    os.replace(tmp, path)


async def _run(*args: str, timeout: float) -> dict[str, Any]:
    proc = await asyncio.create_subprocess_exec(*args, stdin=asyncio.subprocess.DEVNULL,
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(proc.wait(), 5)
        return {"code": -1, "stdout": "", "stderr": "took too long"}
    return {"code": proc.returncode, "stdout": out.decode("utf-8", "replace"), "stderr": err.decode("utf-8", "replace")}
