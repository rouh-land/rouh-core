"""A boxed job: Claude Code working on a scratch copy of one folder, held in by the kernel.

A page's guest asks Rouh for a big change to that page (a LARGE request). Rouh's core has no
Claude Code, so it asks this program (``boxed_job``, which only Rouh's own connection may send,
`one/rules.py`), and this program runs the unmodified ``claude`` in print mode on a copy of the
page's folder and hands back what changed. Nothing is changed in the workspace here: the core
decides what to do with the files it is handed.

Whose Claude it runs on (``connection``):

* ``guest``: the guest's own Claude Code folder (`claude_chat.config_dir`), which the guest signed
  in to themselves with Claude Code's own ``claude auth login``. Refused with ``not-connected``
  when that folder is not signed in. No key or token of anybody else is in its environment.
* ``owner``: the worker's own Claude Code sign-in (`one/claude_signin.py`). The core sends this only
  after the owner approved that exact request. The box gets a private Claude folder of its own
  holding copies (mode 600) of only what that sign-in needs: the long-lived token, base address
  and key helper from its settings, and the subscription's access token from ``.credentials.json``
  without its refresh token, so a box can never renew, and so spend, the owner's sign-in.
* ``api``: Claude Code on the installation's Anthropic key through the key proxy, the way
  `SignIn.use_api_key` points it there: an ``apiKeyHelper`` stand-in and the proxy's ``/anthropic``.

The box is the kernel's, not an instruction. The job starts through this very file
(``python -I boxed_job.py --box <spec> -- claude ...``), which locks itself with Landlock and then
becomes Claude Code:

* reading and running only beneath the system folders, Claude Code's own install and the job's
  scratch folder, so the workspace, Rouh's data, other people's Claude folders and the home folder
  do not exist for it;
* writing only beneath the job's scratch folder (its work folder, Claude folder, home and
  temporary folder) and /dev/null;
* TCP to one port only, the filter below, and no bind; no signal and no abstract unix socket
  outside the box (Landlock ABI 6 and later);
* Claude Code's own tools cut to Read, Edit, Write, Glob and Grep (no Bash, no web, no Task), with
  the rest denied a second time, and no MCP server at all.

The filter is a small proxy this program runs outside the box, on 127.0.0.1: it lets through only
CONNECT to api.anthropic.com:443 and, on the ``api`` connection, plain requests to the key proxy's
``/anthropic``, one request per connection; everything else is answered 403. It goes on through
the worker's own HTTPS_PROXY when there is one.

What Landlock does not hold, and why it is still a box: UDP, and connecting to a named unix socket
(no Landlock ABI before 9 checks either). Claude Code here has no tool that opens a socket, and the
one program's own socket answers nobody without a device token.

A kernel whose Landlock cannot close the network does not count: the job is refused with
``no-box``, never run unboxed.
"""
from __future__ import annotations

import asyncio
import contextlib
import ctypes
import json
import os
import shutil
import signal
import sys
import time
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

#: The tools Claude Code has in the box, and the ones denied a second time.
TOOLS = "Read,Edit,Write,Glob,Grep"
DENIED = "Bash,WebFetch,WebSearch,Task,Agent,NotebookEdit,TodoWrite,KillShell,BashOutput"
#: The connections a boxed job may run on.
CONNECTIONS = ("guest", "owner", "api")
#: How long a job may take: the default, and the most whatever the caller asks.
DEFAULT_SECONDS = 900
MOST_SECONDS = 1800
#: How much of a folder may be sent, and handed back.
MOST_FILES = 2000
MOST_BYTES = 40 << 20
#: The one place Claude Code's requests may go, besides the key proxy on ``api``.
ANTHROPIC = ("api.anthropic.com", 443)
#: The levels Claude Code's ``--effort`` takes.
EFFORTS = ("low", "medium", "high", "xhigh", "max")
#: What the subscription's sign-in needs in the box, from Claude Code's settings' ``env``.
SIGN_IN_ENV = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_BASE_URL")
#: Folders the box may read and run beneath, when they are there.
SYSTEM = ("/usr", "/lib", "/lib64", "/lib32", "/bin", "/sbin", "/etc", "/proc", "/sys", "/dev", "/opt")

