"""The dream journal: sealed dreams, and the ways its owner opens them (`rouh/dream_journal.py`)."""
from django.db import models


class DreamJournal(models.Model):
    """One person's journal: the public half of its key, and nothing that opens it."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: The public half (P-256, base64url): seals a dream, opens none.
    public_key = models.TextField()
    #: SHA-256 of the proof only an opened journal can give: what reading and changing ask for.
    proof_hash = models.TextField()
    made_at = models.FloatField()
    #: When it is erased, asked for by somebody who lost every way in. Opening it takes this away.
    erase_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "dream_journal"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id"], name="dream_journal_one_each")]


class DreamWay(models.Model):
    """One way in: the journal's private half, sealed on the person's device with that way's own secret."""

    id = models.BigAutoField(primary_key=True)
    journal = models.ForeignKey(DreamJournal, on_delete=models.CASCADE, related_name="ways")
    #: passkey, passphrase or recovery (`dream_journal.KINDS`).
    kind = models.TextField()
    #: What the page calls it: "iPhone". Empty but for a passkey.
    name = models.TextField(blank=True, default="")
    #: The sealed private half, as `dreamcrypt.js` made it (the PIN's is held back, `dream_journal.HELD`).
    envelope = models.TextField()
    #: Wrong tries at the PIN since it last opened the journal, and when the next one is looked at (`try_pin`).
    tries = models.IntegerField(default=0, db_default=0)
    wait_until = models.FloatField(default=0, db_default=0)
    #: The passkey's public name, how it is reached, whether it is synced, and the host it works at.
    credential = models.TextField(blank=True, default="")
    transports = models.JSONField(default=list, blank=True)
    synced = models.BooleanField(default=False)
    host = models.TextField(blank=True, default="")
    made_at = models.FloatField()

    class Meta:
        db_table = "dream_way"
        constraints = [models.UniqueConstraint(fields=["journal", "kind"], condition=~models.Q(kind="passkey"),
                                               name="dream_way_one_of_a_kind")]


class Dream(models.Model):
    """One dream. Its words and its date are inside `sealed`, which nothing here can open."""

    id = models.BigAutoField(primary_key=True)
    journal = models.ForeignKey(DreamJournal, on_delete=models.CASCADE, related_name="dreams")
    #: Chosen at random by the device that wrote it, and part of what is sealed.
    uid = models.TextField()
    sealed = models.TextField()
    #: Goes up with each change, so two devices never overwrite each other.
    rev = models.IntegerField(default=1)
    saved_at = models.FloatField()
    changed_at = models.FloatField()

    class Meta:
        db_table = "dream"
        indexes = [models.Index(fields=["journal", "-id"], name="dream_newest")]
        constraints = [models.UniqueConstraint(fields=["journal", "uid"], name="dream_uid_once")]
