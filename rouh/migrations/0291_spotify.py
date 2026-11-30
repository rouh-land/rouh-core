"""Spotify (`rouh/spotify.py`, `rouh/models/spotify.py`): the organisation's developer app and each person's sign-in.

Expand only: two new tables, `spotify_apps` and `spotify_connections`, and nothing else is touched. Going back
drops them; the person's Spotify account itself is Spotify's and is not changed by it.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("rouh", "0290_watch_away")]

    operations = [
        migrations.CreateModel(
            name="SpotifyApp",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("org_id", models.TextField()),
                ("client_id", models.TextField(blank=True, default="")),
                ("saved_by", models.TextField(blank=True, default="")),
                ("saved_at", models.FloatField(default=0)),
            ],
            options={"db_table": "spotify_apps"},
        ),
        migrations.AddConstraint(
            model_name="spotifyapp",
            constraint=models.UniqueConstraint(fields=("org_id",), name="spotify_apps_one"),
        ),
        migrations.CreateModel(
            name="SpotifyConnection",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("org_id", models.TextField()),
                ("user_id", models.TextField()),
                ("access_sealed", models.TextField(blank=True, default="")),
                ("access_expires_at", models.FloatField(default=0)),
                ("refresh_sealed", models.TextField(blank=True, default="")),
                ("scopes", models.TextField(blank=True, default="")),
                ("account_name", models.TextField(blank=True, default="")),
                ("account_id", models.TextField(blank=True, default="")),
                ("product", models.TextField(blank=True, default="")),
                ("home_speaker", models.TextField(blank=True, default="Rouh")),
                ("last_device_id", models.TextField(blank=True, default="")),
                ("connected_at", models.FloatField(default=0)),
                ("refreshed_at", models.FloatField(default=0)),
                ("reached_at", models.FloatField(default=0)),
                ("lapsed_at", models.FloatField(default=0)),
                ("lapsed_said", models.TextField(blank=True, default="")),
                ("made_at", models.FloatField(default=0)),
                ("updated_at", models.FloatField(default=0)),
            ],
            options={"db_table": "spotify_connections"},
        ),
        migrations.AddConstraint(
            model_name="spotifyconnection",
            constraint=models.UniqueConstraint(fields=("org_id", "user_id"), name="spotify_connections_one"),
        ),
    ]
