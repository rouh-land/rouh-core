"""The person's thoughts, in their own words (`rouh/thoughts.py`)."""
from django.db import models


class Thought(models.Model):
    """One of the person's thoughts, kept in their own words (`rouh/thoughts.py`).

    Petar, 12 October 2026: "If I have random thoughts that come to my mind and I want you to
    remember them reliably what feature would you use to handle that?" - and, told that a note
    in Synapse was only found by search and there was no list of his thoughts, "But that is
    exactly what I was interested in getting solved". So a thought is its own kind of thing,
    kept here, listed on the Thoughts page, and copied into Synapse Master as an item tagged as
    a thought so a question finds it and Synapse can connect it to everything else. This row is
    the thought: nothing done in Synapse ever deletes or changes it.
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: The person's words as they said them, with only obvious dictation slips mended.
    words = models.TextField()
    #: A short title, a few words.
    title = models.TextField(blank=True, default="")
    #: When they said it, epoch seconds.
    said_at = models.FloatField()
    #: How it came: voice, typed, telegram or voice_note (`thoughts.SOURCES`).
    source = models.TextField(default="typed")
    #: The topics Rouh read in it, or the person gave it.
    tags = models.JSONField(default=list)
    #: open, developed or archived (`thoughts.STATUSES`).
    status = models.TextField(default="open")
    #: The earlier thought this one follows up, so a line of thinking can grow over time.
    follows = models.BigIntegerField(null=True, blank=True)
    #: The chat it was said in, when it was said in one.
    chat_id = models.TextField(blank=True, default="")
    #: Its copy in the person's Synapse Master, and when that copy was last made level with it.
    synapse_item = models.TextField(blank=True, default="")
    synapse_at = models.FloatField(null=True, blank=True)
    made_at = models.FloatField()
    updated_at = models.FloatField()
    archived_at = models.FloatField(null=True, blank=True)
    #: Its enriched version (`rouh/thought_enrich.py`): "" for a thought kept before there was
    #: one, then starting, running, done or failed. The words above are never touched by it.
    enrich_state = models.TextField(blank=True, default="")
    #: The numbered task Rouh made for it, by its object id, so a move never loses it.
    enrich_task = models.TextField(blank=True, default="")
    #: The background run doing the research.
    enrich_run = models.TextField(blank=True, default="")
    #: The enriched page, as a path inside the task's folder: `110-01.its-name/index.html`.
    enrich_page = models.TextField(blank=True, default="")
    #: Why it failed, in words to show.
    enrich_why = models.TextField(blank=True, default="")
    enrich_at = models.FloatField(null=True, blank=True)
    enrich_done_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "thoughts"
        indexes = [models.Index(fields=["org_id", "user_id", "said_at"], name="thoughts_whose"),
                   models.Index(fields=["org_id", "user_id", "status"], name="thoughts_state"),
                   models.Index(fields=["enrich_run"], name="thoughts_enrich_run")]
