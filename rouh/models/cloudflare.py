"""The Cloudflare zones an organisation keeps an API token for (`rouh/cloudflare.py`)."""
from django.db import models


class CloudflareZone(models.Model):
    """One Cloudflare zone an organisation keeps an API token for (`rouh/cloudflare.py`).

    The token is typed into Settings, Cloudflare, checked with Cloudflare and sealed with
    `encryption.SecretBox`; only its last four characters, when it was saved and how its
    last check went are ever shown or said. Keyed and asked for by organisation.
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    #: The zone's domain name, lower case: "example.com".
    zone = models.TextField()
    #: Cloudflare's ids for the zone and its account, given or found by a check.
    zone_id = models.TextField(blank=True, default="")
    account_id = models.TextField(blank=True, default="")
    #: The zone's status at Cloudflare when last checked: "active", "pending".
    status = models.TextField(blank=True, default="")
    #: One of the zones this install starts with (`cloudflare.STARTING`), which stay listed.
    starting = models.BooleanField(default=False)
    token_sealed = models.TextField(blank=True, default="")
    last4 = models.TextField(blank=True, default="")
    saved_at = models.FloatField(default=0)
    #: Who saved it, or "" for one carried over from the server's settings.
    saved_by = models.TextField(blank=True, default="")
    #: "settings", typed on the page, or "server", carried over (`cloudflare._carry_over`).
    source = models.TextField(blank=True, default="")
    #: The server's token was carried over once, so a token removed here does not come back.
    carried = models.BooleanField(default=False)
    checked_at = models.FloatField(default=0)
    check_ok = models.BooleanField(null=True, blank=True)
    #: Each check as {name, ok, optional, said}, never with the token in it.
    checks = models.JSONField(default=list, blank=True)
    made_at = models.FloatField(default=0)
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "cloudflare_zones"
        constraints = [models.UniqueConstraint(fields=["org_id", "zone"], name="cloudflare_zones_one")]
