"""Whether the timing and memory line is drawn at the top of each reply, per account.

Petar, 12 December 2026: "I used to have a debugging for timing, memory and so on. I can't see it
now. I would like it to be optional, turn on/off from the anatomy somewhere, default off and on for
me." The line is `rouh/static/app/turnline.js`: each reply's time, cost, model and memory look-ups.
From 28 November 2026 it was a switch of each device, kept in the browser, under Models; now it is
one switch of the person's own, in Anatomy, Meta, This build, kept in `user_settings` under `NAME`
with both ids in every query (`tenancy.py`). A person who never chose has no row, and it is off.
"""
from __future__ import annotations

import json
import time

#: Where the switch is kept, in `user_settings`.
NAME = "reply_timeline"


def get(who) -> bool:
    """On or off for this person; off for somebody who never chose."""
    from .models import UserSetting

    if who is None:
        return False
    value = (UserSetting.objects
             .filter(user_id=str(who.user_id), org_id=who.org_id or "", name=NAME)
             .values_list("value", flat=True).first())
    try:
        held = json.loads(value) if value else {}
    except (TypeError, ValueError):
        held = {}
    return isinstance(held, dict) and held.get("on") is True


def put(who, on: bool) -> bool:
    """Turn it on or off for this person. What is kept now."""
    from .models import UserSetting

    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(who.user_id), org_id=who.org_id or "", name=NAME,
                     value=json.dumps({"on": bool(on)}), updated_at=time.time())],
        update_conflicts=True, unique_fields=["user_id", "name"],
        update_fields=["org_id", "value", "updated_at"])
    return get(who)
