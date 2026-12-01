"""Trials: which model answered each step of a try, and which refused it on the way (`rouh/trials`,
`llm.ask(past_refusal=True)`).

Expand only: two columns on `trial_steps`, empty for every step from before. Going back drops them.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0293_built_months'),
    ]

    operations = [
        migrations.AddField(
            model_name='trialstep',
            name='model',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.AddField(
            model_name='trialstep',
            name='refused',
            field=models.JSONField(blank=True, default=list),
        ),
    ]
