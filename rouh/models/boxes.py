"""Boxes, which the model never sees, and each one handed to a job (`rouh/boxes.py`)."""
from django.db import models


class Box(models.Model):
    """Something the person put in a box, which the model never sees (`rouh/boxes.py`).

    Petar, 13 October 2026 (fr_e7f2ebe1c141): "When I am doing stuff I want to be able to say
    give me a box and save something there so LLM doesn't see it." A password on its way to an
    env file, or an idea held back so it cannot sway an answer. What is in it is sealed with
    the instance's key (`rouh/encryption.py`) before it reaches this row, and only the person's
    own page ever opens it.
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: Its number among this person's boxes, 1 for their first: what they say to Rouh to open it.
    number = models.IntegerField(default=0)
    #: The name the person gave it, or empty. Never shown to the model either.
    label = models.TextField(blank=True, default="")
    #: secret or idea (`boxes.KINDS`).
    kind = models.TextField(default="secret")
    #: What is in it, sealed (`encryption.SecretBox.seal`). Never plain text.
    sealed = models.TextField()
    #: How many characters it holds, so the page can say so without opening it.
    size = models.IntegerField(default=0)
    made_at = models.FloatField()
    updated_at = models.FloatField()
    #: When the person last had Rouh open it, and the chat it was opened in: from then on what
    #: is in it is part of that conversation.
    given_at = models.FloatField(null=True, blank=True)
    given_chat = models.TextField(blank=True, default="")

    class Meta:
        db_table = "boxes"
        indexes = [models.Index(fields=["org_id", "user_id", "made_at"], name="boxes_whose")]
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "number"], name="boxes_number")]


class BoxHandover(models.Model):
    """One box handed to a job as a file, never its contents (`rouh/boxes.py`, "Handing a box to a job").

    Petar, 2 November 2026: "things don't need to go in chat, you can simply use that info and pass it
    around in files as you do work". A job started with ``boxes`` gets each box the person named as a file
    in its own folder, written by Rouh's code and the one program's, and shredded when the job ends. This
    row is the record of it: which box, which job, when it was asked for, when the file was written and
    when it was shredded. What was in the box is never here.
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: The box (`Box.id`), its number and its name as they were when it was handed over.
    box_id = models.BigIntegerField()
    number = models.IntegerField(default=0)
    label = models.TextField(blank=True, default="")
    #: The sha256 of the one-time key the program shows to collect the files; never the key itself.
    grant = models.TextField(db_index=True)
    #: The job it went to, once it has an id, and the tool that started it.
    run_id = models.TextField(blank=True, default="", db_index=True)
    via = models.TextField(blank=True, default="")
    chat = models.TextField(blank=True, default="")
    #: Asked for; written into the job's folder; shredded (or never collected, and so dropped).
    made_at = models.FloatField()
    handed_at = models.FloatField(null=True, blank=True)
    ended_at = models.FloatField(null=True, blank=True)
    #: How it ended: "shredded", "expired" or "not started".
    ended = models.TextField(blank=True, default="")

    class Meta:
        db_table = "box_handovers"
        indexes = [models.Index(fields=["org_id", "user_id", "box_id", "made_at"], name="box_handovers_whose")]
