"""The words and addresses the live browser speaks in (`rouh/browsing.py`).

How a refusal at the person's step begins (`STOPPED`), the one error that says why there is no
browser (`CannotBrowse`), which address it may be sent to (`_address`), an address as it may be
shown or written down - its secrets hidden (`_masked`), or no query at all (`_bare`) - and the
small words for a size, a number of times and an error.
"""
from __future__ import annotations

import re
from urllib.parse import unquote_plus, urlsplit

#: How a press held back as the person's commitment begins (`Desk._commitment`),
#: so the tool can hand the browser over and tell the phone.
STOPPED = "Stopped at the person's step."


class CannotBrowse(RuntimeError):
    """The browser cannot be started here, with the sentence that says why."""


#: The names of the parts of an address whose values Rouh is not shown: a
#: form that sends by GET puts what was typed into the address, and a card
#: number or a password typed by the person must not come back to the model
#: in the next page it reads.
_SECRET_QUERY = re.compile(r"passw|pwd|pass$|^pin$|cvv|cvc|csc|card|ccnum|otp|"
                           r"^code$|token|secret|auth", re.IGNORECASE)


def _masked(url: str) -> str:
    """An address with the values of anything secret in its query hidden."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    if not parts.query:
        return url
    kept = []
    for pair in parts.query.split("&"):
        name = pair.split("=", 1)[0]
        kept.append(f"{name}=(hidden)" if "=" in pair and _SECRET_QUERY.search(
            unquote_plus(name)) else pair)
    return parts._replace(query="&".join(kept)).geturl()


def _bare(url: str) -> str:
    """An address without its query and its fragment."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    return f"{parts.scheme}://{parts.netloc}{parts.path}" if parts.netloc else url


#: What the browser says to one of Rouh's own addresses (`rouh/rouhlinks.py`).
_OWN_REFUSED = ("{url} is one of Rouh's own pages. It is never opened in the browser, "
                "which would see only its sign-in page: read it with read_rouh_link, which "
                "reads it inside Rouh as the person.")


def _address(said: str) -> str:
    """An address the browser may be sent to, or nothing.

    A site's bare name is taken to mean its https address, which is what a
    person means by "go to booking.com". Nothing but http and https: a file on
    this machine, a browser's own settings page or a script is not a website.
    """
    said = said.strip()
    if not said or len(said) > 2000 or any(c.isspace() for c in said):
        return ""
    if "://" not in said:
        said = "https://" + said
    try:
        parts = urlsplit(said)
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return ""
    return said


def _short(url: str) -> str:
    try:
        parts = urlsplit(url)
    except ValueError:
        return url[:60]
    host = (parts.hostname or "")
    return host[4:] if host.startswith("www.") else host or url[:60]


def _first_line(exc: Exception) -> str:
    text = str(exc).strip().splitlines()
    first = text[0] if text else type(exc).__name__
    return first.replace("Locator.", "").replace("Page.", "")[:200]


def _size(n: int) -> str:
    if n < 1024:
        return f"{n} bytes"
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{round(n / 1024)} KB"


def _times(n: int) -> str:
    return {1: "once", 2: "twice"}.get(n, f"{n} times")
