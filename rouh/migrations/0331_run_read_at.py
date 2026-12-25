"""When the person had a finished run's result in front of them (`Run.read_at`).

A run looked at before this was kept counts as read, so no old run comes up as news on the day it
goes live.
"""
from django.db import migrations, models


def looked_at_is_read(apps, schema_editor):
    run = apps.get_model("rouh", "Run")
    run.objects.filter(seen_at__gt=0, read_at=0).update(read_at=models.F("seen_at"))


class Migration(migrations.Migration):
    dependencies = [("rouh", "0330_chief_of_staff")]
    operations = [
        migrations.AddField(model_name="run", name="read_at",
                            field=models.FloatField(default=0, db_default=0)),
        migrations.RunPython(looked_at_is_read, migrations.RunPython.noop),
    ]
