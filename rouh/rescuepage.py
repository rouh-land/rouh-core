"""The recovery page, as Rouh's own pages know it: where it is, when there is one.

The page itself is the protected core's (``guard/rescue``, guard/README.md "The recovery page"), and nothing here
draws or serves it: its door is in front of Rouh's server (``guard/front/sitecustomize.py``), which says so in
the server's own environment. A Rouh whose protected core is from before 1.3 has none, and is never sent there.
"""
from __future__ import annotations

import asyncio
import os


def address() -> str:
    """"/recover", or "" where this Rouh's protected core has no recovery page."""
    return os.environ.get("ROUH_RESCUE_PAGE", "")


def link(host: str = "") -> str:
    """The whole address, as the owner types it on another device: this Rouh's own, else `host` (an origin)."""
    if not address():
        return ""
    from . import relay
    from .config import config

    base = relay.preferred_address() or str(getattr(config, "public_url", "") or "") or host
    return base.rstrip("/") + address() if base else ""


#: What an owner from before the recovery page is told, once, under the bell (Petar, 26 December 2026: "They need
#: the address before anything breaks, not after"). A new owner reads it in the setup (`web/firstrun.py`).
KNOWN = "recovery_told"


async def tell_once() -> None:
    from . import code_update, notices

    where = address() and link()
    if not where or code_update.state().get(KNOWN):
        return
    from .web import firstrun

    owner = await asyncio.to_thread(firstrun.the_owner)
    if owner is None or await asyncio.to_thread(firstrun.unfinished, owner):
        return
    said = await notices.notify(title="If Rouh\u2019s screen ever stays black", quiet=True, kind="rouh", key="recovery-page",
                                body=f"Open {where.split('://')[-1]}. It works when Rouh\u2019s own screen does not: "
                                     "there you go back to the last version that worked, or update. Nothing of yours is erased.",
                                link=code_update.ROUTE, link_label="Changes")
    if said is not None:
        code_update.know(KNOWN)


def screen() -> dict:
    """What the protected core saw of this Rouh's screen since the last change went live:
    {"looking", "opened", "failed", "why", "went_back": when it went back to the version that runs,
    "left": the release it went back from}; {} where it does not look."""
    from . import guardface

    if not guardface.here():
        return {}
    try:
        return guardface.ask("status", timeout=10).get("opened") or {}
    except (guardface.Refused, guardface.Unavailable):
        return {}
