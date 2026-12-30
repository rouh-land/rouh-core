"""Where a parcel can reach the person, and the order the places are tried in (`rouh/shipping.py`)."""
from django.db import models


class ShippingOption(models.Model):
    """One way a parcel can reach the person, in their favourite order (`rouh/shipping.py`).

    Petar, 14 October 2026: "I need to be able to define logistics company, type of
    place, and specific address." So an option is the courier (`company`, free text, or
    "Any courier"), the kind of place (`kind`: a locker, an office or a door address), and
    the place itself: the courier's own code and name for a locker or an office, and the
    street, city, postcode, country, floor, apartment, entrance and door code. The
    recipient's name and phone are blank when they are the person's own defaults. `position`
    is its place in the main order, which the Default situation uses; `active` off skips it
    without losing it. `silo` is the silo it is labelled with, Personal unless the account has
    none of that name: it is private contact detail.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    label = models.TextField()
    company = models.TextField(blank=True, default="")
    kind = models.TextField()
    place_code = models.TextField(blank=True, default="")
    place_name = models.TextField(blank=True, default="")
    line1 = models.TextField(blank=True, default="")
    city = models.TextField(blank=True, default="")
    postal_code = models.TextField(blank=True, default="")
    country = models.TextField(blank=True, default="")
    floor = models.TextField(blank=True, default="")
    apartment = models.TextField(blank=True, default="")
    entrance = models.TextField(blank=True, default="")
    door_code = models.TextField(blank=True, default="")
    recipient_name = models.TextField(blank=True, default="")
    recipient_phone = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")
    position = models.IntegerField(default=0)
    active = models.BooleanField(default=True)
    silo = models.TextField(blank=True, default="")
    created_at = models.FloatField()
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "shipping_options"
        indexes = [models.Index(fields=["org_id", "user_id", "position"],
                                name="shipping_options_whose")]


class ShippingSituation(models.Model):
    """A named situation with its own order of the saved options (`rouh/shipping.py`),
    such as "Big or heavy" or "Abroad". `options` is the ids of `ShippingOption` rows in
    the order they are tried. The Default situation is no row: it is the main order."""

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    name = models.TextField()
    options = models.JSONField(blank=True, default=list)
    position = models.IntegerField(default=0)
    silo = models.TextField(blank=True, default="")
    created_at = models.FloatField()
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "shipping_situations"
        indexes = [models.Index(fields=["org_id", "user_id", "position"],
                                name="shipping_situations_whose")]
