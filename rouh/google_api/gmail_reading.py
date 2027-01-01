"""Reading the mailbox: the newest messages, one message whole, its files and its calendar
invitation, what the inbox holds, and the threads messages are in. It is one part of `Gmail`
(`gmail.py`), which holds the account; nothing here changes anything in the mailbox.
"""
from __future__ import annotations

import asyncio
import base64
import html as html_module
import logging
import urllib.parse

from .common import GoogleSaidNo, MAX_MESSAGES, _text_of_html
from .gmail_parts import (_arrived, _attachments, _b64, _calendar_parts, _first_header,
                          _message_bodies, _named_headers, _part_numbered)

log = logging.getLogger("rouh.google")


class GmailReading:
    """The part of `Gmail` that only reads."""

    # --- reading -------------------------------------------------------------

    async def recent(self, limit: int = 10, query: str = "", *,
                     most: int = MAX_MESSAGES) -> list[dict]:
        """The newest messages, each with who it is from, its subject and when.

        Two steps, because Gmail's list only returns ids: the list, then the
        headers of each one. The second step runs the lookups together rather
        than one after another, so ten messages cost one round trip's wait and
        not ten. `most` is the ceiling: a spoken turn's, unless the caller is
        the inbox card, which is a list read off a screen (`rouh/inbox.py`).
        """
        want = max(1, min(int(limit or 10), int(most or MAX_MESSAGES)))
        params = {"maxResults": want}
        if query:
            params["q"] = query
        listing = await self._clients.call(self._who, "GET", self._url("/messages"),
                                           params=params)
        ids = [m.get("id") for m in (listing.get("messages") or []) if m.get("id")]
        if not ids:
            return []
        headers = await asyncio.gather(
            *(self.headers(one) for one in ids), return_exceptions=True
        )
        out = []
        for one, found in zip(ids, headers):
            if isinstance(found, Exception):
                log.warning("gmail message %s could not be read: %s", one, found)
                continue
            out.append(found)
        return out

    async def headers(self, message_id: str) -> dict:
        """One message as a line of a list: who from, the subject, when, the first words."""
        body = await self._clients.call(
            self._who, "GET", self._url(f"/messages/{urllib.parse.quote(message_id)}"),
            params={"format": "metadata",
                    "metadataHeaders": ["From", "To", "Cc", "Subject", "Date"]},
        )
        named = {}
        for header in (body.get("payload") or {}).get("headers") or []:
            named[(header.get("name") or "").lower()] = header.get("value") or ""
        return {
            "id": message_id,
            "thread_id": body.get("threadId") or "",
            "from": named.get("from", ""),
            "to": named.get("to", ""),
            "cc": named.get("cc", ""),
            "subject": named.get("subject", "(no subject)"),
            "date": named.get("date", ""),
            "at": _arrived(body, named),
            "snippet": html_module.unescape(body.get("snippet") or ""),
            "unread": "UNREAD" in (body.get("labelIds") or []),
        }

    async def message(self, message_id: str) -> dict:
        """One whole message: its headers, its labels and its body as text.

        Plain text wins over HTML wherever Gmail sends both, because what comes
        back is read out loud or handed to the model, and neither wants markup.
        """
        body = await self._clients.call(
            self._who, "GET", self._url(f"/messages/{urllib.parse.quote(message_id)}"),
            params={"format": "full"})
        named = _named_headers(body.get("payload") or {})
        plain, html = _message_bodies(body.get("payload") or {})
        return {
            "id": body.get("id") or message_id,
            "thread_id": body.get("threadId") or "",
            "from": named.get("from", ""),
            "to": named.get("to", ""),
            "cc": named.get("cc", ""),
            "reply_to": named.get("reply-to", ""),
            "subject": named.get("subject", "(no subject)"),
            "date": named.get("date", ""),
            "at": _arrived(body, named),
            "labels": list(body.get("labelIds") or []),
            "unread": "UNREAD" in (body.get("labelIds") or []),
            "body": plain or (_text_of_html(html) if html else "") or (body.get("snippet") or ""),
            # The markup as sent, only where there is no plain text beside it:
            # the inbox card reads what was quoted out of it, which the text
            # above has already flattened away (`inbox.html_text`).
            "html": "" if plain else html,
            "attachments": _attachments(body.get("payload") or {}),
            # The calendar invitations it carries, as iCalendar text where Gmail sent it inline,
            # read by Invitations read on your clock (`rouh/mail_invites.py`).
            "calendar": _calendar_parts(body.get("payload") or {}),
            # Gmail's own check of the sender, the one it wrote on top as the
            # message arrived. The first, never the last: anybody can put a
            # header of that name further down in what they send
            # (`mail_alerts.gmail_confirmed`).
            "authentication": _first_header(body.get("payload") or {},
                                            "authentication-results"),
            # What bulk mail and machines write about themselves: a message
            # carrying any of these is junk, and never a case
            # (`mail_alerts.junk_because`).
            "list_unsubscribe": named.get("list-unsubscribe", ""),
            "list_id": named.get("list-id", ""),
            "precedence": named.get("precedence", ""),
            "auto_submitted": named.get("auto-submitted", ""),
            # A bounce names the address that failed here (Did not arrive, `rouh/not_arrived.py`),
            # and a list says whether one press unsubscribes (Unsubscribe in the inbox card,
            # `rouh/inbox_unsubscribe.py`, RFC 8058).
            "failed_recipients": named.get("x-failed-recipients", ""),
            "list_unsubscribe_post": named.get("list-unsubscribe-post", ""),
        }

    async def calendar_text(self, message_id: str, one: dict) -> str:
        """The iCalendar text of one of `message()`'s calendar parts: inline as it came, or
        fetched by its attachment id or, for a named file, its part (`rouh/mail_invites.py`)."""
        if one.get("data"):
            return str(one["data"])
        if one.get("attachment_id"):
            got = await self._clients.call(
                self._who, "GET", self._url(f"/messages/{urllib.parse.quote(message_id)}/attachments/"
                                            + urllib.parse.quote(str(one["attachment_id"]))))
            return _b64(got.get("data") or "")
        if one.get("name"):
            file = await self.attachment(message_id, str(one.get("part") or ""))
            return bytes(file.get("data") or b"").decode("utf-8", "replace")
        return ""

    async def attachment(self, message_id: str, part: str) -> dict:
        """One file hanging off a message, as bytes, found by its part.

        By the part's number and not by the attachment id Gmail hands out,
        because Gmail hands out a different attachment id for the same file
        each time the message is read: an id kept from one read is not
        promised to work on the next. So the message is read again here and
        the part looked up in it, which is also what makes sure the file
        really belongs to this message.
        """
        body = await self._clients.call(
            self._who, "GET", self._url(f"/messages/{urllib.parse.quote(message_id)}"),
            params={"format": "full"})
        found = _part_numbered(body.get("payload") or {}, str(part))
        if found is None:
            raise GoogleSaidNo(f"That message has no attachment {part}.")
        return await self._part_file(message_id, found)

    async def _part_file(self, message_id: str, found: dict) -> dict:
        """One part of a message that is a file, as its name, its type and its bytes."""
        held = found.get("body") or {}
        data = held.get("data") or ""
        if not data and held.get("attachmentId"):
            got = await self._clients.call(
                self._who, "GET",
                self._url(f"/messages/{urllib.parse.quote(message_id)}/attachments/"
                          f"{urllib.parse.quote(held['attachmentId'])}"))
            data = got.get("data") or ""
        try:
            raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
        except Exception:
            raise GoogleSaidNo(f"{found.get('filename') or 'That file'} could not be read "
                               "from the message.") from None
        return {"name": found.get("filename") or "attachment",
                "type": found.get("mimeType") or "application/octet-stream",
                "data": raw}

    async def inbox_counts(self) -> dict:
        """How many messages the inbox holds, and how many of them are unread.

        Gmail's own count off the INBOX label, which is exact, rather than the
        estimate a search gives: "143 in the inbox" has to be a number the
        person can check against Gmail and find the same.
        """
        body = await self._clients.call(self._who, "GET", self._url("/labels/INBOX"))
        return {"total": int(body.get("messagesTotal") or 0),
                "unread": int(body.get("messagesUnread") or 0)}

    async def send_as(self) -> list[str]:
        """Every address this mailbox sends as: its own, and any alias set up in Gmail."""
        body = await self._clients.call(self._who, "GET", self._url("/settings/sendAs"))
        return [str(one.get("sendAsEmail") or "").strip().lower()
                for one in (body.get("sendAs") or []) if one.get("sendAsEmail")]

    async def thread_sent(self, thread_id: str) -> list[str]:
        """The ids of the messages in a thread that this mailbox sent, oldest first.

        What a reply that must go once is checked against: a sent message that
        is in the thread now and was not when the reply was claimed is that
        reply, gone already (`rouh/mail_cases.py`).
        """
        if not thread_id:
            return []
        whole = await self._clients.call(
            self._who, "GET", self._url(f"/threads/{urllib.parse.quote(thread_id)}"),
            params={"format": "minimal"})
        return [str(m.get("id") or "") for m in whole.get("messages") or []
                if m.get("id") and "SENT" in (m.get("labelIds") or [])]

    async def thread_minimal(self, thread_id: str) -> list[dict]:
        """A thread's messages as ids and labels, oldest first, with nothing of them read."""
        whole = await self._clients.call(
            self._who, "GET", self._url(f"/threads/{urllib.parse.quote(thread_id)}"),
            params={"format": "minimal"})
        return [m for m in whole.get("messages") or [] if m.get("id")]

    async def thread_of(self, message_id: str) -> str:
        """Which thread a message is in, with nothing of the message read."""
        body = await self._clients.call(
            self._who, "GET", self._url(f"/messages/{urllib.parse.quote(message_id)}"),
            params={"format": "minimal"})
        return str(body.get("threadId") or "")
