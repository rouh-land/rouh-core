"""The nightly run's instructions in Evolution, Tuning (Petar, 12 December 2026: "all instructions for
nightly run should be in the prompt box that we have ... or a system prompt box"). Null is never set,
read as the standard instructions (the task's run.md where the installation keeps one, else the built-in
`rouh/nightly_feature_run.md`); a text is the person's own, given whole to every night.
Only adds nullable columns, so the code before it runs unchanged on the new table.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("rouh", "0311_link_abilities_and_silos")]

    operations = [
        migrations.AddField(model_name="evolutionsetting", name="night",
                            field=models.TextField(blank=True, null=True)),
        migrations.AddField(model_name="evolutionsetting", name="night_at",
                            field=models.FloatField(blank=True, null=True)),
        migrations.AddField(model_name="evolutionsetting", name="night_by",
                            field=models.TextField(blank=True, default="")),
    ]
