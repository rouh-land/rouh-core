"""The look at the inbox: what is new since last time, written down as waiting for Rouh.

`Looking` is one part of `mail_alerts.MailAlerts`: a note from Google starts a look (`pushed`,
`look_soon`), one at a time for each person, and `look` reads what Gmail added since the history id
Rouh last read to, passes over what is not new mail, takes the owner's own email out of Spam, and
hands the rest on (`mail_alerts_handling.py`).
"""
from __future__ import annotations

import asyncio
import logging

from . import my_card
from .mail_alerts_senders import (LABEL, SPAM, address_of, gmail_confirmed, not_for_rouh,
                                  sender_said)
from .mail_alerts_store import PASSED, WAITING
from .mail_alerts_words import HISTORY_GONE, excerpt
from .tenancy import Identity

#: The new-mail path's own log, whichever of its files a line is written from.
log = logging.getLogger("rouh.mail_alerts")

#: At most this many new messages are read in one look. A mailbox that has
#: just had a thousand messages imported into it is not a thousand notes.
MOST_AT_ONCE = 20


class Looking:
    """A note from Google, and the look at the inbox it starts."""

    # --- a note from Google ------------------------------------------------------------

    async def pushed(self, org_id: str, address: str) -> int:
        """Pub/Sub posted a note about this mailbox. Look at it soon; returns how many will."""
        await self._db(self.store.org_pushed, org_id)
        people = await self._db(self.store.enabled_for_address, org_id, address)
        for user_id, org in people:
            await self._db(self.store.pushed, user_id, org)
            self.look_soon(Identity(user_id=user_id, org_id=org))
        return len(people)

    def looking(self, who: Identity) -> bool:
        task = self._running.get(who.user_id)
        return task is not None and not task.done()

    def look_soon(self, who: Identity) -> None:
        """Look at the inbox in the background. A look already running looks again after."""
        self._again.add(who.user_id)
        if self.looking(who):
            return
        task = asyncio.get_running_loop().create_task(self._looks(who))
        self._running[who.user_id] = task
        task.add_done_callback(lambda _t, uid=who.user_id: self._running.pop(uid, None))

    async def _looks(self, who: Identity) -> None:
        while who.user_id in self._again:
            self._again.discard(who.user_id)
            try:
                await self.look(who)
            except asyncio.CancelledError:
                raise
            except Exception:  # a look must never kill the app
                log.exception("looking at the inbox of user %s stumbled", who.user_id)

    async def finished(self, who: Identity) -> None:
        """Wait for the look and the handling going on for this person, if any."""
        for running in (self._running, self._handling):
            task = running.get(who.user_id)
            if task is not None:
                await task

    # --- the look -----------------------------------------------------------------------

    async def look(self, who: Identity) -> int:
        """Read what was added to the inbox since last time. Returns how many wait for Rouh."""
        from .google_api import GoogleSaidNo, HistoryGone
        from .google_oauth import NeedsMoreAccess, NeedsReconnect, NotConnected

        async with self._lock(who.user_id):
            row = await self._db(self.store.alert, who.user_id, who.org_id)
            if not row["enabled"]:
                return 0
            gmail = self._clients.for_user(who).gmail
            try:
                if not row["history_id"]:
                    now = await gmail.profile()
                    await self._db(self.store.read_to, who.user_id, who.org_id,
                                   now["history_id"])
                    return 0
                try:
                    # Mail moved into the inbox later counts as new there too, and
                    # Spam is read beside it (`_owners_from_spam`).
                    inbox, latest = await gmail.added_since(row["history_id"], label=LABEL,
                                                            moved_in=True)
                    spam, _ = await gmail.added_since(row["history_id"], label=SPAM)
                    added = inbox + [one for one in spam if one not in inbox]
                except HistoryGone:
                    now = await gmail.profile()
                    await self._db(self.store.read_to, who.user_id, who.org_id,
                                   now["history_id"], trouble=HISTORY_GONE)
                    log.warning("gmail history for user %s was gone; started again",
                                who.user_id)
                    return 0
                seen = await self._db(self.store.already, who.user_id, who.org_id, added)
                # Passed over before - in Spam - and in the inbox now: read again.
                seen -= await self._db(self.store.passed_over, who.user_id, who.org_id, inbox)
                fresh = [one for one in added if one not in seen]
                trouble = ""
                if len(fresh) > MOST_AT_ONCE:
                    trouble = (f"{len(fresh)} new messages arrived at once, so Rouh read the "
                               f"newest {MOST_AT_ONCE} and left the rest.")
                    fresh = fresh[-MOST_AT_ONCE:]
                waiting = 0
                for message_id in fresh:
                    waiting += await self._read_one(who, gmail, message_id, row)
                await self._db(self.store.read_to, who.user_id, who.org_id, latest,
                               trouble=trouble)
            except (NotConnected, NeedsReconnect, NeedsMoreAccess) as exc:
                await self._db(self.store.troubled, who.user_id, who.org_id, str(exc))
                return 0
            except GoogleSaidNo as exc:
                await self._db(self.store.troubled, who.user_id, who.org_id,
                               f"Gmail could not be read just now. Google said: {exc}")
                log.warning("gmail could not be read for user %s: %s", who.user_id, exc)
                return 0
        if waiting:
            self.handle_soon(who)
        return waiting

    async def _read_one(self, who: Identity, gmail, message_id: str, row: dict) -> int:
        """One new message: passed over, or written down as waiting for Rouh. 1 if it waits."""
        from .google_api import GoogleSaidNo

        try:
            message = await gmail.message(message_id)
        except GoogleSaidNo as exc:
            if exc.status == 404:          # deleted, or moved away, since
                return 0
            raise
        passed_over = not_for_rouh(message, row.get("mailbox") or "")
        if SPAM in (message.get("labels") or ()) and await self._owners_from_spam(
                who, gmail, message, row):
            passed_over = ""
        await self._db(self.store.keep, who.user_id, who.org_id, message_id,
                       sender=sender_said(message.get("from", "")),
                       subject=message.get("subject") or "",
                       stage=PASSED if passed_over else WAITING, why=passed_over,
                       address=address_of(message.get("from", "")),
                       labels=" ".join(message.get("labels") or ()),
                       snippet=excerpt(message.get("body") or ""),
                       thread_id=message.get("thread_id") or "")
        log.info("new mail for user %s: message %s %s", who.user_id, message_id,
                 "passed over" if passed_over else "waits for Rouh")
        # Mail in a thread the heartbeat started or marked as its own wakes it
        # (`heartbeat.Heartbeat.mail_arrived`); it decides there whether the thread is.
        from . import heartbeat

        if heartbeat.LIVE is not None and message.get("thread_id") and not passed_over:
            heartbeat.LIVE.mail_arrived(who, str(message["thread_id"]),
                                        sender_said(message.get("from", "")),
                                        message.get("subject") or "")
        return 0 if passed_over else 1

    async def _owners_from_spam(self, who: Identity, gmail, message: dict, row: dict) -> bool:
        """The owner's own email that Gmail put in Spam: back in the inbox, and theirs.

        Only from one of their own addresses and confirmed by Gmail's own
        sender checks (`gmail_confirmed`), exactly as in the inbox; a message
        that merely claims their address stays in Spam, passed over. Moving it
        out also tells Gmail it was not spam. True when it was taken out.
        """
        mailbox = (row.get("mailbox") or "").strip().lower()
        address = address_of(message.get("from", ""))
        mine = await self._db(my_card.own_addresses, who.user_id, who.org_id)
        if not address or address == mailbox or address not in mine:
            return False
        confirmed, _how = gmail_confirmed(message.get("authentication") or "", address,
                                          mailbox, own=mine)
        if not confirmed:
            return False
        if not await self._write_mail(who, "take out of Spam", str(message.get("id") or ""),
                                      gmail.modify(str(message.get("id") or ""),
                                                   add=[LABEL], remove=[SPAM])):
            return False
        message["labels"] = [one for one in (message.get("labels") or ()) if one != SPAM] + [LABEL]
        return True