# Landlock, from <linux/landlock.h> (the same numbers on x86_64 and arm64).
_LL_CREATE, _LL_ADD_RULE, _LL_RESTRICT = 444, 445, 446
_LL_VERSION = 1 << 0
_RULE_PATH, _RULE_PORT = 1, 2
_PR_SET_NO_NEW_PRIVS = 38
_EXECUTE, _WRITE_FILE, _READ_FILE, _READ_DIR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
_TRUNCATE, _IOCTL_DEV = 1 << 14, 1 << 15
#: Every filesystem right, by the ABI that added it.
_FS_BY_ABI = {1: (1 << 13) - 1, 2: 1 << 13, 3: _TRUNCATE, 5: _IOCTL_DEV}
#: The rights that make sense on a file rather than a folder.
_FILE_RIGHTS = _EXECUTE | _WRITE_FILE | _READ_FILE | _TRUNCATE | _IOCTL_DEV
_NET_BIND, _NET_CONNECT = 1 << 0, 1 << 1
_SCOPE_ABSTRACT_UNIX, _SCOPE_SIGNAL = 1 << 0, 1 << 1
#: The first ABI that can close TCP.
NET_ABI = 4
#: What the launcher exits with when it could not lock itself. It never runs the command unlocked.
BOX_FAILED = 126


# -- the box: this file, run as `python -I boxed_job.py --box <spec> -- argv` --------------------------

def _libc():
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    return libc


def landlock_abi() -> int:
    """The Landlock ABI this kernel offers, or 0."""
    if not sys.platform.startswith("linux"):
        return 0
    try:
        abi = _libc().syscall(_LL_CREATE, None, ctypes.c_size_t(0), ctypes.c_uint32(_LL_VERSION))
    except (OSError, AttributeError):
        return 0
    return int(abi) if abi > 0 else 0


def lock(spec: dict[str, Any]) -> int:
    """Lock this process, and all it starts, into the box ``spec`` says: ``read`` (read and run
    beneath), ``write`` (everything beneath), ``port`` (the one TCP port it may connect to).
    Returns the ABI; raises OSError when the kernel will not hold it."""
    abi = landlock_abi()
    if abi < NET_ABI:
        raise OSError(f"this kernel's Landlock (ABI {abi}) cannot close the network" if abi
                      else "this kernel has no Landlock")
    libc = _libc()
    every = sum(bits for since, bits in _FS_BY_ABI.items() if abi >= since)
    fields = [every, _NET_BIND | _NET_CONNECT] + ([_SCOPE_ABSTRACT_UNIX | _SCOPE_SIGNAL] if abi >= 6 else [])
    attr = (ctypes.c_uint64 * len(fields))(*fields)

    def call(*args):
        got = libc.syscall(*args)
        if got < 0:
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err))
        return got

    ruleset = call(_LL_CREATE, ctypes.byref(attr), ctypes.c_size_t(ctypes.sizeof(attr)), ctypes.c_uint32(0))

    def beneath(path: str, rights: int) -> None:
        try:
            fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        except FileNotFoundError:
            return
        try:
            if not os.path.isdir(path):
                rights &= _FILE_RIGHTS
            rights &= every
            # struct landlock_path_beneath_attr is packed: a u64 and an s32.
            raw = rights.to_bytes(8, sys.byteorder) + fd.to_bytes(4, sys.byteorder, signed=True)
            call(_LL_ADD_RULE, ctypes.c_int(ruleset), ctypes.c_int(_RULE_PATH),
                 ctypes.create_string_buffer(raw, len(raw)), ctypes.c_uint32(0))
        finally:
            os.close(fd)

    try:
        for path in spec.get("read") or []:
            beneath(str(path), _EXECUTE | _READ_FILE | _READ_DIR | (_IOCTL_DEV if str(path) == "/dev" else 0))
        beneath("/dev/null", _READ_FILE | _WRITE_FILE | _TRUNCATE)
        for path in spec.get("write") or []:
            beneath(str(path), every)
        port = int(spec.get("port") or 0)
        if port:
            # struct landlock_net_port_attr: two u64s.
            raw = _NET_CONNECT.to_bytes(8, sys.byteorder) + port.to_bytes(8, sys.byteorder)
            call(_LL_ADD_RULE, ctypes.c_int(ruleset), ctypes.c_int(_RULE_PORT),
                 ctypes.create_string_buffer(raw, len(raw)), ctypes.c_uint32(0))
        if libc.prctl(_PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), "no_new_privs was refused")
        call(_LL_RESTRICT, ctypes.c_int(ruleset), ctypes.c_uint32(0))
    finally:
        os.close(ruleset)
    return abi


