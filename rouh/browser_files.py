"""Which file the live browser may put into a page's file input, and its bytes.

Petar, 6 December 2026, while Rouh was publishing its Chrome extension in the live browser and
had to stop at the store's upload: "you should be able to uplaod the extension. you run and build
the files". So the browser has an `upload` action (`browsing.Desk`), and this module answers the
one question that makes it safe: is the file asked for one of Rouh's own, and what is in it.

**Only Rouh's own places.** A file is taken from exactly one of these, and from nowhere else:

- the file store (`rouh/filestore.py`): a file attached in a chat, uploaded to a task, or put
  there by a job with `rouh-files add`, by its id or by its path in the store, which is the same
  path for Rouh and for every job;
- the person's workspace (`config.assistant_repo`): a task's or a step's file, by its path in
  the workspace, which is where a job's work lands;
- the attachments of the layout before the file store (`<data dir>/attachments`);
- the person's Google Drive, by the file's id or its link, through Rouh's own Google connection.

Every path is resolved with its links followed before it is judged, so a link in the workspace
that points at something of the machine's is judged by where it really points. Whatever is not
under one of those roots is refused - the code, the data directory's database, the keys, `/etc`.

**Never a secret, even in Rouh's own places.** A `.env`, a private key, a certificate's key, a
keystore, a password vault, anything in a `.git`, `.ssh` or `.gnupg` folder, and any file whose
first bytes are a private key, are refused by name and by content (`_SECRET_NAME`,
`_SECRET_DIR`, `_PRIVATE_KEY`). The browser types no password and fills no card; it does not
hand a site a key either.

**Small enough to hand over whole.** The bytes go to the browser as a payload rather than a path,
because in the containers the browser is a container of its own that sees none of Rouh's files
(`browsing.chromium`); Playwright takes a payload up to 50 MB that way (`MOST_BYTES`).
"""
from __future__ import annotations

import asyncio
import contextlib
import mimetypes
import os
import re
from dataclasses import dataclass

from . import filestore

#: The most the browser is handed in one upload: Playwright's own limit for a file given as
#: bytes to a browser it is connected to rather than one it started.
MOST_BYTES = 50 * 1024 * 1024

#: Names that are a secret whatever folder they are in.
_SECRET_NAME = re.compile(
    r"^(\.env(\..*)?|.*\.env|\.netrc|\.npmrc|\.pypirc|\.pgpass|\.git-credentials|"
    r"id_(rsa|dsa|ecdsa|ed25519)(\.pub)?|authorized_keys|known_hosts|"
    r".*\.(pem|key|p12|pfx|jks|keystore|kdbx|gpg|asc|ppk|sqlite3?|db)|"
    r"(secrets?|credentials?|tokens?|passwords?|service[-_]account)(\.[a-z0-9]+)?|"
    r"encryption\.key|rouh-worker\.json)$", re.IGNORECASE)
#: Folders nothing is uploaded out of.
_SECRET_DIR = {".git", ".ssh", ".gnupg", ".aws", ".kube", ".docker", ".config", ".rouh",
               ".bin", ".versions", "keys"}
