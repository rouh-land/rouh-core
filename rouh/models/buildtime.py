"""How long each build was expected to take, kept beside how long it took (`rouh/build_time.py`).

Task 232, problem S6. Petar, 16 December 2026: "predict exact minute, save predictions and save how
long it took. We will over time collect data and later improve prediction." One row per build: the
size a model gave its request, the model's own guess in minutes, and the minutes Rouh said after
scaling that guess by how past guesses compared. How long it really took is the run's own record
(`Run.started_at`, `Run.ended_at`), so nothing here can drift from it. Runs belong to the
installation, not to an organisation, and so does this, keyed like them by the run's id.
"""
from django.db import models


class BuildEstimate(models.Model):
    """One build's estimate, made from its request as it started (or after, for the month before)."""

    run_id = models.TextField(primary_key=True)
    #: "small", "medium" or "large", as the model read the request; "" when it gave none.
    size = models.TextField(blank=True, default="")
    #: The model's own guess, in minutes, before any scaling; None when it gave none.
    guess_min = models.FloatField(null=True, blank=True)
    #: What Rouh said: the guess scaled and rounded, or the size's middle, or the month's middle.
    said_min = models.IntegerField(null=True, blank=True)
    #: The scale the guess was multiplied by when it was said.
    scale = models.FloatField(null=True, blank=True)
    #: How the said number was made: "guess", "size" or "usual"; "backtrack" for a build labelled
    #: afterwards from its request, which said nothing at the time.
    how = models.TextField(blank=True, default="")
    #: The model that read the request.
    model = models.TextField(blank=True, default="")
    at = models.FloatField(default=0)

    class Meta:
        db_table = "build_estimate"
        indexes = [models.Index(fields=["at"], name="build_estimate_at")]
