"""The registry's Google Drive tools: finding files, listing a folder, shared drives and who is in them, writing
and uploading files, and who can open a file.

`GoogleDriveTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of: `_drive_tools` declares its
tools through the registry's `_own`, the handlers those tools run follow it, and the plain functions only they
use are at the end. The registry calls the declaration in its own order (`ToolRegistry._google_tools`) and holds
the connected Google account they read off `self`. `_share` is what the document tools (`google_docs.py`) share a
new document with, and `_share_address` what the calendar tools (`google_calendar.py`) check a guest's address
with; both are reached through `self`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
from datetime import datetime

from .. import (clock, file_lock, file_no_copy, open_files, share_address, share_twice, share_until, take_off,
                unrestricted, untrusted)

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class GoogleDriveTools:
    """Tools for the files in the connected account's Drive: declared, then run."""

    def _drive_tools(self) -> None:
        """Finding, reading the sharing of, writing, uploading and sharing files in Drive."""
        self._own(
            "search_drive",
            "Find files in the connected Google Drive by name or by what is written "
            "inside them, newest change first, wherever in the Drive they are. "
            "Returns each file's name, what kind of file it is, who owns it, when it "
            "last changed and its id. Folders come back too, with Folder as their "
            "kind, so this is also how you get a folder's id. Use it for 'find the "
            "pricing deck', 'where is the Acme contract' - the person is looking "
            "for something and does not know where it is. It is not the way to see "
            "what is inside a folder or at the top of the Drive: that is "
            "list_drive_folder, which lists one place rather than matching text "
            "everywhere. Pass drive to search one shared drive only, by the name or "
            "the id list_shared_drives gave. It reads; it never changes or deletes "
            "anything.",
            {
                "type": "object",
                "properties": {
                    "text": {"type": "string",
                             "description": "What to look for, in the name or the contents."},
                    "limit": {"type": "integer",
                              "description": "How many files, default 10, at most 25."},
                    "drive": {"type": "string",
                              "description": "A shared drive to search instead of the whole "
                                             "Drive, by its name or its id. Left out, the "
                                             "search covers My Drive and everything shared "
                                             "with the person."},
                },
                "required": ["text"],
            },
            self._search_drive,
            brief="Find Drive files by name or by their words",
        )
        self._own(
            "list_drive_folder",
            "Lists what is directly inside one folder of the connected Google Drive: "
            "its own files and folders, and nothing deeper. Leave folder out and it "
            "lists the root of My Drive, which is what a person means by 'my Drive' "
            "when they name no folder. Use it for 'what folders are in the root of my "
            "Drive', 'what is in my Drive', 'what is in the Plans folder', 'show me "
            "what is in there'. This is the tool for looking inside a place, and "
            "search_drive is the tool for finding something by name or by its "
            "contents when nobody knows where it is - do not use search_drive to list "
            "a folder, because it matches text everywhere rather than listing one "
            "place. Name the folder the way the person says it and it is looked up by "
            "name, exactly as write_drive_file looks one up; a name that fits two "
            "folders is said back with both, not guessed at. Pass folders_only for "
            "just the folders. Pass drive to list a shared drive instead of My Drive, "
            "by the name or the id list_shared_drives gave. Folders come first, then "
            "files, each newest change first, with the kind, the owner, when it last "
            "changed and the id. It reads; it never changes or deletes anything.",
            {
                "type": "object",
                "properties": {
                    "folder": {"type": "string",
                               "description": "The folder to look inside, by the name a "
                                              "person calls it or by id. Left out, the root "
                                              "of My Drive."},
                    "folders_only": {"type": "boolean",
                                     "description": "List only the folders inside it, not "
                                                    "the files."},
                    "limit": {"type": "integer",
                              "description": "How many things, default 50, at most 200."},
                    "drive": {"type": "string",
                              "description": "A shared drive to list from instead of My "
                                             "Drive, by its name or its id. With no folder "
                                             "as well, this lists the top of that shared "
                                             "drive."},
                },
            },
            self._list_drive_folder,
            brief="What is directly inside one Drive folder",
        )
        self._own(
            "list_shared_drives",
            "Every shared drive - what Google used to call a Team Drive - that the "
            "connected account can see, with its name and its id. A shared drive "
            "belongs to an organisation rather than to the person, so nothing in one "
            "is in My Drive and list_drive_folder with no drive will not show it. Use "
            "it for 'what shared drives do I have', 'which team drives can you see', "
            "and whenever the person names a drive rather than a folder, so you have "
            "its id to pass as drive to list_drive_folder or search_drive. It reads; "
            "it never changes or deletes anything.",
            {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer",
                              "description": "How many drives, at most 100."},
                },
            },
            self._list_shared_drives,
            brief="Every shared drive the account can see",
        )
        self._own(
            "create_shared_drive",
            "Makes a real shared drive in Google Drive - an organisation's drive, not a "
            "folder in My Drive - and puts people in it as Managers, straight away. The "
            "Google account Rouh acts as makes it, so it is the first Manager by itself. "
            "Every person named is sent Google's own invitation mail unless notify is "
            "false, and a Manager can add and remove people, change the drive's settings "
            "and delete it, so say the drive's name and who becomes a Manager before you "
            "call it, and let the person agree (in something scheduled, only as their own "
            "words stored with it asked). A drive of the same name that is already "
            "there is not made a second time: the people are added to that one, and it "
            "says so. Whoever the organisation's rules keep out - often anybody outside it "
            "- is named with Google's reason, and everybody else is still added; say both. "
            "For other roles, or a drive that already exists, use add_shared_drive_members.",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string",
                             "description": "What to call the shared drive."},
                    "managers": {"type": "array", "items": {"type": "string"},
                                 "description": "Email addresses to make Managers of it."},
                    "notify": {"type": "boolean",
                               "description": "Whether Google mails each of them an "
                                              "invitation. Default true."},
                },
                "required": ["name"],
            },
            self._create_shared_drive,
            brief="Make a shared drive",
        )
        self._own(
            "add_shared_drive_members",
            "Puts people in a shared drive, straight away, or changes the role somebody "
            "in it has: Manager (adds and removes people, changes settings, can delete "
            "the drive), Content manager (adds, edits, moves and deletes files), "
            "Contributor (adds and edits files), Commenter or Viewer. Somebody already in "
            "it at that role is left as they are. Google mails each person it adds an "
            "invitation unless notify is false. Say who gets which role on which drive "
            "before you call it (in something scheduled, only as the person's own words "
            "stored with it asked). Whoever the organisation's rules keep out is named with "
            "Google's reason, and the others are still added; say both. It never takes "
            "anybody off a drive.",
            {
                "type": "object",
                "properties": {
                    "drive": {"type": "string",
                              "description": "The shared drive, by its name or the id "
                                             "list_shared_drives or create_shared_drive gave."},
                    "people": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "email": {"type": "string",
                                          "description": "Their email address."},
                                "role": {"type": "string",
                                         "enum": ["manager", "content_manager",
                                                  "contributor", "commenter", "viewer"],
                                         "description": "Default manager."},
                            },
                            "required": ["email"],
                        },
                    },
                    "notify": {"type": "boolean",
                               "description": "Whether Google mails each new member an "
                                              "invitation. Default true."},
                },
                "required": ["drive", "people"],
            },
            self._add_shared_drive_members,
            brief="Add people to a shared drive, or change their role",
        )
        self._own(
            "write_drive_file",
            "Writes a real file into the person's Google Drive, or replaces the "
            "whole contents of one that is already there when you pass file_id. "
            "Replacing overwrites: what was in the file is gone. Use it for notes, "
            "lists, exports and anything plain; a document they will edit and share "
            "should be a Google Doc instead, so use create_doc for that. Say the name "
            "and the folder back to them. Pass anyone_with_link or people to "
            "share it in the same breath, which is the same sharing "
            "share_drive_file does and carries the same warning: say what you "
            "are sharing and with whom before you do it.",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "What to call the file."},
                    "content": {"type": "string", "description": "Everything that goes in it."},
                    "folder": {"type": "string",
                               "description": "The folder, by the name a person calls it or by "
                                              "id. Left out, it goes to the top of My Drive. "
                                              "Make one first with create_drive_folder if it "
                                              "is not there yet."},
                    "drive": {"type": "string",
                              "description": "The shared drive that folder is on, by its name "
                                             "or its id. Left out, the folder is looked for in "
                                             "My Drive and in everything shared with them."},
                    "file_id": {"type": "string",
                                "description": "An existing file to overwrite, by its id."},
                    "anyone_with_link": {
                        "type": "string", "enum": ["reader", "commenter", "writer"],
                        "description": "Share it as you save it, with a link anybody "
                                       "who has it can open. Say so out loud first."},
                    "people": {
                        "type": "array",
                        "description": "Share it as you save it, with these people.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "email": {"type": "string"},
                                "role": {"type": "string",
                                         "enum": ["reader", "commenter", "writer"]},
                            },
                            "required": ["email"],
                        },
                    },
                    "notify": {"type": "boolean",
                               "description": "Whether Google mails them about it. "
                                              "Default true."},
                },
                "required": ["name", "content"],
            },
            self._write_drive_file,
            brief="Write a new Drive file, or replace one's contents",
        )
        self._own(
            "upload_drive_file",
            "Uploads a real file that is already on this machine's disk into the "
            "person's Google Drive, sending its actual bytes. This is the one to use "
            "for anything that is not text you wrote yourself: a photograph, a PDF, a "
            "zip, a recording, an export - write_drive_file would have to pass the "
            "whole thing through you as text and would ruin it. Give path, the file's "
            "path on this machine. Give a whole folder's path instead and everything "
            "inside it goes up, with matching folders made in Drive as it goes. A "
            "background job gives a path in its own working folder, relative or whole: "
            "the file is handed to Rouh as it is. It "
            "says how big what it sent was and gives back the link. Pass "
            "anyone_with_link or people to share it in the same breath, which is the "
            "same sharing share_drive_file does and carries the same warning: say what "
            "you are sharing and with whom before you do it.",
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string",
                             "description": "The file or folder on this machine, by its path."},
                    "name": {"type": "string",
                             "description": "What to call it in Drive. Left out, the name "
                                            "it has on disk."},
                    "folder": {"type": "string",
                               "description": "The Drive folder to put it in, by name or by "
                                              "id. Left out, the top of My Drive."},
                    "drive": {"type": "string",
                              "description": "The shared drive that folder is on, by its name "
                                             "or its id."},
                    "anyone_with_link": {
                        "type": "string", "enum": ["reader", "commenter", "writer"],
                        "description": "Share it as you upload it, with a link anybody "
                                       "who has it can open. Say so out loud first."},
                    "people": {
                        "type": "array",
                        "description": "Share it as you upload it, with these people.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "email": {"type": "string"},
                                "role": {"type": "string",
                                         "enum": ["reader", "commenter", "writer"]},
                            },
                            "required": ["email"],
                        },
                    },
                    "notify": {"type": "boolean",
                               "description": "Whether Google mails them about it. "
                                              "Default true."},
                    "convert_to_google": {
                        "type": "boolean",
                        "description": "Make it a native Google file as it goes up: an Excel "
                                       "or CSV file becomes a Google Sheet (tabs, formulas, "
                                       "formats kept), a Word file a Google Doc, a PowerPoint "
                                       "a Slides deck. One file only, not a folder."},
                },
                "required": ["path"],
            },
            self._upload_drive_file,
            brief="Upload a file from this machine to Drive",
        )
        self._own(
            "create_drive_folder",
            "Makes a real new folder in the person's Google Drive. Use it for 'make a "
            "folder for the garden work', and before writing several files that belong "
            "together. Pass parent to put it inside another folder, by name or by id; "
            "left out it goes to the top of My Drive. It gives back the folder's id, "
            "which is what write_drive_file, upload_drive_file and create_doc take as "
            "their folder. Pass anyone_with_link or people to share it in the same "
            "breath - sharing a folder shares everything that is ever put in it - "
            "which carries the same warning as share_drive_file: say what you are "
            "sharing and with whom before you do it.",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "What to call the folder."},
                    "parent": {"type": "string",
                               "description": "The folder to make it inside, by name or by "
                                              "id. Left out, the top of My Drive."},
                    "drive": {"type": "string",
                              "description": "The shared drive to make it on, by its name or "
                                             "its id. With no parent as well, it is made at "
                                             "the top of that shared drive."},
                    "anyone_with_link": {
                        "type": "string", "enum": ["reader", "commenter", "writer"],
                        "description": "Share it as you make it, with a link anybody who "
                                       "has it can open. This covers everything ever put "
                                       "in it. Say so out loud first."},
                    "people": {
                        "type": "array",
                        "description": "Share it as you make it, with these people.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "email": {"type": "string"},
                                "role": {"type": "string",
                                         "enum": ["reader", "commenter", "writer"]},
                            },
                            "required": ["email"],
                        },
                    },
                    "notify": {"type": "boolean",
                               "description": "Whether Google mails them about it. "
                                              "Default true."},
                },
                "required": ["name"],
            },
            self._create_drive_folder,
            brief="Make a Drive folder",
        )
        self._own(
            "manage_drive_file",
            "Renames, moves, bins, locks or unlocks a real file or folder in the person's Google "
            "Drive. Binning is undoable: Drive keeps it for thirty days and nothing is "
            "deleted outright, but binning a folder bins everything inside it, so say "
            "that out loud first. Use it for 'rename that to X', 'move it into the "
            "Plans folder', 'get rid of that file'. Find the file or the folder with "
            "search_drive first so you have its id.",
            {
                "type": "object",
                "properties": {
                    "file_id": {"type": "string",
                                "description": "The file or folder, by its id."},
                    "new_name": {"type": "string", "description": "Rename it to this."},
                    "folder": {"type": "string",
                               "description": "Move it into this folder, by name or by id. "
                                              "A folder moves with everything inside it."},
                    "drive": {"type": "string",
                              "description": "The shared drive that folder is on, by its name "
                                             "or its id."},
                    "trash": {"type": "boolean",
                              "description": "Put it in the bin. A folder takes its "
                                             "contents with it."},
                    # Lock a Drive file (night 48, `rouh/file_lock.py`).
                    "lock": file_lock.FIELD,
                    "lock_reason": file_lock.REASON,
                    # Kept from being passed on (night 49, `rouh/file_no_copy.py`).
                    "viewers_can_copy": file_no_copy.VIEWERS,
                    "editors_can_share": file_no_copy.EDITORS,
                },
                "required": ["file_id"],
            },
            self._manage_drive_file,
            brief="Rename, move, bin, lock or unlock a Drive file or folder",
        )
        self._own(
            "share_drive_file",
            "Changes who can open a real file or Google Doc in the person's Drive, "
            "straight away and with no undo from here. A link anyone can open means "
            "exactly that: whoever is sent the address can open the file without "
            "signing in, including anybody they forward it to. So before you call "
            "this, say out loud what you are about to share and who you are about to "
            "share it with, and let the person agree; in something scheduled, where nobody is "
            "there to agree, share only what their own words stored with it asked for, and "
            "it is said in its report. It does three things: turns on "
            "a link anyone can use, at reader, commenter or writer; gives named email "
            "addresses access at one of those three, with or without Google's own "
            "invitation mail; and turns the link off again, leaving only the people "
            "named on the file. It gives back the link, which is what you put in a "
            "message or on the screen.",
            {
                "type": "object",
                "properties": {
                    "file_id": {"type": "string",
                                "description": "The file or document, by its id."},
                    "anyone_with_link": {
                        "type": "string",
                        "enum": ["reader", "commenter", "writer", "off"],
                        "description": "reader, commenter or writer turns on a link "
                                       "anybody who has it can open. off takes that "
                                       "link away and makes the file private again; "
                                       "people named on it keep their access."},
                    "people": {
                        "type": "array",
                        "description": "People to give access to, by email address.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "email": {"type": "string",
                                          "description": "Their email address."},
                                "role": {"type": "string",
                                         "enum": ["reader", "commenter", "writer"],
                                         "description": "What they may do with it. "
                                                        "Default reader."},
                                # Shared until a day (night 47, `rouh/share_until.py`).
                                "until": share_until.FIELD,
                            },
                            "required": ["email"],
                        },
                    },
                    "notify": {"type": "boolean",
                               "description": "Whether Google sends its own invitation "
                                              "mail from the person's account. Default "
                                              "true. Set it false when you are about to "
                                              "send them the link yourself."},
                    "message": {"type": "string",
                                "description": "A line to put in that invitation mail."},
                    # A mistyped address caught when sharing (night 47, `rouh/share_address.py`).
                    "address_checked": share_address.FIELD,
                },
                "required": ["file_id"],
            },
            self._share_drive_file,
            brief="Change who can open a Drive file, now",
        )
        self._own(
            "list_drive_permissions",
            "Who can open one file or Google Doc in the person's Drive right now, and "
            "what each of them may do with it: read, comment or edit. It says plainly "
            "when a link anyone can open is on the file. Use it for 'who can see "
            "this', and use it straight after share_drive_file to check the sharing "
            "really took before you put the link in a message. It reads; it changes "
            "nothing.",
            {
                "type": "object",
                "properties": {
                    "file_id": {"type": "string",
                                "description": "The file or document, by its id."},
                },
                "required": ["file_id"],
            },
            self._list_drive_permissions,
            brief="Who can open one Drive file, and what each may do",
        )
        # Your files open to anyone (night 45, `rouh/open_files.py`).
        self._own("open_files", open_files.DESCRIPTION, open_files.SCHEMA, self._open_files,
                  brief="The person's Drive files open beyond their company")
        # Taken off your files (night 46, `rouh/take_off.py`).
        self._own("take_off_files", take_off.DESCRIPTION, take_off.SCHEMA, self._take_off_files,
                  brief="Take a person or a whole company off the person's Drive files")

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

    async def _upload_drive_file(self, args, emit):
        """A file off this machine's disk into Drive, bytes and all.

        Everything that can refuse is checked here, before a single byte is
        read: that the path is there, that it is not a name secrets are kept
        under, and that it is inside the cap. A folder is scanned whole first
        for the same reason - a tree that is too big must fail before half of
        it is in somebody's Drive.
        """
        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        asked = (args.get("path") or "").strip()
        if not asked:
            return "Say which file on this machine to upload, by its path."
        where = os.path.abspath(os.path.expanduser(asked))
        if not os.path.exists(where):
            return f"There is nothing at {asked} on this machine."
        # A job's own file, put where Rouh can read it by the job's tools server
        # (`worker_mcp._stage`): said by where it came from, and taken away once read.
        staged = _staged(where)
        if staged:
            asked = str(args.get("staged_from") or asked)
        refused = _not_for_drive(where) or (_not_for_drive(asked) if staged else "")
        if refused:
            _unstage(staged)
            return refused
        drive = self.google.services().drive
        if os.path.isdir(where):
            try:
                return await self._upload_a_tree(drive, asked, where, args)
            finally:
                _unstage(staged)
        try:
            return await self._upload_one(drive, asked, where, args)
        finally:
            _unstage(staged)

    async def _upload_one(self, drive, asked: str, where: str, args) -> str:
        """One file off this machine's disk into Drive (`_upload_drive_file`)."""
        from ..google_api import MAX_UPLOAD_BYTES, size_said, type_of
        from ..tools import _google_trouble

        size = os.path.getsize(where)
        if size > MAX_UPLOAD_BYTES:
            return (f"{asked} is {size_said(size)}, and the most I will put into Drive "
                    f"in one go is {size_said(MAX_UPLOAD_BYTES)}. Split it, or copy it "
                    f"in from a computer with Drive on it.")
        name = (args.get("name") or "").strip() or os.path.basename(where)
        as_google = ""
        if args.get("convert_to_google"):
            as_google = _GOOGLE_TYPE_FOR.get(os.path.splitext(where)[1].lower(), "")
            if not as_google:
                return (f"{asked} cannot be made a Google file: only Excel or CSV (to a Sheet), "
                        f"Word (to a Doc) and PowerPoint (to Slides) are converted.")
        try:
            data = await asyncio.to_thread(_bytes_of, where)
            on_drive = await self._on_which_drive(drive, args)
            folder = await drive.folder_id((args.get("folder") or "").strip(),
                                           drive_id=on_drive) or on_drive
            put = await drive.upload(name, data, folder_id=folder,
                                     mime_type=type_of(where), as_google=as_google)
        except Exception as exc:
            return _google_trouble(exc)
        shared, link, _, trouble = await self._share(drive, put["id"], args)
        # The name and the link first, the path on this machine last: the chip
        # in the transcript is cut at 160 characters and a long path would push
        # everything the person needs off the end of it.
        said = (f"Uploaded {put['name']!r} into Drive"
                + (f", in the folder {args.get('folder')!r}" if args.get("folder") else "")
                + (f" - {link or put['link']}" if (link or put["link"]) else "")
                + (" - " + ", ".join(shared) if shared else "")
                + f" - {size_said(put['bytes'])} of {put['mime_type']}"
                + f" - file id {put['id']}"
                + f" - from {asked} on this machine")
        self.google.wrote("upload_drive_file", put["id"], said)
        return said + (f" - but the sharing did not happen: {trouble}" if trouble else "")

    async def _upload_a_tree(self, drive, asked: str, root: str, args) -> str:
        """A whole folder off this machine's disk, with its shape kept.

        The scan happens first and in full, so a tree over the cap is refused
        with the numbers in it and nothing at all has been made in Drive. Then
        one Drive folder per folder on disk, made as the files under it are
        reached, and one upload per file.
        """
        from ..google_api import (MAX_TREE_BYTES, MAX_TREE_FILES, size_said,
                                 type_of)
        from ..tools import _google_trouble

        found, total, trouble = await asyncio.to_thread(_scan_a_tree, root)
        if trouble:
            return trouble
        if not found:
            return (f"There is nothing to upload in {asked}: it is empty, or everything "
                    f"in it is a name secrets are kept under.")
        if len(found) > MAX_TREE_FILES or total > MAX_TREE_BYTES:
            return (f"{asked} is {_many(len(found), 'file')} and {size_said(total)}. The "
                    f"most I will put into Drive in one go is {MAX_TREE_FILES} files and "
                    f"{size_said(MAX_TREE_BYTES)}, so nothing has been uploaded. Name a "
                    f"folder inside it, or zip it and upload the one file.")
        top_name = (args.get("name") or "").strip() or os.path.basename(root.rstrip(os.sep))
        made_here: dict[str, str] = {}
        sent = 0
        try:
            on_drive = await self._on_which_drive(drive, args)
            parent = await drive.folder_id((args.get("folder") or "").strip(),
                                           drive_id=on_drive) or on_drive
            top = await drive.create_folder(top_name, parent)
            made_here[""] = top["id"]
            for relative, _ in found:
                holder = os.path.dirname(relative)
                if holder not in made_here:
                    made_here[holder] = await self._folder_for(drive, holder, made_here)
                data = await asyncio.to_thread(_bytes_of, os.path.join(root, relative))
                await drive.upload(os.path.basename(relative), data,
                                   folder_id=made_here[holder],
                                   mime_type=type_of(relative))
                sent += 1
        except Exception as exc:
            part = (f" {sent} of {len(found)} files were already in it." if sent else "")
            return _google_trouble(exc) + part
        shared, link, _, share_trouble = await self._share(drive, top["id"], args)
        said = (f"Uploaded the folder {top['name']!r} into Drive"
                + (f" - {link or top['link']}" if (link or top["link"]) else "")
                + (" - " + ", ".join(shared) if shared else "")
                + f" - {_many(sent, 'file')}, {size_said(total)}, in "
                f"{_many(len(made_here), 'folder')}"
                f" - folder id {top['id']}"
                + f" - from {asked} on this machine")
        self.google.wrote("upload_drive_file", top["id"], said)
        return said + (f" - but the sharing did not happen: {share_trouble}"
                       if share_trouble else "")

    async def _folder_for(self, drive, relative: str, made_here: dict) -> str:
        """The Drive folder for one folder on disk, making every one above it first."""
        above = os.path.dirname(relative)
        if above not in made_here:
            made_here[above] = await self._folder_for(drive, above, made_here)
        made = await drive.create_folder(os.path.basename(relative), made_here[above])
        return made["id"]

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


