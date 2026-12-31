"""Wrong tries at the dream journal's PIN, and when the next one is looked at (`rouh/dream_journal.py`, `try_pin`)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("rouh", "0346_run_outdated")]

    operations = [
        migrations.AddField(model_name="dreamway", name="tries", field=models.IntegerField(default=0, db_default=0)),
        migrations.AddField(model_name="dreamway", name="wait_until", field=models.FloatField(default=0, db_default=0)),
    ]
