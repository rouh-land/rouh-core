"""Drive: finding, reading, writing, uploading and sharing files, and shared
drives and their members.

This file is the door: the client itself, with its addresses and how a request is pointed at a
shared drive. Reading is `drive_reading.py`, changing files is `drive_changes.py`, and who can see
them is `drive_sharing.py`; what the rest of Rouh uses of theirs is importable from here.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..google_oauth import SHARED_DRIVES_NEED, SHARED_DRIVE_SCOPES
from ..tenancy import Identity
from .drive_changes import (DriveChanges, MAX_TREE_BYTES, MAX_TREE_FILES, MAX_UPLOAD_BYTES,
                            MULTIPART_LIMIT, OUR_TYPES, size_said, type_of)
from .drive_reading import (DOC_TYPE, DriveReading, EXPORT_AS, FILE_FIELDS, FOLDER_LISTED,
                            FOLDER_TYPE, KINDS, LISTING_FIELDS, MAX_FILE_CHARS, MAX_FOLDER_LISTED,
                            MAX_SHARED_DRIVES, MY_DRIVE_ROOT, locked_of)
from .drive_sharing import (CANNOT_MAKE_A_SHARED_DRIVE, DRIVE_MEMBER_ROLES, DRIVE_ROLE_WORDS,
                            DriveSharing, MemberRefused, OUTSIDE_NOT_ALLOWED, PERMISSION_FIELDS,
                            PERMISSION_FIELDS_ONE, ROLES, ROLE_WORDS, can, drive_role,
                            member_refusal)

if TYPE_CHECKING:
    from .clients import GoogleClients


class Drive(DriveReading, DriveChanges, DriveSharing):
    """The connected Drive: finding files, reading them, and writing them back."""

    def __init__(self, clients: GoogleClients, who: Identity) -> None:
        self._clients = clients
        self._who = who

    def _url(self, path: str) -> str:
        return self._clients.base("drive") + "/drive/v3" + path

    def _upload_url(self, path: str) -> str:
        return self._clients.base("drive") + "/upload/drive/v3" + path

    #: On every call, so a file in a shared drive is found, read and written
    #: too - which is where an organisation's real documents live.
    #: `supportsAllDrives` is the one Drive refuses a write without;
    #: `includeItemsFromAllDrives` is the one a listing returns nothing from a
    #: shared drive without. Both are on everything that takes them.
    SHARED = {"supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}

    @staticmethod
    def _within(drive_id: str) -> dict:
        """The two parameters that point a listing at one shared drive.

        Drive's default is `corpora=user`, which is My Drive and what has been
        shared with the person and nothing else. `corpora=drive` with the
        drive's own id is the only way to ask a shared drive itself, and Drive
        refuses the first without the second.
        """
        if not drive_id:
            return {}
        return {"corpora": "drive", "driveId": drive_id}

    def _needs_for(self, drive_id: str) -> dict:
        """What a call touching a shared drive has to be allowed to do.

        Nothing extra for My Drive: that is the connection Rouh has always
        had. A shared drive is the one Google will not show to a `drive.file`
        grant at all, so the refusal happens here, before the request, with a
        sentence about pressing Connect rather than a 403 in a spoken turn.
        """
        if not drive_id:
            return {}
        return {"needs_scope": SHARED_DRIVE_SCOPES, "without_it": SHARED_DRIVES_NEED}
