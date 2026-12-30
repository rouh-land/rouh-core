"""Feedback and feature requests, the files on them, and each organisation's board (`rouh/gene_therapy.py`)."""
from django.db import models
from django.db.models import Q

# `rouh/gene_therapy.py` imports nothing of Django's, so this cannot go round in a
# circle: it owns the words its columns may hold (see `FILE_OWNERS` below).
from rouh.gene_therapy import (FEEDBACK, FEEDBACK_STATUSES, REQUEST, REQUEST_KINDS,
                           REQUEST_STATUSES)

# The words each column may hold are `rouh/gene_therapy.py`'s, and are taken from
# there (at the top of this file) so the CHECK constraints below and the store's
# own checks are one list.
FILE_OWNERS: tuple[str, ...] = (FEEDBACK, REQUEST)


class Feedback(models.Model):
    """What somebody said about Rouh, in their own words."""

    id = models.TextField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    author = models.TextField(blank=True, default="")
    body = models.TextField(blank=True, default="")
    #: Where they were when they said it.
    page = models.TextField(blank=True, default="")
    status = models.TextField(default="new")
    created_at = models.FloatField()
    updated_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "feedback"
        indexes = [models.Index(fields=["org_id", "-created_at"], name="feedback_org")]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=FEEDBACK_STATUSES),
                                   name="feedback_status_known"),
        ]


class FeatureRequest(models.Model):
    """What is going to be done about some feedback, and the run doing it."""

    id = models.TextField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    author = models.TextField(blank=True, default="")
    from_feedback = models.TextField(blank=True, default="")
    kind = models.TextField(default="feature")
    title = models.TextField()
    #: How the solution should work: the field the run is briefed from.
    body = models.TextField(blank=True, default="")
    status = models.TextField(default="proposed")
    run_id = models.TextField(blank=True, default="")
    run_started_at = models.FloatField(null=True, blank=True)
    #: Whether a machine wrote this rather than a person.
    automatic = models.BooleanField(default=False)
    run_note = models.TextField(blank=True, default="")
    run_tries = models.IntegerField(default=0)
    created_at = models.FloatField()
    updated_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "feature_request"
        indexes = [
            models.Index(fields=["org_id", "-created_at"], name="request_org"),
            models.Index(fields=["from_feedback"], name="request_source"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=REQUEST_KINDS),
                                   name="request_kind_known"),
            models.CheckConstraint(condition=Q(status__in=REQUEST_STATUSES),
                                   name="request_status_known"),
        ]


class FeedbackBoard(models.Model):
    """One organisation's own settings for its board. No row is the defaults."""

    org_id = models.TextField(primary_key=True)
    #: Whether a feature request written out of a feedback is given a run by
    #: itself (`rouh/triage.py`). Converting goes on either way.
    autobuild = models.BooleanField(default=True)
    #: Who moved it last, and when, so a board that has stopped building says
    #: who stopped it.
    changed_by = models.TextField(blank=True, default="")
    changed_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "feedback_board"


class FeedbackFile(models.Model):
    """A file attached to a piece of feedback or to a feature request."""

    pk = models.CompositePrimaryKey("owner_kind", "owner_id", "att_id")
    att_id = models.TextField()
    session = models.TextField()
    owner_kind = models.TextField()
    owner_id = models.TextField()
    name = models.TextField(blank=True, default="")
    media_type = models.TextField(blank=True, default="")
    kind = models.TextField(default="file")
    size = models.BigIntegerField(default=0)
    path = models.TextField(blank=True, default="")
    created_at = models.FloatField()

    class Meta:
        db_table = "feedback_file"
        indexes = [models.Index(fields=["owner_kind", "owner_id"], name="feedback_file_owner")]
        constraints = [
            models.CheckConstraint(condition=Q(owner_kind__in=FILE_OWNERS),
                                   name="feedback_file_owner_known"),
        ]
