"""Connect links that can be shown again, have no expiry, and are replaced by a newer one to the same
Rouh (task 189, 11 December 2026). Adds columns only; every existing row keeps its values."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("rouh", "0309_guest_requests")]

    operations = [
        migrations.AlterField("linkinvite", "expires_at", models.FloatField(null=True, blank=True, default=0)),
        migrations.AddField("linkinvite", "token_sealed", models.TextField(blank=True, default="")),
        migrations.AddField("linkinvite", "for_name", models.TextField(blank=True, default="")),
        migrations.AddField("linkinvite", "replaced_at", models.FloatField(null=True, blank=True)),
        migrations.AddField("linkinvite", "failed_at", models.FloatField(null=True, blank=True)),
        migrations.AddField("linkinvite", "failed_why", models.TextField(blank=True, default="")),
    ]
