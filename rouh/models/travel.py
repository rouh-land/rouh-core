"""The packing list under every trip, and the trips made from it (`rouh/travel.py`)."""
from django.db import models


class TravelList(models.Model):
    """One person's whole list: its groups, each with its things."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: [{"id", "name", "when": always | switch | door, "items": [{"id", "words", "b", "each", "unused", "pic"}], "pic"}]; `pic` is a
    #: number of `travel_pics.THINGS`, there when the model chose it
    groups = models.JSONField(default=list, blank=True)
    note = models.TextField(blank=True, default="", db_default="")
    #: The last look at the calendar: {"at", "print", "asked_at", "ok"} (`rouh/travel_read.py`).
    read = models.JSONField(default=dict, blank=True, db_default={})
    updated_at = models.FloatField(default=0, db_default=0)

    class Meta:
        db_table = "travel_list"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id"], name="travel_list_one")]


class TravelTrip(models.Model):
    """One trip: where, when, which groups it takes, and what is in the suitcase."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: calendar or you, and the calendar events it was read from.
    source = models.TextField(default="you", db_default="you")
    events = models.JSONField(default=list, blank=True, db_default=[])
    place = models.TextField()
    #: The place as a map knows it ("Lisbon, Portugal"), for the forecast.
    map_name = models.TextField(blank=True, default="", db_default="")
    start = models.DateField()
    end = models.DateField()
    #: {"low", "high", "sky", "kind": usual | forecast, "at"}
    weather = models.JSONField(default=dict, blank=True, db_default={})
    scene = models.TextField(default="city", db_default="city")
    #: The ids of the switched groups it takes, whether the person chose them, and since when Rouh is choosing (0: it is not).
    on = models.JSONField(default=list, blank=True, db_default=[])
    chose = models.BooleanField(default=False, db_default=False)
    choosing_at = models.FloatField(default=0, db_default=0)
    #: Whether the person set the place or the days, which the calendar then leaves alone.
    moved = models.BooleanField(default=False, db_default=False)
    #: What is in ({item: when}), what is left out, numbers of its own, and things only this trip has.
    packed = models.JSONField(default=dict, blank=True, db_default={})
    off = models.JSONField(default=list, blank=True, db_default=[])
    counts = models.JSONField(default=dict, blank=True, db_default={})
    extra = models.JSONField(default=list, blank=True, db_default=[])
    #: Its own poster, once it is painted: {"of", "at", "have": [shapes], "tries", "tried"} (`rouh/travel_posters.py`).
    art = models.JSONField(default=dict, blank=True, db_default={})
    #: open, done (the question after it is answered) or dismissed.
    state = models.TextField(default="open", db_default="open")
    learned = models.JSONField(default=dict, blank=True, db_default={})
    #: When the person first packed something, and was told that the list is ready and asked how it went.
    used_at = models.FloatField(default=0, db_default=0)
    ready_told_at = models.FloatField(default=0, db_default=0)
    back_told_at = models.FloatField(default=0, db_default=0)
    created_at = models.FloatField(default=0, db_default=0)

    class Meta:
        db_table = "travel_trip"
        indexes = [models.Index(fields=["org_id", "user_id", "start"], name="travel_trip_start")]


class TravelPoster(models.Model):
    """The poster of one trip's own place, in one shape, as WebP."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    trip = models.ForeignKey(TravelTrip, on_delete=models.CASCADE, related_name="posters")
    #: tall or wide.
    shape = models.TextField()
    data = models.BinaryField()
    at = models.FloatField(default=0, db_default=0)

    class Meta:
        db_table = "travel_poster"
        constraints = [models.UniqueConstraint(fields=["trip", "shape"], name="travel_poster_one")]
