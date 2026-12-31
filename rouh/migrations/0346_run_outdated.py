"""Why a finished run is outdated in its chat, and when that was decided (`Run.outdated`, `rouh/outdated_runs.py`)."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("rouh", "0345_dream_journal")]
    operations = [
        migrations.AddField(model_name="run", name="outdated",
                            field=models.TextField(blank=True, db_default="", default="")),
        migrations.AddField(model_name="run", name="outdated_at",
                            field=models.FloatField(db_default=0, default=0)),
    ]
