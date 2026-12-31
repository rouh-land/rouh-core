"""The Control room's slots: the work the person chose to keep going right now (`rouh/controlslots.py`).

The owner, 12 December 2026 (task 62, step 62-31): a vertical list of slots at the very top of
the left column, each an emoji, a colour he picks, an optional word, a state and an unread
count, holding one or more chats or runs he put there himself, like a browser's tab groups.
Taken out as Done or Dropped, a slot stays here and is listed in History. Every row carries
`org_id` and `user_id` and is always asked for with both (`AGENTS.md`, "Whose data is it").
"""
from django.db import models


class ControlSlot(models.Model):
    """One slot: in the Control room while `taken_out_at` is 0, in History after."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: Its place, top first, among the slots in the room.
    position = models.IntegerField(default=0)
    emoji = models.TextField(default="")
    #: One of `controlslots.COLOURS`.
    colour = models.TextField(default="blue")
    #: The group's optional name, 50 letters at most (`controlslots.WORD_MAX`).
    word = models.TextField(blank=True, default="")
    created_at = models.FloatField(default=0)
    #: When it was last opened, or changed: the quiet days are counted from here.
    touched_at = models.FloatField(default=0)
    #: When it was taken out (unix seconds), 0 while it is in the room.
    taken_out_at = models.FloatField(default=0)
    #: `done` or `dropped` once taken out.
    how = models.TextField(blank=True, default="")

    class Meta:
        db_table = "control_slot"
        indexes = [models.Index(fields=["org_id", "user_id", "taken_out_at"], name="control_slot_whose")]


class ControlItem(models.Model):
    """One chat or run in a slot. A chat or run is in at most one slot in the room at a time."""

    id = models.BigAutoField(primary_key=True)
    slot = models.ForeignKey(ControlSlot, on_delete=models.CASCADE, related_name="items")
    org_id = models.TextField()
    user_id = models.TextField()
    #: `chat`, `run` or `task` (a task or a subtask, by its id).
    kind = models.TextField()
    #: The chat's, run's or task's id.
    ref = models.TextField()
    #: Its title when it was put in, shown when the page has nothing newer.
    title = models.TextField(blank=True, default="")
    position = models.IntegerField(default=0)
    added_at = models.FloatField(default=0)
    #: When it was last opened from its slot: the slot opens on the one opened last.
    opened_at = models.FloatField(default=0)

    class Meta:
        db_table = "control_item"
        indexes = [models.Index(fields=["org_id", "user_id", "kind", "ref"], name="control_item_whose")]


class ControlAway(models.Model):
    """One thing taken out of its group while something in it worked: it comes back to that group if one of `runs`
    then needs the person, and is forgotten when they finish (`rouh/active_hand.py`)."""

    id = models.BigAutoField(primary_key=True)
    slot = models.ForeignKey(ControlSlot, on_delete=models.CASCADE, related_name="away")
    org_id = models.TextField()
    user_id = models.TextField()
    kind = models.TextField()
    ref = models.TextField()
    title = models.TextField(blank=True, default="")
    position = models.IntegerField(default=0)
    opened_at = models.FloatField(default=0)
    away_at = models.FloatField(default=0)
    #: The ids of the jobs that were going when it was taken out.
    runs = models.JSONField(default=list)

    class Meta:
        db_table = "control_away"
        indexes = [models.Index(fields=["org_id", "user_id", "kind", "ref"], name="control_away_whose")]
