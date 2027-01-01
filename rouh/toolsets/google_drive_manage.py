"""The Google Drive tool that changes a file already there: renamed, moved, binned, locked or unlocked, and whether it
may be downloaded or shared on.

`GoogleDriveManageTools` is one of the parts `GoogleDriveTools` (`google_drive.py`) is made of, which declares the
tool.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
from datetime import datetime

from .. import clock, file_lock, file_no_copy, unrestricted, untrusted


class GoogleDriveManageTools:
    """Renaming, moving, binning and locking a file, and the rules on copying it."""

    async def _manage_drive_file(self, args, emit):
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        file_id = (args.get("file_id") or "").strip()
        if not file_id:
            return "Say which file, by the id search_drive gave for it."
        from ..google_api import FOLDER_TYPE

        drive = self.google.services().drive
        did = []
        lock = file_lock.wanted(args.get("lock"))
        if lock is not None:
            # Lock a Drive file (night 48, `rouh/file_lock.py`): alone, before anything else is asked of it.
            return await self._file_lock(drive, file_id, lock, str(args.get("lock_reason") or "").strip())
        rules = file_no_copy.wanted(args)
        if rules:
            # Kept from being passed on (night 49, `rouh/file_no_copy.py`): alone, like a lock.
            return await self._file_no_copy(drive, file_id, rules)
        try:
            if args.get("trash"):
                gone = await drive.trash(file_id)
                # A folder takes everything inside it, which is a different
                # thing to have agreed to, so it is said rather than implied.
                what = "folder" if gone["mime_type"] == FOLDER_TYPE else "file"
                inside = ", with everything inside it," if what == "folder" else ""
                said = (f"Put the {what} {gone['name'] or file_id!r} in the Drive bin"
                        f"{inside} where it stays for 30 days - {what} id {file_id}")
                self.google.wrote("manage_drive_file", file_id, said)
                # What Rouh did can take it out of the bin again (`rouh/unrestricted.py`).
                unrestricted.note_undo({"kind": "drive", "do": "untrash", "id": file_id,
                                        "name": gone["name"] or file_id, "what": what})
                return said
            kind = "file"
            # As it was, for What Rouh did's Undo, read only when somebody collects it.
            before = await drive.metadata(file_id) if unrestricted.collecting_now() else None
            name = (args.get("new_name") or "").strip()
            if name:
                renamed = await drive.rename(file_id, name)
                kind = "folder" if renamed["mime_type"] == FOLDER_TYPE else "file"
                did.append(f"renamed it to {name!r}")
                if before is not None and before["name"] != name:
                    unrestricted.note_undo({"kind": "drive", "do": "rename", "id": file_id,
                                            "name": before["name"], "now": name})
            folder = (args.get("folder") or "").strip()
            if folder:
                on_drive = await self._on_which_drive(drive, args)
                moved = await drive.move(
                    file_id, await drive.folder_id(folder, drive_id=on_drive))
                kind = "folder" if moved["mime_type"] == FOLDER_TYPE else "file"
                did.append(f"moved it into {folder!r}"
                           + (", with everything inside it" if kind == "folder" else ""))
                if before is not None and before["parents"] != [moved["folder_id"]]:
                    unrestricted.note_undo({"kind": "drive", "do": "reparent", "id": file_id,
                                            "name": moved["name"], "add": before["parents"],
                                            "remove": [moved["folder_id"]], "from": folder})
        except Exception as exc:
            return _google_trouble(exc)
        if not did:
            return "Nothing was asked for, so that file is unchanged."
        said = "In Drive: " + ", ".join(did) + f" - {kind} id {file_id}"
        self.google.wrote("manage_drive_file", file_id, said)
        return said

    async def _file_no_copy(self, drive, file_id: str, rules: dict) -> str:
        """Kept from being passed on (night 49, `rouh/file_no_copy.py`): whether viewers may download,
        print and copy one file, and whether its editors may share it, set as asked and said as Drive says it."""
        from ..tools import _google_trouble

        who = self.google.person()
        if not await asyncio.to_thread(file_no_copy.on, who):
            return untrusted.ours("Keeping a file from being downloaded or shared on is switched off (Kept from "
                                  "being passed on, in Mutations), so nothing was changed.")
        try:
            now = await drive.copy_rules(file_id)
            if now["folder"]:
                return untrusted.ours(f"{now['name'] or file_id!r} is a folder: Drive keeps download, print and "
                                      "copy, and sharing by editors, for each file in it, so say which file. "
                                      "Nothing was changed.")
            was = file_no_copy.state_of(now["raw"])
            change = {k: v for k, v in rules.items() if was[k] != v}
            if "editors_can_share" in change and (now["shared_drive"] or not now["owned"]):
                return untrusted.ours(
                    f"Only the owner of {now['name'] or file_id!r} can choose whether its editors may share it"
                    + (", and in a shared drive the drive's own settings decide it" if now["shared_drive"] else
                       ", and this account is not its owner") + "; nothing was changed.")
            if "viewers_can_copy" in change and not now["can_viewers"]:
                return untrusted.ours(f"This account may not change who can download {now['name'] or file_id!r}: "
                                      "only somebody who may edit it can. Nothing was changed.")
            if not change:
                return untrusted.ours(file_no_copy.said(now["name"], file_id, was, []))
            after = await drive.set_copy_rules(file_id, **change)
        except Exception as exc:
            return _google_trouble(exc)
        state = file_no_copy.state_of(after)
        said = untrusted.ours(file_no_copy.said(after.get("name") or now["name"], file_id, state, list(change)))
        self.google.wrote("manage_drive_file", file_id, said)
        from .. import evolution

        detail = f"{now['name'] or file_id}: {', '.join(change)}"[:200]
        if any(v is False for v in change.values()):
            await asyncio.to_thread(evolution.used, file_no_copy.SWITCH, "kept", who=who, detail=detail)
        else:
            await asyncio.to_thread(evolution.used, file_no_copy.SWITCH, "allowed", who=who, detail=detail)
        return said

    async def _file_lock(self, drive, file_id: str, lock: bool, reason: str) -> str:
        """Lock a Drive file (night 48, `rouh/file_lock.py`): lock or unlock one file, said as Drive says it."""
        from ..tools import _google_trouble

        who = self.google.person()
        if not await asyncio.to_thread(file_lock.on, who):
            return untrusted.ours("Locking a file is switched off (Lock a Drive file, in Mutations), so "
                                  "nothing was changed.")
        try:
            now = await drive.lock_state(file_id)
            if now["locked"] == lock:
                return file_lock.said(now["name"], file_id, locked=lock, was=lock, reason=now["reason"],
                                      by=now["by"])
            if not now["can_lock"]:
                return untrusted.ours(f"{now['name'] or file_id!r} can only be locked or unlocked by somebody "
                                      "who may edit it, and this account may not; nothing was changed.")
            if lock and not reason:
                reason = file_lock.default_reason(datetime.now(clock.zone_of(who)).date())
            done = await drive.lock(file_id, lock, reason)
        except Exception as exc:
            return _google_trouble(exc)
        said = file_lock.said(done["name"] or now["name"], file_id, locked=done["locked"], was=not lock,
                              reason=done["reason"])
        self.google.wrote("manage_drive_file", file_id, said)
        from .. import evolution

        if lock:
            await asyncio.to_thread(evolution.used, file_lock.SWITCH, "locked", who=who,
                                    detail=(done["name"] or file_id)[:200])
        else:
            await asyncio.to_thread(evolution.used, file_lock.SWITCH, "unlocked", who=who,
                                    detail=(done["name"] or file_id)[:200])
        return said
