"""What each person has set for themselves, and how often each row of the navigation is pressed
(`rouh/settings.py`, `rouh/navtaps.py`).
"""
from django.db import models


# --- what each person has set for themselves (`rouh/settings.py`) -----------


class UserSetting(models.Model):
    pk = models.CompositePrimaryKey("user_id", "name")
    user_id = models.TextField()
    org_id = models.TextField()
    name = models.TextField()
    #: JSON.
    value = models.TextField()
    updated_at = models.FloatField()

    class Meta:
        db_table = "user_settings"
        indexes = [models.Index(fields=["org_id", "user_id"], name="user_settings_org")]


# --- how often each row of the navigation is pressed (`rouh/navtaps.py`) ---


class NavTap(models.Model):
    """One press of one row of the sidebar's navigation, for Settings, Stats.

    Petar, 10 October 2026 (fr_e82bf294e064): "I see navigation tap counts ... for
    total for 30 days rolling back." A row is who pressed what, and when.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    #: The row's key in `navtaps.ITEMS`: "tasks", "runs", "rouh", ..., or a group box's,
    #: "group:work" (since 12 October 2026, fr_0ef0ca151b48).
    item = models.TextField()
    #: The page load it was pressed in, an id the page made, so the flow can follow one
    #: journey at a time; empty for presses from before it was sent.
    visit = models.TextField(blank=True, default="")
    at = models.FloatField()

    class Meta:
        db_table = "nav_taps"
        indexes = [models.Index(fields=["org_id", "user_id", "at"], name="nav_taps_whose")]
