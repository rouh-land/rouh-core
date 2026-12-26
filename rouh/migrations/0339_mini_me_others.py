"""Mini Me: what else the owner could say is written with the draft (`others`), and which of it was in what they sent
(`took`). What the answers offered until now (`offer`) stays as it is on the older cases."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("rouh", "0338_mini_me_nothing")]
    operations = [
        migrations.AddField("chiefdraft", "others", models.JSONField(blank=True, db_default={}, default=dict)),
        migrations.AddField("chiefdraft", "took", models.JSONField(blank=True, db_default=[], default=list)),
    ]
