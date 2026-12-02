"""Trials: what a model wrote before its safeguards stopped it at a step, and why (`one/claude_ask.py`,
`rouh/trials` `step`). Petar, 2 December 2026 (task 212): Opus 5.5 refused 25 of Helia's 27 steps and nothing it
said was kept.

Expand only: one column on `trial_steps`, empty for every step from before. Going back drops it.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0299_trial_teams'),
    ]

    operations = [
        migrations.AddField(
            model_name='trialstep',
            name='refusals',
            field=models.JSONField(blank=True, default=list),
        ),
    ]
