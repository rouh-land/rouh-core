"""The Google Drive tools about shared drives: which there are, making one, and who is in one.

`GoogleSharedDriveTools` is one of the parts `GoogleDriveTools` (`google_drive.py`) is made of, which declares these
tools. `_drive_members` puts people in a drive for both tools that do.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

from .. import untrusted


class GoogleSharedDriveTools:
    """Shared drives listed and made, and people put in them."""

    async def _list_shared_drives(self, args, emit):
        from ..google_api import MAX_SHARED_DRIVES
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        try:
            found = await self.google.services().drive.shared_drives(
                limit=int(args.get("limit") or MAX_SHARED_DRIVES))
        except Exception as exc:
            return _google_trouble(exc)
        if not found:
            return ("This Google account cannot see any shared drives. Everything it "
                    "has is in My Drive or has been shared with it directly.")
        lines = [f"{one['name']} - id {one['id']}" for one in found]
        return (f"{len(found)} shared drive{'' if len(found) == 1 else 's'}:\n"
                + "\n".join(lines))

    async def _create_shared_drive(self, args, emit):
        """Make a shared drive and its Managers (`google_api.Drive.create_shared_drive`).

        Petar, 4 October 2026: "Create a shared drive <name>", with him, two
        other people and Rouh as its admins. The connection makes it, so
        Rouh's own account is its first Manager without being added; everybody
        else named is added after, one at a time, and one refused by the
        organisation's rules does not stop the rest.
        """
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        name = (args.get("name") or "").strip()
        if not name:
            return "Say what to call the shared drive."
        drive = self.google.services().drive
        try:
            made = await drive.create_shared_drive(name)
        except Exception as exc:
            return _google_trouble(exc)
        link = f"https://drive.google.com/drive/folders/{made['id']}"
        said = (f"Made the shared drive {made['name']!r}" if made["made"] else
                f"The shared drive {made['name']!r} was already there, so no second one was "
                "made")
        said += f" - drive id {made['id']} - {link}"
        if made["made"]:
            self.google.wrote("create_shared_drive", made["id"], said)
        people = [{"email": str(one), "role": "manager"}
                  for one in args.get("managers") or [] if str(one).strip()]
        return untrusted.ours(said + await self._drive_members(
            drive, made["id"], made["name"], people, args.get("notify", True), made["made"]))

    async def _add_shared_drive_members(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        named = (args.get("drive") or "").strip()
        if not named:
            return "Say which shared drive, by its name or its id."
        people = []
        for one in args.get("people") or []:
            if isinstance(one, str):
                one = {"email": one}
            if isinstance(one, dict) and str(one.get("email") or "").strip():
                people.append({"email": str(one["email"]),
                               "role": str(one.get("role") or "manager")})
        if not people:
            return "Say who to put in it, by their email addresses."
        drive = self.google.services().drive
        try:
            drive_id = await drive.shared_drive_id(named)
            name = next((one["name"] for one in await drive.shared_drives()
                         if one["id"] == drive_id), named)
        except Exception as exc:
            return _google_trouble(exc)
        said = f"The shared drive {name!r} - drive id {drive_id}"
        return untrusted.ours(said + await self._drive_members(
            drive, drive_id, name, people, args.get("notify", True), False))

    async def _drive_members(self, drive, drive_id: str, name: str, people: list[dict],
                             notify, made: bool) -> str:
        """Put each of `people` in a shared drive, and say who is in it and who could not be.

        One at a time, and every one tried: a person the organisation's rules
        keep out is a sentence of their own, not the end of the others. The
        account Rouh acts as is a Manager of a drive it made, so naming it is
        said rather than asked of Google again.
        """
        from ..google_api import DRIVE_ROLE_WORDS, MemberRefused, drive_role
        from ..tools import _google_trouble

        own = (self.google.address() or "").lower()
        did, refused = [], []
        try:
            held = await drive.drive_members(drive_id)
        except Exception as exc:  # noqa: BLE001
            return f" - but who is in it could not be read: {_google_trouble(exc)}"
        for one in people:
            address = one["email"].strip()
            try:
                role = drive_role(one["role"])
            except MemberRefused as exc:
                refused.append(str(exc))
                continue
            words = DRIVE_ROLE_WORDS.get(role, role).capitalize()
            if address.lower() == own and made and role == "organizer":
                did.append(f"{address} (the account Rouh acts as) made it, so is a Manager")
                continue
            try:
                got = await drive.add_drive_member(drive_id, address, role,
                                                   notify=notify is not False, held=held)
            except MemberRefused as exc:
                refused.append(str(exc))
                continue
            except Exception as exc:  # noqa: BLE001
                refused.append(f"{address} was not added: {_google_trouble(exc)}")
                continue
            if got["did"] == "already":
                did.append(f"{address} was already a {words}")
            elif got["did"] == "changed":
                did.append(f"{address} is now a {words}, was a "
                           f"{DRIVE_ROLE_WORDS.get(got['was'], got['was']).capitalize()}")
            else:
                did.append(f"{address} added as a {words}"
                           + (", and Google mailed them an invitation" if got["notified"]
                              else ""))
            if got["did"] != "already":
                self.google.wrote("add_shared_drive_members", drive_id,
                                  f"{address} {got['did']} as {role} on the shared drive "
                                  f"{name!r} - drive id {drive_id}")
        out = ""
        if did:
            out += ". " + "; ".join(did) + "."
        if refused:
            out += (" Not done: " if did else ". Not done: ") + " ".join(refused)
        named = {one["email"].strip().lower() for one in people}
        if made and own and own not in named:
            out += f" {own}, the account Rouh acts as, made it, so is a Manager of it too."
        return out
