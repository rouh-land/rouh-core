"""A person's own Telegram account, connected to Rouh (`rouh/telegram_account.py`)."""
from django.db import models


class TelegramAccount(models.Model):
    """One person's own Telegram account, connected to Rouh (`rouh/telegram_account.py`).

    Not the bot: the person. It is what a bot cannot be - somebody who can
    make a group - and it is used for that and nothing else: a group for each
    fork made on Telegram, with Rouh's bot in it and made its admin, and the
    fork's first message posted there as his. `api_id` and the sealed
    `api_hash` are the app he registered at my.telegram.org; `session_sealed`
    is the signed-in session, sealed like a Google refresh token
    (`encryption.SecretBox`), and empty until the login is finished.

    A login is two or three steps apart - the phone number, the code Telegram
    sends him, and his password when he has two-step verification - so what
    the next step needs is kept, sealed, in `pending_sealed` while `state`
    says which step it is waiting for. The code and the password are never
    kept anywhere.
    """

    user_id = models.TextField(primary_key=True)
    org_id = models.TextField()
    api_id = models.BigIntegerField(default=0)
    api_hash_sealed = models.TextField(blank=True, default="")
    #: "code" or "password" while a login waits for that; "connected"; or "".
    state = models.TextField(blank=True, default="")
    pending_sealed = models.TextField(blank=True, default="")
    session_sealed = models.TextField(blank=True, default="")
    #: Who it is signed in as, for Settings to say: a name and the last digits
    #: of the phone number, never the whole number.
    name = models.TextField(blank=True, default="")
    phone_hint = models.TextField(blank=True, default="")
    connected_at = models.FloatField(default=0)
    updated_at = models.FloatField(default=0)
    last_error = models.TextField(blank=True, default="")

    class Meta:
        db_table = "telegram_accounts"
        indexes = [models.Index(fields=["org_id"], name="telegram_accounts_org")]
