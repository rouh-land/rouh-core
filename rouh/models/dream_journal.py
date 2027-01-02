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
    #: Not read any more: every dream gets a picture (‹owner›, 31 December 2026).
    auto = models.BooleanField(default=True, db_default=True)
    #: When its owner was told that a locked dream, too, is read once to draw its picture, or 0.
    told_at = models.FloatField(default=0, db_default=0)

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
    #: The day it was dreamt: what the list is ordered by, and what a locked one shows with nothing opened. Empty only
    #: for one kept before 31 December 2026, until the list is next read (`dream_stories._days`).
    day = models.TextField(blank=True, default="", db_default="")
    #: The picture at its head, one of its versions (`DreamPicture`).
    chosen = models.ForeignKey("DreamPicture", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    #: How the drawing of one stands: "" (never asked), drawing, ready, failed, or none (its owner deleted the last
    #: one); since when, and why not in words for the page. The picture there already stays until a new one is ready.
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
        indexes = [models.Index(fields=["journal", "-id"], name="dream_newest"),
                   models.Index(fields=["journal", "-day", "-id"], name="dream_by_day")]
        constraints = [models.UniqueConstraint(fields=["journal", "uid"], name="dream_uid_once")]


class DreamPicture(models.Model):
    """One version of a dream's picture. Every one is kept until its owner deletes it: ‹owner›, 31 December 2026, "When
    replacing the picture I want to keep the old versions in case I like them better." What it shows and what was asked
    for are its parts (big, small, ask), sealed the way the dream is; here is only when, how and by what it was drawn."""

    id = models.BigAutoField(primary_key=True)
    dream = models.ForeignKey(Dream, on_delete=models.CASCADE, related_name="pictures")
    #: first, change (of another version), scratch (drawn anew) or redraw (a better model came).
    how = models.TextField(default="first", db_default="first")
    #: The picture model's name, for the page.
    by = models.TextField(blank=True, default="", db_default="")
    made_at = models.FloatField()

    class Meta:
        db_table = "dream_picture"


class DreamPart(models.Model):
    """Something a dream has: its chat, a locked one's title and emoji; or something a version of its picture has.
    Sealed the way the dream is: with this Rouh's key beside an open one, with the journal's beside a locked one."""

    id = models.BigAutoField(primary_key=True)
    dream = models.ForeignKey(Dream, on_delete=models.CASCADE, related_name="parts")
    #: The version of the picture it belongs to, or none.
    picture = models.ForeignKey(DreamPicture, on_delete=models.CASCADE, null=True, blank=True, related_name="parts")
    #: said or talk; of a picture big, small or ask (`dream_stories.PARTS`, `VERSION`).
    kind = models.TextField()
    body = models.TextField()
    rev = models.IntegerField(default=1)
    changed_at = models.FloatField()

    class Meta:
        db_table = "dream_part"
        constraints = [models.UniqueConstraint(fields=["dream", "kind"], condition=models.Q(picture=None), name="dream_part_once"),
                       models.UniqueConstraint(fields=["picture", "kind"], name="dream_picture_part_once")]


class DreamShare(models.Model):
    """What somebody else may read of a dream: its closing reading, as its owner chose to give it (`rouh/dreamshare.py`).
    A copy in words, sealed with this Rouh's own key, because nobody it is shared with has the journal's. It is made by
    its owner's press, and gone when nobody can open it, and when the dream is locked or deleted."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    dream = models.OneToOneField(Dream, on_delete=models.CASCADE, related_name="shared")
    #: What the rows that let people in call it (`sharing.py`): made for this share, and nothing of the dream.
    ident = models.TextField(unique=True)
    #: The page itself, sealed, and a mark of it, by which its owner's page knows whether it still shows the same.
    body = models.TextField()
    mark = models.TextField()
    #: What was put with the reading (`dreamshare.PIECES`).
    pieces = models.JSONField(default=list, blank=True)
    made_at = models.FloatField()
    changed_at = models.FloatField()

    class Meta:
        db_table = "dream_share"
