"""The inbox in the morning brief: how much is unread, and the newest of it."""
from __future__ import annotations

import asyncio
import re

from .shared import _google_trouble


def _sender(value: str) -> str:
    """The name in "Ana Ivanova <ana@x.test>", or the address when there is no name."""
    value = str(value or "").strip()
    found = re.match(r'^\s*"?([^"<]+?)"?\s*<[^>]+>\s*$', value)
    return (found.group(1) if found else value)[:80]


async def _mail(services) -> dict:
    """How much is unread, and the newest unread mail from the last day."""
    if services is None:
        return {"ok": False, "note": "Google is not connected, so your inbox is not here."}
    try:
        counts, newest = await asyncio.gather(
            services.gmail.inbox_counts(),
            services.gmail.recent(4, "in:inbox is:unread newer_than:1d"))
    except Exception as exc:
        return {"ok": False, "note": _google_trouble(exc, "inbox")}
    return {"ok": True, "unread": counts.get("unread", 0),
            "newest": [{"from": _sender(one.get("from")),
                        "subject": (one.get("subject") or "(no subject)")[:200],
                        "link": "https://mail.google.com/mail/u/0/#inbox/"
                                + (one.get("thread_id") or one.get("id") or "")}
                       for one in newest[:3]]}
