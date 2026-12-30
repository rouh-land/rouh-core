"""Each person's Apple Contacts connection, kept: the row, its sealed password, and the way to their cards.

`AppleStore` is the connections and the cards, every method scoped by both ids it is asking about; the
cards themselves are people of Synapse Master (`synapse/contacts.py`). `Held` is one connection, opened.
`check_password` and `check_apple_id` tidy what was typed, or say why it cannot be right, before it is sent
anywhere. One part of `apple_contacts.py`.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from . import connection_incidents as incidents
from .apple_contacts_words import REVOKED, UNREADABLE
from .carddav import Found, Place
from .encryption import CannotOpen, SecretBox

#: What an app-specific password looks like: sixteen lower-case letters, which
#: Apple shows in four groups of four. Anything else is not one, and the most
#: likely thing it is instead is the person's real Apple ID password, which
#: must never be kept - so it is refused before it is sent anywhere.
PASSWORD_SHAPE = re.compile(r"^[a-z]{4}-?[a-z]{4}-?[a-z]{4}-?[a-z]{4}$")

#: How many people one search hands back at most.
MOST = 25

#: The key of this connection among Rouh's connections (`connection_incidents`, `connection_status`).
CONNECTION = "apple_contacts"


def _count(user_id: str, org_id: str) -> int:
    from .synapse import contacts

    return contacts.count(user_id, org_id)


def check_password(text: str) -> str:
    """An app-specific password, tidied to abcd-efgh-ijkl-mnop, or ValueError."""
    squeezed = re.sub(r"\s+", "", text or "").lower()
    if not squeezed:
        raise ValueError("Enter the app-specific password Apple made for Rouh.")
    if not PASSWORD_SHAPE.match(squeezed):
        raise ValueError(
            "That is not an app-specific password. Apple writes them as four groups of "
            "four letters, like abcd-efgh-ijkl-mnop. Your normal Apple ID password does "
            "not work here, and it was not sent to Apple or kept.")
    letters = squeezed.replace("-", "")
    return "-".join(letters[i:i + 4] for i in range(0, 16, 4))


def check_apple_id(text: str) -> str:
    value = (text or "").strip()
    if not value:
        raise ValueError("Enter the Apple ID: the email address you sign in to iCloud with.")
    if " " in value or len(value) > 200 or not (
            re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value)
            or re.fullmatch(r"\+?[\d\s\-()]{7,20}", value)):
        raise ValueError("That does not look like an Apple ID. It is the email address "
                         "(or phone number) you sign in to iCloud with.")
    return value


@dataclass(frozen=True)
class Held:
    """One person's connection, opened. Never leaves this process."""

    user_id: str
    org_id: str
    apple_id: str
    password: str = field(repr=False)
    place: Place | None = None
    sync_token: str = ""
    needs_new_password: bool = False

    def __str__(self) -> str:             # so an f-string cannot print the password
        return f"<Held {self.user_id} {self.apple_id}>"


