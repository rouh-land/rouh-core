"""The export fetched by Rouh from the download link in Notion's email (`rouh/notion_import.py`).

‹owner›, 1 January 2027: "I probably will have a download link, not file. Just in case make both available."

- **The link is a secret**: whoever has it may be able to download everything. It is kept encrypted in the upload's own
  folder, in no backup, only until the file is here or cannot be had, and no log, error or address ever holds it. That is
  why this speaks `http.client`: httpx writes every address it asks for into the log.
- **Only from Notion**: https on notion.com and notion.so, looked at again on every redirect, and never where the name
  leads to an address inside a network. A site somebody made with Notion is on notion.site, and is not taken.
- **What the emails hold now** (looked at on 1 January 2027): an address on mg.mail.notion.com, which leads to
  file.notion.com, and that gave the file only to a browser signed in to Notion. Rouh then says so; it never asks for a
  Notion password.
- It goes on in the background, from where it was after a break.
"""
from __future__ import annotations

import http.client
import re
import ssl
import time
from urllib.parse import parse_qs, urljoin, urlsplit

HOSTS = ("notion.com", "notion.so")
HOPS = 8
TRIES = 6

ITSELF = "Open the link in Notion's email yourself and download the zip."
SIGNED_IN = "Notion gives this file only to a browser that is signed in to Notion. " + ITSELF
EXPIRED = "This link has expired: Notion's links last 7 days. Export again from Notion, and use the new one."
ELSEWHERE = "This link leads away from Notion, so Rouh did not follow it. " + ITSELF
AWAY = "Notion did not answer, or stopped in the middle, several times over. Try the link again later, or download the zip yourself."


class Refused(Exception):
    """It cannot be had this way; the words are for its owner and never hold the link."""


class Broke(Exception):
    """The connection, this time: worth another try."""


def may(url: str) -> bool:
    """Whether this is an address of Notion's own."""
    try:
        at = urlsplit(url)
        port = at.port
    except ValueError:
        return False
    host = (at.hostname or "").lower()
    return at.scheme == "https" and port in (None, 443) and not at.username and not at.password \
        and any(host == h or host.endswith("." + h) for h in HOSTS) and url.isascii() and not re.search(r"[\x00-\x20\x7f]", url)


def check(url) -> str:
    """The link as pasted, or a ValueError that does not repeat it."""
    url = str(url or "").strip().strip("<>")
    if len(url) > 8000 or not may(url):
        raise ValueError("This is not a link to Notion. In Notion's email, copy the address of the download link: it begins with https and is on notion.com or notion.so.")
    return url


def _ask(url: str, headers: dict) -> tuple[http.client.HTTPSConnection, http.client.HTTPResponse]:
    from .inbox_unsubscribe import public_https

    if not may(url):
        raise Refused(ELSEWHERE)
    at = urlsplit(url)
    if why := public_https(f"https://{at.hostname}/"):
        raise Broke if "looked up" in why else Refused(ELSEWHERE)
    line = http.client.HTTPSConnection(at.hostname, 443, timeout=30, context=ssl.create_default_context())
    try:
        line.request("GET", (at.path or "/") + (f"?{at.query}" if at.query else ""),
                     headers={"User-Agent": "Mozilla/5.0 (compatible; export download)", "Accept": "*/*", "Accept-Encoding": "identity", **headers})
        return line, line.getresponse()
    except (OSError, http.client.HTTPException):
        line.close()
        raise Broke from None


def _late(url: str) -> bool:
    """Whether the address itself says its time is over."""
    said = (parse_qs(urlsplit(url).query).get("expirationTimestamp") or [""])[0]
    return said.isdigit() and int(said) / 1000 < time.time()


def answer(url: str, start: int = 0, tag: str = ""):
    """The line, the answer that is the file itself (from `start` on, when it can be), and the file's name."""
    headers = {"Range": f"bytes={start}-", "If-Range": tag} if start and tag else {}
    for _ in range(HOPS):
        line, got = _ask(url, headers)
        try:
            if got.status in (301, 302, 303, 307, 308) and got.getheader("Location"):
                url = urljoin(url, got.getheader("Location"))
                if re.match(r"/(login|signup)\b", urlsplit(url).path):
                    raise Refused(SIGNED_IN)
            elif got.status in (200, 206) and "html" not in (got.getheader("Content-Type") or "").lower():
                name = (parse_qs(urlsplit(url).query).get("downloadName") or [""])[0]
                kept, line = line, None
                return kept, got, name
            elif got.status == 429 or got.status >= 500:
                raise Broke
            elif got.status in (404, 410) or _late(url):
                raise Refused(EXPIRED)
            else:
                raise Refused(SIGNED_IN)   # its page that asks for a sign-in comes as 403, or as a page
        finally:
            if line is not None:
                line.close()
    raise Refused(ELSEWHERE)
