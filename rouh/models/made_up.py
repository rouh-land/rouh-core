"""What every made-up person of a Rouh has, whatever they are for: the testers of Trials (`models/trials.py`) and the
therapist of the dream journal (`models/therapist.py`).

‹owner›, 1 January 2027: "Maybe a therapist figure can be created in the testing suite and that figure would be my
therapist. Everybody can define their own therapist." One kind of record, so that they can share one list one day, and a
table for each, so that a therapist can never be picked to test a page and no trial ever reads a word of therapy.
"""
from django.db import models


class MadeUpPerson(models.Model):
    """Somebody who does not exist, as a model is told to be them."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: Short and lower case, such as "vesela": how a tool and a record name them.
    key = models.TextField()
    name = models.TextField()
    #: One line on who they are.
    short = models.TextField(blank=True, default="")
    #: her, him or them.
    them = models.TextField(default="them")
    #: Everything written about them, in Markdown, in the second person ("You are ..."): exactly what the model is told.
    profile = models.TextField(blank=True, default="")
    #: seed (one every Rouh starts with), owner, or rouh (written by Rouh from a sentence).
    made_by = models.TextField(blank=True, default="owner")
    #: Taken off the list, never deleted, so that what they did still says who did it.
    archived_at = models.FloatField(null=True, blank=True)
    created_at = models.FloatField()
    updated_at = models.FloatField()

    class Meta:
        abstract = True
