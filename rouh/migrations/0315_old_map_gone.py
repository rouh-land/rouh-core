"""The Control Room's old map is gone (task 185, step 185-08).

The owner, 15 December 2026, on the 185-07 page: "I removed control room. We shouldn't have that
feature anymore. If anything is left, delete it." What was left of the map in the database is its
nightly naming row on Clockwork (`control_room_names`, which would now say "not started" every
night) and the two settings it kept for itself: the names it was given and what the owner last saw.
Active and History (`control_slot`, `control_item`) are not touched.
"""

from django.db import migrations


def forward(apps, schema_editor):
    Reminder = apps.get_model("rouh", "Reminder")
    UserSetting = apps.get_model("rouh", "UserSetting")
    Reminder.objects.filter(kind="server", job="control_room_names").delete()
    UserSetting.objects.filter(name__in=("control_room_named", "control_room_seen")).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("rouh", "0314_hold_help_texts"),
    ]

    operations = [
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
