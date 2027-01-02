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
    #: What its owner wants done with each group (`notion_plan.py`): {group: keep, out, copy, app, task, people or memory}.
    plan = models.JSONField(default=dict, db_default={})
    #: Whether its pages have their place among those beside them (`notion_tree.arrange`).
    arranged = models.BooleanField(default=False, db_default=False)
    #: Which way of arranging it has had (`notion_tidy.WAY`), and the upload this one brings icons for (`notion_icons.py`), or 0.
    tidy = models.IntegerField(default=0, db_default=0)
    icons_for = models.BigIntegerField(default=0, db_default=0)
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
    #: app, joins, page or archive, and whether its owner changed that: how the first page sorted, until 1 January 2027.
    #: Nothing reads them any more; `topic` and `want` are what the page goes by.
    grp = models.TextField(default="archive")
    moved = models.BooleanField(default=False)
    #: Its group (`notion_plan.TOPICS`), what is wanted for it alone ("" is what its group says), and the run that took it along.
    topic = models.TextField(blank=True, default="", db_default="")
    want = models.TextField(blank=True, default="", db_default="")
    ran = models.BigIntegerField(default=0, db_default=0)
    #: What Claude made of its words, when its owner asked for that (`notion_look.py`): the way it fits (a word of
    #: `notion_plan`), "" while nobody has read it; and the rest (what it is about, why) sealed with its own key.
    fits = models.TextField(blank=True, default="", db_default="")
    found = models.TextField(blank=True, default="", db_default="")
    #: Its marks (`notion_marks.py`): of its words, and of Notion's own number for it. Neither can be read back.
    mark = models.TextField(blank=True, default="", db_default="")
    ident = models.TextField(blank=True, default="", db_default="")
    #: The `NotionTaken` that says it went into Rouh from an earlier upload; below zero where it was changed in Notion since.
    past = models.BigIntegerField(default=0, db_default=0)
    #: The thing it is part of (`NotionThing`), 0 for what only holds others; the page it stands in where the export had it
    #: apart from that (-1: where `up` says, -2: not shown); and why it alone would be locked, or "".
    thing = models.BigIntegerField(default=0, db_default=0)
    into = models.IntegerField(default=-1, db_default=-1)
    alone = models.TextField(blank=True, default="", db_default="")
    #: Its place among the pages beside it (-1: nothing says), whether there is anything on it, and its icon, sealed.
    pos = models.IntegerField(default=-1, db_default=-1)
    full = models.BooleanField(default=False, db_default=False)
    icon = models.TextField(blank=True, default="", db_default="")
    #: What the export wrote a second time: the page that only holds a table of its own name is that table (`n` of it), and
    #: is not shown beside it. And what sets it apart from others of its name beside it, sealed.
    twin = models.IntegerField(default=-1, db_default=-1)
    line = models.TextField(blank=True, default="", db_default="")
    #: Whether the picture over the page is kept (`notion_icons.py`).
    cover = models.BooleanField(default=False, db_default=False)
    size = models.BigIntegerField(default=0)
    #: What was wrong with it: damaged, password, unknown, part, words, empty, missing, or "".
    problem = models.TextField(blank=True, default="")

    class Meta:
        db_table = "notion_item"
        constraints = [models.UniqueConstraint(fields=["made_from", "n"], name="notion_item_once")]
        indexes = [models.Index(fields=["made_from", "up", "n"], name="notion_item_inside"),
                   models.Index(fields=["made_from", "problem", "n"], name="notion_item_problem"),
                   models.Index(fields=["made_from", "topic", "n"], name="notion_item_topic")]


class NotionRun(models.Model):
    """One group, or part of one, on its way into Rouh or there (`notion_doing.py`)."""

    id = models.BigAutoField(primary_key=True)
    made_from = models.ForeignKey(NotionImport, on_delete=models.CASCADE, related_name="runs")
    topic = models.TextField()
    #: copy, app, task, people or memory.
    want = models.TextField()
    #: waiting, doing, done, failed, undoing or undone.
    state = models.TextField(default="waiting")
    done = models.IntegerField(default=0)
    total = models.IntegerField(default=0)
    #: What it made, which is what Undo takes away again; names are in it, so it is sealed with the upload's key.
    made = models.TextField(blank=True, default="")
    counts = models.JSONField(default=dict)
    #: Why it stopped, in words that name nothing that was in it.
    error = models.TextField(blank=True, default="")
    claim = models.TextField(blank=True, default="")
    beat = models.FloatField(default=0)
    made_at = models.FloatField()

    class Meta:
        db_table = "notion_run"
        indexes = [models.Index(fields=["made_from", "-id"], name="notion_run_of")]


