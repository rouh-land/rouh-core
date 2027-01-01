"""The Google Drive tools about who can open a file: sharing one, taking somebody off, which files are open beyond the
company, and who can open one now.

`GoogleDriveShareTools` is one of the parts `GoogleDriveTools` (`google_drive.py`) is made of, which declares these
tools. `_share` is what the writing and uploading tools, and the document tools (`google_docs.py`), share a new file
with, and `_share_address` what the calendar tools (`google_calendar.py`) check a guest's address with; both are
reached through `self`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from .. import clock, open_files, share_address, share_twice, share_until, take_off, untrusted

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class GoogleDriveShareTools:
    """Who can open a file in Drive: changed, and read."""

    async def _share(self, drive, file_id: str, args) -> tuple[list[str], str, str, str]:
        """The sharing half of three tools, so all three behave the same way.

        Returns what it did in the words the person hears, the link to the
        file, its name, and what went wrong if anything did. An empty list of
        things done means nothing was asked for, which is the ordinary case for
        a create_doc that was not also a share.

        It stops at the first refusal rather than raising, because by the time
        it runs the document may already have been made and the first person
        may already have been given access. Losing that and reporting "it
        failed" would be a lie about what is now true of somebody's Drive.
        """
        from ..google_api import can
        from ..tools import _google_trouble

        did: list[str] = []
        link = name = ""
        notify = args.get("notify")
        notify = True if notify is None else bool(notify)
        named = [(one if isinstance(one, str) else (one or {}).get("email") or "")
                 for one in args.get("people") or [] if isinstance(one, (str, dict))]
        if named and not args.get("address_checked"):
            # A mistyped address caught when sharing (night 47, `rouh/share_address.py`): held
            # before anything about the file changes.
            stop = await self._share_address(named, booking=False)
            if stop:
                return did, link, name, stop
        try:
            wanted = str(args.get("anyone_with_link") or "").strip().lower()
            if wanted in ("off", "none", "private", "no"):
                stopped = await drive.stop_link_sharing(file_id)
                link, name = stopped["link"], stopped["name"]
                did.append(
                    "took the link away, so only the people named on it can open it"
                    if stopped["removed"] else
                    "there was no link on it to take away, so it was already private")
            elif wanted:
                shared = await drive.share_with_link(file_id, wanted)
                link, name = shared["link"], shared["name"]
                did.append(f"anyone with the link can now {can(shared['role'])} it")
            people = [({"email": one} if isinstance(one, str) else one)
                      for one in args.get("people") or []]
            people = [one for one in people if isinstance(one, dict)]
            # Shared until a day (night 47, `rouh/share_until.py`): every end read before anybody
            # is shared, so a day that cannot be is said with nothing changed for anyone.
            ends, stop = await self._share_until(people)
            if stop:
                return did, link, name, stop
            held = await self._share_twice_held(drive, file_id) if people else None
            for one in people:
                if held is not None:
                    # Not shared twice (night 46, `rouh/share_twice.py`): already able to.
                    has = share_twice.already(held, one.get("email") or "", one.get("role") or "reader")
                    if has:
                        did.append(share_twice.said(one.get("email") or "", has))
                        from .. import evolution

                        await asyncio.to_thread(evolution.used, share_twice.SWITCH, "held",
                                                who=self.google.person(),
                                                detail=f"not shared again: could already {has}")
                        continue
                end = ends.get(id(one))
                given = await drive.share_with_person(
                    file_id, one.get("email") or "", one.get("role") or "reader",
                    notify=notify, message=(args.get("message") or "").strip(),
                    expires=share_until.rfc3339(end) if end else "")
                did.append(f"{given['email']} can now {can(given['role'])} it"
                           + (f" until {share_until.day_said(end, clock.zone_of(self.google.person()))}, "
                              "when Google takes it away by itself" if end else "")
                           + ("" if notify else ", and Google told them nothing"))
                if end:
                    from .. import evolution

                    await asyncio.to_thread(evolution.used, share_until.SWITCH, "shared", who=self.google.person(),
                                            detail=f"shared to {given['role']} for {(end - datetime.now(end.tzinfo)).days + 1} days")
            if did and not link:
                # Only people were named, so nothing has fetched the file yet.
                # The link is asked for once, at the end: it is what Rouh
                # puts in the message it is usually about to send them.
                about = await drive.metadata(file_id)
                link, name = about["link"], about["name"]
        except Exception as exc:
            return did, link, name, _google_trouble(exc)
        return did, link, name, ""

    async def _share_until(self, people: list[dict]) -> tuple[dict, str]:
        """Shared until a day (night 47, `rouh/share_until.py`): {id(person): when it ends} for each
        person given `until`, or why nothing is shared."""
        asked = [one for one in people if str(one.get("until") or "").strip()]
        if not asked:
            return {}, ""
        who = self.google.person()
        if not await asyncio.to_thread(share_until.on, who):
            return {}, ("Not shared, and nobody was given the file: sharing until a day is switched off "
                        "(Shared until a day, in Evolution, Mutations). Say so, and share it with no end "
                        "only if the person agrees.")
        zone = clock.zone_of(who)
        ends: dict = {}
        for one in asked:
            try:
                ends[id(one)] = share_until.expires(one.get("until"), zone)
            except ValueError as exc:
                return {}, f"Not shared, and nobody was given the file: {exc}"
        return ends, ""

    async def _share_address(self, addresses: list[str], *, booking: bool) -> str:
        """A mistyped address caught when sharing or inviting (night 47, `rouh/share_address.py`):
        why not, when an address is a letter or two off one the person has; "" when it is off or
        all is well."""
        who = self.google.person()
        if not await asyncio.to_thread(share_address.on, who):
            return ""
        try:
            found = await asyncio.to_thread(share_address.check, who, addresses)
        except Exception:  # noqa: BLE001 - shared as asked when the check itself cannot be made
            log.exception("the addresses to share with could not be checked")
            return ""
        if not found:
            return ""
        from .. import evolution

        detail = f"{len(found)} address{'es' if len(found) != 1 else ''} held"
        if booking:
            await asyncio.to_thread(evolution.used, "share_address", "held_invite", who=who, detail=detail)
        else:
            await asyncio.to_thread(evolution.used, "share_address", "held_share", who=who, detail=detail)
        return share_address.said(found, booking=booking)

    async def _share_twice_held(self, drive, file_id: str) -> list[dict] | None:
        """Not shared twice (night 46, `rouh/share_twice.py`): who can already open the file, read
        once before people are named on it; None when it is off or cannot be read."""
        if not await asyncio.to_thread(share_twice.on, self.google.person()):
            return None
        try:
            return await drive.permissions(file_id)
        except Exception as exc:  # noqa: BLE001 - shared as asked when it cannot be read
            log.info("not shared twice: the file's sharing could not be read: %s", exc)
            return None

    async def _share_drive_file(self, args, emit):
        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        file_id = (args.get("file_id") or "").strip()
        if not file_id:
            return "Say which file, by the id search_drive gave for it."
        drive = self.google.services().drive
        did, link, name, trouble = await self._share(drive, file_id, args)
        if not did:
            if trouble:
                return trouble
            return ("Nothing was asked for, so who can see that file is unchanged. "
                    "Say anyone_with_link, or the people to share it with.")
        # The link comes second, before the detail, because the chip in the
        # transcript is cut at 160 characters and the link is the one part of
        # this the person actually needs to have.
        said = (f"{name or file_id!r}" + (f" - {link}" if link else "")
                + " - " + ", ".join(did) + f" - file id {file_id}")
        self.google.wrote("share_drive_file", file_id, said)
        return said + (f" - but then it stopped: {trouble}" if trouble else "")

    async def _take_off_files(self, args, emit):
        """Taken off your files (night 46, `rouh/take_off.py`)."""
        from ..tools import _google_trouble, _in_case

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        who = self.google.person()
        if not await asyncio.to_thread(take_off.on, who):
            return untrusted.ours("Taken off your files is switched off (in Evolution, Mutations), so Rouh "
                                  "cannot take anybody off; share_drive_file can still turn a link off.")
        if _in_case():
            return untrusted.ours("Nobody is taken off the person's files in a contact's case.")
        address, domain = take_off.target(str(args.get("who") or ""))
        if not address and not domain:
            return "Say who to take off: an email address, or a company's domain such as northwind.test."
        whom = address or f"everybody at {domain}"
        drive = self.google.services().drive
        file_id = str(args.get("file_id") or "").strip()
        try:
            if file_id:
                about = await drive.metadata(file_id)
                files = [dict(about, permissions=await drive.permissions(file_id))]
            else:
                files = await drive.owned_and_shared(take_off.MOST)
        except Exception as exc:
            return _google_trouble(exc)
        done: list = []
        failed: list = []
        for one in files:
            gone = [p for p in one.get("permissions") or [] if take_off.theirs(p, address, domain)]
            if not gone:
                continue
            taken = []
            for p in gone:
                try:
                    await drive.remove_permission(one["id"], p["id"])
                    taken.append(p)
                except Exception as exc:  # noqa: BLE001 - said file by file
                    failed.append((one, str(_google_trouble(exc))[:200]))
                    break
            if taken:
                done.append((one, taken))
                self.google.wrote("take_off_files", one["id"], f"took {whom} off {one.get('name') or one['id']}")
        said = take_off.answer(whom, done, failed, one_file=bool(file_id))
        from .. import evolution

        await asyncio.to_thread(evolution.used, take_off.SWITCH, "asked", who=who,
                                detail=f"taken off {len(done)} file(s)" + (", one named" if file_id else ""))
        return untrusted.ours(said)

    async def _open_files(self, args, emit):
        """Your files open to anyone (night 45, `rouh/open_files.py`)."""
        from ..tools import _google_trouble, _in_case

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        who = self.google.person()
        if not await asyncio.to_thread(open_files.on, who):
            return untrusted.ours("Your files open to anyone is switched off (in Evolution, Mutations), so "
                                  "Rouh cannot list them; list_drive_permissions still reads one file.")
        if _in_case():
            return untrusted.ours("The person's files are listed only for the person, not in a contact's case.")
        try:
            files = await self.google.services().drive.owned_and_shared(open_files.MOST)
        except Exception as exc:
            return _google_trouble(exc)
        mine = await asyncio.to_thread(open_files.own_domains, who, self.google.address() or "")
        only = str(args.get("who") or "").strip()
        said = open_files.answer(files, mine, only=only)
        from .. import evolution

        await asyncio.to_thread(evolution.used, open_files.SWITCH, "asked", who=who,
                                detail=f"{len(files)} shared files read" + (f", for {only[:60]}" if only else ""))
        return untrusted.wrap(said, untrusted.SOURCES["list_drive_permissions"])

    async def _list_drive_permissions(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        from ..google_api import can

        file_id = (args.get("file_id") or "").strip()
        if not file_id:
            return "Say which file, by the id search_drive gave for it."
        drive = self.google.services().drive
        try:
            # The permissions first, because they are the answer and they are
            # the call that needs the Drive scope: a connection that cannot ask
            # who can see a file should fail on that rather than on the lookup
            # of its name.
            held = await drive.permissions(file_id)
            about = await drive.metadata(file_id)
        except Exception as exc:
            return _google_trouble(exc)
        if not held:
            return (f"Nobody but the owner can open {about['name']!r} - "
                    f"file id {file_id} - {about['link']}")
        lines = []
        # Widest access first: a link anyone can open is the thing somebody
        # asking "who can see this" is really asking about, and the owner is
        # the answer they already know.
        zone = None
        for one in sorted(held, key=_how_wide):
            said = f"{one['who']} can {can(one['role'])} it"
            if one["email"] and one["email"] not in one["who"]:
                said += f" ({one['email']})"
            if one.get("until"):
                # Shared until a day (night 47, `rouh/share_until.py`): when Google ends it.
                zone = zone or clock.zone_of(self.google.person())
                said += f", until {share_until.day_said(one['until'], zone)}, when Google takes it away"
            lines.append(said)
        return (f"{about['name']!r} - {about['link']}\n" + "\n".join(lines)
                + f"\nfile id {file_id}")


def _how_wide(permission: dict) -> int:
    """How far a permission reaches, so the widest is said first.

    A link anyone can open, then a whole domain, then the people named on the
    file, and the owner last: they are the person asking.
    """
    if permission.get("kind") == "anyone":
        return 0
    if permission.get("kind") == "domain":
        return 1
    return 3 if permission.get("role") == "owner" else 2
