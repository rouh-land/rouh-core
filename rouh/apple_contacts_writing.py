"""The writes to a person's Apple Contacts, each made only because the person asked.

`Writing` is one part of `apple_contacts.ContactDesk`: the look before a save (`look`), the save, the
delete, a card deleted in Synapse (`remove_card`) and one put back by What Rouh did's Undo (`put_back`).
Every change goes with the ETag Rouh last read, so a card changed on another device meanwhile is merged or
both are kept (`_both`), and never one silently over the other.
"""
from __future__ import annotations

import logging
import urllib.parse
import uuid

from . import clock, vcard
from .apple_contacts_cards import SAVED, UNSAVED, Said, contact_card
from .apple_contacts_fields import _changes_from, _fields, key_for
from .apple_contacts_store import Held
from .apple_contacts_words import ASK_FIRST, FIELD_WORDS, SHOWN_SAVED
from .carddav import CardDAV, CardDAVError, Changed, Gone, NotAccepted, Place, Refused
from .tenancy import Identity

#: The contacts' own log, whichever of their files a line is written from.
log = logging.getLogger("rouh.contacts")


class Writing:
    """The look, the save, the delete and the undo of a contact."""

    # --- writing ---------------------------------------------------------------------------------

    async def look(self, args: dict) -> Said:
        """The contact as `save` would leave it, for the screen, and nothing written.

        The first of the two calls every save is made in. The change is made
        on a copy of the card Rouh holds, in memory, so the person sees exactly
        what they are being asked to agree to while it is read back to them,
        and iCloud is not asked anything. Petar, 24 September 2026, on the
        read-back before a contact is saved: "That is how I want it to behave
        with anything that goes outside. I would like to see the new contact,
        though."
        """
        from .untrusted import ours

        who = self.person()
        blocked = await self._db(self.not_ready_because, who)
        if blocked:
            return Said(blocked)
        contact_id = str(args.get("contact_id") or "").strip()
        try:
            changes = _changes_from(args)
            if not contact_id:
                card, _ = vcard.new_card("LOOK", changes)
                after = _fields(vcard.read(card.text()))
                shown = contact_card(after, None, UNSAVED, picture=changes.photo)
                details = "; ".join(f"{row['label']} {' '.join(row['value'].split())}"
                                    for row in shown["blocks"][0]["rows"]).rstrip(".")
                return Said(
                    ours(f"Nothing is saved yet. On the screen now, marked not saved: "
                         f"{after['name']} as they would be added"
                         f"{': ' + details if details else ''}. {ASK_FIRST}"),
                    shown, key_for(args))
            row = await self._db(self.store.one, who.user_id, who.org_id, contact_id)
            if row is None:
                return Said(ours(f"There is no contact with the id {contact_id}. Search for "
                                 "the person first and use the id that comes back."))
            if row["kind"] != "individual":
                return Said(ours("That is a contact group, not a person, and groups are not "
                                 "changed from here."))
            if changes.empty():
                return Said(ours("Nothing to change was given."))
            mine = vcard.Card.parse(row["vcard"])
            said = vcard.apply(mine, changes)
        except vcard.BadField as exc:
            return Said(ours(str(exc)))
        if not said:
            return Said(ours(f"{row['name']} already reads that way, so there is nothing "
                             "to save."))
        after = _fields(vcard.read(mine.text()))
        return Said(
            ours(f"Nothing is changed yet. On the screen now, marked not saved, with each "
                 f"change marked: {row['name']}, {'; '.join(said)}. {ASK_FIRST}"),
            contact_card(after, row, UNSAVED, picture=changes.photo), key_for(args))

    async def save(self, args: dict, who: Identity | None = None) -> Said:
        """Write the contact to iCloud, and the contact as iCloud kept it for the screen.

        `who` is given when the change was made in Synapse rather than in a conversation."""
        from .untrusted import ours

        who = who or self.person()
        blocked = await self._db(self.not_ready_because, who)
        if blocked:
            return Said(blocked)
        try:
            changes = _changes_from(args)
        except vcard.BadField as exc:
            return Said(ours(str(exc)))
        contact_id = str(args.get("contact_id") or "").strip()
        try:
            async with self._lock(who.user_id):
                held = await self._db(self.store.held, who.user_id, who.org_id)
                if held is None or held.needs_new_password:
                    return Said(await self._db(self.not_ready_because, who))
                async with self._dav(held, quick=True) as dav:
                    dav.part = "save"
                    place = await self._place(dav, held)
                    if not contact_id:
                        done = await self._create(dav, held, place, changes)
                        done.key = key_for(args)
                        return done
                    row = await self._db(self.store.one, who.user_id, who.org_id, contact_id)
                    if row is None:
                        return Said(ours(f"There is no contact with the id {contact_id}. "
                                         "Search for the person first and use the id that "
                                         "comes back."))
                    if row["kind"] != "individual":
                        return Said(ours("That is a contact group, not a person, and groups "
                                         "are not changed from here."))
                    done = await self._update(dav, held, place, row, changes)
                    done.key = key_for(args)
                    return done
        except vcard.BadField as exc:
            return Said(ours(str(exc)))
        except NotAccepted as exc:
            said, _dead = await self._refused(who, exc, "save", may_mark=False)
            return Said(ours(said + " Nothing was changed."))
        except CardDAVError as exc:
            return Said(ours(f"{exc} Nothing was changed."))

    async def delete(self, args: dict) -> str:
        from .untrusted import ours

        who = self.person()
        blocked = await self._db(self.not_ready_because, who)
        if blocked:
            return blocked
        contact_id = str(args.get("contact_id") or "").strip()
        try:
            async with self._lock(who.user_id):
                row = await self._db(self.store.one, who.user_id, who.org_id, contact_id)
                if row is None:
                    return ours(f"There is no contact with the id {contact_id}. Search for "
                                "the person first and use the id that comes back.")
                held = await self._db(self.store.held, who.user_id, who.org_id)
                if held is None or held.needs_new_password:
                    return await self._db(self.not_ready_because, who)
                async with self._dav(held, quick=True) as dav:
                    dav.part = "delete"
                    place = await self._place(dav, held)
                    try:
                        await dav.delete(row["href"], row["etag"])
                    except Gone:
                        await self._db(self.store.gone, who.user_id, who.org_id, [row["href"]])
                        return ours(f"{row['name']} was already gone from iCloud, so there "
                                    "was nothing to delete.")
                    except Changed:
                        fresh = await dav.fetch(place.book, [row["href"]])
                        await self._db(self.store.keep, who.user_id, who.org_id, fresh)
                        return ours(f"{row['name']} was changed on another device since I "
                                    "last read it, so I did not delete it. Ask again if it "
                                    "should still go.")
                await self._db(self.store.gone, who.user_id, who.org_id, [row["href"]])
        except NotAccepted as exc:
            said, _dead = await self._refused(who, exc, "delete", may_mark=False)
            return ours(said + " Nothing was deleted.")
        except CardDAVError as exc:
            return ours(f"{exc} Nothing was deleted.")
        said = f"Deleted {row['name']} from the iCloud contacts."
        self._wrote("delete_contact", row["name"], f"{said} (id {row['id']})", held)
        return ours(said + " It leaves the phone when the phone next syncs with iCloud.")

    async def remove_card(self, who: Identity, *, href: str, etag: str, name: str) -> str:
        """A card deleted from iCloud because its person was deleted in Synapse: by its address and ETag,
        since the person is gone from Synapse already. Changed on another device meanwhile, it is kept."""
        from .untrusted import ours

        if not href:
            return ours("That person had no card in iCloud, so nothing was deleted.")
        try:
            async with self._lock(who.user_id):
                held = await self._db(self.store.held, who.user_id, who.org_id)
                if held is None or held.needs_new_password:
                    return ours("iCloud is not connected, so nothing was deleted.")
                async with self._dav(held, quick=True) as dav:
                    dav.part = "delete"
                    await self._place(dav, held)
                    try:
                        await dav.delete(href, etag)
                    except Gone:
                        return ours(f"{name} was already gone from iCloud.")
                    except Changed:
                        return ours(f"{name} was changed on another device since, so the card was kept in "
                                    "iCloud.")
        except NotAccepted as exc:
            said, _dead = await self._refused(who, exc, "delete", may_mark=False)
            return ours(said + " Nothing was deleted.")
        except CardDAVError as exc:
            return ours(f"{exc} Nothing was deleted.")
        self._wrote("delete_contact", name, f"Deleted {name} from the iCloud contacts, deleted in Synapse", held)
        return ours(f"Deleted {name} from the iCloud contacts, as it was deleted in Synapse.")

    async def put_back(self, who: Identity, step: dict) -> str:
        """What Rouh did's Undo of one contact change (`rouh/unrestricted.py`): a changed card
        written back whole as it was, or a card Rouh added taken away. Against iCloud's ETag, so a
        card changed on another device since is left as it is and said so. Raises `Refused`."""
        href = str(step.get("href") or "")
        name = str(step.get("name") or "the contact")
        row = await self._db(self.store.by_href, who.user_id, who.org_id, href)
        if row is None:
            raise Refused(f"{name} is not in the iCloud contacts any more, so there is nothing "
                          "to put back.")
        if step.get("do") == "remove":
            said = await self.remove_card(who, href=href, etag=row["etag"], name=name)
            return " ".join(str(said).split())
        async with self._lock(who.user_id):
            held = await self._db(self.store.held, who.user_id, who.org_id)
            if held is None or held.needs_new_password:
                raise Refused("iCloud is not connected, so the contact could not be put back.")
            async with self._dav(held, quick=True) as dav:
                dav.part = "save"
                place = await self._place(dav, held)
                try:
                    await dav.put(href, str(step.get("vcard") or ""), etag=row["etag"])
                except Changed:
                    raise Refused(f"{name} was changed on another device since, so it was left "
                                  "as it is.") from None
                await self._read_back(dav, held, place, href)
        self._wrote("save_contact", name, f"Put {name} back as it was, from What Rouh did", held)
        return f"{name} is as it was again in the iCloud contacts"

    async def _place(self, dav: CardDAV, held: Held) -> Place:
        if held.place is not None:
            return held.place
        place = await dav.discover()
        await self._db(self.store.place_found, held.user_id, held.org_id, place)
        return place

    async def _write_new(self, dav: CardDAV, held: Held, place: Place,
                         card: vcard.Card) -> dict:
        """PUT a card that is not in iCloud yet, and read back what iCloud kept."""
        uid = card.value("UID")
        href = urllib.parse.urljoin(place.book.rstrip("/") + "/",
                                    urllib.parse.quote(uid) + ".vcf")
        await dav.put(href, card.text())
        return await self._read_back(dav, held, place, href)

    async def _read_back(self, dav: CardDAV, held: Held, place: Place, href: str) -> dict:
        """What iCloud holds now, which is not always what was sent (RFC 6352 5.3.4)."""
        fresh = await dav.fetch(place.book, [href])
        await self._db(self.store.keep, held.user_id, held.org_id, fresh)
        row = await self._db(self.store.by_href, held.user_id, held.org_id, href)
        if row is None:
            raise Refused("iCloud said the card was saved but does not hand it back.")
        return row

    async def _create(self, dav: CardDAV, held: Held, place: Place,
                      changes: vcard.Changes) -> Said:
        from .untrusted import ours

        card, said = vcard.new_card(str(uuid.uuid4()).upper(), changes)
        row = await self._write_new(dav, held, place, card)
        await self._face_kept(held, row, changes)
        details = f": {', '.join(said)}" if said else ""
        text = f"Added {row['name']} to the iCloud contacts{details}. Id {row['id']}."
        self._wrote("save_contact", row["name"], text, held)
        from . import unrestricted

        # What Rouh did's Undo of a new card takes the card away again (`put_back`).
        unrestricted.note_undo({"kind": "contact", "do": "remove", "href": row["href"],
                                "name": row["name"]})
        return Said(ours(text + " It reaches the phone when the phone next syncs with "
                         "iCloud. " + SHOWN_SAVED),
                    contact_card(row, None, SAVED, person=await self._person_of(held, row),
                                 picture=changes.photo))

    async def _update(self, dav: CardDAV, held: Held, place: Place, row: dict,
                      changes: vcard.Changes) -> Said:
        from .untrusted import ours

        if changes.empty():
            return Said(ours("Nothing to change was given."))
        name = row["name"]
        mine = vcard.Card.parse(row["vcard"])
        said = vcard.apply(mine, changes)
        if not said:
            return Said(ours(f"{name} already reads that way, so nothing was changed."))
        try:
            await dav.put(row["href"], mine.text(), etag=row["etag"])
        except Changed:
            return await self._both(dav, held, place, row, changes, mine)
        fresh = await self._read_back(dav, held, place, row["href"])
        await self._face_kept(held, fresh, changes)
        text = f"Changed {fresh['name']} in the iCloud contacts: {'; '.join(said)}. Id {row['id']}."
        self._wrote("save_contact", fresh["name"], text, held)
        from . import unrestricted

        # The card as it was, whole, so What Rouh did's Undo writes it back (`put_back`).
        unrestricted.note_undo({"kind": "contact", "do": "card", "href": row["href"],
                                "name": name, "vcard": row["vcard"]})
        return Said(ours(f"{text} {SHOWN_SAVED}"), contact_card(
            fresh, row, SAVED, person=await self._person_of(held, fresh), picture=changes.photo))

    async def _both(self, dav: CardDAV, held: Held, place: Place, row: dict,
                    changes: vcard.Changes, mine: vcard.Card) -> Said:
        """The card changed somewhere else while this was being written.

        Merged when the two changes touch different fields; both kept, as two
        cards, when they touch the same one. Never one silently over the other.
        The screen shows whichever card holds this change, and says which.
        """
        from .untrusted import ours

        name = row["name"]
        fresh = await dav.fetch(place.book, [row["href"]])
        if not fresh:
            await self._db(self.store.gone, held.user_id, held.org_id, [row["href"]])
            again = vcard.with_uid(mine, str(uuid.uuid4()).upper())
            kept = await self._write_new(dav, held, place, again)
            text = (f"{name} was deleted on another device while I was changing it. So "
                    f"that nothing is lost, I saved my version as a new card (id "
                    f"{kept['id']}); delete it if the deletion was meant.")
            self._wrote("save_contact", name, text, held)
            return Said(ours(f"{text} {SHOWN_SAVED}"), contact_card(
                kept, row, SAVED, person=await self._person_of(held, kept),
                remark=("It had been deleted on another device while this was being "
                        "saved, so this was saved as a new contact. Delete it if the "
                        "deletion was meant.")))
        await self._db(self.store.keep, held.user_id, held.org_id, fresh)
        was, theirs = vcard.read(row["vcard"]), vcard.read(fresh[0].data)
        ours_now = vcard.read(mine.text())
        clash = [key for key in changes.scalars()
                 if getattr(theirs, key) != getattr(was, key)
                 and getattr(theirs, key) != getattr(ours_now, key)]
        if not clash:
            merged = vcard.Card.parse(fresh[0].data)
            said = vcard.apply(merged, changes)
            try:
                if said:
                    await dav.put(row["href"], merged.text(), etag=fresh[0].etag)
            except Changed:
                clash = ["whole card"]
            else:
                now = await self._read_back(dav, held, place, row["href"])
                await self._face_kept(held, now, changes)
                text = (f"{name} had also been changed on another device since I last read "
                        f"it. That change is kept, and mine is made on top of it: "
                        f"{'; '.join(said) or 'nothing more was needed'}. Id {now['id']}.")
                self._wrote("save_contact", now["name"], text, held)
                # Marked against the other device's version, so what is
                # marked is this change and not theirs.
                return Said(ours(f"{text} {SHOWN_SAVED}"), contact_card(
                    now, _fields(theirs), SAVED, person=await self._person_of(held, now),
                    picture=changes.photo, remark=("It had also been changed on another device. That change is "
                            "kept, and this one is made on top of it.")))
        second = vcard.Card.parse(mine.text())
        note = second.value("NOTE").strip()
        today = clock.now()
        marker = (f"Kept by Rouh on {today.day} {today:%B %Y}: this contact was changed "
                  "on another device while Rouh was changing it, so both versions were "
                  "kept. This card is Rouh's; the other card with this name is the other "
                  "device's.")
        second.set("NOTE", vcard.escape((note + "\n\n" if note else "") + marker))
        second = vcard.with_uid(second, str(uuid.uuid4()).upper())
        kept = await self._write_new(dav, held, place, second)
        fields = " and ".join(FIELD_WORDS.get(key, key) for key in clash)
        text = (f"{name} was changed on another device at the same time, in the {fields}, "
                f"so I kept both: the card as it is now on the phone (id {row['id']}), and "
                f"my version as a second card with the same name (id {kept['id']}), with a "
                "line in its note saying why. Nothing was overwritten; merge the two on the "
                "phone when you have a moment.")
        self._wrote("save_contact", name, text, held)
        return Said(ours(f"{text} {SHOWN_SAVED}"), contact_card(
            kept, row, SAVED, person=await self._person_of(held, kept),
            remark=(f"It was changed on another device at the same time, in the {fields}, "
                    "so both were kept: this is the second card with this name, and the "
                    "other device's is the first. Merge the two on the phone.")))

    async def _face_kept(self, held: Held, row: dict, changes: vcard.Changes) -> None:
        """A picture just written to a card, kept at once as the face Rouh draws for them, rather than
        at the next sync (`contact_photos`), so every card and list shows the new one straight away."""
        if not changes.photo:
            return
        from . import contact_photos

        try:
            photo = vcard.photo_of(vcard.Card.parse(row["vcard"]))
            if photo:
                await self._db(contact_photos.keep_now, held, str(row["id"]), photo, changes.photo)
        except Exception:  # noqa: BLE001 - iCloud has it; the next sync keeps the face all the same
            log.exception("contacts: the new picture of %s was not kept here yet", row.get("id"))

    async def _person_of(self, held: Held, row: dict):
        """A card just written, as Rouh knows it: with its relationship and research."""
        found = await self._db(self.people.attach, held.user_id, held.org_id, [row])
        return found[0] if found else None

    def _wrote(self, tool: str, target: str, summary: str, held: Held) -> None:
        """One line in contacts-writes.log, once iCloud has said it worked."""
        if self.audit is not None:
            self.audit.wrote(tool, target, summary, user_id=held.user_id,
                             org_id=held.org_id, account=held.apple_id)
