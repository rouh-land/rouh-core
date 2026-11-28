"""A title can be on several watch lists (`rouh/watchlist.py`, step 202-08 of task 202).

The owner, 28 November 2026: "everywhere where there is a movie shown ... I should have an add to list
controller and I should be able to select the playlist. and vice versa." Until now a title was on one
list (`watch_items.list_id`, None for My list). Now My list is a tick of its own (`on_my_list`) and every
other list a row of `watch_entries`.

Expand only, nothing is lost: a title with no list stays on My list; a title on a list gets one row for
that list (with who added it) and is off My list, exactly where it was. `list_id` stays as it was and is
no longer read or written. Going back puts each title's first list back in `list_id` (None when it is on
My list or on none) and drops the new table and column.
"""
from django.db import migrations, models
import django.db.models.deletion


def forward(apps, schema_editor):
    WatchItem = apps.get_model("rouh", "WatchItem")
    WatchList = apps.get_model("rouh", "WatchList")
    WatchEntry = apps.get_model("rouh", "WatchEntry")
    lists = set(WatchList.objects.values_list("id", flat=True))
    for item in WatchItem.objects.all():
        if item.list_id and item.list_id in lists:
            WatchEntry.objects.get_or_create(item_id=item.id, wlist_id=item.list_id,
                                             defaults={"added_by": item.added_by or "", "added_at": item.added_at})
            item.on_my_list = False
        else:
            item.on_my_list = True
        item.save(update_fields=["on_my_list"])


def backward(apps, schema_editor):
    WatchItem = apps.get_model("rouh", "WatchItem")
    WatchEntry = apps.get_model("rouh", "WatchEntry")
    for item in WatchItem.objects.all():
        first = WatchEntry.objects.filter(item_id=item.id).order_by("added_at", "id").first()
        item.list_id = None if item.on_my_list or first is None else first.wlist_id
        item.save(update_fields=["list_id"])


class Migration(migrations.Migration):

    dependencies = [("rouh", "0288_watched_switch")]

    operations = [
        migrations.AddField(model_name="watchitem", name="on_my_list",
                            field=models.BooleanField(default=True)),
        migrations.CreateModel(
            name="WatchEntry",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("added_by", models.TextField(blank=True, default="")),
                ("added_at", models.FloatField()),
                ("item", models.ForeignKey(db_column="item_id", on_delete=django.db.models.deletion.CASCADE,
                                           related_name="entries", to="rouh.watchitem")),
                ("wlist", models.ForeignKey(db_column="list_id", on_delete=django.db.models.deletion.CASCADE,
                                            related_name="entries", to="rouh.watchlist")),
            ],
            options={"db_table": "watch_entries"},
        ),
        migrations.AddConstraint(model_name="watchentry",
                                 constraint=models.UniqueConstraint(fields=("item", "wlist"), name="watch_entries_one")),
        migrations.RunPython(forward, backward),
    ]
