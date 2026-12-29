"""New mail on and off, Gmail's watch on the inbox, and the clock that keeps both going.

`Watch` is one part of `mail_alerts.MailAlerts`: `turn_on` and `turn_off`, making Gmail's watch again
before it runs out (`renew`), the beat that does so and reads the inbox in case a note was lost
(`_beat`), and the mail log's upkeep, which the case sweep asks for once a minute (`chores`).
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from .mail_alerts_senders import LABEL, SPAM
from .mail_alerts_words import NO_TOPIC_ADMIN, NO_TOPIC_MEMBER, watch_refused
from .tenancy import Identity

#: The new-mail path's own log, whichever of its files a line is written from.
log = logging.getLogger("rouh.mail_alerts")

#: When a watch is made again: once it is this old, or has this little left.
RENEW_AFTER_SECONDS = 23 * 3600
RENEW_BEFORE_END_SECONDS = 2 * 86400

#: The first look after Rouh starts, and how often after that (config).
FIRST_BEAT_SECONDS = 90
BEAT_MINUTES = 60

#: While Gmail's notes have stopped coming - none for this long - the inbox is
#: read this often instead, so mail is never an hour late. From 7 to 10 December
#: 2026 no note came at all and the owner's email waited for the hourly read.
PUSH_QUIET_SECONDS = 3600
QUIET_BEAT_MINUTES = 5


class Watch:
    """The switch, the watch behind it, and the beat."""

    # --- on and off ------------------------------------------------------------------

    async def turn_on(self, who: Identity) -> str:
        """Watch the inbox now, and keep it watched. ValueError says why not."""
        why = await self._db(self.not_ready_because, who)
        if why:
            raise ValueError(why)
        async with self._lock(who.user_id):
            watch = await self._watch(who)
            await self._db(self.store.set_enabled, who.user_id, who.org_id, True)
        log.info("mail alerts on for user %s: watching %s until %s", who.user_id,
                 watch["mailbox"], time.strftime("%Y-%m-%d %H:%M", time.localtime(
                     watch["expires_at"] or time.time())))
        return (f"On. Gmail now tells Rouh about new mail in {watch['mailbox']}'s inbox the "
                "moment it arrives, Rouh handles every message itself and tells you about "
                "any that needs you or does not go through cleanly, and the watch is "
                "renewed every day.")

    async def turn_off(self, who: Identity) -> str:
        from .google_api import GoogleSaidNo
        from .google_oauth import NeedsMoreAccess, NeedsReconnect, NotConnected

        async with self._lock(who.user_id):
            await self._db(self.store.set_enabled, who.user_id, who.org_id, False)
            told = True
            try:
                await self._clients.for_user(who).gmail.stop()
            except (NotConnected, NeedsReconnect, NeedsMoreAccess, GoogleSaidNo) as exc:
                told = False
                log.info("gmail could not be told to stop watching for user %s: %s",
                         who.user_id, exc)
            await self._db(self.store.unwatched, who.user_id, who.org_id)
        log.info("mail alerts off for user %s", who.user_id)
        if told:
            return "Off, and Gmail has been told to stop sending notes."
        return ("Off. Gmail could not be told to stop, so its watch runs out by itself "
                "within a week, and Rouh ignores anything it sends meanwhile.")

    async def _request_watch(self, who: Identity, topic: str) -> dict:
        """Ask Gmail for a watch, translating its refusals into what to do."""
        from .google_api import GoogleSaidNo
        from .google_oauth import NeedsMoreAccess, NeedsReconnect, NotConnected

        try:
            return await self._clients.for_user(who).gmail.watch(topic, labels=(LABEL, SPAM))
        except (NotConnected, NeedsReconnect, NeedsMoreAccess) as exc:
            raise ValueError(str(exc)) from None
        except GoogleSaidNo as exc:
            raise ValueError(watch_refused(str(exc), topic)) from None

    async def _watch(self, who: Identity) -> dict:
        """Make the watch, or make it again. Raises ValueError with what to do."""
        topic = await self._db(self.store.topic, who.org_id)
        if not topic:
            raise ValueError(NO_TOPIC_ADMIN if who.is_admin else NO_TOPIC_MEMBER)
        made = await self._request_watch(who, topic)
        held = await self._db(self._google.connection, who.user_id, who.org_id)
        mailbox = held.google_email if held else ""
        await self._db(self.store.watched, who.user_id, who.org_id, mailbox=mailbox,
                       topic=topic, history_id=made["history_id"],
                       expires_at=made["expires_at"])
        return {"mailbox": mailbox, **made}

    async def renew(self, who: Identity) -> bool:
        """Make the watch again. False, with the reason kept, when Gmail said no."""
        async with self._lock(who.user_id):
            try:
                await self._watch(who)
            except ValueError as exc:
                await self._db(self.store.troubled, who.user_id, who.org_id, str(exc))
                log.warning("the gmail watch for user %s was not renewed: %s",
                            who.user_id, exc)
                return False
        log.info("the gmail watch for user %s was renewed", who.user_id)
        return True

    def renew_organisation(self, org_id: str) -> None:
        """The topic changed: make every watch in the organisation again, on the new one."""
        async def all_of_them():
            for user_id, org in await self._db(self.store.enabled_people, org_id):
                await self.renew(Identity(user_id=user_id, org_id=org))
        self._keep(asyncio.get_running_loop().create_task(all_of_them()))

    # --- the beat ----------------------------------------------------------------------------

    def start(self) -> None:
        if self.task is None or self.task.done():
            self.task = asyncio.get_running_loop().create_task(self._beat())
        self.cases.start()

    async def stop(self) -> None:
        await self.cases.stop()
        for task in [self.task, *self._running.values(), *self._handling.values(),
                     *self._side]:
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        self.task = None

    @staticmethod
    def due(row: dict, now: float | None = None) -> bool:
        """Whether a watch should be made again now."""
        now = time.time() if now is None else now
        return (now - float(row.get("watch_renewed_at") or 0) >= RENEW_AFTER_SECONDS
                or float(row.get("watch_expires_at") or 0) - now < RENEW_BEFORE_END_SECONDS)

    @staticmethod
    def quiet(row: dict, now: float | None = None) -> bool:
        """Whether Gmail's notes have stopped coming for this inbox."""
        now = time.time() if now is None else now
        return now - float(row.get("last_push_at") or 0) >= PUSH_QUIET_SECONDS

    async def _beat(self) -> None:
        await asyncio.sleep(FIRST_BEAT_SECONDS)
        while True:
            wait = self.minutes
            try:
                # The watch, and the inbox read as a backstop for a push that
                # never came. Everything else is the case sweep's (`chores`).
                for user_id, org_id in await self._db(self.store.enabled_people):
                    who = Identity(user_id=user_id, org_id=org_id)
                    row = await self._db(self.store.alert, user_id, org_id)
                    if self.due(row):
                        await self.renew(who)
                    if self.quiet(row):
                        wait = min(wait, QUIET_BEAT_MINUTES)
                    await self.look(who)
                    self.handle_soon(who)
            except asyncio.CancelledError:
                raise
            except Exception:  # the beat must never kill the app
                log.exception("the mail alerts beat stumbled; carrying on")
            await asyncio.sleep(wait * 60)

    async def chores(self) -> None:
        """The mail log's upkeep, on the case sweep's clock (`mail_cases.CaseDesk.sweep`).

        The first time for each person after starting, it takes back
        everything the last process left half handled and carries over what
        the older path left open (`AlertStore.recover`); later, only what has
        plainly been abandoned. And the owner's own mail whose job ended without
        its report reaching it is handed back (`_reports_missed`).
        """
        for user_id, org_id in await self._db(self.store.enabled_people):
            await self._chores_for(Identity(user_id=user_id, org_id=org_id))

    async def _chores_for(self, who: Identity) -> None:
        """Recover one person's abandoned mail and hand ready work back to Rouh."""
        if self._busy(who):
            return
        first = who.user_id not in self._recovered
        older = time.time() if first else time.time() - (self.turn_minutes + 30) * 60
        moved = await self._db(self.store.recover, who.user_id, who.org_id, older,
                               carry_over=first)
        moved += await self._db(self._reports_missed, who)
        self._recovered.add(who.user_id)
        if moved:
            self.handle_soon(who)

    def _busy(self, who: Identity) -> bool:
        task = self._handling.get(who.user_id)
        return task is not None and not task.done()
