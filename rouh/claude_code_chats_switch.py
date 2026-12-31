"""The switch of the chats answered by Claude Code: the choice each person made, and the default for one who made none.

`is_on` says which way a person's chats are answered, from their row of `user_settings` (`SWITCH`) or from whether
Rouh's own Claude Code is signed in (`know_connection`, `default_on`). Turning it is `claude_code_chats.set_on`.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import threading
import time

log = logging.getLogger("rouh.claude_code_chats")

#: The person's switch, a row of `user_settings`: true when their chats are answered by Claude Code, false
#: when by the API ("Answer with API" in Chat Options). A new key since Claude Code became the default (Petar,
#: 3 December 2026: "it is time, make the code run chat the default chat"), so a choice made while it was an
#: experiment, off by default, does not hold it back; the old rows (`OLD_SWITCH`) are kept, never read.
SWITCH = "chats_answer_with"
OLD_SWITCH = "chats_on_claude_code"

_LOCK = threading.Lock()
#: (org, user) -> (when read, on)
_SEEN: dict[tuple[str, str], tuple[float, bool]] = {}
FRESH = 10.0

# ---------------------------------------------------------------------------------------------
# The switch
# ---------------------------------------------------------------------------------------------

#: Rouh's own Claude Code connection (Anatomy, Connections), as the worker last said: [when read, signed in],
#: None until it has ever said. Read before each turn (`know_connection`), at most once a `CONNECTION_FRESH`.
_CONNECTION: list = [0.0, None]
CONNECTION_FRESH = 60.0
#: How long a turn waits for a worker that is away (starting again after an update), in seconds, before it goes on.
CONNECTION_WAIT = 45.0


async def know_connection() -> bool | None:
    """Whether Rouh's own Claude Code is signed in, from the worker (`one/claude_signin.py`, its status), kept
    for `default_on`; None when no worker ever said (none in this installation, or a new one).

    A worker that cannot say now leaves the last answer standing (`plan_state`), and one that is away is waited
    for a little. Until 28 December 2026 either made it None, and the turn was answered by the paid API without a
    word: seven turns in three days, $3.02, on a Rouh whose chats all run on its owner's plan (task 182)."""
    from . import plan_state

    now = time.monotonic()
    if _CONNECTION[1] is None:
        _CONNECTION[1] = plan_state.last("claude_signed_in")
    if _CONNECTION[0] and now - _CONNECTION[0] < CONNECTION_FRESH:
        return _CONNECTION[1]
    from .one_client import OneClient, OneUnavailable

    got: dict = {}
    while True:
        asked = time.monotonic()
        try:
            got = await OneClient(timeout=10).ask("claude_signin", do="status")
        except OneUnavailable:
            # Away, not busy: it said so at once. Waited for only by a Rouh whose chats run there.
            if (_CONNECTION[1] is True and time.monotonic() - asked < 5
                    and time.monotonic() - now + 2 < CONNECTION_WAIT):
                await asyncio.sleep(2)
                continue
        except Exception:  # noqa: BLE001 - not known: what it last said stands
            log.debug("whether Claude Code is signed in could not be asked", exc_info=True)
        break
    if "signed_in" not in got and (not got or plan_state.silent(got)):
        _CONNECTION[0] = time.monotonic()
        return _CONNECTION[1]
    signed_in = bool(got.get("signed_in"))
    plan_state.keep("claude_signed_in", signed_in)
    from . import claude_code_paid

    claude_code_paid.heard_status(got)
    if signed_in != _CONNECTION[1]:
        with _LOCK:
            _SEEN.clear()
    _CONNECTION[:] = [time.monotonic(), signed_in]
    return signed_in


def default_on(user_id: str) -> bool:
    """Whether a person who has not chosen is answered by Claude Code: an administrator is, on Rouh's own
    Claude Code connection (`freechat.connection_for`), while that connection is signed in. Anybody else's
    chats would run on their own Claude subscription, which may not be connected, so they keep the API until
    they turn it on themselves.

    The sign-in is part of it since 8 December 2026: from 3 December every chat of a Rouh whose Claude Code
    was never signed in (a new one set up with an API key, or one updated to this) was answered "Rouh's
    Claude Code connection is not signed in", and the stack test's chats with it."""
    from . import freechat

    return _CONNECTION[1] is True and freechat.may_use_workspace(str(user_id))


def is_on(org_id: str, user_id: str) -> bool:
    """Whether this person's chats are answered by Claude Code: their own choice, else the default
    (`default_on`). Sync: it reads the database."""
    key = (str(org_id or ""), str(user_id or ""))
    if not key[1]:
        return False
    with _LOCK:
        seen = _SEEN.get(key)
    if seen is not None and time.monotonic() - seen[0] < FRESH:
        return seen[1]
    from .models import UserSetting

    value = UserSetting.objects.filter(user_id=key[1], org_id=key[0], name=SWITCH).values_list(
        "value", flat=True).first()
    on = None
    with contextlib.suppress(ValueError, TypeError):
        on = json.loads(value) == "claude_code" if value else None
    if on is None:
        on = default_on(key[1])
    with _LOCK:
        _SEEN[key] = (time.monotonic(), on)
    return on
