"""Open dreams, their pictures, titles and chats, and the way back into the lock through the account
(`rouh/dream_stories.py`, `rouh/dream_journal.py`). Dreams kept before are locked ones and stay as they are."""
import django.db.models.deletion
from django.db import migrations, models


def text():
    return models.TextField(blank=True, default="", db_default="")


def number():
    return models.FloatField(default=0, db_default=0)


class Migration(migrations.Migration):

    dependencies = [("rouh", "0348_active_by_hand")]

    operations = [
        migrations.AddField("dreamjournal", "style", text()),
        migrations.AddField("dreamjournal", "auto", models.BooleanField(default=True, db_default=True)),
        migrations.AddField("dreamway", "code_hash", text()),
        migrations.AddField("dreamway", "code_at", number()),
        migrations.AlterField("dream", "sealed", text()),
        migrations.AddField("dream", "open", text()),
        migrations.AddField("dream", "day", text()),
        migrations.AddField("dream", "picture", text()),
        migrations.AddField("dream", "picture_at", number()),
        migrations.AddField("dream", "picture_why", text()),
        migrations.AddField("dream", "drawn_at", number()),
        migrations.AddField("dream", "talked", models.BooleanField(default=False, db_default=False)),
        migrations.CreateModel(
            name="DreamPart",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("kind", models.TextField()),
                ("body", models.TextField()),
                ("rev", models.IntegerField(default=1)),
                ("changed_at", models.FloatField()),
                ("dream", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="parts", to="rouh.dream")),
            ],
            options={"db_table": "dream_part",
                     "constraints": [models.UniqueConstraint(fields=("dream", "kind"), name="dream_part_once")]},
        ),
    ]
