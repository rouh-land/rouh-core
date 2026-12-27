"""Who can see what is in Drive: a file's permissions, sharing it with a person or by its link and
taking that away, and a shared drive made and its members. It is one part of `Drive` (`drive.py`),
which holds the account. The roles, the words for them, and why somebody could not be put in a shared
drive are here too.
"""
from __future__ import annotations

import asyncio
import urllib.parse
import uuid

from ..google_oauth import DRIVE_SCOPE
from .common import CannotDoThat, GoogleSaidNo, SeveralOfThose
from .drive_reading import _kind, _pick_one


class DriveSharing:
    """The part of `Drive` that says and changes who can open what."""

    # --- who can see it ------------------------------------------------------
    #
    # Sharing is its own resource in Drive - a file has a list of permissions
    # hanging off it - and every call below needs the whole `drive` scope.
    # `drive.file` and `drive.readonly` can read and write a file and still not
    # touch who it is shared with, so `needs_scope` is on every one of them and
    # the refusal happens before the request rather than as a 403 in the middle
    # of a spoken turn.

    async def permissions(self, file_id: str) -> list[dict]:
        """Who can open this file, and what each of them may do with it."""
        body = await self._clients.call(
            self._who, "GET",
            self._url("/files/" + urllib.parse.quote(file_id) + "/permissions"),
            params={"fields": PERMISSION_FIELDS, "pageSize": 100, **self.SHARED},
            needs_scope=DRIVE_SCOPE)
        return [_a_permission(one) for one in (body.get("permissions") or [])]

    async def owned_and_shared(self, most: int = 1000) -> list[dict]:
        """The person's own files that somebody besides them can open, with who: up to `most`,
        newest change first (Your files open to anyone, `rouh/open_files.py`). Read only."""
        out: list[dict] = []
        token = ""
        while len(out) < most:
            params = {
                "q": "'me' in owners and trashed = false",
                "pageSize": min(1000, most - len(out)),
                "orderBy": "modifiedTime desc",
                "fields": "nextPageToken,files(id,name,mimeType,modifiedTime,webViewLink,shared,"
                          + PERMISSION_FIELDS + ")",
            }
            if token:
                params["pageToken"] = token
            body = await self._clients.call(self._who, "GET", self._url("/files"), params=params,
                                            needs_scope=DRIVE_SCOPE)
            for one in body.get("files") or []:
                held = [_a_permission(p) for p in (one.get("permissions") or []) if p.get("role") != "owner"]
                if not held:
                    continue
                out.append({"id": one.get("id") or "", "name": one.get("name") or "",
                            "type": _kind(one.get("mimeType") or ""),
                            "modified": one.get("modifiedTime") or "",
                            "link": one.get("webViewLink") or "", "permissions": held})
            token = body.get("nextPageToken") or ""
            if not token:
                break
        return out[:most]

    async def share_with_link(self, file_id: str, role: str = "reader") -> dict:
        """Anyone who has the URL can open it, with no sign-in and no invitation.

        This is the one that cannot be half-done: from here on the link is the
        permission, so whoever it is forwarded to has it too. The tool above
        says that out loud before it calls this.
        """
        role = _a_role(role)
        made = await self._clients.call(
            self._who, "POST",
            self._url("/files/" + urllib.parse.quote(file_id) + "/permissions"),
            params={"fields": PERMISSION_FIELDS_ONE, **self.SHARED},
            json_body={"type": "anyone", "role": role},
            needs_scope=DRIVE_SCOPE)
        about = await self.metadata(file_id)
        return {"id": file_id, "name": about["name"], "link": about["link"],
                "role": role, "permission_id": made.get("id") or ""}

    async def share_with_person(self, file_id: str, email: str, role: str = "reader",
                                *, notify: bool = True, message: str = "",
                                expires: str = "") -> dict:
        """Give one named address access, by their Google account.

        `notify` is Google's own invitation mail, sent from the person's own
        account. Off, the access is granted silently and whoever it is has to
        be told some other way - which is what Rouh is usually about to do
        itself, in a message of its own.
        """
        role = _a_role(role)
        address = (email or "").strip()
        if not address or "@" not in address:
            raise GoogleSaidNo(f"{email!r} is not an email address to share with.")
        params = {"fields": PERMISSION_FIELDS_ONE,
                  "sendNotificationEmail": "true" if notify else "false",
                  **self.SHARED}
        if notify and message:
            params["emailMessage"] = message
        made = await self._clients.call(
            self._who, "POST",
            self._url("/files/" + urllib.parse.quote(file_id) + "/permissions"),
            params=params,
            json_body={"type": "user", "role": role, "emailAddress": address,
                       **({"expirationTime": expires} if expires else {})},
            needs_scope=DRIVE_SCOPE)
        # No metadata lookup here, unlike `share_with_link`: sharing with five
        # people would be five round trips for the same answer, and the caller
        # that wants the link asks for it once when it is finished.
        return {"id": file_id, "email": address, "role": role,
                "notified": bool(notify), "permission_id": made.get("id") or "",
                "until": made.get("expirationTime") or expires or ""}

    async def remove_permission(self, file_id: str, permission_id: str) -> None:
        """Take one permission off a file: one person, group, company or the link (Taken off your
        files, `rouh/take_off.py`). The owner's is never asked for here."""
        await self._clients.call(
            self._who, "DELETE",
            self._url("/files/" + urllib.parse.quote(file_id) + "/permissions/"
                      + urllib.parse.quote(permission_id)),
            params=dict(self.SHARED), needs_scope=DRIVE_SCOPE)

    async def stop_link_sharing(self, file_id: str) -> dict:
        """Private again: take away the anyone-with-the-link permission.

        Only that one. The people who were named on the file keep their access,
        because "stop the link working" and "throw everybody off it" are
        different instructions and only one of them was given.
        """
        held = await self.permissions(file_id)
        taken = [one for one in held if one["kind"] == "anyone"]
        for one in taken:
            await self._clients.call(
                self._who, "DELETE",
                self._url("/files/" + urllib.parse.quote(file_id) + "/permissions/"
                          + urllib.parse.quote(one["id"])),
                params=dict(self.SHARED), needs_scope=DRIVE_SCOPE)
        about = await self.metadata(file_id)
        return {"id": file_id, "name": about["name"], "link": about["link"],
                "removed": len(taken)}

    # --- making a shared drive, and who is in it -------------------------------
    #
    # A shared drive's members are permissions on the drive's own id, which is
    # also the id of its root folder, so the same permissions resource as a
    # file's answers for it, with `supportsAllDrives`. What differs is the
    # roles: a shared drive's Manager is Drive's `organizer`, and the other
    # four are `DRIVE_MEMBER_ROLES`. Every one of these needs the whole
    # `drive` scope, which Rouh has always asked for (`google_oauth.SCOPES`).

    async def create_shared_drive(self, name: str) -> dict:
        """Make a shared drive. Whoever this connection is becomes its first Manager.

        Google makes one per `requestId`, so a request that is sent twice -
        a retry after a timeout - makes one drive rather than two. A drive of
        the very same name that this account can already see is not made
        again: two drives called Legal is the mistake worth refusing, and the
        answer says it was already there (`made` is False).
        """
        wanted = " ".join((name or "").split())
        if not wanted:
            raise CannotDoThat("Say what to call the shared drive.")
        if len(wanted) > 100:
            raise CannotDoThat("A shared drive's name is 100 characters at most.")
        every = await self.shared_drives()
        held = [one for one in every if one["name"].lower() == wanted.lower()]
        if len(held) == 1:
            return dict(held[0], made=False)
        if held:
            raise SeveralOfThose(
                _pick_one(wanted, held, "shared drive", "that this account can see"))
        made = await self._clients.call(
            self._who, "POST", self._url("/drives"),
            params={"requestId": uuid.uuid4().hex, "fields": "id,name"},
            json_body={"name": wanted},
            needs_scope=DRIVE_SCOPE, without_it=CANNOT_MAKE_A_SHARED_DRIVE)
        if not made.get("id"):
            raise GoogleSaidNo("Google did not say which drive it made.")
        return {"id": made["id"], "name": made.get("name") or wanted, "made": True}

    async def drive_members(self, drive_id: str) -> list[dict]:
        """Who is in a shared drive, and as what (`_a_permission`, with `role` Drive's own)."""
        await self._settles(drive_id)
        return await self.permissions(drive_id)

    async def _settles(self, drive_id: str) -> None:
        """Wait the moment a just-made shared drive takes to answer for its members.

        Drive can answer "not found" for a second or two after `drives.create`
        has said yes. Three looks, a second apart; after that a refusal is a
        real one and is left to the call that follows.
        """
        for wait in (1.0, 2.0, 0.0):
            try:
                await self._clients.call(
                    self._who, "GET", self._url("/drives/" + urllib.parse.quote(drive_id)),
                    params={"fields": "id"}, needs_scope=DRIVE_SCOPE)
                return
            except GoogleSaidNo as exc:
                if exc.status != 404 or not wait:
                    return
                await asyncio.sleep(wait)

    async def add_drive_member(self, drive_id: str, email: str, role: str = "organizer", *,
                               notify: bool = True, held: list[dict] | None = None) -> dict:
        """Put one person in a shared drive as `role`, or change the role they have.

        Someone already in it at that role is left alone (`did` "already");
        someone in it at another is moved to this one (`did` "changed"),
        because "make Sam a Manager" about somebody who is a Viewer means
        that; anybody else is added (`did` "added"), with Google's own
        invitation mail when `notify`. `held` is the drive's members already
        read, so adding four people reads them once.

        A refusal is raised as `MemberRefused`, with a sentence that says what
        stood in the way - mostly the organisation's own sharing rules, which
        nothing here can or should get round.
        """
        role = drive_role(role)
        address = (email or "").strip()
        if not address or "@" not in address or " " in address:
            raise MemberRefused(f"{email!r} is not an email address.")
        if held is None:
            held = await self.drive_members(drive_id)
        there = next((one for one in held
                      if (one.get("email") or "").lower() == address.lower()), None)
        try:
            if there is not None and there["role"] == role:
                return {"email": address, "role": role, "did": "already",
                        "permission_id": there["id"]}
            if there is not None:
                await self._clients.call(
                    self._who, "PATCH",
                    self._url("/files/" + urllib.parse.quote(drive_id) + "/permissions/"
                              + urllib.parse.quote(there["id"])),
                    params={"fields": PERMISSION_FIELDS_ONE, **self.SHARED},
                    json_body={"role": role}, needs_scope=DRIVE_SCOPE)
                return {"email": address, "role": role, "did": "changed", "was": there["role"],
                        "permission_id": there["id"]}
            made = await self._clients.call(
                self._who, "POST",
                self._url("/files/" + urllib.parse.quote(drive_id) + "/permissions"),
                params={"fields": PERMISSION_FIELDS_ONE,
                        "sendNotificationEmail": "true" if notify else "false", **self.SHARED},
                json_body={"type": "user", "role": role, "emailAddress": address},
                needs_scope=DRIVE_SCOPE)
        except GoogleSaidNo as exc:
            raise MemberRefused(member_refusal(address, exc)) from None
        return {"email": address, "role": role, "did": "added", "notified": bool(notify),
                "permission_id": made.get("id") or ""}