class NotionLook(models.Model):
    """One reading by Claude that its owner asked for: a group, or one page with what is inside it (`notion_look.py`)."""

    id = models.BigAutoField(primary_key=True)
    made_from = models.ForeignKey(NotionImport, on_delete=models.CASCADE, related_name="looks")
    topic = models.TextField()
    #: The page it was asked for, or -1 for the whole group.
    under = models.IntegerField(default=-1)
    #: waiting, doing, done, failed or stopped.
    state = models.TextField(default="waiting")
    done = models.IntegerField(default=0)
    total = models.IntegerField(default=0)
    #: The way the whole group fits, a word of `notion_plan`; "" where only a page was read.
    way = models.TextField(blank=True, default="")
    #: What all of it is about, and why it fits that way, sealed with the upload's key.
    said = models.TextField(blank=True, default="")
    error = models.TextField(blank=True, default="")
    claim = models.TextField(blank=True, default="")
    beat = models.FloatField(default=0)
    made_at = models.FloatField()

    class Meta:
        db_table = "notion_look"
        indexes = [models.Index(fields=["made_from", "-id"], name="notion_look_of")]


class NotionTaken(models.Model):
    """One page that went into Rouh, by marks nobody can read, so that a later upload of the same pages knows it
    (`notion_marks.py`). It outlives the upload, and goes when what was made is undone."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    mark = models.TextField()
    ident = models.TextField(blank=True, default="")
    #: How it went (copy, app, task, people or memory), what was made of it, and where that opens.
    way = models.TextField()
    ref = models.TextField(blank=True, default="")
    link = models.TextField(blank=True, default="")
    run = models.BigIntegerField(default=0)
    made_at = models.FloatField()

    class Meta:
        db_table = "notion_taken"
        indexes = [models.Index(fields=["org_id", "user_id", "mark"], name="notion_taken_mark"),
                   models.Index(fields=["org_id", "user_id", "ident"], name="notion_taken_ident"),
                   models.Index(fields=["run"], name="notion_taken_run")]


class NotionRead(models.Model):
    """One reading of a whole upload, or of one thing in it again, by which Rouh finds out what it is (`notion_read.py`)."""

    id = models.BigAutoField(primary_key=True)
    made_from = models.ForeignKey(NotionImport, on_delete=models.CASCADE, related_name="reads")
    #: Was the thing that is looked into again; always 0, all of it, since 2 January 2027.
    under = models.BigIntegerField(default=0)
    #: waiting, doing, done or failed; and which of its steps it is at (`notion_method.Reading`).
    state = models.TextField(default="waiting")
    step = models.TextField(blank=True, default="")
    done = models.IntegerField(default=0)
    total = models.IntegerField(default=0)
    error = models.TextField(blank=True, default="")
    claim = models.TextField(blank=True, default="")
    beat = models.FloatField(default=0)
    made_at = models.FloatField()
    #: How much was asked and read, and nothing of what.
    counts = models.JSONField(default=dict)

    class Meta:
        db_table = "notion_read"
        indexes = [models.Index(fields=["made_from", "-id"], name="notion_read_of")]


class NotionThing(models.Model):
    """What somebody would point at in their Notion and call one thing: a journal, a project, a list (`notion_kinds.py`).
    Its pages are the items whose `thing` it is."""

    id = models.BigAutoField(primary_key=True)
    made_from = models.ForeignKey(NotionImport, on_delete=models.CASCADE, related_name="things")
    #: The page it is called by, and how many pages are in it: none left, and it is not shown any more.
    n = models.IntegerField()
    pages = models.IntegerField(default=1)
    #: What it is, what it was taken for before its owner changed that, and how sure that was, out of 100.
    kind = models.TextField()
    first = models.TextField()
    sure = models.IntegerField(default=0)
    #: Whether the plan would lock it. Nothing is locked by this.
    lock = models.BooleanField(default=False)
    #: Of a to-do list: how many things on it are not done (-1: not counted yet, `notion_tree.arrange`).
    live = models.IntegerField(default=-1, db_default=-1)
    #: How it was found: map, loose, part, found inside, not said, single; own or apart where its owner made it.
    how = models.TextField(default="map")
    #: Was whether its owner said yes to it: since 2 January 2027 their word is on a page (`NotionMark`).
    told = models.BooleanField(default=False)
    #: Why, what shows it, and what to ask, sealed with the upload's key.
    said = models.TextField(blank=True, default="")

    class Meta:
        db_table = "notion_thing"
        indexes = [models.Index(fields=["made_from", "n"], name="notion_thing_of")]


class NotionMark(models.Model):
    """What the owner of a Notion said of a page (`notion_tree.py`). What is not said is null."""

    id = models.BigAutoField(primary_key=True)
    made_from = models.ForeignKey(NotionImport, on_delete=models.CASCADE, related_name="marks")
    n = models.IntegerField()
    #: What it was to become while there were several kinds of that, until 2 January 2027. Nothing reads it any more.
    goes = models.TextField(blank=True, default="", db_default="")
    #: The app it belongs to with everything in it (0: none, it stays an item), whether it is archived, with everything in
    #: it, whether it is a task, and whether it is suggested for a lock after the import.
    app = models.BigIntegerField(null=True, default=None)
    archived = models.BooleanField(null=True, default=None)
    task = models.BooleanField(null=True, default=None)
    later = models.BooleanField(null=True, default=None)
    #: What they wrote of it in their own words, sealed with the upload's key.
    note = models.TextField(blank=True, default="")
    made_at = models.FloatField()

    class Meta:
        db_table = "notion_mark"
        constraints = [models.UniqueConstraint(fields=["made_from", "n"], name="notion_mark_once")]


class NotionApp(models.Model):
    """An app that is only planned: what several parts of a Notion could live in together (`notion_apps.py`)."""

    id = models.BigAutoField(primary_key=True)
    made_from = models.ForeignKey(NotionImport, on_delete=models.CASCADE, related_name="apps")
    #: Its name, the line under it and the sentence it was defined with, sealed with the upload's key; its picture.
    said = models.TextField()
    art = models.TextField(blank=True, default="")
    #: Whether its owner made it, and whether they took it away.
    mine = models.BooleanField(default=False)
    gone = models.BooleanField(default=False)
    made_at = models.FloatField()

    class Meta:
        db_table = "notion_app"
        indexes = [models.Index(fields=["made_from", "id"], name="notion_app_of")]


class NotionHint(models.Model):
    """What Rouh suggests of a page and its owner has not said: an app it fits, or that it is old (`notion_apps.py`)."""

    id = models.BigAutoField(primary_key=True)
    made_from = models.ForeignKey(NotionImport, on_delete=models.CASCADE, related_name="hints")
    n = models.IntegerField()
    app = models.BigIntegerField(default=0)
    sure = models.IntegerField(default=0)
    old = models.BooleanField(default=False)
    #: Why, for each, sealed with the upload's key.
    said = models.TextField(blank=True, default="")

    class Meta:
        db_table = "notion_hint"
        constraints = [models.UniqueConstraint(fields=["made_from", "n"], name="notion_hint_once")]


class NotionThought(models.Model):
    """One time Claude looked over a whole Notion for its owner: for apps, for what fits one, or for what is old."""

    id = models.BigAutoField(primary_key=True)
    made_from = models.ForeignKey(NotionImport, on_delete=models.CASCADE, related_name="thoughts")
    #: apps, fit or old; and the app it was for.
    what = models.TextField()
    app = models.BigIntegerField(default=0)
    #: waiting, doing, done or failed.
    state = models.TextField(default="waiting")
    done = models.IntegerField(default=0)
    total = models.IntegerField(default=0)
    found = models.IntegerField(default=0)
    error = models.TextField(blank=True, default="")
    claim = models.TextField(blank=True, default="")
    beat = models.FloatField(default=0)
    made_at = models.FloatField()

    class Meta:
        db_table = "notion_thought"
        indexes = [models.Index(fields=["made_from", "-id"], name="notion_thought_of"), models.Index(fields=["state", "beat"], name="notion_thought_at_work")]


class NotionFix(models.Model):
    """One word of its owner's, by what was before it, for its Undo: numbers and labels, and a note still sealed."""

    id = models.BigAutoField(primary_key=True)
    made_from = models.ForeignKey(NotionImport, on_delete=models.CASCADE, related_name="fixes")
    before = models.JSONField(default=dict)
    made_at = models.FloatField()

    class Meta:
        db_table = "notion_fix"
        indexes = [models.Index(fields=["made_from", "-id"], name="notion_fix_of")]
