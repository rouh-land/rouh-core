"""Apple Contacts: a person's iCloud address book, kept in Rouh's own database
and written back to iCloud when the person asks.

Petar, 24 September 2026: "a live, two-way Apple Contacts integration into
Rouh, over iCloud's CardDAV, so the assistant can look people up and add or
update them." APPLE.md is the long version; this is what each piece does.

**The connection.** Each person enters their Apple ID and an app-specific
password in Settings. It is theirs, not their organisation's: keyed by user and
organisation and queried with both, like a Google connection. The password is
sealed with `encryption.SecretBox`, exactly as a Google refresh token is, and
it is never logged, never put in a card and never sent back to a page. It is
checked before it is kept - a real CardDAV discovery against iCloud - so a
password that does not work is never saved, and one that stops working later
(revoked, or every app-specific password revoked by an Apple ID password
change) marks the connection `needs_new_password` and Settings says so.

**One refusal is not a verdict** (Petar, 19 November 2026, after one 401 marked
a password dead that was still valid). A 401 is asked again with backoff
(`carddav.AUTH_WAITS`); one that still comes back is kept as an incident, with
its evidence (`connection_incidents`), and the connection is only suspected:
the contacts are read from Rouh's copy and said as "iCloud refused us at
14:05, retrying". Only a sync refused again at least 15 minutes after the
first refusal - two sync cycles apart - marks it `needs_new_password`, and the
words then say what happened, when and during what, never a guess. A save or a
delete refused is kept and said, and never marks it by itself; a contact's
picture never counts at all. `test` asks iCloud once, changes nothing, and
clears `needs_new_password` only when asked to and iCloud accepts.

**The sync.** `ContactDesk.sync` finds the address book once, then asks iCloud
what changed since last time with the sync-collection REPORT and the token it
was given, fetches only the cards whose ETag moved, and keeps each one as a row
(`models.AppleContact`): the name, every number and address with its label, the
organisation, the birthday, the note, and the card itself. A token iCloud no
longer honours, or a server without sync-collection, is a whole listing
compared ETag by ETag instead. It runs as soon as a password is saved, from the
Sync now button, when the assistant is asked to refresh first, and on its own
every `apple_sync_minutes` (15). Each run records when it finished and how
many cards it changed.

**A sync only ever reads.** It never writes to iCloud and never deletes
anything anywhere: a card iCloud says has gone is marked `gone_at` in Rouh's
copy and left out of searches, and that is all. Writing is only ever one of the
three calls below, made because the person asked.

**Writing.** `save` PUTs the card back with If-Match on the ETag Rouh last
read, and a new one with If-None-Match. When iCloud says the card changed
somewhere else in the meantime (412), the new version is read, and:

- if the other change touched none of the fields this one sets, this change is
  made on top of it and written again, and nothing of either is lost;
- if both changed the same field, both are kept: the other device's version
  stays as it is, and this one is saved as a second card with the same name
  and a line in its note saying why. The answer says so, with both ids.

`delete` is the only way a card leaves iCloud, and it is a call of its own,
also with If-Match, so a card changed on the phone a moment ago is not deleted
out from under it.

**Seeing it.** Every save is two calls, and the first writes nothing: `look`
makes the change on a copy of the card in memory and hands back the contact as
it would be, for the screen, while the details are read back out loud; `save`
writes it once the person has said yes and hands back the contact as iCloud
kept it, which the screen draws over the look. Both are `contact_card`: every
field, each marked added, changed or removed by this change.

**Searching** is Rouh's own database, never iCloud, so it is one query and
fast enough for the middle of a spoken turn. Words match the name, the
organisation, the email addresses and the note, with accents off and Cyrillic
also written out in Latin ("Ivan" finds "Иван"); a number matches on its last
nine digits, so "+44 7700 900 123" and "07700 900 123" are the same phone.

Every write is a line in `{log_dir}/contacts-writes.log`, the same way every
Google write is in `google-writes.log` (`google_audit.WriteLog`).

**Where it is kept.** This module is the way in: `ContactDesk` holds the state - the locks, the syncs that
are running, the beat - and what every part asks for, with connecting, disconnecting and the test. What it
does is in its bases, every one of them working on the state kept here: `apple_contacts_sync.py`
(`Syncing`, the sync and the beat), `apple_contacts_reading.py` (`Reading`, looking people up and Rouh's
own two fields) and `apple_contacts_writing.py` (`Writing`, the look, the save, the delete and the undo).
Under them are `apple_contacts_store.py` (`AppleStore`, the connection's row), `apple_contacts_cards.py`
(the contact on the screen), `apple_contacts_fields.py` (what a change asks for, and every field as a row)
and `apple_contacts_words.py` (what is said). What other modules use of theirs is reached from here by its
own name.
"""
from __future__ import annotations

