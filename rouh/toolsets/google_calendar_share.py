"""The registry's tools for calendars themselves: adding one somebody shared, making one, and who can see it.

`GoogleCalendarShareTools` is a part of `GoogleCalendarTools` (`google_calendar.py`), which declares these tools.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

from .. import untrusted
from .google_calendar_words import _calendar_access


class GoogleCalendarShareTools:
    """A calendar added, made or shared."""

    async def _add_shared_calendar(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        from ..google_api import GoogleSaidNo

        wanted = str(args.get("calendar_id") or "").strip()
        if not wanted:
            return untrusted.ours(
                "Say which calendar, by its id - for a person's own calendar, their "
                "email address.")
        account = self.google.address() or "the connected Google account"
        try:
            added = await self.google.services().calendar.add(wanted)
        except GoogleSaidNo as exc:
            return untrusted.ours(
                f"Google would not add {wanted}: {str(exc).rstrip('.')}. It can be added "
                f"once its owner has shared it with {account}: in Google Calendar, that "
                f"calendar's Settings and sharing, under Share with specific people, with "
                f"permission to make changes to events if Rouh is to change them.")
        except Exception as exc:
            return _google_trouble(exc)
        said = (f"Added the calendar {added['name']} ({added['id']}) to {account}'s "
                f"calendars. From here Rouh {added['can']}.")
        self.google.wrote("add_shared_calendar", added["id"], said)
        return said

    async def _create_calendar(self, args, emit):
        """A new secondary calendar on the connected account (`Calendar.create_calendar`).

        Petar, 12 October 2026: a calendar to share with a trusted contact for their
        plans together. Made by Rouh's own Google account, so it is Rouh's to share
        with `share_calendar`, which is the whole reason it is made here rather
        than in the person's own Google Calendar.
        """
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        from ..google_api import NEW_CALENDAR_ZONE

        name = str(args.get("name") or "").strip()
        if not name:
            return untrusted.ours("Say what to call the calendar.")
        account = self.google.address()
        try:
            made = await self.google.services().calendar.create_calendar(
                name, account=account, description=str(args.get("description") or ""),
                zone=str(args.get("time_zone") or "").strip() or NEW_CALENDAR_ZONE)
        except Exception as exc:
            return _google_trouble(exc)
        said = ((f"Made the calendar {made['name']!r}" if made["made"] else
                 f"{account or 'This account'} already has a calendar called "
                 f"{made['name']!r} that it made, so no second one was made")
                + f" - calendar id {made['id']} - time zone {made['zone'] or 'not said'}"
                + f" - on the list of {account or 'the account'}'s calendars, shared with "
                  "nobody else yet")
        if made["made"]:
            self.google.wrote("create_calendar", made["id"], said)
        return untrusted.ours(said)

    async def _share_calendar(self, args, emit):
        """Who can see a calendar Rouh made (`Calendar.owned`, `share`, `unshare`).

        Narrow on purpose: one address at a time, always as a user and never the
        public or a domain, and only on a calendar Rouh's own account made, so
        neither the person's own calendar nor one somebody shared with Rouh can
        be handed to anybody from here.
        """
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        from ..google_api import SHARE_ROLES, CannotDoThat, must_be_one_address

        action = str(args.get("action") or "list").strip().lower()
        if action not in ("list", "share", "remove"):
            return untrusted.ours("action is list, share or remove.")
        account = self.google.address()
        calendar = self.google.services().calendar
        try:
            about = await calendar.owned(str(args.get("calendar") or ""), account=account)
            did = ""
            if action != "list":
                email = must_be_one_address(args.get("email"))
                if email.lower() in (account.lower(), about["id"].lower()):
                    raise CannotDoThat(
                        f"{email} is the account that owns {about['name']!r}, and its own "
                        f"access is not changed from here. Nothing was changed.")
                if action == "share":
                    role = str(args.get("role") or "").strip()
                    if role not in SHARE_ROLES:
                        raise CannotDoThat(
                            "Say the role to share it at: " + ", ".join(SHARE_ROLES) + ".")
                    notify = args.get("notify") is not False
                    what, before = await calendar.share(about["id"], email, role,
                                                        notify=notify)
                    did = {
                        "added": f"Shared {about['name']!r} with {email} as {role}, who can "
                                 f"{SHARE_ROLES[role]}"
                                 + (" - Google emailed them about it" if notify else ""),
                        "changed": f"Changed {email} on {about['name']!r} from {before} to "
                                   f"{role}, who can {SHARE_ROLES[role]}"
                                   + (" - Google emailed them about it" if notify else ""),
                        "unchanged": f"{email} already had {about['name']!r} as {role}, so "
                                     "nothing was changed",
                    }[what]
                    if what != "unchanged":
                        self.google.wrote("share_calendar", about["id"], did)
                else:
                    before = await calendar.unshare(about["id"], email)
                    if before:
                        did = (f"Took {email}'s access ({before}) to {about['name']!r} "
                               "away")
                        self.google.wrote("share_calendar", about["id"], did)
                    else:
                        did = (f"{email} had no access to {about['name']!r}, so nothing "
                               "was changed")
            rules = await calendar.sharing(about["id"])
        except Exception as exc:
            return _google_trouble(exc)
        return untrusted.ours(
            (did + ". " if did else "")
            + _calendar_access(about, rules, account))
