"""Mini Me: whether a draft came while the owner was already writing, and whether they added it to their own words."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("rouh", "0335_mini_me_files")]
    operations = [
        migrations.AddField("chiefdraft", "came_late", models.BooleanField(null=True, blank=True)),
        migrations.AddField("chiefdraft", "added", models.BooleanField(default=False, db_default=False)),
    ]
