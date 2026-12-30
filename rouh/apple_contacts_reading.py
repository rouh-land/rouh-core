"""Looking people up in Apple Contacts, and Rouh's own two fields about them.

`Reading` is one part of `apple_contacts.ContactDesk`: why the contacts cannot be used yet
(`not_ready_because`), the search over Rouh's own copy, one contact shown whole (`show`), and who somebody
is to the person and the research about them kept (`note`), which never goes to iCloud. `_on_their_side`
says whether a contact may be looked up in this turn at all.
"""
from __future__ import annotations

import asyncio
import contextlib

from . import clock
from .apple_contacts_cards import Said, profile_card
from .apple_contacts_store import MOST
from .apple_contacts_words import REVOKED, UNREADABLE, _known_said, _many, suspected_said
from .tenancy import Identity

#: How long a search waits for a sync it was asked to run first.
REFRESH_WAIT = 25.0


def _on_their_side(person) -> bool:
    """Whether a contact may be looked up in this turn (`rouh/silos.py`): always for the owner; for somebody
    limited to some of their silos, anybody in one of them, and anybody in no silo yet, as it always was, so
    nothing they could look up before is taken away; the owner's family, in Personal, is not looked up for
    anybody limited to Work."""
    from . import silos, turn_reach

    if person is not None and not turn_reach.own_contact(person.id):
        # Somebody else's turn looks up their own contact and nobody else's (`rouh/turn_reach.py`).
        return False
    limit = silos.limit_now()
    if limit is None or person is None:
        return True
    return not person.silos or silos.fits(person.silos, limit)


