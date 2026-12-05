"""Microsoft Teams: the organisation's Microsoft app (an Entra app registration), and each person's
own Microsoft 365 sign-in (`rouh/teams.py`).

Petar, 5 December 2026: "can you integrate microsoft teams? I hear other agents have official
integrations/plugins. I want rouh to be able to connect too".

The app - its application (client) id, its directory (tenant) id and its client secret - is the
organisation's, typed in by its administrator, the secret sealed. The Microsoft account it signs in
to and its tokens are the one person's: every row names the organisation, and the connection names
the person too (`AGENTS.md`, "Whose data is it").
"""
from django.db import models


class TeamsApp(models.Model):
    """One organisation's Microsoft Entra app. The secret is sealed with `encryption.SecretBox`."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    client_id = models.TextField(blank=True, default="")
    tenant_id = models.TextField(blank=True, default="")
    secret_sealed = models.TextField(blank=True, default="")
    secret_last4 = models.TextField(blank=True, default="")
    saved_by = models.TextField(blank=True, default="")
    saved_at = models.FloatField(default=0)

    class Meta:
        db_table = "teams_apps"
        constraints = [models.UniqueConstraint(fields=["org_id"], name="teams_apps_one")]


class TeamsConnection(models.Model):
    """One person's Microsoft 365 account, signed in with delegated Microsoft Graph permissions."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: The OAuth tokens, sealed, and when the access token stops working.
    access_sealed = models.TextField(blank=True, default="")
    access_expires_at = models.FloatField(default=0)
    refresh_sealed = models.TextField(blank=True, default="")
    #: The permissions Microsoft granted, space-separated, as its token endpoint said them.
    scopes = models.TextField(blank=True, default="")
    #: Who signed in: their Microsoft id, name, address, and their organisation's name.
    ms_user_id = models.TextField(blank=True, default="")
    name = models.TextField(blank=True, default="")
    email = models.TextField(blank=True, default="")
    org_name = models.TextField(blank=True, default="")
    #: What the last check reached: {"teams": n, "channels": n, "chats": n}.
    reach = models.JSONField(default=dict, blank=True)
    connected_at = models.FloatField(default=0)
    refreshed_at = models.FloatField(default=0)
    reached_at = models.FloatField(default=0)
    #: Set when the sign-in can no longer be renewed: when, and why in a sentence.
    lapsed_at = models.FloatField(default=0)
    lapsed_said = models.TextField(blank=True, default="")
    made_at = models.FloatField(default=0)
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "teams_connections"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id"], name="teams_connections_one")]
