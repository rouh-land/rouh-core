"""Changing what is in Drive: folders made, files written, uploaded, copied, renamed, moved, binned and
brought back, a file locked or kept from being copied, and comments written and answered. It is one
part of `Drive` (`drive.py`), which holds the account. The limits on an upload, what a file is from
its name, and its size in words are here too.
"""
from __future__ import annotations

import json
import mimetypes
import os
import urllib.parse
import uuid

from .common import GoogleSaidNo, UPLOAD_SECONDS
from .drive_reading import FILE_FIELDS, FOLDER_TYPE, _kind, locked_of


#: The most Drive will take as one `multipart/related` body. Above it, a file
#: goes up as a resumable session instead: Drive says where to send the bytes
#: and they go in a request of their own. Google's own number, not ours.
MULTIPART_LIMIT = 5 * 1024 * 1024

#: The most of this machine's disk one call may put into Drive: one file, and
#: a whole folder of them. A voice turn should not be able to start an hour of
#: uploading by accident, and a cap with a number in it is something a person
#: can be told.
MAX_UPLOAD_BYTES = 64 * 1024 * 1024
MAX_TREE_FILES = 200
MAX_TREE_BYTES = 256 * 1024 * 1024


class DriveChanges:
    """The part of `Drive` that writes files, folders and comments."""

    async def create_folder(self, name: str, parent_id: str = "") -> dict:
        """A real folder in Drive. A folder is a file whose type says so."""
        wanted = (name or "").strip()
        if not wanted:
            raise GoogleSaidNo("A folder needs a name.")
        metadata: dict = {"name": wanted, "mimeType": FOLDER_TYPE}
        if parent_id:
            metadata["parents"] = [parent_id]
        made = await self._clients.call(
            self._who, "POST", self._url("/files"),
            params={"fields": FILE_FIELDS, **self.SHARED}, json_body=metadata)
        return {"id": made.get("id") or "", "name": made.get("name") or wanted,
                "link": made.get("webViewLink") or "", "folder_id": parent_id}

    async def write(self, name: str, content: str, *, folder_id: str = "",
                    file_id: str = "", mime_type: str = "text/plain") -> dict:
        """Put a file into Drive, or replace the contents of one that is there.

        One multipart body, which is how Drive takes a file and its name in a
        single request. Anything else is two round trips and a window in which
        a file exists with no contents.
        """
        metadata: dict = {}
        if name:
            metadata["name"] = name
        if file_id:
            where = self._upload_url("/files/" + urllib.parse.quote(file_id))
            method = "PATCH"
        else:
            where = self._upload_url("/files")
            method = "POST"
            if folder_id:
                metadata["parents"] = [folder_id]
        body, boundary = _multipart(metadata, content, mime_type)
        answer = await self._clients.call(
            self._who, method, where,
            params={"uploadType": "multipart", "fields": FILE_FIELDS, **self.SHARED},
            content=body, content_type=f"multipart/related; boundary={boundary}")
        return {"id": answer.get("id") or file_id,
                "name": answer.get("name") or name,
                "link": answer.get("webViewLink") or "",
                "replaced": bool(file_id)}

    async def upload(self, name: str, data: bytes, *, folder_id: str = "",
                     file_id: str = "", mime_type: str = "", as_google: str = "") -> dict:
        """A file's real bytes, from this machine's disk into Drive.

        The difference from `write` is the whole point of it: `write` takes a
        string that has been through the model, so a photograph, a PDF or a
        zip cannot survive the trip. This takes the bytes as they are on disk
        and Drive gets exactly them.

        Two ways up, and which one is used is Drive's rule rather than a
        choice: a `multipart/related` body while the file is small, and a
        resumable session above `MULTIPART_LIMIT`, which is the only way
        anything larger goes in at all.
        """
        kind = mime_type or "application/octet-stream"
        metadata: dict = {}
        if name:
            metadata["name"] = name
        if as_google and not file_id:
            # Drive converts on the way in when the metadata names a Google type:
            # an .xlsx becomes a native Google Sheet with its tabs, formulas and formats.
            metadata["mimeType"] = as_google
        if file_id:
            where, method = self._upload_url("/files/" + urllib.parse.quote(file_id)), "PATCH"
        else:
            where, method = self._upload_url("/files"), "POST"
            if folder_id:
                metadata["parents"] = [folder_id]
        if len(data) > MULTIPART_LIMIT:
            answer = await self._resumable(where, method, metadata, data, kind)
        else:
            body, boundary = _multipart(metadata, data, kind)
            answer = await self._clients.call(
                self._who, method, where,
                params={"uploadType": "multipart", "fields": FILE_FIELDS, **self.SHARED},
                content=body, content_type=f"multipart/related; boundary={boundary}",
                seconds=UPLOAD_SECONDS)
        return {"id": answer.get("id") or file_id,
                "name": answer.get("name") or name,
                "link": answer.get("webViewLink") or "",
                "mime_type": answer.get("mimeType") or kind,
                "bytes": len(data),
                "replaced": bool(file_id)}

    async def import_html(self, name: str, document: str, *, file_id: str = "",
                          folder_id: str = "") -> dict:
        """An HTML document made into a Google Doc, or put into the Google Doc `file_id`.

        Drive does the converting when the media is HTML and the file is a Google Doc: headings,
        lists, tables, bold and links come across as a document's own. Replacing keeps the
        document's id and link (`rouh/page_gdoc.py`)."""
        metadata: dict = {"name": name} if name else {}
        if file_id:
            where = self._upload_url("/files/" + urllib.parse.quote(file_id))
            method = "PATCH"
        else:
            where, method = self._upload_url("/files"), "POST"
            metadata["mimeType"] = "application/vnd.google-apps.document"
            if folder_id:
                metadata["parents"] = [folder_id]
        body, boundary = _multipart(metadata, document, "text/html")
        answer = await self._clients.call(
            self._who, method, where,
            params={"uploadType": "multipart", "fields": FILE_FIELDS, **self.SHARED},
            content=body, content_type=f"multipart/related; boundary={boundary}",
            seconds=UPLOAD_SECONDS)
        return {"id": answer.get("id") or file_id, "name": answer.get("name") or name,
                "link": answer.get("webViewLink") or "", "replaced": bool(file_id)}

    async def _resumable(self, where: str, method: str, metadata: dict,
                         data: bytes, mime_type: str) -> dict:
        """Drive's two-step upload: agree to it, then send the bytes.

        The first request carries only the name and where it goes, and Drive
        answers with a `Location` header - an address that stands for this one
        upload and nothing else. The bytes go there in one request. Splitting
        them into chunks would buy the ability to carry on after a broken
        connection, and cost a state machine; a retry of the whole thing is
        what this does instead, which is right up to the cap it enforces.
        """
        session = await self._clients.call(
            self._who, method, where,
            params={"uploadType": "resumable", "fields": FILE_FIELDS, **self.SHARED},
            json_body=metadata, want_location=True,
            more_headers={"X-Upload-Content-Type": mime_type,
                          "X-Upload-Content-Length": str(len(data))})
        return await self._clients.call(
            self._who, "PUT", session, content=data, content_type=mime_type,
            seconds=UPLOAD_SECONDS)

    async def copy(self, file_id: str, name: str, *, parent: str = "") -> dict:
        """Drive's own copy of a file, everything in it kept (A copy made when asked,
        `rouh/drive_copy.py`): {id, name, type, mime_type, link}."""
        body: dict = {"name": name}
        if parent:
            body["parents"] = [parent]
        made = await self._clients.call(
            self._who, "POST", self._url("/files/" + urllib.parse.quote(file_id) + "/copy"),
            params={"fields": FILE_FIELDS, "supportsAllDrives": "true"}, json_body=body)
        return {"id": made.get("id") or "", "name": made.get("name") or name,
                "type": _kind(made.get("mimeType") or ""), "mime_type": made.get("mimeType") or "",
                "link": made.get("webViewLink") or ""}

    async def rename(self, file_id: str, name: str) -> dict:
        answer = await self._clients.call(
            self._who, "PATCH", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"fields": FILE_FIELDS, **self.SHARED}, json_body={"name": name})
        return {"id": answer.get("id") or file_id, "name": answer.get("name") or name,
                "link": answer.get("webViewLink") or "",
                "type": _kind(answer.get("mimeType") or ""),
                "mime_type": answer.get("mimeType") or ""}

    async def lock(self, file_id: str, locked: bool, reason: str = "") -> dict:
        """Lock a file so nobody can change it, or unlock it (Lock a Drive file, night 48,
        `rouh/file_lock.py`): Drive's content restriction, read-only for everyone while it stands.

        {"id", "name", "link", "mime_type", "type", "locked", "reason", "by"} as Drive says it now.
        """
        restriction = {"readOnly": bool(locked)}
        if locked and reason:
            restriction["reason"] = reason[:200]
        answer = await self._clients.call(
            self._who, "PATCH", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"fields": FILE_FIELDS + ",contentRestrictions", **self.SHARED},
            json_body={"contentRestrictions": [restriction]})
        return {"id": answer.get("id") or file_id, "name": answer.get("name") or "",
                "link": answer.get("webViewLink") or "", "mime_type": answer.get("mimeType") or "",
                "type": _kind(answer.get("mimeType") or ""), **locked_of(answer)}

    async def set_copy_rules(self, file_id: str, *, viewers_can_copy: bool | None = None,
                             editors_can_share: bool | None = None) -> dict:
        """Change one or both: Drive's answer about the file after."""
        body: dict = {}
        if viewers_can_copy is not None:
            body["copyRequiresWriterPermission"] = not viewers_can_copy
        if editors_can_share is not None:
            body["writersCanShare"] = bool(editors_can_share)
        return await self._clients.call(
            self._who, "PATCH", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"fields": FILE_FIELDS + ",copyRequiresWriterPermission,writersCanShare", **self.SHARED},
            json_body=body)

    async def move(self, file_id: str, folder_id: str) -> dict:
        """Into another folder. Drive moves by changing parents, not by copying.

        A folder moves exactly the same way, with everything inside it, because
        to Drive a folder is a file whose type says folder.
        """
        about = await self.metadata(file_id)
        if file_id == folder_id:
            raise GoogleSaidNo(
                f"{about['name'] or file_id!r} cannot be moved into itself.")
        answer = await self._clients.call(
            self._who, "PATCH", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"addParents": folder_id,
                    "removeParents": ",".join(about["parents"]),
                    "fields": FILE_FIELDS, **self.SHARED})
        return {"id": answer.get("id") or file_id, "name": answer.get("name") or about["name"],
                "link": answer.get("webViewLink") or "", "folder_id": folder_id,
                "type": _kind(answer.get("mimeType") or about["mime_type"]),
                "mime_type": answer.get("mimeType") or about["mime_type"]}

    async def trash(self, file_id: str) -> dict:
        """Into the bin. Drive keeps it for thirty days, so this is undoable.

        A folder goes the same way and takes everything inside it with it,
        which is why the tool above says so out loud.
        """
        answer = await self._clients.call(
            self._who, "PATCH", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"fields": FILE_FIELDS, **self.SHARED}, json_body={"trashed": True})
        return {"id": answer.get("id") or file_id, "name": answer.get("name") or "",
                "type": _kind(answer.get("mimeType") or ""),
                "mime_type": answer.get("mimeType") or "", "trashed": True}

    async def untrash(self, file_id: str) -> dict:
        """Out of the bin again, where it was: the undo of `trash` (What Rouh did,
        `rouh/unrestricted.py`)."""
        answer = await self._clients.call(
            self._who, "PATCH", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"fields": FILE_FIELDS, **self.SHARED}, json_body={"trashed": False})
        return {"id": answer.get("id") or file_id, "name": answer.get("name") or "",
                "mime_type": answer.get("mimeType") or ""}

    async def reparent(self, file_id: str, add: list[str], remove: list[str]) -> dict:
        """Put a file back in the folders it was in: the undo of `move` (What Rouh did)."""
        answer = await self._clients.call(
            self._who, "PATCH", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"addParents": ",".join(add), "removeParents": ",".join(remove),
                    "fields": FILE_FIELDS, **self.SHARED})
        return {"id": answer.get("id") or file_id, "name": answer.get("name") or ""}

    async def add_comment(self, file_id: str, words: str) -> dict:
        """A new comment on a file, from this Google account (`rouh/doc_comment.py`).

        Not anchored to a passage: Drive's API cannot anchor a comment in a Google Doc, so the
        words it is about are written into the comment itself by the caller.
        """
        made = await self._clients.call(
            self._who, "POST", self._url("/files/" + urllib.parse.quote(file_id) + "/comments"),
            params={"fields": "id,author(displayName,emailAddress),content,createdTime"},
            json_body={"content": words})
        author = made.get("author") or {}
        return {"id": made.get("id") or "", "words": made.get("content") or "",
                "as": author.get("emailAddress") or author.get("displayName") or ""}

    async def reply_to_comment(self, file_id: str, comment_id: str, words: str, *,
                               resolve: bool = False) -> dict:
        """Answer one comment on a file, and resolve it when asked (`rouh/doc_comments.py`).

        The comment is read first, so a wrong id is said as one rather than answered, and so
        the answer can say whose comment it was and what it was on.
        """
        base = "/files/" + urllib.parse.quote(file_id) + "/comments/" + urllib.parse.quote(comment_id)
        had = await self._clients.call(
            self._who, "GET", self._url(base),
            params={"fields": "id,author(displayName),quotedFileContent(value),resolved,deleted"})
        if had.get("deleted"):
            raise GoogleSaidNo(f"The comment {comment_id} was deleted.")
        body: dict = {"content": words}
        if resolve:
            body["action"] = "resolve"
        made = await self._clients.call(
            self._who, "POST", self._url(base + "/replies"),
            params={"fields": "id,author(displayName,emailAddress),content"}, json_body=body)
        author = made.get("author") or {}
        return {"id": made.get("id") or "", "who": (had.get("author") or {}).get("displayName") or "",
                "on": (had.get("quotedFileContent") or {}).get("value") or "",
                "as": author.get("emailAddress") or author.get("displayName") or ""}


