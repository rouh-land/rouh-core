"""Built for you: the owner's monthly page of what Rouh built for them, and what they shared of it
(`rouh/builtforyou.py`; task 197, step 197-09, items 8 and 14).

The month itself is read from the gene log every time and is never kept here. What is kept is the
person's own: their edits to an entry's words before it goes public, and what they said yes to
sharing on rouh.land, so it is keyed by `org_id` and `user_id` and queried with both.
"""
from __future__ import annotations

from django.db import models


class BuiltMonth(models.Model):
    """One person's month on the Built for you page: their edits, and what they shared of it."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: "2026-11", on the person's own clock.
    month = models.TextField()
    #: {"<entry id>": {"words": "...", "built": "..."}}: the person's own words in place of Rouh's.
    edits = models.JSONField(default=dict, blank=True)
    #: The entry ids public on rouh.land now, as last sent with the person's yes.
    shared = models.JSONField(default=list, blank=True)
    #: "" never shared, "shared" public now, "down" taken down again.
    state = models.TextField(blank=True, default="")
    shared_at = models.FloatField(null=True, blank=True)
    shared_by = models.TextField(blank=True, default="")
    #: The month's public address on rouh.land, as rouh.land answered it.
    page = models.TextField(blank=True, default="")
    updated_at = models.FloatField()

    class Meta:
        db_table = "built_months"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "month"], name="built_month_one")]
