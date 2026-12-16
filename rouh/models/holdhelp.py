"""The owner's own words for hold for help, and every correction kept (`rouh/hold_help.py`).

The owner, 15 December 2026 (chat "Contextual interface help"): "build me a page that lists every
single clarification grouped and I want to be able to freely read and edit them ... I want you to
remember the old sentences you wrote and save my corrections so we can make analysis of how I am
improving in you." Rouh's own words stay in `rouh/hold_help.json`; a correction is a row here
that the hold cards read over them, and each change is written down as it was made. Every row
carries `org_id` and is always asked for with it (`AGENTS.md`, "Whose data is it").
"""
from django.db import models


class HoldHelpText(models.Model):
    """The words shown now for one entry of the registry, where the organisation changed them."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    #: The registry's key, such as `nav:settings` or `s1-send`.
    key = models.TextField()
    #: The explanation on the card, and the short line (empty: the registry's own is kept).
    say = models.TextField(blank=True, default="")
    line = models.TextField(blank=True, default="")
    #: The Guide places the card links to, as a JSON list in order (`hold_help.places`), where the
    #: organisation changed them; empty keeps the registry's own `guide`.
    guide = models.TextField(blank=True, default="")
    updated_at = models.FloatField(default=0)
    updated_by = models.TextField(blank=True, default="")

    class Meta:
        db_table = "hold_help_text"
        constraints = [models.UniqueConstraint(fields=["org_id", "key"], name="hold_help_text_one")]


class HoldHelpEdit(models.Model):
    """One correction: what the words were, what they became, and Rouh's own words at the time.

    Typing that saves itself every second or two is one correction while the same person keeps
    changing the same words (`hold_help.EDIT_JOIN` seconds): `was` stays what it was before they
    started and `now` follows them."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    key = models.TextField()
    #: `say`, `line` or `guide` (the Guide links, each side a JSON list of places).
    field = models.TextField(default="say")
    #: The words before this correction, the words after, and Rouh's own words in the registry then.
    was = models.TextField(blank=True, default="")
    now = models.TextField(blank=True, default="")
    rouh = models.TextField(blank=True, default="")
    #: Rouh's first words for it (15 December 2026), before Rouh's own rewrite, where there were any.
    first = models.TextField(blank=True, default="")
    #: `typed` (saved by itself or with Save) or `reset` (Rouh's words put back).
    how = models.TextField(default="typed")
    started_at = models.FloatField(default=0)
    at = models.FloatField(default=0)

    class Meta:
        db_table = "hold_help_edit"
        indexes = [models.Index(fields=["org_id", "at"], name="hold_help_edit_when"),
                   models.Index(fields=["org_id", "key"], name="hold_help_edit_key")]
