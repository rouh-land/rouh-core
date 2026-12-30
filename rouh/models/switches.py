"""Each feature's on/off switch (`rouh/switches.py`)."""
from django.db import models


class FeatureSwitch(models.Model):
    """One feature's on/off switch (`rouh/switches.py`), the organisation's.

    A switch nobody has written is on: a row is made when a feature registers its switch or
    when somebody turns it off, which is what Reject and undo does first.
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    name = models.TextField()
    title = models.TextField(blank=True, default="")
    on = models.BooleanField(default=True)
    #: The nightly feature run's night that made it, when one did.
    night_id = models.BigIntegerField(null=True, blank=True)
    changed_by = models.TextField(blank=True, default="")
    updated_at = models.FloatField()

    class Meta:
        db_table = "feature_switches"
        constraints = [models.UniqueConstraint(fields=["org_id", "name"],
                                               name="feature_switch_one")]
