"""The key a worker in another container shows Rouh, in place of being on the same machine.

Rouh's internal addresses (`/internal/...`: a job's note to the owner, the tools a run uses, its
agent instructions, a task's status) answer only a caller on this machine (`web/common.py`,
`from_this_machine`). On the server that is every run. In the containers every Rouh instance runs
(deploy/stack/compose.yml), the runs are in the worker, another container, so until 29 October
2026 none of them could reach Rouh at all (CONTAINERS.md, `callbacks.*`).

So Rouh makes one key at its start and writes it, with the address the worker reaches it at,
into the volume the two share (`ROUH_WORKER_KEY_FILE`, /run/one/rouh-worker.json in the stack,
readable by the worker's user only). A caller that shows it in `X-Rouh-Worker-Key` is let in as
one on this machine would be, and nothing more: it still may not have come through a proxy, and
the relay still answers 404 to every internal address (`rouh/relay.py`). The key is not a model
key or anybody's login: it opens exactly what being on the same machine opens on the server.

    {"url": "http://core:8021", "token": "..."}

**One Rouh writes it, and keeps it.** Every run in the worker is handed the file's path, so a copy of
Rouh a run starts for a check inherits it too. On 22 December 2026 at 04:31 a night's refactoring run
started Rouh's own checks, whose throwaway server wrote its own address and key into the live file and
was gone a few seconds later: for 80 minutes, until Rouh next started, every chat's Claude Code process
and every run called a dead address, so no chat had improve_myself, assistant_job or any other of Rouh's
tools (it had happened on 2 November and 7 December too). So a Rouh writes the shared file only when it
was told the address the worker reaches it at (`ROUH_INTERNAL_URL`, which the stack gives the core alone
and no run is handed), and the core puts its own back within seconds of anything changing it (`keep`).

The callers (`rouh/worker_mcp.py`, `bin/rouh-task`, `bin/rouh`, `one/agents.py`) are standard
library only and read the same file the same way, by the same name.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import secrets
import threading
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

HEADER = "X-Rouh-Worker-Key"
#: Where the key is kept, or "" where there is no worker in another container (the server).
PATH = os.environ.get("ROUH_WORKER_KEY_FILE", "").strip()

#: The file the stack's core and worker share (deploy/stack/compose.yml), the same name as
#: `worker_mcp.KEY_FILE`.
SHARED = "/run/one/rouh-worker.json"
#: How often the core looks whether the file is still its own, in seconds: one stat, and a read only
#: when it changed.
KEEP_SECONDS = 3.0

_cache: dict = {"mtime": None, "token": ""}
_keeping: threading.Thread | None = None
#: The core's own key while it keeps the file (`keep`): the one it lets in, whatever the file says.
_held: dict = {}
#: Ends the watch: a check's only, never the core's.
_stop = threading.Event()


def _read(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            said = json.load(fh)
    except (OSError, ValueError):
        return {}
    return said if isinstance(said, dict) else {}


def _write(path: str, said: dict) -> None:
    tmp = f"{path}.new.{os.getpid()}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(said, fh)
    os.replace(tmp, path)


def _loopback(url: str) -> bool:
    return (urlsplit(url).hostname or "") in ("127.0.0.1", "localhost", "::1")


def _not_ours(path: str, url: str) -> str:
    """Why this process may not write the file, or "". One that was not told the address the worker
    reaches it at is a copy somebody started for a check, and the file may be the live Rouh's."""
    if os.environ.get("ROUH_INTERNAL_URL", "").strip():
        return ""
    if os.path.realpath(path) == os.path.realpath(SHARED):
        return "it is the live Rouh's, and this copy was not told an address the worker reaches it at"
    there = str(_read(path).get("url") or "")
    if there and not _loopback(there):
        return f"it is the key of the Rouh at {there}, not of this copy at {url}"
    return ""


def ensure(path: str = "") -> bool:
    """Make the key once, at Rouh's start, when there is a worker to hand it to. Kept across
    restarts, so a run already going keeps reaching Rouh; made again only when it is missing. A copy of
    Rouh that is not the one the worker reaches never writes over that one's (`_not_ours`)."""
    path = path or PATH
    if not path or not os.path.isdir(os.path.dirname(path) or "."):
        return False
    url = os.environ.get("ROUH_INTERNAL_URL", "").strip() or f"http://127.0.0.1:{os.environ.get('ROUH_PORT', '8021')}"
    said = _read(path)
    if said.get("token") and said.get("url") == url:
        return True
    why = _not_ours(path, url)
    if why:
        log.warning("the worker's key in %s was left alone: %s", path, why)
        return False
    _write(path, {"url": url, "token": secrets.token_urlsafe(32)})
    log.info("made the key the worker shows Rouh, in %s", path)
    return True


def put_back(path: str, held: dict) -> bool:
    """The file written again as `held`, when it says anything else. True when it had to be."""
    found = _read(path)
    if found.get("url") == held["url"] and found.get("token") == held["token"]:
        return False
    _write(path, held)
    log.warning("the key the worker shows Rouh had been changed (it named %s) and was put back, in %s",
                found.get("url") or "nothing", path)
    return True


def keep(path: str = "") -> bool:
    """From now on, the core's own key put back whenever the file says anything else, so whatever a run
    does to it, chats and runs lose Rouh for seconds and never until its next start. Only in the Rouh the
    worker's address was given to; the same key goes back, so a run that read it before is still let in."""
    global _keeping, _held
    path = path or PATH
    if not path or not os.environ.get("ROUH_INTERNAL_URL", "").strip():
        return False
    if _keeping is not None and _keeping.is_alive():
        return True
    held = _read(path)
    if not held.get("url") or not held.get("token"):
        return False
    _held = {**held, "path": path}

    def watch() -> None:
        seen = None
        while not _stop.is_set():
            try:
                st = os.stat(path)
                now = (st.st_mtime_ns, st.st_ino, st.st_size)
            except OSError:
                now = None
            if now is None or now != seen:
                try:
                    # After a write of its own the file is looked at once more, and that is what was seen.
                    seen = None if put_back(path, held) else now
                except OSError:
                    log.warning("the key for the worker could not be put back", exc_info=True)
            _stop.wait(KEEP_SECONDS)

    _keeping = threading.Thread(target=watch, name="rouh-worker-key", daemon=True)
    _keeping.start()
    return True


def token(path: str = "") -> str:
    path = path or PATH
    if not path:
        return ""
    if _held.get("path") == path:
        return str(_held["token"])
    try:
        mtime = os.stat(path).st_mtime
    except OSError:
        return ""
    if _cache["mtime"] != mtime:
        _cache["token"] = str(_read(path).get("token") or "")
        _cache["mtime"] = mtime
    return _cache["token"]


def shown(request) -> bool:
    """Whether this request carries the worker's key."""
    got = request.headers.get(HEADER, "")
    want = token()
    return bool(got and want) and hmac.compare_digest(got.encode(), want.encode())
