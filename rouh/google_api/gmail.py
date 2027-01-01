"""Gmail: reading, searching, labelling, drafting and sending mail.

This file is the door: the client itself and its address. Reading is `gmail_reading.py`, drafts are
`gmail_drafts.py`, sending and composing a message is `gmail_sending.py`, forwarding is
`gmail_forwarding.py`, labels and the bin are `gmail_labels.py`, new mail and what changed is
`gmail_changes.py`, and what is inside a message is read in `gmail_parts.py`; what the rest of Rouh
uses of theirs is importable from here. The signature put under what is written is `signature.py`.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..tenancy import Identity
from .gmail_changes import GmailChanges, HistoryGone
from .gmail_drafts import GmailDrafts
from .gmail_forwarding import GmailForwarding
from .gmail_labels import GmailLabels, SYSTEM_LABELS
from .gmail_parts import _attachments, _message_bodies
from .gmail_reading import GmailReading
from .gmail_sending import GmailSending

if TYPE_CHECKING:
    from .clients import GoogleClients


class Gmail(GmailReading, GmailDrafts, GmailSending, GmailForwarding, GmailLabels, GmailChanges):
    """The connected mailbox: reading it, and writing to it."""

    def __init__(self, clients: GoogleClients, who: Identity) -> None:
        self._clients = clients
        self._who = who

    def _url(self, path: str) -> str:
        return self._clients.base("gmail") + "/gmail/v1/users/me" + path
