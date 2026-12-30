"""The Live browser's saved logins (`rouh/browsing.py`)."""
from django.db import models


class BrowserLogins(models.Model):
    """One person's logins in the browser Rouh drives for them.

    The browser's cookies and local storage (Playwright's storage state),
    sealed with `encryption.SecretBox` like every other credential Rouh holds
    on somebody's behalf. `sites` is how many sites have cookies in it, for
    saying so without opening it.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    state_sealed = models.TextField()
    sites = models.IntegerField(default=0)
    saved_at = models.FloatField()

    class Meta:
        db_table = "browser_logins"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id"],
                                               name="browser_logins_one")]
