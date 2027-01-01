"""What is inside a Gmail message as Google hands it over: its headers, when it arrived, its words,
its files and the calendar invitations it carries. Plain functions over the payload; nothing here
asks Google anything.
"""
from __future__ import annotations

import base64


def _first_header(payload: dict, name: str) -> str:
    """The first header of that name, which for one Gmail adds is Gmail's own."""
    for header in payload.get("headers") or []:
        if (header.get("name") or "").lower() == name:
            return header.get("value") or ""
    return ""


def _named_headers(payload: dict) -> dict:
    named = {}
    for header in payload.get("headers") or []:
        named[(header.get("name") or "").lower()] = header.get("value") or ""
    return named


def _arrived(body: dict, named: dict) -> float:
    """When a message arrived, in seconds since 1970, or 0 when nothing says.

    Gmail's own `internalDate` first, which is when the message reached the
    mailbox and is what Gmail sorts by; the Date header only when that is
    missing, because a Date header is whatever the sender's machine thought
    the time was.
    """
    try:
        at = int(body.get("internalDate") or 0) / 1000.0
    except (TypeError, ValueError):
        at = 0.0
    if at:
        return at
    try:
        from email.utils import parsedate_to_datetime

        return parsedate_to_datetime(named.get("date", "")).timestamp()
    except (TypeError, ValueError, IndexError):
        return 0.0


def _attachments(payload: dict) -> list[dict]:
    """The files hanging off a message: each one's part, name, kind and size."""
    out: list[dict] = []

    def walk(part: dict) -> None:
        name = part.get("filename") or ""
        if name and part.get("partId") is not None:
            out.append({"part": str(part.get("partId")), "name": name,
                        "type": part.get("mimeType") or "application/octet-stream",
                        "size": int((part.get("body") or {}).get("size") or 0)})
        for child in part.get("parts") or []:
            walk(child)

    walk(payload)
    return out


#: The kinds a calendar invitation travels as, and the endings of a calendar file.
CALENDAR_KINDS = ("text/calendar", "application/ics", "text/x-vcalendar")
CALENDAR_ENDINGS = (".ics", ".vcs")


def _calendar_parts(payload: dict) -> list[dict]:
    """The calendar invitations in a message: [{part, name, data, attachment_id}], at most four.

    `data` is the iCalendar text where Gmail sent the part inline, which it does for a small text
    part with no file name (the usual invitation); otherwise it is fetched by `attachment_id`, or
    by part for a named .ics file (`Gmail.calendar_text`).
    """
    out: list[dict] = []

    def walk(part: dict) -> None:
        kind = (part.get("mimeType") or "").lower()
        name = part.get("filename") or ""
        if kind in CALENDAR_KINDS or name.lower().endswith(CALENDAR_ENDINGS):
            body = part.get("body") or {}
            out.append({"part": str(part.get("partId") or ""), "name": name,
                        "data": _b64(body["data"]) if body.get("data") else "",
                        "attachment_id": "" if body.get("data") else str(body.get("attachmentId") or "")})
        for child in part.get("parts") or []:
            walk(child)

    walk(payload)
    return out[:4]


def _part_numbered(payload: dict, number: str) -> dict | None:
    """The part of a message with this part number and a file name, or None."""
    if str(payload.get("partId")) == number and payload.get("filename"):
        return payload
    for child in payload.get("parts") or []:
        found = _part_numbered(child, number)
        if found is not None:
            return found
    return None


def _message_bodies(payload: dict) -> tuple[str, str]:
    """The plain text and the HTML of a message, each joined up, either empty.

    A Gmail message is a tree: a multipart/alternative with a text part and an
    HTML part, a multipart/mixed with attachments beside it, or one part on its
    own. Both text kinds are gathered from the whole tree, and the plain one is
    used wherever there is one, because that is what the sender wrote rather
    than what their client drew. A part with a file name is an attachment even when it is text - a notes.txt
    sent along with the message - and is not read as the message itself.
    """
    plain: list[str] = []
    html: list[str] = []

    def walk(part: dict) -> None:
        kind = (part.get("mimeType") or "").lower()
        data = (part.get("body") or {}).get("data") or ""
        if data and not part.get("filename"):
            text = _b64(data)
            if kind == "text/plain":
                plain.append(text)
            elif kind == "text/html":
                html.append(text)
        for child in part.get("parts") or []:
            walk(child)

    walk(payload)
    return "\n".join(plain).strip(), "\n".join(html).strip()


def _b64(data: str) -> str:
    """Gmail's base64url, with the padding it leaves off put back."""
    try:
        raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    except Exception:
        return ""
    return raw.decode("utf-8", "replace")