import asyncio
import logging
import time

from . import carddav
from . import connection_incidents as incidents
# The parts. What this module does not use itself is here for the modules that name it as
# `apple_contacts`' own.
from .apple_contacts_cards import (DECLINED, SAVED, SHOWN, UNSAVED, Said, contact_card, declined,
                                   profile_card)
from .apple_contacts_fields import key_for, new_key
from .apple_contacts_reading import Reading, _on_their_side  # noqa: F401
from .apple_contacts_store import CONNECTION, AppleStore, Held, check_apple_id, check_password
from .apple_contacts_sync import Outcome, Syncing
from .apple_contacts_words import (NOT_ACCEPTED, REVOKED, SHOWN_SAVED, UNREADABLE,  # noqa: F401
                                   refused_said, suspected_said)
from .apple_contacts_writing import Writing
from .carddav import CardDAV, CardDAVError, NotAccepted, Unreachable
from .tenancy import Identity

log = logging.getLogger("rouh.contacts")

#: The parts of a sync, whose refusals alone can mark the password dead.
SYNC_PARTS = ("sync", "discover")


class ContactDesk(Syncing, Reading, Writing):
    """Whose contacts, the sync, and every sentence the assistant says about them.

    Like `GoogleDesk`: a tool runs inside a spoken turn, so the person is the
    speaker the websocket set (`tenancy.speaker`), or the one account this
    install has; with several and nobody named, nobody.
    """

    def __init__(self, tenancy, store: AppleStore, cfg, audit=None, *,
                 transport=None) -> None:
        self._tenancy = tenancy
        self.store = store
        self.url = getattr(cfg, "carddav_url", "") or carddav.ICLOUD
        self.minutes = float(getattr(cfg, "apple_sync_minutes", 15) or 15)
        self.audit = audit
        #: For a check of one's own: httpx's MockTransport in place of iCloud.
        self._transport = transport
        #: How long each 401 is waited out before iCloud is asked again (`carddav.AUTH_WAITS`).
        self.auth_waits = carddav.AUTH_WAITS
        self.quick_auth_waits = carddav.QUICK_AUTH_WAITS
        #: What Rouh knows about each contact beyond the card: who they are to
        #: the person, and the research (`rouh/people.py`).
        from .people import People

        self.people = People()
        self._locks: dict[str, asyncio.Lock] = {}
        self._running: dict[str, asyncio.Task] = {}
        self.task: asyncio.Task | None = None

    def person(self) -> Identity | None:
        from .tenancy import speaker

        return speaker() or self._tenancy.only_person()

    def _lock(self, user_id: str) -> asyncio.Lock:
        if user_id not in self._locks:
            self._locks[user_id] = asyncio.Lock()
        return self._locks[user_id]

    def _dav(self, held: Held, *, quick: bool = False) -> CardDAV:
        """A sync waits each 401 out for about two minutes in all; a save the person is waiting on
        only seconds (`carddav.AUTH_WAITS`)."""
        waits = self.quick_auth_waits if quick else self.auth_waits
        return CardDAV(self.url, held.apple_id, held.password, transport=self._transport,
                       auth_waits=waits)

    async def _refused(self, who: Identity, exc: NotAccepted, part: str, *,
                       may_mark: bool) -> tuple[str, bool]:
        """A refusal kept with its evidence, and counted. Only a sync (`may_mark`) marks the
        password dead, and only once the refusals have gone on across two sync cycles. The words
        to say, and whether it is dead now."""
        part = exc.part or part
        trouble = await self._db(incidents.failed, CONNECTION, who.user_id, who.org_id, part)
        # Two sync cycles: a sync refused now, and a sync of this same run of refusals refused at
        # least PERSIST before it. A save or a delete refused in between does not count.
        first = None
        if may_mark:
            first = await self._db(incidents.first_since, CONNECTION, who.user_id, who.org_id,
                                   trouble.first_at, SYNC_PARTS)
        dead = first is not None and trouble.last_at - first["at"] >= incidents.PERSIST
        if dead:
            said = refused_said(first["at"], first["part"], trouble.last_at, part,
                                trouble.failures)
            await self._db(self.store.rejected, who.user_id, who.org_id, said)
            outcome = "marked needs_new_password: refused across two sync cycles"
        else:
            said = suspected_said(trouble.last_at, part)
            await self._db(self.store.suspected, who.user_id, who.org_id, said)
            outcome = (f"suspected, not marked: refusal {trouble.failures} since "
                       f"{incidents.said_at(trouble.first_at)}")
        await self._db(incidents.record, CONNECTION, who.user_id, who.org_id, part=part,
                       what=exc.evidence, outcome=outcome,
                       note=f"refused on {exc.attempts} attempt(s) of this request")
        log.warning("icloud refused the app-specific password of user %s during %s: %s",
                    who.user_id, part, outcome)
        return said, dead

    async def _db(self, fn, *args, **kwargs):
        return await asyncio.to_thread(fn, *args, **kwargs)

    # --- connecting ---------------------------------------------------------------

    async def connect(self, who: Identity, apple_id: str, password: str) -> str:
        """Check the pair against iCloud and keep it only if iCloud accepts it.

        Raises ValueError with the sentence to show for anything that was not
        kept. On success the first sync is already running when this returns.
        """
        apple_id = check_apple_id(apple_id)
        password = check_password(password)
        try:
            async with CardDAV(self.url, apple_id, password, transport=self._transport,
                               auth_waits=carddav.NO_AUTH_WAITS) as dav:
                dav.part = "discover"
                place = await dav.discover()
        except NotAccepted as exc:
            log.info("icloud did not accept the app-specific password for user %s",
                     who.user_id)
            raise ValueError(NOT_ACCEPTED) from exc
        except Unreachable as exc:
            raise ValueError(f"{exc} Nothing was saved; try again in a moment.") from exc
        except CardDAVError as exc:
            raise ValueError(f"{exc} Nothing was saved.") from exc
        await self._db(self.store.save, who.user_id, who.org_id, apple_id, password, place)
        await self._db(incidents.ok, CONNECTION, who.user_id, who.org_id)
        log.info("apple contacts connected for user %s in org %s", who.user_id, who.org_id)
        self.sync_soon(who)
        return (f"iCloud accepted {apple_id}. Rouh is fetching the contacts now; "
                "this page shows how many when it has finished.")

    async def disconnect(self, who: Identity) -> bool:
        async with self._lock(who.user_id):
            gone = await self._db(self.store.forget, who.user_id, who.org_id)
        log.info("apple contacts disconnected for user %s in org %s", who.user_id, who.org_id)
        return gone

    async def test(self, who: Identity, *, reconnect: bool = False) -> dict:
        """Ask iCloud once, with the kept password: one PROPFIND on the principal, nothing more.

        Changes nothing, except that with `reconnect`, when iCloud accepts (207), a connection
        marked needs_new_password is cleared and synced again. A refusal is kept as an incident
        (part "test"), and is never counted towards marking the password dead.
        """
        held = await self._db(self.store.held, who.user_id, who.org_id)
        if held is None:
            return {"connection": CONNECTION, "tested": False,
                    "said": "Apple Contacts are not connected, so there is nothing to test."}
        if not held.password:
            return {"connection": CONNECTION, "tested": False, "said": UNREADABLE}
        url = held.place.principal if held.place is not None else ""
        try:
            async with CardDAV(self.url, held.apple_id, held.password, transport=self._transport,
                               auth_waits=carddav.NO_AUTH_WAITS) as dav:
                dav.part = "test"
                seen = await dav.probe(url)
        except CardDAVError as exc:
            return {"connection": CONNECTION, "tested": False, "said": str(exc)}
        accepted = seen.status == 207
        out = {"connection": CONNECTION, "tested": True, "at": time.time(),
               "request": f"PROPFIND {seen.host}{seen.path}", "status": seen.status,
               "headers": seen.headers, "accepted": accepted,
               "needs_new_password_before": held.needs_new_password, "cleared": False}
        if not accepted:
            await self._db(incidents.record, CONNECTION, who.user_id, who.org_id,
                           part="test", what=seen, outcome="test only: nothing changed")
            out["said"] = (f"iCloud answered {seen.status} to one PROPFIND on "
                           f"{seen.host}{seen.path}. Nothing was changed.")
            return out
        if reconnect and held.needs_new_password:
            await self._db(self.store.reconnected, who.user_id, who.org_id)
            log.info("apple contacts: iCloud accepted the kept password of user %s when tested; "
                     "needs_new_password cleared", who.user_id)
            out["cleared"] = True
            self.sync_soon(who)
            out["said"] = ("iCloud accepted the kept password (207), so needs_new_password is "
                           "cleared and a sync has started.")
        else:
            out["said"] = ("iCloud accepted the kept password (207)."
                           + (" The connection is still marked as needing a new password; test "
                              "again with reconnect to clear it." if held.needs_new_password
                              else " Nothing was changed."))
        return out


__all__ = ["DECLINED", "NOT_ACCEPTED", "REVOKED", "SAVED", "SHOWN", "UNSAVED", "AppleStore",
           "ContactDesk", "Held", "Outcome", "Said", "check_apple_id", "check_password",
           "contact_card", "declined", "key_for", "new_key", "profile_card"]