#: What Drive is asked to say back about a permission. `displayName` is only
#: there for a person Google can name; the link permission has none, which is
#: why `_a_permission` falls back to the kind of thing it is.
PERMISSION_FIELDS = ("permissions(id,type,role,emailAddress,displayName,domain,"
                     "allowFileDiscovery,expirationTime)")
PERMISSION_FIELDS_ONE = "id,type,role,emailAddress,displayName,domain,expirationTime"

#: The three things somebody can be allowed to do, and the words for them.
#: Drive has others - owner, organizer - which are read back but never handed
#: out from here, because giving a file away is not a thing to do by voice.
ROLES = ("reader", "commenter", "writer")
ROLE_WORDS = {"reader": "read", "commenter": "comment on", "writer": "edit",
              "owner": "own", "fileOrganizer": "organise", "organizer": "organise"}


#: A shared drive's roles, by the words Google Drive's own screen uses for
#: them, and Drive's name for each. Manager is the one that can add and take
#: people off, change the drive's settings and delete it.
DRIVE_MEMBER_ROLES = {"manager": "organizer", "content manager": "fileOrganizer",
                      "contributor": "writer", "commenter": "commenter", "viewer": "reader"}
DRIVE_ROLE_WORDS = {drive: words for words, drive in DRIVE_MEMBER_ROLES.items()}