def _launch(args: list[str]) -> None:
    """`boxed_job.py --box <spec json> [--cwd <folder>] -- argv`: lock, then become argv."""
    if "--" not in args:
        sys.stderr.write("box: nothing to run\n")
        raise SystemExit(BOX_FAILED)
    head, argv = args[:args.index("--")], args[args.index("--") + 1:]
    try:
        spec = json.loads(head[0])
        if spec.get("cwd"):
            os.chdir(spec["cwd"])
        lock(spec)
    except (OSError, ValueError, IndexError) as exc:
        sys.stderr.write(f"Refused. The box could not be closed, so nothing was run: {exc}\n")
        raise SystemExit(BOX_FAILED)
    try:
        os.execve(argv[0], argv, os.environ)
    except OSError as exc:
        sys.stderr.write(f"{argv[0]}: {exc.strerror}\n")
        raise SystemExit(127)


def launcher(spec: dict[str, Any], argv: list[str]) -> list[str]:
    """``argv``, started through this file, which locks itself into ``spec`` and becomes it."""
    return [sys.executable, "-I", os.path.abspath(__file__), "--box", json.dumps(spec), "--", *argv]


# -- the filter: the one address the box may reach -------------------------------------------------

def _no_proxy(host: str) -> bool:
    names = [n.strip().lower() for n in (os.environ.get("no_proxy") or os.environ.get("NO_PROXY") or "").split(",")]
    host = host.lower()
    return any(n and (host == n.lstrip(".") or host.endswith("." + n.lstrip("."))) for n in names)


class Filter:
    """A proxy on 127.0.0.1 that lets the box reach Anthropic, and the key proxy's ``/anthropic``
    when ``http_base`` names it, and nothing else."""

    def __init__(self, http_base: str = "") -> None:
        self.http_base = urlsplit(http_base) if http_base else None
        self.server: asyncio.AbstractServer | None = None
        self.port = 0
        #: What was let through and refused, for the answer and for proving it.
        self.allowed: list[str] = []
        self.refused: list[str] = []
        self._tasks: set[asyncio.Task] = set()

    async def start(self) -> int:
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.port = int(self.server.sockets[0].getsockname()[1])
        return self.port

    async def close(self) -> None:
        if self.server:
            self.server.close()
            with contextlib.suppress(Exception):
                await self.server.wait_closed()
        for task in list(self._tasks):
            task.cancel()

    def _upstream(self) -> tuple[str, int] | None:
        raw = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or ""
        if not raw:
            return None
        u = urlsplit(raw if "://" in raw else f"http://{raw}")
        return (u.hostname or "", u.port or 80) if u.hostname else None

    async def _open(self, host: str, port: int):
        """A connection to ``host:port``, through the worker's own proxy when it has one."""
        up = None if _no_proxy(host) else self._upstream()
        if not up:
            return await asyncio.wait_for(asyncio.open_connection(host, port), 30)
        reader, writer = await asyncio.wait_for(asyncio.open_connection(*up), 30)
        writer.write(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode())
        await writer.drain()
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 30)
        if b" 200" not in head.split(b"\r\n", 1)[0]:
            writer.close()
            raise OSError(f"the worker's proxy refused {host}:{port}")
        return reader, writer

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        if task:
            self._tasks.add(task)
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 30)
            line = head.split(b"\r\n", 1)[0].decode("latin-1")
            parts = line.split(" ")
            if len(parts) != 3:
                return await self._refuse(writer, line)
            method, target, _ = parts
            if method == "CONNECT":
                host, _, port = target.rpartition(":")
                allowed = {ANTHROPIC}
                hb = self.http_base
                if hb and hb.scheme == "https" and hb.hostname:
                    allowed.add((hb.hostname, hb.port or 443))
                if (host.lower(), int(port or 0) if port.isdigit() else 0) not in allowed:
                    return await self._refuse(writer, line)
                up_r, up_w = await self._open(host.lower(), int(port))
                self.allowed.append(line)
                writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                await writer.drain()
                await self._splice(reader, writer, up_r, up_w)
                return
            await self._plain(head, method, target, reader, writer)
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError, OSError, ValueError):
            pass
        finally:
            with contextlib.suppress(Exception):
                writer.close()

    async def _plain(self, head: bytes, method: str, target: str, reader, writer) -> None:
        """One plain request to the key proxy's ``/anthropic``, and its whole answer: one per connection,
        so a second request on the same connection cannot go anywhere else on that proxy."""
        hb, u = self.http_base, urlsplit(target)
        prefix = (hb.path.rstrip("/") + "/") if hb else ""
        if not (hb and hb.scheme == "http" and u.scheme == "http" and u.hostname == hb.hostname
                and (u.port or 80) == (hb.port or 80) and (u.path + "/").startswith(prefix)):
            return await self._refuse(writer, f"{method} {target}")
        lines = head.decode("latin-1").split("\r\n")
        headers = [h for h in lines[1:] if h and h.split(":", 1)[0].strip().lower()
                   not in ("connection", "proxy-connection", "keep-alive", "proxy-authorization")]
        if any(h.lower().startswith("transfer-encoding:") for h in headers):
            return await self._refuse(writer, f"{method} {target} (a chunked request)")
        length = 0
        for h in headers:
            if h.lower().startswith("content-length:"):
                length = int(h.split(":", 1)[1].strip())
        if length > (64 << 20):
            return await self._refuse(writer, f"{method} {target} (too large)")
        body = await reader.readexactly(length) if length else b""
        path = u.path + (f"?{u.query}" if u.query else "")
        up_r, up_w = await self._open(hb.hostname or "", hb.port or 80)
        self.allowed.append(f"{method} {target}")
        up_w.write(f"{method} {path} HTTP/1.1\r\n".encode("latin-1")
                   + "".join(f"{h}\r\n" for h in headers).encode("latin-1") + b"Connection: close\r\n\r\n" + body)
        await up_w.drain()
        try:
            while chunk := await up_r.read(65536):
                writer.write(chunk)
                await writer.drain()
        finally:
            up_w.close()

    async def _refuse(self, writer, what: str) -> None:
        self.refused.append(what)
        writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        with contextlib.suppress(Exception):
            await writer.drain()

    @staticmethod
    async def _splice(a_r, a_w, b_r, b_w) -> None:
        async def pump(r, w):
            try:
                while chunk := await r.read(65536):
                    w.write(chunk)
                    await w.drain()
            except (OSError, asyncio.CancelledError):
                pass
            finally:
                with contextlib.suppress(Exception):
                    w.close()
        await asyncio.gather(pump(a_r, b_w), pump(b_r, a_w))


