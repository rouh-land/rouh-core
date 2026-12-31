"""When a way back into the dream journal that somebody asked for with a new password is believed (`rouh/dream_recovery.py`)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("rouh", "0349_dream_stories")]

    operations = [migrations.AddField("dreamway", "free_at", models.FloatField(default=0, db_default=0))]
