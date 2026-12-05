"""Microsoft Teams (`rouh/teams.py`, `rouh/models/teams.py`).

Petar, 5 December 2026: "can you integrate microsoft teams?". Two new tables: the organisation's
Microsoft Entra app, its secret sealed, and each person's Microsoft 365 sign-in, its tokens sealed.
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("rouh", "0302_synapse_reading_notes")]

    operations = [
        migrations.CreateModel(
            name="TeamsApp",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("org_id", models.TextField()),
                ("client_id", models.TextField(blank=True, default="")),
                ("tenant_id", models.TextField(blank=True, default="")),
                ("secret_sealed", models.TextField(blank=True, default="")),
                ("secret_last4", models.TextField(blank=True, default="")),
                ("saved_by", models.TextField(blank=True, default="")),
                ("saved_at", models.FloatField(default=0)),
            ],
            options={"db_table": "teams_apps"},
        ),
        migrations.AddConstraint(
            model_name="teamsapp",
            constraint=models.UniqueConstraint(fields=["org_id"], name="teams_apps_one"),
        ),
        migrations.CreateModel(
            name="TeamsConnection",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("org_id", models.TextField()),
                ("user_id", models.TextField()),
                ("access_sealed", models.TextField(blank=True, default="")),
                ("access_expires_at", models.FloatField(default=0)),
                ("refresh_sealed", models.TextField(blank=True, default="")),
                ("scopes", models.TextField(blank=True, default="")),
                ("ms_user_id", models.TextField(blank=True, default="")),
                ("name", models.TextField(blank=True, default="")),
                ("email", models.TextField(blank=True, default="")),
                ("org_name", models.TextField(blank=True, default="")),
                ("reach", models.JSONField(blank=True, default=dict)),
                ("connected_at", models.FloatField(default=0)),
                ("refreshed_at", models.FloatField(default=0)),
                ("reached_at", models.FloatField(default=0)),
                ("lapsed_at", models.FloatField(default=0)),
                ("lapsed_said", models.TextField(blank=True, default="")),
                ("made_at", models.FloatField(default=0)),
                ("updated_at", models.FloatField(default=0)),
            ],
            options={"db_table": "teams_connections"},
        ),
        migrations.AddConstraint(
            model_name="teamsconnection",
            constraint=models.UniqueConstraint(fields=["org_id", "user_id"], name="teams_connections_one"),
        ),
    ]
