"""What the person did with no connection, carried out once (`rouh/offline.py`)."""
from django.db import models


class OfflineAction(models.Model):
    """One thing the person did on a device with no connection, sent when it came back.

    Petar, 12 October 2026 (card 1457, "Rouh offline, on laptop and phone"): act now, have it
    carried out later. Each device keeps an outbox of what was done offline - a decision
    answered, a reply written, a page edited, a note recorded - and sends it when it reconnects.
    This is the one outbox on the server: a row per action, under the id the device gave it, so
    an action is carried out exactly once whichever device sends it and however often.
    `base` is the version of what it acted on, so an action whose subject moved meanwhile is
    turned into a decision instead of being carried out over the newer version.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    #: The id the device gave it when it was made, unique for the person.
    action_id = models.TextField()
    #: Which device made it, and what kind of device: "laptop" or "phone".
    device_id = models.TextField(blank=True, default="")
    device_name = models.TextField(blank=True, default="")
    device_kind = models.TextField(blank=True, default="")
    #: "decision", "reply", "draft", "page", "reminder", "task" or "note" (`offline.KINDS`).
    kind = models.TextField()
    payload = models.JSONField(default=dict)
    #: The version of what it acted on, as the device had it.
    base = models.JSONField(default=dict)
    #: When it was done on the device, by the device's clock, and when it reached the server.
    made_at = models.FloatField()
    received_at = models.FloatField()
    #: received, running, done, clash, held, failed or dropped (`offline.STATUSES`).
    status = models.TextField(default="received")
    #: What became of it, in a sentence the device shows.
    result = models.TextField(blank=True, default="")
    #: What it made: a draft's id, a decision's id, a task's number, and for a clash both sides.
    outcome = models.JSONField(default=dict)
    done_at = models.FloatField(null=True, blank=True)
    updated_at = models.FloatField()

    class Meta:
        db_table = "offline_actions"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "action_id"],
                                               name="offline_actions_once")]
        indexes = [models.Index(fields=["org_id", "user_id", "updated_at"], name="offline_actions_whose"),
                   models.Index(fields=["org_id", "user_id", "status"], name="offline_actions_state")]
