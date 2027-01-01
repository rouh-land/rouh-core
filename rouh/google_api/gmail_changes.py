"""Keeping up with the mailbox: being told about new mail, what changed since a history id, and the
whole mailbox as Synapse keeps a copy of it. It is one part of `Gmail` (`gmail.py`).
"""
from __future__ import annotations

import urllib.parse

from .common import GoogleSaidNo


class GmailChanges:
    """The part of `Gmail` that says what changed."""

    # --- being told about new mail (`rouh/mail_alerts.py`) --------------------

    async def watch(self, topic: str, labels=("INBOX",)) -> dict:
        """Ask Gmail to tell a Pub/Sub topic whenever these labels change.

        Gmail keeps a watch for seven days and asks for it to be made again
        once a day; making it again replaces the one before, so renewing is
        this same call. Nothing is read or changed in the mailbox. What comes
        back is the history id the mailbox is at now, which is where reading
        new mail starts, and when the watch runs out, in seconds.
        """
        body = await self._clients.call(
            self._who, "POST", self._url("/watch"),
            json_body={"topicName": topic, "labelIds": list(labels),
                       "labelFilterBehavior": "include"})
        try:
            expires = int(body.get("expiration") or 0) / 1000.0
        except (TypeError, ValueError):
            expires = 0.0
        return {"history_id": str(body.get("historyId") or ""), "expires_at": expires}

    async def stop(self) -> None:
        """Stop every watch on this mailbox, so Gmail tells nobody any more."""
        await self._clients.call(self._who, "POST", self._url("/stop"))

    async def profile(self) -> dict:
        """The mailbox's own address, and the history id it is at now."""
        body = await self._clients.call(self._who, "GET", self._url("/profile"))
        return {"email": body.get("emailAddress") or "",
                "history_id": str(body.get("historyId") or "")}

    async def added_since(self, history_id: str, *, label: str = "INBOX",
                          pages: int = 10, moved_in: bool = False) -> tuple[list[str], str]:
        """The messages added to a label since a history id, and where the mailbox is now.

        Oldest first, each once. A notification from Gmail says only that
        something changed and the history id it changed to; this is how the
        change is read. Raises `HistoryGone` when Gmail no longer keeps history
        that far back, which it answers with a 404: a watch that stopped for a
        week, or a history id from another mailbox.

        `moved_in` counts a message that was given the label later, too: mail
        that arrived in Spam, or under a filter's label, and was moved into the
        inbox afterwards is new mail there all the same. Without it only mail
        that arrived with the label is, and the owner's own email taken out of
        Spam on 10 December 2026 was never seen.
        """
        params = {"startHistoryId": history_id,
                  "historyTypes": ["messageAdded", "labelAdded"] if moved_in else "messageAdded",
                  "labelId": label, "maxResults": 500}
        ids: list[str] = []
        latest = history_id
        for _ in range(max(1, pages)):
            try:
                body = await self._clients.call(self._who, "GET", self._url("/history"),
                                                params=params)
            except GoogleSaidNo as exc:
                if exc.status == 404:
                    raise HistoryGone(str(exc)) from None
                raise
            latest = str(body.get("historyId") or latest)
            for record in body.get("history") or []:
                for added in record.get("messagesAdded") or []:
                    found = (added.get("message") or {}).get("id")
                    if found and found not in ids:
                        ids.append(found)
                for added in (record.get("labelsAdded") or []) if moved_in else []:
                    found = (added.get("message") or {}).get("id")
                    if found and label in (added.get("labelIds") or []) and found not in ids:
                        ids.append(found)
            following = body.get("nextPageToken")
            if not following:
                break
            params["pageToken"] = following
        return ids, latest


    # --- the whole mailbox, as Synapse keeps a copy of it (`synapse/gmailsync.py`) ----------
    #
    # GET requests only, so a mailbox connected read-only (`inboxes.ReadOnlyClients`)
    # answers every one of them exactly as Rouh's own does.

    async def listing(self, *, page_token: str = "", query: str = "",
                      spam_and_trash: bool = True, size: int = 500) -> tuple[list[str], str]:
        """One page of the mailbox's message ids, newest first, and the next page's token
        ("" after the last). Spam and the Bin are in it unless asked not to be, which
        with no query is everything Gmail's `in:anywhere` finds, drafts included."""
        params: dict = {"maxResults": max(1, min(500, int(size)))}
        if spam_and_trash:
            params["includeSpamTrash"] = "true"
        if query:
            params["q"] = query
        if page_token:
            params["pageToken"] = page_token
        body = await self._clients.call(self._who, "GET", self._url("/messages"), params=params)
        return ([m["id"] for m in body.get("messages") or [] if m.get("id")],
                str(body.get("nextPageToken") or ""))

    async def draft_message_ids(self) -> set[str]:
        """The message id of every draft, which is not mail anybody sent or received yet."""
        out: set[str] = set()
        params: dict = {"maxResults": 500}
        while True:
            body = await self._clients.call(self._who, "GET", self._url("/drafts"), params=params)
            for one in body.get("drafts") or []:
                found = (one.get("message") or {}).get("id")
                if found:
                    out.add(found)
            following = body.get("nextPageToken")
            if not following:
                return out
            params["pageToken"] = following

    async def changes(self, history_id: str, *, page_token: str = "") -> dict:
        """One page of everything that changed since a history id: messages added and
        deleted, labels added and taken off, as Gmail's own records, with the history id
        the mailbox is at and the next page's token. `HistoryGone` on Gmail's 404."""
        params: dict = {"startHistoryId": history_id, "maxResults": 500}
        if page_token:
            params["pageToken"] = page_token
        try:
            body = await self._clients.call(self._who, "GET", self._url("/history"), params=params)
        except GoogleSaidNo as exc:
            if exc.status == 404:
                raise HistoryGone(str(exc)) from None
            raise
        return {"history": body.get("history") or [], "history_id": str(body.get("historyId") or ""),
                "next": str(body.get("nextPageToken") or "")}

    async def raw(self, message_id: str) -> dict:
        """One message whole, as the bytes it arrived as, with its labels, thread and
        Gmail's own time of arrival in milliseconds. `GoogleSaidNo` 404 when it is gone."""
        import base64

        body = await self._clients.call(
            self._who, "GET", self._url("/messages/" + urllib.parse.quote(message_id)),
            params={"format": "raw"}, seconds=90.0)
        try:
            internal = int(body.get("internalDate") or 0)
        except (TypeError, ValueError):
            internal = 0
        data = str(body.get("raw") or "")
        return {"id": str(body.get("id") or message_id), "thread_id": str(body.get("threadId") or ""),
                "labels": list(body.get("labelIds") or []), "internal_ms": internal,
                "raw": base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)) if data else b""}

    async def labels_now(self, message_id: str) -> list[str]:
        """A message's labels as they are now. `GoogleSaidNo` 404 when it is gone."""
        body = await self._clients.call(
            self._who, "GET", self._url("/messages/" + urllib.parse.quote(message_id)),
            params={"format": "minimal"})
        return list(body.get("labelIds") or [])


class HistoryGone(GoogleSaidNo):
    """Gmail no longer keeps the mailbox's history as far back as was asked."""