# -- the job ------------------------------------------------------------------------------------------

class Refused(ValueError):
    """A job not run, with a short code the core reads and words a person reads."""

    def __init__(self, code: str, said: str) -> None:
        super().__init__(said)
        self.code, self.said = code, said


def safe_rel(rel: Any) -> str:
    """A path inside the folder, or Refused."""
    if not isinstance(rel, str) or not rel or "\x00" in rel or "\\" in rel:
        raise Refused("bad-path", f"{rel!r} is not a path inside the folder")
    p = PurePosixPath(rel)
    if p.is_absolute() or any(part in ("..", ".", "") for part in rel.split("/")):
        raise Refused("bad-path", f"{rel!r} is not a path inside the folder")
    return str(p)


def write_folder(work: Path, files: Any) -> dict[str, str]:
    """The scratch copy, written into ``work``: what was sent, by its safe path."""
    if not isinstance(files, dict):
        raise Refused("bad-files", "files must be {path: text}")
    if len(files) > MOST_FILES:
        raise Refused("too-many-files", f"{len(files)} files is more than the {MOST_FILES} a boxed job takes")
    sent: dict[str, str] = {}
    total = 0
    root = work.resolve()
    for rel, text in files.items():
        rel = safe_rel(rel)
        if not isinstance(text, str):
            raise Refused("bad-files", f"{rel} is not text")
        total += len(text.encode("utf-8"))
        if total > MOST_BYTES:
            raise Refused("too-large", f"the folder is more than the {MOST_BYTES >> 20} MB a boxed job takes")
        target = work / rel
        if not str(target.resolve()).startswith(str(root) + os.sep):
            raise Refused("bad-path", f"{rel} leaves the folder")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        sent[rel] = text
    return sent


def changes(work: Path, sent: dict[str, str]) -> tuple[dict[str, str | None], list[str]]:
    """Every file changed, added or removed since ``sent``: its new text, or None when it is gone; and
    what was added or changed that cannot be handed back as text."""
    out: dict[str, str | None] = {}
    refused: list[str] = []
    seen: set[str] = set()
    total = 0
    for here, dirs, names in os.walk(work, followlinks=False):
        for name in names:
            full = Path(here) / name
            rel = full.relative_to(work).as_posix()
            seen.add(rel)
            if full.is_symlink() or not full.is_file():
                refused.append(rel)
                continue
            raw = full.read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                refused.append(rel)
                continue
            if sent.get(rel) == text:
                continue
            total += len(raw)
            if total > MOST_BYTES or len(out) >= MOST_FILES:
                refused.append(rel)
                continue
            out[rel] = text
    for rel in sent:
        if rel not in seen:
            out[rel] = None
    return out, sorted(refused)


