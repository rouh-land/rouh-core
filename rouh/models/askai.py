"""Ask AI on a workspace page: its threads, their messages, and the changes it made (`rouh/askai.py`)."""
from django.db import models


class AskThread(models.Model):
    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    doc = models.TextField()
    title = models.TextField(blank=True, default="")
    created_at = models.FloatField()

    class Meta:
        db_table = "askai_threads"
        indexes = [models.Index(fields=["user_id", "doc", "-id"], name="askai_threads_page")]


class AskMessage(models.Model):
    id = models.BigAutoField(primary_key=True)
    thread = models.ForeignKey(AskThread, on_delete=models.CASCADE, db_column="thread_id",
                               related_name="messages")
    user_id = models.TextField()
    role = models.TextField()
    selected_text = models.TextField(blank=True, default="")
    content = models.TextField(blank=True, default="")
    created_at = models.FloatField()

    class Meta:
        db_table = "askai_messages"
        indexes = [models.Index(fields=["thread", "id"], name="askai_messages_thread")]


class AskEdit(models.Model):
    """One change Ask AI made to a page, whole, so it can be put back.

    ``before`` and ``after`` are the page's source either side of it. Undo
    writes ``before`` back only while the page on disk is still ``after``, so
    an undo can never throw away a change somebody made since.
    """

    id = models.BigAutoField(primary_key=True)
    #: Who asked for it: the person, a guest, or ``link:<token>`` for a
    #: visitor to a public page that may be changed.
    user_id = models.TextField()
    org_id = models.TextField()
    doc = models.TextField()
    thread_id = models.BigIntegerField(null=True, blank=True)
    summary = models.TextField(blank=True, default="")
    before = models.TextField()
    after = models.TextField()
    created_at = models.FloatField()
    undone_at = models.FloatField(null=True, blank=True)
    #: The organisation whose page this is, whoever changed it: a guest's own
    #: rows are under `tenancy.GUEST_ORG`, and a page's history is the owner's
    #: to read (`rouh/pagehistory.py`).
    page_org_id = models.TextField(blank=True, default="")
    #: "" for a change Ask AI made; "default" for somebody picking which of a
    #: page's options everybody sees (`pagehistory.choose`).
    kind = models.TextField(blank=True, default="")
    #: Whether the owner kept it as an option: "" not asked yet, "final", or
    #: "option" (`pagehistory.keep`).
    keep = models.TextField(blank=True, default="")
    #: JSON: the elements it changed, whole, before and after
    #: (`pagehistory.parts_of`). Empty for a change too wide to be an option.
    parts = models.TextField(blank=True, default="")
    #: Why the page should be this way, in one sentence, as the model put it
    #: from what the reader asked: shown beside this version when it is kept as
    #: one of several options (fr_662a64715b9f).
    reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "askai_edits"
        indexes = [models.Index(fields=["user_id", "org_id", "doc", "-id"],
                                name="askai_edits_page"),
                   models.Index(fields=["page_org_id", "doc", "-id"],
                                name="askai_edits_history")]
