"""The dream journal: dreams, open or sealed, what each has, and the ways its owner opens the sealed ones
(`rouh/dream_journal.py`, `rouh/dream_stories.py`)."""
from django.db import models


class DreamJournal(models.Model):
    """One person's journal: the public half of its key, once it has a lock (empty until then)."""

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
    #: The picture style in the owner's own words, or "" for the journal's (`dream_pictures.STYLE`).
    style = models.TextField(blank=True, default="", db_default="")
    #: Whether an open dream gets its title and picture by itself.
    auto = models.BooleanField(default=True, db_default=True)

    class Meta:
        db_table = "dream_journal"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id"], name="dream_journal_one_each")]


class DreamWay(models.Model):
    """One way in: the journal's private half, sealed on the person's device with that way's own secret."""

    id = models.BigAutoField(primary_key=True)
    journal = models.ForeignKey(DreamJournal, on_delete=models.CASCADE, related_name="ways")
    #: passkey, passphrase, account or recovery (`dream_journal.KINDS`).
    kind = models.TextField()
    #: What the page calls it: "iPhone". Empty but for a passkey.
    name = models.TextField(blank=True, default="")
    #: The sealed private half, as `dreamcrypt.js` made it (the PIN's is held back, `dream_journal.HELD`).
    envelope = models.TextField()
    #: Wrong tries since it last opened the journal, and when the next one is looked at (`try_pin`, `dream_recovery`).
    tries = models.IntegerField(default=0, db_default=0)
    wait_until = models.FloatField(default=0, db_default=0)
    #: The account way: the code just mailed, hashed, and when it was sent.
    code_hash = models.TextField(blank=True, default="", db_default="")
    code_at = models.FloatField(default=0, db_default=0)
    #: The account way: when somebody with a new password or passkey is believed, or 0 (`dream_recovery.HOLD`).
    free_at = models.FloatField(default=0, db_default=0)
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
    """One dream: open, or locked. A locked one's words and title are inside `sealed`, which nothing here opens."""

    id = models.BigAutoField(primary_key=True)
    journal = models.ForeignKey(DreamJournal, on_delete=models.CASCADE, related_name="dreams")
    #: Chosen at random by the device that wrote it, and part of what is sealed.
    uid = models.TextField()
    sealed = models.TextField(blank=True, default="", db_default="")
    #: An open one's {date, words, title, emoji}, sealed with this Rouh's own key. Empty for a locked one.
    open = models.TextField(blank=True, default="", db_default="")
    #: The day of a locked one, which its owner sees in the list with nothing opened. Empty for an open one, whose
    #: day is with its words, and for one locked before 31 December 2026: the day it was saved stands in for it.
    day = models.TextField(blank=True, default="", db_default="")
    #: Its picture: "" (none), drawing, ready or failed, since when, and why not in words for the page.
    picture = models.TextField(blank=True, default="", db_default="")
    picture_at = models.FloatField(default=0, db_default=0)
    picture_why = models.TextField(blank=True, default="", db_default="")
    drawn_at = models.FloatField(default=0, db_default=0)
    #: Whether it was ever explored.
    talked = models.BooleanField(default=False, db_default=False)
    #: Goes up with each change, so two devices never overwrite each other.
    rev = models.IntegerField(default=1)
    saved_at = models.FloatField()
    changed_at = models.FloatField()

    class Meta:
        db_table = "dream"
        indexes = [models.Index(fields=["journal", "-id"], name="dream_newest")]
        constraints = [models.UniqueConstraint(fields=["journal", "uid"], name="dream_uid_once")]


class DreamPart(models.Model):
    """Something a dream has: its picture wide or small, a locked one's title and emoji, its chat. Sealed the way
    the dream is: with this Rouh's key beside an open one, with the journal's beside a locked one."""

    id = models.BigAutoField(primary_key=True)
    dream = models.ForeignKey(Dream, on_delete=models.CASCADE, related_name="parts")
    #: big, small, said or talk (`dream_stories.PARTS`).
    kind = models.TextField()
    body = models.TextField()
    rev = models.IntegerField(default=1)
    changed_at = models.FloatField()

    class Meta:
        db_table = "dream_part"
        constraints = [models.UniqueConstraint(fields=["dream", "kind"], name="dream_part_once")]
