"""Notifications: on the screen first, then on the phone (`rouh/notices.py`)."""
from django.db import models
from django.db.models import Q


class Notice(models.Model):
    """One notification for a person: it drops in at the top of their screen first, and goes to
    their phone only if it is left there (`rouh/notices.py`).

    Petar, 10 October 2026 (fr_8f09d161935f): "you first give me a notification, and I can look
    at it and dismiss it. If not, I also get a Telegram notification." So a row is what was
    said, where it leads, where it stands on the screen, and what became of its phone copy.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    #: The sender's own name for it, so the same thing is never said twice ("job:<id>:<what>"),
    #: or "" for a note that is never repeated.
    key = models.TextField(blank=True, default="")
    #: What kind of thing said it: "job", "reminder", "decision", "mail", "brief", "meeting",
    #: "conflict", "browser", "rouh". Its icon on the screen, and nothing else.
    kind = models.TextField(blank=True, default="")
    title = models.TextField()
    #: What it says in short: the overview the stack, the column and an unopened row show.
    body = models.TextField(blank=True, default="")
    #: Everything under the overview, or "" for a notice that is its body alone. A finished job's
    #: whole result is one notice: the overview first, its details under it (26 November 2026),
    #: and the chat it leads to keeps the two together as one message (`assistant_job._keep`).
    details = models.TextField(blank=True, default="")
    #: Where swiping it right goes: an address in Rouh ("/run/<id>"), or a whole URL elsewhere.
    link = models.TextField(blank=True, default="")
    #: What that is, in a few words: "Open the run".
    link_label = models.TextField(blank=True, default="")
    #: Every place it leads, each a button of its own beside the rest, as
    #: `[{"to", "label", "href", "title"}]`, or [] for a notice with `link` alone. A finished
    #: run connected to a task has its run, chat, task and page here (`run_report.destinations`).
    links = models.JSONField(blank=True, default=list)
    #: The decision it asks, drawn inside it when it is opened (`decisions`), or None.
    decision_id = models.BigIntegerField(null=True, blank=True)
    #: The commit a finished run put live, seven characters of it, or "". A page served before
    #: that deploy offers its Reload on this notice rather than in one of its own (`notices.js`).
    deployed = models.TextField(blank=True, default="")
    #: new (on the screen), later (put away, still to read), read, or dismissed.
    state = models.TextField(default="new")
    #: The words its Telegram copy is sent in, or "" when it never goes to the phone.
    phone_text = models.TextField(blank=True, default="")
    #: "" (nothing to send), due, sending, sent, skipped (not needed or no bot), or failed.
    phone = models.TextField(blank=True, default="")
    created_at = models.FloatField()
    #: When a screen first drew it with the page in front of the person.
    seen_at = models.FloatField(null=True, blank=True)
    handled_at = models.FloatField(null=True, blank=True)
    phoned_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "notices"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "key"],
                                               condition=~models.Q(key=""),
                                               name="notices_said_once")]
        indexes = [models.Index(fields=["org_id", "user_id", "created_at"], name="notices_whose"),
                   models.Index(fields=["phone", "state"], name="notices_phone_due")]
