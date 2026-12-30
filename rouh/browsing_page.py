"""Reading a page in one of Rouh's browsers (`rouh/browsing.py`).

What a field on it is, for what may be typed into it (`_field_kind`), what the outline calls a
thing by its ref (`_named`), where the page is, waiting for it to settle, and one page loaded
and read whole for `Desk.read` (`_read`, answered as a `Reading`).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import re
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from .browsing_errand import Errand
from .browsing_gatekeeper import Gatekeeper, _not_reached
from .browsing_words import _first_line

#: What a page's `autocomplete` says when a field holds something Rouh must
#: never type: a password, a one-time code, a card's number or its code, and
#: what kind of field each is (`_field_kind`).
_SECRET_AUTOCOMPLETE = {"current-password": "login_password", "new-password": "password",
                        "one-time-code": "code", "cc-number": "card", "cc-csc": "card",
                        "cc-exp": "card", "cc-exp-month": "card", "cc-exp-year": "card"}
_CARD_NAME = re.compile(r"cvv|cvc|csc|card.?num|cardnumber|ccnum", re.IGNORECASE)
_CODE_NAME = re.compile(r"passcode|\bpin\b|\botp\b|one.?time|security.?code", re.IGNORECASE)
_PASSWORD_NAME = re.compile(r"passw|pwd", re.IGNORECASE)
_EMAIL_NAME = re.compile(r"e-?mail", re.IGNORECASE)
#: The kinds of field the model never types into, whatever it was told.
SECRET_KINDS = ("card", "code", "login_password", "password")

#: The keys the model may press by name. Anything else is one character.
_KEYS = {"Enter", "Escape", "Tab", "Backspace", "Delete", "Space", "Home", "End",
         "PageUp", "PageDown", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
         "Shift+Tab"}

#: A ref from the outline: `e12`, or `f1e12` inside a frame.
_REF = re.compile(r"^(?:f\d+)?e\d+$")

#: How much of a page `Desk.read` hands back. A long page is cut here with a
#: line that says so, rather than filling the window with one page.
PAGE_CHARS = 60000

#: How long a page read once may take to load, and how long it is then given
#: for what its scripts draw, which is most of what a browser reads that a
#: fetch cannot.
READ_LOAD_MS = 30000
READ_SCRIPTS_MS = 6000
#: The longest a page read once may take, all of it, whatever it is doing: a
#: page that keeps loading itself again, as a check for bots can, would
#: otherwise hold a turn for as long as it kept at it.
READ_SECONDS = 60


@dataclass
class Reading:
    """One page read by `Desk.read`: what it said, or why it could not be read.

    `error` is empty when the page was read, and is otherwise a sentence that
    fits after "the browser said", such as "the site answered 403 Forbidden".
    """

    url: str
    title: str = ""
    text: str = ""
    error: str = ""
    #: Whether the page was a check for bots that only a person can pass,
    #: which the Live browser can hand them.
    bot_check: bool = False

    @property
    def ok(self) -> bool:
        return not self.error


async def _read(page, url: str, gate: Gatekeeper) -> Reading:
    """The page at `url`, loaded and read as the text a person would see on it."""
    # The last document the page's own frame loaded. A redirect made by the
    # page's own script lands after `goto` has already answered, and that
    # later answer is the one that says whether there is a page to read.
    landed = {}

    def note(response) -> None:
        with contextlib.suppress(Exception):
            if response.request.is_navigation_request() and response.frame == page.main_frame:
                landed["response"] = response

    page.on("response", note)
    since = time.time()
    try:
        first = await page.goto(url, wait_until="domcontentloaded", timeout=READ_LOAD_MS)
    except Exception as exc:
        why = _not_reached(gate, (urlsplit(url).hostname or "").lower(), since, exc)
        if why:
            return Reading(url=url, error=why)
        return Reading(url=url, error=f"the page would not load ({_first_line(exc)})")
    # A page drawn by its scripts has nothing on it until they have run.
    with contextlib.suppress(Exception):
        await page.wait_for_load_state("load", timeout=READ_SCRIPTS_MS)
    with contextlib.suppress(Exception):
        await page.wait_for_load_state("networkidle", timeout=READ_SCRIPTS_MS)
    title = ""
    with contextlib.suppress(Exception):
        title = " ".join(str(await page.title() or "").split())
    where = _page_url(page) or url
    answer = landed.get("response") or first
    status = answer.status if answer is not None else 0
    if status >= 400:
        headers = {}
        with contextlib.suppress(Exception):
            headers = await answer.all_headers()
        # Cloudflare says so in a header when the page is its check for bots
        # rather than the site: "Just a moment...", which a person can pass
        # and nothing here tries to.
        checked = str(headers.get("cf-mitigated") or "").lower() == "challenge"
        said = f"the site answered {status}"
        with contextlib.suppress(Exception):
            if answer.status_text:
                said += f" {answer.status_text}"
        if checked:
            said += ", with a check for bots that only a person can pass"
        elif title:
            said += f", with a page titled {json.dumps(title)}"
        return Reading(url=where, title=title, error=said, bot_check=checked)
    try:
        text = await page.evaluate("() => document.body ? document.body.innerText : ''")
    except Exception as exc:
        return Reading(url=where, title=title,
                       error=f"the page could not be read ({_first_line(exc)})")
    text = _tidy(str(text or ""))
    if not text:
        return Reading(url=where, title=title,
                       error="the page loaded with nothing on it to read")
    if len(text) > PAGE_CHARS:
        text = text[:PAGE_CHARS].rstrip() + "\n... the rest of the page is cut off here."
    return Reading(url=where, title=title, text=text)


def _plain_agent(version: str) -> str:
    """What Chrome of this version calls itself on Linux when it has a window."""
    return ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
            f"Chrome/{version or '141.0.0.0'} Safari/537.36")


async def _dismiss(dialog) -> None:
    with contextlib.suppress(Exception):
        await dialog.dismiss()


def _tidy(text: str) -> str:
    """A page's text with the blank space a layout leaves between its parts
    closed up: no line is longer at its end than its words, and never more
    than one empty line in a row."""
    lines = [line.rstrip() for line in text.replace("\r", "").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _shown_url(errand: Errand) -> str:
    """The address to show: the page's, or the one it failed to reach."""
    url = _page_url(errand.page)
    return errand.tried if url.startswith("chrome-error:") and errand.tried else url


