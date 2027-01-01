"""The Google Drive tool that uploads what is on this machine's disk: one file, or a whole folder with its shape kept.

`GoogleDriveUploadTools` is one of the parts `GoogleDriveTools` (`google_drive.py`) is made of, which declares the
tool. The plain functions it reads the disk with are at the end: the copy a job's file is staged in, what must never
go to Drive, and the scan of a folder.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import os
import shutil


class GoogleDriveUploadTools:
    """Files and folders off this machine's disk into Drive."""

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
