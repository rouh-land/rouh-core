"""Google: an organisation's OAuth client, each person's connection, and a consent round trip in flight
(`rouh/google_store.py`).
"""
from django.db import models


class GoogleClient(models.Model):
    """One organisation's Google Cloud OAuth client. The secret is sealed."""

    org_id = models.TextField(primary_key=True)
    client_id = models.TextField()
    secret_sealed = models.TextField()
    updated_at = models.FloatField()
    updated_by = models.TextField(blank=True, default="")

    class Meta:
        db_table = "google_clients"


class GoogleConnection(models.Model):
    """One person's Google account, and their tokens, sealed."""

    user_id = models.TextField(primary_key=True)
    org_id = models.TextField()
    google_email = models.TextField(blank=True, default="")
    google_account = models.TextField(blank=True, default="")
    access_sealed = models.TextField(blank=True, default="")
    refresh_sealed = models.TextField(blank=True, default="")
    expires_at = models.FloatField(default=0)
    scopes = models.TextField(blank=True, default="")
    connected_at = models.FloatField(default=0)
    needs_reconnect = models.BooleanField(default=False)
    trouble = models.TextField(blank=True, default="")
    #: JSON: the ghost list's last look at this mailbox's sent mail (`ghosts.py`),
    #: as `ReadMailbox.scan` is for a read-only one, and when it was made.
    ghost_scan = models.TextField(blank=True, default="")
    ghost_scanned_at = models.FloatField(default=0)

    class Meta:
        db_table = "google_connections"
        indexes = [models.Index(fields=["org_id"], name="google_connections_org")]


class GoogleOAuthState(models.Model):
    """A consent round trip in flight. Deleted as it is read, so it works once.

    ``purpose`` says which round trip it is: connecting a signed-in person's
    Google account, or signing somebody in with Google (`rouh/web/sso.py`).
    A sign-in has nobody to name yet, so its ``user_id`` is empty.
    """

    nonce = models.TextField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    session = models.TextField(blank=True, default="")
    purpose = models.TextField(default="connect")
    next_path = models.TextField(blank=True, default="")
    created_at = models.FloatField()

    class Meta:
        db_table = "google_oauth_states"