def _real(path: str) -> str:
    return os.path.realpath(path)


def _read_json(path: Path) -> dict[str, Any]:
    with contextlib.suppress(OSError, ValueError):
        got = json.loads(path.read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    return {}


def _private(path: Path, data: dict[str, Any]) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f)


def owner_copy(config: Path, timeout: float) -> str:
    """Copy into ``config`` only what the worker's own sign-in needs; answer the key proxy's address when
    that sign-in is the installation's key (so the filter lets it through), else ""."""
    from . import claude_signin

    s = _read_json(claude_signin.settings_file())
    env = s.get("env") if isinstance(s.get("env"), dict) else {}
    box: dict[str, Any] = {}
    kept = {k: str(env[k]) for k in SIGN_IN_ENV if env.get(k)}
    if kept:
        box["env"] = kept
    if s.get("apiKeyHelper"):
        box["apiKeyHelper"] = s["apiKeyHelper"]
    oauth = _read_json(claude_signin.config_dir() / ".credentials.json").get("claudeAiOauth")
    has_oauth = isinstance(oauth, dict) and bool(oauth.get("accessToken"))
    if not (kept.get("CLAUDE_CODE_OAUTH_TOKEN") or box.get("apiKeyHelper") or has_oauth):
        raise Refused("not-connected", "The worker's own Claude Code is not signed in (Anatomy, Connections).")
    if has_oauth and not kept.get("CLAUDE_CODE_OAUTH_TOKEN") and not box.get("apiKeyHelper"):
        left = (int(oauth.get("expiresAt") or 0) / 1000) - time.time()
        if left < timeout + 60:
            # The box never holds the refresh token, so it cannot renew the sign-in: a job that would
            # outlast the access token waits for the worker's own Claude Code to renew it.
            raise Refused("sign-in-renewing", "The worker's Claude sign-in renews within this job's time "
                                              "limit; try again in a few minutes.")
        _private(config / ".credentials.json",
                 {"claudeAiOauth": {k: v for k, v in oauth.items() if k not in ("refreshToken", "refreshTokenExpiresAt")}})
    _private(config / "settings.json", box)
    base = kept.get("ANTHROPIC_BASE_URL", "")
    return base if base and base == claude_signin.proxy_url() else ""


def api_copy(config: Path) -> str:
    """The key proxy way, in ``config``: answers its address."""
    from . import claude_signin

    base = claude_signin.proxy_url()
    if not base:
        raise Refused("not-connected", "This installation has no key proxy for Anthropic's API (ROUH_MODEL_PROXY).")
    _private(config / "settings.json", {"apiKeyHelper": f"echo {claude_signin.STAND_IN}",
                                        "env": {"ANTHROPIC_BASE_URL": base}})
    return base


