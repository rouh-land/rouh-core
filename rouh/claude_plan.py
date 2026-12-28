"""Whether this Rouh's own Claude Code is signed in on a Claude plan, so a use's one question can be asked
there at $0 per use rather than of Anthropic's per-use API.

Petar, 20 December 2026 (task 182, after step 182-36): "no no, I meant it needs to be subscription for
everybody, but only if that feature is for everybody. if it is improving the memory/judge, that is
developer and creator only. otherwise none of this should be api-based if it can be subscription."

So every Rouh asks its own worker (`one/claude_signin.py`, its status), which is signed in by that Rouh's
owner on Rouh's own page (Connections, Sign in with Claude): each Rouh runs on its own owner's plan and
never on anybody else's. A Claude Code that uses the installation's Anthropic API key (through the key
proxy, an ``apiKeyHelper`` or an ``ANTHROPIC_API_KEY``) is not a plan: those calls cost per use either way,
so they keep the per-use API, which says what they cost.

`know` asks the worker at most once every `FRESH` seconds and is awaited before a use is asked
(`llm.ask`, `genelog.ask_model`) and before the Models page is drawn; `on` reads what it last said,
without waiting, for the code that decides (`modeldefaults`). When the worker cannot be asked, the last
answer stands, over a restart of Rouh too (`plan_state`, 28 December 2026: until then the first questions after
every restart were paid for); only before there ever was one is the answer None: not known, so the per-use API.
"""
from __future__ import annotations

import logging
import threading
import time

from . import plan_state

log = logging.getLogger("rouh.claude_plan")

#: How long one answer from the worker holds, in seconds.
FRESH = 120.0

#: What makes Claude Code answer on the per-use API rather than on the plan, as its status names it
#: (`one/claude_signin.overrides`): a key, a bearer token, or a helper that prints a key.
API_OVERRIDES = frozenset({"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "apiKeyHelper"})

_LOCK = threading.Lock()
#: [when last asked (monotonic), on the plan: True, False or None, the status as the worker said it]
_STATE: list = [0.0, None, {}]


def on_plan_from(status: dict) -> bool:
    """Whether a status from the worker means Claude Code answers on a Claude plan: signed in, and not
    through the installation's API key in any of its ways."""
    if not status.get("signed_in"):
        return False
    if status.get("api_key_through_proxy"):
        return False
    if "api" in str(status.get("method") or "").lower():
        return False
    return not (API_OVERRIDES & set(status.get("overridden_by") or []))


def on() -> bool | None:
    """What the worker last said: True on a plan, False not, None not known yet. Never waits."""
    with _LOCK:
        known = _STATE[1]
    return known if known is not None else plan_state.last("claude_plan")


def said() -> dict:
    """The worker's last status (whom it is signed in as, the plan), for the page; {} before one."""
    with _LOCK:
        return dict(_STATE[2])


def put(value: bool | None, status: dict | None = None) -> None:
    """Sets what is known, now: for the answer just read, and for a check of one's own."""
    keep = {k: (status or {}).get(k) for k in ("email", "subscriptionType", "method", "signed_in")
            if (status or {}).get(k)}
    with _LOCK:
        if value is not _STATE[1]:
            log.info("this Rouh's Claude Code on a Claude plan: %s", value)
        _STATE[:] = [time.monotonic(), value, keep]
    plan_state.keep("claude_plan", value)


async def know(force: bool = False) -> bool | None:
    """Asks the worker whether Claude Code is signed in on a plan, at most once every `FRESH` seconds, and
    keeps the answer (`on`). Never raises."""
    with _LOCK:
        fresh = _STATE[0] and time.monotonic() - _STATE[0] < FRESH
    known = on()
    if fresh and not force:
        return known
    from .one_client import OneClient

    try:
        status = await OneClient(timeout=15).ask("claude_signin", do="status")
    except Exception as exc:  # noqa: BLE001 - not reachable: the last answer stands
        with _LOCK:
            _STATE[0] = time.monotonic()
        log.debug("whether Claude Code is on a plan could not be asked: %s", exc)
        return known
    status = status if isinstance(status, dict) else {}
    if plan_state.silent(status):
        with _LOCK:
            _STATE[0] = time.monotonic()
        return known
    value = on_plan_from(status)
    put(value, status)
    return value
