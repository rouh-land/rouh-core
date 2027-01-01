"""What came out of Notion (`rouh/notion_import.py`): each export the person uploaded, and everything that was in it.

Nothing here can be read on its own: names are sealed, and the key that opens them is in the upload's own folder, in no
backup, or behind the dream journal's lock."""
from django.db import models


class NotionImport(models.Model):
    """One uploaded export."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: Its number in addresses and the name of its folder: letters this Rouh made up, never the file's name.
    uid = models.TextField(unique=True)
    #: The file's own name, sealed.
    name = models.TextField()
    size = models.BigIntegerField()
    parts = models.IntegerField()
    #: uploading, fetching (Rouh, from Notion's link), waiting (for a PIN lock), opening, ready or failed.
    state = models.TextField(default="uploading")
    #: Why it failed, in words that name nothing that was in it.
    error = models.TextField(blank=True, default="")
    #: Whose turn it is to open it, and when that one last said it was still at it: a restart is taken over from.
    claim = models.TextField(blank=True, default="")
    beat = models.FloatField(default=0)
    done = models.IntegerField(default=0)
    total = models.IntegerField(default=0)
    #: The lock (the journal's public half) its locked pages were sealed for.
    public_key = models.TextField(blank=True, default="")
    #: Counts of the check after opening it, and nothing else.
    counts = models.JSONField(default=dict)
    made_at = models.FloatField()
    ready_at = models.FloatField(default=0)

    class Meta:
        db_table = "notion_import"
        indexes = [models.Index(fields=["org_id", "user_id", "-id"], name="notion_import_whose")]


class NotionItem(models.Model):
    """One page, database, folder or file of an export. `n` counts them in the order of the tree, parents first, so
    what is inside one is every number up to its `last`."""

    id = models.BigAutoField(primary_key=True)
    made_from = models.ForeignKey(NotionImport, on_delete=models.CASCADE, related_name="items")
    n = models.IntegerField()
    last = models.IntegerField()
    up = models.IntegerField(default=-1)
    #: page, row (a page of a database), database, table (a database's CSV), folder, image or file.
    kind = models.TextField()
    #: Locked: its key is sealed for the journal's owner, and this Rouh cannot open it.
    apart = models.BooleanField(default=False)
    #: The item's own key: under the upload's key, or sealed for the lock.
    key = models.TextField()
    #: Its title, why it was sorted so, and what was wrong with it, sealed with its own key.
    about = models.TextField()
    #: app, joins, page or archive.
    grp = models.TextField(default="archive")
    #: The person moved it.
    moved = models.BooleanField(default=False)
    size = models.BigIntegerField(default=0)
    #: What was wrong with it: damaged, password, unknown, part, words, empty, missing, or "".
    problem = models.TextField(blank=True, default="")

    class Meta:
        db_table = "notion_item"
        constraints = [models.UniqueConstraint(fields=["made_from", "n"], name="notion_item_once")]
        indexes = [models.Index(fields=["made_from", "up", "n"], name="notion_item_inside"),
                   models.Index(fields=["made_from", "problem", "n"], name="notion_item_problem")]
