"""Reading Drive: finding files and folders, listing a folder or the shared drives, a file's words and
bytes, its saved versions and comments, and what it is set to now. It is one part of `Drive`
(`drive.py`), which holds the account and says how a request is pointed at a shared drive; nothing
here changes anything at Google. What Drive calls each kind of thing, and the words a person uses for
it, are here too.
"""
from __future__ import annotations

import urllib.parse

from ..google_oauth import SHARED_DRIVES_NEED, SHARED_DRIVE_SCOPES
from .common import CannotDoThat, GoogleSaidNo, MAX_FILES, SeveralOfThose


#: What Drive calls a folder, and what a Google Doc is. Both are needed by name
#: often enough to be worth naming here rather than inline.
FOLDER_TYPE = "application/vnd.google-apps.folder"
DOC_TYPE = "application/vnd.google-apps.document"

#: The fields asked for whenever one file is looked at. Naming them keeps the
#: answer small and keeps what this returns stable when Drive adds more.
FILE_FIELDS = "id,name,mimeType,modifiedTime,webViewLink,parents,trashed,size"

#: The fields behind a row of a search or a folder listing: what a person reads
#: off the screen, and the id the next call takes.
LISTING_FIELDS = ("files(id,name,mimeType,modifiedTime,webViewLink,"
                  "owners(displayName,emailAddress))")

#: A Google Doc, Sheet or Slides has no bytes of its own, so reading one means
#: asking Drive to export it. Plain text for a document; comma-separated for a
#: sheet, which is the one form both a person and a model can read.
EXPORT_AS = {
    DOC_TYPE: "text/plain",
    "application/vnd.google-apps.spreadsheet": "text/csv",
    "application/vnd.google-apps.presentation": "text/plain",
}

#: The most of a file that is read into a spoken turn. A whole book of a
#: document is not an answer, and it is not something anybody wants read out.
MAX_FILE_CHARS = 200_000

#: Drive's own name for the top of My Drive. It is a real folder id as far as
#: every query is concerned, so "what is in my Drive" is the same request as
#: "what is in this folder" with this in it.
MY_DRIVE_ROOT = "root"

#: Listing a folder is not a search. The person asked what is in one place, so
#: the whole of a real folder has to be able to fit, which is why these are
#: higher than `MAX_FILES`: that caps a search, where twenty five best matches
#: is an answer, and a folder with forty things in it that reports thirty is
#: wrong rather than shortened.
FOLDER_LISTED = 50
MAX_FOLDER_LISTED = 200

#: The most shared drives one call asks for. Google's own ceiling on
#: `drives.list` is 100 and it coerces anything above it, so this is Google's
#: number rather than ours.
MAX_SHARED_DRIVES = 100