#: Said when Google will not make a shared drive for this account. Both
#: reasons it gives are a grant or a rule, never a fault in the request.
CANNOT_MAKE_A_SHARED_DRIVE = (
    "Google would not make a shared drive for this account. Either the Google connection "
    "was not given full Drive access - open Settings and press Connect Google to grant "
    "it - or the organisation does not let this account create shared drives, which a "
    "Google Workspace administrator changes in the Admin console under Apps, Google "
    "Workspace, Drive and Docs, Sharing settings, Shared drive creation. An account that "
    "is not part of a Google Workspace cannot have shared drives at all.")


class MemberRefused(RuntimeError):
    """One person could not be put in a shared drive. The words are said as they are."""


def drive_role(role: str) -> str:
    """Drive's own name for a shared drive role said in any of its words, or a refusal."""
    wanted = " ".join((role or "manager").replace("_", " ").split()).lower()
    if wanted in DRIVE_MEMBER_ROLES:
        return DRIVE_MEMBER_ROLES[wanted]
    if wanted in {one.lower() for one in DRIVE_ROLE_WORDS}:
        return next(one for one in DRIVE_ROLE_WORDS if one.lower() == wanted)
    if wanted in ("admin", "administrator", "owner", "organiser"):
        return "organizer"
    if wanted in ("editor", "edit"):
        return "writer"
    if wanted in ("reader", "read"):
        return "reader"
    raise MemberRefused(f"{role!r} is not a role on a shared drive. It is Manager, Content "
                        "manager, Contributor, Commenter or Viewer.")


