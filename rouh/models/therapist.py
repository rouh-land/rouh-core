"""The therapist somebody explores their dreams with (`rouh/therapist.py`): a made-up person, and how they work."""
from django.db import models

from .made_up import MadeUpPerson


class Therapist(MadeUpPerson):
    """One person's therapist. Never a tester: another table, which nothing in Trials reads."""

    #: Which of the painted portraits is theirs (`therapist.PORTRAITS`).
    portrait = models.TextField(blank=True, default="")
    #: How they speak and what they work by (`therapist.MANNERS`, `therapist.APPROACHES`).
    manner = models.TextField(blank=True, default="")
    approach = models.TextField(blank=True, default="")
    #: What the person wrote for them in their own words, sealed with this Rouh's key: it can say anything of their life.
    instructions = models.TextField(blank=True, default="")
    #: When it was said that they are an AI and not a licensed therapist, which is said once.
    met_at = models.FloatField(default=0, db_default=0)

    #: Who the person is, as the therapist has it in mind, written from ordinary memory (`rouh/dream_knows.py`), sealed.
    knows = models.TextField(blank=True, default="", db_default="")
    knows_at = models.FloatField(default=0, db_default=0)

    class Meta:
        db_table = "therapists"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "key"], name="therapist_key_once")]