def _page_url(page) -> str:
    with contextlib.suppress(Exception):
        return str(page.url or "")
    return ""


def _named(outline: str, ref: str) -> str:
    """What the outline calls the thing with that ref: `the "Book" button`."""
    found = re.search(r'-\s+(\w+)(?:\s+"((?:[^"\\]|\\.)*)")?[^\n]*\[ref=' + re.escape(ref)
                      + r"\]", outline or "")
    if not found:
        return ""
    role, words = found.group(1), (found.group(2) or "").strip()
    role = {"textbox": "field", "combobox": "list", "searchbox": "search box",
            "checkbox": "tick box", "generic": ""}.get(role, role)
    words = words[:60]
    if words and role:
        return f"the {json.dumps(words, ensure_ascii=False)} {role}"
    if words:
        return json.dumps(words, ensure_ascii=False)
    return f"the {role}" if role else ""


async def _settle(page) -> None:
    """Give a page a moment to finish what a press started."""
    await asyncio.sleep(0.3)
    with contextlib.suppress(Exception):
        await page.wait_for_load_state("domcontentloaded", timeout=10000)
    with contextlib.suppress(Exception):
        await page.wait_for_load_state("load", timeout=4000)


async def _field_kind(target) -> str:
    """What a field is, for what may be typed into it: "card", "code", "login_password"
    (an existing account's), "password" (a new one's), "email", or "" for anything else.

    A field that cannot be read is a password's, which nobody types: what cannot be
    checked is never typed into blind.
    """
    try:
        said = await target.evaluate(
            "e => [e.type || '', e.getAttribute('autocomplete') || '', e.name || '',"
            " e.id || '', e.getAttribute('aria-label') || '',"
            " e.getAttribute('placeholder') || ''].join('\\n')", timeout=4000)
    except Exception:
        return "login_password"
    return field_kind(*(str(said or "") + "\n" * 6).split("\n")[:6])


def field_kind(kind: str, autocomplete: str, *names: str) -> str:
    """`_field_kind` from what the field says of itself: its type, its autocomplete,
    and its name, id, label and placeholder."""
    kind = kind.strip().lower()
    marks = [_SECRET_AUTOCOMPLETE[p] for p in autocomplete.lower().split()
             if p in _SECRET_AUTOCOMPLETE]
    for wanted in ("card", "code", "login_password", "password"):
        if wanted in marks:
            return wanted
    names = tuple(n for n in names if n)
    if any(_CARD_NAME.search(n) for n in names):
        return "card"
    if any(_CODE_NAME.search(n) for n in names):
        return "code"
    if kind == "password" or any(_PASSWORD_NAME.search(n) for n in names):
        return "password"
    if kind == "email" or "email" in autocomplete.lower().split() \
            or any(_EMAIL_NAME.search(n) for n in names):
        return "email"
    return ""
