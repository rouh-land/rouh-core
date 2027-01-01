"""Drafts: reading one and finding the one that is meant, writing one, sending one that is already
there, and taking one out. It is one part of `Gmail` (`gmail.py`); the message itself is composed
in `gmail_sending.py`.
"""
from __future__ import annotations

import asyncio
import urllib.parse

from .common import _text_of_html
from .gmail_parts import (_arrived, _attachments, _message_bodies, _named_headers,
                          _part_numbered)
from .gmail_sending import _carrying


class GmailDrafts:
    """The part of `Gmail` that looks after Drafts."""

    async def draft_files(self, draft_id: str) -> list[dict]:
        """The files already on a draft, as bytes, in the order they hang off it."""
        return (await self.read_draft(draft_id))["files"]

    async def read_draft(self, draft_id: str) -> dict:
        """Who a draft goes to, its subject, and the files already on it.

        Sending a draft writes it over first (`send_draft`), and a message
        written over is only what it is given. So when there is no card on the
        screen to say what a draft carries - Rouh has started again since it
        was drawn, or it was drawn in another conversation - it is read off the
        draft itself, and it goes to everybody it was written to and with the
        files it was written with, rather than quietly without them. On 29
        September 2026 a draft copied to two addresses was sent from General
        by its id with only its first recipient, and to nobody who could
        receive it.

        ``{"to", "cc", "bcc", "subject", "files", "reply_to_message_id"}``,
        each "" or [] when the draft has none. The last is the newest message
        in the draft's thread that is not the draft, which is what a reply is
        written as an answer to, so it goes out in its thread.
        """
        body = await self._clients.call(
            self._who, "GET", self._url(f"/drafts/{urllib.parse.quote(draft_id)}"),
            params={"format": "full"})
        message = body.get("message") or {}
        payload = message.get("payload") or {}
        named = _named_headers(payload)
        out = []
        for one in _attachments(payload):
            found = _part_numbered(payload, one["part"])
            if found is not None:
                out.append(await self._part_file(message.get("id") or "", found))
        answering = ""
        thread = message.get("threadId") or ""
        if thread and named.get("in-reply-to"):
            whole = await self._clients.call(
                self._who, "GET", self._url(f"/threads/{urllib.parse.quote(thread)}"),
                params={"format": "minimal"})
            answering = next((str(m.get("id") or "") for m in reversed(whole.get("messages") or [])
                              if m.get("id") != message.get("id")
                              and "DRAFT" not in (m.get("labelIds") or [])), "")
        return {"to": named.get("to", ""), "cc": named.get("cc", ""),
                "bcc": named.get("bcc", ""), "subject": named.get("subject", ""),
                "files": out, "reply_to_message_id": answering}

    async def send_draft_as_it_is(self, draft_id: str) -> dict:
        """Send a draft exactly as it is in Gmail: its words, everybody on it,
        its files and its thread, the way pressing Send on it in Gmail does.

        For "send it" about a draft that has no card here to say what it now
        reads, and no words given to write over it with: a draft written in
        another conversation, which is the one Petar answered from his phone on
        29 September 2026. Gmail takes it out of Drafts as it sends it.
        """
        draft = await self.read_draft(draft_id)
        answer = await self._clients.call(
            self._who, "POST", self._url("/drafts/send"), json_body={"id": draft_id})
        return {"to": draft["to"], "cc": draft["cc"], "bcc": draft["bcc"],
                "subject": draft["subject"],
                "thread_id": answer.get("threadId") or "",
                "replied_to": draft["reply_to_message_id"],
                "id": answer.get("id") or (answer.get("message") or {}).get("id") or "",
                "draft_id": "", "files": draft["files"]}

    async def draft_named(self, named: str) -> str:
        """The draft `named` means: itself when it is a draft's id, and the
        draft whose message it is when it is a message's.

        A search of the mailbox (`recent`, with in:drafts) hands back a
        draft's message id, which is not its draft id, and Gmail answers a
        message id sent as a draft's with "Requested entity was not found".
        `named` unchanged when no draft answers to it either way, so the
        caller is told the draft is not there.
        """
        page = ""
        for _ in range(5):
            params = {"maxResults": 500}
            if page:
                params["pageToken"] = page
            body = await self._clients.call(self._who, "GET", self._url("/drafts"),
                                            params=params)
            for one in body.get("drafts") or []:
                if named in (one.get("id"), (one.get("message") or {}).get("id")):
                    return str(one.get("id") or named)
            page = body.get("nextPageToken") or ""
            if not page:
                break
        return named

    async def drafts_like(self, query: str = "", most: int = 10) -> list[dict]:
        """The drafts Gmail's search finds, each read whole: its draft id, the message's id, who it goes
        to, its subject and its words. For Not drafted twice (`rouh/draft_twice.py`), GET only."""
        params: dict = {"maxResults": max(1, min(int(most or 10), 50))}
        if query:
            params["q"] = query
        listing = await self._clients.call(self._who, "GET", self._url("/drafts"), params=params)
        ids = [str(d.get("id")) for d in (listing.get("drafts") or []) if d.get("id")][:params["maxResults"]]

        async def one(draft_id: str) -> dict:
            body = await self._clients.call(
                self._who, "GET", self._url(f"/drafts/{urllib.parse.quote(draft_id)}"),
                params={"format": "full"})
            message = body.get("message") or {}
            payload = message.get("payload") or {}
            named = _named_headers(payload)
            plain, html = _message_bodies(payload)
            return {"draft_id": draft_id, "id": message.get("id") or "",
                    "to": named.get("to", ""), "cc": named.get("cc", ""), "bcc": named.get("bcc", ""),
                    "subject": named.get("subject", ""), "at": _arrived(message, named),
                    "body": plain or (_text_of_html(html) if html else "")}

        found = await asyncio.gather(*(one(d) for d in ids), return_exceptions=True)
        return [f for f in found if isinstance(f, dict)]

    async def draft(self, to: str, subject: str, body: str, *, cc: str = "",
                    bcc: str = "", reply_to_message_id: str = "", html: str = "",
                    attachments: list[dict] | None = None) -> dict:
        """Write the same message into Drafts and send nothing."""
        raw, wrote = await self._compose(to, subject, body, cc, bcc, reply_to_message_id,
                                         html=html, attachments=attachments)
        message = {"raw": raw}
        if wrote["thread_id"]:
            message["threadId"] = wrote["thread_id"]
        answer = await self._clients.call(
            self._who, "POST", self._url("/drafts"), json_body={"message": message},
            seconds=_carrying(attachments))
        wrote["draft_id"] = answer.get("id") or ""
        wrote["id"] = (answer.get("message") or {}).get("id") or ""
        return wrote

    async def send_draft(self, draft_id: str, to: str, subject: str, body: str, *,
                         cc: str = "", bcc: str = "", reply_to_message_id: str = "",
                         html: str = "", attachments: list[dict] | None = None) -> dict:
        """Send a draft that already exists, as it now reads, and leave nothing behind.

        This is the whole answer to the thing Petar found on 24 September 2026:
        Rouh drafted a reply, he said send it, and afterwards the draft was
        still sitting in his Gmail drafts next to the sent message, because
        sending had composed a second message rather than sending the one he
        had been shown.

        So the draft is written over with what the card now says and then that
        very draft is sent. Gmail takes the draft out of Drafts as it sends it,
        which is exactly what a person pressing Send in Gmail sees, and there
        is one message afterwards rather than two.

        A draft that is no longer there - sent from the phone, deleted in
        Gmail - is not quietly composed afresh: the caller is told, because a
        second copy of an email that already went is the mistake worth
        refusing.
        """
        raw, wrote = await self._compose(to, subject, body, cc, bcc, reply_to_message_id,
                                         html=html, attachments=attachments)
        message = {"raw": raw}
        if wrote["thread_id"]:
            message["threadId"] = wrote["thread_id"]
        where = f"/drafts/{urllib.parse.quote(draft_id)}"
        await self._clients.call(self._who, "PUT", self._url(where),
                                 json_body={"id": draft_id, "message": message},
                                 seconds=_carrying(attachments))
        answer = await self._clients.call(
            self._who, "POST", self._url("/drafts/send"), json_body={"id": draft_id})
        wrote["draft_id"] = ""
        wrote["id"] = answer.get("id") or (answer.get("message") or {}).get("id") or ""
        wrote["thread_id"] = answer.get("threadId") or wrote["thread_id"]
        return wrote

    async def delete_draft(self, draft_id: str) -> None:
        """Take a draft out of Drafts. Used when a message went another way."""
        await self._clients.call(
            self._who, "DELETE",
            self._url(f"/drafts/{urllib.parse.quote(draft_id)}"))