async def run(settings, *, job_id: str, connection: str, user: str = "", files: Any, prompt: str,
              system: str = "", model: str = "", effort: str = "", timeout: float = DEFAULT_SECONDS) -> dict[str, Any]:
    """Run one boxed job and answer what changed (see the module's words)."""
    began = time.monotonic()
    answer: dict[str, Any] = {"ok": False, "error": "", "said": "", "files": {}, "refused": [], "model": "",
                              "usage": {}, "list_usd": 0.0, "seconds": 0.0, "box": ""}
    scratch: Path | None = None
    made = False
    filt: Filter | None = None
    try:
        from . import claude_ask, claude_chat, rules

        if not claude_chat.CHAT_ID.match(str(job_id or "")):
            raise Refused("bad-job", "a boxed job needs an id")
        if connection not in CONNECTIONS:
            raise Refused("bad-connection", f"connection must be one of {', '.join(CONNECTIONS)}")
        if not str(prompt or "").strip():
            raise Refused("bad-prompt", "a boxed job needs a prompt")
        limit = min(max(float(timeout or DEFAULT_SECONDS), 30.0), float(MOST_SECONDS))
        abi = landlock_abi()
        if abi < NET_ABI:
            raise Refused("no-box", ("this kernel has no Landlock" if not abi else
                                     f"this kernel's Landlock (ABI {abi}) cannot close the network")
                          + ", so the job was not run")
        answer["box"] = f"landlock abi {abi}"
        binary = claude_ask.find_claude(getattr(settings, "claude", ""))
        if not binary:
            raise Refused("no-claude", "Claude Code is not on this machine for the worker's user")

        scratch = Path(settings.data) / "boxed" / str(job_id)
        if scratch.exists():
            raise Refused("busy", "a boxed job with this id is already running")
        scratch.mkdir(parents=True, mode=0o700)
        made = True
        os.chmod(scratch, 0o700)
        work, home, tmp = scratch / "work", scratch / "home", scratch / "tmp"
        for d in (work, home, tmp):
            d.mkdir(mode=0o700)
        sent = write_folder(work, files)

        write = [str(scratch)]
        http_base = ""
        if connection == "guest":
            try:
                config = claude_chat.config_dir(settings, str(user or ""))
            except rules.Refused as exc:
                raise Refused("bad-user", str(exc))
            check_env = claude_chat.session_env(settings, str(user), "own")
            state = await claude_chat.status(binary, check_env, "own")
            if not state.get("connected"):
                raise Refused("not-connected", "This guest's own Claude Code is not signed in.")
            write.append(str(config))
        else:
            config = scratch / "claude"
            config.mkdir(mode=0o700)
            http_base = owner_copy(config, limit) if connection == "owner" else api_copy(config)

        filt = Filter(http_base)
        port = await filt.start()
        proxy = f"http://127.0.0.1:{port}"
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(home), "TMPDIR": str(tmp),
               "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "TERM": "dumb", "USER": os.environ.get("USER", "rouh"),
               "XDG_CONFIG_HOME": str(home / ".config"), "XDG_CACHE_HOME": str(home / ".cache"),
               "XDG_DATA_HOME": str(home / ".local/share"), "XDG_STATE_HOME": str(home / ".local/state"),
               "CLAUDE_CONFIG_DIR": str(config),
               "HTTPS_PROXY": proxy, "HTTP_PROXY": proxy, "https_proxy": proxy, "http_proxy": proxy,
               "NO_PROXY": "", "no_proxy": "",
               "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
               "DISABLE_TELEMETRY": "1", "DISABLE_ERROR_REPORTING": "1"}
        real = _real(binary)
        install = os.path.dirname(real)
        read = [p for p in SYSTEM if os.path.exists(p)] + [install, real]
        spec = {"read": read, "write": write, "port": port, "cwd": str(work)}
        argv = [real, "-p", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
                "--strict-mcp-config", "--setting-sources", "user", "--permission-mode", "acceptEdits",
                "--tools", TOOLS, "--disallowedTools", DENIED, "--disable-slash-commands"]
        if system:
            argv += ["--append-system-prompt", str(system)]
        if model:
            argv += ["--model", str(model)]
        if effort in EFFORTS:
            argv += ["--effort", effort]
        proc = await asyncio.create_subprocess_exec(
            *launcher(spec, argv), cwd=str(work), env=env, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=True, limit=16 << 20)
        try:
            out, err = await asyncio.wait_for(proc.communicate(str(prompt).encode("utf-8")), limit)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
            with contextlib.suppress(Exception):
                await proc.wait()
            raise Refused("timeout", f"Claude Code took longer than {int(limit)} seconds")
        finally:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
        if proc.returncode == BOX_FAILED:
            raise Refused("no-box", err.decode("utf-8", "replace").strip()[-300:] or "the box could not be closed")
        try:
            got = claude_ask.read_answer(out.decode("utf-8", "replace"))
        except rules.Refused as exc:
            said = err.decode("utf-8", "replace").strip().splitlines()
            raise Refused("claude-failed", (said[-1][:300] if said else str(exc)))
        answer.update(said=got.get("text") or "", model=got.get("model") or "", usage=got.get("usage") or {},
                      list_usd=float(got.get("list_usd") or 0))
        if got.get("refusal"):
            answer["error"] = "refusal"
        answer["files"], answer["refused"] = changes(work, sent)
        answer["ok"] = not answer["error"]
    except Refused as exc:
        answer.update(ok=False, error=exc.code, said=exc.said)
    finally:
        if filt:
            await filt.close()
            answer["blocked"] = filt.refused[:20]
        if made and scratch is not None:
            shutil.rmtree(scratch, ignore_errors=True)
        answer["seconds"] = round(time.monotonic() - began, 1)
    return answer


if __name__ == "__main__" and sys.argv[1:2] == ["--box"]:
    _launch(sys.argv[2:])
