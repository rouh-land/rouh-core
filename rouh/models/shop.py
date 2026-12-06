"""Sign in with Shop: each person's own Shop account, for buying through Shop MCP (`rouh/shop_mcp.py`).

Petar, 6 December 2026: every Rouh buys through Shopify inside Rouh, not only on the shop's page. The
person signs in with their Shop account once, through the one Shop OAuth client Rouh's checkout relay
holds on rouh.land, and their tokens come to their own Rouh only, sealed: every row names the
organisation and the person (`AGENTS.md`, "Whose data is it").
"""
from django.db import models


class ShopConnection(models.Model):
    """One person's Shop account, signed in through Rouh's relay, its tokens sealed."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    access_sealed = models.TextField(blank=True, default="")
    access_expires_at = models.FloatField(default=0)
    refresh_sealed = models.TextField(blank=True, default="")
    scopes = models.TextField(blank=True, default="")
    #: Who the account is, as Shop says it: a name and the email, for the person to recognise it.
    account_name = models.TextField(blank=True, default="")
    account_email = models.TextField(blank=True, default="")
    connected_at = models.FloatField(default=0)
    refreshed_at = models.FloatField(default=0)
    reached_at = models.FloatField(default=0)
    #: Set when the sign-in can no longer be renewed: when, and why in a sentence. Signing in again clears it.
    lapsed_at = models.FloatField(default=0)
    lapsed_said = models.TextField(blank=True, default="")
    made_at = models.FloatField(default=0)
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "shop_connections"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id"], name="shop_connections_one")]
