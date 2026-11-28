"""A list another person's Rouh shares with this one, kept in this Rouh's Watch list (`rouh/watch_link.py`, step 202-10).

Expand only: a new table, `watch_away`, and nothing else is touched. Going back drops it; the lists themselves
live in the Rouhs that shared them, so nothing of anybody's is lost with it.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("rouh", "0289_watch_entries")]

    operations = [
        migrations.CreateModel(
            name="WatchAway",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("org_id", models.TextField()),
                ("peer_label", models.TextField()),
                ("token", models.TextField()),
                ("name", models.TextField(default="")),
                ("owner_name", models.TextField(blank=True, default="")),
                ("role", models.TextField(default="edit")),
                ("snapshot", models.JSONField(blank=True, default=dict)),
                ("fetched_at", models.FloatField(blank=True, null=True)),
                ("created_at", models.FloatField()),
                ("updated_at", models.FloatField()),
            ],
            options={"db_table": "watch_away"},
        ),
        migrations.AddConstraint(
            model_name="watchaway",
            constraint=models.UniqueConstraint(fields=("org_id", "peer_label", "token"), name="watch_away_one"),
        ),
    ]
