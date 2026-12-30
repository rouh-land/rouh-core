"""The sync of a person's Apple Contacts, and the beat that keeps it going.

`Syncing` is one part of `apple_contacts.ContactDesk`: one sync at a time for a person (`sync`, `sync_soon`,
`finished`), what changed read into Rouh's copy (`_pull`), and the beat that syncs everybody every
`apple_sync_minutes`. A sync only ever reads: nothing here writes to iCloud. `Outcome` is what one did.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass

from . import carddav
from .apple_contacts_store import Held
from .carddav import CardDAV, CardDAVError, NotAccepted, Place, Refused, TokenExpired
from .tenancy import Identity

#: The contacts' own log, whichever of their files a line is written from.
log = logging.getLogger("rouh.contacts")

#: How long the first scheduled sync waits after Rouh starts, in seconds, so a
#: restart is not also a burst of requests to iCloud.
FIRST_BEAT = 45.0


@dataclass
class Outcome:
    """What one sync did."""

    changed: int = 0
    total: int = 0
    error: str = ""
    skipped: bool = False
    #: iCloud refused the password this time; `dead` when that marked it needs_new_password.
    refused: bool = False
    dead: bool = False


class Syncing:
    """The syncs, one at a time for each person, and the beat."""

    # --- syncing ------------------------------------------------------------------------

    def syncing(self, who: Identity) -> bool:
        task = self._running.get(who.user_id)
        return task is not None and not task.done()

    async def finished(self, who: Identity) -> None:
        """Wait for the sync already running for this person, if there is one.

        For a caller with nothing else to do meanwhile: `manage.py apple
        connect`, which reports the first sync's result before it exits.
        """
        task = self._running.get(who.user_id)
        if task is not None:
            await task

    def sync_soon(self, who: Identity) -> None:
        """Start a sync in the background, unless one is already running."""
        if self.syncing(who):
            return
        task = asyncio.get_running_loop().create_task(self.sync(who))
        self._running[who.user_id] = task
        task.add_done_callback(lambda _t, uid=who.user_id: self._running.pop(uid, None))

    async def sync(self, who: Identity) -> Outcome:
        async with self._lock(who.user_id):
            return await self._sync(who)

    async def _sync(self, who: Identity) -> Outcome:
        held = await self._db(self.store.held, who.user_id, who.org_id)
        if held is None or held.needs_new_password:
            return Outcome(skipped=True)
        try:
            async with self._dav(held) as dav:
                place = held.place
                if place is None:
                    dav.part = "discover"
                    place = await dav.discover()
                    await self._db(self.store.place_found, who.user_id, who.org_id, place)
                    held = Held(held.user_id, held.org_id, held.apple_id, held.password,
                                place, "", False)
                try:
                    token, changed = await self._pull(dav, held, place)
                except Refused as exc:
                    if exc.status not in (403, 404):
                        raise
                    # The address book moved. Find it again, once.
                    dav.part = "discover"
                    place = await dav.discover()
                    await self._db(self.store.place_found, who.user_id, who.org_id, place)
                    held = Held(held.user_id, held.org_id, held.apple_id, held.password,
                                place, "", False)
                    token, changed = await self._pull(dav, held, place)
                # Each contact's picture, kept here while the sign-in is open (`contact_photos`).
                # A picture's 401 is never NotAccepted, so it cannot mark the password dead.
                from . import contact_photos

                dav.part, dav.place = "photo fetch", place
                await contact_photos.keep_faces(dav, who)
        except NotAccepted as exc:
            said, dead = await self._refused(who, exc, "sync", may_mark=True)
            return Outcome(error=said, refused=True, dead=dead)
        except CardDAVError as exc:
            await self._db(self.store.attempted, who.user_id, who.org_id, str(exc))
            log.warning("apple contacts sync for user %s did not finish: %s", who.user_id, exc)
            return Outcome(error=str(exc))
        await self._db(self.store.synced, who.user_id, who.org_id, token, changed)
        total = (await self._db(self.store.summary, who.user_id, who.org_id))["contacts"]
        log.info("apple contacts synced for user %s: %d card(s) changed, %d contact(s)",
                 who.user_id, changed, total)
        return Outcome(changed=changed, total=total)

    async def _pull(self, dav: CardDAV, held: Held, place: Place) -> tuple[str, int]:
        """Read what changed into the table. Nothing is written to iCloud here."""
        dav.part = "sync"
        local = await self._db(self.store.etags, held.user_id, held.org_id)
        changes = None
        if held.sync_token:
            with contextlib.suppress(TokenExpired, Refused):
                changes = await dav.changes(place.book, held.sync_token)
        whole = changes is None
        if changes is None:
            try:
                changes = await dav.changes(place.book, "")
            except (TokenExpired, Refused) as exc:
                # A server without sync-collection: every card and its ETag,
                # compared with what Rouh holds.
                if isinstance(exc, Refused) and exc.status in (404,):
                    raise
                listing = await dav.listing(place.book)
                changes = carddav.Changes(changed=list(listing.items()), token="")
        if whole:
            there = {href for href, _etag in changes.changed}
            changes.removed = [href for href in local if href not in there]
        wanted = [href for href, etag in changes.changed if local.get(href) != etag]
        found = await dav.fetch(place.book, wanted) if wanted else []
        kept = await self._db(self.store.keep, held.user_id, held.org_id, found)
        dropped = await self._db(self.store.gone, held.user_id, held.org_id,
                                 [h for h in changes.removed if h in local])
        return changes.token, kept + dropped

    # --- the beat ---------------------------------------------------------------------------

    def start(self) -> None:
        #: The loop the desk runs on, so a change made in Synapse, on a worker thread, is written to
        #: iCloud here with the same lock as every other write (`synapse/contacts.run_job`).
        self.loop = asyncio.get_running_loop()
        if self.task is None or self.task.done():
            self.task = self.loop.create_task(self._beat())

    async def stop(self) -> None:
        for task in [self.task, *self._running.values()]:
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        self.task = None

    async def _beat(self) -> None:
        await asyncio.sleep(FIRST_BEAT)
        while True:
            try:
                for user_id, org_id in await self._db(self.store.connected_people):
                    await self.sync(Identity(user_id=user_id, org_id=org_id))
            except asyncio.CancelledError:
                raise
            except Exception:  # a sync must never kill the app
                log.exception("the contacts beat stumbled; carrying on")
            await asyncio.sleep(self.minutes * 60)
