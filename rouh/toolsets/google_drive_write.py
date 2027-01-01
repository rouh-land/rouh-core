"""The Google Drive tools that make things from words alone: a file written or overwritten, and a new folder.

`GoogleDriveWriteTools` is one of the parts `GoogleDriveTools` (`google_drive.py`) is made of, which declares these
tools. Files already on this machine's disk go up in `google_drive_upload.py`, and both share what they made through
`_share` (`google_drive_share.py`).

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations


class GoogleDriveWriteTools:
    """Writing a file and making a folder in Drive."""

    async def _write_drive_file(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        name = (args.get("name") or "").strip()
        content = args.get("content") or ""
        if not name:
            return "Say what to call the file."
        drive = self.google.services().drive
        file_id = (args.get("file_id") or "").strip()
        try:
            # An overwrite leaves the file wherever it already is, so a folder
            # named alongside one is not looked up: it would be a round trip
            # that changes nothing and can fail for a folder nobody asked to
            # move anything into.
            on_drive = await self._on_which_drive(drive, args)
            folder = "" if file_id else await drive.folder_id(
                (args.get("folder") or "").strip(), drive_id=on_drive) or on_drive
            wrote = await drive.write(name, content, folder_id=folder, file_id=file_id)
        except Exception as exc:
            return _google_trouble(exc)
        # Sharing asked for in the same call happens here rather than in a
        # second tool call, because "make it and send it to Sam" is one thing
        # the person said and should be one thing that happens. It is outside
        # the try above on purpose: the file exists by now, so a share that
        # fails is said as well as the file, not instead of it.
        shared, link, _, trouble = await self._share(drive, wrote["id"], args)
        # Where it went is only worth saying when it is where it was put: an
        # overwrite leaves the file wherever it already was.
        where = ("" if wrote["replaced"] or not args.get("folder")
                 else f", in the folder {args.get('folder')!r}")
        said = (f"{'Replaced' if wrote['replaced'] else 'Wrote'} {wrote['name']!r} in Drive"
                + where + f" - {len(content)} characters - file id {wrote['id']}")
        if shared:
            said += " - " + ", ".join(shared) + (f" - {link}" if link else "")
        self.google.wrote("write_drive_file", wrote["id"], said)
        return said + (f" - but the sharing did not happen: {trouble}" if trouble else "")

    async def _create_drive_folder(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        name = (args.get("name") or "").strip()
        if not name:
            return "Say what to call the folder."
        drive = self.google.services().drive
        try:
            on_drive = await self._on_which_drive(drive, args)
            parent = await drive.folder_id((args.get("parent") or "").strip(),
                                           drive_id=on_drive) or on_drive
            made = await drive.create_folder(name, parent)
        except Exception as exc:
            return _google_trouble(exc)
        # Sharing is outside the try above for the same reason it is in
        # write_drive_file: the folder exists by now, and a share that fails
        # must be said as well as the folder rather than instead of it.
        shared, link, _, trouble = await self._share(drive, made["id"], args)
        said = (f"Made the Drive folder {made['name']!r}"
                + (f" inside {args.get('parent')!r}" if args.get("parent") else "")
                + f" - folder id {made['id']}"
                + (f" - {link or made['link']}" if (link or made["link"]) else "")
                + (" - " + ", ".join(shared) if shared else ""))
        self.google.wrote("create_drive_folder", made["id"], said)
        return said + (f" - but the sharing did not happen: {trouble}" if trouble else "")
