"""Trials: the screen each try was made on, a phone's or a desktop's (Petar, 2 December 2026: one review of
rouh.land by Hades on a phone and Helia on a desktop). Every try made before was on a phone's screen."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0295_trial_jobs_merged'),
    ]

    operations = [
        migrations.AddField(model_name='trial', name='device', field=models.TextField(default='phone')),
    ]
