"""Sending a message or a reply, and composing the message itself, signed, which every send, draft,
reply and forward goes through. It is one part of `Gmail` (`gmail.py`).

The signature put under what is written is `signature.py`.
"""
from __future__ import annotations

import base64
import re
import urllib.parse
import uuid
from email.message import EmailMessage, MIMEPart

from .common import CannotDoThat, GoogleSaidNo, MAIL_LIMIT, UPLOAD_SECONDS
from .gmail_parts import _named_headers
from .signature import with_signature


class GmailSending:
    """The part of `Gmail` that writes a message and sends it."""

    # --- writing -------------------------------------------------------------

    async def send(self, to: str, subject: str, body: str, *, cc: str = "",
                   bcc: str = "", reply_to_message_id: str = "", html: str = "",
                   attachments: list[dict] | None = None, signed: bool = True) -> dict:
        """Send a message, or reply to one in its own thread.

        Given a message id, the reply really is a reply: it goes into that
        thread, carries `In-Reply-To` and `References` pointing at the message
        it answers, and takes that message's subject with `Re:` in front unless
        one was given. Without those headers Gmail shows a reply as a new
        conversation, which is the difference between answering somebody and
        starting a second thread beside theirs.

        `signed=False` is for Rouh's own letters - a password reset, a sign-in
        handed over - which are not the person writing, so carry no signature.

        No message leaves with a link that opens only on this computer (task 140, step 140-14):
        Rouh's own letters lose every loopback, private-network and `.local` link, moved onto this
        Rouh's outside address when it has one; mail the person writes loses only links to this
        Rouh on this computer (127.0.0.1:8420 and the like), which never open for whoever gets it
        (`outside_links.clean`).
        """
        from rouh import outside_links

        body = outside_links.guard(body, strict=not signed)
        html = outside_links.guard(html, strict=not signed, html=True) if html else html
        raw, wrote = await self._compose(to, subject, body, cc, bcc, reply_to_message_id,
                                         html=html, attachments=attachments, signed=signed)
        payload = {"raw": raw}
        if wrote["thread_id"]:
            payload["threadId"] = wrote["thread_id"]
        answer = await self._clients.call(
            self._who, "POST", self._url("/messages/send"), json_body=payload,
            seconds=_carrying(attachments))
        wrote["id"] = answer.get("id") or ""
        wrote["thread_id"] = answer.get("threadId") or wrote["thread_id"]
        return wrote

    async def _compose(self, to: str, subject: str, body: str, cc: str, bcc: str,
                       reply_to_message_id: str, *, html: str = "",
                       attachments: list[dict] | None = None,
                       inline: list[dict] | None = None, forwarding: bool = False,
                       signed: bool = True) -> tuple[str, dict]:
        """The RFC 2822 message itself, base64url encoded the way Gmail takes it.

        Built with Python's own `email` package rather than by joining strings.
        A subject with a comma in it, an address with a name in front of it and
        a body with a non-ASCII character are each a way a hand-rolled message
        becomes one Gmail rejects or one that arrives as mojibake.

        It is signed here, with the signature the person set in Settings for
        a new email or for a reply or forward (`rouh/signatures.py`), because
        Gmail only signs what is written in its own compose window: what the
        API is handed goes out exactly as it is (`with_signature`). A reply
        is anything with `reply_to_message_id`, and a forward is `forwarding`.
        """
        thread_id, in_reply_to, references, reply_subject, reply_to = "", "", "", "", ""
        if reply_to_message_id:
            original = await self._clients.call(
                self._who, "GET",
                self._url(f"/messages/{urllib.parse.quote(reply_to_message_id)}"),
                params={"format": "metadata",
                        "metadataHeaders": ["Message-ID", "References", "Subject",
                                            "From", "Reply-To"]})
            named = _named_headers(original.get("payload") or {})
            thread_id = original.get("threadId") or ""
            in_reply_to = named.get("message-id", "")
            references = " ".join(x for x in (named.get("references", ""), in_reply_to) if x)
            reply_subject = named.get("subject", "")
            reply_to = named.get("reply-to") or named.get("from", "")

        recipients = (to or "").strip() or reply_to
        if not recipients:
            raise GoogleSaidNo("There is nobody to send that to.")
        line = (subject or "").strip()
        if not line and reply_subject:
            line = reply_subject if reply_subject.lower().startswith("re:") else "Re: " + reply_subject

        note = EmailMessage()
        note["To"] = recipients
        note["Subject"] = line or "(no subject)"
        if cc:
            note["Cc"] = cc
        if bcc:
            note["Bcc"] = bcc
        if in_reply_to:
            note["In-Reply-To"] = in_reply_to
            note["References"] = references
        signature = ""
        if signed:
            from asgiref.sync import sync_to_async

            from .. import signatures

            signature = await sync_to_async(signatures.for_mail)(
                self._who, answering=bool(reply_to_message_id) or forwarding)
        body, html, signed_as = with_signature(body, html, signature)
        note.set_content(body or "")
        # Both halves, whenever there is markup: plenty of people read mail as
        # text, and a reader handed only HTML is handed tags. The text part is
        # the one set above, which is why it goes first.
        if html:
            note.add_alternative(html, subtype="html")
            # Pictures the markup draws by `cid:`, beside it in one
            # multipart/related, under the Content-ID it names them by: a
            # forward's logo, where it was in the original (`forwarding.py`).
            drawn = note.get_payload()[1] if inline else None
            for one in inline or []:
                if not one.get("data"):
                    continue
                main, _, sub = str(one.get("type") or "application/octet-stream").partition("/")
                drawn.add_related(one["data"], maintype=main or "application",
                                  subtype=sub or "octet-stream",
                                  cid=f"<{one.get('cid') or uuid.uuid4().hex}>",
                                  filename=one.get("name") or None,
                                  disposition="inline")
        whole_messages: dict[bytes, bytes] = {}
        for one in attachments or []:
            data = one.get("data")
            if not data:
                continue
            main, _, sub = str(one.get("type") or "application/octet-stream").partition("/")
            if (main, sub) == ("message", "rfc822"):
                # A message attached whole goes byte for byte, as it came
                # (`forwarding.attached_whole`). Python's `email` would only
                # carry it base64, which a message/rfc822 part may not be, or
                # write it out again; so a mark stands in for it here and the
                # bytes are put in its place below.
                mark = f"rouh-whole-message-{uuid.uuid4().hex}"
                held = MIMEPart()
                held["Content-Type"] = "message/rfc822"
                held["Content-Disposition"] = "attachment"
                held.set_param("filename", str(one.get("name") or "message.eml"),
                               header="Content-Disposition")
                held["Content-Transfer-Encoding"] = "7bit" if data.isascii() else "8bit"
                held.set_payload(mark)
                if not note.is_multipart() or note.get_content_type() != "multipart/mixed":
                    note.make_mixed()
                note.attach(held)
                whole_messages[mark.encode()] = re.sub(rb"\r?\n", b"\n", data).rstrip(b"\n")
                continue
            note.add_attachment(data, maintype=main or "application",
                                subtype=sub or "octet-stream",
                                filename=str(one.get("name") or "attachment"))
        whole = note.as_bytes()
        for mark, data in whole_messages.items():
            whole = whole.replace(mark, data, 1)
        if len(whole) > MAIL_LIMIT:
            raise CannotDoThat(
                f"With its files that email comes to {_megabytes(len(whole))}, and Gmail "
                f"takes {MAIL_LIMIT // (1024 * 1024)} MB at most on one message; a file is "
                "about a third bigger inside an email than on disk. Take a file off, or "
                "send a smaller one.")
        raw = base64.urlsafe_b64encode(whole).decode()
        return raw, {"to": recipients, "cc": cc, "bcc": bcc,
                     "subject": note["Subject"], "thread_id": thread_id,
                     "replied_to": reply_to_message_id, "id": "", "signature": signed_as,
                     "html": html}


def _carrying(attachments) -> float:
    """How long a write may take: a message with files on it is an upload."""
    return UPLOAD_SECONDS if any(one.get("data") for one in attachments or []) else 0.0


def _megabytes(size: int) -> str:
    return f"{size / (1024 * 1024):.1f} MB"