#: Google's reasons for keeping somebody out of a shared drive that are the
#: organisation's own sharing rules rather than anything wrong with the ask.
OUTSIDE_NOT_ALLOWED = {"teamDriveDomainUsersOnlyRestriction", "domainUsersOnlyRestriction",
                       "shareOutNotPermitted", "shareInNotPermitted",
                       "teamDriveTeamMembersOnlyRestriction", "publishOutNotPermitted",
                       "sharingOutsideDomainNotPermitted"}


def member_refusal(address: str, exc: GoogleSaidNo) -> str:
    """Why `address` could not be put in a shared drive, as somebody can act on it."""
    reason = getattr(exc, "reason", "") or ""
    said = str(exc).rstrip(".")
    if reason in OUTSIDE_NOT_ALLOWED:
        return (f"{address} was not added: the organisation's Google Workspace rules do not "
                "let this shared drive have people from outside the organisation (Google "
                f"said: {said}). A Workspace administrator can allow it in the Admin "
                "console under Apps, Google Workspace, Drive and Docs, Sharing settings; "
                "a Manager can then turn on the drive's own setting that lets people "
                "outside the organisation in.")
    if reason in ("cannotShareTeamDriveWithNonGoogleAccounts", "invalidSharingRequest"):
        return (f"{address} was not added: it is not a Google account, and a shared drive "
                f"takes only Google accounts (Google said: {said}). They can make one for "
                "that address at accounts.google.com, or be added by a Google address of "
                "theirs.")
    if reason in ("insufficientFilePermissions", "insufficientPermissions") or exc.status == 403:
        return (f"{address} was not added: Google refused it (Google said: {said}). Only a "
                "Manager of a shared drive can add people to it, and the organisation's "
                "sharing rules can stop it too.")
    return f"{address} was not added: {said}."


def _a_role(role: str) -> str:
    """One of the three roles, or a refusal that lists them."""
    wanted = (role or "reader").strip().lower()
    if wanted not in ROLES:
        raise GoogleSaidNo(
            f"{role!r} is not a level of access I can give. It is reader, "
            f"commenter or writer.")
    return wanted


def can(role: str) -> str:
    """What holding a role lets somebody do, as a person would say it."""
    return ROLE_WORDS.get((role or "").lower(), role or "open")


def _a_permission(one: dict) -> dict:
    """One row of "who can see this", named the way a person names people."""
    kind = one.get("type") or ""
    email = one.get("emailAddress") or ""
    if kind == "anyone":
        who = "anyone with the link"
    elif kind == "domain":
        who = "everybody at " + (one.get("domain") or "that domain")
    else:
        who = one.get("displayName") or email or kind or "somebody"
    return {"id": one.get("id") or "", "who": who, "kind": kind,
            "role": one.get("role") or "", "email": email,
            "discoverable": bool(one.get("allowFileDiscovery")),
            "domain": (one.get("domain") or "").lower(),
            "until": one.get("expirationTime") or ""}
