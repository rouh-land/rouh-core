"""The outside services paid for again and again (`rouh/services.py`)."""
from django.db import models


class PaidService(models.Model):
    """One outside service paid for again and again: a subscription, a plan or a trial that
    turns into one (`rouh/services.py`, Anatomy, Money, Services).

    Petar, 15 October 2026: "Services are things we purchase and we need to track and maybe
    unsubscribe." Kept by hand on the Services page, so each renewal, trial's end and way out
    is in one place; it has nothing to do with the nightly feature run, which keeps its own
    sign-ups in its task's services.md. `amount` is what one `period` costs ("month", "year",
    "week" or "once"), None for not known; `state` is "active", "trial" or "cancelled".
    Nothing secret is kept: `account` names the login, never its password.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    name = models.TextField()
    what_for = models.TextField(blank=True, default="")
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.TextField(default="USD")
    period = models.TextField(default="month")
    renews_on = models.DateField(null=True, blank=True)
    trial_ends = models.DateField(null=True, blank=True)
    paid_with = models.TextField(blank=True, default="")
    account = models.TextField(blank=True, default="")
    cancel_how = models.TextField(blank=True, default="")
    state = models.TextField(default="active")
    created_at = models.FloatField()
    updated_at = models.FloatField()
    cancelled_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "paid_services"
        indexes = [models.Index(fields=["org_id", "user_id", "state"], name="paid_services_whose")]
