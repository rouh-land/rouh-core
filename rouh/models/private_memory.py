"""The private sections of memory (`rouh/private_memory.py`): what is kept for a purpose of its own, sealed, and never
met by ordinary memory. None of it is in the `synapse` schema, and no column here says a word of what is inside."""
from django.db import models

from .dream_journal import Dream, DreamJournal


class PrivateSection(models.Model):
    """One section of one person's. It opens with the lock of their dream journal."""

    id = models.BigAutoField(primary_key=True)
    journal = models.ForeignKey(DreamJournal, on_delete=models.CASCADE, related_name="sections")
    #: Which one: therapy is the only one there is (`private_memory.SECTIONS`).
    name = models.TextField()
    #: The public half of its own key (P-256, base64url): seals into it, opens nothing.
    public_key = models.TextField()
    #: The private half: sealed for the journal's lock, or with this Rouh's own key while there is no lock.
    private_key_sealed = models.TextField()
    #: The lock it is sealed for (the journal's public key), or "" while there is none.
    for_lock = models.TextField(blank=True, default="", db_default="")
    #: What the marks are made with, sealed with this Rouh's own key.
    salt_sealed = models.TextField()
    #: When its owner first asked for the earlier material to be looked for, or 0; and how far that has got.
    asked_at = models.FloatField(default=0, db_default=0)
    looked_at = models.FloatField(default=0, db_default=0)
    #: Ids of memory's items being moved now, so that one cut off in the middle is finished.
    moving = models.JSONField(default=list, blank=True, db_default=[])
    made_at = models.FloatField()

    class Meta:
        db_table = "private_section"
        constraints = [models.UniqueConstraint(fields=["journal", "name"], name="private_section_once")]


class PrivateItem(models.Model):
    """One thing in a section: sealed whole, its kind and its day too."""

    id = models.BigAutoField(primary_key=True)
    section = models.ForeignKey(PrivateSection, on_delete=models.CASCADE, related_name="items")
    uid = models.TextField()
    #: The dream it is about: it goes with the dream, and is not read while the dream is locked.
    dream = models.ForeignKey(Dream, on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    sealed = models.TextField()
    stored_at = models.FloatField()

    class Meta:
        db_table = "private_item"
        constraints = [models.UniqueConstraint(fields=["section", "uid"], name="private_item_once")]


class PrivateMark(models.Model):
    """What ordinary memory must not take in again, and what was looked at and stays there: a keyed hash, which says
    nothing of what it is of."""

    id = models.BigAutoField(primary_key=True)
    section = models.ForeignKey(PrivateSection, on_delete=models.CASCADE, related_name="marks")
    mark = models.TextField()
    #: out: kept out of ordinary memory. stays: its owner put it back. seen: looked at, and ordinary.
    what = models.TextField()

    class Meta:
        db_table = "private_mark"
        constraints = [models.UniqueConstraint(fields=["section", "mark"], name="private_mark_once")]
