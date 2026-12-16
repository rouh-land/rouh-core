"""How long each build was expected to take (`rouh/build_time.py`, task 232 problem S6).

A new table and nothing else: no existing row is read or changed."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("rouh", "0317_hold_help_guide_links")]

    operations = [
        migrations.CreateModel(
            name="BuildEstimate",
            fields=[
                ("run_id", models.TextField(primary_key=True, serialize=False)),
                ("size", models.TextField(blank=True, default="")),
                ("guess_min", models.FloatField(blank=True, null=True)),
                ("said_min", models.IntegerField(blank=True, null=True)),
                ("scale", models.FloatField(blank=True, null=True)),
                ("how", models.TextField(blank=True, default="")),
                ("model", models.TextField(blank=True, default="")),
                ("at", models.FloatField(default=0)),
            ],
            options={"db_table": "build_estimate",
                     "indexes": [models.Index(fields=["at"], name="build_estimate_at")]},
        ),
    ]
