"""The checks of what goes with an email: a file its words promise and it does not carry, and a link to a Drive file
somebody it goes to cannot open.

`GoogleMailAttachedChecks` is a part of `GoogleMailSendTools` (`google_mail_send.py`). `_held_before_sending`
(`google_mail_send_checks.py`) asks them among the others before an email goes, and `_post_mail`
(`google_mail_send_write.py`) says a draft's missing file after it is made. What each looks for is in a module of its
own (`rouh/attach_promised.py`, `link_access.py`).
"""
from __future__ import annotations

import asyncio
import logging

from .. import attach_promised, link_access

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class GoogleMailAttachedChecks:
    """A file promised, and a link they can open."""

    async def _attach_promised(self, args, subject: str, body: str, *, cards: bool = True) -> str:
        """A file promised, not attached (night 34, `rouh/attach_promised.py`): why not, when the
        email's words say a file is attached and none is; "" when it is off or all is well."""
        who = self.google.person()
        if not await asyncio.to_thread(attach_promised.on, who):
            return ""
        try:
            # A draft's own card in this thread carries its files itself: it is sent as it stands.
            if cards and self._draft_card_for(self.memory.answering_chat(), args) is not None:
                return ""
        except Exception:  # noqa: BLE001 - checked on the words alone
            log.debug("no draft card to look at for the file check", exc_info=True)
        stop = attach_promised.check(subject, body, has_files=False)
        if stop:
            from .. import evolution

            said = "; ".join(attach_promised.promised(subject, body))
            await asyncio.to_thread(evolution.used, attach_promised.SWITCH, "held", who=who,
                                    detail=("sending: " + said)[:200])
        return stop

    async def _attach_promised_draft(self, subject: str, body: str) -> str:
        """A file promised, not attached, on a draft (night 35's part, `rouh/attach_promised.py`):
        the line said after a draft whose words promise a file it does not carry; "" otherwise.
        Never raises: the draft is made either way."""
        try:
            who = self.google.person()
            if not await asyncio.to_thread(attach_promised.on, who):
                return ""
            note = attach_promised.draft_note(subject, body, has_files=False)
            if note:
                from .. import evolution

                said = "; ".join(attach_promised.promised(subject, body))
                await asyncio.to_thread(evolution.used, attach_promised.SWITCH, "held", who=who,
                                        detail=("drafting: " + said)[:200])
            return note
        except Exception as exc:  # noqa: BLE001 - the draft stands without the line
            log.info("a file promised: the draft's check did not finish: %s", exc)
            return ""

    async def _link_access(self, to: str, cc: str, bcc: str, body: str, *, own=()) -> str:
        """A link they can open (night 46, `rouh/link_access.py`): why not, when somebody the email
        goes to cannot open a Drive file it links to; "" when it is off, has no links or all is well."""
        files = link_access.ids(body)
        if not files:
            return ""
        who = self.google.person()
        if not await asyncio.to_thread(link_access.on, who):
            return ""
        people = link_access.recipients(to, cc, bcc, own={a.lower() for a in own})
        if not people:
            return ""
        if self.google.not_ready_because():
            return ""  # no Google account here to ask: it goes, as when a file cannot be read
        drive = self.google.services().drive
        read: list = []
        for file_id in files:
            try:
                about = await drive.metadata(file_id)
                read.append((about, await drive.permissions(file_id)))
            except Exception as exc:  # noqa: BLE001 - a file that cannot be read lets it through
                log.info("a link they can open: %s could not be read: %s", file_id, exc)
        stop, shut = link_access.held_back(read, people)
        if stop:
            from .. import evolution

            await asyncio.to_thread(evolution.used, link_access.SWITCH, "held", who=who,
                                    detail=f"{shut} recipient(s) could not open a linked file")
        return stop
