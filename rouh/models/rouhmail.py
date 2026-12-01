"""This Rouh's own email address on rouhmail.com, and the mail in it (`rouh/rouhmail.py`).

Petar, 1 December 2026: "we are going with @rouhmail.com - build that". rouh.land gives every Connected
Rouh an address from its own name and keeps a message only until the Rouh takes it; the Rouh keeps its
mail here, in its own database. Every row names the organisation, and the owner it belongs to
(`AGENTS.md`, "Whose data is it").
"""
from django.db import models


class RouhMailbox(models.Model):
    """The address and how it stands, as rouh.land last said: one row for the organisation's Rouh."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField(blank=True, default="")
    #: "" until asked; "off" while rouh.land's service is off; "ready" once it has an address;
    #: "trouble" when rouh.land could not be reached or refused (`said` says why).
    state = models.TextField(blank=True, default="")
    address = models.TextField(blank=True, default="")
    #: rouh.land's standing for it: active, paused (sending) or cut (the kill switch).
    standing = models.TextField(blank=True, default="")
    said = models.TextField(blank=True, default="")
    sending = models.BooleanField(default=False)
    send_new = models.BooleanField(default=False)
    cap = models.IntegerField(default=0)
    sent_today = models.IntegerField(default=0)
    hold_days = models.IntegerField(default=0)
    #: The nudge rouh.land sends when mail waits is checked against this hash; the token itself is sent
    #: to rouh.land only and never kept here.
    wake_hash = models.TextField(blank=True, default="")
    asked_at = models.FloatField(default=0)
    took_at = models.FloatField(default=0)
    trouble_at = models.FloatField(default=0)

    class Meta:
        db_table = "rouhmail_boxes"
        constraints = [models.UniqueConstraint(fields=["org_id"], name="rouhmail_boxes_one")]


class RouhMailMessage(models.Model):
    """One message to or from the address. In: taken from rouh.land, whole (`raw`); out: a reply, its
    words and how it went."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: "in" or "out".
    direction = models.TextField()
    #: rouh.land's id: the held message's for "in" (so it is taken once), the sent one's for "out".
    remote_id = models.TextField(blank=True, default="")
    message_id = models.TextField(blank=True, default="")
    in_reply_to = models.TextField(blank=True, default="")
    references = models.TextField(blank=True, default="")
    from_addr = models.TextField(blank=True, default="")
    from_name = models.TextField(blank=True, default="")
    to_addr = models.TextField(blank=True, default="")
    subject = models.TextField(blank=True, default="")
    #: The words, as plain text (made from the HTML part when there is no plain one).
    text = models.TextField(blank=True, default="")
    #: Attachments: [{"name", "type", "size"}]; their bytes are in `raw`.
    files = models.JSONField(default=list, blank=True)
    raw = models.BinaryField(null=True, blank=True)
    size = models.IntegerField(default=0)
    #: The sender's own domain confirmed it was theirs (rouh.land's check): a reply can go to them.
    verified = models.BooleanField(default=False)
    sent_at = models.FloatField(default=0)
    made_at = models.FloatField(default=0)
    read_at = models.FloatField(default=0)
    #: For "out": queued, sent, failed or refused, and why.
    state = models.TextField(blank=True, default="")
    why = models.TextField(blank=True, default="")

    class Meta:
        db_table = "rouhmail_messages"
        indexes = [models.Index(fields=["org_id", "user_id", "made_at"], name="rouhmail_messages_when")]
        constraints = [models.UniqueConstraint(fields=["org_id", "direction", "remote_id"],
                                               name="rouhmail_messages_once")]