class Reading:
    """What is looked up, shown and noted, none of it written to iCloud."""

    # --- what the assistant is told ------------------------------------------------------------

    def not_ready_because(self, who: Identity | None) -> str:
        from .untrusted import ours

        if who is None:
            return ours("I cannot tell whose contacts to use from here. Ask me from a "
                        "conversation you are signed in to.")
        summary = self.store.summary(who.user_id, who.org_id)
        if not summary["connected"]:
            return ours("Apple Contacts are not connected yet. Open Settings, find Apple "
                        "Contacts, and enter the Apple ID with an app-specific password "
                        "made at account.apple.com.")
        if summary["needs_new_password"]:
            return ours((UNREADABLE if summary["unreadable"] else (summary["last_error"] or REVOKED))
                        + " Until then the contacts cannot be synced or changed.")
        return ""

    async def search(self, query: str, limit: int = 8, refresh_first: bool = False) -> str:
        from .untrusted import ours

        who = self.person()
        if who is None:
            return await self._db(self.not_ready_because, who)
        query = (query or "").strip()
        limit = max(1, min(int(limit or 8), MOST))
        summary = await self._db(self.store.summary, who.user_id, who.org_id)
        # A revoked password stops the sync and every write, and not the
        # looking up: Rouh's copy is still there, and "what is Ana's number"
        # deserves the number, with a word that it may be out of date.
        stale = ""
        if summary["connected"] and summary["needs_new_password"]:
            stale = ((summary["last_error"] or REVOKED) + " So this is Rouh's copy from the last "
                     "sync and may be out of date.\n\n")
        elif summary["connected"] and summary["suspected"]:
            stale = (suspected_said(summary["refused_at"], (summary["last_incident"] or {})
                                    .get("part", "")) + " This is that copy, from the last "
                     "sync.\n\n")
        if not (summary["connected"] and summary["needs_new_password"]):
            blocked = await self._db(self.not_ready_because, who)
            if blocked:
                # iCloud is not there, and the contacts Rouh keeps of its own
                # still are: somebody who wrote in, and the person themselves.
                own = [one for one in (await self._db(self.people.search, who.user_id, who.org_id, query)
                                       if query else []) if _on_their_side(one)]
                if not own:
                    return blocked
                return (f"{blocked}\n\nPeople with no iCloud card that match \"{query}\":\n\n"
                        + "\n\n".join(_known_said(one) for one in own[:limit]))
        if refresh_first and not stale:
            with contextlib.suppress(TimeoutError):
                outcome = await asyncio.wait_for(asyncio.shield(self.sync(who)), REFRESH_WAIT)
                if outcome.refused:
                    stale = (outcome.error + " This is Rouh's copy from the last sync.\n\n")
            summary = await self._db(self.store.summary, who.user_id, who.org_id)
        if not summary["last_sync_at"]:
            if self.syncing(who):
                return ours("The first sync from iCloud is still running. Ask me again in "
                            "a moment.")
            return ours("The contacts have not been synced from iCloud yet"
                        + (f": {summary['last_error']}" if summary["last_error"] else ".")
                        + " Settings has a Sync now button.")
        if not query:
            return ours("Say who to look for: a name, a number, an email address or an "
                        "organisation.")
        found = await self._db(self._found, who, query, limit)
        when = clock.ago(summary["last_sync_at"])
        if not found:
            return (f"{stale}Nobody in the iCloud contacts, or among Rouh's own, matches "
                    f"\"{query}\" ({summary['contacts']} contacts, synced {when}).")
        head = (f"{_many(len(found), 'person')} "
                f"{'match' if len(found) != 1 else 'matches'} \"{query}\" (the iCloud "
                f"contacts synced {when}, with who each is to the person and the online "
                "research, which are Rouh's own):")
        return stale + head + "\n\n" + "\n\n".join(_known_said(one) for one in found)

    def _found(self, who: Identity, query: str, limit: int) -> list:
        """The cards a query finds, each with its profile, then Rouh's own matches."""
        rows = self.store.search(who.user_id, who.org_id, query, limit)
        # A contact's job title (night 42, `rouh/job_title.py`): words in somebody's job title find
        # them too, after the matches by name, number, address or company.
        from . import job_title

        rows = rows + job_title.found(who, query, {str(r.get("id")) for r in rows}, limit - len(rows))
        # A contact's postal address (night 43, `rouh/postal_address.py`): a city or a street finds them too.
        from . import postal_address

        rows = rows + postal_address.found(who, query, {str(r.get("id")) for r in rows}, limit - len(rows))
        # The people around a contact (night 44, `rouh/related_people.py`): their assistant's name finds them.
        from . import related_people

        rows = rows + related_people.found(who, query, {str(r.get("id")) for r in rows}, limit - len(rows))
        found = self.people.attach(who.user_id, who.org_id, rows)
        more = self.people.search(who.user_id, who.org_id, query,
                                  skip={one.id for one in found})
        return [one for one in found + more if _on_their_side(one)][:limit]

    # --- what Rouh knows about a person ------------------------------------------------------

    async def show(self, args: dict) -> Said:
        """One contact, whole: the card, who they are to the person, and the research."""
        from .untrusted import ours

        who = self.person()
        if who is None:
            return Said(await self._db(self.not_ready_because, who))
        contact_id = str(args.get("contact_id") or "").strip()
        address = str(args.get("email") or "").strip().lower()
        query = str(args.get("query") or "").strip()
        if contact_id:
            person = await self._db(self.people.person, who.user_id, who.org_id, contact_id)
            if person is None or not _on_their_side(person):
                return Said(ours(f"There is no contact with the id {contact_id}. Search for "
                                 "the person first and use the id that comes back."))
        elif address:
            found = [one for one in await self._db(self.people.by_address, who.user_id, who.org_id, address)
                     if _on_their_side(one)]
            if not found:
                return Said(ours(f"Nobody with {address} is in the contacts, and Rouh has no "
                                 "contact of its own for them."))
            person = found[0]
        elif query:
            found = await self._db(self._found, who, query, 8)
            if not found:
                return Said(ours(f"Nobody in the contacts matches \"{query}\"."))
            if len(found) > 1:
                return Said(ours(
                    f"{_many(len(found), 'person')} match \"{query}\", so nothing was shown. "
                    "Ask which, or show one by its id: "
                    + "; ".join(f"{one.id} {one.name or '(no name)'}"
                                + (f" ({one.organisation})" if one.organisation else "")
                                for one in found) + "."))
            person = found[0]
        else:
            return Said(ours("Say whose contact to show: contact_id, email, or a name as "
                             "query."))
        return Said(_known_said(person, whole=True)
                    + "\n\nOn the screen now, with both of Rouh's own fields, which the "
                      "person can change on the card.",
                    profile_card(person), f"profile:{person.id}")

    async def note(self, args: dict, *, turn=None) -> Said:
        """Change who a contact is to the person, or the research about them.

        `turn` is the email this turn is about (`mail_turn.MailTurn`) when it
        is somebody else's: then only the research, and only about whoever
        wrote it, may be written. Who somebody is to the person is only ever
        the person's to say, and a stranger's email must not be able to make
        itself somebody's friend, or add an address to somebody's card.
        """
        from .untrusted import ours

        who = self.person()
        if who is None:
            return Said(await self._db(self.not_ready_because, who))
        contact_id = str(args.get("contact_id") or "").strip()
        address = str(args.get("email") or "").strip().lower()
        name = args.get("name")
        relationship = args.get("relationship")
        research = args.get("research")
        confirmed = args.get("research_confirmed")
        if isinstance(confirmed, str):
            confirmed = confirmed.strip().lower() == "true"
        add = [str(x) for x in args.get("add_emails") or [] if str(x or "").strip()]
        remove = [str(x) for x in args.get("remove_emails") or [] if str(x or "").strip()]
        silos = args.get("silos")
        silos = None if silos is None else silos
        guarded = turn is not None and not turn.from_owner
        if guarded and relationship is not None:
            return Said(ours("Only ‹owner› says who somebody is to ‹him›, so nothing was kept. "
                             "Ask ‹him› in your note, and keep it when ‹he› answers."))
        if guarded and silos is not None:
            return Said(ours("Only ‹owner› says which of ‹his› silos somebody is in, so nothing was kept."))
        if guarded and (add or remove):
            return Said(ours("An email cannot change which addresses belong to whom, so "
                             "nothing was kept."))
        if contact_id:
            person = await self._db(self.people.person, who.user_id, who.org_id, contact_id)
            if person is None and contact_id.lower() == "me" and not guarded:
                # Their own contact, made the first time they say something
                # about themselves - the addresses they write from, above all.
                person = await self._db(self.people.ensure_me, who.user_id, who.org_id)
            if person is None:
                return Said(ours(f"There is no contact with the id {contact_id}. Search for "
                                 "the person first and use the id that comes back."))
        elif address:
            found = await self._db(self.people.by_address, who.user_id, who.org_id, address)
            person = found[0] if found else None
        else:
            return Said(ours("Say which contact: contact_id, or their email address for "
                             "somebody new."))
        if guarded:
            theirs = (person.id == turn.sender_contact if person is not None
                      else address == turn.sender)
            if not theirs or (person is not None and person.is_me):
                return Said(ours("While handling an email, only what is known about whoever "
                                 "wrote it may be kept, so nothing was kept."))
        if (relationship is None and research is None and confirmed is None and not add
                and not remove and name is None and silos is None):
            return Said(ours("Nothing to keep was given."))
        if research is not None:
            from . import meeting_people

            research = meeting_people.keep_profile(person, str(research))
        try:
            person = await self._db(
                self.people.write, who.user_id, who.org_id, person,
                name=None if name is None else str(name), address=address,
                relationship=None if relationship is None else str(relationship),
                research=None if research is None else str(research),
                confirmed=None if confirmed is None else bool(confirmed),
                add_emails=add, remove_emails=remove, silos=silos)
        except ValueError as exc:
            return Said(ours(str(exc)))
        if guarded and not turn.sender_contact:
            turn.sender_contact = person.id
        kept = [what for what, given in (("who they are to the person", relationship),
                                         ("the online research", research))
                if given is not None]
        if confirmed is not None and research is None:
            kept.append("whether the research is confirmed")
        if add or remove:
            kept.append("the addresses")
        if silos is not None:
            kept.append("which silos they are in")
        text = (f"Kept {' and '.join(kept) or 'the name'} for {person.name or person.id} "
                f"(contact {person.id}), on the person in Synapse Master; nothing was written to "
                "iCloud. " + person.research_said() + " " + person.silos_said() + " The contact is on the screen.")
        return Said(ours(text), profile_card(person), f"profile:{person.id}")