#: What upload_drive_file's convert_to_google turns each kind of file into.
_GOOGLE_TYPE_FOR = {
    ".xlsx": "application/vnd.google-apps.spreadsheet",
    ".xls": "application/vnd.google-apps.spreadsheet",
    ".ods": "application/vnd.google-apps.spreadsheet",
    ".csv": "application/vnd.google-apps.spreadsheet",
    ".docx": "application/vnd.google-apps.document",
    ".doc": "application/vnd.google-apps.document",
    ".odt": "application/vnd.google-apps.document",
    ".pptx": "application/vnd.google-apps.presentation",
    ".ppt": "application/vnd.google-apps.presentation",
}


def _staged(path: str) -> str:
    """The staging folder a job's file was put in for Rouh to read (`worker_mcp._stage`), or ""."""
    from .. import filestore

    base = os.path.join(os.path.realpath(filestore.root()), ".uploads")
    real = os.path.realpath(path)
    if not real.startswith(base + os.sep):
        return ""
    parts = os.path.relpath(real, base).split(os.sep)
    return os.path.join(base, *parts[:2]) if len(parts) >= 3 else ""


def _unstage(folder: str) -> None:
    """Take a staged copy away once it has been read: the job still has its own."""
    if folder:
        shutil.rmtree(folder, ignore_errors=True)