class DriveReading:
    """The part of `Drive` that only reads."""

    async def search(self, text: str, limit: int = 10, *, only_type: str = "",
                     drive_id: str = "") -> list[dict]:
        """Files whose name or contents match, newest change first.

        The apostrophe in a name like "Alex's plan" ends Drive's own quoting
        if it is not doubled, and the query is then a syntax error rather than
        a search. That is the only escaping Drive's language needs.

        `drive_id` narrows the whole search to one shared drive. Without it the
        search is what it has always been: My Drive and everything shared with
        the person.
        """
        want = max(1, min(int(limit or 10), MAX_FILES))
        term = _drive_quote(text)
        if term:
            clause = f"(name contains '{term}' or fullText contains '{term}') and trashed = false"
        else:
            clause = "trashed = false"
        if only_type:
            clause += f" and mimeType = '{only_type}'"
        body = await self._clients.call(
            self._who, "GET", self._url("/files"),
            params={
                "q": clause,
                "pageSize": want,
                "orderBy": "modifiedTime desc",
                "fields": LISTING_FIELDS,
                **self.SHARED,
                **self._within(drive_id),
            },
            **self._needs_for(drive_id),
        )
        return [_a_listed_file(one) for one in (body.get("files") or [])]

    async def children(self, folder_id: str = "", *, limit: int = FOLDER_LISTED,
                       folders_only: bool = False, drive_id: str = "") -> list[dict]:
        """What is directly inside one folder. A listing, not a search.

        This is the question `search` cannot answer and never could: "what is
        in the root of my Drive" has no text to match, and matching nothing
        returns the whole Drive in whatever order it comes. Drive's own answer
        is the `in parents` operator, so this asks for exactly the children of
        one folder and nothing deeper.

        `folder_id` left out is the top of My Drive, which is what a person
        means by "my Drive" when they name no folder. Inside a shared drive the
        top is the drive's own id, because to Drive a shared drive **is** its
        root folder.

        Folders first, then files, each newest change first. Drive's own
        `orderBy=folder,modifiedTime desc` asks for that ordering, and it is
        sorted again here rather than trusted: the ordering is what makes the
        answer readable out loud, and a page of files with one folder buried in
        the middle of it is the failure this is guarding against.
        """
        where = folder_id or drive_id or MY_DRIVE_ROOT
        want = max(1, min(int(limit or FOLDER_LISTED), MAX_FOLDER_LISTED))
        clause = f"'{_drive_quote(where)}' in parents and trashed = false"
        if folders_only:
            clause += f" and mimeType = '{FOLDER_TYPE}'"
        body = await self._clients.call(
            self._who, "GET", self._url("/files"),
            params={
                "q": clause,
                "pageSize": want,
                "orderBy": "folder,modifiedTime desc",
                "fields": LISTING_FIELDS,
                **self.SHARED,
                **self._within(drive_id),
            },
            **self._needs_for(drive_id),
        )
        found = [_a_listed_file(one) for one in (body.get("files") or [])]
        # Two passes rather than one clever key. Python's sort is stable, so
        # the second one keeps the order the first put things in within each
        # group: newest change first inside the folders, and again inside the
        # files.
        found.sort(key=lambda one: one["modified"], reverse=True)
        found.sort(key=lambda one: one["mime_type"] != FOLDER_TYPE)
        return found[:want]

    async def shared_drives(self, limit: int = MAX_SHARED_DRIVES) -> list[dict]:
        """Every shared drive this account can see, by name and by id.

        Its own endpoint rather than a query over files: a shared drive is not
        a folder in anybody's Drive, so nothing in `files.list` has ever
        mentioned one. Google will only answer this for a connection granted
        `drive` or `drive.readonly`, which is why the refusal is checked for
        before the request goes out.
        """
        want = max(1, min(int(limit or MAX_SHARED_DRIVES), MAX_SHARED_DRIVES))
        body = await self._clients.call(
            self._who, "GET", self._url("/drives"),
            params={"pageSize": want, "fields": "drives(id,name)"},
            needs_scope=SHARED_DRIVE_SCOPES, without_it=SHARED_DRIVES_NEED)
        return [{"id": one.get("id") or "", "name": one.get("name") or ""}
                for one in (body.get("drives") or []) if one.get("id")]

    async def shared_drive_id(self, name_or_id: str) -> str:
        """One shared drive, named the way a person names it or given as an id.

        The same three looks `folder_id` does, and for the same reason: a name
        that fits two shared drives is a choice the person makes rather than
        one this guesses at. Every shared drive the account can see fits in one
        answer, so this matches against that list rather than asking Google to
        match for it.
        """
        wanted = (name_or_id or "").strip()
        if not wanted:
            return ""
        every = await self.shared_drives()
        exact = [one for one in every if one["name"].lower() == wanted.lower()]
        if len(exact) == 1:
            return exact[0]["id"]
        if exact:
            raise SeveralOfThose(
                _pick_one(wanted, exact, "shared drive", "that this account can see"))
        close = [one for one in every if wanted.lower() in one["name"].lower()]
        if len(close) == 1:
            return close[0]["id"]
        if close:
            raise SeveralOfThose(
                _pick_one(wanted, close, "shared drive", "that this account can see"))
        by_id = [one for one in every if one["id"] == wanted]
        if by_id:
            return by_id[0]["id"]
        raise GoogleSaidNo(
            f"There is no shared drive called {wanted!r} that this account can see, "
            f"and it is not the id of one either. list_shared_drives says which "
            f"there are.")

    async def metadata(self, file_id: str) -> dict:
        found = await self._clients.call(
            self._who, "GET", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"fields": FILE_FIELDS, **self.SHARED})
        return {
            "id": found.get("id") or file_id,
            "name": found.get("name") or "",
            "type": _kind(found.get("mimeType") or ""),
            "mime_type": found.get("mimeType") or "",
            "modified": found.get("modifiedTime") or "",
            "link": found.get("webViewLink") or "",
            "parents": list(found.get("parents") or []),
            "trashed": bool(found.get("trashed")),
            "size": int(found.get("size") or 0),
        }

    async def folders(self, clause: str, *, drive_id: str = "") -> list[dict]:
        """Folders matching one clause of Drive's query language, never trashed."""
        found = await self._clients.call(
            self._who, "GET", self._url("/files"),
            params={"q": f"mimeType = '{FOLDER_TYPE}' and {clause} and trashed = false",
                    "pageSize": MAX_FILES,
                    "fields": "files(id,name,webViewLink,modifiedTime)",
                    **self.SHARED, **self._within(drive_id)},
            **self._needs_for(drive_id))
        return [{"id": one.get("id") or "", "name": one.get("name") or "",
                 "link": one.get("webViewLink") or "",
                 "modified": one.get("modifiedTime") or ""}
                for one in (found.get("files") or []) if one.get("id")]

    async def folders_named(self, name: str, *, drive_id: str = "") -> list[dict]:
        """Every folder with exactly this name. More than one is the point."""
        return await self.folders(f"name = '{_drive_quote(name)}'", drive_id=drive_id)

    async def folder_id(self, name_or_id: str, *, drive_id: str = "") -> str:
        """A folder, named the way a person names it or given as an id.

        Empty for "wherever it goes by default", which is what Drive does with
        no parent: the root of My Drive.

        Three looks, in order, and the reason there are three is that a folder
        used to be "found" by handing its name to Drive as an id, which came
        back as "File not found" while the folder was sitting there:

        1. the exact name, which is what a person says;
        2. the name as part of a longer one, so "Plans" finds "2026 Plans";
        3. the value taken at its word as an id, checked with one lookup so a
           wrong one is a sentence about a folder rather than Google's own
           wording about a file.

        A name that fits more than one folder raises `SeveralOfThose` with all
        of them in it. Choosing between two folders called Plans is the
        person's to make, and making it quietly is how a file is lost.

        `drive_id` looks inside one shared drive instead of My Drive, so a
        folder called Plans on the Finance drive is found there rather than
        being confused with the one at home.
        """
        wanted = (name_or_id or "").strip()
        if not wanted:
            return ""
        exact = await self.folders_named(wanted, drive_id=drive_id)
        if len(exact) == 1:
            return exact[0]["id"]
        if exact:
            raise SeveralOfThose(_pick_one(wanted, exact))
        close = await self.folders(f"name contains '{_drive_quote(wanted)}'",
                                   drive_id=drive_id)
        if len(close) == 1:
            return close[0]["id"]
        if close:
            raise SeveralOfThose(_pick_one(wanted, close))
        try:
            about = await self.metadata(wanted)
        except GoogleSaidNo:
            raise GoogleSaidNo(
                f"There is no folder called {wanted!r} in that Drive, and it is not the "
                f"id of one either. Make it with create_drive_folder, or find the right "
                f"name with search_drive.") from None
        if about["mime_type"] != FOLDER_TYPE:
            raise GoogleSaidNo(
                f"{about['name']!r} is a {about['type']}, not a folder, so nothing can "
                f"be put inside it.")
        return about["id"]

    async def read(self, file_id: str, *, files: bool = False) -> dict:
        """The text of a file: exported for a Google type, downloaded otherwise.

        `files`, while Files in Drive read is on (`rouh/drive_files.py`), reads a PDF, Word,
        Excel or PowerPoint file's words out of its bytes too, and says which it was as
        `extracted`."""
        from .. import drive_files

        about = await self.metadata(file_id)
        mime = about["mime_type"]
        if files and mime not in EXPORT_AS and drive_files.readable(about):
            text = await drive_files.text_of(lambda: self.download(file_id), about)
            return {**about, "text": text[:MAX_FILE_CHARS],
                    "extracted": drive_files.kind_of(about)}
        if mime in EXPORT_AS:
            text = await self._clients.call(
                self._who, "GET",
                self._url("/files/" + urllib.parse.quote(file_id) + "/export"),
                params={"mimeType": EXPORT_AS[mime]}, want_text=True)
        elif mime.startswith("text/") or mime in ("application/json", "text/csv"):
            text = await self._clients.call(
                self._who, "GET", self._url("/files/" + urllib.parse.quote(file_id)),
                params={"alt": "media", **self.SHARED}, want_text=True)
        else:
            # Rouh's own answer, not Google's: Drive said perfectly well what
            # the file is, and it is not something with words to read out.
            raise CannotDoThat(
                f"{about['name']!r} is a {about['type']} and there is no way to read it "
                f"as text.")
        return {**about, "text": (text or "")[:MAX_FILE_CHARS]}

    async def download(self, file_id: str) -> bytes:
        """A file's own bytes, as Drive keeps them (Files in Drive read, `rouh/drive_files.py`)."""
        return await self._clients.call(
            self._who, "GET", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"alt": "media", **self.SHARED}, want_bytes=True, seconds=120)

    async def lock_state(self, file_id: str) -> dict:
        """{"name", "locked", "reason", "by", "can_lock"} for one file, as Drive says it now."""
        found = await self._clients.call(
            self._who, "GET", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"fields": "id,name,mimeType,webViewLink,contentRestrictions,capabilities/canModifyContentRestriction",
                    **self.SHARED})
        return {"name": found.get("name") or "", "link": found.get("webViewLink") or "",
                "can_lock": (found.get("capabilities") or {}).get("canModifyContentRestriction") is not False,
                **locked_of(found)}

    async def copy_rules(self, file_id: str) -> dict:
        """Kept from being passed on (night 49, `rouh/file_no_copy.py`): what one file is set to now.

        {"name", "link", "folder", "owned", "shared_drive", "can_viewers", "raw"}; `raw` is Drive's answer.
        """
        found = await self._clients.call(
            self._who, "GET", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"fields": "id,name,mimeType,webViewLink,ownedByMe,driveId,copyRequiresWriterPermission,"
                              "writersCanShare,capabilities/canChangeCopyRequiresWriterPermission", **self.SHARED})
        return {"name": found.get("name") or "", "link": found.get("webViewLink") or "",
                "folder": (found.get("mimeType") or "") == "application/vnd.google-apps.folder",
                "owned": found.get("ownedByMe") is not False, "shared_drive": bool(found.get("driveId")),
                "can_viewers": (found.get("capabilities") or {}).get("canChangeCopyRequiresWriterPermission")
                is not False, "raw": found}

    async def revisions(self, file_id: str) -> list[dict]:
        """The saved versions of a file, oldest first: when, who, and where to export each.

        A Google Doc keeps its versions in Drive's revisions, each with its time, who made it
        and an export link per format; only a Google file has export links, and an ordinary
        file's revisions are its uploads. Read only (`rouh/doc_changes.py`).
        """
        out: list[dict] = []
        page = ""
        for _ in range(20):
            params = {"fields": "nextPageToken,revisions(id,modifiedTime,"
                                "lastModifyingUser(displayName,emailAddress),exportLinks)",
                      "pageSize": 200}
            if page:
                params["pageToken"] = page
            body = await self._clients.call(
                self._who, "GET",
                self._url("/files/" + urllib.parse.quote(file_id) + "/revisions"), params=params)
            for one in body.get("revisions") or []:
                user = one.get("lastModifyingUser") or {}
                out.append({"id": str(one.get("id") or ""), "at": one.get("modifiedTime") or "",
                            "who": user.get("displayName") or user.get("emailAddress") or "",
                            "email": user.get("emailAddress") or "",
                            "export": (one.get("exportLinks") or {}).get("text/plain") or ""})
            page = body.get("nextPageToken") or ""
            if not page:
                break
        return out

    async def revision_text(self, export_link: str) -> str:
        """The words of one saved version, from the export link Drive gave for it."""
        text = await self._clients.call(self._who, "GET", export_link, want_text=True)
        return (text or "")[:MAX_FILE_CHARS]

    async def comments(self, file_id: str) -> list[dict]:
        """The comments on a file, with the words they are on, their replies and whether resolved."""
        out: list[dict] = []
        page = ""
        for _ in range(10):
            params = {"fields": "nextPageToken,comments(id,author(displayName,emailAddress,me),"
                                "content,createdTime,modifiedTime,resolved,deleted,anchor,"
                                "quotedFileContent(value),replies(author(displayName,me),content,"
                                "createdTime,deleted))", "pageSize": 100}
            if page:
                params["pageToken"] = page
            body = await self._clients.call(
                self._who, "GET",
                self._url("/files/" + urllib.parse.quote(file_id) + "/comments"), params=params)
            for one in body.get("comments") or []:
                if one.get("deleted"):
                    continue
                author = one.get("author") or {}
                out.append({
                    "id": one.get("id") or "",
                    "who": author.get("displayName") or author.get("emailAddress") or "",
                    "me": bool(author.get("me")),
                    "words": one.get("content") or "",
                    "on": ((one.get("quotedFileContent") or {}).get("value") or ""),
                    "at": one.get("createdTime") or "", "changed": one.get("modifiedTime") or "",
                    "resolved": bool(one.get("resolved")),
                    # Where it is pinned, as Google keeps it: in a deck it names the slide's id
                    # (`rouh/decks.py`).
                    "anchor": str(one.get("anchor") or ""),
                    "replies": [{"who": (r.get("author") or {}).get("displayName") or "",
                                 "me": bool((r.get("author") or {}).get("me")),
                                 "words": r.get("content") or "", "at": r.get("createdTime") or ""}
                                for r in one.get("replies") or [] if not r.get("deleted")]})
            page = body.get("nextPageToken") or ""
            if not page:
                break
        return out

    async def last_change(self, file_id: str) -> dict:
        """When a file was last changed and by whom (`rouh/doc_last_changed.py`).

        ``{"at", "who", "email", "me"}``: Drive's own `modifiedTime` and `lastModifyingUser`,
        where `me` is whether that was this Google account itself.
        """
        found = await self._clients.call(
            self._who, "GET", self._url("/files/" + urllib.parse.quote(file_id)),
            params={"fields": "modifiedTime,lastModifyingUser(displayName,emailAddress,me)",
                    "supportsAllDrives": "true"})
        user = found.get("lastModifyingUser") or {}
        return {"at": found.get("modifiedTime") or "", "who": user.get("displayName") or "",
                "email": user.get("emailAddress") or "", "me": bool(user.get("me"))}


