"""The morning brief, and the birthdays on it linked to a contact (`rouh/morning_brief.py`,
`rouh/birthdays.py`).
"""
from django.db import models


class MorningBrief(models.Model):
    """One person's morning brief for one day: what it said, and when it went out.

    One row per person per day, written over when the brief is made again that
    day, so the page always has today's and the days before it stay as they
    were. `data` is the brief as JSON, every section with its items or the
    reason it has none; `sent_at` is when the link went to the phone, which is
    also what stops it going twice.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    #: "YYYY-MM-DD", on the person's own clock.
    day = models.TextField()
    made_at = models.FloatField()
    #: JSON.
    data = models.TextField()
    sent_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "morning_briefs"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "day"],
                                               name="morning_briefs_one_a_day")]


class BirthdayLink(models.Model):
    """A birthday on the person's calendar, tied by them to one of their contacts.

    The brief's Birthdays section (`rouh/birthdays.py`) shows a calendar
    birthday with no contact behind it as the event says it ("Sam Bday"), with
    Link contact beside it; what is picked there is kept here, so that event
    reads as the contact's full name and company in every brief after. Keyed by
    the calendar and the event's series, so every year of it is the one link.
    `contact_uid` is the card's own uid in iCloud, which outlives Rouh's copy
    of it being synced again.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    calendar_id = models.TextField()
    #: The repeating event's own id, or the event's when it does not repeat.
    event_key = models.TextField()
    contact_uid = models.TextField()
    #: What the event was called when it was linked, to say what was linked.
    title = models.TextField(blank=True, default="")
    linked_at = models.FloatField()

    class Meta:
        db_table = "birthday_links"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "calendar_id",
                                                       "event_key"],
                                               name="birthday_links_one_per_event")]