def _not_for_drive(path: str) -> str:
    """Why this must not go to Drive, or empty when nothing is wrong with it.

    One rule, and it is the house rule about credentials: a name secrets are
    kept under never leaves this machine. `workspace.py` already owns the list
    of those names for reading the workspace, and there is no argument for a
    second one that drifts from it.
    """
    from .. import workspace

    for part in os.path.abspath(path).split(os.sep):
        if part == ".git":
            return (f"{path} is inside .git, git's own files, which are never copied "
                    f"anywhere.")
        if part and workspace.is_secret_name(part):
            return (f"{part} is a name secrets are kept under, so it is never uploaded "
                    f"anywhere. If it really is not a secret, rename it first.")
    return ""


def _many(count: int, thing: str) -> str:
    """A count and what it counts, with the s only when there is one to have."""
    return f"{count} {thing}" + ("" if count == 1 else "s")


def _bytes_of(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def _scan_a_tree(root: str) -> tuple[list[tuple[str, int]], int, str]:
    """Every file under `root`, relative to it, with its size and the total.

    Whole and before anything is uploaded, so a tree that is refused is refused
    with nothing made in Drive. Links are not followed: a folder that points at
    itself, or at the root of the disk, is not somebody's intention to upload
    the machine. Anything a secret is kept under is left behind, and the third
    value is a sentence when the walk itself could not finish.
    """
    from .. import workspace

    found: list[tuple[str, int]] = []
    total = 0
    try:
        for here, folders, files in os.walk(root, followlinks=False):
            folders[:] = sorted(one for one in folders
                                if one != ".git" and not workspace.is_secret_name(one))
            for name in sorted(files):
                full = os.path.join(here, name)
                if workspace.is_secret_name(name) or os.path.islink(full):
                    continue
                size = os.path.getsize(full)
                found.append((os.path.relpath(full, root), size))
                total += size
    except OSError as exc:
        return [], 0, f"That folder could not be read all the way through: {exc}"
    return found, total, ""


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
