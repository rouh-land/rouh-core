"""The copies of this Rouh that reached the bucket off its machine and were checked there (`rouh/offsite.py`).

The owner, 10 December 2026: "no backups should stay on computer. all backups should go to R2 If there is
one." One row per nightly copy of the database (by its file name in the backups volume) once the bundle made
from it is in the bucket, its size and SHA-256 the ones sent, and read back far enough to open. The stack's
backup part (`guard/bin/rouh-backup`) reads this table, and only this table, to remove from the machine
every copy no newer than the newest row: a copy is never removed before one at least as new is checked in
the bucket. The install's own (one stack is one install), like the copies themselves."""
from django.db import models


class OffsiteSent(models.Model):
    """One nightly copy of the database, sent and checked in the bucket."""

    #: The copy's file name in the backups volume, rouh-YYYYmmdd-HHMMSS.dump.
    name = models.TextField(primary_key=True)
    #: Where it is in the bucket, its size and SHA-256 there.
    key = models.TextField()
    bytes = models.BigIntegerField(default=0)
    sha256 = models.TextField(blank=True, default="")
    #: Whether it was opened with the password and read as a bundle ("" when it cannot be opened here:
    #: a copy locked for a public key is opened only where its private key is kept).
    read_back = models.TextField(blank=True, default="")
    checked_at = models.FloatField(default=0)

    class Meta:
        db_table = "offsite_sent"