def locked_of(found: dict) -> dict:
    """Whether Drive's answer about a file says it is locked, why and by whom."""
    for one in found.get("contentRestrictions") or []:
        if one.get("readOnly"):
            by = one.get("restrictingUser") or {}
            return {"locked": True, "reason": str(one.get("reason") or ""),
                    "by": str(by.get("emailAddress") or by.get("displayName") or "")}
    return {"locked": False, "reason": "", "by": ""}


def _a_listed_file(found: dict) -> dict:
    """One row of a search or a folder listing, named the way a person names it.

    Drive's own field names stop here: everything above this reads `name`,
    `type`, `owner` and `modified`, so a change in what Drive calls something
    is one line rather than a sweep.
    """
    owners = found.get("owners") or []
    owner = ""
    if owners:
        owner = owners[0].get("displayName") or owners[0].get("emailAddress") or ""
    return {
        "id": found.get("id") or "",
        "name": found.get("name") or "",
        "type": _kind(found.get("mimeType") or ""),
        "mime_type": found.get("mimeType") or "",
        "owner": owner,
        "modified": found.get("modifiedTime") or "",
        "link": found.get("webViewLink") or "",
    }


def _drive_quote(text: str) -> str:
    """One value inside Drive's query language, with its two escapes applied."""
    return (text or "").strip().replace("\\", "\\\\").replace("'", "\\'")


