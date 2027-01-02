"""The packing list under every trip, and the trips made from it (`rouh/travel.py`)."""
from django.db import models


class TravelList(models.Model):
    """One person's whole list: its groups, each with its things."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: [{"id", "name", "when": always | switch | door, "items": [{"id", "words", "also", "b", "each", "unused", "pic"}], "pic"}]; `pic` is a
    #: number of `travel_pics.THINGS`, there when the model chose it, and `also` the quieter line under the words ("and charger")
    groups = models.JSONField(default=list, blank=True)
    note = models.TextField(blank=True, default="", db_default="")
    #: The last look at the calendar: {"at", "print", "asked_at", "ok"} (`rouh/travel_read.py`).
    read = models.JSONField(default=dict, blank=True, db_default={})
    updated_at = models.FloatField(default=0, db_default=0)
    #: Whose list it is when it is not the person's own: the id of a `TravelGoer`, a child or a pet they pack for.
    goer = models.TextField(blank=True, default="", db_default="")

    class Meta:
        db_table = "travel_list"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "goer"], name="travel_list_each")]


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
    #: The list it is packed from, in the shape of `TravelList.groups`, from the moment it is its own; null while it
    #: still follows the whole list. A thing with `here` has an `also` the person wrote for this trip alone.
    kept = models.JSONField(null=True, blank=True, default=None)
    #: What is to be done before it: [{"id", "words", "done": when, or 0}].
    todo = models.JSONField(default=list, blank=True, db_default=[])
    #: The trip its list is a copy of, 0 for none, -1 when the person said no to the one that was offered; and what the copy
    #: replaced, for its Undo.
    like = models.BigIntegerField(default=0, db_default=0)
    before = models.JSONField(default=dict, blank=True, db_default={})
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
    #: For the list of a child or a pet on a trip: whose (`TravelGoer`), and the trip of the person who packs for them.
    goer = models.TextField(blank=True, default="", db_default="")
    main = models.BigIntegerField(default=0, db_default=0)
    #: For a trip somebody else made and shared (`rouh/travel_share.py`): the share it came by, the connection to their Rouh
    #: when they have one of their own ("" when they are on this one), and the shared half as it was last read.
    share = models.TextField(blank=True, default="", db_default="")
    peer = models.TextField(blank=True, default="", db_default="")
    snap = models.JSONField(default=dict, blank=True, db_default={})
    #: What one thing of is enough for everybody: [{"id", "words", "by": who takes it, "in": when, "in_by": who packed it}],
    #: a person by "owner" or the address the trip is shared with.
    common = models.JSONField(default=list, blank=True, db_default=[])
    #: The groups of the person's own list that somebody on the trip has as theirs (the dog's), so nothing is there twice.
    lent = models.JSONField(default=list, blank=True, db_default=[])
    #: The people it is shared with: {"names", "cards": {address: contact}, "told": {address: {"left", "took", "at"}}, "todo": what
    #: all of them have to do before it, as `todo` is for whoever packs from this row}.
    party = models.JSONField(default=dict, blank=True, db_default={})

    class Meta:
        db_table = "travel_trip"
        indexes = [models.Index(fields=["org_id", "user_id", "start"], name="travel_trip_start"),
                   models.Index(fields=["main"], name="travel_trip_main", condition=models.Q(main__gt=0)),
                   models.Index(fields=["share"], name="travel_trip_share", condition=~models.Q(share=""))]


class TravelGoer(models.Model):
    """Somebody who comes along and does not pack: a child or a pet, one of the person's contacts (`rouh/travel_people.py`).
    What they take is a `TravelList` of their own, and what is packed for them on one trip a `TravelTrip` of its own."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    contact_id = models.TextField()
    #: What the person calls them, and child, pet or person.
    name = models.TextField()
    kind = models.TextField(default="person", db_default="person")
    #: The group of the person's own list theirs began from, "" for none, and the things of it they were given already.
    group = models.TextField(blank=True, default="", db_default="")
    known = models.JSONField(default=list, blank=True, db_default=[])
    created_at = models.FloatField(default=0, db_default=0)

    class Meta:
        db_table = "travel_goer"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "contact_id"], name="travel_goer_one")]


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


class TravelThing(models.Model):
    """The picture of one thing on somebody's list, painted for its words; or, with `item`, one the person had painted anew for
    that very thing, of which the one that is `shown` stands for it (`rouh/travel_things.py`)."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: The words as they are compared, and as the person wrote them.
    key = models.TextField()
    words = models.TextField()
    #: A square WebP picture with nothing around the thing, once it is there, and since when.
    data = models.BinaryField(null=True)
    at = models.FloatField(default=0, db_default=0)
    #: Since when the page shows a brush at work on it (0: it does not), and how often it was tried, and last when.
    since = models.FloatField(default=0, db_default=0)
    tries = models.IntegerField(default=0, db_default=0)
    tried = models.FloatField(default=0, db_default=0)
    #: For one painted anew: the id of the thing, what stood under its words, and whether it is the one in use.
    item = models.TextField(blank=True, default="", db_default="")
    also = models.TextField(blank=True, default="", db_default="")
    shown = models.BooleanField(default=False, db_default=False)

    class Meta:
        db_table = "travel_thing"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "key"], name="travel_thing_one")]
