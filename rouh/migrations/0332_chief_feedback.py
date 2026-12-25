"""What the owner thought of a drafted message, in his own words, and the draft written again from it."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("rouh", "0331_run_read_at")]
    operations = [
        migrations.AddField(model_name="chiefdraft", name="feedback", field=models.TextField(blank=True, default="", db_default="")),
        migrations.AddField(model_name="chiefdraft", name="feedback_at", field=models.FloatField(default=0, db_default=0)),
        migrations.AddField(model_name="chiefdraft", name="again_of", field=models.BigIntegerField(default=0, db_default=0)),
    ]