def _multipart(metadata: dict, content: str | bytes, mime_type: str) -> tuple[bytes, str]:
    """A `multipart/related` body: the file's name and its bytes in one request.

    Text written by the assistant arrives here as a string and is sent as UTF-8.
    A file off this machine's disk arrives as the bytes it really is, and no
    charset is claimed for it: saying UTF-8 about a PNG is how a photograph
    lands in Drive corrupted.
    """
    boundary = "rouh-" + uuid.uuid4().hex
    if isinstance(content, str):
        data, said = content.encode("utf-8"), f"{mime_type}; charset=UTF-8"
    else:
        data, said = content or b"", mime_type
    parts = [
        f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
        f"{json.dumps(metadata)}\r\n".encode(),
        f"--{boundary}\r\nContent-Type: {said}\r\n\r\n".encode(),
        data,
        f"\r\n--{boundary}--\r\n".encode(),
    ]
    return b"".join(parts), boundary


#: Extensions Python's own table does not know, or knows differently from the
#: way Drive and a browser treat them.
OUR_TYPES = {
    ".md": "text/markdown", ".markdown": "text/markdown",
    ".yml": "application/yaml", ".yaml": "application/yaml",
    ".webp": "image/webp", ".heic": "image/heic", ".avif": "image/avif",
    ".webm": "video/webm", ".m4a": "audio/mp4", ".opus": "audio/opus",
    ".ts": "text/plain", ".jsx": "text/plain", ".tsx": "text/plain",
    ".sql": "text/plain", ".toml": "text/plain", ".ini": "text/plain",
    ".log": "text/plain", ".env": "text/plain",
}


def type_of(path: str) -> str:
    """What a file is, from its name, in the words a browser and Drive agree on.

    A guess, and deliberately a conservative one: anything unrecognised is
    `application/octet-stream`, which Drive stores byte for byte and never
    tries to be clever with.
    """
    ending = os.path.splitext(path or "")[1].lower()
    if ending in OUR_TYPES:
        return OUR_TYPES[ending]
    guessed, _ = mimetypes.guess_type(path or "")
    return guessed or "application/octet-stream"


def size_said(count: int) -> str:
    """A number of bytes as a person would say it, for a chip and for an ear."""
    if count == 1:
        return "1 byte"
    if count < 1024:
        return f"{count} bytes"
    if count < 1024 * 1024:
        return f"{count / 1024:.0f} KB"
    return f"{count / (1024 * 1024):.1f} MB"