#: What the first bytes of a private key say, whatever the file is called.
_PRIVATE_KEY = re.compile(rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|-----BEGIN OPENSSH PRIVATE KEY")

#: A file store id, as the store makes them.
_FILE_ID = re.compile(r"^[0-9a-f]{12,40}$")
#: A Drive file's id in a link, or given as drive:<id>.
_DRIVE_LINK = re.compile(r"(?:/d/|[?&]id=|^drive:)([A-Za-z0-9_-]{10,})")


class NotOurs(ValueError):
    """Why a file cannot be uploaded, in plain words for the model."""


@dataclass
class Picked:
    """One file to upload: what the page is given, and where it came from, in words."""
    name: str
    mime: str
    data: bytes
    origin: str          # where it came from, without its name: "your tasks' folders, in 220/x"

    @property
    def size_said(self) -> str:
        n = len(self.data)
        if n >= 1024 * 1024:
            return f"{n / (1024 * 1024):.1f} MB"
        if n >= 1024:
            return f"{round(n / 1024)} KB"
        return f"{n} bytes"

    def payload(self) -> dict:
        return {"name": self.name, "mimeType": self.mime, "buffer": self.data}


def _mime(name: str) -> str:
    return mimetypes.guess_type(name)[0] or "application/octet-stream"


def roots(cfg) -> list[tuple[str, str]]:
    """Rouh's own places on disk, as (what it is called, its real path), those that exist."""
    found = []
    for said, path in (("Rouh's files", filestore.root()),
                       ("your tasks' folders", str(getattr(cfg, "assistant_repo", "") or "")),
                       ("a chat's attachments", filestore.legacy_root())):
        if path and os.path.isdir(path):
            found.append((said, os.path.realpath(path)))
    return found


def _within(real: str, top: str) -> bool:
    return real == top or real.startswith(top + os.sep)


def judge_name(rel_parts: list[str]) -> str:
    """Why a file with this path inside one of Rouh's places is a secret, or ""."""
    for part in rel_parts[:-1]:
        if part in _SECRET_DIR:
            return f"it is inside a {part} folder, which holds keys or Rouh's own records"
    name = rel_parts[-1] if rel_parts else ""
    if _SECRET_NAME.match(name):
        return f"{name} is the kind of file that holds a secret, a key or a database"
    return ""


def _read(real: str, name: str, origin: str) -> Picked:
    try:
        size = os.path.getsize(real)
    except OSError as exc:
        raise NotOurs(f"{name} could not be read: {exc.strerror or exc}") from None
    if size > MOST_BYTES:
        raise NotOurs(f"{name} is {size // (1024 * 1024)} MB, more than the "
                      f"{MOST_BYTES // (1024 * 1024)} MB the browser is handed at once")
    try:
        with open(real, "rb") as fh:
            data = fh.read(MOST_BYTES + 1)
    except OSError as exc:
        raise NotOurs(f"{name} could not be read: {exc.strerror or exc}") from None
    if _PRIVATE_KEY.search(data[:65536]):
        raise NotOurs(f"{name} holds a private key, and a key is never uploaded")
    return Picked(name=name, mime=_mime(name), data=data, origin=origin)


def _not_theirs(row, whose) -> bool:
    """Whether a file on the store's list belongs to somebody else: another organisation, or
    another person of it (a file with no person is the organisation's, so anybody's in it)."""
    if whose is None or row is None:
        return False
    org, user = whose
    return (str(row.org_id or "") != str(org or "")
            or str(row.user_id or "") not in ("", str(user or "")))


def _row_at(real: str):
    """The store's list entry for the file at this real path, or None."""
    try:
        from .models.files import File

        for row in File.objects.filter(deleted_at__isnull=True, path__endswith=os.path.basename(real)):
            with contextlib.suppress(OSError):
                if os.path.realpath(row.path) == real:
                    return row
    except Exception:  # noqa: BLE001 - no list to ask: nothing to hold it to
        return None
    return None


def from_disk(cfg, asked: str, whose: tuple[str, str] | None = None) -> Picked:
    """A file of the store, the workspace or the old attachments, by path or by store id.

    `whose` is (organisation, person): a file on the store's list of somebody else's is
    refused, by id or by path."""
    asked = asked.strip()
    places = roots(cfg)
    if _FILE_ID.match(asked):
        row = filestore.row(asked)
        if row is not None and _not_theirs(row, whose):
            raise NotOurs(f"there is no file {asked!r} among the person's files")
        if row is not None and (os.path.isfile(row.path) or filestore.relocate(row)) \
                and filestore.inside(row.path):
            return _read(os.path.realpath(row.path), row.name, "Rouh's files")
    candidates = [asked] if os.path.isabs(asked) else [
        os.path.join(top, asked) for _said, top in places]
    for path in candidates:
        try:
            real = os.path.realpath(path)
        except OSError:
            continue
        for said, top in places:
            if not _within(real, top):
                continue
            if not os.path.isfile(real):
                break
            rel = os.path.relpath(real, top).split(os.sep)
            why = judge_name(rel)
            if why:
                raise NotOurs(f"{why}, so it is not uploaded")
            if whose is not None and _within(real, os.path.realpath(filestore.root())) \
                    and _not_theirs(_row_at(real), whose):
                raise NotOurs(f"{rel[-1]} is somebody else's file, so it is not uploaded")
            folder = "/".join(rel[:-1])
            return _read(real, rel[-1], f"{said}, in {folder}" if folder else said)
    if os.path.isabs(asked) and not any(_within(os.path.realpath(asked), top)
                                        for _s, top in places):
        raise NotOurs(
            "that path is not in one of Rouh's own places. A file is uploaded only from the "
            "Rouh's files (a chat's attachments, a task's files), your tasks' folders, or Drive")
    raise NotOurs(f"there is no file {asked!r} in Rouh's files or your tasks' folders")


def drive_id(asked: str) -> str:
    """The Drive file id a link or `drive:<id>` names, or ""."""
    got = _DRIVE_LINK.search(asked.strip())
    return got.group(1) if got else ""


async def from_drive(google, file_id: str) -> Picked:
    """A file of the person's Drive, through Rouh's own Google connection."""
    if google is None:
        raise NotOurs("Google is not connected here, so nothing can be taken from Drive")
    blocked = google.not_ready_because()
    if blocked:
        raise NotOurs(str(blocked).rstrip("."))
    drive = google.services().drive
    about = await drive.metadata(file_id)
    name = os.path.basename(about.get("name") or file_id) or file_id
    if str(about.get("mime_type") or "").startswith("application/vnd.google-apps."):
        raise NotOurs(f"{name} is a Google {about.get('type') or 'file'}, not a file with bytes of "
                      "its own; download or export it to a file first")
    if int(about.get("size") or 0) > MOST_BYTES:
        raise NotOurs(f"{name} is more than the {MOST_BYTES // (1024 * 1024)} MB the browser is "
                      "handed at once")
    why = judge_name([name])
    if why:
        raise NotOurs(f"{why}, so it is not uploaded")
    data = await drive.download(file_id)
    if len(data) > MOST_BYTES:
        raise NotOurs(f"{name} is more than the {MOST_BYTES // (1024 * 1024)} MB the browser is "
                      "handed at once")
    if _PRIVATE_KEY.search(data[:65536]):
        raise NotOurs(f"{name} holds a private key, and a key is never uploaded")
    return Picked(name=name, mime=about.get("mime_type") or _mime(name), data=data,
                  origin="your Google Drive")


#: The most files one upload puts into a page.
MOST_FILES = 10


async def pick_all(cfg, google, asked, whose: tuple[str, str] | None = None) -> list[Picked]:
    """Every file `asked` names (one, or a list), from Rouh's own places only, together no
    more than `MOST_BYTES`. Raises `NotOurs` with why not."""
    names = [str(x).strip() for x in (asked if isinstance(asked, (list, tuple)) else [asked])
             if str(x or "").strip()]
    if not names:
        raise NotOurs("upload needs file: a path in your tasks' folders or Rouh's files, a "
                      "file's id (rouh-files list gives each), or a Drive link; or files: a list")
    if len(names) > MOST_FILES:
        raise NotOurs(f"upload takes at most {MOST_FILES} files at a time")
    got, total = [], 0
    for one in names:
        picked = await pick(cfg, google, one, whose)
        total += len(picked.data)
        if total > MOST_BYTES:
            raise NotOurs(f"those files come to more than {MOST_BYTES // (1024 * 1024)} MB, "
                          "too big to upload at once")
        got.append(picked)
    return got


async def pick(cfg, google, asked: str, whose: tuple[str, str] | None = None) -> Picked:
    """The file `asked` names, from Rouh's own places only. Raises `NotOurs` with why not."""
    asked = str(asked or "").strip()
    if not asked:
        raise NotOurs("upload needs file: a path in the workspace or the file store, a file's "
                      "id, or a Drive link")
    if asked.startswith("drive:") or "drive.google.com" in asked or "docs.google.com" in asked:
        fid = drive_id(asked)
        if not fid:
            raise NotOurs("that Drive link names no file")
        return await from_drive(google, fid)
    return await asyncio.to_thread(from_disk, cfg, asked, whose)