def _pick_one(wanted: str, found: list[dict], thing: str = "folder",
              where: str = "in that Drive") -> str:
    """The sentence for a name that fits several things, with all of them in it.

    Every candidate by its id, because the id is what the next call takes, and
    its link, because that is what settles which one a person meant. Never a
    guess: the whole failure this prevents is a file put quietly into the wrong
    one of two folders with the same name.
    """
    lines = [f"{one['name']!r} - id {one['id']}"
             + (f" - {one['link']}" if one.get("link") else "")
             for one in found[:MAX_FILES]]
    return (f"There is more than one {thing} called {wanted!r} {where}, so I have "
            f"not guessed. Say which one by its id:\n" + "\n".join(lines))


#: Drive's own media types, in the words a person uses for them.
KINDS = {
    DOC_TYPE: "Google Doc",
    "application/vnd.google-apps.spreadsheet": "Google Sheet",
    "application/vnd.google-apps.presentation": "Google Slides",
    FOLDER_TYPE: "Folder",
    "application/pdf": "PDF",
    "image/png": "PNG image",
    "image/jpeg": "JPEG image",
    "text/plain": "Text file",
}


def _kind(mime: str) -> str:
    if mime in KINDS:
        return KINDS[mime]
    if mime.startswith("image/"):
        return "Image"
    if mime.startswith("video/"):
        return "Video"
    if mime.startswith("audio/"):
        return "Audio"
    return mime or "File"
