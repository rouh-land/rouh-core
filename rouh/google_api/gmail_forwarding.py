"""Forwarding a message, or a whole conversation, exactly as it came (`rouh/forwarding.py`). It is
one part of `Gmail` (`gmail.py`); the message that goes out is composed in `gmail_sending.py`.
"""
from __future__ import annotations

import base64
import html as html_module
import re
import urllib.parse

from .common import CannotDoThat, GoogleSaidNo, LEFT_OUT_OF_A_THREAD, MAIL_LIMIT
from .gmail_parts import _arrived
from .gmail_sending import _carrying, _megabytes


class GmailForwarding:
    """The part of `Gmail` that forwards."""

    async def forward(self, message_id: str, to: str, *, note: str = "",
                      note_html: str = "", subject: str = "", cc: str = "", bcc: str = "",
                      keep: list[str] | None = None, most: int = 0) -> dict:
        """Forward a message as Gmail's own Forward does: the original, unchanged.

        Its HTML, its pictures and its files go out exactly as they came, under
        Gmail's "Forwarded message" header, with `note` - the words the person
        asked to add - above it (`rouh/forwarding.py`). Nothing of the original
        passes through anything that could rewrite it: it is read from the
        message as it was sent (`format=raw`), each part in its own charset.
        With no note, the forward starts with the forwarded message, and is
        not signed: there is nothing of the person's above it to sign.

        `keep` names, by part number, which of its files go with it; None is
        every one of them, as Gmail forwards. `most` refuses files that
        together come to more than that. The answer is the same as `send`'s,
        with `forwarded` the message it passed on and `files` the names of the
        files that went.
        """
        from .. import forwarding

        whole, original = await self._forwardable(message_id)
        wanted = original.files if keep is None else \
            [one for one in original.files if one["part"] in {str(k) for k in keep}]
        files = [_file_of(one) for one in wanted]
        inline = [dict(_file_of(one), cid=one["cid"]) for one in original.inline]
        if not original.exact:
            files.append(forwarding.attached_whole(original))
        if most and sum(len(one["data"]) for one in files + inline) > most:
            raise CannotDoThat(
                "The files on that message come to more than Gmail takes on one message "
                "(25 MB). Forward it without some of them.")
        from rouh import outside_links
        # The note is Rouh's or the person's words: no link to this Rouh on this computer (step 140-14).
        note = outside_links.guard(note, strict=False)
        note_html = outside_links.guard(note_html, strict=False, html=True) if note_html else note_html
        text, html = forwarding.build(original, note, note_html or _note_markup(note))
        line = (subject or "").strip()
        if not line:
            said = original.headers.get("subject", "").strip()
            line = said if re.match(r"(?i)\s*(fwd?|fw)\s*:", said) else f"Fwd: {said}".strip()
        raw, wrote = await self._compose(to, line, text, cc, bcc, "", html=html,
                                         attachments=files, inline=inline, forwarding=True,
                                         signed=bool(note.strip()))
        answer = await self._clients.call(
            self._who, "POST", self._url("/messages/send"), json_body={"raw": raw},
            seconds=_carrying(files + inline), forward=True)
        wrote["id"] = answer.get("id") or ""
        wrote["thread_id"] = answer.get("threadId") or ""
        wrote["forwarded"] = message_id
        wrote["forwarded_thread"] = whole.get("threadId") or ""
        wrote["files"] = [one["name"] for one in files]
        return wrote

    async def forward_thread(self, message_id: str, to: str, *, note: str = "",
                             note_html: str = "", subject: str = "", cc: str = "",
                             bcc: str = "", with_files: bool = True, most: int = 0) -> dict:
        """Forward a whole conversation as one email, as Gmail's own Forward all does.

        Petar, 4 October 2026: "I have an email thread from [a supplier] about
        questions for regulations, data etc. forward that entire thread to
        [a contact]". `forward` passes on one message; this passes on every message
        in the conversation `message_id` is in - any one of them will do, or
        the conversation's own id - oldest first, each under its own
        "Forwarded message" header and each exactly as it came
        (`forwarding.build_thread`). Drafts, and anything in the bin or in
        spam, are not part of the conversation anybody sent, and stay out.

        Each message is read as it was sent (`format=raw`) and every part of
        it in its own charset: the first forward of that thread read Gmail's
        `format=full`, which had already turned the supplier's koi8-r Outlook mail
        into UTF-8, and read it as koi8-r again, so the contact got "п≈п╢я─п╟п╡п╣п╧"
        for "Здравей". A message whose words cannot be read for certain goes
        as an attached message instead, untouched (`forwarding.attached_whole`).

        Every message's files go with it, as Gmail's Forward all carries them,
        unless `with_files` is false; a file attached again further down the
        conversation, the same name and the same bytes, goes once. Pictures
        drawn inside a message always go, renamed apart from every other
        message's so each is drawn where it was, and the same picture drawn
        again further down (an Outlook signature's logos, in every reply)
        goes once and is drawn from that one. `most` refuses a conversation
        whose files together come to more than that, naming the biggest,
        rather than quietly leaving some behind.

        The answer is `send`'s, with `forwarded_thread`, `messages` (how many
        went) and `files` (the names of the files that went).
        """
        import hashlib

        from .. import forwarding

        wanted = (message_id or "").strip()
        if not wanted:
            raise GoogleSaidNo("Say which conversation, by any one of its emails.")
        try:
            thread_id = await self.thread_of(wanted)
        except GoogleSaidNo as exc:
            if exc.status != 404:
                raise
            thread_id = wanted
        whole = await self._clients.call(
            self._who, "GET", self._url(f"/threads/{urllib.parse.quote(thread_id or wanted)}"),
            params={"format": "minimal"})
        held = [one for one in whole.get("messages") or []
                if one.get("id") and not set(one.get("labelIds") or []) & LEFT_OUT_OF_A_THREAD]
        if not held:
            raise GoogleSaidNo("That conversation has no email in it to forward.")
        read = [await self._forwardable(one["id"]) for one in held]
        read.sort(key=lambda pair: int(pair[0].get("internalDate") or 0))
        files, inline, originals = [], [], []
        sent_once: set = set()
        pictures: dict = {}
        for number, (_, original) in enumerate(read, start=1):
            for part in original.files if with_files else []:
                mark = (part["name"], hashlib.sha256(part["data"]).hexdigest())
                if mark not in sent_once:
                    sent_once.add(mark)
                    files.append(_file_of(part))
            if not original.exact:
                files.append(forwarding.attached_whole(original))
            markup = original.html
            for part in original.inline:
                mark = hashlib.sha256(part["data"]).hexdigest()
                cid = pictures.get(mark)
                if cid is None:
                    cid = pictures[mark] = f"m{number}.{part['cid']}"
                    inline.append(dict(_file_of(part), cid=cid))
                markup = re.sub(r"(?i)cid:" + re.escape(part["cid"]) + r"(?=[\"'\s)>])",
                                "cid:" + cid, markup)
            originals.append(forwarding.Original(
                headers=original.headers, at=original.at, text=original.text, html=markup,
                raw=original.raw, exact=original.exact))
        carried = files + inline
        size = sum(len(one["data"]) for one in carried)
        if most and size > most:
            biggest = sorted(carried, key=lambda one: -len(one["data"]))[:3]
            raise CannotDoThat(
                f"The files in that conversation come to {_megabytes(size)}, and Gmail takes "
                f"{MAIL_LIMIT // (1024 * 1024)} MB at most on one message. The biggest are "
                + ", ".join(f"{one['name'] or 'a picture'} ({_megabytes(len(one['data']))})"
                            for one in biggest)
                + ". Forward it without its files, or the emails one at a time.")
        from rouh import outside_links
        # The note is Rouh's or the person's words: no link to this Rouh on this computer (step 140-14).
        note = outside_links.guard(note, strict=False)
        note_html = outside_links.guard(note_html, strict=False, html=True) if note_html else note_html
        text, html = forwarding.build_thread(originals, note, note_html or _note_markup(note))
        line = (subject or "").strip()
        if not line:
            said = originals[0].headers.get("subject", "").strip()
            said = re.sub(r"(?i)^\s*((re|aw|fwd?|fw)\s*:\s*)+", "", said)
            line = f"Fwd: {said}".strip()
        raw, wrote = await self._compose(to, line, text, cc, bcc, "", html=html,
                                         attachments=files, inline=inline, forwarding=True,
                                         signed=bool(note.strip()))
        answer = await self._clients.call(
            self._who, "POST", self._url("/messages/send"), json_body={"raw": raw},
            seconds=_carrying(files + inline), forward=True)
        wrote["id"] = answer.get("id") or ""
        wrote["thread_id"] = answer.get("threadId") or ""
        wrote["forwarded"] = wanted
        wrote["forwarded_thread"] = whole.get("id") or thread_id
        wrote["messages"] = len(originals)
        wrote["files"] = [one["name"] for one in files]
        return wrote

    async def drawn_inside(self, message_id: str, original) -> str:
        """A forward's original HTML with its `cid:` pictures as data, to be looked at.

        Only for showing it on the inbox card, where a `cid:` address points
        nowhere; what is sent carries the pictures as parts (`forward`).
        """
        markup = original.html
        for one in original.inline:
            url = f"data:{one['type']};base64," + base64.b64encode(one["data"]).decode()
            markup = re.sub(r"(?i)cid:" + re.escape(one["cid"]) + r"(?=[\"'\s)>])",
                            url, markup)
        return markup

    async def forwardable(self, message_id: str):
        """A message as a forward would carry it (`forwarding.Original`)."""
        return (await self._forwardable(message_id))[1]

    async def _forwardable(self, message_id: str):
        """A message as it was sent, every byte (`format=raw`), and what a forward makes of it."""
        from .. import forwarding

        whole = await self._clients.call(
            self._who, "GET", self._url(f"/messages/{urllib.parse.quote(message_id)}"),
            params={"format": "raw"})
        data = whole.get("raw") or ""
        try:
            raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
        except Exception:
            raise GoogleSaidNo("That email could not be read to forward it.") from None
        original = forwarding.read(raw)
        original.at = _arrived(whole, original.headers)
        return whole, original


def _file_of(part: dict) -> dict:
    """A part a forward carries, as `_compose` takes a file: name, type and bytes."""
    return {"name": part.get("name") or "attachment",
            "type": part.get("type") or "application/octet-stream", "data": part["data"]}


def _note_markup(text: str) -> str:
    """The words added above a forward, as markup: paragraphs and lines kept."""
    paragraphs = [p for p in re.split(r"\n[ \t]*\n+", (text or "").strip()) if p.strip()]
    return "".join(f"<p>{html_module.escape(p).replace(chr(10), '<br>')}</p>"
                   for p in paragraphs)
