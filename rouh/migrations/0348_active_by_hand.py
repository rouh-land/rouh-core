"""What the person took out of a group of Active by hand, and what was working when it left (`rouh/active_hand.py`)."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("rouh", "0347_dream_pin")]
    operations = [
        migrations.AddField(model_name="run", name="by_hand",
                            field=models.TextField(blank=True, db_default="", default="")),
        migrations.CreateModel(
            name="ControlAway",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("org_id", models.TextField()),
                ("user_id", models.TextField()),
                ("kind", models.TextField()),
                ("ref", models.TextField()),
                ("title", models.TextField(blank=True, default="")),
                ("position", models.IntegerField(default=0)),
                ("opened_at", models.FloatField(default=0)),
                ("away_at", models.FloatField(default=0)),
                ("runs", models.JSONField(default=list)),
                ("slot", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="away",
                                           to="rouh.controlslot")),
            ],
            options={"db_table": "control_away",
                     "indexes": [models.Index(fields=["org_id", "user_id", "kind", "ref"], name="control_away_whose")]},
        ),
    ]
