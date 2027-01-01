"""The Google Drive tools that find things: a search of the whole Drive, and what is directly inside one folder.

`GoogleDriveReadTools` is one of the parts `GoogleDriveTools` (`google_drive.py`) is made of, which declares these
tools. `_on_which_drive`, which says the shared drive a folder is on, is what the writing, uploading and managing
parts ask too, through `self`. How a found file is written out, one line each, is at the end.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

from .. import untrusted


class GoogleDriveReadTools:
    """Searching the Drive and listing one folder of it."""

    async def _search_drive(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        text = (args.get("text") or "").strip()
        if not text:
            return "Say what to look for in Drive."
        drive = self.google.services().drive
        named = (args.get("drive") or "").strip()
        try:
            found = await drive.search(
                text, limit=int(args.get("limit") or 10),
                drive_id=await self._on_which_drive(drive, args))
        except Exception as exc:
            return _google_trouble(exc)
        if not found:
            return (f"Nothing in the shared drive {named!r} matches {text!r}." if named
                    else f"Nothing in that Drive matches {text!r}.")
        return _drive_rows(found)

    async def _list_drive_folder(self, args, emit):
        """What is directly inside one folder, which no search can answer.

        Two lookups before the listing and both of them can be the whole
        answer: a shared drive named that fits two, and a folder named that
        fits two. Either is said back with the candidates rather than guessed
        at, which is the same rule writing a file into a named folder keeps.
        """
        from ..google_api import FOLDER_LISTED
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        drive = self.google.services().drive
        named = (args.get("folder") or "").strip()
        on_drive = (args.get("drive") or "").strip()
        folders_only = bool(args.get("folders_only"))
        try:
            drive_id = await self._on_which_drive(drive, args)
            folder_id = await drive.folder_id(named, drive_id=drive_id) if named else ""
            found = await drive.children(
                folder_id, limit=int(args.get("limit") or FOLDER_LISTED),
                folders_only=folders_only, drive_id=drive_id)
        except Exception as exc:
            return _google_trouble(exc)
        where = (f"the folder {named!r}" if named
                 else f"the top of the shared drive {on_drive!r}" if on_drive
                 else "the root of My Drive")
        if named and on_drive:
            where += f" on the shared drive {on_drive!r}"
        noun = "folder" if folders_only else "thing"
        if not found:
            # Rouh's own sentence about an empty folder, not a listing of
            # anybody's file names, so it is not boxed (rouh/untrusted.py).
            return untrusted.ours(
                f"There are no folders in {where}." if folders_only
                else f"There is nothing in {where}.")
        heading = f"{len(found)} {noun}{'' if len(found) == 1 else 's'} in {where}"
        return heading + ", folders first, newest change first:\n" + _drive_rows(found)

    @staticmethod
    async def _on_which_drive(drive, args) -> str:
        """The shared drive a folder argument lives on, or nothing for My Drive.

        One place rather than five copies of the same line, because every tool
        that takes a folder by name now takes the drive it is on beside it: a
        folder called Plans on the organisation's drive and a folder called
        Plans at home are two folders, and naming the drive is how a person
        says which they meant.
        """
        named = (args.get("drive") or "").strip()
        return await drive.shared_drive_id(named) if named else ""


def _drive_rows(found: list) -> str:
    """One line per file, the same shape whether it came from a search or a listing.

    The kind comes second because it is what tells a person a Folder from a
    PDF at a glance, and the id comes last because it is what the next tool
    call takes rather than something anybody reads out.
    """
    lines = []
    for file in found:
        owner = file.get("owner") or "unknown owner"
        lines.append(
            f"{file.get('name', '')} - {file.get('type', 'File')} - owned by {owner} - "
            f"changed {file.get('modified', '')} - id {file.get('id', '')}")
    return "\n".join(lines)
