"""Watched is a switch of its own on the watch list (`rouh/watchlist.py`, step 202-06).

The owner, 28 November 2026: "'watched' should not be opposed to 'to watch'. It can be watched and still
want to watch it. 'Watched' should be a separate toggle on its own." Until now a title's `status` was one
of to watch, watching or watched, and watched took it off Up next. Now `watched` is its own column, and
`status` says only whether it is on Up next: to_watch, watching, or off.

Expand only, and nothing is lost: a title is watched when its status was watched or it was ever marked
watched (`watches`, kept as it was); a title whose status was watched is off Up next, exactly where it was.
`watches` and `watched_at` stay as they were. `offers`, where it streams from JustWatch, starts empty.
Going back puts status watched again on every watched title that is off Up next, and drops the columns.
"""
from django.db import migrations, models


def forward(apps, schema_editor):
    WatchItem = apps.get_model("rouh", "WatchItem")
    for item in WatchItem.objects.all():
        seen = item.status == "watched" or bool(item.watches)
        if item.status == "watched":
            item.status = "off"
        item.watched = seen
        item.save(update_fields=["status", "watched"])


def backward(apps, schema_editor):
    WatchItem = apps.get_model("rouh", "WatchItem")
    for item in WatchItem.objects.filter(status="off"):
        item.status = "watched" if item.watched else "to_watch"
        item.save(update_fields=["status"])


class Migration(migrations.Migration):

    dependencies = [("rouh", "0287_watch_again_tags")]

    operations = [
        migrations.AddField(model_name="watchitem", name="watched",
                            field=models.BooleanField(default=False)),
        migrations.AddField(model_name="watchitem", name="offers",
                            field=models.JSONField(blank=True, default=dict)),
        migrations.RunPython(forward, backward),
    ]
