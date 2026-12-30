"""Apple Contacts: a person's iCloud connection (`rouh/apple_contacts.py`)."""
from django.db import models


class AppleConnection(models.Model):
    """One person's iCloud contacts: their Apple ID and app-specific password.

    The password is sealed (`encryption.SecretBox`), the way a Google refresh
    token is. The addresses are where CardDAV discovery found the person's
    address book, and the sync token is what iCloud said last time, so the
    next sync asks only for what changed since.
    """

    user_id = models.TextField(primary_key=True)
    org_id = models.TextField()
    apple_id = models.TextField()
    password_sealed = models.TextField()
    connected_at = models.FloatField(default=0)
    principal_url = models.TextField(blank=True, default="")
    home_url = models.TextField(blank=True, default="")
    book_url = models.TextField(blank=True, default="")
    sync_token = models.TextField(blank=True, default="")
    #: The last sync that finished, and how many cards it changed.
    last_sync_at = models.FloatField(default=0)
    last_sync_changed = models.IntegerField(default=0)
    #: The last time a sync was tried at all, and why it failed if it did.
    last_attempt_at = models.FloatField(default=0)
    last_error = models.TextField(blank=True, default="")
    #: iCloud stopped accepting the password: revoked, or the Apple ID's own
    #: password was changed, which revokes every app-specific one.
    needs_new_password = models.BooleanField(default=False)

    class Meta:
        db_table = "apple_connections"
        indexes = [models.Index(fields=["org_id"], name="apple_connections_org")]


# The cards themselves and Rouh's notes on people (`apple_contacts`, `contact_profiles`) are gone since
# 4 October 2026: they are Synapse Master's people (`rouh/synapse/contacts.py`, migration 0080).
