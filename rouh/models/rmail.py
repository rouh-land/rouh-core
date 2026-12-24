"""Rmail, the inbox of Rouh's own address: its conversations, who may write, and the files (`rouh/rmail.py`).

Petar, 24 December 2026: "we now need an inbox. please read what https://www.hey.com/ does and do that
setup." The messages themselves are `RouhMailMessage` (`rouh/models/rouhmail.py`); what is here says how
they are read. Every row names the organisation and the owner it belongs to (`AGENTS.md`, "Whose data is it").
"""
from django.db import models


class RmailSender(models.Model):
    """Somebody who wrote, and what the owner decided about them. The same address confirmed by its own
    domain and not confirmed are two senders, so a forged letter never comes in on a real person's yes."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    addr = models.TextField()
    confirmed = models.BooleanField(default=False)
    name = models.TextField(blank=True, default="")
    #: "" while they wait to be let in, then "yes" or "no".
    verdict = models.TextField(blank=True, default="")
    #: Where their mail goes once let in: inbox, reading or receipts.
    box = models.TextField(default="inbox")
    #: All their mail on one line of the Inbox or Receipts.
    bundled = models.BooleanField(default=False)
    #: A notice for each of their emails. Quiet unless the owner asks.
    notify = models.BooleanField(default=False)
    made_at = models.FloatField(default=0)
    decided_at = models.FloatField(default=0)

    class Meta:
        db_table = "rmail_senders"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "addr", "confirmed"], name="rmail_senders_once")]
        indexes = [models.Index(fields=["org_id", "user_id", "verdict", "made_at"], name="rmail_senders_verdict")]


class RmailThread(models.Model):
    """One conversation: where it is, whether it is new, and which pile it is in."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    sender = models.ForeignKey(RmailSender, on_delete=models.CASCADE, related_name="threads")
    subject = models.TextField(blank=True, default="")
    #: The owner's own name for it; nobody else sees it.
    title = models.TextField(blank=True, default="")
    #: Where it is now: people (its sender waits), out (kept out), inbox, reading or receipts.
    box = models.TextField(default="people")
    #: The owner moved this one by itself, so its sender's box no longer decides.
    moved = models.BooleanField(default=False)
    preview = models.TextField(blank=True, default="")
    count = models.IntegerField(default=0)
    files = models.IntegerField(default=0)
    trackers = models.IntegerField(default=0)
    last_at = models.FloatField(default=0)
    #: The last message in it is the owner's.
    answered = models.BooleanField(default=False)
    #: The owner's last reply in it did not go out; cleared by the next one.
    unsent = models.BooleanField(default=False)
    new = models.BooleanField(default=False)
    muted = models.BooleanField(default=False)
    #: "", later (to be answered) or aside (kept at hand), and since when.
    pile = models.TextField(blank=True, default="")
    pile_at = models.FloatField(default=0)
    #: When it comes back to the top of the Inbox; 0 for one that was not put off.
    back_at = models.FloatField(default=0)
    note = models.TextField(blank=True, default="")
    trashed_at = models.FloatField(default=0)
    #: One of a bundled sender's that stands behind the line of another.
    folded = models.BooleanField(default=False)

    class Meta:
        db_table = "rmail_threads"
        indexes = [models.Index(fields=["org_id", "user_id", "box", "last_at"], name="rmail_threads_box"),
                   models.Index(fields=["sender", "last_at"], name="rmail_threads_sender")]


class RmailFile(models.Model):
    """A file that came with a message; its bytes are in the message (`RouhMailMessage.raw`)."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    thread = models.ForeignKey(RmailThread, on_delete=models.CASCADE, related_name="attachments")
    message = models.ForeignKey("rouh.RouhMailMessage", on_delete=models.CASCADE, related_name="+")
    #: Which of the message's attachments it is, from 0.
    part = models.IntegerField(default=0)
    name = models.TextField(blank=True, default="")
    #: pictures, documents, sheets, calendar or other.
    kind = models.TextField(blank=True, default="other")
    size = models.IntegerField(default=0)
    at = models.FloatField(default=0)

    class Meta:
        db_table = "rmail_files"
        indexes = [models.Index(fields=["org_id", "user_id", "at"], name="rmail_files_when")]