class AppleStore:
    """The connections and the cards. Every method takes both ids it is asking about."""

    def __init__(self, box: SecretBox) -> None:
        self._box = box

    # --- the connection ---------------------------------------------------------

    def save(self, user_id: str, org_id: str, apple_id: str, password: str,
             place: Place) -> None:
        """Keep a connection that iCloud has just accepted.

        A different Apple ID, or a different address book, is somebody else's
        cards: Rouh's copy of the old ones is dropped (nothing in iCloud is
        touched) and the next sync starts from nothing. The same Apple ID with
        a new password keeps everything, including the sync token.
        """
        from django.db import transaction

        from .models import AppleConnection

        if not user_id or not org_id:
            raise ValueError("an Apple connection belongs to a user in an organisation")
        sealed = self._box.seal(password)
        with transaction.atomic():
            old = (AppleConnection.objects.select_for_update()
                   .filter(user_id=user_id, org_id=org_id).first())
            same = (old is not None and old.apple_id.lower() == apple_id.lower()
                    and old.book_url == place.book)
            if not same:
                # Somebody else's cards: their people stay in Synapse, no longer contacts.
                from .synapse import contacts

                contacts.forget(user_id, org_id)
            AppleConnection.objects.update_or_create(
                user_id=user_id,
                defaults={
                    "org_id": org_id, "apple_id": apple_id, "password_sealed": sealed,
                    "connected_at": time.time(), "principal_url": place.principal,
                    "home_url": place.home, "book_url": place.book,
                    "sync_token": old.sync_token if same else "",
                    "last_sync_at": old.last_sync_at if same else 0,
                    "last_sync_changed": old.last_sync_changed if same else 0,
                    "last_error": "", "needs_new_password": False})

    def held(self, user_id: str, org_id: str) -> Held | None:
        from .models import AppleConnection

        if not user_id or not org_id:
            return None
        row = AppleConnection.objects.filter(user_id=user_id, org_id=org_id).first()
        if row is None:
            return None
        try:
            password = self._box.open_(row.password_sealed)
        except CannotOpen:
            # Sealed under another key: as good as no password at all, and
            # said as that rather than skipped in silence.
            if not row.needs_new_password:
                AppleConnection.objects.filter(user_id=user_id, org_id=org_id).update(
                    needs_new_password=True, last_attempt_at=time.time(),
                    last_error=UNREADABLE)
            return Held(user_id, org_id, row.apple_id, "", None, "", True)
        place = (Place(row.principal_url, row.home_url, row.book_url)
                 if row.book_url else None)
        return Held(user_id, org_id, row.apple_id, password, place, row.sync_token or "",
                    bool(row.needs_new_password))

    def place_found(self, user_id: str, org_id: str, place: Place) -> None:
        from .models import AppleConnection

        AppleConnection.objects.filter(user_id=user_id, org_id=org_id).update(
            principal_url=place.principal, home_url=place.home, book_url=place.book,
            sync_token="")

    def summary(self, user_id: str, org_id: str) -> dict:
        """What Settings is shown: everything except the password."""
        from .models import AppleConnection

        row = (AppleConnection.objects.filter(user_id=user_id, org_id=org_id).first()
               if user_id and org_id else None)
        if row is None:
            return {"connected": False, "apple_id": "", "connected_at": 0,
                    "needs_new_password": False, "last_sync_at": 0, "last_sync_changed": 0,
                    "last_attempt_at": 0, "last_error": "", "unreadable": False,
                    "contacts": 0, "suspected": False, "refused_at": 0, "refused_first_at": 0,
                    "last_incident": None}
        trouble = incidents.trouble(CONNECTION, user_id, org_id)
        latest = incidents.latest(CONNECTION, user_id, org_id)
        return {
            "connected": True,
            "apple_id": row.apple_id,
            "connected_at": row.connected_at,
            "needs_new_password": bool(row.needs_new_password),
            "last_sync_at": row.last_sync_at,
            "last_sync_changed": row.last_sync_changed,
            "last_attempt_at": row.last_attempt_at,
            "last_error": row.last_error or "",
            # Not revoked: sealed under a key this server does not have.
            "unreadable": bool(row.needs_new_password) and row.last_error == UNREADABLE,
            "contacts": _count(user_id, org_id),
            # Refused and not yet believed: reads go on from Rouh's copy.
            "suspected": trouble is not None and not row.needs_new_password,
            "refused_at": trouble.last_at if trouble else 0,
            "refused_first_at": trouble.first_at if trouble else 0,
            # The newest refusal's evidence, without its body: what Settings shows.
            "last_incident": ({k: latest[k] for k in ("at", "part", "method", "host", "path",
                                                      "status", "headers", "outcome")}
                              if latest else None),
        }

    def rejected(self, user_id: str, org_id: str, said: str = "") -> None:
        """iCloud kept refusing the password across sync cycles: it needs a new one."""
        from .models import AppleConnection

        AppleConnection.objects.filter(user_id=user_id, org_id=org_id).update(
            needs_new_password=True, last_attempt_at=time.time(),
            last_error=(said or REVOKED)[:1000])

    def suspected(self, user_id: str, org_id: str, said: str) -> None:
        """iCloud refused the password, once or for less than two sync cycles: said, not believed."""
        from .models import AppleConnection

        AppleConnection.objects.filter(user_id=user_id, org_id=org_id).update(
            last_attempt_at=time.time(), last_error=(said or "")[:1000])

    def reconnected(self, user_id: str, org_id: str) -> None:
        """iCloud accepted the kept password again when tested: it works, and syncs again."""
        from .models import AppleConnection

        AppleConnection.objects.filter(user_id=user_id, org_id=org_id).update(
            needs_new_password=False, last_attempt_at=time.time(), last_error="")
        incidents.ok(CONNECTION, user_id, org_id)

    def attempted(self, user_id: str, org_id: str, error: str) -> None:
        from .models import AppleConnection

        AppleConnection.objects.filter(user_id=user_id, org_id=org_id).update(
            last_attempt_at=time.time(), last_error=(error or "")[:500])

    def synced(self, user_id: str, org_id: str, token: str, changed: int) -> None:
        from .models import AppleConnection

        now = time.time()
        AppleConnection.objects.filter(user_id=user_id, org_id=org_id).update(
            sync_token=token or "", last_sync_at=now, last_sync_changed=int(changed),
            last_attempt_at=now, last_error="", needs_new_password=False)
        incidents.ok(CONNECTION, user_id, org_id)

    def forget(self, user_id: str, org_id: str) -> bool:
        """The connection; the people its cards were stay in Synapse, no longer contacts. Nothing in iCloud."""
        from .models import AppleConnection
        from .synapse import contacts

        if not user_id or not org_id:
            return False
        contacts.forget(user_id, org_id)
        gone, _ = AppleConnection.objects.filter(user_id=user_id, org_id=org_id).delete()
        return gone > 0

    def connected_people(self) -> list[tuple[str, str]]:
        """Everybody whose contacts the beat should sync: for the beat only."""
        from .models import AppleConnection

        # bounded: one row for each account of this Rouh, two ids of it
        return list(AppleConnection.objects.filter(needs_new_password=False)
                    .values_list("user_id", "org_id"))

    # --- the cards: people of Synapse Master since 4 October 2026 (`synapse/contacts.py`) ---------

    def etags(self, user_id: str, org_id: str) -> dict[str, str]:
        from .synapse import contacts

        return contacts.etags(user_id, org_id)

    def keep(self, user_id: str, org_id: str, found: list[Found]) -> int:
        """Cards as iCloud holds them, onto their people in Synapse Master. How many were new or changed."""
        from .synapse import contacts

        return contacts.keep(user_id, org_id, found)

    def gone(self, user_id: str, org_id: str, hrefs: list[str]) -> int:
        """iCloud says these went: their people stay in Synapse, no longer contacts."""
        from .synapse import contacts

        return contacts.gone(user_id, org_id, hrefs)

    def one(self, user_id: str, org_id: str, contact_id) -> dict | None:
        from .synapse import contacts

        return contacts.one(user_id, org_id, contact_id)

    def by_href(self, user_id: str, org_id: str, href: str) -> dict | None:
        from .synapse import contacts

        return contacts.by_href(user_id, org_id, href)

    def search(self, user_id: str, org_id: str, query: str, limit: int = 8) -> list[dict]:
        """The people a few words or a number find, best first."""
        from .synapse import contacts

        return contacts.search(user_id, org_id, query, limit, most=MOST)
