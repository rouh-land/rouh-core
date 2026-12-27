"""Ready birthday and name day messages, and what the person decided about each contact (`rouh/greetings.py`)."""
from django.db import models


class Greeting(models.Model):
    """One person's birthday or name day, with the message ready for it."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: The contact's id in the owner's Synapse Master, and their name as it was then.
    contact_id = models.TextField()
    name = models.TextField()
    #: birthday or name_day (`greetings.OCCASIONS`), and the day it falls on.
    occasion = models.TextField()
    day = models.DateField()
    #: What a name day is called, and how old somebody turns when the year is known.
    feast = models.TextField(blank=True, default="", db_default="")
    age = models.IntegerField(null=True, blank=True)
    #: family or close.
    tier = models.TextField(default="close", db_default="close")
    #: The country whose people they are, for the plain words ("bg").
    country = models.TextField(blank=True, default="", db_default="")
    #: The message as it stands, other versions not shown yet, and every one that was.
    text = models.TextField(blank=True, default="", db_default="")
    others = models.JSONField(default=list, blank=True, db_default=[])
    shown = models.JSONField(default=list, blank=True, db_default=[])
    #: When a model wrote it (0 while the words are the plain ones), and how often that was tried.
    written_at = models.FloatField(default=0, db_default=0)
    tries = models.IntegerField(default=0, db_default=0)
    edited_at = models.FloatField(default=0, db_default=0)
    copied_at = models.FloatField(default=0, db_default=0)
    opened_at = models.FloatField(default=0, db_default=0)
    #: When the person was told of the day, and of the present ideas.
    told_at = models.FloatField(default=0, db_default=0)
    ideas_told_at = models.FloatField(default=0, db_default=0)
    #: Present ideas: {"state": looking|ready|failed, "run", "since", "known", "note", "items"}, {} for none.
    ideas = models.JSONField(default=dict, blank=True, db_default={})
    #: Made long before its day, only to show how it works.
    example = models.BooleanField(default=False, db_default=False)
    created_at = models.FloatField(default=0, db_default=0)

    class Meta:
        db_table = "greeting"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "contact_id", "occasion", "day"],
                                               name="greeting_one")]
        indexes = [models.Index(fields=["org_id", "user_id", "day"], name="greeting_day")]


class GreetingPerson(models.Model):
    """What the person picked for one contact, over what Rouh worked out: family, close or brief."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    contact_id = models.TextField()
    pick = models.TextField()
    at = models.FloatField(default=0, db_default=0)

    class Meta:
        db_table = "greeting_person"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "contact_id"], name="greeting_person_one")]
