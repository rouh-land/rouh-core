"""The registry's Google Drive tools: finding files, listing a folder, shared drives and who is in them, writing
and uploading files, and who can open a file.

`GoogleDriveTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of: `_drive_tools` declares its
tools through the registry's `_own`, and the handlers those tools run are in a part for each subject, which it
inherits: finding and listing (`google_drive_read.py`), shared drives (`google_drive_shared_drives.py`), writing and
making folders (`google_drive_write.py`), uploading (`google_drive_upload.py`), renaming, moving, binning and locking
(`google_drive_manage.py`), and sharing (`google_drive_share.py`). The plain functions only they use are beside them
and keep their names here. The registry calls the declaration in its own order (`ToolRegistry._google_tools`) and
holds the connected Google account they read off `self`. `_share` is what the document tools (`google_docs.py`) share
a new document with, and `_share_address` what the calendar tools (`google_calendar.py`) check a guest's address
with; both are reached through `self`.
"""
from __future__ import annotations

from .. import file_lock, file_no_copy, open_files, share_address, share_until, take_off
from .google_drive_manage import GoogleDriveManageTools
from .google_drive_read import GoogleDriveReadTools, _drive_rows  # noqa: F401 - keeps its name here
from .google_drive_share import GoogleDriveShareTools, _how_wide  # noqa: F401 - keeps its name here
from .google_drive_shared_drives import GoogleSharedDriveTools
from .google_drive_upload import (  # noqa: F401 - the plain functions keep their names here
    GoogleDriveUploadTools,
    _bytes_of, _GOOGLE_TYPE_FOR, _many, _not_for_drive, _scan_a_tree, _staged, _unstage,
)
from .google_drive_write import GoogleDriveWriteTools


class GoogleDriveTools(GoogleDriveReadTools, GoogleSharedDriveTools, GoogleDriveWriteTools, GoogleDriveUploadTools,
                       GoogleDriveManageTools, GoogleDriveShareTools):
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
