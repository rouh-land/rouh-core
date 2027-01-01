"""Labels, and the bin: what a person calls a label, putting one on a message or a thread and taking
it off, which is also how mail is marked read and archived. It is one part of `Gmail` (`gmail.py`).
"""
from __future__ import annotations

import urllib.parse


#: Gmail's own names for the states a person talks about, so "mark it read"
#: does not need a lookup. Anything else a person names is a label they made,
#: and `Gmail.label_ids` finds or creates it.
SYSTEM_LABELS = {
    "unread": "UNREAD", "read": "UNREAD", "starred": "STARRED", "important": "IMPORTANT",
    "inbox": "INBOX", "spam": "SPAM", "trash": "TRASH",
}


class GmailLabels:
    """The part of `Gmail` that files mail: labels, the archive and the bin."""

    async def labels(self) -> list[dict]:
        """Every label in the mailbox: its id and the name a person sees."""
        body = await self._clients.call(self._who, "GET", self._url("/labels"))
        return [{"id": one.get("id") or "", "name": one.get("name") or ""}
                for one in (body.get("labels") or [])]

    async def label_ids(self, names, *, make_missing: bool = False) -> tuple[dict, list[str]]:
        """Turn what a person called a label into what Gmail calls it.

        Returns `{the name they said: the id Gmail uses}` for the ones that
        resolved, and the list of names that did not. A person says "mark it
        important" and "file it under Travel" in the same breath, and only one
        of those is a label Gmail ships with, so both routes are here; keeping
        the name beside the id is what lets the confirmation say the word they
        used rather than `Label_7`.
        """
        wanted = [str(n).strip() for n in (names or ()) if str(n).strip()]
        if not wanted:
            return {}, []
        known = await self.labels()
        by_name = {one["name"].lower(): one["id"] for one in known}
        by_id = {one["id"] for one in known}
        found: dict = {}
        missing: list[str] = []
        for name in wanted:
            if name in by_id:
                found[name] = name
            elif name.lower() in SYSTEM_LABELS and SYSTEM_LABELS[name.lower()] in by_id:
                found[name] = SYSTEM_LABELS[name.lower()]
            elif name.lower() in by_name:
                found[name] = by_name[name.lower()]
            elif name.upper() in by_id:
                found[name] = name.upper()
            elif make_missing:
                made = await self._clients.call(
                    self._who, "POST", self._url("/labels"),
                    json_body={"name": name, "labelListVisibility": "labelShow",
                               "messageListVisibility": "show"})
                if made.get("id"):
                    found[name] = made["id"]
                else:
                    missing.append(name)
            else:
                missing.append(name)
        return found, missing

    async def modify(self, message_id: str, *, add=(), remove=()) -> dict:
        """Add and remove labels on one message. Reading and archiving are both this.

        Read is the absence of `UNREAD`, and archived is the absence of
        `INBOX`, which is why one method covers marking, labelling and
        archiving rather than three.
        """
        body = await self._clients.call(
            self._who, "POST",
            self._url(f"/messages/{urllib.parse.quote(message_id)}/modify"),
            json_body={"addLabelIds": list(add), "removeLabelIds": list(remove)})
        return {"id": body.get("id") or message_id,
                "labels": list(body.get("labelIds") or [])}

    async def modify_thread(self, thread_id: str, *, add=(), remove=()) -> dict:
        """Add and remove labels on every message of a thread, the way Gmail's
        own Archive does to a conversation."""
        body = await self._clients.call(
            self._who, "POST",
            self._url(f"/threads/{urllib.parse.quote(thread_id)}/modify"),
            json_body={"addLabelIds": list(add), "removeLabelIds": list(remove)})
        return {"id": body.get("id") or thread_id}

    async def trash(self, message_id: str) -> dict:
        """Into the bin, where Gmail keeps it for thirty days. Never deleted outright."""
        body = await self._clients.call(
            self._who, "POST",
            self._url(f"/messages/{urllib.parse.quote(message_id)}/trash"))
        return {"id": body.get("id") or message_id,
                "labels": list(body.get("labelIds") or [])}

    async def untrash(self, message_id: str) -> dict:
        """Out of the bin again: the undo of `trash` (What Rouh did, `rouh/unrestricted.py`)."""
        body = await self._clients.call(
            self._who, "POST",
            self._url(f"/messages/{urllib.parse.quote(message_id)}/untrash"))
        return {"id": body.get("id") or message_id,
                "labels": list(body.get("labelIds") or [])}
