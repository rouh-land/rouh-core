"""This Rouh's own email address on rouhmail.com, and the mail in it (`rouh/rouhmail.py`).

Petar, 1 December 2026: "we are going with @rouhmail.com - build that". rouh.land gives a Connected
Rouh the address its owner picks and keeps a message until the Rouh has it (30 days at most), and with the
upgrade then a copy locked with the Rouh's own key for 90 days more; the Rouh keeps its mail for good
here, in its own database. Every row names the organisation, and the owner it belongs to
(`AGENTS.md`, "Whose data is it").
"""
from django.db import models


class RouhMailbox(models.Model):
    """The address and how it stands, as rouh.land last said: one row for the organisation's Rouh."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField(blank=True, default="")
    #: "" until asked; "off" while rouh.land's service is off; "account" while this Rouh is in no
    #: rouh.land account, which an address needs; "choose" until its owner has
    #: picked the name; "ready" once it has an address;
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
    #: The mail recovery key (`rouh/rouhmail_key.py`), sealed with this Rouh's own key (`encryption`), and
    #: when its owner said they saved it somewhere else (0: not yet).
    mail_key = models.TextField(blank=True, default="")
    key_saved_at = models.FloatField(default=0)
    #: What rouh.land last said it keeps: how many days a locked copy stays (0 while free: none is made), how many there are, and how
    #: many this Rouh does not have, which open only with an earlier key (it was put back on a new machine).
    copy_days = models.IntegerField(default=0)
    copies = models.IntegerField(default=0)
    copies_earlier = models.IntegerField(default=0)
    #: Mail that waited too long and was deleted there: {"total", "newest": [{"id", "from", "subject",
    #: "received_at", "gone_at", "told", "why"}]}, never its words.
    missed = models.JSONField(default=dict, blank=True)
    #: Every address of this Rouh, the first one first, each as rouh.land said it: {"address", "standing", "awake"
    #: (on, receives, asleep), "said", "sending", "send_new", "cap", "sent_today", "next"}. One while Rouh Mail is
    #: free, up to five with the upgrade (Petar, 24 December 2026).
    addresses = models.JSONField(default=list, blank=True)
    #: The plan and its limits, as rouh.land said them (its `rouhmail/plan.py`, `said`). Nothing here is decided by
    #: this Rouh: rouh.land holds the limits, whatever is kept here.
    plan = models.JSONField(default=dict, blank=True)
    #: Whether this Rouh is in a rouh.land account, which an address needs, as rouh.land last said it: {"ok", "until"
    #: (the day the addresses sleep without one), "asleep"}. Empty from before 25 December 2026: nothing is wrong.
    account = models.JSONField(default=dict, blank=True, db_default={})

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
    #: The conversation it is in, in Rmail (`RmailThread`, `rouh/rmail.py`); 0 until it is filed there.
    thread_id = models.BigIntegerField(default=0, db_default=0)
    #: Hidden pictures in it that would have told its sender it was read. Rouh loads none of them.
    trackers = models.IntegerField(default=0, db_default=0)
    #: Came in while Rouh works through new mail here by itself, and not handed on yet (`rouh/rouhmail_cases.py`).
    #: False on everything from before, and on mail brought back, so neither is ever answered by itself.
    to_handle = models.BooleanField(default=False, db_default=False)

    class Meta:
        db_table = "rouhmail_messages"
        indexes = [models.Index(fields=["org_id", "user_id", "made_at"], name="rouhmail_messages_when"),
                   models.Index(fields=["org_id", "user_id", "thread_id"], name="rouhmail_messages_thread"),
                   models.Index(fields=["org_id", "message_id"], name="rouhmail_messages_mid")]
        constraints = [models.UniqueConstraint(fields=["org_id", "direction", "remote_id"],
                                               name="rouhmail_messages_once")]
