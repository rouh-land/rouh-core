"""What the morning brief's sources share: what each is called on the page, the way out to
the web, the one question to a model, and how a Google that cannot be read is said."""
from __future__ import annotations

import html
import json
import logging
import re

import httpx

from .. import birthdays

log = logging.getLogger("rouh.morning_brief")

#: What each source is called on the page, so every section says where it came from.
SOURCES = {"birthdays": birthdays.SOURCE, "calendar": "Google Calendar", "weather": "Open-Meteo", "world": "BBC News",
           "ai": "YouTube", "mail": "Gmail", "reminders": "Clockwork (Schedule)",
           "history": "Wikipedia", "report": "Rouh's own records", "joke": "r/dadjokes on Reddit"}

SECONDS = 12.0

#: How long a model is given to pick the stories or condense the videos.
MODEL_SECONDS = 180.0


class Refused(ValueError):
    """A setting that cannot be kept, in words the page shows as they are."""


def _http() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=SECONDS, follow_redirects=True,
                             headers={"User-Agent": "Rouh morning brief (+https://rouh.ai)"})


def _text(node, tag: str) -> str:
    found = node.find(tag)
    return html.unescape((found.text or "").strip()) if found is not None and found.text else ""


async def _ask(who, purpose: str, system: str, text: str, max_tokens: int) -> dict | None:
    """One question to the model the Models page has for the morning brief, whichever
    company's it is (`rouh/llm.py`), answered with one JSON object.

    None when its model cannot be asked here, or its answer had no object in it;
    raises when it could not be reached, which the caller turns into a line on the page.
    """
    from .. import llm

    try:
        got = await llm.ask("morning_brief", system=system,
                            messages=[{"role": "user", "content": text}], max_tokens=max_tokens,
                            who=who, org_id=(who.org_id if who is not None else None) or None,
                            purpose=purpose, timeout=MODEL_SECONDS, read_only=True)
    except llm.Cannot:
        return None
    found = re.search(r"\{.*\}", got.text, re.S)
    try:
        got = json.loads(found.group(0)) if found else None
    except ValueError:
        got = None
    return got if isinstance(got, dict) else None


def _google_trouble(exc, what: str) -> str:
    from ..google_oauth import NeedsReconnect, NotConnected

    if isinstance(exc, NotConnected):
        return "Google is not connected. Connect it in Settings to see your " + what + " here."
    if isinstance(exc, NeedsReconnect):
        return "Google has withdrawn the connection. Connect it again in Settings."
    log.warning("the morning brief could not read the %s: %s", what, exc)
    said = re.sub(r"\s+", " ", str(exc)).strip()[:220]
    return f"Your {what} could not be read just now" + (f": {said}" if said else ".")
