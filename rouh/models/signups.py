"""The sign-ups a person authorized the live browser to make (`rouh/signups.py`)."""
from django.db import models


class SignupGrant(models.Model):
    """One sign-up the person authorized the live browser to make for them (`rouh/signups.py`).

    One new account on one service: its site (the registrable domain, which covers every
    page under it), the email it is made with, the person's own words, and the password
    they set for it on the Sign-ups page, sealed with `encryption.SecretBox` and emptied
    when it is withdrawn or runs out. Keyed and asked for by person and organisation.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    service = models.TextField()
    site = models.TextField()
    email = models.TextField(blank=True, default="")
    #: What the person said, quoted, or "Allowed on the Sign-ups page.".
    words = models.TextField(blank=True, default="")
    #: "conversation" or "settings".
    source = models.TextField(default="conversation")
    chat = models.TextField(blank=True, default="")
    granted_at = models.FloatField()
    expires_at = models.FloatField()
    withdrawn_at = models.FloatField(null=True, blank=True)
    password_sealed = models.TextField(blank=True, default="")
    password_set_at = models.FloatField(null=True, blank=True)
    filled_at = models.FloatField(null=True, blank=True)
    submitted_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "signup_grants"
        indexes = [models.Index(fields=["org_id", "user_id", "expires_at"],
                                name="signup_grants_whose")]
